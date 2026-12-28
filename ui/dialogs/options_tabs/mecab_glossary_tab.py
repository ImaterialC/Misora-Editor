"""MeCab readings and canonical glossary settings."""

from __future__ import annotations

import queue
import sys
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any, Optional

from core.glossary_v4.desktop import GlossaryConfig
from core.mecab import (
    BACKEND_LABEL_TO_MODE,
    BACKEND_MODE_LABELS,
    BACKEND_MODES,
    NON_SANDBOX_DISCLOSURE,
    READING_LABEL_TO_TARGET,
    READING_TARGET_LABELS,
    READING_TARGETS,
    RENDER_LABEL_TO_STYLE,
    RENDER_STYLE_LABELS,
    RENDER_STYLES,
    RUBY_LABEL_TO_SCOPE,
    RUBY_SCOPE_LABELS,
    RUBY_SCOPES,
    MecabConfig,
    canonical_mecab_identity,
    detect_python_backend,
)
from ui.legacy_seam import resolve_legacy_symbol


def _run_mecab_test_worker(
    runtime_ref: Any,
    cancel_event: threading.Event,
    result_queue: "queue.Queue[tuple[bool, str]]",
) -> None:
    """Pure-Python background worker for Options [ Test ]; captures zero Tk/app references."""
    try:
        ok, msg = runtime_ref.test_configuration(cancel_event=cancel_event)
    except Exception as exc:
        ok, msg = False, str(exc)
    try:
        result_queue.put_nowait((bool(ok), str(msg)))
    except Exception:
        pass


def _committed_mecab_config(app: Any) -> MecabConfig:
    committed = getattr(app, "mecab_config", None) if app is not None else None
    return committed if isinstance(committed, MecabConfig) else MecabConfig()


def _committed_glossary_config(app: Any) -> GlossaryConfig:
    getter = getattr(app, "_get_glossary_config", None)
    if callable(getter):
        return getter()
    committed = getattr(app, "glossary_config", None)
    return committed if isinstance(committed, GlossaryConfig) else GlossaryConfig()


def _build_mecab_section(self, body: tk.Frame) -> None:
    """Build the cohesive MeCab Furigana (Render-Only) settings section inside MTL & XUAT."""
    app = self.app
    if app is None:
        return
    theme = app.theme
    committed = _committed_mecab_config(app)

    frame = ttk.LabelFrame(body, text="MeCab Furigana (Render-Only)", padding=(8, 6))
    frame.pack(fill="x", pady=(10, 6))

    self._mecab_suppress_draft_traces = True
    try:
        self._mecab_vars["backend"] = tk.StringVar(
            master=self.window,
            value=BACKEND_MODE_LABELS.get(committed.backend, BACKEND_MODE_LABELS["auto"]),
        )
        self._mecab_vars["render_style"] = tk.StringVar(
            master=self.window,
            value=RENDER_STYLE_LABELS.get(committed.render_style, RENDER_STYLE_LABELS["ruby"]),
        )
        self._mecab_vars["reading_target"] = tk.StringVar(
            master=self.window,
            value=READING_TARGET_LABELS.get(committed.reading_target, READING_TARGET_LABELS["hiragana"]),
        )
        self._mecab_vars["ruby_scope"] = tk.StringVar(
            master=self.window, value=RUBY_SCOPE_LABELS[committed.ruby_scope],
        )
        self._mecab_vars["wakati"] = tk.BooleanVar(master=self.window, value=committed.wakati)
        self._mecab_vars["exe_path"] = tk.StringVar(master=self.window, value=committed.exe_path)
        self._mecab_vars["dic_dir"] = tk.StringVar(master=self.window, value=committed.dic_dir)
        self._mecab_vars["trusted"] = tk.BooleanVar(master=self.window, value=committed.is_exe_trusted)
    finally:
        self._mecab_suppress_draft_traces = False

    # Row 1: Backend + Python detection badge
    row_be = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
    row_be.pack(fill="x", pady=2)
    self._role(
        tk.Label(row_be, text="Backend:", width=16, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
        "fg_text",
    ).pack(side="left")
    cmb_be = ttk.Combobox(
        row_be,
        textvariable=self._mecab_vars["backend"],
        values=tuple(BACKEND_MODE_LABELS[m] for m in BACKEND_MODES),
        state="readonly",
        width=26,
    )
    cmb_be.pack(side="left", padx=(0, 8))
    self._track_tooltip(cmb_be, "Choose supervised local mecab.exe, Python fallback, or Auto")

    py_ok, py_name = detect_python_backend()
    py_badge_text = f"Python: {py_name} available" if py_ok else "Python: not installed"
    self._role(
        tk.Label(
            row_be,
            text=py_badge_text,
            bg=theme["bg_panel"],
            fg=theme["fg_muted"],
            font=("Segoe UI", 8, "bold" if py_ok else "normal"),
            anchor="w",
        ),
        "status_ok" if py_ok else "fg_muted",
    ).pack(side="left", fill="x", expand=True)

    # Row 2: Render Style + Reading Target
    row_fmt = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
    row_fmt.pack(fill="x", pady=2)
    self._role(
        tk.Label(row_fmt, text="Render Style:", width=16, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
        "fg_text",
    ).pack(side="left")
    cmb_style = ttk.Combobox(
        row_fmt,
        textvariable=self._mecab_vars["render_style"],
        values=tuple(RENDER_STYLE_LABELS[s] for s in RENDER_STYLES),
        state="readonly",
        width=18,
    )
    cmb_style.pack(side="left", padx=(0, 10))
    self._track_tooltip(cmb_style, "Above-Text Ruby (Dialogue + Raw Text) or Inline Parentheses (All Script uses Inline)")

    self._role(
        tk.Label(row_fmt, text="Reading:", anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
        "fg_text",
    ).pack(side="left", padx=(0, 4))
    cmb_target = ttk.Combobox(
        row_fmt,
        textvariable=self._mecab_vars["reading_target"],
        values=tuple(READING_TARGET_LABELS[t] for t in READING_TARGETS),
        state="readonly",
        width=12,
    )
    cmb_target.pack(side="left")
    self._track_tooltip(cmb_target, "Choose None for word spacing without readings")

    row_scope = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
    row_scope.pack(fill="x", pady=2)
    self._role(
        tk.Label(row_scope, text="Ruby Scope:", width=16, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
        "fg_text",
    ).pack(side="left")
    ttk.Combobox(
        row_scope, textvariable=self._mecab_vars["ruby_scope"],
        values=tuple(RUBY_SCOPE_LABELS[s] for s in RUBY_SCOPES), state="readonly", width=32,
    ).pack(side="left")
    ttk.Checkbutton(
        row_scope, text="Word spacing (Wakati)", variable=self._mecab_vars["wakati"],
    ).pack(side="left", padx=(10, 0))

    # Row 3: mecab.exe path
    row_exe = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
    row_exe.pack(fill="x", pady=2)
    self._role(
        tk.Label(row_exe, text="mecab.exe Path:", width=16, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
        "fg_text",
    ).pack(side="left")
    ent_exe = ttk.Entry(row_exe, textvariable=self._mecab_vars["exe_path"])
    ent_exe.pack(side="left", fill="x", expand=True, padx=(0, 4))
    self._track_tooltip(ent_exe, "Absolute non-reparse path to local mecab.exe")
    ttk.Button(
        row_exe, text="Browse...", style="Small.TButton", command=self._on_browse_mecab_exe,
    ).pack(side="left", padx=(0, 4))
    ttk.Button(
        row_exe, text="Clear", style="Small.TButton", command=lambda: self._mecab_vars["exe_path"].set(""),
    ).pack(side="left")

    # Row 4: Dictionary Dir (Optional)
    row_dic = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
    row_dic.pack(fill="x", pady=2)
    self._role(
        tk.Label(row_dic, text="Dictionary Dir:", width=16, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
        "fg_text",
    ).pack(side="left")
    ent_dic = ttk.Entry(row_dic, textvariable=self._mecab_vars["dic_dir"])
    ent_dic.pack(side="left", fill="x", expand=True, padx=(0, 4))
    self._track_tooltip(ent_dic, "Optional dictionary folder containing sys.dic (leave blank to auto-discover mecabrc)")
    ttk.Button(
        row_dic, text="Browse...", style="Small.TButton", command=self._on_browse_mecab_dic,
    ).pack(side="left", padx=(0, 4))
    ttk.Button(
        row_dic, text="Clear", style="Small.TButton", command=lambda: self._mecab_vars["dic_dir"].set(""),
    ).pack(side="left")

    # Row 5: Explicit S1 Opt-In Trust Checkbox
    trust_cb = ttk.Checkbutton(
        frame,
        text="I trust this local mecab.exe & dictionary to run as a supervised background worker (DEC-26)",
        variable=self._mecab_vars["trusted"],
    )
    trust_cb.pack(anchor="w", pady=(6, 2))
    self._mecab_trust_cb = trust_cb
    self._track_tooltip(trust_cb, "Explicit opt-in bound to the exact mecab.exe and dictionary path (DEC-26 S1)")

    # Row 6: Verbatim Non-Sandbox Disclosure
    self._role(
        tk.Label(
            frame,
            text=NON_SANDBOX_DISCLOSURE,
            bg=theme["bg_panel"],
            fg=theme["fg_muted"],
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=540,
        ),
        "fg_muted",
    ).pack(fill="x", pady=(0, 6))

    # Row 7: Save + Save-gated Test + Status label
    row_act = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
    row_act.pack(fill="x", pady=(2, 2))
    self._mecab_save_btn = ttk.Button(
        row_act,
        text="Save MeCab Settings",
        style="Pink.TButton",
        command=self._save_mecab_settings,
    )
    self._mecab_save_btn.pack(side="left", padx=(0, 6))
    self._mecab_test_btn = ttk.Button(
        row_act,
        text="Test",
        style="Small.TButton",
        command=self._test_mecab_settings,
    )
    self._mecab_test_btn.pack(side="left", padx=(0, 8))
    self._track_tooltip(self._mecab_test_btn, "Run a background tokenization probe against the saved MeCab configuration")

    self._mecab_status_label = self._role(
        tk.Label(
            row_act,
            text="",
            bg=theme["bg_panel"],
            fg=theme["fg_muted"],
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=340,
        ),
        "fg_muted",
    )
    self._mecab_status_label.pack(side="left", fill="x", expand=True)

    # Draft traces
    self._track_trace(self._mecab_vars["exe_path"], self._on_mecab_path_draft_edited)
    self._track_trace(self._mecab_vars["dic_dir"], self._on_mecab_path_draft_edited)
    for key in ("backend", "render_style", "reading_target", "ruby_scope", "wakati", "trusted"):
        self._track_trace(self._mecab_vars[key], self._on_mecab_option_draft_changed)

    self._sync_mecab_controls_state()


def _set_mecab_spawn_hold(self, held: bool, *, refresh_on_release: bool = True) -> None:
    app = getattr(self, "app", None)
    rt = getattr(app, "_mecab_runtime", None) if app is not None else None
    if held:
        if not self._mecab_hold_active and rt is not None and callable(getattr(rt, "set_spawn_hold", None)):
            try:
                rt.set_spawn_hold(self._mecab_hold_token, True)
            except Exception:
                pass
            self._mecab_hold_active = True
    else:
        was_active = self._mecab_hold_active
        if was_active and rt is not None and callable(getattr(rt, "set_spawn_hold", None)):
            try:
                rt.set_spawn_hold(self._mecab_hold_token, False)
            except Exception:
                pass
        self._mecab_hold_active = False
        if was_active and refresh_on_release and not getattr(self, "_mecab_closing_from_app", False):
            self._refresh_mecab_surfaces_after_hold_release()


def _refresh_mecab_surfaces_after_hold_release(self) -> None:
    app = getattr(self, "app", None)
    if app is None or getattr(app, "_destroyed", False):
        return
    from ui.live_preview import refresh_mecab
    refresh_mecab(app)
    refresh_raw = getattr(app, "_refresh_raw_text_panel", None)
    if callable(refresh_raw):
        try:
            refresh_raw()
        except Exception:
            pass
    dual = getattr(app, "_dual_view_controller", None)
    if dual is not None and not getattr(dual, "destroyed", False):
        all_script = bool(getattr(getattr(app, "var_continuous_view", None), "get", lambda: False)())
        if getattr(dual, "active", False) and all_script and hasattr(dual, "_sync_pool_cards"):
            try:
                dual._sync_pool_cards()
            except Exception:
                pass


def _set_mecab_status(self, text: str, *, role: str = "fg_muted") -> None:
    lbl = self._mecab_status_label
    if lbl is None:
        return
    try:
        if lbl.winfo_exists():
            self._role(lbl, role)
            lbl.configure(text=text)
            self._refresh_modal_theme()
    except Exception:
        pass


def _build_mecab_candidate_config(self) -> MecabConfig:
    backend = BACKEND_LABEL_TO_MODE.get(str(self._mecab_vars["backend"].get()), "auto")
    render_style = RENDER_LABEL_TO_STYLE.get(str(self._mecab_vars["render_style"].get()), "ruby")
    reading_target = READING_LABEL_TO_TARGET.get(str(self._mecab_vars["reading_target"].get()), "hiragana")
    exe_path = str(self._mecab_vars["exe_path"].get() or "").strip()
    dic_dir = str(self._mecab_vars["dic_dir"].get() or "").strip()
    trusted = bool(self._mecab_vars["trusted"].get())
    cand = MecabConfig(
        backend=backend,
        exe_path=exe_path,
        dic_dir=dic_dir,
        trusted=trusted,
        trusted_identity="",
        render_style=render_style,
        reading_target=reading_target,
        ruby_scope=RUBY_LABEL_TO_SCOPE.get(self._mecab_vars["ruby_scope"].get(), "kanji_only"),
        wakati=bool(self._mecab_vars["wakati"].get()),
    )
    if cand.trusted and cand.current_identity:
        cand.trusted_identity = cand.current_identity
    else:
        cand.trusted = False
        cand.trusted_identity = ""
    return cand


def _mecab_draft_matches_committed(self) -> bool:
    app = getattr(self, "app", None)
    if app is None or not self._mecab_vars:
        return False
    committed = _committed_mecab_config(app)
    return self._build_mecab_candidate_config().to_dict() == committed.to_dict()


def _sync_mecab_controls_state(self) -> None:
    if self._closing or not self._mecab_vars:
        return
    exe_str = str(self._mecab_vars["exe_path"].get() or "").strip()
    trust_cb = self._mecab_trust_cb
    if trust_cb is not None:
        try:
            if trust_cb.winfo_exists():
                trust_cb.configure(state="normal" if exe_str else "disabled")
        except Exception:
            pass

    test_btn = self._mecab_test_btn
    if test_btn is not None:
        committed = _committed_mecab_config(getattr(self, "app", None))
        matches = self._mecab_draft_matches_committed()
        if matches and self._mecab_hold_active:
            self._set_mecab_spawn_hold(False)
        untrusted_exe_only = (committed.backend == "mecab_exe" and not committed.is_exe_trusted)
        can_test = (
            (not self._mecab_test_running)
            and matches
            and (not untrusted_exe_only)
            and (not self._mecab_hold_active)
        )
        try:
            if test_btn.winfo_exists():
                test_btn.configure(state="normal" if can_test else "disabled")
        except Exception:
            pass


def _on_mecab_path_draft_edited(self, *_args: Any) -> None:
    if self._closing or self._mecab_suppress_draft_traces or not self._mecab_vars:
        return
    self._cancel_mecab_test()
    committed = _committed_mecab_config(getattr(self, "app", None))
    draft_exe = str(self._mecab_vars["exe_path"].get() or "").strip()
    draft_dic = str(self._mecab_vars["dic_dir"].get() or "").strip()
    draft_identity = canonical_mecab_identity(draft_exe, draft_dic)
    matches_committed_paths = (
        draft_exe == committed.exe_path.strip()
        and draft_dic == committed.dic_dir.strip()
    )
    restored_trust = bool(
        committed.is_exe_trusted
        and matches_committed_paths
        and draft_identity
        and draft_identity == committed.trusted_identity
    )
    self._mecab_suppress_draft_traces = True
    try:
        self._mecab_vars["trusted"].set(restored_trust)
    finally:
        self._mecab_suppress_draft_traces = False
    if matches_committed_paths or self._mecab_draft_matches_committed():
        self._set_mecab_spawn_hold(False)
        self._sync_mecab_controls_state()
        self._set_mecab_status("", role="fg_muted")
    else:
        self._set_mecab_spawn_hold(True)
        self._sync_mecab_controls_state()
        self._set_mecab_status("Path changed — confirm trust and click Save MeCab Settings.", role="fg_muted")


def _on_mecab_option_draft_changed(self, *_args: Any) -> None:
    if self._closing or self._mecab_suppress_draft_traces or not self._mecab_vars:
        return
    if self._mecab_draft_matches_committed():
        if self._mecab_hold_active:
            self._set_mecab_spawn_hold(False)
            self._set_mecab_status("", role="fg_muted")
    else:
        self._cancel_mecab_test()
    self._sync_mecab_controls_state()


def _on_browse_mecab_exe(self) -> None:
    if self._closing or self.window is None or not self._mecab_vars:
        return
    fd = resolve_legacy_symbol("filedialog", filedialog)
    chosen = fd.askopenfilename(
        parent=self.window,
        title="Select mecab.exe",
        filetypes=[("MeCab Executable", "mecab.exe;*.exe"), ("All Files", "*.*")],
    )
    try:
        if self.window.winfo_exists():
            self.window.lift()
    except Exception:
        pass
    if chosen:
        self._mecab_vars["exe_path"].set(str(chosen))


def _on_browse_mecab_dic(self) -> None:
    if self._closing or self.window is None or not self._mecab_vars:
        return
    fd = resolve_legacy_symbol("filedialog", filedialog)
    chosen = fd.askdirectory(
        parent=self.window,
        title="Select MeCab Dictionary Directory (containing sys.dic)",
    )
    try:
        if self.window.winfo_exists():
            self.window.lift()
    except Exception:
        pass
    if chosen:
        self._mecab_vars["dic_dir"].set(str(chosen))


def _cancel_mecab_test(self) -> None:
    self._mecab_test_seq += 1
    self._mecab_test_running = False
    ev = self._mecab_test_cancel
    self._mecab_test_cancel = None
    if ev is not None:
        try:
            ev.set()
        except Exception:
            pass
    aid = self._mecab_test_after_id
    self._mecab_test_after_id = None
    if aid is not None and self.window is not None:
        try:
            self.window.after_cancel(aid)
        except Exception:
            pass


def _save_mecab_settings(self) -> bool:
    app = getattr(self, "app", None)
    if self._closing or app is None or not self._mecab_vars:
        return False
    self._cancel_mecab_test()
    candidate = self._build_mecab_candidate_config()
    saved = False
    save_fn = getattr(app, "_save_user_prefs", None)
    if callable(save_fn):
        try:
            saved = bool(save_fn(silent=True, mecab_config_override=candidate))
        except Exception:
            saved = False
    if not saved:
        self._set_mecab_status("Save failed — previous MeCab settings preserved.", role="status_error")
        self._sync_mecab_controls_state()
        return False

    app.mecab_config = candidate
    rt = getattr(app, "_mecab_runtime", None)
    if rt is not None and callable(getattr(rt, "sync_from_config", None)):
        rt.sync_from_config(candidate)
    self._set_mecab_spawn_hold(False, refresh_on_release=False)
    on_commit = getattr(app, "_on_mecab_config_committed", None)
    if callable(on_commit):
        on_commit()
    self._sync_mecab_controls_state()
    self._set_mecab_status("MeCab settings saved.", role="status_ok")
    if callable(getattr(app, "show_toast", None)):
        app.show_toast("MeCab furigana settings saved.")
    return True


def _test_mecab_settings(self) -> None:
    app = getattr(self, "app", None)
    if self._closing or app is None or self.window is None or self._mecab_test_running:
        return
    if not self._mecab_draft_matches_committed():
        self._set_mecab_status("Save MeCab Settings before testing.", role="fg_muted")
        self._sync_mecab_controls_state()
        return
    runtime_ref = getattr(app, "_mecab_runtime", None)
    if runtime_ref is None:
        self._set_mecab_status("MeCab runtime unavailable.", role="status_error")
        return

    self._cancel_mecab_test()
    self._mecab_test_running = True
    seq = self._mecab_test_seq
    cancel_event = threading.Event()
    self._mecab_test_cancel = cancel_event
    result_queue: "queue.Queue[tuple[bool, str]]" = queue.Queue(maxsize=1)

    self._sync_mecab_controls_state()
    self._set_mecab_status("Testing MeCab configuration...", role="fg_muted")

    th = threading.Thread(
        target=_run_mecab_test_worker,
        args=(runtime_ref, cancel_event, result_queue),
        name="MisoraMecabOptionsTest",
        daemon=True,
    )
    th.start()

    def _poll_result() -> None:
        self._mecab_test_after_id = None
        if self._closing or seq != self._mecab_test_seq or self.window is None:
            return
        try:
            ok, msg = result_queue.get_nowait()
        except queue.Empty:
            try:
                if self.window.winfo_exists():
                    self._mecab_test_after_id = self.window.after(40, _poll_result)
            except Exception:
                self._mecab_test_running = False
            return
        self._mecab_test_running = False
        self._mecab_test_cancel = None
        self._sync_mecab_controls_state()
        self._set_mecab_status(msg, role="status_ok" if ok else "status_error")

    try:
        self._mecab_test_after_id = self.window.after(40, _poll_result)
    except Exception:
        self._mecab_test_running = False
        self._sync_mecab_controls_state()


def _build_glossary_section(self, body: tk.Frame) -> None:
    """Build the Glossary v4 — Read-Only section inside MTL & XUAT."""
    app = self.app
    if app is None:
        return
    theme = app.theme
    committed = _committed_glossary_config(app)

    frame = ttk.LabelFrame(body, text="Glossary v4 — Read-Only", padding=(8, 6))
    frame.pack(fill="x", pady=(6, 6))

    self._glossary_vars["enabled"] = tk.BooleanVar(master=self.window, value=bool(committed.enabled))
    self._glossary_vars["glossary_dir"] = tk.StringVar(master=self.window, value=str(committed.glossary_dir))

    cb_en = ttk.Checkbutton(
        frame,
        text="Enable Glossary v4",
        variable=self._glossary_vars["enabled"],
    )
    cb_en.pack(anchor="w", pady=(0, 4))
    self._track_tooltip(cb_en, "Validate the local folder on save. Mask story prompts and block unresolved placeholders on save.")

    row_path = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
    row_path.pack(fill="x", pady=2)
    self._role(
        tk.Label(row_path, text="Glossary folder", width=16, anchor="w", bg=theme["bg_panel"], fg=theme["fg_text"]),
        "fg_text",
    ).pack(side="left")
    ent_path = ttk.Entry(row_path, textvariable=self._glossary_vars["glossary_dir"])
    ent_path.pack(side="left", fill="x", expand=True, padx=(0, 4))
    self._track_tooltip(ent_path, "Choose the local folder containing manifest.json and all nine v4 domains. Single JSON files are unsupported.")
    ttk.Button(
        row_path, text="Browse...", style="Small.TButton", command=self._on_browse_glossary_dir,
    ).pack(side="left", padx=(0, 4))
    ttk.Button(
        row_path, text="Clear", style="Small.TButton", command=lambda: self._glossary_vars["glossary_dir"].set(""),
    ).pack(side="left")

    row_act = self._role(tk.Frame(frame, bg=theme["bg_panel"]), "panel")
    row_act.pack(fill="x", pady=(6, 2))
    self._glossary_save_btn = ttk.Button(
        row_act,
        text="Save Glossary Settings",
        style="Pink.TButton",
        command=self._save_glossary_settings,
    )
    self._glossary_save_btn.pack(side="left", padx=(0, 8))

    self._glossary_status_label = self._role(
        tk.Label(
            row_act,
            text="",
            bg=theme["bg_panel"],
            fg=theme["fg_muted"],
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=360,
        ),
        "fg_muted",
    )
    self._glossary_status_label.pack(side="left", fill="x", expand=True)
    self.refresh_glossary_status()


def _on_browse_glossary_dir(self) -> None:
    if self._closing or self.window is None or not self._glossary_vars:
        return
    fd = resolve_legacy_symbol("filedialog", filedialog)
    chosen = fd.askdirectory(
        parent=self.window,
        title="Select the Glossary v4 folder containing manifest.json",
        mustexist=True,
    )
    try:
        if self.window.winfo_exists():
            self.window.lift()
    except Exception:
        pass
    if chosen:
        self._glossary_vars["glossary_dir"].set(str(chosen))


def refresh_glossary_status(self) -> None:
    app = getattr(self, "app", None)
    lbl = self._glossary_status_label
    if self._closing or lbl is None or app is None:
        return
    committed = _committed_glossary_config(app)
    load_status = str(getattr(app, "_glossary_last_load_status", "unchecked"))
    state_str = committed.runtime_state(load_status)
    last_err = str(getattr(app, "_glossary_last_error", "") or "")
    text = f"Status: {state_str}"
    if committed.needs_directory:
        text = "Off — previous path ignored. Choose the folder containing manifest.json."
    if state_str.endswith("(Unavailable)") and last_err:
        text += f" — {last_err}"
    role = "status_error" if load_status == "unavailable" and committed.is_armed else (
        "status_ok" if load_status == "ready" and committed.is_armed else "fg_muted"
    )
    try:
        if lbl.winfo_exists():
            self._role(lbl, role)
            lbl.configure(text=text)
            self._refresh_modal_theme()
    except Exception:
        pass


def _save_glossary_settings(self) -> bool:
    app = getattr(self, "app", None)
    if self._closing or app is None or not self._glossary_vars:
        return False
    candidate = type(_committed_glossary_config(app))(
        enabled=bool(self._glossary_vars["enabled"].get()),
        glossary_dir=str(self._glossary_vars["glossary_dir"].get() or "").strip(),
    )
    commit_fn = getattr(app, "_commit_glossary_config", None)
    if callable(commit_fn):
        ok = bool(commit_fn(candidate, parent=self.window))
    else:
        ok = False
    if not ok:
        committed = _committed_glossary_config(app)
        self._glossary_vars["enabled"].set(bool(committed.enabled))
        self._glossary_vars["glossary_dir"].set(str(committed.glossary_dir))
        return False
    self.refresh_glossary_status()
    return True
