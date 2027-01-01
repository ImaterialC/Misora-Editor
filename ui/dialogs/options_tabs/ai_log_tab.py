"""AI Quick Launch and logging preferences."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Optional

from assets.icon import get_icon
from core.ai_prompt_presets import (
    DEFAULT_QUICK_LAUNCH_TARGETS,
    QUICK_LAUNCH_TARGET_ORDER,
    validate_quick_launch_url,
)
from core.logger import ALWAYS_ON_CATEGORY, LOG_LEVELS
from ui.theme_utils import wcag_relative_luminance


_QUICK_LAUNCH_ICON_KEYS: dict[str, str] = {
    "ChatGPT": "chatgpt",
    "Gemini": "gemini",
    "Claude": "claude",
    "Qwen": "qwen",
    "Local AI": "local_ai",
}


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
    previous = app._ai_quick_launch_urls
    app._ai_quick_launch_urls = dict(validated)
    try:
        saved = app._save_user_prefs(silent=True)
    except Exception:
        app._ai_quick_launch_urls = previous
        raise
    if saved is False:
        app._ai_quick_launch_urls = previous
        self._set_ql_feedback("Save failed. Your edits are still here. Retry Save.", role="status_error")
        return False
    panel = getattr(app, "_ai_prompt_panel", None)
    if panel is not None and callable(getattr(panel, "refresh_quick_launch_tooltips", None)):
        panel.refresh_quick_launch_tooltips()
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
