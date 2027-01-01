"""Dialogue and speaker commits, box creation and continuation edits."""

from __future__ import annotations

from typing import Any, Optional

from ui.legacy_seam import legacy_host as host


def _commit_box_edit(self, idx, box, old_sp, old_tx, new_tx, *, origin: str) -> bool:
    """Commit one text edit, retaining segment identity and the originating view's side effects."""
    box_uid = box.segs[0].record.uid if box.segs else None
    old_segs = [s.text for s in box.segs] if len(box.segs) > 1 else None
    previous_boxes = self.current_doc.boxes if origin == "dialogue" else None
    try:
        self.current_doc.inject_box(idx, None, new_tx)
    except Exception as e:
        if origin == "flush":
            self.logger.exception(f"Failed to flush card edit for box {idx}:", e)
            self.set_status(f"Error flushing box #{idx + 1}: {e}", is_error=True)
        else:
            self.logger.exception(f"Failed to inject box {idx}:", e)
            self.set_status(f"Error updating box #{idx + 1}: {e}", is_error=True)
        return False

    if origin == "dialogue":
        # inject_box rebuilds even for typing. Only carry over a projection
        # for this text-only write to unchanged PRINT / narration records.
        projection = getattr(self, "_adv_projection", None)
        updated = self.current_doc.boxes
        if (projection and projection[0] is self.current_doc and projection[1] is previous_boxes
                and len(previous_boxes) == len(updated)
                and all(seg.record.cmd_id in (6, 35) for seg in box.segs)
                and [seg.record.uid for seg in box.segs] == [seg.record.uid for seg in updated[idx].segs]):
            self._adv_projection = (self.current_doc, updated, projection[2])

    new_segs = None
    if old_segs is not None:
        refreshed_box = next((b for b in self.current_doc.boxes if b.segs and b.segs[0].record.uid == box_uid), None)
        if refreshed_box:
            new_segs = [s.text for s in refreshed_box.segs]
    if origin != "flush":
        self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
        self._stamp_widget_owner("speaker", self._expected_widget_owner("speaker"))

    delta = host.BoxEditDelta(
        box_index=idx,
        old_speaker=old_sp,
        new_speaker=old_sp,
        old_text=old_tx,
        new_text=new_tx,
        file_path=str(self.current_file_path or ""),
        box_uid=box_uid,
        source=getattr(self, "_current_edit_source", "keyboard"),
        old_seg_texts=old_segs,
        new_seg_texts=new_segs,
    )
    self.undo_journal.record(delta, label=f"Edit box #{idx + 1}")
    self._modified_boxes.add(idx)
    self._track_modified_box_uid(idx)
    self._mark_document_dirty(self.current_file_path)
    return True


def _flush_continuous_card_edits(self) -> None:
    """Flush any uncommitted edits from active Box Cards or plain text back into model."""
    if not self.current_doc:
        if hasattr(self, "txt_continuous") and self.txt_continuous.winfo_exists():
            if not getattr(self, "var_preview_compiled", None) or not self.var_preview_compiled.get():
                new_tx = self.txt_continuous.get("1.0", "end-1c")
                if self._plain_text_content != new_tx:
                    old_tx = self._plain_text_content
                    self.undo_journal.record(
                        host.PlainTextDelta(
                            file_path=str(self.current_file_path or ""),
                            old_content=old_tx,
                            new_content=new_tx,
                        ),
                        label=f"Edit {self.current_file_path.name if self.current_file_path else 'text'}"
                    )
                    self._plain_text_content = new_tx
                    if self.current_file_path and self.current_file_path in self.open_documents:
                        self.open_documents[self.current_file_path]["plain_text"] = new_tx
                    self._mark_document_dirty(self.current_file_path)
        return

    self._flush_quick_edit_session()
    if not getattr(self, "_card_widgets", None):
        return

    for b_idx, card_info in list(self._card_widgets.items()):
        if b_idx == -1:
            continue
        if 0 <= b_idx < len(self.current_doc.boxes):
            txt_w = card_info.get("txt")
            if txt_w and txt_w.winfo_exists():
                new_tx = txt_w.get("1.0", "end-1c")
                box = self.current_doc.boxes[b_idx]
                if box.clean_text != new_tx:
                    _commit_box_edit(self, b_idx, box, box.speaker, box.clean_text, new_tx, origin="flush")


def _on_card_text_edited(self, box_idx: int, txt_w: host.tk.Text, gutter: Optional[host.tk.Text] = None) -> bool:
    """Handle inline typing inside a Box Card. Returns True if content was mutated (BUG-30)."""
    if getattr(self, "_suppress_continuous_events", False) or self.var_preview_compiled.get():
        return False
    if not self.current_doc or not (0 <= box_idx < len(self.current_doc.boxes)):
        return False

    self._flush_quick_edit_session()
    new_tx = txt_w.get("1.0", "end-1c")
    box = self.current_doc.boxes[box_idx]
    mutated = False
    if box.clean_text != new_tx:
        if not _commit_box_edit(self, box_idx, box, box.speaker, box.clean_text, new_tx, origin="card"):
            return False
        try:
            self._update_raw_view()
        except Exception:
            pass
        mutated = True

    # Dynamically adjust text widget height to fit content (min 2, max 10)
    line_count = max(1, new_tx.count("\n") + 1)
    eff_height = max(2, min(10, line_count))
    try:
        if int(txt_w.cget("height")) != eff_height:
            txt_w.config(height=eff_height)
    except Exception:
        pass

    if gutter:
        try:
            gutter.config(state="normal", height=eff_height)
            gutter.delete("1.0", host.tk.END)
            gutter.insert("1.0", "\n".join(str(n) for n in range(1, line_count + 1)))
            self._apply_gutter_overflow_tag(gutter)
            gutter.config(state="disabled")
        except Exception:
            pass

    if hasattr(self, "cont_canvas"):
        self.cont_canvas.configure(scrollregion=self.cont_canvas.bbox("all"))

    self._highlight_ngui_tags_for_widget(txt_w)
    if mutated and box_idx == getattr(self, "current_box_idx", -1):
        self._refresh_quick_edit_pane()
    return mutated


def on_box_new(self) -> None:
    """Create and insert a new dialogue box after current box."""
    if vars(self).get("subtitle_session"):
        return
    if not self.current_doc:
        self.show_toast("No story document loaded")
        return
    if self._reject_unsupported_structural_op("New dialogue box"):
        return
    self._flush_quick_edit_session()
    self._sync_modified_uids_from_indices()
    sel_uids, box0_sel = self._snapshot_selected_box_uids()

    if getattr(self, "_is_speaker_pinned", False) and self._pinned_speaker_name is not None:
        cur_sp = self._pinned_speaker_name
    else:
        cur_sp = ""
    ins_idx = self.current_box_idx + 1 if self.current_doc.boxes else 0
    new_snap = host.BoxSnapshot(
        speaker=cur_sp,
        voice_cue="",
        kind="print" if cur_sp else "tag",
        seg_texts=[""],
    )
    inserted_box = self.current_doc.insert_box(ins_idx, new_snap)
    new_uid = host._get_box_uid(inserted_box)
    if not hasattr(self, "_modified_box_uids"):
        self._modified_box_uids = set()
    if new_uid is not None:
        self._modified_box_uids.add(new_uid)
    if self.current_file_path and hasattr(self, "open_documents"):
        open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else host.Path(self.current_file_path).resolve()
        if open_k and open_k in self.open_documents:
            self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
    self.undo_journal.record(
        host.BoxStructuralDelta(
            op_type="insert",
            box_index=ins_idx,
            snapshots=[new_snap],
            file_path=str(self.current_file_path or ""),
            jp_keys=[None],
        ),
        label="New Box"
    )
    self.current_box_idx = ins_idx
    self._restore_selected_box_uids(sel_uids, box0_sel)
    self._resync_box_indices_from_uids()
    self._mark_document_dirty(self.current_file_path)
    self._modified_boxes.add(ins_idx)
    self._track_modified_box_uid(ins_idx)
    if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
        self._render_continuous_view()
    self._sync_clean_view_to_current_box()
    self._dirty_state_changed()
    self.show_toast(f"➕ Created new Dialogue Box #{ins_idx + 1}")


def on_insert_continuation_box(self) -> bool:
    """Insert a graduated 1-segment continuation box after the active dialogue box (PA-04)."""
    if vars(self).get("subtitle_session"):
        return False
    if not getattr(self, "current_doc", None) or not getattr(self.current_doc, "boxes", None):
        self.show_toast("No dialogue box available to insert a continuation box")
        return False
    if self._reject_unsupported_structural_op("Continuation box"):
        return False
    if getattr(self, "is_box0_active", False):
        self.show_toast("Cannot insert a continuation box from Meta (Dialogue Box #0)")
        return False

    raw_idx = getattr(self, "current_box_idx", -1)
    if isinstance(raw_idx, bool) or not isinstance(raw_idx, int) or not (0 <= raw_idx < len(self.current_doc.boxes)):
        self.show_toast("Invalid active dialogue box for continuation insertion")
        return False

    # Guard against active undo batches before flushing or mutating.
    journal = getattr(self, "undo_journal", None)
    if journal is not None:
        j_lock = getattr(journal, "_lock", None)
        if j_lock is not None:
            with j_lock:
                in_batch = int(getattr(journal, "_batch_depth", 0) or 0) > 0
        else:
            in_batch = int(getattr(journal, "_batch_depth", 0) or 0) > 0
        if in_batch:
            self.show_toast("Cannot insert continuation box while an undo batch is active", is_error=True)
            return False

    # Flush all pending editor surfaces (Quick Edit, All Script cards, Dialogue/Speaker).
    if hasattr(self, "_flush_quick_edit_session"):
        self._flush_quick_edit_session()
    if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
        if hasattr(self, "_flush_continuous_card_edits"):
            self._flush_continuous_card_edits()
    if hasattr(self, "_flush_active_widget"):
        if self._flush_active_widget() is False:
            return False

    # Re-verify preconditions after flush.
    doc = getattr(self, "current_doc", None)
    if doc is None or not getattr(doc, "boxes", None) or getattr(self, "is_box0_active", False):
        self.show_toast("No active dialogue box available after flushing edits")
        return False
    source_idx = getattr(self, "current_box_idx", -1)
    if isinstance(source_idx, bool) or not isinstance(source_idx, int) or not (0 <= source_idx < len(doc.boxes)):
        self.show_toast("Invalid active dialogue box after flushing edits")
        return False

    hazards = host.scan_continuation_hazards(doc, source_idx)

    # Lift valid modified indices into stable UIDs before structural mutation.
    self._sync_modified_uids_from_indices()
    if not hasattr(self, "_modified_box_uids"):
        self._modified_box_uids = set()
    if not hasattr(self, "_selected_boxes") or not isinstance(self._selected_boxes, set):
        self._selected_boxes = set()

    old_records = host.copy.deepcopy(doc.records)
    old_removed = set(doc.removed_records)
    old_locked_uids = set(getattr(self, "_locked_box_uids", set()) or ())
    old_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}) or ())
    old_modified_uids = set(self._modified_box_uids)
    old_selected_boxes = set(self._selected_boxes)
    box0_selected = (-1 in old_selected_boxes)
    selected_uids = {
        host._get_box_uid(doc.boxes[i])
        for i in old_selected_boxes
        if isinstance(i, int) and 0 <= i < len(doc.boxes) and host._get_box_uid(doc.boxes[i]) is not None
    }

    prev_owners = dict(getattr(self, "_widget_owners", {}) or {})
    self._clear_widget_owners()
    try:
        ins_idx = host.insert_continuation_box(doc, source_idx)
    except Exception as exc:
        doc.records = old_records
        doc.removed_records = old_removed
        doc._rebuild_boxes()
        self._widget_owners = dict(prev_owners)
        self.logger.error("AST", f"Failed to insert continuation box after #{source_idx + 1}: {exc}")
        self.show_toast(f"Failed to insert continuation box: {exc}", is_error=True)
        return False

    inserted_box = doc.boxes[ins_idx]
    new_uid = host._get_box_uid(inserted_box)
    if new_uid is not None:
        self._modified_box_uids.add(new_uid)
    new_modified_uids = set(self._modified_box_uids)
    new_records = host.copy.deepcopy(doc.records)
    new_removed = set(doc.removed_records)

    # Record one atomic DocumentRecordsDelta (zero JP-key registration per MAP-025 / DEC-19).
    delta = host.DocumentRecordsDelta(
        file_path=str(self.current_file_path or ""),
        old_records=old_records,
        new_records=new_records,
        old_removed_records=old_removed,
        new_removed_records=new_removed,
        old_box_idx=source_idx,
        new_box_idx=ins_idx,
        old_is_box0=False,
        new_is_box0=False,
        old_locked_uids=old_locked_uids,
        new_locked_uids=set(old_locked_uids),
        old_jp_by_uid=old_jp_by_uid,
        new_jp_by_uid=dict(old_jp_by_uid),
        old_modified_uids=old_modified_uids,
        new_modified_uids=new_modified_uids,
    )
    try:
        self.undo_journal.record(delta, label=f"Insert Continuation Box #{ins_idx + 1}")
    except Exception as exc:
        doc.records = old_records
        doc.removed_records = old_removed
        doc._rebuild_boxes()
        self._modified_box_uids = old_modified_uids
        self._selected_boxes = old_selected_boxes
        self._widget_owners = dict(prev_owners)
        self._resync_box_indices_from_uids()
        self.logger.error("AST", f"Failed to record continuation box undo delta: {exc}")
        self.show_toast(f"Failed to record continuation box undo state: {exc}", is_error=True)
        return False

    # Remap selected boxes safely by surviving UID so shifted indices never point to wrong boxes.
    remapped_sel = {
        i for i, b in enumerate(doc.boxes)
        if host._get_box_uid(b) in selected_uids
    }
    if box0_selected and doc.has_metadata():
        remapped_sel.add(-1)
    self._selected_boxes = remapped_sel
    self._reset_as_selection_anchor()

    if self.current_file_path and hasattr(self, "open_documents"):
        open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else host.Path(self.current_file_path).resolve()
        if open_k and open_k in self.open_documents:
            self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
            self.open_documents[open_k]["selected_boxes"] = set(self._selected_boxes)

    self._resync_box_indices_from_uids()
    self.is_box0_active = False
    self.current_box_idx = ins_idx
    self._mark_document_dirty(self.current_file_path)

    self._update_views()
    self._sync_clean_view_to_current_box()
    dual = getattr(self, "_dual_view_controller", None)
    if dual is not None:
        dual.refresh_source()
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            sync_cards = getattr(dual, "_sync_pool_cards", None)
            if callable(sync_cards):
                sync_cards()
    self._dirty_state_changed()
    self._sync_edit_menu_states()

    if (
        not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
        and hasattr(self, "txt_dialogue")
    ):
        try:
            if self.txt_dialogue.winfo_exists():
                self.txt_dialogue.focus_set()
        except Exception:
            pass

    if hazards:
        self.show_toast(
            f"Inserted continuation Dialogue Box #{ins_idx + 1} (near ADV control command)"
        )
    else:
        self.show_toast(f"Inserted continuation Dialogue Box #{ins_idx + 1}")
    if getattr(self, "logger", None):
        self.logger.info(
            "Edit",
            f"Inserted continuation box #{ins_idx + 1} after #{source_idx + 1} (hazards={len(hazards)})",
        )
    return True


def on_delete_artificial_box(self) -> bool:
    """Delete artificial (inserted continuation) box(es) only; supports single pointer or _selected_boxes."""
    if vars(self).get("subtitle_session"):
        return False
    if not getattr(self, "current_doc", None) or not getattr(self.current_doc, "boxes", None):
        self.show_toast("No dialogue box available to delete")
        return False
    if self._reject_unsupported_structural_op("Delete inserted box"):
        return False

    journal = getattr(self, "undo_journal", None)
    if journal is not None:
        j_lock = getattr(journal, "_lock", None)
        if j_lock is not None:
            with j_lock:
                in_batch = int(getattr(journal, "_batch_depth", 0) or 0) > 0
        else:
            in_batch = int(getattr(journal, "_batch_depth", 0) or 0) > 0
        if in_batch:
            self.show_toast("Cannot delete inserted box while an undo batch is active", is_error=True)
            return False

    if hasattr(self, "_flush_quick_edit_session"):
        self._flush_quick_edit_session()
    if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
        if hasattr(self, "_flush_continuous_card_edits"):
            self._flush_continuous_card_edits()
    if hasattr(self, "_flush_active_widget"):
        if self._flush_active_widget() is False:
            return False

    doc = getattr(self, "current_doc", None)
    if doc is None or not getattr(doc, "boxes", None):
        self.show_toast("No active dialogue box available after flushing edits")
        return False

    if not hasattr(self, "_selected_boxes") or not isinstance(self._selected_boxes, set):
        self._selected_boxes = set()

    sel_dialogue = sorted(
        i for i in self._selected_boxes
        if isinstance(i, int) and not isinstance(i, bool) and 0 <= i < len(doc.boxes)
    )
    old_box_idx = int(getattr(self, "current_box_idx", 0))
    old_is_box0 = bool(getattr(self, "is_box0_active", False))

    multi_mode = bool(sel_dialogue)
    skipped_protected = 0
    if multi_mode:
        deletable_indices = [
            i for i in sel_dialogue
            if host.is_artificial_box(doc, i) and not self.is_box_locked(i)
        ]
        skipped_protected = len(sel_dialogue) - len(deletable_indices)
        if not deletable_indices:
            self.show_toast("No deletable inserted boxes in selection — original story boxes are protected")
            return False
    else:
        if old_is_box0:
            self.show_toast("Meta (Dialogue Box #0) cannot be deleted")
            return False
        if not (0 <= old_box_idx < len(doc.boxes)):
            self.show_toast("Invalid active dialogue box after flushing edits")
            return False
        if not host.is_artificial_box(doc, old_box_idx):
            self.show_toast("Original story boxes are protected and cannot be deleted")
            return False
        if self.is_box_locked(old_box_idx):
            self.show_toast("Unlock this inserted box (Ctrl+L) before deleting")
            return False
        deletable_indices = [old_box_idx]

    self._sync_modified_uids_from_indices()
    if not hasattr(self, "_modified_box_uids"):
        self._modified_box_uids = set()

    target_uids = {
        host._get_box_uid(doc.boxes[i])
        for i in deletable_indices
        if host._get_box_uid(doc.boxes[i]) is not None
    }
    old_records = host.copy.deepcopy(doc.records)
    old_removed = set(doc.removed_records)
    old_locked_uids = set(getattr(self, "_locked_box_uids", set()) or ())
    old_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}) or ())
    old_modified_uids = set(self._modified_box_uids)
    old_selected_boxes = set(self._selected_boxes)
    box0_selected = (-1 in old_selected_boxes)
    surviving_selected_uids = {
        host._get_box_uid(doc.boxes[i])
        for i in old_selected_boxes
        if isinstance(i, int) and 0 <= i < len(doc.boxes)
        and host._get_box_uid(doc.boxes[i]) is not None
        and i not in deletable_indices
    }
    active_uid = (
        host._get_box_uid(doc.boxes[old_box_idx])
        if (not old_is_box0 and 0 <= old_box_idx < len(doc.boxes))
        else None
    )

    prev_owners = dict(getattr(self, "_widget_owners", {}) or {})
    self._clear_widget_owners()
    next_idx = 0
    try:
        for d_idx in sorted(deletable_indices, reverse=True):
            next_idx = host.delete_artificial_box(doc, d_idx)
    except Exception as exc:
        doc.records = old_records
        doc.removed_records = old_removed
        doc._rebuild_boxes()
        self._widget_owners = dict(prev_owners)
        if getattr(self, "logger", None):
            self.logger.error("AST", f"Failed to delete inserted box(es): {exc}")
        self.show_toast(f"Failed to delete inserted box(es): {exc}", is_error=True)
        return False

    if active_uid is not None and active_uid not in target_uids and doc.boxes:
        resolved_active = next(
            (i for i, b in enumerate(doc.boxes) if host._get_box_uid(b) == active_uid),
            None,
        )
        if resolved_active is not None:
            next_idx = resolved_active
    elif doc.boxes:
        next_idx = max(0, min(next_idx, len(doc.boxes) - 1))
    else:
        next_idx = 0

    for t_uid in target_uids:
        self._modified_box_uids.discard(t_uid)
        if hasattr(self, "_original_jp_by_uid") and t_uid in self._original_jp_by_uid:
            self._original_jp_by_uid.pop(t_uid, None)
    new_modified_uids = set(self._modified_box_uids)
    new_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}) or ())
    new_locked_uids = set(old_locked_uids) - target_uids
    new_records = host.copy.deepcopy(doc.records)
    new_removed = set(doc.removed_records)
    new_is_box0 = bool(old_is_box0 and doc.has_metadata() and multi_mode)

    label = (
        f"Delete {len(deletable_indices)} Inserted Boxes"
        if len(deletable_indices) > 1
        else f"Delete Inserted Box #{deletable_indices[0] + 1}"
    )
    delta = host.DocumentRecordsDelta(
        file_path=str(self.current_file_path or ""),
        old_records=old_records,
        new_records=new_records,
        old_removed_records=old_removed,
        new_removed_records=new_removed,
        old_box_idx=old_box_idx,
        new_box_idx=next_idx,
        old_is_box0=old_is_box0,
        new_is_box0=new_is_box0,
        old_locked_uids=old_locked_uids,
        new_locked_uids=new_locked_uids,
        old_jp_by_uid=old_jp_by_uid,
        new_jp_by_uid=new_jp_by_uid,
        old_modified_uids=old_modified_uids,
        new_modified_uids=new_modified_uids,
    )
    try:
        self.undo_journal.record(delta, label=label)
    except Exception as exc:
        doc.records = old_records
        doc.removed_records = old_removed
        doc._rebuild_boxes()
        self._modified_box_uids = old_modified_uids
        self._original_jp_by_uid = old_jp_by_uid
        self._selected_boxes = old_selected_boxes
        self._widget_owners = dict(prev_owners)
        self._resync_box_indices_from_uids()
        if getattr(self, "logger", None):
            self.logger.error("AST", f"Failed to record inserted box deletion undo delta: {exc}")
        self.show_toast(f"Failed to record deletion undo state: {exc}", is_error=True)
        return False

    if target_uids and hasattr(self, "sync_manager") and self.sync_manager is not None:
        if hasattr(self.sync_manager, "unregister_jp_keys"):
            self.sync_manager.unregister_jp_keys(target_uids)

    remapped_sel = {
        i for i, b in enumerate(doc.boxes)
        if host._get_box_uid(b) in surviving_selected_uids
    }
    if box0_selected and doc.has_metadata():
        remapped_sel.add(-1)
    self._selected_boxes = remapped_sel
    self._reset_as_selection_anchor()
    self._locked_box_uids = new_locked_uids

    if self.current_file_path and hasattr(self, "open_documents"):
        open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else host.Path(self.current_file_path).resolve()
        if open_k and open_k in self.open_documents:
            self.open_documents[open_k]["locked_box_uids"] = set(self._locked_box_uids)
            self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
            self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
            self.open_documents[open_k]["selected_boxes"] = set(self._selected_boxes)

    self._resync_box_indices_from_uids()
    self.is_box0_active = new_is_box0
    self.current_box_idx = next_idx
    self._mark_document_dirty(self.current_file_path)

    self._update_views()
    self._sync_clean_view_to_current_box()
    dual = getattr(self, "_dual_view_controller", None)
    if dual is not None:
        dual.refresh_source()
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            sync_cards = getattr(dual, "_sync_pool_cards", None)
            if callable(sync_cards):
                sync_cards()
    self._dirty_state_changed()
    self._sync_edit_menu_states()

    if (
        not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
        and hasattr(self, "txt_dialogue")
    ):
        try:
            if self.txt_dialogue.winfo_exists():
                self.txt_dialogue.focus_set()
        except Exception:
            pass

    if len(deletable_indices) == 1 and not skipped_protected:
        toast_msg = f"Deleted inserted Dialogue Box #{deletable_indices[0] + 1}"
    elif skipped_protected:
        toast_msg = f"Deleted {len(deletable_indices)} inserted Dialogue Box(es) ({skipped_protected} protected/locked skipped)"
    else:
        toast_msg = f"Deleted {len(deletable_indices)} inserted Dialogue Box(es)"
    self.show_toast(toast_msg)
    if getattr(self, "logger", None):
        self.logger.info("Edit", toast_msg)
    return True


def _commit_speaker_edit(self, source: str = "keyboard") -> bool:
    """Central edit commit path for speaker entry edits (Rule 11, F20, U-4).
    Returns True if a mutation occurred, False if no-op, locked, or aborted.
    """
    if getattr(self, "_suppress_continuous_events", False):
        return False
    if getattr(self, "is_box0_active", False):
        return False
    self._flush_quick_edit_session()
    if not self.current_doc or not self.current_doc.boxes:
        return False
    if not bool(getattr(self.current_doc, "supports_speaker_edit", True)):
        return False
    if not (0 <= self.current_box_idx < len(self.current_doc.boxes)):
        return False
    if not self._widget_owner_matches("speaker"):
        return False

    idx = self.current_box_idx
    box = self.current_doc.boxes[idx]
    old_sp = box.speaker
    new_sp = self.speaker_var.get()

    # Resolve current text cleanly from active view
    if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
        if hasattr(self, "_card_widgets") and idx in self._card_widgets:
            cur_tx = self._card_widgets[idx]["txt"].get("1.0", "end-1c")
        else:
            cur_tx = box.clean_text
    else:
        if (
            hasattr(self, "txt_dialogue")
            and self.txt_dialogue.winfo_exists()
            and self._widget_owner_matches("dialogue")
        ):
            cur_tx = self.txt_dialogue.get("1.0", "end-1c")
        else:
            cur_tx = box.clean_text

    old_text = box.clean_text
    norm_new_sp = host.PLAYER_PLACEHOLDER_RE.sub("{0}", new_sp)
    norm_cur_tx = host.game_to_xuat(cur_tx)

    # No-op check FIRST (speaker-only normalized check; prevents FocusOut lock toasts & test_08 regressions)
    if norm_new_sp == old_sp:
        if new_sp != old_sp:
            self.speaker_var.set(old_sp)
        return False

    # Lock check SECOND (U-02 Lock-Before-Unpin: preserve Speaker Pin when blocked)
    if self.is_box_locked(idx):
        self.speaker_var.set(old_sp)
        self.show_toast(f"Dialogue Box #{idx + 1} is locked; speaker rename blocked.")
        return False

    box_uid = host._get_box_uid(box)
    pre_box_count = len(self.current_doc.boxes)
    orig_seg_count = len(box.segs)
    old_seg_texts = [host.game_to_xuat(s.text) for s in box.segs] if orig_seg_count > 1 else None
    saved_records = host.copy.deepcopy(self.current_doc.records)
    saved_removed = set(self.current_doc.removed_records)
    saved_locked_uids = set(getattr(self, "_locked_box_uids", set()))
    saved_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}))
    seg_texts_arg = old_seg_texts if norm_cur_tx == old_text else None

    try:
        self.current_doc.inject_box(idx, new_sp, cur_tx, seg_texts=seg_texts_arg)
    except Exception as ex:
        self.current_doc.records = saved_records
        self.current_doc.removed_records = saved_removed
        self.current_doc._rebuild_boxes()
        self.speaker_var.set(old_sp)
        self.logger.error("AST", f"Failed to inject speaker rename: {ex}")
        return False

    updated_idx = None
    updated_box = None
    if box_uid is not None:
        for b_i, b_obj in enumerate(self.current_doc.boxes):
            if host._get_box_uid(b_obj) == box_uid:
                updated_idx = b_i
                updated_box = b_obj
                break
    if updated_box is None and len(self.current_doc.boxes) == pre_box_count and 0 <= idx < len(self.current_doc.boxes):
        updated_idx = idx
        updated_box = self.current_doc.boxes[idx]

    merged = (
        len(self.current_doc.boxes) != pre_box_count
        or updated_box is None
        or len(updated_box.segs) != orig_seg_count
    )

    resolved_idx = updated_idx
    resolved_box = updated_box
    if resolved_box is None and box_uid is not None:
        for b_i, b_obj in enumerate(self.current_doc.boxes):
            if any(getattr(s.record, "uid", None) == box_uid for s in b_obj.segs):
                resolved_idx = b_i
                resolved_box = b_obj
                break
    if resolved_box is None and self.current_doc.boxes:
        resolved_idx = max(0, min(idx, len(self.current_doc.boxes) - 1))
        resolved_box = self.current_doc.boxes[resolved_idx]

    target_idx = resolved_idx if resolved_idx is not None else 0
    if merged:
        delta_obj: Any = host.DocumentRecordsDelta(
            file_path=str(self.current_file_path or ""),
            old_records=saved_records,
            new_records=host.copy.deepcopy(self.current_doc.records),
            old_removed_records=saved_removed,
            new_removed_records=set(self.current_doc.removed_records),
            old_box_idx=idx,
            new_box_idx=target_idx,
            old_is_box0=False,
            new_is_box0=False,
            old_locked_uids=saved_locked_uids,
            new_locked_uids=set(getattr(self, "_locked_box_uids", saved_locked_uids)),
            old_jp_by_uid=saved_jp_by_uid,
            new_jp_by_uid=dict(getattr(self, "_original_jp_by_uid", saved_jp_by_uid)),
        )
    else:
        new_speaker = resolved_box.speaker if resolved_box is not None else norm_new_sp
        new_text = resolved_box.clean_text if resolved_box is not None else norm_cur_tx
        new_seg_texts = (
            [host.game_to_xuat(s.text) for s in resolved_box.segs]
            if resolved_box is not None and len(resolved_box.segs) > 1
            else None
        )
        delta_obj = host.BoxEditDelta(
            box_index=target_idx,
            old_speaker=old_sp,
            new_speaker=new_speaker,
            old_text=old_text,
            new_text=new_text,
            file_path=str(self.current_file_path or ""),
            box_uid=box_uid,
            source=source,
            old_seg_texts=old_seg_texts,
            new_seg_texts=new_seg_texts,
        )

    try:
        self.undo_journal.record(delta_obj, label=f"Rename speaker #{idx + 1}")
    except Exception as ex:
        self.current_doc.records = saved_records
        self.current_doc.removed_records = saved_removed
        self.current_doc._rebuild_boxes()
        self.speaker_var.set(old_sp)
        self.logger.error("AST", f"Failed to record speaker rename undo delta: {ex}")
        return False

    # Release Speaker Pin ONLY after both inject_box() and undo_journal.record() succeed
    pin_released = False
    if getattr(self, "_is_speaker_pinned", False):
        self._reset_speaker_pin(notify=False)
        pin_released = True

    self.current_box_idx = target_idx
    self._modified_boxes.add(target_idx)
    self._track_modified_box_uid(target_idx)
    if resolved_box is None and box_uid is not None:
        self._modified_box_uids.add(box_uid)
    self._mark_document_dirty(self.current_file_path)

    updated_sp = resolved_box.speaker if resolved_box is not None else ""
    if self.speaker_var.get() != updated_sp:
        self.speaker_var.set(updated_sp)

    if merged:
        if hasattr(self, "_resync_box_indices_from_uids"):
            self._resync_box_indices_from_uids()
        prev_sup = getattr(self, "_suppress_continuous_events", False)
        self._suppress_continuous_events = True
        try:
            self._update_views()
        finally:
            self._suppress_continuous_events = prev_sup
    elif getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
        if (
            resolved_box is not None
            and hasattr(self, "_card_widgets")
            and target_idx in self._card_widgets
            and cur_tx != resolved_box.clean_text
        ):
            card_txt = self._card_widgets[target_idx].get("txt")
            if card_txt and card_txt.winfo_exists():
                prev_sup = getattr(self, "_suppress_continuous_events", False)
                self._suppress_continuous_events = True
                try:
                    card_txt.config(state="normal")
                    card_txt.delete("1.0", host.tk.END)
                    card_txt.insert("1.0", resolved_box.clean_text)
                    card_txt.edit_modified(False)
                finally:
                    self._suppress_continuous_events = prev_sup
        self._patch_as_visible_card_header(target_idx)
        self._set_as_active_card(None, target_idx)
        self._refresh_quick_edit_pane()
    else:
        if (
            resolved_box is not None
            and hasattr(self, "txt_dialogue")
            and self.txt_dialogue.winfo_exists()
            and cur_tx != resolved_box.clean_text
        ):
            prev_sup = getattr(self, "_suppress_continuous_events", False)
            self._suppress_continuous_events = True
            try:
                self.txt_dialogue.config(state="normal")
                self.txt_dialogue.delete("1.0", host.tk.END)
                self.txt_dialogue.insert("1.0", resolved_box.clean_text)
                self.txt_dialogue.edit_modified(False)
                self._highlight_ngui_tags()
                self._highlight_dialogue_matches()
                self._auto_resize_dialogue_box()
                self._update_gutter_clean()
                self._update_char_overflow_indicator(resolved_box.clean_text)
            finally:
                self._suppress_continuous_events = prev_sup

    if not merged:
        if hasattr(self, "_refresh_continuous_box_header"):
            self._refresh_continuous_box_header(target_idx)
        elif hasattr(self, "_card_widgets") and target_idx in self._card_widgets:
            lbl_sp = self._card_widgets[target_idx].get("lbl_sp")
            if lbl_sp and lbl_sp.winfo_exists():
                lbl_sp.config(text=updated_sp if updated_sp else "(Narration)")

    self._update_raw_view()
    self._stamp_widget_owner("speaker", self._expected_widget_owner("speaker"))
    if (
        not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
        and hasattr(self, "txt_dialogue")
        and self.txt_dialogue.winfo_exists()
    ):
        self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
    dual = getattr(self, "_dual_view_controller", None)
    if dual is not None:
        dual.refresh_source()
    from ui.live_preview import is_active, render_now
    if is_active(self):
        render_now(self)
    self._dirty_state_changed()
    if pin_released:
        disp_sp = updated_sp or "(Narration)"
        self.show_toast(f"Speaker Pin released — speaker changed to {disp_sp}. Click 📌 to pin {disp_sp}.")
    else:
        self.show_toast(f"Renamed Dialogue Box #{idx + 1} speaker to {updated_sp or '(Narration)'}")
    return True


def _on_speaker_edited(self) -> None:
    """Triggered when editing the pinned Speaker entry in either Page or Continuous mode."""
    self._commit_speaker_edit()


def _commit_widget_edit(self, widget: Optional[host.tk.Widget] = None) -> None:
    """Central edit commit path for all widget edits, ribbon wrappers, cut/paste, and metadata (Rule 11)."""
    if vars(self).get("subtitle_session"):
        return
    if getattr(self, "_suppress_continuous_events", False):
        return
    if not self.current_doc and self.var_preview_compiled.get():
        return

    if widget is None:
        widget = self._get_active_text_widget()
    if widget is None:
        return

    # Quick Edit segment widgets (flush whole session if committed)
    if widget in getattr(self, "_qe_seg_widgets", ()):
        self._on_quick_edit_changed()
        self._flush_quick_edit_session()
        return

    # Read-only All Script widgets never mutate document directly
    if getattr(widget, "_as_pool_card", None) is not None or widget == getattr(self, "txt_all_script", None):
        return

    # 1. Continuous View Box 0 Metadata Card (-1)
    if (
        self.current_doc
        and self.current_doc.has_metadata()
        and -1 in getattr(self, "_card_widgets", {})
        and widget == self._card_widgets[-1].get("txt")
    ):
        new_sum = widget.get("1.0", "end-1c")
        meta = self.current_doc.get_metadata()
        old_sum = meta.get("summary", "")
        if old_sum != new_sum:
            self.undo_journal.record(
                host.MetadataDelta(
                    file_path=str(self.current_file_path or ""),
                    old_title=meta.get("title", ""),
                    new_title=meta.get("title", ""),
                    old_subtitle=meta.get("subtitle", ""),
                    new_subtitle=meta.get("subtitle", ""),
                    old_summary=old_sum,
                    new_summary=new_sum,
                ),
                label="Edit Synopsis"
            )
            self.current_doc.set_metadata(summary=new_sum)
            self._mark_document_dirty(self.current_file_path)
            if hasattr(self, "txt_box0_summary") and self.txt_box0_summary.winfo_exists():
                self.txt_box0_summary.delete("1.0", host.tk.END)
                self.txt_box0_summary.insert("1.0", new_sum)
            self._update_raw_view()
            self._dirty_state_changed()
        return

    # 2. Page View Box 0 Metadata Widgets
    is_box0 = (
        getattr(self, "is_box0_active", False)
        or widget in (
            getattr(self, "txt_box0_summary", None),
            getattr(self, "entry_box0_title", None),
            getattr(self, "entry_box0_subtitle", None),
        )
    )
    if is_box0:
        if (
            getattr(self, "is_box0_active", False)
            and (not getattr(self, "var_continuous_view", None) or not self.var_continuous_view.get())
            and (not hasattr(self, "panel_box0_metadata") or self._is_widget_packed(self.panel_box0_metadata))
        ):
            if self._on_box0_metadata_edited():
                self._dirty_state_changed()
            self._update_box0_char_counter()
        return

    # 2. Speaker Entry
    if widget == getattr(self, "entry_speaker", None):
        self._commit_speaker_edit()
        return

    # 3. Page View Dialogue Editor (txt_dialogue)
    if widget == getattr(self, "txt_dialogue", None):
        from ui.live_preview import is_legacy_mode
        if is_legacy_mode(self):
            return
        if self._on_dialogue_edited():
            self._dirty_state_changed()
        return

    # 4. Continuous View Card text widgets
    if hasattr(self, "_card_widgets") and self._card_widgets:
        for b_idx, card_dict in list(self._card_widgets.items()):
            if card_dict.get("txt") == widget and b_idx >= 0:
                gutter = card_dict.get("gutter")
                if self._on_card_text_edited(b_idx, widget, gutter):
                    self._dirty_state_changed()
                return

    # 5. Continuous View plain text fallback
    if widget == getattr(self, "txt_continuous", None):
        if getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get():
            return
        try:
            if str(widget.cget("state")) == "disabled":
                return
        except Exception:
            pass
        new_tx = widget.get("1.0", "end-1c")
        if new_tx != getattr(self, "_plain_text_content", ""):
            self.undo_journal.record(
                host.PlainTextDelta(
                    file_path=str(self.current_file_path or ""),
                    old_content=self._plain_text_content,
                    new_content=new_tx,
                ),
                label=f"Edit {self.current_file_path.name if self.current_file_path else 'text'}"
            )
            self._plain_text_content = new_tx
            if self.current_file_path and self.current_file_path in self.open_documents:
                self.open_documents[self.current_file_path]["plain_text"] = new_tx
            self._mark_document_dirty(self.current_file_path)
            self._dirty_state_changed()
        return


def ensure_dialogue_workspace_ready(self, event: Optional[Any] = None) -> None:
    """Recover txt_dialogue editability, owner stamp, and focus on click/focus-in (F-04)."""
    if getattr(self, "_destroyed", False) or vars(self).get("subtitle_session"):
        return
    if getattr(self, "is_box0_active", False):
        return
    if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
        return
    if not self.current_doc and getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get():
        return
    from ui.live_preview import is_legacy_mode
    if is_legacy_mode(self):
        return
    txt = getattr(self, "txt_dialogue", None)
    if txt is None:
        return
    try:
        if not txt.winfo_exists():
            return
    except Exception:
        return

    # Dismiss lingering overlays and cancel pending speaker focus_force steals.
    self._speaker_focus_restore_cancelled = True
    dm = getattr(self, "_dark_menubar", None)
    if dm is not None and getattr(dm, "window", None) is not None:
        try:
            dm.dismiss(restore=False)
        except Exception:
            pass
    if callable(getattr(self, "_close_speaker_autocomplete", None)):
        try:
            self._close_speaker_autocomplete()
        except Exception:
            pass

    try:
        grab = self.grab_current()
        if grab not in (None, self):
            return
    except Exception:
        pass

    if self.current_doc and self.current_doc.boxes:
        idx = getattr(self, "current_box_idx", 0)
        if 0 <= idx < len(self.current_doc.boxes) and not self.is_box_locked(idx):
            try:
                if str(txt.cget("state")) == "disabled":
                    txt.config(state="normal")
            except Exception:
                pass
            if not self._widget_owner_matches("dialogue"):
                expected_text = self.current_doc.boxes[idx].clean_text
                try:
                    cur_text = txt.get("1.0", "end-1c")
                    if cur_text != expected_text:
                        txt.delete("1.0", host.tk.END)
                        txt.insert("1.0", expected_text)
                    if txt.get("1.0", "end-1c") == expected_text:
                        txt.edit_modified(False)
                        self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
                    else:
                        self._clear_widget_owners("dialogue")
                except Exception:
                    self._clear_widget_owners("dialogue")
    elif not self.current_doc:
        try:
            if str(txt.cget("state")) == "disabled":
                txt.config(state="normal")
        except Exception:
            pass
        if not self._widget_owner_matches("dialogue"):
            expected_plain = getattr(self, "_plain_text_content", "")
            try:
                cur_text = txt.get("1.0", "end-1c")
                if cur_text != expected_plain:
                    txt.delete("1.0", host.tk.END)
                    txt.insert("1.0", expected_plain)
                if txt.get("1.0", "end-1c") == expected_plain:
                    if hasattr(txt, "edit_modified"):
                        txt.edit_modified(False)
                    self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
                else:
                    self._clear_widget_owners("dialogue")
            except Exception:
                self._clear_widget_owners("dialogue")

    ev_type = str(getattr(event, "type", "")) if event is not None else ""
    if ev_type in ("4", "ButtonPress"):
        try:
            txt.focus_set()
        except Exception:
            pass


def _on_dialogue_edited(self) -> bool:
    """Triggered on every keystroke in the single-box Game Display dialogue editor.

    Returns True if a real mutation occurred (content changed), False if no-op (S2).
    Only marks dirty and records undo when content actually changed.
    """
    if not self.current_doc and self.var_preview_compiled.get():
        return False
    from ui.live_preview import is_legacy_mode, on_dialogue_content_changed
    if is_legacy_mode(self):
        return False
    if getattr(self, "is_box0_active", False):
        return False
    if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
        return False
    if not self._widget_owner_matches("dialogue"):
        return False

    if self.current_doc is not None:
        idx = self.current_box_idx
        if not isinstance(idx, int) or not 0 <= idx < len(self.current_doc.boxes) or self.is_box_locked(idx):
            return False
        if self._flush_quick_edit_session() is False:
            return False
        box = self.current_doc.boxes[idx]
        old_sp = box.speaker
        old_tx = box.clean_text
        new_tx = self.txt_dialogue.get("1.0", "end-1c")
        # S2: guard no-op — dirty/undo/resize/re-tag only on actual change
        if old_tx == new_tx:
            return False
        if not _commit_box_edit(self, idx, box, old_sp, old_tx, new_tx, origin="dialogue"):
            return False
        try:
            self._update_raw_view()
        except Exception as exc:
            if vars(self).get("logger"):
                self.logger.warning("Dialogue", f"Could not refresh raw view: {exc}")
        self._auto_resize_dialogue_box()
        self._highlight_ngui_tags()
        self._highlight_dialogue_matches(scroll_to_first=False)
        self._update_gutter_clean()
        self._update_char_overflow_indicator(new_tx)
        self._refresh_quick_edit_pane()
        on_dialogue_content_changed(self)
        return True
    else:
        old_content = self._plain_text_content
        new_content = self.txt_dialogue.get("1.0", "end-1c")
        # S2: guard no-op
        if old_content == new_content:
            return False
        self.undo_journal.record(
            host.PlainTextDelta(
                file_path=str(self.current_file_path or ""),
                old_content=old_content,
                new_content=new_content,
            ),
            label=f"Edit {self.current_file_path.name if self.current_file_path else 'text'}"
        )
        self._plain_text_content = new_content
        if self.current_file_path and self.current_file_path in self.open_documents:
            self.open_documents[self.current_file_path]["plain_text"] = new_content
        self._mark_document_dirty(self.current_file_path)
        self._auto_resize_dialogue_box()
        self._highlight_ngui_tags()
        self._highlight_dialogue_matches(scroll_to_first=False)
        self._update_gutter_clean()
        self._update_char_overflow_indicator(new_content)
        return True


def _on_box0_metadata_edited(self) -> bool:
    """Triggered on keystroke when editing Episode Title, Subtitle, or Synopsis in Box 0. Returns True if mutated (BUG-30)."""
    if not self.current_doc or not self.current_doc.has_metadata():
        return False
    if not getattr(self, "is_box0_active", False):
        return False
    if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
        return False
    if hasattr(self, "panel_box0_metadata") and not self._is_widget_packed(self.panel_box0_metadata):
        return False
    if not self._widget_owner_matches("box0"):
        return False
    self._flush_quick_edit_session()
    meta = self.current_doc.get_metadata()
    old_title = meta.get("title", "")
    old_subtitle = meta.get("subtitle", "")
    old_summary = meta.get("summary", "")

    new_title = self.var_box0_title.get()
    new_subtitle = self.var_box0_subtitle.get()
    new_summary = self.txt_box0_summary.get("1.0", "end-1c")

    if (old_title, old_subtitle, old_summary) != (new_title, new_subtitle, new_summary):
        self.undo_journal.record(
            host.MetadataDelta(
                file_path=str(self.current_file_path or ""),
                old_title=old_title,
                new_title=new_title,
                old_subtitle=old_subtitle,
                new_subtitle=new_subtitle,
                old_summary=old_summary,
                new_summary=new_summary,
            ),
            label="Edit story metadata (Box 0)"
        )
        self.current_doc.set_metadata(title=new_title, subtitle=new_subtitle, summary=new_summary)
        self._mark_document_dirty(self.current_file_path)
        if hasattr(self, "_card_widgets") and -1 in self._card_widgets:
            c0_txt = self._card_widgets[-1].get("txt")
            if c0_txt and c0_txt.winfo_exists():
                c0_txt.delete("1.0", host.tk.END)
                c0_txt.insert("1.0", new_summary)
        self._update_box0_char_counter()
        self._update_char_overflow_indicator()
        self._update_raw_view()
        return True
    return False


def on_clear_dialogue_skeleton(self) -> None:
    """Clear all dialogue text across all boxes, keeping speaker names and skeleton intact."""
    if not self.current_doc or not self.current_doc.boxes:
        self.show_toast("No story document loaded")
        return
    if self._reject_unsupported_structural_op("Clear dialogue skeleton"):
        return
    total = len(self.current_doc.boxes)
    ans = host.messagebox.askyesno(
        "Clear Dialogue Skeleton",
        f"Clear all dialogue text across all {total} boxes?\n\n"
        "This preserves speaker names, tags, and box timing while resetting dialogue to blank for a fresh translation pass.\n\n"
        "This operation can be undone via Ctrl+Z."
    )
    if not ans:
        return

    cleared_count = 0
    preserved_count = 0
    self._flush_quick_edit_session()
    self.undo_journal.begin_batch("Clear Dialogue Skeleton")
    try:
        for i, box in enumerate(self.current_doc.boxes):
            if self.is_box_locked(i):
                preserved_count += 1
                continue
            if box.clean_text:
                old_sp = box.speaker
                old_tx = box.clean_text
                box_uid = box.uid
                try:
                    self.current_doc.inject_box(i, old_sp, "")
                except Exception as e:
                    self.logger.exception(f"Failed to clear box {i}:", exc=e)
                    continue

                self.undo_journal.record(
                    host.BoxEditDelta(
                        box_index=i,
                        old_speaker=old_sp,
                        new_speaker=old_sp,
                        old_text=old_tx,
                        new_text="",
                        file_path=str(self.current_file_path) if self.current_file_path else "",
                        box_uid=box_uid,
                        source="clear",
                    )
                )
                self._modified_boxes.add(i)
                self._track_modified_box_uid(i)
                cleared_count += 1
    finally:
        self.undo_journal.end_batch()

    if cleared_count > 0:
        self._mark_document_dirty(self.current_file_path)
        self._dirty_state_changed()
        self._update_views()

    msg = f"Cleared dialogue skeleton for {cleared_count} boxes"
    if preserved_count > 0:
        msg += f" (preserved {preserved_count} locked)"
    self.show_toast(f"✓ {msg}")
    self.lbl_status.config(text=f"{msg}.")
