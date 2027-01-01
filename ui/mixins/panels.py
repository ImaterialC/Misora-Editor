from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import List, Optional

from ui.adv_inspector import AdvInspector
from ui.dialogs.common import DIALOGUE_MAX_DIGITS, DIALOGUE_MAX_LINES
from ui.legacy_seam import is_alt_modifier, resolve_legacy_callable, resolve_legacy_symbol
from ui.theme_utils import (
    HEX_COLOR_RE, _wcag_muted_fg, best_contrast_fg, contrast_safe_accent_fg, wcag_relative_luminance,
)
from ui.widgets import NguiColorPickerPopup, create_tooltip
from ui.pa01_layout import (
    INITIAL_INSERT_TIP,
    apply_pa01_adaptive_controls,
    apply_pa01_responsive_panels,
    bind_editor_reflow,
    collapse_left_panel_if_narrow,
    get_pa01_box_cluster_palette,
    is_pa01_narrow_mode,
    load_pa01_icon,
    select_active_editor_text,
    sync_dialogue_select_checkbox_icons,
    sync_edit_ribbon_visibility,
    sync_pa01_box_select_toggle,
    sync_pa01_header_grid,
    sync_pa01_nav_capsule,
    sync_pa01_preview_button,
    sync_pa01_view_segments,
    sync_right_rail_visibility,
    sync_select_box_placement,
    toggle_pa01_box_selection,
)


class PanelsMixin:
    def _build_main_panels(self) -> None:
        _legacy_dialogue_max_digits = resolve_legacy_symbol("DIALOGUE_MAX_DIGITS", DIALOGUE_MAX_DIGITS)
        _legacy_dialogue_max_lines = resolve_legacy_symbol("DIALOGUE_MAX_LINES", DIALOGUE_MAX_LINES)
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        _legacy_create_tooltip = resolve_legacy_callable("create_tooltip", create_tooltip)
        t = self.theme
        d_fam = self.prefs["dialogue_font_family"]
        d_sz = int(self.prefs["dialogue_font_size"])
        r_sz = int(self.prefs["raw_font_size"])
        u_sz = int(self.prefs["ui_font_size"])

        self.h_paned = self._tag_role(
            tk.PanedWindow(
                self,
                orient=tk.HORIZONTAL,
                bg=t["border"],
                sashwidth=6,
                sashrelief="flat",
                opaqueresize=False
            ),
            "sash"
        )
        self.h_paned.pack(fill="both", expand=True, padx=8, pady=4)

        # LEFT PANEL: Upgraded Dual-Tab Dock (Search Results & Opened Files Cache #3B)
        self.left_frame = self._tag_role(tk.Frame(self.h_paned, bg=t["bg_panel"]), "panel")
        self.h_paned.add(self.left_frame, minsize=160, width=self._left_dock_width, stretch="never")

        # Dock Tab Switcher Bar
        self.dock_tab_bar = self._tag_role(tk.Frame(self.left_frame, bg=t["bg_panel"]), "panel")
        self.dock_tab_bar.pack(fill="x", padx=4, pady=(4, 2))

        self.btn_tab_search = tk.Button(
            self.dock_tab_bar,
            text="Search Results",
            font=("Segoe UI", max(8, u_sz - 1), "bold"),
            relief="flat",
            bd=1,
            cursor="hand2",
            command=lambda: self._switch_dock_tab("search"),
        )
        self.btn_tab_search.pack(side="left", padx=(2, 2))
        self.btn_tab_search.bind("<Double-Button-1>", lambda _e: self.on_show_find())
        _legacy_create_tooltip(self.btn_tab_search, "Search Results — Double-click to Find")

        self.btn_tab_files = tk.Button(
            self.dock_tab_bar,
            text="Opened Files",
            font=("Segoe UI", max(8, u_sz - 1), "bold"),
            relief="flat",
            bd=1,
            cursor="hand2",
            command=lambda: self._switch_dock_tab("files"),
        )
        self.btn_tab_files.pack(side="left", padx=(2, 2))
        _legacy_create_tooltip(self.btn_tab_files, "Opened Files — Double-click to open another file")
        self.btn_tab_files.bind("<Double-Button-1>", lambda e: self.on_open_file())

        self.btn_dock_pin = ttk.Button(
            self.dock_tab_bar,
            text="◀",
            style="Small.TButton",
            command=self._toggle_dock_collapse,
            width=2,
        )
        self.btn_dock_pin.pack(side="right", padx=(2, 2))
        self._dock_pin_tooltip = _legacy_create_tooltip(self.btn_dock_pin, "Hide Left Panel")

        # --- TAB 1: Search Results ---
        self.tab_search_frame = self._tag_role(tk.Frame(self.left_frame, bg=t["bg_panel"]), "panel")

        left_header = self._tag_role(tk.Frame(self.tab_search_frame, bg=t["bg_panel"]), "panel")
        left_header.pack(fill="x", padx=6, pady=(4, 4))
        self.lbl_results_title = self._tag_role(
            tk.Label(
                left_header,
                text="Search Results (0 matches)",
                font=("Segoe UI", u_sz, "bold"),
                bg=t["bg_panel"],
                fg=t["misora_pink"],
                anchor="w",
                width=1,
            ),
            "label_accent"
        )

        self.lbl_results_title.pack(fill="x", pady=(0, 2))
        self.btn_clear_res = ttk.Button(left_header, text="Clear", width=5, style="Small.TButton", command=self.on_clear_search)
        self.btn_clear_res.pack(side="right")
        _legacy_create_tooltip(self.btn_clear_res, "Clear Search Results")

        self.btn_clear_highlights = ttk.Button(
            left_header,
            text="Clear Highlights",
            style="Small.TButton",
            command=self.on_clear_search_highlights,
        )
        self.btn_clear_highlights.pack(side="right", padx=(0, 3))
        _legacy_create_tooltip(self.btn_clear_highlights, "Clear editor search highlights (keep search results)")


        self.tree_container = self._tag_role(tk.Frame(self.tab_search_frame, bg=t["bg_editor"], bd=1, relief="solid"), "editor_box")
        self.tree_container.pack(fill="both", expand=True, padx=4, pady=(0, 6))
        self.tree_container.pack_propagate(False)

        res_scroll_y = ttk.Scrollbar(self.tree_container, orient="vertical")
        res_scroll_y.pack(side="right", fill="y")
        res_scroll_x = ttk.Scrollbar(self.tree_container, orient="horizontal")
        res_scroll_x.pack(side="bottom", fill="x")

        self.txt_results = tk.Text(
            self.tree_container,
            wrap="none",
            font=("Segoe UI", u_sz),
            bg=t["bg_editor"],
            fg=t["fg_text"],
            insertwidth=0,
            cursor="arrow",
            padx=6,
            pady=4,
            bd=0,
            relief="flat",
            exportselection=False,
            state="disabled",
            yscrollcommand=res_scroll_y.set,
            xscrollcommand=res_scroll_x.set,
        )
        self.txt_results.pack(side="left", fill="both", expand=True)
        res_scroll_y.config(command=self.txt_results.yview)
        res_scroll_x.config(command=self.txt_results.xview)

        self.txt_results.tag_configure(
            "file_header",
            font=("Segoe UI", u_sz, "bold"),
            foreground=t["misora_pink"],
            spacing1=4,
            spacing3=2,
        )
        self.txt_results.tag_configure(
            "box_badge",
            font=("Consolas", max(8, u_sz - 1), "bold"),
            foreground=contrast_safe_accent_fg(t["accent_blue"], t["bg_editor"]),
        )
        self.txt_results.tag_configure(
            "speaker_tag",
            font=("Segoe UI", u_sz, "bold"),
            foreground=t["fg_text"],
        )
        self.txt_results.tag_configure(
            "selected_row",
            background=t["highlight_bg"],
        )
        self.txt_results.tag_configure(
            "match_hl",
            background=t["misora_pink"],
            foreground=_legacy_best_contrast_fg(t["misora_pink"]),
            font=("Segoe UI", u_sz, "bold"),
        )
        self.txt_results.tag_raise("match_hl")

        self.txt_results.bind("<Button-1>", self._on_results_click)
        for _seq in ("<B1-Motion>", "<Shift-Button-1>", "<Shift-B1-Motion>", "<Double-Button-1>", "<Triple-Button-1>"):
            self.txt_results.bind(_seq, lambda _e: "break")
        self.txt_results.bind("<Button-3>", self._on_results_right_click)
        self.txt_results.bind("<Up>", lambda e: self._on_results_step(-1))
        self.txt_results.bind("<Down>", lambda e: self._on_results_step(1))

        # --- TAB 2: Opened Files Cache ---
        self.tab_files_frame = self._tag_role(tk.Frame(self.left_frame, bg=t["bg_panel"]), "panel")

        files_header = self._tag_role(tk.Frame(self.tab_files_frame, bg=t["bg_panel"]), "panel")
        files_header.pack(fill="x", padx=6, pady=(4, 4))
        self.lbl_files_title = self._tag_role(
            tk.Label(
                files_header,
                text="Opened Files (0)",
                font=("Segoe UI", u_sz, "bold"),
                bg=t["bg_panel"],
                fg=t["misora_pink"],
                anchor="w"
            ),
            "label_accent"
        )
        self.lbl_files_title.pack(side="left", fill="x", expand=True)

        self.ico_folder = self.get_icon("folder", (13, 13))
        self.btn_open_more = ttk.Button(files_header, text=" Open...", image=self.ico_folder, compound="left", style="Small.TButton", command=self.on_open_file)
        self.btn_open_more.pack(side="right")
        _legacy_create_tooltip(self.btn_open_more, "Open More Files — Add story files or bundles to workspace (Ctrl+O)")

        self.files_container = self._tag_role(tk.Frame(self.tab_files_frame, bg=t["bg_editor"], bd=1, relief="solid"), "editor_box")
        self.files_container.pack(fill="both", expand=True, padx=4, pady=(0, 6))
        self.files_container.pack_propagate(False)

        files_scroll_y = ttk.Scrollbar(self.files_container, orient="vertical")
        files_scroll_y.pack(side="right", fill="y")
        files_scroll_x = ttk.Scrollbar(self.files_container, orient="horizontal")
        files_scroll_x.pack(side="bottom", fill="x")

        self.txt_opened_files = tk.Text(
            self.files_container,
            wrap="none",
            font=("Segoe UI", u_sz),
            bg=t["bg_editor"],
            fg=t["fg_text"],
            insertwidth=0,
            cursor="arrow",
            padx=6,
            pady=4,
            bd=0,
            relief="flat",
            exportselection=False,
            state="disabled",
            yscrollcommand=files_scroll_y.set,
            xscrollcommand=files_scroll_x.set,
        )
        self.txt_opened_files.pack(side="left", fill="both", expand=True)
        files_scroll_y.config(command=self.txt_opened_files.yview)
        files_scroll_x.config(command=self.txt_opened_files.xview)

        self.txt_opened_files.tag_configure("file_active", font=("Segoe UI", u_sz, "bold"), foreground=t["misora_pink"], background=t["highlight_bg"])
        self.txt_opened_files.tag_configure("file_dirty", font=("Segoe UI", u_sz, "bold"), foreground=t["accent_yellow"])
        self.txt_opened_files.tag_configure("file_normal", font=("Segoe UI", u_sz), foreground=t["fg_text"])
        self.txt_opened_files.tag_configure("file_dim", font=("Segoe UI", max(8, u_sz - 1)), foreground=t["fg_muted"])
        self.txt_opened_files.tag_configure("file_close", font=("Consolas", max(8, u_sz - 1), "bold"), foreground=t["misora_pink"])

        self.txt_opened_files.bind("<Button-1>", self._on_opened_files_click)
        for _seq in ("<B1-Motion>", "<Shift-Button-1>", "<Shift-B1-Motion>", "<Double-Button-1>", "<Triple-Button-1>"):
            self.txt_opened_files.bind(_seq, lambda _e: "break")
        self.txt_opened_files.bind("<Button-3>", self._on_opened_files_right_click)
        self.txt_opened_files.bind("<Up>", lambda _e: self._on_opened_files_step(-1))
        self.txt_opened_files.bind("<Down>", lambda _e: self._on_opened_files_step(1))
        self.txt_opened_files.bind("<Home>", lambda _e: self._on_opened_files_step(-10**9))
        self.txt_opened_files.bind("<End>", lambda _e: self._on_opened_files_step(10**9))
        self.txt_opened_files.bind("<Return>", self._on_opened_files_activate)
        self.txt_opened_files.bind("<KP_Enter>", self._on_opened_files_activate)

        # Show initial dock tab
        self._switch_dock_tab(self._left_dock_tab)

        # CENTER PANEL: Dual-View Editor (Vertical Splitter)
        right_frame = self._tag_role(tk.Frame(self.h_paned, bg=t["bg_panel"]), "panel")
        self.right_frame = right_frame
        self.h_paned.add(right_frame, minsize=420, stretch="always")

        self.left_rail = self._tag_role(tk.Frame(right_frame, bg=t["bg_panel"], width=28), "panel")
        self.left_rail.pack_propagate(False)
        self.btn_reopen_left = ttk.Button(self.left_rail, text="›", style="Small.TButton", width=2, command=self._toggle_dock_collapse)
        self.btn_rail_search = ttk.Button(
            self.left_rail, text="⌕", style="Small.TButton", width=2,
            command=lambda: (self._switch_dock_tab("search"), self._set_left_panel_visible(True)),
        )
        self.btn_rail_search.pack(fill="x", pady=1)
        self.btn_rail_files = ttk.Button(
            self.left_rail, text="▣", style="Small.TButton", width=2,
            command=lambda: (self._switch_dock_tab("files"), self._set_left_panel_visible(True)),
        )
        self.btn_rail_files.pack(fill="x", pady=1)
        _legacy_create_tooltip(self.btn_reopen_left, "Show Files / Search Panel")
        _legacy_create_tooltip(self.btn_rail_search, "Search Results")
        _legacy_create_tooltip(self.btn_rail_files, "Opened Files")

        self.v_paned = self._tag_role(
            tk.PanedWindow(
                right_frame,
                orient=tk.VERTICAL,
                bg=t["border"],
                sashwidth=6,
                sashrelief="flat",
                opaqueresize=True
            ),
            "sash"
        )
        self.right_rail = self._tag_role(tk.Frame(right_frame, bg=t["bg_panel"], width=36), "panel")
        self.right_rail.pack_propagate(False)
        self.btn_rail_mtl = ttk.Button(self.right_rail, text="MTL", style="Small.TButton", width=3, command=lambda: (collapse_left_panel_if_narrow(self), self._toggle_side_drawer("mtl")))
        self.btn_rail_mtl.pack(fill="x", pady=(2, 4))
        self.btn_rail_ai = ttk.Button(self.right_rail, text="AI", style="Small.TButton", width=2, command=lambda: (collapse_left_panel_if_narrow(self), self._toggle_side_drawer("ai_prompt")))
        self.btn_rail_ai.pack(fill="x", pady=1)
        self.btn_rail_glossary = ttk.Button(self.right_rail, text="文", style="Small.TButton", width=2, command=lambda: (collapse_left_panel_if_narrow(self), self._toggle_side_drawer("glossary")))
        self.btn_rail_glossary.pack(fill="x", pady=1)
        self.btn_rail_options = ttk.Button(self.right_rail, text="⚙", style="Small.TButton", width=2, command=lambda: (collapse_left_panel_if_narrow(self), self._open_options_dialog("appearance")))
        self.btn_rail_options.pack(fill="x", pady=1)
        _legacy_create_tooltip(self.btn_rail_mtl, "MTL Drawer — Toggle machine translation (Ctrl+T)")
        _legacy_create_tooltip(self.btn_rail_ai, "AI Prompt Drawer — Toggle the AI prompt panel")
        _legacy_create_tooltip(self.btn_rail_glossary, "NGUI Glossary — Toggle the tag reference (F1)")
        _legacy_create_tooltip(self.btn_rail_options, "Options & Settings — Appearance & Customize (Ctrl+,)", delay_ms=350)
        self.v_paned.pack(side="left", fill="both", expand=True)
        sync_right_rail_visibility(self)

        # TOP VIEW: Game Display View (Page-by-Page OR Continuous Dialog Stream)
        top_view = self._tag_role(tk.Frame(self.v_paned, bg=t["bg_panel"]), "panel")
        self.top_view = top_view
        self.v_paned.add(top_view, minsize=140, height=400, stretch="always")

        # Row 1: segmented mode, fixed-centre navigation, advisory metric pill.
        gd_header = self._tag_role(tk.Frame(top_view, bg=t["bg_panel"]), "panel")
        gd_header.pack(fill="x", padx=6, pady=(4, 3))
        gd_header.grid_columnconfigure(0, weight=1, uniform="hdr_side")
        gd_header.grid_columnconfigure(1, weight=0)
        gd_header.grid_columnconfigure(2, weight=1, uniform="hdr_side")
        header_left = self._tag_role(tk.Frame(gd_header, bg=t["bg_panel"]), "panel")
        header_left.grid(row=0, column=0, sticky="nsw")
        header_center = self._tag_role(tk.Frame(gd_header, bg=t["bg_panel"]), "panel")
        header_center.grid(row=0, column=1, sticky="ns")
        header_right = self._tag_role(tk.Frame(gd_header, bg=t["bg_panel"]), "panel")
        header_right.grid(row=0, column=2, sticky="nse")
        self.gd_header = gd_header
        self.header_left = header_left
        self.header_center = header_center
        self.header_right = header_right

        self._pa01_dividers = []
        self._pa01_vsep_px = tk.PhotoImage(master=self, width=1, height=1)
        dark_p = self._is_dark_color(t["bg_panel"])
        btn_bg = self._shift_hex(t["bg_panel"], 10 if dark_p else -8)
        btn_hover = self._shift_hex(t["bg_panel"], 22 if dark_p else -16)
        btn_fg = _legacy_best_contrast_fg(btn_bg, t["fg_text"], "#ffffff")
        box_pal = get_pa01_box_cluster_palette(t, self._is_light_theme())

        def _add_vsep(parent: tk.Misc, *, is_box: bool = False) -> tk.Label:
            sep = tk.Label(
                parent,
                text="",
                image=self._pa01_vsep_px,
                width=1,
                bg=box_pal["cluster_border"] if is_box else t["border"],
                bd=0,
                highlightthickness=0,
                padx=0,
                pady=0,
            )
            sep._pa01_is_box_sep = is_box
            sep.pack(side="left", fill="y", padx=0, pady=0)
            self._pa01_dividers.append(sep)
            return sep

        ico_lock_open = load_pa01_icon(self, "lock_open", bg_hex=t["bg_panel"], size=(18, 18))
        self.btn_lock_box = tk.Button(
            header_left, text="🔓", image=ico_lock_open,
            compound="none" if ico_lock_open is not None else "left",
            font=("Segoe UI", max(9, u_sz - 1)),
            bg=t["bg_panel"], fg=_legacy_best_contrast_fg(t["bg_panel"], t["fg_text"], "#ffffff"),
            activebackground=t["highlight_bg"], bd=0, relief="flat", highlightthickness=0,
            cursor="hand2", command=self.on_toggle_lock_current_box, padx=3, pady=5,
        )
        self.btn_lock_box._pa01_pady = 5
        self.btn_lock_box._pa01_icon_ref = ico_lock_open
        self.btn_lock_box.pack(side="left", fill="y", padx=(0, 4))
        _legacy_create_tooltip(self.btn_lock_box, "Translation Lock (Ctrl+L) — Protect active dialogue box from batch/paste/replace")
        # Compatibility/state label retained for host methods; deliberately not rendered.
        self.lbl_gd_title = self._tag_role(
            tk.Label(gd_header, text="Dialogue", font=("Segoe UI", u_sz, "bold"), bg=t["bg_panel"], fg=t["misora_pink"]),
            "label_accent",
        )

        self.view_group = self._tag_role(
            tk.Frame(header_left, bg=t["bg_editor"], bd=1, relief="solid", highlightthickness=0),
            "ribbon",
        )
        self.view_group.pack(side="left", fill="y", padx=(0, 4))
        self.ico_all_script = load_pa01_icon(self, "mode_dialogue", bg_hex=t["bg_editor"], size=(18, 18))
        self.cb_cont = self._tag_role(
            tk.Checkbutton(
                self.view_group, text="Dialogue", image=self.ico_all_script,
                compound="left" if self.ico_all_script is not None else "none",
                variable=self.var_continuous_view, onvalue=True, offvalue=False,
                command=self._on_toggle_continuous_view, indicatoron=False,
                font=("Segoe UI", 9, "bold"),
                selectcolor=t["bg_editor"], bg=t["bg_editor"], fg=t["fg_text"],
                activebackground=t["bg_editor"], activeforeground=t["fg_text"], disabledforeground=t["fg_text"],
                relief="flat", bd=0, highlightthickness=0, padx=6, pady=5, cursor="hand2",
            ),
            "check_ribbon",
        )
        self.cb_cont._pa01_pady = 5
        self.cb_cont.pack(side="left", fill="y")
        self.cb_dialogue_mode = self.cb_cont
        self.var_continuous_view.trace_add(
            "write",
            lambda *_: (sync_pa01_view_segments(self), sync_select_box_placement(self)),
        )
        sync_pa01_view_segments(self)
        _legacy_create_tooltip(self.cb_cont, "All Script — Switch between Dialogue and All Script views")

        self.ico_preview = load_pa01_icon(self, "preview_off", bg_hex=t["bg_panel"], size=(18, 18))
        self.cb_compiled = self._tag_role(
            tk.Checkbutton(
                header_left, text="Preview", image=self.ico_preview,
                compound="left" if self.ico_preview is not None else "none",
                variable=self.var_preview_compiled, command=self._on_toggle_preview_compiled,
                indicatoron=False, font=("Segoe UI", 9, "bold"),
                bg=t["bg_panel"], fg=t["fg_text"], selectcolor=t["bg_panel"],
                activebackground=t["highlight_bg"], activeforeground=t["fg_text"],
                disabledforeground=t["fg_muted"], bd=0, relief="flat", highlightthickness=0,
                padx=6, pady=5, cursor="hand2",
            ),
            "check_panel",
        )
        self.cb_compiled._pa01_pady = 5
        self.cb_compiled.pack(side="left", fill="y", padx=(2, 0))
        self.var_preview_compiled.trace_add("write", lambda *_: sync_pa01_preview_button(self))
        sync_pa01_preview_button(self)
        _legacy_create_tooltip(self.cb_compiled, "Preview (Off) — Click for bottom-anchored Split Preview")

        self.btn_dual_view = tk.Button(
            header_left,
            text="◫ Dual",
            font=("Segoe UI", 9, "bold"),
            bg=t["bg_panel"],
            fg=t["fg_text"],
            activebackground=t["highlight_bg"],
            activeforeground=t["fg_text"],
            bd=0,
            relief="flat",
            highlightthickness=0,
            padx=6,
            pady=5,
            cursor="hand2",
            command=lambda: getattr(self, "_dual_view_controller", None) and self._dual_view_controller.toggle(),
        )
        self.btn_dual_view.pack(side="left", fill="y", padx=(2, 0))
        self.btn_dual_view._pa01_pady = 5
        _legacy_create_tooltip(
            self.btn_dual_view,
            "Dual View — Compare original source and translated Dialogue Box side by side",
            delay_ms=350,
        )

        self.nav_capsule = self._tag_role(
            tk.Frame(header_center, bg=t["bg_editor"], bd=1, relief="solid", highlightthickness=0),
            "ribbon",
        )
        self.nav_capsule.pack(side="left", fill="y")
        from ui.pa01_layout import NavigationButton
        self.ico_prev = load_pa01_icon(self, "nav_prev", bg_hex=btn_bg, size=(18, 18))
        self.btn_prev = self._tag_role(
            NavigationButton(
                self.nav_capsule, text="Prev", image=self.ico_prev,
                compound="left" if self.ico_prev is not None else "none",
                font=("Segoe UI", 9, "bold"),
                bg=btn_bg, fg=btn_fg, activebackground=btn_hover, activeforeground=btn_fg,
                disabledforeground=t["fg_muted"], bd=0, relief="flat", highlightthickness=0,
                padx=6, pady=5, cursor="hand2", command=self.on_prev_box,
            ),
            "ribbon_btn",
        )
        self.btn_prev._pa01_wide_label = "Prev"
        self.btn_prev._pa01_compact_label = "◀"
        self.btn_prev._pa01_wide_padx = 6
        self.btn_prev._pa01_pady = 5
        self.btn_prev.pack(side="left", fill="y")
        _add_vsep(self.nav_capsule)
        self.lbl_box_counter = self._tag_role(
            tk.Label(
                self.nav_capsule, text="Box 0 / 0", width=11, anchor="center",
                font=("Segoe UI", 9, "bold"),
                bg=t["bg_editor"], fg=t["fg_text"], padx=4, pady=5,
            ),
            "label_ribbon",
        )
        self.lbl_box_counter.pack(side="left", fill="y")
        _legacy_create_tooltip(self.lbl_box_counter, "Current dialogue box and total count")
        _add_vsep(self.nav_capsule)
        self.ico_next = load_pa01_icon(self, "nav_next", bg_hex=btn_bg, size=(18, 18))
        self.btn_next = self._tag_role(
            NavigationButton(
                self.nav_capsule, text="Next", image=self.ico_next,
                compound="right" if self.ico_next is not None else "none",
                font=("Segoe UI", 9, "bold"),
                bg=btn_bg, fg=btn_fg, activebackground=btn_hover, activeforeground=btn_fg,
                disabledforeground=t["fg_muted"], bd=0, relief="flat", highlightthickness=0,
                padx=6, pady=5, cursor="hand2", command=self.on_next_box,
            ),
            "ribbon_btn",
        )
        self.btn_next._pa01_wide_label = "Next"
        self.btn_next._pa01_compact_label = "▶"
        self.btn_next._pa01_compound = "right"
        self.btn_next._pa01_wide_padx = 6
        self.btn_next._pa01_pady = 5
        self.btn_next.pack(side="left", fill="y")
        sync_pa01_nav_capsule(self, 0, 0, False)
        _legacy_create_tooltip(self.btn_prev, "Previous Dialogue Box (Alt+Left / Alt+Up)")
        _legacy_create_tooltip(self.btn_next, "Next Dialogue Box (Alt+Right / Alt+Down)")

        self.lbl_char_overflow = tk.Label(
            header_right, text=f"0/{_legacy_dialogue_max_digits}d · 1/{_legacy_dialogue_max_lines}L",
            font=("Segoe UI", 9), bg=t["bg_panel"], fg=t["fg_muted"],
            padx=6, pady=4, relief="solid", bd=1, highlightthickness=0,
        )
        self.lbl_char_overflow.pack(side="right", padx=(4, 2))
        _legacy_create_tooltip(
            self.lbl_char_overflow,
            "Dialogue estimate · wrap stays at 54d with optional 59d tolerance.",
        )

        # Compatibility references retained but intentionally omitted from PA-01 UI surfaces.
        self.ico_ai = self.get_icon("ai", (16, 16))
        self.btn_ai_prompt = ttk.Button(gd_header, text="AI Prompt", image=self.ico_ai, command=self.on_copy_ai_prompt)
        _legacy_create_tooltip(self.btn_ai_prompt, "Copy AI Translation Prompt (Ctrl+Shift+T)")
        self.ico_mtl = self.get_icon("language-translation-icon", (20, 20), dpi_aware=True)
        self.btn_translate = ttk.Button(gd_header, text="MTL", image=self.ico_mtl, command=self.on_open_translator_assistant)
        _legacy_create_tooltip(self.btn_translate, "Open Machine Translation Drawer (Ctrl+T)")

        self.var_dialogue_box_sel = tk.BooleanVar(master=self, value=False)

        # Row 2: Speaker Controls (Left) + Edit Group Toolbar (Right) (U09, U10, U12, 4.2)
        self.speaker_view_row = self._tag_role(tk.Frame(top_view, bg=t["bg_panel"]), "panel")
        self.speaker_view_row.pack(fill="x", padx=6, pady=(2, 4))

        self._tag_role(
            tk.Label(self.speaker_view_row, text="Actor:", bg=t["bg_panel"], fg=t["fg_muted"]),
            "label_muted"
        ).pack(side="left", padx=(0, 4))

        self.speaker_var = tk.StringVar(master=self)
        def _on_speaker_var_preview_sync(*_args) -> None:
            from ui.live_preview import is_active, schedule
            if is_active(self) and callable(getattr(self, "_widget_owner_matches", None)) and self._widget_owner_matches("speaker"):
                schedule(self)
        self.speaker_var.trace_add("write", _on_speaker_var_preview_sync)
        self.entry_speaker = self._tag_role(
            tk.Entry(
                self.speaker_view_row,
                textvariable=self.speaker_var,
                font=(d_fam, max(9, d_sz - 1), "bold"),
                bg=t["bg_editor"],
                fg=t["fg_text"],
                insertbackground=t["misora_pink"],
                selectbackground=t["highlight_bg"],
                selectforeground=t["misora_pink"],
                exportselection=False,
                bd=1,
                relief="solid",
                width=13
            ),
            "entry_speaker"
        )
        self.entry_speaker.pack(side="left")
        _legacy_create_tooltip(self.entry_speaker, "Edit the speaker or choose a name from suggestions")
        self.entry_speaker.bind("<FocusIn>", lambda e: self._on_speaker_focus_in())
        self.entry_speaker.bind("<Button-1>", lambda e: self.after_idle(self._on_speaker_entry_clicked))
        self.entry_speaker.bind("<KeyRelease>", self._on_speaker_key_release)
        self.entry_speaker.bind("<Down>", self._on_speaker_nav_down)
        self.entry_speaker.bind("<Up>", self._on_speaker_nav_up)
        self.entry_speaker.bind("<Return>", self._on_speaker_enter)
        self.entry_speaker.bind("<KP_Enter>", self._on_speaker_enter)
        self.entry_speaker.bind("<Escape>", self._on_speaker_escape)
        self.entry_speaker.bind("<FocusOut>", self._on_speaker_focus_out)
        self.entry_speaker.bind("<<Cut>>", lambda e: self.after_idle(self._on_speaker_virtual_edit))
        self.entry_speaker.bind("<<Paste>>", lambda e: self.after_idle(self._on_speaker_virtual_edit))

        self.btn_speaker_dropdown = ttk.Button(
            self.speaker_view_row,
            text="▼",
            style="Small.TButton",
            width=2,
            command=self._on_speaker_dropdown_clicked,
        )
        self.btn_speaker_dropdown.pack(side="left", padx=(2, 2))
        _legacy_create_tooltip(self.btn_speaker_dropdown, "Jump to Speaker Box (click again to cycle next)")

        self.ico_pin = self.get_icon("pin", (16, 16), dpi_aware=True)
        self.btn_pin_speaker = tk.Button(
            self.speaker_view_row,
            text="📌",
            image=self.ico_pin,
            compound="none" if self.ico_pin is not None else "left",
            fg=t["fg_text"],
            bg=t["bg_panel"],
            activebackground=t["highlight_bg"],
            activeforeground=t["fg_text"],
            bd=0,
            relief="flat",
            highlightthickness=0,
            cursor="hand2",
            command=self._on_toggle_pin_speaker,
        )
        self.btn_pin_speaker._pa01_icon_ref = self.ico_pin
        self.btn_pin_speaker.pack(side="left", padx=(1, 4))
        _legacy_create_tooltip(self.btn_pin_speaker, "Pin Speaker — Use the pin for navigation and Ctrl+N. Insert keeps the active speaker")

        self.lbl_voice_cue = self._tag_role(
            tk.Label(self.speaker_view_row, text="", anchor="w", bg=t["bg_panel"], fg=t["accent_blue"], font=("Segoe UI", max(8, u_sz - 1))),
            "label_voice",
        )
        self.lbl_voice_cue._pa01_uses_vector_icon = True
        self.lbl_voice_cue.pack(side="left", padx=(2, 4))
        _legacy_create_tooltip(self.lbl_voice_cue, "Voice Cue — Full command is shown here when a dialogue box has a cue")
        # Compatibility reference; segment count is now rendered in the voice-cue badge.
        self.lbl_segs_badge = self._tag_role(
            tk.Label(self.speaker_view_row, text="", bg=t["bg_panel"], fg=t["misora_pink"], font=("Segoe UI", max(7, u_sz - 2), "bold")),
            "label_accent",
        )
        # Conditional Row 2 indicator & delete action (packed ONLY when active box is artificial/inserted).
        ins_badge_bg = "#ede4fa" if wcag_relative_luminance(t["bg_panel"]) >= 0.179 else "#3b2c4f"
        ins_badge_fg = best_contrast_fg(ins_badge_bg, "#4b2380", "#f0e6ff")
        self.lbl_inserted_badge = self._tag_role(
            tk.Label(
                self.speaker_view_row,
                text="[Inserted]",
                bg=ins_badge_bg,
                fg=ins_badge_fg,
                font=("Segoe UI", max(7, u_sz - 2), "bold"),
                padx=5,
                pady=1,
                relief="solid",
                bd=1,
                highlightthickness=0,
            ),
            "label_accent",
        )
        _legacy_create_tooltip(
            self.lbl_inserted_badge,
            "Inserted continuation box — can be safely deleted (original story boxes remain protected)",
        )
        del_bg = "#ffd6dc" if wcag_relative_luminance(t["bg_panel"]) >= 0.179 else "#4a1c24"
        del_fg = best_contrast_fg(del_bg, "#9b111e", "#ffccd5")
        self.btn_delete_artificial_box = self._tag_role(
            tk.Button(
                self.speaker_view_row,
                text="Delete Box",
                font=("Segoe UI", max(7, u_sz - 2), "bold"),
                bg=del_bg,
                fg=del_fg,
                activebackground=t["misora_pink"],
                activeforeground="#ffffff",
                disabledforeground=_wcag_muted_fg(t["fg_muted"], del_bg, del_fg),
                bd=1,
                relief="solid",
                highlightthickness=0,
                padx=5,
                pady=1,
                cursor="hand2",
                command=self.on_delete_artificial_box,
            ),
            "ribbon_box_btn",
        )
        _legacy_create_tooltip(
            self.btn_delete_artificial_box,
            "Delete Inserted Box — Only inserted continuation boxes can be deleted (Ctrl+Alt+Backspace)",
        )

        # Row 3 — Text | Box | History clusters, independent of the NGUI row.
        self.edit_toolbar_row = self._tag_role(tk.Frame(top_view, bg=t["bg_panel"]), "panel")
        self.edit_toolbar_row.pack(fill="x", padx=6, pady=(0, 3))
        # Row 4 — Player insertion and NGUI formatting controls.


        # Row 4: Player insertion and NGUI formatting. [Dual] remains unrendered until PA-02.
        self.ribbon_actions_row = self._tag_role(tk.Frame(top_view, bg=t["bg_panel"]), "panel")
        self.ribbon_actions_row.pack(fill="x", padx=6, pady=(0, 4))
        self.ico_player = load_pa01_icon(self, "player", bg_hex=btn_bg)
        self.btn_player = self._tag_role(
            tk.Button(
                self.ribbon_actions_row, text="Player", image=self.ico_player,
                compound="left" if self.ico_player is not None else "none",
                font=("Segoe UI", 8, "bold"),
                bg=btn_bg, fg=btn_fg, activebackground=btn_hover,
                activeforeground=btn_fg, bd=1, relief="solid", highlightthickness=0,
                padx=6, pady=2, cursor="hand2", command=self.on_insert_playername,
            ),
            "ribbon_btn",
        )
        self.btn_player._pa01_wide_label = "Player"
        self.btn_player._pa01_compact_label = "P"
        self.btn_player._pa01_wide_padx = 6
        self.btn_player._pa01_pady = 2
        self.btn_player._pa01_min_compact_px = 24
        self.btn_player.pack(side="left", fill="y", padx=(0, 4), pady=0)
        _legacy_create_tooltip(self.btn_player, "Player — Insert {playername} / legacy {0} tag (Ctrl+P)")

        self.ribbon_frame = self._tag_role(
            tk.Frame(self.ribbon_actions_row, bg=t["bg_editor"], bd=1, relief="solid", highlightthickness=0),
            "ribbon"
        )
        self.ribbon_frame.pack(side="left", fill="y", padx=(0, 4), pady=0)

        self.btn_ribbon_swatch = tk.Button(
            self.ribbon_frame,
            width=3,
            font=("Segoe UI", 8),
            bg=self._active_ngui_color,
            activebackground=self._active_ngui_color,
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=0,
            pady=0,
            cursor="hand2",
            command=self.on_open_color_picker,
        )
        self.btn_ribbon_swatch.pack(side="left", fill="y", padx=0, pady=0)
        _legacy_create_tooltip(self.btn_ribbon_swatch, "Active NGUI Color (Click to open Color Picker)")
        _add_vsep(self.ribbon_frame)

        self.ico_palette = load_pa01_icon(self, "palette", bg_hex=btn_bg)
        self.btn_color = self._tag_role(
            tk.Button(
                self.ribbon_frame,
                text="Color",
                image=self.ico_palette,
                compound="left" if self.ico_palette is not None else "none",
                font=("Segoe UI", 8, "bold"),
                bg=btn_bg,
                fg=btn_fg,
                activebackground=btn_hover,
                activeforeground=btn_fg,
                bd=0,
                relief="flat",
                highlightthickness=0,
                padx=5,
                pady=2,
                cursor="hand2",
                command=self._apply_active_ribbon_color,
            ),
            "ribbon_btn",
        )
        self.btn_color._pa01_wide_padx = 5
        self.btn_color._pa01_pady = 2
        self.btn_color._pa01_min_compact_px = 24
        self.btn_color.pack(side="left", fill="y", padx=0, pady=0)
        _legacy_create_tooltip(self.btn_color, "NGUI Color — Apply the active hex color [RRGGBB]")
        _add_vsep(self.ribbon_frame)

        self.ico_grad = load_pa01_icon(self, "grad", bg_hex=btn_bg)
        self.btn_grad = self._tag_role(
            tk.Button(
                self.ribbon_frame,
                text="Grad",
                image=self.ico_grad,
                compound="left" if self.ico_grad is not None else "none",
                font=("Segoe UI", 8, "bold"),
                bg=btn_bg,
                fg=btn_fg,
                activebackground=btn_hover,
                activeforeground=btn_fg,
                bd=0,
                relief="flat",
                highlightthickness=0,
                padx=5,
                pady=2,
                cursor="hand2",
                command=self._apply_active_ribbon_gradient,
            ),
            "ribbon_btn",
        )
        self.btn_grad._pa01_wide_padx = 5
        self.btn_grad._pa01_pady = 2
        self.btn_grad._pa01_min_compact_px = 24
        self.btn_grad.pack(side="left", fill="y", padx=0, pady=0)
        _legacy_create_tooltip(self.btn_grad, "NGUI Gradient — Apply the active vertical gradient [top-bottom]")
        _add_vsep(self.ribbon_frame)

        self.btn_clear_color = self._tag_role(
            tk.Button(
                self.ribbon_frame, text="⌫ Clear", font=("Segoe UI", 8, "bold"),
                bg=btn_bg, fg=btn_fg, activebackground=btn_hover, activeforeground=btn_fg,
                bd=0, relief="flat", highlightthickness=0, padx=5, pady=2, cursor="hand2",
                command=lambda: self.apply_ngui_wrapper("[-]", ""),
            ),
            "ribbon_btn",
        )
        self.btn_clear_color._pa01_wide_padx = 5
        self.btn_clear_color._pa01_pady = 2
        self.btn_clear_color._pa01_compact_width = 3
        self.btn_clear_color._pa01_compact_padx = 3
        self.btn_clear_color._pa01_min_compact_px = 24
        self.btn_clear_color.pack(side="left", fill="y", padx=0, pady=0)
        self.btn_clear_color._pa01_wide_label = "⌫ Clear"
        self.btn_clear_color._pa01_compact_label = "⌫"
        _legacy_create_tooltip(self.btn_clear_color, "Clear NGUI Color — Insert the default color reset tag ([-])")
        _add_vsep(self.ribbon_frame)

        self.ico_eyedropper = self.get_icon("eyedropper", (16, 16))
        self.btn_eyedropper = self._tag_role(
            tk.Button(
                self.ribbon_frame,
                text="🎨",
                image=self.ico_eyedropper,
                fg=btn_fg,
                bg=btn_bg,
                activebackground=btn_hover,
                activeforeground=btn_fg,
                bd=0,
                relief="flat",
                highlightthickness=0,
                cursor="hand2",
                command=self.on_open_color_picker,
            ),
            "ribbon_btn",
        )
        # Legacy eyedropper remains available through the active swatch; avoid a duplicate picker button.
        _legacy_create_tooltip(self.btn_eyedropper, "Open NGUI Color & Gradient Picker")

        # NGUI Formatting Buttons
        self.ico_ruby = load_pa01_icon(self, "ruby", bg_hex=btn_bg)
        self.btn_ruby = self._tag_role(
            tk.Button(
                self.ribbon_frame,
                text="Ruby",
                image=self.ico_ruby,
                compound="left" if self.ico_ruby is not None else "none",
                font=("Segoe UI", 8, "bold"),
                bg=btn_bg,
                fg=btn_fg,
                activebackground=btn_hover,
                activeforeground=btn_fg,
                bd=0,
                relief="flat",
                highlightthickness=0,
                padx=5,
                pady=2,
                cursor="hand2",
                command=self.on_insert_ruby,
            ),
            "ribbon_btn",
        )
        self.btn_ruby._pa01_wide_padx = 5
        self.btn_ruby._pa01_pady = 2
        self.btn_ruby._pa01_min_compact_px = 24
        self.btn_ruby.pack(side="left", fill="y", padx=0, pady=0)
        _legacy_create_tooltip(self.btn_ruby, "Wrap Selection with Ruby / Furigana ([rub:...]...[/rub]) (Ctrl+R)")
        _add_vsep(self.ribbon_frame)

        # Standalone [-] compatibility button parented OUTSIDE ribbon_frame and unmapped (Safeguard 1)
        self.btn_dash = self._tag_role(
            tk.Button(
                self,
                text="[-]",
                font=("Segoe UI", 8, "bold"),
                bg=btn_bg,
                fg=btn_fg,
                activebackground=btn_hover,
                activeforeground=btn_fg,
                bd=1,
                relief="raised",
                padx=2,
                pady=0,
                cursor="hand2",
                command=lambda: self.apply_ngui_wrapper("[-]", ""),
            ),
            "ribbon_btn",
        )
        _legacy_create_tooltip(self.btn_dash, "Reset Color to Default ([-])")

        self.ico_fmt_sub = load_pa01_icon(self, "fmt_sub", bg_hex=btn_bg)
        self.ico_fmt_sup = load_pa01_icon(self, "fmt_sup", bg_hex=btn_bg)
        fmt_fonts = {
            "B": ("Segoe UI", 8, "bold"),
            "I": ("Segoe UI", 8, "italic"),
            "U": ("Segoe UI", 8, "underline"),
            "S": ("Segoe UI", 8, "overstrike"),
            "Sub": ("Segoe UI", 8, "bold"),
            "Sup": ("Segoe UI", 8, "bold"),
        }
        fmt_icons = {
            "Sub": self.ico_fmt_sub,
            "Sup": self.ico_fmt_sup,
        }
        mini_style_buttons = [
            ("B", "[b]", "[/b]", "Bold Text ([b]...[/b]) (Ctrl+B)"),
            ("I", "[i]", "[/i]", "Italic Text ([i]...[/i]) (Ctrl+I)"),
            ("U", "[u]", "[/u]", "Underline Text ([u]...[/u]) (Ctrl+U)"),
            ("S", "[s]", "[/s]", "Strikethrough Text ([s]...[/s])"),
            ("Sub", "[sub]", "[/sub]", "Subscript Text ([sub]...[/sub])"),
            ("Sup", "[sup]", "[/sup]", "Superscript Text ([sup]...[/sup])"),
        ]
        self.btn_format_buttons = {}
        for lbl, o_tag, c_tag, tip_txt in mini_style_buttons:
            fmt_ico = fmt_icons.get(lbl)
            w_val = 0 if fmt_ico is not None else 3
            px_val = 4 if fmt_ico is not None else 2
            b_mini = self._tag_role(
                tk.Button(
                    self.ribbon_frame,
                    text=lbl,
                    image=fmt_ico,
                    compound="left" if fmt_ico is not None else "none",
                    font=fmt_fonts[lbl],
                    bg=btn_bg,
                    fg=btn_fg,
                    activebackground=btn_hover,
                    activeforeground=btn_fg,
                    bd=0,
                    relief="flat",
                    highlightthickness=0,
                    width=w_val,
                    padx=px_val,
                    pady=2,
                    cursor="hand2",
                    command=lambda ot=o_tag, ct=c_tag: self.apply_ngui_wrapper(ot, ct),
                ),
                "ribbon_btn",
            )
            b_mini.pack(side="left", fill="y", padx=0, pady=0)
            b_mini._pa01_wide_label = lbl
            b_mini._pa01_compact_label = {"Sub": "Sb", "Sup": "Sp"}.get(lbl, lbl[:1])
            b_mini._pa01_wide_padx = px_val
            b_mini._pa01_pady = 2
            if fmt_ico is None:
                b_mini._pa01_compact_width = 3
                b_mini._pa01_compact_padx = 3
            b_mini._pa01_min_compact_px = 24
            _legacy_create_tooltip(b_mini, tip_txt)
            self.btn_format_buttons[lbl] = b_mini
            _add_vsep(self.ribbon_frame)

        self.btn_size = self._tag_role(
            tk.Button(
                self.ribbon_frame,
                text="Size ▾",
                font=("Segoe UI", 8, "bold"),
                bg=btn_bg,
                fg=btn_fg,
                activebackground=btn_hover,
                activeforeground=btn_fg,
                bd=0,
                relief="flat",
                highlightthickness=0,
                padx=5,
                pady=2,
                cursor="hand2",
                command=self._on_size_dropdown_clicked,
            ),
            "ribbon_btn"
        )
        self.btn_size._pa01_wide_padx = 5
        self.btn_size._pa01_pady = 2
        self.btn_size._pa01_compact_width = 3
        self.btn_size._pa01_compact_padx = 3
        self.btn_size._pa01_min_compact_px = 24
        self.btn_size.pack(side="left", fill="y", padx=0, pady=0)
        self.btn_color._pa01_wide_label = "Color"
        self.btn_color._pa01_compact_label = "C"
        self.btn_grad._pa01_wide_label = "Grad"
        self.btn_grad._pa01_compact_label = "G"
        self.btn_ruby._pa01_wide_label = "Ruby"
        self.btn_ruby._pa01_compact_label = "R"
        self.btn_size._pa01_wide_label = "Size ▾"
        self.btn_size._pa01_compact_label = "Sz"
        _legacy_create_tooltip(self.btn_size, "Inspect native size in Dialogue or insert an inline size tag (Legacy)")

        # Edit Group Toolbar (Row 3: Text | Box | History)
        self.actions_bar = self._tag_role(tk.Frame(self.edit_toolbar_row, bg=t["bg_panel"]), "actions_toolbar")
        self.actions_bar.pack(side="left", fill="x", expand=True)
        self.text_actions_cluster = self._tag_role(
            tk.Frame(self.actions_bar, bg=t["bg_editor"], bd=1, relief="solid", highlightthickness=0), "ribbon")
        self.text_actions_cluster.pack(side="left", fill="y", padx=(0, 4))
        self.box_actions_cluster = self._tag_role(
            tk.Frame(
                self.actions_bar,
                bg=box_pal["cluster_bg"],
                bd=1,
                relief="solid",
                highlightthickness=0,
            ),
            "box_cluster",
        )
        self.box_actions_cluster.pack(side="left", fill="y", padx=(0, 4))
        self.history_actions_cluster = self._tag_role(
            tk.Frame(self.actions_bar, bg=t["bg_editor"], bd=1, relief="solid", highlightthickness=0), "ribbon")
        self.history_actions_cluster.pack(side="left", fill="y", padx=(0, 0))

        # Unmapped compatibility buttons preserved for legacy callers/seams.
        self.ico_sel_box = self.get_icon("box", (14, 14))
        self.ico_box_select_all = self.get_icon("BoxSelectAll", (20, 20), dpi_aware=True)
        self.btn_select_all_boxes = ttk.Button(
            self, text="All",
            image=self.ico_box_select_all if self.ico_box_select_all else "",
            compound="none" if self.ico_box_select_all else "left",
            style="Small.TButton", width=3 if self.ico_box_select_all else 4,
            command=self._on_select_all_boxes,
        )
        self.ico_box_select_none = self.get_icon("BoxSelectNone", (20, 20), dpi_aware=True)
        self.btn_deselect_all_boxes = ttk.Button(
            self, text="None",
            image=self.ico_box_select_none if self.ico_box_select_none else "",
            compound="none" if self.ico_box_select_none else "left",
            style="Small.TButton", width=3 if self.ico_box_select_none else 5,
            command=self._on_deselect_all_boxes,
        )
        _legacy_create_tooltip(self.btn_select_all_boxes, "Select All Boxes — Select all boxes including Meta (Box 0)")
        _legacy_create_tooltip(self.btn_deselect_all_boxes, "Deselect All Boxes — Clear multi-box selection")

        # Text Actions Group (Select All, Cut, Copy, Paste)
        self.ico_sel_story = load_pa01_icon(self, "text_select_all", bg_hex=btn_bg)
        self.btn_sel_story = self._tag_role(
            tk.Button(
                self.text_actions_cluster, text="Select All", image=self.ico_sel_story,
                compound="left" if self.ico_sel_story is not None else "none",
                font=("Segoe UI", 8, "bold"), fg=btn_fg, bg=btn_bg,
                activebackground=btn_hover, activeforeground=btn_fg,
                bd=0, relief="flat", highlightthickness=0, padx=3, pady=4, cursor="hand2",
                command=lambda: select_active_editor_text(self),
            ),
            "ribbon_btn"
        )
        self.btn_sel_story._pa01_wide_padx = 3
        self.btn_sel_story._pa01_pady = 4
        self.btn_sel_story.pack(side="left", fill="y", padx=0, pady=0)
        self.btn_sel_story._pa01_wide_label = "Select All"
        self.btn_sel_story._pa01_compact_label = "A"
        _legacy_create_tooltip(self.btn_sel_story, "Select All — Select text in the active editor (Ctrl+A)")
        _add_vsep(self.text_actions_cluster)

        self.ico_cut = load_pa01_icon(self, "text_cut", bg_hex=btn_bg)
        self.btn_cut = self._tag_role(
            tk.Button(
                self.text_actions_cluster, text="Cut", image=self.ico_cut,
                compound="left" if self.ico_cut is not None else "none",
                font=("Segoe UI", 8, "bold"), fg=btn_fg, bg=btn_bg,
                activebackground=btn_hover, activeforeground=btn_fg,
                bd=0, relief="flat", highlightthickness=0, padx=3, pady=4, cursor="hand2",
                command=self.on_text_cut,
            ),
            "ribbon_btn"
        )
        self.btn_cut._pa01_wide_padx = 3
        self.btn_cut._pa01_pady = 4
        self.btn_cut.pack(side="left", fill="y", padx=0, pady=0)
        self.btn_cut._pa01_wide_label = "Cut"
        self.btn_cut._pa01_compact_label = "✂"
        _legacy_create_tooltip(self.btn_cut, "Cut Text (Ctrl+X)")
        _add_vsep(self.text_actions_cluster)

        self.ico_copy = load_pa01_icon(self, "text_copy", bg_hex=btn_bg)
        self.btn_copy = self._tag_role(
            tk.Button(
                self.text_actions_cluster, text="Copy", image=self.ico_copy,
                compound="left" if self.ico_copy is not None else "none",
                font=("Segoe UI", 8, "bold"), fg=btn_fg, bg=btn_bg,
                activebackground=btn_hover, activeforeground=btn_fg,
                bd=0, relief="flat", highlightthickness=0, padx=3, pady=4, cursor="hand2",
                command=self.on_text_copy,
            ),
            "ribbon_btn"
        )
        self.btn_copy._pa01_wide_padx = 3
        self.btn_copy._pa01_pady = 4
        self.btn_copy.pack(side="left", fill="y", padx=0, pady=0)
        self.btn_copy._pa01_wide_label = "Copy"
        self.btn_copy._pa01_compact_label = "C"
        _legacy_create_tooltip(self.btn_copy, "Copy Text (Ctrl+C)")
        _add_vsep(self.text_actions_cluster)

        self.ico_paste = load_pa01_icon(self, "text_paste", bg_hex=btn_bg)
        self.btn_paste = self._tag_role(
            tk.Button(
                self.text_actions_cluster, text="Paste", image=self.ico_paste,
                compound="left" if self.ico_paste is not None else "none",
                font=("Segoe UI", 8, "bold"), fg=btn_fg, bg=btn_bg,
                activebackground=btn_hover, activeforeground=btn_fg,
                bd=0, relief="flat", highlightthickness=0, padx=3, pady=4, cursor="hand2",
                command=self.on_text_paste,
            ),
            "ribbon_btn"
        )
        self.btn_paste._pa01_wide_padx = 3
        self.btn_paste._pa01_pady = 4
        self.btn_paste.pack(side="left", fill="y", padx=0, pady=0)
        self.btn_paste._pa01_wide_label = "Paste"
        self.btn_paste._pa01_compact_label = "V"
        _legacy_create_tooltip(self.btn_paste, "Paste Text (Ctrl+V)")

        # Box Actions Group (3-Mode Select Toggle | Cut | Copy | Insert | Replace)
        box_btn_fg = box_pal["btn_fg"]
        box_btn_bg = box_pal["btn_bg"]
        box_btn_hover = box_pal["btn_hover"]

        self.ico_box_sel_none = load_pa01_icon(self, "box_sel_none", bg_hex=box_btn_bg)
        self.btn_box_select_toggle = self._tag_role(
            tk.Button(
                self.box_actions_cluster, text="Select", image=self.ico_box_sel_none,
                compound="left" if self.ico_box_sel_none is not None else "none",
                font=("Segoe UI", 8, "bold"), fg=box_btn_fg, bg=box_btn_bg,
                activebackground=box_btn_hover, activeforeground=box_btn_fg,
                bd=0, relief="flat", highlightthickness=0, padx=3, pady=4, cursor="hand2",
                command=lambda: toggle_pa01_box_selection(self),
            ),
            "ribbon_box_btn",
        )
        self.btn_box_select_toggle._pa01_wide_label = "Select"
        self.btn_box_select_toggle._pa01_compact_label = "S"
        self.btn_box_select_toggle._pa01_wide_padx = 3
        self.btn_box_select_toggle._pa01_pady = 4
        self.btn_box_select_toggle.pack(side="left", fill="y", padx=0, pady=0)
        _legacy_create_tooltip(self.btn_box_select_toggle, "Select All Dialogue Boxes — 0 selected")
        sync_pa01_box_select_toggle(self)
        _add_vsep(self.box_actions_cluster, is_box=True)

        self.ico_box_cut = load_pa01_icon(self, "box_cut", bg_hex=box_btn_bg)
        self.btn_box_cut = self._tag_role(
            tk.Button(
                self.box_actions_cluster, text="Cut", image=self.ico_box_cut,
                compound="left" if self.ico_box_cut is not None else "none",
                font=("Segoe UI", 8, "bold"), fg=box_btn_fg, bg=box_btn_bg,
                activebackground=box_btn_hover, activeforeground=box_btn_fg,
                bd=0, relief="flat", highlightthickness=0, padx=3, pady=4, cursor="hand2",
                command=self.on_box_cut,
            ),
            "ribbon_box_btn"
        )
        self.btn_box_cut._pa01_wide_padx = 3
        self.btn_box_cut._pa01_pady = 4
        self.btn_box_cut.pack(side="left", fill="y", padx=0, pady=0)
        self.btn_box_cut._pa01_wide_label = "Cut"
        self.btn_box_cut._pa01_compact_label = "✂"
        _legacy_create_tooltip(self.btn_box_cut, "Cut Dialogue Box(es) — Cut selected boxes or the current dialogue box (Ctrl+Alt+X)")
        _add_vsep(self.box_actions_cluster, is_box=True)

        self.ico_box_copy = load_pa01_icon(self, "box_copy", bg_hex=box_btn_bg)
        self.btn_box_copy = self._tag_role(
            tk.Button(
                self.box_actions_cluster, text="Copy", image=self.ico_box_copy,
                compound="left" if self.ico_box_copy is not None else "none",
                font=("Segoe UI", 8, "bold"), fg=box_btn_fg, bg=box_btn_bg,
                activebackground=box_btn_hover, activeforeground=box_btn_fg,
                bd=0, relief="flat", highlightthickness=0, padx=3, pady=4, cursor="hand2",
                command=self.on_box_copy,
            ),
            "ribbon_box_btn"
        )
        self.btn_box_copy._pa01_wide_padx = 3
        self.btn_box_copy._pa01_pady = 4
        self.btn_box_copy.pack(side="left", fill="y", padx=0, pady=0)
        self.btn_box_copy._pa01_wide_label = "Copy"
        self.btn_box_copy._pa01_compact_label = "C"
        _legacy_create_tooltip(self.btn_box_copy, "Copy Dialogue Box(es) — Copy the selection or active box as CSIF (Ctrl+Alt+C)")
        _add_vsep(self.box_actions_cluster, is_box=True)

        self.ico_box_insert = load_pa01_icon(self, "box_insert", bg_hex=box_btn_bg)
        self.btn_box_insert = self._tag_role(
            tk.Button(
                self.box_actions_cluster, text="Insert", image=self.ico_box_insert,
                compound="left" if self.ico_box_insert is not None else "none",
                font=("Segoe UI", 8, "bold"), fg=box_btn_fg, bg=box_btn_bg,
                activebackground=box_btn_hover, activeforeground=box_btn_fg,
                disabledforeground=_wcag_muted_fg(t["fg_muted"], box_btn_bg, box_btn_fg),
                bd=0, relief="flat", highlightthickness=0, padx=3, pady=4, cursor="arrow",
                state="disabled", command=self.on_insert_continuation_box,
            ),
            "ribbon_box_btn"
        )
        self.btn_box_insert._pa01_wide_padx = 3
        self.btn_box_insert._pa01_pady = 4
        self.btn_box_insert.pack(side="left", fill="y", padx=0, pady=0)
        self.btn_box_insert._pa01_wide_label = "Insert"
        self.btn_box_insert._pa01_compact_label = "+"
        _legacy_create_tooltip(self.btn_box_insert, INITIAL_INSERT_TIP)
        _add_vsep(self.box_actions_cluster, is_box=True)

        self.ico_box_replace = load_pa01_icon(self, "box_replace", bg_hex=box_btn_bg)
        self.btn_box_replace = self._tag_role(
            tk.Button(
                self.box_actions_cluster, text="Replace", image=self.ico_box_replace,
                compound="left" if self.ico_box_replace is not None else "none",
                font=("Segoe UI", 8, "bold"), fg=box_btn_fg, bg=box_btn_bg,
                activebackground=box_btn_hover, activeforeground=box_btn_fg,
                bd=0, relief="flat", highlightthickness=0, padx=3, pady=4, cursor="hand2",
                command=lambda: self.on_box_paste(mode="replace"),
            ),
            "ribbon_box_btn"
        )
        self.btn_box_replace._pa01_wide_padx = 3
        self.btn_box_replace._pa01_pady = 4
        self.btn_box_replace.pack(side="left", fill="y", padx=0, pady=0)
        self.btn_box_replace._pa01_wide_label = "Replace"
        self.btn_box_replace._pa01_compact_label = "⇄"
        _legacy_create_tooltip(self.btn_box_replace, "Replace Dialogue Box(es) — Overwrite the selection from the clipboard (Ctrl+Alt+V for Insert or Replace)")

        # Unmapped legacy compatibility stubs (New Box & Paste Box removed from Row 3; Ctrl+Alt+V opens chooser).
        self.ico_plus = self.get_icon("BoxD", (20, 20), dpi_aware=True)
        self.btn_box_new = self._tag_role(
            tk.Button(self, text="New Box", image=self.ico_plus, fg=box_btn_fg, bg=box_btn_bg, activebackground=box_btn_hover, activeforeground=box_btn_fg, bd=1, relief="raised", cursor="hand2", command=self.on_box_new),
            "ribbon_box_btn",
        )
        _legacy_create_tooltip(self.btn_box_new, "New Dialogue Box (Ctrl+N)")
        self.ico_box_paste = self.get_icon("BoxPaste", (20, 20), dpi_aware=True)
        self.btn_box_paste = self._tag_role(
            tk.Button(self, text="Paste Box", image=self.ico_box_paste, fg=box_btn_fg, bg=box_btn_bg, activebackground=box_btn_hover, activeforeground=box_btn_fg, bd=1, relief="raised", cursor="hand2", command=self.on_box_paste),
            "ribbon_box_btn",
        )
        _legacy_create_tooltip(self.btn_box_paste, "Paste Dialogue Box(es) (Ctrl+Alt+V)")

        # History: Undo & Redo at far right of Row 3 (U09, 4.2)
        self.ico_undo = load_pa01_icon(self, "undo", bg_hex=btn_bg)
        self.btn_ribbon_undo = self._tag_role(
            tk.Button(
                self.history_actions_cluster,
                text="Undo",
                image=self.ico_undo,
                compound="left" if self.ico_undo is not None else "none",
                font=("Segoe UI", 8, "bold"),
                fg=btn_fg,
                bg=btn_bg,
                activebackground=btn_hover,
                activeforeground=btn_fg,
                bd=0,
                relief="flat",
                highlightthickness=0,
                padx=3,
                pady=4,
                cursor="hand2",
                command=self.on_undo,
            ),
            "ribbon_undo_btn",
        )
        self.btn_ribbon_undo._pa01_wide_padx = 3
        self.btn_ribbon_undo._pa01_pady = 4
        self.btn_ribbon_undo.pack(side="left", fill="y", padx=0, pady=0)
        self.btn_ribbon_undo._pa01_wide_label = "Undo"
        self.btn_ribbon_undo._pa01_compact_label = "↶"
        _legacy_create_tooltip(self.btn_ribbon_undo, "Undo (Ctrl+Z)")
        _add_vsep(self.history_actions_cluster)

        self.ico_redo = load_pa01_icon(self, "redo", bg_hex=btn_bg)
        self.btn_ribbon_redo = self._tag_role(
            tk.Button(
                self.history_actions_cluster,
                text="Redo",
                image=self.ico_redo,
                compound="left" if self.ico_redo is not None else "none",
                font=("Segoe UI", 8, "bold"),
                fg=btn_fg,
                bg=btn_bg,
                activebackground=btn_hover,
                activeforeground=btn_fg,
                bd=0,
                relief="flat",
                highlightthickness=0,
                padx=3,
                pady=4,
                cursor="hand2",
                command=self.on_redo,
            ),
            "ribbon_redo_btn",
        )
        self.btn_ribbon_redo._pa01_wide_padx = 3
        self.btn_ribbon_redo._pa01_pady = 4
        self.btn_ribbon_redo.pack(side="left", fill="y", padx=0, pady=0)
        self.btn_ribbon_redo._pa01_wide_label = "Redo"
        self.btn_ribbon_redo._pa01_compact_label = "↷"
        _legacy_create_tooltip(self.btn_ribbon_redo, "Redo (Ctrl+Y)")

        # Hide Row 3 (Edit Ribbon) if View > Toggle Edit Ribbon is OFF in prefs.
        if hasattr(self, "var_show_edit_ribbon") and not self.var_show_edit_ribbon.get():
            sync_edit_ribbon_visibility(self, save_prefs=False)
        # Hide the entire Row 4 (including Player) when View -> NGUI Formatting Row is OFF.
        if hasattr(self, "var_show_ngui_ribbon") and not self.var_show_ngui_ribbon.get():
            self.ribbon_actions_row.pack_forget()
        self._pa01_adaptive_button_names = (
            "btn_sel_story", "btn_cut", "btn_copy", "btn_paste",
            "btn_box_select_toggle", "btn_box_cut", "btn_box_copy", "btn_box_insert", "btn_box_replace",
            "btn_ribbon_undo", "btn_ribbon_redo",
            "btn_player", "btn_color", "btn_grad", "btn_clear_color", "btn_ruby", "btn_size",
        )
        self.bind(
            "<Configure>",
            lambda event: (
                apply_pa01_adaptive_controls(self, event.width),
                apply_pa01_responsive_panels(self, event.width),
                sync_pa01_header_grid(self, event.width),
            ) if event.widget is self else None,
            add="+",
        )
        self.var_select_box_mode.trace_add("write", lambda *_: sync_select_box_placement(self))
        self.after_idle(lambda: (
            apply_pa01_adaptive_controls(self),
            apply_pa01_responsive_panels(self),
            sync_pa01_header_grid(self),
            sync_select_box_placement(self),
        ))

        gutter_bg = "#e8e8e8" if self._is_light_theme() else "#2d2d30"
        gutter_fg = "#707070" if self._is_light_theme() else "#858585"

        # Empty State Frame (shown when 0 documents are open; auto-hidden when >=1 document opens)
        self.empty_state_frame = self._tag_role(tk.Frame(top_view, bg=t["bg_panel"]), "panel")
        empty_center = self._tag_role(tk.Frame(self.empty_state_frame, bg=t["bg_panel"]), "panel")
        empty_center.place(relx=0.5, rely=0.5, anchor="center")

        self.btn_empty_open = self._tag_role(
            tk.Button(
                empty_center,
                text="📂 Open Files",
                font=("Segoe UI", max(11, u_sz + 2), "bold"),
                bg=t["misora_pink"],
                fg=_legacy_best_contrast_fg(t["misora_pink"]),
                activebackground=t["misora_pink_hover"],
                activeforeground=_legacy_best_contrast_fg(t["misora_pink"]),
                relief="raised",
                bd=2,
                padx=18,
                pady=8,
                cursor="hand2",
                command=self.on_open_file,
            ),
            "ribbon_primary_btn"
        )
        self.btn_empty_open.pack(pady=(0, 8))
        _legacy_create_tooltip(self.btn_empty_open, "Open Files — Open story files, bundles, or folders (Ctrl+O)")

        self.lbl_empty_dnd_hint = self._tag_role(
            tk.Label(
                empty_center,
                text="or drag & drop .unity3d / .misora workspace / .txt scripts here",
                font=("Segoe UI", max(9, u_sz - 1)),
                fg=t["fg_muted"],
                bg=t["bg_panel"],
            ),
            "label_muted"
        )
        self.lbl_empty_dnd_hint.pack()

        # VIEW 1: Bounded Scrollable Page-by-Page Viewport + Bottom-Anchored / Full Preview Dock
        from ui.live_preview import PREVIEW_DOCK_HEIGHT, on_viewport_configure
        self.gd_scroll_wrap = self._tag_role(tk.Frame(top_view, bg=t["bg_panel"]), "panel")
        self.gd_scroll_wrap.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self.gd_scroll_wrap.bind("<Configure>", lambda _e: on_viewport_configure(self), add="+")

        self.gd_editor_viewport = self._tag_role(tk.Frame(self.gd_scroll_wrap, bg=t["bg_panel"]), "panel")
        self.gd_editor_viewport.pack(side="top", fill="both", expand=True)

        gd_vscroll = ttk.Scrollbar(self.gd_editor_viewport, orient="vertical")
        gd_vscroll.pack(side="right", fill="y")

        self.gd_canvas = self._tag_role(
            tk.Canvas(
                self.gd_editor_viewport,
                bg=t["bg_panel"],
                highlightthickness=0,
                bd=0,
                yscrollcommand=gd_vscroll.set,
            ),
            "panel"
        )
        self.gd_canvas.pack(side="left", fill="both", expand=True)
        gd_vscroll.config(command=self._on_gd_scrollbar)

        self.gd_inner = self._tag_role(tk.Frame(self.gd_canvas, bg=t["bg_panel"]), "panel")
        self._gd_canvas_win = self.gd_canvas.create_window((0, 0), window=self.gd_inner, anchor="nw")

        self.gd_inner.bind("<Configure>", self._sync_gd_scroll_bounds)
        self.gd_canvas.bind("<Configure>", self._sync_gd_scroll_bounds)
        self.gd_canvas.bind("<MouseWheel>", self._on_gd_mousewheel)
        self.gd_inner.bind("<MouseWheel>", self._on_gd_mousewheel)

        text_container = self._tag_role(tk.Frame(self.gd_inner, bg=t["bg_panel"]), "panel")
        text_container.pack(fill="both", expand=True, padx=6, pady=(2, 10))
        self.dual_split = tk.PanedWindow(
            text_container, orient=tk.HORIZONTAL, bg=t["bg_panel"],
            bd=0, relief="flat", sashwidth=4, sashrelief="flat",
            showhandle=False, opaqueresize=True,
        )
        self.dual_split.pack(fill="both", expand=True)
        self.dual_target_frame = self._tag_role(tk.Frame(self.dual_split, bg=t["bg_panel"]), "panel")
        self.dual_source_frame = self._tag_role(tk.Frame(self.dual_split, bg=t["bg_panel"]), "panel")
        self.dual_split.add(self.dual_target_frame, stretch="always")

        self.lbl_dual_target = self._tag_role(
            tk.Label(
                self.dual_target_frame,
                text="Target (Editable Translation)",
                bg=t["bg_panel"],
                fg=t["fg_text"],
                font=("Segoe UI", 9, "bold"),
                anchor="w",
            ),
            "label",
        )
        # DualViewController packs this label only while Dual View is active.

        self.adv_inspector = AdvInspector(self)
        bind_editor_reflow(self)

        # Pixel-Calibrated Horizontal Ruler for Clean View (S17 / BUG-40, FEAT-09)
        self.ruler_clean = tk.Canvas(
            self.dual_target_frame,
            height=20,
            bg=gutter_bg,
            bd=0,
            highlightthickness=0,
            cursor="arrow",
        )
        self.ruler_clean.bind("<Configure>", lambda e: (self._redraw_pixel_rulers(), sync_select_box_placement(self)))
        gutter_control_fg = _legacy_best_contrast_fg(gutter_bg, t["fg_text"], "#ffffff")
        ico_gutter_sel = load_pa01_icon(self, "box_sel_none", bg_hex=gutter_bg, size=(14, 14))
        self.cb_sel_box_gutter = self._tag_role(
            tk.Checkbutton(
                self.ruler_clean, text="", image=ico_gutter_sel if ico_gutter_sel is not None else "",
                compound="none" if ico_gutter_sel is not None else "left",
                indicatoron=False,
                variable=self.var_dialogue_box_sel,
                command=self._on_dialogue_box_sel_toggle, bg=gutter_bg, fg=gutter_control_fg,
                activebackground=gutter_bg, activeforeground=gutter_control_fg,
                disabledforeground=gutter_control_fg, selectcolor=gutter_bg,
                bd=0, relief="flat", overrelief="flat", offrelief="flat", highlightthickness=0,
                padx=0, pady=0, cursor="hand2",
            ),
            "check_panel",
        )
        self.cb_sel_box_gutter._pa01_icon_ref = ico_gutter_sel
        self._pa01_select_box_canvas_item = self.ruler_clean.create_window(
            (1, 0), window=self.cb_sel_box_gutter, anchor="nw", width=22, height=20,
        )
        _legacy_create_tooltip(
            self.cb_sel_box_gutter,
            "Select Dialogue Box — Open a story file to select the active dialogue box",
        )
        # Legacy attribute seams now resolve to the one active-box selector; no Row-3 mode duplicate exists.
        self.cb_dialogue_select = self.cb_sel_box_gutter
        self.cb_sel_box_toolbar = self.cb_sel_box_gutter
        self.cb_sel_box = self.cb_sel_box_gutter

        self.selection_fallback_strip = self._tag_role(tk.Frame(self.dual_target_frame, bg=t["bg_panel"]), "panel")
        fallback_control_fg = _legacy_best_contrast_fg(t["bg_panel"], t["fg_text"], "#ffffff")
        ico_fallback_sel = load_pa01_icon(self, "box_sel_none", bg_hex=t["bg_panel"], size=(14, 14))
        self.cb_sel_box_fallback = self._tag_role(
            tk.Checkbutton(
                self.selection_fallback_strip, text="",
                image=ico_fallback_sel if ico_fallback_sel is not None else "",
                compound="left",
                indicatoron=False,
                variable=self.var_dialogue_box_sel, command=self._on_dialogue_box_sel_toggle,
                bg=t["bg_panel"], fg=fallback_control_fg, activebackground=t["bg_panel"],
                activeforeground=fallback_control_fg, disabledforeground=fallback_control_fg,
                selectcolor=t["bg_panel"],
                bd=0, relief="flat", overrelief="flat", offrelief="flat", highlightthickness=0,
                padx=0, pady=0, cursor="hand2",
            ),
            "check_panel",
        )
        self.cb_sel_box_fallback._pa01_icon_ref = ico_fallback_sel
        self.cb_sel_box_fallback.pack(side="left", padx=(2, 4))
        sync_dialogue_select_checkbox_icons(self)
        _legacy_create_tooltip(
            self.cb_sel_box_fallback,
            "Select Dialogue Box — Open a story file to select the active dialogue box",
        )
        self.cb_sel_box = self.cb_sel_box_fallback  # Legacy named selector targets the active fallback checkbox.

        if self.show_column_ruler:
            self.ruler_clean.pack(side="top", fill="x", pady=(0, 2))

        self.clean_editor_row = tk.Frame(self.dual_target_frame, bg=t["bg_panel"])
        self.clean_editor_row.pack(fill="both", expand=True)

        # Horizontal Scrollbar for wrap="none" Dialogue Editor (packed bottom before side="left" children; Q-03)
        self.clean_scroll_x = ttk.Scrollbar(self.clean_editor_row, orient="horizontal")
        self.clean_scroll_x.pack(side="bottom", fill="x")

        # Vertical Line Numbers Gutter for Clean View (#12)
        d_font_tuple = self._get_dialogue_font_tuple(d_sz)
        self.gutter_clean = tk.Text(
            self.clean_editor_row,
            width=3,
            font=d_font_tuple,
            bg=gutter_bg,
            fg=gutter_fg,
            bd=0,
            relief="flat",
            wrap="none",
            takefocus=0,
            cursor="arrow",
            padx=2,
            pady=8,
            spacing1=3,
            spacing3=3,
        )
        self.gutter_clean.config(state="disabled")
        if self.show_line_numbers:
            self.gutter_clean.pack(side="left", fill="y", padx=(0, 2))

        self.txt_dialogue = tk.Text(
            self.clean_editor_row,
            wrap="none",
            height=7,
            exportselection=False,
            font=d_font_tuple,
            bg=t["bg_editor"],
            fg=t["fg_text"],
            insertbackground=t["misora_pink"],
            selectbackground=t["highlight_bg"],
            selectforeground=t["misora_pink"],
            padx=10,
            pady=8,
            spacing1=3,
            spacing3=3,
            bd=1,
            relief="solid",
            highlightthickness=0,
            undo=False,
            xscrollcommand=self.clean_scroll_x.set,
        )
        self.txt_dialogue.pack(side="left", fill="both", expand=True)
        self.clean_scroll_x.config(command=self.txt_dialogue.xview)
        self._configure_editor_rich_tags(self.txt_dialogue, d_fam, d_sz)
        self.txt_dialogue.bind("<KeyRelease>", lambda e: self._commit_widget_edit(self.txt_dialogue))
        self.txt_dialogue.bind("<<Cut>>", lambda e: self.after_idle(lambda: self._commit_widget_edit(self.txt_dialogue)))
        self.txt_dialogue.bind("<<Paste>>", lambda e: self.after_idle(lambda: self._commit_widget_edit(self.txt_dialogue)))
        self.txt_dialogue.bind("<MouseWheel>", self._on_gd_mousewheel)
        self.txt_dialogue.bind("<Up>", self._on_dialogue_key_up)
        self.txt_dialogue.bind("<Down>", self._on_dialogue_key_down)
        self.txt_dialogue.bind("<Control-z>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_undo())
        self.txt_dialogue.bind("<Control-y>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_redo())
        self.txt_dialogue.bind("<Control-Shift-Z>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_redo())
        self.txt_dialogue.bind("<Control-Shift-z>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_redo())
        self.txt_dialogue.bind("<Control-b>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_wrap("[b]", "[/b]"))
        self.txt_dialogue.bind("<Control-i>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_wrap("[i]", "[/i]"))
        self.txt_dialogue.bind("<Control-u>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_wrap("[u]", "[/u]"))
        self.txt_dialogue.bind("<Control-Shift-V>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else (self.on_paste_cross_box(), "break")[1])
        self.txt_dialogue.bind("<Control-Shift-v>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else (self.on_paste_cross_box(), "break")[1])

        # Code-Drawn Game-Style Dialogue Preview (Bottom-Anchored Split / Legacy Full, NO-02)
        self.preview_dock_frame = self._tag_role(tk.Frame(self.gd_scroll_wrap, bg=t["bg_panel"]), "panel")
        self.preview_dock_sep = self._tag_role(tk.Frame(self.preview_dock_frame, height=1, bg=t["border"]), "sash")
        self.preview_dock_sep.pack(side="top", fill="x")
        self.preview_scroll_x = ttk.Scrollbar(self.preview_dock_frame, orient="horizontal")
        self.dialogue_preview_canvas = self._tag_role(
            tk.Canvas(
                self.preview_dock_frame,
                bg=t["bg_panel"],
                width=1,
                height=PREVIEW_DOCK_HEIGHT,
                highlightthickness=0,
                bd=0,
                xscrollcommand=self.preview_scroll_x.set,
            ),
            "panel",
        )
        self.preview_scroll_x.config(command=self.dialogue_preview_canvas.xview)
        self.dialogue_preview_canvas.pack(side="top", fill="both", expand=True)
        self.txt_dialogue_preview = tk.Text(
            self.dialogue_preview_canvas,
            wrap="none",
            height=3,
            exportselection=False,
            font=d_font_tuple,
            bg="#F7F6F7",
            fg="#2F363E",
            insertbackground=t["misora_pink"],
            selectbackground=t["highlight_bg"],
            selectforeground=t["misora_pink"],
            bd=0,
            highlightthickness=0,
            padx=0,
            pady=0,
            spacing1=2,
            spacing3=2,
            undo=False,
            state="disabled",
        )
        self._dialogue_preview_win = self.dialogue_preview_canvas.create_window(
            0, 0, window=self.txt_dialogue_preview, anchor="nw"
        )
        self.dialogue_preview_canvas.bind("<Configure>", self._on_dialogue_preview_configure)
        self._preview_saved_editor_state = None
        self._preview_user_mode = "off"
        self._preview_effective_mode = "off"
        self._preview_fallback_reason = None

        # Dedicated Box 0 Story Metadata Panel (Option 1)
        self.panel_box0_metadata = self._tag_role(tk.Frame(self.dual_target_frame, bg=t["bg_panel"]), "panel")

        row_title = self._tag_role(tk.Frame(self.panel_box0_metadata, bg=t["bg_panel"]), "panel")
        row_title.pack(fill="x", padx=4, pady=3)
        self._tag_role(
            tk.Label(
                row_title,
                text="Episode Title:",
                width=16,
                anchor="w",
                font=("Segoe UI", u_sz, "bold"),
                bg=t["bg_panel"],
                fg=t["fg_text"],
            ),
            "label_panel"
        ).pack(side="left")
        self.entry_box0_title = self._tag_role(
            tk.Entry(
                row_title, exportselection=False,
                textvariable=self.var_box0_title,
                font=(d_fam, d_sz),
                bg=t["bg_editor"],
                fg=t["fg_text"],
                insertbackground=t["misora_pink"],
                relief="solid",
                bd=1,
                highlightthickness=0,
            ),
            "entry_editor"
        )
        self.entry_box0_title.pack(side="left", fill="x", expand=True)
        self.entry_box0_title.bind(
            "<KeyRelease>",
            lambda e: self._on_box0_metadata_edited() if getattr(self, "is_box0_active", False) else False,
        )

        row_sub = self._tag_role(tk.Frame(self.panel_box0_metadata, bg=t["bg_panel"]), "panel")
        row_sub.pack(fill="x", padx=4, pady=3)
        self._tag_role(
            tk.Label(
                row_sub,
                text="Chapter Subtitle:",
                width=16,
                anchor="w",
                font=("Segoe UI", u_sz, "bold"),
                bg=t["bg_panel"],
                fg=t["fg_text"],
            ),
            "label_panel"
        ).pack(side="left")
        self.entry_box0_subtitle = self._tag_role(
            tk.Entry(
                row_sub, exportselection=False,
                textvariable=self.var_box0_subtitle,
                font=(d_fam, d_sz),
                bg=t["bg_editor"],
                fg=t["fg_text"],
                insertbackground=t["misora_pink"],
                relief="solid",
                bd=1,
                highlightthickness=0,
            ),
            "entry_editor"
        )
        self.entry_box0_subtitle.pack(side="left", fill="x", expand=True)
        self.entry_box0_subtitle.bind(
            "<KeyRelease>",
            lambda e: self._on_box0_metadata_edited() if getattr(self, "is_box0_active", False) else False,
        )

        row_sum_hdr = self._tag_role(tk.Frame(self.panel_box0_metadata, bg=t["bg_panel"]), "panel")
        row_sum_hdr.pack(fill="x", padx=4, pady=(6, 2))
        self._tag_role(
            tk.Label(
                row_sum_hdr,
                text="Synopsis / Summary:",
                font=("Segoe UI", u_sz, "bold"),
                bg=t["bg_panel"],
                fg=t["fg_text"],
            ),
            "label_panel"
        ).pack(side="left")
        self.lbl_box0_summary_len = self._tag_role(
            tk.Label(
                row_sum_hdr,
                text="Characters: 0",
                font=("Segoe UI", max(8, u_sz - 1)),
                bg=t["bg_panel"],
                fg=t["fg_muted"],
            ),
            "label_muted"
        )
        self.lbl_box0_summary_len.pack(side="right")

        self.txt_box0_summary = tk.Text(
            self.panel_box0_metadata,
            wrap="word",
            height=6,
            exportselection=False,
            font=(d_fam, d_sz),
            bg=t["bg_editor"],
            fg=t["fg_text"],
            insertbackground=t["misora_pink"],
            selectbackground=t["highlight_bg"],
            selectforeground=t["misora_pink"],
            padx=10,
            pady=8,
            spacing1=3,
            spacing3=3,
            bd=1,
            relief="solid",
            highlightthickness=0,
            undo=False,
        )
        self.txt_box0_summary.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self._configure_editor_rich_tags(self.txt_box0_summary, d_fam, d_sz)
        self.txt_box0_summary.bind(
            "<KeyRelease>",
            lambda e: self._on_box0_metadata_edited() if getattr(self, "is_box0_active", False) else False,
        )
        self.txt_box0_summary.bind("<Control-z>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_undo())
        self.txt_box0_summary.bind("<Control-y>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_redo())
        self.txt_box0_summary.bind("<Control-Shift-Z>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_redo())
        self.txt_box0_summary.bind("<Control-Shift-z>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_redo())
        self.txt_box0_summary.bind("<Control-b>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_wrap("[b]", "[/b]"))
        self.txt_box0_summary.bind("<Control-i>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_wrap("[i]", "[/i]"))
        self.txt_box0_summary.bind("<Control-u>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_wrap("[u]", "[/u]"))

        # VIEW 2: Continuous Script Dialog Stream
        self.continuous_wrap = self._tag_role(tk.Frame(top_view, bg=t["bg_panel"]), "panel")

        # Pixel-Calibrated Horizontal Ruler for All Script View (S17 / BUG-40, FEAT-09)
        self.ruler_cont = tk.Canvas(
            self.continuous_wrap,
            height=20,
            bg=gutter_bg,
            bd=0,
            highlightthickness=0,
            cursor="arrow",
        )
        self.ruler_cont.bind("<Configure>", lambda e: self._schedule_pixel_ruler_redraw())
        if self.show_column_ruler:
            self.ruler_cont.pack(side="top", fill="x", padx=8, pady=(2, 2))

        self.cont_editor_row = tk.Frame(self.continuous_wrap, bg=t["bg_panel"])
        self.cont_editor_row.pack(fill="both", expand=True, padx=8, pady=(0, 6))

        # Virtualized All Script Canvas & Scrollbar for Multi-Box Story Documents (S10)
        self.cont_canvas = tk.Canvas(self.cont_editor_row, bg=t["bg_panel"], highlightthickness=0, bd=0)
        self.cont_scroll_y = ttk.Scrollbar(self.cont_editor_row, orient="vertical", command=self._on_as_scrollbar)
        self.cont_stream_frame = tk.Frame(self.cont_canvas, bg=t["bg_panel"])
        self.cont_canvas_window = None

        def _on_cont_canvas_configure(event):
            if hasattr(self, "cont_canvas"):
                new_w = int(getattr(event, "width", 0) or 0)
                new_h = int(getattr(event, "height", 0) or 0)
                if getattr(self, "_cont_resize_job", None) is not None:
                    try:
                        self.after_cancel(self._cont_resize_job)
                    except Exception:
                        pass
                self._cont_resize_job = self.after(15, lambda w=new_w, h=new_h: self._on_as_viewport_resized(w, h))
        self.cont_canvas.bind("<Configure>", _on_cont_canvas_configure)
        self.cont_canvas.bind("<MouseWheel>", self._on_as_mousewheel)
        self.cont_canvas.bind("<Shift-Up>", lambda _e: self._on_as_shift_arrow(-1) if hasattr(self, "_on_as_shift_arrow") else "break")
        self.cont_canvas.bind("<Shift-Down>", lambda _e: self._on_as_shift_arrow(1) if hasattr(self, "_on_as_shift_arrow") else "break")
        self.cont_canvas.bind("<Escape>", lambda _e: self._on_as_escape_clear_selection() if hasattr(self, "_on_as_escape_clear_selection") else None)
        self.cont_stream_frame.bind("<MouseWheel>", self._on_as_mousewheel)

        # Vertical Line Numbers Gutter for Continuous View (Plain text fallback)
        self.gutter_cont = tk.Text(
            self.cont_editor_row,
            width=4,
            font=("Consolas", max(8, d_sz - 1)),
            bg=gutter_bg,
            fg=gutter_fg,
            bd=0,
            relief="flat",
            wrap="none",
            takefocus=0,
            cursor="arrow",
            padx=2,
            pady=10,
            spacing1=3,
            spacing3=4,
        )
        self.gutter_cont.config(state="disabled")

        self.txt_continuous = tk.Text(
            self.cont_editor_row,
            wrap="word",
            undo=False,
            exportselection=False,
            font=(d_fam, d_sz),
            bg=t["bg_editor"],
            fg=t["fg_text"],
            insertbackground=t["misora_pink"],
            selectbackground=t["highlight_bg"],
            selectforeground=t["misora_pink"],
            padx=14,
            pady=10,
            spacing1=3,
            spacing3=4,
            bd=1,
            relief="solid",
            yscrollcommand=lambda *args: (self.cont_scroll_y.set(*args), self._sync_continuous_gutter_scroll(*args)),
        )

        # Technique A: Single read-only Text widget for multi-box All Script view (U08 / U-7)
        self.txt_all_script = tk.Text(
            self.cont_editor_row,
            wrap="word",
            undo=False,
            exportselection=False,
            state="disabled",
            cursor="arrow",
            font=(d_fam, d_sz),
            bg=t["bg_panel"],
            fg=t["fg_text"],
            selectbackground=t["highlight_bg"],
            selectforeground=t["misora_pink"],
            padx=12,
            pady=8,
            spacing1=2,
            spacing3=2,
            bd=1,
            relief="solid",
            highlightthickness=0,
            yscrollcommand=self.cont_scroll_y.set,
        )
        self._install_shortcuts_bindtag(self.txt_all_script)
        self.txt_all_script.bind("<Up>", lambda e: (self.on_prev_box(), "break")[1])
        self.txt_all_script.bind("<Down>", lambda e: (self.on_next_box(), "break")[1])
        self.txt_all_script.bind("<Shift-Up>", lambda _e: self._on_as_shift_arrow(-1) if hasattr(self, "_on_as_shift_arrow") else "break")
        self.txt_all_script.bind("<Shift-Down>", lambda _e: self._on_as_shift_arrow(1) if hasattr(self, "_on_as_shift_arrow") else "break")
        self.txt_all_script.bind("<Escape>", lambda _e: self._on_as_escape_clear_selection() if hasattr(self, "_on_as_escape_clear_selection") else None)
        # Ctrl+A remains ordinary text Select All; Ctrl+Alt+A is the separate whole-story command.
        self._configure_editor_rich_tags(self.txt_all_script, d_fam, d_sz)

        self.txt_continuous.tag_configure(
            "cont_divider",
            foreground=t["border"],
            font=("Consolas", max(7, d_sz - 3)),
            spacing1=4,
            spacing3=2,
        )
        self.txt_continuous.tag_configure(
            "cont_badge",
            foreground=t["misora_pink"],
            font=("Consolas", max(8, d_sz - 2), "bold"),
            spacing1=2,
            spacing3=4,
        )
        self.txt_continuous.tag_configure(
            "cont_speaker",
            foreground=t["fg_text"],
            font=(d_fam, max(9, d_sz - 1), "bold"),
            spacing1=2,
            spacing3=4,
        )
        self.txt_continuous.tag_configure(
            "cont_narrator",
            foreground=t["fg_muted"],
            font=(d_fam, max(8, d_sz - 2), "italic"),
            spacing1=2,
            spacing3=4,
        )
        self.txt_continuous.tag_configure(
            "cont_voice",
            foreground=t["accent_blue"],
            font=("Segoe UI", max(8, d_sz - 3)),
            spacing1=2,
            spacing3=4,
        )
        self.txt_continuous.tag_configure(
            "cont_active_header",
            background=t["highlight_bg"],
        )
        self.txt_continuous.tag_configure(
            "cont_body",
            foreground=t["fg_text"],
            font=(d_fam, d_sz),
            lmargin1=14,
            lmargin2=14,
            rmargin=10,
        )
        self._configure_editor_rich_tags(self.txt_continuous, d_fam, d_sz)

        self.txt_continuous.bind("<ButtonRelease-1>", self._on_continuous_cursor_moved)
        self.txt_continuous.bind("<Key>", self._on_continuous_key_guard)
        self.txt_continuous.bind("<KeyRelease>", self._on_continuous_key_release)
        self.txt_continuous.bind("<<Copy>>", self._on_continuous_copy)
        self.txt_continuous.bind("<Control-c>", self._on_continuous_copy)
        self.txt_continuous.bind("<<Paste>>", self._on_continuous_paste_guard)
        self.txt_continuous.bind("<<Cut>>", self._on_continuous_cut_guard)
        self.txt_continuous.bind("<Control-b>", lambda e: self._shortcut_wrap("[b]", "[/b]"))
        self.txt_continuous.bind("<Control-i>", lambda e: self._shortcut_wrap("[i]", "[/i]"))
        self.txt_continuous.bind("<Control-u>", lambda e: self._shortcut_wrap("[u]", "[/u]"))
        self.txt_continuous.bind("<Control-Shift-V>", lambda e: (self.on_paste_cross_box(), "break")[1])
        self.txt_continuous.bind("<Control-Shift-v>", lambda e: (self.on_paste_cross_box(), "break")[1])

        # BOTTOM VIEW: PA-02a unified Bottom Dock composition point.
        bottom_view = self._tag_role(tk.Frame(self.v_paned, bg=t["bg_panel"]), "panel")
        self.bottom_view = bottom_view
        self.v_paned.add(bottom_view, minsize=80, height=200, stretch="never")
        self._build_bottom_dock(
            bottom_view, t, d_font_tuple, r_sz, u_sz,
            _legacy_best_contrast_fg, _legacy_create_tooltip,
        )


        # PA-02b controller is created after the Raw Text transform and Bottom Dock exist.
        from ui.dual_view import DualViewController
        self._dual_view_controller = DualViewController(self)
        self.bind(
            "<Configure>",
            lambda event: self._dual_view_controller.on_width_changed(event.width)
            if event.widget is self and getattr(self, "_dual_view_controller", None) is not None
            else None,
            add="+",
        )
        self.after_idle(lambda: self._dual_view_controller.on_width_changed(self.winfo_width()))

    def _set_ribbon_colors(self, primary_hex: str, secondary_hex: str) -> None:
        _legacy_hex_color_re = resolve_legacy_symbol("HEX_COLOR_RE", HEX_COLOR_RE)
        if _legacy_hex_color_re.match(primary_hex):
            self._active_ngui_color = primary_hex.lower()
            if hasattr(self, "btn_ribbon_swatch"):
                self.btn_ribbon_swatch.configure(
                    bg=self._active_ngui_color,
                    activebackground=self._active_ngui_color,
                )
        if _legacy_hex_color_re.match(secondary_hex):
            self._active_ngui_grad_end = secondary_hex.lower()

    def _apply_active_ribbon_color(self) -> None:
        code = self._active_ngui_color[1:].upper()
        self.apply_ngui_wrapper(f"[{code}]", "[-]")

    def _apply_active_ribbon_gradient(self) -> None:
        c0 = self._active_ngui_color[1:].upper()
        c1 = self._active_ngui_grad_end[1:].upper()
        self.apply_ngui_wrapper(f"[{c0}-{c1}]", "[-]")

    def on_open_color_picker(self) -> None:
        _legacy_color_picker_cls = resolve_legacy_callable("NguiColorPickerPopup", NguiColorPickerPopup)
        self.logger.info(
            "UI / Theme / Config",
            f"Opening NGUI Color & Gradient Picker (primary={self._active_ngui_color}, secondary={self._active_ngui_grad_end})",
        )
        if self._color_picker_win is not None and self._color_picker_win.winfo_exists():
            self._color_picker_win.lift()
            self._color_picker_win.focus_set()
            return
        self._color_picker_win = _legacy_color_picker_cls(
            self,
            primary_hex=self._active_ngui_color,
            secondary_hex=self._active_ngui_grad_end,
        )

    def _sync_preview_toggle_availability(self) -> None:
        """Disable Preview toggle in All Script mode (U-05) and on Box 0 Meta (DEF-04)."""
        is_cont = bool(getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
        is_box0 = bool(getattr(self, "is_box0_active", False))
        preview_disabled = is_cont or is_box0
        if preview_disabled:
            from ui.live_preview import get_effective_mode, get_user_mode, set_preview_mode
            if (
                get_user_mode(self) != "off"
                or get_effective_mode(self) != "off"
                or (getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get())
            ):
                set_preview_mode(self, "off", render=False)
                if getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get():
                    self.var_preview_compiled.set(False)
        target_state = "disabled" if preview_disabled else "normal"
        if hasattr(self, "cb_compiled") and self.cb_compiled.winfo_exists():
            try:
                self.cb_compiled.config(state=target_state)
            except Exception:
                pass
            sync_pa01_preview_button(self)
        if hasattr(self, "view_menu") and getattr(self, "_idx_view_preview", None) is not None:
            try:
                self.view_menu.entryconfig(self._idx_view_preview, state=target_state)
            except Exception:
                pass

    def _update_top_header_title(self) -> None:
        """Update top view header title according to active view and preview modes (U-05)."""
        if not hasattr(self, "lbl_gd_title"):
            return
        is_cont = bool(getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
        is_prev = bool(getattr(self, "var_preview_compiled", None) and self.var_preview_compiled.get())
        if is_cont:
            title = "All Script"
        elif self.current_doc:
            from ui.live_preview import get_effective_mode
            eff_mode = get_effective_mode(self)
            if eff_mode == "split":
                title = "Dialogue + Preview (Split)"
            elif eff_mode == "legacy":
                title = "Dialogue Preview (Full)"
            else:
                title = "Dialogue"
        else:
            title = "Dialogue Preview" if is_prev else "Dialogue"
        self.lbl_gd_title.config(text=title)

    def _on_toggle_ngui_ribbon(self) -> None:
        """Toggle the entire Row 4 (Player + NGUI formatting controls)."""
        if not hasattr(self, "ribbon_actions_row") or not self.ribbon_actions_row.winfo_exists():
            return
        if self.var_show_ngui_ribbon.get():
            if self.ribbon_actions_row.winfo_manager() != "pack":
                anchor = getattr(self, "edit_toolbar_row", None)
                if anchor is None or not anchor.winfo_exists() or anchor.winfo_manager() != "pack":
                    anchor = getattr(self, "speaker_view_row", None)
                if anchor is not None and anchor.winfo_exists() and anchor.winfo_manager() == "pack":
                    self.ribbon_actions_row.pack(fill="x", padx=6, pady=(0, 4), after=anchor)
                else:
                    self.ribbon_actions_row.pack(fill="x", padx=6, pady=(0, 4))
        elif self.ribbon_actions_row.winfo_manager() == "pack":
            self.ribbon_actions_row.pack_forget()
        self._save_user_prefs(silent=True)

    def _on_dialogue_preview_configure(self, event: Optional[tk.Event] = None) -> None:
        """Keep Dialogue Preview scrollregion synced on resize without accumulating canvas items."""
        if not hasattr(self, "dialogue_preview_canvas") or not self.dialogue_preview_canvas.winfo_exists():
            return
        from ui.live_preview import schedule
        schedule(self)
        try:
            bbox = self.dialogue_preview_canvas.bbox("all")
            if bbox:
                self.dialogue_preview_canvas.configure(scrollregion=bbox)
        except Exception:
            pass

    def _update_empty_state_visibility(self) -> None:
        """Show centered empty-state frame when 0 documents are open; pack only active view when >=1."""
        has_docs = bool(self.open_documents) or bool(self.current_doc) or bool(self.current_file_path)
        if not has_docs:
            if hasattr(self, "gd_scroll_wrap") and self.gd_scroll_wrap.winfo_manager() == "pack":
                self.gd_scroll_wrap.pack_forget()
            if hasattr(self, "continuous_wrap") and self.continuous_wrap.winfo_manager() == "pack":
                self.continuous_wrap.pack_forget()
            if hasattr(self, "empty_state_frame") and self.empty_state_frame.winfo_manager() != "pack":
                self.empty_state_frame.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        else:
            if hasattr(self, "empty_state_frame") and self.empty_state_frame.winfo_manager() == "pack":
                self.empty_state_frame.pack_forget()
            is_cont = bool(getattr(self, "var_continuous_view", None) and self.var_continuous_view.get())
            if is_cont:
                if hasattr(self, "gd_scroll_wrap") and self.gd_scroll_wrap.winfo_manager() == "pack":
                    self.gd_scroll_wrap.pack_forget()
                if hasattr(self, "continuous_wrap") and self.continuous_wrap.winfo_manager() != "pack":
                    self.continuous_wrap.pack(fill="both", expand=True, padx=8, pady=(0, 6))
            else:
                if hasattr(self, "continuous_wrap") and self.continuous_wrap.winfo_manager() == "pack":
                    self.continuous_wrap.pack_forget()
                if hasattr(self, "gd_scroll_wrap") and self.gd_scroll_wrap.winfo_manager() != "pack":
                    self.gd_scroll_wrap.pack(fill="both", expand=True, padx=4, pady=(0, 4))

    def _set_left_panel_visible(self, visible: bool) -> None:
        """Show/hide the left workspace dock while retaining the PA-01 compact rail."""
        if not hasattr(self, "h_paned") or not self.h_paned.winfo_exists():
            return
        if not hasattr(self, "left_frame") or not self.left_frame.winfo_exists():
            return
        panes = [str(p) for p in self.h_paned.panes()]
        if visible:
            if is_pa01_narrow_mode(self) and bool(getattr(self, "_side_drawer_visible", False)):
                self._close_side_drawer()
            self._dock_collapsed = False
            if hasattr(self, "var_show_left_panel"):
                self.var_show_left_panel.set(True)
            target_w = max(160, int(getattr(self, "_left_dock_width", 340) or 340))
            if str(self.left_frame) not in panes:
                if hasattr(self, "right_frame") and self.right_frame.winfo_exists() and str(self.right_frame) in panes:
                    self.h_paned.add(self.left_frame, before=self.right_frame, minsize=160, width=target_w, stretch="never")
                else:
                    self.h_paned.add(self.left_frame, minsize=160, width=target_w, stretch="never")
            self.h_paned.paneconfigure(self.left_frame, minsize=160, width=target_w)
            try:
                self.h_paned.sash_place(0, target_w, 0)
            except Exception:
                pass
            if hasattr(self, "btn_reopen_left") and self.btn_reopen_left.winfo_exists():
                self.btn_reopen_left.pack_forget()
            if hasattr(self, "left_rail") and self.left_rail.winfo_exists():
                self.left_rail.pack_forget()
        else:
            if str(self.left_frame) in panes:
                current_w = self.left_frame.winfo_width()
                if current_w >= 100:
                    self._left_dock_width = current_w
                self.h_paned.forget(self.left_frame)
            self._dock_collapsed = True
            if getattr(self, "_left_dock_tab", "") == "search":
                clear_hl = getattr(self, "on_clear_search_highlights", None)
                if callable(clear_hl):
                    clear_hl(silent=True)
            if hasattr(self, "var_show_left_panel"):
                self.var_show_left_panel.set(False)
            if hasattr(self, "btn_reopen_left") and self.btn_reopen_left.winfo_exists() and self.btn_reopen_left.winfo_manager() != "pack":
                before_target = self.btn_rail_search if hasattr(self, "btn_rail_search") and self.btn_rail_search.winfo_exists() else None
                self.btn_reopen_left.pack(fill="x", pady=(2, 4), before=before_target)
            if hasattr(self, "left_rail") and self.left_rail.winfo_exists() and self.left_rail.winfo_manager() != "pack":
                self.left_rail.pack(side="left", fill="y", padx=(0, 2), pady=2, before=self.v_paned if hasattr(self, "v_paned") else None)

    def _on_toggle_left_panel(self) -> None:
        """Toggle Left Panel visibility from View > Show Left Panel menu checkbutton (U03)."""
        show = bool(self.var_show_left_panel.get()) if hasattr(self, "var_show_left_panel") else True
        self._set_left_panel_visible(show)

    def _toggle_dock_collapse(self) -> None:
        """Toggle left dock between hidden (0px forgotten from h_paned) and expanded (U03)."""
        is_collapsed = bool(getattr(self, "_dock_collapsed", False))
        self._set_left_panel_visible(is_collapsed)
