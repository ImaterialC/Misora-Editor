"""Ephemeral, immutable Tier-1 Original Data snapshots for dialogue boxes.

This module is deliberately pure Python: it knows nothing about Tk, MisoraApp,
or persistence.  Snapshots belong to an open-document cache entry and are never
serialized to disk.  Reconciliation is conservative: a box is restorable only
when its structural identity resolves to exactly one current dialogue box.
"""
from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, Optional, Tuple


TextTuple = Tuple[str, ...]
ArgsTuple = Tuple[Tuple[str, ...], ...]


@dataclass(frozen=True)
class DialogueBoxIdentity:
    """Stable structural hints; intentionally excludes ephemeral record UIDs."""

    voice_cue: str
    kind: str
    segment_count: int
    extra_args: ArgsTuple


@dataclass(frozen=True)
class RawTextBoxSnapshot:
    """Immutable load-time actor/dialogue values and structural hints."""

    speaker: str
    voice_cue: str
    kind: str
    seg_texts: TextTuple
    raw_breaks: TextTuple
    extra_args: ArgsTuple
    identity: DialogueBoxIdentity

    @property
    def clean_text(self) -> str:
        """Display text matching Box.clean_text / BoxSnapshot.clean_text."""
        return format_snapshot_clean_text(self)


def format_snapshot_clean_text(original: Optional[RawTextBoxSnapshot]) -> str:
    """Format snapshot seg_texts identically to Box.clean_text / BoxSnapshot.clean_text.

    Concatenates non-empty segments with "" (never inserting artificial "\\n"
    between inline pause segments) and normalizes line breaks and placeholders
    via game_to_xuat(). Single-space DEC-07 empty-argument sentinels stay intact.
    """
    if original is None:
        return ""
    from core.story_ast import game_to_xuat

    parts = [str(s) for s in (getattr(original, "seg_texts", ()) or ()) if s]
    return game_to_xuat("".join(parts))


@dataclass(frozen=True)
class RawTextLoadSnapshot:
    """The in-memory Tier-1 snapshot captured for one opened document."""

    boxes: Tuple[RawTextBoxSnapshot, ...]


@dataclass(frozen=True)
class SnapshotResolution:
    """Resolution of one original box against the current document projection."""

    original_index: int
    current_index: Optional[int]
    restorable: bool
    reason: str = ""


Transform = Callable[[str, Dict[str, Any]], str]
_TRANSFORMS: Dict[str, Transform] = {}


def register_raw_text_transform(name: str, transform: Transform) -> None:
    """Register a display-only transformation.  'Original' is reserved."""
    key = str(name or "").strip()
    if not key or key.lower() == "original":
        raise ValueError("A non-empty transform name other than 'Original' is required")
    if not callable(transform):
        raise TypeError("transform must be callable")
    _TRANSFORMS[key] = transform


def unregister_raw_text_transform(name: str) -> None:
    """Remove a registered transform without affecting captured document data."""
    if str(name or "").strip().lower() != "original":
        _TRANSFORMS.pop(str(name or "").strip(), None)


def _mecab_transform(text: str, context: Dict[str, Any]) -> str:
    """Render Japanese text with MeCab when installed; return ordinary text otherwise.

    When 'mecab_runtime' is present in context (UI callers), performs O(1) cache lookup
    only and never invokes synchronous importlib.import_module('MeCab') on the UI thread.
    """
    if isinstance(context, dict) and "mecab_runtime" in context:
        runtime = context.get("mecab_runtime")
        if runtime is not None and callable(getattr(runtime, "get_cached", None)):
            cached = runtime.get_cached(text)
            if cached is not None and getattr(cached, "error", None) is None:
                return str(cached.inline_text)
        return text
    try:
        mecab = importlib.import_module("MeCab")
        tagger = mecab.Tagger("-Owakati")
        parsed = tagger.parse(text)
        return parsed.strip() if isinstance(parsed, str) else text
    except Exception:
        return text


def transform_raw_text(text: str, context: Optional[Dict[str, Any]] = None,
                       transform: str = "Original") -> str:
    """Transform display text only; plugin errors and missing plugins fall back safely."""
    original = str(text or "")
    key = str(transform or "Original").strip()
    if key.lower() == "original":
        return original
    callback = _TRANSFORMS.get(key)
    if callback is None and key.lower() == "mecab":
        callback = _mecab_transform
    if callback is None:
        return original
    try:
        result = callback(original, dict(context or {}))
        return result if isinstance(result, str) else original
    except Exception:
        return original


def _box_values(box: Any) -> tuple[str, str, str, TextTuple, TextTuple, ArgsTuple]:
    speaker = str(getattr(box, "speaker", "") or "")
    voice_cue = str(getattr(box, "voice_cue", "") or "")
    kind = str(getattr(box, "kind", "") or "")
    segs = tuple(getattr(box, "segs", ()) or ())
    texts = tuple(str(getattr(seg, "text", "") or "") for seg in segs)
    raw = tuple(str(getattr(seg, "raw", "") or "") for seg in segs)
    extras = []
    for seg in segs:
        record = getattr(seg, "record", None)
        args = list(getattr(record, "args", ()) or ())
        extras.append(tuple(str(v) for v in (args[2:] if kind == "print" else args[1:])))
    return speaker, voice_cue, kind, texts, raw, tuple(extras)


def capture_raw_text_snapshot(document: Any) -> RawTextLoadSnapshot:
    """Capture Actor + segmented Dialogue from a StoryDocument or LipSyncOthersDocument without retaining UIDs."""
    boxes = []
    for box in tuple(getattr(document, "boxes", ()) or ()):
        speaker, voice, kind, texts, raw, extras = _box_values(box)
        identity = DialogueBoxIdentity(voice, kind, len(texts), extras)
        boxes.append(RawTextBoxSnapshot(speaker, voice, kind, texts, raw, extras, identity))
    return RawTextLoadSnapshot(tuple(boxes))


def _is_synthetic_continuation_box(box: Any) -> bool:
    """Return True when every segment record of *box* is a PA-04 synthetic continuation."""
    segs = tuple(getattr(box, "segs", ()) or ())
    return bool(segs) and all(
        bool(getattr(getattr(seg, "record", None), "_pa04_continuation", False))
        for seg in segs
    )


def _current_candidates(
    saved: RawTextBoxSnapshot,
    current_boxes: Iterable[Any],
    synthetic_flags: Optional[Tuple[bool, ...]] = None,
) -> list[tuple[int, tuple]]:
    candidates = []
    for idx, box in enumerate(current_boxes):
        if synthetic_flags is not None and idx < len(synthetic_flags) and synthetic_flags[idx]:
            continue
        values = _box_values(box)
        speaker, voice, kind, texts, _raw, extras = values
        identity = DialogueBoxIdentity(voice, kind, len(texts), extras)
        if identity == saved.identity:
            candidates.append((idx, (speaker, texts)))
    return candidates


def resolve_raw_text_snapshot(snapshot: RawTextLoadSnapshot,
                              document_or_boxes: Any) -> Tuple[SnapshotResolution, ...]:
    """Resolve original boxes without ordinal guessing after structural changes.

    An unchanged identity sequence preserves direct 1:1 index mapping.  When
    structure changes, unique exact matches are locked in a first pass and
    removed from the candidate pool before modified boxes are considered.
    Remaining genuinely ambiguous boxes fail closed.
    """
    current_boxes = getattr(document_or_boxes, "boxes", document_or_boxes)
    current_boxes = tuple(current_boxes or ())

    current_values = [_box_values(box) for box in current_boxes]
    synthetic_flags = tuple(_is_synthetic_continuation_box(box) for box in current_boxes)
    current_identities = [
        DialogueBoxIdentity(voice, kind, len(texts), extras)
        for _speaker, voice, kind, texts, _raw, extras in current_values
    ]

    # Text and actor edits do not alter structural identity.  If the complete
    # ordered structure still matches (and no synthetic continuation boxes are
    # present), the original index is authoritative, even when several boxes
    # share an identical DialogueBoxIdentity.
    if (
        not any(synthetic_flags)
        and len(current_boxes) == len(snapshot.boxes)
        and all(
            current_identities[index] == saved.identity
            for index, saved in enumerate(snapshot.boxes)
        )
    ):
        return tuple(
            SnapshotResolution(index, index, True, "unchanged structure")
            for index, _saved in enumerate(snapshot.boxes)
        )

    candidate_sets = [
        _current_candidates(saved, current_boxes, synthetic_flags=synthetic_flags)
        for saved in snapshot.boxes
    ]

    # Pass 1: lock only one-to-one exact matches.  A current index claimed by
    # multiple original boxes is not locked; it remains ambiguous below.
    exact_options = [
        [idx for idx, (_speaker, texts) in candidates if texts == saved.seg_texts]
        for saved, candidates in zip(snapshot.boxes, candidate_sets)
    ]
    unique_exact = {
        original_idx: matches[0]
        for original_idx, matches in enumerate(exact_options)
        if len(matches) == 1
    }
    exact_claims: Dict[int, list[int]] = {}
    for original_idx, current_idx in unique_exact.items():
        exact_claims.setdefault(current_idx, []).append(original_idx)
    locked = {
        current_idx for current_idx, owners in exact_claims.items()
        if len(owners) == 1
    }

    proposed: list[Optional[SnapshotResolution]] = [None] * len(snapshot.boxes)
    for original_idx, current_idx in unique_exact.items():
        if current_idx in locked:
            proposed[original_idx] = SnapshotResolution(
                original_idx, current_idx, True, "exact"
            )

    # Pass 2: exact matches are unavailable to modified boxes.  A remaining
    # structural candidate is accepted only when actor or total structure
    # uniquely identifies it; duplicates remain fail-closed.
    for original_idx, saved in enumerate(snapshot.boxes):
        if proposed[original_idx] is not None:
            continue
        candidates = [
            (idx, values) for idx, values in candidate_sets[original_idx]
            if idx not in locked
        ]
        if not candidates:
            proposed[original_idx] = SnapshotResolution(
                original_idx, None, False, "unmatched"
            )
            continue

        same_actor = [
            idx for idx, (speaker, _texts) in candidates
            if speaker == saved.speaker
        ]
        if len(same_actor) == 1:
            proposed[original_idx] = SnapshotResolution(
                original_idx, same_actor[0], True, "unique actor/structure"
            )
        elif len(candidates) == 1:
            proposed[original_idx] = SnapshotResolution(
                original_idx, candidates[0][0], True, "unique structure"
            )
        else:
            proposed[original_idx] = SnapshotResolution(
                original_idx, None, False, "ambiguous structure"
            )

    resolved = [
        item if item is not None else SnapshotResolution(i, None, False, "unmatched")
        for i, item in enumerate(proposed)
    ]

    # A pair of original boxes must never silently claim the same current box.
    owners: Dict[int, list[int]] = {}
    for i, item in enumerate(resolved):
        if item.restorable and item.current_index is not None:
            owners.setdefault(item.current_index, []).append(i)
    for current_idx, owner_indices in owners.items():
        if len(owner_indices) > 1:
            for owner_idx in owner_indices:
                item = resolved[owner_idx]
                resolved[owner_idx] = SnapshotResolution(
                    item.original_index, None, False, "ambiguous remap collision"
                )
    return tuple(resolved)

def original_for_current_index(snapshot: RawTextLoadSnapshot, document: Any,
                               current_index: int) -> Optional[RawTextBoxSnapshot]:
    """Return the unique original snapshot corresponding to a currently selected box."""
    matches = [
        item for item in resolve_raw_text_snapshot(snapshot, document)
        if item.restorable and item.current_index == current_index
    ]
    if len(matches) != 1:
        return None
    return snapshot.boxes[matches[0].original_index]


def build_restore_snapshot(current_snapshot: Any, original: RawTextBoxSnapshot) -> Any:
    """Create a current BoxSnapshot restoring only Actor + Dialogue.

    Kind, voice cue, and extra arguments remain sourced from the current box.
    raw_breaks contains raw segment payloads (not merely separators), so it must
    come from the original snapshot together with seg_texts.
    """
    from core.story_ast import BoxSnapshot

    seg_texts = list(original.seg_texts)
    if len(seg_texts) != len(getattr(current_snapshot, "seg_texts", ())):
        raise ValueError("Dialogue Box segment structure changed; restore is not safe")
    return BoxSnapshot(
        speaker=original.speaker,
        voice_cue=current_snapshot.voice_cue,
        kind=current_snapshot.kind,
        seg_texts=seg_texts,
        raw_breaks=list(original.raw_breaks) if original.raw_breaks else None,
        extra_args=[list(values) for values in current_snapshot.extra_args]
        if current_snapshot.extra_args is not None else None,
    )


__all__ = [
    "DialogueBoxIdentity", "RawTextBoxSnapshot", "RawTextLoadSnapshot",
    "SnapshotResolution", "capture_raw_text_snapshot", "resolve_raw_text_snapshot",
    "original_for_current_index", "build_restore_snapshot",
    "format_snapshot_clean_text",
    "register_raw_text_transform", "unregister_raw_text_transform", "transform_raw_text",
]
