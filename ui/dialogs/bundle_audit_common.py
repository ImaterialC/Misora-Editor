"""Shared non-modal installed bundle browser and UI-thread worker coordinator."""
from __future__ import annotations

import queue
import re
import threading
import tkinter as tk
from contextlib import suppress
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

from pathlib import Path

from assets.icon import apply_window_icon
from core import bundle_integrity as integrity
from core import regional_merge
from core import story_config as config
from core import translation_inspector as translations
from core.story_family import FAMILIES
from ui.geometry import _get_work_area, sanitize_window_geometry
from ui.kernels import bundle_tools_kernel as host
from ui.modal_grab import acquire_modal
from ui.theme_utils import _ensure_wcag_fg

FAMILIES_UI = ("All", "ADV", "LipSync", "Movie")
CLEAN = integrity.CLEAN_STATUSES | {"CLEAN", "CLEAN_CACHED"}
INFORMATIONAL = CLEAN | integrity.INFORMATIONAL
PAGE = 200
ACTIONS = {
    "global_repair": "Global Auto Repair",
    "resolve_duplicates": "Resolve Duplicates",
    "apply_merge": "Install reviewed merge",
    "undo_merge": "Undo reviewed merge",
    "rename": "Auto-Rename",
    "repair": "Auto Repair vs CDN",
    "revert_wrap": "Revert Auto-Wrap",
    "revert_wrap_all": "Revert All Auto-Wrap…",
    "restore": "Restore Backup",
    "fill": "Auto-Fill from XUAT / Backup",
    "quarantine": "Quarantine & Re-translate",
}


def _clone_session_for_worker(session):
    """Shallow-copy session containers so worker thread never mutates UI-thread state in place."""
    import copy
    cloned = copy.copy(session)
    cloned.events = list(session.events)
    cloned.initial = dict(session.initial)
    cloned.previews = dict(session.previews)
    cloned.rows = list(session.rows)
    cloned.entries = list(session.entries)
    cloned.decisions = list(session.decisions)
    cloned.by_path = dict(session.by_path)
    cloned.by_key = dict(session.by_key)
    cloned.history = {k: dict(v) for k, v in session.history.items()}
    cloned.duplicate_receipts = list(session.duplicate_receipts)
    cloned.bucket_counts = dict(session.bucket_counts)
    cloned.review_groups = {k: list(v) for k, v in session.review_groups.items()}
    return cloned


def _execute(job, selection, row, option, cancel, progress):
    audit = selection.audit(cancel, progress)
    if job == "clear":
        return translations.Ledger(audit).clear(include_pristine=option)
    if job == "scan":
        inspector, family, sync, deep = option
        args = dict(scope=selection.scope, sync_cdn=sync,
                    families=None if family == "All" else (FAMILIES[family.lower()],))
        if inspector:
            rows = translations.inspect_translations(audit, deep=deep, include_original=True, **args)
            return tuple(rows), tuple(integrity.inspection_backups(audit, rows))
        triples = integrity.check_integrity_with_views(audit, **args)
        rows = tuple(r for r, _lv, _jv in triples)
        if audit.read_only or cancel.is_set():
            return rows, ()
        views = {str(r.item.path): (lv, jv) for r, lv, jv in triples}
        from core.repair_session import Session
        # Desktop scan never pops the browser open automatically (explicit Open HTML Report button instead).
        return rows, (), Session(audit, rows, args, auto=False, views=views)
    if job == "global_repair":
        session, action, keys, via, publish = option
        fresh = _clone_session_for_worker(session)
        rows = fresh.run(audit, action, keys, via, publish)
        return tuple(rows), (), fresh
    if job == "resolve_duplicates":
        from core import repair_duplicates
        session, plan_pairs = option
        fresh = _clone_session_for_worker(session)
        resolved = []
        failed = []
        affected = set()
        for grp, keep_path in plan_pairs:
            if cancel.is_set():
                break
            progress(f"Resolving duplicate {grp.key}…")
            try:
                receipt = repair_duplicates.resolve_duplicate_group(audit, grp, keep_path)
                resolved.append((grp.key, str(receipt)))
                affected.add((grp.family, grp.sid))
            except Exception as exc:
                failed.append((grp.key, str(exc) or type(exc).__name__))
        rows = tuple(fresh.refresh_sids(audit, affected)) if affected else tuple(fresh.rows)
        fresh.message = (
            f"Resolved {len(resolved)} duplicate pair(s)"
            + (f" · {len(failed)} failed" if failed else "")
            + ("\n" + "\n".join(f"{k}: {m}" for k, m in failed[:5]) if failed else "")
        )
        return rows, (), fresh
    if job == "compare":
        return regional_merge.compare_with_jp(audit, row)
    if job == "merge":
        review = regional_merge.load_review(option) if option else None
        return regional_merge.preview_merge(audit, row, review)
    if job == "export_merge":
        return regional_merge.export_merge(audit, row, option)
    if job == "apply_merge":
        return regional_merge.apply_merge(audit, row, option, accept_untranslated=bool(option.remaining))
    if job == "undo_merge":
        return regional_merge.undo_merge(audit, row)
    if job == "preview":
        return integrity.preview_fill(audit, row)
    if job == "rename":
        return integrity.auto_rename(audit, row)
    if job == "quarantine":
        original = audit.pristine(row.item) if row.cdn_sha else None
        parked = integrity.quarantine(audit, row, original=original)
        return parked, row.item.source.path if original else None
    if job in ("fill", "restore", "repair"):
        return integrity.recover(audit, row, backup=option if job == "restore" else None,
                                 fill=job == "fill", preview=option if job == "fill" else None)
    if job in ("revert_wrap", "revert_wrap_all"):
        if job == "revert_wrap" and not isinstance(row, tuple):
            return integrity.revert_autowrap(audit, row)
        targets = row if isinstance(row, tuple) else (row,)
        total = len(targets)
        reverted = []
        failed = []
        unwrapped_slots = merged_continuations = fixed_illegal_breaks = skipped_multibreak = 0
        fixed_glued = 0
        cancelled = False
        for i, target in enumerate(targets, 1):
            if cancel.is_set():
                cancelled = True
                break
            progress(f"{i}/{total} {target.item.relative} Reverting…")
            try:
                rollback, info = integrity.revert_autowrap(audit, target)
                reverted.append((target.item.path, rollback, info))
                unwrapped_slots += int(info.get("unwrapped_slots", 0))
                merged_continuations += int(info.get("merged_continuations", 0))
                fixed_illegal_breaks += int(info.get("fixed_illegal_breaks", 0))
                fixed_glued += int(info.get("fixed_glued_boundaries", 0))
                skipped_multibreak += int(info.get("skipped_multibreak", 0))
            except Exception as exc:
                failed.append((str(target.item.relative), str(exc) or type(exc).__name__))
        return {
            "total": total,
            "reverted": reverted,
            "failed": failed,
            "unwrapped_slots": unwrapped_slots,
            "merged_continuations": merged_continuations,
            "fixed_illegal_breaks": fixed_illegal_breaks,
            "fixed_glued_boundaries": fixed_glued,
            "skipped_multibreak": skipped_multibreak,
            "cancelled": cancelled,
        }
    raise ValueError("Unknown recovery action")


def _worker(events, generation, cancel, job, selection, row, option):
    """No bound callbacks, widgets, host references or exception tracebacks cross threads."""
    warnings = []

    def progress(message):
        if cancel.is_set():
            return
        if any(s in message for s in ("unavailable", "incomplete", "Invalid inspection ledger")):
            if len(warnings) < 5:
                warnings.append(message)
        if events.qsize() < 32:
            events.put((generation, "progress", message))

    try:
        result = _execute(job, selection, row, option, cancel, progress)
        events.put((generation, "done", (result, tuple(warnings))))
    except Exception as exc:
        events.put((generation, "error", str(exc) or type(exc).__name__))


def _backup_label(i, backup):
    try:
        stamp = datetime.fromtimestamp(backup.mtime_ns / 1e9).strftime("%Y-%m-%d %H:%M")
    except (ValueError, OverflowError, OSError):
        stamp = "Unknown date"
    return f"#{i}  {stamp}"


class BundleAuditDialog:
    multi_select = False

    def __init__(self, app):
        self.app = app
        self.window = win = tk.Toplevel(app)
        win.withdraw()
        win.title(self.title)
        apply_window_icon(win)
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.bind("<Destroy>", self._destroyed, add="+")
        self.closed = False
        self.job = self.pending = self.timer = self.reservation = self.cancel = None
        self._scan_gen = 0
        self.events = queue.Queue()
        self.folder = self.linked_file = None
        self.selection = None
        self.rows = self.filtered = ()
        self.backup_map = {}
        self.page = 0
        self.sync = tk.BooleanVar(master=win)
        self.deep = tk.BooleanVar(master=win)
        self.buttons = {}
        self._build()
        self.apply_theme()
        x = app.winfo_rootx() + app.winfo_width() // 2
        y = app.winfo_rooty() + app.winfo_height() // 2
        l, t, r, b = _get_work_area(x, y, fallback_widget=app)
        w, h = min(980, r - l - 20), min(640, b - t - 56)
        win.minsize(min(740, w), min(480, h))
        win.geometry(sanitize_window_geometry(f"{w}x{h}+{x-w//2}+{y-h//2}",
                     win.winfo_screenwidth(), win.winfo_screenheight(), (l+8, t+8, r-8, b-44)))

    def _build(self):
        def bar(side="top"):
            frame = ttk.Frame(self.window)
            frame.pack(side=side, fill="x", padx=10, pady=2)
            return frame

        def combo(frame, values, width, callback):
            widget = ttk.Combobox(frame, values=values, width=width, state="readonly")
            widget.current(0)
            widget.bind("<<ComboboxSelected>>", lambda _: callback())
            widget.pack(side="left", padx=(0, 6))
            return widget

        def button(frame, key, label, command, side="left"):
            btn = ttk.Button(frame, text=label, command=command, style="Small.TButton", width=-1)
            btn.pack(side=side, padx=3)
            self.buttons[key] = btn

        scope = bar()
        self.mode = combo(scope, host.SCOPES, 15, self._scope_changed)
        button(scope, "browse", "Browse Folder…", self._browse)
        ttk.Label(scope, text="Family").pack(side="left", padx=5)
        self.family = combo(scope, FAMILIES_UI, 8, self._scope_changed)
        button(scope, "scan", "Scan", self._scan_or_cancel, "right")
        self.buttons["scan"].configure(style="Pink.TButton")
        self.location = ttk.Label(bar(), width=1, anchor="w")
        self.location.pack(fill="x")
        options = bar()
        self.sync_button = ttk.Checkbutton(options, variable=self.sync, text="Sync missing CDN via Kyouka")
        self.sync_button.pack(side="left")
        if self.inspector:
            self.deep_button = ttk.Checkbutton(options, variable=self.deep, text="Force full re-scan (--deep)")
            self.deep_button.pack(side="left", padx=6)
            button(options, "clear", "Clear Proven Cache…", self._clear, "right")
        summary = bar()
        self.filters = ("All", "Problems only", "Clean") + (("Cached",) if self.inspector else ())
        if not self.inspector:
            self.filters = (
                "Actionable",
                "Auto-Wrap",
                "Duplicates",
                "Translation Queue",
                "Manual Review",
                "Healthy",
                "All",
                "AUDIO_UNVERIFIED",
            )
        self.filter = combo(summary, self.filters, 23, self._filter)
        self.summary = ttk.Label(summary, width=1)
        self.summary.pack(side="left", fill="x", expand=True)
        button(summary, "next", "›", lambda: self._page(1), "right")
        self.page_label = ttk.Label(summary)
        self.page_label.pack(side="right")
        button(summary, "prev", "‹", lambda: self._page(-1), "right")
        progress = bar()
        self.progress = ttk.Progressbar(progress, length=110, style="Audit.Horizontal.TProgressbar")
        self.progress.pack(side="right", padx=4)
        self.status = ttk.Label(progress, width=1)
        self.status.pack(side="left", expand=True, fill="x")

        # Reserve both action rows before allocating the expandable panes.
        bottom = bar("bottom")
        button(bottom, "close", "Close", self.close, "right")
        button(bottom, "cross", self.cross_label, self._cross, "right")
        button(bottom, "open", self.open_label, self._open)
        for key in self.actions:
            if key != "repair":
                button(bottom, key, ACTIONS[key], lambda k=key: self._request(k))
        if not self.inspector:
            repair = bar("bottom")
            button(repair, "global_repair", "Global Repair & Jobs…", self._global_repair)
            button(repair, "resolve_duplicates", "Resolve Duplicates…", self._resolve_duplicates)
            button(repair, "open_report", "Open HTML Report", self._open_html_report)
            button(repair, "repair", "Container Repair (0)", lambda: self._request("repair"))
            button(repair, "compare", "Compare with JP…", lambda: self._start("compare", self._row()), "right")
            self.repair_hint = ttk.Label(repair, width=1)
            self.repair_hint.pack(side="left", expand=True, fill="x")
        recover = bar("bottom")
        self.backups = ttk.Combobox(recover, state="disabled", width=23)
        self.backups.pack(side="left", padx=3)
        if regional_merge.PREVIEW_ENABLED:
            button(recover, "merge", "Preview Merge with JP…", lambda: self._start("merge", self._row()))
        if regional_merge.INSTALL_ENABLED:
            button(recover, "undo_merge", "Undo Merge", self._undo_merge)
        button(recover, "restore", ACTIONS["restore"], lambda: self._request("restore"))
        button(recover, "quarantine", ACTIONS["quarantine"], lambda: self._request("quarantine"), "right")

        panes = ttk.Panedwindow(self.window, orient="vertical")
        panes.pack(fill="both", expand=True, padx=10, pady=4)
        top, below = ttk.Frame(panes), ttk.Frame(panes)
        panes.add(top, weight=2)
        panes.add(below, weight=1)
        self.tree = tree = ttk.Treeview(top, show="headings",
                                        selectmode="extended" if self.multi_select else "browse",
                                        height=3,
                                        columns=tuple(k for k, _ in self.columns))
        for key, size in self.columns:
            tree.heading(key, text=key, anchor="w")
            tree.column(key, minwidth=size, width=size, stretch=key == "Bundle", anchor="w")
        tree.bind("<<TreeviewSelect>>", lambda _: self._selected())
        tree.bind("<Double-1>", lambda e: self._open() if tree.identify_row(e.y) else None)
        tree.bind("<Return>", lambda _: self._open())
        scroll = ttk.Scrollbar(top, command=tree.yview)
        scroll.pack(side="right", fill="y")
        horizontal = ttk.Scrollbar(top, orient="horizontal", command=tree.xview)
        horizontal.pack(side="bottom", fill="x")
        tree.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal.set)
        tree.pack(fill="both", expand=True)
        self.detail = tk.Text(below, height=2, wrap="word", state="disabled", borderwidth=0,
                              padx=8, pady=5, font="TkDefaultFont", highlightthickness=0)
        scroll = ttk.Scrollbar(below, command=self.detail.yview)
        scroll.pack(side="right", fill="y")
        self.detail.configure(yscrollcommand=scroll.set)
        self.detail.pack(fill="both", expand=True)

    def apply_theme(self):
        t = self.app.theme
        self.app._apply_windows_title_bar_theme(self.window)
        self.window.configure(bg=t["bg_dark"])
        bg = t["bg_editor"]
        self.detail.configure(bg=bg, fg=_ensure_wcag_fg(t["fg_text"], bg, min_ratio=4.5),
                              selectbackground=t["misora_pink"],
                              selectforeground=_ensure_wcag_fg(t["fg_text"], t["misora_pink"], min_ratio=4.5))
        ttk.Style(self.window).configure("Audit.Horizontal.TProgressbar", background=t["misora_pink"],
                                         troughcolor=bg, bordercolor=t["border"],
                                         darkcolor=t["misora_pink"], lightcolor=t["misora_pink"])
        colors = (("#14532D", "#475569", "#92400E", "#991B1B") if self.app._is_light_theme()
                  else ("#86EFAC", "#A6A0B8", "#FCD34D", "#FCA5A5"))
        for tag, color in zip(("ok", "cached", "warn", "err"), colors):
            self.tree.tag_configure(tag, foreground=_ensure_wcag_fg(color, bg, min_ratio=4.5))

    def show(self, scope=None):
        self.window.deiconify()
        self.window.lift()
        self.window.focus_set()
        if self.job:
            if scope:
                messagebox.showinfo(self.title, "Wait for this job to finish before switching scopes.",
                                    parent=self.window)
            return
        if scope:
            mode, self.folder, family, self.linked_file = scope
            self.mode.configure(values=host.SCOPES + ((host.LINKED_FILE,) if self.linked_file else ()))
            self.mode.set(mode)
            self.family.set(family)
            self._scope_changed()
        elif not self.rows:
            self._scope_changed()

    def _browse(self):
        folder = filedialog.askdirectory(parent=self.window, mustexist=True)
        if folder:
            self.folder = folder
            self.mode.set(host.SCOPES[2])
            self._scope_changed()

    def _scope_changed(self):
        self.invalidate("Scan reads saved files on disk. Unsaved edits are excluded.")
        self._resolve()

    def _resolve(self):
        try:
            self.selection = host.selection(self.app, self.mode.get(), self.folder, self.linked_file)
        except (OSError, ValueError, RuntimeError, config.StoryError) as exc:
            self.selection = None
            self.location.configure(text=str(exc))
        else:
            s = self.selection
            note = ("Read-only folder · cache off" if not s.installed else
                    "Offline · no CDN configured" if not s.paths.cdn_root else
                    "Local CDN · Kyouka unset" if not s.paths.kyouka_root else "CDN configured")
            self.location.configure(text=f"{note}   ·   {s.scope}")
        if not self.selection or not self.selection.sync_available:
            self.sync.set(False)
        self._controls()
        return self.selection

    def _cross(self):
        mode, linked = self.mode.get(), None
        if mode in (host.SCOPES[1], host.LINKED_FILE) and self.selection:
            mode, linked = host.LINKED_FILE, self.selection.scope
        elif mode == host.LINKED_FILE:
            mode = host.SCOPES[1]
        host.open_dialog(self.app, inspect=not self.inspector,
                         scope=(mode, self.folder, self.family.get(), linked))

    def invalidate(self, message, *, rename=None):
        self.repair_session = None
        self.rows = ()
        self.backup_map.clear()
        self.filter.configure(values=self.filters)
        self.filter.set(self.filters[0])
        self._filter()
        self.status.configure(text=message)
        if rename and self.linked_file == rename[0]:
            self.linked_file = rename[-1]
            self._resolve()

    def _filter(self):
        option = self.filter.get()
        session = getattr(self, "repair_session", None)
        if not self.inspector and session is not None:
            import os as _os
            by_path = session.by_path

            def _bucket_of(r):
                entry = by_path.get(_os.path.normcase(_os.path.abspath(str(r.item.path))))
                return entry.bucket if entry is not None else ""

            if option == "All":
                self.filtered = tuple(self.rows)
            elif option == "Actionable":
                self.filtered = tuple(r for r in self.rows if _bucket_of(r) != "HEALTHY")
            elif option == "Auto-Wrap":
                self.filtered = tuple(r for r in self.rows if _bucket_of(r) == "AUTO_WRAP")
            elif option == "Duplicates":
                self.filtered = tuple(r for r in self.rows if _bucket_of(r) == "DUPLICATE_PAIR")
            elif option == "Translation Queue":
                self.filtered = tuple(
                    r for r in self.rows if _bucket_of(r) in ("JP_ONLY_GLOBAL", "UNTRANSLATED_JP")
                )
            elif option == "Manual Review":
                self.filtered = tuple(r for r in self.rows if _bucket_of(r) == "NEEDS_REVIEW")
            elif option == "Healthy":
                self.filtered = tuple(r for r in self.rows if _bucket_of(r) == "HEALTHY")
            elif option == "AUDIO_UNVERIFIED":
                self.filtered = tuple(r for r in self.rows if r.audio_unverified)
            else:
                self.filtered = tuple(r for r in self.rows if r.status == option)
        else:
            self.filtered = tuple(
                r for r in self.rows if
                option == "All"
                or (option in ("Problems only", "Actionable") and r.status not in INFORMATIONAL)
                or (option == "Auto-Wrap" and getattr(r, "can_revert_wrap", False))
                or (option == "Duplicates" and r.item.duplicate)
                or (option == "AUDIO_UNVERIFIED" and r.audio_unverified)
                or (option in ("Clean", "Healthy") and r.status in INFORMATIONAL)
                or (option == "Cached" and r.status == "CLEAN_CACHED")
                or r.status == option
            )
        if not self.inspector:
            installed = self.selection and self.selection.installed
            self.repair_count = sum(r.can_repair for r in self.rows) if installed else 0
            self.buttons["repair"].configure(text=f"Container Repair ({self.repair_count})")
            dup_pairs = len(session.duplicate_groups) if session is not None else 0
            if "resolve_duplicates" in self.buttons:
                self.buttons["resolve_duplicates"].configure(
                    text=f"Resolve Duplicates ({dup_pairs})…" if dup_pairs else "Resolve Duplicates…"
                )
        summary = self.counts(self.rows)
        self.summary.configure(text=summary if self.rows else "No results")
        self.page = 0
        self._page(0)

    def _page(self, delta):
        pages = max(1, (len(self.filtered) + PAGE - 1) // PAGE)
        self.page = max(0, min(self.page + delta, pages - 1))
        self.page_label.configure(text=f"{self.page+1}/{pages}")
        self.tree.delete(*self.tree.get_children())
        start = self.page * PAGE
        for i, row in enumerate(self.filtered[start:start + PAGE], start):
            tag = ("cached" if row.status == "CLEAN_CACHED" else "ok" if row.status in INFORMATIONAL
                   else "err" if row.status in self.errors else "warn")
            self.tree.insert("", "end", iid=str(i), values=self.values(row), tags=(tag,))
        if self.filtered:
            self.tree.selection_set(str(start))
            self.tree.focus(str(start))
            self.tree.see(str(start))
        self._selected()

    def _selected_rows(self):
        return tuple(self.filtered[int(k)] for k in self.tree.selection())

    def _row(self):
        selected = self._selected_rows()
        return selected[0] if len(selected) == 1 else None

    def _selected(self):
        selected = self._selected_rows()
        lines = []
        labels = []
        if len(selected) > 1:
            eligible = [
                r for r in selected
                if "revert_wrap" in self.allowed(r) and r.sha and not r.item.duplicate
            ]
            lines.append(f"{len(selected):,} bundles selected   ·   {len(eligible):,} eligible for Revert Auto-Wrap")
            if eligible:
                w = sum(getattr(r, "wrapped_slots", 0) for r in eligible)
                c = sum(getattr(r, "continuation_boxes", 0) for r in eligible)
                o = sum(getattr(r, "overflow_boxes", 0) for r in eligible)
                il = sum(getattr(r, "illegal_break_slots", 0) for r in eligible)
                lines.append(f"Wrapped slots: {w}   ·   PA-04 splits: {c}   ·   >3L boxes: {o}   ·   Illegal breaks: {il}")
                lines.append(f"Boxes missing spaces: {sum(getattr(r, 'glued_multiseg_boxes', 0) for r in eligible)}")
            for r in selected[:12]:
                lines.append(f"  {r.item.relative}   [{r.status}]")
            if len(selected) > 12:
                lines.append(f"  … and {len(selected) - 12:,} more")
        elif len(selected) == 1:
            row = selected[0]
            item = row.item
            lines = [str(item.path), f"{item.family.name.upper()}   ·   {item.sid}   ·   {row.status}",
                     row.reason, f"Installed SHA-256   {row.sha or 'Unavailable'}"]
            if item.source:
                lines.append(f"CDN   {item.source.path}   ·   TruthVersion {item.source.version or 'unknown'}")
            if row.cdn_sha:
                lines.append(f"Pristine SHA-256   {row.cdn_sha}")
            lines.extend(self.details(row))
            for i, backup in enumerate(self._backups(row), 1):
                label = _backup_label(i, backup)
                labels.append(label)
                remaining = "" if backup.remaining is None else f" · {backup.remaining} issues remaining"
                lines.append(f"Verified backup {label} · {backup.size:,} bytes{remaining}\n{backup.path}")
        self.backups.configure(values=labels)
        self.backups.set(labels[0] if labels else "No verified backup")
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", "\n".join(s for s in lines if s))
        self.detail.configure(state="disabled")
        self.detail.yview_moveto(0)
        self._controls()

    def _backups(self, row):
        return self.backup_map.get(row.item.path, ()) if self.inspector else row.backups

    def _controls(self):
        busy = bool(self.job)
        s = self.selection
        selected = self._selected_rows()
        row = selected[0] if len(selected) == 1 else None
        if len(selected) > 1:
            allowed = set()
            if s and s.installed and any(
                "revert_wrap" in self.allowed(r) and r.sha and not r.item.duplicate
                for r in selected
            ):
                allowed.add("revert_wrap")
        else:
            allowed = self.allowed(row) if row and s else set()
            if not s or not s.installed or not row or not row.sha or row.item.duplicate:
                allowed.difference_update(ACTIONS)
            if row and s and s.installed and row.sha and not row.item.duplicate and not row.item.misnamed:
                if not row.protected and self._backups(row):
                    allowed.add("restore")
            if row and s and s.installed and not self.inspector and regional_merge.can_compare(row):
                allowed.add("compare")
            if row and s and s.installed and row.sha and row.item.global_sha and not row.item.misnamed:
                if regional_merge.PREVIEW_ENABLED and regional_merge.can_compare(row):
                    allowed.add("merge")
                if regional_merge.INSTALL_ENABLED and not row.item.duplicate:
                    allowed.add("undo_merge")
        if not self.inspector:
            if not self.rows:
                hint = "Scan installed bundles to find repairable files."
            elif not s or not s.installed:
                hint = "External folders are read-only."
            elif not self.repair_count:
                hint = integrity.NO_AUTO_REPAIR
            elif "repair" in allowed:
                hint = "Repair only the selected container. Keep the aligned script."
            else:
                hint = "Select one REPAIRABLE result to repair it."
            self.repair_hint.configure(text=hint)
        if s and s.installed and getattr(self, "repair_session", None):
            allowed.add("global_repair")
            allowed.add("open_report")
            if self.repair_session.duplicate_groups:
                allowed.add("resolve_duplicates")
        if s and s.installed and any(getattr(r, "can_revert_wrap", False) for r in self.rows):
            allowed.add("revert_wrap_all")
        for k in ("close", "browse", "cross"):
            allowed.add(k)
        if s and s.installed:
            allowed.add("clear")
        if self.page:
            allowed.add("prev")
        if (self.page + 1) * PAGE < len(self.filtered):
            allowed.add("next")
        cancellable_job = (
            self.job in ("scan", "preview", "compare", "merge", "export_merge", "revert_wrap_all")
            or (self.job == "revert_wrap" and isinstance(self.pending, tuple))
        )
        if busy:
            allowed = {"close"}
        if self.job is None or cancellable_job:
            allowed.add("scan")
        for key, button in self.buttons.items():
            button.configure(state="normal" if key in allowed else "disabled")
        self.buttons["scan"].configure(text="Cancel" if cancellable_job else
                                       "Re-scan" if self.rows else "Scan")
        for combo in (self.mode, self.family, self.filter):
            combo.configure(state="disabled" if busy else "readonly")
        self.backups.configure(state="readonly" if "restore" in allowed else "disabled")
        self.sync_button.configure(state="normal" if not busy and s and s.sync_available else "disabled")
        if self.inspector:
            self.deep_button.configure(state="disabled" if busy else "normal")

    def _open(self):
        row = self._row()
        if row and not self.job and "open" in self.allowed(row):
            findings = getattr(row, "findings", ())
            host.open_bundle_and_jump(self.app, row.item.path, target=findings[0] if findings else None,
                                      sha=row.sha)

    def _scan_or_cancel(self):
        if self.job:
            self.cancel.set()
            self.status.configure(text="Cancelling after the current operation…")
            return
        if any(d.job for d in host.dialogs(self.app)):
            self.status.configure(text="Another bundle tool is busy. Wait for it to finish.")
            return
        self.invalidate("Choose an installed location or browse a folder.")
        if self._resolve():
            self._start("scan", option=(self.inspector, self.family.get(), self.sync.get(), self.deep.get()))

    def _clear(self):
        if not self.selection or not self.selection.installed:
            return
        answer = messagebox.askyesnocancel("Clear proven cache",
            f"Clear verified bundles for {self.selection.paths.work_dir}?\n\n"
            "Yes — Also clear pristine empty-slot proofs.\n"
            "No — Keep pristine proofs.\nCancel — Keep both caches.", parent=self.window)
        if answer is not None:
            self._start("clear", option=answer)

    def _open_html_report(self):
        session = getattr(self, "repair_session", None)
        if not session:
            return
        warning = session.open(session.report)
        if warning:
            messagebox.showwarning("Open HTML Report", warning, parent=self.window)

    def _style_child_modal(self, dialog, *listboxes):
        t = self.app.theme
        self.app._apply_windows_title_bar_theme(dialog)
        dialog.configure(bg=t["bg_dark"])
        bg = t["bg_editor"]
        fg = _ensure_wcag_fg(t["fg_text"], bg, min_ratio=4.5)
        sel_bg = t["misora_pink"]
        sel_fg = _ensure_wcag_fg(t["fg_text"], sel_bg, min_ratio=4.5)
        for lb in listboxes:
            lb.configure(bg=bg, fg=fg, selectbackground=sel_bg, selectforeground=sel_fg,
                         highlightthickness=1, highlightbackground=t["border"], relief="flat")

    def _resolve_duplicates(self):
        from core import repair_duplicates as dups

        session = getattr(self, "repair_session", None)
        if not session or not session.duplicate_groups or self.job:
            return
        groups = session.duplicate_groups
        dialog = tk.Toplevel(self.window)
        dialog.title(f"Resolve Duplicate Episodes ({len(groups)} pair(s))")
        apply_window_icon(dialog)
        dialog.transient(self.window)
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog.bind("<Escape>", lambda _e: dialog.destroy())

        body = ttk.Frame(dialog, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(
            body,
            text=(
                f"{len(groups)} duplicate episode group(s) detected. "
                "PrincessRedirector loads only one file per ID — archive redundant copies to .bak (undoable)."
            ),
            wraplength=640,
        ).pack(anchor="w", pady=(0, 8))

        listbox = tk.Listbox(body, selectmode="extended", exportselection=False, height=12, width=82)
        scroll = ttk.Scrollbar(body, command=listbox.yview)
        listbox.configure(yscrollcommand=scroll.set)
        frame = ttk.Frame(body)
        frame.pack(fill="both", expand=True)
        listbox.pack(in_=frame, side="left", fill="both", expand=True)
        scroll.pack(in_=frame, side="right", fill="y")

        for grp in groups:
            paths_str = "  vs  ".join(str(r.item.relative) for r in grp.rows)
            rec = " [Rec: Auto/Misora]" if (
                grp.pattern == dups.PATTERN_AUTO_MISORA_VS_LEGACY_GLOBAL and grp.recommended_keep
            ) else ""
            listbox.insert("end", f"{grp.key}  [{grp.pattern}]{rec}  —  {paths_str}")

        choice_var = tk.StringVar(master=dialog, value="first")
        mode_frame = ttk.Frame(body)
        mode_frame.pack(fill="x", pady=8)
        ttk.Radiobutton(
            mode_frame, text="Keep First / Auto/Misora / Canonical copy", variable=choice_var, value="first"
        ).pack(side="left", padx=(0, 12))
        ttk.Radiobutton(
            mode_frame, text="Keep Second / Legacy_Global copy", variable=choice_var, value="second"
        ).pack(side="left")

        bottom = ttk.Frame(body)
        bottom.pack(fill="x")

        def select_all():
            listbox.selection_set(0, "end")

        def apply_dups():
            idxs = listbox.curselection()
            if not idxs:
                return
            mode = choice_var.get()
            plan = []
            skipped = 0
            for i in idxs:
                grp = groups[i]
                if grp.pattern == dups.PATTERN_BYTE_IDENTICAL and grp.recommended_keep:
                    plan.append((grp, grp.recommended_keep))
                elif grp.pattern == dups.PATTERN_AUTO_MISORA_VS_LEGACY_GLOBAL:
                    keep = grp.auto_misora_row.item.path if mode == "first" else grp.legacy_global_row.item.path
                    plan.append((grp, keep))
                elif grp.pattern == dups.PATTERN_FOLDER_PAIR and len(grp.folder_pair) == 2:
                    folder = grp.folder_pair[0] if mode == "first" else grp.folder_pair[1]
                    row_k = grp.row_in_folder(folder)
                    if row_k is not None:
                        plan.append((grp, row_k.item.path))
                    else:
                        skipped += 1
                else:
                    skipped += 1
            if not plan:
                messagebox.showinfo(
                    "Resolve Duplicates",
                    "Selected duplicate group(s) are ambiguous and require pair-by-pair review in CLI Option 7.",
                    parent=dialog,
                )
                return
            note = f"Resolve {len(plan)} duplicate pair(s) by archiving redundant copies to .bak (with Undo receipt)?"
            if skipped:
                note += f"\n\n{skipped} ambiguous group(s) will be skipped."
            if not messagebox.askyesno("Resolve Duplicates", note, parent=dialog, default="no"):
                return
            target_paths = tuple(r.item.path for grp, _kp in plan for r in grp.rows)
            dialog.destroy()
            self._start("resolve_duplicates", target_paths, (session, tuple(plan)))

        ttk.Button(bottom, text="Select All", command=select_all).pack(side="left")
        ttk.Button(bottom, text="Archive Redundant Copies…", command=apply_dups).pack(side="right")
        ttk.Button(bottom, text="Close", command=dialog.destroy).pack(side="right", padx=6)
        self._style_child_modal(dialog, listbox)
        acquire_modal(dialog)

    def _global_repair(self):
        from core import repair_session as repairs

        session = self.repair_session
        groups = session.groups()
        dialog = tk.Toplevel(self.window)
        dialog.title("Global Repair & Active Jobs")
        apply_window_icon(dialog)
        dialog.transient(self.window)
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog.bind("<Escape>", lambda _e: dialog.destroy())
        body = ttk.Frame(dialog, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=session.summary, wraplength=620).pack(anchor="w")
        links = ttk.Frame(body)
        links.pack(fill="x", pady=6)

        def open_report(path):
            warning = session.open(path)
            if warning:
                messagebox.showwarning("Browser", warning, parent=dialog)

        ttk.Button(links, text="Open HTML Report", command=lambda: open_report(session.report)).pack(side="left")
        ttk.Button(links, text="Open Technical Log", command=lambda: open_report(session.log)).pack(side="left", padx=6)
        names = [name for name in groups if groups[name]] or list(groups)
        action = ttk.Combobox(body, state="readonly", width=65,
                              values=[f"{name} ({len(groups[name])})" for name in names])
        action.pack(fill="x")
        action.current(0)
        frame = ttk.Frame(body)
        frame.pack(fill="both", expand=True, pady=6)
        episodes = tk.Listbox(frame, selectmode="extended", exportselection=False, height=11)
        scroll = ttk.Scrollbar(frame, command=episodes.yview)
        scroll.pack(side="right", fill="y")
        episodes.configure(yscrollcommand=scroll.set)
        episodes.pack(fill="both", expand=True)
        hint = ttk.Label(body, wraplength=620, justify="left")
        hint.pack(anchor="w", pady=6)
        bottom = ttk.Frame(body)
        bottom.pack(fill="x")
        method = ttk.Combobox(bottom, width=10, state="readonly", values=("agent", "zip", "hybrid", "web"))
        method.current(0)

        def selection():
            name = names[action.current()]
            return name, tuple(groups[name][i] for i in episodes.curselection())

        def update(event=None):
            name, keys = selection()
            hint.configure(text=session.describe(name, keys))
            submit.configure(state="normal" if keys else "disabled")

        def populate(event=None):
            name = names[action.current()]
            episodes.delete(0, "end")
            for key in groups[name]:
                episodes.insert("end", f"{key}    ·    {len(session.parts(key))} JP segments")
            method.configure(state="readonly" if name == repairs.SEND else "disabled")
            update()

        def select_all():
            episodes.selection_set(0, "end")
            update()

        def apply():
            name, keys = selection()
            via = method.get() if name == repairs.SEND else "agent"
            text = session.describe(name, keys) + "\n\n" + ", ".join(keys[:12])
            if len(keys) > 12:
                text += f" … (+{len(keys)-12})"
            if not messagebox.askyesno(name, text, parent=dialog, default="no"):
                return
            if via == "web" and not messagebox.askyesno(
                    "Web", "Publish this selection to the GitHub Web board?", parent=dialog, default="no"):
                return
            target_paths = session.target_paths_for_keys(keys)
            dialog.destroy()
            self._start("global_repair", target_paths, (session, name, keys, via, via == "web"))

        ttk.Button(bottom, text="Select All", command=select_all).pack(side="left")
        method.pack(side="left", padx=4)
        submit = ttk.Button(bottom, text="Continue…", command=apply)
        submit.pack(side="right")
        ttk.Button(bottom, text="Close", command=dialog.destroy).pack(side="right", padx=4)
        action.bind("<<ComboboxSelected>>", populate)
        episodes.bind("<<ListboxSelect>>", update)
        populate()
        self._style_child_modal(dialog, episodes)
        acquire_modal(dialog)

    def _request(self, action):
        if self.job or self.buttons[action].instate(["disabled"]):
            return
        if action == "revert_wrap_all":
            targets = tuple(r for r in self.rows if getattr(r, "can_revert_wrap", False))
            if not targets:
                return
            w = sum(getattr(r, "wrapped_slots", 0) for r in targets)
            c = sum(getattr(r, "continuation_boxes", 0) for r in targets)
            o = sum(getattr(r, "overflow_boxes", 0) for r in targets)
            il = sum(getattr(r, "illegal_break_slots", 0) for r in targets)
            if not messagebox.askyesno(
                ACTIONS[action],
                f"Revert Auto Word Wrap across {len(targets):,} eligible ADV bundle(s)?\n\n"
                f"Wrapped slots: {w}  ·  PA-04 splits: {c}  ·  >3L boxes: {o}  ·  Illegal breaks: {il}\n\n"
                f"Boxes missing spaces: {sum(getattr(r, 'glued_multiseg_boxes', 0) for r in targets)}\n"
                "Each file receives a verified .bak rollback before writing.\n"
                "Clean open tabs will close. Unsaved edits block recovery.\nContinue?",
                parent=self.window,
                default="no",
            ):
                return
            self._start("revert_wrap_all", targets)
            return
        if action == "revert_wrap":
            selected = self._selected_rows()
            targets = tuple(
                r for r in selected
                if "revert_wrap" in self.allowed(r) and r.sha and not r.item.duplicate
            )
            if not targets:
                return
            if len(targets) == 1:
                self._confirm(targets[0], "revert_wrap", None)
                return
            w = sum(getattr(r, "wrapped_slots", 0) for r in targets)
            c = sum(getattr(r, "continuation_boxes", 0) for r in targets)
            if not messagebox.askyesno(
                ACTIONS[action],
                f"Revert Auto Word Wrap on {len(targets):,} selected ADV bundle(s)?\n\n"
                f"Detected wrapped slots: {w}  ·  PA-04 splits: {c}\n\n"
                f"Boxes missing spaces: {sum(getattr(r, 'glued_multiseg_boxes', 0) for r in targets)}\n"
                "Each file receives a verified .bak rollback before writing.\n"
                "Clean open tabs will close. Unsaved edits block recovery.\nContinue?",
                parent=self.window,
                default="no",
            ):
                return
            self._start("revert_wrap", targets)
            return
        row = self._row()
        if not row:
            return
        if action == "fill":
            self._start("preview", row)
            return
        option = None
        if action == "restore":
            i = self.backups.current()
            if i < 0:
                return
            option = self._backups(row)[i]
        self._confirm(row, action, option)

    def _confirm(self, row, action, option):
        note = {"rename": f"Rename to {row.item.canonical.name}",
                "quarantine": "Move this installed file into quarantine. A copy will be preserved.",
                "repair": "Rebuild the container from CDN and preserve the aligned script.",
                "revert_wrap": "Deterministically unwrap soft breaks and merge verified PA-04 continuation boxes."}.get(action)
        if action == "revert_wrap":
            note += f"\nBoxes missing spaces: {getattr(row, 'glued_multiseg_boxes', 0)}"
        if action == "restore":
            note = f"Replace with verified backup\n{option.path}"
        if action == "fill":
            note = f"Fill {len(option[1])} of {len(row.affected)} affected slots from verified literals."
        if not messagebox.askyesno(ACTIONS[action],
                f"{row.item.path}\n\n{note}\n\nA clean open tab will close. Unsaved edits block recovery."
                "\nContinue?", parent=self.window, default="no"):
            return
        self._start(action, row, option)

    def _undo_merge(self):
        row = self._row()
        if row and messagebox.askyesno("Undo Merge", f"Restore the exact pre-merge backup for "
                                      f"{row.item.relative}?", parent=self.window):
            self._start("undo_merge", row)

    def _review_merge(self, row, preview=None, *, comparison=None):
        from tkinter.scrolledtext import ScrolledText

        dialog = tk.Toplevel(self.window)
        dialog.title(f"Compare with JP · {row.item.relative}")
        dialog.transient(self.window)
        bar = ttk.Frame(dialog)
        bar.pack(side="bottom", fill="x", padx=8, pady=8)
        text = ScrolledText(dialog, width=105, height=30, wrap="word")
        text.insert("1.0", comparison if comparison is not None else preview.display())
        text.configure(state="disabled")
        text.pack(fill="both", expand=True)

        if comparison is not None:
            ttk.Button(bar, text="Close", command=dialog.destroy).pack(side="right")
            return

        def submit(job, option):
            dialog.destroy()
            self._start(job, row, option)

        def load_review():
            path = filedialog.askopenfilename(parent=dialog, filetypes=[("Review", "*.json")])
            if path:
                submit("merge", path)

        def install():
            prompt = (f"Replace only {row.item.relative} with the reviewed draft?\n"
                      f"Accept {len(preview.remaining)} remaining Japanese fields?")
            if messagebox.askyesno("Install reviewed merge", prompt, parent=dialog, default="no"):
                submit("apply_merge", preview)

        ttk.Button(bar, text="Keep installed", command=dialog.destroy).pack(side="left")
        ttk.Button(bar, text="Load review.json…", command=load_review).pack(side="left")
        label = "Export findings & missing lines" if preview.blocked else "Export draft & missing lines"
        ttk.Button(bar, text=label, command=lambda: submit("export_merge", preview)).pack(side="left")
        if (regional_merge.INSTALL_ENABLED and not row.item.duplicate
                and not preview.blocked and not preview.audio):
            ttk.Button(bar, text="Install…", command=install).pack(side="right")

    def _start(self, job, row=None, option=None):
        if self.closed or self.job:
            return
        if any(d.job for d in host.dialogs(self.app)):
            self.status.configure(text="Another bundle tool is busy. Wait for it to finish.")
            return
        if job != "scan":
            is_path_job = job in ("global_repair", "resolve_duplicates")
            check_rows = () if is_path_job else ((row if isinstance(row, tuple) else (row,)) if row is not None else ())
            if not self.selection or (check_rows and not all(any(r is existing for existing in self.rows) for r in check_rows)):
                self.status.configure(text="Results changed. Scan again.")
                return
            try:
                # Keep the scanned file pinned even if the user has switched editor tabs.
                mode = self.mode.get()
                if mode == host.SCOPES[1]:
                    mode = host.LINKED_FILE
                current = host.selection(self.app, mode, self.folder, self.selection.scope)
                if current != self.selection or not current.installed:
                    raise ValueError("Workflow paths changed. Scan again before continuing.")
            except (OSError, ValueError, RuntimeError, config.StoryError) as exc:
                self.invalidate(str(exc))
                return
        if job in ACTIONS and (job not in ("global_repair", "resolve_duplicates") or row):
            try:
                if job in ("global_repair", "resolve_duplicates"):
                    self.reservation = ("many", host.reserve_paths(self.app, row, job))
                elif isinstance(row, tuple):
                    self.reservation = ("many", host.reserve_many(self.app, row, job))
                else:
                    self.reservation = ("one", host.reserve(self.app, row, job))
            except Exception as exc:
                messagebox.showwarning(ACTIONS[job], str(exc), parent=self.window)
                return
        self.job = job
        self.pending = row
        self.cancel = threading.Event()
        self._scan_gen += 1
        self._controls()
        self.status.configure(text={"scan": "Scanning…", "clear": "Clearing cache…",
                                    "compare": "Comparing local and JP fields…",
                                    "merge": "Comparing installed variants with Global and JP…",
                                    "export_merge": "Verifying private draft…",
                                    "preview": "Matching XUAT and backup literals…",
                                    "revert_wrap": "Reverting Auto Word Wrap…",
                                    "revert_wrap_all": "Reverting Auto Word Wrap…"}.get(job, "Recovering…"))
        self.progress.configure(mode="indeterminate")
        self.progress.start()
        thread = threading.Thread(target=_worker, name="Misora installed bundles", daemon=job not in ACTIONS,
                                  args=(self.events, self._scan_gen, self.cancel, job, self.selection, row, option))
        try:
            thread.start()
            self._worker_thread = thread
        except RuntimeError as exc:
            self._complete(None, str(exc))
            return
        self.timer = self.window.after(40, self._poll)

    def _poll(self):
        self.timer = None
        last = None
        while True:
            try:
                gen, kind, payload = self.events.get_nowait()
            except queue.Empty:
                break
            if gen != self._scan_gen:
                continue
            if kind != "progress":
                self._complete(payload if kind == "done" else None, payload if kind == "error" else "")
                return
            last = payload
        if last and not self.cancel.is_set():
            self.status.configure(text=last)
            match = re.match(r"(\d+)/(\d+) ", last)
            if match:
                self.progress.stop()
                self.progress.configure(mode="determinate", maximum=int(match[2]), value=int(match[1]))
        self.timer = self.window.after(40, self._poll)

    def _complete(self, payload, error):
        job, row = self.job, self.pending
        self.job = self.pending = None
        self.progress.stop()
        self.progress.configure(value=0, maximum=100)
        if self.reservation:
            kind, reservation = self.reservation
            self.reservation = None
            if kind == "many":
                success_paths = (
                    tuple(p for p, _rb, _info in payload[0]["reverted"])
                    if (not error and payload and isinstance(payload[0], dict) and "reverted" in payload[0])
                    else None
                )
                host.finish_many(self.app, reservation, job, success_paths)
            else:
                host.finish(self.app, reservation, job, not error)
            if self.closed:
                return
        self._controls()
        if self.cancel.is_set() and job in ("scan", "preview", "compare", "merge"):
            self.status.configure(text="Cancelled. Partial results were discarded.")
            return
        if error:
            self.status.configure(text=error)
            messagebox.showerror(ACTIONS.get(job, self.title), error, parent=self.window)
            return
        result, warnings = payload
        if job in ("scan", "global_repair", "resolve_duplicates"):
            self.rows, backups = result[:2]
            self.repair_session = result[2] if len(result) > 2 else None
            self.backup_map = dict(backups)
            problems = sorted({r.status for r in self.rows} - INFORMATIONAL)
            self.filter.configure(values=(*self.filters, *problems))
            if not self.inspector and self.repair_session is not None:
                if not self.repair_session.actionable_count():
                    self.filter.set("Healthy")
            elif not self.inspector and not problems:
                self.filter.set("All")
            self._filter()
            message = "No matching bundles found." if not self.rows else "Select a bundle to review details."
            if self.repair_session:
                session = self.repair_session
                message = session.summary
                if session.message:
                    messagebox.showinfo(ACTIONS.get(job, "Global Repair"), session.message, parent=self.window)
            self.status.configure(text=" · ".join(warnings) or message)
        elif job == "clear":
            self.invalidate("Cache cleared. Scan again to rebuild it.")
        elif job == "compare":
            self.status.configure(text="Read-only JP comparison.")
            self._review_merge(row, comparison=result)
        elif job == "merge":
            self.status.configure(text=f"{len(result.blocked)} blockers · {len(result.remaining)} JP fields")
            self._review_merge(row, result)
        elif job in ("export_merge", "apply_merge", "undo_merge"):
            note = f"Saved to {result}"
            self.status.configure(text=note)
            messagebox.showinfo("Regional merge", note, parent=self.window)
        elif job == "preview":
            self.status.configure(text=f"{len(result[1])} verified matches.")
            self._confirm(row, "fill", result)
        elif job == "quarantine":
            host.handoff_retranslate(self.app, self.window, row.item, *result)
        elif job in ("revert_wrap", "revert_wrap_all"):
            if isinstance(result, dict):
                reverted_n = len(result["reverted"])
                total_n = result["total"]
                failed = result["failed"]
                header = (
                    f"Cancelled after reverting {reverted_n} of {total_n} bundle(s). "
                    "Already-written files remain on disk with .bak rollbacks."
                    if result["cancelled"]
                    else f"Reverted {reverted_n} of {total_n} bundle(s)."
                )
                lines = [
                    header,
                    f"Unwrapped slots: {result['unwrapped_slots']}   ·   "
                    f"Merged PA-04 boxes: {result['merged_continuations']}   ·   "
                    f"Fixed illegal breaks: {result['fixed_illegal_breaks']}",
                    f"Fixed missing spaces: {result['fixed_glued_boundaries']}",
                ]
                if result["skipped_multibreak"]:
                    lines.append(f"Skipped multi-break slots (preserved): {result['skipped_multibreak']}")
                if failed:
                    lines.append(f"\nSkipped / Failed ({len(failed)}):")
                    for rel, msg in failed[:8]:
                        lines.append(f"  {rel}: {msg}")
                    if len(failed) > 8:
                        lines.append(f"  … and {len(failed) - 8} more")
                self.status.configure(text=header)
                messagebox.showinfo(ACTIONS[job], "\n".join(lines), parent=self.window)
            else:
                rollback, info = result
                note = (
                    f"Unwrapped slots: {info['unwrapped_slots']}   ·   "
                    f"Merged PA-04 boxes: {info['merged_continuations']}   ·   "
                    f"Fixed illegal breaks: {info['fixed_illegal_breaks']}\n"
                    f"Fixed missing spaces: {info.get('fixed_glued_boundaries', 0)}\n"
                    f"Skipped multi-break slots: {info['skipped_multibreak']}\n"
                    f"Rollback file\n{rollback}"
                )
                messagebox.showinfo(ACTIONS[job], note, parent=self.window)
        else:
            if job == "rename":
                note = f"Renamed to {result}"
            else:
                rollback, remaining = result
                note = f"{remaining.status} · {len(remaining.findings)} findings left\nRollback file\n{rollback}"
            messagebox.showinfo(ACTIONS[job], note, parent=self.window)

    def _destroyed(self, event):
        if event.widget is self.window:
            self.close(shutdown=True, destroyed=True)

    def close(self, *, shutdown=False, destroyed=False):
        if self.closed:
            return
        if (self.reservation or self.job == "clear") and not shutdown:
            self.status.configure(text="Wait for the current write to finish before closing.")
            return
        self.closed = True
        self._scan_gen += 1
        if self.cancel:
            self.cancel.set()
        if self.timer:
            with suppress(tk.TclError):
                self.window.after_cancel(self.timer)
            self.timer = None
        if self.reservation:
            worker = getattr(self, "_worker_thread", None)
            if worker and worker.is_alive():
                worker.join(timeout=0.25)
            app, lease = self.app, self.app._bundle_mutating

            def release_when_done():
                if app._bundle_mutating is not lease:
                    return
                if worker and worker.is_alive():
                    with suppress(tk.TclError, RuntimeError):
                        app.after(100, release_when_done)
                else:
                    app._bundle_mutating = ()

            release_when_done()
            self.reservation = None
        self.pending = None
        self.rows = self.filtered = ()
        self.backup_map.clear()
        setattr(self.app, host.DIALOGS[self.inspector], None)
        if not destroyed:
            with suppress(tk.TclError):
                self.progress.stop()
            with suppress(tk.TclError):
                self.window.destroy()
