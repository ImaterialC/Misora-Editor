"""Dialogue split ownership and navigation shared by editor surfaces."""


def _active(app):
    return (app.var_preview_compiled.get() and not app.var_continuous_view.get()
            and not getattr(app, "is_box0_active", False) and not vars(app).get("subtitle_session")
            and app.current_doc and 0 <= app.current_box_idx < len(app.current_doc.boxes))


def sync_split(app):
    pane = getattr(app, "preview_split", None)
    if pane is None:
        return
    canvas = app.dialogue_preview_canvas
    if _active(app):
        if not canvas.winfo_manager():
            pane.add(canvas, stretch="always", minsize=130)
    elif canvas.winfo_manager():
        pane.forget(canvas)
    schedule(app)


def schedule(app):
    """Coalesce edits. Resolve the document and target only when the timer fires."""
    pending = vars(app).pop("_live_preview_timer", None)
    if pending:
        app.after_cancel(pending)
    if not vars(app).get("preview_split") or not _active(app):
        return

    def render():
        vars(app).pop("_live_preview_timer", None)
        if _active(app) and app.dialogue_preview_canvas.winfo_manager():
            box = app.current_doc.boxes[app.current_box_idx]
            text = (app.txt_dialogue.get("1.0", "end-1c")
                    if app._widget_owner_matches("dialogue") else box.clean_text)
            app._render_dialogue_preview_frame(box.speaker, text)

    app._live_preview_timer = app.after(40, render)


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
