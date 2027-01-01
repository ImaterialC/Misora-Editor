#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.subtitle_doc - Pure-Python model for Elements.SubtitleData movie subtitles.

Zero Tk, zero UnityPy, zero ``misora`` imports. Shared by the Misora desktop Subtitle
Editor workspace (Track A / SUB-02) and headless CLI automation (Track B / Glossary v4).

Design invariants:
- Preserves exact IEEE-754 ``float32`` bit patterns for ``startTime`` and ``endTime`` so
  text-only edits never introduce floating-point drift on untouched cues.
- Preserves exact UTF-8 cue text without auto-stripping leading/trailing spaces (e.g.
  ``\\u3000`` or ASCII space observed in official CDN bundles).
- Loads official CDN timing anomalies (negative durations, overlaps, out-of-order cues)
  losslessly and reports them via non-blocking diagnostics rather than rejecting bundles.
- Keeps runtime ``SubtitleRow.uid`` process-local and never serializes it.
"""
from __future__ import annotations

import copy
import hashlib
import itertools
import json
import math
import re
import struct
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import AbstractSet, Any, Dict, List, Optional, Tuple

# -----------------------------------------------------------------------------
# Constants
# -----------------------------------------------------------------------------
SUBTITLE_NAMESPACE = "Elements"
SUBTITLE_CLASS_NAME = "SubtitleData"
SUBTITLE_SCRIPT = (SUBTITLE_NAMESPACE, SUBTITLE_CLASS_NAME)

MAX_SUBTITLE_RECORDS = 10_000
MAX_SUBTITLE_TEXT_LENGTH = 20_000

DEFAULT_HIGH_CPS_THRESHOLD = 25.0
DEFAULT_LONG_TEXT_THRESHOLD = 48
DEFAULT_OVERLAP_EPSILON = 1e-4

SUBTITLE_MNAME_RE = re.compile(r"^movie_([0-9]{9})$")
SUBTITLE_FILENAME_RE = re.compile(r"^storydata_movie_([0-9]{9})\.unity3d$", re.IGNORECASE)
JAPANESE_CHAR_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff66-\uff9f]")

FLAG_NEGATIVE_DURATION = "NEGATIVE_DURATION"
FLAG_ZERO_DURATION = "ZERO_DURATION"
FLAG_OVERLAP_PREV = "OVERLAP_PREV"
FLAG_OUT_OF_ORDER = "OUT_OF_ORDER"
FLAG_HIGH_CPS = "HIGH_CPS"
FLAG_LONG_TEXT = "LONG_TEXT"
FLAG_MULTILINE = "MULTILINE"
FLAG_REPEAT_CONSECUTIVE = "REPEAT_CONSECUTIVE"
FLAG_REPEAT_NONCONSECUTIVE = "REPEAT_NONCONSECUTIVE"
FLAG_NON_JP = "NON_JP"

_ROW_REQUIRED_KEYS = frozenset({"startTime", "endTime", "text"})
_next_subtitle_uid = itertools.count(1)


# -----------------------------------------------------------------------------
# Pure IEEE-754 float32 & text helpers
# -----------------------------------------------------------------------------
def canonical_f32(value: Any) -> float:
    """Convert numeric ``value`` to its canonical IEEE-754 single-precision float."""
    if isinstance(value, bool):
        raise ValueError(f"Expected finite float for subtitle timestamp, got bool ({value!r}).")
    if not isinstance(value, (int, float)):
        raise ValueError(f"Expected a numeric subtitle timestamp, got {value!r}.")
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"Invalid subtitle timestamp value: {value!r}") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"Subtitle timestamp must be finite, got {value!r}.")
    try:
        packed = struct.pack("<f", parsed)
    except OverflowError as exc:
        raise ValueError(f"Subtitle timestamp overflows IEEE-754 float32: {value!r}") from exc
    unpacked = struct.unpack("<f", packed)[0]
    if not math.isfinite(unpacked):
        raise ValueError(f"Subtitle timestamp overflows IEEE-754 float32: {value!r}")
    return unpacked


def f32_bytes(value: Any) -> bytes:
    """Return the exact 4-byte little-endian IEEE-754 float32 representation."""
    return struct.pack("<f", canonical_f32(value))


def contains_japanese(text: str) -> bool:
    """True when ``text`` contains at least one Hiragana, Katakana, or CJK character."""
    return bool(JAPANESE_CHAR_RE.search(str(text or "")))


def parse_movie_id(asset_name: str = "", filename: str = "") -> str:
    """Extract the 9-digit movie ID from ``m_Name`` or bundle filename, or ``""``."""
    m = SUBTITLE_MNAME_RE.match(str(asset_name or "").strip())
    if m:
        return m.group(1)
    m = SUBTITLE_FILENAME_RE.match(Path(str(filename or "")).name)
    if m:
        return m.group(1)
    return ""


def _validate_text_str(text: Any, *, field_label: str = "text") -> str:
    if not isinstance(text, str):
        raise ValueError(f"Subtitle {field_label} must be a str, got {type(text).__name__}.")
    if len(text) > MAX_SUBTITLE_TEXT_LENGTH:
        raise ValueError(
            f"Subtitle {field_label} length ({len(text)}) exceeds MAX_SUBTITLE_TEXT_LENGTH "
            f"({MAX_SUBTITLE_TEXT_LENGTH})."
        )
    return text


def _next_uid() -> int:
    return next(_next_subtitle_uid)


# -----------------------------------------------------------------------------
# Data models
# -----------------------------------------------------------------------------
@dataclass(frozen=True)
class SubtitleBundleMeta:
    """Immutable identity metadata for a loaded Elements.SubtitleData bundle."""

    asset_name: str
    filename: str
    path_id: int
    serialized_file: str
    movie_id: str
    total_record_count: int


@dataclass
class SubtitleRow:
    """Single mutable timed cue inside an Elements.SubtitleData recordList."""

    uid: int
    start_time: float
    end_time: float
    text: str
    extra_fields: Dict[str, Any] = field(default_factory=dict)

    @property
    def duration(self) -> float:
        return self.end_time - self.start_time

    @property
    def is_non_jp(self) -> bool:
        return bool(self.text) and not contains_japanese(self.text)

    @property
    def char_count(self) -> int:
        return len(self.text)

    @property
    def cps(self) -> Optional[float]:
        dur = self.duration
        if dur <= 0.0:
            return None
        return len(self.text) / dur

    def clone(self, *, preserve_uid: bool = True) -> "SubtitleRow":
        return SubtitleRow(
            uid=self.uid if preserve_uid else _next_uid(),
            start_time=self.start_time,
            end_time=self.end_time,
            text=self.text,
            extra_fields=copy.deepcopy(self.extra_fields),
        )


@dataclass(frozen=True)
class SubtitleRowSnapshot:
    """Immutable load-time snapshot of a single cue (never serialized)."""

    uid: int
    orig_index: int
    start_time: float
    end_time: float
    text: str


@dataclass(frozen=True)
class SubtitleLoadSnapshot:
    """Ephemeral in-memory load baseline mirroring core/raw_text_snapshot.py."""

    asset_name: str
    rows: Tuple[SubtitleRowSnapshot, ...]
    by_uid: Mapping[int, SubtitleRowSnapshot]


@dataclass(frozen=True)
class RowDiagnostics:
    """Non-blocking timing, readability, non-JP, and repeat diagnostics for one cue."""

    index: int
    uid: int
    flags: Tuple[str, ...]
    duration: float
    gap_prev: Optional[float]
    cps: Optional[float]
    repeat_siblings: Tuple[int, ...]


def capture_subtitle_snapshot(doc: "SubtitleDocument") -> SubtitleLoadSnapshot:
    """Capture an immutable load-time baseline snapshot of ``doc``."""
    snaps: List[SubtitleRowSnapshot] = []
    by_uid: Dict[int, SubtitleRowSnapshot] = {}
    for idx, row in enumerate(doc.rows):
        snap = SubtitleRowSnapshot(
            uid=row.uid,
            orig_index=idx,
            start_time=row.start_time,
            end_time=row.end_time,
            text=row.text,
        )
        snaps.append(snap)
        if row.uid in by_uid:
            raise ValueError(f"Duplicate subtitle row UID: {row.uid}")
        by_uid[row.uid] = snap
    return SubtitleLoadSnapshot(
        asset_name=doc.asset_name,
        rows=tuple(snaps),
        by_uid=by_uid,
    )


# -----------------------------------------------------------------------------
# SubtitleDocument
# -----------------------------------------------------------------------------
class SubtitleDocument:
    """Editable in-memory model for an ``Elements.SubtitleData`` MonoBehaviour."""

    doc_kind: str = "movie_subtitle"
    supports_timing_edit: bool = True
    supports_structural_edits: bool = True
    supports_speaker_edit: bool = False
    supports_raw_commands_edit: bool = False
    supports_xuat_sync: bool = False

    def __init__(
        self,
        *,
        asset_name: str,
        rows: List[SubtitleRow],
        raw_header: Dict[str, Any],
        raw_typetree: Dict[str, Any],
        meta: SubtitleBundleMeta,
    ) -> None:
        self.asset_name: str = asset_name
        self.rows: List[SubtitleRow] = rows
        self.raw_header: Dict[str, Any] = raw_header
        self._raw_typetree: Dict[str, Any] = raw_typetree
        self.meta: SubtitleBundleMeta = meta
        self._source_fingerprint: Any = None

    @classmethod
    def from_typetree(
        cls,
        tree: Mapping[str, Any],
        *,
        asset_name: str = "",
        filename: str = "",
        path_id: int = 0,
        serialized_file: str = "",
    ) -> "SubtitleDocument":
        """Build a ``SubtitleDocument`` from a validated ``Elements.SubtitleData`` TypeTree."""
        if not isinstance(tree, Mapping):
            raise ValueError("SubtitleData TypeTree must be a mapping.")
        record_list = tree.get("recordList")
        if not isinstance(record_list, Sequence) or isinstance(
            record_list, (str, bytes, bytearray, memoryview)
        ):
            raise ValueError("SubtitleData TypeTree is missing a valid 'recordList' array.")
        if len(record_list) > MAX_SUBTITLE_RECORDS:
            raise ValueError(
                f"SubtitleData recordList length ({len(record_list)}) exceeds "
                f"MAX_SUBTITLE_RECORDS ({MAX_SUBTITLE_RECORDS})."
            )

        rows: List[SubtitleRow] = []
        for idx, item in enumerate(record_list):
            if not isinstance(item, Mapping):
                raise ValueError(f"SubtitleData recordList[{idx}] is not a mapping.")
            missing = _ROW_REQUIRED_KEYS - set(item.keys())
            if missing:
                raise ValueError(
                    f"SubtitleData recordList[{idx}] is missing required field(s): "
                    f"{', '.join(sorted(missing))}."
                )
            st = canonical_f32(item["startTime"])
            en = canonical_f32(item["endTime"])
            txt = _validate_text_str(item["text"], field_label=f"recordList[{idx}].text")
            extras = {
                str(k): copy.deepcopy(v)
                for k, v in item.items()
                if k not in _ROW_REQUIRED_KEYS
            }
            rows.append(
                SubtitleRow(
                    uid=_next_uid(),
                    start_time=st,
                    end_time=en,
                    text=txt,
                    extra_fields=extras,
                )
            )

        resolved_name = str(asset_name or tree.get("m_Name") or "").strip()
        raw_tree_copy = copy.deepcopy(dict(tree))
        raw_header = {
            k: copy.deepcopy(v)
            for k, v in raw_tree_copy.items()
            if k != "recordList"
        }
        meta = SubtitleBundleMeta(
            asset_name=resolved_name,
            filename=str(filename or ""),
            path_id=int(path_id),
            serialized_file=str(serialized_file or ""),
            movie_id=parse_movie_id(resolved_name, filename),
            total_record_count=len(rows),
        )
        return cls(
            asset_name=resolved_name,
            rows=rows,
            raw_header=raw_header,
            raw_typetree=raw_tree_copy,
            meta=meta,
        )

    def to_typetree(self) -> Dict[str, Any]:
        """Serialize current rows back into a full ``Elements.SubtitleData`` TypeTree dict."""
        if len(self.rows) > MAX_SUBTITLE_RECORDS:
            raise ValueError(
                f"Subtitle row count ({len(self.rows)}) exceeds MAX_SUBTITLE_RECORDS ({MAX_SUBTITLE_RECORDS})."
            )
        out: Dict[str, Any] = copy.deepcopy(self.raw_header)
        serialized_rows: List[Dict[str, Any]] = []
        for idx, row in enumerate(self.rows):
            txt = _validate_text_str(row.text, field_label=f"rows[{idx}].text")
            st = canonical_f32(row.start_time)
            en = canonical_f32(row.end_time)
            item: Dict[str, Any] = copy.deepcopy(row.extra_fields)
            item["startTime"] = st
            item["endTime"] = en
            item["text"] = txt
            serialized_rows.append(item)
        out["recordList"] = serialized_rows
        return out

    def mark_saved_baseline(self, patched_tree: Mapping[str, Any]) -> None:
        """Update the saved baseline TypeTree after a verified bundle repack."""
        self._raw_typetree = copy.deepcopy(dict(patched_tree))
        self.meta = SubtitleBundleMeta(
            asset_name=self.meta.asset_name,
            filename=self.meta.filename,
            path_id=self.meta.path_id,
            serialized_file=self.meta.serialized_file,
            movie_id=self.meta.movie_id,
            total_record_count=len(self.rows),
        )

    # ------------------------------------------------------------------
    # Model mutations
    # ------------------------------------------------------------------
    def _check_index(self, index: int) -> SubtitleRow:
        if isinstance(index, bool) or not isinstance(index, int) or not (0 <= index < len(self.rows)):
            raise IndexError(f"Subtitle row index out of range: {index!r} (count={len(self.rows)}).")
        return self.rows[index]

    def set_row_text(self, index: int, new_text: str) -> None:
        """Update ``rows[index].text`` without modifying ``start_time`` or ``end_time``."""
        row = self._check_index(index)
        row.text = _validate_text_str(new_text, field_label=f"rows[{index}].text")

    def set_row_timing(self, index: int, start_time: float, end_time: float) -> None:
        """Update ``rows[index]`` timing fields using canonical IEEE-754 float32."""
        row = self._check_index(index)
        st = canonical_f32(start_time)
        en = canonical_f32(end_time)
        if st < 0.0 or en < 0.0:
            raise ValueError(f"Subtitle timestamps cannot be negative (start={st}, end={en}).")
        row.start_time = st
        row.end_time = en

    def restore_row_timing(self, index: int, start_time: float, end_time: float) -> None:
        """Restore ``rows[index]`` timing fields during Undo/Redo without rejecting pre-existing negative CDN timings."""
        row = self._check_index(index)
        row.start_time, row.end_time = canonical_f32(start_time), canonical_f32(end_time)

    def insert_row(
        self,
        index: int,
        start_time: float,
        end_time: float,
        text: str = "",
    ) -> SubtitleRow:
        """Insert a new cue at ``index`` (clamped strictly to ``0..len(rows)``)."""
        if isinstance(index, bool) or not isinstance(index, int) or not (0 <= index <= len(self.rows)):
            raise IndexError(f"Subtitle insert index out of range: {index!r} (count={len(self.rows)}).")
        if len(self.rows) >= MAX_SUBTITLE_RECORDS:
            raise ValueError(
                f"Cannot insert row: MAX_SUBTITLE_RECORDS ({MAX_SUBTITLE_RECORDS}) reached."
            )
        st = canonical_f32(start_time)
        en = canonical_f32(end_time)
        if st < 0.0 or en < 0.0:
            raise ValueError(f"Subtitle timestamps cannot be negative (start={st}, end={en}).")
        txt = _validate_text_str(text, field_label="inserted text")
        row = SubtitleRow(uid=_next_uid(), start_time=st, end_time=en, text=txt)
        self.rows.insert(index, row)
        return row

    def delete_row(self, index: int) -> SubtitleRow:
        """Remove and return the cue at ``index``."""
        self._check_index(index)
        return self.rows.pop(index)

    def sort_by_start_time(self) -> None:
        """Stable-sort cues by ``(start_time, end_time)``."""
        self.rows.sort(key=lambda r: (r.start_time, r.end_time))

    def shift_timings(
        self,
        delta_seconds: float,
        indices: Optional[Iterable[int]] = None,
        *,
        clamp_zero: bool = False,
    ) -> None:
        """Shift ``start_time`` and ``end_time`` by ``delta_seconds`` for all or selected cues."""
        if isinstance(delta_seconds, bool):
            raise ValueError("delta_seconds must be a finite float.")
        delta = float(delta_seconds)
        if not math.isfinite(delta):
            raise ValueError(f"delta_seconds must be finite, got {delta_seconds!r}.")
        if indices is None:
            target_indices = list(range(len(self.rows)))
        else:
            target_indices = []
            seen: set[int] = set()
            for raw_idx in indices:
                self._check_index(raw_idx)
                if raw_idx not in seen:
                    seen.add(raw_idx)
                    target_indices.append(raw_idx)

        staged: List[Tuple[int, float, float]] = []
        for idx in target_indices:
            row = self.rows[idx]
            new_st = row.start_time + delta
            new_en = row.end_time + delta
            if new_st < 0.0 or new_en < 0.0:
                if clamp_zero:
                    new_st = max(0.0, new_st)
                    new_en = max(0.0, new_en)
                else:
                    raise ValueError(
                        f"Shifting cue #{idx + 1} by {delta}s would produce a negative timestamp "
                        f"(start={new_st:.3f}, end={new_en:.3f})."
                    )
            staged.append((idx, canonical_f32(new_st), canonical_f32(new_en)))

        for idx, new_st, new_en in staged:
            self.rows[idx].start_time = new_st
            self.rows[idx].end_time = new_en

    def replace_rows(self, new_rows: Sequence[SubtitleRow]) -> None:
        """Atomically replace ``self.rows`` with deep-cloned copies of ``new_rows``."""
        if len(new_rows) > MAX_SUBTITLE_RECORDS:
            raise ValueError(
                f"Subtitle row count ({len(new_rows)}) exceeds MAX_SUBTITLE_RECORDS ({MAX_SUBTITLE_RECORDS})."
            )
        seen_uids: set[int] = set()
        cloned: List[SubtitleRow] = []
        for idx, row in enumerate(new_rows):
            if not isinstance(row, SubtitleRow):
                raise ValueError(f"replace_rows[{idx}] must be a SubtitleRow.")
            if row.uid in seen_uids:
                raise ValueError(f"Duplicate subtitle row UID: {row.uid}")
            seen_uids.add(row.uid)
            _validate_text_str(row.text, field_label=f"replace_rows[{idx}].text")
            cloned.append(
                SubtitleRow(
                    uid=row.uid,
                    start_time=canonical_f32(row.start_time),
                    end_time=canonical_f32(row.end_time),
                    text=row.text,
                    extra_fields=copy.deepcopy(row.extra_fields),
                )
            )
        self.rows = cloned

    # ------------------------------------------------------------------
    # Diagnostics & identity helpers
    # ------------------------------------------------------------------
    def _repeat_key_for_row(
        self,
        row: SubtitleRow,
        snapshot: Optional[SubtitleLoadSnapshot],
    ) -> str:
        if snapshot is not None and row.uid in snapshot.by_uid:
            return snapshot.by_uid[row.uid].text
        return row.text

    def repeat_sibling_indices(
        self,
        index: int,
        snapshot: Optional[SubtitleLoadSnapshot] = None,
    ) -> List[int]:
        """Return all 0-based row indices sharing the exact same source text as ``rows[index]``."""
        row = self._check_index(index)
        key = self._repeat_key_for_row(row, snapshot)
        return [
            i for i, r in enumerate(self.rows)
            if self._repeat_key_for_row(r, snapshot) == key
        ]

    def analyze_row_diagnostics(
        self,
        snapshot: Optional[SubtitleLoadSnapshot] = None,
        *,
        high_cps_threshold: float = DEFAULT_HIGH_CPS_THRESHOLD,
        long_text_threshold: int = DEFAULT_LONG_TEXT_THRESHOLD,
        overlap_epsilon: float = DEFAULT_OVERLAP_EPSILON,
    ) -> List[RowDiagnostics]:
        """Compute non-blocking timing, readability, non-JP, and repeat flags for every cue."""
        groups: Dict[str, List[int]] = {}
        keys: List[str] = []
        for idx, row in enumerate(self.rows):
            k = self._repeat_key_for_row(row, snapshot)
            keys.append(k)
            groups.setdefault(k, []).append(idx)

        # Share immutable sibling lists across repeated lines in large movie tracks.
        siblings_by_key = {key: tuple(indices) for key, indices in groups.items()}
        results: List[RowDiagnostics] = []
        prev_start: Optional[float] = None
        prev_end: Optional[float] = None

        for idx, row in enumerate(self.rows):
            flags: List[str] = []
            dur = row.duration
            if dur < 0.0:
                flags.append(FLAG_NEGATIVE_DURATION)
            elif dur == 0.0:
                flags.append(FLAG_ZERO_DURATION)

            gap_prev: Optional[float] = None
            if prev_start is not None and prev_end is not None:
                gap_prev = row.start_time - prev_end
                if row.start_time < prev_start:
                    flags.append(FLAG_OUT_OF_ORDER)
                if row.start_time < prev_end - overlap_epsilon:
                    flags.append(FLAG_OVERLAP_PREV)
            prev_start = row.start_time
            prev_end = row.end_time

            cps = row.cps
            if cps is not None and cps > high_cps_threshold:
                flags.append(FLAG_HIGH_CPS)
            if len(row.text) > long_text_threshold:
                flags.append(FLAG_LONG_TEXT)
            if "\n" in row.text or "\r" in row.text:
                flags.append(FLAG_MULTILINE)
            if row.is_non_jp:
                flags.append(FLAG_NON_JP)

            siblings = siblings_by_key[keys[idx]]
            if len(siblings) > 1:
                if (idx > 0 and keys[idx - 1] == keys[idx]) or (
                    idx + 1 < len(keys) and keys[idx + 1] == keys[idx]
                ):
                    flags.append(FLAG_REPEAT_CONSECUTIVE)
                else:
                    flags.append(FLAG_REPEAT_NONCONSECUTIVE)

            results.append(
                RowDiagnostics(
                    index=idx,
                    uid=row.uid,
                    flags=tuple(flags),
                    duration=dur,
                    gap_prev=gap_prev,
                    cps=cps,
                    repeat_siblings=siblings,
                )
            )
        return results

    def canonical_checkpoint_digest(self) -> str:
        """Compute a deterministic SHA-256 digest over exact float32 timings and UTF-8 text."""
        payload = [
            [f32_bytes(r.start_time).hex(), f32_bytes(r.end_time).hex(), r.text]
            for r in self.rows
        ]
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    # ------------------------------------------------------------------
    # Glossary v4 / Story CLI v2 reusable slot bridge
    # ------------------------------------------------------------------
    def to_translation_slots(self) -> List[Dict[str, Any]]:
        """Export ordered translation slots for headless Glossary v4 / CLI pipelines."""
        first_seen: Dict[str, int] = {}
        slots: List[Dict[str, Any]] = []
        for idx, row in enumerate(self.rows):
            repeat_of = first_seen.get(row.text)
            if repeat_of is None:
                first_seen[row.text] = idx
            slots.append(
                {
                    "index": idx,
                    "start_time": row.start_time,
                    "end_time": row.end_time,
                    "text": row.text,
                    "is_non_jp": row.is_non_jp,
                    "repeat_of": repeat_of,
                }
            )
        return slots

    def apply_translation_slots(
        self,
        translations: Mapping[int, str],
        *,
        locked_indices: AbstractSet[int] = frozenset(),
        require_complete: bool = False,
    ) -> List[int]:
        """Fail-closed bulk application of ``{row_index: translated_text}`` preserving timings.

        Returns the sorted list of modified 0-based indices. Never mutates ``start_time`` or
        ``end_time``, and never mutates any row if validation fails.
        """
        if not isinstance(translations, Mapping):
            raise ValueError("translations must be a mapping of {index: text}.")
        count = len(self.rows)
        validated: Dict[int, str] = {}
        for raw_idx, raw_text in translations.items():
            if isinstance(raw_idx, bool) or not isinstance(raw_idx, int):
                raise ValueError(f"Translation slot index must be int, got {raw_idx!r}.")
            if not (0 <= raw_idx < count):
                raise IndexError(f"Translation slot index {raw_idx} out of range (count={count}).")
            validated[raw_idx] = _validate_text_str(raw_text, field_label=f"translations[{raw_idx}]")

        if require_complete:
            missing = [
                i for i in range(count)
                if i not in locked_indices and i not in validated
            ]
            if missing:
                raise ValueError(
                    f"Incomplete subtitle translation slots: missing indices {missing[:10]}"
                    + ("..." if len(missing) > 10 else "")
                )

        modified: List[int] = []
        for idx in sorted(validated.keys()):
            if idx in locked_indices:
                continue
            new_text = validated[idx]
            if self.rows[idx].text != new_text:
                self.rows[idx].text = new_text
                modified.append(idx)
        return modified


__all__ = [
    "DEFAULT_HIGH_CPS_THRESHOLD",
    "DEFAULT_LONG_TEXT_THRESHOLD",
    "DEFAULT_OVERLAP_EPSILON",
    "FLAG_HIGH_CPS",
    "FLAG_LONG_TEXT",
    "FLAG_MULTILINE",
    "FLAG_NEGATIVE_DURATION",
    "FLAG_NON_JP",
    "FLAG_OUT_OF_ORDER",
    "FLAG_OVERLAP_PREV",
    "FLAG_REPEAT_CONSECUTIVE",
    "FLAG_REPEAT_NONCONSECUTIVE",
    "FLAG_ZERO_DURATION",
    "JAPANESE_CHAR_RE",
    "MAX_SUBTITLE_RECORDS",
    "MAX_SUBTITLE_TEXT_LENGTH",
    "RowDiagnostics",
    "SUBTITLE_CLASS_NAME",
    "SUBTITLE_FILENAME_RE",
    "SUBTITLE_MNAME_RE",
    "SUBTITLE_NAMESPACE",
    "SUBTITLE_SCRIPT",
    "SubtitleBundleMeta",
    "SubtitleDocument",
    "SubtitleLoadSnapshot",
    "SubtitleRow",
    "SubtitleRowSnapshot",
    "canonical_f32",
    "capture_subtitle_snapshot",
    "contains_japanese",
    "f32_bytes",
    "parse_movie_id",
]
