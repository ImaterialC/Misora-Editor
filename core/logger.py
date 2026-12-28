#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.logger - Central stdlib-only logging pipeline for Misora.
Routes structured diagnostic events to both an in-memory UI queue (for the embedded
Debug Console) and an optional append-safe UTF-8 file (misora_debug.log).
"""
from __future__ import annotations

import queue
import sys
import threading
import time
import traceback
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

LOG_LEVELS: Dict[str, int] = {
    "Debug": 10,
    "Info": 20,
    "Warning": 30,
    "Error": 40,
}

LOG_CATEGORIES: List[str] = [
    "File I/O",
    "Search",
    "XUAT Sync",
    "UI / Theme / Config",
    "Drag & Drop",
    "Errors & Exceptions",
]

ALWAYS_ON_CATEGORY = "Errors & Exceptions"


@dataclass
class LogEntry:
    timestamp: str
    level: str
    category: str
    message: str

    def format_line(self) -> str:
        return f"[{self.timestamp}] [{self.level.upper():<7}] [{self.category}] {self.message}"


class MisoraLogger:
    """
    Central thread-safe logger for Misora core and GUI modules.
    Never raises exceptions or blocks the UI thread.
    """

    def __init__(self, log_file_path: Path):
        self.log_file_path: Path = Path(log_file_path)
        self.level_name: str = "Info"
        self.log_to_file: bool = False
        self.categories: Dict[str, bool] = {cat: True for cat in LOG_CATEGORIES}
        self.categories[ALWAYS_ON_CATEGORY] = True

        self._lock = threading.Lock()
        self._ui_queue: "queue.Queue[LogEntry]" = queue.Queue(maxsize=4000)
        self._history: List[LogEntry] = []
        self._max_history: int = 2000
        self._file_error_warned: bool = False

        # Dedicated background file writer queue (LOGGER-SYNC-IO / Rule 23)
        self._file_queue: "queue.Queue[Optional[LogEntry]]" = queue.Queue(maxsize=10000)
        self._writer_thread: Optional[threading.Thread] = None
        self._writer_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._closed: bool = False
        self.dropped_on_close_count: int = 0

    def _start_writer_thread_if_needed(self) -> None:
        with self._writer_lock:
            if self._closed or self._stop_event.is_set():
                return
            if self._writer_thread is None or not self._writer_thread.is_alive():
                self._writer_thread = threading.Thread(
                    target=self._file_writer_loop,
                    name="MisoraLogWriter",
                    daemon=True,
                )
                self._writer_thread.start()

    def _file_writer_loop(self) -> None:
        """Background worker thread consuming log entries and writing to disk."""
        while True:
            try:
                entry = self._file_queue.get(timeout=0.1)
            except queue.Empty:
                if self._stop_event.is_set():
                    break
                continue
            try:
                if entry is None or self._stop_event.is_set():
                    self._file_queue.task_done()
                    break
                try:
                    self._write_entry_to_file(entry)
                finally:
                    self._file_queue.task_done()
            except Exception:
                pass

    def flush(self, timeout: float = 1.0) -> bool:
        """Wait for queued and in-flight writes, returning False on timeout."""
        deadline = time.monotonic() + timeout
        with self._file_queue.all_tasks_done:
            while self._file_queue.unfinished_tasks:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._file_queue.all_tasks_done.wait(timeout=remaining)
                if time.monotonic() > deadline:
                    return False
            return True

    def close(self, timeout: float = 2.0) -> bool:
        """Stop background log writer thread cleanly, draining queued entries within timeout (BUG-05 / AUD-15).

        Returns True when all queued file-log entries drained cleanly, or False if the
        drain timed out and remaining entries were abandoned (counted in dropped_on_close_count).
        """
        with self._lock:
            self._closed = True

        # Phase 1: Graceful drain while _stop_event is NOT set so active writes complete.
        drained_cleanly = self.flush(timeout=max(0.0, float(timeout)))

        with self._writer_lock:
            t = self._writer_thread
            if drained_cleanly:
                if t is not None and t.is_alive():
                    try:
                        self._file_queue.put_nowait(None)
                    except queue.Full:
                        self._stop_event.set()
                    try:
                        t.join(timeout=1.0)
                    except Exception:
                        pass
                if t is None or not t.is_alive():
                    self._writer_thread = None
                    while True:
                        try:
                            self._file_queue.get_nowait()
                            self._file_queue.task_done()
                        except queue.Empty:
                            break
                    return True

            # Phase 2: Timeout abort — stop writer and report any dropped entries explicitly.
            self._stop_event.set()
            if t is not None and t.is_alive():
                try:
                    self._file_queue.put_nowait(None)
                except queue.Full:
                    pass
                try:
                    t.join(timeout=1.0)
                except Exception:
                    pass
            dropped = 0
            still_alive = bool(t is not None and t.is_alive())
            if not still_alive:
                self._writer_thread = None
                while True:
                    try:
                        item = self._file_queue.get_nowait()
                        self._file_queue.task_done()
                        if item is not None:
                            dropped += 1
                    except queue.Empty:
                        break
            if dropped > 0:
                self.dropped_on_close_count += dropped
            if dropped > 0 or still_alive:
                try:
                    if sys.stderr is not None:
                        print(
                            f"[Misora] MisoraLogger.close() timed out after {timeout:.2f}s "
                            f"(dropped={dropped}, writer_alive={still_alive})",
                            file=sys.stderr,
                        )
                except Exception:
                    pass
                return False
            return True

    def configure(
        self,
        *,
        level_name: Optional[str] = None,
        log_to_file: Optional[bool] = None,
        categories: Optional[Dict[str, bool]] = None,
        log_file_path: Optional[Path] = None,
    ) -> None:
        with self._lock:
            if log_file_path is not None:
                self.log_file_path = Path(log_file_path)
                self._file_error_warned = False
            if level_name in LOG_LEVELS:
                self.level_name = level_name
            if log_to_file is not None:
                self.log_to_file = bool(log_to_file)
                if self.log_to_file:
                    self._file_error_warned = False
            if isinstance(categories, dict):
                for cat in LOG_CATEGORIES:
                    if cat == ALWAYS_ON_CATEGORY:
                        self.categories[cat] = True
                    elif cat in categories:
                        self.categories[cat] = bool(categories[cat])

    def get_config_snapshot(self) -> Dict[str, object]:
        with self._lock:
            return {
                "level": self.level_name,
                "log_to_file": self.log_to_file,
                "categories": dict(self.categories),
            }

    def is_category_enabled(self, category: str) -> bool:
        if category == ALWAYS_ON_CATEGORY:
            return True
        return self.categories.get(category, True)

    def log(self, level: str, category: str, message: str) -> None:
        norm_level = level if level in LOG_LEVELS else "Info"
        norm_cat = category if category in self.categories else "UI / Theme / Config"

        with self._lock:
            min_lvl = LOG_LEVELS.get(self.level_name, 20)
            cur_lvl = LOG_LEVELS[norm_level]
            cat_ok = (norm_cat == ALWAYS_ON_CATEGORY) or self.categories.get(norm_cat, True)
            if cur_lvl < min_lvl or not cat_ok:
                return

            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
            entry = LogEntry(timestamp=ts, level=norm_level, category=norm_cat, message=str(message))
            self._history.append(entry)
            if len(self._history) > self._max_history:
                self._history = self._history[-self._max_history :]

            console_line = entry.format_line()

            try:
                self._ui_queue.put_nowait(entry)
            except queue.Full:
                try:
                    self._ui_queue.get_nowait()
                    self._ui_queue.put_nowait(entry)
                except Exception:
                    pass

            if self.log_to_file and not self._closed and not self._stop_event.is_set():
                self._start_writer_thread_if_needed()
                if not self._closed and not self._stop_event.is_set():
                    try:
                        self._file_queue.put_nowait(entry)
                    except queue.Full:
                        pass

        # A blocked console must never stall other log producers or the writer.
        try:
            print(console_line, file=sys.stdout, flush=True)
        except Exception:
            pass

    def _write_entry_to_file(self, entry: LogEntry) -> None:
        try:
            self.log_file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_file_path, "a", encoding="utf-8") as fh:
                fh.write(entry.format_line() + "\n")
        except Exception as exc:
            with self._lock:
                if self._file_error_warned:
                    return
                self._file_error_warned = True
                self.log_to_file = False
                warn_entry = LogEntry(
                    timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                    level="Warning",
                    category=ALWAYS_ON_CATEGORY,
                    message=f"Failed writing to log file '{self.log_file_path}': {exc}. Degraded to console-only.",
                )
                self._history.append(warn_entry)
                del self._history[:-self._max_history]
                try:
                    self._ui_queue.put_nowait(warn_entry)
                except Exception:
                    pass

    def debug(self, category: str, message: str) -> None:
        self.log("Debug", category, message)

    def info(self, category: str, message: str) -> None:
        self.log("Info", category, message)

    def warning(self, category: str, message: str) -> None:
        self.log("Warning", category, message)

    def error(self, category: str, message: str) -> None:
        self.log("Error", category, message)

    def exception(self, message: str, exc: Optional[BaseException] = None) -> None:
        if exc is not None:
            tb_str = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)).rstrip()
        else:
            tb_str = traceback.format_exc().rstrip()
        full_msg = f"{message}\n{tb_str}" if tb_str and tb_str != "NoneType: None" else message
        self.log("Error", ALWAYS_ON_CATEGORY, full_msg)

    def drain_ui_entries(self) -> List[LogEntry]:
        items: List[LogEntry] = []
        while True:
            try:
                items.append(self._ui_queue.get_nowait())
            except queue.Empty:
                break
        return items

    def get_history(self) -> List[LogEntry]:
        with self._lock:
            return list(self._history)

    def clear_history(self) -> None:
        with self._lock:
            self._history.clear()
        self.drain_ui_entries()

    def clear_log_file(self) -> bool:
        drained = self.flush(timeout=1.0)
        diagnostic = "Log writer still busy, file left intact."
        with self._lock:
            # Producers also hold _lock while enqueueing. A new write may
            # have arrived between the flush barrier and acquiring _lock.
            if drained and self.flush(timeout=0):
                try:
                    if self.log_file_path.exists():
                        self.log_file_path.write_text("", encoding="utf-8")
                    return True
                except Exception as exc:
                    diagnostic = f"Failed to clear log file: {exc}"
        try:
            if sys.stderr is not None:
                print(f"[Misora] {diagnostic}", file=sys.stderr)
        except Exception:
            pass
        return False