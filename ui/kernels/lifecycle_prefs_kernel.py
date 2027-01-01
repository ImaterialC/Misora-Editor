"""Application startup, preferences, document cleanup and shutdown."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple, Union

from ui.legacy_seam import legacy_host as legacy


def init_mecab_runtime(self) -> None:
    self.mecab_config: legacy.MecabConfig = legacy.MecabConfig()
    self._mecab_runtime: Optional[legacy.MecabRuntime] = legacy.MecabRuntime()


def restore_window_state(self) -> None:
    # Restore saved window geometry and view toggles (Bug #2 / S9c / MAP-042)
    if hasattr(self, "_saved_geometry") and self._saved_geometry:
        try:
            sw = int(self.winfo_screenwidth() or 1920)
            sh = int(self.winfo_screenheight() or 1080)
            safe_geom = legacy.sanitize_window_geometry(
                self._saved_geometry, sw, sh, work_area_fn=self._get_monitor_work_area
            )
            if safe_geom:
                self.geometry(safe_geom)
        except legacy.tk.TclError as exc:
            self.logger.warning("UI / Theme / Config", f"Failed to apply saved window geometry: {exc}")
        except Exception as exc:
            self.logger.warning("UI / Theme / Config", f"Unexpected error restoring saved window geometry: {exc}")
    if hasattr(self, "_saved_continuous_view") and hasattr(self, "var_continuous_view"):
        if self._saved_continuous_view:
            self.var_continuous_view.set(True)
            self._on_toggle_continuous_view()
        else:
            self.var_continuous_view.set(False)
    if hasattr(self, "_saved_sync_xuat") and hasattr(self, "var_sync_xuat"):
        self.var_sync_xuat.set(self._saved_sync_xuat)


def _close_splash_safely(self) -> None:
    sp = getattr(self, "_splash", None)
    if sp is not None:
        self._splash = None
        try:
            sp.close()
        except Exception:
            pass


def withdraw(self, app_class: type) -> None:  # type: ignore[override]
    """Track external withdraw() calls after __init__ so _deferred_restore never overrides them."""
    if getattr(self, "_startup_init_complete", False):
        self._caller_withdrew = True
    super(app_class, self).withdraw()


def deiconify(self, app_class: type) -> None:  # type: ignore[override]
    self._caller_withdrew = False
    super(app_class, self).deiconify()
    self._apply_windows_title_bar_theme(self)


def _clamp_window_to_work_area(self) -> None:
    """Clamp a revealed normal main window strictly inside its monitor work area (MAP-042)."""
    try:
        if (
            not self.winfo_exists()
            or getattr(self, "_destroyed", False)
            or getattr(self, "_caller_withdrew", False)
        ):
            return
        if self.state() != "normal":
            return
        self.update_idletasks()
        cur_geom = self.geometry()
        parsed = legacy._parse_tk_geometry(cur_geom)
        if parsed is None or parsed[0] <= 1 or parsed[1] <= 1:
            return
        sw = int(self.winfo_screenwidth() or 1920)
        sh = int(self.winfo_screenheight() or 1080)
        safe_geom = legacy.sanitize_window_geometry(
            cur_geom, sw, sh, work_area_fn=self._get_monitor_work_area
        )
        if safe_geom and safe_geom != cur_geom:
            self.geometry(safe_geom)
    except Exception as exc:
        try:
            if hasattr(self, "logger") and self.logger:
                self.logger.warning("UI / Theme / Config", f"Post-reveal geometry clamp skipped: {exc}")
        except Exception:
            pass


def _install_exception_hooks(self) -> None:
    self._prev_excepthook = legacy.sys.excepthook
    app_ref = legacy.weakref.ref(self)

    def _sys_excepthook(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            legacy.sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        app = app_ref()
        if app is not None and hasattr(app, "logger") and app.logger:
            app.logger.exception("Unhandled Python exception:", exc_value)
        else:
            legacy.sys.__excepthook__(exc_type, exc_value, exc_tb)

    legacy.sys.excepthook = _sys_excepthook
    self._installed_excepthook = _sys_excepthook


def report_callback_exception(self, exc, val, tb) -> None:  # type: ignore[override]
    self.logger.exception("Unhandled Tkinter callback exception:", val)
    try:
        err_msg = f"Error: {val}"
        self.set_status(err_msg, is_error=True)
        self.show_toast(err_msg, duration_ms=4000, is_accent=False, is_error=True, status_bar=False)
    except Exception:
        pass


def _confirm_workspace_close(self) -> bool:
    path = vars(self).get("_current_project_path")
    if not path or getattr(self, "_test_bypass_dialogs", False) is True:
        return True
    if not self._workspace_dirty:
        return True
    answer = legacy.messagebox.askyesnocancel(
        "Save Project", f"Save Project changes to {path.name}?", parent=self
    )
    return answer is False or (answer is True and self.save_project(path))


def _on_app_exit(self) -> None:
    """Save configuration cleanly on window close and exit (S3).

    Prompts Save/Discard/Cancel per dirty document.
    Aborts exit if Cancel is chosen or if any save fails.
    """
    if getattr(self, "_exit_in_progress", False):
        return
    if vars(self).get("_bundle_mutating"):
        self.set_status("Wait for bundle recovery to finish before exiting.", is_error=True)
        return
    self._exit_in_progress = True
    completed_destroy = False
    try:
        if not self._flush_active_widget():
            if getattr(self, "logger", None):
                self.logger.warning("UI / Theme / Config", "Exit aborted: failed to flush active editor widget.")
            self.set_status("Exit aborted: could not commit active editor widget.", is_error=True)
            return

        dirty_paths = [
            p for p, d in list(self.open_documents.items())
            if (p == self.current_file_path and self.is_dirty) or d.get("dirty")
        ]
        if self.current_file_path and self.is_dirty:
            cur_p = legacy.Path(self.current_file_path).resolve()
            if cur_p not in [p.resolve() for p in dirty_paths]:
                dirty_paths.append(cur_p)

        for p in dirty_paths:
            ans = legacy.messagebox.askyesnocancel(
                "Unsaved Changes",
                f"'{p.name}' has unsaved changes.\nSave before exiting?",
                parent=self,
            )
            if ans is None:
                return
            if ans:
                if not self._save_document_entry(p):
                    return

        if not _confirm_workspace_close(self):
            return

        # Sweep pending after jobs first (BUG-32)
        try:
            for job_id in self.tk.call("after", "info"):
                try:
                    self.after_cancel(job_id)
                except Exception:
                    pass
        except Exception:
            pass

        ai_panel = getattr(self, "_ai_prompt_panel", None)
        if ai_panel is not None:
            try:
                ai_panel.flush_edits(save=False)
            except Exception:
                pass

        self.logger.info("UI / Theme / Config", "Saving configuration on exit...")
        if not self._save_user_prefs(silent=True):
            if getattr(self, "logger", None):
                self.logger.warning(
                    "UI / Theme / Config",
                    f"Preferences could not be saved on exit ('{legacy.CONFIG_PATH}').",
                )
            if not legacy.messagebox.askyesno(
                "Preferences not saved", "Could not save preferences. Exit without saving them?",
                parent=self, default="no",
            ):
                return
        self._cleanup_drag_and_drop()
        self.destroy()
        completed_destroy = True
    finally:
        if not completed_destroy:
            self._exit_in_progress = False


def _teardown_app_resources(self) -> None:
    """Idempotent teardown of Tk resources, workers, child dialogs, and hooks (MAP-007/008/009)."""
    if getattr(self, "_teardown_done", False):
        return
    self._teardown_done = True
    self._destroyed = True
    _close_dialogs_and_hooks(self)
    _stop_background_work(self)
    _cancel_pending_jobs(self)
    _release_tk_resources(self)


def _close_dialogs_and_hooks(self) -> None:
    from ui.kernels.bundle_tools_kernel import dialogs
    for dialog in dialogs(self):
        with legacy.suppress(Exception):
            dialog.close(shutdown=True)
    if vars(self).get("_subtitle_workspace") is not None:
        with legacy.suppress(Exception):
            self._subtitle_workspace.destroy()
    modal = getattr(self, "_options_modal", None)
    if modal is not None:
        try:
            modal.close(from_app=True)
        except Exception:
            pass
        self._options_modal = None
    dual = getattr(self, "_dual_view_controller", None)
    if dual is not None:
        try:
            dual.destroy()
        except Exception:
            pass
        self._dual_view_controller = None
    ai_panel = getattr(self, "_ai_prompt_panel", None)
    if ai_panel is not None:
        try:
            ai_panel.destroy()
        except Exception:
            pass
        self._ai_prompt_panel = None

    if hasattr(self, "_shutdown_debug_console"):
        try:
            self._shutdown_debug_console()
        except Exception:
            pass

    if hasattr(self, "_close_splash_safely"):
        try:
            self._close_splash_safely()
        except Exception:
            pass

    # Restore sys.excepthook only if still pointing to our installed hook (MAP-008)
    prev = getattr(self, "_prev_excepthook", None)
    installed = getattr(self, "_installed_excepthook", None)
    if prev is not None and installed is not None and legacy.sys.excepthook is installed:
        legacy.sys.excepthook = prev


def _stop_background_work(self) -> None:
    # Signal worker cancellations
    self.search_cancel_flag = True
    if hasattr(self, "_search_cancel_event") and self._search_cancel_event is not None:
        try:
            self._search_cancel_event.set()
        except Exception:
            pass
    if hasattr(self, "_cancel_mtl_box_requests"):
        try:
            self._cancel_mtl_box_requests()
        except Exception:
            pass
    if hasattr(self, "_cancel_mtl_all_batch"):
        try:
            self._cancel_mtl_all_batch()
        except Exception:
            pass
    runtime = vars(self).get("_mtl_plugin_runtime") if hasattr(self, "__dict__") else None
    if runtime is not None:
        try:
            runtime.shutdown()
        except Exception:
            pass
    # Tear down render-only MeCab transform trace, RubyCanvasView, and runtime (DEC-26)
    mecab_trace_id = vars(self).get("_mecab_transform_trace_id") if hasattr(self, "__dict__") else None
    raw_transform_var = vars(self).get("var_raw_text_transform") if hasattr(self, "__dict__") else None
    if mecab_trace_id is not None and raw_transform_var is not None:
        try:
            raw_transform_var.trace_remove("write", mecab_trace_id)
        except Exception:
            pass
    if hasattr(self, "_mecab_transform_trace_id"):
        self._mecab_transform_trace_id = None
    raw_ruby = vars(self).get("raw_text_ruby_view") if hasattr(self, "__dict__") else None
    if raw_ruby is not None:
        try:
            raw_ruby.destroy()
        except Exception:
            pass
        self.raw_text_ruby_view = None
    mecab_rt = vars(self).get("_mecab_runtime") if hasattr(self, "__dict__") else None
    if mecab_rt is not None:
        try:
            mecab_rt.shutdown()
        except Exception:
            pass
        self._mecab_runtime = None
    glossary_store = vars(self).get("_glossary_store") if hasattr(self, "__dict__") else None
    if glossary_store is not None:
        try:
            glossary_store.clear_all()
        except Exception:
            pass


def _cancel_pending_jobs(self) -> None:
    # Sweep all pending Tk after jobs first (BUG-32)
    try:
        for job_id in self.tk.call("after", "info"):
            try:
                self.after_cancel(job_id)
            except Exception:
                pass
    except Exception:
        pass

    for job_attr in (
        "_search_poll_job",
        "_mtl_poll_job",
        "_mtl_drawer_poll_id",
        "_mtl_auto_after_id",
        "_mecab_poll_job",
        "_xuat_index_poll_id",
        "_xuat_view_poll",
        "_toast_after_id",
        "_status_after_id",
        "_speaker_focus_out_after_id",
        "_cont_resize_job",
        "_pixel_ruler_redraw_job",
        "_eyedropper_after_id",
        "_dnd_after_job",
    ):
        if hasattr(self, job_attr):
            job_id = getattr(self, job_attr)
            if job_id:
                try:
                    self.after_cancel(job_id)
                except Exception:
                    pass
                setattr(self, job_attr, None)

    # Cancel & bounded-join XUAT index worker (queue-only, deadlock-free)
    if hasattr(self, "_xuat_index_callbacks"):
        with legacy.suppress(Exception):
            self._xuat_index_callbacks.clear()
        cancelled = vars(self).pop("_xuat_on_superseded", None)
        if cancelled:
            with legacy.suppress(Exception):
                cancelled()
    if hasattr(self, "_xuat_index_cancel") and self._xuat_index_cancel is not None:
        try:
            self._xuat_index_cancel.set()
        except Exception:
            pass
        self._xuat_index_cancel = None
    if hasattr(self, "_xuat_index_thread") and self._xuat_index_thread is not None:
        try:
            if self._xuat_index_thread.is_alive():
                self._xuat_index_thread.join(timeout=1.0)
        except Exception:
            pass
        self._xuat_index_thread = None

    if hasattr(self, "_progress_mgr") and self._progress_mgr is not None:
        try:
            self._progress_mgr.shutdown()
        except Exception:
            pass

    if hasattr(self, "_close_speaker_autocomplete"):
        try:
            self._close_speaker_autocomplete()
        except Exception:
            pass

    if hasattr(self, "_toast_queue"):
        with legacy.suppress(Exception):
            self._toast_queue.clear()
    if hasattr(self, "_toast_widget") and self._toast_widget:
        try:
            self._toast_widget.destroy()
        except Exception:
            pass
        self._toast_widget = None
    self._toast_active = False


def _release_tk_resources(self) -> None:
    # Non-interactive child Toplevel sweep (MAP-009)
    import inspect
    _tk_or_img_types: Tuple[type, ...] = (
        (legacy.tk.Variable, legacy.tk.Image, legacy.tkfont.Font, legacy.ImageTk.PhotoImage)
        if legacy.ImageTk is not None
        else (legacy.tk.Variable, legacy.tk.Image, legacy.tkfont.Font)
    )
    try:
        for child in list(self.winfo_children()):
            if isinstance(child, legacy.tk.Toplevel):
                try:
                    if hasattr(child, "_on_close"):
                        sig = inspect.signature(child._on_close)
                        if "interactive" in sig.parameters:
                            child._on_close(interactive=False)
                        else:
                            child._on_close()
                    elif hasattr(child, "close"):
                        child.close()
                    else:
                        legacy.safe_grab_release(child)
                        if child.winfo_exists():
                            child.destroy()
                    for c_attr, c_val in list(child.__dict__.items()):
                        if isinstance(c_val, _tk_or_img_types):
                            setattr(child, c_attr, None)
                except legacy.tk.TclError:
                    pass
                except Exception:
                    pass
    except Exception:
        pass

    for dlg_attr in (
        "_xuat_cleanup_dialog",
        "_xuat_cleanup_settings_dialog",
        "_import_xuat_dialog",
        "_about_dialog",
        "_translator_dialog",
        "_color_picker_win",
        "_support_me_dialog",
    ):
        if hasattr(self, dlg_attr):
            with legacy.suppress(Exception):
                setattr(self, dlg_attr, None)

    # Detach Tk Variable, Tk Image, and PIL ImageTk.PhotoImage references on self before super().destroy() (MAP-007)
    for attr in self._TK_VAR_ATTRS:
        if hasattr(self, attr):
            with legacy.suppress(Exception):
                setattr(self, attr, None)
    for container in ("var_log_categories", "_mtl_drawer_engine_vars"):
        c = getattr(self, container, None)
        if isinstance(c, dict):
            with legacy.suppress(Exception):
                c.clear()
    for attr, val in list(self.__dict__.items()):
        if isinstance(val, _tk_or_img_types):
            with legacy.suppress(Exception):
                setattr(self, attr, None)

    with legacy.suppress(Exception):
        self._cleanup_drag_and_drop()


def _on_root_destroy(self, event: legacy.tk.Event) -> None:
    if event.widget is self:
        self._teardown_app_resources()


def destroy(self, app_class: type) -> None:
    _dead_widgets: List[Any] = []
    try:
        try:
            with legacy.suppress(Exception):
                self._teardown_app_resources()

            # Dispose each environment independently before releasing Tk.
            for entry in list(getattr(self, "open_documents", {}).values()):
                with legacy.suppress(Exception):
                    if isinstance(entry, dict) and entry.get("env"):
                        legacy.dispose_unity_env(entry["env"])
            if getattr(self, "current_unity_env", None):
                with legacy.suppress(Exception):
                    legacy.dispose_unity_env(self.current_unity_env)
                self.current_unity_env = None
            timer = vars(self).pop("_live_preview_timer", None)
            if timer:
                with legacy.suppress(legacy.tk.TclError):
                    self.after_cancel(timer)
            with legacy.suppress(Exception):
                legacy.prune_icon_cache(self)
            with legacy.suppress(Exception):
                legacy.prune_preview_cache(self)
            for attr in ("_all_script_render_images", "_dialogue_preview_images"):
                with legacy.suppress(Exception):
                    getattr(self, attr).clear()
            with legacy.suppress(Exception):
                self._clear_card_registry()
            with legacy.suppress(Exception):
                self._as_card_pool.clear()
            self._as_box0_card = None
            with legacy.suppress(Exception):
                self._qe_seg_widgets.clear()
            self._qe_session = None
            if getattr(self, "font_manager", None):
                with legacy.suppress(Exception):
                    self.font_manager.dispose()

            # Collect descendant widget refs before super(app_class, self).destroy() clears children dicts
            _w_stack = list(getattr(self, "children", {}).values())
            while _w_stack:
                _w = _w_stack.pop()
                _dead_widgets.append(_w)
                _ch = getattr(_w, "children", None)
                if isinstance(_ch, dict) and _ch:
                    _w_stack.extend(_ch.values())

            # Collect detached Tk variables/images/fonts on the live Tcl main thread before super(app_class, self).destroy()
            legacy.gc.collect()
        finally:
            with legacy.suppress(legacy.tk.TclError):
                super(app_class, self).destroy()
    finally:
        # Break remaining widget/helper cycles so self.app = None frees _tkinter.tkapp synchronously on main thread
        self._progress_mgr = None
        if hasattr(self, "_all_menus") and isinstance(self._all_menus, list):
            self._all_menus.clear()
        for _w in _dead_widgets:
            _ch = getattr(_w, "children", None)
            if isinstance(_ch, dict):
                _ch.clear()
            _tip = getattr(_w, "_tooltip", None)
            if _tip is not None:
                try:
                    _tip.cancel_timer()
                    _tip.hide_tip()
                except Exception:
                    pass
                _tip.widget = None
                _tip._label = None
                _tip.tip_window = None
                try:
                    _w._tooltip = None
                except Exception:
                    pass
            if hasattr(_w, "_pa01_icon_ref"):
                try:
                    _w._pa01_icon_ref = None
                except Exception:
                    pass
            if hasattr(_w, "master"):
                _w.master = None
            if hasattr(_w, "_tclCommands"):
                _w._tclCommands = None
            if hasattr(_w, "tk"):
                _w.tk = None
        _dead_widgets.clear()
        if hasattr(self, "children") and isinstance(self.children, dict):
            self.children.clear()
        for attr, val in list(self.__dict__.items()):
            if val is not self and (
                isinstance(val, legacy.tk.Misc)
                or type(val).__name__ in ("_ProgressTaskManager", "_ReplaceRowProxy", "ToolTip", "DebugConsoleController", "AIPromptPanel")
            ):
                setattr(self, attr, None)
        legacy.gc.collect()
        # Terminate background logger last inside safe try/except (BUG-32)
        if hasattr(self, "logger") and self.logger:
            try:
                self.logger.close()
            except Exception:
                pass


def _cleanup_config_tmp_file(self, tmp_path: legacy.Path) -> bool:
    """Remove an orphaned config .tmp file safely, clearing read-only bits on Windows (STAB-EXTRA-02)."""
    try:
        if not tmp_path.exists():
            return True
    except OSError as exc:
        if getattr(self, "logger", None):
            self.logger.warning("UI / Theme / Config", f"Could not stat config temp file '{tmp_path}': {exc}")
        return False
    try:
        tmp_path.unlink(missing_ok=True)
        return True
    except PermissionError as first_err:
        try:
            legacy.os.chmod(tmp_path, 0o666)
            tmp_path.unlink(missing_ok=True)
            return True
        except Exception as exc:
            if getattr(self, "logger", None):
                self.logger.warning(
                    "UI / Theme / Config",
                    f"Failed removing orphan config temp file '{tmp_path}': {exc or first_err}",
                )
            return False
    except Exception as exc:
        if getattr(self, "logger", None):
            self.logger.warning("UI / Theme / Config", f"Failed removing orphan config temp file '{tmp_path}': {exc}")
        return False


def _load_user_prefs(self) -> Dict[str, Any]:
    """Load saved font, theme & debug settings from misora_config.json."""
    orphan_tmp = legacy.CONFIG_PATH.with_suffix(".json.tmp")
    try:
        if orphan_tmp.exists():
            if self._cleanup_config_tmp_file(orphan_tmp) and getattr(self, "logger", None):
                self.logger.info("UI / Theme / Config", f"Removed orphaned config temp file '{orphan_tmp}'")
    except OSError:
        pass
    merged_theme = dict(legacy.DEFAULT_PREFS["theme"])
    merged_debug: Dict[str, Any] = {
        "log_to_file": False,
        "level": "Info",
        "categories": {cat: True for cat in legacy.LOG_CATEGORIES},
    }
    prefs: Dict[str, Any] = {
        "dialogue_font_family": legacy.DEFAULT_PREFS["dialogue_font_family"],
        "dialogue_font_size": legacy.DEFAULT_PREFS["dialogue_font_size"],
        "raw_font_size": legacy.DEFAULT_PREFS["raw_font_size"],
        "ui_font_size": legacy.DEFAULT_PREFS["ui_font_size"],
        "theme": merged_theme,
        "debug": merged_debug,
    }
    config_existed = legacy.CONFIG_PATH.is_file()
    loaded_raw: Dict[str, Any] = {}
    if config_existed:
        from copy import deepcopy
        defaults = deepcopy(prefs)
        staged = {}
        try:
            raw = legacy.json.loads(legacy.CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                loaded_raw = raw
                staged["_setup_wizard_completed"] = raw.get("setup_wizard_completed") is True
                if isinstance(raw.get("dialogue_font_family"), str) and raw["dialogue_font_family"].strip():
                    raw_fam = raw["dialogue_font_family"].strip()
                    if hasattr(self, "font_manager"):
                        migrated_fam, was_migrated = self.font_manager.migrate_legacy_font(raw_fam)
                        prefs["dialogue_font_family"] = migrated_fam
                        if was_migrated:
                            staged["_font_migration_notice"] = (
                                f"Migrated legacy font '{raw_fam}' to '{migrated_fam}'."
                            )
                            self.logger.info("UI / Theme / Config", staged["_font_migration_notice"])
                    else:
                        prefs["dialogue_font_family"] = raw_fam
                for k, lo, hi in (
                    ("dialogue_font_size", 8, 28),
                    ("raw_font_size", 7, 22),
                    ("ui_font_size", 8, 16),
                ):
                    val = raw.get(k)
                    if isinstance(val, int) and not isinstance(val, bool) and lo <= val <= hi:
                        prefs[k] = val
                staged["adv_command_editing"] = raw.get("adv_command_editing") is True
                staged["adv_default_edit_scope"] = "shared" if raw.get("adv_default_edit_scope") == "shared" else "local"
                saved_theme = raw.get("theme")
                if isinstance(saved_theme, dict):
                    for tk_key in merged_theme:
                        hv = saved_theme.get(tk_key)
                        if isinstance(hv, str) and legacy.HEX_COLOR_RE.match(hv.strip()):
                            merged_theme[tk_key] = hv.strip().lower()
                saved_dbg = raw.get("debug")
                if isinstance(saved_dbg, dict):
                    # Legacy console_visible key is tolerated and silently ignored (RM-01)
                    if isinstance(saved_dbg.get("log_to_file"), bool):
                        merged_debug["log_to_file"] = saved_dbg["log_to_file"]
                    if saved_dbg.get("level") in legacy.LOG_LEVELS:
                        merged_debug["level"] = saved_dbg["level"]
                    scats = saved_dbg.get("categories")
                    if isinstance(scats, dict):
                        for cat in legacy.LOG_CATEGORIES:
                            if cat == legacy.ALWAYS_ON_CATEGORY:
                                merged_debug["categories"][cat] = True
                            elif isinstance(scats.get(cat), bool):
                                merged_debug["categories"][cat] = scats[cat]
            self.logger.debug("UI / Theme / Config", f"Loaded config from {legacy.CONFIG_PATH}")
            # Load Step 3-4 path/dock config (additive; no version bump needed)
            def _load_path(key: str) -> Optional[legacy.Path]:
                v = raw.get(key)
                return legacy.Path(v) if isinstance(v, str) and v else None
            staged["backup_folder"] = _load_path("backup_folder")
            staged["project_folder"] = _load_path("project_folder") or _load_path("bepinex_project_folder")
            staged["bepinex_project_folder"] = staged["project_folder"]
            staged["datamine_exe"] = _load_path("datamine_exe")
            staged["external_editor_path"] = _load_path("external_editor_path")
            staged["notepadpp_path"] = _load_path("notepadpp_path")
            staged["last_opened_dir"] = _load_path("last_opened_dir")
            staged["last_project_dir"] = _load_path("last_project_dir")
            staged["inject_destination_dir"] = _load_path("inject_destination_dir")
            raw_inject_mode = raw.get("inject_mode")
            if isinstance(raw_inject_mode, str) and raw_inject_mode in ("destination", "in_place"):
                staged["inject_mode"] = raw_inject_mode
            staged["selected_search_folder"] = _load_path("selected_search_folder")
            if isinstance(raw.get("saved_opened_files"), list):
                staged["_saved_opened_files"] = [legacy.Path(p) for p in raw["saved_opened_files"] if isinstance(p, str) and p and legacy.Path(p).exists()]
            else:
                staged["_saved_opened_files"] = []
            staged["_saved_active_file"] = _load_path("saved_active_file")
            if isinstance(raw.get("recent_files"), list):
                staged["recent_files"] = [legacy.Path(p) for p in raw["recent_files"] if isinstance(p, str) and p and legacy.Path(p).exists()]
            else:
                staged["recent_files"] = []
            if isinstance(raw.get("left_dock_tab"), str):
                staged["_left_dock_tab"] = raw["left_dock_tab"]
            if isinstance(raw.get("left_dock_width"), int):
                staged["_left_dock_width"] = max(140, min(600, raw["left_dock_width"]))
            staged["_subtitle_tip_hidden"] = raw.get("subtitle_tip_hidden") is True
            if isinstance(raw.get("datamine_confirm_skip"), bool):
                staged["_datamine_confirm_skip"] = raw["datamine_confirm_skip"]
            if isinstance(raw.get("show_line_numbers"), bool):
                staged["show_line_numbers"] = raw["show_line_numbers"]
            if isinstance(raw.get("show_column_ruler"), bool):
                staged["show_column_ruler"] = raw["show_column_ruler"]
            if isinstance(raw.get("mtl"), dict):
                mtl_raw = dict(raw["mtl"])
                raw_local_url = mtl_raw.get("local_mtl_url")
                if isinstance(raw_local_url, str) and raw_local_url.strip():
                    migrated_url = self._migrate_legacy_localhost_url(raw_local_url.strip())
                    if migrated_url != raw_local_url:
                        mtl_raw["local_mtl_url"] = migrated_url
                        mtl_raw["local_mtl_trusted"] = False
                        mtl_raw["local_mtl_trusted_url"] = ""
                        self.logger.info(
                            "MTL",
                            f"Migrated legacy local_mtl_url '{raw_local_url}' to '{migrated_url}' (S1 consent reset).",
                        )
                staged["mtl_config"] = legacy.MTLConfig.from_dict(mtl_raw)

            staged["mecab_config"] = legacy.MecabConfig.from_dict(raw.get("mecab"))
            staged["glossary_config"] = legacy.GlossaryConfig.from_dict(raw.get("glossary"))
            workflow = raw.get("story_workflow")
            staged["_story_workflow_config"] = dict(workflow) if isinstance(workflow, dict) else {}
            if isinstance(staged["_story_workflow_config"].get("auto_insert_box"), bool):
                staged["_ww_auto_insert_boxes"] = bool(staged["_story_workflow_config"]["auto_insert_box"])

            staged["_ai_prompt_presets"] = legacy.load_ai_prompt_presets(
                raw,
                legacy_mtl=raw.get("mtl") if isinstance(raw.get("mtl"), dict) else None,
                default_llm_prompt=legacy.DEFAULT_LLM_PROMPT,
            )
            staged["_ai_quick_launch_urls"] = legacy.load_quick_launch_urls(raw)
            if isinstance(raw.get("dnd_batch_threshold"), int):
                staged["dnd_batch_threshold"] = max(0, raw["dnd_batch_threshold"])
            if isinstance(raw.get("dnd_size_threshold_mb"), (int, float)):
                staged["dnd_size_threshold_mb"] = max(0.0, float(raw["dnd_size_threshold_mb"]))
            if isinstance(raw.get("dnd_filter_binary"), bool):
                staged["dnd_filter_binary"] = raw["dnd_filter_binary"]
            if isinstance(raw.get("window_geometry"), str) and raw["window_geometry"].strip():
                staged["_saved_geometry"] = raw["window_geometry"].strip()
            if isinstance(raw.get("continuous_view"), bool):
                staged["_saved_continuous_view"] = raw["continuous_view"]
            if isinstance(raw.get("sync_xuat"), bool):
                staged["_saved_sync_xuat"] = raw["sync_xuat"]
            if isinstance(raw.get("show_edit_ribbon"), bool):
                staged["_saved_show_edit_ribbon"] = raw["show_edit_ribbon"]
            if isinstance(raw.get("show_ngui_ribbon"), bool):
                staged["_saved_show_ngui_ribbon"] = raw["show_ngui_ribbon"]
            if isinstance(raw.get("mtl_drawer_enabled_engines"), dict):
                defaults = {
                    eng: (eng in ("XUAT Cache", "Google"))
                    for eng in self._MTL_DRAWER_ENGINE_ORDER
                }
                for eng_name in defaults:
                    val = raw["mtl_drawer_enabled_engines"].get(eng_name)
                    if isinstance(val, bool):
                        defaults[eng_name] = val
                staged["_mtl_drawer_enabled_engines"] = defaults
            sources = raw.get("xuat_cache_enabled")
            if isinstance(sources, dict):
                sources_enabled = staged["xuat_cache_enabled"] = dict(self.xuat_cache_enabled)
                for key in sources_enabled:
                    if isinstance(sources.get(key), bool):
                        sources_enabled[key] = sources[key]
            raw_xc = raw.get("xuat_cleanup")
            if isinstance(raw_xc, dict):
                if isinstance(raw_xc.get("safety_backup_enabled"), bool):
                    staged["xuat_safety_backup_enabled"] = raw_xc["safety_backup_enabled"]
                arch_dir_str = raw_xc.get("archive_dir")
                if isinstance(arch_dir_str, str) and arch_dir_str.strip():
                    staged["xuat_archive_dir"] = legacy.Path(arch_dir_str.strip())
                arch_ext_str = raw_xc.get("archive_ext")
                if isinstance(arch_ext_str, str) and arch_ext_str.strip():
                    ext_clean = arch_ext_str.strip()
                    staged["xuat_archive_ext"] = ext_clean if ext_clean.startswith(".") else "." + ext_clean
                arch_strat = raw_xc.get("archive_strategy")
                if isinstance(arch_strat, str) and arch_strat in legacy.VALID_ARCHIVE_STRATEGIES:
                    staged["xuat_archive_strategy"] = arch_strat
        except Exception as exc:
            prefs, loaded_raw = defaults, {}
            self.logger.warning("UI / Theme / Config", f"Failed to parse {legacy.CONFIG_PATH}: {exc}")
            try:
                ts = legacy.datetime.now().strftime("%Y%m%d_%H%M%S")
                bak_path = legacy.CONFIG_PATH.parent / f"misora_config.bak_{ts}.json"
                legacy.shutil.copy2(legacy.CONFIG_PATH, bak_path)
                self.logger.info("UI / Theme / Config", f"Preserved corrupt config as {bak_path}")
            except Exception as bak_err:
                self.logger.error("UI / Theme / Config", f"Failed to preserve corrupt config: {bak_err}")
        else:
            for name, value in staged.items():
                setattr(self, name, value)
            for key, runtime in (("mtl_config", "_mtl_plugin_runtime"), ("mecab_config", "_mecab_runtime")):
                service = vars(self).get(runtime)
                if service is not None and key in staged:
                    service.sync_from_config(staged[key])
    self._loaded_raw_config = dict(loaded_raw)
    self._first_run_wizard_needed = legacy.should_run_first_run_wizard(
        loaded_raw, config_existed=config_existed
    )
    return prefs


def _migrate_legacy_localhost_url(raw_url: str) -> str:
    """Perform one-time persisted localhost -> 127.0.0.1 migration without touching MTLConfig.from_dict."""
    try:
        parsed = legacy.urllib.parse.urlsplit(raw_url)
    except Exception:
        return raw_url
    host = (parsed.hostname or "").lower()
    if host != "localhost":
        return raw_url
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"http", "https"}:
        return raw_url
    netloc = "127.0.0.1"
    try:
        port = parsed.port
    except ValueError:
        return raw_url
    if port is not None:
        netloc = f"127.0.0.1:{port}"
    if parsed.username is not None or parsed.password is not None:
        return raw_url
    return legacy.urllib.parse.urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))


def _schedule_mecab_poll(self) -> None:
    """Arm the single on-demand MeCab completion poll chain only while work is pending."""
    if getattr(self, "_destroyed", False):
        return
    if getattr(self, "_mecab_poll_job", None) is not None:
        return
    rt = vars(self).get("_mecab_runtime") if hasattr(self, "__dict__") else None
    if rt is None or not rt.has_pending_work():
        return
    try:
        if hasattr(self, "winfo_exists") and self.winfo_exists():
            self._mecab_poll_job = self.after(15, self._poll_mecab_queue)
    except Exception:
        self._mecab_poll_job = None


def _poll_mecab_queue(self) -> None:
    """Drain completed render-only MeCab callbacks on the Tk UI thread."""
    self._mecab_poll_job = None
    if getattr(self, "_destroyed", False):
        return
    rt = vars(self).get("_mecab_runtime") if hasattr(self, "__dict__") else None
    if rt is None:
        return
    for callback, result in rt.drain_completed():
        err = getattr(result, "error", None)
        if err:
            err_str = str(err)
            if err_str != getattr(self, "_mecab_last_surfaced_error", None):
                self._mecab_last_surfaced_error = err_str
                if callable(getattr(self, "show_toast", None)):
                    try:
                        self.show_toast(f"MeCab: {err_str}", is_error=True)
                    except Exception:
                        pass
                if callable(getattr(self, "set_status", None)):
                    try:
                        self.set_status(f"MeCab: {err_str}", is_error=True)
                    except Exception:
                        pass
        else:
            self._mecab_last_surfaced_error = None
        try:
            callback(result)
        except Exception as exc:
            if vars(self).get("logger"):
                self.logger.warning("MeCab", f"Render callback failed: {exc}")
    if rt.has_pending_work():
        self._schedule_mecab_poll()


def _on_mecab_config_committed(self) -> None:
    """Sync runtime and refresh all render-only MeCab surfaces after a committed config save."""
    self._mecab_last_surfaced_error = None
    rt = vars(self).get("_mecab_runtime") if hasattr(self, "__dict__") else None
    if rt is not None:
        rt.sync_from_config(self.mecab_config)
    from ui.live_preview import refresh_mecab
    refresh_mecab(self)
    refresh_raw = getattr(self, "_refresh_raw_text_panel", None)
    if callable(refresh_raw):
        try:
            refresh_raw()
        except Exception:
            pass
    dual = getattr(self, "_dual_view_controller", None)
    if dual is not None and not getattr(dual, "destroyed", False):
        all_script = bool(getattr(getattr(self, "var_continuous_view", None), "get", lambda: False)())
        if getattr(dual, "active", False) and all_script and hasattr(dual, "_sync_pool_cards"):
            try:
                dual._sync_pool_cards()
            except Exception:
                pass


def _save_user_prefs(
    self,
    silent: bool = False,
    mtl_config_override: Optional[legacy.MTLConfig] = None,
    mecab_config_override: Optional[legacy.MecabConfig] = None,
    glossary_config_override: Optional[legacy.GlossaryConfig] = None,
    adv_command_editing_override: Optional[bool] = None,
    story_workflow_updates: Optional[Mapping[str, Any]] = None,
) -> bool:
    """Atomically persist current font, theme, path & MTL preferences to misora_config.json."""
    tmp_path: Optional[legacy.Path] = None
    try:
        permission = adv_command_editing_override
        if permission is None:
            permission = vars(self).get("adv_command_editing") is True
        if type(permission) is not bool:
            return False
        dbg_snapshot = self.logger.get_config_snapshot()
        self.prefs["debug"] = dbg_snapshot

        # The CLI owns this section and may have saved settings since the editor opened.
        workflow = dict(getattr(self, "_story_workflow_config", {}) or {})
        if legacy.CONFIG_PATH.is_file():
            try:
                current = legacy.json.loads(legacy.CONFIG_PATH.read_text(encoding="utf-8-sig"))
                if isinstance(current, dict) and isinstance(current.get("story_workflow"), dict):
                    workflow = dict(current["story_workflow"])
            except (OSError, UnicodeError, legacy.json.JSONDecodeError):
                pass
        if story_workflow_updates is not None:
            from core import story_config as _sc
            workflow = _sc.normalize_workflow_config(workflow)
            for wf_key, wf_val in story_workflow_updates.items():
                if wf_key in ("word_wrap", "auto_insert_box", "no_db"):
                    workflow[wf_key] = wf_val is True
                    if wf_key == "auto_insert_box":
                        self._ww_auto_insert_boxes = workflow[wf_key]
                elif wf_key == "workers":
                    workflow[wf_key] = _sc._parallel.validate_workers(int(wf_val), field="workers")
                elif wf_key == "hybrid_agent_tokens":
                    workflow[wf_key] = _sc.validate_agent_batch_tokens(int(wf_val), field=wf_key)
                elif wf_key in _sc._TOKEN_BUDGET_KEYS:
                    workflow[wf_key] = _sc.validate_batch_tokens(int(wf_val), field=wf_key)
                elif wf_key == "kyouka_timeout_seconds":
                    workflow[wf_key] = _sc.story_kyouka.validate_timeout(int(wf_val))
                elif wf_val is None or not str(wf_val).strip():
                    workflow.pop(wf_key, None)
                else:
                    text = str(wf_val).strip()
                    if wf_key == "web_repo" and not _sc._WEB_REPO_SLUG.fullmatch(text):
                        raise ValueError(f"Invalid web_repo slug (expected owner/repo): {text!r}")
                    workflow[wf_key] = text
        payload = {
            "config_version": 4,
            "adv_command_editing": permission,
            "adv_default_edit_scope": getattr(self, "adv_default_edit_scope", "local"),
            "setup_wizard_completed": bool(getattr(self, "_setup_wizard_completed", False)),
            "dialogue_font_family": str(self.prefs["dialogue_font_family"]),
            "dialogue_font_size": int(self.prefs["dialogue_font_size"]),
            "raw_font_size": int(self.prefs["raw_font_size"]),
            "ui_font_size": int(self.prefs["ui_font_size"]),
            "theme": dict(self.theme),
            "debug": dbg_snapshot,
            # Path & dock state
            "backup_folder": str(self.backup_folder) if self.backup_folder else "",
            "project_folder": str(self.project_folder) if getattr(self, "project_folder", None) else (str(self.bepinex_project_folder) if getattr(self, "bepinex_project_folder", None) else ""),
            "bepinex_project_folder": str(self.bepinex_project_folder) if getattr(self, "bepinex_project_folder", None) else (str(self.project_folder) if getattr(self, "project_folder", None) else ""),
            "datamine_exe": str(self.datamine_exe) if self.datamine_exe else "",
            "external_editor_path": str(self.external_editor_path) if self.external_editor_path else "",
            "notepadpp_path": str(self.notepadpp_path) if self.notepadpp_path else "",
            "last_opened_dir": str(self.last_opened_dir) if getattr(self, "last_opened_dir", None) else "",
            "last_project_dir": str(self.last_project_dir) if getattr(self, "last_project_dir", None) else "",
            "inject_destination_dir": str(self.inject_destination_dir) if getattr(self, "inject_destination_dir", None) else "",
            "inject_mode": (
                getattr(self, "inject_mode", "destination")
                if getattr(self, "inject_mode", "destination") in ("destination", "in_place")
                else "destination"
            ),
            "selected_search_folder": str(self.selected_search_folder) if getattr(self, "selected_search_folder", None) else "",
            "saved_opened_files": [str(p) for p in getattr(self, "open_documents", {}).keys() if p.exists()],
            "saved_active_file": str(self.current_file_path) if getattr(self, "current_file_path", None) and self.current_file_path.exists() else "",
            "recent_files": [str(p) for p in getattr(self, "recent_files", [])[:15] if isinstance(p, legacy.Path) and p.exists()],
            "left_dock_tab": self._left_dock_tab if hasattr(self, "_left_dock_tab") else "search",
            "left_dock_width": self._left_dock_width if hasattr(self, "_left_dock_width") else 340,
            "subtitle_tip_hidden": vars(self).get("_subtitle_tip_hidden", False),
            "datamine_confirm_skip": self._datamine_confirm_skip if hasattr(self, "_datamine_confirm_skip") else False,
            # Line numbers & rulers
            "show_line_numbers": bool(self.var_show_line_numbers.get()) if hasattr(self, "var_show_line_numbers") else self.show_line_numbers,
            "show_column_ruler": bool(self.var_show_column_ruler.get()) if hasattr(self, "var_show_column_ruler") else self.show_column_ruler,
            # MTL translation configuration (Rule 17: DPAPI encrypted secrets on disk)
            "mtl": (
                mtl_config_override.to_dict(secure=True)
                if mtl_config_override is not None
                else (self.mtl_config.to_dict(secure=True) if hasattr(self, "mtl_config") else {})
            ),
            # Render-only MeCab furigana configuration (DEC-26; strictly isolated from "mtl")
            "mecab": (
                mecab_config_override.to_dict()
                if mecab_config_override is not None
                else (self.mecab_config.to_dict() if hasattr(self, "mecab_config") else legacy.MecabConfig().to_dict())
            ),
            # Canonical Glossary v4 configuration (strictly separate from MTL/MeCab/AI presets)
            "glossary": (
                glossary_config_override.to_dict()
                if glossary_config_override is not None
                else legacy.MisoraApp._get_glossary_config(self).to_dict()
            ),
            "story_workflow": workflow,
            # PA-03 AI Prompt presets & Quick Launch URLs (strictly separate from MTLConfig.llm_system_prompt)
            "ai_prompt_presets": legacy.copy.deepcopy(getattr(self, "_ai_prompt_presets", legacy.default_preset_store())),
            "ai_quick_launch_urls": dict(getattr(self, "_ai_quick_launch_urls", legacy.DEFAULT_QUICK_LAUNCH_TARGETS)),
            # Drag & Drop safety configuration
            "dnd_batch_threshold": getattr(self, "dnd_batch_threshold", 10),
            "dnd_size_threshold_mb": getattr(self, "dnd_size_threshold_mb", 25.0),
            "dnd_filter_binary": getattr(self, "dnd_filter_binary", True),
            # Window geometry & view toggles (Bug #2 / MAP-042)
            "window_geometry": legacy._resolve_persistable_window_geometry(self),
            "continuous_view": bool(self.var_continuous_view.get()) if hasattr(self, "var_continuous_view") else False,
            "sync_xuat": bool(self.var_sync_xuat.get()) if hasattr(self, "var_sync_xuat") else True,
            "show_edit_ribbon": bool(self.var_show_edit_ribbon.get()) if hasattr(self, "var_show_edit_ribbon") else getattr(self, "_saved_show_edit_ribbon", True),
            "show_ngui_ribbon": bool(self.var_show_ngui_ribbon.get()) if hasattr(self, "var_show_ngui_ribbon") else getattr(self, "_saved_show_ngui_ribbon", False),
            "xuat_cache_enabled": dict(getattr(self, "xuat_cache_enabled", {}) or {}),
            "mtl_drawer_enabled_engines": dict(getattr(self, "_mtl_drawer_enabled_engines", {})),
            "xuat_cleanup": {
                "safety_backup_enabled": bool(
                    self.var_xuat_safety_backup.get()
                    if hasattr(self, "var_xuat_safety_backup")
                    else getattr(self, "xuat_safety_backup_enabled", True)
                ),
                "archive_dir": str(self.xuat_archive_dir) if getattr(self, "xuat_archive_dir", None) else "",
                "archive_ext": str(getattr(self, "xuat_archive_ext", legacy.DEFAULT_ARCHIVE_EXT) or legacy.DEFAULT_ARCHIVE_EXT),
                "archive_strategy": (
                    self.xuat_archive_strategy
                    if getattr(self, "xuat_archive_strategy", "combined") in legacy.VALID_ARCHIVE_STRATEGIES
                    else "combined"
                ),
            },
        }
        # In-memory serialization before file write ensures DPAPISecurityError never truncates config (BUG-33)
        encoded_payload = legacy.json.dumps(payload, indent=2, ensure_ascii=False)
        legacy.CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = legacy.CONFIG_PATH.with_suffix(".json.tmp")
        self._cleanup_config_tmp_file(tmp_path)
        tmp_path.write_text(encoded_payload, encoding="utf-8")
        legacy.os.replace(tmp_path, legacy.CONFIG_PATH)
        self._story_workflow_config = dict(workflow)
        if not silent:
            self.logger.debug("UI / Theme / Config", f"Saved config to {legacy.CONFIG_PATH}")
        return True
    except legacy.DPAPISecurityError as sec_err:
        self.logger.error("UI / Theme / Config", f"DPAPI security failure: {sec_err}. Preferences save aborted to prevent secret leakage.")
        if not silent:
            try:
                if hasattr(self, "winfo_exists") and self.winfo_exists():
                    self.show_toast("Security Error: Failed to encrypt credentials. Save aborted.", is_error=True)
            except (legacy.tk.TclError, Exception):
                pass
        return False
    except Exception as e:
        self.logger.error("UI / Theme / Config", f"Failed to save config '{legacy.CONFIG_PATH}': {e}")
        if not silent:
            try:
                if hasattr(self, "winfo_exists") and self.winfo_exists():
                    self.show_toast(f"Failed to save preferences: {e}", is_error=True)
            except (legacy.tk.TclError, Exception):
                pass
        return False
    finally:
        if tmp_path is not None:
            self._cleanup_config_tmp_file(tmp_path)


def get_cdn_folder(self) -> Optional[legacy.Path]:
    """Return story_workflow.cdn_root, reading fresh disk config when available."""
    workflow = getattr(self, "_story_workflow_config", None)
    raw_cdn = workflow.get("cdn_root") if isinstance(workflow, dict) else ""
    if legacy.CONFIG_PATH.is_file():
        try:
            disk = legacy.json.loads(legacy.CONFIG_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(disk, dict) and isinstance(disk.get("story_workflow"), dict):
                self._story_workflow_config = dict(disk["story_workflow"])
                raw_cdn = disk["story_workflow"].get("cdn_root", "")
        except (OSError, UnicodeError, legacy.json.JSONDecodeError):
            pass
    if isinstance(raw_cdn, str) and raw_cdn.strip():
        return legacy.Path(raw_cdn.strip())
    return None


def set_cdn_folder(self, folder: Optional[Union[str, legacy.Path]]) -> Tuple[bool, str]:
    """Validate and atomically merge story_workflow.cdn_root into misora_config.json."""
    res = legacy.validate_cdn_folder(folder)
    if not res.ok:
        return False, res.error
    val = str(res.path) if res.path is not None else None
    ok = self._save_user_prefs(silent=True, story_workflow_updates={"cdn_root": val})
    if not ok:
        return False, "Failed to save CDN folder to misora_config.json."
    return True, res.status or "CDN folder cleared."


def _maybe_open_first_run_wizard(self) -> bool:
    """Open the First-Run Setup Wizard safely once startup reveal finishes."""
    if (
        not getattr(self, "_allow_first_run_wizard", False)
        or not getattr(self, "_first_run_wizard_needed", False)
        or getattr(self, "_destroyed", False)
        or getattr(self, "_caller_withdrew", False)
        or getattr(self, "_test_bypass_dialogs", False)
    ):
        return False
    if not self.winfo_exists():
        return False
    try:
        if self.grab_current() is not None:
            return False
    except Exception:
        pass
    self._first_run_wizard_needed = False
    self.on_open_setup_wizard(first_run=True, from_options=False)
    return True


def on_open_setup_wizard(
    self,
    *,
    first_run: bool = False,
    from_options: bool = False,
) -> Optional[legacy.SetupWizardResult]:
    """Display the 2-step Setup Wizard and apply the returned SetupWizardResult."""
    if getattr(self, "_destroyed", False) or not self.winfo_exists():
        return None
    raw_cfg = dict(getattr(self, "_loaded_raw_config", {}) or {})
    if first_run:
        raw_game = raw_cfg.get("project_folder") or raw_cfg.get("bepinex_project_folder")
        init_game = legacy.Path(raw_game) if isinstance(raw_game, str) and raw_game.strip() else None
    else:
        init_game = getattr(self, "project_folder", None) or getattr(self, "bepinex_project_folder", None)
    init_cdn = self.get_cdn_folder()
    gloss_cfg = self._get_glossary_config()

    dlg = legacy.FirstRunSetupWizard(
        self,
        initial_game_folder=init_game,
        initial_cdn_folder=init_cdn,
        initial_glossary_dir=gloss_cfg.glossary_dir,
        initial_glossary_enabled=gloss_cfg.enabled,
        repo_root=legacy.SCRIPT_DIR,
        raw_config=raw_cfg,
        first_run=first_run,
    )
    self.wait_window(dlg)
    res = getattr(dlg, "result", None)
    self._apply_setup_wizard_result(res, from_options=from_options)
    return res


def _apply_setup_wizard_result(
    self,
    res: Optional[legacy.SetupWizardResult],
    *,
    from_options: bool = False,
) -> bool:
    """Persist core folder selections returned by FirstRunSetupWizard."""
    self._setup_wizard_completed = True
    self._first_run_wizard_needed = False
    if res is None or res.action == "skip":
        self._save_user_prefs(silent=True)
        return False

    if res.game_folder is not None:
        self._set_project_folder(res.game_folder)
    else:
        self.project_folder = None
        self.bepinex_project_folder = None
        self.xuat_search_roots = []
        if getattr(self, "_ui_ready", False) and hasattr(self, "_refresh_xuat_index_async"):
            self._refresh_xuat_index_async(show_progress=False)

    if vars(self).get("_folder_path_scope") == "project":
        self._sync_scope_widgets()

    gloss_dir = str(res.glossary_dir or "").strip()
    gloss_cand = legacy.GlossaryConfig(
        enabled=bool(res.glossary_enabled and gloss_dir),
        glossary_dir=gloss_dir,
    )
    if gloss_cand != self._get_glossary_config():
        self._commit_glossary_config(gloss_cand, parent=self)

    cdn_val = str(res.cdn_folder) if res.cdn_folder is not None else None
    ok = self._save_user_prefs(
        silent=True,
        story_workflow_updates={"cdn_root": cdn_val},
    )
    self._loaded_raw_config["setup_wizard_completed"] = True
    self._loaded_raw_config["project_folder"] = str(res.game_folder) if res.game_folder else ""

    modal = getattr(self, "_options_modal", None)
    if modal is not None and getattr(modal, "window", None) is not None:
        try:
            if modal.window.winfo_exists():
                for sync_name in ("_sync_cdn_folder_row", "_sync_inject_dest_row", "refresh_glossary_status"):
                    fn = getattr(modal, sync_name, None)
                    if callable(fn):
                        fn()
        except Exception:
            pass

    if ok and hasattr(self, "show_toast"):
        self.show_toast("Setup complete — core folders saved.")
    if res.action == "more_settings" and not from_options and hasattr(self, "_open_options_dialog"):
        self._open_options_dialog("appearance")
    return ok


def _detect_environment(self) -> None:
    """Auto-detect Priconne mod/translation project roots (BepInEx, MelonLoader, XUAT) and Notepad++."""
    candidates = [
        legacy.Path(r"C:\[Gacha]\PriconneRe-TL\src\BepInEx\Translation\en"),
        legacy.Path(r"C:\[Gacha]\PriconneRe-TL\src\BepInEx"),
    ]
    active_proj = getattr(self, "project_folder", None) or getattr(self, "bepinex_project_folder", None)
    if active_proj and active_proj.exists():
        candidates.insert(0, active_proj)

    found_proj = None
    for c in candidates:
        if c.exists():
            found_proj = c
            break

    # If user has not explicitly configured project_folder, adopt the detected mod root
    if not getattr(self, "project_folder", None) and found_proj:
        self._set_project_folder(found_proj)
    elif getattr(self, "project_folder", None):
        self._set_project_folder(self.project_folder)

    # Auto-detect Notepad++ if not already set
    if not self.notepadpp_path or not legacy.Path(self.notepadpp_path).exists():
        for npp_dir in (legacy.os.environ.get("ProgramFiles", r"C:\Program Files"), legacy.os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
            candidate = legacy.Path(npp_dir) / "Notepad++" / "notepad++.exe"
            if candidate.is_file():
                self.notepadpp_path = candidate
                break


def _on_debug_settings_changed(self) -> None:
    cats = {cat: (True if cat == legacy.ALWAYS_ON_CATEGORY else bool(var.get())) for cat, var in self.var_log_categories.items()}
    self.logger.configure(
        level_name=self.var_log_level.get(),
        log_to_file=bool(self.var_log_to_file.get()),
        categories=cats,
    )
    self._save_user_prefs(silent=True)
    self.logger.info(
        "UI / Theme / Config",
        f"Debug settings updated (level={self.var_log_level.get()}, log_to_file={self.var_log_to_file.get()})",
    )


def _on_clear_debug_log_file(self) -> None:
    if self.logger.clear_log_file():
        self.logger.info("UI / Theme / Config", f"Cleared debug log file: {legacy.DEBUG_LOG_PATH}")
        self.show_toast("✓ Cleared debug log file")


def _get_monitor_work_area(self, x: int, y: int) -> Tuple[int, int, int, int]:
    """Return (work_left, work_top, work_right, work_bottom) for the monitor containing (x, y) (MAP-044)."""
    try:
        return legacy._get_work_area(int(x), int(y), fallback_widget=self)
    except Exception:
        try:
            sw = int(self.winfo_screenwidth() or 1920)
            sh = int(self.winfo_screenheight() or 1080)
        except Exception:
            sw, sh = 1920, 1080
        return (0, 0, sw, sh)


def _clear_card_registry(self) -> None:
    """Destroy/prune stale card refs and reset virtualized pool bindings (S4 / S10)."""
    for _b_idx, card_info in list(self._card_widgets.items()):
        card = card_info.get("card")
        try:
            if card is not None and card.winfo_exists():
                card.destroy()
        except Exception:
            pass
    self._card_widgets.clear()
    if hasattr(self, "_as_visible_cards"):
        self._as_visible_cards.clear()
    self._as_highlighted_idx = None
    if hasattr(self, "_as_slots"):
        self._as_slots.clear()
    if hasattr(self, "_as_slot_offsets"):
        self._as_slot_offsets.clear()
    if hasattr(self, "_as_slot_heights"):
        self._as_slot_heights.clear()
    self._as_total_height = 0
    self._as_scroll_y = 0.0
    for card in getattr(self, "_as_card_pool", []):
        card.bound_box_idx = None
        card.bound_box_uid = None
        try:
            if card.win_id is not None and hasattr(self, "cont_canvas") and self.cont_canvas.winfo_exists():
                self.cont_canvas.itemconfigure(card.win_id, state="hidden")
            if card.txt_body.winfo_exists():
                card.txt_body.config(state="normal")
                card.txt_body.delete("1.0", legacy.tk.END)
                card.txt_body.config(state="disabled")
        except Exception:
            pass
    box0 = getattr(self, "_as_box0_card", None)
    if box0 is not None:
        try:
            if box0.win_id is not None and hasattr(self, "cont_canvas") and self.cont_canvas.winfo_exists():
                self.cont_canvas.itemconfigure(box0.win_id, state="hidden")
            if box0.txt_summary.winfo_exists():
                box0.txt_summary.config(state="normal")
                box0.txt_summary.delete("1.0", legacy.tk.END)
                box0.txt_summary.config(state="disabled")
        except Exception:
            pass
    self._qe_session = None


def _build_window_title(self) -> str:
    """Build dynamic window title with dirty * prefix, filename, <=65-char Box 0 metadata (Q-12), and right-aligned version (WISH-11)."""
    app_suffix = f"Misora: Story Editor v{legacy.__version__}"
    if not self.current_file_path:
        return app_suffix
    dirty_marker = "*" if self.is_dirty else ""
    file_name = self.current_file_path.name
    parts = [f"{dirty_marker}{file_name}"]
    doc = getattr(self, "current_doc", None)
    if doc and callable(getattr(doc, "get_metadata", None)):
        try:
            meta = doc.get_metadata() or {}
        except Exception:
            meta = {}
        ep_title = " ".join(str(meta.get("title", "") or "").split())
        ep_sub = " ".join(str(meta.get("subtitle", "") or "").split())
        if ep_title or ep_sub:
            if ep_title and ep_sub:
                meta_str = f"{ep_title} ({ep_sub})"
            elif ep_title:
                meta_str = ep_title
            else:
                meta_str = ep_sub
            if len(meta_str) > 65:
                meta_str = meta_str[:64] + "…"
            parts.append(meta_str)
    parts.append(app_suffix)
    return " — ".join(parts)


def _refresh_opened_files_list(self) -> None:
    """Re-render the list of cached opened files in the Opened Files dock tab."""
    if not hasattr(self, "txt_opened_files"):
        return
    self.txt_opened_files.config(state="normal")
    self.txt_opened_files.delete("1.0", legacy.tk.END)
    self._opened_files_line_map: Dict[int, legacy.Path] = {}

    count = len(self.open_documents)
    self.lbl_files_title.config(text=f"Opened Files ({count})")

    active_line: Optional[int] = None
    cur_key = self._norm_meta_path_key(self.current_file_path) if self.current_file_path else ""
    for idx, (fpath, info) in enumerate(self.open_documents.items(), start=1):
        line_no = idx
        self._opened_files_line_map[line_no] = fpath
        is_active = bool(cur_key and self._norm_meta_path_key(fpath) == cur_key)
        if is_active:
            active_line = line_no
        is_dirty = bool(info.get("dirty", False))

        prefix = "● " if is_active else "  "
        dirty_mark = "* " if is_dirty else "  "
        tag_name = "file_active" if is_active else ("file_dirty" if is_dirty else "file_normal")

        self.txt_opened_files.insert(legacy.tk.END, prefix, ("file_close",))
        self.txt_opened_files.insert(legacy.tk.END, dirty_mark, ("file_dirty" if is_dirty else "file_dim",))
        self.txt_opened_files.insert(legacy.tk.END, fpath.name, (tag_name,))

        boxes = info.get("boxes_count", 0)
        detail = f" ({boxes} boxes)" if boxes else f" ({fpath.suffix})"
        if info.get("subtitle"):
            detail = f"  [SUB · {len(info['subtitle'].doc.rows)} cues]"
        self.txt_opened_files.insert(legacy.tk.END, detail, ("file_dim",))
        self.txt_opened_files.insert(legacy.tk.END, "  [×]\n", ("file_close",))

    self.txt_opened_files.config(state="disabled")
    if active_line is not None:
        try:
            self.txt_opened_files.see(f"{active_line}.0")
        except legacy.tk.TclError:
            pass


def _on_opened_files_click(self, event: legacy.tk.Event) -> str:
    """Clicking an opened file switches to it; clicking [×] closes it."""
    try:
        self.txt_opened_files.focus_set()
    except legacy.tk.TclError:
        pass
    idx_str = self.txt_opened_files.index(f"@{event.x},{event.y}")
    line_no = int(idx_str.split(".")[0])
    col_no = int(idx_str.split(".")[1])
    fpath = getattr(self, "_opened_files_line_map", {}).get(line_no)
    if not fpath:
        return "break"

    line_text = self.txt_opened_files.get(f"{line_no}.0", f"{line_no}.end")
    if "[×]" in line_text and col_no >= line_text.rfind("[×]"):
        self.close_file(fpath)
    else:
        if fpath != self.current_file_path:
            self.open_file(fpath)
    return "break"


def _on_opened_files_step(self, delta: int) -> str:
    """Navigate opened files via Up/Down/Home/End while keeping focus on the list (WISH-05)."""
    line_map = getattr(self, "_opened_files_line_map", None) or {}
    entries = sorted(line_map.items(), key=lambda kv: kv[0])
    if not entries and getattr(self, "open_documents", None):
        entries = list(enumerate(self.open_documents.keys(), start=1))
    if not entries:
        return "break"

    cur_key = self._norm_meta_path_key(self.current_file_path) if self.current_file_path else ""
    cur_idx: Optional[int] = None
    if cur_key:
        for idx, (_line_no, fpath) in enumerate(entries):
            if self._norm_meta_path_key(fpath) == cur_key:
                cur_idx = idx
                break

    if cur_idx is None:
        target_idx = len(entries) - 1 if delta < 0 else 0
    else:
        target_idx = max(0, min(len(entries) - 1, cur_idx + delta))

    target_line, target_path = entries[target_idx]
    if self._norm_meta_path_key(target_path) != cur_key:
        self.open_file(target_path)

    if hasattr(self, "txt_opened_files") and self.txt_opened_files.winfo_exists():
        refreshed = getattr(self, "_opened_files_line_map", {}) or {}
        tgt_key = self._norm_meta_path_key(target_path)
        scroll_line = next(
            (ln for ln, fp in refreshed.items() if self._norm_meta_path_key(fp) == tgt_key),
            target_line,
        )
        try:
            self.txt_opened_files.see(f"{scroll_line}.0")
            self.txt_opened_files.focus_set()
        except legacy.tk.TclError:
            pass
    return "break"


def _on_opened_files_activate(self, _event: Optional[legacy.tk.Event] = None) -> str:
    """Transfer keyboard focus from Opened Files into the active mapped editor widget (WISH-05 / AUD-04)."""
    def _focusable(w: Any) -> bool:
        if w is None:
            return False
        try:
            return bool(w.winfo_exists() and w.winfo_ismapped())
        except legacy.tk.TclError:
            return False

    candidates: List[Any] = []
    if vars(self).get("subtitle_session"):
        sub_ws = vars(self).get("_subtitle_workspace")
        candidates.append(getattr(sub_ws, "text", None) if sub_ws is not None else None)
    elif getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
        canvas = getattr(self, "cont_canvas", None)
        if _focusable(canvas):
            if getattr(self, "is_box0_active", False):
                box0_card = getattr(self, "_as_box0_card", None)
                if not _focusable(getattr(box0_card, "txt_summary", None)) and hasattr(self, "_focus_continuous_box"):
                    try:
                        self._focus_continuous_box(-1)
                    except Exception:
                        pass
                    box0_card = getattr(self, "_as_box0_card", None)
                candidates.append(getattr(box0_card, "txt_summary", None))
            else:
                vis = getattr(self, "_as_visible_cards", {}) or {}
                cur_idx = getattr(self, "current_box_idx", 0)
                card = vis.get(cur_idx)
                if not _focusable(getattr(card, "txt_body", None)) and hasattr(self, "_focus_continuous_box"):
                    try:
                        self._focus_continuous_box(cur_idx)
                    except Exception:
                        pass
                    vis = getattr(self, "_as_visible_cards", {}) or {}
                    card = vis.get(cur_idx)
                candidates.append(getattr(card, "txt_body", None))
            candidates.append(canvas)
        else:
            candidates.append(getattr(self, "txt_continuous", None))
    elif getattr(self, "is_box0_active", False):
        candidates.append(getattr(self, "txt_box0_summary", None))
        candidates.append(getattr(self, "entry_box0_title", None))
    else:
        candidates.append(getattr(self, "txt_dialogue", None))

    for target in candidates:
        if _focusable(target):
            try:
                target.focus_set()
                break
            except legacy.tk.TclError:
                continue
    return "break"


def _prune_document_caches(
    self,
    file_path: Optional[Union[str, legacy.Path]],
    doc: Optional[Any],
    extra_uids: Optional[Iterable[Any]] = None,
) -> None:
    """Prune all document-scoped MTL & XUAT JP caches for a closed or reloaded document (BUG-03 / BONUS-01)."""
    fp_str = str(legacy.Path(file_path).resolve()) if file_path else ""
    doc_id = id(doc) if doc is not None else None
    meta_key = self._norm_meta_path_key(file_path) if file_path else ""
    if meta_key and hasattr(self, "_original_metadata_by_path"):
        self._original_metadata_by_path.pop(meta_key, None)

    doc_uids: Set[Any] = set()
    if doc is not None and getattr(doc, "boxes", None):
        for b in doc.boxes:
            u = legacy._get_box_uid(b)
            if u is not None:
                doc_uids.add(u)
    if extra_uids is not None:
        for u in extra_uids:
            if u is not None:
                doc_uids.add(u)

    # Exclude any UIDs still referenced by other open documents
    other_uids: Set[Any] = set()
    for open_p, open_entry in getattr(self, "open_documents", {}).items():
        if fp_str and str(legacy.Path(open_p).resolve()) == fp_str:
            continue
        if not isinstance(open_entry, dict):
            continue
        other_doc = open_entry.get("doc")
        if other_doc is doc:
            continue
        if other_doc is not None and getattr(other_doc, "boxes", None):
            for ob in other_doc.boxes:
                ou = legacy._get_box_uid(ob)
                if ou is not None:
                    other_uids.add(ou)
        other_jp = open_entry.get("original_jp_by_uid")
        if isinstance(other_jp, dict):
            other_uids.update(other_jp.keys())
    uids_to_prune = doc_uids - other_uids

    def _matches_ctx(k: Any) -> bool:
        if not isinstance(k, tuple) or len(k) < 2:
            return False
        if fp_str and k[0] == fp_str:
            return True
        if doc_id is not None and k[1] == doc_id:
            return True
        return False

    for attr in ("_mtl_all_results", "_mtl_all_statuses", "_mtl_all_errors", "_mtl_all_provenance", "_xuat_choices", "_mtl_drafts", "_mtl_pending_results"):
        mapping = getattr(self, attr, None)
        if isinstance(mapping, dict):
            for k in [key for key in mapping if _matches_ctx(key)]:
                mapping.pop(k, None)

    req_seqs = getattr(self, "_mtl_all_req_seqs", None)
    if isinstance(req_seqs, dict) and uids_to_prune:
        for k in [key for key in req_seqs if isinstance(key, tuple) and key and key[0] in uids_to_prune]:
            req_seqs.pop(k, None)

    latest_seq_map = getattr(self, "_latest_applied_mtl_seq", None)
    if isinstance(latest_seq_map, dict) and uids_to_prune:
        for u in uids_to_prune:
            latest_seq_map.pop(u, None)

    last_ctx = getattr(self, "_mtl_all_last_ctx", None)
    if last_ctx is not None and _matches_ctx(last_ctx):
        self._mtl_all_last_ctx = None

    is_active_match = (
        (fp_str and str(getattr(self, "current_file_path", "") or "") == fp_str)
        or (doc is not None and getattr(self, "current_doc", None) is doc)
    )
    if is_active_match:
        self._mtl_all_selected_uid = None
        self._mtl_all_block_ranges = []
        self._mtl_all_last_ctx = None
        self._mtl_drawer_active_context = None
        if hasattr(self, "_mtl_drawer_latest_seq") and isinstance(self._mtl_drawer_latest_seq, dict):
            self._mtl_drawer_latest_seq.clear()

    if hasattr(self, "sync_manager") and self.sync_manager is not None and uids_to_prune:
        if hasattr(self.sync_manager, "unregister_jp_keys"):
            self.sync_manager.unregister_jp_keys(uids_to_prune)

    if file_path:
        self._invalidate_doc_glossary_by_path(file_path, reassign_active=False)


def _reset_editor_to_empty_state(self) -> None:
    """Reset active editor state cleanly when no open tab can be activated (MAP-014/039)."""
    self._current_project_path = None
    self._workspace_baseline = None
    self._active_doc_lifetime_id = ""
    self._clear_widget_owners()
    self._qe_session = None
    self._qe_stale = True
    if vars(self).get("_subtitle_workspace"):
        self._subtitle_workspace.hide()
    self.subtitle_session = None
    self.current_file_path = None
    self.current_doc = None
    self._adv_projection = None
    self.current_unity_env = None
    self.current_text_obj = None
    self.is_bundle_file = False
    self.is_dirty = False
    self._plain_text_content = ""
    self._locked_boxes = set()
    self._locked_box_uids = set()
    self._modified_boxes = set()
    self._modified_box_uids = set()
    self._original_box_texts = {}
    self._original_jp_by_uid = {}
    if hasattr(self, "_selected_boxes") and isinstance(self._selected_boxes, set):
        self._selected_boxes.clear()
    self._reset_as_selection_anchor()
    if hasattr(self, "_clear_hidden_box0_widgets"):
        self._clear_hidden_box0_widgets()
    if hasattr(self, "_reset_speaker_pin"):
        self._reset_speaker_pin(notify=False)
    self._as_highlighted_idx = None
    if hasattr(self, "_clear_card_registry"):
        self._clear_card_registry()  # S4: prune stale card refs before view reset
    if hasattr(self, "undo_journal") and hasattr(self.undo_journal, "set_active_file"):
        self.undo_journal.set_active_file("")
    self._update_views()
    self._sync_edit_menu_states()
    try:
        self.title(self._build_window_title())
    except Exception:
        pass
    if getattr(self, "lbl_status", None) is not None:
        try:
            self.lbl_status.config(text="Ready. No files open.")
        except legacy.tk.TclError:
            pass


def _confirm_document_close(self, key, is_active):
    info = self.open_documents.get(key)
    if not ((is_active and self.is_dirty) or (info and info.get("dirty"))):
        return True
    answer = legacy.messagebox.askyesnocancel(
        "Unsaved Changes", f"'{key.name}' has unsaved changes.\nSave before closing?", parent=self
    )
    return answer is False or (answer is True and self._save_document_entry(key))


def close_file(self, file_path: legacy.Path, *, prepared=False) -> bool:
    """Close an opened file from in-memory cache, prompting if dirty (S3).

    Returns True if the file was closed, False if close was cancelled or aborted.
    """
    file_path = legacy.Path(file_path).resolve()
    matched_k = self._find_open_doc_key(file_path) if hasattr(self, "_find_open_doc_key") else None
    doc_key = matched_k if matched_k is not None else file_path
    is_active = bool(
        self.current_file_path
        and self._norm_meta_path_key(file_path) == self._norm_meta_path_key(self.current_file_path)
    )
    if not prepared:
        if is_active and not self._flush_active_widget():
            return False
        if not _confirm_document_close(self, doc_key, is_active):
            return False
        if doc_key in self.open_documents and len(self.open_documents) == 1:
            if not _confirm_workspace_close(self):
                return False

    if is_active:
        self._as_highlighted_idx = None
    if is_active and hasattr(self, "_cancel_mtl_box_requests"):
        self._cancel_mtl_box_requests()
    if is_active and hasattr(self, "_cancel_mtl_all_batch"):
        self._cancel_mtl_all_batch()

    closed_env = None
    closed_doc = None
    closed_jp_uids: Iterable[Any] = ()
    if doc_key in self.open_documents:
        entry_dict = self.open_documents[doc_key] if isinstance(self.open_documents[doc_key], dict) else {}
        self._invalidate_glossary_lifetime(entry_dict.get("glossary_lifetime_id"))
        closed_env = entry_dict.get("env")
        closed_doc = entry_dict.get("doc")
        orig_jp = entry_dict.get("original_jp_by_uid")
        if isinstance(orig_jp, dict):
            closed_jp_uids = list(orig_jp.keys())
        del self.open_documents[doc_key]
        self.undo_journal.prune_file(str(doc_key))
        if closed_env is not None:
            legacy.dispose_unity_env(closed_env)
            if is_active and entry_dict.get("subtitle") and self.current_unity_env is closed_env:
                self.current_unity_env = self.current_text_obj = None

    if is_active and closed_doc is None:
        closed_doc = getattr(self, "current_doc", None)
    if is_active:
        closed_jp_uids = set(closed_jp_uids) | set(getattr(self, "_original_jp_by_uid", {}).keys())
    self._prune_document_caches(doc_key, closed_doc, extra_uids=closed_jp_uids)

    self._saved_state_checkpoints.pop(str(file_path), None)
    self._saved_state_checkpoints.pop(str(doc_key), None)
    vars(self).get("_adv_baselines", {}).pop(str(legacy.Path(file_path).resolve()), None)
    vars(self).get("_adv_saved_sources", {}).pop(str(legacy.Path(file_path).resolve()), None)
    vars(self).get("_adv_saved_effective", {}).pop(str(legacy.Path(file_path).resolve()), None)

    if is_active:
        if self.current_unity_env is not None and (self.current_unity_env is closed_env or not self.open_documents):
            legacy.dispose_unity_env(self.current_unity_env)
            self.current_unity_env = None
            self.current_text_obj = None
        if self.open_documents:
            switched = False
            for candidate_file in list(self.open_documents.keys()):
                if self.open_file(candidate_file):
                    switched = True
                    break
                if getattr(self, "logger", None):
                    self.logger.warning(
                        "File I/O",
                        f"Could not activate remaining open tab '{candidate_file}' after closing '{file_path.name}'",
                    )
            if not switched:
                self._reset_editor_to_empty_state()
        else:
            self._reset_editor_to_empty_state()

    self._refresh_opened_files_list()
    return True


def close_others(self, keep_path: legacy.Path) -> None:
    """Close all opened files except keep_path."""
    keep_path = legacy.Path(keep_path).resolve()
    to_close = [p for p in list(self.open_documents.keys()) if p != keep_path]
    if to_close and len(to_close) == len(self.open_documents):
        return close_all_files(self)
    for p in to_close:
        if not self.close_file(p):
            break


def close_all_unmodified(self) -> None:
    """Close all opened files that do not have unsaved changes."""
    to_close = []
    for p, info in list(self.open_documents.items()):
        is_dirty = (p == self.current_file_path and self.is_dirty) or info.get("dirty", False)
        if not is_dirty:
            to_close.append(p)
    if to_close and len(to_close) == len(self.open_documents):
        return close_all_files(self)
    for p in to_close:
        if not self.close_file(p):
            break


def close_all_files(self) -> None:
    """Close all opened files, prompting on any unsaved changes."""
    paths = list(self.open_documents)
    if not paths or not self._flush_active_widget():
        return
    for path in paths:
        if not _confirm_document_close(self, path, path == self.current_file_path):
            return
    if not _confirm_workspace_close(self):
        return
    # Keep the active editor until last. Cancel above leaves every tab intact.
    for path in sorted(paths, key=lambda p: p == self.current_file_path):
        close_file(self, path, prepared=True)


def _close_all_documents_without_prompt(self) -> None:
    """Close all open documents cleanly without prompting (used after ProjectDiffDialog confirmation)."""
    if hasattr(self, "_cancel_mtl_box_requests"):
        self._cancel_mtl_box_requests()
    if hasattr(self, "_cancel_mtl_all_batch"):
        self._cancel_mtl_all_batch()
    for p, info in list(self.open_documents.items()):
        if isinstance(info, dict):
            self._invalidate_glossary_lifetime(info.get("glossary_lifetime_id"))
        env = info.get("env") if isinstance(info, dict) else None
        doc = info.get("doc") if isinstance(info, dict) else None
        jp_uids = list(info.get("original_jp_by_uid", {}).keys()) if isinstance(info, dict) and isinstance(info.get("original_jp_by_uid"), dict) else ()
        if hasattr(self, "_prune_document_caches"):
            self._prune_document_caches(p, doc, extra_uids=jp_uids)
        if env is not None:
            legacy.dispose_unity_env(env)
        if hasattr(self, "undo_journal"):
            self.undo_journal.prune_file(str(p))
        if hasattr(self, "_saved_state_checkpoints"):
            self._saved_state_checkpoints.pop(str(p), None)
            vars(self).get("_adv_baselines", {}).pop(str(legacy.Path(p).resolve()), None)
            vars(self).get("_adv_saved_sources", {}).pop(str(legacy.Path(p).resolve()), None)
            vars(self).get("_adv_saved_effective", {}).pop(str(legacy.Path(p).resolve()), None)
    if hasattr(self, "_prune_document_caches") and (self.current_file_path or self.current_doc):
        self._prune_document_caches(
            self.current_file_path,
            self.current_doc,
            extra_uids=getattr(self, "_original_jp_by_uid", {}).keys(),
        )
    self.open_documents.clear()
    if self.current_unity_env is not None and not vars(self).get("subtitle_session"):
        legacy.dispose_unity_env(self.current_unity_env)
    self._current_project_path = None
    self._workspace_baseline = None
    self._active_doc_lifetime_id = ""
    self._clear_widget_owners()
    self._qe_session = None
    self._qe_stale = True
    if vars(self).get("_subtitle_workspace"):
        self._subtitle_workspace.hide()
    self.subtitle_session = None
    self.current_file_path = None
    self.current_doc = None
    self._adv_projection = None
    self.current_unity_env = None
    self.current_text_obj = None
    self.is_bundle_file = False
    self.is_dirty = False
    self._plain_text_content = ""
    self._locked_boxes = set()
    self._locked_box_uids = set()
    self._modified_boxes = set()
    self._modified_box_uids = set()
    self._original_box_texts = {}
    self._original_jp_by_uid = {}
    self._original_metadata_by_path = {}
    self._clear_card_registry()
    if hasattr(self, "undo_journal") and hasattr(self.undo_journal, "set_active_file"):
        self.undo_journal.set_active_file("")
