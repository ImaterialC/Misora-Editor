"""Adaptive Dual source/target presentation over the existing editor surfaces (PA-02b)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Optional

from core.raw_text_snapshot import original_for_current_index, transform_raw_text
from ui.theme_utils import best_contrast_fg
from ui.pa01_layout import PA01_COMPACT_TOOLBAR_WIDTH
from ui.widgets import create_tooltip


class DualViewController:
    """Coordinates Dual visibility without creating a parallel document/card tree."""

    MIN_WIDTH = PA01_COMPACT_TOOLBAR_WIDTH
    POOL_LIMIT = 1000

    def __init__(self, app: Any) -> None:
        self.app: Optional[Any] = app
        self.requested = False
        self.active = False
        self.destroyed = False
        self._trace_ids: list[tuple[Any, str]] = []
        self._tooltip_refs: list[Any] = []

        self.split = app.dual_split
        self.source_frame = app.dual_source_frame
        self.target_frame = app.dual_target_frame
        self.button_tooltip = create_tooltip(
            app.btn_dual_view,
            "Dual View — Compare original source and translated Dialogue Box side by side",
            delay_ms=350,
        )
        self._tooltip_refs.append(self.button_tooltip)
        theme = app.theme
        panel_bg = theme["bg_panel"]
        self.header = tk.Frame(self.source_frame, bg=panel_bg)
        self.header.pack(fill="x", padx=8, pady=(6, 4))
        self.source_title = tk.Label(
            self.header,
            text="Source (Original · Read-Only)",
            bg=panel_bg,
            fg=theme["fg_text"],
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        )
        self.source_title.pack(side="left", fill="x", expand=True)
        self.restore_button = ttk.Button(
            self.header,
            text="↺ Restore Dialogue Box",
            command=self.restore_current,
            style="Small.TButton",
        )
        self.restore_button.pack(side="right", padx=(4, 0))
        self.restore_tooltip = create_tooltip(
            self.restore_button,
            "Restore Dialogue Box — Restore the original actor and dialogue as one undoable edit",
            delay_ms=350,
        )
        self._tooltip_refs.append(self.restore_tooltip)
        self.transform = ttk.Combobox(
            self.header,
            textvariable=app.var_raw_text_transform,
            values=("Original", "MeCab"),
            state="readonly",
            width=10,
        )
        self.transform.pack(side="right", padx=(4, 0))
        self._tooltip_refs.append(create_tooltip(
            self.transform,
            "Dialogue Box source transform — Original or render-only MeCab display",
            delay_ms=350,
        ))
        self.transform.bind("<<ComboboxSelected>>", lambda _event: self.refresh_source())

        self.source_text = tk.Text(
            self.source_frame,
            wrap="word",
            state="disabled",
            exportselection=False,
            padx=8,
            pady=6,
            bd=0,
            relief="flat",
            highlightthickness=0,
            takefocus=1,
        )
        self.source_text.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        transform_var = getattr(app, "var_raw_text_transform", None)
        if transform_var is not None:
            trace_id = transform_var.trace_add("write", self._on_transform_changed)
            self._trace_ids.append((transform_var, trace_id))
        mode_var = getattr(app, "var_continuous_view", None)
        if mode_var is not None:
            trace_id = mode_var.trace_add("write", self._on_mode_changed)
            self._trace_ids.append((mode_var, trace_id))

        self.apply_theme()
        self.refresh_source()
        self._restore_raw_tab_visibility()

    def toggle(self) -> None:
        """Toggle user intent; narrow layouts remain fail-closed and non-interactive."""
        app = self.app
        if app is None or self.destroyed:
            return
        try:
            width = int(app.winfo_width())
        except Exception:
            width = self.MIN_WIDTH
        if width < self.MIN_WIDTH:
            return
        self.requested = not self.requested
        self._set_active(self.requested)
        self._sync_pool_cards()
        toast = getattr(app, "show_toast", None)
        if callable(toast):
            toast("Dual View enabled for Dialogue Box and All Script." if self.active else "Dual View for Dialogue Box disabled.")

    def on_width_changed(self, width: int) -> None:
        """Collapse below PA01_COMPACT_TOOLBAR_WIDTH and restore immediately on widening."""
        app = self.app
        if app is None or self.destroyed:
            return
        if int(width or 0) <= 1:
            return
        narrow = int(width or 0) < self.MIN_WIDTH
        button = getattr(app, "btn_dual_view", None)
        if button is not None:
            try:
                button.configure(state="disabled" if narrow else "normal")
            except Exception:
                pass
        tip = self.button_tooltip
        if narrow:
            self.requested = False
            self._set_active(False)
            self._sync_pool_cards()
            if tip is not None and hasattr(tip, "set_text"):
                tip.set_text("Dual View — Unavailable below 760px; expand to compare original source and translated Dialogue Box")
        elif tip is not None and hasattr(tip, "set_text"):
            tip.set_text("Dual View — Compare original source and translated Dialogue Box side by side")

    def on_mode_changed(self) -> None:
        if self.app is None or self.destroyed:
            return
        self.refresh_source()
        self._sync_pool_cards()

    def _on_transform_changed(self, *_args: Any) -> None:
        self.refresh_source()
        self._sync_pool_cards()

    def _on_mode_changed(self, *_args: Any) -> None:
        self.on_mode_changed()

    def _set_active(self, enabled: bool) -> None:
        app = self.app
        if app is None or self.destroyed:
            return
        enabled = bool(enabled)
        if enabled == self.active:
            self._update_button_state()
            return
        if enabled:
            try:
                self.split.add(
                    self.source_frame,
                    before=self.target_frame,
                    minsize=240,
                    stretch="always",
                )
                self.split.paneconfigure(self.target_frame, minsize=320, stretch="always")
                self.split.paneconfigure(self.source_frame, minsize=240, stretch="always")
            except Exception:
                enabled = False
        else:
            try:
                pane_names = {str(pane) for pane in self.split.panes()}
                if str(self.source_frame) in pane_names:
                    self.split.forget(self.source_frame)
            except Exception:
                try:
                    self.split.forget(self.source_frame)
                except Exception:
                    pass
        self.active = enabled
        target_header = getattr(app, "lbl_dual_target", None)
        if target_header is not None:
            try:
                if enabled:
                    target_frame = getattr(app, "dual_target_frame", self.target_frame)
                    first_packed = next(
                        (child for child in target_frame.winfo_children()
                         if child is not target_header and child.winfo_manager() == "pack"),
                        None,
                    )
                    pack_options = {"fill": "x", "padx": 8, "pady": (4, 0)}
                    if first_packed is not None:
                        pack_options["before"] = first_packed
                    target_header.pack(**pack_options)
                else:
                    target_header.pack_forget()
            except Exception:
                pass
        if enabled:
            self._hide_raw_tab()
            self.refresh_source()
        else:
            self._restore_raw_tab_visibility()
        self._update_button_state()

    def _update_button_state(self) -> None:
        app = self.app
        if app is None:
            return
        button = getattr(app, "btn_dual_view", None)
        if button is None:
            return
        try:
            button.configure(
                relief="sunken" if self.active else "flat",
                bg=app.theme["misora_pink"] if self.active else app.theme["bg_panel"],
                fg=best_contrast_fg(app.theme["misora_pink"] if self.active else app.theme["bg_panel"]),
            )
        except Exception:
            pass

    def _hide_raw_tab(self) -> None:
        app = self.app
        if app is None:
            return
        if getattr(app, "_bottom_tab", "raw") == "raw_text":
            switch = getattr(app, "_switch_bottom_tab", None)
            if callable(switch):
                switch("raw", flush=False)
        button = getattr(app, "btn_tab_raw_text", None)
        if button is not None:
            try:
                if button.winfo_exists() and button.winfo_manager():
                    button.pack_forget()
            except Exception:
                pass

    def _restore_raw_tab_visibility(self) -> None:
        app = self.app
        if app is None:
            return
        button = getattr(app, "btn_tab_raw_text", None)
        quick_edit = getattr(app, "btn_tab_quick_edit", None)
        debug_console = getattr(app, "btn_tab_debug_console", None)
        if button is None:
            return
        try:
            if button.winfo_exists() and not button.winfo_manager():
                # Preserve the dock's canonical Raw Commands → Raw Text → Quick Edit → Debug order.
                anchor = (
                    quick_edit if quick_edit is not None and quick_edit.winfo_manager()
                    else debug_console
                )
                if anchor is not None and anchor.winfo_manager():
                    button.pack(side="left", padx=(0, 4), before=anchor)
                else:
                    button.pack(side="left", padx=(0, 4))
        except Exception:
            pass

    def _snapshot_for_index(self, box_index: int) -> Any:
        app = self.app
        if app is None or getattr(app, "current_doc", None) is None:
            return None
        path = getattr(app, "current_file_path", None)
        if path is None:
            return None
        try:
            key = app._find_open_doc_key(path) if hasattr(app, "_find_open_doc_key") else path
            entry = getattr(app, "open_documents", {}).get(key)
            snapshot = entry.get("raw_text_snapshot") if isinstance(entry, dict) else None
            if snapshot is None:
                return None
            return original_for_current_index(snapshot, app.current_doc, int(box_index))
        except Exception:
            return None

    def _format_original(self, original: Any, box_index: int) -> str:
        app = self.app
        if app is None or original is None:
            return ""
        display = "\n\n".join((str(original.speaker or ""), "\n".join(original.seg_texts)))
        transform = str(getattr(app, "var_raw_text_transform", None).get()
                        if getattr(app, "var_raw_text_transform", None) is not None else "Original")
        if transform.strip().lower() != "original":
            context = {
                "file_path": str(getattr(app, "current_file_path", "") or ""),
                "box_index": int(box_index),
                "speaker": original.speaker,
                "voice_cue": original.voice_cue,
            }
            display = transform_raw_text(display, context=context, transform=transform)
        return display

    def refresh_source(self) -> None:
        app = self.app
        if app is None or self.destroyed:
            return
        if bool(getattr(app, "is_box0_active", False)):
            text = "Meta (Box 0) is metadata, not a Dialogue Box. Restore is disabled."
            original = None
        elif not getattr(app, "current_doc", None):
            text = "Open a story file to view its original Dialogue Box snapshot."
            original = None
        else:
            index = int(getattr(app, "current_box_idx", -1))
            original = self._snapshot_for_index(index)
            text = (
                self._format_original(original, index)
                if original is not None
                else "No unambiguous original snapshot is available for this Dialogue Box.\nRestore is disabled (fail-closed)."
            )
        try:
            self.source_text.configure(state="normal")
            self.source_text.delete("1.0", "end")
            self.source_text.insert("1.0", text)
            self.source_text.configure(state="disabled")
            restorable = original is not None and not bool(getattr(app, "is_box0_active", False))
            self.restore_button.configure(state="normal" if restorable else "disabled")
            if hasattr(self.restore_tooltip, "set_text"):
                self.restore_tooltip.set_text(
                    "Restore Dialogue Box — Restore its original actor and dialogue (one Undo operation)"
                    if restorable else
                    "Restore Dialogue Box — Unavailable for Meta (Box 0) or an ambiguous/unmatched Dialogue Box"
                )
        except Exception:
            pass
        self.apply_theme()

    def restore_current(self) -> bool:
        app = self.app
        if app is None or self.destroyed:
            return False
        restore = getattr(app, "_restore_raw_text_dialogue_box", None)
        if not callable(restore):
            return False
        result = bool(restore())
        self.refresh_source()
        return result

    def apply_theme(self) -> None:
        app = self.app
        if app is None or not hasattr(self, "source_text"):
            return
        try:
            theme = app.theme
            raw_widget = getattr(app, "txt_raw_text", None)
            if raw_widget is not None and raw_widget.winfo_exists():
                bg = raw_widget.cget("bg")
                fg = raw_widget.cget("fg")
                font = raw_widget.cget("font")
            else:
                bg = theme["bg_editor"]
                fg = best_contrast_fg(bg, theme["fg_text"], "#ffffff")
                font = app._get_dialogue_font_tuple(app.dialogue_font_size)
            panel_bg = theme["bg_panel"]
            self.source_frame.configure(bg=panel_bg)
            self.header.configure(bg=panel_bg)
            self.source_title.configure(bg=panel_bg, fg=theme["fg_text"])
            target_header = getattr(app, "lbl_dual_target", None)
            if target_header is not None:
                target_header.configure(bg=panel_bg, fg=theme["fg_text"])
            self.source_text.configure(
                bg=bg,
                fg=fg,
                insertbackground=theme["misora_pink"],
                selectbackground=theme["highlight_bg"],
                selectforeground=best_contrast_fg(theme["highlight_bg"], theme["fg_text"], "#ffffff"),
                font=font,
            )
        except Exception:
            pass
        self._update_button_state()

    def populate_pool_card_source(self, card: Any, box_index: int) -> None:
        """Populate one recycled card's source cell; never allocate another card tree."""
        app = self.app
        source = getattr(card, "txt_source", None)
        if app is None or source is None:
            return
        original = self._snapshot_for_index(box_index)
        text = self._format_original(original, box_index) if original is not None else (
            "Original snapshot unavailable (ambiguous or unmatched)."
        )
        try:
            theme = app.theme
            raw_widget = getattr(app, "txt_raw_text", None)
            if raw_widget is not None and raw_widget.winfo_exists():
                source_bg = raw_widget.cget("bg")
                source_fg = raw_widget.cget("fg")
            else:
                source_bg = theme["bg_editor"]
                source_fg = best_contrast_fg(source_bg, theme["fg_text"], "#ffffff")
            source.configure(
                state="normal",
                bg=source_bg,
                fg=source_fg,
                font=app._get_dialogue_font_tuple(app.dialogue_font_size),
                wrap="none",
            )
            source.delete("1.0", "end")
            source.insert("1.0", text)
            source.configure(state="disabled")
            all_script = bool(
                getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)()
            )
            target = getattr(card, "txt_body", None)
            if target is not None:
                if self.active and all_script:
                    source.pack(side="left", fill="both", expand=True, before=target)
                    target.pack_configure(side="left", fill="both", expand=True)
                else:
                    source.pack_forget()
                    target.pack_configure(side="top", fill="both", expand=True)
        except Exception:
            pass

    def _sync_pool_cards(self) -> None:
        app = self.app
        if app is None:
            return
        all_script = bool(getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)())
        cards = list(getattr(app, "_as_card_pool", ()) or ())
        for card in cards:
            source = getattr(card, "txt_source", None)
            target = getattr(card, "txt_body", None)
            if source is None or target is None:
                continue
            try:
                if self.active and all_script and getattr(card, "bound_box_idx", None) is not None:
                    self.populate_pool_card_source(card, int(card.bound_box_idx))
                    source.pack(side="left", fill="both", expand=True, before=target)
                    target.pack_configure(side="left", fill="both", expand=True)
                else:
                    source.pack_forget()
                    target.pack_configure(side="top", fill="both", expand=True)
            except Exception:
                pass

    def destroy(self) -> None:
        if self.destroyed:
            return
        self.destroyed = True
        app = self.app
        for variable, trace_id in self._trace_ids:
            try:
                variable.trace_remove("write", trace_id)
            except Exception:
                pass
        self._trace_ids.clear()
        for tooltip in self._tooltip_refs:
            try:
                tooltip.on_destroy()
            except Exception:
                pass
        self._tooltip_refs.clear()
        if app is not None:
            self._restore_raw_tab_visibility()
            if getattr(app, "_dual_view_controller", None) is self:
                app._dual_view_controller = None
        self.app = None
        self.split = None
        self.source_frame = None
        self.target_frame = None
        self.header = None
        self.source_title = None
        self.restore_button = None
        self.restore_tooltip = None
        self.button_tooltip = None
        self.transform = None
        self.source_text = None
