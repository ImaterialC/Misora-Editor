"""Translation assistant, shared provider settings and cache source review."""

from __future__ import annotations

import hashlib
import os
import queue
import sys
import threading
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import messagebox, ttk
from ui.legacy_seam import legacy_host as host
from typing import TYPE_CHECKING, Any, Callable, Dict, Optional, Tuple, Union

from assets.icon import apply_window_icon
from core.mtl_engine import (
    MTLConfig,
    MTLEngine,
    MTL_ENGINES,
    _call_with_supported_kwargs,
    translate_async as _core_translate_async,
)
from core.mtl_plugins import OFFLINE_ENGINES
from core.mtl_plugins.atlas_supervisor import RequestCancelledError
from core.undo_journal import BoxEditDelta
from core.xuat_index import CacheMatch, XuatEntry
from ui import xuat_cache
from ui.dialogs.common import safe_grab_release
from ui.theme_utils import best_contrast_fg

from ui.legacy_seam import resolve_legacy_callable, resolve_legacy_symbol

if TYPE_CHECKING:
    from misora import MisoraApp


def _resolve_legacy_callable(name: str, fallback: Callable[..., Any]) -> Callable[..., Any]:
    """Resolve the legacy misora-level function at runtime without importing misora."""
    return resolve_legacy_callable(name, fallback)


def _fallback_get_box_uid(box: Any) -> Optional[int]:
    """Mirror the legacy helper for standalone imports without the misora facade."""
    if box is None:
        return None
    uid = getattr(box, "uid", None)
    if uid is not None and uid != 0:
        return uid
    if hasattr(box, "segs") and box.segs and getattr(box.segs[0], "record", None):
        return getattr(box.segs[0].record, "uid", None)
    return uid


def _fallback_hash_mtl_source(text: str) -> str:
    """Mirror the legacy canonical SHA-256 source identity helper."""
    return hashlib.sha256((text or "").strip().encode("utf-8")).hexdigest()


def _fallback_put_queue_cancellable(
    q: queue.Queue,
    item: Any,
    cancel_event: Optional[threading.Event] = None,
    legacy_flag_getter: Optional[Callable[[], bool]] = None,
) -> bool:
    """Mirror the legacy cancellable bounded-queue put helper."""
    while True:
        cancelled = (cancel_event is not None and cancel_event.is_set()) or (
            legacy_flag_getter is not None and legacy_flag_getter()
        )
        try:
            q.put(item, timeout=0.05)
            return True
        except queue.Full:
            cancelled = (cancel_event is not None and cancel_event.is_set()) or (
                legacy_flag_getter is not None and legacy_flag_getter()
            )
            if cancelled:
                return False


def _safe_inst_get(obj: Any, attr: str, default: Any = None) -> Any:
    """Read an optional instance attribute without triggering tkinter.Tk.__getattr__ recursion on __new__ stubs."""
    if obj is None:
        return default
    if hasattr(obj, "__dict__"):
        return vars(obj).get(attr, default)
    return getattr(obj, attr, default)


def _resolve_translate_async() -> Callable[..., Any]:
    return _resolve_legacy_callable("translate_async", _core_translate_async)


def _resolve_get_box_uid() -> Callable[..., Any]:
    return _resolve_legacy_callable("_get_box_uid", _fallback_get_box_uid)


def _resolve_hash_mtl_source() -> Callable[..., Any]:
    return _resolve_legacy_callable("_hash_mtl_source", _fallback_hash_mtl_source)


def _resolve_put_queue_cancellable() -> Callable[..., Any]:
    return _resolve_legacy_callable("_put_queue_cancellable", _fallback_put_queue_cancellable)


def _fallback_norm_meta_path_key(fp: Optional[Union[str, Path]]) -> str:
    """Mirror MisoraApp._norm_meta_path_key for standalone imports."""
    if not fp:
        return ""
    try:
        return os.path.normcase(os.path.normpath(str(Path(fp).resolve())))
    except Exception:
        return os.path.normcase(os.path.abspath(str(fp)))


def _resolve_mtl_engine() -> Callable[..., Any]:
    return _resolve_legacy_callable("MTLEngine", MTLEngine)


def _resolve_norm_meta_path_key(app: Any, fp: Optional[Union[str, Path]]) -> str:
    """Resolve _norm_meta_path_key via app, loaded misora.MisoraApp, or standalone fallback."""
    app_fn = getattr(app, "_norm_meta_path_key", None)
    if callable(app_fn):
        resolved = app_fn(fp)
        if isinstance(resolved, str):
            return resolved
    misora_cls = resolve_legacy_symbol("MisoraApp", None)
    cls_fn = getattr(misora_cls, "_norm_meta_path_key", None) if misora_cls is not None else None
    if callable(cls_fn):
        resolved = cls_fn(fp)
        if isinstance(resolved, str):
            return resolved
    return _fallback_norm_meta_path_key(fp)


def _diff_affected_engines(prev_cfg: MTLConfig, new_cfg: MTLConfig) -> set[str]:
    """Identify external engines whose configuration, consent, or language target changed."""
    changed: set[str] = set()
    lang_changed = (
        getattr(prev_cfg, "src_lang", "") != getattr(new_cfg, "src_lang", "")
        or getattr(prev_cfg, "tgt_lang", "") != getattr(new_cfg, "tgt_lang", "")
        or getattr(prev_cfg, "protect_tags", True) != getattr(new_cfg, "protect_tags", True)
    )
    if lang_changed:
        return {e for e in MTL_ENGINES if e != xuat_cache.ENGINE}

    if (
        getattr(prev_cfg, "deepl_api_key", "") != getattr(new_cfg, "deepl_api_key", "")
        or getattr(prev_cfg, "deepl_use_pro", False) != getattr(new_cfg, "deepl_use_pro", False)
    ):
        changed.add("DeepL")

    if (
        getattr(prev_cfg, "local_mtl_url", "") != getattr(new_cfg, "local_mtl_url", "")
        or getattr(prev_cfg, "local_mtl_trusted", False) != getattr(new_cfg, "local_mtl_trusted", False)
        or getattr(prev_cfg, "local_mtl_trusted_url", "") != getattr(new_cfg, "local_mtl_trusted_url", "")
    ):
        changed.add("Local / Sugoi")

    if (
        getattr(prev_cfg, "custom_offline_http_url", "") != getattr(new_cfg, "custom_offline_http_url", "")
        or getattr(prev_cfg, "custom_offline_http_token", "") != getattr(new_cfg, "custom_offline_http_token", "")
        or getattr(prev_cfg, "custom_offline_http_trusted", False) != getattr(new_cfg, "custom_offline_http_trusted", False)
        or getattr(prev_cfg, "custom_offline_http_trusted_url", "") != getattr(new_cfg, "custom_offline_http_trusted_url", "")
    ):
        changed.add("Custom Offline HTTP")

    if any(getattr(prev_cfg, field, None) != getattr(new_cfg, field, None)
           for field in ("custom_cli_exe", "custom_cli_args", "custom_cli_protocol",
                         "custom_cli_trusted", "custom_cli_trusted_identity")):
        changed.add("Custom Offline CLI")

    if (
        getattr(prev_cfg, "atlas_python32_path", "") != getattr(new_cfg, "atlas_python32_path", "")
        or getattr(prev_cfg, "atlas_dll_dir", "") != getattr(new_cfg, "atlas_dll_dir", "")
        or getattr(prev_cfg, "atlas_trusted", False) != getattr(new_cfg, "atlas_trusted", False)
        or getattr(prev_cfg, "atlas_trusted_identity", "") != getattr(new_cfg, "atlas_trusted_identity", "")
    ):
        changed.add("ATLAS V14 (32-bit Bridge)")

    if (
        getattr(prev_cfg, "llm_base_url", "") != getattr(new_cfg, "llm_base_url", "")
        or getattr(prev_cfg, "llm_api_key", "") != getattr(new_cfg, "llm_api_key", "")
        or getattr(prev_cfg, "llm_model", "") != getattr(new_cfg, "llm_model", "")
        or getattr(prev_cfg, "llm_system_prompt", "") != getattr(new_cfg, "llm_system_prompt", "")
    ):
        changed.add("LLM / OpenAI")

    return changed


def _sync_drawer_cards_readiness(app: Any, engines: set[str]) -> None:
    """Update open MTL drawer card readiness indicators without wiping scratchpads/undo."""
    cards = _safe_inst_get(app, "_mtl_drawer_cards", None)
    if not isinstance(cards, dict) or not engines:
        return
    runtime = _safe_inst_get(app, "_mtl_plugin_runtime", None)
    cfg = _safe_inst_get(app, "mtl_config", None)
    for eng in engines:
        if eng == xuat_cache.ENGINE:
            continue
        card = cards.get(eng)
        if not isinstance(card, dict):
            continue
        scratch = card.get("scratchpad")
        has_text = False
        if scratch is not None:
            try:
                has_text = bool((not hasattr(scratch, "winfo_exists") or scratch.winfo_exists()) and scratch.get("1.0", "end-1c"))
            except Exception:
                has_text = False
        if eng in OFFLINE_ENGINES and runtime is not None and cfg is not None:
            try:
                runtime.require_consent(eng, cfg)
            except Exception as exc:
                detail = str(exc)
                low = detail.lower()
                short = "Not configured" if ("not configured" in low or "not set" in low) else "Consent required"
                xuat_cache.set_card_status(card, short, detail, show_error_bar=True, error_detail=detail)
                continue
        if not has_text and not card.get("stale", False):
            xuat_cache.set_card_status(card, "Ready", "Ready", show_error_bar=False)


def commit_mtl_config_transaction(
    app: Any,
    prev_cfg: MTLConfig,
    draft: MTLConfig,
    *,
    on_persisted: Optional[Callable[[], None]] = None,
) -> Tuple[bool, set[str]]:
    """Shared transactional commit for MTL settings across MTLSettingsDialog and OptionsSettingsModal."""
    if app is None:
        return False, set()

    save_fn = getattr(app, "_save_user_prefs", None)
    if not callable(save_fn):
        return False, set()

    import inspect
    supports_override = False
    try:
        sig = inspect.signature(save_fn)
        supports_override = "mtl_config_override" in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        )
    except (TypeError, ValueError):
        supports_override = False

    try:
        if supports_override:
            ok = save_fn(mtl_config_override=draft)
        else:
            app.mtl_config = draft
            ok = save_fn()
            if ok is False:
                app.mtl_config = prev_cfg
    except Exception:
        app.mtl_config = prev_cfg
        return False, set()

    if ok is False:
        app.mtl_config = prev_cfg
        return False, set()

    app.mtl_config = draft

    if callable(on_persisted):
        on_persisted()

    runtime = _safe_inst_get(app, "_mtl_plugin_runtime", None)
    if runtime is not None:
        runtime.sync_from_config(draft)

    changed_engines = _diff_affected_engines(prev_cfg, draft)
    if (
        changed_engines
        or prev_cfg.active_engine != draft.active_engine
        or prev_cfg.use_xuat_cache != draft.use_xuat_cache
    ):
        app._mtl_provider_rev = int(_safe_inst_get(app, "_mtl_provider_rev", 0) or 0) + 1

    cur_seq = _safe_inst_get(app, "_mtl_request_seq", None)
    if (not prev_cfg.use_xuat_cache and draft.use_xuat_cache) or (
        prev_cfg.active_engine != draft.active_engine or prev_cfg.active_engine in changed_engines
    ):
        if isinstance(cur_seq, int) and not isinstance(cur_seq, bool):
            app._mtl_request_seq = cur_seq + 1
            app._mtl_min_request_seq = app._mtl_request_seq
        box_ev = _safe_inst_get(app, "_mtl_box_cancel_event", None)
        if box_ev is not None:
            try:
                box_ev.set()
            except Exception:
                pass

    drawer_min = _safe_inst_get(app, "_mtl_drawer_min_seq", None)
    drawer_req_seq = _safe_inst_get(app, "_mtl_drawer_req_seq", 0)
    drawer_evs = _safe_inst_get(app, "_mtl_drawer_cancel_events", None)
    if isinstance(drawer_min, dict):
        for eng in changed_engines:
            drawer_min[eng] = int(drawer_req_seq) + 1
    if isinstance(drawer_evs, dict):
        for eng in changed_engines:
            ev = drawer_evs.pop(eng, None)
            if ev is not None:
                try:
                    ev.set()
                except Exception:
                    pass

    if not prev_cfg.use_xuat_cache and draft.use_xuat_cache:
        xuat_cache.invalidate_external(app)
    elif changed_engines:
        xuat_cache.invalidate_engines(app, changed_engines)

    all_eng_var = _safe_inst_get(app, "var_mtl_all_engine", None)
    all_eng = all_eng_var.get() if all_eng_var is not None else None
    cancel_batch_fn = getattr(app, "_cancel_mtl_all_batch", None)
    if (prev_cfg.active_engine != draft.active_engine or all_eng in changed_engines) and callable(cancel_batch_fn):
        cancel_batch_fn()

    if draft.use_xuat_cache and _safe_inst_get(app, "xuat_index", None) is None:
        refresh_xuat_fn = getattr(app, "_refresh_xuat_index_async", None)
        if callable(refresh_xuat_fn):
            refresh_xuat_fn()

    _sync_drawer_cards_readiness(app, changed_engines)

    toast_fn = getattr(app, "show_toast", None)
    if callable(toast_fn):
        toast_fn(f"✓ Saved MTL preferences ({draft.active_engine})")

    return True, changed_engines


@dataclass(frozen=True)
class _DialogSource:
    """A reviewed cache decision. A miss can fall through only to an explicit online engine."""
    doc_id: int
    path: str
    sequence: int
    revision: int
    match: CacheMatch
    row: Optional[XuatEntry]

    def current(self, app, box):
        cache = app.xuat_entries
        return (id(app.current_doc) == self.doc_id and str(app.current_file_path or "") == self.path
                and not app._xuat_loading and self.sequence == app._xuat_index_seq
                and self.revision == app._xuat_revision
                and cache is not None and xuat_cache.usable(app)
                and self.match == xuat_cache.lookup(app, box))

    @property
    def cue(self):
        return "" if self.match.registered else " · using current text"


def _prepare_sources(dialog, indices, *, enabled, proceed):
    """Finish discovery and Review on Tk before starting providers or an undo batch."""
    app = dialog.app
    buttons = [vars(dialog)[name] for name in ("btn_start", "btn_translate", "btn_fetch")
               if name in vars(dialog)]
    if not enabled:
        dialog._refresh_owner = None
        for button in buttons:
            button.config(state="normal")
        proceed({})
        return
    owner = dialog._refresh_owner = object()
    for button in buttons:
        button.config(state="disabled")
    for _, use in vars(dialog).get("_comp_widgets", {}).values():
        if use.winfo_exists():
            use.config(state="disabled")
    dialog.lbl_status.config(text="Checking XUAT sources…")
    targets = [(i, app.current_doc.boxes[i]) for i in indices]

    def complete(status, message, decisions):
        if owner is not dialog._refresh_owner or getattr(app, "_destroyed", False):
            return
        dialog._refresh_owner = None
        try:
            if not dialog.winfo_exists():
                return
            for button in buttons:
                button.config(state="normal")
        except tk.TclError:
            return
        if status != "success":
            dialog.lbl_status.config(text=message)
            for lbl_val, btn_use in vars(dialog).get("_comp_widgets", {}).values():
                try:
                    if btn_use.winfo_exists():
                        btn_use.config(state="disabled")
                    if lbl_val.winfo_exists() and lbl_val.cget("text") == "Fetching...":
                        lbl_val.config(
                            text=(
                                "Cancelled — refresh required"
                                if status in ("cancelled", "superseded")
                                else "Refresh required"
                            ),
                            fg=app.theme.get("accent_yellow", "#f57c00"),
                        )
                except tk.TclError:
                    pass
            return
        stamp = (id(app.current_doc), str(app.current_file_path or ""), app._xuat_index_seq, app._xuat_revision)
        sources = {i: _DialogSource(*stamp, match, row) for i, (match, row) in decisions.items()}
        if len(sources) != len(indices):
            dialog.lbl_status.config(text="XUAT source changed. Try again.")
            return
        proceed(sources)

    xuat_cache.refresh(app, targets, parent=dialog, on_terminal=complete)


class TranslatorAssistantDialog(tk.Toplevel):
    """
    Dedicated floating Translation Assistant workspace.
    Displays original Japanese, active engine output, comparison cards, and 1-click apply.
    """
    def __init__(self, parent: "MisoraApp"):
        super().__init__(parent)
        self.app = parent
        self.title("Misora - Translator Assistant")
        self.geometry("620x580")
        self.minsize(540, 480)
        self.transient(parent)

        t = self.app.theme
        self.configure(bg=t["bg_panel"])
        apply_window_icon(self)

        fg_panel = best_contrast_fg(t["bg_panel"])
        fg_editor = best_contrast_fg(t["bg_editor"])

        self.worker_queue: queue.Queue = queue.Queue()
        self._req_seq: int = 0
        self._comp_seq: Optional[int] = None
        self._preview_source = None
        self._preview_provider_rev: Optional[int] = None
        self._req_cancel_event: Optional[threading.Event] = None
        self._req_revs: Dict[int, int] = {}
        self._poll_job: Optional[str] = None
        self._comp_widgets: Dict[str, Tuple[tk.Label, ttk.Button]] = {}

        # Top Bar: Box navigation and engine selector
        top_bar = tk.Frame(self, bg=t["bg_panel"], padx=14, pady=8)
        top_bar.pack(fill="x")

        self.lbl_box_info = tk.Label(
            top_bar,
            text="Box 0 / 0",
            font=("Segoe UI", 10, "bold"),
            bg=t["bg_panel"],
            fg=t["misora_pink"],
        )
        self.lbl_box_info.pack(side="left")

        ttk.Button(top_bar, text="< Prev", style="Nav.TButton", command=self._on_prev).pack(side="left", padx=(10, 2))
        ttk.Button(top_bar, text="Next >", style="Nav.TButton", command=self._on_next).pack(side="left", padx=2)

        self.lbl_speaker = tk.Label(
            top_bar,
            text="Speaker: -",
            font=("Segoe UI", 9),
            bg=t["bg_panel"],
            fg=t["fg_muted"],
        )
        self.lbl_speaker.pack(side="left", padx=(10, 0))

        # Pin on Top & Engine selector on right (#6)
        self._is_pinned_top = False
        self.btn_pin = ttk.Button(
            top_bar,
            text="📌",
            style="Small.TButton",
            width=3,
            command=self._toggle_pin_top,
        )
        self.btn_pin.pack(side="right", padx=(4, 0))

        # Engine selector on right
        self.var_engine = tk.StringVar(master=self, value=self.app.mtl_config.active_engine)
        cb = ttk.Combobox(top_bar, textvariable=self.var_engine, values=MTL_ENGINES, state="readonly", exportselection=False, width=24)
        cb.pack(side="right", padx=(4, 0))
        cb.bind("<<ComboboxSelected>>", self._on_engine_change)
        ttk.Button(top_bar, text="Set default", style="Small.TButton",
                   command=self._commit_engine).pack(side="right", padx=2)

        self.btn_fetch = ttk.Button(top_bar, text="Fetch All", style="Small.TButton", command=self._on_fetch_all)
        self.btn_fetch.pack(side="right", padx=2)
        self.btn_translate = ttk.Button(top_bar, text="Translate (F8)", style="Pink.TButton", command=self._on_translate)
        self.btn_translate.pack(side="right", padx=2)

        # Original Japanese Box
        orig_frame = tk.LabelFrame(self, text="Original Dialogue (Japanese)", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=fg_panel, padx=10, pady=6)
        orig_frame.pack(fill="x", padx=14, pady=(4, 6))

        self.txt_orig = tk.Text(
            orig_frame,
            wrap="word",
            height=4,
            font=("Segoe UI", 10),
            bg=t["bg_editor"],
            fg=fg_editor,
            bd=1,
            relief="solid",
            padx=6,
            pady=6,
        )
        self.txt_orig.pack(fill="x")

        # Translated Dialogue Box
        trans_frame = tk.LabelFrame(self, text="Translated Dialogue (Editable)", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["misora_pink"], padx=10, pady=6)
        trans_frame.pack(fill="both", expand=True, padx=14, pady=4)

        self.txt_trans = tk.Text(
            trans_frame,
            wrap="word",
            font=("Segoe UI", 10),
            bg=t["bg_editor"],
            fg=fg_editor,
            insertbackground=t["misora_pink"],
            bd=1,
            relief="solid",
            padx=6,
            pady=6,
        )
        self.txt_trans.pack(fill="both", expand=True)

        # Multi-engine comparison frame (collapsible)
        self.comp_frame = tk.LabelFrame(self, text="Engine Comparison", font=("Segoe UI", 8, "bold"), bg=t["bg_panel"], fg=t["fg_muted"], padx=8, pady=4)

        # Status / Feedback label
        self.lbl_status = tk.Label(self, text="Ready", font=("Segoe UI", 8), bg=t["bg_panel"], fg=t["fg_muted"], anchor="w", padx=14)
        self.lbl_status.pack(fill="x", pady=(2, 0))

        # Bottom Action Bar
        btn_bar = tk.Frame(self, bg=t["bg_panel"], padx=14, pady=10)
        btn_bar.pack(fill="x", side="bottom")

        ttk.Button(btn_bar, text="Close", style="TButton", command=self._on_close).pack(side="right", padx=4)
        ttk.Button(btn_bar, text="Copy Translation", style="Small.TButton", command=self._on_copy).pack(side="right", padx=4)
        ttk.Button(btn_bar, text="Apply & Next (Alt+S)", style="TButton", command=self._on_apply_and_next).pack(side="right", padx=4)
        ttk.Button(btn_bar, text="Apply to Box (Ctrl+Enter)", style="Pink.TButton", command=self._on_apply).pack(side="right", padx=4)

        ttk.Button(btn_bar, text="Configure Engines...", style="Small.TButton", command=self.app.on_open_mtl_settings).pack(side="left")

        # Key bindings
        self.bind("<Escape>", lambda _e=None: self._on_close())
        self.bind("<F8>", lambda e: self._on_translate())
        self.bind("<Control-Return>", lambda e: self._on_apply())
        self.bind("<Alt-Left>", lambda e: self._on_prev())
        self.bind("<Alt-Right>", lambda e: self._on_next())
        self.bind("<Alt-s>", lambda e: self._on_apply_and_next())
        self.bind("<Alt-S>", lambda e: self._on_apply_and_next())

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.refresh_box()

    def _toggle_pin_top(self):
        self._is_pinned_top = not getattr(self, "_is_pinned_top", False)
        self.wm_attributes("-topmost", self._is_pinned_top)
        self.btn_pin.configure(text="📌" if self._is_pinned_top else "📍")
        status = "pinned on top" if self._is_pinned_top else "unpinned"
        self.app.show_toast(f"Translator Assistant {status}")

    def _schedule_poll(self):
        if self._poll_job:
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None
        if self.winfo_exists():
            self._poll_job = self.after(50, self._poll_worker_queue)

    def _poll_worker_queue(self):
        self._poll_job = None
        if not self.winfo_exists():
            return

        try:
            while True:
                msg = self.worker_queue.get_nowait()
                kind = msg[0]
                meta = msg[1]
                if kind in ("fetch_all_result", "fetch_all_cancelled"):
                    eng = msg[2]
                    comp_widgets = vars(self).get("_comp_widgets", {})
                    if eng not in comp_widgets:
                        continue
                    lbl_val, btn_use = comp_widgets[eng]
                    if not lbl_val.winfo_exists() or not btn_use.winfo_exists():
                        continue
                    comp_seq = vars(self).get("_comp_seq")
                    meta_seq = meta[4] if isinstance(meta, tuple) and len(meta) > 4 else None
                    if comp_seq is not None and meta_seq != comp_seq:
                        continue
                    if kind == "fetch_all_cancelled":
                        reason = msg[3] or "Cancelled — refresh required"
                        lbl_val.config(text=reason, fg=self.app.theme.get("accent_yellow", "#f57c00"))
                        btn_use.config(state="disabled")
                        if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
                            self.lbl_status.config(text="Fetch All cancelled. Refresh to try again.")
                        continue
                    if not self._request_current(meta):
                        source = meta[6] if isinstance(meta, tuple) and len(meta) > 6 else None
                        stale_txt = (
                            "Refresh required (XUAT changed)"
                            if source is not None
                            else "Cancelled — refresh required"
                        )
                        lbl_val.config(text=stale_txt, fg=self.app.theme.get("accent_yellow", "#f57c00"))
                        btn_use.config(state="disabled")
                        continue
                    _, _, eng, ok, val = msg
                    source = meta[6]
                    cue = source.cue if source else ""
                    if ok:
                        origin = f"[{source.row.category}] " if source and source.row else ""
                        lbl_val.config(text=origin + val + cue, fg=best_contrast_fg(self.app.theme["bg_panel"]))
                        btn_use.config(state="normal", command=lambda r=val, m=meta: self._use_comp_text(r, m))
                    else:
                        lbl_val.config(text=f"Failed ({val}){cue}", fg=self.app.theme.get("accent_yellow", "#f57c00"))
                        btn_use.config(state="disabled")
                    continue
                if not self._request_current(meta):
                    continue
                source = meta[6]
                cue = source.cue if source else ""
                if kind == "translate_success":
                    self._use_comp_text(msg[2], meta)
                    origin = source.row.category if source and source.row else meta[5]
                    self.lbl_status.config(text=f"✓ Translated via {origin}{cue}")
                elif kind == "translate_error":
                    self.lbl_status.config(text=f"❌ Translation failed: {msg[2]}{cue}")
        except queue.Empty:
            pass

        if self.winfo_exists():
            self._schedule_poll()

    def _cancel_active_requests(self) -> None:
        ev = _safe_inst_get(self, "_req_cancel_event", None)
        if ev is not None:
            try:
                ev.set()
            except Exception:
                pass
            self._req_cancel_event = None

    def _on_close(self):
        self._cancel_active_requests()
        if _safe_inst_get(self, "_poll_job", None):
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None
        req_revs = _safe_inst_get(self, "_req_revs", None)
        if isinstance(req_revs, dict):
            req_revs.clear()
        self.app._translator_dialog = None
        safe_grab_release(self)
        if self.winfo_exists():
            self.destroy()

    def _request_current(self, meta):
        path, doc_id, uid, src_hash, seq, _, source = meta
        doc = self.app.current_doc
        i = self.app.current_box_idx
        if (not doc or id(doc) != doc_id or path != str(self.app.current_file_path or "")
                or seq != self._req_seq or not 0 <= i < len(doc.boxes)):
            return False
        req_revs = _safe_inst_get(self, "_req_revs", None)
        if isinstance(req_revs, dict) and seq in req_revs:
            if req_revs[seq] != _safe_inst_get(self.app, "_mtl_provider_rev", 0):
                self.lbl_status.config(text="Translation settings changed. Translate again.")
                return False
        box = doc.boxes[i]
        if source and not source.current(self.app, box):
            self.lbl_status.config(text="XUAT source changed. Translate again.")
            return False
        return _resolve_get_box_uid()(box) == uid and _resolve_hash_mtl_source()(box.clean_text) == src_hash

    def _on_engine_change(self, _event=None):
        self._req_seq += 1
        self._cancel_active_requests()
        self.lbl_status.config(text=f"Assistant engine: {self.var_engine.get()}")

    def _commit_engine(self):
        previous = self.app.mtl_config
        draft = MTLConfig.from_dict(previous.to_dict())
        draft.active_engine = self.var_engine.get()
        saved, _ = commit_mtl_config_transaction(self.app, previous, draft)
        if not saved:
            self.lbl_status.config(text="Could not save default engine. Selection remains local.")

    def refresh_box(self):
        self._req_seq += 1
        self._cancel_active_requests()
        self._preview_source = None
        self._preview_provider_rev = None
        for lbl_val, btn_use in vars(self).get("_comp_widgets", {}).values():
            try:
                if btn_use.winfo_exists():
                    btn_use.config(state="disabled")
                if lbl_val.winfo_exists() and lbl_val.cget("text") == "Fetching...":
                    lbl_val.config(text="Cancelled — refresh required")
            except tk.TclError:
                pass
        if not self.winfo_exists():
            return
        doc = self.app.current_doc
        if not doc or not doc.boxes:
            self.lbl_box_info.config(text="Box 0 / 0")
            self.lbl_speaker.config(text="Speaker: -")
            self.txt_orig.config(state="normal")
            self.txt_orig.delete("1.0", tk.END)
            self.txt_orig.config(state="disabled")
            return

        b_idx = self.app.current_box_idx
        b_idx = max(0, min(b_idx, len(doc.boxes) - 1))
        box = doc.boxes[b_idx]

        self.lbl_box_info.config(text=f"Box {b_idx + 1} / {len(doc.boxes)}")
        self.lbl_speaker.config(text=f"Speaker: {box.speaker or '(None)'}")

        self.txt_orig.config(state="normal")
        self.txt_orig.delete("1.0", tk.END)
        self.txt_orig.insert("1.0", box.clean_text)
        self.txt_orig.config(state="disabled")

        self.txt_trans.delete("1.0", tk.END)
        self.txt_trans.insert("1.0", box.clean_text)
        self.lbl_status.config(text=f"Loaded Box {b_idx + 1}")

    def _on_prev(self):
        self.app.on_prev_box()
        self.refresh_box()

    def _on_next(self):
        self.app.on_next_box()
        self.refresh_box()

    def _on_translate(self):
        doc = self.app.current_doc
        if not doc or not doc.boxes:
            return
        b_idx = self.app.current_box_idx
        if b_idx < 0 or b_idx >= len(doc.boxes):
            return
        box = doc.boxes[b_idx]
        eng = self.var_engine.get()
        raw_text = box.clean_text
        text_to_tr = raw_text if eng == "ATLAS V14 (32-bit Bridge)" else raw_text.strip()
        self.lbl_status.config(text=f"Translating via {eng}...")

        b_uid = _resolve_get_box_uid()(box)
        doc_id = id(doc)
        file_p = str(self.app.current_file_path or "")
        src_hash = _resolve_hash_mtl_source()(box.clean_text)
        self._req_seq += 1
        req_seq = self._req_seq
        self._cancel_active_requests()
        req_cancel = threading.Event()
        self._req_cancel_event = req_cancel
        vars(self).setdefault("_req_revs", {})[req_seq] = _safe_inst_get(self.app, "_mtl_provider_rev", 0)
        cfg = MTLConfig.from_dict(self.app.mtl_config.to_dict())
        cfg.active_engine = eng
        plugin_runtime = _safe_inst_get(self.app, "_mtl_plugin_runtime", None)

        def proceed(sources):
            if self.app.current_box_idx != b_idx or req_seq != self._req_seq:
                return
            source = sources.get(b_idx)
            meta = (file_p, doc_id, b_uid, src_hash, req_seq, eng, source)
            q = self.worker_queue

            def on_success(res: str):
                q.put(("translate_success", meta, res))

            def on_error(err: str):
                q.put(("translate_error", meta, str(err)))

            def on_cancel():
                q.put(("translate_cancelled", meta, "Cancelled"))

            if source and source.row and source.row.value:
                on_success(source.row.value)
            elif source and source.match.rows:
                on_error("No resolved XUAT translation")
            elif eng == xuat_cache.ENGINE:
                on_error("No match in XUAT Cache")
            elif not raw_text.strip():
                on_error("Empty dialogue")
            else:
                cfg.use_xuat_cache = False
                _call_with_supported_kwargs(
                    _resolve_translate_async(),
                    text_to_tr,
                    cfg,
                    on_success=on_success,
                    on_error=on_error,
                    xuat_cache=None,
                    cancel_event=req_cancel,
                    plugin_runtime=plugin_runtime,
                    on_cancel=on_cancel,
                )
            self._schedule_poll()

        _prepare_sources(self, [b_idx], enabled=cfg.use_xuat_cache or eng == xuat_cache.ENGINE, proceed=proceed)

    def _on_fetch_all(self):
        doc = self.app.current_doc
        if not doc or not doc.boxes:
            return
        if not messagebox.askyesno(
            "Fetch All", "Fetch All may call paid DeepL and LLM / OpenAI APIs. Continue?",
            parent=self, default="no",
        ):
            return
        if self.app.current_doc is not doc:
            return
        b_idx = self.app.current_box_idx
        if b_idx < 0 or b_idx >= len(doc.boxes):
            return
        box = doc.boxes[b_idx]
        raw_text = box.clean_text
        text_to_tr = raw_text.strip()
        self._req_seq += 1
        req_seq = self._req_seq
        self._cancel_active_requests()
        req_cancel = threading.Event()
        self._req_cancel_event = req_cancel
        vars(self).setdefault("_req_revs", {})[req_seq] = _safe_inst_get(self.app, "_mtl_provider_rev", 0)

        def proceed(sources):
            if self.app.current_box_idx != b_idx or req_seq != self._req_seq:
                return
            source = sources.get(b_idx)
            self.lbl_status.config(text="Comparing translations…")
            if self.comp_frame.winfo_manager() != "pack":
                if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists() and self.lbl_status.winfo_manager() == "pack":
                    self.comp_frame.pack(fill="x", padx=14, pady=4, before=self.lbl_status)
                else:
                    self.comp_frame.pack(fill="x", padx=14, pady=4)

            for w in self.comp_frame.winfo_children():
                w.destroy()

            t = self.app.theme
            b_uid = _resolve_get_box_uid()(box)
            doc_id = id(doc)
            file_p = str(self.app.current_file_path or "")
            src_hash = _resolve_hash_mtl_source()(box.clean_text)
            self._comp_widgets.clear()
            self._comp_seq = req_seq
            q = self.worker_queue
            plugin_runtime = _safe_inst_get(self.app, "_mtl_plugin_runtime", None)
            base_cfg = self.app.mtl_config

            def _is_offline_trusted(eng_id: str) -> bool:
                if plugin_runtime is None:
                    return False
                try:
                    plugin_runtime.require_consent(eng_id, base_cfg)
                    return True
                except Exception:
                    return False

            engines_to_query = ["Google", "DeepL", "Local / Sugoi", "LLM / OpenAI", "XUAT Cache"]
            if _is_offline_trusted("Custom Offline HTTP"):
                engines_to_query.insert(3, "Custom Offline HTTP")
            if sys.platform == "win32" and _is_offline_trusted("ATLAS V14 (32-bit Bridge)"):
                insert_idx = engines_to_query.index("LLM / OpenAI")
                engines_to_query.insert(insert_idx, "ATLAS V14 (32-bit Bridge)")

            for eng in engines_to_query:
                row = tk.Frame(self.comp_frame, bg=t["bg_panel"])
                row.pack(fill="x", pady=1)

                lbl_name = tk.Label(row, text=f"[{eng}]:", font=("Segoe UI", 8, "bold"), bg=t["bg_panel"], fg=t["misora_pink"], width=20, anchor="w")
                lbl_name.pack(side="left")

                lbl_val = tk.Label(row, text="Fetching...", font=("Segoe UI", 8), bg=t["bg_panel"], fg=t["fg_muted"], anchor="w")
                lbl_val.pack(side="left", fill="x", expand=True)

                btn_use = ttk.Button(row, text="Use", style="Small.TButton", width=4)
                btn_use.pack(side="right")
                btn_use.config(state="disabled")

                self._comp_widgets[eng] = (lbl_val, btn_use)

                cfg = MTLConfig.from_dict(base_cfg.to_dict())
                cfg.active_engine = eng
                decision = source if cfg.use_xuat_cache or eng == xuat_cache.ENGINE else None
                meta = (file_p, doc_id, b_uid, src_hash, req_seq, eng, decision)
                if decision and decision.match.rows:
                    value = decision.row.value if decision.row else ""
                    q.put(("fetch_all_result", meta, eng, bool(value), value or "Unresolved XUAT match"))
                    continue
                if eng == xuat_cache.ENGINE or not text_to_tr:
                    q.put(("fetch_all_result", meta, eng, False, "No match" if eng == xuat_cache.ENGINE else "Empty dialogue"))
                    continue
                if plugin_runtime is not None and eng in OFFLINE_ENGINES and not _is_offline_trusted(eng):
                    lbl_val.config(text="Disabled (consent required in MTL Settings)", fg=t["fg_muted"])
                    continue

                cfg.use_xuat_cache = False
                token = vars(self.app).get("_xuat_index_cancel") if decision else None
                eng_input = raw_text if eng == "ATLAS V14 (32-bit Bridge)" else text_to_tr

                def worker(config=cfg, request_meta=meta, cancelled=token, req_ev=req_cancel, src_txt=eng_input):
                    if req_ev.is_set() or (cancelled and cancelled.is_set()):
                        q.put(("fetch_all_cancelled", request_meta, config.active_engine, "Cancelled — refresh required"))
                        return
                    try:
                        engine = _call_with_supported_kwargs(_resolve_mtl_engine(), config, plugin_runtime=plugin_runtime)
                        res = _call_with_supported_kwargs(
                            engine.translate,
                            src_txt,
                            config=config,
                            xuat_cache=None,
                            cancel_event=req_ev,
                            plugin_runtime=plugin_runtime,
                        )
                        if req_ev.is_set() or (cancelled and cancelled.is_set()):
                            q.put(("fetch_all_cancelled", request_meta, config.active_engine, "Cancelled — refresh required"))
                        else:
                            q.put(("fetch_all_result", request_meta, config.active_engine, True, res))
                    except RequestCancelledError:
                        q.put(("fetch_all_cancelled", request_meta, config.active_engine, "Cancelled — refresh required"))
                    except Exception as exc:
                        if req_ev.is_set() or (cancelled and cancelled.is_set()):
                            q.put(("fetch_all_cancelled", request_meta, config.active_engine, "Cancelled — refresh required"))
                        else:
                            q.put(("fetch_all_result", request_meta, config.active_engine, False, str(exc)))

                threading.Thread(target=worker, daemon=True).start()
            self._schedule_poll()

        _prepare_sources(self, [b_idx], enabled=True, proceed=proceed)

    def _use_comp_text(self, text: str, meta):
        if not self._request_current(meta):
            return
        self._preview_source = meta[6]
        req_revs = _safe_inst_get(self, "_req_revs", None)
        self._preview_provider_rev = req_revs.get(meta[4]) if isinstance(req_revs, dict) else _safe_inst_get(self.app, "_mtl_provider_rev", 0)
        self.txt_trans.delete("1.0", tk.END)
        self.txt_trans.insert("1.0", text)

    def _on_apply(self) -> bool:
        doc = self.app.current_doc
        if not doc or not doc.boxes:
            return False
        b_idx = self.app.current_box_idx
        if b_idx < 0 or b_idx >= len(doc.boxes):
            return False
        if self.app.is_box_locked(b_idx):
            self.app.show_toast(f"🔒 Box {b_idx + 1} is locked against translation.")
            return False
        prev_rev = _safe_inst_get(self, "_preview_provider_rev", None)
        if prev_rev is not None and prev_rev != _safe_inst_get(self.app, "_mtl_provider_rev", 0):
            self.lbl_status.config(text="Translation settings changed. Translate again before applying.")
            return False

        self.app._flush_quick_edit_session(sync_from_widget=False)
        if self.app.current_doc is not doc or self.app.current_box_idx != b_idx:
            return False
        old_box = doc.boxes[b_idx]
        if self._preview_source and not self._preview_source.current(self.app, old_box):
            self.lbl_status.config(text="XUAT source changed. Translate again before applying.")
            return False
        new_text = self.txt_trans.get("1.0", "end-1c")
        old_sp = old_box.speaker
        old_tx = old_box.clean_text
        box_uid = _resolve_get_box_uid()(old_box)
        old_segs = [s.text for s in old_box.segs]

        try:
            with host._document_edit_checkpoint(self.app):
                doc.inject_box(b_idx, old_sp, new_text)
                self.app.undo_journal.record(
                    BoxEditDelta(
                        box_index=b_idx,
                        old_speaker=old_sp,
                        new_speaker=old_sp,
                        old_text=old_tx,
                        new_text=new_text,
                        file_path=str(self.app.current_file_path) if self.app.current_file_path else "",
                        box_uid=box_uid,
                        source="mtl",
                        old_seg_texts=old_segs,
                        new_seg_texts=[s.text for s in doc.boxes[b_idx].segs],
                    )
                )
        except Exception as e:
            self.app.logger.exception(f"Failed to apply translation to box {b_idx}:", e)
            self.app.set_status(f"Error applying translation to Box #{b_idx + 1}: {e}", is_error=True)
            return False
        self.app._modified_boxes.add(b_idx)
        self.app._mark_document_dirty(self.app.current_file_path)
        self.app._dirty_state_changed()
        self.app._update_views()
        self.app.show_toast(f"✓ Applied translation to Box {b_idx + 1}")
        return True

    def _on_apply_and_next(self):
        if self._on_apply():
            self._on_next()

    def _on_copy(self):
        t = self.txt_trans.get("1.0", tk.END).strip()
        if t:
            self.clipboard_clear()
            self.clipboard_append(t)
            self.app.show_toast("📋 Copied translation to clipboard")
