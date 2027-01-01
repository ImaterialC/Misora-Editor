"""XUAT batch synchronization, index lifecycle, import and cleanup."""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from core.xuat_index import CacheState
from ui.legacy_seam import legacy_host as host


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


def _sync_modified_boxes_to_xuat(
    self,
    doc: Any,
    boxes_or_indices: Iterable[Any],
    orig_jp_map: Dict[int, str],
    backup_dir: Optional[host.Path] = None,
) -> Tuple[host.BatchSyncResult, Dict[str, Any]]:
    """
    Synchronize modified boxes to XUAT dictionaries in a single bounded pass (S11b2 / Q-02b)
    with immutable JP keys, strict Translation\\en\\Text alignment, single batched conflict gate,
    pre-write freshness check, and granular outcome reporting.
    """
    targets, meta = self._build_xuat_batch_targets(doc, boxes_or_indices, orig_jp_map)
    ineligible_count = int(meta.get("ineligible_box_count", 0) or 0)
    if not self.var_sync_xuat.get() or not self.xuat_search_roots or not doc or not getattr(doc, "boxes", None):
        return host.BatchSyncResult(), meta
    if not targets:
        if ineligible_count > 0:
            self.logger.info(
                "XUAT Sync",
                f"Synced 0/0 box(es) across 0 XUAT file(s) in 0.000s (scanned 0 files, 0 lines); "
                f"skipped {ineligible_count} ineligible box(es) without JP key",
            )
        return host.BatchSyncResult(), meta

    def _prompt_c1_batch(conflicts: List[host.BatchConflictItem]) -> bool:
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
        return bool(host.messagebox.askyesno("XUAT Translation Conflict", prompt_msg))

    if self._is_glossary_armed():
        preflight_items = [
            (
                f"Box #{t.box_index + 1}" if t.box_index >= 0 else t.target_token,
                t.new_english,
                host.escape_xuat_value(t.new_english),
            )
            for t in targets
        ]
        xu_findings = host.scan_xuat_batch_targets_xu003(preflight_items)
        if xu_findings:
            summary = host.format_xu003_summary(xu_findings)
            logger = host._safe_host_attr(self, "logger", None)
            if logger is not None:
                logger.warning(
                    "XUAT Sync",
                    f"Aborted secondary XUAT batch due to armed XU003 placeholder leak(s):\n{summary}",
                )
            set_status_fn = host._safe_host_attr(self, "set_status", None)
            if callable(set_status_fn):
                set_status_fn(
                    "Primary Save ok; XUAT Sync aborted due to leaked [[G_...]] placeholder token.",
                    is_error=True,
                )
            aborted = host.BatchSyncResult(
                io_failed_tokens={t.target_token for t in targets},
            )
            return aborted, meta

    result = self.sync_manager.batch_sync(
        targets=targets,
        search_roots=self.xuat_search_roots,
        backup=True,
        backup_dir=backup_dir,
        conflict_callback=_prompt_c1_batch,
        is_excluded_fn=host._is_excluded_xuat_file,
        resolve_roots_fn=host.resolve_xuat_text_roots,
        backup_path_fn=host.make_collision_resistant_backup_path,
    )

    recovery = getattr(result, "reconciliation_required", {}) or {}
    rolled_back = getattr(result, "rolled_back_paths", ()) or ()
    affected = set(recovery).union(rolled_back)
    if affected:
        lines = [f"Reconciliation required: {path} ({reason})" for path, reason in recovery.items()]
        lines.extend(f"Rolled back: {path}" for path in sorted(rolled_back))
        warning = "\n".join(lines)
        self.logger.warning("XUAT Sync", warning)
        self._supersede_xuat_build()
        self._publish_xuat(None)
        host.messagebox.showwarning("XUAT batch recovery", warning, parent=self)

    search_engine = getattr(self, "search_engine", None)
    if search_engine is not None:
        synced_paths = affected.union(getattr(result, "synced_file_paths", ()) or ())
        if synced_paths and callable(getattr(search_engine, "invalidate_path", None)):
            inv = getattr(search_engine, "invalidate_path", None)
            if callable(inv):
                for sp in synced_paths:
                    try:
                        inv(sp)
                    except Exception:
                        pass
        elif affected or getattr(result, "synced_files", None):
            clear_fn = getattr(search_engine, "clear_cache", None)
            if callable(clear_fn):
                try:
                    clear_fn()
                except Exception:
                    pass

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
    pending, self._xuat_index_callbacks = self._xuat_index_callbacks, []
    owner = vars(self).pop("_xuat_ready_owner", None)
    was_loading = self._xuat_loading
    cancelled = vars(self).pop("_xuat_on_superseded", None)
    self._xuat_loading = False
    self._xuat_state = host.CacheState.UNINITIALIZED
    if self._xuat_index_poll_id is not None:
        self.after_cancel(self._xuat_index_poll_id)
        self._xuat_index_poll_id = None
    seq = self._xuat_index_seq
    callbacks = [cancelled] if cancelled else []
    if was_loading:
        for item in pending:
            generation, callback = item
            if item is not owner and generation == seq - 1:
                callbacks.append(lambda cb=callback: cb(None, "XUAT scan superseded"))
    for callback in callbacks:
        try:
            callback()
        except Exception as exc:
            self.logger.exception("XUAT cancellation callback failed", exc)
    return seq


def _publish_xuat(self, snapshot, *, unavailable=CacheState.FAILED):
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
        self._xuat_ready_owner = (seq, on_ready)
        self._xuat_index_callbacks.append(self._xuat_ready_owner)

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
        vars(self).pop("_xuat_ready_owner", None)
        pending_cbs = list(getattr(self, "_xuat_index_callbacks", ()))
        self._xuat_index_callbacks = []
        for _cb_seq, cb in pending_cbs:
            if getattr(self, "_destroyed", False):
                break
            try:
                if processing_seq != self._xuat_index_seq:
                    cb(None, "XUAT scan superseded")
                else:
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

    existing = getattr(self, "_import_xuat_dialog", None)
    if existing is not None:
        try:
            if existing.winfo_exists():
                existing.lift()
                existing.focus_force()
                return existing
        except Exception:
            pass

    idx = xuat_index if xuat_index is not None else self._get_or_build_xuat_index()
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
