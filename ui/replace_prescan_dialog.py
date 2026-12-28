"""Broad Replace All consent and cancellable preview. Only the owner thread touches Tk."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import ttk


def preview(value: str) -> str:
    return repr(value[:96]) + ("…" if len(value) > 96 else "")


def _window(parent, title, message):
    theme = parent.theme
    window = tk.Toplevel(parent)
    window.withdraw()
    window.title(title)
    window.transient(parent)
    window.configure(bg=theme["bg_panel"], padx=16, pady=14)
    parent._apply_windows_title_bar_theme(window)
    tk.Label(window, text=message, justify="left", anchor="w", wraplength=440,
             bg=theme["bg_panel"], fg=theme["fg_text"]).pack(fill="x", pady=(0, 12))
    return window


def _wait(parent, window, cancel, focus):
    previous = parent.grab_current()
    window.protocol("WM_DELETE_WINDOW", cancel)
    window.bind("<Escape>", lambda event: cancel())
    window.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - window.winfo_reqwidth()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - window.winfo_reqheight()) // 2
    window.geometry(f"{x:+d}{y:+d}")
    window.deiconify()
    try:
        window.grab_set()
        focus.focus_set()
        parent.wait_window(window)
    finally:
        if previous is not None and previous.winfo_exists():
            previous.grab_set()


def ask_prescan(parent, scope, candidates, dirty, query, replacement):
    if getattr(parent, "_test_bypass_dialogs", False) is True:
        return "scan"
    choice = "cancel"
    window = _window(parent, "Replace All — Check scope",
                     f"{scope} · {candidates:,} candidate files · {dirty:,} open with unsaved changes\n\n"
                     f"Find   {preview(query)}\nReplace with   {preview(replacement)}\n\n"
                     "Preview reads saved files. You’ll confirm before any files are changed.")

    def choose(value="cancel"):
        nonlocal choice
        choice = value
        window.destroy()

    ttk.Button(window, text="Scan & Preview", command=lambda: choose("scan")).pack(fill="x")
    ttk.Button(window, text="Narrow to Current File",
               command=lambda: choose("current")).pack(fill="x", pady=5)
    cancel = ttk.Button(window, text="Cancel", command=choose)
    cancel.pack(fill="x")
    _wait(parent, window, choose, cancel)
    return choice


def run_scan(parent, scan, *args):
    """Discard cancelled results even when a parser is still finishing a file."""
    stopped = threading.Event()
    results = queue.SimpleQueue()

    def work():
        try:
            results.put(scan(stopped, *args))
        except Exception as exc:
            results.put(exc)

    worker = threading.Thread(target=work, name="ReplacePreview", daemon=True)
    if getattr(parent, "_test_bypass_dialogs", False) is True:
        worker.start()
        worker.join()
    else:
        window = _window(parent, "Replace All", "Scanning saved files for matches…")
        bar = ttk.Progressbar(window, mode="indeterminate", length=320)
        bar.pack(fill="x", pady=(0, 12))
        bar.start()

        def cancel():
            stopped.set()
            window.after_cancel(timer)
            bar.stop()
            window.destroy()

        def poll():
            nonlocal timer
            if results.empty():
                timer = window.after(60, poll)
            else:
                bar.stop()
                window.destroy()

        button = ttk.Button(window, text="Cancel", command=cancel)
        button.pack(anchor="e")
        worker.start()
        timer = window.after(60, poll)
        _wait(parent, window, cancel, button)
        if stopped.is_set() or results.empty():
            stopped.set()
            return None
    outcome = results.get()
    if isinstance(outcome, Exception):
        raise outcome
    return outcome
