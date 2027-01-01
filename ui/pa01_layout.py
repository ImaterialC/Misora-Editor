"""PA-01 UI layout helpers.

Pure presentation helpers only. This module deliberately has no dependency on
MisoraApp or the legacy host module.
"""
from __future__ import annotations

import re
import tkinter as tk
from typing import Any, Dict, List, Optional, Tuple

from assets.icon import get_icon, get_pa01_icon
from core.continuation_box import is_artificial_box
from ui.theme_utils import HEX_COLOR_RE, action_colors, best_contrast_fg, wcag_relative_luminance

PA01_NARROW_WIDTH = 1000
PA01_COMPACT_TOOLBAR_WIDTH = 760
PA01_DRAWER_WIDTH = 330
# Keep the right_frame minimum available to the editor even with the left rail.
PA01_MIN_EDITOR_WIDTH = 420
_NARROW_CHROME_WIDTH = 2 * 8 + 2 + 6 + 30  # outer padding, borders, sash, padded rail
BOX0_SUMMARY_MAX_DIGITS = 57
BOX0_SUMMARY_MAX_LINES = 5
_PLAIN_NGUI_TAG_RE = re.compile(r"\[/?[^\]]+\]")


def set_tooltip_text(widget: Any, tip_text: str) -> None:
    """Update a widget's ToolTip via set_text(), falling back to .text for test doubles."""
    tooltip = getattr(widget, "_tooltip", None)
    if tooltip is None:
        return
    setter = getattr(tooltip, "set_text", None)
    if callable(setter):
        setter(tip_text)
    else:
        tooltip.text = tip_text


_CONTINUATION_PREFIX = "Insert Continuation Box — "
_DELETE_ARTIFICIAL_PREFIX = "Delete Inserted Box — "
_OPEN_STORY = "Open a story file first"
INITIAL_INSERT_TIP = _CONTINUATION_PREFIX + _OPEN_STORY


def box_action_state(app: Any) -> Tuple[Optional[str], bool]:
    """Return the continuation blocker (None if eligible) and chooser availability."""
    fields = vars(app)
    if fields.get("subtitle_session"):
        return "Unavailable in Movie Subtitle mode", False
    doc = fields.get("current_doc")
    if doc is None:
        return _OPEN_STORY, False

    boxes = getattr(doc, "boxes", None)
    idx = fields.get("current_box_idx")
    valid = bool(boxes) and isinstance(idx, int) and not isinstance(idx, bool) and 0 <= idx < len(boxes)
    meta = bool(fields.get("is_box0_active"))
    if not getattr(doc, "supports_structural_edits", True):
        # The chooser still supports replacing selected dialogue boxes.
        reason = (
            "Unavailable for LipSyncOthers bundles"
            if getattr(doc, "doc_kind", "") == "lipsync_others"
            else "This document does not support insertion"
        )
        return reason, bool(boxes) and (meta or valid)
    if not boxes:
        return "This story has no dialogue box to continue", True
    if meta:
        return "Select a dialogue box after Meta (Dialogue Box #0)", True
    if not valid:
        return "Select a dialogue box to continue", False
    return None, True


def delete_artificial_action_state(app: Any) -> Tuple[Optional[str], bool, bool]:
    """Return (disabled_reason, show_row2_delete, can_delete) supporting single pointer and _selected_boxes."""
    fields = vars(app)
    if fields.get("subtitle_session"):
        return "Unavailable in Movie Subtitle mode", False, False
    doc = fields.get("current_doc")
    if doc is None:
        return _OPEN_STORY, False, False
    if not getattr(doc, "supports_structural_edits", True):
        return "Unavailable for this document type", False, False
    boxes = getattr(doc, "boxes", None)
    if not boxes:
        return "Select an inserted continuation box to delete", False, False

    def _is_locked_idx(i: int) -> bool:
        lock_fn = getattr(app, "is_box_locked", None)
        if callable(lock_fn):
            try:
                return bool(lock_fn(i))
            except Exception:
                return False
        locked_set = fields.get("_locked_boxes")
        return isinstance(locked_set, (set, frozenset)) and i in locked_set

    raw_sel = fields.get("_selected_boxes")
    selected_indices = (
        sorted(
            i for i in raw_sel
            if isinstance(i, int) and not isinstance(i, bool) and 0 <= i < len(boxes)
        )
        if isinstance(raw_sel, (set, frozenset, list, tuple))
        else []
    )

    if selected_indices:
        art_in_sel = [i for i in selected_indices if is_artificial_box(doc, i)]
        deletable = [i for i in art_in_sel if not _is_locked_idx(i)]
        if not art_in_sel:
            return (
                "No deletable inserted boxes in selection — original story boxes are protected",
                False,
                False,
            )
        if not deletable:
            return "Unlock selected inserted box(es) (Ctrl+L) before deleting", True, False
        return None, True, True

    if bool(fields.get("is_box0_active")):
        return "Meta (Dialogue Box #0) cannot be deleted", False, False
    idx = fields.get("current_box_idx")
    if isinstance(idx, bool) or not isinstance(idx, int) or not (0 <= idx < len(boxes)):
        return "Select an inserted continuation box to delete", False, False
    if not is_artificial_box(doc, idx):
        return "Only inserted continuation boxes can be deleted (original story boxes are protected)", False, False
    if _is_locked_idx(idx):
        return "Unlock this inserted box (Ctrl+L) before deleting", True, False
    return None, True, True


def sync_box_actions(app: Any) -> None:
    """Keep Insert, Delete Inserted Box, and the independent Paste chooser in sync."""
    from tkinter import TclError

    reason, can_paste = box_action_state(app)
    can_insert = reason is None
    del_reason, show_del_btn, can_delete = delete_artificial_action_state(app)
    fields = vars(app)
    doc = fields.get("current_doc")
    boxes = getattr(doc, "boxes", None) if doc is not None else None
    cur_idx = fields.get("current_box_idx")
    active_is_artificial = (
        not bool(fields.get("subtitle_session"))
        and not bool(fields.get("is_box0_active"))
        and bool(boxes)
        and isinstance(cur_idx, int)
        and not isinstance(cur_idx, bool)
        and 0 <= cur_idx < len(boxes)
        and is_artificial_box(doc, cur_idx)
    )

    def _is_locked_idx(i: int) -> bool:
        lock_fn = getattr(app, "is_box_locked", None)
        if callable(lock_fn):
            try:
                return bool(lock_fn(i))
            except Exception:
                return False
        locked_set = fields.get("_locked_boxes")
        return isinstance(locked_set, (set, frozenset)) and i in locked_set

    raw_sel = fields.get("_selected_boxes")
    selected_indices = (
        sorted(
            i for i in raw_sel
            if isinstance(i, int) and not isinstance(i, bool) and boxes and 0 <= i < len(boxes)
        )
        if isinstance(raw_sel, (set, frozenset, list, tuple))
        else []
    )
    multi_deletable_count = (
        len([i for i in selected_indices if is_artificial_box(doc, i) and not _is_locked_idx(i)])
        if selected_indices
        else 0
    )

    button = fields.get("btn_box_insert")
    if button is not None:
        try:
            if button.winfo_exists():
                cursor = "hand2" if can_insert else "arrow"
                # Preserve Tk's transient active state while the pointer is over Insert.
                was_enabled = button.cget("state") != "disabled"
                if was_enabled != can_insert:
                    button.configure(state="normal" if can_insert else "disabled", cursor=cursor)
                elif button.cget("cursor") != cursor:
                    button.configure(cursor=cursor)
                tip = _CONTINUATION_PREFIX + (
                    reason or "Add a blank dialogue box after this one with the same speaker and no audio or lip-sync"
                )
                if getattr(getattr(button, "_tooltip", None), "text", None) != tip:
                    set_tooltip_text(button, tip)
        except TclError:
            pass  # The menu may outlive the toolbar during teardown.

    badge = fields.get("lbl_inserted_badge")
    del_btn = fields.get("btn_delete_artificial_box")
    if badge is not None:
        try:
            if badge.winfo_exists():
                mgr = badge.winfo_manager()
                if active_is_artificial:
                    if not mgr:
                        badge.pack(side="left", padx=(4, 2))
                elif mgr:
                    badge.pack_forget()
        except TclError:
            pass
    if del_btn is not None:
        try:
            if del_btn.winfo_exists():
                mgr = del_btn.winfo_manager()
                if show_del_btn:
                    label_text = (
                        f"Delete Selected ({multi_deletable_count})"
                        if (selected_indices and multi_deletable_count > 0)
                        else "Delete Box"
                    )
                    cursor = "hand2" if can_delete else "arrow"
                    cfg: Dict[str, Any] = {}
                    if (del_btn.cget("state") != "disabled") != can_delete:
                        cfg["state"] = "normal" if can_delete else "disabled"
                    if del_btn.cget("cursor") != cursor:
                        cfg["cursor"] = cursor
                    if str(del_btn.cget("text") or "") != label_text:
                        cfg["text"] = label_text
                    if cfg:
                        del_btn.configure(**cfg)
                    del_tip = _DELETE_ARTIFICIAL_PREFIX + (
                        del_reason
                        or (
                            f"Remove {multi_deletable_count} selected inserted continuation box(es) (Ctrl+Alt+Backspace)"
                            if selected_indices
                            else "Remove this inserted continuation box (Ctrl+Alt+Backspace)"
                        )
                    )
                    if getattr(getattr(del_btn, "_tooltip", None), "text", None) != del_tip:
                        set_tooltip_text(del_btn, del_tip)
                    if not mgr:
                        del_btn.pack(side="left", padx=(2, 4))
                elif mgr:
                    del_btn.pack_forget()
        except TclError:
            pass

    menu = fields.get("edit_menu")
    if menu is None:
        return
    for key, enabled in (
        ("_idx_edit_insert_continuation", can_insert),
        ("_idx_edit_delete_artificial", can_delete),
        ("_idx_edit_paste_boxes", can_paste),
    ):
        index = fields.get(key)
        if index is None:
            continue
        try:
            state = "normal" if enabled else "disabled"
            if menu.entrycget(index, "state") != state:
                menu.entryconfigure(index, state=state)
        except TclError:
            continue  # An entry can disappear independently of the other.


def _is_light_color_or_app(app: Any, bg_hex: Optional[str] = None) -> bool:
    if isinstance(bg_hex, str) and HEX_COLOR_RE.match(bg_hex):
        return wcag_relative_luminance(bg_hex) >= 0.179
    fn = getattr(app, "_is_light_theme", None)
    if callable(fn):
        try:
            return bool(fn())
        except Exception:
            pass
    theme = getattr(app, "theme", {}) or {}
    return wcag_relative_luminance(str(theme.get("bg_panel", "#ffffff"))) >= 0.179


def load_pa01_icon(
    app: Any,
    name: str,
    bg_hex: Optional[str] = None,
    size: Tuple[int, int] = (16, 16),
) -> Any:
    """Load a theme/background-contrast-aware PA-01 vector icon via app.get_icon when present."""
    is_light = _is_light_color_or_app(app, bg_hex)
    variant = "light" if is_light else "dark"
    getter = getattr(app, "get_icon", None)
    if callable(getter):
        return getter(f"pa01/{variant}/{name}", size, dpi_aware=True)
    return get_pa01_icon(name, is_light=is_light, size=size, master=app, dpi_aware=True)


def sync_dialogue_select_checkbox_icons(app: Any) -> None:
    """Apply uniform PA-01 vector checkbox icons to Dialogue ruler-gutter and fallback selectors."""
    selected = bool(getattr(getattr(app, "var_dialogue_box_sel", None), "get", lambda: False)())
    icon_name = "box_sel_all" if selected else "box_sel_none"
    theme = getattr(app, "theme", {}) or {}
    is_light = _is_light_color_or_app(app)
    gutter_bg = "#e8e8e8" if is_light else "#2d2d30"
    panel_bg = str(theme.get("bg_panel", "#ffffff"))
    specs = (
        ("cb_sel_box_gutter", gutter_bg, "none"),
        ("cb_sel_box_fallback", panel_bg, "left"),
    )
    for attr_name, bg_hex, compound_mode in specs:
        widget = getattr(app, attr_name, None)
        if widget is None:
            continue
        try:
            if not widget.winfo_exists():
                continue
            fg = best_contrast_fg(bg_hex, str(theme.get("fg_text", "#221833")), "#ffffff")
            ico = load_pa01_icon(app, icon_name, bg_hex=bg_hex, size=(14, 14))
            cfg: Dict[str, Any] = {
                "bg": bg_hex,
                "fg": fg,
                "activebackground": bg_hex,
                "activeforeground": fg,
                "disabledforeground": fg,
                "selectcolor": bg_hex,
                "indicatoron": False,
                "bd": 0,
                "relief": "flat",
                "overrelief": "flat",
                "offrelief": "flat",
                "highlightthickness": 0,
            }
            if ico is not None:
                cfg["image"] = ico
                cfg["compound"] = compound_mode
                widget._pa01_icon_ref = ico
            widget.configure(**cfg)
        except Exception:
            continue


def sync_edit_ribbon_visibility(app: Any, *, save_prefs: bool = False) -> None:
    """Show/hide Row 3 (edit_toolbar_row) based on var_show_edit_ribbon without adding PanelsMixin methods."""
    row = getattr(app, "edit_toolbar_row", None)
    if row is None:
        return
    try:
        if not row.winfo_exists():
            return
        show = bool(getattr(getattr(app, "var_show_edit_ribbon", None), "get", lambda: True)())
        if show:
            if row.winfo_manager() != "pack":
                speaker_row = getattr(app, "speaker_view_row", None)
                ngui_row = getattr(app, "ribbon_actions_row", None)
                if speaker_row is not None and speaker_row.winfo_exists() and speaker_row.winfo_manager() == "pack":
                    row.pack(fill="x", padx=6, pady=(0, 3), after=speaker_row)
                elif ngui_row is not None and ngui_row.winfo_exists() and ngui_row.winfo_manager() == "pack":
                    row.pack(fill="x", padx=6, pady=(0, 3), before=ngui_row)
                else:
                    row.pack(fill="x", padx=6, pady=(0, 3))
        elif row.winfo_manager() == "pack":
            row.pack_forget()
    except Exception:
        return
    if save_prefs:
        saver = getattr(app, "_save_user_prefs", None)
        if callable(saver):
            try:
                saver(silent=True)
            except Exception:
                pass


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
            if anchor is not None and anchor.winfo_exists() and anchor.winfo_manager() == "pack":
                fallback.pack(fill="x", before=anchor, padx=(0, 2), pady=(0, 2))
            else:
                fallback.pack(fill="x", padx=(0, 2), pady=(0, 2))
        dual = getattr(app, "_dual_view_controller", None)
        if dual is not None and hasattr(dual, "_sync_geometry_parity"):
            dual._sync_geometry_parity()
    except Exception:
        # Layout refresh is best-effort during widget construction/teardown.
        return


def format_box_counter_text(
    box_idx: int,
    total_boxes: int,
    is_box0: bool = False,
    compact: bool = False,
) -> str:
    """Return fixed-capsule center text: 'Meta' on Box 0, 'Box X / N' wide, 'X/N' compact."""
    if is_box0:
        return "Meta"
    if total_boxes <= 0:
        return "0/0" if compact else "Box 0 / 0"
    return f"{box_idx + 1}/{total_boxes}" if compact else f"Box {box_idx + 1} / {total_boxes}"


def sync_pa01_nav_capsule(
    app: Any,
    box_idx: Optional[int] = None,
    total_boxes: Optional[int] = None,
    is_box0: Optional[bool] = None,
) -> None:
    """Synchronize the segmented Row-1 nav capsule label and stationary fixed width (always full text)."""
    if box_idx is not None:
        app._pa01_nav_state = (int(box_idx), int(total_boxes or 0), bool(is_box0))
    b_idx, total, box0 = getattr(app, "_pa01_nav_state", (0, 0, False))
    lbl = getattr(app, "lbl_box_counter", None)
    if lbl is not None:
        try:
            if lbl.winfo_exists():
                lbl.configure(
                    text=format_box_counter_text(b_idx, total, is_box0=box0, compact=False),
                    width=11,
                    anchor="center",
                )
        except Exception:
            pass


def sync_pa01_footer_labels(app: Any, width: Optional[int] = None) -> bool:
    """Shorten footer labels below PA01_COMPACT_TOOLBAR_WIDTH and restore full labels when wide."""
    try:
        measured = int(width if width is not None else app.winfo_width())
    except Exception:
        measured = 0
    if measured <= 1:
        return bool(getattr(app, "_pa01_compact_mode", False))
    compact = measured < PA01_COMPACT_TOOLBAR_WIDTH
    footer_specs = (
        ("cb_sync_xuat", "Also update matching XUAT .txt dictionary on Save", "Sync XUAT"),
        ("btn_revert", " Revert Box", "Revert"),
        ("btn_save", " Inject / Export... (Ctrl+Shift+S)", "Inject"),
    )
    for attr_name, default_wide, default_compact in footer_specs:
        widget = getattr(app, attr_name, None)
        if widget is None:
            continue
        try:
            if not widget.winfo_exists():
                continue
            wide_lbl = str(getattr(widget, "_pa01_wide_label", default_wide) or default_wide)
            compact_lbl = str(getattr(widget, "_pa01_compact_label", default_compact) or default_compact)
            widget.configure(text=compact_lbl if compact else wide_lbl)
        except Exception:
            continue
    return compact


def apply_pa01_adaptive_controls(app: Any, width: Optional[int] = None) -> bool:
    """Switch Row 3/Row 4 ribbon actions and footer between labeled and compact presentations."""
    try:
        measured = int(width if width is not None else app.winfo_width())
    except Exception:
        measured = 0
    if measured <= 1:
        return bool(getattr(app, "_pa01_compact_mode", False))
    compact = measured < PA01_COMPACT_TOOLBAR_WIDTH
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
            compact_width = int(getattr(widget, "_pa01_compact_width", max(2, min(3, len(fallback)))))
            widget_class = str(widget.winfo_class()) if hasattr(widget, "winfo_class") else ""
            classic_image_widget = widget_class in {"Button", "Checkbutton"} and has_image
            tier_pady = int(getattr(widget, "_pa01_pady", 0) or 0)
            # Tk classic Button/Checkbutton switch width to PIXELS when an image is set.
            # Never pass character-count widths (2..N) to those image-bearing controls.
            if classic_image_widget:
                image_pixel_width = 0
                image_pixel_height = 0
                try:
                    img_name = str(widget.cget("image"))
                    image_pixel_width = int(widget.tk.call("image", "width", img_name))
                    image_pixel_height = int(widget.tk.call("image", "height", img_name))
                except Exception:
                    pass
                min_px_w = 26 if (tier_pady >= 4 or tier_pady == 0) else 24
                min_px_h = 24 if tier_pady >= 4 else 20
                pixel_width = max(min_px_w, image_pixel_width + 8) if compact else 0
                pixel_height = max(min_px_h, image_pixel_height + 2 * tier_pady) if compact else 0
            else:
                # ttk always uses text units; classic text-only controls also use character units.
                pixel_width = compact_width if compact else max(0, len(label) + 2)
                pixel_height = 0
            wide_compound = getattr(widget, "_pa01_compound", "left")
            wide_padx = getattr(widget, "_pa01_wide_padx", 2)
            compact_padx = int(getattr(widget, "_pa01_compact_padx", 0) or 0)
            options = {
                "text": fallback if compact and not has_image else ("" if compact else label),
                "compound": "none" if compact else wide_compound,
                "width": pixel_width,
            }
            if widget_class not in {"TButton", "TCheckbutton"}:
                options.update({"padx": compact_padx if compact else wide_padx, "pady": tier_pady})
                if classic_image_widget:
                    options["height"] = pixel_height
            widget.configure(**options)
            min_sq_px = int(getattr(widget, "_pa01_min_compact_px", 0) or 0)
            if compact and not classic_image_widget and min_sq_px > 0 and hasattr(widget, "winfo_reqwidth"):
                req_w = int(widget.winfo_reqwidth())
                req_h = int(widget.winfo_reqheight())
                target_sq = max(min_sq_px, req_h)
                if req_w < target_sq:
                    extra_padx = compact_padx + ((target_sq - req_w + 1) // 2)
                    widget.configure(padx=extra_padx)
        except Exception:
            continue

    sync_pa01_view_segments(app)
    sync_pa01_preview_button(app)
    sync_pa01_nav_capsule(app)
    sync_pa01_box_select_toggle(app)
    sync_pa01_footer_labels(app, measured)
    return compact


def bind_editor_reflow(app: Any) -> None:
    """Use actual pane and font measurements, including dock changes and DPI scaling."""
    header = app.gd_header
    center = app.header_center

    def arrange_header(event):
        if getattr(app, "_destroyed", False):
            return
        try:
            if not (
                header.winfo_exists()
                and center.winfo_exists()
                and app.header_left.winfo_exists()
                and app.header_right.winfo_exists()
            ):
                return
            left, right = app.header_left.winfo_reqwidth(), app.header_right.winfo_reqwidth()
            needed = 2 * max(left, right) + center.winfo_reqwidth()
            wrap = header.winfo_width() < needed
            if int(center.grid_info().get("row", 0)) != int(wrap):
                center.grid_configure(row=int(wrap), column=0 if wrap else 1,
                                      columnspan=3 if wrap else 1)
        except tk.TclError:
            return

    def arrange_actions(event):
        if getattr(app, "_destroyed", False):
            return
        try:
            first = app.text_actions_cluster
            last = app.history_actions_cluster
            mid = app.box_actions_cluster
            bar = app.actions_bar
            if not (
                bar.winfo_exists()
                and first.winfo_exists()
                and mid.winfo_exists()
                and last.winfo_exists()
            ):
                return
            if last.winfo_manager() != "pack":
                return
            needed = sum(w.winfo_reqwidth() for w in (first, mid, last)) + 8
            wrap = bar.winfo_width() < needed
            if wrap and last.pack_info()["side"] != "bottom":
                last.pack_configure(side="bottom", anchor="w", before=first)
            elif not wrap and last.pack_info()["side"] != "left":
                last.pack_configure(side="left", anchor="center", after=mid)
        except tk.TclError:
            return

    for widget in (header, app.header_left, center, app.header_right):
        if not getattr(widget, "_pa01_header_bound", False):
            widget.bind("<Configure>", arrange_header, add="+")
            widget._pa01_header_bound = True
    for widget in (app.actions_bar, app.text_actions_cluster, app.box_actions_cluster,
                   app.history_actions_cluster):
        if not getattr(widget, "_pa01_actions_bound", False):
            widget.bind("<Configure>", arrange_actions, add="+")
            widget._pa01_actions_bound = True


def arrange_inline_fields(app: Any) -> None:
    """Reserve a separate line for Size and Type if the actor controls would clip them."""
    if getattr(app, "_destroyed", False):
        return
    try:
        inspector = getattr(app, "adv_inspector", None)
        row = getattr(app, "speaker_view_row", None)
        if inspector is None or row is None or not inspector.winfo_exists() or not row.winfo_exists():
            return
        if inspector.winfo_manager() != "pack" or inspector.master is not row:
            return
        pin = getattr(app, "btn_pin_speaker", None)
        actor = [w for w in row.pack_slaves() if w is not inspector]
        needed = inspector.winfo_reqwidth() + 24
        for widget in actor:
            needed += widget.winfo_reqwidth()
            if widget is pin:
                break
        wrap = row.winfo_width() < needed
        if wrap and actor and inspector.pack_info()["side"] != "bottom":
            inspector.pack_configure(side="bottom", anchor="w", before=actor[0])
        elif not wrap and inspector.pack_info()["side"] != "left" and pin is not None and pin.winfo_exists():
            inspector.pack_configure(side="left", anchor="center", after=pin)
    except tk.TclError:
        return


def sync_pa01_header_grid(app: Any, width: Optional[int] = None) -> bool:
    """Use equal side tracks on wide headers and relax them at snap widths to prevent collisions."""
    header = getattr(app, "gd_header", None)
    if header is None:
        return False
    try:
        measured = int(width if width is not None else app.winfo_width())
    except Exception:
        measured = 0
    if measured <= 1:
        return False
    uniform = "hdr_side" if measured >= PA01_NARROW_WIDTH else ""
    compact = measured < PA01_COMPACT_TOOLBAR_WIDTH
    try:
        if not header.winfo_exists():
            return False
        header.grid_columnconfigure(0, weight=1, uniform=uniform)
        header.grid_columnconfigure(1, weight=0, uniform="")
        header.grid_columnconfigure(2, weight=1, uniform=uniform)
    except Exception:
        return False
    try:
        if hasattr(header, "pack_configure") and header.winfo_manager() == "pack":
            header.pack_configure(padx=4 if compact else 6)
    except Exception:
        pass
    for attr_name, cfg_opts, pack_opts in (
        ("btn_lock_box", {"padx": 1 if compact else 3}, {"padx": (0, 2 if compact else 4)}),
        ("view_group", {}, {"padx": (0, 2 if compact else 4)}),
        ("btn_prev", {"padx": 3 if compact else 6}, {}),
        ("lbl_box_counter", {"padx": 2 if compact else 4}, {}),
        ("btn_next", {"padx": 3 if compact else 6}, {}),
        ("lbl_char_overflow", {"padx": 3 if compact else 6}, {"padx": (2 if compact else 4, 0 if compact else 2)}),
    ):
        widget = getattr(app, attr_name, None)
        if widget is None:
            continue
        try:
            if not widget.winfo_exists():
                continue
            if cfg_opts:
                widget.configure(**cfg_opts)
            if pack_opts and hasattr(widget, "pack_configure") and widget.winfo_manager() == "pack":
                widget.pack_configure(**pack_opts)
        except Exception:
            pass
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
            if hasattr(widget, "tag_remove"):
                widget.tag_remove("sel", "1.0", "end")
            if not hasattr(widget, "compare") or widget.compare("1.0", "<", "end-1c"):
                widget.tag_add("sel", "1.0", "end-1c")
            widget.mark_set("insert", "end-1c")
            widget.see("insert")
        elif hasattr(widget, "selection_range"):
            widget.selection_range(0, "end")
            widget.icursor("end")
    except Exception:
        return


def is_pa01_narrow_mode(app: Any) -> bool:
    """Return True when the window is currently below PA01_NARROW_WIDTH."""
    try:
        measured = int(app.winfo_width())
    except Exception:
        measured = 0
    if measured > 1:
        return measured < PA01_NARROW_WIDTH
    return bool(getattr(app, "_pa01_narrow_mode", False))


def collapse_left_panel_if_narrow(app: Any) -> bool:
    """Auto-collapse the left dock only when operating below PA01_NARROW_WIDTH."""
    if is_pa01_narrow_mode(app) and not bool(getattr(app, "_dock_collapsed", False)):
        setter = getattr(app, "_set_left_panel_visible", None)
        if callable(setter):
            setter(False)
            return True
    return False


def sync_right_rail_visibility(app: Any) -> None:
    """Show right_rail whenever the Right Drawer is closed, and hide it when open."""
    right_rail = getattr(app, "right_rail", None)
    if right_rail is None:
        return
    try:
        if hasattr(right_rail, "winfo_exists") and not right_rail.winfo_exists():
            return
    except Exception:
        return
    if bool(getattr(app, "_side_drawer_visible", False)):
        if right_rail.winfo_manager() == "pack":
            try:
                right_rail.pack_forget()
            except Exception:
                pass
    elif right_rail.winfo_manager() != "pack":
        v_paned = getattr(app, "v_paned", None)
        if v_paned is not None and getattr(v_paned, "winfo_exists", lambda: False)() and v_paned.winfo_manager() == "pack":
            right_rail.pack(side="right", fill="y", padx=(0, 2), pady=(2, 2), before=v_paned)
        else:
            right_rail.pack(side="right", fill="y", padx=(0, 2), pady=(2, 2))


def drawer_pin_icon(app: Any) -> str:
    return "📌" if getattr(app, "_side_drawer_pinned", False) else "📍"


def cancel_drawer_restore(app: Any) -> None:
    """An explicit open or close supersedes any earlier snap decision."""
    app._pa01_restore_right_on_wide = False
    app._pa01_restore_right_tab = None
    app._pa01_restore_drawer_width = PA01_DRAWER_WIDTH


def _drawer_width(app: Any) -> int:
    # Use the sash-adjusted pane request, not the previous frame's editor width.
    if not getattr(app, "_side_drawer_visible", False):
        return getattr(app, "_pa01_restore_drawer_width", PA01_DRAWER_WIDTH)
    try:
        return int(str(app.h_paned.panecget(app.side_drawer, "width")))
    except (tk.TclError, AttributeError, ValueError):
        return PA01_DRAWER_WIDTH


def apply_pa01_responsive_panels(app: Any, width: Optional[int] = None) -> bool:
    """Collapse docked navigation into side rails below the PA-01 snap threshold."""
    try:
        measured = int(width if width is not None else app.winfo_width())
    except Exception:
        measured = 0
    if measured <= 1:
        return bool(getattr(app, "_pa01_narrow_mode", False))
    narrow = measured < PA01_NARROW_WIDTH
    previous = getattr(app, "_pa01_narrow_mode", None)
    app._pa01_narrow_mode = narrow
    if narrow and not previous:
        app._pa01_restore_left_on_wide = not bool(getattr(app, "_dock_collapsed", False))
        cancel_drawer_restore(app)
        if app._pa01_restore_left_on_wide and hasattr(app, "_set_left_panel_visible"):
            app._set_left_panel_visible(False)
    elif not narrow and previous is not False:
        if getattr(app, "_pa01_restore_left_on_wide", False) and bool(getattr(app, "_dock_collapsed", False)):
            if hasattr(app, "_set_left_panel_visible"):
                app._set_left_panel_visible(True)
        app._pa01_restore_left_on_wide = False

    # Unpinned drawers only snap on entry. A pin has a second breakpoint
    # within narrow mode, so keep checking it as the window shrinks or grows.
    pinned = bool(getattr(app, "_side_drawer_pinned", False))
    drawer_width = _drawer_width(app) if narrow and pinned else PA01_DRAWER_WIDTH
    keep_pinned = pinned and measured - drawer_width - _NARROW_CHROME_WIDTH >= PA01_MIN_EDITOR_WIDTH
    visible = bool(getattr(app, "_side_drawer_visible", False))
    if narrow and visible and (pinned or not previous) and not keep_pinned:
        if hasattr(app, "_close_side_drawer"):
            tab = getattr(app, "_side_drawer_tab", "mtl")
            app._close_side_drawer()
            # Only an automatic close earns a restore, after close clears it.
            app._pa01_restore_right_tab = tab
            app._pa01_restore_right_on_wide = True
            # Re-add uses the default. Don't reopen a widened drawer on the
            # next Configure at the same width, or a smaller one too early.
            app._pa01_restore_drawer_width = max(drawer_width, PA01_DRAWER_WIDTH)
    elif getattr(app, "_pa01_restore_right_on_wide", False) and (
        not narrow or (keep_pinned and getattr(app, "_dock_collapsed", True))
    ):
        tab = getattr(app, "_pa01_restore_right_tab", None) or "mtl"
        cancel_drawer_restore(app)
        if not visible:
            try:
                app._open_side_drawer(tab)
            except Exception:
                pass

    sync_right_rail_visibility(app)
    return narrow


def update_voice_cue_badge(app: Any, voice_cue: Any, segment_count: int) -> None:
    """Render a compact speaker-icon voice-cue badge and retain the full value in its tooltip."""
    raw_cue = str(voice_cue or "").strip()
    segment_suffix = f" ({segment_count} segs)" if segment_count > 1 else ""
    label = getattr(app, "lbl_voice_cue", None)
    ico = None
    if raw_cue or segment_count > 1:
        theme = getattr(app, "theme", {}) or {}
        if label is not None and getattr(label, "_pa01_uses_vector_icon", False):
            ico = load_pa01_icon(app, "voice_cue", bg_hex=str(theme.get("bg_panel", "#ffffff")))
    if raw_cue:
        available = max(8, 27 - len(segment_suffix))
        shown = raw_cue if len(raw_cue) <= available else raw_cue[: max(1, available - 1)] + "…"
        display = f" {shown}{segment_suffix}" if ico is not None else f"🔊 {shown}{segment_suffix}"
        tip_text = f"Voice Cue — {raw_cue}{segment_suffix}"
    elif segment_count > 1:
        display = f" {segment_suffix.strip()}" if ico is not None else f"🔊{segment_suffix}"
        tip_text = f"Voice Cue — No voice command; {segment_count} text segments"
    else:
        display = ""
        tip_text = "Voice Cue — No voice command"
    try:
        if label is not None and label.winfo_exists():
            if ico is not None:
                label.config(text=display, image=ico, compound="left")
                label._pa01_icon_ref = ico
            elif getattr(label, "_pa01_uses_vector_icon", False):
                label.config(text=display, image="", compound="none")
            else:
                label.config(text=display)
            set_tooltip_text(label, tip_text)
        badge = getattr(app, "lbl_segs_badge", None)
        if badge is not None and badge.winfo_exists():
            badge.config(text="")
    except Exception:
        pass
    sync_select_box_placement(app)


def get_pa01_box_cluster_palette(
    theme: Optional[Dict[str, str]] = None,
    is_light: Optional[bool] = None,
) -> Dict[str, str]:
    """Return light/dark theme-aware soft lavender Box-cluster colors with WCAG-safe button foreground."""
    theme_map = theme or {}
    if is_light is None:
        is_light = wcag_relative_luminance(str(theme_map.get("bg_panel", "#ffffff"))) >= 0.179
    if is_light:
        cluster_bg = "#ede4fa"
        cluster_border = "#b8a6d4"
        btn_bg = "#e4d7f7"
        btn_hover = "#d7c4f2"
    else:
        cluster_bg = "#2a213b"
        cluster_border = "#634b8a"
        btn_bg = "#35294c"
        btn_hover = "#443561"
    fg_dark = str(theme_map.get("fg_text", "#14141a"))
    return {
        "cluster_bg": cluster_bg,
        "cluster_border": cluster_border,
        "cluster_fg": best_contrast_fg(cluster_bg, fg_dark, "#ffffff"),
        "btn_bg": btn_bg,
        "btn_hover": btn_hover,
        "btn_fg": best_contrast_fg(btn_bg, fg_dark, "#ffffff"),
    }


def sync_pa01_view_segments(app: Any) -> None:
    """Sync the single Dialogue <-> All Script toggle switch button (always keeps text label)."""
    theme = getattr(app, "theme", {}) or {}
    selected_bg = action_colors(theme)[0]
    selected_fg = best_contrast_fg(selected_bg)
    selected = bool(getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)())

    # The segment always names the currently active mode.
    bg, fg = selected_bg, selected_fg
    label = "All Script" if selected else "Dialogue"
    icon_name = "mode_all_script" if selected else "mode_dialogue"

    compact = bool(getattr(app, "_pa01_compact_mode", False))
    seen: set[int] = set()
    for name in ("cb_cont", "cb_dialogue_mode"):
        widget = getattr(app, name, None)
        if widget is None or id(widget) in seen:
            continue
        seen.add(id(widget))
        try:
            if not widget.winfo_exists():
                continue
            ico = load_pa01_icon(app, icon_name, bg_hex=bg, size=(18, 18))
            kwargs: Dict[str, Any] = {
                "bg": bg,
                "fg": fg,
                "activebackground": bg,
                "activeforeground": fg,
                "selectcolor": bg,
                "disabledforeground": fg,
                "relief": "flat",
                "bd": 0,
                "text": label,
                "width": 0,
                "padx": 4 if compact else 6,
                "pady": 5,
            }
            if ico is not None:
                kwargs["image"] = ico
                kwargs["compound"] = "left"
                widget._pa01_icon_ref = ico
                if name == "cb_cont":
                    app.ico_all_script = ico
            elif hasattr(widget, "cget") and str(widget.cget("image") or ""):
                kwargs["compound"] = "left"
            widget.configure(**kwargs)
        except Exception:
            continue


def sync_pa01_preview_button(app: Any) -> None:
    """Sync the frameless Preview toggle button (always keeps 'Preview' text label)."""
    widget = getattr(app, "cb_compiled", None)
    if widget is None:
        return
    try:
        if not widget.winfo_exists():
            return
    except Exception:
        return
    theme = getattr(app, "theme", {}) or {}
    is_cont = bool(getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)())
    is_box0 = bool(getattr(app, "is_box0_active", False))
    is_on = bool(getattr(getattr(app, "var_preview_compiled", None), "get", lambda: False)()) and not is_cont and not is_box0

    bg = str(theme.get("highlight_bg", "#e8dbfa")) if is_on else str(theme.get("bg_panel", "#ffffff"))
    fg = best_contrast_fg(bg, str(theme.get("fg_text", "#221833")), "#ffffff")
    dis_fg = str(theme.get("fg_muted", "#6b5a88"))
    ico = load_pa01_icon(app, "preview_on" if is_on else "preview_off", bg_hex=bg, size=(18, 18))

    compact = bool(getattr(app, "_pa01_compact_mode", False))
    kwargs: Dict[str, Any] = {
        "bg": bg,
        "fg": fg,
        "activebackground": str(theme.get("highlight_bg", bg)),
        "activeforeground": fg,
        "selectcolor": bg,
        "disabledforeground": dis_fg,
        "relief": "flat",
        "bd": 0,
        "highlightthickness": 0,
        "text": "Preview",
        "width": 0,
        "padx": 4 if compact else 6,
        "pady": 5,
    }
    if ico is not None:
        kwargs["image"] = ico
        kwargs["compound"] = "left"
        widget._pa01_icon_ref = ico
        app.ico_preview = ico
    try:
        widget.configure(**kwargs)
        if hasattr(widget, "pack_configure") and widget.winfo_manager() == "pack":
            widget.pack_configure(padx=(1 if compact else 2, 0))
    except Exception:
        pass


def get_pa01_select_state(app: Any) -> Tuple[str, int, int]:
    """Return ('none'|'partial'|'all', selected_count, total_selectable_count) including Meta/Box 0."""
    doc = getattr(app, "current_doc", None)
    selectable: set[int] = set()
    if doc is not None:
        boxes = getattr(doc, "boxes", None) or ()
        selectable.update(range(len(boxes)))
        has_meta = getattr(doc, "has_metadata", None)
        if callable(has_meta) and has_meta():
            selectable.add(-1)
    raw_selected = getattr(app, "_selected_boxes", set()) or set()
    selected = set(raw_selected) & selectable
    total = len(selectable)
    count = len(selected)
    if total == 0 or count == 0:
        return ("none", count, total)
    if count >= total:
        return ("all", count, total)
    return ("partial", count, total)


def sync_pa01_box_select_toggle(app: Any) -> None:
    """Update the Row-3 3-mode Select Toggle button icon and DEC-04 tooltip."""
    btn = getattr(app, "btn_box_select_toggle", None)
    if btn is None:
        return
    try:
        if not btn.winfo_exists():
            return
    except Exception:
        return
    state, count, total = get_pa01_select_state(app)
    theme = getattr(app, "theme", {}) or {}
    box_pal = get_pa01_box_cluster_palette(theme)
    icon_name = {
        "none": "box_sel_none",
        "partial": "box_sel_partial",
        "all": "box_sel_all",
    }[state]
    ico = load_pa01_icon(app, icon_name, bg_hex=box_pal["btn_bg"])
    compact = bool(getattr(app, "_pa01_compact_mode", False))
    kwargs: Dict[str, Any] = {
        "text": "" if compact else "Select",
        "compound": "none" if compact else ("left" if ico is not None else "none"),
    }
    if ico is not None:
        kwargs["image"] = ico
        btn._pa01_icon_ref = ico
    try:
        btn.configure(**kwargs)
    except Exception:
        pass

    if state == "all":
        tip = f"Deselect All Dialogue Boxes — All {total}/{total} dialogue boxes selected"
    elif state == "partial":
        tip = f"Some selected — {count}/{total} dialogue boxes selected (click to select all dialogue boxes)"
    else:
        tip = "Select All Dialogue Boxes — 0 selected"
    set_tooltip_text(btn, tip)


def toggle_pa01_box_selection(app: Any) -> None:
    """Click handler for the Row-3 3-mode Select Toggle (None/Some -> Select All; All -> Deselect)."""
    state, _count, total = get_pa01_select_state(app)
    if total == 0:
        if hasattr(app, "show_toast"):
            app.show_toast("No story document loaded")
        return
    if state == "all":
        app._on_deselect_all_boxes()
    else:
        app._on_select_all_boxes()


class NavigationButton(tk.Button):
    """Keep Tk's native disabled state while swapping the chevron with it."""

    def set_chevrons(self, normal, muted):
        self._chevrons = (normal, muted)
        self.configure(state=self.cget("state"))

    def configure(self, cnf=None, **kw):
        if "state" in kw and hasattr(self, "_chevrons"):
            kw["image"] = self._chevrons[str(kw["state"]) == "disabled"]
        return super().configure(cnf, **kw)

    config = configure


def sync_dock_tabs(app: Any) -> None:
    theme = getattr(app, "theme", None)
    if not theme:
        return
    active, hover, _ = action_colors(theme)
    for name in ("search", "files"):
        tab = getattr(app, "btn_tab_" + name, None)
        if tab is None:
            continue
        selected = getattr(app, "_left_dock_tab", "search") == name
        bg = active if selected else theme["bg_panel"]
        tab.configure(bg=bg, fg=best_contrast_fg(bg), activebackground=hover,
                      activeforeground=best_contrast_fg(hover), highlightbackground=theme["border"],
                      disabledforeground=theme["fg_muted"])



def refresh_pa01_theme_icons(app: Any) -> None:
    """Re-bind light/dark PA-01 vector icons and 1px dividers after a theme switch."""
    theme = getattr(app, "theme", {}) or {}
    is_light = _is_light_color_or_app(app)
    box_pal = get_pa01_box_cluster_palette(theme, is_light=is_light)
    border_col = str(theme.get("border", "#d4c4ec"))

    for sep in getattr(app, "_pa01_dividers", ()):
        try:
            if sep is not None and sep.winfo_exists():
                sep_bg = box_pal["cluster_border"] if getattr(sep, "_pa01_is_box_sep", False) else border_col
                sep.configure(bg=sep_bg)
        except Exception:
            pass

    dark_p = not is_light
    try:
        r_btn_bg = app._shift_hex(theme["bg_panel"], 10 if dark_p else -8)
    except Exception:
        r_btn_bg = str(theme.get("bg_editor", "#f5f5f5"))

    sync_dock_tabs(app)
    panel = theme.get("bg_panel", "#ffffff")
    if getattr(app, "nav_capsule", None) is not None:
        app.nav_capsule.configure(bg=panel, highlightbackground=border_col)
        app.lbl_box_counter.configure(bg=panel, fg=theme["fg_text"])
    row1_bindings = (
        ("btn_prev", "nav_prev", panel, "ico_prev"),
        ("btn_next", "nav_next", panel, "ico_next"),
    )
    for attr_name, icon_name, bg_hex, ico_attr in row1_bindings:
        widget = getattr(app, attr_name, None)
        if widget is None:
            continue
        try:
            if not widget.winfo_exists():
                continue
            widget.configure(bg=panel, fg=theme["fg_text"], activebackground=theme["highlight_bg"],
                             activeforeground=theme["fg_text"], disabledforeground=theme["fg_muted"],
                             highlightbackground=border_col)
            ico = load_pa01_icon(app, icon_name, bg_hex=bg_hex, size=(18, 18))
            if ico is not None:
                from assets.icon import muted_chevron
                widget.configure(image=ico)
                if isinstance(widget, NavigationButton):
                    widget.set_chevrons(ico, muted_chevron(widget, ico, theme["fg_muted"], panel))
                widget._pa01_icon_ref = ico
                setattr(app, ico_attr, ico)
        except Exception:
            continue

    icon_bindings = (
        ("btn_sel_story", "text_select_all", r_btn_bg, "ico_sel_story"),
        ("btn_cut", "text_cut", r_btn_bg, "ico_cut"),
        ("btn_copy", "text_copy", r_btn_bg, "ico_copy"),
        ("btn_paste", "text_paste", r_btn_bg, "ico_paste"),
        ("btn_box_cut", "box_cut", box_pal["btn_bg"], "ico_box_cut"),
        ("btn_box_copy", "box_copy", box_pal["btn_bg"], "ico_box_copy"),
        ("btn_box_insert", "box_insert", box_pal["btn_bg"], "ico_box_insert"),
        ("btn_box_replace", "box_replace", box_pal["btn_bg"], "ico_box_replace"),
        ("btn_ribbon_undo", "undo", r_btn_bg, "ico_undo"),
        ("btn_ribbon_redo", "redo", r_btn_bg, "ico_redo"),
        ("btn_player", "player", r_btn_bg, "ico_player"),
        ("btn_color", "palette", r_btn_bg, "ico_palette"),
        ("btn_grad", "grad", r_btn_bg, "ico_grad"),
        ("btn_ruby", "ruby", r_btn_bg, "ico_ruby"),
    )
    for attr_name, icon_name, bg_hex, ico_attr in icon_bindings:
        widget = getattr(app, attr_name, None)
        if widget is None:
            continue
        try:
            if not widget.winfo_exists():
                continue
            ico = load_pa01_icon(app, icon_name, bg_hex=bg_hex)
            if ico is not None:
                widget.configure(image=ico)
                widget._pa01_icon_ref = ico
                setattr(app, ico_attr, ico)
        except Exception:
            continue

    format_buttons = getattr(app, "btn_format_buttons", {}) or {}
    if isinstance(format_buttons, dict):
        for fmt_key, icon_name, ico_attr in (
            ("Sub", "fmt_sub", "ico_fmt_sub"),
            ("Sup", "fmt_sup", "ico_fmt_sup"),
        ):
            fmt_btn = format_buttons.get(fmt_key)
            if fmt_btn is None:
                continue
            try:
                if not fmt_btn.winfo_exists():
                    continue
                ico = load_pa01_icon(app, icon_name, bg_hex=r_btn_bg)
                if ico is not None:
                    fmt_btn.configure(image=ico)
                    fmt_btn._pa01_icon_ref = ico
                    setattr(app, ico_attr, ico)
            except Exception:
                continue

    # Lock button
    btn_lock = getattr(app, "btn_lock_box", None)
    if btn_lock is not None:
        try:
            if btn_lock.winfo_exists():
                is_locked = False
                if getattr(app, "current_doc", None) and not getattr(app, "is_box0_active", False):
                    is_locked = getattr(app, "current_box_idx", -1) in getattr(app, "_locked_boxes", set())
                lock_bg = theme["accent_yellow"] if is_locked else panel
                btn_lock.configure(bg=lock_bg, fg=best_contrast_fg(lock_bg), highlightbackground=border_col,
                                   activebackground=theme["highlight_bg"], activeforeground=theme["fg_text"],
                                   disabledforeground=theme["fg_muted"])
                ico_lock = load_pa01_icon(app, "lock_closed" if is_locked else "lock_open", bg_hex=lock_bg, size=(18, 18))
                if ico_lock is not None:
                    btn_lock.configure(image=ico_lock, compound="none")
                    btn_lock._pa01_icon_ref = ico_lock
        except Exception:
            pass

    # Pin button (legacy red pin)
    btn_pin = getattr(app, "btn_pin_speaker", None)
    if btn_pin is not None:
        try:
            if btn_pin.winfo_exists():
                pinned = getattr(app, "_is_speaker_pinned", False)
                btn_pin.configure(bg=theme["highlight_bg"] if pinned else panel, fg=theme["fg_text"],
                                  activebackground=theme["highlight_bg"], activeforeground=theme["fg_text"],
                                  highlightbackground=border_col, relief="sunken" if pinned else "flat")
                getter = getattr(app, "get_icon", None)
                ico_pin = (
                    getter("pin", (16, 16), dpi_aware=True)
                    if callable(getter)
                    else get_icon("pin", (16, 16), master=app, dpi_aware=True)
                )
                if ico_pin is not None:
                    btn_pin.configure(image=ico_pin, compound="none")
                    btn_pin._pa01_icon_ref = ico_pin
                    app.ico_pin = ico_pin
        except Exception:
            pass

    # Swatch button neutral bg (preserves active swatch color!)
    swatch = getattr(app, "btn_ribbon_swatch", None)
    if swatch is not None:
        try:
            if swatch.winfo_exists():
                active_col = getattr(app, "_active_ngui_color", "#ffffff")
                swatch.configure(bg=active_col, activebackground=active_col)
        except Exception:
            pass

    sync_pa01_view_segments(app)
    sync_pa01_preview_button(app)
    sync_pa01_box_select_toggle(app)
    sync_dialogue_select_checkbox_icons(app)


def measure_box0_summary_metrics(
    text: str,
    measure_fn: Any,
    ref_54d_w: int,
) -> Tuple[int, int, bool]:
    """Measure Box 0 Synopsis / Summary against verified 57d x 5L advisory capacity."""
    digit_w = max(1e-6, float(ref_54d_w) / 54.0)
    safe_57d_w = float(BOX0_SUMMARY_MAX_DIGITS) * digit_w
    cleaned = _PLAIN_NGUI_TAG_RE.sub("", text or "")
    paragraphs = cleaned.split("\n") if cleaned else [""]

    visual_widths: List[int] = []
    for para in paragraphs:
        if not para:
            visual_widths.append(0)
            continue
        import re
        words = re.findall(r" +|[^ ]+", para)
        cur = ""
        for word in words:
            candidate = cur + word
            cand_w = int(measure_fn(candidate))
            if cand_w <= safe_57d_w:
                cur = candidate
            else:
                if cur:
                    visual_widths.append(int(measure_fn(cur)))
                    cur = ""
                # Handle a single long token wider than 57d by character splitting
                if int(measure_fn(word)) <= safe_57d_w:
                    cur = word
                else:
                    chunk = ""
                    for ch in word:
                        if chunk and int(measure_fn(chunk + ch)) > safe_57d_w:
                            visual_widths.append(int(measure_fn(chunk)))
                            chunk = ch
                        else:
                            chunk += ch
                    cur = chunk
        visual_widths.append(int(measure_fn(cur)))

    line_count = max(1, len(visual_widths))
    max_px = max(visual_widths, default=0)
    d_equiv = int(round(max_px / digit_w))
    is_overflow = (line_count > BOX0_SUMMARY_MAX_LINES) or (max_px > safe_57d_w)
    return (d_equiv, line_count, is_overflow)
