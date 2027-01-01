"""Raw commands, selection, and text, card and box clipboard operations."""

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
    if not self._flush_active_widget():
        return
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


def on_apply_raw_commands(
    self,
    *,
    confirm: bool = True,
    preserve_draft_on_error: bool = False,
) -> bool:
    """Confirm, validate, and atomically commit whole-file Raw Commands v2 edits (FEAT-11 / S04-B06/B07)."""
    if not self.current_doc:
        return False
    if self._flush_quick_edit_session() is False:
        return False
    if confirm:
        confirmed = host.messagebox.askyesno(
            "Apply Raw Commands",
            "Applying Raw Commands will replace all workspace records for the current document.\n\n"
            "Do you want to validate and apply these changes?",
            parent=self,
        )
        if not confirmed:
            return False

    raw_text = self.txt_raw.get("1.0", "end-1c")
    try:
        candidate = self._parse_and_validate_raw_v2(raw_text)
    except Exception as exc:
        if not preserve_draft_on_error:
            self._exit_raw_edit_mode(refresh=True)
        host.messagebox.showerror(
            "Raw Commands Validation Error",
            f"Failed to parse or validate Raw Commands v2 script:\n\n{exc}\n\n"
            + (
                "No changes were applied; Raw Commands draft has been preserved."
                if preserve_draft_on_error
                else "No changes were applied; Raw Commands has been reverted."
            ),
            parent=self,
        )
        if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
            self.lbl_status.config(text=f"Raw Commands error: {exc}")
        return False

    # Snapshot pre-edit state before mutating
    old_records = host.copy.deepcopy(self.current_doc.records)
    old_removed = set(self.current_doc.removed_records)
    old_box_idx = int(getattr(self, "current_box_idx", 0))
    old_is_box0 = bool(getattr(self, "is_box0_active", False))
    old_locked_uids = set(getattr(self, "_locked_box_uids", set()))
    old_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}))
    old_mod_uids = set(getattr(self, "_modified_box_uids", set()))
    old_selected_boxes = set(getattr(self, "_selected_boxes", set()) or ())
    old_adv_proj = vars(self).get("_adv_projection")
    had_adv_raw_replaced = hasattr(self.current_doc, "_adv_raw_replaced")
    old_adv_raw_replaced = getattr(self.current_doc, "_adv_raw_replaced", False)

    old_boxes_snap = list(self.current_doc.boxes)
    old_box_uids = {host._get_box_uid(b) for b in old_boxes_snap if host._get_box_uid(b) is not None}
    stable_locks = host.get_document_stable_locks(self.current_doc, old_locked_uids, old_jp_by_uid)
    old_jp_by_ordinal = {
        i: old_jp_by_uid.get(host._get_box_uid(b))
        for i, b in enumerate(old_boxes_snap)
    }
    old_clean_by_ordinal = {i: b.clean_text for i, b in enumerate(old_boxes_snap)}

    open_k = None
    old_entry_snap = None
    if self.current_file_path and hasattr(self, "open_documents"):
        open_k = (
            self._find_open_doc_key(self.current_file_path)
            if hasattr(self, "_find_open_doc_key")
            else host.Path(self.current_file_path).resolve()
        )
        if open_k and open_k in self.open_documents and isinstance(self.open_documents[open_k], dict):
            ent = self.open_documents[open_k]
            old_entry_snap = {
                "locked_box_uids": set(ent.get("locked_box_uids", set())),
                "original_jp_by_uid": dict(ent.get("original_jp_by_uid", {})),
                "modified_box_uids": set(ent.get("modified_box_uids", set())),
                "selected_boxes": set(ent.get("selected_boxes", set())),
            }

    outgoing_uids: Set[int] = set()
    try:
        with host._document_edit_checkpoint(self), self.undo_journal.batch(
            "Edit Raw Commands", file_path=self.current_file_path
        ):
            self._adv_projection = None
            self.current_doc._adv_raw_replaced = True
            self.current_doc.records = host.copy.deepcopy(candidate.records)
            self.current_doc.removed_records = set()
            self.current_doc._rebuild_boxes()

            new_box_uids = {
                host._get_box_uid(b)
                for b in (self.current_doc.boxes or ())
                if host._get_box_uid(b) is not None
            }
            outgoing_uids = (old_box_uids | set(old_jp_by_uid.keys())) - new_box_uids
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
            new_mod_uids = set(getattr(self, "_modified_box_uids", set()))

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
                    old_modified_uids=old_mod_uids,
                    new_modified_uids=new_mod_uids,
                ),
                label="Edit Raw Commands",
            )
    except Exception as exc:
        self._adv_projection = old_adv_proj
        if had_adv_raw_replaced:
            self.current_doc._adv_raw_replaced = old_adv_raw_replaced
        elif hasattr(self.current_doc, "_adv_raw_replaced"):
            try:
                delattr(self.current_doc, "_adv_raw_replaced")
            except Exception:
                self.current_doc._adv_raw_replaced = False
        self._selected_boxes = old_selected_boxes
        if open_k is not None and old_entry_snap is not None and open_k in getattr(self, "open_documents", {}):
            self.open_documents[open_k].update(old_entry_snap)
        sync_mgr = getattr(self, "sync_manager", None)
        if sync_mgr is not None:
            added_uids = set(getattr(self, "_original_jp_by_uid", {}).keys()) - set(old_jp_by_uid.keys())
            if added_uids and hasattr(sync_mgr, "unregister_jp_keys"):
                try:
                    sync_mgr.unregister_jp_keys(added_uids)
                except Exception:
                    pass
            for uid, jp_txt in old_jp_by_uid.items():
                if jp_txt:
                    try:
                        sync_mgr.register_jp_key(uid, jp_txt)
                    except Exception:
                        pass
        if getattr(self, "logger", None):
            self.logger.exception("Applying Raw Commands failed; rolled back document:", exc)
        if hasattr(self, "set_status"):
            self.set_status(f"Apply Raw Commands failed (rolled back): {exc}", is_error=True)
        host.messagebox.showerror(
            "Raw Commands Apply Error",
            f"Could not commit Raw Commands changes:\n\n{exc}\n\nDocument state was rolled back.",
            parent=self,
        )
        return False

    if outgoing_uids and hasattr(self, "sync_manager") and self.sync_manager is not None:
        if hasattr(self.sync_manager, "unregister_jp_keys"):
            self.sync_manager.unregister_jp_keys(outgoing_uids)
    if open_k is not None and open_k in getattr(self, "open_documents", {}):
        ent = self.open_documents[open_k]
        ent["locked_box_uids"] = set(getattr(self, "_locked_box_uids", set()))
        ent["original_jp_by_uid"] = dict(getattr(self, "_original_jp_by_uid", {}))
        ent["modified_box_uids"] = set(getattr(self, "_modified_box_uids", set()))

    self._mark_document_dirty(self.current_file_path)
    self._invalidate_doc_glossary_by_path(self.current_file_path, reassign_active=True)
    self._exit_raw_edit_mode(refresh=False)
    self._update_views()
    self._sync_clean_view_to_current_box()
    self._dirty_state_changed()
    if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
        self.lbl_status.config(text="Applied Raw Commands v2 changes.")
    self.logger.info("Edit", "Applied Raw Commands v2 edits.")
    return True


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
    if self.current_doc:
        self._on_select_all_boxes()
    elif self.var_continuous_view.get():
        if hasattr(self, "txt_continuous") and self.txt_continuous.winfo_exists():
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
    """Copy text from focused Text selection (including read-only viewers) or active editor."""
    target = None
    try:
        focused = self.focus_get()
        if isinstance(focused, host.tk.Text) and focused.winfo_exists() and focused.tag_ranges("sel"):
            target = focused
    except Exception:
        target = None
    if target is None:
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


def _on_card_paste_caret(self, box_idx: int, txt_widget: host.tk.Text) -> str:
    """Intercept paste on card editors to perform caret-aware paste or CSIF handling."""
    clip_text = self.safe_clipboard_get()
    if not clip_text:
        return ""

    if self._is_glossary_armed() and host.has_glossary_envelope(clip_text):
        self.on_paste_glossary_response(script_text=clip_text, source_label="Card Clipboard")
        return "break"

    if host.sniff_format(clip_text) == "csif":
        self._handle_editor_csif_paste(txt_widget, clip_text)
        return "break"

    if "\n\n\n" not in clip_text:
        return ""

    chunks = clip_text.split("\n\n\n")
    if len(chunks) <= 1:
        return ""

    if self._is_glossary_armed():
        chunk_leaks = []
        for ci, ch_txt in enumerate(chunks):
            chunk_leaks.extend(host.scan_xu003_text(ch_txt, location=f"CardPaste chunk {ci + 1}"))
        if chunk_leaks:
            summary = host.format_xu003_summary(chunk_leaks)
            host.messagebox.showerror(
                "Placeholder Leak Blocked",
                f"Cannot paste multi-box text containing glossary placeholder tokens:\n\n{summary}",
                parent=self,
            )
            return "break"

    try:
        sel_ranges = txt_widget.tag_ranges("sel")
        if sel_ranges:
            head = txt_widget.get("1.0", sel_ranges[0])
            tail = txt_widget.get(sel_ranges[1], "end-1c")
        else:
            ins = txt_widget.index("insert")
            head = txt_widget.get("1.0", ins)
            tail = txt_widget.get(ins, "end-1c")
    except Exception:
        head = txt_widget.get("1.0", "end-1c")
        tail = ""

    if not self.current_doc or not self.current_doc.boxes:
        return "break"

    # Check if all target boxes are locked (Technical Guard 2 / BUG-10)
    total_boxes = len(self.current_doc.boxes)
    targets_to_mutate = []
    for offset in range(len(chunks)):
        t_idx = box_idx + offset
        if t_idx < total_boxes:
            if not self.is_box_locked(t_idx):
                targets_to_mutate.append(t_idx)
        else:
            targets_to_mutate.append(t_idx)

    if not targets_to_mutate:
        self.show_toast("🔒 All target dialogue boxes are locked against edits.")
        return "break"

    mutated_count = 0
    structural_inserted = False
    self._flush_quick_edit_session()
    self._sync_modified_uids_from_indices()
    sel_uids, box0_sel = self._snapshot_selected_box_uids()
    self.undo_journal.begin_batch("Multi-box Delimiter Paste")
    try:
        if not self.is_box_locked(box_idx):
            b0 = self.current_doc.boxes[box_idx]
            first_text = head + chunks[0]
            self.current_doc.inject_box(box_idx, None, first_text)
            self.undo_journal.record(
                host.BoxEditDelta(
                    box_index=box_idx,
                    old_speaker=b0.speaker,
                    new_speaker=b0.speaker,
                    old_text=b0.clean_text,
                    new_text=first_text,
                    file_path=str(self.current_file_path or ""),
                    box_uid=b0.uid,
                    source="paste_caret",
                )
            )
            self._modified_boxes.add(box_idx)
            self._track_modified_box_uid(box_idx)
            if not hasattr(self, "_modified_box_uids"):
                self._modified_box_uids = set()
            b0_uid = host._get_box_uid(self.current_doc.boxes[box_idx])
            if b0_uid is not None:
                self._modified_box_uids.add(b0_uid)
            mutated_count += 1

        for offset, chunk in enumerate(chunks[1:], start=1):
            target_idx = box_idx + offset
            if target_idx < len(self.current_doc.boxes) and self.is_box_locked(target_idx):
                continue
            is_last = (offset == len(chunks) - 1)
            if target_idx < len(self.current_doc.boxes):
                orig_b = self.current_doc.boxes[target_idx]
                orig_text = orig_b.clean_text
                new_text = (chunk + tail + orig_text) if is_last else (chunk + orig_text)
                self.current_doc.inject_box(target_idx, None, new_text)
                self.undo_journal.record(
                    host.BoxEditDelta(
                        box_index=target_idx,
                        old_speaker=orig_b.speaker,
                        new_speaker=orig_b.speaker,
                        old_text=orig_text,
                        new_text=new_text,
                        file_path=str(self.current_file_path or ""),
                        box_uid=orig_b.uid,
                        source="paste_caret",
                    )
                )
                self._modified_boxes.add(target_idx)
                self._track_modified_box_uid(target_idx)
                if not hasattr(self, "_modified_box_uids"):
                    self._modified_box_uids = set()
                ob_uid = host._get_box_uid(self.current_doc.boxes[target_idx])
                if ob_uid is not None:
                    self._modified_box_uids.add(ob_uid)
                mutated_count += 1
            else:
                new_text = (chunk + tail) if is_last else chunk
                snap = host.BoxSnapshot(speaker="", voice_cue="", kind="tag", seg_texts=[new_text])
                inserted_box = self.current_doc.insert_box(target_idx, snap)
                ins_uid = host._get_box_uid(inserted_box)
                if not hasattr(self, "_modified_box_uids"):
                    self._modified_box_uids = set()
                if ins_uid is not None:
                    self._modified_box_uids.add(ins_uid)
                self.undo_journal.record(
                    host.BoxStructuralDelta(
                        op_type="insert",
                        box_index=target_idx,
                        snapshots=[snap],
                        file_path=str(self.current_file_path or ""),
                        jp_keys=[None],
                    )
                )
                self._modified_boxes.add(target_idx)
                self._track_modified_box_uid(target_idx)
                structural_inserted = True
                mutated_count += 1
    finally:
        self.undo_journal.end_batch()

    if mutated_count > 0:
        if structural_inserted:
            self._restore_selected_box_uids(sel_uids, box0_sel)
        if self.current_file_path and hasattr(self, "open_documents") and hasattr(self, "_modified_box_uids"):
            open_k = self._find_open_doc_key(self.current_file_path) if hasattr(self, "_find_open_doc_key") else host.Path(self.current_file_path).resolve()
            if open_k and open_k in self.open_documents:
                self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
        self._resync_box_indices_from_uids()
        self._mark_document_dirty(self.current_file_path)
        self._dirty_state_changed()
        if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
            self._render_continuous_view()
        self._sync_clean_view_to_current_box()
        self.show_toast(f"Pasted across {mutated_count} dialogue box(es)")
    else:
        self.show_toast("🔒 Target dialogue box(es) were locked; no edits applied.")
    return "break"


def on_box_copy(self) -> bool:
    """Copy selected box(es) or current box to box clipboard using CSIF format (Part C.1)."""
    if vars(self).get("subtitle_session"):
        return False
    if not self.current_doc:
        self.show_toast("No story document loaded")
        return False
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
                    return False
                self._box_clipboard = []
                self._box_clipboard_jp_keys = None
                self._box_clipboard_text = meta_csif
                self.show_toast("📋📦 Copied Meta (Dialogue Box #0) metadata (CSIF)")
                self.lbl_status.config(text="Copied Meta (Dialogue Box #0) metadata in CSIF format to clipboard")
                return True
        self.show_toast("No dialogue boxes selected to copy")
        return False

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
        return False

    self._box_clipboard = [self._snapshot_box(self.current_doc.boxes[idx]) for idx in targets]
    orig_jp_map = getattr(self, "_original_jp_by_uid", {}) or {}
    self._box_clipboard_jp_keys = [
        orig_jp_map.get(host._get_box_uid(self.current_doc.boxes[idx]))
        for idx in targets
    ]
    self._box_clipboard_text = csif_str
    self.show_toast(f"📋📦 Copied {len(targets)} dialogue box(es) (CSIF)")
    self.lbl_status.config(text=f"Copied {len(targets)} dialogue box(es) in CSIF format to clipboard")
    return True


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
    if not self._selected_boxes and getattr(self, "is_box0_active", False):
        return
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
    previous = set(self._selected_boxes)
    self._selected_boxes = set(targets)
    if self.on_box_copy() is False:
        self._selected_boxes = previous
        return
    orig_jp_map = getattr(self, "_original_jp_by_uid", None)
    deleted_uids = [host._get_box_uid(self.current_doc.boxes[idx]) for idx in targets]
    deleted_jp_keys = [
        (orig_jp_map.get(uid) if isinstance(orig_jp_map, dict) else None)
        for uid in deleted_uids
    ]

    open_k = None
    old_entry_snap = None
    if self.current_file_path and hasattr(self, "open_documents"):
        open_k = (
            self._find_open_doc_key(self.current_file_path)
            if hasattr(self, "_find_open_doc_key")
            else host.Path(self.current_file_path).resolve()
        )
        if open_k and open_k in self.open_documents and isinstance(self.open_documents[open_k], dict):
            ent = self.open_documents[open_k]
            old_entry_snap = {
                "original_jp_by_uid": dict(ent.get("original_jp_by_uid", {})),
                "modified_box_uids": set(ent.get("modified_box_uids", set())),
                "locked_box_uids": set(ent.get("locked_box_uids", set())),
                "selected_boxes": set(ent.get("selected_boxes", set())),
            }

    try:
        with host._document_edit_checkpoint(self), self.undo_journal.batch(
            "Cut Box(es)", file_path=self.current_file_path
        ):
            deleted_snapshots = self.current_doc.delete_boxes(targets)
            live_jp_map = getattr(self, "_original_jp_by_uid", None)
            for duid in deleted_uids:
                if duid is not None:
                    if isinstance(live_jp_map, dict):
                        live_jp_map.pop(duid, None)
                    if hasattr(self, "_modified_box_uids"):
                        self._modified_box_uids.discard(duid)
                    if hasattr(self, "_locked_box_uids"):
                        self._locked_box_uids.discard(duid)
            self.undo_journal.record(
                host.BoxStructuralDelta(
                    op_type="delete",
                    box_index=targets[0],
                    snapshots=deleted_snapshots,
                    indices=list(targets),
                    file_path=str(self.current_file_path or ""),
                    jp_keys=deleted_jp_keys,
                ),
                label="Cut Box(es)",
            )
    except Exception as exc:
        self._selected_boxes = previous
        if open_k is not None and old_entry_snap is not None and open_k in getattr(self, "open_documents", {}):
            self.open_documents[open_k].update(old_entry_snap)
        if getattr(self, "logger", None):
            self.logger.exception("Box Cut failed; rolled back document:", exc)
        if hasattr(self, "set_status"):
            self.set_status(f"Cut box(es) failed (rolled back): {exc}", is_error=True)
        return

    if hasattr(self, "sync_manager") and self.sync_manager is not None and hasattr(self.sync_manager, "unregister_jp_keys"):
        self.sync_manager.unregister_jp_keys(deleted_uids)
    self._selected_boxes.clear()
    if hasattr(self, "_reset_as_selection_anchor"):
        self._reset_as_selection_anchor()
    var_sel = getattr(self, "var_select_box_mode", None)
    if var_sel is not None and hasattr(var_sel, "set"):
        try:
            var_sel.set(False)
        except Exception:
            pass
    if open_k is not None and open_k in getattr(self, "open_documents", {}):
        ent = self.open_documents[open_k]
        live_jp_map = getattr(self, "_original_jp_by_uid", None)
        if isinstance(live_jp_map, dict):
            ent["original_jp_by_uid"] = dict(live_jp_map)
        if hasattr(self, "_modified_box_uids"):
            ent["modified_box_uids"] = set(self._modified_box_uids)
        if hasattr(self, "_locked_box_uids"):
            ent["locked_box_uids"] = set(self._locked_box_uids)
        ent["selected_boxes"] = set()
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
