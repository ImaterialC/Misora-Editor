#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone docked AI Prompt panel for the Right Drawer (PA-03).

Zero module-scope `import misora`; uses `ui/legacy_seam.py` for host lookups.
"""
from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Tuple
import webbrowser

from assets.icon import get_icon
from core.ai_prompt_presets import (
    DEFAULT_QUICK_LAUNCH_TARGETS,
    DEFAULT_SLOT_ID,
    QUICK_LAUNCH_TARGET_ORDER,
    SLOT_IDS,
    default_preset_store,
    get_active_preset_text,
    reset_default_preset,
    set_preset_slot_text,
    validate_quick_launch_url,
)
from ui.legacy_seam import is_alt_modifier, resolve_legacy_callable, resolve_legacy_symbol
from ui.theme_utils import (
    HEX_COLOR_RE,
    _ensure_wcag_fg,
    _wcag_muted_fg,
    best_contrast_fg,
    wcag_relative_luminance,
)
from ui.widgets import create_tooltip

_AUTOSAVE_DELAY_MS: int = 400
_ALT_MASK: int = 0x20000 if sys.platform == "win32" else (0x20000 | 0x0008)
_SHIFT_MASK: int = 0x0001
_BLOCKED_STORY_CTRL_KEYS: Tuple[str, ...] = (
    "b", "i", "u", "r", "p", "k", "d", "n",
)
_QUICK_LAUNCH_ICON_KEYS: Dict[str, str] = {
    "ChatGPT": "chatgpt",
    "Gemini": "gemini",
    "Claude": "claude",
    "Qwen": "qwen",
    "Local AI": "local_ai",
}


def _shift_hex_color(hex_color: str, delta: int) -> str:
    if not HEX_COLOR_RE.match(hex_color):
        return hex_color
    r = max(0, min(255, int(hex_color[1:3], 16) + delta))
    g = max(0, min(255, int(hex_color[3:5], 16) + delta))
    b = max(0, min(255, int(hex_color[5:7], 16) + delta))
    return f"#{r:02x}{g:02x}{b:02x}"


class AIPromptPanel:
    """Docked Right Drawer AI Prompt panel with 6 presets and validated Quick Launch."""

    def __init__(self, parent: tk.Widget, app: Any) -> None:
        self.app: Optional[Any] = app
        self._destroyed: bool = False
        self._suppress_modified: bool = False
        self._autosave_after_id: Optional[str] = None
        self._tooltips: List[Any] = []
        self._trace_ids: List[Tuple[Any, str]] = []
        self._last_tip_wrap: int = 240
        self.preset_buttons: Dict[str, ttk.Button] = {}
        self.quick_launch_buttons: Dict[str, ttk.Button] = {}
        self._quick_launch_tooltips: Dict[str, Any] = {}
        self._pa03_icon_refs: Dict[str, Any] = {}
        self._glossary_syncing: bool = False
        self._var_glossary_enabled: Optional[tk.BooleanVar] = None
        self.glossary_frame: Optional[tk.Frame] = None
        self.glossary_header_row: Optional[tk.Frame] = None
        self.glossary_actions_row: Optional[tk.Frame] = None
        self.chk_glossary_enable: Optional[ttk.Checkbutton] = None
        self.lbl_glossary_status: Optional[tk.Label] = None
        self.btn_paste_glossary: Optional[ttk.Button] = None
        self.btn_paste_ordinary: Optional[ttk.Button] = None
        self.btn_copy_ordinary: Optional[ttk.Button] = None

        t = app.theme
        u_sz = int(app.prefs.get("ui_font_size", 9))

        self.frame: Optional[tk.Frame] = tk.Frame(parent, bg=t["bg_panel"])
        self.frame.pack(fill="both", expand=True)

        # 1. Preset selector row: [ ★ 0 ] [ 1 ] [ 2 ] [ 3 ] [ 4 ] [ 5 ] + [ ↺ ]
        self.preset_row: Optional[tk.Frame] = tk.Frame(self.frame, bg=t["bg_panel"])
        self.preset_row.pack(side="top", fill="x", padx=6, pady=(2, 4))
        for col in range(len(SLOT_IDS)):
            self.preset_row.grid_columnconfigure(col, weight=1, uniform="ai_preset_slot")
        self.preset_row.grid_columnconfigure(len(SLOT_IDS), weight=0)

        for idx, slot_id in enumerate(SLOT_IDS):
            label = "★ 0" if slot_id == DEFAULT_SLOT_ID else slot_id
            btn = ttk.Button(
                self.preset_row,
                text=label,
                style="AIPreset.TButton",
                width=0,
                command=lambda sid=slot_id: self.select_preset(sid),
            )
            btn.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 2, 0))
            self.preset_buttons[slot_id] = btn
            tip_text = (
                "Default AI Prompt Preset (★ 0) — Built-in whole-story CSIF template"
                if slot_id == DEFAULT_SLOT_ID
                else f"AI Prompt Preset {slot_id} — User-editable slot (clear text for raw CSIF copy)"
            )
            self._track_tooltip(btn, tip_text)

        self.btn_reset_default: Optional[ttk.Button] = ttk.Button(
            self.preset_row,
            text="↺",
            style="AIPreset.TButton",
            width=0,
            command=self.on_reset_default,
        )
        self.btn_reset_default.grid(row=0, column=len(SLOT_IDS), sticky="e", padx=(4, 0))
        self._track_tooltip(
            self.btn_reset_default,
            "Reset Default Preset (★ 0) — Restore built-in CSIF template without touching presets 1–5",
        )

        # Bottom-anchored sections packed BEFORE expanding editor so they stay visible at 760x520
        # 4. Compact usage tip box
        self.tip_wrap: Optional[tk.Frame] = tk.Frame(
            self.frame, bg=t["bg_editor"], bd=1, relief="solid",
        )
        self.tip_wrap.pack(side="bottom", fill="x", padx=6, pady=(2, 6))
        self.lbl_usage_tip: Optional[tk.Label] = tk.Label(
            self.tip_wrap,
            text=(
                "Tip: Edit any preset or leave a slot empty to copy raw CSIF only. "
                "Paste AI output back with Ctrl+Shift+V."
            ),
            font=("Segoe UI", max(8, u_sz - 1)),
            bg=t["bg_editor"],
            fg=t["fg_muted"],
            justify="left",
            anchor="w",
            padx=6,
            pady=4,
            wraplength=self._last_tip_wrap,
        )
        self.lbl_usage_tip.pack(fill="x")
        self.tip_wrap.bind("<Configure>", self._on_tip_wrap_configure)

        # 3. Quick Launch row + 5 uniform target buttons
        self.quick_launch_frame: Optional[tk.Frame] = tk.Frame(self.frame, bg=t["bg_panel"])
        self.quick_launch_frame.pack(side="bottom", fill="x", padx=6, pady=(4, 2))

        self.ql_header: Optional[tk.Frame] = tk.Frame(self.quick_launch_frame, bg=t["bg_panel"])
        self.ql_header.pack(fill="x", pady=(0, 3))
        self.lbl_quick_launch: Optional[tk.Label] = tk.Label(
            self.ql_header,
            text="Quick Launch",
            font=("Segoe UI", max(8, u_sz), "bold"),
            bg=t["bg_panel"],
            fg=t["fg_text"],
            anchor="w",
        )
        self.lbl_quick_launch.pack(side="left")

        self.btn_quick_launch_settings: Optional[ttk.Button] = ttk.Button(
            self.ql_header,
            text="⚙",
            style="AIPreset.TButton",
            width=0,
            command=self._open_quick_launch_options,
        )
        self.btn_quick_launch_settings.pack(side="right")
        self._track_tooltip(
            self.btn_quick_launch_settings,
            "Configure AI Quick Launch URLs in Options & Settings",
        )

        self.ql_grid: Optional[tk.Frame] = tk.Frame(self.quick_launch_frame, bg=t["bg_panel"])
        self.ql_grid.pack(fill="x")
        for col in range(3):
            self.ql_grid.grid_columnconfigure(col, weight=1, uniform="ai_ql_btn")

        urls = self._get_quick_launch_urls()
        for idx, target in enumerate(QUICK_LAUNCH_TARGET_ORDER):
            row_i, col_i = divmod(idx, 3)
            btn = ttk.Button(
                self.ql_grid,
                text=target,
                style="AIQuickLaunch.TButton",
                width=0,
                command=lambda name=target: self.launch_target(name),
            )
            btn.grid(
                row=row_i,
                column=col_i,
                sticky="ew",
                padx=(0 if col_i == 0 else 2, 0),
                pady=(0 if row_i == 0 else 2, 0),
            )
            self.quick_launch_buttons[target] = btn
            tip = self._track_tooltip(btn, f"Open {target} ({urls.get(target, DEFAULT_QUICK_LAUNCH_TARGETS[target])})")
            if tip is not None:
                self._quick_launch_tooltips[target] = tip

        # 2. Primary full-width accent Copy button
        self.btn_copy_prompt: Optional[ttk.Button] = ttk.Button(
            self.frame,
            text="Copy All Script + Prompt to Clipboard",
            style="Pink.TButton",
            command=self._on_copy_clicked,
        )
        self.btn_copy_prompt.pack(side="bottom", fill="x", padx=6, pady=(4, 2))
        self._track_tooltip(
            self.btn_copy_prompt,
            "Copy full story CSIF script with active AI Prompt header (Ctrl+Shift+T)",
        )

        # 2b. Compact Glossary v4 controls & explicit route actions
        self.glossary_frame = tk.Frame(self.frame, bg=t["bg_panel"])
        self.glossary_frame.pack(side="bottom", fill="x", padx=6, pady=(2, 2))

        self.glossary_header_row = tk.Frame(self.glossary_frame, bg=t["bg_panel"])
        self.glossary_header_row.pack(fill="x", pady=(0, 2))

        self._var_glossary_enabled = tk.BooleanVar(master=self.frame, value=False)
        self.chk_glossary_enable = ttk.Checkbutton(
            self.glossary_header_row,
            text="Glossary v4",
            variable=self._var_glossary_enabled,
            command=self._on_glossary_toggle_clicked,
        )
        self.chk_glossary_enable.pack(side="left")
        self._track_tooltip(
            self.chk_glossary_enable,
            "Enable masking and XU003 protection. Choose the v4 folder in Options → MTL & XUAT Settings.",
        )

        self.lbl_glossary_status = tk.Label(
            self.glossary_header_row,
            text="Dormant",
            font=("Segoe UI", max(8, u_sz - 1)),
            bg=t["bg_panel"],
            fg=t["fg_muted"],
            anchor="e",
        )
        self.lbl_glossary_status.pack(side="right", fill="x", expand=True)

        self.glossary_actions_row = tk.Frame(self.glossary_frame, bg=t["bg_panel"])
        self.glossary_actions_row.pack(fill="x")
        for col in range(3):
            self.glossary_actions_row.grid_columnconfigure(col, weight=1, uniform="ai_gloss_act")

        self.btn_paste_glossary = ttk.Button(
            self.glossary_actions_row,
            text="Paste Glossary",
            style="AIPreset.TButton",
            width=0,
            command=self._on_paste_glossary_clicked,
        )
        self.btn_paste_glossary.grid(row=0, column=0, sticky="ew", padx=(0, 2))
        self._track_tooltip(
            self.btn_paste_glossary,
            "Validate and apply a Glossary v4 response from clipboard",
        )

        self.btn_paste_ordinary = ttk.Button(
            self.glossary_actions_row,
            text="Paste Ordinary",
            style="AIPreset.TButton",
            width=0,
            command=self._on_paste_ordinary_clicked,
        )
        self.btn_paste_ordinary.grid(row=0, column=1, sticky="ew", padx=1)
        self._track_tooltip(
            self.btn_paste_ordinary,
            "Paste an ordinary CSIF/text script from clipboard (Ctrl+Shift+V)",
        )

        self.btn_copy_ordinary = ttk.Button(
            self.glossary_actions_row,
            text="Copy Ordinary",
            style="AIPreset.TButton",
            width=0,
            command=self._on_copy_ordinary_clicked,
        )
        self.btn_copy_ordinary.grid(row=0, column=2, sticky="ew", padx=(2, 0))
        self._track_tooltip(
            self.btn_copy_ordinary,
            "Copy ordinary unmasked whole-story CSIF + AI Prompt without glossary masking",
        )

        # Always-visible prompt editor (expanding middle slot)
        self.editor_wrap: Optional[tk.Frame] = tk.Frame(
            self.frame, bg=t["bg_editor"], bd=1, relief="solid",
        )
        self.editor_wrap.pack(side="top", fill="both", expand=True, padx=6, pady=(0, 2))

        self._scroll_y: Optional[ttk.Scrollbar] = ttk.Scrollbar(self.editor_wrap, orient="vertical")
        self._scroll_y.pack(side="right", fill="y")

        self.txt_ai_prompt: Optional[tk.Text] = tk.Text(
            self.editor_wrap,
            wrap="word",
            undo=True,
            autoseparators=True,
            maxundo=-1,
            height=4,
            width=10,
            font=("Segoe UI", u_sz),
            bg=t["bg_editor"],
            fg=t["fg_text"],
            insertbackground=t["misora_pink"],
            selectbackground=t["highlight_bg"],
            selectforeground=t["fg_text"],
            padx=6,
            pady=5,
            bd=0,
            relief="flat",
            exportselection=False,
            yscrollcommand=self._scroll_y.set,
        )
        self.txt_ai_prompt.pack(side="left", fill="both", expand=True)
        self._scroll_y.config(command=self.txt_ai_prompt.yview)

        # Strictly isolate from MisoraShortcuts and root story shortcuts
        self._bind_local_shortcuts()
        self.txt_ai_prompt.bind("<<Modified>>", self._on_text_modified)
        self.txt_ai_prompt.bind("<FocusOut>", self._on_focus_out)

        self.apply_theme()
        self._load_active_slot_into_widget()
        self.refresh_glossary_status()

    # ------------------------------------------------------------------
    # Internal helpers & store access
    # ------------------------------------------------------------------
    def _track_tooltip(self, widget: tk.Widget, text: str) -> Optional[Any]:
        _legacy_create_tooltip = resolve_legacy_callable("create_tooltip", create_tooltip)
        try:
            tip = _legacy_create_tooltip(widget, text, delay_ms=350)
            if tip is not None:
                self._tooltips.append(tip)
            return tip
        except Exception:
            return None

    def _is_app_tearing_down(self) -> bool:
        app = self.app
        if self._destroyed or app is None:
            return True
        if (
            getattr(app, "_destroyed", False)
            or getattr(app, "_teardown_done", False)
            or getattr(app, "_is_closing", False)
            or getattr(app, "_exit_in_progress", False)
        ):
            return True
        frame = self.frame
        if frame is not None:
            try:
                if not frame.winfo_exists():
                    return True
            except Exception:
                return True
        return False

    def _get_store(self) -> Dict[str, Any]:
        app = self.app
        if app is None:
            return default_preset_store()
        store = getattr(app, "_ai_prompt_presets", None)
        if not isinstance(store, dict) or not isinstance(store.get("slots"), dict):
            store = default_preset_store()
            app._ai_prompt_presets = store
        return store

    def _get_quick_launch_urls(self) -> Dict[str, str]:
        app = self.app
        if app is None:
            return dict(DEFAULT_QUICK_LAUNCH_TARGETS)
        urls = getattr(app, "_ai_quick_launch_urls", None)
        if not isinstance(urls, dict):
            urls = dict(DEFAULT_QUICK_LAUNCH_TARGETS)
            app._ai_quick_launch_urls = urls
        return urls

    def _cancel_autosave_job(self) -> None:
        job_id = self._autosave_after_id
        self._autosave_after_id = None
        if not job_id:
            return
        target = self.txt_ai_prompt or self.frame or self.app
        if target is not None:
            try:
                target.after_cancel(job_id)
            except Exception:
                pass

    def _schedule_autosave(self) -> None:
        if self._is_app_tearing_down():
            return
        self._cancel_autosave_job()
        widget = self.txt_ai_prompt
        if widget is None:
            return
        try:
            if widget.winfo_exists():
                self._autosave_after_id = widget.after(_AUTOSAVE_DELAY_MS, self._on_autosave_timer)
        except Exception:
            self._autosave_after_id = None

    def _on_autosave_timer(self) -> None:
        self._autosave_after_id = None
        if self._is_app_tearing_down():
            return
        self.flush_edits(save=True)

    def _on_tip_wrap_configure(self, event: tk.Event) -> None:
        if self._destroyed or self.lbl_usage_tip is None:
            return
        width = int(getattr(event, "width", 0) or 0)
        if width <= 20:
            return
        new_wrap = max(140, width - 14)
        if abs(new_wrap - self._last_tip_wrap) >= 4:
            self._last_tip_wrap = new_wrap
            try:
                if self.lbl_usage_tip.winfo_exists():
                    self.lbl_usage_tip.configure(wraplength=new_wrap)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Shortcut isolation on txt_ai_prompt
    # ------------------------------------------------------------------
    @staticmethod
    def _is_alt_event(event: Any) -> bool:
        return is_alt_modifier(getattr(event, "state", 0))

    def _bind_local_shortcuts(self) -> None:
        w = self.txt_ai_prompt
        if w is None:
            return

        def _on_ctrl_z(event: tk.Event) -> Optional[str]:
            if self._is_alt_event(event):
                return None
            is_shift = bool(int(getattr(event, "state", 0) or 0) & _SHIFT_MASK)
            try:
                if is_shift:
                    w.edit_redo()
                else:
                    w.edit_undo()
            except tk.TclError:
                pass
            return "break"

        def _on_ctrl_redo(event: tk.Event) -> Optional[str]:
            if self._is_alt_event(event):
                return None
            try:
                w.edit_redo()
            except tk.TclError:
                pass
            return "break"

        def _on_ctrl_a(event: tk.Event) -> Optional[str]:
            if self._is_alt_event(event):
                return None
            try:
                w.tag_remove("sel", "1.0", "end")
                w.tag_add("sel", "1.0", "end-1c")
                w.mark_set("insert", "end-1c")
                w.see("insert")
            except tk.TclError:
                pass
            return "break"

        def _on_ctrl_shift_t(event: tk.Event) -> Optional[str]:
            if self._is_alt_event(event):
                return None
            self._on_copy_clicked()
            return "break"

        def _on_ctrl_t(event: tk.Event) -> Optional[str]:
            if self._is_alt_event(event):
                return None
            if int(getattr(event, "state", 0) or 0) & _SHIFT_MASK:
                self._on_copy_clicked()
            return "break"

        def _block_story_shortcut(event: tk.Event) -> Optional[str]:
            if self._is_alt_event(event):
                return None
            return "break"

        w.bind("<Control-z>", _on_ctrl_z)
        w.bind("<Control-Z>", _on_ctrl_z)
        w.bind("<Control-y>", _on_ctrl_redo)
        w.bind("<Control-Y>", _on_ctrl_redo)
        w.bind("<Control-Shift-z>", _on_ctrl_redo)
        w.bind("<Control-Shift-Z>", _on_ctrl_redo)
        w.bind("<Control-a>", _on_ctrl_a)
        w.bind("<Control-A>", _on_ctrl_a)
        w.bind("<Control-Shift-t>", _on_ctrl_shift_t)
        w.bind("<Control-Shift-T>", _on_ctrl_shift_t)
        w.bind("<Control-t>", _on_ctrl_t)
        w.bind("<Control-T>", _on_ctrl_t)
        for key in _BLOCKED_STORY_CTRL_KEYS:
            w.bind(f"<Control-{key}>", _block_story_shortcut)
            w.bind(f"<Control-{key.upper()}>", _block_story_shortcut)

    def _on_text_modified(self, _event: Optional[tk.Event] = None) -> None:
        w = self.txt_ai_prompt
        if w is None:
            return
        try:
            if w.winfo_exists():
                w.edit_modified(False)
        except Exception:
            return
        if self._suppress_modified or self._is_app_tearing_down():
            return
        self._schedule_autosave()

    def _on_focus_out(self, _event: Optional[tk.Event] = None) -> None:
        if self._is_app_tearing_down():
            return
        w = self.txt_ai_prompt
        if w is None:
            return
        try:
            if not w.winfo_exists():
                return
        except Exception:
            return
        self.flush_edits(save=True)

    # ------------------------------------------------------------------
    # Preset synchronization, persistence & actions
    # ------------------------------------------------------------------
    def _load_active_slot_into_widget(self) -> None:
        w = self.txt_ai_prompt
        if self._destroyed or w is None:
            return
        store = self._get_store()
        active_slot = store.get("active_slot", DEFAULT_SLOT_ID)
        if active_slot not in SLOT_IDS:
            active_slot = DEFAULT_SLOT_ID
            store["active_slot"] = active_slot
        text = get_active_preset_text(store)
        self._suppress_modified = True
        try:
            if w.winfo_exists():
                w.delete("1.0", "end")
                if text:
                    w.insert("1.0", text)
                w.edit_reset()
                w.edit_modified(False)
        except Exception:
            pass
        finally:
            self._suppress_modified = False
        self._sync_preset_button_styles()

    def _sync_preset_button_styles(self) -> None:
        store = self._get_store()
        active = store.get("active_slot", DEFAULT_SLOT_ID)
        for slot_id, btn in self.preset_buttons.items():
            try:
                if btn.winfo_exists():
                    btn.configure(style="AIPresetActive.TButton" if slot_id == active else "AIPreset.TButton")
            except Exception:
                pass

    def sync_edits_to_memory(self) -> bool:
        """Sync widget text to the active preset slot in memory (zero disk I/O)."""
        w = self.txt_ai_prompt
        if w is None:
            return False
        try:
            if not w.winfo_exists():
                return False
            current_text = w.get("1.0", "end-1c")
        except Exception:
            return False
        store = self._get_store()
        active = store.get("active_slot", DEFAULT_SLOT_ID)
        if active not in SLOT_IDS:
            active = DEFAULT_SLOT_ID
            store["active_slot"] = active
        return set_preset_slot_text(store, active, current_text)

    def flush_edits(self, *, save: bool = True) -> bool:
        """Cancel pending debounce, sync in-memory edits, and optionally persist if changed."""
        self._cancel_autosave_job()
        changed = self.sync_edits_to_memory()
        if save and changed and not self._is_app_tearing_down():
            app = self.app
            if app is not None and callable(getattr(app, "_save_user_prefs", None)):
                app._save_user_prefs(silent=True)
        return changed

    def get_current_prompt_text(self) -> str:
        """Return live prompt text from the editor (or active preset fallback)."""
        w = self.txt_ai_prompt
        if w is not None:
            try:
                if w.winfo_exists():
                    return w.get("1.0", "end-1c")
            except Exception:
                pass
        return get_active_preset_text(self._get_store())

    def select_preset(self, slot_id: str) -> None:
        """Switch active AI Prompt preset slot, preserving current edits."""
        if self._is_app_tearing_down() or slot_id not in SLOT_IDS:
            return
        self._cancel_autosave_job()
        text_changed = self.sync_edits_to_memory()
        store = self._get_store()
        slot_changed = store.get("active_slot") != slot_id
        store["active_slot"] = slot_id
        self._load_active_slot_into_widget()
        if (text_changed or slot_changed) and not self._is_app_tearing_down():
            app = self.app
            if app is not None and callable(getattr(app, "_save_user_prefs", None)):
                app._save_user_prefs(silent=True)

    def on_reset_default(self) -> None:
        """Restore preset ★ 0 to the built-in CSIF template without touching presets 1..5."""
        if self._is_app_tearing_down():
            return
        self._cancel_autosave_job()
        self.sync_edits_to_memory()
        store = self._get_store()
        reset_default_preset(store)
        if store.get("active_slot") == DEFAULT_SLOT_ID:
            self._load_active_slot_into_widget()
        app = self.app
        if app is not None:
            if callable(getattr(app, "_save_user_prefs", None)):
                app._save_user_prefs(silent=True)
            if callable(getattr(app, "show_toast", None)):
                app.show_toast("Default AI Prompt (★ 0) restored.")

    def _on_copy_clicked(self) -> None:
        if self._is_app_tearing_down():
            return
        self.flush_edits(save=True)
        app = self.app
        if app is not None and callable(getattr(app, "on_copy_ai_prompt", None)):
            app.on_copy_ai_prompt()

    def _on_copy_ordinary_clicked(self) -> None:
        if self._is_app_tearing_down():
            return
        self.flush_edits(save=True)
        app = self.app
        if app is not None and callable(getattr(app, "on_copy_ordinary_script", None)):
            app.on_copy_ordinary_script()
        elif app is not None and callable(getattr(app, "on_copy_ai_prompt", None)):
            app.on_copy_ai_prompt()

    def _on_paste_glossary_clicked(self) -> None:
        if self._is_app_tearing_down():
            return
        app = self.app
        if app is not None and callable(getattr(app, "on_paste_glossary_response", None)):
            app.on_paste_glossary_response()

    def _on_paste_ordinary_clicked(self) -> None:
        if self._is_app_tearing_down():
            return
        app = self.app
        if app is not None and callable(getattr(app, "on_paste_ordinary_script", None)):
            app.on_paste_ordinary_script()
        elif app is not None and callable(getattr(app, "on_paste_cross_box", None)):
            app.on_paste_cross_box()

    def _on_glossary_toggle_clicked(self) -> None:
        if self._is_app_tearing_down() or self._glossary_syncing:
            return
        app = self.app
        var = self._var_glossary_enabled
        if app is None or var is None:
            return
        desired = bool(var.get())
        handler = getattr(app, "_on_toggle_glossary_from_panel", None)
        if callable(handler):
            handler(desired)
        self.refresh_glossary_status()

    def refresh_glossary_status(self) -> None:
        """Synchronize glossary toggle and status label from committed app state (zero disk I/O)."""
        if self._destroyed:
            return
        app = self.app
        cfg = getattr(app, "glossary_config", None) if app is not None else None
        enabled = bool(getattr(cfg, "enabled", False))
        armed = bool(getattr(cfg, "is_armed", False))
        load_status = str(getattr(app, "_glossary_last_load_status", "unchecked") if app is not None else "unchecked")
        if cfg is not None and callable(getattr(cfg, "runtime_state", None)):
            status_text = cfg.runtime_state(load_status)
        else:
            status_text = "Dormant"

        self._glossary_syncing = True
        try:
            if self._var_glossary_enabled is not None:
                self._var_glossary_enabled.set(enabled)
        except Exception:
            pass
        finally:
            self._glossary_syncing = False

        if self.lbl_glossary_status is not None:
            try:
                if self.lbl_glossary_status.winfo_exists():
                    self.lbl_glossary_status.configure(text=status_text)
            except Exception:
                pass
        if self.btn_paste_glossary is not None:
            try:
                if self.btn_paste_glossary.winfo_exists():
                    self.btn_paste_glossary.configure(state="normal" if armed else "disabled")
            except Exception:
                pass

    def _open_quick_launch_options(self) -> None:
        if self._is_app_tearing_down():
            return
        app = self.app
        if app is not None and callable(getattr(app, "_open_options_dialog", None)):
            app._open_options_dialog("ai_quick_launch")

    def refresh_quick_launch_tooltips(self) -> None:
        """Sync Quick Launch button tooltips with current configured URLs."""
        if self._destroyed:
            return
        urls = self._get_quick_launch_urls()
        for target, tip in self._quick_launch_tooltips.items():
            url = urls.get(target, DEFAULT_QUICK_LAUNCH_TARGETS[target])
            if tip is not None and callable(getattr(tip, "set_text", None)):
                try:
                    tip.set_text(f"Open {target} ({url})")
                except Exception:
                    pass

    def launch_target(self, target_name: str) -> bool:
        """Re-validate configured URL fail-closed and open in default browser."""
        if self._is_app_tearing_down():
            return False
        app = self.app
        urls = self._get_quick_launch_urls()
        raw_url = urls.get(target_name, DEFAULT_QUICK_LAUNCH_TARGETS.get(target_name, ""))
        ok, norm_url, err = validate_quick_launch_url(raw_url)
        if not ok:
            msg = f"Blocked invalid URL for {target_name}: {err}"
            if app is not None:
                if callable(getattr(app, "show_toast", None)):
                    app.show_toast(msg, is_error=True)
                if callable(getattr(app, "set_status", None)):
                    app.set_status(msg, is_error=True)
            return False

        _legacy_wb = resolve_legacy_symbol("webbrowser", webbrowser)
        try:
            opened = _legacy_wb.open(norm_url, new=2)
        except Exception as exc:
            msg = f"Failed to open {target_name} in browser: {exc}"
            if app is not None:
                if callable(getattr(app, "show_toast", None)):
                    app.show_toast(msg, is_error=True)
                if callable(getattr(app, "set_status", None)):
                    app.set_status(msg, is_error=True)
            return False

        if opened is False:
            msg = f"Browser refused to open {target_name}."
            if app is not None:
                if callable(getattr(app, "show_toast", None)):
                    app.show_toast(msg, is_error=True)
                if callable(getattr(app, "set_status", None)):
                    app.set_status(msg, is_error=True)
            return False

        if app is not None and callable(getattr(app, "set_status", None)):
            app.set_status(f"Opened {target_name} ({norm_url})")
        return True

    def _load_pa03_icon(self, target: str, *, is_dark: bool) -> Any:
        """Load a theme-aware PA-03 AI brand icon via app.get_icon with graceful fallback."""
        icon_key = _QUICK_LAUNCH_ICON_KEYS.get(target)
        if not icon_key:
            return None
        variant = "dark" if is_dark else "light"
        icon_name = f"pa03/{variant}/{icon_key}"
        app = self.app
        getter = getattr(app, "get_icon", None) if app is not None else None
        if callable(getter):
            try:
                ico = getter(icon_name, (14, 14), dpi_aware=True)
                if ico is not None:
                    return ico
            except Exception:
                pass
        try:
            return get_icon(icon_name, size=(14, 14), master=app, dpi_aware=True)
        except Exception:
            return None

    def _refresh_quick_launch_icons(self, *, is_dark: bool) -> None:
        """Apply light/dark PA-03 brand icons to the 5 Quick Launch buttons."""
        if self._destroyed:
            return
        self._pa03_icon_refs.clear()
        for target, btn in self.quick_launch_buttons.items():
            try:
                if not btn.winfo_exists():
                    continue
                ico = self._load_pa03_icon(target, is_dark=is_dark)
                if ico is not None:
                    self._pa03_icon_refs[target] = ico
                    btn.configure(text=f" {target}", image=ico, compound="left")
                else:
                    btn.configure(text=target, image="", compound="none")
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Live theming & idempotent teardown
    # ------------------------------------------------------------------
    def apply_theme(self) -> None:
        """Apply WCAG >= 4.5 contrast styling across Light and Dark themes."""
        if self._destroyed or self.app is None:
            return
        app = self.app
        t = app.theme
        u_sz = int(app.prefs.get("ui_font_size", 9))
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)

        panel_bg = t["bg_panel"]
        editor_bg = t["bg_editor"]
        from ui.theme_utils import action_colors
        accent_bg, accent_hover, accent_press = action_colors(t)

        panel_fg = _legacy_best_contrast_fg(panel_bg, t["fg_text"], "#ffffff")
        editor_fg = _legacy_best_contrast_fg(editor_bg, t["fg_text"], "#ffffff")
        hl_fg = _legacy_best_contrast_fg(t["highlight_bg"], t["fg_text"], "#ffffff")
        accent_fg = _legacy_best_contrast_fg(accent_bg)
        accent_hover_fg = _legacy_best_contrast_fg(accent_hover)
        accent_press_fg = _legacy_best_contrast_fg(accent_press)
        tip_fg = _wcag_muted_fg(t["fg_muted"], editor_bg, editor_fg, min_ratio=4.6)

        if callable(getattr(app, "_is_dark_color", None)):
            is_dark = bool(app._is_dark_color(panel_bg))
        else:
            is_dark = wcag_relative_luminance(panel_bg) < 0.179
        btn_bg = _shift_hex_color(panel_bg, 10 if is_dark else -8)
        btn_hover = _shift_hex_color(panel_bg, 22 if is_dark else -16)
        btn_press = _shift_hex_color(panel_bg, -6 if is_dark else -24)
        btn_fg = _ensure_wcag_fg(t["fg_text"], btn_bg, "#14141a", "#ffffff", min_ratio=4.5)
        btn_hover_fg = _ensure_wcag_fg(t["fg_text"], btn_hover, "#14141a", "#ffffff", min_ratio=4.5)
        btn_press_fg = _ensure_wcag_fg(t["fg_text"], btn_press, "#14141a", "#ffffff", min_ratio=4.5)

        try:
            style = ttk.Style(app)
            compact_font = ("Segoe UI", max(8, u_sz - 1), "bold")
            ql_font = ("Segoe UI", max(8, u_sz - 1))
            style.configure(
                "DrawerTab.TButton",
                background=btn_bg,
                foreground=btn_fg,
                bordercolor=t["border"],
                lightcolor=btn_bg,
                darkcolor=btn_bg,
                focuscolor=accent_bg,
                padding=(5, 3),
                font=compact_font,
            )
            style.map(
                "DrawerTab.TButton",
                background=[("pressed", btn_press), ("active", btn_hover), ("!active", btn_bg)],
                foreground=[("pressed", btn_press_fg), ("active", btn_hover_fg), ("!active", btn_fg)],
            )
            style.configure(
                "DrawerTabActive.TButton",
                background=accent_bg,
                foreground=accent_fg,
                bordercolor=accent_bg,
                lightcolor=accent_bg,
                darkcolor=accent_bg,
                focuscolor=accent_hover,
                padding=(5, 3),
                font=compact_font,
            )
            style.map(
                "DrawerTabActive.TButton",
                background=[("pressed", accent_press), ("active", accent_hover), ("!active", accent_bg)],
                foreground=[("pressed", accent_press_fg), ("active", accent_hover_fg), ("!active", accent_fg)],
            )
            style.configure(
                "AIPreset.TButton",
                background=btn_bg,
                foreground=btn_fg,
                bordercolor=t["border"],
                lightcolor=btn_bg,
                darkcolor=btn_bg,
                focuscolor=accent_bg,
                padding=(2, 3),
                font=compact_font,
            )
            style.map(
                "AIPreset.TButton",
                background=[("pressed", btn_press), ("active", btn_hover), ("!active", btn_bg)],
                foreground=[("pressed", btn_press_fg), ("active", btn_hover_fg), ("!active", btn_fg)],
            )
            style.configure(
                "AIPresetActive.TButton",
                background=accent_bg,
                foreground=accent_fg,
                bordercolor=accent_bg,
                lightcolor=accent_bg,
                darkcolor=accent_bg,
                focuscolor=accent_hover,
                padding=(2, 3),
                font=compact_font,
            )
            style.map(
                "AIPresetActive.TButton",
                background=[("pressed", accent_press), ("active", accent_hover), ("!active", accent_bg)],
                foreground=[("pressed", accent_press_fg), ("active", accent_hover_fg), ("!active", accent_fg)],
            )
            style.configure(
                "AIQuickLaunch.TButton",
                background=btn_bg,
                foreground=btn_fg,
                bordercolor=t["border"],
                lightcolor=btn_bg,
                darkcolor=btn_bg,
                focuscolor=accent_bg,
                padding=(4, 3),
                font=ql_font,
            )
            style.map(
                "AIQuickLaunch.TButton",
                background=[("pressed", btn_press), ("active", btn_hover), ("!active", btn_bg)],
                foreground=[("pressed", btn_press_fg), ("active", btn_hover_fg), ("!active", btn_fg)],
            )
        except Exception:
            pass

        for frm in (
            self.frame,
            self.preset_row,
            self.quick_launch_frame,
            self.ql_header,
            self.ql_grid,
            self.glossary_frame,
            self.glossary_header_row,
            self.glossary_actions_row,
        ):
            if frm is not None:
                try:
                    if frm.winfo_exists():
                        frm.configure(bg=panel_bg)
                except Exception:
                    pass

        if self.lbl_glossary_status is not None:
            try:
                if self.lbl_glossary_status.winfo_exists():
                    g_fg = _wcag_muted_fg(t["fg_muted"], panel_bg, panel_fg, min_ratio=4.6)
                    self.lbl_glossary_status.configure(bg=panel_bg, fg=g_fg, font=("Segoe UI", max(8, u_sz - 1)))
            except Exception:
                pass

        for box in (self.editor_wrap, self.tip_wrap):
            if box is not None:
                try:
                    if box.winfo_exists():
                        box.configure(bg=editor_bg, highlightbackground=t["border"])
                except Exception:
                    pass

        if self.lbl_quick_launch is not None:
            try:
                if self.lbl_quick_launch.winfo_exists():
                    self.lbl_quick_launch.configure(bg=panel_bg, fg=panel_fg, font=("Segoe UI", max(8, u_sz), "bold"))
            except Exception:
                pass

        if self.lbl_usage_tip is not None:
            try:
                if self.lbl_usage_tip.winfo_exists():
                    self.lbl_usage_tip.configure(bg=editor_bg, fg=tip_fg, font=("Segoe UI", max(8, u_sz - 1)))
            except Exception:
                pass

        if self.txt_ai_prompt is not None:
            try:
                if self.txt_ai_prompt.winfo_exists():
                    from ui.theme_utils import get_text_selection_palette
                    sel_pal = get_text_selection_palette(t)
                    self.txt_ai_prompt.configure(
                        bg=editor_bg,
                        fg=editor_fg,
                        insertbackground=t["misora_pink"],
                        selectbackground=sel_pal["bg"],
                        selectforeground=sel_pal["fg"],
                        inactiveselectbackground=sel_pal["inactive_bg"],
                        font=("Segoe UI", u_sz),
                    )
            except Exception:
                pass

        self._refresh_quick_launch_icons(is_dark=is_dark)
        self._sync_preset_button_styles()

    def is_descendant_widget(self, widget: Any) -> bool:
        """Return True if `widget` is `txt_ai_prompt` or any descendant of this panel."""
        if widget is None or self.frame is None:
            return False
        if widget is self.txt_ai_prompt or widget is self.frame:
            return True
        cur = widget
        visited = 0
        while cur is not None and visited < 32:
            if cur is self.frame or cur is self.txt_ai_prompt:
                return True
            cur = getattr(cur, "master", None)
            visited += 1
        return False

    def destroy(self) -> None:
        """Idempotent teardown: cancel timers, sync in-memory only, break tooltip/app cycles."""
        if self._destroyed:
            return
        self._cancel_autosave_job()
        self.sync_edits_to_memory()
        self._destroyed = True

        for variable, trace_id in self._trace_ids:
            try:
                variable.trace_remove("write", trace_id)
            except Exception:
                pass
        self._trace_ids.clear()

        for tip in self._tooltips:
            if tip is not None and hasattr(tip, "on_destroy"):
                try:
                    tip.on_destroy()
                except Exception:
                    pass
            widget = getattr(tip, "widget", None)
            try:
                if widget is not None and getattr(widget, "_tooltip", None) is tip:
                    widget._tooltip = None
            except Exception:
                pass
            for attr in ("widget", "_label", "tip_window"):
                try:
                    setattr(tip, attr, None)
                except Exception:
                    pass
        self._tooltips.clear()
        self._quick_launch_tooltips.clear()

        self._pa03_icon_refs.clear()
        self.preset_buttons.clear()
        self.quick_launch_buttons.clear()
        self.txt_ai_prompt = None
        self._scroll_y = None
        self.editor_wrap = None
        self.btn_copy_prompt = None
        self.btn_reset_default = None
        self.btn_quick_launch_settings = None
        self.lbl_quick_launch = None
        self.lbl_usage_tip = None
        self.tip_wrap = None
        self.quick_launch_frame = None
        self.ql_header = None
        self.ql_grid = None
        self.glossary_frame = None
        self.glossary_header_row = None
        self.glossary_actions_row = None
        self.chk_glossary_enable = None
        self.lbl_glossary_status = None
        self.btn_paste_glossary = None
        self.btn_paste_ordinary = None
        self.btn_copy_ordinary = None
        self._var_glossary_enabled = None
        self.preset_row = None
        self.frame = None
        self.app = None
