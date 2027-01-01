"""Dialogue measurement and automatic word wrapping."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from core.word_wrap import repair_adv_separator
from ui.legacy_seam import legacy_host as host


def _get_word_wrap_params(self) -> Tuple[Callable[[str], int], int]:
    """Return (measure_fn, constant_54d_safe_width) calibrated to Nunito Bold 54d."""
    f = self._get_dialogue_measure_font()
    safe_w = self._get_54d_reference_safe_w()
    return f.measure, safe_w


def apply_auto_word_wrap(
    self,
    scope: str = "all",
    reflow_existing_breaks: bool = False,
    *,
    allow_tier2_tolerance: bool = False,
    auto_insert_boxes: bool = False,
) -> Dict[str, int]:
    """Apply lossless active-font Auto Word Wrap with optional Tier-2 tolerance and auto-insert spillover."""
    stats = {
        "wrapped": 0,
        "skipped_locked": 0,
        "still_over_3": 0,
        "total_targets": 0,
        "inserted_boxes": 0,
        "skipped_tolerance": 0,
        "skipped_multiseg_split": 0,
    }
    doc = self.current_doc
    if not doc or not doc.boxes:
        self.show_toast("No story document loaded")
        return stats

    effective_auto_insert = bool(
        auto_insert_boxes and getattr(doc, "supports_structural_edits", True)
    )
    if effective_auto_insert:
        journal = getattr(self, "undo_journal", None)
        if journal is not None:
            j_lock = getattr(journal, "_lock", None)
            if j_lock is not None:
                with j_lock:
                    in_batch = int(getattr(journal, "_batch_depth", 0) or 0) > 0
            else:
                in_batch = int(getattr(journal, "_batch_depth", 0) or 0) > 0
            if in_batch:
                self.show_toast("Cannot auto-insert continuation boxes while an undo batch is active", is_error=True)
                return stats

    self._commit_widget_edit()
    self._flush_quick_edit_session()
    if effective_auto_insert and getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
        if hasattr(self, "_flush_continuous_card_edits"):
            self._flush_continuous_card_edits()

    total = len(doc.boxes)
    if scope == "current":
        if getattr(self, "is_box0_active", False):
            self.show_toast("Box 0 metadata cannot be word-wrapped.")
            return stats
        targets = [self.current_box_idx] if 0 <= self.current_box_idx < total else []
    elif scope == "selected":
        targets = sorted(i for i in getattr(self, "_selected_boxes", set()) if 0 <= i < total)
    else:
        targets = list(range(total))

    stats["total_targets"] = len(targets)
    if not targets:
        self.show_toast("No dialogue boxes selected for Auto Word Wrap.")
        return stats

    measure_fn, safe_w = self._get_word_wrap_params()
    tier_widths = self._get_tier_reference_widths()
    tol_w = tier_widths[59] if allow_tier2_tolerance else None

    has_state_snapshot = callable(getattr(doc, "snapshot_state", None)) and callable(
        getattr(doc, "restore_state", None)
    )
    old_doc_state: Any = None
    old_records: Optional[List[Any]] = None
    old_removed: Optional[Set[int]] = None
    old_locked_uids: Optional[Set[int]] = None
    old_jp_by_uid: Optional[Dict[int, str]] = None
    old_modified_boxes: Set[int] = set(getattr(self, "_modified_boxes", set()) or ())
    old_modified_uids: Optional[Set[int]] = None
    old_selected_boxes: Optional[Set[int]] = None
    box0_selected = False
    selected_uids: Set[int] = set()
    active_box_uid: Optional[int] = None
    old_box_idx = int(getattr(self, "current_box_idx", 0))
    old_is_box0 = bool(getattr(self, "is_box0_active", False))

    self._sync_modified_uids_from_indices()
    if not hasattr(self, "_modified_box_uids"):
        self._modified_box_uids = set()
    if not hasattr(self, "_selected_boxes") or not isinstance(self._selected_boxes, set):
        self._selected_boxes = set()
    if has_state_snapshot:
        old_doc_state = doc.snapshot_state()
    else:
        old_records = host.copy.deepcopy(doc.records)
        old_removed = set(doc.removed_records)
    old_modified_uids = set(self._modified_box_uids)
    old_selected_boxes = set(self._selected_boxes)

    if effective_auto_insert:
        old_locked_uids = set(getattr(self, "_locked_box_uids", set()) or ())
        old_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}) or ())
        box0_selected = (-1 in old_selected_boxes)
        selected_uids = {
            host._get_box_uid(doc.boxes[i])
            for i in old_selected_boxes
            if isinstance(i, int) and 0 <= i < len(doc.boxes) and host._get_box_uid(doc.boxes[i]) is not None
        }
        if not old_is_box0 and 0 <= old_box_idx < len(doc.boxes):
            active_box_uid = host._get_box_uid(doc.boxes[old_box_idx])

    def _restore_wrap_snapshot() -> None:
        if has_state_snapshot:
            doc.restore_state(old_doc_state)
        elif old_records is not None and old_removed is not None:
            doc.records = old_records
            doc.removed_records = old_removed
            doc._rebuild_boxes()
        if hasattr(self, "_modified_boxes"):
            self._modified_boxes = set(old_modified_boxes)
        if old_modified_uids is not None:
            self._modified_box_uids = set(old_modified_uids)
        if old_selected_boxes is not None:
            self._selected_boxes = set(old_selected_boxes)
        self._resync_box_indices_from_uids()

    wrapped_count = 0
    skipped_locked = 0
    still_over_3 = 0
    inserted_boxes = 0
    skipped_tolerance = 0
    skipped_multiseg_split = 0
    pending_deltas: List[host.BoxEditDelta] = []
    iter_targets = list(reversed(targets)) if effective_auto_insert else targets

    try:
        for b_idx in iter_targets:
            if not (0 <= b_idx < len(doc.boxes)):
                continue
            if self.is_box_locked(b_idx):
                skipped_locked += 1
                continue

            box = doc.boxes[b_idx]
            b_uid = host._get_box_uid(box)
            old_sp = box.speaker
            old_tx = box.clean_text

            if len(box.segs) > 1:
                if tol_w is not None:
                    combined_check = host.wrap_text(
                        old_tx,
                        measure_fn,
                        safe_w,
                        reflow_existing_breaks=reflow_existing_breaks,
                        tolerance_max_width_px=tol_w,
                        max_lines=host.DIALOGUE_MAX_LINES,
                    )
                    if combined_check.skipped_tolerance and not combined_check.changed:
                        skipped_tolerance += 1
                        continue
                old_segs = [host.game_to_xuat(s.text) for s in box.segs]
                new_segs = [
                    host.wrap_text(
                        seg_tx,
                        measure_fn,
                        safe_w,
                        reflow_existing_breaks=reflow_existing_breaks,
                        max_lines=host.DIALOGUE_MAX_LINES,
                    ).wrapped_text
                    if seg_tx
                    else ""
                    for seg_tx in old_segs
                ]
                if new_segs != old_segs:
                    joined_tx = "".join(new_segs)
                    doc.inject_box(b_idx, old_sp, joined_tx, seg_texts=new_segs)
                    refreshed_box = doc.boxes[b_idx]
                    committed_tx = refreshed_box.clean_text
                    committed_new_segs = [host.game_to_xuat(s.text) for s in refreshed_box.segs]
                    pending_deltas.append(
                        host.BoxEditDelta(
                            box_index=b_idx,
                            old_speaker=old_sp,
                            new_speaker=old_sp,
                            old_text=old_tx,
                            new_text=committed_tx,
                            file_path=str(self.current_file_path or ""),
                            box_uid=b_uid,
                            source="word_wrap",
                            old_seg_texts=old_segs,
                            new_seg_texts=committed_new_segs,
                        )
                    )
                    self._modified_boxes.add(b_idx)
                    self._track_modified_box_uid(b_idx)
                    if b_uid is not None and hasattr(self, "_modified_box_uids"):
                        self._modified_box_uids.add(b_uid)
                    wrapped_count += 1
            else:
                res = host.wrap_text(
                    old_tx,
                    measure_fn,
                    safe_w,
                    reflow_existing_breaks=reflow_existing_breaks,
                    tolerance_max_width_px=tol_w,
                    max_lines=host.DIALOGUE_MAX_LINES,
                )
                if res.skipped_tolerance and not res.changed:
                    skipped_tolerance += 1
                    continue
                chunks = (
                    host.split_wrapped_lines_into_boxes(res.wrapped_text, max_lines=host.DIALOGUE_MAX_LINES)
                    if (effective_auto_insert and res.new_lines > host.DIALOGUE_MAX_LINES)
                    else [res.wrapped_text]
                )
                if len(chunks) > 1:
                    doc.inject_box(b_idx, old_sp, chunks[0])
                    self._modified_boxes.add(b_idx)
                    self._track_modified_box_uid(b_idx)
                    if b_uid is not None and hasattr(self, "_modified_box_uids"):
                        self._modified_box_uids.add(b_uid)
                    prev_idx = b_idx
                    for chunk_tx in chunks[1:]:
                        ins_idx = host.insert_continuation_box(doc, prev_idx)
                        ins_box = doc.boxes[ins_idx]
                        doc.inject_box(ins_idx, ins_box.speaker, chunk_tx)
                        ins_uid = host._get_box_uid(doc.boxes[ins_idx])
                        if ins_uid is not None and hasattr(self, "_modified_box_uids"):
                            self._modified_box_uids.add(ins_uid)
                        prev_idx = ins_idx
                        inserted_boxes += 1
                    wrapped_count += 1
                elif res.changed:
                    doc.inject_box(b_idx, old_sp, res.wrapped_text)
                    refreshed_box = doc.boxes[b_idx]
                    committed_tx = refreshed_box.clean_text
                    pending_deltas.append(
                        host.BoxEditDelta(
                            box_index=b_idx,
                            old_speaker=old_sp,
                            new_speaker=old_sp,
                            old_text=old_tx,
                            new_text=committed_tx,
                            file_path=str(self.current_file_path or ""),
                            box_uid=b_uid,
                            source="word_wrap",
                            old_seg_texts=None,
                            new_seg_texts=None,
                        )
                    )
                    self._modified_boxes.add(b_idx)
                    self._track_modified_box_uid(b_idx)
                    if b_uid is not None and hasattr(self, "_modified_box_uids"):
                        self._modified_box_uids.add(b_uid)
                    wrapped_count += 1

            if self._measure_dialogue_metrics(doc.boxes[b_idx].clean_text)["has_line_overflow"]:
                still_over_3 += 1
                if effective_auto_insert and len(doc.boxes[b_idx].segs) > 1:
                    skipped_multiseg_split += 1
    except Exception as exc:
        _restore_wrap_snapshot()
        if getattr(self, "logger", None):
            self.logger.error("WordWrap", f"Auto Word Wrap failed: {exc}")
        self.show_toast(f"Auto Word Wrap failed: {exc}", is_error=True)
        return stats

    if inserted_boxes > 0 and old_records is not None and old_removed is not None:
        new_box_idx = old_box_idx
        if active_box_uid is not None:
            resolved = next(
                (i for i, b in enumerate(doc.boxes) if host._get_box_uid(b) == active_box_uid),
                None,
            )
            if resolved is not None:
                new_box_idx = resolved
        delta = host.DocumentRecordsDelta(
            file_path=str(self.current_file_path or ""),
            old_records=old_records,
            new_records=host.copy.deepcopy(doc.records),
            old_removed_records=old_removed,
            new_removed_records=set(doc.removed_records),
            old_box_idx=old_box_idx,
            new_box_idx=new_box_idx,
            old_is_box0=old_is_box0,
            new_is_box0=old_is_box0,
            old_locked_uids=old_locked_uids or set(),
            new_locked_uids=set(old_locked_uids or ()),
            old_jp_by_uid=old_jp_by_uid or {},
            new_jp_by_uid=dict(old_jp_by_uid or {}),
            old_modified_uids=old_modified_uids,
            new_modified_uids=set(self._modified_box_uids),
        )
        prev_owners = dict(getattr(self, "_widget_owners", {}) or {})
        try:
            self._clear_widget_owners()
            self.undo_journal.record(delta, label="Auto Word Wrap (+Insert Boxes)")
        except Exception as exc:
            doc.records = old_records
            doc.removed_records = old_removed
            doc._rebuild_boxes()
            if old_modified_uids is not None:
                self._modified_box_uids = old_modified_uids
            if old_selected_boxes is not None:
                self._selected_boxes = old_selected_boxes
            self._widget_owners = dict(prev_owners)
            self._resync_box_indices_from_uids()
            if getattr(self, "logger", None):
                self.logger.error("WordWrap", f"Failed to record Auto Word Wrap undo delta: {exc}")
            self.show_toast(f"Failed to record Auto Word Wrap undo state: {exc}", is_error=True)
            return stats

        remapped_sel = {
            i for i, b in enumerate(doc.boxes)
            if host._get_box_uid(b) in selected_uids
        }
        if box0_selected and doc.has_metadata():
            remapped_sel.add(-1)
        self._selected_boxes = remapped_sel
        self._reset_as_selection_anchor()
        self.current_box_idx = max(0, min(new_box_idx, len(doc.boxes) - 1))
        if self.current_file_path and hasattr(self, "open_documents"):
            open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else host.Path(self.current_file_path).resolve()
            if open_k and open_k in self.open_documents:
                self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
                self.open_documents[open_k]["selected_boxes"] = set(self._selected_boxes)
        self._resync_box_indices_from_uids()
    elif pending_deltas:
        try:
            with self.undo_journal.batch(
                "Auto Word Wrap",
                file_path=str(self.current_file_path or ""),
            ):
                for b_delta in pending_deltas:
                    self.undo_journal.record(b_delta)
        except Exception as exc:
            _restore_wrap_snapshot()
            if getattr(self, "logger", None):
                self.logger.error("WordWrap", f"Failed to record Auto Word Wrap undo delta: {exc}")
            self.show_toast(f"Failed to record Auto Word Wrap undo state: {exc}", is_error=True)
            return stats

    if wrapped_count > 0 or inserted_boxes > 0:
        self._mark_document_dirty(self.current_file_path)
        self._dirty_state_changed()
        self._update_views()
        if inserted_boxes > 0:
            dual = getattr(self, "_dual_view_controller", None)
            if dual is not None:
                dual.refresh_source()
                if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
                    sync_cards = getattr(dual, "_sync_pool_cards", None)
                    if callable(sync_cards):
                        sync_cards()
            self._sync_edit_menu_states()
        self._update_char_overflow_indicator()

    parts = [f"Wrapped {wrapped_count}"]
    if inserted_boxes > 0:
        parts.append(f"Inserted {inserted_boxes} continuation box(es)")
    if skipped_tolerance > 0:
        parts.append(f"Kept {skipped_tolerance} in Tier-2 tolerance")
    parts.append(f"Skipped {skipped_locked} locked")
    parts.append(f"{still_over_3} still >3 lines")
    summary = " | ".join(parts)
    self.show_toast(summary)
    if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
        self.lbl_status.config(text=summary)
    return {
        "wrapped": wrapped_count,
        "skipped_locked": skipped_locked,
        "still_over_3": still_over_3,
        "total_targets": len(targets),
        "inserted_boxes": inserted_boxes,
        "skipped_tolerance": skipped_tolerance,
        "skipped_multiseg_split": skipped_multiseg_split,
    }


def revert_auto_word_wrap(
    self,
    scope: str = "all",
    *,
    merge_continuations: bool = True,
    preserve_blank_paragraphs: bool = True,
) -> Dict[str, int]:
    """Deterministically unwrap soft breaks and optionally merge verified PA-04 continuation boxes."""
    stats = {
        "unwrapped": 0,
        "fixed_glued_boundaries": 0,
        "merged_boxes": 0,
        "skipped_locked": 0,
        "total_targets": 0,
    }
    doc = self.current_doc
    if not doc or not doc.boxes:
        self.show_toast("No story document loaded")
        return stats

    effective_merge = bool(
        merge_continuations and getattr(doc, "supports_structural_edits", True)
    )
    if effective_merge:
        journal = getattr(self, "undo_journal", None)
        if journal is not None:
            j_lock = getattr(journal, "_lock", None)
            if j_lock is not None:
                with j_lock:
                    in_batch = int(getattr(journal, "_batch_depth", 0) or 0) > 0
            else:
                in_batch = int(getattr(journal, "_batch_depth", 0) or 0) > 0
            if in_batch:
                self.show_toast(
                    "Cannot merge continuation boxes while an undo batch is active",
                    is_error=True,
                )
                return stats

    self._commit_widget_edit()
    self._flush_quick_edit_session()
    if effective_merge and getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
        if hasattr(self, "_flush_continuous_card_edits"):
            self._flush_continuous_card_edits()

    total = len(doc.boxes)
    if scope == "current":
        if getattr(self, "is_box0_active", False):
            self.show_toast("Box 0 metadata cannot be unwrapped.")
            return stats
        targets = [self.current_box_idx] if 0 <= self.current_box_idx < total else []
    elif scope == "selected":
        targets = sorted(i for i in getattr(self, "_selected_boxes", set()) if 0 <= i < total)
    else:
        targets = list(range(total))

    stats["total_targets"] = len(targets)
    if not targets:
        self.show_toast("No dialogue boxes selected for Revert Auto Word Wrap.")
        return stats

    has_state_snapshot = callable(getattr(doc, "snapshot_state", None)) and callable(
        getattr(doc, "restore_state", None)
    )
    old_doc_state: Any = None
    old_records: Optional[List[Any]] = None
    old_removed: Optional[Set[int]] = None

    self._sync_modified_uids_from_indices()
    if not hasattr(self, "_modified_box_uids"):
        self._modified_box_uids = set()
    if not hasattr(self, "_selected_boxes") or not isinstance(self._selected_boxes, set):
        self._selected_boxes = set()

    if has_state_snapshot:
        old_doc_state = doc.snapshot_state()
    # C5d: always capture explicit deep-copied records & removed_records when merging
    # (or when snapshot_state is unavailable) so DocumentRecordsDelta is always constructible.
    if effective_merge or not has_state_snapshot:
        old_records = host.copy.deepcopy(doc.records)
        old_removed = set(doc.removed_records)

    old_modified_boxes: Set[int] = set(getattr(self, "_modified_boxes", set()) or ())
    old_modified_uids: Set[int] = set(self._modified_box_uids)
    old_selected_boxes: Set[int] = set(self._selected_boxes)
    old_locked_uids: Set[int] = set(getattr(self, "_locked_box_uids", set()) or ())
    old_jp_by_uid: Dict[int, str] = dict(getattr(self, "_original_jp_by_uid", {}) or ())
    old_box_idx = int(getattr(self, "current_box_idx", 0))
    old_is_box0 = bool(getattr(self, "is_box0_active", False))
    box0_selected = (-1 in old_selected_boxes)
    selected_uids = {
        host._get_box_uid(doc.boxes[i])
        for i in old_selected_boxes
        if isinstance(i, int) and 0 <= i < len(doc.boxes) and host._get_box_uid(doc.boxes[i]) is not None
    }
    active_box_uid: Optional[int] = None
    active_fallback_uid: Optional[int] = None
    if not old_is_box0 and 0 <= old_box_idx < len(doc.boxes):
        active_box_uid = host._get_box_uid(doc.boxes[old_box_idx])
        cur_anc = old_box_idx
        while cur_anc > 0 and host.is_artificial_box(doc, cur_anc):
            cur_anc -= 1
        active_fallback_uid = host._get_box_uid(doc.boxes[cur_anc])

    pre_box_uids = {
        host._get_box_uid(b)
        for b in doc.boxes
        if host._get_box_uid(b) is not None
    }
    target_uids: Set[int] = {
        host._get_box_uid(doc.boxes[i])
        for i in targets
        if 0 <= i < len(doc.boxes) and host._get_box_uid(doc.boxes[i]) is not None
    }
    locked_indices: Set[int] = {i for i in range(len(doc.boxes)) if self.is_box_locked(i)}
    locked_uids_snapshot: Set[int] = {
        host._get_box_uid(doc.boxes[i])
        for i in locked_indices
        if 0 <= i < len(doc.boxes) and host._get_box_uid(doc.boxes[i]) is not None
    }

    def _restore_revert_snapshot() -> None:
        if has_state_snapshot:
            doc.restore_state(old_doc_state)
        elif old_records is not None and old_removed is not None:
            doc.records = old_records
            doc.removed_records = old_removed
            doc._rebuild_boxes()
        if hasattr(self, "_modified_boxes"):
            self._modified_boxes = set(old_modified_boxes)
        self._modified_box_uids = set(old_modified_uids)
        self._selected_boxes = set(old_selected_boxes)
        if hasattr(self, "_locked_box_uids"):
            self._locked_box_uids = set(old_locked_uids)
        if hasattr(self, "_original_jp_by_uid"):
            self._original_jp_by_uid = dict(old_jp_by_uid)
        self._resync_box_indices_from_uids()

    unwrapped_count = fixed_edges = 0
    merged_boxes = 0
    skipped_locked = 0
    pending_deltas: List[host.BoxEditDelta] = []
    touched_parent_uids: Set[int] = set()

    try:
        # Step 2: merge verified PA-04 continuation boxes first.
        if effective_merge:
            merged_boxes, touched_parent_uids = host.merge_artificial_continuation_boxes(
                doc,
                target_box_indices=set(targets) if scope != "all" else None,
                locked_box_indices=locked_indices,
            )
            target_uids |= touched_parent_uids
            for p_uid in touched_parent_uids:
                self._modified_box_uids.add(p_uid)

        # Step 3: re-resolve surviving target box indices by UID.
        surviving_targets = [
            i for i, b in enumerate(doc.boxes)
            if host._get_box_uid(b) in target_uids
        ]

        # Step 4: unwrap per-box / per-segment cleanly.
        for b_idx in surviving_targets:
            if not (0 <= b_idx < len(doc.boxes)):
                continue
            box = doc.boxes[b_idx]
            b_uid = host._get_box_uid(box)
            is_locked_box = (
                (b_uid in locked_uids_snapshot)
                if (merged_boxes > 0 and b_uid is not None)
                else self.is_box_locked(b_idx)
            )
            if is_locked_box:
                skipped_locked += 1
                continue
            old_sp = box.speaker
            old_tx = box.clean_text

            if len(box.segs) > 1:
                old_segs = [
                    host.game_to_xuat(seg.record.args[1 if seg.record.cmd_name == "print" else 0])
                    for seg in box.segs
                ]
                new_segs = [
                    host.unwrap_text(
                        seg_tx,
                        break_char="\n",
                        preserve_blank_paragraphs=preserve_blank_paragraphs,
                    ).unwrapped_text
                    if seg_tx
                    else ""
                    for seg_tx in old_segs
                ]
                for k in range(len(new_segs) - 1):
                    pair = new_segs[k], new_segs[k + 1]
                    repaired = repair_adv_separator(*pair)
                    if repaired != pair:
                        new_segs[k], new_segs[k + 1] = repaired
                        fixed_edges += 1
                if new_segs != old_segs:
                    joined_tx = "".join(new_segs)
                    doc.inject_box(b_idx, old_sp, joined_tx, seg_texts=new_segs)
                    refreshed_box = doc.boxes[b_idx]
                    committed_tx = refreshed_box.clean_text
                    committed_new_segs = [host.game_to_xuat(s.text) for s in refreshed_box.segs]
                    pending_deltas.append(
                        host.BoxEditDelta(
                            box_index=b_idx,
                            old_speaker=old_sp,
                            new_speaker=old_sp,
                            old_text=old_tx,
                            new_text=committed_tx,
                            file_path=str(self.current_file_path or ""),
                            box_uid=b_uid,
                            source="word_wrap_revert",
                            old_seg_texts=old_segs,
                            new_seg_texts=committed_new_segs,
                        )
                    )
                    self._modified_boxes.add(b_idx)
                    self._track_modified_box_uid(b_idx)
                    if b_uid is not None:
                        self._modified_box_uids.add(b_uid)
                    unwrapped_count += 1
            else:
                res = host.unwrap_text(
                    old_tx,
                    break_char="\n",
                    preserve_blank_paragraphs=preserve_blank_paragraphs,
                )
                if res.changed:
                    doc.inject_box(b_idx, old_sp, res.unwrapped_text)
                    refreshed_box = doc.boxes[b_idx]
                    committed_tx = refreshed_box.clean_text
                    pending_deltas.append(
                        host.BoxEditDelta(
                            box_index=b_idx,
                            old_speaker=old_sp,
                            new_speaker=old_sp,
                            old_text=old_tx,
                            new_text=committed_tx,
                            file_path=str(self.current_file_path or ""),
                            box_uid=b_uid,
                            source="word_wrap_revert",
                            old_seg_texts=None,
                            new_seg_texts=None,
                        )
                    )
                    self._modified_boxes.add(b_idx)
                    self._track_modified_box_uid(b_idx)
                    if b_uid is not None:
                        self._modified_box_uids.add(b_uid)
                    unwrapped_count += 1
    except Exception as exc:
        _restore_revert_snapshot()
        if getattr(self, "logger", None):
            self.logger.error("WordWrap", f"Revert Auto Word Wrap failed: {exc}")
        self.show_toast(f"Revert Auto Word Wrap failed: {exc}", is_error=True)
        return stats

    if merged_boxes > 0 and old_records is not None and old_removed is not None:
        # Step 5: clean up deleted continuation UIDs.
        surviving_uids = {
            host._get_box_uid(b)
            for b in doc.boxes
            if host._get_box_uid(b) is not None
        }
        deleted_uids = pre_box_uids - surviving_uids
        for d_uid in deleted_uids:
            self._modified_box_uids.discard(d_uid)
            if hasattr(self, "_original_jp_by_uid"):
                self._original_jp_by_uid.pop(d_uid, None)
        new_modified_uids = set(self._modified_box_uids)
        new_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}) or ())
        new_locked_uids = set(old_locked_uids) - deleted_uids

        new_box_idx = max(0, min(old_box_idx, len(doc.boxes) - 1)) if doc.boxes else 0
        for candidate_uid in (active_box_uid, active_fallback_uid):
            if candidate_uid is not None:
                resolved = next(
                    (i for i, b in enumerate(doc.boxes) if host._get_box_uid(b) == candidate_uid),
                    None,
                )
                if resolved is not None:
                    new_box_idx = resolved
                    break

        delta = host.DocumentRecordsDelta(
            file_path=str(self.current_file_path or ""),
            old_records=old_records,
            new_records=host.copy.deepcopy(doc.records),
            old_removed_records=old_removed,
            new_removed_records=set(doc.removed_records),
            old_box_idx=old_box_idx,
            new_box_idx=new_box_idx,
            old_is_box0=old_is_box0,
            new_is_box0=old_is_box0,
            old_locked_uids=old_locked_uids,
            new_locked_uids=new_locked_uids,
            old_jp_by_uid=old_jp_by_uid,
            new_jp_by_uid=new_jp_by_uid,
            old_modified_uids=old_modified_uids,
            new_modified_uids=new_modified_uids,
        )
        prev_owners = dict(getattr(self, "_widget_owners", {}) or {})
        try:
            self._clear_widget_owners()
            self.undo_journal.record(delta, label="Revert Auto Word Wrap (+Merge Boxes)")
        except Exception as exc:
            _restore_revert_snapshot()
            self._widget_owners = dict(prev_owners)
            if getattr(self, "logger", None):
                self.logger.error("WordWrap", f"Failed to record Revert Auto Word Wrap undo delta: {exc}")
            self.show_toast(f"Failed to record Revert Auto Word Wrap undo state: {exc}", is_error=True)
            return stats

        if deleted_uids and hasattr(self, "sync_manager") and self.sync_manager is not None:
            if hasattr(self.sync_manager, "unregister_jp_keys"):
                self.sync_manager.unregister_jp_keys(deleted_uids)

        remapped_sel = {
            i for i, b in enumerate(doc.boxes)
            if host._get_box_uid(b) in selected_uids
        }
        if box0_selected and doc.has_metadata():
            remapped_sel.add(-1)
        self._selected_boxes = remapped_sel
        self._reset_as_selection_anchor()
        self._locked_box_uids = new_locked_uids
        self.current_box_idx = max(0, min(new_box_idx, len(doc.boxes) - 1)) if doc.boxes else 0
        if self.current_file_path and hasattr(self, "open_documents"):
            open_k = (
                self._find_open_doc_key(self.current_file_path)
                if hasattr(self, "_find_open_doc_key")
                else host.Path(self.current_file_path).resolve()
            )
            if open_k and open_k in self.open_documents:
                self.open_documents[open_k]["locked_box_uids"] = set(self._locked_box_uids)
                self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
                self.open_documents[open_k]["original_jp_by_uid"] = dict(new_jp_by_uid)
                self.open_documents[open_k]["selected_boxes"] = set(self._selected_boxes)
        self._resync_box_indices_from_uids()
    elif pending_deltas:
        try:
            with self.undo_journal.batch(
                "Revert Auto Word Wrap",
                file_path=str(self.current_file_path or ""),
            ):
                for b_delta in pending_deltas:
                    self.undo_journal.record(b_delta)
        except Exception as exc:
            _restore_revert_snapshot()
            if getattr(self, "logger", None):
                self.logger.error("WordWrap", f"Failed to record Revert Auto Word Wrap undo delta: {exc}")
            self.show_toast(f"Failed to record Revert Auto Word Wrap undo state: {exc}", is_error=True)
            return stats

    if unwrapped_count > 0 or merged_boxes > 0:
        self._mark_document_dirty(self.current_file_path)
        self._dirty_state_changed()
        self._update_views()
        if merged_boxes > 0:
            dual = getattr(self, "_dual_view_controller", None)
            if dual is not None:
                dual.refresh_source()
                if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
                    sync_cards = getattr(dual, "_sync_pool_cards", None)
                    if callable(sync_cards):
                        sync_cards()
            self._sync_edit_menu_states()
        self._update_char_overflow_indicator()

    summary = (
        f"Changed {unwrapped_count} box(es) | Fixed {fixed_edges} separator(s) | Merged {merged_boxes} PA-04 box(es) | "
        f"Skipped {skipped_locked} locked"
    )
    self.show_toast(summary)
    if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
        self.lbl_status.config(text=summary)
    return {
        "unwrapped": unwrapped_count,
        "fixed_glued_boundaries": fixed_edges,
        "merged_boxes": merged_boxes,
        "skipped_locked": skipped_locked,
        "total_targets": len(targets),
    }


def on_open_auto_word_wrap(self) -> Optional["AutoWordWrapDialog"]:
    """Open the Auto Word Wrap dialog (Tools -> Auto Word Wrap...)."""
    if not self.current_doc or not self.current_doc.boxes:
        host.messagebox.showwarning("No Story Open", "Open a story bundle or text file first.", parent=self)
        return None
    self._commit_widget_edit()
    dlg = host.AutoWordWrapDialog(self)
    self._auto_word_wrap_dialog = dlg
    return dlg
