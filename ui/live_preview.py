"""Dialogue split ownership and navigation shared by editor surfaces."""


def _active(app):
    return (app.var_preview_compiled.get() and not app.var_continuous_view.get()
            and not getattr(app, "is_box0_active", False) and not vars(app).get("subtitle_session")
            and app.current_doc and 0 <= app.current_box_idx < len(app.current_doc.boxes))


def _cancel_timer(app):
    pending = vars(app).pop("_live_preview_timer", None)
    if pending:
        try:
            app.after_cancel(pending)
        except Exception:
            pass


def render_now(app):
    """Render the active Dialogue Preview synchronously and cancel any pending timer."""
    _cancel_timer(app)
    if vars(app).get("_destroyed") or not vars(app).get("preview_split") or not _active(app):
        return
    canvas = getattr(app, "dialogue_preview_canvas", None)
    if canvas is None:
        return
    try:
        if not canvas.winfo_exists() or not canvas.winfo_manager():
            return
    except Exception:
        return
    box = app.current_doc.boxes[app.current_box_idx]
    text = (app.txt_dialogue.get("1.0", "end-1c")
            if app._widget_owner_matches("dialogue") else box.clean_text)
    app._render_dialogue_preview_frame(box.speaker, text)


def sync_split(app):
    pane = getattr(app, "preview_split", None)
    if pane is None:
        return
    canvas = app.dialogue_preview_canvas
    if _active(app):
        if not canvas.winfo_manager():
            pane.add(canvas, stretch="always", minsize=130)
        render_now(app)
    else:
        if canvas.winfo_manager():
            pane.forget(canvas)
        _cancel_timer(app)


def schedule(app):
    """Coalesce edits. Resolve the document and target only when the timer fires."""
    _cancel_timer(app)
    if vars(app).get("_destroyed") or not vars(app).get("preview_split") or not _active(app):
        return

    def render():
        vars(app).pop("_live_preview_timer", None)
        if not vars(app).get("_destroyed"):
            render_now(app)

    app._live_preview_timer = app.after(40, render)


def refresh_mecab(app):
    """A transform toggle, committed settings or released spawn hold can change ruby."""
    if vars(app).get("preview_split") and _active(app):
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
        if (not result.error and id(owner.current_doc) == key[0]
                and owner.current_box_idx == key[1] and owner._mecab_runtime.get_cached(text) is not None):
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
    surfaces = (app.gd_canvas, app.continuous_wrap)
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
    windows = app.tk.call("tk", "windowingsystem") == "win32"

    def navigate(event):
        nonlocal remainder
        if not app.current_doc or vars(app).get("subtitle_session"):
            return "break"
        delta = 120 if event.num == 4 else -120 if event.num == 5 else event.delta
        if windows:
            # Precision touchpads can send several fractions of a notch.
            remainder = delta if remainder * delta < 0 else remainder + delta
            if abs(remainder) < 120:
                return "break"
            remainder = 0
        if delta > 0:
            app.on_prev_box()
        elif delta < 0:
            app.on_next_box()
        return "break"

    for surface in surfaces:
        seed(surface)
    app.bind("<Map>", lambda event: register(event.widget), add="+")
    for sequence in ("<Control-MouseWheel>", "<Control-Button-4>", "<Control-Button-5>"):
        app.bind_class(tag, sequence, navigate)
