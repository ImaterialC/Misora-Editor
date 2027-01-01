"""Adaptive Dual source/target presentation over the existing editor surfaces (PA-02b)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Optional
import weakref

from core.raw_text_snapshot import (
    format_snapshot_clean_text,
    original_for_current_index,
    resolve_raw_text_snapshot,
    transform_raw_text,
)
from ui.mixins.all_script_view import (
    _set_box0_meta_header_widget,
    _sync_box0_meta_widget_height,
)
from ui.mixins.bottom_dock import _compute_readonly_tint
from ui.ruby_view import RubyCanvasView
from ui.theme_utils import best_contrast_fg
from ui.pa01_layout import PA01_COMPACT_TOOLBAR_WIDTH
from ui.widgets import create_tooltip


def format_dual_actor_label(
    role: str,
    speaker: Any,
    *,
    has_doc: bool = True,
    is_box0: bool = False,
    snapshot_available: bool = True,
) -> str:
    """Build compact actor header aligned above Dual panes without Source/Target prefixes."""
    if not has_doc:
        return "Source (Read-Only)" if role == "Source" else "Target (Editable Translation)"
    if is_box0:
        return "Meta (Box 0)"
    if role == "Source" and not snapshot_available:
        return "Snapshot Unavailable"
    return str(speaker or "").strip() or "(Narration)"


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
        self._widget_bindings: list[tuple[Any, str, str]] = []
        self._syncing_geometry = False
        self._snapshot_cache_key: Optional[Any] = None
        self._snapshot_cache_map: dict[int, Any] = {}
        self._dual_source_gen: int = 0
        self._dual_source_inflight: Optional[Any] = None
        self._as_slot_gens: dict[str, int] = {}
        self._as_slot_inflight: dict[str, Any] = {}

        self.split = app.dual_split
        self.source_frame = app.dual_source_frame
        self.target_frame = app.dual_target_frame
        self.button_tooltip = create_tooltip(
            app.btn_dual_view,
            "Dual View — Compare original source and translated Dialogue Box side by side",
            delay_ms=350,
        )
        self._tooltip_refs.append(self.button_tooltip)

        # Alias the single unified Bottom Dock controls (no duplicate widgets in top Source header).
        self.restore_button = getattr(app, "btn_restore_dialogue_box", None)
        self.restore_tooltip = getattr(app, "_raw_text_restore_tooltip", None)
        self.transform = getattr(app, "btn_raw_text_mecab", None) or getattr(app, "cmb_raw_text_transform", None)

        theme = app.theme
        panel_bg = theme["bg_panel"]
        u_sz = int(getattr(app, "prefs", {}).get("ui_font_size", 9) or 9)
        self.header = tk.Frame(self.source_frame, bg=panel_bg)
        self.header.pack(fill="x", padx=8, pady=(4, 2))
        style = ttk.Style(self.header)
        style.configure("DualHdr.TButton", padding=(6, 0), font=("Segoe UI", max(8, u_sz - 1)))
        self.source_title = tk.Label(
            self.header,
            text="Source (Read-Only)",
            bg=panel_bg,
            fg=theme["fg_text"],
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        )
        self.source_title.pack(side="left", fill="x", expand=True)
        self.btn_xuat_backup = ttk.Button(
            self.header, text="XUAT Backup…", style="DualHdr.TButton",
            command=lambda: app.on_xuat_backup(),
        )
        self.btn_xuat_backup.pack(side="right")
        self.btn_restore_original = ttk.Button(
            self.header, text="Restore…", style="DualHdr.TButton",
            command=lambda: app.on_restore_original_source(),
        )
        self.btn_restore_original.pack(side="right", padx=(0, 2))
        self.provenance = tk.Label(
            self.header,
            text="Unverified",
            bg=panel_bg,
            fg=theme["fg_muted"],
            font=("Segoe UI", max(8, u_sz - 1)),
            anchor="e",
        )
        self.provenance.pack(side="right", padx=(4, 6))
        self._provenance_tooltip = create_tooltip(
            self.provenance,
            "Source provenance — Unverified",
            delay_ms=350,
        )
        self._tooltip_refs.append(self._provenance_tooltip)

        # Spacer aligned with Target's ruler_clean / selection_fallback_strip so top borders match.
        self.source_ruler_spacer = tk.Frame(self.source_frame, bg=panel_bg, height=16)
        self.source_ruler_spacer.pack_propagate(False)
        self.source_ruler_spacer.pack(fill="x", padx=8)

        # Read-only Box 0 metadata header (packed above source_body_row strictly when Box 0 is active).
        self.source_box0_meta = tk.Frame(self.source_frame, bg=panel_bg)
        self._src_box0_row_title = tk.Frame(self.source_box0_meta, bg=panel_bg)
        self._src_box0_row_title.pack(fill="x", pady=3)
        self._src_box0_lbl_title = tk.Label(
            self._src_box0_row_title,
            text="Episode Title:",
            width=16,
            anchor="w",
            font=("Segoe UI", u_sz, "bold"),
            bg=panel_bg,
            fg=theme["fg_text"],
        )
        self._src_box0_lbl_title.pack(side="left")
        self.source_box0_title = tk.Entry(
            self._src_box0_row_title, exportselection=False,
            bd=0,
            relief="flat",
            highlightthickness=1,
            highlightbackground=theme["border"],
            highlightcolor=theme["border"],
            state="readonly",
        )
        self.source_box0_title.pack(side="left", fill="x", expand=True)

        self._src_box0_row_sub = tk.Frame(self.source_box0_meta, bg=panel_bg)
        self._src_box0_row_sub.pack(fill="x", pady=3)
        self._src_box0_lbl_sub = tk.Label(
            self._src_box0_row_sub,
            text="Chapter Subtitle:",
            width=16,
            anchor="w",
            font=("Segoe UI", u_sz, "bold"),
            bg=panel_bg,
            fg=theme["fg_text"],
        )
        self._src_box0_lbl_sub.pack(side="left")
        self.source_box0_subtitle = tk.Entry(
            self._src_box0_row_sub, exportselection=False,
            bd=0,
            relief="flat",
            highlightthickness=1,
            highlightbackground=theme["border"],
            highlightcolor=theme["border"],
            state="readonly",
        )
        self.source_box0_subtitle.pack(side="left", fill="x", expand=True)

        self._src_box0_row_sum_hdr = tk.Frame(self.source_box0_meta, bg=panel_bg)
        self._src_box0_row_sum_hdr.pack(fill="x", pady=(6, 2))
        self._src_box0_lbl_sum = tk.Label(
            self._src_box0_row_sum_hdr,
            text="Synopsis / Summary:",
            font=("Segoe UI", u_sz, "bold"),
            bg=panel_bg,
            fg=theme["fg_text"],
        )
        self._src_box0_lbl_sum.pack(side="left")
        self._src_box0_lbl_ro = tk.Label(
            self._src_box0_row_sum_hdr,
            text="Original (Read-Only)",
            font=("Segoe UI", max(8, u_sz - 1)),
            bg=panel_bg,
            fg=theme["fg_muted"],
        )
        self._src_box0_lbl_ro.pack(side="right")

        self.source_body_row = tk.Frame(self.source_frame, bg=panel_bg)
        self.source_body_row.pack(fill="both", expand=True, padx=(8, 4), pady=0)

        self.source_scroll_x = ttk.Scrollbar(self.source_body_row, orient="horizontal")
        self.source_scroll_x.pack(side="bottom", fill="x")

        self.source_text = tk.Text(
            self.source_body_row,
            height=7,
            wrap="none",
            state="disabled",
            exportselection=False,
            padx=10,
            pady=8,
            spacing1=3,
            spacing3=3,
            bd=0,
            relief="flat",
            highlightthickness=1,
            highlightbackground=theme["border"],
            highlightcolor=theme["border"],
            takefocus=1,
            xscrollcommand=self.source_scroll_x.set,
        )
        self.source_text.pack(side="left", fill="both", expand=True)
        self.source_scroll_x.config(command=self.source_text.xview)

        _app_ref = weakref.ref(app)

        def _copy_dual_ruby(txt: str, _ref=_app_ref) -> None:
            host = _ref()
            if host is not None and callable(getattr(host, "safe_clipboard_set", None)):
                host.safe_clipboard_set(txt)

        self.source_ruby_view = RubyCanvasView(
            self.source_body_row,
            copy_callback=_copy_dual_ruby,
            bg=theme["bg_editor"],
            fg=theme["fg_text"],
            ruby_fg=theme["fg_muted"],
            select_bg=theme["highlight_bg"],
            select_fg=best_contrast_fg(theme["highlight_bg"], theme["fg_text"], "#ffffff"),
            border_col=theme["border"],
            base_font_spec=("Segoe UI", 11),
        )
        if callable(getattr(app, "_install_shortcuts_bindtag", None)):
            app._install_shortcuts_bindtag(self.source_text)
            app._install_shortcuts_bindtag(self.source_ruby_view.canvas)

        for target_w in (
            getattr(app, "ruler_clean", None),
            getattr(app, "selection_fallback_strip", None),
            getattr(app, "txt_dialogue", None),
            getattr(app, "panel_box0_metadata", None),
        ):
            if target_w is not None and hasattr(target_w, "bind"):
                try:
                    fid = target_w.bind("<Configure>", lambda _e=None: self._sync_geometry_parity(), add="+")
                    self._widget_bindings.append((target_w, "<Configure>", fid))
                except Exception:
                    pass

        transform_var = getattr(app, "var_raw_text_transform", None)
        if transform_var is not None and getattr(app, "_mecab_transform_trace_id", None) is None:
            trace_id = transform_var.trace_add("write", self._on_transform_changed)
            self._trace_ids.append((transform_var, trace_id))
        mode_var = getattr(app, "var_continuous_view", None)
        if mode_var is not None:
            trace_id = mode_var.trace_add("write", self._on_mode_changed)
            self._trace_ids.append((mode_var, trace_id))

        self.apply_theme()
        self.refresh_source()
        self._restore_raw_tab_visibility()
        self._sync_bottom_dock_controls()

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
        self._sync_all_script_after_dual_toggle()
        toast = getattr(app, "show_toast", None)
        if callable(toast):
            toast(
                "Dual View enabled for Dialogue Box and All Script."
                if self.active else "Dual View for Dialogue Box disabled."
            )

    def _sync_bottom_dock_controls(self) -> None:
        app = self.app
        if app is None or self.destroyed:
            return
        sync = getattr(app, "_sync_bottom_dock_right_controls", None)
        if callable(sync):
            try:
                sync()
            except Exception:
                pass

    def _sync_all_script_after_dual_toggle(self) -> None:
        app = self.app
        if app is None or self.destroyed:
            return
        all_script = bool(getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)())
        if all_script and getattr(app, "current_doc", None) is not None:
            # Recompute card slot heights to budget/reclaim the Dual actor sub-header cleanly.
            try:
                app._compute_as_card_metrics()
                vw, vh = app._get_as_viewport_size()
                app._ensure_as_pool_capacity(vh)
                card_w = max(app._as_body_w + 48, vw - 24)
                app._as_current_card_w = card_w
                app._rebuild_as_slots(card_w)
                app._layout_as_visible_cards(viewport_w_override=vw, viewport_h_override=vh, force_rebind=True)
                sched = getattr(app, "_schedule_pixel_ruler_redraw", None)
                if callable(sched):
                    sched()
                return
            except Exception:
                pass
        self._sync_pool_cards()

    def _sync_source_ruler_alignment(self) -> None:
        """Keep Source top spacer height pixel-identical to all packed Target strips."""
        app = self.app
        spacer = getattr(self, "source_ruler_spacer", None)
        if app is None or spacer is None or self.destroyed:
            return
        try:
            if not spacer.winfo_exists():
                return
            ruler = getattr(app, "ruler_clean", None)
            fallback = getattr(app, "selection_fallback_strip", None)
            is_box0 = bool(getattr(app, "is_box0_active", False))
            target_h = 0
            spacer_bg = app.theme["bg_panel"]
            for strip in (ruler, fallback):
                if strip is None or (is_box0 and strip is not fallback):
                    continue
                if not strip.winfo_exists() or strip.winfo_manager() != "pack":
                    continue
                h = strip.winfo_height()
                pady = strip.pack_info().get("pady", 0)
                padding = strip.tk.splitlist(pady) if isinstance(pady, str) else (
                    pady if isinstance(pady, tuple) else (pady,)
                )
                target_h += h if h > 1 else strip.winfo_reqheight()
                target_h += sum(map(int, padding)) * (2 if len(padding) == 1 else 1)
                if strip is ruler:
                    spacer_bg = strip.cget("bg")

            if spacer.cget("bg") != spacer_bg:
                spacer.configure(bg=spacer_bg)

            if target_h > 0:
                if int(spacer.cget("height") or 0) != target_h:
                    spacer.configure(height=target_h)
                if spacer.winfo_manager() != "pack":
                    anchor = (
                        self.source_box0_meta
                        if getattr(self, "source_box0_meta", None) is not None and self.source_box0_meta.winfo_manager() == "pack"
                        else self.source_body_row
                    )
                    spacer.pack(fill="x", padx=8, before=anchor)
            elif spacer.winfo_manager() == "pack":
                spacer.pack_forget()
        except Exception:
            pass

    def _sync_box_heights(self) -> None:
        """Keep Source and Target text box line heights identical when Dual View is active."""
        app = self.app
        if app is None or self.destroyed or not self.active:
            return
        try:
            if not self.source_text.winfo_exists():
                return
            is_box0 = bool(getattr(app, "is_box0_active", False))
            if is_box0:
                box0_sum = getattr(app, "txt_box0_summary", None)
                tgt_h = int(box0_sum.cget("height") or 6) if (box0_sum is not None and box0_sum.winfo_exists()) else 6
                if int(self.source_text.cget("height") or 0) != tgt_h:
                    self.source_text.configure(height=tgt_h)
                return

            txt_dlg = getattr(app, "txt_dialogue", None)
            if txt_dlg is None or not txt_dlg.winfo_exists():
                return
            tgt_lines = len(txt_dlg.get("1.0", "end-1c").split("\n"))
            src_lines = len(self.source_text.get("1.0", "end-1c").split("\n"))
            target_h = max(7, min(32, max(tgt_lines, src_lines) + 1))
            if int(txt_dlg.cget("height") or 0) != target_h:
                txt_dlg.configure(height=target_h)
            if int(self.source_text.cget("height") or 0) != target_h:
                self.source_text.configure(height=target_h)
        except Exception:
            pass

    def _sync_geometry_parity(self) -> None:
        """Synchronize top spacer and box heights without re-entrant <Configure> loops."""
        if self._syncing_geometry or self.destroyed:
            return
        self._syncing_geometry = True
        try:
            self._sync_source_ruler_alignment()
            self._sync_box_heights()
        finally:
            self._syncing_geometry = False

    def on_width_changed(self, width: int) -> None:
        """Collapse below PA01_COMPACT_TOOLBAR_WIDTH and stay off until user toggles back."""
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
            try:
                button.configure(padx=3 if narrow else 6)
                if hasattr(button, "pack_configure") and button.winfo_manager() == "pack":
                    button.pack_configure(padx=(1 if narrow else 2, 0))
            except Exception:
                pass
        tip = self.button_tooltip
        if narrow:
            was_active = self.active
            self.requested = False
            self._set_active(False)
            if was_active:
                self._sync_all_script_after_dual_toggle()
            else:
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
        self._sync_bottom_dock_controls()

    def _on_transform_changed(self, *_args: Any) -> None:
        app = self.app
        if app is not None:
            var = getattr(app, "var_raw_text_transform", None)
            is_mecab = str(var.get() if var is not None else "Original").strip().lower() == "mecab"
            runtime = getattr(app, "_mecab_runtime", None)
            if not is_mecab:
                self._dual_source_inflight = None
                self._dual_source_gen += 1
                self._as_slot_inflight.clear()
                if runtime is not None and callable(getattr(runtime, "stop_worker", None)):
                    try:
                        runtime.stop_worker(reason="MeCab disabled")
                    except Exception:
                        pass
            sync_mecab = getattr(app, "_sync_raw_text_mecab_button", None)
            if callable(sync_mecab):
                try:
                    sync_mecab()
                except Exception:
                    pass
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
            self._sync_bottom_dock_controls()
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
                self.requested = False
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
                        (child for child in target_frame.pack_slaves()
                         if child is not target_header and child.winfo_manager() == "pack"),
                        None,
                    )
                    pack_options = {"fill": "x", "padx": 8, "pady": (4, 2)}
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
            resize = getattr(app, "_auto_resize_dialogue_box", None)
            if callable(resize):
                try:
                    resize()
                except Exception:
                    pass
        self._update_button_state()
        self._sync_bottom_dock_controls()
        sched = getattr(app, "_schedule_pixel_ruler_redraw", None)
        if callable(sched):
            sched()

    def _update_button_state(self) -> None:
        app = self.app
        if app is None:
            return
        button = getattr(app, "btn_dual_view", None)
        if button is None:
            return
        try:
            from ui.theme_utils import action_colors
            bg = action_colors(app.theme)[0] if self.active else app.theme["bg_panel"]
            button.configure(
                relief="sunken" if self.active else "flat",
                bg=bg, fg=best_contrast_fg(bg),
                activebackground=bg, activeforeground=best_contrast_fg(bg),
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
                # Preserve the dock's canonical Raw Commands → Raw Text → Quick Edit → Log order.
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
            doc = app.current_doc
            boxes = doc.boxes
            if not 0 <= box_index < len(boxes):
                return None
            revision = getattr(getattr(app, "undo_journal", None), "_revision", None)
            cache_key = (id(snapshot), id(doc), id(boxes), len(boxes), revision)

            def fingerprint(b):
                return (
                    getattr(b, "uid", None), b.speaker, b.kind, b.voice_cue,
                    tuple((seg.text, tuple(str(v) for v in seg.record.args),
                           bool(getattr(seg.record, "_pa04_continuation", False)))
                          for seg in b.segs),
                )

            if (cache_key != self._snapshot_cache_key or
                    self._snapshot_signatures[box_index] != fingerprint(boxes[box_index])):
                resolved = resolve_raw_text_snapshot(snapshot, doc)
                resolved_map: dict[int, Any] = {}
                for item in resolved:
                    if item.restorable and item.current_index is not None:
                        resolved_map[item.current_index] = snapshot.boxes[item.original_index]
                self._snapshot_signatures = [fingerprint(box) for box in boxes]
                self._snapshot_cache_key = cache_key
                self._snapshot_cache_map = resolved_map
            return self._snapshot_cache_map.get(int(box_index))
        except Exception:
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
        """Format snapshot dialogue body identically to Box.clean_text (no speaker prefix)."""
        app = self.app
        if app is None or original is None:
            return ""
        display = format_snapshot_clean_text(original)
        transform = str(
            getattr(app, "var_raw_text_transform", None).get()
            if getattr(app, "var_raw_text_transform", None) is not None else "Original"
        )
        if transform.strip().lower() != "original":
            context = {
                "file_path": str(getattr(app, "current_file_path", "") or ""),
                "box_index": int(box_index),
                "speaker": original.speaker,
                "voice_cue": original.voice_cue,
                "mecab_runtime": getattr(app, "_mecab_runtime", None),
            }
            display = transform_raw_text(display, context=context, transform=transform)
        return display

    def _original_box0_metadata(self) -> dict[str, str]:
        """Resolve original Box 0 metadata from _original_metadata_by_path with safe current fallback."""
        app = self.app
        doc = getattr(app, "current_doc", None) if app is not None else None
        if doc is None or not callable(getattr(doc, "has_metadata", None)) or not doc.has_metadata():
            return {"title": "", "subtitle": "", "summary": ""}
        cur = dict(doc.get_metadata() or {})
        path = getattr(app, "current_file_path", None)
        orig: Any = None
        if path is not None:
            norm_fn = getattr(app, "_norm_meta_path_key", None)
            meta_key = norm_fn(path) if callable(norm_fn) else str(path)
            orig_map = getattr(app, "_original_metadata_by_path", None)
            if isinstance(orig_map, dict) and meta_key in orig_map:
                orig = orig_map.get(meta_key)
            if not isinstance(orig, dict):
                find_fn = getattr(app, "_find_open_doc_key", None)
                open_key = find_fn(path) if callable(find_fn) else path
                entry = (getattr(app, "open_documents", None) or {}).get(open_key)
                if isinstance(entry, dict):
                    orig = entry.get("original_metadata")
        src = orig if isinstance(orig, dict) else cur
        return {
            "title": str(src.get("title", "") or ""),
            "subtitle": str(src.get("subtitle", "") or ""),
            "summary": str(src.get("summary", "") or ""),
        }

    @staticmethod
    def _set_readonly_entry_text(entry: Any, text: str) -> None:
        if entry is None:
            return
        try:
            if not entry.winfo_exists():
                return
            entry.configure(state="normal")
            entry.delete(0, "end")
            entry.insert(0, text)
            entry.configure(state="readonly")
        except Exception:
            pass

    def _set_source_body_mode(self, mode: str) -> None:
        """Switch Dialogue Source body safely across 'box0', 'ruby', and 'text' without pack(before=unpacked)."""
        ruby = getattr(self, "source_ruby_view", None)
        scroll_x = getattr(self, "source_scroll_x", None)
        src_txt = getattr(self, "source_text", None)
        body_row = getattr(self, "source_body_row", None)
        if src_txt is None or body_row is None:
            return
        try:
            if mode == "box0":
                if ruby is not None and ruby.winfo_exists() and ruby.winfo_manager() == "pack":
                    ruby.pack_forget()
                if scroll_x is not None and scroll_x.winfo_exists() and scroll_x.winfo_manager() == "pack":
                    scroll_x.pack_forget()
                if src_txt.winfo_manager() != "pack":
                    src_txt.pack(side="left", fill="both", expand=True)
                src_txt.configure(wrap="word")
                body_row.pack_configure(padx=(8, 4), pady=(0, 4))
            elif mode == "ruby" and ruby is not None and ruby.winfo_exists():
                if src_txt.winfo_manager() == "pack":
                    src_txt.pack_forget()
                if scroll_x is not None and scroll_x.winfo_exists() and scroll_x.winfo_manager() == "pack":
                    scroll_x.pack_forget()
                if ruby.winfo_manager() != "pack":
                    ruby.pack(fill="both", expand=True)
                body_row.pack_configure(padx=(8, 4), pady=0)
            else:
                if ruby is not None and ruby.winfo_exists() and ruby.winfo_manager() == "pack":
                    ruby.pack_forget()
                if scroll_x is not None and scroll_x.winfo_exists() and scroll_x.winfo_manager() != "pack":
                    if src_txt.winfo_manager() == "pack":
                        src_txt.pack_forget()
                    scroll_x.pack(side="bottom", fill="x")
                if src_txt.winfo_manager() != "pack":
                    src_txt.pack(side="left", fill="both", expand=True)
                src_txt.configure(wrap="none")
                body_row.pack_configure(padx=(8, 4), pady=0)
        except Exception:
            pass

    def _apply_source_ruby_theme(self) -> None:
        app = self.app
        ruby = getattr(self, "source_ruby_view", None)
        if app is None or ruby is None:
            return
        try:
            if not ruby.winfo_exists():
                return
            theme = app.theme
            from ui.theme_utils import get_text_selection_palette
            bg, fg, font = self._resolve_source_palette()
            sel_pal = get_text_selection_palette(theme)
            ruby.apply_theme(
                bg=bg,
                fg=fg,
                ruby_fg=theme["fg_muted"],
                select_bg=sel_pal["bg"],
                select_fg=sel_pal["fg"],
                inactive_select_bg=sel_pal["inactive_bg"],
                border_col=theme["border"],
                base_font_spec=font,
            )
        except Exception:
            pass

    def refresh_source(self) -> None:
        app = self.app
        if app is None or self.destroyed:
            return
        doc = getattr(app, "current_doc", None)
        is_box0 = bool(getattr(app, "is_box0_active", False))
        cur_speaker = ""
        orig_meta: Optional[dict[str, str]] = None
        raw_source_text = ""
        runtime = getattr(app, "_mecab_runtime", None)
        transform = str(
            getattr(app, "var_raw_text_transform", None).get()
            if getattr(app, "var_raw_text_transform", None) is not None else "Original"
        )
        is_mecab = transform.strip().lower() == "mecab"
        cached = None
        index = int(getattr(app, "current_box_idx", -1))

        verified = None
        if is_box0:
            orig_meta = self._original_box0_metadata()
            text = orig_meta["summary"]
            original = None
        elif not doc:
            text = "Open a story file to view its original Dialogue Box snapshot."
            original = None
        else:
            lookup = getattr(app, "_tier2_original", None)
            verified = lookup(index) if callable(lookup) else None
            original = verified if verified is not None else self._snapshot_for_index(index)
            if 0 <= index < len(getattr(doc, "boxes", ()) or ()):
                cur_speaker = str(getattr(doc.boxes[index], "speaker", "") or "")
            else:
                speaker_var = getattr(app, "speaker_var", None)
                cur_speaker = str(speaker_var.get() if speaker_var is not None else "")
            if original is not None:
                raw_source_text = format_snapshot_clean_text(original)
                if is_mecab and runtime is not None and callable(getattr(runtime, "get_cached", None)):
                    cached = runtime.get_cached(raw_source_text)
                text = self._format_original(original, index)
            else:
                text = "No unambiguous original snapshot is available for this Dialogue Box.\nRestore is disabled (fail-closed)."

        src_header_text = format_dual_actor_label(
            "Source",
            getattr(original, "speaker", "") if original is not None else "",
            has_doc=bool(doc),
            is_box0=is_box0,
            snapshot_available=original is not None,
        )
        tgt_header_text = format_dual_actor_label(
            "Target",
            cur_speaker,
            has_doc=bool(doc),
            is_box0=is_box0,
            snapshot_available=True,
        )
        try:
            self.source_title.configure(text=src_header_text)
            if getattr(self, "provenance", None) is not None and self.provenance.winfo_exists():
                if verified is not None:
                    prov_badge, prov_tip = "Tier-2 Verified", "Source provenance — Tier-2 Verified backup"
                elif original is not None:
                    prov_badge, prov_tip = "Tier-1 Snapshot", "Source provenance — Session Snapshot (Tier-1)"
                else:
                    prov_badge, prov_tip = "Unverified", "Source provenance — Unverified"
                self.provenance.configure(text=prov_badge)
                ptip = getattr(self, "_provenance_tooltip", None)
                if ptip is not None and hasattr(ptip, "set_text"):
                    ptip.set_text(prov_tip)
            target_header = getattr(app, "lbl_dual_target", None)
            if target_header is not None and target_header.winfo_exists():
                target_header.configure(text=tgt_header_text)

            box0_meta = getattr(self, "source_box0_meta", None)
            if is_box0 and orig_meta is not None:
                self._set_readonly_entry_text(getattr(self, "source_box0_title", None), orig_meta["title"])
                self._set_readonly_entry_text(getattr(self, "source_box0_subtitle", None), orig_meta["subtitle"])
                if box0_meta is not None and box0_meta.winfo_manager() != "pack":
                    box0_meta.pack(fill="x", padx=(8, 4), pady=0, before=self.source_body_row)
            elif box0_meta is not None and box0_meta.winfo_manager() == "pack":
                box0_meta.pack_forget()

            self.source_text.configure(state="normal")
            self.source_text.delete("1.0", "end")
            self.source_text.insert("1.0", text)
            self.source_text.configure(state="disabled")
        except Exception:
            pass

        self.apply_theme(sync_pool=False)

        # Display-mode & fallback transitions (Box 0, cache hit, cache miss, no reading, error)
        ruby_view = getattr(self, "source_ruby_view", None)
        all_script = bool(getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)())
        cfg = runtime.config if runtime is not None else None
        want_ruby = bool(
            is_mecab
            and cfg is not None
            and cfg.render_style == "ruby"
            and cfg.reading_target != "none"
        )

        if is_box0 and orig_meta is not None:
            self._dual_source_inflight = None
            self._dual_source_gen += 1
            if ruby_view is not None:
                ruby_view.clear()
            self._set_source_body_mode("box0")
        elif original is not None and is_mecab and cached is not None and getattr(cached, "error", None) is None:
            self._dual_source_inflight = None
            self._dual_source_gen += 1
            if want_ruby and ruby_view is not None:
                self._apply_source_ruby_theme()
                ruby_view.set_tokens(cached.tokens)
                self._set_source_body_mode("ruby")
            else:
                self._set_source_body_mode("text")
        else:
            self._set_source_body_mode("text")
            if not doc or original is None or not is_mecab:
                self._dual_source_inflight = None
                self._dual_source_gen += 1
                if ruby_view is not None:
                    ruby_view.clear()
            elif self.active and not all_script and runtime is not None and raw_source_text:
                dispatch_epoch = getattr(runtime, "dispatch_epoch", runtime.config_epoch)
                req_key = (raw_source_text, runtime.config_signature, dispatch_epoch, id(doc), index)
                if self._dual_source_inflight != req_key:
                    self._dual_source_gen += 1
                    gen = self._dual_source_gen
                    self._dual_source_inflight = req_key
                    epoch = runtime.config_epoch
                    ctrl_ref = weakref.ref(self)

                    def _on_dual_source_done(result: Any) -> None:
                        ctrl = ctrl_ref()
                        if ctrl is None or ctrl.destroyed:
                            return
                        host = ctrl.app
                        if host is None or getattr(host, "_destroyed", False):
                            return
                        rt = getattr(host, "_mecab_runtime", None)
                        if rt is None:
                            return
                        if ctrl._dual_source_gen != gen:
                            return
                        if ctrl._dual_source_inflight == req_key:
                            ctrl._dual_source_inflight = None
                        if rt.config_epoch != epoch:
                            return
                        if not ctrl.active:
                            return
                        if bool(getattr(getattr(host, "var_continuous_view", None), "get", lambda: False)()):
                            return
                        if getattr(host, "current_doc", None) is not doc:
                            return
                        if int(getattr(host, "current_box_idx", -1)) != index:
                            return
                        if getattr(host, "is_box0_active", False):
                            return
                        cur_tr = str(
                            getattr(host, "var_raw_text_transform", None).get()
                            if getattr(host, "var_raw_text_transform", None) is not None else "Original"
                        )
                        if cur_tr.strip().lower() != "mecab":
                            return
                        if getattr(result, "error", None):
                            ctrl._set_source_body_mode("text")
                            return
                        try:
                            if ctrl.source_text is not None and ctrl.source_text.winfo_exists():
                                ctrl.source_text.configure(state="normal")
                                ctrl.source_text.delete("1.0", "end")
                                ctrl.source_text.insert("1.0", result.inline_text)
                                ctrl.source_text.configure(state="disabled")
                        except Exception:
                            pass
                        rv = getattr(ctrl, "source_ruby_view", None)
                        cur_cfg = rt.config
                        if (
                            cur_cfg.render_style == "ruby"
                            and cur_cfg.reading_target != "none"
                            and rv is not None
                            and rv.winfo_exists()
                        ):
                            ctrl._apply_source_ruby_theme()
                            rv.set_tokens(result.tokens)
                            ctrl._set_source_body_mode("ruby")
                        else:
                            ctrl._set_source_body_mode("text")
                        ctrl._sync_geometry_parity()

                    runtime.request_async("dual_source", raw_source_text, _on_dual_source_done)
                    sched = getattr(app, "_schedule_mecab_poll", None)
                    if callable(sched):
                        sched()
            else:
                self._dual_source_inflight = None
                self._dual_source_gen += 1

        self._sync_geometry_parity()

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

    def _resolve_source_palette(self) -> tuple[str, str, Any]:
        app = self.app
        theme = app.theme
        raw_widget = getattr(app, "txt_raw_text", None)
        if raw_widget is not None and raw_widget.winfo_exists():
            bg = raw_widget.cget("bg")
            fg = raw_widget.cget("fg")
            font = raw_widget.cget("font")
        else:
            bg = _compute_readonly_tint(theme["bg_editor"])
            fg = best_contrast_fg(bg, theme["fg_text"], "#ffffff")
            font = app._get_dialogue_font_tuple(app.dialogue_font_size)
        return bg, fg, font

    def apply_theme(self, *, sync_pool: bool = True) -> None:
        app = self.app
        if app is None or not hasattr(self, "source_text"):
            return
        try:
            theme = app.theme
            bg, fg, font = self._resolve_source_palette()
            panel_bg = theme["bg_panel"]
            border_col = theme["border"]
            u_sz = int(getattr(app, "prefs", {}).get("ui_font_size", 9) or 9)
            self.split.configure(bg=panel_bg)
            self.target_frame.configure(bg=panel_bg)
            self.source_frame.configure(bg=panel_bg)
            self.header.configure(bg=panel_bg)
            self.source_body_row.configure(bg=panel_bg)
            self.source_title.configure(bg=panel_bg, fg=theme["fg_text"])
            prov_lbl = getattr(self, "provenance", None)
            if prov_lbl is not None and prov_lbl.winfo_exists():
                prov_lbl.configure(
                    bg=panel_bg,
                    fg=theme["fg_muted"],
                    font=("Segoe UI", max(8, u_sz - 1)),
                )
            try:
                ttk.Style(self.header).configure(
                    "DualHdr.TButton",
                    padding=(6, 0),
                    font=("Segoe UI", max(8, u_sz - 1)),
                )
            except Exception:
                pass
            target_header = getattr(app, "lbl_dual_target", None)
            if target_header is not None:
                target_header.configure(bg=panel_bg, fg=theme["fg_text"])
            from ui.theme_utils import get_text_selection_palette
            sel_pal = get_text_selection_palette(theme)
            self.source_text.configure(
                bg=bg,
                fg=fg,
                insertbackground=theme["misora_pink"],
                selectbackground=sel_pal["bg"],
                selectforeground=sel_pal["fg"],
                inactiveselectbackground=sel_pal["inactive_bg"],
                highlightbackground=border_col,
                highlightcolor=border_col,
                font=font,
            )
            self._apply_source_ruby_theme()
            box0_meta = getattr(self, "source_box0_meta", None)
            if box0_meta is not None:
                box0_meta.configure(bg=panel_bg)
                for row in (self._src_box0_row_title, self._src_box0_row_sub, self._src_box0_row_sum_hdr):
                    row.configure(bg=panel_bg)
                for lbl in (self._src_box0_lbl_title, self._src_box0_lbl_sub, self._src_box0_lbl_sum):
                    lbl.configure(bg=panel_bg, fg=theme["fg_text"], font=("Segoe UI", u_sz, "bold"))
                self._src_box0_lbl_ro.configure(bg=panel_bg, fg=theme["fg_muted"], font=("Segoe UI", max(8, u_sz - 1)))
                for ent in (self.source_box0_title, self.source_box0_subtitle):
                    ent.configure(
                        readonlybackground=bg,
                        bg=bg,
                        fg=fg,
                        font=font,
                        highlightbackground=border_col,
                        highlightcolor=border_col,
                    )
            self._sync_source_ruler_alignment()
        except Exception:
            pass
        self._update_button_state()
        if sync_pool:
            all_script = bool(getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)())
            if self.active and all_script:
                self._sync_pool_cards()

    def _apply_pool_card_dual_layout(self, card: Any, dual_active: bool) -> None:
        app = self.app
        if app is None:
            return
        source = getattr(card, "txt_source", None)
        target = getattr(card, "txt_body", None)
        body_wrap = getattr(card, "body_wrap", None)
        dual_hdr = getattr(card, "dual_hdr", None)
        lbl_speaker = getattr(card, "lbl_speaker", None)
        if source is None or target is None:
            return
        as_body_w = int(getattr(app, "_as_body_w", 480) or 480)
        as_body_h = int(getattr(app, "_as_body_h", 70) or 70)
        if dual_active:
            if lbl_speaker is not None:
                try:
                    if lbl_speaker.winfo_manager() == "pack":
                        lbl_speaker.pack_forget()
                except Exception:
                    pass
            if dual_hdr is not None and body_wrap is not None:
                try:
                    if dual_hdr.winfo_manager() != "pack":
                        dual_hdr.pack(fill="x", padx=(4, 6), pady=(0, 2), before=body_wrap)
                except Exception:
                    pass
            if body_wrap is not None:
                card_w = int(getattr(app, "_as_current_card_w", 0) or 0)
                if card_w <= 1:
                    try:
                        card_w = int(card.winfo_width() or 0)
                    except Exception:
                        card_w = 0
                # Account for ~24px left rail + tight outer/inner padding.
                dual_w = max(as_body_w, card_w - 40) if card_w > 40 else as_body_w
                body_wrap.configure(width=dual_w, height=as_body_h)
                body_wrap.pack_configure(fill="x", anchor="w", padx=(4, 6), pady=(0, 5))
            source.pack(side="left", fill="both", expand=True, before=target)
            source.pack_configure(padx=(0, 6))
            target.pack_configure(side="left", fill="both", expand=True)
        else:
            source.pack_forget()
            if dual_hdr is not None:
                try:
                    if dual_hdr.winfo_manager() == "pack":
                        dual_hdr.pack_forget()
                except Exception:
                    pass
            if lbl_speaker is not None:
                try:
                    if lbl_speaker.winfo_manager() != "pack":
                        badge = getattr(card, "lbl_badge", None)
                        if badge is not None and badge.winfo_manager() == "pack":
                            lbl_speaker.pack(side="left", padx=(0, 6), after=badge)
                        else:
                            lbl_speaker.pack(side="left", padx=(0, 6))
                except Exception:
                    pass
            if body_wrap is not None:
                body_wrap.configure(width=as_body_w, height=as_body_h)
                body_wrap.pack_configure(fill="none", anchor="w", padx=(4, 6), pady=(0, 5))
            target.pack_configure(side="top", fill="both", expand=True)

    @staticmethod
    def _pool_slot_key(card: Any) -> str:
        win_id = getattr(card, "win_id", None)
        return f"as_slot:{win_id if win_id is not None else id(card)}"

    def populate_pool_card_source(self, card: Any, box_index: int) -> None:
        """Populate one recycled card's source cell (strictly Inline Parentheses in All Script v1)."""
        app = self.app
        source = getattr(card, "txt_source", None)
        if app is None or source is None:
            return
        all_script = bool(getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)())
        if not (self.active and all_script):
            self._apply_pool_card_dual_layout(card, False)
            return
        lookup = getattr(app, "_tier2_original", None)
        verified = lookup(box_index) if callable(lookup) else None
        original = verified if verified is not None else self._snapshot_for_index(box_index)
        raw_source_text = format_snapshot_clean_text(original) if original is not None else ""
        text = self._format_original(original, box_index) if original is not None else (
            "Original snapshot unavailable (ambiguous or unmatched)."
        )
        doc = getattr(app, "current_doc", None)
        cur_speaker = ""
        if doc is not None and 0 <= box_index < len(getattr(doc, "boxes", ()) or ()):
            cur_speaker = str(getattr(doc.boxes[box_index], "speaker", "") or "")
        src_actor = format_dual_actor_label(
            "Source",
            getattr(original, "speaker", "") if original is not None else "",
            has_doc=bool(doc),
            is_box0=False,
            snapshot_available=original is not None,
        )
        tgt_actor = format_dual_actor_label(
            "Target",
            cur_speaker,
            has_doc=bool(doc),
            is_box0=False,
            snapshot_available=True,
        )
        try:
            theme = app.theme
            from ui.theme_utils import get_text_selection_palette
            source_bg, source_fg, source_font = self._resolve_source_palette()
            sel_pal = get_text_selection_palette(theme)
            source.configure(
                state="normal",
                bg=source_bg,
                fg=source_fg,
                selectbackground=sel_pal["bg"],
                selectforeground=sel_pal["fg"],
                inactiveselectbackground=sel_pal["inactive_bg"],
                font=source_font,
                wrap="none",
            )
            source.delete("1.0", "end")
            source.insert("1.0", text)
            source.configure(state="disabled")
            lbl_src = getattr(card, "lbl_dual_src_actor", None)
            lbl_tgt = getattr(card, "lbl_dual_tgt_actor", None)
            if lbl_src is not None and lbl_src.winfo_exists():
                lbl_src.configure(text=src_actor)
                dual_hdr = getattr(card, "dual_hdr", None)
                lbl_prov = getattr(card, "lbl_dual_src_provenance", None)
                if lbl_prov is None and dual_hdr is not None and dual_hdr.winfo_exists():
                    lbl_prov = tk.Label(
                        dual_hdr,
                        text="",
                        font=("Segoe UI", 7),
                        anchor="e",
                    )
                    lbl_prov.grid(row=0, column=0, sticky="e", padx=(0, 6))
                    card.lbl_dual_src_provenance = lbl_prov
                if lbl_prov is not None and lbl_prov.winfo_exists():
                    badge = (
                        "Tier-2 Verified" if verified is not None
                        else "Tier-1" if original is not None
                        else "Unverified"
                    )
                    lbl_prov.configure(
                        text=badge,
                        bg=theme["bg_panel"],
                        fg=theme["fg_muted"],
                    )
            if lbl_tgt is not None and lbl_tgt.winfo_exists():
                lbl_tgt.configure(text=tgt_actor)
            self._apply_pool_card_dual_layout(card, self.active and all_script)
        except Exception:
            pass

        # Async MeCab dispatch for All Script + Dual cache misses (Inline Parentheses only).
        # Note: all_script_view._layout_as_visible_cards() binds card.bound_box_idx BEFORE unhiding
        # recycled cards, so bound_box_idx == box_index is the authoritative visibility binding here.
        slot_key = self._pool_slot_key(card)
        runtime = getattr(app, "_mecab_runtime", None)
        transform = str(
            getattr(app, "var_raw_text_transform", None).get()
            if getattr(app, "var_raw_text_transform", None) is not None else "Original"
        )
        is_mecab = transform.strip().lower() == "mecab"
        cached = (
            runtime.get_cached(raw_source_text)
            if (is_mecab and runtime is not None and raw_source_text and callable(getattr(runtime, "get_cached", None)))
            else None
        )
        card_bound = (
            bool(getattr(card, "winfo_exists", lambda: False)())
            and getattr(card, "bound_box_idx", None) == box_index
        )
        if (
            self.active
            and all_script
            and is_mecab
            and runtime is not None
            and original is not None
            and raw_source_text
            and cached is None
            and card_bound
        ):
            expected_uid = getattr(card, "bound_box_uid", None)
            dispatch_epoch = getattr(runtime, "dispatch_epoch", runtime.config_epoch)
            req_key = (raw_source_text, runtime.config_signature, dispatch_epoch, id(doc), box_index, expected_uid)
            if self._as_slot_inflight.get(slot_key) != req_key:
                gen = self._as_slot_gens.get(slot_key, 0) + 1
                self._as_slot_gens[slot_key] = gen
                self._as_slot_inflight[slot_key] = req_key
                epoch = runtime.config_epoch
                ctrl_ref = weakref.ref(self)
                card_ref = weakref.ref(card)

                def _on_pool_card_done(result: Any) -> None:
                    ctrl = ctrl_ref()
                    c = card_ref()
                    if ctrl is None or ctrl.destroyed or c is None:
                        return
                    host = ctrl.app
                    if host is None or getattr(host, "_destroyed", False):
                        return
                    rt = getattr(host, "_mecab_runtime", None)
                    if rt is None:
                        return
                    if ctrl._as_slot_gens.get(slot_key) != gen:
                        return
                    if ctrl._as_slot_inflight.get(slot_key) == req_key:
                        ctrl._as_slot_inflight.pop(slot_key, None)
                    if rt.config_epoch != epoch:
                        return
                    if not ctrl.active:
                        return
                    if not bool(getattr(getattr(host, "var_continuous_view", None), "get", lambda: False)()):
                        return
                    cur_tr = str(
                        getattr(host, "var_raw_text_transform", None).get()
                        if getattr(host, "var_raw_text_transform", None) is not None else "Original"
                    )
                    if cur_tr.strip().lower() != "mecab":
                        return
                    if getattr(host, "current_doc", None) is not doc:
                        return
                    try:
                        if not c.winfo_exists():
                            return
                    except Exception:
                        return
                    if getattr(c, "bound_box_idx", None) != box_index:
                        return
                    if getattr(c, "bound_box_uid", None) != expected_uid:
                        return
                    if getattr(result, "error", None):
                        return
                    src_w = getattr(c, "txt_source", None)
                    if src_w is not None:
                        try:
                            if src_w.winfo_exists():
                                src_w.configure(state="normal")
                                src_w.delete("1.0", "end")
                                src_w.insert("1.0", result.inline_text)
                                src_w.configure(state="disabled")
                        except Exception:
                            pass

                runtime.request_async(slot_key, raw_source_text, _on_pool_card_done)
                sched = getattr(app, "_schedule_mecab_poll", None)
                if callable(sched):
                    sched()
        else:
            self._as_slot_inflight.pop(slot_key, None)
            self._as_slot_gens[slot_key] = self._as_slot_gens.get(slot_key, 0) + 1

    def _apply_box0_card_dual_layout(self, box0: Any, dual_active: bool) -> None:
        app = self.app
        if app is None or box0 is None:
            return
        split = getattr(box0, "box0_split", None)
        src_col = getattr(box0, "src_col", None)
        tgt_col = getattr(box0, "tgt_col", None)
        lbl_meta = getattr(box0, "lbl_meta", None)
        lbl_src_meta = getattr(box0, "lbl_src_meta", None)
        if split is None or src_col is None or tgt_col is None:
            return
        card_w = int(getattr(app, "_as_current_card_w", 0) or 0)
        if card_w <= 1:
            try:
                card_w = int(box0.winfo_width() or 0)
            except Exception:
                card_w = 0
        if dual_active:
            split.grid_columnconfigure(0, weight=1, uniform="box0_dual")
            split.grid_columnconfigure(1, weight=1, uniform="box0_dual")
            src_col.grid(row=0, column=0, sticky="nsew", padx=(4, 6), pady=(2, 6))
            tgt_col.grid(row=0, column=1, columnspan=1, sticky="nsew", padx=(6, 6), pady=(2, 6))
            wrap_w = max(140, ((card_w - 64) // 2) - 12) if card_w > 120 else 280
            if lbl_src_meta is not None:
                _sync_box0_meta_widget_height(lbl_src_meta, avail_w=wrap_w)
            if lbl_meta is not None:
                _sync_box0_meta_widget_height(lbl_meta, avail_w=wrap_w)
        else:
            src_col.grid_remove()
            split.grid_columnconfigure(0, weight=0, uniform="")
            split.grid_columnconfigure(1, weight=1, uniform="")
            tgt_col.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=(4, 6), pady=(2, 6))
            wrap_w = max(240, card_w - 52) if card_w > 120 else 560
            if lbl_meta is not None:
                _sync_box0_meta_widget_height(lbl_meta, avail_w=wrap_w)

    def populate_box0_card_source(self, box0: Any) -> None:
        """Populate and lay out Box 0 overview card left/right split for All Script + Dual."""
        app = self.app
        if app is None or box0 is None:
            return
        src_txt = getattr(box0, "txt_source_summary", None)
        src_meta_lbl = getattr(box0, "lbl_src_meta", None)
        src_col = getattr(box0, "src_col", None)
        tgt_col = getattr(box0, "tgt_col", None)
        split = getattr(box0, "box0_split", None)
        if src_txt is None or src_meta_lbl is None:
            return
        try:
            theme = app.theme
            card_bg = theme["bg_panel"]
            border_col = theme["border"]
            d_sz = int(getattr(app, "dialogue_font_size", getattr(app, "prefs", {}).get("dialogue_font_size", 11)))
            source_bg, source_fg, source_font = self._resolve_source_palette()
            orig_meta = self._original_box0_metadata()
            if split is not None:
                split.configure(bg=card_bg)
            if src_col is not None:
                src_col.configure(bg=card_bg)
            if tgt_col is not None:
                tgt_col.configure(bg=card_bg)
            _set_box0_meta_header_widget(
                src_meta_lbl,
                orig_meta.get("title", ""),
                orig_meta.get("subtitle", ""),
                theme,
                ("Segoe UI", max(8, d_sz - 2), "bold"),
            )
            from ui.theme_utils import get_text_selection_palette
            sel_pal = get_text_selection_palette(theme)
            src_txt.configure(
                state="normal",
                font=source_font,
                bg=source_bg,
                fg=source_fg,
                selectbackground=sel_pal["bg"],
                selectforeground=sel_pal["fg"],
                inactiveselectbackground=sel_pal["inactive_bg"],
                wrap="word",
            )
            src_txt.delete("1.0", "end")
            src_txt.insert("1.0", orig_meta["summary"])
            src_txt.configure(state="disabled")
            all_script = bool(
                getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)()
            )
            self._apply_box0_card_dual_layout(box0, self.active and all_script)
        except Exception:
            pass

    def _sync_pool_cards(self) -> None:
        app = self.app
        if app is None:
            return
        all_script = bool(getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)())
        box0 = getattr(app, "_as_box0_card", None)
        if box0 is not None and hasattr(box0, "txt_source_summary"):
            try:
                if box0.winfo_exists():
                    if self.active and all_script and getattr(app, "current_doc", None) and app.current_doc.has_metadata():
                        self.populate_box0_card_source(box0)
                    else:
                        self._apply_box0_card_dual_layout(box0, False)
            except Exception:
                pass
        cards = list(getattr(app, "_as_card_pool", ()) or ())
        active_slot_keys = {self._pool_slot_key(c) for c in cards}
        for stale_key in list(self._as_slot_gens.keys()):
            if stale_key not in active_slot_keys:
                self._as_slot_gens.pop(stale_key, None)
                self._as_slot_inflight.pop(stale_key, None)
        for card in cards:
            source = getattr(card, "txt_source", None)
            target = getattr(card, "txt_body", None)
            if source is None or target is None:
                continue
            try:
                if self.active and all_script and getattr(card, "bound_box_idx", None) is not None:
                    self.populate_pool_card_source(card, int(card.bound_box_idx))
                else:
                    self._apply_pool_card_dual_layout(card, False)
            except Exception:
                pass
        sched = getattr(app, "_schedule_pixel_ruler_redraw", None)
        if callable(sched):
            sched()

    def destroy(self) -> None:
        if self.destroyed:
            return
        self.destroyed = True
        app = self.app
        for widget, seq, func_id in self._widget_bindings:
            try:
                if widget is not None and widget.winfo_exists():
                    widget.unbind(seq, func_id)
            except Exception:
                pass
        self._widget_bindings.clear()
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
        self._snapshot_cache_key = None
        self._snapshot_cache_map = {}
        self._snapshot_signatures = []
        self._dual_source_inflight = None
        self._as_slot_gens.clear()
        self._as_slot_inflight.clear()
        ruby_view = getattr(self, "source_ruby_view", None)
        if ruby_view is not None:
            try:
                ruby_view.destroy()
            except Exception:
                pass
        self.source_ruby_view = None
        self.app = None
        self.split = None
        self.source_frame = None
        self.target_frame = None
        self.header = None
        self.source_title = None
        self.btn_xuat_backup = None
        self.btn_restore_original = None
        self.provenance = None
        self._provenance_tooltip = None
        self.source_ruler_spacer = None
        self.source_box0_meta = None
        self._src_box0_row_title = None
        self._src_box0_row_sub = None
        self._src_box0_row_sum_hdr = None
        self._src_box0_lbl_title = None
        self._src_box0_lbl_sub = None
        self._src_box0_lbl_sum = None
        self._src_box0_lbl_ro = None
        self.source_box0_title = None
        self.source_box0_subtitle = None
        self.source_body_row = None
        self.source_scroll_x = None
        self.restore_button = None
        self.restore_tooltip = None
        self.button_tooltip = None
        self.transform = None
        self.source_text = None
