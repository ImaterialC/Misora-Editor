from __future__ import annotations

import math
import tkinter as tk
from typing import Any, Dict, List, Optional, Tuple

from core.ngui_tags import NGUI_TAG_RE
from ui.legacy_seam import resolve_legacy_callable, resolve_legacy_symbol
from ui.pa01_layout import set_tooltip_text, sync_pa01_box_select_toggle, sync_select_box_placement
from ui.theme_utils import best_contrast_fg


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


class _AllScriptPoolCard(tk.Frame):
    """Reusable read-only virtualized All Script dialogue card widget (S10)."""

    def __init__(self, master: tk.Misc, app: "MisoraApp") -> None:
        super().__init__(master, bd=0, highlightthickness=1, takefocus=0)
        self.app = app
        self.bound_box_idx: Optional[int] = None
        self.bound_box_uid: Optional[int] = None
        self.win_id: Optional[int] = None

        self.hdr = tk.Frame(self, padx=8, pady=4)
        self.hdr.pack(fill="x")

        self.sel_slot = tk.Frame(self.hdr, width=30, height=20)
        self.sel_slot.pack_propagate(False)
        self.sel_slot.pack(side="left", padx=(0, 4))
        self.lbl_sel = tk.Label(
            self.sel_slot, text="    ", font=("Consolas", 9, "bold"), anchor="w", cursor="hand2"
        )
        self.lbl_sel.pack(fill="both", expand=True)

        self.lbl_lock = tk.Label(
            self.hdr, text="🔓", font=("Segoe UI", 9), width=3, anchor="center", cursor="hand2"
        )
        self.lbl_lock.pack(side="left", padx=(0, 4))

        self.lbl_badge = tk.Label(
            self.hdr, text="◆ [BOX #001]", font=("Consolas", 9, "bold"), anchor="w"
        )
        self.lbl_badge.pack(side="left", padx=(0, 6))

        self.lbl_speaker = tk.Label(self.hdr, text="", anchor="w")
        self.lbl_speaker.pack(side="left", padx=(0, 6))

        self.lbl_voice = tk.Label(self.hdr, text="", anchor="w")
        self.lbl_voice.pack(side="left", padx=(0, 6))

        self.lbl_segs = tk.Label(self.hdr, text="", anchor="w")
        self.lbl_segs.pack(side="left")

        self.body_wrap = tk.Frame(self, padx=0, pady=0, bd=0, highlightthickness=0)
        self.body_wrap.pack_propagate(False)
        self.body_wrap.pack(anchor="w", padx=12, pady=(0, 6))

        self.txt_source = tk.Text(
            self.body_wrap,
            width=1,
            height=3,
            wrap="none",
            undo=False,
            state="disabled",
            cursor="arrow",
            bd=1,
            relief="solid",
            highlightthickness=0,
            padx=8,
            pady=4,
            takefocus=1,
            exportselection=False,
        )
        self.txt_source.pack_forget()
        self.txt_source._as_pool_card = self  # type: ignore[attr-defined]
        self.txt_source.bind(
            "<Button-1>",
            lambda _e, c=self: (c.txt_source.focus_set(), self.app._on_as_card_click(c))[1],
        )
        self.txt_source.bind(
            "<Double-Button-1>",
            lambda _e, c=self: (self.app._on_as_card_double_click(c), "break")[1],
        )
        self.txt_source.bind("<Shift-MouseWheel>", lambda e, c=self: self.app._on_as_card_shift_mousewheel(e, c))
        self.txt_source.bind("<Up>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "up"))
        self.txt_source.bind("<Down>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "down"))
        self.txt_source.bind("<Prior>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "prior"))
        self.txt_source.bind("<Next>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "next"))
        self.app._install_shortcuts_bindtag(self.txt_source)

        self.txt_body = tk.Text(
            self.body_wrap,
            width=1,
            height=3,
            wrap="none",
            undo=False,
            state="disabled",
            cursor="arrow",
            bd=1,
            relief="solid",
            highlightthickness=0,
            padx=8,
            pady=4,
            takefocus=1,
            exportselection=False,
        )
        self.txt_body.pack(fill="both", expand=True)
        self.txt_body._as_pool_card = self  # type: ignore[attr-defined]

        # Dynamic event bindings reading card.bound_box_idx at event time (zero stale closures)
        self.lbl_sel.bind("<Button-1>", lambda _e, c=self: self.app._on_as_card_sel_click(c))
        self.lbl_lock.bind("<Button-1>", lambda _e, c=self: self.app._on_as_card_lock_click(c))

        for w in (self, self.hdr, self.sel_slot, self.lbl_badge, self.lbl_speaker, self.lbl_voice, self.lbl_segs, self.body_wrap):
            w.bind("<Button-1>", lambda _e, c=self: self.app._on_as_card_click(c))
            w.bind("<Double-Button-1>", lambda _e, c=self: self.app._on_as_card_double_click(c))
            w.bind("<MouseWheel>", self.app._on_as_mousewheel)
        for w in (self.lbl_sel, self.lbl_lock):
            w.bind("<MouseWheel>", self.app._on_as_mousewheel)

        self.txt_body.bind(
            "<Button-1>",
            lambda _e, c=self: (c.txt_body.focus_set(), self.app._on_as_card_click(c))[1],
        )
        self.txt_body.bind(
            "<Double-Button-1>",
            lambda _e, c=self: (self.app._on_as_card_double_click(c), "break")[1],
        )
        self.txt_body.bind("<Return>", lambda _e, c=self: (self.app._on_as_card_double_click(c), "break")[1])
        self.txt_body.bind("<MouseWheel>", self.app._on_as_mousewheel)
        self.txt_source.bind("<MouseWheel>", self.app._on_as_mousewheel)
        self.txt_body.bind("<Shift-MouseWheel>", lambda e, c=self: self.app._on_as_card_shift_mousewheel(e, c))
        self.txt_body.bind("<Up>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "up"))
        self.txt_body.bind("<Down>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "down"))
        self.txt_body.bind("<Prior>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "prior"))
        self.txt_body.bind("<Next>", lambda _e, c=self: self.app._on_as_card_key_scroll(c, "next"))
        self.app._install_shortcuts_bindtag(self.txt_body)


class _AllScriptBox0Card(tk.Frame):
    """Full-width, auto-wrapped Box 0 Story Metadata & Synopsis block for All Script (U-17, U-18)."""

    def __init__(self, master: tk.Misc, app: "MisoraApp") -> None:
        super().__init__(master, bd=0, highlightthickness=1, takefocus=0)
        self.app = app
        self.bound_box_idx: int = -1
        self.win_id: Optional[int] = None

        self.hdr = tk.Frame(self, padx=8, pady=4)
        self.hdr.pack(fill="x")

        self.sel_slot = tk.Frame(self.hdr, width=30, height=20)
        self.sel_slot.pack_propagate(False)
        self.sel_slot.pack(side="left", padx=(0, 4))
        self.lbl_sel = tk.Label(
            self.sel_slot, text="    ", font=("Consolas", 9, "bold"), anchor="w", cursor="hand2"
        )
        self.lbl_sel.pack(fill="both", expand=True)

        self.lbl_lock_pad = tk.Label(self.hdr, text="   ", width=3, anchor="center")
        self.lbl_lock_pad.pack(side="left", padx=(0, 4))

        self.lbl_badge = tk.Label(
            self.hdr, text="◆ [BOX #000]", font=("Consolas", 9, "bold"), anchor="w"
        )
        self.lbl_badge.pack(side="left", padx=(0, 6))

        self.lbl_title_tag = tk.Label(
            self.hdr, text="[STORY METADATA & SYNOPSIS]", font=("Segoe UI", 9, "bold"), anchor="w"
        )
        self.lbl_title_tag.pack(side="left")

        self.lbl_meta = tk.Label(self, text="", anchor="w", justify="left", padx=12, pady=2)
        self.lbl_meta.pack(fill="x")

        self.txt_summary = tk.Text(
            self,
            width=1,
            height=3,
            wrap="word",
            undo=False,
            state="disabled",
            cursor="arrow",
            bd=1,
            relief="solid",
            highlightthickness=0,
            padx=10,
            pady=6,
            takefocus=1,
            exportselection=False,
        )
        self.txt_summary.pack(fill="both", expand=True, padx=12, pady=(2, 8))

        self.lbl_sel.bind("<Button-1>", lambda _e: self.app._on_as_box0_sel_click())
        for w in (self, self.hdr, self.sel_slot, self.lbl_lock_pad, self.lbl_badge, self.lbl_title_tag, self.lbl_meta, self.txt_summary):
            w.bind("<Button-1>", lambda _e: self.app._on_as_box0_click())
            w.bind("<Double-Button-1>", lambda _e: (self.app._on_as_box0_double_click(), "break")[1])
            w.bind("<MouseWheel>", self.app._on_as_mousewheel)
        self.lbl_sel.bind("<MouseWheel>", self.app._on_as_mousewheel)
        self.app._install_shortcuts_bindtag(self.txt_summary)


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
            if not self.current_doc and hasattr(self, "txt_continuous"):
                try:
                    diff = self.txt_continuous.count("1.0", "insert", "chars")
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
        if hasattr(self, "var_select_box_mode"):
            self.var_select_box_mode.set(bool(self._selected_boxes))
        if self.var_continuous_view.get():
            if hasattr(self, "_refresh_as_visible_selection_slots"):
                self._refresh_as_visible_selection_slots()
        else:
            self._update_dialogue_select_box_ui()
        self._update_select_all_boxes_ui()
        suffix = " (including Meta)" if has_meta else ""
        self.show_toast(f"Selected all {len(self._selected_boxes)} dialogue boxes{suffix}")

    def _on_deselect_all_boxes(self) -> None:
        """Clear all box selections while keeping Translation Lock states untouched (Q-10)."""
        self._selected_boxes.clear()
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
        """Compute constant 54d body width and active-font 3-line body height (S10 Guardrail #2)."""
        safe_w = self._get_54d_reference_safe_w()
        body_bd = 1
        body_padx = 8
        body_pady = 4
        # Pixel container width locked to canonical Nunito Bold 54d reference (identical across Global/JP presets)
        self._as_body_w = safe_w + (body_padx * 2) + (body_bd * 2) + 2
        f = self._get_dialogue_measure_font()
        line_h = max(16, int(f.metrics("linespace") or 18))
        self._as_body_h = (line_h * 3) + (body_pady * 2) + (body_bd * 2) + 4
        hdr_h = 30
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
                card_w = max(self._as_body_w + 28, vw - 24)
                box0_h = self._recompute_as_box0_height(card_w)
                self._as_slot_heights[0] = box0_h
                y_off = 8
                for i, h in enumerate(self._as_slot_heights):
                    self._as_slot_offsets[i] = y_off
                    y_off += h + 8
                self._as_total_height = max(0, y_off)
            self._layout_as_visible_cards(viewport_w_override=width if width > 1 else None, viewport_h_override=height)
            self._redraw_pixel_rulers()

    def _recompute_as_box0_height(self, card_w: int) -> int:
        """Measure Box 0 full-width wrapped metadata/synopsis block height dynamically (U-17, U-18)."""
        if not self.current_doc or not self.current_doc.has_metadata():
            return 0
        meta = self.current_doc.get_metadata()
        summary = meta.get("summary", "") or ""
        f = self._get_dialogue_measure_font()
        line_h = max(16, int(f.metrics("linespace") or 18))
        avail_w = max(160, card_w - 52)
        est_lines = 0
        for raw_ln in (summary.split("\n") if summary else [""]):
            px = int(f.measure(raw_ln)) if raw_ln else 0
            est_lines += max(1, math.ceil(max(1, px) / avail_w))
        box0 = getattr(self, "_as_box0_card", None)
        if box0 is not None and box0.winfo_exists() and box0.txt_summary.winfo_exists():
            try:
                disp = box0.txt_summary.count("1.0", "end-1c", "displaylines")
                if disp and disp[0] and box0.txt_summary.winfo_width() > 40:
                    est_lines = max(est_lines, int(disp[0]))
            except Exception:
                pass
        est_lines = max(2, est_lines)
        return 74 + (est_lines * line_h) + 22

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
        editor_fg = _legacy_best_contrast_fg(t["bg_editor"], t["fg_text"], "#ffffff")
        is_active = bool(getattr(self, "is_box0_active", False))
        sel_tok = "[x] " if -1 in self._selected_boxes else "[ ] "
        hdr_bg = t["highlight_bg"] if is_active else ("#dfd1f5" if self._is_light_theme() else "#2d1d29")
        card_bg = t["bg_panel"]
        border_col = t["misora_pink"] if is_active else t["border"]
        border_w = 2 if is_active else 1

        box0.configure(bg=card_bg, highlightbackground=border_col, highlightcolor=border_col, highlightthickness=border_w)
        box0.hdr.configure(bg=hdr_bg)
        box0.sel_slot.configure(bg=hdr_bg)
        box0.lbl_sel.configure(text=sel_tok, bg=hdr_bg, fg=t["misora_pink"])
        box0.lbl_lock_pad.configure(bg=hdr_bg)
        box0.lbl_badge.configure(
            text="▶ [BOX #000]" if is_active else "◆ [BOX #000]",
            bg=hdr_bg,
            fg=t["misora_pink"],
        )
        box0.lbl_title_tag.configure(bg=hdr_bg, fg=_legacy_best_contrast_fg(hdr_bg, t["fg_text"], "#ffffff"))

        meta = self.current_doc.get_metadata()
        box0.lbl_meta.configure(
            text=f"Title: {meta.get('title', '')}   |   Subtitle: {meta.get('subtitle', '')}",
            bg=card_bg,
            fg=t["fg_muted"],
            font=("Segoe UI", max(8, d_sz - 2), "bold"),
        )
        box0.txt_summary.configure(
            state="normal",
            font=d_font_tuple,
            bg=t["bg_editor"],
            fg=editor_fg,
            selectbackground=t["highlight_bg"],
            selectforeground=t["misora_pink"],
        )
        box0.txt_summary.delete("1.0", tk.END)
        box0.txt_summary.insert("1.0", meta.get("summary", ""))
        box0.txt_summary.tag_remove("line_overflow", "1.0", tk.END)
        box0.txt_summary.tag_remove("gutter_overflow", "1.0", tk.END)
        box0.txt_summary.config(state="disabled")

    def _apply_as_card_visual_state(self, card: _AllScriptPoolCard, is_active: bool) -> None:
        """Apply distinct active highlight vs inactive card styling in-place (U-04)."""
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        t = self.theme
        hdr_bg = t["highlight_bg"] if is_active else t["bg_panel"]
        card_bg = t["highlight_bg"] if is_active else t["bg_panel"]
        border_col = t["misora_pink"] if is_active else t["border"]
        border_w = 2 if is_active else 1
        hdr_fg = _legacy_best_contrast_fg(hdr_bg, t["fg_text"], "#ffffff")

        card.configure(bg=card_bg, highlightbackground=border_col, highlightcolor=border_col, highlightthickness=border_w)
        card.hdr.configure(bg=hdr_bg)
        card.sel_slot.configure(bg=hdr_bg)
        card.lbl_sel.configure(bg=hdr_bg, fg=t["misora_pink"])
        card.lbl_lock.configure(bg=hdr_bg, fg=t["accent_yellow"])
        b_idx = card.bound_box_idx
        box_num = (b_idx + 1) if b_idx is not None else 0
        card.lbl_badge.configure(
            text=f"{'▶' if is_active else '◆'} [BOX #{box_num:03d}]",
            bg=hdr_bg,
            fg=t["misora_pink"],
        )
        is_spoken = False
        if b_idx is not None and self.current_doc and 0 <= b_idx < len(self.current_doc.boxes):
            is_spoken = bool(self.current_doc.boxes[b_idx].speaker)
        card.lbl_speaker.configure(bg=hdr_bg, fg=hdr_fg if is_spoken else t["fg_muted"])
        card.lbl_voice.configure(bg=hdr_bg, fg=t["accent_blue"])
        card.lbl_segs.configure(bg=hdr_bg, fg=t["misora_pink"])
        card.body_wrap.configure(bg=card_bg)

    def _patch_as_card_header(self, card: _AllScriptPoolCard, box_idx: int) -> None:
        """Update header badges (select, lock, speaker, voice, segs) of a bound card in-place."""
        if not self.current_doc or not (0 <= box_idx < len(self.current_doc.boxes)):
            return
        box = self.current_doc.boxes[box_idx]
        d_fam = getattr(self, "dialogue_font_family", self.prefs.get("dialogue_font_family", "Consolas"))
        d_sz = int(getattr(self, "dialogue_font_size", self.prefs.get("dialogue_font_size", 11)))
        sel_tok = "[x] " if box_idx in self._selected_boxes else "[ ] "
        is_locked = self.is_box_locked(box_idx)
        lk_tok = "🔒" if is_locked else "🔓"

        card.lbl_sel.config(text=sel_tok)
        card.lbl_lock.config(text=lk_tok)
        card.lbl_speaker.config(
            text=box.speaker if box.speaker else "(Narration)",
            font=(d_fam, max(9, d_sz - 1), "bold") if box.speaker else (d_fam, max(8, d_sz - 2), "italic"),
        )
        card.lbl_voice.config(
            text=f"♪ {box.voice_cue}" if box.voice_cue else "",
            font=("Segoe UI", max(7, d_sz - 3)),
        )
        card.lbl_segs.config(
            text=f"[{len(box.segs)} segs]" if len(box.segs) > 1 else "",
            font=("Segoe UI", max(7, d_sz - 3), "bold"),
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
        editor_fg = _legacy_best_contrast_fg(t["bg_editor"], t["fg_text"], "#ffffff")

        card.body_wrap.configure(width=self._as_body_w, height=self._as_body_h)
        txt = card.txt_body
        txt.config(
            state="normal",
            height=3,
            wrap="none",
            font=d_font_tuple,
            bg=t["bg_editor"],
            fg=editor_fg,
            selectbackground=t["highlight_bg"],
            selectforeground=t["misora_pink"],
        )
        self._configure_editor_rich_tags(txt, d_fam, d_sz)
        txt.delete("1.0", tk.END)
        body_text = box.clean_text
        txt.insert("1.0", body_text)
        txt.tag_remove("line_overflow", "1.0", tk.END)
        txt.tag_remove("gutter_overflow", "1.0", tk.END)
        for m in _legacy_ngui_tag_re.finditer(body_text):
            txt.tag_add("ngui_tag", f"1.0 + {m.start()}c", f"1.0 + {m.end()}c")

        # Highlight active search hits if present
        if self.active_search_options and self.active_search_options.query.strip():
            try:
                matcher = self.search_engine._compile_matcher(self.active_search_options)
                for s, e, _ in matcher(body_text):
                    if e > s:
                        txt.tag_add("search_hit", f"1.0 + {s}c", f"1.0 + {e}c")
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
        self._patch_as_card_header(card, box_idx)
        self._populate_as_card_body(card, box_idx)
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None and hasattr(card, "txt_source"):
            dual.populate_pool_card_source(card, box_idx)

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
            sel_tok = "[x] " if -1 in self._selected_boxes else "[ ] "
            self._as_box0_card.lbl_sel.config(text=sel_tok)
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

        card_w = max(self._as_body_w + 28, vw - 24)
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
            dlg_offsets = self._as_slot_offsets[dlg_start_slot:]
            first_rel = max(0, bisect.bisect_right(dlg_offsets, top_edge) - 1)
            for rel_i in range(first_rel, len(dlg_offsets)):
                s_idx = dlg_start_slot + rel_i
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
            self.cont_canvas.coords(card.win_id, pad_x, int(round(s_top - self._as_scroll_y)))
            self.cont_canvas.itemconfigure(card.win_id, state="normal", width=card_w, height=s_h)

        for card in free_cards:
            card.bound_box_idx = None
            card.bound_box_uid = None
            if card.win_id is not None:
                self.cont_canvas.itemconfigure(card.win_id, state="hidden")

        self._as_visible_cards = new_visible
        self._as_highlighted_idx = -1 if getattr(self, "is_box0_active", False) else self.current_box_idx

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
        """Focused card body <Up>/<Down>/<Prior>/<Next> scrolls internally when >3 lines (Guardrail #1)."""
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

    def _on_as_card_sel_click(self, card: _AllScriptPoolCard) -> str:
        box_idx = card.bound_box_idx
        if box_idx is None:
            return "break"
        if box_idx in self._selected_boxes:
            self._selected_boxes.discard(box_idx)
            selected = False
        else:
            self._selected_boxes.add(box_idx)
            selected = True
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

    def _on_as_box0_sel_click(self) -> str:
        if -1 in self._selected_boxes:
            self._selected_boxes.discard(-1)
            selected = False
        else:
            self._selected_boxes.add(-1)
            selected = True
        self.var_select_box_mode.set(bool(self._selected_boxes))
        self._refresh_as_visible_selection_slots()
        self._update_dialogue_select_box_ui()
        self._update_select_all_boxes_ui()
        self.show_toast(
            f"Meta (Dialogue Box #0) {'selected' if selected else 'deselected'} "
            f"({len(self._selected_boxes)} selected)"
        )
        return "break"

    def _on_as_box0_click(self) -> None:
        if not self.current_doc or not self.current_doc.has_metadata():
            return
        self._flush_quick_edit_session()
        old_idx = -1 if getattr(self, "is_box0_active", False) else self.current_box_idx
        self.is_box0_active = True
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

    def _on_as_card_click(self, card: _AllScriptPoolCard) -> None:
        box_idx = card.bound_box_idx
        if box_idx is None or not self.current_doc or not (0 <= box_idx < len(self.current_doc.boxes)):
            return
        self._flush_quick_edit_session()
        old_idx = -1 if getattr(self, "is_box0_active", False) else self.current_box_idx
        self.is_box0_active = False
        self.current_box_idx = box_idx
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
        self._suppress_continuous_events = True
        t = self.theme
        d_fam = getattr(self, "dialogue_font_family", self.prefs.get("dialogue_font_family", "Consolas"))
        d_sz = int(getattr(self, "dialogue_font_size", self.prefs.get("dialogue_font_size", 11)))
        editor_fg = _legacy_best_contrast_fg(t["bg_editor"], t["fg_text"], "#ffffff")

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
            card_w = max(self._as_body_w + 28, vw - 24)
            self._rebuild_as_slots(card_w)
            self._layout_as_visible_cards(viewport_w_override=vw, viewport_h_override=vh, force_rebind=True)
            self._redraw_pixel_rulers()
        finally:
            self._suppress_continuous_events = False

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
        if not self.current_doc:
            return
        for b_idx, card in list(self._as_visible_cards.items()):
            if card.winfo_exists() and card.bound_box_idx == b_idx:
                self._populate_as_card_body(card, b_idx)
