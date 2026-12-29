"""XUAT document snapshots, legacy fallbacks and import formatting."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from core.boot_guard import application_directory
from core.story_ast import Box
from core.xuat_index import XuatIndex, XuatLookupResult

from ui.legacy_seam import resolve_legacy_symbol


SCRIPT_DIR = application_directory()


def _resolve_legacy_symbol(name: str, fallback: Any) -> Any:
    """Resolve a legacy misora-level symbol dynamically without importing misora."""
    candidate = resolve_legacy_symbol(name, fallback)
    return candidate if candidate is not None else fallback


def _resolve_legacy_callable(name: str, fallback: Callable[..., Any]) -> Callable[..., Any]:
    """Resolve a legacy misora-level callable dynamically, with a standalone fallback."""
    candidate = _resolve_legacy_symbol(name, fallback)
    return candidate if callable(candidate) else fallback


def _fallback_get_box_uid(box: Any) -> Optional[int]:
    """Mirror misora._get_box_uid for standalone imports."""
    if box is None:
        return None
    uid = getattr(box, "uid", None)
    if uid is not None and uid != 0:
        return uid
    if hasattr(box, "segs") and box.segs and getattr(box.segs[0], "record", None):
        return getattr(box.segs[0].record, "uid", None)
    return uid


def _fallback_make_collision_resistant_backup_path(
    source_path: Union[str, Path],
    backup_dir: Union[str, Path],
    tag: str = "bak",
) -> Path:
    """Mirror misora.make_collision_resistant_backup_path for standalone imports."""
    src_p = Path(source_path)
    b_dir = Path(backup_dir)
    b_dir.mkdir(parents=True, exist_ok=True)
    try:
        norm_str = os.path.normcase(str(src_p.resolve()))
    except Exception:
        norm_str = os.path.normcase(str(src_p))
    path_hash = hashlib.sha256(norm_str.encode("utf-8")).hexdigest()[:8]
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    candidate = b_dir / f"{src_p.stem}.{tag}_{ts}_{path_hash}{src_p.suffix}"
    counter = 1
    while candidate.exists():
        candidate = b_dir / f"{src_p.stem}.{tag}_{ts}_{path_hash}_{counter}{src_p.suffix}"
        counter += 1
    return candidate


@dataclass(frozen=True)
class _XuatBoxSnapshot:
    """Immutable pure-Python snapshot of one StoryDocument Box for background XUAT workers."""
    speaker: str
    clean_text: str
    text: str


class _XuatDocSnapshot:
    """Immutable, Tk-free snapshot of StoryDocument boxes & Box 0 metadata (Guardrail #1)."""

    def __init__(self, doc: Any) -> None:
        boxes_snap: List[_XuatBoxSnapshot] = []
        if doc and getattr(doc, "boxes", None):
            for b in doc.boxes:
                boxes_snap.append(
                    _XuatBoxSnapshot(
                        speaker=str(getattr(b, "speaker", "") or ""),
                        clean_text=str(getattr(b, "clean_text", "") or ""),
                        text=str(getattr(b, "text", "") or ""),
                    )
                )
        self.boxes: Tuple[_XuatBoxSnapshot, ...] = tuple(boxes_snap)
        raw_meta: Dict[str, str] = {}
        if doc and callable(getattr(doc, "get_metadata", None)):
            try:
                m = doc.get_metadata() or {}
                raw_meta = {
                    "title": str(m.get("title", "") or ""),
                    "subtitle": str(m.get("subtitle", "") or ""),
                    "summary": str(m.get("summary", "") or ""),
                }
            except Exception:
                raw_meta = {}
        self._meta: Dict[str, str] = raw_meta

    def get_metadata(self) -> Dict[str, str]:
        return dict(self._meta)


def _format_match_summary(stats: Dict[str, int], index: XuatIndex) -> str:
    return (
        f"Dialogue: {stats['dialogue_matched']}/{stats['dialogue_total']} matched "
        f"({stats['dialogue_duplicates']} duplicates, {stats['dialogue_missing']} missing)  |  "
        f"Speakers: {stats['speaker_matched']}/{stats['speaker_total']} matched "
        f"({stats['speaker_missing']} missing)  |  "
        f"Scanned: {getattr(index, 'files_scanned', len(index.files_indexed))}  |  "
        f"Indexed: {len(index.files_indexed)}"
        + (f"  |  Skipped: {len(index.skipped_files)}" if getattr(index, "skipped_files", None) else "")
        + f"  |  Entries: {getattr(index, 'entries_read', index.entry_count)} "
        f"(Unique: {getattr(index, 'unique_keys', len(index._norm_stripped_map))}, "
        f"Dup: {getattr(index, 'duplicate_entries', 0)})"
    )


def _metadata_fields(
    meta: Dict[str, str], orig_meta: Dict[str, str],
) -> List[Tuple[str, str, str, str]]:
    meta_fields: List[Tuple[str, str, str, str]] = []
    if meta.get("title"):
        meta_fields.append(("title", "Title (Box 0 Metadata)", meta["title"], meta["title"]))
    if meta.get("subtitle"):
        meta_fields.append(("subtitle", "Subtitle / Outline (Box 0 Metadata)", meta["subtitle"], meta["subtitle"]))
    current_summary = meta.get("summary", "") or ""
    original_jp_summary = orig_meta.get("summary", "") or ""
    synopsis_key = original_jp_summary or current_summary
    if synopsis_key:
        meta_fields.append(("summary", "Synopsis (Box 0 Metadata)", current_summary, synopsis_key))
    return meta_fields


def _filter_labels(stats: Dict[str, int]) -> Dict[str, str]:
    chip_counts = {
        "all": stats["dialogue_total"],
        "duplicates": stats["dialogue_duplicates"],
        "missing": stats["dialogue_missing"],
        "matched": stats["dialogue_matched"],
    }
    chip_names = {"all": "All", "duplicates": "Duplicates", "missing": "Missing", "matched": "Matched"}
    return {k: f"{chip_names[k]} ({count})" for k, count in chip_counts.items()}


def _speaker_box_indices(doc: Any) -> Dict[str, List[int]]:
    speaker_boxes: Dict[str, List[int]] = {}
    for b_idx, box in enumerate(doc.boxes):
        if box.speaker:
            speaker_boxes.setdefault(box.speaker, []).append(b_idx)
    return speaker_boxes


def _preferred_candidate(
    lookup: XuatLookupResult, norm_k: str, global_overrides: Dict[str, str],
) -> int:
    cand_idx = 0
    if lookup.candidates and norm_k in global_overrides:
        pref_val = global_overrides[norm_k]
        for ci, cand in enumerate(lookup.candidates):
            if cand.value == pref_val:
                cand_idx = ci
                break
    return cand_idx
