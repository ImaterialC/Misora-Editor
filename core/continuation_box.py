#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.continuation_box - Pure-Python experimental continuation box helpers (PA-04).

Contract Lock: Issue #38 (#issuecomment-7556953059), tagged EXPERIMENTAL.
Dependencies: Python standard library + core.story_ast only.
"""
from __future__ import annotations

import hashlib
import json
import time
from functools import wraps
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from core.story_ast import (
    DEFAULT_BREAKER_IDS,
    DEFAULT_TEXT_CMDS,
    Record,
    StoryDocument,
    _allocate_record_uid,
)
from core.text_encoding import write_atomic_encoded

# Nearby ADV control-flow commands that elevate runtime freeze / desync risk
# when inserting a continuation dialogue box adjacent to them.
CONTINUATION_HAZARD_CMDS: Dict[int, Tuple[str, str]] = {
    91: ("choice", "choice (#91) — branching choice menu adjacent to this box"),
    92: ("choice_jump", "choice_jump (#92) — choice branch jump adjacent to this box"),
    122: ("flag_jump", "flag_jump (#122) — conditional flag jump adjacent to this box"),
    14: ("movie", "movie (#14) — cutscene movie playback adjacent to this box"),
    80: ("window_visible", "window_visible (#80) — dialogue window visibility toggle adjacent to this box"),
    125: ("end", "end (#125) — script termination adjacent to this box"),
}

_PA04_CONTINUATION_ATTR = "_pa04_continuation"
_PA04_OWNER_UID_ATTR = "_pa04_owner_uid"
ARTIFICIAL_BOX_REGISTRY_SCHEMA = 1
MAX_ARTIFICIAL_BOX_REGISTRY_ENTRIES = 500


def is_continuation_record(record: Any) -> bool:
    """Return True if *record* is an ephemeral PA-04 synthetic continuation record."""
    return bool(getattr(record, _PA04_CONTINUATION_ATTR, False))


def is_artificial_box(doc: Any, box_idx: int) -> bool:
    """Return True iff *box_idx* is a valid StoryDocument box whose segments are all PA-04 continuation records."""
    if not isinstance(doc, StoryDocument) or not doc.boxes:
        return False
    if isinstance(box_idx, bool) or not isinstance(box_idx, int):
        return False
    if not (0 <= box_idx < len(doc.boxes)):
        return False
    segs = doc.boxes[box_idx].segs
    return bool(segs) and all(is_continuation_record(s.record) for s in segs)


def scan_continuation_hazards(doc: Any, source_box_idx: int) -> Tuple[str, ...]:
    """Scan active records immediately surrounding *source_box_idx* for ADV control-flow hazards.

    The scan covers all active (non-tombstoned) records from immediately after the
    preceding dialogue box up to immediately before the following dialogue box,
    including any interstitial records inside a multi-segment source box. Distant
    records separated by other dialogue boxes are excluded to avoid false positives.
    """
    if not isinstance(doc, StoryDocument) or not doc.boxes:
        return ()
    if isinstance(source_box_idx, bool) or not isinstance(source_box_idx, int):
        return ()
    if not (0 <= source_box_idx < len(doc.boxes)):
        return ()

    if source_box_idx > 0:
        _, prev_end, _ = doc._get_box_record_span(doc.boxes[source_box_idx - 1])
        scan_start = max(0, prev_end + 1)
    else:
        scan_start = 0

    if source_box_idx + 1 < len(doc.boxes):
        next_start, _, _ = doc._get_box_record_span(doc.boxes[source_box_idx + 1])
        scan_end = min(len(doc.records), max(scan_start, next_start))
    else:
        scan_end = len(doc.records)

    hazards: List[str] = []
    seen_ids: set[int] = set()
    removed = doc.removed_records
    for rec in doc.records[scan_start:scan_end]:
        if rec.uid in removed:
            continue
        info = CONTINUATION_HAZARD_CMDS.get(rec.cmd_id)
        if info is not None and rec.cmd_id not in seen_ids:
            seen_ids.add(rec.cmd_id)
            hazards.append(info[1])
    return tuple(hazards)


def _atomic_structure(change):
    """Restore live objects, including aliases held by undo/UI, on rebuild failure."""
    @wraps(change)
    def guarded(doc, *args, **kwargs):
        if not isinstance(doc, StoryDocument):
            return change(doc, *args, **kwargs)
        state = vars(doc).copy()
        records, boxes, removed = list(doc.records), list(doc.boxes), set(doc.removed_records)
        before = [(r, vars(r).copy(), list(r.args)) for r in records]
        try:
            return change(doc, *args, **kwargs)
        except BaseException:
            for rec, attrs, values in before:
                vars(rec).clear()
                vars(rec).update(attrs)
                rec.args[:] = values
            vars(doc).clear()
            vars(doc).update(state)
            doc.records[:] = records
            doc.boxes[:] = boxes
            doc.removed_records.clear()
            doc.removed_records.update(removed)
            raise
    return guarded


def _active_positions(doc):
    active = [r for r in doc.records if r.uid not in doc.removed_records]
    positions = {r.uid: i for i, r in enumerate(active)}
    if len(positions) != len(active):
        raise ValueError("Duplicate active record UID")
    return active, positions


def _staging_only(records):
    return all(r.cmd_id not in DEFAULT_BREAKER_IDS and r.cmd_name not in DEFAULT_TEXT_CMDS
               and r.cmd_id not in CONTINUATION_HAZARD_CMDS for r in records)


def _continuation_lead(active, positions, parent, rec):
    """Allow staging before the synthetic tap, never another boundary or dialogue."""
    end = parent.segs[-1].record
    start = positions.get(end.uid)
    pos = positions.get(rec.uid)
    if (start is None or pos is None or start + 2 > pos
            or active[start] is not end or active[pos] is not rec):
        return None
    lead = active[pos - 1]
    if lead.cmd_id != 10 or lead.args or not _staging_only(active[start + 1:pos - 1]):
        return None
    return lead


def _verified_roots(doc):
    """An adjacent matching speaker is not evidence of parentage."""
    active, positions = _active_positions(doc)
    detached = set()
    next_box = {a.uid: b.uid for a, b in zip(doc.boxes, doc.boxes[1:])}
    for i, record in enumerate(active):
        parent_uid = getattr(record, "_pa04_parent_uid", None)
        if parent_uid is not None and next_box.get(parent_uid) != record.uid:
            detached.add(parent_uid)
        owner = getattr(record, _PA04_OWNER_UID_ATTR, None)
        if owner is None:
            continue
        # A transferred trailing tap can follow staging left by a deleted child.
        pos = positions.get(owner)
        if record.cmd_id != 10 or record.args or pos is None:
            detached.add(owner)
        elif i != pos - 1 and (i <= pos or not _staging_only(active[pos + 1:i])):
            detached.add(owner)
    roots = {}
    for idx, box in enumerate(doc.boxes):
        if not any(is_continuation_record(s.record) for s in box.segs):
            roots[idx] = idx
            continue
        if not idx or len(box.segs) != 1:
            continue
        rec = box.segs[0].record
        parent = doc.boxes[idx - 1]
        if (idx - 1 not in roots or rec.uid in detached
                or getattr(rec, "_pa04_parent_uid", None) != parent.uid):
            continue
        lead = _continuation_lead(active, positions, parent, rec)
        if lead is not None and getattr(lead, _PA04_OWNER_UID_ATTR, None) == rec.uid:
            roots[idx] = roots[idx - 1]
    return roots


@_atomic_structure
def insert_continuation_box(
    doc: StoryDocument,
    source_box_idx: int,
    *,
    is_box0: bool = False,
) -> int:
    """Insert a clean 1-segment continuation dialogue box immediately after *source_box_idx*.

    Invariants:
    - Rejects invalid/empty *doc*, Box 0 (*is_box0=True* or *source_box_idx < 0*),
      out-of-range *source_box_idx*, and *target_idx <= 0*.
    - Anchors strictly at ``_get_box_record_span(source_box)[1] + 1`` (immediately
      after Box X's last segment record, BEFORE any intervening staging, voice, or
      control-flow records — never delegates to ``StoryDocument.insert_box``).
    - Strips audio/lip-sync cues (never clones ``cmd_id`` 12 or 9; ``voice_cue == ""``).
    - Emits 1 clean segment with blank ``""`` initial text (``DEF-01`` serializes
      ``""`` as ``" "`` in ``to_binary()`` and ``\\e`` in v2), preserving extra
      arguments sliced strictly by the source record's command kind (never leaking
      source dialogue text when a blank-speaker ``print`` routes to ``tag`` #35).
    - Preserves ``cmd_id`` 35 (``tag``) and Box 0 ``cmd_id`` 32 (``cmd_32``) per ``DEF-02``.
    - Maintains single ``touch#10`` separation locally without scanning or mutating
      unrelated ``touch#10`` records/UIDs elsewhere in ``doc.records``, respecting
      ``removed_records`` tombstones and adding a trailing ``touch#10`` before
      an unseparated ``end#125`` or merge-risk text command.
    - Returns the inserted box index (``source_box_idx + 1``).
    """
    if not isinstance(doc, StoryDocument) or not doc.boxes:
        raise ValueError("Cannot insert continuation box into an invalid or empty StoryDocument.")
    if is_box0:
        raise ValueError("Cannot insert continuation box from Meta (Box 0).")
    if isinstance(source_box_idx, bool) or not isinstance(source_box_idx, int):
        raise ValueError(f"source_box_idx must be an integer, got {type(source_box_idx).__name__}.")
    if source_box_idx < 0:
        raise ValueError(f"Cannot insert continuation box from Box 0 or negative index ({source_box_idx}).")
    if source_box_idx >= len(doc.boxes):
        raise IndexError(f"source_box_idx {source_box_idx} out of range (0..{len(doc.boxes) - 1}).")

    target_idx = source_box_idx + 1
    if target_idx <= 0:
        raise ValueError(f"Continuation box target index must be > 0, got {target_idx}.")

    source_box = doc.boxes[source_box_idx]
    if not source_box.segs:
        raise ValueError(f"Source box #{source_box_idx + 1} has no segments.")

    uid_to_idx = {r.uid: i for i, r in enumerate(doc.records)}
    removed = doc.removed_records
    for seg in source_box.segs:
        s_uid = seg.record.uid
        if s_uid in removed or s_uid not in uid_to_idx:
            raise ValueError("Cannot insert continuation box from records not actively owned by this document.")

    _, end_idx, _ = doc._get_box_record_span(source_box)
    if not (0 <= end_idx < len(doc.records)):
        raise ValueError(f"Invalid source box span end index: {end_idx}.")
    anchor = end_idx + 1

    # Slice extra arguments strictly by source record command type so a blank-speaker
    # `print` record routed to narration (`tag` #35) never leaks dialogue text into extras.
    roots = _verified_roots(doc)
    if (source_box_idx not in roots
            or (target_idx < len(doc.boxes) and target_idx not in roots)):
        raise ValueError("Unverified continuation parent")
    first_rec = source_box.segs[0].record
    source_extra_args = (
        list(first_rec.args[2:])
        if first_rec.cmd_name == "print"
        else list(first_rec.args[1:])
    )

    # Allocate permanent IDs only once the rebuilt structure has been verified.
    old_count = len(doc.boxes)
    temporary = min(0, min(uid_to_idx), min(removed, default=0)) - 1
    is_spoken = (source_box.kind == "print" and source_box.speaker != "")
    if is_spoken:
        new_cmd_name = "print"
        new_speaker = source_box.speaker
        new_rec = Record(
            cmd_id=6,
            cmd_name="print",
            args=[new_speaker, ""] + source_extra_args,
            category=first_rec.category,
            uid=temporary,
        )
    else:
        new_cmd_name = "tag"
        new_speaker = ""
        new_rec = Record(
            cmd_id=35,
            cmd_name="tag",
            args=[""] + source_extra_args,
            category=first_rec.category,
            uid=temporary,
        )

    # Mark ephemerally in memory so Tier-1 RawTextLoadSnapshot always fails closed
    # on synthetic continuation boxes even if another box's structure changes.
    setattr(new_rec, _PA04_CONTINUATION_ATTR, True)
    new_rec._pa04_parent_uid = source_box.uid

    # Localized boundary analysis after `end_idx` (skipping tombstoned removed_records):
    # - Always emit a single leading `touch#10` before `new_rec` (separates source box
    #   from `new_rec` and resets any interleaved `vo_*` state in `_rebuild_boxes()`).
    # - Never emit a duplicate trailing `touch#10` if an active breaker already follows.
    # - Emit a trailing `touch#10` ONLY when immediately followed by `end#125` (so the
    #   player can read the continuation box before script termination) OR when the next
    #   unbroken active text record would otherwise merge with `new_rec`.
    first_active_after: Optional[Record] = None
    next_breaker: Optional[Record] = None
    next_unbroken_text: Optional[Record] = None
    for rec in doc.records[anchor:]:
        if rec.uid in removed:
            continue
        if first_active_after is None:
            first_active_after = rec
        if rec.cmd_id in DEFAULT_BREAKER_IDS:
            next_breaker = rec
            break
        if rec.cmd_name in DEFAULT_TEXT_CMDS:
            next_unbroken_text = rec
            break

    need_trailing_breaker = False
    if first_active_after is not None and first_active_after.cmd_id == 125:
        need_trailing_breaker = True
    elif next_unbroken_text is not None:
        nxt_kind = next_unbroken_text.cmd_name
        nxt_sp = (
            next_unbroken_text.args[0]
            if nxt_kind == "print" and len(next_unbroken_text.args) >= 2
            else ""
        )
        if nxt_kind == new_cmd_name and nxt_sp == new_speaker:
            need_trailing_breaker = True

    leading_breaker = Record(cmd_id=10, cmd_name="touch", args=[], uid=temporary - 1)
    setattr(leading_breaker, _PA04_OWNER_UID_ATTR, new_rec.uid)
    insert_recs: List[Record] = [leading_breaker, new_rec]
    if need_trailing_breaker:
        trailing_breaker = Record(cmd_id=10, cmd_name="touch", args=[], uid=temporary - 2)
        setattr(trailing_breaker, _PA04_OWNER_UID_ATTR, new_rec.uid)
        insert_recs.append(trailing_breaker)
    elif (
        next_breaker is not None
        and next_breaker.cmd_id == 10
        and not next_breaker.args
        and getattr(next_breaker, _PA04_OWNER_UID_ATTR, None) is not None
    ):
        owner = next_breaker._pa04_owner_uid
        if owner == source_box.uid and is_continuation_record(first_rec):
            next_breaker._pa04_owner_uid = new_rec.uid
        elif (target_idx in roots and doc.boxes[target_idx].uid == owner
              and is_artificial_box(doc, target_idx)):
            doc.boxes[target_idx].segs[0].record._pa04_parent_uid = new_rec.uid
        else:
            raise ValueError("Unverified continuation breaker")

    doc.records[anchor:anchor] = insert_recs
    doc._rebuild_boxes()

    if (len(doc.boxes) != old_count + 1 or target_idx not in _verified_roots(doc)
            or doc.boxes[target_idx].segs[0].record is not new_rec):
        raise RuntimeError("Inserted continuation did not materialize at the expected position.")
    for rec in insert_recs:
        rec.uid = _allocate_record_uid()
        while rec.uid in uid_to_idx or rec.uid in removed:
            rec.uid = _allocate_record_uid()
    for rec in doc.records:
        if getattr(rec, _PA04_OWNER_UID_ATTR, None) == temporary:
            rec._pa04_owner_uid = new_rec.uid
        if getattr(rec, "_pa04_parent_uid", None) == temporary:
            rec._pa04_parent_uid = new_rec.uid
    return target_idx


@_atomic_structure
def delete_artificial_box(
    doc: StoryDocument,
    box_idx: int,
    *,
    is_box0: bool = False,
) -> int:
    """Delete an artificial (PA-04 inserted) dialogue box and its owned synthetic breakers.

    Original story boxes are strictly protected and always fail closed with ValueError.
    Returns the recommended next active box index (clamped to surviving boxes).
    """
    if not isinstance(doc, StoryDocument) or not doc.boxes:
        raise ValueError("Cannot delete an inserted box from an invalid or empty StoryDocument.")
    if is_box0:
        raise ValueError("Cannot delete Meta (Box 0).")
    if isinstance(box_idx, bool) or not isinstance(box_idx, int):
        raise ValueError(f"box_idx must be an integer, got {type(box_idx).__name__}.")
    if not (0 <= box_idx < len(doc.boxes)):
        raise IndexError(f"box_idx {box_idx} out of range (0..{len(doc.boxes) - 1}).")
    if not is_artificial_box(doc, box_idx):
        raise ValueError(f"Dialogue Box #{box_idx + 1} is an original story box and cannot be deleted.")

    old_box_count = len(doc.boxes)
    roots = _verified_roots(doc)
    if box_idx not in roots or (box_idx + 1 < old_box_count and box_idx + 1 not in roots):
        raise ValueError("Unverified continuation parent or leading breaker")
    target = doc.boxes[box_idx]
    parent = doc.boxes[box_idx - 1]
    active = [r for r in doc.records if r.uid not in doc.removed_records]
    pos = next(i for i, r in enumerate(active) if r is target.segs[0].record)
    remove = {target.uid, active[pos - 1].uid}
    for i, rec in enumerate(active):
        if getattr(rec, "_pa04_parent_uid", None) == target.uid:
            if box_idx + 1 not in roots or rec is not doc.boxes[box_idx + 1].segs[0].record:
                raise ValueError("Detached continuation child")
            rec._pa04_parent_uid = parent.uid
        if getattr(rec, _PA04_OWNER_UID_ATTR, None) != target.uid or i == pos - 1:
            continue
        # _verified_roots checked every owned tap. Only the trailing tap remains.
        if is_artificial_box(doc, box_idx - 1):
            rec._pa04_owner_uid = parent.uid
        else:
            remove.add(rec.uid)

    # Natural taps (including duplicates) never enter the removal set.
    doc.records = [r for r in doc.records if r.uid not in remove]
    doc.removed_records = doc.removed_records.intersection(r.uid for r in doc.records)
    doc._rebuild_boxes()

    if len(doc.boxes) != old_box_count - 1:
        raise RuntimeError(
            f"Artificial box deletion expected {old_box_count - 1} boxes, got {len(doc.boxes)}."
        )
    if not doc.boxes:
        return 0
    return max(0, min(box_idx - 1, len(doc.boxes) - 1))


def _canonical_arg_text(text: str, *, is_bundle: bool) -> str:
    """Normalize blank args identically to StoryDocument.to_binary() (DEF-01) when saving bundles."""
    if is_bundle and text == "":
        return " "
    return text


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()


def build_artificial_box_descriptors(
    doc: StoryDocument,
    *,
    is_bundle: bool = True,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Build fail-closed exact descriptors and owned synthetic breaker pointers for artificial boxes."""
    if not isinstance(doc, StoryDocument) or not doc.boxes:
        return [], []
    uid_to_idx = {r.uid: i for i, r in enumerate(doc.records)}
    removed = doc.removed_records
    descriptors: List[Dict[str, Any]] = []
    owner_uid_to_box_idx: Dict[int, int] = {}

    for b_idx, box in enumerate(doc.boxes):
        if not is_artificial_box(doc, b_idx) or len(box.segs) != 1:
            continue
        rec = box.segs[0].record
        rec_idx = uid_to_idx.get(rec.uid)
        if rec_idx is None or rec.uid in removed:
            continue
        if rec.cmd_name == "print" and len(rec.args) >= 2:
            speaker = _canonical_arg_text(rec.args[0], is_bundle=is_bundle)
            raw_text = _canonical_arg_text(rec.args[1], is_bundle=is_bundle)
            extras = [_canonical_arg_text(a, is_bundle=is_bundle) for a in rec.args[2:]]
            kind = "print"
        elif rec.cmd_name == "tag" and len(rec.args) >= 1:
            speaker = ""
            raw_text = _canonical_arg_text(rec.args[0], is_bundle=is_bundle)
            extras = [_canonical_arg_text(a, is_bundle=is_bundle) for a in rec.args[1:]]
            kind = "tag"
        else:
            continue
        descriptors.append({
            "box_idx": b_idx,
            **({"parent_box_idx": b_idx - 1} if b_idx and
               getattr(rec, "_pa04_parent_uid", None) == doc.boxes[b_idx - 1].uid
               else {"parent_unverified": True}),
            "record_idx": rec_idx,
            "kind": kind,
            "speaker": speaker,
            "text_sha256": _sha256_text(raw_text),
            "extra_args": extras,
        })
        owner_uid_to_box_idx[rec.uid] = b_idx

    synth_breakers: List[Dict[str, Any]] = []
    if owner_uid_to_box_idx:
        for r_idx, rec in enumerate(doc.records):
            if rec.uid in removed:
                continue
            if rec.cmd_id == 10 and not rec.args:
                owner_uid = getattr(rec, _PA04_OWNER_UID_ATTR, None)
                if owner_uid in owner_uid_to_box_idx:
                    synth_breakers.append({
                        "record_idx": r_idx,
                        "owner_box_idx": owner_uid_to_box_idx[owner_uid],
                    })

    return descriptors, synth_breakers


def _load_registry_payload(registry_path: Path) -> Dict[str, Any]:
    if not registry_path.is_file():
        return {"schema_version": ARTIFICIAL_BOX_REGISTRY_SCHEMA, "entries": {}}
    try:
        raw = registry_path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if (
            isinstance(data, dict)
            and data.get("schema_version") == ARTIFICIAL_BOX_REGISTRY_SCHEMA
            and isinstance(data.get("entries"), dict)
        ):
            return data
    except Exception:
        pass
    return {"schema_version": ARTIFICIAL_BOX_REGISTRY_SCHEMA, "entries": {}}


def save_artificial_box_registry_entry(
    registry_path: Path,
    file_sha256: str,
    doc: StoryDocument,
    *,
    source_path: str = "",
    is_bundle: bool = True,
) -> None:
    """Persist or clear artificial-box descriptors for a saved file keyed strictly by exact file SHA-256."""
    if not file_sha256 or not isinstance(file_sha256, str):
        return
    descriptors, synth_breakers = build_artificial_box_descriptors(doc, is_bundle=is_bundle)
    data = _load_registry_payload(registry_path)
    entries: Dict[str, Any] = data["entries"]

    if not descriptors:
        if file_sha256 not in entries:
            return
        entries.pop(file_sha256, None)
    else:
        entries[file_sha256] = {
            "source_path": str(source_path or ""),
            "is_bundle": bool(is_bundle),
            "updated_at": float(time.time()),
            "boxes": descriptors,
            "synth_breakers": synth_breakers,
        }
        if len(entries) > MAX_ARTIFICIAL_BOX_REGISTRY_ENTRIES:
            ordered = sorted(
                entries.items(),
                key=lambda kv: float(kv[1].get("updated_at", 0.0)) if isinstance(kv[1], dict) else 0.0,
            )
            excess = len(ordered) - MAX_ARTIFICIAL_BOX_REGISTRY_ENTRIES
            for old_key, _ in ordered[:excess]:
                entries.pop(old_key, None)

    registry_path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    write_atomic_encoded(registry_path, serialized, encoding="utf-8", has_bom=False, newline="\n")


def restore_artificial_box_tags(
    registry_path: Path,
    file_sha256: str,
    doc: StoryDocument,
    *,
    is_bundle: Optional[bool] = None,
) -> int:
    """Re-tag artificial boxes ONLY on exact file SHA-256 and 100% descriptor match (fail-closed)."""
    if not isinstance(doc, StoryDocument) or not doc.boxes or not file_sha256:
        return 0
    if not registry_path.is_file():
        return 0
    data = _load_registry_payload(registry_path)
    entry = data["entries"].get(file_sha256)
    if not isinstance(entry, dict):
        return 0
    raw_boxes = entry.get("boxes")
    raw_breakers = entry.get("synth_breakers", [])
    if not isinstance(raw_boxes, list) or not raw_boxes or not isinstance(raw_breakers, list):
        return 0
    entry_is_bundle = bool(entry.get("is_bundle", True)) if is_bundle is None else bool(is_bundle)
    if is_bundle is not None and "is_bundle" in entry and bool(entry["is_bundle"]) != entry_is_bundle:
        return 0

    removed = doc.removed_records
    verified_box_records: Dict[int, Record] = {}
    seen_rec_indices: set[int] = set()

    parents = {}
    legacy = set()
    for desc in raw_boxes:
        if not isinstance(desc, dict):
            return 0
        b_idx = desc.get("box_idx")
        r_idx = desc.get("record_idx")
        kind = desc.get("kind")
        speaker = desc.get("speaker")
        text_sha = desc.get("text_sha256")
        extras = desc.get("extra_args")
        if (
            isinstance(b_idx, bool) or not isinstance(b_idx, int)
            or isinstance(r_idx, bool) or not isinstance(r_idx, int)
            or kind not in ("print", "tag")
            or not isinstance(speaker, str)
            or not isinstance(text_sha, str)
            or not isinstance(extras, list)
            or not all(isinstance(x, str) for x in extras)
        ):
            return 0
        if not (0 <= b_idx < len(doc.boxes)) or not (0 <= r_idx < len(doc.records)):
            return 0
        if b_idx in verified_box_records or r_idx in seen_rec_indices:
            return 0
        box = doc.boxes[b_idx]
        if len(box.segs) != 1 or box.voice_cue != "" or box.kind != kind:
            return 0
        rec = doc.records[r_idx]
        if rec is not box.segs[0].record or rec.uid in removed:
            return 0
        if kind == "print":
            if len(rec.args) < 2:
                return 0
            actual_sp = _canonical_arg_text(rec.args[0], is_bundle=entry_is_bundle)
            actual_tx = _canonical_arg_text(rec.args[1], is_bundle=entry_is_bundle)
            actual_extras = [_canonical_arg_text(a, is_bundle=entry_is_bundle) for a in rec.args[2:]]
        else:
            if len(rec.args) < 1:
                return 0
            actual_sp = ""
            actual_tx = _canonical_arg_text(rec.args[0], is_bundle=entry_is_bundle)
            actual_extras = [_canonical_arg_text(a, is_bundle=entry_is_bundle) for a in rec.args[1:]]
        if actual_sp != speaker or _sha256_text(actual_tx) != text_sha or actual_extras != extras:
            return 0
        if "parent_box_idx" in desc:
            parent_idx = desc["parent_box_idx"]
            if type(parent_idx) is not int or not b_idx or parent_idx != b_idx - 1:
                return 0
            parents[b_idx] = doc.boxes[parent_idx].uid
        elif b_idx and "parent_unverified" not in desc:
            legacy.add(b_idx)
        verified_box_records[b_idx] = rec
        seen_rec_indices.add(r_idx)

    verified_breakers: List[Tuple[Record, int]] = []
    seen_breaker_indices: set[int] = set()
    for br in raw_breakers:
        if not isinstance(br, dict):
            return 0
        br_idx = br.get("record_idx")
        owner_b_idx = br.get("owner_box_idx")
        if (
            isinstance(br_idx, bool) or not isinstance(br_idx, int)
            or isinstance(owner_b_idx, bool) or not isinstance(owner_b_idx, int)
        ):
            return 0
        if not (0 <= br_idx < len(doc.records)) or owner_b_idx not in verified_box_records:
            return 0
        if br_idx in seen_rec_indices or br_idx in seen_breaker_indices:
            return 0
        br_rec = doc.records[br_idx]
        if br_rec.uid in removed or br_rec.cmd_id != 10 or br_rec.args:
            return 0
        verified_breakers.append((br_rec, verified_box_records[owner_b_idx].uid))
        seen_breaker_indices.add(br_idx)

    # Pre-1.6.10 descriptors have no parent field. Only infer the previous
    # box from the exact registry's own leading tap and a compatible span.
    if legacy:
        active, positions = _active_positions(doc)
        owners = {br.uid: uid for br, uid in verified_breakers}
        for idx in sorted(legacy):
            parent, box = doc.boxes[idx - 1:idx + 1]
            if idx - 1 in verified_box_records and idx - 1 not in parents:
                continue
            if (parent.kind, parent.speaker) != (box.kind, box.speaker):
                continue
            rec = verified_box_records[idx]
            lead = _continuation_lead(active, positions, parent, rec)
            if lead is not None and owners.get(lead.uid) == rec.uid:
                parents[idx] = parent.uid

    for idx, rec in verified_box_records.items():
        if idx in parents:
            rec._pa04_parent_uid = parents[idx]
        else:
            vars(rec).pop("_pa04_parent_uid", None)
        setattr(rec, _PA04_CONTINUATION_ATTR, True)
    for br_rec, owner_uid in verified_breakers:
        setattr(br_rec, _PA04_OWNER_UID_ATTR, owner_uid)

    return len(verified_box_records)


def _normalize_merge_breaks(text: str, break_char: str) -> str:
    if not text:
        return ""
    out = text
    if break_char and break_char != "\n":
        out = out.replace(break_char, "\n")
    return out.replace("\r\n", "\n").replace("\r", "\n").replace("\\n", "\n")


@_atomic_structure
def merge_artificial_continuation_boxes(
    doc: StoryDocument,
    *,
    target_box_indices: Optional[Set[int]] = None,
    locked_box_indices: Optional[Set[int]] = None,
) -> Tuple[int, Set[int]]:
    """Merge verified PA-04 artificial continuation boxes back into their preceding box.

    Fail-closed: only boxes where ``is_artificial_box(doc, idx)`` is True are ever
    merged/deleted. Original story boxes are never deleted.

    Returns ``(merged_count, touched_parent_uids)``.
    """
    if not isinstance(doc, StoryDocument) or len(doc.boxes) < 2:
        return 0, set()

    from .word_wrap import _join_unwrap_lines, strip_carryover_tag_seam

    locked: Set[int] = set(locked_box_indices or ())

    # Pre-compute root original ancestor for each artificial chain so targeting
    # either a parent box or any of its continuations merges the chain cleanly.
    root_of = _verified_roots(doc)
    # A broken link vetoes its own chain, including the parent that deletion
    # would otherwise have to detach from the unverified child.
    blocked = {root_of[i - 1] for i in range(1, len(doc.boxes))
               if i not in root_of and i - 1 in root_of}

    targeted_roots: Optional[Set[int]] = None
    if target_box_indices is not None:
        targeted_roots = {
            root_of[i]
            for i in target_box_indices
            if isinstance(i, int) and not isinstance(i, bool) and i in root_of
        }

    merged_count = 0
    touched_parent_uids: Set[int] = set()
    brk = doc.break_char or "\n"

    for idx in range(len(doc.boxes) - 1, 0, -1):
        if idx not in root_of or root_of[idx] in blocked or not is_artificial_box(doc, idx):
            continue
        if targeted_roots is not None and root_of.get(idx) not in targeted_roots:
            continue
        if idx in locked or (idx - 1) in locked:
            continue

        cur = doc.boxes[idx]
        parent = doc.boxes[idx - 1]
        if len(cur.segs) != 1 or len(parent.segs) != 1:
            continue
        if parent.kind != cur.kind or parent.speaker != cur.speaker:
            continue

        parent_rec = parent.segs[0].record
        cur_rec = cur.segs[0].record
        if parent_rec.cmd_name == "print" and len(parent_rec.args) >= 2:
            parent_arg_idx = 1
        elif parent_rec.cmd_name == "tag" and len(parent_rec.args) >= 1:
            parent_arg_idx = 0
        else:
            continue

        if cur_rec.cmd_name == "print" and len(cur_rec.args) >= 2:
            cur_arg_idx = 1
        elif cur_rec.cmd_name == "tag" and len(cur_rec.args) >= 1:
            cur_arg_idx = 0
        else:
            continue

        parent_norm = _normalize_merge_breaks(parent_rec.args[parent_arg_idx], brk)
        cont_norm = _normalize_merge_breaks(cur_rec.args[cur_arg_idx], brk)
        left, right = strip_carryover_tag_seam(parent_norm, cont_norm)
        if not right.strip():
            merged_norm = left
        else:
            merged_norm = _join_unwrap_lines([left, right])
        merged_text = merged_norm.replace("\n", brk) if brk != "\n" else merged_norm
        parent_rec.args[parent_arg_idx] = merged_text
        delete_artificial_box(doc, idx)
        touched_parent_uids.discard(cur_rec.uid)
        touched_parent_uids.add(parent_rec.uid)
        merged_count += 1

    return merged_count, touched_parent_uids


__all__ = [
    "CONTINUATION_HAZARD_CMDS",
    "ARTIFICIAL_BOX_REGISTRY_SCHEMA",
    "MAX_ARTIFICIAL_BOX_REGISTRY_ENTRIES",
    "is_continuation_record",
    "is_artificial_box",
    "scan_continuation_hazards",
    "insert_continuation_box",
    "delete_artificial_box",
    "merge_artificial_continuation_boxes",
    "build_artificial_box_descriptors",
    "save_artificial_box_registry_entry",
    "restore_artificial_box_tags",
]
