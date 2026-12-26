#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Two-step modal First-Run Setup Wizard for core Misora folders (WISH-04).

Zero module-scope misora imports. Performs zero disk writes; returns SetupWizardResult
to the host application for transactional persistence.
"""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any, Optional

from assets.icon import THEME, apply_window_icon
from core.setup_wizard import (
    PathValidationResult,
    SetupWizardResult,
    discover_initial_paths,
    validate_cdn_folder,
    validate_game_folder,
    validate_glossary_v4_folder,
)
from ui.dialogs.common import safe_grab_release
from ui.legacy_seam import resolve_legacy_symbol
from ui.theme_utils import _wcag_muted_fg, best_contrast_fg, wcag_relative_luminance
from ui.widgets import create_tooltip


def _safe_previous_grab(parent: Any) -> Optional[tk.Widget]:
    if parent is None:
        return None
    try:
        prev = parent.grab_current()
        return prev if prev is not None and prev.winfo_exists() else None
    except Exception:
        return None


def _restore_grab(prev_grab: Optional[tk.Widget], closing_win: Any) -> None:
    if prev_grab is None or prev_grab is closing_win:
        return
    try:
        if prev_grab.winfo_exists():
            prev_grab.grab_set()
    except tk.TclError:
        pass
    except Exception:
        pass


class FirstRunSetupWizard(tk.Toplevel):
    """WCAG-safe, 125% DPI-safe 2-step setup wizard for Game, CDN, and Glossary v4 folders."""

    def __init__(
        self,
        parent: Any,
        *,
        initial_game_folder: Optional[Path] = None,
        initial_cdn_folder: Optional[Path] = None,
        initial_glossary_dir: str = "",
        initial_glossary_enabled: bool = False,
        repo_root: Optional[Path] = None,
        raw_config: Optional[Mapping[str, Any]] = None,
        first_run: bool = True,
    ) -> None:
        super().__init__(parent)
        self.parent = parent
        self.repo_root = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parents[2]
        self.raw_config: dict[str, Any] = dict(raw_config) if isinstance(raw_config, Mapping) else {}
        self.first_run = bool(first_run)

        self.theme: dict[str, str] = dict(getattr(parent, "theme", None) or THEME)
        self._is_dark = wcag_relative_luminance(self.theme.get("bg_panel", "#ffffff")) < 0.179
        self._fg_panel = best_contrast_fg(self.theme["bg_panel"], self.theme.get("fg_text", "#111111"), "#ffffff")
        self._fg_muted = _wcag_muted_fg(self.theme.get("fg_muted", "#666666"), self.theme["bg_panel"], self._fg_panel)
        self._fg_ok = "#6ee7a8" if self._is_dark else "#136f3a"
        self._fg_err = "#ff8a8a" if self._is_dark else "#b42318"
        self._accent_fg = best_contrast_fg(self.theme["misora_pink"])

        self.result: SetupWizardResult = SetupWizardResult(action="skip")
        self._step: int = 1
        self._closed: bool = False
        self._trace_ids: list[tuple[Any, str]] = []
        self._tooltips: list[Any] = []
        self._body_frame: Optional[tk.Frame] = None
        self._validated: dict[str, PathValidationResult] = {}

        init_game = str(initial_game_folder) if initial_game_folder else ""
        init_cdn = str(initial_cdn_folder) if initial_cdn_folder else ""
        init_gloss = str(initial_glossary_dir or "").strip()
        self._initial_glossary_dir = init_gloss
        self._had_initial_glossary = bool(init_gloss)
        self._glossary_user_toggled = False
        self._suppress_glossary_toggle_flag = False
        self._auto_detect_note = ""

        # On a fresh install where all 3 fields are blank, pre-suggest unambiguous local matches.
        self._auto_filled_fields: set[str] = set()
        if self.first_run and not init_game and not init_cdn and not init_gloss:
            found = discover_initial_paths(self.repo_root, self.raw_config)
            if found.game_folder is not None:
                init_game = str(found.game_folder)
                self._auto_filled_fields.add("game")
            if found.cdn_folder is not None:
                init_cdn = str(found.cdn_folder)
                self._auto_filled_fields.add("cdn")
            if found.glossary_dir is not None:
                init_gloss = str(found.glossary_dir)
                self._auto_filled_fields.add("glossary")
            if self._auto_filled_fields:
                self._auto_detect_note = (
                    f"Auto-detected {len(self._auto_filled_fields)} folder(s) — verify or clear before continuing."
                )

        init_gloss_valid = bool(init_gloss) and validate_glossary_v4_folder(init_gloss).ok
        if init_gloss_valid and not self._had_initial_glossary:
            gloss_enabled_start = True
        else:
            gloss_enabled_start = bool(initial_glossary_enabled) and init_gloss_valid

        self._var_game = tk.StringVar(master=self, value=init_game)
        self._var_cdn = tk.StringVar(master=self, value=init_cdn)
        self._var_glossary = tk.StringVar(master=self, value=init_gloss)
        self._var_glossary_enabled = tk.BooleanVar(master=self, value=gloss_enabled_start)

        self._entries: dict[str, ttk.Entry] = {}
        self._status_labels: dict[str, tk.Label] = {}
        self._gloss_cb: Optional[ttk.Checkbutton] = None
        self._detect_note_lbl: Optional[tk.Label] = None

        self.title("Misora — First-Run Setup Wizard" if self.first_run else "Misora — Setup Wizard")
        self.geometry("740x540")
        self.minsize(660, 480)
        self.configure(bg=self.theme["bg_panel"])
        self.transient(parent)
        try:
            apply_window_icon(self)
        except Exception:
            pass

        # Pack bottom footer FIRST so action buttons are never clipped at 125%+ Windows DPI.
        self._footer = tk.Frame(self, bg=self.theme["bg_panel"], padx=18, pady=12)
        self._footer.pack(side="bottom", fill="x")
        ttk.Separator(self, orient="horizontal").pack(side="bottom", fill="x")

        self._header = tk.Frame(self, bg=self.theme["bg_panel"], padx=18, pady=10)
        self._header.pack(side="top", fill="x")
        self._lbl_step = tk.Label(
            self._header,
            text="",
            bg=self.theme["bg_panel"],
            fg=self.theme["misora_pink"],
            font=("Segoe UI", 12, "bold"),
            anchor="w",
        )
        self._lbl_step.pack(fill="x")
        self._lbl_subtitle = tk.Label(
            self._header,
            text="",
            bg=self.theme["bg_panel"],
            fg=self._fg_muted,
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=690,
        )
        self._lbl_subtitle.pack(fill="x", pady=(2, 0))
        ttk.Separator(self, orient="horizontal").pack(side="top", fill="x")

        self._content_host = tk.Frame(self, bg=self.theme["bg_panel"], padx=18, pady=12)
        self._content_host.pack(side="top", fill="both", expand=True)

        self._track_trace(self._var_game, lambda *_a: self._on_field_changed("game"))
        self._track_trace(self._var_cdn, lambda *_a: self._on_field_changed("cdn"))
        self._track_trace(self._var_glossary, lambda *_a: self._on_field_changed("glossary"))

        self._render_step()
        self._center_on_parent()

        self.protocol("WM_DELETE_WINDOW", self._on_skip)
        self.bind("<Escape>", lambda _e=None: self._on_skip())
        self._previous_grab: Optional[tk.Widget] = _safe_previous_grab(parent)
        try:
            self.grab_set()
        except Exception:
            pass
        try:
            self.lift()
            self.focus_force()
        except Exception:
            pass

    def _track_trace(self, variable: Any, callback: Any) -> None:
        try:
            tid = variable.trace_add("write", callback)
            self._trace_ids.append((variable, tid))
        except Exception:
            pass

    def _track_tooltip(self, widget: tk.Widget, text: str) -> None:
        try:
            self._tooltips.append(create_tooltip(widget, text, delay_ms=350))
        except Exception:
            pass

    def _cleanup_page_widgets(self) -> None:
        for tip in self._tooltips:
            try:
                tip.on_destroy()
            except Exception:
                pass
        self._tooltips.clear()
        self._entries.clear()
        self._status_labels.clear()
        self._gloss_cb = None
        self._detect_note_lbl = None
        if self._body_frame is not None:
            try:
                self._body_frame.destroy()
            except Exception:
                pass
            self._body_frame = None
        for child in self._footer.winfo_children():
            try:
                child.destroy()
            except Exception:
                pass

    def _center_on_parent(self) -> None:
        try:
            self.update_idletasks()
            pw = max(1, int(self.parent.winfo_width()))
            ph = max(1, int(self.parent.winfo_height()))
            px = int(self.parent.winfo_rootx())
            py = int(self.parent.winfo_rooty())
            w = max(660, int(self.winfo_reqwidth()), int(self.winfo_width()))
            h = max(480, int(self.winfo_height()))
            x = max(0, px + (pw - w) // 2)
            y = max(0, py + (ph - h) // 2)
            self.geometry(f"+{x}+{y}")
        except Exception:
            pass

    def _render_step(self) -> None:
        self._cleanup_page_widgets()
        t = self.theme
        body = tk.Frame(self._content_host, bg=t["bg_panel"])
        body.pack(fill="both", expand=True)
        self._body_frame = body

        if self._step == 1:
            self._lbl_step.configure(text="Step 1 of 2 — Core Folders")
            self._lbl_subtitle.configure(
                text="Configure your core Princess Connect! Re:Dive folders now. All three are optional and can be changed anytime in Options → Paths & Folders."
            )
            top_row = tk.Frame(body, bg=t["bg_panel"])
            top_row.pack(fill="x", pady=(0, 8))
            btn_detect = ttk.Button(
                top_row,
                text="Auto-Detect Folders",
                style="Small.TButton",
                command=self._on_auto_detect,
            )
            btn_detect.pack(side="left")
            self._track_tooltip(btn_detect, "Scan local Misora hints and sibling folders without modifying files.")

            self._detect_note_lbl = tk.Label(
                top_row,
                text=self._auto_detect_note,
                bg=t["bg_panel"],
                fg=self._fg_muted,
                font=("Segoe UI", 8),
                anchor="w",
                justify="left",
                wraplength=520,
            )
            self._detect_note_lbl.pack(side="left", fill="x", expand=True, padx=(10, 0))

            self._build_path_field(
                body,
                key="game",
                label="Game Folder (Mod / Translation Root)",
                var=self._var_game,
                browse_title="Select Game / Mod Folder (BepInEx, MelonLoader, XUAT)",
                tooltip="Auto-derives RedirectedResources (for Safe Inject) and XUAT en\\Text root.",
            )
            self._build_path_field(
                body,
                key="cdn",
                label="CDN Folder (Story Assets)",
                var=self._var_cdn,
                browse_title="Select CDN Folder (story_workflow.cdn_root)",
                tooltip="Unified with CLI story.bat (story_workflow.cdn_root) and Options → Paths & Folders.",
            )
            self._build_path_field(
                body,
                key="glossary",
                label="Glossary v4 Folder (Read-Only)",
                var=self._var_glossary,
                browse_title="Select Glossary v4 Folder containing manifest.json",
                tooltip="Local folder with manifest.json and all nine Glossary v4 domain JSON files.",
            )

            gloss_opts = tk.Frame(body, bg=t["bg_panel"])
            gloss_opts.pack(fill="x", pady=(2, 0))
            self._gloss_cb = ttk.Checkbutton(
                gloss_opts,
                text="Enable Glossary v4 (auto-enabled when a valid folder is selected)",
                variable=self._var_glossary_enabled,
                command=self._on_glossary_checkbox_clicked,
            )
            self._gloss_cb.pack(anchor="w")

            self._validate_all(auto_toggle_glossary=False)

            ttk.Button(
                self._footer,
                text="Skip for Now",
                style="TButton",
                command=self._on_skip,
            ).pack(side="left")
            ttk.Button(
                self._footer,
                text="Next →",
                style="Pink.TButton",
                command=self._on_next,
            ).pack(side="right")
        else:
            self._validate_all(auto_toggle_glossary=False)
            self._lbl_step.configure(text="Step 2 of 2 — Ready & Additional Settings")
            self._lbl_subtitle.configure(
                text="Review your core folders below, then start editing right away or continue to Options & Settings."
            )

            summary = ttk.LabelFrame(body, text="Summary of Core Folders", padding=(12, 10))
            summary.pack(fill="x", pady=(2, 12))

            game_res = self._validated["game"]
            cdn_res = self._validated["cdn"]
            gloss_res = self._validated["glossary"]

            self._add_summary_row(summary, "Game Folder", str(game_res.path) if game_res.path else "Skipped")
            self._add_summary_row(
                summary,
                "RedirectedResources",
                game_res.detail if game_res.detail else ("Auto-detect later" if game_res.path else "Not set"),
            )
            self._add_summary_row(summary, "CDN Folder", str(cdn_res.path) if cdn_res.path else "Skipped")
            if gloss_res.path is not None:
                gloss_state = "Enabled" if self._var_glossary_enabled.get() else "Dormant"
                gloss_text = f"{gloss_res.path} ({gloss_state})"
            else:
                gloss_text = "Skipped (Dormant)"
            self._add_summary_row(summary, "Glossary v4", gloss_text)

            note_box = tk.Frame(body, bg=t["bg_editor"], bd=1, relief="solid", padx=12, pady=10)
            note_box.pack(fill="x", pady=(0, 8))
            fg_editor = best_contrast_fg(t["bg_editor"], t.get("fg_text", "#111111"), "#ffffff")
            tk.Label(
                note_box,
                text="Additional Settings (Optional)",
                bg=t["bg_editor"],
                fg=t["misora_pink"],
                font=("Segoe UI", 9, "bold"),
                anchor="w",
            ).pack(fill="x")
            tk.Label(
                note_box,
                text=(
                    "You can configure Appearance & Themes, Fonts, MTL Engines (Google / DeepL / "
                    "Local Sugoi / Custom HTTP / ATLAS V14), MeCab Furigana, AI Quick Launch, and "
                    "Logging anytime in Options & Settings."
                ),
                bg=t["bg_editor"],
                fg=fg_editor,
                font=("Segoe UI", 9),
                anchor="w",
                justify="left",
                wraplength=650,
            ).pack(fill="x", pady=(4, 0))

            ttk.Button(
                self._footer,
                text="← Back",
                style="TButton",
                command=self._on_back,
            ).pack(side="left")
            ttk.Button(
                self._footer,
                text="Finish & Start Editing",
                style="Pink.TButton",
                command=lambda: self._finish("finish"),
            ).pack(side="right", padx=(8, 0))
            ttk.Button(
                self._footer,
                text="Continue to Additional Settings...",
                style="TButton",
                command=lambda: self._finish("more_settings"),
            ).pack(side="right")

    def _build_path_field(
        self,
        parent: tk.Frame,
        *,
        key: str,
        label: str,
        var: tk.StringVar,
        browse_title: str,
        tooltip: str,
    ) -> None:
        t = self.theme
        block = tk.Frame(parent, bg=t["bg_panel"])
        block.pack(fill="x", pady=(4, 8))

        tk.Label(
            block,
            text=label,
            bg=t["bg_panel"],
            fg=self._fg_panel,
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 3))

        row = tk.Frame(block, bg=t["bg_panel"])
        row.pack(fill="x")
        ent = ttk.Entry(row, textvariable=var)
        ent.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self._entries[key] = ent
        self._track_tooltip(ent, tooltip)

        ttk.Button(
            row,
            text="Browse...",
            style="Small.TButton",
            command=lambda k=key, v=var, title=browse_title: self._on_browse(k, v, title),
        ).pack(side="left", padx=(0, 4))
        ttk.Button(
            row,
            text="Clear",
            style="Small.TButton",
            command=lambda k=key, v=var: self._on_clear(k, v),
        ).pack(side="left")

        status_lbl = tk.Label(
            block,
            text="",
            bg=t["bg_panel"],
            fg=self._fg_muted,
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=680,
        )
        status_lbl.pack(fill="x", pady=(2, 0))
        self._status_labels[key] = status_lbl

    def _add_summary_row(self, parent: tk.Widget, label: str, value: str) -> None:
        t = self.theme
        row = tk.Frame(parent, bg=t["bg_panel"])
        row.pack(fill="x", pady=4)
        tk.Label(
            row,
            text=label,
            width=20,
            anchor="w",
            bg=t["bg_panel"],
            fg=self._fg_panel,
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")
        tk.Label(
            row,
            text=value,
            anchor="w",
            justify="left",
            wraplength=490,
            bg=t["bg_panel"],
            fg=self._fg_muted,
            font=("Segoe UI", 9),
        ).pack(side="left", fill="x", expand=True)

    def _on_glossary_checkbox_clicked(self) -> None:
        if not self._suppress_glossary_toggle_flag:
            self._glossary_user_toggled = True

    def _on_browse(self, key: str, var: tk.StringVar, title: str) -> None:
        fd = resolve_legacy_symbol("filedialog", filedialog)
        kw: dict[str, Any] = {"parent": self, "title": title, "mustexist": True}
        cur = var.get().strip()
        if cur:
            try:
                p = Path(cur)
                if p.is_dir():
                    kw["initialdir"] = str(p)
            except OSError:
                pass
        chosen = fd.askdirectory(**kw)
        try:
            if self.winfo_exists():
                self.lift()
        except Exception:
            pass
        if chosen:
            self._auto_filled_fields.discard(key)
            if key == "glossary":
                self._glossary_user_toggled = False
            var.set(str(chosen))

    def _on_clear(self, key: str, var: tk.StringVar) -> None:
        self._auto_filled_fields.discard(key)
        if key == "glossary":
            self._glossary_user_toggled = False
        var.set("")

    def _on_auto_detect(self) -> None:
        found = discover_initial_paths(self.repo_root, self.raw_config)
        filled = 0
        for key, var, path_val in (
            ("game", self._var_game, found.game_folder),
            ("cdn", self._var_cdn, found.cdn_folder),
            ("glossary", self._var_glossary, found.glossary_dir),
        ):
            if path_val is not None and not var.get().strip():
                self._auto_filled_fields.add(key)
                if key == "glossary":
                    self._glossary_user_toggled = False
                var.set(str(path_val))
                filled += 1
        note = (
            f"Auto-detected {filled} folder(s)."
            if filled
            else "No additional folders auto-detected — use Browse... to select manually."
        )
        self._auto_detect_note = note
        if self._detect_note_lbl is not None:
            try:
                self._detect_note_lbl.configure(text=note)
            except tk.TclError:
                pass

    def _on_field_changed(self, key: str) -> None:
        if self._closed or self._step != 1:
            return
        self._validate_key(key, auto_toggle_glossary=(key == "glossary"))

    def _validate_key(self, key: str, *, auto_toggle_glossary: bool = False) -> PathValidationResult:
        if key == "game":
            res = validate_game_folder(self._var_game.get())
        elif key == "cdn":
            res = validate_cdn_folder(self._var_cdn.get())
        else:
            res = validate_glossary_v4_folder(self._var_glossary.get())
        self._validated[key] = res

        lbl = self._status_labels.get(key)
        if lbl is not None:
            try:
                if not res.ok:
                    lbl.configure(text=f"✗ {res.error}", fg=self._fg_err)
                elif res.path is None:
                    lbl.configure(text=res.status, fg=self._fg_muted)
                else:
                    prefix = "Auto-detected · " if key in self._auto_filled_fields else ""
                    extra = f" ({res.detail})" if (key == "game" and res.detail) else ""
                    lbl.configure(text=f"✓ {prefix}{res.status}{extra}", fg=self._fg_ok)
            except tk.TclError:
                pass

        if key == "glossary" and self._gloss_cb is not None:
            raw_val = self._var_glossary.get().strip()
            valid_dir = res.ok and res.path is not None
            try:
                self._suppress_glossary_toggle_flag = True
                if valid_dir:
                    self._gloss_cb.configure(state="normal")
                    if auto_toggle_glossary and not self._glossary_user_toggled:
                        if not self._had_initial_glossary or raw_val != self._initial_glossary_dir:
                            self._var_glossary_enabled.set(True)
                else:
                    self._var_glossary_enabled.set(False)
                    self._gloss_cb.configure(state="disabled")
            except tk.TclError:
                pass
            finally:
                self._suppress_glossary_toggle_flag = False

        return res

    def _validate_all(self, *, auto_toggle_glossary: bool = False) -> bool:
        all_ok = True
        for key in ("game", "cdn", "glossary"):
            res = self._validate_key(key, auto_toggle_glossary=(auto_toggle_glossary and key == "glossary"))
            if not res.ok:
                all_ok = False
        return all_ok

    def _on_next(self) -> None:
        for key in ("game", "cdn", "glossary"):
            res = self._validate_key(key, auto_toggle_glossary=False)
            if not res.ok:
                ent = self._entries.get(key)
                if ent is not None:
                    try:
                        ent.focus_set()
                    except tk.TclError:
                        pass
                return
        self._step = 2
        self._render_step()

    def _on_back(self) -> None:
        self._step = 1
        self._render_step()

    def _build_result(self, action: str) -> SetupWizardResult:
        game_res = self._validated.get("game") or validate_game_folder(self._var_game.get())
        cdn_res = self._validated.get("cdn") or validate_cdn_folder(self._var_cdn.get())
        gloss_res = self._validated.get("glossary") or validate_glossary_v4_folder(self._var_glossary.get())
        gloss_dir = str(gloss_res.path) if (gloss_res.ok and gloss_res.path is not None) else ""
        gloss_enabled = bool(gloss_dir) and bool(self._var_glossary_enabled.get())
        return SetupWizardResult(
            action=action,
            game_folder=game_res.path if game_res.ok else None,
            cdn_folder=cdn_res.path if cdn_res.ok else None,
            glossary_dir=gloss_dir,
            glossary_enabled=gloss_enabled,
        )

    def _finish(self, action: str) -> None:
        if self._closed:
            return
        self.result = self._build_result(action)
        self._close()

    def _on_skip(self) -> None:
        if self._closed:
            return
        self.result = SetupWizardResult(action="skip")
        self._close()

    def _close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for variable, tid in self._trace_ids:
            try:
                variable.trace_remove("write", tid)
            except Exception:
                pass
        self._trace_ids.clear()
        for tip in self._tooltips:
            try:
                tip.on_destroy()
            except Exception:
                pass
        self._tooltips.clear()
        prev_grab = getattr(self, "_previous_grab", None)
        self._previous_grab = None
        safe_grab_release(self)
        try:
            if self.winfo_exists():
                self.destroy()
        except Exception:
            pass
        _restore_grab(prev_grab, self)
