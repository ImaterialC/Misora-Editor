#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Data models, schema serialization, canonical digests, and path/file guards for STORY-BATCH-01.

Pure Python standard library + Misora core models only. Zero Tk or UnityPy imports.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import time
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

from core.glossary_plugin.loader import decode_strict_json_bytes
from core.glossary_plugin.models import GlossaryError
from core.story_glossary import MULTISEGMENT_POLICY_FLAT_FIRST

# ---------------------------------------------------------------------------
# Schema & Policy Constants
# ---------------------------------------------------------------------------
EXTRACT_SCHEMA_VERSION: int = 1
WORKPACK_SCHEMA_VERSION: int = 1
BATCH_MANIFEST_SCHEMA_VERSION: int = 1
LOCK_SCHEMA_VERSION: int = 1
VERIFY_SCHEMA_VERSION: int = 1
REBUILD_SCHEMA_VERSION: int = 1

MULTISEGMENT_POLICY: str = MULTISEGMENT_POLICY_FLAT_FIRST

MAX_BATCH_JSON_BYTES: int = 16 * 1024 * 1024
MAX_LOCK_FILE_BYTES: int = 2 * 1024 * 1024

_FILE_ATTRIBUTE_REPARSE_POINT: int = 0x0400
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SIGNED_INT_STR_RE = re.compile(r"^-?(?:0|[1-9][0-9]*)$")
_SOFT_FLAG_CODE_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")
_SAFE_SLUG_CHAR_RE = re.compile(r"[^A-Za-z0-9._-]+")
_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)


# ---------------------------------------------------------------------------
# Exception Hierarchy
# ---------------------------------------------------------------------------
class StoryBatchError(Exception):
    """Base error for all headless story batch operations."""

    exit_code: int = 1


class StoryBatchValidationError(StoryBatchError):
    """Validation, drift, policy, or review rejection (CLI exit code 2)."""

    exit_code: int = 2


class StoryBatchIOError(StoryBatchError):
    """Filesystem, bundle I/O, or runtime failure (CLI exit code 1)."""

    exit_code: int = 1


# ---------------------------------------------------------------------------
# Strict Primitive Validators
# ---------------------------------------------------------------------------
def require_int(value: Any, field_name: str, *, minimum: Optional[int] = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise StoryBatchValidationError(f"Field {field_name!r} must be an integer, got {type(value).__name__}.")
    if minimum is not None and value < minimum:
        raise StoryBatchValidationError(f"Field {field_name!r} must be >= {minimum}, got {value}.")
    return value


def require_str(value: Any, field_name: str, *, allow_empty: bool = True) -> str:
    if not isinstance(value, str):
        raise StoryBatchValidationError(f"Field {field_name!r} must be a string, got {type(value).__name__}.")
    if not allow_empty and not value:
        raise StoryBatchValidationError(f"Field {field_name!r} must be a non-empty string.")
    return value


def require_bool(value: Any, field_name: str) -> bool:
    if not isinstance(value, bool):
        raise StoryBatchValidationError(f"Field {field_name!r} must be a boolean, got {type(value).__name__}.")
    return value


def require_sha256(value: Any, field_name: str) -> str:
    s = require_str(value, field_name, allow_empty=False).lower()
    if not _SHA256_RE.fullmatch(s):
        raise StoryBatchValidationError(f"Field {field_name!r} must be a 64-hex SHA-256 digest.")
    return s


def require_signed_int_str(value: Any, field_name: str) -> str:
    """Validate canonical signed 64-bit decimal string (e.g. '-839459561337789838')."""
    s = require_str(value, field_name, allow_empty=False)
    if not _SIGNED_INT_STR_RE.fullmatch(s):
        raise StoryBatchValidationError(
            f"Field {field_name!r} must be a canonical decimal integer string, got {s!r}."
        )
    return s


def require_dict_keys(
    obj: Any,
    *,
    required: Iterable[str],
    optional: Iterable[str] = (),
    context: str,
) -> Mapping[str, Any]:
    if not isinstance(obj, dict):
        raise StoryBatchValidationError(f"{context} must be a JSON object.")
    req_set = set(required)
    allowed_set = req_set | set(optional)
    missing = sorted(req_set - set(obj.keys()))
    extra = sorted(set(obj.keys()) - allowed_set)
    if missing:
        raise StoryBatchValidationError(f"{context} is missing required key(s): {missing}.")
    if extra:
        raise StoryBatchValidationError(f"{context} contains unexpected key(s): {extra}.")
    return obj


def validate_soft_flag_code(code: str) -> str:
    s = require_str(code, "soft_flag_code", allow_empty=False).strip()
    if not _SOFT_FLAG_CODE_RE.fullmatch(s):
        raise StoryBatchValidationError(f"Invalid soft-flag code {code!r}.")
    return s


# ---------------------------------------------------------------------------
# Path, Reparse-Point, Containment & Aliasing Guards
# ---------------------------------------------------------------------------
def is_reparse_or_symlink(st: os.stat_result) -> bool:
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)


def _strip_win_extended_prefix(path_str: str) -> str:
    if os.name != "nt":
        return path_str
    if path_str[:8].upper() == "\\\\?\\UNC\\":
        return "\\\\" + path_str[8:]
    if path_str.startswith("\\\\?\\") and len(path_str) >= 7 and path_str[5] == ":":
        return path_str[4:]
    return path_str


def norm_real_identity(path: Union[str, Path]) -> str:
    real = os.path.realpath(str(path))
    cleaned = _strip_win_extended_prefix(real)
    return os.path.normcase(os.path.abspath(cleaned))


def _is_windows_reserved_name(segment: str) -> bool:
    stem = segment.split(".", 1)[0].rstrip(" ").upper()
    return stem in _WINDOWS_RESERVED_NAMES


def validate_safe_basename(name: str, *, field_name: str = "filename") -> str:
    s = require_str(name, field_name, allow_empty=False)
    if "\x00" in s or "/" in s or "\\" in s or ":" in s:
        raise StoryBatchValidationError(f"{field_name} must be a plain filename without path separators: {s!r}")
    if s in (".", "..") or s != s.strip() or s.endswith((" ", ".")):
        raise StoryBatchValidationError(f"Unsafe {field_name}: {s!r}")
    if _is_windows_reserved_name(s):
        raise StoryBatchValidationError(f"Reserved Windows device name rejected for {field_name}: {s!r}")
    return s


def validate_safe_relative_path(rel_str: str, *, field_name: str = "relative_path") -> str:
    s = require_str(rel_str, field_name, allow_empty=False)
    if "\x00" in s or "\\" in s or ":" in s:
        raise StoryBatchValidationError(
            f"{field_name} must be a portable POSIX relative path without backslashes or drive letters: {s!r}"
        )
    if s.startswith("/") or s.endswith("/"):
        raise StoryBatchValidationError(f"{field_name} must be relative without leading/trailing '/': {s!r}")
    parts = s.split("/")
    for seg in parts:
        if not seg or seg in (".", ".."):
            raise StoryBatchValidationError(f"Traversal or empty segment rejected in {field_name}: {s!r}")
        if seg != seg.strip() or seg.endswith((" ", ".")):
            raise StoryBatchValidationError(f"Ambiguous path segment rejected in {field_name}: {s!r}")
        if _is_windows_reserved_name(seg):
            raise StoryBatchValidationError(f"Reserved Windows device name rejected in {field_name}: {s!r}")
    return "/".join(parts)


def assert_no_reparse_in_path(path: Union[str, Path], *, must_exist: bool = False) -> Path:
    """Walk every existing prefix component of `path` with `os.lstat` and reject symlinks/reparse points."""
    p = Path(path)
    if not p.is_absolute():
        raise StoryBatchValidationError(f"Path must be absolute before reparse verification: {p}")

    parts = p.parts
    if not parts:
        raise StoryBatchValidationError(f"Invalid empty path: {p}")

    cur = Path(parts[0])
    try:
        root_st = os.lstat(cur)
    except OSError as exc:
        raise StoryBatchIOError(f"Cannot inspect root path '{cur}': {exc}") from exc
    if is_reparse_or_symlink(root_st):
        raise StoryBatchValidationError(f"Symlink or reparse point rejected at '{cur}'.")

    for seg in parts[1:]:
        cur = cur / seg
        try:
            st = os.lstat(cur)
        except FileNotFoundError as exc:
            if must_exist:
                raise StoryBatchIOError(f"Path does not exist: '{cur}'") from exc
            return p
        except OSError as exc:
            raise StoryBatchIOError(f"Cannot inspect path '{cur}': {exc}") from exc
        if is_reparse_or_symlink(st):
            raise StoryBatchValidationError(f"Symlink or reparse point rejected at '{cur}'.")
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
        raise StoryBatchValidationError(f"{field_name} must be a string or Path.")

    if not raw_str or not raw_str.strip():
        raise StoryBatchValidationError(f"{field_name} is empty.")
    if "\x00" in raw_str:
        raise StoryBatchValidationError(f"{field_name} contains NUL byte.")

    s = raw_str.strip()
    if os.name == "nt":
        s_norm = s.replace("/", "\\")
        if s_norm.startswith("\\\\"):
            raise StoryBatchValidationError(f"UNC and Win32 device paths are rejected for {field_name}: {s!r}")
        has_drive = len(s_norm) >= 2 and s_norm[0].isascii() and s_norm[0].isalpha() and s_norm[1] == ":"
        if has_drive:
            if len(s_norm) < 3 or s_norm[2] != "\\":
                raise StoryBatchValidationError(
                    f"Drive-relative path rejected for {field_name} (use X:\\...): {s!r}"
                )
            if ":" in s_norm[2:]:
                raise StoryBatchValidationError(f"NTFS alternate data stream rejected for {field_name}: {s!r}")
            anchor = s_norm[:3]
            raw_segs = [seg for seg in s_norm[3:].split("\\") if seg]
            is_abs = True
        else:
            if ":" in s_norm:
                raise StoryBatchValidationError(f"NTFS alternate data stream rejected for {field_name}: {s!r}")
            if s_norm.startswith("\\"):
                raise StoryBatchValidationError(
                    f"Rooted drive-less path rejected for {field_name} (use X:\\...): {s!r}"
                )
            if not allow_relative:
                raise StoryBatchValidationError(f"{field_name} must be an absolute path: {s!r}")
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
                raise StoryBatchValidationError(f"{field_name} must be an absolute path: {s!r}")
            anchor = ""
            raw_segs = [seg for seg in s.split("/") if seg]
            is_abs = False

    clean_segs: List[str] = []
    for seg in raw_segs:
        if seg == "..":
            raise StoryBatchValidationError(f"Parent traversal ('..') segment rejected in {field_name}: {s!r}")
        if seg == ".":
            continue
        if os.name == "nt" and (":" in seg or seg.endswith((" ", "."))):
            raise StoryBatchValidationError(f"Ambiguous Windows path segment rejected in {field_name}: {s!r}")
        clean_segs.append(seg)

    if is_abs:
        target = Path(anchor).joinpath(*clean_segs) if clean_segs else Path(anchor)
    else:
        cwd = Path(os.getcwd())
        target = cwd.joinpath(*clean_segs) if clean_segs else cwd

    return assert_no_reparse_in_path(target, must_exist=must_exist)


def resolve_contained_path(
    root: Path,
    rel_str: str,
    *,
    must_exist: bool = False,
    field_name: str = "relative_path",
) -> Path:
    """Resolve a validated portable relative path strictly inside `root` without symlink escape."""
    clean_rel = validate_safe_relative_path(rel_str, field_name=field_name)
    root_abs = assert_no_reparse_in_path(root, must_exist=True)
    candidate = root_abs.joinpath(*clean_rel.split("/"))
    assert_no_reparse_in_path(candidate, must_exist=must_exist)

    root_id = norm_real_identity(root_abs)
    cand_id = norm_real_identity(candidate)
    if cand_id != root_id and not cand_id.startswith(root_id + os.sep):
        raise StoryBatchValidationError(f"Path {rel_str!r} escapes root '{root_abs}'.")
    return candidate


def _paths_overlap(path_a: Path, path_b: Path) -> bool:
    id_a = norm_real_identity(path_a)
    id_b = norm_real_identity(path_b)
    if id_a == id_b:
        return True
    if id_a.startswith(id_b + os.sep) or id_b.startswith(id_a + os.sep):
        return True
    try:
        if path_a.exists() and path_b.exists() and os.path.samefile(path_a, path_b):
            return True
    except OSError:
        pass
    return False


def assert_non_overlapping_paths(
    path_a: Path,
    path_b: Path,
    *,
    label_a: str,
    label_b: str,
) -> None:
    if _paths_overlap(path_a, path_b):
        raise StoryBatchValidationError(
            f"Aliased or overlapping paths rejected: {label_a} ('{path_a}') overlaps {label_b} ('{path_b}')."
        )


def make_bundle_slug(relative_path: str) -> str:
    """Build a deterministic, collision-resistant, Windows-safe directory slug for a relative bundle path."""
    clean_rel = validate_safe_relative_path(relative_path)
    no_ext = clean_rel[:-len(".unity3d")] if clean_rel.lower().endswith(".unity3d") else clean_rel
    base = _SAFE_SLUG_CHAR_RE.sub("_", no_ext.replace("/", "__")).strip("._-")
    if not base or _is_windows_reserved_name(base):
        base = "bundle"
    if len(base) > 48:
        base = base[:48].rstrip("._-") or "bundle"
    short_hash = hashlib.sha256(clean_rel.encode("utf-8")).hexdigest()[:8]
    return f"{base}_{short_hash}"


# ---------------------------------------------------------------------------
# Strict Bounded Reads & Atomic Same-Directory Writes
# ---------------------------------------------------------------------------
def read_bounded_bytes(
    path: Path,
    *,
    max_bytes: int,
    label: str = "file",
) -> Tuple[bytes, str]:
    """Read a regular non-reparse file from a single FD with size bound and SHA-256."""
    target = assert_no_reparse_in_path(path, must_exist=True)
    open_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    if nofollow:
        open_flags |= nofollow

    try:
        fd = os.open(str(target), open_flags)
    except OSError as exc:
        raise StoryBatchIOError(f"Failed to open {label} '{target}': {exc}") from exc

    try:
        with os.fdopen(fd, "rb", closefd=True) as fh:
            st_before = os.fstat(fh.fileno())
            if not stat.S_ISREG(st_before.st_mode):
                raise StoryBatchValidationError(f"{label} '{target}' is not a regular file.")
            if st_before.st_size > max_bytes:
                raise StoryBatchValidationError(
                    f"{label} '{target}' ({st_before.st_size} bytes) exceeds {max_bytes} byte limit."
                )
            chunks: List[bytes] = []
            total = 0
            limit_plus_one = max_bytes + 1
            while total < limit_plus_one:
                chunk = fh.read(min(65536, limit_plus_one - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            if total > max_bytes:
                raise StoryBatchValidationError(f"{label} '{target}' exceeds {max_bytes} byte limit.")
            st_after = os.fstat(fh.fileno())
            if (st_before.st_size, st_before.st_mtime_ns) != (st_after.st_size, st_after.st_mtime_ns):
                raise StoryBatchIOError(f"{label} '{target}' changed concurrently while reading.")
            raw = b"".join(chunks)
    except StoryBatchError:
        raise
    except OSError as exc:
        raise StoryBatchIOError(f"Failed to read {label} '{target}': {exc}") from exc

    return raw, hashlib.sha256(raw).hexdigest()


def read_strict_json_file(
    path: Path,
    *,
    max_bytes: int = MAX_BATCH_JSON_BYTES,
    label: str = "JSON file",
) -> Any:
    raw, _digest = read_bounded_bytes(path, max_bytes=max_bytes, label=label)
    try:
        return decode_strict_json_bytes(raw, max_bytes=max_bytes)
    except GlossaryError as exc:
        raise StoryBatchValidationError(f"Invalid {label} '{path}': {exc}") from exc


def ensure_safe_directory(directory: Path) -> Path:
    """Create `directory` safely while verifying no existing component is a symlink/reparse point."""
    target = assert_no_reparse_in_path(directory, must_exist=False)
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise StoryBatchIOError(f"Failed to create directory '{target}': {exc}") from exc
    return assert_no_reparse_in_path(target, must_exist=True)


def publish_file_atomic(
    staged_path: Path,
    dest_path: Path,
    *,
    overwrite: bool = False,
    forbidden_samefile_path: Optional[Path] = None,
) -> None:
    """Atomically publish `staged_path` (same filesystem) to `dest_path`.

    - Default (`overwrite=False`): create-if-absent via `os.rename()` on Windows
      (`FileExistsError` if present, zero ctypes) and `os.link()` + `os.unlink()` on POSIX.
    - Opt-in (`overwrite=True`): verifies pre-replace `lstat` (non-reparse, regular file,
      not aliased/hardlinked to `forbidden_samefile_path`) and uses bounded-retry `os.replace()`.
    """
    assert_no_reparse_in_path(dest_path.parent, must_exist=True)
    if not overwrite:
        if os.name == "nt":
            try:
                os.rename(staged_path, dest_path)
                return
            except FileExistsError as exc:
                raise StoryBatchValidationError(
                    f"Destination already exists (pass --overwrite to replace): '{dest_path}'"
                ) from exc
            except OSError as exc:
                raise StoryBatchIOError(f"Failed to publish '{dest_path}': {exc}") from exc
        else:
            try:
                os.link(staged_path, dest_path)
            except FileExistsError as exc:
                raise StoryBatchValidationError(
                    f"Destination already exists (pass --overwrite to replace): '{dest_path}'"
                ) from exc
            except OSError as exc:
                raise StoryBatchIOError(f"Failed to link '{dest_path}': {exc}") from exc
            try:
                os.unlink(staged_path)
            except OSError:
                pass
            return

    # Opt-in overwrite path with pre-replace stat verification and bounded retry
    expected_stat: Optional[Tuple[int, int, int, int]] = None
    try:
        pre_st = os.lstat(dest_path)
    except FileNotFoundError:
        pre_st = None
    except OSError as exc:
        raise StoryBatchIOError(f"Cannot inspect destination '{dest_path}': {exc}") from exc

    if pre_st is not None:
        if is_reparse_or_symlink(pre_st):
            raise StoryBatchValidationError(f"Refusing to overwrite symlink/reparse destination: '{dest_path}'")
        if not stat.S_ISREG(pre_st.st_mode):
            raise StoryBatchValidationError(f"Refusing to overwrite non-regular destination: '{dest_path}'")
        if forbidden_samefile_path is not None and forbidden_samefile_path.exists():
            try:
                if os.path.samefile(dest_path, forbidden_samefile_path):
                    raise StoryBatchValidationError(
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
                    raise StoryBatchValidationError(
                        f"Destination '{dest_path}' changed to symlink or non-regular file before replace."
                    )
                if expected_stat is not None:
                    cur_fp = (cur_st.st_dev, cur_st.st_ino, cur_st.st_mtime_ns, cur_st.st_size)
                    if cur_fp != expected_stat:
                        raise StoryBatchIOError(
                            f"Destination '{dest_path}' changed concurrently before atomic replace."
                        )
            os.replace(staged_path, dest_path)
            return
        except StoryBatchError:
            raise
        except (PermissionError, OSError) as exc:
            if attempt == 4:
                raise StoryBatchIOError(
                    f"Failed to replace '{dest_path}' after 5 attempts: {exc}"
                ) from exc
            time.sleep(0.05 * (2 ** attempt))


def write_bytes_atomic(dest_path: Path, data: bytes, *, overwrite: bool = True) -> None:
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
        publish_file_atomic(tmp_path, dest_path, overwrite=overwrite)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def write_text_atomic(dest_path: Path, text: str, *, overwrite: bool = True) -> None:
    """Write UTF-8 (no BOM, LF) text atomically."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    write_bytes_atomic(dest_path, normalized.encode("utf-8"), overwrite=overwrite)


def write_json_atomic(dest_path: Path, obj: Any, *, overwrite: bool = True) -> None:
    """Write deterministic UTF-8 (no BOM, LF) JSON atomically."""
    rendered = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    write_bytes_atomic(dest_path, rendered.encode("utf-8"), overwrite=overwrite)


# ---------------------------------------------------------------------------
# Canonical Digests (Corruption/Consistency & Review Binding)
# ---------------------------------------------------------------------------
def canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(
        obj,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def compute_binding_sha256(binding_payload: Mapping[str, Any]) -> str:
    """Compute canonical SHA-256 corruption/consistency digest for a workpack part.

    Note: This is an integrity/consistency digest against accidental corruption or
    stale manifests — NOT a cryptographic authenticity signature against an attacker
    with write access to the manifest. `verify.py` always re-derives every target
    against the live source bundle and pinned glossary snapshot.
    """
    return hashlib.sha256(canonical_json_bytes(binding_payload)).hexdigest()


def compute_review_sha256(
    *,
    bundle_id: str,
    relative_path: str,
    source_bundle_sha256: str,
    asset_name: str,
    asset_path_id: str,
    glossary_sha256: str,
    part_response_digests: Sequence[Tuple[int, str, str]],
    soft_flags: Sequence["SoftFlagFinding"],
) -> str:
    """Compute per-bundle review digest bound to exact part bindings, response bytes, and sorted soft findings."""
    ordered_parts = [
        [int(p_idx), str(b_sha), str(r_sha)]
        for p_idx, b_sha, r_sha in sorted(part_response_digests, key=lambda x: x[0])
    ]
    ordered_flags = sorted(
        [
            [f.part_index, f.target_kind, f.target_id, f.code, f.message]
            for f in soft_flags
        ]
    )
    payload = {
        "schema_version": VERIFY_SCHEMA_VERSION,
        "bundle_id": bundle_id,
        "relative_path": relative_path,
        "source_bundle_sha256": source_bundle_sha256.lower(),
        "asset_name": asset_name,
        "asset_path_id": asset_path_id,
        "glossary_sha256": glossary_sha256.lower(),
        "parts": ordered_parts,
        "soft_flags": ordered_flags,
    }
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


# ---------------------------------------------------------------------------
# Immutable Data Models (Zero Persisted Record.uid; String Signed-64 path_id)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ExtractedBox:
    """Durable extracted representation of one dialogue/narration box."""

    sparse_address: int
    box_index: int
    kind: str
    speaker: str
    normalized_header: str
    clean_text: str
    source_sha256: str
    segment_signature: Tuple[int, Tuple[int, ...]]
    raw_segments_sha256: str
    voice_cue: str
    is_continuation: bool
    is_multisegment: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sparse_address": self.sparse_address,
            "box_index": self.box_index,
            "kind": self.kind,
            "speaker": self.speaker,
            "normalized_header": self.normalized_header,
            "clean_text": self.clean_text,
            "source_sha256": self.source_sha256,
            "segment_signature": [self.segment_signature[0], list(self.segment_signature[1])],
            "raw_segments_sha256": self.raw_segments_sha256,
            "voice_cue": self.voice_cue,
            "is_continuation": self.is_continuation,
            "is_multisegment": self.is_multisegment,
        }


@dataclass(frozen=True)
class StoryExtract:
    """Durable extracted snapshot of one story .unity3d bundle."""

    schema_version: int
    bundle_id: str
    relative_path: str
    source_bundle_sha256: str
    source_bundle_size: int
    asset_name: str
    asset_path_id: str
    raw_script_sha256: str
    record_count: int
    box_count: int
    multisegment_count: int
    metadata: Mapping[str, str]
    boxes: Tuple[ExtractedBox, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "bundle_id": self.bundle_id,
            "relative_path": self.relative_path,
            "source_bundle_sha256": self.source_bundle_sha256,
            "source_bundle_size": self.source_bundle_size,
            "asset_name": self.asset_name,
            "asset_path_id": self.asset_path_id,
            "raw_script_sha256": self.raw_script_sha256,
            "record_count": self.record_count,
            "box_count": self.box_count,
            "multisegment_count": self.multisegment_count,
            "metadata": dict(self.metadata),
            "boxes": [b.to_dict() for b in self.boxes],
        }


@dataclass(frozen=True)
class WorkpackMetadataTarget:
    """Durable descriptor for one Box 0 metadata field included in Part 1."""

    field: str
    cmd_id: int
    source_sha256: str
    masked_sha256: str
    source_chars: int
    masked_chars: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "field": self.field,
            "cmd_id": self.cmd_id,
            "source_sha256": self.source_sha256,
            "masked_sha256": self.masked_sha256,
            "source_chars": self.source_chars,
            "masked_chars": self.masked_chars,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "WorkpackMetadataTarget":
        d = require_dict_keys(
            data,
            required=("field", "cmd_id", "source_sha256", "masked_sha256", "source_chars", "masked_chars"),
            context="WorkpackMetadataTarget",
        )
        field_name = require_str(d["field"], "field", allow_empty=False)
        if field_name not in ("title", "subtitle", "summary"):
            raise StoryBatchValidationError(f"Invalid metadata target field {field_name!r}.")
        cmd_id = require_int(d["cmd_id"], "cmd_id", minimum=0)
        expected_cmd = {"title": 0, "summary": 1, "subtitle": 32}[field_name]
        if cmd_id != expected_cmd:
            raise StoryBatchValidationError(
                f"Metadata field {field_name!r} has mismatched cmd_id {cmd_id} (expected {expected_cmd})."
            )
        return cls(
            field=field_name,
            cmd_id=cmd_id,
            source_sha256=require_sha256(d["source_sha256"], "source_sha256"),
            masked_sha256=require_sha256(d["masked_sha256"], "masked_sha256"),
            source_chars=require_int(d["source_chars"], "source_chars", minimum=0),
            masked_chars=require_int(d["masked_chars"], "masked_chars", minimum=0),
        )


@dataclass(frozen=True)
class WorkpackBoxTarget:
    """Durable process-independent dialogue target descriptor (zero Record.uid)."""

    sparse_address: int
    box_index: int
    kind: str
    original_speaker: str
    normalized_header: str
    source_sha256: str
    segment_signature: Tuple[int, Tuple[int, ...]]
    raw_segments_sha256: str
    masked_sha256: str
    voice_cue: str
    is_multisegment: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sparse_address": self.sparse_address,
            "box_index": self.box_index,
            "kind": self.kind,
            "original_speaker": self.original_speaker,
            "normalized_header": self.normalized_header,
            "source_sha256": self.source_sha256,
            "segment_signature": [self.segment_signature[0], list(self.segment_signature[1])],
            "raw_segments_sha256": self.raw_segments_sha256,
            "masked_sha256": self.masked_sha256,
            "voice_cue": self.voice_cue,
            "is_multisegment": self.is_multisegment,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "WorkpackBoxTarget":
        d = require_dict_keys(
            data,
            required=(
                "sparse_address",
                "box_index",
                "kind",
                "original_speaker",
                "normalized_header",
                "source_sha256",
                "segment_signature",
                "raw_segments_sha256",
                "masked_sha256",
                "voice_cue",
                "is_multisegment",
            ),
            context="WorkpackBoxTarget",
        )
        addr = require_int(d["sparse_address"], "sparse_address", minimum=1)
        b_idx = require_int(d["box_index"], "box_index", minimum=0)
        if b_idx + 1 != addr:
            raise StoryBatchValidationError(
                f"Inconsistent sparse_address #{addr} vs box_index {b_idx}."
            )
        seg_raw = d["segment_signature"]
        if not isinstance(seg_raw, list) or len(seg_raw) != 2 or not isinstance(seg_raw[1], list):
            raise StoryBatchValidationError(f"Malformed segment_signature for Box #{addr}.")
        seg_count = require_int(seg_raw[0], "segment_signature[0]", minimum=1)
        seg_cmds = tuple(require_int(c, "segment_signature[1][i]", minimum=0) for c in seg_raw[1])
        if len(seg_cmds) != seg_count:
            raise StoryBatchValidationError(f"segment_signature length mismatch for Box #{addr}.")
        return cls(
            sparse_address=addr,
            box_index=b_idx,
            kind=require_str(d["kind"], "kind", allow_empty=False),
            original_speaker=require_str(d["original_speaker"], "original_speaker", allow_empty=True),
            normalized_header=require_str(d["normalized_header"], "normalized_header", allow_empty=False),
            source_sha256=require_sha256(d["source_sha256"], "source_sha256"),
            segment_signature=(seg_count, seg_cmds),
            raw_segments_sha256=require_sha256(d["raw_segments_sha256"], "raw_segments_sha256"),
            masked_sha256=require_sha256(d["masked_sha256"], "masked_sha256"),
            voice_cue=require_str(d["voice_cue"], "voice_cue", allow_empty=True),
            is_multisegment=require_bool(d["is_multisegment"], "is_multisegment"),
        )


@dataclass(frozen=True)
class WorkpackPartManifest:
    """Durable manifest for one exported prompt/input part of a story bundle."""

    part_index: int
    part_count: int
    generation_nonce: str
    binding_sha256: str
    prompt_file: str
    input_file: str
    default_response_file: str
    metadata_targets: Tuple[WorkpackMetadataTarget, ...]
    box_targets: Tuple[WorkpackBoxTarget, ...]
    prompt_stats: Mapping[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "part_index": self.part_index,
            "part_count": self.part_count,
            "generation_nonce": self.generation_nonce,
            "binding_sha256": self.binding_sha256,
            "prompt_file": self.prompt_file,
            "input_file": self.input_file,
            "default_response_file": self.default_response_file,
            "metadata_targets": [m.to_dict() for m in self.metadata_targets],
            "box_targets": [b.to_dict() for b in self.box_targets],
            "prompt_stats": dict(self.prompt_stats),
        }

    @classmethod
    def from_dict(cls, data: Any) -> "WorkpackPartManifest":
        d = require_dict_keys(
            data,
            required=(
                "part_index",
                "part_count",
                "generation_nonce",
                "binding_sha256",
                "prompt_file",
                "input_file",
                "default_response_file",
                "metadata_targets",
                "box_targets",
                "prompt_stats",
            ),
            context="WorkpackPartManifest",
        )
        p_idx = require_int(d["part_index"], "part_index", minimum=1)
        p_cnt = require_int(d["part_count"], "part_count", minimum=1)
        if p_idx > p_cnt:
            raise StoryBatchValidationError(f"part_index {p_idx} exceeds part_count {p_cnt}.")
        if not isinstance(d["metadata_targets"], list) or not isinstance(d["box_targets"], list):
            raise StoryBatchValidationError("metadata_targets and box_targets must be lists.")
        if not isinstance(d["prompt_stats"], dict):
            raise StoryBatchValidationError("prompt_stats must be a JSON object.")
        return cls(
            part_index=p_idx,
            part_count=p_cnt,
            generation_nonce=require_str(d["generation_nonce"], "generation_nonce", allow_empty=False),
            binding_sha256=require_sha256(d["binding_sha256"], "binding_sha256"),
            prompt_file=validate_safe_relative_path(d["prompt_file"], field_name="prompt_file"),
            input_file=validate_safe_relative_path(d["input_file"], field_name="input_file"),
            default_response_file=validate_safe_relative_path(
                d["default_response_file"], field_name="default_response_file"
            ),
            metadata_targets=tuple(WorkpackMetadataTarget.from_dict(x) for x in d["metadata_targets"]),
            box_targets=tuple(WorkpackBoxTarget.from_dict(x) for x in d["box_targets"]),
            prompt_stats=dict(d["prompt_stats"]),
        )


@dataclass(frozen=True)
class StoryWorkpackManifest:
    """Durable per-bundle workpack manifest (schema v1)."""

    schema_version: int
    bundle_id: str
    relative_path: str
    source_bundle_sha256: str
    asset_name: str
    asset_path_id: str
    raw_script_sha256: str
    glossary_snapshot_file: str
    glossary_sha256: str
    multisegment_policy: str
    include_metadata: bool
    locked_addresses: Tuple[int, ...]
    excluded_locked: int
    excluded_continuation: int
    multisegment_count: int
    parts: Tuple[WorkpackPartManifest, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "bundle_id": self.bundle_id,
            "relative_path": self.relative_path,
            "source_bundle_sha256": self.source_bundle_sha256,
            "asset_name": self.asset_name,
            "asset_path_id": self.asset_path_id,
            "raw_script_sha256": self.raw_script_sha256,
            "glossary_snapshot_file": self.glossary_snapshot_file,
            "glossary_sha256": self.glossary_sha256,
            "multisegment_policy": self.multisegment_policy,
            "include_metadata": self.include_metadata,
            "locked_addresses": list(self.locked_addresses),
            "excluded_locked": self.excluded_locked,
            "excluded_continuation": self.excluded_continuation,
            "multisegment_count": self.multisegment_count,
            "parts": [p.to_dict() for p in self.parts],
        }

    @classmethod
    def from_dict(cls, data: Any) -> "StoryWorkpackManifest":
        d = require_dict_keys(
            data,
            required=(
                "schema_version",
                "bundle_id",
                "relative_path",
                "source_bundle_sha256",
                "asset_name",
                "asset_path_id",
                "raw_script_sha256",
                "glossary_snapshot_file",
                "glossary_sha256",
                "multisegment_policy",
                "include_metadata",
                "locked_addresses",
                "excluded_locked",
                "excluded_continuation",
                "multisegment_count",
                "parts",
            ),
            context="StoryWorkpackManifest",
        )
        ver = require_int(d["schema_version"], "schema_version", minimum=1)
        if ver != WORKPACK_SCHEMA_VERSION:
            raise StoryBatchValidationError(
                f"Unsupported workpack schema_version {ver} (expected {WORKPACK_SCHEMA_VERSION})."
            )
        policy = require_str(d["multisegment_policy"], "multisegment_policy", allow_empty=False)
        if policy != MULTISEGMENT_POLICY:
            raise StoryBatchValidationError(
                f"Unsupported multisegment_policy {policy!r} (expected {MULTISEGMENT_POLICY!r})."
            )
        if not isinstance(d["locked_addresses"], list):
            raise StoryBatchValidationError("locked_addresses must be a list of integers.")
        locked = tuple(require_int(a, "locked_addresses[i]", minimum=1) for a in d["locked_addresses"])
        if len(set(locked)) != len(locked):
            raise StoryBatchValidationError("Duplicate addresses in manifest locked_addresses.")
        if not isinstance(d["parts"], list) or not d["parts"]:
            raise StoryBatchValidationError("StoryWorkpackManifest must contain at least one part.")
        parts = tuple(WorkpackPartManifest.from_dict(p) for p in d["parts"])
        if [p.part_index for p in parts] != list(range(1, len(parts) + 1)):
            raise StoryBatchValidationError("Manifest parts must be numbered sequentially 1..N.")
        if any(p.part_count != len(parts) for p in parts):
            raise StoryBatchValidationError("Manifest part_count mismatch across parts.")
        return cls(
            schema_version=ver,
            bundle_id=validate_safe_basename(d["bundle_id"], field_name="bundle_id"),
            relative_path=validate_safe_relative_path(d["relative_path"], field_name="relative_path"),
            source_bundle_sha256=require_sha256(d["source_bundle_sha256"], "source_bundle_sha256"),
            asset_name=require_str(d["asset_name"], "asset_name", allow_empty=True),
            asset_path_id=require_signed_int_str(d["asset_path_id"], "asset_path_id"),
            raw_script_sha256=require_sha256(d["raw_script_sha256"], "raw_script_sha256"),
            glossary_snapshot_file=validate_safe_basename(
                d["glossary_snapshot_file"], field_name="glossary_snapshot_file"
            ),
            glossary_sha256=require_sha256(d["glossary_sha256"], "glossary_sha256"),
            multisegment_policy=policy,
            include_metadata=require_bool(d["include_metadata"], "include_metadata"),
            locked_addresses=locked,
            excluded_locked=require_int(d["excluded_locked"], "excluded_locked", minimum=0),
            excluded_continuation=require_int(d["excluded_continuation"], "excluded_continuation", minimum=0),
            multisegment_count=require_int(d["multisegment_count"], "multisegment_count", minimum=0),
            parts=parts,
        )


@dataclass(frozen=True)
class BatchBundleEntry:
    """One bundle entry inside root `batch_manifest.json`."""

    bundle_id: str
    relative_path: str
    source_bundle_sha256: str
    asset_name: str
    asset_path_id: str
    manifest_file: str
    part_count: int
    dialogue_target_count: int
    metadata_field_count: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "bundle_id": self.bundle_id,
            "relative_path": self.relative_path,
            "source_bundle_sha256": self.source_bundle_sha256,
            "asset_name": self.asset_name,
            "asset_path_id": self.asset_path_id,
            "manifest_file": self.manifest_file,
            "part_count": self.part_count,
            "dialogue_target_count": self.dialogue_target_count,
            "metadata_field_count": self.metadata_field_count,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "BatchBundleEntry":
        d = require_dict_keys(
            data,
            required=(
                "bundle_id",
                "relative_path",
                "source_bundle_sha256",
                "asset_name",
                "asset_path_id",
                "manifest_file",
                "part_count",
                "dialogue_target_count",
                "metadata_field_count",
            ),
            context="BatchBundleEntry",
        )
        return cls(
            bundle_id=validate_safe_basename(d["bundle_id"], field_name="bundle_id"),
            relative_path=validate_safe_relative_path(d["relative_path"], field_name="relative_path"),
            source_bundle_sha256=require_sha256(d["source_bundle_sha256"], "source_bundle_sha256"),
            asset_name=require_str(d["asset_name"], "asset_name", allow_empty=True),
            asset_path_id=require_signed_int_str(d["asset_path_id"], "asset_path_id"),
            manifest_file=validate_safe_relative_path(d["manifest_file"], field_name="manifest_file"),
            part_count=require_int(d["part_count"], "part_count", minimum=1),
            dialogue_target_count=require_int(d["dialogue_target_count"], "dialogue_target_count", minimum=0),
            metadata_field_count=require_int(d["metadata_field_count"], "metadata_field_count", minimum=0),
        )


@dataclass(frozen=True)
class BatchWorkpackManifest:
    """Root `batch_manifest.json` published last after all bundle workpacks succeed."""

    schema_version: int
    glossary_snapshot_file: str
    glossary_sha256: str
    multisegment_policy: str
    include_metadata: bool
    max_boxes: int
    max_chars: int
    bundles: Tuple[BatchBundleEntry, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "glossary_snapshot_file": self.glossary_snapshot_file,
            "glossary_sha256": self.glossary_sha256,
            "multisegment_policy": self.multisegment_policy,
            "include_metadata": self.include_metadata,
            "max_boxes": self.max_boxes,
            "max_chars": self.max_chars,
            "bundles": [b.to_dict() for b in self.bundles],
        }

    @classmethod
    def from_dict(cls, data: Any) -> "BatchWorkpackManifest":
        d = require_dict_keys(
            data,
            required=(
                "schema_version",
                "glossary_snapshot_file",
                "glossary_sha256",
                "multisegment_policy",
                "include_metadata",
                "max_boxes",
                "max_chars",
                "bundles",
            ),
            context="BatchWorkpackManifest",
        )
        ver = require_int(d["schema_version"], "schema_version", minimum=1)
        if ver != BATCH_MANIFEST_SCHEMA_VERSION:
            raise StoryBatchValidationError(
                f"Unsupported batch manifest schema_version {ver} (expected {BATCH_MANIFEST_SCHEMA_VERSION})."
            )
        policy = require_str(d["multisegment_policy"], "multisegment_policy", allow_empty=False)
        if policy != MULTISEGMENT_POLICY:
            raise StoryBatchValidationError(
                f"Unsupported multisegment_policy {policy!r} (expected {MULTISEGMENT_POLICY!r})."
            )
        if not isinstance(d["bundles"], list) or not d["bundles"]:
            raise StoryBatchValidationError("BatchWorkpackManifest must contain at least one bundle.")
        bundles = tuple(BatchBundleEntry.from_dict(b) for b in d["bundles"])
        if len({b.bundle_id for b in bundles}) != len(bundles):
            raise StoryBatchValidationError("Duplicate bundle_id in batch_manifest.json.")
        if len({b.relative_path for b in bundles}) != len(bundles):
            raise StoryBatchValidationError("Duplicate relative_path in batch_manifest.json.")
        return cls(
            schema_version=ver,
            glossary_snapshot_file=validate_safe_basename(
                d["glossary_snapshot_file"], field_name="glossary_snapshot_file"
            ),
            glossary_sha256=require_sha256(d["glossary_sha256"], "glossary_sha256"),
            multisegment_policy=policy,
            include_metadata=require_bool(d["include_metadata"], "include_metadata"),
            max_boxes=require_int(d["max_boxes"], "max_boxes", minimum=1),
            max_chars=require_int(d["max_chars"], "max_chars", minimum=1),
            bundles=bundles,
        )


@dataclass(frozen=True)
class SoftFlagFinding:
    """Typed soft-flag finding sourced strictly from GlossaryDiagnostic(severity='soft_flag')."""

    part_index: int
    target_kind: str  # "box" | "metadata"
    target_id: str    # "#12" | "title" | "subtitle" | "summary"
    code: str
    message: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "part_index": self.part_index,
            "target_kind": self.target_kind,
            "target_id": self.target_id,
            "code": self.code,
            "message": self.message,
        }


@dataclass(frozen=True)
class BundleVerifyReport:
    """Verification result for one story bundle."""

    bundle_id: str
    relative_path: str
    status: str  # "pass" | "soft_flag" | "hard_reject" | "io_error"
    source_bundle_sha256: str
    asset_name: str
    asset_path_id: str
    glossary_sha256: str
    part_count: int
    verified_dialogue_count: int
    changed_dialogue_count: int
    verified_metadata_count: int
    changed_metadata_count: int
    hard_errors: Tuple[str, ...] = ()
    soft_flags: Tuple[SoftFlagFinding, ...] = ()
    avoid_warnings: Tuple[str, ...] = ()
    review_sha256: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "bundle_id": self.bundle_id,
            "relative_path": self.relative_path,
            "status": self.status,
            "source_bundle_sha256": self.source_bundle_sha256,
            "asset_name": self.asset_name,
            "asset_path_id": self.asset_path_id,
            "glossary_sha256": self.glossary_sha256,
            "part_count": self.part_count,
            "verified_dialogue_count": self.verified_dialogue_count,
            "changed_dialogue_count": self.changed_dialogue_count,
            "verified_metadata_count": self.verified_metadata_count,
            "changed_metadata_count": self.changed_metadata_count,
            "hard_errors": list(self.hard_errors),
            "soft_flags": [f.to_dict() for f in self.soft_flags],
            "avoid_warnings": list(self.avoid_warnings),
            "review_sha256": self.review_sha256,
        }


@dataclass(frozen=True)
class BatchVerifyReport:
    """Aggregated verification result across one or more bundles."""

    schema_version: int
    ok: bool
    exit_code: int
    bundles: Tuple[BundleVerifyReport, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "ok": self.ok,
            "exit_code": self.exit_code,
            "bundles": [b.to_dict() for b in self.bundles],
        }


@dataclass(frozen=True)
class BundleRebuildReport:
    """Rebuild outcome for one story bundle."""

    bundle_id: str
    relative_path: str
    status: str  # "rebuilt" | "rejected" | "io_error"
    source_bundle_sha256: str
    output_path: str
    output_bundle_sha256: str = ""
    output_bundle_size: int = 0
    changed_dialogue_count: int = 0
    changed_metadata_count: int = 0
    xu003_clean: bool = False
    reopen_verified: bool = False
    accepted_soft_flags: Tuple[SoftFlagFinding, ...] = ()
    review_sha256: str = ""
    errors: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "bundle_id": self.bundle_id,
            "relative_path": self.relative_path,
            "status": self.status,
            "source_bundle_sha256": self.source_bundle_sha256,
            "output_path": self.output_path,
            "output_bundle_sha256": self.output_bundle_sha256,
            "output_bundle_size": self.output_bundle_size,
            "changed_dialogue_count": self.changed_dialogue_count,
            "changed_metadata_count": self.changed_metadata_count,
            "xu003_clean": self.xu003_clean,
            "reopen_verified": self.reopen_verified,
            "accepted_soft_flags": [f.to_dict() for f in self.accepted_soft_flags],
            "review_sha256": self.review_sha256,
            "errors": list(self.errors),
        }


@dataclass(frozen=True)
class BatchRebuildReport:
    """Aggregated rebuild result across one or more bundles."""

    schema_version: int
    ok: bool
    exit_code: int
    bundles: Tuple[BundleRebuildReport, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "ok": self.ok,
            "exit_code": self.exit_code,
            "bundles": [b.to_dict() for b in self.bundles],
        }
