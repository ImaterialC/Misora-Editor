#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.xuat_index — Unified background-safe in-memory XUAT dictionary indexer.

Scans strictly BepInEx\\Translation\\en\\Text (or explicit Text roots), excluding
.missing.txt, .report.txt, _SUMMARY.txt, and _warnings.txt.
Provides:
  - Symmetric backslash-parity-aware unescape_xuat_value()
  - NGUI-tag and {playername}/{0}-aware O(1) key normalization
  - Deterministic provenance (file_path, line_number) with zero XUAT file pruning
  - Separate dialogue vs speaker match analysis (GEM-R02)
  - Tk-free background indexing via queue.Queue (Rule 15)
"""
from __future__ import annotations

import hashlib
import os
import queue
import re
import stat
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from enum import Enum
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple, Union

from .ngui_tags import strip_tags
from .story_ast import ALL_WS_RE, DASH_MAP, PLAYER_PLACEHOLDER_RE
from .text_encoding import detect_encoding_and_decode, split_lines_preserve_eol
from .xunity_sync import split_xuat_line

_EXCLUDED_FILE_TAILS: Tuple[str, ...] = (
    ".missing.txt",
    ".report.txt",
    "_summary.txt",
    "_warnings.txt",
    ".font.txt",
    ".resizer.txt",
    "postprocessors.txt",
    "preprocessors.txt",
    "substitutions.txt",
)

_PARITY_NL_RE = re.compile(r"(\\+)n")
_PARITY_EQ_RE = re.compile(r"(\\+)=")
_NUMBERED_PH_RE = re.compile(r"\{(\d+)\}")
_PLAYER_SENTINEL = "\ue000PLAYER\ue000"


def _to_long_path(path: Path) -> Path:
    """Apply Windows long-path prefix when needed (Rule 23)."""
    if os.name != "nt":
        return path
    s = str(path)
    if s.startswith("\\\\?\\"):
        return path
    abs_s = os.path.abspath(s)
    if len(abs_s) >= 240:
        if abs_s.startswith("\\\\"):
            return Path("\\\\?\\UNC\\" + abs_s[2:])
        return Path("\\\\?\\" + abs_s)
    return path


def _strip_long_path_prefix(path: Path) -> Path:
    """Strip Windows \\\\?\\ prefix so stored Path keys match normal paths cleanly."""
    if os.name != "nt":
        return path
    s = str(path)
    if s[:8].upper() == "\\\\?\\UNC\\":
        return Path("\\\\" + s[8:])
    if s.startswith("\\\\?\\") and re.match(r"[a-zA-Z]:\\", s[4:]):
        return Path(s[4:])
    return path


def _is_excluded_xuat_file(path: Path) -> bool:
    low = path.name.lower()
    if any(low.endswith(tail) for tail in _EXCLUDED_FILE_TAILS):
        return True
    if ".bak_" in low:
        return True
    return False


def unescape_xuat_value(val: str) -> str:
    """Unescape literal \\n -> real newline using backslash parity while preserving \\\\n."""
    if not val or "\\n" not in val:
        return val

    def _repl(m: re.Match) -> str:
        bs = m.group(1)
        if len(bs) % 2 == 1:
            return bs[:-1] + "\n"
        return m.group(0)

    return _PARITY_NL_RE.sub(_repl, val)


def unescape_xuat_key(key: str) -> str:
    """Unescape literal \\n and \\= in an XUAT dictionary key using backslash parity."""
    if not key:
        return key
    s = unescape_xuat_value(key)
    if "\\=" in s:
        s = _PARITY_EQ_RE.sub(
            lambda m: (m.group(1)[:-1] + "=") if len(m.group(1)) % 2 == 1 else m.group(0),
            s,
        )
    return s


def normalize_xuat_key(text: str, strip_ngui: bool = True) -> str:
    """Normalize an XUAT key or story text with NGUI-tag and {playername}/{0} awareness.

    Canonicalizes {playername}/{0} BEFORE calling strip_tags() so NGUI_TAG_RE never
    erases player placeholders.
    """
    if not text:
        return ""
    s = unescape_xuat_key(text)
    s = s.replace("\r\n", "\n").replace("\r", "\n")

    # Protect placeholders before strip_tags() (which includes PLACEHOLDER_RE in NGUI_TAG_RE)
    s = PLAYER_PLACEHOLDER_RE.sub(_PLAYER_SENTINEL, s)
    s = _NUMBERED_PH_RE.sub(lambda m: f"\ue001{m.group(1)}\ue002", s)

    if strip_ngui:
        s = strip_tags(s)

    s = s.replace(_PLAYER_SENTINEL, "{playername}")
    s = re.sub(r"\ue001(\d+)\ue002", lambda m: f"{{{m.group(1)}}}", s)

    s = unicodedata.normalize("NFKC", s).translate(DASH_MAP)
    collapsed = re.sub(r"-{2,}", "-", ALL_WS_RE.sub("", s))
    return collapsed.casefold()


def _is_canonical_en_text_dir(path: Path) -> bool:
    """Return True iff path ends strictly with Translation\\en\\Text (case-insensitive)."""
    parts = tuple(part.lower() for part in path.parts)
    return len(parts) >= 3 and parts[-3:] == ("translation", "en", "text")


def _is_inside_canonical_en_text(path: Path) -> bool:
    """Return True iff path or any ancestor directory is a canonical Translation\\en\\Text dir."""
    cur = path
    while True:
        if _is_canonical_en_text_dir(cur):
            return True
        parent = cur.parent
        if parent == cur:
            return False
        cur = parent


def resolve_xuat_text_roots(roots: Iterable[Union[str, Path]]) -> List[Path]:
    """Resolve candidate project/folder paths strictly to Translation\\en\\Text roots."""
    resolved: List[Path] = []
    seen: Set[str] = set()

    def _add(p: Path) -> None:
        try:
            key = _identity(_canonical(p, ACTIVE))
        except (_UnsafePath, OSError, RuntimeError, ValueError):
            # Keep rejected candidates for scan diagnostics. They must never
            # reserve the identity of a legitimate root.
            resolved.append(p)
            return
        if key not in seen:
            seen.add(key)
            resolved.append(p)

    for item in roots:
        if not item:
            continue
        p = Path(item)
        lp = _to_long_path(p)
        if not lp.exists():
            continue
        if lp.is_file():
            try:
                resolved_parent = p.resolve().parent
            except Exception:
                resolved_parent = p.parent
            if (
                p.suffix.lower() == ".txt"
                and not _is_excluded_xuat_file(p)
                and _is_inside_canonical_en_text(resolved_parent)
            ):
                _add(p)
            continue

        # 5. Direct Translation\en\Text folder
        if _is_canonical_en_text_dir(p):
            _add(p)
            continue

        # 1-4. Canonical entry points (Game Root src\BepInEx & BepInEx, BepInEx, Translation, Translation\en)
        candidates: List[Path] = [
            p / "src" / "BepInEx" / "Translation" / "en" / "Text",
            p / "BepInEx" / "Translation" / "en" / "Text",
            p / "Translation" / "en" / "Text",
        ]
        low_name = p.name.lower()
        if low_name == "translation":
            candidates.append(p / "en" / "Text")
        elif low_name == "en" and p.parent.name.lower() == "translation":
            candidates.append(p / "Text")

        for c in candidates:
            if _is_canonical_en_text_dir(c) and _to_long_path(c).is_dir():
                _add(c)
                break

    return resolved


@dataclass(frozen=True)
class XuatEntry:
    """Single parsed XUAT dictionary entry with file:line provenance."""
    file_path: Path
    rel_path: str
    line_number: int
    raw_key: str
    raw_value: str
    value: str
    category: str = "Active Game"
    source_label: str = ""

    @property
    def provenance(self) -> str:
        return f"{self.file_path.name}:{self.line_number}"


@dataclass(frozen=True)
class XuatLookupResult:
    """Typed lookup result (avoids ambiguous 3-tuple unpacking - GEM-R04)."""
    status: str  # "missing", "matched", "duplicate"
    candidates: List[XuatEntry] = field(default_factory=list)
    match_tier: str = "none"  # "none", "exact", "norm_exact", "norm_stripped"


def compute_file_sha256(path: Union[str, Path]) -> str:
    """Compute SHA-256 hex digest of raw file bytes using Windows long-path support."""
    lp = _to_long_path(Path(path))
    h = hashlib.sha256()
    with open(lp, "rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


class CacheState(str, Enum):
    UNINITIALIZED = "UNINITIALIZED"
    LOADING = "LOADING"
    READY_EMPTY = "READY_EMPTY"
    READY_WITH_DATA = "READY_WITH_DATA"
    FAILED = "FAILED"


class ScanHealth(str, Enum):
    OK = "ok"
    MISSING = "missing optional directory"
    EXCLUDED = "excluded unsafe path"
    PARTIAL = "partial (corrupt file skipped)"
    ERROR = "read or traversal error"
    CANCELLED = "cancelled"


def _record_skip(idx: "XuatIndex", path: Path, reason: str, *, blocking: bool = True) -> None:
    """Append a skipped file to skipped_files and strictly one classified list."""
    entry = (path, str(reason))
    idx.skipped_files.append(entry)
    if blocking:
        idx.blocking_skipped_files.append(entry)
    else:
        idx.decode_skipped_files.append(entry)


class XuatIndex:
    """In-memory O(1) normalized XUAT dictionary index."""

    def __init__(
        self,
        roots: Optional[Sequence[Path]] = None,
    ) -> None:
        self.health = ScanHealth.OK
        self.excluded_paths: List[Path] = []
        self.roots: List[Path] = list(roots or [])
        self.files_indexed: List[Path] = []
        self.files_scanned: int = 0
        self.file_fingerprints: Dict[Path, str] = {}
        self.file_stats: Dict[Path, Tuple[int, ...]] = {}
        self.file_rows: Dict[Path, Tuple[XuatEntry, ...]] = {}
        self.recent_bytes: Dict[Path, bytes] = {}
        self.skipped_files: List[Tuple[Path, str]] = []
        self.blocking_skipped_files: List[Tuple[Path, str]] = []
        self.decode_skipped_files: List[Tuple[Path, str]] = []
        self.entry_count: int = 0
        self.entries: List[XuatEntry] = []
        self._exact_map: Dict[str, List[XuatEntry]] = {}
        self._norm_exact_map: Dict[str, List[XuatEntry]] = {}
        self._norm_stripped_map: Dict[str, List[XuatEntry]] = {}
        self._value_map: Dict[str, List[XuatEntry]] = {}

    @property
    def complete(self):
        return self.health not in (ScanHealth.ERROR, ScanHealth.CANCELLED)

    @property
    def entries_read(self) -> int:
        """Canonical valid translation entry count (synchronized with entry_count)."""
        return self.entry_count

    @property
    def unique_keys(self) -> int:
        """Number of unique stripped-normalized keys in _norm_stripped_map."""
        return len(self._norm_stripped_map)

    @property
    def duplicate_keys(self) -> int:
        """Number of stripped-normalized keys with >1 entry."""
        return sum(1 for v in self._norm_stripped_map.values() if len(v) > 1)

    @property
    def duplicate_entries(self) -> int:
        """Duplicate entry count (entries_read - unique_keys)."""
        return self.entry_count - len(self._norm_stripped_map)

    def add_entry(self, entry: XuatEntry) -> None:
        k_exact = unescape_xuat_key(entry.raw_key)
        k_norm_exact = normalize_xuat_key(entry.raw_key, strip_ngui=False)
        k_norm_stripped = normalize_xuat_key(entry.raw_key, strip_ngui=True)

        self.entries.append(entry)
        self._exact_map.setdefault(k_exact, []).append(entry)
        if k_norm_exact:
            self._norm_exact_map.setdefault(k_norm_exact, []).append(entry)
        if k_norm_stripped:
            self._norm_stripped_map.setdefault(k_norm_stripped, []).append(entry)
            self.entry_count += 1
        self._value_map.setdefault(entry.value, []).append(entry)

    def lookup_all_by_norm_key(self, key_text: str) -> List[XuatEntry]:
        """Return all XUAT entries matching exact normalized key (strip_ngui=True) without deduplication."""
        if not key_text:
            return []
        k_norm_stripped = normalize_xuat_key(key_text, strip_ngui=True)
        if not k_norm_stripped:
            return []
        return list(self._norm_stripped_map.get(k_norm_stripped, ()))

    def lookup_by_value(self, value: str) -> List[XuatEntry]:
        """Return all XUAT entries whose unescaped right-side translation equals value."""
        if value is None:
            return []
        return list(self._value_map.get(value, ()))

    @staticmethod
    def _dedup_candidates(entries: Sequence[XuatEntry]) -> List[XuatEntry]:
        """Deduplicate entries with identical translated values while preserving deterministic order."""
        seen_vals: Set[str] = set()
        out: List[XuatEntry] = []
        for e in entries:
            if e.value not in seen_vals:
                seen_vals.add(e.value)
                out.append(e)
        return out

    def lookup_candidates(self, key_text: str) -> XuatLookupResult:
        """O(1) lookup returning typed XuatLookupResult with deterministic provenance."""
        if not key_text:
            return XuatLookupResult(status="missing", candidates=[], match_tier="none")

        k_exact = unescape_xuat_key(key_text)
        hits = self._exact_map.get(k_exact)
        tier = "exact"

        if not hits:
            k_norm_exact = normalize_xuat_key(key_text, strip_ngui=False)
            if k_norm_exact:
                hits = self._norm_exact_map.get(k_norm_exact)
                tier = "norm_exact"

        if not hits:
            k_norm_stripped = normalize_xuat_key(key_text, strip_ngui=True)
            if k_norm_stripped:
                hits = self._norm_stripped_map.get(k_norm_stripped)
                tier = "norm_stripped"

        if not hits:
            return XuatLookupResult(status="missing", candidates=[], match_tier="none")

        deduped = self._dedup_candidates(hits)
        status = "duplicate" if len(deduped) > 1 else "matched"
        return XuatLookupResult(status=status, candidates=deduped, match_tier=tier)

    def lookup_provenance(self, key_text: str) -> Tuple[XuatEntry, ...]:
        """Union of matching tiers. A physical row reached twice is still one row."""
        if not key_text:
            return ()
        rows = {}
        for mapping, key in (
            (self._exact_map, unescape_xuat_key(key_text)),
            (self._norm_exact_map, normalize_xuat_key(key_text, strip_ngui=False)),
            (self._norm_stripped_map, normalize_xuat_key(key_text, strip_ngui=True)),
        ):
            for row in mapping.get(key, ()):
                rows[(row.file_path, row.line_number)] = row
        return tuple(rows.values())

    def lookup_translation(self, key_text: str) -> Optional[str]:
        """Return first deterministic O(1) matched translation or None."""
        res = self.lookup_candidates(key_text)
        if not res.candidates:
            return None
        return res.candidates[0].value

    # Mapping-compatible helpers for seamless MTLEngine / xuat_cache unification (D11 / QW-E03)
    def __bool__(self) -> bool:
        return bool(self.entries)

    def __len__(self) -> int:
        return self.entry_count

    def __contains__(self, key_text: object) -> bool:
        if not isinstance(key_text, str):
            return False
        return self.lookup_translation(key_text) is not None

    def __getitem__(self, key_text: str) -> str:
        val = self.lookup_translation(key_text)
        if val is None:
            raise KeyError(key_text)
        return val

    def get(self, key_text: str, default: Optional[str] = None) -> Optional[str]:
        val = self.lookup_translation(key_text)
        return val if val is not None else default


ACTIVE = "Active Game"
BACKUP = "BackUp Translation"
ARCHIVE = "XUAT Cleanup Archive"
_ARCHIVE_HEADER = re.compile(
    r"# \[[^\]]+\] op=.+? \| source=(.+?) \| encoding=.+? \| "
    r"bom=(?:true|false) \| newline=.+? \| story=.*? \| reason=.*"
)


def _parse_rows(path: Path, relative: str, text: str, category: str):
    """Read both combined and per-source blocks. Header labels are never paths to open."""
    label = ""
    for number, (line, _) in enumerate(split_lines_preserve_eol(text), 1):
        if line.startswith("# ["):
            header = _ARCHIVE_HEADER.fullmatch(line)
            if category != ARCHIVE and header:
                raise _UnsafePath("Cleanup archive disguised as dictionary")
            label = header[1] if header and category == ARCHIVE else ""
            continue
        if category == ARCHIVE and not label:
            continue
        pair = split_xuat_line(line)
        if pair and pair[0].strip():
            key, value = pair
            yield XuatEntry(path, relative, number, key, value, unescape_xuat_value(value), category, label)


class _UnsafePath(ValueError):
    """A policy exclusion during discovery. A later substitution is a scan error."""


def _identity(path):
    # Only ordinary drive/UNC paths may carry the extended Windows spelling.
    return os.path.normcase(os.path.abspath(_strip_long_path_prefix(Path(path))))


def _canonical(path, category):
    # Reject all reparse ancestors, 8.3 redirects, device namespaces and
    # multi-link files. Case and ordinary extended drive/UNC spellings coalesce.
    path = _strip_long_path_prefix(path).absolute()
    if ".." in path.parts or (os.name == "nt" and (
            not path.drive or path.drive.startswith(("\\\\.\\", "\\\\?\\"))
            or any(":" in part or part.endswith((" ", ".")) for part in path.parts[1:]))):
        raise _UnsafePath("Ambiguous path")
    for part in (*reversed(path.parents), path):
        info = _to_long_path(part).lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise _UnsafePath("Links and junctions are excluded")
    real = _strip_long_path_prefix(_to_long_path(path).resolve(strict=True))
    in_game = _is_inside_canonical_en_text(real)
    if (_identity(real) != _identity(path) or in_game != (category == ACTIVE)
            or (in_game and any(p.casefold() == BACKUP.casefold() for p in real.parts))):
        raise _UnsafePath("Outside the allowed category")
    if not stat.S_ISDIR(info.st_mode) and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
        raise _UnsafePath("Special file or hard link")
    return real


def _verify_open(stream, path, category, roots):
    """Check the opened object itself before consuming bytes, including parent swaps."""
    current = _canonical(path, category)
    if not any(current == root or current.is_relative_to(root) for root in roots):
        raise ValueError("Source outside indexed roots")
    info = os.fstat(stream.fileno())
    if not stat.S_ISREG(info.st_mode) or not os.path.samestat(info, _to_long_path(current).stat()):
        raise ValueError("Source replaced during open")
    change = info.st_ctime_ns
    if os.name == "nt":
        import ctypes
        import msvcrt
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(stream.fileno()))
        buf = ctypes.create_unicode_buffer(32768)
        size = ctypes.windll.kernel32.GetFinalPathNameByHandleW(handle, buf, len(buf), 0)
        if not 0 < size < len(buf) or _identity(buf.value) != _identity(current):
            raise ValueError("Opened handle points outside the indexed path")
        # Windows st_ctime is creation time. FILE_BASIC_INFO.ChangeTime
        # also catches in-place edits that restore the previous write time.
        basic = (ctypes.c_int64 * 5)()
        if not ctypes.windll.kernel32.GetFileInformationByHandleEx(handle, 0, basic, ctypes.sizeof(basic)):
            raise ctypes.WinError()
        change = (basic[3] - 116444736000000000) * 100  # FILETIME to Unix ns
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size, change


def _read_source(path, category, roots, previous_stamp=None):
    _canonical(path, category)
    with _to_long_path(path).open("rb") as stream:
        stamp = _verify_open(stream, path, category, roots)
        if stamp == previous_stamp:
            return stamp, None
        raw = stream.read()
        if _verify_open(stream, path, category, roots) != stamp:
            raise ValueError("File changed while reading")
        return stamp, raw


def read_indexed_source(index, row):
    path = row.file_path
    _, raw = _read_source(path, row.category, index.roots)
    if hashlib.sha256(raw).hexdigest() != index.file_fingerprints.get(path):
        raise ValueError("Source changed")
    return detect_encoding_and_decode(raw).text


def _files(idx, category, cancel_event):
    suffix = ".xuat.old" if category == ARCHIVE else ".txt"
    seen = set()

    def walk(path, root):
        try:
            real = _canonical(path, category)
            key = _identity(real)
            if key in seen:
                return
            seen.add(key)
            if stat.S_ISDIR(_to_long_path(real).stat().st_mode):
                with os.scandir(_to_long_path(real)) as it:
                    entries = sorted(it, key=lambda e: e.name.casefold())
                # Process files before subdirectories to preserve active index precedence.
                directories = []
                for entry in entries:
                    if cancel_event and cancel_event.is_set():
                        return
                    child = real / entry.name
                    if entry.is_symlink() or entry.is_dir(follow_symlinks=False):
                        directories.append(child)
                    elif entry.name.lower().endswith(suffix) and not _is_excluded_xuat_file(child):
                        yield from walk(child, root)
                for child in directories:
                    if cancel_event and cancel_event.is_set():
                        return
                    yield from walk(child, root)
            elif real.name.lower().endswith(suffix) and not _is_excluded_xuat_file(real):
                yield real, str(real.relative_to(root)) if real != root else real.name
            else:
                raise ValueError("Expected a source directory")
        except _UnsafePath:
            idx.excluded_paths.append(path)
            if idx.health == ScanHealth.OK:
                idx.health = ScanHealth.EXCLUDED
        except (OSError, RuntimeError, ValueError) as exc:
            idx.health = ScanHealth.ERROR
            _record_skip(idx, path, str(exc), blocking=True)

    for root in idx.roots:
        if cancel_event and cancel_event.is_set():
            return
        if category != ACTIVE:
            # Only an absent optional root is benign. Losing it after discovery
            # or failing to enumerate an existing directory is incomplete.
            try:
                _to_long_path(root).lstat()
            except FileNotFoundError:
                if idx.health == ScanHealth.OK:
                    idx.health = ScanHealth.MISSING
                continue
            except OSError as exc:
                idx.health = ScanHealth.ERROR
                _record_skip(idx, root, str(exc), blocking=True)
                continue
        yield from walk(root, root)


def _format_decode_error(raw: bytes, exc: UnicodeDecodeError) -> str:
    """Compute BOM-aware 1-based logical line number (CR/LF/CRLF) and absolute byte offset."""
    if raw.startswith(b"\xef\xbb\xbf"):
        bom_len, unit, cr, lf = 3, 1, b"\r", b"\n"
    elif raw.startswith(b"\xff\xfe"):
        bom_len, unit, cr, lf = 2, 2, b"\r\x00", b"\n\x00"
    elif raw.startswith(b"\xfe\xff"):
        bom_len, unit, cr, lf = 2, 2, b"\x00\r", b"\x00\n"
    else:
        bom_len, unit, cr, lf = 0, 1, b"\r", b"\n"
    rel_start = max(0, int(getattr(exc, "start", 0) or 0))
    abs_offset = min(len(raw), bom_len + rel_start)
    span = raw[bom_len:abs_offset]
    line_no = 1
    if unit == 2:
        limit = len(span) - (len(span) % 2)
        i = 0
        while i < limit:
            cu = span[i:i + 2]
            if cu == cr:
                line_no += 1
                if i + 2 < limit and span[i + 2:i + 4] == lf:
                    i += 4
                    continue
            elif cu == lf:
                line_no += 1
            i += 2
    else:
        n = len(span)
        i = 0
        while i < n:
            b = span[i:i + 1]
            if b == cr:
                line_no += 1
                if i + 1 < n and span[i + 1:i + 2] == lf:
                    i += 2
                    continue
            elif b == lf:
                line_no += 1
            i += 1
    encoding = getattr(exc, "encoding", "") or "text"
    reason = getattr(exc, "reason", "") or str(exc)
    return f"line {line_no}, byte {abs_offset}: {encoding} decode error ({reason})"


PARALLEL_XUAT_THRESHOLD = 4
MAX_XUAT_WORKERS = 24


def _xuat_worker_count(file_count: int) -> int:
    """Return bounded worker count for parallel XUAT file scanning."""
    return min(MAX_XUAT_WORKERS, max(2, os.cpu_count() or 2), max(1, file_count))


@dataclass(frozen=True)
class _FileScanOutcome:
    """Immutable per-file scan outcome keyed by original discovery order."""
    order_idx: int
    path: Path
    status: str  # "ok", "decode_skip", "unsafe", "error", "cancelled"
    rows: Optional[Tuple[XuatEntry, ...]] = None
    stamp: Optional[Tuple[int, ...]] = None
    digest: Optional[str] = None
    recent_raw: Optional[bytes] = None
    error_reason: str = ""


def _scan_single_file(
    order_idx: int,
    path: Path,
    rel: str,
    category: str,
    roots: Tuple[Path, ...],
    prev_digest: Optional[str],
    prev_rows: Optional[Tuple[XuatEntry, ...]],
    prev_recent: Optional[bytes],
    prev_stamp: Optional[Tuple[int, ...]],
    cancel_event: Optional[threading.Event],
) -> _FileScanOutcome:
    """Read, hash, decode, and parse a single discovered XUAT file without mutating shared index state."""
    if cancel_event and cancel_event.is_set():
        return _FileScanOutcome(order_idx=order_idx, path=path, status="cancelled")
    try:
        digest = prev_digest
        rows = prev_rows
        # Two writes can share one filesystem clock tick. Compare bytes
        # for recent files through the next scan, without rehashing identical data.
        cached_stamp = prev_stamp if prev_recent is None else None
        stamp, raw = _read_source(path, category, roots, cached_stamp)
        if cancel_event and cancel_event.is_set():
            return _FileScanOutcome(order_idx=order_idx, path=path, status="cancelled")
        recent_raw = (
            raw if (raw is not None and stamp[-1] >= time.time_ns() - 2_000_000_000) else None
        )
        if raw is not None and (raw != prev_recent or stamp != prev_stamp):
            digest = hashlib.sha256(raw).hexdigest()
            if rows is None or digest != prev_digest:
                if cancel_event and cancel_event.is_set():
                    return _FileScanOutcome(order_idx=order_idx, path=path, status="cancelled")
                try:
                    decoded = detect_encoding_and_decode(raw)
                except UnicodeDecodeError as dec_exc:
                    return _FileScanOutcome(
                        order_idx=order_idx,
                        path=path,
                        status="decode_skip",
                        error_reason=_format_decode_error(raw, dec_exc),
                    )
                if cancel_event and cancel_event.is_set():
                    return _FileScanOutcome(order_idx=order_idx, path=path, status="cancelled")
                try:
                    rows = tuple(_parse_rows(path, rel, decoded.text, category))
                except _UnsafePath:
                    return _FileScanOutcome(order_idx=order_idx, path=path, status="unsafe")
        return _FileScanOutcome(
            order_idx=order_idx,
            path=path,
            status="ok",
            rows=rows,
            stamp=stamp,
            digest=digest,
            recent_raw=recent_raw,
        )
    except Exception as exc:
        return _FileScanOutcome(
            order_idx=order_idx,
            path=path,
            status="error",
            error_reason=str(exc),
        )


def _merge_scan_outcome(idx: XuatIndex, outcome: _FileScanOutcome) -> bool:
    """Merge one per-file outcome into idx in deterministic discovery order. Returns False if cancelled."""
    if outcome.status == "cancelled":
        return False
    if outcome.status == "ok":
        if outcome.recent_raw is not None:
            idx.recent_bytes[outcome.path] = outcome.recent_raw
        idx.file_rows[outcome.path] = outcome.rows
        idx.files_indexed.append(outcome.path)
        idx.file_stats[outcome.path] = outcome.stamp
        idx.file_fingerprints[outcome.path] = outcome.digest
    elif outcome.status == "decode_skip":
        _record_skip(idx, outcome.path, outcome.error_reason, blocking=False)
        if idx.health in (ScanHealth.OK, ScanHealth.EXCLUDED, ScanHealth.MISSING):
            idx.health = ScanHealth.PARTIAL
    elif outcome.status == "unsafe":
        idx.excluded_paths.append(outcome.path)
        if idx.health == ScanHealth.OK:
            idx.health = ScanHealth.EXCLUDED
    else:
        idx.health = ScanHealth.ERROR
        _record_skip(idx, outcome.path, outcome.error_reason, blocking=True)
    return True


def _scan(roots, category, previous, cancel_event, progress_cb=None):
    """Open even reused files to catch sharing violations. Only hash changed stamps."""
    idx = XuatIndex(list(dict.fromkeys(_strip_long_path_prefix(p).absolute() for p in roots)))
    if previous is None or previous.roots != idx.roots:
        previous = XuatIndex()

    discovered = list(_files(idx, category, cancel_event))
    if cancel_event and cancel_event.is_set():
        idx.health = ScanHealth.CANCELLED
        return idx

    roots_tuple = tuple(idx.roots)
    if len(discovered) < PARALLEL_XUAT_THRESHOLD:
        for order_idx, (path, rel) in enumerate(discovered):
            if cancel_event and cancel_event.is_set():
                idx.health = ScanHealth.CANCELLED
                return idx
            idx.files_scanned += 1
            if progress_cb:
                try:
                    progress_cb(idx.files_scanned, path.name)
                except Exception:
                    pass
            outcome = _scan_single_file(
                order_idx,
                path,
                rel,
                category,
                roots_tuple,
                previous.file_fingerprints.get(path),
                previous.file_rows.get(path),
                previous.recent_bytes.get(path),
                previous.file_stats.get(path),
                cancel_event,
            )
            if not _merge_scan_outcome(idx, outcome):
                idx.health = ScanHealth.CANCELLED
                return idx
    else:
        outcomes: List[Optional[_FileScanOutcome]] = [None] * len(discovered)
        cancelled = False
        pool = ThreadPoolExecutor(
            max_workers=_xuat_worker_count(len(discovered)),
            thread_name_prefix="misora-xuat",
        )
        try:
            future_to_meta: Dict[Any, Tuple[int, Path]] = {}
            for order_idx, (path, rel) in enumerate(discovered):
                if cancel_event and cancel_event.is_set():
                    cancelled = True
                    break
                fut = pool.submit(
                    _scan_single_file,
                    order_idx,
                    path,
                    rel,
                    category,
                    roots_tuple,
                    previous.file_fingerprints.get(path),
                    previous.file_rows.get(path),
                    previous.recent_bytes.get(path),
                    previous.file_stats.get(path),
                    cancel_event,
                )
                future_to_meta[fut] = (order_idx, path)
            if not cancelled:
                for fut in as_completed(future_to_meta):
                    order_idx, path = future_to_meta[fut]
                    if cancel_event and cancel_event.is_set():
                        cancelled = True
                        break
                    outcome = fut.result()
                    outcomes[order_idx] = outcome
                    if outcome.status == "cancelled":
                        cancelled = True
                        break
                    idx.files_scanned += 1
                    if progress_cb:
                        try:
                            progress_cb(idx.files_scanned, path.name)
                        except Exception:
                            pass
                    if cancel_event and cancel_event.is_set():
                        cancelled = True
                        break
        except Exception:
            cancelled = True
            raise
        finally:
            if cancelled:
                pool.shutdown(wait=False, cancel_futures=True)
            else:
                pool.shutdown(wait=True)

        if cancelled or (cancel_event and cancel_event.is_set()):
            idx.health = ScanHealth.CANCELLED
            return idx

        for outcome in outcomes:
            if outcome is None or not _merge_scan_outcome(idx, outcome):
                idx.health = ScanHealth.CANCELLED
                return idx

    if cancel_event and cancel_event.is_set():
        idx.health = ScanHealth.CANCELLED
        return idx
    if (previous.roots == idx.roots and previous.files_indexed == idx.files_indexed
            and previous.health == idx.health and previous.excluded_paths == idx.excluded_paths
            and previous.file_fingerprints == idx.file_fingerprints
            and previous.file_stats == idx.file_stats and previous.skipped_files == idx.skipped_files
            and previous.blocking_skipped_files == idx.blocking_skipped_files
            and previous.decode_skipped_files == idx.decode_skipped_files):
        return previous
    for rows in idx.file_rows.values():
        for row in rows:
            if cancel_event and cancel_event.is_set():
                idx.health = ScanHealth.CANCELLED
                return idx
            idx.add_entry(row)
    return idx


def build_xuat_index(
    roots: Iterable[Union[str, Path]],
    cancel_event: Optional[threading.Event] = None,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    previous: Optional[XuatIndex] = None,
) -> XuatIndex:
    """Active game only. Import, cleanup and sync never see the auxiliary sources."""
    # Resolve inputs independently. A rejected alias encountered first must
    # never suppress a later legitimate root with the same resolved name.
    resolved, errors = [], []
    for root in roots:
        try:
            resolved.extend(resolve_xuat_text_roots([root]))
        except (OSError, RuntimeError, ValueError) as exc:
            errors.append((Path(root), str(exc)))
    idx = _scan(resolved, ACTIVE, None if errors else previous, cancel_event, progress_cb)
    if errors and idx.health != ScanHealth.CANCELLED:
        idx.health = ScanHealth.ERROR
        for err_path, err_msg in errors:
            _record_skip(idx, err_path, err_msg, blocking=True)
    return idx


@dataclass(frozen=True)
class CacheSources:
    active: bool = True
    backup: Optional[Path] = None
    archive: Optional[Path] = None


@dataclass(frozen=True)
class CacheSnapshot:
    sources: CacheSources
    game: XuatIndex
    backup: XuatIndex
    archive: XuatIndex

    @property
    def enabled(self):
        return {name: index for name, index, enabled in (
            (ACTIVE, self.game, self.sources.active), (BACKUP, self.backup, self.sources.backup),
            (ARCHIVE, self.archive, self.sources.archive)) if enabled}

    @property
    def complete(self):
        return all(index.complete for index in self.enabled.values())

    @property
    def problem(self):
        return ", ".join(f"{name} ({idx.health.value})" for name, idx in self.enabled.items()
                         if not idx.complete)

    @property
    def state(self):
        if not self.complete:
            return CacheState.FAILED
        return CacheState.READY_WITH_DATA if self else CacheState.READY_EMPTY

    def summary(self):
        if not self.enabled:
            return "XUAT · All sources disabled"
        parts = []
        for name, idx in self.enabled.items():
            if idx.health == ScanHealth.PARTIAL:
                n_warn = len(idx.decode_skipped_files)
                suffix = f" ({n_warn} corrupt skipped)" if n_warn else f" ({idx.health.value})"
            elif idx.health != ScanHealth.OK:
                suffix = f" ({idx.health.value})"
            else:
                suffix = ""
            parts.append(
                f"{name}: {idx.entries_read} {'entry' if idx.entries_read == 1 else 'entries'}, "
                f"{len(idx.files_indexed)} {'file' if len(idx.files_indexed) == 1 else 'files'}"
                + suffix
            )
        return "XUAT · " + " | ".join(parts)

    def total_failure_count(self) -> int:
        """Return total blocking failure items across enabled sources (blocking skips plus category fallbacks)."""
        total = 0
        for idx in self.enabled.values():
            if idx.blocking_skipped_files:
                total += len(idx.blocking_skipped_files)
            elif not idx.complete:
                total += 1
        return total

    def failure_details(self, max_items: int = 20) -> List[Tuple[str, Optional[Path], str]]:
        """Return (category, path_or_none, reason) records for blocking scan failures (max_items<=0 for all)."""
        details: List[Tuple[str, Optional[Path], str]] = []
        for cat_name, idx in self.enabled.items():
            if idx.blocking_skipped_files:
                for path, reason in idx.blocking_skipped_files:
                    details.append((cat_name, path, str(reason)))
                    if max_items > 0 and len(details) >= max_items:
                        return details
            elif not idx.complete:
                details.append((cat_name, None, idx.health.value))
                if max_items > 0 and len(details) >= max_items:
                    return details
        return details

    def decode_warning_count(self) -> int:
        """Return total non-blocking decode-skipped file warnings across enabled sources."""
        return sum(len(idx.decode_skipped_files) for idx in self.enabled.values())

    def decode_warning_details(self, max_items: int = 20) -> List[Tuple[str, Optional[Path], str]]:
        """Return (category, path_or_none, reason) records for decode-skipped files (max_items<=0 for all)."""
        details: List[Tuple[str, Optional[Path], str]] = []
        for cat_name, idx in self.enabled.items():
            for path, reason in idx.decode_skipped_files:
                details.append((cat_name, path, str(reason)))
                if max_items > 0 and len(details) >= max_items:
                    return details
        return details

    def _display_failure_path(self, cat_name: str, path: Optional[Path]) -> str:
        if path is None:
            return ""
        idx = self.enabled.get(cat_name)
        if idx is not None:
            for root in idx.roots:
                try:
                    rel = path.relative_to(root)
                    if str(rel) and str(rel) != ".":
                        return str(rel)
                except ValueError:
                    continue
        return str(path)

    def _format_first_item_summary(
        self,
        details: List[Tuple[str, Optional[Path], str]],
        total: int,
        noun: str,
        max_reason_len: int,
    ) -> str:
        if not details:
            return ""
        cat_name, path, reason = details[0]
        clean_reason = " ".join(str(reason).split())
        if max_reason_len > 1 and len(clean_reason) > max_reason_len:
            clean_reason = clean_reason[:max_reason_len - 1] + "…"
        disp_path = self._display_failure_path(cat_name, path)
        head = f"{cat_name}: {disp_path} — {clean_reason}" if disp_path else f"{cat_name}: {clean_reason}"
        if total > 1:
            head += f" (+{total - 1} more {noun}(s); see Log)"
        return head

    def first_failure_summary(self, max_reason_len: int = 120) -> str:
        """Return a concise single-line summary of the first blocking scan failure for status/toast UI."""
        return self._format_first_item_summary(
            self.failure_details(max_items=1),
            self.total_failure_count(),
            "failure",
            max_reason_len,
        )

    def first_warning_summary(self, max_reason_len: int = 120) -> str:
        """Return a concise single-line summary of the first decode-skipped file warning."""
        return self._format_first_item_summary(
            self.decode_warning_details(max_items=1),
            self.decode_warning_count(),
            "warning",
            max_reason_len,
        )

    def diagnostic_lines(self, max_items: int = 20) -> List[str]:
        """Return bounded human-readable lines with exact blocking failing paths and reasons."""
        details = self.failure_details(max_items=max_items)
        lines = [
            f"[{cat_name}] {path} — {reason}" if path is not None else f"[{cat_name}] {reason}"
            for cat_name, path, reason in details
        ]
        total = self.total_failure_count()
        if max_items > 0 and total > len(details):
            lines.append(f"... and {total - len(details)} more failure(s); see Log")
        return lines

    def warning_diagnostic_lines(self, max_items: int = 20) -> List[str]:
        """Return bounded human-readable lines for non-blocking decode-skipped files."""
        details = self.decode_warning_details(max_items=max_items)
        lines = [
            f"[{cat_name}] {path} — {reason}" if path is not None else f"[{cat_name}] {reason}"
            for cat_name, path, reason in details
        ]
        total = self.decode_warning_count()
        if max_items > 0 and total > len(details):
            lines.append(f"... and {total - len(details)} more warning(s); see Log")
        return lines

    def __bool__(self):
        return any(self.enabled.values())

    def lookup_provenance(self, key: str) -> Tuple[XuatEntry, ...]:
        return tuple(row for index in self.enabled.values() for row in index.lookup_provenance(key))

    @classmethod
    def build(cls, sources, game, previous=None, cancel_event=None):
        backup = sources.backup
        if backup and backup.name.casefold() != BACKUP.casefold():
            raise ValueError("Expected the managed BackUp Translation directory")
        return cls(
            sources, game,
            _scan([backup] if backup else [], BACKUP,
                  previous.backup if previous is not None else None, cancel_event),
            _scan([sources.archive] if sources.archive else [], ARCHIVE,
                  previous.archive if previous is not None else None, cancel_event),
        )


@dataclass(frozen=True)
class CacheMatch:
    uid: int
    current: str
    key: str
    registered: bool
    rows: Tuple[XuatEntry, ...]
    problem: str = ""

    @property
    def conflict(self):
        return len({row.value for row in self.rows}) > 1

    @property
    def preferred(self):
        return self.rows[0] if self.rows and not self.problem and not self.conflict else None

    @property
    def group(self):
        return (self.key, self.rows) if self.registered else None


def match_box(cache, uid, current, originals, sync_manager=None):
    key = originals.get(uid) or (sync_manager.get_jp_key(uid) if sync_manager else "")
    rows = cache.lookup_provenance(key or current) if cache is not None else ()
    return CacheMatch(uid, current, key or current, bool(key), rows,
                      cache.problem if cache is not None else "Cache unavailable")


class ConflictChoices:
    """Short-lived review state. Explicit individual choices take priority over group choices."""
    def __init__(self):
        self.individual = {}
        self.groups = {}

    def choose(self, match, row, group=False):
        if match.problem or row not in match.rows or (group and not match.registered):
            raise ValueError("Invalid XUAT choice")
        if group:
            self.groups[match.group] = row
        else:
            self.individual[match.uid] = row

    def selected(self, match):
        if match.problem:
            return None
        return self.individual.get(match.uid) or self.groups.get(match.group) or match.preferred


def build_xuat_index_async(
    roots: Iterable[Union[str, Path]],
    out_queue: queue.Queue,
    metadata: Optional[Any] = None,
    cancel_event: Optional[threading.Event] = None,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> threading.Thread:
    """Build XuatIndex in a background daemon thread (100% Tk-free - Rule 15)."""
    root_list = [Path(r) for r in roots if r]

    def worker() -> None:
        try:
            idx = build_xuat_index(root_list, cancel_event=cancel_event, progress_cb=progress_cb)
            out_queue.put(("xuat_index_ready", metadata, idx))
        except Exception as exc:
            out_queue.put(("xuat_index_error", metadata, str(exc)))

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return t


def analyze_story_matches(
    doc: Any,
    orig_jp_map: Dict[int, str],
    xuat_index: XuatIndex,
) -> Dict[str, int]:
    """Compute separate dialogue and speaker XUAT match counts (GEM-R02)."""
    dialogue_total = 0
    dialogue_matched = 0
    dialogue_duplicates = 0
    dialogue_missing = 0
    speaker_total = 0
    speaker_matched = 0
    speaker_missing = 0

    if not doc or not getattr(doc, "boxes", None):
        return {
            "dialogue_total": 0,
            "dialogue_matched": 0,
            "dialogue_duplicates": 0,
            "dialogue_missing": 0,
            "speaker_total": 0,
            "speaker_matched": 0,
            "speaker_missing": 0,
        }

    for box in doc.boxes:
        dialogue_total += 1
        b_uid = box.segs[0].record.uid if getattr(box, "segs", None) and box.segs[0].record else getattr(box, "uid", None)
        jp_key = orig_jp_map.get(b_uid) if b_uid is not None else None
        if not jp_key:
            jp_key = box.clean_text
        res = xuat_index.lookup_candidates(jp_key)
        if res.status == "duplicate":
            dialogue_duplicates += 1
            dialogue_matched += 1
        elif res.status == "matched":
            dialogue_matched += 1
        else:
            dialogue_missing += 1

        if box.speaker:
            speaker_total += 1
            sp_res = xuat_index.lookup_candidates(box.speaker)
            if sp_res.candidates:
                speaker_matched += 1
            else:
                speaker_missing += 1

    return {
        "dialogue_total": dialogue_total,
        "dialogue_matched": dialogue_matched,
        "dialogue_duplicates": dialogue_duplicates,
        "dialogue_missing": dialogue_missing,
        "speaker_total": speaker_total,
        "speaker_matched": speaker_matched,
        "speaker_missing": speaker_missing,
    }
