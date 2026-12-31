"""Live theme, font, style and editor presentation helpers."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from ui.legacy_seam import legacy_host as legacy
from ui.theme_utils import get_text_selection_palette


def _apply_windows_title_bar_theme(self, window: Any = None) -> None:
    """Apply native Windows DWM dark/light title bar to `window` (default: root)."""
    target = self if window is None else window
    try:
        legacy.apply_windows_dark_title_bar_to_tk(target, not self._is_light_theme())
    except Exception:
        pass


def _on_toplevel_map_win_chrome(self, event: Any) -> None:
    """Apply Windows DWM dark/light title bar whenever any child Toplevel maps."""
    if getattr(self, "_destroyed", False):
        return
    try:
        if not self.winfo_exists():
            return
    except Exception:
        return
    widget = getattr(event, "widget", None)
    if isinstance(widget, legacy.tk.Toplevel):
        self._apply_windows_title_bar_theme(widget)


def get_icon(self, name: str, size: Tuple[int, int] = (20, 20), dpi_aware: bool = False) -> Optional[legacy.tk.PhotoImage]:
    """Retrieve an illustrated icon PhotoImage bound to this MisoraApp Tk instance."""
    return legacy.get_icon(name, size, master=self, dpi_aware=dpi_aware)


def _detect_active_preset_name(self) -> str:
    """Return matching preset name if current theme equals a preset, else 'Custom'."""
    for name, preset in legacy.THEME_PRESETS.items():
        if all(self.theme.get(k, "").lower() == v.lower() for k, v in preset.items()):
            return name
    return "Custom"


def _is_dark_color(hex_color: str) -> bool:
    """Return True if a #RRGGBB color has low WCAG relative luminance."""
    return legacy.wcag_relative_luminance(hex_color) < 0.179


def _is_light_theme(self) -> bool:
    """Return True if current active theme panel background is light."""
    return not self._is_dark_color(self.theme.get("bg_panel", "#ffffff"))


def _shift_hex(hex_color: str, delta: int) -> str:
    """Lighten or darken a #RRGGBB color by `delta` per channel."""
    if not legacy.HEX_COLOR_RE.match(hex_color):
        return hex_color
    r = max(0, min(255, int(hex_color[1:3], 16) + delta))
    g = max(0, min(255, int(hex_color[3:5], 16) + delta))
    b = max(0, min(255, int(hex_color[5:7], 16) + delta))
    return f"#{r:02x}{g:02x}{b:02x}"


def _tag_role(self, widget: legacy.tk.Widget, role: str) -> legacy.tk.Widget:
    """Attach a semantic theme role to a Tk widget for live re-theming."""
    setattr(widget, "_misora_role", role)
    return widget


def get_dialogue_font_family(self) -> str:
    """Resolved active Tk font family backed by self.prefs."""
    return self._resolve_active_dialogue_font_parts()[0]


def set_dialogue_font_family(self, value: str) -> None:
    val = str(value).strip() or legacy.PRESET_GLOBAL
    self.prefs["dialogue_font_family"] = val


def get_dialogue_font_size(self) -> int:
    """Active dialogue font size (pt) backed by self.prefs."""
    return int(self.prefs.get("dialogue_font_size", 11))


def set_dialogue_font_size(self, value: int) -> None:
    sz = max(8, min(28, int(value)))
    self.prefs["dialogue_font_size"] = sz


def _get_available_font_families(self) -> Tuple[str, ...]:
    try:
        return tuple(legacy.tkfont.families(root=self))
    except Exception:
        return ()


def _resolve_active_dialogue_font_parts(self) -> Tuple[str, Optional[str]]:
    sel = self.prefs.get("dialogue_font_family", legacy.PRESET_GLOBAL)
    if hasattr(self, "font_manager"):
        return self.font_manager.resolve_font_parts(sel, available_families=self._get_available_font_families())
    return (str(sel or "Segoe UI"), None)


def _get_dialogue_font_tuple(self, size: Optional[int] = None, *styles: str) -> Tuple[Any, ...]:
    fam, weight = self._resolve_active_dialogue_font_parts()
    sz = int(size if size is not None else self.dialogue_font_size)
    style_list: List[str] = []
    if weight and weight not in styles:
        style_list.append(weight)
    for st in styles:
        if st and st not in style_list:
            style_list.append(st)
    if style_list:
        return (fam, sz, *style_list)
    return (fam, sz)


def _apply_theme_and_fonts_live(self, save: bool = True) -> None:
    """Re-apply current theme colors (with WCAG contrast) and font sizes across all active widgets."""
    legacy.THEME.update(self.theme)
    self._apply_styles()

    t = self.theme
    d_fam = self.dialogue_font_family
    d_sz = self.dialogue_font_size
    d_font_tuple = self._get_dialogue_font_tuple(d_sz)
    r_sz = int(self.prefs["raw_font_size"])
    u_sz = int(self.prefs["ui_font_size"])

    from ui.theme_utils import action_colors
    action_bg, action_hover, _ = action_colors(t)
    accent_fg = legacy.best_contrast_fg(action_bg)
    panel_fg = legacy._ensure_wcag_fg(t["fg_text"], t["bg_panel"], "#14141a", "#ffffff", min_ratio=4.5)
    editor_fg = legacy._ensure_wcag_fg(t["fg_text"], t["bg_editor"], "#14141a", "#ffffff", min_ratio=4.5)
    hl_fg = legacy._ensure_wcag_fg(t["fg_text"], t["highlight_bg"], "#14141a", "#ffffff", min_ratio=4.5)

    self.configure(bg=t["bg_dark"])

    for menu_obj in getattr(self, "_all_menus", []):
        try:
            menu_obj.configure(
                bg=t["bg_panel"],
                fg=panel_fg,
                activebackground=action_bg,
                activeforeground=accent_fg,
            )
        except Exception:
            pass

    sel_pal = get_text_selection_palette(t)
    def walk(w: legacy.tk.Widget) -> None:
        role = getattr(w, "_misora_role", None)
        try:
            if isinstance(w, legacy.tk.Spinbox):
                w.configure(bg=t["bg_editor"], fg=editor_fg, insertbackground=editor_fg,
                            buttonbackground=t["bg_panel"], readonlybackground=t["bg_editor"],
                            disabledbackground=t["bg_panel"], disabledforeground=t["fg_muted"],
                            highlightbackground=t["border"], highlightcolor=t["misora_pink"],
                            selectbackground=action_bg, selectforeground=accent_fg)
            elif isinstance(w, legacy.ttk.Combobox):
                # Tk caches the Tcl popdown, outside winfo_children().
                listing = f"{w}.popdown.f.l"
                if self.tk.call("winfo", "exists", listing):
                    self.tk.call(listing, "configure", "-background", t["bg_editor"],
                                 "-foreground", editor_fg, "-selectbackground", action_bg,
                                 "-selectforeground", accent_fg, "-highlightbackground", t["border"])
            if role == "dark":
                w.configure(bg=t["bg_dark"])
            elif role in ("panel", "actions_toolbar"):
                w.configure(bg=t["bg_panel"])
            elif role == "ribbon":
                w.configure(bg=t["bg_editor"], highlightbackground=t["border"])
            elif role == "box_cluster":
                box_pal = legacy.get_pa01_box_cluster_palette(t, self._is_light_theme())
                w.configure(bg=box_pal["cluster_bg"], highlightbackground=box_pal["cluster_border"])
            elif role == "panel_box":
                w.configure(bg=t["bg_panel"], highlightbackground=t["border"])
            elif role == "editor_box":
                w.configure(bg=t["bg_editor"])
            elif role == "sash":
                w.configure(bg=t["border"])
            elif role == "label_panel":
                w.configure(bg=t["bg_panel"], fg=panel_fg, font=("Segoe UI", u_sz))
            elif role == "label_muted":
                w.configure(bg=t["bg_panel"], fg=t["fg_muted"], font=("Segoe UI", max(8, u_sz - 1)))
            elif role == "label_ribbon":
                w.configure(bg=t["bg_editor"], fg=t["fg_muted"], font=("Segoe UI", max(8, u_sz - 1), "bold"))
            elif role == "label_accent":
                w.configure(bg=t["bg_panel"], fg=t["misora_pink"], font=("Segoe UI", u_sz, "bold"))
            elif role == "label_replace":
                w.configure(bg=t["bg_panel"], fg=legacy.contrast_safe_accent_fg(t["accent_blue"], t["bg_panel"]),
                            font=("Segoe UI", u_sz, "bold"))
            elif role == "label_voice":
                w.configure(bg=t["bg_panel"], fg=t["accent_blue"], font=("Segoe UI", max(8, u_sz - 1)))
            elif role == "label_sep":
                w.configure(bg=t["bg_panel"], fg=t["border"])
            elif role == "label_ribbon_sep":
                w.configure(bg=t["bg_editor"], fg=t["border"])
            elif role == "ribbon_primary_btn":
                w.configure(
                    bg=action_bg,
                    fg=accent_fg,
                    activebackground=action_hover,
                    activeforeground=accent_fg,
                )
            elif role == "ribbon_btn":
                dark_p = self._is_dark_color(t["bg_panel"])
                r_btn_bg = self._shift_hex(t["bg_panel"], 10 if dark_p else -8)
                r_btn_h = self._shift_hex(t["bg_panel"], 22 if dark_p else -16)
                r_btn_fg = legacy._ensure_wcag_fg(t["fg_text"], r_btn_bg, "#14141a", "#ffffff", min_ratio=4.5)
                w.configure(
                    bg=r_btn_bg,
                    fg=r_btn_fg,
                    activebackground=r_btn_h,
                    activeforeground=r_btn_fg,
                )
            elif role == "ribbon_box_btn":
                box_pal = legacy.get_pa01_box_cluster_palette(t, self._is_light_theme())
                if w is vars(self).get("btn_box_insert"):
                    w.configure(disabledforeground=legacy._wcag_muted_fg(
                        t["fg_muted"], box_pal["btn_bg"], box_pal["btn_fg"]
                    ))
                w.configure(
                    bg=box_pal["btn_bg"],
                    fg=box_pal["btn_fg"],
                    activebackground=box_pal["btn_hover"],
                    activeforeground=box_pal["btn_fg"],
                )
            elif role in ("ribbon_undo_btn", "ribbon_redo_btn"):
                dark_p = self._is_dark_color(t["bg_panel"])
                r_btn_bg = self._shift_hex(t["bg_panel"], 10 if dark_p else -8)
                r_btn_h = self._shift_hex(t["bg_panel"], 22 if dark_p else -16)
                grn = t.get("accent_green", "#2e7d32")
                w.configure(
                    bg=r_btn_bg,
                    fg=grn,
                    activebackground=r_btn_h,
                    activeforeground=grn,
                )
            elif role == "check_panel":
                panel_dis_fg = legacy._wcag_muted_fg(t["fg_muted"], t["bg_panel"], panel_fg)
                panel_chk_fg = legacy._ensure_wcag_fg(panel_fg, t["bg_dark"], "#14141a", "#ffffff")
                w.configure(
                    bg=t["bg_panel"],
                    fg=panel_chk_fg,
                    selectcolor=t["bg_dark"],
                    activebackground=t["bg_panel"],
                    activeforeground=panel_chk_fg,
                    disabledforeground=panel_dis_fg,
                    font=("Segoe UI", u_sz),
                )
            elif role == "check_accent":
                panel_dis_fg = legacy._wcag_muted_fg(t["fg_muted"], t["bg_panel"], panel_fg)
                panel_chk_fg = legacy._ensure_wcag_fg(panel_fg, t["bg_dark"], "#14141a", "#ffffff")
                accent_chk_fg = legacy._ensure_wcag_fg(t["misora_pink"], t["bg_panel"], "#14141a", "#ffffff")
                w.configure(
                    bg=t["bg_panel"],
                    fg=panel_chk_fg,
                    selectcolor=t["bg_dark"],
                    activebackground=t["bg_panel"],
                    activeforeground=accent_chk_fg,
                    disabledforeground=panel_dis_fg,
                    font=("Segoe UI", max(8, u_sz - 1), "bold"),
                )
            elif role == "check_ribbon":
                editor_dis_fg = legacy._wcag_muted_fg(t["fg_muted"], t["bg_editor"], editor_fg)
                editor_chk_fg = legacy._ensure_wcag_fg(editor_fg, t["bg_panel"], "#14141a", "#ffffff")
                ribbon_act_fg = legacy._ensure_wcag_fg(t["misora_pink"], t["bg_editor"], "#14141a", "#ffffff")
                w.configure(
                    bg=t["bg_editor"],
                    fg=editor_chk_fg,
                    selectcolor=t["bg_panel"],
                    activebackground=t["bg_editor"],
                    activeforeground=ribbon_act_fg,
                    disabledforeground=editor_dis_fg,
                    font=("Segoe UI", max(8, u_sz - 1), "bold"),
                )
            elif role == "entry_editor":
                cfg = {
                    "bg": t["bg_editor"],
                    "fg": editor_fg,
                    "insertbackground": t["misora_pink"],
                    "selectbackground": sel_pal["bg"],
                    "selectforeground": sel_pal["fg"],
                    "highlightbackground": t["border"],
                    "highlightcolor": t["misora_pink"],
                }
                if isinstance(w, legacy.tk.Text):
                    cfg["inactiveselectbackground"] = sel_pal["inactive_bg"]
                w.configure(**cfg)
            elif role == "entry_speaker":
                w.configure(
                    bg=t["bg_editor"],
                    fg=editor_fg,
                    insertbackground=t["misora_pink"],
                    selectbackground=sel_pal["bg"],
                    selectforeground=sel_pal["fg"],
                    font=(d_fam, max(9, d_sz - 1), "bold"),
                )
        except Exception:
            pass

        for child in w.winfo_children():
            walk(child)

    walk(self)
    self._apply_windows_title_bar_theme(self)

    # Also re-theme any currently-open child (and nested) Toplevel windows
    def _walk_toplevels(parent_win: legacy.tk.Misc) -> None:
        for child_win in parent_win.winfo_children():
            if isinstance(child_win, legacy.tk.Toplevel) and child_win.winfo_exists():
                try:
                    child_win.configure(bg=t["bg_panel"])
                except Exception:
                    pass
                walk(child_win)
                self._apply_windows_title_bar_theme(child_win)
                _walk_toplevels(child_win)

    _walk_toplevels(self)

    self.txt_results.configure(
        bg=t["bg_editor"],
        fg=editor_fg,
        font=("Segoe UI", u_sz),
    )
    self.txt_results.tag_configure("file_header", font=("Segoe UI", u_sz, "bold"), foreground=t["misora_pink"])
    self.txt_results.tag_configure(
        "box_badge", font=("Consolas", max(8, u_sz - 1), "bold"),
        foreground=legacy.contrast_safe_accent_fg(t["accent_blue"], t["bg_editor"]),
    )
    self.txt_results.tag_configure("speaker_tag", font=("Segoe UI", u_sz, "bold"), foreground=editor_fg)
    self.txt_results.tag_configure("selected_row", background=t["highlight_bg"], foreground=hl_fg)
    self.txt_results.tag_configure(
        "match_hl",
        background=action_bg,
        foreground=accent_fg,
        font=("Segoe UI", u_sz, "bold"),
    )

    if hasattr(self, "txt_opened_files"):
        self.txt_opened_files.configure(
            bg=t["bg_editor"],
            fg=editor_fg,
            font=("Segoe UI", u_sz),
        )
        self.txt_opened_files.tag_configure("file_active", font=("Segoe UI", u_sz, "bold"), foreground=t["misora_pink"], background=t["highlight_bg"])
        self.txt_opened_files.tag_configure("file_dirty", font=("Segoe UI", u_sz, "bold"), foreground=t["accent_yellow"])
        self.txt_opened_files.tag_configure("file_normal", font=("Segoe UI", u_sz), foreground=editor_fg)
        self.txt_opened_files.tag_configure("file_dim", font=("Segoe UI", max(8, u_sz - 1)), foreground=t["fg_muted"])

    gutter_bg = "#e8e8e8" if self._is_light_theme() else "#2d2d30"
    gutter_fg = "#707070" if self._is_light_theme() else "#858585"
    if hasattr(self, "gutter_clean"):
        self.gutter_clean.configure(
            bg=gutter_bg,
            fg=gutter_fg,
            font=d_font_tuple,
            pady=8,
            spacing1=3,
            spacing3=3,
        )
        self._apply_gutter_overflow_tag(self.gutter_clean)
    if hasattr(self, "gutter_cont"):
        self.gutter_cont.configure(bg=gutter_bg, fg=gutter_fg)
    if hasattr(self, "ruler_clean"):
        self.ruler_clean.configure(bg=gutter_bg)
    if hasattr(self, "ruler_cont"):
        self.ruler_cont.configure(bg=gutter_bg)

    self.txt_dialogue.configure(
        font=d_font_tuple,
        bg=t["bg_editor"],
        fg=editor_fg,
        insertbackground=t["misora_pink"],
        selectbackground=sel_pal["bg"],
        selectforeground=sel_pal["fg"],
        inactiveselectbackground=sel_pal["inactive_bg"],
        highlightthickness=0,
        bd=1,
        relief="solid",
    )
    self._configure_editor_rich_tags(self.txt_dialogue, d_fam, d_sz)
    self._apply_overflow_highlights(self.txt_dialogue)
    self._redraw_pixel_rulers()
    self._schedule_pixel_ruler_redraw()
    self._update_char_overflow_indicator()

    self.txt_continuous.configure(
        font=d_font_tuple,
        bg=t["bg_editor"],
        fg=editor_fg,
        insertbackground=t["misora_pink"],
        selectbackground=sel_pal["bg"],
        selectforeground=sel_pal["fg"],
        inactiveselectbackground=sel_pal["inactive_bg"],
        highlightthickness=0,
        bd=1,
        relief="solid",
    )
    if hasattr(self, "cont_canvas") and self.cont_canvas.winfo_exists():
        self.cont_canvas.configure(bg=t["bg_panel"])
    if hasattr(self, "txt_all_script"):
        self.txt_all_script.configure(
            font=d_font_tuple,
            bg=t["bg_panel"],
            fg=editor_fg,
            selectbackground=sel_pal["bg"],
            selectforeground=sel_pal["fg"],
            inactiveselectbackground=sel_pal["inactive_bg"],
        )
        self._configure_editor_rich_tags(self.txt_all_script, d_fam, d_sz)
    if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get() and self.current_doc:
        self._render_continuous_view()
    elif hasattr(self, "_compute_as_card_metrics"):
        self._compute_as_card_metrics()
    from ui.live_preview import schedule
    schedule(self)
    if hasattr(self, "_update_bottom_tab_styles"):
        self._update_bottom_tab_styles()
    if hasattr(self, "qe_body_wrap") and self.qe_body_wrap.winfo_exists():
        self.qe_body_wrap.configure(bg=t["bg_panel"])
    if hasattr(self, "lbl_qe_segs_badge") and self.lbl_qe_segs_badge.winfo_exists():
        self.lbl_qe_segs_badge.configure(
            font=("Segoe UI", max(8, u_sz - 1), "bold"),
            fg=t["fg_muted"],
            bg=t["bg_panel"],
        )
    if hasattr(self, "lbl_qe_placeholder") and self.lbl_qe_placeholder.winfo_exists():
        self.lbl_qe_placeholder.configure(
            font=("Segoe UI", u_sz),
            fg=t["fg_muted"],
            bg=t["bg_panel"],
        )
    if hasattr(self, "txt_quick_edit") and self.txt_quick_edit.winfo_exists():
        self.txt_quick_edit.configure(
            font=d_font_tuple,
            bg=t["bg_editor"],
            fg=editor_fg,
            insertbackground=t["misora_pink"],
            selectbackground=sel_pal["bg"],
            selectforeground=sel_pal["fg"],
            inactiveselectbackground=sel_pal["inactive_bg"],
        )
    if hasattr(self, "_qe_seg_widgets"):
        for qw in self._qe_seg_widgets:
            try:
                if qw is not getattr(self, "txt_quick_edit", None) and qw.winfo_exists():
                    qw.configure(
                        font=d_font_tuple,
                        bg=t["bg_editor"],
                        fg=editor_fg,
                        insertbackground=t["misora_pink"],
                        selectbackground=sel_pal["bg"],
                        selectforeground=sel_pal["fg"],
                        inactiveselectbackground=sel_pal["inactive_bg"],
                    )
            except Exception:
                pass
    if hasattr(self, "txt_box0_summary"):
        self.txt_box0_summary.configure(
            font=d_font_tuple,
            bg=t["bg_editor"],
            fg=editor_fg,
            insertbackground=t["misora_pink"],
            selectbackground=sel_pal["bg"],
            selectforeground=sel_pal["fg"],
            inactiveselectbackground=sel_pal["inactive_bg"],
            highlightthickness=0,
            bd=1,
            relief="solid",
        )
        self._configure_editor_rich_tags(self.txt_box0_summary, d_fam, d_sz)
    if hasattr(self, "entry_box0_title"):
        self.entry_box0_title.configure(
            font=d_font_tuple,
            bg=t["bg_editor"],
            fg=editor_fg,
            insertbackground=t["misora_pink"],
            selectbackground=sel_pal["bg"],
            selectforeground=sel_pal["fg"],
        )
    if hasattr(self, "entry_box0_subtitle"):
        self.entry_box0_subtitle.configure(
            font=d_font_tuple,
            bg=t["bg_editor"],
            fg=editor_fg,
            insertbackground=t["misora_pink"],
            selectbackground=sel_pal["bg"],
            selectforeground=sel_pal["fg"],
        )

    if hasattr(self, "txt_raw"):
        self.txt_raw.configure(
            highlightthickness=0,
            bd=1,
            relief="solid",
        )
    self.txt_continuous.tag_configure("cont_divider", foreground=t["misora_pink"], font=("Consolas", max(8, d_sz - 1), "bold"), spacing1=4, spacing3=2)
    self.txt_continuous.tag_configure("cont_badge", foreground=t["misora_pink"], font=("Consolas", max(8, d_sz - 2), "bold"))
    self.txt_continuous.tag_configure("cont_speaker", foreground=editor_fg, font=(d_fam, max(9, d_sz - 1), "bold"))
    self.txt_continuous.tag_configure("cont_narrator", foreground=t["fg_muted"], font=(d_fam, max(8, d_sz - 2), "italic"))
    self.txt_continuous.tag_configure("cont_voice", foreground=t["accent_blue"], font=("Segoe UI", max(8, d_sz - 3)))
    self.txt_continuous.tag_configure("cont_active_header", background=t["highlight_bg"])
    self.txt_continuous.tag_configure("cont_body", foreground=editor_fg, font=(d_fam, d_sz))
    self._configure_editor_rich_tags(self.txt_continuous, d_fam, d_sz)

    raw_bg = self._shift_hex(t["bg_editor"], -6)
    self.txt_raw.configure(
        font=("Consolas", r_sz),
        bg=raw_bg,
        fg=t["fg_muted"],
        insertbackground=t["misora_pink"],
        selectbackground=sel_pal["bg"],
        selectforeground=sel_pal["fg"],
        inactiveselectbackground=sel_pal["inactive_bg"],
    )

    if hasattr(self, "txt_console"):
        self._apply_console_theme()

    if hasattr(self, "txt_glossary"):
        self.txt_glossary.configure(bg=t["bg_editor"], fg=editor_fg, font=("Segoe UI", u_sz))
        self.txt_glossary.tag_configure("gl_tag", font=("Consolas", u_sz, "bold"), foreground=t["misora_pink"])
        self.txt_glossary.tag_configure("gl_title", font=("Segoe UI", u_sz, "bold"), foreground=editor_fg)
        self.txt_glossary.tag_configure(
            "gl_syntax", font=("Consolas", max(8, u_sz - 1)),
            foreground=legacy.contrast_safe_accent_fg(t["accent_blue"], t["bg_editor"]),
        )
        self.txt_glossary.tag_configure("gl_desc", font=("Segoe UI", max(8, u_sz - 1)), foreground=t["fg_muted"])
        self.txt_glossary.tag_configure("gl_selected", background=t["highlight_bg"], foreground=hl_fg)
        self._render_glossary_list()

    if hasattr(self, "_apply_mtl_all_script_theme_tags"):
        self._apply_mtl_all_script_theme_tags()

    dual = getattr(self, "_dual_view_controller", None)
    if dual is not None:
        dual.apply_theme()

    ai_panel = getattr(self, "_ai_prompt_panel", None)
    if ai_panel is not None:
        ai_panel.apply_theme()

    legacy.refresh_pa01_theme_icons(self)
    from ui.dark_menubar import sync_menubar
    from ui.xuat_cache import refresh_card_colors
    sync_menubar(self)
    refresh_card_colors(self)
    for key, color in (("preview_split", "border"), ("preview_dock_sep", "border"), ("dual_split", "bg_panel")):
        split = vars(self).get(key)
        if split is not None:
            split.configure(bg=t[color])
    self._update_char_overflow_indicator()
    if vars(self).get("_subtitle_workspace"):
        self._subtitle_workspace.apply_theme()
    from ui.kernels.bundle_tools_kernel import dialogs
    for dialog in dialogs(self):
        dialog.apply_theme()
    legacy.sync_pa01_nav_capsule(self)

    if not self.current_doc and not vars(self).get("subtitle_session") and self.var_preview_compiled.get():
        self._update_views()
    else:
        self._highlight_ngui_tags()
        self._auto_resize_dialogue_box()

    if save:
        self._save_user_prefs()


def _apply_theme_preset(self, preset_name: str) -> None:
    """Apply a named theme preset (or current custom colors) live across the app."""
    if preset_name == "Custom":
        self._apply_theme_and_fonts_live(save=True)
        self.lbl_status.config(text="Applied custom theme colors.")
        self.logger.info("UI / Theme / Config", "Applied custom theme colors.")
        return
    preset = legacy.THEME_PRESETS.get(preset_name)
    if not preset:
        return
    self.theme.update(preset)
    self._apply_theme_and_fonts_live(save=True)
    self.lbl_status.config(text=f"Applied theme preset: {preset_name}")
    self.logger.info("UI / Theme / Config", f"Applied theme preset '{preset_name}'")


def _sweep_cstyle_tags(self, widget: Optional[legacy.tk.Text]) -> None:
    """Delete all cached compiled NGUI style tags (`cstyle_*`) from `widget` (GEM-E03)."""
    if not widget or not widget.winfo_exists():
        return
    for tag_name in list(widget.tag_names()):
        if tag_name.startswith("cstyle_"):
            widget.tag_delete(tag_name)


def _configure_editor_rich_tags(self, widget: legacy.tk.Text, d_fam: str, d_sz: int) -> None:
    """Configure syntax highlight & compiled NGUI preview tags on a dialogue text widget."""
    t = self.theme
    hl_fg = legacy.best_contrast_fg(t["highlight_bg"], t["misora_pink"], "#ffffff")
    widget.tag_configure(
        "secret_whitespace",
        background="",
    )
    widget.tag_configure(
        "ngui_tag",
        foreground=t["accent_yellow"],
        font=("Consolas", max(8, d_sz - 1)),
    )
    widget.tag_configure(
        "compiled_ruby",
        foreground=hl_fg,
        background=t["highlight_bg"],
        font=(d_fam, max(7, d_sz - 3), "bold"),
        offset=5,
    )
    widget.tag_configure(
        "compiled_player",
        foreground=legacy.best_contrast_fg(t["highlight_bg"], t["accent_blue"], "#ffffff"),
        background=t["highlight_bg"],
        font=(d_fam, d_sz, "bold"),
    )
    tier_pal = legacy.get_tier_palette(self._is_light_theme())
    t2_pal = tier_pal[2]
    t5_pal = tier_pal[5]
    widget.tag_configure(
        "line_overflow",
        background=t5_pal["hl_bg"],
        foreground=t5_pal["hl_fg"],
        underline=True,
    )
    widget.tag_configure(
        "line_overflow_tier2",
        background=t2_pal["hl_bg"],
        foreground=t2_pal["hl_fg"],
        underline=True,
    )
    sh = legacy.get_search_hit_palette(t)
    widget.tag_configure(
        "search_hit",
        background=sh["bg"],
        foreground=sh["fg"],
        underline=True,
    )
    self._sweep_cstyle_tags(widget)
    if widget is getattr(self, "txt_dialogue", None):
        widget.tag_configure("line_overflow", underline="")
        widget.tag_configure("line_overflow_tier2", underline="")
        widget.tag_configure("line_overflow_vertical", underline=True)
        backgrounds = (t["bg_editor"], t2_pal["hl_bg"], t5_pal["hl_bg"])
        candidates = (t["accent_yellow"], t2_pal["hl_fg"], "#000000", "#ffffff")
        for color in candidates:
            if all(legacy.wcag_contrast_ratio(bg, color) >= 4.5 for bg in backgrounds):
                widget.tag_configure("ngui_tag", foreground=color)
                break
        self._raise_dialogue_tags(widget)
        return
    widget.tag_raise("line_overflow")
    widget.tag_raise("line_overflow_tier2")
    widget.tag_raise("ngui_tag")
    widget.tag_raise("search_hit")
    try:
        widget.tag_raise("sel")
    except legacy.tk.TclError:
        pass


def _apply_styles(self) -> None:
    """Apply WCAG contrast-safe theme colors & UI font sizing to all ttk widgets."""
    t = self.theme
    u_sz = int(self.prefs["ui_font_size"])
    dark_panel = self._is_dark_color(t["bg_panel"])

    # Compute WCAG optimal foregrounds for every surface & interactive state
    fg_on_dark = legacy.best_contrast_fg(t["bg_dark"], t["fg_text"], "#ffffff")
    fg_on_panel = legacy.best_contrast_fg(t["bg_panel"], t["fg_text"], "#ffffff")
    fg_on_editor = legacy.best_contrast_fg(t["bg_editor"], t["fg_text"], "#ffffff")

    from ui.theme_utils import action_colors
    accent_bg, accent_hover, accent_press = action_colors(t)
    fg_accent = legacy.best_contrast_fg(accent_bg)
    fg_accent_hover = legacy.best_contrast_fg(accent_hover)
    fg_accent_press = legacy.best_contrast_fg(accent_press)
    if dark_panel:
        fg_accent = fg_accent_hover = fg_accent_press = "#f3eef9"

    btn_bg = self._shift_hex(t["bg_panel"], 10 if dark_panel else -8)
    btn_hover = self._shift_hex(t["bg_panel"], 22 if dark_panel else -16)
    btn_press = self._shift_hex(t["bg_panel"], -6 if dark_panel else -24)
    fg_btn = legacy.best_contrast_fg(btn_bg, t["fg_text"], "#ffffff")
    fg_btn_hover = legacy.best_contrast_fg(btn_hover, t["fg_text"], "#ffffff")
    fg_btn_press = legacy.best_contrast_fg(btn_press, t["fg_text"], "#ffffff")

    small_bg = t["bg_editor"]
    fg_small = legacy.best_contrast_fg(small_bg, t["fg_text"], "#ffffff")

    hl_bg = t["highlight_bg"]
    fg_hl = legacy.best_contrast_fg(hl_bg, t["misora_pink"], "#ffffff")

    style = legacy.ttk.Style(self)
    try:
        style.theme_use("clam")
    except Exception:
        pass

    style.configure(".", background=t["bg_dark"], foreground=fg_on_dark, borderwidth=0)
    style.configure("TFrame", background=t["bg_dark"])
    style.configure("Panel.TFrame", background=t["bg_panel"])

    style.configure("TLabel", background=t["bg_dark"], foreground=fg_on_dark, font=("Segoe UI", u_sz))
    style.configure("Panel.TLabel", background=t["bg_panel"], foreground=fg_on_panel, font=("Segoe UI", u_sz))
    style.configure("Header.TLabel", font=("Segoe UI", u_sz + 1, "bold"), foreground=t["misora_pink"])
    style.configure("Muted.TLabel", foreground=t["fg_muted"], font=("Segoe UI", max(8, u_sz - 1)))

    # WCAG-safe Checkbox & Radiobutton clarity across Light & Dark themes (U21)
    ind_bg_unsel = t["bg_editor"]
    ind_fg_unsel = legacy.best_contrast_fg(ind_bg_unsel, t["fg_text"], "#ffffff")
    ind_bg_sel = accent_bg
    ind_fg_sel = legacy.best_contrast_fg(ind_bg_sel)
    ind_bg_dis = self._shift_hex(t["bg_panel"], 18 if dark_panel else -18)
    ind_fg_dis = legacy._wcag_muted_fg(t["fg_muted"], ind_bg_dis, legacy.best_contrast_fg(ind_bg_dis, t["fg_text"], "#ffffff"))

    def _configure_toggle_style(
        style_name: str,
        surface_bg: str,
        fg_norm: str,
        fg_act: str,
        font_spec: Tuple[Any, ...],
    ) -> None:
        fg_dis = legacy._wcag_muted_fg(t["fg_muted"], surface_bg, fg_norm)
        style.configure(
            style_name,
            background=surface_bg,
            foreground=fg_norm,
            font=font_spec,
            focuscolor=t["misora_pink"],
            indicatorsize=14,
            indicatormargin=(2, 2, 6, 2),
            indicatorrelief="flat",
            indicatorbackground=ind_bg_unsel,
            indicatorforeground=ind_fg_unsel,
            upperbordercolor=t["border"],
            lowerbordercolor=t["border"],
        )
        style.map(
            style_name,
            background=[("disabled", surface_bg), ("active", surface_bg), ("!active", surface_bg)],
            foreground=[("disabled", fg_dis), ("active", fg_act), ("focus", fg_act), ("!active", fg_norm)],
            indicatorbackground=[
                ("disabled", ind_bg_dis),
                ("selected", ind_bg_sel),
                ("!selected", ind_bg_unsel),
            ],
            indicatorforeground=[
                ("disabled", ind_fg_dis),
                ("selected", ind_fg_sel),
                ("!selected", ind_fg_unsel),
            ],
            upperbordercolor=[
                ("selected", accent_press),
                ("active", t["misora_pink"]),
                ("!selected", t["border"]),
            ],
            lowerbordercolor=[
                ("selected", accent_press),
                ("active", t["misora_pink"]),
                ("!selected", t["border"]),
            ],
        )

    accent_panel_fg = _ensure_contrast_fg = legacy._ensure_wcag_fg(t["misora_pink"], t["bg_panel"], t["fg_text"], "#ffffff")
    accent_panel_hover = legacy._ensure_wcag_fg(t["misora_pink_hover"], t["bg_panel"], t["fg_text"], "#ffffff")
    panel_hover_fg = legacy._ensure_wcag_fg(t["misora_pink"], t["bg_panel"], t["fg_text"], "#ffffff")
    dark_hover_fg = legacy._ensure_wcag_fg(t["misora_pink"], t["bg_dark"], t["fg_text"], "#ffffff")

    _configure_toggle_style("TCheckbutton", t["bg_dark"], fg_on_dark, dark_hover_fg, ("Segoe UI", u_sz))
    _configure_toggle_style("Panel.TCheckbutton", t["bg_panel"], fg_on_panel, panel_hover_fg, ("Segoe UI", u_sz))
    _configure_toggle_style("Accent.TCheckbutton", t["bg_panel"], accent_panel_fg, accent_panel_hover, ("Segoe UI", max(8, u_sz - 1), "bold"))
    _configure_toggle_style("TRadiobutton", t["bg_dark"], fg_on_dark, dark_hover_fg, ("Segoe UI", u_sz))
    _configure_toggle_style("Panel.TRadiobutton", t["bg_panel"], fg_on_panel, panel_hover_fg, ("Segoe UI", u_sz))

    # Primary Accent Action Button
    style.configure(
        "Pink.TButton",
        background=accent_bg,
        foreground=fg_accent,
        bordercolor=accent_press,
        darkcolor=accent_press,
        lightcolor=accent_hover,
        borderwidth=1,
        relief="raised",
        font=("Segoe UI", u_sz, "bold"),
        padding=(10, 4),
    )
    style.map(
        "Pink.TButton",
        background=[
            ("disabled", btn_bg),
            ("pressed", accent_press),
            ("active", accent_hover),
        ],
        foreground=[
            ("disabled", t["fg_muted"]),
            ("pressed", fg_accent_press),
            ("active", fg_accent_hover),
        ],
    )

    # Distinct Box Navigation Buttons (< Prev / Next >) (#4 / U13 compact)
    style.configure(
        "Nav.TButton",
        background=btn_bg,
        foreground=fg_btn,
        bordercolor=t["border"],
        darkcolor=t["border"],
        lightcolor=t["border"],
        borderwidth=1,
        relief="raised",
        font=("Segoe UI", max(8, u_sz - 1), "bold"),
        padding=(5, 2),
    )
    style.map(
        "Nav.TButton",
        background=[
            ("disabled", t["bg_editor"]),
            ("pressed", accent_press),
            ("active", accent_bg),
        ],
        foreground=[
            ("disabled", t["fg_muted"]),
            ("pressed", fg_accent_press),
            ("active", fg_accent),
        ],
    )

    # Standard Button
    style.configure(
        "TButton",
        background=btn_bg,
        foreground=fg_btn,
        bordercolor=t["border"],
        darkcolor=t["border"],
        lightcolor=btn_hover,
        borderwidth=1,
        relief="raised",
        font=("Segoe UI", u_sz),
        padding=(7, 3),
    )
    style.map(
        "TButton",
        background=[
            ("disabled", t["bg_editor"]),
            ("pressed", btn_press),
            ("active", btn_hover),
        ],
        foreground=[
            ("disabled", t["fg_muted"]),
            ("pressed", fg_btn_press),
            ("active", fg_btn_hover),
        ],
    )

    # Search Panel Action Buttons (BUG-38 parity: identical font & padding)
    style.configure(
        "Search.TButton",
        background=btn_bg,
        foreground=fg_btn,
        bordercolor=t["border"],
        darkcolor=t["border"],
        lightcolor=btn_hover,
        borderwidth=1,
        relief="raised",
        font=("Segoe UI", u_sz),
        padding=(6, 2),
    )
    style.map(
        "Search.TButton",
        background=[
            ("disabled", t["bg_editor"]),
            ("pressed", btn_press),
            ("active", btn_hover),
        ],
        foreground=[
            ("disabled", t["fg_muted"]),
            ("active", fg_btn),
        ],
    )
    style.configure(
        "SearchPink.TButton",
        background=accent_bg,
        foreground=fg_accent,
        bordercolor=accent_press,
        darkcolor=accent_press,
        lightcolor=accent_hover,
        borderwidth=1,
        relief="raised",
        font=("Segoe UI", u_sz),
        padding=(6, 2),
    )
    style.map(
        "SearchPink.TButton",
        background=[
            ("disabled", btn_bg),
            ("pressed", accent_press),
            ("active", accent_hover),
        ],
        foreground=[
            ("disabled", t["fg_muted"]),
            ("pressed", fg_accent_press),
            ("active", fg_accent_hover),
        ],
    )

    # Compact Utility Button
    style.configure(
        "Small.TButton",
        background=small_bg,
        foreground=fg_small,
        bordercolor=t["border"],
        borderwidth=1,
        relief="raised",
        font=("Segoe UI", max(8, u_sz - 1)),
        padding=(6, 1),
    )
    style.map(
        "Small.TButton",
        background=[("active", btn_hover), ("pressed", btn_press)],
        foreground=[("active", fg_btn_hover), ("pressed", fg_btn_press)],
    )

    # Compact drawer actions inherit the live Small / Pink palettes, including state maps.
    for action in ("Card.Small.TButton", "Card.Pink.TButton"):
        style.configure(action, padding=(2, 2), font=("Segoe UI", max(8, u_sz - 1)))

    # NGUI Ribbon — Prominent Action Buttons (Color, Grad, Ruby) (#7)
    style.configure(
        "RibbonPrimary.TButton",
        background=accent_bg,
        foreground=fg_accent,
        bordercolor=accent_press,
        borderwidth=1,
        relief="raised",
        font=("Segoe UI", max(8, u_sz - 1), "bold"),
        padding=(3, 1),
    )
    style.map(
        "RibbonPrimary.TButton",
        background=[("active", accent_hover), ("pressed", accent_press)],
        foreground=[("active", fg_accent_hover), ("pressed", fg_accent_press)],
    )

    # NGUI Ribbon — Standard Secondary Button ([-], {player}) (#7)
    style.configure(
        "Ribbon.TButton",
        background=btn_bg,
        foreground=fg_btn,
        bordercolor=t["border"],
        borderwidth=1,
        relief="raised",
        font=("Segoe UI", max(8, u_sz - 1), "bold"),
        padding=(2, 1),
    )
    style.map(
        "Ribbon.TButton",
        background=[("active", hl_bg), ("pressed", btn_press)],
        foreground=[("active", fg_hl), ("pressed", fg_btn_press)],
    )

    # NGUI Ribbon — Tiny Mini-Buttons (B, I, U, S, Sub, Sup, Undo, Redo) (#7)
    style.configure(
        "RibbonMini.TButton",
        background=btn_bg,
        foreground=fg_btn,
        bordercolor=t["border"],
        borderwidth=1,
        relief="raised",
        font=("Segoe UI", max(7, u_sz - 2), "bold"),
        padding=(1, 0),
    )
    style.map(
        "RibbonMini.TButton",
        background=[("active", hl_bg), ("pressed", btn_press)],
        foreground=[("active", fg_hl), ("pressed", fg_btn_press)],
    )

    for field in ("TEntry", "TSpinbox", "TCombobox"):
        style.configure(field, fieldbackground=t["bg_editor"], background=btn_bg,
                        foreground=fg_on_editor, arrowcolor=fg_btn, insertcolor=t["misora_pink"],
                        bordercolor=t["border"], lightcolor=t["border"], darkcolor=t["border"],
                        selectbackground=accent_bg, selectforeground=fg_accent)
        # Override clam's state maps as well as its defaults.
        edge = [("focus", t["misora_pink"]), ("", t["border"])]
        style.map(field, bordercolor=edge, lightcolor=edge, darkcolor=edge,
                  background=[("disabled", t["bg_panel"]), ("active", btn_hover), ("", btn_bg)],
                  arrowcolor=[("disabled", t["fg_muted"]), ("", fg_btn)],
                  fieldbackground=[("disabled", t["bg_panel"]), ("", t["bg_editor"])],
                  foreground=[("disabled", t["fg_muted"]), ("", fg_on_editor)],
                  selectbackground=[("readonly", t["bg_editor"]), ("", accent_bg)],
                  selectforeground=[("readonly", fg_on_editor), ("", fg_accent)])
    for pattern, options in (
        ("*TCombobox*Listbox.", dict(background=t["bg_editor"], foreground=fg_on_editor,
                                   highlightBackground=t["border"], selectBackground=accent_bg,
                                   selectForeground=fg_accent)),
        ("*Spinbox.", dict(background=t["bg_editor"], foreground=fg_on_editor,
                          buttonBackground=btn_bg, readonlyBackground=t["bg_editor"],
                          disabledBackground=t["bg_panel"], disabledForeground=t["fg_muted"],
                          insertBackground=fg_on_editor, highlightBackground=t["border"],
                          selectBackground=accent_bg, selectForeground=fg_accent)),
    ):
        for name, color in options.items():
            self.option_add(pattern + name, color)
    for name in ("TNotebook", "TNotebook.Tab"):
        style.configure(name, background=t["bg_panel"], foreground=fg_on_panel,
                        bordercolor=t["border"], lightcolor=t["border"], darkcolor=t["border"])
    style.configure("TNotebook.Tab", padding=(9, 4))
    style.map("TNotebook.Tab",
              background=[("selected", accent_bg), ("active", btn_hover), ("", btn_bg)],
              foreground=[("selected", fg_accent), ("active", fg_btn_hover),
                          ("", t["fg_muted"] if dark_panel else fg_btn)],
              lightcolor=[("", t["border"])], darkcolor=[("", t["border"])],
              bordercolor=[("", t["border"])])

    # Treeview & Treeview.Heading Styling (BUG-31 / DEP-1 FIRST)
    tree_bg = t["bg_editor"]
    tree_fg = legacy.best_contrast_fg(tree_bg, t["fg_text"], "#ffffff")
    sel_bg = accent_bg
    sel_fg = legacy.best_contrast_fg(sel_bg)
    heading_bg = btn_bg
    heading_fg = legacy.best_contrast_fg(heading_bg, t["fg_text"], "#ffffff")
    heading_hover = btn_hover
    heading_fg_hover = legacy.best_contrast_fg(heading_hover, t["fg_text"], "#ffffff")

    style.configure(
        "Treeview",
        background=tree_bg,
        fieldbackground=tree_bg,
        foreground=tree_fg,
        font=("Segoe UI", u_sz),
        rowheight=max(20, u_sz * 2),
    )
    style.map(
        "Treeview",
        background=[("selected", sel_bg)],
        foreground=[("selected", sel_fg)],
    )

    style.configure(
        "Treeview.Heading",
        background=heading_bg,
        foreground=heading_fg,
        font=("Segoe UI", u_sz, "bold"),
        relief="raised",
        borderwidth=1,
    )
    style.map(
        "Treeview.Heading",
        background=[("active", heading_hover)],
        foreground=[("active", heading_fg_hover)],
    )

    # Dark/Light Flat Scrollbar Styling for clam ttk.Scrollbar (WISH-10)
    if dark_panel:
        sb_trough = self._shift_hex(t["bg_editor"], -4)
        sb_thumb = self._shift_hex(t["bg_panel"], 26)
        sb_thumb_hover = self._shift_hex(t["bg_panel"], 44)
        sb_dark = self._shift_hex(t["bg_panel"], 22)
        sb_light = self._shift_hex(t["bg_panel"], 32)
    else:
        sb_trough = self._shift_hex(t["bg_dark"], 4)
        sb_thumb = self._shift_hex(t["border"], -10)
        sb_thumb_hover = self._shift_hex(t["border"], -32)
        sb_dark = sb_thumb
        sb_light = sb_thumb
    sb_press = accent_press
    sb_arrow_press = legacy.best_contrast_fg(sb_press)

    for sb_style in ("TScrollbar", "Vertical.TScrollbar", "Horizontal.TScrollbar"):
        style.configure(
            sb_style,
            troughcolor=sb_trough,
            background=sb_thumb,
            bordercolor=t["border"],
            darkcolor=sb_dark,
            lightcolor=sb_light,
            arrowcolor=t["fg_muted"],
            gripcount=0,
            relief="flat",
            borderwidth=1,
        )
        style.map(
            sb_style,
            background=[
                ("disabled", sb_trough),
                ("pressed", sb_press),
                ("active", sb_thumb_hover),
            ],
            arrowcolor=[
                ("disabled", t["border"]),
                ("pressed", sb_arrow_press),
                ("active", t["fg_text"]),
            ],
        )


def _is_widget_packed(w: legacy.tk.Widget) -> bool:
    try:
        return bool(w.pack_info())
    except Exception:
        return False


def _on_toggle_edit_ribbon(self) -> None:
    """Toggle Row 3 (Edit Ribbon) via View > Toggle Edit Ribbon without altering PanelsMixin callables."""
    legacy.sync_edit_ribbon_visibility(self, save_prefs=True)


def _on_toggle_line_numbers(self) -> None:
    """Toggle line number gutter visibility with safe layout anchoring."""
    visible = bool(self.var_show_line_numbers.get())
    self.show_line_numbers = visible

    # Clean View gutter
    if hasattr(self, "gutter_clean"):
        if visible:
            if hasattr(self, "txt_dialogue") and not self._is_widget_packed(self.gutter_clean):
                try:
                    self.gutter_clean.pack(before=self.txt_dialogue, side="left", fill="y", padx=(0, 2))
                except Exception:
                    self.gutter_clean.pack(side="left", fill="y", padx=(0, 2))
            self._update_gutter_clean()
        else:
            if self._is_widget_packed(self.gutter_clean):
                self.gutter_clean.pack_forget()

    # Continuous View card gutters
    if hasattr(self, "_card_widgets"):
        for idx, cdata in self._card_widgets.items():
            gutter = cdata.get("gutter")
            txt = cdata.get("txt")
            if gutter and txt:
                if visible:
                    if not self._is_widget_packed(gutter):
                        try:
                            gutter.pack(before=txt, side="left", fill="y", padx=(0, 2))
                        except Exception:
                            gutter.pack(side="left", fill="y", padx=(0, 2))
                else:
                    if self._is_widget_packed(gutter):
                        gutter.pack_forget()

    # Plain text fallback gutter
    if hasattr(self, "gutter_cont") and hasattr(self, "txt_continuous"):
        if visible and self._is_widget_packed(self.txt_continuous) and not self._is_widget_packed(self.gutter_cont):
            try:
                self.gutter_cont.pack(before=self.txt_continuous, side="left", fill="y", padx=(0, 2))
            except Exception:
                self.gutter_cont.pack(side="left", fill="y", padx=(0, 2))
        elif not visible and self._is_widget_packed(self.gutter_cont):
            self.gutter_cont.pack_forget()

    if hasattr(self, "cont_canvas"):
        self.cont_canvas.configure(scrollregion=self.cont_canvas.bbox("all"))
    if hasattr(self, "gd_inner"):
        self.gd_inner.update_idletasks()
        self._sync_gd_scroll_bounds()
    self._redraw_pixel_rulers()
    self._schedule_pixel_ruler_redraw()
    legacy.sync_select_box_placement(self)
    self.show_toast(f"Line numbers {'enabled' if visible else 'hidden'}")
    self._save_user_prefs(silent=True)


def _on_toggle_column_ruler(self) -> None:
    """Toggle column ruler visibility with safe layout anchoring."""
    visible = bool(self.var_show_column_ruler.get())
    self.show_column_ruler = visible
    if hasattr(self, "ruler_clean"):
        if visible:
            if not getattr(self, "is_box0_active", False):
                from ui.kernels.adv_host_kernel import ensure_clean_editor_and_ruler_packed
                ensure_clean_editor_and_ruler_packed(self)
        else:
            if self._is_widget_packed(self.ruler_clean):
                self.ruler_clean.pack_forget()
    if hasattr(self, "ruler_cont"):
        if visible:
            if hasattr(self, "cont_editor_row") and not self._is_widget_packed(self.ruler_cont):
                try:
                    self.ruler_cont.pack(before=self.cont_editor_row, side="top", fill="x", padx=8, pady=(2, 2))
                except Exception:
                    self.ruler_cont.pack(side="top", fill="x", padx=8, pady=(2, 2))
        else:
            if self._is_widget_packed(self.ruler_cont):
                self.ruler_cont.pack_forget()
    if hasattr(self, "gd_inner"):
        self.gd_inner.update_idletasks()
        self._sync_gd_scroll_bounds()
    if visible:
        self._redraw_pixel_rulers()
        self._schedule_pixel_ruler_redraw()
    legacy.sync_select_box_placement(self)
    dual = getattr(self, "_dual_view_controller", None)
    if dual is not None and hasattr(dual, "_sync_source_ruler_alignment"):
        dual._sync_source_ruler_alignment()
    self.show_toast(f"Column ruler {'enabled' if visible else 'hidden'}")
    self._save_user_prefs(silent=True)


def _update_gutter_clean(self) -> None:
    """Update line numbers in clean dialogue view gutter."""
    if not hasattr(self, "gutter_clean"):
        return
    try:
        total_lines = int(self.txt_dialogue.index("end-1c").split(".")[0])
        numbers = "\n".join(f"{i:>2} " for i in range(1, max(1, total_lines) + 1))
        self.gutter_clean.config(state="normal")
        self.gutter_clean.delete("1.0", legacy.tk.END)
        self.gutter_clean.insert("1.0", numbers)
        self._apply_gutter_overflow_tag(self.gutter_clean)
        self.gutter_clean.config(state="disabled")
    except Exception:
        pass


def _highlight_secret_whitespace(self, text_widget: legacy.tk.Text) -> None:
    """Clear any residual whitespace highlighting to prevent visual artifacts."""
    try:
        text_widget.tag_remove("secret_whitespace", "1.0", legacy.tk.END)
    except Exception:
        pass


def _hide_dialogue_preview_and_restore_editor(self) -> None:
    """Restore the editor cleanly and synchronize the active preview layout."""
    from ui.kernels.adv_host_kernel import ensure_clean_editor_and_ruler_packed
    from ui.live_preview import is_legacy_mode, sync_split
    sync_split(self)
    if not is_legacy_mode(self):
        ensure_clean_editor_and_ruler_packed(self)


def _render_dialogue_preview_frame(self, speaker: str, raw_text: str) -> None:
    """Render fixed game-accurate clean-room Pillow Priconne dialogue frame (NEVER shrinks on resize)."""
    if not hasattr(self, "dialogue_preview_canvas") or not self.dialogue_preview_canvas.winfo_exists():
        return

    canvas = self.dialogue_preview_canvas
    txt_w = self.txt_dialogue_preview
    t = self.theme
    d_fam = getattr(self, "dialogue_font_family", self.prefs.get("dialogue_font_family", "Consolas"))
    d_sz = int(getattr(self, "dialogue_font_size", self.prefs.get("dialogue_font_size", 11)))

    canvas.configure(bg=t["bg_panel"])
    canvas.delete("preview_frame")
    vars(canvas).pop("_preview_fonts", None)
    canvas.delete("preview_nameplate")
    if hasattr(self, "_dialogue_preview_images"):
        self._dialogue_preview_images.clear()
    else:
        self._dialogue_preview_images = []

    from assets.preview_frames import get_dialogue_frame_image
    from core.adv_commands import CHANGE_WINDOW, TEXT_SIZE
    from core.adv_edits import effective_value
    from core.ruler_tiers import digit_sample
    from ui.live_preview import (
        PREVIEW_DOCK_HEIGHT,
        PREVIEW_FRAME_H,
        PREVIEW_FRAME_W,
        PREVIEW_STAGE_PAD_BOTTOM,
        PREVIEW_STAGE_PAD_TOP,
        PREVIEW_STAGE_PAD_X,
    )

    state = self._current_adv_state()
    size = (effective_value(state, TEXT_SIZE) if state else None) or 23
    window_type = (effective_value(state, CHANGE_WINDOW) if state else None) or 1
    q = size
    if state and size == 23 and window_type == 1:
        fit = self._measure_clean_dialogue(raw_text, state)["resize_result"]
        q = fit.q or (9 if fit.range_status == "out-of-range" else 23)

    # Constant calibrated game-accurate dimensions (decoupled from window/canvas resize).
    frame_w = PREVIEW_FRAME_W
    frame_h = PREVIEW_FRAME_H
    pad_x = max(18, round(frame_w * 0.065))
    pad_y = max(12, round(frame_h * 0.20))
    win_w = frame_w - 2 * pad_x
    max_inner_h = frame_h - 2 * pad_y

    canvas_w = int(canvas.winfo_width() or 0)
    canvas_h = int(canvas.winfo_height() or 0)
    stage_w = frame_w + 2 * PREVIEW_STAGE_PAD_X
    eff_w = canvas_w if canvas_w > 1 else stage_w
    eff_h = canvas_h if canvas_h > 1 else PREVIEW_DOCK_HEIGHT
    frame_x = max(PREVIEW_STAGE_PAD_X, (eff_w - frame_w) // 2)
    frame_y = max(PREVIEW_STAGE_PAD_TOP, (eff_h - frame_h + 10) // 2)

    f = self._get_dialogue_measure_font()
    reference = legacy.tkfont.Font(root=canvas, family=d_fam, size=-100)
    base_px = min(
        win_w * 100 / max(1, reference.measure(digit_sample(57))),
        max_inner_h * 100 / (3 * reference.metrics("linespace")),
    )
    preview_px = max(7, min(96, round(base_px * q / 23)))
    cream_bg = {2: "#F7F8FC", 3: "#FFFFFF"}.get(window_type, "#F7F6F7")
    outer_gold = "#8A7153"
    plate_bg = "#E787AE"
    plate_fg = "#FFFFFF"
    text_fg = "#2F363E"
    arrow_fg = "#EF9CB9"

    cap_img = get_dialogue_frame_image(frame_w, frame_h, window_type, master=canvas)
    if cap_img is not None:
        self._dialogue_preview_images.append(cap_img)
        canvas.create_image(frame_x, frame_y, image=cap_img, anchor="nw", tags=("preview_frame", "preview_capsule"))
    else:
        canvas.create_rectangle(
            frame_x, frame_y, frame_x + frame_w, frame_y + frame_h,
            fill=cream_bg, outline=outer_gold, width=2, tags=("preview_frame", "preview_capsule"),
        )

    # Subtle safe-area bottom guide inside capsule (ensures >=3 preview_frame items even for narration)
    canvas.create_line(
        frame_x + pad_x, frame_y + frame_h - 6,
        frame_x + frame_w - pad_x, frame_y + frame_h - 6,
        fill="#EAE6EC", width=1, tags="preview_frame",
    )

    # Name plate ONLY when speaker is non-empty (exact actor name, NO musical note).
    sp_clean = (speaker or "").strip()
    if sp_clean:
        plate_w = min(frame_w - 64, max(round(frame_w * 0.30), int(f.measure(sp_clean)) + 44))
        plate_h = 27
        plate_x1 = frame_x + round(frame_w * 0.044)
        plate_y1 = frame_y - 18
        plate_img = legacy.get_dialogue_nameplate_image(
            plate_w, plate_h, fill_hex=plate_bg, border_hex=outer_gold, radius=12, master=canvas,
        )
        if plate_img is not None:
            self._dialogue_preview_images.append(plate_img)
            canvas.create_image(
                plate_x1, plate_y1, image=plate_img, anchor="nw",
                tags=("preview_frame", "preview_nameplate"),
            )
        else:
            canvas.create_rectangle(
                plate_x1, plate_y1, plate_x1 + plate_w, plate_y1 + plate_h,
                fill=plate_bg, outline=outer_gold, width=1,
                tags=("preview_frame", "preview_nameplate"),
            )
        canvas.create_text(
            plate_x1 + plate_w // 2, plate_y1 + plate_h // 2,
            text=sp_clean, fill=plate_fg, font=(d_fam, max(8, d_sz - 1), "bold"),
            tags=("preview_frame", "preview_nameplate"),
        )

    # Anti-aliased pastel pink downward triangle with crisp white outline at bottom-right safe corner
    tri_img = legacy.get_dialogue_triangle_image(size=16, fill_hex=arrow_fg, outline_hex="#FFFFFF", master=canvas)
    if tri_img is not None:
        self._dialogue_preview_images.append(tri_img)
        canvas.create_image(
            frame_x + frame_w - 28, frame_y + frame_h - 20,
            image=tri_img, anchor="center", tags=("preview_frame", "preview_arrow"),
        )
    else:
        canvas.create_text(
            frame_x + frame_w - 28, frame_y + frame_h - 20,
            text="▼", fill=arrow_fg, font=(d_fam, max(8, d_sz - 2), "bold"),
            tags=("preview_frame", "preview_arrow"),
        )

    def _sync_preview_scrollregion() -> None:
        bbox = canvas.bbox("all")
        scroll_w = max(eff_w, stage_w, (bbox[2] + PREVIEW_STAGE_PAD_X) if bbox else 0)
        scroll_h = max(eff_h, frame_y + frame_h + PREVIEW_STAGE_PAD_BOTTOM, (bbox[3] + PREVIEW_STAGE_PAD_BOTTOM) if bbox else 0)
        canvas.configure(scrollregion=(0, 0, scroll_w, scroll_h))
        hscroll = getattr(self, "preview_scroll_x", None)
        if hscroll is not None and hscroll.winfo_exists():
            need_x = canvas_w > 1 and scroll_w > canvas_w + 2
            if need_x:
                if not self._is_widget_packed(hscroll):
                    hscroll.pack(side="bottom", fill="x", before=canvas)
            else:
                if self._is_widget_packed(hscroll):
                    hscroll.pack_forget()
                try:
                    canvas.xview_moveto(0.0)
                except Exception:
                    pass

    txt_x = frame_x + pad_x
    txt_y = frame_y + pad_y
    txt_w._preview_px = preview_px
    prev_sel = get_text_selection_palette(t)
    txt_w.configure(
        state="normal", wrap="none", padx=0, pady=0, bd=0, highlightthickness=0,
        spacing1=0, spacing2=0, spacing3=0, font=(d_fam, -preview_px),
        bg=cream_bg,
        fg=text_fg,
        selectbackground=prev_sel["bg"],
        selectforeground=prev_sel["fg"],
        inactiveselectbackground=prev_sel["inactive_bg"],
    )
    txt_w.delete("1.0", legacy.tk.END)
    self._configure_editor_rich_tags(txt_w, d_fam, d_sz)
    txt_w.tag_configure("compiled_player", font=(d_fam, -preview_px, "bold"))
    txt_w.tag_configure("compiled_ruby", font=(d_fam, -max(6, round(preview_px * 0.50)), "bold"))

    tokens = ()
    if vars(self).get("_preview_mecab_enabled"):
        from ui.live_preview import preview_tokens
        tokens = preview_tokens(self, raw_text)
    if tokens or ("[" in raw_text and "[rub:" in raw_text.lower()):
        from ui.preview_ruby import parse_preview_ruby, render_preview_ruby

        lines = parse_preview_ruby(raw_text, tokens)
        # Canvas windows always sit above drawings. Keep the Text populated
        # for inspection, but hide its window while the Canvas owns the ink.
        canvas.itemconfigure(self._dialogue_preview_win, state="hidden")
        try:
            render_preview_ruby(
                self, lines, family=d_fam, preview_px=preview_px, foreground=text_fg,
                x=txt_x, y=txt_y, frame_y=frame_y, frame_h=frame_h,
            )
        finally:
            txt_w.config(state="disabled")
        canvas.tag_raise("preview_nameplate")
        _sync_preview_scrollregion()
        return

    self._insert_compiled_ngui_text(txt_w, "1.0", raw_text)
    txt_w.config(state="disabled")

    # Preserve actual rich-run extents. A line outside the model can cross the rim.
    txt_w.xview_moveto(0)
    txt_w.yview_moveto(0)
    last = int(txt_w.index("end-1c").split(".")[0])
    widest = max((txt_w.count(f"{n}.0", f"{n}.end", "xpixels") or (0,))[0]
                 for n in range(1, last + 1))
    content_h = int(txt_w.tk.call(str(txt_w), "count", "-update", "-ypixels", "1.0", "end"))
    canvas.coords(self._dialogue_preview_win, txt_x, txt_y)
    canvas.itemconfigure(self._dialogue_preview_win, state="normal", width=min(8192, max(win_w, widest + 2)),
                         height=min(8192, max(max_inner_h, content_h)))
    canvas.tag_raise(self._dialogue_preview_win)
    canvas.tag_raise("preview_nameplate")
    _sync_preview_scrollregion()


def _get_or_create_compiled_style_tag(
    self,
    widget: legacy.tk.Text,
    bold: bool,
    italic: bool,
    underline: bool,
    strike: bool,
    sub_mode: int,
    fg_color: Optional[str],
    font_scale: float = 1.0,
) -> str:
    """Return a cached Tkinter tag name configured with the requested compiled NGUI style."""
    d_fam = getattr(self, "dialogue_font_family", self.prefs.get("dialogue_font_family", "Consolas"))
    d_sz = int(getattr(self, "dialogue_font_size", self.prefs.get("dialogue_font_size", 11)))
    preview_px = getattr(widget, "_preview_px", None)
    d_sz = preview_px or d_sz
    eff_sz = max(7, d_sz - 2) if sub_mode != 0 else d_sz
    if font_scale != 1.0:
        eff_sz = max(7, int(round(eff_sz * font_scale)))
    eff_offset = -3 if sub_mode < 0 else (4 if sub_mode > 0 else 0)
    color_key = fg_color.lower() if fg_color else "default"
    tag_name = f"cstyle_{int(bold)}_{int(italic)}_{int(underline)}_{int(strike)}_{sub_mode}_{color_key}_{d_fam}_{eff_sz}"

    if tag_name not in widget.tag_names():
        weight = "bold" if bold else "normal"
        slant = "italic" if italic else "roman"
        font_tuple = (d_fam, -eff_sz if preview_px else eff_sz, weight, slant)
        cfg: Dict[str, Any] = {
            "font": font_tuple,
            "underline": underline,
            "overstrike": strike,
            "offset": eff_offset,
        }
        if fg_color:
            cfg["foreground"] = fg_color
        widget.tag_configure(tag_name, **cfg)
    return tag_name


def _insert_compiled_ngui_text(
    self,
    widget: legacy.tk.Text,
    insert_pos: str,
    raw_text: str,
    base_tags: Tuple[str, ...] = (),
) -> None:
    """Parse NGUI/Priconne markup in `raw_text` and insert compiled rich text into `widget`."""
    mark_name = f"_compile_ins_{id(widget)}"
    widget.mark_set(mark_name, insert_pos)
    widget.mark_gravity(mark_name, legacy.tk.RIGHT)

    bold = False
    italic = False
    underline = False
    strike = False
    sub_mode = 0
    font_scale = 1.0
    color_stack: List[Tuple[str, Optional[str]]] = []

    def emit_styled_run(chunk: str) -> None:
        if not chunk:
            return
        chunk = chunk.replace("\\n", "\n")
        if not color_stack:
            st = self._get_or_create_compiled_style_tag(
                widget, bold, italic, underline, strike, sub_mode, None, font_scale
            )
            widget.insert(mark_name, chunk, base_tags + (st,))
            return

        top_hex, bot_hex = color_stack[-1]
        if not bot_hex or len(chunk) <= 1:
            st = self._get_or_create_compiled_style_tag(
                widget, bold, italic, underline, strike, sub_mode, top_hex, font_scale
            )
            widget.insert(mark_name, chunk, base_tags + (st,))
            return

        r1, g1, b1 = int(top_hex[1:3], 16), int(top_hex[3:5], 16), int(top_hex[5:7], 16)
        r2, g2, b2 = int(bot_hex[1:3], 16), int(bot_hex[3:5], 16), int(bot_hex[5:7], 16)
        denom = max(1, len(chunk) - 1)
        for idx, ch in enumerate(chunk):
            ratio = idx / denom
            ri = int(round(r1 + (r2 - r1) * ratio))
            gi = int(round(g1 + (g2 - g1) * ratio))
            bi = int(round(b1 + (b2 - b1) * ratio))
            step_hex = f"#{ri:02x}{gi:02x}{bi:02x}"
            st = self._get_or_create_compiled_style_tag(
                widget, bold, italic, underline, strike, sub_mode, step_hex, font_scale
            )
            widget.insert(mark_name, ch, base_tags + (st,))

    last_idx = 0
    try:
        for m in legacy.NGUI_TOKEN_RE.finditer(raw_text):
            if m.start() > last_idx:
                emit_styled_run(raw_text[last_idx:m.start()])

            tok = m.group(0)
            tok_low = tok.lower()

            if m.group(2) is not None:
                ruby_txt = m.group(2).replace("\\n", "\n")
                base_txt = m.group(3)
                emit_styled_run(base_txt)
                if ruby_txt:
                    widget.insert(mark_name, ruby_txt, base_tags + ("compiled_ruby",))
            elif tok_low == "[b]":
                bold = True
            elif tok_low == "[/b]":
                bold = False
            elif tok_low == "[i]":
                italic = True
            elif tok_low == "[/i]":
                italic = False
            elif tok_low == "[u]":
                underline = True
            elif tok_low == "[/u]":
                underline = False
            elif tok_low == "[s]":
                strike = True
            elif tok_low == "[/s]":
                strike = False
            elif tok_low == "[sub]":
                sub_mode = -1
            elif tok_low == "[/sub]":
                sub_mode = 0
            elif tok_low == "[sup]":
                sub_mode = 1
            elif tok_low == "[/sup]":
                sub_mode = 0
            elif tok_low.startswith("<size=") or tok_low.startswith("[size="):
                try:
                    val = tok[6:-1].strip()
                    if val.endswith("%"):
                        font_scale = max(0.5, min(3.0, float(val[:-1]) / 100.0))
                    else:
                        base_d_sz = 23 if getattr(widget, "_preview_px", None) else int(self.prefs.get("dialogue_font_size", 12))
                        font_scale = max(0.5, min(3.0, float(val) / base_d_sz))
                except Exception:
                    font_scale = 1.0
            elif tok_low in ("</size>", "[/size]"):
                font_scale = 1.0
            elif tok_low == "[/]":
                bold = False
                italic = False
                underline = False
                strike = False
                sub_mode = 0
                font_scale = 1.0
            elif tok_low in ("[c]", "[/c]", "[/url]") or tok_low.startswith("[url="):
                pass
            elif tok == "[-]":
                if color_stack:
                    color_stack.pop()
            elif m.group(4) is not None:
                c1 = "#" + m.group(4).lower()[:6]
                c2 = ("#" + m.group(5).lower()[:6]) if m.group(5) else None
                color_stack.append((c1, c2))
            elif tok in ("{playername}", "{0}"):
                widget.insert(mark_name, "{playername}", base_tags + ("compiled_player",))
            else:
                emit_styled_run(tok)

            last_idx = m.end()

        if last_idx < len(raw_text):
            emit_styled_run(raw_text[last_idx:])
    finally:
        try:
            widget.mark_unset(mark_name)
        except Exception:
            pass


def _highlight_ngui_tags(self) -> None:
    """Apply non-destructive syntax coloring to NGUI & Priconne ruby tags."""
    if not self.current_doc and self.var_preview_compiled.get():
        return

    self.txt_dialogue.tag_remove("ngui_tag", "1.0", legacy.tk.END)
    text = self.txt_dialogue.get("1.0", "end-1c")
    for m in legacy.NGUI_TAG_RE.finditer(text):
        self.txt_dialogue.tag_add("ngui_tag", f"1.0 + {m.start()}c", f"1.0 + {m.end()}c")
    self._apply_overflow_highlights(self.txt_dialogue)
    self.txt_dialogue.tag_raise("search_hit")
    try:
        self.txt_dialogue.tag_raise("sel")
    except legacy.tk.TclError:
        pass

    self.txt_continuous.tag_remove("ngui_tag", "1.0", legacy.tk.END)
    if not self.current_doc or not self.current_doc.boxes:
        cont_tx = self.txt_continuous.get("1.0", "end-1c")
        for m in legacy.NGUI_TAG_RE.finditer(cont_tx):
            self.txt_continuous.tag_add("ngui_tag", f"1.0 + {m.start()}c", f"1.0 + {m.end()}c")
    else:
        marks = set(self.txt_continuous.mark_names())
        for i in range(len(self.current_doc.boxes)):
            s_mark = f"box_start_{i}"
            e_mark = f"box_end_{i}"
            if s_mark in marks and e_mark in marks:
                box_tx = self.txt_continuous.get(s_mark, e_mark)
                for m in legacy.NGUI_TAG_RE.finditer(box_tx):
                    self.txt_continuous.tag_add(
                        "ngui_tag",
                        f"{s_mark} + {m.start()}c",
                        f"{s_mark} + {m.end()}c",
                    )
    self.txt_continuous.tag_raise("ngui_tag")
    self.txt_continuous.tag_raise("search_hit")
    try:
        self.txt_continuous.tag_raise("sel")
    except legacy.tk.TclError:
        pass


def _sync_gd_scroll_bounds(self, _event: Optional[legacy.tk.Event] = None) -> None:
    """Keep Game Display canvas width matched to viewport and clamp scrollregion."""
    canvas_w = max(240, self.gd_canvas.winfo_width())
    canvas_h = max(80, self.gd_canvas.winfo_height())

    req_h = self.gd_inner.winfo_reqheight()
    bound_h = max(req_h, canvas_h)
    self.gd_canvas.itemconfigure(self._gd_canvas_win, width=canvas_w, height=bound_h)
    self.gd_canvas.configure(scrollregion=(0, 0, canvas_w, bound_h))

    if req_h <= canvas_h:
        self.gd_canvas.yview_moveto(0.0)


def _on_gd_scrollbar(self, *args: Any) -> None:
    """Scrollbar callback clamped strictly within [0.0, 1.0]."""
    self.gd_canvas.yview(*args)
    top, _ = self.gd_canvas.yview()
    if top < 0.0:
        self.gd_canvas.yview_moveto(0.0)


def _on_gd_mousewheel(self, event: legacy.tk.Event) -> Optional[str]:
    """Smoothly scroll Game Display canvas within bounded upper/lower limits."""
    canvas_h = self.gd_canvas.winfo_height()
    req_h = self.gd_inner.winfo_reqheight()
    if req_h <= canvas_h:
        self.gd_canvas.yview_moveto(0.0)
        return "break"

    delta = -1 if event.delta > 0 else 1
    top, bottom = self.gd_canvas.yview()
    if delta < 0 and top <= 0.0:
        self.gd_canvas.yview_moveto(0.0)
        return "break"
    if delta > 0 and bottom >= 1.0:
        return "break"

    self.gd_canvas.yview_scroll(delta * 2, "units")
    new_top, _ = self.gd_canvas.yview()
    if new_top < 0.0:
        self.gd_canvas.yview_moveto(0.0)
    return "break"


def _auto_resize_dialogue_box(self) -> None:
    """Adjust dialogue editor line height to logical lines (horizontal scroll handles wide wrap='none' lines)."""
    from ui.live_preview import is_split_mode
    content = self.txt_dialogue.get("1.0", "end-1c")
    lines = content.split("\n")
    min_lines = 4 if (self.current_doc and is_split_mode(self)) else 7
    target_lines = max(min_lines, min(32, len(lines) + 1))
    dual = getattr(self, "_dual_view_controller", None)
    if dual is not None and getattr(dual, "active", False) and not getattr(self, "is_box0_active", False):
        src_widget = getattr(dual, "source_text", None)
        if src_widget is not None and src_widget.winfo_exists():
            src_lines = src_widget.get("1.0", "end-1c").split("\n")
            target_lines = max(target_lines, min(32, len(src_lines) + 1))
    self.txt_dialogue.configure(height=target_lines)
    if dual is not None and hasattr(dual, "_sync_geometry_parity"):
        dual._sync_geometry_parity()
    self.gd_inner.update_idletasks()
    self._sync_gd_scroll_bounds()


def _highlight_active_card_header(self, active_idx: int) -> None:
    """Highlight the header background of the active card in Continuous View."""
    t = self.theme
    if not hasattr(self, "_card_widgets"):
        return
    for b_idx, card_info in self._card_widgets.items():
        hdr = card_info.get("hdr")
        if not hdr or not hdr.winfo_exists():
            continue
        is_active = (b_idx == active_idx)
        if b_idx == -1:
            bg_col = t["highlight_bg"] if is_active else ("#dfd1f5" if self._is_light_theme() else "#2d1d29")
        else:
            bg_col = t["highlight_bg"] if is_active else t["bg_panel"]
        try:
            hdr.configure(bg=bg_col)
            for child in hdr.winfo_children():
                if isinstance(child, (legacy.tk.Label, legacy.tk.Frame)):
                    child.configure(bg=bg_col)
        except Exception:
            pass


def _highlight_ngui_tags_for_widget(self, w: legacy.tk.Text) -> None:
    """Syntax-color NGUI tags and pixel-calibrated overflow within a specific Text widget."""
    if not w.winfo_exists():
        return
    if not self.current_doc and self.var_preview_compiled.get():
        self._apply_overflow_highlights(w)
        return
    w.tag_remove("ngui_tag", "1.0", legacy.tk.END)
    tx = w.get("1.0", "end-1c")
    for m in legacy.NGUI_TAG_RE.finditer(tx):
        w.tag_add("ngui_tag", f"1.0 + {m.start()}c", f"1.0 + {m.end()}c")
    self._apply_overflow_highlights(w)
    if w is self.txt_dialogue:
        self._raise_dialogue_tags(w)
    else:
        available = w.tag_names()
        for tag in ("ngui_tag", "search_hit", "sel"):
            if tag in available:
                w.tag_raise(tag)


def _get_dialogue_measure_font(self) -> legacy.tkfont.Font:
    """Return a cached tkfont.Font matching the active dialogue editor font."""
    d_fam, d_weight = self._resolve_active_dialogue_font_parts()
    d_sz = self.dialogue_font_size
    weight = d_weight or "normal"
    cached = getattr(self, "_dialogue_measure_font", None)
    if cached is None:
        cached = legacy.tkfont.Font(root=self, family=d_fam, size=d_sz, weight=weight)
        self._dialogue_measure_font = cached
    else:
        try:
            if (
                cached.cget("family") != d_fam
                or int(cached.cget("size")) != d_sz
                or cached.cget("weight") != weight
            ):
                cached.configure(family=d_fam, size=d_sz, weight=weight)
        except Exception:
            cached = legacy.tkfont.Font(root=self, family=d_fam, size=d_sz, weight=weight)
            self._dialogue_measure_font = cached
    return cached


def _get_ruler_measure_font(self) -> legacy.tkfont.Font:
    """Return the active dialogue measurement font so 54d ruler/overflow/cards align 1:1 (BUG-NEW-01)."""
    return self._get_dialogue_measure_font()


def _get_tier_reference_widths(self) -> Dict[int, int]:
    """Return empirical auto-resize tier pixel boundaries {54, 59, 66, 74} for the active dialogue font."""
    rf = self._get_ruler_measure_font()
    return legacy.compute_tier_reference_widths(rf.measure)


def _get_54d_reference_safe_w(self) -> int:
    """Return canonical 54 digit-width pixel boundary calibrated to the active dialogue font."""
    return self._get_tier_reference_widths()[legacy.DIALOGUE_MAX_DIGITS]
