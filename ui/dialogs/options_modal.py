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
from core.glossary_plugin import GlossaryConfig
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
    committed = getattr(app, "glossary_config", None) if app is not None else None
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
        self._ql_vars: dict[str, tk.StringVar] = {}
        self._ql_entries: dict[str, ttk.Entry] = {}
        self._ql_target_labels: dict[str, tk.Label] = {}
        self._ql_status_labels: dict[str, tk.Label] = {}
        self._pa03_icon_refs: dict[str, Any] = {}
        self._ql_feedback_label: Optional[tk.Label] = None
        self._ql_save_btn: Optional[ttk.Button] = None
        self._ql_reset_btn: Optional[ttk.Button] = None
        self._mtl_scroll_canvas: Optional[tk.Canvas] = None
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

    def _clear_page(self) -> None:
        # Cancel any in-flight MeCab test and release draft-edit spawn hold when leaving the page.
        self._cancel_mecab_test()
        self._set_mecab_spawn_hold(False)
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
        self._ql_vars.clear()
        self._ql_entries.clear()
        self._ql_target_labels.clear()
        self._ql_status_labels.clear()
        self._pa03_icon_refs.clear()
        self._ql_feedback_label = None
        self._ql_save_btn = None
        self._ql_reset_btn = None
        self._mtl_scroll_canvas = None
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
        self._clear_page()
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
        body = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
        body.pack(fill="both", expand=True)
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

        buttons = self._role(tk.Frame(body, bg=theme["bg_panel"]), "panel")
        buttons.pack(fill="x", side="bottom", pady=(8, 2))
        ttk.Button(buttons, text="Reset Defaults", command=self.reset_defaults).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=self.close).pack(side="right", padx=(6, 0))
        ttk.Button(buttons, text="Apply & Save", command=self.apply_and_save, style="Pink.TButton").pack(side="right")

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
        app.prefs.update(copy.deepcopy(self._original_prefs))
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
        self._apply_appearance(save=True)
        app = self.app
        if app is not None and hasattr(app, "show_toast"):
            app.show_toast("Dialogue Box appearance settings saved.")
        self._live_preview_started = False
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
        self._section_title(parent, "Paths & Folders", "Project, Game Folder, Translation Root, and Backups remain distinct path roles.")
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

        self._path_row(parent, "Project", project)
        self._path_row(parent, "Game Folder", game or "Not configured")
        self._path_row(parent, "Translation Root", translation)
        self._path_row(parent, "Backups", backups)

        ttk.Separator(parent, orient="horizontal").pack(fill="x", pady=(10, 4))
        self._button_grid(
            parent,
            "WORKSPACE & CONFIGURATION",
            (
                ("Open Project (.misora)...", lambda: app.on_open_project()),
                ("Save Project (.misora)", lambda: app.on_save_project()),
                ("Configure Paths & Backups...", lambda: app.on_open_paths_dialog()),
                ("Register .unity3d Association (Current User)...", app.on_register_unity3d_association),
            ),
            columns=2,
            pady_top=6,
        )
        self._button_grid(
            parent,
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

        theme = app.theme
        self._role(
            tk.Label(
                parent,
                text="EXTERNAL EDITOR",
                bg=theme["bg_panel"],
                fg=theme["misora_pink"],
                font=("Segoe UI", 9, "bold"),
                anchor="w",
            ),
            "accent",
        ).pack(fill="x", pady=(10, 4))
        ext_row = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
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

    def _build_mtl_xuat(self, parent: tk.Frame) -> None:
        app = self.app
        if app is None:
            return
        theme = app.theme
        self._section_title(parent, "MTL & XUAT Settings")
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
        paths = app._cache_sources(include_disabled=True)
        active = ", ".join(map(str, app._get_xuat_index_roots())) or "Set the game folder in Paths & Folders"
        for i, (key, title, path) in enumerate((
            ("active", "Active Game", active),
            ("backup", "BackUp Translation", str(paths.backup)),
            ("archive", "XUAT Cleanup Archive", str(paths.archive)),
        )):
            var = tk.BooleanVar(master=sources, value=app.xuat_cache_enabled[key])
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
        self._button_grid(
            body,
            "TRANSLATION & XUAT TOOLS",
            (
                ("Open MTL Drawer", lambda: app._open_side_drawer("mtl")),
                ("Open AI Prompt Drawer", lambda: app._open_side_drawer("ai_prompt")),
                ("Configure MTL Sources & Keys...", app.on_open_mtl_settings),
                ("XUAT Cleanup & Archive Settings...", app._on_xuat_cleanup_settings_dialog),
                ("Configure LLM System Prompt...", app.on_open_ai_prompt_settings),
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
                text="Controls which cards appear in the right MTL Drawer. Offline engine trust/consent is configured in 'Configure MTL Sources & Keys...'.",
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
            ).pack(anchor="w", pady=(10, 2))
        self._build_mecab_section(body)
        self._build_glossary_section(body)
        self._bind_scoped_mousewheel(canvas, body)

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
        """Build the Glossary v3 Plugin — Read-Only section inside MTL & XUAT (GLOSS-01)."""
        app = self.app
        if app is None:
            return
        theme = app.theme
        committed = _committed_glossary_config(app)

        frame = ttk.LabelFrame(body, text="Glossary v3 Plugin — Read-Only", padding=(8, 6))
        frame.pack(fill="x", pady=(6, 6))

        self._glossary_vars["enabled"] = tk.BooleanVar(master=self.window, value=bool(committed.enabled))
        self._glossary_vars["glossary_path"] = tk.StringVar(master=self.window, value=str(committed.glossary_path))

        cb_en = ttk.Checkbutton(
            frame,
            text="Enable Canonical Glossary",
            variable=self._glossary_vars["enabled"],
        )
        cb_en.pack(anchor="w", pady=(0, 4))
        self._track_tooltip(cb_en, "Enable read-only Glossary v3 placeholder masking & XU003 save protection")

        row_path = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
        row_path.pack(fill="x", pady=2)
        self._role(
            tk.Label(row_path, text="glossary.json Path:", width=16, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
            "fg_text",
        ).pack(side="left")
        ent_path = ttk.Entry(row_path, textvariable=self._glossary_vars["glossary_path"])
        ent_path.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self._track_tooltip(ent_path, "Local absolute non-reparse path to external glossary.json (schema v3)")
        ttk.Button(
            row_path, text="Browse...", style="Small.TButton", command=self._on_browse_glossary_json,
        ).pack(side="left", padx=(0, 4))
        ttk.Button(
            row_path, text="Clear", style="Small.TButton", command=lambda: self._glossary_vars["glossary_path"].set(""),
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

    def _on_browse_glossary_json(self) -> None:
        if self._closing or self.window is None or not self._glossary_vars:
            return
        fd = resolve_legacy_symbol("filedialog", filedialog)
        chosen = fd.askopenfilename(
            parent=self.window,
            title="Select Canonical Glossary v3 JSON",
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")],
        )
        try:
            if self.window.winfo_exists():
                self.window.lift()
        except Exception:
            pass
        if chosen:
            self._glossary_vars["glossary_path"].set(str(chosen))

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
        candidate = GlossaryConfig(
            enabled=bool(self._glossary_vars["enabled"].get()),
            glossary_path=str(self._glossary_vars["glossary_path"].get() or "").strip(),
        )
        commit_fn = getattr(app, "_commit_glossary_config", None)
        if callable(commit_fn):
            ok = bool(commit_fn(candidate, parent=self.window))
        else:
            ok = False
        if not ok:
            committed = _committed_glossary_config(app)
            self._glossary_vars["enabled"].set(bool(committed.enabled))
            self._glossary_vars["glossary_path"].set(str(committed.glossary_path))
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
