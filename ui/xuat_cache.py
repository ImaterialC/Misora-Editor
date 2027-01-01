"""UI-thread XUAT cache presentation and conflict review. No document mutations."""
from __future__ import annotations

import hashlib
import html
import queue
import re
import threading
import tkinter as tk
from tkinter import ttk

from assets.icon import apply_window_icon
from core.xuat_index import ACTIVE, ARCHIVE, BACKUP, CacheState, ConflictChoices, match_box, read_indexed_source
from core.text_encoding import split_lines_preserve_eol
from ui.legacy_seam import resolve_legacy_callable
from ui.widgets import create_tooltip

ENGINE = "XUAT Cache"
# The requested #64748B on #F1F5F9 measures 4.34:1. Use the nearest darker slate.
PILLS = {
    ACTIVE: ("", "#DCFCE7", "#166534"),
    BACKUP: ("Misora Backup", "#DBEAFE", "#1E40AF"),
    ARCHIVE: ("XUAT Archive", "#FEF3C7", "#92400E"),
    None: ("No match", "#F1F5F9", "#627188"),
}
WARN_PILL = ("#FEF3C7", "#92400E")
DARK_PILLS = {
    ACTIVE: ("#173326", "#86EFAC"),
    BACKUP: ("#182942", "#93C5FD"),
    ARCHIVE: ("#3B2C16", "#FCD34D"),
    None: ("#2A2738", "#B4AFC4"),
}


def _pill_colors(app, category=None):
    from ui.theme_utils import is_light_theme
    if is_light_theme(getattr(app, "theme", None) or "#ffffff"):
        return WARN_PILL if category == ARCHIVE else PILLS[category][1:]
    return DARK_PILLS[category]


def refresh_card_colors(app):
    """Repaint in place without replacing the user's scratchpad or source."""
    t = app.theme
    for card in getattr(app, "_mtl_drawer_cards", {}).values():
        card["frame"].configure(bg=t["bg_panel"], highlightbackground=t["border"])
        card["lbl_engine"].master.configure(bg=t["bg_panel"])
        card["lbl_engine"].configure(bg=t["bg_panel"], fg=t["misora_pink"])
        card["scratchpad"].configure(bg=t["bg_editor"], fg=t["fg_text"],
                                     insertbackground=t["misora_pink"], selectbackground=t["highlight_bg"],
                                     selectforeground=t["fg_text"])
        if "pill" in card:
            card["btn_open"].master.configure(bg=t["bg_panel"])
            bg, fg = _pill_colors(app, card.get("pill_category"))
            card["pill"].configure(bg=bg, fg=fg)
            bg, fg = _pill_colors(app, ARCHIVE)
            card["warn_banner"].configure(bg=bg, fg=fg)



MAX_CARD_ERROR_CHARS = 450
_TRUNC_SUFFIX = "… (see Log)"
_CONTROL_BIDI_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200e\u200f\u202a-\u202e\u2066-\u2069]")
_HTML_SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_HTML_TAG_RE = re.compile(r"<[^>]*>")
_WS_RE = re.compile(r"\s+")


def _scrub_card_secrets(text: str) -> str:
    try:
        from core.mtl_plugins.http_transport import scrub_secrets
        return scrub_secrets(text)
    except Exception:
        return text


def sanitize_card_error_text(text: str, *, max_chars: int = MAX_CARD_ERROR_CHARS) -> str:
    """Scrub secrets, strip HTML/control/bidi chars, collapse whitespace, and cap length."""
    raw = str(text or "")
    scrubbed = _scrub_card_secrets(raw)
    if "<" in scrubbed and ">" in scrubbed:
        scrubbed = _HTML_SCRIPT_STYLE_RE.sub(" ", scrubbed)
        scrubbed = _HTML_TAG_RE.sub(" ", scrubbed)
        scrubbed = html.unescape(scrubbed)
    cleaned = _CONTROL_BIDI_RE.sub("", scrubbed)
    cleaned = _WS_RE.sub(" ", cleaned).strip()
    if max_chars > 0 and len(cleaned) > max_chars:
        cut = max(1, max_chars - len(_TRUNC_SUFFIX))
        cleaned = cleaned[:cut].rstrip() + _TRUNC_SUFFIX
    return cleaned


def update_err_bar_wrap(card, bar_width: int = 0) -> None:
    """Compute narrow-drawer-safe wraplength for card err_bar lbl_error."""
    if not isinstance(card, dict):
        return
    err_bar = card.get("err_bar")
    lbl_error = card.get("lbl_error")
    btn_err = card.get("btn_err_config")
    if lbl_error is None:
        return
    try:
        if hasattr(lbl_error, "winfo_exists") and not lbl_error.winfo_exists():
            return
        width = int(bar_width or 0)
        if width <= 1 and err_bar is not None and hasattr(err_bar, "winfo_width"):
            width = int(err_bar.winfo_width() or 0)
        if width <= 1 and err_bar is not None and hasattr(err_bar, "master") and hasattr(err_bar.master, "winfo_width"):
            width = int(err_bar.master.winfo_width() or 0) - 12
        btn_w = 0
        if btn_err is not None and hasattr(btn_err, "winfo_reqwidth"):
            try:
                btn_w = int(btn_err.winfo_reqwidth() or 0)
            except Exception:
                btn_w = 0
        if btn_w <= 0:
            btn_w = 56
        wrap = max(90, width - btn_w - 18) if width > 1 else 160
        lbl_error.configure(wraplength=wrap)
    except (tk.TclError, AttributeError, ValueError):
        pass


def sync_err_bar(card, *, show: bool = False, detail: str = "", tooltip: str = "") -> None:
    """Show/hide a card's collapsible error bar using explicit state (never label substring matching)."""
    if not isinstance(card, dict):
        return
    clean_detail = sanitize_card_error_text(detail) if show else ""
    clean_tip = sanitize_card_error_text(tooltip or detail) if show else ""
    card["err_bar_visible"] = bool(show)
    card["err_bar_detail"] = clean_detail
    err_bar = card.get("err_bar")
    lbl_error = card.get("lbl_error")
    if err_bar is None:
        return
    try:
        if hasattr(err_bar, "winfo_exists") and not err_bar.winfo_exists():
            return
    except tk.TclError:
        return
    if not show:
        try:
            err_bar.pack_forget()
        except (tk.TclError, AttributeError):
            pass
        if lbl_error is not None:
            tip = getattr(lbl_error, "_tooltip", None)
            if tip is not None and hasattr(tip, "set_text"):
                tip.set_text("")
        return
    if lbl_error is not None:
        try:
            if not hasattr(lbl_error, "winfo_exists") or lbl_error.winfo_exists():
                lbl_error.configure(text=clean_detail)
            tip = getattr(lbl_error, "_tooltip", None)
            if tip is not None and hasattr(tip, "set_text"):
                tip.set_text(clean_tip)
        except (tk.TclError, AttributeError):
            pass
    try:
        scratch = card.get("scratchpad")
        pack_kw = {"fill": "x", "padx": 6, "pady": (0, 3)}
        if scratch is not None and (not hasattr(scratch, "winfo_exists") or scratch.winfo_exists()):
            pack_kw["before"] = scratch
        err_bar.pack(**pack_kw)
    except (tk.TclError, AttributeError):
        try:
            err_bar.pack(fill="x", padx=6, pady=(0, 3))
        except (tk.TclError, AttributeError):
            pass
    update_err_bar_wrap(card)


def set_card_status(
    card,
    text: str,
    tooltip: str = "",
    *,
    show_error_bar: bool = False,
    error_detail: str = "",
    full_tooltip: str = "",
) -> None:
    """Single shared card status + err_bar renderer for all drawer/cache status writers."""
    if not isinstance(card, dict):
        return
    lbl = card.get("lbl_status")
    if lbl is not None:
        try:
            if not hasattr(lbl, "winfo_exists") or lbl.winfo_exists():
                lbl.config(text=text)
        except (tk.TclError, AttributeError):
            pass
    tip_text = (full_tooltip or tooltip or text)
    if show_error_bar:
        tip_text = sanitize_card_error_text(tip_text)
    tip = card.get("status_tooltip")
    if tip is not None and hasattr(tip, "set_text"):
        tip.set_text(tip_text)
    sync_err_bar(
        card,
        show=show_error_bar,
        detail=(error_detail or tooltip or text) if show_error_bar else "",
        tooltip=tip_text if show_error_bar else "",
    )


def _uid(box):
    from ui.mixins.mtl_drawer import _fallback_get_box_uid
    return resolve_legacy_callable("_get_box_uid", _fallback_get_box_uid)(box)


def _fallback_hash_source(text: str) -> str:
    return hashlib.sha256((text or "").strip().encode("utf-8")).hexdigest()


def _hash_source(text: str) -> str:
    return resolve_legacy_callable("_hash_mtl_source", _fallback_hash_source)(text)


def _safe_current_doc(app):
    if app is None:
        return None
    if hasattr(app, "__dict__"):
        return vars(app).get("current_doc")
    return getattr(app, "current_doc", None)


def draft_key(app, box, engine, mode):
    state = vars(app)
    return (str(state.get("current_file_path") or ""), id(_safe_current_doc(app)),
            _uid(box), engine, state.get("_active_doc_lifetime_id"), mode, box.clean_text)


def capture_draft(app, pad):
    """Compare against the last programmatic display, including a deliberate clear."""
    key = pad.get("draft_key")
    scratch = pad.get("scratchpad")
    if key is None or scratch is None or not scratch.winfo_exists():
        return False
    drafts = vars(app).setdefault("_mtl_drafts", {})
    current = scratch.get("1.0", "end-1c")
    if current != pad["displayed"]:
        drafts[key] = current
        pad["displayed"] = current
    return key in drafts


def all_pad(app):
    pad = vars(app).setdefault("_mtl_all_pad", {})
    pad["scratchpad"] = vars(app).get("txt_mtl_all_scratchpad")
    return pad


def all_draft(app, box, engine, fallback):
    return vars(app).get("_mtl_drafts", {}).get(draft_key(app, box, engine, "all_script"), fallback)


def display_result(app, pad, key, value, *, arrival=False):
    capture_draft(app, pad)
    drafts = vars(app).get("_mtl_drafts", {})
    edited = key in drafts
    if edited and arrival:
        vars(app).setdefault("_mtl_pending_results", {})[key] = value
    text = drafts.get(key, value)
    scratch = pad["scratchpad"]
    if pad.get("draft_key") != key or pad.get("displayed") != text:
        scratch.delete("1.0", "end")
        if text:
            scratch.insert("1.0", text)
        scratch.edit_reset()
    pad.update(draft_key=key, displayed=text)
    return edited


def clear_provider(app, pad):
    if capture_draft(app, pad):
        return
    scratch = pad["scratchpad"]
    scratch.delete("1.0", "end")
    if hasattr(scratch, "edit_reset"):
        scratch.edit_reset()
    pad["displayed"] = ""
    # A live editor can start a new draft even while the provider is unavailable.
    if hasattr(scratch, "edit_modified"):
        scratch.edit_modified(False)
    else:
        pad.pop("draft_key", None)


def make_manual_override_provenance(app, box):
    """Build canonical 4-tuple provenance for explicit per-engine direct MTL bypass."""
    doc = _safe_current_doc(app)
    if doc is None or box is None:
        return None
    return ("manual_override", id(doc), _uid(box), _hash_source(getattr(box, "clean_text", "")))


def is_manual_override_provenance(prov, app, box) -> bool:
    """Validate canonical 4-tuple manual-override provenance against active doc, box UID, and text hash."""
    if not (isinstance(prov, tuple) and len(prov) == 4 and prov[0] == "manual_override"):
        return False
    expected = make_manual_override_provenance(app, box)
    return expected is not None and prov == expected


def lookup(app, box):
    return match_box(app.xuat_entries, _uid(box), box.clean_text,
                     getattr(app, "_original_jp_by_uid", {}), getattr(app, "sync_manager", None))


def _describe(row):
    label = f"\nHeader source · {row.source_label}" if row.source_label else ""
    return f"{row.category} · line {row.line_number}\n{row.file_path}{label}"


def _selection(app, match):
    ctx = app._mtl_all_ctx_key(match.uid, ENGINE)
    choice = app._xuat_choices.get(ctx)
    if choice:
        revision, batch, prior, row = choice
        if (revision == app._xuat_revision and prior == match
                and (batch is None or batch == app._mtl_all_batch_gen)):
            return row
    return None


def usable(app):
    snapshot = app.xuat_entries
    return (snapshot is not None and not app._xuat_loading and snapshot.complete
            and vars(app).get("_xuat_state", snapshot.state) in
            (CacheState.READY_EMPTY, CacheState.READY_WITH_DATA)
            and snapshot.sources == app._cache_sources()
            and ("_xuat_build_candidates" not in vars(app)
                 or app._xuat_build_candidates == app._xuat_candidates()))


def valid(app, box):
    return usable(app) and _selection(app, lookup(app, box)) is not None


def external_gated(app) -> bool:
    """True when external MTL engines must be gated by XUAT provenance on this host."""
    if not hasattr(app, "__dict__"):
        return False
    app_vars = vars(app)
    cfg = app_vars.get("mtl_config")
    return bool(getattr(cfg, "use_xuat_cache", False)) and "_xuat_index_seq" in app_vars


def external_miss_decision(app, box):
    """Return (revision, match) iff XUAT is usable and box has a verified miss."""
    if box is None or not usable(app):
        return None
    match = lookup(app, box)
    if match.problem or match.rows:
        return None
    app_vars = vars(app) if hasattr(app, "__dict__") else {}
    return (app_vars.get("_xuat_revision", 0), match)


def record_external_cache(app, engine_name: str, src_hash: str, provenance) -> None:
    """Record originating XUAT provenance for a drawer-cache entry."""
    if not hasattr(app, "__dict__") or engine_name == ENGINE:
        return
    prov_map = vars(app).get("_mtl_drawer_cache_provenance")
    if not isinstance(prov_map, dict):
        prov_map = {}
        app._mtl_drawer_cache_provenance = prov_map
    prov_map[(engine_name, src_hash)] = provenance
    cache = vars(app).get("_mtl_drawer_cache")
    if isinstance(cache, dict):
        for stale_key in list(prov_map):
            if stale_key not in cache:
                prov_map.pop(stale_key, None)


def cached_external(app, engine_name: str, src_hash: str, box):
    """Return cached external translation only when valid under current XUAT provenance."""
    if engine_name == ENGINE:
        return None
    app_vars = vars(app) if hasattr(app, "__dict__") else {}
    cache = app_vars.get("_mtl_drawer_cache")
    if not cache or (engine_name, src_hash) not in cache:
        return None
    if external_gated(app):
        if app_vars.get("_xuat_loading"):
            # A pending scan cannot authorize reuse or establish that a result is stale.
            return None
        expected = external_miss_decision(app, box)
        prov_map = app_vars.get("_mtl_drawer_cache_provenance")
        recorded = prov_map.get((engine_name, src_hash)) if isinstance(prov_map, dict) else None
        cur_rev = app_vars.get("_xuat_revision", 0)
        if not usable(app) or not isinstance(recorded, tuple) or len(recorded) != 2 or recorded[0] != cur_rev:
            cache.pop((engine_name, src_hash), None)
            if isinstance(prov_map, dict):
                prov_map.pop((engine_name, src_hash), None)
            return None
        if expected is None or recorded != expected:
            return None
    if hasattr(cache, "move_to_end"):
        cache.move_to_end((engine_name, src_hash))
    return cache[(engine_name, src_hash)]


def record_all_result(app, ctx, provenance) -> None:
    """Record originating XUAT provenance for an All Script result entry."""
    if not hasattr(app, "__dict__"):
        return
    prov_map = vars(app).get("_mtl_all_provenance")
    if not isinstance(prov_map, dict):
        prov_map = {}
        app._mtl_all_provenance = prov_map
    prov_map[ctx] = provenance


def all_result_valid(
    app,
    box,
    ctx,
    *,
    allow_untracked: bool = False,
    allow_manual_override: bool = False,
) -> bool:
    """Validate whether an All Script result/scratchpad entry is current for box."""
    if isinstance(ctx, tuple) and ctx and ctx[-1] == ENGINE:
        return valid(app, box)
    if not external_gated(app):
        return True
    app_vars = vars(app) if hasattr(app, "__dict__") else {}
    results = app_vars.get("_mtl_all_results", {})
    prov_map = app_vars.get("_mtl_all_provenance")
    recorded = prov_map.get(ctx) if isinstance(prov_map, dict) else None
    if allow_manual_override and is_manual_override_provenance(recorded, app, box):
        return True
    expected = external_miss_decision(app, box)
    if expected is None:
        return False
    if isinstance(results, dict) and ctx in results:
        return recorded == expected
    if recorded is not None and recorded != expected:
        return False
    return allow_untracked


def external_card_valid(app, box, card) -> bool:
    """Validate whether a Dialogue external engine card may be applied under XUAT gating."""
    if not external_gated(app):
        return True
    prov = card.get("provenance")
    if is_manual_override_provenance(prov, app, box) and not card.get("stale"):
        return True
    expected = external_miss_decision(app, box)
    if expected is None:
        return False
    if prov is not None:
        return prov == expected
    if card.get("stale"):
        return False
    return True


def invalidate_external(app, *, force: bool = False) -> None:
    """Purge stale cache-gated external results from caches, All Script maps, and cards."""
    if not hasattr(app, "__dict__"):
        return
    app_vars = vars(app)
    gated = external_gated(app) or force
    cache = app_vars.get("_mtl_drawer_cache")
    cache_prov = app_vars.get("_mtl_drawer_cache_provenance")
    if isinstance(cache, dict):
        if gated:
            cache.clear()
            if isinstance(cache_prov, dict):
                cache_prov.clear()
        elif isinstance(cache_prov, dict):
            for key in [k for k, prov in cache_prov.items() if prov not in (None, ("ungated",))]:
                cache.pop(key, None)
                cache_prov.pop(key, None)

    all_prov = app_vars.get("_mtl_all_provenance")
    mappings = tuple(
        m for m in (
            app_vars.get("_mtl_all_results"),
            app_vars.get("_mtl_all_statuses"),
            app_vars.get("_mtl_all_errors"),
        )
        if isinstance(m, dict)
    )
    if gated:
        for mapping in mappings:
            for ctx in [k for k in mapping if not (isinstance(k, tuple) and k and k[-1] == ENGINE)]:
                mapping.pop(ctx, None)
        if isinstance(all_prov, dict):
            all_prov.clear()
    elif isinstance(all_prov, dict):
        for ctx in [k for k, prov in all_prov.items() if prov not in (None, ("ungated",))]:
            for mapping in mappings:
                mapping.pop(ctx, None)
            all_prov.pop(ctx, None)

    all_eng_var = app_vars.get("var_mtl_all_engine")
    all_eng = all_eng_var.get() if all_eng_var is not None else None
    all_scratch = app_vars.get("txt_mtl_all_scratchpad")
    if all_scratch is not None and all_scratch.winfo_exists() and all_eng != ENGINE and gated:
        clear_provider(app, all_pad(app))

    cards = app_vars.get("_mtl_drawer_cards")
    if isinstance(cards, dict):
        for eng, card in cards.items():
            if eng == ENGINE or not isinstance(card, dict):
                continue
            prov = card.get("provenance")
            if not gated and prov in (None, ("ungated",)):
                continue
            scratch = card.get("scratchpad")
            current = scratch.get("1.0", "end-1c") if scratch is not None and scratch.winfo_exists() else ""
            had_content = bool(prov not in (None, ("stale",)) or current)
            # A scan may finish while the user is typing. Keep edits visible
            # but invalidate their provenance just like unedited provider text.
            edited = capture_draft(app, card) or (current and "provider_text" in card and current != card["provider_text"])
            had_content = bool(had_content or edited or card.get("stale"))
            if not edited and scratch is not None and scratch.winfo_exists():
                clear_provider(app, card)
            card["provider_text"] = None
            card["provenance"] = ("stale",) if had_content else None
            card["stale"] = had_content
            if had_content:
                set_card_status(card, "Refresh required", "Refresh required", show_error_bar=False)
            else:
                sync_err_bar(card, show=False)


def invalidate_engines(app, engines) -> None:
    """Selectively purge cached/drawer results only for specified external engines."""
    if not hasattr(app, "__dict__"):
        return
    target_engines = {e for e in (engines or ()) if isinstance(e, str) and e and e != ENGINE}
    if not target_engines:
        return
    app_vars = vars(app)

    cache = app_vars.get("_mtl_drawer_cache")
    cache_prov = app_vars.get("_mtl_drawer_cache_provenance")
    if isinstance(cache, dict):
        for key in [k for k in cache if isinstance(k, tuple) and k and k[0] in target_engines]:
            cache.pop(key, None)
            if isinstance(cache_prov, dict):
                cache_prov.pop(key, None)

    last_ctx = app_vars.get("_mtl_all_last_ctx")
    all_results = app_vars.get("_mtl_all_results")
    prev_all_val = all_results.get(last_ctx) if (isinstance(all_results, dict) and last_ctx is not None) else None

    all_prov = app_vars.get("_mtl_all_provenance")
    mappings = tuple(
        m for m in (
            all_results,
            app_vars.get("_mtl_all_statuses"),
            app_vars.get("_mtl_all_errors"),
        )
        if isinstance(m, dict)
    )
    for mapping in mappings:
        for ctx in [k for k in mapping if isinstance(k, tuple) and len(k) >= 4 and k[3] in target_engines]:
            mapping.pop(ctx, None)
    if isinstance(all_prov, dict):
        for ctx in [k for k in all_prov if isinstance(k, tuple) and len(k) >= 4 and k[3] in target_engines]:
            all_prov.pop(ctx, None)

    all_eng_var = app_vars.get("var_mtl_all_engine")
    all_eng = all_eng_var.get() if all_eng_var is not None else None
    all_scratch = app_vars.get("txt_mtl_all_scratchpad")
    if all_scratch is not None and all_scratch.winfo_exists() and all_eng in target_engines:
        cur_all_text = all_scratch.get("1.0", "end-1c")
        if not capture_draft(app, all_pad(app)) and prev_all_val is not None and cur_all_text == prev_all_val:
            clear_provider(app, all_pad(app))

    cards = app_vars.get("_mtl_drawer_cards")
    if isinstance(cards, dict):
        for eng in target_engines:
            card = cards.get(eng)
            if not isinstance(card, dict):
                continue
            prov = card.get("provenance")
            scratch = card.get("scratchpad")
            has_provider_prov = prov not in (None, ("stale",))
            cur_text = scratch.get("1.0", "end-1c") if (scratch is not None and scratch.winfo_exists()) else ""
            if not has_provider_prov:
                is_provider_content = False
            elif "provider_text" in card:
                provider_text = card.get("provider_text")
                is_provider_content = provider_text is not None and cur_text == provider_text
            else:
                is_provider_content = True

            edited = capture_draft(app, card)
            if prov == ("stale",) or card.get("stale"):
                card.update(provider_text=None, provenance=("stale",), stale=True)
                continue
            if is_provider_content and not edited:
                if scratch is not None and scratch.winfo_exists():
                    clear_provider(app, card)
                card["provider_text"] = None
                card["provenance"] = ("stale",)
                card["stale"] = True
                set_card_status(card, "Refresh required", "Refresh required", show_error_bar=False)
            else:
                # Preserve manual user-edited scratchpad text; detach stale provider metadata.
                card["provider_text"] = None
                card["provenance"] = None
                card["stale"] = False
                sync_err_bar(card, show=False)


def _set_warn_banner(card, show: bool, text: str = "", tooltip: str = "") -> None:
    banner = card.get("warn_banner")
    if banner is None:
        return
    try:
        if hasattr(banner, "winfo_exists") and not banner.winfo_exists():
            return
    except tk.TclError:
        return
    if not show:
        try:
            banner.pack_forget()
        except (tk.TclError, AttributeError):
            pass
        return
    try:
        banner.configure(text=text)
        tip = getattr(banner, "_tooltip", None)
        if tip is not None and hasattr(tip, "set_text"):
            tip.set_text(tooltip)
        scratch = card.get("scratchpad")
        pack_kw = {"fill": "x", "padx": 6, "pady": (0, 3)}
        if scratch is not None and (not hasattr(scratch, "winfo_exists") or scratch.winfo_exists()):
            pack_kw["before"] = scratch
        banner.pack(**pack_kw)
    except (tk.TclError, AttributeError):
        pass


def _snapshot_warn_count(snapshot) -> int:
    if snapshot is not None and hasattr(snapshot, "decode_warning_count"):
        try:
            return int(snapshot.decode_warning_count() or 0)
        except Exception:
            return 0
    return 0


def _snapshot_warn_tooltip(snapshot, n_warn: int) -> str:
    warn_lines = snapshot.warning_diagnostic_lines(max_items=3) if hasattr(snapshot, "warning_diagnostic_lines") else []
    diag_block = ("\n" + "\n".join(warn_lines)) if warn_lines else ""
    plural = "s" if n_warn != 1 else ""
    return (
        f"{n_warn} corrupt file{plural} skipped; missing entries may fall back to external MTL."
        f"{diag_block}\nClick to inspect Scan Report."
    )


def sync_card(app):
    card = app._mtl_drawer_cards.get(ENGINE)
    if not card or "pill" not in card:
        return
    active = app._get_mtl_drawer_active_box()
    match = lookup(app, active[1]) if active else None
    snapshot = app.xuat_entries
    row = None
    is_usable = usable(app)
    if match and is_usable:
        row = _selection(app, match) or match.preferred
    conflict = bool(match and match.conflict and not row)
    n_warn = _snapshot_warn_count(snapshot) if is_usable else 0
    category = row.category if row else None
    text = PILLS[category][0]
    text = text or row.file_path.name
    hint = _describe(row) if row else "No matching translation"
    show_banner = False
    banner_text = ""
    banner_tip = ""
    if app._xuat_loading:
        text, hint = "Checking sources", "Waiting for the current XUAT scan."
    elif snapshot is not None and snapshot.problem:
        text = "Scan incomplete"
        diag_lines = snapshot.diagnostic_lines(max_items=3) if hasattr(snapshot, "diagnostic_lines") else []
        diag_block = ("\n" + "\n".join(diag_lines)) if diag_lines else ""
        hint = f"{snapshot.problem}.{diag_block}\nClick to inspect available rows or fix/disable the failing source and refresh."
    elif not is_usable:
        text, hint = "Refresh required", "Check enabled XUAT sources before applying."
    elif conflict:
        text = "Review conflicts"
        hint = "Click to review all conflicting translations and their sources."
        if n_warn > 0:
            plural = "s" if n_warn != 1 else ""
            banner_text = f"⚠ {n_warn} corrupt file{plural} skipped · View report"
            banner_tip = _snapshot_warn_tooltip(snapshot, n_warn)
            hint += "\n" + banner_tip
            show_banner = True
    elif n_warn > 0:
        plural = "s" if n_warn != 1 else ""
        banner_text = f"⚠ {n_warn} corrupt file{plural} skipped · View report"
        banner_tip = _snapshot_warn_tooltip(snapshot, n_warn)
        show_banner = True
        if row is not None:
            hint += "\n" + banner_tip
        else:
            text = f"⚠ {n_warn} corrupt skipped"
            category = ARCHIVE
            hint = banner_tip
    if match and not match.registered:
        text += " *"
        hint += "\n* Using current text. No registered Japanese key."
    if match and len(match.rows) > 1:
        hint += f"\n{len(match.rows)} source rows · click to inspect"
    clickable = bool((match and (match.rows or match.problem)) or n_warn > 0)
    card["pill_category"] = category
    bg, fg = _pill_colors(app, category)
    card["pill"].configure(text=text, bg=bg, fg=fg, cursor="hand2" if clickable else "")
    for name in ("pill", "btn_open"):
        card[name]._tooltip.set_text(hint)
    _set_warn_banner(card, show_banner, banner_text, banner_tip)
    card["btn_open"].configure(state="normal" if row else "disabled")
    card["btn_apply"].configure(state="normal" if row else "disabled")
    card["source"] = row
    card["context"] = (app._mtl_all_ctx_key(match.uid, ENGINE), app._xuat_revision, match) if match else None
    if active:
        key = draft_key(app, active[1], ENGINE, "dialogue")
        if display_result(app, card, key, row.value if row else ""):
            card["pill"].configure(text=f"{text} · Draft")
    else:
        capture_draft(app, card)
        card.pop("draft_key", None)
        card["scratchpad"].delete("1.0", "end")
        card["scratchpad"].edit_reset()


def card_valid(app, box, card):
    if not card.get("source") or not usable(app):
        return False
    match = lookup(app, box)
    return (app._cache_sources() == app.xuat_entries.sources
            and card.get("context") == (app._mtl_all_ctx_key(match.uid, ENGINE), app._xuat_revision, match)
            and card["source"] == (_selection(app, match) or match.preferred))


def _open_file(app):
    card = app._mtl_drawer_cards[ENGINE]
    active = app._get_mtl_drawer_active_box()
    if not active or not card_valid(app, active[1], card):
        app.show_toast("Refresh XUAT Cache to check this source.")
        return
    row = card["source"]
    snapshot = app.xuat_entries
    seq = app._xuat_index_seq
    index = snapshot.enabled[row.category]
    result = queue.SimpleQueue()

    def read():
        try:
            result.put((split_lines_preserve_eol(read_indexed_source(index, row)), None))
        except Exception as exc:
            result.put((None, str(exc)))

    def display():
        app._xuat_view_poll = None
        if getattr(app, "_destroyed", False) or seq != app._xuat_index_seq:
            return
        try:
            lines, error = result.get_nowait()
        except queue.Empty:
            app._xuat_view_poll = app.after(30, display)
            return
        current = app._get_mtl_drawer_active_box()
        if error:
            app.show_toast(f"{error}. Refresh XUAT Cache.")
        elif current and card.get("source") == row and card_valid(app, current[1], card):
            _viewer(app, row, lines)

    if vars(app).get("_xuat_view_poll"):
        app.after_cancel(app._xuat_view_poll)
    threading.Thread(target=read, daemon=True).start()
    display()


def _style_window(win, app):
    win.configure(bg=app.theme["bg_panel"])
    apply_window_icon(win)
    return dict(background=app.theme["bg_editor"], foreground=app.theme["fg_text"],
                insertbackground=app.theme["fg_text"])


def _viewer(app, row, lines):
    path = row.file_path
    win = tk.Toplevel(app)
    colors = _style_window(win, app)
    win.title(f"{path.name} · Read only")
    win.transient(app)
    ttk.Label(win, text=_describe(row), padding=10).pack(anchor="w")
    view = tk.Text(win, width=92, height=24, wrap="none", **colors)
    for axis in ("x", "y"):
        bar = ttk.Scrollbar(win, orient="horizontal" if axis == "x" else "vertical",
                            command=getattr(view, axis + "view"))
        view.configure(**{axis + "scrollcommand": bar.set})
        bar.pack(side="bottom" if axis == "x" else "right", fill=axis)
    view.pack(fill="both", expand=True)
    view.insert("1.0", "\n".join(line for line, _ in lines))
    bg, fg = _pill_colors(app, ARCHIVE)
    view.tag_configure("hit", background=bg, foreground=fg)
    view.tag_add("hit", f"{row.line_number}.0", f"{row.line_number}.end")
    view.configure(state="disabled")
    view.see(f"{row.line_number}.0")


class ScanReportDialog(tk.Toplevel):
    """Unbounded read-only XUAT scan report showing blocking failures, decode warnings, and exclusions."""

    def __init__(self, parent, app, *, previous_grab=None):
        super().__init__(parent)
        self._app = app
        self._parent = parent
        self._previous_grab = previous_grab
        self._destroyed = False
        self.transient(parent)
        colors = _style_window(self, app)
        self.title("XUAT Scan Report")
        self.geometry("780x500")
        self.minsize(560, 360)

        snapshot = getattr(app, "xuat_entries", None)
        n_fail = snapshot.total_failure_count() if snapshot is not None and hasattr(snapshot, "total_failure_count") else 0
        n_warn = _snapshot_warn_count(snapshot)
        excluded_rows = (
            [
                (cat_name, ex_path)
                for cat_name, idx in snapshot.enabled.items()
                for ex_path in getattr(idx, "excluded_paths", ())
            ]
            if snapshot is not None and hasattr(snapshot, "enabled")
            else []
        )

        hdr = ttk.Label(
            self,
            text=f"XUAT Scan Report — {n_fail} blocking failure(s), {n_warn} corrupt file(s) skipped, {len(excluded_rows)} excluded path(s)",
            font=("Segoe UI", 10, "bold"),
            padding=(14, 12, 14, 4),
        )
        hdr.pack(anchor="w")

        if n_warn > 0:
            plural = "s" if n_warn != 1 else ""
            note = tk.Label(
                self,
                text=f"⚠ {n_warn} corrupt file{plural} skipped; missing entries may fall back to external MTL.",
                bg=_pill_colors(app, ARCHIVE)[0],
                fg=_pill_colors(app, ARCHIVE)[1],
                anchor="w",
                justify="left",
                padx=10,
                pady=6,
                font=("Segoe UI", 9, "bold"),
            )
            note.pack(fill="x", padx=14, pady=(0, 6))

        btn_bar = ttk.Frame(self, padding=(14, 8))
        btn_bar.pack(side="bottom", fill="x")
        ttk.Button(btn_bar, text="Refresh XUAT", command=self._on_refresh).pack(side="left")
        ttk.Button(btn_bar, text="Close", command=self.destroy).pack(side="right")

        body = tk.Frame(self, bg=app.theme["bg_panel"])
        body.pack(fill="both", expand=True, padx=14, pady=(0, 4))
        text = tk.Text(body, wrap="none", font=("Consolas", 9), padx=8, pady=6, **colors)
        ybar = ttk.Scrollbar(body, orient="vertical", command=text.yview)
        xbar = ttk.Scrollbar(body, orient="horizontal", command=text.xview)
        text.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
        ybar.pack(side="right", fill="y")
        xbar.pack(side="bottom", fill="x")
        text.pack(fill="both", expand=True)

        lines = []
        if snapshot is None:
            lines.append("No XUAT snapshot available.")
        else:
            lines.append(snapshot.summary())
            lines.append("")
            blocking = snapshot.failure_details(max_items=0) if hasattr(snapshot, "failure_details") else []
            lines.append(f"=== Blocking Failures ({len(blocking)}) ===")
            if blocking:
                for cat_name, path, reason in blocking:
                    lines.append(f"[{cat_name}] {path} — {reason}" if path is not None else f"[{cat_name}] {reason}")
            else:
                lines.append("(none)")
            lines.append("")

            warnings = snapshot.decode_warning_details(max_items=0) if hasattr(snapshot, "decode_warning_details") else []
            lines.append(f"=== Corrupt Files Skipped — Decode Warnings ({len(warnings)}) ===")
            if warnings:
                for cat_name, path, reason in warnings:
                    lines.append(f"[{cat_name}] {path} — {reason}" if path is not None else f"[{cat_name}] {reason}")
            else:
                lines.append("(none)")
            lines.append("")

            lines.append(f"=== Excluded Unsafe Paths ({len(excluded_rows)}) ===")
            if excluded_rows:
                for cat_name, ex_path in excluded_rows:
                    lines.append(f"[{cat_name}] {ex_path}")
            else:
                lines.append("(none)")

        text.insert("1.0", "\n".join(lines))
        text.configure(state="disabled")

        self.bind("<Escape>", lambda _: self.destroy())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _on_refresh(self):
        app = self._app
        self.destroy()
        if app is not None and not getattr(app, "_destroyed", False):
            refresh_dialogue(app)

    def destroy(self):
        if self._destroyed:
            return
        self._destroyed = True
        parent = self._parent
        previous = self._previous_grab
        self._app = None
        self._parent = None
        self._previous_grab = None
        super().destroy()
        try:
            if previous is not None and previous.winfo_exists():
                cur = parent.grab_current() if parent is not None and parent.winfo_exists() else None
                if cur is None:
                    previous.grab_set()
        except (tk.TclError, AttributeError):
            pass


def open_scan_report(app, parent=None):
    """Open the unbounded XUAT Scan Report dialog, safely preserving any prior modal grab."""
    owner = parent or app
    previous = None
    try:
        previous = owner.grab_current() if owner is not None and hasattr(owner, "grab_current") else None
    except (tk.TclError, AttributeError):
        previous = None
    return ScanReportDialog(owner, app, previous_grab=previous)


def build_header(app, frame, header):
    bg, fg = _pill_colors(app)
    pill = tk.Label(header, bg=bg, fg=fg, anchor="w", padx=4, pady=2, width=1, font=("Segoe UI", 8, "bold"))
    pill.pack(side="left", padx=(4, 0), fill="x", expand=True)
    pill.bind("<Button-1>", lambda _: refresh_dialogue(app, inspect=True))
    actions = tk.Frame(frame, bg=app.theme["bg_panel"])
    actions.pack(fill="x", padx=6, pady=(2, 5))
    warn_banner = tk.Label(
        frame,
        text="",
        bg=_pill_colors(app, ARCHIVE)[0],
        fg=_pill_colors(app, ARCHIVE)[1],
        anchor="w",
        justify="left",
        padx=6,
        pady=2,
        cursor="hand2",
        font=("Segoe UI", 8, "bold"),
    )
    warn_banner.bind("<Button-1>", lambda _: open_scan_report(app))
    create_tooltip(warn_banner, "Click to inspect XUAT Scan Report.", delay_ms=350)
    controls = {"pill": pill, "warn_banner": warn_banner}
    for col, (key, label, callback) in enumerate((
        ("btn_open", "Open File", lambda: _open_file(app)),
        ("btn_config", "Config", lambda: app._open_options_dialog(category="mtl")),
        ("btn_refresh", "Refresh", lambda: refresh_dialogue(app)),
    )):
        actions.columnconfigure(col, weight=1, uniform="action")
        button = ttk.Button(actions, text=label, width=0, style="Small.TButton", command=callback)
        button.grid(row=0, column=col, sticky="ew", padx=1)
        controls[key] = button
    for widget in (pill, controls["btn_open"]):
        create_tooltip(widget, "No matching translation", delay_ms=350)
    return controls


class Review(tk.Toplevel):
    """Bound both dimensions. One box per page and at most eight source rows."""
    PAGE = 8

    def __init__(self, parent, items):
        super().__init__(parent)
        self.transient(parent)
        colors = _style_window(self, getattr(parent, "app", parent))
        self.title("Review XUAT translations")
        self.geometry("780x520")
        self.minsize(620, 450)
        self.items = items
        self.read_only = any(match.problem for _, match in items)
        owner = getattr(parent, "app", parent)
        snapshot = getattr(owner, "xuat_entries", None)
        self.diagnostic_lines = (
            snapshot.diagnostic_lines(max_items=8)
            if snapshot is not None and hasattr(snapshot, "diagnostic_lines")
            else []
        )
        self.choices = ConflictChoices()
        self.accepted = False
        self.pos = self.start = 0
        self.header = ttk.Label(self, font=("Segoe UI", 11, "bold"), padding=(14, 12, 14, 5))
        self.header.pack(anchor="w")
        self.key = ttk.Label(self, padding=(14, 0, 14, 8))
        self.key.pack(anchor="w")
        nav = ttk.Frame(self, padding=12)
        nav.pack(side="bottom", fill="x")
        for name, delta in (("Previous box", -1), ("Next box", 1)):
            ttk.Button(nav, text=name, command=lambda d=delta: self.move(d)).pack(side="left", padx=2)
        if self.read_only:
            ttk.Button(nav, text="Close", command=self.destroy).pack(side="right")
        else:
            ttk.Button(nav, text="Done", command=self.finish).pack(side="right", padx=3)
            ttk.Button(nav, text="Cancel", command=self.destroy).pack(side="right")
            n_warn = _snapshot_warn_count(snapshot)
            if n_warn > 0:
                ttk.Button(
                    nav,
                    text=f"Scan Report (⚠ {n_warn})",
                    command=lambda: open_scan_report(owner, parent=self),
                ).pack(side="left", padx=(10, 0))
        tools = ttk.Frame(self, padding=(14, 6))
        tools.pack(side="bottom", fill="x")
        self.one = ttk.Button(tools, text="Choose for this box", command=lambda: self.pick(False))
        self.one.pack(side="left")
        self.group = ttk.Button(tools, text="Choose for identical matches", command=lambda: self.pick(True))
        self.group.pack(side="left", padx=5)
        for label, delta in (("Next rows", 1), ("Prev rows", -1)):
            ttk.Button(tools, text=label, command=lambda d=delta: self.move(0, d)).pack(side="right")
        self.detail = tk.Text(self, height=5, wrap="word", padx=8, pady=6, relief="flat",
                              **colors, font=("Segoe UI", 9))
        self.detail.pack(side="bottom", fill="x", padx=14)
        self.grid_rows = ttk.Treeview(self, columns=("value", "category", "location"),
                                      show="headings", selectmode="browse", height=self.PAGE)
        for key, title, width in (("value", "Translation", 295), ("category", "Source", 175),
                                  ("location", "File and line", 202)):
            self.grid_rows.heading(key, text=title, anchor="w")
            self.grid_rows.column(key, width=width, minwidth=95)
        self.grid_rows.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        self.grid_rows.bind("<<TreeviewSelect>>", self.preview)
        self.bind("<Escape>", lambda _: self.destroy())
        self.move(0)
        self.grab_set()

    def move(self, boxes, pages=0):
        self.pos = min(max(0, self.pos + boxes), len(self.items) - 1)
        number, self.match = self.items[self.pos]
        rows = self.match.rows
        max_start = max(0, (len(rows) - 1) // self.PAGE * self.PAGE)
        self.start = 0 if boxes else min(max(0, self.start + pages * self.PAGE), max_start)
        chosen = self.choices.selected(self.match)
        rows_label = (
            f"Rows {self.start+1}–{min(len(rows), self.start+self.PAGE)} of {len(rows)}"
            if rows
            else "Rows 0 of 0"
        )
        self.header.configure(text=f"Box {number}    ·    {self.pos+1} of {len(self.items)}    ·    "
                              f"{rows_label}"
                              + ("    ✓ Chosen" if chosen else "    ·    Unresolved"))
        if self.match.problem:
            self.header.configure(text=f"Read only · {self.match.problem} · Box {number}", wraplength=710)
        self.key.configure(text=("Registered JP" if self.match.registered else "Current text *") +
                           "   " + self.match.key.replace("\n", " ")[:80])
        self.grid_rows.delete(*self.grid_rows.get_children())
        for i, row in enumerate(rows[self.start:self.start+self.PAGE], self.start):
            label = ("✓ " if chosen == row else "") + row.value.replace("\n", " ")
            self.grid_rows.insert("", "end", iid=str(i), values=(label, row.category, row.provenance))
        self.preview()

    def preview(self, _event=None):
        selected = self.grid_rows.selection()
        can_choose = selected and not self.read_only
        self.one.configure(state="normal" if can_choose else "disabled")
        self.group.configure(state="normal" if can_choose and self.match.registered and len(self.items)>1
                             else "disabled")
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        if selected:
            row = self.match.rows[int(selected[0])]
            detail_text = _describe(row) + "\n" + row.value
            if self.read_only and self.diagnostic_lines:
                detail_text += f"\n\n[Read-only — {self.diagnostic_lines[0]}]"
            self.detail.insert("1.0", detail_text)
        elif self.read_only:
            diag_block = ("\n\nFailing source(s):\n" + "\n".join(self.diagnostic_lines)) if self.diagnostic_lines else ""
            self.detail.insert("1.0", "Incomplete scan. Inspect available sources only. "
                               "Fix or disable the failed source, then refresh before applying." + diag_block)
        else:
            self.detail.insert("1.0", "Select a source to see its full path and translation. "
                               "Done skips unresolved boxes. Individual choices override group choices.")
        self.detail.configure(state="disabled")

    def pick(self, group):
        selected = self.grid_rows.selection()
        if selected and not self.read_only:
            self.choices.choose(self.match, self.match.rows[int(selected[0])], group)
            self.move(0)

    def finish(self):
        self.accepted = True
        self.destroy()


def review_matches(parent, items, *, inspect=False):
    """One review per request. Restore the invoking dialog's modal grab."""
    conflicts = [(n, m) for n, m in items if m.conflict or (inspect and (m.rows or m.problem))]
    if not conflicts:
        return ConflictChoices()
    previous = parent.grab_current()
    review = Review(parent, conflicts)
    try:
        parent.wait_window(review)
    except tk.TclError:
        return None
    finally:
        try:
            if previous is not None and previous.winfo_exists() and not parent.grab_current():
                previous.grab_set()
        except tk.TclError:
            # A nested event loop can destroy the dialog, its owner or Tcl itself.
            pass
    return review.choices if review.accepted else None


def _set_external_cards_status(
    app,
    engines,
    text: str,
    tooltip: str = "",
    *,
    preserve_ready: bool = False,
    show_error_bar: bool = False,
    error_detail: str = "",
) -> None:
    cards = vars(app).get("_mtl_drawer_cards") if hasattr(app, "__dict__") else None
    if not isinstance(cards, dict):
        return
    for eng in engines:
        if eng == ENGINE:
            continue
        card = cards.get(eng)
        if not isinstance(card, dict):
            continue
        lbl = card.get("lbl_status")
        if preserve_ready and lbl is not None and lbl.winfo_exists():
            try:
                cur = lbl.cget("text")
            except Exception:
                cur = ""
            if cur in ("Cached", "✓ Ready", "✓ Ready (Direct)"):
                continue
        set_card_status(
            card,
            text,
            tooltip or text,
            show_error_bar=show_error_bar,
            error_detail=error_detail,
        )


def refresh_engines(app, engines, bypass_cache):
    active = app._get_mtl_drawer_active_box()
    if not active or not engines:
        return
    if not app.mtl_config.use_xuat_cache:
        for eng in engines:
            app._dispatch_mtl_drawer_engine(eng, bypass_cache=bypass_cache)
        return

    def ready(status, message, decisions):
        if getattr(app, "_destroyed", False) or app._get_mtl_drawer_active_box() != active:
            return
        if status != "success":
            app.show_toast(message)
            if status == "cancelled":
                card_text = "Cancelled"
                card_tip = f"{message}\nClick ↻ on this card to translate directly."
                show_err = False
            elif status == "superseded":
                card_text = "Refresh required"
                card_tip = f"{message}\nClick ↻ on this card to translate directly."
                show_err = False
            elif not usable(app) and (vars(app).get("xuat_entries") if hasattr(app, "__dict__") else getattr(app, "xuat_entries", None)) is not None:
                card_text = "Blocked (XUAT)"
                card_tip = f"{message}\nClick ↻ on this card to translate directly, or fix/disable the failing XUAT source."
                show_err = True
            else:
                card_text = "XUAT error"
                card_tip = f"{message}\nClick ↻ on this card to translate directly."
                show_err = True
            _set_external_cards_status(app, engines, card_text, card_tip, show_error_bar=show_err, error_detail=message if show_err else "")
            return
        if decisions[active[0]][0].rows:
            app.show_toast("XUAT matched. Review the source in the XUAT Cache card.")
            _set_external_cards_status(
                app,
                engines,
                "Skipped (XUAT hit)",
                "XUAT matched. Review the XUAT Cache card or click ↻ on this card to translate directly.",
                preserve_ready=True,
            )
            return
        for eng in engines:
            if eng != ENGINE:
                app._dispatch_mtl_drawer_engine(eng, bypass_cache=bypass_cache)

    refresh(app, [active], on_terminal=ready)


def refresh_dialogue(app, inspect=False):
    active = app._get_mtl_drawer_active_box()
    refresh(app, [active] if active else [], inspect=inspect)


def refresh(app, targets, *, batch=None, inspect=False, parent=None, on_terminal=None):
    """One generation, one terminal notification. Legacy dialogs own their own results."""
    doc, path = app.current_doc, app.current_file_path
    pending = [(i, _uid(box), box.clean_text) for i, box in targets]
    finished = False
    generation = None

    def finish(status, message, decisions=None):
        nonlocal finished
        if finished:
            return
        finished = True
        if on_terminal:
            on_terminal(status, message, decisions or {})
        elif status != "success" and not getattr(app, "_destroyed", False):
            app.show_toast(message)

    def superseded():
        finish("superseded", "XUAT request superseded. Refresh to retry.")

    def resolve(error):
        if finished:
            return
        if generation is not None and generation != app._xuat_index_seq:
            superseded()
            return
        if error:
            finish("cancelled" if error == "Refresh cancelled" else "failed", f"XUAT: {error}")
            return
        seq = app._xuat_index_seq
        snapshot = app.xuat_entries

        def current():
            return (not finished and not getattr(app, "_destroyed", False)
                    and (parent is None or parent.winfo_exists())
                    and doc is app.current_doc and path == app.current_file_path
                    and seq == app._xuat_index_seq and snapshot is app.xuat_entries
                    and (batch is None or batch == app._mtl_all_batch_gen)
                    and all(doc and 0 <= i < len(doc.boxes) and uid is not None
                            and uid == _uid(doc.boxes[i]) and text == doc.boxes[i].clean_text
                            for i, uid, text in pending))

        if not current():
            superseded()
            return
        if snapshot is None:
            finish("failed", "XUAT discovery did not return a snapshot.")
            return
        items = [(i + 1, lookup(app, doc.boxes[i])) for i, _, _ in pending]
        if not usable(app):
            if snapshot.problem and (inspect or parent is not None):
                review_matches(parent or app, items, inspect=True)
            if not current():
                superseded()
                return
            first_diag = snapshot.first_failure_summary() if hasattr(snapshot, "first_failure_summary") else ""
            if snapshot.problem:
                detail = f"{snapshot.problem} — {first_diag}" if first_diag else snapshot.problem
            else:
                detail = "settings changed"
            finish("failed", f"XUAT incomplete: {detail}. Refresh to retry.")
            return
        if inspect:
            has_any_rows_or_problem = any(m.rows or m.problem for _, m in items)
            if not has_any_rows_or_problem and _snapshot_warn_count(snapshot) > 0:
                open_scan_report(app, parent=parent or app)
                choices = ConflictChoices()
            else:
                choices = review_matches(parent or app, items, inspect=True)
        else:
            choices = review_matches(parent or app, items)
        if (not current() or not usable(app)
                or any(lookup(app, doc.boxes[n-1]) != match for n, match in items)):
            superseded()
            return
        if choices is None:
            finish("cancelled", "XUAT review cancelled.")
            return

        decisions = {n-1: (match, choices.selected(match)) for n, match in items}
        if parent is None:
            _publish_choices(app, decisions, batch)
        finish("success", "", decisions)

    def ready(_index, error):
        try:
            resolve(error)
        except Exception as exc:
            if finished:
                raise
            finish("failed", f"XUAT refresh failed: {exc}")

    try:
        generation = app._refresh_xuat_index_async(on_ready=ready, on_superseded=superseded)
    except Exception as exc:
        if finished:
            raise
        finish("failed", f"XUAT discovery failed: {exc}")


def _publish_choices(app, decisions, batch):
    for match, row in decisions.values():
        ctx = app._mtl_all_ctx_key(match.uid, ENGINE)
        app._xuat_choices.pop(ctx, None)
        app._mtl_all_results.pop(ctx, None)
        app._mtl_all_errors.pop(ctx, None)
        if row:
            app._xuat_choices[ctx] = (app._xuat_revision, batch, match, row)
            app._mtl_all_results[ctx] = row.value
        app._mtl_all_statuses[ctx] = "ready" if row else "error" if match.conflict else "empty"
        if match.conflict and not row:
            app._mtl_all_errors[ctx] = "Unresolved XUAT conflict"
    sync_card(app)
    if app._mtl_drawer_mode == "all_script" and app.var_mtl_all_engine.get() == ENGINE:
        app._refresh_mtl_all_script_view(preserve_scroll=True)
