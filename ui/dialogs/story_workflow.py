#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Parented modeless dialog for Option B story translation workflow.

Backed directly by ``core.story_workflow`` so CLI and Tools share one source of truth.
Zero module-scope ``import misora``; resolves legacy host symbols via ``ui.legacy_seam``.
"""
from __future__ import annotations

from collections import Counter
import os
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable, Optional

from assets.icon import THEME, apply_window_icon
from core.story_workflow import (
    DEFAULT_CONFIG_FILENAME,
    STORY_WORKFLOW_ENV_VARS,
    BatchOutcome,
    EpisodeOutcome,
    EpisodeReviewRequired,
    Inventory,
    Story,
    WorkflowPaths,
    install_stories,
    load_misora_config,
    normalize_workflow_config,
    resolve_workflow_paths,
    scan,
    send_stories,
)
from ui.dialogs.common import safe_grab_release
from ui.legacy_seam import resolve_legacy_callable, resolve_legacy_symbol
from ui.theme_utils import (
    _ensure_wcag_fg,
    _wcag_muted_fg,
    best_contrast_fg,
    wcag_relative_luminance,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_STATUS_FILTER_OPTIONS: tuple[str, ...] = (
    "All",
    "Untranslated",
    "Queued",
    "Ready to verify",
    "Installed",
    "Source missing",
    "Broken workpack",
)
_ORIGIN_FILTER_OPTIONS: tuple[str, ...] = ("All", "Global", "Manual", "Misora", "Auto", "Custom", "-")
_SEND_ROUTE_LABELS: tuple[tuple[str, str], ...] = (
    ("Local Agent", "local"),
    ("ZIP", "zip"),
    ("Web (GitHub MCP)", "web"),
)
_INSTALL_ROUTE_LABELS: tuple[tuple[str, Optional[str]], ...] = (
    ("Local", None),
    ("ZIP", "zip"),
    ("Web (GitHub MCP)", "web"),
)
_PATH_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("cdn_root", "CDN Root", "dir"),
    ("translation_root", "Translation Root", "dir"),
    ("manifest", "Manifest (opt.)", "file"),
    ("work_dir", "Work Dir", "dir"),
    ("web_repo_dir", "Web Repo Dir", "dir"),
    ("web_repo", "Web Repo (opt.)", "text"),
)


def _compute_palette(theme: dict[str, str]) -> dict[str, str]:
    """Build WCAG >= 4.5 contrast colors for Light and Dark themes."""
    _best = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
    bg_main = theme.get("bg_dark", "#14141a")
    bg_panel = theme.get("bg_panel", "#1e1e26")
    bg_editor = theme.get("bg_editor", "#181820")
    border = theme.get("border", "#30303e")
    accent = theme.get("misora_pink", "#ff7da7")
    is_light = wcag_relative_luminance(bg_main) >= 0.5

    fg_main = _ensure_wcag_fg(theme.get("fg_text", "#f0f0f5"), bg_main, min_ratio=4.5)
    fg_panel = _ensure_wcag_fg(theme.get("fg_text", "#f0f0f5"), bg_panel, min_ratio=4.5)
    fg_editor = _ensure_wcag_fg(theme.get("fg_text", "#f0f0f5"), bg_editor, min_ratio=4.5)
    fg_muted = _wcag_muted_fg(
        theme.get("fg_muted", "#9898a8"), bg_panel, fg_panel, min_ratio=4.5
    )

    if is_light:
        btn_bg = "#e8e3f2"
        btn_active = "#dcd3ec"
        primary_bg = theme.get("accent_blue", "#3d5afe")
        primary_active = "#304ffe"
        warn_bg = "#fff3e0"
        warn_fg = _ensure_wcag_fg("#8a3b00", warn_bg, min_ratio=4.5)
        err_bg = "#ffebee"
        err_fg = _ensure_wcag_fg("#b71c1c", err_bg, min_ratio=4.5)
        ok_bg = "#eef6f0"
        ok_fg = _ensure_wcag_fg("#1b5e20", ok_bg, min_ratio=4.5)
        ready_bg = "#e8f0fe"
        ready_fg = _ensure_wcag_fg("#174ea6", ready_bg, min_ratio=4.5)
        queued_bg = "#f3e5f5"
        queued_fg = _ensure_wcag_fg("#6a1b9a", queued_bg, min_ratio=4.5)
        muted_row_fg = _wcag_muted_fg("#6b5a88", bg_editor, fg_editor, min_ratio=4.5)
    else:
        btn_bg = "#2b2b38"
        btn_active = "#383848"
        primary_bg = accent
        primary_active = theme.get("misora_pink_active", "#e05a87")
        warn_bg = "#2c2016"
        warn_fg = _ensure_wcag_fg("#ffd180", warn_bg, min_ratio=4.5)
        err_bg = "#331a1e"
        err_fg = _ensure_wcag_fg("#ff9aa2", err_bg, min_ratio=4.5)
        ok_bg = "#192820"
        ok_fg = _ensure_wcag_fg("#9be8b4", ok_bg, min_ratio=4.5)
        ready_bg = "#1a2538"
        ready_fg = _ensure_wcag_fg("#9ec5ff", ready_bg, min_ratio=4.5)
        queued_bg = "#2a1f36"
        queued_fg = _ensure_wcag_fg("#e1bee7", queued_bg, min_ratio=4.5)
        muted_row_fg = _wcag_muted_fg("#9898a8", bg_editor, fg_editor, min_ratio=4.5)

    return {
        "bg_main": bg_main,
        "bg_panel": bg_panel,
        "bg_editor": bg_editor,
        "border": border,
        "accent": accent,
        "fg_main": fg_main,
        "fg_panel": fg_panel,
        "fg_editor": fg_editor,
        "fg_muted": fg_muted,
        "btn_bg": btn_bg,
        "btn_active": btn_active,
        "btn_fg": _best(btn_bg, "#14141a", "#ffffff"),
        "primary_bg": primary_bg,
        "primary_active": primary_active,
        "primary_fg": _best(primary_bg, "#14141a", "#ffffff"),
        "warn_bg": warn_bg,
        "warn_fg": warn_fg,
        "err_bg": err_bg,
        "err_fg": err_fg,
        "ok_bg": ok_bg,
        "ok_fg": ok_fg,
        "ready_bg": ready_bg,
        "ready_fg": ready_fg,
        "queued_bg": queued_bg,
        "queued_fg": queued_fg,
        "muted_row_fg": muted_row_fg,
    }


def _center_on_parent(win: tk.Toplevel, parent: tk.Misc) -> None:
    try:
        win.update_idletasks()
        px = parent.winfo_rootx() + (parent.winfo_width() - win.winfo_width()) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - win.winfo_height()) // 2
        win.geometry(f"+{max(0, px)}+{max(0, py)}")
    except Exception:
        pass


class _StoryReviewConfirmDialog(tk.Toplevel):
    """Explicit operator confirmation modal for flagged or unchanged installs."""

    def __init__(
        self,
        parent: tk.Toplevel,
        review: EpisodeReviewRequired,
        palette: dict[str, str],
        on_decision: Callable[[bool], None],
    ) -> None:
        super().__init__(parent)
        self._on_decision = on_decision
        self._decided = False
        self._palette = palette
        self.title(f"Review Required — Story {review.story_id}")
        self.geometry("680x440")
        self.minsize(540, 340)
        self.transient(parent)
        self.configure(bg=palette["bg_main"])
        try:
            resolve_legacy_callable("apply_window_icon", apply_window_icon)(self)
        except Exception:
            pass

        self.var_ack = tk.BooleanVar(master=self, value=False)
        self._build_ui(review)
        _center_on_parent(self, parent)
        try:
            self.grab_set()
        except Exception:
            pass
        self.protocol("WM_DELETE_WINDOW", self._on_cancel)
        self.bind("<Escape>", lambda _e=None: self._on_cancel())

    def _build_ui(self, review: EpisodeReviewRequired) -> None:
        p = self._palette
        header = tk.Frame(
            self,
            bg=p["warn_bg"],
            padx=12,
            pady=10,
            highlightthickness=1,
            highlightbackground=p["border"],
        )
        header.pack(fill="x", padx=12, pady=(12, 8))

        tk.Label(
            header,
            text=f"Explicit Review Required — Story {review.story_id}",
            bg=p["warn_bg"],
            fg=p["warn_fg"],
            font=("Segoe UI", 11, "bold"),
            anchor="w",
        ).pack(fill="x")

        reasons: list[str] = []
        if review.unchanged:
            reasons.append(f"All {review.dialogue_count} dialogue box(es) are unchanged from the masked source.")
        if review.soft_flag_codes:
            reasons.append(f"Option A soft flags: {', '.join(review.soft_flag_codes)}")
        tk.Label(
            header,
            text="\n".join(reasons) or "Review required before install.",
            bg=p["warn_bg"],
            fg=p["warn_fg"],
            font=("Segoe UI", 9),
            justify="left",
            anchor="w",
            wraplength=620,
        ).pack(fill="x", pady=(4, 0))

        if review.review_sha256:
            digest_row = tk.Frame(self, bg=p["bg_main"])
            digest_row.pack(fill="x", padx=12, pady=(0, 6))
            tk.Label(
                digest_row,
                text="review_sha256:",
                bg=p["bg_main"],
                fg=p["fg_muted"],
                font=("Segoe UI", 9, "bold"),
            ).pack(side="left")
            ent = tk.Entry(
                digest_row,
                bg=p["bg_editor"],
                fg=p["fg_editor"],
                readonlybackground=p["bg_editor"],
                relief="solid",
                bd=1,
                font=("Consolas", 9),
            )
            ent.insert(0, review.review_sha256)
            ent.configure(state="readonly")
            ent.pack(side="left", fill="x", expand=True, padx=(6, 0))

        body = tk.Frame(self, bg=p["bg_panel"], highlightthickness=1, highlightbackground=p["border"])
        body.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        txt = tk.Text(
            body,
            bg=p["bg_editor"],
            fg=p["fg_editor"],
            font=("Consolas", 9),
            wrap="word",
            bd=0,
            padx=8,
            pady=6,
        )
        sb = ttk.Scrollbar(body, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        txt.pack(side="left", fill="both", expand=True)

        lines: list[str] = []
        if review.unchanged:
            lines.append(f"[UNCHANGED] {review.dialogue_count} dialogue box(es) still match source.")
        for flag in review.flags:
            lines.append(f"part {flag.part_index} | {flag.target_id} | {flag.code}: {flag.message}")
        if not lines:
            lines.append(review.message)
        txt.insert("1.0", "\n".join(lines))
        txt.configure(state="disabled")

        ack_frame = tk.Frame(self, bg=p["bg_main"])
        ack_frame.pack(fill="x", padx=12, pady=(0, 8))
        cb = tk.Checkbutton(
            ack_frame,
            text=f"I reviewed these findings and approve installing story {review.story_id}.",
            variable=self.var_ack,
            command=self._sync_approve_state,
            bg=p["bg_main"],
            fg=p["fg_main"],
            activebackground=p["bg_main"],
            activeforeground=p["fg_main"],
            selectcolor=p["bg_editor"],
            font=("Segoe UI", 9),
            anchor="w",
        )
        cb.pack(fill="x")

        btns = tk.Frame(self, bg=p["bg_main"])
        btns.pack(fill="x", padx=12, pady=(0, 12))
        self._btn_approve = tk.Button(
            btns,
            text="Approve & Install",
            command=self._on_approve,
            bg=p["primary_bg"],
            fg=p["primary_fg"],
            activebackground=p["primary_active"],
            activeforeground=p["primary_fg"],
            relief="flat",
            padx=12,
            pady=5,
            font=("Segoe UI", 9, "bold"),
            state="disabled",
            cursor="hand2",
        )
        self._btn_approve.pack(side="right", padx=(8, 0))
        tk.Button(
            btns,
            text="Skip Story",
            command=self._on_cancel,
            bg=p["btn_bg"],
            fg=p["btn_fg"],
            activebackground=p["btn_active"],
            activeforeground=p["btn_fg"],
            relief="flat",
            padx=12,
            pady=5,
            font=("Segoe UI", 9),
            cursor="hand2",
        ).pack(side="right")

    def _sync_approve_state(self) -> None:
        try:
            self._btn_approve.configure(state="normal" if self.var_ack.get() else "disabled")
        except Exception:
            pass

    def _finish(self, approved: bool) -> None:
        if self._decided:
            return
        self._decided = True
        try:
            safe_grab_release(self)
        except Exception:
            pass
        try:
            self.var_ack = None  # type: ignore[assignment]
        except Exception:
            pass
        try:
            if self.winfo_exists():
                self.destroy()
        except Exception:
            pass
        self._on_decision(approved)

    def _on_approve(self) -> None:
        if self.var_ack is not None and self.var_ack.get():
            self._finish(True)

    def _on_cancel(self) -> None:
        self._finish(False)

    def force_close(self) -> None:
        self._finish(False)


class StoryWorkflowDialog(tk.Toplevel):
    """Modeless parented dialog backed directly by ``core.story_workflow``."""

    def __init__(self, parent: Any) -> None:
        super().__init__(parent)
        self._app = parent
        self._closed = False
        self._busy = False
        self._req_seq = 0
        self._active_req_id = 0
        self._worker_queue: "queue.Queue[tuple[int, str, Any]]" = queue.Queue()
        self._poll_job: Optional[str] = None
        self._worker_thread: Optional[threading.Thread] = None
        self._review_dialog: Optional[_StoryReviewConfirmDialog] = None
        self._pending_reviews: list[tuple[EpisodeOutcome, Optional[str], Optional[Path]]] = []
        self._pending_rescan_after_reviews = False

        self._last_inventory: Optional[Inventory] = None
        self._rows_by_id: dict[str, Story] = {}
        self._row_issues: dict[str, str] = {}
        self._visible_ids: list[str] = []
        self._tk_vars: list[tk.Variable] = []
        self._action_widgets: list[Any] = []

        self.title("Story Translation Workflow")
        self.geometry("1020x700")
        self.minsize(780, 540)
        self.transient(parent)

        default_theme = resolve_legacy_symbol("THEME", THEME)
        self._theme = dict(getattr(parent, "theme", None) or default_theme)
        self._palette = _compute_palette(self._theme)
        self.configure(bg=self._palette["bg_main"])
        try:
            resolve_legacy_callable("apply_window_icon", apply_window_icon)(self)
        except Exception:
            pass

        saved_cfg = self._read_saved_config()
        self._path_vars: dict[str, tk.StringVar] = {}
        for key, _label, _kind in _PATH_FIELDS:
            var = tk.StringVar(master=self, value=saved_cfg.get(key, ""))
            self._path_vars[key] = var
            self._tk_vars.append(var)

        self.var_status_filter = tk.StringVar(master=self, value="All")
        self.var_origin_filter = tk.StringVar(master=self, value="All")
        self.var_search = tk.StringVar(master=self, value="")
        self.var_send_route = tk.StringVar(master=self, value=_SEND_ROUTE_LABELS[0][0])
        self.var_install_route = tk.StringVar(master=self, value=_INSTALL_ROUTE_LABELS[0][0])
        self.var_manifest_label = tk.StringVar(master=self, value="Manifest: (not scanned)")
        self.var_summary = tk.StringVar(master=self, value="Ready.")
        self.var_busy = tk.StringVar(master=self, value="Idle")
        self.var_env_note = tk.StringVar(master=self, value="")
        self._tk_vars.extend([
            self.var_status_filter,
            self.var_origin_filter,
            self.var_search,
            self.var_send_route,
            self.var_install_route,
            self.var_manifest_label,
            self.var_summary,
            self.var_busy,
            self.var_env_note,
        ])

        self._paths_visible = False
        self._header_frame: Optional[tk.Frame] = None
        self._paths_frame: Optional[tk.Frame] = None
        self._btn_toggle_paths: Optional[tk.Button] = None
        self.tree: Optional[ttk.Treeview] = None
        self._txt_output: Optional[tk.Text] = None

        self._build_ui()
        self._update_env_note()

        self.protocol("WM_DELETE_WINDOW", lambda: self.close(from_app=False))
        self.bind("<Escape>", self._on_escape)
        _center_on_parent(self, parent)

        paths = self._current_paths()
        if paths.cdn_root is None or paths.translation_root is None:
            self._toggle_paths_panel(force=True)
            self._set_output(
                "Set CDN Root and Translation Root (or define MISORA_CDN_ROOT / "
                "MISORA_TRANSLATION_ROOT), then click Refresh."
            )
            self.var_summary.set("Paths required before scanning.")
        else:
            self._start_scan()

    # ------------------------------------------------------------------
    # Config helpers
    # ------------------------------------------------------------------
    def _read_saved_config(self) -> dict[str, str]:
        return normalize_workflow_config(getattr(self._app, "_story_workflow_config", None))

    def _current_form_config(self) -> dict[str, str]:
        raw = {key: var.get() for key, var in self._path_vars.items()}
        return normalize_workflow_config(raw)

    def _read_raw_config(self) -> dict[str, Any]:
        try:
            return load_misora_config(_REPO_ROOT / DEFAULT_CONFIG_FILENAME)
        except Exception:
            return {}

    def _current_paths(self) -> WorkflowPaths:
        paths, _sources = resolve_workflow_paths(
            self._current_form_config(),
            raw_config=self._read_raw_config(),
            repo_root=_REPO_ROOT,
            allow_auto=True,
        )
        return paths

    def _update_env_note(self) -> None:
        _paths, sources = resolve_workflow_paths(
            self._current_form_config(),
            raw_config=self._read_raw_config(),
            repo_root=_REPO_ROOT,
            allow_auto=True,
        )
        env_keys = [STORY_WORKFLOW_ENV_VARS[k] for k, src in sources.items() if src == "env"]
        auto_keys = [k for k, src in sources.items() if src in ("auto", "default") and k != "output_subdir"]
        unset_req = [
            STORY_WORKFLOW_ENV_VARS[k]
            for k in ("cdn_root", "translation_root")
            if sources.get(k) == "unset"
        ]
        parts: list[str] = []
        if env_keys:
            parts.append(f"Using env: {', '.join(env_keys)}")
        if auto_keys:
            parts.append(f"Auto/default: {', '.join(auto_keys)}")
        if unset_req:
            parts.append(f"Unset required: {', '.join(unset_req)}")
        if not parts:
            parts.append("Empty fields fall back to MISORA_* env vars or auto-discovery.")
        self.var_env_note.set(" | ".join(parts))

    def _on_save_paths(self) -> None:
        cfg = self._current_form_config()
        self._app._story_workflow_config = dict(cfg)
        saver = getattr(self._app, "_save_user_prefs", None)
        ok = False
        if callable(saver):
            try:
                ok = bool(saver(silent=True))
            except TypeError:
                ok = bool(saver())
            except Exception as exc:
                messagebox.showerror("Save Failed", f"Could not save misora_config.json:\n{exc}", parent=self)
                return
        self._update_env_note()
        if ok:
            self._set_output("Saved story workflow paths to local misora_config.json.")
            self.var_busy.set("Paths saved")
        else:
            self._set_output("Updated story workflow paths for this session (config save did not succeed).")

    def _on_clear_saved_paths(self) -> None:
        for var in self._path_vars.values():
            var.set("")
        self._app._story_workflow_config = {}
        saver = getattr(self._app, "_save_user_prefs", None)
        if callable(saver):
            try:
                saver(silent=True)
            except Exception:
                pass
        self._update_env_note()
        self._set_output("Cleared saved paths. Falling back to MISORA_* environment variables.")

    def _browse_path(self, key: str, kind: str) -> None:
        var = self._path_vars[key]
        current = var.get().strip()
        initial_dir = current if current and os.path.isdir(current) else (
            os.path.dirname(current) if current and os.path.exists(os.path.dirname(current)) else ""
        )
        if kind == "dir":
            chosen = filedialog.askdirectory(
                parent=self,
                title=f"Select {key}",
                initialdir=initial_dir or None,
            )
        else:
            chosen = filedialog.askopenfilename(
                parent=self,
                title=f"Select {key}",
                initialdir=initial_dir or None,
            )
        if chosen:
            var.set(chosen)
            self._update_env_note()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        p = self._palette

        # Header
        hdr = tk.Frame(
            self,
            bg=p["bg_panel"],
            padx=12,
            pady=8,
            highlightthickness=1,
            highlightbackground=p["border"],
        )
        hdr.pack(fill="x", padx=10, pady=(10, 6))
        self._header_frame = hdr

        top_row = tk.Frame(hdr, bg=p["bg_panel"])
        top_row.pack(fill="x")
        tk.Label(
            top_row,
            text="Story Translation Workflow",
            bg=p["bg_panel"],
            fg=p["accent"],
            font=("Segoe UI", 12, "bold"),
            anchor="w",
        ).pack(side="left")

        tk.Label(
            top_row,
            textvariable=self.var_busy,
            bg=p["bg_panel"],
            fg=p["fg_muted"],
            font=("Segoe UI", 9, "bold"),
            anchor="e",
        ).pack(side="right", padx=(8, 0))

        self._btn_toggle_paths = tk.Button(
            top_row,
            text="Paths ▸",
            command=self._toggle_paths_panel,
            bg=p["btn_bg"],
            fg=p["btn_fg"],
            activebackground=p["btn_active"],
            activeforeground=p["btn_fg"],
            relief="flat",
            padx=10,
            pady=2,
            font=("Segoe UI", 9),
            cursor="hand2",
        )
        self._btn_toggle_paths.pack(side="right", padx=(8, 8))

        tk.Label(
            hdr,
            textvariable=self.var_manifest_label,
            bg=p["bg_panel"],
            fg=p["fg_muted"],
            font=("Segoe UI", 8),
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        # Collapsible Paths panel
        self._paths_frame = tk.Frame(
            self,
            bg=p["bg_panel"],
            padx=12,
            pady=8,
            highlightthickness=1,
            highlightbackground=p["border"],
        )
        self._paths_frame.columnconfigure(1, weight=1)
        self._paths_frame.columnconfigure(4, weight=1)
        for idx, (key, label, kind) in enumerate(_PATH_FIELDS):
            row = idx // 2
            col_base = (idx % 2) * 3
            tk.Label(
                self._paths_frame,
                text=f"{label}:",
                bg=p["bg_panel"],
                fg=p["fg_panel"],
                font=("Segoe UI", 8, "bold"),
                anchor="w",
            ).grid(row=row, column=col_base, sticky="w", padx=(0 if col_base == 0 else 12, 4), pady=2)

            ent = tk.Entry(
                self._paths_frame,
                textvariable=self._path_vars[key],
                bg=p["bg_editor"],
                fg=p["fg_editor"],
                insertbackground=p["fg_editor"],
                relief="solid",
                bd=1,
                font=("Consolas", 8),
            )
            ent.grid(row=row, column=col_base + 1, sticky="ew", pady=2)
            ent.bind("<FocusOut>", lambda _e=None: self._update_env_note())

            if kind in ("dir", "file"):
                b = tk.Button(
                    self._paths_frame,
                    text="…",
                    width=3,
                    command=lambda k=key, kd=kind: self._browse_path(k, kd),
                    bg=p["btn_bg"],
                    fg=p["btn_fg"],
                    activebackground=p["btn_active"],
                    activeforeground=p["btn_fg"],
                    relief="flat",
                    cursor="hand2",
                )
                b.grid(row=row, column=col_base + 2, padx=(3, 0), pady=2)

        path_footer = tk.Frame(self._paths_frame, bg=p["bg_panel"])
        path_footer.grid(row=3, column=0, columnspan=6, sticky="ew", pady=(6, 0))
        tk.Label(
            path_footer,
            textvariable=self.var_env_note,
            bg=p["bg_panel"],
            fg=p["fg_muted"],
            font=("Segoe UI", 8),
            anchor="w",
        ).pack(side="left", fill="x", expand=True)
        btn_clear_paths = tk.Button(
            path_footer,
            text="Clear Saved",
            command=self._on_clear_saved_paths,
            bg=p["btn_bg"],
            fg=p["btn_fg"],
            activebackground=p["btn_active"],
            activeforeground=p["btn_fg"],
            relief="flat",
            padx=8,
            pady=2,
            font=("Segoe UI", 8),
            cursor="hand2",
        )
        btn_clear_paths.pack(side="right", padx=(6, 0))
        btn_save_paths = tk.Button(
            path_footer,
            text="Save Paths",
            command=self._on_save_paths,
            bg=p["primary_bg"],
            fg=p["primary_fg"],
            activebackground=p["primary_active"],
            activeforeground=p["primary_fg"],
            relief="flat",
            padx=10,
            pady=2,
            font=("Segoe UI", 8, "bold"),
            cursor="hand2",
        )
        btn_save_paths.pack(side="right")

        # Summary + Filters bar
        filt = tk.Frame(self, bg=p["bg_panel"], padx=10, pady=6, highlightthickness=1, highlightbackground=p["border"])
        filt.pack(fill="x", padx=10, pady=(0, 6))

        tk.Label(
            filt,
            textvariable=self.var_summary,
            bg=p["bg_panel"],
            fg=p["fg_panel"],
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
        ).pack(fill="x", pady=(0, 4))

        frow = tk.Frame(filt, bg=p["bg_panel"])
        frow.pack(fill="x")

        tk.Label(frow, text="Status:", bg=p["bg_panel"], fg=p["fg_muted"], font=("Segoe UI", 8)).pack(side="left")
        cb_status = ttk.Combobox(
            frow,
            textvariable=self.var_status_filter,
            values=_STATUS_FILTER_OPTIONS,
            state="readonly",
            width=22,
        )
        cb_status.pack(side="left", padx=(4, 10))
        cb_status.bind("<<ComboboxSelected>>", lambda _e=None: self._apply_filters())

        tk.Label(frow, text="Origin:", bg=p["bg_panel"], fg=p["fg_muted"], font=("Segoe UI", 8)).pack(side="left")
        cb_origin = ttk.Combobox(
            frow,
            textvariable=self.var_origin_filter,
            values=_ORIGIN_FILTER_OPTIONS,
            state="readonly",
            width=10,
        )
        cb_origin.pack(side="left", padx=(4, 10))
        cb_origin.bind("<<ComboboxSelected>>", lambda _e=None: self._apply_filters())

        tk.Label(frow, text="ID / Filter:", bg=p["bg_panel"], fg=p["fg_muted"], font=("Segoe UI", 8)).pack(side="left")
        ent_search = tk.Entry(
            frow,
            textvariable=self.var_search,
            bg=p["bg_editor"],
            fg=p["fg_editor"],
            insertbackground=p["fg_editor"],
            relief="solid",
            bd=1,
            width=18,
            font=("Consolas", 9),
        )
        ent_search.pack(side="left", padx=(4, 10))
        ent_search.bind("<KeyRelease>", lambda _e=None: self._apply_filters())

        btn_refresh = tk.Button(
            frow,
            text="Refresh",
            command=self._on_refresh,
            bg=p["btn_bg"],
            fg=p["btn_fg"],
            activebackground=p["btn_active"],
            activeforeground=p["btn_fg"],
            relief="flat",
            padx=12,
            pady=3,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        btn_refresh.pack(side="right")
        self._action_widgets.append(btn_refresh)

        # Single Treeview table
        table_wrap = tk.Frame(self, bg=p["bg_panel"], highlightthickness=1, highlightbackground=p["border"])
        table_wrap.pack(fill="both", expand=True, padx=10, pady=(0, 6))

        style = ttk.Style(self)
        try:
            style.configure(
                "StoryWorkflow.Treeview",
                background=p["bg_editor"],
                fieldbackground=p["bg_editor"],
                foreground=p["fg_editor"],
                rowheight=22,
            )
            style.configure(
                "StoryWorkflow.Treeview.Heading",
                background=p["bg_panel"],
                foreground=p["fg_panel"],
                font=("Segoe UI", 9, "bold"),
            )
        except Exception:
            pass

        self.tree = ttk.Treeview(
            table_wrap,
            columns=("id", "status", "origin", "detail"),
            show="headings",
            selectmode="extended",
            style="StoryWorkflow.Treeview",
        )
        self.tree.heading("id", text="ID", anchor="w")
        self.tree.heading("status", text="Status", anchor="w")
        self.tree.heading("origin", text="Origin", anchor="w")
        self.tree.heading("detail", text="CDN / Parts or issue", anchor="w")

        self.tree.column("id", width=95, minwidth=80, stretch=False, anchor="w")
        self.tree.column("status", width=190, minwidth=130, stretch=False, anchor="w")
        self.tree.column("origin", width=90, minwidth=70, stretch=False, anchor="w")
        self.tree.column("detail", width=560, minwidth=240, stretch=True, anchor="w")

        self.tree.tag_configure("global", foreground=p["muted_row_fg"])
        self.tree.tag_configure("installed", background=p["ok_bg"], foreground=p["ok_fg"])
        self.tree.tag_configure("ready", background=p["ready_bg"], foreground=p["ready_fg"])
        self.tree.tag_configure("queued", background=p["queued_bg"], foreground=p["queued_fg"])
        self.tree.tag_configure("broken", background=p["err_bg"], foreground=p["err_fg"])
        self.tree.tag_configure("issue", background=p["warn_bg"], foreground=p["warn_fg"])
        self.tree.tag_configure("missing", foreground=p["muted_row_fg"])

        ysb = ttk.Scrollbar(table_wrap, orient="vertical", command=self.tree.yview)
        xsb = ttk.Scrollbar(table_wrap, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        ysb.pack(side="right", fill="y")
        xsb.pack(side="bottom", fill="x")
        self.tree.pack(side="left", fill="both", expand=True)

        # Action Bar
        actions = tk.Frame(self, bg=p["bg_panel"], padx=10, pady=8, highlightthickness=1, highlightbackground=p["border"])
        actions.pack(fill="x", padx=10, pady=(0, 6))

        send_grp = tk.Frame(actions, bg=p["bg_panel"])
        send_grp.pack(side="left")
        tk.Label(send_grp, text="Send via:", bg=p["bg_panel"], fg=p["fg_muted"], font=("Segoe UI", 9)).pack(side="left")
        cb_send = ttk.Combobox(
            send_grp,
            textvariable=self.var_send_route,
            values=[lbl for lbl, _ in _SEND_ROUTE_LABELS],
            state="readonly",
            width=18,
        )
        cb_send.pack(side="left", padx=(4, 6))
        btn_send = tk.Button(
            send_grp,
            text="Send Selected",
            command=self._on_send,
            bg=p["primary_bg"],
            fg=p["primary_fg"],
            activebackground=p["primary_active"],
            activeforeground=p["primary_fg"],
            relief="flat",
            padx=12,
            pady=4,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        btn_send.pack(side="left")
        self._action_widgets.extend([cb_send, btn_send])

        inst_grp = tk.Frame(actions, bg=p["bg_panel"])
        inst_grp.pack(side="right")
        tk.Label(inst_grp, text="Install from:", bg=p["bg_panel"], fg=p["fg_muted"], font=("Segoe UI", 9)).pack(side="left")
        cb_inst = ttk.Combobox(
            inst_grp,
            textvariable=self.var_install_route,
            values=[lbl for lbl, _ in _INSTALL_ROUTE_LABELS],
            state="readonly",
            width=18,
        )
        cb_inst.pack(side="left", padx=(4, 6))
        btn_install = tk.Button(
            inst_grp,
            text="Verify & Install",
            command=self._on_install,
            bg=p["btn_bg"],
            fg=p["btn_fg"],
            activebackground=p["btn_active"],
            activeforeground=p["btn_fg"],
            relief="flat",
            padx=12,
            pady=4,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        btn_install.pack(side="left")
        self._action_widgets.extend([cb_inst, btn_install])

        # Output / Worker instructions
        out_hdr = tk.Frame(self, bg=p["bg_main"])
        out_hdr.pack(fill="x", padx=10)
        tk.Label(
            out_hdr,
            text="Worker Instructions / Output",
            bg=p["bg_main"],
            fg=p["fg_muted"],
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        ).pack(side="left")
        tk.Button(
            out_hdr,
            text="Copy Instructions",
            command=self._on_copy_output,
            bg=p["btn_bg"],
            fg=p["btn_fg"],
            activebackground=p["btn_active"],
            activeforeground=p["btn_fg"],
            relief="flat",
            padx=8,
            pady=1,
            font=("Segoe UI", 8),
            cursor="hand2",
        ).pack(side="right", pady=(0, 2))

        out_wrap = tk.Frame(self, bg=p["bg_panel"], highlightthickness=1, highlightbackground=p["border"])
        out_wrap.pack(fill="x", padx=10, pady=(2, 10))
        self._txt_output = tk.Text(
            out_wrap,
            height=7,
            bg=p["bg_editor"],
            fg=p["fg_editor"],
            font=("Consolas", 8),
            wrap="word",
            bd=0,
            padx=8,
            pady=5,
        )
        out_sb = ttk.Scrollbar(out_wrap, orient="vertical", command=self._txt_output.yview)
        self._txt_output.configure(yscrollcommand=out_sb.set)
        out_sb.pack(side="right", fill="y")
        self._txt_output.pack(side="left", fill="both", expand=True)
        self._txt_output.configure(state="disabled")

    def _toggle_paths_panel(self, force: Optional[bool] = None) -> None:
        if self._paths_frame is None or self._btn_toggle_paths is None:
            return
        target = (not self._paths_visible) if force is None else bool(force)
        if target == self._paths_visible:
            return
        self._paths_visible = target
        if target:
            if self._header_frame is not None:
                self._paths_frame.pack(fill="x", padx=10, pady=(0, 6), after=self._header_frame)
            else:
                self._paths_frame.pack(fill="x", padx=10, pady=(0, 6))
            self._btn_toggle_paths.configure(text="Paths ▾")
        else:
            self._paths_frame.pack_forget()
            self._btn_toggle_paths.configure(text="Paths ▸")

    def _set_output(self, text: str) -> None:
        if self._txt_output is None or self._closed:
            return
        try:
            self._txt_output.configure(state="normal")
            self._txt_output.delete("1.0", "end")
            self._txt_output.insert("1.0", text)
            self._txt_output.configure(state="disabled")
        except Exception:
            pass

    def _on_copy_output(self) -> None:
        if self._txt_output is None or self._closed:
            return
        try:
            text = self._txt_output.get("1.0", "end-1c")
            if not text:
                return
            self.clipboard_clear()
            self.clipboard_append(text)
            self.var_busy.set("Copied instructions")
        except Exception:
            pass

    def _set_busy(self, busy: bool, label: str = "") -> None:
        self._busy = busy
        for widget in self._action_widgets:
            try:
                if busy:
                    widget.configure(state="disabled")
                elif isinstance(widget, ttk.Combobox):
                    widget.configure(state="readonly")
                else:
                    widget.configure(state="normal")
            except Exception:
                pass
        if label:
            self.var_busy.set(label)
        elif not busy:
            self.var_busy.set("Idle")

    # ------------------------------------------------------------------
    # Filtering & Table updates
    # ------------------------------------------------------------------
    def _row_display_detail(self, row: Story) -> str:
        cdn_tag = "present" if row.source_available else "missing"
        base = f"CDN: {cdn_tag}"
        if row.detail:
            base = f"{base} | {row.detail}"
        issue = self._row_issues.get(row.story_id, "")
        if issue:
            return f"{base} | {issue}" if base else issue
        return base

    def _row_tag(self, row: Story) -> tuple[str, ...]:
        if row.story_id in self._row_issues:
            return ("issue",)
        if row.origin == "Global":
            return ("global",)
        if row.status == "Installed":
            return ("installed",)
        if row.status == "Ready to verify":
            return ("ready",)
        if row.status == "Queued":
            return ("queued",)
        if row.status == "Broken workpack":
            return ("broken",)
        if row.status == "Source missing":
            return ("missing",)
        return ()

    def _update_summary_label(self) -> None:
        inv = self._last_inventory
        if inv is None:
            return
        counts = Counter(r.status for r in inv.rows)
        local_src = sum(r.source_available for r in inv.rows)
        shown = len(self._visible_ids)
        parts = [
            f"Showing {shown}/{len(inv.rows)}",
            f"Local CDN: {local_src}",
            f"Untranslated: {counts['Untranslated']}",
            f"Queued: {counts['Queued']}",
            f"Ready: {counts['Ready to verify']}",
            f"Installed: {counts['Installed']}",
            f"Missing: {counts['Source missing']}",
        ]
        if inv.duplicate_count:
            parts.append(f"Duplicates: {inv.duplicate_count}")
        if inv.zero_byte_warnings:
            parts.append(f"0-byte: {len(inv.zero_byte_warnings)}")
        if counts["Broken workpack"]:
            parts.append(f"Broken: {counts['Broken workpack']}")
        if inv.work_dir is None:
            parts.append("(Work Dir unset)")
        self.var_summary.set(" | ".join(parts))

    def _apply_filters(self) -> None:
        if self.tree is None or self._closed:
            return
        inv = self._last_inventory
        if inv is None:
            return
        status_f = self.var_status_filter.get()
        origin_f = self.var_origin_filter.get()
        query = self.var_search.get().strip().lower()

        selected_before = set(self.tree.selection())
        existing = self.tree.get_children()
        if existing:
            self.tree.delete(*existing)

        visible: list[str] = []
        to_reselect: list[str] = []
        for row in inv.rows:
            if status_f != "All" and row.status != status_f:
                continue
            if origin_f != "All" and row.origin != origin_f:
                continue
            detail_text = self._row_display_detail(row)
            if query and query not in row.story_id.lower() and query not in detail_text.lower():
                continue
            self.tree.insert(
                "",
                "end",
                iid=row.story_id,
                values=(row.story_id, row.status, row.origin, detail_text),
                tags=self._row_tag(row),
            )
            visible.append(row.story_id)
            if row.story_id in selected_before:
                to_reselect.append(row.story_id)
        self._visible_ids = visible
        if to_reselect:
            try:
                self.tree.selection_set(to_reselect)
            except Exception:
                pass
        self._update_summary_label()

    def _patch_row_in_tree(self, sid: str, status: Optional[str] = None, origin: Optional[str] = None) -> None:
        if self.tree is None or self._closed:
            return
        row = self._rows_by_id.get(sid)
        if row is not None and (status is not None or origin is not None):
            row = Story(
                story_id=row.story_id,
                status=status if status is not None else row.status,
                origin=origin if origin is not None else row.origin,
                source_available=row.source_available,
                detail=row.detail,
            )
            self._rows_by_id[sid] = row
        if row is not None and self.tree.exists(sid):
            self.tree.item(
                sid,
                values=(row.story_id, row.status, row.origin, self._row_display_detail(row)),
                tags=self._row_tag(row),
            )

    def _selected_ids(self) -> tuple[str, ...]:
        if self.tree is None:
            return ()
        return tuple(str(iid) for iid in self.tree.selection())

    # ------------------------------------------------------------------
    # Background worker + queue polling
    # ------------------------------------------------------------------
    def _spawn_worker(self, kind: str, fn: Callable[[], Any], busy_label: str) -> None:
        if self._closed or self._busy:
            return
        self._req_seq += 1
        req_id = self._req_seq
        self._active_req_id = req_id
        self._set_busy(True, busy_label)

        def _runner() -> None:
            try:
                result = fn()
                self._worker_queue.put((req_id, kind, ("ok", result)))
            except Exception as exc:
                self._worker_queue.put((req_id, kind, ("err", str(exc))))

        thread = threading.Thread(target=_runner, name=f"misora-story-{kind}", daemon=True)
        self._worker_thread = thread
        thread.start()
        self._ensure_poll()

    def _ensure_poll(self) -> None:
        if self._closed or self._poll_job is not None:
            return
        try:
            if self.winfo_exists():
                self._poll_job = self.after(50, self._poll_queue)
        except Exception:
            self._poll_job = None

    def _poll_queue(self) -> None:
        self._poll_job = None
        if self._closed:
            return
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return

        drained = False
        while True:
            try:
                req_id, kind, (state, payload) = self._worker_queue.get_nowait()
            except queue.Empty:
                break
            if req_id != self._active_req_id:
                continue
            drained = True
            self._set_busy(False)
            if state == "err":
                self._handle_error(kind, str(payload))
            elif kind == "scan":
                self._handle_scan_ok(payload)
            elif kind == "send":
                self._handle_send_ok(payload)
            elif kind == "install":
                self._handle_install_ok(payload, is_review_retry=False)
            elif kind == "install_review":
                self._handle_install_ok(payload, is_review_retry=True)

        if self._busy and not drained and not self._closed:
            self._ensure_poll()

    # ------------------------------------------------------------------
    # Handlers & actions
    # ------------------------------------------------------------------
    def _on_refresh(self) -> None:
        self._row_issues.clear()
        self._start_scan()

    def _start_scan(self) -> None:
        paths = self._current_paths()
        self._update_env_note()
        if paths.cdn_root is None or paths.translation_root is None:
            self._toggle_paths_panel(force=True)
            self._set_output(
                "Set CDN Root and Translation Root (or MISORA_CDN_ROOT / MISORA_TRANSLATION_ROOT) "
                "before scanning."
            )
            self.var_summary.set("Paths required before scanning.")
            return
        cdn_root = paths.cdn_root
        translation_root = paths.translation_root
        manifest = paths.manifest
        work_dir = paths.work_dir
        output_subdir = paths.output_subdir
        self._spawn_worker(
            "scan",
            lambda: scan(
                cdn_root,
                translation_root,
                manifest=manifest,
                work_dir=work_dir,
                output_subdir=output_subdir,
            ),
            "Scanning…",
        )

    def _selected_send_route(self) -> str:
        chosen = self.var_send_route.get()
        for label, value in _SEND_ROUTE_LABELS:
            if label == chosen:
                return value
        return "local"

    def _selected_install_route(self) -> Optional[str]:
        chosen = self.var_install_route.get()
        for label, value in _INSTALL_ROUTE_LABELS:
            if label == chosen:
                return value
        return None

    def _on_send(self) -> None:
        sids = self._selected_ids()
        if not sids:
            self._set_output("Select one or more stories in the table first.")
            return
        paths = self._current_paths()
        if paths.cdn_root is None or paths.translation_root is None or paths.work_dir is None:
            self._toggle_paths_panel(force=True)
            self._set_output("Set CDN Root, Translation Root, and Work Dir before sending.")
            return
        via = self._selected_send_route()
        if via == "web" and paths.web_repo_dir is None:
            self._toggle_paths_panel(force=True)
            self._set_output("Set Web Repo Dir (or MISORA_STORY_WEB_DIR) for Web (GitHub MCP).")
            return
        zip_out: Optional[Path] = None
        if via == "zip":
            default_dir = paths.work_dir / "zips"
            default_name = f"{sids[0]}.prompts.zip" if len(sids) == 1 else f"{sids[0]}_{len(sids)}ep.prompts.zip"
            chosen = filedialog.asksaveasfilename(
                parent=self,
                title="Save Prompt ZIP",
                initialdir=str(default_dir if default_dir.is_dir() else paths.work_dir),
                initialfile=default_name,
                defaultextension=".zip",
                filetypes=[("ZIP archives", "*.zip")],
            )
            if not chosen:
                return
            zip_out = Path(chosen)
        self._spawn_worker(
            "send",
            lambda: send_stories(paths, sids, via=via, zip_out=zip_out),
            f"Sending ({via})…",
        )

    def _on_install(self) -> None:
        sids = self._selected_ids()
        if not sids:
            self._set_output("Select one or more stories in the table first.")
            return
        paths = self._current_paths()
        if paths.cdn_root is None or paths.translation_root is None or paths.work_dir is None:
            self._toggle_paths_panel(force=True)
            self._set_output("Set CDN Root, Translation Root, and Work Dir before installing.")
            return
        via = self._selected_install_route()
        zip_path: Optional[Path] = None
        if via == "zip":
            chosen = filedialog.askopenfilename(
                parent=self,
                title="Select Returned Response ZIP",
                initialdir=str(paths.work_dir if paths.work_dir.is_dir() else paths.translation_root),
                filetypes=[("ZIP archives", "*.zip")],
            )
            if not chosen:
                return
            zip_path = Path(chosen)
            via = None
        elif via == "web" and paths.web_repo_dir is None:
            self._toggle_paths_panel(force=True)
            self._set_output("Set Web Repo Dir (or MISORA_STORY_WEB_DIR) for Web (GitHub MCP).")
            return
        self._spawn_worker(
            "install",
            lambda: install_stories(paths, sids, via=via, zip_path=zip_path),
            "Verifying & Installing…",
        )

    def _handle_error(self, kind: str, message: str) -> None:
        self.var_busy.set(f"{kind} failed")
        self._set_output(f"Cannot {kind}: {message}")
        if kind == "scan":
            self.var_summary.set(f"Scan failed: {message}")

    def _handle_scan_ok(self, inventory: Inventory) -> None:
        self._last_inventory = inventory
        self._rows_by_id = {row.story_id: row for row in inventory.rows}
        self.var_manifest_label.set(f"Manifest: {inventory.manifest}")
        self._apply_filters()
        broken = sum(r.status == "Broken workpack" for r in inventory.rows)
        if broken:
            self.var_busy.set(f"Scanned ({broken} broken)")
        else:
            self.var_busy.set("Scanned")

    def _handle_send_ok(self, outcome: BatchOutcome) -> None:
        lines: list[str] = []
        mutated = False
        if outcome.error:
            lines.append(f"ERROR: {outcome.error}")
        for item in outcome.outcomes:
            lines.append(f"{item.story_id} [{item.status}]: {item.message}")
            if item.status in ("exported", "reused", "published"):
                self._row_issues.pop(item.story_id, None)
                mutated = True
                if item.status == "exported":
                    self._patch_row_in_tree(item.story_id, status="Queued")
                else:
                    self._patch_row_in_tree(item.story_id)
            elif item.status in ("error", "skipped"):
                self._row_issues[item.story_id] = item.message
                self._patch_row_in_tree(item.story_id)
        if outcome.instructions:
            if lines:
                lines.append("")
            lines.append(outcome.instructions)
        self._set_output("\n".join(lines) or "Done.")
        self.var_busy.set("Send completed with errors" if outcome.has_failure else "Send completed")
        if mutated:
            self._start_scan()

    def _handle_install_ok(self, outcome: BatchOutcome, *, is_review_retry: bool) -> None:
        lines: list[str] = []
        mutated = False
        new_reviews: list[tuple[EpisodeOutcome, Optional[str], Optional[Path]]] = []
        if outcome.error:
            lines.append(f"ERROR: {outcome.error}")
        for item in outcome.outcomes:
            lines.append(f"{item.story_id} [{item.status}]: {item.message}")
            if item.status == "installed":
                self._row_issues.pop(item.story_id, None)
                mutated = True
                self._patch_row_in_tree(item.story_id, status="Installed", origin="Misora")
            elif item.status == "review_required" and item.review is not None:
                self._row_issues[item.story_id] = item.detail or "Review required"
                self._patch_row_in_tree(item.story_id)
                if not is_review_retry:
                    new_reviews.append((item, outcome.via, outcome.zip_path))
            elif item.status in ("error", "skipped"):
                self._row_issues[item.story_id] = item.message
                self._patch_row_in_tree(item.story_id)
        self._set_output("\n".join(lines) or "Done.")
        self.var_busy.set("Install finished (review/errors)" if outcome.has_failure else "Install complete")

        if new_reviews:
            self._pending_reviews.extend(new_reviews)
            self._pending_rescan_after_reviews = self._pending_rescan_after_reviews or mutated
            self._open_next_review()
            return
        if is_review_retry and self._pending_reviews:
            self._pending_rescan_after_reviews = self._pending_rescan_after_reviews or mutated
            self._open_next_review()
            return
        should_rescan = mutated or self._pending_rescan_after_reviews
        self._pending_rescan_after_reviews = False
        if should_rescan:
            self._start_scan()

    def _open_next_review(self) -> None:
        if self._closed or self._review_dialog is not None or not self._pending_reviews:
            if not self._pending_reviews and self._pending_rescan_after_reviews and not self._closed:
                self._pending_rescan_after_reviews = False
                self._start_scan()
            return
        item, _via, _zip_path = self._pending_reviews.pop(0)
        review = item.review
        if review is None:
            self._open_next_review()
            return

        def _on_decision(approved: bool) -> None:
            self._review_dialog = None
            if self._closed:
                return
            if not approved:
                self._row_issues[item.story_id] = "Review skipped by user"
                self._patch_row_in_tree(item.story_id)
                self._open_next_review()
                return
            # Re-verify & install locally (ZIP/Web answers were already imported into the workpack).
            paths = self._current_paths()
            sid = item.story_id
            allow_unchanged = bool(review.unchanged)
            codes = review.soft_flag_codes
            digest = review.review_sha256
            self._spawn_worker(
                "install_review",
                lambda: install_stories(
                    paths,
                    (sid,),
                    via=None,
                    allow_unchanged=allow_unchanged,
                    accept_soft_flag_codes=codes,
                    review_sha256=digest,
                ),
                f"Installing reviewed {sid}…",
            )

        self._review_dialog = _StoryReviewConfirmDialog(self, review, self._palette, _on_decision)

    def _on_escape(self, _event: Any = None) -> None:
        if self._review_dialog is None:
            self.close(from_app=False)

    # ------------------------------------------------------------------
    # Teardown
    # ------------------------------------------------------------------
    def close(self, *, from_app: bool = False) -> None:
        """Idempotently cancel polling, detach refs, and destroy this dialog."""
        if self._closed:
            return
        self._closed = True
        self._pending_reviews.clear()
        self._pending_rescan_after_reviews = False

        if self._poll_job is not None:
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None

        review_dlg = self._review_dialog
        self._review_dialog = None
        if review_dlg is not None:
            try:
                review_dlg.force_close()
            except Exception:
                pass

        if getattr(self._app, "_story_workflow_dialog", None) is self:
            try:
                self._app._story_workflow_dialog = None
            except Exception:
                pass

        try:
            if self.winfo_exists():
                self.destroy()
        except Exception:
            pass

        self._tk_vars.clear()
        self._path_vars.clear()
        self._action_widgets.clear()
        self._rows_by_id.clear()
        self._row_issues.clear()
        self._visible_ids.clear()
        self._last_inventory = None
        for attr in (
            "var_status_filter",
            "var_origin_filter",
            "var_search",
            "var_send_route",
            "var_install_route",
            "var_manifest_label",
            "var_summary",
            "var_busy",
            "var_env_note",
        ):
            setattr(self, attr, None)
        self._worker_thread = None
        self._header_frame = None
        self._paths_frame = None
        self._btn_toggle_paths = None
        self.tree = None
        self._txt_output = None
