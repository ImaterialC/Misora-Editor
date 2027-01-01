#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Modal confirmation dialog for PA-04 Experimental Continuation Box insertion.

Contract Lock: Issue #38 (#issuecomment-7556953059).
Zero module-scope `import misora`; resolves legacy host symbols via `ui.legacy_seam`.
"""
from __future__ import annotations

import tkinter as tk
from typing import Any, Sequence, Tuple

from assets.icon import THEME, apply_window_icon
from ui.dialogs.common import safe_grab_release
from ui.geometry import sanitize_window_geometry
from ui.modal_grab import acquire_modal
from ui.legacy_seam import resolve_legacy_callable, resolve_legacy_symbol
from ui.theme_utils import (
    _ensure_wcag_fg,
    _wcag_muted_fg,
    best_contrast_fg,
    is_light_theme,
)


def _compute_dialog_palette(theme: dict[str, str]) -> dict[str, str]:
    """Build WCAG >= 4.5 contrast-verified colors for Light and Dark themes."""
    _best = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
    bg_main = theme.get("bg_dark", "#14141a")
    bg_panel = theme.get("bg_panel", "#1e1e26")
    bg_editor = theme.get("bg_editor", "#181820")
    border = theme.get("border", "#30303e")
    accent = theme.get("misora_pink", "#ff7da7")
    is_light = is_light_theme(bg_main)

    fg_main = _ensure_wcag_fg(theme.get("fg_text", "#f0f0f5"), bg_main, min_ratio=4.5)
    fg_panel = _ensure_wcag_fg(theme.get("fg_text", "#f0f0f5"), bg_panel, min_ratio=4.5)
    fg_muted = _wcag_muted_fg(
        theme.get("fg_muted", "#9898a8"), bg_panel, fg_panel, min_ratio=4.5
    )
    fg_main_muted = _wcag_muted_fg(
        theme.get("fg_muted", "#9898a8"), bg_main, fg_main, min_ratio=4.5
    )
    badge_fg = _best(accent, "#14141a", "#ffffff")

    if is_light:
        hazard_bg = "#fff3e0"
        hazard_border = "#c76a00"
        hazard_title_fg = _ensure_wcag_fg("#8a3b00", hazard_bg, min_ratio=4.5)
        hazard_body_fg = _ensure_wcag_fg("#221833", hazard_bg, min_ratio=4.5)
        safe_bg = "#eef6f0"
        safe_border = "#2e7d32"
        safe_fg = _ensure_wcag_fg("#1b5e20", safe_bg, min_ratio=4.5)
        cancel_bg = "#e8e3f2"
        cancel_active_bg = "#dcd3ec"
        confirm_bg = "#7b42bc"
        confirm_active_bg = "#612ea0"
    else:
        hazard_bg = "#2c2016"
        hazard_border = "#f5c26b"
        hazard_title_fg = _ensure_wcag_fg("#ffd180", hazard_bg, min_ratio=4.5)
        hazard_body_fg = _ensure_wcag_fg("#f5efe6", hazard_bg, min_ratio=4.5)
        safe_bg = "#192820"
        safe_border = "#6ad18a"
        safe_fg = _ensure_wcag_fg("#9be8b4", safe_bg, min_ratio=4.5)
        cancel_bg = "#2b2b38"
        cancel_active_bg = "#383848"
        confirm_bg = accent
        confirm_active_bg = theme.get("misora_pink_active", "#e05a87")

    cancel_fg = _best(cancel_bg, "#14141a", "#ffffff")
    confirm_fg = _best(confirm_bg, "#14141a", "#ffffff")

    return {
        "bg_main": bg_main,
        "bg_panel": bg_panel,
        "bg_editor": bg_editor,
        "border": border,
        "accent": accent,
        "badge_fg": badge_fg,
        "fg_main": fg_main,
        "fg_panel": fg_panel,
        "fg_muted": fg_muted,
        "fg_main_muted": fg_main_muted,
        "hazard_bg": hazard_bg,
        "hazard_border": hazard_border,
        "hazard_title_fg": hazard_title_fg,
        "hazard_body_fg": hazard_body_fg,
        "safe_bg": safe_bg,
        "safe_border": safe_border,
        "safe_fg": safe_fg,
        "cancel_bg": cancel_bg,
        "cancel_active_bg": cancel_active_bg,
        "cancel_fg": cancel_fg,
        "confirm_bg": confirm_bg,
        "confirm_active_bg": confirm_active_bg,
        "confirm_fg": confirm_fg,
    }


class ContinuationWarningDialog(tk.Toplevel):
    """Synchronous experimental confirmation modal for PA-04 Continuation Box insertion."""

    def __init__(
        self,
        parent: Any,
        *,
        source_box_idx: int,
        total_boxes: int,
        hazards: Sequence[str] = (),
        speaker: str = "",
        kind: str = "print",
        auto_grab: bool = True,
    ) -> None:
        super().__init__(parent)
        self.parent: Any = parent
        self.confirmed: bool = False
        self.skip_session: bool = False
        self.hazards: Tuple[str, ...] = tuple(str(h) for h in hazards if str(h).strip())

        self.title("Insert Continuation Box (Experimental)")
        self.resizable(True, True)
        self.transient(parent)
        resolve_legacy_callable("apply_window_icon", apply_window_icon)(self)

        default_theme = resolve_legacy_symbol("THEME", THEME)
        t = dict(getattr(parent, "theme", None) or default_theme)
        self.palette = _compute_dialog_palette(t)
        p = self.palette
        self.configure(bg=p["bg_main"])

        # Top experimental header strip
        header = tk.Frame(self, bg=p["bg_panel"], padx=14, pady=10, highlightthickness=1, highlightbackground=p["border"])
        header.pack(fill="x", padx=12, pady=(12, 8))

        badge_row = tk.Frame(header, bg=p["bg_panel"])
        badge_row.pack(fill="x")
        self.lbl_badge = tk.Label(
            badge_row,
            text="EXPERIMENTAL",
            bg=p["accent"],
            fg=p["badge_fg"],
            font=("Segoe UI", 8, "bold"),
            padx=7,
            pady=2,
        )
        self.lbl_badge.pack(side="left")

        self.lbl_title = tk.Label(
            badge_row,
            text="Insert Continuation Dialogue Box",
            bg=p["bg_panel"],
            fg=p["fg_panel"],
            font=("Segoe UI", 11, "bold"),
            anchor="w",
        )
        self.lbl_title.pack(side="left", padx=(8, 0), fill="x", expand=True)

        actor_desc = f"Speaker: {speaker}" if (kind == "print" and speaker) else "Narration (tag #35)"
        self.lbl_context = tk.Label(
            header,
            text=(
                f"After Dialogue Box #{source_box_idx + 1} ({actor_desc})  "
                f"→  New Box #{source_box_idx + 2} (audio/lip-sync cues stripped)"
            ),
            bg=p["bg_panel"],
            fg=p["fg_muted"],
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=520,
        )
        self.lbl_context.pack(fill="x", pady=(6, 0))

        # Core risk & format contract summary
        risk_card = tk.Frame(
            self,
            bg=p["bg_panel"],
            padx=12,
            pady=10,
            highlightthickness=1,
            highlightbackground=p["border"],
        )
        risk_card.pack(fill="x", padx=12, pady=(0, 8))

        risk_lines = [
            "• Priconne Runtime Freeze Risk: Inserting a new dialogue box changes ADV script structure and may cause dialogue desync or a client freeze in Princess Connect! Re:Dive.",
            "• Backup Recommended: Keep a backup copy of the original .unity3d bundle or script before patching or testing in-game.",
            f"• CSIF Block-Count Shift ({total_boxes} → {total_boxes + 1}): Total dialogue blocks increase from {total_boxes} to {total_boxes + 1}; re-importing older {total_boxes}-block CSIF scripts will not align.",
            '• Empty-Text Serialization (DEF-01): The new box starts blank ("") and serializes as a single ASCII space (" ") in binary ADV (\\e in v2) until you enter text.',
        ]
        self.lbl_risk = tk.Label(
            risk_card,
            text="\n".join(risk_lines),
            bg=p["bg_panel"],
            fg=p["fg_panel"],
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=520,
        )
        self.lbl_risk.pack(fill="x")

        # Nearby ADV control-flow hazard panel
        if self.hazards:
            self.hazard_frame = tk.Frame(
                self,
                bg=p["hazard_bg"],
                padx=12,
                pady=9,
                highlightthickness=1,
                highlightbackground=p["hazard_border"],
            )
            self.hazard_frame.pack(fill="x", padx=12, pady=(0, 8))

            self.lbl_hazard_title = tk.Label(
                self.hazard_frame,
                text=f"⚠ Detected Nearby ADV Control-Flow Hazards ({len(self.hazards)})",
                bg=p["hazard_bg"],
                fg=p["hazard_title_fg"],
                font=("Segoe UI", 9, "bold"),
                anchor="w",
                justify="left",
                wraplength=520,
            )
            self.lbl_hazard_title.pack(fill="x")

            hazard_text = "\n".join(f"• {item}" for item in self.hazards)
            self.lbl_hazard_body = tk.Label(
                self.hazard_frame,
                text=hazard_text,
                bg=p["hazard_bg"],
                fg=p["hazard_body_fg"],
                font=("Segoe UI", 9),
                anchor="w",
                justify="left",
                wraplength=520,
            )
            self.lbl_hazard_body.pack(fill="x", pady=(4, 0))
        else:
            self.hazard_frame = tk.Frame(
                self,
                bg=p["safe_bg"],
                padx=12,
                pady=8,
                highlightthickness=1,
                highlightbackground=p["safe_border"],
            )
            self.hazard_frame.pack(fill="x", padx=12, pady=(0, 8))

            self.lbl_hazard_title = tk.Label(
                self.hazard_frame,
                text=f"No adjacent ADV control-flow hazards detected around Box #{source_box_idx + 1}.",
                bg=p["safe_bg"],
                fg=p["safe_fg"],
                font=("Segoe UI", 9, "bold"),
                anchor="w",
                justify="left",
                wraplength=520,
            )
            self.lbl_hazard_title.pack(fill="x")
            self.lbl_hazard_body = None

        # Session-only skip checkbox (never persisted to misora_config.json)
        self.var_skip_session = tk.BooleanVar(master=self, value=False)
        opt_frame = tk.Frame(self, bg=p["bg_main"], padx=12)
        opt_frame.pack(fill="x", pady=(0, 6))

        self.chk_skip_session = tk.Checkbutton(
            opt_frame,
            text="Don't warn again this session (not saved to config; hazards still warn)",
            variable=self.var_skip_session,
            bg=p["bg_main"],
            fg=p["fg_main"],
            activebackground=p["bg_main"],
            activeforeground=p["fg_main"],
            selectcolor=p["bg_editor"],
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=520,
        )
        self.chk_skip_session.pack(fill="x")

        # Footer action bar
        btn_bar = tk.Frame(self, bg=p["bg_main"], padx=12, pady=4)
        btn_bar.pack(fill="x", pady=(0, 8))

        self.btn_confirm = tk.Button(
            btn_bar,
            text="Insert Continuation Box",
            command=self._on_confirm,
            bg=p["confirm_bg"],
            fg=p["confirm_fg"],
            activebackground=p["confirm_active_bg"],
            activeforeground=p["confirm_fg"],
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            bd=0,
            padx=14,
            pady=6,
            cursor="hand2",
        )
        self.btn_confirm.pack(side="right", padx=(8, 0))

        self.btn_cancel = tk.Button(
            btn_bar,
            text="Cancel",
            command=self._on_cancel,
            bg=p["cancel_bg"],
            fg=p["cancel_fg"],
            activebackground=p["cancel_active_bg"],
            activeforeground=p["cancel_fg"],
            font=("Segoe UI", 9),
            relief="flat",
            bd=0,
            padx=14,
            pady=6,
            cursor="hand2",
        )
        self.btn_cancel.pack(side="right")

        self.bind("<Escape>", lambda _e=None: self._on_cancel())
        self.protocol("WM_DELETE_WINDOW", self._on_cancel)

        self._fit_and_center(parent)
        if auto_grab:
            if not acquire_modal(self):
                return
            try:
                self.btn_cancel.focus_set()
            except Exception:
                pass

    def _fit_and_center(self, parent: Any) -> None:
        """Size cleanly to requested bounds, center on parent, and clamp within screen."""
        try:
            self.update_idletasks()
            req_w = max(560, self.winfo_reqwidth() + 8)
            req_h = max(280, self.winfo_reqheight() + 8)
            sw = max(640, self.winfo_screenwidth())
            sh = max(480, self.winfo_screenheight())
            w = min(req_w, sw - 48)
            h = min(req_h, sh - 64)
            self.minsize(min(480, w), min(240, h))
            if parent is not None and parent.winfo_exists():
                px = parent.winfo_rootx()
                py = parent.winfo_rooty()
                pw = max(parent.winfo_width(), 200)
                ph = max(parent.winfo_height(), 200)
                x = px + (pw - w) // 2
                y = py + (ph - h) // 2
            else:
                x = (sw - w) // 2
                y = (sh - h) // 2
            geometry = sanitize_window_geometry(
                f"{w}x{h}+{x}+{y}", sw, sh,
                work_area_fn=getattr(parent, "_get_monitor_work_area", None),
            )
            if geometry:
                self.geometry(geometry)
        except Exception:
            pass

    def _close(self) -> None:
        resolve_legacy_callable("safe_grab_release", safe_grab_release)(self)
        try:
            if self.winfo_exists():
                try:
                    self.unbind("<Escape>")
                except Exception:
                    pass
                try:
                    self.protocol("WM_DELETE_WINDOW", "")
                except Exception:
                    pass
                self.destroy()
        except Exception:
            pass
        self.parent = None
        self.var_skip_session = None
        self.chk_skip_session = None
        self.btn_cancel = None
        self.btn_confirm = None
        self.hazard_frame = None
        self.lbl_badge = None
        self.lbl_title = None
        self.lbl_context = None
        self.lbl_risk = None
        self.lbl_hazard_title = None
        self.lbl_hazard_body = None

    def _on_confirm(self) -> None:
        self.confirmed = True
        try:
            self.skip_session = bool(self.var_skip_session.get()) if self.var_skip_session is not None else False
        except Exception:
            self.skip_session = False
        self._close()

    def _on_cancel(self) -> None:
        self.confirmed = False
        self.skip_session = False
        self._close()


def ask_continuation_box_confirmation(
    parent: Any,
    *,
    source_box_idx: int,
    total_boxes: int,
    hazards: Sequence[str] = (),
    speaker: str = "",
    kind: str = "print",
) -> Tuple[bool, bool]:
    """Show the synchronous PA-04 confirmation dialog and return ``(confirmed, skip_session)``."""
    dlg = ContinuationWarningDialog(
        parent,
        source_box_idx=source_box_idx,
        total_boxes=total_boxes,
        hazards=hazards,
        speaker=speaker,
        kind=kind,
        auto_grab=True,
    )
    try:
        if dlg.winfo_exists():
            parent.wait_window(dlg)
    except Exception:
        dlg._on_cancel()
    confirmed = bool(dlg.confirmed)
    skip_session = bool(dlg.skip_session) if confirmed else False
    return confirmed, skip_session


__all__ = [
    "ContinuationWarningDialog",
    "ask_continuation_box_confirmation",
]
