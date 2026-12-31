"""Search & Find/Replace presentation, search execution, and result navigation."""

from __future__ import annotations

import os
import queue
import re
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.workspace import normalize_search_scope
from core.search_engine import (
    ProjectSearchEngine,
    SearchOptions,
    SearchResult,
    validate_safe_regex_pattern,
)
from core.story_ast import Record, StoryDocument
from ui.kernels.document_io_kernel import search_scope_path
from ui.legacy_seam import resolve_legacy_callable, resolve_legacy_symbol
from ui.theme_utils import contrast_safe_accent_fg

_DEFAULT_SCRIPT_DIR = Path(__file__).resolve().parents[2]


def _normalized_path_key(path: Any) -> str:
    """Return a resolved, platform-normalized path key for search-result identity."""
    try:
        normalized = Path(path).resolve()
    except (OSError, RuntimeError, TypeError, ValueError):
        normalized = Path(os.path.abspath(os.fspath(path)))
    return os.path.normcase(os.path.normpath(str(normalized)))


def _fallback_put_queue_cancellable(
    q: queue.Queue,
    item: Any,
    cancel_event: Optional[threading.Event] = None,
    legacy_flag_getter: Optional[Callable[[], bool]] = None,
) -> bool:
    """Put item into a bounded queue with cooperative cancellation on queue.Full (BUG-01)."""
    while True:
        cancelled = (cancel_event is not None and cancel_event.is_set()) or (
            legacy_flag_getter is not None and legacy_flag_getter()
        )
        try:
            q.put(item, timeout=0.05)
            return True
        except queue.Full:
            cancelled = (cancel_event is not None and cancel_event.is_set()) or (
                legacy_flag_getter is not None and legacy_flag_getter()
            )
            if cancelled:
                return False


class SearchReplaceMixin:
    """Search UI and read-only search worker orchestration for MisoraApp."""

    def _resolve_project_search_roots(self, proj_dir: Optional[Path]) -> List[Path]:
        """
        Resolve Project Search cleanly into explicit bounded (Text, RedirectedResources) directories.
        Uses OR condition so if only Text exists, it returns [Text] without falling through to [proj_dir].
        CRITICAL INVARIANT: Strictly excludes BepInEx/plugins/ and BepInEx/config/.
        """
        if not proj_dir or not Path(proj_dir).exists():
            return []
        p = Path(proj_dir)

        # Check candidate locations for Text and RedirectedResources (OR condition per Guard 1)
        sub_bases = [
            p / "src" / "BepInEx" / "Translation" / "en",
            p / "BepInEx" / "Translation" / "en",
            p / "Translation" / "en",
            p,
        ]
        for base in sub_bases:
            if base.is_dir():
                t_dir = base / "Text"
                r_dir = base / "RedirectedResources"
                roots = []
                if t_dir.is_dir():
                    roots.append(t_dir)
                if r_dir.is_dir():
                    roots.append(r_dir)
                if roots:
                    return roots

        # If base is itself Text or RedirectedResources
        if p.name.lower() in ("text", "redirectedresources") and p.is_dir():
            return [p]

        # Plain directory without BepInEx structure: return p, but never plugins or config
        if p.is_dir() and p.name.lower() not in ("plugins", "config"):
            return [p]
        return []

    def _get_project_display_path(self, *, browse=True) -> str:
        """Never infer a Whole Game root from the editor executable's parent."""
        folder = getattr(self, "project_folder", None) or getattr(self, "bepinex_project_folder", None)
        if folder:
            return str(folder)
        roots = getattr(self, "xuat_search_roots", None)
        if roots:
            return str(roots[0])
        # Preserve the legacy picker start location without making it a search target.
        return str(resolve_legacy_symbol("SCRIPT_DIR", _DEFAULT_SCRIPT_DIR).parent) if browse else ""

    def _on_folder_path_var_trace(self) -> None:
        """Synchronize project_folder or selected_search_folder when user edits folder_path_var."""
        if getattr(self, "_syncing_folder_path_var", False):
            return
        scope_v = getattr(self, "scope_var", None)
        if not scope_v:
            return
        s = normalize_search_scope(scope_v.get())
        self._folder_path_scope = s
        val = self.folder_path_var.get().strip()
        if s == "project":
            if val:
                p = Path(val)
                current_project = getattr(self, "project_folder", None)
                if current_project is None:
                    current_project = getattr(self, "bepinex_project_folder", None)
                if p.is_dir() and (
                    current_project is None
                    or _normalized_path_key(p) != _normalized_path_key(current_project)
                ):
                    self._set_project_folder(p)
        elif s == "folder":
            self.selected_search_folder = Path(val) if val else None

    def _sync_scope_widgets(self) -> None:
        """Update folder/project path entry and browse button based on scope selection."""
        if not (hasattr(self, "folder_path_entry") and hasattr(self, "btn_browse_search_folder")):
            return
        scope = normalize_search_scope(self.scope_var.get())
        if self.scope_var.get() != scope:
            self.scope_var.set(scope)
        self._folder_path_scope = scope
        self._syncing_folder_path_var = True
        try:
            if scope == "folder":
                if not self.btn_browse_search_folder.winfo_manager():
                    self.btn_browse_search_folder.pack(side="left", padx=(0, 2))
                if not self.folder_path_entry.winfo_manager():
                    self.folder_path_entry.pack(side="left", fill="x", expand=True, padx=(0, 2))
                self.folder_path_entry.config(state="normal")
                self.btn_browse_search_folder.config(state="normal")
                if getattr(self, "selected_search_folder", None):
                    self.folder_path_var.set(str(self.selected_search_folder))
                else:
                    self.folder_path_var.set("")
            elif scope == "project":
                if not self.btn_browse_search_folder.winfo_manager():
                    self.btn_browse_search_folder.pack(side="left", padx=(0, 2))
                if not self.folder_path_entry.winfo_manager():
                    self.folder_path_entry.pack(side="left", fill="x", expand=True, padx=(0, 2))
                self.folder_path_entry.config(state="normal")
                self.btn_browse_search_folder.config(state="normal")
                self.folder_path_var.set(self._get_project_display_path(browse=False))
            else:  # Current File or Opened Files
                self.btn_browse_search_folder.pack_forget()
                self.folder_path_entry.pack_forget()
                self.folder_path_entry.config(state="readonly")
                self.btn_browse_search_folder.config(state="disabled")
        finally:
            self._syncing_folder_path_var = False

    def on_browse_scope_path(self) -> None:
        """Browse button handler for the active search scope ([...] on left of directory entry)."""
        scope = normalize_search_scope(self.scope_var.get())
        if scope == "project":
            self.on_browse_project_folder()
        elif scope == "folder":
            picker = resolve_legacy_symbol("filedialog", filedialog)
            folder = picker.askdirectory(parent=self, title="Select Folder to Search In")
            if folder:
                self.selected_search_folder = Path(folder)
                self.folder_path_var.set(folder)
                self._save_user_prefs(silent=True)

    def on_browse_project_folder(self) -> None:
        """Browse and configure the Game Folder."""
        _legacy_filedialog = resolve_legacy_symbol("filedialog", filedialog)
        init_dir = self._get_project_display_path()
        d = _legacy_filedialog.askdirectory(initialdir=init_dir, title="Select Game Folder")
        if d:
            p = Path(d)
            self._set_project_folder(p)
            self.folder_path_var.set(str(p))
            self._save_user_prefs(silent=True)
            self.lbl_status.config(text=f"Game Folder set to: {p}")
            self.show_toast(f"Game Folder set to: {p.name}")

    def on_show_find(self) -> None:
        if not getattr(self, "_search_bar_visible", False):
            # search_frame and h_paned are both direct children of self (root)
            self.search_frame.pack(before=self.h_paned, fill="x", padx=8, pady=(6, 4))
            self._search_bar_visible = True
        if vars(self).get("_folder_path_scope") != self.scope_var.get():
            self._sync_scope_widgets()
        if getattr(self, "_replace_row_visible", False):
            self._hide_replace_row()
        self.search_entry.focus_set()
        self.search_entry.select_range(0, tk.END)

    def on_show_find_in_files(self) -> None:
        self.scope_var.set("project")
        self.on_show_find()

    def on_show_replace(self) -> None:
        if not getattr(self, "_search_bar_visible", False):
            self.search_frame.pack(before=self.h_paned, fill="x", padx=8, pady=(6, 4))
            self._search_bar_visible = True
        if vars(self).get("_folder_path_scope") != self.scope_var.get():
            self._sync_scope_widgets()
        if not getattr(self, "_replace_row_visible", False):
            self._show_replace_row()
        self.search_entry.focus_set()
        self.search_entry.select_range(0, tk.END)

    def on_start_search(self) -> None:
        _legacy_filedialog = resolve_legacy_symbol("filedialog", filedialog)
        _legacy_messagebox = resolve_legacy_symbol("messagebox", messagebox)
        if getattr(self, "_is_searching", False) and getattr(self, "_search_thread", None) and self._search_thread.is_alive():
            return

        query = self.search_var.get()
        if not query:
            self._is_searching = False
            return

        if self.var_regex.get():
            try:
                flags = 0 if self.var_case.get() else re.IGNORECASE
                validate_safe_regex_pattern(query, flags)
                re.compile(query, flags)
            except re.error as e:
                self._is_searching = False
                _legacy_messagebox.showerror("Search", f"Invalid regular expression:\n{e}")
                return

        opts = SearchOptions(
            query=query,
            match_case=self.var_case.get(),
            use_regex=self.var_regex.get(),
            ignore_whitespace=self.var_ignore_ws.get(),
            include_bundles=self.var_inc_bundles.get(),
            include_text=self.var_inc_text.get()
        )
        scope = normalize_search_scope(self.scope_var.get())
        target_paths: List[Path] = []

        if scope in ("current", "opened"):
            if scope == "opened" and getattr(self, "open_documents", None):
                target_paths = list(self.open_documents)
            elif self.current_file_path:
                target_paths = [self.current_file_path]
            else:
                self._is_searching = False
                _legacy_messagebox.showinfo("Search", "No file is currently open.")
                return
        elif scope == "folder":
            folder = search_scope_path(self, scope)
            if folder and folder.is_dir():
                target_paths = [folder]
            else:
                fld = _legacy_filedialog.askdirectory(title="Select Folder to Search In")
                if not fld:
                    self._is_searching = False
                    return
                self.selected_search_folder = Path(fld)
                self.folder_path_var.set(str(fld))
                target_paths = [self.selected_search_folder]
        else:
            active_proj = search_scope_path(self, scope)
            target_paths = self._resolve_project_search_roots(active_proj)
            if not target_paths:
                _legacy_messagebox.showinfo("Whole Game", "Choose a Game Folder to search.")
                return

        # Resolve pending edits before publishing a running search or taking snapshots.
        if hasattr(self, "_flush_active_widget"):
            try:
                should_flush = bool(vars(self).get("subtitle_session") or self.winfo_viewable())
            except Exception:
                should_flush = True
            if should_flush and self._flush_active_widget() is False:
                return
        if hasattr(self, "_save_active_document_state"):
            self._save_active_document_state()

        self.active_search_options = opts
        self._search_highlights_active = True
        self._reset_search_results_state()
        if getattr(self, "_dock_collapsed", False) and hasattr(self, "_set_left_panel_visible"):
            self._set_left_panel_visible(True)
        self._switch_dock_tab("search")
        self.lbl_results_title.config(text="Searching...")
        self.btn_find.config(state="disabled")
        self.btn_cancel.config(state="normal")
        cancel_event = threading.Event()
        self._search_cancel_event = cancel_event
        self.search_cancel_flag = False
        self._search_seq = getattr(self, "_search_seq", 0) + 1
        current_seq = self._search_seq
        self._is_searching = True
        if hasattr(self, "_progress_mgr") and self._progress_mgr is not None:
            self._progress_mgr.start("search", current_seq, f"Searching '{query}'...", cancel_event=cancel_event)
        self.logger.info("Search", f"Started search query='{query}' scope={scope} roots={len(target_paths)}")

        mem_docs: Dict[Path, Any] = {}
        skip_paths: set = set()
        initial_skipped: List[Tuple[Path, str]] = []

        if getattr(self, "open_documents", None):
            roots = {Path(path).resolve() for path in target_paths}
            for fp, entry in self.open_documents.items():
                resolved_fp = Path(fp).resolve()
                if resolved_fp not in roots and roots.isdisjoint(resolved_fp.parents):
                    continue
                if isinstance(entry, dict):
                    if entry.get("subtitle") or entry.get("doc"):
                        orig_doc = entry["subtitle"].doc if entry.get("subtitle") else entry["doc"]
                        # Capture immutable snapshot on UI thread before thread start (Rule 15 / SEARCH-RACE)
                        try:
                            if entry.get("subtitle"):
                                from copy import deepcopy
                                mem_docs[resolved_fp] = deepcopy(orig_doc)
                            elif getattr(orig_doc, "doc_kind", "") == "lipsync_others":
                                from core.lipsync_others import LipSyncOthersDocument
                                snap_doc = LipSyncOthersDocument.from_typetree(
                                    orig_doc.to_typetree(),
                                    asset_name=orig_doc.meta.asset_name,
                                    filename=orig_doc.meta.filename,
                                    path_id=orig_doc.meta.path_id,
                                    serialized_file=orig_doc.meta.serialized_file,
                                    require_japanese=orig_doc.require_japanese,
                                    enforce_category=True,
                                )
                                mem_docs[resolved_fp] = snap_doc
                            else:
                                removed_uids = getattr(orig_doc, "removed_records", ())
                                snap_records = [
                                    Record(cmd_id=r.cmd_id, cmd_name=r.cmd_name, args=list(r.args), category=r.category)
                                    for r in orig_doc.records
                                    if r.uid not in removed_uids
                                ]
                                mem_docs[resolved_fp] = StoryDocument(snap_records)
                        except Exception as ex:
                            self.logger.warning("Search", f"Failed to snapshot open document {fp}: {ex}")
                            # Grok-E02: NEVER pass live orig_doc; isolate and skip
                            skip_paths.add(resolved_fp)
                            skip_paths.add(Path(fp))
                            initial_skipped.append((Path(fp), f"Snapshot error: {ex}"))
                    elif entry.get("plain_text") is not None:
                        txt_val = str(entry["plain_text"])
                        mem_docs[resolved_fp] = txt_val

        target_fn = self._run_background_search
        try:
            import inspect
            eff = getattr(target_fn, "side_effect", None)
            fn_to_check = eff if callable(eff) else target_fn
            sig = inspect.signature(fn_to_check)
            params = list(sig.parameters.values())
            has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)
            has_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)

            if has_varargs or len(params) >= 7:
                t_args = (target_paths, opts, mem_docs, current_seq, skip_paths, initial_skipped, cancel_event)
                t_kwargs = {}
            elif len(params) == 6:
                t_args = (target_paths, opts, mem_docs, current_seq, skip_paths, initial_skipped)
                t_kwargs = {"cancel_event": cancel_event} if has_varkw else {}
            elif has_varkw:
                t_args = (target_paths, opts, mem_docs)
                t_kwargs = {
                    "search_seq": current_seq,
                    "skip_paths": skip_paths,
                    "initial_skipped": initial_skipped,
                    "cancel_event": cancel_event,
                }
            else:
                avail_args = [target_paths, opts, mem_docs, current_seq, skip_paths, initial_skipped, cancel_event]
                t_args = tuple(avail_args[:len(params)])
                t_kwargs = {}
        except Exception:
            t_args = (target_paths, opts, mem_docs, current_seq, skip_paths, initial_skipped, cancel_event)
            t_kwargs = {}

        t = threading.Thread(
            target=target_fn,
            args=t_args,
            kwargs=t_kwargs,
            daemon=True
        )
        self._search_thread = t
        t.start()
        if getattr(self, "_search_poll_job", None) is None and self.winfo_exists():
            self._search_poll_job = self.after(100, self._process_search_queue)

    def _reset_search_results_state(self) -> None:
        self.active_search_results.clear()
        self.search_file_groups.clear()
        self._file_group_lookup.clear()
        self._result_line_map.clear()
        self._result_idx_to_line.clear()
        self._selected_result_idx = None

        self.txt_results.config(state="normal")
        self.txt_results.delete("1.0", tk.END)
        self.txt_results.config(state="disabled")

    def on_cancel_search(self) -> None:
        self.search_cancel_flag = True
        if hasattr(self, "_search_cancel_event") and self._search_cancel_event is not None:
            self._search_cancel_event.set()
        self._is_searching = False
        if hasattr(self, "btn_find"):
            self.btn_find.config(state="normal")
        self.btn_cancel.config(state="disabled")
        if hasattr(self, "_progress_mgr") and self._progress_mgr is not None:
            self._progress_mgr.cancel("search", getattr(self, "_search_seq", 0), "Cancelling search...")
        else:
            self.lbl_status.config(text="Cancelling search...")
        self.logger.info("Search", "Search cancelled by user.")

    def _run_background_search(
        self,
        paths: List[Path],
        options: SearchOptions,
        mem_docs: Optional[Dict[Path, Any]] = None,
        search_seq: int = 1,
        skip_paths: Optional[set] = None,
        initial_skipped: Optional[List[Tuple[Path, str]]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        """Executed inside a background daemon thread (Rule 15, Part B.8, BUG-01)."""
        _legacy_put_queue_cancellable = resolve_legacy_callable("_put_queue_cancellable", _fallback_put_queue_cancellable)
        total_found = 0
        skipped_entries: List[Tuple[Path, str]] = list(initial_skipped or [])
        skipped_lipsync_count = 0

        if cancel_event is not None:
            def _is_cancelled() -> bool:
                return cancel_event.is_set() or bool(getattr(self, "_destroyed", False))
        else:
            def _is_cancelled() -> bool:
                ev = getattr(self, "_search_cancel_event", None)
                return (
                    (ev is not None and ev.is_set())
                    or bool(getattr(self, "search_cancel_flag", False))
                    or bool(getattr(self, "_destroyed", False))
                )

        def on_prog(cur, tot, filename):
            if _is_cancelled():
                return
            if hasattr(self, "_progress_mgr") and self._progress_mgr is not None:
                frac = (cur / tot) if tot > 0 else -1.0
                self._progress_mgr.post_progress("search", search_seq, frac, f"Searching ({cur}/{tot}): {filename}")
                return
            _legacy_put_queue_cancellable(
                self.search_queue,
                ("progress", cur, tot, filename, search_seq),
                cancel_event=cancel_event,
                legacy_flag_getter=_is_cancelled if cancel_event is None else None,
            )

        def on_err(fp, reason):
            skipped_entries.append((Path(fp), str(reason)))

        def on_skip_ls(_fp, _reason):
            nonlocal skipped_lipsync_count
            skipped_lipsync_count += 1

        extra_ls_kw = (
            {"on_skipped_lipsync": on_skip_ls}
            if isinstance(self.search_engine, ProjectSearchEngine)
            else {}
        )

        try:
            for target in paths:
                if _is_cancelled():
                    break
                try:
                    if not target.exists():
                        skipped_entries.append((Path(target), "Path not found"))
                        continue
                    if target.is_file():
                        resolved_target = target.resolve()
                        if skip_paths and (target in skip_paths or resolved_target in skip_paths):
                            continue
                        mem_doc = None
                        if mem_docs:
                            mem_doc = mem_docs.get(target)
                            if mem_doc is None:
                                mem_doc = mem_docs.get(resolved_target)
                        results = self.search_engine.search_file(
                            target,
                            options,
                            doc=mem_doc,
                            on_error=on_err,
                            should_cancel=_is_cancelled,
                            **extra_ls_kw,
                        )
                    else:
                        results = self.search_engine.search_directory(
                            target, options, recursive=True,
                            on_progress=on_prog,
                            should_cancel=_is_cancelled,
                            in_memory_docs=mem_docs,
                            on_error=on_err,
                            skip_paths=skip_paths,
                            **extra_ls_kw,
                        )
                    total_found += len(results)
                    if not _legacy_put_queue_cancellable(
                        self.search_queue,
                        ("batch", results, search_seq),
                        cancel_event=cancel_event,
                        legacy_flag_getter=_is_cancelled if cancel_event is None else None,
                    ):
                        break
                except Exception as ex:
                    skipped_entries.append((Path(target), str(ex)))
        finally:
            if skipped_lipsync_count > 0:
                logger = getattr(self, "logger", None)
                if logger is not None:
                    logger.info(
                        "Search",
                        f"Folder search skipped {skipped_lipsync_count} dummy/empty LipSyncOthers bundle(s).",
                    )
            _legacy_put_queue_cancellable(
                self.search_queue,
                ("finished", total_found, skipped_entries, search_seq),
                cancel_event=cancel_event,
                legacy_flag_getter=_is_cancelled if cancel_event is None else None,
            )

    def _process_search_queue(self) -> None:
        """Polls results from background worker thread and renders highlighted hits."""
        try:
            try:
                while True:
                    msg = self.search_queue.get_nowait()
                    kind = msg[0]
                    # Drop stale search messages (BUG-22)
                    seq = None
                    if kind == "batch" and len(msg) >= 3:
                        seq = msg[2]
                    elif kind == "progress" and len(msg) >= 5:
                        seq = msg[4]
                    elif kind == "finished" and len(msg) >= 4:
                        seq = msg[3]
                    if seq is not None and hasattr(self, "_search_seq") and seq != self._search_seq:
                        continue
                    if kind == "progress":
                        _, cur, tot, fname, *_ = msg
                        if tot > 0 and hasattr(self, "_progress_mgr") and self._progress_mgr is not None:
                            self._progress_mgr.update("search", seq or getattr(self, "_search_seq", 0), cur / tot, f"Searching ({cur}/{tot}): {fname}")
                    elif kind == "batch":
                        batch_results: List[SearchResult] = msg[1]
                        if batch_results:
                            for r in batch_results:
                                res_idx = len(self.active_search_results)
                                self.active_search_results.append(r)
                                fkey = str(r.file_path)
                                grp = self._file_group_lookup.get(fkey)
                                if grp is None:
                                    grp = {
                                        "key": fkey,
                                        "path": r.file_path,
                                        "collapsed": False,
                                        "indices": [],
                                    }
                                    self._file_group_lookup[fkey] = grp
                                    self.search_file_groups.append(grp)
                                grp["indices"].append(res_idx)
                            self._render_search_results()
                    elif kind == "finished":
                        self._is_searching = False
                        total = len(self.active_search_results)
                        skipped = msg[2] if len(msg) > 2 else []
                        skip_count = len(skipped)
                        cancel_ev = getattr(self, "_search_cancel_event", None)
                        is_cancelled = (cancel_ev is not None and cancel_ev.is_set()) or bool(getattr(self, "search_cancel_flag", False))
                        if is_cancelled:
                            skip_info = f" ({skip_count} skipped)" if skip_count else ""
                            self.lbl_results_title.config(text=f"Search Cancelled ({total} matches{skip_info})")
                            status_msg = f"Search cancelled. Found {total} matches{skip_info}."
                        elif total == 0:
                            if skip_count:
                                self.lbl_results_title.config(text=f"Search Results (0 matches, {skip_count} skipped)")
                                status_msg = f"Search complete. 0 matches ({skip_count} skipped)."
                            else:
                                self.lbl_results_title.config(text="Search Results (0 matches)")
                                status_msg = "Search complete. No matches found."
                        else:
                            skip_info = f" ({skip_count} skipped)" if skip_count else ""
                            self.lbl_results_title.config(text=f"Search Results ({total} matches{skip_info})")
                            status_msg = f"Search complete. Found {total} matches{skip_info}."
                        self.btn_find.config(state="normal")
                        self.btn_cancel.config(state="disabled")
                        if hasattr(self, "_progress_mgr") and self._progress_mgr is not None:
                            msg_seq = seq if seq is not None else getattr(self, "_search_seq", 0)
                            if is_cancelled:
                                self._progress_mgr.cancel("search", msg_seq, status_msg)
                            else:
                                self._progress_mgr.complete("search", msg_seq, status_msg)
                        else:
                            self.progress_bar.pack_forget()
                            self.lbl_status.config(text=status_msg)
                        if skipped:
                            formatted_skipped = [
                                f"{p.name if isinstance(p, Path) else p} ({reason})"
                                if isinstance(item, tuple) and len(item) == 2 and (p := item[0], reason := item[1])
                                else str(item)
                                for item in skipped
                            ]
                            self.logger.warning("Search", f"Skipped inaccessible paths: {', '.join(formatted_skipped)}")
                        self.logger.info("Search", f"Search finished. Total matches={total}, skipped={skip_count}")
                        if self.current_doc or not self.var_preview_compiled.get():
                            if self.var_continuous_view.get():
                                self._highlight_continuous_matches()
                            else:
                                self._highlight_dialogue_matches()
            except queue.Empty:
                pass
            except Exception as ex:
                try:
                    self.logger.warning("Search", f"Search queue polling error: {ex}")
                except Exception:
                    pass
        finally:
            self._search_poll_job = None
            try:
                if getattr(self, "_destroyed", False) or not self.winfo_exists():
                    return
                search_th = getattr(self, "_search_thread", None)
                keep_polling = (
                    bool(getattr(self, "_is_searching", False))
                    or (search_th is not None and search_th.is_alive())
                    or (not self.search_queue.empty())
                )
                if not keep_polling:
                    cancel_ev = getattr(self, "_search_cancel_event", None)
                    was_cancelled = bool(getattr(self, "search_cancel_flag", False)) or (
                        cancel_ev is not None and cancel_ev.is_set()
                    )
                    try:
                        find_is_disabled = self.btn_find.cget("state") == "disabled"
                    except Exception:
                        find_is_disabled = False
                    if find_is_disabled or was_cancelled:
                        self.btn_find.config(state="normal")
                        self.btn_cancel.config(state="disabled")
                else:
                    self._search_poll_job = self.after(100, self._process_search_queue)
            except Exception:
                pass

    def _render_search_results(self) -> None:
        """Render grouped search hits with WCAG contrast-safe inline keyword highlighting."""
        y_frac = self.txt_results.yview()[0]
        self._result_line_map.clear()
        self._result_idx_to_line.clear()

        self.txt_results.config(state="normal")
        self.txt_results.delete("1.0", tk.END)
        self.txt_results.tag_configure(
            "box_badge", foreground=contrast_safe_accent_fg(self.theme["accent_blue"], self.theme["bg_editor"]),
        )

        line_no = 1
        for grp in self.search_file_groups:
            fp: Path = grp["path"]
            indices: List[int] = grp["indices"]
            collapsed: bool = grp["collapsed"]
            arrow = "▶" if collapsed else "▼"
            count_word = "match" if len(indices) == 1 else "matches"
            header_text = f"{arrow} {fp.name} ({len(indices)} {count_word})\n"

            self.txt_results.insert(f"{line_no}.0", header_text, ("file_header",))
            self._result_line_map[line_no] = ("header", grp["key"])
            line_no += 1

            if collapsed:
                continue

            for res_idx in indices:
                r = self.active_search_results[res_idx]
                box_str = f"[Box #{r.box_index + 1}]" if r.box_index is not None else f"[Line {r.line_number}]"
                prefix_indent = "  "
                speaker_prefix = f" {r.speaker}: " if r.speaker else " "
                snippet = r.match_snippet

                row_tags = ("selected_row",) if res_idx == self._selected_result_idx else ()

                self.txt_results.insert(f"{line_no}.0", prefix_indent, row_tags)
                self.txt_results.insert(f"{line_no}.end", box_str, ("box_badge",) + row_tags)
                if r.speaker:
                    self.txt_results.insert(f"{line_no}.end", speaker_prefix, ("speaker_tag",) + row_tags)
                else:
                    self.txt_results.insert(f"{line_no}.end", speaker_prefix, row_tags)

                snip_col_start = len(prefix_indent) + len(box_str) + len(speaker_prefix)
                self.txt_results.insert(f"{line_no}.end", snippet + "\n", row_tags)

                if r.match_in_speaker and r.speaker:
                    sp_offset = len(prefix_indent) + len(box_str) + 1
                    hs = sp_offset + max(0, r.snippet_start)
                    he = sp_offset + max(r.snippet_start, r.snippet_end)
                    if he > hs:
                        self.txt_results.tag_add("match_hl", f"{line_no}.{hs}", f"{line_no}.{he}")
                else:
                    hs = snip_col_start + max(0, r.snippet_start)
                    he = snip_col_start + max(r.snippet_start, r.snippet_end)
                    if he > hs:
                        self.txt_results.tag_add("match_hl", f"{line_no}.{hs}", f"{line_no}.{he}")

                self._result_line_map[line_no] = ("item", res_idx)
                self._result_idx_to_line[res_idx] = line_no
                line_no += 1

        self.txt_results.config(state="disabled")
        self.txt_results.yview_moveto(y_frac)

    def _on_results_click(self, event: tk.Event) -> str:
        """Handle clicking a file header (collapse/expand) or a match row (jump & highlight)."""
        self.txt_results.focus_set()
        idx_str = self.txt_results.index(f"@{event.x},{event.y}")
        line_no = int(idx_str.split(".")[0])
        entry = self._result_line_map.get(line_no)
        if not entry:
            return "break"

        kind, payload = entry
        if kind == "header":
            grp = self._file_group_lookup.get(payload)
            if grp is not None:
                grp["collapsed"] = not grp["collapsed"]
                self._render_search_results()
        elif kind == "item":
            self._select_result_index(int(payload), jump=True)
        return "break"

    def _on_results_step(self, delta: int) -> str:
        """Navigate up/down through visible search hits using keyboard arrow keys."""
        if not self.active_search_results:
            return "break"

        if self._selected_result_idx is None:
            next_idx = 0
        else:
            next_idx = max(0, min(len(self.active_search_results) - 1, self._selected_result_idx + delta))

        self._select_result_index(next_idx, jump=True)
        return "break"

    def _select_result_index(self, idx: int, jump: bool = True) -> None:
        """Highlight selected search row and jump to the matching file/box."""
        if not (0 <= idx < len(self.active_search_results)):
            return

        self._selected_result_idx = idx
        res = self.active_search_results[idx]

        grp = self._file_group_lookup.get(str(res.file_path))
        if grp and grp["collapsed"]:
            grp["collapsed"] = False
            self._render_search_results()
        else:
            self.txt_results.config(state="normal")
            self.txt_results.tag_remove("selected_row", "1.0", tk.END)
            target_line = self._result_idx_to_line.get(idx)
            if target_line is not None:
                self.txt_results.tag_add("selected_row", f"{target_line}.0", f"{target_line}.end")
                self.txt_results.see(f"{target_line}.0")
            self.txt_results.config(state="disabled")

        if not jump:
            return

        clear = getattr(self, "on_clear_search_highlights", None)
        if callable(clear):
            clear(silent=True)
        self._search_highlights_active = True
        self._flush_quick_edit_session()
        if getattr(res, "file_type", "") != "subtitle_bundle" and (
            self.var_preview_compiled.get() or getattr(self, "_preview_user_mode", "off") != "off"
        ):
            from ui.live_preview import set_preview_mode
            set_preview_mode(self, "off", render=False)
            self.var_preview_compiled.set(False)

        if (
            not self.current_file_path
            or _normalized_path_key(self.current_file_path) != _normalized_path_key(res.file_path)
        ):
            opened = self.open_file(res.file_path)
            if opened is False:
                return
        if (
            not self.current_file_path
            or _normalized_path_key(self.current_file_path) != _normalized_path_key(res.file_path)
        ):
            return

        if vars(self).get("subtitle_session"):
            self._subtitle_workspace.jump(res)
            return
        if getattr(res, "file_type", "") == "subtitle_bundle":
            self.set_status("The movie changed. Search again.")
            return

        if (res.box_index == -1 or res.line_number == 0) and self.current_doc and self.current_doc.has_metadata():
            self.is_box0_active = True
            if self.var_continuous_view.get():
                self._update_views()
                self._focus_continuous_box(-1, move_cursor=True, char_offset=res.start_pos)
                card = getattr(self, "_as_box0_card", None)
                if card is not None and "Summary" in res.speaker:
                    card.txt_summary.tag_add("search_hit", f"1.0 + {res.start_pos}c", f"1.0 + {res.end_pos}c")
                    card.txt_summary.see(f"1.0 + {res.start_pos}c")
            else:
                self._update_views()
                if "Title" in res.speaker:
                    self.entry_box0_title.focus_set()
                    self.entry_box0_title.selection_range(res.start_pos, res.end_pos)
                elif "Subtitle" in res.speaker:
                    self.entry_box0_subtitle.focus_set()
                    self.entry_box0_subtitle.selection_range(res.start_pos, res.end_pos)
                else:
                    self.txt_box0_summary.focus_set()
                    self.txt_box0_summary.tag_remove("search_hit", "1.0", tk.END)
                    self.txt_box0_summary.tag_add(
                        "search_hit",
                        f"1.0 + {res.start_pos}c",
                        f"1.0 + {res.end_pos}c"
                    )
            return

        self.is_box0_active = False
        if res.box_index is not None and self.current_doc:
            if not (0 <= res.box_index < len(self.current_doc.boxes)):
                return
            self.current_box_idx = res.box_index
            if self.var_continuous_view.get():
                self._update_views()
                if res.match_in_speaker:
                    self._focus_continuous_box(res.box_index, move_cursor=True)
                    self.entry_speaker.focus_set()
                    self.entry_speaker.selection_range(res.start_pos, res.end_pos)
                else:
                    self._focus_continuous_box(
                        res.box_index,
                        move_cursor=True,
                        char_offset=res.start_pos,
                        explicit_span=(res.start_pos, res.end_pos),
                    )
            else:
                self._update_views()
                if res.match_in_speaker:
                    self.entry_speaker.focus_set()
                    self.entry_speaker.selection_range(res.start_pos, res.end_pos)
                else:
                    self._highlight_dialogue_matches((res.start_pos, res.end_pos))
                    self.txt_dialogue.focus_set()
        elif not self.current_doc and res.line_number > 0:
            self._update_views()
            target_widget = self.txt_continuous if self.var_continuous_view.get() else self.txt_dialogue
            target_widget.tag_remove("search_hit", "1.0", tk.END)
            s_idx = f"{res.line_number}.{res.start_pos}"
            e_idx = f"{res.line_number}.{res.end_pos}"
            target_widget.tag_add("search_hit", s_idx, e_idx)
            target_widget.see(s_idx)
            target_widget.focus_set()

    def on_clear_search(self) -> None:
        self._is_searching = False
        self.active_search_options = None
        self._reset_search_results_state()
        clear_hl = getattr(self, "on_clear_search_highlights", None)
        if callable(clear_hl):
            clear_hl(silent=True)
        else:
            self.txt_dialogue.tag_remove("search_hit", "1.0", tk.END)
            self.txt_continuous.tag_remove("search_hit", "1.0", tk.END)
        if hasattr(self, "_highlight_continuous_matches"):
            self._highlight_continuous_matches()
        self.lbl_results_title.config(text="Search Results (0 matches)")

    def _apply_compiled_replacement(
        self,
        text: str,
        matcher: Callable[[str], List[Any]],
        replacement: str,
        is_regex: bool = False,
        ignore_ws: bool = False,
        count: int = 0,
        regex_pattern: Optional[re.Pattern] = None,
    ) -> Tuple[str, int]:
        """Apply replacement across text honoring Match Case, Regex, and Ignore Whitespace (BUG-24 / QW-R06).

        Replaces non-overlapping spans returned by matcher in reverse order to preserve indexing.
        When is_regex is True, supports group backreferences via regex substitution.
        Returns (new_text, occurrences_replaced).
        """
        if not text:
            return text, 0

        if is_regex:
            rx = regex_pattern
            if rx is None:
                if hasattr(matcher, "__closure__") and matcher.__closure__:
                    for cell in matcher.__closure__:
                        if isinstance(cell.cell_contents, re.Pattern):
                            rx = cell.cell_contents
                            break
            if rx is None:
                q = getattr(self, "search_var", None).get() if getattr(self, "search_var", None) else ""
                flags = 0 if getattr(self, "var_case", None) and self.var_case.get() else re.IGNORECASE
                validate_safe_regex_pattern(q, flags)
                rx = re.compile(q, flags)
            matches = [m for m in rx.finditer(text) if m.end() > m.start()]
            if count > 0:
                matches = matches[:count]
            if not matches:
                return text, 0
            result = text
            for match in reversed(matches):
                result = (
                    result[:match.start()]
                    + match.expand(replacement)
                    + result[match.end():]
                )
            return result, len(matches)

        matches = matcher(text)
        if not matches:
            return text, 0

        if count > 0:
            matches = matches[:count]

        res = text
        for item in reversed(matches):
            start, end = item[0], item[1]
            res = res[:start] + replacement + res[end:]
        return res, len(matches)
