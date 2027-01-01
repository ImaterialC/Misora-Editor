from __future__ import annotations

import math
import tkinter as tk
import tkinter.font as tkfont
from typing import Any, Dict, List, Optional, Set, Tuple

from core.continuation_box import is_artificial_box
from core.ngui_tags import NGUI_TAG_RE
from ui.legacy_seam import resolve_legacy_callable, resolve_legacy_symbol
from ui.pa01_layout import (
    load_pa01_icon,
    set_tooltip_text,
    sync_dialogue_select_checkbox_icons,
    sync_pa01_box_select_toggle,
    sync_select_box_placement,
)
from ui.theme_utils import (
    _ensure_wcag_fg,
    _wcag_muted_fg,
    best_contrast_fg,
    get_all_script_card_palette,
)
from ui.widgets import create_tooltip


def _compute_as_selectable_order(doc: Any) -> List[int]:
    """Return ordered selectable All Script box indices ([-1, 0..N-1] with metadata, else [0..N-1])."""
    if doc is None:
        return []
    order: List[int] = []
    has_meta = getattr(doc, "has_metadata", None)
    if callable(has_meta) and has_meta():
        order.append(-1)
    boxes = getattr(doc, "boxes", None) or ()
    order.extend(range(len(boxes)))
    return order


def _compute_as_shift_selection(
    order: List[int],
    current_selected: Set[int],
    anchor: Optional[int],
    target: int,
    prev_shift_range: Optional[Set[int]] = None,
) -> Tuple[Set[int], Set[int], int]:
    """Compute (new_selected, new_shift_range, resolved_anchor) for Excel-like Shift selection.

    Preserves disjoint pre-existing selections outside `prev_shift_range` while allowing
    contiguous range extension, shrinking, and anchor crossing.
    """
    if not order or target not in order:
        return set(current_selected), set(), target
    resolved_anchor = anchor if (anchor is not None and anchor in order) else target
    pos_a = order.index(resolved_anchor)
    pos_t = order.index(target)
    lo, hi = (pos_a, pos_t) if pos_a <= pos_t else (pos_t, pos_a)
    new_range = set(order[lo:hi + 1])
    if prev_shift_range is not None:
        base = set(current_selected) - set(prev_shift_range)
    else:
        base = set(current_selected) - {resolved_anchor}
    valid_order = set(order)
    new_selected = (base | new_range) & valid_order
    return new_selected, new_range, resolved_anchor


def _format_box0_meta_header(title: Any, subtitle: Any) -> str:
    """Format Box 0 title and subtitle values without redundant label prefixes."""
    t_str = str(title or "").strip()
    s_str = str(subtitle or "").strip()
    if t_str and s_str:
        return f"{t_str}  |  {s_str}"
    return t_str or s_str


def _sync_box0_meta_widget_height(
    widget: Any,
    text_str: Optional[str] = None,
    font_tuple: Any = None,
    avail_w: Optional[int] = None,
) -> None:
    """Keep a read-only Box 0 meta header tk.Text sized to its wrapped display lines."""
    if widget is None:
        return
    try:
        if not widget.winfo_exists():
            return
        lines = 1
        actual_w = int(widget.winfo_width() or 0)
        if actual_w > 40:
            disp = widget.count("1.0", "end", "displaylines")
            if disp and disp[0]:
                lines = max(1, int(disp[0]))
        else:
            content = widget.get("1.0", "end-1c") if text_str is None else text_str
            if content and avail_w and avail_w > 40:
                try:
                    f_spec = font_tuple if font_tuple is not None else widget.cget("font")
                    f = tkfont.Font(font=f_spec)
                    px = int(f.measure(content))
                    lines = max(1, math.ceil(max(1, px) / max(80, avail_w - 12)))
                except Exception:
                    lines = 1
        if int(widget.cget("height") or 1) != lines:
            widget.configure(height=lines)
    except Exception:
        pass


def _set_box0_meta_header_widget(
    widget: Any,
    title: Any,
    subtitle: Any,
    theme: Dict[str, Any],
    font_tuple: Any,
    avail_w: Optional[int] = None,
) -> None:
    """Populate and style a read-only tk.Text Box 0 meta header with a theme-aware | separator."""
    if widget is None:
        return
    try:
        if not widget.winfo_exists():
            return
    except Exception:
        return
    t_str = str(title or "").strip()
    s_str = str(subtitle or "").strip()
    card_bg = theme.get("bg_panel", "#ffffff")
    fg_title = _ensure_wcag_fg(theme.get("fg_text", "#221833"), card_bg, min_ratio=4.5)
    fg_sep = _wcag_muted_fg(theme.get("misora_pink", "#7b42bc"), card_bg, fg_title, min_ratio=4.5)
    fg_sub = _wcag_muted_fg(theme.get("fg_muted", fg_title), card_bg, fg_title, min_ratio=4.5)
    base_fam = font_tuple[0] if isinstance(font_tuple, (tuple, list)) and len(font_tuple) >= 1 else "Segoe UI"
    base_sz = int(font_tuple[1]) if isinstance(font_tuple, (tuple, list)) and len(font_tuple) >= 2 else 9
    bold_font = (base_fam, base_sz, "bold")
    normal_font = (base_fam, base_sz)
    try:
        widget.configure(
            state="normal",
            bg=card_bg,
            fg=fg_title,
            font=bold_font,
            selectbackground=theme.get("highlight_bg", card_bg),
            selectforeground=fg_title,
        )
        widget.tag_configure("meta_title", foreground=fg_title, font=bold_font)
        widget.tag_configure("meta_sep", foreground=fg_sep, font=bold_font)
        widget.tag_configure("meta_subtitle", foreground=fg_sub, font=normal_font)
        widget.delete("1.0", tk.END)
        if t_str and s_str:
            widget.insert(tk.END, t_str, "meta_title")
            widget.insert(tk.END, "  |  ", "meta_sep")
            widget.insert(tk.END, s_str, "meta_subtitle")
        elif t_str:
            widget.insert(tk.END, t_str, "meta_title")
        elif s_str:
            widget.insert(tk.END, s_str, "meta_subtitle")
        widget.configure(state="disabled")
        _sync_box0_meta_widget_height(
            widget,
            text_str=_format_box0_meta_header(t_str, s_str),
            font_tuple=bold_font,
            avail_w=avail_w,
        )
    except Exception:
        pass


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


class _CardBoolState:
    """Zero-Tcl-handle boolean state holder for virtualized pool cards (DEC-08 / MOD-10)."""

    __slots__ = ("_value",)

    def __init__(self, value: bool = False) -> None:
        self._value = bool(value)

    def get(self) -> bool:
        return self._value

    def set(self, value: bool) -> None:
        self._value = bool(value)


class _AllScriptPoolCard(tk.Frame):
    """Reusable read-only virtualized All Script dialogue card widget (S10 / PA-02b)."""

    def __init__(self, master: tk.Misc, app: "MisoraApp") -> None:
        super().__init__(master, bd=0, highlightthickness=1, takefocus=0)
        self.app: Optional["MisoraApp"] = app
        self.bound_box_idx: Optional[int] = None
        self.bound_box_uid: Optional[int] = None
        self.win_id: Optional[int] = None
        self.var_selected: Optional[_CardBoolState] = _CardBoolState(False)
        self._tooltips: List[Any] = []

        # Compact vertical left rail (~24px) holding vector checkbox + lock, leaving lower room for future badges.
        self.left_rail = tk.Frame(self, width=24, bd=0, highlightthickness=0)
        self.left_rail.pack_propagate(False)
        self.left_rail.pack(side="left", fill="y", padx=(2, 2), pady=2)

        self.sel_slot = tk.Frame(self.left_rail, width=22, height=22, bd=0, highlightthickness=0)
        self.sel_slot.pack_propagate(False)
        self.sel_slot.pack(side="top", pady=(2, 2))
        self.lbl_sel = tk.Label(
            self.sel_slot, text="", anchor="center", cursor="hand2", bd=0, highlightthickness=0,
        )
        self.lbl_sel.pack(fill="both", expand=True)
        self.lbl_sel._pa01_icon_ref = None

        self.lock_slot = tk.Frame(self.left_rail, width=22, height=22, bd=0, highlightthickness=0)
        self.lock_slot.pack_propagate(False)
        self.lock_slot.pack(side="top", pady=(1, 2))
        self.lbl_lock = tk.Label(
            self.lock_slot, text="🔓", font=("Segoe UI", 9), anchor="center", cursor="hand2",
            bd=0, highlightthickness=0,
        )
        self.lbl_lock.pack(fill="both", expand=True)
        self.lbl_lock._pa01_icon_ref = None

        self.content_col = tk.Frame(self, bd=0, highlightthickness=0)
        self.content_col.pack(side="left", fill="both", expand=True)

        self.hdr = tk.Frame(self.content_col, padx=6, pady=3)
        self.hdr.pack(fill="x")

        self.lbl_badge = tk.Label(
            self.hdr, text="◆ #001", font=("Consolas", 9, "bold"), anchor="w"
        )
        self.lbl_badge.pack(side="left", padx=(0, 6))

        self.lbl_speaker = tk.Label(self.hdr, text="", anchor="w")
        self.lbl_speaker.pack(side="left", padx=(0, 6))

        self.lbl_voice = tk.Label(self.hdr, text="", anchor="w")
        self.lbl_voice.pack(side="left", padx=(0, 6))
        self.lbl_voice._pa01_icon_ref = None

        self.lbl_segs = tk.Label(self.hdr, text="", anchor="w")
        self.lbl_segs.pack(side="left")

        # Dual sub-header (packed only in All Script + Dual) showing Source & Target Actors directly above panes.
        self.dual_hdr = tk.Frame(self.content_col, bd=0, highlightthickness=0)
        self.dual_hdr.grid_columnconfigure(0, weight=1, uniform="as_dual_actor")
        self.dual_hdr.grid_columnconfigure(1, weight=1, uniform="as_dual_actor")
        self.lbl_dual_src_actor = tk.Label(
            self.dual_hdr, text="", font=("Segoe UI", 8, "bold"), anchor="w",
        )
        self.lbl_dual_src_actor.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.lbl_dual_tgt_actor = tk.Label(
            self.dual_hdr, text="", font=("Segoe UI", 8, "bold"), anchor="w",
        )
        self.lbl_dual_tgt_actor.grid(row=0, column=1, sticky="ew", padx=(6, 0))

        self.body_wrap = tk.Frame(self.content_col, padx=0, pady=0, bd=0, highlightthickness=0)
        self.body_wrap.pack_propagate(False)
        self.body_wrap.pack(anchor="w", padx=(4, 6), pady=(0, 5))

        self.txt_source = tk.Text(
            self.body_wrap,
            width=1,
            height=3,
            wrap="none",
            undo=False,
            state="disabled",
            cursor="arrow",
            bd=0,
            relief="flat",
            highlightthickness=1,
            padx=8,
            pady=4,
            takefocus=1,
            exportselection=False,
        )
        self.txt_source.pack_forget()
        self.txt_source._as_pool_card = self  # type: ignore[attr-defined]
        self.txt_source.bind(
            "<Button-1>",
            lambda e, c=self: (c.txt_source.focus_set(), self.app._on_as_card_click(c, e))[1] if self.app else None,
        )
        self.txt_source.bind(
            "<Shift-Button-1>",
            lambda e, c=self: (c.txt_source.focus_set(), self.app._on_as_card_click(c, e), "break")[2] if self.app else "break",
        )
        self.txt_source.bind("<Shift-B1-Motion>", lambda _e: "break")
        self.txt_source.bind(
            "<Double-Button-1>",
            lambda _e, c=self: (self.app._on_as_card_double_click(c), "break")[1] if self.app else "break",
        )
        self.txt_source.bind(
            "<Shift-MouseWheel>",
            lambda e, c=self: self.app._on_as_card_shift_mousewheel(e, c) if self.app else "break",
        )
        self.txt_source.bind("<Up>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "up") if self.app else "break")
        self.txt_source.bind("<Down>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "down") if self.app else "break")
        self.txt_source.bind("<Shift-Up>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "shift_up") if self.app else "break")
        self.txt_source.bind("<Shift-Down>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "shift_down") if self.app else "break")
        self.txt_source.bind("<Escape>", lambda _e: self.app._on_as_escape_clear_selection() if (self.app and hasattr(self.app, "_on_as_escape_clear_selection")) else None)
        self.txt_source.bind("<Prior>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "prior") if self.app else "break")
        self.txt_source.bind("<Next>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "next") if self.app else "break")
        self.app._install_shortcuts_bindtag(self.txt_source)

        self.txt_body = tk.Text(
            self.body_wrap,
            width=1,
            height=3,
            wrap="none",
            undo=False,
            state="disabled",
            cursor="arrow",
            bd=0,
            relief="flat",
            highlightthickness=1,
            padx=8,
            pady=4,
            takefocus=1,
            exportselection=False,
        )
        self.txt_body.pack(fill="both", expand=True)
        self.txt_body._as_pool_card = self  # type: ignore[attr-defined]

        # Single recycled 350 ms ToolTips (updated via set_text on rebind, zero pool allocation lag).
        _legacy_create_tooltip = resolve_legacy_callable("create_tooltip", create_tooltip)
        for widget, tip_text in (
            (self.lbl_badge, "Dialogue Box — Click to focus, double-click to edit in Dialogue view"),
            (self.lbl_sel, "Select Dialogue Box"),
            (self.lbl_lock, "Translation Lock — Click to lock or unlock this dialogue box"),
        ):
            try:
                self._tooltips.append(_legacy_create_tooltip(widget, tip_text, delay_ms=350))
            except Exception:
                pass

        # Dynamic event bindings reading card.bound_box_idx at event time (zero stale closures)
        self.lbl_sel.bind("<Button-1>", lambda e, c=self: self.app._on_as_card_sel_click(c, e) if self.app else "break")
        self.lbl_sel.bind("<Shift-Button-1>", lambda e, c=self: self.app._on_as_card_sel_click(c, e) if self.app else "break")
        self.lbl_lock.bind("<Button-1>", lambda _e, c=self: self.app._on_as_card_lock_click(c) if self.app else "break")

        for w in (
            self, self.left_rail, self.content_col, self.hdr, self.dual_hdr,
            self.lbl_dual_src_actor, self.lbl_dual_tgt_actor,
            self.lbl_badge, self.lbl_speaker, self.lbl_voice, self.lbl_segs, self.body_wrap,
        ):
            w.bind("<Button-1>", lambda e, c=self: (c.txt_body.focus_set(), self.app._on_as_card_click(c, e))[1] if self.app else None)
            w.bind("<Shift-Button-1>", lambda e, c=self: (c.txt_body.focus_set(), self.app._on_as_card_click(c, e), "break")[2] if self.app else "break")
            w.bind("<Double-Button-1>", lambda _e, c=self: self.app._on_as_card_double_click(c) if self.app else None)
            w.bind("<MouseWheel>", lambda e: self.app._on_as_mousewheel(e) if self.app else "break")
        for w in (self.sel_slot, self.lock_slot, self.lbl_sel, self.lbl_lock):
            w.bind("<MouseWheel>", lambda e: self.app._on_as_mousewheel(e) if self.app else "break")

        self.txt_body.bind(
            "<Button-1>",
            lambda e, c=self: (c.txt_body.focus_set(), self.app._on_as_card_click(c, e))[1] if self.app else None,
        )
        self.txt_body.bind(
            "<Shift-Button-1>",
            lambda e, c=self: (c.txt_body.focus_set(), self.app._on_as_card_click(c, e), "break")[2] if self.app else "break",
        )
        self.txt_body.bind("<Shift-B1-Motion>", lambda _e: "break")
        self.txt_body.bind(
            "<Double-Button-1>",
            lambda _e, c=self: (self.app._on_as_card_double_click(c), "break")[1] if self.app else "break",
        )
        self.txt_body.bind("<Return>", lambda _e, c=self: (self.app._on_as_card_double_click(c), "break")[1] if self.app else "break")
        self.txt_body.bind("<MouseWheel>", lambda e: self.app._on_as_mousewheel(e) if self.app else "break")
        self.txt_source.bind("<MouseWheel>", lambda e: self.app._on_as_mousewheel(e) if self.app else "break")
        self.txt_body.bind("<Shift-MouseWheel>", lambda e, c=self: self.app._on_as_card_shift_mousewheel(e, c) if self.app else "break")
        self.txt_body.bind("<Up>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "up") if self.app else "break")
        self.txt_body.bind("<Down>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "down") if self.app else "break")
        self.txt_body.bind("<Shift-Up>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "shift_up") if self.app else "break")
        self.txt_body.bind("<Shift-Down>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "shift_down") if self.app else "break")
        self.txt_body.bind("<Escape>", lambda _e: self.app._on_as_escape_clear_selection() if (self.app and hasattr(self.app, "_on_as_escape_clear_selection")) else None)
        self.txt_body.bind("<Prior>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "prior") if self.app else "break")
        self.txt_body.bind("<Next>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "next") if self.app else "break")
        self.txt_body.bind(
            "<Configure>",
            lambda _e: self.app._schedule_pixel_ruler_redraw()
            if self.app and hasattr(self.app, "_schedule_pixel_ruler_redraw") else None,
        )
        self.app._install_shortcuts_bindtag(self.txt_body)
        self.bind("<Destroy>", self._on_card_destroy, add="+")

    def _on_card_destroy(self, event: Any = None) -> None:
        if event is not None and getattr(event, "widget", None) is not self:
            return
        self._cleanup_card()

    def _cleanup_card(self) -> None:
        for tip in list(getattr(self, "_tooltips", ()) or ()):
            try:
                tip.on_destroy()
            except Exception:
                pass
        if hasattr(self, "_tooltips"):
            self._tooltips.clear()
        for w in (getattr(self, "lbl_sel", None), getattr(self, "lbl_lock", None), getattr(self, "lbl_voice", None)):
            if w is not None:
                try:
                    w._pa01_icon_ref = None
                except Exception:
                    pass
        self.var_selected = None
        self.app = None


class _AllScriptBox0Card(tk.Frame):
    """Full-width, auto-wrapped Box 0 Story Metadata & Synopsis block for All Script (U-17, U-18)."""

    def __init__(self, master: tk.Misc, app: "MisoraApp") -> None:
        super().__init__(master, bd=0, highlightthickness=1, takefocus=0)
        self.app: Optional["MisoraApp"] = app
        self.bound_box_idx: int = -1
        self.win_id: Optional[int] = None
        self.var_selected: Optional[_CardBoolState] = _CardBoolState(False)
        self._tooltips: List[Any] = []

        self.left_rail = tk.Frame(self, width=24, bd=0, highlightthickness=0)
        self.left_rail.pack_propagate(False)
        self.left_rail.pack(side="left", fill="y", padx=(2, 2), pady=2)

        self.sel_slot = tk.Frame(self.left_rail, width=22, height=22, bd=0, highlightthickness=0)
        self.sel_slot.pack_propagate(False)
        self.sel_slot.pack(side="top", pady=(2, 2))
        self.lbl_sel = tk.Label(
            self.sel_slot, text="", anchor="center", cursor="hand2", bd=0, highlightthickness=0,
        )
        self.lbl_sel.pack(fill="both", expand=True)
        self.lbl_sel._pa01_icon_ref = None

        self.lbl_lock_pad = tk.Label(self.left_rail, text="", width=2, anchor="center")
        self.lbl_lock_pad.pack(side="top", pady=(1, 2))

        self.content_col = tk.Frame(self, bd=0, highlightthickness=0)
        self.content_col.pack(side="left", fill="both", expand=True)

        self.hdr = tk.Frame(self.content_col, padx=6, pady=3)
        self.hdr.pack(fill="x")

        self.lbl_badge = tk.Label(
            self.hdr, text="◆ #000", font=("Consolas", 9, "bold"), anchor="w"
        )
        self.lbl_badge.pack(side="left", padx=(0, 6))

        self.lbl_title_tag = tk.Label(
            self.hdr, text="[STORY METADATA & SYNOPSIS]", font=("Segoe UI", 9, "bold"), anchor="w"
        )
        self.lbl_title_tag.pack(side="left")

        self.box0_split = tk.Frame(self.content_col, bd=0, highlightthickness=0)
        self.box0_split.pack(fill="both", expand=True)
        self.box0_split.grid_rowconfigure(0, weight=1)
        self.box0_split.grid_columnconfigure(0, weight=0, uniform="")
        self.box0_split.grid_columnconfigure(1, weight=1, uniform="")

        self.src_col = tk.Frame(self.box0_split, bd=0, highlightthickness=0)
        self.lbl_src_meta = tk.Text(
            self.src_col,
            width=1,
            height=1,
            wrap="word",
            undo=False,
            state="disabled",
            cursor="arrow",
            bd=0,
            relief="flat",
            highlightthickness=0,
            padx=6,
            pady=2,
            takefocus=0,
            exportselection=False,
        )
        self.lbl_src_meta.pack(fill="x")
        self.lbl_src_meta.bind("<Configure>", lambda e: _sync_box0_meta_widget_height(e.widget))
        for _seq in ("<B1-Motion>", "<Shift-B1-Motion>", "<Double-Button-1>", "<Triple-Button-1>"):
            self.lbl_src_meta.bind(_seq, lambda _e: "break")
        self.txt_source_summary = tk.Text(
            self.src_col,
            width=1,
            height=3,
            wrap="word",
            undo=False,
            state="disabled",
            cursor="arrow",
            bd=0,
            relief="flat",
            highlightthickness=1,
            padx=10,
            pady=6,
            takefocus=1,
            exportselection=False,
        )
        self.txt_source_summary.pack(fill="both", expand=True)

        self.tgt_col = tk.Frame(self.box0_split, bd=0, highlightthickness=0)
        self.tgt_col.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=(4, 6), pady=(2, 6))
        self.lbl_meta = tk.Text(
            self.tgt_col,
            width=1,
            height=1,
            wrap="word",
            undo=False,
            state="disabled",
            cursor="arrow",
            bd=0,
            relief="flat",
            highlightthickness=0,
            padx=6,
            pady=2,
            takefocus=0,
            exportselection=False,
        )
        self.lbl_meta.pack(fill="x")
        self.lbl_meta.bind("<Configure>", lambda e: _sync_box0_meta_widget_height(e.widget))
        for _seq in ("<B1-Motion>", "<Shift-B1-Motion>", "<Double-Button-1>", "<Triple-Button-1>"):
            self.lbl_meta.bind(_seq, lambda _e: "break")

        self.txt_summary = tk.Text(
            self.tgt_col,
            width=1,
            height=3,
            wrap="word",
            undo=False,
            state="disabled",
            cursor="arrow",
            bd=0,
            relief="flat",
            highlightthickness=1,
            padx=10,
            pady=6,
            takefocus=1,
            exportselection=False,
        )
        self.txt_summary.pack(fill="both", expand=True)

        _legacy_create_tooltip = resolve_legacy_callable("create_tooltip", create_tooltip)
        for widget, tip_text in (
            (self.lbl_badge, "Meta (Dialogue Box #0) — Story metadata and synopsis"),
            (self.lbl_sel, "Select Meta (Dialogue Box #0)"),
        ):
            try:
                self._tooltips.append(_legacy_create_tooltip(widget, tip_text, delay_ms=350))
            except Exception:
                pass

        self.lbl_sel.bind("<Button-1>", lambda e: self.app._on_as_box0_sel_click(e) if self.app else "break")
        self.lbl_sel.bind("<Shift-Button-1>", lambda e: self.app._on_as_box0_sel_click(e) if self.app else "break")
        for w in (
            self, self.left_rail, self.content_col, self.hdr, self.lbl_lock_pad,
            self.lbl_badge, self.lbl_title_tag, self.box0_split, self.src_col,
            self.tgt_col, self.lbl_src_meta, self.lbl_meta,
            self.txt_source_summary, self.txt_summary,
        ):
            w.bind("<Button-1>", lambda e, b=self: (b.txt_summary.focus_set(), self.app._on_as_box0_click(e))[1] if self.app else None)
            w.bind("<Shift-Button-1>", lambda e, b=self: (b.txt_summary.focus_set(), self.app._on_as_box0_click(e), "break")[2] if self.app else "break")
            if w not in (self.lbl_src_meta, self.lbl_meta):
                w.bind("<Double-Button-1>", lambda _e: (self.app._on_as_box0_double_click(), "break")[1] if self.app else "break")
            w.bind("<MouseWheel>", lambda e: self.app._on_as_mousewheel(e) if self.app else "break")
        for w in (self.txt_summary, self.txt_source_summary, self.lbl_meta, self.lbl_src_meta):
            w.bind("<Shift-B1-Motion>", lambda _e: "break")
        for w in (self.txt_summary, self.txt_source_summary):
            w.bind("<Up>", lambda _e: (self.app.on_prev_box(), "break")[1] if self.app else "break")
            w.bind("<Down>", lambda _e: (self.app.on_next_box(), "break")[1] if self.app else "break")
            w.bind("<Shift-Up>", lambda _e: self.app._on_as_shift_arrow(-1) if (self.app and hasattr(self.app, "_on_as_shift_arrow")) else "break")
            w.bind("<Shift-Down>", lambda _e: self.app._on_as_shift_arrow(1) if (self.app and hasattr(self.app, "_on_as_shift_arrow")) else "break")
            w.bind("<Escape>", lambda _e: self.app._on_as_escape_clear_selection() if (self.app and hasattr(self.app, "_on_as_escape_clear_selection")) else None)
        for w in (self.sel_slot, self.lbl_sel):
            w.bind("<MouseWheel>", lambda e: self.app._on_as_mousewheel(e) if self.app else "break")
        self.app._install_shortcuts_bindtag(self.txt_source_summary)
        self.app._install_shortcuts_bindtag(self.txt_summary)
        self.bind("<Destroy>", self._on_card_destroy, add="+")

    def _on_card_destroy(self, event: Any = None) -> None:
        if event is not None and getattr(event, "widget", None) is not self:
            return
        self._cleanup_card()

    def _cleanup_card(self) -> None:
        for tip in list(getattr(self, "_tooltips", ()) or ()):
            try:
                tip.on_destroy()
            except Exception:
                pass
        if hasattr(self, "_tooltips"):
            self._tooltips.clear()
        if getattr(self, "lbl_sel", None) is not None:
            try:
                self.lbl_sel._pa01_icon_ref = None
            except Exception:
                pass
        self.var_selected = None
        self.app = None


class AllScriptViewMixin:
    """All Script, Continuous View, and multi-box selection presentation methods."""

    def _sync_continuous_gutter_scroll(self, *args) -> None:
        """Keep line number gutter perfectly scrolled in lockstep with continuous text."""
        if hasattr(self, "gutter_cont") and self.show_line_numbers:
            try:
                self.gutter_cont.yview_moveto(args[0])
            except Exception:
                pass

    def _on_continuous_vscroll(self, *args) -> None:
        """Handle vertical scrollbar motion for both text and gutter."""
        try:
            self.txt_continuous.yview(*args)
            if hasattr(self, "gutter_cont") and self.show_line_numbers:
                self.gutter_cont.yview(*args)
        except Exception:
            pass

    def _on_toggle_continuous_view(self) -> None:
        """Switch Game Display between Dialogue mode and Virtualized All Script mode (U-05 / S10)."""
        self._flush_quick_edit_session()
        self._as_highlighted_idx = None
        if self.var_continuous_view.get():
            char_offset = 0
            try:
                target_w = self.txt_box0_summary if self.is_box0_active else self.txt_dialogue
                diff = target_w.count("1.0", "insert", "chars")
                char_offset = max(0, diff[0] if diff else 0)
            except Exception:
                char_offset = 0

            # U-05: Entering All Script removes/disables All Script Preview
            if getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get():
                self.var_preview_compiled.set(False)
            self._sync_preview_toggle_availability()

            self.gd_scroll_wrap.pack_forget()
            self.continuous_wrap.pack(fill="both", expand=True, padx=8, pady=(0, 6))
            self._update_top_header_title()
            self._update_views()
            if hasattr(self, "_switch_bottom_tab"):
                self._switch_bottom_tab("quick_edit", flush=False)
            target_idx = -1 if self.is_box0_active else self.current_box_idx
            self._focus_continuous_box(target_idx, move_cursor=True, char_offset=char_offset)
        else:
            # 1. Flush any uncommitted Quick Edit or plain-text edits
            self._flush_quick_edit_session()
            self._flush_continuous_card_edits()

            # 2. Extract char offset from active editor if applicable
            char_offset = 0
            if self.current_doc or hasattr(self, "txt_continuous"):
                try:
                    active = self.txt_continuous if not self.current_doc else (
                        self._as_box0_card.txt_summary if self.is_box0_active
                        else self._as_visible_cards[self.current_box_idx].txt_body)
                    diff = active.count("1.0", "insert", "chars")
                    char_offset = max(0, diff[0] if diff else 0)
                except Exception:
                    char_offset = 0

            self._sync_preview_toggle_availability()
            self.continuous_wrap.pack_forget()
            self.gd_scroll_wrap.pack(fill="both", expand=True, padx=4, pady=(0, 4))
            self._update_top_header_title()
            self._update_views()

            try:
                target_w = self.txt_box0_summary if self.is_box0_active else self.txt_dialogue
                target_w.mark_set("insert", f"1.0 + {max(0, char_offset)}c")
                target_w.see("insert")
                target_w.focus_set()

                def _ensure_return_focus(w=target_w):
                    if getattr(self, "_destroyed", False):
                        return
                    if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
                        return
                    try:
                        if w.winfo_exists() and str(w.cget("state")) != "disabled":
                            w.focus_set()
                    except Exception:
                        pass

                self.after_idle(_ensure_return_focus)
            except Exception:
                pass

        if hasattr(self, "_set_mtl_drawer_mode"):
            self._set_mtl_drawer_mode("all_script" if self.var_continuous_view.get() else "dialogue")

    def _toggle_continuous_shortcut(self) -> None:
        self.var_continuous_view.set(not self.var_continuous_view.get())
        self._on_toggle_continuous_view()

    def _on_cont_mousewheel(self, event) -> str:
        """Scroll continuous stream canvas smoothly and prevent child widgets from eating the scroll event."""
        if hasattr(self, "cont_canvas") and self.cont_canvas.winfo_exists():
            delta = getattr(event, "delta", 0)
            if delta:
                self.cont_canvas.yview_scroll(int(-1 * (delta / 120)), "units")
        return "break"

    def _resize_cont_canvas(self, width: int) -> None:
        """Debounced canvas window resize to eliminate sash-drag stutter."""
        self._cont_resize_job = None
        if hasattr(self, "cont_canvas") and hasattr(self, "cont_canvas_window") and self.cont_canvas.winfo_exists():
            try:
                self.cont_canvas.itemconfig(self.cont_canvas_window, width=width)
            except Exception:
                pass

    def _on_toggle_select_box_mode(self) -> None:
        """Toggle multi-box selection mode in both Dialogue and All Script views."""
        enabled = bool(self.var_select_box_mode.get())
        if not enabled:
            self._selected_boxes.clear()
            self._as_shift_range = None
            self._as_selection_anchor = None
            self._as_shift_cursor = None
        if self.var_continuous_view.get():
            if self.current_doc and hasattr(self, "_refresh_as_visible_selection_slots"):
                self._refresh_as_visible_selection_slots()
            else:
                self._render_continuous_view()
        else:
            # All Script card selectors remain always available; this state only gates
            # the Row-3 All/None bulk actions for compatibility.
            self._update_dialogue_select_box_ui()
        self._update_select_all_boxes_ui()
        self.show_toast(f"Dialogue Box selection mode {'enabled' if enabled else 'disabled'}")

    def _update_select_all_boxes_ui(self) -> None:
        """Synchronize the Row-3 3-mode Select Toggle across Dialogue & All Script views (T-19)."""
        sync_pa01_box_select_toggle(self)
        for attr_name in ("btn_select_all_boxes", "btn_deselect_all_boxes"):
            btn = getattr(self, attr_name, None)
            if btn is not None and btn.winfo_exists() and self._is_widget_packed(btn):
                btn.pack_forget()

    def _on_select_all_boxes(self) -> None:
        """Select all boxes including Box 0 / Meta (-1) while preserving locks (T-19)."""
        if not self.current_doc:
            return
        has_meta = callable(getattr(self.current_doc, "has_metadata", None)) and self.current_doc.has_metadata()
        if not self.current_doc.boxes and not has_meta:
            return
        selected = set(range(len(self.current_doc.boxes)))
        if has_meta:
            selected.add(-1)
        self._selected_boxes = selected
        self._as_selection_anchor = None
        self._as_shift_range = None
        self._as_shift_cursor = None
        if hasattr(self, "var_select_box_mode"):
            self.var_select_box_mode.set(bool(self._selected_boxes))
        if self.var_continuous_view.get():
            if hasattr(self, "_refresh_as_visible_selection_slots"):
                self._refresh_as_visible_selection_slots()
        else:
            self._update_dialogue_select_box_ui()
        self._update_select_all_boxes_ui()
        suffix = " (including Box 0)" if has_meta else ""
        self.show_toast(f"Selected all {len(self._selected_boxes)} boxes{suffix}")

    def _on_deselect_all_boxes(self) -> None:
        """Clear all box selections while keeping Translation Lock states untouched (Q-10)."""
        self._selected_boxes.clear()
        self._as_shift_range = None
        self._as_selection_anchor = None
        self._as_shift_cursor = None
        if hasattr(self, "var_select_box_mode"):
            self.var_select_box_mode.set(False)
        if self.var_continuous_view.get():
            if hasattr(self, "_refresh_as_visible_selection_slots"):
                self._refresh_as_visible_selection_slots()
        else:
            self._update_dialogue_select_box_ui()
        self._update_select_all_boxes_ui()
        self.show_toast("Deselected all dialogue boxes (0 selected)")

    def _update_dialogue_select_box_ui(self) -> None:
        """Synchronize the always-active ruler/fallback selector for the current Dialogue box."""
        sync_select_box_placement(self)
        sync_pa01_box_select_toggle(self)
        checkbox = getattr(self, "cb_dialogue_select", None)
        if checkbox is None or not checkbox.winfo_exists():
            return
        if self.var_continuous_view.get():
            return
        if not self.current_doc:
            self.var_dialogue_box_sel.set(False)
            control_state = "disabled"
            selection_tip = "Select Dialogue Box — Open a story file to select the active dialogue box"
        else:
            is_box0 = bool(getattr(self, "is_box0_active", False))
            b_idx = -1 if is_box0 else self.current_box_idx
            b_label = "Meta (Dialogue Box #0)" if is_box0 else f"Dialogue Box #{self.current_box_idx + 1}"
            selected = b_idx in self._selected_boxes
            self.var_dialogue_box_sel.set(selected)
            control_state = "normal"
            count = len(self._selected_boxes)
            state_label = "selected" if selected else "not selected"
            selection_tip = f"Select Dialogue Box — {b_label} is {state_label} ({count} selected)"
        # Both visible placements share the same BooleanVar and enabled state; only one is mapped at a time.
        for widget_name in ("cb_sel_box_gutter", "cb_sel_box_fallback"):
            widget = getattr(self, widget_name, None)
            if widget is None or not widget.winfo_exists():
                continue
            widget.configure(state=control_state)
            set_tooltip_text(widget, selection_tip)
        sync_dialogue_select_checkbox_icons(self)

    def _on_dialogue_box_sel_toggle(self) -> None:
        """Select/deselect the active Dialogue box and confirm the exact resulting selection count."""
        is_box0 = bool(getattr(self, "is_box0_active", False))
        box_index = -1 if is_box0 else self.current_box_idx
        box_label = "Meta (Dialogue Box #0)" if is_box0 else f"Dialogue Box #{self.current_box_idx + 1}"
        selected = bool(self.var_dialogue_box_sel.get())

        if selected:
            self._selected_boxes.add(box_index)
            # Selecting the active box automatically exposes the coherent All/None controls.
            self.var_select_box_mode.set(True)
        else:
            self._selected_boxes.discard(box_index)
            if not self._selected_boxes:
                self.var_select_box_mode.set(False)

        self._update_dialogue_select_box_ui()
        self._update_select_all_boxes_ui()
        self.show_toast(
            f"{box_label} {'selected' if selected else 'deselected'} "
            f"({len(self._selected_boxes)} selected)"
        )

    def _get_as_viewport_size(self) -> Tuple[int, int]:
        """Return current All Script canvas viewport (width, height) in pixels."""
        vw = 0
        vh = 0
        if hasattr(self, "cont_canvas") and self.cont_canvas.winfo_exists():
            try:
                vw = int(self.cont_canvas.winfo_width() or 0)
                vh = int(self.cont_canvas.winfo_height() or 0)
            except Exception:
                vw = vh = 0
        if vw <= 1:
            try:
                vw = int(self.cont_canvas.winfo_reqwidth() or 0)
            except Exception:
                vw = 0
        if vw <= 1:
            vw = 760
        if vh <= 1:
            vh = 520
        return vw, vh

    def _compute_as_card_metrics(self) -> None:
        """Compute active-font 54d body width and 3-line body height (S10 Guardrail #2 / BUG-NEW-01)."""
        safe_w = self._get_54d_reference_safe_w()
        body_bd = 1
        body_padx = 8
        body_pady = 4
        # Pixel container width matches the active dialogue font's 54d width.
        self._as_body_w = safe_w + (body_padx * 2) + (body_bd * 2) + 2
        f = self._get_dialogue_measure_font()
        line_h = max(16, int(f.metrics("linespace") or 18))
        self._as_body_h = (line_h * 3) + (body_pady * 2) + (body_bd * 2) + 4
        dual = getattr(self, "_dual_view_controller", None)
        dual_hdr_h = 20 if (dual is not None and bool(getattr(dual, "active", False))) else 0
        hdr_h = 28 + dual_hdr_h
        pad_bottom = 8
        gap = 8
        self._as_card_slot_h = hdr_h + self._as_body_h + pad_bottom + gap

    def _ensure_as_pool_capacity(self, viewport_h: int) -> None:
        """Size pooled card count dynamically from ceil(viewport_h / slot_h) + overscan."""
        _legacy_pool_card_cls = resolve_legacy_symbol("_AllScriptPoolCard", _AllScriptPoolCard)
        if not hasattr(self, "cont_canvas") or not self.cont_canvas.winfo_exists():
            return
        slot_h = max(1, int(getattr(self, "_as_card_slot_h", 120) or 120))
        overscan = int(getattr(self, "_as_pool_overscan", 3) or 3)
        needed = min(1000, max(4, math.ceil(max(1, viewport_h) / slot_h) + overscan))

        while len(self._as_card_pool) < needed:
            card = _legacy_pool_card_cls(self.cont_canvas, self)
            card.win_id = self.cont_canvas.create_window(-2000, -2000, window=card, anchor="nw", state="hidden")
            self._as_card_pool.append(card)

        if len(self._as_card_pool) > min(1000, needed + 6):
            keep = min(1000, needed + 2)
            while len(self._as_card_pool) > keep:
                victim = None
                for c in reversed(self._as_card_pool):
                    if c.bound_box_idx is None:
                        victim = c
                        break
                if victim is None:
                    break
                self._as_card_pool.remove(victim)
                try:
                    if victim.win_id is not None:
                        self.cont_canvas.delete(victim.win_id)
                    victim.destroy()
                except Exception:
                    pass

    def _recompute_as_pool_for_height(self, viewport_h: int) -> None:
        """Recompute pool capacity for `viewport_h` and re-layout visible cards."""
        self._compute_as_card_metrics()
        self._ensure_as_pool_capacity(max(120, int(viewport_h)))
        self._layout_as_visible_cards(viewport_h_override=max(120, int(viewport_h)))

    def _on_as_viewport_resized(self, width: int, height: int) -> None:
        """Handle All Script canvas resize without rebuilding document slots unnecessarily."""
        self._cont_resize_job = None
        if not getattr(self, "var_continuous_view", None) or not self.var_continuous_view.get():
            return
        if not self.current_doc or not self.current_doc.boxes:
            return
        if height > 1:
            self._compute_as_card_metrics()
            self._ensure_as_pool_capacity(height)
            # Recompute Box 0 height if metadata exists so long synopses never clip/overlap Box 1
            if self._as_slots and self._as_slots[0].get("box_idx") == -1:
                vw, _ = self._get_as_viewport_size()
                card_w = max(self._as_body_w + 48, vw - 24)
                self._as_current_card_w = card_w
                box0_h = self._recompute_as_box0_height(card_w)
                self._as_slot_heights[0] = box0_h
                y_off = 8
                for i, h in enumerate(self._as_slot_heights):
                    self._as_slot_offsets[i] = y_off
                    y_off += h + 8
                self._as_total_height = max(0, y_off)
            self._layout_as_visible_cards(viewport_w_override=width if width > 1 else None, viewport_h_override=height)
            sched = getattr(self, "_schedule_pixel_ruler_redraw", None)
            if callable(sched):
                sched()
            else:
                self._redraw_pixel_rulers()

    def _recompute_as_box0_height(self, card_w: int) -> int:
        """Measure Box 0 wrapped metadata/synopsis block height dynamically (single or Dual)."""
        if not self.current_doc or not self.current_doc.has_metadata():
            return 0
        meta = self.current_doc.get_metadata()
        summary = meta.get("summary", "") or ""
        f = self._get_dialogue_measure_font()
        line_h = max(16, int(f.metrics("linespace") or 18))
        d_sz = int(getattr(self, "dialogue_font_size", self.prefs.get("dialogue_font_size", 11)))
        meta_font_tuple = ("Segoe UI", max(8, d_sz - 2), "bold")
        try:
            meta_f = tkfont.Font(font=meta_font_tuple)
            meta_line_h = max(14, int(meta_f.metrics("linespace") or 16))
        except Exception:
            meta_f = f
            meta_line_h = line_h
        dual = getattr(self, "_dual_view_controller", None)
        dual_active = bool(dual is not None and bool(getattr(dual, "active", False)))
        avail_w = max(140, ((card_w - 64) // 2) - 24) if dual_active else max(160, card_w - 52)
        summaries = [summary]
        extra_meta_h = 0
        if dual_active and hasattr(dual, "_original_box0_metadata"):
            try:
                orig_meta = dual._original_box0_metadata()
                summaries.append(orig_meta.get("summary", "") or "")
            except Exception:
                orig_meta = meta
        else:
            orig_meta = meta
        est_lines = 0
        for s_txt in summaries:
            cur_lines = 0
            for raw_ln in (s_txt.split("\n") if s_txt else [""]):
                px = int(f.measure(raw_ln)) if raw_ln else 0
                cur_lines += max(1, math.ceil(max(1, px) / avail_w))
            est_lines = max(est_lines, cur_lines)
        box0 = getattr(self, "_as_box0_card", None)
        if box0 is not None and box0.winfo_exists():
            for txt_w in (
                getattr(box0, "txt_summary", None),
                getattr(box0, "txt_source_summary", None) if dual_active else None,
            ):
                if txt_w is not None and txt_w.winfo_exists():
                    try:
                        disp = txt_w.count("1.0", "end-1c", "displaylines")
                        if disp and disp[0] and txt_w.winfo_width() > 40:
                            est_lines = max(est_lines, int(disp[0]))
                    except Exception:
                        pass
            for lbl_w in (
                getattr(box0, "lbl_meta", None),
                getattr(box0, "lbl_src_meta", None) if dual_active else None,
            ):
                if lbl_w is not None and lbl_w.winfo_exists():
                    _sync_box0_meta_widget_height(lbl_w, font_tuple=meta_font_tuple, avail_w=avail_w)
                    try:
                        req_h = int(lbl_w.winfo_reqheight() or 0)
                        if req_h > 24:
                            extra_meta_h = max(extra_meta_h, req_h - 22)
                    except Exception:
                        pass
        for m_obj in ((meta, orig_meta) if dual_active else (meta,)):
            hdr_str = _format_box0_meta_header(m_obj.get("title", ""), m_obj.get("subtitle", ""))
            if hdr_str:
                px = int(meta_f.measure(hdr_str))
                est_meta_lines = max(1, math.ceil(max(1, px) / max(80, avail_w - 12)))
                if est_meta_lines > 1:
                    extra_meta_h = max(extra_meta_h, (est_meta_lines - 1) * meta_line_h)
        est_lines = max(2, est_lines)
        return 74 + (est_lines * line_h) + 22 + extra_meta_h

    def _rebuild_as_slots(self, card_w: int) -> None:
        """Build logical offsets and heights for Box 0 + N dialogue cards."""
        self._as_slots = []
        self._as_slot_offsets = []
        self._as_slot_heights = []
        y = 8
        if self.current_doc and self.current_doc.has_metadata():
            self._ensure_as_box0_card()
            self._bind_as_box0_card()
            b0_h = self._recompute_as_box0_height(card_w)
            self._as_slots.append({"box_idx": -1})
            self._as_slot_offsets.append(y)
            self._as_slot_heights.append(b0_h)
            y += b0_h + 8

        card_h = max(60, int(self._as_card_slot_h) - 8)
        if self.current_doc and self.current_doc.boxes:
            for i in range(len(self.current_doc.boxes)):
                self._as_slots.append({"box_idx": i})
                self._as_slot_offsets.append(y)
                self._as_slot_heights.append(card_h)
                y += card_h + 8
        self._as_total_height = max(0, y)

    def _ensure_as_box0_card(self) -> _AllScriptBox0Card:
        _legacy_box0_card_cls = resolve_legacy_symbol("_AllScriptBox0Card", _AllScriptBox0Card)
        if self._as_box0_card is None or not self._as_box0_card.winfo_exists():
            box0 = _legacy_box0_card_cls(self.cont_canvas, self)
            box0.win_id = self.cont_canvas.create_window(-2000, -2000, window=box0, anchor="nw", state="hidden")
            self._as_box0_card = box0
        return self._as_box0_card

    def _bind_as_box0_card(self) -> None:
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        if not self.current_doc or not self.current_doc.has_metadata():
            return
        box0 = self._ensure_as_box0_card()
        t = self.theme
        d_sz = int(getattr(self, "dialogue_font_size", self.prefs.get("dialogue_font_size", 11)))
        d_font_tuple = self._get_dialogue_font_tuple(d_sz)
        editor_fg = _ensure_wcag_fg(
            t["fg_text"], t["bg_editor"], "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=_legacy_best_contrast_fg
        )
        is_active = bool(getattr(self, "is_box0_active", False))
        is_selected = -1 in self._selected_boxes
        if getattr(box0, "var_selected", None) is not None:
            box0.var_selected.set(is_selected)
        pal = get_all_script_card_palette(t, is_active=is_active, is_selected=is_selected)
        hdr_bg = (
            pal["hdr_bg"]
            if (is_active or is_selected)
            else ("#dfd1f5" if self._is_light_theme() else "#2d1d29")
        )
        card_bg = pal["card_bg"]
        rail_bg = pal["rail_bg"]
        border_col = pal["border_col"]
        border_w = pal["border_w"]
        body_border = pal["body_border"]
        hdr_fg = _ensure_wcag_fg(
            t["fg_text"], hdr_bg, "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=_legacy_best_contrast_fg
        )
        rail_fallback = _legacy_best_contrast_fg(rail_bg, "#14141a", "#ffffff")
        sel_glyph_fg = _wcag_muted_fg(t["misora_pink"], rail_bg, rail_fallback, min_ratio=4.5)
        badge_fg = _wcag_muted_fg(t["misora_pink"], hdr_bg, hdr_fg, min_ratio=4.5)
        hl_fallback = _legacy_best_contrast_fg(t["highlight_bg"], "#14141a", "#ffffff")
        hl_fg = _wcag_muted_fg(t["misora_pink"], t["highlight_bg"], hl_fallback, min_ratio=4.5)

        box0.configure(bg=card_bg, highlightbackground=border_col, highlightcolor=border_col, highlightthickness=border_w)
        box0.left_rail.configure(bg=rail_bg)
        box0.content_col.configure(bg=card_bg)
        box0.hdr.configure(bg=hdr_bg)
        box0.sel_slot.configure(bg=rail_bg)
        ico_sel = load_pa01_icon(self, "box_sel_all" if is_selected else "box_sel_none", bg_hex=rail_bg, size=(14, 14))
        if ico_sel is not None:
            box0.lbl_sel.configure(text="", image=ico_sel, compound="none", bg=rail_bg)
            box0.lbl_sel._pa01_icon_ref = ico_sel
        else:
            box0.lbl_sel.configure(text="☑" if is_selected else "☐", image="", compound="none", bg=rail_bg, fg=sel_glyph_fg)
        set_tooltip_text(
            box0.lbl_sel,
            f"Select Meta (Dialogue Box #0) — {'Selected' if is_selected else 'Not selected'} ({len(self._selected_boxes)} selected)",
        )
        box0.lbl_lock_pad.configure(bg=rail_bg)
        box0.lbl_badge.configure(
            text="▶ #000" if is_active else "◆ #000",
            bg=hdr_bg,
            fg=badge_fg,
        )
        set_tooltip_text(box0.lbl_badge, "Meta (Dialogue Box #0) — Story metadata & synopsis (double-click to open)")
        box0.lbl_title_tag.configure(bg=hdr_bg, fg=hdr_fg)

        meta = self.current_doc.get_metadata()
        if hasattr(box0, "box0_split"):
            box0.box0_split.configure(bg=card_bg)
        if hasattr(box0, "tgt_col"):
            box0.tgt_col.configure(bg=card_bg)
        meta_font = ("Segoe UI", max(8, d_sz - 2), "bold")
        _set_box0_meta_header_widget(
            box0.lbl_meta,
            meta.get("title", ""),
            meta.get("subtitle", ""),
            t,
            meta_font,
        )
        from ui.theme_utils import get_text_selection_palette
        sel_pal = get_text_selection_palette(t)
        box0.txt_summary.configure(
            state="normal",
            font=d_font_tuple,
            bg=t["bg_editor"],
            fg=editor_fg,
            selectbackground=sel_pal["bg"],
            selectforeground=sel_pal["fg"],
            inactiveselectbackground=sel_pal["inactive_bg"],
            highlightbackground=body_border,
            highlightcolor=body_border,
        )
        self._configure_editor_rich_tags(box0.txt_summary, d_font_tuple[0], d_sz)
        box0.txt_summary.delete("1.0", tk.END)
        box0.txt_summary.insert("1.0", meta.get("summary", ""))
        box0.txt_summary.tag_remove("line_overflow", "1.0", tk.END)
        box0.txt_summary.tag_remove("line_overflow_tier2", "1.0", tk.END)
        box0.txt_summary.tag_remove("gutter_overflow", "1.0", tk.END)
        box0.txt_summary.config(state="disabled")
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None and bool(getattr(dual, "active", False)) and hasattr(dual, "populate_box0_card_source"):
            dual.populate_box0_card_source(box0)
        elif dual is not None and hasattr(dual, "_apply_box0_card_dual_layout"):
            dual._apply_box0_card_dual_layout(box0, False)
        else:
            card_w = int(getattr(self, "_as_current_card_w", 0) or 0)
            wrap_w = max(240, card_w - 52) if card_w > 120 else 560
            _sync_box0_meta_widget_height(box0.lbl_meta, font_tuple=meta_font, avail_w=wrap_w)

    def _apply_as_card_visual_state(self, card: _AllScriptPoolCard, is_active: bool) -> None:
        """Apply distinct 4-state Pointer-vs-Selected card styling in-place (U-04 / WISH-09 / T-10)."""
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        t = self.theme
        b_idx = card.bound_box_idx
        box_num = (b_idx + 1) if b_idx is not None else 0
        is_selected = (b_idx is not None) and (b_idx in self._selected_boxes)
        is_locked = (b_idx is not None) and self.is_box_locked(b_idx)

        pal = get_all_script_card_palette(t, is_active=is_active, is_selected=is_selected)
        hdr_bg = pal["hdr_bg"]
        card_bg = pal["card_bg"]
        rail_bg = pal["rail_bg"]
        border_col = pal["border_col"]
        border_w = pal["border_w"]
        body_border = pal["body_border"]
        hdr_fg = _ensure_wcag_fg(
            t["fg_text"], hdr_bg, "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=_legacy_best_contrast_fg
        )
        card_fg = _ensure_wcag_fg(
            t["fg_text"], card_bg, "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=_legacy_best_contrast_fg
        )
        rail_fallback = _legacy_best_contrast_fg(rail_bg, "#14141a", "#ffffff")
        sel_glyph_fg = _wcag_muted_fg(t["misora_pink"], rail_bg, rail_fallback, min_ratio=4.5)
        lock_glyph_fg = _wcag_muted_fg(t["accent_yellow"], rail_bg, rail_fallback, min_ratio=4.5)
        badge_fg = _wcag_muted_fg(t["misora_pink"], hdr_bg, hdr_fg, min_ratio=4.5)
        voice_fg = _wcag_muted_fg(t["accent_blue"], hdr_bg, hdr_fg, min_ratio=4.5)
        muted_speaker_fg = _wcag_muted_fg(t["fg_muted"], hdr_bg, hdr_fg, min_ratio=4.5)

        card.configure(bg=card_bg, highlightbackground=border_col, highlightcolor=border_col, highlightthickness=border_w)
        card.left_rail.configure(bg=rail_bg)
        card.content_col.configure(bg=card_bg)
        card.hdr.configure(bg=hdr_bg)
        card.sel_slot.configure(bg=rail_bg)
        card.lock_slot.configure(bg=rail_bg)
        card.dual_hdr.configure(bg=card_bg)
        card.lbl_dual_src_actor.configure(bg=card_bg, fg=card_fg)
        card.lbl_dual_tgt_actor.configure(bg=card_bg, fg=card_fg)
        if hasattr(card, "txt_body") and card.txt_body.winfo_exists():
            card.txt_body.configure(highlightbackground=body_border, highlightcolor=body_border)
        if hasattr(card, "txt_source") and card.txt_source.winfo_exists():
            card.txt_source.configure(highlightbackground=body_border, highlightcolor=body_border)

        if getattr(card, "var_selected", None) is not None:
            card.var_selected.set(is_selected)

        ico_sel = load_pa01_icon(self, "box_sel_all" if is_selected else "box_sel_none", bg_hex=rail_bg, size=(14, 14))
        if ico_sel is not None:
            card.lbl_sel.configure(text="", image=ico_sel, compound="none", bg=rail_bg)
            card.lbl_sel._pa01_icon_ref = ico_sel
        else:
            card.lbl_sel.configure(text="☑" if is_selected else "☐", image="", compound="none", bg=rail_bg, fg=sel_glyph_fg)

        ico_lock = load_pa01_icon(self, "lock_closed" if is_locked else "lock_open", bg_hex=rail_bg, size=(14, 14))
        lock_glyph = "🔒" if is_locked else "🔓"
        if ico_lock is not None:
            card.lbl_lock.configure(text=lock_glyph, image=ico_lock, compound="none", bg=rail_bg)
            card.lbl_lock._pa01_icon_ref = ico_lock
        else:
            card.lbl_lock.configure(text=lock_glyph, image="", compound="none", bg=rail_bg, fg=lock_glyph_fg)

        card.lbl_badge.configure(
            text=f"{'▶' if is_active else '◆'} #{box_num:03d}",
            bg=hdr_bg,
            fg=badge_fg,
        )
        is_spoken = False
        voice_cue = ""
        if b_idx is not None and self.current_doc and 0 <= b_idx < len(self.current_doc.boxes):
            box = self.current_doc.boxes[b_idx]
            is_spoken = bool(box.speaker) or getattr(self.current_doc, "doc_kind", "") == "lipsync_others"
            voice_cue = str(getattr(box, "voice_cue", "") or "")
        card.lbl_speaker.configure(bg=hdr_bg, fg=hdr_fg if is_spoken else muted_speaker_fg)
        if voice_cue:
            ico_voice = load_pa01_icon(self, "voice_cue", bg_hex=hdr_bg, size=(14, 14))
            if ico_voice is not None:
                card.lbl_voice.configure(text=f" {voice_cue}", image=ico_voice, compound="left", bg=hdr_bg, fg=voice_fg)
                card.lbl_voice._pa01_icon_ref = ico_voice
            else:
                card.lbl_voice.configure(text=f"🔊 {voice_cue}", image="", compound="none", bg=hdr_bg, fg=voice_fg)
        else:
            card.lbl_voice.configure(text="", image="", compound="none", bg=hdr_bg, fg=voice_fg)
            card.lbl_voice._pa01_icon_ref = None
        card.lbl_segs.configure(bg=hdr_bg, fg=badge_fg)
        card.body_wrap.configure(bg=card_bg)

    def _patch_as_card_header(self, card: _AllScriptPoolCard, box_idx: int) -> None:
        """Update header badges (select, lock, speaker, voice, segs) and recycled tooltips in-place."""
        if not self.current_doc or not (0 <= box_idx < len(self.current_doc.boxes)):
            return
        box = self.current_doc.boxes[box_idx]
        d_fam = getattr(self, "dialogue_font_family", self.prefs.get("dialogue_font_family", "Consolas"))
        d_sz = int(getattr(self, "dialogue_font_size", self.prefs.get("dialogue_font_size", 11)))
        is_selected = box_idx in self._selected_boxes
        is_locked = self.is_box_locked(box_idx)
        box_num = box_idx + 1

        if getattr(card, "var_selected", None) is not None:
            card.var_selected.set(is_selected)
        if getattr(self.current_doc, "doc_kind", "") == "lipsync_others":
            ls_tag = getattr(getattr(self.current_doc, "meta", None), "asset_name", "") or "lipsync"
            sp_label = f"[{ls_tag}]"
            sp_font = (d_fam, max(9, d_sz - 1), "bold")
        else:
            sp_label = box.speaker if box.speaker else "(Narration)"
            sp_font = (d_fam, max(9, d_sz - 1), "bold") if box.speaker else (d_fam, max(8, d_sz - 2), "italic")
        card.lbl_speaker.config(text=sp_label, font=sp_font)
        card.lbl_voice.config(font=("Segoe UI", max(7, d_sz - 3)))
        is_inserted = is_artificial_box(self.current_doc, box_idx)
        card.lbl_segs.config(
            text="[Inserted]" if is_inserted else (f"[{len(box.segs)} segs]" if len(box.segs) > 1 else ""),
            font=("Segoe UI", max(7, d_sz - 3), "bold"),
        )
        set_tooltip_text(
            card.lbl_badge,
            f"Dialogue Box #{box_num} — Click to focus, double-click to edit in Dialogue view",
        )
        set_tooltip_text(
            card.lbl_sel,
            f"Select Dialogue Box #{box_num} — {'Selected' if is_selected else 'Not selected'} ({len(self._selected_boxes)} selected)",
        )
        set_tooltip_text(
            card.lbl_lock,
            f"Translation Lock — Dialogue Box #{box_num} is {'locked' if is_locked else 'unlocked'}",
        )
        is_active = (not getattr(self, "is_box0_active", False)) and (self.current_box_idx == box_idx)
        self._apply_as_card_visual_state(card, is_active)

    def _populate_as_card_body(self, card: _AllScriptPoolCard, box_idx: int) -> None:
        """Write read-only 54d x 3 dialogue body with zero red overflow markers."""
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        _legacy_ngui_tag_re = resolve_legacy_symbol("NGUI_TAG_RE", NGUI_TAG_RE)
        if not self.current_doc or not (0 <= box_idx < len(self.current_doc.boxes)):
            return
        box = self.current_doc.boxes[box_idx]
        t = self.theme
        d_fam = getattr(self, "dialogue_font_family", self.prefs.get("dialogue_font_family", "Consolas"))
        d_sz = int(getattr(self, "dialogue_font_size", self.prefs.get("dialogue_font_size", 11)))
        d_font_tuple = self._get_dialogue_font_tuple(d_sz)
        editor_fg = _ensure_wcag_fg(
            t["fg_text"], t["bg_editor"], "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=_legacy_best_contrast_fg
        )
        hl_fallback = _legacy_best_contrast_fg(t["highlight_bg"], "#14141a", "#ffffff")
        hl_fg = _wcag_muted_fg(t["misora_pink"], t["highlight_bg"], hl_fallback, min_ratio=4.5)

        from ui.theme_utils import get_text_selection_palette
        sel_pal = get_text_selection_palette(t)
        card.body_wrap.configure(width=self._as_body_w, height=self._as_body_h)
        txt = card.txt_body
        txt.config(
            state="normal",
            height=3,
            wrap="none",
            font=d_font_tuple,
            bg=t["bg_editor"],
            fg=editor_fg,
            selectbackground=sel_pal["bg"],
            selectforeground=sel_pal["fg"],
            inactiveselectbackground=sel_pal["inactive_bg"],
        )
        self._configure_editor_rich_tags(txt, d_fam, d_sz)
        txt.delete("1.0", tk.END)
        body_text = box.clean_text
        txt.insert("1.0", body_text)
        txt.tag_remove("line_overflow", "1.0", tk.END)
        txt.tag_remove("line_overflow_tier2", "1.0", tk.END)
        txt.tag_remove("gutter_overflow", "1.0", tk.END)
        txt.tag_remove("search_hit", "1.0", tk.END)
        for m in _legacy_ngui_tag_re.finditer(body_text):
            txt.tag_add("ngui_tag", f"1.0 + {m.start()}c", f"1.0 + {m.end()}c")

        # Highlight active search hits if present
        if (
            getattr(self, "_search_highlights_active", True)
            and self.active_search_options
            and self.active_search_options.query.strip()
        ):
            try:
                matcher = self.search_engine._compile_matcher(self.active_search_options)
                for s, e, _ in matcher(body_text):
                    if e > s:
                        txt.tag_add("search_hit", f"1.0 + {s}c", f"1.0 + {e}c")
            except Exception:
                pass
        try:
            txt.tag_raise("sel")
        except Exception:
            pass
        txt.config(state="disabled")

    def _bind_as_pool_card(self, card: _AllScriptPoolCard, box_idx: int) -> None:
        """Atomically rebind pooled card to `box_idx`, updating identity and resetting internal scroll."""
        _legacy_get_box_uid = resolve_legacy_callable("_get_box_uid", _fallback_get_box_uid)
        if not self.current_doc or not (0 <= box_idx < len(self.current_doc.boxes)):
            return
        box = self.current_doc.boxes[box_idx]
        new_uid = _legacy_get_box_uid(box)
        prev_idx = card.bound_box_idx
        prev_uid = card.bound_box_uid

        card.bound_box_idx = box_idx
        card.bound_box_uid = new_uid
        self._populate_as_card_body(card, box_idx)
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None and hasattr(card, "txt_source"):
            dual.populate_pool_card_source(card, box_idx)
        self._patch_as_card_header(card, box_idx)

        if prev_idx != box_idx or prev_uid != new_uid:
            try:
                card.txt_body.yview_moveto(0.0)
                card.txt_body.xview_moveto(0.0)
            except Exception:
                pass

    def _patch_as_visible_card_body(self, box_idx: int) -> None:
        """Live-sync ONLY the active visible card in-place during Quick Edit typing."""
        card = self._as_visible_cards.get(box_idx)
        if card is None or not card.winfo_exists() or card.bound_box_idx != box_idx:
            return
        self._populate_as_card_body(card, box_idx)
        self._patch_as_card_header(card, box_idx)

    def _patch_as_visible_card_header(self, box_idx: int) -> None:
        """Live-sync ONLY the header of a visible pooled card in-place."""
        card = self._as_visible_cards.get(box_idx)
        if card is None or not card.winfo_exists() or card.bound_box_idx != box_idx:
            return
        self._patch_as_card_header(card, box_idx)

    def _refresh_as_visible_selection_slots(self) -> None:
        """Update Select Box slots on all visible pooled cards and Box 0 in-place."""
        if self._as_box0_card is not None and self._as_box0_card.winfo_exists() and self.current_doc and self.current_doc.has_metadata():
            self._bind_as_box0_card()
        for b_idx, card in list(self._as_visible_cards.items()):
            if card.winfo_exists() and card.bound_box_idx == b_idx:
                self._patch_as_card_header(card, b_idx)

    def _sync_as_active_highlight(self, force_box0: bool = False) -> None:
        """Enforce the single-active-card visual invariant across all visible All Script cards (MAP-040/041)."""
        is_box0 = bool(getattr(self, "is_box0_active", False))
        cur_idx = getattr(self, "current_box_idx", 0)
        target_idx: int = -1 if is_box0 else cur_idx

        box0 = getattr(self, "_as_box0_card", None)
        if box0 is not None and box0.winfo_exists() and self.current_doc and self.current_doc.has_metadata():
            if force_box0 or is_box0 or self._as_highlighted_idx in (None, -1):
                self._bind_as_box0_card()

        vis_cards = getattr(self, "_as_visible_cards", {})
        for b_idx, card in list(vis_cards.items()):
            if card is not None and card.winfo_exists() and card.bound_box_idx == b_idx:
                is_active = (not is_box0) and (b_idx == cur_idx)
                self._apply_as_card_visual_state(card, is_active)

        self._as_highlighted_idx = target_idx

    def _set_as_active_card(self, old_idx: Optional[int], new_idx: int) -> None:
        """Update active box highlight in-place across visible cards via single data-driven sweep (MAP-040)."""
        self._sync_as_active_highlight(force_box0=(old_idx == -1 or new_idx == -1))

    def _update_as_scrollbar_thumb(self, viewport_h: int) -> None:
        if not hasattr(self, "cont_scroll_y") or not self.cont_scroll_y.winfo_exists():
            return
        total = max(1, int(self._as_total_height))
        if total <= viewport_h:
            self.cont_scroll_y.set(0.0, 1.0)
        else:
            first = max(0.0, min(1.0, self._as_scroll_y / total))
            last = max(first, min(1.0, (self._as_scroll_y + viewport_h) / total))
            self.cont_scroll_y.set(first, last)

    def _layout_as_visible_cards(
        self,
        viewport_w_override: Optional[int] = None,
        viewport_h_override: Optional[int] = None,
        force_rebind: bool = False,
    ) -> None:
        """Recycle pool cards onto visible logical slots based on `_as_scroll_y`."""
        _legacy_get_box_uid = resolve_legacy_callable("_get_box_uid", _fallback_get_box_uid)
        if not hasattr(self, "cont_canvas") or not self.cont_canvas.winfo_exists():
            return
        if not self.current_doc or not self._as_slots:
            self._as_visible_cards.clear()
            self._as_highlighted_idx = None
            for card in self._as_card_pool:
                card.bound_box_idx = None
                card.bound_box_uid = None
                if card.win_id is not None:
                    self.cont_canvas.itemconfigure(card.win_id, state="hidden")
            if self._as_box0_card is not None and self._as_box0_card.win_id is not None:
                self.cont_canvas.itemconfigure(self._as_box0_card.win_id, state="hidden")
            self._update_as_scrollbar_thumb(viewport_h_override or 520)
            return

        vw, vh = self._get_as_viewport_size()
        if viewport_w_override is not None and viewport_w_override > 1:
            vw = viewport_w_override
        if viewport_h_override is not None and viewport_h_override > 1:
            vh = viewport_h_override

        max_scroll = max(0.0, float(self._as_total_height - vh))
        self._as_scroll_y = max(0.0, min(self._as_scroll_y, max_scroll))
        self._update_as_scrollbar_thumb(vh)

        card_w = max(self._as_body_w + 48, vw - 24)
        self._as_current_card_w = card_w
        pad_x = 12
        top_edge = self._as_scroll_y - 40
        bot_edge = self._as_scroll_y + vh + 40

        # Box 0 slot if present at slot 0
        dlg_start_slot = 0
        if self._as_slots[0].get("box_idx") == -1:
            dlg_start_slot = 1
            b0_top = self._as_slot_offsets[0]
            b0_h = self._as_slot_heights[0]
            box0 = self._ensure_as_box0_card()
            was_box0 = (self._as_highlighted_idx == -1)
            is_box0_now = bool(getattr(self, "is_box0_active", False))
            if force_rebind or (is_box0_now != was_box0) or self._as_highlighted_idx is None:
                self._bind_as_box0_card()
            else:
                dual = getattr(self, "_dual_view_controller", None)
                if dual is not None and hasattr(dual, "_apply_box0_card_dual_layout"):
                    dual._apply_box0_card_dual_layout(box0, bool(getattr(dual, "active", False)))
            if b0_top + b0_h >= top_edge and b0_top <= bot_edge:
                self.cont_canvas.coords(box0.win_id, pad_x, int(round(b0_top - self._as_scroll_y)))
                self.cont_canvas.itemconfigure(box0.win_id, state="normal", width=card_w, height=b0_h)
            else:
                self.cont_canvas.itemconfigure(box0.win_id, state="hidden")
        elif self._as_box0_card is not None and self._as_box0_card.win_id is not None:
            self.cont_canvas.itemconfigure(self._as_box0_card.win_id, state="hidden")

        # Determine visible dialogue slot range using binary search on offsets
        import bisect
        desired_slots: List[int] = []
        if dlg_start_slot < len(self._as_slots):
            first = max(dlg_start_slot, bisect.bisect_right(
                self._as_slot_offsets, top_edge, lo=dlg_start_slot) - 1)
            for s_idx in range(first, len(self._as_slot_offsets)):
                s_top = self._as_slot_offsets[s_idx]
                s_h = self._as_slot_heights[s_idx]
                if s_top > bot_edge:
                    break
                if s_top + s_h >= top_edge:
                    desired_slots.append(s_idx)

        # Cap to pool size (if viewport is huge, ensure pool covers desired_slots)
        if len(desired_slots) > len(self._as_card_pool):
            self._ensure_as_pool_capacity(vh + len(desired_slots) * 20)

        desired_by_box = {self._as_slots[s]["box_idx"]: s for s in desired_slots}
        reused_cards: Dict[int, _AllScriptPoolCard] = {}
        free_cards: List[_AllScriptPoolCard] = []

        for card in self._as_card_pool:
            b_idx = card.bound_box_idx
            if b_idx is not None and b_idx in desired_by_box:
                reused_cards[b_idx] = card
            else:
                card.bound_box_idx = None
                card.bound_box_uid = None
                free_cards.append(card)

        new_visible: Dict[int, _AllScriptPoolCard] = {}
        for s_idx in desired_slots:
            b_idx = self._as_slots[s_idx]["box_idx"]
            s_top = self._as_slot_offsets[s_idx]
            s_h = self._as_slot_heights[s_idx]
            card = reused_cards.get(b_idx)
            if card is None:
                if not free_cards:
                    continue
                card = free_cards.pop()
                self._bind_as_pool_card(card, b_idx)
            elif force_rebind or card.bound_box_uid != _legacy_get_box_uid(self.current_doc.boxes[b_idx]):
                self._bind_as_pool_card(card, b_idx)
            else:
                is_active = (not getattr(self, "is_box0_active", False)) and (b_idx == self.current_box_idx)
                self._apply_as_card_visual_state(card, is_active)
            new_visible[b_idx] = card
            dual = getattr(self, "_dual_view_controller", None)
            if dual is not None and getattr(dual, "active", False) and hasattr(dual, "_apply_pool_card_dual_layout"):
                dual._apply_pool_card_dual_layout(card, True)
            self.cont_canvas.coords(card.win_id, pad_x, int(round(s_top - self._as_scroll_y)))
            self.cont_canvas.itemconfigure(card.win_id, state="normal", width=card_w, height=s_h)

        for card in free_cards:
            card.bound_box_idx = None
            card.bound_box_uid = None
            if card.win_id is not None:
                self.cont_canvas.itemconfigure(card.win_id, state="hidden")

        self._as_visible_cards = new_visible
        self._as_highlighted_idx = -1 if getattr(self, "is_box0_active", False) else self.current_box_idx
        sched = getattr(self, "_schedule_pixel_ruler_redraw", None)
        if callable(sched):
            sched()

    def _on_as_scrollbar(self, *args: Any) -> None:
        """Scrollbar command driving virtualized All Script scroll offset."""
        if not args:
            return
        _vw, vh = self._get_as_viewport_size()
        max_scroll = max(0.0, float(self._as_total_height - vh))
        op = args[0]
        if op == "moveto" and len(args) >= 2:
            frac = float(args[1])
            if frac >= 0.999 and max_scroll > 0:
                self._as_scroll_y = max_scroll
            else:
                self._as_scroll_y = max(0.0, min(max_scroll, frac * max(1, self._as_total_height)))
        elif op == "scroll" and len(args) >= 3:
            count = int(float(args[1]))
            what = args[2]
            step = (vh * 0.85) if what == "pages" else 48.0
            self._as_scroll_y = max(0.0, min(max_scroll, self._as_scroll_y + count * step))
        self._layout_as_visible_cards()

    def _on_as_mousewheel(self, event: tk.Event) -> str:
        """Outer All Script list mousewheel (routes Shift+Wheel over card body internally per Guardrail #1)."""
        if bool(getattr(event, "state", 0) & 0x0001):
            w = getattr(event, "widget", None)
            card = getattr(w, "_as_pool_card", None) if w is not None else None
            if card is not None:
                return self._on_as_card_shift_mousewheel(event, card)
        delta = getattr(event, "delta", 0)
        if delta:
            step = -int(delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1)
            _vw, vh = self._get_as_viewport_size()
            max_scroll = max(0.0, float(self._as_total_height - vh))
            self._as_scroll_y = max(0.0, min(max_scroll, self._as_scroll_y + step * 48.0))
            self._layout_as_visible_cards()
        return "break"

    def _on_as_card_shift_mousewheel(self, event: tk.Event, card: _AllScriptPoolCard) -> str:
        """Scroll a card's internal text vertically on Shift+MouseWheel without moving outer list."""
        delta = getattr(event, "delta", 0)
        if delta and card.txt_body.winfo_exists():
            step = -int(delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1)
            card.txt_body.yview_scroll(step, "units")
        return "break"

    def _on_as_card_key_scroll(self, card: _AllScriptPoolCard, direction: str) -> str:
        """Focused card body <Up>/<Down>/<Prior>/<Next> scrolls internally when >3 lines (Guardrail #1); Shift+Up/Down selects ranges (WISH-09)."""
        if direction == "shift_up":
            if hasattr(self, "_on_as_shift_arrow"):
                return self._on_as_shift_arrow(-1)
            return "break"
        if direction == "shift_down":
            if hasattr(self, "_on_as_shift_arrow"):
                return self._on_as_shift_arrow(1)
            return "break"
        if not card.txt_body.winfo_exists():
            return "break"
        try:
            line_cnt = int(card.txt_body.index("end-1c").split(".")[0])
        except Exception:
            line_cnt = 1
        if line_cnt > 3:
            if direction == "up":
                card.txt_body.yview_scroll(-1, "units")
            elif direction == "down":
                card.txt_body.yview_scroll(1, "units")
            elif direction == "prior":
                card.txt_body.yview_scroll(-3, "units")
            elif direction == "next":
                card.txt_body.yview_scroll(3, "units")
            return "break"
        if direction == "up":
            self.on_prev_box()
        elif direction == "down":
            self.on_next_box()
        return "break"

    def _on_as_card_sel_click(self, card: _AllScriptPoolCard, event: Optional[tk.Event] = None) -> str:
        box_idx = card.bound_box_idx
        if box_idx is None:
            return "break"
        if event is not None and bool(getattr(event, "state", 0) & 0x0001) and hasattr(self, "_as_apply_shift_range"):
            self._as_apply_shift_range(box_idx, move_pointer=False)
            return "break"
        if box_idx in self._selected_boxes:
            self._selected_boxes.discard(box_idx)
            selected = False
        else:
            self._selected_boxes.add(box_idx)
            selected = True
        self._as_selection_anchor = box_idx
        self._as_shift_range = None
        self._as_shift_cursor = None
        # The cards are always interactive; this compatibility state reflects whether
        # there is an active selection and controls only the Row-3 All/None actions.
        self.var_select_box_mode.set(bool(self._selected_boxes))
        self._patch_as_card_header(card, box_idx)
        self._update_dialogue_select_box_ui()
        self._update_select_all_boxes_ui()
        self.show_toast(
            f"Dialogue Box #{box_idx + 1} {'selected' if selected else 'deselected'} "
            f"({len(self._selected_boxes)} selected)"
        )
        return "break"

    def _on_as_card_lock_click(self, card: _AllScriptPoolCard) -> str:
        box_idx = card.bound_box_idx
        if box_idx is None:
            return "break"
        self._flush_quick_edit_session()
        self._on_toggle_card_lock(box_idx)
        return "break"

    def _on_as_box0_sel_click(self, event: Optional[tk.Event] = None) -> str:
        if event is not None and bool(getattr(event, "state", 0) & 0x0001) and hasattr(self, "_as_apply_shift_range"):
            self._as_apply_shift_range(-1, move_pointer=False)
            return "break"
        if -1 in self._selected_boxes:
            self._selected_boxes.discard(-1)
            selected = False
        else:
            self._selected_boxes.add(-1)
            selected = True
        self._as_selection_anchor = -1
        self._as_shift_range = None
        self._as_shift_cursor = None
        self.var_select_box_mode.set(bool(self._selected_boxes))
        self._refresh_as_visible_selection_slots()
        self._update_dialogue_select_box_ui()
        self._update_select_all_boxes_ui()
        self.show_toast(
            f"Meta (Dialogue Box #0) {'selected' if selected else 'deselected'} "
            f"({len(self._selected_boxes)} selected)"
        )
        return "break"

    def _on_as_box0_click(self, event: Optional[tk.Event] = None) -> None:
        if not self.current_doc or not self.current_doc.has_metadata():
            return
        if event is not None and bool(getattr(event, "state", 0) & 0x0001) and hasattr(self, "_as_apply_shift_range"):
            self._flush_quick_edit_session()
            self._as_apply_shift_range(-1, move_pointer=True)
            return
        self._flush_quick_edit_session()
        old_idx = -1 if getattr(self, "is_box0_active", False) else self.current_box_idx
        self.is_box0_active = True
        self._as_selection_anchor = -1
        self._as_shift_range = None
        self._as_shift_cursor = None
        for _c in getattr(self, "_as_visible_cards", {}).values():
            for _tw in (getattr(_c, "txt_body", None), getattr(_c, "txt_source", None)):
                if _tw is not None:
                    try:
                        if _tw.winfo_exists():
                            _tw.tag_remove("sel", "1.0", tk.END)
                    except Exception:
                        pass
        self._set_as_active_card(old_idx, -1)
        self._sync_header_controls_for_card(-1)
        self._update_raw_view()
        self._update_char_overflow_indicator()
        self._refresh_quick_edit_pane()
        self._refresh_mtl_drawer_box()

    def _on_as_box0_double_click(self) -> None:
        if not self.current_doc or not self.current_doc.has_metadata():
            return
        self._flush_quick_edit_session()
        self.is_box0_active = True
        self.var_continuous_view.set(False)
        self._on_toggle_continuous_view()

    def _on_as_card_click(self, card: _AllScriptPoolCard, event: Optional[tk.Event] = None) -> None:
        box_idx = card.bound_box_idx
        if box_idx is None or not self.current_doc or not (0 <= box_idx < len(self.current_doc.boxes)):
            return
        if event is not None and bool(getattr(event, "state", 0) & 0x0001) and hasattr(self, "_as_apply_shift_range"):
            self._flush_quick_edit_session()
            self._as_apply_shift_range(box_idx, move_pointer=True)
            return
        self._flush_quick_edit_session()
        old_idx = -1 if getattr(self, "is_box0_active", False) else self.current_box_idx
        self.is_box0_active = False
        self.current_box_idx = box_idx
        self._as_selection_anchor = box_idx
        self._as_shift_range = None
        self._as_shift_cursor = None
        self._clear_other_card_selections(box_idx)
        self._set_as_active_card(old_idx, box_idx)
        self._sync_header_controls_for_card(box_idx)
        self._update_raw_view()
        self._update_char_overflow_indicator(self.current_doc.boxes[box_idx].clean_text)
        self._refresh_quick_edit_pane()
        self._refresh_mtl_drawer_box()

    def _on_as_card_double_click(self, card: _AllScriptPoolCard) -> None:
        box_idx = card.bound_box_idx
        if box_idx is None or not self.current_doc or not (0 <= box_idx < len(self.current_doc.boxes)):
            return
        self._flush_quick_edit_session()
        self.is_box0_active = False
        self.current_box_idx = box_idx
        self.var_continuous_view.set(False)
        self._on_toggle_continuous_view()

    def _render_continuous_view(self) -> None:
        """Render All Script via Virtualized Read-Only Card Pool or plain-text fallback (S10)."""
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        prev_sup = getattr(self, "_suppress_continuous_events", False)
        self._suppress_continuous_events = True
        t = self.theme
        d_fam = getattr(self, "dialogue_font_family", self.prefs.get("dialogue_font_family", "Consolas"))
        d_sz = int(getattr(self, "dialogue_font_size", self.prefs.get("dialogue_font_size", 11)))
        editor_fg = _ensure_wcag_fg(
            t["fg_text"], t["bg_editor"], "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=_legacy_best_contrast_fg
        )

        try:
            self._as_highlighted_idx = None
            self._card_widgets.clear()
            self._all_script_block_ranges.clear()
            self._all_script_line_to_box.clear()
            self._all_script_sel_ranges.clear()
            self._all_script_lock_ranges.clear()
            self._all_script_body_starts.clear()
            self._all_script_render_images.clear()
            if not hasattr(self, "_all_script_body_ends"):
                self._all_script_body_ends: Dict[int, str] = {}
            self._all_script_body_ends.clear()

            # Plain text file fallback: editable txt_continuous
            if not self.is_bundle_file and not self.current_doc:
                if hasattr(self, "txt_all_script") and self._is_widget_packed(self.txt_all_script):
                    self.txt_all_script.pack_forget()
                if hasattr(self, "cont_canvas") and self._is_widget_packed(self.cont_canvas):
                    self.cont_canvas.pack_forget()
                if hasattr(self, "cont_scroll_y"):
                    self.cont_scroll_y.config(command=self._on_continuous_vscroll)
                    if not self._is_widget_packed(self.cont_scroll_y):
                        self.cont_scroll_y.pack(side="right", fill="y")
                if hasattr(self, "txt_continuous") and not self._is_widget_packed(self.txt_continuous):
                    self.txt_continuous.pack(side="left", fill="both", expand=True)
                self.txt_continuous.config(state="normal", fg=editor_fg)
                self.txt_continuous.delete("1.0", tk.END)
                self.txt_continuous.insert("1.0", self._plain_text_content)
                self._highlight_ngui_tags_for_widget(self.txt_continuous)
                return

            # Multi-Box Story Documents: Virtualized Read-Only Card Pool on cont_canvas
            if hasattr(self, "txt_continuous") and self._is_widget_packed(self.txt_continuous):
                self.txt_continuous.pack_forget()
            if hasattr(self, "gutter_cont") and self._is_widget_packed(self.gutter_cont):
                self.gutter_cont.pack_forget()
            if hasattr(self, "txt_all_script") and self._is_widget_packed(self.txt_all_script):
                self.txt_all_script.pack_forget()
            if hasattr(self, "cont_stream_frame"):
                for child in self.cont_stream_frame.winfo_children():
                    child.destroy()

            canvas = getattr(self, "cont_canvas", None)
            if canvas is None or not canvas.winfo_exists():
                return

            canvas.configure(bg=t["bg_panel"])
            if hasattr(self, "cont_scroll_y"):
                self.cont_scroll_y.config(command=self._on_as_scrollbar)
                if not self._is_widget_packed(self.cont_scroll_y):
                    self.cont_scroll_y.pack(side="right", fill="y")
            if not self._is_widget_packed(canvas):
                canvas.pack(side="left", fill="both", expand=True)

            if not self.current_doc or (not self.current_doc.boxes and not self.current_doc.has_metadata()):
                self._as_slots = []
                self._as_slot_offsets = []
                self._as_slot_heights = []
                self._as_total_height = 0
                self._as_scroll_y = 0.0
                self._layout_as_visible_cards()
                return

            self._compute_as_card_metrics()
            vw, vh = self._get_as_viewport_size()
            self._ensure_as_pool_capacity(vh)
            card_w = max(self._as_body_w + 48, vw - 24)
            self._as_current_card_w = card_w
            self._rebuild_as_slots(card_w)
            self._layout_as_visible_cards(viewport_w_override=vw, viewport_h_override=vh, force_rebind=True)
            sched = getattr(self, "_schedule_pixel_ruler_redraw", None)
            if callable(sched):
                sched()
            else:
                self._redraw_pixel_rulers()
        finally:
            self._suppress_continuous_events = prev_sup

    def _clear_other_card_selections(self, active):
        cards = dict(getattr(self, "_as_visible_cards", {}))
        cards[-1] = getattr(self, "_as_box0_card", None)
        for index, card in cards.items():
            if index == active:
                continue
            for name in ("txt_body", "txt_source", "txt_summary", "txt_source_summary"):
                widget = getattr(card, name, None)
                try:
                    if widget is not None and widget.winfo_exists():
                        widget.tag_remove("sel", "1.0", tk.END)
                except tk.TclError:
                    pass

    def _focus_continuous_box(
        self,
        box_idx: int,
        move_cursor: bool = True,
        char_offset: int = 0,
        explicit_span: Optional[Tuple[int, int]] = None
    ) -> None:
        """Scroll virtualized All Script to `box_idx`, highlight in-place, and sync metadata (Guardrail #3)."""
        if not self.current_doc:
            return

        total = len(self.current_doc.boxes) if self.current_doc.boxes else 0
        old_idx = -1 if getattr(self, "is_box0_active", False) else self.current_box_idx
        if box_idx == -1:
            self.is_box0_active = True
            target_idx = -1
        else:
            self.is_box0_active = False
            self.current_box_idx = max(0, min(box_idx, total - 1)) if total > 0 else 0
            target_idx = self.current_box_idx
        self._clear_other_card_selections(target_idx)
        # Scroll virtualized list to bring target slot into view
        as_slots = getattr(self, "_as_slots", ())
        as_offsets = getattr(self, "_as_slot_offsets", ())
        as_heights = getattr(self, "_as_slot_heights", ())
        slot_pos = next((si for si, sl in enumerate(as_slots) if sl.get("box_idx") == target_idx), None)
        if slot_pos is not None and slot_pos < len(as_offsets):
            s_top = as_offsets[slot_pos]
            s_h = as_heights[slot_pos]
            _vw, vh = self._get_as_viewport_size()
            total_h = getattr(self, "_as_total_height", 0)
            cur_y = float(getattr(self, "_as_scroll_y", 0.0))
            max_scroll = max(0.0, float(total_h - vh))
            if s_top < cur_y:
                self._as_scroll_y = max(0.0, float(s_top - 8))
            elif s_top + s_h > cur_y + vh:
                self._as_scroll_y = max(0.0, min(max_scroll, float(s_top + s_h - vh + 8)))
            self._layout_as_visible_cards()

        self._set_as_active_card(old_idx, target_idx)
        self._sync_header_controls_for_card(target_idx)
        self._update_raw_view()
        if target_idx >= 0 and 0 <= target_idx < total and hasattr(self, "_update_char_overflow_indicator"):
            self._update_char_overflow_indicator(self.current_doc.boxes[target_idx].clean_text)
        elif hasattr(self, "_update_char_overflow_indicator"):
            self._update_char_overflow_indicator()
        if hasattr(self, "_refresh_quick_edit_pane"):
            self._refresh_quick_edit_pane()
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None:
            dual.refresh_source()

        if explicit_span is not None and target_idx >= 0:
            card = getattr(self, "_as_visible_cards", {}).get(target_idx)
            if card is not None and card.txt_body.winfo_exists():
                s, e = explicit_span
                if e > s:
                    try:
                        card.txt_body.tag_remove("search_hit", "1.0", tk.END)
                        card.txt_body.tag_add("search_hit", f"1.0 + {s}c", f"1.0 + {e}c")
                        card.txt_body.tag_raise("sel")
                        card.txt_body.see(f"1.0 + {s}c")
                    except Exception:
                        pass

    def _find_continuous_box_at_index(self, tk_index: str) -> Optional[int]:
        """Return active box index (compatibility shim)."""
        if getattr(self, "is_box0_active", False):
            return -1
        return self.current_box_idx

    def _nearest_continuous_box_to_index(self, tk_index: str) -> int:
        """Return active box index (compatibility shim)."""
        return self.current_box_idx

    def _on_continuous_cursor_moved(self, event: Optional[tk.Event] = None) -> None:
        pass

    def _on_continuous_key_guard(self, event: tk.Event) -> Optional[str]:
        return None

    def _on_continuous_copy(self, _event: Optional[tk.Event] = None) -> Optional[str]:
        return None

    def _on_continuous_paste_guard(self, _event: tk.Event) -> Optional[str]:
        return None

    def _on_continuous_cut_guard(self, _event: tk.Event) -> Optional[str]:
        return None

    def _on_continuous_key_release(self, _event: tk.Event) -> None:
        self._flush_continuous_card_edits()

    def _sync_continuous_box_from_widget(self) -> None:
        self._flush_continuous_card_edits()

    def _highlight_continuous_matches(self) -> None:
        """Refresh search highlights on visible pooled All Script cards."""
        if not getattr(self, "_search_highlights_active", True):
            cont = getattr(self, "txt_continuous", None)
            if cont is not None and cont.winfo_exists():
                cont.tag_remove("search_hit", "1.0", tk.END)
            for card in list(getattr(self, "_as_visible_cards", {}).values()):
                if card.winfo_exists() and hasattr(card, "txt_body") and card.txt_body.winfo_exists():
                    card.txt_body.tag_remove("search_hit", "1.0", tk.END)
            return
        if not self.current_doc:
            return
        for b_idx, card in list(self._as_visible_cards.items()):
            if card.winfo_exists() and card.bound_box_idx == b_idx:
                self._populate_as_card_body(card, b_idx)
