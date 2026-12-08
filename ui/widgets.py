"""Standalone Tk widgets and progress-task primitives for Misora."""
from __future__ import annotations

import colorsys
import ctypes
import queue
import sys
import threading
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any, Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageGrab, ImageTk
except ImportError:
    Image = None  # type: ignore
    ImageTk = None  # type: ignore
    ImageGrab = None  # type: ignore

if sys.platform == "win32":
    from ctypes import wintypes

from ui.geometry import _get_work_area
from ui.theme_utils import HEX_COLOR_RE, best_contrast_fg


def _load_app_version() -> str:
    """Read __version__ from root __init__.py without importing package top-level."""
    try:
        init_p = Path(__file__).resolve().parent.parent / "__init__.py"
        if init_p.is_file():
            for line in init_p.read_text(encoding="utf-8-sig").splitlines():
                stripped = line.strip()
                if stripped.startswith("__version__"):
                    parts = stripped.split("=", 1)
                    if len(parts) == 2:
                        return parts[1].strip().strip("\"'")
    except Exception:
        pass
    return "0.0.0"


__version__ = _load_app_version()

PRICONNE_SWATCHES: List[Tuple[str, str]] = [
    ("Misora Purple", "#7b42bc"),
    ("Misora Pink", "#ff7da7"),
    ("Astrum Blue", "#4a90e2"),
    ("Pecorine Gold", "#e5a93b"),
    ("Kokkoro Mint", "#2e9e5b"),
    ("Kyaru Violet", "#8e44ad"),
    ("Crimson Alert", "#d94862"),
    ("Pure White", "#ffffff"),
    ("Deep Plum", "#221833"),
    ("Soft Silver", "#9aa3b2"),
]



def _resolve_work_area(
    x: int, y: int, fallback_widget: Optional[tk.Widget] = None
) -> Tuple[int, int, int, int]:
    misora_mod = sys.modules.get("misora")
    fn = getattr(misora_mod, "_get_work_area", None) if misora_mod is not None else None
    if callable(fn):
        return fn(x, y, fallback_widget=fallback_widget)
    return _get_work_area(x, y, fallback_widget=fallback_widget)

class ToolTip:
    """Robust hover tooltip for Tkinter widgets with delayed display and safe lifecycle (Part C.5 / TOOLTIP-LIFECYCLE)."""

    def __init__(self, widget: tk.Widget, text: str, delay_ms: int = 350):
        self.widget = widget
        self.text = text
        self.delay_ms = delay_ms
        self.tip_window: Optional[tk.Toplevel] = None
        self._label: Optional[tk.Label] = None
        self._after_id: Optional[str] = None
        self._bindings: list[tuple[str, str]] = []
        setattr(self.widget, "_tooltip", self)

        if hasattr(self.widget, "bind"):
            for sequence, callback in (
                ("<Enter>", self.on_enter),
                ("<Leave>", self.on_leave),
                ("<Destroy>", self.on_destroy),
            ):
                try:
                    func_id = self.widget.bind(sequence, callback, add="+")
                    if func_id:
                        self._bindings.append((sequence, str(func_id)))
                except Exception:
                    pass

    def set_text(self, text: str) -> None:
        """Update tooltip text dynamically, syncing any visible tooltip label."""
        self.text = text
        if self._label is not None:
            try:
                if self._label.winfo_exists():
                    self._label.configure(text=text)
            except Exception:
                pass

    def on_enter(self, _event=None) -> None:
        self.cancel_timer()
        if not self.text or not self.widget_exists():
            return
        try:
            self._after_id = self.widget.after(self.delay_ms, self.show_tip)
        except Exception:
            pass

    def on_leave(self, _event=None) -> None:
        self.cancel_timer()
        self.hide_tip()

    def on_destroy(self, _event=None) -> None:
        """Cancel the hover timer and detach both sides of the widget/tooltip cycle."""
        self.cancel_timer()
        self.hide_tip()
        widget = self.widget
        if widget is not None:
            for sequence, func_id in self._bindings:
                try:
                    widget.unbind(sequence, func_id)
                except Exception:
                    pass
            try:
                if getattr(widget, "_tooltip", None) is self:
                    widget._tooltip = None
            except Exception:
                pass
        self._bindings.clear()
        self.widget = None

    def cancel_timer(self) -> None:
        if self._after_id and self.widget_exists():
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
        self._after_id = None

    def widget_exists(self) -> bool:
        try:
            return bool(self.widget and self.widget.winfo_exists())
        except Exception:
            return False

    def show_tip(self) -> None:
        self._after_id = None
        if self.tip_window or not self.text or not self.widget_exists():
            return
        try:
            self.tip_window = tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.withdraw()
            label = tk.Label(
                tw,
                text=self.text,
                justify="left",
                background="#201a33",
                foreground="#ffffff",
                relief="solid",
                borderwidth=1,
                font=("Segoe UI", 8),
                padx=6,
                pady=3,
            )
            label.pack(ipadx=1)
            self._label = label

            tw.update_idletasks()
            tip_w = tw.winfo_reqwidth()
            tip_h = tw.winfo_reqheight()

            widget_x = self.widget.winfo_rootx()
            widget_y = self.widget.winfo_rooty()
            widget_h = self.widget.winfo_height()

            margin = 2
            work_left, work_top, work_right, work_bottom = _resolve_work_area(
                widget_x, widget_y, fallback_widget=self.widget
            )

            x = widget_x + 8
            y = widget_y + widget_h + 4

            if x + tip_w > work_right - margin:
                x = work_right - tip_w - margin
            if x < work_left + margin:
                x = work_left + margin
            if y + tip_h > work_bottom - margin:
                y = widget_y - tip_h - 4
            if y + tip_h > work_bottom - margin:
                y = work_bottom - tip_h - margin
            if y < work_top + margin:
                y = work_top + margin

            tw.wm_geometry(f"+{x}+{y}")
            tw.deiconify()
        except Exception:
            self.hide_tip()

    def hide_tip(self, _event=None) -> None:
        self._label = None
        if self.tip_window:
            try:
                if self.tip_window.winfo_exists():
                    self.tip_window.destroy()
            except Exception:
                pass
            self.tip_window = None


def create_tooltip(widget: tk.Widget, text: str, delay_ms: int = 350) -> ToolTip:
    """Convenience helper to attach a hover tooltip to a widget."""
    return ToolTip(widget, text, delay_ms=delay_ms)



class NguiColorPickerPopup(tk.Toplevel):
    """Mini texture-editor style Color Picker & Gradient Builder with Screen Eyedropper."""

    SV_W = 180
    SV_H = 140
    HUE_W = 20
    HUE_H = 140

    def __init__(
        self,
        parent: "MisoraApp",
        primary_hex: str = "#7b42bc",
        secondary_hex: str = "#ff7da7",
    ):
        super().__init__(parent)
        self.app = parent
        self.theme = parent.theme
        self.title(f"NGUI Color & Gradient Picker (v{__version__})")
        self.configure(bg=self.theme["bg_panel"])
        self.transient(parent)

        try:
            self.stop_colors: List[str] = [
                primary_hex.lower() if HEX_COLOR_RE.match(primary_hex) else "#7b42bc",
                secondary_hex.lower() if HEX_COLOR_RE.match(secondary_hex) else "#ff7da7",
            ]
            self.active_stop: int = 0
            self._eyedropper_active: bool = False
            self._eyedropper_after_id: Optional[str] = None
            self._mouse_was_down: bool = False

            r = int(self.stop_colors[0][1:3], 16) / 255.0
            g = int(self.stop_colors[0][3:5], 16) / 255.0
            b = int(self.stop_colors[0][5:7], 16) / 255.0
            self._h, self._s, self._v = colorsys.rgb_to_hsv(r, g, b)

            self._sv_photo: Any = None
            self._hue_photo: Any = None
            self._grad_photo: Any = None

            self._build_ui()
            self._render_hue_bar()
            self._render_sv_map()
            self._sync_ui_from_hsv()

            self.update_idletasks()
            req_w = max(420, self.winfo_reqwidth())
            req_h = max(340, self.winfo_reqheight())
            px = parent.winfo_rootx() + (parent.winfo_width() // 2) - (req_w // 2)
            py = parent.winfo_rooty() + (parent.winfo_height() // 2) - (req_h // 2)
            self.geometry(f"{req_w}x{req_h}+{max(20, px)}+{max(20, py)}")
            self.minsize(req_w, req_h)
            self.resizable(False, False)
            self.app.logger.info("UI / Theme / Config", f"NguiColorPickerPopup initialized ({req_w}x{req_h})")
        except Exception:
            import traceback
            err = traceback.format_exc()
            try:
                self.app.logger.exception(f"NguiColorPickerPopup initialization failed:\n{err}")
            except Exception:
                pass
            messagebox.showerror("Color Picker Init Error", err)
            raise

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Escape>", self._on_escape)

    def _build_ui(self) -> None:
        t = self.theme
        accent_fg = best_contrast_fg(t["misora_pink"])
        accent_hover_fg = best_contrast_fg(t["misora_pink_hover"])
        editor_fg = best_contrast_fg(t["bg_editor"], t["fg_text"], "#ffffff")

        stop_bar = tk.Frame(self, bg=t["bg_panel"])
        stop_bar.pack(fill="x", padx=12, pady=(10, 6))

        tk.Label(
            stop_bar,
            text="Target Stop:",
            font=("Segoe UI", 9, "bold"),
            bg=t["bg_panel"],
            fg=best_contrast_fg(t["bg_panel"], t["fg_text"], "#ffffff"),
        ).pack(side="left", padx=(0, 6))

        self.btn_stop0 = tk.Button(
            stop_bar,
            text="1: Primary / Top",
            font=("Segoe UI", 8, "bold"),
            relief="solid",
            bd=1,
            cursor="hand2",
            command=lambda: self._select_stop(0),
        )
        self.btn_stop0.pack(side="left", padx=(0, 4))

        self.btn_stop1 = tk.Button(
            stop_bar,
            text="2: Gradient Bottom",
            font=("Segoe UI", 8, "bold"),
            relief="solid",
            bd=1,
            cursor="hand2",
            command=lambda: self._select_stop(1),
        )
        self.btn_stop1.pack(side="left")

        map_row = tk.Frame(self, bg=t["bg_panel"])
        map_row.pack(fill="x", padx=12, pady=4)

        self.canvas_sv = tk.Canvas(
            map_row,
            width=self.SV_W,
            height=self.SV_H,
            bd=1,
            relief="solid",
            highlightthickness=0,
            cursor="crosshair",
        )
        self.canvas_sv.pack(side="left")
        self.canvas_sv.bind("<Button-1>", self._on_sv_drag)
        self.canvas_sv.bind("<B1-Motion>", self._on_sv_drag)

        self.canvas_hue = tk.Canvas(
            map_row,
            width=self.HUE_W,
            height=self.HUE_H,
            bd=1,
            relief="solid",
            highlightthickness=0,
            cursor="sb_v_double_arrow",
        )
        self.canvas_hue.pack(side="left", padx=(8, 10))
        self.canvas_hue.bind("<Button-1>", self._on_hue_drag)
        self.canvas_hue.bind("<B1-Motion>", self._on_hue_drag)

        side_col = tk.Frame(map_row, bg=t["bg_panel"])
        side_col.pack(side="left", fill="y")

        swatch_pair = tk.Frame(side_col, bg=t["bg_panel"])
        swatch_pair.pack(fill="x", pady=(0, 6))

        self.lbl_swatch_active = tk.Label(
            swatch_pair,
            width=7,
            height=2,
            bg=self.stop_colors[0],
            relief="solid",
            bd=1,
        )
        self.lbl_swatch_active.pack(side="left")

        self.canvas_grad_preview = tk.Canvas(
            swatch_pair,
            width=46,
            height=34,
            bd=1,
            relief="solid",
            highlightthickness=0,
        )
        self.canvas_grad_preview.pack(side="left", padx=(6, 0))

        hex_row = tk.Frame(side_col, bg=t["bg_panel"])
        hex_row.pack(fill="x", pady=2)
        tk.Label(hex_row, text="Hex:", font=("Segoe UI", 8, "bold"), bg=t["bg_panel"], fg=t["fg_muted"]).pack(side="left")
        self.var_hex = tk.StringVar(master=self, value=self.stop_colors[0].upper())
        ent_hex = tk.Entry(
            hex_row,
            textvariable=self.var_hex,
            width=9,
            font=("Consolas", 9, "bold"),
            bg=t["bg_editor"],
            fg=editor_fg,
            insertbackground=t["misora_pink"],
            bd=1,
            relief="solid",
            highlightthickness=0,
        )
        ent_hex.pack(side="right")
        ent_hex.bind("<Return>", self._on_hex_entry_commit)
        ent_hex.bind("<FocusOut>", self._on_hex_entry_commit)

        self.lbl_rgb = tk.Label(
            side_col,
            text="RGB: 123, 66, 188",
            font=("Consolas", 8),
            bg=t["bg_panel"],
            fg=t["fg_muted"],
            anchor="w",
        )
        self.lbl_rgb.pack(fill="x", pady=(2, 6))

        self.btn_eyedropper = tk.Button(
            side_col,
            text="💧 Eyedropper",
            font=("Segoe UI", 8, "bold"),
            bg=t["bg_editor"],
            fg=editor_fg,
            activebackground=t["highlight_bg"],
            activeforeground=best_contrast_fg(t["highlight_bg"]),
            relief="solid",
            bd=1,
            padx=6,
            pady=3,
            cursor="hand2",
            command=self._toggle_eyedropper,
        )
        self.btn_eyedropper.pack(fill="x")

        self.lbl_eye_hint = tk.Label(
            side_col,
            text="",
            font=("Segoe UI", 7),
            bg=t["bg_panel"],
            fg=t["accent_blue"],
            wraplength=112,
            justify="left",
        )
        self.lbl_eye_hint.pack(fill="x", pady=(3, 0))

        sw_frame = tk.Frame(self, bg=t["bg_panel"])
        sw_frame.pack(fill="x", padx=12, pady=(6, 4))
        tk.Label(
            sw_frame,
            text="Quick Swatches:",
            font=("Segoe UI", 8),
            bg=t["bg_panel"],
            fg=t["fg_muted"],
        ).pack(side="left", padx=(0, 6))

        for _name, hex_c in PRICONNE_SWATCHES:
            sb = tk.Button(
                sw_frame,
                width=2,
                height=1,
                bg=hex_c,
                activebackground=hex_c,
                relief="solid",
                bd=1,
                cursor="hand2",
                command=lambda c=hex_c: self._set_color_hex(c),
            )
            sb.pack(side="left", padx=1)

        act_bar = tk.Frame(self, bg=t["bg_panel"])
        act_bar.pack(fill="x", padx=12, pady=(8, 12))

        self.btn_insert_single = tk.Button(
            act_bar,
            text=f"Insert [{self.stop_colors[0][1:].upper()}]",
            font=("Segoe UI", 9, "bold"),
            bg=t["misora_pink"],
            fg=accent_fg,
            activebackground=t["misora_pink_hover"],
            activeforeground=accent_hover_fg,
            relief="flat",
            padx=10,
            pady=4,
            cursor="hand2",
            command=self._commit_single_color,
        )
        self.btn_insert_single.pack(side="left", padx=(0, 6))

        self.btn_insert_grad = tk.Button(
            act_bar,
            text="Insert Gradient [1-2]",
            font=("Segoe UI", 9, "bold"),
            bg=t["bg_editor"],
            fg=editor_fg,
            activebackground=t["highlight_bg"],
            activeforeground=best_contrast_fg(t["highlight_bg"]),
            relief="solid",
            bd=1,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self._commit_gradient_color,
        )
        self.btn_insert_grad.pack(side="left")

        ttk.Button(act_bar, text="Close", style="TButton", command=self._on_close).pack(side="right")

    def _select_stop(self, stop_idx: int) -> None:
        self.active_stop = stop_idx
        hex_c = self.stop_colors[stop_idx]
        r = int(hex_c[1:3], 16) / 255.0
        g = int(hex_c[3:5], 16) / 255.0
        b = int(hex_c[5:7], 16) / 255.0
        self._h, self._s, self._v = colorsys.rgb_to_hsv(r, g, b)
        self._render_sv_map()
        self._sync_ui_from_hsv()

    def _render_hue_bar(self) -> None:
        w, h = self.HUE_W, self.HUE_H
        if Image is not None and ImageTk is not None:
            raw = bytearray(w * h * 3)
            h_denom = max(1, h - 1)
            idx = 0
            for y in range(h):
                hue = y / h_denom
                r, g, b = colorsys.hsv_to_rgb(hue, 1.0, 1.0)
                rb = int(r * 255)
                gb = int(g * 255)
                bb = int(b * 255)
                for _ in range(w):
                    raw[idx] = rb
                    raw[idx + 1] = gb
                    raw[idx + 2] = bb
                    idx += 3
            im = Image.frombytes("RGB", (w, h), bytes(raw))
            img = ImageTk.PhotoImage(im, master=self)
        else:
            img = tk.PhotoImage(master=self, width=w, height=h)
            rows: List[str] = []
            for y in range(h):
                hue = y / max(1, h - 1)
                r, g, b = colorsys.hsv_to_rgb(hue, 1.0, 1.0)
                hx = f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"
                rows.append("{" + " ".join([hx] * w) + "}")
            img.put(" ".join(rows))
        self._hue_photo = img
        self.canvas_hue.image = img
        self.canvas_hue.delete("all")
        self.canvas_hue.create_image(0, 0, anchor="nw", image=img)

    def _render_sv_map(self) -> None:
        w, h = self.SV_W, self.SV_H
        hue = self._h
        if Image is not None and ImageTk is not None:
            raw = bytearray(w * h * 3)
            w_denom = max(1, w - 1)
            h_denom = max(1, h - 1)
            idx = 0
            for y in range(h):
                v = 1.0 - (y / h_denom)
                for x in range(w):
                    s = x / w_denom
                    r, g, b = colorsys.hsv_to_rgb(hue, s, v)
                    raw[idx] = int(r * 255)
                    raw[idx + 1] = int(g * 255)
                    raw[idx + 2] = int(b * 255)
                    idx += 3
            im = Image.frombytes("RGB", (w, h), bytes(raw))
            img = ImageTk.PhotoImage(im, master=self)
        else:
            img = tk.PhotoImage(master=self, width=w, height=h)
            rows = []
            w_denom = max(1, w - 1)
            h_denom = max(1, h - 1)
            for y in range(h):
                v = 1.0 - (y / h_denom)
                row_colors: List[str] = []
                for x in range(w):
                    s = x / w_denom
                    r, g, b = colorsys.hsv_to_rgb(hue, s, v)
                    row_colors.append(f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}")
                rows.append("{" + " ".join(row_colors) + "}")
            img.put(" ".join(rows))
        self._sv_photo = img
        self.canvas_sv.image = img
        self.canvas_sv.delete("all")
        self.canvas_sv.create_image(0, 0, anchor="nw", image=img)

    def _render_gradient_preview(self) -> None:
        w, h = 46, 34
        c1, c2 = self.stop_colors[0], self.stop_colors[1]
        r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
        r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
        if Image is not None and ImageTk is not None:
            raw = bytearray(w * h * 3)
            denom = max(1, h - 1)
            idx = 0
            for y in range(h):
                t = y / denom
                r = int(r1 + (r2 - r1) * t)
                g = int(g1 + (g2 - g1) * t)
                b = int(b1 + (b2 - b1) * t)
                for _ in range(w):
                    raw[idx] = r
                    raw[idx + 1] = g
                    raw[idx + 2] = b
                    idx += 3
            im = Image.frombytes("RGB", (w, h), bytes(raw))
            img = ImageTk.PhotoImage(im, master=self)
        else:
            img = tk.PhotoImage(master=self, width=w, height=h)
            rows = []
            denom = max(1, h - 1)
            for y in range(h):
                t = y / denom
                r = int(r1 + (r2 - r1) * t)
                g = int(g1 + (g2 - g1) * t)
                b = int(b1 + (b2 - b1) * t)
                hx = f"#{r:02x}{g:02x}{b:02x}"
                rows.append("{" + " ".join([hx] * w) + "}")
            img.put(" ".join(rows))
        self._grad_photo = img
        self.canvas_grad_preview.image = img
        self.canvas_grad_preview.delete("all")
        self.canvas_grad_preview.create_image(0, 0, anchor="nw", image=img)

    def _sync_ui_from_hsv(self) -> None:
        t = self.theme
        r_f, g_f, b_f = colorsys.hsv_to_rgb(self._h, self._s, self._v)
        r_i, g_i, b_i = int(round(r_f * 255)), int(round(g_f * 255)), int(round(b_f * 255))
        hex_c = f"#{r_i:02x}{g_i:02x}{b_i:02x}"
        self.stop_colors[self.active_stop] = hex_c

        cx = int(round(self._s * (self.SV_W - 1)))
        cy = int(round((1.0 - self._v) * (self.SV_H - 1)))
        self.canvas_sv.delete("cursor")
        ring_color = best_contrast_fg(hex_c)
        self.canvas_sv.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, outline=ring_color, width=2, tags="cursor")

        hy = int(round(self._h * (self.HUE_H - 1)))
        self.canvas_hue.delete("cursor")
        self.canvas_hue.create_rectangle(0, max(0, hy - 2), self.HUE_W, min(self.HUE_H, hy + 2), outline="#ffffff", width=2, tags="cursor")

        self.lbl_swatch_active.configure(bg=hex_c)
        self.var_hex.set(hex_c.upper())
        self.lbl_rgb.configure(text=f"RGB: {r_i}, {g_i}, {b_i}")
        self._render_gradient_preview()

        accent_fg = best_contrast_fg(t["misora_pink"])
        inactive_fg = best_contrast_fg(t["bg_editor"], t["fg_text"], "#ffffff")
        if self.active_stop == 0:
            self.btn_stop0.configure(bg=t["misora_pink"], fg=accent_fg)
            self.btn_stop1.configure(bg=t["bg_editor"], fg=inactive_fg)
        else:
            self.btn_stop0.configure(bg=t["bg_editor"], fg=inactive_fg)
            self.btn_stop1.configure(bg=t["misora_pink"], fg=accent_fg)

        c0_code = self.stop_colors[0][1:].upper()
        c1_code = self.stop_colors[1][1:].upper()
        self.btn_insert_single.configure(text=f"Insert [{c0_code}]")
        self.btn_insert_grad.configure(text=f"Insert [{c0_code}-{c1_code}]")

        self.app._set_ribbon_colors(self.stop_colors[0], self.stop_colors[1])

    def _on_sv_drag(self, event: tk.Event) -> None:
        x = max(0, min(self.SV_W - 1, event.x))
        y = max(0, min(self.SV_H - 1, event.y))
        self._s = x / max(1, self.SV_W - 1)
        self._v = 1.0 - (y / max(1, self.SV_H - 1))
        self._sync_ui_from_hsv()

    def _on_hue_drag(self, event: tk.Event) -> None:
        y = max(0, min(self.HUE_H - 1, event.y))
        self._h = y / max(1, self.HUE_H - 1)
        self._render_sv_map()
        self._sync_ui_from_hsv()

    def _set_color_hex(self, hex_str: str) -> None:
        val = hex_str.strip()
        if not val.startswith("#"):
            val = "#" + val
        if not HEX_COLOR_RE.match(val):
            return
        val = val.lower()
        r = int(val[1:3], 16) / 255.0
        g = int(val[3:5], 16) / 255.0
        b = int(val[5:7], 16) / 255.0
        self._h, self._s, self._v = colorsys.rgb_to_hsv(r, g, b)
        self._render_sv_map()
        self._sync_ui_from_hsv()

    def _on_hex_entry_commit(self, _event: Optional[tk.Event] = None) -> None:
        val = self.var_hex.get().strip()
        if not val.startswith("#"):
            val = "#" + val
        if HEX_COLOR_RE.match(val):
            self._set_color_hex(val)
        else:
            self.var_hex.set(self.stop_colors[self.active_stop].upper())

    def _toggle_eyedropper(self) -> None:
        if self._eyedropper_active:
            self._stop_eyedropper()
            return

        if sys.platform != "win32":
            self.lbl_eye_hint.configure(text="Screen eyedropper requires Windows; use map or swatches.")
            return

        self._eyedropper_active = True
        self._waiting_for_release = True
        self.btn_eyedropper.configure(
            text="Sampling... (Click)",
            bg=self.theme["misora_pink"],
            fg=best_contrast_fg(self.theme["misora_pink"]),
        )
        self.lbl_eye_hint.configure(text="Move cursor over any pixel on screen & Left-Click (Esc to cancel).")
        self._poll_eyedropper()

    def _poll_eyedropper(self) -> None:
        if not self._eyedropper_active or not self.winfo_exists():
            return

        try:
            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32

            pt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(pt))

            sampled_hex = None
            if ImageGrab is not None:
                try:
                    px = ImageGrab.grab(bbox=(pt.x, pt.y, pt.x + 1, pt.y + 1)).getpixel((0, 0))
                    sampled_hex = f"#{px[0]:02x}{px[1]:02x}{px[2]:02x}"
                except Exception:
                    pass

            if not sampled_hex:
                # Strict 64-bit safe signatures fallback
                user32.GetDC.restype = wintypes.HDC
                user32.GetDC.argtypes = [wintypes.HWND]
                user32.ReleaseDC.restype = ctypes.c_int
                user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
                gdi32.GetPixel.restype = wintypes.COLORREF
                gdi32.GetPixel.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]

                hdc = user32.GetDC(0)
                try:
                    colorref = gdi32.GetPixel(hdc, pt.x, pt.y)
                finally:
                    user32.ReleaseDC(0, hdc)

                if colorref != -1 and colorref != 0xFFFFFFFF:
                    r = colorref & 0xFF
                    g = (colorref >> 8) & 0xFF
                    b = (colorref >> 16) & 0xFF
                    sampled_hex = f"#{r:02x}{g:02x}{b:02x}"

            if sampled_hex:
                self._set_color_hex(sampled_hex)

            if user32.GetAsyncKeyState(0x1B) & 0x8000:
                self._stop_eyedropper()
                return

            mouse_down = bool(user32.GetAsyncKeyState(0x01) & 0x8000)
            if self._waiting_for_release:
                if not mouse_down:
                    self._waiting_for_release = False
            else:
                if mouse_down:
                    self._stop_eyedropper()
                    self.lift()
                    return
        except Exception:
            self._stop_eyedropper()
            return

        self._eyedropper_after_id = self.after(35, self._poll_eyedropper)

    def _stop_eyedropper(self) -> None:
        self._eyedropper_active = False
        self._waiting_for_release = False
        if self._eyedropper_after_id is not None:
            try:
                self.after_cancel(self._eyedropper_after_id)
            except Exception:
                pass
            self._eyedropper_after_id = None
        if self.winfo_exists():
            self.btn_eyedropper.configure(
                text="💧 Eyedropper",
                bg=self.theme["bg_editor"],
                fg=best_contrast_fg(self.theme["bg_editor"], self.theme["fg_text"], "#ffffff"),
            )
            self.lbl_eye_hint.configure(text="")

    def _commit_single_color(self) -> None:
        self._stop_eyedropper()
        code = self.stop_colors[0][1:].upper()
        self.app.apply_ngui_wrapper(f"[{code}]", "[-]")
        self._on_close()

    def _commit_gradient_color(self) -> None:
        self._stop_eyedropper()
        c0 = self.stop_colors[0][1:].upper()
        c1 = self.stop_colors[1][1:].upper()
        self.app.apply_ngui_wrapper(f"[{c0}-{c1}]", "[-]")
        self._on_close()

    def _on_escape(self, _event: Optional[tk.Event] = None) -> None:
        if self._eyedropper_active:
            self._stop_eyedropper()
        else:
            self._on_close()

    def _on_close(self) -> None:
        self._stop_eyedropper()
        misora_mod = sys.modules.get("misora")
        release_fn = getattr(misora_mod, "safe_grab_release", None) if misora_mod is not None else None
        if callable(release_fn):
            release_fn(self)
        else:
            try:
                if self.winfo_exists():
                    self.grab_release()
            except Exception:
                pass
        try:
            if hasattr(self, "app") and getattr(self.app, "_color_picker_win", None) is self:
                self.app._color_picker_win = None
            self._sv_photo = None
            self._hue_photo = None
            self._grad_photo = None
            if hasattr(self, "canvas_grad_preview"):
                self.canvas_grad_preview.image = None
        except Exception:
            pass
        self.destroy()




@dataclass
class _ProgressTask:
    """Represents one active background progress task in the unified status bar."""
    task_id: str
    label: str
    gen: int
    progress: float = -1.0  # <0 => indeterminate; 0.0..1.0 => determinate
    is_active: bool = True


class _ProgressTaskManager:
    """Unified status-bar progress controller (U-12 / U-13).

    Separates two thread-safe channels:
      1. O(1) lock-protected latest-progress dict (_latest_progress[task_id]) so high-frequency
         progress updates coalesce without unbounded queue growth or dropping terminal events.
      2. Dedicated reliable _lifecycle_queue for discrete start/complete/fail/cancel events.

    Workers NEVER touch Tkinter directly; only the main thread drains queues and updates widgets.
    """

    TASK_PRIORITY: Dict[str, int] = {
        "archiving_scan": 3,
        "search": 2,
        "reload_xuat": 1,
    }

    def __init__(self, app: "MisoraApp") -> None:
        self.app = app
        self._progress_lock = threading.Lock()
        self._latest_progress: Dict[str, Tuple[int, float, str]] = {}
        self._lifecycle_queue: queue.Queue = queue.Queue()
        self._active_tasks: Dict[str, _ProgressTask] = {}
        self._latest_gen: Dict[str, int] = {}
        self._cancel_events: Dict[Tuple[str, int], threading.Event] = {}
        self._poll_job: Optional[str] = None
        self._indeterminate_running: bool = False
        self._last_terminal_msg: str = ""

    # ------------------------------------------------------------------
    # Worker-safe methods (ZERO Tkinter calls)
    # ------------------------------------------------------------------
    def post_start(
        self,
        task_id: str,
        gen: int,
        label: str,
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        self._lifecycle_queue.put(("start", str(task_id), int(gen), (str(label), cancel_event)))

    def post_progress(
        self,
        task_id: str,
        gen: int,
        fraction: float,
        label: Optional[str] = None,
    ) -> None:
        with self._progress_lock:
            self._latest_progress[str(task_id)] = (
                int(gen),
                float(fraction),
                str(label) if label is not None else "",
            )

    def post_complete(self, task_id: str, gen: int, message: str = "") -> None:
        self._lifecycle_queue.put(("complete", str(task_id), int(gen), str(message)))

    def post_fail(self, task_id: str, gen: int, message: str = "") -> None:
        self._lifecycle_queue.put(("fail", str(task_id), int(gen), str(message)))

    def post_cancel(self, task_id: str, gen: int, message: str = "") -> None:
        self._lifecycle_queue.put(("cancel", str(task_id), int(gen), str(message)))

    # ------------------------------------------------------------------
    # Main-thread convenience API (thread-safe if called off main thread)
    # ------------------------------------------------------------------
    def start(
        self,
        task_id: str,
        gen: int,
        label: str,
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        self.post_start(task_id, gen, label, cancel_event=cancel_event)
        if threading.current_thread() is threading.main_thread():
            self.drain_now()

    def update(
        self,
        task_id: str,
        gen: int,
        fraction: float,
        label: Optional[str] = None,
    ) -> None:
        self.post_progress(task_id, gen, fraction, label=label)
        if threading.current_thread() is threading.main_thread():
            self.drain_now()

    def complete(self, task_id: str, gen: int, message: str = "") -> None:
        self.post_complete(task_id, gen, message=message)
        if threading.current_thread() is threading.main_thread():
            self.drain_now()

    def fail(self, task_id: str, gen: int, message: str = "") -> None:
        self.post_fail(task_id, gen, message=message)
        if threading.current_thread() is threading.main_thread():
            self.drain_now()

    def cancel(self, task_id: str, gen: int, message: str = "") -> None:
        self.post_cancel(task_id, gen, message=message)
        if threading.current_thread() is threading.main_thread():
            self.drain_now()

    def _ensure_polling(self) -> None:
        if (
            self._poll_job is None
            and not getattr(self.app, "_destroyed", False)
            and self.app.winfo_exists()
        ):
            try:
                self._poll_job = self.app.after(40, self._poll)
            except Exception:
                self._poll_job = None

    def _poll(self) -> None:
        self._poll_job = None
        if getattr(self.app, "_destroyed", False) or not self.app.winfo_exists():
            return
        self.drain_now()
        if self._active_tasks or not self._lifecycle_queue.empty():
            self._ensure_polling()

    def drain_now(self) -> None:
        """Process all queued lifecycle events and coalesced progress on the Tk main thread."""
        if getattr(self.app, "_destroyed", False) or not self.app.winfo_exists():
            return

        # 1. Drain discrete reliable lifecycle events (never dropped)
        while True:
            try:
                kind, task_id, gen, payload = self._lifecycle_queue.get_nowait()
            except queue.Empty:
                break

            prev_latest = self._latest_gen.get(task_id, -1)
            if kind == "start":
                if gen < prev_latest:
                    continue
                self._latest_gen[task_id] = gen
                label, cancel_ev = payload
                if cancel_ev is not None:
                    self._cancel_events[(task_id, gen)] = cancel_ev
                self._active_tasks[task_id] = _ProgressTask(
                    task_id=task_id,
                    label=label,
                    gen=gen,
                    progress=-1.0,
                    is_active=True,
                )
            elif kind in ("complete", "fail", "cancel"):
                if gen < prev_latest:
                    continue
                cur_task = self._active_tasks.get(task_id)
                if cur_task is not None and cur_task.gen != gen:
                    if gen < cur_task.gen:
                        continue
                if kind == "cancel":
                    cev = self._cancel_events.get((task_id, gen))
                    if cev is not None:
                        try:
                            cev.set()
                        except Exception:
                            pass
                self._cancel_events.pop((task_id, gen), None)
                self._active_tasks.pop(task_id, None)
                with self._progress_lock:
                    prog_entry = self._latest_progress.get(task_id)
                    if prog_entry is not None and prog_entry[0] <= gen:
                        self._latest_progress.pop(task_id, None)
                if payload:
                    self._last_terminal_msg = str(payload)

        # 2. Apply coalesced latest progress snapshot (O(1) per task_id)
        with self._progress_lock:
            snap = dict(self._latest_progress)
            # Prune entries belonging to inactive tasks with older/equal generation
            for tid, (pgen, _frac, _lbl) in list(self._latest_progress.items()):
                cur_task = self._active_tasks.get(tid)
                if cur_task is None or pgen < cur_task.gen:
                    self._latest_progress.pop(tid, None)

        for tid, (pgen, frac, lbl) in snap.items():
            cur_task = self._active_tasks.get(tid)
            if cur_task is not None and cur_task.gen == pgen:
                cur_task.progress = frac
                if lbl:
                    cur_task.label = lbl

        self._refresh_display()
        if self._active_tasks:
            self._ensure_polling()

    def _refresh_display(self) -> None:
        if getattr(self.app, "_destroyed", False) or not self.app.winfo_exists():
            return
        bar = getattr(self.app, "status_progress_bar", None)
        lbl = getattr(self.app, "lbl_status", None)

        if self._active_tasks:
            top = max(
                self._active_tasks.values(),
                key=lambda t: (self.TASK_PRIORITY.get(t.task_id, 0), t.gen),
            )
            n_active = len(self._active_tasks)
            prefix = f"[{n_active} active] " if n_active > 1 else ""
            if lbl is not None and lbl.winfo_exists():
                lbl.config(text=f"{prefix}{top.label}")
            if bar is not None and bar.winfo_exists():
                if not bar.winfo_manager():
                    pack_kw: Dict[str, Any] = {"side": "left", "padx": (4, 8), "pady": 4}
                    if lbl is not None and lbl.winfo_exists() and lbl.winfo_manager():
                        pack_kw["after"] = lbl
                    bar.pack(**pack_kw)
                if top.progress < 0:
                    if str(bar.cget("mode")) != "indeterminate":
                        bar.config(mode="indeterminate")
                    if not self._indeterminate_running:
                        bar.start(12)
                        self._indeterminate_running = True
                else:
                    if self._indeterminate_running:
                        bar.stop()
                        self._indeterminate_running = False
                    if str(bar.cget("mode")) != "determinate":
                        bar.config(mode="determinate")
                    bar["value"] = max(0.0, min(100.0, top.progress * 100.0))
        else:
            if bar is not None and bar.winfo_exists():
                if self._indeterminate_running:
                    try:
                        bar.stop()
                    except Exception:
                        pass
                    self._indeterminate_running = False
                bar["value"] = 0
                if bar.winfo_manager():
                    bar.pack_forget()
            if self._last_terminal_msg and lbl is not None and lbl.winfo_exists():
                lbl.config(text=self._last_terminal_msg)
                self._last_terminal_msg = ""

    def shutdown(self) -> None:
        if self._poll_job is not None:
            try:
                self.app.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None
        if self._indeterminate_running:
            bar = getattr(self.app, "status_progress_bar", None)
            if bar is not None:
                try:
                    if bar.winfo_exists():
                        bar.stop()
                except Exception:
                    pass
            self._indeterminate_running = False
        for cev in list(self._cancel_events.values()):
            try:
                cev.set()
            except Exception:
                pass
        self._cancel_events.clear()
        self._active_tasks.clear()
        with self._progress_lock:
            self._latest_progress.clear()
        while True:
            try:
                self._lifecycle_queue.get_nowait()
            except queue.Empty:
                break
