"""Box and selection edits, continuation actions, raw commands and clipboard transactions."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from ui.legacy_seam import legacy_host as host


def _exit_raw_edit_mode(self, refresh: bool = True) -> None:
    """Exit Raw Commands edit mode cleanly and restore read-only state (BUG-37)."""
    self._raw_edit_mode = False
    if hasattr(self, "txt_raw") and self.txt_raw.winfo_exists():
        self.txt_raw.config(state="disabled")
    if hasattr(self, "_sync_raw_edit_buttons"):
        self._sync_raw_edit_buttons()
    if refresh:
        self._update_raw_view()


def on_enter_raw_edit_mode(self) -> None:
    """Enter whole-file lossless v2 editing mode in Raw Commands (FEAT-11)."""
    if not self.current_doc:
        self.show_toast("No story document loaded")
        return
    if not bool(getattr(self.current_doc, "supports_raw_commands_edit", True)):
        msg = "Raw Commands editing is not supported for LipSyncOthers bundles."
        self.show_toast(msg)
        self.set_status(msg, is_error=True)
        return
    self._flush_active_widget()
    self._raw_edit_mode = True
    if vars(self).get("adv_inspector"):
        self.adv_inspector.cancel_edit()
    self.txt_raw.config(state="normal")
    self.txt_raw.delete("1.0", host.tk.END)
    self.txt_raw.insert("1.0", self.current_doc.to_v2_text())
    self._sync_raw_edit_buttons()
    if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
        self.lbl_status.config(
            text="Raw Commands Edit Mode (v2) — click Apply Raw to commit or Revert / Cancel to discard."
        )


def on_cancel_raw_edit_mode(self) -> None:
    """Discard Raw Commands v2 edits and return to read-only view."""
    self._exit_raw_edit_mode(refresh=True)
    if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
        self.lbl_status.config(text="Raw Commands edit cancelled.")


def _parse_and_validate_raw_v2(v2_text: str) -> host.StoryDocument:
    """Parse and structurally validate lossless v2 text via binary round-trip (NO-07, DEF-02)."""
    if not isinstance(v2_text, str) or not v2_text.strip():
        raise ValueError("Raw Commands v2 text is empty.")

    lines = [l.rstrip("\r\n") for l in v2_text.splitlines()]
    if lines and lines[0].startswith("#!priconne-story"):
        lines.pop(0)

    from core.story_ast import DEFAULT_CATEGORIES  # local import to avoid top-level churn

    i = 0
    has_record_blocks = False
    while i < len(lines):
        while i < len(lines) and not lines[i].strip():
            i += 1
        if i >= len(lines):
            break
        has_record_blocks = True
        header = lines[i].strip()
        i += 1

        if "#" in header:
            _cmd_name, cid_str = header.split("#", 1)
            if not cid_str.isdigit():
                raise ValueError(f"Invalid numeric command ID in header '{header}'.")
            cid = int(cid_str)
            if not (0 <= cid <= 65535):
                raise ValueError(f"Command ID {cid} out of uint16 range (0..65535) in '{header}'.")
        elif header.startswith("cmd_"):
            cid_str = header[4:]
            if not cid_str.isdigit():
                raise ValueError(f"Invalid numeric command header '{header}'.")
            cid = int(cid_str)
            if not (0 <= cid <= 65535):
                raise ValueError(f"Command ID {cid} out of uint16 range (0..65535) in '{header}'.")
        else:
            if header not in host._AST_INV_CMD_MAP:
                raise ValueError(f"Unknown command name '{header}' without explicit #<id>.")

        while i < len(lines):
            l = lines[i]
            i += 1
            if not l.strip():
                break
            if l in DEFAULT_CATEGORIES and not l.startswith("\\"):
                break
            if l.startswith("\\b64:"):
                host._ast_unescape_arg(l)

    if not has_record_blocks:
        raise ValueError("Raw Commands v2 text contains no command records.")

    candidate = host.StoryDocument.from_v2_text(v2_text)
    if not candidate.records:
        raise ValueError("Parsed v2 document contains zero records.")

    for idx, rec in enumerate(candidate.records):
        if not (0 <= rec.cmd_id <= 65535):
            raise ValueError(f"Record {idx} ({rec.cmd_name}) has out-of-range cmd_id {rec.cmd_id}.")

    binary_bytes = candidate.to_binary()
    roundtrip = host.StoryDocument.from_binary(binary_bytes)
    if len(roundtrip.records) != len(candidate.records):
        raise ValueError(
            f"Binary round-trip record count mismatch ({len(roundtrip.records)} != {len(candidate.records)})."
        )
    for idx, (orig_r, rt_r) in enumerate(zip(candidate.records, roundtrip.records)):
        if orig_r.cmd_id != rt_r.cmd_id:
            raise ValueError(
                f"Binary round-trip cmd_id mismatch at record {idx}: {rt_r.cmd_id} != {orig_r.cmd_id}."
            )
        expected_args = [a if a != "" else " " for a in orig_r.args]
        if rt_r.args != expected_args:
            raise ValueError(
                f"Binary round-trip argument parity mismatch at record {idx} ({orig_r.cmd_name})."
            )
    return candidate


def on_apply_raw_commands(self) -> None:
    """Confirm, validate, and atomically commit whole-file Raw Commands v2 edits (FEAT-11)."""
    if not self.current_doc:
        return
    self._flush_quick_edit_session()
    confirmed = host.messagebox.askyesno(
        "Apply Raw Commands",
        "Applying Raw Commands will replace all workspace records for the current document.\n\n"
        "Do you want to validate and apply these changes?",
        parent=self,
    )
    if not confirmed:
        return

    raw_text = self.txt_raw.get("1.0", "end-1c")
    try:
        candidate = self._parse_and_validate_raw_v2(raw_text)
    except Exception as exc:
        self._exit_raw_edit_mode(refresh=True)
        host.messagebox.showerror(
            "Raw Commands Validation Error",
            f"Failed to parse or validate Raw Commands v2 script:\n\n{exc}\n\n"
            "No changes were applied; Raw Commands has been reverted.",
            parent=self,
        )
        if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
            self.lbl_status.config(text=f"Raw Commands error: {exc}")
        return

    # Snapshot pre-edit state before mutating
    old_records = host.copy.deepcopy(self.current_doc.records)
    old_removed = set(self.current_doc.removed_records)
    old_box_idx = int(getattr(self, "current_box_idx", 0))
    old_is_box0 = bool(getattr(self, "is_box0_active", False))
    old_locked_uids = set(getattr(self, "_locked_box_uids", set()))
    old_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}))

    old_boxes_snap = list(self.current_doc.boxes)
    old_box_uids = {host._get_box_uid(b) for b in old_boxes_snap if host._get_box_uid(b) is not None}
    stable_locks = host.get_document_stable_locks(self.current_doc, old_locked_uids, old_jp_by_uid)
    old_jp_by_ordinal = {
        i: old_jp_by_uid.get(host._get_box_uid(b))
        for i, b in enumerate(old_boxes_snap)
    }
    old_clean_by_ordinal = {i: b.clean_text for i, b in enumerate(old_boxes_snap)}

    # Mutate AST & rebuild Box projection
    self._adv_projection = None
    self.current_doc._adv_raw_replaced = True
    self.current_doc.records = host.copy.deepcopy(candidate.records)
    self.current_doc.removed_records = set()
    self.current_doc._rebuild_boxes()

    # Unregister outgoing UIDs and remap stable locks, modified UIDs & immutable JP keys
    new_box_uids = {host._get_box_uid(b) for b in (self.current_doc.boxes or ()) if host._get_box_uid(b) is not None}
    outgoing_uids = (old_box_uids | set(old_jp_by_uid.keys())) - new_box_uids
    if outgoing_uids and hasattr(self, "sync_manager") and self.sync_manager is not None:
        if hasattr(self.sync_manager, "unregister_jp_keys"):
            self.sync_manager.unregister_jp_keys(outgoing_uids)
    self._remap_locks_and_jp_keys(
        stable_locks,
        old_jp_by_ordinal,
        old_clean_by_ordinal,
        old_boxes=old_boxes_snap,
        old_locked_uids=old_locked_uids,
    )

    # Clamp cursor bounds safely
    if self.current_doc.boxes:
        self.current_box_idx = max(0, min(old_box_idx, len(self.current_doc.boxes) - 1))
    else:
        self.current_box_idx = 0
    self.is_box0_active = bool(old_is_box0 and self.current_doc.has_metadata())

    new_records = host.copy.deepcopy(self.current_doc.records)
    new_locked_uids = set(getattr(self, "_locked_box_uids", set()))
    new_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}))

    # Record single atomic DocumentRecordsDelta
    self.undo_journal.record(
        host.DocumentRecordsDelta(
            file_path=str(self.current_file_path or ""),
            old_records=old_records,
            new_records=new_records,
            old_removed_records=old_removed,
            new_removed_records=set(),
            old_box_idx=old_box_idx,
            new_box_idx=self.current_box_idx,
            old_is_box0=old_is_box0,
            new_is_box0=self.is_box0_active,
            old_locked_uids=old_locked_uids,
            new_locked_uids=new_locked_uids,
            old_jp_by_uid=old_jp_by_uid,
            new_jp_by_uid=new_jp_by_uid,
        ),
        label="Edit Raw Commands",
    )

    self._mark_document_dirty(self.current_file_path)
    self._invalidate_doc_glossary_by_path(self.current_file_path, reassign_active=True)
    self._exit_raw_edit_mode(refresh=False)
    self._update_views()
    self._sync_clean_view_to_current_box()
    self._dirty_state_changed()
    if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
        self.lbl_status.config(text="Applied Raw Commands v2 changes.")
    self.logger.info("Edit", "Applied Raw Commands v2 edits.")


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


def on_copy_script(self) -> None:
    """Copy dialogue across all boxes using CSIF format (Part C.3)."""
    if not self.current_doc or not self.current_doc.boxes:
        self.show_toast("No story document loaded")
        return

    self._commit_widget_edit()
    csif_text = host.serialize(self.current_doc, scope="all", include_metadata="auto")
    if self.safe_clipboard_set(csif_text) is False:
        self.show_toast("Failed to copy script to clipboard", is_error=True)
        self.set_status("Failed to copy script to clipboard (OS clipboard busy).", is_error=True)
        return
    box_count = len(self.current_doc.boxes)
    self.show_toast(f"📋 Copied {box_count} dialogue boxes (CSIF format)")
    self.lbl_status.config(text=f"Copied script ({box_count} dialogue boxes in CSIF format) to clipboard")


def on_select_whole_story(self) -> None:
    """Select whole story / all text across document."""
    if self.var_continuous_view.get():
        if self.current_doc:
            if not self.var_select_box_mode.get():
                self.var_select_box_mode.set(True)
            self._selected_boxes = set(range(len(self.current_doc.boxes)))
            self._reset_as_selection_anchor()
            self._update_select_all_boxes_ui()
            if hasattr(self, "_refresh_as_visible_selection_slots"):
                self._refresh_as_visible_selection_slots()
            self.show_toast(f"Selected all {len(self.current_doc.boxes)} dialogue boxes")
        elif hasattr(self, "txt_continuous") and self.txt_continuous.winfo_exists():
            self.txt_continuous.focus_set()
            self.txt_continuous.tag_add("sel", "1.0", "end-1c")
            self.show_toast("Selected active story")
    else:
        if hasattr(self, "txt_dialogue"):
            self.txt_dialogue.focus_set()
            self.txt_dialogue.tag_add("sel", "1.0", "end-1c")
            self.show_toast("Selected all text in current dialogue box")


def on_text_cut(self) -> None:
    """Cut text in active editor to clipboard and commit immediately."""
    target = self._get_active_text_widget() or self.txt_dialogue
    if self.var_continuous_view.get() and hasattr(self, "_card_widgets") and self.current_box_idx in self._card_widgets:
        target = self._get_card_text_widget(self.current_box_idx)
    self._current_edit_source = "cut"
    try:
        target.event_generate("<<Cut>>")
        self._commit_widget_edit(target)
    except Exception:
        pass
    finally:
        self._current_edit_source = "keyboard"


def on_text_copy(self) -> None:
    """Copy text in active editor to clipboard."""
    target = self._get_active_text_widget() or self.txt_dialogue
    if self.var_continuous_view.get() and hasattr(self, "_card_widgets") and self.current_box_idx in self._card_widgets:
        target = self._get_card_text_widget(self.current_box_idx)
    try:
        target.event_generate("<<Copy>>")
    except Exception:
        pass


def on_text_paste(self) -> None:
    """Paste text in active editor with delimiter-awareness."""
    target = self._get_active_text_widget() or self.txt_dialogue
    idx = self.current_box_idx
    if self.var_continuous_view.get() and hasattr(self, "_card_widgets") and self.current_box_idx in self._card_widgets:
        target = self._get_card_text_widget(self.current_box_idx)
    is_aux_editor = (
        target is getattr(self, "txt_box0_summary", None)
        or target in getattr(self, "_qe_seg_widgets", ())
    )
    res = "" if is_aux_editor else self._on_card_paste_caret(idx, target)
    if res != "break":
        try:
            target.event_generate("<<Paste>>")
        except Exception:
            pass


def _reset_as_selection_anchor(self) -> None:
    """Clear All Script Shift-selection anchor, range, and logical cursor state."""
    self._as_selection_anchor = None
    self._as_shift_range = None
    self._as_shift_cursor = None


def _snapshot_selected_box_uids(self) -> Tuple[Set[int], bool]:
    """Lift valid `_selected_boxes` indices to surviving box UIDs plus Box 0 flag (AUD-03)."""
    raw_sel = getattr(self, "_selected_boxes", None)
    if not isinstance(raw_sel, set) or not raw_sel:
        return set(), False
    doc = getattr(self, "current_doc", None)
    boxes = getattr(doc, "boxes", None) or ()
    uids: Set[int] = set()
    for idx in raw_sel:
        if isinstance(idx, int) and 0 <= idx < len(boxes):
            b_uid = host._get_box_uid(boxes[idx])
            if b_uid is not None:
                uids.add(b_uid)
    return uids, (-1 in raw_sel)


def _restore_selected_box_uids(self, selected_uids: Set[int], box0_selected: bool) -> None:
    """Rebuild `_selected_boxes` from surviving UIDs after structural box mutation (AUD-03)."""
    doc = getattr(self, "current_doc", None)
    remapped: Set[int] = set()
    if doc is not None:
        for idx, box in enumerate(getattr(doc, "boxes", None) or ()):
            b_uid = host._get_box_uid(box)
            if b_uid is not None and b_uid in selected_uids:
                remapped.add(idx)
        if box0_selected and callable(getattr(doc, "has_metadata", None)) and doc.has_metadata():
            remapped.add(-1)
    if hasattr(self, "_selected_boxes"):
        self._selected_boxes = remapped
    if hasattr(self, "_reset_as_selection_anchor"):
        self._reset_as_selection_anchor()
    var_sel = getattr(self, "var_select_box_mode", None)
    if var_sel is not None and hasattr(var_sel, "set"):
        try:
            var_sel.set(bool(remapped))
        except Exception:
            pass
    fp = getattr(self, "current_file_path", None)
    if fp and hasattr(self, "open_documents"):
        open_k = self._find_open_doc_key(fp) if hasattr(self, "_find_open_doc_key") else host.Path(fp).resolve()
        if open_k and open_k in self.open_documents:
            self.open_documents[open_k]["selected_boxes"] = set(remapped)


def _as_apply_shift_range(self, target_idx: int, *, move_pointer: bool) -> None:
    """Apply Excel-like Shift range selection to `target_idx` in All Script (WISH-09)."""
    doc = getattr(self, "current_doc", None)
    if not doc:
        return
    order = host._compute_as_selectable_order(doc)
    if not order or target_idx not in order:
        return
    cur_ptr = -1 if getattr(self, "is_box0_active", False) else self.current_box_idx
    anchor = getattr(self, "_as_selection_anchor", None)
    if anchor is None or anchor not in order:
        anchor = cur_ptr if cur_ptr in order else target_idx
    prev_range = getattr(self, "_as_shift_range", None)
    new_sel, new_range, resolved_anchor = host._compute_as_shift_selection(
        order,
        set(getattr(self, "_selected_boxes", set()) or ()),
        anchor,
        target_idx,
        prev_shift_range=prev_range,
    )
    self._selected_boxes = new_sel
    self._as_selection_anchor = resolved_anchor
    self._as_shift_range = new_range
    self._as_shift_cursor = target_idx
    if hasattr(self, "var_select_box_mode"):
        self.var_select_box_mode.set(bool(self._selected_boxes))
    if move_pointer:
        self._focus_continuous_box(target_idx, move_cursor=True)
    if hasattr(self, "_refresh_as_visible_selection_slots"):
        self._refresh_as_visible_selection_slots()
    if hasattr(self, "_update_dialogue_select_box_ui"):
        self._update_dialogue_select_box_ui()
    if hasattr(self, "_update_select_all_boxes_ui"):
        self._update_select_all_boxes_ui()
    count = len(self._selected_boxes)
    self.show_toast(f"Selected {count} dialogue box{'es' if count != 1 else ''}")


def _on_as_shift_arrow(self, delta: int) -> str:
    """Handle Shift+Up / Shift+Down range selection in All Script, preserving focus across pool recycling."""
    if not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get()):
        return "break"
    doc = getattr(self, "current_doc", None)
    if not doc:
        return "break"
    order = host._compute_as_selectable_order(doc)
    if not order:
        return "break"
    self._flush_quick_edit_session()
    cur_ptr = -1 if getattr(self, "is_box0_active", False) else self.current_box_idx
    active_range = getattr(self, "_as_shift_range", None)
    shift_cursor = getattr(self, "_as_shift_cursor", None)
    if active_range is not None and shift_cursor in order:
        cur_end = shift_cursor
    else:
        cur_end = cur_ptr
    cur_pos = order.index(cur_end) if cur_end in order else 0
    new_pos = max(0, min(len(order) - 1, cur_pos + (1 if delta > 0 else -1)))
    new_idx = order[new_pos]
    if getattr(self, "_as_selection_anchor", None) not in order:
        self._as_selection_anchor = order[cur_pos]
    self._as_apply_shift_range(new_idx, move_pointer=True)

    # Keep keyboard focus anchored on the newly active visible card so sustained
    # Shift+Arrow walks survive virtualized pool recycling.
    focus_target = None
    if new_idx == -1:
        box0 = getattr(self, "_as_box0_card", None)
        if box0 is not None and box0.winfo_exists() and hasattr(box0, "txt_summary"):
            focus_target = box0.txt_summary
    else:
        vis = getattr(self, "_as_visible_cards", {}) or {}
        card = vis.get(new_idx)
        if card is not None and card.winfo_exists() and hasattr(card, "txt_body"):
            focus_target = card.txt_body
    if focus_target is None:
        canvas = getattr(self, "cont_canvas", None)
        if canvas is not None and canvas.winfo_exists():
            focus_target = canvas
    if focus_target is not None:
        try:
            focus_target.focus_set()
        except Exception:
            pass
    return "break"


def _on_as_escape_clear_selection(self) -> Optional[str]:
    """Clear All Script multi-box selection on Escape when cards/canvas have focus."""
    if not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get()):
        return None
    if not getattr(self, "_selected_boxes", None):
        return None
    self._on_deselect_all_boxes()
    return "break"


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

    self._clear_widget_owners()
    try:
        ins_idx = host.insert_continuation_box(doc, source_idx)
    except Exception as exc:
        doc.records = old_records
        doc.removed_records = old_removed
        doc._rebuild_boxes()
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
        and not (getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get())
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

    self._clear_widget_owners()
    next_idx = 0
    try:
        for d_idx in sorted(deletable_indices, reverse=True):
            next_idx = host.delete_artificial_box(doc, d_idx)
    except Exception as exc:
        doc.records = old_records
        doc.removed_records = old_removed
        doc._rebuild_boxes()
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
        and not (getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get())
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


def on_box_copy(self) -> None:
    """Copy selected box(es) or current box to box clipboard using CSIF format (Part C.1)."""
    if vars(self).get("subtitle_session"):
        return
    if not self.current_doc or not self.current_doc.boxes:
        self.show_toast("No story document loaded")
        return
    self._commit_widget_edit()
    sel_set = set(getattr(self, "_selected_boxes", set()) or ())
    box0_active = bool(getattr(self, "is_box0_active", False))
    copy_meta_only = (not sel_set) and box0_active
    if sel_set:
        targets = sorted(sel_set)
    elif box0_active:
        targets = []
    else:
        targets = [self.current_box_idx]
    targets = [idx for idx in targets if 0 <= idx < len(self.current_doc.boxes)]
    if not targets:
        if (copy_meta_only or -1 in sel_set) and self.current_doc.has_metadata():
            meta_csif = host.serialize(self.current_doc, scope="metadata", include_metadata=True)
            if meta_csif:
                if self.safe_clipboard_set(meta_csif) is False:
                    self.show_toast("Failed to copy Meta (Dialogue Box #0) metadata to clipboard", is_error=True)
                    self.set_status("Failed to copy Meta (Dialogue Box #0) metadata (OS clipboard busy).", is_error=True)
                    return
                self._box_clipboard = []
                self._box_clipboard_jp_keys = None
                self._box_clipboard_text = meta_csif
                self.show_toast("📋📦 Copied Meta (Dialogue Box #0) metadata (CSIF)")
                self.lbl_status.config(text="Copied Meta (Dialogue Box #0) metadata in CSIF format to clipboard")
                return
        self.show_toast("No dialogue boxes selected to copy")
        return

    include_meta = True if (-1 in sel_set) else "auto"

    csif_str = host.serialize(
        self.current_doc,
        scope="selection",
        box_indices=targets,
        include_metadata=include_meta
    )

    if self.safe_clipboard_set(csif_str) is False:
        self.show_toast("Failed to copy dialogue box(es) to clipboard", is_error=True)
        self.set_status("Failed to copy dialogue box(es) to clipboard (OS clipboard busy).", is_error=True)
        return

    self._box_clipboard = [self._snapshot_box(self.current_doc.boxes[idx]) for idx in targets]
    orig_jp_map = getattr(self, "_original_jp_by_uid", {}) or {}
    self._box_clipboard_jp_keys = [
        orig_jp_map.get(host._get_box_uid(self.current_doc.boxes[idx]))
        for idx in targets
    ]
    self._box_clipboard_text = csif_str
    self.show_toast(f"📋📦 Copied {len(targets)} dialogue box(es) (CSIF)")
    self.lbl_status.config(text=f"Copied {len(targets)} dialogue box(es) in CSIF format to clipboard")


def on_box_cut(self) -> None:
    """Cut selected box(es) or current box in one undo batch."""
    if vars(self).get("subtitle_session"):
        return
    if not self.current_doc or not self.current_doc.boxes:
        self.show_toast("No story document loaded")
        return
    if self._reject_unsupported_structural_op("Cut dialogue box"):
        return
    self._flush_quick_edit_session()
    raw_targets = sorted(self._selected_boxes) if self._selected_boxes else [self.current_box_idx]
    raw_targets = [idx for idx in raw_targets if 0 <= idx < len(self.current_doc.boxes)]
    if not raw_targets:
        return

    unlocked_targets = [idx for idx in raw_targets if not self.is_box_locked(idx)]
    locked_count = len(raw_targets) - len(unlocked_targets)
    if locked_count > 0:
        self.show_toast(f"🔒 Skipped {locked_count} locked dialogue box(es).")
    if not unlocked_targets:
        return

    self._sync_modified_uids_from_indices()
    targets = unlocked_targets
    self._selected_boxes = set(targets)
    self.on_box_copy()
    orig_jp_map = getattr(self, "_original_jp_by_uid", None)
    deleted_uids = [host._get_box_uid(self.current_doc.boxes[idx]) for idx in targets]
    deleted_jp_keys = [
        (orig_jp_map.get(uid) if isinstance(orig_jp_map, dict) else None)
        for uid in deleted_uids
    ]
    deleted_snapshots = self.current_doc.delete_boxes(targets)
    for duid in deleted_uids:
        if duid is not None:
            if isinstance(orig_jp_map, dict):
                orig_jp_map.pop(duid, None)
            if hasattr(self, "_modified_box_uids"):
                self._modified_box_uids.discard(duid)
            if hasattr(self, "_locked_box_uids"):
                self._locked_box_uids.discard(duid)
    if hasattr(self, "sync_manager") and self.sync_manager is not None and hasattr(self.sync_manager, "unregister_jp_keys"):
        self.sync_manager.unregister_jp_keys(deleted_uids)
    if self.current_file_path and hasattr(self, "open_documents"):
        open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else host.Path(self.current_file_path).resolve()
        if open_k and open_k in self.open_documents:
            if isinstance(orig_jp_map, dict):
                self.open_documents[open_k]["original_jp_by_uid"] = dict(orig_jp_map)
            if hasattr(self, "_modified_box_uids"):
                self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
    self.undo_journal.record(
        host.BoxStructuralDelta(
            op_type="delete",
            box_index=targets[0],
            snapshots=deleted_snapshots,
            indices=list(targets),
            file_path=str(self.current_file_path or ""),
            jp_keys=deleted_jp_keys,
        ),
        label="Cut Box(es)"
    )
    self._selected_boxes.clear()
    if hasattr(self, "_reset_as_selection_anchor"):
        self._reset_as_selection_anchor()
    var_sel = getattr(self, "var_select_box_mode", None)
    if var_sel is not None and hasattr(var_sel, "set"):
        try:
            var_sel.set(False)
        except Exception:
            pass
    if self.current_file_path and hasattr(self, "open_documents"):
        open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else host.Path(self.current_file_path).resolve()
        if open_k and open_k in self.open_documents:
            self.open_documents[open_k]["selected_boxes"] = set()
    self._resync_box_indices_from_uids()
    if self.current_box_idx >= len(self.current_doc.boxes):
        self.current_box_idx = max(0, len(self.current_doc.boxes) - 1)
    self._mark_document_dirty(self.current_file_path)
    self._dirty_state_changed()
    self._update_views()
    self.show_toast(f"✂📦 Cut {len(targets)} dialogue box(es)")


def _clone_box_snapshot(snap: host.BoxSnapshot) -> host.BoxSnapshot:
    """Return an independent deep copy of a BoxSnapshot preserving all 6 fields."""
    return host.BoxSnapshot(
        speaker=snap.speaker,
        voice_cue=snap.voice_cue,
        kind=snap.kind,
        seg_texts=list(snap.seg_texts),
        raw_breaks=list(snap.raw_breaks) if snap.raw_breaks is not None else None,
        extra_args=[list(ea) for ea in snap.extra_args] if snap.extra_args is not None else None,
    )


def _show_box_paste_mode_dialog(
    self,
    block_count: int,
    sp_desc: str,
    selected_targets: List[int],
    total_boxes: int,
    is_box0: bool = False,
) -> Optional[str]:
    """Modal 3-way Paste Box chooser: Insert after Box #N (or before #1 on Box 0), Replace selected, or Cancel."""
    t = self.theme
    dlg = host.tk.Toplevel(self)
    dlg.title("Paste Box(es)")
    dlg.transient(self)
    dlg.resizable(False, False)
    dlg.configure(bg=t["bg_panel"])

    choice: List[Optional[str]] = [None]

    def _choose(val: Optional[str]) -> None:
        choice[0] = val
        host.safe_grab_release(dlg)
        if dlg.winfo_exists():
            dlg.destroy()

    frame = host.tk.Frame(dlg, bg=t["bg_panel"], padx=16, pady=14)
    frame.pack(fill="both", expand=True)

    host.tk.Label(
        frame,
        text=f"Paste {block_count} Box(es) from Clipboard",
        font=("Segoe UI", 11, "bold"),
        fg=t["misora_pink"],
        bg=t["bg_panel"],
    ).pack(anchor="w", pady=(0, 6))

    if is_box0 or total_boxes == 0:
        ins_desc = "before Box #1" if total_boxes > 0 else "at beginning"
    else:
        ins_desc = f"after Box #{self.current_box_idx + 1}"

    sel_count = len(selected_targets)
    has_box0_sel = any(i < 0 for i in selected_targets)
    locked_targets = [i for i in selected_targets if 0 <= i < total_boxes and self.is_box_locked(i)]
    can_replace = (
        total_boxes > 0
        and sel_count > 0
        and not has_box0_sel
        and sel_count == block_count
        and not locked_targets
    )

    notes = [f"Speakers: {sp_desc}"]
    if sel_count == 0:
        notes.append("Select target box(es) first to Replace")
    elif has_box0_sel:
        notes.append("Box 0 (metadata) cannot be replaced.")
    elif sel_count != block_count:
        notes.append(f"Selected {sel_count} boxes, but clipboard contains {block_count} boxes.")
    elif locked_targets:
        locked_str = ", ".join(f"#{i + 1}" for i in locked_targets)
        notes.append(f"Locked target(s) {locked_str} block Replace.")
    else:
        sel_str = ", ".join(f"#{i + 1}" for i in selected_targets[:5])
        if sel_count > 5:
            sel_str += f", ... (+{sel_count - 5})"
        notes.append(f"Replace targets: {sel_str}")

    host.tk.Label(
        frame,
        text="\n".join(notes),
        font=("Segoe UI", 9),
        fg=t["fg_text"],
        bg=t["bg_panel"],
        justify="left",
    ).pack(anchor="w", pady=(0, 12))

    ico_ins = self.get_icon("BoxInsert", (20, 20), dpi_aware=True)
    ico_rep = self.get_icon("BoxReplace", (20, 20), dpi_aware=True)
    setattr(dlg, "_paste_mode_icons", (ico_ins, ico_rep))

    btn_ins_kw: Dict[str, Any] = {}
    if ico_ins is not None:
        btn_ins_kw["image"] = ico_ins
        btn_ins_kw["compound"] = "left"

    btn_ins = host.tk.Button(
        frame,
        text=f"Insert {ins_desc}",
        font=("Segoe UI", 9, "bold"),
        bg=t["highlight_bg"],
        fg=host.best_contrast_fg(t["highlight_bg"]),
        relief="raised",
        bd=1,
        padx=10,
        pady=5,
        cursor="hand2" if bool(getattr(getattr(self, "current_doc", None), "supports_structural_edits", True)) else "arrow",
        state="normal" if bool(getattr(getattr(self, "current_doc", None), "supports_structural_edits", True)) else "disabled",
        command=lambda: _choose("insert"),
        **btn_ins_kw,
    )
    btn_ins.pack(fill="x", pady=2)

    rep_label = (
        f"Replace {sel_count} Selected Box(es)"
        if sel_count > 0
        else "Replace (Select target box(es) first to Replace)"
    )
    btn_rep_kw: Dict[str, Any] = {}
    if ico_rep is not None:
        btn_rep_kw["image"] = ico_rep
        btn_rep_kw["compound"] = "left"

    btn_rep = host.tk.Button(
        frame,
        text=rep_label,
        font=("Segoe UI", 9),
        bg=t["bg_editor"],
        fg=t["fg_text"] if can_replace else t["fg_muted"],
        relief="raised",
        bd=1,
        padx=10,
        pady=5,
        cursor="hand2" if can_replace else "arrow",
        state="normal" if can_replace else "disabled",
        command=lambda: _choose("replace"),
        **btn_rep_kw,
    )
    btn_rep.pack(fill="x", pady=2)

    btn_cancel = host.tk.Button(
        frame,
        text="Cancel",
        font=("Segoe UI", 9),
        bg=t["bg_panel"],
        fg=t["fg_muted"],
        relief="groove",
        bd=1,
        padx=10,
        pady=5,
        cursor="hand2",
        command=lambda: _choose(None),
    )
    btn_cancel.pack(fill="x", pady=(6, 0))

    dlg.bind("<Escape>", lambda e: _choose(None))
    dlg.protocol("WM_DELETE_WINDOW", lambda: _choose(None))
    dlg.update_idletasks()
    try:
        px = self.winfo_rootx() + max(0, (self.winfo_width() - dlg.winfo_width()) // 2)
        py = self.winfo_rooty() + max(0, (self.winfo_height() - dlg.winfo_height()) // 2)
        dlg.geometry(f"+{px}+{py}")
    except Exception:
        pass
    try:
        dlg.grab_set()
        dlg.focus_set()
        self.wait_window(dlg)
    except Exception:
        pass
    return choice[0]


def on_box_paste(self, confirm: bool = True, mode: Optional[str] = None) -> None:
    """Paste box(es) from clipboard: Insert after cursor (or before Box #1 on Box 0) or Replace _selected_boxes (U-01)."""
    if vars(self).get("subtitle_session"):
        return
    if not self.current_doc:
        self.show_toast("No story document loaded")
        return
    self._flush_quick_edit_session()

    clip_text = self.safe_clipboard_get()
    if self._is_glossary_armed() and host.has_glossary_envelope(clip_text):
        self.on_paste_glossary_response(script_text=clip_text, source_label="Box Paste Clipboard", confirm=confirm)
        return
    if getattr(self, "_box_clipboard_text", None) != clip_text:
        self._box_clipboard = None
        self._box_clipboard_text = None
        self._box_clipboard_jp_keys = None

    snaps_to_apply: List[host.BoxSnapshot] = []
    clip_jp_keys: List[Optional[str]] = []
    parsed_meta_only = False
    if getattr(self, "_box_clipboard", None):
        snaps_to_apply = [self._clone_box_snapshot(snap) for snap in self._box_clipboard]
        raw_clip_jp = getattr(self, "_box_clipboard_jp_keys", None)
        if isinstance(raw_clip_jp, list) and len(raw_clip_jp) == len(snaps_to_apply):
            clip_jp_keys = list(raw_clip_jp)
        else:
            clip_jp_keys = [None] * len(snaps_to_apply)
    elif clip_text.strip():
        try:
            result = host.parse(clip_text)
        except Exception as exc:
            self.show_toast(f"Invalid clipboard script: {exc}")
            self.set_status(f"Paste aborted: {exc}", is_error=True)
            return
        parsed_blocks = result.blocks
        if parsed_blocks:
            snaps_to_apply = [
                host.BoxSnapshot(
                    speaker="" if b.is_narration else b.speaker,
                    voice_cue="",
                    kind="tag" if (b.is_narration or not b.speaker) else "print",
                    seg_texts=[b.text],
                )
                for b in parsed_blocks
            ]
            clip_jp_keys = [None] * len(snaps_to_apply)
        elif not result.metadata.is_empty() and self.current_doc.has_metadata():
            parsed_meta_only = True

    if not snaps_to_apply:
        if parsed_meta_only and (mode is None or mode == "replace"):
            self._show_paste_preview_and_apply(
                clip_text, source_label="Box Paste Clipboard", confirm=confirm
            )
            return
        self.show_toast("Dialogue Box clipboard is empty")
        return

    if self._is_glossary_armed():
        box_leaks = []
        for s_idx, snap in enumerate(snaps_to_apply):
            sp_f = host.scan_xu003_text(getattr(snap, "speaker", "") or "", location=f"BoxClipboard[{s_idx + 1}] speaker")
            box_leaks.extend(sp_f)
            for seg_i, st in enumerate(getattr(snap, "seg_texts", ()) or ()):
                box_leaks.extend(host.scan_xu003_text(st or "", location=f"BoxClipboard[{s_idx + 1}] seg[{seg_i}]"))
        if box_leaks:
            summary = host.format_xu003_summary(box_leaks)
            host.messagebox.showerror(
                "Placeholder Leak Blocked",
                f"Cannot paste box(es) containing glossary placeholder tokens:\n\n{summary}",
                parent=self,
            )
            return

    block_count = len(snaps_to_apply)
    first_speakers = [(s.speaker if s.speaker else "(Narration)") for s in snaps_to_apply[:3]]
    sp_desc = ", ".join(first_speakers)
    if block_count > 3:
        sp_desc += f", ... (+{block_count - 3} more)"

    total_boxes = len(self.current_doc.boxes)
    selected_targets = sorted(getattr(self, "_selected_boxes", set()))
    is_box0 = bool(getattr(self, "is_box0_active", False))

    if mode is None:
        if confirm:
            reason, can_paste = host.box_action_state(self)
            if not can_paste:
                self.show_toast(reason or "Cannot paste dialogue boxes here")
                return
            chosen = self._show_box_paste_mode_dialog(
                block_count=block_count,
                sp_desc=sp_desc,
                selected_targets=selected_targets,
                total_boxes=total_boxes,
                is_box0=is_box0,
            )
            if not chosen:
                return
            mode = chosen
        else:
            mode = "replace" if self._is_lipsync_doc(self.current_doc) else "insert"

    if mode == "insert":
        if self._reject_unsupported_structural_op("Insert dialogue box(es)"):
            return
        sel_uids, box0_sel = self._snapshot_selected_box_uids()
        if is_box0 or not self.current_doc.boxes:
            ins_idx = 0
        else:
            ins_idx = self.current_box_idx + 1
        inserted_jp_keys: List[Optional[str]] = []
        pending_jp_regs = []
        try:
            with host._document_edit_checkpoint(self), self.undo_journal.batch(f"Paste {block_count} Box(es)"):
                self._sync_modified_uids_from_indices()
                if not hasattr(self, "_original_jp_by_uid") or self._original_jp_by_uid is None:
                    self._original_jp_by_uid = {}
                for offset, snap in enumerate(snaps_to_apply):
                    target_idx = ins_idx + offset
                    inserted_box = self.current_doc.insert_box(target_idx, snap)
                    new_uid = host._get_box_uid(inserted_box)
                    jp_val = clip_jp_keys[offset] if offset < len(clip_jp_keys) else None
                    inserted_jp_keys.append(jp_val)
                    if new_uid is not None:
                        self._modified_box_uids.add(new_uid)
                        if jp_val:
                            self._original_jp_by_uid[new_uid] = jp_val
                            pending_jp_regs.append((new_uid, jp_val))
                    self._modified_boxes.add(target_idx)
                    self._track_modified_box_uid(target_idx)

                self.undo_journal.record(
                    host.BoxStructuralDelta(
                        op_type="insert",
                        box_index=ins_idx,
                        snapshots=snaps_to_apply,
                        file_path=str(self.current_file_path or ""),
                        jp_keys=inserted_jp_keys,
                    )
                )
        except Exception as exc:
            self.logger.exception("Box Insert paste failed; rolled back document:", exc)
            self.set_status(f"Insert paste failed (rolled back): {exc}", is_error=True)
            return

        if vars(self).get("sync_manager") is not None:
            for new_uid, jp_val in pending_jp_regs:
                self.sync_manager.register_jp_key(new_uid, jp_val)

        if self.current_file_path and hasattr(self, "open_documents"):
            open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else host.Path(self.current_file_path).resolve()
            if open_k and open_k in self.open_documents:
                self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
                self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
        self.is_box0_active = False
        self.current_box_idx = ins_idx + len(snaps_to_apply) - 1
        self._restore_selected_box_uids(sel_uids, box0_sel)
        self._resync_box_indices_from_uids()
        self._mark_document_dirty(self.current_file_path)
        self._dirty_state_changed()
        self._update_views()
        self.show_toast(f"📥📦 Inserted {len(snaps_to_apply)} dialogue box(es)")
        return

    if mode != "replace":
        return

    # Strict Replace Mode Contract (U-01):
    if not selected_targets:
        self.show_toast("No dialogue boxes selected to replace.")
        self.set_status("Paste Replace aborted: no dialogue boxes selected.", is_error=True)
        return

    if any(i < 0 or i >= total_boxes for i in selected_targets):
        self.show_toast("Meta (Dialogue Box #0) cannot be replaced.")
        self.set_status("Paste Replace aborted: Meta (Dialogue Box #0) cannot be replaced.", is_error=True)
        return

    if len(selected_targets) != block_count:
        msg = f"Selected {len(selected_targets)} dialogue boxes, but clipboard contains {block_count} dialogue boxes."
        self.show_toast(msg)
        self.set_status(f"Paste Replace aborted: {msg}", is_error=True)
        return

    locked_list = [i for i in selected_targets if self.is_box_locked(i)]
    if locked_list:
        locked_str = ", ".join(f"#{i + 1}" for i in locked_list)
        msg = f"Dialogue Box(es) {locked_str} are locked. No dialogue boxes replaced."
        self.show_toast(f"🔒 {msg}")
        self.set_status(f"Paste Replace aborted: {msg}", is_error=True)
        return

    # Stage & validate all replacement targets BEFORE mutating any record
    staged_ops: List[Tuple[int, host.BoxSnapshot]] = []
    is_ls_doc = self._is_lipsync_doc(self.current_doc)
    doc_rec_uids = (
        {r.uid for r in self.current_doc.all_records}
        if is_ls_doc
        else {r.uid for r in self.current_doc.records}
    )

    for t_idx, snap in zip(selected_targets, snaps_to_apply):
        if not isinstance(snap, host.BoxSnapshot) or snap.kind not in ("print", "tag", "lipsync") or not snap.seg_texts:
            self.set_status("Paste Replace aborted: invalid BoxSnapshot.", is_error=True)
            self.show_toast("Paste Replace aborted: invalid snapshot")
            return
        t_box = self.current_doc.boxes[t_idx]
        if any(seg.record.uid not in doc_rec_uids for seg in t_box.segs):
            self.set_status("Paste Replace aborted: unowned record in target box.", is_error=True)
            return
        staged_ops.append((t_idx, self._clone_box_snapshot(snap)))

    file_str = str(self.current_file_path or "")
    recorded_deltas: List[host.BoxSnapshotReplaceDelta] = []
    replaced_old_uids: List[int] = []
    pending_jp_regs: List[Tuple[int, str]] = []

    try:
        with host._document_edit_checkpoint(self), self.undo_journal.batch(f"Replace {len(staged_ops)} Box(es)"):
            self._sync_modified_uids_from_indices()
            for t_idx, new_snap in staged_ops:
                old_uid = self.current_doc.boxes[t_idx].uid
                if is_ls_doc:
                    old_snap = self._snapshot_box(self.current_doc.boxes[t_idx])
                    self.current_doc.replace_box(t_idx, new_snap)
                    effective_new_snap = self._snapshot_box(self.current_doc.boxes[t_idx])
                else:
                    old_snap = self.current_doc.replace_box(t_idx, new_snap)
                    effective_new_snap = self._clone_box_snapshot(new_snap)
                new_uid = self.current_doc.boxes[t_idx].uid
                if old_uid is not None:
                    replaced_old_uids.append(old_uid)
                if old_uid in self._original_jp_by_uid:
                    jp_val = self._original_jp_by_uid.pop(old_uid)
                    self._original_jp_by_uid[new_uid] = jp_val
                    if new_uid is not None and jp_val:
                        pending_jp_regs.append((new_uid, jp_val))
                if not hasattr(self, "_modified_box_uids"):
                    self._modified_box_uids = set()
                self._modified_box_uids.discard(old_uid)
                if new_uid is not None:
                    self._modified_box_uids.add(new_uid)
                recorded_deltas.append(
                    host.BoxSnapshotReplaceDelta(
                        box_index=t_idx,
                        old_snapshot=old_snap,
                        new_snapshot=effective_new_snap,
                        file_path=file_str,
                        box_uid=None,
                        source="box_replace",
                    )
                )
            for delta in recorded_deltas:
                self.undo_journal.record(delta)
    except Exception as exc:
        self.logger.exception("Box Replace paste failed; rolled back document:", exc)
        self.set_status(f"Replace paste failed (rolled back): {exc}", is_error=True)
        self.show_toast("Replace paste failed; document unchanged")
        return

    if hasattr(self, "sync_manager") and self.sync_manager is not None:
        if replaced_old_uids and hasattr(self.sync_manager, "unregister_jp_keys"):
            self.sync_manager.unregister_jp_keys(replaced_old_uids)
        for n_uid, jp_val in pending_jp_regs:
            self.sync_manager.register_jp_key(n_uid, jp_val)

    if self.current_file_path and hasattr(self, "open_documents"):
        open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else host.Path(self.current_file_path).resolve()
        if open_k and open_k in self.open_documents:
            self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
            self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)

    self.is_box0_active = False
    self.current_box_idx = staged_ops[-1][0]
    self._resync_box_indices_from_uids()
    self._mark_document_dirty(self.current_file_path)
    self._dirty_state_changed()
    self._update_views()

    msg = f"Replaced {len(recorded_deltas)} dialogue box(es)"
    self.show_toast(f"🔄📦 {msg}")
    self.lbl_status.config(text=msg)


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
        if getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get():
            cur_tx = box.clean_text
        elif (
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
    elif getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get():
        if resolved_box is not None:
            self._render_dialogue_preview_frame(updated_sp, resolved_box.clean_text)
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
        and not (getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get())
        and hasattr(self, "txt_dialogue")
        and self.txt_dialogue.winfo_exists()
    ):
        self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
    dual = getattr(self, "_dual_view_controller", None)
    if dual is not None:
        dual.refresh_source()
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
    if getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get():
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


def _on_dialogue_edited(self) -> bool:
    """Triggered on every keystroke in the single-box Game Display dialogue editor.

    Returns True if a real mutation occurred (content changed), False if no-op (S2).
    Only marks dirty and records undo when content actually changed.
    """
    if self.var_preview_compiled.get():
        return False
    if getattr(self, "is_box0_active", False):
        return False
    if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
        return False
    if not self._widget_owner_matches("dialogue"):
        return False

    if self.current_doc and self.current_doc.boxes:
        self._flush_quick_edit_session()
        idx = self.current_box_idx
        box = self.current_doc.boxes[idx]
        old_sp = box.speaker
        old_tx = box.clean_text
        new_tx = self.txt_dialogue.get("1.0", "end-1c")
        # S2: guard no-op — dirty/undo only on actual change
        if old_tx == new_tx:
            self._auto_resize_dialogue_box()
            self._highlight_ngui_tags()
            self._highlight_dialogue_matches()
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
        self._highlight_dialogue_matches()
        self._update_gutter_clean()
        self._update_char_overflow_indicator(new_tx)
        self._refresh_quick_edit_pane()
        return True
    else:
        old_content = self._plain_text_content
        new_content = self.txt_dialogue.get("1.0", "end-1c")
        # S2: guard no-op
        if old_content == new_content:
            self._auto_resize_dialogue_box()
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
        self._highlight_dialogue_matches()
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
                    self.logger.exception(f"Failed to clear box {i}:", e)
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
