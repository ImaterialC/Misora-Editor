"""Docked MTL Drawer presentation, cache, scratchpad, and queue polling."""

from __future__ import annotations

import hashlib
import queue
import threading
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from core.mtl_engine import MTLConfig, _call_with_supported_kwargs, translate_async
from ui.legacy_seam import resolve_legacy_callable, resolve_legacy_symbol
from ui.theme_utils import best_contrast_fg
from ui.widgets import create_tooltip
from ui import mtl_drawer_helpers as drawer, xuat_cache

if TYPE_CHECKING:
    from core.story_ast import Box


def _safe_inst_get(obj: Any, attr: str, default: Any = None) -> Any:
    """Read an optional instance attribute without triggering tkinter.Tk.__getattr__ recursion on __new__ stubs."""
    if obj is None:
        return default
    if hasattr(obj, "__dict__"):
        return vars(obj).get(attr, default)
    return getattr(obj, attr, default)


def _fallback_get_box_uid(box: Any) -> Optional[int]:
    """Get runtime UID from a Box, falling back to its primary segment record UID (S06 / BUG-12)."""
    if box is None:
        return None
    uid = getattr(box, "uid", None)
    if uid is not None and uid != 0:
        return uid
    if hasattr(box, "segs") and box.segs and getattr(box.segs[0], "record", None):
        return getattr(box.segs[0].record, "uid", None)
    return uid


def _fallback_hash_mtl_source(text: str) -> str:
    """Mirror the legacy canonical SHA-256 source identity helper."""
    return hashlib.sha256((text or "").strip().encode("utf-8")).hexdigest()


def _destroy_mtl_drawer_child(widget: tk.Widget) -> None:
    """Destroy a Tk child widget while keeping Tkinter's parent-child registry in sync."""
    parent = getattr(widget, "master", None)
    children = getattr(parent, "children", None)
    widget_name = getattr(widget, "_name", None)
    if isinstance(children, dict) and widget_name in children:
        del children[widget_name]
    tk.BaseWidget.destroy(widget)


def _engine_display_label(engine_name: str) -> str:
    return drawer.display_name(engine_name)


def _open_engine_config(app: Any, engine_name: str) -> None:
    """Jump straight to Options & Settings -> MTL & XUAT Settings -> matching engine tab."""
    opener = getattr(app, "_open_options_dialog", None)
    if callable(opener):
        modal = opener(category="mtl")
        selector = getattr(modal, "select_mtl_engine", None) if modal is not None else None
        if callable(selector):
            selector(engine_name)
        return
    fallback = getattr(app, "on_open_mtl_settings", None)
    if callable(fallback):
        fallback()


def _set_card_status(
    card: Optional[Dict[str, Any]],
    text: str,
    tooltip: Optional[str] = None,
    *,
    show_error_bar: bool = False,
    error_detail: str = "",
) -> None:
    if not isinstance(card, dict):
        return
    xuat_cache.set_card_status(
        card,
        text,
        tooltip if tooltip is not None else text,
        show_error_bar=show_error_bar,
        error_detail=error_detail,
    )


def _resize_drawer_err_bars(cards: Any, bar_width: int) -> None:
    if not isinstance(cards, dict):
        return
    for card in cards.values():
        xuat_cache.update_err_bar_wrap(card, bar_width)


def _format_card_error(error_text: str) -> Tuple[str, str]:
    """Return crisp non-truncated (short_status, scrubbed_full_detail) for an engine card error."""
    import re
    raw = str(error_text or "Translation failed").strip()
    detail = xuat_cache.sanitize_card_error_text(raw)
    low = detail.lower()
    if "requires saved user consent" in low or "saved user consent" in low or "active plugin runtime" in low:
        return ("Consent required", detail)
    if "not configured" in low or "not set" in low:
        return ("Not configured", detail)
    http_m = re.search(r"\bhttp(?:\s+error)?\s+(\d{3})\b", low)
    if http_m:
        return (f"HTTP {http_m.group(1)}", detail)
    if "http error" in low or "offline http error" in low:
        return ("HTTP error", detail)
    if "connection refused" in low or "winerror 10061" in low or "actively refused" in low:
        return ("Connection refused", detail)
    if "timed out" in low or "timeout" in low or "deadline" in low:
        return ("Timed out", detail)
    if "not found" in low or "invalid pe" in low or "reparse" in low or "invalid path" in low or "not 32-bit" in low:
        return ("Invalid path", detail)
    if "invalid" in low and "response" in low:
        return ("Invalid response", detail)
    return ("Error", detail)


def _check_offline_engine_readiness(app: Any, engine_name: str) -> Optional[Tuple[str, str]]:
    """Fail closed when an offline engine lacks saved paths/URL or S1 consent."""
    from core.mtl_plugins import OFFLINE_ENGINES

    if engine_name not in OFFLINE_ENGINES:
        return None
    runtime = _safe_inst_get(app, "_mtl_plugin_runtime", None)
    cfg = _safe_inst_get(app, "mtl_config", None)
    if runtime is None or cfg is None:
        return (
            "Consent required",
            f"{_engine_display_label(engine_name)} requires active runtime and saved user consent "
            f"(configure and save in MTL Settings).",
        )
    try:
        runtime.require_consent(engine_name, cfg)
        return None
    except ValueError as exc:
        detail = str(exc)
        if engine_name == "ATLAS V14 (32-bit Bridge)":
            py32 = (getattr(cfg, "atlas_python32_path", "") or "").strip()
            dll_dir = (getattr(cfg, "atlas_dll_dir", "") or "").strip()
            if not py32 or not dll_dir:
                return (
                    "Not configured",
                    "ATLAS V14 paths are not set. Configure 32-bit Python & ATLAS directory "
                    "and save user consent in MTL Settings.",
                )
        elif engine_name == "Custom Offline CLI" and not getattr(cfg, "custom_cli_exe", ""):
            return ("Not configured", "Choose a console executable in MTL Settings.")
        elif engine_name == "Local / Sugoi":
            if not (getattr(cfg, "local_mtl_url", "") or "").strip():
                return ("Not configured", "Sugoi URL is not set. Configure and save in MTL Settings.")
        elif engine_name == "Custom Offline HTTP":
            if not (getattr(cfg, "custom_offline_http_url", "") or "").strip():
                return ("Not configured", "Local HTTP URL is not set. Configure and save in MTL Settings.")
        return ("Consent required", detail)


class MtlDrawerMixin:
    """Docked MTL Drawer presentation and UI-thread queue behavior."""

    _MTL_DRAWER_ENGINE_ORDER: Tuple[str, ...] = (
        "XUAT Cache",
        "Google",
        "DeepL",
        "Local / Sugoi",
        "Custom Offline HTTP",
        "ATLAS V14 (32-bit Bridge)",
        "Custom Offline CLI",
        "LLM / OpenAI",
    )

    _MTL_DRAWER_PAID_ENGINES: Tuple[str, ...] = ("DeepL", "LLM / OpenAI")

    _MTL_DRAWER_CACHE_MAX: int = 256

    _MTL_GLOBE_URLS: Dict[str, str] = {
        "Google": "https://translate.google.com/",
        "DeepL": "https://www.deepl.com/translator",
    }

    def on_open_translator_assistant(self) -> None:
        """Toggle the docked right-side MTL Drawer tab (FEAT-12)."""
        self._toggle_side_drawer("mtl")

    def _build_mtl_tab(self, parent: tk.Frame) -> None:
        """Build the docked MTL Drawer tab (Dialogue 1-box multi-engine stack)."""
        _legacy_create_tooltip = resolve_legacy_callable("create_tooltip", create_tooltip)
        t = self.theme

        # Top controls: Mode selector (row 1) + dedicated Refresh All bar (row 2, Dialogue-only)
        hdr = self._tag_role(tk.Frame(parent, bg=t["bg_panel"]), "panel")
        hdr.pack(fill="x", padx=6, pady=(2, 2))

        self.btn_mtl_mode_dialogue = ttk.Button(
            hdr,
            text="Dialogue",
            style="Pink.TButton",
            command=lambda: self._set_mtl_drawer_mode("dialogue"),
        )
        self.btn_mtl_mode_dialogue.pack(side="left", padx=(0, 3))
        _legacy_create_tooltip(self.btn_mtl_mode_dialogue, "Dialogue (1-Box) multi-engine stack")

        self.btn_mtl_mode_all_script = ttk.Button(
            hdr,
            text="All Script",
            style="TButton",
            command=lambda: self._set_mtl_drawer_mode("all_script"),
        )
        self.btn_mtl_mode_all_script.pack(side="left", padx=(0, 4))
        _legacy_create_tooltip(self.btn_mtl_mode_all_script, "All Script batch MTL (2-widget list + scratchpad)")

        refresh_bar = self._tag_role(tk.Frame(parent, bg=t["bg_panel"]), "panel")
        refresh_bar.pack(fill="x", padx=6, pady=(0, 4))
        self._mtl_refresh_bar = refresh_bar
        drawer.attach_live_toggle(self, refresh_bar)

        self.ico_refresh = self.get_icon("refresh", (14, 14))
        self.btn_mtl_refresh_all = ttk.Button(
            refresh_bar,
            text="Refresh All" if self.ico_refresh else "↻ Refresh All",
            image=self.ico_refresh,
            compound="left" if self.ico_refresh else "none",
            style="Pink.TButton",
            command=self._on_mtl_drawer_refresh_all,
        )
        self.btn_mtl_refresh_all.pack(side="right")
        _legacy_create_tooltip(self.btn_mtl_refresh_all, "Refresh all enabled engines for current box")

        # Active box context bar
        ctx_bar = self._tag_role(tk.Frame(parent, bg=t["bg_panel"]), "panel")
        ctx_bar.pack(fill="x", padx=6, pady=(0, 4))
        self._mtl_dialogue_ctx_bar = ctx_bar

        self.lbl_mtl_box_info = self._tag_role(
            tk.Label(ctx_bar, text="Box 0 / 0", bg=t["bg_panel"], fg=t["misora_pink"], anchor="w"),
            "label_accent",
        )
        self.lbl_mtl_box_info.pack(fill="x")

        self.lbl_mtl_source_preview = self._tag_role(
            tk.Label(
                ctx_bar,
                text="Open a story document to translate.",
                bg=t["bg_panel"],
                fg=t["fg_muted"],
                anchor="w",
                justify="left",
                wraplength=280,
            ),
            "label_muted",
        )
        self.lbl_mtl_source_preview.pack(fill="x", pady=(2, 0))

        # Scrollable vertical stack of enabled engine cards (engine toggles live in Translator > Enabled Engines)
        wrap = self._tag_role(tk.Frame(parent, bg=t["bg_editor"], bd=1, relief="solid"), "editor_box")
        wrap.pack(fill="both", expand=True, padx=4, pady=(0, 6))
        self._mtl_dialogue_wrap = wrap

        self._mtl_drawer_canvas = self._tag_role(
            tk.Canvas(wrap, bg=t["bg_panel"], highlightthickness=0, bd=0),
            "panel",
        )
        vscroll = ttk.Scrollbar(wrap, orient="vertical", command=self._mtl_drawer_canvas.yview)
        vscroll.pack(side="right", fill="y")
        self._mtl_drawer_canvas.pack(side="left", fill="both", expand=True)
        self._mtl_drawer_canvas.configure(yscrollcommand=vscroll.set)

        self.mtl_cards_body = self._tag_role(tk.Frame(self._mtl_drawer_canvas, bg=t["bg_panel"]), "panel")
        win_id = self._mtl_drawer_canvas.create_window((0, 0), window=self.mtl_cards_body, anchor="nw")

        self.mtl_cards_body.bind(
            "<Configure>",
            lambda _e: self._mtl_drawer_canvas.configure(scrollregion=self._mtl_drawer_canvas.bbox("all")),
        )
        self._mtl_drawer_canvas.bind(
            "<Configure>",
            lambda e: (
                self._mtl_drawer_canvas.itemconfigure(win_id, width=max(180, e.width)),
                self.lbl_mtl_source_preview.configure(wraplength=max(160, e.width - 12))
                if hasattr(self, "lbl_mtl_source_preview") and self.lbl_mtl_source_preview.winfo_exists()
                else None,
                _resize_drawer_err_bars(_safe_inst_get(self, "_mtl_drawer_cards", None), max(168, e.width - 12)),
            ),
        )

        self._build_mtl_all_script_pane(parent)
        self._rebuild_mtl_drawer_cards()

    def _build_mtl_all_script_pane(self, parent: tk.Frame) -> None:
        """Build the All Script MTL mode pane: 1 single-engine selector + exact 2 tk.Text widgets (FEAT-13, NO-03)."""
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        _legacy_create_tooltip = resolve_legacy_callable("create_tooltip", create_tooltip)
        t = self.theme
        editor_fg = _legacy_best_contrast_fg(t["bg_editor"], t["fg_text"], "#ffffff")

        pane = self._tag_role(tk.Frame(parent, bg=t["bg_panel"]), "panel")
        self.mtl_all_script_frame = pane

        # Top single-engine selector
        top_bar = self._tag_role(tk.Frame(pane, bg=t["bg_panel"]), "panel")
        top_bar.pack(fill="x", padx=2, pady=(0, 4))

        self._tag_role(
            tk.Label(top_bar, text="Engine:", bg=t["bg_panel"], fg=t["fg_muted"], anchor="w"),
            "label_muted",
        ).pack(side="left", padx=(0, 4))

        default_eng = getattr(self.mtl_config, "active_engine", "Google") or "Google"
        if default_eng not in self._MTL_DRAWER_ENGINE_ORDER:
            default_eng = "Google"
        self.var_mtl_all_engine = tk.StringVar(master=self, value=default_eng)
        self.cmb_mtl_all_engine = ttk.Combobox(
            top_bar,
            state="readonly",
            width=25,
        )
        self.cmb_mtl_all_engine.pack(side="left", fill="x", expand=True)
        drawer.bind_selector(self.cmb_mtl_all_engine, self._MTL_DRAWER_ENGINE_ORDER,
                             self.var_mtl_all_engine, self.mtl_config)
        self.cmb_mtl_all_engine.bind("<<ComboboxSelected>>", self._on_mtl_all_engine_changed, add="+")
        _legacy_create_tooltip(self.cmb_mtl_all_engine, "Select single MTL engine for All Script batch mode")

        # Action bar: Refresh Selected, Apply Selected, Translate All, Apply All
        act_bar = self._tag_role(tk.Frame(pane, bg=t["bg_panel"]), "panel")
        act_bar.pack(fill="x", padx=2, pady=(0, 4))

        self.btn_mtl_all_refresh_sel = ttk.Button(
            act_bar,
            text="Refresh Selected" if getattr(self, "ico_refresh", None) else "↻ Refresh Selected",
            image=getattr(self, "ico_refresh", None),
            compound="left" if getattr(self, "ico_refresh", None) else "none",
            style="Small.TButton",
            command=self._on_mtl_all_script_refresh_selected,
        )
        self.btn_mtl_all_refresh_sel.pack(side="left", padx=(0, 3))
        _legacy_create_tooltip(self.btn_mtl_all_refresh_sel, "Refresh selected box (bypass session cache)")

        self.btn_mtl_all_apply_sel = ttk.Button(
            act_bar,
            text="← Apply Selected",
            style="Small.TButton",
            command=self._on_mtl_all_script_apply_selected,
        )
        self.btn_mtl_all_apply_sel.pack(side="left", padx=(0, 3))
        _legacy_create_tooltip(self.btn_mtl_all_apply_sel, "Apply scratchpad to selected box (enforces lock)")

        act_bar2 = self._tag_role(tk.Frame(pane, bg=t["bg_panel"]), "panel")
        act_bar2.pack(fill="x", padx=2, pady=(0, 4))

        self.btn_mtl_all_translate = ttk.Button(
            act_bar2,
            text="Translate All",
            style="Pink.TButton",
            command=self._on_mtl_all_script_translate_all,
        )
        self.btn_mtl_all_translate.pack(side="left", padx=(0, 3))
        _legacy_create_tooltip(self.btn_mtl_all_translate, "Batch-translate all unlocked boxes (uses session cache)")

        self.btn_mtl_all_apply_all = ttk.Button(
            act_bar2,
            text="Apply All",
            style="Pink.TButton",
            command=self._on_mtl_all_script_apply_all,
        )
        self.btn_mtl_all_apply_all.pack(side="left")
        _legacy_create_tooltip(self.btn_mtl_all_apply_all, "Apply all ready translations to unlocked boxes in one Undo batch")

        # Widget 1: ONE read-only multi-line tk.Text list of clickable per-box tagged blocks
        list_wrap = self._tag_role(tk.Frame(pane, bg=t["bg_editor"], bd=1, relief="solid"), "editor_box")
        list_wrap.pack(fill="both", expand=True, padx=2, pady=(0, 4))

        self.txt_mtl_all_list = self._tag_role(
            tk.Text(
                list_wrap,
                wrap="word",
                state="disabled",
                exportselection=False,
                font=("Segoe UI", 9),
                bg=t["bg_editor"],
                fg=editor_fg,
                bd=0,
                padx=6,
                pady=4,
                cursor="hand2",
            ),
            "entry_editor",
        )
        list_scroll = ttk.Scrollbar(list_wrap, orient="vertical", command=self.txt_mtl_all_list.yview)
        list_scroll.pack(side="right", fill="y")
        self.txt_mtl_all_list.pack(side="left", fill="both", expand=True)
        self.txt_mtl_all_list.configure(yscrollcommand=list_scroll.set)
        self.txt_mtl_all_list.bind("<Button-1>", self._on_mtl_all_list_click)
        for _seq in ("<B1-Motion>", "<Shift-Button-1>", "<Shift-B1-Motion>", "<Double-Button-1>", "<Triple-Button-1>"):
            self.txt_mtl_all_list.bind(_seq, lambda _e: "break")

        # Widget 2: ONE shared bottom editable tk.Text scratchpad synced to clicked box
        self.lbl_mtl_all_scratch_hdr = self._tag_role(
            tk.Label(pane, text="Scratchpad (No box selected)", bg=t["bg_panel"], fg=t["misora_pink"], anchor="w"),
            "label_accent",
        )
        self.lbl_mtl_all_scratch_hdr.pack(fill="x", padx=2, pady=(0, 2))
        self._mtl_all_result_tip = _legacy_create_tooltip(self.lbl_mtl_all_scratch_hdr, "")

        self.txt_mtl_all_scratchpad = self._tag_role(
            tk.Text(
                pane,
                wrap="word",
                height=4,
                undo=True,
                exportselection=False,
                font=("Segoe UI", 9),
                bg=t["bg_editor"],
                fg=editor_fg,
                insertbackground=t["misora_pink"],
                bd=1,
                relief="solid",
                padx=5,
                pady=4,
            ),
            "entry_editor",
        )
        self.txt_mtl_all_scratchpad.pack(fill="x", padx=2, pady=(0, 2))

        def _local_all_undo(_event=None):
            try:
                self.txt_mtl_all_scratchpad.edit_undo()
            except tk.TclError:
                pass
            return "break"

        def _local_all_redo(_event=None):
            try:
                self.txt_mtl_all_scratchpad.edit_redo()
            except tk.TclError:
                pass
            return "break"

        self.txt_mtl_all_scratchpad.bind("<Control-z>", _local_all_undo)
        self.txt_mtl_all_scratchpad.bind("<Control-Z>", _local_all_undo)
        self.txt_mtl_all_scratchpad.bind("<Control-y>", _local_all_redo)
        self.txt_mtl_all_scratchpad.bind("<Control-Y>", _local_all_redo)
        self.txt_mtl_all_scratchpad.bind("<Control-Shift-z>", _local_all_redo)
        self.txt_mtl_all_scratchpad.bind("<Control-Shift-Z>", _local_all_redo)

        self._apply_mtl_all_script_theme_tags()

    def _apply_mtl_all_script_theme_tags(self) -> None:
        """Configure the 5 static theme-aware status tags and block tags on All Script widgets."""
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        if not hasattr(self, "txt_mtl_all_list") or not self.txt_mtl_all_list.winfo_exists():
            return
        t = self.theme
        editor_fg = _legacy_best_contrast_fg(t["bg_editor"], t["fg_text"], "#ffffff")
        hl_fg = _legacy_best_contrast_fg(t["highlight_bg"], t["fg_text"], "#ffffff")

        from ui.theme_utils import get_text_selection_palette
        sel_pal = get_text_selection_palette(t)
        self.txt_mtl_all_list.configure(
            bg=t["bg_editor"],
            fg=editor_fg,
            selectbackground=sel_pal["bg"],
            selectforeground=sel_pal["fg"],
            inactiveselectbackground=sel_pal["inactive_bg"],
        )
        self.txt_mtl_all_list.tag_configure("mtl_status_ready", foreground=t.get("accent_green", t["misora_pink"]), font=("Segoe UI", 9, "bold"))
        self.txt_mtl_all_list.tag_configure("mtl_status_translating", foreground=t.get("accent_blue", t["misora_pink"]), font=("Segoe UI", 9, "bold"))
        self.txt_mtl_all_list.tag_configure("mtl_status_error", foreground=t.get("accent_red", t["accent_yellow"]), font=("Segoe UI", 9, "bold"))
        self.txt_mtl_all_list.tag_configure("mtl_status_locked", foreground=t["fg_muted"], font=("Segoe UI", 9, "bold"))
        self.txt_mtl_all_list.tag_configure("mtl_status_empty", foreground=t["fg_muted"], font=("Segoe UI", 9))

        self.txt_mtl_all_list.tag_configure("mtl_block_header", foreground=t["misora_pink"], font=("Segoe UI", 9, "bold"))
        self.txt_mtl_all_list.tag_configure("mtl_block_src", foreground=t["fg_muted"], font=("Segoe UI", 8))
        self.txt_mtl_all_list.tag_configure("mtl_block_tr", foreground=editor_fg, font=("Segoe UI", 9))
        self.txt_mtl_all_list.tag_configure("mtl_block_selected", background=t["highlight_bg"], foreground=hl_fg)

        if hasattr(self, "txt_mtl_all_scratchpad") and self.txt_mtl_all_scratchpad.winfo_exists():
            self.txt_mtl_all_scratchpad.configure(
                bg=t["bg_editor"],
                fg=editor_fg,
                insertbackground=t["misora_pink"],
                selectbackground=sel_pal["bg"],
                selectforeground=sel_pal["fg"],
                inactiveselectbackground=sel_pal["inactive_bg"],
            )

    def _set_mtl_drawer_mode(self, mode: str) -> None:
        if mode == "all_script":
            for card in vars(self).get("_mtl_drawer_cards", {}).values():
                xuat_cache.capture_draft(self, card)
            drawer.disarm(self)
            self._mtl_drawer_mode = "all_script"
            if hasattr(self, "btn_mtl_mode_dialogue"):
                self.btn_mtl_mode_dialogue.configure(style="TButton")
            if hasattr(self, "btn_mtl_mode_all_script"):
                self.btn_mtl_mode_all_script.configure(style="Pink.TButton")
            if hasattr(self, "btn_mtl_refresh_all") and self._is_widget_packed(self.btn_mtl_refresh_all):
                self.btn_mtl_refresh_all.pack_forget()
            for w_name in ("_mtl_refresh_bar", "_mtl_dialogue_ctx_bar", "_mtl_dialogue_wrap"):
                w = getattr(self, w_name, None)
                if w is not None and w.winfo_exists() and self._is_widget_packed(w):
                    w.pack_forget()
            body = getattr(self, "mtl_cards_body", None)
            if body is not None and body.winfo_exists():
                for child in list(body.winfo_children()):
                    _destroy_mtl_drawer_child(child)
            if hasattr(self, "_mtl_drawer_cards") and isinstance(self._mtl_drawer_cards, dict):
                self._mtl_drawer_cards.clear()
            if hasattr(self, "mtl_all_script_frame") and self.mtl_all_script_frame.winfo_exists():
                if not self._is_widget_packed(self.mtl_all_script_frame):
                    self.mtl_all_script_frame.pack(fill="both", expand=True, padx=4, pady=(0, 6))
            self._refresh_mtl_drawer_box()
            return

        if self._mtl_drawer_mode == "dialogue" and self._mtl_drawer_cards:
            return
        self._flush_mtl_all_scratchpad()
        if hasattr(self, "_cancel_mtl_all_batch"):
            self._cancel_mtl_all_batch()
        self._mtl_drawer_mode = "dialogue"
        if hasattr(self, "btn_mtl_mode_dialogue"):
            self.btn_mtl_mode_dialogue.configure(style="Pink.TButton")
        if hasattr(self, "btn_mtl_mode_all_script"):
            self.btn_mtl_mode_all_script.configure(style="TButton")
        if hasattr(self, "mtl_all_script_frame") and self.mtl_all_script_frame.winfo_exists():
            if self._is_widget_packed(self.mtl_all_script_frame):
                self.mtl_all_script_frame.pack_forget()
        if hasattr(self, "_mtl_refresh_bar") and not self._is_widget_packed(self._mtl_refresh_bar):
            if hasattr(self, "_mtl_dialogue_ctx_bar") and self._is_widget_packed(self._mtl_dialogue_ctx_bar):
                self._mtl_refresh_bar.pack(fill="x", padx=6, pady=(0, 4), before=self._mtl_dialogue_ctx_bar)
            else:
                self._mtl_refresh_bar.pack(fill="x", padx=6, pady=(0, 4))
        if hasattr(self, "btn_mtl_refresh_all") and not self._is_widget_packed(self.btn_mtl_refresh_all):
            self.btn_mtl_refresh_all.pack(side="right")
        if hasattr(self, "_mtl_dialogue_ctx_bar") and not self._is_widget_packed(self._mtl_dialogue_ctx_bar):
            self._mtl_dialogue_ctx_bar.pack(fill="x", padx=6, pady=(0, 4))
        if hasattr(self, "_mtl_dialogue_wrap") and not self._is_widget_packed(self._mtl_dialogue_wrap):
            self._mtl_dialogue_wrap.pack(fill="both", expand=True, padx=4, pady=(0, 6))
        self._rebuild_mtl_drawer_cards()

    def _set_mtl_drawer_engine_enabled(self, engine_name: str, enabled: bool) -> None:
        if engine_name == xuat_cache.ENGINE or engine_name not in self._MTL_DRAWER_ENGINE_ORDER:
            return
        self._mtl_drawer_enabled_engines[engine_name] = bool(enabled)
        if engine_name in self._mtl_drawer_engine_vars:
            self._mtl_drawer_engine_vars[engine_name].set(bool(enabled))
        self._rebuild_mtl_drawer_cards()
        self._save_user_prefs(silent=True)

    def _on_mtl_drawer_engine_toggled(self, engine_name: str) -> None:
        if engine_name == xuat_cache.ENGINE:
            return
        var = self._mtl_drawer_engine_vars.get(engine_name)
        if var is not None:
            self._mtl_drawer_enabled_engines[engine_name] = bool(var.get())
        self._rebuild_mtl_drawer_cards()
        self._save_user_prefs(silent=True)

    def _rebuild_mtl_drawer_cards(self) -> None:
        """Rebuild vertical card stack strictly for currently enabled engines."""
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        _legacy_create_tooltip = resolve_legacy_callable("create_tooltip", create_tooltip)
        body = getattr(self, "mtl_cards_body", None)
        if body is None or not body.winfo_exists():
            return
        if self._mtl_drawer_mode != "dialogue":
            return
        # A visibility change must not restart other engines or erase their edits.
        initial = not self._mtl_drawer_cards
        for eng in list(self._mtl_drawer_cards):
            if eng != xuat_cache.ENGINE and not self._mtl_drawer_enabled_engines.get(eng):
                xuat_cache.capture_draft(self, self._mtl_drawer_cards[eng])
                drawer.cancel_worker(self, eng)
                _destroy_mtl_drawer_child(self._mtl_drawer_cards.pop(eng)["frame"])

        t = self.theme
        editor_fg = _legacy_best_contrast_fg(t["bg_editor"], t["fg_text"], "#ffffff")
        enabled_engines = [
            xuat_cache.ENGINE,
            *drawer.ordered_engines(self.mtl_config, self._mtl_drawer_enabled_engines),
        ]

        for eng in enabled_engines:
            if eng in self._mtl_drawer_cards:
                continue
            card = self._tag_role(
                tk.Frame(
                    body,
                    bg=t["bg_panel"],
                    bd=1,
                    relief="solid",
                    highlightbackground=t["border"],
                    highlightthickness=1,
                ),
                "panel_box",
            )
            card.pack(fill="x", padx=6, pady=4)

            card_hdr = self._tag_role(tk.Frame(card, bg=t["bg_panel"]), "panel")
            card_hdr.pack(fill="x", padx=6, pady=(4, 2))

            btn_apply = ttk.Button(
                card_hdr,
                text="←",
                style="Card.Pink.TButton",
                width=2,
                command=lambda e=eng: self._on_mtl_drawer_apply_engine(e),
            )
            btn_apply.pack(side="left", padx=(0, 4))
            display_eng = drawer.display_name(eng, self.mtl_config)
            _legacy_create_tooltip(btn_apply, f"Apply {eng} translation to active box (preserves whitespace)")

            btn_globe = None
            if eng != xuat_cache.ENGINE:
                ico_ref = getattr(self, "ico_refresh", None)
                btn_refresh = ttk.Button(
                    card_hdr,
                    text="↻",
                    image=ico_ref,
                    compound="none" if ico_ref else "left",
                    style="Card.Small.TButton",
                    width=2,
                    command=lambda e=eng: self._on_mtl_drawer_refresh_engine(e),
                )
                btn_refresh.pack(side="right", padx=(2, 0))
                _legacy_create_tooltip(btn_refresh, f"Refresh {eng} directly")
                actions = drawer.header_buttons(self, card_hdr, eng, lambda e=eng: _open_engine_config(self, e))

                if eng in self._MTL_GLOBE_URLS:
                    btn_globe = ttk.Button(
                        card_hdr,
                        text="🌐",
                        style="Card.Small.TButton",
                        width=2,
                        command=lambda e=eng: self._on_mtl_globe_open(e),
                    )
                    btn_globe.pack(side="right", padx=(2, 2))
                    _legacy_create_tooltip(btn_globe, f"Copy active box text & open {eng} web translator")

            lbl_engine = self._tag_role(
                tk.Label(card_hdr, text=display_eng, bg=t["bg_panel"], fg=t["misora_pink"], anchor="w"),
                "label_accent",
            )
            lbl_engine.pack(side="left", padx=(0, 4))

            if eng == xuat_cache.ENGINE:
                controls = xuat_cache.build_header(self, card, card_hdr)
            else:
                lbl_status = self._tag_role(
                    tk.Label(card, text="Ready", width=1, bg=t["bg_panel"], fg=t["fg_muted"], anchor="w"),
                    "label_muted",
                )
                lbl_status.pack(padx=6, fill="x", pady=(0, 2))
                status_tooltip = _legacy_create_tooltip(lbl_status, "Ready", delay_ms=350)
                controls = {
                    "lbl_status": lbl_status,
                    "btn_refresh": btn_refresh,
                    **actions,
                    "status_tooltip": status_tooltip,
                }

            err_bar = self._tag_role(tk.Frame(card, bg=t["bg_panel"]), "panel")
            btn_err_config = ttk.Button(
                err_bar,
                text="Config",
                style="Small.TButton",
                command=lambda e=eng: _open_engine_config(self, e),
            )
            btn_err_config.pack(side="right", padx=(4, 0))
            _legacy_create_tooltip(btn_err_config, f"Open settings for {eng}")
            lbl_error = self._tag_role(
                tk.Label(
                    err_bar,
                    text="",
                    bg=t["bg_panel"],
                    fg=t.get("accent_yellow", "#f57c00"),
                    anchor="w",
                    justify="left",
                    wraplength=160,
                    font=("Segoe UI", 8),
                ),
                "label_muted",
            )
            lbl_error.pack(side="left", fill="x", expand=True)
            _legacy_create_tooltip(lbl_error, "", delay_ms=350)

            from ui.theme_utils import get_text_selection_palette
            card_sel_pal = get_text_selection_palette(t)
            scratch = self._tag_role(
                tk.Text(
                    card,
                    wrap="word",
                    height=3,
                    undo=True,
                    exportselection=False,
                    font=("Segoe UI", 9),
                    bg=t["bg_editor"],
                    fg=editor_fg,
                    insertbackground=t["misora_pink"],
                    selectbackground=card_sel_pal["bg"],
                    selectforeground=card_sel_pal["fg"],
                    inactiveselectbackground=card_sel_pal["inactive_bg"],
                    bd=1,
                    relief="solid",
                    padx=5,
                    pady=4,
                ),
                "entry_editor",
            )
            scratch.pack(fill="x", padx=6, pady=(0, 6))

            # Isolate scratchpad from MisoraShortcuts and keep Ctrl+Z/Y strictly local
            def _local_undo(_event=None, w=scratch):
                try:
                    w.edit_undo()
                except tk.TclError:
                    pass
                return "break"

            def _local_redo(_event=None, w=scratch):
                try:
                    w.edit_redo()
                except tk.TclError:
                    pass
                return "break"

            scratch.bind("<Control-z>", _local_undo)
            scratch.bind("<Control-Z>", _local_undo)
            scratch.bind("<Control-y>", _local_redo)
            scratch.bind("<Control-Y>", _local_redo)
            scratch.bind("<Control-Shift-z>", _local_redo)
            scratch.bind("<Control-Shift-Z>", _local_redo)

            card_entry: Dict[str, Any] = {
                "frame": card,
                "lbl_engine": lbl_engine,
                **controls,
                "btn_apply": btn_apply,
                "scratchpad": scratch,
                "err_bar": err_bar,
                "lbl_error": lbl_error,
                "btn_err_config": btn_err_config,
                "err_bar_visible": False,
                "err_bar_detail": "",
                "provider_text": None,
                "provenance": None,
                "stale": False,
            }
            if btn_globe is not None:
                card_entry["btn_globe"] = btn_globe
            err_bar.bind("<Configure>", lambda e, ce=card_entry: xuat_cache.update_err_bar_wrap(ce, e.width))
            self._mtl_drawer_cards[eng] = card_entry
            if eng != xuat_cache.ENGINE:
                drawer.bind_header(self, card_hdr, eng, card_entry)
                if not initial and self._mtl_drawer_active_context:
                    active = self._get_mtl_drawer_active_box()
                    if active:
                        drawer.reset_external(self, eng, card_entry, active[1],
                                              self._mtl_drawer_active_context[3], _check_offline_engine_readiness)

        drawer.sync_cards(self)
        if initial:
            self._mtl_drawer_active_context = None
        self._refresh_mtl_drawer_box()

    def _on_mtl_globe_open(self, engine_name: str) -> None:
        """Copy active dialogue box text to clipboard (omitted on Box 0) & open official web translator (Q-11)."""
        _legacy_webbrowser = resolve_legacy_symbol("webbrowser", webbrowser)
        url = self._MTL_GLOBE_URLS.get(engine_name)
        if not url:
            return
        active = self._get_mtl_drawer_active_box()
        text = ""
        if active is not None:
            _, box = active
            text = box.clean_text or ""
        if text:
            if self.safe_clipboard_set(text) is False:
                self.show_toast(f"Clipboard busy — opened {engine_name}", is_error=True)
            else:
                self.show_toast(f"Copied active box text to clipboard — opened {engine_name}")
        else:
            self.show_toast(f"No active box text — opened {engine_name}")
        try:
            _legacy_webbrowser.open(url, new=2)
        except Exception:
            self.show_toast(f"Failed to open {engine_name} web translator")

    def _get_mtl_drawer_active_box(self) -> Optional[Tuple[int, Box]]:
        doc = getattr(self, "current_doc", None)
        if not doc or not doc.boxes or getattr(self, "is_box0_active", False):
            return None
        b_idx = getattr(self, "current_box_idx", 0)
        if b_idx < 0 or b_idx >= len(doc.boxes):
            return None
        return b_idx, doc.boxes[b_idx]

    def _refresh_mtl_drawer_box(self) -> None:
        """Sync MTL drawer box header, source preview, and cached scratchpads with active box."""
        _legacy_get_box_uid = resolve_legacy_callable("_get_box_uid", _fallback_get_box_uid)
        _legacy_hash_mtl_source = resolve_legacy_callable("_hash_mtl_source", _fallback_hash_mtl_source)
        if getattr(self, "_mtl_drawer_mode", "dialogue") == "all_script":
            if hasattr(self, "_refresh_mtl_all_script_view"):
                self._refresh_mtl_all_script_view()
            return
        if not hasattr(self, "lbl_mtl_box_info") or not self.lbl_mtl_box_info.winfo_exists():
            return
        active = self._get_mtl_drawer_active_box()
        if active is None:
            drawer.disarm(self)
            self._mtl_drawer_active_context = None
            if getattr(self, "is_box0_active", False) and self.current_doc:
                self.lbl_mtl_box_info.config(text=f"Box 0 / {len(self.current_doc.boxes)} (Metadata)")
                self.lbl_mtl_source_preview.config(text="Select a dialogue box to translate.")
            else:
                self.lbl_mtl_box_info.config(text="Box 0 / 0")
                self.lbl_mtl_source_preview.config(text="Open a story document to translate.")
            for card in self._mtl_drawer_cards.values():
                xuat_cache.capture_draft(self, card)
                card.pop("draft_key", None)
                w = card["scratchpad"]
                if w.winfo_exists():
                    w.delete("1.0", tk.END)
                    w.edit_reset()
                if "pill" in card:
                    xuat_cache.sync_card(self)
                else:
                    card["provider_text"] = None
                    card["provenance"] = None
                    card["stale"] = False
                    _set_card_status(card, "Ready")
            return

        b_idx, box = active
        total = len(self.current_doc.boxes)
        speaker = box.speaker or "(Narration)"
        self.lbl_mtl_box_info.config(text=f"Box {b_idx + 1} / {total} — {speaker}")
        preview = box.clean_text.replace("\n", " ")
        if len(preview) > 140:
            preview = preview[:137] + "..."
        self.lbl_mtl_source_preview.config(text=preview or "(Empty dialogue)")

        src_hash = _legacy_hash_mtl_source(box.clean_text)
        new_ctx = (str(self.current_file_path or ""), id(self.current_doc), _legacy_get_box_uid(box), src_hash)
        if new_ctx == getattr(self, "_mtl_drawer_active_context", None):
            return
        previous = _safe_inst_get(self, "_mtl_drawer_active_context", None)
        drawer.disarm(self)
        self._mtl_drawer_active_context = new_ctx
        cancel_events = _safe_inst_get(self, "_mtl_drawer_cancel_events", None)
        if isinstance(cancel_events, dict):
            for _ev in list(cancel_events.values()):
                try:
                    _ev.set()
                except Exception:
                    pass
            cancel_events.clear()

        for eng, card in self._mtl_drawer_cards.items():
            if eng == xuat_cache.ENGINE:
                xuat_cache.sync_card(self)
            else:
                drawer.reset_external(self, eng, card, box, src_hash, _check_offline_engine_readiness)

        if previous is None or previous[:3] != new_ctx[:3]:
            drawer.schedule(self)

    def _mtl_drawer_cache_put(self, engine_name: str, src_hash: str, result: str) -> None:
        key = (engine_name, src_hash)
        self._mtl_drawer_cache[key] = result
        self._mtl_drawer_cache.move_to_end(key)
        while len(self._mtl_drawer_cache) > self._MTL_DRAWER_CACHE_MAX:
            self._mtl_drawer_cache.popitem(last=False)

    def _on_mtl_drawer_refresh_all(self) -> None:
        """Refresh all enabled engines for active box, using cache and confirming paid APIs."""
        drawer.disarm(self)
        _legacy_messagebox = resolve_legacy_symbol("messagebox", messagebox)
        _legacy_hash_mtl_source = resolve_legacy_callable("_hash_mtl_source", _fallback_hash_mtl_source)
        active = self._get_mtl_drawer_active_box()
        if active is None:
            self.show_toast("Select a dialogue box to translate.")
            return
        _b_idx, box = active
        orig_text = box.clean_text
        if not orig_text.strip():
            self.show_toast("Current box has no text to translate.")
            return

        src_hash = _legacy_hash_mtl_source(orig_text)
        enabled = [e for e in self._MTL_DRAWER_ENGINE_ORDER if self._mtl_drawer_enabled_engines.get(e, False)]
        if not enabled:
            self.show_toast("No MTL engines enabled.")
            return

        paid_uncached = [
            e for e in enabled
            if e in self._MTL_DRAWER_PAID_ENGINES and xuat_cache.cached_external(self, e, src_hash, box) is None
        ]
        allow_paid = True
        if paid_uncached:
            allow_paid = bool(
                _legacy_messagebox.askyesno(
                    "Confirm Paid API Batch Call",
                    f"Refresh All will call paid API(s): {', '.join(paid_uncached)}.\n\nContinue?",
                    parent=self,
                )
            )

        requested = []
        for eng in enabled:
            if eng in self._MTL_DRAWER_PAID_ENGINES and xuat_cache.cached_external(self, eng, src_hash, box) is None and not allow_paid:
                card = self._mtl_drawer_cards.get(eng)
                if card:
                    _set_card_status(card, "Skipped (paid)", show_error_bar=False)
                continue
            requested.append(eng)
        if active == self._get_mtl_drawer_active_box() and box.clean_text == orig_text:
            xuat_cache.refresh_engines(self, requested, bypass_cache=False)

    def _on_mtl_drawer_refresh_engine(self, engine_name: str) -> None:
        """Per-card Refresh: isolated single-engine refresh without triggering XUAT rescan."""
        drawer.cancel_debounce(self)
        if engine_name == xuat_cache.ENGINE:
            xuat_cache.refresh_dialogue(self)
            return
        self._dispatch_mtl_drawer_engine(engine_name, bypass_cache=True, bypass_xuat_gate=True)

    def _dispatch_mtl_drawer_engine(
        self,
        engine_name: str,
        bypass_cache: bool = False,
        bypass_xuat_gate: bool = False,
    ) -> None:
        _legacy_mtl_config = resolve_legacy_symbol("MTLConfig", MTLConfig)
        _legacy_translate_async = resolve_legacy_callable("translate_async", translate_async)
        _legacy_get_box_uid = resolve_legacy_callable("_get_box_uid", _fallback_get_box_uid)
        _legacy_hash_mtl_source = resolve_legacy_callable("_hash_mtl_source", _fallback_hash_mtl_source)
        active = self._get_mtl_drawer_active_box()
        if active is None:
            self.show_toast("Select a dialogue box to translate.")
            return
        _b_idx, box = active
        if engine_name == xuat_cache.ENGINE and hasattr(self, "_refresh_xuat_index_async"):
            xuat_cache.refresh_dialogue(self)
            return
        orig_text = box.clean_text
        if not orig_text.strip():
            self.show_toast("Current box has no text to translate.")
            return

        src_hash = _legacy_hash_mtl_source(orig_text)
        card = self._mtl_drawer_cards.get(engine_name)

        readiness = _check_offline_engine_readiness(self, engine_name)
        if readiness is not None:
            short_st, detail = readiness
            if card:
                card["provider_text"] = None
                card["provenance"] = None
                card["stale"] = False
                _set_card_status(card, short_st, detail, show_error_bar=True, error_detail=detail)
            if bypass_cache:
                self.show_toast(f"{drawer.display_name(engine_name, self.mtl_config)}: {short_st} — configure and save in MTL Settings.")
            return

        if not bypass_cache and drawer.restore_cached(self, engine_name, box, src_hash):
            return

        req_seq = self._mtl_drawer_req_seq + 1
        cfg = _legacy_mtl_config.from_dict(self.mtl_config.to_dict())
        cfg.active_engine = engine_name
        cfg.use_xuat_cache = engine_name == "XUAT Cache"
        cfg.protect_tags = True

        b_uid = _legacy_get_box_uid(box)
        req_meta = (
            str(self.current_file_path or ""),
            id(self.current_doc),
            b_uid,
            src_hash,
            req_seq,
            engine_name,
        )

        if xuat_cache.external_gated(self):
            miss_decision = xuat_cache.external_miss_decision(self, box)
            if miss_decision is not None:
                req_meta += ("dialogue", None, self._xuat_index_seq, miss_decision)
            elif bypass_xuat_gate:
                override_prov = xuat_cache.make_manual_override_provenance(self, box)
                if override_prov is None:
                    _set_card_status(card, "Refresh required", "Refresh XUAT Cache before translating.")
                    return
                req_meta += ("dialogue", None, None, override_prov)
            else:
                _set_card_status(card, "Refresh required", "Refresh XUAT Cache before translating.")
                return
        _set_card_status(card, "Translating...")

        self._mtl_drawer_req_seq = req_seq
        self._mtl_drawer_latest_seq[engine_name] = req_seq
        req_revs = _safe_inst_get(self, "_mtl_drawer_req_revs", None)
        if isinstance(req_revs, dict):
            req_revs[req_seq] = _safe_inst_get(self, "_mtl_provider_rev", 0)

        cancel_ev = threading.Event()
        cancel_events = _safe_inst_get(self, "_mtl_drawer_cancel_events", None)
        if isinstance(cancel_events, dict):
            prev_ev = cancel_events.get(engine_name)
            if prev_ev is not None:
                try:
                    prev_ev.set()
                except Exception:
                    pass
            cancel_events[engine_name] = cancel_ev

        self._mtl_single_pending += 1
        try:
            _call_with_supported_kwargs(
                _legacy_translate_async,
                orig_text,
                cfg,
                out_queue=self._mtl_drawer_queue,
                metadata=req_meta,
                xuat_cache=_safe_inst_get(self, "xuat_entries", None),
                cancel_event=cancel_ev,
                plugin_runtime=_safe_inst_get(self, "_mtl_plugin_runtime", None),
            )
        except Exception as exc:
            self._mtl_single_pending -= 1
            cancel_ev.set()
            if isinstance(req_revs, dict):
                req_revs.pop(req_seq, None)
            if isinstance(cancel_events, dict):
                cancel_events.pop(engine_name, None)
            _set_card_status(card, "Start failed", str(exc))
            return
        if self._mtl_drawer_poll_id is None and self.winfo_exists():
            self._mtl_drawer_poll_id = self.after(50, self._poll_mtl_drawer_queue)

    def _poll_mtl_drawer_queue(self) -> None:
        """Poll MTL drawer worker results on the Tk main thread (BUG-27, Rule 15)."""
        _legacy_get_box_uid = resolve_legacy_callable("_get_box_uid", _fallback_get_box_uid)
        _legacy_hash_mtl_source = resolve_legacy_callable("_hash_mtl_source", _fallback_hash_mtl_source)
        self._mtl_drawer_poll_id = None
        if not self.winfo_exists() or getattr(self, "_destroyed", False):
            return

        try:
            while True:
                msg = self._mtl_drawer_queue.get_nowait()
                _meta = msg[1] if isinstance(msg, tuple) and len(msg) >= 2 and isinstance(msg[1], tuple) else None
                _msg_mode = _meta[6] if _meta is not None and len(_meta) >= 7 else "dialogue"
                is_batch = (_msg_mode == "all_script" and _meta is not None and len(_meta) >= 8 and _meta[7] is not None)
                if is_batch:
                    _msg_bgen = _meta[7]
                    if _msg_bgen in self._mtl_batch_pending:
                        self._mtl_batch_pending[_msg_bgen] -= 1
                        if self._mtl_batch_pending[_msg_bgen] <= 0:
                            self._mtl_batch_pending.pop(_msg_bgen, None)
                else:
                    self._mtl_single_pending = max(0, self._mtl_single_pending - 1)
                if not isinstance(msg, tuple) or len(msg) < 3:
                    continue
                kind, req_meta, payload = msg[0], msg[1], msg[2]
                if not isinstance(req_meta, tuple) or len(req_meta) < 6:
                    continue
                file_p, doc_id, b_uid, src_hash, req_seq, eng = req_meta[:6]
                mode_tag = req_meta[6] if len(req_meta) >= 7 else "dialogue"
                req_revs = _safe_inst_get(self, "_mtl_drawer_req_revs", None)
                req_rev = req_revs.pop(req_seq, None) if isinstance(req_revs, dict) else None
                min_seqs = _safe_inst_get(self, "_mtl_drawer_min_seq", None)

                if mode_tag == "dialogue" and not drawer.accept_result(self, eng, req_seq):
                    continue
                if kind == "cancelled":
                    if (
                        mode_tag == "dialogue"
                        and req_seq == self._mtl_drawer_latest_seq.get(eng)
                        and self.current_doc
                        and id(self.current_doc) == doc_id
                        and str(self.current_file_path or "") == file_p
                    ):
                        card = self._mtl_drawer_cards.get(eng)
                        if card and card["lbl_status"].winfo_exists() and card["lbl_status"].cget("text") == "Translating...":
                            _set_card_status(card, "Cancelled", show_error_bar=False)
                    elif mode_tag == "all_script" and self._mtl_all_req_seqs.get((b_uid, eng)) == req_seq:
                        ctx_key = (file_p, doc_id, b_uid, eng)
                        if self._mtl_all_statuses.get(ctx_key) == "translating":
                            self._mtl_all_statuses[ctx_key] = "ready" if ctx_key in self._mtl_all_results else "empty"
                    continue

                stale_rev = req_rev is not None and req_rev != _safe_inst_get(self, "_mtl_provider_rev", 0)
                stale_min = isinstance(min_seqs, dict) and req_seq < min_seqs.get(eng, 0)
                if stale_rev or stale_min:
                    if (
                        mode_tag == "dialogue"
                        and req_seq == self._mtl_drawer_latest_seq.get(eng)
                        and self.current_doc
                        and id(self.current_doc) == doc_id
                        and str(self.current_file_path or "") == file_p
                    ):
                        card = self._mtl_drawer_cards.get(eng)
                        if card and card["lbl_status"].winfo_exists() and card["lbl_status"].cget("text") == "Translating...":
                            _set_card_status(card, "Refresh required", show_error_bar=False)
                    elif mode_tag == "all_script" and self._mtl_all_req_seqs.get((b_uid, eng)) == req_seq:
                        ctx_key = (file_p, doc_id, b_uid, eng)
                        if self._mtl_all_statuses.get(ctx_key) == "translating":
                            self._mtl_all_statuses[ctx_key] = "ready" if ctx_key in self._mtl_all_results else "empty"
                            if getattr(self, "_mtl_drawer_mode", "dialogue") == "all_script":
                                self._refresh_mtl_all_script_view(preserve_scroll=True, reload_scratchpad=False)
                    continue

                # Stale identity guard: discard if document, path, openness, or batch generation changed (BUG-03 / BONUS-01)
                if not self.current_doc or id(self.current_doc) != doc_id:
                    continue
                if str(self.current_file_path or "") != file_p:
                    continue
                if file_p and getattr(self, "open_documents", None):
                    resolved_fp = Path(file_p).resolve()
                    if resolved_fp not in self.open_documents:
                        continue

                gated = xuat_cache.external_gated(self)
                raw_override_prov = req_meta[9] if len(req_meta) >= 10 else None
                override_box = None
                if raw_override_prov is not None:
                    if mode_tag == "all_script":
                        override_box = next(
                            (b for b in getattr(self.current_doc, "boxes", ()) if _legacy_get_box_uid(b) == b_uid),
                            None,
                        )
                    else:
                        active_probe = self._get_mtl_drawer_active_box()
                        override_box = active_probe[1] if active_probe is not None else None
                manual_override_valid = xuat_cache.is_manual_override_provenance(
                    raw_override_prov, self, override_box
                )
                if not manual_override_valid and (
                    (len(req_meta) >= 9 and (req_meta[8] != self._xuat_index_seq or not xuat_cache.usable(self)))
                    or (gated and (len(req_meta) < 9 or not xuat_cache.usable(self)))
                ):
                    if mode_tag == "all_script" and self._mtl_all_req_seqs.get((b_uid, eng)) == req_seq:
                        self._mtl_all_statuses[(file_p, doc_id, b_uid, eng)] = "empty"
                        if getattr(self, "_mtl_drawer_mode", "dialogue") == "all_script":
                            self._refresh_mtl_all_script_view(preserve_scroll=True, reload_scratchpad=False)
                    elif mode_tag == "dialogue" and self._mtl_drawer_latest_seq.get(eng) == req_seq:
                        card = self._mtl_drawer_cards.get(eng)
                        if card:
                            card["provenance"] = None
                            _set_card_status(card, "Refresh required")
                    continue

                if mode_tag == "all_script":
                    batch_gen = req_meta[7] if len(req_meta) >= 8 else None
                    if batch_gen is not None and batch_gen != getattr(self, "_mtl_all_batch_gen", 0):
                        continue
                    target_box = None
                    for b in self.current_doc.boxes:
                        if _legacy_get_box_uid(b) == b_uid:
                            target_box = b
                            break
                    if target_box is None:
                        continue
                    if _legacy_hash_mtl_source(target_box.clean_text) != src_hash:
                        continue
                    if req_seq < self._mtl_all_req_seqs.get((b_uid, eng), 0):
                        continue
                    miss_decision = None
                    manual_override_valid = xuat_cache.is_manual_override_provenance(
                        raw_override_prov, self, target_box
                    )
                    if gated and not manual_override_valid:
                        miss_decision = xuat_cache.external_miss_decision(self, target_box)
                        if miss_decision is None or (len(req_meta) >= 10 and req_meta[9] != miss_decision):
                            if self._mtl_all_req_seqs.get((b_uid, eng)) == req_seq:
                                self._mtl_all_statuses[(file_p, doc_id, b_uid, eng)] = "empty"
                                if getattr(self, "_mtl_drawer_mode", "dialogue") == "all_script":
                                    self._refresh_mtl_all_script_view(preserve_scroll=True, reload_scratchpad=False)
                            continue

                    ctx_key = (file_p, doc_id, b_uid, eng)
                    if kind == "success":
                        if manual_override_valid:
                            prov = raw_override_prov
                        else:
                            prov = miss_decision if gated else ("ungated",)
                            self._mtl_drawer_cache_put(eng, src_hash, payload)
                            xuat_cache.record_external_cache(self, eng, src_hash, prov)
                        pad = xuat_cache.all_pad(self)
                        xuat_cache.capture_draft(self, pad)
                        key = xuat_cache.draft_key(self, target_box, eng, "all_script")
                        if key in vars(self).get("_mtl_drafts", {}):
                            vars(self).setdefault("_mtl_pending_results", {})[key] = payload
                        self._mtl_all_results[ctx_key] = xuat_cache.all_draft(self, target_box, eng, payload)
                        xuat_cache.record_all_result(self, ctx_key, prov)
                        self._mtl_all_statuses[ctx_key] = "ready"
                        self._mtl_all_errors.pop(ctx_key, None)
                        if (
                            b_uid == getattr(self, "_mtl_all_selected_uid", None)
                            and hasattr(self, "var_mtl_all_engine")
                            and self.var_mtl_all_engine.get() == eng
                        ):
                            self._load_mtl_all_scratchpad(force_text=payload)
                    elif kind == "error":
                        self._mtl_all_statuses[ctx_key] = "error"
                        self._mtl_all_errors[ctx_key] = str(payload)
                    if getattr(self, "_mtl_drawer_mode", "dialogue") == "all_script":
                        self._refresh_mtl_all_script_view(
                            preserve_scroll=True,
                            reload_scratchpad=False,
                        )
                    continue

                active = self._get_mtl_drawer_active_box()
                if active is None:
                    continue
                _b_idx, curr_box = active
                if _legacy_get_box_uid(curr_box) != b_uid:
                    continue
                if _legacy_hash_mtl_source(curr_box.clean_text) != src_hash:
                    continue
                if req_seq < self._mtl_drawer_latest_seq.get(eng, 0):
                    continue
                miss_decision = None
                manual_override_valid = xuat_cache.is_manual_override_provenance(
                    raw_override_prov, self, curr_box
                )
                if gated and not manual_override_valid:
                    miss_decision = xuat_cache.external_miss_decision(self, curr_box)
                    if miss_decision is None or (len(req_meta) >= 10 and req_meta[9] != miss_decision):
                        if self._mtl_drawer_latest_seq.get(eng) == req_seq:
                            card = self._mtl_drawer_cards.get(eng)
                            if card:
                                card["provenance"] = None
                                _set_card_status(card, "Refresh required")
                        continue

                card = self._mtl_drawer_cards.get(eng)
                if kind == "success":
                    if manual_override_valid:
                        prov = raw_override_prov
                    else:
                        prov = miss_decision if gated else ("ungated",)
                        self._mtl_drawer_cache_put(eng, src_hash, payload)
                        xuat_cache.record_external_cache(self, eng, src_hash, prov)
                    if card:
                        if not card["scratchpad"].winfo_exists():
                            continue
                        key = xuat_cache.draft_key(self, curr_box, eng, "dialogue")
                        edited = xuat_cache.display_result(self, card, key, payload, arrival=True)
                        card["provider_text"] = payload
                        card["provenance"] = prov
                        card["stale"] = False
                        if edited:
                            _set_card_status(card, "Draft kept", f"New translation:\n{payload}")
                            continue
                        if manual_override_valid:
                            _set_card_status(
                                card,
                                "✓ Ready (Direct)",
                                "Translated directly (XUAT cache bypassed).",
                            )
                        else:
                            _set_card_status(card, "✓ Ready")
                elif kind == "error":
                    raw_err = str(payload)
                    logger = _safe_inst_get(self, "logger", None)
                    if logger is not None and hasattr(logger, "warning"):
                        try:
                            from core.mtl_plugins import scrub_secrets
                            logger.warning("MTL Drawer", f"[{eng}] {scrub_secrets(raw_err)}")
                        except Exception:
                            pass
                    short_err, full_err = _format_card_error(raw_err)
                    _set_card_status(card, short_err, full_err, show_error_bar=True, error_detail=full_err)
        except queue.Empty:
            pass

        if (self._mtl_single_pending > 0 or any(self._mtl_batch_pending.values()) or not self._mtl_drawer_queue.empty()) and self.winfo_exists() and not getattr(self, "_destroyed", False):
            self._mtl_drawer_poll_id = self.after(50, self._poll_mtl_drawer_queue)

    @staticmethod
    def _is_mtl_empty_or_punct(text: str) -> bool:
        """Return True if text is empty or contains only whitespace/punctuation."""
        if not text or not text.strip():
            return True
        for ch in text:
            if ch.isalnum():
                return False
        return True

    def _mtl_all_ctx_key(self, box_uid: Any, engine_name: Optional[str] = None) -> Tuple[str, int, Any, str]:
        eng = engine_name or (self.var_mtl_all_engine.get() if hasattr(self, "var_mtl_all_engine") else "Google")
        return (str(self.current_file_path or ""), id(self.current_doc), box_uid, eng)

    def _find_box_index_by_uid(self, box_uid: Any) -> Optional[Tuple[int, Box]]:
        _legacy_get_box_uid = resolve_legacy_callable("_get_box_uid", _fallback_get_box_uid)
        doc = getattr(self, "current_doc", None)
        if not doc or not doc.boxes:
            return None
        for idx, b in enumerate(doc.boxes):
            if _legacy_get_box_uid(b) == box_uid:
                return idx, b
        return None

    def _flush_mtl_all_scratchpad(self) -> None:
        """Persist current scratchpad text into document-scoped in-memory map before switching/applying."""
        scratch = _safe_inst_get(self, "txt_mtl_all_scratchpad", None)
        if scratch is None or not scratch.winfo_exists():
            return
        xuat_cache.capture_draft(self, xuat_cache.all_pad(self))
        last_ctx = getattr(self, "_mtl_all_last_ctx", None)
        if last_ctx is None:
            return
        _fp, doc_id, b_uid, eng = last_ctx
        if not self.current_doc or id(self.current_doc) != doc_id or b_uid is None:
            return
        if eng == xuat_cache.ENGINE:
            found = self._find_box_index_by_uid(b_uid)
            if not found or not xuat_cache.valid(self, found[1]):
                return
            manual_override_prov = None
        elif xuat_cache.external_gated(self):
            found = self._find_box_index_by_uid(b_uid)
            prov_map = vars(self).get("_mtl_all_provenance")
            existing_prov = prov_map.get(last_ctx) if isinstance(prov_map, dict) else None
            if found and xuat_cache.is_manual_override_provenance(existing_prov, self, found[1]):
                manual_override_prov = existing_prov
            else:
                manual_override_prov = None
                expected = xuat_cache.external_miss_decision(self, found[1]) if found else None
                if expected is None:
                    return
                if (last_ctx in self._mtl_all_results or existing_prov is not None) and existing_prov != expected:
                    return
        else:
            manual_override_prov = None
        text = self.txt_mtl_all_scratchpad.get("1.0", "end-1c")
        if last_ctx in self._mtl_all_results or text != "":
            self._mtl_all_results[last_ctx] = text
            if eng != xuat_cache.ENGINE:
                if manual_override_prov is not None:
                    prov = manual_override_prov
                else:
                    prov = (
                        xuat_cache.external_miss_decision(self, self._find_box_index_by_uid(b_uid)[1])
                        if xuat_cache.external_gated(self)
                        else ("ungated",)
                    )
                xuat_cache.record_all_result(self, last_ctx, prov)
            if self._mtl_all_statuses.get(last_ctx) not in ("locked", "translating"):
                if text != "":
                    self._mtl_all_statuses[last_ctx] = "ready"

    def _load_mtl_all_scratchpad(self, force_text: Optional[str] = None) -> None:
        """Load selected box's translation into the shared bottom scratchpad."""
        _legacy_hash_mtl_source = resolve_legacy_callable("_hash_mtl_source", _fallback_hash_mtl_source)
        scratch = _safe_inst_get(self, "txt_mtl_all_scratchpad", None)
        if scratch is None or not scratch.winfo_exists():
            return
        pad = xuat_cache.all_pad(self)
        xuat_cache.capture_draft(self, pad)
        doc = getattr(self, "current_doc", None)
        b_uid = getattr(self, "_mtl_all_selected_uid", None)
        eng = self.var_mtl_all_engine.get() if hasattr(self, "var_mtl_all_engine") else "Google"

        if not doc or not doc.boxes or b_uid is None:
            pad.pop("draft_key", None)
            self._mtl_all_last_ctx = None
            if hasattr(self, "lbl_mtl_all_scratch_hdr") and self.lbl_mtl_all_scratch_hdr.winfo_exists():
                self.lbl_mtl_all_scratch_hdr.config(text="Scratchpad (No box selected)")
            self.txt_mtl_all_scratchpad.delete("1.0", tk.END)
            self.txt_mtl_all_scratchpad.edit_reset()
            return

        found = self._find_box_index_by_uid(b_uid)
        if found is None:
            pad.pop("draft_key", None)
            self._mtl_all_last_ctx = None
            self.txt_mtl_all_scratchpad.delete("1.0", tk.END)
            self.txt_mtl_all_scratchpad.edit_reset()
            return

        b_idx, box = found
        ctx = self._mtl_all_ctx_key(b_uid, eng)
        self._mtl_all_last_ctx = ctx
        scratch_hdr = _safe_inst_get(self, "lbl_mtl_all_scratch_hdr", None)
        if scratch_hdr is not None and scratch_hdr.winfo_exists():
            sp = box.speaker or "(Narration)"
            scratch_hdr.config(text=f"Scratchpad — Box #{b_idx + 1} ({sp}) [{drawer.display_name(eng, _safe_inst_get(self, 'mtl_config'))}]")

        if eng == xuat_cache.ENGINE and not xuat_cache.valid(self, box):
            val = ""
        elif force_text is not None:
            val = force_text
        elif ctx in self._mtl_all_results and xuat_cache.all_result_valid(self, box, ctx, allow_manual_override=True):
            val = self._mtl_all_results[ctx]
        else:
            src_hash = _legacy_hash_mtl_source(box.clean_text)
            val = "" if eng == xuat_cache.ENGINE else (xuat_cache.cached_external(self, eng, src_hash, box) or "")

        key = xuat_cache.draft_key(self, box, eng, "all_script")
        edited = xuat_cache.display_result(self, pad, key, val)
        pending = vars(self).get("_mtl_pending_results", {}).get(key)
        tip = vars(self).get("_mtl_all_result_tip")
        if tip is not None:
            tip.set_text(f"New translation:\n{pending}" if pending is not None else "")
        if edited and scratch_hdr is not None and scratch_hdr.winfo_exists():
            label = "Draft kept · hover for new translation" if pending is not None else "Draft"
            scratch_hdr.config(text=f"{label} — Box #{b_idx + 1} [{eng}]")

    def _on_mtl_all_engine_changed(self, _event=None) -> None:
        self._flush_mtl_all_scratchpad()
        self._cancel_mtl_all_batch()
        self._refresh_mtl_all_script_view()

    def _on_mtl_all_list_click(self, event: tk.Event) -> str:
        """Select clicked box block in txt_mtl_all_list and sync bottom scratchpad."""
        if not hasattr(self, "txt_mtl_all_list") or not self.txt_mtl_all_list.winfo_exists():
            return "break"
        try:
            idx_str = self.txt_mtl_all_list.index(f"@{event.x},{event.y}")
            clicked_line = int(idx_str.split(".")[0])
        except Exception:
            return "break"

        target_uid = None
        for start_l, end_l, b_uid in getattr(self, "_mtl_all_block_ranges", []):
            if start_l <= clicked_line <= end_l:
                target_uid = b_uid
                break

        if target_uid is not None and target_uid != self._mtl_all_selected_uid:
            self._flush_mtl_all_scratchpad()
            self._mtl_all_selected_uid = target_uid
            self._refresh_mtl_all_script_view(preserve_scroll=True)
        return "break"

    def _refresh_mtl_all_script_view(
        self,
        preserve_scroll: bool = False,
        reload_scratchpad: bool = True,
    ) -> None:
        """Render all boxes as non-truncated multi-line blocks in txt_mtl_all_list."""
        _legacy_get_box_uid = resolve_legacy_callable("_get_box_uid", _fallback_get_box_uid)
        _legacy_hash_mtl_source = resolve_legacy_callable("_hash_mtl_source", _fallback_hash_mtl_source)
        if not hasattr(self, "txt_mtl_all_list") or not self.txt_mtl_all_list.winfo_exists():
            return

        y_frac = 0.0
        if preserve_scroll:
            try:
                y_frac = self.txt_mtl_all_list.yview()[0]
            except Exception:
                y_frac = 0.0

        doc = getattr(self, "current_doc", None)
        eng = self.var_mtl_all_engine.get() if hasattr(self, "var_mtl_all_engine") else "Google"
        self._mtl_all_block_ranges = []

        self.txt_mtl_all_list.config(state="normal")
        try:
            self.txt_mtl_all_list.delete("1.0", tk.END)
            if not doc or not doc.boxes:
                msg = "Open a story document to translate." if not doc else "Story document has 0 dialogue boxes."
                self.txt_mtl_all_list.insert("1.0", msg, ("mtl_status_empty",))
                self._mtl_all_selected_uid = None
                if reload_scratchpad:
                    self._load_mtl_all_scratchpad()
                return

            valid_uids: List[Optional[int]] = [_legacy_get_box_uid(b) for b in doc.boxes]
            if self._mtl_all_selected_uid not in valid_uids:
                active_idx = max(0, min(getattr(self, "current_box_idx", 0), len(doc.boxes) - 1))
                self._mtl_all_selected_uid = valid_uids[active_idx]

            status_meta = {
                "ready": ("✓", "mtl_status_ready"),
                "translating": ("⏳", "mtl_status_translating"),
                "error": ("⚠", "mtl_status_error"),
                "locked": ("🔒", "mtl_status_locked"),
                "empty": ("-", "mtl_status_empty"),
            }

            for idx, box in enumerate(doc.boxes):
                b_uid = valid_uids[idx]
                ctx = self._mtl_all_ctx_key(b_uid, eng)
                src_text = box.clean_text
                src_hash = _legacy_hash_mtl_source(src_text)

                cached_tr = None if eng == xuat_cache.ENGINE else xuat_cache.cached_external(self, eng, src_hash, box)
                ctx_ready = ctx in self._mtl_all_results and xuat_cache.all_result_valid(self, box, ctx, allow_manual_override=True)
                if self.is_box_locked(idx):
                    st_key = "locked"
                elif eng == xuat_cache.ENGINE and not xuat_cache.valid(self, box):
                    st_key = "error" if self._mtl_all_statuses.get(ctx) == "error" else "empty"
                elif ctx in self._mtl_all_statuses:
                    raw_st = self._mtl_all_statuses[ctx]
                    if raw_st == "ready" and not ctx_ready and cached_tr is None:
                        st_key = "empty"
                    else:
                        st_key = raw_st
                elif ctx_ready or cached_tr is not None:
                    st_key = "ready"
                else:
                    st_key = "empty"

                icon, st_tag = status_meta.get(st_key, ("-", "mtl_status_empty"))
                start_line = int(self.txt_mtl_all_list.index("end-1c").split(".")[0])

                speaker = box.speaker or "(Narration)"
                self.txt_mtl_all_list.insert(tk.END, f"{icon} ", (st_tag,))
                hdr_tags = ("mtl_block_header", "mtl_block_selected") if b_uid == self._mtl_all_selected_uid else ("mtl_block_header",)
                self.txt_mtl_all_list.insert(tk.END, f"Box #{idx + 1} — {speaker}\n", hdr_tags)

                # Full multi-line JP source (no single-line truncation)
                self.txt_mtl_all_list.insert(tk.END, (src_text if src_text else "(Empty)") + "\n", ("mtl_block_src",))

                tr_val = self._mtl_all_results.get(ctx) if ctx_ready else None
                if eng == xuat_cache.ENGINE and st_key != "ready":
                    tr_val = None
                if eng != xuat_cache.ENGINE and tr_val is None and st_key == "ready":
                    tr_val = cached_tr
                if tr_val:
                    self.txt_mtl_all_list.insert(tk.END, f"→ {tr_val}\n", ("mtl_block_tr",))
                elif st_key == "error":
                    err_msg = self._mtl_all_errors.get(ctx, "Translation failed")
                    self.txt_mtl_all_list.insert(tk.END, f"⚠ {err_msg}\n", ("mtl_status_error",))

                end_line = int(self.txt_mtl_all_list.index("end-1c").split(".")[0]) - 1
                self._mtl_all_block_ranges.append((start_line, max(start_line, end_line), b_uid))
                self.txt_mtl_all_list.insert(tk.END, "\n")

            if preserve_scroll:
                self.txt_mtl_all_list.yview_moveto(y_frac)
        finally:
            self.txt_mtl_all_list.config(state="disabled")

        if reload_scratchpad:
            self._load_mtl_all_scratchpad()

    def _dispatch_mtl_all_box(
        self,
        box_idx: int,
        box: Box,
        eng: str,
        bypass_cache: bool = False,
        bypass_xuat_gate: bool = False,
    ) -> bool:
        """Dispatch translate_async for a single box in All Script mode, returning True if worker started."""
        _legacy_mtl_config = resolve_legacy_symbol("MTLConfig", MTLConfig)
        _legacy_translate_async = resolve_legacy_callable("translate_async", translate_async)
        _legacy_get_box_uid = resolve_legacy_callable("_get_box_uid", _fallback_get_box_uid)
        _legacy_hash_mtl_source = resolve_legacy_callable("_hash_mtl_source", _fallback_hash_mtl_source)
        b_uid = _legacy_get_box_uid(box)
        ctx = self._mtl_all_ctx_key(b_uid, eng)
        orig_text = box.clean_text

        if self.is_box_locked(box_idx):
            self._mtl_all_statuses[ctx] = "locked"
            return False
        if eng == xuat_cache.ENGINE:
            xuat_cache.refresh(self, [(box_idx, box)], batch=self._mtl_all_batch_gen)
            return True
        if self._is_mtl_empty_or_punct(orig_text):
            self._mtl_all_statuses[ctx] = "empty"
            return False

        readiness = _check_offline_engine_readiness(self, eng)
        if readiness is not None:
            short_st, detail = readiness
            self._mtl_all_statuses[ctx] = "error"
            all_errors = _safe_inst_get(self, "_mtl_all_errors", None)
            if isinstance(all_errors, dict):
                all_errors[ctx] = detail
            if bypass_cache and hasattr(self, "show_toast"):
                self.show_toast(f"{drawer.display_name(eng, self.mtl_config)}: {short_st} — configure and save in MTL Settings.")
            return False

        src_hash = _legacy_hash_mtl_source(orig_text)
        cached_val = None if bypass_cache else xuat_cache.cached_external(self, eng, src_hash, box)
        if cached_val is not None:
            xuat_cache.capture_draft(self, xuat_cache.all_pad(self))
            self._mtl_all_results[ctx] = xuat_cache.all_draft(self, box, eng, cached_val)
            xuat_cache.record_all_result(
                self,
                ctx,
                xuat_cache.external_miss_decision(self, box) if xuat_cache.external_gated(self) else ("ungated",),
            )
            self._mtl_all_statuses[ctx] = "ready"
            return False

        miss_decision = None
        manual_override_prov = None
        if xuat_cache.external_gated(self):
            miss_decision = xuat_cache.external_miss_decision(self, box)
            if miss_decision is None:
                if bypass_xuat_gate:
                    manual_override_prov = xuat_cache.make_manual_override_provenance(self, box)
                    if manual_override_prov is None:
                        self._mtl_all_statuses[ctx] = "empty"
                        return False
                else:
                    self._mtl_all_statuses[ctx] = "empty"
                    return False

        cfg = _legacy_mtl_config.from_dict(self.mtl_config.to_dict())
        cfg.active_engine = eng
        cfg.use_xuat_cache = eng == "XUAT Cache"
        cfg.protect_tags = True

        self._mtl_all_statuses[ctx] = "translating"
        self._mtl_drawer_req_seq += 1
        req_seq = self._mtl_drawer_req_seq
        self._mtl_all_req_seqs[(b_uid, eng)] = req_seq
        req_revs = _safe_inst_get(self, "_mtl_drawer_req_revs", None)
        if isinstance(req_revs, dict):
            req_revs[req_seq] = _safe_inst_get(self, "_mtl_provider_rev", 0)

        cancel_ev = threading.Event()
        all_cancel_events = _safe_inst_get(self, "_mtl_all_box_cancel_events", None)
        if isinstance(all_cancel_events, dict):
            prev_ev = all_cancel_events.get((b_uid, eng))
            if prev_ev is not None:
                try:
                    prev_ev.set()
                except Exception:
                    pass
            all_cancel_events[(b_uid, eng)] = cancel_ev

        req_meta = (
            str(self.current_file_path or ""),
            id(self.current_doc),
            b_uid,
            src_hash,
            req_seq,
            eng,
            "all_script",
        )
        if xuat_cache.external_gated(self):
            if manual_override_prov is not None:
                req_meta += (None, None, manual_override_prov)
            else:
                req_meta += (None, self._xuat_index_seq, miss_decision)
        self._mtl_single_pending += 1
        try:
            _call_with_supported_kwargs(
                _legacy_translate_async,
                orig_text,
                cfg,
                out_queue=self._mtl_drawer_queue,
                metadata=req_meta,
                xuat_cache=_safe_inst_get(self, "xuat_entries", None),
                cancel_event=cancel_ev,
                plugin_runtime=_safe_inst_get(self, "_mtl_plugin_runtime", None),
            )
        except Exception as exc:
            self._mtl_single_pending -= 1
            cancel_ev.set()
            if isinstance(req_revs, dict):
                req_revs.pop(req_seq, None)
            if isinstance(all_cancel_events, dict):
                all_cancel_events.pop((b_uid, eng), None)
            self._mtl_all_statuses[ctx] = "error"
            self._mtl_all_errors[ctx] = str(exc)
            return False
        if self._mtl_drawer_poll_id is None and self.winfo_exists():
            self._mtl_drawer_poll_id = self.after(50, self._poll_mtl_drawer_queue)
        return True

    def _on_mtl_all_script_refresh_selected(self) -> None:
        """Refresh the currently selected box in All Script mode (isolated from XUAT rescan for external engines)."""
        doc = getattr(self, "current_doc", None)
        if not doc or not doc.boxes:
            self.show_toast("Open a story document to translate.")
            return
        found = self._find_box_index_by_uid(getattr(self, "_mtl_all_selected_uid", None))
        if found is None:
            self.show_toast("Select a box in the list to refresh.")
            return
        b_idx, box = found
        if self.is_box_locked(b_idx):
            self.show_toast(f"🔒 Box {b_idx + 1} is locked against translation.")
            return
        eng = self.var_mtl_all_engine.get()
        self._dispatch_mtl_all_box(
            b_idx,
            box,
            eng,
            bypass_cache=True,
            bypass_xuat_gate=(eng != xuat_cache.ENGINE),
        )
        self._refresh_mtl_all_script_view(preserve_scroll=True)
