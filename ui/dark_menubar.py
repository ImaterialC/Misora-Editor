"""Dark Win32 menu presentation. Chrome's Menu objects own every action."""
from __future__ import annotations

import tkinter as tk

from ui.geometry import _get_work_area
from ui.theme_utils import action_colors, best_contrast_fg, is_light_theme


def _entries(menu):
    end = menu.index("end")
    for index in range(0 if end is None else end + 1):
        if menu.type(index) != "tearoff":
            yield index


def _submenu(menu, index):
    return menu.nametowidget(str(menu.entrycget(index, "menu")))


def _theme_menu(menu, theme):
    accent = action_colors(theme)[0]
    menu.configure(background=theme["bg_panel"], foreground=theme["fg_text"],
                   activebackground=accent, activeforeground=best_contrast_fg(accent),
                   disabledforeground=theme["fg_muted"], selectcolor=theme["misora_pink"])
    for index in _entries(menu):
        if menu.type(index) == "cascade":
            _theme_menu(_submenu(menu, index), theme)


def sync_menubar(app):
    menu = vars(app).get("menubar")
    if menu is None:
        return
    bar = vars(app).get("_dark_menubar")
    if bar is not None:
        bar.dismiss()
        bar.pack_forget()
    _theme_menu(menu, app.theme)
    if is_light_theme(app.theme):
        app.configure(menu=menu)
        return
    app.configure(menu="")
    if bar is None:
        app._dark_menubar = bar = DarkMenuBar(app, menu)
    bar.repaint()
    children = app.pack_slaves()
    bar.pack(side="top", fill="x", before=children[0] if children else None)


def popup(menu, x, y):
    app = menu._root()
    bar = vars(app).get("_dark_menubar")
    if bar is not None and bar.winfo_ismapped():
        _theme_menu(menu, app.theme)
        bar.show(menu, x, y)
        return
    try:
        menu.tk_popup(x, y)
    finally:
        menu.grab_release()


class DarkMenuBar(tk.Frame):
    """Use one transient list per open menu, including keyboard drill-down."""

    def __init__(self, app, menu):
        super().__init__(app)
        self.app = app
        self.headers = []
        self.window = self.current = None
        for i in _entries(menu):
            if menu.type(i) != "cascade":
                continue
            label = menu.entrycget(i, "label")
            header = tk.Label(self, text=label, padx=9, pady=3)
            header.pack(side="left")
            self.headers.append((header, _submenu(menu, i)))
            header.bind("<Button-1>", lambda e, h=header: self.open_header(h))
            header.bind("<Enter>", lambda e: e.widget.configure(bg=app.theme["highlight_bg"]))
            header.bind("<Leave>", lambda e: self.repaint())
            app.bind(f"<Alt-{label[0].lower()}>", lambda e, h=header: self.mnemonic(h), add="+")
        self.rule = tk.Frame(self, height=1)
        self.rule.pack(side="bottom", fill="x", before=self.headers[0][0])

    def repaint(self):
        t = self.app.theme
        self.configure(bg=t["bg_dark"])
        self.rule.configure(bg=t["border"])
        for header, _ in self.headers:
            header.configure(bg=action_colors(t)[0] if header == self.current else t["bg_dark"],
                             fg=t["fg_text"], font=("Segoe UI", self.app.prefs["ui_font_size"]))

    def mnemonic(self, header):
        try:
            grab = self.app.grab_current()
            if grab not in (None, self.app):
                return None
        except Exception:
            pass
        if self.winfo_ismapped():
            self.open_header(header)
            return "break"

    def open_header(self, header):
        self.show(dict(self.headers)[header], header.winfo_rootx(),
                  header.winfo_rooty() + header.winfo_height(), header)

    def show(self, menu, x, y, header=None):
        self.dismiss()
        try:
            self.previous_focus = self.app.focus_get()
        except (tk.TclError, KeyError):
            self.previous_focus = None
        try:
            self.previous_grab = self.app.grab_current()
        except (tk.TclError, KeyError):
            self.previous_grab = None
        self.stack = []
        self.current = header
        self.repaint()
        t = self.app.theme
        win = self.window = tk.Toplevel(self.app, bg=t["border"], bd=1)
        win.withdraw()
        win.overrideredirect(True)
        win.transient(self.app)

        def _on_destroy(event, target=win):
            if event.widget is target and self.window is target:
                self.window = self.current = None
                try:
                    target.grab_release()
                except tk.TclError:
                    pass
                try:
                    self.repaint()
                except tk.TclError:
                    pass

        win.bind("<Destroy>", _on_destroy, add="+")
        self.listing = tk.Listbox(win, highlightthickness=0, bd=0, activestyle="none",
                                  exportselection=False, font=("Consolas", self.app.prefs["ui_font_size"]),
                                  bg=t["bg_panel"], fg=t["fg_text"], selectborderwidth=0,
                                  selectbackground=action_colors(t)[0], selectforeground="#f3eef9")
        self.listing.pack(fill="both", expand=True)
        # Avoid Listbox's default click, drag and selection bindings.
        self.listing.bindtags((str(win),))
        win.bind("<Motion>", self.motion)
        win.bind("<ButtonPress-1>", self.click)
        win.bind("<ButtonPress-3>", lambda e: self.dismiss())
        win.bind("<MouseWheel>", lambda e: self.listing.yview_scroll(-3 if e.delta > 0 else 3, "units"))
        win.bind("<KeyPress>", self.key)
        win.bind("<FocusOut>", lambda e: self.after_idle(self.check_focus))
        self.origin = x, y
        try:
            self.populate(menu)
            win.deiconify()
            win.lift()
            win.grab_set()
            self.listing.focus_set()
        except Exception:
            try:
                win.grab_release()
            except tk.TclError:
                pass
            self.dismiss()
            raise

    def populate(self, menu):
        post = menu.cget("postcommand")
        if post:
            menu.tk.call(post)
        self.menu = menu
        items = self.listing
        items.delete(0, "end")
        self.rows = []
        self.enabled = []
        labels = []
        if self.stack:
            self.rows.append(None)
            self.enabled.append(0)
            labels.append((" ‹  Back", ""))
        for i in _entries(menu):
            kind = menu.type(i)
            self.rows.append(i)
            if kind == "separator":
                labels.append(("", ""))
                continue
            mark = " "
            if kind in ("radiobutton", "checkbutton"):
                variable = menu.entrycget(i, "variable")
                value = menu.entrycget(i, "value" if kind == "radiobutton" else "onvalue")
                if str(menu.getvar(str(variable))) == str(value):
                    mark = "✓"
            if str(menu.entrycget(i, "state")) != "disabled":
                self.enabled.append(len(labels))
            shortcut = "›" if kind == "cascade" else menu.entrycget(i, "accelerator")
            labels.append((f" {mark}  {menu.entrycget(i, 'label')}", shortcut))
        width = min(96, max((len(a) + len(b) + 5 for a, b in labels), default=20))
        for row, (label, shortcut) in enumerate(labels):
            if len(label) + len(shortcut) + 2 > width:
                label = label[:width - len(shortcut) - 3] + "…"
            items.insert("end", label.ljust(width - len(shortcut) - 2) + shortcut if label else "─" * width)
            if row not in self.enabled:
                items.itemconfigure(row, fg=self.app.theme["fg_muted"] if label else self.app.theme["border"])
        items.configure(width=width, height=max(1, len(labels)))
        self.choose(self.enabled[0] if self.enabled else None)
        win = self.window
        win.update_idletasks()
        x, y = self.origin
        left, top, right, bottom = _get_work_area(x, y, fallback_widget=win)
        width = min(win.winfo_reqwidth(), right - left)
        height = min(win.winfo_reqheight(), bottom - top)
        x, y = max(left, min(x, right - width)), max(top, min(y, bottom - height))
        win.geometry(f"{width}x{height}+{x}+{y}")

    def choose(self, row):
        self.listing.selection_clear(0, "end")
        self.selected = row if row in self.enabled else None
        if self.selected is not None:
            self.listing.selection_set(row)
            self.listing.see(row)

    def motion(self, event):
        widget = self.winfo_containing(event.x_root, event.y_root)
        if self.current and widget in dict(self.headers) and widget != self.current:
            self.open_header(widget)
        elif widget == self.listing:
            self.choose(self.listing.nearest(event.y_root - self.listing.winfo_rooty()))

    def click(self, event):
        widget = self.winfo_containing(event.x_root, event.y_root)
        if widget == self.listing:
            self.motion(event)
            self.activate()
        elif widget in dict(self.headers) and widget != self.current:
            self.open_header(widget)
        else:
            self.dismiss(restore=False)
            if widget is not None and widget is not self.app:
                def _focus_clicked(w=widget):
                    if getattr(self.app, "_destroyed", False):
                        return
                    try:
                        if not w.winfo_exists():
                            return
                        if str(w.cget("takefocus")) == "0":
                            return
                    except Exception:
                        pass
                    try:
                        if w.winfo_exists():
                            w.focus_set()
                    except Exception:
                        pass
                try:
                    self.app.after_idle(_focus_clicked)
                except Exception:
                    pass

    def activate(self):
        if self.selected is None:
            return
        menu, i = self.menu, self.rows[self.selected]
        if i is None:
            self.populate(self.stack.pop())
        elif menu.type(i) == "cascade":
            self.stack.append(menu)
            self.populate(_submenu(menu, i))
        else:
            self.dismiss()
            menu.invoke(i)

    def key(self, event):
        key = event.keysym
        if key == "Escape":
            self.dismiss()
        elif key in ("Return", "space"):
            self.activate()
        elif key in ("Up", "Down") and self.enabled:
            pos = self.enabled.index(self.selected) if self.selected is not None else -1
            self.choose(self.enabled[(pos + (1 if key == "Down" else -1)) % len(self.enabled)])
        elif key == "Left" and self.stack:
            self.populate(self.stack.pop())
        elif (key == "Right" and self.selected is not None and self.rows[self.selected] is not None
              and self.menu.type(self.rows[self.selected]) == "cascade"):
            self.activate()
        elif key in ("Left", "Right") and self.current:
            headers = list(dict(self.headers))
            pos = headers.index(self.current) + (1 if key == "Right" else -1)
            self.open_header(headers[pos % len(headers)])
        return "break"

    def check_focus(self):
        if not self.window:
            return
        try:
            if str(self.tk.call("focus")) != str(self.listing):
                self.dismiss(restore=False)
        except tk.TclError:
            self.dismiss(restore=False)

    def dismiss(self, restore=True):
        win = self.window
        if not win:
            return
        self.window = self.current = None
        try:
            win.grab_release()
        except tk.TclError:
            pass
        try:
            if win.winfo_exists():
                win.destroy()
        except tk.TclError:
            pass
        try:
            self.repaint()
        except tk.TclError:
            pass
        prev_grab = getattr(self, "previous_grab", None)
        self.previous_grab = None
        if prev_grab:
            try:
                if prev_grab.winfo_exists():
                    prev_grab.grab_set()
            except tk.TclError:
                pass
        prev_focus = getattr(self, "previous_focus", None)
        self.previous_focus = None
        if restore and prev_focus:
            def _restore_focus(target=prev_focus):
                if getattr(self.app, "_destroyed", False):
                    return
                try:
                    cur = self.app.focus_get()
                except Exception:
                    cur = None
                if cur is not None and cur is not self.app and cur is not target:
                    return
                try:
                    if target.winfo_exists():
                        target.focus_set()
                except tk.TclError:
                    pass
            try:
                self.app.after_idle(_restore_focus)
            except Exception:
                pass
