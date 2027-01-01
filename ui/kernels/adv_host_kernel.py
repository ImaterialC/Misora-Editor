"""Native ADV, speaker and dialogue controls, Quick Edit and calibrated rulers."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from ui.legacy_seam import is_alt_modifier, legacy_host as host


def _commit_adv_change(app, delta, *, label=None, reverse=False):
    """Commit a checked proposal, or replay an already popped local operation."""
    path = host.Path(delta.file_path).resolve()
    doc = app.current_doc
    entry = app.open_documents[path]
    journal = app.undo_journal
    local = delta.native_adv_override
    dirty = app.is_dirty, entry.get("dirty")
    had_dirty = "dirty" in entry
    if local is not None:
        records, boxes, breaks = doc.records[:], doc.boxes, doc.break_char
        removed = doc.removed_records.copy()
        original_shape = host.adv_edits._shape(doc)
    else:
        _, target, argument = delta.native_adv
    if label is not None:
        # Publication may evict an old op and clear redo before a checkpoint fails.
        with journal._lock:
            state = journal._get_state(path)
            history = state.undo_stack[:], state.redo_stack[:], state.revision, journal._last_active_file
    try:
        if local is not None:
            doc.records[:] = host.adv_edits.local_override_records(doc, local[2], reverse)
            doc._rebuild_boxes()
            if not host.adv_edits.local_result_matches(doc, delta, reverse, original_shape):
                raise ValueError("Live override differs from the verified projection")
        else:
            doc.records[target.row].args[0] = argument
        app._mark_document_dirty(path)
        if label is not None:
            journal.record_native_adv(delta, label)
        if local is not None or str(path) in app._saved_state_checkpoints:
            app._evaluate_checkpoints_for_op(host.UndoOperation(label or "Local ADV", 0, [delta]))
    except Exception:
        if local is not None:
            doc.records[:] = records
            doc.boxes, doc.break_char = boxes, breaks
            doc.removed_records.clear()
            doc.removed_records.update(removed)
        else:
            doc.records[target.row].args[0] = target.args[0]
        app.is_dirty, entry["dirty"] = dirty
        if not had_dirty:
            entry.pop("dirty")
        if label is not None:
            with journal._lock:
                state.undo_stack, state.redo_stack, state.revision, journal._last_active_file = history
        # History replay leaves the failed pop to the caller's normal restoration.
        raise
    finally:
        app._adv_projection = app._clean_metrics = None
    doc._adv_outstanding = True


def _assign_speaker_to_current_box(self, new_speaker: str) -> None:
    if getattr(self, "is_box0_active", False):
        return
    self.speaker_var.set(new_speaker)
    self._commit_speaker_edit(source="menu")


def _append_speaker_attribute(self, attr_suffix: str) -> None:
    cur = self.speaker_var.get().strip()
    new_val = f"{cur}{attr_suffix}" if cur else attr_suffix
    self.speaker_var.set(new_val)
    self._on_speaker_edited()
    self.show_toast(f"Updated speaker: {new_val}")


def _prompt_append_speaker_attribute(self) -> None:
    """Modal prompt to append a custom attribute/variant to current speaker."""
    t = self.theme
    dlg = host.tk.Toplevel(self)
    dlg.title("Append Speaker Attribute")
    dlg.geometry("380x150")
    dlg.resizable(False, False)
    dlg.transient(self)
    dlg.grab_set()
    dlg.configure(bg=t["bg_panel"])
    host.apply_window_icon(dlg)

    host.tk.Label(dlg, text="Enter Attribute (e.g. （サマー） or (Summer)):", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=host.best_contrast_fg(t["bg_panel"])).pack(padx=14, pady=(14, 6), anchor="w")
    var_attr = host.tk.StringVar(master=dlg, value="（サマー）")
    ent = host.tk.Entry(dlg, textvariable=var_attr, font=("Segoe UI", 10), bg=t["bg_editor"], fg=host.best_contrast_fg(t["bg_editor"]))
    ent.pack(fill="x", padx=14, pady=4)
    ent.focus_set()
    ent.select_range(0, host.tk.END)

    btn_row = host.tk.Frame(dlg, bg=t["bg_panel"])
    btn_row.pack(fill="x", padx=14, pady=10)

    def _safe_close(_e: Optional[host.tk.Event] = None):
        host.safe_grab_release(dlg)
        dlg.destroy()

    def _commit():
        val = var_attr.get().strip()
        if val:
            self._append_speaker_attribute(val)
        _safe_close()

    dlg.protocol("WM_DELETE_WINDOW", _safe_close)
    dlg.bind("<Escape>", _safe_close)
    ent.bind("<Return>", lambda e: _commit())
    host.ttk.Button(btn_row, text="Append", style="Pink.TButton", command=_commit).pack(side="right", padx=(4, 0))
    host.ttk.Button(btn_row, text="Cancel", style="TButton", command=_safe_close).pack(side="right")


def _on_card_focus_in(self, box_idx: int) -> None:
    """Update active indicators and controls when a Box Card gains focus."""
    if getattr(self, "_suppress_continuous_events", False) or not self.current_doc:
        return

    self.is_box0_active = (box_idx == -1)
    if box_idx != -1 and 0 <= box_idx < len(self.current_doc.boxes):
        self.current_box_idx = box_idx

    self._highlight_active_card_header(box_idx)
    self._sync_header_controls_for_card(box_idx)
    self._update_raw_view()


def _sync_header_controls_for_card(self, box_idx: int) -> None:
    """Sync top ribbon controls (speaker, voice cue, box counter) to active card."""
    host.sync_box_actions(self)
    if not self.current_doc:
        return
    total = len(self.current_doc.boxes) if self.current_doc.boxes else 0
    if box_idx == -1:
        self.speaker_var.set("")
        self._speaker_ac_user_typed = False
        if hasattr(self, "entry_speaker"):
            self.entry_speaker.config(state="disabled")
        if hasattr(self, "btn_speaker_dropdown"):
            self.btn_speaker_dropdown.config(state="disabled")
        host.sync_pa01_nav_capsule(self, 0, total, True)
        host.update_voice_cue_badge(self, "", 0)
        if hasattr(self, "btn_lock_box") and self.btn_lock_box.winfo_exists():
            lock_bg = self.theme["bg_panel"]
            lock_fg = host.best_contrast_fg(lock_bg, self.theme["fg_text"], "#ffffff")
            ico_lock = host.load_pa01_icon(self, "lock_open", bg_hex=lock_bg)
            lock_kw = {"text": "🔓", "bg": lock_bg, "fg": lock_fg, "bd": 0, "relief": "flat", "highlightthickness": 0}
            if ico_lock is not None:
                lock_kw["image"] = ico_lock
                lock_kw["compound"] = "none"
                self.btn_lock_box._pa01_icon_ref = ico_lock
            self.btn_lock_box.config(**lock_kw)
        if hasattr(self, "btn_prev"):
            self.btn_prev.config(state="disabled")
        if hasattr(self, "btn_next"):
            self.btn_next.config(state="normal" if total > 0 else "disabled")
    elif 0 <= box_idx < total:
        box = self.current_doc.boxes[box_idx]
        self._sync_speaker_controls_for_doc(self.current_doc, box)
        self._speaker_ac_user_typed = False
        host.sync_pa01_nav_capsule(self, box_idx, total, False)
        if hasattr(self, "lbl_voice_cue"):
            host.update_voice_cue_badge(self, box.voice_cue, len(box.segs))
        if hasattr(self, "lbl_segs_badge"):
            self.lbl_segs_badge.config(text="")
        if hasattr(self, "btn_lock_box") and self.btn_lock_box.winfo_exists():
            is_locked = box_idx in self._locked_boxes
            lock_bg = self.theme["accent_yellow"] if is_locked else self.theme["bg_panel"]
            lock_fg = host.best_contrast_fg(lock_bg, self.theme["fg_text"], "#ffffff")
            ico_lock = host.load_pa01_icon(self, "lock_closed" if is_locked else "lock_open", bg_hex=lock_bg, size=(18, 18))
            lock_kw = {"text": "🔒" if is_locked else "🔓", "bg": lock_bg, "fg": lock_fg, "bd": 0, "relief": "flat", "highlightthickness": 0}
            if ico_lock is not None:
                lock_kw["image"] = ico_lock
                lock_kw["compound"] = "none"
                self.btn_lock_box._pa01_icon_ref = ico_lock
            self.btn_lock_box.config(**lock_kw)
        if hasattr(self, "btn_prev"):
            can_prev = (box_idx > 0) or (self.current_doc and self.current_doc.has_metadata())
            self.btn_prev.config(state="normal" if can_prev else "disabled")
        if hasattr(self, "btn_next"):
            self.btn_next.config(state="normal" if box_idx < total - 1 else "disabled")

    if hasattr(self, "_refresh_raw_text_panel"):
        self._refresh_raw_text_panel()


def _copy_single_card_dialogue(self, box_idx: int) -> None:
    """Copy dialogue from a single Box Card to clipboard."""
    if self.current_doc and 0 <= box_idx < len(self.current_doc.boxes):
        text = self.current_doc.boxes[box_idx].clean_text
        self.clipboard_clear()
        self.clipboard_append(text)
        self.show_toast(f"📋 Copied dialogue from Dialogue Box #{box_idx + 1}")


def _card_shortcut_wrap(self, w: host.tk.Text, open_t: str, close_t: str) -> None:
    """Wrap selected text in card editor with NGUI tags."""
    try:
        sel_first = w.index("sel.first")
        sel_last = w.index("sel.last")
        txt = w.get(sel_first, sel_last)
        w.delete(sel_first, sel_last)
        w.insert(sel_first, f"{open_t}{txt}{close_t}")
    except host.tk.TclError:
        w.insert(host.tk.INSERT, f"{open_t}{close_t}")
    self._commit_widget_edit(w)


def _reset_speaker_pin(self, notify: bool = False) -> None:
    """Clear pinned speaker state and restore button visual styling."""
    was_pinned = bool(getattr(self, "_is_speaker_pinned", False))
    self._is_speaker_pinned = False
    self._pinned_speaker_name = None
    if hasattr(self, "btn_pin_speaker") and self.btn_pin_speaker.winfo_exists():
        t = self.theme
        btn_bg = t.get("bg_panel", "#faf8fe")
        ico_pin = self.get_icon("pin", (16, 16), dpi_aware=True)
        pin_kw = {"bg": btn_bg, "relief": "flat"}
        if ico_pin is not None:
            pin_kw["image"] = ico_pin
            pin_kw["compound"] = "none"
            self.btn_pin_speaker._pa01_icon_ref = ico_pin
            self.ico_pin = ico_pin
        self.btn_pin_speaker.config(**pin_kw)
    if notify and was_pinned:
        self.show_toast("Speaker Unpinned")


def _on_toggle_pin_speaker(self) -> None:
    """Toggle persistent speaker pinning (captures canonical speaker identity; U-02)."""
    if self._is_speaker_pinned:
        self._reset_speaker_pin(notify=True)
        return
    if not self.current_doc or not self.current_doc.boxes:
        self.show_toast("No story document loaded")
        return
    if getattr(self, "is_box0_active", False):
        captured = ""
    elif 0 <= self.current_box_idx < len(self.current_doc.boxes):
        captured = self.current_doc.boxes[self.current_box_idx].speaker
    else:
        captured = ""
    self._is_speaker_pinned = True
    self._pinned_speaker_name = captured
    t = self.theme
    if hasattr(self, "btn_pin_speaker") and self.btn_pin_speaker.winfo_exists():
        pin_bg = t["highlight_bg"]
        ico_pin = self.get_icon("pin", (16, 16), dpi_aware=True)
        pin_kw = {"bg": pin_bg, "relief": "sunken"}
        if ico_pin is not None:
            pin_kw["image"] = ico_pin
            pin_kw["compound"] = "none"
            self.btn_pin_speaker._pa01_icon_ref = ico_pin
            self.ico_pin = ico_pin
        self.btn_pin_speaker.config(**pin_kw)
    disp = captured if captured else "(Narration)"
    self.show_toast(f"📌 Speaker Pinned: '{disp}' locked for Next/Prev & New Dialogue Box")


def _on_size_dropdown_clicked(self) -> None:
    """Inspect native size first. Inline markup remains an explicit legacy choice."""
    previous = getattr(self, "_size_menu", None)
    if previous is not None:
        previous.destroy()
    menu = self._size_menu = host.tk.Menu(self, tearoff=0)
    state = self._current_adv_state()
    if state is not None:
        self.adv_inspector.populate_menu(menu, size_only=True)
        menu.add_separator()
    legacy = host.tk.Menu(menu, tearoff=0)
    for title, value in (("Small (80%)", "80%"), ("Large (130%)", "130%"),
                         ("Extra Large / Roar (160%)", "160%"), ("Huge (200%)", "200%"),
                         ("Close size tag", None)):
        legacy.add_command(label=title, command=lambda size=value: self.on_insert_font_size(size))
    menu.add_cascade(label="Inline size (Legacy)", menu=legacy)
    from ui.dark_menubar import popup
    popup(menu, self.btn_size.winfo_rootx(),
          self.btn_size.winfo_rooty() + self.btn_size.winfo_height())


def on_insert_font_size(self, size_val: Optional[str]) -> None:
    """Insert font size tags (<size=...>...</size>) around selection or at caret."""
    if not getattr(self, "is_box0_active", False) and self.current_doc and self.is_box_locked(self.current_box_idx):
        self.show_toast(f"Dialogue Box #{self.current_box_idx + 1} is locked.")
        return

    if self.var_continuous_view.get() and self.current_doc:
        self.var_continuous_view.set(False)
        self._on_toggle_continuous_view()

    from ui.live_preview import is_legacy_mode, set_preview_mode
    if is_legacy_mode(self):
        set_preview_mode(self, "off", render=False)
        self._auto_resize_dialogue_box()
        self._update_top_header_title()

    target = self.txt_dialogue
    if self.var_continuous_view.get() and hasattr(self, "_card_widgets") and self.current_box_idx in self._card_widgets:
        target = self._get_card_text_widget(self.current_box_idx)

    if size_val:
        open_t = f"<size={size_val}>"
        close_t = "</size>"
        try:
            sel_first = target.index("sel.first")
            sel_last = target.index("sel.last")
            sel_txt = target.get(sel_first, sel_last)
            target.delete(sel_first, sel_last)
            target.insert(sel_first, f"{open_t}{sel_txt}{close_t}")
        except host.tk.TclError:
            target.insert(host.tk.INSERT, f"{open_t}{close_t}")
            target.mark_set(host.tk.INSERT, f"{host.tk.INSERT} - {len(close_t)}c")
    else:
        target.insert(host.tk.INSERT, "</size>")

    target.focus_set()
    self._commit_widget_edit(target)


def on_clear_search_highlights(self, *, silent: bool = False) -> None:
    """Clear editor `search_hit` presentation tags without mutating results, text, dirty state, or Undo."""
    if vars(self).get("_subtitle_workspace"):
        self._subtitle_workspace.text.tag_remove("search_hit", "1.0", "end")
    self._search_highlights_active = False
    summary = getattr(vars(self).get("_as_box0_card"), "txt_summary", None)
    if summary is not None and summary.winfo_exists():
        summary.tag_remove("search_hit", "1.0", host.tk.END)
    for attr in ("txt_dialogue", "txt_continuous", "txt_box0_summary", "txt_all_script"):
        w = getattr(self, attr, None)
        if w is not None:
            try:
                if not hasattr(w, "winfo_exists") or w.winfo_exists():
                    w.tag_remove("search_hit", "1.0", host.tk.END)
            except Exception:
                pass
    seen_cards = set()
    for seq_cards in (
        getattr(self, "_as_visible_cards", {}).values(),
        getattr(self, "_as_card_pool", ()),
    ):
        for card in list(seq_cards):
            if card is None or id(card) in seen_cards:
                continue
            seen_cards.add(id(card))
            body = getattr(card, "txt_body", None)
            if body is not None:
                try:
                    if not hasattr(body, "winfo_exists") or body.winfo_exists():
                        body.tag_remove("search_hit", "1.0", host.tk.END)
                except Exception:
                    pass
    box0_card = getattr(self, "_as_box0_card", None)
    if box0_card is not None:
        summary = getattr(box0_card, "txt_summary", None)
        if summary is not None:
            try:
                if not hasattr(summary, "winfo_exists") or summary.winfo_exists():
                    summary.tag_remove("search_hit", "1.0", host.tk.END)
            except Exception:
                pass
    if not silent and hasattr(self, "show_toast"):
        self.show_toast("Cleared search highlights (results preserved)")


def _highlight_dialogue_matches(
    self,
    explicit_span: Optional[Tuple[int, int]] = None,
    *,
    scroll_to_first: bool = True,
) -> None:
    """Highlight active search keyword spans inside the single-box dialogue editor."""
    if not self.current_doc and self.var_preview_compiled.get():
        return

    self.txt_dialogue.tag_remove("search_hit", "1.0", host.tk.END)

    if explicit_span is not None:
        s, e = explicit_span
        if e > s:
            start_idx = f"1.0 + {s}c"
            end_idx = f"1.0 + {e}c"
            self.txt_dialogue.tag_add("search_hit", start_idx, end_idx)
            raise_tags = getattr(self, "_raise_dialogue_tags", None)
            if callable(raise_tags):
                raise_tags(self.txt_dialogue)
            if scroll_to_first:
                self.txt_dialogue.see(start_idx)
            return

    if not getattr(self, "_search_highlights_active", True):
        return

    if not self.active_search_options or not self.active_search_options.query.strip():
        return

    text = self.txt_dialogue.get("1.0", "end-1c")
    if not text:
        return

    try:
        matcher = self.search_engine._compile_matcher(self.active_search_options)
        matches = matcher(text)
        for s, e, _ in matches:
            if e > s:
                self.txt_dialogue.tag_add("search_hit", f"1.0 + {s}c", f"1.0 + {e}c")
        if matches:
            raise_tags = getattr(self, "_raise_dialogue_tags", None)
            if callable(raise_tags):
                raise_tags(self.txt_dialogue)
            if scroll_to_first:
                self.txt_dialogue.see(f"1.0 + {matches[0][0]}c")
    except Exception:
        pass


def _rebuild_quick_edit_widgets(self, box: Optional[host.Box], box_idx: Optional[int]) -> None:
    """Show/hide unified single-box Quick Edit surface with idempotent pack geometry (Q-22)."""
    if not hasattr(self, "txt_quick_edit") or not self.txt_quick_edit.winfo_exists():
        return

    if not self.current_doc:
        for w in (self.txt_quick_edit, self.qe_scroll_x, self.qe_scroll_y):
            if self._is_widget_packed(w):
                w.pack_forget()
        self.lbl_qe_title.config(text="Quick Edit — No Story Document")
        self.lbl_qe_segs_badge.config(text="")
        self.lbl_qe_placeholder.config(text="Open a story bundle or v2 script to use Quick Edit.")
        if not self._is_widget_packed(self.lbl_qe_placeholder):
            self.lbl_qe_placeholder.pack(fill="both", expand=True)
        self._qe_seg_widgets = []
        self._qe_session = None
        self._qe_stale = False
        self._clear_widget_owners("quick_edit")
        return

    if getattr(self, "is_box0_active", False) or box is None or box_idx is None:
        for w in (self.txt_quick_edit, self.qe_scroll_x, self.qe_scroll_y):
            if self._is_widget_packed(w):
                w.pack_forget()
        if getattr(self, "is_box0_active", False):
            self.lbl_qe_title.config(text="Quick Edit — Box 0 (Story Metadata)")
            placeholder_msg = "Box 0 metadata is edited in Dialogue Box 0 Metadata mode."
        else:
            self.lbl_qe_title.config(text="Quick Edit — 0 Dialogue Boxes")
            placeholder_msg = "Select a dialogue box to edit."
        self.lbl_qe_segs_badge.config(text="")
        self.lbl_qe_placeholder.config(text=placeholder_msg)
        if not self._is_widget_packed(self.lbl_qe_placeholder):
            self.lbl_qe_placeholder.pack(fill="both", expand=True)
        self._qe_seg_widgets = []
        self._qe_session = None
        self._qe_stale = False
        self._clear_widget_owners("quick_edit")
        return

    if self._is_widget_packed(self.lbl_qe_placeholder):
        self.lbl_qe_placeholder.pack_forget()
    if not self._is_widget_packed(self.txt_quick_edit):
        for w in (self.qe_scroll_y, self.qe_scroll_x, self.txt_quick_edit):
            if self._is_widget_packed(w):
                w.pack_forget()
        self.qe_scroll_y.pack(side="right", fill="y")
        self.qe_scroll_x.pack(side="bottom", fill="x")
        self.txt_quick_edit.pack(side="left", fill="both", expand=True)
    self._qe_seg_widgets = [self.txt_quick_edit]

    sp_disp = box.speaker if box.speaker else "(Narration)"
    n_segs = len(box.segs)
    self.lbl_qe_title.config(text=f"Quick Edit — Box #{box_idx + 1}: {sp_disp}")
    self.lbl_qe_segs_badge.config(text=f"[{n_segs} segs]" if n_segs > 1 else "")

    self._suppress_qe_events = True
    try:
        self.txt_quick_edit.config(state="normal")
        self.txt_quick_edit.delete("1.0", host.tk.END)
        self.txt_quick_edit.insert("1.0", box.clean_text)
        self.txt_quick_edit.edit_modified(False)
        self._qe_session = {
            "file_path": str(self.current_file_path or ""),
            "doc": self.current_doc,
            "box_uid": host._get_box_uid(box),
            "box_index": box_idx,
            "old_snapshot": self._snapshot_box(box),
            "dirty": False,
        }
        self._stamp_widget_owner(
            "quick_edit",
            (id(self.current_doc), host._get_box_uid(box), str(self.current_file_path or "")),
        )
        self._qe_stale = False
    finally:
        self._suppress_qe_events = False


def _refresh_quick_edit_pane(self, force: bool = False) -> None:
    """Populate Quick Edit when Quick Edit tab is active; skip redundant builds when Raw Commands is active."""
    if getattr(self, "_bottom_tab", "raw") != "quick_edit":
        pending = getattr(self, "_qe_session", None)
        if pending and pending.get("dirty") and not self._flush_quick_edit_session(sync_from_widget=False):
            return
        self._qe_stale = True
        # Keep an already-bound same-document Quick Edit text mirror fresh without rebuilding.
        if (
            self.current_doc
            and self.current_doc.boxes
            and not getattr(self, "is_box0_active", False)
            and hasattr(self, "txt_quick_edit")
            and self.txt_quick_edit.winfo_exists()
            and self._qe_seg_widgets == [self.txt_quick_edit]
            and self._widget_owner_matches("quick_edit")
        ):
            idx = max(0, min(self.current_box_idx, len(self.current_doc.boxes) - 1))
            model_text = self.current_doc.boxes[idx].clean_text
            if self.txt_quick_edit.get("1.0", "end-1c") != model_text:
                self._suppress_qe_events = True
                try:
                    self.txt_quick_edit.delete("1.0", host.tk.END)
                    self.txt_quick_edit.insert("1.0", model_text)
                    self.txt_quick_edit.edit_modified(False)
                    live_sess = getattr(self, "_qe_session", None)
                    if isinstance(live_sess, dict) and live_sess.get("doc") is self.current_doc:
                        live_sess["old_snapshot"] = self._snapshot_box(self.current_doc.boxes[idx])
                        live_sess["box_index"] = idx
                        live_sess["dirty"] = False
                finally:
                    self._suppress_qe_events = False
        return
    if not self.current_doc or not self.current_doc.boxes or getattr(self, "is_box0_active", False):
        pending = getattr(self, "_qe_session", None)
        if pending and pending.get("dirty") and not self._flush_quick_edit_session(sync_from_widget=False):
            return
        self._rebuild_quick_edit_widgets(None, None)
        return
    idx = max(0, min(self.current_box_idx, len(self.current_doc.boxes) - 1))
    box = self.current_doc.boxes[idx]
    b_uid = host._get_box_uid(box)
    sess = getattr(self, "_qe_session", None)
    if (
        not force
        and not getattr(self, "_qe_stale", False)
        and sess is not None
        and sess.get("doc") is self.current_doc
        and sess.get("box_uid") == b_uid
        and hasattr(self, "txt_quick_edit")
        and self.txt_quick_edit.winfo_exists()
        and self._qe_seg_widgets == [self.txt_quick_edit]
    ):
        widget_text = self.txt_quick_edit.get("1.0", "end-1c")
        model_text = box.clean_text
        if widget_text != model_text:
            # External mutation (Dialogue Editor, MTL Apply, Replace, Undo/Redo, etc.):
            # Flush dirty session with sync_from_widget=False so stale widget text
            # never overwrites the external model mutation.
            if sess.get("dirty") and not self._flush_quick_edit_session(sync_from_widget=False):
                return
            self._suppress_qe_events = True
            try:
                self.txt_quick_edit.delete("1.0", host.tk.END)
                self.txt_quick_edit.insert("1.0", model_text)
                self.txt_quick_edit.edit_modified(False)
                live_sess = getattr(self, "_qe_session", None)
                snap = self._snapshot_box(box)
                if (
                    live_sess is None
                    or live_sess.get("doc") is not self.current_doc
                    or live_sess.get("box_uid") != b_uid
                ):
                    self._qe_session = {
                        "file_path": str(self.current_file_path or ""),
                        "doc": self.current_doc,
                        "box_uid": b_uid,
                        "box_index": idx,
                        "old_snapshot": snap,
                        "dirty": False,
                    }
                else:
                    live_sess["old_snapshot"] = snap
                    live_sess["box_index"] = idx
                    live_sess["dirty"] = False
            finally:
                self._suppress_qe_events = False
        sp_disp = box.speaker if box.speaker else "(Narration)"
        n_segs = len(box.segs)
        self.lbl_qe_title.config(text=f"Quick Edit — Box #{idx + 1}: {sp_disp}")
        self.lbl_qe_segs_badge.config(text=f"[{n_segs} segs]" if n_segs > 1 else "")
        return
    if sess and sess.get("dirty") and not self._flush_quick_edit_session(sync_from_widget=False):
        return
    self._rebuild_quick_edit_widgets(box, idx)


def _on_quick_edit_focus_out(self, _event: host.tk.Event) -> None:
    """Flush Quick Edit session when focus leaves Quick Edit for a non-QE widget."""
    def _deferred() -> None:
        if getattr(self, "_destroyed", False):
            return
        try:
            focused = self.focus_get()
        except Exception:
            focused = None
        if focused is not None and focused in getattr(self, "_qe_seg_widgets", ()):
            return
        self._flush_quick_edit_session()
    try:
        self.after_idle(_deferred)
    except Exception:
        pass


def _on_quick_edit_changed(self) -> bool:
    """Live-update StoryDocument records & active view surface from unified Quick Edit without rebuilding All Script."""
    if getattr(self, "_suppress_qe_events", False):
        return False
    if not self.current_doc or not self.current_doc.boxes or getattr(self, "is_box0_active", False):
        return False
    if not hasattr(self, "txt_quick_edit") or not self.txt_quick_edit.winfo_exists() or not self._qe_seg_widgets:
        return False
    if not self._widget_owner_matches("quick_edit"):
        return False

    sess = getattr(self, "_qe_session", None)
    if not sess or sess.get("doc") is not self.current_doc:
        box_idx = max(0, min(self.current_box_idx, len(self.current_doc.boxes) - 1))
        box = self.current_doc.boxes[box_idx]
        box_uid = host._get_box_uid(box)
        sess = {
            "file_path": str(self.current_file_path or ""),
            "doc": self.current_doc,
            "box_uid": box_uid,
            "box_index": box_idx,
            "old_snapshot": self._snapshot_box(box),
            "dirty": False,
        }
        self._qe_session = sess
    else:
        box_uid = sess.get("box_uid")
        box_idx = sess.get("box_index", self.current_box_idx)
        if box_uid is not None:
            found_idx = next(
                (i for i, b in enumerate(self.current_doc.boxes) if host._get_box_uid(b) == box_uid),
                None,
            )
            if found_idx is None:
                return False
            box_idx = found_idx
        if not (0 <= box_idx < len(self.current_doc.boxes)):
            return False
        box = self.current_doc.boxes[box_idx]
        if sess.get("old_snapshot") is None:
            sess["old_snapshot"] = self._snapshot_box(box)

    new_tx = self.txt_quick_edit.get("1.0", "end-1c")
    if new_tx == box.clean_text:
        return False

    try:
        self.current_doc.inject_box(box_idx, None, new_tx)
    except Exception as exc:
        self.logger.exception(f"Quick Edit inject_box failed for box {box_idx}")
        self.set_status(f"Error updating box #{box_idx + 1}: {exc}", is_error=True)
        return False

    updated_box = self.current_doc.boxes[box_idx]
    updated_uid = host._get_box_uid(updated_box)
    self._stamp_widget_owner("quick_edit", (id(self.current_doc), updated_uid, str(self.current_file_path or "")))
    was_session_dirty = bool(sess.get("dirty"))
    sess["dirty"] = True
    sess["box_index"] = box_idx
    self._modified_boxes.add(box_idx)
    self._track_modified_box_uid(box_idx)
    if box_uid is not None and hasattr(self, "_modified_box_uids"):
        self._modified_box_uids.add(box_uid)

    n_segs = len(updated_box.segs)
    if hasattr(self, "lbl_qe_segs_badge") and self.lbl_qe_segs_badge.winfo_exists():
        self.lbl_qe_segs_badge.config(text=f"[{n_segs} segs]" if n_segs > 1 else "")

    # Guardrail #6: only trigger dirty UI sync on initial clean->dirty transition
    if not was_session_dirty or not self.is_dirty:
        self._mark_document_dirty(self.current_file_path)
        self._dirty_state_changed()

    # View-Aware Live Sync (never calls _render_continuous_view)
    if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
        self._patch_as_visible_card_body(box_idx)
    else:
        # Guardrail #5: suppress _on_dialogue_edited loop and reset edit_modified(False)
        if hasattr(self, "txt_dialogue") and self.txt_dialogue.winfo_exists():
            prev_sup = self._suppress_continuous_events
            self._suppress_continuous_events = True
            try:
                self.txt_dialogue.config(state="normal")
                self.txt_dialogue.delete("1.0", host.tk.END)
                self.txt_dialogue.insert("1.0", updated_box.clean_text)
                self.txt_dialogue.edit_modified(False)
                self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
                self._highlight_ngui_tags()
                self._highlight_dialogue_matches(scroll_to_first=False)
                self._update_gutter_clean()
                self._auto_resize_dialogue_box()
            finally:
                self._suppress_continuous_events = prev_sup
        from ui.live_preview import on_dialogue_content_changed
        on_dialogue_content_changed(self, immediate=True)

    self._update_char_overflow_indicator(updated_box.clean_text)
    try:
        self._update_raw_view()
    except Exception:
        pass
    return True


def _flush_quick_edit_session(self, sync_from_widget: bool = True) -> bool:
    """Commit any pending Quick Edit session as ONE BoxSnapshotReplaceDelta Undo transaction."""
    sess = getattr(self, "_qe_session", None)
    if not sess:
        return True
    if (
        sync_from_widget
        and getattr(self, "_bottom_tab", "raw") == "quick_edit"
        and not getattr(self, "_qe_stale", False)
        and self._qe_seg_widgets
        and hasattr(self, "txt_quick_edit")
        and self.txt_quick_edit.winfo_exists()
        and sess.get("doc") is self.current_doc
    ):
        index = getattr(self, "current_box_idx", -1)
        if (not 0 <= index < len(self.current_doc.boxes)
                or sess.get("box_uid") != host._get_box_uid(self.current_doc.boxes[index])):
            return False
        if (self.txt_quick_edit.get("1.0", "end-1c") != self.current_doc.boxes[index].clean_text
                and not self._on_quick_edit_changed()):
            return False
    if not sess.get("dirty"):
        return True

    doc = sess.get("doc")
    if doc is None or doc is not self.current_doc:
        return False

    box_uid = sess.get("box_uid")
    box_idx = sess.get("box_index", 0)
    if box_uid is not None:
        found_idx = next(
            (i for i, b in enumerate(doc.boxes) if host._get_box_uid(b) == box_uid),
            None,
        )
        if found_idx is None:
            return False
        box_idx = found_idx
    if not (0 <= box_idx < len(doc.boxes)):
        return False

    updated_box = doc.boxes[box_idx]
    old_snap: host.BoxSnapshot = sess["old_snapshot"]
    new_snap = self._snapshot_box(updated_box)
    if new_snap != old_snap:
        self.undo_journal.record(
            host.BoxSnapshotReplaceDelta(
                box_index=box_idx,
                old_snapshot=old_snap,
                new_snapshot=new_snap,
                file_path=sess.get("file_path", ""),
                box_uid=box_uid,
                source="quick_edit",
            ),
            label=f"Edit box #{box_idx + 1}",
        )
        self._mark_document_dirty(self.current_file_path)
        self._dirty_state_changed()

    if (
        sess.get("doc") is self.current_doc
        and self._qe_seg_widgets
        and hasattr(self, "txt_quick_edit")
        and self.txt_quick_edit.winfo_exists()
        and box_idx == getattr(self, "current_box_idx", -1)
    ):
        sess["old_snapshot"] = new_snap
        sess["box_index"] = box_idx
        sess["dirty"] = False
    else:
        self._qe_session = None
    return True


def _refresh_continuous_box_header(self, box_idx: int) -> None:
    """Update a single box header in Continuous View in-place when its speaker changes."""
    if not self.current_doc or not (0 <= box_idx < len(self.current_doc.boxes)):
        return
    if not hasattr(self, "_card_widgets") or box_idx not in self._card_widgets:
        return
    box = self.current_doc.boxes[box_idx]
    card_info = self._card_widgets[box_idx]
    lbl_sp = card_info.get("lbl_sp")
    if lbl_sp:
        t = self.theme
        speaker_disp = box.speaker if box.speaker else "(Narration)"
        speaker_color = t["misora_pink"] if box.speaker else t["fg_muted"]
        lbl_sp.config(text=speaker_disp, fg=speaker_color)


def _on_dialogue_key_up(self, _event: host.tk.Event) -> Optional[str]:
    """Navigate to previous box when pressing plain Up at top line of Clean Dialogue View."""
    state = int(getattr(_event, "state", 0) or 0) if _event is not None else 0
    if (state & 0x0001) or (state & 0x0004) or is_alt_modifier(state):
        return None
    if self.txt_dialogue.compare("insert linestart", "==", "1.0"):
        if self.current_box_idx > 0:
            self.on_prev_box()
            self.txt_dialogue.mark_set("insert", "end-1c")
            self.txt_dialogue.see("insert")
            return "break"
    return None


def _on_dialogue_key_down(self, _event: host.tk.Event) -> Optional[str]:
    """Navigate to next box when pressing plain Down at bottom line of Clean Dialogue View."""
    state = int(getattr(_event, "state", 0) or 0) if _event is not None else 0
    if (state & 0x0001) or (state & 0x0004) or is_alt_modifier(state):
        return None
    if self.txt_dialogue.compare("insert lineend", ">=", "end-1c"):
        if self.current_doc and self.current_box_idx < len(self.current_doc.boxes) - 1:
            self.on_next_box()
            self.txt_dialogue.mark_set("insert", "1.0")
            self.txt_dialogue.see("insert")
            return "break"
    return None


def _update_box0_char_counter(self) -> None:
    if not hasattr(self, "lbl_box0_summary_len") or not hasattr(self, "txt_box0_summary"):
        return
    txt = self.txt_box0_summary.get("1.0", "end-1c")
    chars = len(txt)
    lines = txt.count("\n") + (1 if txt else 0)
    self.lbl_box0_summary_len.config(
        text=f"Summary: {chars} chars | {lines} lines (In-game capacity: {host.BOX0_SUMMARY_MAX_DIGITS}d × {host.BOX0_SUMMARY_MAX_LINES}L)"
    )


def _navigate_pinned_speaker(self, direction: str) -> None:
    """Navigate Prev/Next strictly within current StoryDocument matching _pinned_speaker_name (no wrap-around; U-02)."""
    if self._flush_quick_edit_session() is False:
        return
    doc = self.current_doc
    if not doc or not doc.boxes:
        return
    target_sp = self._pinned_speaker_name
    matches = [i for i, b in enumerate(doc.boxes) if b.speaker == target_sp]
    disp = target_sp if target_sp else "(Narration)"
    total_m = len(matches)

    if direction == "next":
        start = 0 if getattr(self, "is_box0_active", False) else (self.current_box_idx + 1)
        nxt = next((i for i in matches if i >= start), None)
        if nxt is None:
            self.show_toast(f"Speaker {disp} — this is the last time speaking in this chapter")
            return
        self.is_box0_active = False
        self.current_box_idx = nxt
        k = matches.index(nxt) + 1
    else:
        if getattr(self, "is_box0_active", False):
            self.show_toast(f"Speaker {disp} — this is the first time speaking in this chapter")
            return
        prv = next((i for i in reversed(matches) if i < self.current_box_idx), None)
        if prv is None:
            self.show_toast(f"Speaker {disp} — this is the first time speaking in this chapter")
            return
        self.is_box0_active = False
        self.current_box_idx = prv
        k = matches.index(prv) + 1

    if self.var_continuous_view.get():
        self._focus_continuous_box(self.current_box_idx, move_cursor=True)
    else:
        self._update_views()
    self.show_toast(f"Speaker {disp} — Box #{self.current_box_idx + 1} ({k} of {total_m})")


def on_prev_box(self) -> None:
    if vars(self).get("subtitle_session"):
        return self._subtitle_workspace.move(-1)
    if self._flush_quick_edit_session() is False:
        return
    self._commit_widget_edit()
    self._close_speaker_autocomplete()
    if vars(self).get("adv_inspector") is not None:
        try:
            self.adv_inspector.cancel_edit()
        except Exception:
            pass
    if hasattr(self, "_cancel_mtl_box_requests"):
        self._cancel_mtl_box_requests()
    if getattr(self, "_is_speaker_pinned", False) and self._pinned_speaker_name is not None:
        self._navigate_pinned_speaker("prev")
        return
    if self.is_box0_active:
        return

    if self.current_doc and self.current_box_idx == 0:
        if self.current_doc.has_metadata():
            self.is_box0_active = True
            if self.var_continuous_view.get():
                self._as_shift_range = None
                self._as_shift_cursor = None
                self._as_selection_anchor = -1
                self._focus_continuous_box(-1, move_cursor=True)
            else:
                self._update_views()
        return

    if self.current_doc and self.current_box_idx > 0:
        self.current_box_idx -= 1
        if self.var_continuous_view.get():
            self._as_shift_range = None
            self._as_shift_cursor = None
            self._as_selection_anchor = self.current_box_idx
            self._focus_continuous_box(self.current_box_idx, move_cursor=True)
        else:
            self._update_views()


def on_next_box(self) -> None:
    if vars(self).get("subtitle_session"):
        return self._subtitle_workspace.move(1)
    if self._flush_quick_edit_session() is False:
        return
    self._commit_widget_edit()
    self._close_speaker_autocomplete()
    if vars(self).get("adv_inspector") is not None:
        try:
            self.adv_inspector.cancel_edit()
        except Exception:
            pass
    if hasattr(self, "_cancel_mtl_box_requests"):
        self._cancel_mtl_box_requests()
    if getattr(self, "_is_speaker_pinned", False) and self._pinned_speaker_name is not None:
        self._navigate_pinned_speaker("next")
        return
    if self.is_box0_active:
        self.is_box0_active = False
        self.current_box_idx = 0
        if self.var_continuous_view.get():
            self._as_shift_range = None
            self._as_shift_cursor = None
            self._as_selection_anchor = 0
            self._focus_continuous_box(0, move_cursor=True)
        else:
            self._update_views()
        return

    if self.current_doc and self.current_box_idx < len(self.current_doc.boxes) - 1:
        self.current_box_idx += 1
        if self.var_continuous_view.get():
            self._as_shift_range = None
            self._as_shift_cursor = None
            self._as_selection_anchor = self.current_box_idx
            self._focus_continuous_box(self.current_box_idx, move_cursor=True)
        else:
            self._update_views()


def record_saved_baseline(self, key: str, doc: Any) -> None:
    baselines = vars(self).setdefault("_adv_baselines", {})
    baselines.pop(key, None)
    sources = vars(self).setdefault("_adv_saved_sources", {})
    sources.pop(key, None)
    effective = vars(self).setdefault("_adv_saved_effective", {})
    effective.pop(key, None)
    if key in self._saved_state_checkpoints and isinstance(doc, host.StoryDocument):
        try:
            baselines[key], sources[key], effective[key] = (
                host.adv_edits.snapshot(doc), host.adv_edits.saved_sources(doc),
                host.adv_edits.saved_box_effective_values(doc))
            doc._adv_outstanding = False
        except Exception as exc:
            self.logger.warning("ADV", f"Saved comparison unavailable: {exc}")
        try:
            if doc is vars(self).get("current_doc") and vars(self).get("adv_inspector"):
                self.adv_inspector.cancel_edit()
                self._update_char_overflow_indicator()
        except Exception as exc:
            self.logger.warning("ADV", f"Saved marker refresh failed: {exc}")


def _adv_settings(self):
    modal = self._open_options_dialog("appearance")
    if modal is not None:
        self.after_idle(modal.focus_adv_editing)


def _adv_facts(self):
    doc = self.current_doc
    path = host.Path(self.current_file_path).resolve()
    entry = self.open_documents.get(path, {})
    journal = self.undo_journal
    clean = (self.adv_command_editing is True and self._current_adv_state() is not None
             and not getattr(self, "_raw_edit_mode", False)
             and entry.get("doc") is doc and not entry.get("stale_disk_diverged")
             and not journal._batch_depth and journal._get_key(path) == journal._active_file)
    trusted = (getattr(doc, "_adv_lifetime", None) is not None
               and not getattr(doc, "_adv_raw_replaced", False)
               and str(path) in vars(self).get("_adv_baselines", {}))
    return dict(clean=clean, trusted=trusted,
                locked=frozenset(i for i in range(len(doc.boxes)) if self.is_box_locked(i)),
                bundle=self.is_bundle_file)


def _adv_availability(self, command):
    if vars(self).get("adv_command_editing") is not True:
        return host.adv_edits.AdvEditAvailability("locked", "Locked · enable editing in Appearance")
    if not self._current_adv_state() or not self.current_file_path:
        return host.adv_edits.AdvEditAvailability("mode", "Story dialogue required")
    return host.adv_edits.assess_adv_scopes(
        self.current_doc, self.current_box_idx, command, **self._adv_facts())


def _adv_flush(self):
    if not self._adv_facts()["clean"] or vars(self).get("_speaker_focus_out_after_id"):
        return False
    doc, i = self.current_doc, self.current_box_idx
    box = doc.boxes[i]
    session = vars(self).get("_qe_session")
    quick = getattr(self, "_bottom_tab", "raw") == "quick_edit" and bool(self._qe_seg_widgets)
    kinds = ("dialogue", "speaker", "quick_edit") if quick else ("dialogue", "speaker")
    if (any(not self._widget_owner_matches(k) or self._widget_owners.get(k) != self._expected_widget_owner(k)
            for k in kinds)
            or (session and session.get("dirty") and
                (session.get("doc") is not doc or session.get("box_uid") != box.uid))):
        return False
    text = self.txt_dialogue.get("1.0", "end-1c")
    qe = self.txt_quick_edit.get("1.0", "end-1c") if quick else box.clean_text
    speaker = self.speaker_var.get()
    if sum((text != box.clean_text, qe != box.clean_text, speaker != box.speaker)) > 1:
        return False
    expected = qe if qe != box.clean_text else text
    if qe != box.clean_text and not self._on_quick_edit_changed():
        return False
    if not self._flush_quick_edit_session(sync_from_widget=False):
        return False
    if speaker != box.speaker and not self._commit_speaker_edit(source="flush"):
        return False
    if text != box.clean_text:
        self._commit_widget_edit(self.txt_dialogue)
    return (doc is self.current_doc and i == self.current_box_idx and i < len(doc.boxes)
            and doc.boxes[i].uid == box.uid and doc.boxes[i].speaker == speaker
            and doc.boxes[i].clean_text == expected == self.txt_dialogue.get("1.0", "end-1c")
            and (not quick or self.txt_quick_edit.get("1.0", "end-1c") == expected))


def _adv_propose(self, command, value, scope=None):
    if scope not in (None, "local", "shared", "replace"):
        return host.adv_edits.AdvEditAvailability("scope", "Unknown edit scope")
    doc = self.current_doc
    facts = self._adv_facts()
    path = host.Path(self.current_file_path).resolve()
    token = (vars(self).get("_adv_epoch", 0), str(path), id(self.open_documents.get(path)), id(doc), id(doc.boxes),
             id(getattr(doc, "_adv_lifetime", None)), facts["locked"], host.adv_edits.snapshot(doc),
             tuple(sorted(doc.removed_records)), self._resolve_active_dialogue_font_parts(),
             self.dialogue_font_size, self.tk.call("tk", "scaling"), facts["bundle"])
    if scope == "local":
        return host.adv_edits.plan_local_adv_override(doc, self.current_box_idx, command,
                                                value, token=token + ("local",), **facts)
    proposal = host.adv_edits.plan_existing_adv_edit(doc, self.current_box_idx, command,
                                                value, token=token, **facts)
    if isinstance(proposal, host.adv_edits.AdvEditProposal):
        actual = "shared" if proposal.target.shared else "replace"
        if scope is not None and scope != actual:
            return host.adv_edits.AdvEditAvailability("scope", "Command reach changed")
    return proposal


def _adv_forecast(self, proposal):
    try:
        font = self._get_dialogue_measure_font()
        widths = host.measure_resize_widths(font.measure, host.PROFILE_CALIBRATED_S23_NORMAL)
        text = self.current_doc.boxes[self.current_box_idx].clean_text
        metrics = self._measure_dialogue_lines(text, font, widths, proposal.projected)
        return host.ruler_help(metrics)
    except (host.tk.TclError, ValueError, TypeError, OverflowError):
        return "Normal reference unavailable"


def _refresh_native_adv(self):
    self._adv_projection = self._clean_metrics = None
    try:
        self.adv_inspector.cancel_edit()
        self._dirty_state_changed()
        self._update_raw_view()
        self._update_char_overflow_indicator()
        self._apply_overflow_highlights(self.txt_dialogue)
        self._schedule_pixel_ruler_redraw()
        from ui.live_preview import is_active, render_now
        if is_active(self):
            render_now(self)
    except Exception as exc:
        self.logger.warning("ADV", f"Refresh failed: {exc}")


def _apply_native_adv(self, proposal):
    if (not isinstance(proposal, host.adv_edits.AdvEditProposal)
            or self._adv_pending is not proposal or vars(self).get("_adv_busy")
            or (proposal.target.shared and vars(self).get("_adv_consent") is not proposal)):
        return False
    self._adv_busy = True
    try:
        t = proposal.target
        local = isinstance(t, host.adv_edits.LocalAdvTarget)
        scope = "local" if local else "shared" if t.shared else "replace"
        if (not self._adv_flush() or self._adv_pending is not proposal
                or (t.shared and vars(self).get("_adv_consent") is not proposal)
                or self._adv_propose(t.command, proposal.value, scope) != proposal):
            return False
        doc = self.current_doc
        path = host.Path(self.current_file_path).resolve()
        locks = set(self._locked_box_uids)
        jp = dict(self._original_jp_by_uid or {})
        if local:
            specs, updated = host.adv_edits.prepare_local_override(doc, proposal)
            reach = f"box #{t.active + 1}"
        else:
            updated = host.copy.deepcopy(doc.records)
            updated[t.row].args[0] = proposal.argument
            reach = f"boxes #{t.first+1}–#{t.last+1}"
        delta = host.DocumentRecordsDelta(
            str(path), host.copy.deepcopy(doc.records), updated,
            set(doc.removed_records), set(doc.removed_records), t.active, t.active,
            old_locked_uids=locks, new_locked_uids=locks.copy(),
            old_jp_by_uid=jp, new_jp_by_uid=jp.copy(),
            native_adv=None if local else (doc._adv_lifetime, t, proposal.argument),
            native_adv_override=(doc._adv_lifetime, t, specs) if local else None)
        host._commit_adv_change(self, delta, label=f"{host.format_official_command_label(t.command)} {reach}")
        self._refresh_native_adv()
        return True
    except Exception as exc:
        self.logger.warning("ADV", f"Could not commit command: {exc}")
        self._refresh_native_adv()
        return False
    finally:
        self._adv_busy = False
        self._adv_pending = self._adv_consent = None


def _current_adv_state(self) -> Optional[host.BoxAdvState]:
    """The box list is replaced on every structural rebuild, even at equal count."""
    doc = getattr(self, "current_doc", None)
    if (not isinstance(doc, host.StoryDocument) or not doc.boxes
            or getattr(self, "is_box0_active", False) or vars(self).get("subtitle_session")
            or self.var_continuous_view.get()):
        return None
    index = self.current_box_idx
    if not 0 <= index < len(doc.boxes):
        return None
    cache = getattr(self, "_adv_projection", None)
    if cache is None or cache[0] is not doc or cache[1] is not doc.boxes:
        self._adv_projection = (doc, doc.boxes, host.resolve_document_adv_state(doc))
    return self._adv_projection[2].get(index)


def _clear_dialogue_estimate(self) -> None:
    inspector = getattr(self, "adv_inspector", None)
    if inspector is not None:
        inspector.hide()
    if getattr(self, "_clean_metrics", None) is not None:
        self._clean_metrics = None
        self._last_ruler_tier_state = (1, 1)
        self._schedule_pixel_ruler_redraw()
        widget = self.txt_dialogue
        for tag in ("line_overflow_vertical", "line_overflow_tier2", "line_overflow"):
            widget.tag_remove(tag, "1.0", "end")
    if hasattr(self, "lbl_char_overflow"):
        host.set_tooltip_text(self.lbl_char_overflow, "Dialogue · legacy wrap target 54d")
        self.lbl_char_overflow.configure(text="—", fg=self.theme["fg_muted"])


def _measure_dialogue_metrics(self, text: str) -> Dict[str, Any]:
    """Legacy fixed-view, preview, wrap and import contract."""
    widths = self._get_tier_reference_widths()
    return self._measure_dialogue_lines(text, self._get_dialogue_measure_font(), widths)


def _measure_clean_dialogue(self, text: str, state: host.BoxAdvState) -> Dict[str, Any]:
    """Share one measurement across overlays, indicator and ruler."""
    font = self._get_dialogue_measure_font()
    try:
        widths = host.measure_resize_widths(font.measure, host.PROFILE_CALIBRATED_S23_NORMAL)
    except (host.tk.TclError, ValueError, TypeError, OverflowError):
        widths = {}
    key = (text, font, self._resolve_active_dialogue_font_parts(), self.dialogue_font_size,
           self.tk.call("tk", "scaling"),
           tuple(widths.items()))
    cache = getattr(self, "_clean_metrics", None)
    if (cache and cache["adv_state"] is state and cache["key"] == key
            and cache["resize_result"].range_status != "unavailable"):
        if getattr(self, "_ruler_clean_needs_paint", False) and not getattr(self, "_in_ruler_draw", False):
            self._schedule_pixel_ruler_redraw()
        return cache
    try:
        metrics = self._measure_dialogue_lines(text, font, widths, state)
    except (host.tk.TclError, ValueError, TypeError, OverflowError):
        metrics = self._measure_dialogue_lines(text, font, {}, state)
    metrics["key"] = key
    metrics["paint_key"] = (metrics["resize_result"], key[1:])
    if not getattr(self, "_in_ruler_draw", False) and (
        getattr(self, "_ruler_clean_needs_paint", False)
        or not cache
        or cache["paint_key"] != metrics["paint_key"]
    ):
        self._schedule_pixel_ruler_redraw()
    self._clean_metrics = metrics
    return metrics


def _measure_dialogue_lines(self, text, f, tier_widths, state=None):
    clean = state is not None
    baseline, warning = (57, 60) if clean else (host.DIALOGUE_MAX_DIGITS, 59)
    safe_w = tier_widths.get(baseline, 0)
    tier2_w = tier_widths.get(warning, 0)
    digit_w = safe_w / float(baseline)
    placeholder_sample = "PlayerName"

    raw_lines = text.split("\n") if text else [""]
    line_metrics: List[Dict[str, Any]] = []

    for line_no, raw_line in enumerate(raw_lines, start=1):
        units: List[Tuple[int, str]] = []
        pos = 0
        for m in host.NGUI_TOKEN_RE.finditer(raw_line):
            if m.start() > pos:
                for j in range(pos, m.start()):
                    units.append((j, raw_line[j]))
            tok = m.group(0)
            ruby_m = host.RUBY_RE.fullmatch(tok)
            if ruby_m:
                base_start = m.start(3)
                base_end = m.end(3)
                if base_start >= 0 and base_end >= base_start:
                    for j in range(base_start, base_end):
                        units.append((j, raw_line[j]))
            elif host.PLACEHOLDER_RE.fullmatch(tok):
                units.append((m.start(), placeholder_sample))
            pos = m.end()
        if pos < len(raw_line):
            for j in range(pos, len(raw_line)):
                units.append((j, raw_line[j]))

        full_rendered = "".join(piece for _, piece in units)
        pixel_width = int(f.measure(full_rendered)) if full_rendered and safe_w else 0
        overflow_raw_start: Optional[int] = None
        tier2_overflow_raw_start: Optional[int] = None

        if pixel_width > safe_w and units:
            lo, hi = 1, len(units)
            while lo < hi:
                mid = (lo + hi) // 2
                w_mid = int(f.measure("".join(piece for _, piece in units[:mid])))
                if w_mid > safe_w:
                    hi = mid
                else:
                    lo = mid + 1
            overflow_raw_start = units[lo - 1][0]

        if pixel_width > tier2_w and units:
            lo, hi = 1, len(units)
            while lo < hi:
                mid = (lo + hi) // 2
                w_mid = int(f.measure("".join(piece for _, piece in units[:mid])))
                if w_mid > tier2_w:
                    hi = mid
                else:
                    lo = mid + 1
            tier2_overflow_raw_start = units[lo - 1][0]

        line_metrics.append({
            "line_no": line_no,
            "pixel_width": pixel_width,
            "overflow_raw_start": overflow_raw_start,
            "tier2_overflow_raw_start": tier2_overflow_raw_start,
            "raw_len": len(raw_line),
        })

    line_count = len(raw_lines)
    max_px = max((l["pixel_width"] for l in line_metrics), default=0)
    if clean:
        tier_info = host.evaluate_dialogue_resize(
            max_px, line_count, tier_widths, host.PROFILE_CALIBRATED_S23_NORMAL,
            state, inline_size=bool(host.SIZE_RE.search(text)),
        )
    else:
        tier_info = host.compute_dialogue_tier(max_px, line_count, tier_widths)
    metrics = {
        "safe_w": safe_w,
        "digit_w": digit_w,
        "line_count": line_count,
        "has_line_overflow": line_count >= 4,
        "has_width_overflow": any(l["overflow_raw_start"] is not None for l in line_metrics),
        "lines": line_metrics,
        "tier_widths_px": tier_widths,
        "tier": tier_info.tier,
        "horiz_tier": tier_info.horiz_tier,
        "vert_tier": tier_info.vert_tier,
        "effective_limit_digits": tier_info.effective_limit_digits,
        "exceeds_tier2": tier_info.exceeds_tier2,
    }
    if clean:
        metrics.update(resize_result=tier_info, adv_state=state,
                       effective_cap_w=tier_info.effective_cap_w)
    return metrics


def _update_char_overflow_indicator(self, text: Optional[str] = None) -> None:
    """Show a fitted estimate only for clean story Dialogue."""
    from ui.live_preview import schedule
    schedule(self)
    lbl = getattr(self, "lbl_char_overflow", None)
    if not lbl or not lbl.winfo_exists():
        return
    t = self.theme
    palette = host.get_tier_palette(self._is_light_theme())
    state = self._current_adv_state()
    if state is None:
        self._clear_dialogue_estimate()
    if getattr(self, "is_box0_active", False):
        host.set_tooltip_text(lbl, "Box 0 summary · 57d × 5 lines")
        ov_fg = palette[5]["fg"]
        if text is None:
            if hasattr(self, "txt_box0_summary") and self.txt_box0_summary.winfo_exists():
                text = self.txt_box0_summary.get("1.0", "end-1c")
            elif self.current_doc and hasattr(self.current_doc, "get_metadata"):
                text = str(self.current_doc.get_metadata().get("summary", "") or "")
            else:
                text = ""
        f = self._get_dialogue_measure_font()
        ref_54d_w = self._get_54d_reference_safe_w()
        d_equiv, line_count, is_ov = host.measure_box0_summary_metrics(text, f.measure, ref_54d_w)
        lbl.config(
            text=f"{d_equiv}/{host.BOX0_SUMMARY_MAX_DIGITS}d · {line_count}/{host.BOX0_SUMMARY_MAX_LINES}L",
            bg=t["bg_panel"],
            fg=ov_fg if is_ov else t["fg_muted"],
        )
        self._last_ruler_tier_state = (1, 1)
        return
    if text is None:
        if (state is None and getattr(self, "current_doc", None)
                and self.current_doc.boxes and 0 <= self.current_box_idx < len(self.current_doc.boxes)):
            text = self.current_doc.boxes[self.current_box_idx].clean_text
        elif hasattr(self, "txt_dialogue") and self.txt_dialogue.winfo_exists():
            text = self.txt_dialogue.get("1.0", "end-1c")
        else:
            text = ""
    metrics = (self._measure_clean_dialogue(text, state) if state is not None
               else self._measure_dialogue_metrics(text))
    digit_w = max(1e-6, float(metrics["digit_w"]))
    max_px = max((l["pixel_width"] for l in metrics["lines"]), default=0)
    d_equiv = int(round(max_px / digit_w))
    line_count = metrics["line_count"]
    fit = metrics.get("resize_result")
    if fit is not None:
        help_text = host.ruler_help(metrics)
        host.set_tooltip_text(lbl, help_text)
        self.adv_inspector.refresh(state, help_text, bool(host.SIZE_RE.search(text)))
        observed = ">57" if fit.width_pressure and d_equiv <= 57 else str(d_equiv)
        if fit.range_status == "unavailable":
            observed = "?"
        prefix = "~" if fit.assumptions and fit.selected_step else ""
        limit = fit.effective_limit_digits or "?"
        cap_lines = (host.PROFILE_CALIBRATED_S23_NORMAL.steps[fit.selected_step - 1].lines
                     if fit.selected_step else None)
        lines_label = f"{line_count}/{cap_lines}L" if cap_lines else f"{line_count}L"
        color = t["fg_muted"] if fit.tier == 1 else palette[fit.tier]["fg"]
        if host.wcag_contrast_ratio(t["bg_panel"], color) < 4.5:
            color = host.best_contrast_fg(t["bg_panel"])
        lbl.config(text=f"{prefix}{observed}/{limit}d · {lines_label}",
                   bg=t["bg_panel"], fg=color)
        return
    if "tier" in metrics and "vert_tier" in metrics:
        tier = int(metrics["tier"])
        vert_tier = int(metrics["vert_tier"])
        eff_limit = metrics.get("effective_limit_digits")
    else:
        fallback_widths = metrics.get("tier_widths_px") or {
            host.DIALOGUE_MAX_DIGITS: int(metrics["safe_w"]),
        }
        tier_info = host.compute_dialogue_tier(max_px, line_count, fallback_widths)
        tier = tier_info.tier
        vert_tier = tier_info.vert_tier
        eff_limit = tier_info.effective_limit_digits
    limit_str = f"{eff_limit}d" if eff_limit is not None else "75+d"
    suffix = "" if tier == 1 else f" · T{tier}"
    d_prefix = ">" if (metrics["has_width_overflow"] and d_equiv <= host.DIALOGUE_MAX_DIGITS) else ""
    fg = t["fg_muted"] if tier == 1 else palette[min(5, max(2, tier))]["fg"]
    lbl.config(
        text=f"{d_prefix}{d_equiv}/{limit_str} · {line_count}/{host.DIALOGUE_MAX_LINES}L{suffix}",
        bg=t["bg_panel"],
        fg=fg,
    )
    new_tier_state = (tier, vert_tier)
    if new_tier_state != getattr(self, "_last_ruler_tier_state", (1, 1)):
        self._last_ruler_tier_state = new_tier_state
        if not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get()):
            self._schedule_pixel_ruler_redraw()


def _raise_dialogue_tags(widget: host.tk.Text) -> None:
    available = widget.tag_names()
    for tag in ("line_overflow_vertical", "line_overflow_tier2", "line_overflow",
                "ngui_tag", "search_hit", "sel"):
        if tag in available:
            widget.tag_raise(tag)
    if getattr(widget, "_ngui_under_overflow", False) and {"ngui_tag", "line_overflow_tier2"} <= set(available):
        widget.tag_lower("ngui_tag", "line_overflow_tier2")


def _apply_overflow_highlights(self, widget: Optional[host.tk.Text]) -> None:
    """Draw disjoint width bands and an independent logical-line underline."""
    if not widget or not widget.winfo_exists():
        return
    if widget is not getattr(self, "txt_dialogue", None):
        if widget is getattr(self, "txt_dialogue_preview", None):
            for tag in ("line_overflow_vertical", "line_overflow_tier2", "line_overflow"):
                widget.tag_remove(tag, "1.0", "end")
        return
    for tag in ("line_overflow_vertical", "line_overflow_tier2", "line_overflow"):
        widget.tag_remove(tag, "1.0", "end")
    state = self._current_adv_state()
    if state is None:
        return
    text = widget.get("1.0", "end-1c")
    metrics = self._measure_clean_dialogue(text, state)
    if metrics["resize_result"].range_status == "unavailable":
        return
    for line in metrics["lines"]:
        number = line["line_no"]
        end = f"{number}.end"
        amber = line["overflow_raw_start"]
        red = line["tier2_overflow_raw_start"]
        if number >= 4 and line["raw_len"]:
            widget.tag_add("line_overflow_vertical", f"{number}.0", end)
        # Tk's +Nc walks characters even when line.column counts UTF-16 units.
        if amber is not None and (red is None or amber < red):
            stop = end if red is None else f"{number}.0 + {red}c"
            widget.tag_add("line_overflow_tier2", f"{number}.0 + {amber}c", stop)
        if red is not None:
            widget.tag_add("line_overflow", f"{number}.0 + {red}c", end)
    self._raise_dialogue_tags(widget)


def _apply_gutter_overflow_tag(self, gutter_widget: Optional[host.tk.Text]) -> None:
    """Color vertical line-number gutter red from line 4+ (3 or more linebreaks)."""
    if not gutter_widget or not gutter_widget.winfo_exists():
        return
    if getattr(self, "is_box0_active", False) and gutter_widget == getattr(self, "gutter_clean", None):
        try:
            gutter_widget.tag_remove("gutter_overflow", "1.0", host.tk.END)
        except Exception:
            pass
        return
    try:
        ov_fg = "#ff5c7c" if not self._is_light_theme() else "#c9184a"
        d_sz = self.dialogue_font_size
        gutter_widget.tag_configure(
            "gutter_overflow",
            foreground=ov_fg,
            font=self._get_dialogue_font_tuple(d_sz, "bold"),
        )
        gutter_widget.tag_remove("gutter_overflow", "1.0", host.tk.END)
        total_lines = int(gutter_widget.index("end-1c").split(".")[0])
        if total_lines >= 4:
            gutter_widget.tag_add("gutter_overflow", "4.0", host.tk.END)
    except Exception:
        pass


_RULER_MAX_RETRIES: int = 5
_RULER_RETRY_DELAY_MS: int = 20


def _cancel_ruler_retry(app) -> None:
    prev = getattr(app, "_pixel_ruler_retry_job", None)
    if prev is not None:
        try:
            app.after_cancel(prev)
        except Exception:
            pass
        app._pixel_ruler_retry_job = None


def _schedule_ruler_retry(app) -> None:
    """Schedule a bounded delayed redraw when ruler_clean is momentarily unmapped/unsized."""
    if getattr(app, "_is_closing", False) or getattr(app, "_destroyed", False):
        return
    try:
        if not app.winfo_exists():
            return
    except Exception:
        return
    attempts = int(getattr(app, "_ruler_retry_count", 0) or 0)
    if attempts >= _RULER_MAX_RETRIES:
        return
    _cancel_ruler_retry(app)
    app._ruler_retry_count = attempts + 1

    def _retry() -> None:
        app._pixel_ruler_retry_job = None
        if getattr(app, "_is_closing", False) or getattr(app, "_destroyed", False):
            return
        try:
            if not app.winfo_exists():
                return
        except Exception:
            return
        if getattr(app, "_ruler_clean_needs_paint", False):
            app._redraw_pixel_rulers()

    try:
        app._pixel_ruler_retry_job = app.after(_RULER_RETRY_DELAY_MS, _retry)
    except Exception:
        app._pixel_ruler_retry_job = None


def _ensure_ruler_map_hook(app, ruler) -> None:
    """Lazily attach a <Map> redraw hook on ruler_clean without touching ui/mixins/panels.py."""
    if ruler is None or getattr(app, "_ruler_clean_map_bound", False):
        return
    try:
        if not ruler.winfo_exists():
            return

        def _on_map(_event=None) -> None:
            if getattr(app, "_ruler_clean_needs_paint", False):
                app._schedule_pixel_ruler_redraw()

        ruler.bind("<Map>", _on_map, add="+")
        app._ruler_clean_map_bound = True
    except Exception:
        pass


def ensure_clean_editor_and_ruler_packed(app) -> bool:
    """Idempotently ensure clean_editor_row and ruler_clean are packed in exact top-to-bottom order.

    Returns True when ruler_clean was newly packed or re-ordered.
    """
    if getattr(app, "is_box0_active", False):
        return False
    clean_row = getattr(app, "clean_editor_row", None)
    if clean_row is None:
        return False
    try:
        if not clean_row.winfo_exists():
            return False
    except Exception:
        return False

    try:
        if not clean_row.winfo_manager():
            clean_row.pack(fill="both", expand=True)
    except Exception:
        return False

    ruler_changed = False
    ruler = getattr(app, "ruler_clean", None)
    want_ruler = bool(getattr(app, "show_column_ruler", True))
    if ruler is not None:
        try:
            if ruler.winfo_exists():
                _ensure_ruler_map_hook(app, ruler)
                if want_ruler:
                    parent = getattr(ruler, "master", None)
                    live = parent is not None and parent.winfo_exists()
                    shared = live and parent is clean_row.master
                    slaves = list(parent.pack_slaves()) if shared else []
                    before = shared and clean_row in slaves
                    misplaced = before and (
                        ruler not in slaves or slaves.index(ruler) > slaves.index(clean_row)
                    )
                    if live and (not ruler.winfo_manager() or misplaced):
                        if ruler.winfo_manager():
                            ruler.pack_forget()
                        options = {"before": clean_row} if before else {}
                        ruler.pack(side="top", fill="x", pady=(0, 2), **options)
                        ruler_changed = True
                elif ruler.winfo_manager():
                    ruler.pack_forget()
                    ruler_changed = True
        except Exception:
            pass

    if ruler_changed and want_ruler:
        app._ruler_clean_needs_paint = True
        if callable(getattr(app, "_schedule_pixel_ruler_redraw", None)):
            app._schedule_pixel_ruler_redraw()
        try:
            from ui.pa01_layout import sync_select_box_placement
            sync_select_box_placement(app)
        except Exception:
            pass
    return ruler_changed


def _draw_single_pixel_ruler(
    self,
    canvas: host.tk.Canvas,
    x0: int,
    *,
    active_tier: int = 1,
    active_vert_tier: int = 1,
) -> None:
    """Render active-font multi-tier auto-resize ruler (54d / 59 / 66 / 74 / 75+) with dynamic 4L/5L highlight."""
    if not canvas or not canvas.winfo_exists():
        return
    from ui.dialogue_ruler import bind_zone_help
    bind_zone_help(canvas, x0, self._get_ruler_measure_font(), canvas is self.ruler_clean)
    t = self.theme
    light = self._is_light_theme()
    palette = host.get_tier_palette(light)
    gutter_bg = palette[1]["band"]
    gutter_fg = palette[1]["tick"]
    marker_fg = t["misora_pink"]

    clean = canvas is getattr(self, "ruler_clean", None)
    keep_item = getattr(self, "_pa01_select_box_canvas_item", None) if clean else None
    state = self._current_adv_state() if clean else None

    if state is not None:
        # Check canvas mapping & geometry BEFORE wiping existing items so rapid box switches
        # or repacks never leave ruler_clean stuck as a blank strip.
        try:
            c_mapped = bool(canvas.winfo_ismapped())
            c_w = int(canvas.winfo_width() or 0)
            c_h = int(canvas.winfo_height() or 0)
        except Exception:
            c_mapped, c_w, c_h = False, 0, 0
        if not c_mapped or c_w <= x0 + 2 or c_h < 6:
            self._ruler_clean_needs_paint = True
            _schedule_ruler_retry(self)
            return

        self._in_ruler_draw = True
        try:
            metrics = self._measure_clean_dialogue(self.txt_dialogue.get("1.0", "end-1c"), state)
        finally:
            self._in_ruler_draw = False
        for item_id in canvas.find_all():
            if item_id != keep_item:
                canvas.delete(item_id)
        canvas.configure(bg=t["bg_panel"])
        painted = host.draw_calibrated_ruler(
            canvas,
            x0,
            metrics["tier_widths_px"],
            metrics["resize_result"],
            palette,
            self._get_ruler_measure_font(),
            keep_item,
        )
        if painted is False:
            self._ruler_clean_needs_paint = True
            _schedule_ruler_retry(self)
        else:
            self._ruler_clean_needs_paint = False
            self._ruler_retry_count = 0
            _cancel_ruler_retry(self)
        return

    canvas.configure(bg=gutter_bg)
    for item_id in canvas.find_all():
        if item_id != keep_item:
            canvas.delete(item_id)

    tier_widths = self._get_tier_reference_widths()
    safe_w = tier_widths[host.DIALOGUE_MAX_DIGITS]
    w59 = tier_widths[59]
    w66 = tier_widths[66]
    w74 = tier_widths[74]
    digit_w = safe_w / float(host.DIALOGUE_MAX_DIGITS)
    ch = max(20, int(canvas.winfo_height() or 20))
    cw = max(int(canvas.winfo_width() or 0), int(x0 + w74 + 120))

    x54 = x0 + safe_w
    x59 = x0 + w59
    x66 = x0 + w66
    x74 = x0 + w74

    # Subtle tier bands
    canvas.create_rectangle(x54, 0, x59, ch, fill=palette[2]["band"], outline="")
    canvas.create_rectangle(x59, 0, x66, ch, fill=palette[3]["band"], outline="")
    canvas.create_rectangle(x66, 0, x74, ch, fill=palette[4]["band"], outline="")
    canvas.create_rectangle(x74, 0, cw, ch, fill=palette[5]["band"], outline="")
    canvas.create_line(x0, ch - 1, cw, ch - 1, fill=gutter_fg)

    # Active coupled-tier capacity bar (highlights 66d on 4L, 75+d on 5L+, or active horiz tier)
    eff_active = max(1, min(5, int(active_tier or 1)))
    if eff_active >= 2 or int(active_vert_tier or 1) >= 3:
        cap_x = {2: x59, 3: x66, 4: x74, 5: cw}.get(eff_active, x54)
        canvas.create_rectangle(x0, ch - 3, cap_x, ch - 1, fill=palette[eff_active]["tick"], outline="")

    occupied_spans: List[Tuple[int, int]] = []

    def _try_label(x: float, text: str, anchor: str, fill: str, bold: bool = False) -> None:
        item = canvas.create_text(
            x,
            2,
            text=text,
            anchor=anchor,
            fill=fill,
            font=("Segoe UI", 7, "bold" if bold else "normal"),
        )
        bb = canvas.bbox(item)
        if bb is not None:
            left, right = bb[0], bb[2]
            if any(not (right + 2 <= s_left or left >= s_right + 2) for s_left, s_right in occupied_spans):
                canvas.delete(item)
            else:
                occupied_spans.append((left, right))

    # Tier boundary vertical lines & priority labels FIRST so decade ticks never suppress them.
    tier_specs = (
        (54, x54, f"{host.DIALOGUE_MAX_DIGITS}d", marker_fg, 1),
        (59, x59, "59", palette[2]["tick"], 2),
        (66, x66, "66", palette[3]["tick"], 3),
        (74, x74, "74", palette[4]["tick"], 4),
    )
    for _digits, bx, b_label, b_color, t_num in tier_specs:
        is_emphasized = (eff_active == t_num and eff_active >= 2) or (
            t_num == 3 and int(active_vert_tier or 1) == 3
        )
        lw = 3 if is_emphasized else (2 if t_num == 1 else 1)
        canvas.create_line(bx, 0, bx, ch, fill=b_color, width=lw)
        _try_label(bx - 2, b_label, "ne", b_color, bold=True)

    _try_label(x74 + 4, "75+", "nw", palette[5]["tick"], bold=True)

    # Standard ticks (skip numeric labels near 50/60/70 or any span overlapping tier labels)
    col = 0
    while True:
        tx = x0 + int(round(col * digit_w))
        if tx > cw - 8:
            break
        if col not in (54, 59, 66, 74):
            is_major = col % 10 == 0
            tick_h = 8 if is_major else 4
            if col < 54:
                t_col = gutter_fg
            elif col < 59:
                t_col = palette[2]["tick"]
            elif col < 66:
                t_col = palette[3]["tick"]
            elif col < 74:
                t_col = palette[4]["tick"]
            else:
                t_col = palette[5]["tick"]
            canvas.create_line(tx, ch - tick_h - 1, tx, ch - 1, fill=t_col, width=1)
            if is_major and col not in (50, 60, 70):
                _try_label(tx + 2, str(col), "nw", t_col, bold=False)
        col += 5

    if keep_item is not None and canvas is getattr(self, "ruler_clean", None):
        try:
            canvas.tag_raise(keep_item)
        except Exception:
            pass
    if clean:
        self._ruler_clean_needs_paint = False
        self._ruler_retry_count = 0
        _cancel_ruler_retry(self)


def _schedule_pixel_ruler_redraw(self) -> None:
    """Coalesce and defer pixel ruler redraw until after Tk geometry layout settles."""
    if getattr(self, "_is_closing", False):
        return
    try:
        if not self.winfo_exists():
            return
    except Exception:
        return
    _cancel_ruler_retry(self)
    self._ruler_retry_count = 0
    prev = getattr(self, "_pixel_ruler_redraw_job", None)
    if prev is not None:
        try:
            self.after_cancel(prev)
        except Exception:
            pass
        self._pixel_ruler_redraw_job = None

    def _run() -> None:
        self._pixel_ruler_redraw_job = None
        if getattr(self, "_is_closing", False):
            return
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        self._redraw_pixel_rulers()

    try:
        self._pixel_ruler_redraw_job = self.after_idle(_run)
    except Exception:
        self._pixel_ruler_redraw_job = None


def _redraw_pixel_rulers(self) -> None:
    """Redraw both Clean and All Script Canvas rulers aligned to editor text origins."""
    if hasattr(self, "ruler_clean") and self.ruler_clean.winfo_exists():
        _ensure_ruler_map_hook(self, self.ruler_clean)
        x0_clean = (self.gutter_clean.winfo_reqwidth() + 2 if getattr(self, "show_line_numbers", True) and hasattr(self, "gutter_clean") else 0) + 11
        try:
            if self.txt_dialogue.winfo_ismapped() and self.ruler_clean.winfo_ismapped():
                x0_clean = (self.txt_dialogue.winfo_rootx() - self.ruler_clean.winfo_rootx()) + int(self.txt_dialogue.cget("bd") or 1) + int(self.txt_dialogue.cget("padx") or 10)
        except Exception:
            pass
        active_tier, active_vert = (
            (1, 1)
            if getattr(self, "is_box0_active", False)
            else getattr(self, "_last_ruler_tier_state", (1, 1))
        )
        self._draw_single_pixel_ruler(
            self.ruler_clean,
            max(0, x0_clean),
            active_tier=active_tier,
            active_vert_tier=active_vert,
        )

    if hasattr(self, "ruler_cont") and self.ruler_cont.winfo_exists():
        x0_cont = 33
        try:
            vis_cards = getattr(self, "_as_visible_cards", {})
            first_txt = next(
                (c.txt_body for _, c in sorted(vis_cards.items()) if c and c.winfo_exists() and getattr(c, "bound_box_idx", None) is not None and c.txt_body.winfo_exists() and c.txt_body.winfo_width() > 1 and c.txt_body.winfo_ismapped() and c.txt_body.winfo_rootx() >= self.ruler_cont.winfo_rootx()),
                None,
            )
            if first_txt is not None and self.ruler_cont.winfo_ismapped():
                x0_cont = (
                    (first_txt.winfo_rootx() - self.ruler_cont.winfo_rootx())
                    + int(first_txt.cget("bd") or 0)
                    + int(first_txt.cget("highlightthickness") or 0)
                    + int(first_txt.cget("padx") or 8)
                )
        except Exception:
            pass
        self._draw_single_pixel_ruler(self.ruler_cont, max(0, x0_cont))


def on_revert_box(self) -> None:
    if self.current_file_path:
        self.open_file(self.current_file_path, reload_from_disk=True)


def on_insert_playername(self) -> None:
    self.apply_ngui_wrapper("{playername}", "")
