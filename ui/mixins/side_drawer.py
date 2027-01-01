from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List

from ui.ai_prompt_panel import AIPromptPanel
from ui.mtl_drawer_helpers import disarm
from ui.legacy_seam import resolve_legacy_callable, resolve_legacy_symbol
from ui.pa01_layout import (
    PA01_DRAWER_WIDTH,
    apply_pa01_responsive_panels,
    cancel_drawer_restore,
    collapse_left_panel_if_narrow,
    drawer_pin_icon,
    sync_right_rail_visibility,
)
from ui.theme_utils import contrast_safe_accent_fg
from ui.widgets import create_tooltip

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
        """Build the translation-focused Right Drawer: MTL | AI Prompt | NGUI Glossary."""
        _legacy_create_tooltip = resolve_legacy_callable("create_tooltip", create_tooltip)
        t = self.theme
        self.side_drawer = self._tag_role(tk.Frame(self.h_paned, bg=t["bg_panel"]), "panel")
        drawer_top = self._tag_role(tk.Frame(self.side_drawer, bg=t["bg_panel"]), "panel")
        drawer_top.pack(fill="x", padx=6, pady=(6, 4))
        self.btn_close_drawer = ttk.Button(
            drawer_top, text="✕", style="Small.TButton",
            command=self._close_side_drawer, width=0,
        )
        self.btn_close_drawer.pack(side="right", padx=(2, 0))
        _legacy_create_tooltip(self.btn_close_drawer, "Close Side Panel", delay_ms=350)
        self.btn_drawer_pin = ttk.Button(
            drawer_top, text=drawer_pin_icon(self), style="Small.TButton",
            command=self._toggle_side_drawer_pin, width=0,
        )
        self.btn_drawer_pin.pack(side="right", padx=(2, 2))
        _legacy_create_tooltip(self.btn_drawer_pin, "Pin / Unpin Side Panel", delay_ms=350)
        self.btn_tab_mtl = ttk.Button(
            drawer_top, text="MTL", style="DrawerTabActive.TButton", width=0,
            command=lambda: self._switch_side_drawer_tab("mtl"),
        )
        self.btn_tab_mtl.pack(side="left")
        _legacy_create_tooltip(self.btn_tab_mtl, "Machine Translation Drawer (Ctrl+T)", delay_ms=350)
        self.btn_tab_ai_prompt = ttk.Button(
            drawer_top, text="AI Prompt", style="DrawerTab.TButton", width=0,
            command=lambda: self._switch_side_drawer_tab("ai_prompt"),
        )
        self.btn_tab_ai_prompt.pack(side="left", padx=(3, 0))
        _legacy_create_tooltip(self.btn_tab_ai_prompt, "AI Prompt Presets & Quick Launch", delay_ms=350)
        self.btn_tab_glossary = ttk.Button(
            drawer_top, text="NGUI Glossary", style="DrawerTab.TButton", width=0,
            command=lambda: self._switch_side_drawer_tab("glossary"),
        )
        self.btn_tab_glossary.pack(side="left", padx=(3, 0))
        _legacy_create_tooltip(self.btn_tab_glossary, "NGUI & Ruby Syntax Glossary (F1)", delay_ms=350)
        self.tab_mtl_frame = self._tag_role(tk.Frame(self.side_drawer, bg=t["bg_panel"]), "panel")
        self._build_mtl_tab(self.tab_mtl_frame)
        self.tab_ai_prompt_frame = self._tag_role(tk.Frame(self.side_drawer, bg=t["bg_panel"]), "panel")
        self._ai_prompt_panel = AIPromptPanel(self.tab_ai_prompt_frame, self)
        self.tab_glossary_frame = self._tag_role(tk.Frame(self.side_drawer, bg=t["bg_panel"]), "panel")
        self._build_glossary_tab(self.tab_glossary_frame)
        self._switch_side_drawer_tab("mtl")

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
                filter_row, exportselection=False,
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

        g_scroll = ttk.Scrollbar(list_wrap, orient="vertical")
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
        self.txt_glossary.tag_configure(
            "gl_syntax", font=("Consolas", max(8, u_sz - 1)),
            foreground=contrast_safe_accent_fg(t["accent_blue"], t["bg_editor"]),
        )
        self.txt_glossary.tag_configure("gl_desc", font=("Segoe UI", max(8, u_sz - 1)), foreground=t["fg_muted"])
        self.txt_glossary.tag_configure("gl_selected", background=t["highlight_bg"])

        self.txt_glossary.bind("<Button-1>", self._on_glossary_click)
        for _seq in ("<B1-Motion>", "<Shift-Button-1>", "<Shift-B1-Motion>", "<Triple-Button-1>"):
            self.txt_glossary.bind(_seq, lambda _e: "break")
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

    def _open_side_drawer(self, tab: str = "mtl") -> Any:
        """Open the translation-focused Right Drawer (MTL, AI Prompt, or NGUI Glossary)."""
        if not hasattr(self, "h_paned") or not self.h_paned.winfo_exists():
            return
        if not hasattr(self, "side_drawer") or not self.side_drawer.winfo_exists():
            return
        cancel_drawer_restore(self)
        collapse_left_panel_if_narrow(self)
        panes = [str(p) for p in self.h_paned.panes()]
        if not self._side_drawer_visible:
            if str(self.side_drawer) not in panes:
                self.h_paned.add(self.side_drawer, minsize=260, width=PA01_DRAWER_WIDTH, stretch="never")
            self._side_drawer_visible = True
        sync_right_rail_visibility(self)
        self._switch_side_drawer_tab(tab)

    def _close_side_drawer(self) -> None:
        cancel_drawer_restore(self)
        disarm(self)
        if not hasattr(self, "h_paned") or not self.h_paned.winfo_exists():
            self._side_drawer_visible = False
            sync_right_rail_visibility(self)
            return
        if self._side_drawer_visible:
            if hasattr(self, "side_drawer") and self.side_drawer.winfo_exists():
                panes = [str(p) for p in self.h_paned.panes()]
                if str(self.side_drawer) in panes:
                    self.h_paned.forget(self.side_drawer)
            self._side_drawer_visible = False
        sync_right_rail_visibility(self)

    def _toggle_side_drawer(self, tab: str = "mtl") -> Any:
        """Toggle the Right Drawer tab (MTL, AI Prompt, or NGUI Glossary)."""
        if self._side_drawer_visible and self._side_drawer_tab == tab:
            self._close_side_drawer()
        else:
            self._open_side_drawer(tab)

    def _switch_side_drawer_tab(self, tab: str) -> Any:
        if tab not in ("mtl", "ai_prompt", "glossary"):
            tab = "mtl"
        if tab != "mtl":
            disarm(self)
        self._side_drawer_tab = tab
        for frame in (
            getattr(self, "tab_mtl_frame", None),
            getattr(self, "tab_ai_prompt_frame", None),
            getattr(self, "tab_glossary_frame", None),
        ):
            if frame is not None:
                frame.pack_forget()
        for button in (
            getattr(self, "btn_tab_mtl", None),
            getattr(self, "btn_tab_ai_prompt", None),
            getattr(self, "btn_tab_glossary", None),
        ):
            if button is not None:
                button.configure(style="DrawerTab.TButton")
        if tab == "ai_prompt":
            self.tab_ai_prompt_frame.pack(fill="both", expand=True)
            self.btn_tab_ai_prompt.configure(style="DrawerTabActive.TButton")
        elif tab == "glossary":
            self.tab_glossary_frame.pack(fill="both", expand=True)
            self.btn_tab_glossary.configure(style="DrawerTabActive.TButton")
        else:
            self.tab_mtl_frame.pack(fill="both", expand=True)
            self.btn_tab_mtl.configure(style="DrawerTabActive.TButton")
            self._refresh_mtl_drawer_box()

    def _open_options_dialog(self, category: str = "appearance") -> Any:
        """Open/focus the single PA-02b Options & Settings Toplevel."""
        if getattr(self, "_destroyed", False):
            return None
        modal = getattr(self, "_options_modal", None)
        if modal is not None and getattr(modal, "window", None) is not None:
            try:
                if modal.window.winfo_exists():
                    modal.show_category(category)
                    modal.window.deiconify()
                    modal.window.lift()
                    modal.window.focus_force()
                    return modal
            except Exception:
                try:
                    modal.close()
                except Exception:
                    pass
        from ui.dialogs.options_modal import OptionsSettingsModal
        modal = OptionsSettingsModal(
            self,
            category,
            theme_presets=getattr(self, "_options_theme_presets", None),
        )
        self._options_modal = modal
        return modal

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
        if hasattr(self, "btn_drawer_pin"):
            self.btn_drawer_pin.config(text=drawer_pin_icon(self))
        if self._side_drawer_pinned:
            apply_pa01_responsive_panels(self)
        self.show_toast(f"Side drawer {'pinned' if self._side_drawer_pinned else 'unpinned'}")
