"""Appearance preferences, typography and live previews."""

from __future__ import annotations

import copy
import os
import sys
from pathlib import Path
import tkinter as tk
from tkinter import colorchooser, ttk
from typing import Any

from core.font_manager import PRESET_GLOBAL, PRESET_JP
from ui.legacy_seam import resolve_legacy_symbol
from ui.theme_utils import HEX_COLOR_RE


APPEARANCE_COLORS = ("bg_panel", "bg_editor", "misora_pink", "fg_text")
APPEARANCE_COLOR_LABELS = {
    "bg_panel": "Panel BG",
    "bg_editor": "Editor BG",
    "misora_pink": "Accent",
    "fg_text": "Text",
}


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
        body, text="Allow editing Size and Type in story dialogue", variable=self._adv_var,
        style="Panel.TCheckbutton")
    self._adv_check.pack(anchor="w", pady=3)
    self._adv_check.bind("<FocusIn>", lambda e: canvas.yview_moveto(1))
    self._adv_scope = tk.StringVar(master=self.window, value=getattr(app, "adv_default_edit_scope", "local"))
    scope_row = ttk.Frame(body, style="Panel.TFrame")
    scope_row.pack(fill="x", pady=4)
    ttk.Label(scope_row, text="Default scope", style="Panel.TLabel").pack(side="left")
    for key, label in (("local", "This box only"), ("shared", "Shared")):
        ttk.Radiobutton(scope_row, text=label, variable=self._adv_scope, value=key).pack(side="left", padx=6)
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


def open_fonts_folder(self) -> None:
    app = self.app
    if app is None:
        return
    script_dir = resolve_legacy_symbol("SCRIPT_DIR", Path(__file__).resolve().parents[3])
    fonts_dir = Path(script_dir) / "assets" / "fonts"
    try:
        fonts_dir.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(fonts_dir))
        else:
            app.set_status(f"Fonts folder: {fonts_dir}")
    except Exception as exc:
        app.set_status(f"Could not open fonts folder: {exc}", is_error=True)
