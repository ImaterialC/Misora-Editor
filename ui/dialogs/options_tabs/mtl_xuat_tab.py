"""Translation engines, provider tests and XUAT cache options."""

from __future__ import annotations

import queue
import sys
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any, Optional

from core.mtl_engine import (
    DEFAULT_LLM_PROMPT,
    MTLConfig,
    MTLEngine,
    MTL_ENGINES,
    _call_with_supported_kwargs,
    normalize_display_names,
)
from core.mtl_plugins import OFFLINE_ENGINES, canonical_atlas_identity
from core.mtl_plugins.atlas_supervisor import (
    detect_atlas_candidates,
    normalize_atlas_python_path,
    validate_atlas_draft_inline,
)
from core.mtl_plugins.custom_cli_plugin import PROTOCOLS, config_identity
from core.mtl_plugins.http_transport import validate_offline_loopback_url
from ui import mtl_drawer_helpers as drawer, xuat_cache
from ui.dialogs.mtl import AIPromptSettingsDialog, commit_mtl_config_transaction
from ui.legacy_seam import resolve_legacy_callable, resolve_legacy_symbol
from ui.theme_utils import best_contrast_fg


_MTL_TAB_SPECS: tuple[tuple[str, str], ...] = (
    ("Google", "Google"),
    ("DeepL", "DeepL"),
    ("Sugoi", "Local / Sugoi"),
    ("Local", "Custom Offline HTTP"),
    ("ATLAS V14", "ATLAS V14 (32-bit Bridge)"),
    ("LLM / OpenAI", "LLM / OpenAI"),
    ("Custom CLI", "Custom Offline CLI"),
)
_MTL_ENGINE_TO_TAB: dict[str, str] = {eng_id: label for label, eng_id in _MTL_TAB_SPECS}
_MTL_TAB_TO_ENGINE: dict[str, str] = {label: eng_id for label, eng_id in _MTL_TAB_SPECS}


def _safe_opt_get(obj: Any, attr: str, default: Any = None) -> Any:
    """Read optional instance state without triggering Tk __getattr__ recursion on stubs."""
    if obj is None:
        return default
    if hasattr(obj, "__dict__"):
        return vars(obj).get(attr, default)
    return getattr(obj, attr, default)


def _run_mtl_test_worker(
    cfg_snapshot: MTLConfig,
    xuat_snapshot: Any,
    runtime_ref: Any,
    cancel_event: threading.Event,
    result_queue: "queue.Queue[tuple[int, bool, str]]",
    seq: int,
) -> None:
    """Pure-Python background worker for Options MTL [ Test ]; zero Tk/app references."""
    try:
        eng_cls = resolve_legacy_callable("MTLEngine", MTLEngine)
        engine = _call_with_supported_kwargs(eng_cls, cfg_snapshot, plugin_runtime=runtime_ref)
        ok, msg = _call_with_supported_kwargs(
            engine.test_connection,
            cfg_snapshot,
            xuat_cache=xuat_snapshot,
            cancel_event=cancel_event,
            plugin_runtime=runtime_ref,
        )
    except Exception as exc:
        ok, msg = False, f"Error: {exc}"
    if not cancel_event.is_set():
        try:
            result_queue.put_nowait((seq, bool(ok), str(msg)))
        except Exception:
            pass


def _run_mtl_atlas_detect_worker(
    result_queue: "queue.Queue[tuple[int, list[str], list[str], str]]",
    seq: int,
) -> None:
    """Pure-Python background worker for Options ATLAS Auto-Detect; zero Tk/app references."""
    try:
        py_cands, dir_cands = detect_atlas_candidates()
        err = ""
    except Exception as exc:
        py_cands, dir_cands, err = [], [], str(exc)
    try:
        result_queue.put_nowait((seq, list(py_cands), list(dir_cands), err))
    except Exception:
        pass


def _cancel_mtl_background_tasks(self) -> None:
    """Guard-safe cancellation of MTL test, ATLAS detect, and debounce timers for stubs and teardown."""
    win = _safe_opt_get(self, "window", None)
    self._mtl_test_seq = int(_safe_opt_get(self, "_mtl_test_seq", 0) or 0) + 1
    self._mtl_test_running = False
    ev = _safe_opt_get(self, "_mtl_test_cancel", None)
    self._mtl_test_cancel = None
    if ev is not None:
        try:
            ev.set()
        except Exception:
            pass
    self._mtl_atlas_detect_seq = int(_safe_opt_get(self, "_mtl_atlas_detect_seq", 0) or 0) + 1
    self._mtl_atlas_detect_running = False
    for attr in ("_mtl_test_after_id", "_mtl_atlas_detect_after_id", "_mtl_atlas_validate_after_id"):
        aid = _safe_opt_get(self, attr, None)
        setattr(self, attr, None)
        if aid is not None and win is not None:
            try:
                win.after_cancel(aid)
            except Exception:
                pass


def _reset_mtl_page_refs(self) -> None:
    """Clear category-local MTL widget/state references safely (stub-tolerant)."""
    mtl_vars = _safe_opt_get(self, "_mtl_vars", None)
    if isinstance(mtl_vars, dict):
        mtl_vars.clear()
    tab_frames = _safe_opt_get(self, "_mtl_tab_frames", None)
    if isinstance(tab_frames, dict):
        tab_frames.clear()
    for attr in (
        "_mtl_engine_notebook",
        "_mtl_active_combo",
        "_mtl_order_refresh",
        "_mtl_xuat_frame",
        "_mtl_save_btn",
        "_mtl_test_btn",
        "_mtl_status_label",
        "_mtl_atlas_val_label",
        "_mtl_atlas_detect_btn",
        "_mtl_btn_clear_custom_dpapi",
        "_mtl_lbl_custom_dpapi_warn",
    ):
        setattr(self, attr, None)


def select_mtl_engine(self, engine_name: str) -> None:
    """Idempotently switch to MTL & XUAT Settings and focus the matching engine tab or XUAT section."""
    if _safe_opt_get(self, "_closing", False):
        return
    self.show_category("mtl")
    if engine_name == "XUAT Cache":
        canvas = _safe_opt_get(self, "_mtl_scroll_canvas", None)
        if canvas is not None:
            try:
                if canvas.winfo_exists():
                    canvas.yview_moveto(0.0)
            except Exception:
                pass
        return
    tab_label = _MTL_ENGINE_TO_TAB.get(engine_name)
    nb = _safe_opt_get(self, "_mtl_engine_notebook", None)
    tab_frames = _safe_opt_get(self, "_mtl_tab_frames", {})
    if tab_label and nb is not None and isinstance(tab_frames, dict) and tab_label in tab_frames:
        try:
            if nb.winfo_exists():
                nb.select(tab_frames[tab_label])
                canvas = _safe_opt_get(self, "_mtl_scroll_canvas", None)
                if canvas is not None:
                    canvas.update_idletasks()
                    section = nb.master
                    canvas.yview_moveto(section.winfo_y() / max(1, section.master.winfo_height()))
                nb.focus_set()
        except Exception:
            pass
    self._sync_mtl_action_bar()


def _current_mtl_tab_engine_id(self) -> str:
    nb = _safe_opt_get(self, "_mtl_engine_notebook", None)
    if nb is not None:
        try:
            if nb.winfo_exists():
                tab_text = str(nb.tab(nb.select(), "text") or "")
                if tab_text in _MTL_TAB_TO_ENGINE:
                    return _MTL_TAB_TO_ENGINE[tab_text]
        except Exception:
            pass
    mtl_vars = _safe_opt_get(self, "_mtl_vars", {})
    if isinstance(mtl_vars, dict) and "active_engine" in mtl_vars:
        return str(mtl_vars["active_engine"].get() or "Google")
    return "Google"


def _build_mtl_xuat(self, parent: tk.Frame) -> None:
    app = self.app
    if app is None:
        return
    theme = app.theme
    self._section_title(parent, "MTL & XUAT Settings")

    # Pack unified MTL bottom action bar BEFORE the scroll canvas so it never clips at 125%/150% DPI.
    action_bar = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
    action_bar.pack(side="bottom", fill="x", pady=(6, 0))
    self._mtl_save_btn = ttk.Button(
        action_bar,
        text="Save MTL Settings",
        style="Pink.TButton",
        command=self._save_mtl_settings,
    )
    self._mtl_save_btn.pack(side="left", padx=(0, 6))
    self._mtl_test_btn = ttk.Button(
        action_bar,
        text="Test Connection",
        style="Small.TButton",
        command=self._on_mtl_save_or_test,
    )
    self._mtl_test_btn.pack(side="left", padx=(0, 8))
    self._track_tooltip(
        self._mtl_test_btn,
        "Tests the currently selected engine tab using a detached clone (LLM probe sends the configured system prompt).",
    )
    self._mtl_status_label = self._role(
        tk.Label(
            action_bar,
            text="",
            bg=theme["bg_panel"],
            fg=theme["fg_muted"],
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=390,
        ),
        "fg_muted",
    )
    self._mtl_status_label.pack(side="left", fill="x", expand=True)

    scroll_wrap = self._role(tk.Frame(parent, bg=theme["bg_panel"]), "panel")
    scroll_wrap.pack(fill="both", expand=True)
    canvas = self._role(tk.Canvas(scroll_wrap, bg=theme["bg_panel"], highlightthickness=0, bd=0), "panel")
    self._mtl_scroll_canvas = canvas
    vscroll = ttk.Scrollbar(scroll_wrap, orient="vertical", command=canvas.yview)
    vscroll.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    canvas.configure(yscrollcommand=vscroll.set)

    body = self._role(tk.Frame(canvas, bg=theme["bg_panel"]), "panel")
    win_id = canvas.create_window((0, 0), window=body, anchor="nw")
    body.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win_id, width=max(320, e.width)))

    sources = ttk.LabelFrame(body, text="XUAT Cache Source", padding=(8, 5))
    sources.pack(fill="x", pady=(4, 8))
    self._mtl_xuat_frame = sources
    paths = app._cache_sources(include_disabled=True)
    active = ", ".join(map(str, app._get_xuat_index_roots())) or "Set the game folder in Paths & Folders"
    for i, (key, title, path) in enumerate((
        ("active", "Active Game", active),
        ("backup", "BackUp Translation", str(paths.backup)),
        ("archive", "XUAT Cleanup Archive", str(paths.archive)),
    )):
        var = tk.BooleanVar(master=self.window, value=app.xuat_cache_enabled[key])
        check = ttk.Checkbutton(sources, text=title, variable=var)
        check.grid(row=i, column=0, sticky="w", pady=2)
        short_path = "…" + path[-48:] if len(path) > 49 else path
        location = ttk.Label(sources, text=short_path, width=1, anchor="w")
        location.grid(row=i, column=1, sticky="ew", padx=(10, 0))
        self._track_tooltip(location, path)
        self._track_tooltip(check, "Include this read-only source in XUAT Cache lookup")

        def changed(*_args, option=key, enabled=var):
            app.xuat_cache_enabled[option] = enabled.get()
            app._save_user_prefs(silent=True)
            app._refresh_xuat_index_async()

        self._track_trace(var, changed)
    sources.columnconfigure(1, weight=1)

    snap = _safe_opt_get(app, "xuat_entries", None)
    n_warn = (
        int(snap.decode_warning_count() or 0)
        if snap is not None and hasattr(snap, "decode_warning_count")
        else 0
    )
    incomplete = bool(snap is not None and not getattr(snap, "complete", True))
    if n_warn > 0 or incomplete:
        ttk.Button(
            sources,
            text=(f"⚠ View Scan Report ({n_warn} corrupt skipped)" if n_warn > 0 else "⚠ View Scan Report"),
            style="Small.TButton",
            command=lambda: xuat_cache.open_scan_report(app, parent=self.window),
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))

    self._button_grid(
        body,
        "TRANSLATION & XUAT TOOLS",
        (
            ("Open MTL Drawer", lambda: app._open_side_drawer("mtl")),
            ("Open AI Prompt Drawer", lambda: app._open_side_drawer("ai_prompt")),
            ("XUAT Cleanup & Archive Settings...", app._on_xuat_cleanup_settings_dialog),
            ("Apply Translation from Clipboard...", app.on_apply_translation_clipboard),
            ("Copy AI Translation Prompt", app.on_copy_ai_prompt),
        ),
        columns=2,
        pady_top=4,
    )
    ttk.Separator(body, orient="horizontal").pack(fill="x", pady=10)
    self._role(
        tk.Label(body, text="ENABLED MTL ENGINES (MTL Drawer Card Visibility)", bg=theme["bg_panel"], fg=theme["misora_pink"], font=("Segoe UI", 9, "bold")),
        "accent",
    ).pack(anchor="w", pady=(0, 2))
    self._role(
        tk.Label(
            body,
            text="Controls which cards appear in the right MTL Drawer. Provider endpoints and S1 consent are configured below.",
            bg=theme["bg_panel"],
            fg=theme["fg_muted"],
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=540,
        ),
        "fg_muted",
    ).pack(fill="x", pady=(0, 4))
    eng_grid = self._role(tk.Frame(body, bg=theme["bg_panel"]), "panel")
    eng_grid.pack(fill="x", pady=(0, 6))
    _build_engine_order(self, eng_grid)
    safety = getattr(app, "var_xuat_safety_backup", None)
    if safety is not None:
        ttk.Checkbutton(
            body, text="Automatically back up XUAT files before cleanup edits",
            variable=safety, command=app._on_toggle_xuat_safety_backup,
        ).pack(anchor="w", pady=(6, 4))

    self._build_mtl_providers_section(body)
    self._build_mecab_section(body)
    self._build_glossary_section(body)
    self._bind_scoped_mousewheel(canvas, body)


def _build_engine_order(self, grid):
    """Move within each pin group, including disabled providers in Options."""
    app = self.app
    variables = getattr(app, "_mtl_drawer_engine_vars", {})
    grid.grid_columnconfigure(0, weight=1)
    self._role(tk.Label(grid, text="XUAT Cache  ·  Always first", bg=app.theme["bg_panel"],
                        fg=app.theme["fg_muted"]), "fg_muted").grid(row=0, column=0, sticky="w")
    rows = {}

    def move(engine, step):
        drawer.move(app, engine, step, visible_only=False)
        # Order, like card visibility, is saved immediately and independently of provider drafts.
        self._mtl_saved_snapshot_cfg.mtl_engine_order = list(app.mtl_config.mtl_engine_order)
        redraw()

    def redraw():
        cfg = app.mtl_config
        for index, engine in enumerate(drawer.ordered_engines(cfg), 1):
            if engine not in rows:
                continue
            check, arrows = rows[engine]
            prefix = "📌 " if engine in cfg.mtl_pinned_engines else ""
            check.configure(text=prefix + drawer.display_name(engine, cfg))
            check.grid(row=index, column=0, sticky="w", pady=1)
            for col, (step, button) in enumerate(arrows.items(), 1):
                button.grid(row=index, column=col, padx=1)
                button.configure(state="normal" if drawer.neighbor(cfg, engine, step) else "disabled")

    for _, engine in _MTL_TAB_SPECS:
        if engine not in variables:
            continue
        check = ttk.Checkbutton(grid, variable=variables[engine], style="Panel.TCheckbutton",
                                command=lambda e=engine: app._on_mtl_drawer_engine_toggled(e))
        self._track_tooltip(check, engine)
        arrows = {}
        for step, glyph in ((-1, "▲"), (1, "▼")):
            button = ttk.Button(grid, text=glyph, style="Small.TButton", width=2,
                                command=lambda e=engine, s=step: move(e, s))
            self._track_tooltip(button, "Move within this pin group. Order saves immediately.")
            arrows[step] = button
        rows[engine] = check, arrows
    self._mtl_order_refresh = redraw
    if rows:
        redraw()


def _build_mtl_providers_section(self, body: tk.Frame) -> None:
    """Build unified inline MTL engine configuration notebook inside scrollable Options."""
    app = self.app
    if app is None:
        return
    theme = app.theme
    fg_panel = best_contrast_fg(theme["bg_panel"], theme["fg_text"], "#ffffff")
    fg_editor = best_contrast_fg(theme["bg_editor"], theme["fg_text"], "#ffffff")

    saved_cfg = _safe_opt_get(app, "mtl_config", None)
    if not isinstance(saved_cfg, MTLConfig):
        saved_cfg = MTLConfig()
    self._mtl_saved_snapshot_cfg = MTLConfig.from_dict(saved_cfg.to_dict())

    def _split_dpapi(val: str) -> tuple[str, str, bool]:
        raw = val or ""
        if raw.startswith("dpapi:"):
            return "", raw, True
        return raw, "", False

    deepl_disp, self._mtl_preserved_deepl_dpapi, self._mtl_deepl_unresolved = _split_dpapi(saved_cfg.deepl_api_key)
    llm_disp, self._mtl_preserved_llm_dpapi, self._mtl_llm_unresolved = _split_dpapi(saved_cfg.llm_api_key)
    custom_disp, self._mtl_preserved_custom_dpapi, self._mtl_custom_unresolved = _split_dpapi(
        getattr(saved_cfg, "custom_offline_http_token", "")
    )
    self._mtl_custom_token_cleared = False
    self._mtl_llm_system_prompt_draft = getattr(saved_cfg, "llm_system_prompt", DEFAULT_LLM_PROMPT)
    self._mtl_suppress_auto_clear = True

    sec = ttk.LabelFrame(body, text="MTL Engines & Providers", padding=(8, 6))
    sec.pack(fill="x", pady=(8, 6))

    # Shared controls row
    row_shared = self._role(tk.Frame(sec, bg=theme["bg_panel"]), "panel")
    row_shared.pack(fill="x", pady=(0, 4))
    self._role(
        tk.Label(row_shared, text="Active Engine:", bg=theme["bg_panel"], fg=fg_panel, font=("Segoe UI", 9, "bold")),
        "fg_text",
    ).pack(side="left")
    self._mtl_vars["active_engine"] = tk.StringVar(master=self.window, value=saved_cfg.active_engine)
    self._mtl_active_combo = ttk.Combobox(row_shared, state="readonly", width=22)
    self._mtl_active_combo.pack(side="left", padx=(4, 10))
    drawer.bind_selector(self._mtl_active_combo, MTL_ENGINES, self._mtl_vars["active_engine"], saved_cfg)
    self._role(tk.Label(row_shared, text="From:", bg=theme["bg_panel"], fg=theme["fg_muted"]), "fg_muted").pack(side="left")
    self._mtl_vars["src_lang"] = tk.StringVar(master=self.window, value=saved_cfg.src_lang)
    tk.Entry(row_shared, textvariable=self._mtl_vars["src_lang"], width=5, bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid").pack(side="left", padx=(2, 6))
    self._role(tk.Label(row_shared, text="To:", bg=theme["bg_panel"], fg=theme["fg_muted"]), "fg_muted").pack(side="left")
    self._mtl_vars["tgt_lang"] = tk.StringVar(master=self.window, value=saved_cfg.tgt_lang)
    tk.Entry(row_shared, textvariable=self._mtl_vars["tgt_lang"], width=5, bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid").pack(side="left", padx=(2, 10))
    self._role(tk.Label(row_shared, text="Timeout (s):", bg=theme["bg_panel"], fg=theme["fg_muted"]), "fg_muted").pack(side="left")
    self._mtl_vars["timeout_sec"] = tk.StringVar(master=self.window, value=str(saved_cfg.timeout_sec))
    ttk.Spinbox(row_shared, from_=3.0, to=60.0, increment=1.0, textvariable=self._mtl_vars["timeout_sec"], width=5).pack(side="left", padx=(2, 0))

    row_flags = self._role(tk.Frame(sec, bg=theme["bg_panel"]), "panel")
    row_flags.pack(fill="x", pady=(0, 6))
    self._mtl_vars["protect_tags"] = tk.BooleanVar(master=self.window, value=bool(saved_cfg.protect_tags))
    ttk.Checkbutton(
        row_flags,
        text="Shield NGUI / Ruby tags & {playername}",
        variable=self._mtl_vars["protect_tags"],
    ).pack(side="left", padx=(0, 12))
    self._mtl_vars["use_xuat_cache"] = tk.BooleanVar(master=self.window, value=bool(saved_cfg.use_xuat_cache))
    ttk.Checkbutton(
        row_flags,
        text="Use XUAT Cache lookup before external MTL",
        variable=self._mtl_vars["use_xuat_cache"],
    ).pack(side="left")

    nb = ttk.Notebook(sec)
    nb.pack(fill="x", pady=(2, 2))
    self._mtl_engine_notebook = nb
    self._mtl_tab_frames = {}
    for tab_label, _eng_id in _MTL_TAB_SPECS:
        tf = self._role(tk.Frame(nb, bg=theme["bg_panel"], padx=8, pady=8), "panel")
        nb.add(tf, text=tab_label)
        self._mtl_tab_frames[tab_label] = tf
        row = self._role(tk.Frame(tf, bg=theme["bg_panel"]), "panel")
        row.pack(fill="x", pady=(0, 6))
        self._role(tk.Label(row, text="Display Name:", bg=theme["bg_panel"], fg=fg_panel),
                   "fg_text").pack(side="left")
        name = tk.StringVar(master=self.window, value=saved_cfg.mtl_display_names.get(_eng_id, ""))
        self._mtl_vars["name:" + _eng_id] = name
        entry = drawer.name_entry(row, textvariable=name, width=32)
        entry.pack(side="left", padx=4)
        self._track_tooltip(entry, f"Leave blank for {tab_label}. Up to 32 characters.")
        self._track_trace(name, lambda *_: self._sync_mtl_action_bar())

    # Google tab
    tf_g = self._mtl_tab_frames["Google"]
    self._role(
        tk.Label(
            tf_g,
            text="Free Google Translate endpoint (no API key required).",
            bg=theme["bg_panel"],
            fg=theme["fg_muted"],
            anchor="w",
        ),
        "fg_muted",
    ).pack(anchor="w")

    # DeepL tab
    tf_d = self._mtl_tab_frames["DeepL"]
    r_dp = self._role(tk.Frame(tf_d, bg=theme["bg_panel"]), "panel")
    r_dp.pack(fill="x", pady=2)
    self._role(tk.Label(r_dp, text="Auth Key:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
    self._mtl_vars["deepl_api_key"] = tk.StringVar(master=self.window, value=deepl_disp)
    ent_dp = tk.Entry(r_dp, textvariable=self._mtl_vars["deepl_api_key"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid", show="*")
    ent_dp.pack(side="left", fill="x", expand=True, padx=(0, 4))
    self._mtl_vars["show_deepl_key"] = tk.BooleanVar(master=self.window, value=False)
    ttk.Checkbutton(
        r_dp,
        text="Show",
        variable=self._mtl_vars["show_deepl_key"],
        command=lambda: ent_dp.configure(show="" if self._mtl_vars["show_deepl_key"].get() else "*"),
    ).pack(side="left")
    if self._mtl_deepl_unresolved:
        self._role(
            tk.Label(
                tf_d,
                text="Stored DPAPI DeepL key cannot be decrypted here. Enter a new key to replace (existing ciphertext preserved).",
                bg=theme["bg_panel"],
                fg=theme.get("accent_yellow", "#f57c00"),
                font=("Segoe UI", 8),
                anchor="w",
                wraplength=500,
                justify="left",
            ),
            "fg_muted",
        ).pack(anchor="w", pady=(2, 0))
    self._mtl_vars["deepl_use_pro"] = tk.BooleanVar(master=self.window, value=bool(saved_cfg.deepl_use_pro))
    ttk.Checkbutton(
        tf_d,
        text="Use DeepL Pro endpoint (api.deepl.com)",
        variable=self._mtl_vars["deepl_use_pro"],
    ).pack(anchor="w", pady=(4, 0))

    # Local / Sugoi tab
    tf_s = self._mtl_tab_frames["Sugoi"]
    r_s = self._role(tk.Frame(tf_s, bg=theme["bg_panel"]), "panel")
    r_s.pack(fill="x", pady=2)
    self._role(tk.Label(r_s, text="Server URL:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
    self._mtl_vars["local_mtl_url"] = tk.StringVar(master=self.window, value=saved_cfg.local_mtl_url)
    tk.Entry(r_s, textvariable=self._mtl_vars["local_mtl_url"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid").pack(side="left", fill="x", expand=True)
    self._role(
        tk.Label(
            tf_s,
            text="Sugoi v4 / YOJET: http://127.0.0.1:14366 | LibreTranslate: http://127.0.0.1:5000/translate (loopback IP only).",
            bg=theme["bg_panel"],
            fg=theme["fg_muted"],
            font=("Segoe UI", 8),
            anchor="w",
            wraplength=520,
            justify="left",
        ),
        "fg_muted",
    ).pack(anchor="w", pady=(2, 2))
    self._mtl_vars["local_mtl_trusted"] = tk.BooleanVar(
        master=self.window,
        value=bool(saved_cfg.local_mtl_trusted and saved_cfg.local_mtl_trusted_url.strip() == saved_cfg.local_mtl_url.strip()),
    )
    ttk.Checkbutton(
        tf_s,
        text="Trust this loopback endpoint (required S1 consent before Sugoi I/O)",
        variable=self._mtl_vars["local_mtl_trusted"],
    ).pack(anchor="w")

    # Custom HTTP tab
    tf_c = self._mtl_tab_frames["Local"]
    r_c1 = self._role(tk.Frame(tf_c, bg=theme["bg_panel"]), "panel")
    r_c1.pack(fill="x", pady=2)
    self._role(tk.Label(r_c1, text="Endpoint URL:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
    self._mtl_vars["custom_offline_http_url"] = tk.StringVar(
        master=self.window,
        value=getattr(saved_cfg, "custom_offline_http_url", "http://127.0.0.1:8080/translate"),
    )
    tk.Entry(r_c1, textvariable=self._mtl_vars["custom_offline_http_url"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid").pack(side="left", fill="x", expand=True)
    r_c2 = self._role(tk.Frame(tf_c, bg=theme["bg_panel"]), "panel")
    r_c2.pack(fill="x", pady=2)
    self._role(tk.Label(r_c2, text="Bearer Token:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
    self._mtl_vars["custom_offline_http_token"] = tk.StringVar(master=self.window, value=custom_disp)
    ent_ct = tk.Entry(r_c2, textvariable=self._mtl_vars["custom_offline_http_token"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid", show="*")
    ent_ct.pack(side="left", fill="x", expand=True, padx=(0, 4))
    self._mtl_vars["show_custom_token"] = tk.BooleanVar(master=self.window, value=False)
    ttk.Checkbutton(
        r_c2,
        text="Show",
        variable=self._mtl_vars["show_custom_token"],
        command=lambda: ent_ct.configure(show="" if self._mtl_vars["show_custom_token"].get() else "*"),
    ).pack(side="left")
    if self._mtl_custom_unresolved:
        def _clear_custom_dpapi() -> None:
            self._mtl_custom_token_cleared = True
            self._mtl_preserved_custom_dpapi = ""
            self._mtl_custom_unresolved = False
            self._mtl_vars["custom_offline_http_token"].set("")
            self._sync_mtl_action_bar()

        self._mtl_btn_clear_custom_dpapi = ttk.Button(r_c2, text="Clear", style="Small.TButton", command=_clear_custom_dpapi)
        self._mtl_btn_clear_custom_dpapi.pack(side="left", padx=(4, 0))
        self._mtl_lbl_custom_dpapi_warn = self._role(
            tk.Label(
                tf_c,
                text="Stored DPAPI bearer token cannot be decrypted here. Enter a new token or click Clear.",
                bg=theme["bg_panel"],
                fg=theme.get("accent_yellow", "#f57c00"),
                font=("Segoe UI", 8),
                anchor="w",
                wraplength=520,
                justify="left",
            ),
            "fg_muted",
        )
        self._mtl_lbl_custom_dpapi_warn.pack(anchor="w", pady=(2, 0))
    elif sys.platform != "win32":
        self._role(
            tk.Label(
                tf_c,
                text="Non-Windows: bearer token is kept in memory for this session only.",
                bg=theme["bg_panel"],
                fg=theme["fg_muted"],
                font=("Segoe UI", 8),
                anchor="w",
            ),
            "fg_muted",
        ).pack(anchor="w", pady=(2, 0))
    self._mtl_vars["custom_offline_http_trusted"] = tk.BooleanVar(
        master=self.window,
        value=bool(
            getattr(saved_cfg, "custom_offline_http_trusted", False)
            and getattr(saved_cfg, "custom_offline_http_trusted_url", "").strip()
            == getattr(saved_cfg, "custom_offline_http_url", "").strip()
        ),
    )
    ttk.Checkbutton(
        tf_c,
        text="Trust this Custom Offline HTTP loopback endpoint (required S1 consent)",
        variable=self._mtl_vars["custom_offline_http_trusted"],
    ).pack(anchor="w", pady=(4, 0))

    # ATLAS V14 tab
    tf_a = self._mtl_tab_frames["ATLAS V14"]
    r_a1 = self._role(tk.Frame(tf_a, bg=theme["bg_panel"]), "panel")
    r_a1.pack(fill="x", pady=2)
    self._role(tk.Label(r_a1, text="32-bit Python:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
    self._mtl_vars["atlas_python32_path"] = tk.StringVar(master=self.window, value=getattr(saved_cfg, "atlas_python32_path", ""))
    ent_ap = tk.Entry(r_a1, textvariable=self._mtl_vars["atlas_python32_path"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid")
    ent_ap.pack(side="left", fill="x", expand=True, padx=(0, 4))
    ent_ap.bind("<FocusOut>", lambda _e: self._normalize_and_validate_mtl_atlas(apply_norm=True))
    ttk.Button(r_a1, text="Browse...", style="Small.TButton", command=self._on_mtl_browse_atlas_py).pack(side="left")

    r_a2 = self._role(tk.Frame(tf_a, bg=theme["bg_panel"]), "panel")
    r_a2.pack(fill="x", pady=2)
    self._role(tk.Label(r_a2, text="ATLAS Folder:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
    self._mtl_vars["atlas_dll_dir"] = tk.StringVar(master=self.window, value=getattr(saved_cfg, "atlas_dll_dir", ""))
    ent_ad = tk.Entry(r_a2, textvariable=self._mtl_vars["atlas_dll_dir"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid")
    ent_ad.pack(side="left", fill="x", expand=True, padx=(0, 4))
    ent_ad.bind("<FocusOut>", lambda _e: self._normalize_and_validate_mtl_atlas(apply_norm=True))
    ttk.Button(r_a2, text="Browse...", style="Small.TButton", command=self._on_mtl_browse_atlas_dir).pack(side="left", padx=(0, 4))
    self._mtl_atlas_detect_btn = ttk.Button(r_a2, text="Auto-Detect", style="Small.TButton", command=self._on_mtl_atlas_auto_detect)
    self._mtl_atlas_detect_btn.pack(side="left")

    self._mtl_atlas_val_label = self._role(
        tk.Label(
            tf_a,
            text="",
            bg=theme["bg_panel"],
            fg=theme["fg_muted"],
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=520,
        ),
        "fg_muted",
    )
    self._mtl_atlas_val_label.pack(anchor="w", pady=(2, 2))
    cur_atlas_ident = canonical_atlas_identity(
        getattr(saved_cfg, "atlas_python32_path", ""),
        getattr(saved_cfg, "atlas_dll_dir", ""),
    )
    self._mtl_vars["atlas_trusted"] = tk.BooleanVar(
        master=self.window,
        value=bool(
            getattr(saved_cfg, "atlas_trusted", False)
            and cur_atlas_ident
            and getattr(saved_cfg, "atlas_trusted_identity", "").strip() == cur_atlas_ident
        ),
    )
    ttk.Checkbutton(
        tf_a,
        text="Trust and authorize launching this 32-bit ATLAS V14 bridge worker",
        variable=self._mtl_vars["atlas_trusted"],
    ).pack(anchor="w", pady=(2, 2))
    self._role(
        tk.Label(
            tf_a,
            text="Disclosure: Unsandboxed 32-bit Python worker under your Windows user account (stdio pipes, Job Object kill-on-close, 300s idle timeout).",
            bg=theme["bg_panel"],
            fg=theme["fg_muted"],
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=520,
        ),
        "fg_muted",
    ).pack(anchor="w")

    cli = self._mtl_tab_frames["Custom CLI"]
    cli_keys = ("custom_cli_exe", "custom_cli_args", "custom_cli_protocol")
    trust = self._mtl_vars["custom_cli_trusted"] = tk.BooleanVar(
        master=self.window, value=saved_cfg.custom_cli_trusted and bool(config_identity(saved_cfg))
        and saved_cfg.custom_cli_trusted_identity == config_identity(saved_cfg))

    def cli_edit(*_):
        trust.set(False)

    def browse_cli():
        path = filedialog.askopenfilename(parent=self.window, title="Choose a console translator")
        if path:
            self._mtl_vars["custom_cli_exe"].set(path)

    for key, caption in zip(cli_keys, ("Executable", "Arguments (JSON)", "Protocol")):
        row = self._role(tk.Frame(cli, bg=theme["bg_panel"]), "panel")
        row.pack(fill="x", pady=2)
        self._role(tk.Label(row, text=caption, width=17, anchor="w", bg=theme["bg_panel"],
                            fg=fg_panel), "fg_text").pack(side="left")
        var = self._mtl_vars[key] = tk.StringVar(master=self.window, value=getattr(saved_cfg, key))
        if key == "custom_cli_protocol":
            ttk.Combobox(row, values=PROTOCOLS, textvariable=var, state="readonly").pack(side="left")
        else:
            ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True)
            if key == "custom_cli_exe":
                ttk.Button(row, text="Browse…", command=browse_cli).pack(side="left")
        self._track_trace(var, cli_edit)
    self._role(tk.Label(cli, bg=theme["bg_panel"], fg=fg_panel, justify="left", wraplength=460,
                        text='Use [] for no arguments. Arguments are stored in plain text. '
                             'UTF-8 stdin/stdout uses plain text or JSON fields text, src_lang, tgt_lang '
                             'and a single "translation" response. This program runs with your permissions. '
                             'Process containment is not a sandbox.'), "fg_text").pack(anchor="w")
    ttk.Checkbutton(cli, variable=trust, style="Panel.TCheckbutton",
                    text="Trust and run this executable with these arguments and protocol").pack(anchor="w")

    # LLM / OpenAI tab
    tf_l = self._mtl_tab_frames["LLM / OpenAI"]
    r_l1 = self._role(tk.Frame(tf_l, bg=theme["bg_panel"]), "panel")
    r_l1.pack(fill="x", pady=2)
    self._role(tk.Label(r_l1, text="Base URL:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
    self._mtl_vars["llm_base_url"] = tk.StringVar(master=self.window, value=saved_cfg.llm_base_url)
    tk.Entry(r_l1, textvariable=self._mtl_vars["llm_base_url"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid").pack(side="left", fill="x", expand=True)
    r_l2 = self._role(tk.Frame(tf_l, bg=theme["bg_panel"]), "panel")
    r_l2.pack(fill="x", pady=2)
    self._role(tk.Label(r_l2, text="Model:", width=14, anchor="w", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
    self._mtl_vars["llm_model"] = tk.StringVar(master=self.window, value=saved_cfg.llm_model)
    tk.Entry(r_l2, textvariable=self._mtl_vars["llm_model"], width=22, bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid").pack(side="left", padx=(0, 8))
    self._role(tk.Label(r_l2, text="API Key:", bg=theme["bg_panel"], fg=fg_panel), "fg_text").pack(side="left")
    self._mtl_vars["llm_api_key"] = tk.StringVar(master=self.window, value=llm_disp)
    tk.Entry(r_l2, textvariable=self._mtl_vars["llm_api_key"], bg=theme["bg_editor"], fg=fg_editor, bd=1, relief="solid", show="*").pack(side="left", fill="x", expand=True, padx=(4, 0))
    if self._mtl_llm_unresolved:
        self._role(
            tk.Label(
                tf_l,
                text="Stored DPAPI LLM key cannot be decrypted here. Enter a new key to replace (existing ciphertext preserved).",
                bg=theme["bg_panel"],
                fg=theme.get("accent_yellow", "#f57c00"),
                font=("Segoe UI", 8),
                anchor="w",
                wraplength=520,
                justify="left",
            ),
            "fg_muted",
        ).pack(anchor="w", pady=(2, 0))
    r_l3 = self._role(tk.Frame(tf_l, bg=theme["bg_panel"]), "panel")
    r_l3.pack(fill="x", pady=(4, 0))
    ttk.Button(
        r_l3,
        text="Edit LLM System Prompt...",
        style="Small.TButton",
        command=self._on_edit_mtl_llm_prompt,
    ).pack(side="left")
    self._role(
        tk.Label(
            r_l3,
            text="Note: Test Connection sends the configured system prompt.",
            bg=theme["bg_panel"],
            fg=theme["fg_muted"],
            font=("Segoe UI", 8),
            anchor="w",
        ),
        "fg_muted",
    ).pack(side="left", padx=(8, 0))

    self._mtl_last_local_url = self._mtl_vars["local_mtl_url"].get().strip()
    self._mtl_last_custom_url = self._mtl_vars["custom_offline_http_url"].get().strip()
    self._mtl_last_atlas_ident = canonical_atlas_identity(
        self._mtl_vars["atlas_python32_path"].get(),
        self._mtl_vars["atlas_dll_dir"].get(),
    )

    def _on_local_edit(*_a: Any) -> None:
        if self._mtl_suppress_auto_clear or self._closing or not self._mtl_vars:
            return
        cur = self._mtl_vars["local_mtl_url"].get().strip()
        if cur != self._mtl_last_local_url:
            self._mtl_last_local_url = cur
            if self._mtl_vars["local_mtl_trusted"].get():
                self._mtl_vars["local_mtl_trusted"].set(False)
        self._sync_mtl_action_bar()

    def _on_custom_edit(*_a: Any) -> None:
        if self._mtl_suppress_auto_clear or self._closing or not self._mtl_vars:
            return
        cur = self._mtl_vars["custom_offline_http_url"].get().strip()
        if cur != self._mtl_last_custom_url:
            self._mtl_last_custom_url = cur
            if self._mtl_vars["custom_offline_http_trusted"].get():
                self._mtl_vars["custom_offline_http_trusted"].set(False)
        self._sync_mtl_action_bar()

    def _on_custom_tok(*_a: Any) -> None:
        if self._mtl_suppress_auto_clear or self._closing or not self._mtl_vars:
            return
        if self._mtl_vars["custom_offline_http_token"].get().strip():
            self._mtl_custom_token_cleared = False
        self._sync_mtl_action_bar()

    def _on_atlas_edit(*_a: Any) -> None:
        if self._mtl_suppress_auto_clear or self._closing or not self._mtl_vars:
            return
        cur = canonical_atlas_identity(
            self._mtl_vars["atlas_python32_path"].get(),
            self._mtl_vars["atlas_dll_dir"].get(),
        )
        if cur != self._mtl_last_atlas_ident:
            self._mtl_last_atlas_ident = cur
            if self._mtl_vars["atlas_trusted"].get():
                self._mtl_vars["atlas_trusted"].set(False)
        self._schedule_mtl_atlas_validation()
        self._sync_mtl_action_bar()

    self._track_trace(self._mtl_vars["local_mtl_url"], _on_local_edit)
    self._track_trace(self._mtl_vars["custom_offline_http_url"], _on_custom_edit)
    self._track_trace(self._mtl_vars["custom_offline_http_token"], _on_custom_tok)
    self._track_trace(self._mtl_vars["atlas_python32_path"], _on_atlas_edit)
    self._track_trace(self._mtl_vars["atlas_dll_dir"], _on_atlas_edit)
    for key in (
        "active_engine", "src_lang", "tgt_lang", "timeout_sec", "protect_tags", "use_xuat_cache",
        "deepl_api_key", "deepl_use_pro", "local_mtl_trusted", "custom_offline_http_trusted",
        "custom_cli_trusted", "atlas_trusted", "llm_base_url", "llm_model", "llm_api_key",
    ):
        self._track_trace(self._mtl_vars[key], lambda *_a: self._sync_mtl_action_bar())

    nb.bind("<<NotebookTabChanged>>", lambda _e: self._on_mtl_tab_changed())
    init_tab = _MTL_ENGINE_TO_TAB.get(saved_cfg.active_engine)
    if init_tab and init_tab in self._mtl_tab_frames:
        try:
            nb.select(self._mtl_tab_frames[init_tab])
        except Exception:
            pass
    self._mtl_suppress_auto_clear = False
    self._normalize_and_validate_mtl_atlas(apply_norm=False)
    self._sync_mtl_action_bar()


def _on_mtl_tab_changed(self) -> None:
    if self._closing:
        return
    self._mtl_test_seq = int(_safe_opt_get(self, "_mtl_test_seq", 0) or 0) + 1
    self._mtl_test_running = False
    ev = _safe_opt_get(self, "_mtl_test_cancel", None)
    self._mtl_test_cancel = None
    if ev is not None:
        try:
            ev.set()
        except Exception:
            pass
    self._sync_mtl_action_bar()


def _on_edit_mtl_llm_prompt(self) -> None:
    if self._closing or self.window is None:
        return
    def _apply_draft(edited: str) -> None:
        if not self._closing:
            self._mtl_llm_system_prompt_draft = edited
            self._sync_mtl_action_bar()
    AIPromptSettingsDialog(
        self.window,
        draft_prompt=self._mtl_llm_system_prompt_draft,
        on_save_prompt=_apply_draft,
    )


def _on_mtl_browse_atlas_py(self) -> None:
    if self._closing or self.window is None or not self._mtl_vars:
        return
    fd = resolve_legacy_symbol("filedialog", filedialog)
    chosen = fd.askopenfilename(
        parent=self.window,
        title="Select 32-bit Python Executable (python.exe)",
        filetypes=[("Python Executable", "python.exe"), ("Executables", "*.exe"), ("All Files", "*.*")],
    )
    if chosen:
        self._mtl_vars["atlas_python32_path"].set(str(chosen))
        self._normalize_and_validate_mtl_atlas(apply_norm=True)


def _on_mtl_browse_atlas_dir(self) -> None:
    if self._closing or self.window is None or not self._mtl_vars:
        return
    fd = resolve_legacy_symbol("filedialog", filedialog)
    chosen = fd.askdirectory(
        parent=self.window,
        title="Select ATLAS V14 Folder Containing AtleCont.dll",
    )
    if chosen:
        self._mtl_vars["atlas_dll_dir"].set(str(chosen))
        self._normalize_and_validate_mtl_atlas(apply_norm=True)


def _schedule_mtl_atlas_validation(self) -> None:
    win = _safe_opt_get(self, "window", None)
    if self._closing or win is None:
        return
    prev = _safe_opt_get(self, "_mtl_atlas_validate_after_id", None)
    if prev is not None:
        try:
            win.after_cancel(prev)
        except Exception:
            pass
        self._mtl_atlas_validate_after_id = None
    try:
        if win.winfo_exists():
            self._mtl_atlas_validate_after_id = win.after(
                150, lambda: self._normalize_and_validate_mtl_atlas(apply_norm=False)
            )
    except Exception:
        pass


def _normalize_and_validate_mtl_atlas(self, *, apply_norm: bool = True) -> tuple[bool, bool]:
    """Normalize dir -> dir\\python.exe and validate inline; return (valid, identity_changed)."""
    self._mtl_atlas_validate_after_id = None
    if self._closing or not self._mtl_vars:
        return False, False
    raw_py = str(self._mtl_vars["atlas_python32_path"].get() or "")
    raw_dir = str(self._mtl_vars["atlas_dll_dir"].get() or "")
    norm_changed = False
    if apply_norm:
        norm_py, was_norm = normalize_atlas_python_path(raw_py)
        if was_norm and norm_py != raw_py:
            old_ident = canonical_atlas_identity(raw_py, raw_dir)
            new_ident = canonical_atlas_identity(norm_py, raw_dir)
            norm_changed = (old_ident != new_ident)
            self._mtl_vars["atlas_python32_path"].set(norm_py)
            raw_py = norm_py
            if norm_changed and self._mtl_vars["atlas_trusted"].get():
                self._mtl_vars["atlas_trusted"].set(False)
    ok, _norm_py, msg = validate_atlas_draft_inline(raw_py, raw_dir)
    lbl = _safe_opt_get(self, "_mtl_atlas_val_label", None)
    if lbl is not None:
        try:
            if lbl.winfo_exists():
                self._role(lbl, "status_ok" if ok else "fg_muted")
                lbl.configure(text=msg)
                self._refresh_modal_theme()
        except Exception:
            pass
    return ok, norm_changed


def _on_mtl_atlas_auto_detect(self) -> None:
    win = _safe_opt_get(self, "window", None)
    if self._closing or win is None or self._mtl_atlas_detect_running:
        return
    self._mtl_atlas_detect_seq += 1
    seq = self._mtl_atlas_detect_seq
    self._mtl_atlas_detect_running = True
    btn = _safe_opt_get(self, "_mtl_atlas_detect_btn", None)
    if btn is not None:
        try:
            btn.configure(state="disabled")
        except Exception:
            pass
    lbl = _safe_opt_get(self, "_mtl_atlas_val_label", None)
    if lbl is not None:
        try:
            lbl.configure(text="Scanning for 32-bit Python & ATLAS V14...")
        except Exception:
            pass
    result_queue: "queue.Queue[tuple[int, list[str], list[str], str]]" = queue.Queue(maxsize=1)
    threading.Thread(
        target=_run_mtl_atlas_detect_worker,
        args=(result_queue, seq),
        name="MisoraAtlasOptionsDetect",
        daemon=True,
    ).start()

    def _poll() -> None:
        self._mtl_atlas_detect_after_id = None
        if self._closing or seq != self._mtl_atlas_detect_seq or _safe_opt_get(self, "window", None) is None:
            return
        try:
            rseq, py_cands, dir_cands, err = result_queue.get_nowait()
        except queue.Empty:
            try:
                if self.window is not None and self.window.winfo_exists():
                    self._mtl_atlas_detect_after_id = self.window.after(50, _poll)
            except Exception:
                self._mtl_atlas_detect_running = False
            return
        if rseq != seq:
            return
        self._mtl_atlas_detect_running = False
        b = _safe_opt_get(self, "_mtl_atlas_detect_btn", None)
        if b is not None:
            try:
                if b.winfo_exists():
                    b.configure(state="normal")
            except Exception:
                pass
        if err:
            l = _safe_opt_get(self, "_mtl_atlas_val_label", None)
            if l is not None:
                try:
                    self._role(l, "status_error")
                    l.configure(text=f"Auto-Detect failed: {err}")
                except Exception:
                    pass
            return
        if py_cands:
            self._mtl_vars["atlas_python32_path"].set(py_cands[0])
        if dir_cands:
            self._mtl_vars["atlas_dll_dir"].set(dir_cands[0])
        # Strict S1 invariant: Auto-Detect NEVER auto-grants trust.
        if py_cands or dir_cands:
            self._normalize_and_validate_mtl_atlas(apply_norm=True)
            l = _safe_opt_get(self, "_mtl_atlas_val_label", None)
            if l is not None:
                try:
                    l.configure(text=f"{l.cget('text')} Confirm Trust before saving or testing.")
                except Exception:
                    pass
        else:
            l = _safe_opt_get(self, "_mtl_atlas_val_label", None)
            if l is not None:
                try:
                    l.configure(text="No valid 32-bit Python or ATLAS V14 installation detected.")
                except Exception:
                    pass
        self._sync_mtl_action_bar()

    try:
        self._mtl_atlas_detect_after_id = win.after(50, _poll)
    except Exception:
        self._mtl_atlas_detect_running = False


def _build_mtl_draft_config(self) -> MTLConfig:
    app = self.app
    base_cfg = _safe_opt_get(app, "mtl_config", None) if app is not None else None
    if not isinstance(base_cfg, MTLConfig):
        base_cfg = MTLConfig()
    cfg = MTLConfig.from_dict(base_cfg.to_dict())
    names = dict(cfg.mtl_display_names)
    for _, engine in _MTL_TAB_SPECS:
        var = self._mtl_vars.get("name:" + engine)
        if var is not None:
            names[engine] = var.get()
    cfg.mtl_display_names = normalize_display_names(names)
    cfg.active_engine = str(self._mtl_vars["active_engine"].get() or "Google")
    cfg.src_lang = str(self._mtl_vars["src_lang"].get() or "").strip() or "ja"
    cfg.tgt_lang = str(self._mtl_vars["tgt_lang"].get() or "").strip() or "en"

    raw_deepl = str(self._mtl_vars["deepl_api_key"].get() or "").strip()
    cfg.deepl_api_key = (
        self._mtl_preserved_deepl_dpapi if (self._mtl_deepl_unresolved and not raw_deepl) else raw_deepl
    )
    cfg.deepl_use_pro = bool(self._mtl_vars["deepl_use_pro"].get())

    cfg.local_mtl_url = str(self._mtl_vars["local_mtl_url"].get() or "").strip()
    cfg.local_mtl_trusted = bool(self._mtl_vars["local_mtl_trusted"].get()) and bool(cfg.local_mtl_url)
    cfg.local_mtl_trusted_url = cfg.local_mtl_url if cfg.local_mtl_trusted else ""

    cfg.custom_offline_http_url = str(self._mtl_vars["custom_offline_http_url"].get() or "").strip()
    raw_custom_tok = str(self._mtl_vars["custom_offline_http_token"].get() or "").strip()
    if self._mtl_custom_token_cleared and not raw_custom_tok:
        cfg.custom_offline_http_token = ""
    elif self._mtl_custom_unresolved and not raw_custom_tok:
        cfg.custom_offline_http_token = self._mtl_preserved_custom_dpapi
    else:
        cfg.custom_offline_http_token = raw_custom_tok
    cfg.custom_offline_http_trusted = (
        bool(self._mtl_vars["custom_offline_http_trusted"].get()) and bool(cfg.custom_offline_http_url)
    )
    cfg.custom_offline_http_trusted_url = cfg.custom_offline_http_url if cfg.custom_offline_http_trusted else ""

    cfg.atlas_python32_path = str(self._mtl_vars["atlas_python32_path"].get() or "").strip()
    cfg.atlas_dll_dir = str(self._mtl_vars["atlas_dll_dir"].get() or "").strip()
    atlas_ident = canonical_atlas_identity(cfg.atlas_python32_path, cfg.atlas_dll_dir)
    cfg.atlas_trusted = bool(self._mtl_vars["atlas_trusted"].get()) and bool(atlas_ident)
    cfg.atlas_trusted_identity = atlas_ident if cfg.atlas_trusted else ""
    for key in ("custom_cli_exe", "custom_cli_args", "custom_cli_protocol"):
        setattr(cfg, key, self._mtl_vars[key].get())
    cli_identity = config_identity(cfg)
    cfg.custom_cli_trusted = bool(self._mtl_vars["custom_cli_trusted"].get() and cli_identity)
    cfg.custom_cli_trusted_identity = cli_identity if cfg.custom_cli_trusted else ""

    cfg.llm_base_url = str(self._mtl_vars["llm_base_url"].get() or "").strip()
    raw_llm = str(self._mtl_vars["llm_api_key"].get() or "").strip()
    cfg.llm_api_key = self._mtl_preserved_llm_dpapi if (self._mtl_llm_unresolved and not raw_llm) else raw_llm
    cfg.llm_model = str(self._mtl_vars["llm_model"].get() or "").strip() or "qwen2.5:7b"
    cfg.llm_system_prompt = self._mtl_llm_system_prompt_draft

    cfg.protect_tags = bool(self._mtl_vars["protect_tags"].get())
    cfg.use_xuat_cache = bool(self._mtl_vars["use_xuat_cache"].get())
    try:
        cfg.timeout_sec = max(3.0, min(60.0, float(self._mtl_vars["timeout_sec"].get())))
    except Exception:
        cfg.timeout_sec = base_cfg.timeout_sec
    return cfg


def _mtl_has_unsaved_edits(self) -> bool:
    snap = _safe_opt_get(self, "_mtl_saved_snapshot_cfg", None)
    if snap is None or not self._mtl_vars:
        return False
    try:
        return self._build_mtl_draft_config().to_dict(secure=False) != snap.to_dict(secure=False)
    except Exception:
        return True


def _mtl_tab_test_gate_reason(self, tab_engine_id: str) -> Optional[str]:
    """Validate the currently selected engine tab (raw URL pre-strip, all-3 DPAPI, S1 trust)."""
    if not self._mtl_vars:
        return "MTL settings not loaded."
    if tab_engine_id == "DeepL":
        raw_k = str(self._mtl_vars["deepl_api_key"].get() or "").strip()
        if self._mtl_deepl_unresolved and not raw_k:
            return "Stored DeepL DPAPI key cannot be decrypted here. Enter a new key before testing."
    elif tab_engine_id == "Custom Offline CLI":
        draft = self._build_mtl_draft_config()
        if not config_identity(draft):
            return "Choose an executable and enter a JSON array of arguments."
        if not draft.custom_cli_trusted:
            return "Check Trust before testing the Custom CLI."
    elif tab_engine_id == "LLM / OpenAI":
        raw_k = str(self._mtl_vars["llm_api_key"].get() or "").strip()
        if self._mtl_llm_unresolved and not raw_k:
            return "Stored LLM DPAPI key cannot be decrypted here. Enter a new key before testing."
    elif tab_engine_id == "Custom Offline HTTP":
        raw_tok = str(self._mtl_vars["custom_offline_http_token"].get() or "").strip()
        if self._mtl_custom_unresolved and not raw_tok:
            return "Stored Custom Offline HTTP DPAPI token cannot be decrypted here. Enter a new token or click Clear."
        try:
            validate_offline_loopback_url(str(self._mtl_vars["custom_offline_http_url"].get() or ""))
        except ValueError as exc:
            return str(exc)
        if not self._mtl_vars["custom_offline_http_trusted"].get():
            return "Check Trust before testing Custom Offline HTTP."
    elif tab_engine_id == "Local / Sugoi":
        try:
            validate_offline_loopback_url(str(self._mtl_vars["local_mtl_url"].get() or ""))
        except ValueError as exc:
            return str(exc)
        if not self._mtl_vars["local_mtl_trusted"].get():
            return "Check Trust before testing Sugoi."
    elif tab_engine_id == "ATLAS V14 (32-bit Bridge)":
        ok, _norm_py, msg = validate_atlas_draft_inline(
            str(self._mtl_vars["atlas_python32_path"].get() or ""),
            str(self._mtl_vars["atlas_dll_dir"].get() or ""),
        )
        if not ok:
            return msg
        if not self._mtl_vars["atlas_trusted"].get():
            return "Check Trust before testing ATLAS V14."
    return None


def _set_mtl_status(self, text: str, *, role: str = "fg_muted") -> None:
    lbl = _safe_opt_get(self, "_mtl_status_label", None)
    if lbl is None:
        return
    try:
        if lbl.winfo_exists():
            self._role(lbl, role)
            lbl.configure(text=text)
            self._refresh_modal_theme()
    except Exception:
        pass


def _sync_mtl_action_bar(self) -> None:
    if self._closing or not self._mtl_vars:
        return
    btn = _safe_opt_get(self, "_mtl_test_btn", None)
    if btn is None:
        return
    tab_eng = self._current_mtl_tab_engine_id()
    reason = self._mtl_tab_test_gate_reason(tab_eng)
    dirty = self._mtl_has_unsaved_edits()
    try:
        if btn.winfo_exists():
            btn.configure(text="Save & Test" if dirty else "Test Connection")
            btn.configure(state="disabled" if (reason or self._mtl_test_running) else "normal")
    except Exception:
        pass
    if reason:
        self._set_mtl_status(reason, role="fg_muted")
    elif not self._mtl_test_running:
        lbl = _safe_opt_get(self, "_mtl_status_label", None)
        if lbl is not None:
            try:
                cur = str(lbl.cget("text") or "")
                if "Trust" in cur or "DPAPI" in cur or "loopback" in cur.lower() or "required" in cur.lower():
                    self._set_mtl_status(
                        ("LLM probe sends configured system prompt." if tab_eng == "LLM / OpenAI" else ""),
                        role="fg_muted",
                    )
            except Exception:
                pass


def _save_mtl_settings(self) -> bool:
    app = self.app
    if self._closing or app is None or not self._mtl_vars:
        return False
    self._normalize_and_validate_mtl_atlas(apply_norm=True)
    prev_cfg = _safe_opt_get(app, "mtl_config", None)
    if not isinstance(prev_cfg, MTLConfig):
        prev_cfg = MTLConfig()
    draft = self._build_mtl_draft_config()
    ok, _changed = commit_mtl_config_transaction(
        app,
        prev_cfg,
        draft,
        on_persisted=self._cancel_mtl_background_tasks,
    )
    if not ok:
        self._set_mtl_status("Save aborted: preferences could not be written.", role="status_error")
        return False
    self._mtl_saved_snapshot_cfg = MTLConfig.from_dict(draft.to_dict())
    for _, engine in _MTL_TAB_SPECS:
        var = self._mtl_vars.get("name:" + engine)
        if var is not None:
            var.set(draft.mtl_display_names.get(engine, ""))
    combo = _safe_opt_get(self, "_mtl_active_combo", None)
    if combo is not None:
        drawer.configure_selector(combo, MTL_ENGINES, self._mtl_vars["active_engine"], draft)
        self._mtl_order_refresh()
        drawer.sync_cards(app)

    def _sync_dpapi(val: str) -> tuple[str, bool]:
        raw = val or ""
        return (raw, True) if raw.startswith("dpapi:") else ("", False)

    self._mtl_preserved_deepl_dpapi, self._mtl_deepl_unresolved = _sync_dpapi(draft.deepl_api_key)
    self._mtl_preserved_llm_dpapi, self._mtl_llm_unresolved = _sync_dpapi(draft.llm_api_key)
    self._mtl_preserved_custom_dpapi, self._mtl_custom_unresolved = _sync_dpapi(
        getattr(draft, "custom_offline_http_token", "")
    )
    self._mtl_custom_token_cleared = False
    if not self._mtl_custom_unresolved:
        for attr in ("_mtl_btn_clear_custom_dpapi", "_mtl_lbl_custom_dpapi_warn"):
            w = _safe_opt_get(self, attr, None)
            if w is not None:
                try:
                    if w.winfo_exists():
                        w.pack_forget()
                except Exception:
                    pass
    self._set_mtl_status(f"Saved MTL settings ({draft.active_engine}).", role="status_ok")
    self._sync_mtl_action_bar()
    return True


def _on_mtl_save_or_test(self) -> None:
    app = self.app
    win = _safe_opt_get(self, "window", None)
    if self._closing or app is None or win is None or self._mtl_test_running:
        return
    tab_eng = self._current_mtl_tab_engine_id()
    if tab_eng == "ATLAS V14 (32-bit Bridge)":
        _valid, norm_changed = self._normalize_and_validate_mtl_atlas(apply_norm=True)
        if norm_changed:
            self._set_mtl_status(
                "Path normalized to python.exe — confirm Trust explicitly before testing.",
                role="fg_muted",
            )
            self._sync_mtl_action_bar()
            return
    reason = self._mtl_tab_test_gate_reason(tab_eng)
    if reason:
        self._set_mtl_status(reason, role="fg_muted")
        self._sync_mtl_action_bar()
        return
    if self._mtl_has_unsaved_edits():
        if not self._save_mtl_settings():
            return
    # Re-verify after commit (detached clone uses currently selected tab without changing Active Engine).
    committed = _safe_opt_get(app, "mtl_config", None)
    if not isinstance(committed, MTLConfig):
        return
    probe_cfg = MTLConfig.from_dict(committed.to_dict())
    probe_cfg.active_engine = tab_eng
    runtime_ref = _safe_opt_get(app, "_mtl_plugin_runtime", None)
    if tab_eng in OFFLINE_ENGINES:
        if runtime_ref is None:
            self._set_mtl_status(f"{tab_eng} requires an active plugin runtime and saved S1 consent.", role="status_error")
            return
        try:
            runtime_ref.require_consent(tab_eng, probe_cfg)
        except Exception as exc:
            self._set_mtl_status(str(exc), role="status_error")
            return

    self._cancel_mtl_background_tasks()
    self._mtl_test_running = True
    seq = self._mtl_test_seq
    cancel_ev = threading.Event()
    self._mtl_test_cancel = cancel_ev
    result_queue: "queue.Queue[tuple[int, bool, str]]" = queue.Queue(maxsize=1)
    xuat_snap = _safe_opt_get(app, "xuat_entries", None) if tab_eng == xuat_cache.ENGINE else None
    self._sync_mtl_action_bar()
    self._set_mtl_status(f"Testing {tab_eng}...", role="fg_muted")

    threading.Thread(
        target=_run_mtl_test_worker,
        args=(probe_cfg, xuat_snap, runtime_ref, cancel_ev, result_queue, seq),
        name="MisoraMtlOptionsTest",
        daemon=True,
    ).start()

    def _poll() -> None:
        self._mtl_test_after_id = None
        if self._closing or seq != self._mtl_test_seq or _safe_opt_get(self, "window", None) is None:
            return
        try:
            rseq, ok, msg = result_queue.get_nowait()
        except queue.Empty:
            try:
                if self.window is not None and self.window.winfo_exists():
                    self._mtl_test_after_id = self.window.after(50, _poll)
            except Exception:
                self._mtl_test_running = False
            return
        if rseq != seq:
            return
        self._mtl_test_running = False
        self._mtl_test_cancel = None
        self._sync_mtl_action_bar()
        self._set_mtl_status(msg, role="status_ok" if ok else "status_error")

    try:
        self._mtl_test_after_id = win.after(50, _poll)
    except Exception:
        self._mtl_test_running = False
        self._sync_mtl_action_bar()
