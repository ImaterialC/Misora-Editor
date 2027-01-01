"""Single-window Options & Settings surface for PA-02b."""

from __future__ import annotations

import copy
import threading
import tkinter as tk
from tkinter import ttk
from typing import Any, Optional

from assets.icon import apply_window_icon
from core.font_manager import PRESET_GLOBAL
from core.mecab import MecabConfig
from core.mtl_engine import DEFAULT_LLM_PROMPT, MTLConfig
from ui.legacy_seam import resolve_legacy_callable, resolve_legacy_symbol
from ui.theme_utils import THEME_PRESETS, _ensure_wcag_fg, best_contrast_fg
from ui.widgets import create_tooltip

from .options_tabs import ai_log_tab, appearance_tab, mecab_glossary_tab, mtl_xuat_tab, paths_tab
from .options_tabs.ai_log_tab import _QUICK_LAUNCH_ICON_KEYS
from .options_tabs.appearance_tab import APPEARANCE_COLOR_LABELS, APPEARANCE_COLORS
from .options_tabs.mecab_glossary_tab import (
    _committed_glossary_config,
    _committed_mecab_config,
    _run_mecab_test_worker,
)
from .options_tabs.mtl_xuat_tab import (
    _MTL_ENGINE_TO_TAB,
    _MTL_TAB_SPECS,
    _MTL_TAB_TO_ENGINE,
    _run_mtl_atlas_detect_worker,
    _run_mtl_test_worker,
    _safe_opt_get,
)


CATEGORIES = (
    ("appearance", "Appearance & Customize"),
    ("paths", "Paths & Folders"),
    ("mtl", "MTL & XUAT Settings"),
    ("ai_quick_launch", "AI Quick Launch"),
    ("debug", "Log"),
)


def _default_prefs() -> dict[str, Any]:
    theme = dict(THEME_PRESETS.get("Misora Purple & White", {}))
    return {
        "dialogue_font_family": PRESET_GLOBAL,
        "dialogue_font_size": 11,
        "raw_font_size": 9,
        "ui_font_size": 9,
        "theme": theme,
    }


class OptionsSettingsModal:
    """Own one Toplevel and its variables/traces; close() severs every app reference."""

    def __init__(
        self,
        app: Any,
        category: str = "appearance",
        theme_presets: Optional[dict[str, Any]] = None,
    ) -> None:
        self.app: Optional[Any] = app
        self.theme_presets = dict(
            theme_presets or resolve_legacy_symbol("THEME_PRESETS", THEME_PRESETS)
        )
        self.window: Optional[tk.Toplevel] = tk.Toplevel(app)
        self.window.title("Options & Settings")
        try:
            resolve_legacy_callable("apply_window_icon", apply_window_icon)(self.window)
        except Exception:
            pass
        self.window.transient(app)
        self.window.minsize(760, 520)
        self.window.geometry("900x650")
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self._closing = False
        self._trace_ids: list[tuple[Any, str]] = []
        self._tooltips: list[Any] = []
        self._page: Optional[tk.Frame] = None
        self._pages: dict[str, tk.Frame] = {}
        self._category_buttons: dict[str, ttk.Button] = {}
        self._color_buttons: dict[str, tk.Button] = {}
        self._color_vars: dict[str, tk.StringVar] = {}
        self._appearance_vars: dict[str, Any] = {}
        self._ext_editor_var: Optional[tk.StringVar] = None
        self._ext_editor_entry: Optional[ttk.Entry] = None
        self._ext_editor_browse_btn: Optional[ttk.Button] = None
        self._ext_editor_clear_btn: Optional[ttk.Button] = None
        self._ext_editor_tooltip: Optional[Any] = None
        self._inject_dest_var: Optional[tk.StringVar] = None
        self._inject_dest_entry: Optional[ttk.Entry] = None
        self._inject_dest_auto_btn: Optional[ttk.Button] = None
        self._inject_dest_browse_btn: Optional[ttk.Button] = None
        self._inject_dest_clear_btn: Optional[ttk.Button] = None
        self._inject_dest_tooltip: Optional[Any] = None
        self._paths_scroll_canvas: Optional[tk.Canvas] = None
        self._cdn_folder_var: Optional[tk.StringVar] = None
        self._cdn_folder_entry: Optional[ttk.Entry] = None
        self._cdn_folder_browse_btn: Optional[ttk.Button] = None
        self._cdn_folder_clear_btn: Optional[ttk.Button] = None
        self._cdn_folder_tooltip: Optional[Any] = None
        self._cdn_folder_status_lbl: Optional[tk.Label] = None
        self._story_vars: dict[str, Any] = {}
        self._story_status_lbl: Optional[tk.Label] = None
        self._story_save_btn: Optional[ttk.Button] = None
        self._ql_vars: dict[str, tk.StringVar] = {}
        self._ql_entries: dict[str, ttk.Entry] = {}
        self._ql_target_labels: dict[str, tk.Label] = {}
        self._ql_status_labels: dict[str, tk.Label] = {}
        self._pa03_icon_refs: dict[str, Any] = {}
        self._ql_feedback_label: Optional[tk.Label] = None
        self._ql_save_btn: Optional[ttk.Button] = None
        self._ql_reset_btn: Optional[ttk.Button] = None
        self._mtl_scroll_canvas: Optional[tk.Canvas] = None
        self._active_category: str = ""
        self._mtl_vars: dict[str, Any] = {}
        self._mtl_engine_notebook: Optional[ttk.Notebook] = None
        self._mtl_tab_frames: dict[str, tk.Frame] = {}
        self._mtl_xuat_frame: Optional[ttk.LabelFrame] = None
        self._mtl_save_btn: Optional[ttk.Button] = None
        self._mtl_test_btn: Optional[ttk.Button] = None
        self._mtl_status_label: Optional[tk.Label] = None
        self._mtl_atlas_val_label: Optional[tk.Label] = None
        self._mtl_atlas_detect_btn: Optional[ttk.Button] = None
        self._mtl_btn_clear_custom_dpapi: Optional[ttk.Button] = None
        self._mtl_lbl_custom_dpapi_warn: Optional[tk.Label] = None
        self._mtl_saved_snapshot_cfg: Optional[MTLConfig] = None
        self._mtl_preserved_deepl_dpapi: str = ""
        self._mtl_deepl_unresolved: bool = False
        self._mtl_preserved_llm_dpapi: str = ""
        self._mtl_llm_unresolved: bool = False
        self._mtl_preserved_custom_dpapi: str = ""
        self._mtl_custom_unresolved: bool = False
        self._mtl_custom_token_cleared: bool = False
        self._mtl_llm_system_prompt_draft: str = DEFAULT_LLM_PROMPT
        self._mtl_last_local_url: str = ""
        self._mtl_last_custom_url: str = ""
        self._mtl_last_atlas_ident: str = ""
        self._mtl_suppress_auto_clear: bool = False
        self._mtl_test_seq: int = 0
        self._mtl_test_cancel: Optional[threading.Event] = None
        self._mtl_test_after_id: Optional[str] = None
        self._mtl_test_running: bool = False
        self._mtl_atlas_detect_seq: int = 0
        self._mtl_atlas_detect_after_id: Optional[str] = None
        self._mtl_atlas_detect_running: bool = False
        self._mtl_atlas_validate_after_id: Optional[str] = None
        self._mecab_vars: dict[str, Any] = {}
        self._mecab_hold_token: object = object()
        self._mecab_hold_active: bool = False
        self._mecab_closing_from_app: bool = False
        self._mecab_test_btn: Optional[ttk.Button] = None
        self._mecab_save_btn: Optional[ttk.Button] = None
        self._mecab_trust_cb: Optional[ttk.Checkbutton] = None
        self._mecab_status_label: Optional[tk.Label] = None
        self._mecab_suppress_draft_traces: bool = False
        self._mecab_test_seq: int = 0
        self._mecab_test_cancel: Optional[threading.Event] = None
        self._mecab_test_after_id: Optional[str] = None
        self._mecab_test_running: bool = False
        self._glossary_vars: dict[str, Any] = {}
        self._glossary_status_label: Optional[tk.Label] = None
        self._glossary_save_btn: Optional[ttk.Button] = None
        self._live_preview_started = False
        self._original_prefs = copy.deepcopy(app.prefs)
        self._original_theme = dict(app.theme)
        self._pending_base_theme: Optional[dict[str, Any]] = None
        self._default = resolve_legacy_symbol("DEFAULT_PREFS", _default_prefs())

        root = self.window
        root.configure(bg=app.theme["bg_panel"])
        self.shell = self._role(tk.Frame(root, bg=app.theme["bg_panel"]), "panel")
        self.shell.pack(fill="both", expand=True)
        self.sidebar = self._role(tk.Frame(self.shell, bg=app.theme["bg_panel"], width=210), "panel")
        self.sidebar.pack(side="left", fill="y", padx=(12, 8), pady=12)
        self.sidebar.pack_propagate(False)
        self._role(
            tk.Label(
                self.sidebar, text="OPTIONS & SETTINGS", bg=app.theme["bg_panel"],
                fg=app.theme["fg_text"], font=("Segoe UI", 10, "bold"), anchor="w",
            ),
            "fg_text",
        ).pack(fill="x", padx=8, pady=(4, 12))
        for key, label in CATEGORIES:
            button = ttk.Button(
                self.sidebar,
                text=label,
                style="TButton",
                command=lambda k=key: self.show_category(k),
            )
            button.pack(fill="x", pady=2)
            self._category_buttons[key] = button
        self.content_wrap = self._role(tk.Frame(self.shell, bg=app.theme["bg_panel"]), "panel")
        self.content_wrap.pack(side="left", fill="both", expand=True, padx=(4, 12), pady=12)
        self.show_category(category if category in dict(CATEGORIES) else "appearance")
        from ui.modal_grab import acquire_modal
        if not acquire_modal(self.window, abort=self.close):
            return
        try:
            self.window.focus_force()
        except tk.TclError:
            pass
        # MisoraApp.destroy() also calls close() before its general Toplevel sweep.
        setattr(self.window, "close", self.close)

    @staticmethod
    def _role(widget: Any, role: str) -> Any:
        setattr(widget, "_modal_role", role)
        return widget

    def _refresh_modal_theme(self) -> None:
        app = getattr(self, "app", None)
        window = getattr(self, "window", None)
        if getattr(self, "_closing", False) or app is None or window is None:
            return
        try:
            if not window.winfo_exists():
                return
        except Exception:
            return
        theme = app.theme
        panel_bg = theme["bg_panel"]
        editor_bg = theme["bg_editor"]
        panel_fg = best_contrast_fg(panel_bg, theme["fg_text"], "#ffffff")
        editor_fg = best_contrast_fg(editor_bg, theme["fg_text"], "#ffffff")
        muted_fg = theme["fg_muted"]
        accent_fg = theme["misora_pink"]
        err_fg = _ensure_wcag_fg("#c62828", panel_bg, "#8b0000", "#ff8a9e", min_ratio=4.5)
        ok_fg = _ensure_wcag_fg("#1b5e20", panel_bg, "#14532d", "#6ad18a", min_ratio=4.5)
        try:
            window.configure(bg=panel_bg)
        except Exception:
            pass

        def _walk(widget: tk.Misc) -> None:
            role = getattr(widget, "_modal_role", None)
            try:
                if role == "panel":
                    widget.configure(bg=panel_bg)
                elif role == "fg_text":
                    widget.configure(bg=panel_bg, fg=panel_fg)
                elif role == "fg_muted":
                    widget.configure(bg=panel_bg, fg=muted_fg)
                elif role == "accent":
                    widget.configure(bg=panel_bg, fg=accent_fg)
                elif role == "status_error":
                    widget.configure(bg=panel_bg, fg=err_fg)
                elif role == "status_ok":
                    widget.configure(bg=panel_bg, fg=ok_fg)
                elif role == "preview":
                    widget.configure(bg=editor_bg, fg=editor_fg)
                elif role == "spinbox":
                    widget.configure(
                        bg=editor_bg,
                        fg=editor_fg,
                        insertbackground=accent_fg,
                        buttonbackground=panel_bg,
                        readonlybackground=editor_bg, disabledbackground=panel_bg,
                        disabledforeground=muted_fg, highlightbackground=theme["border"],
                        selectbackground=theme["highlight_bg"], selectforeground=editor_fg,
                    )
            except Exception:
                pass
            for child in widget.winfo_children():
                _walk(child)

        _walk(window)
        self._refresh_quick_launch_icons()

    def _load_pa03_icon(self, target: str, *, is_dark: bool) -> Any:
        return ai_log_tab._load_pa03_icon(self, target, is_dark=is_dark)

    def _refresh_quick_launch_icons(self) -> None:
        return ai_log_tab._refresh_quick_launch_icons(self)

    def _track_tooltip(self, widget: tk.Widget, text: str) -> None:
        try:
            self._tooltips.append(create_tooltip(widget, text, delay_ms=350))
        except Exception:
            pass

    def _track_trace(self, variable: Any, callback: Any) -> None:
        try:
            trace_id = variable.trace_add("write", callback)
            self._trace_ids.append((variable, trace_id))
        except Exception:
            pass

    def focus_adv_editing(self) -> None:
        if not self._closing and self._adv_check:
            self._appearance_canvas.yview_moveto(1)
            self._adv_check.focus_set()

    def _clear_page(self) -> None:
        self._adv_check = self._adv_var = self._appearance_canvas = self._adv_error = None
        # Cancel any in-flight MeCab test and release draft-edit spawn hold when leaving the page.
        self._cancel_mecab_test()
        self._set_mecab_spawn_hold(False)
        cancel_mtl = getattr(self, "_cancel_mtl_background_tasks", None)
        if callable(cancel_mtl):
            cancel_mtl()
        # Category-local variables and callbacks must not outlive their widgets.
        for variable, trace_id in self._trace_ids:
            try:
                variable.trace_remove("write", trace_id)
            except Exception:
                pass
        self._trace_ids.clear()
        for tooltip in self._tooltips:
            try:
                tooltip.on_destroy()
            except Exception:
                pass
            widget = getattr(tooltip, "widget", None)
            try:
                if widget is not None and getattr(widget, "_tooltip", None) is tooltip:
                    delattr(widget, "_tooltip")
            except Exception:
                pass
            for attr in ("widget", "_label", "tip_window"):
                try:
                    setattr(tooltip, attr, None)
                except Exception:
                    pass
        self._tooltips.clear()
        if self._page is not None:
            try:
                self._page.destroy()
            except Exception:
                pass
        self._page = None
        self._appearance_vars.clear()
        self._color_vars.clear()
        self._color_buttons.clear()
        self._ext_editor_var = None
        self._ext_editor_entry = None
        self._ext_editor_browse_btn = None
        self._ext_editor_clear_btn = None
        self._ext_editor_tooltip = None
        self._inject_dest_var = None
        self._inject_dest_entry = None
        self._inject_dest_auto_btn = None
        self._inject_dest_browse_btn = None
        self._inject_dest_clear_btn = None
        self._inject_dest_tooltip = None
        self._paths_scroll_canvas = None
        self._cdn_folder_var = None
        self._cdn_folder_entry = None
        self._cdn_folder_browse_btn = None
        self._cdn_folder_clear_btn = None
        self._cdn_folder_tooltip = None
        self._cdn_folder_status_lbl = None
        _sv = getattr(self, "_story_vars", None)
        if isinstance(_sv, dict):
            _sv.clear()
        self._story_status_lbl = None
        self._story_save_btn = None
        self._ql_vars.clear()
        self._ql_entries.clear()
        self._ql_target_labels.clear()
        self._ql_status_labels.clear()
        self._pa03_icon_refs.clear()
        self._ql_feedback_label = None
        self._ql_save_btn = None
        self._ql_reset_btn = None
        self._mtl_scroll_canvas = None
        reset_mtl = getattr(self, "_reset_mtl_page_refs", None)
        if callable(reset_mtl):
            reset_mtl()
        self._mecab_vars.clear()
        self._mecab_test_btn = None
        self._mecab_save_btn = None
        self._mecab_trust_cb = None
        self._mecab_status_label = None

    def show_category(self, category: str) -> None:
        if self._closing or self.window is None or self.app is None:
            return
        if category not in dict(CATEGORIES):
            category = "appearance"
        if (
            _safe_opt_get(self, "_active_category", "") == category
            and _safe_opt_get(self, "_page", None) is not None
        ):
            return
        if self._live_preview_started:
            self._restore_original_appearance()
            self._live_preview_started = False
        # Keep category-local variables, validation state and unsaved drafts together.
        if self._page is not None:
            self._page.pack_forget()
            if self._active_category == "mtl":
                self._cancel_mecab_test()
                self._cancel_mtl_background_tasks()
                self._set_mecab_spawn_hold(False)
        self._active_category = category
        app = self.app
        theme = app.theme
        for key, button in self._category_buttons.items():
            button.configure(style="Pink.TButton" if key == category else "TButton")
        if category in self._pages:
            self._page = self._pages[category]
            self._page.pack(fill="both", expand=True)
            if category == "mtl":
                self._set_mecab_spawn_hold(not self._mecab_draft_matches_committed())
                self._sync_mtl_action_bar()
            self._refresh_modal_theme()
            return
        self._page = self._role(tk.Frame(self.content_wrap, bg=theme["bg_panel"]), "panel")
        self._pages[category] = self._page
        self._page.pack(fill="both", expand=True)
        if category == "appearance":
            self._build_appearance(self._page)
        elif category == "paths":
            self._build_paths(self._page)
        elif category == "mtl":
            self._build_mtl_xuat(self._page)
        elif category == "ai_quick_launch":
            self._build_ai_quick_launch(self._page)
        else:
            self._build_debug(self._page)
        self._refresh_modal_theme()

    def _section_title(self, parent: tk.Widget, title: str, description: str = "") -> None:
        app = self.app
        if app is None:
            return
        theme = app.theme
        self._role(
            tk.Label(
                parent, text=title, bg=theme["bg_panel"], fg=theme["fg_text"],
                font=("Segoe UI", 13, "bold"), anchor="w",
            ),
            "fg_text",
        ).pack(fill="x", pady=(4, 2))
        if description:
            self._role(
                tk.Label(
                    parent, text=description, bg=theme["bg_panel"], fg=theme["fg_muted"],
                    font=("Segoe UI", 9), anchor="w", justify="left", wraplength=610,
                ),
                "fg_muted",
            ).pack(fill="x", pady=(0, 10))

    def _build_appearance(self, parent: tk.Frame) -> None:
        return appearance_tab._build_appearance(self, parent)

    def _display_font_name(self, family: str) -> str:
        return appearance_tab._display_font_name(self, family)

    def _normalized_font_name(self) -> str:
        return appearance_tab._normalized_font_name(self)

    def _active_preset(self) -> str:
        return appearance_tab._active_preset(self)

    def _apply_preset_to_vars(self) -> None:
        return appearance_tab._apply_preset_to_vars(self)

    def _normalize_color(self, key: str) -> None:
        return appearance_tab._normalize_color(self, key)

    def _active_preset_for_values(self) -> str:
        return appearance_tab._active_preset_for_values(self)

    def _choose_color(self, key: str) -> None:
        return appearance_tab._choose_color(self, key)

    def _sync_swatch(self, key: str) -> None:
        return appearance_tab._sync_swatch(self, key)

    def _on_live_preview_toggled(self) -> None:
        return appearance_tab._on_live_preview_toggled(self)

    def _on_appearance_changed(self, *_args: Any) -> None:
        return appearance_tab._on_appearance_changed(self, *_args)

    def _resolve_preview_font_tuple(self) -> tuple[Any, ...]:
        return appearance_tab._resolve_preview_font_tuple(self)

    def _update_preview_sample(self) -> None:
        return appearance_tab._update_preview_sample(self)

    def _collect_appearance(self) -> tuple[dict[str, Any], dict[str, str]]:
        return appearance_tab._collect_appearance(self)

    def _apply_appearance(self, *, save: bool) -> None:
        return appearance_tab._apply_appearance(self, save=save)

    def _restore_original_appearance(self) -> None:
        return appearance_tab._restore_original_appearance(self)

    def reset_defaults(self) -> None:
        return appearance_tab.reset_defaults(self)

    def apply_and_save(self) -> None:
        app = self.app
        if self._closing or getattr(self, "_adv_saving", False) or self._adv_var is None:
            return
        self._adv_saving = True
        candidate = self._adv_var.get()
        previous_scope = getattr(app, "adv_default_edit_scope", "local")
        try:
            self._apply_appearance(save=False)
            app.adv_default_edit_scope = self._adv_scope.get()
            saved = app._save_user_prefs(silent=True, adv_command_editing_override=candidate)
        except Exception:
            saved = False
        if not saved:
            app.adv_default_edit_scope = previous_scope
            state = "enabled" if getattr(app, "adv_command_editing", False) is True else "locked"
            self._adv_error.configure(text=f"Could not save. Native ADV editing remains {state}.")
            self._adv_saving = False
            self._restore_original_appearance()
            return
        app.adv_command_editing = candidate
        self._live_preview_started = False
        try:
            if getattr(app, "adv_inspector", None):
                app.adv_inspector.cancel_edit()
                app._update_char_overflow_indicator()
            if hasattr(app, "show_toast"):
                app.show_toast("Appearance and ADV settings saved.")
        finally:
            self.close(commit=True)

    def open_fonts_folder(self) -> None:
        return appearance_tab.open_fonts_folder(self)

    def _button_grid(
        self,
        parent: tk.Widget,
        heading: str,
        specs: tuple[tuple[str, Any], ...],
        *,
        columns: int = 2,
        pady_top: int = 10,
    ) -> tk.Frame:
        return paths_tab._button_grid(self, parent, heading, specs, columns=columns, pady_top=pady_top)

    def _build_paths(self, parent: tk.Frame) -> None:
        return paths_tab._build_paths(self, parent)

    def _sync_external_editor_row(self) -> None:
        return paths_tab._sync_external_editor_row(self)

    def _on_browse_external_editor(self) -> None:
        return paths_tab._on_browse_external_editor(self)

    def _on_clear_external_editor(self) -> None:
        return paths_tab._on_clear_external_editor(self)

    def _sync_inject_dest_row(self) -> None:
        return paths_tab._sync_inject_dest_row(self)

    def _on_auto_inject_dest(self) -> None:
        return paths_tab._on_auto_inject_dest(self)

    def _on_browse_inject_dest(self) -> None:
        return paths_tab._on_browse_inject_dest(self)

    def _on_clear_inject_dest(self) -> None:
        return paths_tab._on_clear_inject_dest(self)

    def _sync_cdn_folder_row(self) -> None:
        return paths_tab._sync_cdn_folder_row(self)

    def _on_browse_cdn_folder(self) -> None:
        return paths_tab._on_browse_cdn_folder(self)

    def _on_clear_cdn_folder(self) -> None:
        return paths_tab._on_clear_cdn_folder(self)

    def _sync_story_workflow_section(self) -> None:
        return paths_tab._sync_story_workflow_section(self)

    def _on_save_story_workflow(self) -> None:
        return paths_tab._on_save_story_workflow(self)

    def _on_browse_story_folder(self, key: str, title: str) -> None:
        return paths_tab._on_browse_story_folder(self, key, title)

    def _on_clear_story_folder(self, key: str) -> None:
        return paths_tab._on_clear_story_folder(self, key)

    def _on_run_setup_wizard(self) -> None:
        return paths_tab._on_run_setup_wizard(self)

    def _path_row(self, parent: tk.Widget, label: str, value: Any) -> None:
        return paths_tab._path_row(self, parent, label, value)

    def _bind_scoped_mousewheel(self, canvas: tk.Canvas, root_widget: tk.Widget) -> None:
        """Bind vertical scrolling locally without mutating Combobox/Spinbox values."""
        def _on_wheel(event: tk.Event) -> str:
            try:
                if canvas.winfo_exists():
                    delta = int(-1 * (event.delta / 120)) if getattr(event, "delta", 0) else 0
                    if delta:
                        canvas.yview_scroll(delta, "units")
            except tk.TclError:
                pass
            return "break"

        def _ignore_wheel(_event: tk.Event) -> str:
            return "break"

        def _walk(w: tk.Misc) -> None:
            cls = w.winfo_class()
            if cls in ("TCombobox", "Combobox", "TSpinbox", "Spinbox"):
                w.bind("<MouseWheel>", _ignore_wheel)
            else:
                w.bind("<MouseWheel>", _on_wheel)
            for child in w.winfo_children():
                _walk(child)

        canvas.bind("<MouseWheel>", _on_wheel)
        _walk(root_widget)

    def _cancel_mtl_background_tasks(self) -> None:
        return mtl_xuat_tab._cancel_mtl_background_tasks(self)

    def _reset_mtl_page_refs(self) -> None:
        return mtl_xuat_tab._reset_mtl_page_refs(self)

    def select_mtl_engine(self, engine_name: str) -> None:
        return mtl_xuat_tab.select_mtl_engine(self, engine_name)

    def _current_mtl_tab_engine_id(self) -> str:
        return mtl_xuat_tab._current_mtl_tab_engine_id(self)

    def _build_mtl_xuat(self, parent: tk.Frame) -> None:
        return mtl_xuat_tab._build_mtl_xuat(self, parent)

    def _build_mtl_providers_section(self, body: tk.Frame) -> None:
        return mtl_xuat_tab._build_mtl_providers_section(self, body)

    def _on_mtl_tab_changed(self) -> None:
        return mtl_xuat_tab._on_mtl_tab_changed(self)

    def _on_edit_mtl_llm_prompt(self) -> None:
        return mtl_xuat_tab._on_edit_mtl_llm_prompt(self)

    def _on_mtl_browse_atlas_py(self) -> None:
        return mtl_xuat_tab._on_mtl_browse_atlas_py(self)

    def _on_mtl_browse_atlas_dir(self) -> None:
        return mtl_xuat_tab._on_mtl_browse_atlas_dir(self)

    def _schedule_mtl_atlas_validation(self) -> None:
        return mtl_xuat_tab._schedule_mtl_atlas_validation(self)

    def _normalize_and_validate_mtl_atlas(self, *, apply_norm: bool = True) -> tuple[bool, bool]:
        return mtl_xuat_tab._normalize_and_validate_mtl_atlas(self, apply_norm=apply_norm)

    def _on_mtl_atlas_auto_detect(self) -> None:
        return mtl_xuat_tab._on_mtl_atlas_auto_detect(self)

    def _build_mtl_draft_config(self) -> MTLConfig:
        return mtl_xuat_tab._build_mtl_draft_config(self)

    def _mtl_has_unsaved_edits(self) -> bool:
        return mtl_xuat_tab._mtl_has_unsaved_edits(self)

    def _mtl_tab_test_gate_reason(self, tab_engine_id: str) -> Optional[str]:
        return mtl_xuat_tab._mtl_tab_test_gate_reason(self, tab_engine_id)

    def _set_mtl_status(self, text: str, *, role: str = "fg_muted") -> None:
        return mtl_xuat_tab._set_mtl_status(self, text, role=role)

    def _sync_mtl_action_bar(self) -> None:
        return mtl_xuat_tab._sync_mtl_action_bar(self)

    def _save_mtl_settings(self) -> bool:
        return mtl_xuat_tab._save_mtl_settings(self)

    def _on_mtl_save_or_test(self) -> None:
        return mtl_xuat_tab._on_mtl_save_or_test(self)

    def _build_mecab_section(self, body: tk.Frame) -> None:
        return mecab_glossary_tab._build_mecab_section(self, body)

    def _set_mecab_spawn_hold(self, held: bool, *, refresh_on_release: bool = True) -> None:
        return mecab_glossary_tab._set_mecab_spawn_hold(
            self, held, refresh_on_release=refresh_on_release,
        )

    def _refresh_mecab_surfaces_after_hold_release(self) -> None:
        return mecab_glossary_tab._refresh_mecab_surfaces_after_hold_release(self)

    def _set_mecab_status(self, text: str, *, role: str = "fg_muted") -> None:
        return mecab_glossary_tab._set_mecab_status(self, text, role=role)

    def _build_mecab_candidate_config(self) -> MecabConfig:
        return mecab_glossary_tab._build_mecab_candidate_config(self)

    def _mecab_draft_matches_committed(self) -> bool:
        return mecab_glossary_tab._mecab_draft_matches_committed(self)

    def _sync_mecab_controls_state(self) -> None:
        return mecab_glossary_tab._sync_mecab_controls_state(self)

    def _on_mecab_path_draft_edited(self, *_args: Any) -> None:
        return mecab_glossary_tab._on_mecab_path_draft_edited(self, *_args)

    def _on_mecab_option_draft_changed(self, *_args: Any) -> None:
        return mecab_glossary_tab._on_mecab_option_draft_changed(self, *_args)

    def _on_browse_mecab_exe(self) -> None:
        return mecab_glossary_tab._on_browse_mecab_exe(self)

    def _on_browse_mecab_dic(self) -> None:
        return mecab_glossary_tab._on_browse_mecab_dic(self)

    def _cancel_mecab_test(self) -> None:
        return mecab_glossary_tab._cancel_mecab_test(self)

    def _save_mecab_settings(self) -> bool:
        return mecab_glossary_tab._save_mecab_settings(self)

    def _test_mecab_settings(self) -> None:
        return mecab_glossary_tab._test_mecab_settings(self)

    def _build_glossary_section(self, body: tk.Frame) -> None:
        return mecab_glossary_tab._build_glossary_section(self, body)

    def _on_browse_glossary_dir(self) -> None:
        return mecab_glossary_tab._on_browse_glossary_dir(self)

    def refresh_glossary_status(self) -> None:
        return mecab_glossary_tab.refresh_glossary_status(self)

    def _save_glossary_settings(self) -> bool:
        return mecab_glossary_tab._save_glossary_settings(self)

    def _build_ai_quick_launch(self, parent: tk.Frame) -> None:
        return ai_log_tab._build_ai_quick_launch(self, parent)

    def _set_ql_feedback(self, text: str, *, role: str) -> None:
        return ai_log_tab._set_ql_feedback(self, text, role=role)

    def _validate_quick_launch_row(self, target: str) -> tuple[bool, str, str]:
        return ai_log_tab._validate_quick_launch_row(self, target)

    def _validate_all_quick_launch_rows(
        self,
        *,
        update_feedback: bool = False,
        single_target: Optional[str] = None,
    ) -> tuple[bool, dict[str, str], str]:
        return ai_log_tab._validate_all_quick_launch_rows(
            self, update_feedback=update_feedback, single_target=single_target,
        )

    def _reset_quick_launch_defaults(self) -> None:
        return ai_log_tab._reset_quick_launch_defaults(self)

    def _save_quick_launch_urls(self) -> bool:
        return ai_log_tab._save_quick_launch_urls(self)

    def _build_debug(self, parent: tk.Frame) -> None:
        return ai_log_tab._build_debug(self, parent)

    def _popout_debug_console(self) -> Any:
        return ai_log_tab._popout_debug_console(self)

    def close(self, commit: bool = False, from_app: bool = False) -> None:
        if self._closing:
            return
        self._closing = True
        self._mecab_closing_from_app = bool(from_app)
        app = self.app
        if not commit and self._live_preview_started and app is not None:
            self._restore_original_appearance()
        for variable, trace_id in self._trace_ids:
            try:
                variable.trace_remove("write", trace_id)
            except Exception:
                pass
        self._trace_ids.clear()
        self._clear_page()
        self._pages.clear()
        for tooltip in self._tooltips:
            try:
                tooltip.on_destroy()
            except Exception:
                pass
        self._tooltips.clear()
        window = self.window
        self.window = None
        self.shell = None
        self.sidebar = None
        self.content_wrap = None
        self._category_buttons.clear()
        self._color_buttons.clear()
        self._color_vars.clear()
        self._appearance_vars.clear()
        self._ql_vars.clear()
        self._ql_entries.clear()
        self._ql_target_labels.clear()
        self._ql_status_labels.clear()
        self._pa03_icon_refs.clear()
        self._ql_feedback_label = None
        self._ql_save_btn = None
        self._ql_reset_btn = None
        self._mtl_scroll_canvas = None
        self._paths_scroll_canvas = None
        self._cdn_folder_var = None
        self._cdn_folder_entry = None
        self._cdn_folder_browse_btn = None
        self._cdn_folder_clear_btn = None
        self._cdn_folder_tooltip = None
        self._cdn_folder_status_lbl = None
        _sv = getattr(self, "_story_vars", None)
        if isinstance(_sv, dict):
            _sv.clear()
        self._story_status_lbl = None
        self._story_save_btn = None
        reset_mtl = getattr(self, "_reset_mtl_page_refs", None)
        if callable(reset_mtl):
            reset_mtl()
        self._mecab_vars.clear()
        self._mecab_test_btn = None
        self._mecab_save_btn = None
        self._mecab_trust_cb = None
        self._mecab_status_label = None
        self._glossary_vars.clear()
        self._glossary_status_label = None
        self._glossary_save_btn = None
        self.preview_label = None
        self.app = None
        if app is not None and getattr(app, "_options_modal", None) is self:
            app._options_modal = None
        if window is not None:
            try:
                window.grab_release()
            except Exception:
                pass
            try:
                if window.winfo_exists():
                    window.destroy()
            except Exception:
                pass
