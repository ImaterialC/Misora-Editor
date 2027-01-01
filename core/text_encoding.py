#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.text_encoding - Deterministic BOM & Strict Encoding Manager
========================================================================
Provides strict, loss-free decoding and encoding for text files, XUAT dictionaries,
and story scripts across Princess Connect! Re:Dive assets.

Deterministic BOM hierarchy:
  1. UTF-8 BOM (b"\\xef\\xbb\\xbf") -> utf-8 (has_bom=True)
  2. UTF-16 LE BOM (b"\\xff\\xfe") -> utf-16-le (has_bom=True)
  3. UTF-16 BE BOM (b"\\xfe\\xff") -> utf-16-be (has_bom=True)
  4. Strict UTF-8 (no BOM)
  5. Strict Japanese CP932 / Windows-31J (Shift-JIS superset)
  6. Raises UnicodeDecodeError without silent corruption (Rule 10).
"""
from __future__ import annotations

import codecs
import hashlib
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, NamedTuple, Optional, Tuple, Union

BOM_UTF8: bytes = b"\xef\xbb\xbf"
BOM_UTF16_LE: bytes = b"\xff\xfe"
BOM_UTF16_BE: bytes = b"\xfe\xff"


@dataclass(frozen=True)
class DecodedText:
    """Represents strictly decoded text with preserved encoding and format metadata."""
    text: str
    encoding: str
    has_bom: bool
    newline: str  # "\r\n", "\n", or "\r"
    bom_bytes: bytes


def split_lines_preserve_eol(text: str) -> List[Tuple[str, str]]:
    """Split text strictly on ASCII CRLF/CR/LF while preserving each line's exact EOL.

    Never splits on Unicode line separators (U+2028, U+2029, U+0085, etc.), never
    emits a spurious trailing ("", "") pair when text ends with an EOL, and returns
    [] for an empty string.
    """
    if not text:
        return []
    pairs: List[Tuple[str, str]] = []
    for m in re.finditer(r"([^\r\n]*)(\r\n|\r|\n|$)", text):
        if m.start() == len(text):
            break
        pairs.append((m.group(1), m.group(2)))
    return pairs


def _is_plausible_cp932(text: str) -> bool:
    """Verify that decoded CP932 text genuinely represents Japanese text.

    Rejects non-Japanese binary noise where stray bytes (such as \x80-\x9f) decode to
    unassigned C1 control codes or private-use characters without any actual CJK characters.
    """
    has_cjk = False
    for ch in text:
        if ("\x7f" <= ch <= "\x9f" or "\ue000" <= ch <= "\uf8ff"
                or (ch < " " and ch not in "\t\r\n")):
            return False
        # Japanese CJK ranges:
        # \u3000-\u303f: CJK symbols and punctuation
        # \u3040-\u309f: Hiragana
        # \u30a0-\u30ff: Katakana
        # \u4e00-\u9fff: CJK Unified Ideographs
        # \uff61-\uff9f: Halfwidth Katakana
        if (
            "\u3000" <= ch <= "\u30ff"
            or "\u4e00" <= ch <= "\u9fff"
            or "\uff01" <= ch <= "\uff60"
            or "\uff61" <= ch <= "\uff9f"
        ):
            has_cjk = True
    return has_cjk


def detect_encoding_and_decode(raw_bytes: bytes) -> DecodedText:
    """Deterministically detect BOM and decode bytes strictly without data corruption (S8b-3).

    Raises:
        UnicodeDecodeError: If raw_bytes cannot be decoded strictly with any supported encoding.
    """
    encoding: str = "utf-8"
    has_bom: bool = False
    bom_bytes: bytes = b""
    text: str = ""

    # 1. BOM detection
    if raw_bytes.startswith(BOM_UTF8):
        has_bom = True
        bom_bytes = BOM_UTF8
        encoding = "utf-8"
        text = raw_bytes[len(BOM_UTF8):].decode("utf-8")
    elif raw_bytes.startswith(BOM_UTF16_LE):
        has_bom = True
        bom_bytes = BOM_UTF16_LE
        encoding = "utf-16-le"
        text = raw_bytes[len(BOM_UTF16_LE):].decode("utf-16-le")
    elif raw_bytes.startswith(BOM_UTF16_BE):
        has_bom = True
        bom_bytes = BOM_UTF16_BE
        encoding = "utf-16-be"
        text = raw_bytes[len(BOM_UTF16_BE):].decode("utf-16-be")
    else:
        # 2. Strict UTF-8 without BOM
        try:
            text = raw_bytes.decode("utf-8")
            encoding = "utf-8"
            has_bom = False
            bom_bytes = b""
        except UnicodeDecodeError as utf8_err:
            # 3. Strict CP932 / Windows-31J (Japanese Shift-JIS superset with CJK validation)
            try:
                candidate = raw_bytes.decode("cp932")
                if not _is_plausible_cp932(candidate):
                    raise UnicodeDecodeError(
                        utf8_err.encoding,
                        utf8_err.object,
                        utf8_err.start,
                        utf8_err.end,
                        f"Non-UTF8 bytes do not contain plausible Japanese CP932 text: {utf8_err.reason}"
                    )
                text = candidate
                encoding = "cp932"
                has_bom = False
                bom_bytes = b""
            except UnicodeDecodeError:
                # Re-raise the primary utf8_err with clear context
                raise UnicodeDecodeError(
                    utf8_err.encoding,
                    utf8_err.object,
                    utf8_err.start,
                    utf8_err.end,
                    f"Strict decoding failed for utf-8 and cp932: {utf8_err.reason}"
                ) from utf8_err

    # 4. Detect native newline
    if "\x00" in text:
        raise UnicodeDecodeError(encoding, raw_bytes, 0, len(raw_bytes), "NUL in text")
    if "\r\n" in text:
        newline = "\r\n"
    elif "\r" in text and "\n" not in text:
        newline = "\r"
    else:
        newline = "\n"

    return DecodedText(
        text=text,
        encoding=encoding,
        has_bom=has_bom,
        newline=newline,
        bom_bytes=bom_bytes,
    )


def encode_with_metadata(
    text: str,
    encoding: str = "utf-8",
    has_bom: bool = False,
    newline: Optional[str] = None,
) -> bytes:
    """Encode text strictly, normalizing line endings and prepending BOM if requested."""
    if newline is not None:
        # Split on any newline variant and rejoin with the target newline
        lines = re.split(r"\r\n|\r|\n", text)
        text = newline.join(lines)

    norm_enc = codecs.lookup(encoding).name
    data = text.encode(encoding)

    if has_bom:
        if norm_enc == "utf-8":
            return BOM_UTF8 + data
        elif norm_enc == "utf-16-le":
            return BOM_UTF16_LE + data
        elif norm_enc == "utf-16-be":
            return BOM_UTF16_BE + data

    return data


def read_text_file_strictly(path: Union[str, Path]) -> DecodedText:
    """Read a text file strictly from disk, returning decoded content with encoding metadata."""
    path = Path(path)
    raw_bytes = path.read_bytes()
    return detect_encoding_and_decode(raw_bytes)


class ExternalFileModifiedError(OSError):
    """Raised when a target text/v2 file on disk changed externally before or during atomic write."""

    def __init__(
        self,
        message: str,
        path: Optional[Union[str, Path]] = None,
        expected_sha256: Optional[str] = None,
        actual_sha256: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.path: Optional[Path] = Path(path) if path is not None else None
        self.expected_sha256: Optional[str] = expected_sha256
        self.actual_sha256: Optional[str] = actual_sha256


class _TextDestination(NamedTuple):
    path: Path
    identity: Optional[Tuple[int, int, int, int]]
    sha256: Optional[str]


def _stable_file_sha256(path: Path) -> Tuple[int, int, str]:
    """Read a regular file from a single FD and return stable (size, mtime_ns, sha256)."""
    for _attempt in range(2):
        with open(path, "rb") as fh:
            st_before = os.fstat(fh.fileno())
            h = hashlib.sha256()
            total_size = 0
            while True:
                chunk = fh.read(65536)
                if not chunk:
                    break
                h.update(chunk)
                total_size += len(chunk)
            st_after = os.fstat(fh.fileno())
        if (
            (st_before.st_size, st_before.st_mtime_ns) == (st_after.st_size, st_after.st_mtime_ns)
            and total_size == st_after.st_size
        ):
            return total_size, st_after.st_mtime_ns, h.hexdigest()
    raise ExternalFileModifiedError(
        f"File '{path.name}' was modified concurrently while verifying its fingerprint.",
        path,
    )


def _text_destination(path: Path, expected_sha: Optional[str] = None) -> _TextDestination:
    """Capture and verify target file identity + SHA-256 before conditional atomic replace."""
    expected = expected_sha.lower() if expected_sha is not None else None
    resolved = path.resolve()
    try:
        st = path.stat()
    except FileNotFoundError:
        if expected is None and not path.is_symlink():
            return _TextDestination(resolved, None, None)
        raise ExternalFileModifiedError(
            f"Target file '{path.name}' no longer exists on disk.",
            path,
            expected,
        ) from None

    def _ident(stat_res: os.stat_result) -> Tuple[int, int, int, int]:
        return stat_res.st_dev, stat_res.st_ino, stat_res.st_size, stat_res.st_mtime_ns

    try:
        size, mtime_ns, sha = _stable_file_sha256(path)
        current = path.stat()
    except FileNotFoundError as exc:
        raise ExternalFileModifiedError(
            f"Target file '{path.name}' no longer exists on disk.",
            path,
            expected,
        ) from exc

    if (
        _ident(st) != _ident(current)
        or resolved != path.resolve()
        or (size, mtime_ns) != (st.st_size, st.st_mtime_ns)
        or (expected is not None and sha != expected)
    ):
        raise ExternalFileModifiedError(
            f"Target file '{path.name}' was modified externally on disk before save.",
            path,
            expected,
            sha,
        )
    return _TextDestination(resolved, _ident(st), sha)


def _verify_text_destination(path: Path, accepted: _TextDestination) -> None:
    """Re-verify target identity and SHA immediately prior to each os.replace attempt."""
    live = _text_destination(path, accepted.sha256)
    if live != accepted:
        raise ExternalFileModifiedError(
            f"Target file '{path.name}' was modified concurrently on disk during save.",
            path,
            accepted.sha256,
            live.sha256,
        )


def write_atomic_bytes(
    path: Union[str, Path],
    data: bytes,
    *,
    expected_source_sha256: Optional[str] = None,
    verify_postimage: bool = False,
) -> None:
    """Atomically write exact bytes with optional conditional preimage check and postimage verification.

    Note: Per-attempt identity recheck narrows the check-to-replace TOCTOU window but cannot
    establish an OS-level lock across independent processes; verify_postimage detects immediate
    external overwrites after os.replace.
    """
    path = Path(path)
    accepted: Optional[_TextDestination] = None
    if expected_source_sha256 is not None:
        accepted = _text_destination(path, expected_source_sha256)

    tmp_file = path.with_name(f"{path.name}.{os.getpid()}_{time.time_ns()}.tmp")
    try:
        tmp_file.write_bytes(data)

        last_err: Optional[Exception] = None
        for attempt in range(5):
            try:
                if accepted is not None:
                    _verify_text_destination(path, accepted)
                os.replace(tmp_file, path)
                last_err = None
                break
            except ExternalFileModifiedError:
                raise
            except (PermissionError, OSError) as e:
                last_err = e
                time.sleep(0.05 * (2 ** attempt))

        if last_err is not None:
            raise last_err

        if verify_postimage:
            expected_post_sha = hashlib.sha256(data).hexdigest()
            try:
                _, _, actual_post_sha = _stable_file_sha256(path)
            except FileNotFoundError as exc:
                raise ExternalFileModifiedError(
                    f"Target file '{path.name}' disappeared immediately after atomic write.",
                    path,
                    expected_post_sha,
                    None,
                ) from exc
            if actual_post_sha != expected_post_sha:
                raise ExternalFileModifiedError(
                    f"Post-write verification failed for '{path.name}': external edit raced after replace.",
                    path,
                    expected_post_sha,
                    actual_post_sha,
                )
    finally:
        if tmp_file.exists():
            try:
                tmp_file.unlink()
            except Exception:
                pass


def write_atomic_encoded(
    path: Union[str, Path],
    content: str,
    encoding: str = "utf-8",
    has_bom: bool = False,
    newline: Optional[str] = None,
    *,
    expected_source_sha256: Optional[str] = None,
    verify_postimage: bool = False,
) -> None:
    """Atomic write (.tmp -> os.replace with bounded retry) preserving encoding, BOM, and line endings (S8b-3)."""
    data = encode_with_metadata(content, encoding=encoding, has_bom=has_bom, newline=newline)
    write_atomic_bytes(
        path,
        data,
        expected_source_sha256=expected_source_sha256,
        verify_postimage=verify_postimage,
    )
