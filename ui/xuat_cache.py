"""UI-thread XUAT cache presentation and conflict review. No document mutations."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core.xuat_index import ACTIVE, ARCHIVE, BACKUP, ConflictChoices, match_box
from core.text_encoding import detect_encoding_and_decode, split_lines_preserve_eol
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


def valid(app, box):
    if app._xuat_loading or app.xuat_entries is None:
        return False
    if app._cache_sources() != app.xuat_entries.sources:
        return False
    return _selection(app, lookup(app, box)) is not None


def sync_card(app):
    card = app._mtl_drawer_cards.get(ENGINE)
    if not card or "pill" not in card:
        return
    active = app._get_mtl_drawer_active_box()
    match = lookup(app, active[1]) if active else None
    row = None
    if match:
        row = _selection(app, match) or match.preferred
    conflict = bool(match and match.conflict and not row)
    text, bg, fg = PILLS[row.category if row else None]
    text = text or row.file_path.name
    hint = _describe(row) if row else "No matching translation"
    if conflict:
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
    if not card.get("source") or app._xuat_loading or app.xuat_entries is None:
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
    try:
        path = row.file_path
        if path.resolve(strict=True) != path.absolute():
            raise ValueError("Source path changed")
        raw = path.read_bytes()
        import hashlib
        snapshot = app.xuat_entries
        index = {ACTIVE: snapshot.game, BACKUP: snapshot.backup, ARCHIVE: snapshot.archive}[row.category]
        if hashlib.sha256(raw).hexdigest() != index.file_fingerprints[path]:
            raise ValueError("Source changed")
        lines = split_lines_preserve_eol(detect_encoding_and_decode(raw).text)
    except (OSError, ValueError, RuntimeError) as exc:
        app.show_toast(f"{exc}. Refresh XUAT Cache.")
        return
    win = tk.Toplevel(app)
    win.title(f"{path.name} · Read only")
    win.transient(app)
    ttk.Label(win, text=_describe(row), padding=10).pack(anchor="w")
    view = tk.Text(win, width=92, height=24, wrap="none")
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
        self.title("Review XUAT translations")
        self.geometry("780x520")
        self.minsize(620, 450)
        self.items = items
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
                              background="#F1F5F9", foreground="#243447", font=("Segoe UI", 9))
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
        self.key.configure(text=("Registered JP" if self.match.registered else "Current text *") +
                           "   " + self.match.key.replace("\n", " ")[:80])
        self.grid_rows.delete(*self.grid_rows.get_children())
        for i, row in enumerate(rows[self.start:self.start+self.PAGE], self.start):
            label = ("✓ " if chosen == row else "") + row.value.replace("\n", " ")
            self.grid_rows.insert("", "end", iid=str(i), values=(label, row.category, row.provenance))
        self.preview()

    def preview(self, _event=None):
        selected = self.grid_rows.selection()
        self.one.configure(state="normal" if selected else "disabled")
        self.group.configure(state="normal" if selected and self.match.registered and len(self.items)>1
                             else "disabled")
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        if selected:
            row = self.match.rows[int(selected[0])]
            self.detail.insert("1.0", _describe(row) + "\n" + row.value)
        else:
            self.detail.insert("1.0", "Select a source to see its full path and translation. "
                               "Done skips unresolved boxes. Individual choices override group choices.")
        self.detail.configure(state="disabled")

    def pick(self, group):
        selected = self.grid_rows.selection()
        if selected:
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
    finally:
        if previous is not None and previous.winfo_exists() and not parent.grab_current():
            previous.grab_set()
    return review.choices if review.accepted else None


def refresh_dialogue(app, inspect=False):
    active = app._get_mtl_drawer_active_box()
    refresh(app, [active] if active else [], inspect=inspect)


def refresh(app, targets, *, batch=None, inspect=False, callback=None):
    """Bind requests before starting the worker and recheck after modal event loops."""
    doc = app.current_doc
    path = app.current_file_path
    pending = [(i, _uid(box), box.clean_text) for i, box in targets]

    def ready(_index, error):
        if error or not doc or doc is not app.current_doc or path != app.current_file_path:
            return
        seq = app._xuat_index_seq

        def current():
            return (not getattr(app, '_destroyed', False) and doc is app.current_doc and path == app.current_file_path
                    and seq == app._xuat_index_seq and (batch is None or batch == app._mtl_all_batch_gen))

        items = []
        for i, uid, text in pending:
            if i >= len(doc.boxes) or uid is None:
                continue
            box = doc.boxes[i]
            if uid == _uid(box) and text == box.clean_text:
                items.append((i+1, lookup(app, box)))
        if not current():
            return
        choices = review_matches(app, items, inspect=inspect)
        if not current():
            return
        if choices is None:
            if callback and len(items) == 1:
                callback(items[0][1], None)
            return
        for number, match in items:
            idx = number - 1
            if idx >= len(doc.boxes) or lookup(app, doc.boxes[idx]) != match:
                continue
            ctx = app._mtl_all_ctx_key(match.uid, ENGINE)
            row = choices.selected(match)
            app._xuat_choices.pop(ctx, None)
            app._mtl_all_results.pop(ctx, None)
            if row:
                app._xuat_choices[ctx] = (app._xuat_revision, batch, match, row)
                app._mtl_all_results[ctx] = row.value
            app._mtl_all_statuses[ctx] = "ready" if row else "error" if match.conflict else "empty"
            if match.conflict and not row:
                app._mtl_all_errors[ctx] = "Unresolved XUAT conflict"
            if callback:
                callback(match, row)
        sync_card(app)
        if app._mtl_drawer_mode == "all_script" and app.var_mtl_all_engine.get() == ENGINE:
            app._refresh_mtl_all_script_view(preserve_scroll=True)

    app._refresh_xuat_index_async(on_ready=ready)
