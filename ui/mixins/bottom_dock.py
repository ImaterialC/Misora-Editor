"""Unified Bottom Dock composition and controller (PA-02a)."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from pathlib import Path
from typing import Any
import weakref

from core.raw_text_snapshot import (
    build_restore_snapshot,
    format_snapshot_clean_text,
    original_for_current_index,
    transform_raw_text,
)
from core.undo_journal import BoxSnapshotReplaceDelta
from ui.legacy_seam import is_alt_modifier, resolve_legacy_callable, resolve_legacy_symbol
from ui.ruby_view import RubyCanvasView
from ui.theme_utils import (
    HEX_COLOR_RE,
    _ensure_wcag_fg,
    best_contrast_fg,
    get_text_selection_palette,
    wcag_relative_luminance,
)


def _compute_readonly_tint(bg_hex: str) -> str:
    """Return a subtle read-only background tint distinguishable from editable bg_editor."""
    if not HEX_COLOR_RE.match(str(bg_hex or "")):
        return bg_hex
    delta = 8 if wcag_relative_luminance(bg_hex) < 0.179 else -8
    r = max(0, min(255, int(bg_hex[1:3], 16) + delta))
    g = max(0, min(255, int(bg_hex[3:5], 16) + delta))
    b = max(0, min(255, int(bg_hex[5:7], 16) + delta))
    return f"#{r:02x}{g:02x}{b:02x}"


class BottomDockMixin:
    def _build_bottom_dock(
        self, bottom_view: tk.Frame, t: dict[str, Any], d_font_tuple: Any,
        r_sz: int, u_sz: int, _legacy_best_contrast_fg: Any,
        _legacy_create_tooltip: Any,
    ) -> None:
        """Build all four Bottom Dock tabs; PanelsMixin remains the composition point."""
        # The caller (PanelsMixin._build_main_panels) owns bottom_view and its PanedWindow slot.
        self.bottom_tab_bar = self._tag_role(tk.Frame(bottom_view, bg=t["bg_panel"]), "panel")
        self.bottom_tab_bar.pack(fill="x", padx=8, pady=(4, 0))

        self.btn_tab_quick_edit = tk.Button(
            self.bottom_tab_bar,
            text="Quick Edit",
            font=("Segoe UI", max(8, u_sz - 1), "bold"),
            relief="flat",
            bd=0,
            padx=10,
            pady=3,
            cursor="hand2",
            command=lambda: self._switch_bottom_tab("quick_edit"),
        )
        _legacy_create_tooltip(self.btn_tab_quick_edit, "Quick Edit — Edit active segment text without changing raw command layout")

        self.btn_tab_raw_commands = tk.Button(
            self.bottom_tab_bar,
            text="Raw Commands",
            font=("Segoe UI", max(8, u_sz - 1), "bold"),
            relief="flat",
            bd=0,
            padx=10,
            pady=3,
            cursor="hand2",
            command=lambda: self._switch_bottom_tab("raw"),
        )
        self.btn_tab_raw_commands.pack(side="left", padx=(0, 4))
        _legacy_create_tooltip(self.btn_tab_raw_commands, "Raw Commands — Inspect or edit low-level binary/v2 command arguments")

        self.btn_tab_raw_text = tk.Button(
            self.bottom_tab_bar, text="Raw Text",
            font=("Segoe UI", max(8, u_sz - 1), "bold"),
            relief="flat", bd=0, padx=10, pady=3, cursor="hand2",
            command=lambda: self._switch_bottom_tab("raw_text"),
        )
        self.btn_tab_raw_text.pack(side="left", padx=(0, 4))
        _legacy_create_tooltip(self.btn_tab_raw_text, "Raw Text — Inspect the original Dialogue Box actor and dialogue snapshot")

        self.btn_tab_quick_edit.pack(side="left", padx=(0, 4))
        self.btn_tab_debug_console = tk.Button(
            self.bottom_tab_bar, text="Log",
            font=("Segoe UI", max(8, u_sz - 1), "bold"),
            relief="flat", bd=0, padx=10, pady=3, cursor="hand2",
            command=lambda: self._switch_bottom_tab("debug_console"),
        )
        self.btn_tab_debug_console.pack(side="left", padx=(0, 4))
        _legacy_create_tooltip(self.btn_tab_debug_console, "Log — View application diagnostics")

        # Quick Edit Tab Body (Q-22 unified single-box surface parity with Dialogue Editor; zero ruler / red overflow)
        self.tab_quick_edit_frame = self._tag_role(tk.Frame(bottom_view, bg=t["bg_panel"]), "panel")
        qe_header = self._tag_role(tk.Frame(self.tab_quick_edit_frame, bg=t["bg_panel"]), "panel")
        qe_header.pack(fill="x", padx=8, pady=(4, 2))
        self.lbl_qe_title = self._tag_role(
            tk.Label(qe_header, text="Quick Edit", font=("Segoe UI", u_sz, "bold"), bg=t["bg_panel"], fg=t["fg_muted"]),
            "label_muted",
        )
        self.lbl_qe_title.pack(side="left")

        self.lbl_qe_segs_badge = tk.Label(
            qe_header,
            text="",
            font=("Segoe UI", max(8, u_sz - 1), "bold"),
            fg=t["fg_muted"],
            bg=t["bg_panel"],
            anchor="e",
        )
        self.lbl_qe_segs_badge.pack(side="right", padx=(0, 6))

        self.qe_body_wrap = self._tag_role(tk.Frame(self.tab_quick_edit_frame, bg=t["bg_panel"]), "panel")
        self.qe_body_wrap.pack(fill="both", expand=True, padx=8, pady=(0, 6))

        qe_editor_fg = _ensure_wcag_fg(
            t["fg_text"], t["bg_editor"], "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=_legacy_best_contrast_fg
        )
        qe_hl_fg = _ensure_wcag_fg(
            t["fg_text"], t["highlight_bg"], "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=_legacy_best_contrast_fg
        )
        self.qe_scroll_y = ttk.Scrollbar(self.qe_body_wrap, orient="vertical")
        self.qe_scroll_x = ttk.Scrollbar(self.qe_body_wrap, orient="horizontal")
        self.txt_quick_edit = tk.Text(
            self.qe_body_wrap,
            wrap="none",
            undo=False,
            exportselection=False,
            font=d_font_tuple,
            bg=t["bg_editor"],
            fg=qe_editor_fg,
            insertbackground=t["misora_pink"],
            selectbackground=t["highlight_bg"],
            selectforeground=qe_hl_fg,
            bd=1,
            relief="solid",
            highlightthickness=0,
            padx=8,
            pady=4,
            state="normal",
            xscrollcommand=self.qe_scroll_x.set,
            yscrollcommand=self.qe_scroll_y.set,
        )
        self.qe_scroll_y.config(command=self.txt_quick_edit.yview)
        self.qe_scroll_x.config(command=self.txt_quick_edit.xview)

        self.lbl_qe_placeholder = tk.Label(
            self.qe_body_wrap,
            text="Select a dialogue box to edit",
            font=("Segoe UI", u_sz),
            fg=t["fg_muted"],
            bg=t["bg_panel"],
            anchor="center",
        )
        self.lbl_qe_placeholder.pack(fill="both", expand=True)

        self._install_shortcuts_bindtag(self.txt_quick_edit)
        self.txt_quick_edit.bind("<KeyRelease>", lambda _e: self._on_quick_edit_changed())
        self.txt_quick_edit.bind("<<Paste>>", lambda _e: self.after_idle(self._on_quick_edit_changed))
        self.txt_quick_edit.bind("<<Cut>>", lambda _e: self.after_idle(self._on_quick_edit_changed))
        self.txt_quick_edit.bind("<FocusOut>", self._on_quick_edit_focus_out)
        self.txt_quick_edit.bind("<Control-z>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_undo())
        self.txt_quick_edit.bind("<Control-y>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_redo())
        self.txt_quick_edit.bind("<Control-Shift-Z>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_redo())
        self.txt_quick_edit.bind("<Control-Shift-z>", lambda e: None if is_alt_modifier(getattr(e, "state", 0)) else self._shortcut_redo())
        self._qe_seg_widgets: list[tk.Text] = []

        # Raw Commands Tab Body (preserves lbl_raw_title == "Raw Commands" & S19 Edit Raw v2)
        self.tab_raw_frame = self._tag_role(tk.Frame(bottom_view, bg=t["bg_panel"]), "panel")
        raw_header = self._tag_role(tk.Frame(self.tab_raw_frame, bg=t["bg_panel"]), "panel")
        raw_header.pack(fill="x", padx=8, pady=4)
        self._raw_edit_mode: bool = False
        self.lbl_raw_title = self._tag_role(
            tk.Label(raw_header, text="Raw Commands", font=("Segoe UI", u_sz, "bold"), bg=t["bg_panel"], fg=t["fg_muted"]),
            "label_muted"
        )
        self.lbl_raw_title.pack(side="left")

        self.btn_edit_raw = self._tag_role(
            tk.Button(
                raw_header,
                text="Edit Raw (v2)",
                font=("Segoe UI", max(8, u_sz - 1)),
                relief="flat",
                bd=0,
                padx=8,
                pady=2,
                cursor="hand2",
                command=self.on_enter_raw_edit_mode,
                state="disabled",
            ),
            "ribbon_btn",
        )
        self.btn_edit_raw.pack(side="right", padx=(4, 0))
        _legacy_create_tooltip(self.btn_edit_raw, "Edit whole file as lossless v2 Raw Commands (S19)")

        self.btn_cancel_raw = self._tag_role(
            tk.Button(
                raw_header,
                text="Revert / Cancel",
                font=("Segoe UI", max(8, u_sz - 1)),
                relief="flat",
                bd=0,
                padx=8,
                pady=2,
                cursor="hand2",
                command=self.on_cancel_raw_edit_mode,
            ),
            "ribbon_btn",
        )
        _legacy_create_tooltip(self.btn_cancel_raw, "Discard Raw Commands edits and return to read-only view")

        self.btn_apply_raw = self._tag_role(
            tk.Button(
                raw_header,
                text="Apply Raw",
                font=("Segoe UI", max(8, u_sz - 1), "bold"),
                relief="flat",
                bd=0,
                padx=8,
                pady=2,
                cursor="hand2",
                command=self.on_apply_raw_commands,
            ),
            "ribbon_primary_btn",
        )
        _legacy_create_tooltip(self.btn_apply_raw, "Validate and apply Raw Commands v2 edits to workspace")

        raw_container = self._tag_role(tk.Frame(self.tab_raw_frame, bg=t["bg_panel"]), "panel")
        raw_container.pack(fill="both", expand=True, padx=8, pady=(0, 6))

        raw_scroll_y = ttk.Scrollbar(raw_container, orient="vertical")
        raw_scroll_y.pack(side="right", fill="y")
        raw_scroll_x = ttk.Scrollbar(raw_container, orient="horizontal")
        raw_scroll_x.pack(side="bottom", fill="x")

        self.txt_raw = tk.Text(
            raw_container,
            wrap="none",
            state="disabled",
            exportselection=False,
            font=("Consolas", r_sz),
            bg=self._shift_hex(t["bg_editor"], -6),
            fg=t["fg_muted"],
            insertbackground=t["misora_pink"],
            padx=8,
            pady=6,
            bd=1,
            relief="solid",
            yscrollcommand=raw_scroll_y.set,
            xscrollcommand=raw_scroll_x.set
        )
        self.txt_raw.pack(fill="both", expand=True)
        raw_scroll_y.config(command=self.txt_raw.yview)
        raw_scroll_x.config(command=self.txt_raw.xview)
        # Raw Text is a session-only, read-only Tier-1 snapshot surface.
        self.tab_raw_text_frame = self._tag_role(tk.Frame(bottom_view, bg=t["bg_panel"]), "panel")
        raw_text_header = self._tag_role(tk.Frame(self.tab_raw_text_frame, bg=t["bg_panel"]), "panel")
        raw_text_header.pack(fill="x", padx=8, pady=(4, 2))
        self.lbl_raw_text_title = self._tag_role(
            tk.Label(
                raw_text_header, text="Raw Text — Original Dialogue Box Snapshot",
                font=("Segoe UI", u_sz, "bold"), bg=t["bg_panel"], fg=t["fg_muted"],
            ),
            "label_muted",
        )
        self.lbl_raw_text_title.pack(side="left")
        readonly_bg = _compute_readonly_tint(t["bg_editor"])
        readonly_fg = _ensure_wcag_fg(
            t["fg_text"], readonly_bg, "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=_legacy_best_contrast_fg
        )
        self.raw_text_body = tk.Frame(self.tab_raw_text_frame, bg=readonly_bg, bd=1, relief="solid")
        self.raw_text_body.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        self.txt_raw_text = tk.Text(
            self.raw_text_body, wrap="word", state="disabled", font=d_font_tuple,
            bg=readonly_bg, fg=readonly_fg, padx=8, pady=6,
            bd=0, relief="flat", exportselection=False,
        )
        raw_text_scroll = ttk.Scrollbar(self.raw_text_body, orient="vertical", command=self.txt_raw_text.yview)
        self._raw_text_scroll = raw_text_scroll
        self.txt_raw_text.configure(yscrollcommand=raw_text_scroll.set)
        self.txt_raw_text.pack(side="left", fill="both", expand=True)
        raw_text_scroll.pack(side="right", fill="y")

        _app_ref = weakref.ref(self)

        def _copy_raw_ruby(txt: str, _ref=_app_ref) -> None:
            host = _ref()
            if host is not None and callable(getattr(host, "safe_clipboard_set", None)):
                host.safe_clipboard_set(txt)

        self.raw_text_ruby_view = RubyCanvasView(
            self.raw_text_body,
            copy_callback=_copy_raw_ruby,
            bg=readonly_bg,
            fg=readonly_fg,
            ruby_fg=t["fg_muted"],
            select_bg=t["highlight_bg"],
            select_fg=_ensure_wcag_fg(
                t["fg_text"], t["highlight_bg"], "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=_legacy_best_contrast_fg
            ),
            border_col=t["border"],
            base_font_spec=d_font_tuple,
        )
        self._raw_text_current_original = None
        self._mecab_raw_text_gen = 0
        self._mecab_raw_text_inflight = None

        # The controller starts after AUDIT-007 session restore, never per-file.
        self.tab_debug_console_frame = self._tag_role(tk.Frame(bottom_view, bg=t["bg_panel"]), "panel")
        from ui.dialogs.debug_console import DebugConsoleController, DebugConsoleView
        self._debug_console_controller = DebugConsoleController(
            self, self.logger, getattr(self.logger, "log_file_path", None),
        )
        self.debug_console_view = DebugConsoleView(
            self.tab_debug_console_frame, self._debug_console_controller, is_popout=False,
        )
        self.debug_console_view.pack(fill="both", expand=True)
        self._debug_console_controller.attach(self.debug_console_view)

        # Unified contextual right control bar on bottom_tab_bar (left-to-right):
        #   Raw Text (Dual OFF):               [MeCab]  [↺]  |  [v/^]
        #   Raw Commands & Quick Edit (OFF):            [↺]  |  [v/^]
        #   Raw Commands & Quick Edit (ON):    [MeCab]  [↺]  |  [v/^]
        #   Log (Dual OFF or ON):              [↗ Pop-out]   |  [v/^]
        self.btn_restore_dialogue_box = ttk.Button(
            self.bottom_tab_bar, text="↺", width=3,
            command=self._restore_raw_text_dialogue_box, style="Small.TButton",
        )
        self._raw_text_restore_tooltip = _legacy_create_tooltip(
            self.btn_restore_dialogue_box,
            "Restore Dialogue Box — Restore the original actor and dialogue as one undoable edit",
            delay_ms=350,
        )
        self.var_raw_text_transform = tk.StringVar(self, value="Original")
        self._mecab_transform_trace_id = self.var_raw_text_transform.trace_add(
            "write", self._on_raw_text_transform_var_changed
        )
        self.btn_raw_text_mecab = tk.Button(
            self.bottom_tab_bar,
            text="MeCab",
            font=("Segoe UI", max(8, u_sz - 1), "bold"),
            relief="flat",
            bd=1,
            highlightthickness=0,
            padx=7,
            pady=2,
            cursor="hand2",
            command=self._toggle_raw_text_mecab,
        )
        self.cmb_raw_text_transform = self.btn_raw_text_mecab
        self._raw_text_mecab_tooltip = _legacy_create_tooltip(
            self.btn_raw_text_mecab,
            "MeCab — Toggle render-only Japanese word spacing (currently OFF)",
            delay_ms=350,
        )
        self.bottom_dock_ctrl_sep = tk.Frame(
            self.bottom_tab_bar, width=1, height=16, bg=t["border"], bd=0, highlightthickness=0,
        )
        self.btn_bottom_collapse = ttk.Button(
            self.bottom_tab_bar, text="v", style="Small.TButton", width=2,
            command=self._toggle_bottom_dock,
        )
        self._bottom_collapse_tooltip = _legacy_create_tooltip(
            self.btn_bottom_collapse, "Collapse Bottom Dock", delay_ms=350,
        )
        self.btn_debug_popout = ttk.Button(
            self.bottom_tab_bar, text="↗ Pop-out", style="Small.TButton",
            command=self._open_debug_console_popout,
        )
        _legacy_create_tooltip(
            self.btn_debug_popout,
            "Pop out the Log; activate it to open or focus the separate window",
            delay_ms=350,
        )

        self._bottom_dock_collapsed = False
        self._switch_bottom_tab("raw", flush=False)
        self._update_quick_edit_tab_visibility()
        self._sync_raw_text_mecab_button()
        self._sync_bottom_dock_right_controls()

    def _on_raw_text_transform_var_changed(self, *_args: Any) -> None:
        """Unified single trace for var_raw_text_transform changes (toggle button or programmatic .set())."""
        if getattr(self, "_destroyed", False):
            return
        var = getattr(self, "var_raw_text_transform", None)
        is_mecab = str(var.get() if var is not None else "Original").strip().lower() == "mecab"
        # The Preview fast path need not cross into Tcl to query the transform.
        self._preview_mecab_enabled = is_mecab
        self._mecab_last_surfaced_error = None
        runtime = getattr(self, "_mecab_runtime", None)
        if not is_mecab:
            vars(self).pop("_preview_mecab_pending", None)
            self._mecab_raw_text_inflight = None
            self._mecab_raw_text_gen = int(getattr(self, "_mecab_raw_text_gen", 0)) + 1
            if runtime is not None and callable(getattr(runtime, "stop_worker", None)):
                try:
                    runtime.stop_worker(reason="MeCab disabled")
                except Exception:
                    pass
        self._sync_raw_text_mecab_button()
        self._refresh_raw_text_panel()
        from ui.live_preview import refresh_mecab
        refresh_mecab(self)
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None and not getattr(dual, "destroyed", False):
            all_script = bool(getattr(getattr(self, "var_continuous_view", None), "get", lambda: False)())
            if getattr(dual, "active", False) and all_script and hasattr(dual, "_sync_pool_cards"):
                dual._sync_pool_cards()

    def _toggle_raw_text_mecab(self) -> None:
        """Toggle render-only MeCab transform between OFF ('Original') and ON ('MeCab')."""
        var = getattr(self, "var_raw_text_transform", None)
        if var is not None:
            current = str(var.get() or "Original").strip().lower()
            var.set("Original" if current == "mecab" else "MeCab")
        if getattr(self, "_mecab_transform_trace_id", None) is None:
            self._sync_raw_text_mecab_button()
            self._refresh_raw_text_panel()

    def _sync_raw_text_mecab_button(self) -> None:
        """Sync MeCab toggle button styling and tooltip with var_raw_text_transform."""
        btn = getattr(self, "btn_raw_text_mecab", None) or getattr(self, "cmb_raw_text_transform", None)
        if btn is None:
            return
        try:
            if not btn.winfo_exists():
                return
        except Exception:
            return
        var = getattr(self, "var_raw_text_transform", None)
        is_on = str(var.get() if var is not None else "Original").strip().lower() == "mecab"
        legacy_best = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        theme = getattr(self, "theme", {}) or {}
        from ui.theme_utils import action_colors
        active_bg = action_colors(theme)[0]
        panel_bg = theme.get("bg_panel", "#ffffff")
        bg = active_bg if is_on else panel_bg
        fg = (
            legacy_best(active_bg)
            if is_on
            else _ensure_wcag_fg(
                theme.get("fg_text", "#221833"), panel_bg, "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=legacy_best
            )
        )
        try:
            btn.configure(
                text="MeCab",
                relief="sunken" if is_on else "flat",
                bg=bg,
                fg=fg,
                activebackground=active_bg if is_on else theme.get("highlight_bg", panel_bg),
                activeforeground=fg,
            )
        except Exception:
            pass
        tooltip = getattr(btn, "_tooltip", None) or getattr(self, "_raw_text_mecab_tooltip", None)
        if tooltip is not None and hasattr(tooltip, "set_text"):
            tooltip.set_text(
                "MeCab — Render-only Japanese furigana / tokenization is ON (click to disable)"
                if is_on else
                "MeCab — Toggle render-only Japanese furigana / tokenization (currently OFF)"
            )

    def _sync_bottom_dock_right_controls(self) -> None:
        """Keep [v/^] far-most right, | divider left of it, and contextual [Pop-out] / [MeCab] [↺] left of |."""
        active_tab = getattr(self, "_bottom_tab", "raw")
        dual = getattr(self, "_dual_view_controller", None)
        dual_active = bool(dual is not None and getattr(dual, "active", False))
        show_popout = active_tab == "debug_console"
        show_restore = active_tab in ("raw", "quick_edit", "raw_text")
        show_mecab = (
            (active_tab == "raw_text" and not dual_active)
            or (dual_active and active_tab in ("raw", "quick_edit"))
        )
        show_sep = show_popout or show_restore or show_mecab

        btn_restore = getattr(self, "btn_restore_dialogue_box", None)
        btn_mecab = getattr(self, "btn_raw_text_mecab", None) or getattr(self, "cmb_raw_text_transform", None)
        sep = getattr(self, "bottom_dock_ctrl_sep", None)
        btn_collapse = getattr(self, "btn_bottom_collapse", None)
        btn_popout = getattr(self, "btn_debug_popout", None)

        for widget in (btn_restore, btn_mecab, sep, btn_collapse, btn_popout):
            if widget is None:
                continue
            try:
                if widget.winfo_exists() and widget.winfo_manager() == "pack":
                    widget.pack_forget()
            except Exception:
                pass

        # Pack right-to-left: [v/^] always stays at the far-most right corner, with | immediately to its left.
        try:
            if btn_collapse is not None and btn_collapse.winfo_exists():
                btn_collapse.pack(side="right", padx=(2, 2))
            if show_sep and sep is not None and sep.winfo_exists():
                sep.pack(side="right", fill="y", padx=(8, 8), pady=3)
            if show_popout and btn_popout is not None and btn_popout.winfo_exists():
                btn_popout.pack(side="right", padx=(2, 2))
            if show_restore and btn_restore is not None and btn_restore.winfo_exists():
                btn_restore.pack(side="right", padx=(2, 0))
            if show_mecab and btn_mecab is not None and btn_mecab.winfo_exists():
                btn_mecab.pack(side="right", padx=(0, 4))
        except Exception:
            pass
    def _update_bottom_tab_styles(self) -> None:
        if not hasattr(self, "btn_tab_raw_commands"):
            return
        legacy_best = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        theme = self.theme
        from ui.theme_utils import action_colors
        active_bg = action_colors(theme)[0]
        active_fg = legacy_best(active_bg)
        normal_bg = theme["bg_panel"]
        normal_fg = _ensure_wcag_fg(
            theme["fg_text"], normal_bg, "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=legacy_best
        )
        active_tab = getattr(self, "_bottom_tab", "raw")
        buttons = {
            "raw": getattr(self, "btn_tab_raw_commands", None),
            "raw_text": getattr(self, "btn_tab_raw_text", None),
            "quick_edit": getattr(self, "btn_tab_quick_edit", None),
            "debug_console": getattr(self, "btn_tab_debug_console", None),
        }
        for key, button in buttons.items():
            if button is not None:
                try:
                    button.configure(bg=active_bg if key == active_tab else normal_bg,
                                     fg=active_fg if key == active_tab else normal_fg)
                except Exception:
                    pass
        sep = getattr(self, "bottom_dock_ctrl_sep", None)
        if sep is not None:
            try:
                if sep.winfo_exists():
                    sep.configure(bg=theme["border"])
            except Exception:
                pass
        self._sync_raw_text_mecab_button()
        for name in ("qe_body_wrap", "lbl_qe_placeholder", "lbl_qe_segs_badge"):
            widget = getattr(self, name, None)
            if widget is not None:
                try:
                    if widget.winfo_exists():
                        kwargs = {"bg": theme["bg_panel"]}
                        if name != "qe_body_wrap":
                            kwargs["fg"] = theme["fg_muted"]
                        widget.configure(**kwargs)
                except Exception:
                    pass
        sel_pal = get_text_selection_palette(theme)
        widget = getattr(self, "txt_quick_edit", None)
        if widget is not None:
            try:
                if widget.winfo_exists():
                    widget.configure(
                        bg=theme["bg_editor"],
                        fg=_ensure_wcag_fg(
                            theme["fg_text"], theme["bg_editor"], "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=legacy_best
                        ),
                        insertbackground=theme["misora_pink"],
                        selectbackground=sel_pal["bg"],
                        selectforeground=sel_pal["fg"],
                        inactiveselectbackground=sel_pal["inactive_bg"],
                    )
            except Exception:
                pass

        raw_text = getattr(self, "txt_raw_text", None)
        if raw_text is not None:
            try:
                if raw_text.winfo_exists():
                    readonly_bg = _compute_readonly_tint(theme["bg_editor"])
                    raw_text_body = getattr(self, "raw_text_body", None)
                    if raw_text_body is not None and raw_text_body.winfo_exists():
                        raw_text_body.configure(bg=readonly_bg)
                    raw_fg = _ensure_wcag_fg(
                        theme["fg_text"], readonly_bg, "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=legacy_best
                    )
                    raw_text.configure(
                        bg=readonly_bg,
                        fg=raw_fg,
                        insertbackground=theme["misora_pink"],
                        selectbackground=sel_pal["bg"],
                        selectforeground=sel_pal["fg"],
                        inactiveselectbackground=sel_pal["inactive_bg"],
                    )
                    get_font = getattr(self, "_get_dialogue_font_tuple", None)
                    font_spec = get_font(getattr(self, "dialogue_font_size", 10)) if callable(get_font) else raw_text.cget("font")
                    if callable(get_font):
                        raw_text.configure(font=font_spec)
                    ruby_view = getattr(self, "raw_text_ruby_view", None)
                    if ruby_view is not None and ruby_view.winfo_exists():
                        ruby_view.apply_theme(
                            bg=readonly_bg,
                            fg=raw_fg,
                            ruby_fg=theme["fg_muted"],
                            select_bg=sel_pal["bg"],
                            select_fg=sel_pal["fg"],
                            inactive_select_bg=sel_pal["inactive_bg"],
                            border_col=theme["border"],
                            base_font_spec=font_spec,
                        )
            except Exception:
                pass

        console_controller = getattr(self, "_debug_console_controller", None)
        apply_controller_theme = getattr(console_controller, "apply_theme", None)
        if callable(apply_controller_theme):
            try:
                apply_controller_theme(theme)
            except Exception:
                pass
        else:
            console_view = getattr(self, "debug_console_view", None)
            apply_console_theme = getattr(console_view, "apply_theme", None)
            if callable(apply_console_theme):
                try:
                    apply_console_theme(theme)
                except Exception:
                    pass

    def _switch_bottom_tab(self, tab_name: str, flush: bool = True) -> None:
        """Switch among Raw Commands, Raw Text, Quick Edit, and Debug Console."""
        dual = getattr(self, "_dual_view_controller", None)
        if tab_name == "raw_text" and dual is not None and getattr(dual, "active", False):
            tab_name = "raw"
        allowed = {"raw", "raw_text", "quick_edit", "debug_console"}
        target = tab_name if tab_name in allowed else "raw"
        previous = getattr(self, "_bottom_tab", "raw")
        if flush and previous == "quick_edit" and target != "quick_edit":
            if self._flush_quick_edit_session() is False:
                return
        if previous == "raw" and target != "raw" and getattr(self, "_raw_edit_mode", False):
            self._exit_raw_edit_mode(refresh=True)

        self._bottom_tab = target
        if getattr(self, "_bottom_dock_collapsed", False):
            self._toggle_bottom_dock()
        frames = {
            "raw": getattr(self, "tab_raw_frame", None),
            "raw_text": getattr(self, "tab_raw_text_frame", None),
            "quick_edit": getattr(self, "tab_quick_edit_frame", None),
            "debug_console": getattr(self, "tab_debug_console_frame", None),
        }
        for key, frame in frames.items():
            if frame is None:
                continue
            try:
                if key == target:
                    if not self._is_widget_packed(frame):
                        frame.pack(fill="both", expand=True)
                elif self._is_widget_packed(frame):
                    frame.pack_forget()
            except Exception:
                pass
        if target == "quick_edit":
            self._refresh_quick_edit_pane(force=True)
        elif target == "raw_text":
            self._refresh_raw_text_panel()
        elif target == "debug_console":
            controller = getattr(self, "_debug_console_controller", None)
            if controller is not None:
                controller._broadcast()
        self._update_bottom_tab_styles()
        self._suppress_qe_mode_sync = True
        try:
            self._update_quick_edit_tab_visibility()
        finally:
            self._suppress_qe_mode_sync = False
        sync_right = getattr(self, "_sync_bottom_dock_right_controls", None)
        if callable(sync_right):
            sync_right()

    def _update_quick_edit_tab_visibility(self) -> None:
        """Hide Quick Edit tab in Dialogue mode; when leaving All Script, switch away from orphaned Quick Edit."""
        button = getattr(self, "btn_tab_quick_edit", None)
        if button is None:
            return
        continuous = bool(getattr(getattr(self, "var_continuous_view", None), "get", lambda: False)())
        hid_visible_tab = False
        try:
            manager = button.winfo_manager()
            if continuous and not manager:
                debug_button = getattr(self, "btn_tab_debug_console", None)
                if debug_button is not None and debug_button.winfo_manager():
                    button.pack(side="left", padx=(0, 4), before=debug_button)
                else:
                    button.pack(side="left", padx=(0, 4))
            elif not continuous and manager:
                button.pack_forget()
                hid_visible_tab = True
        except Exception:
            pass
        if (
            hid_visible_tab
            and not getattr(self, "_suppress_qe_mode_sync", False)
            and getattr(self, "_bottom_tab", "raw") == "quick_edit"
        ):
            switch = getattr(self, "_switch_bottom_tab", None)
            if callable(switch):
                switch("raw", flush=True)

    def _toggle_bottom_dock(self) -> None:
        """Collapse/reopen dock content while keeping its tab bar and toggle reachable."""
        paned = getattr(self, "v_paned", None)
        dock = getattr(self, "bottom_view", None)
        if paned is None or dock is None:
            return
        collapsed = not bool(getattr(self, "_bottom_dock_collapsed", False))
        frames = (
            getattr(self, "tab_raw_frame", None),
            getattr(self, "tab_raw_text_frame", None),
            getattr(self, "tab_quick_edit_frame", None),
            getattr(self, "tab_debug_console_frame", None),
        )
        try:
            if collapsed:
                for frame in frames:
                    if frame is not None and self._is_widget_packed(frame):
                        frame.pack_forget()
                # Keep bottom_view (and bottom_tab_bar) in the PanedWindow so
                # the same button remains available to expand the dock again.
                paned.paneconfigure(dock, minsize=32, height=32, stretch="never")
                self.btn_bottom_collapse.configure(text="^")
            else:
                paned.paneconfigure(dock, minsize=80, height=200, stretch="never")
                active_frame = {
                    "raw": getattr(self, "tab_raw_frame", None),
                    "raw_text": getattr(self, "tab_raw_text_frame", None),
                    "quick_edit": getattr(self, "tab_quick_edit_frame", None),
                    "debug_console": getattr(self, "tab_debug_console_frame", None),
                }.get(getattr(self, "_bottom_tab", "raw"))
                if active_frame is not None and not self._is_widget_packed(active_frame):
                    active_frame.pack(fill="both", expand=True)
                self.btn_bottom_collapse.configure(text="v")
            self._bottom_dock_collapsed = collapsed
            tooltip = getattr(self.btn_bottom_collapse, "_tooltip", None) or getattr(
                self, "_bottom_collapse_tooltip", None
            )
            if tooltip is not None and hasattr(tooltip, "set_text"):
                tooltip.set_text("Expand Bottom Dock" if collapsed else "Collapse Bottom Dock")
            sync_right = getattr(self, "_sync_bottom_dock_right_controls", None)
            if callable(sync_right):
                sync_right()
            if not collapsed and getattr(self, "_bottom_tab", "raw") == "raw_text":
                self._refresh_raw_text_panel()
        except Exception:
            self._bottom_dock_collapsed = not collapsed

    def _open_debug_console_popout(self) -> Any:
        """Open or focus the Debug Console's detachable view."""
        controller = getattr(self, "_debug_console_controller", None)
        if controller is None:
            return None
        try:
            return controller.open_popout(self.winfo_toplevel())
        except Exception:
            return None

    def _current_raw_text_original(self):
        if not getattr(self, "current_doc", None) or getattr(self, "is_box0_active", False):
            return None
        path = getattr(self, "current_file_path", None)
        if path is None:
            return None
        key = self._find_open_doc_key(path) if hasattr(self, "_find_open_doc_key") else Path(path).resolve()
        entry = getattr(self, "open_documents", {}).get(key)
        if not isinstance(entry, dict):
            return None
        snapshot = entry.get("raw_text_snapshot")
        if snapshot is None:
            return None
        return original_for_current_index(snapshot, self.current_doc, int(getattr(self, "current_box_idx", -1)))

    def _set_raw_text_body_mode(self, mode: str) -> None:
        """Switch Raw Text body safely between 'text' (txt_raw_text) and 'ruby' (RubyCanvasView)."""
        txt = getattr(self, "txt_raw_text", None)
        scroll = getattr(self, "_raw_text_scroll", None)
        ruby = getattr(self, "raw_text_ruby_view", None)
        try:
            if mode == "ruby" and ruby is not None and ruby.winfo_exists():
                if txt is not None and txt.winfo_exists() and txt.winfo_manager() == "pack":
                    txt.pack_forget()
                if scroll is not None and scroll.winfo_exists() and scroll.winfo_manager() == "pack":
                    scroll.pack_forget()
                if ruby.winfo_manager() != "pack":
                    ruby.pack(fill="both", expand=True)
            else:
                if ruby is not None and ruby.winfo_exists() and ruby.winfo_manager() == "pack":
                    ruby.pack_forget()
                if txt is not None and txt.winfo_exists() and txt.winfo_manager() != "pack":
                    txt.pack(side="left", fill="both", expand=True)
                if scroll is not None and scroll.winfo_exists() and scroll.winfo_manager() != "pack":
                    scroll.pack(side="right", fill="y")
        except Exception:
            pass

    def _apply_raw_text_ruby_theme(self) -> None:
        ruby = getattr(self, "raw_text_ruby_view", None)
        if ruby is None:
            return
        try:
            if not ruby.winfo_exists():
                return
            theme = getattr(self, "theme", {}) or {}
            legacy_best = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
            readonly_bg = _compute_readonly_tint(theme.get("bg_editor", "#faf8fe"))
            fg = _ensure_wcag_fg(
                theme.get("fg_text", "#221833"), readonly_bg, "#14141a", "#ffffff", min_ratio=4.5, fallback_fn=legacy_best
            )
            sel_pal = get_text_selection_palette(theme)
            raw_txt = getattr(self, "txt_raw_text", None)
            get_font = getattr(self, "_get_dialogue_font_tuple", None)
            if callable(get_font):
                font_spec = get_font(getattr(self, "dialogue_font_size", 10))
            elif raw_txt is not None and raw_txt.winfo_exists():
                font_spec = raw_txt.cget("font")
            else:
                font_spec = ("Segoe UI", 11)
            ruby.apply_theme(
                bg=readonly_bg,
                fg=fg,
                ruby_fg=theme.get("fg_muted", fg),
                select_bg=sel_pal["bg"],
                select_fg=sel_pal["fg"],
                inactive_select_bg=sel_pal["inactive_bg"],
                border_col=theme.get("border", "#d4c4ec"),
                base_font_spec=font_spec,
            )
        except Exception:
            pass

    def _refresh_raw_text_panel(self) -> None:
        widget = getattr(self, "txt_raw_text", None)
        if widget is None:
            return
        try:
            if not widget.winfo_exists():
                return
        except Exception:
            return
        original = self._current_raw_text_original()
        self._raw_text_current_original = original
        runtime = getattr(self, "_mecab_runtime", None)
        transform = str(
            getattr(self, "var_raw_text_transform", None).get()
            if getattr(self, "var_raw_text_transform", None) is not None else "Original"
        )
        is_mecab = transform.strip().lower() == "mecab"
        is_box0 = bool(getattr(self, "is_box0_active", False))
        raw_source_text = ""
        cached = None

        if is_box0:
            title_text = "Raw Text — Meta (Box 0)"
            text = "Meta (Box 0) is metadata, not a dialogue box. Restore is disabled."
        elif original is None:
            title_text = "Raw Text — Original Dialogue Box Snapshot"
            text = "No unambiguous original snapshot is available for this Dialogue Box.\nRestore is disabled (fail-closed)."
        else:
            actor_name = str(getattr(original, "speaker", "") or "").strip() or "(Narration)"
            title_text = f"Raw Text — Original · Actor: {actor_name}"
            raw_source_text = format_snapshot_clean_text(original)
            context = {
                "file_path": str(getattr(self, "current_file_path", "") or ""),
                "box_index": int(getattr(self, "current_box_idx", -1)),
                "speaker": original.speaker,
                "voice_cue": original.voice_cue,
                "mecab_runtime": runtime,
            }
            display = raw_source_text
            if is_mecab and runtime is not None and callable(getattr(runtime, "get_cached", None)):
                cached = runtime.get_cached(raw_source_text)
            if transform.strip().lower() != "original":
                display = transform_raw_text(display, context=context, transform=transform)
            text = display

        lbl_title = getattr(self, "lbl_raw_text_title", None)
        if lbl_title is not None:
            try:
                if lbl_title.winfo_exists():
                    lbl_title.configure(text=title_text)
            except Exception:
                pass
        try:
            widget.configure(state="normal")
            widget.delete("1.0", "end")
            widget.insert("1.0", text)
            widget.configure(state="disabled")
        except Exception:
            pass

        # Display-mode & fallback transitions (guarantee zero stale Ruby on miss/error/Box0/no reading)
        ruby_view = getattr(self, "raw_text_ruby_view", None)
        cfg = runtime.config if runtime is not None else None
        want_ruby = bool(
            is_mecab
            and cfg is not None
            and cfg.render_style == "ruby"
            and cfg.reading_target != "none"
        )
        if not is_box0 and original is not None and is_mecab and cached is not None and getattr(cached, "error", None) is None:
            self._mecab_raw_text_inflight = None
            self._mecab_raw_text_gen = int(getattr(self, "_mecab_raw_text_gen", 0)) + 1
            if want_ruby and ruby_view is not None:
                self._apply_raw_text_ruby_theme()
                ruby_view.set_tokens(cached.tokens)
                self._set_raw_text_body_mode("ruby")
            else:
                self._set_raw_text_body_mode("text")
        else:
            self._set_raw_text_body_mode("text")
            if is_box0 or original is None or not is_mecab:
                self._mecab_raw_text_inflight = None
                self._mecab_raw_text_gen = int(getattr(self, "_mecab_raw_text_gen", 0)) + 1
                if ruby_view is not None:
                    ruby_view.clear()
            else:
                dual = getattr(self, "_dual_view_controller", None)
                dual_active = bool(dual is not None and getattr(dual, "active", False))
                raw_tab_visible = (
                    getattr(self, "_bottom_tab", "raw") == "raw_text"
                    and not getattr(self, "_bottom_dock_collapsed", False)
                    and not dual_active
                )
                if runtime is not None and raw_tab_visible and raw_source_text:
                    expected_doc = getattr(self, "current_doc", None)
                    expected_box_idx = int(getattr(self, "current_box_idx", -1))
                    dispatch_epoch = getattr(runtime, "dispatch_epoch", runtime.config_epoch)
                    req_key = (
                        raw_source_text,
                        runtime.config_signature,
                        dispatch_epoch,
                        id(expected_doc),
                        expected_box_idx,
                    )
                    if getattr(self, "_mecab_raw_text_inflight", None) != req_key:
                        self._mecab_raw_text_gen = int(getattr(self, "_mecab_raw_text_gen", 0)) + 1
                        gen = self._mecab_raw_text_gen
                        self._mecab_raw_text_inflight = req_key
                        epoch = runtime.config_epoch
                        app_ref = weakref.ref(self)

                        def _on_raw_mecab_done(result: Any) -> None:
                            app = app_ref()
                            if app is None or getattr(app, "_destroyed", False):
                                return
                            rt = getattr(app, "_mecab_runtime", None)
                            if rt is None:
                                return
                            if getattr(app, "_mecab_raw_text_gen", 0) != gen:
                                return
                            if getattr(app, "_mecab_raw_text_inflight", None) == req_key:
                                app._mecab_raw_text_inflight = None
                            if rt.config_epoch != epoch:
                                return
                            if getattr(app, "current_doc", None) is not expected_doc:
                                return
                            if int(getattr(app, "current_box_idx", -1)) != expected_box_idx:
                                return
                            if getattr(app, "is_box0_active", False):
                                return
                            cur_tr = str(
                                getattr(app, "var_raw_text_transform", None).get()
                                if getattr(app, "var_raw_text_transform", None) is not None else "Original"
                            )
                            if cur_tr.strip().lower() != "mecab":
                                return
                            cur_dual = getattr(app, "_dual_view_controller", None)
                            if (
                                getattr(app, "_bottom_tab", "raw") != "raw_text"
                                or getattr(app, "_bottom_dock_collapsed", False)
                                or bool(cur_dual is not None and getattr(cur_dual, "active", False))
                            ):
                                return
                            if getattr(result, "error", None):
                                app._set_raw_text_body_mode("text")
                                return
                            txt_w = getattr(app, "txt_raw_text", None)
                            if txt_w is not None and txt_w.winfo_exists():
                                try:
                                    txt_w.configure(state="normal")
                                    txt_w.delete("1.0", "end")
                                    txt_w.insert("1.0", result.inline_text)
                                    txt_w.configure(state="disabled")
                                except Exception:
                                    pass
                            rv = getattr(app, "raw_text_ruby_view", None)
                            cur_cfg = rt.config
                            if (
                                cur_cfg.render_style == "ruby"
                                and cur_cfg.reading_target != "none"
                                and rv is not None
                                and rv.winfo_exists()
                            ):
                                app._apply_raw_text_ruby_theme()
                                rv.set_tokens(result.tokens)
                                app._set_raw_text_body_mode("ruby")
                            else:
                                app._set_raw_text_body_mode("text")

                        runtime.request_async("raw_text", raw_source_text, _on_raw_mecab_done)
                        sched = getattr(self, "_schedule_mecab_poll", None)
                        if callable(sched):
                            sched()
                else:
                    self._mecab_raw_text_inflight = None
                    self._mecab_raw_text_gen = int(getattr(self, "_mecab_raw_text_gen", 0)) + 1

        button = getattr(self, "btn_restore_dialogue_box", None)
        if button is not None:
            enabled = original is not None and not bool(getattr(self, "is_box0_active", False))
            try:
                button.configure(state="normal" if enabled else "disabled")
            except Exception:
                pass
            tip = (
                "Restore Dialogue Box — Restore its original actor and dialogue (one Undo operation)"
                if enabled else
                "Restore Dialogue Box — Unavailable for Meta (Box 0) or ambiguous/unmatched Dialogue Boxes"
            )
            tooltip = getattr(button, "_tooltip", None) or getattr(self, "_raw_text_restore_tooltip", None)
            if tooltip is not None and hasattr(tooltip, "set_text"):
                tooltip.set_text(tip)

        self._sync_raw_text_mecab_button()
        dual = getattr(self, "_dual_view_controller", None)
        if dual is not None:
            dual.refresh_source()


    def _restore_raw_text_dialogue_box(self) -> bool:
        """Restore the selected box through BoxSnapshotReplaceDelta and canonical _apply_delta."""
        if getattr(self, "is_box0_active", False) or not getattr(self, "current_doc", None):
            if hasattr(self, "show_toast"):
                self.show_toast("Meta (Box 0) is not a restorable Dialogue Box.")
            return False
        index = int(getattr(self, "current_box_idx", -1))
        # Flush both active editor surfaces before the current AST is snapshotted.
        for flush_name in ("_flush_active_widget", "_flush_quick_edit_session"):
            flush = getattr(self, flush_name, None)
            if callable(flush):
                try:
                    flush()
                except Exception as exc:
                    if hasattr(self, "show_toast"):
                        self.show_toast(f"Dialogue Box restore was blocked because pending edits could not be flushed: {exc}")
                    return False
        original = self._current_raw_text_original()
        if original is None or not (0 <= index < len(self.current_doc.boxes)):
            if hasattr(self, "show_toast"):
                self.show_toast("This Dialogue Box has no unambiguous original snapshot; restore was blocked.")
            return False

        from core.story_ast import BoxSnapshot
        box = self.current_doc.boxes[index]
        current = box.snapshot() if callable(getattr(box, "snapshot", None)) else BoxSnapshot.from_box(box)
        box_uid = getattr(box, "uid", None)
        modified_uids = getattr(self, "_modified_box_uids", set()) or set()
        is_dirty_box = (
            (box_uid is not None and box_uid in modified_uids)
            or current.speaker != original.speaker
            or tuple(current.seg_texts) != tuple(original.seg_texts)
        )
        if is_dirty_box:
            mb = resolve_legacy_symbol("messagebox", messagebox)
            ask_kwargs: dict[str, Any] = {}
            if isinstance(self, tk.Misc):
                ask_kwargs["parent"] = self
            confirmed = mb.askyesno(
                "Restore Dialogue Box",
                f"Dialogue Box #{index + 1} has been modified.\n\nRestore its original Actor and Dialogue?",
                **ask_kwargs,
            )
            if not confirmed:
                return False
        try:
            replacement = build_restore_snapshot(current, original)
        except Exception as exc:
            if hasattr(self, "show_toast"):
                self.show_toast(f"Dialogue Box restore was blocked: {exc}")
            return False

        file_path = str(getattr(self, "current_file_path", "") or "")
        delta = BoxSnapshotReplaceDelta(
            box_index=index,
            old_snapshot=current,
            new_snapshot=replacement,
            file_path=file_path,
            box_uid=box_uid,
            source="raw_text_restore",
        )
        if not self._apply_delta(delta, reverse=False, refresh_ui=True):
            if hasattr(self, "show_toast"):
                self.show_toast("Dialogue Box restore failed safely; no Undo operation was recorded.")
            return False
        self.undo_journal.record(delta, label=f"Restore Dialogue Box #{index + 1}")
        if hasattr(self, "show_toast"):
            self.show_toast(f"Restored Dialogue Box #{index + 1}. Undo is available.")
        return True

    def _start_debug_console(self) -> None:
        controller = getattr(self, "_debug_console_controller", None)
        if controller is not None:
            controller.start()

    def _shutdown_debug_console(self) -> None:
        controller = getattr(self, "_debug_console_controller", None)
        if controller is not None:
            controller.shutdown()
