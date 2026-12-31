"""Saved checkpoints, undo and redo navigation, and delta replay."""

from __future__ import annotations

from typing import Any, List, Optional, Tuple, Union

from ui.kernels import adv_host_kernel
from ui.legacy_seam import legacy_host as host


def _record_saved_checkpoint(self, file_path: Optional[Union[str, host.Path]],
                              doc: Optional[Any], plain_text: str = "") -> None:
    """Record saved-state fingerprint for a document (S2 / Rule 13).

    Story docs: SHA-256 of doc.to_v2_text(). Plain-text: SHA-256 of plain_text.
    Called at: open_file() fresh load, open_file() reload_from_disk=True, on_save() primary success.
    Never mutates dirty flags; purely stores a comparison baseline.
    """
    if not file_path:
        return
    key = str(host.Path(file_path).resolve())
    try:
        content = self._doc_checkpoint_content(doc, plain_text)
        self._saved_state_checkpoints[key] = host.hashlib.sha256(
            content.encode("utf-8", errors="replace")
        ).hexdigest()
    except Exception as exc:
        self._saved_state_checkpoints.pop(key, None)
        if getattr(self, "logger", None):
            self.logger.warning("Checkpoint", f"Failed recording saved checkpoint for '{key}': {exc}")

    adv_host_kernel.record_saved_baseline(self, key, doc)


def _evaluate_checkpoints_for_op(self, op: Any) -> None:
    """After undo/redo delta loop: compare live fingerprints to saved checkpoints (S2).

    For each path touched by the op:
    - If a checkpoint exists and the live fingerprint matches → mark clean.
    - If no checkpoint exists → leave dirty as set by _mark_document_dirty (never clear speculatively).
    """
    touched: set = set()
    for delta in op.deltas:
        fp = getattr(delta, "file_path", None)
        if fp:
            try:
                touched.add(host.Path(fp).resolve())
            except Exception:
                pass
        elif hasattr(delta, "per_file"):
            for item in delta.per_file:
                try:
                    fpath_str = item[0]
                    touched.add(host.Path(fpath_str).resolve())
                except Exception:
                    pass
    if self.current_file_path:
        try:
            touched.add(host.Path(self.current_file_path).resolve())
        except Exception:
            pass

    for p in touched:
        key = str(p)
        entry = self.open_documents.get(p)
        if entry is None and hasattr(self, "_find_open_doc_key"):
            open_k = self._find_open_doc_key(p)
            if open_k is not None:
                entry = self.open_documents.get(open_k)
                key = str(open_k)
        if entry is not None:
            if entry.get("stale_disk_diverged", False):
                entry["dirty"] = True
                if self.current_file_path:
                    try:
                        if self._norm_meta_path_key(self.current_file_path) == self._norm_meta_path_key(p):
                            self.is_dirty = True
                    except Exception:
                        pass
                continue
            saved_fp = self._saved_state_checkpoints.get(key)
            if not isinstance(saved_fp, str) or not saved_fp:
                # Baseline absent or invalidated (e.g. failed checkpoint snapshot):
                # consult undo_journal revision when file has recorded journal history.
                journal = getattr(self, "undo_journal", None)
                if journal is not None and hasattr(journal, "_lock"):
                    try:
                        with journal._lock:
                            j_state = journal._get_state(p)
                            has_history = bool(j_state.undo_stack or j_state.redo_stack or j_state.saved_revision != 0)
                            is_clean = (j_state.revision == j_state.saved_revision)
                        if has_history:
                            entry["dirty"] = not is_clean
                            if self.current_file_path:
                                try:
                                    if self._norm_meta_path_key(self.current_file_path) == self._norm_meta_path_key(p):
                                        self.is_dirty = not is_clean
                                except Exception:
                                    pass
                    except Exception as exc:
                        if getattr(self, "logger", None):
                            self.logger.warning("Checkpoint", f"Fallback dirty evaluation failed for '{key}': {exc}")
                continue
            try:
                doc = entry["subtitle"].doc if entry.get("subtitle") else entry.get("doc")
                live_content = self._doc_checkpoint_content(doc, entry.get("plain_text", ""))
                live_fp = host.hashlib.sha256(live_content.encode("utf-8", errors="replace")).hexdigest()
            except Exception as exc:
                if getattr(self, "logger", None):
                    self.logger.warning("Checkpoint", f"Failed computing live checkpoint for '{key}': {exc}")
                if any(getattr(d, "native_adv_override", None) is not None for d in op.deltas):
                    raise
                continue

            is_clean = (live_fp == saved_fp)
            entry["dirty"] = not is_clean
            if self.current_file_path:
                try:
                    if self._norm_meta_path_key(self.current_file_path) == self._norm_meta_path_key(p):
                        self.is_dirty = not is_clean
                except Exception:
                    pass
        elif self.current_file_path:
            try:
                if host.Path(self.current_file_path).resolve() == p and hasattr(self, "undo_journal"):
                    is_clean = self.undo_journal.is_clean(p)
                    self.is_dirty = not is_clean
            except Exception:
                pass


def _confirm_closed_files_for_op(self, op: Any, is_undo: bool = True) -> bool:
    """Prompt before modifying closed files on disk during Undo/Redo (BUG-24 / AGENTS.md §16)."""
    if not op or not hasattr(op, "deltas"):
        return True

    closed_paths: List[host.Path] = []
    all_paths: List[host.Path] = []
    for delta in op.deltas:
        if isinstance(delta, host.BulkFileDelta):
            for item in delta.per_file:
                fp = host.Path(item[0]).resolve()
                all_paths.append(fp)
                if self._find_open_doc_key(fp) is None:
                    closed_paths.append(fp)

    if not closed_paths:
        return True

    action = "Undo" if is_undo else "Redo"
    file_lines = []
    for p in all_paths:
        status = " (closed - will touch disk)" if p in closed_paths else " (open tab)"
        file_lines.append(f"  • {p.name}{status}")

    msg = (
        f"{action} across multiple files:\n\n"
        f"Operation: {getattr(op, 'label', 'Bulk Operation')}\n\n"
        f"The following {len(all_paths)} file(s) will be modified on disk,\n"
        f"including {len(closed_paths)} file(s) not currently open:\n\n"
        + "\n".join(file_lines)
        + f"\n\nProceed with {action} across these files?"
    )
    ans = host.messagebox.askyesno(
        f"Confirm Multi-File {action}",
        msg,
        default=host.messagebox.NO,
        icon=host.messagebox.WARNING,
    )
    return bool(ans)


def _restore_failed_undo_op(self, cur_fp: Optional[str], op: Any, was_undo: bool) -> None:
    """Restore undo_journal stack & revision if applying an operation fails or aborts (MAP-013/032)."""
    journal = getattr(self, "undo_journal", None)
    if journal is None or not hasattr(journal, "_lock"):
        return
    with journal._lock:
        state = journal._get_state(cur_fp)
        if was_undo:
            if state.redo_stack and state.redo_stack[-1] is op:
                state.redo_stack.pop()
                state.undo_stack.append(op)
                state.revision += 1
        else:
            if state.undo_stack and state.undo_stack[-1] is op:
                state.undo_stack.pop()
                state.redo_stack.append(op)
                state.revision -= 1


def _should_sync_clean_view_after_history(self) -> bool:
    """Page View remains editable alongside a story preview."""
    if getattr(self, "is_box0_active", False):
        return False
    var_cont = getattr(self, "var_continuous_view", None)
    if var_cont is not None and var_cont.get():
        return False
    var_prev = getattr(self, "var_preview_compiled", None)
    if not self.current_doc and var_prev is not None and var_prev.get():
        return False
    return True


def _after_undo_redo_jump(self, prev_target: int) -> str:
    """Sync open-doc state, scroll/focus jumped editor, and return destination suffix when target changed."""
    new_target = -1 if getattr(self, "is_box0_active", False) else int(getattr(self, "current_box_idx", 0))
    cur_p = getattr(self, "current_file_path", None)
    open_docs = getattr(self, "open_documents", None)
    if cur_p and isinstance(open_docs, dict) and open_docs:
        open_k = self._find_open_doc_key(cur_p) if hasattr(self, "_find_open_doc_key") else host.Path(cur_p).resolve()
        if open_k and open_k in open_docs:
            open_docs[open_k]["current_box_idx"] = max(0, int(getattr(self, "current_box_idx", 0)))
            open_docs[open_k]["is_box0_active"] = bool(getattr(self, "is_box0_active", False))

    if new_target != prev_target:
        var_cont = getattr(self, "var_continuous_view", None)
        var_prev = getattr(self, "var_preview_compiled", None)
        if not (var_cont is not None and var_cont.get()):
            grab_fn = getattr(self, "grab_current", None)
            try:
                cur_grab = grab_fn() if callable(grab_fn) else None
            except Exception:
                cur_grab = None
            if cur_grab is None or cur_grab == self:
                target_w = None
                if getattr(self, "is_box0_active", False):
                    target_w = getattr(self, "txt_box0_summary", None)
                elif self.current_doc or not (var_prev is not None and var_prev.get()):
                    target_w = getattr(self, "txt_dialogue", None)
                if target_w is not None:
                    try:
                        if target_w.winfo_exists():
                            target_w.see("1.0")
                            if str(target_w.cget("state")) != "disabled":
                                target_w.focus_set()
                    except Exception:
                        pass
        return " (Meta)" if new_target < 0 else f" (Box #{new_target + 1})"
    return ""


def on_undo(self) -> None:
    """Undo the most recent operation, restoring atomicity on partial batch failure."""
    if vars(self).get("_raw_edit_mode"):
        with self.undo_journal._lock:
            stack = self.undo_journal._get_state(self.current_file_path).undo_stack
            if stack and any(getattr(d, "is_native_adv", False) for d in stack[-1].deltas):
                self.lbl_status.config(text="Finish Raw editing before replaying a native command.")
                return
    if vars(self).get("subtitle_session"):
        if not self._flush_active_widget():
            return
    else:
        self._flush_quick_edit_session()
        self._commit_widget_edit()
    cur_fp = str(self.current_file_path) if self.current_file_path else None
    prev_target = -1 if getattr(self, "is_box0_active", False) else int(getattr(self, "current_box_idx", 0))

    with self.undo_journal._lock:
        state = self.undo_journal._get_state(cur_fp)
        next_op = state.undo_stack[-1] if state.undo_stack else None

    if next_op and not self._confirm_closed_files_for_op(next_op, is_undo=True):
        self.lbl_status.config(text="Undo cancelled.")
        return

    op = self.undo_journal.pop_undo(cur_fp)
    if not op:
        self.lbl_status.config(text="Nothing to undo.")
        return

    applied_deltas: List[Any] = []
    failure_reason: Optional[str] = None
    failure_exc: Optional[Exception] = None
    for delta in reversed(op.deltas):
        try:
            if self._apply_delta(delta, reverse=True, refresh_ui=False) is False:
                failure_reason = "a delta could not be applied"
                break
        except Exception as exc:
            failure_reason = "a delta raised an exception"
            failure_exc = exc
            break
        applied_deltas.append(delta)

    if failure_reason is not None:
        rollback_ok = True
        rollback_error: Optional[Exception] = None
        if not applied_deltas:
            self._restore_failed_undo_op(cur_fp, op, was_undo=True)
        else:
            for applied_delta in reversed(applied_deltas):
                try:
                    if self._apply_delta(applied_delta, reverse=False, refresh_ui=False) is False:
                        rollback_ok = False
                        break
                except Exception as exc:
                    rollback_ok = False
                    rollback_error = exc
                    break
            if rollback_ok:
                self._restore_failed_undo_op(cur_fp, op, was_undo=True)

        self._update_views()
        if self._should_sync_clean_view_after_history():
            self._sync_clean_view_to_current_box()
        elif (
            getattr(self, "current_doc", None)
            and getattr(self.current_doc, "boxes", None)
            and not getattr(self, "is_box0_active", False)
            and not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
            and callable(getattr(self, "_widget_owner_matches", None))
            and not self._widget_owner_matches("dialogue")
        ):
            self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
        self._dirty_state_changed()
        self._sync_edit_menu_states()
        if rollback_ok:
            detail = f"Undo aborted; the batch was rolled back and restored: {failure_reason}."
            if failure_exc is not None:
                detail += f" {failure_exc}"
        else:
            detail = "Undo aborted; rollback failed. The operation was not restored to the Undo stack; reload or verify the document before retrying history operations."
            if rollback_error is not None:
                detail += f" {rollback_error}"
        msg = f"{detail} ({op.label})"
        if hasattr(self, "set_status"):
            self.set_status(msg, is_error=True)
        elif getattr(self, "lbl_status", None) is not None:
            self.lbl_status.config(text=msg)
        if getattr(self, "logger", None):
            self.logger.warning("Edit", msg)
        return

    if len(op.deltas) == 1 and getattr(op.deltas[0], "is_native_adv", False):
        if op.deltas[0].native_adv_override is None:
            self._evaluate_checkpoints_for_op(op)
        self._refresh_native_adv()
        dest_suffix = ""
    else:
        self._update_views()
        if self._should_sync_clean_view_after_history():
            self._sync_clean_view_to_current_box()
        dest_suffix = self._after_undo_redo_jump(prev_target)
        self._evaluate_checkpoints_for_op(op)
        self._dirty_state_changed()
        if vars(self).get("adv_inspector"):
            self.adv_inspector.cancel_edit()
            self._update_char_overflow_indicator()
    self._sync_edit_menu_states()
    self.lbl_status.config(text=f"Undid: {op.label}{dest_suffix}")
    self.logger.info("Edit", f"Undid operation: {op.label}{dest_suffix}")


def on_redo(self) -> None:
    """Redo the most recent operation, restoring atomicity on partial batch failure."""
    if vars(self).get("_raw_edit_mode"):
        with self.undo_journal._lock:
            stack = self.undo_journal._get_state(self.current_file_path).redo_stack
            if stack and any(getattr(d, "is_native_adv", False) for d in stack[-1].deltas):
                self.lbl_status.config(text="Finish Raw editing before replaying a native command.")
                return
    if vars(self).get("subtitle_session"):
        if not self._flush_active_widget():
            return
    else:
        self._flush_quick_edit_session()
        self._commit_widget_edit()
    cur_fp = str(self.current_file_path) if self.current_file_path else None
    prev_target = -1 if getattr(self, "is_box0_active", False) else int(getattr(self, "current_box_idx", 0))

    with self.undo_journal._lock:
        state = self.undo_journal._get_state(cur_fp)
        next_op = state.redo_stack[-1] if state.redo_stack else None

    if next_op and not self._confirm_closed_files_for_op(next_op, is_undo=False):
        self.lbl_status.config(text="Redo cancelled.")
        return

    op = self.undo_journal.pop_redo(cur_fp)
    if not op:
        self.lbl_status.config(text="Nothing to redo.")
        return

    applied_deltas: List[Any] = []
    failure_reason: Optional[str] = None
    failure_exc: Optional[Exception] = None
    for delta in op.deltas:
        try:
            if self._apply_delta(delta, reverse=False, refresh_ui=False) is False:
                failure_reason = "a delta could not be applied"
                break
        except Exception as exc:
            failure_reason = "a delta raised an exception"
            failure_exc = exc
            break
        applied_deltas.append(delta)

    if failure_reason is not None:
        rollback_ok = True
        rollback_error: Optional[Exception] = None
        if not applied_deltas:
            self._restore_failed_undo_op(cur_fp, op, was_undo=False)
        else:
            for applied_delta in reversed(applied_deltas):
                try:
                    if self._apply_delta(applied_delta, reverse=True, refresh_ui=False) is False:
                        rollback_ok = False
                        break
                except Exception as exc:
                    rollback_ok = False
                    rollback_error = exc
                    break
            if rollback_ok:
                self._restore_failed_undo_op(cur_fp, op, was_undo=False)

        self._update_views()
        if self._should_sync_clean_view_after_history():
            self._sync_clean_view_to_current_box()
        elif (
            getattr(self, "current_doc", None)
            and getattr(self.current_doc, "boxes", None)
            and not getattr(self, "is_box0_active", False)
            and not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
            and callable(getattr(self, "_widget_owner_matches", None))
            and not self._widget_owner_matches("dialogue")
        ):
            self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
        self._dirty_state_changed()
        self._sync_edit_menu_states()
        if rollback_ok:
            detail = f"Redo aborted; the batch was rolled back and restored: {failure_reason}."
            if failure_exc is not None:
                detail += f" {failure_exc}"
        else:
            detail = "Redo aborted; rollback failed. The operation was not restored to the Redo stack; reload or verify the document before retrying history operations."
            if rollback_error is not None:
                detail += f" {rollback_error}"
        msg = f"{detail} ({op.label})"
        if hasattr(self, "set_status"):
            self.set_status(msg, is_error=True)
        elif getattr(self, "lbl_status", None) is not None:
            self.lbl_status.config(text=msg)
        if getattr(self, "logger", None):
            self.logger.warning("Edit", msg)
        return

    if len(op.deltas) == 1 and getattr(op.deltas[0], "is_native_adv", False):
        if op.deltas[0].native_adv_override is None:
            self._evaluate_checkpoints_for_op(op)
        self._refresh_native_adv()
        dest_suffix = ""
    else:
        self._update_views()
        if self._should_sync_clean_view_after_history():
            self._sync_clean_view_to_current_box()
        dest_suffix = self._after_undo_redo_jump(prev_target)
        self._evaluate_checkpoints_for_op(op)
        self._dirty_state_changed()
        if vars(self).get("adv_inspector"):
            self.adv_inspector.cancel_edit()
            self._update_char_overflow_indicator()
    self._sync_edit_menu_states()
    self.lbl_status.config(text=f"Redid: {op.label}{dest_suffix}")
    self.logger.info("Edit", f"Redid operation: {op.label}{dest_suffix}")


def _ensure_delta_target_active(self, target_file: Optional[host.Path]) -> bool:
    """Ensure target_file is canonically active before applying a delta (MAP-014/032)."""
    if not target_file:
        return True
    target_norm = self._norm_meta_path_key(target_file)
    cur_path = getattr(self, "current_file_path", None)
    cur_norm = self._norm_meta_path_key(cur_path) if cur_path else ""
    if target_norm == cur_norm:
        return True
    opened = self.open_file(target_file)
    new_cur = getattr(self, "current_file_path", None)
    new_norm = self._norm_meta_path_key(new_cur) if new_cur else ""
    if opened is False or new_norm != target_norm:
        msg = f"Undo/Redo aborted: could not activate '{target_file.name}'"
        if getattr(self, "logger", None):
            self.logger.warning("Undo", f"{msg} (opened={opened!r}, active={new_cur!r})")
        if hasattr(self, "set_status"):
            self.set_status(msg, is_error=True)
        return False
    return True


def _apply_delta(self, delta: Any, reverse: bool = False, refresh_ui: bool = True) -> bool:
    """Apply a recorded delta forwards or backwards, preserving cursor position."""
    if isinstance(delta, host.DocumentRecordsDelta) and delta.is_native_adv:
        return _apply_native_adv_delta(self, delta, reverse, refresh_ui)
    if isinstance(delta, (host.SubtitleEditDelta, host.SubtitleRowsDelta)):
        return _apply_subtitle_delta(self, delta, reverse, refresh_ui)
    prev_caret = None
    try:
        target_w = self._get_active_text_widget()
        if target_w and target_w.winfo_exists():
            prev_caret = target_w.index(host.tk.INSERT)
    except Exception:
        pass

    if isinstance(delta, host.BoxEditDelta):
        if not _apply_box_edit_delta(self, delta, reverse, refresh_ui):
            return False
    elif isinstance(delta, host.MetadataDelta):
        if not _apply_metadata_delta(self, delta, reverse, refresh_ui):
            return False
    elif isinstance(delta, host.DocumentRecordsDelta):
        if not _apply_document_records_delta(self, delta, reverse, refresh_ui):
            return False
    elif isinstance(delta, host.BoxSnapshotReplaceDelta):
        if not _apply_box_snapshot_replace_delta(self, delta, reverse, refresh_ui):
            return False
    elif isinstance(delta, host.BoxStructuralDelta):
        if not _apply_box_structural_delta(self, delta, reverse, refresh_ui):
            return False
    elif isinstance(delta, host.PlainTextDelta):
        if not _apply_plain_text_delta(self, delta, reverse, refresh_ui):
            return False
    elif isinstance(delta, host.BulkFileDelta):
        if not _apply_bulk_file_delta(self, delta, reverse, refresh_ui):
            return False

    if prev_caret:
        try:
            target_w = self._get_active_text_widget()
            if target_w and target_w.winfo_exists():
                target_w.mark_set(host.tk.INSERT, prev_caret)
        except Exception:
            pass
    return True


def _apply_native_adv_delta(self, delta, reverse, refresh_ui) -> bool:
    if (not self.current_file_path or host.Path(self.current_file_path).resolve() != host.Path(delta.file_path).resolve()
            or self.undo_journal._batch_depth or not host.adv_edits.valid_native_payload(delta)):
        return False
    doc = self.current_doc
    if delta.native_adv_override is not None:
        path = host.Path(delta.file_path).resolve()
        entry = self.open_documents.get(path)
        if (not entry or entry.get("doc") is not doc or entry.get("stale_disk_diverged")
                or vars(self).get("_raw_edit_mode") or getattr(doc, "_adv_raw_replaced", False)
                or self.undo_journal._get_key(path) != self.undo_journal._active_file
                or not host.adv_edits.replay_local_override_matches(doc, delta, reverse)):
            return False
        host._commit_adv_change(self, delta, reverse=reverse)
        if refresh_ui:
            self._refresh_native_adv()
        return True
    lifetime, target, argument = delta.native_adv
    if (getattr(doc, "_adv_lifetime", None) is not lifetime
            or getattr(self, "_raw_edit_mode", False)):
        return False
    if not host.adv_edits.replay_matches(doc, delta, reverse):
        return False
    found = [r for r in doc.records if r.uid == target.source_uid]
    expected, replacement = (argument, target.args[0]) if reverse else (target.args[0], argument)
    if (len(found) != 1 or target.source_uid in doc.removed_records
            or found[0].cmd_id != target.command or found[0].args != [expected]
            or found[0].cmd_name != delta.old_records[target.row].cmd_name):
        return False
    entry = self.open_documents.get(host.Path(delta.file_path).resolve())
    if not entry or entry.get("doc") is not doc:
        return False
    old_dirty = self.is_dirty, entry.get("dirty", False)
    try:
        found[0].args[0] = replacement
        self._mark_document_dirty(delta.file_path)
    except Exception:
        found[0].args[0] = expected
        self.is_dirty, entry["dirty"] = old_dirty
        raise
    doc._adv_outstanding = True
    self._adv_projection = None
    if refresh_ui:
        self._refresh_native_adv()
    return True


def _apply_subtitle_delta(self, delta, reverse, refresh_ui) -> bool:
    if not self._ensure_delta_target_active(host.Path(delta.file_path)):
        return False
    if not vars(self).get("subtitle_session") or not self.subtitle_session.replay(delta, reverse):
        return False
    self._mark_document_dirty(self.current_file_path)
    if refresh_ui:
        self._update_views()
    return True


def _apply_box_edit_delta(self, delta, reverse, refresh_ui) -> bool:
    target_sp = delta.old_speaker if reverse else delta.new_speaker
    target_tx = delta.old_text if reverse else delta.new_text
    target_segs = delta.old_seg_texts if reverse else delta.new_seg_texts
    target_file = host.Path(delta.file_path) if delta.file_path else None
    if not self._ensure_delta_target_active(target_file):
        return False
    if not self.current_doc:
        return False
    target_idx = delta.box_index
    if delta.box_uid is not None:
        found_idx = next(
            (i for i, b in enumerate(self.current_doc.boxes) if b.segs and b.segs[0].record.uid == delta.box_uid),
            None
        )
        if found_idx is not None:
            target_idx = found_idx
    if not (0 <= target_idx < len(self.current_doc.boxes)):
        if getattr(self, "logger", None):
            self.logger.warning("Undo", f"Undo/Redo skipped: box index {target_idx} out of range")
        return False
    target_box = self.current_doc.boxes[target_idx]
    modified_uid = delta.box_uid if delta.box_uid is not None else host._get_box_uid(target_box)
    if target_segs is not None and len(target_segs) != len(target_box.segs):
        msg = (
            f"Undo/Redo skipped for box #{target_idx + 1}: segment count mismatch "
            f"(delta={len(target_segs)}, box={len(target_box.segs)})"
        )
        if getattr(self, "logger", None):
            self.logger.warning("Undo", msg)
        if hasattr(self, "set_status"):
            self.set_status(msg, is_error=True)
        return False
    injected = False
    try:
        with host._document_edit_checkpoint(self):
            self.current_doc.inject_box(target_idx, target_sp, target_tx, seg_texts=target_segs)
            injected = True
            self.is_box0_active = False
            self.current_box_idx = target_idx
            self._modified_boxes.add(target_idx)
            self._track_modified_box_uid(target_idx)
            if modified_uid is not None:
                self._modified_box_uids.add(modified_uid)
            self._mark_document_dirty(target_file or self.current_file_path)
            if refresh_ui:
                self._update_views()
    except ValueError as exc:
        if injected:
            raise
        msg = f"Undo/Redo aborted for box #{target_idx + 1}: {exc}"
        if getattr(self, "logger", None):
            self.logger.warning("Undo", msg)
        if hasattr(self, "set_status"):
            self.set_status(msg, is_error=True)
        return False
    return True


def _apply_metadata_delta(self, delta, reverse, refresh_ui) -> bool:
    target_title = delta.old_title if reverse else delta.new_title
    target_sub = delta.old_subtitle if reverse else delta.new_subtitle
    target_summary = delta.old_summary if reverse else delta.new_summary
    target_file = host.Path(delta.file_path) if delta.file_path else None
    if not self._ensure_delta_target_active(target_file):
        return False
    if not self.current_doc:
        return False
    with host._document_edit_checkpoint(self):
        self.current_doc.set_metadata(title=target_title, subtitle=target_sub, summary=target_summary)
        self.is_box0_active = True
        self.current_box_idx = 0
        self._mark_document_dirty(target_file or self.current_file_path)
        if refresh_ui:
            self._update_views()
    return True


def _apply_document_records_delta(self, delta, reverse, refresh_ui) -> bool:
    target_file = host.Path(delta.file_path) if delta.file_path else None
    if not self._ensure_delta_target_active(target_file):
        return False
    self._exit_raw_edit_mode(refresh=False)
    if not self.current_doc:
        return False
    prev_owners = dict(getattr(self, "_widget_owners", {}) or {})
    self._clear_widget_owners()
    prev_box_uids = {host._get_box_uid(b) for b in (self.current_doc.boxes or ()) if host._get_box_uid(b) is not None}
    prev_jp_uids = set(getattr(self, "_original_jp_by_uid", {}) or ())
    prev_sel = set(getattr(self, "_selected_boxes", set()) or ())
    prev_box0_sel = (-1 in prev_sel)
    prev_sel_uids = {
        host._get_box_uid(self.current_doc.boxes[i])
        for i in prev_sel
        if isinstance(i, int) and 0 <= i < len(self.current_doc.boxes) and host._get_box_uid(self.current_doc.boxes[i]) is not None
    }
    target_recs = delta.old_records if reverse else delta.new_records
    target_removed = delta.old_removed_records if reverse else delta.new_removed_records
    prev_records = self.current_doc.records
    prev_removed = self.current_doc.removed_records
    try:
        self.current_doc.records = host.copy.deepcopy(target_recs)
        self.current_doc.removed_records = set(target_removed)
        self.current_doc._rebuild_boxes()
    except Exception:
        self.current_doc.records = prev_records
        self.current_doc.removed_records = prev_removed
        try:
            self.current_doc._rebuild_boxes()
        except Exception:
            pass
        self._widget_owners = dict(prev_owners)
        raise

    self._locked_box_uids = set(delta.old_locked_uids if reverse else delta.new_locked_uids)
    self._original_jp_by_uid = dict(delta.old_jp_by_uid if reverse else delta.new_jp_by_uid)
    target_mod_uids = (
        getattr(delta, "old_modified_uids", None)
        if reverse
        else getattr(delta, "new_modified_uids", None)
    )
    if target_mod_uids is not None:
        self._modified_box_uids = set(target_mod_uids)
    remapped_sel = {
        i for i, b in enumerate(self.current_doc.boxes or ())
        if host._get_box_uid(b) in prev_sel_uids
    }
    if prev_box0_sel and self.current_doc.has_metadata():
        remapped_sel.add(-1)
    self._selected_boxes = remapped_sel
    self._reset_as_selection_anchor()
    new_box_uids = {host._get_box_uid(b) for b in (self.current_doc.boxes or ()) if host._get_box_uid(b) is not None}
    outgoing_uids = (prev_box_uids | prev_jp_uids) - (new_box_uids | set(self._original_jp_by_uid.keys()))
    if hasattr(self, "sync_manager") and self.sync_manager is not None:
        if outgoing_uids and hasattr(self.sync_manager, "unregister_jp_keys"):
            self.sync_manager.unregister_jp_keys(outgoing_uids)
        for b_uid, jp_txt in self._original_jp_by_uid.items():
            if jp_txt:
                self.sync_manager.register_jp_key(b_uid, jp_txt)
    target_p = target_file or self.current_file_path
    if target_p and hasattr(self, "open_documents"):
        open_k = self._find_open_doc_key(target_p) if hasattr(self, "_find_open_doc_key") else host.Path(target_p).resolve()
        if open_k and open_k in self.open_documents:
            self.open_documents[open_k]["locked_box_uids"] = set(self._locked_box_uids)
            self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
            self.open_documents[open_k]["selected_boxes"] = set(self._selected_boxes)
            if target_mod_uids is not None:
                self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
    self._resync_box_indices_from_uids()

    target_box_idx = delta.old_box_idx if reverse else delta.new_box_idx
    if self.current_doc.boxes:
        self.current_box_idx = max(0, min(target_box_idx, len(self.current_doc.boxes) - 1))
    else:
        self.current_box_idx = 0
    target_is_box0 = delta.old_is_box0 if reverse else delta.new_is_box0
    self.is_box0_active = bool(target_is_box0 and self.current_doc.has_metadata())
    self._mark_document_dirty(target_p)
    if refresh_ui:
        self._update_views()
    return True


def _apply_box_snapshot_replace_delta(self, delta, reverse, refresh_ui) -> bool:
    target_snap = delta.old_snapshot if reverse else delta.new_snapshot
    target_file = host.Path(delta.file_path) if delta.file_path else None
    if not self._ensure_delta_target_active(target_file):
        return False
    if not self.current_doc or not (0 <= delta.box_index < len(self.current_doc.boxes)):
        return False
    old_uid = self.current_doc.boxes[delta.box_index].uid
    if delta.source == "tier2_restore":
        from core.tier2_backup import apply_snapshot
        before = delta.new_snapshot if reverse else delta.old_snapshot
        if not apply_snapshot(self.current_doc, delta.box_index, delta.box_uid, before, target_snap):
            return False
    else:
        self.current_doc.replace_box(delta.box_index, target_snap)
    new_uid = self.current_doc.boxes[delta.box_index].uid
    target_p = target_file or self.current_file_path
    open_k = None
    if target_p and hasattr(self, "open_documents"):
        open_k = self._find_open_doc_key(target_p) if hasattr(self, "_find_open_doc_key") else host.Path(target_p).resolve()
    if hasattr(self, "_original_jp_by_uid") and old_uid in self._original_jp_by_uid:
        jp_val = self._original_jp_by_uid.pop(old_uid)
        self._original_jp_by_uid[new_uid] = jp_val
        if hasattr(self, "sync_manager") and self.sync_manager is not None:
            if hasattr(self.sync_manager, "unregister_jp_keys"):
                self.sync_manager.unregister_jp_keys([old_uid])
            self.sync_manager.register_jp_key(new_uid, jp_val)
        if open_k and open_k in self.open_documents:
            self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
    if hasattr(self, "_locked_box_uids") and old_uid in self._locked_box_uids:
        self._locked_box_uids.discard(old_uid)
        self._locked_box_uids.add(new_uid)
        if open_k and open_k in self.open_documents:
            self.open_documents[open_k]["locked_box_uids"] = set(self._locked_box_uids)
    if hasattr(self, "_modified_box_uids"):
        self._modified_box_uids.discard(old_uid)
        self._modified_box_uids.add(new_uid)
        if open_k and open_k in self.open_documents:
            self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
    self.is_box0_active = False
    self.current_box_idx = delta.box_index
    self._resync_box_indices_from_uids()
    self._mark_document_dirty(target_p)
    if refresh_ui:
        self._update_views()
    return True


def _apply_box_structural_delta(self, delta, reverse, refresh_ui) -> bool:
    target_file = host.Path(delta.file_path) if delta.file_path else None
    if not self._ensure_delta_target_active(target_file):
        return False
    if not self.current_doc:
        return False
    is_insert = (delta.op_type == "insert") if not reverse else (delta.op_type != "insert")
    indices = getattr(delta, "indices", None)
    delta_jp_keys = getattr(delta, "jp_keys", None)
    if not hasattr(self, "_original_jp_by_uid") or self._original_jp_by_uid is None:
        self._original_jp_by_uid = {}
    if not hasattr(self, "_modified_box_uids"):
        self._modified_box_uids = set()
    prev_records = host.copy.deepcopy(self.current_doc.records)
    prev_removed = set(self.current_doc.removed_records)
    prev_box_idx = getattr(self, "current_box_idx", 0)
    prev_is_box0 = getattr(self, "is_box0_active", False)
    prev_orig_jp = dict(self._original_jp_by_uid)
    prev_mod_uids = set(self._modified_box_uids)
    prev_locked_uids = (
        set(self._locked_box_uids)
        if hasattr(self, "_locked_box_uids") and self._locked_box_uids is not None
        else None
    )
    has_selected_boxes = hasattr(self, "_selected_boxes") and isinstance(self._selected_boxes, set)
    prev_selected_boxes = set(self._selected_boxes) if has_selected_boxes else None
    prev_anchor = getattr(self, "_as_selection_anchor", None)
    raw_prev_range = getattr(self, "_as_shift_range", None)
    prev_shift_range = set(raw_prev_range) if isinstance(raw_prev_range, set) else raw_prev_range
    prev_shift_cursor = getattr(self, "_as_shift_cursor", None)
    if has_selected_boxes and hasattr(self, "_snapshot_selected_box_uids"):
        sel_uids, box0_sel = self._snapshot_selected_box_uids()
    else:
        sel_uids, box0_sel = set(), False
    pending_jp_register: List[Tuple[int, str]] = []
    pending_jp_unregister: List[int] = []
    try:
        if is_insert:
            if indices is not None and len(indices) == len(delta.snapshots):
                iter_pairs = list(zip(indices, delta.snapshots))
                self.current_box_idx = indices[0] if indices else delta.box_index
            else:
                iter_pairs = [(delta.box_index + offset, snap) for offset, snap in enumerate(delta.snapshots)]
                self.current_box_idx = delta.box_index
            for offset, (idx, snap) in enumerate(iter_pairs):
                inserted_box = self.current_doc.insert_box(idx, snap)
                new_uid = host._get_box_uid(inserted_box)
                jp_val = (
                    delta_jp_keys[offset]
                    if isinstance(delta_jp_keys, list) and offset < len(delta_jp_keys)
                    else None
                )
                if new_uid is not None:
                    self._modified_box_uids.add(new_uid)
                    if jp_val:
                        self._original_jp_by_uid[new_uid] = jp_val
                        pending_jp_register.append((new_uid, jp_val))
        else:
            if indices is not None:
                delete_indices = list(indices)
            else:
                delete_indices = list(range(delta.box_index, delta.box_index + len(delta.snapshots)))
            deleted_uids = [
                host._get_box_uid(self.current_doc.boxes[i])
                for i in delete_indices
                if 0 <= i < len(self.current_doc.boxes)
            ]
            self.current_doc.delete_boxes(delete_indices)
            for duid in deleted_uids:
                if duid is not None:
                    self._original_jp_by_uid.pop(duid, None)
                    self._modified_box_uids.discard(duid)
                    if hasattr(self, "_locked_box_uids"):
                        self._locked_box_uids.discard(duid)
                    pending_jp_unregister.append(duid)
            target_box = indices[0] if indices else delta.box_index
            self.current_box_idx = max(0, min(target_box, len(self.current_doc.boxes) - 1)) if self.current_doc.boxes else 0
    except Exception:
        self.current_doc.records = prev_records
        self.current_doc.removed_records = prev_removed
        try:
            self.current_doc._rebuild_boxes()
        except Exception:
            pass
        self.current_box_idx = prev_box_idx
        self.is_box0_active = prev_is_box0
        self._original_jp_by_uid = prev_orig_jp
        self._modified_box_uids = prev_mod_uids
        if prev_locked_uids is not None:
            self._locked_box_uids = prev_locked_uids
        if prev_selected_boxes is not None:
            self._selected_boxes = prev_selected_boxes
        if hasattr(self, "_as_selection_anchor"):
            self._as_selection_anchor = prev_anchor
        if hasattr(self, "_as_shift_range"):
            self._as_shift_range = prev_shift_range
        if hasattr(self, "_as_shift_cursor"):
            self._as_shift_cursor = prev_shift_cursor
        if hasattr(self, "_resync_box_indices_from_uids"):
            self._resync_box_indices_from_uids()
        raise
    if hasattr(self, "sync_manager") and self.sync_manager is not None:
        for new_uid, jp_val in pending_jp_register:
            self.sync_manager.register_jp_key(new_uid, jp_val)
        if pending_jp_unregister and hasattr(self.sync_manager, "unregister_jp_keys"):
            self.sync_manager.unregister_jp_keys(pending_jp_unregister)
    self.is_box0_active = bool((not self.current_doc.boxes) and self.current_doc.has_metadata())
    if has_selected_boxes and hasattr(self, "_restore_selected_box_uids"):
        self._restore_selected_box_uids(sel_uids, box0_sel)
    elif hasattr(self, "_reset_as_selection_anchor"):
        self._reset_as_selection_anchor()
    target_p = target_file or self.current_file_path
    if target_p and hasattr(self, "open_documents"):
        open_k = self._find_open_doc_key(target_p) if hasattr(self, "_find_open_doc_key") else host.Path(target_p).resolve()
        if open_k and open_k in self.open_documents:
            self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
            self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
            if hasattr(self, "_locked_box_uids"):
                self.open_documents[open_k]["locked_box_uids"] = set(self._locked_box_uids)
    self._resync_box_indices_from_uids()
    self._mark_document_dirty(target_file or self.current_file_path)
    if refresh_ui:
        self._update_views()
        if self._should_sync_clean_view_after_history():
            self._sync_clean_view_to_current_box()
        elif (
            getattr(self, "current_doc", None)
            and getattr(self.current_doc, "boxes", None)
            and not getattr(self, "is_box0_active", False)
            and not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
            and callable(getattr(self, "_widget_owner_matches", None))
            and not self._widget_owner_matches("dialogue")
        ):
            self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
        self._dirty_state_changed()
    return True


def _apply_plain_text_delta(self, delta, reverse, refresh_ui) -> bool:
    target_tx = delta.old_content if reverse else delta.new_content
    target_file = host.Path(delta.file_path) if delta.file_path else None
    if not self._ensure_delta_target_active(target_file):
        return False
    self._plain_text_content = target_tx
    target_p = target_file or self.current_file_path
    if target_p and hasattr(self, "open_documents"):
        open_k = self._find_open_doc_key(target_p) if hasattr(self, "_find_open_doc_key") else host.Path(target_p).resolve()
        if open_k and open_k in self.open_documents:
            self.open_documents[open_k]["plain_text"] = target_tx
    self._mark_document_dirty(target_p)
    if refresh_ui:
        self._update_views()
    return True


def _apply_bulk_file_delta(self, delta, reverse, refresh_ui) -> bool:
    applied_files: List[Tuple[host.Path, bool, Any, Optional[str], bool, Optional[str]]] = []
    active_k = self._find_open_doc_key(self.current_file_path) if self.current_file_path else None
    active_updated = False
    try:
        # Check all outgoing snapshots before the first write. Never obstruct rollback.
        if self._is_glossary_armed():
            for item in delta.per_file:
                target = host.Path(item[0])
                outgoing = item[1] if reverse else item[2]
                if len(item) >= 4 and item[3]:
                    snapshot, env, _, _, _ = self._load_supported_bundle(host.Path(outgoing))
                    try:
                        if not self._guard_save_story_xu003(snapshot, target):
                            return False
                    finally:
                        host.dispose_unity_env(env)
                elif not self._guard_save_plain_text_xu003(outgoing, target):
                    return False
        for item in delta.per_file:
            is_bundle = len(item) >= 4 and bool(item[3])
            fpath_str = item[0]
            fp = host.Path(fpath_str).resolve()
            if is_bundle:
                orig_bak_str = item[1]
                mod_bak_str = item[2]
                src_bak = orig_bak_str if reverse else mod_bak_str
                prev_bak = mod_bak_str if reverse else orig_bak_str
                self._restore_bundle_atomic(src_bak, fp)
                _engine = getattr(self, "search_engine", None)
                if callable(getattr(_engine, "invalidate_path", None)):
                    try:
                        _engine.invalidate_path(fp)
                    except Exception:
                        pass
                applied_files.append((fp, True, prev_bak, None, False, None))

                open_k = self._find_open_doc_key(fp)
                if open_k and open_k in self.open_documents:
                    _ok, was_active = self._sync_open_bundle_after_disk_restore(open_k, fp, active_k)
                    if was_active:
                        active_updated = True
            else:
                old_tx = item[1]
                new_tx = item[2]
                text_to_set = old_tx if reverse else new_tx
                prev_text = new_tx if reverse else old_tx
                open_k = self._find_open_doc_key(fp)
                doc_entry = self.open_documents.get(open_k, {}) if open_k else {}
                enc = doc_entry.get("encoding")
                has_bom = doc_entry.get("has_bom")
                nl = doc_entry.get("newline")
                if enc is None and fp.is_file():
                    try:
                        det = host.read_text_file_strictly(fp)
                        enc = det.encoding
                        has_bom = det.has_bom if has_bom is None else has_bom
                        nl = det.newline if nl is None else nl
                    except Exception:
                        enc = "utf-8"
                enc = enc or "utf-8"
                has_bom = bool(has_bom) if has_bom is not None else False
                if has_bom or (nl and nl != "\n"):
                    host.write_atomic_utf8(fp, text_to_set, encoding=enc, has_bom=has_bom, newline=nl)
                else:
                    host.write_atomic_utf8(fp, text_to_set, encoding=enc)
                _engine = getattr(self, "search_engine", None)
                if callable(getattr(_engine, "invalidate_path", None)):
                    try:
                        _engine.invalidate_path(fp)
                    except Exception:
                        pass
                applied_files.append((fp, False, prev_text, enc, has_bom, nl))

                if open_k and open_k in self.open_documents:
                    _ok, was_active = self._sync_open_text_after_disk_restore(open_k, fp, text_to_set, active_k)
                    if was_active:
                        active_updated = True
    except Exception as ex:
        self.logger.error("File I/O", f"Failed applying bulk delta: {ex}")
        rollback_disk_failures: List[Tuple[host.Path, str]] = []
        rollback_reload_failures: List[Tuple[host.Path, str]] = []
        # S5/S9b: Rollback applied files in reverse order to ensure all-or-nothing transaction safety
        for rolled_fp, is_bdl, prev_val, r_enc, r_bom, r_nl in reversed(applied_files):
            try:
                open_k = self._find_open_doc_key(rolled_fp)
                if is_bdl:
                    self._restore_bundle_atomic(prev_val, rolled_fp)
                    _engine = getattr(self, "search_engine", None)
                    if callable(getattr(_engine, "invalidate_path", None)):
                        try:
                            _engine.invalidate_path(rolled_fp)
                        except Exception:
                            pass
                    if open_k and open_k in self.open_documents:
                        rb_ok, _ = self._sync_open_bundle_after_disk_restore(open_k, rolled_fp, active_k)
                        if not rb_ok:
                            rollback_reload_failures.append((rolled_fp, "bundle cache reload failed"))
                else:
                    if r_bom or (r_nl and r_nl != "\n"):
                        host.write_atomic_utf8(rolled_fp, prev_val, encoding=r_enc, has_bom=r_bom, newline=r_nl)
                    else:
                        host.write_atomic_utf8(rolled_fp, prev_val, encoding=r_enc)
                    _engine = getattr(self, "search_engine", None)
                    if callable(getattr(_engine, "invalidate_path", None)):
                        try:
                            _engine.invalidate_path(rolled_fp)
                        except Exception:
                            pass
                    if open_k and open_k in self.open_documents:
                        rb_ok, _ = self._sync_open_text_after_disk_restore(open_k, rolled_fp, prev_val, active_k)
                        if not rb_ok:
                            rollback_reload_failures.append((rolled_fp, "v2 cache reload failed"))
            except Exception as rb_ex:
                self.logger.critical("File I/O", f"Rollback failed for '{rolled_fp}': {rb_ex}")
                rollback_disk_failures.append((rolled_fp, str(rb_ex)))
        if rollback_disk_failures or rollback_reload_failures:
            detail_parts = []
            if rollback_disk_failures:
                detail_parts.append(
                    f"Disk rollback failed for {len(rollback_disk_failures)} file(s): "
                    + ", ".join(p.name for p, _ in rollback_disk_failures)
                )
            if rollback_reload_failures:
                detail_parts.append(
                    f"Cache reload failed (stale_disk_diverged set) for {len(rollback_reload_failures)} file(s): "
                    + ", ".join(p.name for p, _ in rollback_reload_failures)
                )
            err_text = f"Failed applying bulk file changes:\n{ex}\n\n" + "\n".join(detail_parts)
            if hasattr(self, "set_status"):
                self.set_status("Undo/Redo rollback incomplete — see error details.", is_error=True)
            host.messagebox.showerror("Undo/Redo Error", err_text)
        else:
            host.messagebox.showerror(
                "Undo/Redo Error",
                f"Failed applying bulk file changes:\n{ex}\n\nOperation was safely rolled back."
            )
        raise

    if active_updated and refresh_ui:
        self._update_views()
        self._dirty_state_changed()
        if hasattr(self, "_sync_edit_menu_states"):
            self._sync_edit_menu_states()
    return True
