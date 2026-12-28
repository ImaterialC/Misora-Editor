"""Machine translation and AI prompt settings dialogs."""

from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING, Any, Callable, List, Optional, Tuple

from assets.icon import apply_window_icon
from core.mtl_engine import (
    DEFAULT_LLM_PROMPT,
    MTLConfig,
    MTL_ENGINES,
    _call_with_supported_kwargs,
)
from core.mtl_plugins import OFFLINE_ENGINES, canonical_atlas_identity
from core.mtl_plugins.atlas_supervisor import (
    detect_atlas_candidates,
    normalize_atlas_python_path,
    validate_atlas_draft_inline,
)
from core.mtl_plugins.http_transport import validate_offline_loopback_url
from ui import xuat_cache
from ui.dialogs.common import safe_grab_release
from ui.theme_utils import best_contrast_fg

from .mtl_assistant_dialog import (
    _safe_inst_get,
    _resolve_mtl_engine,
    commit_mtl_config_transaction,
)

if TYPE_CHECKING:
    from misora import MisoraApp


def run_atlas_detect_worker(out_queue: queue.Queue, seq: int) -> None:
    """Pure-Python Tk-free background worker for ATLAS V14 candidate discovery."""
    try:
        py_cands, dir_cands = detect_atlas_candidates()
        out_queue.put(("atlas_detect_result", seq, py_cands, dir_cands, ""))
    except Exception as exc:
        out_queue.put(("atlas_detect_result", seq, [], [], str(exc)))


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
