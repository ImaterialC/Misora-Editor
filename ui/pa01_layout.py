"""PA-01 UI layout helpers.

Pure presentation helpers only. This module deliberately has no dependency on
MisoraApp or the legacy host module.
"""
from __future__ import annotations

from typing import Any, Optional

PA01_NARROW_WIDTH = 1000


def sync_select_box_placement(app: Any) -> None:
    """Place the always-active current-box selector in the ruler gutter or fallback strip."""
    canvas = getattr(app, "ruler_clean", None)
    item_id = getattr(app, "_pa01_select_box_canvas_item", None)
    fallback = getattr(app, "selection_fallback_strip", None)
    if canvas is None or item_id is None or fallback is None:
        return
    try:
        if not canvas.winfo_exists() or not fallback.winfo_exists():
            return
        continuous = bool(getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)())
        box0_active = bool(getattr(app, "is_box0_active", False))
        use_gutter_corner = (
            bool(getattr(app, "show_line_numbers", False))
            and bool(getattr(app, "show_column_ruler", False))
            and not box0_active
            and not continuous
        )
        needs_fallback = not continuous and not use_gutter_corner
        canvas.itemconfigure(item_id, state="normal" if use_gutter_corner else "hidden")
        if not needs_fallback:
            fallback.pack_forget()
        elif fallback.winfo_manager() != "pack":
            anchor = (
                getattr(app, "panel_box0_metadata", None)
                if box0_active
                else getattr(app, "clean_editor_row", None)
            )
            if anchor is not None and anchor.winfo_exists():
                fallback.pack(fill="x", before=anchor, padx=(0, 2), pady=(0, 2))
            else:
                fallback.pack(fill="x", padx=(0, 2), pady=(0, 2))
    except Exception:
        # Layout refresh is best-effort during widget construction/teardown.
        return


def apply_pa01_adaptive_controls(app: Any, width: Optional[int] = None) -> bool:
    """Switch ribbon actions between labeled and compact icon-first presentations."""
    try:
        measured = int(width if width is not None else app.winfo_width())
    except Exception:
        measured = 0
    compact = 0 < measured < PA01_NARROW_WIDTH
    app._pa01_compact_mode = compact
    adaptive_widgets = []
    for name in getattr(app, "_pa01_adaptive_button_names", ()):
        widget = getattr(app, name, None)
        if widget is not None:
            adaptive_widgets.append(widget)
    format_buttons = getattr(app, "btn_format_buttons", {})
    if isinstance(format_buttons, dict):
        adaptive_widgets.extend(format_buttons.values())

    for widget in adaptive_widgets:
        try:
            if not widget.winfo_exists():
                continue
            if not hasattr(widget, "_pa01_wide_label"):
                widget._pa01_wide_label = str(widget.cget("text") or "")
            label = str(getattr(widget, "_pa01_wide_label", "") or "")
            fallback = getattr(widget, "_pa01_compact_label", label[:1] or "•")
            has_image = bool(str(widget.cget("image") or ""))
            compact_width = max(2, min(3, len(fallback)))
            widget_class = str(widget.winfo_class()) if hasattr(widget, "winfo_class") else ""
            classic_image_widget = widget_class in {"Button", "Checkbutton"} and has_image
            # Tk classic Button/Checkbutton switch width to PIXELS when an image is set.
            # Never pass character-count widths (2..N) to those image-bearing controls.
            if classic_image_widget:
                # Use the actual Tk image dimensions so DPI-aware PhotoImages keep a small
                # border/padding allowance instead of being clipped by a fixed 26px cap.
                image_pixel_width = 0
                try:
                    image_pixel_width = int(
                        widget.tk.call("image", "width", str(widget.cget("image")))
                    )
                except Exception:
                    pass
                pixel_width = max(26, image_pixel_width + 8) if compact else 0
            else:
                # ttk always uses text units; classic text-only controls also use character units.
                pixel_width = compact_width if compact else max(0, len(label) + 2)
            options = {
                "text": fallback if compact and not has_image else ("" if compact else label),
                "compound": "none" if compact else "left",
                "width": pixel_width,
            }
            if widget_class not in {"TButton", "TCheckbutton"}:
                options.update({"padx": 0 if compact else 4, "pady": 0 if compact else 1})
            widget.configure(**options)
        except Exception:
            continue
    return compact


def sync_pa01_header_grid(app: Any, width: Optional[int] = None) -> bool:
    """Use equal side tracks on wide headers and relax them at snap widths to prevent collisions."""
    header = getattr(app, "gd_header", None)
    if header is None:
        return False
    try:
        measured = int(width if width is not None else app.winfo_width())
    except Exception:
        measured = 0
    if measured <= 0:
        return False
    uniform = "hdr_side" if measured >= PA01_NARROW_WIDTH else ""
    try:
        if not header.winfo_exists():
            return False
        header.grid_columnconfigure(0, weight=1, uniform=uniform)
        header.grid_columnconfigure(1, weight=0, uniform="")
        header.grid_columnconfigure(2, weight=1, uniform=uniform)
    except Exception:
        return False
    app._pa01_header_uniform = bool(uniform)
    return bool(uniform)

def select_active_editor_text(app: Any) -> None:
    """Select the full contents of the currently active editor widget."""
    try:
        widget = app._get_active_text_widget()
    except Exception:
        widget = getattr(app, "txt_dialogue", None)
    if widget is None:
        return
    try:
        if not widget.winfo_exists():
            return
        widget.focus_set()
        if hasattr(widget, "tag_add"):
            widget.tag_add("sel", "1.0", "end-1c")
            widget.mark_set("insert", "end-1c")
            widget.see("insert")
        elif hasattr(widget, "selection_range"):
            widget.selection_range(0, "end")
            widget.icursor("end")
    except Exception:
        return


def apply_pa01_responsive_panels(app: Any, width: Optional[int] = None) -> bool:
    """Collapse docked navigation into side rails below the PA-01 snap threshold."""
    try:
        measured = int(width if width is not None else app.winfo_width())
    except Exception:
        measured = 0
    if measured <= 0:
        return bool(getattr(app, "_pa01_narrow_mode", False))
    narrow = measured < PA01_NARROW_WIDTH
    previous = getattr(app, "_pa01_narrow_mode", None)
    if previous is narrow:
        return narrow

    if narrow:
        app._pa01_restore_left_on_wide = not bool(getattr(app, "_dock_collapsed", False))
        app._pa01_restore_right_on_wide = bool(getattr(app, "_side_drawer_visible", False))
        app._pa01_restore_right_tab = getattr(app, "_side_drawer_tab", "mtl")
        if app._pa01_restore_left_on_wide and hasattr(app, "_set_left_panel_visible"):
            app._set_left_panel_visible(False)
        if app._pa01_restore_right_on_wide and hasattr(app, "_close_side_drawer"):
            app._close_side_drawer()
        right_rail = getattr(app, "right_rail", None)
        if right_rail is not None and right_rail.winfo_exists() and right_rail.winfo_manager() != "pack":
            right_rail.pack(side="right", fill="y", padx=(0, 2), pady=(2, 2))
    else:
        right_rail = getattr(app, "right_rail", None)
        if right_rail is not None:
            try:
                right_rail.pack_forget()
            except Exception:
                pass
        if getattr(app, "_pa01_restore_left_on_wide", False) and bool(getattr(app, "_dock_collapsed", False)):
            if hasattr(app, "_set_left_panel_visible"):
                app._set_left_panel_visible(True)
        if getattr(app, "_pa01_restore_right_on_wide", False):
            try:
                app._open_side_drawer(getattr(app, "_pa01_restore_right_tab", "mtl"))
            except Exception:
                pass
        app._pa01_restore_left_on_wide = False
        app._pa01_restore_right_on_wide = False

    app._pa01_narrow_mode = narrow
    return narrow

def update_voice_cue_badge(app: Any, voice_cue: Any, segment_count: int) -> None:
    """Render a compact speaker-icon voice-cue badge and retain the full value in its tooltip."""
    raw_cue = str(voice_cue or "").strip()
    segment_suffix = f" ({segment_count} segs)" if segment_count > 1 else ""
    if raw_cue:
        available = max(8, 27 - len(segment_suffix))
        shown = raw_cue if len(raw_cue) <= available else raw_cue[: max(1, available - 1)] + "…"
        display = f"🔊 {shown}{segment_suffix}"
        tip_text = f"Voice Cue — {raw_cue}{segment_suffix}"
    elif segment_count > 1:
        display = f"🔊{segment_suffix}"
        tip_text = f"Voice Cue — No voice command; {segment_count} text segments"
    else:
        display = ""
        tip_text = "Voice Cue — No voice command"
    try:
        label = getattr(app, "lbl_voice_cue", None)
        if label is not None and label.winfo_exists():
            label.config(text=display)
            tooltip = getattr(label, "_tooltip", None)
            if tooltip is not None:
                tooltip.text = tip_text
        badge = getattr(app, "lbl_segs_badge", None)
        if badge is not None and badge.winfo_exists():
            badge.config(text="")
    except Exception:
        pass
    sync_select_box_placement(app)

def sync_pa01_view_segments(app: Any) -> None:
    """Apply high-contrast selected/unselected colors to the Dialogue / All Script segments."""
    theme = getattr(app, "theme", {}) or {}
    selected_bg = "#4b2e68"
    selected_fg = "#ffffff"
    normal_bg = str(theme.get("bg_editor", "#f5f5f5"))
    normal_fg = str(theme.get("fg_text", "#202020"))
    selected = bool(getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)())
    for name, value in (("cb_dialogue_mode", False), ("cb_cont", True)):
        widget = getattr(app, name, None)
        if widget is None:
            continue
        active = selected is value
        bg = selected_bg if active else normal_bg
        fg = selected_fg if active else normal_fg
        try:
            if widget.winfo_exists():
                widget.configure(
                    bg=bg,
                    fg=fg,
                    activebackground=bg,
                    activeforeground=fg,
                    selectcolor=bg,
                    disabledforeground=fg,
                    relief="sunken" if active else "flat",
                )
        except Exception:
            continue
