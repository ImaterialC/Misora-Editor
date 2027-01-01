"""Saved checkpoints, undo and redo navigation, and delta replay."""

from __future__ import annotations

import inspect
import os
from typing import Any, Dict, List, Optional, Set, Tuple, Union

from ui.kernels import adv_host_kernel
from ui.legacy_seam import legacy_host as host


class _IncompleteCompensationError(RuntimeError):
    """Raised when rollback/compensation after a failed replay could not be fully verified."""

    def __init__(self, message: str, affected_paths: Optional[List[Any]] = None) -> None:
        super().__init__(message)
        self.affected_paths: List[Any] = list(affected_paths or ())


class _BulkReplayRolledBackError(RuntimeError):
    """Raised when a BulkFileDelta failed partway but reverse compensation was fully verified."""


def _canon_path_key(path: Any) -> str:
    try:
        resolved = str(host.Path(path).resolve())
    except Exception:
        resolved = str(path)
    return os.path.normcase(os.path.normpath(resolved))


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

    try:
        adv_host_kernel.record_saved_baseline(self, key, doc)
    except Exception as exc:
        if getattr(self, "logger", None):
            self.logger.warning("ADV", f"Failed recording ADV saved baseline for '{key}': {exc}")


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
                            has_history = bool(
                                j_state.undo_stack
                                or j_state.redo_stack
                                or j_state.saved_revision != 0
                                or getattr(j_state, "quarantined_ops", None)
                            )
                            is_clean = (
                                j_state.saved_revision is not None
                                and j_state.revision == j_state.saved_revision
                            )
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


def _flush_before_history_op(self) -> bool:
    """Flush pending active edits cleanly before moving undo/redo stacks (S04-B22)."""
    flush_fn = getattr(self, "_flush_active_widget", None)
    if callable(flush_fn):
        try:
            res = flush_fn()
        except Exception as exc:
            if getattr(self, "logger", None):
                self.logger.exception("Failed flushing edits before Undo/Redo:", exc)
            if hasattr(self, "set_status"):
                self.set_status(f"Undo/Redo blocked: could not commit pending edit ({exc}).", is_error=True)
            return False
        if res is False:
            return False
        return True
    try:
        if hasattr(self, "_flush_quick_edit_session"):
            if self._flush_quick_edit_session() is False:
                return False
        if hasattr(self, "_commit_widget_edit"):
            self._commit_widget_edit()
    except Exception as exc:
        if getattr(self, "logger", None):
            self.logger.exception("Failed flushing edits before Undo/Redo:", exc)
        if hasattr(self, "set_status"):
            self.set_status(f"Undo/Redo blocked: could not commit pending edit ({exc}).", is_error=True)
        return False
    return True


def _collect_op_paths(self, op: Any, cur_fp: Optional[str]) -> List[host.Path]:
    paths: Dict[str, host.Path] = {}
    for delta in getattr(op, "deltas", ()) or ():
        fp = getattr(delta, "file_path", None)
        if fp:
            try:
                p = host.Path(fp).resolve()
                paths[_canon_path_key(p)] = p
            except Exception:
                pass
        elif hasattr(delta, "per_file"):
            for item in getattr(delta, "per_file", ()) or ():
                if item:
                    try:
                        p = host.Path(item[0]).resolve()
                        paths[_canon_path_key(p)] = p
                    except Exception:
                        pass
    if cur_fp:
        try:
            p = host.Path(cur_fp).resolve()
            paths.setdefault(_canon_path_key(p), p)
        except Exception:
            pass
    return list(paths.values())


def _quarantine_incomplete_op(
    self,
    cur_fp: Optional[str],
    op: Any,
    affected_paths: Optional[List[Any]] = None,
) -> List[str]:
    """Quarantine half-applied operation and invalidate checkpoints/saved revisions (S04-B02/B21)."""
    journal = getattr(self, "undo_journal", None)
    if journal is not None and hasattr(journal, "quarantine_op"):
        journal.quarantine_op(cur_fp, op)

    path_map: Dict[str, host.Path] = {}
    for p in _collect_op_paths(self, op, cur_fp):
        path_map[_canon_path_key(p)] = p
    for raw_p in (affected_paths or ()):
        if raw_p:
            try:
                p = host.Path(raw_p).resolve()
                path_map[_canon_path_key(p)] = p
            except Exception:
                pass

    affected_names: List[str] = []
    cur_norm = (
        self._norm_meta_path_key(self.current_file_path)
        if getattr(self, "current_file_path", None) and hasattr(self, "_norm_meta_path_key")
        else ""
    )
    for p in path_map.values():
        affected_names.append(p.name)
        key = str(p)
        if journal is not None and hasattr(journal, "invalidate_saved_revision"):
            journal.invalidate_saved_revision(p)
        if hasattr(self, "_saved_state_checkpoints") and isinstance(self._saved_state_checkpoints, dict):
            self._saved_state_checkpoints.pop(key, None)
        for attr in ("_adv_baselines", "_adv_saved_sources", "_adv_saved_effective"):
            mapping = vars(self).get(attr)
            if isinstance(mapping, dict):
                mapping.pop(key, None)
        open_docs = getattr(self, "open_documents", None)
        if isinstance(open_docs, dict):
            open_k = self._find_open_doc_key(p) if hasattr(self, "_find_open_doc_key") else (p if p in open_docs else None)
            if open_k is not None and open_k in open_docs and isinstance(open_docs[open_k], dict):
                open_docs[open_k]["dirty"] = True
                open_docs[open_k]["stale_disk_diverged"] = True
        if cur_norm and hasattr(self, "_norm_meta_path_key") and self._norm_meta_path_key(p) == cur_norm:
            self.is_dirty = True
    return affected_names


def _run_history_step(self, *, is_undo: bool) -> None:
    """Execute one Undo or Redo operation with transactional rollback and quarantine semantics."""
    action = "Undo" if is_undo else "Redo"
    past_verb = "Undid" if is_undo else "Redid"

    if vars(self).get("_raw_edit_mode"):
        with self.undo_journal._lock:
            st = self.undo_journal._get_state(self.current_file_path)
            stack = st.undo_stack if is_undo else st.redo_stack
            if stack and any(getattr(d, "is_native_adv", False) for d in stack[-1].deltas):
                self.lbl_status.config(text="Finish Raw editing before replaying a native command.")
                return

    if not _flush_before_history_op(self):
        return

    cur_fp = str(self.current_file_path) if self.current_file_path else None
    if hasattr(self.undo_journal, "has_quarantined_ops") and self.undo_journal.has_quarantined_ops(cur_fp):
        msg = (
            f"{action} blocked: a previous history operation had incomplete recovery. "
            "Reload or reconcile the document before replaying history."
        )
        if hasattr(self, "set_status"):
            self.set_status(msg, is_error=True)
        elif getattr(self, "lbl_status", None) is not None:
            self.lbl_status.config(text=msg)
        if getattr(self, "logger", None):
            self.logger.warning("Edit", msg)
        return

    prev_target = -1 if getattr(self, "is_box0_active", False) else int(getattr(self, "current_box_idx", 0))

    with self.undo_journal._lock:
        state = self.undo_journal._get_state(cur_fp)
        stack = state.undo_stack if is_undo else state.redo_stack
        next_op = stack[-1] if stack else None

    if next_op and not self._confirm_closed_files_for_op(next_op, is_undo=is_undo):
        self.lbl_status.config(text=f"{action} cancelled.")
        return

    op = self.undo_journal.pop_undo(cur_fp) if is_undo else self.undo_journal.pop_redo(cur_fp)
    if not op:
        self.lbl_status.config(text=f"Nothing to {action.lower()}.")
        return

    self._last_history_failure_reason = ""
    self._last_history_refresh_warnings = []

    applied_deltas: List[Any] = []
    failure_reason: Optional[str] = None
    failure_exc: Optional[Exception] = None
    incomplete_comp: Optional[_IncompleteCompensationError] = None
    delta_iter = reversed(op.deltas) if is_undo else iter(op.deltas)

    for delta in delta_iter:
        try:
            if self._apply_delta(delta, reverse=is_undo, refresh_ui=False) is False:
                failure_reason = self._last_history_failure_reason or "a delta could not be applied"
                break
        except _IncompleteCompensationError as exc:
            failure_reason = "incomplete compensation"
            failure_exc = exc
            incomplete_comp = exc
            break
        except Exception as exc:
            failure_reason = "a delta raised an exception"
            failure_exc = exc
            break
        applied_deltas.append(delta)

    if failure_reason is not None:
        rollback_ok = (incomplete_comp is None)
        rollback_error: Optional[Exception] = incomplete_comp
        affected_paths: List[Any] = list(incomplete_comp.affected_paths) if incomplete_comp is not None else []

        if rollback_ok and not applied_deltas:
            self._restore_failed_undo_op(cur_fp, op, was_undo=is_undo)
        elif applied_deltas:
            for applied_delta in reversed(applied_deltas):
                try:
                    if self._apply_delta(applied_delta, reverse=not is_undo, refresh_ui=False) is False:
                        rollback_ok = False
                        break
                except _IncompleteCompensationError as exc:
                    rollback_ok = False
                    rollback_error = exc
                    affected_paths.extend(exc.affected_paths)
                    break
                except Exception as exc:
                    rollback_ok = False
                    rollback_error = exc
                    break
            if rollback_ok:
                self._restore_failed_undo_op(cur_fp, op, was_undo=is_undo)

        if not rollback_ok:
            affected_names = _quarantine_incomplete_op(self, cur_fp, op, affected_paths=affected_paths)
        else:
            affected_names = []

        self._update_views()
        if self._should_sync_clean_view_after_history():
            self._sync_clean_view_to_current_box()
        self._dirty_state_changed()
        self._sync_edit_menu_states()

        if rollback_ok:
            detail = f"{action} aborted; the batch was rolled back and restored: {failure_reason}."
            if failure_exc is not None:
                detail += f" {failure_exc}"
        else:
            affected_str = f" Affected: {', '.join(affected_names)}." if affected_names else ""
            detail = (
                f"{action} aborted; rollback failed. The operation was quarantined and not restored to the "
                f"{action} stack; reload or verify the document before retrying history operations.{affected_str}"
            )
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

    refresh_warnings = list(getattr(self, "_last_history_refresh_warnings", ()) or ())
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
    if refresh_warnings:
        warn_names = ", ".join(name for name, _ in refresh_warnings)
        warn_msg = (
            f"{past_verb} disk changes ({op.label}), but cache refresh failed for: {warn_names}. "
            "Reload diverged tab(s) before saving."
        )
        if hasattr(self, "set_status"):
            self.set_status(warn_msg, is_error=True)
        elif getattr(self, "lbl_status", None) is not None:
            self.lbl_status.config(text=warn_msg)
        if getattr(self, "logger", None):
            self.logger.warning("Edit", warn_msg)
    else:
        self.lbl_status.config(text=f"{past_verb}: {op.label}{dest_suffix}")
        self.logger.info("Edit", f"{past_verb} operation: {op.label}{dest_suffix}")


def on_undo(self) -> None:
    """Undo the most recent operation, restoring atomicity on partial batch failure."""
    _run_history_step(self, is_undo=True)


def on_redo(self) -> None:
    """Redo the most recent operation, restoring atomicity on partial batch failure."""
    _run_history_step(self, is_undo=False)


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


def _capture_doc_replay_state(self, target_p: Optional[host.Path]) -> Dict[str, Any]:
    """Snapshot all document, metadata, selection, owner, and open-cache state before structural replay (S04-B02)."""
    doc = self.current_doc
    is_ls = bool(callable(getattr(self, "_is_lipsync_doc", None)) and self._is_lipsync_doc(doc))
    if is_ls:
        doc_state: Any = doc.snapshot_state()
    else:
        doc_state = (host.copy.deepcopy(doc.records), set(doc.removed_records))

    open_k = None
    entry_snap = None
    open_docs = getattr(self, "open_documents", None)
    if target_p and isinstance(open_docs, dict):
        open_k = self._find_open_doc_key(target_p) if hasattr(self, "_find_open_doc_key") else (
            host.Path(target_p).resolve() if host.Path(target_p).resolve() in open_docs else None
        )
        if open_k is not None and open_k in open_docs and isinstance(open_docs[open_k], dict):
            ent = open_docs[open_k]
            missing = object()
            entry_snap = {
                "missing": missing,
                "dirty": ent.get("dirty", missing),
                "locked_box_uids": set(ent["locked_box_uids"]) if "locked_box_uids" in ent else missing,
                "original_jp_by_uid": dict(ent["original_jp_by_uid"]) if "original_jp_by_uid" in ent else missing,
                "modified_box_uids": set(ent["modified_box_uids"]) if "modified_box_uids" in ent else missing,
                "selected_boxes": set(ent["selected_boxes"]) if "selected_boxes" in ent else missing,
                "current_box_idx": ent.get("current_box_idx", missing),
                "is_box0_active": ent.get("is_box0_active", missing),
            }

    state_dict = vars(self)
    raw_sel = state_dict.get("_selected_boxes")
    raw_shift = state_dict.get("_as_shift_range")
    return {
        "target_p": target_p,
        "doc": doc,
        "is_ls": is_ls,
        "doc_state": doc_state,
        "current_box_idx": state_dict.get("current_box_idx", 0),
        "is_box0_active": state_dict.get("is_box0_active", False),
        "is_dirty": state_dict.get("is_dirty", False),
        "has_locked": "_locked_box_uids" in state_dict and state_dict["_locked_box_uids"] is not None,
        "locked_box_uids": set(state_dict["_locked_box_uids"]) if state_dict.get("_locked_box_uids") is not None else set(),
        "original_jp_by_uid": dict(state_dict.get("_original_jp_by_uid") or {}),
        "modified_box_uids": set(state_dict.get("_modified_box_uids") or ()),
        "modified_boxes": set(state_dict.get("_modified_boxes") or ()),
        "locked_boxes": set(state_dict.get("_locked_boxes") or ()),
        "has_selected": isinstance(raw_sel, set),
        "selected_boxes": set(raw_sel) if isinstance(raw_sel, set) else raw_sel,
        "has_anchor": "_as_selection_anchor" in state_dict,
        "as_selection_anchor": state_dict.get("_as_selection_anchor"),
        "has_shift_range": "_as_shift_range" in state_dict,
        "as_shift_range": set(raw_shift) if isinstance(raw_shift, set) else raw_shift,
        "has_shift_cursor": "_as_shift_cursor" in state_dict,
        "as_shift_cursor": state_dict.get("_as_shift_cursor"),
        "has_owners": isinstance(state_dict.get("_widget_owners"), dict),
        "widget_owners": dict(state_dict["_widget_owners"]) if isinstance(state_dict.get("_widget_owners"), dict) else None,
        "has_owner_meta": isinstance(state_dict.get("_widget_owner_meta"), dict),
        "widget_owner_meta": dict(state_dict["_widget_owner_meta"]) if isinstance(state_dict.get("_widget_owner_meta"), dict) else None,
        "has_adv_proj": "_adv_projection" in state_dict,
        "adv_projection": state_dict.get("_adv_projection"),
        "has_clean_metrics": "_clean_metrics" in state_dict,
        "clean_metrics": state_dict.get("_clean_metrics"),
        "open_k": open_k,
        "entry_snap": entry_snap,
        "sync_registered_uids": [],
        "sync_unregistered_uids": [],
    }


def _restore_doc_replay_state(self, snap: Dict[str, Any], cause: Exception) -> None:
    """Restore snapshot after a failed delta mutation; raise _IncompleteCompensationError if rollback fails."""
    try:
        doc = snap["doc"]
        if snap["is_ls"]:
            doc.restore_state(snap["doc_state"])
        else:
            prev_records, prev_removed = snap["doc_state"]
            doc.records = prev_records
            doc.removed_records = prev_removed
            doc._rebuild_boxes()

        self.current_box_idx = snap["current_box_idx"]
        self.is_box0_active = snap["is_box0_active"]
        self.is_dirty = snap["is_dirty"]
        if snap["has_locked"]:
            self._locked_box_uids = set(snap["locked_box_uids"])
        self._original_jp_by_uid = dict(snap["original_jp_by_uid"])
        self._modified_box_uids = set(snap["modified_box_uids"])
        if hasattr(self, "_modified_boxes"):
            self._modified_boxes = set(snap["modified_boxes"])
        if hasattr(self, "_locked_boxes"):
            self._locked_boxes = set(snap["locked_boxes"])
        if snap["has_selected"]:
            self._selected_boxes = set(snap["selected_boxes"])
        if snap["has_anchor"]:
            self._as_selection_anchor = snap["as_selection_anchor"]
        if snap["has_shift_range"]:
            self._as_shift_range = (
                set(snap["as_shift_range"]) if isinstance(snap["as_shift_range"], set) else snap["as_shift_range"]
            )
        if snap["has_shift_cursor"]:
            self._as_shift_cursor = snap["as_shift_cursor"]
        if snap["has_owners"]:
            self._widget_owners = dict(snap["widget_owners"])
        if snap["has_owner_meta"]:
            self._widget_owner_meta = dict(snap["widget_owner_meta"])
        if snap["has_adv_proj"]:
            self._adv_projection = snap["adv_projection"]
        if snap["has_clean_metrics"]:
            self._clean_metrics = snap["clean_metrics"]

        open_k = snap["open_k"]
        entry_snap = snap["entry_snap"]
        if open_k is not None and entry_snap is not None and open_k in getattr(self, "open_documents", {}):
            ent = self.open_documents[open_k]
            missing = entry_snap["missing"]
            for field_name in (
                "dirty",
                "locked_box_uids",
                "original_jp_by_uid",
                "modified_box_uids",
                "selected_boxes",
                "current_box_idx",
                "is_box0_active",
            ):
                val = entry_snap[field_name]
                if val is missing:
                    ent.pop(field_name, None)
                else:
                    ent[field_name] = val

        sync_mgr = getattr(self, "sync_manager", None)
        if sync_mgr is not None:
            prev_jp = snap["original_jp_by_uid"]
            extra_registered = [u for u in snap["sync_registered_uids"] if u not in prev_jp]
            if extra_registered and hasattr(sync_mgr, "unregister_jp_keys"):
                sync_mgr.unregister_jp_keys(extra_registered)
            for uid in snap["sync_unregistered_uids"]:
                if uid in prev_jp and prev_jp[uid]:
                    sync_mgr.register_jp_key(uid, prev_jp[uid])
            for uid in snap["sync_registered_uids"]:
                if uid in prev_jp and prev_jp[uid]:
                    sync_mgr.register_jp_key(uid, prev_jp[uid])

        if hasattr(self, "_resync_box_indices_from_uids"):
            self._resync_box_indices_from_uids()
        if hasattr(self, "_modified_boxes"):
            self._modified_boxes = set(snap["modified_boxes"])
    except Exception as rb_exc:
        affected = [snap["target_p"]] if snap.get("target_p") else []
        raise _IncompleteCompensationError(
            f"Rollback failed after '{cause}': {rb_exc}",
            affected_paths=affected,
        ) from rb_exc


def _apply_document_records_delta(self, delta, reverse, refresh_ui) -> bool:
    target_file = host.Path(delta.file_path) if delta.file_path else None
    if not self._ensure_delta_target_active(target_file):
        return False
    self._exit_raw_edit_mode(refresh=False)
    if not self.current_doc:
        return False
    target_p = target_file or self.current_file_path
    snap = _capture_doc_replay_state(self, target_p)
    prev_box_uids = {host._get_box_uid(b) for b in (self.current_doc.boxes or ()) if host._get_box_uid(b) is not None}
    prev_jp_uids = set(snap["original_jp_by_uid"].keys())
    prev_sel = set(getattr(self, "_selected_boxes", set()) or ())
    prev_box0_sel = (-1 in prev_sel)
    prev_sel_uids = {
        host._get_box_uid(self.current_doc.boxes[i])
        for i in prev_sel
        if isinstance(i, int) and 0 <= i < len(self.current_doc.boxes) and host._get_box_uid(self.current_doc.boxes[i]) is not None
    }
    target_recs = delta.old_records if reverse else delta.new_records
    target_removed = delta.old_removed_records if reverse else delta.new_removed_records
    try:
        self._clear_widget_owners()
        self.current_doc.records = host.copy.deepcopy(target_recs)
        self.current_doc.removed_records = set(target_removed)
        self.current_doc._rebuild_boxes()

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
                snap["sync_unregistered_uids"].extend(outgoing_uids)
            for b_uid, jp_txt in self._original_jp_by_uid.items():
                if jp_txt:
                    self.sync_manager.register_jp_key(b_uid, jp_txt)
                    snap["sync_registered_uids"].append(b_uid)
        if snap["open_k"] is not None and snap["open_k"] in getattr(self, "open_documents", {}):
            ent = self.open_documents[snap["open_k"]]
            ent["locked_box_uids"] = set(self._locked_box_uids)
            ent["original_jp_by_uid"] = dict(self._original_jp_by_uid)
            ent["selected_boxes"] = set(self._selected_boxes)
            if target_mod_uids is not None:
                ent["modified_box_uids"] = set(self._modified_box_uids)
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
    except Exception as exc:
        _restore_doc_replay_state(self, snap, exc)
        raise
    return True


def _apply_box_snapshot_replace_delta(self, delta, reverse, refresh_ui) -> bool:
    target_snap = delta.old_snapshot if reverse else delta.new_snapshot
    target_file = host.Path(delta.file_path) if delta.file_path else None
    if not self._ensure_delta_target_active(target_file):
        return False
    if not self.current_doc or not (0 <= delta.box_index < len(self.current_doc.boxes)):
        return False
    target_p = target_file or self.current_file_path
    snap = _capture_doc_replay_state(self, target_p)
    old_uid = self.current_doc.boxes[delta.box_index].uid
    try:
        if delta.source == "tier2_restore":
            from core.tier2_backup import apply_snapshot
            before = delta.new_snapshot if reverse else delta.old_snapshot
            if not apply_snapshot(self.current_doc, delta.box_index, delta.box_uid, before, target_snap):
                return False
        else:
            self.current_doc.replace_box(delta.box_index, target_snap)
        new_uid = self.current_doc.boxes[delta.box_index].uid
        open_k = snap["open_k"]
        if hasattr(self, "_original_jp_by_uid") and old_uid in self._original_jp_by_uid:
            jp_val = self._original_jp_by_uid.pop(old_uid)
            self._original_jp_by_uid[new_uid] = jp_val
            if hasattr(self, "sync_manager") and self.sync_manager is not None:
                if hasattr(self.sync_manager, "unregister_jp_keys"):
                    self.sync_manager.unregister_jp_keys([old_uid])
                    snap["sync_unregistered_uids"].append(old_uid)
                self.sync_manager.register_jp_key(new_uid, jp_val)
                snap["sync_registered_uids"].append(new_uid)
            if open_k is not None and open_k in getattr(self, "open_documents", {}):
                self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
        if hasattr(self, "_locked_box_uids") and old_uid in self._locked_box_uids:
            self._locked_box_uids.discard(old_uid)
            self._locked_box_uids.add(new_uid)
            if open_k is not None and open_k in getattr(self, "open_documents", {}):
                self.open_documents[open_k]["locked_box_uids"] = set(self._locked_box_uids)
        if hasattr(self, "_modified_box_uids"):
            self._modified_box_uids.discard(old_uid)
            self._modified_box_uids.add(new_uid)
            if open_k is not None and open_k in getattr(self, "open_documents", {}):
                self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
        self.is_box0_active = False
        self.current_box_idx = delta.box_index
        self._resync_box_indices_from_uids()
        self._mark_document_dirty(target_p)
        if refresh_ui:
            self._update_views()
    except Exception as exc:
        _restore_doc_replay_state(self, snap, exc)
        raise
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
    target_p = target_file or self.current_file_path
    snap = _capture_doc_replay_state(self, target_p)
    has_selected_boxes = snap["has_selected"]
    if has_selected_boxes and hasattr(self, "_snapshot_selected_box_uids"):
        sel_uids, box0_sel = self._snapshot_selected_box_uids()
    else:
        sel_uids, box0_sel = set(), False
    pending_jp_register: List[Tuple[int, str]] = []
    pending_jp_unregister: List[int] = []
    try:
        self._clear_widget_owners()
        if is_insert:
            if indices is not None and len(indices) == len(delta.snapshots):
                iter_pairs = list(zip(indices, delta.snapshots))
                self.current_box_idx = indices[0] if indices else delta.box_index
            else:
                iter_pairs = [(delta.box_index + offset, snap_b) for offset, snap_b in enumerate(delta.snapshots)]
                self.current_box_idx = delta.box_index
            for offset, (idx, snap_b) in enumerate(iter_pairs):
                inserted_box = self.current_doc.insert_box(idx, snap_b)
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

        if hasattr(self, "sync_manager") and self.sync_manager is not None:
            for new_uid, jp_val in pending_jp_register:
                self.sync_manager.register_jp_key(new_uid, jp_val)
                snap["sync_registered_uids"].append(new_uid)
            if pending_jp_unregister and hasattr(self.sync_manager, "unregister_jp_keys"):
                self.sync_manager.unregister_jp_keys(pending_jp_unregister)
                snap["sync_unregistered_uids"].extend(pending_jp_unregister)

        self.is_box0_active = bool((not self.current_doc.boxes) and self.current_doc.has_metadata())
        if has_selected_boxes and hasattr(self, "_restore_selected_box_uids"):
            self._restore_selected_box_uids(sel_uids, box0_sel)
        elif hasattr(self, "_reset_as_selection_anchor"):
            self._reset_as_selection_anchor()

        open_k = snap["open_k"]
        if open_k is not None and open_k in getattr(self, "open_documents", {}):
            ent = self.open_documents[open_k]
            ent["original_jp_by_uid"] = dict(self._original_jp_by_uid)
            ent["modified_box_uids"] = set(self._modified_box_uids)
            if hasattr(self, "_locked_box_uids"):
                ent["locked_box_uids"] = set(self._locked_box_uids)
        self._resync_box_indices_from_uids()
        self._mark_document_dirty(target_p)
        if refresh_ui:
            self._update_views()
            if self._should_sync_clean_view_after_history():
                self._sync_clean_view_to_current_box()
            self._dirty_state_changed()
    except Exception as exc:
        _restore_doc_replay_state(self, snap, exc)
        raise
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


def _call_restore_bundle_checked(
    self,
    src_bak: Any,
    dst_path: host.Path,
    *,
    expected_source_sha256: str,
    expected_post_sha256: str,
) -> None:
    """Invoke _restore_bundle_atomic with conditional SHA checks when supported, keeping legacy 2-arg mocks intact."""
    restore_fn = self._restore_bundle_atomic
    supports_kw = False
    try:
        sig = inspect.signature(restore_fn)
        params = sig.parameters
        supports_kw = (
            "expected_source_sha256" in params
            or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        )
    except (TypeError, ValueError):
        supports_kw = False

    if supports_kw:
        restore_fn(
            src_bak,
            dst_path,
            expected_source_sha256=expected_source_sha256,
            verify_postimage_sha256=expected_post_sha256,
        )
        return

    # Legacy 2-arg callable (e.g. test monkeypatch): verify preimage before call and postimage after.
    live_sha = host.compute_file_fingerprint(dst_path).sha256
    if live_sha != expected_source_sha256.lower():
        raise host.ExternalBundleModifiedError(
            f"Target bundle '{dst_path.name}' changed externally before restore.",
            dst_path,
            expected_source_sha256,
            live_sha,
        )
    restore_fn(src_bak, dst_path)
    post_sha = host.compute_file_fingerprint(dst_path).sha256
    if post_sha != expected_post_sha256.lower():
        raise host.ExternalBundleModifiedError(
            f"Target bundle '{dst_path.name}' post-restore digest mismatch.",
            dst_path,
            expected_post_sha256,
            post_sha,
        )


def _apply_bulk_file_delta(self, delta, reverse, refresh_ui) -> bool:
    """Replay BulkFileDelta with strict preflight SHA verification and ownership-aware compensation (S04-B01)."""
    def _refuse(reason: str) -> bool:
        self._last_history_failure_reason = reason
        if getattr(self, "logger", None):
            self.logger.warning("File I/O", f"Bulk history replay refused: {reason}")
        if hasattr(self, "set_status"):
            self.set_status(f"Undo/Redo refused: {reason}", is_error=True)
        return False

    per_file = list(getattr(delta, "per_file", ()) or ())
    if not per_file:
        return True

    raw_digests = getattr(delta, "file_digests", None)
    digests_map: Dict[str, Dict[str, Any]] = {}
    if isinstance(raw_digests, dict):
        for k, v in raw_digests.items():
            if isinstance(v, dict):
                digests_map[_canon_path_key(k)] = v

    active_k = self._find_open_doc_key(self.current_file_path) if self.current_file_path else None
    seen_targets: Set[str] = set()
    staged_targets: List[Dict[str, Any]] = []

    # Step 1: Preflight ALL targets, aliases, stale flags, backups, SHAs, and XU003 before any write.
    for item in per_file:
        is_bundle = len(item) >= 4 and bool(item[3])
        fpath_str = item[0]
        try:
            fp = host.Path(fpath_str).resolve()
        except Exception as exc:
            return _refuse(f"invalid target path '{fpath_str}': {exc}")
        canon = _canon_path_key(fp)
        if canon in seen_targets:
            return _refuse(f"duplicate/aliased target path '{fp.name}' in bulk history record")
        seen_targets.add(canon)

        open_k = self._find_open_doc_key(fp) if hasattr(self, "_find_open_doc_key") else None
        open_entry = self.open_documents.get(open_k) if (open_k and open_k in getattr(self, "open_documents", {})) else None
        if isinstance(open_entry, dict) and open_entry.get("stale_disk_diverged", False):
            return _refuse(f"'{fp.name}' is marked stale/diverged; reload before replaying bulk history")

        if not fp.is_file():
            return _refuse(f"target file '{fp.name}' is missing on disk")
        try:
            live_bytes = fp.read_bytes()
        except Exception as exc:
            return _refuse(f"could not read '{fp.name}': {exc}")
        live_sha = host.hashlib.sha256(live_bytes).hexdigest()

        meta = digests_map.get(canon)

        if is_bundle:
            orig_bak_p = host.Path(item[1])
            mod_bak_p = host.Path(item[2])
            src_bak_p = orig_bak_p if reverse else mod_bak_p
            expected_bak_p = mod_bak_p if reverse else orig_bak_p
            if not src_bak_p.is_file():
                return _refuse(f"required backup snapshot '{src_bak_p.name}' is missing for '{fp.name}'")
            try:
                src_bak_sha = host.compute_file_fingerprint(src_bak_p).sha256
            except Exception as exc:
                return _refuse(f"could not read backup snapshot '{src_bak_p.name}': {exc}")

            if meta is not None:
                expected_live_sha = meta.get("after_sha256" if reverse else "before_sha256")
                expected_src_sha = meta.get("orig_backup_sha256" if reverse else "mod_backup_sha256") or meta.get(
                    "before_sha256" if reverse else "after_sha256"
                )
                if not expected_live_sha or not expected_src_sha:
                    return _refuse(f"incomplete bulk digest metadata for '{fp.name}'")
                if src_bak_sha != str(expected_src_sha).lower():
                    return _refuse(f"backup snapshot '{src_bak_p.name}' for '{fp.name}' was modified on disk")
            else:
                # Legacy/test-constructed 4-tuple without file_digests: require both backup files
                # and verify live file strictly matches the opposite snapshot.
                if not expected_bak_p.is_file():
                    return _refuse(f"missing verification backup '{expected_bak_p.name}' for legacy bulk record '{fp.name}'")
                try:
                    expected_live_sha = host.compute_file_fingerprint(expected_bak_p).sha256
                except Exception as exc:
                    return _refuse(f"could not verify legacy backup '{expected_bak_p.name}': {exc}")
                expected_src_sha = src_bak_sha

            if live_sha != str(expected_live_sha).lower():
                return _refuse(
                    f"'{fp.name}' was modified externally on disk since Replace All; refusing overwrite"
                )

            if self._is_glossary_armed():
                snapshot, env, _, _, _ = self._load_supported_bundle(src_bak_p)
                try:
                    if not self._guard_save_story_xu003(snapshot, fp):
                        return _refuse(f"XU003 glossary placeholder guard blocked '{fp.name}'")
                finally:
                    host.dispose_unity_env(env)

            staged_targets.append({
                "fp": fp,
                "is_bundle": True,
                "open_k": open_k,
                "src_bak": src_bak_p,
                "live_bytes": live_bytes,
                "live_sha": live_sha,
                "target_sha": src_bak_sha,
            })
        else:
            old_tx = item[1]
            new_tx = item[2]
            text_to_set = old_tx if reverse else new_tx
            prev_text = new_tx if reverse else old_tx
            if meta is None:
                return _refuse(
                    f"ambiguous legacy text bulk record for '{fp.name}' lacks verified before/after digests"
                )
            expected_live_sha = meta.get("after_sha256" if reverse else "before_sha256")
            expected_target_sha = meta.get("before_sha256" if reverse else "after_sha256")
            if not expected_live_sha or not expected_target_sha:
                return _refuse(f"incomplete bulk text digest metadata for '{fp.name}'")
            if live_sha != str(expected_live_sha).lower():
                return _refuse(
                    f"'{fp.name}' was modified externally on disk since Replace All; refusing overwrite"
                )

            enc = meta.get("encoding") or "utf-8"
            has_bom = bool(meta.get("has_bom", False))
            nl = meta.get("newline")
            recorded_bytes = meta.get("before_bytes" if reverse else "after_bytes")
            reencoded_bytes = host.encode_with_metadata(
                text_to_set, encoding=enc, has_bom=has_bom, newline=nl
            )
            if isinstance(recorded_bytes, (bytes, bytearray)):
                outgoing_bytes = bytes(recorded_bytes)
            else:
                outgoing_bytes = reencoded_bytes
            outgoing_sha = host.hashlib.sha256(outgoing_bytes).hexdigest()
            if outgoing_sha != str(expected_target_sha).lower():
                return _refuse(f"bulk replay payload digest mismatch for '{fp.name}'")

            if self._is_glossary_armed():
                if not self._guard_save_plain_text_xu003(text_to_set, fp):
                    return _refuse(f"XU003 glossary placeholder guard blocked '{fp.name}'")

            staged_targets.append({
                "fp": fp,
                "is_bundle": False,
                "open_k": open_k,
                "text_to_set": text_to_set,
                "prev_text": prev_text,
                "enc": enc,
                "has_bom": has_bom,
                "nl": nl,
                "live_bytes": live_bytes,
                "live_sha": live_sha,
                "outgoing_bytes": outgoing_bytes,
                "reencoded_matches": (outgoing_bytes == reencoded_bytes),
                "target_sha": outgoing_sha,
            })

    # Step 2: Execute writes with per-write identity verification, tracking owned postimages.
    applied_files: List[Dict[str, Any]] = []
    refresh_failures: List[Tuple[str, str]] = []
    active_updated = False
    try:
        for spec in staged_targets:
            fp = spec["fp"]
            open_k = spec["open_k"]
            if spec["is_bundle"]:
                _call_restore_bundle_checked(
                    self,
                    spec["src_bak"],
                    fp,
                    expected_source_sha256=spec["live_sha"],
                    expected_post_sha256=spec["target_sha"],
                )
            else:
                if spec["reencoded_matches"]:
                    host.write_atomic_utf8(
                        fp,
                        spec["text_to_set"],
                        encoding=spec["enc"],
                        has_bom=spec["has_bom"],
                        newline=spec["nl"],
                        expected_source_sha256=spec["live_sha"],
                        verify_postimage=True,
                    )
                else:
                    host.write_atomic_bytes(
                        fp,
                        spec["outgoing_bytes"],
                        expected_source_sha256=spec["live_sha"],
                        verify_postimage=True,
                    )

            _engine = getattr(self, "search_engine", None)
            if callable(getattr(_engine, "invalidate_path", None)):
                try:
                    _engine.invalidate_path(fp)
                except Exception:
                    pass
            applied_files.append(spec)

            if open_k and open_k in self.open_documents:
                if spec["is_bundle"]:
                    ok_sync, was_active = self._sync_open_bundle_after_disk_restore(open_k, fp, active_k)
                else:
                    ok_sync, was_active = self._sync_open_text_after_disk_restore(
                        open_k, fp, spec["text_to_set"], active_k
                    )
                if not ok_sync:
                    refresh_failures.append((fp.name, "cache refresh failed"))
                if was_active:
                    active_updated = True
    except Exception as ex:
        self.logger.error("File I/O", f"Failed applying bulk delta: {ex}")
        rollback_disk_failures: List[Tuple[host.Path, str]] = []
        rollback_conflicts: List[Tuple[host.Path, str]] = []
        rollback_reload_failures: List[Tuple[host.Path, str]] = []
        affected_paths: List[host.Path] = []

        # Step 3: Ownership-aware compensation in reverse order from verified live preimages.
        for spec in reversed(applied_files):
            rolled_fp: host.Path = spec["fp"]
            open_k = self._find_open_doc_key(rolled_fp) if hasattr(self, "_find_open_doc_key") else spec["open_k"]
            try:
                if not rolled_fp.is_file():
                    raise host.ExternalFileModifiedError(
                        f"'{rolled_fp.name}' disappeared before compensation.", rolled_fp, spec["target_sha"], None
                    )
                current_sha = host.compute_file_fingerprint(rolled_fp).sha256
                if current_sha != spec["target_sha"]:
                    # A newer external edit won: do NOT overwrite it.
                    rollback_conflicts.append((rolled_fp, "external edit won during compensation"))
                    affected_paths.append(rolled_fp)
                    if open_k and open_k in self.open_documents:
                        self.open_documents[open_k]["stale_disk_diverged"] = True
                        self.open_documents[open_k]["dirty"] = True
                    continue

                host.write_atomic_bytes(
                    rolled_fp,
                    spec["live_bytes"],
                    expected_source_sha256=spec["target_sha"],
                    verify_postimage=True,
                )
                post_rb_sha = host.compute_file_fingerprint(rolled_fp).sha256
                if post_rb_sha != spec["live_sha"]:
                    raise RuntimeError("Compensated postimage digest did not match pre-replay live bytes.")
                _engine = getattr(self, "search_engine", None)
                if callable(getattr(_engine, "invalidate_path", None)):
                    try:
                        _engine.invalidate_path(rolled_fp)
                    except Exception:
                        pass
                if open_k and open_k in self.open_documents:
                    if spec["is_bundle"]:
                        rb_ok, _ = self._sync_open_bundle_after_disk_restore(open_k, rolled_fp, active_k)
                    else:
                        rb_ok, _ = self._sync_open_text_after_disk_restore(
                            open_k, rolled_fp, spec["prev_text"], active_k
                        )
                    if not rb_ok:
                        rollback_reload_failures.append((rolled_fp, "cache reload failed after compensation"))
                        affected_paths.append(rolled_fp)
            except host.ExternalFileModifiedError as conf_ex:
                self.logger.warning("File I/O", f"Compensation skipped due to concurrent edit on '{rolled_fp}': {conf_ex}")
                rollback_conflicts.append((rolled_fp, str(conf_ex)))
                affected_paths.append(rolled_fp)
                if open_k and open_k in self.open_documents:
                    self.open_documents[open_k]["stale_disk_diverged"] = True
                    self.open_documents[open_k]["dirty"] = True
            except Exception as rb_ex:
                self.logger.critical("File I/O", f"Rollback failed for '{rolled_fp}': {rb_ex}")
                rollback_disk_failures.append((rolled_fp, str(rb_ex)))
                affected_paths.append(rolled_fp)
                if open_k and open_k in self.open_documents:
                    self.open_documents[open_k]["stale_disk_diverged"] = True
                    self.open_documents[open_k]["dirty"] = True

        if rollback_disk_failures or rollback_conflicts or rollback_reload_failures:
            detail_parts = []
            if rollback_conflicts:
                detail_parts.append(
                    f"Preserved newer external edit(s) on {len(rollback_conflicts)} file(s): "
                    + ", ".join(p.name for p, _ in rollback_conflicts)
                )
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
            raise _IncompleteCompensationError(err_text, affected_paths=affected_paths) from ex

        host.messagebox.showerror(
            "Undo/Redo Error",
            f"Failed applying bulk file changes:\n{ex}\n\nOperation was safely rolled back.",
        )
        raise _BulkReplayRolledBackError(str(ex)) from ex

    if refresh_failures:
        self._last_history_refresh_warnings = refresh_failures

    if active_updated and refresh_ui:
        self._update_views()
        self._dirty_state_changed()
        if hasattr(self, "_sync_edit_menu_states"):
            self._sync_edit_menu_states()
    return True
