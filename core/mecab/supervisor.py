#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mecab.supervisor — Supervised persistent Win32 mecab.exe host (DEC-26).

Self-contained (zero imports from core/mtl_plugins/atlas_supervisor.py).
Enforces DEC-26 S1/S2/S3:
- Live S1 consent_checker re-verification across all 4 probe/spawn/write boundaries.
- S2 non-reparse path validation (raw pre-normalization on user paths; segment-by-segment
  before '..' on -D filename outputs) + x86/x64 PE validation (mecab.exe CUI + adjacent
  libmecab.dll matching architecture).
- S3 native Win32 suspended CreateProcessW + STARTUPINFOEXW (HANDLE_LIST + JOB_LIST) +
  IsProcessInJob verification + 64 KiB CreatePipe buffers.
- Tracked cancellable -D metadata probe with immediate stdin close and WaitForSingleObject
  before reading exit code (accepting exit 0 or 1 when valid charset metadata is present).
- 16 KiB chunked stdout reads (no BufferedReader cross-thread close race), continuous
  bounded stderr drain, Tier-1 queued-only cancellation, and 120 s guarded idle timer.
"""
from __future__ import annotations

from collections import deque
import ctypes
from dataclasses import dataclass
import os
import queue
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Deque, List, Optional, Tuple

from core.mecab.config import canonical_mecab_identity
from core.mecab.formatter import extract_reading_from_features, parse_feature_csv

DEFAULT_IDLE_TIMEOUT_SEC = 120.0
DEFAULT_WARM_TIMEOUT_SEC = 2.0
DEFAULT_COLD_TIMEOUT_SEC = 5.0
DEFAULT_PROBE_TIMEOUT_SEC = 5.0

MECAB_BUFFER_SIZE = 65536
PIPE_BUFFER_SIZE = 65536
STDOUT_READ_CHUNK_SIZE = 16384

MAX_INPUT_BYTES = 32768
MAX_LINE_BYTES = 65536
MAX_TOKENS_PER_LINE = 16384
MAX_FRAME_BYTES = 2 * 1024 * 1024
MAX_STDERR_BYTES = 16384
MAX_PROBE_STDOUT_BYTES = 65536

_IMAGE_FILE_MACHINE_I386 = 0x014C
_IMAGE_FILE_MACHINE_AMD64 = 0x8664
_IMAGE_NT_OPTIONAL_HDR32_MAGIC = 0x010B
_IMAGE_NT_OPTIONAL_HDR64_MAGIC = 0x020B
_IMAGE_FILE_DLL = 0x2000
_IMAGE_SUBSYSTEM_WINDOWS_GUI = 2
_IMAGE_SUBSYSTEM_WINDOWS_CUI = 3
_FILE_ATTRIBUTE_REPARSE_POINT = 0x0400


class RequestCancelledError(ValueError):
    """Raised when a queued MeCab request or probe is cancelled."""


@dataclass(frozen=True)
class MecabProbeMetadata:
    """Validated metadata returned by mecab.exe -D."""

    charset: str
    effective_dic_identity: str
    dic_filenames: Tuple[str, ...] = ()


def normalize_mecab_charset(raw_charset: str) -> str:
    """Map MeCab -D charset name to canonical Python codec name."""
    norm = (raw_charset or "").strip().lower().replace("_", "-")
    if norm in ("utf-8", "utf8"):
        return "utf-8"
    if norm in ("shift-jis", "sjis", "cp932", "ms932", "shiftjis"):
        return "cp932"
    if norm in ("euc-jp", "eucjp"):
        return "euc-jp"
    raise ValueError(f"Unsupported MeCab dictionary charset: {raw_charset!r}")


def _is_reparse_point(path: Path) -> bool:
    if path.is_symlink():
        return True
    try:
        st = os.lstat(path)
    except OSError:
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)


def _split_raw_path_parts(raw_str: str) -> Tuple[str, List[str]]:
    """Split an absolute path into (anchor, raw_segments) without collapsing '..'."""
    s = raw_str.replace("/", os.sep)
    drive, tail = os.path.splitdrive(s)
    if drive:
        anchor = drive + (os.sep if tail.startswith(os.sep) else "")
        rest = tail.lstrip(os.sep)
    elif s.startswith(os.sep):
        anchor = os.sep
        rest = s.lstrip(os.sep)
    else:
        anchor = ""
        rest = s
    segments = [seg for seg in rest.split(os.sep) if seg and seg != "."]
    return anchor, segments


def _validate_win32_local_drive_path(raw_str: str, label: str) -> None:
    """Require a local drive-letter root (X:\\...) on Windows; reject UNC, device, and drive-relative paths."""
    s = raw_str.replace("/", "\\")
    if s.startswith("\\\\"):
        raise ValueError(
            f"{label} must be a local drive-letter path (UNC and device paths are rejected by DEC-26 S2)."
        )
    if not (len(s) >= 3 and s[0].isascii() and s[0].isalpha() and s[1] == ":" and s[2] == "\\"):
        raise ValueError(
            f"{label} must use an absolute local drive-letter root (e.g. C:\\...); drive-relative paths are rejected."
        )


def validate_raw_user_path_no_reparse(raw_path: str | Path, label: str) -> Path:
    """Validate a user-supplied path strictly before any normalization (DEC-26 S2).

    Rejects relative paths, raw '..' traversal segments, symlinks, and NTFS reparse points
    across every prefix component.
    """
    raw_str = str(raw_path or "").strip()
    if not raw_str:
        raise ValueError(f"{label} path is empty.")
    if "\x00" in raw_str:
        raise ValueError(f"{label} path contains NUL byte.")
    if sys.platform == "win32":
        _validate_win32_local_drive_path(raw_str, label)
    if not os.path.isabs(raw_str):
        raise ValueError(f"{label} must be an absolute path.")

    anchor, segments = _split_raw_path_parts(raw_str)
    if ".." in segments:
        raise ValueError(f"{label} must not contain '..' path traversal components (rejected by DEC-26 S2).")

    cur = Path(anchor) if anchor else Path(raw_str)
    if anchor and _is_reparse_point(cur):
        raise ValueError(f"{label} root '{cur}' is a symlink or reparse point (rejected by DEC-26 S2).")
    for seg in segments:
        cur = cur / seg
        if _is_reparse_point(cur):
            raise ValueError(
                f"{label} path component '{cur}' is a symlink or reparse point (rejected by DEC-26 S2)."
            )
    return cur


def validate_resolved_path_with_dotdot_no_reparse(raw_path: str | Path, label: str) -> Path:
    """Validate a -D filename path that may contain legitimate '..' segments (e.g. bin\\..\\dic).

    Validates every prefix component BEFORE stepping over any '..' segment (blocking
    symlink\\..\\real escapes), and validates the final normalized target and all ancestors.
    """
    raw_str = str(raw_path or "").strip()
    if not raw_str:
        raise ValueError(f"{label} path is empty.")
    if "\x00" in raw_str:
        raise ValueError(f"{label} path contains NUL byte.")
    if sys.platform == "win32":
        _validate_win32_local_drive_path(raw_str, label)
    if not os.path.isabs(raw_str):
        raise ValueError(f"{label} must be an absolute path: {raw_str!r}")

    anchor, segments = _split_raw_path_parts(raw_str)
    if not anchor:
        raise ValueError(f"{label} must have an absolute root: {raw_str!r}")

    root_p = Path(anchor)
    if _is_reparse_point(root_p):
        raise ValueError(f"{label} root '{root_p}' is a symlink or reparse point (rejected by DEC-26 S2).")

    stack: List[str] = []
    for seg in segments:
        if seg == "..":
            # Verify the directory we are stepping out of is not a symlink/reparse point.
            prefix = root_p.joinpath(*stack) if stack else root_p
            if _is_reparse_point(prefix):
                raise ValueError(
                    f"{label} path component '{prefix}' before '..' is a symlink or reparse point (rejected by DEC-26 S2)."
                )
            if not stack:
                raise ValueError(f"{label} path escapes filesystem root via '..': {raw_str!r}")
            stack.pop()
        else:
            stack.append(seg)
            prefix = root_p.joinpath(*stack)
            if _is_reparse_point(prefix):
                raise ValueError(
                    f"{label} path component '{prefix}' is a symlink or reparse point (rejected by DEC-26 S2)."
                )

    resolved = root_p.joinpath(*stack) if stack else root_p
    for part in (resolved, *resolved.parents):
        if _is_reparse_point(part):
            raise ValueError(
                f"{label} resolved component '{part}' is a symlink or reparse point (rejected by DEC-26 S2)."
            )
    return resolved


def inspect_pe_binary(path: Path, *, expect_dll: bool, require_cui: bool) -> int:
    """Validate that path is an x86 (0x014C) or x64 (0x8664) PE binary and return its machine code."""
    try:
        with path.open("rb") as fh:
            header = fh.read(4096)
    except OSError as exc:
        raise ValueError(f"Cannot read PE binary '{path}': {exc}") from None

    if len(header) < 64 or header[:2] != b"MZ":
        raise ValueError(f"'{path}' is not a valid PE binary (missing MZ header).")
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
        raise ValueError(
            f"'{path}' optional header magic 0x{opt_magic:04X} does not match architecture 0x{machine:04X}."
        )

    subsystem = struct.unpack_from("<H", nt_hdr, 24 + 68)[0]
    if require_cui and subsystem != _IMAGE_SUBSYSTEM_WINDOWS_CUI:
        if subsystem == _IMAGE_SUBSYSTEM_WINDOWS_GUI:
            raise ValueError(f"'{path}' is a Windows GUI executable; console CUI mecab.exe is required.")
        raise ValueError(f"'{path}' has unsupported PE subsystem {subsystem}; console CUI (3) is required.")

    return machine


def validate_mecab_paths(exe_path: str, dic_dir: str = "") -> Tuple[Path, Optional[Path], str]:
    """Validate mecab.exe, adjacent libmecab.dll, and explicit dic_dir or discovered mecabrc."""
    exe_str = (exe_path or "").strip()
    dic_str = (dic_dir or "").strip()
    if not exe_str:
        raise ValueError("mecab.exe path is not configured.")

    exe_p = validate_raw_user_path_no_reparse(exe_str, "mecab.exe")
    if not exe_p.is_file():
        raise ValueError(f"mecab.exe not found: '{exe_p}'.")

    exe_machine = inspect_pe_binary(exe_p, expect_dll=False, require_cui=True)

    # Validate adjacent libmecab.dll when present (may have GUI subsystem header; require matching machine + DLL flag).
    adj_dll = exe_p.parent / "libmecab.dll"
    if os.path.lexists(adj_dll):
        validate_raw_user_path_no_reparse(adj_dll, "libmecab.dll")
        if not adj_dll.is_file():
            raise ValueError(f"Adjacent libmecab.dll is not a regular file: '{adj_dll}'.")
        dll_machine = inspect_pe_binary(adj_dll, expect_dll=True, require_cui=False)
        if dll_machine != exe_machine:
            raise ValueError(
                f"Adjacent libmecab.dll architecture 0x{dll_machine:04X} does not match "
                f"mecab.exe architecture 0x{exe_machine:04X}."
            )

    if dic_str:
        dic_p = validate_raw_user_path_no_reparse(dic_str, "MeCab dictionary directory")
        if not dic_p.is_dir():
            raise ValueError(f"MeCab dictionary directory not found: '{dic_p}'.")
        sys_dic = dic_p / "sys.dic"
        validate_raw_user_path_no_reparse(sys_dic, "MeCab sys.dic")
        if not sys_dic.is_file():
            raise ValueError(f"sys.dic was not found inside '{dic_p}'.")
        return exe_p, dic_p, "NUL"

    # Empty dic_dir: probe bin\mecabrc then ..\etc\mecabrc without using '..' in user path validation.
    candidates = [exe_p.parent / "mecabrc"]
    if exe_p.parent.parent != exe_p.parent:
        candidates.append(exe_p.parent.parent / "etc" / "mecabrc")
    for cand in candidates:
        if os.path.lexists(cand):
            rc_p = validate_raw_user_path_no_reparse(cand, "mecabrc")
            if rc_p.is_file():
                return exe_p, None, str(rc_p)

    raise ValueError(
        "No MeCab dictionary directory configured and no mecabrc found next to mecab.exe or in ../etc/mecabrc."
    )


def parse_probe_output(
    raw_lines: List[bytes],
    exit_code: Optional[int],
    stderr_tail: str = "",
) -> MecabProbeMetadata:
    """Parse raw bytes from mecab.exe -D, validating charset, exit code (0/1), and all filenames."""
    raw_charset: Optional[str] = None
    raw_filename_bytes: List[bytes] = []

    for raw_line in raw_lines:
        stripped = raw_line.strip(b"\r\n")
        if not stripped:
            continue
        low = stripped.lower()
        if low.startswith(b"charset:"):
            val = stripped.split(b":", 1)[1].strip()
            raw_charset = val.decode("ascii", errors="strict")
        elif low.startswith(b"filename:"):
            val = stripped.split(b":", 1)[1].strip()
            if val:
                raw_filename_bytes.append(val)

    if not raw_charset:
        suffix = f" ({stderr_tail[:200]})" if stderr_tail else ""
        raise ValueError(f"mecab.exe -D did not report a valid charset (exit={exit_code}){suffix}.")

    charset = normalize_mecab_charset(raw_charset)
    if exit_code is not None and exit_code not in (0, 1):
        suffix = f" ({stderr_tail[:200]})" if stderr_tail else ""
        raise ValueError(f"mecab.exe -D exited with unexpected code {exit_code}{suffix}.")

    validated_paths: List[str] = []
    decode_order: List[str] = ["utf-8"]
    if charset not in decode_order:
        decode_order.append(charset)
    if sys.platform == "win32":
        decode_order.append("mbcs")
    if "cp932" not in decode_order:
        decode_order.append("cp932")

    for fn_bytes in raw_filename_bytes:
        decoded_str: Optional[str] = None
        for enc in decode_order:
            try:
                cand = fn_bytes.decode(enc, errors="strict").strip()
            except Exception:
                continue
            if cand:
                # Prefer a decoding that exists on disk if multiple codecs succeed
                if decoded_str is None:
                    decoded_str = cand
                try:
                    if os.path.lexists(cand):
                        decoded_str = cand
                        break
                except Exception:
                    pass
        if not decoded_str:
            raise ValueError("mecab.exe -D emitted an undecodable dictionary filename.")
        resolved = validate_resolved_path_with_dotdot_no_reparse(decoded_str, "MeCab dictionary file")
        if not resolved.is_file():
            raise ValueError(f"MeCab dictionary file reported by -D does not exist: '{resolved}'.")
        validated_paths.append(os.path.normcase(str(resolved)))

    if not validated_paths:
        raise ValueError("mecab.exe -D did not report any dictionary filename.")

    eff_dic_identity = "|".join(validated_paths)
    return MecabProbeMetadata(
        charset=charset,
        effective_dic_identity=eff_dic_identity,
        dic_filenames=tuple(validated_paths),
    )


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
    _WAIT_OBJECT_0 = 0x00000000
    _WAIT_TIMEOUT = 0x00000102
    _STILL_ACTIVE = 259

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

        k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k32.TerminateProcess.restype = wintypes.BOOL

        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        return k32
else:
    msvcrt = None  # type: ignore[assignment]


class _WorkerHandle:
    """Own one supervised process generation's OS handles, pipes, and chunked reader threads.

    Each reader thread owns and closes its own pipe stream in its finally block, avoiding
    cross-thread BufferedReader/FileIO close races and keeping terminate() non-blocking.
    """

    def __init__(
        self,
        *,
        generation: int,
        identity: str,
        stdin_file: Optional[Any],
        stdout_file: Any,
        stderr_file: Optional[Any],
        kill_fn: Callable[[], None],
        wait_exit_fn: Optional[Callable[..., Optional[int]]] = None,
        charset: str = "utf-8",
        effective_dic_identity: str = "",
        name_prefix: str = "MisoraMecab",
    ) -> None:
        self.generation = generation
        self.identity = identity
        self.charset = charset
        self.effective_dic_identity = effective_dic_identity
        self.stdin_file = stdin_file
        self.stdout_file = stdout_file
        self.stderr_file = stderr_file
        self._kill_fn = kill_fn
        self._wait_exit_fn = wait_exit_fn
        self.line_queue: queue.Queue = queue.Queue()
        self._stderr_lock = threading.Lock()
        self._stderr_chunks: Deque[bytes] = deque()
        self._stderr_bytes: int = 0
        self._close_lock = threading.Lock()
        self._closed = False

        self._stdout_thread = threading.Thread(
            target=self._read_stdout_loop,
            name=f"{name_prefix}Stdout-{generation}",
            daemon=True,
        )
        self._stdout_thread.start()
        self._stderr_thread: Optional[threading.Thread] = None
        if self.stderr_file is not None:
            self._stderr_thread = threading.Thread(
                target=self._read_stderr_loop,
                name=f"{name_prefix}Stderr-{generation}",
                daemon=True,
            )
            self._stderr_thread.start()

    def _read_stdout_loop(self) -> None:
        buf = bytearray()
        stream = self.stdout_file
        try:
            while True:
                chunk = stream.read(STDOUT_READ_CHUNK_SIZE)
                if not chunk:
                    if buf:
                        if len(buf) > MAX_LINE_BYTES:
                            self.line_queue.put(("oversize", len(buf)))
                        else:
                            self.line_queue.put(("line", bytes(buf)))
                        buf.clear()
                    self.line_queue.put(("eof", None))
                    return
                buf.extend(chunk)
                start = 0
                while True:
                    nl = buf.find(b"\n", start)
                    if nl == -1:
                        break
                    line_len = nl - start + 1
                    if line_len > MAX_LINE_BYTES:
                        self.line_queue.put(("oversize", line_len))
                        return
                    self.line_queue.put(("line", bytes(buf[start : nl + 1])))
                    start = nl + 1
                if start > 0:
                    del buf[:start]
                if len(buf) > MAX_LINE_BYTES:
                    self.line_queue.put(("oversize", len(buf)))
                    return
        except Exception as exc:
            self.line_queue.put(("io_error", str(exc)))
        finally:
            try:
                stream.close()
            except Exception:
                pass

    def _read_stderr_loop(self) -> None:
        stream = self.stderr_file
        if stream is None:
            return
        try:
            while True:
                chunk = stream.read(4096)
                if not chunk:
                    return
                with self._stderr_lock:
                    self._stderr_chunks.append(chunk)
                    self._stderr_bytes += len(chunk)
                    while self._stderr_bytes > MAX_STDERR_BYTES and len(self._stderr_chunks) > 1:
                        removed = self._stderr_chunks.popleft()
                        self._stderr_bytes -= len(removed)
        except Exception:
            return
        finally:
            try:
                stream.close()
            except Exception:
                pass

    def get_stderr_tail(self) -> str:
        with self._stderr_lock:
            raw = b"".join(self._stderr_chunks)
        return raw.decode("utf-8", errors="replace").strip()

    def close_stdin(self) -> None:
        stdin_f = self.stdin_file
        self.stdin_file = None
        if stdin_f is not None:
            try:
                stdin_f.close()
            except Exception:
                pass

    def wait_exit(
        self,
        timeout_sec: float,
        cancel_event: Optional[threading.Event] = None,
    ) -> Optional[int]:
        if self._wait_exit_fn is None:
            return 0
        try:
            return self._wait_exit_fn(max(0.0, float(timeout_sec)), cancel_event)
        except TypeError:
            return self._wait_exit_fn(max(0.0, float(timeout_sec)))

    def terminate(self, *, join_timeout: float = 0.0) -> None:
        with self._close_lock:
            if self._closed:
                return
            self._closed = True
        try:
            self._kill_fn()
        except Exception:
            pass
        self.close_stdin()
        if join_timeout > 0.0:
            deadline = time.monotonic() + float(join_timeout)
            for th in (self._stdout_thread, self._stderr_thread):
                if th is not None and th.is_alive():
                    rem = deadline - time.monotonic()
                    if rem > 0:
                        th.join(timeout=rem)


def _spawn_win32_process(
    generation: int,
    exe_p: Path,
    argv: List[str],
    identity: str,
    *,
    charset: str = "utf-8",
    effective_dic_identity: str = "",
    close_stdin_immediately: bool = False,
    name_prefix: str = "MisoraMecab",
) -> _WorkerHandle:
    """Spawn a Win32 child inside a KILL_ON_JOB_CLOSE Job Object with 64 KiB stdio pipes."""
    if sys.platform != "win32":
        raise ValueError("Supervised mecab.exe backend is only supported on Windows.")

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
            str(exe_p),
            cmd_buf,
            None,
            None,
            True,
            flags,
            env_buf,
            str(exe_p.parent),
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
            stdin_file = os.fdopen(fd_in, "wb", buffering=0)
            owned_fds.remove(fd_in)
            owned_streams.append(stdin_file)

        fd_out = msvcrt.open_osfhandle(int(h_out_r.value), os.O_RDONLY | os.O_BINARY)
        owned_raw_handles.remove(h_out_r)
        owned_fds.append(fd_out)
        fd_err = msvcrt.open_osfhandle(int(h_err_r.value), os.O_RDONLY | os.O_BINARY)
        owned_raw_handles.remove(h_err_r)
        owned_fds.append(fd_err)

        stdout_file = os.fdopen(fd_out, "rb", buffering=0)
        owned_fds.remove(fd_out)
        owned_streams.append(stdout_file)
        stderr_file = os.fdopen(fd_err, "rb", buffering=0)
        owned_fds.remove(fd_err)
        owned_streams.append(stderr_file)

        proc_lock = threading.Lock()
        proc_ref = [h_proc]
        job_ref = [h_job]
        killed_event = threading.Event()

        def _wait_exit(
            timeout_sec: float,
            cancel_event: Optional[threading.Event] = None,
        ) -> Optional[int]:
            deadline = time.monotonic() + max(0.0, float(timeout_sec))
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise RequestCancelledError("MeCab -D probe cancelled.")
                if killed_event.is_set():
                    return None
                with proc_lock:
                    p = proc_ref[0]
                    if not p:
                        return None
                    res = k32.WaitForSingleObject(p, 0)
                    if res == _WAIT_OBJECT_0:
                        code = wintypes.DWORD(0)
                        if k32.GetExitCodeProcess(p, ctypes.byref(code)):
                            val = int(code.value)
                            return None if val == _STILL_ACTIVE else val
                        return None
                    if res != _WAIT_TIMEOUT:
                        return None
                rem = deadline - time.monotonic()
                if rem <= 0.0:
                    raise TimeoutError("Timed out waiting for mecab.exe process exit.")
                step = min(0.025, rem)
                if cancel_event is not None:
                    if cancel_event.wait(timeout=step):
                        raise RequestCancelledError("MeCab -D probe cancelled.")
                else:
                    killed_event.wait(timeout=step)

        def _kill() -> None:
            killed_event.set()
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

        return _WorkerHandle(
            generation=generation,
            identity=identity,
            stdin_file=stdin_file,
            stdout_file=stdout_file,
            stderr_file=stderr_file,
            kill_fn=_kill,
            wait_exit_fn=_wait_exit,
            charset=charset,
            effective_dic_identity=effective_dic_identity,
            name_prefix=name_prefix,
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


def _spawn_win32_mecab_worker(
    generation: int,
    exe_p: Path,
    dic_p: Optional[Path],
    rc_arg: str,
    identity: str,
    probe_meta: MecabProbeMetadata,
) -> _WorkerHandle:
    argv = [str(exe_p), "-r", rc_arg]
    if dic_p is not None:
        argv.extend(["-d", str(dic_p)])
    argv.extend(["-b", str(MECAB_BUFFER_SIZE)])
    return _spawn_win32_process(
        generation=generation,
        exe_p=exe_p,
        argv=argv,
        identity=identity,
        charset=probe_meta.charset,
        effective_dic_identity=probe_meta.effective_dic_identity,
        close_stdin_immediately=False,
        name_prefix="MisoraMecabWorker",
    )


def _spawn_win32_mecab_probe(
    generation: int,
    exe_p: Path,
    dic_p: Optional[Path],
    rc_arg: str,
    identity: str,
) -> _WorkerHandle:
    argv = [str(exe_p), "-r", rc_arg]
    if dic_p is not None:
        argv.extend(["-d", str(dic_p)])
    argv.append("-D")
    return _spawn_win32_process(
        generation=generation,
        exe_p=exe_p,
        argv=argv,
        identity=identity,
        close_stdin_immediately=True,
        name_prefix="MisoraMecabProbe",
    )


class MecabSupervisor:
    """Persistent single-flight Win32 supervisor for mecab.exe (DEC-26 S1/S2/S3)."""

    def __init__(
        self,
        *,
        idle_timeout_sec: float = DEFAULT_IDLE_TIMEOUT_SEC,
        spawner: Optional[Callable[..., _WorkerHandle]] = None,
        prober: Optional[Callable[..., MecabProbeMetadata]] = None,
    ) -> None:
        self._cond = threading.Condition()
        self._busy: bool = False
        self._waiters: List[object] = []
        self._generation: int = 0
        self._idle_seq: int = 0
        self._idle_timeout_sec = max(1.0, float(idle_timeout_sec))
        self._idle_timer: Optional[threading.Timer] = None
        self._worker: Optional[_WorkerHandle] = None
        self._active_probe: Optional[_WorkerHandle] = None
        self._shutting_down: bool = False
        self._spawner = spawner
        self._prober = prober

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

    def _detach_active_locked(self) -> Tuple[Optional[_WorkerHandle], Optional[_WorkerHandle]]:
        self._cancel_idle_timer_locked()
        worker = self._worker
        self._worker = None
        probe = self._active_probe
        self._active_probe = None
        self._generation += 1
        return worker, probe

    def stop_worker(self, reason: str = "") -> None:
        """Non-blocking stop of any active/idle worker and any in-flight -D probe."""
        del reason
        with self._cond:
            worker, probe = self._detach_active_locked()
        if probe is not None:
            probe.terminate()
        if worker is not None:
            worker.terminate()

    def shutdown(self) -> None:
        """Deterministically terminate worker + probe and prevent future launches."""
        with self._cond:
            self._shutting_down = True
            worker, probe = self._detach_active_locked()
            self._cond.notify_all()
        if probe is not None:
            probe.terminate(join_timeout=0.5)
        if worker is not None:
            worker.terminate(join_timeout=0.5)

    def _acquire_slot(self, cancel_event: Optional[threading.Event], deadline: float) -> int:
        token = object()
        with self._cond:
            self._waiters.append(token)
            try:
                while True:
                    if self._shutting_down:
                        raise RequestCancelledError("MeCab supervisor is shutting down.")
                    if cancel_event is not None and cancel_event.is_set():
                        raise RequestCancelledError("MeCab request cancelled while queued.")
                    rem = deadline - time.monotonic()
                    if rem <= 0:
                        raise TimeoutError("Timed out waiting for MeCab worker slot.")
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

    def _run_probe_locked_slot(
        self,
        exe_path: str,
        dic_dir: str,
        *,
        consent_checker: Callable[[], None],
        cancel_event: Optional[threading.Event],
        timeout_sec: float = DEFAULT_PROBE_TIMEOUT_SEC,
    ) -> Tuple[Path, Optional[Path], str, MecabProbeMetadata]:
        """Execute a tracked, cancellable -D probe with S1 live consent checks before & after."""
        consent_checker()
        if self._prober is not None:
            meta = self._prober(exe_path, dic_dir, cancel_event=cancel_event, timeout_sec=timeout_sec)
            consent_checker()
            return Path(exe_path), (Path(dic_dir) if dic_dir else None), ("NUL" if dic_dir else ""), meta

        exe_p, dic_p, rc_arg = validate_mecab_paths(exe_path, dic_dir)
        ident = canonical_mecab_identity(str(exe_p), str(dic_p) if dic_p else "")

        with self._cond:
            if self._shutting_down:
                raise RequestCancelledError("MeCab supervisor is shutting down.")
            self._generation += 1
            gen = self._generation

        consent_checker()
        probe_handle = _spawn_win32_mecab_probe(gen, exe_p, dic_p, rc_arg, ident)
        with self._cond:
            if (
                self._shutting_down
                or self._generation != gen
                or (cancel_event is not None and cancel_event.is_set())
            ):
                probe_handle.terminate()
                raise RequestCancelledError("MeCab -D probe aborted.")
            self._active_probe = probe_handle

        deadline = time.monotonic() + max(0.5, float(timeout_sec))
        raw_lines: List[bytes] = []
        total_bytes = 0
        try:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise RequestCancelledError("MeCab -D probe cancelled.")
                with self._cond:
                    if self._shutting_down or self._active_probe is not probe_handle:
                        raise RequestCancelledError("MeCab -D probe aborted.")
                rem = deadline - time.monotonic()
                if rem <= 0:
                    raise TimeoutError("mecab.exe -D metadata probe timed out.")
                try:
                    kind, data = probe_handle.line_queue.get(timeout=min(0.05, rem))
                except queue.Empty:
                    continue

                if kind == "eof":
                    break
                if kind == "oversize":
                    raise ValueError("mecab.exe -D output exceeded line size limit.")
                if kind == "io_error":
                    raise RuntimeError(f"mecab.exe -D I/O error: {data}")
                if kind == "line":
                    total_bytes += len(data)
                    if total_bytes > MAX_PROBE_STDOUT_BYTES:
                        raise ValueError("mecab.exe -D stdout exceeded 64 KiB cap.")
                    raw_lines.append(data)

            rem = max(0.05, deadline - time.monotonic())
            exit_code = probe_handle.wait_exit(rem, cancel_event=cancel_event)
            if cancel_event is not None and cancel_event.is_set():
                raise RequestCancelledError("MeCab -D probe cancelled.")
            with self._cond:
                if self._shutting_down or self._active_probe is not probe_handle:
                    raise RequestCancelledError("MeCab -D probe aborted.")
            stderr_tail = probe_handle.get_stderr_tail()
            meta = parse_probe_output(raw_lines, exit_code, stderr_tail=stderr_tail)
            consent_checker()
            return exe_p, dic_p, rc_arg, meta
        finally:
            with self._cond:
                if self._active_probe is probe_handle:
                    self._active_probe = None
            probe_handle.terminate()

    def probe_dictionary_metadata(
        self,
        exe_path: str,
        dic_dir: str = "",
        *,
        consent_checker: Callable[[], None],
        cancel_event: Optional[threading.Event] = None,
        timeout_sec: float = DEFAULT_PROBE_TIMEOUT_SEC,
    ) -> MecabProbeMetadata:
        """Public single-flight -D metadata probe (enforcing S1 consent & S2 path validation)."""
        deadline = time.monotonic() + max(0.5, float(timeout_sec))
        self._acquire_slot(cancel_event, deadline)
        try:
            _, _, _, meta = self._run_probe_locked_slot(
                exe_path,
                dic_dir,
                consent_checker=consent_checker,
                cancel_event=cancel_event,
                timeout_sec=max(0.2, deadline - time.monotonic()),
            )
            return meta
        finally:
            self._release_slot()

    def _ensure_worker_in_slot(
        self,
        exe_path: str,
        dic_dir: str,
        *,
        consent_checker: Callable[[], None],
        cancel_event: Optional[threading.Event],
        deadline: float,
    ) -> Tuple[_WorkerHandle, bool]:
        """Return (worker, is_cold_spawn), checking S1 consent before & after probe/spawn."""
        ident = canonical_mecab_identity(exe_path, dic_dir)
        old_worker: Optional[_WorkerHandle] = None
        with self._cond:
            if self._shutting_down:
                raise RequestCancelledError("MeCab supervisor is shutting down.")
            if self._worker is not None and self._worker.identity == ident:
                return self._worker, False
            if self._worker is not None:
                old_worker = self._worker
                self._worker = None
                self._generation += 1

        if old_worker is not None:
            old_worker.terminate()

        # Cold start: run -D probe (checks consent before & after), then spawn worker
        rem = max(0.2, deadline - time.monotonic())
        exe_p, dic_p, rc_arg, meta = self._run_probe_locked_slot(
            exe_path,
            dic_dir,
            consent_checker=consent_checker,
            cancel_event=cancel_event,
            timeout_sec=min(DEFAULT_PROBE_TIMEOUT_SEC, rem),
        )

        with self._cond:
            if self._shutting_down:
                raise RequestCancelledError("MeCab supervisor is shutting down.")
            if cancel_event is not None and cancel_event.is_set():
                raise RequestCancelledError("MeCab request cancelled.")
            self._generation += 1
            gen = self._generation

        if self._spawner is not None:
            worker = self._spawner(gen, exe_path, dic_dir, meta)
        else:
            worker = _spawn_win32_mecab_worker(gen, exe_p, dic_p, rc_arg, ident, meta)

        # Boundary 3: re-verify live S1 consent immediately AFTER cold spawn and BEFORE first write!
        try:
            consent_checker()
        except Exception:
            worker.terminate()
            raise

        with self._cond:
            if (
                self._shutting_down
                or self._generation != gen
                or (cancel_event is not None and cancel_event.is_set())
            ):
                worker.terminate()
                raise RequestCancelledError("MeCab supervisor worker spawn aborted.")
            self._worker = worker
        return worker, True

    def ensure_worker_ready(
        self,
        exe_path: str,
        dic_dir: str = "",
        *,
        consent_checker: Callable[[], None],
        cancel_event: Optional[threading.Event] = None,
        timeout_sec: float = DEFAULT_COLD_TIMEOUT_SEC,
    ) -> MecabProbeMetadata:
        """Ensure the persistent worker for (exe_path, dic_dir) is probed and running, returning its metadata."""
        deadline = time.monotonic() + max(0.5, float(timeout_sec))
        self._acquire_slot(cancel_event, deadline)
        try:
            consent_checker()
            worker, _ = self._ensure_worker_in_slot(
                exe_path,
                dic_dir,
                consent_checker=consent_checker,
                cancel_event=cancel_event,
                deadline=deadline,
            )
            return MecabProbeMetadata(
                charset=worker.charset or "utf-8",
                effective_dic_identity=worker.effective_dic_identity,
            )
        finally:
            self._release_slot()

    def _evict_worker(self, worker: _WorkerHandle) -> None:
        with self._cond:
            if self._worker is worker:
                self._worker = None
                self._generation += 1
        worker.terminate()

    def tokenize_line(
        self,
        line: str,
        exe_path: str,
        dic_dir: str = "",
        *,
        consent_checker: Callable[[], None],
        cancel_event: Optional[threading.Event] = None,
        timeout_sec: Optional[float] = None,
    ) -> Tuple[List[Tuple[str, str]], MecabProbeMetadata]:
        """Tokenize one single-line string via supervised mecab.exe.

        Enforces live S1 consent across all 4 boundaries and Tier-1 queued-only cancellation
        (once written to stdin, the ~0.5 ms EOS frame completes naturally without killing the warm worker).
        """
        if not isinstance(line, str):
            raise ValueError("line must be a string.")
        if "\r" in line or "\n" in line or "\x00" in line:
            raise ValueError("tokenize_line rejects embedded CR, LF, or NUL characters.")

        slot_timeout = float(timeout_sec) if timeout_sec is not None else DEFAULT_COLD_TIMEOUT_SEC
        slot_deadline = time.monotonic() + max(0.5, slot_timeout)
        self._acquire_slot(cancel_event, slot_deadline)
        try:
            # Boundary 1: live S1 consent right after acquiring slot
            consent_checker()

            worker, is_cold = self._ensure_worker_in_slot(
                exe_path,
                dic_dir,
                consent_checker=consent_checker,
                cancel_event=cancel_event,
                deadline=slot_deadline,
            )

            charset = worker.charset or "utf-8"
            meta = MecabProbeMetadata(
                charset=charset,
                effective_dic_identity=worker.effective_dic_identity,
            )
            if not line:
                return [], meta

            try:
                encoded = line.encode(charset, errors="strict") + b"\n"
            except UnicodeEncodeError as exc:
                raise ValueError(f"Input text cannot be encoded as {charset}: {exc}") from None

            if len(encoded) - 1 > MAX_INPUT_BYTES:
                raise ValueError(f"MeCab input line exceeded {MAX_INPUT_BYTES} byte limit.")

            # Boundary 4: live S1 consent immediately BEFORE every stdin write
            consent_checker()

            io_budget = (
                float(timeout_sec)
                if timeout_sec is not None
                else (DEFAULT_COLD_TIMEOUT_SEC if is_cold else DEFAULT_WARM_TIMEOUT_SEC)
            )
            frame_deadline = time.monotonic() + max(0.2, io_budget)

            try:
                if worker.stdin_file is None:
                    raise RuntimeError("MeCab worker stdin is closed.")
                worker.stdin_file.write(encoded)
                worker.stdin_file.flush()
            except Exception as exc:
                self._evict_worker(worker)
                raise RuntimeError(f"Failed writing to mecab.exe stdin: {exc}") from None

            # Tier-1 queued-only cancel: do NOT abort or kill the warm worker mid-frame!
            rows: List[Tuple[str, str]] = []
            frame_bytes = 0
            try:
                while True:
                    rem = frame_deadline - time.monotonic()
                    if rem <= 0:
                        raise TimeoutError("mecab.exe tokenization timed out.")
                    try:
                        kind, data = worker.line_queue.get(timeout=min(0.05, rem))
                    except queue.Empty:
                        with self._cond:
                            if self._shutting_down:
                                raise RequestCancelledError("MeCab supervisor is shutting down.")
                        continue

                    if kind == "eof":
                        tail = worker.get_stderr_tail()
                        suffix = f" ({tail[:200]})" if tail else ""
                        raise RuntimeError(f"mecab.exe exited unexpectedly{suffix}")
                    if kind == "oversize":
                        raise ValueError(f"mecab.exe output line exceeded {MAX_LINE_BYTES} bytes.")
                    if kind == "io_error":
                        raise RuntimeError(f"mecab.exe stdout I/O error: {data}")
                    if kind == "line":
                        frame_bytes += len(data)
                        if frame_bytes > MAX_FRAME_BYTES:
                            raise ValueError(f"mecab.exe frame exceeded {MAX_FRAME_BYTES} byte cap.")
                        stripped = data.rstrip(b"\r\n")
                        if stripped == b"EOS":
                            break
                        if len(rows) >= MAX_TOKENS_PER_LINE:
                            raise ValueError(f"mecab.exe output exceeded {MAX_TOKENS_PER_LINE} tokens per line.")
                        try:
                            text_row = stripped.decode(charset, errors="strict")
                        except UnicodeDecodeError as exc:
                            raise ValueError(f"Failed decoding mecab.exe output as {charset}: {exc}") from None
                        if "\t" not in text_row:
                            raise ValueError(f"Malformed mecab.exe row (missing tab): {text_row[:80]!r}")
                        surface, feat_str = text_row.split("\t", 1)
                        cols = parse_feature_csv(feat_str)
                        reading = extract_reading_from_features(cols)
                        rows.append((surface, reading))
            except Exception:
                self._evict_worker(worker)
                raise

            return rows, meta
        finally:
            self._release_slot()
