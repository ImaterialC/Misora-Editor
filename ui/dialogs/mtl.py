"""Standalone MTL and AI dialogs for Misora."""

from __future__ import annotations

import hashlib
import os
import queue
import re
import sys
import threading
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Tuple, Union

from assets.icon import apply_window_icon
from core.mtl_engine import (
    DEFAULT_LLM_PROMPT,
    MTLConfig,
    MTLEngine,
    MTL_ENGINES,
    _call_with_supported_kwargs,
    translate_async as _core_translate_async,
)
from core.mtl_plugins import OFFLINE_ENGINES, canonical_atlas_identity
from core.mtl_plugins.atlas_supervisor import (
    RequestCancelledError,
    detect_atlas_candidates,
    normalize_atlas_python_path,
    validate_atlas_draft_inline,
)
from core.mtl_plugins.http_transport import validate_offline_loopback_url
from core.story_ast import game_to_xuat
from core.undo_journal import BoxEditDelta
from core.xuat_index import CacheMatch, XuatEntry
from ui import xuat_cache
from ui.dialogs.common import safe_grab_release
from ui.theme_utils import best_contrast_fg

if TYPE_CHECKING:
    from misora import MisoraApp


def _resolve_legacy_callable(name: str, fallback: Callable[..., Any]) -> Callable[..., Any]:
    """Resolve the legacy misora-level function at runtime without importing misora."""
    misora_mod = sys.modules.get("misora")
    candidate = getattr(misora_mod, name, None) if misora_mod is not None else None
    return candidate if callable(candidate) else fallback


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
    misora_mod = sys.modules.get("misora")
    misora_cls = getattr(misora_mod, "MisoraApp", None) if misora_mod is not None else None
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


def run_atlas_detect_worker(out_queue: queue.Queue, seq: int) -> None:
    """Pure-Python Tk-free background worker for ATLAS V14 candidate discovery."""
    try:
        py_cands, dir_cands = detect_atlas_candidates()
        out_queue.put(("atlas_detect_result", seq, py_cands, dir_cands, ""))
    except Exception as exc:
        out_queue.put(("atlas_detect_result", seq, [], [], str(exc)))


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


class MTLSettingsDialog(tk.Toplevel):
    """Configuration dialog for Machine Translation providers, API keys, endpoints and options."""
    def __init__(self, parent: "MisoraApp"):
        super().__init__(parent)
        self.app = parent
        self.title("Configure MTL Sources & Keys")
        self.geometry("680x640")
        self.minsize(580, 520)
        self.transient(parent)
        try:
            self._prev_grab = parent.grab_current()
        except Exception:
            self._prev_grab = None
        self.grab_set()

        t = self.app.theme
        self.configure(bg=t["bg_panel"])
        apply_window_icon(self)

        fg_panel = best_contrast_fg(t["bg_panel"])
        fg_editor = best_contrast_fg(t["bg_editor"])

        self.worker_queue: queue.Queue = queue.Queue()
        self._test_seq: int = 0
        self._test_cancel_event: Optional[threading.Event] = None
        self._poll_job: Optional[str] = None
        self._atlas_detect_seq: int = 0
        self._atlas_detect_poll_job: Optional[str] = None
        self._atlas_detect_running: bool = False
        self._atlas_validate_job: Optional[str] = None
        self._closed: bool = False
        self._trace_ids: List[Tuple[Any, str]] = []
        self._suppress_auto_clear: bool = True

        saved_cfg = self.app.mtl_config
        self._saved_snapshot_cfg: MTLConfig = MTLConfig.from_dict(saved_cfg.to_dict())

        # Preserve unresolved dpapi: ciphertext blobs unless explicitly replaced or cleared
        def _split_dpapi(val: str) -> Tuple[str, str, bool]:
            raw = val or ""
            if raw.startswith("dpapi:"):
                return "", raw, True
            return raw, "", False

        deepl_disp, self._preserved_deepl_dpapi, self._deepl_unresolved = _split_dpapi(saved_cfg.deepl_api_key)
        llm_disp, self._preserved_llm_dpapi, self._llm_unresolved = _split_dpapi(saved_cfg.llm_api_key)
        custom_disp, self._preserved_custom_dpapi, self._custom_unresolved = _split_dpapi(
            getattr(saved_cfg, "custom_offline_http_token", "")
        )
        self._custom_token_cleared: bool = False

        # Pinned bottom action bar & connection test box (packed before scrollable body so never clipped at 125% DPI)
        btn_bar = tk.Frame(self, bg=t["bg_panel"], padx=18, pady=10)
        btn_bar.pack(fill="x", side="bottom")

        self.protocol("WM_DELETE_WINDOW", self._cleanup_and_close)
        self.bind("<Escape>", lambda _e=None: self._cleanup_and_close())

        ttk.Button(btn_bar, text="Cancel", style="TButton", command=self._cleanup_and_close).pack(side="right", padx=4)
        ttk.Button(btn_bar, text="Save & Close", style="Pink.TButton", command=self._on_save).pack(side="right", padx=4)
        ttk.Button(btn_bar, text="Apply", style="TButton", command=self._on_apply).pack(side="right", padx=4)
        ttk.Button(btn_bar, text="AI Prompt Settings...", style="Small.TButton", command=self._open_ai_prompt).pack(side="left")

        tst_box = tk.Frame(self, bg=t["bg_editor"], bd=1, relief="solid", padx=8, pady=6)
        tst_box.pack(fill="x", side="bottom", padx=18, pady=(4, 2))

        self.lbl_tst_result = tk.Label(
            tst_box,
            text="Click 'Test Connection' to verify active engine (fixed probe sample).",
            font=("Segoe UI", 9),
            bg=t["bg_editor"],
            fg=t["fg_muted"],
            anchor="w",
            justify="left",
            wraplength=420,
        )
        self.lbl_tst_result.pack(side="left", fill="x", expand=True)

        self.btn_tst = ttk.Button(tst_box, text="Test Connection", style="Small.TButton", command=self._on_test_connection)
        self.btn_tst.pack(side="right", padx=(8, 0))

        # Header
        hdr = tk.Frame(self, bg=t["bg_panel"])
        hdr.pack(fill="x", side="top", padx=18, pady=(12, 6))
        tk.Label(
            hdr,
            text="Machine Translation & External Providers",
            font=("Segoe UI", 12, "bold"),
            bg=t["bg_panel"],
            fg=t["misora_pink"],
        ).pack(side="left")

        # Scrollable middle container
        scroll_wrap = tk.Frame(self, bg=t["bg_panel"], padx=18, pady=2)
        scroll_wrap.pack(fill="both", expand=True)

        self._scroll_canvas = tk.Canvas(scroll_wrap, bg=t["bg_panel"], highlightthickness=0, bd=0)
        vscroll = ttk.Scrollbar(scroll_wrap, orient="vertical", command=self._scroll_canvas.yview)
        vscroll.pack(side="right", fill="y")
        self._scroll_canvas.pack(side="left", fill="both", expand=True)
        self._scroll_canvas.configure(yscrollcommand=vscroll.set)

        content = tk.Frame(self._scroll_canvas, bg=t["bg_panel"], padx=2, pady=4)
        self._scroll_content = content
        self._canvas_win_id = self._scroll_canvas.create_window((0, 0), window=content, anchor="nw")

        content.bind(
            "<Configure>",
            lambda _e: self._scroll_canvas.configure(scrollregion=self._scroll_canvas.bbox("all")),
        )
        self._scroll_canvas.bind(
            "<Configure>",
            lambda e: self._scroll_canvas.itemconfigure(self._canvas_win_id, width=max(320, e.width)),
        )

        # Active Engine Row
        r_eng = tk.Frame(content, bg=t["bg_panel"])
        r_eng.pack(fill="x", pady=4)
        tk.Label(r_eng, text="Active Engine:", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=fg_panel, width=18, anchor="w").pack(side="left")
        self.var_engine = tk.StringVar(master=self, value=saved_cfg.active_engine)
        cb_engine = ttk.Combobox(r_eng, textvariable=self.var_engine, values=MTL_ENGINES, state="readonly", width=26)
        cb_engine.pack(side="left", padx=4)

        # Languages Row
        r_lang = tk.Frame(content, bg=t["bg_panel"])
        r_lang.pack(fill="x", pady=4)
        tk.Label(r_lang, text="Languages:", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=fg_panel, width=18, anchor="w").pack(side="left")
        tk.Label(r_lang, text="From:", bg=t["bg_panel"], fg=t["fg_muted"]).pack(side="left")
        self.var_src = tk.StringVar(master=self, value=saved_cfg.src_lang)
        ent_src = tk.Entry(r_lang, textvariable=self.var_src, font=("Segoe UI", 9), bg=t["bg_editor"], fg=fg_editor, bd=1, relief="solid", width=6)
        ent_src.pack(side="left", padx=(2, 10))
        tk.Label(r_lang, text="To:", bg=t["bg_panel"], fg=t["fg_muted"]).pack(side="left")
        self.var_tgt = tk.StringVar(master=self, value=saved_cfg.tgt_lang)
        ent_tgt = tk.Entry(r_lang, textvariable=self.var_tgt, font=("Segoe UI", 9), bg=t["bg_editor"], fg=fg_editor, bd=1, relief="solid", width=6)
        ent_tgt.pack(side="left", padx=2)
        tk.Label(r_lang, text="(e.g. ja -> en)", font=("Segoe UI", 8), bg=t["bg_panel"], fg=t["fg_muted"]).pack(side="left", padx=8)

        ttk.Separator(content, orient="horizontal").pack(fill="x", pady=8)

        # DeepL Section
        sec_deepl = tk.LabelFrame(content, text="DeepL API Settings", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["misora_pink"], padx=10, pady=8)
        sec_deepl.pack(fill="x", pady=4)

        r_dp1 = tk.Frame(sec_deepl, bg=t["bg_panel"])
        r_dp1.pack(fill="x", pady=2)
        tk.Label(r_dp1, text="Auth Key:", font=("Segoe UI", 9), bg=t["bg_panel"], fg=fg_panel, width=16, anchor="w").pack(side="left")
        self.var_deepl_key = tk.StringVar(master=self, value=deepl_disp)
        self.ent_deepl_key = tk.Entry(r_dp1, textvariable=self.var_deepl_key, font=("Segoe UI", 9), bg=t["bg_editor"], fg=fg_editor, bd=1, relief="solid", show="*")
        self.ent_deepl_key.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.var_show_key = tk.BooleanVar(master=self, value=False)
        def _toggle_key():
            self.ent_deepl_key.config(show="" if self.var_show_key.get() else "*")
        tk.Checkbutton(r_dp1, text="Show", variable=self.var_show_key, command=_toggle_key, bg=t["bg_panel"], fg=fg_panel, selectcolor=t["bg_dark"]).pack(side="left")

        r_dp2 = tk.Frame(sec_deepl, bg=t["bg_panel"])
        r_dp2.pack(fill="x", pady=2)
        self.var_deepl_pro = tk.BooleanVar(master=self, value=saved_cfg.deepl_use_pro)
        tk.Checkbutton(
            r_dp2,
            text="Use DeepL Pro subscription endpoint (api.deepl.com instead of api-free.deepl.com)",
            variable=self.var_deepl_pro,
            bg=t["bg_panel"],
            fg=fg_panel,
            selectcolor=t["bg_dark"],
        ).pack(side="left")

        # Local / Sugoi Section (DEC-25 S1/S8)
        sec_local = tk.LabelFrame(content, text="Local / Sugoi / LibreTranslate (Loopback IP Only)", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["misora_pink"], padx=10, pady=8)
        sec_local.pack(fill="x", pady=4)

        r_loc = tk.Frame(sec_local, bg=t["bg_panel"])
        r_loc.pack(fill="x", pady=2)
        tk.Label(r_loc, text="Server URL:", font=("Segoe UI", 9), bg=t["bg_panel"], fg=fg_panel, width=16, anchor="w").pack(side="left")
        self.var_local_url = tk.StringVar(master=self, value=saved_cfg.local_mtl_url)
        ent_loc = tk.Entry(r_loc, textvariable=self.var_local_url, font=("Segoe UI", 9), bg=t["bg_editor"], fg=fg_editor, bd=1, relief="solid")
        ent_loc.pack(side="left", fill="x", expand=True)
        tk.Label(
            sec_local,
            text="Loopback IP literal only (127.0.0.1 or [::1]; DNS/localhost rejected). Sugoi: http://127.0.0.1:14366 | LibreTranslate: http://127.0.0.1:5000/translate",
            font=("Segoe UI", 8),
            bg=t["bg_panel"],
            fg=t["fg_muted"],
            wraplength=500,
            justify="left",
        ).pack(anchor="w", pady=(2, 2))
        self.var_local_trusted = tk.BooleanVar(
            master=self,
            value=bool(saved_cfg.local_mtl_trusted and saved_cfg.local_mtl_trusted_url.strip() == saved_cfg.local_mtl_url.strip()),
        )
        tk.Checkbutton(
            sec_local,
            text="Trust this loopback endpoint (required S1 consent before Local / Sugoi I/O)",
            variable=self.var_local_trusted,
            bg=t["bg_panel"],
            fg=fg_panel,
            selectcolor=t["bg_dark"],
        ).pack(anchor="w")

        # Custom Offline HTTP Section (DEC-25 S1/S8)
        sec_custom = tk.LabelFrame(content, text="Custom Offline HTTP (Loopback JSON Adapter)", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["misora_pink"], padx=10, pady=8)
        sec_custom.pack(fill="x", pady=4)

        r_c1 = tk.Frame(sec_custom, bg=t["bg_panel"])
        r_c1.pack(fill="x", pady=2)
        tk.Label(r_c1, text="Endpoint URL:", font=("Segoe UI", 9), bg=t["bg_panel"], fg=fg_panel, width=16, anchor="w").pack(side="left")
        self.var_custom_http_url = tk.StringVar(master=self, value=getattr(saved_cfg, "custom_offline_http_url", "http://127.0.0.1:8080/translate"))
        tk.Entry(r_c1, textvariable=self.var_custom_http_url, font=("Segoe UI", 9), bg=t["bg_editor"], fg=fg_editor, bd=1, relief="solid").pack(side="left", fill="x", expand=True)

        r_c2 = tk.Frame(sec_custom, bg=t["bg_panel"])
        r_c2.pack(fill="x", pady=2)
        tk.Label(r_c2, text="Bearer Token (opt):", font=("Segoe UI", 9), bg=t["bg_panel"], fg=fg_panel, width=16, anchor="w").pack(side="left")
        self.var_custom_http_token = tk.StringVar(master=self, value=custom_disp)
        self.ent_custom_token = tk.Entry(r_c2, textvariable=self.var_custom_http_token, font=("Segoe UI", 9), bg=t["bg_editor"], fg=fg_editor, bd=1, relief="solid", show="*")
        self.ent_custom_token.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.var_show_custom_token = tk.BooleanVar(master=self, value=False)
        def _toggle_custom_tok():
            self.ent_custom_token.config(show="" if self.var_show_custom_token.get() else "*")
        tk.Checkbutton(r_c2, text="Show", variable=self.var_show_custom_token, command=_toggle_custom_tok, bg=t["bg_panel"], fg=fg_panel, selectcolor=t["bg_dark"]).pack(side="left")
        self._btn_clear_custom_dpapi: Optional[ttk.Button] = None
        self._lbl_custom_dpapi_warn: Optional[tk.Label] = None
        if self._custom_unresolved:
            def _clear_dpapi_custom():
                self._custom_token_cleared = True
                self._preserved_custom_dpapi = ""
                self._custom_unresolved = False
                self.var_custom_http_token.set("")
                self._sync_test_button_state()
            self._btn_clear_custom_dpapi = ttk.Button(r_c2, text="Clear", style="Small.TButton", command=_clear_dpapi_custom)
            self._btn_clear_custom_dpapi.pack(side="left", padx=(4, 0))
            self._lbl_custom_dpapi_warn = tk.Label(
                sec_custom,
                text="Stored DPAPI bearer token cannot be decrypted here. Enter a new token or click Clear (existing ciphertext preserved until replaced).",
                font=("Segoe UI", 8),
                bg=t["bg_panel"],
                fg=t.get("accent_yellow", "#f57c00"),
                wraplength=500,
                justify="left",
            )
            self._lbl_custom_dpapi_warn.pack(anchor="w", pady=(2, 0))
        elif sys.platform != "win32":
            tk.Label(
                sec_custom,
                text="Non-Windows: bearer token is kept in memory for this session only (never saved plaintext to disk).",
                font=("Segoe UI", 8),
                bg=t["bg_panel"],
                fg=t["fg_muted"],
                wraplength=500,
                justify="left",
            ).pack(anchor="w", pady=(2, 0))

        tk.Label(
            sec_custom,
            text="Loopback IP literal only (127.0.0.1 or [::1]). POST UTF-8 JSON {text, source, target} -> {translation}.",
            font=("Segoe UI", 8),
            bg=t["bg_panel"],
            fg=t["fg_muted"],
            wraplength=500,
            justify="left",
        ).pack(anchor="w", pady=(2, 2))
        self.var_custom_http_trusted = tk.BooleanVar(
            master=self,
            value=bool(
                getattr(saved_cfg, "custom_offline_http_trusted", False)
                and getattr(saved_cfg, "custom_offline_http_trusted_url", "").strip() == getattr(saved_cfg, "custom_offline_http_url", "").strip()
            ),
        )
        tk.Checkbutton(
            sec_custom,
            text="Trust this Custom Offline HTTP loopback endpoint (required S1 consent)",
            variable=self.var_custom_http_trusted,
            bg=t["bg_panel"],
            fg=fg_panel,
            selectcolor=t["bg_dark"],
        ).pack(anchor="w")

        # ATLAS V14 (32-bit Bridge) Section (DEC-25 S1-S7, S9)
        sec_atlas = tk.LabelFrame(content, text="ATLAS V14 (32-bit Bridge — Windows Only, ja -> en)", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["misora_pink"], padx=10, pady=8)
        sec_atlas.pack(fill="x", pady=4)

        r_at1 = tk.Frame(sec_atlas, bg=t["bg_panel"])
        r_at1.pack(fill="x", pady=2)
        tk.Label(r_at1, text="32-bit Python (.exe):", font=("Segoe UI", 9), bg=t["bg_panel"], fg=fg_panel, width=16, anchor="w").pack(side="left")
        self.var_atlas_python32 = tk.StringVar(master=self, value=getattr(saved_cfg, "atlas_python32_path", ""))
        self.ent_atlas_python32 = tk.Entry(r_at1, textvariable=self.var_atlas_python32, font=("Segoe UI", 9), bg=t["bg_editor"], fg=fg_editor, bd=1, relief="solid")
        self.ent_atlas_python32.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.ent_atlas_python32.bind("<FocusOut>", lambda _e: self._normalize_and_validate_atlas(apply_norm=True))
        ttk.Button(r_at1, text="Browse...", style="Small.TButton", command=self._browse_atlas_python).pack(side="left")

        r_at2 = tk.Frame(sec_atlas, bg=t["bg_panel"])
        r_at2.pack(fill="x", pady=2)
        tk.Label(r_at2, text="ATLAS Folder:", font=("Segoe UI", 9), bg=t["bg_panel"], fg=fg_panel, width=16, anchor="w").pack(side="left")
        self.var_atlas_dll_dir = tk.StringVar(master=self, value=getattr(saved_cfg, "atlas_dll_dir", ""))
        self.ent_atlas_dll_dir = tk.Entry(r_at2, textvariable=self.var_atlas_dll_dir, font=("Segoe UI", 9), bg=t["bg_editor"], fg=fg_editor, bd=1, relief="solid")
        self.ent_atlas_dll_dir.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.ent_atlas_dll_dir.bind("<FocusOut>", lambda _e: self._normalize_and_validate_atlas(apply_norm=True))
        ttk.Button(r_at2, text="Browse...", style="Small.TButton", command=self._browse_atlas_dir).pack(side="left", padx=(0, 4))
        self.btn_atlas_detect = ttk.Button(r_at2, text="Auto-Detect", style="Small.TButton", command=self._on_atlas_auto_detect)
        self.btn_atlas_detect.pack(side="left")

        self.lbl_atlas_validation = tk.Label(
            sec_atlas,
            text="",
            font=("Segoe UI", 8),
            bg=t["bg_panel"],
            fg=t["fg_muted"],
            anchor="w",
            justify="left",
            wraplength=500,
        )
        self.lbl_atlas_validation.pack(anchor="w", pady=(2, 2))

        cur_atlas_ident = canonical_atlas_identity(
            getattr(saved_cfg, "atlas_python32_path", ""),
            getattr(saved_cfg, "atlas_dll_dir", ""),
        )
        self.var_atlas_trusted = tk.BooleanVar(
            master=self,
            value=bool(
                getattr(saved_cfg, "atlas_trusted", False)
                and cur_atlas_ident
                and getattr(saved_cfg, "atlas_trusted_identity", "").strip() == cur_atlas_ident
            ),
        )
        tk.Checkbutton(
            sec_atlas,
            text="Trust and authorize launching this 32-bit ATLAS V14 bridge worker",
            variable=self.var_atlas_trusted,
            bg=t["bg_panel"],
            fg=fg_panel,
            selectcolor=t["bg_dark"],
        ).pack(anchor="w", pady=(2, 2))
        tk.Label(
            sec_atlas,
            text=(
                "Disclosure: The ATLAS bridge runs an unsandboxed 32-bit Python worker under your current Windows user "
                "account (stdio-only pipes, Job Object kill-on-close). It stays warm up to 300s when idle and terminates "
                "on app exit or consent revocation."
            ),
            font=("Segoe UI", 8),
            bg=t["bg_panel"],
            fg=t["fg_muted"],
            wraplength=500,
            justify="left",
        ).pack(anchor="w")

        # LLM Section
        sec_llm = tk.LabelFrame(content, text="OpenAI / LLM Endpoint (Ollama, LM Studio, etc.)", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["misora_pink"], padx=10, pady=8)
        sec_llm.pack(fill="x", pady=4)

        r_llm1 = tk.Frame(sec_llm, bg=t["bg_panel"])
        r_llm1.pack(fill="x", pady=2)
        tk.Label(r_llm1, text="Base URL:", font=("Segoe UI", 9), bg=t["bg_panel"], fg=fg_panel, width=16, anchor="w").pack(side="left")
        self.var_llm_url = tk.StringVar(master=self, value=saved_cfg.llm_base_url)
        ent_llm_url = tk.Entry(r_llm1, textvariable=self.var_llm_url, font=("Segoe UI", 9), bg=t["bg_editor"], fg=fg_editor, bd=1, relief="solid")
        ent_llm_url.pack(side="left", fill="x", expand=True)

        r_llm2 = tk.Frame(sec_llm, bg=t["bg_panel"])
        r_llm2.pack(fill="x", pady=2)
        tk.Label(r_llm2, text="Model Name:", font=("Segoe UI", 9), bg=t["bg_panel"], fg=fg_panel, width=16, anchor="w").pack(side="left")
        self.var_llm_model = tk.StringVar(master=self, value=saved_cfg.llm_model)
        ent_llm_model = tk.Entry(r_llm2, textvariable=self.var_llm_model, font=("Segoe UI", 9), bg=t["bg_editor"], fg=fg_editor, bd=1, relief="solid", width=24)
        ent_llm_model.pack(side="left", padx=(0, 10))

        tk.Label(r_llm2, text="API Key (optional):", font=("Segoe UI", 9), bg=t["bg_panel"], fg=fg_panel).pack(side="left")
        self.var_llm_key = tk.StringVar(master=self, value=llm_disp)
        ent_llm_key = tk.Entry(r_llm2, textvariable=self.var_llm_key, font=("Segoe UI", 9), bg=t["bg_editor"], fg=fg_editor, bd=1, relief="solid", show="*")
        ent_llm_key.pack(side="left", fill="x", expand=True, padx=(4, 0))

        # Behavior & Cache Section
        sec_opt = tk.Frame(content, bg=t["bg_panel"])
        sec_opt.pack(fill="x", pady=6)

        self.var_protect = tk.BooleanVar(master=self, value=saved_cfg.protect_tags)
        tk.Checkbutton(sec_opt, text="Shield NGUI tags, Ruby tags & {playername} during translation", variable=self.var_protect, bg=t["bg_panel"], fg=fg_panel, selectcolor=t["bg_dark"]).pack(anchor="w")

        self.var_xuat_cache = tk.BooleanVar(master=self, value=saved_cfg.use_xuat_cache)
        tk.Checkbutton(sec_opt, text="Use loaded XUAT translation dictionary as instant offline lookup", variable=self.var_xuat_cache, bg=t["bg_panel"], fg=fg_panel, selectcolor=t["bg_dark"]).pack(anchor="w")

        r_to = tk.Frame(sec_opt, bg=t["bg_panel"])
        r_to.pack(fill="x", pady=2)
        tk.Label(r_to, text="Timeout (sec):", bg=t["bg_panel"], fg=fg_panel).pack(side="left")
        self.var_timeout = tk.DoubleVar(master=self, value=saved_cfg.timeout_sec)
        sp_to = ttk.Spinbox(r_to, from_=3.0, to=60.0, increment=1.0, textvariable=self.var_timeout, width=6)
        sp_to.pack(side="left", padx=6)

        self._bind_scoped_mousewheel(self._scroll_canvas, content)
        self._last_local_url = self.var_local_url.get().strip()
        self._last_custom_url = self.var_custom_http_url.get().strip()
        self._last_atlas_ident = canonical_atlas_identity(self.var_atlas_python32.get(), self.var_atlas_dll_dir.get())

        def _track(var: Any, cb: Callable[..., Any]) -> None:
            tid = var.trace_add("write", cb)
            self._trace_ids.append((var, tid))

        def _on_local_url_edit(*_a: Any) -> None:
            if self._suppress_auto_clear:
                return
            cur = self.var_local_url.get().strip()
            if cur != self._last_local_url:
                self._last_local_url = cur
                if self.var_local_trusted.get():
                    self.var_local_trusted.set(False)
            self._sync_test_button_state()

        def _on_custom_url_edit(*_a: Any) -> None:
            if self._suppress_auto_clear:
                return
            cur = self.var_custom_http_url.get().strip()
            if cur != self._last_custom_url:
                self._last_custom_url = cur
                if self.var_custom_http_trusted.get():
                    self.var_custom_http_trusted.set(False)
            self._sync_test_button_state()

        def _on_atlas_path_edit(*_a: Any) -> None:
            if self._suppress_auto_clear:
                return
            cur = canonical_atlas_identity(self.var_atlas_python32.get(), self.var_atlas_dll_dir.get())
            if cur != self._last_atlas_ident:
                self._last_atlas_ident = cur
                if self.var_atlas_trusted.get():
                    self.var_atlas_trusted.set(False)
            self._schedule_atlas_validation()
            self._sync_test_button_state()

        def _on_custom_tok_edit(*_a: Any) -> None:
            if self._suppress_auto_clear:
                return
            if self.var_custom_http_token.get().strip():
                self._custom_token_cleared = False
            self._sync_test_button_state()

        _track(self.var_local_url, _on_local_url_edit)
        _track(self.var_custom_http_url, _on_custom_url_edit)
        _track(self.var_atlas_python32, _on_atlas_path_edit)
        _track(self.var_atlas_dll_dir, _on_atlas_path_edit)
        _track(self.var_custom_http_token, _on_custom_tok_edit)
        for v in (
            self.var_engine, self.var_src, self.var_tgt, self.var_deepl_key,
            self.var_deepl_pro, self.var_local_trusted, self.var_custom_http_trusted,
            self.var_atlas_trusted, self.var_llm_url, self.var_llm_model,
            self.var_llm_key, self.var_protect, self.var_xuat_cache, self.var_timeout,
        ):
            _track(v, lambda *_a: self._sync_test_button_state())

        self._suppress_auto_clear = False
        self._sync_test_button_state()
        self._normalize_and_validate_atlas(apply_norm=False)

    def _bind_scoped_mousewheel(self, canvas: tk.Canvas, root_widget: tk.Widget) -> None:
        """Bind vertical scrolling locally without mutating Combobox/Spinbox values."""
        def _on_wheel(event: tk.Event) -> str:
            try:
                if canvas.winfo_exists():
                    delta = int(-1 * (event.delta / 120)) if getattr(event, "delta", 0) else 0
                    if delta:
                        canvas.yview_scroll(delta, "units")
            except tk.TclError:
                pass
            return "break"

        def _ignore_wheel(_event: tk.Event) -> str:
            return "break"

        def _walk(w: tk.Misc) -> None:
            cls = w.winfo_class()
            if cls in ("TCombobox", "Combobox", "TSpinbox", "Spinbox"):
                w.bind("<MouseWheel>", _ignore_wheel)
            else:
                w.bind("<MouseWheel>", _on_wheel)
            for child in w.winfo_children():
                _walk(child)

        canvas.bind("<MouseWheel>", _on_wheel)
        _walk(root_widget)

    def _browse_atlas_python(self) -> None:
        chosen = filedialog.askopenfilename(
            parent=self,
            title="Select 32-bit Python Executable (python.exe)",
            filetypes=[("Python Executable", "python.exe"), ("Executables", "*.exe"), ("All Files", "*.*")],
        )
        if chosen:
            self.var_atlas_python32.set(chosen)
            self._normalize_and_validate_atlas(apply_norm=True)

    def _browse_atlas_dir(self) -> None:
        chosen = filedialog.askdirectory(
            parent=self,
            title="Select ATLAS V14 Folder Containing AtleCont.dll",
        )
        if chosen:
            self.var_atlas_dll_dir.set(chosen)
            self._normalize_and_validate_atlas(apply_norm=True)

    def _schedule_atlas_validation(self) -> None:
        if _safe_inst_get(self, "_closed", False):
            return
        job = _safe_inst_get(self, "_atlas_validate_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass
            self._atlas_validate_job = None
        try:
            if self.winfo_exists():
                self._atlas_validate_job = self.after(150, lambda: self._normalize_and_validate_atlas(apply_norm=False))
        except Exception:
            pass

    def _normalize_and_validate_atlas(self, *, apply_norm: bool = True) -> Tuple[bool, bool]:
        """Return (is_valid, identity_changed_by_normalization)."""
        if _safe_inst_get(self, "_closed", False):
            return False, False
        self._atlas_validate_job = None
        raw_py = self.var_atlas_python32.get()
        raw_dir = self.var_atlas_dll_dir.get()
        norm_changed = False
        if apply_norm:
            norm_py, was_norm = normalize_atlas_python_path(raw_py)
            if was_norm and norm_py != raw_py:
                old_ident = canonical_atlas_identity(raw_py, raw_dir)
                new_ident = canonical_atlas_identity(norm_py, raw_dir)
                norm_changed = (old_ident != new_ident)
                self.var_atlas_python32.set(norm_py)
                raw_py = norm_py
                if norm_changed and self.var_atlas_trusted.get():
                    self.var_atlas_trusted.set(False)
        ok, _norm_py, msg = validate_atlas_draft_inline(raw_py, raw_dir)
        lbl = _safe_inst_get(self, "lbl_atlas_validation", None)
        if lbl is not None and _safe_inst_get(self, "app", None) is not None:
            try:
                if lbl.winfo_exists():
                    t = self.app.theme
                    col = t.get("accent_green", "#2e7d32") if ok else t.get("accent_yellow", "#f57c00")
                    lbl.config(text=msg, fg=col)
            except Exception:
                pass
        return ok, norm_changed

    def _on_atlas_auto_detect(self) -> None:
        if _safe_inst_get(self, "_closed", False) or _safe_inst_get(self, "_atlas_detect_running", False):
            return
        self._atlas_detect_seq += 1
        seq = self._atlas_detect_seq
        self._atlas_detect_running = True
        btn = _safe_inst_get(self, "btn_atlas_detect", None)
        if btn is not None:
            try:
                btn.config(state="disabled")
            except Exception:
                pass
        lbl = _safe_inst_get(self, "lbl_atlas_validation", None)
        if lbl is not None and _safe_inst_get(self, "app", None) is not None:
            try:
                lbl.config(text="Scanning for 32-bit Python & ATLAS V14...", fg=self.app.theme["fg_muted"])
            except Exception:
                pass
        q = self.worker_queue
        threading.Thread(target=run_atlas_detect_worker, args=(q, seq), daemon=True).start()
        self._schedule_atlas_detect_poll(seq)

    def _schedule_atlas_detect_poll(self, seq: int) -> None:
        prev = _safe_inst_get(self, "_atlas_detect_poll_job", None)
        if prev is not None:
            try:
                self.after_cancel(prev)
            except Exception:
                pass
            self._atlas_detect_poll_job = None
        if not _safe_inst_get(self, "_closed", False) and self.winfo_exists():
            self._atlas_detect_poll_job = self.after(50, lambda: self._poll_atlas_detect(seq))

    def _poll_atlas_detect(self, seq: int) -> None:
        self._atlas_detect_poll_job = None
        if _safe_inst_get(self, "_closed", False) or seq != self._atlas_detect_seq or not self.winfo_exists():
            return
        got = None
        deferred = []
        try:
            while True:
                msg = self.worker_queue.get_nowait()
                if msg[0] == "atlas_detect_result":
                    if msg[1] == seq:
                        got = msg
                else:
                    deferred.append(msg)
        except queue.Empty:
            pass
        for item in deferred:
            self.worker_queue.put(item)
        if got is None:
            self._schedule_atlas_detect_poll(seq)
            return
        self._atlas_detect_running = False
        btn = _safe_inst_get(self, "btn_atlas_detect", None)
        if btn is not None:
            try:
                if btn.winfo_exists():
                    btn.config(state="normal")
            except Exception:
                pass
        _, _, py_cands, dir_cands, err = got
        if err:
            lbl = _safe_inst_get(self, "lbl_atlas_validation", None)
            if lbl is not None and _safe_inst_get(self, "app", None) is not None:
                lbl.config(text=f"Auto-Detect failed: {err}", fg=self.app.theme.get("accent_yellow", "#f57c00"))
            return
        if py_cands:
            self.var_atlas_python32.set(py_cands[0])
        if dir_cands:
            self.var_atlas_dll_dir.set(dir_cands[0])
        # Strict S1 invariant: Auto-Detect NEVER auto-grants trust.
        if py_cands or dir_cands:
            self._normalize_and_validate_atlas(apply_norm=True)
            lbl = _safe_inst_get(self, "lbl_atlas_validation", None)
            if lbl is not None and _safe_inst_get(self, "app", None) is not None:
                cur_txt = lbl.cget("text")
                lbl.config(text=f"{cur_txt} Confirm Trust before saving or testing.")
        else:
            lbl = _safe_inst_get(self, "lbl_atlas_validation", None)
            if lbl is not None and _safe_inst_get(self, "app", None) is not None:
                lbl.config(
                    text="No valid 32-bit Python or ATLAS V14 installation detected.",
                    fg=self.app.theme.get("accent_yellow", "#f57c00"),
                )

    def _cancel_in_flight_test(self) -> None:
        """Cancel any active Test Connection worker and invalidate its sequence."""
        cur_seq = _safe_inst_get(self, "_test_seq", 0)
        self._test_seq = (cur_seq if isinstance(cur_seq, int) and not isinstance(cur_seq, bool) else 0) + 1
        cancel_ev = _safe_inst_get(self, "_test_cancel_event", None)
        if cancel_ev is not None:
            try:
                cancel_ev.set()
            except Exception:
                pass
            self._test_cancel_event = None
        poll_job = _safe_inst_get(self, "_poll_job", None)
        if poll_job is not None:
            try:
                self.after_cancel(poll_job)
            except (tk.TclError, AttributeError, Exception):
                pass
            self._poll_job = None

    def _cleanup_and_close(self) -> None:
        """Idempotent cleanup: cancel active test & poll, restore grab, break cyclic refs, destroy (MAP-004)."""
        if _safe_inst_get(self, "_closed", False):
            return
        self._closed = True
        self._atlas_detect_seq = int(_safe_inst_get(self, "_atlas_detect_seq", 0) or 0) + 1
        self._atlas_detect_running = False
        for job_attr in ("_atlas_detect_poll_job", "_atlas_validate_job"):
            job_id = _safe_inst_get(self, job_attr, None)
            if job_id is not None:
                try:
                    self.after_cancel(job_id)
                except Exception:
                    pass
                setattr(self, job_attr, None)
        self._cancel_in_flight_test()
        trace_ids = _safe_inst_get(self, "_trace_ids", None)
        if trace_ids:
            for var, tid in trace_ids:
                try:
                    var.trace_remove("write", tid)
                except Exception:
                    pass
            if hasattr(trace_ids, "clear"):
                trace_ids.clear()
        safe_grab_release(self)
        prev_grab = _safe_inst_get(self, "_prev_grab", None)
        self._prev_grab = None
        if prev_grab is not None:
            try:
                if prev_grab.winfo_exists():
                    prev_grab.grab_set()
            except Exception:
                pass
        try:
            if self.winfo_exists():
                self.destroy()
        except (tk.TclError, AttributeError, Exception):
            pass
        self.app = None  # type: ignore[assignment]

    def _on_cancel(self) -> None:
        self._cleanup_and_close()

    def _open_ai_prompt(self):
        if self.app is not None:
            self.app.on_open_ai_prompt_settings()

    def _get_draft_config(self) -> MTLConfig:
        base_cfg = self.app.mtl_config if self.app is not None else MTLConfig()
        cfg = MTLConfig.from_dict(base_cfg.to_dict())
        cfg.active_engine = self.var_engine.get()
        cfg.src_lang = self.var_src.get().strip() or "ja"
        cfg.tgt_lang = self.var_tgt.get().strip() or "en"

        raw_deepl = self.var_deepl_key.get().strip()
        cfg.deepl_api_key = self._preserved_deepl_dpapi if (self._deepl_unresolved and not raw_deepl) else raw_deepl
        cfg.deepl_use_pro = self.var_deepl_pro.get()

        cfg.local_mtl_url = self.var_local_url.get().strip()
        cfg.local_mtl_trusted = bool(self.var_local_trusted.get()) and bool(cfg.local_mtl_url)
        cfg.local_mtl_trusted_url = cfg.local_mtl_url if cfg.local_mtl_trusted else ""

        cfg.custom_offline_http_url = self.var_custom_http_url.get().strip()
        raw_custom_tok = self.var_custom_http_token.get().strip()
        if self._custom_token_cleared and not raw_custom_tok:
            cfg.custom_offline_http_token = ""
        elif self._custom_unresolved and not raw_custom_tok:
            cfg.custom_offline_http_token = self._preserved_custom_dpapi
        else:
            cfg.custom_offline_http_token = raw_custom_tok
        cfg.custom_offline_http_trusted = bool(self.var_custom_http_trusted.get()) and bool(cfg.custom_offline_http_url)
        cfg.custom_offline_http_trusted_url = cfg.custom_offline_http_url if cfg.custom_offline_http_trusted else ""

        cfg.atlas_python32_path = self.var_atlas_python32.get().strip()
        cfg.atlas_dll_dir = self.var_atlas_dll_dir.get().strip()
        atlas_ident = canonical_atlas_identity(cfg.atlas_python32_path, cfg.atlas_dll_dir)
        cfg.atlas_trusted = bool(self.var_atlas_trusted.get()) and bool(atlas_ident)
        cfg.atlas_trusted_identity = atlas_ident if cfg.atlas_trusted else ""

        cfg.llm_base_url = self.var_llm_url.get().strip()
        raw_llm = self.var_llm_key.get().strip()
        cfg.llm_api_key = self._preserved_llm_dpapi if (self._llm_unresolved and not raw_llm) else raw_llm
        cfg.llm_model = self.var_llm_model.get().strip() or "qwen2.5:7b"

        cfg.protect_tags = self.var_protect.get()
        cfg.use_xuat_cache = self.var_xuat_cache.get()
        try:
            cfg.timeout_sec = max(3.0, min(60.0, float(self.var_timeout.get())))
        except Exception:
            cfg.timeout_sec = base_cfg.timeout_sec
        return cfg

    def _has_unsaved_edits(self) -> bool:
        try:
            return self._get_draft_config().to_dict(secure=False) != self._saved_snapshot_cfg.to_dict(secure=False)
        except Exception:
            return True

    def _test_gate_reason(self) -> Optional[str]:
        if self._has_unsaved_edits():
            return "Click Apply or Save before testing unsaved changes."
        cfg = self._get_draft_config()
        if cfg.active_engine == "DeepL" and self._deepl_unresolved and not self.var_deepl_key.get().strip():
            return "Stored DeepL DPAPI key cannot be decrypted here. Enter a new key before testing."
        if cfg.active_engine == "LLM / OpenAI" and self._llm_unresolved and not self.var_llm_key.get().strip():
            return "Stored LLM DPAPI key cannot be decrypted here. Enter a new key before testing."
        if cfg.active_engine == "Custom Offline HTTP" and self._custom_unresolved and not self.var_custom_http_token.get().strip():
            return "Stored Custom Offline HTTP DPAPI token cannot be decrypted here. Enter a new token or click Clear."
        if cfg.active_engine == "Local / Sugoi":
            try:
                validate_offline_loopback_url(self.var_local_url.get())
            except ValueError as exc:
                return str(exc)
        if cfg.active_engine == "Custom Offline HTTP":
            try:
                validate_offline_loopback_url(self.var_custom_http_url.get())
            except ValueError as exc:
                return str(exc)
        if cfg.active_engine in OFFLINE_ENGINES:
            runtime = _safe_inst_get(self.app, "_mtl_plugin_runtime", None)
            if runtime is None:
                return f"{cfg.active_engine} requires an active plugin runtime and saved S1 consent."
            try:
                runtime.require_consent(cfg.active_engine, cfg)
            except Exception as exc:
                return str(exc)
        return None

    def _sync_test_button_state(self) -> None:
        if getattr(self, "_closed", False):
            return
        reason = self._test_gate_reason()
        try:
            if hasattr(self, "btn_tst") and self.btn_tst.winfo_exists():
                self.btn_tst.config(state="disabled" if reason else "normal")
            if hasattr(self, "lbl_tst_result") and self.lbl_tst_result.winfo_exists():
                if reason:
                    self.lbl_tst_result.config(text=reason, fg=self.app.theme.get("accent_yellow", "#f57c00"))
                elif "Apply" in self.lbl_tst_result.cget("text") or "consent" in self.lbl_tst_result.cget("text").lower():
                    self.lbl_tst_result.config(
                        text="Click 'Test Connection' to verify active engine (fixed probe sample).",
                        fg=self.app.theme["fg_muted"],
                    )
        except Exception:
            pass

    def _on_test_connection(self):
        gate_reason = self._test_gate_reason()
        if gate_reason:
            self.lbl_tst_result.config(text=gate_reason, fg=self.app.theme.get("accent_yellow", "#f57c00"))
            self.btn_tst.config(state="disabled")
            return

        cfg = self._get_draft_config()
        self.lbl_tst_result.config(text=f"Testing {cfg.active_engine}...", fg=self.app.theme["fg_text"])
        self.btn_tst.config(state="disabled")

        if self._test_cancel_event is not None:
            try:
                self._test_cancel_event.set()
            except Exception:
                pass
        test_cancel = threading.Event()
        self._test_cancel_event = test_cancel

        self._test_seq += 1
        seq = self._test_seq
        q = self.worker_queue
        loaded_cache = _safe_inst_get(self.app, "xuat_entries", None) if cfg.active_engine == xuat_cache.ENGINE else None
        plugin_runtime = _safe_inst_get(self.app, "_mtl_plugin_runtime", None)

        def worker():
            try:
                engine = _call_with_supported_kwargs(_resolve_mtl_engine(), cfg, plugin_runtime=plugin_runtime)
                ok, msg = _call_with_supported_kwargs(
                    engine.test_connection,
                    cfg,
                    xuat_cache=loaded_cache,
                    cancel_event=test_cancel,
                    plugin_runtime=plugin_runtime,
                )
                if not test_cancel.is_set():
                    q.put(("test_result", seq, ok, msg))
            except Exception as exc:
                if not test_cancel.is_set():
                    q.put(("test_result", seq, False, f"Error: {exc}"))

        threading.Thread(target=worker, daemon=True).start()
        self._schedule_poll()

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
        if not self.winfo_exists() or getattr(self, "_closed", False):
            return

        try:
            while True:
                msg = self.worker_queue.get_nowait()
                if msg[0] == "test_result":
                    _, seq, ok, text = msg
                    if seq == self._test_seq and self.winfo_exists():
                        self._sync_test_button_state()
                        if self._test_gate_reason() is None:
                            col = self.app.theme.get("accent_green", "#2e7d32") if ok else self.app.theme.get("accent_yellow", "#f57c00")
                            self.lbl_tst_result.config(text=text, fg=col)
        except queue.Empty:
            pass

        if self.winfo_exists() and str(self.btn_tst.cget("state")) == "disabled" and self._test_gate_reason() is None:
            self._schedule_poll()

    def _on_close(self, interactive: bool = True):
        self._cleanup_and_close()

    def _commit_save(self, *, close_after: bool) -> bool:
        app = _safe_inst_get(self, "app", None)
        if app is None:
            return False
        if hasattr(self, "var_atlas_python32") and hasattr(self, "var_atlas_dll_dir"):
            self._normalize_and_validate_atlas(apply_norm=True)
        prev_cfg = app.mtl_config
        draft = self._get_draft_config()

        ok, _changed_engines = commit_mtl_config_transaction(
            app,
            prev_cfg,
            draft,
            on_persisted=getattr(self, "_cancel_in_flight_test", None),
        )
        if not ok:
            lbl = _safe_inst_get(self, "lbl_tst_result", None)
            if lbl is not None:
                try:
                    lbl.config(
                        text="Save aborted: preferences could not be written.",
                        fg=app.theme.get("accent_yellow", "#f57c00"),
                    )
                except Exception:
                    pass
            return False

        self._saved_snapshot_cfg = MTLConfig.from_dict(draft.to_dict())

        # Refresh preserved DPAPI state after in-place Apply so clearing a replaced secret never resurrects old blobs.
        def _sync_dpapi_state(val: str) -> Tuple[str, bool]:
            raw = val or ""
            if raw.startswith("dpapi:"):
                return raw, True
            return "", False

        self._preserved_deepl_dpapi, self._deepl_unresolved = _sync_dpapi_state(draft.deepl_api_key)
        self._preserved_llm_dpapi, self._llm_unresolved = _sync_dpapi_state(draft.llm_api_key)
        self._preserved_custom_dpapi, self._custom_unresolved = _sync_dpapi_state(
            getattr(draft, "custom_offline_http_token", "")
        )
        self._custom_token_cleared = False
        if not self._custom_unresolved:
            for w in (
                _safe_inst_get(self, "_btn_clear_custom_dpapi", None),
                _safe_inst_get(self, "_lbl_custom_dpapi_warn", None),
            ):
                if w is not None:
                    try:
                        if w.winfo_exists():
                            w.pack_forget()
                    except Exception:
                        pass

        if close_after:
            parent_app = app
            self._cleanup_and_close()
            messagebox.showinfo(
                "Settings Saved",
                f"Machine Translation settings ({draft.active_engine}) have been saved.",
                parent=parent_app,
            )
        else:
            self._sync_test_button_state()
            if self._test_gate_reason() is None:
                lbl = _safe_inst_get(self, "lbl_tst_result", None)
                if lbl is not None:
                    try:
                        lbl.config(
                            text=f"Applied settings ({draft.active_engine}). Click 'Test Connection' to verify.",
                            fg=app.theme.get("accent_green", "#2e7d32"),
                        )
                    except Exception:
                        pass
        return True

    def _on_apply(self):
        self._commit_save(close_after=False)

    def _on_save(self):
        self._commit_save(close_after=True)




class AIPromptSettingsDialog(tk.Toplevel):
    """Configuration dialog for AI Prompt Header, Instructions, and Script Exporter."""
    def __init__(
        self,
        parent: Any,
        *,
        draft_prompt: Optional[str] = None,
        on_save_prompt: Optional[Callable[[str], None]] = None,
    ):
        super().__init__(parent)
        self.app = parent
        self._on_save_prompt = on_save_prompt
        self._draft_only = on_save_prompt is not None
        self._prev_grab = None
        try:
            self._prev_grab = parent.grab_current()
        except Exception:
            self._prev_grab = None
        self.title("LLM System Prompt (Draft)" if self._draft_only else "AI / LLM Prompt & Script Settings")
        self.geometry("680x560")
        self.minsize(580, 480)
        self.transient(parent)
        self.grab_set()

        owner = getattr(parent, "app", parent)
        t = owner.theme if hasattr(owner, "theme") else parent.theme
        self.configure(bg=t["bg_panel"])
        apply_window_icon(self)

        fg_panel = best_contrast_fg(t["bg_panel"])
        fg_editor = best_contrast_fg(t["bg_editor"])

        content = tk.Frame(self, bg=t["bg_panel"], padx=18, pady=12)
        content.pack(fill="both", expand=True)

        tk.Label(
            content,
            text="LLM System Prompt (Unsaved Draft)" if self._draft_only else "AI Translation Prompt Header & Rules",
            font=("Segoe UI", 12, "bold"),
            bg=t["bg_panel"],
            fg=t["misora_pink"],
        ).pack(anchor="w", pady=(0, 6))

        tk.Label(
            content,
            text=(
                "Edits apply to the current MTL Settings draft only. Click 'Save MTL Settings' in Options to persist."
                if self._draft_only
                else "Customize the system rules and context given to AI translation models (ChatGPT, Claude, Ollama, etc.).\n"
                "The header will be prepended when you copy the entire script using 'Copy AI Translation Prompt'."
            ),
            font=("Segoe UI", 9),
            bg=t["bg_panel"],
            fg=t["fg_muted"],
            justify="left",
        ).pack(anchor="w", pady=(0, 8))

        # Checkboxes (only in standalone live mode)
        mtl_cfg = owner.mtl_config
        self.var_include_hdr = tk.BooleanVar(master=self, value=mtl_cfg.ai_prompt_include_header)
        self.var_include_spk = tk.BooleanVar(master=self, value=mtl_cfg.ai_prompt_include_speaker)
        if not self._draft_only:
            opts_frame = tk.Frame(content, bg=t["bg_panel"])
            opts_frame.pack(fill="x", pady=4)
            tk.Checkbutton(
                opts_frame,
                text="Include Prompt Header & Rules when copying script",
                variable=self.var_include_hdr,
                bg=t["bg_panel"],
                fg=fg_panel,
                selectcolor=t["bg_dark"],
                font=("Segoe UI", 9, "bold"),
            ).pack(anchor="w")
            tk.Checkbutton(
                opts_frame,
                text="Include Speaker Names in CSIF headers (@@Speaker / @@_)",
                variable=self.var_include_spk,
                bg=t["bg_panel"],
                fg=fg_panel,
                selectcolor=t["bg_dark"],
                font=("Segoe UI", 9),
            ).pack(anchor="w")

        # Multi-line text for header
        txt_frame = tk.Frame(content, bg=t["bg_editor"], bd=1, relief="solid")
        txt_frame.pack(fill="both", expand=True, pady=8)

        self.txt_prompt = tk.Text(
            txt_frame,
            wrap="word",
            font=("Segoe UI", 9),
            bg=t["bg_editor"],
            fg=fg_editor,
            insertbackground=t["misora_pink"],
            bd=0,
            padx=8,
            pady=8,
        )
        sb = ttk.Scrollbar(txt_frame, orient="vertical", command=self.txt_prompt.yview)
        sb.pack(side="right", fill="y")
        self.txt_prompt.pack(side="left", fill="both", expand=True)
        self.txt_prompt.config(yscrollcommand=sb.set)

        initial_text = draft_prompt if draft_prompt is not None else mtl_cfg.llm_system_prompt
        self.txt_prompt.insert("1.0", initial_text)

        # Bottom buttons
        btn_bar = tk.Frame(self, bg=t["bg_panel"], padx=18, pady=12)
        btn_bar.pack(fill="x", side="bottom")

        self.protocol("WM_DELETE_WINDOW", self._on_cancel)
        self.bind("<Escape>", lambda _e=None: self._on_cancel())

        ttk.Button(btn_bar, text="Reset to Recommended Default", style="Small.TButton", command=self._reset_default).pack(side="left")
        if not self._draft_only:
            ttk.Button(btn_bar, text="📋 Copy Script with Prompt Now", style="Small.TButton", command=self._copy_prompt_now).pack(side="left", padx=8)

        ttk.Button(btn_bar, text="Cancel", style="TButton", command=self._on_cancel).pack(side="right", padx=4)
        ttk.Button(
            btn_bar,
            text="Apply to Draft" if self._draft_only else "Save & Close",
            style="Pink.TButton",
            command=self._save_and_close,
        ).pack(side="right", padx=4)

    def _restore_prev_grab(self) -> None:
        safe_grab_release(self)
        prev = getattr(self, "_prev_grab", None)
        self._prev_grab = None
        if prev is not None:
            try:
                if prev.winfo_exists():
                    prev.grab_set()
            except Exception:
                pass

    def _on_cancel(self) -> None:
        self._restore_prev_grab()
        self.destroy()

    def _reset_default(self):
        self.txt_prompt.delete("1.0", tk.END)
        self.txt_prompt.insert("1.0", DEFAULT_LLM_PROMPT)

    def _copy_prompt_now(self):
        if self._draft_only:
            return
        self._apply_settings_to_app()
        self.app.on_copy_ai_prompt()

    def _apply_settings_to_app(self):
        self.app.mtl_config.llm_system_prompt = self.txt_prompt.get("1.0", tk.END).strip()
        self.app.mtl_config.ai_prompt_include_header = self.var_include_hdr.get()
        self.app.mtl_config.ai_prompt_include_speaker = self.var_include_spk.get()
        self.app._save_user_prefs(silent=True)

    def _save_and_close(self):
        if self._draft_only and callable(self._on_save_prompt):
            edited = self.txt_prompt.get("1.0", tk.END).strip()
            cb = self._on_save_prompt
            self._on_save_prompt = None
            self._restore_prev_grab()
            self.destroy()
            cb(edited)
            return
        self._apply_settings_to_app()
        self.app.show_toast("✓ Saved AI prompt configuration")
        self._restore_prev_grab()
        self.destroy()
        messagebox.showinfo(
            "Settings Saved",
            "AI translation prompt header & settings have been saved.",
            parent=self.app,
        )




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
        cb = ttk.Combobox(top_bar, textvariable=self.var_engine, values=MTL_ENGINES, state="readonly", width=24)
        cb.pack(side="right", padx=(4, 0))
        cb.bind("<<ComboboxSelected>>", self._on_engine_change)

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
        self.app.mtl_config.active_engine = self.var_engine.get()
        self.lbl_status.config(text=f"Active engine set to: {self.var_engine.get()}")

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
        box_uid = old_box.uid

        try:
            doc.inject_box(b_idx, old_sp, new_text)
        except Exception as e:
            self.app.logger.exception(f"Failed to apply translation to box {b_idx}:", e)
            self.app.set_status(f"Error applying translation to Box #{b_idx + 1}: {e}", is_error=True)
            return False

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
            )
        )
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




class BatchTranslateDialog(tk.Toplevel):
    """Dialog for automated batch translation of an entire story bundle."""
    def __init__(self, parent: "MisoraApp"):
        super().__init__(parent)
        self.app = parent
        self.title("Batch Translate Story")
        self.geometry("560x420")
        self.minsize(500, 380)
        self.transient(parent)
        self.grab_set()

        t = self.app.theme
        self.configure(bg=t["bg_panel"])
        apply_window_icon(self)

        fg_panel = best_contrast_fg(t["bg_panel"])

        self._cache_skipped = self._cache_stale = self._cache_fallbacks = 0
        self._cancelled = False
        self._is_running = False
        self._batch_open: bool = False
        self._close_requested: bool = False
        self._poll_job: Optional[str] = None
        self._target_doc: Optional[Any] = None
        self._target_doc_id: Optional[int] = None
        self._target_file_path: Optional[Union[str, Path]] = None
        self._target_norm_path: str = ""
        self._applied_count: int = 0
        self._aborted_doc_mismatch: bool = False
        self.worker_queue: queue.Queue = queue.Queue()

        content = tk.Frame(self, bg=t["bg_panel"], padx=18, pady=12)
        content.pack(fill="both", expand=True)

        tk.Label(content, text="Batch Translation", font=("Segoe UI", 12, "bold"), bg=t["bg_panel"], fg=t["misora_pink"]).pack(anchor="w", pady=(0, 6))

        # Engine
        r_eng = tk.Frame(content, bg=t["bg_panel"])
        r_eng.pack(fill="x", pady=4)
        tk.Label(r_eng, text="Translation Engine:", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=fg_panel, width=18, anchor="w").pack(side="left")
        self.var_engine = tk.StringVar(master=self, value=self.app.mtl_config.active_engine)
        cb_eng = ttk.Combobox(r_eng, textvariable=self.var_engine, values=MTL_ENGINES, state="readonly", width=25)
        cb_eng.pack(side="left")

        # Scope
        sec_scope = tk.LabelFrame(content, text="Scope & Filter", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["misora_pink"], padx=10, pady=6)
        sec_scope.pack(fill="x", pady=6)

        self.var_scope = tk.StringVar(master=self, value="untranslated")
        tk.Radiobutton(sec_scope, text="Untranslated Only (Contains Japanese characters)", variable=self.var_scope, value="untranslated", bg=t["bg_panel"], fg=fg_panel, selectcolor=t["bg_dark"]).pack(anchor="w")
        tk.Radiobutton(sec_scope, text="All Boxes in Story", variable=self.var_scope, value="all", bg=t["bg_panel"], fg=fg_panel, selectcolor=t["bg_dark"]).pack(anchor="w")
        tk.Radiobutton(sec_scope, text=f"From Current Box ({self.app.current_box_idx + 1}) to End", variable=self.var_scope, value="from_current", bg=t["bg_panel"], fg=fg_panel, selectcolor=t["bg_dark"]).pack(anchor="w")

        # Rate Limit Delay
        r_del = tk.Frame(content, bg=t["bg_panel"])
        r_del.pack(fill="x", pady=4)
        tk.Label(r_del, text="Delay between requests (sec):", bg=t["bg_panel"], fg=fg_panel).pack(side="left")
        self.var_delay = tk.DoubleVar(master=self, value=0.3)
        sp_del = ttk.Spinbox(r_del, from_=0.0, to=5.0, increment=0.1, textvariable=self.var_delay, width=6)
        sp_del.pack(side="left", padx=6)

        # Progress bar
        self.progress = ttk.Progressbar(content, orient="horizontal", mode="determinate")
        self.progress.pack(fill="x", pady=(12, 4))

        self.lbl_status = tk.Label(content, text="Ready to start batch translation.", font=("Segoe UI", 9), bg=t["bg_panel"], fg=t["fg_muted"], anchor="w")
        self.lbl_status.pack(fill="x", pady=2)

        # Bottom Buttons
        btn_bar = tk.Frame(self, bg=t["bg_panel"], padx=18, pady=12)
        btn_bar.pack(fill="x", side="bottom")

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Escape>", lambda _e=None: self._on_close())

        self.btn_close = ttk.Button(btn_bar, text="Close", style="TButton", command=self._on_close)
        self.btn_close.pack(side="right", padx=4)

        self.btn_start = ttk.Button(btn_bar, text="Start Batch", style="Pink.TButton", command=self._start_batch)
        self.btn_start.pack(side="right", padx=4)

    def _end_undo_batch(self) -> None:
        """Close open undo batch strictly once on the UI main thread (BUG-14)."""
        if getattr(self, "_batch_open", False):
            self._batch_open = False
            try:
                self.app.undo_journal.end_batch()
            except Exception as exc:
                self.app.logger.warning("MTL", f"end_batch error: {exc}")

    def _is_target_doc_active(
        self,
        msg_norm_path: Optional[str] = None,
        msg_doc_id: Optional[int] = None,
    ) -> bool:
        """Verify target document object identity and canonical path still match active document."""
        active_doc = getattr(self.app, "current_doc", None)
        if active_doc is None or self._target_doc is None or active_doc is not self._target_doc:
            return False
        expected_doc_id = self._target_doc_id if msg_doc_id is None else msg_doc_id
        if expected_doc_id is not None and id(active_doc) != expected_doc_id:
            return False
        active_fp = getattr(self.app, "current_file_path", None)
        active_norm = _resolve_norm_meta_path_key(self.app, active_fp) if active_fp else ""
        expected_norm = self._target_norm_path if msg_norm_path is None else msg_norm_path
        return active_norm == expected_norm

    def _schedule_poll(self):
        if self._poll_job:
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None
        if self.winfo_exists():
            self._poll_job = self.after(50, self._poll_worker_queue)

    def _on_close(self):
        if self._is_running:
            self._cancelled = True
            self._worker_cancel.set()
            self._close_requested = True
            try:
                self.withdraw()
            except Exception:
                pass
            return

        if self._poll_job:
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None

        self._end_undo_batch()
        safe_grab_release(self)
        if self.winfo_exists():
            self.destroy()

    def destroy(self) -> None:
        if "_worker_cancel" in vars(self):
            self._worker_cancel.set()
        self._cancelled = True
        self._is_running = False
        self._end_undo_batch()
        safe_grab_release(self)
        if getattr(self, "_poll_job", None):
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None
        for attr in ("var_engine", "var_scope", "var_delay", "_target_doc"):
            if hasattr(self, attr):
                setattr(self, attr, None)
        try:
            super().destroy()
        except tk.TclError:
            pass

    def _start_batch(self):
        if self._is_running or vars(self).get("_refresh_owner"):
            return
        doc = self.app.current_doc
        if not doc or not doc.boxes:
            messagebox.showwarning("No Story Open", "Open a story bundle or text file first.")
            return

        jp_regex = re.compile(r"[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]")
        scope = self.var_scope.get()
        targets: List[int] = []
        skipped_locked = 0

        for i, box in enumerate(doc.boxes):
            if scope == "from_current" and i < self.app.current_box_idx:
                continue
            if self.app.is_box_locked(i):
                skipped_locked += 1
                continue
            if scope == "untranslated":
                if jp_regex.search(box.clean_text):
                    targets.append(i)
            else:
                targets.append(i)

        if not targets:
            msg = "No boxes matching selected criteria."
            if skipped_locked > 0:
                msg += f" ({skipped_locked} locked boxes were skipped)"
            self.lbl_status.config(text=msg)
            messagebox.showinfo("Batch Complete", msg)
            return

        cfg = MTLConfig.from_dict(self.app.mtl_config.to_dict())
        cfg.active_engine = self.var_engine.get()
        cache_only = cfg.active_engine == xuat_cache.ENGINE
        _prepare_sources(self, targets, enabled=cfg.use_xuat_cache or cache_only,
                         proceed=lambda sources: self._begin_batch(doc, targets, skipped_locked, cfg, sources))

    def _begin_batch(self, doc, targets, skipped_locked, cfg, sources):
        if self._is_running or cfg.active_engine != self.var_engine.get():
            self.lbl_status.config(text="Engine changed. Start the batch again.")
            return
        cache_only = cfg.active_engine == xuat_cache.ENGINE
        cfg.use_xuat_cache = False
        generation = vars(self.app).get("_xuat_index_cancel") if sources else None
        # Unresolved rows must never fall through to an external service.
        eligible = []
        for i in targets:
            if self.app.is_box_locked(i):
                skipped_locked += 1
                continue
            source = sources.get(i)
            if source and source.row and source.row.value:
                eligible.append(i)
            elif not cache_only and not (source and source.match.rows):
                eligible.append(i)
        self._cache_skipped = len(targets) - len(eligible)
        self._cache_fallbacks = sum(not src.match.registered for src in sources.values())
        self._cache_stale = 0
        if not eligible:
            self.lbl_status.config(text="No resolved XUAT translations. Nothing applied.")
            return
        targets = eligible
        self._cancelled = False
        self._is_running = True
        self._close_requested = False
        self.btn_start.config(state="disabled")
        self.progress.config(maximum=len(targets), value=0)

        # Drain any stale messages from queue
        while not self.worker_queue.empty():
            try:
                self.worker_queue.get_nowait()
            except queue.Empty:
                break

        delay = float(self.var_delay.get())
        plugin_runtime = _safe_inst_get(self.app, "_mtl_plugin_runtime", None)
        engine = _call_with_supported_kwargs(_resolve_mtl_engine(), cfg, plugin_runtime=plugin_runtime)

        # Snapshot target document identity & box provenance on UI thread (Rule 15 / MAP-017)
        target_doc = doc
        doc_obj_id = id(target_doc)
        target_file_path = getattr(self.app, "current_file_path", None)
        target_norm_path = _resolve_norm_meta_path_key(self.app, target_file_path) if target_file_path else ""
        self._target_doc = target_doc
        self._target_doc_id = doc_obj_id
        self._target_file_path = target_file_path
        self._target_norm_path = target_norm_path
        self._applied_count = 0
        self._aborted_doc_mismatch = False

        target_inputs = [
            (
                b_idx,
                _resolve_get_box_uid()(doc.boxes[b_idx]),
                doc.boxes[b_idx].speaker,
                doc.boxes[b_idx].clean_text,
                _resolve_hash_mtl_source()(doc.boxes[b_idx].clean_text),
                sources.get(b_idx),
            )
            for b_idx in targets
        ]

        # Begin undo batch on UI thread before worker thread starts
        self.app.undo_journal.begin_batch(
            f"Batch Translate ({len(targets)} boxes)",
            file_path=str(target_file_path or ""),
        )
        self._batch_open = True
        cancel = self._worker_cancel = threading.Event()
        out_queue = self.worker_queue

        def worker():
            translated_count = 0
            try:
                for step, (b_idx, box_uid, spk, raw_text, pre_src_hash, source) in enumerate(target_inputs):
                    if cancel.is_set() or (generation and generation.is_set()):
                        break
                    raw_clean = raw_text.strip()
                    cached = source.row if source else None
                    if not raw_clean and not cached:
                        continue
                    src_input = raw_text if cfg.active_engine == "ATLAS V14 (32-bit Bridge)" else raw_clean
                    try:
                        res = (
                            cached.value
                            if cached
                            else _call_with_supported_kwargs(
                                engine.translate,
                                src_input,
                                config=cfg,
                                xuat_cache=None,
                                cancel_event=cancel,
                                plugin_runtime=plugin_runtime,
                            )
                        )
                        translated_count += 1
                        out_queue.put((
                            "progress",
                            step + 1,
                            b_idx,
                            spk,
                            raw_text,
                            res,
                            target_norm_path,
                            doc_obj_id,
                            box_uid,
                            pre_src_hash,
                            source,
                        ))
                    except Exception as exc:
                        out_queue.put(("error", step + 1, b_idx, str(exc)))

                    if not cached and delay > 0 and step < len(target_inputs) - 1:
                        cancel.wait(delay)
            finally:
                out_queue.put(("done", translated_count, skipped_locked))

        threading.Thread(target=worker, daemon=True).start()
        self._schedule_poll()

    def _poll_worker_queue(self):
        self._poll_job = None
        if not self.winfo_exists():
            return
        done_received = False
        final_count = 0
        final_skipped = 0
        logger = getattr(self.app, "logger", None)
        try:
            while True:
                msg = self.worker_queue.get_nowait()
                kind = msg[0]
                if kind == "progress":
                    if len(msg) >= 10:
                        _, step, b_idx, spk, old_tx, new_tx, msg_norm_path, msg_doc_id, box_uid, pre_src_hash = msg[:10]
                    else:
                        _, step, b_idx, spk, old_tx, new_tx = msg[:6]
                        msg_norm_path = self._target_norm_path
                        msg_doc_id = self._target_doc_id
                        box_uid = None
                        pre_src_hash = _resolve_hash_mtl_source()(old_tx)

                    if not self._is_target_doc_active(msg_norm_path, msg_doc_id):
                        if not self._aborted_doc_mismatch:
                            self._aborted_doc_mismatch = True
                            self._cancelled = True
                            self._worker_cancel.set()
                            if logger is not None:
                                logger.warning(
                                    "MTL",
                                    f"Batch translate aborted: active document changed from '{self._target_norm_path}' "
                                    f"(doc_id={self._target_doc_id}); discarding stale result for box #{b_idx + 1}.",
                                )
                            self._end_undo_batch()
                        continue

                    doc = self.app.current_doc
                    resolved_idx: Optional[int] = None
                    if doc and box_uid is not None:
                        resolved_idx = next(
                            (i for i, b in enumerate(doc.boxes) if _resolve_get_box_uid()(b) == box_uid),
                            None,
                        )
                    elif doc and 0 <= b_idx < len(doc.boxes):
                        resolved_idx = b_idx

                    if self.winfo_exists() and not self._close_requested:
                        self.progress.config(value=step)
                        disp_idx = resolved_idx if resolved_idx is not None else b_idx
                        self.lbl_status.config(
                            text=f"Translating Box {disp_idx + 1} ({step} / {self.progress['maximum']})..."
                        )

                    if resolved_idx is None:
                        if logger is not None:
                            logger.warning(
                                "MTL",
                                f"Batch translate skipped missing box uid={box_uid} (orig idx={b_idx}).",
                            )
                        continue

                    if self.app.is_box_locked(resolved_idx):
                        continue

                    source = msg[10] if len(msg) > 10 else None
                    if self._cancelled:
                        continue
                    if hasattr(self.app, "_flush_quick_edit_session"):
                        self.app._flush_quick_edit_session(sync_from_widget=False)
                    if not self._is_target_doc_active(msg_norm_path, msg_doc_id) or resolved_idx >= len(doc.boxes):
                        continue
                    target_box = doc.boxes[resolved_idx]
                    if box_uid is not None and _resolve_get_box_uid()(target_box) != box_uid:
                        continue
                    if source and not source.current(self.app, target_box):
                        self._cache_stale += 1
                        continue
                    if _resolve_hash_mtl_source()(target_box.clean_text) != pre_src_hash:
                        if logger is not None:
                            logger.warning(
                                "MTL",
                                f"Batch translate skipped stale box #{resolved_idx + 1} (uid={box_uid}): source changed in flight.",
                            )
                        continue

                    # Mutate AST first using live speaker & live text (S07 / BUG-13 / MAP-017)
                    live_spk = target_box.speaker
                    live_old_tx = target_box.clean_text
                    old_seg_texts = (
                        [game_to_xuat(s.text) for s in target_box.segs]
                        if len(target_box.segs) > 1
                        else None
                    )
                    try:
                        doc.inject_box(resolved_idx, live_spk, new_tx)
                        post_idx = resolved_idx
                        if box_uid is not None:
                            found_post = next(
                                (i for i, b in enumerate(doc.boxes) if _resolve_get_box_uid()(b) == box_uid),
                                None,
                            )
                            if found_post is not None:
                                post_idx = found_post
                        updated_box = doc.boxes[post_idx]
                        new_seg_texts = (
                            [game_to_xuat(s.text) for s in updated_box.segs]
                            if len(updated_box.segs) > 1
                            else None
                        )
                        applied_uid = box_uid if box_uid is not None else _resolve_get_box_uid()(updated_box)
                        try:
                            self.app.undo_journal.record(
                                BoxEditDelta(
                                    box_index=post_idx,
                                    old_speaker=live_spk,
                                    new_speaker=live_spk,
                                    old_text=live_old_tx,
                                    new_text=new_tx,
                                    file_path=str(self._target_file_path or ""),
                                    box_uid=applied_uid,
                                    source="mtl",
                                    old_seg_texts=old_seg_texts,
                                    new_seg_texts=new_seg_texts,
                                )
                            )
                        except Exception:
                            try:
                                doc.inject_box(post_idx, live_spk, live_old_tx, seg_texts=old_seg_texts)
                            except Exception as rb_exc:
                                if logger is not None:
                                    logger.warning(
                                        "MTL",
                                        f"Batch translate rollback failed for box #{post_idx + 1} (uid={box_uid}): {rb_exc}",
                                    )
                            raise
                        self.app._modified_boxes.add(post_idx)
                        if applied_uid is not None and hasattr(self.app, "_modified_box_uids"):
                            self.app._modified_box_uids.add(applied_uid)
                        self._applied_count += 1
                        if self._target_file_path:
                            self.app._mark_document_dirty(self._target_file_path)
                        else:
                            self.app.is_dirty = True
                        if applied_uid is not None and self._target_file_path and hasattr(self.app, "open_documents"):
                            open_k = (
                                self.app._find_open_doc_key(self._target_file_path)
                                if hasattr(self.app, "_find_open_doc_key")
                                else (self._target_file_path if self._target_file_path in self.app.open_documents else None)
                            )
                            if open_k is not None and open_k in self.app.open_documents:
                                self.app.open_documents[open_k].setdefault("modified_box_uids", set()).add(applied_uid)
                    except Exception as exc:
                        if logger is not None:
                            logger.exception(
                                f"MTL: Batch translate failed to apply box #{resolved_idx + 1} (uid={box_uid})",
                                exc,
                            )
                elif kind == "error":
                    _, step, b_idx, err_str = msg
                    if logger is not None:
                        logger.warning("MTL", f"Batch translate failed on box {b_idx}: {err_str}")
                elif kind == "done":
                    _, final_count, final_skipped = msg[:3]
                    done_received = True
                    break
        except queue.Empty:
            pass

        if done_received:
            self._is_running = False
            self._end_undo_batch()
            if self._applied_count > 0:
                if self._target_file_path:
                    self.app._mark_document_dirty(self._target_file_path)
                else:
                    self.app.is_dirty = True
                self.app._dirty_state_changed()
                if self._is_target_doc_active():
                    self.app._update_views()

            if self._close_requested:
                safe_grab_release(self)
                if self.winfo_exists():
                    self.destroy()
                return

            if self.winfo_exists():
                self.btn_start.config(state="normal")
                if self._aborted_doc_mismatch:
                    self.lbl_status.config(text="Batch aborted: active document changed.")
                else:
                    stat_txt = f"Completed: {self._applied_count} boxes translated."
                    toast_txt = f"✓ Batch translated {self._applied_count} boxes"
                    if final_skipped > 0:
                        stat_txt += f" ({final_skipped} locked boxes preserved)"
                        toast_txt += f" ({final_skipped} locked boxes preserved)"
                    if self._cache_skipped or self._cache_stale:
                        stat_txt += f" XUAT skipped {self._cache_skipped} unresolved, {self._cache_stale} stale."
                    if self._cache_fallbacks:
                        stat_txt += f" Current text used for {self._cache_fallbacks}."
                    self.lbl_status.config(text=stat_txt)
                    self.app.show_toast(toast_txt)
        elif self._is_running or self._close_requested:
            self._schedule_poll()
