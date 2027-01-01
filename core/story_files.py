"""Shared path guards and atomic file publication for story tools."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import secrets
import stat
import time
from typing import Any, List, Optional, Tuple, Union

_FILE_ATTRIBUTE_REPARSE_POINT: int = 0x0400
_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON", "CONIN$", "CONOUT$", "CLOCK$",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)


class StoryError(Exception):
    """Story file or bundle operation failed."""


class StoryValidationError(StoryError):
    """Unsafe path or invalid bundle."""


class StoryIOError(StoryError):
    """Read or publish failed."""


def require_str(value: Any, field_name: str, *, allow_empty: bool = True) -> str:
    if not isinstance(value, str):
        raise StoryValidationError(f"Field {field_name!r} must be a string, got {type(value).__name__}.")
    if not allow_empty and not value:
        raise StoryValidationError(f"Field {field_name!r} must be a non-empty string.")
    return value


def is_reparse_or_symlink(st: os.stat_result) -> bool:
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)


def is_windows_reserved_name(segment: str) -> bool:
    stem = segment.split(".", 1)[0].rstrip(" ").upper()
    return stem in _WINDOWS_RESERVED_NAMES


_is_windows_reserved_name = is_windows_reserved_name


def validate_safe_relative_path(rel_str: str, *, field_name: str = "relative_path") -> str:
    s = require_str(rel_str, field_name, allow_empty=False)
    if "\x00" in s or "\\" in s or ":" in s:
        raise StoryValidationError(
            f"{field_name} must be a portable POSIX relative path without backslashes or drive letters: {s!r}"
        )
    if s.startswith("/") or s.endswith("/"):
        raise StoryValidationError(f"{field_name} must be relative without leading/trailing '/': {s!r}")
    parts = s.split("/")
    for seg in parts:
        if not seg or seg in (".", ".."):
            raise StoryValidationError(f"Traversal or empty segment rejected in {field_name}: {s!r}")
        if seg != seg.strip() or seg.endswith((" ", ".")):
            raise StoryValidationError(f"Ambiguous path segment rejected in {field_name}: {s!r}")
        if _is_windows_reserved_name(seg):
            raise StoryValidationError(f"Reserved Windows device name rejected in {field_name}: {s!r}")
    return "/".join(parts)


def assert_no_reparse_in_path(path: Union[str, Path], *, must_exist: bool = False) -> Path:
    """Walk every existing prefix component of `path` with `os.lstat` and reject symlinks/reparse points."""
    p = Path(path)
    if not p.is_absolute():
        raise StoryValidationError(f"Path must be absolute before reparse verification: {p}")

    parts = p.parts
    if not parts:
        raise StoryValidationError(f"Invalid empty path: {p}")

    cur = Path(parts[0])
    try:
        root_st = os.lstat(cur)
    except OSError as exc:
        raise StoryIOError(f"Cannot inspect root path '{cur}': {exc}") from exc
    if is_reparse_or_symlink(root_st):
        raise StoryValidationError(f"Symlink or reparse point rejected at '{cur}'.")

    for seg in parts[1:]:
        cur = cur / seg
        try:
            st = os.lstat(cur)
        except FileNotFoundError as exc:
            if must_exist:
                raise StoryIOError(f"Path does not exist: '{cur}'") from exc
            return p
        except OSError as exc:
            raise StoryIOError(f"Cannot inspect path '{cur}': {exc}") from exc
        if is_reparse_or_symlink(st):
            raise StoryValidationError(f"Symlink or reparse point rejected at '{cur}'.")
    return p


def normalize_cli_absolute_path(
    raw_path: Union[str, Path],
    *,
    allow_relative: bool = True,
    must_exist: bool = False,
    field_name: str = "path",
) -> Path:
    """Normalize a CLI/API path to an absolute local path WITHOUT collapsing raw '..' over symlinks.

    Rejects NUL bytes, UNC/device namespaces, NTFS alternate data streams, raw '..' traversal
    segments, and any detectable symlink/NTFS reparse-point component along the path.
    """
    if isinstance(raw_path, Path):
        raw_str = str(raw_path)
    elif isinstance(raw_path, str):
        raw_str = raw_path
    else:
        raise StoryValidationError(f"{field_name} must be a string or Path.")

    if not raw_str or not raw_str.strip():
        raise StoryValidationError(f"{field_name} is empty.")
    if "\x00" in raw_str:
        raise StoryValidationError(f"{field_name} contains NUL byte.")

    s = raw_str.strip()
    if os.name == "nt":
        s_norm = s.replace("/", "\\")
        if s_norm.startswith("\\\\"):
            raise StoryValidationError(f"UNC and Win32 device paths are rejected for {field_name}: {s!r}")
        has_drive = len(s_norm) >= 2 and s_norm[0].isascii() and s_norm[0].isalpha() and s_norm[1] == ":"
        if has_drive:
            if len(s_norm) < 3 or s_norm[2] != "\\":
                raise StoryValidationError(
                    f"Drive-relative path rejected for {field_name} (use X:\\...): {s!r}"
                )
            if ":" in s_norm[2:]:
                raise StoryValidationError(f"NTFS alternate data stream rejected for {field_name}: {s!r}")
            anchor = s_norm[:3]
            raw_segs = [seg for seg in s_norm[3:].split("\\") if seg]
            is_abs = True
        else:
            if ":" in s_norm:
                raise StoryValidationError(f"NTFS alternate data stream rejected for {field_name}: {s!r}")
            if s_norm.startswith("\\"):
                raise StoryValidationError(
                    f"Rooted drive-less path rejected for {field_name} (use X:\\...): {s!r}"
                )
            if not allow_relative:
                raise StoryValidationError(f"{field_name} must be an absolute path: {s!r}")
            anchor = ""
            raw_segs = [seg for seg in s_norm.split("\\") if seg]
            is_abs = False
    else:
        if s.startswith("/"):
            anchor = "/"
            raw_segs = [seg for seg in s.lstrip("/").split("/") if seg]
            is_abs = True
        else:
            if not allow_relative:
                raise StoryValidationError(f"{field_name} must be an absolute path: {s!r}")
            anchor = ""
            raw_segs = [seg for seg in s.split("/") if seg]
            is_abs = False

    clean_segs: List[str] = []
    for seg in raw_segs:
        if seg == "..":
            raise StoryValidationError(f"Parent traversal ('..') segment rejected in {field_name}: {s!r}")
        if seg == ".":
            continue
        if os.name == "nt" and (":" in seg or seg.endswith((" ", "."))):
            raise StoryValidationError(f"Ambiguous Windows path segment rejected in {field_name}: {s!r}")
        clean_segs.append(seg)

    if is_abs:
        target = Path(anchor).joinpath(*clean_segs) if clean_segs else Path(anchor)
    else:
        cwd = Path(os.getcwd())
        target = cwd.joinpath(*clean_segs) if clean_segs else cwd

    return assert_no_reparse_in_path(target, must_exist=must_exist)


def ensure_safe_directory(directory: Path) -> Path:
    """Create `directory` safely while verifying no existing component is a symlink/reparse point."""
    target = assert_no_reparse_in_path(directory, must_exist=False)
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise StoryIOError(f"Failed to create directory '{target}': {exc}") from exc
    return assert_no_reparse_in_path(target, must_exist=True)


def fsync_directory_best_effort(directory: Path) -> None:
    """Persist directory entry changes on filesystems supporting directory fsync."""
    if os.name != "posix" or not hasattr(os, "O_DIRECTORY"):
        return
    try:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def publish_file_atomic(
    staged_path: Path,
    dest_path: Path,
    *,
    overwrite: bool = False,
    forbidden_samefile_path: Optional[Path] = None,
    expected_dest_sha256: Optional[str] = None, must_exist: Optional[bool] = None,
) -> None:
    """Atomically publish `staged_path` (same filesystem) to `dest_path`.

    - Default (`overwrite=False`): create-if-absent via `os.rename()` on Windows
      (`FileExistsError` if present, zero ctypes) and `os.link()` + `os.unlink()` on POSIX.
    - Opt-in (`overwrite=True`): verifies pre-replace `lstat` (non-reparse, regular file,
      not aliased/hardlinked to `forbidden_samefile_path`) and uses bounded-retry `os.replace()`.
    """
    assert_no_reparse_in_path(dest_path.parent, must_exist=True)
    if expected_dest_sha256 is not None:
        if must_exist is False:
            raise StoryValidationError("Conflicting destination expectations")
        must_exist = True
    if must_exist is False:
        overwrite = False
    if must_exist and not overwrite:
        raise StoryValidationError("Cannot require an existing destination for exclusive creation")
    if not overwrite:
        if os.name == "nt":
            try:
                os.rename(staged_path, dest_path)
                fsync_directory_best_effort(dest_path.parent)
                return
            except FileExistsError as exc:
                raise StoryValidationError(
                    f"Destination already exists: '{dest_path}'"
                ) from exc
            except OSError as exc:
                raise StoryIOError(f"Failed to publish '{dest_path}': {exc}") from exc
        else:
            try:
                os.link(staged_path, dest_path)
            except FileExistsError as exc:
                raise StoryValidationError(
                    f"Destination already exists: '{dest_path}'"
                ) from exc
            except OSError as exc:
                raise StoryIOError(f"Failed to link '{dest_path}': {exc}") from exc
            try:
                os.unlink(staged_path)
            except OSError:
                pass
            fsync_directory_best_effort(dest_path.parent)
            return

    # Opt-in overwrite path with pre-replace stat verification and bounded retry
    expected_stat: Optional[Tuple[int, int, int, int]] = None
    try:
        pre_st = os.lstat(dest_path)
    except FileNotFoundError:
        pre_st = None
    except OSError as exc:
        raise StoryIOError(f"Cannot inspect destination '{dest_path}': {exc}") from exc

    if pre_st is None and must_exist:
        raise StoryIOError(f"Expected destination disappeared: {dest_path}")
    if pre_st is not None:
        if is_reparse_or_symlink(pre_st):
            raise StoryValidationError(f"Refusing to overwrite symlink/reparse destination: '{dest_path}'")
        if not stat.S_ISREG(pre_st.st_mode):
            raise StoryValidationError(f"Refusing to overwrite non-regular destination: '{dest_path}'")
        if forbidden_samefile_path is not None and forbidden_samefile_path.exists():
            try:
                if os.path.samefile(dest_path, forbidden_samefile_path):
                    raise StoryValidationError(
                        f"Refusing to overwrite destination aliased/hardlinked to source: '{dest_path}'"
                    )
            except OSError:
                pass
        expected_stat = (pre_st.st_dev, pre_st.st_ino, pre_st.st_mtime_ns, pre_st.st_size)

    for attempt in range(5):
        try:
            try:
                cur_st = os.lstat(dest_path)
            except FileNotFoundError:
                cur_st = None
            if cur_st is not None:
                if is_reparse_or_symlink(cur_st) or not stat.S_ISREG(cur_st.st_mode):
                    raise StoryValidationError(
                        f"Destination '{dest_path}' changed to symlink or non-regular file before replace."
                    )
                if expected_stat is not None:
                    cur_fp = (cur_st.st_dev, cur_st.st_ino, cur_st.st_mtime_ns, cur_st.st_size)
                    if cur_fp != expected_stat:
                        raise StoryIOError(
                            f"Destination '{dest_path}' changed concurrently before atomic replace."
                        )
                if expected_dest_sha256 is not None and (
                    cur_st.st_nlink != 1 or hashlib.sha256(dest_path.read_bytes()).hexdigest() != expected_dest_sha256
                ):
                    raise StoryIOError(f"Destination preimage changed: {dest_path}")
            elif must_exist:
                raise StoryIOError(f"Expected destination disappeared: {dest_path}")
            os.replace(staged_path, dest_path)
            fsync_directory_best_effort(dest_path.parent)
            return
        except StoryError:
            raise
        except (PermissionError, OSError) as exc:
            if attempt == 4:
                raise StoryIOError(
                    f"Failed to replace '{dest_path}' after 5 attempts: {exc}"
                ) from exc
            time.sleep(0.05 * (2 ** attempt))


def write_bytes_atomic(dest_path: Path, data: bytes, *, overwrite: bool = True,
                       expected_dest_sha256: Optional[str] = None, must_exist: Optional[bool] = None) -> None:
    """Write raw bytes to a same-directory temp file, fsync, and publish atomically."""
    ensure_safe_directory(dest_path.parent)
    assert_no_reparse_in_path(dest_path, must_exist=False)
    tmp_path = dest_path.with_name(f".{dest_path.name}.{os.getpid()}.{secrets.token_hex(6)}.tmp")
    try:
        with open(tmp_path, "wb") as fh:
            fh.write(data)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        publish_file_atomic(tmp_path, dest_path, overwrite=overwrite,
                            expected_dest_sha256=expected_dest_sha256, must_exist=must_exist)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
