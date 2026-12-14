"""UI-thread XUAT cache presentation and conflict review. No document mutations."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import ttk

from assets.icon import apply_window_icon
from core.xuat_index import ACTIVE, ARCHIVE, BACKUP, CacheState, ConflictChoices, match_box, read_indexed_source
from core.text_encoding import split_lines_preserve_eol
from ui.legacy_seam import resolve_legacy_callable
from ui.widgets import create_tooltip

ENGINE = "XUAT Cache"
# The requested #64748B on #F1F5F9 measures 4.34:1. Use the nearest darker slate.
PILLS = {
    ACTIVE: ("", "#DCFCE7", "#166534"),
    BACKUP: ("Misora Backup", "#DBEAFE", "#1E40AF"),
    ARCHIVE: ("XUAT Archive", "#FEF3C7", "#92400E"),
    None: ("No match", "#F1F5F9", "#627188"),
}


def _uid(box):
    from ui.mixins.mtl_drawer import _fallback_get_box_uid
    return resolve_legacy_callable("_get_box_uid", _fallback_get_box_uid)(box)


def lookup(app, box):
    return match_box(app.xuat_entries, _uid(box), box.clean_text,
                     getattr(app, "_original_jp_by_uid", {}), getattr(app, "sync_manager", None))


def _describe(row):
    label = f"\nHeader source · {row.source_label}" if row.source_label else ""
    return f"{row.category} · line {row.line_number}\n{row.file_path}{label}"


def _selection(app, match):
    ctx = app._mtl_all_ctx_key(match.uid, ENGINE)
    choice = app._xuat_choices.get(ctx)
    if choice:
        revision, batch, prior, row = choice
        if (revision == app._xuat_revision and prior == match
                and (batch is None or batch == app._mtl_all_batch_gen)):
            return row
    return None


def usable(app):
    snapshot = app.xuat_entries
    return (snapshot is not None and not app._xuat_loading and snapshot.complete
            and vars(app).get("_xuat_state", snapshot.state) in
            (CacheState.READY_EMPTY, CacheState.READY_WITH_DATA)
            and snapshot.sources == app._cache_sources()
            and ("_xuat_build_candidates" not in vars(app)
                 or app._xuat_build_candidates == app._xuat_candidates()))


def valid(app, box):
    return usable(app) and _selection(app, lookup(app, box)) is not None


def sync_card(app):
    card = app._mtl_drawer_cards.get(ENGINE)
    if not card or "pill" not in card:
        return
    active = app._get_mtl_drawer_active_box()
    match = lookup(app, active[1]) if active else None
    row = None
    if match and usable(app):
        row = _selection(app, match) or match.preferred
    conflict = bool(match and match.conflict and not row)
    text, bg, fg = PILLS[row.category if row else None]
    text = text or row.file_path.name
    hint = _describe(row) if row else "No matching translation"
    if app._xuat_loading:
        text, hint = "Checking sources", "Waiting for the current XUAT scan."
    elif app.xuat_entries is not None and app.xuat_entries.problem:
        text = "Scan incomplete"
        hint = f"{app.xuat_entries.problem}. Inspect available rows or fix the source and refresh."
    elif not usable(app):
        text, hint = "Refresh required", "Check enabled XUAT sources before applying."
    elif conflict:
        text = "Review conflicts"
        hint = "Click to review all conflicting translations and their sources."
    if match and not match.registered:
        text += " *"
        hint += "\n* Using current text. No registered Japanese key."
    if match and len(match.rows) > 1:
        hint += f"\n{len(match.rows)} source rows · click to inspect"
    card["pill"].configure(text=text, bg=bg, fg=fg, cursor="hand2" if match and match.rows else "")
    for name in ("pill", "btn_open"):
        card[name]._tooltip.set_text(hint)
    card["btn_open"].configure(state="normal" if row else "disabled")
    card["btn_apply"].configure(state="normal" if row else "disabled")
    card["source"] = row
    card["context"] = (app._mtl_all_ctx_key(match.uid, ENGINE), app._xuat_revision, match) if match else None
    scratch = card["scratchpad"]
    scratch.delete("1.0", "end")
    if row:
        scratch.insert("1.0", row.value)
    scratch.edit_reset()


def card_valid(app, box, card):
    if not card.get("source") or not usable(app):
        return False
    match = lookup(app, box)
    return (app._cache_sources() == app.xuat_entries.sources
            and card.get("context") == (app._mtl_all_ctx_key(match.uid, ENGINE), app._xuat_revision, match)
            and card["source"] == (_selection(app, match) or match.preferred))


def _open_file(app):
    card = app._mtl_drawer_cards[ENGINE]
    active = app._get_mtl_drawer_active_box()
    if not active or not card_valid(app, active[1], card):
        app.show_toast("Refresh XUAT Cache to check this source.")
        return
    row = card["source"]
    snapshot = app.xuat_entries
    seq = app._xuat_index_seq
    index = snapshot.enabled[row.category]
    result = queue.SimpleQueue()

    def read():
        try:
            result.put((split_lines_preserve_eol(read_indexed_source(index, row)), None))
        except Exception as exc:
            result.put((None, str(exc)))

    def display():
        app._xuat_view_poll = None
        if getattr(app, "_destroyed", False) or seq != app._xuat_index_seq:
            return
        try:
            lines, error = result.get_nowait()
        except queue.Empty:
            app._xuat_view_poll = app.after(30, display)
            return
        current = app._get_mtl_drawer_active_box()
        if error:
            app.show_toast(f"{error}. Refresh XUAT Cache.")
        elif current and card.get("source") == row and card_valid(app, current[1], card):
            _viewer(app, row, lines)

    if vars(app).get("_xuat_view_poll"):
        app.after_cancel(app._xuat_view_poll)
    threading.Thread(target=read, daemon=True).start()
    display()


def _style_window(win, app):
    win.configure(bg=app.theme["bg_panel"])
    apply_window_icon(win)
    return dict(background=app.theme["bg_editor"], foreground=app.theme["fg_text"],
                insertbackground=app.theme["fg_text"])


def _viewer(app, row, lines):
    path = row.file_path
    win = tk.Toplevel(app)
    colors = _style_window(win, app)
    win.title(f"{path.name} · Read only")
    win.transient(app)
    ttk.Label(win, text=_describe(row), padding=10).pack(anchor="w")
    view = tk.Text(win, width=92, height=24, wrap="none", **colors)
    for axis in ("x", "y"):
        bar = ttk.Scrollbar(win, orient="horizontal" if axis == "x" else "vertical",
                            command=getattr(view, axis + "view"))
        view.configure(**{axis + "scrollcommand": bar.set})
        bar.pack(side="bottom" if axis == "x" else "right", fill=axis)
    view.pack(fill="both", expand=True)
    view.insert("1.0", "\n".join(line for line, _ in lines))
    view.tag_configure("hit", background="#FEF3C7", foreground="#92400E")
    view.tag_add("hit", f"{row.line_number}.0", f"{row.line_number}.end")
    view.configure(state="disabled")
    view.see(f"{row.line_number}.0")


def build_header(app, frame, header):
    pill = tk.Label(header, anchor="w", padx=4, pady=2, width=1, font=("Segoe UI", 8, "bold"))
    pill.pack(side="left", padx=(4, 0), fill="x", expand=True)
    pill.bind("<Button-1>", lambda _: refresh_dialogue(app, inspect=True))
    actions = tk.Frame(frame, bg=app.theme["bg_panel"])
    actions.pack(fill="x", padx=6, pady=(2, 5))
    controls = {"pill": pill}
    for col, (key, label, callback) in enumerate((
        ("btn_open", "Open File", lambda: _open_file(app)),
        ("btn_config", "Config", lambda: app._open_options_dialog(category="mtl")),
        ("btn_refresh", "Refresh", lambda: refresh_dialogue(app)),
    )):
        actions.columnconfigure(col, weight=1, uniform="action")
        button = ttk.Button(actions, text=label, width=7, style="Small.TButton", command=callback)
        button.grid(row=0, column=col, sticky="ew", padx=1)
        controls[key] = button
    for widget in (pill, controls["btn_open"]):
        create_tooltip(widget, "No matching translation", delay_ms=350)
    return controls


class Review(tk.Toplevel):
    """Bound both dimensions. One box per page and at most eight source rows."""
    PAGE = 8

    def __init__(self, parent, items):
        super().__init__(parent)
        self.transient(parent)
        colors = _style_window(self, getattr(parent, "app", parent))
        self.title("Review XUAT translations")
        self.geometry("780x520")
        self.minsize(620, 450)
        self.items = items
        self.read_only = any(match.problem for _, match in items)
        self.choices = ConflictChoices()
        self.accepted = False
        self.pos = self.start = 0
        self.header = ttk.Label(self, font=("Segoe UI", 11, "bold"), padding=(14, 12, 14, 5))
        self.header.pack(anchor="w")
        self.key = ttk.Label(self, padding=(14, 0, 14, 8))
        self.key.pack(anchor="w")
        nav = ttk.Frame(self, padding=12)
        nav.pack(side="bottom", fill="x")
        for name, delta in (("Previous box", -1), ("Next box", 1)):
            ttk.Button(nav, text=name, command=lambda d=delta: self.move(d)).pack(side="left", padx=2)
        if self.read_only:
            ttk.Button(nav, text="Close", command=self.destroy).pack(side="right")
        else:
            ttk.Button(nav, text="Done", command=self.finish).pack(side="right", padx=3)
            ttk.Button(nav, text="Cancel", command=self.destroy).pack(side="right")
        tools = ttk.Frame(self, padding=(14, 6))
        tools.pack(side="bottom", fill="x")
        self.one = ttk.Button(tools, text="Choose for this box", command=lambda: self.pick(False))
        self.one.pack(side="left")
        self.group = ttk.Button(tools, text="Choose for identical matches", command=lambda: self.pick(True))
        self.group.pack(side="left", padx=5)
        for label, delta in (("Next rows", 1), ("Prev rows", -1)):
            ttk.Button(tools, text=label, command=lambda d=delta: self.move(0, d)).pack(side="right")
        self.detail = tk.Text(self, height=5, wrap="word", padx=8, pady=6, relief="flat",
                              **colors, font=("Segoe UI", 9))
        self.detail.pack(side="bottom", fill="x", padx=14)
        self.grid_rows = ttk.Treeview(self, columns=("value", "category", "location"),
                                      show="headings", selectmode="browse", height=self.PAGE)
        for key, title, width in (("value", "Translation", 295), ("category", "Source", 175),
                                  ("location", "File and line", 202)):
            self.grid_rows.heading(key, text=title, anchor="w")
            self.grid_rows.column(key, width=width, minwidth=95)
        self.grid_rows.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        self.grid_rows.bind("<<TreeviewSelect>>", self.preview)
        self.bind("<Escape>", lambda _: self.destroy())
        self.move(0)
        self.grab_set()

    def move(self, boxes, pages=0):
        self.pos = min(max(0, self.pos + boxes), len(self.items) - 1)
        number, self.match = self.items[self.pos]
        rows = self.match.rows
        self.start = 0 if boxes else min(max(0, self.start + pages * self.PAGE),
                                         (len(rows) - 1) // self.PAGE * self.PAGE)
        chosen = self.choices.selected(self.match)
        self.header.configure(text=f"Box {number}    ·    {self.pos+1} of {len(self.items)}    ·    "
                              f"Rows {self.start+1}–{min(len(rows), self.start+self.PAGE)} of {len(rows)}"
                              + ("    ✓ Chosen" if chosen else "    ·    Unresolved"))
        if self.match.problem:
            self.header.configure(text=f"Read only · {self.match.problem} · Box {number}", wraplength=710)
        self.key.configure(text=("Registered JP" if self.match.registered else "Current text *") +
                           "   " + self.match.key.replace("\n", " ")[:80])
        self.grid_rows.delete(*self.grid_rows.get_children())
        for i, row in enumerate(rows[self.start:self.start+self.PAGE], self.start):
            label = ("✓ " if chosen == row else "") + row.value.replace("\n", " ")
            self.grid_rows.insert("", "end", iid=str(i), values=(label, row.category, row.provenance))
        self.preview()

    def preview(self, _event=None):
        selected = self.grid_rows.selection()
        can_choose = selected and not self.read_only
        self.one.configure(state="normal" if can_choose else "disabled")
        self.group.configure(state="normal" if can_choose and self.match.registered and len(self.items)>1
                             else "disabled")
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        if selected:
            row = self.match.rows[int(selected[0])]
            self.detail.insert("1.0", _describe(row) + "\n" + row.value)
        elif self.read_only:
            self.detail.insert("1.0", "Incomplete scan. Inspect available sources only. "
                               "Fix or disable the failed source, then refresh before applying.")
        else:
            self.detail.insert("1.0", "Select a source to see its full path and translation. "
                               "Done skips unresolved boxes. Individual choices override group choices.")
        self.detail.configure(state="disabled")

    def pick(self, group):
        selected = self.grid_rows.selection()
        if selected and not self.read_only:
            self.choices.choose(self.match, self.match.rows[int(selected[0])], group)
            self.move(0)

    def finish(self):
        self.accepted = True
        self.destroy()


def review_matches(parent, items, *, inspect=False):
    """One review per request. Restore the invoking dialog's modal grab."""
    conflicts = [(n, m) for n, m in items if m.conflict or (inspect and m.rows)]
    if not conflicts:
        return ConflictChoices()
    previous = parent.grab_current()
    review = Review(parent, conflicts)
    try:
        parent.wait_window(review)
    except tk.TclError:
        return None
    finally:
        try:
            if previous is not None and previous.winfo_exists() and not parent.grab_current():
                previous.grab_set()
        except tk.TclError:
            # A nested event loop can destroy the dialog, its owner or Tcl itself.
            pass
    return review.choices if review.accepted else None


def refresh_engines(app, engines, bypass_cache):
    active = app._get_mtl_drawer_active_box()
    if not active or not engines:
        return
    if not app.mtl_config.use_xuat_cache:
        for eng in engines:
            app._dispatch_mtl_drawer_engine(eng, bypass_cache=bypass_cache)
        return

    def ready(status, message, decisions):
        if getattr(app, "_destroyed", False) or app._get_mtl_drawer_active_box() != active:
            return
        if status != "success":
            app.show_toast(message)
            return
        if decisions[active[0]][0].rows:
            app.show_toast("XUAT matched. Review the source in the XUAT Cache card.")
            return
        for eng in engines:
            if eng != ENGINE:
                app._dispatch_mtl_drawer_engine(eng, bypass_cache=bypass_cache)

    refresh(app, [active], on_terminal=ready)


def refresh_dialogue(app, inspect=False):
    active = app._get_mtl_drawer_active_box()
    refresh(app, [active] if active else [], inspect=inspect)


def refresh(app, targets, *, batch=None, inspect=False, parent=None, on_terminal=None):
    """One generation, one terminal notification. Legacy dialogs own their own results."""
    doc, path = app.current_doc, app.current_file_path
    pending = [(i, _uid(box), box.clean_text) for i, box in targets]
    finished = False
    generation = None

    def finish(status, message, decisions=None):
        nonlocal finished
        if finished:
            return
        finished = True
        if on_terminal:
            on_terminal(status, message, decisions or {})
        elif status != "success" and not getattr(app, "_destroyed", False):
            app.show_toast(message)

    def superseded():
        finish("superseded", "XUAT request superseded. Refresh to retry.")

    def resolve(error):
        if finished:
            return
        if generation is not None and generation != app._xuat_index_seq:
            superseded()
            return
        if error:
            finish("cancelled" if error == "Refresh cancelled" else "failed", f"XUAT: {error}")
            return
        seq = app._xuat_index_seq
        snapshot = app.xuat_entries

        def current():
            return (not finished and not getattr(app, "_destroyed", False)
                    and (parent is None or parent.winfo_exists())
                    and doc is app.current_doc and path == app.current_file_path
                    and seq == app._xuat_index_seq and snapshot is app.xuat_entries
                    and (batch is None or batch == app._mtl_all_batch_gen)
                    and all(doc and 0 <= i < len(doc.boxes) and uid is not None
                            and uid == _uid(doc.boxes[i]) and text == doc.boxes[i].clean_text
                            for i, uid, text in pending))

        if not current():
            superseded()
            return
        if snapshot is None:
            finish("failed", "XUAT discovery did not return a snapshot.")
            return
        items = [(i + 1, lookup(app, doc.boxes[i])) for i, _, _ in pending]
        if not usable(app):
            if snapshot.problem and (inspect or parent is not None):
                review_matches(parent or app, items, inspect=True)
            if not current():
                superseded()
                return
            finish("failed", f"XUAT incomplete: {snapshot.problem or 'settings changed'}. Refresh to retry.")
            return
        if inspect:
            choices = review_matches(parent or app, items, inspect=True)
        else:
            choices = review_matches(parent or app, items)
        if (not current() or not usable(app)
                or any(lookup(app, doc.boxes[n-1]) != match for n, match in items)):
            superseded()
            return
        if choices is None:
            finish("cancelled", "XUAT review cancelled.")
            return

        decisions = {n-1: (match, choices.selected(match)) for n, match in items}
        if parent is None:
            _publish_choices(app, decisions, batch)
        finish("success", "", decisions)

    def ready(_index, error):
        try:
            resolve(error)
        except Exception as exc:
            if finished:
                raise
            finish("failed", f"XUAT refresh failed: {exc}")

    try:
        generation = app._refresh_xuat_index_async(on_ready=ready, on_superseded=superseded)
    except Exception as exc:
        if finished:
            raise
        finish("failed", f"XUAT discovery failed: {exc}")


def _publish_choices(app, decisions, batch):
    for match, row in decisions.values():
        ctx = app._mtl_all_ctx_key(match.uid, ENGINE)
        app._xuat_choices.pop(ctx, None)
        app._mtl_all_results.pop(ctx, None)
        app._mtl_all_errors.pop(ctx, None)
        if row:
            app._xuat_choices[ctx] = (app._xuat_revision, batch, match, row)
            app._mtl_all_results[ctx] = row.value
        app._mtl_all_statuses[ctx] = "ready" if row else "error" if match.conflict else "empty"
        if match.conflict and not row:
            app._mtl_all_errors[ctx] = "Unresolved XUAT conflict"
    sync_card(app)
    if app._mtl_drawer_mode == "all_script" and app.var_mtl_all_engine.get() == ENGINE:
        app._refresh_mtl_all_script_view(preserve_scroll=True)
