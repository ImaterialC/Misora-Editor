from __future__ import annotations

import os
import sys
from pathlib import Path
import tkinter as tk
from tkinter import colorchooser, ttk
from typing import Any, Dict, List

from core.font_manager import BUILTIN_FONT_PRESETS, PRESET_GLOBAL
from ui.legacy_seam import resolve_legacy_callable, resolve_legacy_symbol
from ui.theme_utils import HEX_COLOR_RE, THEME_PRESETS
from ui.widgets import create_tooltip

_DEFAULT_SCRIPT_DIR = Path(__file__).resolve().parents[2]

_FALLBACK_DEFAULT_PREFS: Dict[str, Any] = {
    "dialogue_font_family": PRESET_GLOBAL,
    "dialogue_font_size": 11,
    "raw_font_size": 9,
    "ui_font_size": 9,
    "theme": dict(THEME_PRESETS["Misora Purple & White"]),
}

NGUI_GLOSSARY_ITEMS: List[Dict[str, str]] = [
    {
        "tag": "[rub:ruby]base[/rub]",
        "title": "Ruby / Furigana Text (Priconne NGUI)",
        "syntax": "[rub:Command]Wish[/rub]",
        "insert_open": "[rub:]",
        "insert_close": "[/rub]",
        "action": "ruby",
        "desc": "Cygames' custom Priconne NGUI tag. Renders 'ruby' in small text centered directly above 'base' (e.g., [rub:めいれい]願い[/rub]). Double-click or press Ctrl+R to wrap selected text.",
    },
    {
        "tag": "[RRGGBB]",
        "title": "Hex RGB Text Color",
        "syntax": "[7B42BC]Colored text[-]",
        "insert_open": "[7B42BC]",
        "insert_close": "[-]",
        "desc": "Changes text color starting at the tag using a 6-digit hexadecimal RGB code. Always close with [-] to restore default label color.",
    },
    {
        "tag": "[RRGGBBAA]",
        "title": "Hex RGBA Color + Alpha",
        "syntax": "[FFFFFF80]Semi-transparent[-]",
        "insert_open": "[FFFFFF80]",
        "insert_close": "[-]",
        "desc": "Sets both RGB color and alpha opacity (00 = invisible, FF = opaque) in NGUI UILabel.",
    },
    {
        "tag": "[RRGGBB-RRGGBB]",
        "title": "Vertical Gradient Color (Top-Bottom)",
        "syntax": "[7B42BC-FF7DA7]Gradient text[-]",
        "insert_open": "[7B42BC-FF7DA7]",
        "insert_close": "[-]",
        "desc": "Applies a top-to-bottom vertical gradient using a hyphen (-) between top and bottom hex colors. Note: NGUI requires '-' (comma syntax displays as literal text). Close with [-].",
    },
    {
        "tag": "[RRGGBBAA-RRGGBBAA]",
        "title": "Vertical Gradient Color + Alpha",
        "syntax": "[FF7DA7FF-68B5F380]Alpha gradient[-]",
        "insert_open": "[FF7DA7FF-68B5F380]",
        "insert_close": "[-]",
        "desc": "Applies a top-to-bottom vertical gradient with per-stop alpha opacity (00 = invisible, FF = opaque). Close with [-].",
    },
    {
        "tag": "[-]",
        "title": "Reset / Close Color Tag",
        "syntax": "[68B5F3]Blue[-] Normal",
        "insert_open": "[-]",
        "insert_close": "",
        "desc": "Pops the active [RRGGBB] or gradient color override and returns to the default dialogue text color.",
    },
    {
        "tag": "[/]",
        "title": "Reset / Close Style Tag (Shorthand)",
        "syntax": "[b][i]Bold italic[/] Normal",
        "insert_open": "[/]",
        "insert_close": "",
        "desc": "NGUI shorthand tag that closes active text formatting styles ([b], [i], [u], [s], [sub], [sup]).",
    },
    {
        "tag": "[b]...[/b]",
        "title": "Bold Style",
        "syntax": "[b]Emphasized text[/b]",
        "insert_open": "[b]",
        "insert_close": "[/b]",
        "desc": "Renders enclosed text in bold weight inside NGUI rich-text labels.",
    },
    {
        "tag": "[i]...[/i]",
        "title": "Italic Style",
        "syntax": "[i]Whispered thought[/i]",
        "insert_open": "[i]",
        "insert_close": "[/i]",
        "desc": "Slants enclosed text in italics for inner monologues, emphasis, or foreign terms.",
    },
    {
        "tag": "[u]...[/u]",
        "title": "Underline Style",
        "syntax": "[u]Underlined phrase[/u]",
        "insert_open": "[u]",
        "insert_close": "[/u]",
        "desc": "Draws an underline beneath the enclosed characters.",
    },
    {
        "tag": "[s]...[/s]",
        "title": "Strikethrough Style",
        "syntax": "[s]Crossed-out text[/s]",
        "insert_open": "[s]",
        "insert_close": "[/s]",
        "desc": "Draws a horizontal strikethrough line across the enclosed text.",
    },
    {
        "tag": "[sub]...[/sub]",
        "title": "Subscript Text",
        "syntax": "H[sub]2[/sub]O",
        "insert_open": "[sub]",
        "insert_close": "[/sub]",
        "desc": "Shrinks and lowers enclosed characters below the text baseline.",
    },
    {
        "tag": "[sup]...[/sup]",
        "title": "Superscript Text",
        "syntax": "10[sup]th[/sup] Anniversary",
        "insert_open": "[sup]",
        "insert_close": "[/sup]",
        "desc": "Shrinks and raises enclosed characters above the text baseline.",
    },
    {
        "tag": "[url=...]...[/url]",
        "title": "Clickable URL / Link Tag",
        "syntax": "[url=https://example.com]Link[/url]",
        "insert_open": "[url=]",
        "insert_close": "[/url]",
        "desc": "Marks a clickable text span retrievable via NGUI UILabel.GetUrlAtPosition().",
    },
    {
        "tag": "[c]...[/c]",
        "title": "Ignore Label Tint",
        "syntax": "[c]Untinted text[/c]",
        "insert_open": "[c]",
        "insert_close": "[/c]",
        "desc": "Prevents NGUI's widget color multiplier from tinting the enclosed characters.",
    },
    {
        "tag": "{playername}",
        "title": "Player Name Placeholder",
        "syntax": "Good morning, {playername}!",
        "insert_open": "{playername}",
        "insert_close": "",
        "desc": "Represents the protagonist's name in Misora & XUAT .txt dictionaries. Automatically compiled to {0} when saving .unity3d bundles.",
    },
    {
        "tag": "\\n",
        "title": "Explicit Line Break",
        "syntax": "First line\\nSecond line",
        "insert_open": "\\n",
        "insert_close": "",
        "desc": "Forces a line break inside the ADV dialogue box. Pressing Enter in the editor automatically serializes the bundle's line break format.",
    },
    {
        "tag": "──",
        "title": "ADV Dialogue Pause / Dash",
        "syntax": "──Wait right there!",
        "insert_open": "──",
        "insert_close": "",
        "desc": "Standard double box-drawing horizontal dash used at the start of Priconne dialogue interruptions.",
    },
]

class SideDrawerMixin:
    # -------------------------------------------------------------------------
    # Embedded Side Drawer: Customization & NGUI Glossary Help
    # -------------------------------------------------------------------------
    def _build_side_drawer(self) -> None:
        """Build dockable right-hand side panel for Display Customization & NGUI Glossary."""
        _legacy_create_tooltip = resolve_legacy_callable("create_tooltip", create_tooltip)
        t = self.theme
        self.side_drawer = self._tag_role(tk.Frame(self.h_paned, bg=t["bg_panel"]), "panel")

        drawer_top = self._tag_role(tk.Frame(self.side_drawer, bg=t["bg_panel"]), "panel")
        drawer_top.pack(fill="x", padx=6, pady=(6, 4))

        self.btn_tab_customize = ttk.Button(
            drawer_top,
            text="Customize",
            style="Pink.TButton",
            command=lambda: self._switch_side_drawer_tab("customize"),
        )
        self.btn_tab_customize.pack(side="left", padx=(0, 4))

        self.btn_tab_glossary = ttk.Button(
            drawer_top,
            text="NGUI Glossary",
            style="TButton",
            command=lambda: self._switch_side_drawer_tab("glossary"),
        )
        self.btn_tab_glossary.pack(side="left")

        self.btn_tab_mtl = ttk.Button(
            drawer_top,
            text="MTL",
            style="TButton",
            command=lambda: self._switch_side_drawer_tab("mtl"),
        )
        self.btn_tab_mtl.pack(side="left", padx=(4, 0))
        _legacy_create_tooltip(self.btn_tab_mtl, "Machine Translation Drawer (Ctrl+T)")

        self.btn_close_drawer = ttk.Button(
            drawer_top,
            text="✕",
            style="Small.TButton",
            command=self._close_side_drawer,
            width=2,
        )
        self.btn_close_drawer.pack(side="right", padx=(2, 0))
        _legacy_create_tooltip(self.btn_close_drawer, "Close Side Panel")

        self.btn_drawer_pin = ttk.Button(
            drawer_top,
            text="📌",
            style="Small.TButton",
            command=self._toggle_side_drawer_pin,
            width=3,
        )
        self.btn_drawer_pin.pack(side="right", padx=(2, 2))
        _legacy_create_tooltip(self.btn_drawer_pin, "Pin / Unpin Side Panel")

        self.tab_customize_frame = self._tag_role(tk.Frame(self.side_drawer, bg=t["bg_panel"]), "panel")
        self._build_customize_tab(self.tab_customize_frame)

        self.tab_glossary_frame = self._tag_role(tk.Frame(self.side_drawer, bg=t["bg_panel"]), "panel")
        self._build_glossary_tab(self.tab_glossary_frame)

        self.tab_mtl_frame = self._tag_role(tk.Frame(self.side_drawer, bg=t["bg_panel"]), "panel")
        self._build_mtl_tab(self.tab_mtl_frame)

        self._switch_side_drawer_tab("customize")

    def _build_customize_tab(self, parent: tk.Frame) -> None:
        """Populate font size controls, theme presets, and custom color pickers."""
        _legacy_builtin_font_presets = resolve_legacy_symbol("BUILTIN_FONT_PRESETS", BUILTIN_FONT_PRESETS)
        _legacy_preset_global = resolve_legacy_symbol("PRESET_GLOBAL", PRESET_GLOBAL)
        _legacy_theme_presets = resolve_legacy_symbol("THEME_PRESETS", THEME_PRESETS)
        _legacy_create_tooltip = resolve_legacy_callable("create_tooltip", create_tooltip)
        t = self.theme
        wrap = self._tag_role(tk.Frame(parent, bg=t["bg_editor"], bd=1, relief="solid"), "editor_box")
        wrap.pack(fill="both", expand=True, padx=4, pady=(0, 6))

        canvas = self._tag_role(tk.Canvas(wrap, bg=t["bg_panel"], highlightthickness=0, bd=0), "panel")
        vscroll = tk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
        vscroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        canvas.configure(yscrollcommand=vscroll.set)

        body = self._tag_role(tk.Frame(canvas, bg=t["bg_panel"]), "panel")
        win_id = canvas.create_window((0, 0), window=body, anchor="nw")

        body.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win_id, width=max(220, e.width)))

        self._tag_role(
            tk.Label(body, text="FONT & DISPLAY PREFERENCES", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["misora_pink"]),
            "label_accent"
        ).pack(anchor="w", padx=8, pady=(8, 6))

        fam_row = self._tag_role(tk.Frame(body, bg=t["bg_panel"]), "panel")
        fam_row.pack(fill="x", padx=8, pady=3)
        self._tag_role(tk.Label(fam_row, text="Dialogue Font:", bg=t["bg_panel"], fg=t["fg_text"]), "label_panel").pack(side="left")

        cur_font_pref = self.prefs.get("dialogue_font_family", _legacy_preset_global)
        preset_init = cur_font_pref if cur_font_pref in _legacy_builtin_font_presets else _legacy_preset_global
        self.var_font_family = tk.StringVar(master=self, value=preset_init)
        self.cb_font = ttk.Combobox(
            fam_row,
            textvariable=self.var_font_family,
            values=list(_legacy_builtin_font_presets),
            state="readonly",
            width=30,
        )
        self.cb_font.pack(side="right")
        self.cb_font.bind("<<ComboboxSelected>>", lambda _e: self._on_font_pref_changed(builtin_selected=True))
        _legacy_create_tooltip(
            self.cb_font,
            "Global server font: Nunito Bold | Japanese server font: nintendoP_Humming-E_002pr\n"
            "(Editor-display-only; never modifies game files.)"
        )

        self._tag_role(
            tk.Label(
                body,
                text="Global server font: Nunito Bold | Japanese server font: nintendoP_Humming-E_002pr",
                bg=t["bg_panel"],
                fg=t["fg_muted"],
                font=("Segoe UI", 8),
                wraplength=280,
                justify="left",
            ),
            "label_muted",
        ).pack(anchor="w", padx=8, pady=(0, 4))

        # Custom Fonts (Advanced) subsection
        self._tag_role(
            tk.Label(body, text="CUSTOM FONTS (ADVANCED)", font=("Segoe UI", 8, "bold"), bg=t["bg_panel"], fg=t["misora_pink"]),
            "label_accent",
        ).pack(anchor="w", padx=8, pady=(6, 2))

        custom_row = self._tag_role(tk.Frame(body, bg=t["bg_panel"]), "panel")
        custom_row.pack(fill="x", padx=8, pady=2)
        self._tag_role(tk.Label(custom_row, text="Custom Font:", bg=t["bg_panel"], fg=t["fg_text"]), "label_panel").pack(side="left")
        custom_vals = list(self.font_manager.custom_families) if hasattr(self, "font_manager") else []
        custom_init = cur_font_pref if cur_font_pref in custom_vals else ""
        self.var_custom_font = tk.StringVar(master=self, value=custom_init)
        self.cb_custom_font = ttk.Combobox(
            custom_row,
            textvariable=self.var_custom_font,
            values=custom_vals,
            state="readonly",
            width=22,
        )
        self.cb_custom_font.pack(side="right")
        self.cb_custom_font.bind("<<ComboboxSelected>>", lambda _e: self._on_custom_font_selected())
        _legacy_create_tooltip(self.cb_custom_font, "Custom Font — Choose a custom .ttf/.otf family loaded from the fonts directory")

        custom_btn_row = self._tag_role(tk.Frame(body, bg=t["bg_panel"]), "panel")
        custom_btn_row.pack(fill="x", padx=8, pady=(2, 6))
        self.btn_refresh_fonts = ttk.Button(
            custom_btn_row,
            text="Refresh Fonts",
            style="Small.TButton",
            command=self._refresh_custom_fonts,
        )
        self.btn_refresh_fonts.pack(side="left", padx=(0, 4))
        _legacy_create_tooltip(self.btn_refresh_fonts, "Refresh Fonts — Rescan custom fonts folder and update dropdown list")
        self.btn_open_fonts_folder = ttk.Button(
            custom_btn_row,
            text="Open Fonts Folder",
            style="Small.TButton",
            command=self._open_fonts_folder,
        )
        self.btn_open_fonts_folder.pack(side="left")
        _legacy_create_tooltip(self.btn_open_fonts_folder, "Open Fonts Folder — Open the local custom fonts directory in Explorer")

        self.var_dlg_font_sz = tk.IntVar(master=self, value=int(self.prefs["dialogue_font_size"]))
        self.var_raw_font_sz = tk.IntVar(master=self, value=int(self.prefs["raw_font_size"]))
        self.var_ui_font_sz = tk.IntVar(master=self, value=int(self.prefs["ui_font_size"]))

        font_rows = [
            ("Dialogue Size (pt):", self.var_dlg_font_sz, 8, 28),
            ("Raw Script Size (pt):", self.var_raw_font_sz, 7, 22),
            ("UI & Search Size (pt):", self.var_ui_font_sz, 8, 16),
        ]
        for label_txt, int_var, min_v, max_v in font_rows:
            r = self._tag_role(tk.Frame(body, bg=t["bg_panel"]), "panel")
            r.pack(fill="x", padx=8, pady=3)
            self._tag_role(tk.Label(r, text=label_txt, bg=t["bg_panel"], fg=t["fg_text"]), "label_panel").pack(side="left")
            sb = tk.Spinbox(
                r,
                from_=min_v,
                to=max_v,
                textvariable=int_var,
                width=6,
                font=("Consolas", 9),
                bg=t["bg_editor"],
                fg=t["fg_text"],
                buttonbackground=t["bg_panel"],
                relief="solid",
                bd=1,
                command=self._on_font_pref_changed,
            )
            sb.pack(side="right")
            sb.bind("<Return>", lambda _e: self._on_font_pref_changed())
            sb.bind("<FocusOut>", lambda _e: self._on_font_pref_changed())

        self._tag_role(
            tk.Label(body, text="THEME PRESETS", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["misora_pink"]),
            "label_accent"
        ).pack(anchor="w", padx=8, pady=(12, 4))

        preset_row = self._tag_role(tk.Frame(body, bg=t["bg_panel"]), "panel")
        preset_row.pack(fill="x", padx=8, pady=3)
        self.var_preset = tk.StringVar(master=self, value=self._detect_active_preset_name())
        self.cb_preset = ttk.Combobox(
            preset_row,
            textvariable=self.var_preset,
            values=list(_legacy_theme_presets.keys()) + ["Custom"],
            state="readonly",
            width=22,
        )
        self.cb_preset.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.cb_preset.bind("<<ComboboxSelected>>", lambda _e: self._apply_theme_preset(self.var_preset.get()))
        _legacy_create_tooltip(self.cb_preset, "Theme Preset — Choose a built-in Misora color palette")
        self.btn_apply_preset = ttk.Button(
            preset_row,
            text="Apply",
            style="Small.TButton",
            command=lambda: self._apply_theme_preset(self.var_preset.get()),
        )
        self.btn_apply_preset.pack(side="right")
        _legacy_create_tooltip(self.btn_apply_preset, "Apply Preset — Apply the selected theme preset to all surfaces")

        self._tag_role(
            tk.Label(body, text="CUSTOM WINDOW COLORS", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["misora_pink"]),
            "label_accent"
        ).pack(anchor="w", padx=8, pady=(12, 4))

        color_specs = [
            ("bg_dark", "Window Background"),
            ("bg_panel", "Panel Surface"),
            ("bg_editor", "Editor Surface"),
            ("misora_pink", "Primary Accent"),
            ("fg_text", "Primary Text"),
            ("fg_muted", "Secondary Text"),
            ("highlight_bg", "Selection / Hit BG"),
            ("border", "Divider / Border"),
        ]

        for key, label_txt in color_specs:
            row = self._tag_role(tk.Frame(body, bg=t["bg_panel"]), "panel")
            row.pack(fill="x", padx=8, pady=3)

            self._tag_role(tk.Label(row, text=label_txt, bg=t["bg_panel"], fg=t["fg_text"]), "label_panel").pack(side="left")

            swatch = tk.Button(
                row,
                width=3,
                bg=t[key],
                activebackground=t[key],
                relief="solid",
                bd=1,
                cursor="hand2",
                command=lambda k=key: self._pick_theme_color(k),
            )
            swatch.pack(side="right", padx=(4, 0))
            self._theme_swatch_buttons[key] = swatch

            hvar = tk.StringVar(master=self, value=t[key])
            self._theme_hex_vars[key] = hvar
            hex_ent = self._tag_role(
                tk.Entry(
                    row,
                    textvariable=hvar,
                    width=9,
                    font=("Consolas", 9),
                    bg=t["bg_editor"],
                    fg=t["fg_text"],
                    insertbackground=t["misora_pink"],
                    bd=1,
                    relief="solid",
                ),
                "entry_editor"
            )
            hex_ent.pack(side="right")
            hex_ent.bind("<Return>", lambda _e, k=key: self._commit_theme_hex(k))
            hex_ent.bind("<FocusOut>", lambda _e, k=key: self._commit_theme_hex(k))

        btn_row = self._tag_role(tk.Frame(body, bg=t["bg_panel"]), "panel")
        btn_row.pack(fill="x", padx=8, pady=(12, 10))
        self.btn_reset_custom = ttk.Button(
            btn_row,
            text="Reset All to Defaults",
            style="TButton",
            command=self._reset_customization_defaults,
        )
        self.btn_reset_custom.pack(fill="x")
        _legacy_create_tooltip(self.btn_reset_custom, "Reset All to Defaults — Restore default fonts, sizes, and theme colors")

    def _build_glossary_tab(self, parent: tk.Frame) -> None:
        """Populate interactive NGUI Glossary & Syntax Reference panel."""
        _legacy_create_tooltip = resolve_legacy_callable("create_tooltip", create_tooltip)
        t = self.theme
        u_sz = int(self.prefs["ui_font_size"])

        filter_row = self._tag_role(tk.Frame(parent, bg=t["bg_panel"]), "panel")
        filter_row.pack(fill="x", padx=6, pady=(2, 4))

        self._tag_role(tk.Label(filter_row, text="Filter:", bg=t["bg_panel"], fg=t["fg_muted"]), "label_muted").pack(side="left", padx=(0, 4))
        self.var_glossary_filter = tk.StringVar(master=self)
        self.ent_glossary_filter = self._tag_role(
            tk.Entry(
                filter_row,
                textvariable=self.var_glossary_filter,
                font=("Segoe UI", 9),
                bg=t["bg_editor"],
                fg=t["fg_text"],
                insertbackground=t["misora_pink"],
                bd=1,
                relief="solid",
            ),
            "entry_editor"
        )
        self.ent_glossary_filter.pack(side="left", fill="x", expand=True)
        self.ent_glossary_filter.bind("<KeyRelease>", lambda _e: self._filter_glossary())
        _legacy_create_tooltip(self.ent_glossary_filter, "Glossary Filter — Narrow NGUI and Ruby syntax entries by keyword")

        list_wrap = self._tag_role(tk.Frame(parent, bg=t["bg_editor"], bd=1, relief="solid"), "editor_box")
        list_wrap.pack(fill="both", expand=True, padx=4, pady=(0, 4))

        g_scroll = tk.Scrollbar(list_wrap, orient="vertical")
        g_scroll.pack(side="right", fill="y")

        self.txt_glossary = tk.Text(
            list_wrap,
            wrap="word",
            font=("Segoe UI", u_sz),
            bg=t["bg_editor"],
            fg=t["fg_text"],
            insertwidth=0,
            cursor="hand2",
            padx=8,
            pady=6,
            bd=0,
            relief="flat",
            exportselection=False,
            state="disabled",
            yscrollcommand=g_scroll.set,
        )
        self.txt_glossary.pack(side="left", fill="both", expand=True)
        g_scroll.config(command=self.txt_glossary.yview)

        self.txt_glossary.tag_configure("gl_tag", font=("Consolas", u_sz, "bold"), foreground=t["misora_pink"])
        self.txt_glossary.tag_configure("gl_title", font=("Segoe UI", u_sz, "bold"), foreground=t["fg_text"])
        self.txt_glossary.tag_configure("gl_syntax", font=("Consolas", max(8, u_sz - 1)), foreground=t["accent_blue"])
        self.txt_glossary.tag_configure("gl_desc", font=("Segoe UI", max(8, u_sz - 1)), foreground=t["fg_muted"])
        self.txt_glossary.tag_configure("gl_selected", background=t["highlight_bg"])

        self.txt_glossary.bind("<Button-1>", self._on_glossary_click)
        self.txt_glossary.bind("<Double-Button-1>", self._on_glossary_double_click)

        ins_bar = self._tag_role(tk.Frame(parent, bg=t["bg_panel"]), "panel")
        ins_bar.pack(fill="x", padx=6, pady=(0, 6))

        self.btn_insert_glossary = ttk.Button(
            ins_bar,
            text="Insert / Wrap Selected Tag into Dialogue",
            style="Pink.TButton",
            command=self._insert_selected_glossary_tag,
        )
        self.btn_insert_glossary.pack(fill="x")
        _legacy_create_tooltip(self.btn_insert_glossary, "Insert / Wrap Selected Tag — Apply the selected NGUI or Ruby tag in active dialogue")

        self._render_glossary_list()

    def _open_side_drawer(self, tab: str = "customize") -> None:
        if not hasattr(self, "h_paned") or not self.h_paned.winfo_exists():
            return
        if not hasattr(self, "side_drawer") or not self.side_drawer.winfo_exists():
            return
        panes = [str(p) for p in self.h_paned.panes()]
        if not self._side_drawer_visible:
            if str(self.side_drawer) not in panes:
                self.h_paned.add(self.side_drawer, minsize=260, width=330, stretch="never")
            self._side_drawer_visible = True
        self._switch_side_drawer_tab(tab)

    def _close_side_drawer(self) -> None:
        if not hasattr(self, "h_paned") or not self.h_paned.winfo_exists():
            self._side_drawer_visible = False
            return
        if self._side_drawer_visible:
            if hasattr(self, "side_drawer") and self.side_drawer.winfo_exists():
                panes = [str(p) for p in self.h_paned.panes()]
                if str(self.side_drawer) in panes:
                    self.h_paned.forget(self.side_drawer)
            self._side_drawer_visible = False

    def _toggle_side_drawer(self, tab: str) -> None:
        if self._side_drawer_visible and self._side_drawer_tab == tab:
            self._close_side_drawer()
        else:
            self._open_side_drawer(tab)

    def _switch_side_drawer_tab(self, tab: str) -> None:
        self._side_drawer_tab = tab
        for frame in (
            getattr(self, "tab_customize_frame", None),
            getattr(self, "tab_glossary_frame", None),
            getattr(self, "tab_mtl_frame", None),
        ):
            if frame is not None:
                frame.pack_forget()
        for btn in (
            getattr(self, "btn_tab_customize", None),
            getattr(self, "btn_tab_glossary", None),
            getattr(self, "btn_tab_mtl", None),
        ):
            if btn is not None:
                btn.configure(style="TButton")

        if tab == "customize":
            self.tab_customize_frame.pack(fill="both", expand=True)
            self.btn_tab_customize.configure(style="Pink.TButton")
        elif tab == "mtl":
            self.tab_mtl_frame.pack(fill="both", expand=True)
            self.btn_tab_mtl.configure(style="Pink.TButton")
            self._refresh_mtl_drawer_box()
        else:
            self.tab_glossary_frame.pack(fill="both", expand=True)
            self.btn_tab_glossary.configure(style="Pink.TButton")

    def _on_font_pref_changed(self, builtin_selected: bool = False) -> None:
        """Apply updated font family / size values from Customize panel."""
        _legacy_builtin_font_presets = resolve_legacy_symbol("BUILTIN_FONT_PRESETS", BUILTIN_FONT_PRESETS)
        preset_family = self.var_font_family.get().strip()
        custom_family = self.var_custom_font.get().strip() if hasattr(self, "var_custom_font") else ""

        # Spinbox callbacks have no event argument. Preserve a selected custom
        # family while only sizes change; the combobox event explicitly opts in
        # to switching back to one of the built-in presets.
        if (
            not builtin_selected
            and custom_family
            and self.prefs.get("dialogue_font_family") == custom_family
            and preset_family in _legacy_builtin_font_presets
        ):
            fam = custom_family
        else:
            fam = preset_family or self.prefs["dialogue_font_family"]
            if builtin_selected and custom_family and fam in _legacy_builtin_font_presets:
                self.var_custom_font.set("")
        try:
            d_sz = max(8, min(28, int(self.var_dlg_font_sz.get())))
        except Exception:
            d_sz = int(self.prefs["dialogue_font_size"])
            self.var_dlg_font_sz.set(d_sz)

        try:
            r_sz = max(7, min(22, int(self.var_raw_font_sz.get())))
        except Exception:
            r_sz = int(self.prefs["raw_font_size"])
            self.var_raw_font_sz.set(r_sz)

        try:
            u_sz = max(8, min(16, int(self.var_ui_font_sz.get())))
        except Exception:
            u_sz = int(self.prefs["ui_font_size"])
            self.var_ui_font_sz.set(u_sz)

        self.prefs["dialogue_font_family"] = fam
        self.prefs["dialogue_font_size"] = d_sz
        self.prefs["raw_font_size"] = r_sz
        self.prefs["ui_font_size"] = u_sz
        self._apply_theme_and_fonts_live(save=True)

    def _on_custom_font_selected(self) -> None:
        """Select a user-managed custom font from assets/fonts or custom_fonts.txt."""
        if not hasattr(self, "var_custom_font"):
            return
        fam = self.var_custom_font.get().strip()
        if not fam:
            return
        self.prefs["dialogue_font_family"] = fam
        self._apply_theme_and_fonts_live(save=True)

    def _refresh_custom_fonts(self) -> None:
        """Rescan assets/fonts/ for .ttf/.otf and custom_fonts.txt without Admin rights."""
        if not hasattr(self, "font_manager"):
            return
        fams = self.font_manager.refresh()
        if hasattr(self, "cb_custom_font"):
            self.cb_custom_font.configure(values=fams)
        if self.font_manager.load_errors:
            self.set_status(self.font_manager.load_errors[0], is_error=True)
        else:
            self.show_toast(f"Loaded {len(fams)} custom font(s).")
        self._apply_theme_and_fonts_live(save=False)

    def _open_fonts_folder(self) -> None:
        """Create assets/fonts/ if missing and open it in the file explorer."""
        _legacy_script_dir = resolve_legacy_symbol("SCRIPT_DIR", _DEFAULT_SCRIPT_DIR)
        fonts_dir = _legacy_script_dir / "assets" / "fonts"
        try:
            fonts_dir.mkdir(parents=True, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(str(fonts_dir))
            else:
                self.set_status(f"Fonts folder: {fonts_dir}")
        except Exception as exc:
            self.set_status(f"Could not open fonts folder: {exc}", is_error=True)

    def _adjust_dialogue_font_size(self, delta: int) -> None:
        cur = int(self.prefs["dialogue_font_size"])
        new_sz = max(8, min(28, cur + delta))
        self.prefs["dialogue_font_size"] = new_sz
        if hasattr(self, "var_dlg_font_sz"):
            self.var_dlg_font_sz.set(new_sz)
        self._apply_theme_and_fonts_live(save=True)

    def _pick_theme_color(self, key: str) -> None:
        _legacy_colorchooser = resolve_legacy_symbol("colorchooser", colorchooser)
        cur = self.theme.get(key, "#ffffff")
        chosen = _legacy_colorchooser.askcolor(color=cur, title=f"Select Color ({key})", parent=self)
        if chosen and chosen[1]:
            hex_val = chosen[1].lower()
            self.theme[key] = hex_val
            if key in self._theme_hex_vars:
                self._theme_hex_vars[key].set(hex_val)
            if key in self._theme_swatch_buttons:
                self._theme_swatch_buttons[key].configure(bg=hex_val, activebackground=hex_val)
            if key == "misora_pink":
                self.theme["misora_pink_hover"] = self._shift_hex(hex_val, 22)
                self.theme["misora_pink_active"] = self._shift_hex(hex_val, -26)
            if hasattr(self, "var_preset"):
                self.var_preset.set(self._detect_active_preset_name())
            self._apply_theme_and_fonts_live(save=True)

    def _commit_theme_hex(self, key: str) -> None:
        _legacy_hex_color_re = resolve_legacy_symbol("HEX_COLOR_RE", HEX_COLOR_RE)
        hvar = self._theme_hex_vars.get(key)
        if not hvar:
            return
        val = hvar.get().strip()
        if not val.startswith("#"):
            val = "#" + val
        if _legacy_hex_color_re.match(val):
            hex_val = val.lower()
            if self.theme.get(key, "").lower() != hex_val:
                self.theme[key] = hex_val
                if key in self._theme_swatch_buttons:
                    self._theme_swatch_buttons[key].configure(bg=hex_val, activebackground=hex_val)
                if key == "misora_pink":
                    self.theme["misora_pink_hover"] = self._shift_hex(hex_val, 22)
                    self.theme["misora_pink_active"] = self._shift_hex(hex_val, -26)
                if hasattr(self, "var_preset"):
                    self.var_preset.set(self._detect_active_preset_name())
                self._apply_theme_and_fonts_live(save=True)
        else:
            hvar.set(self.theme.get(key, ""))

    def _apply_theme_preset(self, preset_name: str) -> None:
        _legacy_theme_presets = resolve_legacy_symbol("THEME_PRESETS", THEME_PRESETS)
        for key in getattr(self, "_theme_hex_vars", {}):
            self._commit_theme_hex(key)
        if preset_name == "Custom":
            self._apply_theme_and_fonts_live(save=True)
            self.lbl_status.config(text="Applied custom theme colors.")
            self.logger.info("UI / Theme / Config", "Applied custom theme colors.")
            return
        preset = _legacy_theme_presets.get(preset_name)
        if not preset:
            return
        self.theme.update(preset)
        if hasattr(self, "var_preset"):
            self.var_preset.set(preset_name)
        for key, hvar in getattr(self, "_theme_hex_vars", {}).items():
            if key in self.theme:
                hvar.set(self.theme[key])
            if key in getattr(self, "_theme_swatch_buttons", {}):
                self._theme_swatch_buttons[key].configure(bg=self.theme[key], activebackground=self.theme[key])
        self._apply_theme_and_fonts_live(save=True)
        self.lbl_status.config(text=f"Applied theme preset: {preset_name}")
        self.logger.info("UI / Theme / Config", f"Applied theme preset '{preset_name}'")

    def _reset_customization_defaults(self) -> None:
        _legacy_default_prefs = resolve_legacy_symbol("DEFAULT_PREFS", _FALLBACK_DEFAULT_PREFS)
        self.prefs["dialogue_font_family"] = _legacy_default_prefs["dialogue_font_family"]
        self.prefs["dialogue_font_size"] = _legacy_default_prefs["dialogue_font_size"]
        self.prefs["raw_font_size"] = _legacy_default_prefs["raw_font_size"]
        self.prefs["ui_font_size"] = _legacy_default_prefs["ui_font_size"]
        self.theme.clear()
        self.theme.update(_legacy_default_prefs["theme"])

        if hasattr(self, "var_font_family"):
            self.var_font_family.set(self.prefs["dialogue_font_family"])
            if hasattr(self, "var_custom_font"):
                self.var_custom_font.set("")
            self.var_dlg_font_sz.set(self.prefs["dialogue_font_size"])
            self.var_raw_font_sz.set(self.prefs["raw_font_size"])
            self.var_ui_font_sz.set(self.prefs["ui_font_size"])
            self.var_preset.set("Misora Purple & White")

        for key, hvar in getattr(self, "_theme_hex_vars", {}).items():
            if key in self.theme:
                hvar.set(self.theme[key])
        self._apply_theme_and_fonts_live(save=True)
        self.lbl_status.config(text="Reset display fonts and theme colors to Misora Purple & White default.")
        self.logger.info("UI / Theme / Config", "Reset display fonts and theme colors to default.")

    def _filter_glossary(self) -> None:
        _legacy_glossary_items = resolve_legacy_symbol("NGUI_GLOSSARY_ITEMS", NGUI_GLOSSARY_ITEMS)
        q = self.var_glossary_filter.get().strip().lower()
        if not q:
            self._filtered_glossary_items = list(_legacy_glossary_items)
        else:
            self._filtered_glossary_items = [
                item for item in _legacy_glossary_items
                if q in item["tag"].lower()
                or q in item["title"].lower()
                or q in item["syntax"].lower()
                or q in item["desc"].lower()
            ]
        self._selected_glossary_idx = 0
        self._render_glossary_list()

    def _render_glossary_list(self) -> None:
        self._glossary_line_map.clear()
        self.txt_glossary.config(state="normal")
        self.txt_glossary.delete("1.0", tk.END)

        line_no = 1
        for idx, item in enumerate(self._filtered_glossary_items):
            sel_tags = ("gl_selected",) if idx == self._selected_glossary_idx else ()
            start_line = line_no

            self.txt_glossary.insert(f"{line_no}.0", f"{item['tag']}  ", ("gl_tag",) + sel_tags)
            self.txt_glossary.insert(f"{line_no}.end", f"{item['title']}\n", ("gl_title",) + sel_tags)
            line_no += 1

            self.txt_glossary.insert(f"{line_no}.0", f"  Example: {item['syntax']}\n", ("gl_syntax",) + sel_tags)
            line_no += 1

            self.txt_glossary.insert(f"{line_no}.0", f"  {item['desc']}\n\n", ("gl_desc",) + sel_tags)
            for ln in range(start_line, line_no + 1):
                self._glossary_line_map[ln] = idx
            line_no += 2

        self.txt_glossary.config(state="disabled")

    def _on_glossary_click(self, event: tk.Event) -> str:
        idx_str = self.txt_glossary.index(f"@{event.x},{event.y}")
        line_no = int(idx_str.split(".")[0])
        item_idx = self._glossary_line_map.get(line_no)
        if item_idx is not None:
            self._selected_glossary_idx = item_idx
            self._render_glossary_list()
        return "break"

    def _on_glossary_double_click(self, event: tk.Event) -> str:
        self._on_glossary_click(event)
        self._insert_selected_glossary_tag()
        return "break"

    def _insert_selected_glossary_tag(self) -> None:
        """Insert or wrap selected dialogue text with the chosen NGUI tag."""
        if not self._filtered_glossary_items:
            return
        idx = max(0, min(self._selected_glossary_idx, len(self._filtered_glossary_items) - 1))
        item = self._filtered_glossary_items[idx]

        if item.get("action") == "ruby":
            self.on_insert_ruby()
            return

        open_tag = item["insert_open"]
        close_tag = item["insert_close"]
        self.apply_ngui_wrapper(open_tag, close_tag)
    # -------------------------------------------------------------------------
    # Side Drawer Pinning (#6)
    # -------------------------------------------------------------------------
    def _toggle_side_drawer_pin(self) -> None:
        self._side_drawer_pinned = not getattr(self, "_side_drawer_pinned", False)
        pin_icon = "📌" if self._side_drawer_pinned else "📍"
        if hasattr(self, "btn_drawer_pin"):
            self.btn_drawer_pin.config(text=pin_icon)
        self.show_toast(f"Side drawer {'pinned' if self._side_drawer_pinned else 'unpinned'}")
