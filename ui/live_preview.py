"""Two-mode Dialogue Preview controller, 3-condition Legacy fallback, and box-wheel nav."""

from __future__ import annotations

from typing import Optional, Tuple

# Calibrated directly to actual Princess Connect! Re:Dive client measurements (1253x204 -> 6.14:1).
PREVIEW_FRAME_W: int = 820
PREVIEW_FRAME_H: int = 134
PREVIEW_STAGE_PAD_X: int = 16
PREVIEW_STAGE_PAD_TOP: int = 26
PREVIEW_STAGE_PAD_BOTTOM: int = 16
PREVIEW_DOCK_HEIGHT: int = PREVIEW_FRAME_H + PREVIEW_STAGE_PAD_TOP + PREVIEW_STAGE_PAD_BOTTOM  # 176
PREVIEW_HSCROLL_HEIGHT: int = 16

MIN_SPLIT_EDITOR_H: int = 160
MIN_SPLIT_VIEWPORT_W: int = 520
MIN_SPLIT_DUAL_W: int = 760
_NOMINAL_UNMAPPED_VP_H: int = 520

VALID_MODES: Tuple[str, ...] = ("off", "split", "legacy")


def _story_eligible(app) -> bool:
    return bool(
        not getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)()
        and not getattr(app, "is_box0_active", False)
        and not vars(app).get("subtitle_session")
        and getattr(app, "current_doc", None)
        and getattr(app.current_doc, "boxes", None)
        and 0 <= getattr(app, "current_box_idx", -1) < len(app.current_doc.boxes)
    )


def get_user_mode(app) -> str:
    mode = vars(app).get("_preview_user_mode", "off")
    return mode if mode in VALID_MODES else "off"


def get_effective_mode(app) -> str:
    mode = vars(app).get("_preview_effective_mode", "off")
    return mode if mode in VALID_MODES else "off"


def get_fallback_reason(app) -> Optional[str]:
    return vars(app).get("_preview_fallback_reason")


def is_active(app) -> bool:
    return _story_eligible(app) and get_effective_mode(app) in ("split", "legacy")


def is_split_mode(app) -> bool:
    return _story_eligible(app) and get_effective_mode(app) == "split"


def is_legacy_mode(app) -> bool:
    return _story_eligible(app) and get_effective_mode(app) == "legacy"


def _active(app) -> bool:
    return is_active(app)


def _cancel_timer(app) -> None:
    pending = vars(app).pop("_live_preview_timer", None)
    if pending:
        try:
            app.after_cancel(pending)
        except Exception:
            pass


def _live_dialogue_text(app) -> str:
    doc = getattr(app, "current_doc", None)
    boxes = getattr(doc, "boxes", None) or ()
    idx = getattr(app, "current_box_idx", -1)
    box_text = boxes[idx].clean_text if 0 <= idx < len(boxes) else ""
    txt = getattr(app, "txt_dialogue", None)
    if txt is not None and callable(getattr(app, "_widget_owner_matches", None)):
        try:
            if txt.winfo_exists() and app._widget_owner_matches("dialogue"):
                return txt.get("1.0", "end-1c")
        except Exception:
            pass
    return box_text


def _live_speaker_text(app) -> str:
    doc = getattr(app, "current_doc", None)
    boxes = getattr(doc, "boxes", None) or ()
    idx = getattr(app, "current_box_idx", -1)
    box_speaker = boxes[idx].speaker if 0 <= idx < len(boxes) else ""
    sp_var = getattr(app, "speaker_var", None)
    if sp_var is not None and callable(getattr(app, "_widget_owner_matches", None)):
        try:
            if app._widget_owner_matches("speaker"):
                return str(sp_var.get() or "")
        except Exception:
            pass
    return box_speaker


def _viewport_size(app) -> Tuple[int, int]:
    wrap = getattr(app, "gd_scroll_wrap", None)
    if wrap is None:
        return (0, 0)
    try:
        if not wrap.winfo_exists():
            return (0, 0)
        return (int(wrap.winfo_width() or 0), int(wrap.winfo_height() or 0))
    except Exception:
        return (0, 0)


def _measure_editor_line_px(app) -> int:
    try:
        fn = getattr(app, "_get_dialogue_measure_font", None)
        if callable(fn):
            f = fn()
            ls = int(f.metrics("linespace") or 0)
            if ls > 0:
                return ls + 6  # txt_dialogue uses spacing1=3, spacing3=3
    except Exception:
        pass
    return 26


def evaluate_effective_mode(
    app,
    user_mode: str,
    *,
    raw_text: Optional[str] = None,
) -> Tuple[str, Optional[str]]:
    """Resolve ('off' | 'split' | 'legacy', reason) applying Conditions 1, 2, and 3."""
    if user_mode not in VALID_MODES or user_mode == "off" or not _story_eligible(app):
        return ("off", None)
    if user_mode == "legacy":
        return ("legacy", "manual")

    text = _live_dialogue_text(app) if raw_text is None else raw_text
    dual = getattr(app, "_dual_view_controller", None)
    dual_active = bool(dual is not None and getattr(dual, "active", False))
    vp_w, vp_h = _viewport_size(app)

    if vp_w > 1 and vp_h > 1:
        needs_hscroll = vp_w < (PREVIEW_FRAME_W + 2 * PREVIEW_STAGE_PAD_X)
        dock_h = PREVIEW_DOCK_HEIGHT + 1 + (PREVIEW_HSCROLL_HEIGHT if needs_hscroll else 0)
        min_w = MIN_SPLIT_DUAL_W if dual_active else MIN_SPLIT_VIEWPORT_W
        # Condition 3: Window / editor viewport is too small to coexist with fixed-size Preview.
        if vp_h < dock_h + MIN_SPLIT_EDITOR_H or vp_w < min_w:
            return ("legacy", "viewport_small")
        avail_vp_h = vp_h
    else:
        dock_h = PREVIEW_DOCK_HEIGHT + 1
        avail_vp_h = _NOMINAL_UNMAPPED_VP_H

    # Condition 2: Active dialogue lines approach the bottom / Raw Commands boundary.
    chrome_h = (
        (22 if getattr(app, "show_column_ruler", True) else 0)
        + (22 if dual_active else 0)
        + 16  # clean_scroll_x
        + 30  # text_container + txt_dialogue internal pady/border
    )
    avail_text_h = max(0, avail_vp_h - dock_h - chrome_h)
    line_count = max(1, text.count("\n") + 1)
    needed_text_h = (line_count + 1) * _measure_editor_line_px(app)
    if needed_text_h > avail_text_h:
        return ("legacy", "editor_full")

    return ("split", None)


def _save_editor_state(app) -> None:
    txt = getattr(app, "txt_dialogue", None)
    if txt is None:
        return
    try:
        if not txt.winfo_exists():
            return
    except Exception:
        return
    try:
        caret = txt.index("insert")
    except Exception:
        caret = "1.0"
    try:
        sel_range = (txt.index("sel.first"), txt.index("sel.last"))
    except Exception:
        sel_range = None
    try:
        y_top = float(txt.yview()[0])
    except Exception:
        y_top = 0.0
    app._preview_saved_editor_state = (
        getattr(app, "current_file_path", None),
        getattr(app, "current_box_idx", 0),
        getattr(app, "is_box0_active", False),
        caret,
        sel_range,
        y_top,
    )


def _restore_editor_state(app) -> None:
    saved = getattr(app, "_preview_saved_editor_state", None)
    app._preview_saved_editor_state = None
    txt = getattr(app, "txt_dialogue", None)
    if not saved or txt is None:
        return
    try:
        if not txt.winfo_exists():
            return
        if (
            saved[0] == getattr(app, "current_file_path", None)
            and saved[1] == getattr(app, "current_box_idx", 0)
            and saved[2] == getattr(app, "is_box0_active", False)
        ):
            _, _, _, caret, sel_range, y_top = saved
            txt.mark_set("insert", caret)
            if sel_range:
                txt.tag_remove("sel", "1.0", "end")
                txt.tag_add("sel", sel_range[0], sel_range[1])
            txt.yview_moveto(y_top)
    except Exception:
        pass


def _sync_preview_tooltip(app, eff_mode: str, reason: Optional[str]) -> None:
    btn = getattr(app, "cb_compiled", None)
    if btn is None:
        return
    try:
        if not btn.winfo_exists():
            return
    except Exception:
        return
    if eff_mode == "split":
        tip = "Preview: Split (Bottom-Anchored) — Click again for Full Legacy Preview"
    elif eff_mode == "legacy":
        if reason == "editor_full":
            tip = "Preview: Legacy Full (Auto — editor workspace full) — Click to turn Preview Off"
        elif reason == "viewport_small":
            tip = "Preview: Legacy Full (Auto — window too small) — Click to turn Preview Off"
        else:
            tip = "Preview: Legacy Full (Read-Only) — Click to turn Preview Off"
    else:
        tip = "Preview (Off) — Click for bottom-anchored Split Preview"
    try:
        from ui.widgets import set_tooltip_text
        set_tooltip_text(btn, tip)
    except Exception:
        pass


def _ensure_clean_editor_packed(app) -> None:
    from ui.kernels.adv_host_kernel import ensure_clean_editor_and_ruler_packed
    ensure_clean_editor_and_ruler_packed(app)


def _ensure_txt_dialogue_editable(app, *, stamp_owner: bool = False) -> None:
    """Restore editability only for a live unlocked dialogue box."""
    if getattr(app, "current_doc", None) is None or getattr(app, "is_box0_active", False):
        return
    txt = getattr(app, "txt_dialogue", None)
    idx = getattr(app, "current_box_idx", -1)
    if not 0 <= idx < len(app.current_doc.boxes) or app.is_box_locked(idx):
        if txt is not None and txt.winfo_exists():
            txt.config(state="disabled")
        return
    if txt is not None:
        try:
            if txt.winfo_exists() and str(txt.cget("state")) != "normal":
                txt.config(state="normal")
        except Exception:
            pass
    if (
        stamp_owner
        and not getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)()
        and callable(getattr(app, "_widget_owner_matches", None))
        and callable(getattr(app, "_stamp_widget_owner", None))
        and callable(getattr(app, "_expected_widget_owner", None))
    ):
        try:
            if not app._widget_owner_matches("dialogue"):
                app._stamp_widget_owner("dialogue", app._expected_widget_owner("dialogue"))
        except Exception:
            pass


def render_now(app) -> None:
    """Render the active Dialogue Preview synchronously and cancel any pending timer."""
    _cancel_timer(app)
    if vars(app).get("_destroyed") or not is_active(app):
        return
    canvas = getattr(app, "dialogue_preview_canvas", None)
    dock = getattr(app, "preview_dock_frame", None)
    if canvas is None or dock is None:
        return
    try:
        if not canvas.winfo_exists() or not dock.winfo_exists() or not dock.winfo_manager():
            return
    except Exception:
        return
    speaker = _live_speaker_text(app)
    text = _live_dialogue_text(app)
    app._render_dialogue_preview_frame(speaker, text)


def hide_story_preview(app) -> None:
    """Hide story Preview dock without altering plain-text var_preview_compiled state."""
    _cancel_timer(app)
    prev_eff = get_effective_mode(app)
    app._preview_user_mode = "off"
    app._preview_effective_mode = "off"
    app._preview_fallback_reason = None

    dock = getattr(app, "preview_dock_frame", None)
    editor_vp = getattr(app, "gd_editor_viewport", None)
    try:
        if dock is not None and dock.winfo_exists() and dock.winfo_manager():
            dock.pack_forget()
        if editor_vp is not None and editor_vp.winfo_exists() and not editor_vp.winfo_manager():
            editor_vp.pack(side="top", fill="both", expand=True)
    except Exception:
        pass
    _ensure_clean_editor_packed(app)
    _ensure_txt_dialogue_editable(app, stamp_owner=(prev_eff == "legacy"))
    if prev_eff == "legacy" or getattr(app, "_preview_saved_editor_state", None) is not None:
        _restore_editor_state(app)
    if prev_eff == "legacy":
        _restore_focus_after_legacy_exit(app)
    _sync_preview_tooltip(app, "off", None)


def _restore_focus_after_legacy_exit(app) -> None:
    """Restore keyboard focus to txt_dialogue after exiting Legacy Full preview if focus is lost/trapped."""
    def _do_focus():
        if vars(app).get("_destroyed") or get_effective_mode(app) == "legacy":
            return
        txt = getattr(app, "txt_dialogue", None)
        if txt is None:
            return
        try:
            if not txt.winfo_exists() or str(txt.cget("state")) == "disabled":
                return
            cur = app.focus_get()
            trapped = (
                None,
                app,
                getattr(app, "preview_dock_frame", None),
                getattr(app, "dialogue_preview_canvas", None),
                getattr(app, "txt_dialogue_preview", None),
            )
            if cur in trapped:
                txt.focus_set()
        except Exception:
            pass
    try:
        app.after_idle(_do_focus)
    except Exception:
        pass


def sync_split(app, *, render: bool = True) -> Tuple[str, Optional[str]]:
    """Synchronize bottom-anchored Split, Legacy Full, or Off layout inside gd_scroll_wrap."""
    dock = getattr(app, "preview_dock_frame", None)
    editor_vp = getattr(app, "gd_editor_viewport", None)
    wrap = getattr(app, "gd_scroll_wrap", None)
    canvas = getattr(app, "dialogue_preview_canvas", None)
    if dock is None or editor_vp is None or wrap is None or canvas is None:
        return ("off", None)
    try:
        if not (dock.winfo_exists() and editor_vp.winfo_exists() and wrap.winfo_exists() and canvas.winfo_exists()):
            return ("off", None)
    except Exception:
        return ("off", None)

    prev_eff = get_effective_mode(app)
    user_mode = get_user_mode(app)
    eff_mode, reason = evaluate_effective_mode(app, user_mode)

    if eff_mode == "off" and user_mode != "off" and not _story_eligible(app):
        app._preview_user_mode = "off"
    app._preview_effective_mode = eff_mode
    app._preview_fallback_reason = reason

    var = getattr(app, "var_preview_compiled", None)
    if var is not None and getattr(app, "current_doc", None) is not None:
        want_var = eff_mode in ("split", "legacy")
        try:
            if bool(var.get()) != want_var:
                var.set(want_var)
        except Exception:
            pass

    sep = getattr(app, "preview_dock_sep", None)
    txt = getattr(app, "txt_dialogue", None)

    if eff_mode == "off":
        _cancel_timer(app)
        if dock.winfo_manager():
            dock.pack_forget()
        if not editor_vp.winfo_manager():
            editor_vp.pack(side="top", fill="both", expand=True)
        _ensure_clean_editor_packed(app)
        _ensure_txt_dialogue_editable(app, stamp_owner=(prev_eff == "legacy"))
        if prev_eff == "legacy" or getattr(app, "_preview_saved_editor_state", None) is not None:
            _restore_editor_state(app)
        if prev_eff == "legacy":
            _restore_focus_after_legacy_exit(app)
    elif eff_mode == "split":
        _ensure_txt_dialogue_editable(app, stamp_owner=(prev_eff == "legacy"))
        if prev_eff == "legacy" or getattr(app, "_preview_saved_editor_state", None) is not None:
            _restore_editor_state(app)
        if prev_eff == "legacy":
            _restore_focus_after_legacy_exit(app)

        if sep is not None and sep.winfo_exists() and not sep.winfo_manager():
            sep.pack(side="top", fill="x", before=canvas)
        try:
            if int(canvas.cget("height")) != PREVIEW_DOCK_HEIGHT:
                canvas.configure(height=PREVIEW_DOCK_HEIGHT)
        except Exception:
            pass

        # Always pack preview_dock_frame at side="bottom" BEFORE gd_editor_viewport
        # so the Preview stays anchored above Raw Commands and never scrolls off-screen.
        try:
            slaves = list(wrap.pack_slaves())
            dock_side = dock.pack_info().get("side") if dock.winfo_manager() == "pack" else None
        except Exception:
            slaves, dock_side = [], None
        if slaves != [dock, editor_vp] or dock_side != "bottom":
            if dock.winfo_manager():
                dock.pack_forget()
            if editor_vp.winfo_manager():
                editor_vp.pack_forget()
            dock.pack(side="bottom", fill="x", expand=False)
            editor_vp.pack(side="top", fill="both", expand=True)
        _ensure_clean_editor_packed(app)
    else:
        # Mode 2 (Legacy Full): replace editor cleanly inside gd_scroll_wrap.
        if prev_eff != "legacy":
            _save_editor_state(app)
        if txt is not None and txt.winfo_exists():
            txt.config(state="disabled")
        if sep is not None and sep.winfo_exists() and sep.winfo_manager():
            sep.pack_forget()
        if editor_vp.winfo_manager():
            editor_vp.pack_forget()
        try:
            dock_expand = str(dock.pack_info().get("expand")) if dock.winfo_manager() == "pack" else ""
            dock_fill = str(dock.pack_info().get("fill")) if dock.winfo_manager() == "pack" else ""
        except Exception:
            dock_expand, dock_fill = "", ""
        if dock.winfo_manager() != "pack" or dock_expand not in ("1", "True", "true") or dock_fill != "both":
            if dock.winfo_manager():
                dock.pack_forget()
            dock.pack(side="top", fill="both", expand=True)

    _sync_preview_tooltip(app, eff_mode, reason)
    if callable(getattr(app, "_update_top_header_title", None)):
        try:
            app._update_top_header_title()
        except Exception:
            pass
    if eff_mode in ("split", "legacy") and render:
        render_now(app)
    return (eff_mode, reason)


def set_preview_mode(app, mode: str, *, render: bool = True) -> Tuple[str, Optional[str]]:
    """Explicitly set the requested preview mode ('off' | 'split' | 'legacy')."""
    target = mode if mode in VALID_MODES else "off"
    app._preview_user_mode = target
    return sync_split(app, render=render)


def cycle_preview_mode(app) -> Tuple[str, Optional[str]]:
    """Advance the Preview toggle through Off -> Split -> Legacy Full -> Off."""
    prev_eff = get_effective_mode(app)
    if prev_eff == "off":
        app._preview_user_mode = "split"
    elif prev_eff == "split":
        app._preview_user_mode = "legacy"
    else:
        app._preview_user_mode = "off"
    return sync_split(app, render=True)


def schedule(app) -> None:
    """Coalesce edits/resize events into one layout + render sync pass."""
    _cancel_timer(app)
    if vars(app).get("_destroyed"):
        return
    if get_user_mode(app) == "off" or not _story_eligible(app):
        return

    def _run():
        vars(app).pop("_live_preview_timer", None)
        if vars(app).get("_destroyed"):
            return
        if get_user_mode(app) == "off" or not _story_eligible(app):
            if get_effective_mode(app) != "off":
                sync_split(app, render=False)
            return
        sync_split(app, render=True)

    try:
        app._live_preview_timer = app.after(35, _run)
    except Exception:
        pass


def on_viewport_configure(app) -> None:
    """Re-evaluate Conditions 2 & 3 and re-center fixed-size frame on viewport resize."""
    if vars(app).get("_destroyed") or get_user_mode(app) == "off" or not _story_eligible(app):
        return
    schedule(app)


def on_dialogue_focus_out(app) -> None:
    if not is_split_mode(app):
        return
    doc, idx = app.current_doc, app.current_box_idx
    if not 0 <= idx < len(doc.boxes):
        return
    box = doc.boxes[idx]

    def confirm():
        if (not vars(app).get("_destroyed") and app.current_doc is doc
                and app.current_box_idx == idx and idx < len(doc.boxes)
                and doc.boxes[idx] is box and is_split_mode(app)
                and app.focus_get() is not app.txt_dialogue
                and app._widget_owner_matches("dialogue")
                and app.txt_dialogue.get("1.0", "end-1c") == box.clean_text):
            sync_split(app, render=True)

    app.after_idle(confirm)


def on_dialogue_content_changed(app, *, immediate: bool = False) -> None:
    """Re-evaluate Condition 2 (editor full) and refresh Preview after text edits."""
    if vars(app).get("_destroyed") or get_user_mode(app) == "off" or not _story_eligible(app):
        return
    if immediate:
        sync_split(app, render=True)
    else:
        prev_eff = get_effective_mode(app)
        if prev_eff == "split":
            try:
                if app.focus_get() is getattr(app, "txt_dialogue", None):
                    render_now(app)
                    return
            except Exception:
                pass
        next_eff, _ = evaluate_effective_mode(app, get_user_mode(app))
        if next_eff != prev_eff:
            sync_split(app, render=True)
        else:
            schedule(app)


def refresh_mecab(app) -> None:
    """A transform toggle, committed settings or released spawn hold can change ruby."""
    if is_active(app):
        schedule(app)


def preview_tokens(app, text):
    """Use the live target text, never the original source pane's snapshot."""
    runtime = vars(app).get("_mecab_runtime")
    if runtime is None or not text or text.isascii():
        return ()
    cfg = runtime.config
    if cfg.render_style != "ruby" or cfg.reading_target == "none":
        return ()

    import weakref

    key = (id(app.current_doc), app.current_box_idx, runtime.dispatch_epoch, text)
    if vars(app).get("_preview_mecab_pending") == key:
        return ()
    host = weakref.ref(app)

    def ready(result):
        # Drained on the UI thread. Re-resolve the current editor and cache
        # instead of ever painting a worker result onto a possibly newer box.
        owner = host()
        if owner is None or vars(owner).get("_destroyed") or vars(owner).get("_preview_mecab_pending") != key:
            return
        del owner._preview_mecab_pending
        if (
            not result.error
            and id(owner.current_doc) == key[0]
            and owner.current_box_idx == key[1]
            and owner._mecab_runtime.get_cached(text) is not None
        ):
            refresh_mecab(owner)

    result = runtime.request_async("dialogue_preview", text, ready)
    if result is None:
        app._preview_mecab_pending = key
        app._schedule_mecab_poll()
        return ()
    if result.error or result.clean_text != text:
        return ()
    return result.tokens if any(t.has_ruby or t.word_break_after for t in result.tokens) else ()


def install_box_wheel(app):
    """Precede widget and class scrolling, including cards created by virtualization."""
    surfaces = (app.gd_scroll_wrap, app.continuous_wrap)
    tag = "MisoraBoxWheel"

    def register(widget):
        parent = widget
        while parent and parent is not app:
            if parent in surfaces:
                tags = widget.bindtags()
                if tag not in tags:
                    widget.bindtags((tag, *tags))
                break
            parent = getattr(parent, "master", None)

    def seed(widget):
        register(widget)
        for child in widget.winfo_children():
            seed(child)

    remainder = 0

    def navigate(event):
        nonlocal remainder
        try:
            if app.grab_current() not in (None, app):
                return None
        except Exception:
            pass
        if not app.current_doc or vars(app).get("subtitle_session"):
            return "break"
        delta = 120 if event.num == 4 else -120 if event.num == 5 else event.delta
        remainder += delta
        steps = abs(remainder) // 120
        delta = remainder
        remainder -= steps * (120 if delta > 0 else -120)
        for _ in range(steps):
            if delta > 0:
                app.on_prev_box()
            else:
                app.on_next_box()
        return "break"

    for surface in surfaces:
        seed(surface)
    app.bind("<Map>", lambda event: register(event.widget), add="+")
    for sequence in ("<Control-MouseWheel>", "<Control-Button-4>", "<Control-Button-5>"):
        app.bind_class(tag, sequence, navigate)
