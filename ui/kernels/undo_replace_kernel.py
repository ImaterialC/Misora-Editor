"""Undo and redo, search replacements, automatic wrapping and bulk dialogue edits."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, NamedTuple, Optional, Set, Tuple

from ui.legacy_seam import legacy_host as host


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


def _replace_box_preserving_segments(
    self,
    doc: Any,
    box_index: int,
    matcher: Callable[[str], List[Any]],
    replace_text: str,
    is_regex: bool = False,
    ignore_ws: bool = False,
    regex_pattern: Optional[host.re.Pattern] = None,
    count: int = 0,
) -> Tuple[bool, int, bool]:
    """Replace matches in a box while preserving multi-segment pause boundaries (MAP-011 / STAB-W1-02).

    When len(box.segs) > 1, applies replacement independently per segment and passes
    uniform clean/XUAT seg_texts to doc.inject_box(). If matcher hits box.clean_text
    across a segment boundary with 0 per-segment hits, skips that boundary-spanning
    match so pause boundaries are never flattened.
    Returns (modified, replacements_applied, skipped_cross_segment).
    """
    box = doc.boxes[box_index]
    flat_matches = matcher(box.clean_text)
    if not flat_matches:
        return False, 0, False

    segs = getattr(box, "segs", None) or []
    if len(segs) <= 1:
        new_tx, hits = self._apply_compiled_replacement(
            box.clean_text,
            matcher,
            replace_text,
            is_regex=is_regex,
            ignore_ws=ignore_ws,
            count=count,
            regex_pattern=regex_pattern,
        )
        if hits <= 0 or new_tx == box.clean_text:
            return False, 0, False
        doc.inject_box(box_index, None, new_tx)
        return True, hits, False

    new_seg_texts: List[str] = []
    orig_seg_cleans: List[str] = []
    total_seg_hits = 0
    for seg in segs:
        seg_clean = host.game_to_xuat(seg.text)
        orig_seg_cleans.append(seg_clean)
        remaining = max(0, count - total_seg_hits) if count > 0 else 0
        if count > 0 and remaining == 0:
            new_seg_texts.append(seg_clean)
            continue
        new_seg_tx, seg_hits = self._apply_compiled_replacement(
            seg_clean,
            matcher,
            replace_text,
            is_regex=is_regex,
            ignore_ws=ignore_ws,
            count=remaining,
            regex_pattern=regex_pattern,
        )
        if seg_hits > 0:
            new_seg_texts.append(new_seg_tx)
            total_seg_hits += seg_hits
        else:
            new_seg_texts.append(seg_clean)

    if total_seg_hits <= 0:
        return False, 0, True

    if new_seg_texts == orig_seg_cleans:
        return False, 0, False

    new_flat_text = "".join(new_seg_texts)
    doc.inject_box(box_index, None, new_flat_text, seg_texts=new_seg_texts)
    return True, total_seg_hits, False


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


def on_replace_next(self) -> None:
    """Find and replace the next occurrence in the active file."""
    find_text = self.search_var.get()
    replace_text = self.replace_var.get()
    if not find_text:
        return

    if not self.current_file_path:
        host.messagebox.showinfo("Replace", "No active file open to replace in.")
        return

    match_case = bool(getattr(self, "var_case", None) and self.var_case.get())
    use_regex = bool(getattr(self, "var_regex", None) and self.var_regex.get())
    ignore_ws = bool(getattr(self, "var_ignore_ws", None) and self.var_ignore_ws.get()) if getattr(self, "var_ignore_ws", None) is not None else False

    try:
        opts = host.SearchOptions(
            query=find_text,
            match_case=match_case,
            use_regex=use_regex,
            ignore_whitespace=ignore_ws,
        )
        search_engine = getattr(self, "search_engine", None)
        compile_fn = search_engine._compile_matcher if search_engine else host.ProjectSearchEngine._compile_matcher
        matcher = compile_fn(opts)
    except Exception as e:
        self.set_status(f"Invalid search pattern: {e}", is_error=True)
        host.messagebox.showerror("Search Error", f"Invalid search pattern:\n{e}")
        return

    if vars(self).get("subtitle_session"):
        return self._subtitle_workspace.replace(matcher, replace_text, use_regex, ignore_ws, all_rows=False)
    if self.current_doc and self.current_doc.boxes:
        if getattr(self, "is_box0_active", False):
            notice = "Replace Next is not available on Box 0 metadata."
            self.show_toast(notice)
            self.set_status(notice)
            return
        self._flush_quick_edit_session()
        if not 0 <= self.current_box_idx < len(self.current_doc.boxes):
            return
        box = self.current_doc.boxes[self.current_box_idx]
        matches = matcher(box.clean_text)
        if matches:
            if self.is_box_locked(self.current_box_idx):
                self.show_toast(f"🔒 Box {self.current_box_idx + 1} is locked against edits.")
            else:
                old_sp = box.speaker
                old_tx = box.clean_text
                box_uid = host._get_box_uid(box)
                old_seg_texts = [host.game_to_xuat(seg.text) for seg in box.segs] if len(box.segs) > 1 else None
                try:
                    box_mod, num_replaced, skipped_cross_seg = self._replace_box_preserving_segments(
                        self.current_doc,
                        self.current_box_idx,
                        matcher,
                        replace_text,
                        is_regex=use_regex,
                        ignore_ws=ignore_ws,
                        count=1,
                    )
                except Exception as e:
                    self.logger.exception(f"Failed to replace in box {self.current_box_idx}:", e)
                    self.set_status(f"Error replacing in box #{self.current_box_idx + 1}: {e}", is_error=True)
                    return

                if skipped_cross_seg and num_replaced == 0:
                    notice = "Replace Next skipped: match spans a segment boundary; pause boundaries were preserved."
                    self.show_toast(notice)
                    self.set_status(notice)
                    return
                if not box_mod or num_replaced <= 0:
                    return

                updated_idx = host._resolve_edited_box_index(self.current_doc.boxes, box_uid, self.current_box_idx)
                if updated_idx is None:
                    self.set_status("Box disappeared during replacement.", is_error=True)
                    return
                refreshed_box = self.current_doc.boxes[updated_idx]
                new_tx = refreshed_box.clean_text
                new_seg_texts = (
                    [host.game_to_xuat(seg.text) for seg in refreshed_box.segs]
                    if old_seg_texts is not None else None
                )
                self.undo_journal.record(
                    host.BoxEditDelta(
                        box_index=updated_idx,
                        old_speaker=old_sp,
                        new_speaker=old_sp,
                        old_text=old_tx,
                        new_text=new_tx,
                        file_path=str(self.current_file_path),
                        box_uid=box_uid,
                        source="replace",
                        old_seg_texts=old_seg_texts,
                        new_seg_texts=new_seg_texts,
                    ),
                    label=f"Replace in box #{updated_idx + 1}"
                )
                self.current_box_idx = updated_idx
                self._modified_boxes.add(self.current_box_idx)
                self._track_modified_box_uid(self.current_box_idx)
                self._mark_document_dirty(self.current_file_path)
                self._dirty_state_changed()
                self._update_views()
                self.lbl_status.config(text=f"Replaced 1 occurrence in Box #{self.current_box_idx + 1}")
                return

        total = len(self.current_doc.boxes)
        for i in range(1, total):
            next_idx = (self.current_box_idx + i) % total
            if self.is_box_locked(next_idx):
                continue
            if matcher(self.current_doc.boxes[next_idx].clean_text):
                self.current_box_idx = next_idx
                self._update_views()
                self.lbl_status.config(text=f"Found match in Box #{next_idx + 1}. Press Replace again to replace.")
                return
        host.messagebox.showinfo("Replace", f"No more occurrences of '{find_text}' found.")
    elif not self.current_doc and self.current_file_path:
        cur_tx = self._plain_text_content
        matches = matcher(cur_tx)
        if matches:
            new_tx, _ = self._apply_compiled_replacement(
                cur_tx, matcher, replace_text, is_regex=use_regex, ignore_ws=ignore_ws, count=1
            )
            self.undo_journal.record(
                host.PlainTextDelta(
                    file_path=str(self.current_file_path),
                    old_content=cur_tx,
                    new_content=new_tx,
                ),
                label=f"Replace in {self.current_file_path.name}"
            )
            self._plain_text_content = new_tx
            matched_k = self._find_open_doc_key(self.current_file_path)
            if matched_k and matched_k in self.open_documents:
                self.open_documents[matched_k]["plain_text"] = new_tx
            self._mark_document_dirty(self.current_file_path)
            self._dirty_state_changed()
            self._update_views()
            self.lbl_status.config(text=f"Replaced 1 occurrence in {self.current_file_path.name}")
        else:
            host.messagebox.showinfo("Replace", f"'{find_text}' not found in current file.")


def on_replace_all(self) -> None:
    """Replace all occurrences in current file or across project/folder (BUG-24)."""
    find_text = self.search_var.get()
    replace_text = self.replace_var.get()
    if not find_text:
        return

    match_case = bool(getattr(self, "var_case", None) and self.var_case.get())
    use_regex = bool(getattr(self, "var_regex", None) and self.var_regex.get())
    ignore_ws = bool(getattr(self, "var_ignore_ws", None) and self.var_ignore_ws.get()) if getattr(self, "var_ignore_ws", None) is not None else False

    try:
        opts = host.SearchOptions(
            query=find_text,
            match_case=match_case,
            use_regex=use_regex,
            ignore_whitespace=ignore_ws,
        )
        search_engine = getattr(self, "search_engine", None)
        compile_fn = search_engine._compile_matcher if search_engine else host.ProjectSearchEngine._compile_matcher
        matcher = compile_fn(opts)
    except Exception as e:
        self.set_status(f"Invalid search pattern: {e}", is_error=True)
        host.messagebox.showerror("Search Error", f"Invalid search pattern:\n{e}")
        return

    self._flush_quick_edit_session()
    scope = self.scope_var.get()
    if scope == "current":
        return _replace_current(self, find_text, replace_text, matcher, use_regex, ignore_ws)

    plan = _plan_replace_all(self, scope, matcher, find_text)
    if plan is None or not _confirm_replace_all(self, plan, find_text, replace_text):
        return
    result = _write_replace_all(self, plan, matcher, replace_text, use_regex, ignore_ws)
    _refresh_replaced_files(self, plan, result, find_text, replace_text)
    _summarize_replace_all(self, plan, result, find_text, replace_text)


def _replace_current(self, find_text, replace_text, matcher, use_regex, ignore_ws):
    if not self.current_file_path:
        host.messagebox.showinfo("Replace All", "No active file open.")
        return
    if vars(self).get("subtitle_session"):
        return self._subtitle_workspace.replace(matcher, replace_text, use_regex, ignore_ws, all_rows=True)
    if self.current_doc and self.current_doc.boxes:
        count = 0
        skipped_locked = 0
        cross_segment_skipped_count = 0
        unchanged_matches = 0
        replace_exc: Optional[Exception] = None
        self.undo_journal.begin_batch(
            f"Replace All '{find_text}' in {self.current_file_path.name}",
            file_path=self.current_file_path,
        )
        try:
            for idx in range(len(self.current_doc.boxes)):
                if idx >= len(self.current_doc.boxes):
                    break
                box = self.current_doc.boxes[idx]
                flat_matches = matcher(box.clean_text)
                if not flat_matches:
                    continue
                if self.is_box_locked(idx):
                    skipped_locked += 1
                    continue
                old_sp = box.speaker
                old_tx = box.clean_text
                box_uid = host._get_box_uid(box)
                old_seg_texts = [host.game_to_xuat(s.text) for s in box.segs] if len(box.segs) > 1 else None
                box_mod, _, skipped_cross = self._replace_box_preserving_segments(
                    self.current_doc,
                    idx,
                    matcher,
                    replace_text,
                    is_regex=use_regex,
                    ignore_ws=ignore_ws,
                )
                if skipped_cross:
                    cross_segment_skipped_count += 1
                    continue
                if not box_mod:
                    unchanged_matches += 1
                    continue
                updated_idx = host._resolve_edited_box_index(self.current_doc.boxes, box_uid, idx)
                if updated_idx is None:
                    raise ValueError(f"Box #{idx + 1} disappeared during replacement.")
                updated_box = self.current_doc.boxes[updated_idx]
                new_tx = updated_box.clean_text
                new_seg_texts = [host.game_to_xuat(s.text) for s in updated_box.segs] if len(updated_box.segs) > 1 else None
                if new_tx == old_tx and new_seg_texts == old_seg_texts:
                    unchanged_matches += 1
                    continue
                try:
                    self.undo_journal.record(
                        host.BoxEditDelta(
                            box_index=updated_idx,
                            old_speaker=old_sp,
                            new_speaker=old_sp,
                            old_text=old_tx,
                            new_text=new_tx,
                            file_path=str(self.current_file_path),
                            box_uid=box_uid,
                            source="replace",
                            old_seg_texts=old_seg_texts,
                            new_seg_texts=new_seg_texts,
                        )
                    )
                except Exception:
                    try:
                        self.current_doc.inject_box(updated_idx, None, old_tx, seg_texts=old_seg_texts)
                    except Exception as rb_exc:
                        if getattr(self, "logger", None):
                            self.logger.exception(f"Rollback failed for box {idx}:", rb_exc)
                    raise
                count += 1
                self._modified_boxes.add(updated_idx)
                self._track_modified_box_uid(updated_idx)
                if box_uid is not None and box_uid != 0:
                    if not hasattr(self, "_modified_box_uids"):
                        self._modified_box_uids = set()
                    self._modified_box_uids.add(box_uid)
        except Exception as exc:
            replace_exc = exc
        finally:
            self.undo_journal.end_batch()
        if count > 0:
            self._mark_document_dirty(self.current_file_path)
            self._dirty_state_changed()
            self._update_views()
        if replace_exc is not None:
            err_msg = f"Replace All error after {count} replacement(s): {replace_exc}"
            if getattr(self, "logger", None):
                self.logger.exception("Replace All error:", replace_exc)
            self.set_status(err_msg, is_error=True)
            host.messagebox.showerror("Replace All Error", err_msg)
            return
        if count > 0:
            msg = f"Replaced in {count} box(es) in {self.current_file_path.name}"
            if skipped_locked > 0:
                msg += f" ({skipped_locked} locked box(es) preserved)"
            if cross_segment_skipped_count > 0:
                msg += f" ({cross_segment_skipped_count} cross-segment match(es) skipped)"
            self.set_status(msg)
            self.show_toast(f"✓ {msg}")
            if getattr(self, "logger", None):
                self.logger.info("Search", f"Replaced all '{find_text}' -> '{replace_text}' in {count} boxes of {self.current_file_path.name}")
        elif skipped_locked > 0 and cross_segment_skipped_count > 0:
            self.set_status(f"All matching boxes: {skipped_locked} locked, {cross_segment_skipped_count} cross-segment skipped.")
            host.messagebox.showinfo(
                "Replace All",
                f"Matches were found, but {skipped_locked} box(es) are locked and {cross_segment_skipped_count} match(es) span across segment boundaries.",
            )
        elif skipped_locked > 0:
            self.set_status(f"All matching boxes ({skipped_locked}) are locked.")
            host.messagebox.showinfo("Replace All", f"Matches were found in {skipped_locked} box(es), but they are all protected by Translation Lock.")
        elif cross_segment_skipped_count > 0:
            self.set_status(f"{cross_segment_skipped_count} cross-segment match(es) skipped to preserve pause boundaries.")
            host.messagebox.showinfo(
                "Replace All",
                f"{cross_segment_skipped_count} match(es) span across segment boundaries and were skipped to preserve pause boundaries.",
            )
        elif unchanged_matches > 0:
            self.set_status(f"No changes needed — {unchanged_matches} match(es) already equal replacement.")
            host.messagebox.showinfo(
                "Replace All",
                f"'{find_text}' found in {unchanged_matches} box(es), but no changes needed (text already matches replacement).",
            )
        else:
            host.messagebox.showinfo("Replace All", f"'{find_text}' not found in current file.")
    elif not self.current_doc and self.current_file_path:
        cur_tx = self._plain_text_content
        matches = matcher(cur_tx)
        if matches:
            occurrences = len(matches)
            new_tx, _ = self._apply_compiled_replacement(
                cur_tx, matcher, replace_text, is_regex=use_regex, ignore_ws=ignore_ws, count=0
            )
            self.undo_journal.record(
                host.PlainTextDelta(
                    file_path=str(self.current_file_path),
                    old_content=cur_tx,
                    new_content=new_tx,
                ),
                label=f"Replace All in {self.current_file_path.name}"
            )
            self._plain_text_content = new_tx
            matched_k = self._find_open_doc_key(self.current_file_path)
            if matched_k and matched_k in self.open_documents:
                self.open_documents[matched_k]["plain_text"] = new_tx
            self._mark_document_dirty(self.current_file_path)
            self._dirty_state_changed()
            self._update_views()
            self.lbl_status.config(text=f"Replaced {occurrences} occurrence(s) in {self.current_file_path.name}")
        else:
            host.messagebox.showinfo("Replace All", f"'{find_text}' not found in current file.")


class _ReplacePlan(NamedTuple):
    active_k: Optional[host.Path]
    matching_files: Dict[host.Path, int]
    total_matches: int
    scan_errors: List[Tuple[str, str]]
    skipped_unsupported_lipsync: int
    skipped_movies: int
    movie_note: str
    dirty_open: List[host.Path]


class _ReplaceResult(NamedTuple):
    replaced_files_count: int
    per_file_deltas: List[Any]
    replace_errors: List[Tuple[str, str]]
    refresh_errors: List[Tuple[str, str]]
    cross_segment_skipped_count: int
    pre_replace_snapshots: Dict[host.Path, Dict[str, Any]]


def _plan_replace_all(self, scope, matcher, find_text) -> Optional[_ReplacePlan]:
    # Multi-file Replace All (MAP-010 / MAP-011 / DEC-21)
    self._save_active_document_state()
    target_roots: List[host.Path] = []
    if scope == "folder":
        fp = self.folder_path_var.get().strip() or (str(self.selected_search_folder) if self.selected_search_folder else "")
        if fp and host.Path(fp).exists():
            target_roots = [host.Path(fp)]
        else:
            host.messagebox.showerror("Replace All", "Please select a valid folder for Folder scope.")
            return
    else:
        active_proj = getattr(self, "project_folder", None) or getattr(self, "bepinex_project_folder", None)
        resolved_roots = self._resolve_project_search_roots(active_proj) if active_proj else []
        target_roots = list(resolved_roots)
        target_roots.extend(root for root in self.xuat_search_roots if root not in target_roots)

    inc_bdl = bool(getattr(self, "var_inc_bundles", None) and self.var_inc_bundles.get())
    inc_txt = bool(getattr(self, "var_inc_text", None) and self.var_inc_text.get()) if getattr(self, "var_inc_text", None) is not None else True

    seen_paths: Set[str] = set()
    candidate_files: List[host.Path] = []
    for root in target_roots:
        root_p = host.Path(root).resolve()
        if root_p.is_file():
            norm_fp = host.os.path.normcase(host.os.path.abspath(str(root_p)))
            if norm_fp not in seen_paths:
                seen_paths.add(norm_fp)
                candidate_files.append(root_p)
        elif root_p.is_dir():
            if inc_bdl:
                for pat in ("*.unity3d", "*.asset"):
                    for f in root_p.rglob(pat):
                        fp = f.resolve()
                        norm_fp = host.os.path.normcase(host.os.path.abspath(str(fp)))
                        if norm_fp not in seen_paths and fp.is_file():
                            seen_paths.add(norm_fp)
                            candidate_files.append(fp)
            if inc_txt:
                for f in root_p.rglob("*.txt"):
                    fp = f.resolve()
                    if host._is_excluded_xuat_file(fp):
                        continue
                    norm_fp = host.os.path.normcase(host.os.path.abspath(str(fp)))
                    if norm_fp not in seen_paths and fp.is_file():
                        seen_paths.add(norm_fp)
                        candidate_files.append(fp)

    active_k = self._find_open_doc_key(self.current_file_path) if self.current_file_path else None
    (matching_files, total_matches, scan_errors,
     skipped_unsupported_lipsync, skipped_movies) = _scan_replace_all(self, candidate_files, matcher, active_k)

    movie_note = (f"\n\nSkipped {skipped_movies} movie bundle(s). Use Current File to replace cues."
                  if skipped_movies else "")
    if skipped_unsupported_lipsync and getattr(self, "logger", None):
        self.logger.info(
            "Search",
            f"Replace All skipped {skipped_unsupported_lipsync} dummy/empty LipSyncOthers bundle(s).",
        )

    if not matching_files:
        no_match_msg = f"No matches for '{find_text}' found across {len(candidate_files)} files."
        no_match_msg += movie_note
        if skipped_unsupported_lipsync:
            no_match_msg += f"\n\nSkipped {skipped_unsupported_lipsync} dummy/empty LipSyncOthers bundle(s)."
        if scan_errors:
            err_lines = "\n".join(f"  • {host.Path(p).name}: {err}" for p, err in scan_errors[:5])
            if len(scan_errors) > 5:
                err_lines += f"\n  ... and {len(scan_errors) - 5} more (see log)"
            no_match_msg += f"\n\nSkipped/unreadable file(s) ({len(scan_errors)}):\n{err_lines}"
            self.lbl_status.config(
                text=f"Replace All: 0 matches ({len(scan_errors)} file(s) skipped/failed)."
            )
        host.messagebox.showinfo("Replace All", no_match_msg)
        return

    # Refuse/prompt before overwriting dirty open documents (BUG-24)
    dirty_open: List[host.Path] = []
    for fp in matching_files:
        open_k = self._find_open_doc_key(fp)
        if open_k and open_k in self.open_documents:
            is_active_dirty = (open_k == active_k and getattr(self, "is_dirty", False))
            if self.open_documents[open_k].get("dirty", False) or is_active_dirty:
                dirty_open.append(open_k)
    return _ReplacePlan(
        active_k, matching_files, total_matches, scan_errors,
        skipped_unsupported_lipsync, skipped_movies, movie_note, dirty_open,
    )


def _scan_replace_all(self, candidate_files, matcher, active_k):
    matching_files: Dict[host.Path, int] = {}
    total_matches = 0
    scan_errors: List[Tuple[str, str]] = []
    skipped_unsupported_lipsync = 0
    skipped_movies = 0

    for cf in candidate_files:
        try:
            if cf.suffix.lower() in (".unity3d", ".asset"):
                bundle_env = None
                try:
                    try:
                        b_doc, bundle_env, _, _, _bkind = self._load_supported_bundle(cf)
                    except host.UnsupportedLipSyncBundleError:
                        skipped_unsupported_lipsync += 1
                        continue
                    except host.MonoBehaviourNotFoundError:
                        continue
                    if _bkind == "movie_subtitle":
                        skipped_movies += 1
                        continue
                    open_k = self._find_open_doc_key(cf)
                    locked_uids: Set[int] = set()
                    if open_k and open_k in self.open_documents:
                        entry = self.open_documents[open_k]
                        old_doc = entry.get("doc")
                        old_locked_uids = set(entry.get("locked_box_uids", set()) or ())
                        is_entry_dirty = bool(entry.get("dirty", False)) or (
                            open_k == active_k and bool(getattr(self, "is_dirty", False))
                        )
                        if old_doc is not None and old_locked_uids:
                            if not is_entry_dirty:
                                ok, target_locked_uids, _, _, err_reason = self._snapshot_and_remap_doc_metadata(
                                    old_doc, entry, b_doc
                                )
                                if not ok:
                                    scan_errors.append((str(cf), f"Locked box verification failed: {err_reason}"))
                                    if getattr(self, "logger", None):
                                        self.logger.warning(
                                            "Search",
                                            f"Skipped '{cf}' during Replace All scan: {err_reason}",
                                        )
                                    continue
                                locked_uids = target_locked_uids
                            else:
                                old_boxes = getattr(old_doc, "boxes", None) or []
                                disk_boxes = getattr(b_doc, "boxes", None) or []
                                if len(old_boxes) == len(disk_boxes):
                                    for i, ob in enumerate(old_boxes):
                                        ouid = host._get_box_uid(ob)
                                        if ouid in old_locked_uids and (
                                            self._box_structural_signature(disk_boxes[i])
                                            == self._box_structural_signature(ob)
                                        ):
                                            duid = host._get_box_uid(disk_boxes[i])
                                            if duid is not None:
                                                locked_uids.add(duid)
                    elif open_k is not None and open_k == active_k:
                        locked_uids = set(getattr(self, "_locked_box_uids", set()) or ())

                    c = 0
                    for box in b_doc.boxes:
                        b_uid = host._get_box_uid(box)
                        if b_uid is not None and b_uid in locked_uids:
                            continue
                        c += len(matcher(box.clean_text))
                    if c > 0:
                        matching_files[cf] = c
                        total_matches += c
                finally:
                    if bundle_env is not None:
                        host.dispose_unity_env(bundle_env)
            else:
                decoded = host.read_text_file_strictly(cf)
                c = len(matcher(decoded.text))
                if c > 0:
                    matching_files[cf] = c
                    total_matches += c
        except Exception as scan_ex:
            scan_errors.append((str(cf), str(scan_ex)))
            if getattr(self, "logger", None):
                self.logger.warning("Search", f"Failed scanning '{cf}' during Replace All: {scan_ex}")
    return matching_files, total_matches, scan_errors, skipped_unsupported_lipsync, skipped_movies


def _confirm_replace_all(self, plan: _ReplacePlan, find_text, replace_text) -> bool:
    if plan.dirty_open:
        dirty_list = "\n".join(f"  • {p.name} ({p})" for p in plan.dirty_open)
        ans = host.messagebox.askyesno(
            "Unsaved Changes in Open Files",
            f"The following {len(plan.dirty_open)} open document(s) have unsaved changes that would be overwritten by Replace All:\n\n"
            f"{dirty_list}\n\n"
            f"Proceed and overwrite these unsaved changes?",
            default=host.messagebox.NO,
            icon=host.messagebox.WARNING,
        )
        if not ans:
            self.lbl_status.config(text="Replace All cancelled: open documents have unsaved changes.")
            return False

    confirm_msg = (
        f"Replace All across multiple files:\n\n"
        f"Search query: '{find_text}'\n"
        f"Replacement:  '{replace_text}'\n\n"
        f"Found ~{plan.total_matches} match(es) across {len(plan.matching_files)} file(s)."
    )
    if plan.scan_errors:
        err_lines = "\n".join(f"  • {host.Path(p).name}: {err}" for p, err in plan.scan_errors[:5])
        if len(plan.scan_errors) > 5:
            err_lines += f"\n  ... and {len(plan.scan_errors) - 5} more (see log)"
        confirm_msg += (
            f"\n\nWarning: {len(plan.scan_errors)} file(s) failed scan/verification and will be skipped:\n"
            f"{err_lines}"
        )
    confirm_msg += plan.movie_note + "\n\nProceed with replacement?"
    ans = host.messagebox.askyesno(
        "Confirm Multi-File Replace All",
        confirm_msg,
        default=host.messagebox.NO,
        icon=host.messagebox.WARNING
    )
    return bool(ans)


def _write_replace_all(self, plan: _ReplacePlan, matcher, replace_text, use_regex, ignore_ws) -> _ReplaceResult:
    replaced_files_count = 0
    per_file_deltas: List[Any] = []
    replace_errors: List[Tuple[str, str]] = []
    refresh_errors: List[Tuple[str, str]] = []
    cross_segment_skipped_count = 0
    pre_replace_snapshots: Dict[host.Path, Dict[str, Any]] = {}
    dirty_open_set = set(plan.dirty_open)

    for fpath in plan.matching_files:
        try:
            if fpath.suffix.lower() in (".unity3d", ".asset"):
                bundle_env = None
                try:
                    doc, bundle_env, obj, _, _bkind = self._load_supported_bundle(fpath)
                    rep_fp = self._extract_or_compute_bundle_fingerprint(doc, fpath)
                    open_k = self._find_open_doc_key(fpath)
                    locked_uids = set()
                    if open_k and open_k in self.open_documents:
                        entry = self.open_documents[open_k]
                        old_doc = entry.get("doc")
                        old_locked_uids = set(entry.get("locked_box_uids", set()) or ())
                        old_jp_by_uid = dict(entry.get("original_jp_by_uid", {}) or {})
                        old_modified_uids = set(entry.get("modified_box_uids", set()) or {})
                        was_dirty = open_k in dirty_open_set
                        if old_doc is not None:
                            if old_locked_uids or not was_dirty:
                                ok, mapped_locked_uids, _, _, err_reason = self._snapshot_and_remap_doc_metadata(
                                    old_doc, entry, doc, allow_unlocked_mismatch=was_dirty
                                )
                                if not ok:
                                    replace_errors.append((str(fpath), f"Aborted ({err_reason})"))
                                    if getattr(self, "logger", None):
                                        self.logger.warning(
                                            "Search",
                                            f"Aborted Replace All for '{fpath}': {err_reason}",
                                        )
                                    continue
                                locked_uids = mapped_locked_uids
                            pre_replace_snapshots[open_k] = {
                                "doc": old_doc,
                                "locked_box_uids": old_locked_uids,
                                "original_jp_by_uid": old_jp_by_uid,
                                "modified_box_uids": old_modified_uids,
                                "was_dirty": was_dirty,
                            }
                    elif open_k is not None and open_k == plan.active_k:
                        locked_uids = set(getattr(self, "_locked_box_uids", set()) or ())

                    modified = False
                    for idx, _box in enumerate(doc.boxes):
                        b_uid = host._get_box_uid(_box)
                        if b_uid is not None and b_uid in locked_uids:
                            continue
                        box_mod, _, skipped_cross = self._replace_box_preserving_segments(
                            doc,
                            idx,
                            matcher,
                            replace_text,
                            is_regex=use_regex,
                            ignore_ws=ignore_ws,
                        )
                        if skipped_cross:
                            cross_segment_skipped_count += 1
                        if box_mod:
                            modified = True

                    if modified:
                        if not self._guard_save_story_xu003(doc, fpath):
                            raise ValueError("XU003 blocked bundle replacement.")
                        bak_dir = self._get_backup_dir()
                        orig_bak_path = host.make_collision_resistant_backup_path(fpath, bak_dir, tag="orig")
                        host.shutil.copy2(fpath, orig_bak_path)

                        self._save_bundle_for_doc(
                            bundle_env,
                            obj,
                            doc,
                            fpath,
                            backup_dir=None,
                            expected_source_sha256=(rep_fp.sha256 if rep_fp is not None else None),
                        )

                        try:
                            mod_bak_path = host.make_collision_resistant_backup_path(fpath, bak_dir, tag="mod")
                            host.shutil.copy2(fpath, mod_bak_path)
                        except Exception as backup_exc:
                            try:
                                self._restore_bundle_atomic(orig_bak_path, fpath)
                            except Exception as restore_exc:
                                # The write landed, but there is no valid redo image.
                                replaced_files_count += 1
                                if open_k in self.open_documents:
                                    self.open_documents[open_k]["stale_disk_diverged"] = True
                                warning = (
                                    f"Disk updated without Undo. Modified backup failed ({backup_exc}) "
                                    f"and restore failed ({restore_exc}). Original backup: {orig_bak_path}"
                                )
                                replace_errors.append((str(fpath), warning))
                                if getattr(self, "logger", None):
                                    self.logger.warning("Search", f"{fpath}: {warning}")
                                continue
                            raise RuntimeError(
                                f"Modified backup failed, original restored: {backup_exc}"
                            ) from backup_exc

                        if open_k and open_k in pre_replace_snapshots:
                            pre_replace_snapshots[open_k]["expected_doc"] = doc

                        per_file_deltas.append((str(fpath), str(orig_bak_path), str(mod_bak_path), True))
                        replaced_files_count += 1
                finally:
                    if bundle_env is not None:
                        host.dispose_unity_env(bundle_env)
            else:
                decoded = host.read_text_file_strictly(fpath)
                old_txt = decoded.text
                if matcher(old_txt):
                    new_txt, _ = self._apply_compiled_replacement(
                        old_txt, matcher, replace_text, is_regex=use_regex, ignore_ws=ignore_ws, count=0
                    )
                    if not self._guard_save_plain_text_xu003(new_txt, fpath):
                        raise ValueError("XU003 blocked text replacement.")
                    bak_dir = self._get_backup_dir()
                    bak_path = host.make_collision_resistant_backup_path(fpath, bak_dir, tag="bak")
                    host.shutil.copy2(fpath, bak_path)
                    if decoded.has_bom or (decoded.newline and decoded.newline != "\n"):
                        host.write_atomic_utf8(
                            fpath,
                            new_txt,
                            encoding=decoded.encoding,
                            has_bom=decoded.has_bom,
                            newline=decoded.newline,
                        )
                    else:
                        host.write_atomic_utf8(fpath, new_txt, encoding=decoded.encoding)
                    per_file_deltas.append((str(fpath), old_txt, new_txt))
                    replaced_files_count += 1
        except Exception as ex:
            replace_errors.append((str(fpath), str(ex)))
            if getattr(self, "logger", None):
                self.logger.error("Search", f"Failed replacing in {fpath}: {ex}")
    return _ReplaceResult(
        replaced_files_count, per_file_deltas, replace_errors, refresh_errors,
        cross_segment_skipped_count, pre_replace_snapshots,
    )


def _refresh_replaced_files(self, plan: _ReplacePlan, result: _ReplaceResult, find_text, replace_text) -> None:
    # Refresh ALL affected open document caches (including inactive tabs) & do NOT mark disk-saved files dirty
    for item in result.per_file_deltas:
        fpath_str = item[0]
        fp = host.Path(fpath_str).resolve()
        open_k = self._find_open_doc_key(fp)
        if open_k and open_k in self.open_documents:
            entry = self.open_documents[open_k]
            is_bdl = len(item) >= 4 and bool(item[3])
            if is_bdl:
                try:
                    b_doc, b_env, b_obj, _, _bkind = self._load_supported_bundle(fp)
                    new_fp = self._extract_or_compute_bundle_fingerprint(b_doc, fp)
                    snap = result.pre_replace_snapshots.get(open_k)
                    old_doc = snap["doc"] if snap else entry.get("doc")
                    old_env = entry.get("env")
                    old_jp_map = snap["original_jp_by_uid"] if snap else entry.get("original_jp_by_uid", {})
                    old_uids_set: Set[int] = set()
                    if isinstance(old_jp_map, dict):
                        for u in old_jp_map.keys():
                            if u is not None:
                                old_uids_set.add(u)
                    if old_doc is not None and getattr(old_doc, "boxes", None):
                        for ob in old_doc.boxes:
                            ou = host._get_box_uid(ob)
                            if ou is not None:
                                old_uids_set.add(ou)
                    old_uids = list(old_uids_set)

                    expected_doc = snap.get("expected_doc") if snap else None
                    was_dirty = bool(snap.get("was_dirty")) if snap else False
                    if snap is not None and old_doc is not None:
                        remap_ok, new_locked_uids, new_jp_by_uid, new_mod_uids, remap_err = (
                            self._snapshot_and_remap_doc_metadata(
                                old_doc,
                                snap,
                                b_doc,
                                expected_doc=expected_doc,
                                allow_unlocked_mismatch=was_dirty,
                            )
                        )
                        if not remap_ok:
                            raise RuntimeError(f"Post-replace reload verification failed: {remap_err}")
                    else:
                        new_locked_uids = set(entry.get("locked_box_uids", set()) or ())
                        new_jp_by_uid = {
                            host._get_box_uid(b): b.clean_text
                            for b in (getattr(b_doc, "boxes", None) or [])
                            if host._get_box_uid(b) is not None
                        }
                        new_mod_uids = set()

                    has_prune = hasattr(self, "_prune_document_caches")
                    if has_prune:
                        self._prune_document_caches(open_k, old_doc, extra_uids=old_uids)
                    if old_env is not None and old_env is not b_env:
                        host.dispose_unity_env(old_env)

                    sync_mgr = getattr(self, "sync_manager", None)
                    if sync_mgr is not None:
                        if not has_prune and hasattr(sync_mgr, "unregister_jp_keys") and old_uids:
                            sync_mgr.unregister_jp_keys(old_uids)
                        if hasattr(sync_mgr, "register_jp_keys"):
                            sync_mgr.register_jp_keys(new_jp_by_uid)
                        elif hasattr(sync_mgr, "register_jp_key"):
                            for b_uid, jp_txt in new_jp_by_uid.items():
                                sync_mgr.register_jp_key(b_uid, jp_txt)

                    entry["doc"] = b_doc
                    entry["env"] = b_env
                    entry["obj"] = b_obj
                    entry["dirty"] = False
                    entry["stale_disk_diverged"] = False
                    entry["source_fingerprint"] = new_fp
                    entry["boxes_count"] = len(b_doc.boxes)
                    entry["locked_box_uids"] = set(new_locked_uids)
                    entry["original_jp_by_uid"] = dict(new_jp_by_uid)
                    entry["modified_box_uids"] = set(new_mod_uids)
                    if b_doc.boxes:
                        entry["current_box_idx"] = max(0, min(int(entry.get("current_box_idx", 0)), len(b_doc.boxes) - 1))
                    else:
                        entry["current_box_idx"] = 0
                        entry["is_box0_active"] = False
                    self._record_saved_checkpoint(open_k, b_doc)
                    if open_k == plan.active_k:
                        self.current_doc = b_doc
                        self.current_unity_env = b_env
                        self.current_text_obj = b_obj
                        self.is_dirty = False
                        self._locked_box_uids = set(new_locked_uids)
                        self._original_jp_by_uid = dict(new_jp_by_uid)
                        self._modified_box_uids = set(new_mod_uids)
                        self.current_box_idx = entry["current_box_idx"]
                        self.is_box0_active = bool(entry.get("is_box0_active", False) and b_doc.has_metadata())
                        if hasattr(self, "_resync_box_indices_from_uids"):
                            self._resync_box_indices_from_uids()
                except Exception as ex_refresh:
                    entry["stale_disk_diverged"] = True
                    result.refresh_errors.append(
                        (str(fp), f"Cache refresh failed (stale_disk_diverged): {ex_refresh}")
                    )
                    if getattr(self, "logger", None):
                        self.logger.error("Search", f"Failed refreshing bundle cache for {fp}: {ex_refresh}")
            else:
                new_txt = item[2]
                refreshed, _is_active = self._sync_open_text_after_disk_restore(
                    open_k, fp, new_txt, plan.active_k
                )
                if not refreshed:
                    result.refresh_errors.append(
                        (str(fp), "Text cache refresh failed (stale_disk_diverged).")
                    )

    if result.per_file_deltas:
        self.undo_journal.record(
            host.BulkFileDelta(
                description=f"Replace '{find_text}' -> '{replace_text}' in {len(result.per_file_deltas)} files",
                per_file=result.per_file_deltas,
            )
        )

    if plan.active_k and any(host.Path(it[0]).resolve() == plan.active_k for it in result.per_file_deltas):
        self._update_views()
        self._dirty_state_changed()


def _summarize_replace_all(self, plan: _ReplacePlan, result: _ReplaceResult, find_text, replace_text) -> None:
    all_issues = plan.scan_errors + result.replace_errors + result.refresh_errors
    status_msg = f"Bulk Replace Complete: Updated {result.replaced_files_count} file(s)."
    summary_msg = f"Successfully replaced '{find_text}' across {result.replaced_files_count} file(s)."
    if result.cross_segment_skipped_count > 0:
        status_msg += f" ({result.cross_segment_skipped_count} cross-segment skipped)"
        summary_msg += (
            f"\n\nSkipped {result.cross_segment_skipped_count} cross-segment match(es) "
            f"to preserve pause boundaries."
        )
    summary_msg += plan.movie_note
    if plan.skipped_movies:
        status_msg += f" ({plan.skipped_movies} movies skipped)"
    if plan.skipped_unsupported_lipsync > 0:
        status_msg += f" ({plan.skipped_unsupported_lipsync} dummy/empty LipSyncOthers skipped)"
        summary_msg += (
            f"\n\nSkipped {plan.skipped_unsupported_lipsync} dummy/empty LipSyncOthers bundle(s)."
        )
    if all_issues:
        issue_lines = "\n".join(f"  • {host.Path(p).name}: {err}" for p, err in all_issues[:8])
        if len(all_issues) > 8:
            issue_lines += f"\n  ... and {len(all_issues) - 8} more (see log)"
        status_msg += f" | {len(all_issues)} warning(s)/error(s)"
        summary_msg += f"\n\nWarnings / Errors ({len(all_issues)}):\n{issue_lines}"

    self.lbl_status.config(text=status_msg)
    if getattr(self, "logger", None):
        self.logger.info(
            "Search",
            f"Bulk replaced '{find_text}' -> '{replace_text}' in {result.replaced_files_count} file(s) "
            f"(issues={len(all_issues)}, cross_seg_skipped={result.cross_segment_skipped_count})",
        )
    host.messagebox.showinfo("Replace All Complete", summary_msg)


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
    """Return True only when Page View dialogue editor is active (not Box 0, All Script, or Preview)."""
    if getattr(self, "is_box0_active", False):
        return False
    var_cont = getattr(self, "var_continuous_view", None)
    if var_cont is not None and var_cont.get():
        return False
    var_prev = getattr(self, "var_preview_compiled", None)
    if var_prev is not None and var_prev.get():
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
                elif not (var_prev is not None and var_prev.get()):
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
                    if open_k and open_k in self.open_documents:
                        rb_ok, _ = self._sync_open_bundle_after_disk_restore(open_k, rolled_fp, active_k)
                        if not rb_ok:
                            rollback_reload_failures.append((rolled_fp, "bundle cache reload failed"))
                else:
                    if r_bom or (r_nl and r_nl != "\n"):
                        host.write_atomic_utf8(rolled_fp, prev_val, encoding=r_enc, has_bom=r_bom, newline=r_nl)
                    else:
                        host.write_atomic_utf8(rolled_fp, prev_val, encoding=r_enc)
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


def on_open_auto_word_wrap(self) -> Optional["AutoWordWrapDialog"]:
    """Open the Auto Word Wrap dialog (Tools -> Auto Word Wrap...)."""
    if not self.current_doc or not self.current_doc.boxes:
        host.messagebox.showwarning("No Story Open", "Open a story bundle or text file first.", parent=self)
        return None
    self._commit_widget_edit()
    dlg = host.AutoWordWrapDialog(self)
    self._auto_word_wrap_dialog = dlg
    return dlg
