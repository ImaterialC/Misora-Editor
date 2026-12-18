#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bounded external-file acquisition and strict JSON decoding for GLOSS-01 (DL-02).

Pure Python standard library only. Never performs background polling or stat-only freshness.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .models import (
    GlossaryLimitError,
    GlossaryLoadError,
    GlossaryPathError,
    ImmutableCatalogue,
    MAX_EXTERNAL_JSON_BYTES,
    MAX_JSON_DEPTH,
    MAX_JSON_NODES,
)

_FILE_ATTRIBUTE_REPARSE_POINT = 0x0400


@dataclass(frozen=True)
class AcquiredFileBytes:
    """Result of a bounded, identity-verified read-only file acquisition."""

    canonical_path: Path
    raw_bytes: bytes
    sha256: str
    byte_size: int


def _strip_extended_prefix(path_str: str) -> str:
    if os.name != "nt":
        return path_str
    if path_str[:8].upper() == "\\\\?\\UNC\\":
        return "\\\\" + path_str[8:]
    if path_str.startswith("\\\\?\\") and len(path_str) >= 7 and path_str[5] == ":":
        return path_str[4:]
    return path_str


def _norm_identity(path_str: str) -> str:
    cleaned = _strip_extended_prefix(path_str)
    return os.path.normcase(os.path.abspath(cleaned))


def _is_reparse_or_symlink(st: os.stat_result) -> bool:
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & _FILE_ATTRIBUTE_REPARSE_POINT)


def _split_raw_path_segments(raw_str: str) -> Tuple[str, List[str]]:
    if os.name == "nt":
        s = raw_str.replace("/", "\\")
        drive = s[:3]  # Validated X:\
        rest = s[3:]
        segs = [seg for seg in rest.split("\\") if seg and seg != "."]
        return drive, segs
    anchor = "/"
    rest = raw_str.lstrip("/")
    segs = [seg for seg in rest.split("/") if seg and seg != "."]
    return anchor, segs


def validate_external_glossary_path(raw_path: str | Path) -> Path:
    """Validate an external glossary file path strictly before resolving (DL-02).

    Rejects:
    - blank/non-string paths and NUL bytes
    - relative paths and drive-relative paths
    - UNC paths (\\\\server\\share) and Win32 device namespaces (\\\\.\\, \\\\?\\)
    - NTFS alternate data streams (':' after drive prefix) and ambiguous trailing space/dot names
    - raw '..' traversal segments
    - detectable symlink or NTFS reparse-point components across every prefix
    - directories and non-regular files
    """
    if isinstance(raw_path, Path):
        raw_str = str(raw_path)
    elif isinstance(raw_path, str):
        raw_str = raw_path
    else:
        raise GlossaryPathError("Glossary path must be a string or Path.")

    if not raw_str or not raw_str.strip():
        raise GlossaryPathError("Glossary path is empty.")
    if "\x00" in raw_str:
        raise GlossaryPathError("Glossary path contains NUL byte.")
    if raw_str != raw_str.strip():
        # Preserve reject-untrusted-whitespace discipline if leading/trailing spaces exist
        raw_str = raw_str.strip()

    if os.name == "nt":
        s = raw_str.replace("/", "\\")
        if s.startswith("\\\\"):
            raise GlossaryPathError("UNC and Win32 device paths are rejected for external glossaries.")
        if not (len(s) >= 3 and s[0].isascii() and s[0].isalpha() and s[1] == ":" and s[2] == "\\"):
            raise GlossaryPathError("Glossary path must be an absolute local drive-letter path (e.g. C:\\...).")
        if ":" in s[2:]:
            raise GlossaryPathError("NTFS alternate data streams are rejected.")
    else:
        if not raw_str.startswith("/"):
            raise GlossaryPathError("Glossary path must be an absolute local path.")

    anchor, segments = _split_raw_path_segments(raw_str)
    if not segments:
        raise GlossaryPathError("Glossary path must reference a regular file, not a drive or root directory.")
    for seg in segments:
        if seg == "..":
            raise GlossaryPathError("Parent traversal ('..') segments are rejected in glossary paths.")
        if os.name == "nt":
            if ":" in seg or seg.endswith((" ", ".")):
                raise GlossaryPathError("Ambiguous or alternate-stream path segment rejected.")

    # Walk every prefix component before resolving
    cur = Path(anchor)
    try:
        root_st = os.lstat(cur)
    except OSError as exc:
        raise GlossaryPathError(f"Cannot inspect glossary root '{cur}': {exc}") from exc
    if _is_reparse_or_symlink(root_st):
        raise GlossaryPathError(f"Symlink or reparse point rejected at '{cur}'.")

    for idx, seg in enumerate(segments):
        cur = cur / seg
        try:
            st = os.lstat(cur)
        except OSError as exc:
            raise GlossaryPathError(f"Cannot access glossary path '{cur}': {exc}") from exc
        if _is_reparse_or_symlink(st):
            raise GlossaryPathError(f"Symlink or reparse point rejected at '{cur}'.")
        is_last = (idx == len(segments) - 1)
        if not is_last:
            if not stat.S_ISDIR(st.st_mode):
                raise GlossaryPathError(f"Non-directory path component at '{cur}'.")
        else:
            if stat.S_ISDIR(st.st_mode):
                raise GlossaryPathError(f"Glossary path '{cur}' is a directory, expected a JSON file.")
            if not stat.S_ISREG(st.st_mode):
                raise GlossaryPathError(f"Glossary path '{cur}' is not a regular file.")

    try:
        resolved = cur.resolve(strict=True)
    except OSError as exc:
        raise GlossaryPathError(f"Cannot resolve glossary path '{cur}': {exc}") from exc

    if _norm_identity(str(resolved)) != _norm_identity(str(cur)):
        raise GlossaryPathError("Resolved glossary path identity diverged from expected local path.")

    return cur


def _capture_handle_stamp(fd: int, expected_path: Path) -> Tuple[int, int, int, int, int]:
    """Verify opened file descriptor is regular and capture identity/size/timestamps."""
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode):
        raise GlossaryPathError("Opened glossary file descriptor is not a regular file.")
    try:
        path_st = os.lstat(expected_path)
    except OSError as exc:
        raise GlossaryPathError(f"Glossary path disappeared during read: {exc}") from exc
    if _is_reparse_or_symlink(path_st) or not os.path.samestat(info, path_st):
        raise GlossaryPathError("Glossary file was replaced or redirected during open.")

    change_ns = info.st_ctime_ns
    if os.name == "nt":
        import ctypes
        import msvcrt

        handle = ctypes.c_void_p(msvcrt.get_osfhandle(fd))
        buf = ctypes.create_unicode_buffer(32768)
        size = ctypes.windll.kernel32.GetFinalPathNameByHandleW(handle, buf, len(buf), 0)
        if not (0 < size < len(buf)):
            raise GlossaryPathError("Could not verify final path of opened glossary handle.")
        if _norm_identity(buf.value) != _norm_identity(str(expected_path)):
            raise GlossaryPathError("Opened glossary handle points to a different path.")
        basic = (ctypes.c_int64 * 5)()
        if ctypes.windll.kernel32.GetFileInformationByHandleEx(handle, 0, basic, ctypes.sizeof(basic)):
            change_ns = (basic[3] - 116444736000000000) * 100

    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, change_ns)


def acquire_glossary_bytes(
    raw_path: str | Path,
    *,
    max_bytes: int = MAX_EXTERNAL_JSON_BYTES,
) -> AcquiredFileBytes:
    """Perform a bounded, identity-checked read-only acquisition of an external glossary file."""
    target = validate_external_glossary_path(raw_path)

    open_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    if nofollow:
        open_flags |= nofollow

    try:
        fd = os.open(str(target), open_flags)
    except OSError as exc:
        raise GlossaryLoadError(f"Failed to open glossary file '{target}': {exc}") from exc

    try:
        with os.fdopen(fd, "rb", closefd=True) as stream:
            stamp_before = _capture_handle_stamp(stream.fileno(), target)
            if stamp_before[2] > max_bytes:
                raise GlossaryLimitError(
                    f"Glossary file exceeds {max_bytes} byte limit ({stamp_before[2]} bytes)."
                )
            chunks: List[bytes] = []
            total = 0
            limit_plus_one = max_bytes + 1
            while total < limit_plus_one:
                chunk = stream.read(min(65536, limit_plus_one - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            if total > max_bytes:
                raise GlossaryLimitError(
                    f"Glossary file exceeds {max_bytes} byte limit."
                )
            raw_bytes = b"".join(chunks)
            stamp_after = _capture_handle_stamp(stream.fileno(), target)
            if stamp_after != stamp_before:
                raise GlossaryLoadError("Glossary file changed during read; acquisition aborted.")
            # Re-verify path components after reading
            validate_external_glossary_path(target)
    except GlossaryPathError:
        raise
    except GlossaryLimitError:
        raise
    except GlossaryLoadError:
        raise
    except OSError as exc:
        raise GlossaryLoadError(f"Failed reading glossary file '{target}': {exc}") from exc

    digest = hashlib.sha256(raw_bytes).hexdigest()
    return AcquiredFileBytes(
        canonical_path=target,
        raw_bytes=raw_bytes,
        sha256=digest,
        byte_size=len(raw_bytes),
    )


def _reject_nonfinite(token: str) -> Any:
    raise GlossaryLoadError(f"Non-finite JSON constant {token!r} is rejected.")


def _strict_object_pairs_hook(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    obj: Dict[str, Any] = {}
    for k, v in pairs:
        if k in obj:
            raise GlossaryLoadError(f"Duplicate JSON object key {k!r} is rejected.")
        obj[k] = v
    return obj


def _check_json_structure_bounds(
    root: Any,
    *,
    max_depth: int = MAX_JSON_DEPTH,
    max_nodes: int = MAX_JSON_NODES,
) -> None:
    """Iteratively enforce JSON nesting depth and total node count bounds."""
    stack: List[Tuple[Any, int]] = [(root, 1)]
    nodes = 0
    while stack:
        val, depth = stack.pop()
        if depth > max_depth:
            raise GlossaryLimitError(f"JSON nesting depth exceeds maximum of {max_depth}.")
        nodes += 1
        if nodes > max_nodes:
            raise GlossaryLimitError(f"JSON aggregate node count exceeds maximum of {max_nodes}.")
        if isinstance(val, dict):
            for child in val.values():
                stack.append((child, depth + 1))
        elif isinstance(val, list):
            for child in val:
                stack.append((child, depth + 1))


def decode_strict_json_bytes(
    raw_bytes: bytes,
    *,
    max_bytes: int = MAX_EXTERNAL_JSON_BYTES,
    max_depth: int = MAX_JSON_DEPTH,
    max_nodes: int = MAX_JSON_NODES,
) -> Any:
    """Strictly decode UTF-8 JSON bytes rejecting BOM, duplicate keys, non-finite numbers, and oversized trees."""
    if not isinstance(raw_bytes, (bytes, bytearray)):
        raise GlossaryLoadError("Glossary payload must be bytes.")
    if len(raw_bytes) > max_bytes:
        raise GlossaryLimitError(f"Glossary payload exceeds {max_bytes} byte limit.")
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        raise GlossaryLoadError("UTF-8 BOM is not permitted in strict glossary JSON.")
    try:
        text = raw_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise GlossaryLoadError(f"Invalid UTF-8 in glossary JSON: {exc}") from exc

    try:
        data = json.loads(
            text,
            parse_constant=_reject_nonfinite,
            object_pairs_hook=_strict_object_pairs_hook,
        )
    except GlossaryLoadError:
        raise
    except (json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise GlossaryLoadError(f"Malformed glossary JSON: {exc}") from exc

    _check_json_structure_bounds(data, max_depth=max_depth, max_nodes=max_nodes)
    return data


def load_glossary_file(
    raw_path: str | Path,
    *,
    cached_catalogue: Optional[ImmutableCatalogue] = None,
    max_bytes: int = MAX_EXTERNAL_JSON_BYTES,
) -> ImmutableCatalogue:
    """Acquire, strictly decode, and validate an external glossary v3 file.

    Reuses `cached_catalogue` if and only if a fresh bounded read produces the
    identical SHA-256 digest.
    """
    from .validation import build_validated_catalogue

    acquired = acquire_glossary_bytes(raw_path, max_bytes=max_bytes)
    if cached_catalogue is not None and cached_catalogue.sha256 == acquired.sha256:
        return cached_catalogue

    data = decode_strict_json_bytes(acquired.raw_bytes, max_bytes=max_bytes)
    return build_validated_catalogue(
        data,
        sha256=acquired.sha256,
        byte_size=acquired.byte_size,
    )
