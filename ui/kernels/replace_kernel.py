"""Segment-preserving replacement and the Replace All workflow."""

from __future__ import annotations

import os
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple

from core.workspace import SEARCH_SCOPES, normalize_search_scope
from ui import replace_prescan_dialog as prescan
from ui.kernels.document_io_kernel import _box_structural_signature, search_scope_path
from ui.kernels.persistence_kernel import _invalidate_search_cache_path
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
                self.active_search_options = opts
                self._search_highlights_active = True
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
    """Use editor undo locally and a confirmed disk transaction for broad scopes."""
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
    scope = normalize_search_scope(self.scope_var.get())
    if scope == "current" or (scope == "opened" and len(self.open_documents) <= 1):
        return _replace_current(self, find_text, replace_text, matcher, use_regex, ignore_ws)

    if vars(self).get("_replace_preview_active"):
        return
    self._replace_preview_active = True
    try:
        if not self._flush_active_widget():
            return
        self._save_active_document_state()
        try:
            files, errors, roots = _enumerate_candidates(self, scope)
            label = SEARCH_SCOPES[scope]
            if scope != "opened":
                label += "\n" + "\n".join(map(str, roots))
            dirty = sum(_dirty(self, path) for path in files)
            choice = prescan.ask_prescan(self, label, len(files), dirty, find_text, replace_text)
            if choice == "current":
                self.scope_var.set("current")
                self._sync_scope_widgets()
                return _replace_current(self, find_text, replace_text, matcher, use_regex, ignore_ws)
            if choice != "scan":
                return
            snapshots = MappingProxyType({path: _snapshot(self, path) for path in files
                                          if path in self.open_documents})
            active = self._find_open_doc_key(self.current_file_path) if self.current_file_path else None
            plan = prescan.run_scan(self, _scan_replace_all, files, matcher, snapshots, active,
                                    label, tuple(errors))
        except Exception as exc:
            host.messagebox.showerror("Replace All", f"Preview failed: {exc}")
            return
        if plan is None:
            self.set_status("Replace All cancelled. No files changed.")
            return
        # Only the UI thread can invalidate a cache, and only the entry we scanned.
        for path in plan.conflicts:
            entry = self.open_documents.get(path)
            if entry is not None and _snapshot(self, path) == snapshots[path]:
                entry["stale_disk_diverged"] = True
        for path, reason in plan.scan_errors:
            self.logger.warning("Search", f"Skipped '{path}' during Replace All: {reason}")
        if not _confirm_replace_all(self, plan, find_text, replace_text):
            return
        current = self._find_open_doc_key(self.current_file_path) if self.current_file_path else None
        if current != active or not self._flush_active_widget():
            self.set_status("Editor changed during preview. Run Replace All again.")
            return
        self._save_active_document_state()
        result = _write_replace_all(self, plan, matcher, replace_text, use_regex, ignore_ws)
        _refresh_replaced_files(self, plan, result, find_text, replace_text)
        _summarize_replace_all(self, plan, result, find_text, replace_text)
    finally:
        self._replace_preview_active = False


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


class _DiskConflict(ValueError):
    """Disk no longer agrees with the open document's saved state."""


class _OpenSnapshot(NamedTuple):
    dirty: bool
    stale: bool
    sha256: Optional[str]
    saved_text: Optional[str]
    plain_text: Optional[str]
    encoding: Optional[str]
    has_bom: Optional[bool]
    signatures: tuple
    segments: tuple
    records: tuple
    locked: frozenset
    identity: int


class _ReplacePlan(NamedTuple):
    scope: str
    candidates: int
    locked_hits: int
    cross_hits: int
    fingerprints: dict
    snapshots: MappingProxyType
    active_k: Optional[host.Path]
    matching_files: Dict[host.Path, int]
    total_matches: int
    scan_errors: List[Tuple[str, str]]
    conflicts: tuple
    skipped_unsupported_lipsync: int
    skipped_movies: int
    bundle_note: str
    dirty_open: List[host.Path]


class _ReplaceResult(NamedTuple):
    replaced_files_count: int
    per_file_deltas: List[Any]
    replace_errors: List[Tuple[str, str]]
    refresh_errors: List[Tuple[str, str]]
    cross_segment_skipped_count: int
    pre_replace_snapshots: Dict[host.Path, Dict[str, Any]]
    file_digests: Dict[str, Dict[str, Any]] = {}


def _canon_digest_key(path: Any) -> str:
    """Canonical case-normalized path key matching core.undo_journal._norm_path."""
    try:
        resolved = str(host.Path(path).resolve())
    except Exception:
        resolved = str(path)
    return os.path.normcase(os.path.normpath(resolved))


def _enumerate_candidates(self, scope):
    """Only directory metadata here. Never open content before the scope decision."""
    errors = []
    if scope == "opened":
        roots = tuple(self.open_documents)
    else:
        folder = search_scope_path(self, scope)
        if scope == "folder":
            roots = [folder] if folder and folder.is_dir() else []
        else:
            roots = self._resolve_project_search_roots(folder) if folder else []
        if not roots:
            raise ValueError(f"Choose a valid folder for {SEARCH_SCOPES[scope]}.")

    bundles = self.var_inc_bundles.get()
    text = self.var_inc_text.get()
    files = {}

    def add(path):
        suffix = path.suffix.lower()
        if ((bundles and suffix in (".unity3d", ".asset"))
                or (text and suffix == ".txt" and not host._is_excluded_xuat_file(path))):
            if not path.is_symlink():
                files[path.resolve()] = None

    def inaccessible(exc):
        errors.append((str(exc.filename), str(exc)))

    for root in roots:
        if scope == "opened":
            add(Path(root))
            continue
        parts = [part.casefold() for part in Path(root).parts]
        if any(a == "bepinex" and b in {"plugins", "config"} for a, b in zip(parts, parts[1:])):
            errors.append((str(root), "BepInEx plugins and config are outside the search scope"))
            continue
        for directory, children, names in os.walk(root, onerror=inaccessible):
            base = Path(directory)
            children[:] = [name for name in children
                           if not (base.name.lower() == "bepinex" and name.lower() in {"plugins", "config"})
                           and not os.path.isjunction(base / name)]
            for name in names:
                add(base / name)
    return tuple(files), errors, roots


def _dirty(self, path):
    return bool(self.open_documents.get(path, {}).get("dirty")
                or (path == self.current_file_path and self.is_dirty))


def _segments(box):
    segs = getattr(box, "segs", ()) or ()
    return tuple(host.game_to_xuat(seg.text) for seg in segs) if len(segs) > 1 else ()


def _snapshot(self, path):
    entry = self.open_documents.get(path)
    if entry is None:
        return None
    doc = entry.get("doc")
    boxes = getattr(doc, "boxes", ()) or ()
    removed = getattr(doc, "removed_records", ())
    locks = entry.get("locked_box_uids") or ()
    return _OpenSnapshot(
        _dirty(self, path), bool(entry.get("stale_disk_diverged")),
        getattr(entry.get("source_fingerprint"), "sha256", None), entry.get("saved_text"),
        entry.get("plain_text") if doc is None else None,
        entry.get("encoding"), entry.get("has_bom"),
        tuple(_box_structural_signature(box) for box in boxes),
        tuple(_segments(box) for box in boxes),
        # Box signatures omit metadata and commands. Detect edits to those too,
        # even when the document was already dirty at the start of the preview.
        tuple((rec.uid, rec.cmd_id, rec.cmd_name, tuple(rec.args))
              for rec in getattr(doc, "records", ()) if rec.uid not in removed),
        frozenset(i for i, box in enumerate(boxes) if host._get_box_uid(box) in locks),
        id(entry),
    )


def _story_counts(doc, snapshot, matcher, stopped):
    # BUG-24 permits replacing saved content in dirty unlocked files only
    # after explicit overwrite consent. Locked identity must always agree.
    use_snapshot = snapshot and (not snapshot.dirty or snapshot.locked)
    if use_snapshot and len(snapshot.signatures) != len(doc.boxes):
        raise ValueError("Open and saved box counts differ")
    hits = locked = cross = 0
    for index, box in enumerate(doc.boxes):
        if stopped.is_set():
            break
        if use_snapshot:
            signature = snapshot.signatures[index]
            segments = snapshot.segments[index]
            if signature != _box_structural_signature(box) or segments != _segments(box):
                raise ValueError("Open and saved box signatures differ")
            text = signature[3]
        else:
            text, segments = box.clean_text, _segments(box)
        flat = matcher(text)
        if not flat:
            continue
        if snapshot and index in snapshot.locked:
            locked += len(flat)
        elif segments:
            # Mirror _replace_box_preserving_segments, including regex anchors.
            hits += sum(len(matcher(part)) for part in segments)
            offset = 0
            boundaries = []
            for part in segments[:-1]:
                offset += len(part)
                boundaries.append(offset)
            cross += sum(any(start < b < end for b in boundaries) for start, end, _ in flat)
        else:
            hits += len(flat)
    return hits, locked, cross


def _scan_replace_all(stopped, files, matcher, snapshots, active, label, initial_errors):
    """Worker receives values only. Parsed environments belong exclusively to this thread."""
    errors = list(initial_errors)
    conflicts = []
    matching, fingerprints = {}, {}
    locked = cross = movies = unsupported = other_bundles = 0
    for path in files:
        if stopped.is_set():
            return None
        env = None
        try:
            snap = snapshots.get(path)
            sha = host.compute_file_fingerprint(path).sha256
            if snap and (snap.stale or (snap.sha256 and snap.sha256 != sha)):
                raise _DiskConflict("Stale disk conflict. Reload before replacing.")
            if path.suffix.lower() == ".txt":
                decoded = host.read_text_file_strictly(path)
                text = decoded.text
                if snap and ((snap.saved_text is not None and snap.saved_text != text)
                             or (snap.encoding and snap.encoding != decoded.encoding)
                             or (snap.has_bom is not None and snap.has_bom != decoded.has_bom)):
                    raise _DiskConflict("Text changed on disk. Reload before replacing.")
                if snap and snap.saved_text is not None:
                    text = snap.saved_text
                if text.startswith("#!priconne-story"):
                    try:
                        doc = host.StoryDocument.from_v2_text(text)
                    except Exception as exc:
                        if snap is None:
                            raise
                        raise _DiskConflict(f"Cannot reparse saved story: {exc}") from exc
                else:
                    doc = None
                    if snap and not snap.dirty and snap.saved_text is None and snap.plain_text is not None:
                        if snap.plain_text != text:
                            raise _DiskConflict("Open and saved text differ")
                        text = snap.plain_text
            else:
                doc, env, _, _, kind = host.MisoraApp._load_supported_bundle(path)
                if kind == "movie_subtitle":
                    movies += 1
                    continue
            if doc is None:
                count = len(matcher(text))
            else:
                count, skipped, spanning = _story_counts(doc, snap, matcher, stopped)
                locked += skipped
                cross += spanning
            if count:
                matching[path] = count
                fingerprints[path] = sha
        except _DiskConflict as exc:
            conflicts.append(path)
            errors.append((str(path), str(exc)))
        except host.MonoBehaviourNotFoundError:
            other_bundles += 1
        except host.UnsupportedLipSyncBundleError:
            unsupported += 1
        except Exception as exc:
            errors.append((str(path), str(exc)))
        finally:
            if env is not None:
                host.dispose_unity_env(env)
    dirty = [path for path in matching if path in snapshots and snapshots[path].dirty]
    note = f"\nSkipped {movies} movie bundle(s). Use Current File to replace cues." if movies else ""
    if other_bundles:
        note += f"\nSkipped {other_bundles:,} bundle(s) without editable story data."
    return _ReplacePlan(label, len(files), locked, cross, fingerprints, snapshots, active,
                        matching, sum(matching.values()), errors, tuple(conflicts),
                        unsupported, movies, note, dirty)


def _preview_summary(plan):
    return (f"{plan.scope} · {plan.candidates:,} candidates\n"
            f"{plan.total_matches:,} match(es) across {len(plan.matching_files):,} file(s).\n"
            f"Skipped matches: {plan.locked_hits:,} locked, {plan.cross_hits:,} cross-segment.\n"
            f"Skipped files: {len(plan.scan_errors):,} errors, "
            f"{plan.skipped_unsupported_lipsync:,} empty/unsupported LipSyncOthers.")


def _confirm_replace_all(self, plan: _ReplacePlan, find_text, replace_text) -> bool:
    if plan.dirty_open:
        dirty_list = "\n".join(f"  • {p}" for p in plan.dirty_open[:5])
        if len(plan.dirty_open) > 5:
            dirty_list += f"\n  … and {len(plan.dirty_open) - 5} more"
        ans = host.messagebox.askyesno(
            "Unsaved Changes in Open Files",
            f"{len(plan.dirty_open)} open document(s) have unsaved changes that would be overwritten by Replace All:\n\n"
            f"{dirty_list}\n\n"
            f"Proceed and overwrite these unsaved changes?",
            default=host.messagebox.NO,
            icon=host.messagebox.WARNING,
        )
        if not ans:
            self.lbl_status.config(text="Replace All cancelled: open documents have unsaved changes.")
            return False

    confirm_msg = (
        f"Find   {prescan.preview(find_text)}\nReplace with   {prescan.preview(replace_text)}\n\n"
        + _preview_summary(plan)
    )
    if plan.scan_errors:
        err_lines = "\n".join(f"  • {host.Path(p).name}: {err}" for p, err in plan.scan_errors[:5])
        if len(plan.scan_errors) > 5:
            err_lines += f"\n  ... and {len(plan.scan_errors) - 5} more (see log)"
        confirm_msg += (
            f"\n\nWarning: {len(plan.scan_errors)} file(s) failed scan/verification and will be skipped:\n"
            f"{err_lines}"
        )
    confirm_msg += plan.bundle_note
    if not plan.matching_files:
        host.messagebox.showinfo("Replace All — No matches", confirm_msg)
        return False
    confirm_msg += "\n\nWrite these changes to disk?"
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
    file_digests: Dict[str, Dict[str, Any]] = {}
    dirty_open_set = set(plan.dirty_open)

    for fpath in plan.matching_files:
        try:
            snap = plan.snapshots.get(fpath)
            if _snapshot(self, fpath) != snap:
                raise ValueError("Open document or locks changed after preview")
            expected = plan.fingerprints[fpath]
            if host.compute_file_fingerprint(fpath).sha256 != expected:
                if snap is not None:
                    self.open_documents[fpath]["stale_disk_diverged"] = True
                raise ValueError("File changed on disk after preview")
            if fpath.suffix.lower() in (".unity3d", ".asset"):
                bundle_env = None
                try:
                    doc, bundle_env, obj, _, _bkind = self._load_supported_bundle(fpath)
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
                        orig_bak_sha = host.compute_file_fingerprint(orig_bak_path).sha256
                        if orig_bak_sha != expected:
                            raise ValueError("Original bundle backup digest mismatch before write.")

                        self._save_bundle_for_doc(
                            bundle_env,
                            obj,
                            doc,
                            fpath,
                            backup_dir=None,
                            expected_source_sha256=expected,
                        )
                        _invalidate_search_cache_path(self, fpath)
                        after_sha = host.compute_file_fingerprint(fpath).sha256

                        try:
                            mod_bak_path = host.make_collision_resistant_backup_path(fpath, bak_dir, tag="mod")
                            host.shutil.copy2(fpath, mod_bak_path)
                            mod_bak_sha = host.compute_file_fingerprint(mod_bak_path).sha256
                            if mod_bak_sha != after_sha:
                                raise RuntimeError("Modified bundle backup digest mismatch after write.")
                        except Exception as backup_exc:
                            try:
                                self._restore_bundle_atomic(orig_bak_path, fpath)
                                _invalidate_search_cache_path(self, fpath)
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
                        file_digests[_canon_digest_key(fpath)] = {
                            "is_bundle": True,
                            "before_sha256": expected,
                            "after_sha256": after_sha,
                            "orig_backup_sha256": orig_bak_sha,
                            "mod_backup_sha256": mod_bak_sha,
                        }
                        replaced_files_count += 1
                finally:
                    if bundle_env is not None:
                        host.dispose_unity_env(bundle_env)
            else:
                raw_orig_bytes = fpath.read_bytes()
                live_orig_sha = host.hashlib.sha256(raw_orig_bytes).hexdigest()
                if live_orig_sha != expected:
                    if snap is not None and fpath in self.open_documents:
                        self.open_documents[fpath]["stale_disk_diverged"] = True
                    raise ValueError("Text changed on disk before replace")
                decoded = host.detect_encoding_and_decode(raw_orig_bytes)
                old_txt = decoded.text
                if old_txt.startswith("#!priconne-story"):
                    doc = host.StoryDocument.from_v2_text(old_txt)
                    changed = False
                    for index in range(len(doc.boxes)):
                        if snap and index in snap.locked:
                            continue
                        modified, _, _ = self._replace_box_preserving_segments(
                            doc, index, matcher, replace_text, is_regex=use_regex, ignore_ws=ignore_ws
                        )
                        changed |= modified
                    if not changed:
                        continue
                    new_txt = doc.to_v2_text()
                    if not self._guard_save_story_xu003(doc, fpath, serialized_v2_text=new_txt):
                        raise ValueError("XU003 blocked story replacement.")
                else:
                    new_txt, _ = self._apply_compiled_replacement(
                        old_txt, matcher, replace_text, is_regex=use_regex, ignore_ws=ignore_ws, count=0
                    )
                    if not self._guard_save_plain_text_xu003(new_txt, fpath):
                        raise ValueError("XU003 blocked text replacement.")
                if new_txt != old_txt:
                    bak_dir = self._get_backup_dir()
                    bak_path = host.make_collision_resistant_backup_path(fpath, bak_dir, tag="bak")
                    host.shutil.copy2(fpath, bak_path)
                    new_bytes = host.encode_with_metadata(
                        new_txt,
                        encoding=decoded.encoding,
                        has_bom=decoded.has_bom,
                        newline=decoded.newline,
                    )
                    after_sha = host.hashlib.sha256(new_bytes).hexdigest()
                    try:
                        host.write_atomic_utf8(
                            fpath,
                            new_txt,
                            encoding=decoded.encoding,
                            has_bom=decoded.has_bom,
                            newline=decoded.newline,
                            expected_source_sha256=expected,
                            verify_postimage=True,
                        )
                    except host.ExternalFileModifiedError:
                        if snap is not None and fpath in self.open_documents:
                            self.open_documents[fpath]["stale_disk_diverged"] = True
                        raise ValueError("Text changed on disk before write")
                    _invalidate_search_cache_path(self, fpath)
                    per_file_deltas.append((str(fpath), old_txt, new_txt))
                    file_digests[_canon_digest_key(fpath)] = {
                        "is_bundle": False,
                        "before_sha256": expected,
                        "after_sha256": after_sha,
                        "encoding": decoded.encoding,
                        "has_bom": decoded.has_bom,
                        "newline": decoded.newline,
                        "before_bytes": raw_orig_bytes,
                        "after_bytes": new_bytes,
                    }
                    replaced_files_count += 1
        except Exception as ex:
            replace_errors.append((str(fpath), str(ex)))
            if getattr(self, "logger", None):
                self.logger.error("Search", f"Failed replacing in {fpath}: {ex}")
    return _ReplaceResult(
        replaced_files_count, per_file_deltas, replace_errors, refresh_errors,
        cross_segment_skipped_count, pre_replace_snapshots, file_digests,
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
                    old_uids_set: set[int] = set()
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
                file_digests=dict(result.file_digests),
            )
        )

    if plan.active_k and any(host.Path(it[0]).resolve() == plan.active_k for it in result.per_file_deltas):
        self._update_views()
        self._dirty_state_changed()


def _summarize_replace_all(self, plan: _ReplacePlan, result: _ReplaceResult, find_text, replace_text) -> None:
    all_issues = plan.scan_errors + result.replace_errors + result.refresh_errors
    status_msg = f"Bulk Replace Complete: Updated {result.replaced_files_count} file(s)."
    summary_msg = (f"Updated {result.replaced_files_count} file(s) on disk.\n"
                   f"{prescan.preview(find_text)} → {prescan.preview(replace_text)}\n\n"
                   + _preview_summary(plan) + plan.bundle_note)
    if plan.cross_hits:
        status_msg += f" ({plan.cross_hits} cross-segment skipped)"
    if plan.skipped_movies:
        status_msg += f" ({plan.skipped_movies} movies skipped)"
    if plan.skipped_unsupported_lipsync > 0:
        status_msg += f" ({plan.skipped_unsupported_lipsync} dummy/empty LipSyncOthers skipped)"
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
            f"(issues={len(all_issues)}, cross_seg_skipped={plan.cross_hits})",
        )
    host.messagebox.showinfo("Replace All Complete", summary_msg)
