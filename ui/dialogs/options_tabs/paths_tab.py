"""Folder, CDN, backup and external editor settings."""

from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any

from core.inject_workflow import (
    resolve_redirected_resources_dir,
    validate_inject_destination_dir,
)
from core.setup_wizard import validate_cdn_folder, validate_game_folder, validate_readable_folder
from ui.legacy_seam import resolve_legacy_symbol
from ui.widgets import create_tooltip


def _button_grid(
    self,
    parent: tk.Widget,
    heading: str,
    specs: tuple[tuple[str, Any], ...],
    *,
    columns: int = 2,
    pady_top: int = 10,
) -> tk.Frame:
    """Render a categorized uniform-width grid of ttk.Buttons (eliminating vertical button staircases)."""
    app = self.app
    panel_bg = app.theme["bg_panel"] if app is not None else "#ffffff"
    accent_fg = app.theme["misora_pink"] if app is not None else "#7b42bc"
    if heading:
        self._role(
            tk.Label(
                parent,
                text=heading,
                bg=panel_bg,
                fg=accent_fg,
                font=("Segoe UI", 9, "bold"),
                anchor="w",
            ),
            "accent",
        ).pack(fill="x", pady=(pady_top, 4))
    grid_frame = self._role(tk.Frame(parent, bg=panel_bg), "panel")
    grid_frame.pack(fill="x", pady=(0, 4))
    cols = max(1, int(columns))
    uniform_key = f"opt_grid_{cols}"
    for col in range(cols):
        grid_frame.grid_columnconfigure(col, weight=1, uniform=uniform_key)
    for idx, (label, command) in enumerate(specs):
        row_i, col_i = divmod(idx, cols)
        btn = ttk.Button(grid_frame, text=label, command=command)
        btn.grid(
            row=row_i,
            column=col_i,
            sticky="ew",
            padx=3,
            pady=3,
        )
    return grid_frame


def _build_paths(self, parent: tk.Frame) -> None:
    app = self.app
    if app is None:
        return
    theme = app.theme
    self._section_title(parent, "Paths & Folders", "A Project (.misora) remembers your workspace. The Game Folder contains game translations.")

    scroll_wrap = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
    scroll_wrap.pack(fill="both", expand=True)
    canvas = self._role(tk.Canvas(scroll_wrap, bg=theme["bg_panel"], highlightthickness=0, bd=0), "panel")
    self._paths_scroll_canvas = canvas
    vscroll = ttk.Scrollbar(scroll_wrap, orient="vertical", command=canvas.yview)
    vscroll.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    canvas.configure(yscrollcommand=vscroll.set)

    body = self._role(tk.Frame(canvas, bg=theme["bg_panel"]), "panel")
    win_id = canvas.create_window((0, 0), window=body, anchor="nw")
    body.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win_id, width=max(320, e.width)))

    workspace = getattr(app, "_current_project_path", None)
    opened = getattr(app, "open_documents", {}) or {}
    current_file = getattr(app, "current_file_path", None)
    active_state = "dirty" if bool(getattr(app, "is_dirty", False)) else "clean"
    if workspace:
        project = f"{workspace} · {len(opened)} opened file(s)"
    else:
        project = f"No saved .misora workspace · {len(opened)} opened file(s)"
    if current_file:
        project += f" · active {Path(current_file).name} ({active_state})"

    # project_folder is the configured Game / Mod root; do not relabel it Project.
    game = getattr(app, "project_folder", None) or getattr(app, "bepinex_project_folder", None)
    roots = getattr(app, "xuat_search_roots", None) or []
    translation = roots[0] if roots else "Not resolved"
    backups = getattr(app, "backup_folder", None)
    if not backups:
        get_backup_dir = getattr(app, "_get_backup_dir", None)
        if callable(get_backup_dir):
            try:
                backups = get_backup_dir()
            except Exception:
                backups = None
    if not backups:
        backups = Path(resolve_legacy_symbol("SCRIPT_DIR", Path(__file__).resolve().parents[3])) / "backups"

    self._path_row(body, "Project", project)
    self._path_row(body, "Game Folder", game or "Not configured")
    check = validate_game_folder(game)
    self._path_row(body, "Game Folder check", check.status if check.ok else check.error)
    self._path_row(body, "Translation Root", translation)
    if roots:
        check = validate_readable_folder(translation, "Translation Root")
        self._path_row(body, "Translation check", check.status if check.ok else check.error)
    self._path_row(body, "Backups", backups)

    ttk.Separator(body, orient="horizontal").pack(fill="x", pady=(10, 4))
    self._button_grid(
        body,
        "WORKSPACE & CONFIGURATION",
        (
            ("Open Project (.misora)...", lambda: app.on_open_project()),
            ("Save Project (.misora)", lambda: app.on_save_project()),
            ("Configure Paths & Backups...", lambda: app.on_open_paths_dialog()),
            ("Run Setup Wizard...", self._on_run_setup_wizard),
            ("Register .unity3d Association (Current User)...", app.on_register_unity3d_association),
        ),
        columns=2,
        pady_top=6,
    )
    self._button_grid(
        body,
        "OPEN FOLDERS",
        (
            ("Open Game Folder", lambda: app.on_open_project_folder()),
            ("Open Translation Root", lambda: app.on_open_xuat_text_folder()),
            ("Open Backups Folder", lambda: app.on_open_backups_folder()),
            ("Open Redirected Resources Folder", app.on_open_redirected_resources_folder),
            ("Open Misora Program Folder", app.on_open_program_folder),
        ),
        columns=2,
        pady_top=10,
    )

    self._role(
        tk.Label(
            body,
            text="EXTERNAL EDITOR",
            bg=theme["bg_panel"],
            fg=theme["misora_pink"],
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ),
        "accent",
    ).pack(fill="x", pady=(10, 4))
    ext_row = self._role(tk.Frame(body, bg=theme["bg_panel"]), "panel")
    ext_row.pack(fill="x", pady=(0, 4))
    self._ext_editor_var = tk.StringVar(master=self.window, value="")
    self._ext_editor_entry = ttk.Entry(
        ext_row,
        textvariable=self._ext_editor_var,
        state="readonly",
    )
    self._ext_editor_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
    self._ext_editor_browse_btn = ttk.Button(
        ext_row,
        text="Browse...",
        style="Small.TButton",
        command=self._on_browse_external_editor,
    )
    self._ext_editor_browse_btn.pack(side="left", padx=(0, 4))
    self._ext_editor_clear_btn = ttk.Button(
        ext_row,
        text="Clear",
        style="Small.TButton",
        command=self._on_clear_external_editor,
    )
    self._ext_editor_clear_btn.pack(side="left")
    self._ext_editor_tooltip = create_tooltip(
        self._ext_editor_entry,
        "External Editor — (System Default)",
        delay_ms=350,
    )
    self._tooltips.append(self._ext_editor_tooltip)
    self._sync_external_editor_row()

    self._role(
        tk.Label(
            body,
            text="INJECT DESTINATION (REDIRECTEDRESOURCES)",
            bg=theme["bg_panel"],
            fg=theme["misora_pink"],
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ),
        "accent",
    ).pack(fill="x", pady=(10, 4))
    inj_row = self._role(tk.Frame(body, bg=theme["bg_panel"]), "panel")
    inj_row.pack(fill="x", pady=(0, 4))
    self._inject_dest_var = tk.StringVar(master=self.window, value="")
    self._inject_dest_entry = ttk.Entry(
        inj_row,
        textvariable=self._inject_dest_var,
        state="readonly",
    )
    self._inject_dest_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
    self._inject_dest_auto_btn = ttk.Button(
        inj_row,
        text="Auto",
        style="Small.TButton",
        command=self._on_auto_inject_dest,
    )
    self._inject_dest_auto_btn.pack(side="left", padx=(0, 4))
    self._inject_dest_browse_btn = ttk.Button(
        inj_row,
        text="Browse...",
        style="Small.TButton",
        command=self._on_browse_inject_dest,
    )
    self._inject_dest_browse_btn.pack(side="left", padx=(0, 4))
    self._inject_dest_clear_btn = ttk.Button(
        inj_row,
        text="Clear",
        style="Small.TButton",
        command=self._on_clear_inject_dest,
    )
    self._inject_dest_clear_btn.pack(side="left")
    self._inject_dest_tooltip = create_tooltip(
        self._inject_dest_entry,
        "Inject Destination — (Auto-detect RedirectedResources)",
        delay_ms=350,
    )
    self._tooltips.append(self._inject_dest_tooltip)
    self._sync_inject_dest_row()

    self._role(
        tk.Label(
            body,
            text="CDN FOLDER (STORY ASSETS)",
            bg=theme["bg_panel"],
            fg=theme["misora_pink"],
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ),
        "accent",
    ).pack(fill="x", pady=(10, 4))
    cdn_row = self._role(tk.Frame(body, bg=theme["bg_panel"]), "panel")
    cdn_row.pack(fill="x", pady=(0, 2))
    self._cdn_folder_var = tk.StringVar(master=self.window, value="")
    self._cdn_folder_entry = ttk.Entry(
        cdn_row,
        textvariable=self._cdn_folder_var,
        state="readonly",
    )
    self._cdn_folder_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
    self._cdn_folder_browse_btn = ttk.Button(
        cdn_row,
        text="Browse...",
        style="Small.TButton",
        command=self._on_browse_cdn_folder,
    )
    self._cdn_folder_browse_btn.pack(side="left", padx=(0, 4))
    self._cdn_folder_clear_btn = ttk.Button(
        cdn_row,
        text="Clear",
        style="Small.TButton",
        command=self._on_clear_cdn_folder,
    )
    self._cdn_folder_clear_btn.pack(side="left")
    self._cdn_folder_tooltip = create_tooltip(
        self._cdn_folder_entry,
        "CDN Folder — Unified with story.bat (story_workflow.cdn_root)",
        delay_ms=350,
    )
    self._tooltips.append(self._cdn_folder_tooltip)
    self._cdn_folder_status_lbl = self._role(
        tk.Label(
            body,
            text="",
            bg=theme["bg_panel"],
            fg=theme["fg_muted"],
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=520,
        ),
        "fg_muted",
    )
    self._cdn_folder_status_lbl.pack(fill="x", pady=(0, 6))
    self._sync_cdn_folder_row()
    self._bind_scoped_mousewheel(canvas, body)


def _sync_external_editor_row(self) -> None:
    app = getattr(self, "app", None)
    if app is None or getattr(self, "_closing", False):
        return
    editor_path = getattr(app, "external_editor_path", None)
    has_custom = bool(editor_path)
    display_val = str(editor_path) if has_custom else "(System Default)"
    tip_val = f"External Editor — {editor_path}" if has_custom else "External Editor — (System Default)"
    if self._ext_editor_var is not None:
        try:
            self._ext_editor_var.set(display_val)
        except Exception:
            pass
    if self._ext_editor_clear_btn is not None:
        try:
            if self._ext_editor_clear_btn.winfo_exists():
                self._ext_editor_clear_btn.configure(state="normal" if has_custom else "disabled")
        except Exception:
            pass
    if self._ext_editor_tooltip is not None and hasattr(self._ext_editor_tooltip, "set_text"):
        try:
            self._ext_editor_tooltip.set_text(tip_val)
        except Exception:
            pass


def _on_browse_external_editor(self) -> None:
    app = getattr(self, "app", None)
    if app is None or getattr(self, "_closing", False):
        return
    app.on_set_external_editor()
    self._sync_external_editor_row()
    if self.window is not None:
        try:
            if self.window.winfo_exists():
                self.window.lift()
        except Exception:
            pass


def _on_clear_external_editor(self) -> None:
    app = getattr(self, "app", None)
    if app is None or getattr(self, "_closing", False):
        return
    app.on_clear_external_editor()
    self._sync_external_editor_row()


def _sync_inject_dest_row(self) -> None:
    app = getattr(self, "app", None)
    if app is None or getattr(self, "_closing", False):
        return
    configured = getattr(app, "inject_destination_dir", None)
    proj = getattr(app, "project_folder", None) or getattr(app, "bepinex_project_folder", None)
    wf_cfg = getattr(app, "_story_workflow_config", None)
    wf_root = wf_cfg.get("translation_root") if isinstance(wf_cfg, dict) else None
    roots = getattr(app, "xuat_search_roots", ()) or ()
    auto_info = resolve_redirected_resources_dir(
        configured_dest=None,
        project_folder=proj,
        story_workflow_translation_root=wf_root,
        xuat_search_roots=roots,
    )
    has_custom = bool(configured)
    if has_custom:
        display_val = str(configured)
        tip_val = f"Inject Destination (Custom) — {configured}"
    elif auto_info.path is not None:
        display_val = f"(Auto-detected: {auto_info.path})"
        tip_val = f"Inject Destination (Auto-detected) — {auto_info.path}"
    else:
        display_val = "(Not detected — choose folder)"
        tip_val = "Inject Destination — Not detected; click Browse... to choose RedirectedResources"
    if self._inject_dest_var is not None:
        try:
            self._inject_dest_var.set(display_val)
        except Exception:
            pass
    if self._inject_dest_auto_btn is not None:
        try:
            if self._inject_dest_auto_btn.winfo_exists():
                self._inject_dest_auto_btn.configure(state="normal" if (has_custom or auto_info.path is not None) else "disabled")
        except Exception:
            pass
    if self._inject_dest_clear_btn is not None:
        try:
            if self._inject_dest_clear_btn.winfo_exists():
                self._inject_dest_clear_btn.configure(state="normal" if has_custom else "disabled")
        except Exception:
            pass
    if self._inject_dest_tooltip is not None and hasattr(self._inject_dest_tooltip, "set_text"):
        try:
            self._inject_dest_tooltip.set_text(tip_val)
        except Exception:
            pass


def _on_auto_inject_dest(self) -> None:
    app = getattr(self, "app", None)
    if app is None or getattr(self, "_closing", False):
        return
    app.inject_destination_dir = None
    if hasattr(app, "_save_user_prefs"):
        app._save_user_prefs(silent=True)
    self._sync_inject_dest_row()
    if hasattr(app, "show_toast"):
        app.show_toast("Inject destination reset to auto-detect RedirectedResources.")


def _on_browse_inject_dest(self) -> None:
    app = getattr(self, "app", None)
    if app is None or getattr(self, "_closing", False):
        return
    initial = getattr(app, "inject_destination_dir", None)
    kw: dict[str, Any] = {
        "title": "Select Inject Destination Folder (RedirectedResources)",
        "parent": self.window,
    }
    if initial:
        try:
            p = Path(initial)
            if p.is_dir():
                kw["initialdir"] = str(p)
        except Exception:
            pass
    chosen = filedialog.askdirectory(**kw)
    if not chosen:
        return
    valid_dir, err = validate_inject_destination_dir(chosen)
    if valid_dir is None or err is not None:
        if hasattr(app, "set_status"):
            app.set_status(f"Invalid inject destination: {err}", is_error=True)
        if hasattr(app, "show_toast"):
            app.show_toast(f"Invalid inject destination: {err}", is_error=True)
        return
    app.inject_destination_dir = valid_dir
    if hasattr(app, "_save_user_prefs"):
        app._save_user_prefs(silent=True)
    self._sync_inject_dest_row()
    if hasattr(app, "show_toast"):
        app.show_toast(f"Inject destination set to '{valid_dir.name}'.")
    if self.window is not None:
        try:
            if self.window.winfo_exists():
                self.window.lift()
        except Exception:
            pass


def _on_clear_inject_dest(self) -> None:
    app = getattr(self, "app", None)
    if app is None or getattr(self, "_closing", False):
        return
    app.inject_destination_dir = None
    if hasattr(app, "_save_user_prefs"):
        app._save_user_prefs(silent=True)
    self._sync_inject_dest_row()


def _sync_cdn_folder_row(self) -> None:
    app = getattr(self, "app", None)
    if app is None or getattr(self, "_closing", False):
        return
    getter = getattr(app, "get_cdn_folder", None)
    cdn_path = getter() if callable(getter) else None
    if cdn_path is None:
        wf_cfg = getattr(app, "_story_workflow_config", None)
        raw_cdn = wf_cfg.get("cdn_root") if isinstance(wf_cfg, dict) else ""
        if isinstance(raw_cdn, str) and raw_cdn.strip():
            cdn_path = Path(raw_cdn.strip())
    has_custom = cdn_path is not None
    display_val = str(cdn_path) if has_custom else "(Not configured)"
    tip_val = (
        f"CDN Folder (story_workflow.cdn_root) — {cdn_path}"
        if has_custom
        else "CDN Folder — Unified with story.bat (story_workflow.cdn_root)"
    )
    if self._cdn_folder_var is not None:
        try:
            self._cdn_folder_var.set(display_val)
        except Exception:
            pass
    if self._cdn_folder_clear_btn is not None:
        try:
            if self._cdn_folder_clear_btn.winfo_exists():
                self._cdn_folder_clear_btn.configure(state="normal" if has_custom else "disabled")
        except Exception:
            pass
    if self._cdn_folder_tooltip is not None and hasattr(self._cdn_folder_tooltip, "set_text"):
        try:
            self._cdn_folder_tooltip.set_text(tip_val)
        except Exception:
            pass
    if self._cdn_folder_status_lbl is not None:
        res = validate_cdn_folder(cdn_path)
        if not res.ok:
            status_txt = f"✗ {res.error}"
            role = "status_error"
        elif res.path is not None:
            status_txt = f"✓ {res.status}"
            role = "status_ok"
        else:
            status_txt = "Unified with story.bat (story_workflow.cdn_root)"
            role = "fg_muted"
        try:
            if self._cdn_folder_status_lbl.winfo_exists():
                self._role(self._cdn_folder_status_lbl, role)
                self._cdn_folder_status_lbl.configure(text=status_txt)
                self._refresh_modal_theme()
        except Exception:
            pass


def _on_browse_cdn_folder(self) -> None:
    app = getattr(self, "app", None)
    if app is None or getattr(self, "_closing", False):
        return
    fd = resolve_legacy_symbol("filedialog", filedialog)
    kw: dict[str, Any] = {
        "title": "Select CDN Folder (story_workflow.cdn_root)",
        "parent": self.window,
        "mustexist": True,
    }
    getter = getattr(app, "get_cdn_folder", None)
    current = getter() if callable(getter) else None
    if current:
        try:
            p = Path(current)
            if p.is_dir():
                kw["initialdir"] = str(p)
        except Exception:
            pass
    chosen = fd.askdirectory(**kw)
    if not chosen:
        return
    setter = getattr(app, "set_cdn_folder", None)
    if callable(setter):
        ok, msg = setter(chosen)
    else:
        ok, msg = False, "CDN folder setter unavailable."
    if not ok:
        if hasattr(app, "set_status"):
            app.set_status(f"Invalid CDN folder: {msg}", is_error=True)
        if hasattr(app, "show_toast"):
            app.show_toast(f"Invalid CDN folder: {msg}", is_error=True)
    elif hasattr(app, "show_toast"):
        app.show_toast(f"CDN folder set to '{Path(chosen).name}'.")
    self._sync_cdn_folder_row()
    if self.window is not None:
        try:
            if self.window.winfo_exists():
                self.window.lift()
        except Exception:
            pass


def _on_clear_cdn_folder(self) -> None:
    app = getattr(self, "app", None)
    if app is None or getattr(self, "_closing", False):
        return
    setter = getattr(app, "set_cdn_folder", None)
    if callable(setter):
        setter(None)
    self._sync_cdn_folder_row()


def _on_run_setup_wizard(self) -> None:
    app = getattr(self, "app", None)
    if app is None or getattr(self, "_closing", False):
        return
    launcher = getattr(app, "on_open_setup_wizard", None)
    if callable(launcher):
        launcher(first_run=False, from_options=True)
    if not getattr(self, "_closing", False) and self.window is not None:
        try:
            if self.window.winfo_exists():
                if self._active_category == "paths":
                    self.show_category("paths")
                self.window.lift()
        except Exception:
            pass


def _path_row(self, parent: tk.Widget, label: str, value: Any) -> None:
    app = self.app
    if app is None:
        return
    theme = app.theme
    row = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
    row.pack(fill="x", pady=5)
    self._role(
        tk.Label(row, text=label, width=18, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"], font=("Segoe UI", 9, "bold")),
        "fg_text",
    ).pack(side="left")
    text = str(value or "Not configured")
    self._role(
        tk.Label(row, text=text, anchor="w", justify="left", wraplength=520, bg=theme["bg_panel"], fg=theme["fg_muted"]),
        "fg_muted",
    ).pack(side="left", fill="x", expand=True)
