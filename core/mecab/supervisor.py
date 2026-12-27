#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mecab.supervisor — Supervised persistent Win32 mecab.exe host (DEC-26).

Shares Win32 process containment with ATLAS via core.win32_process.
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
from dataclasses import dataclass
import os
import queue
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Deque, List, Optional, Tuple

from core.mecab.config import canonical_mecab_identity
from core.mecab.formatter import extract_reading_from_features, parse_feature_csv
from core.win32_process import (
    ProcessControl,
    _is_reparse_point,
    inspect_pe_image,
    msvcrt as msvcrt,
    spawn_contained_process,
)

if sys.platform == "win32":
    from core.win32_process import _load_kernel32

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
    return inspect_pe_image(
        path, expect_dll=expect_dll, require_cui=require_cui, x86_only=False,
        gui_error="is a Windows GUI executable; console CUI mecab.exe is required.",
    )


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

    def attach(stdin_file: Any, stdout_file: Any, stderr_file: Any, control: ProcessControl) -> _WorkerHandle:
        def _wait_exit(
            timeout_sec: float,
            cancel_event: Optional[threading.Event] = None,
        ) -> Optional[int]:
            deadline = time.monotonic() + max(0.0, float(timeout_sec))
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise RequestCancelledError("MeCab -D probe cancelled.")
                if control.killed.is_set():
                    return None
                done, code = control.poll_exit()
                if done:
                    return code
                rem = deadline - time.monotonic()
                if rem <= 0.0:
                    raise TimeoutError("Timed out waiting for mecab.exe process exit.")
                step = min(0.025, rem)
                if cancel_event is not None:
                    if cancel_event.wait(timeout=step):
                        raise RequestCancelledError("MeCab -D probe cancelled.")
                else:
                    control.killed.wait(timeout=step)

        return _WorkerHandle(
            generation=generation,
            identity=identity,
            stdin_file=stdin_file,
            stdout_file=stdout_file,
            stderr_file=stderr_file,
            kill_fn=control.kill,
            wait_exit_fn=_wait_exit,
            charset=charset,
            effective_dic_identity=effective_dic_identity,
            name_prefix=name_prefix,
        )

    return spawn_contained_process(
        exe_p, argv, exe_p.parent,
        k32=_load_kernel32(), pipe_buffer_size=PIPE_BUFFER_SIZE, attach=attach,
        close_stdin_immediately=close_stdin_immediately, open_stdin_first=True,
    )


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
