"""Single-window Options & Settings surface for PA-02b."""
from __future__ import annotations

import copy
import os
import queue
import sys
import threading
from pathlib import Path
import tkinter as tk
from tkinter import colorchooser, filedialog, ttk
from typing import Any, Optional

from assets.icon import apply_window_icon, get_icon
from core.ai_prompt_presets import (
    DEFAULT_QUICK_LAUNCH_TARGETS,
    QUICK_LAUNCH_TARGET_ORDER,
    validate_quick_launch_url,
)
from core.font_manager import PRESET_GLOBAL, PRESET_JP
from core.glossary_v4.desktop import GlossaryConfig
from core.inject_workflow import resolve_redirected_resources_dir, validate_inject_destination_dir
from core.setup_wizard import validate_cdn_folder
from core.logger import ALWAYS_ON_CATEGORY, LOG_LEVELS
from core.mecab import (
    BACKEND_LABEL_TO_MODE,
    BACKEND_MODE_LABELS,
    BACKEND_MODES,
    NON_SANDBOX_DISCLOSURE,
    READING_LABEL_TO_TARGET,
    READING_TARGET_LABELS,
    READING_TARGETS,
    RENDER_LABEL_TO_STYLE,
    RENDER_STYLE_LABELS,
    RENDER_STYLES,
    MecabConfig,
    canonical_mecab_identity,
    detect_python_backend,
)
from core.mtl_engine import (
    DEFAULT_LLM_PROMPT,
    MTLConfig,
    MTLEngine,
    MTL_ENGINES,
    _call_with_supported_kwargs,
)
from core.mtl_plugins import OFFLINE_ENGINES, canonical_atlas_identity
from core.mtl_plugins.atlas_supervisor import (
    detect_atlas_candidates,
    normalize_atlas_python_path,
    validate_atlas_draft_inline,
)
from core.mtl_plugins.http_transport import validate_offline_loopback_url
from ui import xuat_cache
from ui.dialogs.mtl import AIPromptSettingsDialog, commit_mtl_config_transaction
from ui.legacy_seam import resolve_legacy_callable, resolve_legacy_symbol
from ui.theme_utils import HEX_COLOR_RE, THEME_PRESETS, _ensure_wcag_fg, best_contrast_fg, wcag_relative_luminance
from ui.widgets import create_tooltip


APPEARANCE_COLORS = ("bg_panel", "bg_editor", "misora_pink", "fg_text")
APPEARANCE_COLOR_LABELS = {
    "bg_panel": "Panel BG",
    "bg_editor": "Editor BG",
    "misora_pink": "Accent",
    "fg_text": "Text",
}
CATEGORIES = (
    ("appearance", "Appearance & Customize"),
    ("paths", "Paths & Folders"),
    ("mtl", "MTL & XUAT Settings"),
    ("ai_quick_launch", "AI Quick Launch"),
    ("debug", "Log"),
)
_QUICK_LAUNCH_ICON_KEYS: dict[str, str] = {
    "ChatGPT": "chatgpt",
    "Gemini": "gemini",
    "Claude": "claude",
    "Qwen": "qwen",
    "Local AI": "local_ai",
}
_MTL_TAB_SPECS: tuple[tuple[str, str], ...] = (
    ("Google", "Google"),
    ("DeepL", "DeepL"),
    ("Local / Sugoi", "Local / Sugoi"),
    ("Custom HTTP", "Custom Offline HTTP"),
    ("ATLAS V14", "ATLAS V14 (32-bit Bridge)"),
    ("LLM / OpenAI", "LLM / OpenAI"),
)
_MTL_ENGINE_TO_TAB: dict[str, str] = {eng_id: label for label, eng_id in _MTL_TAB_SPECS}
_MTL_TAB_TO_ENGINE: dict[str, str] = {label: eng_id for label, eng_id in _MTL_TAB_SPECS}


def _safe_opt_get(obj: Any, attr: str, default: Any = None) -> Any:
    """Read optional instance state without triggering Tk __getattr__ recursion on stubs."""
    if obj is None:
        return default
    if hasattr(obj, "__dict__"):
        return vars(obj).get(attr, default)
    return getattr(obj, attr, default)


def _run_mtl_test_worker(
    cfg_snapshot: MTLConfig,
    xuat_snapshot: Any,
    runtime_ref: Any,
    cancel_event: threading.Event,
    result_queue: "queue.Queue[tuple[int, bool, str]]",
    seq: int,
) -> None:
    """Pure-Python background worker for Options MTL [ Test ]; zero Tk/app references."""
    try:
        eng_cls = resolve_legacy_callable("MTLEngine", MTLEngine)
        engine = _call_with_supported_kwargs(eng_cls, cfg_snapshot, plugin_runtime=runtime_ref)
        ok, msg = _call_with_supported_kwargs(
            engine.test_connection,
            cfg_snapshot,
            xuat_cache=xuat_snapshot,
            cancel_event=cancel_event,
            plugin_runtime=runtime_ref,
        )
    except Exception as exc:
        ok, msg = False, f"Error: {exc}"
    if not cancel_event.is_set():
        try:
            result_queue.put_nowait((seq, bool(ok), str(msg)))
        except Exception:
            pass


def _run_mtl_atlas_detect_worker(
    result_queue: "queue.Queue[tuple[int, list[str], list[str], str]]",
    seq: int,
) -> None:
    """Pure-Python background worker for Options ATLAS Auto-Detect; zero Tk/app references."""
    try:
        py_cands, dir_cands = detect_atlas_candidates()
        err = ""
    except Exception as exc:
        py_cands, dir_cands, err = [], [], str(exc)
    try:
        result_queue.put_nowait((seq, list(py_cands), list(dir_cands), err))
    except Exception:
        pass


def _run_mecab_test_worker(
    runtime_ref: Any,
    cancel_event: threading.Event,
    result_queue: "queue.Queue[tuple[bool, str]]",
) -> None:
    """Pure-Python background worker for Options [ Test ]; captures zero Tk/app references."""
    try:
        ok, msg = runtime_ref.test_configuration(cancel_event=cancel_event)
    except Exception as exc:
        ok, msg = False, str(exc)
    try:
        result_queue.put_nowait((bool(ok), str(msg)))
    except Exception:
        pass


def _committed_mecab_config(app: Any) -> MecabConfig:
    committed = getattr(app, "mecab_config", None) if app is not None else None
    return committed if isinstance(committed, MecabConfig) else MecabConfig()


def _committed_glossary_config(app: Any) -> GlossaryConfig:
    getter = getattr(app, "_get_glossary_config", None)
    if callable(getter):
        return getter()
    committed = getattr(app, "glossary_config", None)
    return committed if isinstance(committed, GlossaryConfig) else GlossaryConfig()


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
        try:
            self.window.grab_set()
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
                    )
            except Exception:
                pass
            for child in widget.winfo_children():
                _walk(child)

        _walk(window)
        self._refresh_quick_launch_icons()

    def _load_pa03_icon(self, target: str, *, is_dark: bool) -> Any:
        icon_key = _QUICK_LAUNCH_ICON_KEYS.get(target)
        if not icon_key:
            return None
        variant = "dark" if is_dark else "light"
        icon_name = f"pa03/{variant}/{icon_key}"
        app = getattr(self, "app", None)
        getter = getattr(app, "get_icon", None) if app is not None else None
        if callable(getter):
            try:
                ico = getter(icon_name, (14, 14), dpi_aware=True)
                if ico is not None:
                    return ico
            except Exception:
                pass
        try:
            master = self.window if self.window is not None else app
            return get_icon(icon_name, size=(14, 14), master=master, dpi_aware=True)
        except Exception:
            return None

    def _refresh_quick_launch_icons(self) -> None:
        if getattr(self, "_closing", False) or not self._ql_target_labels:
            return
        app = getattr(self, "app", None)
        if app is None:
            return
        panel_bg = app.theme["bg_panel"]
        if callable(getattr(app, "_is_dark_color", None)):
            is_dark = bool(app._is_dark_color(panel_bg))
        else:
            is_dark = wcag_relative_luminance(panel_bg) < 0.179
        self._pa03_icon_refs.clear()
        for target, lbl in self._ql_target_labels.items():
            try:
                if not lbl.winfo_exists():
                    continue
                ico = self._load_pa03_icon(target, is_dark=is_dark)
                if ico is not None:
                    self._pa03_icon_refs[target] = ico
                    lbl.configure(text=f" {target}:", image=ico, compound="left")
                else:
                    lbl.configure(text=f"{target}:", image="", compound="none")
            except Exception:
                pass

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
            category in ("mtl", "appearance")
            and _safe_opt_get(self, "_active_category", "") == category
            and _safe_opt_get(self, "_page", None) is not None
        ):
            return
        if self._live_preview_started:
            self._restore_original_appearance()
            self._live_preview_started = False
        self._clear_page()
        self._active_category = category
        app = self.app
        theme = app.theme
        for key, button in self._category_buttons.items():
            button.configure(style="Pink.TButton" if key == category else "TButton")
        self._page = self._role(tk.Frame(self.content_wrap, bg=theme["bg_panel"]), "panel")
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
        app = self.app
        if app is None:
            return
        theme = app.theme
        self._section_title(parent, "Appearance & Customize", "Theme, Dialogue Box typography, and editor sizing.")
        buttons = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
        buttons.pack(fill="x", side="bottom", pady=(8, 2))
        ttk.Button(buttons, text="Reset Defaults", command=self.reset_defaults).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=self.close).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="Apply & Save", command=self.apply_and_save, style="Pink.TButton").pack(side="right")

        self._adv_error = ttk.Label(parent, text="", wraplength=400, style="Panel.TLabel")
        self._adv_error.pack(side="bottom", fill="x")
        self._appearance_canvas = canvas = tk.Canvas(parent, highlightthickness=0, bg=theme["bg_panel"])
        scroll = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(fill="both", expand=True)
        body = self._role(tk.Frame(canvas, bg=theme["bg_panel"]), "panel")
        item = canvas.create_window(0, 0, anchor="nw", window=body)
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(item, width=e.width))
        body.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        preset_row = self._role(tk.Frame(body, bg=theme["bg_panel"]), "panel")
        preset_row.pack(fill="x", pady=3)
        self._role(
            tk.Label(preset_row, text="Theme Preset", width=18, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
            "fg_text",
        ).pack(side="left")
        preset = self._active_preset()
        self._appearance_vars["preset"] = tk.StringVar(master=self.window, value=preset)
        preset_combo = ttk.Combobox(
            preset_row,
            textvariable=self._appearance_vars["preset"],
            values=tuple(self.theme_presets.keys()) + ("Custom",),
            state="readonly",
            width=30,
        )
        preset_combo.pack(side="left", fill="x", expand=True)
        preset_combo.bind("<<ComboboxSelected>>", lambda _e: self._apply_preset_to_vars())
        self._track_tooltip(preset_combo, "Theme Preset — Choose a built-in Misora color palette")

        colors_label = self._role(
            tk.Label(
                body, text="CUSTOM COLOR SWATCHES", bg=theme["bg_panel"],
                fg=theme["misora_pink"], font=("Segoe UI", 9, "bold"),
            ),
            "accent",
        )
        colors_label.pack(anchor="w", pady=(12, 4))
        for key in APPEARANCE_COLORS:
            row = self._role(tk.Frame(body, bg=theme["bg_panel"]), "panel")
            row.pack(fill="x", pady=3)
            self._role(
                tk.Label(row, text=APPEARANCE_COLOR_LABELS[key], width=18, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
                "fg_text",
            ).pack(side="left")
            value = tk.StringVar(master=self.window, value=str(theme.get(key, "#ffffff")))
            self._color_vars[key] = value
            entry = ttk.Entry(row, textvariable=value, width=12)
            entry.pack(side="left", padx=(0, 6))
            entry.bind("<FocusOut>", lambda _e, k=key: self._normalize_color(k))
            entry.bind("<Return>", lambda _e, k=key: self._normalize_color(k))
            swatch = tk.Button(
                row, text=" ", width=4, bg=value.get(), activebackground=value.get(),
                relief="solid", bd=1, cursor="hand2", command=lambda k=key: self._choose_color(k),
            )
            swatch.pack(side="left")
            self._color_buttons[key] = swatch

        font_row = self._role(tk.Frame(body, bg=theme["bg_panel"]), "panel")
        font_row.pack(fill="x", pady=(12, 3))
        self._role(
            tk.Label(font_row, text="Dialogue Font", width=18, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
            "fg_text",
        ).pack(side="left")
        families = list(getattr(getattr(app, "font_manager", None), "custom_families", ()) or ())
        font_values = ("Global (Nunito Bold)", "JP") + tuple(families)
        family = self._display_font_name(app.prefs.get("dialogue_font_family", PRESET_GLOBAL))
        self._appearance_vars["font_family"] = tk.StringVar(master=self.window, value=family)
        font_combo = ttk.Combobox(
            font_row, textvariable=self._appearance_vars["font_family"],
            values=font_values, state="readonly", width=28,
        )
        font_combo.pack(side="left", fill="x", expand=True)
        self._track_tooltip(font_combo, "Dialogue Box Font — Global, Japanese, or a font discovered in the custom fonts folder")
        fonts_button = ttk.Button(font_row, text="Fonts Folder...", command=self.open_fonts_folder, style="Small.TButton")
        fonts_button.pack(side="left", padx=(6, 0))

        sizes = (
            ("Dialogue", "dialogue_font_size", 8, 28),
            ("Raw", "raw_font_size", 7, 22),
            ("UI", "ui_font_size", 8, 16),
        )
        for label, key, low, high in sizes:
            row = self._role(tk.Frame(body, bg=theme["bg_panel"]), "panel")
            row.pack(fill="x", pady=3)
            self._role(
                tk.Label(row, text=f"{label} Font Size", width=18, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
                "fg_text",
            ).pack(side="left")
            variable = tk.StringVar(master=self.window, value=str(app.prefs.get(key, low)))
            self._appearance_vars[key] = variable
            spin = self._role(tk.Spinbox(row, from_=low, to=high, textvariable=variable, width=6), "spinbox")
            spin.pack(side="left")
            self._track_tooltip(spin, f"{label} Dialogue Box font size" if label == "Dialogue" else f"{label} font size")

        live_row = self._role(tk.Frame(body, bg=theme["bg_panel"]), "panel")
        live_row.pack(fill="x", pady=(12, 2))
        self._appearance_vars["live_preview"] = tk.BooleanVar(master=self.window, value=False)
        live = ttk.Checkbutton(
            live_row, text="Live Preview (JP + EN)",
            variable=self._appearance_vars["live_preview"],
            command=self._on_live_preview_toggled,
        )
        live.pack(side="left")
        self._track_tooltip(live, "Preview Japanese and English Dialogue Box typography before saving")
        self.preview_label = self._role(
            tk.Label(
                body,
                text="JP: こんにちは、Dialogue Box。\nEN: The translation preview updates with the selected font and size.",
                font=self._resolve_preview_font_tuple(),
                bg=theme["bg_editor"], fg=theme["fg_text"], anchor="w", justify="left",
                padx=8, pady=8, relief="solid", bd=1,
            ),
            "preview",
        )
        self.preview_label.pack(fill="x", pady=(2, 10))

        ttk.Label(body, text="Native ADV commands", style="Panel.TLabel").pack(anchor="w")
        self._adv_var = tk.BooleanVar(master=self.window, value=getattr(app, "adv_command_editing", False) is True)
        self._adv_check = ttk.Checkbutton(
            body, text="Allow editing Size and Window in story dialogue", variable=self._adv_var,
            style="Panel.TCheckbutton")
        self._adv_check.pack(anchor="w", pady=3)
        self._adv_check.bind("<FocusIn>", lambda e: canvas.yview_moveto(1))
        ttk.Label(body, text="Applies to all open stories. A command can affect several boxes. "
                  "Box locks still apply.", wraplength=370, style="Panel.TLabel").pack(anchor="w", pady=(0, 8))
        self._bind_scoped_mousewheel(canvas, body)

        for variable in self._appearance_vars.values():
            if isinstance(variable, tk.Variable):
                self._track_trace(variable, self._on_appearance_changed)

    def _display_font_name(self, family: str) -> str:
        if family == PRESET_GLOBAL:
            return "Global (Nunito Bold)"
        if family == PRESET_JP:
            return "JP"
        return family or "Global (Nunito Bold)"

    def _normalized_font_name(self) -> str:
        value = str(self._appearance_vars.get("font_family").get() or "").strip()
        if value == "Global (Nunito Bold)":
            return PRESET_GLOBAL
        if value == "JP":
            return PRESET_JP
        return value or PRESET_GLOBAL

    def _active_preset(self) -> str:
        app = self.app
        if app is None:
            return "Custom"
        current = {key: app.theme.get(key) for key in APPEARANCE_COLORS}
        for name, preset in self.theme_presets.items():
            if all(preset.get(key) == value for key, value in current.items()):
                return name
        return "Custom"

    def _apply_preset_to_vars(self) -> None:
        name = self._appearance_vars["preset"].get()
        preset = self.theme_presets.get(name)
        self._pending_base_theme = dict(preset) if preset else None
        if preset:
            for key, variable in self._color_vars.items():
                if key in preset:
                    variable.set(preset[key])
                    self._sync_swatch(key)
        self._on_appearance_changed()

    def _normalize_color(self, key: str) -> None:
        variable = self._color_vars.get(key)
        if variable is None:
            return
        value = str(variable.get()).strip()
        if not value.startswith("#"):
            value = "#" + value
        if HEX_COLOR_RE.match(value):
            variable.set(value.lower())
            self._sync_swatch(key)
            self._appearance_vars["preset"].set(self._active_preset_for_values())
            self._on_appearance_changed()
        else:
            app = self.app
            variable.set(str(app.theme.get(key, "#ffffff")) if app is not None else "#ffffff")
            self._sync_swatch(key)

    def _active_preset_for_values(self) -> str:
        values = {key: var.get().lower() for key, var in self._color_vars.items()}
        for name, preset in self.theme_presets.items():
            if all(str(preset.get(key, "")).lower() == value for key, value in values.items()):
                return name
        return "Custom"

    def _choose_color(self, key: str) -> None:
        variable = self._color_vars.get(key)
        if variable is None or self.app is None:
            return
        chosen = colorchooser.askcolor(color=variable.get(), title=f"Select Color ({key})", parent=self.window)
        if chosen and chosen[1]:
            variable.set(chosen[1].lower())
            self._sync_swatch(key)
            self._appearance_vars["preset"].set(self._active_preset_for_values())
            self._on_appearance_changed()

    def _sync_swatch(self, key: str) -> None:
        variable = self._color_vars.get(key)
        button = self._color_buttons.get(key)
        if variable is None or button is None:
            return
        try:
            button.configure(bg=variable.get(), activebackground=variable.get())
        except Exception:
            pass

    def _on_live_preview_toggled(self) -> None:
        if self._appearance_vars.get("live_preview").get():
            self._apply_appearance(save=False)
            self._live_preview_started = True
        elif self._live_preview_started:
            self._restore_original_appearance()

    def _on_appearance_changed(self, *_args: Any) -> None:
        if self._closing or self.app is None:
            return
        live = self._appearance_vars.get("live_preview")
        if live is not None and live.get():
            self._apply_appearance(save=False)
            self._live_preview_started = True
        self._update_preview_sample()

    def _resolve_preview_font_tuple(self) -> tuple[Any, ...]:
        """Resolve preview label font identically to MisoraApp._get_dialogue_font_tuple (no size jump)."""
        app = self.app
        if app is None:
            return ("Segoe UI", 11, "bold")
        size_var = self._appearance_vars.get("dialogue_font_size")
        try:
            size = max(8, min(28, int(size_var.get()))) if size_var is not None else int(getattr(app, "dialogue_font_size", 11) or 11)
        except Exception:
            size = int(getattr(app, "dialogue_font_size", 11) or 11)
        selected = self._normalized_font_name() if "font_family" in self._appearance_vars else str(
            app.prefs.get("dialogue_font_family", PRESET_GLOBAL)
        )
        font_mgr = getattr(app, "font_manager", None)
        if font_mgr is not None and callable(getattr(font_mgr, "resolve_font_parts", None)):
            try:
                avail_getter = getattr(app, "_get_available_font_families", None)
                avail = avail_getter() if callable(avail_getter) else None
                fam, weight = font_mgr.resolve_font_parts(selected, available_families=avail)
                return (fam, size, weight) if weight else (fam, size)
            except Exception:
                pass
        getter = getattr(app, "_get_dialogue_font_tuple", None)
        if callable(getter):
            try:
                return tuple(getter(size))
            except Exception:
                pass
        return (selected, size, "bold")

    def _update_preview_sample(self) -> None:
        if self.app is None or not hasattr(self, "preview_label") or self.preview_label is None:
            return
        try:
            self.preview_label.configure(font=self._resolve_preview_font_tuple())
        except Exception:
            pass

    def _collect_appearance(self) -> tuple[dict[str, Any], dict[str, str]]:
        app = self.app
        if app is None:
            return {}, {}
        prefs = dict(app.prefs)
        prefs["dialogue_font_family"] = self._normalized_font_name()
        for key, low, high in (
            ("dialogue_font_size", 8, 28),
            ("raw_font_size", 7, 22),
            ("ui_font_size", 8, 16),
        ):
            try:
                prefs[key] = max(low, min(high, int(self._appearance_vars[key].get())))
            except Exception:
                prefs[key] = int(app.prefs.get(key, low))
        colors = {}
        for key, variable in self._color_vars.items():
            value = str(variable.get()).strip()
            if not value.startswith("#"):
                value = "#" + value
            if HEX_COLOR_RE.match(value):
                colors[key] = value.lower()
        return prefs, colors

    def _apply_appearance(self, *, save: bool) -> None:
        app = self.app
        if app is None:
            return
        prefs, colors = self._collect_appearance()
        app.prefs.update(prefs)
        base_theme = getattr(self, "_pending_base_theme", None)
        if base_theme:
            app.theme.update(base_theme)
        for key, value in colors.items():
            app.theme[key] = value
        if "misora_pink" in colors and (
            not base_theme or colors["misora_pink"] != base_theme.get("misora_pink")
        ):
            app.theme["misora_pink_hover"] = app._shift_hex(colors["misora_pink"], 22)
            app.theme["misora_pink_active"] = app._shift_hex(colors["misora_pink"], -26)
        app._apply_theme_and_fonts_live(save=save)
        self._refresh_modal_theme()
        self._update_preview_sample()

    def _restore_original_appearance(self) -> None:
        app = self.app
        if app is None:
            return
        for key in ("dialogue_font_family", "dialogue_font_size", "raw_font_size", "ui_font_size", "theme"):
            if key in self._original_prefs:
                app.prefs[key] = copy.deepcopy(self._original_prefs[key])
            else:
                app.prefs.pop(key, None)
        app.theme.clear()
        app.theme.update(self._original_theme)
        app._apply_theme_and_fonts_live(save=False)
        self._refresh_modal_theme()

    def reset_defaults(self) -> None:
        defaults = dict(self._default)
        theme = dict(defaults.get("theme", self.theme_presets.get("Misora Purple & White", {})))
        self._pending_base_theme = dict(theme)
        self._appearance_vars["preset"].set("Misora Purple & White")
        self._appearance_vars["font_family"].set(self._display_font_name(str(defaults.get("dialogue_font_family", PRESET_GLOBAL))))
        for key in ("dialogue_font_size", "raw_font_size", "ui_font_size"):
            self._appearance_vars[key].set(str(defaults.get(key, 11)))
        for key, variable in self._color_vars.items():
            variable.set(str(theme.get(key, "#ffffff")))
            self._sync_swatch(key)
        self._on_appearance_changed()

    def apply_and_save(self) -> None:
        app = self.app
        if self._closing or getattr(self, "_adv_saving", False) or self._adv_var is None:
            return
        self._adv_saving = True
        candidate = self._adv_var.get()
        try:
            self._apply_appearance(save=False)
            saved = app._save_user_prefs(silent=True, adv_command_editing_override=candidate)
        except Exception:
            saved = False
        if not saved:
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
        app = self.app
        if app is None:
            return
        script_dir = resolve_legacy_symbol("SCRIPT_DIR", Path(__file__).resolve().parents[2])
        fonts_dir = Path(script_dir) / "assets" / "fonts"
        try:
            fonts_dir.mkdir(parents=True, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(str(fonts_dir))
            else:
                app.set_status(f"Fonts folder: {fonts_dir}")
        except Exception as exc:
            app.set_status(f"Could not open fonts folder: {exc}", is_error=True)

    def _button_grid(
        self,
        parent: tk.Widget,
        heading: str,
        specs: tuple[tuple[str, Any], ...],
        *,
        columns: int = 2,
        pady_top: int = 10,
    ) -> tk.Frame:
        """Render a categorized uniform-width grid of ttk.Buttons (eliminating vertical button staircases)."""
        app = self.app
        panel_bg = app.theme["bg_panel"] if app is not None else "#ffffff"
        accent_fg = app.theme["misora_pink"] if app is not None else "#7b42bc"
        if heading:
            self._role(
                tk.Label(
                    parent,
                    text=heading,
                    bg=panel_bg,
                    fg=accent_fg,
                    font=("Segoe UI", 9, "bold"),
                    anchor="w",
                ),
                "accent",
            ).pack(fill="x", pady=(pady_top, 4))
        grid_frame = self._role(tk.Frame(parent, bg=panel_bg), "panel")
        grid_frame.pack(fill="x", pady=(0, 4))
        cols = max(1, int(columns))
        uniform_key = f"opt_grid_{cols}"
        for col in range(cols):
            grid_frame.grid_columnconfigure(col, weight=1, uniform=uniform_key)
        for idx, (label, command) in enumerate(specs):
            row_i, col_i = divmod(idx, cols)
            btn = ttk.Button(grid_frame, text=label, command=command)
            btn.grid(
                row=row_i,
                column=col_i,
                sticky="ew",
                padx=3,
                pady=3,
            )
        return grid_frame

    def _build_paths(self, parent: tk.Frame) -> None:
        app = self.app
        if app is None:
            return
        theme = app.theme
        self._section_title(parent, "Paths & Folders", "Project, Game Folder, Translation Root, CDN Folder, and Backups remain distinct path roles.")

        scroll_wrap = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
        scroll_wrap.pack(fill="both", expand=True)
        canvas = self._role(tk.Canvas(scroll_wrap, bg=theme["bg_panel"], highlightthickness=0, bd=0), "panel")
        self._paths_scroll_canvas = canvas
        vscroll = ttk.Scrollbar(scroll_wrap, orient="vertical", command=canvas.yview)
        vscroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        canvas.configure(yscrollcommand=vscroll.set)

        body = self._role(tk.Frame(canvas, bg=theme["bg_panel"]), "panel")
        win_id = canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win_id, width=max(320, e.width)))

        workspace = getattr(app, "_current_project_path", None)
        opened = getattr(app, "open_documents", {}) or {}
        current_file = getattr(app, "current_file_path", None)
        active_state = "dirty" if bool(getattr(app, "is_dirty", False)) else "clean"
        if workspace:
            project = f"{workspace} · {len(opened)} opened file(s)"
        else:
            project = f"No saved .misora workspace · {len(opened)} opened file(s)"
        if current_file:
            project += f" · active {Path(current_file).name} ({active_state})"

        # project_folder is the configured Game / Mod root; do not relabel it Project.
        game = getattr(app, "project_folder", None) or getattr(app, "bepinex_project_folder", None)
        roots = getattr(app, "xuat_search_roots", None) or []
        translation = roots[0] if roots else "Not resolved"
        backups = getattr(app, "backup_folder", None)
        if not backups:
            get_backup_dir = getattr(app, "_get_backup_dir", None)
            if callable(get_backup_dir):
                try:
                    backups = get_backup_dir()
                except Exception:
                    backups = None
        if not backups:
            backups = Path(resolve_legacy_symbol("SCRIPT_DIR", Path(__file__).resolve().parents[2])) / "backups"

        self._path_row(body, "Project", project)
        self._path_row(body, "Game Folder", game or "Not configured")
        self._path_row(body, "Translation Root", translation)
        self._path_row(body, "Backups", backups)

        ttk.Separator(body, orient="horizontal").pack(fill="x", pady=(10, 4))
        self._button_grid(
            body,
            "WORKSPACE & CONFIGURATION",
            (
                ("Open Project (.misora)...", lambda: app.on_open_project()),
                ("Save Project (.misora)", lambda: app.on_save_project()),
                ("Configure Paths & Backups...", lambda: app.on_open_paths_dialog()),
                ("Run Setup Wizard...", self._on_run_setup_wizard),
                ("Register .unity3d Association (Current User)...", app.on_register_unity3d_association),
            ),
            columns=2,
            pady_top=6,
        )
        self._button_grid(
            body,
            "OPEN FOLDERS",
            (
                ("Open Game Folder", lambda: app.on_open_project_folder()),
                ("Open Translation Root", lambda: app.on_open_xuat_text_folder()),
                ("Open Backups Folder", lambda: app.on_open_backups_folder()),
                ("Open Redirected Resources Folder", app.on_open_redirected_resources_folder),
                ("Open Misora Program Folder", app.on_open_program_folder),
            ),
            columns=2,
            pady_top=10,
        )

        self._role(
            tk.Label(
                body,
                text="EXTERNAL EDITOR",
                bg=theme["bg_panel"],
                fg=theme["misora_pink"],
                font=("Segoe UI", 9, "bold"),
                anchor="w",
            ),
            "accent",
        ).pack(fill="x", pady=(10, 4))
        ext_row = self._role(tk.Frame(body, bg=theme["bg_panel"]), "panel")
        ext_row.pack(fill="x", pady=(0, 4))
        self._ext_editor_var = tk.StringVar(master=self.window, value="")
        self._ext_editor_entry = ttk.Entry(
            ext_row,
            textvariable=self._ext_editor_var,
            state="readonly",
        )
        self._ext_editor_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._ext_editor_browse_btn = ttk.Button(
            ext_row,
            text="Browse...",
            style="Small.TButton",
            command=self._on_browse_external_editor,
        )
        self._ext_editor_browse_btn.pack(side="left", padx=(0, 4))
        self._ext_editor_clear_btn = ttk.Button(
            ext_row,
            text="Clear",
            style="Small.TButton",
            command=self._on_clear_external_editor,
        )
        self._ext_editor_clear_btn.pack(side="left")
        self._ext_editor_tooltip = create_tooltip(
            self._ext_editor_entry,
            "External Editor — (System Default)",
            delay_ms=350,
        )
        self._tooltips.append(self._ext_editor_tooltip)
        self._sync_external_editor_row()

        self._role(
            tk.Label(
                body,
                text="INJECT DESTINATION (REDIRECTEDRESOURCES)",
                bg=theme["bg_panel"],
                fg=theme["misora_pink"],
                font=("Segoe UI", 9, "bold"),
                anchor="w",
            ),
            "accent",
        ).pack(fill="x", pady=(10, 4))
        inj_row = self._role(tk.Frame(body, bg=theme["bg_panel"]), "panel")
        inj_row.pack(fill="x", pady=(0, 4))
        self._inject_dest_var = tk.StringVar(master=self.window, value="")
        self._inject_dest_entry = ttk.Entry(
            inj_row,
            textvariable=self._inject_dest_var,
            state="readonly",
        )
        self._inject_dest_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._inject_dest_auto_btn = ttk.Button(
            inj_row,
            text="Auto",
            style="Small.TButton",
            command=self._on_auto_inject_dest,
        )
        self._inject_dest_auto_btn.pack(side="left", padx=(0, 4))
        self._inject_dest_browse_btn = ttk.Button(
            inj_row,
            text="Browse...",
            style="Small.TButton",
            command=self._on_browse_inject_dest,
        )
        self._inject_dest_browse_btn.pack(side="left", padx=(0, 4))
        self._inject_dest_clear_btn = ttk.Button(
            inj_row,
            text="Clear",
            style="Small.TButton",
            command=self._on_clear_inject_dest,
        )
        self._inject_dest_clear_btn.pack(side="left")
        self._inject_dest_tooltip = create_tooltip(
            self._inject_dest_entry,
            "Inject Destination — (Auto-detect RedirectedResources)",
            delay_ms=350,
        )
        self._tooltips.append(self._inject_dest_tooltip)
        self._sync_inject_dest_row()

        self._role(
            tk.Label(
                body,
                text="CDN FOLDER (STORY ASSETS)",
                bg=theme["bg_panel"],
                fg=theme["misora_pink"],
                font=("Segoe UI", 9, "bold"),
                anchor="w",
            ),
            "accent",
        ).pack(fill="x", pady=(10, 4))
        cdn_row = self._role(tk.Frame(body, bg=theme["bg_panel"]), "panel")
        cdn_row.pack(fill="x", pady=(0, 2))
        self._cdn_folder_var = tk.StringVar(master=self.window, value="")
        self._cdn_folder_entry = ttk.Entry(
            cdn_row,
            textvariable=self._cdn_folder_var,
            state="readonly",
        )
        self._cdn_folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._cdn_folder_browse_btn = ttk.Button(
            cdn_row,
            text="Browse...",
            style="Small.TButton",
            command=self._on_browse_cdn_folder,
        )
        self._cdn_folder_browse_btn.pack(side="left", padx=(0, 4))
        self._cdn_folder_clear_btn = ttk.Button(
            cdn_row,
            text="Clear",
            style="Small.TButton",
            command=self._on_clear_cdn_folder,
        )
        self._cdn_folder_clear_btn.pack(side="left")
        self._cdn_folder_tooltip = create_tooltip(
            self._cdn_folder_entry,
            "CDN Folder — Unified with story.bat (story_workflow.cdn_root)",
            delay_ms=350,
        )
        self._tooltips.append(self._cdn_folder_tooltip)
        self._cdn_folder_status_lbl = self._role(
            tk.Label(
                body,
                text="",
                bg=theme["bg_panel"],
                fg=theme["fg_muted"],
                font=("Segoe UI", 8),
                anchor="w",
                justify="left",
                wraplength=520,
            ),
            "fg_muted",
        )
        self._cdn_folder_status_lbl.pack(fill="x", pady=(0, 6))
        self._sync_cdn_folder_row()
        self._bind_scoped_mousewheel(canvas, body)

    def _sync_external_editor_row(self) -> None:
        app = getattr(self, "app", None)
        if app is None or getattr(self, "_closing", False):
            return
        editor_path = getattr(app, "external_editor_path", None)
        has_custom = bool(editor_path)
        display_val = str(editor_path) if has_custom else "(System Default)"
        tip_val = f"External Editor — {editor_path}" if has_custom else "External Editor — (System Default)"
        if self._ext_editor_var is not None:
            try:
                self._ext_editor_var.set(display_val)
            except Exception:
                pass
        if self._ext_editor_clear_btn is not None:
            try:
                if self._ext_editor_clear_btn.winfo_exists():
                    self._ext_editor_clear_btn.configure(state="normal" if has_custom else "disabled")
            except Exception:
                pass
        if self._ext_editor_tooltip is not None and hasattr(self._ext_editor_tooltip, "set_text"):
            try:
                self._ext_editor_tooltip.set_text(tip_val)
            except Exception:
                pass

    def _on_browse_external_editor(self) -> None:
        app = getattr(self, "app", None)
        if app is None or getattr(self, "_closing", False):
            return
        app.on_set_external_editor()
        self._sync_external_editor_row()
        if self.window is not None:
            try:
                if self.window.winfo_exists():
                    self.window.lift()
            except Exception:
                pass

    def _on_clear_external_editor(self) -> None:
        app = getattr(self, "app", None)
        if app is None or getattr(self, "_closing", False):
            return
        app.on_clear_external_editor()
        self._sync_external_editor_row()

    def _sync_inject_dest_row(self) -> None:
        app = getattr(self, "app", None)
        if app is None or getattr(self, "_closing", False):
            return
        configured = getattr(app, "inject_destination_dir", None)
        proj = getattr(app, "project_folder", None) or getattr(app, "bepinex_project_folder", None)
        wf_cfg = getattr(app, "_story_workflow_config", None)
        wf_root = wf_cfg.get("translation_root") if isinstance(wf_cfg, dict) else None
        roots = getattr(app, "xuat_search_roots", ()) or ()
        auto_info = resolve_redirected_resources_dir(
            configured_dest=None,
            project_folder=proj,
            story_workflow_translation_root=wf_root,
            xuat_search_roots=roots,
        )
        has_custom = bool(configured)
        if has_custom:
            display_val = str(configured)
            tip_val = f"Inject Destination (Custom) — {configured}"
        elif auto_info.path is not None:
            display_val = f"(Auto-detected: {auto_info.path})"
            tip_val = f"Inject Destination (Auto-detected) — {auto_info.path}"
        else:
            display_val = "(Not detected — choose folder)"
            tip_val = "Inject Destination — Not detected; click Browse... to choose RedirectedResources"
        if self._inject_dest_var is not None:
            try:
                self._inject_dest_var.set(display_val)
            except Exception:
                pass
        if self._inject_dest_auto_btn is not None:
            try:
                if self._inject_dest_auto_btn.winfo_exists():
                    self._inject_dest_auto_btn.configure(state="normal" if (has_custom or auto_info.path is not None) else "disabled")
            except Exception:
                pass
        if self._inject_dest_clear_btn is not None:
            try:
                if self._inject_dest_clear_btn.winfo_exists():
                    self._inject_dest_clear_btn.configure(state="normal" if has_custom else "disabled")
            except Exception:
                pass
        if self._inject_dest_tooltip is not None and hasattr(self._inject_dest_tooltip, "set_text"):
            try:
                self._inject_dest_tooltip.set_text(tip_val)
            except Exception:
                pass

    def _on_auto_inject_dest(self) -> None:
        app = getattr(self, "app", None)
        if app is None or getattr(self, "_closing", False):
            return
        app.inject_destination_dir = None
        if hasattr(app, "_save_user_prefs"):
            app._save_user_prefs(silent=True)
        self._sync_inject_dest_row()
        if hasattr(app, "show_toast"):
            app.show_toast("Inject destination reset to auto-detect RedirectedResources.")

    def _on_browse_inject_dest(self) -> None:
        app = getattr(self, "app", None)
        if app is None or getattr(self, "_closing", False):
            return
        initial = getattr(app, "inject_destination_dir", None)
        kw: dict[str, Any] = {
            "title": "Select Inject Destination Folder (RedirectedResources)",
            "parent": self.window,
        }
        if initial:
            try:
                p = Path(initial)
                if p.is_dir():
                    kw["initialdir"] = str(p)
            except Exception:
                pass
        chosen = filedialog.askdirectory(**kw)
        if not chosen:
            return
        valid_dir, err = validate_inject_destination_dir(chosen)
        if valid_dir is None or err is not None:
            if hasattr(app, "set_status"):
                app.set_status(f"Invalid inject destination: {err}", is_error=True)
            if hasattr(app, "show_toast"):
                app.show_toast(f"Invalid inject destination: {err}", is_error=True)
            return
        app.inject_destination_dir = valid_dir
        if hasattr(app, "_save_user_prefs"):
            app._save_user_prefs(silent=True)
        self._sync_inject_dest_row()
        if hasattr(app, "show_toast"):
            app.show_toast(f"Inject destination set to '{valid_dir.name}'.")
        if self.window is not None:
            try:
                if self.window.winfo_exists():
                    self.window.lift()
            except Exception:
                pass

    def _on_clear_inject_dest(self) -> None:
        app = getattr(self, "app", None)
        if app is None or getattr(self, "_closing", False):
            return
        app.inject_destination_dir = None
        if hasattr(app, "_save_user_prefs"):
            app._save_user_prefs(silent=True)
        self._sync_inject_dest_row()

    def _sync_cdn_folder_row(self) -> None:
        app = getattr(self, "app", None)
        if app is None or getattr(self, "_closing", False):
            return
        getter = getattr(app, "get_cdn_folder", None)
        cdn_path = getter() if callable(getter) else None
        if cdn_path is None:
            wf_cfg = getattr(app, "_story_workflow_config", None)
            raw_cdn = wf_cfg.get("cdn_root") if isinstance(wf_cfg, dict) else ""
            if isinstance(raw_cdn, str) and raw_cdn.strip():
                cdn_path = Path(raw_cdn.strip())
        has_custom = cdn_path is not None
        display_val = str(cdn_path) if has_custom else "(Not configured)"
        tip_val = (
            f"CDN Folder (story_workflow.cdn_root) — {cdn_path}"
            if has_custom
            else "CDN Folder — Unified with story.bat (story_workflow.cdn_root)"
        )
        if self._cdn_folder_var is not None:
            try:
                self._cdn_folder_var.set(display_val)
            except Exception:
                pass
        if self._cdn_folder_clear_btn is not None:
            try:
                if self._cdn_folder_clear_btn.winfo_exists():
                    self._cdn_folder_clear_btn.configure(state="normal" if has_custom else "disabled")
            except Exception:
                pass
        if self._cdn_folder_tooltip is not None and hasattr(self._cdn_folder_tooltip, "set_text"):
            try:
                self._cdn_folder_tooltip.set_text(tip_val)
            except Exception:
                pass
        if self._cdn_folder_status_lbl is not None:
            res = validate_cdn_folder(cdn_path)
            if not res.ok:
                status_txt = f"✗ {res.error}"
                role = "status_error"
            elif res.path is not None:
                status_txt = f"✓ {res.status}"
                role = "status_ok"
            else:
                status_txt = "Unified with story.bat (story_workflow.cdn_root)"
                role = "fg_muted"
            try:
                if self._cdn_folder_status_lbl.winfo_exists():
                    self._role(self._cdn_folder_status_lbl, role)
                    self._cdn_folder_status_lbl.configure(text=status_txt)
                    self._refresh_modal_theme()
            except Exception:
                pass

    def _on_browse_cdn_folder(self) -> None:
        app = getattr(self, "app", None)
        if app is None or getattr(self, "_closing", False):
            return
        fd = resolve_legacy_symbol("filedialog", filedialog)
        kw: dict[str, Any] = {
            "title": "Select CDN Folder (story_workflow.cdn_root)",
            "parent": self.window,
            "mustexist": True,
        }
        getter = getattr(app, "get_cdn_folder", None)
        current = getter() if callable(getter) else None
        if current:
            try:
                p = Path(current)
                if p.is_dir():
                    kw["initialdir"] = str(p)
            except Exception:
                pass
        chosen = fd.askdirectory(**kw)
        if not chosen:
            return
        setter = getattr(app, "set_cdn_folder", None)
        if callable(setter):
            ok, msg = setter(chosen)
        else:
            ok, msg = False, "CDN folder setter unavailable."
        if not ok:
            if hasattr(app, "set_status"):
                app.set_status(f"Invalid CDN folder: {msg}", is_error=True)
            if hasattr(app, "show_toast"):
                app.show_toast(f"Invalid CDN folder: {msg}", is_error=True)
        elif hasattr(app, "show_toast"):
            app.show_toast(f"CDN folder set to '{Path(chosen).name}'.")
        self._sync_cdn_folder_row()
        if self.window is not None:
            try:
                if self.window.winfo_exists():
                    self.window.lift()
            except Exception:
                pass

    def _on_clear_cdn_folder(self) -> None:
        app = getattr(self, "app", None)
        if app is None or getattr(self, "_closing", False):
            return
        setter = getattr(app, "set_cdn_folder", None)
        if callable(setter):
            setter(None)
        self._sync_cdn_folder_row()

    def _on_run_setup_wizard(self) -> None:
        app = getattr(self, "app", None)
        if app is None or getattr(self, "_closing", False):
            return
        launcher = getattr(app, "on_open_setup_wizard", None)
        if callable(launcher):
            launcher(first_run=False, from_options=True)
        if not getattr(self, "_closing", False) and self.window is not None:
            try:
                if self.window.winfo_exists():
                    if self._active_category == "paths":
                        self.show_category("paths")
                    self.window.lift()
            except Exception:
                pass

    def _path_row(self, parent: tk.Widget, label: str, value: Any) -> None:
        app = self.app
        if app is None:
            return
        theme = app.theme
        row = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
        row.pack(fill="x", pady=5)
        self._role(
            tk.Label(row, text=label, width=18, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"], font=("Segoe UI", 9, "bold")),
            "fg_text",
        ).pack(side="left")
        text = str(value or "Not configured")
        self._role(
            tk.Label(row, text=text, anchor="w", justify="left", wraplength=520, bg=theme["bg_panel"], fg=theme["fg_muted"]),
            "fg_muted",
        ).pack(side="left", fill="x", expand=True)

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
        """Guard-safe cancellation of MTL test, ATLAS detect, and debounce timers for stubs and teardown."""
        win = _safe_opt_get(self, "window", None)
        self._mtl_test_seq = int(_safe_opt_get(self, "_mtl_test_seq", 0) or 0) + 1
        self._mtl_test_running = False
        ev = _safe_opt_get(self, "_mtl_test_cancel", None)
        self._mtl_test_cancel = None
        if ev is not None:
            try:
                ev.set()
            except Exception:
                pass
        self._mtl_atlas_detect_seq = int(_safe_opt_get(self, "_mtl_atlas_detect_seq", 0) or 0) + 1
        self._mtl_atlas_detect_running = False
        for attr in ("_mtl_test_after_id", "_mtl_atlas_detect_after_id", "_mtl_atlas_validate_after_id"):
            aid = _safe_opt_get(self, attr, None)
            setattr(self, attr, None)
            if aid is not None and win is not None:
                try:
                    win.after_cancel(aid)
                except Exception:
                    pass

    def _reset_mtl_page_refs(self) -> None:
        """Clear category-local MTL widget/state references safely (stub-tolerant)."""
        mtl_vars = _safe_opt_get(self, "_mtl_vars", None)
        if isinstance(mtl_vars, dict):
            mtl_vars.clear()
        tab_frames = _safe_opt_get(self, "_mtl_tab_frames", None)
        if isinstance(tab_frames, dict):
            tab_frames.clear()
        for attr in (
            "_mtl_engine_notebook",
            "_mtl_xuat_frame",
            "_mtl_save_btn",
            "_mtl_test_btn",
            "_mtl_status_label",
            "_mtl_atlas_val_label",
            "_mtl_atlas_detect_btn",
            "_mtl_btn_clear_custom_dpapi",
            "_mtl_lbl_custom_dpapi_warn",
        ):
            setattr(self, attr, None)

    def select_mtl_engine(self, engine_name: str) -> None:
        """Idempotently switch to MTL & XUAT Settings and focus the matching engine tab or XUAT section."""
        if _safe_opt_get(self, "_closing", False):
            return
        self.show_category("mtl")
        if engine_name == "XUAT Cache":
            canvas = _safe_opt_get(self, "_mtl_scroll_canvas", None)
            if canvas is not None:
                try:
                    if canvas.winfo_exists():
                        canvas.yview_moveto(0.0)
                except Exception:
                    pass
            return
        tab_label = _MTL_ENGINE_TO_TAB.get(engine_name)
        nb = _safe_opt_get(self, "_mtl_engine_notebook", None)
        tab_frames = _safe_opt_get(self, "_mtl_tab_frames", {})
        if tab_label and nb is not None and isinstance(tab_frames, dict) and tab_label in tab_frames:
            try:
                if nb.winfo_exists():
                    nb.select(tab_frames[tab_label])
            except Exception:
                pass
        self._sync_mtl_action_bar()

    def _current_mtl_tab_engine_id(self) -> str:
        nb = _safe_opt_get(self, "_mtl_engine_notebook", None)
        if nb is not None:
            try:
                if nb.winfo_exists():
                    tab_text = str(nb.tab(nb.select(), "text") or "")
                    if tab_text in _MTL_TAB_TO_ENGINE:
                        return _MTL_TAB_TO_ENGINE[tab_text]
            except Exception:
                pass
        mtl_vars = _safe_opt_get(self, "_mtl_vars", {})
        if isinstance(mtl_vars, dict) and "active_engine" in mtl_vars:
            return str(mtl_vars["active_engine"].get() or "Google")
        return "Google"

    def _build_mtl_xuat(self, parent: tk.Frame) -> None:
        app = self.app
        if app is None:
            return
        theme = app.theme
        self._section_title(parent, "MTL & XUAT Settings")

        # Pack unified MTL bottom action bar BEFORE the scroll canvas so it never clips at 125%/150% DPI.
        action_bar = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
        action_bar.pack(side="bottom", fill="x", pady=(6, 0))
        self._mtl_save_btn = ttk.Button(
            action_bar,
            text="Save MTL Settings",
            style="Pink.TButton",
            command=self._save_mtl_settings,
        )
        self._mtl_save_btn.pack(side="left", padx=(0, 6))
        self._mtl_test_btn = ttk.Button(
            action_bar,
            text="Test Connection",
            style="Small.TButton",
            command=self._on_mtl_save_or_test,
        )
        self._mtl_test_btn.pack(side="left", padx=(0, 8))
        self._track_tooltip(
            self._mtl_test_btn,
            "Tests the currently selected engine tab using a detached clone (LLM probe sends the configured system prompt).",
        )
        self._mtl_status_label = self._role(
            tk.Label(
                action_bar,
                text="",
                bg=theme["bg_panel"],
                fg=theme["fg_muted"],
                font=("Segoe UI", 8),
                anchor="w",
                justify="left",
                wraplength=390,
            ),
            "fg_muted",
        )
        self._mtl_status_label.pack(side="left", fill="x", expand=True)

        scroll_wrap = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
        scroll_wrap.pack(fill="both", expand=True)
        canvas = self._role(tk.Canvas(scroll_wrap, bg=theme["bg_panel"], highlightthickness=0, bd=0), "panel")
        self._mtl_scroll_canvas = canvas
        vscroll = ttk.Scrollbar(scroll_wrap, orient="vertical", command=canvas.yview)
        vscroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        canvas.configure(yscrollcommand=vscroll.set)

        body = self._role(tk.Frame(canvas, bg=theme["bg_panel"]), "panel")
        win_id = canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win_id, width=max(320, e.width)))

        sources = ttk.LabelFrame(body, text="XUAT Cache Source", padding=(8, 5))
        sources.pack(fill="x", pady=(4, 8))
        self._mtl_xuat_frame = sources
        paths = app._cache_sources(include_disabled=True)
        active = ", ".join(map(str, app._get_xuat_index_roots())) or "Set the game folder in Paths & Folders"
        for i, (key, title, path) in enumerate((
            ("active", "Active Game", active),
            ("backup", "BackUp Translation", str(paths.backup)),
            ("archive", "XUAT Cleanup Archive", str(paths.archive)),
        )):
            var = tk.BooleanVar(master=self.window, value=app.xuat_cache_enabled[key])
            check = ttk.Checkbutton(sources, text=title, variable=var)
            check.grid(row=i, column=0, sticky="w", pady=2)
            short_path = "…" + path[-48:] if len(path) > 49 else path
            location = ttk.Label(sources, text=short_path, width=1, anchor="w")
            location.grid(row=i, column=1, sticky="ew", padx=(10, 0))
            self._track_tooltip(location, path)
            self._track_tooltip(check, "Include this read-only source in XUAT Cache lookup")

            def changed(*_args, option=key, enabled=var):
                app.xuat_cache_enabled[option] = enabled.get()
                app._save_user_prefs(silent=True)
                app._refresh_xuat_index_async()

            self._track_trace(var, changed)
        sources.columnconfigure(1, weight=1)

        snap = _safe_opt_get(app, "xuat_entries", None)
        n_warn = (
            int(snap.decode_warning_count() or 0)
            if snap is not None and hasattr(snap, "decode_warning_count")
            else 0
        )
        incomplete = bool(snap is not None and not getattr(snap, "complete", True))
        if n_warn > 0 or incomplete:
            ttk.Button(
                sources,
                text=(f"⚠ View Scan Report ({n_warn} corrupt skipped)" if n_warn > 0 else "⚠ View Scan Report"),
                style="Small.TButton",
                command=lambda: xuat_cache.open_scan_report(app, parent=self.window),
            ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))

        self._button_grid(
            body,
            "TRANSLATION & XUAT TOOLS",
            (
                ("Open MTL Drawer", lambda: app._open_side_drawer("mtl")),
                ("Open AI Prompt Drawer", lambda: app._open_side_drawer("ai_prompt")),
                ("XUAT Cleanup & Archive Settings...", app._on_xuat_cleanup_settings_dialog),
                ("Apply Translation from Clipboard...", app.on_apply_translation_clipboard),
                ("Copy AI Translation Prompt", app.on_copy_ai_prompt),
            ),
            columns=2,
            pady_top=4,
        )
        ttk.Separator(body, orient="horizontal").pack(fill="x", pady=10)
        self._role(
            tk.Label(body, text="ENABLED MTL ENGINES (MTL Drawer Card Visibility)", bg=theme["bg_panel"], fg=theme["misora_pink"], font=("Segoe UI", 9, "bold")),
            "accent",
        ).pack(anchor="w", pady=(0, 2))
        self._role(
            tk.Label(
                body,
                text="Controls which cards appear in the right MTL Drawer. Provider endpoints and S1 consent are configured below.",
                bg=theme["bg_panel"],
                fg=theme["fg_muted"],
                font=("Segoe UI", 8),
                anchor="w",
                justify="left",
                wraplength=540,
            ),
            "fg_muted",
        ).pack(fill="x", pady=(0, 4))
        eng_grid = self._role(tk.Frame(body, bg=theme["bg_panel"]), "panel")
        eng_grid.pack(fill="x", pady=(0, 6))
        for col in range(2):
            eng_grid.grid_columnconfigure(col, weight=1, uniform="mtl_eng")
        for idx, (name, variable) in enumerate(getattr(app, "_mtl_drawer_engine_vars", {}).items()):
            r, c = divmod(idx, 2)
            ttk.Checkbutton(
                eng_grid, text=name, variable=variable,
                command=lambda key=name: app._on_mtl_drawer_engine_toggled(key),
            ).grid(row=r, column=c, sticky="w", padx=(0 if c == 0 else 8, 4), pady=2)
        safety = getattr(app, "var_xuat_safety_backup", None)
        if safety is not None:
            ttk.Checkbutton(
                body, text="Automatically back up XUAT files before cleanup edits",
                variable=safety, command=app._on_toggle_xuat_safety_backup,
            ).pack(anchor="w", pady=(6, 4))

        self._build_mtl_providers_section(body)
        self._build_mecab_section(body)
        self._build_glossary_section(body)
        self._bind_scoped_mousewheel(canvas, body)

    def _build_mtl_providers_section(self, body: tk.Frame) -> None:
        """Build unified inline MTL engine configuration notebook inside scrollable Options."""
        app = self.app
        if app is None:
            return
        theme = app.theme
        fg_panel = best_contrast_fg(theme["bg_panel"], theme["fg_text"], "#ffffff")
        fg_editor = best_contrast_fg(theme["bg_editor"], theme["fg_text"], "#ffffff")

        saved_cfg = _safe_opt_get(app, "mtl_config", None)
        if not isinstance(saved_cfg, MTLConfig):
            saved_cfg = MTLConfig()
        self._mtl_saved_snapshot_cfg = MTLConfig.from_dict(saved_cfg.to_dict())

        def _split_dpapi(val: str) -> tuple[str, str, bool]:
            raw = val or ""
            if raw.startswith("dpapi:"):
                return "", raw, True
            return raw, "", False

        deepl_disp, self._mtl_preserved_deepl_dpapi, self._mtl_deepl_unresolved = _split_dpapi(saved_cfg.deepl_api_key)
        llm_disp, self._mtl_preserved_llm_dpapi, self._mtl_llm_unresolved = _split_dpapi(saved_cfg.llm_api_key)
        custom_disp, self._mtl_preserved_custom_dpapi, self._mtl_custom_unresolved = _split_dpapi(
            getattr(saved_cfg, "custom_offline_http_token", "")
        )
        self._mtl_custom_token_cleared = False
        self._mtl_llm_system_prompt_draft = getattr(saved_cfg, "llm_system_prompt", DEFAULT_LLM_PROMPT)
        self._mtl_suppress_auto_clear = True

        sec = ttk.LabelFrame(body, text="MTL Engines & Providers", padding=(8, 6))
        sec.pack(fill="x", pady=(8, 6))

        # Shared controls row
        row_shared = self._role(tk.Frame(sec, bg=theme["bg_panel"]), "panel")
        row_shared.pack(fill="x", pady=(0, 4))
        self._role(
            tk.Label(row_shared, text="Active Engine:", bg=theme["bg_panel"], fg=fg_panel, font=("Segoe UI", 9, "bold")),
            "fg_text",
        ).pack(side="left")
        self._mtl_vars["active_engine"] = tk.StringVar(master=self.window, value=saved_cfg.active_engine)
        ttk.Combobox(
            row_shared,
            textvariable=self._mtl_vars["active_engine"],
            values=MTL_ENGINES,
            state="readonly",
            width=22,
        ).pack(side="left", padx=(4, 10))
        self._role(tk.Label(row_shared, text="From:", bg=theme["bg_panel"], fg=theme["fg_muted"]), "fg_muted").pack(side="left")
        self._mtl_vars["src_lang"] = tk.StringVar(master=self.window, value=saved_cfg.src_lang)
        tk.Entry(row_shared, textvariable=self._mtl_vars["src_lang"], width=5, bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid").pack(side="left", padx=(2, 6))
        self._role(tk.Label(row_shared, text="To:", bg=theme["bg_panel"], fg=theme["fg_muted"]), "fg_muted").pack(side="left")
        self._mtl_vars["tgt_lang"] = tk.StringVar(master=self.window, value=saved_cfg.tgt_lang)
        tk.Entry(row_shared, textvariable=self._mtl_vars["tgt_lang"], width=5, bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid").pack(side="left", padx=(2, 10))
        self._role(tk.Label(row_shared, text="Timeout (s):", bg=theme["bg_panel"], fg=theme["fg_muted"]), "fg_muted").pack(side="left")
        self._mtl_vars["timeout_sec"] = tk.StringVar(master=self.window, value=str(saved_cfg.timeout_sec))
        ttk.Spinbox(row_shared, from_=3.0, to=60.0, increment=1.0, textvariable=self._mtl_vars["timeout_sec"], width=5).pack(side="left", padx=(2, 0))

        row_flags = self._role(tk.Frame(sec, bg=theme["bg_panel"]), "panel")
        row_flags.pack(fill="x", pady=(0, 6))
        self._mtl_vars["protect_tags"] = tk.BooleanVar(master=self.window, value=bool(saved_cfg.protect_tags))
        ttk.Checkbutton(
            row_flags,
            text="Shield NGUI / Ruby tags & {playername}",
            variable=self._mtl_vars["protect_tags"],
        ).pack(side="left", padx=(0, 12))
        self._mtl_vars["use_xuat_cache"] = tk.BooleanVar(master=self.window, value=bool(saved_cfg.use_xuat_cache))
        ttk.Checkbutton(
            row_flags,
            text="Use XUAT Cache lookup before external MTL",
            variable=self._mtl_vars["use_xuat_cache"],
        ).pack(side="left")

        nb = ttk.Notebook(sec)
        nb.pack(fill="x", pady=(2, 2))
        self._mtl_engine_notebook = nb
        self._mtl_tab_frames = {}
        for tab_label, _eng_id in _MTL_TAB_SPECS:
            tf = self._role(tk.Frame(nb, bg=theme["bg_panel"], padx=8, pady=8), "panel")
            nb.add(tf, text=tab_label)
            self._mtl_tab_frames[tab_label] = tf

        # Google tab
        tf_g = self._mtl_tab_frames["Google"]
        self._role(
            tk.Label(
                tf_g,
                text="Free Google Translate endpoint (no API key required).",
                bg=theme["bg_panel"],
                fg=theme["fg_muted"],
                anchor="w",
            ),
            "fg_muted",
        ).pack(anchor="w")

        # DeepL tab
        tf_d = self._mtl_tab_frames["DeepL"]
        r_dp = self._role(tk.Frame(tf_d, bg=theme["bg_panel"]), "panel")
        r_dp.pack(fill="x", pady=2)
        self._role(tk.Label(r_dp, text="Auth Key:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
        self._mtl_vars["deepl_api_key"] = tk.StringVar(master=self.window, value=deepl_disp)
        ent_dp = tk.Entry(r_dp, textvariable=self._mtl_vars["deepl_api_key"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid", show="*")
        ent_dp.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self._mtl_vars["show_deepl_key"] = tk.BooleanVar(master=self.window, value=False)
        ttk.Checkbutton(
            r_dp,
            text="Show",
            variable=self._mtl_vars["show_deepl_key"],
            command=lambda: ent_dp.configure(show="" if self._mtl_vars["show_deepl_key"].get() else "*"),
        ).pack(side="left")
        if self._mtl_deepl_unresolved:
            self._role(
                tk.Label(
                    tf_d,
                    text="Stored DPAPI DeepL key cannot be decrypted here. Enter a new key to replace (existing ciphertext preserved).",
                    bg=theme["bg_panel"],
                    fg=theme.get("accent_yellow", "#f57c00"),
                    font=("Segoe UI", 8),
                    anchor="w",
                    wraplength=500,
                    justify="left",
                ),
                "fg_muted",
            ).pack(anchor="w", pady=(2, 0))
        self._mtl_vars["deepl_use_pro"] = tk.BooleanVar(master=self.window, value=bool(saved_cfg.deepl_use_pro))
        ttk.Checkbutton(
            tf_d,
            text="Use DeepL Pro endpoint (api.deepl.com)",
            variable=self._mtl_vars["deepl_use_pro"],
        ).pack(anchor="w", pady=(4, 0))

        # Local / Sugoi tab
        tf_s = self._mtl_tab_frames["Local / Sugoi"]
        r_s = self._role(tk.Frame(tf_s, bg=theme["bg_panel"]), "panel")
        r_s.pack(fill="x", pady=2)
        self._role(tk.Label(r_s, text="Server URL:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
        self._mtl_vars["local_mtl_url"] = tk.StringVar(master=self.window, value=saved_cfg.local_mtl_url)
        tk.Entry(r_s, textvariable=self._mtl_vars["local_mtl_url"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid").pack(side="left", fill="x", expand=True)
        self._role(
            tk.Label(
                tf_s,
                text="Sugoi v4 / YOJET: http://127.0.0.1:14366 | LibreTranslate: http://127.0.0.1:5000/translate (loopback IP only).",
                bg=theme["bg_panel"],
                fg=theme["fg_muted"],
                font=("Segoe UI", 8),
                anchor="w",
                wraplength=520,
                justify="left",
            ),
            "fg_muted",
        ).pack(anchor="w", pady=(2, 2))
        self._mtl_vars["local_mtl_trusted"] = tk.BooleanVar(
            master=self.window,
            value=bool(saved_cfg.local_mtl_trusted and saved_cfg.local_mtl_trusted_url.strip() == saved_cfg.local_mtl_url.strip()),
        )
        ttk.Checkbutton(
            tf_s,
            text="Trust this loopback endpoint (required S1 consent before Local / Sugoi I/O)",
            variable=self._mtl_vars["local_mtl_trusted"],
        ).pack(anchor="w")

        # Custom HTTP tab
        tf_c = self._mtl_tab_frames["Custom HTTP"]
        r_c1 = self._role(tk.Frame(tf_c, bg=theme["bg_panel"]), "panel")
        r_c1.pack(fill="x", pady=2)
        self._role(tk.Label(r_c1, text="Endpoint URL:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
        self._mtl_vars["custom_offline_http_url"] = tk.StringVar(
            master=self.window,
            value=getattr(saved_cfg, "custom_offline_http_url", "http://127.0.0.1:8080/translate"),
        )
        tk.Entry(r_c1, textvariable=self._mtl_vars["custom_offline_http_url"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid").pack(side="left", fill="x", expand=True)
        r_c2 = self._role(tk.Frame(tf_c, bg=theme["bg_panel"]), "panel")
        r_c2.pack(fill="x", pady=2)
        self._role(tk.Label(r_c2, text="Bearer Token:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
        self._mtl_vars["custom_offline_http_token"] = tk.StringVar(master=self.window, value=custom_disp)
        ent_ct = tk.Entry(r_c2, textvariable=self._mtl_vars["custom_offline_http_token"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid", show="*")
        ent_ct.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self._mtl_vars["show_custom_token"] = tk.BooleanVar(master=self.window, value=False)
        ttk.Checkbutton(
            r_c2,
            text="Show",
            variable=self._mtl_vars["show_custom_token"],
            command=lambda: ent_ct.configure(show="" if self._mtl_vars["show_custom_token"].get() else "*"),
        ).pack(side="left")
        if self._mtl_custom_unresolved:
            def _clear_custom_dpapi() -> None:
                self._mtl_custom_token_cleared = True
                self._mtl_preserved_custom_dpapi = ""
                self._mtl_custom_unresolved = False
                self._mtl_vars["custom_offline_http_token"].set("")
                self._sync_mtl_action_bar()

            self._mtl_btn_clear_custom_dpapi = ttk.Button(r_c2, text="Clear", style="Small.TButton", command=_clear_custom_dpapi)
            self._mtl_btn_clear_custom_dpapi.pack(side="left", padx=(4, 0))
            self._mtl_lbl_custom_dpapi_warn = self._role(
                tk.Label(
                    tf_c,
                    text="Stored DPAPI bearer token cannot be decrypted here. Enter a new token or click Clear.",
                    bg=theme["bg_panel"],
                    fg=theme.get("accent_yellow", "#f57c00"),
                    font=("Segoe UI", 8),
                    anchor="w",
                    wraplength=520,
                    justify="left",
                ),
                "fg_muted",
            )
            self._mtl_lbl_custom_dpapi_warn.pack(anchor="w", pady=(2, 0))
        elif sys.platform != "win32":
            self._role(
                tk.Label(
                    tf_c,
                    text="Non-Windows: bearer token is kept in memory for this session only.",
                    bg=theme["bg_panel"],
                    fg=theme["fg_muted"],
                    font=("Segoe UI", 8),
                    anchor="w",
                ),
                "fg_muted",
            ).pack(anchor="w", pady=(2, 0))
        self._mtl_vars["custom_offline_http_trusted"] = tk.BooleanVar(
            master=self.window,
            value=bool(
                getattr(saved_cfg, "custom_offline_http_trusted", False)
                and getattr(saved_cfg, "custom_offline_http_trusted_url", "").strip()
                == getattr(saved_cfg, "custom_offline_http_url", "").strip()
            ),
        )
        ttk.Checkbutton(
            tf_c,
            text="Trust this Custom Offline HTTP loopback endpoint (required S1 consent)",
            variable=self._mtl_vars["custom_offline_http_trusted"],
        ).pack(anchor="w", pady=(4, 0))

        # ATLAS V14 tab
        tf_a = self._mtl_tab_frames["ATLAS V14"]
        r_a1 = self._role(tk.Frame(tf_a, bg=theme["bg_panel"]), "panel")
        r_a1.pack(fill="x", pady=2)
        self._role(tk.Label(r_a1, text="32-bit Python:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
        self._mtl_vars["atlas_python32_path"] = tk.StringVar(master=self.window, value=getattr(saved_cfg, "atlas_python32_path", ""))
        ent_ap = tk.Entry(r_a1, textvariable=self._mtl_vars["atlas_python32_path"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid")
        ent_ap.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ent_ap.bind("<FocusOut>", lambda _e: self._normalize_and_validate_mtl_atlas(apply_norm=True))
        ttk.Button(r_a1, text="Browse...", style="Small.TButton", command=self._on_mtl_browse_atlas_py).pack(side="left")

        r_a2 = self._role(tk.Frame(tf_a, bg=theme["bg_panel"]), "panel")
        r_a2.pack(fill="x", pady=2)
        self._role(tk.Label(r_a2, text="ATLAS Folder:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
        self._mtl_vars["atlas_dll_dir"] = tk.StringVar(master=self.window, value=getattr(saved_cfg, "atlas_dll_dir", ""))
        ent_ad = tk.Entry(r_a2, textvariable=self._mtl_vars["atlas_dll_dir"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid")
        ent_ad.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ent_ad.bind("<FocusOut>", lambda _e: self._normalize_and_validate_mtl_atlas(apply_norm=True))
        ttk.Button(r_a2, text="Browse...", style="Small.TButton", command=self._on_mtl_browse_atlas_dir).pack(side="left", padx=(0, 4))
        self._mtl_atlas_detect_btn = ttk.Button(r_a2, text="Auto-Detect", style="Small.TButton", command=self._on_mtl_atlas_auto_detect)
        self._mtl_atlas_detect_btn.pack(side="left")

        self._mtl_atlas_val_label = self._role(
            tk.Label(
                tf_a,
                text="",
                bg=theme["bg_panel"],
                fg=theme["fg_muted"],
                font=("Segoe UI", 8),
                anchor="w",
                justify="left",
                wraplength=520,
            ),
            "fg_muted",
        )
        self._mtl_atlas_val_label.pack(anchor="w", pady=(2, 2))
        cur_atlas_ident = canonical_atlas_identity(
            getattr(saved_cfg, "atlas_python32_path", ""),
            getattr(saved_cfg, "atlas_dll_dir", ""),
        )
        self._mtl_vars["atlas_trusted"] = tk.BooleanVar(
            master=self.window,
            value=bool(
                getattr(saved_cfg, "atlas_trusted", False)
                and cur_atlas_ident
                and getattr(saved_cfg, "atlas_trusted_identity", "").strip() == cur_atlas_ident
            ),
        )
        ttk.Checkbutton(
            tf_a,
            text="Trust and authorize launching this 32-bit ATLAS V14 bridge worker",
            variable=self._mtl_vars["atlas_trusted"],
        ).pack(anchor="w", pady=(2, 2))
        self._role(
            tk.Label(
                tf_a,
                text="Disclosure: Unsandboxed 32-bit Python worker under your Windows user account (stdio pipes, Job Object kill-on-close, 300s idle timeout).",
                bg=theme["bg_panel"],
                fg=theme["fg_muted"],
                font=("Segoe UI", 8),
                anchor="w",
                justify="left",
                wraplength=520,
            ),
            "fg_muted",
        ).pack(anchor="w")

        # LLM / OpenAI tab
        tf_l = self._mtl_tab_frames["LLM / OpenAI"]
        r_l1 = self._role(tk.Frame(tf_l, bg=theme["bg_panel"]), "panel")
        r_l1.pack(fill="x", pady=2)
        self._role(tk.Label(r_l1, text="Base URL:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
        self._mtl_vars["llm_base_url"] = tk.StringVar(master=self.window, value=saved_cfg.llm_base_url)
        tk.Entry(r_l1, textvariable=self._mtl_vars["llm_base_url"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid").pack(side="left", fill="x", expand=True)
        r_l2 = self._role(tk.Frame(tf_l, bg=theme["bg_panel"]), "panel")
        r_l2.pack(fill="x", pady=2)
        self._role(tk.Label(r_l2, text="Model:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
        self._mtl_vars["llm_model"] = tk.StringVar(master=self.window, value=saved_cfg.llm_model)
        tk.Entry(r_l2, textvariable=self._mtl_vars["llm_model"], width=22, bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid").pack(side="left", padx=(0, 8))
        self._role(tk.Label(r_l2, text="API Key:", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
        self._mtl_vars["llm_api_key"] = tk.StringVar(master=self.window, value=llm_disp)
        tk.Entry(r_l2, textvariable=self._mtl_vars["llm_api_key"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid", show="*").pack(side="left", fill="x", expand=True, padx=(4, 0))
        if self._mtl_llm_unresolved:
            self._role(
                tk.Label(
                    tf_l,
                    text="Stored DPAPI LLM key cannot be decrypted here. Enter a new key to replace (existing ciphertext preserved).",
                    bg=theme["bg_panel"],
                    fg=theme.get("accent_yellow", "#f57c00"),
                    font=("Segoe UI", 8),
                    anchor="w",
                    wraplength=520,
                    justify="left",
                ),
                "fg_muted",
            ).pack(anchor="w", pady=(2, 0))
        r_l3 = self._role(tk.Frame(tf_l, bg=theme["bg_panel"]), "panel")
        r_l3.pack(fill="x", pady=(4, 0))
        ttk.Button(
            r_l3,
            text="Edit LLM System Prompt...",
            style="Small.TButton",
            command=self._on_edit_mtl_llm_prompt,
        ).pack(side="left")
        self._role(
            tk.Label(
                r_l3,
                text="Note: Test Connection sends the configured system prompt.",
                bg=theme["bg_panel"],
                fg=theme["fg_muted"],
                font=("Segoe UI", 8),
                anchor="w",
            ),
            "fg_muted",
        ).pack(side="left", padx=(8, 0))

        self._mtl_last_local_url = self._mtl_vars["local_mtl_url"].get().strip()
        self._mtl_last_custom_url = self._mtl_vars["custom_offline_http_url"].get().strip()
        self._mtl_last_atlas_ident = canonical_atlas_identity(
            self._mtl_vars["atlas_python32_path"].get(),
            self._mtl_vars["atlas_dll_dir"].get(),
        )

        def _on_local_edit(*_a: Any) -> None:
            if self._mtl_suppress_auto_clear or self._closing or not self._mtl_vars:
                return
            cur = self._mtl_vars["local_mtl_url"].get().strip()
            if cur != self._mtl_last_local_url:
                self._mtl_last_local_url = cur
                if self._mtl_vars["local_mtl_trusted"].get():
                    self._mtl_vars["local_mtl_trusted"].set(False)
            self._sync_mtl_action_bar()

        def _on_custom_edit(*_a: Any) -> None:
            if self._mtl_suppress_auto_clear or self._closing or not self._mtl_vars:
                return
            cur = self._mtl_vars["custom_offline_http_url"].get().strip()
            if cur != self._mtl_last_custom_url:
                self._mtl_last_custom_url = cur
                if self._mtl_vars["custom_offline_http_trusted"].get():
                    self._mtl_vars["custom_offline_http_trusted"].set(False)
            self._sync_mtl_action_bar()

        def _on_custom_tok(*_a: Any) -> None:
            if self._mtl_suppress_auto_clear or self._closing or not self._mtl_vars:
                return
            if self._mtl_vars["custom_offline_http_token"].get().strip():
                self._mtl_custom_token_cleared = False
            self._sync_mtl_action_bar()

        def _on_atlas_edit(*_a: Any) -> None:
            if self._mtl_suppress_auto_clear or self._closing or not self._mtl_vars:
                return
            cur = canonical_atlas_identity(
                self._mtl_vars["atlas_python32_path"].get(),
                self._mtl_vars["atlas_dll_dir"].get(),
            )
            if cur != self._mtl_last_atlas_ident:
                self._mtl_last_atlas_ident = cur
                if self._mtl_vars["atlas_trusted"].get():
                    self._mtl_vars["atlas_trusted"].set(False)
            self._schedule_mtl_atlas_validation()
            self._sync_mtl_action_bar()

        self._track_trace(self._mtl_vars["local_mtl_url"], _on_local_edit)
        self._track_trace(self._mtl_vars["custom_offline_http_url"], _on_custom_edit)
        self._track_trace(self._mtl_vars["custom_offline_http_token"], _on_custom_tok)
        self._track_trace(self._mtl_vars["atlas_python32_path"], _on_atlas_edit)
        self._track_trace(self._mtl_vars["atlas_dll_dir"], _on_atlas_edit)
        for key in (
            "active_engine", "src_lang", "tgt_lang", "timeout_sec", "protect_tags", "use_xuat_cache",
            "deepl_api_key", "deepl_use_pro", "local_mtl_trusted", "custom_offline_http_trusted",
            "atlas_trusted", "llm_base_url", "llm_model", "llm_api_key",
        ):
            self._track_trace(self._mtl_vars[key], lambda *_a: self._sync_mtl_action_bar())

        nb.bind("<<NotebookTabChanged>>", lambda _e: self._on_mtl_tab_changed())
        init_tab = _MTL_ENGINE_TO_TAB.get(saved_cfg.active_engine)
        if init_tab and init_tab in self._mtl_tab_frames:
            try:
                nb.select(self._mtl_tab_frames[init_tab])
            except Exception:
                pass
        self._mtl_suppress_auto_clear = False
        self._normalize_and_validate_mtl_atlas(apply_norm=False)
        self._sync_mtl_action_bar()

    def _on_mtl_tab_changed(self) -> None:
        if self._closing:
            return
        self._mtl_test_seq = int(_safe_opt_get(self, "_mtl_test_seq", 0) or 0) + 1
        self._mtl_test_running = False
        ev = _safe_opt_get(self, "_mtl_test_cancel", None)
        self._mtl_test_cancel = None
        if ev is not None:
            try:
                ev.set()
            except Exception:
                pass
        self._sync_mtl_action_bar()

    def _on_edit_mtl_llm_prompt(self) -> None:
        if self._closing or self.window is None:
            return
        def _apply_draft(edited: str) -> None:
            if not self._closing:
                self._mtl_llm_system_prompt_draft = edited
                self._sync_mtl_action_bar()
        AIPromptSettingsDialog(
            self.window,
            draft_prompt=self._mtl_llm_system_prompt_draft,
            on_save_prompt=_apply_draft,
        )

    def _on_mtl_browse_atlas_py(self) -> None:
        if self._closing or self.window is None or not self._mtl_vars:
            return
        fd = resolve_legacy_symbol("filedialog", filedialog)
        chosen = fd.askopenfilename(
            parent=self.window,
            title="Select 32-bit Python Executable (python.exe)",
            filetypes=[("Python Executable", "python.exe"), ("Executables", "*.exe"), ("All Files", "*.*")],
        )
        if chosen:
            self._mtl_vars["atlas_python32_path"].set(str(chosen))
            self._normalize_and_validate_mtl_atlas(apply_norm=True)

    def _on_mtl_browse_atlas_dir(self) -> None:
        if self._closing or self.window is None or not self._mtl_vars:
            return
        fd = resolve_legacy_symbol("filedialog", filedialog)
        chosen = fd.askdirectory(
            parent=self.window,
            title="Select ATLAS V14 Folder Containing AtleCont.dll",
        )
        if chosen:
            self._mtl_vars["atlas_dll_dir"].set(str(chosen))
            self._normalize_and_validate_mtl_atlas(apply_norm=True)

    def _schedule_mtl_atlas_validation(self) -> None:
        win = _safe_opt_get(self, "window", None)
        if self._closing or win is None:
            return
        prev = _safe_opt_get(self, "_mtl_atlas_validate_after_id", None)
        if prev is not None:
            try:
                win.after_cancel(prev)
            except Exception:
                pass
            self._mtl_atlas_validate_after_id = None
        try:
            if win.winfo_exists():
                self._mtl_atlas_validate_after_id = win.after(
                    150, lambda: self._normalize_and_validate_mtl_atlas(apply_norm=False)
                )
        except Exception:
            pass

    def _normalize_and_validate_mtl_atlas(self, *, apply_norm: bool = True) -> tuple[bool, bool]:
        """Normalize dir -> dir\\python.exe and validate inline; return (valid, identity_changed)."""
        self._mtl_atlas_validate_after_id = None
        if self._closing or not self._mtl_vars:
            return False, False
        raw_py = str(self._mtl_vars["atlas_python32_path"].get() or "")
        raw_dir = str(self._mtl_vars["atlas_dll_dir"].get() or "")
        norm_changed = False
        if apply_norm:
            norm_py, was_norm = normalize_atlas_python_path(raw_py)
            if was_norm and norm_py != raw_py:
                old_ident = canonical_atlas_identity(raw_py, raw_dir)
                new_ident = canonical_atlas_identity(norm_py, raw_dir)
                norm_changed = (old_ident != new_ident)
                self._mtl_vars["atlas_python32_path"].set(norm_py)
                raw_py = norm_py
                if norm_changed and self._mtl_vars["atlas_trusted"].get():
                    self._mtl_vars["atlas_trusted"].set(False)
        ok, _norm_py, msg = validate_atlas_draft_inline(raw_py, raw_dir)
        lbl = _safe_opt_get(self, "_mtl_atlas_val_label", None)
        if lbl is not None:
            try:
                if lbl.winfo_exists():
                    self._role(lbl, "status_ok" if ok else "fg_muted")
                    lbl.configure(text=msg)
                    self._refresh_modal_theme()
            except Exception:
                pass
        return ok, norm_changed

    def _on_mtl_atlas_auto_detect(self) -> None:
        win = _safe_opt_get(self, "window", None)
        if self._closing or win is None or self._mtl_atlas_detect_running:
            return
        self._mtl_atlas_detect_seq += 1
        seq = self._mtl_atlas_detect_seq
        self._mtl_atlas_detect_running = True
        btn = _safe_opt_get(self, "_mtl_atlas_detect_btn", None)
        if btn is not None:
            try:
                btn.configure(state="disabled")
            except Exception:
                pass
        lbl = _safe_opt_get(self, "_mtl_atlas_val_label", None)
        if lbl is not None:
            try:
                lbl.configure(text="Scanning for 32-bit Python & ATLAS V14...")
            except Exception:
                pass
        result_queue: "queue.Queue[tuple[int, list[str], list[str], str]]" = queue.Queue(maxsize=1)
        threading.Thread(
            target=_run_mtl_atlas_detect_worker,
            args=(result_queue, seq),
            name="MisoraAtlasOptionsDetect",
            daemon=True,
        ).start()

        def _poll() -> None:
            self._mtl_atlas_detect_after_id = None
            if self._closing or seq != self._mtl_atlas_detect_seq or _safe_opt_get(self, "window", None) is None:
                return
            try:
                rseq, py_cands, dir_cands, err = result_queue.get_nowait()
            except queue.Empty:
                try:
                    if self.window is not None and self.window.winfo_exists():
                        self._mtl_atlas_detect_after_id = self.window.after(50, _poll)
                except Exception:
                    self._mtl_atlas_detect_running = False
                return
            if rseq != seq:
                return
            self._mtl_atlas_detect_running = False
            b = _safe_opt_get(self, "_mtl_atlas_detect_btn", None)
            if b is not None:
                try:
                    if b.winfo_exists():
                        b.configure(state="normal")
                except Exception:
                    pass
            if err:
                l = _safe_opt_get(self, "_mtl_atlas_val_label", None)
                if l is not None:
                    try:
                        self._role(l, "status_error")
                        l.configure(text=f"Auto-Detect failed: {err}")
                    except Exception:
                        pass
                return
            if py_cands:
                self._mtl_vars["atlas_python32_path"].set(py_cands[0])
            if dir_cands:
                self._mtl_vars["atlas_dll_dir"].set(dir_cands[0])
            # Strict S1 invariant: Auto-Detect NEVER auto-grants trust.
            if py_cands or dir_cands:
                self._normalize_and_validate_mtl_atlas(apply_norm=True)
                l = _safe_opt_get(self, "_mtl_atlas_val_label", None)
                if l is not None:
                    try:
                        l.configure(text=f"{l.cget('text')} Confirm Trust before saving or testing.")
                    except Exception:
                        pass
            else:
                l = _safe_opt_get(self, "_mtl_atlas_val_label", None)
                if l is not None:
                    try:
                        l.configure(text="No valid 32-bit Python or ATLAS V14 installation detected.")
                    except Exception:
                        pass
            self._sync_mtl_action_bar()

        try:
            self._mtl_atlas_detect_after_id = win.after(50, _poll)
        except Exception:
            self._mtl_atlas_detect_running = False

    def _build_mtl_draft_config(self) -> MTLConfig:
        app = self.app
        base_cfg = _safe_opt_get(app, "mtl_config", None) if app is not None else None
        if not isinstance(base_cfg, MTLConfig):
            base_cfg = MTLConfig()
        cfg = MTLConfig.from_dict(base_cfg.to_dict())
        cfg.active_engine = str(self._mtl_vars["active_engine"].get() or "Google")
        cfg.src_lang = str(self._mtl_vars["src_lang"].get() or "").strip() or "ja"
        cfg.tgt_lang = str(self._mtl_vars["tgt_lang"].get() or "").strip() or "en"

        raw_deepl = str(self._mtl_vars["deepl_api_key"].get() or "").strip()
        cfg.deepl_api_key = (
            self._mtl_preserved_deepl_dpapi if (self._mtl_deepl_unresolved and not raw_deepl) else raw_deepl
        )
        cfg.deepl_use_pro = bool(self._mtl_vars["deepl_use_pro"].get())

        cfg.local_mtl_url = str(self._mtl_vars["local_mtl_url"].get() or "").strip()
        cfg.local_mtl_trusted = bool(self._mtl_vars["local_mtl_trusted"].get()) and bool(cfg.local_mtl_url)
        cfg.local_mtl_trusted_url = cfg.local_mtl_url if cfg.local_mtl_trusted else ""

        cfg.custom_offline_http_url = str(self._mtl_vars["custom_offline_http_url"].get() or "").strip()
        raw_custom_tok = str(self._mtl_vars["custom_offline_http_token"].get() or "").strip()
        if self._mtl_custom_token_cleared and not raw_custom_tok:
            cfg.custom_offline_http_token = ""
        elif self._mtl_custom_unresolved and not raw_custom_tok:
            cfg.custom_offline_http_token = self._mtl_preserved_custom_dpapi
        else:
            cfg.custom_offline_http_token = raw_custom_tok
        cfg.custom_offline_http_trusted = (
            bool(self._mtl_vars["custom_offline_http_trusted"].get()) and bool(cfg.custom_offline_http_url)
        )
        cfg.custom_offline_http_trusted_url = cfg.custom_offline_http_url if cfg.custom_offline_http_trusted else ""

        cfg.atlas_python32_path = str(self._mtl_vars["atlas_python32_path"].get() or "").strip()
        cfg.atlas_dll_dir = str(self._mtl_vars["atlas_dll_dir"].get() or "").strip()
        atlas_ident = canonical_atlas_identity(cfg.atlas_python32_path, cfg.atlas_dll_dir)
        cfg.atlas_trusted = bool(self._mtl_vars["atlas_trusted"].get()) and bool(atlas_ident)
        cfg.atlas_trusted_identity = atlas_ident if cfg.atlas_trusted else ""

        cfg.llm_base_url = str(self._mtl_vars["llm_base_url"].get() or "").strip()
        raw_llm = str(self._mtl_vars["llm_api_key"].get() or "").strip()
        cfg.llm_api_key = self._mtl_preserved_llm_dpapi if (self._mtl_llm_unresolved and not raw_llm) else raw_llm
        cfg.llm_model = str(self._mtl_vars["llm_model"].get() or "").strip() or "qwen2.5:7b"
        cfg.llm_system_prompt = self._mtl_llm_system_prompt_draft

        cfg.protect_tags = bool(self._mtl_vars["protect_tags"].get())
        cfg.use_xuat_cache = bool(self._mtl_vars["use_xuat_cache"].get())
        try:
            cfg.timeout_sec = max(3.0, min(60.0, float(self._mtl_vars["timeout_sec"].get())))
        except Exception:
            cfg.timeout_sec = base_cfg.timeout_sec
        return cfg

    def _mtl_has_unsaved_edits(self) -> bool:
        snap = _safe_opt_get(self, "_mtl_saved_snapshot_cfg", None)
        if snap is None or not self._mtl_vars:
            return False
        try:
            return self._build_mtl_draft_config().to_dict(secure=False) != snap.to_dict(secure=False)
        except Exception:
            return True

    def _mtl_tab_test_gate_reason(self, tab_engine_id: str) -> Optional[str]:
        """Validate the currently selected engine tab (raw URL pre-strip, all-3 DPAPI, S1 trust)."""
        if not self._mtl_vars:
            return "MTL settings not loaded."
        if tab_engine_id == "DeepL":
            raw_k = str(self._mtl_vars["deepl_api_key"].get() or "").strip()
            if self._mtl_deepl_unresolved and not raw_k:
                return "Stored DeepL DPAPI key cannot be decrypted here. Enter a new key before testing."
        elif tab_engine_id == "LLM / OpenAI":
            raw_k = str(self._mtl_vars["llm_api_key"].get() or "").strip()
            if self._mtl_llm_unresolved and not raw_k:
                return "Stored LLM DPAPI key cannot be decrypted here. Enter a new key before testing."
        elif tab_engine_id == "Custom Offline HTTP":
            raw_tok = str(self._mtl_vars["custom_offline_http_token"].get() or "").strip()
            if self._mtl_custom_unresolved and not raw_tok:
                return "Stored Custom Offline HTTP DPAPI token cannot be decrypted here. Enter a new token or click Clear."
            try:
                validate_offline_loopback_url(str(self._mtl_vars["custom_offline_http_url"].get() or ""))
            except ValueError as exc:
                return str(exc)
            if not self._mtl_vars["custom_offline_http_trusted"].get():
                return "Check Trust before testing Custom Offline HTTP."
        elif tab_engine_id == "Local / Sugoi":
            try:
                validate_offline_loopback_url(str(self._mtl_vars["local_mtl_url"].get() or ""))
            except ValueError as exc:
                return str(exc)
            if not self._mtl_vars["local_mtl_trusted"].get():
                return "Check Trust before testing Local / Sugoi."
        elif tab_engine_id == "ATLAS V14 (32-bit Bridge)":
            ok, _norm_py, msg = validate_atlas_draft_inline(
                str(self._mtl_vars["atlas_python32_path"].get() or ""),
                str(self._mtl_vars["atlas_dll_dir"].get() or ""),
            )
            if not ok:
                return msg
            if not self._mtl_vars["atlas_trusted"].get():
                return "Check Trust before testing ATLAS V14."
        return None

    def _set_mtl_status(self, text: str, *, role: str = "fg_muted") -> None:
        lbl = _safe_opt_get(self, "_mtl_status_label", None)
        if lbl is None:
            return
        try:
            if lbl.winfo_exists():
                self._role(lbl, role)
                lbl.configure(text=text)
                self._refresh_modal_theme()
        except Exception:
            pass

    def _sync_mtl_action_bar(self) -> None:
        if self._closing or not self._mtl_vars:
            return
        btn = _safe_opt_get(self, "_mtl_test_btn", None)
        if btn is None:
            return
        tab_eng = self._current_mtl_tab_engine_id()
        reason = self._mtl_tab_test_gate_reason(tab_eng)
        dirty = self._mtl_has_unsaved_edits()
        try:
            if btn.winfo_exists():
                btn.configure(text="Save & Test" if dirty else "Test Connection")
                btn.configure(state="disabled" if (reason or self._mtl_test_running) else "normal")
        except Exception:
            pass
        if reason:
            self._set_mtl_status(reason, role="fg_muted")
        elif not self._mtl_test_running:
            lbl = _safe_opt_get(self, "_mtl_status_label", None)
            if lbl is not None:
                try:
                    cur = str(lbl.cget("text") or "")
                    if "Trust" in cur or "DPAPI" in cur or "loopback" in cur.lower() or "required" in cur.lower():
                        self._set_mtl_status(
                            ("LLM probe sends configured system prompt." if tab_eng == "LLM / OpenAI" else ""),
                            role="fg_muted",
                        )
                except Exception:
                    pass

    def _save_mtl_settings(self) -> bool:
        app = self.app
        if self._closing or app is None or not self._mtl_vars:
            return False
        self._normalize_and_validate_mtl_atlas(apply_norm=True)
        prev_cfg = _safe_opt_get(app, "mtl_config", None)
        if not isinstance(prev_cfg, MTLConfig):
            prev_cfg = MTLConfig()
        draft = self._build_mtl_draft_config()
        ok, _changed = commit_mtl_config_transaction(
            app,
            prev_cfg,
            draft,
            on_persisted=self._cancel_mtl_background_tasks,
        )
        if not ok:
            self._set_mtl_status("Save aborted: preferences could not be written.", role="status_error")
            return False
        self._mtl_saved_snapshot_cfg = MTLConfig.from_dict(draft.to_dict())

        def _sync_dpapi(val: str) -> tuple[str, bool]:
            raw = val or ""
            return (raw, True) if raw.startswith("dpapi:") else ("", False)

        self._mtl_preserved_deepl_dpapi, self._mtl_deepl_unresolved = _sync_dpapi(draft.deepl_api_key)
        self._mtl_preserved_llm_dpapi, self._mtl_llm_unresolved = _sync_dpapi(draft.llm_api_key)
        self._mtl_preserved_custom_dpapi, self._mtl_custom_unresolved = _sync_dpapi(
            getattr(draft, "custom_offline_http_token", "")
        )
        self._mtl_custom_token_cleared = False
        if not self._mtl_custom_unresolved:
            for attr in ("_mtl_btn_clear_custom_dpapi", "_mtl_lbl_custom_dpapi_warn"):
                w = _safe_opt_get(self, attr, None)
                if w is not None:
                    try:
                        if w.winfo_exists():
                            w.pack_forget()
                    except Exception:
                        pass
        self._set_mtl_status(f"Saved MTL settings ({draft.active_engine}).", role="status_ok")
        self._sync_mtl_action_bar()
        return True

    def _on_mtl_save_or_test(self) -> None:
        app = self.app
        win = _safe_opt_get(self, "window", None)
        if self._closing or app is None or win is None or self._mtl_test_running:
            return
        tab_eng = self._current_mtl_tab_engine_id()
        if tab_eng == "ATLAS V14 (32-bit Bridge)":
            _valid, norm_changed = self._normalize_and_validate_mtl_atlas(apply_norm=True)
            if norm_changed:
                self._set_mtl_status(
                    "Path normalized to python.exe — confirm Trust explicitly before testing.",
                    role="fg_muted",
                )
                self._sync_mtl_action_bar()
                return
        reason = self._mtl_tab_test_gate_reason(tab_eng)
        if reason:
            self._set_mtl_status(reason, role="fg_muted")
            self._sync_mtl_action_bar()
            return
        if self._mtl_has_unsaved_edits():
            if not self._save_mtl_settings():
                return
        # Re-verify after commit (detached clone uses currently selected tab without changing Active Engine).
        committed = _safe_opt_get(app, "mtl_config", None)
        if not isinstance(committed, MTLConfig):
            return
        probe_cfg = MTLConfig.from_dict(committed.to_dict())
        probe_cfg.active_engine = tab_eng
        runtime_ref = _safe_opt_get(app, "_mtl_plugin_runtime", None)
        if tab_eng in OFFLINE_ENGINES:
            if runtime_ref is None:
                self._set_mtl_status(f"{tab_eng} requires an active plugin runtime and saved S1 consent.", role="status_error")
                return
            try:
                runtime_ref.require_consent(tab_eng, probe_cfg)
            except Exception as exc:
                self._set_mtl_status(str(exc), role="status_error")
                return

        self._cancel_mtl_background_tasks()
        self._mtl_test_running = True
        seq = self._mtl_test_seq
        cancel_ev = threading.Event()
        self._mtl_test_cancel = cancel_ev
        result_queue: "queue.Queue[tuple[int, bool, str]]" = queue.Queue(maxsize=1)
        xuat_snap = _safe_opt_get(app, "xuat_entries", None) if tab_eng == xuat_cache.ENGINE else None
        self._sync_mtl_action_bar()
        self._set_mtl_status(f"Testing {tab_eng}...", role="fg_muted")

        threading.Thread(
            target=_run_mtl_test_worker,
            args=(probe_cfg, xuat_snap, runtime_ref, cancel_ev, result_queue, seq),
            name="MisoraMtlOptionsTest",
            daemon=True,
        ).start()

        def _poll() -> None:
            self._mtl_test_after_id = None
            if self._closing or seq != self._mtl_test_seq or _safe_opt_get(self, "window", None) is None:
                return
            try:
                rseq, ok, msg = result_queue.get_nowait()
            except queue.Empty:
                try:
                    if self.window is not None and self.window.winfo_exists():
                        self._mtl_test_after_id = self.window.after(50, _poll)
                except Exception:
                    self._mtl_test_running = False
                return
            if rseq != seq:
                return
            self._mtl_test_running = False
            self._mtl_test_cancel = None
            self._sync_mtl_action_bar()
            self._set_mtl_status(msg, role="status_ok" if ok else "status_error")

        try:
            self._mtl_test_after_id = win.after(50, _poll)
        except Exception:
            self._mtl_test_running = False
            self._sync_mtl_action_bar()

    def _build_mecab_section(self, body: tk.Frame) -> None:
        """Build the cohesive MeCab Furigana (Render-Only) settings section inside MTL & XUAT."""
        app = self.app
        if app is None:
            return
        theme = app.theme
        committed = _committed_mecab_config(app)

        frame = ttk.LabelFrame(body, text="MeCab Furigana (Render-Only)", padding=(8, 6))
        frame.pack(fill="x", pady=(10, 6))

        self._mecab_suppress_draft_traces = True
        try:
            self._mecab_vars["backend"] = tk.StringVar(
                master=self.window,
                value=BACKEND_MODE_LABELS.get(committed.backend, BACKEND_MODE_LABELS["auto"]),
            )
            self._mecab_vars["render_style"] = tk.StringVar(
                master=self.window,
                value=RENDER_STYLE_LABELS.get(committed.render_style, RENDER_STYLE_LABELS["ruby"]),
            )
            self._mecab_vars["reading_target"] = tk.StringVar(
                master=self.window,
                value=READING_TARGET_LABELS.get(committed.reading_target, READING_TARGET_LABELS["hiragana"]),
            )
            self._mecab_vars["exe_path"] = tk.StringVar(master=self.window, value=committed.exe_path)
            self._mecab_vars["dic_dir"] = tk.StringVar(master=self.window, value=committed.dic_dir)
            self._mecab_vars["trusted"] = tk.BooleanVar(master=self.window, value=committed.is_exe_trusted)
        finally:
            self._mecab_suppress_draft_traces = False

        # Row 1: Backend + Python detection badge
        row_be = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
        row_be.pack(fill="x", pady=2)
        self._role(
            tk.Label(row_be, text="Backend:", width=16, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
            "fg_text",
        ).pack(side="left")
        cmb_be = ttk.Combobox(
            row_be,
            textvariable=self._mecab_vars["backend"],
            values=tuple(BACKEND_MODE_LABELS[m] for m in BACKEND_MODES),
            state="readonly",
            width=26,
        )
        cmb_be.pack(side="left", padx=(0, 8))
        self._track_tooltip(cmb_be, "Choose supervised local mecab.exe, Python fallback, or Auto")

        py_ok, py_name = detect_python_backend()
        py_badge_text = f"Python: {py_name} available" if py_ok else "Python: not installed"
        self._role(
            tk.Label(
                row_be,
                text=py_badge_text,
                bg=theme["bg_panel"],
                fg=theme["fg_muted"],
                font=("Segoe UI", 8, "bold" if py_ok else "normal"),
                anchor="w",
            ),
            "status_ok" if py_ok else "fg_muted",
        ).pack(side="left", fill="x", expand=True)

        # Row 2: Render Style + Reading Target
        row_fmt = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
        row_fmt.pack(fill="x", pady=2)
        self._role(
            tk.Label(row_fmt, text="Render Style:", width=16, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
            "fg_text",
        ).pack(side="left")
        cmb_style = ttk.Combobox(
            row_fmt,
            textvariable=self._mecab_vars["render_style"],
            values=tuple(RENDER_STYLE_LABELS[s] for s in RENDER_STYLES),
            state="readonly",
            width=18,
        )
        cmb_style.pack(side="left", padx=(0, 10))
        self._track_tooltip(cmb_style, "Above-Kanji Ruby (Dialogue + Raw Text) or Inline Parentheses (All Script uses Inline)")

        self._role(
            tk.Label(row_fmt, text="Reading:", anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
            "fg_text",
        ).pack(side="left", padx=(0, 4))
        cmb_target = ttk.Combobox(
            row_fmt,
            textvariable=self._mecab_vars["reading_target"],
            values=tuple(READING_TARGET_LABELS[t] for t in READING_TARGETS),
            state="readonly",
            width=12,
        )
        cmb_target.pack(side="left")
        self._track_tooltip(cmb_target, "Target display reading: Hiragana, Katakana, Romaji, or Wakati word spacing")

        # Row 3: mecab.exe path
        row_exe = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
        row_exe.pack(fill="x", pady=2)
        self._role(
            tk.Label(row_exe, text="mecab.exe Path:", width=16, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
            "fg_text",
        ).pack(side="left")
        ent_exe = ttk.Entry(row_exe, textvariable=self._mecab_vars["exe_path"])
        ent_exe.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self._track_tooltip(ent_exe, "Absolute non-reparse path to local mecab.exe")
        ttk.Button(
            row_exe, text="Browse...", style="Small.TButton", command=self._on_browse_mecab_exe,
        ).pack(side="left", padx=(0, 4))
        ttk.Button(
            row_exe, text="Clear", style="Small.TButton", command=lambda: self._mecab_vars["exe_path"].set(""),
        ).pack(side="left")

        # Row 4: Dictionary Dir (Optional)
        row_dic = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
        row_dic.pack(fill="x", pady=2)
        self._role(
            tk.Label(row_dic, text="Dictionary Dir:", width=16, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
            "fg_text",
        ).pack(side="left")
        ent_dic = ttk.Entry(row_dic, textvariable=self._mecab_vars["dic_dir"])
        ent_dic.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self._track_tooltip(ent_dic, "Optional dictionary folder containing sys.dic (leave blank to auto-discover mecabrc)")
        ttk.Button(
            row_dic, text="Browse...", style="Small.TButton", command=self._on_browse_mecab_dic,
        ).pack(side="left", padx=(0, 4))
        ttk.Button(
            row_dic, text="Clear", style="Small.TButton", command=lambda: self._mecab_vars["dic_dir"].set(""),
        ).pack(side="left")

        # Row 5: Explicit S1 Opt-In Trust Checkbox
        trust_cb = ttk.Checkbutton(
            frame,
            text="I trust this local mecab.exe & dictionary to run as a supervised background worker (DEC-26)",
            variable=self._mecab_vars["trusted"],
        )
        trust_cb.pack(anchor="w", pady=(6, 2))
        self._mecab_trust_cb = trust_cb
        self._track_tooltip(trust_cb, "Explicit opt-in bound to the exact mecab.exe and dictionary path (DEC-26 S1)")

        # Row 6: Verbatim Non-Sandbox Disclosure
        self._role(
            tk.Label(
                frame,
                text=NON_SANDBOX_DISCLOSURE,
                bg=theme["bg_panel"],
                fg=theme["fg_muted"],
                font=("Segoe UI", 8),
                anchor="w",
                justify="left",
                wraplength=540,
            ),
            "fg_muted",
        ).pack(fill="x", pady=(0, 6))

        # Row 7: Save + Save-gated Test + Status label
        row_act = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
        row_act.pack(fill="x", pady=(2, 2))
        self._mecab_save_btn = ttk.Button(
            row_act,
            text="Save MeCab Settings",
            style="Pink.TButton",
            command=self._save_mecab_settings,
        )
        self._mecab_save_btn.pack(side="left", padx=(0, 6))
        self._mecab_test_btn = ttk.Button(
            row_act,
            text="Test",
            style="Small.TButton",
            command=self._test_mecab_settings,
        )
        self._mecab_test_btn.pack(side="left", padx=(0, 8))
        self._track_tooltip(self._mecab_test_btn, "Run a background tokenization probe against the saved MeCab configuration")

        self._mecab_status_label = self._role(
            tk.Label(
                row_act,
                text="",
                bg=theme["bg_panel"],
                fg=theme["fg_muted"],
                font=("Segoe UI", 8),
                anchor="w",
                justify="left",
                wraplength=340,
            ),
            "fg_muted",
        )
        self._mecab_status_label.pack(side="left", fill="x", expand=True)

        # Draft traces
        self._track_trace(self._mecab_vars["exe_path"], self._on_mecab_path_draft_edited)
        self._track_trace(self._mecab_vars["dic_dir"], self._on_mecab_path_draft_edited)
        for key in ("backend", "render_style", "reading_target", "trusted"):
            self._track_trace(self._mecab_vars[key], self._on_mecab_option_draft_changed)

        self._sync_mecab_controls_state()

    def _set_mecab_spawn_hold(self, held: bool, *, refresh_on_release: bool = True) -> None:
        app = getattr(self, "app", None)
        rt = getattr(app, "_mecab_runtime", None) if app is not None else None
        if held:
            if not self._mecab_hold_active and rt is not None and callable(getattr(rt, "set_spawn_hold", None)):
                try:
                    rt.set_spawn_hold(self._mecab_hold_token, True)
                except Exception:
                    pass
                self._mecab_hold_active = True
        else:
            was_active = self._mecab_hold_active
            if was_active and rt is not None and callable(getattr(rt, "set_spawn_hold", None)):
                try:
                    rt.set_spawn_hold(self._mecab_hold_token, False)
                except Exception:
                    pass
            self._mecab_hold_active = False
            if was_active and refresh_on_release and not getattr(self, "_mecab_closing_from_app", False):
                self._refresh_mecab_surfaces_after_hold_release()

    def _refresh_mecab_surfaces_after_hold_release(self) -> None:
        app = getattr(self, "app", None)
        if app is None or getattr(app, "_destroyed", False):
            return
        refresh_raw = getattr(app, "_refresh_raw_text_panel", None)
        if callable(refresh_raw):
            try:
                refresh_raw()
            except Exception:
                pass
        dual = getattr(app, "_dual_view_controller", None)
        if dual is not None and not getattr(dual, "destroyed", False):
            all_script = bool(getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)())
            if getattr(dual, "active", False) and all_script and hasattr(dual, "_sync_pool_cards"):
                try:
                    dual._sync_pool_cards()
                except Exception:
                    pass

    def _set_mecab_status(self, text: str, *, role: str = "fg_muted") -> None:
        lbl = self._mecab_status_label
        if lbl is None:
            return
        try:
            if lbl.winfo_exists():
                self._role(lbl, role)
                lbl.configure(text=text)
                self._refresh_modal_theme()
        except Exception:
            pass

    def _build_mecab_candidate_config(self) -> MecabConfig:
        backend = BACKEND_LABEL_TO_MODE.get(str(self._mecab_vars["backend"].get()), "auto")
        render_style = RENDER_LABEL_TO_STYLE.get(str(self._mecab_vars["render_style"].get()), "ruby")
        reading_target = READING_LABEL_TO_TARGET.get(str(self._mecab_vars["reading_target"].get()), "hiragana")
        exe_path = str(self._mecab_vars["exe_path"].get() or "").strip()
        dic_dir = str(self._mecab_vars["dic_dir"].get() or "").strip()
        trusted = bool(self._mecab_vars["trusted"].get())
        cand = MecabConfig(
            backend=backend,
            exe_path=exe_path,
            dic_dir=dic_dir,
            trusted=trusted,
            trusted_identity="",
            render_style=render_style,
            reading_target=reading_target,
        )
        if cand.trusted and cand.current_identity:
            cand.trusted_identity = cand.current_identity
        else:
            cand.trusted = False
            cand.trusted_identity = ""
        return cand

    def _mecab_draft_matches_committed(self) -> bool:
        app = getattr(self, "app", None)
        if app is None or not self._mecab_vars:
            return False
        committed = _committed_mecab_config(app)
        return self._build_mecab_candidate_config().to_dict() == committed.to_dict()

    def _sync_mecab_controls_state(self) -> None:
        if self._closing or not self._mecab_vars:
            return
        exe_str = str(self._mecab_vars["exe_path"].get() or "").strip()
        trust_cb = self._mecab_trust_cb
        if trust_cb is not None:
            try:
                if trust_cb.winfo_exists():
                    trust_cb.configure(state="normal" if exe_str else "disabled")
            except Exception:
                pass

        test_btn = self._mecab_test_btn
        if test_btn is not None:
            committed = _committed_mecab_config(getattr(self, "app", None))
            matches = self._mecab_draft_matches_committed()
            if matches and self._mecab_hold_active:
                self._set_mecab_spawn_hold(False)
            untrusted_exe_only = (committed.backend == "mecab_exe" and not committed.is_exe_trusted)
            can_test = (
                (not self._mecab_test_running)
                and matches
                and (not untrusted_exe_only)
                and (not self._mecab_hold_active)
            )
            try:
                if test_btn.winfo_exists():
                    test_btn.configure(state="normal" if can_test else "disabled")
            except Exception:
                pass

    def _on_mecab_path_draft_edited(self, *_args: Any) -> None:
        if self._closing or self._mecab_suppress_draft_traces or not self._mecab_vars:
            return
        self._cancel_mecab_test()
        committed = _committed_mecab_config(getattr(self, "app", None))
        draft_exe = str(self._mecab_vars["exe_path"].get() or "").strip()
        draft_dic = str(self._mecab_vars["dic_dir"].get() or "").strip()
        draft_identity = canonical_mecab_identity(draft_exe, draft_dic)
        matches_committed_paths = (
            draft_exe == committed.exe_path.strip()
            and draft_dic == committed.dic_dir.strip()
        )
        restored_trust = bool(
            committed.is_exe_trusted
            and matches_committed_paths
            and draft_identity
            and draft_identity == committed.trusted_identity
        )
        self._mecab_suppress_draft_traces = True
        try:
            self._mecab_vars["trusted"].set(restored_trust)
        finally:
            self._mecab_suppress_draft_traces = False
        if matches_committed_paths or self._mecab_draft_matches_committed():
            self._set_mecab_spawn_hold(False)
            self._sync_mecab_controls_state()
            self._set_mecab_status("", role="fg_muted")
        else:
            self._set_mecab_spawn_hold(True)
            self._sync_mecab_controls_state()
            self._set_mecab_status("Path changed — confirm trust and click Save MeCab Settings.", role="fg_muted")

    def _on_mecab_option_draft_changed(self, *_args: Any) -> None:
        if self._closing or self._mecab_suppress_draft_traces or not self._mecab_vars:
            return
        if self._mecab_draft_matches_committed():
            if self._mecab_hold_active:
                self._set_mecab_spawn_hold(False)
                self._set_mecab_status("", role="fg_muted")
        else:
            self._cancel_mecab_test()
        self._sync_mecab_controls_state()

    def _on_browse_mecab_exe(self) -> None:
        if self._closing or self.window is None or not self._mecab_vars:
            return
        fd = resolve_legacy_symbol("filedialog", filedialog)
        chosen = fd.askopenfilename(
            parent=self.window,
            title="Select mecab.exe",
            filetypes=[("MeCab Executable", "mecab.exe;*.exe"), ("All Files", "*.*")],
        )
        try:
            if self.window.winfo_exists():
                self.window.lift()
        except Exception:
            pass
        if chosen:
            self._mecab_vars["exe_path"].set(str(chosen))

    def _on_browse_mecab_dic(self) -> None:
        if self._closing or self.window is None or not self._mecab_vars:
            return
        fd = resolve_legacy_symbol("filedialog", filedialog)
        chosen = fd.askdirectory(
            parent=self.window,
            title="Select MeCab Dictionary Directory (containing sys.dic)",
        )
        try:
            if self.window.winfo_exists():
                self.window.lift()
        except Exception:
            pass
        if chosen:
            self._mecab_vars["dic_dir"].set(str(chosen))

    def _cancel_mecab_test(self) -> None:
        self._mecab_test_seq += 1
        self._mecab_test_running = False
        ev = self._mecab_test_cancel
        self._mecab_test_cancel = None
        if ev is not None:
            try:
                ev.set()
            except Exception:
                pass
        aid = self._mecab_test_after_id
        self._mecab_test_after_id = None
        if aid is not None and self.window is not None:
            try:
                self.window.after_cancel(aid)
            except Exception:
                pass

    def _save_mecab_settings(self) -> bool:
        app = getattr(self, "app", None)
        if self._closing or app is None or not self._mecab_vars:
            return False
        self._cancel_mecab_test()
        candidate = self._build_mecab_candidate_config()
        saved = False
        save_fn = getattr(app, "_save_user_prefs", None)
        if callable(save_fn):
            try:
                saved = bool(save_fn(silent=True, mecab_config_override=candidate))
            except Exception:
                saved = False
        if not saved:
            self._set_mecab_status("Save failed — previous MeCab settings preserved.", role="status_error")
            self._sync_mecab_controls_state()
            return False

        app.mecab_config = candidate
        rt = getattr(app, "_mecab_runtime", None)
        if rt is not None and callable(getattr(rt, "sync_from_config", None)):
            rt.sync_from_config(candidate)
        self._set_mecab_spawn_hold(False, refresh_on_release=False)
        on_commit = getattr(app, "_on_mecab_config_committed", None)
        if callable(on_commit):
            on_commit()
        self._sync_mecab_controls_state()
        self._set_mecab_status("MeCab settings saved.", role="status_ok")
        if callable(getattr(app, "show_toast", None)):
            app.show_toast("MeCab furigana settings saved.")
        return True

    def _test_mecab_settings(self) -> None:
        app = getattr(self, "app", None)
        if self._closing or app is None or self.window is None or self._mecab_test_running:
            return
        if not self._mecab_draft_matches_committed():
            self._set_mecab_status("Save MeCab Settings before testing.", role="fg_muted")
            self._sync_mecab_controls_state()
            return
        runtime_ref = getattr(app, "_mecab_runtime", None)
        if runtime_ref is None:
            self._set_mecab_status("MeCab runtime unavailable.", role="status_error")
            return

        self._cancel_mecab_test()
        self._mecab_test_running = True
        seq = self._mecab_test_seq
        cancel_event = threading.Event()
        self._mecab_test_cancel = cancel_event
        result_queue: "queue.Queue[tuple[bool, str]]" = queue.Queue(maxsize=1)

        self._sync_mecab_controls_state()
        self._set_mecab_status("Testing MeCab configuration...", role="fg_muted")

        th = threading.Thread(
            target=_run_mecab_test_worker,
            args=(runtime_ref, cancel_event, result_queue),
            name="MisoraMecabOptionsTest",
            daemon=True,
        )
        th.start()

        def _poll_result() -> None:
            self._mecab_test_after_id = None
            if self._closing or seq != self._mecab_test_seq or self.window is None:
                return
            try:
                ok, msg = result_queue.get_nowait()
            except queue.Empty:
                try:
                    if self.window.winfo_exists():
                        self._mecab_test_after_id = self.window.after(40, _poll_result)
                except Exception:
                    self._mecab_test_running = False
                return
            self._mecab_test_running = False
            self._mecab_test_cancel = None
            self._sync_mecab_controls_state()
            self._set_mecab_status(msg, role="status_ok" if ok else "status_error")

        try:
            self._mecab_test_after_id = self.window.after(40, _poll_result)
        except Exception:
            self._mecab_test_running = False
            self._sync_mecab_controls_state()

    def _build_glossary_section(self, body: tk.Frame) -> None:
        """Build the Glossary v4 — Read-Only section inside MTL & XUAT."""
        app = self.app
        if app is None:
            return
        theme = app.theme
        committed = _committed_glossary_config(app)

        frame = ttk.LabelFrame(body, text="Glossary v4 — Read-Only", padding=(8, 6))
        frame.pack(fill="x", pady=(6, 6))

        self._glossary_vars["enabled"] = tk.BooleanVar(master=self.window, value=bool(committed.enabled))
        self._glossary_vars["glossary_dir"] = tk.StringVar(master=self.window, value=str(committed.glossary_dir))

        cb_en = ttk.Checkbutton(
            frame,
            text="Enable Glossary v4",
            variable=self._glossary_vars["enabled"],
        )
        cb_en.pack(anchor="w", pady=(0, 4))
        self._track_tooltip(cb_en, "Validate the local folder on save. Mask story prompts and block unresolved placeholders on save.")

        row_path = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
        row_path.pack(fill="x", pady=2)
        self._role(
            tk.Label(row_path, text="Glossary folder", width=16, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
            "fg_text",
        ).pack(side="left")
        ent_path = ttk.Entry(row_path, textvariable=self._glossary_vars["glossary_dir"])
        ent_path.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self._track_tooltip(ent_path, "Choose the local folder containing manifest.json and all nine v4 domains. Single JSON files are unsupported.")
        ttk.Button(
            row_path, text="Browse...", style="Small.TButton", command=self._on_browse_glossary_dir,
        ).pack(side="left", padx=(0, 4))
        ttk.Button(
            row_path, text="Clear", style="Small.TButton", command=lambda: self._glossary_vars["glossary_dir"].set(""),
        ).pack(side="left")

        row_act = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
        row_act.pack(fill="x", pady=(6, 2))
        self._glossary_save_btn = ttk.Button(
            row_act,
            text="Save Glossary Settings",
            style="Pink.TButton",
            command=self._save_glossary_settings,
        )
        self._glossary_save_btn.pack(side="left", padx=(0, 8))

        self._glossary_status_label = self._role(
            tk.Label(
                row_act,
                text="",
                bg=theme["bg_panel"],
                fg=theme["fg_muted"],
                font=("Segoe UI", 8),
                anchor="w",
                justify="left",
                wraplength=360,
            ),
            "fg_muted",
        )
        self._glossary_status_label.pack(side="left", fill="x", expand=True)
        self.refresh_glossary_status()

    def _on_browse_glossary_dir(self) -> None:
        if self._closing or self.window is None or not self._glossary_vars:
            return
        fd = resolve_legacy_symbol("filedialog", filedialog)
        chosen = fd.askdirectory(
            parent=self.window,
            title="Select the Glossary v4 folder containing manifest.json",
            mustexist=True,
        )
        try:
            if self.window.winfo_exists():
                self.window.lift()
        except Exception:
            pass
        if chosen:
            self._glossary_vars["glossary_dir"].set(str(chosen))

    def refresh_glossary_status(self) -> None:
        app = getattr(self, "app", None)
        lbl = self._glossary_status_label
        if self._closing or lbl is None or app is None:
            return
        committed = _committed_glossary_config(app)
        load_status = str(getattr(app, "_glossary_last_load_status", "unchecked"))
        state_str = committed.runtime_state(load_status)
        last_err = str(getattr(app, "_glossary_last_error", "") or "")
        text = f"Status: {state_str}"
        if committed.needs_directory:
            text = "Off — previous path ignored. Choose the folder containing manifest.json."
        if state_str.endswith("(Unavailable)") and last_err:
            text += f" — {last_err}"
        role = "status_error" if load_status == "unavailable" and committed.is_armed else (
            "status_ok" if load_status == "ready" and committed.is_armed else "fg_muted"
        )
        try:
            if lbl.winfo_exists():
                self._role(lbl, role)
                lbl.configure(text=text)
                self._refresh_modal_theme()
        except Exception:
            pass

    def _save_glossary_settings(self) -> bool:
        app = getattr(self, "app", None)
        if self._closing or app is None or not self._glossary_vars:
            return False
        candidate = type(_committed_glossary_config(app))(
            enabled=bool(self._glossary_vars["enabled"].get()),
            glossary_dir=str(self._glossary_vars["glossary_dir"].get() or "").strip(),
        )
        commit_fn = getattr(app, "_commit_glossary_config", None)
        if callable(commit_fn):
            ok = bool(commit_fn(candidate, parent=self.window))
        else:
            ok = False
        if not ok:
            committed = _committed_glossary_config(app)
            self._glossary_vars["enabled"].set(bool(committed.enabled))
            self._glossary_vars["glossary_dir"].set(str(committed.glossary_dir))
            return False
        self.refresh_glossary_status()
        return True

    def _build_ai_quick_launch(self, parent: tk.Frame) -> None:
        app = self.app
        if app is None:
            return
        theme = app.theme
        self._section_title(
            parent,
            "AI Quick Launch",
            "Configure browser targets for the Right Drawer AI Prompt panel. "
            "Allowed: https:// URLs or http:// on local loopback (localhost, 127.0.0.0/8, ::1).",
        )
        urls = getattr(app, "_ai_quick_launch_urls", None)
        if not isinstance(urls, dict):
            urls = dict(DEFAULT_QUICK_LAUNCH_TARGETS)

        form = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
        form.pack(fill="x", pady=(2, 6))
        form.grid_columnconfigure(0, weight=0, minsize=98)
        form.grid_columnconfigure(1, weight=1)
        form.grid_columnconfigure(2, weight=0)

        for row_idx, target in enumerate(QUICK_LAUNCH_TARGET_ORDER):
            lbl = self._role(
                tk.Label(
                    form,
                    text=f"{target}:",
                    anchor="w",
                    bg=theme["bg_panel"],
                    fg=theme["fg_text"],
                    font=("Segoe UI", 9, "bold"),
                ),
                "fg_text",
            )
            lbl.grid(row=row_idx, column=0, sticky="w", padx=(0, 8), pady=3)
            self._ql_target_labels[target] = lbl

            var = tk.StringVar(
                master=self.window,
                value=str(urls.get(target, DEFAULT_QUICK_LAUNCH_TARGETS[target])),
            )
            self._ql_vars[target] = var
            entry = ttk.Entry(form, textvariable=var)
            entry.grid(row=row_idx, column=1, sticky="ew", padx=(0, 6), pady=3)
            self._ql_entries[target] = entry
            self._track_tooltip(entry, f"{target} Quick Launch URL")

            status_lbl = self._role(
                tk.Label(
                    form,
                    text="OK",
                    width=8,
                    anchor="w",
                    bg=theme["bg_panel"],
                    fg=theme["fg_muted"],
                    font=("Segoe UI", 8, "bold"),
                ),
                "status_ok",
            )
            status_lbl.grid(row=row_idx, column=2, sticky="w", pady=3)
            self._ql_status_labels[target] = status_lbl
            self._track_trace(var, lambda *_a, name=target: self._validate_quick_launch_row(name))

        self._ql_feedback_label = self._role(
            tk.Label(
                parent,
                text="All Quick Launch URLs are valid.",
                bg=theme["bg_panel"],
                fg=theme["fg_muted"],
                font=("Segoe UI", 9),
                anchor="w",
                justify="left",
                wraplength=560,
            ),
            "fg_muted",
        )
        self._ql_feedback_label.pack(fill="x", pady=(4, 8))

        btn_bar = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
        btn_bar.pack(fill="x", pady=(4, 2))
        self._ql_reset_btn = ttk.Button(
            btn_bar,
            text="Reset Defaults",
            command=self._reset_quick_launch_defaults,
        )
        self._ql_reset_btn.pack(side="left")
        self._track_tooltip(self._ql_reset_btn, "Load default Quick Launch URLs into the fields (click Save URLs to persist)")

        self._ql_save_btn = ttk.Button(
            btn_bar,
            text="Save URLs",
            style="Pink.TButton",
            command=self._save_quick_launch_urls,
        )
        self._ql_save_btn.pack(side="right")
        self._track_tooltip(self._ql_save_btn, "Validate and save all Quick Launch URLs")

        self._validate_all_quick_launch_rows(update_feedback=True)

    def _set_ql_feedback(self, text: str, *, role: str) -> None:
        lbl = self._ql_feedback_label
        if lbl is None:
            return
        try:
            if lbl.winfo_exists():
                self._role(lbl, role)
                lbl.configure(text=text)
        except Exception:
            pass

    def _validate_quick_launch_row(self, target: str) -> tuple[bool, str, str]:
        if self._closing or target not in self._ql_vars:
            return False, "", ""
        raw_val = self._ql_vars[target].get()
        ok, norm_url, err = validate_quick_launch_url(raw_val)
        status_lbl = self._ql_status_labels.get(target)
        if status_lbl is not None:
            try:
                if status_lbl.winfo_exists():
                    self._role(status_lbl, "status_ok" if ok else "status_error")
                    status_lbl.configure(text="Valid" if ok else "Invalid")
            except Exception:
                pass
        if not ok:
            self._set_ql_feedback(f"{target}: {err}", role="status_error")
        else:
            self._validate_all_quick_launch_rows(update_feedback=True, single_target=target)
        self._refresh_modal_theme()
        return ok, norm_url, err

    def _validate_all_quick_launch_rows(
        self,
        *,
        update_feedback: bool = False,
        single_target: Optional[str] = None,
    ) -> tuple[bool, dict[str, str], str]:
        validated: dict[str, str] = {}
        first_error = ""
        for target in QUICK_LAUNCH_TARGET_ORDER:
            var = self._ql_vars.get(target)
            raw_val = var.get() if var is not None else ""
            ok, norm_url, err = validate_quick_launch_url(raw_val)
            if single_target is None:
                status_lbl = self._ql_status_labels.get(target)
                if status_lbl is not None:
                    try:
                        if status_lbl.winfo_exists():
                            self._role(status_lbl, "status_ok" if ok else "status_error")
                            status_lbl.configure(text="Valid" if ok else "Invalid")
                    except Exception:
                        pass
            if ok:
                validated[target] = norm_url
            elif not first_error:
                first_error = f"{target}: {err}"
        if update_feedback:
            if first_error:
                self._set_ql_feedback(first_error, role="status_error")
            else:
                self._set_ql_feedback("All Quick Launch URLs are valid.", role="status_ok")
        return (not first_error), validated, first_error

    def _reset_quick_launch_defaults(self) -> None:
        if self._closing:
            return
        for target in QUICK_LAUNCH_TARGET_ORDER:
            var = self._ql_vars.get(target)
            if var is not None:
                var.set(DEFAULT_QUICK_LAUNCH_TARGETS[target])
        self._validate_all_quick_launch_rows(update_feedback=False)
        self._set_ql_feedback("Default URLs loaded — click Save URLs to persist.", role="fg_muted")
        self._refresh_modal_theme()

    def _save_quick_launch_urls(self) -> bool:
        app = self.app
        if self._closing or app is None:
            return False
        all_ok, validated, first_error = self._validate_all_quick_launch_rows(update_feedback=True)
        self._refresh_modal_theme()
        if not all_ok:
            if callable(getattr(app, "show_toast", None)):
                app.show_toast(f"Cannot save Quick Launch URLs — {first_error}", is_error=True)
            return False
        for target, norm_url in validated.items():
            var = self._ql_vars.get(target)
            if var is not None and var.get() != norm_url:
                var.set(norm_url)
        app._ai_quick_launch_urls = dict(validated)
        panel = getattr(app, "_ai_prompt_panel", None)
        if panel is not None and callable(getattr(panel, "refresh_quick_launch_tooltips", None)):
            panel.refresh_quick_launch_tooltips()
        if callable(getattr(app, "_save_user_prefs", None)):
            app._save_user_prefs(silent=True)
        self._set_ql_feedback("AI Quick Launch URLs saved.", role="status_ok")
        self._refresh_modal_theme()
        if callable(getattr(app, "show_toast", None)):
            app.show_toast("AI Quick Launch URLs saved.")
        return True

    def _build_debug(self, parent: tk.Frame) -> None:
        app = self.app
        if app is None:
            return
        theme = app.theme
        self._section_title(parent, "Log", "Diagnostic log level, category filters, file logging, and detachable Log window.")
        row = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
        row.pack(fill="x", pady=4)
        self._role(
            tk.Label(row, text="Log Level", width=14, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
            "fg_text",
        ).pack(side="left")
        level_combo = ttk.Combobox(row, textvariable=app.var_log_level, values=tuple(LOG_LEVELS), state="readonly", width=16)
        level_combo.pack(side="left")
        level_combo.bind("<<ComboboxSelected>>", lambda _e: app._on_debug_settings_changed())
        ttk.Checkbutton(
            row, text="Log to File", variable=app.var_log_to_file,
            command=app._on_debug_settings_changed,
        ).pack(side="left", padx=(18, 0))

        self._role(
            tk.Label(parent, text="LOG CATEGORIES", bg=theme["bg_panel"], fg=theme["misora_pink"], font=("Segoe UI", 9, "bold")),
            "accent",
        ).pack(anchor="w", pady=(10, 4))
        cat_grid = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
        cat_grid.pack(fill="x", pady=(0, 6))
        for col in range(2):
            cat_grid.grid_columnconfigure(col, weight=1, uniform="log_cat")
        for idx, (name, variable) in enumerate(app.var_log_categories.items()):
            r, c = divmod(idx, 2)
            ttk.Checkbutton(
                cat_grid,
                text=f"{name} (Always On)" if name == ALWAYS_ON_CATEGORY else name,
                variable=variable,
                state="disabled" if name == ALWAYS_ON_CATEGORY else "normal",
                command=app._on_debug_settings_changed,
            ).grid(row=r, column=c, sticky="w", padx=(0 if c == 0 else 8, 4), pady=2)

        self._button_grid(
            parent,
            "LOG ACTIONS",
            (
                ("Open Log File", app._on_open_debug_log_file),
                ("Clear Log File", app._on_clear_debug_log_file),
                ("↗ Pop-out Log", self._popout_debug_console),
            ),
            columns=3,
            pady_top=8,
        )
        ttk.Separator(parent, orient="horizontal").pack(fill="x", pady=10)
        self._role(
            tk.Label(
                parent, text="SAFETY",
                bg=theme["bg_panel"], fg=theme["misora_pink"], font=("Segoe UI", 9, "bold"), anchor="w",
            ),
            "accent",
        ).pack(fill="x", pady=(0, 4))
        safety_row = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
        safety_row.pack(fill="x", pady=(0, 4))
        ttk.Button(
            safety_row,
            text="Drag & Drop Safety Settings...",
            command=app._on_dnd_settings_dialog,
        ).pack(side="left")

    def _popout_debug_console(self) -> Any:
        app = self.app
        if app is None:
            return None
        controller = getattr(app, "_debug_console_controller", None)
        if controller is None:
            return None
        return controller.open_popout(master=app)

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
