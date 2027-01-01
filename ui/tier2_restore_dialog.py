"""Explicit, preview-first Tier-2 Restore and managed XUAT export/revert."""
from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core import tier2_backup as backup
from core.tier2_backup import require
from ui.kernels import tier2_kernel
from ui.legacy_seam import legacy_host as legacy
from ui.modal_grab import acquire_modal


def _preview(app, title, summary, rows, commit):
    """Materialize one page of checkboxes at a time, retaining explicit selections."""
    require(rows, "No eligible differences. Locked, ambiguous and unchanged entries are excluded.")
    win = tk.Toplevel(app)
    win.transient(app)
    win.title(title)
    win.geometry("940x600")
    win.minsize(600, 350)
    ttk.Label(win, text=summary, wraplength=800, justify="left").pack(fill="x", padx=12, pady=8)
    bar = ttk.Frame(win)
    bar.pack(side="bottom", fill="x", padx=10, pady=8)
    canvas = tk.Canvas(win, highlightthickness=0)
    scrollbar = ttk.Scrollbar(win, command=canvas.yview)
    scrollbar.pack(side="right", fill="y")
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(fill="both", expand=True)
    body = ttk.Frame(canvas)
    frame = canvas.create_window(0, 0, anchor="nw", window=body)
    body.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
    body.columnconfigure((1, 2), weight=1, uniform="values")
    selected = set()
    page = 0
    page_size = 20
    pages = (len(rows) - 1) // page_size + 1

    def resize(width):
        canvas.itemconfigure(frame, width=width)
        for widget in body.winfo_children():
            if isinstance(widget, ttk.Label):
                widget.configure(wraplength=max(140, (width - 130) // 2))

    canvas.bind("<Configure>", lambda e: resize(e.width))

    def update():
        count.configure(text=f"Page {page + 1} of {pages}   ·   {len(selected)} selected")
        apply.configure(state="normal" if selected else "disabled")

    def toggle(key, value):
        if value:
            selected.add(key)
        else:
            selected.discard(key)
        update()

    def render(step):
        nonlocal page
        page += step
        prev.configure(state="normal" if page else "disabled")
        nxt.configure(state="normal" if page + 1 < pages else "disabled")
        for widget in body.winfo_children():
            widget.destroy()
        for column, heading in enumerate(("Select", "Original / backup", "Current")):
            ttk.Label(body, text=heading).grid(row=0, column=column, sticky="w", padx=8)
        first = page * page_size
        for pos, (key, label, left, right) in enumerate(rows[first:first + page_size], 1):
            checked = tk.BooleanVar(master=body, value=key in selected)
            check = ttk.Checkbutton(body, text=label, variable=checked,
                                    command=lambda k=key, var=checked: toggle(k, var.get()))
            check.grid(row=pos * 2, column=0, sticky="nw", padx=8, pady=6)
            for column, value in enumerate((left, right), 1):
                ttk.Label(body, text=value, justify="left").grid(
                    row=pos * 2, column=column, sticky="nw", padx=8, pady=6)
            ttk.Separator(body).grid(row=pos * 2 + 1, columnspan=3, sticky="ew")
        resize(canvas.winfo_width())
        canvas.yview_moveto(0)
        update()

    def confirm():
        try:
            chosen = frozenset(selected)
            if chosen and commit(win, chosen, lambda: chosen == selected):
                win.destroy()
        except Exception as exc:
            win.destroy()
            messagebox.showwarning(title, str(exc) or type(exc).__name__, parent=app)

    prev = ttk.Button(bar, text="Previous", command=lambda: render(-1))
    nxt = ttk.Button(bar, text="Next", command=lambda: render(1))
    count = ttk.Label(bar)
    for item in (prev, nxt, count):
        item.pack(side="left", padx=4)
    apply = ttk.Button(bar, text="Review selection…", command=confirm)
    apply.pack(side="right")
    ttk.Button(bar, text="Cancel", command=win.destroy).pack(side="right", padx=8)
    render(0)
    acquire_modal(win)


def _describe(snapshot):
    lines = [f"Actor  {snapshot.speaker!r}"]
    for i, (text, raw) in enumerate(zip(snapshot.seg_texts, snapshot.raw_breaks), 1):
        lines.append(f"{i}   {text!r}")
        if text != raw:
            lines.append(f"Raw   {raw!r}")
    return "\n".join(lines)


def _story(app):
    require(app._flush_active_widget(), "Finish editing before preview.")
    path, doc = app.current_file_path, app.current_doc
    entry = app.open_documents.get(path)
    require(entry and entry.get("is_bundle") and entry.get("doc") is doc and
            isinstance(doc, legacy.StoryDocument), "Open a story bundle first.")
    journal = app.undo_journal
    dirty = bool(app.is_dirty or entry.get("dirty"))
    revision = journal._revision
    lifetime = entry.get("glossary_lifetime_id")

    def stable():
        require(app.current_file_path == path and app.current_doc is doc
                and app.open_documents.get(path) is entry and entry["doc"] is doc
                and entry.get("glossary_lifetime_id") == lifetime and journal is app.undo_journal
                and journal._revision == revision and not journal._batch_depth
                and dirty == bool(app.is_dirty or entry.get("dirty")),
                "The document changed. Open a fresh preview.")

    stable()
    if not entry.get("tier2"):
        try:
            tier2_kernel.start(app, path, entry)
        except tier2_kernel.EnrollmentRequired:
            if not messagebox.askyesno("Enroll pristine bundle",
                    "Track this independently verified pristine bundle from now on?\n"
                    "The first backup will be written after a successful save.", parent=app):
                return
            stable()
            tier2_kernel.start(app, path, entry, enroll=True)
            app._update_views()
            app.set_status("Tier-2 enrolled. The first backup follows the next verified save.")
            return
        app._update_views()
    session = entry["tier2"]
    pending, rows = {}, []
    for link in tier2_kernel.current(app, entry, full=True):
        index = link.current.index
        if app.is_box_locked(index):
            continue
        box = doc.boxes[index]
        old = box.snapshot()
        new = tier2_kernel.original_snapshot(old, link.source)
        if old == new:
            continue
        pending[index] = (link, legacy.BoxSnapshotReplaceDelta(
            box_index=index, old_snapshot=old, new_snapshot=new, file_path=str(path),
            box_uid=box.uid, source="tier2_restore"))
        rows.append((index, f"#{index + 1}", _describe(new), _describe(old)))

    def commit(win, chosen, unchanged):
        def recheck():
            stable()
            require(unchanged() and entry.get("tier2") is session, "Selection or evidence changed.")
            live = {a.current.index: a for a in tier2_kernel.current(app, entry, full=True)}
            return [i for i in sorted(chosen) if live.get(i) == pending[i][0]
                    and not app.is_box_locked(i) and doc.boxes[i].snapshot() == pending[i][1].old_snapshot]

        recheck()
        if dirty:
            if not messagebox.askyesno("Unsaved edits", "Replace unsaved edits in the selected boxes?",
                                       default="no", parent=win):
                return False
            recheck()
        if not messagebox.askyesno("Restore Original Data",
                f"Restore up to {len(chosen)} boxes in one Undo step?\n"
                "Changed or locked boxes will be skipped. No files will be saved.", parent=win):
            return False
        indices = recheck()
        applied = 0
        journal.begin_batch("Restore Original Source", file_path=path)
        try:
            for index in indices:
                link, delta = pending[index]
                if app.is_box_locked(index) or doc.boxes[index].snapshot() != delta.old_snapshot:
                    continue
                # Earlier replacements in the same batch can introduce a collision.
                if applied and link not in backup.follow_lineage(session.links, backup.extract_groups(doc)):
                    continue
                if app._apply_delta(delta, reverse=False, refresh_ui=False):
                    journal.record(delta)
                    applied += 1
        finally:
            journal.end_batch()
            if applied:
                app._dirty_state_changed()
                app._update_views()
        app.set_status(f"Restored {applied} boxes. Skipped {len(chosen) - applied}.")
        return True

    _preview(app, "Restore Original Data", f"Tier-2 Verified   ·   {path.name}\n"
             f"{len(rows)} eligible changes. Select individual boxes to restore.", rows, commit)


def show_restore(app):
    try:
        _story(app)
    except Exception as exc:
        messagebox.showinfo("Original Data", str(exc) or type(exc).__name__, parent=app)


def _locations(app):
    roots = tuple(app._get_xuat_index_roots())
    require(roots, "Configure a Translation/en/Text source first.")
    return roots, backup.managed_root(app._cache_sources(include_disabled=True).backup, roots)


def _dictionary(app, revert):
    roots, directory = _locations(app)
    name = filedialog.askopenfilename(parent=app, title="Choose an active XUAT dictionary",
                                      initialdir=roots[0], filetypes=[("Dictionary", "*.txt")])
    if not name:
        return
    path = Path(name)
    matches = [r for r in roots if path.is_relative_to(r)]
    require(len(matches) == 1, "Choose one file in a configured Translation/en/Text folder.")
    active = matches[0]
    current = backup.xuat_snapshot(path, active)
    if not revert:
        require(_locations(app) == (roots, directory), "Backup settings changed.")
        saved = backup.backup_xuat(current, directory, active)
        app._refresh_xuat_index_async()
        messagebox.showinfo("XUAT Backup", f"Saved {len(current.rows)} literal entries to\n{saved}",
                            parent=app)
        return
    name = filedialog.askopenfilename(parent=app, title="Choose an XUAT backup",
                                      initialdir=directory, filetypes=[("Backup", "xuat-*.txt")])
    if not name:
        return
    old = backup.read_xuat_backup(Path(name), directory, current)
    here, there = current.unique(), old.unique()
    rows = [(key, str(i), f"{key}\n{there[key]!r}", f"{key}\n{value!r}")
            for i, (key, value) in enumerate(here.items(), 1) if key in there and there[key] != value]

    def commit(win, chosen, unchanged):
        if not messagebox.askyesno("Revert XUAT entries",
                f"Back up the current dictionary and write {len(chosen)} selected values to\n{path}?\n"
                "This edits the file directly, outside story Undo.", default="no", parent=win):
            return False
        require(unchanged() and _locations(app) == (roots, directory), "Selection or paths changed.")
        backup.revert_xuat(current, old, chosen, directory, active)
        engine = getattr(app, "search_engine", None)
        if callable(getattr(engine, "invalidate_path", None)):
            try:
                engine.invalidate_path(current.path)
            except Exception:
                pass
        app._refresh_xuat_index_async()
        app.set_status(f"Reverted {len(chosen)} XUAT entries in {path.name}.")
        return True

    _preview(app, "Selective XUAT Revert",
             f"{path}   ·   {current.encoding}   ·   {current.fingerprint[:16]}\n"
             f"{old.path.name}   ·   {old.encoding}   ·   {old.fingerprint[:16]}", rows, commit)


def show_xuat_backup(app):
    win = tk.Toplevel(app)
    win.title("XUAT Backup")
    win.transient(app)
    ttk.Label(win, text="Manage literal JP=EN entries in an active dictionary.").pack(padx=16, pady=12)

    def choose(revert):
        win.destroy()
        try:
            _dictionary(app, revert)
        except Exception as exc:
            messagebox.showwarning("XUAT Backup", str(exc) or type(exc).__name__, parent=app)

    ttk.Button(win, text="Create backup…", command=lambda: choose(False)).pack(fill="x", padx=16)
    ttk.Button(win, text="Selective revert…", command=lambda: choose(True)).pack(fill="x", padx=16, pady=8)
    acquire_modal(win)
