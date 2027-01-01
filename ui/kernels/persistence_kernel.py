"""Document synchronization, saves, checkpoints and reloads."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set, Tuple, Union

from ui.legacy_seam import legacy_host as legacy


def _saved_text(content, newline):
    """Mirror encode_with_metadata's newline conversion for stale-disk checks."""
    return re.sub(r"\r\n|\r|\n", newline, content) if newline else content


def _invalidate_search_cache_path(self, path: Optional[Union[str, legacy.Path]]) -> None:
    """Evict a modified file path from ProjectSearchEngine's session LRU cache if present."""
    if not path:
        return
    engine = getattr(self, "search_engine", None)
    inv = getattr(engine, "invalidate_path", None)
    if callable(inv):
        try:
            inv(path)
        except Exception:
            pass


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
        rows = getattr(getattr(session, "doc", None), "rows", None) or ()
        idx = getattr(session, "index", -1)
        if kind == "subtitle" and isinstance(idx, int) and 0 <= idx < len(rows):
            return (id(session.doc), rows[idx].uid, fp_key)
        return None
    doc = getattr(self, "current_doc", None)
    if kind == "box0":
        if doc is not None and doc.has_metadata() and getattr(self, "is_box0_active", False):
            return (id(doc), "BOX0", fp_key)
        return None
    if kind == "continuous":
        if doc is None and fp_key:
            return (None, "PLAIN_TEXT_CONTINUOUS", fp_key)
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
        owners = {"dialogue": None, "continuous": None, "box0": None, "quick_edit": None, "speaker": None, "subtitle": None}
        self._widget_owners = owners
    owners[kind] = owner
    meta = getattr(self, "_widget_owner_meta", None)
    if not isinstance(meta, dict):
        meta = {}
        self._widget_owner_meta = meta
    meta[kind] = (str(getattr(self, "_active_doc_lifetime_id", "") or ""), kind) if owner is not None else None


def _clear_widget_owners(self, *kinds: str) -> None:
    """Invalidate ownership markers for the given widget kinds (or all if omitted)."""
    owners = getattr(self, "_widget_owners", None)
    if not isinstance(owners, dict):
        owners = {"dialogue": None, "continuous": None, "box0": None, "quick_edit": None, "speaker": None, "subtitle": None}
        self._widget_owners = owners
    meta = getattr(self, "_widget_owner_meta", None)
    if not isinstance(meta, dict):
        meta = {}
        self._widget_owner_meta = meta
    for k in (kinds if kinds else ("dialogue", "continuous", "box0", "quick_edit", "speaker", "subtitle")):
        owners[k] = None
        meta[k] = None


def _widget_owner_matches(self, kind: str) -> bool:
    """Return True iff the widget's populated owner matches active doc lifetime, box UID, and field (S04-B10)."""
    owners = getattr(self, "_widget_owners", None)
    if not isinstance(owners, dict):
        return False
    expected = self._expected_widget_owner(kind)
    actual = owners.get(kind)
    if expected is None or actual is None:
        return False
    if actual != expected:
        return False
    meta = getattr(self, "_widget_owner_meta", None)
    if isinstance(meta, dict) and kind in meta and meta[kind] is not None:
        stamped_lifetime, stamped_kind = meta[kind]
        cur_lifetime = str(getattr(self, "_active_doc_lifetime_id", "") or "")
        if stamped_kind != kind or stamped_lifetime != cur_lifetime:
            return False
    return True


def _flush_active_widget(self) -> bool:
    """Explicitly resolve the active editor widget and commit any pending edits (S1/S3/S04-B09/B11).

    Returns True if flushed cleanly or no active widget, False on commit failure.
    """
    if getattr(self, "current_file_path", None) is None:
        return True

    if vars(self).get("subtitle_session"):
        workspace = vars(self).get("_subtitle_workspace")
        return workspace is None or workspace.flush_pending_edits()

    try:
        if self._flush_quick_edit_session() is False:
            return False
    except Exception as e:
        if getattr(self, "logger", None):
            self.logger.exception("Failed to flush Quick Edit session:", e)
        legacy.messagebox.showerror("Edit Commit Error", f"Could not preserve Quick Edit changes:\n{e}")
        return False

    widget = None
    is_cont = bool(getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
    compiled = bool(getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get())

    if is_cont:
        if getattr(self, "current_doc", None) is None and not compiled:
            candidate = getattr(self, "txt_continuous", None)
            if candidate is not None and candidate.winfo_exists():
                is_disabled = False
                if hasattr(candidate, "cget"):
                    try:
                        is_disabled = (str(candidate.cget("state")) == "disabled")
                    except Exception:
                        is_disabled = False
                owners = getattr(self, "_widget_owners", None)
                has_cont_slot = isinstance(owners, dict) and "continuous" in owners
                owner_ok = (
                    self._widget_owner_matches("continuous")
                    if has_cont_slot
                    else self._widget_owner_matches("dialogue")
                )
                if not is_disabled and owner_ok:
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
            if getattr(self, "logger", None):
                self.logger.exception("Failed to flush pending edit:", e)
            legacy.messagebox.showerror("Edit Commit Error", f"Could not preserve the current edit:\n{e}")
            return False

    try:
        focused = self.focus_get() if hasattr(self, "focus_get") else None
    except Exception:
        focused = None
    in_speaker = False
    if focused is not None:
        try:
            in_speaker = (
                focused == getattr(self, "entry_speaker", None)
                or self._is_widget_in_speaker_popup(focused)
            )
        except Exception:
            in_speaker = False
    if in_speaker:
        try:
            self._close_speaker_autocomplete()
        except Exception:
            pass
        if self._widget_owner_matches("speaker"):
            try:
                doc = getattr(self, "current_doc", None)
                pending_sp_change = False
                if (
                    doc is not None
                    and getattr(doc, "boxes", None)
                    and bool(getattr(doc, "supports_speaker_edit", True))
                    and not getattr(self, "is_box0_active", False)
                    and 0 <= getattr(self, "current_box_idx", -1) < len(doc.boxes)
                    and not self.is_box_locked(self.current_box_idx)
                    and hasattr(self, "speaker_var")
                ):
                    norm_sp = legacy.PLAYER_PLACEHOLDER_RE.sub("{0}", self.speaker_var.get())
                    pending_sp_change = (norm_sp != doc.boxes[self.current_box_idx].speaker)
                committed = self._commit_speaker_edit(source="flush")
                if pending_sp_change and committed is False:
                    return False
            except Exception as e:
                if getattr(self, "logger", None):
                    self.logger.exception("Failed to flush pending speaker edit:", e)
                legacy.messagebox.showerror("Edit Commit Error", f"Could not preserve the current speaker edit:\n{e}")
                return False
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


def _sync_active_doc_from_widgets(self) -> None:
    """Commit active box0/speaker/dialogue widget edits into current_doc before save/inject."""
    if not getattr(self, "current_doc", None):
        return
    if getattr(self, "is_box0_active", False):
        self._on_box0_metadata_edited()
        return
    if not 0 <= self.current_box_idx < len(self.current_doc.boxes):
        return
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


def _resolve_dirty_raw_mode_before_save(self, action_label: str = "Save") -> bool:
    """Prompt Apply / Discard / Cancel when exiting dirty Raw Commands edit mode on Save (S04-B06)."""
    if not vars(self).get("_raw_edit_mode"):
        return True
    doc = getattr(self, "current_doc", None)
    txt_raw = getattr(self, "txt_raw", None)
    raw_dirty = False
    if doc is not None and txt_raw is not None:
        try:
            if not hasattr(txt_raw, "winfo_exists") or txt_raw.winfo_exists():
                raw_dirty = (txt_raw.get("1.0", "end-1c") != doc.to_v2_text())
        except Exception:
            raw_dirty = True
    if not raw_dirty:
        self._exit_raw_edit_mode(refresh=False)
        return True

    ans = legacy.messagebox.askyesnocancel(
        "Unapplied Raw Commands",
        f"Raw Commands edit mode contains unapplied changes.\n\n"
        f"Yes: Apply Raw Commands before {action_label}\n"
        f"No: Discard Raw Commands draft and continue {action_label}\n"
        f"Cancel: Keep Raw Commands draft and cancel {action_label}",
        default=legacy.messagebox.CANCEL,
        icon=legacy.messagebox.WARNING,
        parent=self,
    )
    if ans is None:
        return False
    if ans is False:
        self._exit_raw_edit_mode(refresh=True)
        return True
    apply_ok = self.on_apply_raw_commands(confirm=False, preserve_draft_on_error=True)
    return bool(apply_ok)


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
    if not _resolve_dirty_raw_mode_before_save(self, action_label="Save"):
        return False
    self._flush_quick_edit_session()
    cur_p = legacy.Path(self.current_file_path).resolve()
    matched_k = self._find_open_doc_key(cur_p)
    doc_key = matched_k if matched_k is not None else cur_p
    active_entry = self.open_documents.get(doc_key)
    return _persist_document_core(self, cur_p, doc_key, active_entry, active=True, from_widgets=True)


def _save_active_document_state(self) -> None:
    """Save mutable UI/view state for active document into open_documents cache (S06 / BUG-12 / S04-B19)."""
    if not self.current_file_path:
        return
    cur_p = legacy.Path(self.current_file_path).resolve()
    open_k = (
        self._find_open_doc_key(cur_p)
        if hasattr(self, "_find_open_doc_key")
        else (cur_p if cur_p in self.open_documents else None)
    )
    if open_k is None or open_k not in self.open_documents:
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

    entry = self.open_documents[open_k]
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
    """Save one document. Active subtitles use the cached entry after their widget flush (S04-B05/B15/B16/B17)."""
    restore_stale = False
    primary_written = False

    def refuse_save() -> bool:
        if restore_stale and isinstance(entry, dict):
            entry["stale_disk_diverged"] = True
        return False

    try:
        proceed, restore_stale = self._handle_stale_disk_diverged_before_save(
            cur_p, entry, is_active=active
        )
        if not proceed:
            return False

        expected_sha = None
        bundle = self.is_bundle_file if from_widgets else entry.get("is_bundle", False)
        if not restore_stale:
            if bundle:
                proceed, expected_sha = self._check_external_bundle_conflict_before_save(
                    cur_p, entry, is_active=active
                )
            else:
                from ui.kernels import document_io_kernel
                check_text_fn = getattr(
                    self,
                    "_check_external_text_conflict_before_save",
                    None,
                )
                if callable(check_text_fn):
                    proceed, expected_sha = check_text_fn(cur_p, entry, is_active=active)
                else:
                    proceed, expected_sha = document_io_kernel._check_external_text_conflict_before_save(
                        self, cur_p, entry, is_active=active
                    )
            if not proceed:
                return False

        if not from_widgets:
            backup_dir = self._get_backup_dir()
            pending_uids = set(entry.get("modified_box_uids", set()))

        # Cached bundles retain their own Unity objects across an overwrite prompt.
        env = obj = sub = None
        native_only = False
        uncertain = False
        content = ""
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
        # Resolve text encoding/BOM/newline strictly BEFORE backup or write (S04-B17).
        text_metadata = None
        encoding = "utf-8"
        has_bom = False
        newline = None
        if not bundle:
            text_metadata = self.open_documents.get(doc_key) if from_widgets else entry
            if isinstance(text_metadata, dict) and text_metadata.get("encoding"):
                encoding = text_metadata["encoding"]
                has_bom = bool(text_metadata.get("has_bom", False))
                newline = text_metadata.get("newline", None)
            else:
                # Cache miss or missing encoding metadata: strictly recover from verified live disk input.
                if not target.is_file():
                    raise FileNotFoundError(
                        f"Cannot save '{target.name}': missing expected source file and encoding metadata."
                    )
                raw_source_bytes = target.read_bytes()
                recovered_sha = legacy.hashlib.sha256(raw_source_bytes).hexdigest()
                if expected_sha is not None and recovered_sha != expected_sha.lower():
                    raise legacy.ExternalFileModifiedError(
                        f"Target file '{target.name}' changed on disk during metadata recovery.",
                        target,
                        expected_sha,
                        recovered_sha,
                    )
                decoded_meta = legacy.detect_encoding_and_decode(raw_source_bytes)
                encoding = decoded_meta.encoding
                has_bom = decoded_meta.has_bom
                newline = decoded_meta.newline
                if expected_sha is None and not restore_stale:
                    expected_sha = recovered_sha
                if isinstance(text_metadata, dict):
                    text_metadata["encoding"] = encoding
                    text_metadata["has_bom"] = has_bom
                    text_metadata["newline"] = newline

        # All formats must clear XU003 and metadata preflight before a backup or primary write.
        if target.is_file() and backup_dir:
            bak_path = legacy.make_collision_resistant_backup_path(target, backup_dir, tag="bak")
            legacy.shutil.copy2(target, bak_path)

        saved_fp = None
        tier2_notice = ""
        written_size = 0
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

            tracked = entry.get("tier2") if isinstance(entry, dict) else None
            pending = None
            if tracked:
                try:
                    from ui.kernels import tier2_kernel
                    from core.tier2_backup import write_tier2_sidecar_atomic
                    pending = tier2_kernel.capture(self, entry, cur_p, doc, expected_sha)
                except Exception as exc:
                    tier2_notice = str(exc) or type(exc).__name__
            try:
                written_size = write_bundle(expected_sha)
            except legacy.ExternalBundleModifiedError:
                if not self._prompt_external_bundle_conflict(
                    cur_p, entry, is_active=active, is_missing=not cur_p.is_file()
                ):
                    return refuse_save()
                if not self._guard_save_story_xu003(self.current_doc if from_widgets else doc, cur_p):
                    return refuse_save()
                pending = None
                if tracked:
                    tier2_notice = "External overwrite invalidated the backup association."
                written_size = write_bundle(None)
            primary_written = True
            saved_fp = self._refresh_entry_source_fingerprint(entry, cur_p)
            _invalidate_search_cache_path(self, self.current_file_path if from_widgets else cur_p)
            if pending:
                try:
                    dropped = tier2_kernel.finish(
                        self, entry, doc, pending, saved_fp, write_tier2_sidecar_atomic)
                    if dropped:
                        tier2_notice = f"Skipped {dropped} ambiguous or incompatible groups."
                except Exception as exc:
                    tier2_notice = str(exc) or type(exc).__name__
            if tier2_notice and isinstance(entry, dict) and entry.get("tier2") is tracked:
                entry.pop("tier2", None)
                entry["tier2_error"] = tier2_notice
                if entry.get("doc") is doc and hasattr(doc, "_tier2_tracking"):
                    doc._tier2_tracking = False
        else:
            writer = legacy.write_atomic_utf8 if from_widgets and not plain else legacy.write_atomic_encoded

            def _write_text(exp_sha: Optional[str]) -> None:
                write_kw: Dict[str, Any] = {
                    "encoding": encoding,
                    "has_bom": has_bom,
                    "newline": newline,
                }
                if exp_sha is not None:
                    write_kw["expected_source_sha256"] = exp_sha
                writer(
                    self.current_file_path if from_widgets else cur_p,
                    content,
                    **write_kw,
                )

            try:
                _write_text(expected_sha)
            except legacy.ExternalFileModifiedError:
                from ui.kernels import document_io_kernel
                prompt_text_fn = getattr(self, "_prompt_external_text_conflict", None)
                is_missing = not cur_p.is_file()
                reviewed_sha: Optional[str] = None
                if not is_missing:
                    try:
                        reviewed_sha = legacy.compute_file_fingerprint(cur_p).sha256
                    except Exception:
                        reviewed_sha = None
                if callable(prompt_text_fn):
                    overwrite_ok = prompt_text_fn(cur_p, entry, is_active=active, is_missing=is_missing)
                else:
                    overwrite_ok = document_io_kernel._prompt_external_text_conflict(
                        self, cur_p, entry, is_active=active, is_missing=is_missing
                    )
                if not overwrite_ok:
                    return refuse_save()
                if plain:
                    if not self._guard_save_plain_text_xu003(content, cur_p):
                        return refuse_save()
                else:
                    if not self._guard_save_story_xu003(doc, cur_p, serialized_v2_text=content):
                        return refuse_save()
                _write_text(reviewed_sha)
            primary_written = True
            _invalidate_search_cache_path(self, self.current_file_path if from_widgets else cur_p)
            saved_fp = self._refresh_entry_source_fingerprint(
                text_metadata if isinstance(text_metadata, dict) else entry,
                cur_p,
            )
            if isinstance(text_metadata, dict):
                text_metadata["saved_text"] = _saved_text(content, newline)
    except Exception as exc:
        if not primary_written:
            refuse_save()
            if from_widgets:
                self.logger.exception(f"Save/Patch failed for '{self.current_file_path}':", exc)
                legacy.messagebox.showerror("Save Failed", f"Failed to repack or save:\n{exc}")
            else:
                self.logger.exception(f"Failed saving document entry '{cur_p}':", exc)
                if active:
                    legacy.messagebox.showerror("Subtitle save failed", str(exc), parent=self)
            return False
        if getattr(self, "logger", None):
            self.logger.warning("File I/O", f"Primary save succeeded for '{cur_p}', secondary post-write step raised: {exc}")

    # Post-write bookkeeping isolated from primary write failure (S04-B16).
    bookkeeping_warnings: List[str] = []
    if not plain:
        try:
            _save_box_registry(
                self, cur_p, entry, self.current_doc if from_widgets else doc, bool(bundle), saved_fp
            )
        except Exception as reg_exc:
            bookkeeping_warnings.append(f"registry update failed ({reg_exc})")

    # A live text save updates the current cache entry, which may have been replaced.
    if not from_widgets or (bundle and isinstance(entry, dict)):
        if isinstance(entry, dict):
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

    try:
        self._record_saved_checkpoint(target, doc, content if plain else "")
    except Exception as cp_exc:
        bookkeeping_warnings.append(f"checkpoint update failed ({cp_exc})")
        if getattr(self, "logger", None):
            self.logger.warning("Checkpoint", f"Post-save checkpoint update failed for '{cur_p}': {cp_exc}")

    try:
        self.undo_journal.mark_saved(str(self.current_file_path if from_widgets else cur_p))
    except Exception as j_exc:
        bookkeeping_warnings.append(f"journal mark_saved failed ({j_exc})")
        if getattr(self, "logger", None):
            self.logger.warning("Undo", f"Post-save journal mark_saved failed for '{cur_p}': {j_exc}")

    if from_widgets:
        try:
            self._dirty_state_changed()
        except Exception as ui_exc:
            bookkeeping_warnings.append(f"dirty-state UI sync failed ({ui_exc})")
            if getattr(self, "logger", None):
                self.logger.warning("File I/O", f"Post-save dirty-state sync failed for '{cur_p}': {ui_exc}")
        if bundle:
            status_text = f"[SAVED & PATCHED] {self.current_file_path.name} ({written_size / 1024:.1f} KB) in-place successfully!"
            self.logger.info("File I/O", f"Patched bundle '{self.current_file_path}' ({written_size} bytes)")
        elif plain:
            status_text = f"[SAVED] {self.current_file_path.name} saved successfully!"
            self.logger.info("File I/O", f"Saved plain text file '{self.current_file_path}' (backup in {backup_dir.name if backup_dir else 'none'})")
        else:
            status_text = f"[SAVED] {self.current_file_path.name} saved successfully!"
            self.logger.info("File I/O", f"Saved v2 script '{self.current_file_path}'")
        if bookkeeping_warnings:
            warn_str = "; ".join(bookkeeping_warnings)
            status_text += f" | Warning: {warn_str}"
            try:
                if hasattr(self, "show_toast"):
                    self.show_toast(f"Saved {cur_p.name} with state warning: {warn_str}")
            except Exception:
                pass
        try:
            self.lbl_status.config(text=status_text)
        except Exception:
            pass
        if plain:
            return True
        _sync_active_xuat(self, doc_key, entry, backup_dir, pending_uids, native_only, uncertain)
    else:
        if bundle:
            self.logger.info("File I/O", f"Saved bundle '{cur_p}' ({written_size} bytes)")
            if sub:
                try:
                    sub.mark_saved()
                except Exception as sub_exc:
                    bookkeeping_warnings.append(f"subtitle mark_saved failed ({sub_exc})")
                try:
                    self._dirty_state_changed()
                except Exception as ui_exc:
                    bookkeeping_warnings.append(f"dirty-state UI sync failed ({ui_exc})")
                if active:
                    msg = f"Repacked {cur_p.name} · {len(doc.rows)} subtitle cues"
                    if bookkeeping_warnings:
                        msg += f" | Warning: {'; '.join(bookkeeping_warnings)}"
                    try:
                        self.set_status(msg)
                    except Exception:
                        pass
                return True
        elif plain:
            self.logger.info("File I/O", f"Saved inactive plain text file '{cur_p}'")
        else:
            self.logger.info("File I/O", f"Saved inactive v2 script '{cur_p}'")
        _sync_entry_xuat(self, cur_p, entry, backup_dir, pending_uids)
        if bookkeeping_warnings and getattr(self, "logger", None):
            self.logger.warning(
                "File I/O",
                f"Saved '{cur_p.name}', but post-save bookkeeping had warnings: {'; '.join(bookkeeping_warnings)}",
            )

    if tier2_notice:
        notice = f"Saved {cur_p.name}. Tier-2 backup warning — {tier2_notice}"
        try:
            self.logger.warning("Tier-2", notice)
            self.show_toast(notice)
        except Exception:
            # A notification failure cannot invalidate a verified primary save.
            pass
    return True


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
    return (self._widget_owner_matches("dialogue")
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


def _restore_bundle_atomic(
    src_bak_path: Union[str, legacy.Path],
    dst_path: legacy.Path,
    *,
    expected_source_sha256: Optional[str] = None,
    verify_postimage_sha256: Optional[str] = None,
) -> None:
    """Atomically restore a binary bundle file from a backup snapshot with optional identity checks (S9b / S04-B01)."""
    src_p = legacy.Path(src_bak_path)
    if not src_p.is_file():
        raise FileNotFoundError(f"Bundle backup file not found: {src_p}")
    dst_path = legacy.Path(dst_path)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dst_path.with_name(f"{dst_path.name}.{legacy.os.getpid()}_{legacy.time.time_ns()}.tmp")
    try:
        accepted = None
        if expected_source_sha256 is not None:
            from core import bundle_io
            accepted = bundle_io._destination(dst_path, expected_source_sha256)
        legacy.shutil.copy2(src_p, tmp_path)
        if accepted is not None:
            from core import bundle_io
            bundle_io.replace_file_with_retry(tmp_path, dst_path, accepted)
        else:
            retries = 5
            for attempt in range(retries):
                try:
                    legacy.os.replace(tmp_path, dst_path)
                    break
                except PermissionError:
                    if attempt == retries - 1:
                        raise
                    legacy.time.sleep(0.05 * (attempt + 1))
        if verify_postimage_sha256 is not None:
            post_sha = legacy.compute_file_fingerprint(dst_path).sha256
            if post_sha != verify_postimage_sha256.lower():
                raise legacy.ExternalBundleModifiedError(
                    f"Post-restore verification failed for '{dst_path.name}': external edit raced after replace.",
                    dst_path,
                    verify_postimage_sha256,
                    post_sha,
                )
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass


def _sync_open_bundle_after_disk_restore(
    self, open_k: legacy.Path, fp: legacy.Path, active_k: Optional[legacy.Path]
) -> Tuple[bool, bool]:
    """Reload open bundle entry after disk restore; stage fully before swap (MAP-012/013, DEC-21, S04-B04)."""
    entry = self.open_documents[open_k]
    b_env = None
    is_active = active_k is not None and self._norm_meta_path_key(open_k) == self._norm_meta_path_key(active_k)
    try:
        # Stage all replacement objects before mutating entry or disposing old_env.
        b_doc, b_env, b_obj, _, bkind = self._load_supported_bundle(fp)
        new_fp = self._extract_or_compute_bundle_fingerprint(b_doc, fp)
        old_doc = entry.get("doc")
        old_env = entry.get("env")
        old_jp_map = entry.get("original_jp_by_uid", {})
        old_jp_uids = list(old_jp_map.keys()) if isinstance(old_jp_map, dict) else []
        old_locked = set(entry.get("locked_box_uids", set()) or ())

        if bkind == "movie_subtitle":
            if getattr(b_doc, "rows", None) is None:
                raise RuntimeError("Restored subtitle bundle has no cue rows.")
            if old_locked:
                raise RuntimeError("Bundle kind changed to movie_subtitle while locked story boxes exist.")
            new_sub = legacy.SubtitleSession(b_doc)
            new_doc = None
            new_locked_uids: Set[int] = set()
            new_jp_by_uid: Dict[int, str] = {}
            new_boxes_count = 0
            new_orig_meta: Dict[str, Any] = {}
            new_raw_snap = None
        else:
            new_sub = None
            new_doc = b_doc
            old_was_sub = entry.get("subtitle") is not None
            old_is_ls = bool(old_doc is not None and self._is_lipsync_doc(old_doc))
            new_is_ls = bool(self._is_lipsync_doc(b_doc))
            same_owner_kind = (not old_was_sub) and (old_doc is not None) and (old_is_ls == new_is_ls)
            if same_owner_kind and hasattr(self, "_snapshot_and_remap_doc_metadata"):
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
                if old_locked and (old_was_sub or (old_doc is not None and old_is_ls != new_is_ls)):
                    raise RuntimeError("Bundle kind changed across ADV/LipSync/Subtitle boundary with locked boxes.")
                new_locked_uids = set(old_locked) if same_owner_kind else set()
                new_jp_by_uid = (
                    {
                        legacy._get_box_uid(b): b.clean_text
                        for i, b in enumerate(b_doc.boxes)
                        if legacy._get_box_uid(b) is not None and not legacy.is_artificial_box(b_doc, i)
                    }
                    if b_doc and getattr(b_doc, "boxes", None)
                    else {}
                )
            new_boxes_count = len(b_doc.boxes)
            new_orig_meta = (
                dict(b_doc.get_metadata() or {})
                if callable(getattr(b_doc, "get_metadata", None))
                else {}
            )
            from core.raw_text_snapshot import capture_raw_text_snapshot
            new_raw_snap = capture_raw_text_snapshot(b_doc)

        # Commit swap after full staging succeeds.
        if hasattr(self, "_prune_document_caches"):
            self._prune_document_caches(open_k, old_doc, extra_uids=old_jp_uids)
        if old_env is not None and old_env is not b_env:
            legacy.dispose_unity_env(old_env)
        if new_sub is None and hasattr(self, "sync_manager") and self.sync_manager is not None:
            for b_uid, jp_txt in new_jp_by_uid.items():
                self.sync_manager.register_jp_key(b_uid, jp_txt)

        entry["subtitle"] = new_sub
        entry["doc"] = new_doc
        entry["env"] = b_env
        entry["obj"] = b_obj
        entry["dirty"] = False
        entry["stale_disk_diverged"] = False
        self._invalidate_glossary_lifetime(entry.get("glossary_lifetime_id"))
        entry["glossary_lifetime_id"] = self._new_doc_lifetime_id()
        entry["source_fingerprint"] = new_fp
        entry["boxes_count"] = new_boxes_count
        entry["locked_box_uids"] = set(new_locked_uids)
        entry["original_jp_by_uid"] = dict(new_jp_by_uid)
        entry["modified_box_uids"] = set()
        entry["original_metadata"] = dict(new_orig_meta)
        if new_raw_snap is not None:
            entry["raw_text_snapshot"] = new_raw_snap
        else:
            entry.pop("raw_text_snapshot", None)
        if hasattr(self, "_norm_meta_path_key") and hasattr(self, "_original_metadata_by_path"):
            meta_key = self._norm_meta_path_key(open_k)
            if meta_key:
                if new_orig_meta:
                    self._original_metadata_by_path[meta_key] = dict(new_orig_meta)
                else:
                    self._original_metadata_by_path.pop(meta_key, None)

        if new_sub is None and isinstance(b_doc, legacy.StoryDocument):
            from ui.kernels import tier2_kernel
            tier2_kernel.attach(self, open_k, entry)
        else:
            entry.pop("tier2", None)
            entry.pop("_tier2_lineage_cache", None)

        if new_sub is None and b_doc.boxes:
            entry["current_box_idx"] = max(0, min(int(entry.get("current_box_idx", 0)), len(b_doc.boxes) - 1))
        else:
            entry["current_box_idx"] = 0
            entry["is_box0_active"] = False
        self._record_saved_checkpoint(open_k, b_doc)

        if is_active:
            self._active_doc_lifetime_id = str(entry.get("glossary_lifetime_id") or "")
            self.subtitle_session = new_sub
            self.current_doc = new_doc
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
            self.is_box0_active = bool(
                new_sub is None
                and entry.get("is_box0_active", False)
                and b_doc is not None
                and b_doc.has_metadata()
            )
            if hasattr(self, "_clear_widget_owners"):
                self._clear_widget_owners()
            if new_sub is None and hasattr(self, "_resync_box_indices_from_uids"):
                self._resync_box_indices_from_uids()
            return True, True
        return True, False
    except Exception as ex_load:
        if b_env is not None and b_env is not entry.get("env"):
            try:
                legacy.dispose_unity_env(b_env)
            except Exception:
                pass
        entry["stale_disk_diverged"] = True
        entry["dirty"] = True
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
    entry["saved_text"] = _saved_text(text_to_set, entry.get("newline"))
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
            self._refresh_entry_source_fingerprint(entry, fp)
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
    self._refresh_entry_source_fingerprint(entry, fp)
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


def workspace_session(self, ws_path):
    """Project identity is the persisted session, independent of unsaved story text (S04-B19)."""
    ws_dir = ws_path.parent
    cur_norm = (
        self._norm_meta_path_key(self.current_file_path)
        if getattr(self, "current_file_path", None) and hasattr(self, "_norm_meta_path_key")
        else ""
    )

    file_entries: List[legacy.WorkspaceFileEntry] = []
    for raw_p, entry in self.open_documents.items():
        p = legacy.Path(raw_p).resolve()
        rel = legacy.safe_relpath(p, ws_dir)
        doc = entry.get("doc") if isinstance(entry, dict) else None
        locked_uids = set(entry.get("locked_box_uids", set())) if isinstance(entry, dict) else set()
        orig_jp_by_uid = dict(entry.get("original_jp_by_uid", {})) if isinstance(entry, dict) else {}
        is_same_active = (
            bool(cur_norm and hasattr(self, "_norm_meta_path_key") and self._norm_meta_path_key(raw_p) == cur_norm)
            if cur_norm
            else (raw_p == self.current_file_path)
        )
        if is_same_active:
            locked_uids = set(getattr(self, "_locked_box_uids", locked_uids))
            orig_jp_by_uid = getattr(self, "_original_jp_by_uid", orig_jp_by_uid)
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
    search_scope = self.scope_var.get() if hasattr(self, "scope_var") else "current"

    return legacy.WorkspaceSession(
        files=file_entries,
        active_file=active_file_str,
        active_box_idx=(self.subtitle_session.index if vars(self).get("subtitle_session")
                        else int(getattr(self, "current_box_idx", 0))),
        is_box0_active=bool(getattr(self, "is_box0_active", False)),
        view_mode=view_mode,
        search_scope=search_scope,
    )


def save_project(self, workspace_path: Union[str, legacy.Path]) -> bool:
    """Save .misora v1 workspace session (strictly refs + state + stable locks ONLY)."""
    if not _resolve_dirty_raw_mode_before_save(self, action_label="Save Project"):
        return False
    if not self._flush_active_widget():
        return False
    self._save_active_document_state()
    if hasattr(self, "_cancel_mtl_box_requests"):
        self._cancel_mtl_box_requests()
    if hasattr(self, "_cancel_mtl_all_batch"):
        self._cancel_mtl_all_batch()

    ws_path = legacy.Path(workspace_path).resolve()
    try:
        session = workspace_session(self, ws_path)
        legacy.save_workspace(ws_path, session)
    except Exception as exc:
        self.logger.exception(f"Failed to save project '{ws_path.name}':", exc)
        legacy.messagebox.showerror("Save Project Error", f"Could not save project '{ws_path.name}':\n{exc}", parent=self)
        return False

    self._current_project_path = ws_path
    self._workspace_baseline = session.to_dict()
    self.last_project_dir = ws_path.parent
    self.lbl_status.config(
        text=(
            f"Saved project '{ws_path.name}' ({len(session.files)} file(s)) — "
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
        _invalidate_search_cache_path(self, target_path)
    except Exception as exc:
        self.logger.exception("Failed to export script:", exc)
        legacy.messagebox.showerror("Export Failed", f"Could not write export file:\n{exc}", parent=self)
        return None

    box_count = len(self.current_doc.boxes)
    self.show_toast(f"✓ Exported {box_count} boxes to {target_path.name}")
    self.lbl_status.config(text=f"Exported script to {target_path}")
    return target_path
