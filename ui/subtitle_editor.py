"""Movie SubtitleData workspace. The host owns file lifetimes, persistence and undo."""
from __future__ import annotations

import json
import tkinter as tk
from itertools import zip_longest
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from core.subtitle_codec import format_timecode, parse_timecode
from core.subtitle_scripts import FORMATS, read_script, render_script, script_format, write_script


def _time(value):
    return format_timecode(value, "mmss_ms")


def _line(value, limit=160):
    return value[:limit].replace("\r\n", "\n").replace("\n", " ↵ ") + ("…" if len(value) > limit else "")


def _button(parent, label, command, **kwargs):
    kwargs.setdefault("width", 0)
    button = ttk.Button(parent, text=label, command=command, style="Small.TButton", **kwargs)
    button.pack(side="left", padx=2)
    return button


def _readonly(widget, content):
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", content)
    widget.configure(state="disabled")


def _scroll_text(parent, **kwargs):
    holder = ttk.Frame(parent)
    holder.pack(fill="both", expand=True)
    kwargs.setdefault("exportselection", False)
    text = tk.Text(holder, wrap="word", relief="flat", padx=8, pady=5, undo=False, **kwargs)
    scroll = ttk.Scrollbar(holder, command=text.yview)
    text.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    text.pack(fill="both", expand=True)
    return text


class SubtitleWorkspaceController:
    def __init__(self, app):
        self.app = app
        self.session = self.tip = None
        self.menus = []
        self.buttons = []
        self.visible = []
        self.frame = frame = ttk.Frame(app.v_paned, padding=8)
        self.query = tk.StringVar(frame)
        self.filter = tk.StringVar(frame, "All")
        self.source_column = tk.BooleanVar(frame, False)
        self.start = tk.StringVar(frame)
        self.end = tk.StringVar(frame)
        self.typing = "keyboard"
        self.refresh_job = None
        self.last_replace = None

        head = ttk.Frame(frame)
        head.pack(fill="x")
        actions = ttk.Frame(head)
        actions.pack(side="right")
        _button(actions, "Import…", self.import_script)
        _button(actions, "Export…", self.export_script)
        _button(actions, "Inject...", app.on_inject)
        self.identity = ttk.Label(head, anchor="w")
        self.identity.pack(fill="x", expand=True)
        bar = ttk.Frame(frame)
        bar.pack(fill="x", pady=(6, 4))
        self.timing = _button(bar, "Unlock timing", self.toggle_timing)
        self.filters = ttk.Combobox(bar, width=11, state="readonly", textvariable=self.filter,
                                   values=("All", "JP", "Non-JP", "Modified", "Warnings", "Repeats", "Locked"))
        self.filters.pack(side="left", padx=4)
        self.filters.bind("<<ComboboxSelected>>", self.filter_rows)
        self.find = ttk.Entry(bar, exportselection=False, width=12, textvariable=self.query)
        self.find.pack(side="left", fill="x", expand=True)
        self.find.bind("<KeyRelease>", self.filter_rows)
        _button(bar, "Clear", self.clear_filter)
        ttk.Checkbutton(bar, text="Source", variable=self.source_column, command=self.columns).pack(side="left")
        _button(bar, "Raw tree", self.raw_tree)

        panes = tk.PanedWindow(frame, orient="vertical", sashwidth=6, relief="flat", bd=0)
        panes.pack(fill="both", expand=True)
        self.panes = panes
        top = ttk.Frame(panes)
        panes.add(top, stretch="always", minsize=80)
        cols = {"Cue": 44, "State": 78, "Start": 94, "End": 94, "Sec": 55, "CPS": 52,
                "Source": 210, "Subtitle": 240}
        self.tree = tree = ttk.Treeview(top, columns=list(cols), show="headings", selectmode="browse",
                                        style="Movie.Treeview", height=9)
        for key, width in cols.items():
            tree.heading(key, text=key, anchor="w")
            tree.column(key, width=width, minwidth=width if width < 100 else 136, stretch=width > 100)
        self.columns()
        y = ttk.Scrollbar(top, command=tree.yview)
        x = ttk.Scrollbar(top, command=tree.xview, orient="horizontal")
        tree.configure(yscrollcommand=y.set, xscrollcommand=x.set)
        y.pack(side="right", fill="y")
        x.pack(side="bottom", fill="x")
        tree.pack(fill="both", expand=True)
        tree.bind("<<TreeviewSelect>>", self.select)
        for event in ("<Double-1>", "<Return>"):
            tree.bind(event, lambda e: self.focus_text())

        lower = ttk.Frame(panes, padding=(0, 4, 0, 0))
        panes.add(lower, stretch="never", minsize=210)
        nav = ttk.Frame(lower)
        nav.pack(fill="x")
        self.position = ttk.Label(nav)
        self.position.pack(side="left", padx=(0, 5))
        _button(nav, "‹ Prev", lambda: self.move(-1))
        _button(nav, "Next ›", lambda: self.move(1))
        self.lock = _button(nav, "Lock", self.toggle_lock)
        self.restore = _button(nav, "Restore", self.restore_original)
        self.repeat = _button(nav, "Apply to repeats", self.apply_repeats)
        self.metrics = ttk.Label(lower, anchor="w")
        self.metrics.pack(fill="x", pady=3)
        self.original = tk.Text(lower, wrap="word", height=2, width=12, relief="flat", padx=6, pady=2, exportselection=False)
        self.original.pack(fill="x", pady=(0, 3))
        self.text = _scroll_text(lower, height=3, width=15)
        self.text.bind("<<Modified>>", self.edited)
        self.text.bind("<<Paste>>", lambda e: self.clipboard_edit())
        self.text.bind("<<Cut>>", lambda e: self.clipboard_edit())
        self.text.bind("<Return>", self.advance)
        self.text.bind("<Shift-Return>", self.newline)
        timing = ttk.Frame(lower)
        timing.pack(fill="x", pady=4)
        self.times = []
        for label, var in (("In", self.start), ("Out", self.end)):
            ttk.Label(timing, text=label).pack(side="left", padx=3)
            entry = ttk.Entry(timing, exportselection=False, width=12, textvariable=var)
            entry.pack(side="left")
            entry.bind("<Return>", lambda e: self.flush_pending_edits())
            entry.bind("<Escape>", lambda e: self.reset_times())
            self.times.append(entry)
        self.time_apply = _button(timing, "Apply", self.flush_pending_edits)
        self.structural = [_button(timing, name, lambda n=name: self.structure(n))
                           for name in ("Add", "Duplicate", "Delete", "Sort", "Shift…")]
        self.footer = ttk.Label(lower)
        self.footer.pack(fill="x")
        for widget in (tree, self.text, self.original, self.find, self.filters, *self.times):
            app._install_shortcuts_bindtag(widget)
        self.apply_theme()

    def apply_theme(self):
        t = self.app.theme
        fg, bg = t["fg_text"], t["bg_editor"]
        font = self.app._get_dialogue_font_tuple()
        self.panes.configure(bg=t["border"])
        from ui.theme_utils import get_search_hit_palette, get_text_selection_palette
        sel_pal = get_text_selection_palette(t)
        for w in (self.text, self.original):
            w.configure(
                font=font,
                fg=fg,
                bg=bg if w is self.text else t["bg_panel"],
                insertbackground=fg,
                selectbackground=sel_pal["bg"],
                selectforeground=sel_pal["fg"],
                inactiveselectbackground=sel_pal["inactive_bg"],
            )
        hit = get_search_hit_palette(t)
        self.text.tag_configure("search_hit", background=hit["bg"], foreground=hit["fg"], underline=True)
        self.text.tag_raise("search_hit")
        self.text.tag_raise("sel")
        style = ttk.Style(self.frame)
        style.configure("Movie.Treeview", background=bg, fieldbackground=bg, foreground=fg,
                        rowheight=max(24, int(self.app.dialogue_font_size * 2.5)))
        style.map("Movie.Treeview", background=[("selected", "#50438b")], foreground=[("selected", "white")])

    def columns(self):
        self.tree.configure(displaycolumns="#all" if self.source_column.get() else
                            ("Cue", "State", "Start", "End", "Sec", "CPS", "Subtitle"))

    def movie_menus(self):
        labels = {"Import Script (CSIF / Text)...": "Import Subtitles...",
                  "Export Script (CSIF)...": "Export Subtitles...", "Previous Box": "Previous Cue",
                  "Next Box": "Next Cue", "Lock / Unlock Active Box": "Lock / Unlock Cue"}
        blocked = ("Import from XUAT", "Bold (", "Italic (", "Underline (", "Wrap Selection", "NGUI ",
                   "Insert {playername}", "Reset Color", "Select Whole Story", "Copy Script", "Paste Script",
                   "All Script View", "Preview Compiled", "Toggle MTL", "Toggle AI Prompt", "Toggle NGUI",
                   "Clear Dialogue", "Translate Current Box", "Batch Translate Story")
        for menu in (self.app.file_menu, self.app.edit_menu, self.app.view_menu, self.app.tools_menu):
            for i in range((menu.index("end") or 0) + 1):
                if menu.type(i) not in ("command", "checkbutton"):
                    continue
                label = menu.entrycget(i, "label")
                if label in labels or label.startswith(blocked):
                    self.menus.append((menu, i, label, menu.entrycget(i, "state")))
                    if label in labels:
                        menu.entryconfigure(i, label=labels[label])
                    else:
                        menu.entryconfigure(i, state="disabled")
        for button in (self.app.btn_rail_mtl, self.app.btn_rail_ai, self.app.btn_rail_glossary):
            self.buttons.append((button, button.cget("state")))
            button.configure(state="disabled")

    def show(self, session):
        if not self.session:
            self.drawer = self.app._side_drawer_tab if self.app._side_drawer_visible else None
            self.app._close_side_drawer()
            parent = self.app.v_paned
            self.hidden = [(p, parent.panecget(p, "hide")) for p in parent.panes()]
            parent.add(self.frame, stretch="always")
            for p, _ in self.hidden:
                parent.paneconfigure(p, hide=True)
            self.movie_menus()
        if session is not self.session:
            self.dismiss_tip()
            self.last_replace = None
        self.session = session
        self.refresh()
        self.app.view_menu.entryconfigure(self.app._idx_view_preview, state="disabled")
        if not self.app._subtitle_tip_hidden and not self.app._subtitle_tip_seen:
            self.discover()

    def hide(self):
        if not self.session:
            return
        self.dismiss_tip()
        self.cancel_refresh()
        self.session = None
        parent = self.app.v_paned
        for pane, hidden in self.hidden:
            parent.paneconfigure(pane, hide=hidden)
        parent.forget(self.frame)
        for menu, i, label, state in self.menus:
            menu.entryconfigure(i, label=label, state=state)
        self.menus.clear()
        for button, state in self.buttons:
            button.configure(state=state)
        self.buttons.clear()
        self.app._sync_preview_toggle_availability()
        if self.drawer and not getattr(self.app, "_teardown_done", False):
            self.app._open_side_drawer(self.drawer)

    def destroy(self):
        self.dismiss_tip()
        self.cancel_refresh()
        self.frame.destroy()

    def discover(self):
        self.app._subtitle_tip_seen = True
        self.tip = win = tk.Toplevel(self.app)
        win.title("Movie subtitles")
        win.transient(self.app)
        win.resizable(False, False)
        win.geometry(f"+{self.app.winfo_rootx() + 80}+{self.app.winfo_rooty() + 100}")
        body = ttk.Frame(win, padding=18)
        body.pack()
        ttk.Label(body, text="Translate here or bring your own script", font="TkHeadingFont").pack(anchor="w")
        ttk.Label(body, wraplength=375, justify="left", text=(
            "Choose a cue and type. Enter moves on and Shift+Enter adds a line.\n\n"
            "Using Aegisub or Subtitle Edit? Drop one .srt, .ass, .ssa, .vtt or .subtitle.json file "
            "onto the movie, or use File → Import Subtitles. Preview the changes and undo them with Ctrl+Z."
        )).pack(pady=12)
        self.skip = tk.BooleanVar(win, False)
        ttk.Checkbutton(body, text="Do not show again", variable=self.skip).pack(side="left")
        ttk.Button(body, text="Got it", command=self.dismiss_tip).pack(side="right")
        win.protocol("WM_DELETE_WINDOW", self.dismiss_tip)
        win.bind("<Escape>", lambda e: self.dismiss_tip())

    def dismiss_tip(self):
        if self.tip is not None:
            skip = self.skip.get()
            self.tip.destroy()
            self.tip = None
            if skip:
                self.app._subtitle_tip_hidden = True
                if not self.app._save_user_prefs(silent=True):
                    self.app.set_status("Could not save the subtitle tip preference.", is_error=True)

    @property
    def row(self):
        return self.session.doc.rows[self.session.index] if self.session.doc.rows else None

    def cancel_refresh(self):
        if self.refresh_job is not None:
            self.frame.after_cancel(self.refresh_job)
            self.refresh_job = None

    def refresh(self):
        s = self.session
        self.filter.set(s.filter)
        self.query.set(s.query)
        self.timing.configure(text="Lock timing" if s.timing_unlocked else "Unlock timing")
        self.populate()
        self.inspect()

    def populate(self):
        self.cancel_refresh()
        s = self.session
        self.diagnostics = s.doc.analyze_row_diagnostics(s.original)
        rows = s.doc.rows
        query = s.query.casefold()
        self.visible = []
        self.tree.delete(*self.tree.get_children())
        for i, (r, diag) in enumerate(zip(rows, self.diagnostics)):
            old = s.original.by_uid.get(r.uid)
            src = old.text if old else ""
            modified = s.changed(r)
            locked = r.uid in s.locked
            repeat = len(diag.repeat_siblings) > 1
            warn = any(not f.startswith(("REPEAT_", "NON_JP")) for f in diag.flags)
            passes = {"All": True, "Modified": modified, "Locked": locked, "JP": r.text and not r.is_non_jp,
                      "Non-JP": r.is_non_jp, "Warnings": warn, "Repeats": repeat}
            if not passes.get(s.filter, True) or (query and query not in r.text.casefold() and query not in src.casefold()):
                continue
            self.visible.append(i)
            flags = " ".join(k for k, v in (("L", locked), ("*", modified), ("!", warn), ("=", repeat)) if v)
            self.tree.insert("", "end", iid=str(i), values=(
                i + 1, flags, _time(r.start_time), _time(r.end_time), f"{r.duration:.2f}",
                f"{r.cps:.1f}" if r.cps is not None else "—", _line(src), _line(r.text)))
        duration = max((r.end_time for r in rows), default=0)
        self.identity.configure(text=f"Movie   ·   {len(self.visible)}/{len(rows)} cues   ·   {_time(duration)}   ·   {s.doc.asset_name}")
        self.highlight()
        self.update_metrics()

    def highlight(self):
        key = str(self.session.index)
        if self.tree.exists(key):
            if self.tree.selection() != (key,):
                self.tree.selection_set(key)
            self.tree.focus(key)
            self.tree.see(key)

    def update_metrics(self):
        s, r = self.session, self.row
        if not r:
            self.metrics.configure(text="Unlock timing to add a cue or import a track.")
            return
        diag = self.diagnostics[s.index]
        cps = f"{r.cps:.1f} CPS" if r.cps is not None else "— CPS"
        flags = " · ".join(f.lower().replace("_", " ") for f in diag.flags)
        gap = f"   ·   gap {diag.gap_prev:+.2f}s" if diag.gap_prev is not None else ""
        self.metrics.configure(text=f"{r.char_count} chars   ·   {cps}   ·   {r.duration:.3f}s{gap}     {flags}")
        self.repeat.configure(state="normal" if len(diag.repeat_siblings) > 1 else "disabled")

    def inspect(self):
        s, r = self.session, self.row
        locked = bool(r and r.uid in s.locked)
        old = s.original.by_uid.get(r.uid) if r else None
        self.position.configure(text=f"Cue {s.index + 1} / {len(s.doc.rows)}" if r else "Empty track")
        self.lock.configure(text="Unlock cue" if locked else "Lock cue", state="normal" if r else "disabled")
        self.restore.configure(text="Restore both" if s.timing_unlocked else "Restore text",
                               state="normal" if old and not locked else "disabled")
        self.repeat.configure(state="disabled")
        _readonly(self.original, old.text if old else "No source cue")
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        if r:
            self.text.insert("1.0", r.text)
        self.text.mark_set("insert", "1.0")
        self.text.see("1.0")
        self.text.edit_modified(False)
        self.typing = "keyboard"
        if locked or not r:
            self.text.configure(state="disabled")
        self.app._stamp_widget_owner("subtitle", self.app._expected_widget_owner("subtitle"))
        self.reset_times()
        for control in (*self.times, self.time_apply):
            control.configure(state="normal" if r and s.timing_unlocked and not locked else "disabled")
        for button in self.structural:
            action = button.cget("text")
            enabled = s.timing_unlocked and (r or action == "Add") and not (locked and action == "Delete")
            button.configure(state="normal" if enabled else "disabled")
        self.footer.configure(text="Enter  Next cue     Shift+Enter  New line     Ctrl+L  Lock     "
                              "L  Locked    *  Edited    !  Review    =  Repeat")
        self.update_metrics()

    def reset_times(self):
        r = self.row
        self.start.set(_time(r.start_time) if r else "")
        self.end.set(_time(r.end_time) if r else "")

    def filter_rows(self, event=None):
        if not self.session or not self.flush_pending_edits():
            return
        s = self.session
        s.filter, s.query = self.filter.get(), self.query.get()
        self.populate()
        if self.visible and s.index not in self.visible:
            self.go(self.visible[0])

    def clear_filter(self):
        self.query.set("")
        self.filter.set("All")
        self.filter_rows()

    def go(self, i):
        if not self.flush_pending_edits():
            self.highlight()
            return False
        self.session.index = i
        self.highlight()
        self.inspect()
        return True

    def select(self, event):
        selected = self.tree.selection()
        if self.session and selected and int(selected[0]) != self.session.index:
            self.go(int(selected[0]))

    def move(self, direction):
        if self.session:
            indices = self.visible if direction > 0 else reversed(self.visible)
            for i in indices:
                if (i - self.session.index) * direction > 0:
                    self.go(i)
                    return
            self.flush_pending_edits()
            self.app.set_status("End of visible cues." if direction > 0 else "First visible cue.")

    def focus_text(self):
        self.text.focus_set()
        return "break"

    def advance(self, event):
        self.move(1)
        return self.focus_text()

    def newline(self, event):
        if str(self.text.cget("state")) == "normal":
            if self.text.tag_ranges("sel"):
                self.text.delete("sel.first", "sel.last")
            self.text.insert("insert", "\n")
        return "break"

    def clipboard_edit(self):
        self.typing = "paste"

    def edited(self, event):
        if self.text.edit_modified():
            self.text.edit_modified(False)
            if self.session and self.app._widget_owner_matches("subtitle"):
                self.commit_text()

    def publish(self, draft, index, label, source=None):
        s, app = self.session, self.app
        if s is None or app.subtitle_session is not s or app.open_documents.get(app.current_file_path, {}).get("subtitle") is not s:
            raise ValueError("The active movie changed. Please try again.")
        if not s.commit(app.undo_journal, app.current_file_path, draft, index, label, source):
            return False
        app._mark_document_dirty(app.current_file_path)
        app._dirty_state_changed()
        if source in ("keyboard", "paste"):
            self.cancel_refresh()
            self.refresh_job = self.frame.after(160, self.populate)
        else:
            if index not in self.visible or len(draft.rows) != len(self.diagnostics):
                s.query, s.filter = "", "All"
            self.refresh()
        return True

    def commit_text(self):
        s, r = self.session, self.row
        if not r or r.uid in s.locked:
            return True
        value = self.text.get("1.0", "end-1c")
        source, self.typing = self.typing, "keyboard"
        if value == r.text:
            return True
        try:
            if "\0" in value:
                raise ValueError("Remove the NUL character from this cue.")
            draft = s.stage_cue()
            draft.set_row_text(s.index, value)
            self.publish(draft, s.index, f"Edit cue {s.index + 1}", source)
            return True
        except ValueError as exc:
            self.app.set_status(str(exc), is_error=True)
            return False

    def flush_pending_edits(self):
        s = self.session
        if not s or s is not self.app.subtitle_session or not self.app._widget_owner_matches("subtitle"):
            return True
        if not self.commit_text():
            return False
        r = self.row
        if r and s.timing_unlocked and r.uid not in s.locked:
            try:
                a, b = self.start.get(), self.end.get()
                if (a, b) != (_time(r.start_time), _time(r.end_time)):
                    draft = s.stage_cue()
                    draft.set_row_timing(s.index, r.start_time if a == _time(r.start_time) else parse_timecode(a),
                                         r.end_time if b == _time(r.end_time) else parse_timecode(b))
                    self.publish(draft, s.index, "Adjust cue timing", "timing")
                    self.reset_times()
            except ValueError as exc:
                self.app.set_status(f"{exc}  Use mm:ss.mmm or seconds. Esc resets both times.", is_error=True)
                return False
        return True

    def toggle_lock(self):
        if self.row and self.flush_pending_edits():
            self.session.locked.symmetric_difference_update({self.row.uid})
            self.refresh()

    def toggle_timing(self):
        if self.flush_pending_edits():
            self.session.timing_unlocked = not self.session.timing_unlocked
            self.inspect()
            self.timing.configure(text="Lock timing" if self.session.timing_unlocked else "Unlock timing")

    def restore_original(self):
        if not self.flush_pending_edits():
            return
        s = self.session
        old = s.original.by_uid.get(self.row.uid)
        if old is None:
            return
        draft = s.stage_cue()
        draft.set_row_text(s.index, old.text)
        if s.timing_unlocked:
            draft.set_row_timing(s.index, old.start_time, old.end_time)
        self.publish(draft, s.index, "Restore original cue", "restore")

    def apply_repeats(self):
        if not self.flush_pending_edits():
            return
        s = self.session
        siblings = s.doc.analyze_row_diagnostics(s.original)[s.index].repeat_siblings
        targets = [i for i in siblings if s.doc.rows[i].uid not in s.locked and s.doc.rows[i].text != self.row.text]
        if not targets:
            self.app.set_status("All matching cues are locked or already identical.")
            return
        if messagebox.askokcancel("Apply to repeats", f"Copy this text to {len(targets)} other unlocked cues?",
                                  parent=self.app) and s is self.session:
            draft = s.stage()
            for i in targets:
                draft.set_row_text(i, self.row.text)
            self.publish(draft, s.index, "Apply text to repeated cues")

    def structure(self, action):
        if not self.session.timing_unlocked or not self.flush_pending_edits():
            return
        s, r = self.session, self.row
        if action == "Shift…":
            self.populate()
        draft, idx = s.stage(), s.index
        try:
            if action == "Delete":
                if r.uid in s.locked or not messagebox.askokcancel(
                    "Delete cue", f"Remove cue {idx + 1} from the track?", parent=self.app
                ):
                    return
                draft.delete_row(idx)
                idx = max(0, min(idx, len(draft.rows) - 1))
            elif action == "Shift…":
                targets = [i for i in self.visible if draft.rows[i].uid not in s.locked]
                if not targets:
                    self.app.set_status("No visible unlocked cues to shift.")
                    return
                amount = simpledialog.askfloat(
                    "Shift subtitle timing",
                    f"Shift {len(targets)} visible, unlocked cue(s) by how many seconds?\n"
                    "Use a negative value to move earlier. No cue may start before zero.",
                    parent=self.app,
                )
                if not amount or s is not self.session:
                    return
                draft.shift_timings(amount, indices=targets)
            elif action == "Sort":
                draft.sort_by_start_time()
                idx = next(i for i, item in enumerate(draft.rows) if item.uid == r.uid)
            else:
                idx = idx + 1 if r else 0
                start = r.end_time if r else 0.0
                if action == "Duplicate":
                    draft.rows.insert(idx, r.clone(preserve_uid=False))
                else:
                    end = start + 2
                    if idx < len(draft.rows) and draft.rows[idx].start_time > start:
                        end = min(end, draft.rows[idx].start_time)
                    draft.insert_row(idx, start, end)
            self.publish(draft, idx, f"{action} subtitle cue")
            if action == "Add":
                self.focus_text()
        except ValueError as exc:
            messagebox.showerror("Cue edit", str(exc), parent=self.app)

    def jump(self, result):
        if not self.flush_pending_edits():
            return
        i = result.box_index
        if (getattr(result, "file_type", "") != "subtitle_bundle" or not isinstance(i, int)
                or not 0 <= i < len(self.session.doc.rows) or self.session.doc.rows[i].text != result.full_text):
            self.app.set_status("That cue changed. Search again for current results.")
            return
        self.session.index = i
        self.session.query, self.session.filter = "", "All"
        self.refresh()
        self.text.tag_add("search_hit", f"1.0+{result.start_pos}c", f"1.0+{result.end_pos}c")
        self.text.tag_raise("search_hit")
        self.text.tag_raise("sel")
        self.text.see(f"1.0+{result.start_pos}c")
        self.last_replace = (self.search_key(), self.row.uid, self.row.text, result.start_pos)

    def search_key(self):
        return (self.app.search_var.get(), self.app.var_regex.get(), self.app.var_case.get(),
                self.app.var_ignore_ws.get())

    def replace(self, matcher, replacement, regex, ignore_ws, *, all_rows):
        if not self.flush_pending_edits():
            return
        s = self.session
        draft = s.stage()
        count = 0
        first = None
        try:
            if all_rows:
                for i, row in enumerate(draft.rows):
                    if row.uid in s.locked:
                        continue
                    value, n = self.app._apply_compiled_replacement(row.text, matcher, replacement,
                                                                     is_regex=regex, ignore_ws=ignore_ws)
                    if n and value != row.text:
                        draft.set_row_text(i, value)
                        count += n
                        if first is None:
                            first = i
                self.last_replace = None
            elif draft.rows:
                import re
                from core.search_engine import validate_safe_regex_pattern
                key = self.search_key()
                flags = 0 if key[2] else re.IGNORECASE
                if regex:
                    validate_safe_regex_pattern(key[0], flags)
                rx = re.compile(key[0], flags) if regex else None
                start = 0
                if self.last_replace and self.last_replace[:3] == (key, self.row.uid, self.row.text):
                    start = self.last_replace[3]
                for step in range(len(draft.rows) + 1):
                    i = (s.index + step) % len(draft.rows)
                    r = draft.rows[i]
                    if r.uid in s.locked:
                        continue
                    for a, b, _ in matcher(r.text):
                        if (not step and a < start) or (step == len(draft.rows) and a >= start):
                            continue
                        insert = rx.match(r.text, a).expand(replacement) if rx else replacement
                        value = r.text[:a] + insert + r.text[b:]
                        if value == r.text:
                            continue
                        draft.set_row_text(i, value)
                        self.last_replace = (key, r.uid, value, a + len(insert))
                        first, count = i, 1
                        break
                    if count:
                        break
            if count:
                s.query, s.filter = "", "All"
                self.publish(draft, first, "Replace all subtitles" if all_rows else "Replace in cue")
            self.app.set_status(f"{count} replacement(s)   ·   {len(s.locked)} locked cue(s) excluded")
        except Exception as exc:
            messagebox.showerror("Replace subtitles", str(exc), parent=self.app)

    def raw_tree(self):
        if not self.flush_pending_edits():
            return
        doc = self.session.doc
        win = tk.Toplevel(self.app)
        win.title(f"{doc.asset_name}   ·   path {doc.meta.path_id}   ·   Read-only snapshot")
        win.transient(self.app)
        text = _scroll_text(win, height=26, width=84)
        _readonly(text, json.dumps(doc.to_typetree(), ensure_ascii=False, indent=2, default=str))

    def import_cues(self, source_path, cues, notes=None):
        if not self.flush_pending_edits():
            return False
        self.dismiss_tip()
        s = self.session
        if s is None:
            return False
        try:
            path = Path(source_path)
            note_list = list(notes or [])
            before = s.doc.canonical_checkpoint_digest(), s.locked.copy(), s.timing_unlocked
            mode = self.preview(path, cues, note_list)
            if mode is None:
                return False
            if (s is not self.session or s is not self.app.subtitle_session or not self.flush_pending_edits()
                    or before != (s.doc.canonical_checkpoint_digest(), s.locked, s.timing_unlocked)):
                raise ValueError("The target changed during preview. Open the script again.")
            draft = s.stage_import(cues, full=mode == "track")
            index = s.index if len(cues) == len(s.doc.rows) else 0
            if self.publish(draft, index, "Import subtitles"):
                self.app.set_status(f"Imported {path.name}   ·   Ctrl+Z to undo   ·   Save bundle to repack")
                return True
            self.app.set_status("No subtitle changes.")
            return False
        except Exception as exc:
            messagebox.showerror("Could not import subtitles", str(exc), parent=self.app)
            return False

    def import_script(self, file_path=None):
        if not self.flush_pending_edits():
            return
        self.dismiss_tip()
        s = self.session
        chosen = file_path or filedialog.askopenfilename(
            title="Import subtitles", parent=self.app, initialdir=self.app.current_file_path.parent,
            filetypes=[("Subtitle scripts", " ".join("*" + ext for ext in FORMATS)),
                       *((label, "*" + ext) for ext, label in FORMATS.items())])
        if not chosen or s is not self.session:
            return
        try:
            path = Path(chosen)
            cues, notes = read_script(path, s.doc)
        except Exception as exc:
            messagebox.showerror("Could not import subtitles", str(exc), parent=self.app)
            return
        self.import_cues(path, cues, notes)

    def preview(self, path, cues, notes):
        s = self.session
        rows = s.doc.rows
        equal = len(cues) == len(rows)
        track_ok = s.timing_unlocked and not s.locked and (equal or not any(r.extra_fields for r in rows))
        drift = sum(abs(r.start_time - a) > 0.011 or abs(r.end_time - b) > 0.011
                    for r, (a, b, _) in zip(rows, cues))
        issues = sum(b <= a or (i > 0 and a < cues[i - 1][1]) for i, (a, b, _) in enumerate(cues))
        if drift:
            notes.append(f"{drift} paired cue(s) differ by more than 11 ms. Check alignment by order.")
        if issues:
            notes.append(f"{issues} incoming cue(s) overlap or have nonpositive duration.")
        if not equal:
            notes.append("Cue counts differ. Replacing the track creates new cues and drops the source pairing.")
        if not track_ok:
            if not equal and any(r.extra_fields for r in rows):
                notes.append("Bundle-specific row fields prevent a cue count change.")
            else:
                notes.append("Unlock timing and all cues in the workspace to replace the track.")
        win = tk.Toplevel(self.app)
        win.transient(self.app)
        win.title("Review subtitles")
        win.geometry(f"{min(850, win.winfo_screenwidth() - 60)}x{min(670, win.winfo_screenheight() - 100)}")
        win.minsize(480, 400)
        body = ttk.Frame(win, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"{path.name}  →  {self.app.current_file_path.name}", font="TkHeadingFont").pack(anchor="w")
        ttk.Label(body, text=f"{len(cues)} incoming   ·   {len(rows)} in bundle   ·   {len(s.locked)} locked").pack(anchor="w")
        ttk.Label(body, text="\n".join(notes), wraplength=690, justify="left").pack(anchor="w", pady=8)
        mode = tk.StringVar(win, "text" if equal else "track" if track_ok else "")
        result = []
        page = 0
        footer = ttk.Frame(body)
        footer.pack(side="bottom", fill="x", pady=(8, 0))
        summary = ttk.Label(body)
        options = ttk.Frame(body)
        options.pack(fill="x")
        summary.pack(anchor="w", pady=4)
        display = _scroll_text(body, width=40, height=6, bg=self.app.theme["bg_editor"], fg=self.app.theme["fg_text"])

        def confirm():
            result.append(mode.get())
            win.destroy()

        apply = ttk.Button(footer, text="Apply as one edit", command=confirm)
        apply.pack(side="right")
        ttk.Button(footer, text="Cancel", command=win.destroy).pack(side="right", padx=6)
        previous = _button(footer, "‹ Back", lambda: render(-1))
        more = _button(footer, "More ›", lambda: render(1))

        def render(direction=0):
            nonlocal page
            page = page + direction if direction else 0
            full = mode.get() == "track"
            lines = []
            changed = 0
            total = max(len(rows), len(cues))
            for i, (old, cue) in enumerate(zip_longest(rows, cues)):
                prior = (old.start_time, old.end_time, old.text) if old else None
                locked = old and old.uid in s.locked
                new = cue
                if not full and equal:
                    new = prior if locked else (prior[0], prior[1], cue[2])
                if new != prior:
                    changed += 1
                if page * 40 <= i < (page + 1) * 40:
                    tag = "locked · skipped" if locked else "changed" if new != prior else "unchanged"
                    lines.append(f"#{i + 1}   {tag}")
                    for prefix, item in (("Before", prior), ("Incoming" if not mode.get() else "After", new)):
                        if item:
                            lines.append(f"{prefix}    {_time(item[0])} – {_time(item[1])}    {item[2]}")
                        else:
                            lines.append(f"{prefix}    —")
                    lines.append("")
            _readonly(display, "\n".join(lines))
            status = f"{changed} cue(s) would change" if mode.get() else "Preview only · no available import mode"
            summary.configure(text=f"{status}    ·    {page * 40 + 1}–{min(total, (page + 1) * 40)} of {total}")
            apply.configure(state="normal" if mode.get() and changed else "disabled")
            previous.configure(state="normal" if page else "disabled")
            more.configure(state="normal" if (page + 1) * 40 < total else "disabled")

        for name, caption, enabled in (
            ("text", "Text by cue order  ·  keep exact bundle times and skip locked cues", equal),
            ("track", "Replace the entire track  ·  use incoming times and text", track_ok),
        ):
            ttk.Radiobutton(options, text=caption, value=name, variable=mode, command=render,
                            state="normal" if enabled else "disabled").pack(anchor="w")
        try:
            render()
            win.bind("<Escape>", lambda e: win.destroy())
            win.grab_set()
            self.app.wait_window(win)
        finally:
            if win.winfo_exists():
                win.destroy()
        return result[0] if result else None

    def export_script(self, file_path=None):
        if not self.flush_pending_edits():
            return None
        s = self.session
        if not s.doc.rows:
            messagebox.showinfo("Empty track", "Add a cue before exporting.", parent=self.app)
            return None
        types = {f"{name} (*{ext})": ext for ext, name in FORMATS.items()}
        choice = tk.StringVar(self.frame, next(iter(types)))
        selected = file_path or filedialog.asksaveasfilename(
            parent=self.app, title="Export subtitles", initialdir=self.app.current_file_path.parent,
            initialfile=self.app.current_file_path.stem, typevariable=choice,
            filetypes=[(name, "*" + ext) for name, ext in types.items()], confirmoverwrite=False)
        if not selected or s is not self.session:
            return None
        path = Path(selected)
        if not path.suffix:
            path = path.with_name(path.name + types.get(choice.get(), ".srt"))
        elif (path.suffix.lower() == ".json" and not script_format(path)
              and types.get(choice.get()) == ".subtitle.json"):
            path = path.with_suffix(".subtitle.json")
        try:
            ext = script_format(path)
            if not ext or path.resolve() in self.app.open_documents or path.is_symlink():
                raise ValueError("Choose a separate .srt, .ass, .ssa, .vtt or .subtitle.json file.")
            content, warnings = render_script(s.doc, ext)
            if warnings and not messagebox.askokcancel(
                "Export with timing changes?", "\n".join(warnings[:5]) + "\nThe bundle is unchanged.", parent=self.app
            ):
                return None
            if path.exists() and not messagebox.askyesno("Replace script?", f"Overwrite {path}?", parent=self.app):
                return None
            if s is not self.session:
                return None
            if not self.app._guard_save_plain_text_xu003(content, path):
                return None
            write_script(path, content)
            precision = "exact timing" if ext == ".subtitle.json" else "10 ms" if ext in (".ass", ".ssa") else "1 ms"
            self.app.set_status(f"Exported {path.name}   ·   {len(s.doc.rows)} cues   ·   {precision}")
            return path
        except Exception as exc:
            messagebox.showerror("Could not export subtitles", str(exc), parent=self.app)
            return None
