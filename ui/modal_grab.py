"""Nested desktop modal ownership, confined to the Tk thread."""
from __future__ import annotations

import tkinter as tk
from contextlib import suppress


def acquire_modal(window, *, abort=None) -> bool:
    """Restore a still-live predecessor on destruction without stealing a newer grab."""
    previous = None
    status = None

    def restore(event):
        if event.widget is not window or previous is None:
            return
        with suppress(tk.TclError, KeyError):
            if previous.winfo_exists() and previous.grab_current() in (None, window):
                if status == "global":
                    previous.grab_set_global()
                else:
                    previous.grab_set()

    try:
        window.update_idletasks()
        previous = window.grab_current()
        if previous is window:
            return True
        status = previous.grab_status() if previous is not None else None
        window.bind("<Destroy>", restore, add="+")
        window.grab_set()
        return True
    except (tk.TclError, KeyError):
        try:
            if abort is not None:
                abort()
        finally:
            with suppress(tk.TclError):
                if window.winfo_exists():
                    window.destroy()
        return False
