#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.continuation_box - Pure-Python experimental continuation box helpers (PA-04).

Contract Lock: Issue #38 (#issuecomment-7556953059), tagged EXPERIMENTAL.
Dependencies: Python standard library + core.story_ast only.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from core.story_ast import (
    DEFAULT_BREAKER_IDS,
    DEFAULT_TEXT_CMDS,
    Record,
    StoryDocument,
)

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


def is_continuation_record(record: Any) -> bool:
    """Return True if *record* is an ephemeral PA-04 synthetic continuation record."""
    return bool(getattr(record, _PA04_CONTINUATION_ATTR, False))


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
    first_rec = source_box.segs[0].record
    source_extra_args = (
        list(first_rec.args[2:])
        if first_rec.cmd_name == "print"
        else list(first_rec.args[1:])
    )

    is_spoken = (source_box.kind == "print" and source_box.speaker != "")
    if is_spoken:
        new_cmd_name = "print"
        new_speaker = source_box.speaker
        new_rec = Record(
            cmd_id=6,
            cmd_name="print",
            args=[new_speaker, ""] + source_extra_args,
            category=first_rec.category,
        )
    else:
        new_cmd_name = "tag"
        new_speaker = ""
        new_rec = Record(
            cmd_id=35,
            cmd_name="tag",
            args=[""] + source_extra_args,
            category=first_rec.category,
        )

    # Mark ephemerally in memory so Tier-1 RawTextLoadSnapshot always fails closed
    # on synthetic continuation boxes even if another box's structure changes.
    setattr(new_rec, _PA04_CONTINUATION_ATTR, True)

    # Localized boundary analysis after `end_idx` (skipping tombstoned removed_records):
    # - Always emit a single leading `touch#10` before `new_rec` (separates source box
    #   from `new_rec` and resets any interleaved `vo_*` state in `_rebuild_boxes()`).
    # - Never emit a duplicate trailing `touch#10` if an active breaker already follows.
    # - Emit a trailing `touch#10` ONLY when immediately followed by `end#125` (so the
    #   player can read the continuation box before script termination) OR when the next
    #   unbroken active text record would otherwise merge with `new_rec`.
    first_active_after: Optional[Record] = None
    next_unbroken_text: Optional[Record] = None
    for rec in doc.records[anchor:]:
        if rec.uid in removed:
            continue
        if first_active_after is None:
            first_active_after = rec
        if rec.cmd_id in DEFAULT_BREAKER_IDS:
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

    leading_breaker = Record(cmd_id=10, cmd_name="touch", args=[])
    insert_recs: List[Record] = [leading_breaker, new_rec]
    if need_trailing_breaker:
        insert_recs.append(Record(cmd_id=10, cmd_name="touch", args=[]))

    doc.records[anchor:anchor] = insert_recs
    doc._rebuild_boxes()

    if not (0 < target_idx < len(doc.boxes)) or doc.boxes[target_idx].uid != new_rec.uid:
        resolved = next(
            (i for i, b in enumerate(doc.boxes) if b.uid == new_rec.uid),
            None,
        )
        if resolved is None or resolved <= 0:
            raise RuntimeError("Inserted continuation box did not materialize at a valid index > 0.")
        target_idx = resolved

    return target_idx


__all__ = [
    "CONTINUATION_HAZARD_CMDS",
    "is_continuation_record",
    "scan_continuation_hazards",
    "insert_continuation_box",
]
