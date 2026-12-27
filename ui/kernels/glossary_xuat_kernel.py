"""Script clipboard, glossary preview and save guards, XUAT indexing and cleanup."""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple, Union

from ui.legacy_seam import legacy_host as host


def _show_csif_paste_chooser(self, clip_text: str) -> Optional[str]:
    """Display modal 4-way chooser dialog when CSIF content is pasted into an editor (Part C.4)."""
    t = self.theme
    dlg = host.tk.Toplevel(self)
    dlg.title("CSIF Script Detected")
    dlg.transient(self)
    dlg.resizable(False, False)
    dlg.configure(bg=t["bg_panel"])

    choice: List[Optional[str]] = [None]

    def _choose(val: Optional[str]) -> None:
        choice[0] = val
        try:
            dlg.grab_release()
        except Exception:
            pass
        dlg.destroy()

    parsed = host.parse(clip_text)
    block_count = len(parsed.blocks)
    first_sp = ", ".join(
        (b.speaker if b.speaker else "Narration") for b in parsed.blocks[:3]
    )
    if block_count > 3:
        first_sp += f", ... (+{block_count - 3} more)"

    frame = host.tk.Frame(dlg, bg=t["bg_panel"], padx=16, pady=14)
    frame.pack(fill="both", expand=True)

    lbl_hdr = host.tk.Label(
        frame,
        text="Misora CSIF Script Detected in Clipboard",
        font=("Segoe UI", 11, "bold"),
        fg=t["misora_pink"],
        bg=t["bg_panel"],
    )
    lbl_hdr.pack(anchor="w", pady=(0, 6))

    info_txt = (
        f"The clipboard contains {block_count} structured dialogue block(s).\n"
        f"Speakers: {first_sp}\n\n"
        f"Please choose how you would like to apply this clipboard content:"
    )
    lbl_info = host.tk.Label(
        frame,
        text=info_txt,
        font=("Segoe UI", 9),
        fg=t["fg_text"],
        bg=t["bg_panel"],
        justify="left",
    )
    lbl_info.pack(anchor="w", pady=(0, 12))

    btn_box = host.tk.Frame(frame, bg=t["bg_panel"])
    btn_box.pack(fill="x", pady=(4, 0))

    btn_ins = host.tk.Button(
        btn_box,
        text="📥 Insert as New Boxes",
        font=("Segoe UI", 9, "bold"),
        bg=t["highlight_bg"],
        fg=host.best_contrast_fg(t["highlight_bg"]),
        relief="raised",
        bd=1,
        padx=10,
        pady=4,
        cursor="hand2",
        command=lambda: _choose("insert"),
    )
    btn_ins.pack(fill="x", pady=2)

    btn_rep = host.tk.Button(
        btn_box,
        text="🔄 Paste Across Boxes (Replace)",
        font=("Segoe UI", 9),
        bg=t["bg_editor"],
        fg=t["fg_text"],
        relief="raised",
        bd=1,
        padx=10,
        pady=4,
        cursor="hand2",
        command=lambda: _choose("replace"),
    )
    btn_rep.pack(fill="x", pady=2)

    btn_txt = host.tk.Button(
        btn_box,
        text="📝 Paste as Plain Text",
        font=("Segoe UI", 9),
        bg=t["bg_editor"],
        fg=t["fg_text"],
        relief="raised",
        bd=1,
        padx=10,
        pady=4,
        cursor="hand2",
        command=lambda: _choose("text"),
    )
    btn_txt.pack(fill="x", pady=2)

    btn_cancel = host.tk.Button(
        btn_box,
        text="❌ Cancel",
        font=("Segoe UI", 9),
        bg=t["bg_panel"],
        fg=t["fg_muted"],
        relief="groove",
        bd=1,
        padx=10,
        pady=4,
        cursor="hand2",
        command=lambda: _choose(None),
    )
    btn_cancel.pack(fill="x", pady=(4, 0))

    dlg.bind("<Escape>", lambda e: _choose(None))
    dlg.protocol("WM_DELETE_WINDOW", lambda: _choose(None))

    dlg.update_idletasks()
    try:
        pw = self.winfo_width()
        ph = self.winfo_height()
        px = self.winfo_rootx()
        py = self.winfo_rooty()
        dw = dlg.winfo_width()
        dh = dlg.winfo_height()
        dlg.geometry(f"+{px + max(0, (pw - dw) // 2)}+{py + max(0, (ph - dh) // 2)}")
    except Exception:
        pass

    try:
        dlg.grab_set()
        dlg.focus_set()
        self.wait_window(dlg)
    except Exception:
        pass

    return choice[0]


def _handle_editor_csif_paste(self, widget: host.tk.Widget, clip_text: str) -> None:
    """Show 4-way chooser dialog when CSIF content is pasted into an editor (Part C.4)."""
    if self._is_glossary_armed():
        if host.has_glossary_envelope(clip_text):
            self.on_paste_glossary_response(script_text=clip_text, source_label="Editor Clipboard")
            return
        xu_findings = host.scan_xu003_text(clip_text, location="Editor Clipboard")
        if xu_findings:
            summary = host.format_xu003_summary(xu_findings)
            host.messagebox.showerror(
                "Placeholder Leak Blocked",
                f"Cannot paste text containing glossary placeholder tokens:\n\n{summary}",
                parent=self,
            )
            return
    res = self._show_csif_paste_chooser(clip_text)
    if res == "insert":
        self.on_box_paste(confirm=False)
    elif res == "replace":
        self.on_paste_cross_box()
    elif res == "text":
        if isinstance(widget, host.tk.Text) and widget.winfo_exists():
            try:
                sel = widget.tag_ranges("sel")
                if sel:
                    widget.delete(sel[0], sel[1])
            except Exception:
                pass
            widget.insert(host.tk.INSERT, clip_text)
            self._commit_widget_edit(widget)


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


def _build_xuat_batch_targets(
    self,
    doc: Any,
    boxes_or_indices: Iterable[Any],
    orig_jp_map: Dict[int, str],
) -> Tuple[List[host.BatchSyncTarget], Dict[str, Any]]:
    """Resolve modified boxes/indices to deterministic BatchSyncTargets and caller metadata."""
    targets: List[host.BatchSyncTarget] = []
    meta: Dict[str, Any] = {
        "uid_to_indices": {},
        "index_to_uid": {},
        "token_to_indices": {},
        "token_to_uid": {},
        "ineligible_indices": set(),
        "ineligible_uids": set(),
        "ineligible_box_count": 0,
    }
    ineligible_tokens: Set[str] = set()
    boxes = getattr(doc, "boxes", None) if doc else None
    for seq, item in enumerate(boxes_or_indices):
        if isinstance(item, int):
            b_idx = item
            if not boxes or not (0 <= b_idx < len(boxes)):
                meta["ineligible_indices"].add(b_idx)
                ineligible_tokens.add(f"idx:{b_idx}")
                continue
            box_obj = boxes[b_idx]
        else:
            box_obj = item
            if box_obj is None:
                continue
            b_idx = getattr(box_obj, "index", -1)

        b_uid = host._get_box_uid(box_obj)
        if b_idx >= 0:
            meta["index_to_uid"][b_idx] = b_uid
            if b_uid is not None:
                meta["uid_to_indices"].setdefault(b_uid, set()).add(b_idx)

        orig_key = ""
        if b_uid is not None:
            # Prefer document's orig_jp_map before global sync_manager cache; no positional fallback
            orig_key = orig_jp_map.get(b_uid, "") or self.sync_manager.get_jp_key(b_uid, "")
        elif boxes and hasattr(self, "_original_box_texts") and 0 <= b_idx < len(boxes):
            orig_key = self._original_box_texts.get(b_idx, "")

        if not orig_key:
            if b_idx >= 0:
                meta["ineligible_indices"].add(b_idx)
            if b_uid is not None:
                meta["ineligible_uids"].add(b_uid)
            ineligible_tokens.add(f"uid:{b_uid}" if b_uid is not None else (f"idx:{b_idx}" if b_idx >= 0 else f"pos:{seq}"))
            continue

        token = f"uid:{b_uid}" if b_uid is not None else (f"idx:{b_idx}" if b_idx >= 0 else f"pos:{seq}")
        meta["token_to_uid"][token] = b_uid
        if b_idx >= 0:
            meta["token_to_indices"].setdefault(token, set()).add(b_idx)

        norm_exact = host.normalize_xuat_key(orig_key, strip_ngui=False)
        norm_stripped = host.normalize_xuat_key(orig_key, strip_ngui=True)
        targets.append(
            host.BatchSyncTarget(
                target_token=token,
                box_uid=b_uid,
                jp_key=orig_key,
                norm_key=norm_exact,
                new_english=box_obj.clean_text,
                box_index=b_idx,
                norm_key_stripped=norm_stripped,
            )
        )
    meta["ineligible_box_count"] = len(ineligible_tokens)
    return targets, meta


def on_open_ai_prompt_settings(self) -> None:
    """Open the AI / LLM translation prompt header and exporter dialog."""
    host.AIPromptSettingsDialog(self)


def _new_doc_lifetime_id(self) -> str:
    seq = host._safe_host_attr(self, "_doc_lifetime_seq", None)
    if seq is None:
        seq = host.itertools.count(1)
        self._doc_lifetime_seq = seq
    return f"doc-{next(seq)}"


def _get_glossary_config(self) -> host.GlossaryConfig:
    cfg = host._safe_host_attr(self, "glossary_config", None)
    return cfg if isinstance(cfg, host.GlossaryConfig) else host.GlossaryConfig()


def _is_glossary_armed(self) -> bool:
    get_cfg = host._safe_host_attr(self, "_get_glossary_config", None)
    cfg = get_cfg() if callable(get_cfg) else host.MisoraApp._get_glossary_config(self)
    return bool(cfg.is_armed) if isinstance(cfg, host.GlossaryConfig) else False


def _get_glossary_store(self) -> Optional[host.GlossarySessionStore]:
    store = host._safe_host_attr(self, "_glossary_store", None)
    return store if isinstance(store, host.GlossarySessionStore) else None


def _invalidate_glossary_lifetime(self, lifetime_id: Optional[str]) -> None:
    if not lifetime_id:
        return
    store = self._get_glossary_store()
    if store is not None:
        store.invalidate_document(str(lifetime_id))


def _invalidate_doc_glossary_by_path(
    self,
    file_path: Optional[Union[str, host.Path]],
    *,
    reassign_active: bool = False,
) -> None:
    if not file_path:
        return
    cur_active = host._safe_host_attr(self, "_active_doc_lifetime_id", "")
    is_cur = False
    cur_fp = host._safe_host_attr(self, "current_file_path", None)
    if cur_fp:
        try:
            is_cur = self._norm_meta_path_key(file_path) == self._norm_meta_path_key(cur_fp)
        except Exception:
            is_cur = False
    if is_cur and cur_active:
        self._invalidate_glossary_lifetime(cur_active)
        if reassign_active:
            new_id = self._new_doc_lifetime_id()
            self._active_doc_lifetime_id = new_id
        else:
            new_id = ""
            self._active_doc_lifetime_id = ""
    else:
        new_id = self._new_doc_lifetime_id() if reassign_active else ""

    open_docs = host._safe_host_attr(self, "open_documents", None)
    if isinstance(open_docs, dict):
        find_key = host._safe_host_attr(self, "_find_open_doc_key", None)
        open_k = find_key(file_path) if callable(find_key) else None
        if open_k is not None and open_k in open_docs and isinstance(open_docs[open_k], dict):
            old_id = open_docs[open_k].get("glossary_lifetime_id")
            self._invalidate_glossary_lifetime(old_id)
            if reassign_active:
                open_docs[open_k]["glossary_lifetime_id"] = new_id or self._new_doc_lifetime_id()
            else:
                open_docs[open_k]["glossary_lifetime_id"] = ""


def _has_active_glossary_session(self) -> bool:
    if not self._is_glossary_armed():
        return False
    store = self._get_glossary_store()
    lt_id = host._safe_host_attr(self, "_active_doc_lifetime_id", "")
    if store is None or not lt_id:
        return False
    gen = store.get_generation(lt_id)
    return gen is not None and bool(gen.remaining_target_uids)


def _refresh_glossary_ui_surfaces(self) -> None:
    ai_panel = host._safe_host_attr(self, "_ai_prompt_panel", None)
    if ai_panel is not None and callable(getattr(ai_panel, "refresh_glossary_status", None)):
        try:
            ai_panel.refresh_glossary_status()
        except Exception:
            pass
    modal = host._safe_host_attr(self, "_options_modal", None)
    if modal is not None and callable(getattr(modal, "refresh_glossary_status", None)):
        try:
            modal.refresh_glossary_status()
        except Exception:
            pass


def _commit_glossary_config(
    self,
    candidate: host.GlossaryConfig,
    *,
    parent: Optional[host.tk.Widget] = None,
) -> bool:
    """Transactional settings commit for GlossaryConfig (DL-01)."""
    if not isinstance(candidate, host.GlossaryConfig):
        return False
    prev = self._get_glossary_config()
    store = self._get_glossary_store()
    try:
        candidate.validate()
    except Exception as exc:
        host.messagebox.showerror(
            "Invalid Glossary v4 Directory",
            f"Could not accept the selected folder.\n\n{exc}\n\nPrevious settings are unchanged.",
            parent=parent or self,
        )
        return False

    if candidate != prev and store is not None and store.has_outstanding_sessions():
        ok_warn = host.messagebox.askyesno(
            "Glossary Session Warning",
            "Changing or disabling the Canonical Glossary will invalidate active glossary export sessions.\n\n"
            "Continue and save Glossary settings?",
            parent=parent or self,
        )
        if not ok_warn:
            return False

    if not self._save_user_prefs(silent=True, glossary_config_override=candidate):
        show_toast_fn = host._safe_host_attr(self, "show_toast", None)
        if callable(show_toast_fn):
            show_toast_fn("Failed to save Glossary settings — previous settings preserved.", is_error=True)
        return False

    self.glossary_config = candidate
    if store is not None and candidate != prev:
        store.clear_all()
    self._glossary_last_load_status = "ready" if candidate.is_armed else "unchecked"
    self._glossary_last_error = ""

    self._refresh_glossary_ui_surfaces()
    state_lbl = candidate.runtime_state(host._safe_host_attr(self, "_glossary_last_load_status", "unchecked"))
    show_toast_fn = host._safe_host_attr(self, "show_toast", None)
    if callable(show_toast_fn):
        show_toast_fn(f"Glossary v4: {state_lbl}")
    return True


def _on_toggle_glossary_from_panel(self, desired_enabled: bool) -> bool:
    prev = self._get_glossary_config()
    if desired_enabled and not prev.glossary_dir.strip():
        host.messagebox.showinfo(
            "Glossary v4 Folder Required",
            "Select the folder containing manifest.json in Options → MTL & XUAT Settings first.",
            parent=self,
        )
        self._refresh_glossary_ui_surfaces()
        return False
    candidate = host.GlossaryConfig(enabled=bool(desired_enabled), glossary_dir=prev.glossary_dir)
    return self._commit_glossary_config(candidate)


def _guard_save_plain_text_xu003(self, content: str, file_path: host.Path) -> bool:
    if not self._is_glossary_armed():
        return True
    findings = host.scan_xu003_text(content or "", location="Plain text")
    if not findings:
        return True
    summary = host.format_xu003_summary(findings)
    logger = host._safe_host_attr(self, "logger", None)
    if logger is not None:
        logger.error("Save Guard", f"Blocked plain-text save for '{file_path.name}' (XU003):\n{summary}")
    host.messagebox.showerror(
        "Save Blocked — Placeholder Leak (XU003)",
        f"Cannot save '{file_path.name}': unresolved glossary placeholder token(s) detected:\n\n{summary}",
        parent=self,
    )
    set_status_fn = host._safe_host_attr(self, "set_status", None)
    if callable(set_status_fn):
        set_status_fn(f"Save blocked ({file_path.name}): leaked [[G_...]] placeholder token.", is_error=True)
    return False


def _guard_save_story_xu003(
    self,
    doc: Any,
    file_path: host.Path,
    *,
    serialized_v2_text: Optional[str] = None,
) -> bool:
    if not self._is_glossary_armed():
        return True
    if getattr(doc, "doc_kind", None) == "movie_subtitle":
        return self._guard_save_plain_text_xu003("\n".join(row.text for row in doc.rows), file_path)
    findings = host.scan_story_doc_xu003(doc, serialized_v2_text=serialized_v2_text)
    if not findings:
        return True
    summary = host.format_xu003_summary(findings)
    logger = host._safe_host_attr(self, "logger", None)
    if logger is not None:
        logger.error("Save Guard", f"Blocked story save for '{file_path.name}' (XU003):\n{summary}")
    host.messagebox.showerror(
        "Save Blocked — Placeholder Leak (XU003)",
        f"Cannot save '{file_path.name}': unresolved glossary placeholder token(s) detected:\n\n{summary}",
        parent=self,
    )
    set_status_fn = host._safe_host_attr(self, "set_status", None)
    if callable(set_status_fn):
        set_status_fn(f"Save blocked ({file_path.name}): leaked [[G_...]] placeholder token.", is_error=True)
    return False


def _build_live_glossary_snapshots(self, doc: Any) -> Dict[int, host.LiveTargetSnapshot]:
    if doc is None or not getattr(doc, "boxes", None):
        return {}
    locked_indices = {i for i in range(len(doc.boxes)) if self.is_box_locked(i)}
    return host.build_live_target_snapshots(doc, locked_indices=locked_indices)


def on_copy_ordinary_script(self) -> None:
    """Export active story in ordinary CSIF format with active AI Prompt preset header."""
    current_doc = host._safe_host_attr(self, "current_doc", None)
    if not current_doc:
        self.show_toast("No story document loaded")
        return

    flush_qe = host._safe_host_attr(self, "_flush_quick_edit_session", None)
    if callable(flush_qe):
        flush_qe()
    commit_edit = host._safe_host_attr(self, "_commit_widget_edit", None)
    if callable(commit_edit):
        commit_edit()

    ai_panel = host._safe_host_attr(self, "_ai_prompt_panel", None)
    if ai_panel is not None and callable(getattr(ai_panel, "flush_edits", None)):
        ai_panel.flush_edits(save=True)

    has_boxes = bool(getattr(current_doc, "boxes", None))
    has_meta = bool(
        callable(getattr(current_doc, "has_metadata", None))
        and current_doc.has_metadata()
    )
    if not has_boxes and not has_meta:
        self.show_toast("No story document loaded")
        return

    csif_body = host.serialize(current_doc, scope="all", include_metadata="auto")
    if not csif_body:
        self.show_toast("No story document loaded")
        return

    if ai_panel is not None and callable(getattr(ai_panel, "get_current_prompt_text", None)):
        header_text = ai_panel.get_current_prompt_text()
    else:
        header_text = host.get_active_preset_text(host._safe_host_attr(self, "_ai_prompt_presets", None))

    full_prompt = host.compose_ai_prompt_payload(header_text, csif_body)
    if self.safe_clipboard_set(full_prompt) is False:
        self.show_toast("Failed to copy AI prompt to clipboard", is_error=True)
        set_status_fn = host._safe_host_attr(self, "set_status", None)
        if callable(set_status_fn):
            set_status_fn("Failed to copy AI prompt to clipboard (OS clipboard busy).", is_error=True)
        return

    box_count = len(getattr(current_doc, "boxes", ()))
    if box_count > 0:
        self.show_toast(f"📋 Copied AI prompt for {box_count} boxes (CSIF)")
        status_msg = f"Copied AI prompt ({box_count} boxes in CSIF) to clipboard"
    else:
        self.show_toast("📋 Copied AI prompt for story metadata (CSIF)")
        status_msg = "Copied AI prompt (Box 0 metadata in CSIF) to clipboard"
    lbl_status = host._safe_host_attr(self, "lbl_status", None)
    if lbl_status is not None:
        lbl_status.config(text=status_msg)


def on_copy_ai_prompt(self) -> None:
    """Export active story in CSIF format (or Glossary v4 masked sparse export when armed)."""
    is_armed_fn = host._safe_host_attr(self, "_is_glossary_armed", None)
    armed = bool(is_armed_fn()) if callable(is_armed_fn) else host.MisoraApp._is_glossary_armed(self)
    if not armed:
        ordinary_fn = host._safe_host_attr(self, "on_copy_ordinary_script", None)
        if callable(ordinary_fn):
            ordinary_fn()
        else:
            host.MisoraApp.on_copy_ordinary_script(self)
        return

    doc = host._safe_host_attr(self, "current_doc", None)
    if not doc:
        self.show_toast("No story document loaded")
        return

    flush_qe = host._safe_host_attr(self, "_flush_quick_edit_session", None)
    if callable(flush_qe):
        flush_qe()
    commit_edit = host._safe_host_attr(self, "_commit_widget_edit", None)
    if callable(commit_edit):
        commit_edit()

    ai_panel = host._safe_host_attr(self, "_ai_prompt_panel", None)
    if ai_panel is not None and callable(getattr(ai_panel, "flush_edits", None)):
        ai_panel.flush_edits(save=True)

    if host._safe_host_attr(self, "_raw_edit_mode", False):
        host.messagebox.showwarning(
            "Raw Commands Edit Active",
            "Apply or cancel pending Raw Commands edits before Glossary Copy.",
            parent=self,
        )
        return

    if not getattr(doc, "boxes", None):
        if callable(getattr(doc, "has_metadata", None)) and doc.has_metadata():
            if host.messagebox.askyesno(
                "Metadata Only",
                "This story has Box 0 metadata only and no eligible dialogue boxes for Glossary masking.\n\n"
                "Copy ordinary unmasked CSIF instead?",
                parent=self,
            ):
                ordinary_fn = host._safe_host_attr(self, "on_copy_ordinary_script", None)
                if callable(ordinary_fn):
                    ordinary_fn()
                else:
                    host.MisoraApp.on_copy_ordinary_script(self)
        else:
            self.show_toast("No story document loaded")
        return

    store = self._get_glossary_store()
    if store is None:
        store = host.GlossarySessionStore()
        self._glossary_store = store

    if not isinstance(doc, host.StoryDocument):
        host.messagebox.showwarning(
            "Glossary v4", "Glossary export requires a story. Use ordinary copy for this format.", parent=self,
        )
        return
    cfg = self._get_glossary_config()
    try:
        catalogue = host.load_directory(cfg.glossary_dir)
    except Exception as exc:
        self._glossary_last_load_status = "unavailable"
        self._glossary_last_error = str(exc)
        self._refresh_glossary_ui_surfaces()
        self.logger.error("Glossary", f"External glossary unavailable: {exc}")
        host.messagebox.showerror(
            "Glossary Unavailable",
            f"Could not load the v4 glossary folder:\n\n{exc}\n\n"
            "Any existing active glossary session remains preserved.",
            parent=self,
        )
        return

    self._glossary_last_load_status = "ready"
    self._glossary_last_error = ""
    self._refresh_glossary_ui_surfaces()

    # Quick pre-check for zero eligible targets so users get the ordinary-copy fallback prompt
    locked_indices: Set[int] = set()
    excluded_locked = 0
    excluded_continuation = 0
    has_eligible = False

    for idx, box in enumerate(doc.boxes):
        segs = getattr(box, "segs", ()) or ()
        if self.is_box_locked(idx):
            locked_indices.add(idx)
            excluded_locked += 1
            continue
        if any(host.is_continuation_record(s.record) for s in segs if getattr(s, "record", None) is not None):
            excluded_continuation += 1
            continue
        has_eligible = True

    excluded_summary = (
        f"Excluded: {excluded_locked} locked, {excluded_continuation} continuation."
    )
    if not has_eligible:
        if host.messagebox.askyesno(
            "No Eligible Glossary Targets",
            f"No eligible unlocked dialogue boxes were found.\n{excluded_summary}\n\n"
            "Copy ordinary unmasked CSIF instead?",
            parent=self,
        ):
            ordinary_fn = host._safe_host_attr(self, "on_copy_ordinary_script", None)
            if callable(ordinary_fn):
                ordinary_fn()
            else:
                host.MisoraApp.on_copy_ordinary_script(self)
        return

    if ai_panel is not None and callable(getattr(ai_panel, "get_current_prompt_text", None)):
        header_text = ai_panel.get_current_prompt_text()
    else:
        header_text = host.get_active_preset_text(host._safe_host_attr(self, "_ai_prompt_presets", None))

    try:
        if not host._safe_host_attr(self, "_active_doc_lifetime_id", ""):
            self._active_doc_lifetime_id = self._new_doc_lifetime_id()
            cur_fp = host._safe_host_attr(self, "current_file_path", None)
            open_docs = host._safe_host_attr(self, "open_documents", None)
            if cur_fp and isinstance(open_docs, dict):
                find_key = host._safe_host_attr(self, "_find_open_doc_key", None)
                ok_key = find_key(cur_fp) if callable(find_key) else None
                if ok_key and ok_key in open_docs and isinstance(open_docs[ok_key], dict):
                    open_docs[ok_key]["glossary_lifetime_id"] = self._active_doc_lifetime_id

        doc_lifetime_id = self._active_doc_lifetime_id
        plan = host.prepare_story_glossary_export(
            doc,
            catalogue,
            document_lifetime_id=doc_lifetime_id,
            store=store,
            locked_indices=locked_indices,
            header_text=header_text,
        )
        gen = plan.generation
        previous_generation = store.get_generation(doc_lifetime_id)
    except Exception as exc:
        self.logger.error("Glossary", f"Glossary export aborted: {exc}")
        host.messagebox.showerror("Glossary Copy Failed", f"Cannot export Glossary prompt:\n\n{exc}", parent=self)
        return

    full_payload = plan.full_payload

    # Publish to clipboard: require explicit Boolean True (never mocked None)
    clip_res = self.safe_clipboard_set(full_payload)
    if clip_res is not True:
        self.show_toast("Failed to copy Glossary prompt to clipboard", is_error=True)
        set_status_fn = host._safe_host_attr(self, "set_status", None)
        if callable(set_status_fn):
            set_status_fn("Glossary Copy failed (OS clipboard did not confirm publication); retry.", is_error=True)
        return

    # Test hook for post-clipboard publication drift injection
    hook = host._safe_host_attr(self, "_glossary_test_hook", None)
    if callable(hook):
        hook("after_clipboard_set", gen)

    # Post-publication revalidation after safe_clipboard_set()'s update_idletasks()
    reval_ok = (
        not host._safe_host_attr(self, "_destroyed", False)
        and self._is_glossary_armed()
        and store.configuration_epoch == gen.configuration_epoch
        and host._safe_host_attr(self, "current_doc", None) is doc
        and host._safe_host_attr(self, "_active_doc_lifetime_id", "") == doc_lifetime_id
    )
    if reval_ok:
        try:
            reval_ok = (
                not host._safe_host_attr(self, "_raw_edit_mode", False)
                and self._get_glossary_store() is store
                and store.get_generation(doc_lifetime_id) is previous_generation
                and gen.matches(self._build_live_glossary_snapshots(doc))
            )
        except Exception as exc:
            self.logger.warning("Glossary", f"Could not revalidate clipboard export: {exc}")
            reval_ok = False
    if not reval_ok:
        self.show_toast("Glossary Copy invalidated during clipboard publication; please retry.", is_error=True)
        set_status_fn = host._safe_host_attr(self, "set_status", None)
        if callable(set_status_fn):
            set_status_fn("Glossary Copy aborted: document or config changed during clipboard write.", is_error=True)
        return

    try:
        store.publish_generation(gen)
    except Exception as exc:
        host.messagebox.showerror("Glossary Session Error", f"Could not publish glossary session:\n{exc}", parent=self)
        return

    ms_note = (
        f", {plan.multisegment_count} multi-seg ({host.MULTISEGMENT_POLICY_FLAT_FIRST}: text placed in first nonblank segment)"
        if plan.multisegment_count
        else ""
    )
    msg = (
        f"Copied Glossary v4 prompt ({len(gen.exported_targets)} boxes, "
        f"{plan.diagnostics}{ms_note}). {excluded_summary}"
    )
    self.show_toast(f"📋 {msg}")
    lbl_status = host._safe_host_attr(self, "lbl_status", None)
    if lbl_status is not None:
        lbl_status.config(text=msg)


def on_paste_ordinary_script(self, confirm: bool = True) -> None:
    """Explicitly paste an ordinary CSIF/text script from clipboard."""
    self._flush_quick_edit_session()
    if not self.current_doc or not self.current_doc.boxes:
        host.messagebox.showwarning("No Story Open", "Open a story bundle or text file first.")
        return
    clip = self.safe_clipboard_get()
    if not clip.strip():
        host.messagebox.showwarning("Clipboard Empty", "Clipboard does not contain any readable text.")
        return
    if self._is_glossary_armed() and host.has_glossary_envelope(clip):
        if host.messagebox.askyesno(
            "Glossary Response Detected",
            "The clipboard contains a GLOSS-SESSION glossary response envelope.\n\n"
            "Open in Glossary Response Review instead?",
            parent=self,
        ):
            self.on_paste_glossary_response(script_text=clip, source_label="Clipboard", confirm=confirm)
        return
    self._show_paste_preview_and_apply(
        clip,
        source_label="Ordinary Clipboard Paste",
        confirm=confirm,
        _force_ordinary=True,
    )


def on_paste_glossary_response(
    self,
    script_text: Optional[str] = None,
    *,
    source_label: str = "Glossary Clipboard",
    confirm: bool = True,
    auto_word_wrap: bool = False,
) -> bool:
    """Validate, review, and atomically apply a Glossary v4 sparse response (DL-04/DL-07)."""
    if not self._is_glossary_armed():
        host.messagebox.showwarning(
            "Glossary Disabled",
            "Enable Canonical Glossary v4 in Options -> MTL & XUAT Settings first.",
            parent=self,
        )
        return False

    self._flush_quick_edit_session()
    commit_edit = host._safe_host_attr(self, "_commit_widget_edit", None)
    if callable(commit_edit):
        commit_edit()

    if not self.current_doc or not self.current_doc.boxes:
        host.messagebox.showwarning("No Story Open", "Open a story bundle or text file first.", parent=self)
        return False

    if host._safe_host_attr(self, "_raw_edit_mode", False):
        host.messagebox.showwarning(
            "Raw Commands Edit Active",
            "Apply or cancel pending Raw Commands edits before applying a Glossary response.",
            parent=self,
        )
        return False

    if script_text is None:
        script_text = self.safe_clipboard_get()
    if not script_text or not script_text.strip():
        host.messagebox.showwarning("Clipboard Empty", "No glossary response text provided.", parent=self)
        return False

    store = self._get_glossary_store()
    lt_id = host._safe_host_attr(self, "_active_doc_lifetime_id", "")
    gen = store.get_generation(lt_id) if (store is not None and lt_id) else None
    doc = self.current_doc

    def _make_wrap_fn(enabled: bool):
        if not enabled:
            return None
        measure_fn, safe_w = self._get_word_wrap_params()
        return lambda txt: host.wrap_text(txt, measure_fn, safe_w, reflow_existing_breaks=False).wrapped_text

    def _run_verify(wrap_enabled: bool) -> host.ResponseVerificationResult:
        if (gen is None or store is None or not self._is_glossary_armed()
                or self._get_glossary_store() is not store or store.get_generation(lt_id) is not gen
                or store.configuration_epoch != gen.configuration_epoch or self.current_doc is not doc
                or host._safe_host_attr(self, "_active_doc_lifetime_id", "") != lt_id
                or host._safe_host_attr(self, "_raw_edit_mode", False)):
            return host.ResponseVerificationResult(hard_errors=(
                "No matching active glossary export. Finish raw edits and copy a fresh prompt.",
            ))
        try:
            return host.verify_and_restore_response(
                script_text, generation=gen,
                live_targets_by_uid=self._build_live_glossary_snapshots(doc),
                wrap_fn=_make_wrap_fn(wrap_enabled),
            )
        except Exception as exc:
            return host.ResponseVerificationResult(hard_errors=(f"Could not verify the live story: {exc}",))

    vres = _run_verify(bool(auto_word_wrap))
    if not vres.ok:
        err_msg = "\n".join(vres.hard_errors[:12])
        if len(vres.hard_errors) > 12:
            err_msg += f"\n...and {len(vres.hard_errors) - 12} more error(s)."
        logger = host._safe_host_attr(self, "logger", None)
        if logger is not None:
            logger.warning("Glossary", f"Glossary response rejected: {err_msg}")
        set_status_fn = host._safe_host_attr(self, "set_status", None)
        if callable(set_status_fn):
            set_status_fn("Glossary response rejected (hard validation failure).", is_error=True)
        host.messagebox.showerror("Glossary Response Rejected", err_msg, parent=self)
        return False

    # Soft flags ALWAYS require affirmative review even when confirm=False or headless
    if confirm or vres.requires_review:
        if host.messagebox.askyesno.__module__ != "tkinter.messagebox" or host._safe_host_attr(self, "_test_bypass_dialogs", False):
            summary_parts = [
                f"Changed: {len(vres.changed_candidates)}, No-op (kept): {len(vres.noop_candidates)}"
            ]
            if vres.soft_flags:
                summary_parts.append("Review flags:\n" + "\n".join(f"- {s}" for s in vres.soft_flags[:6]))
            if vres.avoid_warnings:
                summary_parts.append("Advisories:\n" + "\n".join(f"- {w}" for w in vres.avoid_warnings[:6]))
            summary_parts.append("Apply verified glossary response?")
            if not host.messagebox.askyesno("Glossary Response Review", "\n\n".join(summary_parts), parent=self):
                return False
        else:
            dlg = host.GlossaryResponsePreviewDialog(
                self,
                vres,
                source_label=source_label,
                auto_word_wrap=auto_word_wrap,
                reverify_fn=_run_verify,
            )
            self.wait_window(dlg)
            if not dlg.confirmed:
                return False
            vres = dlg.verification
            auto_word_wrap = dlg.auto_word_wrap

    # Never apply a different wrap or a replacement session after review.
    reviewed = vres
    vres = _run_verify(bool(auto_word_wrap))
    if vres.ok and vres.candidates != reviewed.candidates:
        host.messagebox.showerror(
            "Glossary Preview Changed", "The proposed text changed. Review the response again.", parent=self,
        )
        return False
    if not vres.ok:
        err_msg = "\n".join(vres.hard_errors[:12])
        host.messagebox.showerror("Glossary Response Rejected (Pre-Commit)", err_msg, parent=self)
        return False

    if not vres.changed_candidates:
        msg = f"Glossary response verified with {len(vres.noop_candidates)} unchanged box(es); no Undo entry created."
        self.show_toast(msg)
        set_status_fn = host._safe_host_attr(self, "set_status", None)
        if callable(set_status_fn):
            set_status_fn(msg)
        return False

    return self._apply_glossary_candidates_atomically(vres, gen)


def _apply_glossary_candidates_atomically(self, vres: Any, gen: Any) -> bool:
    """Stage, verify, and atomically commit changed glossary targets with full rollback."""
    doc = self.current_doc
    if doc is None or gen is None:
        return False
    store = self._get_glossary_store()
    if store is None:
        return False

    # Never silently join an existing active undo batch
    with self.undo_journal._lock:
        if self.undo_journal._batch is not None or self.undo_journal._batch_depth > 0:
            host.messagebox.showerror(
                "Undo Batch Active",
                "Cannot apply Glossary response while another undo batch is open.",
                parent=self,
            )
            return False

    self._sync_modified_uids_from_indices()
    cur_fp = host._safe_host_attr(self, "current_file_path", None)
    file_key_str = str(cur_fp or "")
    open_docs = host._safe_host_attr(self, "open_documents", None)
    open_k = None
    if cur_fp and isinstance(open_docs, dict):
        find_key = host._safe_host_attr(self, "_find_open_doc_key", None)
        open_k = find_key(cur_fp) if callable(find_key) else host.Path(cur_fp).resolve()
        if open_k not in open_docs:
            open_k = None

    # Full state + journal snapshots for atomic rollback
    saved_records = host.copy.deepcopy(doc.records)
    saved_removed = set(doc.removed_records)
    saved_modified_boxes = set(host._safe_host_attr(self, "_modified_boxes", set()))
    saved_modified_uids = set(host._safe_host_attr(self, "_modified_box_uids", set()))
    saved_is_dirty = bool(host._safe_host_attr(self, "is_dirty", False))
    saved_doc_entry_dirty = bool(open_docs[open_k].get("dirty", False)) if open_k else False
    saved_doc_entry_mod_uids = set(open_docs[open_k].get("modified_box_uids", set())) if open_k else set()
    saved_box_idx = int(host._safe_host_attr(self, "current_box_idx", 0))
    saved_is_box0 = bool(host._safe_host_attr(self, "is_box0_active", False))

    with self.undo_journal._lock:
        j_state = self.undo_journal._get_state(file_key_str)
        saved_undo_stack = list(j_state.undo_stack)
        saved_redo_stack = list(j_state.redo_stack)
        saved_revision = j_state.revision
        saved_saved_revision = j_state.saved_revision
        saved_last_active = self.undo_journal._last_active_file

    hook = host._safe_host_attr(self, "_glossary_test_hook", None)

    try:
        # Stage all mutations on a private StoryDocument copy via shared bridge
        locked_indices = {i for i in range(len(doc.boxes)) if self.is_box_locked(i)}
        after_hook = (
            (lambda c_idx, cand, sdoc: hook("after_target_mutate", c_idx, cand, sdoc))
            if callable(hook)
            else None
        )
        staged_doc, committed_uids = host.stage_glossary_candidates(
            doc,
            vres.changed_candidates,
            locked_indices=locked_indices,
            after_target_hook=after_hook,
        )

        new_records = host.copy.deepcopy(staged_doc.records)
        new_removed = set(staged_doc.removed_records)
        new_mod_uids = saved_modified_uids | committed_uids
        locked_uids = set(host._safe_host_attr(self, "_locked_box_uids", set()) or ())
        jp_by_uid = dict(host._safe_host_attr(self, "_original_jp_by_uid", {}) or {})

        delta = host.DocumentRecordsDelta(
            file_path=file_key_str,
            old_records=saved_records,
            new_records=new_records,
            old_removed_records=saved_removed,
            new_removed_records=new_removed,
            old_box_idx=saved_box_idx,
            new_box_idx=saved_box_idx,
            old_is_box0=saved_is_box0,
            new_is_box0=saved_is_box0,
            old_locked_uids=set(locked_uids),
            new_locked_uids=set(locked_uids),
            old_jp_by_uid=dict(jp_by_uid),
            new_jp_by_uid=dict(jp_by_uid),
            old_modified_uids=set(saved_modified_uids),
            new_modified_uids=set(new_mod_uids),
        )

        if callable(hook):
            hook("before_journal_record", delta)
        self.undo_journal.record(
            delta,
            label=f"Apply Glossary Response ({len(committed_uids)} box(es))",
        )
        if callable(hook):
            hook("after_journal_record", delta)

        # Publish staged AST & dirty state
        doc.records = host.copy.deepcopy(staged_doc.records)
        doc.removed_records = set(staged_doc.removed_records)
        doc._rebuild_boxes()
        self._modified_box_uids = set(new_mod_uids)
        self._modified_boxes = {
            i for i, b in enumerate(doc.boxes)
            if host._get_box_uid(b) in self._modified_box_uids
        }
        if open_k:
            self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
        self._mark_document_dirty(self.current_file_path)

        # Consume committed targets ONLY AFTER Undo and document commit succeed
        store.consume_targets(gen.document_lifetime_id, gen.generation_nonce, committed_uids)
    except Exception as exc:
        # Atomic rollback across document, caches, dirty state, and Undo journal
        doc.records = saved_records
        doc.removed_records = saved_removed
        doc._rebuild_boxes()
        self._modified_boxes = saved_modified_boxes
        self._modified_box_uids = saved_modified_uids
        self.is_dirty = saved_is_dirty
        self.current_box_idx = saved_box_idx
        self.is_box0_active = saved_is_box0
        if open_k:
            self.open_documents[open_k]["dirty"] = saved_doc_entry_dirty
            self.open_documents[open_k]["modified_box_uids"] = saved_doc_entry_mod_uids
        with self.undo_journal._lock:
            j_state = self.undo_journal._get_state(file_key_str)
            j_state.undo_stack = saved_undo_stack
            j_state.redo_stack = saved_redo_stack
            j_state.revision = saved_revision
            j_state.saved_revision = saved_saved_revision
            self.undo_journal._last_active_file = saved_last_active
            self.undo_journal._batch = None
            self.undo_journal._batch_depth = 0
            self.undo_journal._batch_file = ""
        logger = host._safe_host_attr(self, "logger", None)
        if logger is not None:
            logger.exception("Glossary response apply failed; rolled back atomically:", exc)
        set_status_fn = host._safe_host_attr(self, "set_status", None)
        if callable(set_status_fn):
            set_status_fn(f"Glossary apply failed (rolled back): {exc}", is_error=True)
        host.messagebox.showerror(
            "Glossary Apply Failed",
            f"Failed to apply glossary response; all changes were rolled back:\n\n{exc}",
            parent=self,
        )
        return False

    self._dirty_state_changed()
    self._update_views()
    noop_count = len(vres.noop_candidates)
    noop_suffix = f" ({noop_count} unchanged kept)" if noop_count else ""
    msg = f"Applied glossary response to {len(committed_uids)} box(es){noop_suffix}"
    self.show_toast(f"✓ {msg}")
    lbl_status = host._safe_host_attr(self, "lbl_status", None)
    if lbl_status is not None:
        lbl_status.config(text=msg)
    return True


def _show_paste_preview_and_apply(
    self,
    script_text: str = "",
    source_label: str = "Script Paste",
    confirm: bool = True,
    auto_word_wrap: bool = False,
    _force_ordinary: bool = False,
    *,
    parsed_result: Optional[host.ParseResult] = None,
    start_box_index: Optional[int] = None,
) -> bool:
    """Unified method to parse, preview, and atomically apply script content to the open document (Phase 4 / Phase 5)."""
    if not self.current_doc or not self.current_doc.boxes:
        host.messagebox.showwarning("No Story Open", "Open a story bundle or text file first.")
        return False

    if parsed_result is not None:
        result = parsed_result
    else:
        if not script_text or not script_text.strip():
            host.messagebox.showwarning("Empty Script", "The provided script text contains no readable content.")
            return False

        if self._is_glossary_armed():
            if host.has_glossary_envelope(script_text):
                return self.on_paste_glossary_response(
                    script_text=script_text,
                    source_label=source_label,
                    confirm=confirm,
                    auto_word_wrap=auto_word_wrap,
                )
            if not _force_ordinary and self._has_active_glossary_session():
                if host.messagebox.askyesno.__module__ != "tkinter.messagebox" or host._safe_host_attr(self, "_test_bypass_dialogs", False):
                    use_glossary = host.messagebox.askyesno(
                        "Glossary Session Active",
                        f"An active Glossary v4 session exists, but {source_label} has no GLOSS-SESSION envelope.\n\n"
                        "Yes = Validate as Glossary Response\nNo = Paste as Ordinary Script",
                        parent=self,
                    )
                    if use_glossary:
                        return self.on_paste_glossary_response(
                            script_text=script_text,
                            source_label=source_label,
                            confirm=confirm,
                            auto_word_wrap=auto_word_wrap,
                        )
                else:
                    route = host.ask_glossary_or_ordinary_route(self, source_label=source_label)
                    if route == "cancel":
                        return False
                    if route == "glossary":
                        return self.on_paste_glossary_response(
                            script_text=script_text,
                            source_label=source_label,
                            confirm=confirm,
                            auto_word_wrap=auto_word_wrap,
                        )

        result = host.parse(script_text)

    if self._is_glossary_armed():
        ingress_leaks = []
        if result.metadata:
            for m_key in ("title", "subtitle", "summary"):
                m_val = getattr(result.metadata, m_key, None)
                if isinstance(m_val, str) and m_val:
                    ingress_leaks.extend(host.scan_xu003_text(m_val, location=f"Metadata ({m_key})"))
        for b_i, blk in enumerate(result.blocks):
            if getattr(blk, "speaker", None):
                ingress_leaks.extend(host.scan_xu003_text(blk.speaker, location=f"Block #{blk.index or (b_i + 1)} speaker"))
            if getattr(blk, "text", None):
                ingress_leaks.extend(host.scan_xu003_text(blk.text, location=f"Block #{blk.index or (b_i + 1)} body"))
            if getattr(blk, "seg_texts", None):
                for s_i, s_val in enumerate(blk.seg_texts):
                    if s_val:
                        ingress_leaks.extend(
                            host.scan_xu003_text(s_val, location=f"Block #{blk.index or (b_i + 1)} segment {s_i + 1}")
                        )
        if ingress_leaks:
            summary = host.format_xu003_summary(ingress_leaks)
            host.messagebox.showerror(
                "Placeholder Leak Blocked",
                f"Cannot apply ordinary script containing glossary placeholder token(s):\n\n{summary}",
                parent=self,
            )
            return False

    # Route @@! metadata-only payloads to Box 0 (AGENTS.md Rule 20 D4)
    if not result.blocks and not result.metadata.is_empty():
        if not self.current_doc.has_metadata():
            msg = "Metadata paste is not supported for this document type."
            self.show_toast(msg)
            self.set_status(msg, is_error=True)
            return False
        self._commit_widget_edit()
        old_meta = self.current_doc.get_metadata()
        saved_records = host.copy.deepcopy(self.current_doc.records)
        saved_removed = set(self.current_doc.removed_records)
        self.undo_journal.begin_batch("Paste Metadata (Box 0)", file_path=self.current_file_path)
        with self.undo_journal._lock:
            batch_start_len = len(self.undo_journal._batch.deltas) if self.undo_journal._batch else 0
        try:
            self.current_doc.set_metadata(
                title=result.metadata.title,
                subtitle=result.metadata.subtitle,
                summary=result.metadata.summary,
            )
            post_meta = self.current_doc.get_metadata()
            if post_meta == old_meta:
                self.current_doc.records = saved_records
                self.current_doc.removed_records = saved_removed
                self.current_doc._rebuild_boxes()
                self.show_toast("Metadata unchanged")
                return False
            self.undo_journal.record(
                host.MetadataDelta(
                    file_path=str(self.current_file_path or ""),
                    old_title=old_meta.get("title", ""),
                    old_subtitle=old_meta.get("subtitle", ""),
                    old_summary=old_meta.get("summary", ""),
                    new_title=post_meta.get("title", ""),
                    new_subtitle=post_meta.get("subtitle", ""),
                    new_summary=post_meta.get("summary", ""),
                )
            )
        except Exception as ex:
            self.current_doc.records = saved_records
            self.current_doc.removed_records = saved_removed
            self.current_doc._rebuild_boxes()
            with self.undo_journal._lock:
                if self.undo_journal._batch is not None:
                    del self.undo_journal._batch.deltas[batch_start_len:]
            self.logger.exception("Failed applying metadata paste:", ex)
            self.set_status(f"Failed applying metadata paste: {ex}", is_error=True)
            host.messagebox.showerror("Paste Failed", f"Failed to apply metadata:\n{ex}")
            return False
        finally:
            self.undo_journal.end_batch()
        self._mark_document_dirty(self.current_file_path)
        self._dirty_state_changed()
        self._update_views()
        self.show_toast("✓ Metadata applied to Box 0")
        return True

    if not result.blocks:
        host.messagebox.showwarning("No Dialogue Found", "No valid dialogue blocks found in script.")
        return False

    total_boxes = len(self.current_doc.boxes)
    if result.is_sparse:
        targets = []
        for blk in result.blocks:
            if blk.index is None or not (1 <= blk.index <= total_boxes):
                raise IndexError(f"Sparse index #{blk.index} is out of range. Document has {total_boxes} boxes.")
            targets.append((blk.index - 1, blk))
        count = len(targets)
        start_idx = 0
    else:
        start_idx = max(0, self.current_box_idx) if start_box_index is None else max(0, int(start_box_index))
        if start_idx >= total_boxes:
            start_idx = 0
        count = min(len(result.blocks), total_boxes - start_idx)
        if count <= 0:
            host.messagebox.showwarning("Target Full", "No remaining boxes available to paste into.")
            return False
        targets = [(start_idx + k, result.blocks[k]) for k in range(count)]

    supports_speaker_edit = bool(getattr(self.current_doc, "supports_speaker_edit", True))
    apply_speakers = supports_speaker_edit and any(
        bool(b.speaker.strip())
        or (result.format in ("csif", "unity3d") and b.is_narration and bool(b.raw_header))
        for _, b in targets
    )
    apply_meta = not result.metadata.is_empty()
    wrap_enabled = bool(auto_word_wrap)

    if confirm:
        # Headless / mocked test compatibility check
        if host.messagebox.askyesno.__module__ != "tkinter.messagebox" or getattr(self, "_test_bypass_dialogs", False):
            preview_lines = []
            for i in range(min(len(targets), 3)):
                t_idx, blk = targets[i]
                target_box_num = t_idx + 1
                snippet = " ".join(blk.text.splitlines())[:50]
                preview_lines.append(f"  Box {target_box_num} [{blk.speaker or 'Narration'}]: {snippet}")
            if len(targets) > 3:
                preview_lines.append(f"  ... and {len(targets) - 3} more boxes")
            if result.is_sparse:
                target_desc = ", ".join(f"Box {t_idx + 1}" for t_idx, _ in targets)
                prompt = (
                    f"Detected {len(result.blocks)} blocks ({result.format}).\n\n"
                    f"Target boxes: {target_desc} (sparse, of {total_boxes}).\n\n"
                    f"Preview:\n" + "\n".join(preview_lines) + "\n\n"
                    "Apply this script across these boxes?"
                )
            else:
                prompt = (
                    f"Detected {len(result.blocks)} blocks ({result.format}).\n\n"
                    f"Target range: Box {start_idx + 1} to Box {start_idx + count} (of {total_boxes}).\n\n"
                    f"Preview:\n" + "\n".join(preview_lines) + "\n\n"
                )
                if len(result.blocks) > count:
                    prompt += f"Note: {len(result.blocks) - count} excess blocks will be ignored.\n\n"
                prompt += "Apply this script across these boxes?"
            if not host.messagebox.askyesno("Paste Across Boxes", prompt, parent=self):
                return False
        else:
            dlg = host.ScriptPastePreviewDialog(self, result, start_idx if not result.is_sparse else 0, source_label=source_label)
            self.wait_window(dlg)
            if not dlg.confirmed:
                return False
            apply_speakers = dlg.apply_speakers
            apply_meta = dlg.apply_metadata
            wrap_enabled = bool(getattr(dlg, "auto_word_wrap", False))

    # Atomic commit via batch undo
    self._commit_widget_edit()
    locked_set = {
        idx for idx in range(total_boxes) if self.is_box_locked(idx)
    }
    skipped_locked = 0
    still_over_3 = 0

    effective_result = result
    effective_targets = targets
    if wrap_enabled:
        measure_fn, safe_w = self._get_word_wrap_params()
        wrapped_blocks: List[host.DialogueBlock] = []
        for blk in result.blocks:
            w_res = host.wrap_text(blk.text, measure_fn, safe_w, reflow_existing_breaks=False)
            wrapped_blocks.append(
                host.DialogueBlock(
                    speaker=blk.speaker,
                    text=w_res.wrapped_text,
                    is_narration=blk.is_narration,
                    index=blk.index,
                    raw_header=blk.raw_header,
                )
            )
        effective_result = host.ParseResult(
            blocks=wrapped_blocks,
            metadata=result.metadata,
            is_sparse=result.is_sparse,
            format=result.format,
            warnings=list(result.warnings),
        )
        if result.is_sparse:
            effective_targets = [
                (blk.index - 1, blk) for blk in wrapped_blocks if blk.index is not None
            ]
        else:
            effective_targets = [(start_idx + k, wrapped_blocks[k]) for k in range(count)]

    is_ls_doc = self._is_lipsync_doc(self.current_doc)
    old_meta = self.current_doc.get_metadata()
    pre_box_count = len(self.current_doc.boxes)
    saved_state = self.current_doc.snapshot_state() if is_ls_doc else None
    saved_records = None if is_ls_doc else host.copy.deepcopy(self.current_doc.records)
    saved_removed = None if is_ls_doc else set(self.current_doc.removed_records)
    saved_locked_uids = set(getattr(self, "_locked_box_uids", set()))
    saved_jp_by_uid = dict(getattr(self, "_original_jp_by_uid", {}))
    saved_box_idx = self.current_box_idx
    saved_is_box0 = getattr(self, "is_box0_active", False)
    new_box_idx = saved_box_idx

    target_snapshots = []
    for b_idx, new_blk in effective_targets:
        if b_idx in locked_set:
            skipped_locked += 1
            continue
        old_box = self.current_doc.boxes[b_idx]
        old_uid = host._get_box_uid(old_box)
        old_seg_texts = [host.game_to_xuat(s.text) for s in old_box.segs] if len(old_box.segs) > 1 else None
        if wrap_enabled and self._measure_dialogue_metrics(new_blk.text)["has_line_overflow"]:
            still_over_3 += 1
        target_snapshots.append(
            (b_idx, old_uid, old_box.speaker, old_box.clean_text, old_seg_texts, len(old_box.segs), new_blk)
        )

    self.undo_journal.begin_batch(f"Apply Script ({source_label})", file_path=self.current_file_path)
    with self.undo_journal._lock:
        batch_start_len = len(self.undo_journal._batch.deltas) if self.undo_journal._batch else 0
    applied_count = 0
    meta_applied = False
    has_changes = False
    try:
        applied_count = host.apply_to_document(
            self.current_doc,
            effective_result,
            mode="replace",
            overflow="ignore",
            start_box_index=start_idx if not effective_result.is_sparse else 0,
            apply_speakers=apply_speakers,
            apply_metadata=apply_meta,
            locked_indices=locked_set,
        )

        post_meta = self.current_doc.get_metadata()
        meta_applied = bool(apply_meta and not effective_result.metadata.is_empty() and post_meta != old_meta)

        resolved_targets = []
        merged = (len(self.current_doc.boxes) != pre_box_count)
        for b_idx, old_uid, old_sp, old_tx, old_seg_texts, orig_seg_count, _new_blk in target_snapshots:
            updated_idx = None
            updated_box = None
            if old_uid is not None:
                for cur_i, cur_b in enumerate(self.current_doc.boxes):
                    if host._get_box_uid(cur_b) == old_uid:
                        updated_idx = cur_i
                        updated_box = cur_b
                        break
            if updated_box is None and not merged and 0 <= b_idx < len(self.current_doc.boxes):
                updated_idx = b_idx
                updated_box = self.current_doc.boxes[b_idx]
            if updated_box is None or len(updated_box.segs) != orig_seg_count:
                merged = True
                break
            resolved_targets.append((updated_idx, old_uid, old_sp, old_tx, old_seg_texts, updated_box))

        pending_deltas: List[Any] = []
        mutated_box_uids: List[Tuple[int, Optional[int]]] = []
        if merged:
            new_box_idx = max(0, min(saved_box_idx, len(self.current_doc.boxes) - 1)) if self.current_doc.boxes else 0
            pending_deltas.append(
                host.DocumentRecordsDelta(
                    file_path=str(self.current_file_path or ""),
                    old_records=saved_records,
                    new_records=host.copy.deepcopy(self.current_doc.records),
                    old_removed_records=saved_removed,
                    new_removed_records=set(self.current_doc.removed_records),
                    old_box_idx=saved_box_idx,
                    new_box_idx=new_box_idx,
                    old_is_box0=saved_is_box0,
                    new_is_box0=saved_is_box0,
                    old_locked_uids=saved_locked_uids,
                    new_locked_uids=set(getattr(self, "_locked_box_uids", saved_locked_uids)),
                    old_jp_by_uid=saved_jp_by_uid,
                    new_jp_by_uid=dict(getattr(self, "_original_jp_by_uid", saved_jp_by_uid)),
                )
            )
            for _b_idx, old_uid, _osp, _otx, _osegs, _osc, _nblk in target_snapshots:
                if old_uid is None:
                    continue
                for cur_i, cur_b in enumerate(self.current_doc.boxes):
                    if any(getattr(s.record, "uid", None) == old_uid for s in cur_b.segs):
                        mutated_box_uids.append((cur_i, host._get_box_uid(cur_b)))
                        break
        else:
            if meta_applied:
                pending_deltas.append(
                    host.MetadataDelta(
                        file_path=str(self.current_file_path or ""),
                        old_title=old_meta.get("title", ""),
                        old_subtitle=old_meta.get("subtitle", ""),
                        old_summary=old_meta.get("summary", ""),
                        new_title=post_meta.get("title", ""),
                        new_subtitle=post_meta.get("subtitle", ""),
                        new_summary=post_meta.get("summary", ""),
                    )
                )
            for updated_idx, old_uid, old_sp, old_tx, old_seg_texts, updated_box in resolved_targets:
                new_sp = updated_box.speaker
                new_tx = updated_box.clean_text
                new_seg_texts = [host.game_to_xuat(s.text) for s in updated_box.segs] if len(updated_box.segs) > 1 else None
                if new_sp == old_sp and new_tx == old_tx and new_seg_texts == old_seg_texts:
                    continue
                pending_deltas.append(
                    host.BoxEditDelta(
                        box_index=updated_idx,
                        old_speaker=old_sp,
                        new_speaker=new_sp,
                        old_text=old_tx,
                        new_text=new_tx,
                        file_path=str(self.current_file_path or ""),
                        box_uid=old_uid,
                        old_seg_texts=old_seg_texts,
                        new_seg_texts=new_seg_texts,
                        source="paste_script",
                    )
                )
                mutated_box_uids.append((updated_idx, host._get_box_uid(updated_box)))

        for d_obj in pending_deltas:
            self.undo_journal.record(d_obj)

        has_changes = bool(pending_deltas)
        if mutated_box_uids:
            if not hasattr(self, "_modified_box_uids"):
                self._modified_box_uids = set()
            for m_idx, m_uid in mutated_box_uids:
                self._modified_boxes.add(m_idx)
                self._track_modified_box_uid(m_idx)
                if m_uid is not None:
                    self._modified_box_uids.add(m_uid)
        if merged:
            self.current_box_idx = new_box_idx
            if hasattr(self, "_resync_box_indices_from_uids"):
                self._resync_box_indices_from_uids()
    except Exception as ex:
        if is_ls_doc and saved_state is not None:
            self.current_doc.restore_state(saved_state)
        else:
            self.current_doc.records = saved_records
            self.current_doc.removed_records = saved_removed
            self.current_doc._rebuild_boxes()
        with self.undo_journal._lock:
            if self.undo_journal._batch is not None:
                del self.undo_journal._batch.deltas[batch_start_len:]
        self.logger.exception("Failed applying script paste:", ex)
        self.set_status(f"Failed applying script paste: {ex}", is_error=True)
        host.messagebox.showerror("Paste Failed", f"Failed to apply script:\n{ex}")
        return False
    finally:
        self.undo_journal.end_batch()

    if applied_count > 0 or meta_applied:
        if has_changes:
            self._mark_document_dirty(self.current_file_path)
        self._dirty_state_changed()
        self._update_views()
    msg = f"✓ Applied script across {applied_count} boxes"
    if skipped_locked > 0:
        msg += f" ({skipped_locked} locked boxes preserved)"
    if wrap_enabled:
        msg += f" | {still_over_3} still >3 lines"
    self.show_toast(msg)
    self.lbl_status.config(text=f"Applied {source_label} across {applied_count} boxes.")
    return True


def on_paste_cross_box(self, confirm: bool = True) -> None:
    """Apply multi-box translation from clipboard using CSIF codec with mode='replace' (Part C.3 / Phase 4)."""
    self._flush_quick_edit_session()
    if not self.current_doc or not self.current_doc.boxes:
        host.messagebox.showwarning("No Story Open", "Open a story bundle or text file first.")
        return

    clip = self.safe_clipboard_get()
    if not clip.strip():
        host.messagebox.showwarning("Clipboard Empty", "Clipboard does not contain any readable text.")
        return

    self._show_paste_preview_and_apply(clip, source_label="Clipboard Paste", confirm=confirm)


def _xuat_candidates(self):
    """Capture settings only. Resolve paths inside the scanner."""
    return tuple(vars(self).get("xuat_search_roots") or
                 ([self.project_folder] if vars(self).get("project_folder") else []))


def _get_xuat_index_roots(self) -> List[host.Path]:
    return host.resolve_xuat_text_roots(self._xuat_candidates())


def _cache_sources(self, include_disabled=False) -> host.CacheSources:
    # _get_backup_dir creates directories and must never be called by a reader.
    base = host.Path(self.backup_folder or host.SCRIPT_DIR / "backups")
    backup = base if base.name.casefold() == "backup translation" else base / "BackUp Translation"
    enabled = dict.fromkeys(self.xuat_cache_enabled, True) if include_disabled else self.xuat_cache_enabled
    return host.CacheSources(enabled["active"], backup if enabled["backup"] else None,
                        self._get_xuat_archive_dir() if enabled["archive"] else None)


def _supersede_xuat_build(self):
    if self._xuat_loading and getattr(self, "_progress_mgr", None):
        self._progress_mgr.cancel("reload_xuat", self._xuat_index_seq)
    self._xuat_index_seq += 1
    if self._xuat_index_cancel is not None:
        self._xuat_index_cancel.set()
    self._xuat_index_cancel = None
    self._xuat_index_callbacks.clear()
    cancelled = vars(self).pop("_xuat_on_superseded", None)
    self._xuat_loading = False
    self._xuat_state = host.CacheState.UNINITIALIZED
    if self._xuat_index_poll_id is not None:
        self.after_cancel(self._xuat_index_poll_id)
        self._xuat_index_poll_id = None
    seq = self._xuat_index_seq
    if cancelled:
        cancelled()
    return seq


def _publish_xuat(self, snapshot, *, unavailable):
    self._xuat_loading = False
    self._xuat_state = snapshot.state if snapshot is not None else unavailable
    snapshot_changed = snapshot != self.xuat_entries
    if snapshot_changed:
        self._xuat_revision += 1
        self._xuat_choices.clear()
        for mapping in (self._mtl_all_results, self._mtl_all_statuses, self._mtl_all_errors):
            for ctx in list(mapping):
                if ctx[-1] == "XUAT Cache":
                    del mapping[ctx]
    self.xuat_index = snapshot.game if snapshot is not None else None
    self.xuat_entries = snapshot
    from ui.xuat_cache import external_gated, invalidate_external, sync_card, usable
    if snapshot_changed or not usable(self):
        invalidate_external(self)
    if self._mtl_drawer_cards:
        sync_card(self)
    if vars(self).get("_mtl_drawer_mode", "dialogue") == "all_script" and (
        (vars(self).get("var_mtl_all_engine") is not None and self.var_mtl_all_engine.get() == "XUAT Cache")
        or external_gated(self)
    ) and hasattr(self, "_refresh_mtl_all_script_view"):
        self._refresh_mtl_all_script_view(preserve_scroll=True)


def _refresh_xuat_index_async(
    self,
    on_ready: Optional[Callable[[Optional[host.XuatIndex], Optional[str]], None]] = None,
    show_progress: bool = True,
    on_superseded: Optional[Callable[[], None]] = None,
) -> int:
    """Start background XUAT dictionary indexing and report via unified progress controller (Rule 15 / U-13)."""
    seq = self._supersede_xuat_build()
    if seq != self._xuat_index_seq:
        if on_superseded:
            on_superseded()
        return seq
    candidates = self._xuat_candidates()
    self._xuat_build_candidates = candidates
    sources = self._cache_sources()
    previous = self.xuat_entries
    old_game = self.xuat_index
    cancel_ev = self._xuat_index_cancel = host.threading.Event()
    if not candidates and not sources.backup and not sources.archive:
        # No configured paths to probe. Preserve the empty Import callback.
        self._publish_xuat(host.CacheSnapshot(sources, host.XuatIndex(), host.XuatIndex(), host.XuatIndex()))
        if on_ready is not None:
            on_ready(None, None)
        return seq

    self._xuat_loading = True
    self._xuat_state = host.CacheState.LOADING
    if self._mtl_drawer_cards:
        from ui.xuat_cache import sync_card
        sync_card(self)
    self._xuat_on_superseded = on_superseded
    if on_ready is not None:
        self._xuat_index_callbacks.append((seq, on_ready))

    mgr = getattr(self, "_progress_mgr", None) if show_progress else None
    if mgr is not None:
        mgr.start("reload_xuat", seq, "Reloading XUAT translations...", cancel_event=cancel_ev)

    # Capture pure-Python locals only (NEVER capture self/Tk widgets in worker closure!)
    out_q = self._xuat_index_queue
    progress_lock = mgr._progress_lock if mgr is not None else None
    latest_progress = mgr._latest_progress if mgr is not None else None

    def _on_idx_progress(cnt: int, fname: str) -> None:
        if cancel_ev.is_set() or progress_lock is None or latest_progress is None:
            return
        with progress_lock:
            latest_progress["reload_xuat"] = (seq, -1.0, f"Reloading XUAT ({cnt} files): {fname}")

    def _worker() -> None:
        try:
            idx = host.build_xuat_index(candidates, cancel_event=cancel_ev, progress_cb=_on_idx_progress,
                                   previous=old_game)
            snapshot = host.CacheSnapshot.build(sources, idx, previous, cancel_ev)
            if cancel_ev.is_set():
                out_q.put(("xuat_index_error", seq, "Refresh cancelled"))
            else:
                out_q.put(("xuat_index_ready", seq, snapshot))
        except Exception as exc:
            out_q.put(("xuat_index_error", seq, str(exc)))

    t = host.threading.Thread(target=_worker, daemon=True)
    try:
        t.start()
    except RuntimeError as exc:
        out_q.put(("xuat_index_error", seq, str(exc)))
    self._xuat_index_thread = t
    if self._xuat_index_poll_id is None and self.winfo_exists():
        self._xuat_index_poll_id = self.after(50, self._poll_xuat_index_queue)
    return seq


def _poll_xuat_index_queue(self) -> None:
    """Poll background XUAT index builds strictly while a build is in flight (BUG-27 / U-13)."""
    self._xuat_index_poll_id = None
    if not self.winfo_exists() or getattr(self, "_destroyed", False):
        return
    processing_seq = self._xuat_index_seq
    latest_applied = False
    latest_idx: Optional[host.XuatIndex] = None
    latest_err: Optional[str] = None
    mgr = getattr(self, "_progress_mgr", None)

    try:
        while True:
            kind, seq, payload = self._xuat_index_queue.get_nowait()
            if seq != self._xuat_index_seq:
                continue
            token = vars(self).get("_xuat_index_cancel")
            if token is not None and token.is_set():
                kind, payload = "xuat_index_error", "Refresh cancelled"
            if kind == "xuat_index_ready":
                snapshot = payload if isinstance(payload, host.CacheSnapshot) else None
                if snapshot is not None:
                    if (snapshot.sources != self._cache_sources()
                            or vars(self).get("_xuat_build_candidates", ()) != self._xuat_candidates()):
                        self._refresh_xuat_index_async()
                        return
                    self._publish_xuat(payload)
                    payload = payload.game
                else:
                    # Legacy queue producers supply a bare active-game index.
                    self.xuat_index = payload
                    self.xuat_entries = None
                    self._xuat_state = host.CacheState.UNINITIALIZED
                    self._xuat_loading = False
                latest_idx = payload
                latest_applied = True
                # Report all enabled categories before legacy Import receives game only.
                if snapshot is not None:
                    total_fail = snapshot.total_failure_count() if hasattr(snapshot, "total_failure_count") else 0
                    n_warn = snapshot.decode_warning_count() if hasattr(snapshot, "decode_warning_count") else 0
                    logger = vars(self).get("logger") if hasattr(self, "__dict__") else getattr(self, "logger", None)
                    if logger is not None:
                        if not snapshot.complete or total_fail > 0:
                            logger.warning(
                                "XUAT Index",
                                f"XUAT scan incomplete ({total_fail} failure(s)): {snapshot.problem}",
                            )
                            for diag_line in snapshot.diagnostic_lines(max_items=20):
                                logger.warning("XUAT Index", f"  {diag_line}")
                        if n_warn > 0:
                            logger.warning(
                                "XUAT Index",
                                f"XUAT scan skipped {n_warn} corrupt file(s); healthy files remain active (missing entries may fall back to external MTL).",
                            )
                            if hasattr(snapshot, "warning_diagnostic_lines"):
                                for warn_line in snapshot.warning_diagnostic_lines(max_items=20):
                                    logger.warning("XUAT Index", f"  {warn_line}")
                        excluded_rows = [
                            (cat_name, ex_path)
                            for cat_name, idx in snapshot.enabled.items()
                            for ex_path in getattr(idx, "excluded_paths", ())
                        ]
                        if excluded_rows:
                            logger.info(
                                "XUAT Index",
                                f"XUAT excluded {len(excluded_rows)} path(s): "
                                + ", ".join(f"[{c}] {p}" for c, p in excluded_rows[:10]),
                            )
                    if mgr is not None:
                        if snapshot.complete:
                            if n_warn > 0:
                                first_warn = snapshot.first_warning_summary() if hasattr(snapshot, "first_warning_summary") else ""
                                warn_msg = f"{snapshot.summary()} — {first_warn}" if first_warn else snapshot.summary()
                                mgr.complete("reload_xuat", seq, warn_msg)
                            else:
                                mgr.complete("reload_xuat", seq, snapshot.summary())
                        else:
                            first_diag = snapshot.first_failure_summary() if hasattr(snapshot, "first_failure_summary") else ""
                            fail_msg = f"{snapshot.summary()} — {first_diag}" if first_diag else snapshot.summary()
                            mgr.fail("reload_xuat", seq, fail_msg)
                elif mgr is not None:
                    n_indexed = len(getattr(payload, "files_indexed", ())) if payload is not None else 0
                    n_scanned = getattr(payload, "files_scanned", n_indexed) if payload is not None else 0
                    n_skipped = len(getattr(payload, "skipped_files", ())) if payload is not None else 0
                    n_entries = getattr(payload, "entries_read", getattr(payload, "entry_count", 0)) if payload is not None else 0
                    n_unique = getattr(payload, "unique_keys", 0) if payload is not None else 0
                    n_dup = getattr(payload, "duplicate_entries", 0) if payload is not None else 0
                    skip_part = f", Skipped: {n_skipped}" if n_skipped else ""
                    mgr.complete(
                        "reload_xuat",
                        seq,
                        (
                            f"XUAT index reloaded (Scanned: {n_scanned}, Indexed: {n_indexed}"
                            f"{skip_part} | Entries: {n_entries}, Unique: {n_unique}, Dup: {n_dup})."
                        ),
                    )
            elif kind == "xuat_index_error":
                if vars(self).get("_xuat_loading"):
                    self._publish_xuat(None)
                self.logger.warning("XUAT Index", f"Background XUAT index failed: {payload}")
                latest_err = str(payload)
                latest_applied = True
                if mgr is not None:
                    if payload == "Refresh cancelled":
                        mgr.cancel("reload_xuat", seq, payload)
                    else:
                        mgr.fail("reload_xuat", seq, f"XUAT index reload failed: {payload}")
    except host.queue.Empty:
        pass

    if latest_applied:
        self._xuat_on_superseded = None
        pending_cbs = list(getattr(self, "_xuat_index_callbacks", ()))
        self._xuat_index_callbacks = []
        for _cb_seq, cb in pending_cbs:
            if processing_seq != self._xuat_index_seq or getattr(self, "_destroyed", False):
                break
            try:
                cb(latest_idx, latest_err)
            except Exception as exc:
                self.logger.exception("XUAT refresh callback failed", exc)
    elif self.winfo_exists() and not getattr(self, "_destroyed", False):
        self._xuat_index_poll_id = self.after(50, self._poll_xuat_index_queue)


def _get_or_build_xuat_index(self, force_rebuild: bool = False) -> host.XuatIndex:
    """Return unified XuatIndex (D11), building synchronously if not yet cached."""
    strict_roots = self._get_xuat_index_roots()
    self._supersede_xuat_build()
    # The synchronous Import API never discovers auxiliary sources or
    # authorizes a cache-enabled request. Those require a fresh worker scan.
    previous = None if force_rebuild else self.xuat_index
    self._publish_xuat(None, unavailable=host.CacheState.UNINITIALIZED)
    idx = self.xuat_index = host.build_xuat_index(strict_roots, previous=previous)
    return idx


def on_import_from_xuat(self, xuat_index: Optional[host.XuatIndex] = None) -> Optional["ImportFromXUATDialog"]:
    """Open separate floating Import from XUAT resolver; auto-closes MTL drawer (FEAT-14 / U-B34)."""
    if not self.current_doc or not self.current_doc.boxes:
        host.messagebox.showwarning("No Story Open", "Open a story bundle or text file first.", parent=self)
        return None

    # Auto-close docked MTL drawer when opening Import from XUAT
    if getattr(self, "_side_drawer_visible", False) and getattr(self, "_side_drawer_tab", "") == "mtl":
        self._close_side_drawer()

    idx = xuat_index if xuat_index is not None else self._get_or_build_xuat_index()
    existing = getattr(self, "_import_xuat_dialog", None)
    if existing is not None:
        try:
            if existing.winfo_exists():
                existing.lift()
                existing.focus_force()
                return existing
        except Exception:
            pass

    dlg = host.ImportFromXUATDialog(self, idx)
    self._import_xuat_dialog = dlg
    return dlg


def _get_xuat_archive_dir(self) -> host.Path:
    """Return configured XUAT archive directory, defaulting to SCRIPT_DIR/backups/xuat_archive."""
    raw_dir = getattr(self, "xuat_archive_dir", None)
    if raw_dir:
        return host.Path(raw_dir)
    return host.default_archive_dir(host.SCRIPT_DIR)


def _on_toggle_xuat_safety_backup(self) -> None:
    """Toggle automatic XUAT safety backups (Debug > Safety), requiring confirmation to turn OFF."""
    new_val = bool(self.var_xuat_safety_backup.get())
    if not new_val:
        ok = host.messagebox.askyesno(
            "Disable Automatic XUAT Safety Backups?",
            "Disabling 'Auto-backup XUAT files before cleanup edits' means modified or emptied "
            "XUAT files will NOT receive a per-file safety backup before cleanup writes.\n\n"
            "Disable automatic XUAT safety backups?",
            icon="warning",
            default=host.messagebox.NO,
            parent=self,
        )
        if not ok:
            self.var_xuat_safety_backup.set(True)
            self.xuat_safety_backup_enabled = True
            return
    self.xuat_safety_backup_enabled = new_val
    self._save_user_prefs(silent=True)
    state_lbl = "ON" if new_val else "OFF (Not Recommended)"
    self.logger.info("UI / Theme / Config", f"XUAT cleanup safety backup toggled: {state_lbl}")
    self.lbl_status.config(text=f"XUAT cleanup safety backup: {state_lbl}")
    cleanup_dlg = getattr(self, "_xuat_cleanup_dialog", None)
    if cleanup_dlg is not None:
        try:
            if cleanup_dlg.winfo_exists():
                cleanup_dlg._refresh_safety_banner()
        except Exception:
            pass


def _on_xuat_cleanup_settings_dialog(self) -> Optional["XuatCleanupSettingsDialog"]:
    """Open Debug > Safety > XUAT Cleanup & Archive Settings... modal dialog."""
    existing = getattr(self, "_xuat_cleanup_settings_dialog", None)
    if existing is not None:
        try:
            if existing.winfo_exists():
                existing.lift()
                existing.focus_force()
                return existing
        except Exception:
            pass
    dlg = host.XuatCleanupSettingsDialog(self)
    self._xuat_cleanup_settings_dialog = dlg
    return dlg


def _close_existing_xuat_cleanup_dialog(self) -> bool:
    """Close any existing _xuat_cleanup_dialog safely; clear reference only when destroyed (MAP-019)."""
    existing = getattr(self, "_xuat_cleanup_dialog", None)
    if existing is None:
        return True
    still_exists = False
    try:
        still_exists = bool(existing.winfo_exists())
    except host.tk.TclError:
        still_exists = False
    except Exception as exc:
        if getattr(self, "logger", None):
            self.logger.warning("XUAT Cleanup", f"Failed checking XUAT cleanup dialog state: {exc}")
        return False

    if still_exists:
        try:
            if hasattr(existing, "_on_close"):
                existing._on_close(interactive=False)
            else:
                existing.destroy()
        except host.tk.TclError as exc:
            if getattr(self, "logger", None):
                self.logger.warning("XUAT Cleanup", f"TclError closing XUAT cleanup dialog: {exc}")
        except Exception as exc:
            if getattr(self, "logger", None):
                self.logger.error("XUAT Cleanup", f"Failed closing existing XUAT cleanup dialog: {exc}")
            return False

        try:
            still_exists = bool(existing.winfo_exists())
        except host.tk.TclError:
            still_exists = False
        except Exception as exc:
            if getattr(self, "logger", None):
                self.logger.warning("XUAT Cleanup", f"Failed verifying XUAT cleanup dialog teardown: {exc}")
            return False

    if still_exists:
        if getattr(self, "logger", None):
            self.logger.warning("XUAT Cleanup", "Existing XUAT cleanup dialog remains alive after close; keeping reference.")
        return False

    self._xuat_cleanup_dialog = None
    return True


def on_clean_archive_xuat(self, xuat_index: Optional[host.XuatIndex] = None) -> Optional["XuatCleanupDialog"]:
    """Open XUAT Translation Archiving dialog asynchronously against the active story (Tools -> XUAT Translation Archiving...)."""
    if not self.current_doc or not self.current_doc.boxes:
        host.messagebox.showwarning("No Story Open", "Open a story bundle or text file first.", parent=self)
        return None

    if not self._close_existing_xuat_cleanup_dialog():
        existing = getattr(self, "_xuat_cleanup_dialog", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    existing.focus_force()
            except host.tk.TclError:
                pass
        return existing

    fps = dict(getattr(xuat_index, "file_fingerprints", {}) or {}) if xuat_index is not None else {}
    dlg = host.XuatCleanupDialog(
        self,
        xuat_index=xuat_index,
        doc=self.current_doc,
        applied_records=(),
        source_fingerprints=fps,
        mode="manual",
        xuat_roots=self._get_xuat_index_roots() if xuat_index is None else None,
    )
    self._xuat_cleanup_dialog = dlg
    return dlg
