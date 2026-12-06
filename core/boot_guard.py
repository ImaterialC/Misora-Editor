"""stdlib-only early-boot support for windowless Python launches.

Load this file directly (without importing the core package) before importing
Tk or application modules.  Null stdout is sent to os.devnull; null stderr is
replaced by an append-only crash log so import/Tk startup failures are retained.
"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path
from typing import Any, Iterable, Optional


def console_requested(argv: Optional[Iterable[str]] = None) -> bool:
    """Whether the caller explicitly requested console-attached diagnostics."""
    values = list(sys.argv[1:] if argv is None else argv)
    return any(str(value).strip().lower() == "--console" for value in values)


def _open_crash_stream(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    return open(path, "a", encoding="utf-8", errors="backslashreplace", buffering=1)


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
        try:
            current_err = _open_crash_stream(Path(crash_log_path))
        except Exception:
            current_err = None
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
    guard_null_streams(crash_path)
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


__all__ = ["console_requested", "guard_null_streams", "write_early_crash", "install_boot_guard"]
