#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mtl_plugins.atlas_supervisor - Persistent Win32 supervised worker host for ATLAS V14 (DEC-25).

Enforces:
- S1 live consent & identity verification before launch and warm reuse
- S2 non-reparse absolute path validation + PE32 x86 + CUI subsystem checks
- S3 native suspended CreateProcessW + stdio-only HANDLE_LIST + atomic JOB_LIST containment
- S4/S5/S6 versioned NDJSON stdio via deadlock-free per-generation reader thread + bounded scrubbed stderr
- S7 two-tier cancellation (Tier-1 queued cancel without killing active work; Tier-2 generation kill)
- 300s idle shutdown guarded against in-flight races + deterministic app teardown
"""
from __future__ import annotations

from collections import deque
import ctypes
import json
import os
import queue
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

from core.mtl_plugins import canonical_atlas_identity, scrub_secrets

PROTOCOL_VERSION = 1
MAX_REQUEST_BYTES = 65536
PIPE_BUFFER_SIZE = 65536
MAX_RESPONSE_BYTES = 131072
MAX_STDERR_BYTES = 16384
DEFAULT_IDLE_TIMEOUT_SEC = 300.0

_IMAGE_FILE_MACHINE_I386 = 0x014C
_IMAGE_NT_OPTIONAL_HDR32_MAGIC = 0x010B
_IMAGE_FILE_DLL = 0x2000
_IMAGE_SUBSYSTEM_WINDOWS_GUI = 2
_IMAGE_SUBSYSTEM_WINDOWS_CUI = 3
_FILE_ATTRIBUTE_REPARSE_POINT = 0x0400


class RequestCancelledError(ValueError):
    """Raised when a queued or active translation request is cancelled."""


class _AtlasApplicationError(ValueError):
    """Valid protocol response with ok=False (or pre-write size rejection); worker stays synchronized."""


def _is_reparse_point(path: Path) -> bool:
    if path.is_symlink():
        return True
    try:
        st = os.lstat(path)
    except OSError:
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)


def validate_no_reparse_points(path: Path, label: str) -> Path:
    """Reject symlinks, NTFS junctions, or any reparse point across path and all ancestors."""
    if not path.is_absolute():
        raise ValueError(f"{label} must be an absolute path.")
    for part in (path, *path.parents):
        if _is_reparse_point(part):
            raise ValueError(
                f"{label} path component '{part}' is a symlink or reparse point (rejected by DEC-25 S2)."
            )
    return path


def inspect_pe32_x86(path: Path, *, expect_dll: bool, require_cui: bool = False) -> None:
    """Validate that path is a regular PE32 x86 (0x014C) image with required subsystem/DLL flags."""
    try:
        with path.open("rb") as fh:
            header = fh.read(4096)
    except OSError as exc:
        raise ValueError(f"Cannot read PE binary '{path}': {exc}") from None

    if len(header) < 64 or header[:2] != b"MZ":
        raise ValueError(f"'{path}' is not a valid PE executable (missing MZ header).")
    e_lfanew = struct.unpack_from("<I", header, 0x3C)[0]
    if e_lfanew + 24 + 72 > len(header):
        try:
            with path.open("rb") as fh:
                fh.seek(e_lfanew)
                nt_hdr = fh.read(96)
        except OSError as exc:
            raise ValueError(f"Cannot read PE header of '{path}': {exc}") from None
    else:
        nt_hdr = header[e_lfanew : e_lfanew + 96]

    if len(nt_hdr) < 94 or nt_hdr[:4] != b"PE\x00\x00":
        raise ValueError(f"'{path}' has invalid PE signature.")

    machine, _num_sec, _ts, _sym_ptr, _num_sym, opt_size, characteristics = struct.unpack_from(
        "<HHIIIHH", nt_hdr, 4
    )
    if machine != _IMAGE_FILE_MACHINE_I386:
        raise ValueError(
            f"'{path}' is not 32-bit x86 (PE machine=0x{machine:04X}, expected 0x014C)."
        )
    if expect_dll and not (characteristics & _IMAGE_FILE_DLL):
        raise ValueError(f"'{path}' is missing PE DLL characteristic flag.")
    if not expect_dll and (characteristics & _IMAGE_FILE_DLL):
        raise ValueError(f"'{path}' is a DLL, expected an executable.")

    if opt_size < 70:
        raise ValueError(f"'{path}' has truncated PE optional header.")
    opt_magic = struct.unpack_from("<H", nt_hdr, 24)[0]
    if opt_magic != _IMAGE_NT_OPTIONAL_HDR32_MAGIC:
        raise ValueError(
            f"'{path}' is not PE32 (optional magic=0x{opt_magic:04X}, expected 0x010B)."
        )
    subsystem = struct.unpack_from("<H", nt_hdr, 24 + 68)[0]
    if require_cui and subsystem != _IMAGE_SUBSYSTEM_WINDOWS_CUI:
        if subsystem == _IMAGE_SUBSYSTEM_WINDOWS_GUI:
            raise ValueError(
                f"'{path}' is a Windows GUI executable (pythonw.exe); a 32-bit console python.exe (CUI) is required."
            )
        raise ValueError(f"'{path}' has unsupported PE subsystem {subsystem}; console CUI (3) is required.")


def validate_atlas_paths(python32_path: str, dll_dir: str) -> Tuple[Path, Path, Path]:
    """Validate 32-bit Python CUI executable and ATLAS directory/AtleCont.dll per DEC-25 S2."""
    py_str = (python32_path or "").strip()
    dir_str = (dll_dir or "").strip()
    if not py_str:
        raise ValueError("ATLAS 32-bit Python executable path is not configured.")
    if not dir_str:
        raise ValueError("ATLAS DLL directory is not configured.")

    py_path = validate_no_reparse_points(Path(py_str), "ATLAS 32-bit Python")
    dir_path = validate_no_reparse_points(Path(dir_str), "ATLAS DLL directory")
    if not py_path.is_file():
        raise ValueError(f"ATLAS 32-bit Python executable not found: '{py_path}'.")
    if not dir_path.is_dir():
        raise ValueError(f"ATLAS DLL directory not found: '{dir_path}'.")

    dll_path = dir_path / "AtleCont.dll"
    validate_no_reparse_points(dll_path, "AtleCont.dll")
    if not dll_path.is_file():
        raise ValueError(f"AtleCont.dll was not found inside '{dir_path}'.")

    inspect_pe32_x86(py_path, expect_dll=False, require_cui=True)
    inspect_pe32_x86(dll_path, expect_dll=True, require_cui=False)
    return py_path, dir_path, dll_path


if sys.platform == "win32":
    from ctypes import wintypes
    import msvcrt

    _HANDLE_FLAG_INHERIT = 0x00000001
    _STARTF_USESTDHANDLES = 0x00000100
    _CREATE_SUSPENDED = 0x00000004
    _CREATE_UNICODE_ENVIRONMENT = 0x00000400
    _EXTENDED_STARTUPINFO_PRESENT = 0x00080000
    _CREATE_NO_WINDOW = 0x08000000
    _PROC_THREAD_ATTRIBUTE_HANDLE_LIST = 0x00020002
    _PROC_THREAD_ATTRIBUTE_JOB_LIST = 0x0002000D
    _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    _JobObjectExtendedLimitInformation = 9

    class _SECURITY_ATTRIBUTES(ctypes.Structure):
        _fields_ = [
            ("nLength", wintypes.DWORD),
            ("lpSecurityDescriptor", ctypes.c_void_p),
            ("bInheritHandle", wintypes.BOOL),
        ]

    class _STARTUPINFOW(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("lpReserved", wintypes.LPWSTR),
            ("lpDesktop", wintypes.LPWSTR),
            ("lpTitle", wintypes.LPWSTR),
            ("dwX", wintypes.DWORD),
            ("dwY", wintypes.DWORD),
            ("dwXSize", wintypes.DWORD),
            ("dwYSize", wintypes.DWORD),
            ("dwXCountChars", wintypes.DWORD),
            ("dwYCountChars", wintypes.DWORD),
            ("dwFillAttribute", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("wShowWindow", wintypes.WORD),
            ("cbReserved2", wintypes.WORD),
            ("lpReserved2", ctypes.POINTER(ctypes.c_byte)),
            ("hStdInput", wintypes.HANDLE),
            ("hStdOutput", wintypes.HANDLE),
            ("hStdError", wintypes.HANDLE),
        ]

    class _STARTUPINFOEXW(ctypes.Structure):
        _fields_ = [
            ("StartupInfo", _STARTUPINFOW),
            ("lpAttributeList", ctypes.c_void_p),
        ]

    class _PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("hProcess", wintypes.HANDLE),
            ("hThread", wintypes.HANDLE),
            ("dwProcessId", wintypes.DWORD),
            ("dwThreadId", wintypes.DWORD),
        ]

    class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_uint64),
            ("WriteOperationCount", ctypes.c_uint64),
            ("OtherOperationCount", ctypes.c_uint64),
            ("ReadTransferCount", ctypes.c_uint64),
            ("WriteTransferCount", ctypes.c_uint64),
            ("OtherTransferCount", ctypes.c_uint64),
        ]

    class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", _IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    def _load_kernel32() -> ctypes.WinDLL:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreatePipe.argtypes = [
            ctypes.POINTER(wintypes.HANDLE),
            ctypes.POINTER(wintypes.HANDLE),
            ctypes.POINTER(_SECURITY_ATTRIBUTES),
            wintypes.DWORD,
        ]
        k32.CreatePipe.restype = wintypes.BOOL

        k32.SetHandleInformation.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD]
        k32.SetHandleInformation.restype = wintypes.BOOL

        k32.CreateJobObjectW.argtypes = [ctypes.POINTER(_SECURITY_ATTRIBUTES), wintypes.LPCWSTR]
        k32.CreateJobObjectW.restype = wintypes.HANDLE

        k32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        k32.SetInformationJobObject.restype = wintypes.BOOL

        k32.InitializeProcThreadAttributeList.argtypes = [
            ctypes.c_void_p,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(ctypes.c_size_t),
        ]
        k32.InitializeProcThreadAttributeList.restype = wintypes.BOOL

        k32.UpdateProcThreadAttribute.argtypes = [
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.c_size_t,
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        k32.UpdateProcThreadAttribute.restype = wintypes.BOOL

        k32.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
        k32.DeleteProcThreadAttributeList.restype = None

        k32.CreateProcessW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.LPWSTR,
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.BOOL,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.LPCWSTR,
            ctypes.POINTER(_STARTUPINFOEXW),
            ctypes.POINTER(_PROCESS_INFORMATION),
        ]
        k32.CreateProcessW.restype = wintypes.BOOL

        k32.IsProcessInJob.argtypes = [
            wintypes.HANDLE,
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.BOOL),
        ]
        k32.IsProcessInJob.restype = wintypes.BOOL

        k32.ResumeThread.argtypes = [wintypes.HANDLE]
        k32.ResumeThread.restype = wintypes.DWORD

        k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k32.TerminateProcess.restype = wintypes.BOOL

        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        return k32
else:
    msvcrt = None  # type: ignore[assignment]


class _WorkerHandle:
    """Own one worker generation's OS process/Job handles, pipe streams, and reader threads."""

    def __init__(
        self,
        *,
        generation: int,
        identity: str,
        stdin_file: Any,
        stdout_file: Any,
        stderr_file: Optional[Any],
        kill_fn: Callable[[], None],
    ) -> None:
        self.generation = generation
        self.identity = identity
        self.stdin_file = stdin_file
        self.stdout_file = stdout_file
        self.stderr_file = stderr_file
        self._kill_fn = kill_fn
        self.frame_queue: queue.Queue = queue.Queue()
        self._stderr_lock = threading.Lock()
        self._stderr_chunks: Deque[str] = deque()
        self._stderr_bytes: int = 0
        self._close_lock = threading.Lock()
        self._closed = False
        self._stdout_thread = threading.Thread(
            target=self._read_stdout_loop,
            name=f"MisoraAtlasStdout-{generation}",
            daemon=True,
        )
        self._stdout_thread.start()
        self._stderr_thread: Optional[threading.Thread] = None
        if self.stderr_file is not None:
            self._stderr_thread = threading.Thread(
                target=self._read_stderr_loop,
                name=f"MisoraAtlasStderr-{generation}",
                daemon=True,
            )
            self._stderr_thread.start()

    def _read_stdout_loop(self) -> None:
        try:
            while True:
                line = self.stdout_file.readline(MAX_RESPONSE_BYTES + 1)
                if not line:
                    self.frame_queue.put(("eof", None))
                    return
                if len(line) > MAX_RESPONSE_BYTES or not line.endswith(b"\n"):
                    self.frame_queue.put(("oversize", len(line)))
                    return
                self.frame_queue.put(("frame", line))
        except Exception as exc:
            self.frame_queue.put(("io_error", str(exc)))
        finally:
            try:
                self.stdout_file.close()
            except Exception:
                pass

    def _read_stderr_loop(self) -> None:
        try:
            while True:
                chunk = self.stderr_file.read(4096)
                if not chunk:
                    return
                text = scrub_secrets(chunk.decode("utf-8", errors="replace"))
                if not text:
                    continue
                with self._stderr_lock:
                    self._stderr_chunks.append(text)
                    self._stderr_bytes += len(text.encode("utf-8", errors="replace"))
                    while self._stderr_bytes > MAX_STDERR_BYTES and len(self._stderr_chunks) > 1:
                        removed = self._stderr_chunks.popleft()
                        self._stderr_bytes -= len(removed.encode("utf-8", errors="replace"))
        except Exception:
            return
        finally:
            try:
                self.stderr_file.close()
            except Exception:
                pass

    def get_stderr_tail(self) -> str:
        with self._stderr_lock:
            return "".join(self._stderr_chunks).strip()

    def terminate(self) -> None:
        with self._close_lock:
            if self._closed:
                return
            self._closed = True
        try:
            self._kill_fn()
        except Exception:
            pass
        try:
            self.stdin_file.close()
        except Exception:
            pass


def _spawn_win32_atlas_worker(
    generation: int,
    python32_path: str,
    dll_dir: str,
    worker_script: Path,
) -> _WorkerHandle:
    if sys.platform != "win32":
        raise ValueError("ATLAS V14 (32-bit Bridge) is only supported on Windows.")

    py_path, dir_path, _dll_path = validate_atlas_paths(python32_path, dll_dir)
    validate_no_reparse_points(worker_script, "ATLAS worker script")
    if not worker_script.is_file():
        raise ValueError(f"ATLAS worker script missing: '{worker_script}'.")

    k32 = _load_kernel32()
    sa = _SECURITY_ATTRIBUTES()
    sa.nLength = ctypes.sizeof(_SECURITY_ATTRIBUTES)
    sa.lpSecurityDescriptor = None
    sa.bInheritHandle = False

    h_in_r = wintypes.HANDLE()
    h_in_w = wintypes.HANDLE()
    h_out_r = wintypes.HANDLE()
    h_out_w = wintypes.HANDLE()
    h_err_r = wintypes.HANDLE()
    h_err_w = wintypes.HANDLE()

    h_job = None
    h_proc = None
    h_thread = None
    attr_list_initialized = False
    attr_buf = None
    owned_raw_handles: List[wintypes.HANDLE] = []
    owned_fds: List[int] = []
    owned_streams: List[Any] = []

    def _safe_close_handle(h: Any) -> None:
        if h is not None and getattr(h, "value", h):
            try:
                k32.CloseHandle(h)
            except Exception:
                pass

    try:
        for r_h, w_h in ((h_in_r, h_in_w), (h_out_r, h_out_w), (h_err_r, h_err_w)):
            if not k32.CreatePipe(ctypes.byref(r_h), ctypes.byref(w_h), ctypes.byref(sa), PIPE_BUFFER_SIZE):
                raise ctypes.WinError(ctypes.get_last_error())
            owned_raw_handles.extend([r_h, w_h])

        # Mark ONLY the three child-side pipe ends inheritable.
        for child_h in (h_in_r, h_out_w, h_err_w):
            if not k32.SetHandleInformation(child_h, _HANDLE_FLAG_INHERIT, _HANDLE_FLAG_INHERIT):
                raise ctypes.WinError(ctypes.get_last_error())

        h_job = k32.CreateJobObjectW(None, None)
        if not h_job:
            raise ctypes.WinError(ctypes.get_last_error())

        job_info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        job_info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(
            h_job,
            _JobObjectExtendedLimitInformation,
            ctypes.byref(job_info),
            ctypes.sizeof(job_info),
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        attr_size = ctypes.c_size_t(0)
        k32.InitializeProcThreadAttributeList(None, 2, 0, ctypes.byref(attr_size))
        if attr_size.value == 0:
            raise ctypes.WinError(ctypes.get_last_error())
        attr_buf = (ctypes.c_ubyte * attr_size.value)()
        attr_ptr = ctypes.cast(attr_buf, ctypes.c_void_p)
        if not k32.InitializeProcThreadAttributeList(attr_ptr, 2, 0, ctypes.byref(attr_size)):
            raise ctypes.WinError(ctypes.get_last_error())
        attr_list_initialized = True

        # Keep backing handle arrays alive until DeleteProcThreadAttributeList finishes.
        handle_list = (wintypes.HANDLE * 3)(h_in_r, h_out_w, h_err_w)
        if not k32.UpdateProcThreadAttribute(
            attr_ptr,
            0,
            _PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
            ctypes.byref(handle_list),
            ctypes.sizeof(handle_list),
            None,
            None,
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        job_list = (wintypes.HANDLE * 1)(h_job)
        if not k32.UpdateProcThreadAttribute(
            attr_ptr,
            0,
            _PROC_THREAD_ATTRIBUTE_JOB_LIST,
            ctypes.byref(job_list),
            ctypes.sizeof(job_list),
            None,
            None,
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        siex = _STARTUPINFOEXW()
        siex.StartupInfo.cb = ctypes.sizeof(_STARTUPINFOEXW)
        siex.StartupInfo.dwFlags = _STARTF_USESTDHANDLES
        siex.StartupInfo.hStdInput = h_in_r
        siex.StartupInfo.hStdOutput = h_out_w
        siex.StartupInfo.hStdError = h_err_w
        siex.lpAttributeList = attr_ptr

        pi = _PROCESS_INFORMATION()
        cmd_str = subprocess.list2cmdline([str(py_path), "-I", "-B", "-u", str(worker_script)])
        cmd_buf = ctypes.create_unicode_buffer(cmd_str)
        sys_root = os.environ.get("SystemRoot") or r"C:\Windows"
        env_buf = ctypes.create_unicode_buffer(f"SystemRoot={sys_root}\x00")
        flags = (
            _EXTENDED_STARTUPINFO_PRESENT
            | _CREATE_SUSPENDED
            | _CREATE_NO_WINDOW
            | _CREATE_UNICODE_ENVIRONMENT
        )

        ok = k32.CreateProcessW(
            str(py_path),
            cmd_buf,
            None,
            None,
            True,
            flags,
            env_buf,
            str(dir_path),
            ctypes.byref(siex),
            ctypes.byref(pi),
        )
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())

        h_proc = pi.hProcess
        h_thread = pi.hThread

        in_job = wintypes.BOOL(0)
        if not k32.IsProcessInJob(h_proc, h_job, ctypes.byref(in_job)) or not in_job.value:
            raise RuntimeError("CreateProcessW child failed IsProcessInJob verification.")

        if k32.ResumeThread(h_thread) == 0xFFFFFFFF:
            raise ctypes.WinError(ctypes.get_last_error())

        _safe_close_handle(h_thread)
        h_thread = None

        # Close child-side pipe handles immediately in parent.
        for child_h in (h_in_r, h_out_w, h_err_w):
            _safe_close_handle(child_h)
            if child_h in owned_raw_handles:
                owned_raw_handles.remove(child_h)

        # Transfer ownership of parent pipe handles once via open_osfhandle -> fdopen.
        fd_in = msvcrt.open_osfhandle(int(h_in_w.value), os.O_WRONLY | os.O_BINARY)
        owned_raw_handles.remove(h_in_w)
        owned_fds.append(fd_in)
        fd_out = msvcrt.open_osfhandle(int(h_out_r.value), os.O_RDONLY | os.O_BINARY)
        owned_raw_handles.remove(h_out_r)
        owned_fds.append(fd_out)
        fd_err = msvcrt.open_osfhandle(int(h_err_r.value), os.O_RDONLY | os.O_BINARY)
        owned_raw_handles.remove(h_err_r)
        owned_fds.append(fd_err)

        stdin_file = os.fdopen(fd_in, "wb", buffering=0)
        owned_fds.remove(fd_in)
        owned_streams.append(stdin_file)
        stdout_file = os.fdopen(fd_out, "rb", buffering=0)
        owned_fds.remove(fd_out)
        owned_streams.append(stdout_file)
        stderr_file = os.fdopen(fd_err, "rb", buffering=0)
        owned_fds.remove(fd_err)
        owned_streams.append(stderr_file)

        proc_ref = [h_proc]
        job_ref = [h_job]
        proc_lock = threading.Lock()

        def _kill() -> None:
            with proc_lock:
                p = proc_ref[0]
                j = job_ref[0]
                proc_ref[0] = None
                job_ref[0] = None
            if p:
                try:
                    k32.TerminateProcess(p, 1)
                except Exception:
                    pass
                _safe_close_handle(p)
            if j:
                _safe_close_handle(j)

        ident = canonical_atlas_identity(str(py_path), str(dir_path))
        return _WorkerHandle(
            generation=generation,
            identity=ident,
            stdin_file=stdin_file,
            stdout_file=stdout_file,
            stderr_file=stderr_file,
            kill_fn=_kill,
        )
    except Exception:
        if h_proc:
            try:
                k32.TerminateProcess(h_proc, 1)
            except Exception:
                pass
            _safe_close_handle(h_proc)
        if h_thread:
            _safe_close_handle(h_thread)
        if h_job:
            _safe_close_handle(h_job)
        for stream in owned_streams:
            try:
                stream.close()
            except Exception:
                pass
        for fd in owned_fds:
            try:
                os.close(fd)
            except Exception:
                pass
        for rem_h in owned_raw_handles:
            _safe_close_handle(rem_h)
        raise
    finally:
        if attr_list_initialized and attr_buf is not None:
            try:
                k32.DeleteProcThreadAttributeList(ctypes.cast(attr_buf, ctypes.c_void_p))
            except Exception:
                pass


class AtlasSupervisor:
    """App-owned persistent single-flight supervisor for the ATLAS V14 32-bit worker."""

    def __init__(
        self,
        *,
        idle_timeout_sec: float = DEFAULT_IDLE_TIMEOUT_SEC,
        worker_script: Optional[Path] = None,
        spawner: Optional[Callable[[int, str, str, Path], _WorkerHandle]] = None,
    ) -> None:
        self._cond = threading.Condition()
        self._busy: bool = False
        self._waiters: List[object] = []
        self._generation: int = 0
        self._idle_seq: int = 0
        self._req_id: int = 0
        self._idle_timeout_sec = max(1.0, float(idle_timeout_sec))
        self._idle_timer: Optional[threading.Timer] = None
        self._worker: Optional[_WorkerHandle] = None
        self._shutting_down: bool = False
        self._worker_script = worker_script or (Path(__file__).resolve().parent / "atlas_worker.py")
        self._spawner = spawner or _spawn_win32_atlas_worker

    def _cancel_idle_timer_locked(self) -> None:
        self._idle_seq += 1
        timer = self._idle_timer
        self._idle_timer = None
        if timer is not None:
            try:
                timer.cancel()
            except Exception:
                pass

    def _arm_idle_timer_locked(self) -> None:
        self._cancel_idle_timer_locked()
        if self._worker is None or self._shutting_down or self._busy:
            return
        gen = self._generation
        seq = self._idle_seq
        timer = threading.Timer(self._idle_timeout_sec, self._on_idle_timeout, args=(gen, seq))
        timer.daemon = True
        self._idle_timer = timer
        timer.start()

    def _on_idle_timeout(self, gen: int, seq: int) -> None:
        with self._cond:
            if self._busy or self._shutting_down or self._generation != gen or self._idle_seq != seq:
                return
            worker = self._worker
            self._worker = None
            self._generation += 1
            self._idle_timer = None
        if worker is not None:
            worker.terminate()

    def _terminate_worker_locked(self) -> Optional[_WorkerHandle]:
        self._cancel_idle_timer_locked()
        worker = self._worker
        self._worker = None
        self._generation += 1
        return worker

    def stop_worker(self, reason: str = "") -> None:
        """Stop any idle or mismatched worker without tearing down the supervisor permanently."""
        del reason
        with self._cond:
            worker = self._terminate_worker_locked()
        if worker is not None:
            worker.terminate()

    def shutdown(self) -> None:
        """Deterministically terminate active/idle workers and prevent future launches."""
        with self._cond:
            self._shutting_down = True
            worker = self._terminate_worker_locked()
            self._cond.notify_all()
        if worker is not None:
            worker.terminate()

    def _acquire_slot(self, cancel_event: Optional[threading.Event], deadline: float) -> int:
        token = object()
        with self._cond:
            self._waiters.append(token)
            try:
                while True:
                    if self._shutting_down:
                        raise RequestCancelledError("ATLAS supervisor is shutting down.")
                    if cancel_event is not None and cancel_event.is_set():
                        raise RequestCancelledError("Translation request cancelled while queued.")
                    rem = deadline - time.monotonic()
                    if rem <= 0:
                        raise TimeoutError("Timed out waiting for ATLAS worker slot.")
                    if not self._busy and self._waiters[0] is token:
                        self._waiters.pop(0)
                        self._busy = True
                        self._cancel_idle_timer_locked()
                        return self._generation
                    self._cond.wait(timeout=min(0.05, rem))
            except Exception:
                if token in self._waiters:
                    self._waiters.remove(token)
                self._cond.notify_all()
                raise

    def _release_slot(self) -> None:
        with self._cond:
            self._busy = False
            self._arm_idle_timer_locked()
            self._cond.notify_all()

    def _send_and_wait(
        self,
        worker: _WorkerHandle,
        op: str,
        payload: Dict[str, Any],
        *,
        deadline: float,
        cancel_event: Optional[threading.Event],
    ) -> Dict[str, Any]:
        with self._cond:
            self._req_id += 1
            req_id = self._req_id

        frame_obj = {"v": PROTOCOL_VERSION, "id": req_id, "op": op, **payload}
        encoded = json.dumps(frame_obj, ensure_ascii=True, separators=(",", ":")).encode("utf-8") + b"\n"
        if len(encoded) > MAX_REQUEST_BYTES:
            raise _AtlasApplicationError("ATLAS request exceeded 64 KiB protocol limit.")

        worker.stdin_file.write(encoded)
        worker.stdin_file.flush()

        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise RequestCancelledError("ATLAS translation cancelled.")
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise TimeoutError("ATLAS translation timed out.")
            try:
                kind, data = worker.frame_queue.get(timeout=min(0.05, rem))
            except queue.Empty:
                continue

            if kind == "eof":
                tail = worker.get_stderr_tail()
                suffix = f" ({tail[:240]})" if tail else ""
                raise RuntimeError(f"ATLAS worker exited unexpectedly{suffix}")
            if kind == "oversize":
                raise ValueError("ATLAS worker response exceeded 128 KiB protocol limit.")
            if kind == "io_error":
                raise RuntimeError(f"ATLAS worker pipe read error: {data}")
            if kind == "frame":
                resp = json.loads(data.decode("utf-8"))
                if not isinstance(resp, dict) or resp.get("v") != PROTOCOL_VERSION:
                    raise ValueError("Malformed ATLAS protocol response frame.")
                if resp.get("id") != req_id:
                    raise ValueError(f"ATLAS protocol response ID mismatch ({resp.get('id')} != {req_id}).")
                if not resp.get("ok"):
                    raise _AtlasApplicationError(scrub_secrets(str(resp.get("error") or "ATLAS worker error")))
                return resp

    def translate_span(
        self,
        text: str,
        *,
        python32_path: str,
        dll_dir: str,
        timeout_sec: float = 12.0,
        cancel_event: Optional[threading.Event] = None,
        consent_checker: Optional[Callable[[], None]] = None,
    ) -> str:
        """Execute one cp932-valid span through the persistent ATLAS worker with two-tier cancel."""
        if consent_checker is not None:
            consent_checker()
        if cancel_event is not None and cancel_event.is_set():
            raise RequestCancelledError("ATLAS translation cancelled.")

        budget = max(1.0, float(timeout_sec or 12.0))
        deadline = time.monotonic() + budget
        self._acquire_slot(cancel_event, deadline)

        kill_worker = False
        active_worker: Optional[_WorkerHandle] = None
        try:
            # Re-verify live consent immediately before spawn/warm reuse.
            if consent_checker is not None:
                consent_checker()
            if cancel_event is not None and cancel_event.is_set():
                raise RequestCancelledError("ATLAS translation cancelled.")

            target_ident = canonical_atlas_identity(python32_path, dll_dir)
            with self._cond:
                if self._shutting_down:
                    raise RequestCancelledError("ATLAS supervisor is shutting down.")
                active_worker = self._worker
                if active_worker is not None and active_worker.identity != target_ident:
                    stale = self._terminate_worker_locked()
                    active_worker = None
                else:
                    stale = None
            if stale is not None:
                stale.terminate()

            if active_worker is None:
                with self._cond:
                    if self._shutting_down:
                        raise RequestCancelledError("ATLAS supervisor is shutting down.")
                    self._generation += 1
                    gen = self._generation
                active_worker = self._spawner(gen, python32_path, dll_dir, self._worker_script)
                try:
                    if cancel_event is not None and cancel_event.is_set():
                        raise RequestCancelledError("ATLAS translation cancelled.")
                    if consent_checker is not None:
                        consent_checker()
                    with self._cond:
                        if self._shutting_down:
                            raise RequestCancelledError("ATLAS supervisor is shutting down.")
                        if self._generation != gen:
                            raise RequestCancelledError("ATLAS worker invalidated during startup.")
                        self._worker = active_worker
                    self._send_and_wait(
                        active_worker,
                        "hello",
                        {},
                        deadline=deadline,
                        cancel_event=cancel_event,
                    )
                except Exception:
                    kill_worker = True
                    raise

            # Re-verify live consent, cancellation, and active worker ownership right before translate.
            try:
                if cancel_event is not None and cancel_event.is_set():
                    raise RequestCancelledError("ATLAS translation cancelled.")
                if consent_checker is not None:
                    consent_checker()
                with self._cond:
                    if self._shutting_down or self._worker is not active_worker:
                        raise RequestCancelledError("ATLAS worker invalidated before translate.")
            except Exception:
                kill_worker = True
                raise

            try:
                resp = self._send_and_wait(
                    active_worker,
                    "translate",
                    {"text": text},
                    deadline=deadline,
                    cancel_event=cancel_event,
                )
            except _AtlasApplicationError:
                if cancel_event is not None and cancel_event.is_set():
                    kill_worker = True
                raise
            except Exception:
                # Any pipe/IO crash (BrokenPipeError/OSError), corrupt stdout (JSONDecodeError/
                # UnicodeDecodeError), protocol mismatch, EOF, timeout, or Tier-2 cancel evicts
                # the worker generation so a dead/desynchronized process is never reused.
                kill_worker = True
                raise

            out_text = resp.get("text")
            if not isinstance(out_text, str):
                kill_worker = True
                raise ValueError("ATLAS worker returned non-string translation.")
            return out_text
        finally:
            if kill_worker:
                with self._cond:
                    if self._worker is active_worker:
                        to_kill = self._terminate_worker_locked()
                    else:
                        to_kill = None
                if to_kill is not None:
                    to_kill.terminate()
                if active_worker is not None and active_worker is not to_kill:
                    active_worker.terminate()
            self._release_slot()


def _strip_outer_quotes(raw_path: str) -> str:
    s = (raw_path or "").strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        s = s[1:-1].strip()
    return s


def _is_safe_local_abs_path(raw: str) -> bool:
    """Lexically reject relative, device, UNC, or control-char paths before filesystem access."""
    if not isinstance(raw, str) or not raw:
        return False
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in raw):
        return False
    if raw.startswith("\\\\"):
        return False
    # Accept standard Windows drive paths (C:\...) or POSIX absolute paths.
    if len(raw) >= 3 and raw[0].isascii() and raw[0].isalpha() and raw[1] == ":" and raw[2] in ("\\", "/"):
        return True
    if sys.platform != "win32" and raw.startswith("/"):
        return True
    return False


def _precheck_inline_path(path: Path, label: str) -> Optional[str]:
    """Walk root-first distinguishing missing/unreadable paths from actual reparse points."""
    for part in (*reversed(path.parents), path):
        try:
            st = os.lstat(part)
        except FileNotFoundError:
            return f"{label} not found: '{path}'."
        except OSError as exc:
            return f"{label} is unreadable ('{part}'): {exc}"
        attrs = getattr(st, "st_file_attributes", 0)
        try:
            if part.is_symlink():
                return f"{label} path component '{part}' is a symlink or reparse point (rejected by DEC-25 S2)."
        except OSError as exc:
            return f"{label} is unreadable ('{part}'): {exc}"
        if attrs & _FILE_ATTRIBUTE_REPARSE_POINT:
            return f"{label} path component '{part}' is a symlink or reparse point (rejected by DEC-25 S2)."
    return None


def _is_dir_reparse_safe(path: Path) -> bool:
    """Validate parent chain root-first before globbing or descending."""
    if not _is_safe_local_abs_path(str(path)):
        return False
    try:
        for part in (*reversed(path.parents), path):
            st = os.lstat(part)
            if (getattr(st, "st_file_attributes", 0) & _FILE_ATTRIBUTE_REPARSE_POINT) or (
                part.is_symlink()
            ):
                return False
        return path.is_dir()
    except OSError:
        return False


def normalize_atlas_python_path(raw_path: str) -> Tuple[str, bool]:
    """Normalize outer quotes/whitespace and resolve a non-reparse Python dir to dir\\python.exe."""
    cleaned = _strip_outer_quotes(raw_path)
    if not cleaned or not _is_safe_local_abs_path(cleaned):
        return (cleaned, False)
    p = Path(cleaned)
    try:
        if not _is_dir_reparse_safe(p):
            return (cleaned, False)
        py_exe = p / "python.exe"
        validate_no_reparse_points(py_exe, "ATLAS 32-bit Python")
        if py_exe.is_file():
            return (str(py_exe), True)
    except (OSError, ValueError):
        return (cleaned, False)
    return (cleaned, False)


def validate_atlas_draft_inline(python32_path: str, dll_dir: str) -> Tuple[bool, str, str]:
    """Validate draft ATLAS paths inline without spawning a worker or mutating S1 consent."""
    norm_py, was_norm = normalize_atlas_python_path(python32_path)
    norm_dir = _strip_outer_quotes(dll_dir)
    if not norm_py and not norm_dir:
        return (False, norm_py, "Select or Auto-Detect 32-bit Python and ATLAS V14 directory.")
    if not norm_py:
        return (False, norm_py, "32-bit Python (.exe) path is required.")
    if not norm_dir:
        return (False, norm_py, "ATLAS V14 folder path is required.")

    if not _is_safe_local_abs_path(norm_py):
        return (False, norm_py, "ATLAS 32-bit Python must be a local absolute path (no relative/UNC/device paths).")
    if not _is_safe_local_abs_path(norm_dir):
        return (False, norm_py, "ATLAS DLL directory must be a local absolute path (no relative/UNC/device paths).")

    py_path = Path(norm_py)
    dir_path = Path(norm_dir)
    err = _precheck_inline_path(py_path, "ATLAS 32-bit Python")
    if err:
        return (False, norm_py, err)
    err = _precheck_inline_path(dir_path, "ATLAS DLL directory")
    if err:
        return (False, norm_py, err)
    err = _precheck_inline_path(dir_path / "AtleCont.dll", "AtleCont.dll")
    if err:
        return (False, norm_py, err)

    try:
        validate_atlas_paths(norm_py, norm_dir)
    except ValueError as exc:
        return (False, norm_py, str(exc))

    msg = "Valid PE32 x86 Python & AtleCont.dll verified."
    if was_norm:
        msg += " (normalized directory to python.exe)"
    return (True, norm_py, msg)


def _norm_dedup_key(path_str: str) -> str:
    return os.path.normcase(os.path.normpath(path_str))


def detect_atlas_candidates(*, py_launcher_timeout: float = 2.0) -> Tuple[List[str], List[str]]:
    """Discover PE32 x86 Python and ATLAS V14 candidates (read-only; never grants S1 trust)."""
    if sys.platform != "win32":
        return ([], [])

    import winreg

    create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    raw_py_candidates: List[Tuple[int, str]] = []
    raw_dir_candidates: List[str] = []

    def _expand_str(val: Any) -> str:
        if not isinstance(val, str):
            return ""
        return _strip_outer_quotes(os.path.expandvars(val))

    def _read_reg_python_keys(root_hive: Any, subkey: str, access_flags: int) -> None:
        try:
            with winreg.OpenKey(root_hive, subkey, 0, access_flags) as base_key:
                idx = 0
                while True:
                    try:
                        ver_name = winreg.EnumKey(base_key, idx)
                    except OSError:
                        break
                    idx += 1
                    is_32_hint = "-32" in ver_name.lower() or "wow6432node" in subkey.lower()
                    rank = 1 if is_32_hint else 2
                    install_sub = f"{subkey}\\{ver_name}\\InstallPath"
                    try:
                        with winreg.OpenKey(root_hive, install_sub, 0, access_flags) as ik:
                            for val_name in ("ExecutablePath", ""):
                                try:
                                    val, _vtype = winreg.QueryValueEx(ik, val_name)
                                except OSError:
                                    continue
                                expanded = _expand_str(val)
                                if not expanded:
                                    continue
                                if val_name == "":
                                    cand = str(Path(expanded) / "python.exe")
                                else:
                                    cand = expanded
                                raw_py_candidates.append((rank, cand))
                    except OSError:
                        continue
        except OSError:
            return

    wow32 = getattr(winreg, "KEY_WOW64_32KEY", 0)
    read_flag = winreg.KEY_READ

    # 1. Read-only registry lookup for 32-bit Python (first, zero subprocess spawn).
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for subkey in (
            r"SOFTWARE\Python\PythonCore",
            r"SOFTWARE\WOW6432Node\Python\PythonCore",
        ):
            _read_reg_python_keys(hive, subkey, read_flag)
            if wow32:
                _read_reg_python_keys(hive, subkey, read_flag | wow32)

    # 2. Standard local filesystem locations with pre-descent root-first reparse validation.
    local_app = _expand_str(os.environ.get("LOCALAPPDATA", ""))
    std_py_globs: List[Tuple[Path, str]] = []
    if local_app:
        std_py_globs.append((Path(local_app) / "Python", "pythoncore-*-32"))
        std_py_globs.append((Path(local_app) / "Programs" / "Python", "Python3*-32"))
    std_py_globs.append((Path("C:\\"), "Python3*-32"))
    std_py_globs.append((Path("C:\\Program Files (x86)"), "Python3*"))
    for base_dir, pattern in std_py_globs:
        if not _is_dir_reparse_safe(base_dir):
            continue
        try:
            for child in sorted(base_dir.glob(pattern)):
                if _is_dir_reparse_safe(child):
                    raw_py_candidates.append((1 if "-32" in child.name.lower() else 2, str(child / "python.exe")))
        except OSError:
            continue

    # 3. Verified absolute non-reparse Python Launcher ONLY (never bare "py").
    sys_root = _expand_str(os.environ.get("SystemRoot", ""))
    launcher_paths: List[Path] = []
    if sys_root:
        launcher_paths.append(Path(sys_root) / "py.exe")
    if local_app:
        launcher_paths.append(Path(local_app) / "Programs" / "Python" / "Launcher" / "py.exe")
    for launcher in launcher_paths:
        launcher_str = str(launcher)
        if not _is_safe_local_abs_path(launcher_str):
            continue
        try:
            validate_no_reparse_points(launcher, "Python Launcher")
            if not launcher.is_file():
                continue
        except (OSError, ValueError):
            continue
        try:
            proc = subprocess.run(
                [launcher_str, "-0p"],
                shell=False,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=max(0.5, float(py_launcher_timeout)),
                creationflags=create_no_window,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if proc.returncode != 0 or not proc.stdout:
            continue
        for line in proc.stdout.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            parts = stripped.split(None, 1)
            if len(parts) < 2:
                continue
            tag, path_part = parts[0], _strip_outer_quotes(parts[1])
            if not path_part:
                continue
            rank = 0 if ("*" in tag and "-32" in tag) else (0 if "-32" in tag else (1 if "*" in tag else 2))
            raw_py_candidates.append((rank, path_part))

    # Validate and deduplicate 32-bit Python candidates (PE32 x86 + CUI + non-reparse).
    valid_py: List[str] = []
    seen_py = set()
    for _rank, cand in sorted(raw_py_candidates, key=lambda item: (item[0], item[1].lower())):
        if not _is_safe_local_abs_path(cand):
            continue
        key = _norm_dedup_key(cand)
        if key in seen_py:
            continue
        try:
            p = validate_no_reparse_points(Path(cand), "ATLAS 32-bit Python")
            if not p.is_file():
                continue
            inspect_pe32_x86(p, expect_dll=False, require_cui=True)
        except (OSError, ValueError):
            continue
        seen_py.add(key)
        valid_py.append(str(p))

    # 4. Read-only registry lookup for ATLAS V14 directory.
    def _read_reg_atlas_path(root_hive: Any, subkey: str, access_flags: int) -> None:
        try:
            with winreg.OpenKey(root_hive, subkey, 0, access_flags) as key:
                for val_name in ("InstallLocation", "InstallDir", "Path", ""):
                    try:
                        val, _vtype = winreg.QueryValueEx(key, val_name)
                    except OSError:
                        continue
                    expanded = _expand_str(val)
                    if expanded:
                        raw_dir_candidates.append(expanded)
        except OSError:
            return

    def _read_reg_uninstall_atlas(root_hive: Any, subkey: str, access_flags: int) -> None:
        try:
            with winreg.OpenKey(root_hive, subkey, 0, access_flags) as base_key:
                idx = 0
                while True:
                    try:
                        entry_name = winreg.EnumKey(base_key, idx)
                    except OSError:
                        break
                    idx += 1
                    try:
                        with winreg.OpenKey(base_key, entry_name, 0, access_flags) as ek:
                            try:
                                disp, _ = winreg.QueryValueEx(ek, "DisplayName")
                            except OSError:
                                disp = ""
                            disp_s = str(disp or "").upper()
                            if "ATLAS" not in disp_s and "ATLAS" not in entry_name.upper():
                                continue
                            if "V14" not in disp_s and "V14" not in entry_name.upper():
                                continue
                            try:
                                loc, _ = winreg.QueryValueEx(ek, "InstallLocation")
                            except OSError:
                                continue
                            expanded = _expand_str(loc)
                            if expanded:
                                raw_dir_candidates.append(expanded)
                    except OSError:
                        continue
        except OSError:
            return

    for hive, subkey in (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\FUJITSU\ATLAS\V14"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\FUJITSU\ATLAS\V14"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\FUJITSU\ATLAS\V14"),
    ):
        _read_reg_atlas_path(hive, subkey, read_flag)
        if wow32:
            _read_reg_atlas_path(hive, subkey, read_flag | wow32)

    for hive, subkey in (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ):
        _read_reg_uninstall_atlas(hive, subkey, read_flag)
        if wow32:
            _read_reg_uninstall_atlas(hive, subkey, read_flag | wow32)

    # 5. Standard ATLAS V14 directories.
    pf86 = _expand_str(os.environ.get("ProgramFiles(x86)", ""))
    pf = _expand_str(os.environ.get("ProgramFiles", ""))
    for cand in (
        str(Path(pf86) / "ATLAS V14") if pf86 else "",
        str(Path(pf) / "ATLAS V14") if pf else "",
        r"C:\Program Files (x86)\ATLAS V14",
        r"C:\Program Files\ATLAS V14",
        r"D:\ATLAS V14",
    ):
        if cand:
            raw_dir_candidates.append(cand)

    # Validate and deduplicate ATLAS V14 directories (non-reparse dir + AtleCont.dll PE32 x86 DLL).
    valid_dirs: List[str] = []
    seen_dirs = set()
    for cand in raw_dir_candidates:
        if not _is_safe_local_abs_path(cand):
            continue
        key = _norm_dedup_key(cand)
        if key in seen_dirs:
            continue
        try:
            d = validate_no_reparse_points(Path(cand), "ATLAS DLL directory")
            if not d.is_dir():
                continue
            dll_path = validate_no_reparse_points(d / "AtleCont.dll", "AtleCont.dll")
            if not dll_path.is_file():
                continue
            inspect_pe32_x86(dll_path, expect_dll=True, require_cui=False)
        except (OSError, ValueError):
            continue
        seen_dirs.add(key)
        valid_dirs.append(str(d))

    return (valid_py, valid_dirs)
