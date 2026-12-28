"""Segment-preserving replacement and the Replace All workflow."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, NamedTuple, Optional, Set, Tuple

from ui.legacy_seam import legacy_host as host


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
