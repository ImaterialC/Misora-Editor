from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import ttk
from typing import Any, Optional

from ui.legacy_seam import resolve_legacy_callable, resolve_legacy_symbol
from ui.pa01_layout import set_tooltip_text, sync_box_actions
from ui.theme_utils import THEME_PRESETS, best_contrast_fg, contrast_safe_accent_fg
from ui.widgets import create_tooltip

_DEFAULT_DEBUG_LOG_PATH = Path(__file__).resolve().parents[2] / "misora_debug.log"

class _ReplaceRowProxy:
    """Proxy object maintaining backwards compatibility for self.row_replace."""

    def __init__(self, app: Any) -> None:
        self.app = app

    def pack_forget(self) -> None:
        if hasattr(self.app, "_hide_replace_row"):
            self.app._hide_replace_row()

    def grid_remove(self) -> None:
        if hasattr(self.app, "_hide_replace_row"):
            self.app._hide_replace_row()

    def pack(self, *args: Any, **kwargs: Any) -> None:
        if hasattr(self.app, "_show_replace_row"):
            self.app._show_replace_row()

    def grid(self, *args: Any, **kwargs: Any) -> None:
        if hasattr(self.app, "_show_replace_row"):
            self.app._show_replace_row()

    def winfo_viewable(self) -> bool:
        return bool(getattr(self.app, "_replace_row_visible", False))

    def winfo_manager(self) -> str:
        return "grid" if getattr(self.app, "_replace_row_visible", False) else ""


class ChromeMixin:
    def set_status(
        self,
        message: str,
        is_error: bool = False,
        timeout_ms: Optional[int] = None,
    ) -> None:
        """Update the main status bar label text with contrast/error styling and optional timeout."""
        try:
            if hasattr(self, "_status_after_id") and self._status_after_id:
                try:
                    self.after_cancel(self._status_after_id)
                except Exception:
                    pass
                self._status_after_id = None

            if not hasattr(self, "lbl_status") or not self.lbl_status or not self.lbl_status.winfo_exists():
                return

            t = self.theme
            if is_error:
                error_fg = "#d94862" if t.get("fg_muted") != "#d94862" else "#ff7da7"
                self.lbl_status.config(text=message, fg=error_fg)
            else:
                normal_fg = t.get("fg_muted", "#9c8ec0")
                self.lbl_status.config(text=message, fg=normal_fg)

            if timeout_ms is not None and timeout_ms > 0:
                self._status_after_id = self.after(timeout_ms, self._reset_status)
        except Exception:
            pass

    def _reset_status(self) -> None:
        """Restore the status bar to default text and normal theme styling."""
        try:
            self._status_after_id = None
            if hasattr(self, "lbl_status") and self.lbl_status and self.lbl_status.winfo_exists():
                t = self.theme
                self.lbl_status.config(
                    text=self._default_status_text,
                    fg=t.get("fg_muted", "#9c8ec0"),
                )
        except Exception:
            pass

    def show_toast(
        self,
        message: str,
        duration_ms: int = 2200,
        is_accent: bool = True,
        is_error: bool = False,
        status_bar: bool = True,
    ) -> None:
        """Display a non-intrusive floating toast notification above the action bar."""
        try:
            if status_bar:
                self.set_status(message, is_error=is_error)

            # Check if active toast has identical message (coalesce duplicate)
            if self._toast_active and hasattr(self, "_toast_widget") and self._toast_widget and self._toast_widget.winfo_exists():
                try:
                    current_text = self._toast_widget.cget("text")
                except Exception:
                    current_text = None
                if current_text == message:
                    if self._toast_after_id:
                        try:
                            self.after_cancel(self._toast_after_id)
                        except Exception:
                            pass
                    self._toast_after_id = self.after(duration_ms, self._dismiss_toast)
                    return

            if self._toast_active:
                if hasattr(self, "_toast_queue"):
                    if self._toast_queue and self._toast_queue[-1][0] == message:
                        return
                    self._toast_queue.append((message, duration_ms, is_accent, is_error))
                return

            self._display_toast(message, duration_ms, is_accent, is_error)
        except Exception:
            pass

    def _display_toast(
        self,
        message: str,
        duration_ms: int,
        is_accent: bool,
        is_error: bool,
    ) -> None:
        """Render and place the toast widget with appropriate theme styling and auto-dismiss timer."""
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        try:
            self._toast_active = True
            if not hasattr(self, "_toast_widget") or not self._toast_widget or not self._toast_widget.winfo_exists():
                self._toast_widget = tk.Label(
                    self,
                    text="",
                    font=("Segoe UI", 10, "bold"),
                    bd=1,
                    relief="solid",
                    padx=14,
                    pady=6,
                    cursor="hand2",
                )
                self._toast_widget.bind("<Button-1>", lambda _e=None: self._dismiss_toast())

            t = self.theme
            if is_error:
                bg_col = "#d94862"
                fg_col = _legacy_best_contrast_fg(bg_col, "#14141a", "#ffffff")
            elif is_accent:
                bg_col = t.get("misora_pink", "#a66cff")
                fg_col = _legacy_best_contrast_fg(bg_col)
            else:
                bg_col = t.get("bg_editor", "#282c34")
                fg_col = _legacy_best_contrast_fg(bg_col)

            border_col = t.get("border", "#4b5263")
            self._toast_widget.configure(
                text=message,
                bg=bg_col,
                fg=fg_col,
                highlightthickness=1,
                highlightbackground=border_col,
            )
            # Geometry: place anchored south-east above action bar without occluding buttons
            self._toast_widget.place(relx=1.0, rely=1.0, x=-16, y=-52, anchor="se")
            self._toast_widget.lift()

            if hasattr(self, "_toast_after_id") and self._toast_after_id:
                try:
                    self.after_cancel(self._toast_after_id)
                except Exception:
                    pass
                self._toast_after_id = None

            self._toast_after_id = self.after(duration_ms, self._dismiss_toast)
        except Exception:
            self._toast_active = False

    def _dismiss_toast(self) -> None:
        """Dismiss active toast and display next queued notification if any."""
        try:
            if hasattr(self, "_toast_after_id") and self._toast_after_id:
                try:
                    self.after_cancel(self._toast_after_id)
                except Exception:
                    pass
                self._toast_after_id = None

            if hasattr(self, "_toast_widget") and self._toast_widget and self._toast_widget.winfo_exists():
                self._toast_widget.place_forget()

            if hasattr(self, "_toast_queue") and self._toast_queue:
                msg, dur, acc, err = self._toast_queue.popleft()
                if len(self._toast_queue) > 2 and dur > 1200:
                    dur = 1200
                self._display_toast(msg, dur, acc, err)
            else:
                self._toast_active = False
        except Exception:
            self._toast_active = False

    def _build_menu(self) -> None:
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        self._options_theme_presets = resolve_legacy_symbol("THEME_PRESETS", THEME_PRESETS)
        t = self.theme
        panel_fg = _legacy_best_contrast_fg(t["bg_panel"], t["fg_text"], "#ffffff")
        accent_fg = _legacy_best_contrast_fg(t["misora_pink"])

        self.var_continuous_view = tk.BooleanVar(master=self, value=False)
        self.var_preview_compiled = tk.BooleanVar(master=self, value=False)
        self.var_show_ngui_ribbon = tk.BooleanVar(master=self, value=getattr(self, "_saved_show_ngui_ribbon", False))
        self.var_show_left_panel = tk.BooleanVar(master=self, value=True)
        self._all_menus: list[tk.Menu] = []

        def _menu(parent: tk.Menu) -> tk.Menu:
            menu = tk.Menu(
                parent,
                tearoff=0,
                bg=t["bg_panel"],
                fg=panel_fg,
                activebackground=t["misora_pink"],
                activeforeground=accent_fg,
            )
            self._all_menus.append(menu)
            return menu

        menubar = tk.Menu(
            self,
            bg=t["bg_panel"],
            fg=panel_fg,
            activebackground=t["misora_pink"],
            activeforeground=accent_fg,
        )
        self._all_menus.append(menubar)

        # ------------------------------------------------------------------
        # File — existing file/project lifecycle commands are unchanged.
        # ------------------------------------------------------------------
        self.file_menu = file_menu = _menu(menubar)
        file_menu.add_command(label="Open File...", command=self.on_open_file, accelerator="Ctrl+O")
        file_menu.add_command(label="Force Open Any File...", command=self.on_force_open_file)
        file_menu.add_command(label="Open Folder...", command=self.on_open_folder, accelerator="Ctrl+Shift+O")
        self.recent_menu = _menu(file_menu)
        self.recent_menu.configure(postcommand=self._sync_recent_files_menu)
        file_menu.add_cascade(label="Recent Files", menu=self.recent_menu)
        file_menu.add_separator()
        file_menu.add_command(label="Open Project (.misora)...", command=self.on_open_project)
        file_menu.add_command(label="Save Project (.misora)", command=self.on_save_project, accelerator="Ctrl+S")
        file_menu.add_command(label="Save Project As (.misora)...", command=lambda: self.on_save_project(save_as=True))
        file_menu.add_separator()
        file_menu.add_command(label="Inject to Game / Export...", command=self.on_inject, accelerator="Ctrl+Shift+S")
        file_menu.add_command(label="Inject All Dirty Files...", command=self.on_inject_all)
        file_menu.add_command(label="Save Source File In-Place", command=self.on_save, accelerator="Ctrl+Alt+S")
        file_menu.add_command(label="Reload Current File", command=self.on_reload, accelerator="F5")
        file_menu.add_separator()
        file_menu.add_command(label="Import Script (CSIF / Text)...", command=self.on_import_script, accelerator="Ctrl+Shift+I")
        file_menu.add_command(label="Import from XUAT...", command=self.on_import_from_xuat)
        file_menu.add_command(label="Import from .unity3d...", command=self.on_import_from_unity3d)
        file_menu.add_command(label="Export Script (CSIF)...", command=self.on_export_script, accelerator="Ctrl+Shift+E")
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self._on_app_exit, accelerator="Ctrl+Q")
        menubar.add_cascade(label="File", menu=file_menu)

        # ------------------------------------------------------------------
        # Edit — editing, formatting, selection, and Find & Replace.
        # ------------------------------------------------------------------
        self.edit_menu = tk.Menu(
            menubar,
            tearoff=0,
            bg=t["bg_panel"],
            fg=panel_fg,
            activebackground=t["misora_pink"],
            activeforeground=accent_fg,
            postcommand=self._sync_edit_menu_states,
        )
        self._all_menus.append(self.edit_menu)
        self.edit_menu.add_command(label="Undo", command=self.on_undo, accelerator="Ctrl+Z")
        self.edit_menu.add_command(label="Redo", command=self.on_redo, accelerator="Ctrl+Y")
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="Find...", command=self.on_show_find, accelerator="Ctrl+F")
        self.edit_menu.add_command(label="Find in Files...", command=self.on_show_find_in_files, accelerator="Ctrl+Shift+F")
        self.edit_menu.add_command(label="Replace...", command=self.on_show_replace, accelerator="Ctrl+H")
        self.edit_menu.add_command(label="Clear Search Highlights", command=self.on_clear_search_highlights)
        self.edit_menu.add_command(label="Clear Search Results", command=self.on_clear_search)
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="Previous Box", command=self.on_prev_box, accelerator="Alt+Left")
        self.edit_menu.add_command(label="Next Box", command=self.on_next_box, accelerator="Alt+Right")
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="Bold ([b]...[/b])", command=lambda: self.apply_ngui_wrapper("[b]", "[/b]"), accelerator="Ctrl+B")
        self.edit_menu.add_command(label="Italic ([i]...[/i])", command=lambda: self.apply_ngui_wrapper("[i]", "[/i]"), accelerator="Ctrl+I")
        self.edit_menu.add_command(label="Underline ([u]...[/u])", command=lambda: self.apply_ngui_wrapper("[u]", "[/u]"), accelerator="Ctrl+U")
        self.edit_menu.add_command(label="Wrap Selection with Ruby ([rub:...]...[/rub])", command=self.on_insert_ruby, accelerator="Ctrl+R")
        self.edit_menu.add_command(label="NGUI Color & Gradient Picker...", command=self.on_open_color_picker)
        self.edit_menu.add_command(label="Insert {playername}", command=self.on_insert_playername, accelerator="Ctrl+P")
        self.edit_menu.add_command(label="Reset Color Tag ([-])", command=lambda: self.apply_ngui_wrapper("[-]", ""))
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="Lock / Unlock Active Box", command=self.on_toggle_lock_current_box, accelerator="Ctrl+L")
        self.edit_menu.add_command(label="Select Whole Story Dialogue", command=self.on_select_whole_story, accelerator="Ctrl+Alt+A")
        self.edit_menu.add_separator()
        self.edit_menu.add_command(
            label="Insert Continuation Box",
            command=self.on_insert_continuation_box,
            state="disabled",
        )
        self._idx_edit_insert_continuation = self.edit_menu.index("end")
        self.edit_menu.add_command(
            label="Delete Inserted Box",
            command=self.on_delete_artificial_box,
            accelerator="Ctrl+Alt+Backspace",
            state="disabled",
        )
        self._idx_edit_delete_artificial = self.edit_menu.index("end")
        self.edit_menu.add_command(
            label="Paste Dialogue Box(es)...",
            command=self.on_box_paste,
            accelerator="Ctrl+Alt+V",
            state="disabled",
        )
        self._idx_edit_paste_boxes = self.edit_menu.index("end")
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="Copy Script Across Boxes (Triple Enter)...", command=self.on_copy_script_triple_enter, accelerator="Ctrl+Shift+C")
        self.edit_menu.add_command(label="Paste Script Across Boxes...", command=self.on_paste_cross_box, accelerator="Ctrl+Shift+V")
        menubar.add_cascade(label="Edit", menu=self.edit_menu)

        # ------------------------------------------------------------------
        # View — view mode, Preview, and panel/ruler visibility.
        # ------------------------------------------------------------------
        self.view_menu = view_menu = _menu(menubar)
        view_menu.add_checkbutton(
            label="All Script View",
            variable=self.var_continuous_view,
            command=self._on_toggle_continuous_view,
            selectcolor=t["misora_pink"],
        )
        view_menu.add_checkbutton(
            label="Preview Compiled NGUI Attributes",
            variable=self.var_preview_compiled,
            command=self._on_toggle_preview_compiled,
            selectcolor=t["misora_pink"],
        )
        self._idx_view_preview = view_menu.index("end")
        view_menu.add_checkbutton(
            label="Edit Toolbar",
            variable=getattr(self, "var_show_edit_ribbon", None),
            command=self._on_toggle_edit_ribbon,
            selectcolor=t["misora_pink"],
        )
        view_menu.add_checkbutton(
            label="NGUI Formatting Toolbar",
            variable=self.var_show_ngui_ribbon,
            command=self._on_toggle_ngui_ribbon,
            selectcolor=t["misora_pink"],
        )
        view_menu.add_separator()
        view_menu.add_checkbutton(
            label="Show Left Panel",
            variable=self.var_show_left_panel,
            command=self._on_toggle_left_panel,
            selectcolor=t["misora_pink"],
        )
        view_menu.add_command(label="Appearance & Customize...", command=lambda: self._open_options_dialog("appearance"), accelerator="Ctrl+,")
        view_menu.add_command(label="Toggle MTL Panel", command=lambda: self._toggle_side_drawer("mtl"))
        view_menu.add_command(label="Toggle AI Prompt Panel", command=lambda: self._toggle_side_drawer("ai_prompt"))
        view_menu.add_command(label="Toggle NGUI Glossary Panel", command=lambda: self._toggle_side_drawer("glossary"), accelerator="F1")
        view_menu.add_separator()
        self.var_show_line_numbers = tk.BooleanVar(master=self, value=self.show_line_numbers)
        view_menu.add_checkbutton(
            label="Show Line Numbers (Vertical)",
            variable=self.var_show_line_numbers,
            command=self._on_toggle_line_numbers,
            selectcolor=t["misora_pink"],
        )
        self.var_show_column_ruler = tk.BooleanVar(master=self, value=self.show_column_ruler)
        view_menu.add_checkbutton(
            label="Show Column Ruler (Horizontal)",
            variable=self.var_show_column_ruler,
            command=self._on_toggle_column_ruler,
            selectcolor=t["misora_pink"],
        )
        menubar.add_cascade(label="View", menu=view_menu)

        # ------------------------------------------------------------------
        # Tools — active tools/translation utilities, including Kyouka.
        # ------------------------------------------------------------------
        self.tools_menu = tools_menu = _menu(menubar)
        tools_menu.add_command(label="Auto Word Wrap...", command=self.on_open_auto_word_wrap)
        tools_menu.add_command(label="Translator Assistant...", command=self.on_open_translator_assistant, accelerator="Ctrl+T")
        tools_menu.add_command(label="Translate Current Box", command=self.on_translate_current_box, accelerator="F8")
        tools_menu.add_command(label="Batch Translate Story...", command=self.on_batch_translate)
        tools_menu.add_command(label="Check Installed Bundle Integrity...", command=self.on_open_bundle_integrity_checker)
        tools_menu.add_command(label="Inspect Installed Translations...", command=self.on_open_translation_inspector)
        tools_menu.add_command(label="XUAT Translation Archiving...", command=self.on_clean_archive_xuat)
        tools_menu.add_command(
            label="Clear Dialogue (Keep Skeleton Only)...",
            command=self.on_clear_dialogue_skeleton,
        )
        tools_menu.add_separator()

        self.datamine_menu = self.kyouka_menu = _menu(tools_menu)
        self.kyouka_menu.add_command(label="Launch Kyouka Connection", command=self.on_launch_datamine, accelerator="F9")
        self.kyouka_menu.add_separator()
        self.kyouka_menu.add_command(label="Select Kyouka Executable / Script...", command=self.on_select_datamine_exe)
        self.kyouka_menu.add_command(label="Open Kyouka Program Folder", command=self.on_open_datamine_folder)
        tools_menu.add_cascade(label="Kyouka Connection", menu=self.kyouka_menu)
        menubar.add_cascade(label="Tools", menu=tools_menu)

        # ------------------------------------------------------------------
        # Options — centralized PA-02b Options & Settings modal.
        # ------------------------------------------------------------------
        self.options_menu = options_menu = _menu(menubar)
        options_menu.add_command(
            label="Appearance & Customize",
            command=lambda: self._open_options_dialog("appearance"),
        )
        options_menu.add_command(
            label="Paths & Folders",
            command=lambda: self._open_options_dialog("paths"),
        )
        options_menu.add_command(
            label="MTL & XUAT Settings",
            command=lambda: self._open_options_dialog("mtl"),
        )
        options_menu.add_command(
            label="AI Quick Launch",
            command=lambda: self._open_options_dialog("ai_quick_launch"),
        )
        options_menu.add_command(
            label="Log",
            command=lambda: self._open_options_dialog("debug"),
        )

        menubar.add_cascade(label="Options", menu=options_menu)

        # ------------------------------------------------------------------
        # Help
        # ------------------------------------------------------------------
        help_menu = _menu(menubar)
        help_menu.add_command(label="Support the Creator...", command=self.on_support_me)
        help_menu.add_separator()
        help_menu.add_command(label="About Misora: Story Editor", command=self.on_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.config(menu=menubar)
    def _build_search_bar(self) -> None:
        _legacy_create_tooltip = resolve_legacy_callable("create_tooltip", create_tooltip)
        _legacy_replace_row_proxy = resolve_legacy_symbol("_ReplaceRowProxy", _ReplaceRowProxy)
        t = self.theme
        self.search_frame = self._tag_role(
            tk.Frame(self, bg=t["bg_panel"], bd=1, relief="solid", highlightbackground=t["border"], highlightthickness=1),
            "panel_box"
        )
        self.search_frame.pack(fill="x", padx=8, pady=(6, 4))
        # Start collapsed — Ctrl+F will show it; build it packed then immediately hide
        self.search_frame.pack_forget()
        self._search_bar_visible = False

        self.search_grid = self._tag_role(tk.Frame(self.search_frame, bg=t["bg_panel"]), "panel")
        self.search_grid.pack(fill="x", padx=8, pady=4)

        self.search_grid.columnconfigure(0, weight=0)
        self.search_grid.columnconfigure(1, weight=1)
        self.search_grid.columnconfigure(2, weight=0, uniform="search_btn")
        self.search_grid.columnconfigure(3, weight=0, uniform="search_btn")
        self.search_grid.columnconfigure(4, weight=0)
        self.search_grid.rowconfigure(0, uniform="search_row", pad=2)
        self.search_grid.rowconfigure(1, uniform="search_row", pad=2)

        # Row 0: Find
        self.lbl_find = self._tag_role(
            tk.Label(self.search_grid, text="Find:", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["misora_pink"], width=7, anchor="w"),
            "label_accent"
        )
        self.lbl_find.grid(row=0, column=0, padx=(0, 6), pady=2, sticky="w")

        self.search_var = tk.StringVar(master=self)
        self.search_entry = self._tag_role(
            tk.Entry(
                self.search_grid,
                textvariable=self.search_var,
                font=("Consolas", 10),
                bg=t["bg_editor"],
                fg=t["fg_text"],
                insertbackground=t["misora_pink"],
                exportselection=False,
                bd=1,
                relief="solid",
                highlightthickness=1,
                highlightcolor=t["misora_pink"]
            ),
            "entry_editor"
        )
        self.search_entry.grid(row=0, column=1, padx=(0, 8), pady=2, sticky="ew")
        self.search_entry.bind("<Return>", lambda e: self.on_start_search())
        self.search_entry.bind("<Escape>", lambda e: self.on_hide_search(e))

        self.ico_find = self.get_icon("search", (14, 14))
        self.ico_cancel = self.get_icon("cancel", (14, 14))
        self.btn_find = ttk.Button(self.search_grid, text=" Find", image=self.ico_find, compound="left", style="SearchPink.TButton", command=self.on_start_search, width=11)
        self.btn_find.grid(row=0, column=2, padx=4, pady=2, sticky="nsew")

        self.btn_cancel = ttk.Button(self.search_grid, text=" Cancel", image=self.ico_cancel, compound="left", style="Search.TButton", command=self.on_cancel_search, state="disabled", width=11)
        self.btn_cancel.grid(row=0, column=3, padx=4, pady=2, sticky="nsew")

        self.ico_close = self.get_icon("close", (12, 12))
        self.btn_close_search = ttk.Button(self.search_grid, text="✕", image=self.ico_close, style="Small.TButton", command=self._hide_search_bar, width=3)
        self.btn_close_search.grid(row=0, column=4, padx=(4, 0), pady=2, sticky="e")
        _legacy_create_tooltip(self.btn_close_search, "Close Search Bar (Esc)")

        # Row 1: Replace (hidden initially until on_show_replace)
        self.lbl_replace = self._tag_role(
            tk.Label(self.search_grid, text="Replace:", font=("Segoe UI", 9, "bold"),
                     bg=t["bg_panel"], fg=contrast_safe_accent_fg(t["accent_blue"], t["bg_panel"]),
                     width=7, anchor="w"),
            "label_replace"
        )

        self.replace_var = tk.StringVar(master=self)
        self.replace_entry = self._tag_role(
            tk.Entry(
                self.search_grid,
                textvariable=self.replace_var,
                font=("Consolas", 10),
                bg=t["bg_editor"],
                fg=t["fg_text"],
                insertbackground=t["misora_pink"],
                exportselection=False,
                bd=1,
                relief="solid",
                highlightthickness=1,
                highlightcolor=t["accent_blue"]
            ),
            "entry_editor"
        )
        self.replace_entry.bind("<Escape>", lambda e: self.on_hide_search(e))
        self.replace_entry.bind("<Return>", lambda e: self.on_replace_next())

        self.ico_replace = self.get_icon("replace", (14, 14))
        self.ico_replace_all = self.get_icon("replace_all", (14, 14))
        self.btn_replace = ttk.Button(self.search_grid, text=" Replace", image=self.ico_replace, compound="left", style="Search.TButton", command=self.on_replace_next, width=11)
        self.btn_replace_all = ttk.Button(self.search_grid, text=" Replace All", image=self.ico_replace_all, compound="left", style="Search.TButton", command=self.on_replace_all, width=11)
        _legacy_create_tooltip(self.btn_replace, "Replace Next — Replace the current match in editor (Ctrl+H)")
        _legacy_create_tooltip(self.btn_replace_all, "Replace All — Replace all matching occurrences across active scope")

        self.replace_spacer = self._tag_role(tk.Frame(self.search_grid, bg=t["bg_panel"], width=28, height=1), "panel")
        self.row_replace = _legacy_replace_row_proxy(self)
        self._replace_row_visible = False
        self._hide_replace_row()

        row2 = self._tag_role(tk.Frame(self.search_frame, bg=t["bg_panel"]), "panel")
        row2.pack(fill="x", padx=8, pady=(0, 4))

        self.var_case = tk.BooleanVar(master=self, value=False)
        self.var_regex = tk.BooleanVar(master=self, value=False)
        self.var_ignore_ws = tk.BooleanVar(master=self, value=True)
        self.var_inc_bundles = tk.BooleanVar(master=self, value=True)
        self.var_inc_text = tk.BooleanVar(master=self, value=True)

        self.cb_case = ttk.Checkbutton(row2, text="Match Case", variable=self.var_case, style="Panel.TCheckbutton")
        self.cb_case.pack(side="left", padx=4)
        _legacy_create_tooltip(self.cb_case, "Match Case — Distinguish uppercase and lowercase letters")

        self.cb_rx = ttk.Checkbutton(row2, text="Regex", variable=self.var_regex, style="Panel.TCheckbutton")
        self.cb_rx.pack(side="left", padx=4)
        _legacy_create_tooltip(self.cb_rx, "Regex — Interpret Find query as a Python regular expression")

        self.cb_ws = ttk.Checkbutton(row2, text="Ignore spaces + player", variable=self.var_ignore_ws, style="Panel.TCheckbutton")
        self.cb_ws.pack(side="left", padx=4)
        _legacy_create_tooltip(self.cb_ws, "Ignore Whitespace & {playername} — Match text regardless of linebreaks or {0}/{playername}")

        self.cb_bdl = ttk.Checkbutton(row2, text=".unity3d", variable=self.var_inc_bundles, style="Panel.TCheckbutton")
        self.cb_bdl.pack(side="left", padx=2)
        _legacy_create_tooltip(self.cb_bdl, "Include Bundles — Include .unity3d story bundles in search")
        self.cb_txt = ttk.Checkbutton(row2, text=".txt", variable=self.var_inc_text, style="Panel.TCheckbutton")
        self.cb_txt.pack(side="left", padx=2)
        _legacy_create_tooltip(self.cb_txt, "Include Text — Include .txt scripts in search")

        from core.workspace import SEARCH_SCOPES
        scope_row = self._tag_role(tk.Frame(self.search_frame, bg=t["bg_panel"]), "panel")
        scope_row.pack(fill="x", padx=8, pady=(0, 3))
        self.scope_var = tk.StringVar(master=self, value="current")
        for attr, token in (("rb_cur", "current"), ("rb_opened", "opened"),
                            ("rb_folder", "folder"), ("rb_proj", "project")):
            radio = ttk.Radiobutton(scope_row, text=SEARCH_SCOPES[token], variable=self.scope_var,
                                    value=token, style="Panel.TRadiobutton", command=self._sync_scope_widgets)
            radio.pack(side="left", padx=3)
            setattr(self, attr, radio)
            _legacy_create_tooltip(radio, f"Find and Replace All in {SEARCH_SCOPES[token]}")
        row2 = self._tag_role(tk.Frame(self.search_frame, bg=t["bg_panel"]), "panel")
        row2.pack(fill="x", padx=8, pady=(0, 3))

        # Browse [...] button on LEFT of entry
        self.btn_browse_search_folder = ttk.Button(row2, text="...", style="Small.TButton", command=self.on_browse_scope_path, width=3)
        self.btn_browse_search_folder.pack(side="left", padx=(0, 2))
        _legacy_create_tooltip(self.btn_browse_search_folder, "Choose a search folder or Game Folder")

        # Directory path entry on RIGHT of [...], expands to fill remaining space
        self.folder_path_var = tk.StringVar(master=self, value="")
        self.folder_path_var.trace_add("write", lambda *args: self._on_folder_path_var_trace())
        self.folder_path_entry = self._tag_role(
            tk.Entry(
                row2,
                textvariable=self.folder_path_var,
                font=("Segoe UI", 9),
                bg=t["bg_editor"],
                fg=t["fg_text"],
                exportselection=False,
                bd=1,
                relief="solid",
            ),
            "entry_editor"
        )
        self.folder_path_entry.pack(side="left", fill="x", expand=True, padx=(0, 2))
        self.folder_path_entry.bind("<Return>", lambda e: self.on_start_search())
        self.folder_path_entry.bind("<FocusOut>", lambda e: self._save_user_prefs(silent=True))

        _legacy_create_tooltip(self.btn_find, "Find all matches in the selected scope (Enter)")
        _legacy_create_tooltip(self.btn_cancel, "Stop the running search")
        _legacy_create_tooltip(self.folder_path_entry, "Selected Folder or Game Folder for this search")
        for row in self.search_frame.winfo_children():
            for control in row.winfo_children():
                if control not in (self.search_entry, self.replace_entry):
                    control.bind("<Escape>", self.on_hide_search)

        self._sync_scope_widgets()

    def _show_replace_row(self) -> None:
        """Show Replace row in search bar 5-column grid (BUG-38)."""
        if hasattr(self, "lbl_replace"):
            self.lbl_replace.grid(row=1, column=0, padx=(0, 6), pady=2, sticky="w")
            self.replace_entry.grid(row=1, column=1, padx=(0, 8), pady=2, sticky="ew")
            self.btn_replace.grid(row=1, column=2, padx=4, pady=2, sticky="nsew")
            self.btn_replace_all.grid(row=1, column=3, padx=4, pady=2, sticky="nsew")
            if hasattr(self, "replace_spacer"):
                self.replace_spacer.grid(row=1, column=4, padx=(4, 0), pady=2, sticky="e")
        self._replace_row_visible = True

    def _hide_replace_row(self) -> None:
        """Hide Replace row in search bar 5-column grid (BUG-38)."""
        if hasattr(self, "lbl_replace"):
            self.lbl_replace.grid_remove()
            self.replace_entry.grid_remove()
            self.btn_replace.grid_remove()
            self.btn_replace_all.grid_remove()
            if hasattr(self, "replace_spacer"):
                self.replace_spacer.grid_remove()
        self._replace_row_visible = False

    def _sync_debug_menu_states(self) -> None:
        _legacy_debug_log_path = resolve_legacy_symbol("DEBUG_LOG_PATH", _DEFAULT_DEBUG_LOG_PATH)
        exists_state = "normal" if _legacy_debug_log_path.is_file() else "disabled"
        try:
            self.debug_menu.entryconfig(self._idx_open_log, state=exists_state)
            self.debug_menu.entryconfig(self._idx_clear_log, state=exists_state)
        except Exception:
            pass

    def _build_status_bar(self) -> None:
        _legacy_create_tooltip = resolve_legacy_callable("create_tooltip", create_tooltip)
        t = self.theme
        action_bar = self._tag_role(
            tk.Frame(self, bg=t["bg_panel"], bd=1, relief="solid", highlightbackground=t["border"], highlightthickness=1),
            "panel_box"
        )
        self.action_bar = action_bar
        pack_kw = {"side": "bottom", "fill": "x", "padx": 8, "pady": (0, 6)}
        if hasattr(self, "h_paned") and self.h_paned.winfo_exists():
            pack_kw["before"] = self.h_paned
        action_bar.pack(**pack_kw)

        self.ico_save = self.get_icon("save", (15, 15))
        self.btn_save = ttk.Button(action_bar, text=" Inject / Export... (Ctrl+Shift+S)", image=self.ico_save, compound="left", style="Pink.TButton", command=self.on_inject)
        self.btn_save._pa01_wide_label = " Inject / Export... (Ctrl+Shift+S)"
        self.btn_save._pa01_compact_label = "Inject"
        self.btn_save.pack(side="right", padx=4)
        _legacy_create_tooltip(
            self.btn_save,
            "Inject active or all dirty files to RedirectedResources / destination (Ctrl+Shift+S). Use Ctrl+Alt+S to save source file in-place, or Ctrl+S to save the .misora project.",
        )

        self.ico_revert = self.get_icon("revert", (15, 15))
        self.btn_revert = ttk.Button(action_bar, text=" Revert Box", image=self.ico_revert, compound="left", style="TButton", command=self.on_revert_box)
        self.btn_revert._pa01_wide_label = " Revert Box"
        self.btn_revert._pa01_compact_label = "Revert"
        self.btn_revert.pack(side="right", padx=4)
        _legacy_create_tooltip(self.btn_revert, "Revert Dialogue Box — Discard unsaved edits on the active dialogue box")

        self.var_sync_xuat = tk.BooleanVar(master=self, value=True)
        self.cb_sync_xuat = ttk.Checkbutton(
            action_bar,
            text="Also update matching XUAT .txt dictionary on Save",
            variable=self.var_sync_xuat,
            style="Panel.TCheckbutton"
        )
        self.cb_sync_xuat._pa01_wide_label = "Also update matching XUAT .txt dictionary on Save"
        self.cb_sync_xuat._pa01_compact_label = "Sync XUAT"
        self.cb_sync_xuat.pack(side="right", padx=(8, 12))
        _legacy_create_tooltip(self.cb_sync_xuat, "Sync XUAT on Save — Keep matching XUAT .txt translation entries updated when saving")

        self.lbl_status = self._tag_role(
            tk.Label(action_bar, text=getattr(self, "_default_status_text", "Ready. Drag & Drop or open a .unity3d bundle or folder to begin."), font=("Segoe UI", 9), bg=t["bg_panel"], fg=t["fg_muted"], width=1, anchor="w"),
            "label_muted"
        )
        self.lbl_status.pack(side="left", fill="x", expand=True, padx=8, pady=6)

        self.status_progress_bar = ttk.Progressbar(action_bar, mode="determinate", length=150)
        self.status_progress_bar.pack(side="left", padx=(4, 8), pady=4)
        self.status_progress_bar.pack_forget()
        self.progress_bar = self.status_progress_bar

    def _sync_recent_files_menu(self) -> None:
        """Dynamically populate Recent Files submenu."""
        _legacy_path = resolve_legacy_symbol("Path", Path)
        if not hasattr(self, "recent_menu"):
            return
        self.recent_menu.delete(0, tk.END)
        recents = getattr(self, "recent_files", [])
        valid_recents = [p for p in recents if isinstance(p, _legacy_path) and p.exists()]
        if not valid_recents:
            self.recent_menu.add_command(label="(No recent files)", state="disabled")
            return
        for fp in valid_recents[:12]:
            self.recent_menu.add_command(
                label=f"{fp.name}  ({fp.parent})",
                command=lambda p=fp: self.open_file(p),
            )
        self.recent_menu.add_separator()
        self.recent_menu.add_command(
            label="Clear Recent Files",
            command=self._clear_recent_files,
        )

    def _clear_recent_files(self) -> None:
        self.recent_files = []
        self._save_user_prefs(silent=True)
        self.show_toast("Cleared recent files history")

    def _hide_search_bar(self) -> None:
        if hasattr(self, "search_frame"):
            self.search_frame.pack_forget()
            self._search_bar_visible = False
            clear_hl = getattr(self, "on_clear_search_highlights", None)
            if callable(clear_hl):
                clear_hl(silent=True)
            continuous = bool(
                getattr(self, "var_continuous_view", None)
                and self.var_continuous_view.get()
            )
            current_doc = getattr(self, "current_doc", None)

            if continuous and current_doc:
                target = None
                if not getattr(self, "is_box0_active", False):
                    visible_cards = getattr(self, "_as_visible_cards", {})
                    card = visible_cards.get(getattr(self, "current_box_idx", -1))
                    card_text = getattr(card, "txt_body", None) if card is not None else None
                    if card_text is not None:
                        try:
                            if card_text.winfo_exists() and card_text.winfo_viewable():
                                target = card_text
                        except Exception:
                            target = None
                if target is None:
                    target = getattr(self, "cont_canvas", None)
            elif current_doc and getattr(self, "is_box0_active", False):
                target = getattr(self, "txt_box0_summary", None)
            elif continuous:
                # Plain-text documents use the legacy editable continuous widget.
                target = getattr(self, "txt_continuous", None)
            else:
                target = getattr(self, "txt_dialogue", None)

            if target is not None:
                try:
                    if not hasattr(target, "winfo_exists") or target.winfo_exists():
                        target.focus_set()
                except Exception:
                    pass

    def _sync_edit_menu_states(self) -> None:
        """Refresh box actions independently of the Undo/Redo journal."""
        sync_box_actions(self)
        if vars(self).get("edit_menu") is None:
            return
        try:
            cur_fp = str(self.current_file_path) if self.current_file_path else None
            can_u = self.undo_journal.can_undo(cur_fp)
            u_lbl = self.undo_journal.undo_label(cur_fp)
            self.edit_menu.entryconfigure(0, label=f"Undo {u_lbl}" if u_lbl else "Undo", state="normal" if can_u else "disabled")
            can_r = self.undo_journal.can_redo(cur_fp)
            r_lbl = self.undo_journal.redo_label(cur_fp)
            self.edit_menu.entryconfigure(1, label=f"Redo {r_lbl}" if r_lbl else "Redo", state="normal" if can_r else "disabled")
            btn_u = vars(self).get("btn_ribbon_undo")
            if btn_u is not None:
                set_tooltip_text(btn_u, f"Undo — {u_lbl} (Ctrl+Z)" if (can_u and u_lbl) else "Undo (Ctrl+Z)")
            btn_r = vars(self).get("btn_ribbon_redo")
            if btn_r is not None:
                set_tooltip_text(btn_r, f"Redo — {r_lbl} (Ctrl+Y)" if (can_r and r_lbl) else "Redo (Ctrl+Y)")
        except Exception:
            pass

    def _sync_external_editor_menu(self) -> None:
        if not hasattr(self, "_ext_editor_menu"):
            return
        self._ext_editor_menu.delete(0, "end")
        self._ext_editor_menu.add_command(label="Set / Change Editor Program...", command=self.on_set_external_editor)
        self._ext_editor_menu.add_command(label="Clear Editor Selection", command=self.on_clear_external_editor)
        self._ext_editor_menu.add_separator()
        cur_desc = f"Current: {self.external_editor_path.name}" if self.external_editor_path else "Current: (None - default)"
        self._ext_editor_menu.add_command(label=cur_desc, state="disabled")
