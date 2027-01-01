#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.ui.ruby_view — Lightweight single-Canvas true above-kanji Ruby renderer (DEC-26).

Zero module-scope import misora; zero window_create / per-token child widgets.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont, ttk
from typing import Any, Callable, Optional, Sequence, Tuple

from core.mecab.config import MecabToken
from ui.ruby_layout import (
    RubyLayoutMetrics,
    RubyLayoutResult,
    compute_ruby_layout,
    extract_selected_inline,
    extract_selected_surface,
    hit_test_token,
)
from ui.theme_utils import _ensure_wcag_fg, best_contrast_fg


class RubyCanvasView(tk.Frame):
    """Single-Canvas read-only above-kanji ruby viewer with selection & clean JP copy."""

    RESIZE_DEBOUNCE_MS = 25

    def __init__(
        self,
        master: tk.Misc,
        *,
        copy_callback: Optional[Callable[[str], Any]] = None,
        bg: str = "#faf8fe",
        fg: str = "#221833",
        ruby_fg: str = "#6b5a88",
        select_bg: str = "#e8dbfa",
        select_fg: str = "#221833",
        inactive_select_bg: Optional[str] = None,
        border_col: str = "#d4c4ec",
        base_font_spec: Any = ("Segoe UI", 11),
    ) -> None:
        super().__init__(master, bd=0, highlightthickness=0, bg=bg)
        self._destroyed = False
        self._copy_callback: Optional[Callable[[str], Any]] = copy_callback
        self._tokens: Tuple[MecabToken, ...] = ()
        self._layout: Optional[RubyLayoutResult] = None
        self._theme_key: Optional[Tuple[Any, ...]] = None

        self._bg = bg
        self._fg = fg
        self._ruby_fg = ruby_fg
        self._select_bg = select_bg
        self._inactive_select_bg = inactive_select_bg or select_bg
        self._select_fg = select_fg
        self._inactive_select_fg = fg
        self._has_focus: bool = False
        self._border_col = border_col

        self._base_font: Optional[tkfont.Font] = None
        self._ruby_font: Optional[tkfont.Font] = None
        self._base_line_h: int = 18
        self._ruby_line_h: int = 11

        self._sel_anchor: Optional[int] = None
        self._sel_start: Optional[int] = None
        self._sel_end: Optional[int] = None
        self._last_click_token: Optional[int] = None
        self._last_width: int = 0
        self._resize_after_id: Optional[str] = None
        self._context_menu: Optional[tk.Menu] = None

        # Initial width=1, height=1 prevents Tk's default 380x265 canvas requisition
        # from distorting DualViewController pane height before geometry sync.
        self.canvas = tk.Canvas(
            self,
            width=1,
            height=1,
            bg=bg,
            bd=0,
            relief="flat",
            highlightthickness=1,
            highlightbackground=border_col,
            highlightcolor=border_col,
            takefocus=1,
        )
        self.vscroll = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.hscroll = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.vscroll.set, xscrollcommand=self.hscroll.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vscroll.pack(side="right", fill="y")

        self._context_menu = tk.Menu(self.canvas, tearoff=0)
        self._context_menu.add_command(label="Copy Selected", command=self._copy_selected)
        self._context_menu.add_command(label="Copy Clean JP", command=self._copy_clean_all)
        self._context_menu.add_command(label="Copy Token", command=self._copy_clicked_token)
        self._context_menu.add_separator()
        self._context_menu.add_command(label="Copy Inline Furigana", command=self._copy_inline_all)

        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind("<Button-1>", self._on_button1)
        self.canvas.bind("<B1-Motion>", self._on_b1_motion)
        self.canvas.bind("<Shift-Button-1>", self._on_shift_button1)
        self.canvas.bind("<Button-3>", self._on_context_menu)
        self.canvas.bind("<Control-a>", self._on_select_all)
        self.canvas.bind("<Control-A>", self._on_select_all)
        self.canvas.bind("<Control-c>", self._on_copy_shortcut)
        self.canvas.bind("<Control-C>", self._on_copy_shortcut)
        self.canvas.bind("<FocusIn>", self._on_focus_in)
        self.canvas.bind("<FocusOut>", self._on_focus_out)

        self.apply_theme(
            bg=bg,
            fg=fg,
            ruby_fg=ruby_fg,
            select_bg=select_bg,
            select_fg=select_fg,
            inactive_select_bg=inactive_select_bg,
            border_col=border_col,
            base_font_spec=base_font_spec,
        )

    def apply_theme(
        self,
        *,
        bg: str,
        fg: str,
        ruby_fg: str,
        select_bg: str,
        select_fg: str,
        border_col: str,
        base_font_spec: Any,
        inactive_select_bg: Optional[str] = None,
    ) -> None:
        """Apply palette and font (accepting both Python tuples and Tcl font strings); O(1) memoized."""
        if self._destroyed:
            return
        eff_inactive_bg = inactive_select_bg or select_bg
        font_key = tuple(base_font_spec) if isinstance(base_font_spec, list) else base_font_spec
        key = (bg, fg, ruby_fg, select_bg, select_fg, eff_inactive_bg, border_col, font_key)
        if key == self._theme_key:
            return
        self._theme_key = key

        safe_fg = _ensure_wcag_fg(str(fg or "#221833"), str(bg or "#faf8fe"), min_ratio=4.5)
        safe_ruby_fg = _ensure_wcag_fg(str(ruby_fg or safe_fg), str(bg or "#faf8fe"), min_ratio=4.5)
        safe_sel_fg = best_contrast_fg(str(select_bg or bg), safe_fg, "#ffffff")
        safe_inactive_fg = best_contrast_fg(str(eff_inactive_bg or bg), safe_fg, "#ffffff")

        self._bg = bg
        self._fg = safe_fg
        self._ruby_fg = safe_ruby_fg
        self._select_bg = select_bg
        self._inactive_select_bg = eff_inactive_bg
        self._select_fg = safe_sel_fg
        self._inactive_select_fg = safe_inactive_fg
        self._border_col = border_col

        try:
            self.configure(bg=bg)
            self.canvas.configure(
                bg=bg,
                highlightbackground=border_col,
                highlightcolor=border_col,
            )
            if self._context_menu is not None:
                self._context_menu.configure(
                    bg=bg,
                    fg=safe_fg,
                    activebackground=select_bg,
                    activeforeground=safe_sel_fg,
                )
        except tk.TclError:
            return

        # Construct tkfont.Font directly from either tuple or Tcl font string (zero DPI double-scaling).
        try:
            base_f = tkfont.Font(root=self.canvas, font=base_font_spec)
            actual = base_f.actual()
            fam = actual.get("family", "Segoe UI")
            raw_size = int(actual.get("size", 11) or 11)
            ruby_mag = max(7, round(abs(raw_size) * 0.58))
            ruby_size = -ruby_mag if raw_size < 0 else ruby_mag
            ruby_f = tkfont.Font(root=self.canvas, family=fam, size=ruby_size, weight="normal")
            self._base_font = base_f
            self._ruby_font = ruby_f
            self._base_line_h = max(12, int(base_f.metrics("linespace") or 18))
            self._ruby_line_h = max(8, int(ruby_f.metrics("linespace") or 11))
        except Exception:
            self._base_font = None
            self._ruby_font = None
            self._base_line_h = 18
            self._ruby_line_h = 11

        if self._tokens:
            self._relayout_and_draw()

    def set_tokens(self, tokens: Sequence[MecabToken]) -> None:
        """Set rendered tokens and redraw."""
        if self._destroyed:
            return
        self._tokens = tuple(tokens or ())
        self._sel_anchor = None
        self._sel_start = None
        self._sel_end = None
        self._last_click_token = None
        self._relayout_and_draw()
        try:
            self.canvas.yview_moveto(0.0)
        except tk.TclError:
            pass

    def clear(self) -> None:
        """Clear displayed tokens, selection, and canvas items."""
        if self._destroyed:
            return
        self._tokens = ()
        self._layout = None
        self._sel_anchor = None
        self._sel_start = None
        self._sel_end = None
        self._last_click_token = None
        try:
            self.canvas.delete("all")
            self.canvas.configure(scrollregion=(0, 0, 1, 1))
            self.hscroll.pack_forget()
        except tk.TclError:
            pass

    def _measure_base(self, text: str) -> float:
        if self._base_font is not None:
            try:
                return float(self._base_font.measure(text))
            except Exception:
                pass
        return float(len(text) * 12)

    def _measure_ruby(self, text: str) -> float:
        if self._ruby_font is not None:
            try:
                return float(self._ruby_font.measure(text))
            except Exception:
                pass
        return float(len(text) * 7)

    def _current_canvas_width(self) -> float:
        try:
            w = int(self.canvas.winfo_width() or 0)
            if w > 20:
                return float(w)
        except Exception:
            pass
        return max(240.0, float(self._last_width or 360))

    def _relayout_and_draw(self) -> None:
        if self._destroyed:
            return
        try:
            if not self.canvas.winfo_exists():
                return
        except tk.TclError:
            return

        if not self._tokens:
            self._layout = None
            self.canvas.delete("all")
            self.canvas.configure(scrollregion=(0, 0, 1, 1))
            self.hscroll.pack_forget()
            return

        width = self._current_canvas_width()
        metrics = RubyLayoutMetrics(
            base_line_h=self._base_line_h,
            ruby_line_h=self._ruby_line_h,
            pad_x=8,
            pad_y=6,
            ruby_gap=1,
            line_gap=4,
            word_gap_px=max(2, round(self._measure_base(" "))),
        )
        layout = compute_ruby_layout(
            self._tokens,
            max_width=width,
            measure_base=self._measure_base,
            measure_ruby=self._measure_ruby,
            metrics=metrics,
        )
        self._layout = layout
        self._draw_layout()

    def _draw_layout(self) -> None:
        if self._destroyed or self._layout is None:
            return
        layout = self._layout
        canvas = self.canvas
        canvas.delete("all")

        lo: Optional[int] = None
        hi: Optional[int] = None
        if self._sel_start is not None and self._sel_end is not None:
            lo = min(self._sel_start, self._sel_end)
            hi = max(self._sel_start, self._sel_end)

        base_font = self._base_font
        ruby_font = self._ruby_font

        sel_bg_col = self._select_bg if self._has_focus else self._inactive_select_bg
        sel_fg_col = self._select_fg if self._has_focus else self._inactive_select_fg

        for item in layout.items:
            selected = lo is not None and hi is not None and (lo <= item.index <= hi)
            if selected:
                canvas.create_rectangle(
                    item.x,
                    item.y,
                    item.x + item.cell_w,
                    item.y + item.cell_h,
                    fill=sel_bg_col,
                    outline="",
                    tags=("sel_bg",),
                )
            text_fg = sel_fg_col if selected else self._fg
            ruby_col = sel_fg_col if selected else self._ruby_fg

            if item.token.has_ruby and item.token.reading:
                canvas.create_text(
                    item.ruby_x,
                    item.ruby_y,
                    text=item.token.reading,
                    anchor="nw",
                    fill=ruby_col,
                    font=ruby_font if ruby_font is not None else ("Segoe UI", 8),
                    tags=("ruby_text",),
                )
            if item.token.surface:
                canvas.create_text(
                    item.base_x,
                    item.base_y,
                    text=item.token.surface,
                    anchor="nw",
                    fill=text_fg,
                    font=base_font if base_font is not None else ("Segoe UI", 11),
                    tags=("base_text",),
                )

        scroll_w = max(1, int(round(max(layout.content_width, self._current_canvas_width()))))
        scroll_h = max(1, int(round(layout.content_height)))
        canvas.configure(scrollregion=(0, 0, scroll_w, scroll_h))
        if scroll_w > self._current_canvas_width():
            self.hscroll.pack(side="bottom", fill="x", before=self.canvas)
        else:
            self.hscroll.pack_forget()
            canvas.xview_moveto(0)

    def _on_canvas_configure(self, event: tk.Event) -> None:
        if self._destroyed:
            return
        new_w = int(getattr(event, "width", 0) or 0)
        if new_w <= 20 or new_w == self._last_width:
            return
        self._last_width = new_w
        if self._resize_after_id is not None:
            try:
                self.after_cancel(self._resize_after_id)
            except Exception:
                pass
            self._resize_after_id = None
        if self._tokens:
            self._resize_after_id = self.after(self.RESIZE_DEBOUNCE_MS, self._run_debounced_relayout)

    def _run_debounced_relayout(self) -> None:
        self._resize_after_id = None
        if not self._destroyed and self._tokens:
            self._relayout_and_draw()

    def _on_mousewheel(self, event: tk.Event) -> Optional[str]:
        """Scroll canvas vertically when scrollable; propagate to outer containers when content fits."""
        if self._destroyed:
            return None
        try:
            top, bottom = self.canvas.yview()
            if top <= 0.0 and bottom >= 1.0:
                return None
            delta = int(getattr(event, "delta", 0) or 0)
            if delta:
                step = -int(delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1)
                self.canvas.yview_scroll(step, "units")
                return "break"
        except tk.TclError:
            pass
        return None

    def _canvas_hit(self, event: tk.Event) -> Optional[int]:
        cx = float(self.canvas.canvasx(getattr(event, "x", 0)))
        cy = float(self.canvas.canvasy(getattr(event, "y", 0)))
        return hit_test_token(self._layout, cx, cy)

    def _on_focus_in(self, _event: Optional[tk.Event] = None) -> None:
        if self._destroyed:
            return
        if not self._has_focus:
            self._has_focus = True
            if self._sel_start is not None and self._sel_end is not None:
                self._draw_layout()

    def _on_focus_out(self, _event: Optional[tk.Event] = None) -> None:
        if self._destroyed:
            return
        if self._has_focus:
            self._has_focus = False
            if self._sel_start is not None and self._sel_end is not None:
                self._draw_layout()

    def _on_button1(self, event: tk.Event) -> None:
        if self._destroyed:
            return
        self._has_focus = True
        try:
            self.canvas.focus_set()
        except tk.TclError:
            pass
        idx = self._canvas_hit(event)
        self._last_click_token = idx
        self._sel_anchor = idx
        self._sel_start = idx
        self._sel_end = idx
        self._draw_layout()

    def _on_b1_motion(self, event: tk.Event) -> None:
        if self._destroyed or self._sel_anchor is None:
            return
        idx = self._canvas_hit(event)
        if idx is not None and idx != self._sel_end:
            self._sel_start = self._sel_anchor
            self._sel_end = idx
            self._draw_layout()

    def _on_shift_button1(self, event: tk.Event) -> None:
        if self._destroyed:
            return
        try:
            self.canvas.focus_set()
        except tk.TclError:
            pass
        idx = self._canvas_hit(event)
        if idx is None:
            return
        if self._sel_anchor is None:
            self._sel_anchor = idx
        self._sel_start = self._sel_anchor
        self._sel_end = idx
        self._draw_layout()

    def _on_select_all(self, _event: tk.Event = None) -> str:
        if self._destroyed or not self._tokens:
            return "break"
        self._sel_anchor = 0
        self._sel_start = 0
        self._sel_end = len(self._tokens) - 1
        self._draw_layout()
        return "break"

    def _write_clipboard(self, text: str) -> None:
        if not text:
            return
        cb = self._copy_callback
        if callable(cb):
            try:
                cb(text)
                return
            except Exception:
                pass
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
        except tk.TclError:
            pass

    def _copy_selected(self) -> None:
        if self._layout is None:
            return
        if self._sel_start is not None and self._sel_end is not None:
            text = extract_selected_surface(self._layout, self._sel_start, self._sel_end)
        else:
            text = "".join(t.surface for t in self._tokens)
        self._write_clipboard(text)

    def _copy_clean_all(self) -> None:
        self._write_clipboard("".join(t.surface for t in self._tokens))

    def _copy_clicked_token(self) -> None:
        if self._layout is None:
            return
        idx = self._last_click_token if self._last_click_token is not None else self._sel_start
        if idx is not None and 0 <= idx < len(self._tokens):
            self._write_clipboard(self._tokens[idx].surface)

    def _copy_inline_all(self) -> None:
        if self._layout is None or not self._tokens:
            return
        self._write_clipboard(extract_selected_inline(self._layout, 0, len(self._tokens) - 1))

    def _on_copy_shortcut(self, _event: tk.Event = None) -> str:
        self._copy_selected()
        return "break"

    def _on_context_menu(self, event: tk.Event) -> str:
        if self._destroyed or self._context_menu is None:
            return "break"
        self._last_click_token = self._canvas_hit(event)
        from ui.dark_menubar import popup
        popup(self._context_menu, event.x_root, event.y_root)
        return "break"

    def destroy(self) -> None:
        if self._destroyed:
            return
        self._destroyed = True
        if self._resize_after_id is not None:
            try:
                self.after_cancel(self._resize_after_id)
            except Exception:
                pass
            self._resize_after_id = None
        if self._context_menu is not None:
            try:
                self._context_menu.destroy()
            except Exception:
                pass
            self._context_menu = None
        self._tokens = ()
        self._layout = None
        self._base_font = None
        self._ruby_font = None
        self._copy_callback = None
        self._theme_key = None
        try:
            super().destroy()
        except tk.TclError:
            pass
