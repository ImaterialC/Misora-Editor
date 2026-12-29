"""Non-hanging drive/path/DB/bundle resilience guards for Misora Story CLI."""
from __future__ import annotations

import ctypes
import os
import re
import sqlite3
import stat
import threading
import time
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, TypeVar

from .story_files import StoryError, assert_no_reparse_in_path, is_reparse_or_symlink

T = TypeVar("T")

MAX_MANIFEST_BYTES = 64 * 1024 * 1024
MAX_BUNDLE_BYTES = 256 * 1024 * 1024
DEFAULT_PATH_PROBE_TIMEOUT = 4.0
DEFAULT_DB_PROBE_TIMEOUT = 2.0
DEFAULT_LIPSYNC_INSPECT_TIMEOUT = 15.0
DEFAULT_AUDIT_ITEM_TIMEOUT = 30.0

_UNITY_MAGICS = (b"UnityFS\0", b"UnityRaw\0", b"UnityWeb\0")
_SQLITE_HEADER = b"SQLite format 3\x00"
_TRUTH_RE = re.compile(r"^[0-9]{5,12}$")

_DRIVE_TYPE_LABELS = {
    0: "unknown",
    1: "no_root",
    2: "removable",
    3: "fixed",
    4: "network",
    5: "cdrom",
    6: "ramdisk",
}


@dataclass(frozen=True)
class PathHealth:
    status: str  # OK | MISSING | UNSET | DISABLED | DRIVE_OFFLINE | IO_TIMEOUT | CORRUPT | INVALID | ERROR
    detail: str = ""
    drive_type: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == "OK"

    def badge(self) -> str:
        if self.status == "OK":
            tv = self.extra.get("truth_version")
            suffix = f" · TV {tv}" if tv else ""
            if self.extra.get("badge_detail"):
                suffix = f" · {self.extra['badge_detail']}"
            return f"[OK{suffix}]"
        if self.status == "UNSET":
            return "[unset]"
        if self.status == "DISABLED":
            return "[DISABLED]"
        if self.detail:
            return f"[{self.status}: {self.detail}]"
        return f"[{self.status}]"


@dataclass(frozen=True)
class ScanWarning:
    scope: str
    code: str
    message: str
    path: Path | None = None


def _windows_drive_letter(path: str | Path) -> str | None:
    if os.name != "nt":
        return None
    raw = str(path).strip()
    if len(raw) >= 2 and raw[0].isascii() and raw[0].isalpha() and raw[1] == ":":
        return raw[0].upper()
    return None


def _get_logical_drives_mask() -> int | None:
    if os.name != "nt":
        return None
    try:
        mask = int(ctypes.windll.kernel32.GetLogicalDrives())
        return mask if mask > 0 else None
    except (AttributeError, OSError, ValueError):
        return None


def get_drive_type(path: str | Path) -> str:
    letter = _windows_drive_letter(path)
    if not letter:
        return ""
    try:
        dtype = int(ctypes.windll.kernel32.GetDriveTypeW(f"{letter}:\\"))
        return _DRIVE_TYPE_LABELS.get(dtype, "unknown")
    except (AttributeError, OSError, ValueError):
        return ""


def is_drive_mounted(path: str | Path | None) -> bool:
    """Instant (<1 ms) Windows drive-letter presence check. Never blocks on unplugged disks."""
    if path is None:
        return False
    letter = _windows_drive_letter(path)
    if not letter:
        return True
    mask = _get_logical_drives_mask()
    if mask is None:
        return True
    bit = 1 << (ord(letter) - ord("A"))
    if not (mask & bit):
        return False
    dtype = get_drive_type(path)
    return dtype != "no_root"


def run_bounded(
    fn: Callable[[], T],
    *,
    timeout: float,
    poll_interval: float = 0.05,
    on_tick: Callable[[], None] | None = None,
    cancel_event=None,
) -> T:
    """Run a blocking callable on a daemon worker thread with wall-clock timeout and Ctrl+C safety."""
    done = threading.Event()
    box: dict[str, Any] = {}

    def _runner() -> None:
        try:
            box["result"] = fn()
        except BaseException as exc:  # noqa: BLE001
            box["error"] = exc
        finally:
            done.set()

    worker = threading.Thread(target=_runner, name="misora-story-bounded", daemon=True)
    worker.start()
    deadline = time.monotonic() + max(0.01, float(timeout))
    step = max(0.01, float(poll_interval))
    while not done.wait(min(step, max(0.01, deadline - time.monotonic()))):
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("Operation cancelled")
        if on_tick is not None:
            on_tick()
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Operation timed out after {timeout:.1f}s")
    if "error" in box:
        raise box["error"]
    return box["result"]


def probe_path_health(
    path: Path | None,
    *,
    expect: str = "dir",
    timeout: float = DEFAULT_PATH_PROBE_TIMEOUT,
    validator: Callable[[Path], bool] | None = None,
    allow_missing: bool = False,
    on_tick: Callable[[], None] | None = None,
) -> PathHealth:
    """Probe a directory or file without ever hanging on disconnected or stalling disks."""
    if path is None:
        return PathHealth("UNSET")
    letter = _windows_drive_letter(path)
    if not is_drive_mounted(path):
        return PathHealth("DRIVE_OFFLINE", f"Drive {letter}:\\ is not connected", drive_type="no_root")
    dtype = get_drive_type(path)

    def _check() -> PathHealth:
        try:
            checked_path = assert_no_reparse_in_path(Path(path).absolute(), must_exist=False)
        except StoryError as exc:
            return PathHealth("INVALID", str(exc), drive_type=dtype)
        try:
            st = os.lstat(checked_path)
        except FileNotFoundError:
            if allow_missing:
                return PathHealth("OK", "ready (will be created)", drive_type=dtype)
            return PathHealth("MISSING", "not found", drive_type=dtype)
        except PermissionError as exc:
            return PathHealth("ERROR", f"access denied ({exc.errno or 'EACCES'})", drive_type=dtype)
        except OSError as exc:
            return PathHealth("ERROR", str(exc), drive_type=dtype)
        if is_reparse_or_symlink(st):
            return PathHealth("INVALID", "symlink/reparse rejected", drive_type=dtype)
        if expect == "dir":
            if not stat.S_ISDIR(st.st_mode):
                return PathHealth("INVALID", "not a directory", drive_type=dtype)
            try:
                with os.scandir(checked_path) as it:
                    next(it, None)
            except OSError as exc:
                return PathHealth("ERROR", str(exc), drive_type=dtype)
        elif expect == "file":
            if not stat.S_ISREG(st.st_mode):
                return PathHealth("INVALID", "not a regular file", drive_type=dtype)
        if validator is not None:
            try:
                if not validator(checked_path):
                    return PathHealth("INVALID", "structure check failed", drive_type=dtype)
            except (OSError, ValueError, StoryError) as exc:
                return PathHealth("INVALID", str(exc), drive_type=dtype)
        return PathHealth("OK", drive_type=dtype)

    try:
        return run_bounded(_check, timeout=timeout, on_tick=on_tick)
    except TimeoutError:
        loc = f"Drive {letter}:\\" if letter else str(path)
        return PathHealth("IO_TIMEOUT", f"{loc} did not respond within {timeout:.0f}s", drive_type=dtype)
    except InterruptedError:
        raise KeyboardInterrupt


def _extract_db_truth_version(conn: sqlite3.Connection) -> str | None:
    """Best-effort read-only lookup for Kyouka/Priconne truth_version metadata."""
    try:
        tables = {
            row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            if isinstance(row[0], str)
        }
    except sqlite3.Error:
        return None
    candidates = (
        ("meta", "key", "value"),
        ("metadata", "key", "value"),
        ("cdb_meta", "key", "value"),
        ("kyouka_meta", "key", "value"),
        ("db_meta", "key", "value"),
    )
    for table, kcol, vcol in candidates:
        if table not in tables:
            continue
        try:
            cols = {r[1].lower() for r in conn.execute(f'PRAGMA table_info("{table}")')}
            if kcol in cols and vcol in cols:
                for key_name in ("truth_version", "TruthVersion", "version"):
                    row = conn.execute(
                        f'SELECT "{vcol}" FROM "{table}" WHERE lower("{kcol}") = ? LIMIT 1',
                        (key_name.lower(),),
                    ).fetchone()
                    if row and row[0] is not None:
                        val = str(row[0]).strip()
                        if _TRUTH_RE.fullmatch(val):
                            return val
            for col in ("truth_version", "truthversion"):
                if col in cols:
                    row = conn.execute(f'SELECT "{col}" FROM "{table}" LIMIT 1').fetchone()
                    if row and row[0] is not None:
                        val = str(row[0]).strip()
                        if _TRUTH_RE.fullmatch(val):
                            return val
        except sqlite3.Error:
            continue
    return None


def inspect_master_db_health(
    path: Path | None,
    *,
    disabled: bool = False,
    timeout: float = DEFAULT_DB_PROBE_TIMEOUT,
    on_tick: Callable[[], None] | None = None,
) -> PathHealth:
    """Validate SQLite header, read-only openability and optional TruthVersion without hanging."""
    if disabled:
        return PathHealth("DISABLED", "no-db")
    if path is None:
        return PathHealth("UNSET")
    base = probe_path_health(path, expect="file", timeout=timeout, on_tick=on_tick)
    if not base.ok:
        return base

    def _probe_sqlite() -> PathHealth:
        p = Path(path).absolute()
        try:
            with p.open("rb") as fh:
                header = fh.read(16)
        except OSError as exc:
            return PathHealth("ERROR", str(exc), drive_type=base.drive_type)
        if len(header) < 16 or header != _SQLITE_HEADER:
            return PathHealth("CORRUPT", "not a valid SQLite3 database", drive_type=base.drive_type)
        uri = p.resolve().as_uri() + "?mode=ro"
        try:
            with closing(sqlite3.connect(uri, uri=True, timeout=min(timeout, 2.0))) as conn:
                conn.execute("PRAGMA query_only=ON")
                conn.execute("PRAGMA schema_version").fetchone()
                tv = _extract_db_truth_version(conn)
        except sqlite3.OperationalError as exc:
            msg = str(exc)
            status = "ERROR" if "locked" in msg.lower() else "CORRUPT"
            return PathHealth(status, msg, drive_type=base.drive_type)
        except sqlite3.Error as exc:
            return PathHealth("CORRUPT", str(exc), drive_type=base.drive_type)
        extra = {"truth_version": tv} if tv else {}
        return PathHealth("OK", drive_type=base.drive_type, extra=extra)

    try:
        return run_bounded(_probe_sqlite, timeout=max(timeout, 1.0), on_tick=on_tick)
    except TimeoutError:
        return PathHealth("IO_TIMEOUT", f"DB probe timed out after {timeout:.0f}s", drive_type=base.drive_type)
    except InterruptedError:
        raise KeyboardInterrupt


def validate_unity_bundle_preflight(
    path: str | Path,
    *,
    max_bytes: int = MAX_BUNDLE_BYTES,
) -> tuple[bool, str]:
    """Fast single-FD size + Unity container signature check before invoking UnityPy."""
    p = Path(path)
    if not is_drive_mounted(p):
        return False, "drive offline"
    try:
        st = os.lstat(p)
    except OSError as exc:
        return False, f"unreadable: {exc}"
    if is_reparse_or_symlink(st) or not stat.S_ISREG(st.st_mode):
        return False, "not a regular file"
    if st.st_size <= 0:
        return False, "zero-byte bundle"
    if st.st_size > max_bytes:
        return False, f"bundle exceeds {max_bytes // (1024 * 1024)} MiB safety limit ({st.st_size} bytes)"
    try:
        with p.open("rb") as fh:
            magic = fh.read(9)
    except OSError as exc:
        return False, f"read error: {exc}"
    if not magic.startswith(_UNITY_MAGICS):
        return False, "invalid Unity bundle header"
    return True, ""
