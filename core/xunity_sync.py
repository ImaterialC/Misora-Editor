#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.xunity_sync - Bi-directional synchronization between Unity3D story corrections
and plain-text XUnity Auto Translator (XUAT) dictionary files.
Strictly preserves BOM, line endings, key whitespace, and escapes newlines in values.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import stat
import tempfile
from contextlib import ExitStack
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Set, Tuple, Union

from .story_files import StoryError, assert_no_reparse_in_path, is_reparse_or_symlink
from .text_encoding import detect_encoding_and_decode, encode_with_metadata, split_lines_preserve_eol, write_atomic_encoded

_logger = logging.getLogger(__name__)
_ESCAPE_NL_PARITY_RE = re.compile(r"(\\*)(\r\n|\r|\n|n)")
_STDLIB_PATH_READ_BYTES = Path.read_bytes


@dataclass
class SyncMatch:
    file_path: Path
    line_number: int
    raw_key: str
    old_translation: str
    new_translation: str
    success: bool = False
    is_conflict: bool = False


@dataclass
class BatchSyncTarget:
    """A single modified box's batched XUAT sync request."""
    target_token: str
    box_uid: Optional[int]
    jp_key: str
    norm_key: str
    new_english: str
    box_index: int
    norm_key_stripped: Optional[str] = None


@dataclass
class BatchConflictItem:
    """Summary of one C1 (differing old_value) conflict passed in a single batched callback."""
    norm_key: str
    jp_key: str
    new_english: str
    old_values: List[str]
    matched_files: List[str]


@dataclass
class BatchMatchRecord:
    """A matched dictionary line inside an eligible XUAT file."""
    file_path: Path
    line_index: int
    raw_key: str
    old_value: str
    norm_key: str


@dataclass
class FileSnapshot:
    """Captured file decode state & metadata at scan time — retained ONLY for matched files."""
    decoded_text: str
    encoding: str
    has_bom: bool
    newline: Optional[str]
    mtime_ns: int
    size: int
    ino: int
    dev: int
    sha256: str = ""
    raw: bytes = b""


@dataclass
class BatchSyncResult:
    """Granular per-target outcome reporting across 5 distinct categories."""
    succeeded_tokens: Set[str] = field(default_factory=set)
    unmatched_tokens: Set[str] = field(default_factory=set)
    conflict_skipped_tokens: Set[str] = field(default_factory=set)
    freshness_failed_tokens: Set[str] = field(default_factory=set)
    io_failed_tokens: Set[str] = field(default_factory=set)
    synced_files: Set[str] = field(default_factory=set)
    synced_file_paths: Set[Path] = field(default_factory=set)
    c3_conflict_keys: List[str] = field(default_factory=list)
    c1_declined_keys: List[str] = field(default_factory=list)
    freshness_aborted_files: List[str] = field(default_factory=list)
    io_failed_files: List[str] = field(default_factory=list)
    scan_error_files: List[Tuple[str, str]] = field(default_factory=list)
    total_lines_scanned: int = 0
    files_scanned: int = 0
    elapsed_seconds: float = 0.0
    rolled_back_paths: Set[Path] = field(default_factory=set)
    reconciliation_required: Dict[Path, str] = field(default_factory=dict)


def _default_backup_path(
    source_path: Union[str, Path],
    backup_dir: Union[str, Path],
    tag: str = "bak",
) -> Path:
    """Pure-Python collision-resistant fallback matching misora.make_collision_resistant_backup_path."""
    src_p = Path(source_path)
    bd = Path(backup_dir)
    bd.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    candidate = bd / f"{src_p.stem}.{tag}_{ts}{src_p.suffix}"
    counter = 1
    while candidate.exists():
        candidate = bd / f"{src_p.stem}.{tag}_{ts}_{counter}{src_p.suffix}"
        counter += 1
    return candidate


def _iter_safe_txt_files(
    root: Path,
    on_error: Optional[Callable[[Path, str], None]] = None,
) -> Iterator[Path]:
    """Yield regular, non-reparse .txt files under root without following symlinks/junctions."""
    root_abs = Path(os.path.abspath(str(root)))
    try:
        assert_no_reparse_in_path(root_abs, must_exist=True)
    except (StoryError, OSError) as exc:
        if on_error is not None:
            on_error(root_abs, str(exc))
        return
    if root_abs.is_file():
        if root_abs.suffix.lower() == ".txt":
            yield root_abs
        return
    for dirpath, dirnames, filenames in os.walk(root_abs, followlinks=False):
        dp = Path(dirpath)
        safe_dirs: List[str] = []
        for dname in sorted(dirnames):
            cand = dp / dname
            try:
                st = os.lstat(cand)
                if is_reparse_or_symlink(st):
                    if on_error is not None:
                        on_error(cand, f"Symlink or reparse directory skipped: '{cand}'")
                    continue
                safe_dirs.append(dname)
            except OSError as exc:
                if on_error is not None:
                    on_error(cand, str(exc))
        dirnames[:] = safe_dirs
        for fname in sorted(filenames):
            if not fname.lower().endswith(".txt"):
                continue
            tf = dp / fname
            try:
                assert_no_reparse_in_path(tf, must_exist=True)
            except (StoryError, OSError) as exc:
                if on_error is not None:
                    on_error(tf, str(exc))
                continue
            yield tf


def _normcase_path(path: Path) -> str:
    try:
        return os.path.normcase(os.path.normpath(str(path.resolve())))
    except Exception:
        return os.path.normcase(os.path.normpath(str(path)))


def _select_write_newline(pairs: List[Tuple[str, str]], default_nl: Optional[str]) -> Optional[str]:
    """Return None to preserve mixed EOLs, or a single EOL when uniform (including Windows write_text \\r\\r\\n)."""
    unique_eols = {eol for _, eol in pairs if eol}
    if len(unique_eols) <= 1:
        return next(iter(unique_eols)) if unique_eols else default_nl
    if unique_eols == {"\r", "\r\n"} and all(
        eol != "\r" or (i + 1 < len(pairs) and pairs[i + 1] == ("", "\r\n"))
        for i, (_line, eol) in enumerate(pairs)
    ):
        return "\r\n"
    return None


def split_xuat_line(line: str) -> Optional[Tuple[str, str]]:
    """
    Split an XUAT dictionary line into (key, value) on the first unescaped '='.
    Respects comments starting with #, //, ;, r:, sr:.
    Preserves key whitespace exactly as written.
    """
    trimmed = line.lstrip()
    if not trimmed or trimmed.startswith(("#", "//", ";", "r:", "sr:")):
        return None

    # Search for first '=' not preceded by an unescaped backslash
    i = 0
    n = len(line)
    while i < n:
        if line[i] == "=":
            # Check how many backslashes precede '='
            bs_count = 0
            k = i - 1
            while k >= 0 and line[k] == "\\":
                bs_count += 1
                k -= 1
            if bs_count % 2 == 0:
                return line[:i], line[i + 1:]
        i += 1

    return None


def escape_xuat_value(val: str) -> str:
    """
    Escape real newlines in translated values so each translation remains
    strictly on a single physical dictionary line, preserving odd/even backslash
    parity compatible with unescape_xuat_value(). This wire format is lossy:
    literal backslash-n and odd slash runs before LF gain a backslash.
    """
    if not val:
        return val

    def _repl(m: re.Match) -> str:
        bs, tok = m.group(1), m.group(2)
        if tok == "n":
            if len(bs) % 2 == 1:
                return bs + "\\n"
            return m.group(0)
        if len(bs) % 2 == 1:
            return bs + "\\\\n"
        return bs + "\\n"

    return _ESCAPE_NL_PARITY_RE.sub(_repl, val)


def _image(path: Path) -> tuple:
    """Bind exact bytes to the regular file read, including replacement identity."""
    assert_no_reparse_in_path(path, must_exist=True)
    with open(path, "rb") as stream:
        st = os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            raise OSError("Expected an ordinary single-link XUAT file")
        data = stream.read()
        if len(data) != st.st_size or not os.path.samestat(st, path.lstat()):
            raise OSError("XUAT file identity changed")
    return st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size, data


def _discard_stage(tmp: Path, identity: os.stat_result) -> None:
    try:
        if os.path.samestat(identity, tmp.lstat()):
            tmp.unlink()
    except FileNotFoundError:
        pass  # Published by replace.
    except OSError as exc:
        _logger.warning("Could not clean up XUAT staging file %s: %s", tmp, exc)


def _stage(path: Path, data: bytes, cleanup: ExitStack) -> Tuple[Path, tuple]:
    assert_no_reparse_in_path(path, must_exist=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        cleanup.callback(_discard_stage, tmp, os.fstat(stream.fileno()))
        stream.write(data)
    image = _image(tmp)
    if image[-1] != data:
        raise OSError("Staged XUAT bytes changed")
    return tmp, image


def _publish(path: Path, staged: Tuple[Path, tuple], expected: tuple) -> None:
    tmp, image = staged
    if _image(tmp) != image or _image(path) != expected:
        raise OSError("XUAT image changed before replacement")
    os.replace(tmp, path)


class XUnitySyncManager:
    """
    Locates and updates corresponding translation lines inside XUAT text files
    with strict encoding, newline escaping, BOM preservation, and immutable JP source keys.
    """

    def __init__(self, project_root: Optional[Path] = None):
        self.project_root = Path(project_root) if project_root else None
        # Cache of immutable Japanese source keys per box uid / identity
        self.jp_source_cache: Dict[int, str] = {}
        self._unreconciled: Dict[Path, str] = {}
        self.last_scan_errors: List[Tuple[str, str]] = []

    def acknowledge_recovery(self, path: Path, reviewed_bytes: bytes) -> None:
        """Release a failed batch only after explicit review of the current bytes."""
        if path not in self._unreconciled or _image(path)[-1] != reviewed_bytes:
            raise ValueError("XUAT recovery has not been reconciled")
        del self._unreconciled[path]

    def register_jp_key(self, box_uid: Optional[int], jp_text: str) -> None:
        """Register an immutable Japanese source key for a box to prevent English overwrite."""
        if box_uid is not None and box_uid not in self.jp_source_cache and jp_text:
            self.jp_source_cache[box_uid] = jp_text

    def register_jp_keys(self, keys: Dict[int, str]) -> None:
        """Bulk register immutable Japanese source keys by box UID."""
        for uid, text in keys.items():
            self.register_jp_key(uid, text)

    def get_jp_key(self, box_uid: Optional[int], fallback: str = "") -> str:
        """Retrieve original Japanese source key, falling back to current text if untracked."""
        if box_uid is None:
            return fallback
        return self.jp_source_cache.get(box_uid, fallback)

    def has_jp_key(self, box_uid: Optional[int]) -> bool:
        """Check if an immutable Japanese source key is registered for box_uid."""
        return box_uid is not None and box_uid in self.jp_source_cache

    def clear_jp_keys(self) -> None:
        """Clear cached Japanese source keys."""
        self.jp_source_cache.clear()

    def unregister_jp_keys(self, box_uids: Iterable[Optional[int]]) -> int:
        """Remove only the specified box UIDs from jp_source_cache without affecting other documents."""
        removed = 0
        for uid in box_uids:
            if uid is not None and uid in self.jp_source_cache:
                self.jp_source_cache.pop(uid, None)
                removed += 1
        return removed

    def preview_matches(
        self,
        japanese_key: str,
        search_roots: List[Path]
    ) -> List[SyncMatch]:
        """
        Preview matching lines across search_roots without writing any changes to disk.
        Uses Tier-1 (strip_ngui=False) matching first, falling back to Tier-2 (strip_ngui=True)
        only when Tier-1 has zero matches. Flags duplicate or conflicting translations.
        """
        self.last_scan_errors = []
        if not japanese_key:
            return []

        from .xuat_index import _is_excluded_xuat_file, normalize_xuat_key

        t1_target = normalize_xuat_key(japanese_key, strip_ngui=False)
        t2_target = normalize_xuat_key(japanese_key, strip_ngui=True)
        if not t1_target and not t2_target:
            return []

        tier1_matches: List[SyncMatch] = []
        tier2_matches: List[SyncMatch] = []
        seen_paths: Set[str] = set()

        for root in search_roots:
            root = Path(root)
            if not root.exists():
                continue

            for tf in _iter_safe_txt_files(
                root,
                on_error=lambda p, msg: self.last_scan_errors.append((str(p), msg)),
            ):
                if tf.suffix.lower() != ".txt" or _is_excluded_xuat_file(tf):
                    continue
                tf_norm = _normcase_path(tf)
                if tf_norm in seen_paths:
                    continue
                seen_paths.add(tf_norm)

                try:
                    raw_bytes = tf.read_bytes()
                    decoded = detect_encoding_and_decode(raw_bytes)
                    text = decoded.text
                except Exception as exc:
                    _logger.warning("Skipping unreadable/undecodable XUAT file %s: %s", tf, exc)
                    self.last_scan_errors.append((str(tf), str(exc)))
                    continue

                for idx, (line, _eol) in enumerate(split_lines_preserve_eol(text), 1):
                    pair = split_xuat_line(line)
                    if not pair:
                        continue
                    k_part, v_part = pair
                    if t1_target and normalize_xuat_key(k_part, strip_ngui=False) == t1_target:
                        tier1_matches.append(
                            SyncMatch(
                                file_path=tf,
                                line_number=idx,
                                raw_key=k_part,
                                old_translation=v_part,
                                new_translation="",
                                success=False,
                                is_conflict=False,
                            )
                        )
                    elif t2_target and normalize_xuat_key(k_part, strip_ngui=True) == t2_target:
                        tier2_matches.append(
                            SyncMatch(
                                file_path=tf,
                                line_number=idx,
                                raw_key=k_part,
                                old_translation=v_part,
                                new_translation="",
                                success=False,
                                is_conflict=False,
                            )
                        )

        matches = tier1_matches if tier1_matches else tier2_matches
        seen_translations: Set[str] = set()
        for m in matches:
            if seen_translations and m.old_translation not in seen_translations:
                m.is_conflict = True
            seen_translations.add(m.old_translation)

        if len(seen_translations) > 1:
            for m in matches:
                m.is_conflict = True

        return matches

    def find_and_update(
        self,
        japanese_key: str,
        new_english_text: str,
        search_roots: List[Path],
        backup: bool = True,
        backup_dir: Optional[Path] = None,
    ) -> List[SyncMatch]:
        """
        Search for matching translation entries and update them with atomic write.
        Protected legacy API (DEC-20): preserves signature, BOM, mixed CRLF/LF/CR endings,
        key whitespace, collision-safe .txt-preserving backup naming, Tier-1-then-Tier-2
        normalization parity, and unreadable-file reporting via logging & last_scan_errors.
        """
        self.last_scan_errors = []
        if not japanese_key:
            return []

        from .xuat_index import _is_excluded_xuat_file, normalize_xuat_key

        t1_target = normalize_xuat_key(japanese_key, strip_ngui=False)
        t2_target = normalize_xuat_key(japanese_key, strip_ngui=True)
        if not t1_target and not t2_target:
            return []

        escaped_new_val = escape_xuat_value(new_english_text)
        seen_paths: Set[str] = set()
        tier1_files: List[Tuple[Path, object, List[Tuple[str, str]], List[Tuple[int, str, str]], str]] = []
        tier2_files: List[Tuple[Path, object, List[Tuple[str, str]], List[Tuple[int, str, str]], str]] = []

        for root in search_roots:
            root = Path(root)
            if not root.exists():
                continue

            for tf in _iter_safe_txt_files(
                root,
                on_error=lambda p, msg: self.last_scan_errors.append((str(p), msg)),
            ):
                if tf.suffix.lower() != ".txt" or _is_excluded_xuat_file(tf):
                    continue
                tf_norm = _normcase_path(tf)
                if tf_norm in seen_paths:
                    continue
                seen_paths.add(tf_norm)

                try:
                    raw_bytes = tf.read_bytes()
                    orig_sha = hashlib.sha256(raw_bytes).hexdigest()
                    decoded = detect_encoding_and_decode(raw_bytes)
                    text = decoded.text
                except Exception as exc:
                    _logger.warning("Skipping unreadable/undecodable XUAT file %s: %s", tf, exc)
                    self.last_scan_errors.append((str(tf), str(exc)))
                    continue

                line_pairs = split_lines_preserve_eol(text)
                t1_hits: List[Tuple[int, str, str]] = []
                t2_hits: List[Tuple[int, str, str]] = []

                for idx, (line, _orig_eol) in enumerate(line_pairs):
                    pair = split_xuat_line(line)
                    if not pair:
                        continue
                    k_part, v_part = pair
                    if t1_target and normalize_xuat_key(k_part, strip_ngui=False) == t1_target:
                        t1_hits.append((idx, k_part, v_part))
                    elif t2_target and normalize_xuat_key(k_part, strip_ngui=True) == t2_target:
                        t2_hits.append((idx, k_part, v_part))

                if t1_hits:
                    tier1_files.append((tf, decoded, line_pairs, t1_hits, orig_sha))
                elif t2_hits:
                    tier2_files.append((tf, decoded, line_pairs, t2_hits, orig_sha))

        selected_files = tier1_files if tier1_files else tier2_files
        matches: List[SyncMatch] = []

        for tf, decoded, line_pairs, hits, orig_sha in selected_files:
            try:
                assert_no_reparse_in_path(tf, must_exist=True)
                live_sha = hashlib.sha256(tf.read_bytes()).hexdigest()
            except Exception as exc:
                _logger.warning("Aborting XUAT update for %s (pre-write check failed): %s", tf, exc)
                self.last_scan_errors.append((str(tf), str(exc)))
                continue
            if live_sha != orig_sha:
                msg = f"Concurrent modification detected before write on '{tf.name}'"
                _logger.warning("%s", msg)
                self.last_scan_errors.append((str(tf), msg))
                continue

            new_pairs = list(line_pairs)
            file_matches: List[SyncMatch] = []
            for idx, k_part, v_part in hits:
                _old_line, orig_eol = new_pairs[idx]
                new_pairs[idx] = (f"{k_part}={escaped_new_val}", orig_eol)
                file_matches.append(
                    SyncMatch(
                        file_path=tf,
                        line_number=idx + 1,
                        raw_key=k_part,
                        old_translation=v_part,
                        new_translation=escaped_new_val,
                        success=True,
                    )
                )

            if backup:
                target_backup_dir = Path(backup_dir) if backup_dir is not None else tf.parent
                bak_path = _default_backup_path(tf, target_backup_dir, "bak")
                shutil.copy2(tf, bak_path)

            updated_text = "".join(f"{line}{eol}" for line, eol in new_pairs)
            write_nl = _select_write_newline(new_pairs, decoded.newline)
            write_atomic_encoded(
                tf,
                updated_text,
                encoding=decoded.encoding,
                has_bom=decoded.has_bom,
                newline=write_nl,
            )
            matches.extend(file_matches)

        return matches

    def batch_sync(
        self,
        targets: List[BatchSyncTarget],
        search_roots: List[Path],
        backup: bool = True,
        backup_dir: Optional[Path] = None,
        conflict_callback: Optional[Callable[[List[BatchConflictItem]], bool]] = None,
        is_excluded_fn: Optional[Callable[[Path], bool]] = None,
        resolve_roots_fn: Optional[Callable[[Iterable[Union[str, Path]]], List[Path]]] = None,
        backup_path_fn: Optional[Callable[[Union[str, Path], Union[str, Path], str], Path]] = None,
    ) -> BatchSyncResult:
        """
        Bounded single-pass batched XUAT sync (O(F + E + B + M)).
        Validates roots strictly to Translation\\en\\Text, streams Stage 1+2 retaining
        snapshots ONLY for matched files using 2-tier normalization (Tier-1 strip_ngui=False
        first, Tier-2 strip_ngui=True fallback on miss), runs single-batched conflict
        confirmation (C1..C4), checks pre-write stat freshness, and writes each modified
        file atomically once.
        """
        t0 = time.perf_counter()
        result = BatchSyncResult()

        if not targets:
            result.elapsed_seconds = time.perf_counter() - t0
            return result

        if self._unreconciled:
            result.reconciliation_required.update(self._unreconciled)
            result.io_failed_tokens.update(t.target_token for t in targets)
            result.io_failed_files.extend(p.name for p in self._unreconciled)
            result.elapsed_seconds = time.perf_counter() - t0
            return result

        # Function-scope lazy imports avoid top-level circular dependency with core.xuat_index
        from .xuat_index import normalize_xuat_key
        if resolve_roots_fn is None:
            from .xuat_index import resolve_xuat_text_roots as resolve_roots_fn
        if is_excluded_fn is None:
            from .xuat_index import _is_excluded_xuat_file as is_excluded_fn

        prepared_targets: List[Tuple[BatchSyncTarget, str, str]] = []
        for t in targets:
            t1 = normalize_xuat_key(t.jp_key, strip_ngui=False) or t.norm_key
            t2 = (
                t.norm_key_stripped
                if t.norm_key_stripped is not None
                else normalize_xuat_key(t.jp_key, strip_ngui=True)
            )
            if not t.jp_key or not t1:
                result.unmatched_tokens.add(t.target_token)
            else:
                prepared_targets.append((t, t1, t2))

        if not prepared_targets or not search_roots:
            for t, _t1, _t2 in prepared_targets:
                result.unmatched_tokens.add(t.target_token)
            result.elapsed_seconds = time.perf_counter() - t0
            return result

        validated_roots = resolve_roots_fn(search_roots)
        if not validated_roots:
            for t, _t1, _t2 in prepared_targets:
                result.unmatched_tokens.add(t.target_token)
            result.elapsed_seconds = time.perf_counter() - t0
            return result

        tier1_wanted: Set[str] = {t1 for _t, t1, _t2 in prepared_targets}
        tier2_wanted: Set[str] = {t2 for _t, _t1, t2 in prepared_targets if t2}

        # Stage 1+2: Streamed single-pass scan & match (retain snapshot ONLY for matched files)
        seen_paths: Set[str] = set()
        matched_snapshots: Dict[str, FileSnapshot] = {}
        canonical_paths: Dict[str, Path] = {}
        tier1_hits: Dict[str, List[BatchMatchRecord]] = {}
        tier2_hits: Dict[str, List[BatchMatchRecord]] = {}

        def _scan_file(tf: Path) -> None:
            if tf.suffix.lower() != ".txt":
                return
            if is_excluded_fn(tf):
                return
            tf_norm = _normcase_path(tf)
            if tf_norm in seen_paths:
                return
            seen_paths.add(tf_norm)

            try:
                if Path.read_bytes is not _STDLIB_PATH_READ_BYTES:
                    st = os.stat(tf)
                    raw_bytes = tf.read_bytes()
                else:
                    with open(tf, "rb") as fh:
                        st = os.fstat(fh.fileno())
                        raw_bytes = fh.read()
                decoded = detect_encoding_and_decode(raw_bytes)
                text = decoded.text
            except Exception as exc:
                result.scan_error_files.append((str(tf), str(exc)))
                return

            line_pairs = split_lines_preserve_eol(text)
            result.files_scanned += 1
            result.total_lines_scanned += len(line_pairs)

            file_had_match = False
            for idx, (line, _eol) in enumerate(line_pairs):
                pair = split_xuat_line(line)
                if not pair:
                    continue
                k_part, v_part = pair
                nk1 = normalize_xuat_key(k_part, strip_ngui=False)
                nk2 = normalize_xuat_key(k_part, strip_ngui=True)
                if nk1 in tier1_wanted:
                    file_had_match = True
                    tier1_hits.setdefault(nk1, []).append(
                        BatchMatchRecord(
                            file_path=tf,
                            line_index=idx,
                            raw_key=k_part,
                            old_value=v_part,
                            norm_key=nk1,
                        )
                    )
                if nk2 and nk2 in tier2_wanted:
                    file_had_match = True
                    tier2_hits.setdefault(nk2, []).append(
                        BatchMatchRecord(
                            file_path=tf,
                            line_index=idx,
                            raw_key=k_part,
                            old_value=v_part,
                            norm_key=nk2,
                        )
                    )

            if file_had_match:
                matched_snapshots[tf_norm] = FileSnapshot(
                    decoded_text=text,
                    raw=raw_bytes,
                    encoding=decoded.encoding,
                    has_bom=decoded.has_bom,
                    newline=decoded.newline,
                    mtime_ns=st.st_mtime_ns,
                    size=st.st_size,
                    ino=getattr(st, "st_ino", 0),
                    dev=getattr(st, "st_dev", 0),
                    sha256=hashlib.sha256(raw_bytes).hexdigest(),
                )
                canonical_paths[tf_norm] = tf

        for root in validated_roots:
            root_p = Path(root)
            if not root_p.exists():
                continue
            for tf in _iter_safe_txt_files(
                root_p,
                on_error=lambda p, msg: result.scan_error_files.append((str(p), msg)),
            ):
                _scan_file(tf)

        # Resolve 2-tier matching per target: Tier-1 first, Tier-2 only when Tier-1 misses
        GroupKey = Tuple[str, str]
        target_map: Dict[GroupKey, List[BatchSyncTarget]] = {}
        matches_by_key: Dict[GroupKey, List[BatchMatchRecord]] = {}
        tier1_claimed_lines: Set[Tuple[str, int]] = set()
        tier2_pending: List[Tuple[BatchSyncTarget, str]] = []

        for t, t1, t2 in prepared_targets:
            t1_recs = tier1_hits.get(t1)
            if t1_recs:
                gk = ("t1", t1)
                target_map.setdefault(gk, []).append(t)
                if gk not in matches_by_key:
                    matches_by_key[gk] = list(t1_recs)
                    for m in t1_recs:
                        tier1_claimed_lines.add((_normcase_path(m.file_path), m.line_index))
            else:
                tier2_pending.append((t, t2))

        for t, t2 in tier2_pending:
            t2_recs = [
                m for m in tier2_hits.get(t2, ())
                if (_normcase_path(m.file_path), m.line_index) not in tier1_claimed_lines
            ]
            if t2_recs:
                gk = ("t2", t2)
                target_map.setdefault(gk, []).append(t)
                if gk not in matches_by_key:
                    matches_by_key[gk] = t2_recs
            else:
                result.unmatched_tokens.add(t.target_token)

        active_keys: Set[GroupKey] = set(matches_by_key.keys())
        if not active_keys:
            result.elapsed_seconds = time.perf_counter() - t0
            return result

        # Stage 3: Conflict detection (C3 Same-JP/Diff-EN -> C1 batched -> C2/C4)
        # Pass 3a: C3 (Same-JP / Different-EN in same save batch — explicit skip, no prompt)
        for gk in list(active_keys):
            group_targets = target_map[gk]
            escaped_vals = {escape_xuat_value(t.new_english) for t in group_targets}
            if len(escaped_vals) > 1:
                result.c3_conflict_keys.append(group_targets[0].jp_key)
                for t in group_targets:
                    result.conflict_skipped_tokens.add(t.target_token)
                active_keys.discard(gk)

        # Pass 3b: Collect ALL remaining C1 differing old_value groups across the batch
        c1_conflicts: List[Tuple[GroupKey, BatchConflictItem]] = []
        for gk in sorted(active_keys):
            key_matches = matches_by_key[gk]
            old_vals = list(dict.fromkeys(m.old_value for m in key_matches))
            if len(old_vals) > 1:
                rep = target_map[gk][0]
                c1_conflicts.append(
                    (
                        gk,
                        BatchConflictItem(
                            norm_key=gk[1],
                            jp_key=rep.jp_key,
                            new_english=rep.new_english,
                            old_values=old_vals,
                            matched_files=sorted({m.file_path.name for m in key_matches}),
                        ),
                    )
                )

        # Pass 3c: Single batched C1 conflict callback (at most ONCE per batch_sync call)
        if c1_conflicts:
            accepted = (
                bool(conflict_callback([item for _gk, item in c1_conflicts]))
                if conflict_callback is not None
                else False
            )
            if not accepted:
                for gk, item in c1_conflicts:
                    result.c1_declined_keys.append(item.jp_key)
                    for t in target_map[gk]:
                        result.conflict_skipped_tokens.add(t.target_token)
                    active_keys.discard(gk)

        if not active_keys:
            result.elapsed_seconds = time.perf_counter() - t0
            return result

        # Group remaining active matches by file and map tokens <-> matched files
        matches_by_file: Dict[str, List[Tuple[GroupKey, BatchMatchRecord]]] = {}
        tokens_by_file: Dict[str, Set[str]] = {}
        files_by_token: Dict[str, Set[str]] = {}

        for gk in active_keys:
            group_targets = target_map[gk]
            toks = {t.target_token for t in group_targets}
            for m in matches_by_key[gk]:
                tf_norm = _normcase_path(m.file_path)
                matches_by_file.setdefault(tf_norm, []).append((gk, m))
                tokens_by_file.setdefault(tf_norm, set()).update(toks)
                for tok in toks:
                    files_by_token.setdefault(tok, set()).add(tf_norm)

        # One outcome boundary for the entire active batch. Only existing
        # matched files are eligible. A disappearance never becomes a create.
        paths = sorted(tokens_by_file)
        active_tokens = set(files_by_token)
        before = {}
        for key in paths:
            path = canonical_paths[key]
            snap = matched_snapshots[key]
            before[key] = (snap.dev, snap.ino, snap.mtime_ns, snap.size, snap.raw)
            try:
                unchanged = _image(path) == before[key]
            except Exception:
                unchanged = False
            if not unchanged:
                result.freshness_aborted_files.append(path.name)
        if result.freshness_aborted_files:
            result.freshness_failed_tokens.update(active_tokens)
            result.elapsed_seconds = time.perf_counter() - t0
            return result

        bak_fn = backup_path_fn or _default_backup_path
        staged = {}
        committed = []
        with ExitStack() as cleanup:
            try:
                for key in paths:
                    path = canonical_paths[key]
                    snap = matched_snapshots[key]
                    pairs = split_lines_preserve_eol(snap.decoded_text)
                    for group, match in matches_by_file[key]:
                        value = escape_xuat_value(target_map[group][0].new_english)
                        pairs[match.line_index] = (f"{match.raw_key}={value}", pairs[match.line_index][1])
                    data = encode_with_metadata(
                        "".join(line + eol for line, eol in pairs),
                        encoding=snap.encoding, has_bom=snap.has_bom,
                        newline=_select_write_newline(pairs, snap.newline),
                    )
                    staged[key] = _stage(path, data, cleanup)
                if backup:
                    for key in paths:
                        path = canonical_paths[key]
                        directory = Path(backup_dir) if backup_dir is not None else path.parent
                        with open(bak_fn(path, directory, "bak"), "xb") as stream:
                            stream.write(matched_snapshots[key].raw)
                for key in paths:
                    path = canonical_paths[key]
                    _publish(path, staged[key], before[key])
                    committed.append(key)
                for key in committed:
                    path = canonical_paths[key]
                    if _image(path) != staged[key][1]:
                        raise OSError("XUAT postimage changed")
            except Exception as failure:
                result.io_failed_files.append(path.name)
                result.io_failed_tokens.update(active_tokens)
                _logger.warning("XUAT batch aborted at %s: %s", path, failure)
                for key in reversed(committed):
                    path = canonical_paths[key]
                    try:
                        recovery = _stage(path, matched_snapshots[key].raw, cleanup)
                        _publish(path, recovery, staged[key][1])
                        if _image(path) != recovery[1]:
                            raise OSError("XUAT recovery verification failed")
                        result.rolled_back_paths.add(path)
                    except Exception as exc:
                        self._unreconciled[path] = str(exc)
                        result.reconciliation_required[path] = str(exc)
                        result.io_failed_files.append(path.name)
                        # The host invalidates these paths even on partial failure.
                        result.synced_file_paths.add(path)
                        _logger.error("Reconcile %s before retry: %s", path, exc)
            else:
                result.succeeded_tokens.update(active_tokens)
                result.synced_file_paths.update(canonical_paths[key] for key in committed)
                result.synced_files.update(path.name for path in result.synced_file_paths)

        result.elapsed_seconds = time.perf_counter() - t0
        return result
