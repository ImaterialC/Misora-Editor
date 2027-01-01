"""Document loading, view transitions, external conflicts and injection."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union

from ui.legacy_seam import legacy_host as legacy


def on_force_open_file(self) -> None:
    """Prompt user to open ANY file (bypassing format/extension guards) as raw/plain text."""
    p = legacy.filedialog.askopenfilename(
        title="Force Open Any File (Raw / Plain Text)",
        filetypes=[("All Files (*.*)", "*.*")],
        initialdir=str(self.last_opened_dir) if getattr(self, "last_opened_dir", None) else None,
    )
    if p:
        self.open_file(legacy.Path(p))


def _process_opened_folder(self, folder: legacy.Path, source_label: str = "Folder") -> None:
    """Handle opening a folder with consistent multi-file prompt, batch safety, and scope assignment."""
    folder = legacy.Path(folder).resolve()
    try:
        story_files = (
            sorted(folder.glob("*.unity3d")) +
            sorted(folder.glob("*.asset")) +
            sorted(folder.glob("*.txt"))
        )
    except (OSError, PermissionError) as scan_err:
        self.logger.error(source_label, f"Error scanning folder '{folder}': {scan_err}")
        legacy.messagebox.showerror("Folder Access Error", f"Could not access folder '{folder.name}':\n{scan_err}", parent=self)
        return

    if not story_files:
        if source_label == "Drag & Drop":
            self.lbl_status.config(
                text=f"Dropped folder '{folder.name}' contains no story files (.unity3d/.asset/.txt). Scope unchanged."
            )
            self.show_toast(f"No story files in: {folder.name}")
            legacy.messagebox.showwarning(
                "No Story Files Found",
                f"Folder '{folder.name}' contains no Princess Connect story files (.unity3d, .asset, .txt).\n\n"
                f"The search scope and Game Folder were left unchanged.",
                parent=self
            )
            return

        ans = True
        if source_label not in ("Test", "unittest"):
            ans = legacy.messagebox.askyesno(
                "Set Search Scope",
                f"No story files (.unity3d, .asset, .txt) were found in '{folder.name}'.\n\n"
                f"Do you want to set your search scope to this folder anyway?",
                parent=self,
                default=legacy.messagebox.NO
            )
        if ans:
            self.selected_search_folder = folder
            self.last_opened_dir = folder
            self.scope_var.set("folder")
            self._sync_scope_widgets()
            self._save_user_prefs(silent=True)
            self.lbl_status.config(text=f"Search scope set to folder: '{folder.name}' (no story files found to open)")
            self.show_toast(f"Search folder set to: {folder.name}")
        return

    self.last_opened_dir = folder
    if len(story_files) == 1:
        try:
            opened_ok = bool(self.open_file(story_files[0]))
            if opened_ok:
                self.scope_var.set("current")
                self._sync_scope_widgets()
                self._save_user_prefs(silent=True)
                self.lbl_status.config(
                    text=f"Opened \"{story_files[0].name}\" from folder. Search scope set to Current File."
                )
            else:
                self.lbl_status.config(
                    text=f"Could not open \"{story_files[0].name}\". Search scope unchanged."
                )
        except Exception as exc:  # noqa: BLE001
            self.logger.error(source_label, f"Could not open {story_files[0].name}: {exc}")
    else:
        ans = legacy.messagebox.askyesnocancel(
            "Open Folder Story Files",
            f"Found {len(story_files)} story file(s) in folder '{folder.name}'.\n\n"
            f"  Yes    – Open all {len(story_files)} files as editor tabs\n"
            f"  No     – Set search scope to this folder only (open nothing)\n"
            f"  Cancel – Abort: do nothing, keep current state",
            default=legacy.messagebox.YES,
        )
        if ans is True:
            if self._check_batch_safety(story_files):
                opened = 0
                failed = 0
                for sf in story_files:
                    try:
                        if self.open_file(sf):
                            opened += 1
                        else:
                            failed += 1
                    except Exception as exc:  # noqa: BLE001
                        failed += 1
                        self.logger.error(source_label, f"Could not open {sf.name}: {exc}")
                if opened > 0:
                    self.scope_var.set("current")
                    self._sync_scope_widgets()
                    self._save_user_prefs(silent=True)
                    fail_suffix = f" ({failed} failed)" if failed else ""
                    self.lbl_status.config(
                        text=f"Opened {opened} file(s) into tabs{fail_suffix}. Search scope set to Current File."
                    )
                else:
                    self.lbl_status.config(
                        text=f"Opened 0 of {len(story_files)} file(s). Search scope unchanged."
                    )
            else:
                self.lbl_status.config(text=f"{source_label} cancelled by user.")
        elif ans is False:
            # "No" = Set search scope to this folder only (open nothing)
            self.selected_search_folder = folder
            self.scope_var.set("folder")
            self._sync_scope_widgets()
            self._save_user_prefs(silent=True)
            self.lbl_status.config(
                text=f"Search scope set to folder: '{folder.name}' ({len(story_files)} story file(s) found). No files opened."
            )
            self.show_toast(f"Search folder set to: {folder.name}")
        else:
            # "Cancel" = Abort: do nothing, touch nothing!
            self.lbl_status.config(text=f"{source_label} cancelled. No changes made.")


def search_scope_path(self, scope: str) -> Optional[Path]:
    """Honor the displayed path, including an explicit clear, for Find and Replace All."""
    displayed = vars(self).get("_folder_path_scope")
    field = getattr(self, "folder_path_var", None)
    if field is not None and displayed in (None, scope):
        entered = field.get().strip()
        if entered:
            return Path(entered)
        if displayed == scope:
            return None
    # Legacy callers may set the scope directly without displaying the path row.
    if scope == "folder":
        return getattr(self, "selected_search_folder", None)
    return getattr(self, "project_folder", None) or getattr(self, "bepinex_project_folder", None)


def _set_project_folder(self, folder: Union[str, legacy.Path]) -> None:
    """Central setter for project_folder; replaces XUAT search roots cleanly (Rule 1)."""
    p = legacy.Path(folder)
    self.project_folder = p
    self.bepinex_project_folder = p
    xuat_dir = self._resolve_xuat_text_root(p)
    self.xuat_search_roots = [xuat_dir] if (xuat_dir and xuat_dir.exists()) else []
    if getattr(self, "_ui_ready", False) and hasattr(self, "_refresh_xuat_index_async"):
        self._refresh_xuat_index_async()


def _resolve_xuat_text_root(self, proj_dir: Optional[legacy.Path]) -> Optional[legacy.Path]:
    """Resolve XUAT text root strictly to Translation\\en\\Text (or Text)."""
    if not proj_dir:
        return None
    if proj_dir.name.casefold() == "text" and proj_dir.is_dir():
        return proj_dir
    candidates = [
        proj_dir / "src" / "BepInEx" / "Translation" / "en" / "Text",
        proj_dir / "BepInEx" / "Translation" / "en" / "Text",
        proj_dir / "Translation" / "en" / "Text",
        proj_dir / "Text",
    ]
    for c in candidates:
        if c.is_dir():
            return c
    return proj_dir if proj_dir.is_dir() else None


def _norm_meta_path_key(fp: Optional[Union[str, legacy.Path]]) -> str:
    """Normalize file paths identically to ImportFromXUATDialog._norm_file_str."""
    if not fp:
        return ""
    try:
        return legacy.os.path.normcase(legacy.os.path.normpath(str(legacy.Path(fp).resolve())))
    except Exception:
        return legacy.os.path.normcase(legacy.os.path.abspath(str(fp)))


def _extract_or_compute_bundle_fingerprint(
    self, doc: Any, file_path: legacy.Path
) -> Optional[legacy.FileFingerprint]:
    """Return stamped FileFingerprint from doc or safely compute from disk if available."""
    stamped = getattr(doc, "_source_fingerprint", None)
    if isinstance(stamped, legacy.FileFingerprint):
        return stamped
    try:
        p = legacy.Path(file_path)
        if p.is_file():
            return legacy.compute_file_fingerprint(p)
    except Exception as exc:
        if getattr(self, "logger", None):
            self.logger.warning(
                "File I/O",
                f"Could not compute bundle fingerprint for '{file_path}': {exc}",
            )
    return None


def _is_lipsync_doc(doc: Any) -> bool:
    """Return True when *doc* is a LipSyncOthersDocument (capability-based)."""
    return doc is not None and (
        isinstance(doc, legacy.LipSyncOthersDocument)
        or getattr(doc, "doc_kind", "") == "lipsync_others"
    )


def _lipsync_context_tag(cls, doc: Any) -> str:
    """Return read-only UI speaker context tag such as '[lipsync_love_1001]'."""
    meta = getattr(doc, "meta", None)
    asset_name = str(getattr(meta, "asset_name", "") or "").strip()
    if not asset_name:
        fn = str(getattr(meta, "filename", "") or "").strip()
        asset_name = legacy.Path(fn).stem if fn else "lipsync"
    return f"[{asset_name}]"


def _load_supported_bundle(
    cls, file_path: legacy.Path
) -> Tuple[Any, Any, Any, str, str]:
    """Load ADV StoryDocument first (preserving legacy load_bundle_story monkey-patches),
    falling back to MonoBehaviours ONLY on NoTextAssetBundleError.
    """
    try:
        doc, env, obj, asset_name = legacy.load_bundle_story(file_path)
        doc._bundle_asset_name = asset_name
        return doc, env, obj, asset_name, "story"
    except legacy.NoTextAssetBundleError:
        try:
            doc, env, obj, asset_name, _fp = legacy.load_bundle_lipsync_with_fingerprint(
                file_path, require_japanese=False
            )
            return doc, env, obj, asset_name, "lipsync_others"
        except legacy.MonoBehaviourNotFoundError:
            doc, env, obj, asset_name, _fp = legacy.load_bundle_subtitle_with_fingerprint(file_path)
            return doc, env, obj, asset_name, "movie_subtitle"


def _sync_speaker_controls_for_doc(self, doc: Any, box: Any) -> None:
    """Set speaker entry/dropdown state and display text for the active document/box.

    For LipSyncOthersDocument, disables entry_speaker and shows read-only context tag
    (e.g. '[lipsync_love_1001]') while keeping box.speaker == '' in model/CSIF/XUAT.
    """
    is_ls = self._is_lipsync_doc(doc)
    sp_state = "disabled" if is_ls else "normal"
    if hasattr(self, "entry_speaker"):
        self.entry_speaker.config(state=sp_state)
    if hasattr(self, "btn_speaker_dropdown"):
        self.btn_speaker_dropdown.config(state=sp_state)
    if hasattr(self, "speaker_var"):
        self.speaker_var.set(self._lipsync_context_tag(doc) if is_ls else box.speaker)
        if not is_ls:
            self._stamp_widget_owner("speaker", self._expected_widget_owner("speaker"))
        else:
            self._clear_widget_owners("speaker")


def _reject_unsupported_structural_op(self, op_label: str) -> bool:
    """Fail closed with user feedback when doc disables structural edits. Returns True if blocked."""
    doc = getattr(self, "current_doc", None)
    if doc is not None and not bool(getattr(doc, "supports_structural_edits", True)):
        msg = f"{op_label} is not supported for LipSyncOthers bundles."
        if hasattr(self, "show_toast"):
            self.show_toast(msg)
        if hasattr(self, "set_status"):
            self.set_status(msg, is_error=True)
        return True
    return False


def open_file(self, file_path: Union[str, legacy.Path], reload_from_disk: bool = False, refresh_ui: bool = True) -> bool:
    """Open and display a .unity3d bundle or plain-text script file."""
    tier2_input = legacy.Path(file_path).absolute()
    file_path = legacy.Path(file_path).resolve()
    if legacy.canonical_path_key(file_path) in vars(self).get("_bundle_mutating", ()):
        self.set_status("Bundle recovery in progress. Try again when it finishes.", is_error=True)
        return False
    if not file_path.is_file():
        self.logger.error("File I/O", f"Cannot find file: {file_path}")
        legacy.messagebox.showerror("File Error", f"Cannot find file: {file_path}")
        return False

    staged = None
    ext = file_path.suffix.lower()

    # Cache-hit switches do not need a disk load, but still flush the old
    # editor context after staging/target resolution succeeds.
    cache_k = (
        self._find_open_doc_key(file_path)
        if hasattr(self, "_find_open_doc_key")
        else (file_path if file_path in self.open_documents else None)
    )
    if not reload_from_disk and cache_k is not None and cache_k in self.open_documents:
        entry = self.open_documents[cache_k]
        staged = {
            "kind": "cache",
            "entry": entry,
            "doc": entry.get("doc"),
            "env": entry.get("env"),
            "obj": entry.get("obj"),
            "is_bundle": entry.get("is_bundle", False),
            "dirty": entry.get("dirty", False),
            "plain_text": entry.get("plain_text", ""),
            "status": f"Switched to {file_path.name}",
        }
    elif ext in (".unity3d", ".asset"):
        try:
            doc, env, obj, asset_name, bundle_kind = self._load_supported_bundle(file_path)
            fp = self._extract_or_compute_bundle_fingerprint(doc, file_path)
            sub = legacy.SubtitleSession(doc) if bundle_kind == "movie_subtitle" else None
            count = len(doc.rows) if sub else len(doc.boxes)
            unit_label = "subtitle cues" if sub else "editable rows" if bundle_kind == "lipsync_others" else "dialogue boxes"
            staged = {
                "kind": "bundle",
                "doc": None if sub else doc,
                "env": env,
                "obj": obj,
                "asset_name": asset_name,
                "is_bundle": True,
                "dirty": False,
                "plain_text": "",
                "status": (
                    f"Loaded Bundle: {file_path.name} ({asset_name}) | "
                    f"Size: {file_path.stat().st_size / 1024:.1f} KB | "
                    f"{count} {unit_label}"
                ),
                "cache": {
                    "subtitle": sub,
                    "doc": None if sub else doc,
                    "env": env,
                    "obj": obj,
                    "is_bundle": True,
                    "dirty": False,
                    "plain_text": "",
                    "boxes_count": 0 if sub else count,
                    "source_fingerprint": fp,
                },
            }
        except legacy.UnsupportedLipSyncBundleError as e:
            self.logger.warning("File I/O", f"Unsupported LipSyncOthers bundle '{file_path.name}': {e}")
            legacy.messagebox.showerror("Unsupported LipSyncOthers Bundle", f"Cannot open '{file_path.name}' for editing:\n{e}")
            return False
        except Exception as e:
            self.logger.exception(f"Failed to open bundle '{file_path.name}':", e)
            legacy.messagebox.showerror("Bundle Load Error", f"Failed to open '{file_path.name}':\n{e}")
            return False
    else:
        try:
            decoded = legacy.read_text_file_strictly(file_path)
            text_fp = self._extract_or_compute_bundle_fingerprint(None, file_path)
            content = decoded.text
            if content.startswith("#!priconne-story"):
                doc = legacy.StoryDocument.from_v2_text(content)
                staged = {
                    "kind": "v2",
                    "doc": doc,
                    "env": None,
                    "obj": None,
                    "is_bundle": False,
                    "dirty": False,
                    "plain_text": "",
                    "status": f"Loaded Script: {file_path.name} | {len(doc.boxes)} dialogue boxes",
                    "cache": {
                        "doc": doc,
                        "env": None,
                        "obj": None,
                        "is_bundle": False,
                        "dirty": False,
                        "plain_text": "",
                        "boxes_count": len(doc.boxes),
                        "encoding": decoded.encoding,
                        "has_bom": decoded.has_bom,
                        "newline": decoded.newline,
                        "saved_text": content,
                        "source_fingerprint": text_fp,
                    },
                }
            else:
                staged = {
                    "kind": "text",
                    "doc": None,
                    "env": None,
                    "obj": None,
                    "is_bundle": False,
                    "dirty": False,
                    "plain_text": content,
                    "status": f"Opened Text File: {file_path.name}",
                    "cache": {
                        "doc": None,
                        "env": None,
                        "obj": None,
                        "is_bundle": False,
                        "dirty": False,
                        "plain_text": content,
                        "boxes_count": 0,
                        "encoding": decoded.encoding,
                        "has_bom": decoded.has_bom,
                        "newline": decoded.newline,
                        "saved_text": content,
                        "source_fingerprint": text_fp,
                    },
                }
        except Exception as e:
            self.logger.exception(f"Failed to read '{file_path.name}':", e)
            legacy.messagebox.showerror("File Load Error", f"Failed to read '{file_path.name}':\n{e}")
            return False

    # Flush the previous context only after the target is ready. Resolve
    # the actual editor widget explicitly; focus must not decide this switch.
    if not self._flush_active_widget():
        if staged["kind"] == "bundle":
            legacy.dispose_unity_env(staged["env"])
        return False

    self._save_active_document_state()
    self._exit_raw_edit_mode(refresh=False)
    if hasattr(self, "_cancel_mtl_box_requests"):
        self._cancel_mtl_box_requests()
    if hasattr(self, "_cancel_mtl_all_batch"):
        self._cancel_mtl_all_batch()

    doc = staged["doc"]
    self.subtitle_session = (staged.get("entry") or staged.get("cache") or {}).get("subtitle")
    is_bundle = staged["is_bundle"]
    plain_text = staged["plain_text"]

    self.current_file_path = file_path
    self._clear_widget_owners()
    self._qe_session = None
    self._qe_stale = True
    self._speaker_ac_user_typed = False
    if hasattr(self, "_reset_speaker_pin"):
        self._reset_speaker_pin(notify=False)
    if hasattr(self, "undo_journal") and hasattr(self.undo_journal, "set_active_file"):
        self.undo_journal.set_active_file(str(file_path))
    self.current_doc = doc
    self.current_unity_env = staged["env"]
    self.current_text_obj = staged["obj"]
    self.is_bundle_file = is_bundle
    self._plain_text_content = plain_text
    self._as_highlighted_idx = None

    if staged["kind"] == "cache":
        entry = staged["entry"]
        if not entry.get("glossary_lifetime_id"):
            entry["glossary_lifetime_id"] = self._new_doc_lifetime_id()
        self._active_doc_lifetime_id = str(entry["glossary_lifetime_id"])
        self.is_dirty = bool(entry.get("dirty", False))
        self.current_box_idx = int(entry.get("current_box_idx", 0))
        self.is_box0_active = bool(entry.get("is_box0_active", False))
        raw_sel = entry.get("selected_boxes", set())
        if isinstance(raw_sel, (set, list, tuple)):
            doc_len = len(doc.boxes) if (doc is not None and getattr(doc, "boxes", None)) else 0
            has_meta = bool(doc is not None and callable(getattr(doc, "has_metadata", None)) and doc.has_metadata())
            self._selected_boxes = {
                int(i) for i in raw_sel
                if isinstance(i, int) and ((i == -1 and has_meta) or (0 <= i < doc_len))
            }
        else:
            self._selected_boxes = set()
        self._reset_as_selection_anchor()
        self._locked_box_uids = set(entry.get("locked_box_uids", set()))
        self._modified_box_uids = set(entry.get("modified_box_uids", set()))
        self._original_jp_by_uid = dict(entry.get("original_jp_by_uid", {}))
        meta_key = self._norm_meta_path_key(file_path)
        if meta_key and meta_key not in self._original_metadata_by_path:
            orig_m = entry.get("original_metadata")
            if isinstance(orig_m, dict):
                self._original_metadata_by_path[meta_key] = dict(orig_m)
    else:
        self.current_box_idx = 0
        self.is_box0_active = False
        self._selected_boxes = set()
        self._reset_as_selection_anchor()
        self.is_dirty = staged["dirty"]
        self._locked_box_uids = set()
        self._modified_box_uids = set()
        staged_cache = staged.get("cache")
        if isinstance(doc, legacy.StoryDocument) and doc.boxes:
            try:
                open_sha = self._get_file_sha256_safe(file_path, staged_cache)
                if open_sha:
                    legacy.restore_artificial_box_tags(
                        self._get_artificial_box_registry_path(),
                        open_sha,
                        doc,
                        is_bundle=is_bundle,
                    )
                    doc._adv_lifetime = object()
            except Exception as exc:
                if getattr(self, "logger", None):
                    self.logger.warning(
                        "PA-04",
                        f"Could not restore artificial-box registry for '{file_path.name}': {exc}",
                    )
        self._original_jp_by_uid = (
            {
                legacy._get_box_uid(b): b.clean_text
                for i, b in enumerate(doc.boxes)
                if legacy._get_box_uid(b) is not None and not legacy.is_artificial_box(doc, i)
            }
            if doc is not None and doc.boxes
            else {}
        )
        new_lifetime_id = self._new_doc_lifetime_id()
        self._active_doc_lifetime_id = new_lifetime_id
        if staged_cache is not None:
            staged_cache["glossary_lifetime_id"] = new_lifetime_id
            staged_cache["current_box_idx"] = 0
            staged_cache["is_box0_active"] = False
            staged_cache["selected_boxes"] = set()
            staged_cache["locked_box_uids"] = set()
            staged_cache["modified_box_uids"] = set()
            staged_cache["original_jp_by_uid"] = dict(self._original_jp_by_uid)
    if not self.is_box0_active and hasattr(self, "_clear_hidden_box0_widgets"):
        self._clear_hidden_box0_widgets()

    if staged["kind"] != "cache":
        # Dispose prior UnityPy environment and prune prior caches BEFORE registering new JP keys (MAP-028 / MAP-029)
        prior_k = (
            self._find_open_doc_key(file_path)
            if hasattr(self, "_find_open_doc_key")
            else (file_path if file_path in self.open_documents else None)
        )
        if reload_from_disk and prior_k is not None and prior_k in self.open_documents:
            prior_entry = self.open_documents.pop(prior_k)
            if hasattr(self, "undo_journal") and hasattr(self.undo_journal, "prune_file"):
                self.undo_journal.prune_file(str(prior_k))
                if hasattr(self.undo_journal, "set_active_file"):
                    self.undo_journal.set_active_file(str(file_path))
            if isinstance(prior_entry, dict):
                self._invalidate_glossary_lifetime(prior_entry.get("glossary_lifetime_id"))
                prior_doc = prior_entry.get("doc")
                prior_jp_uids = (
                    list(prior_entry.get("original_jp_by_uid", {}).keys())
                    if isinstance(prior_entry.get("original_jp_by_uid"), dict)
                    else ()
                )
                if hasattr(self, "_prune_document_caches"):
                    self._prune_document_caches(prior_k, prior_doc, extra_uids=prior_jp_uids)
                if prior_entry.get("env"):
                    legacy.dispose_unity_env(prior_entry["env"])
                prior_entry.clear()

    if doc is not None and doc.boxes:
        self.current_box_idx = max(0, min(self.current_box_idx, len(doc.boxes) - 1))
        self._locked_boxes = {i for i, b in enumerate(doc.boxes) if legacy._get_box_uid(b) in self._locked_box_uids}
        self._modified_boxes = {i for i, b in enumerate(doc.boxes) if legacy._get_box_uid(b) in self._modified_box_uids}
        self._original_box_texts = {i: self._original_jp_by_uid.get(legacy._get_box_uid(b), "") for i, b in enumerate(doc.boxes)}
        if staged["kind"] == "cache":
            # Never backfill missing UIDs from b.clean_text on cache-hit tab switch (MAP-029)
            if hasattr(self, "sync_manager") and self.sync_manager is not None:
                for b in doc.boxes:
                    b_uid = legacy._get_box_uid(b)
                    if b_uid is not None and b_uid in self._original_jp_by_uid:
                        jp_txt = self._original_jp_by_uid[b_uid]
                        if jp_txt:
                            self.sync_manager.register_jp_key(b_uid, jp_txt)
        else:
            for i, b in enumerate(doc.boxes):
                if legacy.is_artificial_box(doc, i):
                    continue
                b_uid = legacy._get_box_uid(b)
                if b_uid is not None:
                    if b_uid not in self._original_jp_by_uid:
                        self._original_jp_by_uid[b_uid] = b.clean_text
                    if hasattr(self, "sync_manager") and self.sync_manager is not None:
                        self.sync_manager.register_jp_key(b_uid, self._original_jp_by_uid[b_uid])
    else:
        self.current_box_idx = 0
        self._locked_boxes = set()
        self._modified_boxes = set()
        self._original_box_texts = {}

    if hasattr(self, "recent_files"):
        if file_path in self.recent_files:
            self.recent_files.remove(file_path)
    else:
        self.recent_files = []
    self.recent_files.insert(0, file_path)
    self.recent_files = self.recent_files[:15]
    self.last_opened_dir = file_path.parent
    self.title(self._build_window_title())

    if staged["kind"] == "cache":
        entry = staged["entry"]
        if not entry.get("glossary_lifetime_id"):
            entry["glossary_lifetime_id"] = self._new_doc_lifetime_id()
        self._active_doc_lifetime_id = str(entry["glossary_lifetime_id"])
        self.is_dirty = bool(entry.get("dirty", False))
    else:
        if doc is not None and isinstance(staged.get("cache"), dict):
            from core.raw_text_snapshot import capture_raw_text_snapshot
            staged["cache"]["raw_text_snapshot"] = capture_raw_text_snapshot(doc)
        self.open_documents[file_path] = staged["cache"]
        if is_bundle and isinstance(doc, legacy.StoryDocument):
            from ui.kernels import tier2_kernel
            staged["cache"]["tier2_alias"] = str(tier2_input) != str(file_path)
            tier2_kernel.attach(self, file_path, staged["cache"])
        # Q-08: Record immutable original Box 0 metadata snapshot after cache pruning
        meta_key = self._norm_meta_path_key(file_path)
        if meta_key and isinstance(staged.get("cache"), dict):
            orig_m = (
                dict(doc.get_metadata() or {})
                if doc is not None and callable(getattr(doc, "get_metadata", None))
                else {}
            )
            staged["cache"]["original_metadata"] = dict(orig_m)
            self._original_metadata_by_path[meta_key] = dict(orig_m)
        # Record a fresh saved-state checkpoint for newly loaded documents
        self._record_saved_checkpoint(file_path, self.subtitle_session.doc if self.subtitle_session else doc, plain_text)

    if refresh_ui:
        self._sync_preview_toggle_availability()
        self._update_views()
        self._dirty_state_changed()
        self._sync_edit_menu_states()
        self.lbl_status.config(text=staged["status"])

    if staged["kind"] == "bundle":
        self.logger.info(
            "File I/O",
            f"Opened bundle '{file_path}' (asset={staged['asset_name']}, rows={count})",
        )
    elif staged["kind"] == "v2":
        self.logger.info("File I/O", f"Opened v2 script '{file_path}' (boxes={len(doc.boxes)})")
    elif staged["kind"] == "text":
        self.logger.info("File I/O", f"Opened plain text file '{file_path}' ({len(plain_text)} chars)")
    return True


def _update_views(self) -> None:
    """Update Game Display View (Page or Continuous, Raw or Compiled Preview) and Raw AST View."""
    if vars(self).get("adv_inspector") is not None:
        try:
            self.adv_inspector.cancel_edit()
        except Exception:
            pass
    if callable(getattr(self, "_close_speaker_autocomplete", None)):
        try:
            self._close_speaker_autocomplete()
        except Exception:
            pass
    if getattr(self, "_adv_projection", None) and self._adv_projection[0] is not self.current_doc:
        self._adv_projection = None
    if self._current_adv_state() is None:
        self._clear_dialogue_estimate()
    if vars(self).get("subtitle_session"):
        if vars(self).get("_subtitle_workspace") is None:
            from ui.subtitle_editor import SubtitleWorkspaceController
            self._subtitle_workspace = SubtitleWorkspaceController(self)
        self._subtitle_workspace.show(self.subtitle_session)
        legacy.sync_box_actions(self)
        return
    if vars(self).get("_subtitle_workspace"):
        self._subtitle_workspace.hide()
    self._update_empty_state_visibility()
    self._sync_preview_toggle_availability()
    self._update_dialogue_select_box_ui()
    self._update_select_all_boxes_ui()
    if hasattr(self, "_sync_raw_edit_buttons"):
        self._sync_raw_edit_buttons()
    compiled = self.var_preview_compiled.get()
    if hasattr(self, "_update_quick_edit_tab_visibility"):
        self._update_quick_edit_tab_visibility()
    if hasattr(self, "_refresh_raw_text_panel"):
        self._refresh_raw_text_panel()

    if not self.current_doc:
        if hasattr(self, "panel_box0_metadata") and self._is_widget_packed(self.panel_box0_metadata):
            self.panel_box0_metadata.pack_forget()
        self._clear_hidden_box0_widgets()
        from ui.kernels.adv_host_kernel import ensure_clean_editor_and_ruler_packed
        from ui.live_preview import hide_story_preview
        hide_story_preview(self)
        ensure_clean_editor_and_ruler_packed(self)
        self._clear_card_registry()  # S4: prune stale card refs on plain-text / empty state
        self.speaker_var.set("")
        legacy.sync_pa01_nav_capsule(self, 0, 0, False)
        legacy.update_voice_cue_badge(self, "", 0)

        self._clear_widget_owners("dialogue", "continuous", "box0", "quick_edit", "speaker")
        self.txt_dialogue.config(state="normal")
        self.txt_dialogue.delete("1.0", legacy.tk.END)
        if compiled:
            self._insert_compiled_ngui_text(self.txt_dialogue, "1.0", self._plain_text_content)
            self.txt_dialogue.config(state="disabled")
            self._clear_widget_owners("dialogue")
        else:
            self.txt_dialogue.insert("1.0", self._plain_text_content)
            rendered_plain = self.txt_dialogue.get("1.0", "end-1c")
            if rendered_plain == self._plain_text_content:
                if hasattr(self.txt_dialogue, "edit_modified"):
                    try:
                        self.txt_dialogue.edit_modified(False)
                    except Exception:
                        pass
                self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
            else:
                self._clear_widget_owners("dialogue")
            self._highlight_ngui_tags()
            self._highlight_dialogue_matches()
        self._auto_resize_dialogue_box()

        self.txt_continuous.config(state="normal")
        self.txt_continuous.delete("1.0", legacy.tk.END)
        if compiled:
            self._insert_compiled_ngui_text(self.txt_continuous, "1.0", self._plain_text_content)
            self.txt_continuous.config(state="disabled")
            self._clear_widget_owners("continuous")
        else:
            self.txt_continuous.insert("1.0", self._plain_text_content)
            rendered_cont = self.txt_continuous.get("1.0", "end-1c")
            if rendered_cont == self._plain_text_content:
                if hasattr(self.txt_continuous, "edit_modified"):
                    try:
                        self.txt_continuous.edit_modified(False)
                    except Exception:
                        pass
                self._stamp_widget_owner("continuous", self._expected_widget_owner("continuous"))
            else:
                self._clear_widget_owners("continuous")
            self._highlight_ngui_tags()
            self._highlight_continuous_matches()

        try:
            self.txt_raw.config(state="normal")
            self.txt_raw.delete("1.0", legacy.tk.END)
            if self.current_file_path:
                self.txt_raw.insert("1.0", f"(Plain text file: {self.current_file_path})")
        finally:
            self.txt_raw.config(state="disabled")
        self._refresh_mtl_drawer_box()
        if hasattr(self, "_refresh_quick_edit_pane"):
            self._refresh_quick_edit_pane()
        self._sync_edit_menu_states()
        return

    if not self.current_doc.boxes:
        self._clear_widget_owners()
        if hasattr(self, "panel_box0_metadata") and self._is_widget_packed(self.panel_box0_metadata):
            self.panel_box0_metadata.pack_forget()
        self._clear_hidden_box0_widgets()
        from ui.kernels.adv_host_kernel import ensure_clean_editor_and_ruler_packed
        from ui.live_preview import hide_story_preview
        hide_story_preview(self)
        ensure_clean_editor_and_ruler_packed(self)
        self.speaker_var.set("")
        legacy.update_voice_cue_badge(self, "", 0)
        self.txt_dialogue.config(state="normal")
        self.txt_dialogue.delete("1.0", legacy.tk.END)
        self.txt_continuous.config(state="normal")
        self.txt_continuous.delete("1.0", legacy.tk.END)
        try:
            self.txt_raw.config(state="normal")
            self.txt_raw.delete("1.0", legacy.tk.END)
        finally:
            self.txt_raw.config(state="disabled")
        legacy.sync_pa01_nav_capsule(self, 0, 0, False)
        self._auto_resize_dialogue_box()
        self._refresh_mtl_drawer_box()
        if hasattr(self, "_refresh_quick_edit_pane"):
            self._refresh_quick_edit_pane()
        self._sync_edit_menu_states()
        return

    if self.is_box0_active:
        if not self.current_doc or not self.current_doc.has_metadata():
            self.is_box0_active = False
            self._sync_preview_toggle_availability()
            compiled = self.var_preview_compiled.get()
        else:
            self._update_top_header_title()
            total_boxes = len(self.current_doc.boxes)
            self.speaker_var.set("")
            if hasattr(self, "entry_speaker"):
                self.entry_speaker.config(state="disabled")
            if hasattr(self, "btn_speaker_dropdown"):
                self.btn_speaker_dropdown.config(state="disabled")
            legacy.sync_pa01_nav_capsule(self, 0, total_boxes, True)
            legacy.update_voice_cue_badge(self, "", 0)
            if hasattr(self, "btn_lock_box") and self.btn_lock_box.winfo_exists():
                lock_bg = self.theme["bg_panel"]
                lock_fg = legacy.best_contrast_fg(lock_bg, self.theme["fg_text"], "#ffffff")
                ico_lock = legacy.load_pa01_icon(self, "lock_open", bg_hex=lock_bg, size=(18, 18))
                lock_kw = {"text": "🔓", "bg": lock_bg, "fg": lock_fg, "bd": 0, "relief": "flat", "highlightthickness": 0}
                if ico_lock is not None:
                    lock_kw["image"] = ico_lock
                    lock_kw["compound"] = "none"
                    self.btn_lock_box._pa01_icon_ref = ico_lock
                self.btn_lock_box.config(**lock_kw)
            if hasattr(self, "btn_prev"):
                self.btn_prev.config(state="disabled")
            if hasattr(self, "btn_next"):
                self.btn_next.config(state="normal" if total_boxes > 0 else "disabled")

            if self.var_continuous_view.get():
                self._clear_widget_owners()
                self._render_continuous_view()
                self._focus_continuous_box(-1, move_cursor=True)
            else:
                self._clear_widget_owners("dialogue", "speaker", "quick_edit")
                from ui.live_preview import set_preview_mode
                set_preview_mode(self, "off", render=False)
                if hasattr(self, "clean_editor_row") and self._is_widget_packed(self.clean_editor_row):
                    self.clean_editor_row.pack_forget()
                if hasattr(self, "ruler_clean") and self._is_widget_packed(self.ruler_clean):
                    self.ruler_clean.pack_forget()
                if hasattr(self, "panel_box0_metadata") and not self._is_widget_packed(self.panel_box0_metadata):
                    self.panel_box0_metadata.pack(fill="both", expand=True)
                legacy.sync_select_box_placement(self)

                meta = self.current_doc.get_metadata()
                self.var_box0_title.set(meta.get("title", ""))
                self.var_box0_subtitle.set(meta.get("subtitle", ""))
                self.txt_box0_summary.delete("1.0", legacy.tk.END)
                self.txt_box0_summary.insert("1.0", meta.get("summary", ""))
                self._stamp_widget_owner("box0", self._expected_widget_owner("box0"))
                self._update_box0_char_counter()
                self.gd_canvas.yview_moveto(0.0)
                dual = getattr(self, "_dual_view_controller", None)
                if dual is not None:
                    dual.refresh_source()

            self._update_raw_view()
            self._update_char_overflow_indicator()
            if hasattr(self, "_refresh_quick_edit_pane"):
                self._refresh_quick_edit_pane()
            if hasattr(self, "_translator_dialog") and self._translator_dialog and self._translator_dialog.winfo_exists():
                self._translator_dialog.refresh_box()
            if hasattr(self, "_refresh_raw_text_panel"):
                self._refresh_raw_text_panel()
            self._sync_edit_menu_states()
            return

    if hasattr(self, "panel_box0_metadata") and self._is_widget_packed(self.panel_box0_metadata):
        self.panel_box0_metadata.pack_forget()
    self._clear_hidden_box0_widgets()
    from ui.kernels.adv_host_kernel import ensure_clean_editor_and_ruler_packed
    ensure_clean_editor_and_ruler_packed(self)

    total_boxes = len(self.current_doc.boxes)
    self.current_box_idx = max(0, min(self.current_box_idx, total_boxes - 1))
    box = self.current_doc.boxes[self.current_box_idx]

    self._sync_speaker_controls_for_doc(self.current_doc, box)
    self._speaker_ac_user_typed = False
    legacy.sync_pa01_nav_capsule(self, self.current_box_idx, total_boxes, False)
    if hasattr(self, "lbl_voice_cue"):
        legacy.update_voice_cue_badge(self, box.voice_cue, len(box.segs))
    if hasattr(self, "lbl_segs_badge"):
        self.lbl_segs_badge.config(text="")

    if hasattr(self, "btn_lock_box") and self.btn_lock_box.winfo_exists():
        is_locked = self.current_box_idx in self._locked_boxes
        lock_bg = self.theme["accent_yellow"] if is_locked else self.theme["bg_panel"]
        lock_fg = legacy.best_contrast_fg(lock_bg, self.theme["fg_text"], "#ffffff")
        ico_lock = legacy.load_pa01_icon(self, "lock_closed" if is_locked else "lock_open", bg_hex=lock_bg, size=(18, 18))
        lock_kw = {
            "text": "🔒" if is_locked else "🔓",
            "bg": lock_bg,
            "fg": lock_fg,
            "bd": 0,
            "relief": "flat",
            "highlightthickness": 0,
        }
        if ico_lock is not None:
            lock_kw["image"] = ico_lock
            lock_kw["compound"] = "none"
            self.btn_lock_box._pa01_icon_ref = ico_lock
        self.btn_lock_box.config(**lock_kw)

    if hasattr(self, "btn_prev"):
        can_prev = (self.current_box_idx > 0) or (self.current_doc and self.current_doc.has_metadata())
        self.btn_prev.config(state="normal" if can_prev else "disabled")
    if hasattr(self, "btn_next"):
        self.btn_next.config(state="normal" if self.current_box_idx < total_boxes - 1 else "disabled")

    if self.var_continuous_view.get():
        self._clear_widget_owners("dialogue")
        self._render_continuous_view()
        self._focus_continuous_box(self.current_box_idx, move_cursor=True)
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None and getattr(dual, "active", False):
            dual._sync_pool_cards()
    else:
        prev_sup = getattr(self, "_suppress_continuous_events", False)
        self._suppress_continuous_events = True
        self._clear_widget_owners("dialogue", "continuous")
        try:
            self.txt_dialogue.config(state="normal")
            self.txt_dialogue.delete("1.0", legacy.tk.END)
            self.txt_dialogue.insert("1.0", box.clean_text)
            if self.txt_dialogue.get("1.0", "end-1c") == box.clean_text:
                self.txt_dialogue.edit_modified(False)
                self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
            else:
                self._clear_widget_owners("dialogue")
            self._highlight_ngui_tags()
            self._highlight_dialogue_matches()
            self._highlight_secret_whitespace(self.txt_dialogue)
            self._update_gutter_clean()
            self.gd_canvas.yview_moveto(0.0)
            self._auto_resize_dialogue_box()
        except Exception as exc:
            if vars(self).get("logger"):
                self.logger.warning("Views", f"Dialogue render warning: {exc}")
            try:
                if (
                    hasattr(self, "txt_dialogue")
                    and self.txt_dialogue.winfo_exists()
                    and self.txt_dialogue.get("1.0", "end-1c") == box.clean_text
                ):
                    self.txt_dialogue.edit_modified(False)
                    self.txt_dialogue.config(state="normal")
                    self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
                else:
                    self._clear_widget_owners("dialogue")
            except Exception:
                self._clear_widget_owners("dialogue")
        finally:
            self._suppress_continuous_events = prev_sup

    if not self.var_continuous_view.get():
        legacy.sync_select_box_placement(self)
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None:
            dual.refresh_source()
        from ui.live_preview import sync_split
        sync_split(self, render=True)

    self._update_raw_view()
    self._update_char_overflow_indicator()
    self._refresh_mtl_drawer_box()
    if hasattr(self, "_refresh_quick_edit_pane"):
        self._refresh_quick_edit_pane()
    if hasattr(self, "_translator_dialog") and self._translator_dialog and self._translator_dialog.winfo_exists():
        self._translator_dialog.refresh_box()
    if hasattr(self, "_refresh_raw_text_panel"):
        self._refresh_raw_text_panel()
    self._sync_edit_menu_states()


def _update_raw_view(self) -> None:
    """Render Raw AST View (or read-only LipSyncOthers inspector) and highlight active box/row."""
    if getattr(self, "_raw_edit_mode", False):
        return
    self.txt_raw.config(state="normal")
    try:
        self.txt_raw.delete("1.0", legacy.tk.END)
        if not self.current_doc:
            return

        if callable(getattr(self.current_doc, "render_raw_view_lines", None)):
            active_idx = (
                None
                if getattr(self, "is_box0_active", False)
                else self.current_box_idx
            )
            raw_lines, active_line = self.current_doc.render_raw_view_lines(active_idx)
            self.txt_raw.insert("1.0", "\n".join(raw_lines))
            if active_line is not None:
                self.txt_raw.see(f"{active_line}.0")
            return

        active_rec_indices = set()
        if getattr(self, "is_box0_active", False) and self.current_doc:
            for idx, r in enumerate(self.current_doc.records):
                if (r.cmd_id == 0 and len(r.args) > 0 and r.args[0]) or \
                   (r.cmd_id == 32 and len(r.args) > 0 and r.args[0]) or \
                   (r.cmd_id == 1 and len(r.args) > 0 and r.args[0]):
                    active_rec_indices.add(idx)
        elif self.current_doc and self.current_doc.boxes and 0 <= self.current_box_idx < len(self.current_doc.boxes):
            active_box = self.current_doc.boxes[self.current_box_idx]
            active_uids = {s.record.uid for s in active_box.segs}
            active_rec_indices = {i for i, r in enumerate(self.current_doc.records) if r.uid in active_uids}

        raw_lines = []
        first_active_line = None
        for i, r in enumerate(self.current_doc.records):
            args_str = "  ".join(f"'{a}'" for a in r.args)
            is_active = i in active_rec_indices
            if is_active and first_active_line is None:
                first_active_line = i + 1
            marker = " >> " if is_active else "    "
            official = legacy.format_official_command_label(r.cmd_id)
            raw_lines.append(f"{marker}[{i:03d}] {r.cmd_name:<14} {args_str} | {official}")

        self.txt_raw.insert("1.0", "\n".join(raw_lines))
        if first_active_line is not None:
            self.txt_raw.see(f"{first_active_line}.0")
    finally:
        self.txt_raw.config(state="disabled")


def _sync_raw_edit_buttons(self) -> None:
    """Sync visibility and enabled state of Raw Commands edit/apply/cancel buttons."""
    in_edit = bool(getattr(self, "_raw_edit_mode", False))
    can_edit_raw = self.current_doc is not None and bool(
        getattr(self.current_doc, "supports_raw_commands_edit", True)
    )
    if hasattr(self, "btn_edit_raw") and self.btn_edit_raw.winfo_exists():
        if in_edit:
            self.btn_edit_raw.pack_forget()
        else:
            self.btn_edit_raw.config(state="normal" if can_edit_raw else "disabled")
            if not self.btn_edit_raw.winfo_manager():
                self.btn_edit_raw.pack(side="right", padx=(4, 0))
    if hasattr(self, "btn_apply_raw") and self.btn_apply_raw.winfo_exists():
        if in_edit:
            if not self.btn_apply_raw.winfo_manager():
                self.btn_apply_raw.pack(side="right", padx=(4, 0))
        else:
            self.btn_apply_raw.pack_forget()
    if hasattr(self, "btn_cancel_raw") and self.btn_cancel_raw.winfo_exists():
        if in_edit:
            if not self.btn_cancel_raw.winfo_manager():
                self.btn_cancel_raw.pack(side="right", padx=(4, 0))
        else:
            self.btn_cancel_raw.pack_forget()


def _sync_clean_view_to_current_box(self) -> None:
    """
    Synchronize Page View dialogue and header controls to current_box_idx
    without tearing down the entire Continuous View canvas.
    """
    if getattr(self, "is_box0_active", False):
        return
    if not self.current_doc or not self.current_doc.boxes:
        return
    total = len(self.current_doc.boxes)
    self.current_box_idx = max(0, min(self.current_box_idx, total - 1))
    box = self.current_doc.boxes[self.current_box_idx]

    self._sync_speaker_controls_for_doc(self.current_doc, box)
    self._speaker_ac_user_typed = False
    if hasattr(self, "lbl_box_counter"):
        legacy.sync_pa01_nav_capsule(self, self.current_box_idx, total, False)
    if hasattr(self, "lbl_voice_cue"):
        legacy.update_voice_cue_badge(self, box.voice_cue, len(box.segs))
    if hasattr(self, "lbl_segs_badge"):
        self.lbl_segs_badge.config(text="")
    self._update_dialogue_select_box_ui()

    if hasattr(self, "txt_dialogue") and self.txt_dialogue.winfo_exists() and not self.var_continuous_view.get():
        self._clear_widget_owners("dialogue")
        try:
            self.txt_dialogue.config(state="normal")
            self.txt_dialogue.delete("1.0", legacy.tk.END)
            self.txt_dialogue.insert("1.0", box.clean_text)
            if self.txt_dialogue.get("1.0", "end-1c") == box.clean_text:
                if hasattr(self.txt_dialogue, "edit_modified"):
                    try:
                        self.txt_dialogue.edit_modified(False)
                    except Exception:
                        pass
                self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
            else:
                self._clear_widget_owners("dialogue")
            self._highlight_ngui_tags()
            self._highlight_dialogue_matches()
            self._auto_resize_dialogue_box()
        except Exception as exc:
            if vars(self).get("logger"):
                self.logger.warning("Views", f"Clean view sync warning: {exc}")
            try:
                if self.txt_dialogue.get("1.0", "end-1c") == box.clean_text:
                    if hasattr(self.txt_dialogue, "edit_modified"):
                        self.txt_dialogue.edit_modified(False)
                    self._stamp_widget_owner("dialogue", self._expected_widget_owner("dialogue"))
                else:
                    self._clear_widget_owners("dialogue")
            except Exception:
                self._clear_widget_owners("dialogue")
    self._update_char_overflow_indicator()

    if hasattr(self, "btn_prev"):
        can_prev = (self.current_box_idx > 0) or (self.current_doc and self.current_doc.has_metadata())
        self.btn_prev.config(state="normal" if can_prev else "disabled")
    if hasattr(self, "btn_next"):
        self.btn_next.config(state="normal" if self.current_box_idx < total - 1 else "disabled")

    self._update_raw_view()


def _box_structural_signature(
    box: Any,
    text_override: Optional[str] = None,
) -> Tuple[str, str, int, str, Tuple[int, ...]]:
    """Build per-box structural identity signature (MAP-011 / DEC-21)."""
    kind = str(getattr(box, "kind", "") or "")
    speaker = str(getattr(box, "speaker", "") or "")
    segs = getattr(box, "segs", None) or []
    seg_count = len(segs)
    text_val = getattr(box, "clean_text", "") if text_override is None else text_override
    cmd_ids = tuple(
        int(seg.record.cmd_id)
        if hasattr(seg.record, "cmd_id")
        else int(getattr(seg.record, "record_index", -1))
        for seg in segs
        if getattr(seg, "record", None) is not None
    )
    return (kind, speaker, seg_count, text_val, cmd_ids)


def _build_doc_structural_signatures(
    cls,
    doc: Any,
    text_overrides: Optional[Dict[int, str]] = None,
) -> List[Tuple[str, str, int, str, Tuple[int, ...]]]:
    """Return ordered per-box structural signatures for a StoryDocument (MAP-011)."""
    if not doc or not getattr(doc, "boxes", None):
        return []
    overrides = text_overrides or {}
    return [
        cls._box_structural_signature(box, text_override=overrides.get(i))
        for i, box in enumerate(doc.boxes)
    ]


def _snapshot_and_remap_doc_metadata(
    self,
    old_doc: Any,
    old_entry: Optional[Dict[str, Any]],
    new_doc: Any,
    expected_doc: Optional[Any] = None,
    allow_unlocked_mismatch: bool = False,
) -> Tuple[bool, Set[int], Dict[int, str], Set[int], str]:
    """Verify structural box identity and remap locks, JP keys, and modified UIDs (MAP-011).

    len(new_doc.boxes) == len(old_doc.boxes) is ONLY a necessary pre-check, never
    sufficient proof of identity. Requires full ordered structural signature parity
    (allowing ordinal tie-breaking only when the full box sequence is unchanged)
    alongside get_document_stable_locks() / restore_stable_locks().
    Returns (ok, new_locked_uids, new_jp_by_uid, new_modified_uids, error_reason).
    """
    entry = old_entry if isinstance(old_entry, dict) else {}
    old_locked_uids = set(entry.get("locked_box_uids", set()) or ())
    old_jp_by_uid = dict(entry.get("original_jp_by_uid", {}) or {})
    old_modified_uids = set(entry.get("modified_box_uids", set()) or ())

    new_boxes = getattr(new_doc, "boxes", None) or []
    if old_doc is None:
        new_jp = {
            legacy._get_box_uid(b): b.clean_text
            for b in new_boxes
            if legacy._get_box_uid(b) is not None
        }
        return True, set(), new_jp, set(), ""

    old_boxes = getattr(old_doc, "boxes", None) or []
    ref_doc = expected_doc if expected_doc is not None else old_doc
    ref_boxes = getattr(ref_doc, "boxes", None) or []

    stable_locks = legacy.get_document_stable_locks(old_doc, old_locked_uids, old_jp_by_uid)

    if len(new_boxes) != len(ref_boxes):
        return False, set(), {}, set(), f"box count mismatch ({len(new_boxes)} != {len(ref_boxes)})"

    if len(new_boxes) != len(old_boxes):
        if old_locked_uids or not allow_unlocked_mismatch:
            return False, set(), {}, set(), f"box count mismatch ({len(new_boxes)} != {len(old_boxes)})"

    ref_sigs = self._build_doc_structural_signatures(ref_doc)
    new_sigs = self._build_doc_structural_signatures(new_doc)

    if new_sigs != ref_sigs:
        if old_locked_uids or expected_doc is not None or not allow_unlocked_mismatch:
            if sorted(new_sigs) == sorted(ref_sigs):
                reason = "boxes reordered or swapped on disk"
            else:
                old_sigs = self._build_doc_structural_signatures(old_doc)
                locked_ambiguous = any(
                    old_sigs.count(old_sigs[i]) > 1 or new_sigs.count(old_sigs[i]) > 1
                    for i, b in enumerate(old_boxes)
                    if legacy._get_box_uid(b) in old_locked_uids
                )
                reason = (
                    "ambiguous duplicate locked box under changed layout"
                    if locked_ambiguous
                    else "structural box signature mismatch"
                )
            return False, set(), {}, set(), reason
        new_jp = {
            legacy._get_box_uid(b): b.clean_text
            for b in new_boxes
            if legacy._get_box_uid(b) is not None
        }
        return True, set(), new_jp, set(), ""

    if not old_locked_uids and allow_unlocked_mismatch:
        new_jp = {
            legacy._get_box_uid(b): b.clean_text
            for b in new_boxes
            if legacy._get_box_uid(b) is not None
        }
        return True, set(), new_jp, set(), ""

    for i, old_box in enumerate(old_boxes):
        old_uid = legacy._get_box_uid(old_box)
        if old_uid is not None and old_uid in old_locked_uids:
            if self._box_structural_signature(new_boxes[i]) != self._box_structural_signature(old_box):
                return False, set(), {}, set(), f"locked box {i} changed content or structure"

    new_locked_uids: Set[int] = set()
    new_jp_by_uid: Dict[int, str] = {}
    new_modified_uids: Set[int] = set()

    for i, new_box in enumerate(new_boxes):
        new_uid = legacy._get_box_uid(new_box)
        if new_uid is None:
            continue
        old_box = old_boxes[i]
        old_uid = legacy._get_box_uid(old_box)
        if old_uid is not None and old_uid in old_locked_uids:
            new_locked_uids.add(new_uid)
        if old_uid is not None and old_uid in old_modified_uids:
            new_modified_uids.add(new_uid)
        if old_uid is not None and old_uid in old_jp_by_uid:
            new_jp_by_uid[new_uid] = old_jp_by_uid[old_uid]
        else:
            new_jp_by_uid[new_uid] = new_box.clean_text

    if stable_locks:
        verified_uids, unresolved = legacy.restore_stable_locks(new_doc, stable_locks, new_jp_by_uid)
        if unresolved or verified_uids != new_locked_uids:
            return False, set(), {}, set(), "stable lock verification failed"

    return True, new_locked_uids, new_jp_by_uid, new_modified_uids, ""


def _reload_diverged_entry_from_disk(self, file_path: legacy.Path, entry: Dict[str, Any]) -> bool:
    """Reload an inactive diverged open_documents entry from disk without switching tabs (DEC-21 / S04-B12/B13)."""
    new_env = None
    try:
        old_doc = entry.get("doc")
        old_env = entry.get("env")
        old_jp = entry.get("original_jp_by_uid", {})
        old_uids = list(old_jp.keys()) if isinstance(old_jp, dict) else []
        sync_mgr = getattr(self, "sync_manager", None)

        if entry.get("is_bundle", False):
            # Stage all replacement objects BEFORE mutating entry or disposing old_env.
            b_doc, new_env, b_obj, _, _bundle_kind = self._load_supported_bundle(file_path)
            new_fp = self._extract_or_compute_bundle_fingerprint(b_doc, file_path)
            if _bundle_kind == "movie_subtitle":
                if getattr(b_doc, "rows", None) is None:
                    raise RuntimeError("Reloaded subtitle bundle has no cue rows.")
                sub = legacy.SubtitleSession(b_doc)
                new_doc = None
                new_jp: Dict[int, str] = {}
                new_orig_meta: Dict[str, Any] = {}
                new_raw_snap = None
            else:
                sub = None
                new_doc = b_doc
                if isinstance(b_doc, legacy.StoryDocument) and b_doc.boxes:
                    try:
                        open_sha = getattr(new_fp, "sha256", "") or self._get_file_sha256_safe(file_path)
                        if open_sha:
                            legacy.restore_artificial_box_tags(
                                self._get_artificial_box_registry_path(),
                                open_sha,
                                b_doc,
                                is_bundle=True,
                            )
                            b_doc._adv_lifetime = object()
                    except Exception as exc:
                        if getattr(self, "logger", None):
                            self.logger.warning(
                                "PA-04",
                                f"Could not restore artificial-box registry for '{file_path.name}': {exc}",
                            )
                new_jp = {
                    legacy._get_box_uid(b): b.clean_text
                    for i, b in enumerate(getattr(b_doc, "boxes", None) or [])
                    if legacy._get_box_uid(b) is not None and not legacy.is_artificial_box(b_doc, i)
                }
                new_orig_meta = (
                    dict(b_doc.get_metadata() or {})
                    if callable(getattr(b_doc, "get_metadata", None))
                    else {}
                )
                from core.raw_text_snapshot import capture_raw_text_snapshot
                new_raw_snap = capture_raw_text_snapshot(b_doc)

            # Commit staged bundle replacement.
            if sync_mgr is not None and new_jp:
                if hasattr(sync_mgr, "register_jp_keys"):
                    sync_mgr.register_jp_keys(new_jp)
                elif hasattr(sync_mgr, "register_jp_key"):
                    for b_uid, jp_txt in new_jp.items():
                        sync_mgr.register_jp_key(b_uid, jp_txt)
            if old_doc is not new_doc and hasattr(self, "_prune_document_caches"):
                self._prune_document_caches(
                    file_path,
                    old_doc,
                    extra_uids=[u for u in old_uids if u not in new_jp],
                )
            if hasattr(self, "undo_journal") and hasattr(self.undo_journal, "prune_file"):
                self.undo_journal.prune_file(str(file_path))
            if old_env is not None and old_env is not new_env:
                legacy.dispose_unity_env(old_env)

            # Cache pruning may already have retired this lifetime.
            if old_lifetime := entry.get("glossary_lifetime_id"):
                self._invalidate_glossary_lifetime(old_lifetime)
            entry["glossary_lifetime_id"] = self._new_doc_lifetime_id()
            entry["subtitle"] = sub
            entry["doc"] = new_doc
            entry["env"] = new_env
            entry["obj"] = b_obj
            entry["plain_text"] = ""
            entry["dirty"] = False
            entry["stale_disk_diverged"] = False
            entry["source_fingerprint"] = new_fp
            entry["boxes_count"] = 0 if sub else len(b_doc.boxes)
            entry["locked_box_uids"] = set()
            entry["modified_box_uids"] = set()
            entry["original_jp_by_uid"] = dict(new_jp)
            entry["original_metadata"] = dict(new_orig_meta)
            if new_raw_snap is not None:
                entry["raw_text_snapshot"] = new_raw_snap
            else:
                entry.pop("raw_text_snapshot", None)
            if hasattr(self, "_norm_meta_path_key") and hasattr(self, "_original_metadata_by_path"):
                meta_key = self._norm_meta_path_key(file_path)
                if meta_key:
                    if new_orig_meta:
                        self._original_metadata_by_path[meta_key] = dict(new_orig_meta)
                    else:
                        self._original_metadata_by_path.pop(meta_key, None)
            entry["current_box_idx"] = 0
            entry["is_box0_active"] = False
            if sub is None and isinstance(b_doc, legacy.StoryDocument):
                from ui.kernels import tier2_kernel
                tier2_kernel.attach(self, file_path, entry)
            else:
                entry.pop("tier2", None)
                entry.pop("_tier2_lineage_cache", None)
            self._record_saved_checkpoint(file_path, b_doc, "")
            self._refresh_opened_files_list()
            return True

        decoded = legacy.read_text_file_strictly(file_path)
        text_fp = self._extract_or_compute_bundle_fingerprint(None, file_path)
        v2_doc = legacy.StoryDocument.from_v2_text(decoded.text) if decoded.text.startswith("#!priconne-story") else None
        if v2_doc is not None:
            new_jp = {
                legacy._get_box_uid(b): b.clean_text
                for i, b in enumerate(getattr(v2_doc, "boxes", None) or [])
                if legacy._get_box_uid(b) is not None and not legacy.is_artificial_box(v2_doc, i)
            }
            new_orig_meta = (
                dict(v2_doc.get_metadata() or {})
                if callable(getattr(v2_doc, "get_metadata", None))
                else {}
            )
            from core.raw_text_snapshot import capture_raw_text_snapshot
            new_raw_snap = capture_raw_text_snapshot(v2_doc)
        else:
            new_jp = {}
            new_orig_meta = {}
            new_raw_snap = None

        if sync_mgr is not None and new_jp:
            if hasattr(sync_mgr, "register_jp_keys"):
                sync_mgr.register_jp_keys(new_jp)
            elif hasattr(sync_mgr, "register_jp_key"):
                for b_uid, jp_txt in new_jp.items():
                    sync_mgr.register_jp_key(b_uid, jp_txt)

        if old_doc is not v2_doc and hasattr(self, "_prune_document_caches"):
            self._prune_document_caches(
                file_path,
                old_doc,
                extra_uids=[u for u in old_uids if u not in new_jp],
            )
        if hasattr(self, "undo_journal") and hasattr(self.undo_journal, "prune_file"):
            self.undo_journal.prune_file(str(file_path))
        if old_env is not None:
            legacy.dispose_unity_env(old_env)

        entry["encoding"] = decoded.encoding
        entry["has_bom"] = decoded.has_bom
        entry["newline"] = decoded.newline
        entry["saved_text"] = decoded.text
        entry["source_fingerprint"] = text_fp
        entry["original_metadata"] = dict(new_orig_meta)
        if new_raw_snap is not None:
            entry["raw_text_snapshot"] = new_raw_snap
        else:
            entry.pop("raw_text_snapshot", None)
        if hasattr(self, "_norm_meta_path_key") and hasattr(self, "_original_metadata_by_path"):
            meta_key = self._norm_meta_path_key(file_path)
            if meta_key:
                if new_orig_meta:
                    self._original_metadata_by_path[meta_key] = dict(new_orig_meta)
                else:
                    self._original_metadata_by_path.pop(meta_key, None)
        if v2_doc is not None:
            entry["doc"] = v2_doc
            entry["env"] = None
            entry["obj"] = None
            entry["plain_text"] = ""
            entry["boxes_count"] = len(v2_doc.boxes)
            entry["original_jp_by_uid"] = dict(new_jp)
            self._record_saved_checkpoint(file_path, v2_doc, "")
        else:
            entry["doc"] = None
            entry["env"] = None
            entry["obj"] = None
            entry["plain_text"] = decoded.text
            entry["boxes_count"] = 0
            entry["original_jp_by_uid"] = {}
            self._record_saved_checkpoint(file_path, None, decoded.text)
        entry["dirty"] = False
        entry["stale_disk_diverged"] = False
        # Cache pruning may already have retired this lifetime.
        if old_lifetime := entry.get("glossary_lifetime_id"):
            self._invalidate_glossary_lifetime(old_lifetime)
        entry["glossary_lifetime_id"] = self._new_doc_lifetime_id()
        entry["locked_box_uids"] = set()
        entry["modified_box_uids"] = set()
        entry["current_box_idx"] = 0
        entry["is_box0_active"] = False
        entry.pop("tier2", None)
        entry.pop("_tier2_lineage_cache", None)
        self._refresh_opened_files_list()
        return True
    except Exception as ex_reload:
        if new_env is not None and new_env is not entry.get("env"):
            try:
                legacy.dispose_unity_env(new_env)
            except Exception:
                pass
        self.logger.exception(f"Failed reloading diverged file '{file_path.name}':", ex_reload)
        legacy.messagebox.showerror("Reload Failed", f"Failed to reload '{file_path.name}' from disk:\n{ex_reload}")
    return False


def _prompt_external_text_conflict(
    self,
    file_path: legacy.Path,
    entry: Optional[Dict[str, Any]],
    is_active: bool,
    is_missing: bool = False,
) -> bool:
    """Prompt user on external plain-text / v2 modification or deletion before save (S04-B05).

    Returns True ONLY when user explicitly chooses Overwrite Anyway (No).
    Returns False on Reload (Yes) or Cancel (None).
    """
    if is_missing:
        title = "File Missing on Disk"
        prompt_msg = (
            f"'{file_path.name}' no longer exists on disk (deleted or moved externally).\n\n"
            "Yes = Reload from Disk (unavailable while missing; keeps edits in memory)\n"
            "No = Overwrite Anyway (recreates file from current in-memory edits)\n"
            "Cancel = Cancel Save"
        )
    else:
        title = "External File Modified"
        prompt_msg = (
            f"'{file_path.name}' was modified externally on disk since it was loaded.\n\n"
            "Yes = Reload from Disk (discards unsaved edits)\n"
            "No = Overwrite Anyway (overwrites the current external version on disk)\n"
            "Cancel = Cancel Save"
        )
    ans = legacy.messagebox.askyesnocancel(
        title,
        prompt_msg,
        default=legacy.messagebox.CANCEL,
        icon=legacy.messagebox.WARNING,
        parent=self,
    )
    if ans is None:
        return False
    if ans:
        if is_missing or not legacy.Path(file_path).is_file():
            if isinstance(entry, dict):
                entry["dirty"] = True
                entry["stale_disk_diverged"] = True
            if is_active:
                self.is_dirty = True
            err_msg = (
                f"Cannot reload '{file_path.name}' because the file is missing on disk. "
                "Unsaved edits in memory have been preserved."
            )
            if getattr(self, "logger", None):
                self.logger.warning("File I/O", err_msg)
            legacy.messagebox.showerror("Reload Failed", err_msg, parent=self)
            return False
        if is_active:
            old_doc = entry.get("doc") if isinstance(entry, dict) else None
            reloaded = self.open_file(file_path, reload_from_disk=True)
            if reloaded:
                matched_k = self._find_open_doc_key(file_path) if hasattr(self, "_find_open_doc_key") else None
                if matched_k and matched_k in self.open_documents:
                    reloaded_entry = self.open_documents[matched_k]
                    if reloaded_entry is not entry or reloaded_entry.get("doc") is not old_doc:
                        reloaded_entry["stale_disk_diverged"] = False
        elif isinstance(entry, dict):
            self._reload_diverged_entry_from_disk(file_path, entry)
        return False
    return True


def _check_external_text_conflict_before_save(
    self,
    file_path: legacy.Path,
    entry: Optional[Dict[str, Any]],
    is_active: bool,
) -> Tuple[bool, Optional[str]]:
    """Run external modification preflight for plain-text and v2-script files (S04-B05).

    Returns (proceed_with_save, expected_source_sha256).
    Overwrite binds to the specific reviewed live SHA so a second external edit triggers a fresh prompt.
    """
    if not isinstance(entry, dict):
        return True, None
    stored = entry.get("source_fingerprint")
    saved_text = entry.get("saved_text")
    if not isinstance(stored, legacy.FileFingerprint) and saved_text is None:
        return True, None

    try:
        st = file_path.stat()
    except FileNotFoundError:
        overwrite = _prompt_external_text_conflict(
            self, file_path, entry, is_active=is_active, is_missing=True
        )
        return (True, None) if overwrite else (False, None)
    except OSError as exc:
        if getattr(self, "logger", None):
            self.logger.error("File I/O", f"Failed inspecting file '{file_path}': {exc}")
        legacy.messagebox.showerror(
            "Save Failed",
            f"Cannot inspect file '{file_path.name}' on disk:\n{exc}",
            parent=self,
        )
        return False, None

    if isinstance(stored, legacy.FileFingerprint) and (st.st_size, st.st_mtime_ns) == (stored.size, stored.mtime_ns):
        return True, stored.sha256

    try:
        live = legacy.compute_file_fingerprint(file_path)
    except FileNotFoundError:
        overwrite = _prompt_external_text_conflict(
            self, file_path, entry, is_active=is_active, is_missing=True
        )
        return (True, None) if overwrite else (False, None)
    except (OSError, legacy.BundleIOError) as exc:
        if getattr(self, "logger", None):
            self.logger.error("File I/O", f"Failed hashing file '{file_path}': {exc}")
        legacy.messagebox.showerror(
            "Save Failed",
            f"Cannot read file '{file_path.name}' on disk:\n{exc}",
            parent=self,
        )
        return False, None

    if isinstance(stored, legacy.FileFingerprint):
        if live.sha256 == stored.sha256:
            entry["source_fingerprint"] = live
            return True, live.sha256
    elif saved_text is not None:
        try:
            live_decoded = legacy.read_text_file_strictly(file_path)
            if (
                live_decoded.text == saved_text
                and (not entry.get("encoding") or live_decoded.encoding == entry.get("encoding"))
                and (entry.get("has_bom") is None or live_decoded.has_bom == bool(entry.get("has_bom")))
            ):
                entry["source_fingerprint"] = live
                return True, live.sha256
        except Exception:
            pass

    overwrite = _prompt_external_text_conflict(
        self, file_path, entry, is_active=is_active, is_missing=False
    )
    return (True, live.sha256) if overwrite else (False, None)


def _prompt_external_bundle_conflict(
    self,
    file_path: legacy.Path,
    entry: Optional[Dict[str, Any]],
    is_active: bool,
    is_missing: bool = False,
) -> bool:
    """Prompt user on external .unity3d modification/deletion before save (DEC-18).

    Returns True ONLY when user explicitly chooses Overwrite Anyway (No).
    Returns False on Reload (Yes) or Cancel (None).
    """
    if is_missing:
        title = "Bundle Missing on Disk"
        prompt_msg = (
            f"'{file_path.name}' no longer exists on disk (deleted or moved externally).\n\n"
            "Yes = Reload from Disk (unavailable while missing; keeps edits in memory)\n"
            "No = Overwrite Anyway (recreates bundle from current in-memory edits)\n"
            "Cancel = Cancel Save"
        )
    else:
        title = "External Bundle Modified"
        prompt_msg = (
            f"'{file_path.name}' was modified externally on disk since it was loaded.\n\n"
            "Yes = Reload from Disk (discards unsaved edits)\n"
            "No = Overwrite Anyway (overwrites external changes on disk)\n"
            "Cancel = Cancel Save"
        )
    ans = legacy.messagebox.askyesnocancel(
        title,
        prompt_msg,
        default=legacy.messagebox.CANCEL,
        icon=legacy.messagebox.WARNING,
        parent=self,
    )
    if ans is None:
        return False
    if ans:
        if is_missing or not legacy.Path(file_path).is_file():
            if isinstance(entry, dict):
                entry["dirty"] = True
                entry["stale_disk_diverged"] = True
            if is_active:
                self.is_dirty = True
            err_msg = (
                f"Cannot reload '{file_path.name}' because the file is missing on disk. "
                "Unsaved edits in memory have been preserved."
            )
            if getattr(self, "logger", None):
                self.logger.warning("File I/O", err_msg)
            legacy.messagebox.showerror("Reload Failed", err_msg, parent=self)
            return False
        if is_active:
            old_doc = entry.get("doc") if isinstance(entry, dict) else None
            reloaded = self.open_file(file_path, reload_from_disk=True)
            if reloaded:
                matched_k = self._find_open_doc_key(file_path) if hasattr(self, "_find_open_doc_key") else None
                if matched_k and matched_k in self.open_documents:
                    reloaded_entry = self.open_documents[matched_k]
                    if reloaded_entry is not entry or reloaded_entry.get("doc") is not old_doc:
                        reloaded_entry["stale_disk_diverged"] = False
        elif isinstance(entry, dict):
            self._reload_diverged_entry_from_disk(file_path, entry)
        return False
    return True


def _check_external_bundle_conflict_before_save(
    self,
    file_path: legacy.Path,
    entry: Optional[Dict[str, Any]],
    is_active: bool,
) -> Tuple[bool, Optional[str]]:
    """Run Layer 1 DEC-18 external modification preflight for .unity3d bundles.

    Returns (proceed_with_save, expected_source_sha256).
    """
    stored = entry.get("source_fingerprint") if isinstance(entry, dict) else None
    if not isinstance(stored, legacy.FileFingerprint):
        return True, None

    try:
        st = file_path.stat()
    except FileNotFoundError:
        overwrite = self._prompt_external_bundle_conflict(
            file_path, entry, is_active=is_active, is_missing=True
        )
        return (True, None) if overwrite else (False, None)
    except OSError as exc:
        if getattr(self, "logger", None):
            self.logger.error("File I/O", f"Failed inspecting bundle '{file_path}': {exc}")
        legacy.messagebox.showerror(
            "Save Failed",
            f"Cannot inspect bundle '{file_path.name}' on disk:\n{exc}",
            parent=self,
        )
        return False, None

    if (st.st_size, st.st_mtime_ns) == (stored.size, stored.mtime_ns):
        return True, stored.sha256

    try:
        live = legacy.compute_file_fingerprint(file_path)
    except FileNotFoundError:
        overwrite = self._prompt_external_bundle_conflict(
            file_path, entry, is_active=is_active, is_missing=True
        )
        return (True, None) if overwrite else (False, None)
    except (OSError, legacy.BundleIOError) as exc:
        if getattr(self, "logger", None):
            self.logger.error("File I/O", f"Failed hashing bundle '{file_path}': {exc}")
        legacy.messagebox.showerror(
            "Save Failed",
            f"Cannot read bundle '{file_path.name}' on disk:\n{exc}",
            parent=self,
        )
        return False, None

    if live.sha256 == stored.sha256:
        if isinstance(entry, dict):
            entry["source_fingerprint"] = live
        return True, live.sha256

    overwrite = self._prompt_external_bundle_conflict(
        file_path, entry, is_active=is_active, is_missing=False
    )
    return (True, None) if overwrite else (False, None)


def _handle_stale_disk_diverged_before_save(
    self,
    file_path: legacy.Path,
    entry: Optional[Dict[str, Any]],
    is_active: bool,
) -> Tuple[bool, bool]:
    """Enforce DEC-21 save guard before DEC-18 or disk write when stale_disk_diverged is set.

    Returns (proceed_with_save, restore_flag_if_save_fails).
    """
    if not isinstance(entry, dict) or not entry.get("stale_disk_diverged", False):
        return True, False

    ans = legacy.messagebox.askyesnocancel(
        "Disk Copy Diverged",
        f"'{file_path.name}' was updated on disk, but reloading its in-memory cache failed.\n\n"
        "Yes: Reload from Disk (discard stale in-memory state)\n"
        "No: Overwrite Disk with Stale Memory\n"
        "Cancel: Abort Save",
        default=legacy.messagebox.CANCEL,
        icon=legacy.messagebox.WARNING,
    )
    if ans is None:
        return False, False
    if ans:
        reloaded = False
        if is_active:
            old_doc = entry.get("doc")
            self.open_file(file_path, reload_from_disk=True)
            matched_k = self._find_open_doc_key(file_path)
            if matched_k and matched_k in self.open_documents:
                reloaded_entry = self.open_documents[matched_k]
                if reloaded_entry is not entry or reloaded_entry.get("doc") is not old_doc:
                    reloaded_entry["stale_disk_diverged"] = False
                    reloaded = True
        else:
            reloaded = self._reload_diverged_entry_from_disk(file_path, entry)
        if reloaded:
            self.set_status("Reloaded from disk — press Save again to persist")
        else:
            self.set_status("Reload failed. The stale document was not saved.", is_error=True)
        return False, False

    entry["stale_disk_diverged"] = False
    return True, True


def _resolve_inject_destination_info(self) -> legacy.InjectDestinationInfo:
    """Resolve canonical RedirectedResources target folder for Inject / Export."""
    wf_cfg = getattr(self, "_story_workflow_config", None)
    wf_root = wf_cfg.get("translation_root") if isinstance(wf_cfg, dict) else None
    proj = getattr(self, "project_folder", None) or getattr(self, "bepinex_project_folder", None)
    return legacy.resolve_redirected_resources_dir(
        configured_dest=getattr(self, "inject_destination_dir", None),
        project_folder=proj,
        story_workflow_translation_root=wf_root,
        xuat_search_roots=getattr(self, "xuat_search_roots", ()),
    )


def _collect_open_doc_descriptors(
    self, *, preferred_active: Optional[Union[str, legacy.Path]] = None
) -> List[legacy.OpenDocDescriptor]:
    """Build deterministic OpenDocDescriptor list for InjectDialog."""
    cur_p = legacy.Path(self.current_file_path).resolve() if getattr(self, "current_file_path", None) else None
    cur_key = legacy.canonical_path_key(cur_p) if cur_p is not None else ""
    pref_key = legacy.canonical_path_key(preferred_active) if preferred_active else cur_key

    descriptors: List[legacy.OpenDocDescriptor] = []
    seen_keys: set[str] = set()
    open_docs = getattr(self, "open_documents", None) or {}
    for raw_p, entry in open_docs.items():
        p = legacy.Path(raw_p).resolve()
        key = legacy.canonical_path_key(p)
        seen_keys.add(key)
        info = entry if isinstance(entry, dict) else {}
        is_actual_active = bool(cur_key and key == cur_key)
        sub = info.get("subtitle") or (vars(self).get("subtitle_session") if is_actual_active else None)
        doc = sub.doc if sub is not None else (
            getattr(self, "current_doc", None) if is_actual_active and getattr(self, "current_doc", None) is not None else info.get("doc")
        )
        is_bundle = bool(info.get("is_bundle", False) or (is_actual_active and getattr(self, "is_bundle_file", False)) or sub is not None)
        if sub is not None or getattr(doc, "doc_kind", None) == "movie_subtitle":
            doc_kind = "movie_subtitle"
            is_bundle = True
        elif doc is not None and self._is_lipsync_doc(doc):
            doc_kind = "lipsync_others"
            is_bundle = True
        elif is_bundle:
            doc_kind = "story"
        elif doc is not None:
            doc_kind = "v2_text"
        else:
            doc_kind = "plain_text"
        is_dirty = bool((is_actual_active and getattr(self, "is_dirty", False)) or info.get("dirty", False))
        descriptors.append(
            legacy.OpenDocDescriptor(
                path=p,
                is_bundle=is_bundle,
                doc_kind=doc_kind,
                is_dirty=is_dirty,
                is_active=(key == pref_key),
                stale_disk_diverged=bool(info.get("stale_disk_diverged", False)),
                asset_name=getattr(getattr(doc, "meta", None), "asset_name",
                                   getattr(doc, "_bundle_asset_name", None)),
            )
        )

    if cur_p is not None and cur_key not in seen_keys:
        sub = vars(self).get("subtitle_session")
        doc = sub.doc if sub is not None else getattr(self, "current_doc", None)
        is_bundle = bool(getattr(self, "is_bundle_file", False) or sub is not None)
        if sub is not None or getattr(doc, "doc_kind", None) == "movie_subtitle":
            doc_kind = "movie_subtitle"
            is_bundle = True
        elif doc is not None and self._is_lipsync_doc(doc):
            doc_kind = "lipsync_others"
            is_bundle = True
        elif is_bundle:
            doc_kind = "story"
        elif doc is not None:
            doc_kind = "v2_text"
        else:
            doc_kind = "plain_text"
        descriptors.append(
            legacy.OpenDocDescriptor(
                path=cur_p,
                is_bundle=is_bundle,
                doc_kind=doc_kind,
                is_dirty=bool(getattr(self, "is_dirty", False)),
                is_active=(cur_key == pref_key),
                stale_disk_diverged=False,
                asset_name=getattr(getattr(doc, "meta", None), "asset_name",
                                   getattr(doc, "_bundle_asset_name", None)),
            )
        )

    if descriptors and not any(d.is_active for d in descriptors) and cur_key:
        descriptors = [
            legacy.OpenDocDescriptor(
                path=d.path,
                is_bundle=d.is_bundle,
                doc_kind=d.doc_kind,
                is_dirty=d.is_dirty,
                is_active=(legacy.canonical_path_key(d.path) == cur_key),
                stale_disk_diverged=d.stale_disk_diverged,
                asset_name=d.asset_name,
            )
            for d in descriptors
        ]
    return descriptors


def _inject_document_entry(
    self,
    path: Union[str, legacy.Path],
    *,
    dest_path: legacy.Path,
    is_active: bool,
) -> Tuple[bool, str]:
    """Execute a single planned inject target (in-place delegation or separate destination)."""
    cur_p = legacy.Path(path).resolve()
    target_dest = legacy.Path(legacy.os.path.abspath(str(dest_path)))
    if legacy.canonical_path_key(target_dest.resolve()) in vars(self).get("_bundle_mutating", ()):
        return False, f"{target_dest.name}: Bundle recovery in progress."

    # Branch A: In-place save preserves 100% of DEC-18, DEC-21, .bak, XU003, registry, and XUAT sync.
    if legacy.canonical_path_key(target_dest) == legacy.canonical_path_key(cur_p):
        ok = self.on_save() if is_active else self._save_document_entry(cur_p)
        if ok:
            return True, f"Saved in-place: {cur_p.name}"
        return False, f"{cur_p.name}: In-place save failed or was cancelled."

    # Branch B: Separate destination bundle inject (source file on disk remains untouched).
    matched_k = self._find_open_doc_key(cur_p) if hasattr(self, "_find_open_doc_key") else None
    if matched_k is None and hasattr(self, "open_documents") and cur_p in self.open_documents:
        matched_k = cur_p
    entry = self.open_documents.get(matched_k) if (matched_k is not None and hasattr(self, "open_documents")) else None
    info = entry if isinstance(entry, dict) else {}

    sub = info.get("subtitle") or (vars(self).get("subtitle_session") if is_active else None)
    doc = sub.doc if sub is not None else (
        getattr(self, "current_doc", None) if is_active and getattr(self, "current_doc", None) is not None else info.get("doc")
    )
    env = info.get("env") if info.get("env") is not None else (getattr(self, "current_unity_env", None) if is_active else None)
    obj = info.get("obj") if info.get("obj") is not None else (getattr(self, "current_text_obj", None) if is_active else None)
    is_bundle = bool(info.get("is_bundle", False) or (is_active and getattr(self, "is_bundle_file", False)) or sub is not None)
    if not is_bundle or doc is None:
        return False, f"{cur_p.name}: Only .unity3d bundles can be injected to a separate destination."

    valid_dir, dir_err = legacy.validate_inject_destination_dir(target_dest.parent)
    if valid_dir is None or dir_err is not None:
        return False, f"{cur_p.name}: {dir_err or 'Invalid destination folder.'}"
    try:
        safe_dest = legacy._assert_no_reparse_in_path(valid_dir / target_dest.name, must_exist=False)
    except legacy._StoryPathError as path_exc:
        return False, f"{cur_p.name}: {path_exc}"

    if not self._guard_save_story_xu003(doc, cur_p):
        return False, f"{cur_p.name}: Blocked by unresolved glossary placeholder (XU003)."

    backup_dir = self._get_backup_dir()
    try:
        safe_parent = legacy._ensure_safe_directory(safe_dest.parent)
        safe_dest = legacy._assert_no_reparse_in_path(safe_parent / target_dest.name, must_exist=False)
        if safe_parent.resolve(strict=True) != safe_parent:
            raise legacy._StoryPathError(
                f"Inject destination directory resolved outside validated path: '{safe_parent}'"
            )
        if safe_dest.exists() and not safe_dest.is_file():
            raise legacy._StoryPathError(f"Inject destination is not a regular file: '{safe_dest}'")
        if safe_dest.is_file() and backup_dir:
            bak_path = legacy.make_collision_resistant_backup_path(safe_dest, backup_dir, tag="bak")
            legacy.shutil.copy2(safe_dest, bak_path)

        # Pass expected_source_sha256=None so destination is never compared against source_path SHA-256.
        written_size = self._save_bundle_for_doc(
            env,
            obj,
            doc,
            safe_dest,
            backup_dir=None,
            expected_source_sha256=None,
        )
    except Exception as exc:
        if getattr(self, "logger", None):
            self.logger.exception(f"Destination inject failed for '{cur_p}' -> '{safe_dest}':", exc)
        return False, f"{cur_p.name}: {exc}"

    engine = getattr(self, "search_engine", None)
    inv = getattr(engine, "invalidate_path", None)
    if callable(inv):
        try:
            inv(safe_dest)
        except Exception:
            pass

    # Preserve entry["source_fingerprint"] & entry["stale_disk_diverged"] untouched (source file did not change).
    if isinstance(entry, dict):
        entry["last_injected_path"] = safe_dest

    if isinstance(doc, legacy.StoryDocument):
        try:
            dest_sha = legacy.compute_file_fingerprint(safe_dest).sha256
            if dest_sha:
                legacy.save_artificial_box_registry_entry(
                    self._get_artificial_box_registry_path(),
                    dest_sha,
                    doc,
                    source_path=str(safe_dest),
                    is_bundle=True,
                )
        except Exception as reg_exc:
            if getattr(self, "logger", None):
                self.logger.warning(
                    "PA-04",
                    f"Reopen recovery unverified. Could not save artificial-box registry for '{safe_dest.name}': {reg_exc}",
                )

    if isinstance(entry, dict):
        entry["dirty"] = False
    if is_active:
        self.is_dirty = False
    self._record_saved_checkpoint(cur_p, doc, "")
    self.undo_journal.mark_saved(str(cur_p))
    if sub is not None:
        sub.mark_saved()

    if getattr(self, "logger", None):
        self.logger.info("File I/O", f"Injected bundle '{cur_p}' -> '{safe_dest}' ({written_size} bytes)")

    # Secondary DEC-19 XUAT sync (only sync genuinely modified boxes; never fail verified bundle inject).
    xuat_note = ""
    modified_uids = set(info.get("modified_box_uids", set()))
    if is_active:
        modified_indices = set(getattr(self, "_modified_boxes", set()))
        active_uids = set(getattr(self, "_modified_box_uids", set()))
        modified_uids |= active_uids
    else:
        modified_indices = set()

    if (
        getattr(self, "var_sync_xuat", None) is not None
        and self.var_sync_xuat.get()
        and getattr(self, "xuat_search_roots", None)
        and sub is None
        and getattr(doc, "boxes", None)
        and (modified_indices or modified_uids)
    ):
        try:
            if is_active and getattr(self, "_original_jp_by_uid", None) is None:
                self._original_jp_by_uid = {
                    legacy._get_box_uid(b): b.clean_text
                    for i, b in enumerate(doc.boxes)
                    if legacy._get_box_uid(b) is not None and not legacy.is_artificial_box(doc, i)
                }
                if getattr(self, "sync_manager", None) is not None:
                    for b_uid, jp in self._original_jp_by_uid.items():
                        self.sync_manager.register_jp_key(b_uid, jp)

            orig_map = (
                getattr(self, "_original_jp_by_uid", {})
                if is_active
                else info.get("original_jp_by_uid", {})
            )
            if is_active and modified_indices:
                boxes_to_sync: Any = sorted(modified_indices)
                orphan_uids: set = set()
            else:
                boxes_to_sync = [b for b in doc.boxes if legacy._get_box_uid(b) in modified_uids]
                found_uids = {legacy._get_box_uid(b) for b in boxes_to_sync if legacy._get_box_uid(b) is not None}
                orphan_uids = modified_uids - found_uids

            result, meta = self._sync_modified_boxes_to_xuat(
                doc=doc,
                boxes_or_indices=boxes_to_sync,
                orig_jp_map=orig_map,
                backup_dir=backup_dir,
            )
            clearable_uids, clearable_indices, failed_tokens = self._clearable_xuat_sets(
                result, meta, extra_uids=orphan_uids
            )
            if is_active:
                if hasattr(self, "_modified_boxes"):
                    self._modified_boxes -= clearable_indices
                if hasattr(self, "_modified_box_uids"):
                    self._modified_box_uids -= clearable_uids
            if isinstance(entry, dict):
                cached_uids = entry.get("modified_box_uids", set())
                entry["modified_box_uids"] = cached_uids - clearable_uids
            if result.synced_files:
                xuat_note = f" | Synced XUAT: {', '.join(sorted(result.synced_files))}"
            if failed_tokens:
                xuat_note += f" | (XUAT retained {len(failed_tokens)} box(es))"
            ineligible_count = int(meta.get("ineligible_box_count", 0) or 0)
            if ineligible_count > 0:
                xuat_note += f" | (XUAT skipped {ineligible_count} box(es) without JP key)"
        except Exception as xuat_err:
            if getattr(self, "logger", None):
                self.logger.warning(
                    "XUAT Sync",
                    f"Secondary XUAT sync failed after destination inject (bundle succeeded): {xuat_err}",
                )
            xuat_note = f" | (XUAT sync failed: {xuat_err})"
    else:
        if is_active:
            if hasattr(self, "_modified_boxes"):
                self._modified_boxes.clear()
            if hasattr(self, "_modified_box_uids"):
                self._modified_box_uids.clear()
        if isinstance(entry, dict):
            entry["modified_box_uids"] = set()

    return True, (
        f"Injected {safe_dest.name} ({written_size / 1024:.1f} KB) -> {safe_dest} "
        f"(source {cur_p.name} unchanged){xuat_note}"
    )


def on_inject(
    self,
    *,
    default_scope: Optional[str] = None,
    target_path: Optional[Union[str, legacy.Path]] = None,
) -> bool:
    """Open Inject Confirmation & Scope modal and execute the confirmed InjectPlan."""
    if not getattr(self, "current_file_path", None) and not getattr(self, "open_documents", None):
        legacy.messagebox.showinfo("Nothing to Inject", "No active file is open.", parent=self)
        return False

    if not self._flush_active_widget():
        return False
    if not vars(self).get("subtitle_session") and getattr(self, "current_doc", None) is not None:
        self._sync_active_doc_from_widgets()
    self._save_active_document_state()

    docs = self._collect_open_doc_descriptors(preferred_active=target_path)
    if not docs:
        legacy.messagebox.showinfo("Nothing to Inject", "No open files are available to inject.", parent=self)
        return False

    dest_info = self._resolve_inject_destination_info()
    initial_scope = legacy.resolve_default_inject_scope(docs, requested_scope=default_scope)
    has_any_bundle = any(d.is_bundle for d in docs)
    saved_mode = getattr(self, "inject_mode", "destination")
    initial_mode = saved_mode if (has_any_bundle and saved_mode in ("destination", "in_place")) else "in_place"

    plan = legacy.ask_inject_plan(
        self,
        docs=docs,
        initial_scope=initial_scope,
        initial_mode=initial_mode,
        dest_info=dest_info,
        theme=getattr(self, "theme", None),
    )
    if plan is None or not plan.can_execute:
        return False

    # Persist user preferences only when changed.
    prefs_changed = False
    has_bundle_target = any(t.is_bundle for t in plan.targets)
    if plan.mode == "destination" and plan.dest_dir is not None and has_bundle_target:
        same_as_auto = (
            dest_info.auto_detected
            and dest_info.path is not None
            and legacy.canonical_path_key(plan.dest_dir) == legacy.canonical_path_key(dest_info.path)
        )
        if not same_as_auto:
            cur_cfg = getattr(self, "inject_destination_dir", None)
            if cur_cfg is None or legacy.canonical_path_key(cur_cfg) != legacy.canonical_path_key(plan.dest_dir):
                self.inject_destination_dir = plan.dest_dir
                prefs_changed = True
        if getattr(self, "inject_mode", "destination") != "destination":
            self.inject_mode = "destination"
            prefs_changed = True
    elif plan.mode == "in_place" and has_bundle_target:
        if getattr(self, "inject_mode", "destination") != "in_place":
            self.inject_mode = "in_place"
            prefs_changed = True
    if prefs_changed and hasattr(self, "_save_user_prefs"):
        self._save_user_prefs(silent=True)

    active_key = (
        legacy.canonical_path_key(self.current_file_path)
        if getattr(self, "current_file_path", None)
        else ""
    )
    succeeded: List[str] = []
    failed: List[str] = []
    for target in plan.targets:
        if target.dest_path is None:
            failed.append(f"{target.source_path.name}: Missing destination folder.")
            continue
        actual_is_active = bool(active_key and legacy.canonical_path_key(target.source_path) == active_key)
        ok, msg = self._inject_document_entry(
            target.source_path,
            dest_path=target.dest_path,
            is_active=actual_is_active,
        )
        if ok:
            succeeded.append(msg)
        else:
            failed.append(msg)

    self._dirty_state_changed()
    if vars(self).get("subtitle_session"):
        ws = vars(self).get("_subtitle_workspace")
        if ws is not None and hasattr(ws, "refresh"):
            try:
                ws.refresh()
            except Exception:
                pass

    skipped_n = len(plan.skipped_clean)
    skip_suffix = f" ({skipped_n} clean skipped)" if skipped_n > 0 else ""
    if failed:
        detail = "\n".join(failed[:8])
        if len(failed) > 8:
            detail += f"\n... (+{len(failed) - 8} more)"
        if succeeded:
            summary = f"Injected {len(succeeded)} file(s), {len(failed)} failed{skip_suffix}."
            legacy.messagebox.showwarning("Inject Completed with Errors", f"{summary}\n\n{detail}", parent=self)
            if hasattr(self, "lbl_status"):
                self.lbl_status.config(text=summary)
        else:
            summary = f"Inject failed ({len(failed)} file(s))."
            legacy.messagebox.showerror("Inject Failed", f"{detail}", parent=self)
            if hasattr(self, "lbl_status"):
                self.lbl_status.config(text=summary)
        return False

    if len(succeeded) == 1:
        summary = f"[INJECTED] {succeeded[0]}{skip_suffix}"
    else:
        dest_label = plan.dest_dir.name if (plan.mode == "destination" and plan.dest_dir is not None) else "in-place"
        unchanged_note = " (source unchanged)" if (plan.mode == "destination" and plan.dest_dir is not None) else ""
        summary = f"[INJECTED] {len(succeeded)} file(s) -> {dest_label}{unchanged_note}{skip_suffix}"
    if hasattr(self, "lbl_status"):
        self.lbl_status.config(text=summary)
    if hasattr(self, "show_toast"):
        self.show_toast(summary)
    return True


def on_inject_all(self) -> bool:
    """Open Inject Confirmation modal pre-selected to All Dirty Opened Files."""
    return self.on_inject(default_scope="all_dirty")


def _find_open_doc_key(self, path: Union[str, legacy.Path]) -> Optional[legacy.Path]:
    """Find matching canonical Path key in open_documents normalized for Windows path casing (BUG-24)."""
    if not path or not hasattr(self, "open_documents") or not self.open_documents:
        return None
    try:
        target_norm = legacy.os.path.normcase(str(legacy.Path(path).resolve()))
    except Exception:
        target_norm = legacy.os.path.normcase(str(path))
    for k in self.open_documents.keys():
        try:
            k_norm = legacy.os.path.normcase(str(legacy.Path(k).resolve()))
        except Exception:
            k_norm = legacy.os.path.normcase(str(k))
        if k_norm == target_norm:
            return k if isinstance(k, legacy.Path) else legacy.Path(k)
    return None


def on_open_file(self) -> None:
    init_dir = str(self.last_opened_dir) if getattr(self, "last_opened_dir", None) and self.last_opened_dir.exists() else None
    raw_files = legacy.filedialog.askopenfilenames(
        initialdir=init_dir,
        title="Open Story Asset or Script",
        filetypes=[
            ("Priconne Assets & Scripts", "*.unity3d;*.asset;*.txt;*.json"),
            ("Unity3D Bundles", "*.unity3d;*.asset"),
            ("Text Scripts", "*.txt;*.json"),
            ("All Files", "*.*")
        ]
    )
    if not raw_files:
        return
    if isinstance(raw_files, str):
        files = [raw_files] if raw_files else []
    else:
        files = [f for f in raw_files if f]
    if not files:
        return

    opened_any = False
    last_success: Optional[legacy.Path] = None
    last_refreshed = False
    last_idx = len(files) - 1
    for idx_f, f in enumerate(files):
        try:
            p = legacy.Path(f).resolve()
            is_last = idx_f == last_idx
            if self.open_file(p, refresh_ui=is_last) and p in self.open_documents:
                opened_any = True
                last_success = p
                last_refreshed = is_last
        except Exception as e:
            self.logger.exception(f"Failed to open '{f}':", e)

    if opened_any and last_success is not None:
        self.last_opened_dir = last_success.parent
        if not last_refreshed:
            self.open_file(last_success, refresh_ui=True)
        self._save_user_prefs(silent=True)


def on_open_folder(self) -> None:
    """Open a folder from menu; prompts user to open all files or set search scope."""
    init_dir = str(self.selected_search_folder) if getattr(self, "selected_search_folder", None) and self.selected_search_folder.exists() else (
        str(self.last_opened_dir) if getattr(self, "last_opened_dir", None) and self.last_opened_dir.exists() else None
    )
    f = legacy.filedialog.askdirectory(initialdir=init_dir, title="Open Folder (Story Files or Search Scope)")
    if f:
        self._process_opened_folder(legacy.Path(f), source_label="Open Folder")


def on_open_project(self) -> None:
    """Prompt for a .misora file and open the workspace session."""
    last_proj = getattr(self, "last_project_dir", None)
    last_open = getattr(self, "last_opened_dir", None)
    if last_proj and last_proj.exists():
        init_dir = str(last_proj)
    elif last_open and last_open.exists():
        init_dir = str(last_open)
    else:
        init_dir = None
    target = legacy.filedialog.askopenfilename(
        initialdir=init_dir,
        title="Open Misora Project",
        filetypes=[("Misora Project", f"*{legacy.MISORA_WORKSPACE_EXT}"), ("All Files", "*.*")],
    )
    if target:
        self.open_project(legacy.Path(target))


def open_project(self, workspace_path: Union[str, legacy.Path]) -> bool:
    """Open a .misora v1 workspace session with U-B18 diff dialog and stable lock matching."""
    ws_path = legacy.Path(workspace_path).resolve()
    ws_dir = ws_path.parent
    try:
        session = legacy.load_workspace(ws_path)
    except (legacy.WorkspaceError, UnicodeDecodeError, OSError) as exc:
        self.logger.error("Workspace", f"Failed to load '{ws_path}': {exc}")
        legacy.messagebox.showerror("Open Project Error", f"Could not open project '{ws_path.name}':\n{exc}", parent=self)
        return False

    resolved_entries: List[Tuple[legacy.WorkspaceFileEntry, Optional[legacy.Path]]] = []
    missing_labels: List[str] = []
    for entry in session.files:
        resolved = legacy.resolve_workspace_file_path(ws_dir, entry.rel_path, entry.abs_path)
        resolved_entries.append((entry, resolved))
        if resolved is None:
            missing_labels.append(entry.rel_path or entry.abs_path)

    target_paths = [resolved for _, resolved in resolved_entries if resolved is not None]

    # Safeguard 3: Flush active widget & save active state BEFORE computing diff
    if self.open_documents:
        if not self._flush_active_widget():
            return False
        self._save_active_document_state()
        diff_entries = legacy.compute_workspace_diff(
            self.open_documents,
            target_paths,
            current_file_path=self.current_file_path,
            current_is_dirty=getattr(self, "is_dirty", False),
        )
        dlg = legacy.ProjectDiffDialog(self, diff_entries, ws_path.name)
        choice = getattr(dlg, "result", "cancel")
        if choice == "cancel":
            return False
        if choice == "save":
            for p in list(self.open_documents.keys()):
                info = self.open_documents.get(p, {})
                is_doc_dirty = (p == self.current_file_path and getattr(self, "is_dirty", False)) or bool(
                    info.get("dirty", False) if isinstance(info, dict) else False
                )
                if is_doc_dirty and not self._save_document_entry(p):
                    return False

    self._close_all_documents_without_prompt()

    unresolved_notices: List[str] = []
    opened_entries: List[Tuple[legacy.WorkspaceFileEntry, legacy.Path]] = []
    for entry, resolved in resolved_entries:
        if resolved is None:
            continue
        try:
            self.open_file(resolved, refresh_ui=False)
        except Exception as exc:
            self.logger.error("Workspace", f"Failed opening '{resolved}': {exc}")
            missing_labels.append(str(resolved))
            continue

        doc_key = self._find_open_doc_key(resolved)
        if doc_key is not None and doc_key in self.open_documents:
            opened_entries.append((entry, doc_key))
            doc_entry = self.open_documents[doc_key]
            doc = doc_entry.get("doc")
            orig_map = doc_entry.get("original_jp_by_uid", {})
            stable_pairs = [(lk.box_ordinal, lk.jp_sha256) for lk in entry.locked_keys]
            sub = doc_entry.get("subtitle")
            if sub:
                keys = set(stable_pairs)
                sub.locked = {r.uid for r in sub.saved.rows
                              if legacy.compute_stable_lock_key(r.orig_index, r.text) in keys}
                if len(keys) != len(sub.locked):
                    unresolved_notices.append(f"{doc_key.name}: {len(keys) - len(sub.locked)} cue lock(s) unresolved")
                continue
            if stable_pairs:
                matched_uids, unresolved = legacy.restore_stable_locks(doc, stable_pairs, orig_map)
                doc_entry["locked_box_uids"] = set(matched_uids)
                if doc_key == self.current_file_path:
                    self._locked_box_uids = set(matched_uids)
                    self._resync_box_indices_from_uids()
                if unresolved:
                    unresolved_notices.append(
                        f"{doc_key.name}: {len(unresolved)} lock(s) unresolved"
                    )

    # Restore view_mode & search_scope (Safeguard 4)
    if hasattr(self, "var_continuous_view"):
        self.var_continuous_view.set(session.view_mode == "continuous")
    if hasattr(self, "scope_var"):
        self.scope_var.set(session.search_scope)

    # Safeguard 3: All files missing grace -> restore empty state cleanly
    if not opened_entries:
        self._current_project_path = None
        self._workspace_baseline = None
        self._update_top_header_title()
        self._sync_scope_widgets()
        self._update_views()
        self._refresh_opened_files_list()
        self._dirty_state_changed()
        self._sync_edit_menu_states()
        if missing_labels:
            msg = f"All {len(missing_labels)} file(s) referenced by '{ws_path.name}' were not found on disk."
            self.logger.warning("Workspace", msg)
            legacy.messagebox.showwarning("Missing Project Files", msg, parent=self)
            self.lbl_status.config(text=msg)
        return True

    # Safeguard 1 & 2: Match active_file against rel_path & abs_path, then apply cursor AFTER activation
    target_active = legacy.match_active_file(session.active_file, ws_dir, resolved_entries)
    if target_active is None:
        target_active = opened_entries[0][1]
    self.open_file(target_active, refresh_ui=False)
    if vars(self).get("subtitle_session"):
        self.subtitle_session.index = max(0, min(session.active_box_idx, len(self.subtitle_session.doc.rows) - 1))

    if self.current_doc and self.current_doc.boxes:
        self.current_box_idx = max(0, min(session.active_box_idx, len(self.current_doc.boxes) - 1))
    else:
        self.current_box_idx = 0
    self.is_box0_active = bool(session.is_box0_active)

    active_key = self._find_open_doc_key(target_active)
    if active_key is not None and active_key in self.open_documents:
        self._locked_box_uids = set(self.open_documents[active_key].get("locked_box_uids", set()))
        self._resync_box_indices_from_uids()

    # Safeguard 4: Sync view, header title, and scope UI controls together
    self._update_top_header_title()
    self._sync_scope_widgets()
    self._update_views()
    self._refresh_opened_files_list()
    self._dirty_state_changed()
    self._sync_edit_menu_states()

    notices: List[str] = []
    if missing_labels:
        notices.append(f"Missing file(s) skipped ({len(missing_labels)}): " + ", ".join(missing_labels[:5]))
    if unresolved_notices:
        notices.append("Unresolved Translation Locks (not transferred): " + "; ".join(unresolved_notices))
    if notices:
        full_notice = "\n".join(notices)
        self.logger.warning("Workspace", full_notice)
        legacy.messagebox.showwarning("Project Open Notice", full_notice, parent=self)

    from ui.kernels.persistence_kernel import workspace_session
    self._current_project_path = ws_path
    from ui.kernels import tier2_kernel
    for path, entry in self.open_documents.items():
        tier2_kernel.attach(self, path, entry)
    # Missing files and unresolved locks during load are not user edits.
    self._workspace_baseline = workspace_session(self, ws_path).to_dict()
    self.last_project_dir = ws_path.parent
    self.lbl_status.config(text=f"Opened project '{ws_path.name}' ({len(opened_entries)} file(s)).")
    return True


def on_import_script(self, file_path: Optional[Union[str, legacy.Path]] = None, confirm: bool = True) -> None:
    """Import script from a file (CSIF / Text) and apply it via preview dialog (Ctrl+Shift+I)."""
    if vars(self).get("subtitle_session"):
        return self._subtitle_workspace.import_script(file_path)
    self._flush_quick_edit_session()
    if not self.current_doc or not self.current_doc.boxes:
        legacy.messagebox.showwarning("No Story Open", "Open a story bundle or text file first.")
        return

    if not file_path:
        file_types = [
            ("CSIF / Text Files", "*.txt;*.csif;*.md"),
            ("Text Files (*.txt)", "*.txt"),
            ("CSIF Files (*.csif)", "*.csif"),
            ("All Files (*.*)", "*.*"),
        ]
        selected = legacy.filedialog.askopenfilename(
            title="Import Script (CSIF / Text)",
            filetypes=file_types,
            parent=self,
        )
        if not selected:
            return
        target_file = legacy.Path(selected)
    else:
        target_file = legacy.Path(file_path)

    if not target_file.is_file():
        legacy.messagebox.showerror("File Not Found", f"Cannot find import file:\n{target_file}", parent=self)
        return

    try:
        decoded = legacy.read_text_file_strictly(target_file)
        content = decoded.text
    except UnicodeDecodeError as exc:
        self.logger.exception("Failed to decode import file:", exc)
        legacy.messagebox.showerror("Import Failed", f"Could not decode script file:\n{exc}", parent=self)
        return
    except Exception as exc:
        self.logger.exception("Failed to read import file:", exc)
        legacy.messagebox.showerror("Import Failed", f"Could not read script file:\n{exc}", parent=self)
        return

    self._show_paste_preview_and_apply(content, source_label=f"Import ({target_file.name})", confirm=confirm)


def _is_point_in_editor_workspace(self, drop_screen_xy: Optional[Tuple[int, int]]) -> bool:
    """Return True iff screen coordinates fall inside the active editor workspace (self.v_paned)."""
    if drop_screen_xy is None:
        return False
    v_paned = getattr(self, "v_paned", None)
    if v_paned is None:
        return False
    try:
        if not v_paned.winfo_exists() or not v_paned.winfo_ismapped():
            return False
        sx, sy = int(drop_screen_xy[0]), int(drop_screen_xy[1])
        x0 = int(v_paned.winfo_rootx())
        y0 = int(v_paned.winfo_rooty())
        w = int(v_paned.winfo_width())
        h = int(v_paned.winfo_height())
        if not (x0 <= sx < x0 + w and y0 <= sy < y0 + h):
            return False
        excluded = [
            ex
            for name in ("left_frame", "left_rail", "right_rail", "side_drawer")
            if (ex := getattr(self, name, None)) is not None
        ]
        hit = self.winfo_containing(sx, sy)
        if hit is None:
            # On Windows, winfo_containing returns None when another OS window covers (sx, sy)
            # (e.g., Explorer during drag-and-drop or a backgrounded test window). Still reject
            # excluded docks and any mapped child Toplevel covering the drop point.
            for ex in excluded:
                try:
                    if ex.winfo_exists() and ex.winfo_ismapped():
                        ex0, ey0 = int(ex.winfo_rootx()), int(ex.winfo_rooty())
                        ew, eh = int(ex.winfo_width()), int(ex.winfo_height())
                        if ex0 <= sx < ex0 + ew and ey0 <= sy < ey0 + eh:
                            return False
                except Exception:
                    pass
            pending = list(self.winfo_children())
            while pending:
                child = pending.pop()
                if isinstance(child, legacy.tk.Toplevel):
                    try:
                        if (
                            child.winfo_exists()
                            and child.winfo_ismapped()
                            and child.state() not in ("withdrawn", "iconic")
                        ):
                            tx0, ty0 = int(child.winfo_rootx()), int(child.winfo_rooty())
                            tw, th = int(child.winfo_width()), int(child.winfo_height())
                            if tx0 <= sx < tx0 + tw and ty0 <= sy < ty0 + th:
                                return False
                    except Exception:
                        pass
                    try:
                        pending.extend(child.winfo_children())
                    except Exception:
                        pass
            return True
        top_fn = getattr(hit, "winfo_toplevel", None)
        if callable(top_fn) and top_fn() is not self:
            return False
        saw_v_paned = False
        while hit is not None:
            for ex in excluded:
                if hit is ex:
                    return False
            if hit is v_paned:
                saw_v_paned = True
                break
            hit = getattr(hit, "master", None)
        return saw_v_paned
    except Exception:
        return False


def _handle_workspace_unity3d_drop(
    self,
    bundle_path: legacy.Path,
    drop_screen_xy: Optional[Tuple[int, int]],
) -> bool:
    """Prompt Replace vs Open when one .unity3d/.asset is dropped onto the editor workspace (WISH-06)."""
    if not self._is_point_in_editor_workspace(drop_screen_xy):
        return False
    sub_session = vars(self).get("subtitle_session")
    has_story = bool(getattr(self, "current_doc", None) and getattr(self.current_doc, "boxes", None))
    if not sub_session and not has_story:
        return False
    if self.current_file_path is None:
        return False
    try:
        if self.grab_current() is not None:
            self.set_status("Drop cancelled while another dialog is open.")
            return True
    except Exception:
        pass

    if sub_session:
        active_kind_label = legacy.bundle_kind_label("movie_subtitle")
    elif self._is_lipsync_doc(self.current_doc):
        active_kind_label = legacy.bundle_kind_label("lipsync_others")
    else:
        active_kind_label = legacy.bundle_kind_label("story")

    choice = legacy.ask_workspace_bundle_drop_action(
        self,
        bundle_path,
        self.current_file_path,
        active_kind_label=active_kind_label,
    )
    if choice == "open":
        return False
    if choice == "replace":
        self.on_import_from_unity3d(bundle_path, confirm=True)
        return True
    self.set_status("Bundle drop cancelled.")
    return True


def on_import_from_unity3d(
    self,
    file_path: Optional[Union[str, legacy.Path]] = None,
    confirm: bool = True,
) -> bool:
    """Import dialogue/rows/cues from another .unity3d/.asset bundle via preview, locks, and 1-step Undo (WISH-06)."""
    sub_session = vars(self).get("subtitle_session")
    if sub_session:
        sub_ws = vars(self).get("_subtitle_workspace")
        if sub_ws is not None and not sub_ws.flush_pending_edits():
            return False
        active_kind = "movie_subtitle"
    else:
        self._flush_quick_edit_session()
        if not self.current_doc or not self.current_doc.boxes:
            legacy.messagebox.showwarning("No Story Open", "Open a story bundle or text file first.", parent=self)
            return False
        active_kind = "lipsync_others" if self._is_lipsync_doc(self.current_doc) else "story"

    if not file_path:
        init_dir = str(self.current_file_path.parent) if self.current_file_path else (
            str(self.last_opened_dir) if getattr(self, "last_opened_dir", None) else ""
        )
        kw: Dict[str, Any] = {
            "title": "Import from .unity3d Bundle",
            "filetypes": [
                ("Unity3D Bundles", "*.unity3d;*.asset"),
                ("All Files (*.*)", "*.*"),
            ],
            "parent": self,
        }
        if init_dir and legacy.Path(init_dir).is_dir():
            kw["initialdir"] = init_dir
        selected = legacy.filedialog.askopenfilename(**kw)
        if not selected:
            return False
        target_file = legacy.Path(selected)
    else:
        target_file = legacy.Path(file_path)

    if not target_file.is_file():
        legacy.messagebox.showerror("File Not Found", f"Cannot find bundle file:\n{target_file}", parent=self)
        return False

    try:
        payload = legacy.extract_bundle_import_payload(target_file)
    except Exception as exc:
        self.logger.exception("Failed to read import bundle:", exc)
        legacy.messagebox.showerror("Import from .unity3d Failed", f"Could not load bundle:\n{exc}", parent=self)
        return False

    if payload.bundle_kind != active_kind:
        legacy.messagebox.showerror(
            "Bundle Type Mismatch",
            f"Cannot import a {legacy.bundle_kind_label(payload.bundle_kind)} bundle into an active "
            f"{legacy.bundle_kind_label(active_kind)} document.",
            parent=self,
        )
        return False

    if active_kind == "movie_subtitle":
        sub_ws = vars(self).get("_subtitle_workspace")
        if sub_ws is None:
            legacy.messagebox.showerror("Subtitle Workspace Unavailable", "Open a movie subtitle bundle first.", parent=self)
            return False
        return bool(
            sub_ws.import_cues(
                target_file,
                list(payload.subtitle_cues),
                [f"Imported from .unity3d bundle '{target_file.name}' ({payload.asset_name})."],
            )
        )

    parsed = payload.parse_result
    if parsed is None or (not parsed.blocks and parsed.metadata.is_empty()):
        legacy.messagebox.showwarning(
            "Empty Bundle",
            f"No dialogue blocks or metadata found in '{target_file.name}'.",
            parent=self,
        )
        return False

    return self._show_paste_preview_and_apply(
        script_text="",
        source_label=f"Import .unity3d ({target_file.name})",
        confirm=confirm,
        _force_ordinary=True,
        parsed_result=parsed,
        start_box_index=0,
    )
