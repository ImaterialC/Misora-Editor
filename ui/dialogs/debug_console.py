"""Dockable, single-consumer Debug Console with a detachable Toplevel.

The controller owns the only logger-queue poller.  Views are passive subscribers;
docking/pop-out never closes the shared MisoraLogger.
"""
from __future__ import annotations

import os
import subprocess
import sys
from collections import deque
from pathlib import Path
from typing import Any, Iterable, Optional


def filter_log_entries(entries: Iterable[Any], level: str = "All", query: str = "") -> list[Any]:
    """Pure filter helper shared by the Tk view and headless tests."""
    level_key = str(level or "All").strip().upper()
    needle = str(query or "").casefold().strip()
    result = []
    for entry in entries:
        entry_level = str(getattr(entry, "level", "") or "").upper()
        if level_key == "WARN":
            if entry_level not in {"WARN", "WARNING"}:
                continue
        elif level_key == "ERROR":
            if entry_level not in {"ERROR", "CRITICAL"}:
                continue
        elif level_key != "ALL" and entry_level != level_key:
            continue
        line = entry.format_line() if callable(getattr(entry, "format_line", None)) else str(entry)
        if needle and needle not in line.casefold():
            continue
        result.append(entry)
    return result


def _entry_key(entry: Any) -> int:
    # History and queue retain the very same LogEntry objects during seeding.
    return id(entry)


class DebugConsoleController:
    """One UI-thread poller, fan-out to docked/pop-out views, bounded display state."""

    def __init__(self, app: Any, logger: Any, log_path: Any,
                 view_factory: Any = None, window_factory: Any = None):
        self.app = app
        self.logger = logger
        self.log_path = Path(log_path) if log_path else None
        self.views: list[Any] = []
        self.entries: deque[Any] = deque(maxlen=2000)
        self._paused_pending: deque[Any] = deque(maxlen=2000)
        self.paused = False
        self.pause_dropped = 0
        self._started = False
        self._stopped = False
        self._poll_job: Optional[str] = None
        self._window = None
        self._popout_view = None
        self._view_factory = view_factory
        self._window_factory = window_factory

    def attach(self, view: Any) -> None:
        setter = getattr(view, "set_entries", None)
        if callable(setter):
            setter(list(self.entries))
        pause_setter = getattr(view, "set_paused", None)
        if callable(pause_setter):
            pause_setter(self.paused)
        if view not in self.views:
            self.views.append(view)

    def detach(self, view: Any) -> None:
        try:
            self.views.remove(view)
        except ValueError:
            pass

    def _schedule(self) -> None:
        if self._stopped or self._poll_job is not None:
            return
        try:
            self._poll_job = self.app.after(200, self._poll)
        except Exception:
            self._poll_job = None

    def start(self) -> None:
        """Seed history once, consume its queued duplicates, then start one poller."""
        if self._started or self._stopped:
            return
        self._started = True
        history = list(self.logger.get_history())
        known = {_entry_key(item) for item in history}
        queued = self.logger.drain_ui_entries()
        self.entries.extend(history[-2000:])
        for entry in queued:
            key = _entry_key(entry)
            if key not in known:
                self.entries.append(entry)
                known.add(key)
        self._broadcast()
        self._schedule()

    def _poll(self) -> None:
        self._poll_job = None
        if self._stopped:
            return
        try:
            drained = self.logger.drain_ui_entries()
        except Exception:
            drained = []
        if self.paused:
            drained = list(drained)
            self.pause_dropped += max(0, len(self._paused_pending) + len(drained) - 2000)
            self._paused_pending.extend(drained)
        else:
            self._append(drained)
        self._schedule()

    def _append(self, items: Iterable[Any]) -> None:
        batch = list(items)
        if batch:
            self.entries.extend(batch)
            self._broadcast(batch)

    def _detach_if_closed(self, view):
        try:
            if not view.winfo_exists():
                self.detach(view)
        except (AttributeError, tk.TclError):
            pass

    def _broadcast(self, batch=None) -> None:
        snapshot = list(self.entries)
        for view in tuple(self.views):
            setter = getattr(view, "set_entries", None)
            if callable(setter):
                try:
                    append = getattr(view, "append_entries", None)
                    if batch and callable(append):
                        append(batch, snapshot)
                    else:
                        setter(snapshot)
                except Exception:
                    self._detach_if_closed(view)

    def set_paused(self, paused: bool) -> None:
        paused = bool(paused)
        if self.paused == paused:
            return
        self.paused = paused
        if paused:
            self.pause_dropped = 0
        if not paused and self._paused_pending:
            pending = list(self._paused_pending)
            self._paused_pending.clear()
            self._append(pending)
        if not paused and self.pause_dropped:
            from core.logger import LogEntry
            self._append([LogEntry("", "Warning", "Console", f"{self.pause_dropped} earlier entries dropped while paused")])
        for view in tuple(self.views):
            setter = getattr(view, "set_paused", None)
            if callable(setter):
                try:
                    setter(self.paused)
                except Exception:
                    self._detach_if_closed(view)

    def toggle_pause(self) -> None:
        self.set_paused(not self.paused)

    def clear_display(self) -> None:
        """Clear only this console session's display; logger history/file are untouched."""
        self.entries.clear()
        self._paused_pending.clear()
        self._broadcast()

    def open_popout(self, master: Any = None) -> Any:
        if self._stopped:
            return None
        if self._window is not None:
            try:
                if self._window.winfo_exists():
                    self._window.lift()
                    self._window.focus_set()
                    return self._window
            except Exception:
                pass
        if self._window_factory is not None:
            window = self._window_factory(master)
        else:
            window = tk.Toplevel(master or self.app)
        self._window = window
        try:
            window.title("Misora Log")
            window.geometry("900x520")
        except Exception:
            pass
        if isinstance(window, tk.Toplevel):
            try:
                from assets.icon import apply_window_icon
                apply_window_icon(window)
            except Exception:
                pass
            app_theme = getattr(self.app, "theme", None)
            if isinstance(app_theme, dict) and app_theme.get("bg_panel"):
                try:
                    window.configure(bg=app_theme["bg_panel"])
                except Exception:
                    pass
        factory = self._view_factory or DebugConsoleView
        try:
            view = factory(window, self, is_popout=True)
            self._popout_view = view
            packer = getattr(view, "pack", None)
            if callable(packer):
                packer(fill="both", expand=True)
            self.attach(view)
            protocol = getattr(window, "protocol", None)
            if callable(protocol):
                protocol("WM_DELETE_WINDOW", self.close_popout)
        except Exception:
            self.close_popout()
            raise
        return window

    def close_popout(self) -> None:
        """Detach and destroy only the child Toplevel; retain the shared logger."""
        window, view = self._window, self._popout_view
        self._window = None
        self._popout_view = None
        if view is not None:
            self.detach(view)
        if window is not None:
            try:
                if window.winfo_exists():
                    window.destroy()
            except Exception:
                pass

    def open_log(self) -> bool:
        if self.log_path is None or not self.log_path.exists():
            return False
        try:
            if os.name == "nt":
                os.startfile(str(self.log_path))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(self.log_path)])
            else:
                subprocess.Popen(["xdg-open", str(self.log_path)])
            return True
        except Exception:
            return False

    def apply_theme(self, theme: Any) -> None:
        """Apply updated theme colors to the pop-out Toplevel and all console views."""
        t = dict(theme) if isinstance(theme, dict) else {}
        panel = t.get("bg_panel")
        if panel and self._window is not None:
            try:
                if self._window.winfo_exists():
                    self._window.configure(bg=panel)
            except Exception:
                pass
        for view in tuple(self.views):
            applier = getattr(view, "apply_theme", None)
            if callable(applier):
                try:
                    applier(t)
                except Exception:
                    pass

    def shutdown(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        job, self._poll_job = self._poll_job, None
        if job is not None:
            try:
                self.app.after_cancel(job)
            except Exception:
                pass
        self.close_popout()
        for view in tuple(self.views):
            try:
                view.destroy()
            except Exception:
                pass
        self.views.clear()
        self.app = None
        self.logger = None


# Tk imports are isolated to this UI module; importing it does not create a root.
import tkinter as tk
from tkinter import ttk


class DebugConsoleView(tk.Frame):
    """Passive themed console view; its controller alone owns the poller."""

    def __init__(self, parent: Any, controller: DebugConsoleController, is_popout: bool = False):
        super().__init__(parent)
        self.controller: Optional[DebugConsoleController] = controller
        self.is_popout = bool(is_popout)
        self._entries: list[Any] = []
        self._last_theme: dict[str, Any] = {}
        self._level = tk.StringVar(self, value="All")
        self._search = tk.StringVar(self, value="")
        self._search_trace_id: Optional[str] = None
        self._level_buttons: dict[str, tk.Button] = {}
        self._build()
        self.bind("<Destroy>", self._on_destroy, add="+")

    def _attach_tooltip(self, widget: Any, text: str) -> None:
        """Attach the shared delayed tooltip without importing the application."""
        try:
            from ui.widgets import ToolTip
            ToolTip(widget, text, delay_ms=350)
        except Exception:
            pass

    def _build(self) -> None:
        self.toolbar = tk.Frame(self, bd=0)
        self.toolbar.pack(fill="x", padx=6, pady=5)
        self._level_label = tk.Label(self.toolbar, text="Level", anchor="w")
        self._level_label.pack(side="left", padx=(0, 4))

        for level in ("All", "INFO", "WARN", "ERROR"):
            button = tk.Button(
                self.toolbar, text=level, relief="flat", bd=0,
                padx=7, pady=3, cursor="hand2",
                command=lambda selected=level: self._set_level(selected),
            )
            button.pack(side="left", padx=(0, 3))
            self._level_buttons[level] = button
            self._attach_tooltip(button, f"Show {level} log entries")

        self._search_entry = tk.Entry(
            self.toolbar, textvariable=self._search, width=24, relief="solid", bd=1, exportselection=False,
        )
        self._search_entry.pack(side="left", padx=(3, 6))
        self._attach_tooltip(self._search_entry, "Search visible log messages")

        self._search_trace_id = self._search.trace_add("write", lambda *_a: self._render())

        self.btn_pause = tk.Button(
            self.toolbar, text="Pause", relief="flat", bd=0, padx=7, pady=3,
            cursor="hand2", command=self._toggle_pause,
        )
        self.btn_pause.pack(side="left", padx=2)
        self._attach_tooltip(self.btn_pause, "Pause or resume live log updates")

        self.btn_clear = tk.Button(
            self.toolbar, text="Clear", relief="flat", bd=0, padx=7, pady=3,
            cursor="hand2", command=self._clear,
        )
        self.btn_clear.pack(side="left", padx=2)
        self._attach_tooltip(self.btn_clear, "Clear this console display without deleting log history")

        self.btn_copy = tk.Button(
            self.toolbar, text="Copy", relief="flat", bd=0, padx=7, pady=3,
            cursor="hand2", command=self._copy,
        )
        self.btn_copy.pack(side="left", padx=2)
        self._attach_tooltip(self.btn_copy, "Copy the filtered console entries")

        self.btn_open_log = tk.Button(
            self.toolbar, text="Open Log", relief="flat", bd=0, padx=7, pady=3,
            cursor="hand2", command=self._open_log,
        )
        self.btn_open_log.pack(side="left", padx=2)
        self._attach_tooltip(self.btn_open_log, "Open the persistent application log file")

        if self.is_popout:
            self.btn_redock = tk.Button(
                self.toolbar, text="↙ Re-dock", relief="flat", bd=0,
                padx=7, pady=3, cursor="hand2", command=self._re_dock,
            )
            self.btn_redock.pack(side="right", padx=2)
            self._attach_tooltip(self.btn_redock, "Close this pop-out and return to the Bottom Dock")

        self.body = tk.Frame(self, bd=0)
        self.body.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.text = tk.Text(
            self.body, wrap="none", state="disabled",
            font=("Consolas", 9), undo=False, bd=0, relief="flat",
            exportselection=False,
        )
        ybar = ttk.Scrollbar(self.body, orient="vertical", command=self.text.yview)
        xbar = ttk.Scrollbar(self.body, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        ybar.grid(row=0, column=1, sticky="ns")
        xbar.grid(row=1, column=0, sticky="ew")
        self.body.rowconfigure(0, weight=1)
        self.body.columnconfigure(0, weight=1)

        theme = getattr(getattr(self.controller, "app", None), "theme", None)
        if not isinstance(theme, dict) or not theme:
            theme = getattr(self.winfo_toplevel(), "theme", None)
        self.apply_theme(theme or {})

    def _apply_level_button_styles(self, theme: Any = None) -> None:
        t = theme if isinstance(theme, dict) else self._last_theme
        panel = t.get("bg_panel", "#292929")
        fg = t.get("fg_text", "#eeeeee")
        muted = t.get("fg_muted", fg)
        accent = t.get("misora_pink", "#d63384")
        highlight = t.get("highlight_bg", accent)
        try:
            from ui.theme_utils import best_contrast_fg
            accent_fg = best_contrast_fg(accent)
        except Exception:
            accent_fg = "#ffffff"
        current_level = str(self._level.get()).upper() if self._level is not None else "ALL"
        for level, button in self._level_buttons.items():
            selected = current_level == level.upper()
            try:
                button.configure(
                    bg=accent if selected else panel,
                    fg=accent_fg if selected else muted,
                    activebackground=accent if selected else highlight,
                    activeforeground=accent_fg if selected else fg,
                    font=("Segoe UI", 8, "bold" if selected else "normal"),
                )
            except Exception:
                pass

    def _set_level(self, level: str) -> None:
        if self._level is not None:
            self._level.set(level)
        self._apply_level_button_styles(self._last_theme)
        self._render()

    def apply_theme(self, theme: Any) -> None:
        """Apply the host's current palette to controls and semantic log tags."""
        t = dict(theme) if isinstance(theme, dict) else {}
        self._last_theme = t
        panel = t.get("bg_panel", "#292929")
        editor = t.get("bg_editor", panel)
        fg = t.get("fg_text", "#eeeeee")
        muted = t.get("fg_muted", fg)
        accent = t.get("misora_pink", "#d63384")
        highlight = t.get("highlight_bg", accent)
        blue = t.get("accent_blue", fg)
        yellow = t.get("accent_yellow", muted)

        try:
            from ui.theme_utils import best_contrast_fg, get_text_selection_palette
            accent_fg = best_contrast_fg(accent)
            sel_pal = get_text_selection_palette(t)
        except Exception:
            accent_fg = "#ffffff"
            sel_pal = {"bg": highlight, "fg": "#ffffff", "inactive_bg": highlight}

        self.configure(bg=panel)
        if self.is_popout:
            try:
                top = self.winfo_toplevel()
                if isinstance(top, tk.Toplevel):
                    top.configure(bg=panel)
            except Exception:
                pass
        for frame in (getattr(self, "toolbar", None), getattr(self, "body", None)):
            if frame is not None:
                frame.configure(bg=panel)
        self._level_label.configure(bg=panel, fg=muted)
        self._search_entry.configure(
            bg=editor, fg=fg, insertbackground=accent,
            selectbackground=sel_pal["bg"], selectforeground=sel_pal["fg"],
        )
        self._apply_level_button_styles(t)
        for button in (
            getattr(self, "btn_pause", None),
            getattr(self, "btn_clear", None),
            getattr(self, "btn_copy", None),
            getattr(self, "btn_open_log", None),
            getattr(self, "btn_redock", None),
        ):
            if button is not None:
                button.configure(
                    bg=panel, fg=fg, activebackground=highlight,
                    activeforeground=fg, font=("Segoe UI", 8),
                )
        self.text.configure(
            bg=editor, fg=fg, insertbackground=accent,
            selectbackground=sel_pal["bg"], selectforeground=sel_pal["fg"],
            inactiveselectbackground=sel_pal["inactive_bg"],
        )
        self.text.tag_configure("INFO", foreground=blue)
        self.text.tag_configure("WARN", foreground=yellow)
        self.text.tag_configure("ERROR", foreground=accent)

    def set_entries(self, entries: Iterable[Any]) -> None:
        self._entries = list(entries)
        self._render()

    def append_entries(self, batch, snapshot):
        if (len(self._entries) + len(batch) != len(snapshot)
                or self._level.get() != "All" or self._search.get()):
            self.set_entries(snapshot)
            return
        self._render(batch)
        self._entries = snapshot

    def set_paused(self, paused: bool) -> None:
        try:
            self.btn_pause.configure(text="Resume" if paused else "Pause")
        except Exception:
            pass

    def _render(self, batch=None) -> None:
        if not hasattr(self, "text") or self._level is None or self._search is None:
            return
        try:
            if not self.text.winfo_exists():
                return
        except Exception:
            return

        entries = batch if batch is not None else filter_log_entries(
            self._entries, self._level.get(), self._search.get())
        top, bottom = self.text.yview()
        try:
            self.text.configure(state="normal")
            if batch is None:
                self.text.delete("1.0", "end")
            for entry in entries:
                line = entry.format_line() if callable(getattr(entry, "format_line", None)) else str(entry)
                level = str(getattr(entry, "level", "") or "").strip().upper()
                tag = "WARN" if level in {"WARN", "WARNING"} else (
                    "ERROR" if level in {"ERROR", "CRITICAL"} else (
                        "INFO" if level == "INFO" else None
                    )
                )
                self.text.insert("end", line + "\n", tag or ())
            if bottom >= 0.999:
                self.text.see("end")
            elif batch is None:
                self.text.yview_moveto(top)
        finally:
            self.text.configure(state="disabled")

    def _toggle_pause(self) -> None:
        if self.controller is not None:
            self.controller.toggle_pause()

    def _clear(self) -> None:
        if self.controller is not None:
            self.controller.clear_display()

    def _copy(self) -> None:
        if self._level is None or self._search is None:
            return
        entries = filter_log_entries(self._entries, self._level.get(), self._search.get())
        lines = [e.format_line() if callable(getattr(e, "format_line", None)) else str(e) for e in entries]
        try:
            self.clipboard_clear()
            self.clipboard_append("\n".join(lines))
        except Exception:
            pass

    def _open_log(self) -> None:
        if self.controller is not None:
            self.controller.open_log()

    def _pop_out(self) -> None:
        if self.controller is not None:
            self.controller.open_popout(self.winfo_toplevel())

    def _re_dock(self) -> None:
        if self.controller is not None:
            self.controller.close_popout()

    def _on_destroy(self, event: Any = None) -> None:
        if event is not None and getattr(event, "widget", None) is not self:
            return
        trace_id, self._search_trace_id = self._search_trace_id, None
        if trace_id and self._search is not None:
            try:
                self._search.trace_remove("write", trace_id)
            except Exception:
                pass
        for widget in (
            *self._level_buttons.values(),
            getattr(self, "_search_entry", None),
            getattr(self, "btn_pause", None),
            getattr(self, "btn_clear", None),
            getattr(self, "btn_copy", None),
            getattr(self, "btn_open_log", None),
            getattr(self, "btn_redock", None),
        ):
            tip = getattr(widget, "_tooltip", None) if widget is not None else None
            if tip is not None:
                try:
                    tip.cancel_timer()
                    tip.hide_tip()
                except Exception:
                    pass
                tip.widget = None
                tip._label = None
                tip.tip_window = None
                try:
                    widget._tooltip = None
                except Exception:
                    pass
        controller, self.controller = self.controller, None
        if controller is not None:
            controller.detach(self)
        self._entries.clear()
        self._level_buttons.clear()
        self._last_theme = {}
        self._level = None
        self._search = None


__all__ = ["DebugConsoleController", "DebugConsoleView", "filter_log_entries"]
