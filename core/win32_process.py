"""Win32 PE validation and suspended, job-contained worker startup for native backends."""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
import os
from pathlib import Path
import struct
import subprocess
import sys
import threading
import time
from typing import Any, Callable, TypeVar

_Worker = TypeVar("_Worker")
_IMAGE_FILE_MACHINE_I386 = 0x014C
_IMAGE_FILE_MACHINE_AMD64 = 0x8664
_IMAGE_NT_OPTIONAL_HDR32_MAGIC = 0x010B
_IMAGE_NT_OPTIONAL_HDR64_MAGIC = 0x020B
_IMAGE_FILE_DLL = 0x2000
_IMAGE_SUBSYSTEM_WINDOWS_GUI = 2
_IMAGE_SUBSYSTEM_WINDOWS_CUI = 3
_FILE_ATTRIBUTE_REPARSE_POINT = 0x0400


def _is_reparse_point(path: Path) -> bool:
    if path.is_symlink():
        return True
    try:
        st = os.lstat(path)
    except OSError:
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)


def inspect_pe_image(
    path: Path, *, expect_dll: bool, require_cui: bool, x86_only: bool, gui_error: str
) -> int:
    """Validate the image and return its COFF machine code."""
    try:
        with path.open("rb") as fh:
            header = fh.read(4096)
    except OSError as exc:
        raise ValueError(f"Cannot read PE binary '{path}': {exc}") from None

    if len(header) < 64 or header[:2] != b"MZ":
        kind = "executable" if x86_only else "binary"
        raise ValueError(f"'{path}' is not a valid PE {kind} (missing MZ header).")
    e_lfanew = struct.unpack_from("<I", header, 0x3C)[0]
    if e_lfanew + 96 > len(header):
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
    if x86_only and machine != _IMAGE_FILE_MACHINE_I386:
        raise ValueError(
            f"'{path}' is not 32-bit x86 (PE machine=0x{machine:04X}, expected 0x014C)."
        )
    if machine not in (_IMAGE_FILE_MACHINE_I386, _IMAGE_FILE_MACHINE_AMD64):
        raise ValueError(
            f"'{path}' has unsupported PE architecture 0x{machine:04X} (expected x86 0x014C or x64 0x8664)."
        )
    if expect_dll and not (characteristics & _IMAGE_FILE_DLL):
        raise ValueError(f"'{path}' is missing PE DLL characteristic flag.")
    if not expect_dll and (characteristics & _IMAGE_FILE_DLL):
        raise ValueError(f"'{path}' is a DLL, expected an executable.")

    if opt_size < 70:
        raise ValueError(f"'{path}' has truncated PE optional header.")
    opt_magic = struct.unpack_from("<H", nt_hdr, 24)[0]
    expected_magic = (
        _IMAGE_NT_OPTIONAL_HDR32_MAGIC
        if machine == _IMAGE_FILE_MACHINE_I386
        else _IMAGE_NT_OPTIONAL_HDR64_MAGIC
    )
    if opt_magic != expected_magic:
        if x86_only:
            raise ValueError(
                f"'{path}' is not PE32 (optional magic=0x{opt_magic:04X}, expected 0x010B)."
            )
        raise ValueError(
            f"'{path}' optional header magic 0x{opt_magic:04X} does not match architecture 0x{machine:04X}."
        )

    subsystem = struct.unpack_from("<H", nt_hdr, 24 + 68)[0]
    if require_cui and subsystem != _IMAGE_SUBSYSTEM_WINDOWS_CUI:
        if subsystem == _IMAGE_SUBSYSTEM_WINDOWS_GUI:
            raise ValueError(f"'{path}' {gui_error}")
        raise ValueError(f"'{path}' has unsupported PE subsystem {subsystem}; console CUI (3) is required.")

    return machine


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
    _JobObjectBasicAccountingInformation = 1
    _JobObjectExtendedLimitInformation = 9
    _WAIT_OBJECT_0 = 0x00000000
    _WAIT_TIMEOUT = 0x00000102
    _WAIT_FAILED = 0xFFFFFFFF
    _STILL_ACTIVE = 259

    class _JOBOBJECT_BASIC_ACCOUNTING_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("TotalUserTime", ctypes.c_longlong),
            ("TotalKernelTime", ctypes.c_longlong),
            ("ThisPeriodTotalUserTime", ctypes.c_longlong),
            ("ThisPeriodTotalKernelTime", ctypes.c_longlong),
            ("TotalPageFaultCount", wintypes.DWORD),
            ("TotalProcesses", wintypes.DWORD),
            ("ActiveProcesses", wintypes.DWORD),
            ("TotalTerminatedProcesses", wintypes.DWORD),
        ]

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

        k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k32.WaitForSingleObject.restype = wintypes.DWORD

        k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k32.GetExitCodeProcess.restype = wintypes.BOOL

        k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k32.TerminateJobObject.restype = wintypes.BOOL

        k32.QueryInformationJobObject.argtypes = [
            wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
        ]
        k32.QueryInformationJobObject.restype = wintypes.BOOL

        k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k32.TerminateProcess.restype = wintypes.BOOL

        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        return k32
else:
    msvcrt = None  # type: ignore[assignment]


@dataclass(frozen=True)
class ProcessControl:
    """Operations on a worker's process and job handles, serialized against teardown."""
    kill: Callable[[], None]
    poll_exit: Callable[[], tuple[bool, int | None]]
    killed: threading.Event


def _poll_process_exit(k32: Any, process: Any) -> tuple[bool, int | None]:
    result = k32.WaitForSingleObject(process, 0)
    if result == _WAIT_TIMEOUT:
        return False, None
    if result in (_WAIT_FAILED, -1):
        raise ctypes.WinError(ctypes.get_last_error())
    if result != _WAIT_OBJECT_0:
        raise OSError(f"Unexpected process wait result {result}")
    code = wintypes.DWORD(0)
    if not k32.GetExitCodeProcess(process, ctypes.byref(code)):
        return True, None
    return True, None if code.value == _STILL_ACTIVE else int(code.value)


def spawn_contained_process(
    executable: Path,
    argv: list[str],
    cwd: Path,
    *,
    k32: Any,
    pipe_buffer_size: int,
    attach: Callable[[Any, Any, Any, ProcessControl], _Worker],
    close_stdin_immediately: bool = False,
    open_stdin_first: bool = False,
) -> _Worker:
    """Transfer streams and process control only after the backend attaches successfully."""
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
    owned_raw_handles: list[wintypes.HANDLE] = []
    owned_fds: list[int] = []
    owned_streams: list[Any] = []

    def _safe_close_handle(h: Any) -> None:
        if h is not None and getattr(h, "value", h):
            try:
                k32.CloseHandle(h)
            except Exception:
                pass

    def _terminate_and_close(process: Any, job: Any) -> None:
        # Termination is asynchronous. Keep both handles until the worker has
        # exited and the job reports no descendants still holding the cwd.
        try:
            if not process:
                return
            deadline = time.monotonic() + 1.0
            try:
                terminating_job = job and k32.TerminateJobObject(job, 1)
            except (AttributeError, OSError):
                terminating_job = False
            if not terminating_job:
                # KILL_ON_JOB_CLOSE also covers descendants if explicit kill failed.
                _safe_close_handle(job)
                job = None
                k32.TerminateProcess(process, 1)
            k32.WaitForSingleObject(process, max(0, int((deadline - time.monotonic()) * 1000)))
            info = _JOBOBJECT_BASIC_ACCOUNTING_INFORMATION()
            while job and k32.QueryInformationJobObject(
                job, _JobObjectBasicAccountingInformation, ctypes.byref(info), ctypes.sizeof(info), None
            ):
                remaining = deadline - time.monotonic()
                if not info.ActiveProcesses or remaining <= 0:
                    break
                time.sleep(min(0.01, remaining))
        except (AttributeError, OSError):
            # Always release the job and preserve an existing startup exception.
            pass
        finally:
            _safe_close_handle(job)
            _safe_close_handle(process)

    def _open_stream(fd: int, mode: str) -> Any:
        stream = os.fdopen(fd, mode, buffering=0)
        owned_fds.remove(fd)
        owned_streams.append(stream)
        return stream

    try:
        for r_h, w_h in ((h_in_r, h_in_w), (h_out_r, h_out_w), (h_err_r, h_err_w)):
            if not k32.CreatePipe(ctypes.byref(r_h), ctypes.byref(w_h), ctypes.byref(sa), pipe_buffer_size):
                raise ctypes.WinError(ctypes.get_last_error())
            owned_raw_handles.extend([r_h, w_h])

        # Only the child ends may be inherited.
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

        # Keep both backing arrays alive until DeleteProcThreadAttributeList.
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
        cmd_buf = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
        sys_root = os.environ.get("SystemRoot") or r"C:\Windows"
        env_buf = ctypes.create_unicode_buffer(f"SystemRoot={sys_root}\x00")
        flags = (
            _EXTENDED_STARTUPINFO_PRESENT
            | _CREATE_SUSPENDED
            | _CREATE_NO_WINDOW
            | _CREATE_UNICODE_ENVIRONMENT
        )

        ok = k32.CreateProcessW(
            str(executable),
            cmd_buf,
            None,
            None,
            True,
            flags,
            env_buf,
            str(cwd),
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

        # Drop the parent's copies of the child ends before transferring pipe ownership.
        for child_h in (h_in_r, h_out_w, h_err_w):
            _safe_close_handle(child_h)
            if child_h in owned_raw_handles:
                owned_raw_handles.remove(child_h)

        if close_stdin_immediately:
            _safe_close_handle(h_in_w)
            if h_in_w in owned_raw_handles:
                owned_raw_handles.remove(h_in_w)
            stdin_file = None
        else:
            fd_in = msvcrt.open_osfhandle(int(h_in_w.value), os.O_WRONLY | os.O_BINARY)
            owned_raw_handles.remove(h_in_w)
            owned_fds.append(fd_in)
            # MeCab opens stdin first. ATLAS acquires all descriptors before fdopen.
            if open_stdin_first:
                stdin_file = _open_stream(fd_in, "wb")

        fd_out = msvcrt.open_osfhandle(int(h_out_r.value), os.O_RDONLY | os.O_BINARY)
        owned_raw_handles.remove(h_out_r)
        owned_fds.append(fd_out)
        fd_err = msvcrt.open_osfhandle(int(h_err_r.value), os.O_RDONLY | os.O_BINARY)
        owned_raw_handles.remove(h_err_r)
        owned_fds.append(fd_err)

        if not close_stdin_immediately and not open_stdin_first:
            stdin_file = _open_stream(fd_in, "wb")
        stdout_file = _open_stream(fd_out, "rb")
        stderr_file = _open_stream(fd_err, "rb")

        proc_lock = threading.Lock()
        proc_ref = [h_proc]
        job_ref = [h_job]
        killed_event = threading.Event()

        def _poll_exit() -> tuple[bool, int | None]:
            """Return (finished, exit_code), using None when the code is unavailable."""
            with proc_lock:
                p = proc_ref[0]
                if not p:
                    return True, None
                return _poll_process_exit(k32, p)

        def _kill() -> None:
            killed_event.set()
            with proc_lock:
                p = proc_ref[0]
                j = job_ref[0]
                proc_ref[0] = None
                job_ref[0] = None
            _terminate_and_close(p, j)

        control = ProcessControl(_kill, _poll_exit, killed_event)
        return attach(stdin_file, stdout_file, stderr_file, control)
    except Exception:
        _terminate_and_close(h_proc, h_job)
        _safe_close_handle(h_thread)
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
