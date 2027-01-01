"""Dialogue drawer presentation and live translation, owned by the Tk thread."""
from __future__ import annotations

from dataclasses import replace
import tkinter as tk
from tkinter import ttk

from core.mtl_engine import EXTERNAL_ENGINES, normalize_display_names
from ui import xuat_cache
from ui.dark_menubar import _theme_menu, popup
from ui.widgets import create_tooltip


_DEFAULT_NAMES = {
    "Local / Sugoi": "Sugoi",
    "Custom Offline HTTP": "Local",
    "Custom Offline CLI": "Custom CLI",
    "ATLAS V14 (32-bit Bridge)": "ATLAS V14",
}


def display_name(engine, cfg=None):
    return getattr(cfg, "mtl_display_names", {}).get(engine) or _DEFAULT_NAMES.get(engine, engine)


def configure_selector(combo, ids, variable, cfg):
    """Keep the selection variable canonical, even with duplicate custom labels."""
    labels = [display_name(e, cfg) for e in ids]
    combo.configure(values=[
        f"{label} ({engine})" if labels.count(label) > 1 else label
        for label, engine in zip(labels, ids)
    ])
    if variable.get() in ids:
        combo.current(ids.index(variable.get()))
    else:
        combo.set(variable.get())


def bind_selector(combo, ids, variable, cfg):
    configure_selector(combo, ids, variable, cfg)

    def selected(_event):
        index = combo.current()
        if index >= 0:
            variable.set(ids[index])

    combo.bind("<<ComboboxSelected>>", selected)


def ordered_engines(cfg, enabled=None):
    """Stable partition of the saved order. Hidden engines keep their slots."""
    pins = cfg.mtl_pinned_engines
    return sorted(
        (e for e in cfg.mtl_engine_order if enabled is None or enabled.get(e)),
        key=lambda e: e not in pins,
    )


def neighbor(cfg, engine, step, enabled=None):
    order = ordered_engines(cfg, enabled)
    if engine not in order:
        return None
    index = order.index(engine) + step
    if 0 <= index < len(order):
        other = order[index]
        pins = cfg.mtl_pinned_engines
        if (engine in pins) == (other in pins):
            return other
    return None


def _save(app, **changes):
    # Presentation preferences never touch provider revisions, credentials or consent.
    draft = replace(app.mtl_config, **changes)
    if not app._save_user_prefs(silent=True, mtl_config_override=draft):
        app.show_toast("Could not save MTL preferences.", is_error=True)
        return False
    app.mtl_config = draft
    return True


def move(app, engine, step, *, visible_only=True):
    other = neighbor(app.mtl_config, engine, step,
                     app._mtl_drawer_enabled_engines if visible_only else None)
    if other is None:
        return
    order = list(app.mtl_config.mtl_engine_order)
    i, j = order.index(engine), order.index(other)
    order[i], order[j] = other, engine
    if _save(app, mtl_engine_order=order):
        sync_cards(app)


def sync_cards(app):
    cfg = app.mtl_config
    combo = vars(app).get("cmb_mtl_all_engine")
    if combo is not None:
        configure_selector(combo, app._MTL_DRAWER_ENGINE_ORDER, app.var_mtl_all_engine, cfg)
    cards = vars(app).get("_mtl_drawer_cards", {})
    if not cards:
        return
    order = [xuat_cache.ENGINE, *ordered_engines(cfg, app._mtl_drawer_enabled_engines)]
    # Reorder existing frames only. Keep Text widgets, their undo stacks and focus.
    for eng in order:
        card = cards.get(eng)
        if not card or eng == xuat_cache.ENGINE:
            continue
        name = display_name(eng, cfg)
        card["lbl_engine"].configure(text=name)
        card["name_tip"].set_text(f"{name} · {eng}\nRight-click to rename, move or configure.")
        pinned = eng in cfg.mtl_pinned_engines
        card["btn_pin"].configure(style="Card.Pink.TButton" if pinned else "Card.Small.TButton")
        tip = f"{'Unpin' if pinned else 'Pin'} {eng}"
        if eng in app._MTL_DRAWER_PAID_ENGINES:
            tip += "\nPinned: Auto-translates on box switch (uses API quota)."
        card["pin_tip"].set_text(tip)
    if list(cards) != order:
        for eng in order:
            cards[eng]["frame"].pack_forget()
        reordered = {e: cards[e] for e in order}
        cards.clear()
        cards.update(reordered)
        for card in cards.values():
            card["frame"].pack(fill="x", padx=6, pady=4)


def _edit_row(app, card):
    old = card.get("edit_row")
    if old is not None and old.winfo_exists():
        old.destroy()
    row = app._tag_role(tk.Frame(card["frame"], bg=app.theme["bg_panel"]), "panel")
    row.pack(fill="x", padx=6, pady=3, before=card["scratchpad"])
    card["edit_row"] = row
    return row


def name_entry(parent, **kwargs):
    entry = ttk.Entry(parent, **kwargs)
    validate = entry.register(lambda value: len(value) <= 32 and (not value or value.isprintable()))
    entry.configure(validate="key", validatecommand=(validate, "%P"))
    return entry


def _rename(app, engine):
    row = _edit_row(app, app._mtl_drawer_cards[engine])
    entry = name_entry(row, width=10)
    entry.insert(0, display_name(engine, app.mtl_config))
    entry.select_range(0, "end")
    create_tooltip(entry, "Up to 32 characters. Leave blank to restore the default name.")

    def save(_event=None):
        names = normalize_display_names({**app.mtl_config.mtl_display_names, engine: entry.get()})
        if _save(app, mtl_display_names=names):
            row.destroy()
            sync_cards(app)
        return "break"

    ttk.Button(row, text="Save", style="Small.TButton", width=5, command=save).pack(side="right")
    ttk.Button(row, text="Cancel", style="Small.TButton", width=6, command=row.destroy).pack(side="right")
    entry.pack(side="left", expand=True, fill="x")

    def cancel(_event):
        row.destroy()
        return "break"

    entry.bind("<Return>", save)
    entry.bind("<Escape>", cancel)
    entry.focus_set()


def _toggle_pin(app, engine):
    pins = app.mtl_config.mtl_pinned_engines
    if engine in pins:
        if _save(app, mtl_pinned_engines=[e for e in pins if e != engine]):
            if engine in app._MTL_DRAWER_PAID_ENGINES:
                cancel_worker(app, engine)
            sync_cards(app)
        return

    def pin():
        current = app.mtl_config.mtl_pinned_engines
        if engine not in current and _save(app, mtl_pinned_engines=[*current, engine]):
            sync_cards(app)

    if engine not in app._MTL_DRAWER_PAID_ENGINES:
        pin()
        return
    row = _edit_row(app, app._mtl_drawer_cards[engine])
    app._tag_role(tk.Label(
        row, text=f"Pin {engine} and use API quota on live box switches?",
        bg=app.theme["bg_panel"], fg=app.theme["fg_text"], wraplength=175, justify="left",
    ), "label_panel").pack(anchor="w")
    ttk.Button(row, text="Pin", style="Small.TButton", command=lambda: (row.destroy(), pin())).pack(side="left")
    ttk.Button(row, text="Cancel", style="Small.TButton", command=row.destroy).pack(side="left")


def header_buttons(app, header, engine, configure):
    gear = ttk.Button(header, text="⚙", width=2, style="Card.Small.TButton", command=configure)
    gear.pack(side="right", padx=(2, 0))
    create_tooltip(gear, f"Configure {engine}")
    pin = ttk.Button(header, text="📌", width=2, style="Card.Small.TButton",
                     command=lambda: _toggle_pin(app, engine))
    pin.pack(side="right", padx=(2, 0))
    return {"btn_config": gear, "btn_pin": pin, "pin_tip": create_tooltip(pin, "Pin")}


def bind_header(app, header, engine, card):
    menu = tk.Menu(header, tearoff=False)
    menu.add_command(label="Rename…", command=lambda: _rename(app, engine))
    menu.add_command(label="Pin", command=lambda: _toggle_pin(app, engine))
    menu.add_command(label="Move Up", command=lambda: move(app, engine, -1))
    menu.add_command(label="Move Down", command=lambda: move(app, engine, 1))
    menu.add_command(label="Configure…", command=card["btn_config"].invoke)

    def show(event):
        cfg = app.mtl_config
        menu.entryconfigure(1, label="Unpin" if engine in cfg.mtl_pinned_engines else "Pin")
        for index, step in ((2, -1), (3, 1)):
            other = neighbor(cfg, engine, step, app._mtl_drawer_enabled_engines)
            menu.entryconfigure(index, state="normal" if other else "disabled")
        _theme_menu(menu, app.theme)
        popup(menu, event.x_root, event.y_root)
        return "break"

    for widget in [header, *header.winfo_children()]:
        if widget is not menu:
            widget.bind("<Button-3>", show)
    card["name_tip"] = create_tooltip(card["lbl_engine"], engine)


def attach_live_toggle(app, bar):
    button = ttk.Button(bar, width=11)
    button.pack(side="left")

    def paint():
        live = app.mtl_config.mtl_auto_translate
        button.configure(text="Ⅱ Pause live" if live else "▶ Resume", style="Small.TButton" if live else "Pink.TButton")

    def toggle():
        if _save(app, mtl_auto_translate=not app.mtl_config.mtl_auto_translate):
            paint()
            schedule(app)

    button.configure(command=toggle)
    create_tooltip(button, "Auto-translate after navigation while Dialogue is visible.\n"
                           "Pinned DeepL and LLM engines use API quota.")
    paint()
    # Map covers reopening the same box and restoring a collapsed pane.
    bar.bind("<Map>", lambda _e: schedule(app))
    bar.bind("<Unmap>", lambda _e: disarm(app))


def _visible(app):
    state = vars(app)
    return (not state.get("_destroyed") and state.get("_side_drawer_visible")
            and state.get("_side_drawer_tab") == "mtl"
            and state.get("_mtl_drawer_mode") == "dialogue"
            and app.mtl_config.mtl_auto_translate
            and app._mtl_refresh_bar.winfo_viewable())


def cancel_worker(app, engine):
    seq = vars(app).get("_mtl_auto_requests", {}).pop(engine, None)
    if seq is None or app._mtl_drawer_latest_seq.get(engine) != seq:
        return
    # Reject even a success already queued before the cancellation event.
    app._mtl_drawer_latest_seq[engine] = seq + 1
    event = app._mtl_drawer_cancel_events.pop(engine, None)
    if event is not None:
        event.set()
    card = app._mtl_drawer_cards.get(engine)
    if card and not vars(app).get("_destroyed"):
        xuat_cache.set_card_status(card, "Ready")


def disarm(app):
    cancel_debounce(app)
    for engine in list(vars(app).get("_mtl_auto_requests", {})):
        cancel_worker(app, engine)


def cancel_debounce(app):
    app._mtl_auto_token = None
    timer = vars(app).get("_mtl_auto_after_id")
    if timer is not None:
        app._mtl_auto_after_id = None
        try:
            app.after_cancel(timer)
        except tk.TclError:
            pass


def accept_result(app, engine, seq):
    """Only a live request may fill its still-empty scratchpad."""
    requests = vars(app).get("_mtl_auto_requests", {})
    if requests.get(engine) != seq:
        return True
    del requests[engine]
    if app._mtl_drawer_latest_seq.get(engine) != seq:
        return False
    card = app._mtl_drawer_cards.get(engine)
    if not card or not _visible(app):
        return False
    if card["scratchpad"].get("1.0", "end-1c"):
        xuat_cache.set_card_status(card, "Edited")
        return False
    return True


def restore_cached(app, engine, box, src_hash):
    """Fill a card from a valid session result without starting a request."""
    cached = xuat_cache.cached_external(app, engine, src_hash, box)
    if cached is None:
        return False
    card = app._mtl_drawer_cards.get(engine)
    if card:
        scratch = card["scratchpad"]
        if scratch.winfo_exists():
            key = xuat_cache.draft_key(app, box, engine, "dialogue")
            xuat_cache.display_result(app, card, key, cached)
        card["provider_text"] = cached
        card["provenance"] = (xuat_cache.external_miss_decision(app, box)
                              if xuat_cache.external_gated(app) else ("ungated",))
        card["stale"] = False
        xuat_cache.set_card_status(card, "Draft" if xuat_cache.capture_draft(app, card) else "Cached")
    return True


def reset_external(app, engine, card, box, src_hash, check_readiness):
    scratch = card["scratchpad"]
    if not scratch.winfo_exists() or restore_cached(app, engine, box, src_hash):
        return
    key = xuat_cache.draft_key(app, box, engine, "dialogue")
    edited = xuat_cache.display_result(app, card, key, "")
    card.update(provider_text=None, provenance=None, stale=False)
    if edited:
        xuat_cache.set_card_status(card, "Draft")
        return
    readiness = check_readiness(app, engine) if vars(app).get("_mtl_plugin_runtime") is not None else None
    if readiness is None:
        xuat_cache.set_card_status(card, "Ready")
    else:
        status, detail = readiness
        xuat_cache.set_card_status(card, status, detail, show_error_bar=True, error_detail=detail)


def _candidates(app):
    for engine, card in app._mtl_drawer_cards.items():
        if engine not in EXTERNAL_ENGINES or not app._mtl_drawer_enabled_engines.get(engine):
            continue
        if (xuat_cache.capture_draft(app, card) or card["provider_text"] is not None or card["scratchpad"].get("1.0", "end-1c")
                or card["lbl_status"].cget("text") == "Translating..."):
            continue
        yield engine


def schedule(app):
    """Debounce navigation. Revalidate both before scan and after async publication."""
    disarm(app)
    context = vars(app).get("_mtl_drawer_active_context")
    if not context or not context[2] or not _visible(app):
        return
    token = app._mtl_auto_token = object()
    revision = app._mtl_provider_rev
    gated = xuat_cache.external_gated(app)

    def current_box():
        if (token is not app._mtl_auto_token or not _visible(app)
                or gated != xuat_cache.external_gated(app)
                or revision != app._mtl_provider_rev or context != app._mtl_drawer_active_context):
            return None
        active = app._get_mtl_drawer_active_box()
        if not active or app._is_mtl_empty_or_punct(active[1].clean_text):
            return None
        box = active[1]
        if context == (str(app.current_file_path or ""), id(app.current_doc),
                       xuat_cache._uid(box), xuat_cache._hash_source(box.clean_text)):
            return box
        return None

    def can_call(engine):
        return engine not in app._MTL_DRAWER_PAID_ENGINES or engine in app.mtl_config.mtl_pinned_engines

    def ready(_index=None, error=None):
        box = current_box()
        if box is None or error:
            return
        if gated and xuat_cache.external_miss_decision(app, box) is None:
            return
        for engine in _candidates(app):
            if restore_cached(app, engine, box, context[3]) or not can_call(engine):
                continue
            before = app._mtl_drawer_req_seq
            app._dispatch_mtl_drawer_engine(engine)
            if app._mtl_drawer_req_seq != before:
                app._mtl_auto_requests[engine] = app._mtl_drawer_req_seq

    def fire():
        if app._mtl_auto_token is not token:
            return
        app._mtl_auto_after_id = None
        box = current_box()
        if box is None:
            return
        if not gated:
            ready()
            return
        if app._xuat_loading:
            # Join the host's generation. Never supersede a manual scan or F8.
            app._xuat_index_callbacks.append((app._xuat_index_seq, ready))
            return
        if xuat_cache.usable(app):
            if xuat_cache.external_miss_decision(app, box) is None:
                return
            if not any(can_call(e) and xuat_cache.cached_external(app, e, context[3], box) is None
                       for e in _candidates(app)):
                ready()
                return
        # Refresh freshness before sending a miss externally. Conflicts stay
        # in the XUAT card for explicit review, never a navigation-time modal.
        app._refresh_xuat_index_async(on_ready=ready, show_progress=False)

    app._mtl_auto_after_id = app.after(180, fire)
