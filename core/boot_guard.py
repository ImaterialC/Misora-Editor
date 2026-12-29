"""stdlib-only early-boot support for windowless Python launches.

Load this file directly (without importing the core package) before importing
Tk or application modules.  Null stdout is sent to os.devnull; null stderr is
replaced by an append-only crash log so import/Tk startup failures are retained.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any, Iterable, Optional


def application_directory() -> Path:
    """Keep writable state across single-file EXE extractions and upgrades."""
    if getattr(sys, "frozen", False):
        base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
        return Path(base) / "Misora"
    return Path(__file__).resolve().parents[1]


def console_requested(argv: Optional[Iterable[str]] = None) -> bool:
    """Whether the caller explicitly requested console-attached diagnostics."""
    values = list(sys.argv[1:] if argv is None else argv)
    return any(str(value).strip().lower() == "--console" for value in values)


def _open_crash_stream(path: Path):
    def open_log(target: Path):
        target.parent.mkdir(parents=True, exist_ok=True)
        return open(target, "a", encoding="utf-8", errors="backslashreplace", buffering=1)

    try:
        return open_log(path)
    except OSError:
        base = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir())
        return open_log(base / "Misora" / "misora_boot_crash.log")


class _LazyCrashStream:
    """Text stderr proxy that opens the boot log only when data is written."""

    encoding = "utf-8"
    errors = "backslashreplace"

    def __init__(self, path: Path):
        self._path = Path(path)
        self._stream = None

    @property
    def name(self) -> str:
        return str(self._path)

    @property
    def closed(self) -> bool:
        return bool(self._stream is not None and self._stream.closed)

    def _open(self):
        if self._stream is None:
            try:
                self._stream = _open_crash_stream(self._path)
                self._path = Path(self._stream.name)
            except Exception:
                return None
        return self._stream

    def write(self, value: Any) -> int:
        text = value if isinstance(value, str) else str(value)
        if not text:
            return 0
        stream = self._open()
        if stream is not None:
            try:
                return stream.write(text)
            except Exception:
                pass
        try:
            os.write(2, text.encode(self.encoding, errors=self.errors))
        except Exception:
            pass
        return len(text)

    def flush(self) -> None:
        if self._stream is not None:
            try:
                self._stream.flush()
            except Exception:
                pass

    def close(self) -> None:
        if self._stream is not None:
            try:
                self._stream.close()
            except Exception:
                pass

    def isatty(self) -> bool:
        return False

    def writable(self) -> bool:
        return True

    def fileno(self) -> int:
        if self._stream is None:
            raise OSError("lazy crash log has not been opened")
        return self._stream.fileno()


def guard_null_streams(crash_log_path: Path, stdout: Any = ..., stderr: Any = ...) -> tuple[Any, Any]:
    """Install safe streams when pythonw supplies None; return active stream pair."""
    current_out = sys.stdout if stdout is ... else stdout
    current_err = sys.stderr if stderr is ... else stderr
    if current_out is None:
        try:
            current_out = open(os.devnull, "w", encoding="utf-8", errors="replace")
        except Exception:
            current_out = None
        sys.stdout = current_out
    if current_err is None:
        current_err = _LazyCrashStream(Path(crash_log_path))
        sys.stderr = current_err
    return current_out, current_err


def write_early_crash(crash_log_path: Path, exc_type: Any, exc_value: Any, exc_tb: Any) -> None:
    """Best-effort append of an exception traceback before the Tk root exists."""
    try:
        with _open_crash_stream(Path(crash_log_path)) as stream:
            stream.write("\n[Misora early-boot crash]\n")
            traceback.print_exception(exc_type, exc_value, exc_tb, file=stream)
            stream.flush()
    except Exception:
        try:
            os.write(2, b"Misora early-boot crash; crash log could not be written.\n")
        except Exception:
            pass


def install_boot_guard(script_dir: Optional[Path] = None,
                       argv: Optional[Iterable[str]] = None) -> bool:
    """Guard pythonw streams and install a pre-Tk crash hook; return --console flag."""
    root = Path(script_dir or Path(__file__).resolve().parents[1])
    crash_path = root / "misora_boot_crash.log"
    _, stream = guard_null_streams(crash_path)
    try:
        import faulthandler

        # pythonw needs a live descriptor before the first native Tk call.
        # sys.stderr retains the stream for the lifetime of the guard.
        if isinstance(stream, _LazyCrashStream):
            stream = stream._open()
        if stream is not None:
            faulthandler.enable(file=stream)
    except Exception:
        pass
    previous_hook = sys.excepthook

    def _early_hook(exc_type: Any, exc_value: Any, exc_tb: Any) -> None:
        write_early_crash(crash_path, exc_type, exc_value, exc_tb)
        try:
            if previous_hook is not None:
                previous_hook(exc_type, exc_value, exc_tb)
        except Exception:
            pass

    sys.excepthook = _early_hook
    return console_requested(argv)


__all__ = ["application_directory", "console_requested", "guard_null_streams",
           "write_early_crash", "install_boot_guard"]
