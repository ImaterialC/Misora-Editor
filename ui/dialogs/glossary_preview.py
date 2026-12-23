#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Glossary-specific response review & route selection dialogs for Glossary v4.

Zero module-scope `import misora`; resolves legacy host symbols via `ui.legacy_seam`.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Optional

from assets.icon import THEME, apply_window_icon
from core.glossary_v4.desktop import ResponseVerificationResult
from ui.dialogs.common import DIALOGUE_MAX_DIGITS, DIALOGUE_MAX_LINES, safe_grab_release
from ui.legacy_seam import resolve_legacy_callable
from ui.theme_utils import (
    _ensure_wcag_fg,
    best_contrast_fg,
    wcag_relative_luminance,
)


class GlossaryResponsePreviewDialog(tk.Toplevel):
    """Review dialog for verified Glossary v4 sparse responses (DL-04 / DL-07)."""

    def __init__(
        self,
        parent: Any,
        verification: ResponseVerificationResult,
        *,
        source_label: str = "Glossary Response",
        auto_word_wrap: bool = False,
        reverify_fn: Optional[Callable[[bool], ResponseVerificationResult]] = None,
    ) -> None:
        super().__init__(parent)
        self.app = parent
        self.verification = verification
        self.source_label = source_label
        self.reverify_fn = reverify_fn
        self.confirmed: bool = False
        self.auto_word_wrap: bool = bool(auto_word_wrap)

        self.title(f"Glossary Response Review — {source_label}")
        self.geometry("920x660")
        self.minsize(740, 500)
        self.transient(parent)
        try:
            self.grab_set()
        except Exception:
            pass

        theme = getattr(parent, "theme", THEME)
        self.configure(bg=theme.get("bg_panel", "#1e1e26"))
        try:
            resolve_legacy_callable("apply_window_icon", apply_window_icon)(self)
        except Exception:
            pass

        self.var_auto_word_wrap = tk.BooleanVar(master=self, value=self.auto_word_wrap)
        self._btn_apply: Optional[tk.Button] = None
        self._lbl_summary: Optional[tk.Label] = None
        self._txt_diag: Optional[tk.Text] = None
        self.tree: Optional[ttk.Treeview] = None

        self._build_ui(theme)
        self._refresh_content()

        self.update_idletasks()
        try:
            px = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
            py = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
            self.geometry(f"+{max(0, px)}+{max(0, py)}")
        except Exception:
            pass

        self.protocol("WM_DELETE_WINDOW", self.on_cancel)
        self.bind("<Escape>", lambda _e=None: self.on_cancel())

    def _build_ui(self, theme: dict[str, str]) -> None:
        bg_panel = theme.get("bg_panel", "#1e1e26")
        bg_editor = theme.get("bg_editor", "#181820")
        accent = theme.get("misora_pink", "#ff7da7")
        fg_panel = _ensure_wcag_fg(theme.get("fg_text", "#f0f0f5"), bg_panel, min_ratio=4.5)
        fg_editor = _ensure_wcag_fg(theme.get("fg_text", "#f0f0f5"), bg_editor, min_ratio=4.5)
        is_light = wcag_relative_luminance(bg_panel) >= 0.5
        btn_apply_bg = theme.get("accent_blue", "#4b7bec")
        btn_apply_fg = best_contrast_fg(btn_apply_bg, "#14141a", "#ffffff")

        container = tk.Frame(self, bg=bg_panel, padx=14, pady=10)
        container.pack(fill="both", expand=True)

        hdr = tk.Frame(container, bg=bg_panel)
        hdr.pack(fill="x", pady=(0, 6))

        tk.Label(
            hdr,
            text=f"Glossary v4 Response Review — {self.source_label}",
            font=("Segoe UI", 12, "bold"),
            bg=bg_panel,
            fg=accent,
            anchor="w",
        ).pack(anchor="w")

        self._lbl_summary = tk.Label(
            hdr,
            text="",
            font=("Segoe UI", 9),
            bg=bg_panel,
            fg=fg_panel,
            justify="left",
            anchor="w",
        )
        self._lbl_summary.pack(anchor="w", pady=(3, 0))

        opts = tk.Frame(container, bg=bg_panel)
        opts.pack(fill="x", pady=(4, 6))
        ttk.Checkbutton(
            opts,
            text=f"Auto Word Wrap restored lines to {DIALOGUE_MAX_DIGITS}d x {DIALOGUE_MAX_LINES}",
            variable=self.var_auto_word_wrap,
            command=self._on_wrap_toggled,
        ).pack(side="left")

        diag_bg = "#fff4e5" if is_light else "#2b2218"
        diag_fg = _ensure_wcag_fg("#5c3300" if is_light else "#ffd180", diag_bg, min_ratio=4.5)
        diag_frame = tk.Frame(container, bg=diag_bg, bd=1, relief="solid")
        diag_frame.pack(fill="x", pady=(0, 8))
        self._txt_diag = tk.Text(
            diag_frame,
            height=5,
            wrap="word",
            bg=diag_bg,
            fg=diag_fg,
            font=("Segoe UI", 9),
            bd=0,
            padx=6,
            pady=4,
            state="disabled",
        )
        self._txt_diag.pack(fill="x", expand=True)

        tree_frame = tk.Frame(container, bg=bg_editor, bd=1, relief="solid")
        tree_frame.pack(fill="both", expand=True, pady=(0, 8))

        cols = ("box", "speaker", "status", "current", "restored")
        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", selectmode="browse")
        self.tree.heading("box", text="Box #")
        self.tree.heading("speaker", text="Speaker")
        self.tree.heading("status", text="Status")
        self.tree.heading("current", text="Current Text")
        self.tree.heading("restored", text="Restored Candidate")

        self.tree.column("box", width=65, minwidth=50, anchor="center")
        self.tree.column("speaker", width=120, minwidth=80, anchor="w")
        self.tree.column("status", width=130, minwidth=95, anchor="w")
        self.tree.column("current", width=265, minwidth=140, anchor="w")
        self.tree.column("restored", width=280, minwidth=140, anchor="w")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        btn_row = tk.Frame(container, bg=bg_panel)
        btn_row.pack(fill="x", pady=(4, 0))

        self._btn_apply = tk.Button(
            btn_row,
            text="Apply Changes",
            bg=btn_apply_bg,
            fg=btn_apply_fg,
            activebackground=btn_apply_bg,
            activeforeground=btn_apply_fg,
            font=("Segoe UI", 9, "bold"),
            padx=16,
            pady=4,
            relief="raised",
            cursor="hand2",
            command=self.on_apply,
        )
        self._btn_apply.pack(side="right", padx=(8, 0))

        tk.Button(
            btn_row,
            text="Cancel",
            bg=bg_editor,
            fg=fg_editor,
            activebackground=bg_editor,
            activeforeground=fg_editor,
            font=("Segoe UI", 9),
            padx=14,
            pady=4,
            relief="raised",
            cursor="hand2",
            command=self.on_cancel,
        ).pack(side="right")

    def _on_wrap_toggled(self) -> None:
        if self.reverify_fn is not None:
            self.verification = self.reverify_fn(bool(self.var_auto_word_wrap.get()))
        self._refresh_content()

    def _refresh_content(self) -> None:
        v = self.verification
        gen = v.generation
        total_exported = len(gen.exported_targets) if gen is not None else 0
        remaining_total = len(gen.remaining_target_uids) if gen is not None else 0
        requested_count = len(v.candidates)
        changed_count = len(v.changed_candidates)
        noop_count = len(v.noop_candidates)
        unrequested_count = max(0, remaining_total - requested_count)

        if self._lbl_summary is not None:
            if not v.ok:
                summary = f"Verification FAILED ({len(v.hard_errors)} hard error(s)) — Apply disabled."
            else:
                summary = (
                    f"Requested: {requested_count} (of {total_exported} exported, {unrequested_count} remaining unrequested)  |  "
                    f"Changed: {changed_count}  |  No-op (kept): {noop_count}  |  "
                    f"Soft flags: {len(v.soft_flags)}  |  Advisories: {len(v.avoid_warnings)}"
                )
            self._lbl_summary.configure(text=summary)

        if self._txt_diag is not None:
            lines = []
            if v.hard_errors:
                lines.append("HARD ERRORS (must resolve before Apply):")
                lines.extend(f"  - {e}" for e in v.hard_errors)
            if v.soft_flags:
                lines.append("REVIEW REQUIRED (Soft Flags):")
                lines.extend(f"  - {s}" for s in v.soft_flags)
            if v.avoid_warnings:
                lines.append("Glossary terms to review")
                lines.extend(f"  - {w}" for w in v.avoid_warnings)
            if gen is not None and v.ok:
                lines.append(f"Glossary v4 snapshot {gen.digest[:12]} · Speaker labels are unverified. "
                             "No voice guidance or speaker exemptions were used.")
                for candidate in v.candidates:
                    source = candidate.source
                    target = gen.exported_targets[source.address]
                    if target.unconfirmed:
                        lines.append(f"Box #{source.address} · Context unconfirmed, left unmasked: "
                                     + ", ".join(target.unconfirmed))
                    if len(source.segments) > 1 and not candidate.is_noop:
                        lines.append(f"Box #{source.address} · Translation goes in the first nonblank segment. "
                                     "Internal pause placement may change.")
            if unrequested_count > 0 and v.ok:
                lines.append(
                    f"Omitted targets: {unrequested_count} unrequested box(es) remain outstanding for later paste."
                )
            if noop_count > 0 and v.ok:
                lines.append(
                    f"No-op targets: {noop_count} unchanged box(es) will not create an Undo entry and remain outstanding."
                )
            if not lines:
                lines.append("All placeholder, protected markup, and guardrail checks passed.")
            self._txt_diag.configure(state="normal")
            self._txt_diag.delete("1.0", "end")
            self._txt_diag.insert("1.0", "\n".join(lines))
            self._txt_diag.configure(state="disabled")

        if self.tree is not None:
            for item in self.tree.get_children():
                self.tree.delete(item)
            for cand in v.candidates:
                if cand.is_noop:
                    st = "No-op (kept)"
                elif cand.report.status == "soft_flag":
                    st = "Soft Flag (Review)"
                elif cand.report.avoid_warnings:
                    st = "Pass (Advisory)"
                else:
                    st = "Pass (Changed)"
                cur_prev = " ".join(cand.source.text.splitlines())[:80]
                new_prev = " ↵ ".join(cand.wrapped_text.splitlines())[:80]
                spk = cand.source.speaker or "(narration)"
                self.tree.insert(
                    "",
                    "end",
                    values=(f"Box {cand.source.address}", spk, st, cur_prev, new_prev),
                )

        if self._btn_apply is not None:
            can_apply = bool(v.ok)
            self._btn_apply.configure(
                state="normal" if can_apply else "disabled",
                text="Apply Changed Boxes" if changed_count > 0 else "Acknowledge (No Changes)",
            )

    def on_apply(self) -> None:
        if not self.verification.ok:
            return
        self.auto_word_wrap = bool(self.var_auto_word_wrap.get())
        self.confirmed = True
        safe_grab_release(self)
        self.destroy()

    def on_cancel(self) -> None:
        self.confirmed = False
        safe_grab_release(self)
        self.destroy()


def ask_glossary_or_ordinary_route(
    parent: Any,
    *,
    source_label: str = "Clipboard / Script",
) -> str:
    """Require an explicit route choice when an active session exists and text has no envelope.

    Returns: 'glossary' | 'ordinary' | 'cancel'
    """
    dlg = tk.Toplevel(parent)
    dlg.title("Choose Paste Route (Glossary Session Active)")
    dlg.resizable(False, False)
    dlg.transient(parent)
    theme = getattr(parent, "theme", THEME)
    bg_panel = theme.get("bg_panel", "#1e1e26")
    bg_editor = theme.get("bg_editor", "#181820")
    fg_panel = _ensure_wcag_fg(theme.get("fg_text", "#f0f0f5"), bg_panel, min_ratio=4.5)
    fg_editor = _ensure_wcag_fg(theme.get("fg_text", "#f0f0f5"), bg_editor, min_ratio=4.5)
    accent = theme.get("misora_pink", "#ff7da7")
    dlg.configure(bg=bg_panel)
    try:
        resolve_legacy_callable("apply_window_icon", apply_window_icon)(dlg)
    except Exception:
        pass

    choice = ["cancel"]
    frm = tk.Frame(dlg, bg=bg_panel, padx=16, pady=14)
    frm.pack(fill="both", expand=True)

    tk.Label(
        frm,
        text="An active Glossary v4 export session exists, but the incoming text has no GLOSS-SESSION envelope.",
        font=("Segoe UI", 10, "bold"),
        bg=bg_panel,
        fg=accent,
        wraplength=440,
        justify="left",
    ).pack(anchor="w", pady=(0, 6))
    tk.Label(
        frm,
        text=(
            f"Source: {source_label}\n"
            "Token-free ordinary text cannot be distinguished from an envelope-stripped AI response.\n"
            "Choose how to process this input:"
        ),
        font=("Segoe UI", 9),
        bg=bg_panel,
        fg=fg_panel,
        wraplength=440,
        justify="left",
    ).pack(anchor="w", pady=(0, 12))

    btn_bar = tk.Frame(frm, bg=bg_panel)
    btn_bar.pack(fill="x")

    def _pick(val: str) -> None:
        choice[0] = val
        safe_grab_release(dlg)
        dlg.destroy()

    tk.Button(
        btn_bar,
        text="Validate as Glossary Response",
        bg=accent,
        fg=best_contrast_fg(accent, "#14141a", "#ffffff"),
        font=("Segoe UI", 9, "bold"),
        padx=10,
        pady=4,
        command=lambda: _pick("glossary"),
    ).pack(side="left", padx=(0, 8))

    tk.Button(
        btn_bar,
        text="Paste Ordinary Script",
        bg=bg_editor,
        fg=fg_editor,
        font=("Segoe UI", 9),
        padx=10,
        pady=4,
        command=lambda: _pick("ordinary"),
    ).pack(side="left", padx=(0, 8))

    tk.Button(
        btn_bar,
        text="Cancel",
        bg=bg_editor,
        fg=fg_editor,
        font=("Segoe UI", 9),
        padx=10,
        pady=4,
        command=lambda: _pick("cancel"),
    ).pack(side="right")

    dlg.protocol("WM_DELETE_WINDOW", lambda: _pick("cancel"))
    dlg.bind("<Escape>", lambda _e=None: _pick("cancel"))
    dlg.update_idletasks()
    try:
        px = parent.winfo_rootx() + (parent.winfo_width() - dlg.winfo_width()) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - dlg.winfo_height()) // 2
        dlg.geometry(f"+{max(0, px)}+{max(0, py)}")
    except Exception:
        pass
    try:
        dlg.grab_set()
        dlg.focus_set()
        parent.wait_window(dlg)
    except Exception:
        pass
    return choice[0]
