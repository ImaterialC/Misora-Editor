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
    try:
        previous = parent.grab_current()
    except tk.TclError:
        previous = None
    try:
        window.protocol("WM_DELETE_WINDOW", cancel)
        window.bind("<Escape>", lambda event: cancel())
        window.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - window.winfo_reqwidth()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - window.winfo_reqheight()) // 2
        window.geometry(f"{x:+d}{y:+d}")
        window.deiconify()
        window.grab_set()
        focus.focus_set()
        parent.wait_window(window)
    except Exception:
        try:
            cancel()
        except Exception:
            pass
        try:
            if window.winfo_exists():
                window.destroy()
        except Exception:
            pass
        raise
    finally:
        try:
            if window.winfo_exists():
                window.grab_release()
        except Exception:
            pass
        if previous is not None:
            try:
                if previous.winfo_exists():
                    previous.grab_set()
            except tk.TclError:
                pass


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
        try:
            if window.winfo_exists():
                window.destroy()
        except tk.TclError:
            pass

    ttk.Button(window, text="Scan & Preview", command=lambda: choose("scan")).pack(fill="x")
    ttk.Button(window, text="Narrow to Current File",
               command=lambda: choose("current")).pack(fill="x", pady=5)
    cancel = ttk.Button(window, text="Cancel", command=choose)
    cancel.pack(fill="x")
    _wait(parent, window, choose, cancel)
    return choice


def run_scan(parent, scan, *args):
    """Discard cancelled results even when a parser is still finishing a file (S04-B23)."""
    stopped = threading.Event()
    results: queue.SimpleQueue = queue.SimpleQueue()

    def work():
        try:
            results.put(("ok", scan(stopped, *args)))
        except BaseException as exc:
            results.put(("err", exc))

    worker = threading.Thread(target=work, name="ReplacePreview", daemon=True)
    if getattr(parent, "_test_bypass_dialogs", False) is True:
        worker.start()
        worker.join()
    else:
        window = _window(parent, "Replace All", "Scanning saved files for matches…")
        bar = ttk.Progressbar(window, mode="indeterminate", length=320)
        bar.pack(fill="x", pady=(0, 12))
        bar.start()
        timer = None
        closed = False

        def _cleanup_dialog():
            nonlocal timer, closed
            if closed:
                return
            closed = True
            if timer is not None:
                try:
                    window.after_cancel(timer)
                except tk.TclError:
                    pass
                timer = None
            try:
                bar.stop()
            except tk.TclError:
                pass
            try:
                if window.winfo_exists():
                    window.destroy()
            except tk.TclError:
                pass

        def cancel():
            stopped.set()
            _cleanup_dialog()

        def poll():
            nonlocal timer
            timer = None
            if closed or stopped.is_set():
                return
            if not results.empty() or not worker.is_alive():
                _cleanup_dialog()
                return
            try:
                if window.winfo_exists():
                    timer = window.after(60, poll)
            except tk.TclError:
                stopped.set()
                _cleanup_dialog()

        button = ttk.Button(window, text="Cancel", command=cancel)
        button.pack(anchor="e")
        worker.start()
        timer = window.after(60, poll)
        _wait(parent, window, cancel, button)
        _cleanup_dialog()
        if stopped.is_set():
            return None

    if stopped.is_set():
        return None
    try:
        status, payload = results.get_nowait()
    except queue.Empty:
        raise RuntimeError("Replace All preview worker terminated without producing a result.")
    if status == "err":
        raise payload
    return payload
