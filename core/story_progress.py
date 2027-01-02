"""Pure-stdlib TTY-aware static single-line terminal progress bars, spinners and stage trackers."""
from __future__ import annotations

import os
import re
import shutil
import sys
import threading
import time
import unicodedata
from contextlib import contextmanager

_SPIN_UNICODE = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
_SPIN_ASCII = ("|", "/", "-", "\\")
_CTRL_RE = re.compile(r"[\r\n\t\x00-\x1f\x7f]+")


def _can_encode(stream, sample: str) -> bool:
    encoding = getattr(stream, "encoding", None) or "utf-8"
    try:
        sample.encode(encoding)
        return True
    except (LookupError, UnicodeEncodeError):
        return False


def _is_tty(stream) -> bool:
    try:
        return bool(stream is not None and stream.isatty())
    except (AttributeError, OSError, ValueError):
        return False


def _enable_vt_mode(stream) -> bool:
    """Enable ANSI VT100 clear-line support on Windows console TTYs when available."""
    if not _is_tty(stream):
        return False
    if os.name != "nt":
        return True
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        std_err = -12
        std_out = -11
        handle_id = std_out if stream is sys.stdout else std_err
        handle = kernel32.GetStdHandle(handle_id)
        if not handle or handle == ctypes.c_void_p(-1).value:
            return False
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        if mode.value & ENABLE_VIRTUAL_TERMINAL_PROCESSING:
            return True
        return bool(kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING))
    except Exception:
        return False


def _use_safe_unicode(stream, vt_enabled: bool, sample: str) -> bool:
    """Use Unicode glyphs only when encoding supports them AND terminal will not double-width wrap."""
    if not _can_encode(stream, sample):
        return False
    if os.name == "nt" and not vt_enabled and not os.environ.get("WT_SESSION"):
        # Legacy Windows ConHost with CJK codepages renders █/░/⠋/· as 2-col wide, causing line wrap.
        return False
    return True


def _sanitize_inline(text: str) -> str:
    return _CTRL_RE.sub(" ", str(text)).strip()


def _char_width(ch: str, *, ambiguous_wide: bool = False) -> int:
    if unicodedata.combining(ch):
        return 0
    ea = unicodedata.east_asian_width(ch)
    if ea in ("W", "F"):
        return 2
    if ambiguous_wide and ea == "A":
        return 2
    return 1


def _display_width(text: str, *, ambiguous_wide: bool = False) -> int:
    return sum(_char_width(ch, ambiguous_wide=ambiguous_wide) for ch in text)


def format_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours:d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _terminal_width() -> int:
    try:
        return max(40, shutil.get_terminal_size((80, 24)).columns)
    except (OSError, ValueError):
        return 80


def _clamp_line(text: str, width: int, *, ambiguous_wide: bool = False, ellipsis: str = "…") -> str:
    """Clamp text strictly to <= width - 2 terminal columns so a redraw NEVER wraps onto a new line."""
    clean = _sanitize_inline(text)
    limit = max(20, int(width) - 2)
    if _display_width(clean, ambiguous_wide=ambiguous_wide) <= limit:
        return clean
    ell_w = _display_width(ellipsis, ambiguous_wide=ambiguous_wide)
    budget = max(1, limit - ell_w) if limit > ell_w + 1 else limit
    out: list[str] = []
    used = 0
    for ch in clean:
        w = _char_width(ch, ambiguous_wide=ambiguous_wide)
        if used + w > budget:
            break
        out.append(ch)
        used += w
    return "".join(out) + (ellipsis if limit > ell_w + 1 else "")


class ProgressBar:
    """Static single-line TTY progress bar on stderr with zero wrapping and zero stdout pollution."""

    def __init__(
        self,
        total: int,
        label: str = "",
        *,
        unit: str = "",
        stream=None,
        min_interval: float = 0.08,
        bar_width: int = 20,
        leave: bool = False,
    ) -> None:
        self.total = max(0, int(total))
        self.label = _sanitize_inline(label)
        self.unit = _sanitize_inline(unit)
        self.stream = sys.stderr if stream is None else stream
        self.min_interval = max(0.01, float(min_interval))
        self.bar_width = max(8, int(bar_width))
        self.leave = leave
        self.current = 0
        self.detail = ""
        self._tty = _is_tty(self.stream)
        self._vt = _enable_vt_mode(self.stream) if self._tty else False
        self._unicode = _use_safe_unicode(self.stream, self._vt, "█░·…")
        self._ambiguous_wide = bool(os.name == "nt" and not os.environ.get("WT_SESSION"))
        self._start = time.monotonic()
        self._last_draw = 0.0
        self._last_cols = 0
        self._closed = False
        self._lock = threading.Lock()

    def __enter__(self) -> "ProgressBar":
        self._start = time.monotonic()
        self._render(force=True)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close(clear=not self.leave or exc_type is not None)

    def advance(self, step: int = 1, *, detail: str | None = None, label: str | None = None) -> None:
        with self._lock:
            self.current += step
            if detail is not None:
                self.detail = _sanitize_inline(detail)
            if label is not None:
                self.label = _sanitize_inline(label)
            self._render(force=self.total > 0 and self.current >= self.total)

    def update(self, current: int, *, total: int | None = None, detail: str | None = None,
               label: str | None = None) -> None:
        with self._lock:
            self.current = max(0, int(current))
            if total is not None:
                self.total = max(0, int(total))
            if detail is not None:
                self.detail = _sanitize_inline(detail)
            if label is not None:
                self.label = _sanitize_inline(label)
            self._render(force=self.total > 0 and self.current >= self.total)

    def format_line(self, *, width: int | None = None) -> str:
        elapsed = max(0.0, time.monotonic() - self._start)
        sep = " · " if self._unicode else " | "
        fill = "█" if self._unicode else "#"
        empty = "░" if self._unicode else "-"
        ell = "…" if self._unicode else "..."
        if self.total > 0:
            ratio = min(1.0, max(0.0, self.current / self.total))
            filled = int(round(ratio * self.bar_width))
            bar = fill * filled + empty * (self.bar_width - filled)
            pct = int(round(ratio * 100))
            count = f"{self.current:,}/{self.total:,}"
            if self.unit:
                count = f"{count} {self.unit}"
            parts = [f"[{bar}] {pct:>3d}% ({count})", format_duration(elapsed)]
            if self.current > 0 and self.current < self.total and elapsed >= 0.25:
                rate = self.current / elapsed
                eta = (self.total - self.current) / rate if rate > 0 else 0.0
                parts.append(f"ETA {format_duration(eta)}")
        else:
            frames = _SPIN_UNICODE if self._unicode else _SPIN_ASCII
            frame = frames[int(elapsed * 10) % len(frames)]
            count = f"{self.current:,}" + (f" {self.unit}" if self.unit else "")
            parts = [f"[{frame}] ({count})", format_duration(elapsed)]
        if self.label:
            parts.append(self.label)
        if self.detail:
            parts.append(self.detail)
        line = sep.join(parts)
        return _clamp_line(line, width or _terminal_width(), ambiguous_wide=self._ambiguous_wide, ellipsis=ell)

    def _write_single_line(self, line: str, *, newline: bool = False) -> None:
        term_w = _terminal_width()
        cur_cols = _display_width(line, ambiguous_wide=self._ambiguous_wide)
        if self._vt:
            payload = "\r\x1b[2K" + line + ("\n" if newline else "")
        else:
            max_pad = max(0, (term_w - 2) - cur_cols)
            pad = min(max_pad, max(0, self._last_cols - cur_cols))
            payload = "\r" + line + (" " * pad) + ("\n" if newline else "")
        self._last_cols = min(term_w - 2, cur_cols)
        try:
            self.stream.write(payload)
            self.stream.flush()
        except OSError:
            pass

    def _render(self, *, force: bool = False) -> None:
        if self._closed or not self._tty:
            return
        now = time.monotonic()
        if not force and (now - self._last_draw) < self.min_interval:
            return
        self._last_draw = now
        self._write_single_line(self.format_line())

    def close(self, *, clear: bool = True) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if not self._tty:
                return
            try:
                if clear:
                    if self._vt:
                        self.stream.write("\r\x1b[2K")
                    else:
                        clear_cols = min(_terminal_width() - 2, self._last_cols)
                        self.stream.write("\r" + (" " * max(0, clear_cols)) + "\r")
                    self.stream.flush()
                else:
                    self._write_single_line(self.format_line(), newline=True)
            except OSError:
                pass


class Spinner:
    """Static single-line animated elapsed/timeout spinner for indeterminate waits."""

    def __init__(
        self,
        label: str,
        *,
        timeout: float | None = None,
        stream=None,
        min_interval: float = 0.1,
        auto_tick: bool = False,
        cancel_hint: bool = False,
    ) -> None:
        self.label = _sanitize_inline(label)
        self.timeout = float(timeout) if timeout is not None else None
        self.stream = sys.stderr if stream is None else stream
        self.min_interval = max(0.05, float(min_interval))
        self.auto_tick = auto_tick
        self.cancel_hint = cancel_hint
        self.detail = ""
        self._tty = _is_tty(self.stream)
        self._vt = _enable_vt_mode(self.stream) if self._tty else False
        self._unicode = _use_safe_unicode(self.stream, self._vt, "⠋·…")
        self._ambiguous_wide = bool(os.name == "nt" and not os.environ.get("WT_SESSION"))
        self._start = time.monotonic()
        self._last_draw = 0.0
        self._last_cols = 0
        self._closed = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def __enter__(self) -> "Spinner":
        self._start = time.monotonic()
        self.tick(force=True)
        if self.auto_tick and self._tty:
            self._thread = threading.Thread(target=self._loop, name="misora-story-spinner", daemon=True)
            self._thread.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _loop(self) -> None:
        while not self._stop.wait(self.min_interval):
            self.tick()

    def format_line(self, *, width: int | None = None) -> str:
        elapsed = max(0.0, time.monotonic() - self._start)
        frames = _SPIN_UNICODE if self._unicode else _SPIN_ASCII
        frame = frames[int(elapsed * 10) % len(frames)]
        sep = " · " if self._unicode else " | "
        ell = "…" if self._unicode else "..."
        clock = format_duration(elapsed)
        if self.timeout is not None and self.timeout > 0:
            clock = f"{clock} / {format_duration(self.timeout)}"
        parts = [f"[{frame}] {clock}"]
        if self.label:
            parts.append(self.label)
        if self.detail:
            parts.append(self.detail)
        if self.cancel_hint:
            parts.append("Ctrl+C to cancel")
        return _clamp_line(sep.join(parts), width or _terminal_width(), ambiguous_wide=self._ambiguous_wide, ellipsis=ell)

    def tick(self, detail: str | None = None, *, label: str | None = None, force: bool = False) -> None:
        with self._lock:
            if detail is not None:
                self.detail = _sanitize_inline(detail)
            if label is not None:
                self.label = _sanitize_inline(label)
            if self._closed or not self._tty:
                return
            now = time.monotonic()
            if not force and (now - self._last_draw) < self.min_interval:
                return
            self._last_draw = now
            line = self.format_line()
            term_w = _terminal_width()
            cur_cols = _display_width(line, ambiguous_wide=self._ambiguous_wide)
            if self._vt:
                payload = "\r\x1b[2K" + line
            else:
                max_pad = max(0, (term_w - 2) - cur_cols)
                pad = min(max_pad, max(0, self._last_cols - cur_cols))
                payload = "\r" + line + (" " * pad)
            self._last_cols = min(term_w - 2, cur_cols)
            try:
                self.stream.write(payload)
                self.stream.flush()
            except OSError:
                pass

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=0.3)
            self._thread = None
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if not self._tty:
                return
            try:
                if self._vt:
                    self.stream.write("\r\x1b[2K")
                else:
                    clear_cols = min(_terminal_width() - 2, self._last_cols)
                    self.stream.write("\r" + (" " * max(0, clear_cols)) + "\r")
                self.stream.flush()
            except OSError:
                pass


class StageProgress:
    """Coordinate multi-step loading phases with clean stage prefixes."""

    def __init__(self, total_stages: int, *, stream=None) -> None:
        self.total_stages = max(1, int(total_stages))
        self.stage_index = 0
        self.stream = sys.stderr if stream is None else stream

    def prefix(self, title: str) -> str:
        return f"[{self.stage_index}/{self.total_stages}] {title}"

    @contextmanager
    def bar(self, title: str, total: int, *, unit: str = ""):
        self.stage_index = min(self.total_stages, self.stage_index + 1)
        with ProgressBar(total, self.prefix(title), unit=unit, stream=self.stream) as bar:
            yield bar

    @contextmanager
    def spin(self, title: str, *, timeout: float | None = None, auto_tick: bool = True,
             cancel_hint: bool = False):
        self.stage_index = min(self.total_stages, self.stage_index + 1)
        with Spinner(self.prefix(title), timeout=timeout, stream=self.stream,
                     auto_tick=auto_tick, cancel_hint=cancel_hint) as spinner:
            yield spinner
