"""Single-window Options & Settings surface for PA-02b."""
from __future__ import annotations

import os
import sys
from pathlib import Path
import tkinter as tk
from tkinter import colorchooser, ttk
from typing import Any, Optional

from core.font_manager import PRESET_GLOBAL, PRESET_JP
from core.logger import ALWAYS_ON_CATEGORY, LOG_LEVELS
from ui.legacy_seam import resolve_legacy_symbol
from ui.theme_utils import HEX_COLOR_RE, THEME_PRESETS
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
    ("debug", "Debug & Console"),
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
        self._live_preview_started = False
        self._original_prefs = dict(app.prefs)
        self._original_theme = dict(app.theme)
        self._pending_base_theme: Optional[dict[str, Any]] = None
        self._default = resolve_legacy_symbol("DEFAULT_PREFS", _default_prefs())

        root = self.window
        root.configure(bg=app.theme["bg_panel"])
        shell = tk.Frame(root, bg=app.theme["bg_panel"])
        shell.pack(fill="both", expand=True)
        self.sidebar = tk.Frame(shell, bg=app.theme["bg_panel"], width=210)
        self.sidebar.pack(side="left", fill="y", padx=(12, 8), pady=12)
        self.sidebar.pack_propagate(False)
        tk.Label(
            self.sidebar, text="OPTIONS & SETTINGS", bg=app.theme["bg_panel"],
            fg=app.theme["fg_text"], font=("Segoe UI", 10, "bold"), anchor="w",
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
        self.content_wrap = tk.Frame(shell, bg=app.theme["bg_panel"])
        self.content_wrap.pack(side="left", fill="both", expand=True, padx=(4, 12), pady=12)
        self.show_category(category if category in dict(CATEGORIES) else "appearance")
        try:
            self.window.grab_set()
            self.window.focus_force()
        except tk.TclError:
            pass
        # MisoraApp.destroy() also calls close() before its general Toplevel sweep.
        setattr(self.window, "close", self.close)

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
        self._page = tk.Frame(self.content_wrap, bg=theme["bg_panel"])
        self._page.pack(fill="both", expand=True)
        if category == "appearance":
            self._build_appearance(self._page)
        elif category == "paths":
            self._build_paths(self._page)
        elif category == "mtl":
            self._build_mtl_xuat(self._page)
        else:
            self._build_debug(self._page)

    def _section_title(self, parent: tk.Widget, title: str, description: str = "") -> None:
        app = self.app
        if app is None:
            return
        theme = app.theme
        tk.Label(
            parent, text=title, bg=theme["bg_panel"], fg=theme["fg_text"],
            font=("Segoe UI", 13, "bold"), anchor="w",
        ).pack(fill="x", pady=(4, 2))
        if description:
            tk.Label(
                parent, text=description, bg=theme["bg_panel"], fg=theme["fg_muted"],
                font=("Segoe UI", 9), anchor="w", justify="left", wraplength=610,
            ).pack(fill="x", pady=(0, 10))

    def _build_appearance(self, parent: tk.Frame) -> None:
        app = self.app
        if app is None:
            return
        theme = app.theme
        self._section_title(parent, "Appearance & Customize", "Theme, Dialogue Box typography, and editor sizing.")
        body = tk.Frame(parent, bg=theme["bg_panel"])
        body.pack(fill="both", expand=True)
        preset_row = tk.Frame(body, bg=theme["bg_panel"])
        preset_row.pack(fill="x", pady=3)
        tk.Label(preset_row, text="Theme Preset", width=18, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]).pack(side="left")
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

        colors_label = tk.Label(
            body, text="CUSTOM COLOR SWATCHES", bg=theme["bg_panel"],
            fg=theme["misora_pink"], font=("Segoe UI", 9, "bold"),
        )
        colors_label.pack(anchor="w", pady=(12, 4))
        for key in APPEARANCE_COLORS:
            row = tk.Frame(body, bg=theme["bg_panel"])
            row.pack(fill="x", pady=3)
            tk.Label(row, text=APPEARANCE_COLOR_LABELS[key], width=18, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]).pack(side="left")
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

        font_row = tk.Frame(body, bg=theme["bg_panel"])
        font_row.pack(fill="x", pady=(12, 3))
        tk.Label(font_row, text="Dialogue Font", width=18, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]).pack(side="left")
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
            row = tk.Frame(body, bg=theme["bg_panel"])
            row.pack(fill="x", pady=3)
            tk.Label(row, text=f"{label} Font Size", width=18, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]).pack(side="left")
            variable = tk.StringVar(master=self.window, value=str(app.prefs.get(key, low)))
            self._appearance_vars[key] = variable
            spin = tk.Spinbox(row, from_=low, to=high, textvariable=variable, width=6)
            spin.pack(side="left")
            self._track_tooltip(spin, f"{label} Dialogue Box font size" if label == "Dialogue" else f"{label} font size")

        live_row = tk.Frame(body, bg=theme["bg_panel"])
        live_row.pack(fill="x", pady=(12, 2))
        self._appearance_vars["live_preview"] = tk.BooleanVar(master=self.window, value=False)
        live = ttk.Checkbutton(
            live_row, text="Live Preview (JP + EN)",
            variable=self._appearance_vars["live_preview"],
            command=self._on_live_preview_toggled,
        )
        live.pack(side="left")
        self._track_tooltip(live, "Preview Japanese and English Dialogue Box typography before saving")
        self.preview_label = tk.Label(
            body,
            text="JP: こんにちは、Dialogue Box。\nEN: The translation preview updates with the selected font and size.",
            bg=theme["bg_editor"], fg=theme["fg_text"], anchor="w", justify="left",
            padx=8, pady=8, relief="solid", bd=1,
        )
        self.preview_label.pack(fill="x", pady=(2, 10))

        buttons = tk.Frame(body, bg=theme["bg_panel"])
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

    def _update_preview_sample(self) -> None:
        if self.app is None or not hasattr(self, "preview_label"):
            return
        try:
            family = self._normalized_font_name()
            size = max(8, min(28, int(self._appearance_vars["dialogue_font_size"].get())))
            self.preview_label.configure(font=(family, size, "bold"))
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
        self._update_preview_sample()

    def _restore_original_appearance(self) -> None:
        app = self.app
        if app is None:
            return
        app.prefs.update(self._original_prefs)
        app.theme.clear()
        app.theme.update(self._original_theme)
        app._apply_theme_and_fonts_live(save=False)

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

        ttk.Button(
            parent, text="Open Project (.misora)...",
            command=lambda: app.on_open_project(),
        ).pack(anchor="w", pady=(14, 4))
        ttk.Button(
            parent, text="Save Project (.misora)",
            command=lambda: app.on_save_project(),
        ).pack(anchor="w", pady=2)
        ttk.Button(
            parent, text="Configure Paths & Backups...",
            command=lambda: app.on_open_paths_dialog(),
        ).pack(anchor="w", pady=(8, 2))
        ttk.Button(
            parent, text="Open Game Folder",
            command=lambda: app.on_open_project_folder(),
        ).pack(anchor="w", pady=2)
        ttk.Button(
            parent, text="Open Translation Root",
            command=lambda: app.on_open_xuat_text_folder(),
        ).pack(anchor="w", pady=2)
        ttk.Button(
            parent, text="Open Backups Folder",
            command=lambda: app.on_open_backups_folder(),
        ).pack(anchor="w", pady=2)
        ttk.Button(
            parent, text="Open Redirected Resources Folder",
            command=app.on_open_redirected_resources_folder,
        ).pack(anchor="w", pady=2)
        ttk.Button(
            parent, text="Open Misora Program Folder",
            command=app.on_open_program_folder,
        ).pack(anchor="w", pady=2)
        ttk.Button(
            parent, text="Register .unity3d Association (Current User)...",
            command=app.on_register_unity3d_association,
        ).pack(anchor="w", pady=2)

    def _path_row(self, parent: tk.Widget, label: str, value: Any) -> None:
        app = self.app
        if app is None:
            return
        theme = app.theme
        row = tk.Frame(parent, bg=theme["bg_panel"])
        row.pack(fill="x", pady=5)
        tk.Label(row, text=label, width=18, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"], font=("Segoe UI", 9, "bold")).pack(side="left")
        text = str(value or "Not configured")
        tk.Label(row, text=text, anchor="w", justify="left", wraplength=520, bg=theme["bg_panel"], fg=theme["fg_muted"]).pack(side="left", fill="x", expand=True)

    def _build_mtl_xuat(self, parent: tk.Frame) -> None:
        app = self.app
        if app is None:
            return
        self._section_title(parent, "MTL & XUAT Settings", "Existing translation engines, source/key configuration, and XUAT cleanup safety.")
        ttk.Button(parent, text="Open MTL Drawer", command=lambda: app._open_side_drawer("mtl")).pack(anchor="w", pady=4)
        ttk.Button(parent, text="Configure MTL Sources & Keys...", command=app.on_open_mtl_settings).pack(anchor="w", pady=4)
        ttk.Button(parent, text="XUAT Cleanup & Archive Settings...", command=app._on_xuat_cleanup_settings_dialog).pack(anchor="w", pady=4)
        ttk.Button(parent, text="Configure AI / LLM Prompt Header...", command=app.on_open_ai_prompt_settings).pack(anchor="w", pady=4)
        ttk.Button(parent, text="Apply Translation from Clipboard...", command=app.on_apply_translation_clipboard).pack(anchor="w", pady=4)
        ttk.Button(parent, text="Copy AI Translation Prompt", command=app.on_copy_ai_prompt).pack(anchor="w", pady=4)
        ttk.Separator(parent, orient="horizontal").pack(fill="x", pady=10)
        tk.Label(parent, text="Enabled MTL Engines", bg=app.theme["bg_panel"], fg=app.theme["fg_text"], font=("Segoe UI", 9, "bold")).pack(anchor="w")
        for name, variable in getattr(app, "_mtl_drawer_engine_vars", {}).items():
            ttk.Checkbutton(
                parent, text=name, variable=variable,
                command=lambda key=name: app._on_mtl_drawer_engine_toggled(key),
            ).pack(anchor="w", pady=2)
        safety = getattr(app, "var_xuat_safety_backup", None)
        if safety is not None:
            ttk.Checkbutton(
                parent, text="Automatically back up XUAT files before cleanup edits",
                variable=safety, command=app._on_toggle_xuat_safety_backup,
            ).pack(anchor="w", pady=(12, 2))

    def _build_debug(self, parent: tk.Frame) -> None:
        app = self.app
        if app is None:
            return
        self._section_title(parent, "Debug & Console", "Diagnostic log level, category filters, file logging, and the existing Debug Console controller.")
        row = tk.Frame(parent, bg=app.theme["bg_panel"])
        row.pack(fill="x", pady=4)
        tk.Label(row, text="Log Level", width=18, anchor="w", bg=app.theme["bg_panel"], fg=app.theme["fg_text"]).pack(side="left")
        level_combo = ttk.Combobox(row, textvariable=app.var_log_level, values=tuple(LOG_LEVELS), state="readonly", width=16)
        level_combo.pack(side="left")
        level_combo.bind("<<ComboboxSelected>>", lambda _e: app._on_debug_settings_changed())
        ttk.Checkbutton(
            parent, text="Log to File", variable=app.var_log_to_file,
            command=app._on_debug_settings_changed,
        ).pack(anchor="w", pady=4)
        tk.Label(parent, text="Log Categories", bg=app.theme["bg_panel"], fg=app.theme["fg_text"], font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(8, 2))
        for name, variable in app.var_log_categories.items():
            ttk.Checkbutton(
                parent,
                text=f"{name} (Always On)" if name == ALWAYS_ON_CATEGORY else name,
                variable=variable,
                state="disabled" if name == ALWAYS_ON_CATEGORY else "normal",
                command=app._on_debug_settings_changed,
            ).pack(anchor="w", pady=1)
        controls = tk.Frame(parent, bg=app.theme["bg_panel"])
        controls.pack(fill="x", pady=(14, 4))
        ttk.Button(controls, text="Open Log File", command=app._on_open_debug_log_file).pack(side="left")
        ttk.Button(controls, text="Clear Log File", command=app._on_clear_debug_log_file).pack(side="left", padx=6)
        ttk.Button(
            controls, text="↗ Pop-out Debug Console",
            command=self._popout_debug_console,
        ).pack(side="right")
        ttk.Separator(parent, orient="horizontal").pack(fill="x", pady=10)
        ttk.Button(
            parent, text="Drag & Drop Safety Settings...",
            command=app._on_dnd_settings_dialog,
        ).pack(anchor="w", pady=3)
        editor_path = getattr(app, "external_editor_path", None)
        editor_label = Path(editor_path).name if editor_path else "(None - default)"
        tk.Label(
            parent, text=f"External Editor: {editor_label}",
            bg=app.theme["bg_panel"], fg=app.theme["fg_muted"], anchor="w",
        ).pack(anchor="w", pady=(6, 2))
        ttk.Button(
            parent, text="Set / Change Editor Program...",
            command=app.on_set_external_editor,
        ).pack(anchor="w", pady=2)
        ttk.Button(
            parent, text="Clear Editor Selection",
            command=app.on_clear_external_editor,
        ).pack(anchor="w", pady=2)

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
        self.sidebar = None
        self.content_wrap = None
        self._category_buttons.clear()
        self._color_buttons.clear()
        self._color_vars.clear()
        self._appearance_vars.clear()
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
