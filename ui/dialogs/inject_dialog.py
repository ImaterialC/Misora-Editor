#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Synchronous confirmation & scope modal for safe Inject / Export workflow.

Zero module-scope `import misora`; resolves legacy host helpers via `ui.legacy_seam`.
"""
from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any, Optional, Sequence

from assets.icon import THEME, apply_window_icon
from core.inject_workflow import (
    InjectDestinationInfo,
    InjectPlan,
    OpenDocDescriptor,
    build_inject_plan,
    canonical_path_key,
    is_path_inside_redirected_resources,
    resolve_default_inject_scope,
)
from ui.dialogs.common import safe_grab_release
from ui.geometry import _get_work_area, sanitize_window_geometry
from ui.legacy_seam import resolve_legacy_callable
from ui.theme_utils import (
    _ensure_wcag_fg,
    _wcag_muted_fg,
    best_contrast_fg,
    wcag_relative_luminance,
)


def _compute_palette(theme: dict[str, str]) -> dict[str, str]:
    _best = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
    bg_main = theme.get("bg_dark", "#14141a")
    bg_panel = theme.get("bg_panel", "#1e1e26")
    bg_editor = theme.get("bg_editor", "#181820")
    border = theme.get("border", "#30303e")
    accent = theme.get("misora_pink", "#ff7da7")
    is_light = wcag_relative_luminance(bg_main) >= 0.5

    fg_main = _ensure_wcag_fg(theme.get("fg_text", "#f0f0f5"), bg_main, min_ratio=4.5)
    fg_panel = _ensure_wcag_fg(theme.get("fg_text", "#f0f0f5"), bg_panel, min_ratio=4.5)
    fg_muted = _wcag_muted_fg(
        theme.get("fg_muted", "#9898a8"), bg_panel, fg_panel, min_ratio=4.5
    )
    if is_light:
        warn_fg = _ensure_wcag_fg("#8a3b00", bg_panel, min_ratio=4.5)
        err_fg = _ensure_wcag_fg("#a61b1b", bg_panel, min_ratio=4.5)
        ok_fg = _ensure_wcag_fg("#1b5e20", bg_panel, min_ratio=4.5)
        tree_sel_bg = "#dfd2f2"
        tree_sel_fg = _best(tree_sel_bg, "#14141a", "#ffffff")
    else:
        warn_fg = _ensure_wcag_fg("#ffd180", bg_panel, min_ratio=4.5)
        err_fg = _ensure_wcag_fg("#ff8a80", bg_panel, min_ratio=4.5)
        ok_fg = _ensure_wcag_fg("#9be8b4", bg_panel, min_ratio=4.5)
        tree_sel_bg = "#50438b"
        tree_sel_fg = "#ffffff"

    return {
        "bg_main": bg_main,
        "bg_panel": bg_panel,
        "bg_editor": bg_editor,
        "border": border,
        "accent": accent,
        "fg_main": fg_main,
        "fg_panel": fg_panel,
        "fg_muted": fg_muted,
        "warn_fg": warn_fg,
        "err_fg": err_fg,
        "ok_fg": ok_fg,
        "tree_sel_bg": tree_sel_bg,
        "tree_sel_fg": tree_sel_fg,
    }


def _safe_previous_grab(parent: Any) -> Optional[tk.Widget]:
    if parent is None:
        return None
    try:
        prev = parent.grab_current()
        return prev if prev is not None and prev.winfo_exists() else None
    except Exception:
        return None


def _restore_grab(prev_grab: Optional[tk.Widget]) -> None:
    if prev_grab is None:
        return
    try:
        if prev_grab.winfo_exists():
            prev_grab.grab_set()
    except Exception:
        pass


class InjectDialog(tk.Toplevel):
    """Synchronous confirmation modal choosing Single vs All Dirty scope and destination."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        docs: Sequence[OpenDocDescriptor],
        initial_scope: Optional[str] = None,
        initial_mode: str = "destination",
        dest_info: Optional[InjectDestinationInfo] = None,
        theme: Optional[dict[str, str]] = None,
    ) -> None:
        super().__init__(parent)
        self._docs: tuple[OpenDocDescriptor, ...] = tuple(docs)
        self._dest_info: InjectDestinationInfo = dest_info or InjectDestinationInfo(
            path=None, source="unset", auto_detected=False, exists=False
        )
        self._theme: dict[str, str] = dict(theme or getattr(parent, "theme", None) or THEME)
        self._pal = _compute_palette(self._theme)
        self._prev_grab = _safe_previous_grab(parent)
        self._closed = False
        self._trace_id: Optional[str] = None
        self.result: Optional[InjectPlan] = None
        self._plan: Optional[InjectPlan] = None

        self.title("Inject to Game / Export")
        self.transient(parent)
        self.configure(bg=self._pal["bg_panel"])
        self.minsize(580, 400)
        apply_window_icon(self)

        # Compute DPI-safe initial dimensions and center within monitor work area.
        try:
            scale = float(self.tk.call("tk", "scaling"))
        except Exception:
            scale = 1.3333
        dpi_factor = max(1.0, min(1.5, scale / 1.3333))
        win_w = int(min(820, max(660, round(700 * dpi_factor))))
        win_h = int(min(640, max(480, round(520 * dpi_factor))))
        try:
            px = parent.winfo_rootx() + max(0, (parent.winfo_width() - win_w) // 2)
            py = parent.winfo_rooty() + max(0, (parent.winfo_height() - win_h) // 2)
            sw = parent.winfo_screenwidth()
            sh = parent.winfo_screenheight()
            geom = sanitize_window_geometry(
                f"{win_w}x{win_h}+{px}+{py}",
                sw,
                sh,
                work_area_fn=lambda x, y: _get_work_area(x, y, fallback_widget=parent),
            )
            self.geometry(geom or f"{win_w}x{win_h}")
        except Exception:
            self.geometry(f"{win_w}x{win_h}")

        default_scope = resolve_default_inject_scope(self._docs, requested_scope=initial_scope)
        has_any_bundle = any(d.is_bundle for d in self._docs)
        default_mode = initial_mode if initial_mode in ("destination", "in_place") else "destination"
        if not has_any_bundle:
            default_mode = "in_place"

        self._scope_var = tk.StringVar(master=self, value=default_scope)
        self._mode_var = tk.StringVar(master=self, value=default_mode)
        self._dest_var = tk.StringVar(
            master=self,
            value=str(self._dest_info.path) if self._dest_info.path is not None else "",
        )

        self._build_ui()
        self._trace_id = self._dest_var.trace_add("write", lambda *_a: self._refresh_plan())

        self.protocol("WM_DELETE_WINDOW", self._on_cancel)
        self.bind("<Escape>", self._on_cancel)
        self.bind("<Return>", self._on_return_key)

        self._refresh_plan()
        try:
            self.grab_set()
            if self._plan is not None and self._plan.can_execute:
                self._btn_confirm.focus_set()
            else:
                self._btn_browse.focus_set()
        except Exception:
            pass

    def _build_ui(self) -> None:
        pal = self._pal
        bg = pal["bg_panel"]

        # Configure local Treeview style cleanly for Light & Dark themes.
        style = ttk.Style(self)
        style.configure(
            "InjectPlan.Treeview",
            background=pal["bg_editor"],
            fieldbackground=pal["bg_editor"],
            foreground=pal["fg_panel"],
            rowheight=24,
        )
        style.map(
            "InjectPlan.Treeview",
            background=[("selected", pal["tree_sel_bg"])],
            foreground=[("selected", pal["tree_sel_fg"])],
        )

        # 1. Pack bottom action bar FIRST so buttons are never clipped at 125% DPI.
        btn_bar = tk.Frame(
            self,
            bg=bg,
            padx=14,
            pady=10,
            highlightbackground=pal["border"],
            highlightthickness=1,
        )
        btn_bar.pack(side="bottom", fill="x")

        self._btn_cancel = ttk.Button(btn_bar, text="Cancel", command=self._on_cancel)
        self._btn_cancel.pack(side="right", padx=(6, 0))
        self._btn_confirm = ttk.Button(
            btn_bar,
            text="Inject (0 files)",
            style="Pink.TButton",
            command=self._on_confirm,
        )
        self._btn_confirm.pack(side="right")

        self._lbl_notice = tk.Label(
            btn_bar,
            text="",
            bg=bg,
            fg=pal["warn_fg"],
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=420,
        )
        self._lbl_notice.pack(side="left", fill="x", expand=True, padx=(0, 8))

        # 2. Main body.
        body = tk.Frame(self, bg=bg, padx=14, pady=12)
        body.pack(side="top", fill="both", expand=True)

        # Scope section.
        tk.Label(
            body,
            text="SCOPE",
            bg=bg,
            fg=pal["accent"],
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 2))

        active_doc = next((d for d in self._docs if d.is_active), None)
        dirty_count = sum(1 for d in self._docs if d.is_dirty)
        clean_count = len(self._docs) - dirty_count
        if active_doc is not None:
            active_state = "Dirty" if active_doc.is_dirty else "Clean"
            cur_label = f"Current File: {active_doc.path.name} ({active_state} · {active_doc.type_label})"
        else:
            cur_label = "Current File: (none active)"

        self._rb_current = ttk.Radiobutton(
            body,
            text=cur_label,
            value="current",
            variable=self._scope_var,
            style="Panel.TRadiobutton",
            command=self._refresh_plan,
        )
        self._rb_current.pack(anchor="w", pady=1)
        if active_doc is None:
            self._rb_current.state(["disabled"])

        if dirty_count > 0:
            all_label = f"All Dirty Opened Files ({dirty_count} dirty, {clean_count} clean skipped)"
        else:
            all_label = "All Dirty Opened Files (0 dirty)"
        self._rb_all_dirty = ttk.Radiobutton(
            body,
            text=all_label,
            value="all_dirty",
            variable=self._scope_var,
            style="Panel.TRadiobutton",
            command=self._refresh_plan,
        )
        self._rb_all_dirty.pack(anchor="w", pady=1)
        if dirty_count == 0:
            self._rb_all_dirty.state(["disabled"])

        ttk.Separator(body, orient="horizontal").pack(fill="x", pady=(10, 8))

        # Destination section.
        tk.Label(
            body,
            text="DESTINATION",
            bg=bg,
            fg=pal["accent"],
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 2))

        self._rb_dest = ttk.Radiobutton(
            body,
            text="Inject to Destination Folder (RedirectedResources default)",
            value="destination",
            variable=self._mode_var,
            style="Panel.TRadiobutton",
            command=self._refresh_plan,
        )
        self._rb_dest.pack(anchor="w", pady=1)

        dest_row = tk.Frame(body, bg=bg)
        dest_row.pack(fill="x", padx=(22, 0), pady=(2, 2))

        self._ent_dest = ttk.Entry(dest_row, textvariable=self._dest_var)
        self._ent_dest.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self._btn_auto = ttk.Button(
            dest_row,
            text="Auto-Detect",
            style="Small.TButton",
            command=self._on_use_auto_dest,
        )
        self._btn_auto.pack(side="left", padx=(0, 4))

        self._btn_browse = ttk.Button(
            dest_row,
            text="Browse...",
            style="Small.TButton",
            command=self._on_browse_dest,
        )
        self._btn_browse.pack(side="left")

        self._lbl_dest_badge = tk.Label(
            body,
            text="",
            bg=bg,
            fg=pal["fg_muted"],
            font=("Segoe UI", 8),
            anchor="w",
        )
        self._lbl_dest_badge.pack(fill="x", padx=(22, 0), pady=(0, 4))

        self._rb_inplace = ttk.Radiobutton(
            body,
            text="Overwrite Opened Source File(s) In-Place",
            value="in_place",
            variable=self._mode_var,
            style="Panel.TRadiobutton",
            command=self._refresh_plan,
        )
        self._rb_inplace.pack(anchor="w", pady=(2, 2))

        ttk.Separator(body, orient="horizontal").pack(fill="x", pady=(8, 8))

        # Preview list section.
        tk.Label(
            body,
            text="TARGET PREVIEW",
            bg=bg,
            fg=pal["accent"],
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        tree_holder = tk.Frame(body, bg=bg)
        tree_holder.pack(fill="both", expand=True)

        cols = ("File", "Type", "State", "Action")
        self._tree = ttk.Treeview(
            tree_holder,
            columns=cols,
            show="headings",
            selectmode="none",
            style="InjectPlan.Treeview",
            height=6,
        )
        self._tree.heading("File", text="File", anchor="w")
        self._tree.heading("Type", text="Type", anchor="w")
        self._tree.heading("State", text="State", anchor="w")
        self._tree.heading("Action", text="Action / Target", anchor="w")
        self._tree.column("File", width=230, minwidth=140, stretch=True)
        self._tree.column("Type", width=78, minwidth=64, stretch=False)
        self._tree.column("State", width=62, minwidth=54, stretch=False)
        self._tree.column("Action", width=190, minwidth=130, stretch=True)

        scroll_y = ttk.Scrollbar(tree_holder, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=scroll_y.set)
        scroll_y.pack(side="right", fill="y")
        self._tree.pack(side="left", fill="both", expand=True)

        self._lbl_skipped = tk.Label(
            body,
            text="",
            bg=bg,
            fg=pal["fg_muted"],
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=640,
        )
        self._lbl_skipped.pack(fill="x", pady=(5, 0))

    def _on_use_auto_dest(self) -> None:
        if self._dest_info.path is not None:
            self._dest_var.set(str(self._dest_info.path))

    def _on_browse_dest(self) -> None:
        initial = self._dest_var.get().strip() or (
            str(self._dest_info.path) if self._dest_info.path is not None else ""
        )
        kw: dict[str, Any] = {
            "title": "Select Inject Destination Folder (RedirectedResources)",
            "parent": self,
        }
        if initial:
            try:
                p = Path(initial)
                if p.is_dir():
                    kw["initialdir"] = str(p)
                elif p.parent.is_dir():
                    kw["initialdir"] = str(p.parent)
            except Exception:
                pass
        chosen = filedialog.askdirectory(**kw)
        if chosen:
            self._mode_var.set("destination")
            self._dest_var.set(chosen)
            self._refresh_plan()

    def _refresh_plan(self) -> None:
        if self._closed:
            return
        scope = self._scope_var.get()
        mode = self._mode_var.get()
        raw_dest = self._dest_var.get()

        # If every doc in the chosen scope is non-bundle, disable destination mode cleanly.
        if scope == "all_dirty":
            scope_docs = [d for d in self._docs if d.is_dirty]
        else:
            active_doc = next((d for d in self._docs if d.is_active), None)
            if active_doc is None and len(self._docs) == 1:
                active_doc = self._docs[0]
            scope_docs = [active_doc] if active_doc is not None else []
        scope_has_bundle = any(d.is_bundle for d in scope_docs)

        if not scope_has_bundle and scope_docs:
            self._rb_dest.state(["disabled"])
            effective_mode = "in_place"
            dest_controls_enabled = False
        else:
            self._rb_dest.state(["!disabled"])
            effective_mode = mode
            dest_controls_enabled = effective_mode == "destination"

        self._ent_dest.configure(state="normal" if dest_controls_enabled else "disabled")
        self._btn_browse.configure(state="normal" if dest_controls_enabled else "disabled")
        can_reset_auto = (
            dest_controls_enabled
            and self._dest_info.path is not None
            and (
                not raw_dest.strip()
                or canonical_path_key(raw_dest.strip()) != canonical_path_key(self._dest_info.path)
            )
        )
        self._btn_auto.configure(state="normal" if can_reset_auto else "disabled")

        plan = build_inject_plan(
            self._docs,
            scope=scope,
            mode=effective_mode,
            dest_dir=raw_dest if dest_controls_enabled else None,
        )
        self._plan = plan

        # Update destination badge.
        if not scope_has_bundle and scope_docs:
            self._lbl_dest_badge.configure(
                text="Selected file(s) are plain text / .v2.txt scripts — saved in-place (not dropped into RedirectedResources).",
                fg=self._pal["fg_muted"],
            )
        elif effective_mode == "in_place":
            self._lbl_dest_badge.configure(
                text="Destination folder bypassed — writes directly to opened source paths.",
                fg=self._pal["fg_muted"],
            )
        elif plan.dest_dir is None:
            self._lbl_dest_badge.configure(
                text=plan.blocking_reason or "Not configured — choose a folder.",
                fg=self._pal["err_fg"],
            )
        elif (
            self._dest_info.path is not None
            and canonical_path_key(plan.dest_dir) == canonical_path_key(self._dest_info.path)
        ):
            if self._dest_info.auto_detected:
                badge = "Auto-detected RedirectedResources"
            else:
                badge = "Configured folder" if plan.dest_dir.is_dir() else "Configured folder (will be created)"
            self._lbl_dest_badge.configure(text=badge, fg=self._pal["ok_fg"])
        else:
            badge = "Custom folder" if plan.dest_dir.is_dir() else "Custom folder (will be created)"
            self._lbl_dest_badge.configure(text=badge, fg=self._pal["fg_muted"])

        # Populate preview rows.
        renamed = [t for t in plan.targets if t.dest_path and t.dest_path.name != t.source_path.name]
        if renamed:
            first = renamed[0]
            more = f" (+{len(renamed) - 1} more)" if len(renamed) > 1 else ""
            self._lbl_dest_badge.configure(
                text=f"Auto-renamed for game: {first.source_path.name} → {first.dest_path.name}{more}",
                fg=self._pal["warn_fg"],
            )
        for item_id in self._tree.get_children():
            self._tree.delete(item_id)
        for target in plan.targets:
            state_txt = "Dirty" if target.is_dirty else "Clean"
            action_txt = target.status_label
            if target.dest_path is not None and not target.same_as_source and not target.collision:
                action_txt = f"{target.status_label} ({target.dest_path.parent.name})"
            if target in renamed:
                action_txt = f"→ {target.dest_path.name} · {target.status_label}"
            self._tree.insert(
                "",
                "end",
                values=(target.source_path.name, target.type_label, state_txt, action_txt),
            )

        # Update skipped clean footer.
        if plan.skipped_clean:
            names = ", ".join(d.path.name for d in plan.skipped_clean[:5])
            if len(plan.skipped_clean) > 5:
                names += f" (+{len(plan.skipped_clean) - 5} more)"
            self._lbl_skipped.configure(
                text=f"Skipped clean file(s) ({len(plan.skipped_clean)}): {names}"
            )
        else:
            self._lbl_skipped.configure(text="")

        # Update confirm button & bottom notice.
        n = len(plan.targets)
        noun = "file" if n == 1 else "files"
        self._btn_confirm.configure(text=f"Inject ({n} {noun})")
        if plan.can_execute:
            self._btn_confirm.state(["!disabled"])
        else:
            self._btn_confirm.state(["disabled"])

        if plan.blocking_reason:
            self._lbl_notice.configure(text=plan.blocking_reason, fg=self._pal["err_fg"])
        elif any(t.same_as_source and t.is_bundle and not is_path_inside_redirected_resources(t.source_path) for t in plan.targets):
            self._lbl_notice.configure(
                text="Source bundle(s) outside RedirectedResources will be overwritten in-place.",
                fg=self._pal["warn_fg"],
            )
        elif plan.other_dirty_count > 0:
            self._lbl_notice.configure(
                text=f"{plan.other_dirty_count} other opened file(s) also have unsaved changes.",
                fg=self._pal["warn_fg"],
            )
        else:
            self._lbl_notice.configure(text="", fg=self._pal["fg_muted"])

    def _on_return_key(self, event: tk.Event) -> Optional[str]:
        focus = None
        try:
            focus = self.focus_get()
        except Exception:
            pass
        if focus in (self._btn_cancel, self._btn_browse, self._btn_auto):
            return None
        if self._plan is not None and self._plan.can_execute:
            self._on_confirm()
            return "break"
        return None

    def _on_confirm(self) -> None:
        self._refresh_plan()
        if self._plan is None or not self._plan.can_execute:
            return
        self.result = self._plan
        self._teardown()

    def _on_cancel(self, _event: Optional[tk.Event] = None) -> None:
        self.result = None
        self._teardown()

    def _teardown(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._trace_id is not None:
            try:
                self._dest_var.trace_remove("write", self._trace_id)
            except Exception:
                pass
            self._trace_id = None
        safe_grab_release(self)
        _restore_grab(self._prev_grab)
        try:
            if self.winfo_exists():
                self.destroy()
        except Exception:
            pass


def ask_inject_plan(
    parent: tk.Misc,
    *,
    docs: Sequence[OpenDocDescriptor],
    initial_scope: Optional[str] = None,
    initial_mode: str = "destination",
    dest_info: Optional[InjectDestinationInfo] = None,
    theme: Optional[dict[str, str]] = None,
) -> Optional[InjectPlan]:
    """Open InjectDialog modally and return the confirmed InjectPlan, or None on cancel."""
    dlg = InjectDialog(
        parent,
        docs=docs,
        initial_scope=initial_scope,
        initial_mode=initial_mode,
        dest_info=dest_info,
        theme=theme,
    )
    try:
        parent.wait_window(dlg)
    except Exception:
        dlg._teardown()
        return None
    return dlg.result


__all__ = ["InjectDialog", "ask_inject_plan"]
