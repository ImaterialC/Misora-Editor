"""Document synchronization, saves, checkpoints and reloads."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Set, Tuple, Union

from ui.legacy_seam import legacy_host as legacy


def _get_backup_dir(self) -> legacy.Path:
    """Return user-configured backup folder, defaulting to SCRIPT_DIR / 'backups'."""
    if self.backup_folder:
        p = legacy.Path(self.backup_folder)
        p.mkdir(parents=True, exist_ok=True)
        return p
    default_bak = legacy.SCRIPT_DIR / "backups"
    default_bak.mkdir(parents=True, exist_ok=True)
    return default_bak


def _clear_hidden_box0_widgets(self) -> None:
    """Clear stale Box 0 widgets and move focus off them when Box 0 is hidden/inactive (T-15)."""
    self._clear_widget_owners("box0")
    if hasattr(self, "var_box0_title"):
        try:
            self.var_box0_title.set("")
        except Exception:
            pass
    if hasattr(self, "var_box0_subtitle"):
        try:
            self.var_box0_subtitle.set("")
        except Exception:
            pass
    txt_sum = getattr(self, "txt_box0_summary", None)
    if txt_sum is not None:
        try:
            if txt_sum.winfo_exists():
                txt_sum.delete("1.0", legacy.tk.END)
        except Exception:
            pass
    try:
        self._update_box0_char_counter()
    except Exception:
        pass
    box0_widgets = tuple(
        w for w in (
            getattr(self, "entry_box0_title", None),
            getattr(self, "entry_box0_subtitle", None),
            txt_sum,
        )
        if w is not None
    )
    if box0_widgets:
        try:
            focused = self.focus_get()
        except Exception:
            focused = None
        if focused in box0_widgets:
            target_w = None
            if not (getattr(self, "var_continuous_view", None) and self.var_continuous_view.get()):
                dlg_w = getattr(self, "txt_dialogue", None)
                try:
                    if dlg_w is not None and dlg_w.winfo_exists() and str(dlg_w.cget("state")) != "disabled":
                        target_w = dlg_w
                except Exception:
                    target_w = None
            try:
                if target_w is not None:
                    target_w.focus_set()
                else:
                    self.focus_set()
            except Exception:
                pass


def _expected_widget_owner(self, kind: str) -> Optional[Tuple[Any, Any, str]]:
    """Return canonical (doc_id, box_uid_or_marker, file_path) for the active target of `kind`."""
    fp_key = str(getattr(self, "current_file_path", None) or "")
    session = vars(self).get("subtitle_session")
    if session:
        if kind == "subtitle" and session.doc.rows:
            return (id(session.doc), session.doc.rows[session.index].uid, fp_key)
        return None
    doc = getattr(self, "current_doc", None)
    if kind == "box0":
        if doc is not None and doc.has_metadata() and getattr(self, "is_box0_active", False):
            return (id(doc), "BOX0", fp_key)
        return None
    if kind in ("dialogue", "quick_edit", "speaker"):
        if getattr(self, "is_box0_active", False):
            return None
        if doc is not None:
            boxes = getattr(doc, "boxes", None)
            idx = getattr(self, "current_box_idx", -1)
            if not boxes or not (0 <= idx < len(boxes)):
                return None
            return (id(doc), legacy._get_box_uid(boxes[idx]), fp_key)
        if kind == "dialogue" and fp_key:
            return (None, "PLAIN_TEXT", fp_key)
        return None
    return None


def _stamp_widget_owner(self, kind: str, owner: Optional[Tuple[Any, Any, str]]) -> None:
    """Record which document/box currently owns an editor widget's contents."""
    owners = getattr(self, "_widget_owners", None)
    if not isinstance(owners, dict):
        owners = {"dialogue": None, "box0": None, "quick_edit": None, "speaker": None}
        self._widget_owners = owners
    owners[kind] = owner


def _clear_widget_owners(self, *kinds: str) -> None:
    """Invalidate ownership markers for the given widget kinds (or all if omitted)."""
    owners = getattr(self, "_widget_owners", None)
    if not isinstance(owners, dict):
        owners = {"dialogue": None, "box0": None, "quick_edit": None, "speaker": None}
        self._widget_owners = owners
    for k in (kinds if kinds else ("dialogue", "box0", "quick_edit", "speaker", "subtitle")):
        owners[k] = None


def _widget_owner_matches(self, kind: str) -> bool:
    """Return True iff the widget's populated owner matches the active document/box."""
    owners = getattr(self, "_widget_owners", None)
    if not isinstance(owners, dict):
        return False
    expected = self._expected_widget_owner(kind)
    actual = owners.get(kind)
    if expected is None or actual is None:
        return False
    if actual == expected:
        return True
    # Same-document compatibility: if a caller updated current_box_idx directly and
    # explicitly edited txt_dialogue or txt_quick_edit (edit_modified() == True) on the
    # SAME document, permit the commit while still rejecting cross-file or unrendered widgets.
    if kind in ("dialogue", "quick_edit") and actual[0] == expected[0] and actual[2] == expected[2]:
        w = getattr(self, "txt_dialogue" if kind == "dialogue" else "txt_quick_edit", None)
        if w is not None:
            try:
                if w.winfo_exists() and bool(w.edit_modified()):
                    return True
            except Exception:
                pass
    return False


def _flush_active_widget(self) -> bool:
    """Explicitly resolve the active editor widget and commit any pending edits (S1/S3).

    Returns True if flushed cleanly or no active widget, False on commit failure.
    """
    if getattr(self, "current_file_path", None) is None:
        return True

    if vars(self).get("subtitle_session"):
        workspace = vars(self).get("_subtitle_workspace")
        return workspace is None or workspace.flush_pending_edits()

    self._flush_quick_edit_session()
    widget = None
    is_cont = bool(getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
    cards = getattr(self, "_card_widgets", {})

    if is_cont:
        if getattr(self, "current_doc", None) is None:
            candidate = getattr(self, "txt_continuous", None)
            if candidate is not None and candidate.winfo_exists():
                widget = candidate
        # Technique A txt_all_script is read-only; still flush entry_speaker below if focused
    else:
        if getattr(self, "is_box0_active", False):
            candidate = getattr(self, "txt_box0_summary", None)
            if candidate is not None and candidate.winfo_exists() and self._widget_owner_matches("box0"):
                widget = candidate
        else:
            candidate = getattr(self, "txt_dialogue", None)
            if candidate is not None and candidate.winfo_exists() and self._widget_owner_matches("dialogue"):
                widget = candidate

    if widget is not None:
        try:
            self._commit_widget_edit(widget)
        except Exception as e:
            self.logger.exception("Failed to flush pending edit:", e)
            legacy.messagebox.showerror("Edit Commit Error", f"Could not preserve the current edit:\n{e}")
            return False

    try:
        focused = self.focus_get() if hasattr(self, "focus_get") else None
        if focused == getattr(self, "entry_speaker", None) or self._is_widget_in_speaker_popup(focused):
            self._close_speaker_autocomplete()
            if self._widget_owner_matches("speaker"):
                self._commit_speaker_edit(source="flush")
    except Exception:
        pass
    return True


def _doc_checkpoint_content(doc: Any, plain_text: str = "") -> str:
    """Return deterministic checkpoint content string for StoryDocument, LipSyncOthersDocument, or plain text."""
    if doc is None:
        return plain_text
    if getattr(doc, "doc_kind", None) == "movie_subtitle":
        return doc.canonical_checkpoint_digest()
    if callable(getattr(doc, "to_checkpoint_text", None)):
        return doc.to_checkpoint_text()
    return doc.to_v2_text()


def _save_bundle_for_doc(
    self,
    env: Any,
    obj: Any,
    doc: Any,
    out_path: Union[str, legacy.Path],
    *,
    backup_dir: Optional[legacy.Path] = None,
    expected_source_sha256: Optional[str] = None,
) -> int:
    """Dispatch verified atomic bundle save by document kind."""
    if getattr(doc, "doc_kind", None) == "movie_subtitle":
        return legacy.save_bundle_subtitle(env, obj, doc, out_path, backup_dir=backup_dir,
                                    expected_source_sha256=expected_source_sha256)
    if self._is_lipsync_doc(doc):
        return legacy.save_bundle_lipsync(
            env,
            obj,
            doc,
            out_path,
            backup_dir=backup_dir,
            expected_source_sha256=expected_source_sha256,
        )
    return legacy.save_bundle_story(
        env,
        obj,
        doc,
        out_path,
        backup_dir=backup_dir,
        expected_source_sha256=expected_source_sha256,
    )


def _refresh_entry_source_fingerprint(
    self, entry: Optional[Dict[str, Any]], file_path: legacy.Path
) -> Optional[legacy.FileFingerprint]:
    """Refresh entry['source_fingerprint'] after bundle write/reload without failing save."""
    fp: Optional[legacy.FileFingerprint] = None
    try:
        p = legacy.Path(file_path)
        if p.is_file():
            fp = legacy.compute_file_fingerprint(p)
    except Exception as exc:
        if getattr(self, "logger", None):
            self.logger.warning(
                "File I/O",
                f"Could not refresh bundle fingerprint for '{file_path}': {exc}",
            )
        fp = None
    if isinstance(entry, dict):
        entry["source_fingerprint"] = fp
    return fp


def _get_artificial_box_registry_path(self) -> legacy.Path:
    """Return app-local SHA-256 artificial-box registry path alongside CONFIG_PATH."""
    return legacy.Path(legacy.CONFIG_PATH).parent / "misora_artificial_boxes.json"


def _get_file_sha256_safe(self, file_path: legacy.Path, entry: Optional[Dict[str, Any]] = None) -> str:
    """Reuse entry source_fingerprint SHA-256 when present, else compute safely."""
    if isinstance(entry, dict):
        fp_obj = entry.get("source_fingerprint")
        sha = getattr(fp_obj, "sha256", None)
        if isinstance(sha, str) and sha:
            return sha
    try:
        p = legacy.Path(file_path)
        if p.is_file():
            return legacy.compute_file_fingerprint(p).sha256
    except Exception:
        pass
    return ""


def _mark_document_dirty(self, file_path: Optional[Union[str, legacy.Path]]) -> None:
    """Flag-only dirty marker — ZERO Tk calls, ZERO dock/title rebuilds (Rule 13 / S2).

    Mutates only open_documents[path]["dirty"] and self.is_dirty.
    Safe to call from worker threads (BatchTranslateDialog.worker) provided ZERO Tk ops follow.
    """
    if not file_path:
        return
    p = legacy.Path(file_path).resolve()
    if p in self.open_documents:
        self.open_documents[p]["dirty"] = True
    if self.current_file_path and legacy.Path(self.current_file_path).resolve() == p:
        self.is_dirty = True


def _dirty_state_changed(self) -> None:
    """Pure UI synchronization: title *, Opened Files dock, undo/redo menu states (S2).

    Mirrors self.is_dirty from open_documents[path]["dirty"] when the active document is cached.
    When the active path is NOT in open_documents (e.g., test_34 synthetic tmp path), PRESERVES
    the current self.is_dirty value unchanged.
    Calls _refresh_opened_files_list() exactly once.
    NEVER derives dirty state from undo_journal.is_clean() — that was the cross-file clobber bug.
    """
    if self.current_file_path:
        p = legacy.Path(self.current_file_path).resolve()
        if p in self.open_documents:
            # Mirror from authoritative per-document entry
            self.is_dirty = bool(self.open_documents[p].get("dirty", False))
        # If NOT in open_documents: preserve self.is_dirty unchanged (do not reset to False)

    try:
        self.title(self._build_window_title())
    except Exception:
        pass

    self._refresh_opened_files_list()
    self._sync_edit_menu_states()


def _record_saved_checkpoint(self, file_path: Optional[Union[str, legacy.Path]],
                              doc: Optional[Any], plain_text: str = "") -> None:
    """Record saved-state fingerprint for a document (S2 / Rule 13).

    Story docs: SHA-256 of doc.to_v2_text(). Plain-text: SHA-256 of plain_text.
    Called at: open_file() fresh load, open_file() reload_from_disk=True, on_save() primary success.
    Never mutates dirty flags; purely stores a comparison baseline.
    """
    if not file_path:
        return
    key = str(legacy.Path(file_path).resolve())
    try:
        content = self._doc_checkpoint_content(doc, plain_text)
        self._saved_state_checkpoints[key] = legacy.hashlib.sha256(
            content.encode("utf-8", errors="replace")
        ).hexdigest()
    except Exception as exc:
        self._saved_state_checkpoints.pop(key, None)
        if getattr(self, "logger", None):
            self.logger.warning("Checkpoint", f"Failed recording saved checkpoint for '{key}': {exc}")

    baselines = vars(self).setdefault("_adv_baselines", {})
    baselines.pop(key, None)
    sources = vars(self).setdefault("_adv_saved_sources", {})
    sources.pop(key, None)
    effective = vars(self).setdefault("_adv_saved_effective", {})
    effective.pop(key, None)
    if key in self._saved_state_checkpoints and isinstance(doc, legacy.StoryDocument):
        try:
            baselines[key], sources[key], effective[key] = (
                legacy.adv_edits.snapshot(doc), legacy.adv_edits.saved_sources(doc),
                legacy.adv_edits.saved_box_effective_values(doc))
            doc._adv_outstanding = False
        except Exception as exc:
            self.logger.warning("ADV", f"Saved comparison unavailable: {exc}")
        try:
            if doc is vars(self).get("current_doc") and vars(self).get("adv_inspector"):
                self.adv_inspector.cancel_edit()
                self._update_char_overflow_indicator()
        except Exception as exc:
            self.logger.warning("ADV", f"Saved marker refresh failed: {exc}")


def _track_modified_box_uid(self, box_or_index: Any) -> None:
    """Keep stable box UIDs aligned with modified indices before XUAT resync."""
    box = box_or_index
    if isinstance(box_or_index, int):
        doc = getattr(self, "current_doc", None)
        if doc is None or not (0 <= box_or_index < len(getattr(doc, "boxes", []) or [])):
            return
        box = doc.boxes[box_or_index]
    b_uid = legacy._get_box_uid(box)
    if b_uid is not None:
        if not hasattr(self, "_modified_box_uids"):
            self._modified_box_uids = set()
        self._modified_box_uids.add(b_uid)


def _sync_modified_uids_from_indices(self) -> None:
    """Lift valid _modified_boxes indices into _modified_box_uids before structural AST mutations."""
    if not hasattr(self, "_modified_box_uids"):
        self._modified_box_uids = set()
    if not self.current_doc or not getattr(self.current_doc, "boxes", None):
        return
    for idx in getattr(self, "_modified_boxes", set()):
        if 0 <= idx < len(self.current_doc.boxes):
            b_uid = legacy._get_box_uid(self.current_doc.boxes[idx])
            if b_uid is not None:
                self._modified_box_uids.add(b_uid)


def _clearable_xuat_sets(result: legacy.BatchSyncResult, meta: Dict[str, Any], extra_uids: Optional[Set[int]] = None) -> Tuple[Set[int], Set[int], Set[str]]:
    """Map BatchSyncResult token outcomes back to clearable UIDs, indices, and retained failed tokens."""
    clearable_tokens = result.succeeded_tokens | result.unmatched_tokens
    failed_tokens = (
        result.conflict_skipped_tokens
        | result.freshness_failed_tokens
        | result.io_failed_tokens
    )
    clearable_uids: Set[int] = {
        uid for tok, uid in meta["token_to_uid"].items()
        if uid is not None and tok in clearable_tokens
    } | set(meta["ineligible_uids"]) | (set(extra_uids) if extra_uids else set())

    clearable_indices: Set[int] = set(meta["ineligible_indices"])
    for tok in clearable_tokens:
        clearable_indices.update(meta["token_to_indices"].get(tok, ()))
    for uid, idxs in meta["uid_to_indices"].items():
        if uid in clearable_uids:
            clearable_indices.update(idxs)
    return clearable_uids, clearable_indices, failed_tokens


def _sync_modified_boxes_to_xuat(
    self,
    doc: Any,
    boxes_or_indices: Iterable[Any],
    orig_jp_map: Dict[int, str],
    backup_dir: Optional[legacy.Path] = None,
) -> Tuple[legacy.BatchSyncResult, Dict[str, Any]]:
    """
    Synchronize modified boxes to XUAT dictionaries in a single bounded pass (S11b2 / Q-02b)
    with immutable JP keys, strict Translation\\en\\Text alignment, single batched conflict gate,
    pre-write freshness check, and granular outcome reporting.
    """
    targets, meta = self._build_xuat_batch_targets(doc, boxes_or_indices, orig_jp_map)
    ineligible_count = int(meta.get("ineligible_box_count", 0) or 0)
    if not self.var_sync_xuat.get() or not self.xuat_search_roots or not doc or not getattr(doc, "boxes", None):
        return legacy.BatchSyncResult(), meta
    if not targets:
        if ineligible_count > 0:
            self.logger.info(
                "XUAT Sync",
                f"Synced 0/0 box(es) across 0 XUAT file(s) in 0.000s (scanned 0 files, 0 lines); "
                f"skipped {ineligible_count} ineligible box(es) without JP key",
            )
        return legacy.BatchSyncResult(), meta

    def _prompt_c1_batch(conflicts: List[legacy.BatchConflictItem]) -> bool:
        if len(conflicts) == 1:
            c = conflicts[0]
            files_str = ", ".join(c.matched_files)
            prompt_msg = (
                f"Conflicting translations found in XUAT dictionaries for:\n"
                f"'{c.jp_key}'\n\n"
                f"Conflicting file(s): {files_str}\n\n"
                f"Do you want to overwrite all occurrences with:\n"
                f"'{c.new_english}'?"
            )
        else:
            preview_lines = [
                f"- '{c.jp_key}' ({', '.join(c.matched_files)})"
                for c in conflicts[:8]
            ]
            if len(conflicts) > 8:
                preview_lines.append(f"...and {len(conflicts) - 8} more key(s)")
            prompt_msg = (
                f"Conflicting translations found in XUAT dictionaries for {len(conflicts)} keys:\n"
                + "\n".join(preview_lines)
                + "\n\nDo you want to overwrite all conflicting occurrences with the new translations?"
            )
        return bool(legacy.messagebox.askyesno("XUAT Translation Conflict", prompt_msg))

    if self._is_glossary_armed():
        preflight_items = [
            (
                f"Box #{t.box_index + 1}" if t.box_index >= 0 else t.target_token,
                t.new_english,
                legacy.escape_xuat_value(t.new_english),
            )
            for t in targets
        ]
        xu_findings = legacy.scan_xuat_batch_targets_xu003(preflight_items)
        if xu_findings:
            summary = legacy.format_xu003_summary(xu_findings)
            logger = legacy._safe_host_attr(self, "logger", None)
            if logger is not None:
                logger.warning(
                    "XUAT Sync",
                    f"Aborted secondary XUAT batch due to armed XU003 placeholder leak(s):\n{summary}",
                )
            set_status_fn = legacy._safe_host_attr(self, "set_status", None)
            if callable(set_status_fn):
                set_status_fn(
                    "Primary Save ok; XUAT Sync aborted due to leaked [[G_...]] placeholder token.",
                    is_error=True,
                )
            aborted = legacy.BatchSyncResult(
                io_failed_tokens={t.target_token for t in targets},
            )
            return aborted, meta

    result = self.sync_manager.batch_sync(
        targets=targets,
        search_roots=self.xuat_search_roots,
        backup=True,
        backup_dir=backup_dir,
        conflict_callback=_prompt_c1_batch,
        is_excluded_fn=legacy._is_excluded_xuat_file,
        resolve_roots_fn=legacy.resolve_xuat_text_roots,
        backup_path_fn=legacy.make_collision_resistant_backup_path,
    )

    if result.c3_conflict_keys:
        self.logger.warning(
            "XUAT Sync",
            f"Skipped C3 (Same-JP/Different-EN) conflict key(s) and retained boxes for retry: {', '.join(result.c3_conflict_keys)}",
        )
    if result.c1_declined_keys:
        self.logger.warning(
            "XUAT Sync",
            f"Skipped declined C1 conflict key(s) and retained boxes for retry: {', '.join(result.c1_declined_keys)}",
        )
    if result.freshness_aborted_files:
        self.logger.warning(
            "XUAT Sync",
            f"Aborted Stage 4 freshness-modified XUAT file(s) and retained boxes for retry: {', '.join(result.freshness_aborted_files)}",
        )
    if result.io_failed_files:
        self.logger.warning(
            "XUAT Sync",
            f"Failed atomic write on XUAT file(s) and retained boxes for retry: {', '.join(result.io_failed_files)}",
        )

    ineligible_suffix = f"; skipped {ineligible_count} ineligible box(es) without JP key" if ineligible_count > 0 else ""
    self.logger.info(
        "XUAT Sync",
        f"Synced {len(result.succeeded_tokens)}/{len(targets)} box(es) across {len(result.synced_files)} XUAT file(s) "
        f"in {result.elapsed_seconds:.3f}s (scanned {result.files_scanned} files, {result.total_lines_scanned} lines){ineligible_suffix}",
    )
    return result, meta


def _sync_active_doc_from_widgets(self) -> None:
    """Commit active box0/speaker/dialogue widget edits into current_doc before save/inject."""
    if not getattr(self, "current_doc", None):
        return
    if getattr(self, "is_box0_active", False):
        self._on_box0_metadata_edited()
        return
    if not 0 <= self.current_box_idx < len(self.current_doc.boxes):
        return
    if not self.var_preview_compiled.get():
        if self.var_continuous_view.get():
            self._sync_continuous_box_from_widget()
        elif (vars(self).get("_widget_owners") and self._widget_owner_matches("dialogue")
              and self.txt_dialogue.get("1.0", "end-1c") != self.current_doc.boxes[self.current_box_idx].clean_text):
            if not self._on_dialogue_edited():
                raise ValueError("Could not commit the active dialogue before saving.")

    # Use the speaker transaction so a merge retains its full records undo.
    if (getattr(self.current_doc, "supports_speaker_edit", True)
            and vars(self).get("_widget_owners") and self._widget_owner_matches("speaker")):
        box = self.current_doc.boxes[self.current_box_idx]
        if legacy.PLAYER_PLACEHOLDER_RE.sub("{0}", self.speaker_var.get()) != box.speaker:
            if not self._commit_speaker_edit(source="flush"):
                raise ValueError("Could not commit the active speaker before saving.")


def on_save(self) -> bool:
    """Repack and save the active file in-place, with optional XUAT dictionary sync.

    Returns True on successful primary save, False on failure or no active file (S2).
    Secondary XUAT failure logs a warning, retains _modified_boxes, and returns True.
    """
    if not self.current_file_path:
        legacy.messagebox.showinfo("Nothing to Save", "No active file is open.")
        return False

    if vars(self).get("subtitle_session"):
        return self._save_document_entry(self.current_file_path)
    self._flush_quick_edit_session()
    cur_p = legacy.Path(self.current_file_path).resolve()
    matched_k = self._find_open_doc_key(cur_p)
    doc_key = matched_k if matched_k is not None else cur_p
    active_entry = self.open_documents.get(doc_key)
    return _persist_document_core(self, cur_p, doc_key, active_entry, active=True, from_widgets=True)


def _save_active_document_state(self) -> None:
    """Save mutable UI/view state for active document into open_documents cache (S06 / BUG-12)."""
    if not self.current_file_path:
        return
    cur_p = legacy.Path(self.current_file_path).resolve()
    if cur_p not in self.open_documents:
        return

    if not hasattr(self, "_modified_box_uids"):
        self._modified_box_uids = set()
    if not hasattr(self, "_locked_box_uids"):
        self._locked_box_uids = set()

    if self.current_doc and self.current_doc.boxes:
        for idx in getattr(self, "_modified_boxes", set()):
            if 0 <= idx < len(self.current_doc.boxes):
                b_uid = legacy._get_box_uid(self.current_doc.boxes[idx])
                if b_uid is not None:
                    self._modified_box_uids.add(b_uid)
        for idx in getattr(self, "_locked_boxes", set()):
            if 0 <= idx < len(self.current_doc.boxes):
                b_uid = legacy._get_box_uid(self.current_doc.boxes[idx])
                if b_uid is not None:
                    self._locked_box_uids.add(b_uid)

    entry = self.open_documents[cur_p]
    entry["current_box_idx"] = getattr(self, "current_box_idx", 0)
    entry["is_box0_active"] = getattr(self, "is_box0_active", False)
    entry["selected_boxes"] = set(getattr(self, "_selected_boxes", set()))
    entry["locked_box_uids"] = set(getattr(self, "_locked_box_uids", set()))
    entry["modified_box_uids"] = set(getattr(self, "_modified_box_uids", set()))
    if hasattr(self, "_original_jp_by_uid"):
        entry["original_jp_by_uid"] = dict(self._original_jp_by_uid)
    meta_key = self._norm_meta_path_key(cur_p)
    if meta_key and "original_metadata" not in entry and meta_key in getattr(self, "_original_metadata_by_path", {}):
        entry["original_metadata"] = dict(self._original_metadata_by_path[meta_key])
    if not self.current_doc:
        entry["plain_text"] = getattr(self, "_plain_text_content", "")
    entry["dirty"] = getattr(self, "is_dirty", False)


def _save_document_entry(self, path: Union[str, legacy.Path]) -> bool:
    """Save an open document entry to disk without switching active UI context (S06 / BUG-12)."""
    cur_p = legacy.Path(path).resolve()
    active = cur_p == (legacy.Path(self.current_file_path).resolve() if self.current_file_path else None)
    if active:
        if not vars(self).get("subtitle_session"):
            return self.on_save()
        if not self._flush_active_widget():
            return False

    matched_k = self._find_open_doc_key(cur_p)
    if matched_k is None or matched_k not in self.open_documents:
        self.logger.warning("File I/O", f"Cannot save non-open document: {cur_p}")
        return False

    entry = self.open_documents[matched_k]
    return _persist_document_core(self, cur_p, matched_k, entry, active=active, from_widgets=False)


def _persist_document_core(
    self, cur_p: legacy.Path, doc_key, entry, *, active: bool, from_widgets: bool
) -> bool:
    """Save one document. Active subtitles use the cached entry after their widget flush."""
    proceed, restore_stale = self._handle_stale_disk_diverged_before_save(
        cur_p, entry, is_active=active
    )
    if not proceed:
        return False

    expected_sha = None
    bundle = self.is_bundle_file if from_widgets else entry.get("is_bundle", False)
    if bundle and not restore_stale:
        proceed, expected_sha = self._check_external_bundle_conflict_before_save(
            cur_p, entry, is_active=active
        )
        if not proceed:
            return False

    def refuse_save() -> bool:
        if restore_stale and isinstance(entry, dict):
            entry["stale_disk_diverged"] = True
        return False

    # Keep cached-entry setup outside the save exception handler as before.
    if not from_widgets:
        backup_dir = self._get_backup_dir()
        pending_uids = set(entry.get("modified_box_uids", set()))

    try:
        # Cached bundles retain their own Unity objects across an overwrite prompt.
        env = obj = sub = None
        if from_widgets:
            backup_dir = self._get_backup_dir()
            plain = not self.is_bundle_file and not self.current_doc
            if plain:
                content = _active_plain_text(self)
                bundle = False
                doc = None
            else:
                self._sync_active_doc_from_widgets()
                baseline = vars(self).get("_adv_baselines", {}).get(str(legacy.Path(cur_p).resolve()))
                native_only = bool(baseline and isinstance(self.current_doc, legacy.StoryDocument)
                                   and legacy.adv_edits.command_only(baseline, legacy.adv_edits.snapshot(self.current_doc)))
                uncertain = not baseline and getattr(self.current_doc, "_adv_outstanding", False) is True
                pending_uids = set(vars(self).get("_modified_box_uids", ()))
                bundle = self.is_bundle_file
                doc = self.current_doc
        else:
            bundle = entry.get("is_bundle", False)
            if bundle:
                env = entry.get("env")
                obj = entry.get("obj")
                sub = entry.get("subtitle")
                doc = sub.doc if sub else entry.get("doc")
                if not doc:
                    return refuse_save()
                plain = False
            else:
                doc = entry.get("doc")
                plain = doc is None
                if plain:
                    content = entry.get("plain_text", "")

        if plain:
            if not self._guard_save_plain_text_xu003(content, cur_p):
                return refuse_save()
        elif bundle:
            if not self._guard_save_story_xu003(doc, cur_p):
                return refuse_save()
        else:
            content = doc.to_v2_text()
            if not self._guard_save_story_xu003(doc, cur_p, serialized_v2_text=content):
                return refuse_save()

        target = self.current_file_path if from_widgets else cur_p
        # All formats must clear XU003 before a backup or primary write.
        if target.is_file() and backup_dir:
            bak_path = legacy.make_collision_resistant_backup_path(target, backup_dir, tag="bak")
            legacy.shutil.copy2(target, bak_path)

        saved_fp = None
        if bundle:
            def write_bundle(expected):
                # An overwrite prompt can re-enter Tk. Re-read the live objects for the retry.
                return self._save_bundle_for_doc(
                    self.current_unity_env if from_widgets else env,
                    self.current_text_obj if from_widgets else obj,
                    self.current_doc if from_widgets else doc,
                    self.current_file_path if from_widgets else cur_p,
                    backup_dir=None,
                    expected_source_sha256=expected,
                )

            try:
                written_size = write_bundle(expected_sha)
            except legacy.ExternalBundleModifiedError:
                if not self._prompt_external_bundle_conflict(
                    cur_p, entry, is_active=active, is_missing=not cur_p.is_file()
                ):
                    return refuse_save()
                if not self._guard_save_story_xu003(self.current_doc if from_widgets else doc, cur_p):
                    return refuse_save()
                written_size = write_bundle(None)
            saved_fp = self._refresh_entry_source_fingerprint(entry, cur_p)
        else:
            metadata = self.open_documents.get(doc_key, {}) if from_widgets else entry
            encoding = metadata.get("encoding", "utf-8")
            has_bom = bool(metadata.get("has_bom", False))
            newline = metadata.get("newline", None)
            writer = legacy.write_atomic_utf8 if from_widgets and not plain else legacy.write_atomic_encoded
            writer(
                self.current_file_path if from_widgets else cur_p, content,
                encoding=encoding, has_bom=has_bom, newline=newline,
            )

        if not plain:
            _save_box_registry(
                self, cur_p, entry, self.current_doc if from_widgets else doc, bool(bundle), saved_fp
            )

        # A live text save updates the current cache entry, which may have been replaced.
        if not from_widgets or (bundle and isinstance(entry, dict)):
            entry["dirty"] = False
        elif doc_key in self.open_documents:
            self.open_documents[doc_key]["dirty"] = False
            if plain:
                self.open_documents[doc_key]["plain_text"] = content
        if from_widgets:
            self.is_dirty = False
            target = self.current_file_path
            if not plain:
                doc = self.current_doc
        self._record_saved_checkpoint(target, doc, content if plain else "")
        self.undo_journal.mark_saved(str(self.current_file_path if from_widgets else cur_p))

        if from_widgets:
            self._dirty_state_changed()
            if bundle:
                self.lbl_status.config(text=f"[SAVED & PATCHED] {self.current_file_path.name} ({written_size / 1024:.1f} KB) in-place successfully!")
                self.logger.info("File I/O", f"Patched bundle '{self.current_file_path}' ({written_size} bytes)")
            elif plain:
                self.lbl_status.config(text=f"[SAVED] {self.current_file_path.name} saved successfully!")
                self.logger.info("File I/O", f"Saved plain text file '{self.current_file_path}' (backup in {backup_dir.name if backup_dir else 'none'})")
                return True
            else:
                self.lbl_status.config(text=f"[SAVED] {self.current_file_path.name} saved successfully!")
                self.logger.info("File I/O", f"Saved v2 script '{self.current_file_path}'")
            _sync_active_xuat(self, doc_key, entry, backup_dir, pending_uids, native_only, uncertain)
        else:
            if bundle:
                self.logger.info("File I/O", f"Saved bundle '{cur_p}' ({written_size} bytes)")
                if sub:
                    sub.mark_saved()
                    self._dirty_state_changed()
                    if active:
                        self.set_status(f"Repacked {cur_p.name} · {len(doc.rows)} subtitle cues")
                    return True
            elif plain:
                self.logger.info("File I/O", f"Saved inactive plain text file '{cur_p}'")
            else:
                self.logger.info("File I/O", f"Saved inactive v2 script '{cur_p}'")
            _sync_entry_xuat(self, cur_p, entry, backup_dir, pending_uids)
        return True
    except Exception as exc:
        refuse_save()
        if from_widgets:
            self.logger.exception(f"Save/Patch failed for '{self.current_file_path}':", exc)
            legacy.messagebox.showerror("Save Failed", f"Failed to repack or save:\n{exc}")
        else:
            self.logger.exception(f"Failed saving document entry '{cur_p}':", exc)
            if active:
                legacy.messagebox.showerror("Subtitle save failed", str(exc), parent=self)
        return False


def _active_plain_text(self) -> str:
    if not getattr(self, "var_preview_compiled", None) or not self.var_preview_compiled.get():
        content = self.txt_continuous.get("1.0", "end-1c") if self.var_continuous_view.get() else self.txt_dialogue.get("1.0", "end-1c")
        self._plain_text_content = content
    else:
        content = self._plain_text_content
    return content


def _save_box_registry(self, cur_p, entry, doc, bundle, saved_fp) -> None:
    if not isinstance(doc, legacy.StoryDocument):
        return
    if bundle:
        saved_sha = getattr(saved_fp, "sha256", "") if saved_fp is not None else ""
        if not saved_sha:
            saved_sha = self._get_file_sha256_safe(cur_p, entry)
    else:
        saved_sha = self._get_file_sha256_safe(cur_p)
    if saved_sha:
        try:
            legacy.save_artificial_box_registry_entry(
                self._get_artificial_box_registry_path(), saved_sha, doc,
                source_path=str(cur_p), is_bundle=bundle,
            )
        except Exception as reg_exc:
            if getattr(self, "logger", None):
                self.logger.warning(
                    "PA-04",
                    f"Reopen recovery unverified. Could not save artificial-box registry for '{cur_p.name}': {reg_exc}",
                )


def _sync_active_xuat(self, doc_key, active_entry, backup_dir, pending_uids, native_only, uncertain) -> None:
    # The active UID set includes retained retries. Undo may have cleared cached entries.
    if active_entry is not None:
        active_entry["modified_box_uids"] = pending_uids.copy()
    if ((native_only or uncertain) and not self._modified_boxes and not pending_uids
            and self.var_sync_xuat.get() and self.xuat_search_roots):
        if uncertain:
            self.logger.warning("ADV", "Saved comparison unavailable. Withholding speculative XUAT sync.")
    elif self.var_sync_xuat.get() and self.xuat_search_roots:
        if uncertain:
            self.logger.warning("ADV", "Saved comparison unavailable; syncing only explicitly modified boxes.")
        try:
            if self.current_doc and getattr(self.current_doc, "boxes", None) and getattr(self, "_original_jp_by_uid", None) is None:
                self._original_jp_by_uid = {
                    legacy._get_box_uid(b): b.clean_text
                    for i, b in enumerate(self.current_doc.boxes)
                    if legacy._get_box_uid(b) is not None and not legacy.is_artificial_box(self.current_doc, i)
                }
                for b_uid, jp in self._original_jp_by_uid.items():
                    self.sync_manager.register_jp_key(b_uid, jp)

            if self._modified_boxes or pending_uids:
                by_uid = {}
                for i, box in enumerate(self.current_doc.boxes):
                    by_uid.setdefault(legacy._get_box_uid(box), []).append(i)
                pending = set(self._modified_boxes)
                for uid in pending_uids:
                    indices = by_uid.get(uid, ())
                    if len(indices) == 1:
                        pending.add(indices[0])
                    else:
                        self.logger.warning("XUAT Sync", f"Retained unresolved retry UID {uid}")
                boxes_to_sync = sorted(pending)
            elif (
                self.current_doc
                and getattr(self.current_doc, "boxes", None)
                and not getattr(self, "is_box0_active", False)
                and 0 <= self.current_box_idx < len(self.current_doc.boxes)
            ):
                boxes_to_sync = [self.current_box_idx]
            else:
                boxes_to_sync = []
            result, meta = self._sync_modified_boxes_to_xuat(
                doc=self.current_doc,
                boxes_or_indices=boxes_to_sync,
                orig_jp_map=getattr(self, "_original_jp_by_uid", {}),
                backup_dir=backup_dir,
            )
            if result.synced_files:
                files_str = ", ".join(sorted(result.synced_files))
                self.lbl_status.config(text=self.lbl_status.cget("text") + f" | Synced XUAT file(s): {files_str}")
                self.logger.info("XUAT Sync", f"Synced XUAT file(s): {files_str}")

            clearable_uids, clearable_indices, failed_tokens = self._clearable_xuat_sets(result, meta)
            if failed_tokens:
                self.lbl_status.config(text=self.lbl_status.cget("text") + f" | (XUAT retained {len(failed_tokens)} box(es))")
            ineligible_count = int(meta.get("ineligible_box_count", 0) or 0)
            lbl = getattr(self, "lbl_status", None)
            if ineligible_count > 0 and lbl is not None and (not hasattr(lbl, "winfo_exists") or lbl.winfo_exists()):
                lbl.config(
                    text=lbl.cget("text") + f" | (XUAT skipped {ineligible_count} box(es) without JP key)"
                )

            self._modified_boxes -= clearable_indices
            if hasattr(self, "_modified_box_uids"):
                self._modified_box_uids -= clearable_uids
            if doc_key in self.open_documents:
                cached_uids = self.open_documents[doc_key].get("modified_box_uids", set())
                self.open_documents[doc_key]["modified_box_uids"] = cached_uids - clearable_uids
        except Exception as xuat_err:
            self.logger.warning("XUAT Sync", f"Secondary XUAT sync failed (primary save succeeded): {xuat_err}")
            self.lbl_status.config(text=self.lbl_status.cget("text") + f" | (XUAT sync failed: {xuat_err})")
    else:
        self._modified_boxes.clear()
        if hasattr(self, "_modified_box_uids"):
            self._modified_box_uids.clear()
        if doc_key in self.open_documents:
            self.open_documents[doc_key]["modified_box_uids"] = set()


def _sync_entry_xuat(self, cur_p, entry, backup_dir, modified_uids) -> None:
    if self.var_sync_xuat.get() and self.xuat_search_roots and entry.get("doc") and modified_uids:
        doc = entry.get("doc")
        orig_by_uid = entry.get("original_jp_by_uid", {})
        try:
            boxes_to_sync = [b for b in doc.boxes if legacy._get_box_uid(b) in modified_uids]
            found_uids = {legacy._get_box_uid(b) for b in boxes_to_sync if legacy._get_box_uid(b) is not None}
            orphan_uids = modified_uids - found_uids
            result, meta = self._sync_modified_boxes_to_xuat(
                doc=doc,
                boxes_or_indices=boxes_to_sync,
                orig_jp_map=orig_by_uid,
                backup_dir=backup_dir,
            )
            if orphan_uids:
                self.logger.info(
                    "XUAT Sync",
                    f"Cleared {len(orphan_uids)} orphan modified box UID(s) for '{cur_p.name}' without active status mutation.",
                )
            clearable_uids, _clear_idx, _failed = self._clearable_xuat_sets(result, meta, extra_uids=orphan_uids)
            entry["modified_box_uids"] = modified_uids - clearable_uids
        except Exception as e:
            entry["modified_box_uids"] = modified_uids
            self.logger.warning("XUAT Sync", f"Secondary XUAT sync failed for inactive doc: {e}")
    else:
        entry["modified_box_uids"] = set()

    self._refresh_opened_files_list()


def _has_pending_reload_edits(self) -> bool:
    """Read live editors without committing, closing sessions or touching undo on Cancel."""
    state = vars(self)
    doc = state.get("current_doc")
    if doc is not None and state.get("_raw_edit_mode"):
        if self.txt_raw.get("1.0", "end-1c") != doc.to_v2_text():
            return True
    quick = state.get("_qe_session")
    if quick and quick.get("doc") is doc and quick.get("dirty"):
        return True
    if not state.get("_widget_owners"):
        return False

    session = state.get("subtitle_session")
    if session:
        workspace = state.get("_subtitle_workspace")
        if not workspace or workspace.session is not session or not self._widget_owner_matches("subtitle"):
            return False
        row = workspace.row
        if not row:
            return False
        if workspace.text.get("1.0", "end-1c") != row.text:
            return True
        if session.timing_unlocked:
            from ui.subtitle_editor import _time
            return (workspace.start.get(), workspace.end.get()) != (_time(row.start_time), _time(row.end_time))
        return False

    if self._widget_owner_matches("box0"):
        meta = doc.get_metadata()
        return (self.var_box0_title.get() != meta.get("title", "")
                or self.var_box0_subtitle.get() != meta.get("subtitle", "")
                or self.txt_box0_summary.get("1.0", "end-1c") != meta.get("summary", ""))
    if doc is None:
        if not self._widget_owner_matches("dialogue") or self.var_preview_compiled.get():
            return False
        widget = self.txt_continuous if self.var_continuous_view.get() else self.txt_dialogue
        return widget.get("1.0", "end-1c") != self._plain_text_content
    if not 0 <= self.current_box_idx < len(doc.boxes):
        return False
    box = doc.boxes[self.current_box_idx]
    if (getattr(doc, "supports_speaker_edit", True) and self._widget_owner_matches("speaker")
            and self.speaker_var.get() != box.speaker):
        return True
    if (not state.get("_qe_stale") and self._widget_owner_matches("quick_edit")
            and self.txt_quick_edit.get("1.0", "end-1c") != box.clean_text):
        return True
    return (self._widget_owner_matches("dialogue") and not self.var_preview_compiled.get()
            and not self.var_continuous_view.get()
            and self.txt_dialogue.get("1.0", "end-1c") != box.clean_text)


def on_reload(self) -> None:
    path = self.current_file_path
    if not path:
        return
    state = vars(self)
    docs = state.get("open_documents", {})
    key = self._find_open_doc_key(path) if docs else None
    entry = docs.get(key) or docs.get(str(key)) or docs.get(path) or {}
    dirty = bool(state.get("is_dirty", False)) or bool(entry.get("dirty", False))
    try:
        dirty = dirty or self._has_pending_reload_edits()
    except legacy.tk.TclError:
        dirty = True  # An inaccessible editor cannot be assumed clean.
    if dirty and not legacy.messagebox.askyesno(
        "Reload from Disk", "You have unsaved changes. Discard unsaved changes and reload from disk?",
        parent=self,
    ):
        return
    self.open_file(path, reload_from_disk=True)


def _restore_bundle_atomic(src_bak_path: Union[str, legacy.Path], dst_path: legacy.Path) -> None:
    """Atomically restore a binary bundle file from a backup snapshot (S9b)."""
    src_p = legacy.Path(src_bak_path)
    if not src_p.is_file():
        raise FileNotFoundError(f"Bundle backup file not found: {src_p}")
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dst_path.with_name(f"{dst_path.name}.{legacy.os.getpid()}_{legacy.time.time_ns()}.tmp")
    legacy.shutil.copy2(src_p, tmp_path)
    retries = 5
    for attempt in range(retries):
        try:
            legacy.os.replace(tmp_path, dst_path)
            break
        except PermissionError:
            if attempt == retries - 1:
                if tmp_path.exists():
                    try:
                        tmp_path.unlink()
                    except Exception:
                        pass
                raise
            legacy.time.sleep(0.05 * (attempt + 1))
        except Exception:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except Exception:
                    pass
            raise


def _sync_open_bundle_after_disk_restore(
    self, open_k: legacy.Path, fp: legacy.Path, active_k: Optional[legacy.Path]
) -> Tuple[bool, bool]:
    """Reload open bundle entry after disk restore; set stale_disk_diverged on failure (MAP-012/013, DEC-21)."""
    entry = self.open_documents[open_k]
    try:
        b_doc, b_env, b_obj, _, _bkind = self._load_supported_bundle(fp)
        new_fp = self._extract_or_compute_bundle_fingerprint(b_doc, fp)
        old_doc = entry.get("doc")
        old_env = entry.get("env")
        old_jp_map = entry.get("original_jp_by_uid", {})
        old_jp_uids = old_jp_map.keys() if isinstance(old_jp_map, dict) else ()
        old_locked = set(entry.get("locked_box_uids", set()) or ())
        if old_doc is not None and hasattr(self, "_snapshot_and_remap_doc_metadata"):
            old_boxes = getattr(old_doc, "boxes", None) or []
            new_boxes = getattr(b_doc, "boxes", None) or []
            allow_mismatch = (not old_locked) and (len(old_boxes) != len(new_boxes))
            remap_ok, new_locked_uids, new_jp_by_uid, _, remap_err = self._snapshot_and_remap_doc_metadata(
                old_doc,
                entry,
                b_doc,
                expected_doc=b_doc,
                allow_unlocked_mismatch=allow_mismatch,
            )
            if not remap_ok:
                raise RuntimeError(f"Metadata remap verification failed: {remap_err}")
        else:
            new_locked_uids = set(old_locked)
            new_jp_by_uid = (
                {legacy._get_box_uid(b): b.clean_text for b in b_doc.boxes if legacy._get_box_uid(b) is not None}
                if b_doc and b_doc.boxes
                else {}
            )
        if hasattr(self, "_prune_document_caches"):
            self._prune_document_caches(open_k, old_doc, extra_uids=old_jp_uids)
        if old_env is not None and old_env is not b_env:
            legacy.dispose_unity_env(old_env)
        if hasattr(self, "sync_manager") and self.sync_manager is not None:
            for b_uid, jp_txt in new_jp_by_uid.items():
                self.sync_manager.register_jp_key(b_uid, jp_txt)
        entry["doc"] = b_doc
        entry["env"] = b_env
        entry["obj"] = b_obj
        entry["dirty"] = False
        entry["stale_disk_diverged"] = False
        self._invalidate_glossary_lifetime(entry.get("glossary_lifetime_id"))
        entry["glossary_lifetime_id"] = self._new_doc_lifetime_id()
        entry["source_fingerprint"] = new_fp
        entry["boxes_count"] = len(b_doc.boxes)
        entry["locked_box_uids"] = set(new_locked_uids)
        entry["original_jp_by_uid"] = dict(new_jp_by_uid)
        entry["modified_box_uids"] = set()
        if b_doc.boxes:
            entry["current_box_idx"] = max(0, min(int(entry.get("current_box_idx", 0)), len(b_doc.boxes) - 1))
        else:
            entry["current_box_idx"] = 0
            entry["is_box0_active"] = False
        self._record_saved_checkpoint(open_k, b_doc)
        is_active = active_k is not None and self._norm_meta_path_key(open_k) == self._norm_meta_path_key(active_k)
        if is_active:
            self._active_doc_lifetime_id = str(entry.get("glossary_lifetime_id") or "")
            self.current_doc = b_doc
            self.current_unity_env = b_env
            self.current_text_obj = b_obj
            self.is_bundle_file = True
            self._plain_text_content = ""
            self.is_dirty = False
            self._locked_box_uids = set(new_locked_uids)
            self._original_jp_by_uid = dict(new_jp_by_uid)
            self._modified_box_uids = set()
            self._modified_boxes = set()
            self.current_box_idx = entry["current_box_idx"]
            self.is_box0_active = bool(entry.get("is_box0_active", False) and b_doc.has_metadata())
            if hasattr(self, "_resync_box_indices_from_uids"):
                self._resync_box_indices_from_uids()
            return True, True
        return True, False
    except Exception as ex_load:
        entry["stale_disk_diverged"] = True
        entry["dirty"] = True
        is_active = active_k is not None and self._norm_meta_path_key(open_k) == self._norm_meta_path_key(active_k)
        if is_active:
            self.is_dirty = True
        if getattr(self, "logger", None):
            self.logger.error("File I/O", f"Failed reloading bundle cache for {fp}: {ex_load}")
        return False, is_active


def _sync_open_text_after_disk_restore(
    self, open_k: legacy.Path, fp: legacy.Path, text_to_set: str, active_k: Optional[legacy.Path]
) -> Tuple[bool, bool]:
    """Reload open v2 or plain-text entry after disk restore; never fall back v2 to plain_text (MAP-012)."""
    entry = self.open_documents[open_k]
    is_active = active_k is not None and self._norm_meta_path_key(open_k) == self._norm_meta_path_key(active_k)
    if text_to_set.startswith("#!priconne-story") and entry.get("doc") is not None:
        try:
            v2_doc = legacy.StoryDocument.from_v2_text(text_to_set)
            old_doc = entry.get("doc")
            old_jp_map = entry.get("original_jp_by_uid", {})
            old_jp_uids = old_jp_map.keys() if isinstance(old_jp_map, dict) else ()
            old_locked = set(entry.get("locked_box_uids", set()) or ())
            if old_doc is not None and hasattr(self, "_snapshot_and_remap_doc_metadata"):
                old_boxes = getattr(old_doc, "boxes", None) or []
                new_boxes = getattr(v2_doc, "boxes", None) or []
                allow_mismatch = (not old_locked) and (len(old_boxes) != len(new_boxes))
                remap_ok, new_locked_uids, new_jp_by_uid, _, remap_err = self._snapshot_and_remap_doc_metadata(
                    old_doc,
                    entry,
                    v2_doc,
                    expected_doc=v2_doc,
                    allow_unlocked_mismatch=allow_mismatch,
                )
                if not remap_ok:
                    raise RuntimeError(f"v2 metadata remap verification failed: {remap_err}")
            else:
                new_locked_uids = set(old_locked)
                new_jp_by_uid = {
                    legacy._get_box_uid(b): b.clean_text
                    for b in v2_doc.boxes
                    if legacy._get_box_uid(b) is not None
                }
            if hasattr(self, "_prune_document_caches"):
                self._prune_document_caches(open_k, old_doc, extra_uids=old_jp_uids)
            if hasattr(self, "sync_manager") and self.sync_manager is not None:
                for b_uid, jp_txt in new_jp_by_uid.items():
                    self.sync_manager.register_jp_key(b_uid, jp_txt)
            entry["doc"] = v2_doc
            entry["plain_text"] = ""
            entry["dirty"] = False
            entry["stale_disk_diverged"] = False
            self._invalidate_glossary_lifetime(entry.get("glossary_lifetime_id"))
            entry["glossary_lifetime_id"] = self._new_doc_lifetime_id()
            entry["boxes_count"] = len(v2_doc.boxes)
            entry["locked_box_uids"] = set(new_locked_uids)
            entry["original_jp_by_uid"] = dict(new_jp_by_uid)
            self._record_saved_checkpoint(open_k, v2_doc)
            if is_active:
                self._active_doc_lifetime_id = str(entry.get("glossary_lifetime_id") or "")
                self.current_doc = v2_doc
                self._plain_text_content = ""
                self.is_dirty = False
                self._locked_box_uids = set(new_locked_uids)
                self._original_jp_by_uid = dict(new_jp_by_uid)
                if hasattr(self, "_resync_box_indices_from_uids"):
                    self._resync_box_indices_from_uids()
                return True, True
            return True, False
        except Exception as ex_v2:
            entry["stale_disk_diverged"] = True
            entry["dirty"] = True
            if is_active:
                self.is_dirty = True
            msg = f"Failed parsing v2 script cache for '{fp.name}': {ex_v2}"
            if getattr(self, "logger", None):
                self.logger.error("File I/O", msg)
            if hasattr(self, "set_status"):
                self.set_status(msg, is_error=True)
            return False, is_active
    entry["plain_text"] = text_to_set
    entry["dirty"] = False
    entry["stale_disk_diverged"] = False
    self._invalidate_glossary_lifetime(entry.get("glossary_lifetime_id"))
    entry["glossary_lifetime_id"] = self._new_doc_lifetime_id()
    self._record_saved_checkpoint(open_k, None, plain_text=text_to_set)
    if is_active:
        self._active_doc_lifetime_id = str(entry.get("glossary_lifetime_id") or "")
        self._plain_text_content = text_to_set
        self.is_dirty = False
        return True, True
    return True, False


def on_save_project(self, save_as: bool = False) -> bool:
    """Save current workspace session to _current_project_path (Ctrl+S), or prompt (first save / Save As)."""
    if not self.open_documents:
        legacy.messagebox.showinfo("Save Project", "No files are currently open to save in a project.", parent=self)
        return False
    cur_ws = getattr(self, "_current_project_path", None)
    if not save_as and cur_ws is not None:
        return self.save_project(cur_ws)
    last_proj = getattr(self, "last_project_dir", None)
    last_open = getattr(self, "last_opened_dir", None)
    if cur_ws is not None:
        init_dir = str(cur_ws.parent)
    elif last_proj and last_proj.exists():
        init_dir = str(last_proj)
    elif last_open and last_open.exists():
        init_dir = str(last_open)
    else:
        init_dir = None
    init_file = cur_ws.name if cur_ws is not None else ""
    target = legacy.filedialog.asksaveasfilename(
        initialdir=init_dir,
        initialfile=init_file,
        title="Save Misora Project",
        defaultextension=legacy.MISORA_WORKSPACE_EXT,
        filetypes=[("Misora Project", f"*{legacy.MISORA_WORKSPACE_EXT}"), ("All Files", "*.*")],
    )
    if target:
        return self.save_project(legacy.Path(target))
    return False


def save_project(self, workspace_path: Union[str, legacy.Path]) -> bool:
    """Save .misora v1 workspace session (strictly refs + state + stable locks ONLY)."""
    if not self._flush_active_widget():
        return False
    self._save_active_document_state()
    self._exit_raw_edit_mode(refresh=False)
    if hasattr(self, "_cancel_mtl_box_requests"):
        self._cancel_mtl_box_requests()
    if hasattr(self, "_cancel_mtl_all_batch"):
        self._cancel_mtl_all_batch()

    ws_path = legacy.Path(workspace_path).resolve()
    ws_dir = ws_path.parent

    file_entries: List[legacy.WorkspaceFileEntry] = []
    for raw_p, entry in self.open_documents.items():
        p = legacy.Path(raw_p).resolve()
        rel = legacy.safe_relpath(p, ws_dir)
        doc = entry.get("doc") if isinstance(entry, dict) else None
        locked_uids = set(entry.get("locked_box_uids", set())) if isinstance(entry, dict) else set()
        orig_jp_by_uid = dict(entry.get("original_jp_by_uid", {})) if isinstance(entry, dict) else {}
        sub = entry.get("subtitle")
        if sub:
            stable_pairs = [legacy.compute_stable_lock_key(r.orig_index, r.text)
                            for r in sub.saved.rows if r.uid in sub.locked]
        else:
            stable_pairs = legacy.get_document_stable_locks(doc, locked_uids, orig_jp_by_uid)
        locked_keys = [legacy.LockedKeyEntry(box_ordinal=o, jp_sha256=h) for o, h in stable_pairs]
        file_entries.append(legacy.WorkspaceFileEntry(rel_path=rel, abs_path=str(p), locked_keys=locked_keys))

    active_file_str: Optional[str] = None
    if self.current_file_path is not None:
        cur_p = legacy.Path(self.current_file_path).resolve()
        rel_active = legacy.safe_relpath(cur_p, ws_dir)
        active_file_str = rel_active if rel_active else str(cur_p)

    view_mode = "continuous" if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get() else "dialogue"
    search_scope = self.scope_var.get() if hasattr(self, "scope_var") else "project"

    session = legacy.WorkspaceSession(
        files=file_entries,
        active_file=active_file_str,
        active_box_idx=(self.subtitle_session.index if vars(self).get("subtitle_session")
                        else int(getattr(self, "current_box_idx", 0))),
        is_box0_active=bool(getattr(self, "is_box0_active", False)),
        view_mode=view_mode,
        search_scope=search_scope,
    )
    try:
        legacy.save_workspace(ws_path, session)
    except Exception as exc:
        self.logger.exception(f"Failed to save project '{ws_path.name}':", exc)
        legacy.messagebox.showerror("Save Project Error", f"Could not save project '{ws_path.name}':\n{exc}", parent=self)
        return False

    self._current_project_path = ws_path
    self.last_project_dir = ws_path.parent
    self.lbl_status.config(
        text=(
            f"Saved project '{ws_path.name}' ({len(file_entries)} file(s)) — "
            "story edits are not yet written to bundle/XUAT (Ctrl+Shift+S to inject)."
        )
    )
    self.show_toast(
        "Project (.misora) saved — story edits are not yet written to bundle/XUAT (use Ctrl+Shift+S to inject)."
    )
    return True


def on_export_script(self, file_path: Optional[Union[str, legacy.Path]] = None) -> Optional[legacy.Path]:
    """Export active story in CSIF format to a file (Ctrl+Shift+E)."""
    if vars(self).get("subtitle_session"):
        return self._subtitle_workspace.export_script(file_path)
    if not self.current_doc or not self.current_doc.boxes:
        legacy.messagebox.showwarning("No Story Open", "Open a story bundle or text file first.")
        return None

    if not file_path:
        init_name = f"{self.current_file_path.stem}.csif.txt" if self.current_file_path else "story_export.csif.txt"
        file_types = [
            ("CSIF Text File (*.txt)", "*.txt"),
            ("CSIF Script (*.csif)", "*.csif"),
            ("All Files (*.*)", "*.*"),
        ]
        selected = legacy.filedialog.asksaveasfilename(
            title="Export Script (CSIF)",
            defaultextension=".txt",
            initialfile=init_name,
            filetypes=file_types,
            parent=self,
        )
        if not selected:
            return None
        target_path = legacy.Path(selected)
    else:
        target_path = legacy.Path(file_path)

    self._commit_widget_edit()
    try:
        csif_text = legacy.serialize(self.current_doc, scope="all", include_metadata="auto")
        if not self._guard_save_plain_text_xu003(csif_text, target_path):
            return None
        target_path.parent.mkdir(parents=True, exist_ok=True)
        legacy.write_atomic_encoded(target_path, csif_text, encoding="utf-8", newline="\n")
    except Exception as exc:
        self.logger.exception("Failed to export script:", exc)
        legacy.messagebox.showerror("Export Failed", f"Could not write export file:\n{exc}", parent=self)
        return None

    box_count = len(self.current_doc.boxes)
    self.show_toast(f"✓ Exported {box_count} boxes to {target_path.name}")
    self.lbl_status.config(text=f"Exported script to {target_path}")
    return target_path
