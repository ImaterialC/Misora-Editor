"""Shared standalone dialog utilities and common Tk dialogs for Misora."""
from __future__ import annotations

import sys
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import ttk
from typing import Any, Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = None  # type: ignore
    ImageTk = None  # type: ignore

from assets.icon import THEME, apply_window_icon, get_icon
from core import WorkspaceDiffEntry, wrap_text
from ui.theme_utils import best_contrast_fg, _wcag_muted_fg
from ui.modal_grab import acquire_modal

SCRIPT_DIR = Path(__file__).resolve().parents[2]

DIALOGUE_MAX_DIGITS: int = 54
DIALOGUE_MAX_LINES: int = 3

SUPPORT_URL_KOFI: str = "https://ko-fi.com/imaterial"
SUPPORT_URL_PATREON: str = "https://patreon.com/imaterial"
SUPPORT_URL_PAYPAL: str = "https://paypal.me/CorneliaCrimson"
SUPPORT_CAPTION_EN: str = (
    "Thank you for using Misora: Story Editor by Cornelia (PriconneRe:TL). "
    "Even the smallest support means a great deal and helps keep this open-source project "
    "and its AI-assisted translation work going."
)
SUPPORT_CAPTION_ID: str = SUPPORT_CAPTION_EN


def _resolve_show_paypal_button() -> bool:
    """Resolve the legacy misora-level switch without importing misora."""
    misora_mod = sys.modules.get("misora")
    return getattr(misora_mod, "SHOW_PAYPAL_BUTTON", True) if misora_mod is not None else True




def safe_grab_release(dialog: Optional[tk.Toplevel]) -> None:
    """Safely release modal grab on a Toplevel dialog before destruction (Rule 3, S8a)."""
    if dialog is not None:
        try:
            if dialog.winfo_exists():
                dialog.grab_release()
        except Exception:
            pass


def ask_workspace_bundle_drop_action(
    parent: Any,
    bundle_path: Path,
    active_file_path: Path,
    *,
    active_kind_label: str = "ADV Story",
) -> str:
    """Prompt when a single .unity3d/.asset is dropped onto the editor workspace (WISH-06).

    Returns one of: 'replace' | 'open' | 'cancel'.
    """
    dlg = tk.Toplevel(parent)
    dlg.title("Bundle Dropped onto Editor Workspace")
    dlg.geometry("560x285")
    dlg.minsize(480, 250)
    dlg.resizable(False, False)
    dlg.transient(parent)
    try:
        apply_window_icon(dlg)
    except Exception:
        pass

    t = dict(getattr(parent, "theme", None) or THEME)
    dlg.configure(bg=t["bg_panel"])
    fg_panel = best_contrast_fg(t["bg_panel"], t.get("fg_text", "#111111"), "#ffffff")
    fg_muted = _wcag_muted_fg(t.get("fg_muted", "#666666"), t["bg_panel"], fg_panel)
    choice: List[str] = ["cancel"]

    def _finish(val: str) -> None:
        choice[0] = val
        safe_grab_release(dlg)
        try:
            if dlg.winfo_exists():
                dlg.destroy()
        except Exception:
            pass

    same_file = False
    try:
        same_file = bundle_path.resolve() == active_file_path.resolve()
    except OSError:
        same_file = str(bundle_path) == str(active_file_path)

    # Bottom action bar packed FIRST for 125% Windows DPI safety.
    footer = tk.Frame(dlg, bg=t["bg_panel"], padx=16, pady=12)
    footer.pack(side="bottom", fill="x")
    ttk.Separator(dlg, orient="horizontal").pack(side="bottom", fill="x")

    ttk.Button(footer, text="Cancel", style="TButton", command=lambda: _finish("cancel")).pack(side="left")
    ttk.Button(
        footer,
        text="Replace All Blocks in Active File",
        style="Pink.TButton",
        command=lambda: _finish("replace"),
    ).pack(side="right", padx=(8, 0))
    ttk.Button(
        footer,
        text="Open / Add File to Project",
        style="TButton",
        command=lambda: _finish("open"),
    ).pack(side="right")

    body = tk.Frame(dlg, bg=t["bg_panel"], padx=16, pady=14)
    body.pack(side="top", fill="both", expand=True)

    tk.Label(
        body,
        text=f"Dropped: {bundle_path.name}",
        bg=t["bg_panel"],
        fg=t.get("misora_pink", fg_panel),
        font=("Segoe UI", 11, "bold"),
        anchor="w",
        wraplength=520,
    ).pack(fill="x")

    tk.Label(
        body,
        text=(
            f"Active file ({active_kind_label}): {active_file_path.name}\n\n"
            "Choose whether to replace all dialogue blocks/rows/cues in the currently open file "
            "(shows a preview, skips locked boxes, and supports 1-step Undo) or open this bundle as "
            "a separate file in Opened Files."
        ),
        bg=t["bg_panel"],
        fg=fg_panel,
        font=("Segoe UI", 9),
        anchor="w",
        justify="left",
        wraplength=520,
    ).pack(fill="x", pady=(8, 6))

    if same_file:
        tk.Label(
            body,
            text=(
                "Note: This matches the currently open file — replacing will re-import text "
                "from disk into your current session with 1-step Undo."
            ),
            bg=t["bg_panel"],
            fg=fg_muted,
            font=("Segoe UI", 8, "italic"),
            anchor="w",
            justify="left",
            wraplength=520,
        ).pack(fill="x", pady=(2, 0))

    dlg.protocol("WM_DELETE_WINDOW", lambda: _finish("cancel"))
    dlg.bind("<Escape>", lambda _e=None: _finish("cancel"))
    try:
        dlg.update_idletasks()
        px = int(parent.winfo_rootx()) + (int(parent.winfo_width()) - int(dlg.winfo_width())) // 2
        py = int(parent.winfo_rooty()) + (int(parent.winfo_height()) - int(dlg.winfo_height())) // 2
        dlg.geometry(f"+{max(0, px)}+{max(0, py)}")
    except Exception:
        pass
    if acquire_modal(dlg):
        parent.wait_window(dlg)
    return choice[0]




class ProjectDiffDialog(tk.Toplevel):
    """Modal U-B18 Project Difference Mapping dialog before opening a .misora workspace."""

    def __init__(
        self,
        parent: "MisoraApp",
        diff_entries: List[WorkspaceDiffEntry],
        target_name: str = "",
    ) -> None:
        super().__init__(parent)
        self.parent = parent
        self.result: str = "cancel"
        self.title("Open Project — Review Open Files")
        self.geometry("620x380")
        self.minsize(480, 280)
        apply_window_icon(self)

        t = dict(getattr(parent, "theme", None) or THEME)
        t.setdefault("bg_main", t.get("bg_dark", THEME["bg_dark"]))
        self.configure(bg=t["bg_main"])
        fg_main = best_contrast_fg(t["bg_main"], t["fg_text"], "#ffffff")
        fg_panel = best_contrast_fg(t["bg_panel"], t["fg_text"], "#ffffff")

        header_frame = tk.Frame(self, bg=t["bg_panel"], padx=12, pady=10)
        header_frame.pack(fill="x")
        proj_label = f"'{target_name}'" if target_name else "this project"
        tk.Label(
            header_frame,
            text=f"Opening {proj_label} will replace your currently open files.",
            bg=t["bg_panel"],
            fg=t.get("misora_pink", fg_panel),
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            header_frame,
            text="Review the file changes below. Unsaved edits will be lost unless you save first.",
            bg=t["bg_panel"],
            fg=fg_panel,
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        table_frame = tk.Frame(self, bg=t["bg_main"], padx=12, pady=8)
        table_frame.pack(fill="both", expand=True)

        cols = ("file", "status", "dirty")
        tree = ttk.Treeview(table_frame, columns=cols, show="headings", height=10)
        tree.heading("file", text="File")
        tree.heading("status", text="Change")
        tree.heading("dirty", text="State")
        tree.column("file", width=340, anchor="w")
        tree.column("status", width=110, anchor="center")
        tree.column("dirty", width=110, anchor="center")

        vsb = ttk.Scrollbar(table_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        status_labels = {"added": "Added", "removed": "Removed", "kept": "Kept"}
        for entry in diff_entries:
            tree.insert(
                "",
                "end",
                values=(
                    entry.display_name,
                    status_labels.get(entry.status, entry.status.title()),
                    "* Unsaved" if entry.is_dirty else "Clean",
                ),
            )

        btn_bar = tk.Frame(self, bg=t["bg_main"], padx=12, pady=10)
        btn_bar.pack(fill="x")

        def _finish(choice: str) -> None:
            self.result = choice
            safe_grab_release(self)
            try:
                if self.winfo_exists():
                    self.destroy()
            except Exception:
                pass

        has_dirty = any(e.is_dirty for e in diff_entries)
        btn_save = ttk.Button(
            btn_bar,
            text="Save Current",
            style="Accent.TButton" if has_dirty else "TButton",
            command=lambda: _finish("save"),
        )
        btn_save.pack(side="right", padx=(6, 0))
        if not has_dirty:
            btn_save.state(["disabled"])

        ttk.Button(
            btn_bar,
            text="Discard & Open",
            style="TButton" if has_dirty else "Accent.TButton",
            command=lambda: _finish("discard"),
        ).pack(side="right", padx=(6, 0))
        ttk.Button(
            btn_bar,
            text="Cancel",
            style="TButton",
            command=lambda: _finish("cancel"),
        ).pack(side="right")

        self.protocol("WM_DELETE_WINDOW", lambda: _finish("cancel"))
        self.bind("<Escape>", lambda _e: _finish("cancel"))
        self.transient(parent)
        if acquire_modal(self):
            parent.wait_window(self)




class SupportMeDialog(tk.Toplevel):
    """Modal Support Me dialog with memory-bounded sequential GIF playback (U05)."""

    def __init__(self, parent: "MisoraApp", gif_path: Optional[Path] = None) -> None:
        super().__init__(parent)
        self.app = parent
        self._gif_path: Path = (
            Path(gif_path)
            if gif_path is not None
            else (SCRIPT_DIR / "assets" / "Service.gif")
        )
        self._gif_image: Optional[Any] = None
        self._gif_frame_count: int = 0
        self._gif_frame_idx: int = 0
        self._gif_after_id: Optional[str] = None
        self._current_frame_photo: Optional[Any] = None
        self._fallback_photo: Optional[Any] = None
        self._closed: bool = False
        self.support_buttons: Dict[str, tk.Widget] = {}

        self.title("Support the Creator — Misora: Story Editor")
        self.resizable(False, False)
        self.transient(parent)
        apply_window_icon(self)

        t = self.app.theme
        self.configure(bg=t["bg_panel"])
        fg_panel = best_contrast_fg(t["bg_panel"], t["fg_text"], "#ffffff")
        fg_muted = _wcag_muted_fg(t["fg_muted"], t["bg_panel"], fg_panel)

        container = tk.Frame(self, bg=t["bg_panel"], padx=20, pady=16)
        container.pack(fill="both", expand=True)

        self.lbl_gif = tk.Label(
            container,
            bg=t["bg_panel"],
            fg=t["misora_pink"],
            bd=0,
            highlightthickness=0,
        )
        self.lbl_gif.pack(pady=(0, 12))

        tk.Label(
            container,
            text=SUPPORT_CAPTION_EN,
            font=("Segoe UI", 9),
            bg=t["bg_panel"],
            fg=fg_panel,
            wraplength=580,
            justify="center",
        ).pack(pady=(0, 14))

        btn_row = tk.Frame(container, bg=t["bg_panel"])
        btn_row.pack(fill="x", pady=(0, 8))

        providers: List[Tuple[str, str, str]] = [
            ("Ko-fi", "kofi", SUPPORT_URL_KOFI),
            ("Patreon", "patreon", SUPPORT_URL_PATREON),
        ]
        if _resolve_show_paypal_button():
            providers.append(("PayPal", "paypal", SUPPORT_URL_PAYPAL))

        for label, icon_name, url in providers:
            ico = get_icon(icon_name, (18, 18), master=self)
            btn = ttk.Button(
                btn_row,
                text=f" {label}" if ico is not None else label,
                image=ico if ico is not None else "",
                compound="left" if ico is not None else "none",
                style="TButton",
                command=lambda u=url: self._open_external_url(u),
            )
            if ico is not None:
                setattr(btn, "_support_icon_ref", ico)
            btn.pack(side="left", expand=True, fill="x", padx=4)
            self.support_buttons[label] = btn

        tk.Label(
            container,
            text="Links open in your browser. Misora does not process payments.",
            font=("Segoe UI", 8),
            bg=t["bg_panel"],
            fg=fg_muted,
            justify="center",
        ).pack(pady=(2, 10))

        ttk.Button(
            container,
            text="Close",
            style="Pink.TButton",
            command=self.close,
        ).pack(anchor="center")

        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.close())

        self._init_gif_player()

        self.update_idletasks()
        try:
            px = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
            py = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
            self.geometry(f"+{max(0, px)}+{max(0, py)}")
        except Exception:
            pass
        acquire_modal(self)

    @staticmethod
    def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
        hx = (hex_color or "#ffffff").strip().lstrip("#")
        if len(hx) != 6:
            return (255, 255, 255)
        try:
            return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16))
        except Exception:
            return (255, 255, 255)

    @staticmethod
    def _open_external_url(url: str) -> None:
        webbrowser.open(url, new=2)

    def _init_gif_player(self) -> None:
        """Open Service.gif lazily and start sequential single-PhotoImage streaming."""
        if Image is None or ImageTk is None or not self._gif_path.is_file():
            self._render_static_fallback()
            return
        try:
            img = Image.open(self._gif_path)
            self._gif_image = img
            self._gif_frame_count = max(1, int(getattr(img, "n_frames", 1)))
            self._gif_frame_idx = 0
            self._render_gif_frame(0)
        except Exception:
            self._close_gif_handle()
            self._render_static_fallback()

    def _render_static_fallback(self) -> None:
        """Render a clean static placeholder when Service.gif is absent or unreadable."""
        if not hasattr(self, "lbl_gif") or not self.lbl_gif.winfo_exists():
            return
        ico = get_icon("sparkle", (48, 48), master=self)
        if ico is not None:
            self._fallback_photo = ico
            self.lbl_gif.configure(
                image=ico,
                text="  Misora: Story Editor",
                compound="left",
                font=("Segoe UI", 11, "bold"),
            )
        else:
            self.lbl_gif.configure(
                image="",
                text="Misora: Story Editor",
                font=("Segoe UI", 11, "bold"),
            )

    def _render_gif_frame(self, frame_idx: int) -> None:
        """Seek a single GIF frame, composite onto bg_panel RGB, and paste into one PhotoImage."""
        if self._closed or self._gif_image is None or Image is None or ImageTk is None:
            return
        try:
            self._gif_image.seek(frame_idx)
            rgba = self._gif_image.convert("RGBA")
            w, h = rgba.size
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            screen_max_w = max(320, sw - 80) if sw > 0 else 600
            screen_max_h = max(220, sh - 260) if sh > 0 else 360
            target_w = min(600, screen_max_w)
            scale = min(float(target_w) / max(1, w), float(screen_max_h) / max(1, h))
            tw = max(1, int(round(w * scale)))
            th = max(1, int(round(h * scale)))
            if (w, h) != (tw, th):
                rgba = rgba.resize((tw, th), Image.Resampling.LANCZOS)

            bg_rgb = self._hex_to_rgb(self.app.theme.get("bg_panel", "#ffffff"))
            composite = Image.new("RGB", (tw, th), bg_rgb)
            composite.paste(rgba, (0, 0), mask=rgba.split()[3])

            if (
                self._current_frame_photo is None
                or self._current_frame_photo.width() != tw
                or self._current_frame_photo.height() != th
            ):
                self._current_frame_photo = ImageTk.PhotoImage(composite, master=self)
                if self.lbl_gif.winfo_exists():
                    self.lbl_gif.configure(image=self._current_frame_photo, text="")
            else:
                self._current_frame_photo.paste(composite)

            delay_ms = max(40, int(self._gif_image.info.get("duration", 80) or 80))
            if self._gif_frame_count > 1 and not self._closed:
                self._gif_after_id = self.after(delay_ms, self._advance_gif_frame)
        except Exception:
            self._close_gif_handle()
            self._render_static_fallback()

    def _advance_gif_frame(self) -> None:
        self._gif_after_id = None
        if self._closed or self._gif_image is None or self._gif_frame_count <= 1:
            return
        try:
            if not self.winfo_exists():
                return
        except Exception:
            return
        self._gif_frame_idx = (self._gif_frame_idx + 1) % self._gif_frame_count
        self._render_gif_frame(self._gif_frame_idx)

    def _close_gif_handle(self) -> None:
        if self._gif_after_id is not None:
            try:
                self.after_cancel(self._gif_after_id)
            except Exception:
                pass
            self._gif_after_id = None
        if self._gif_image is not None:
            try:
                self._gif_image.close()
            except Exception:
                pass
            self._gif_image = None

    def _cleanup_resources(self) -> None:
        self._closed = True
        self._close_gif_handle()
        self._current_frame_photo = None
        self._fallback_photo = None
        try:
            if hasattr(self, "lbl_gif") and self.lbl_gif.winfo_exists():
                self.lbl_gif.configure(image="")
        except Exception:
            pass
        if getattr(self.app, "_support_me_dialog", None) is self:
            self.app._support_me_dialog = None
        safe_grab_release(self)

    def close(self) -> None:
        self._cleanup_resources()
        try:
            if self.winfo_exists():
                self.destroy()
        except Exception:
            pass

    def destroy(self) -> None:
        self._cleanup_resources()
        super().destroy()




class ScriptPastePreviewDialog(tk.Toplevel):
    """Interactive preview and confirmation dialog for script paste and import operations (Part C.5 / Phase 4)."""

    def __init__(
        self,
        parent: "MisoraApp",
        parsed_result,
        start_idx: int,
        source_label: str = "Script Paste",
    ):
        super().__init__(parent)
        self.app = parent
        self.result = parsed_result
        self.start_idx = start_idx
        self.source_label = source_label
        self.confirmed = False

        self.title("Paste / Import Script Preview")
        self.geometry("860x640")
        self.minsize(720, 480)
        self.transient(parent)

        t = self.app.theme
        self.configure(bg=t["bg_panel"])
        apply_window_icon(self)

        fg_panel = best_contrast_fg(t["bg_panel"])
        fg_editor = best_contrast_fg(t["bg_editor"])

        total_doc_boxes = len(self.app.current_doc.boxes) if self.app.current_doc else 0
        blocks = self.result.blocks
        supports_speaker_edit = bool(getattr(self.app.current_doc, "supports_speaker_edit", True))
        if self.result.is_sparse:
            self.count = len(blocks)
            has_speakers = supports_speaker_edit and any(
                bool(b.speaker.strip())
                or (self.result.format in ("csif", "unity3d") and b.is_narration and bool(b.raw_header))
                for b in blocks
            )
        else:
            self.count = min(len(blocks), max(0, total_doc_boxes - start_idx))
            has_speakers = supports_speaker_edit and any(
                bool(b.speaker.strip())
                or (self.result.format in ("csif", "unity3d") and b.is_narration and bool(b.raw_header))
                for b in blocks[:self.count]
            )
        self._supports_speaker_edit = supports_speaker_edit
        has_meta = not self.result.metadata.is_empty()

        self.var_apply_speakers = tk.BooleanVar(master=self, value=has_speakers)
        self.var_apply_metadata = tk.BooleanVar(master=self, value=has_meta)
        self.var_auto_word_wrap = tk.BooleanVar(master=self, value=False)

        self.apply_speakers = has_speakers
        self.apply_metadata = has_meta
        self.auto_word_wrap = False

        self._build_ui(t, fg_panel, fg_editor, total_doc_boxes, blocks, has_meta)

        # Center on parent window
        self.update_idletasks()
        try:
            px = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
            py = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
            self.geometry(f"+{max(0, px)}+{max(0, py)}")
        except Exception:
            pass

        self.protocol("WM_DELETE_WINDOW", self.on_cancel)
        self.bind("<Escape>", lambda _e=None: self.on_cancel())
        acquire_modal(self)

    def _build_ui(self, t: dict, fg_panel: str, fg_editor: str, total_doc_boxes: int, blocks: list, has_meta: bool) -> None:
        container = tk.Frame(self, bg=t["bg_panel"], padx=14, pady=10)
        container.pack(fill="both", expand=True)

        # 1. Header Banner & Info
        hdr_frame = tk.Frame(container, bg=t["bg_panel"])
        hdr_frame.pack(fill="x", pady=(0, 8))

        lbl_title = tk.Label(
            hdr_frame,
            text=f"Script Preview — {self.source_label}",
            font=("Segoe UI", 12, "bold"),
            bg=t["bg_panel"],
            fg=t["misora_pink"],
        )
        lbl_title.pack(anchor="w")

        if self.result.is_sparse:
            sparse_box_names = ", ".join(f"Box {b.index}" for b in blocks if b.index is not None)
            info_lines = [
                f"Format: {self.result.format.upper()} (Sparse)  |  Detected: {len(blocks)} blocks  |  Targets: {sparse_box_names} (of {total_doc_boxes})"
            ]
        else:
            info_lines = [
                f"Format: {self.result.format.upper()}  |  Detected: {len(blocks)} blocks  |  Target: Box {self.start_idx + 1} to {self.start_idx + self.count} (of {total_doc_boxes})"
            ]
            if len(blocks) > self.count:
                excess = len(blocks) - self.count
                info_lines.append(f"⚠ Notice: {excess} excess block(s) will be skipped as they exceed total boxes.")
            elif len(blocks) < (total_doc_boxes - self.start_idx):
                remaining = (total_doc_boxes - self.start_idx) - len(blocks)
                info_lines.append(
                    f"ℹ Note: Source has {len(blocks)} block(s) vs {total_doc_boxes - self.start_idx} target box(es) — {remaining} remaining box(es) will stay unchanged."
                )
        lock_fn = getattr(self.app, "is_box_locked", None)
        if callable(lock_fn):
            target_indices = (
                [b.index - 1 for b in blocks if b.index is not None and 0 <= (b.index - 1) < total_doc_boxes]
                if self.result.is_sparse
                else [self.start_idx + k for k in range(self.count)]
            )
            locked_count = sum(1 for bi in target_indices if lock_fn(bi))
            if locked_count > 0:
                info_lines.append(f"🔒 {locked_count} locked box(es) will be skipped.")
        if has_meta:
            m = self.result.metadata
            m_parts = []
            if m.title:
                m_parts.append(f"Title: '{m.title}'")
            if m.subtitle:
                m_parts.append(f"Subtitle: '{m.subtitle}'")
            if m_parts:
                info_lines.append("Metadata detected: " + ", ".join(m_parts))

        lbl_info = tk.Label(
            hdr_frame,
            text="\n".join(info_lines),
            font=("Segoe UI", 9),
            bg=t["bg_panel"],
            fg=fg_panel,
            justify="left",
        )
        lbl_info.pack(anchor="w", pady=(2, 0))

        # 2. Options Checkboxes
        opts_frame = tk.Frame(container, bg=t["bg_panel"])
        opts_frame.pack(fill="x", pady=(4, 6))

        cb_speakers = ttk.Checkbutton(
            opts_frame,
            text="Apply speaker names from script",
            variable=self.var_apply_speakers,
            command=self._populate_tree,
        )
        if not getattr(self, "_supports_speaker_edit", True):
            cb_speakers.configure(state="disabled")
        cb_speakers.pack(side="left", padx=(0, 16))

        if has_meta:
            cb_meta = ttk.Checkbutton(
                opts_frame,
                text="Apply metadata (title / subtitle / summary) to Box 0",
                variable=self.var_apply_metadata,
            )
            cb_meta.pack(side="left", padx=(0, 16))

        cb_wrap = ttk.Checkbutton(
            opts_frame,
            text=f"Auto Word Wrap imported lines to {DIALOGUE_MAX_DIGITS}d x {DIALOGUE_MAX_LINES}",
            variable=self.var_auto_word_wrap,
            command=self._populate_tree,
        )
        cb_wrap.pack(side="left")

        # 3. Comparison Treeview
        tree_frame = tk.Frame(container, bg=t["bg_editor"], bd=1, relief="solid")
        tree_frame.pack(fill="both", expand=True, pady=(2, 8))

        columns = ("box", "cur_spk", "new_spk", "cur_text", "new_text")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings", selectmode="browse")

        self.tree.heading("box", text="Box #")
        self.tree.heading("cur_spk", text="Current Speaker")
        self.tree.heading("new_spk", text="Incoming Speaker")
        self.tree.heading("cur_text", text="Current Text (Preview)")
        self.tree.heading("new_text", text="Incoming Text (Preview)")

        self.tree.column("box", width=70, minwidth=50, anchor="center")
        self.tree.column("cur_spk", width=120, minwidth=80, anchor="w")
        self.tree.column("new_spk", width=130, minwidth=80, anchor="w")
        self.tree.column("cur_text", width=250, minwidth=140, anchor="w")
        self.tree.column("new_text", width=250, minwidth=140, anchor="w")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        self._populate_tree()

        # 4. Action Buttons
        btn_row = tk.Frame(container, bg=t["bg_panel"])
        btn_row.pack(fill="x", pady=(4, 0))

        btn_apply = tk.Button(
            btn_row,
            text="Apply Changes",
            bg=t["accent_blue"],
            fg="#ffffff",
            activebackground=t["accent_blue"],
            activeforeground="#ffffff",
            font=("Segoe UI", 9, "bold"),
            padx=16,
            pady=4,
            relief="raised",
            cursor="hand2",
            command=self.on_apply,
        )
        btn_apply.pack(side="right", padx=(8, 0))

        btn_cancel = tk.Button(
            btn_row,
            text="Cancel",
            bg=t["bg_editor"],
            fg=fg_editor,
            activebackground=t["bg_editor"],
            activeforeground=fg_editor,
            font=("Segoe UI", 9),
            padx=14,
            pady=4,
            relief="raised",
            cursor="hand2",
            command=self.on_cancel,
        )
        btn_cancel.pack(side="right")

    def _populate_tree(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)

        blocks = self.result.blocks
        apply_speakers = self.var_apply_speakers.get()
        auto_wrap = bool(self.var_auto_word_wrap.get())
        measure_fn = None
        safe_w = 1
        if auto_wrap:
            measure_fn, safe_w = self.app._get_word_wrap_params()

        if self.result.is_sparse:
            for new_blk in blocks:
                if new_blk.index is None:
                    continue
                b_idx = new_blk.index - 1
                if not (0 <= b_idx < len(self.app.current_doc.boxes)):
                    continue
                old_box = self.app.current_doc.boxes[b_idx]
                cur_spk = old_box.speaker or "(narration)"
                if apply_speakers:
                    new_spk = new_blk.speaker if new_blk.speaker else "(narration)"
                else:
                    new_spk = f"{cur_spk} (keep)"

                cur_txt = " ".join(old_box.clean_text.splitlines())[:80]
                if auto_wrap and measure_fn is not None:
                    w_txt = wrap_text(new_blk.text, measure_fn, safe_w, reflow_existing_breaks=False).wrapped_text
                    new_txt = " ↵ ".join(w_txt.splitlines())[:80]
                else:
                    new_txt = " ".join(new_blk.text.splitlines())[:80]
                lock_fn = getattr(self.app, "is_box_locked", None)
                box_label = f"Box {new_blk.index}"
                if callable(lock_fn) and lock_fn(b_idx):
                    box_label = f"{box_label} [LOCKED]"
                self.tree.insert("", "end", values=(box_label, cur_spk, new_spk, cur_txt, new_txt))
        else:
            lock_fn = getattr(self.app, "is_box_locked", None)
            for k in range(self.count):
                b_idx = self.start_idx + k
                old_box = self.app.current_doc.boxes[b_idx]
                new_blk = blocks[k]

                cur_spk = old_box.speaker or "(narration)"
                if apply_speakers:
                    new_spk = new_blk.speaker if new_blk.speaker else "(narration)"
                else:
                    new_spk = f"{cur_spk} (keep)"

                cur_txt = " ".join(old_box.clean_text.splitlines())[:80]
                if auto_wrap and measure_fn is not None:
                    w_txt = wrap_text(new_blk.text, measure_fn, safe_w, reflow_existing_breaks=False).wrapped_text
                    new_txt = " ↵ ".join(w_txt.splitlines())[:80]
                else:
                    new_txt = " ".join(new_blk.text.splitlines())[:80]

                box_label = f"Box {b_idx + 1}"
                if callable(lock_fn) and lock_fn(b_idx):
                    box_label = f"{box_label} [LOCKED]"
                self.tree.insert("", "end", values=(box_label, cur_spk, new_spk, cur_txt, new_txt))

    def on_apply(self) -> None:
        self.apply_speakers = self.var_apply_speakers.get()
        self.apply_metadata = self.var_apply_metadata.get()
        self.auto_word_wrap = bool(self.var_auto_word_wrap.get())
        self.confirmed = True
        safe_grab_release(self)
        self.destroy()

    def on_cancel(self) -> None:
        self.confirmed = False
        safe_grab_release(self)
        self.destroy()




class AutoWordWrapDialog(tk.Toplevel):
    """Modal configuration dialog for Tools -> Auto Word Wrap... (U07)."""

    def __init__(self, parent: "MisoraApp"):
        super().__init__(parent)
        self.app = parent
        self.applied_stats: Optional[Dict[str, int]] = None

        self.title(f"Auto Word Wrap ({DIALOGUE_MAX_DIGITS}d x {DIALOGUE_MAX_LINES})")
        self.geometry("490x400")
        self.resizable(False, False)
        self.transient(parent)

        t = self.app.theme
        self.configure(bg=t["bg_panel"])
        apply_window_icon(self)

        doc = self.app.current_doc
        total_boxes = len(doc.boxes) if doc and doc.boxes else 0
        self._total_boxes = total_boxes
        sel_count = len([i for i in getattr(self.app, "_selected_boxes", set()) if 0 <= i < total_boxes])
        is_box0 = bool(getattr(self.app, "is_box0_active", False))
        supports_structural = bool(getattr(doc, "supports_structural_edits", True)) if doc is not None else False

        default_scope = "selected" if sel_count > 0 else ("all" if is_box0 else "current")
        self._supports_structural = supports_structural
        self.var_action = tk.StringVar(master=self, value="wrap")
        self.var_scope = tk.StringVar(master=self, value=default_scope)
        self.var_preserve_breaks = tk.BooleanVar(master=self, value=True)
        self.var_tier2_tolerance = tk.BooleanVar(
            master=self,
            value=bool(getattr(parent, "_ww_allow_tier2_tolerance", False)),
        )
        self.var_auto_insert_boxes = tk.BooleanVar(
            master=self,
            value=bool(getattr(parent, "_ww_auto_insert_boxes", False)) if supports_structural else False,
        )
        self.var_revert_merge_boxes = tk.BooleanVar(master=self, value=supports_structural)
        self.var_revert_preserve_paragraphs = tk.BooleanVar(master=self, value=True)

        self._build_ui(t, sel_count, is_box0, total_boxes, supports_structural)
        self.var_action.trace_add("write", lambda *_args: self._sync_action_state())
        self._sync_action_state()

        self.update_idletasks()
        try:
            dlg_w = max(490, self.winfo_reqwidth() + 12)
            dlg_h = max(395, self.winfo_reqheight() + 8)
            px = parent.winfo_rootx() + (parent.winfo_width() - dlg_w) // 2
            py = parent.winfo_rooty() + (parent.winfo_height() - dlg_h) // 2
            self.geometry(f"{dlg_w}x{dlg_h}+{max(0, px)}+{max(0, py)}")
        except Exception:
            pass

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Escape>", lambda _e=None: self._on_close())
        acquire_modal(self)

    def _build_ui(
        self,
        t: dict,
        sel_count: int,
        is_box0: bool,
        total_boxes: int,
        supports_structural: bool = True,
    ) -> None:
        fg_panel = best_contrast_fg(t["bg_panel"], t["fg_text"], "#ffffff")
        container = tk.Frame(self, bg=t["bg_panel"], padx=16, pady=12)
        container.pack(fill="both", expand=True)

        tk.Label(
            container,
            text=f"Auto Word Wrap to {DIALOGUE_MAX_DIGITS}d x {DIALOGUE_MAX_LINES}",
            font=("Segoe UI", 11, "bold"),
            bg=t["bg_panel"],
            fg=t["misora_pink"],
        ).pack(anchor="w")

        tk.Label(
            container,
            text="Wrap overflowing lines losslessly or revert Auto Word Wrap while skipping 🔒 locked boxes.",
            font=("Segoe UI", 8),
            bg=t["bg_panel"],
            fg=t["fg_muted"],
        ).pack(anchor="w", pady=(2, 8))

        action_box = tk.LabelFrame(
            container,
            text="Action",
            bg=t["bg_panel"],
            fg=fg_panel,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=6,
        )
        action_box.pack(fill="x", pady=(0, 8))

        ttk.Radiobutton(
            action_box,
            text=f"Wrap Lines ({DIALOGUE_MAX_DIGITS}d × {DIALOGUE_MAX_LINES})",
            variable=self.var_action,
            value="wrap",
            style="Panel.TRadiobutton",
        ).pack(anchor="w", pady=1)

        ttk.Radiobutton(
            action_box,
            text="Revert Auto-Wrap (Unwrap)",
            variable=self.var_action,
            value="revert",
            style="Panel.TRadiobutton",
        ).pack(anchor="w", pady=1)

        scope_box = tk.LabelFrame(
            container,
            text="Target Scope",
            bg=t["bg_panel"],
            fg=fg_panel,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=6,
        )
        scope_box.pack(fill="x", pady=(0, 8))

        rb_cur = ttk.Radiobutton(
            scope_box,
            text=f"Current Box (#{self.app.current_box_idx + 1})" if not is_box0 else "Current Box (Box 0 metadata skipped)",
            variable=self.var_scope,
            value="current",
            style="Panel.TRadiobutton",
            state="disabled" if (is_box0 or total_boxes == 0) else "normal",
        )
        rb_cur.pack(anchor="w", pady=1)

        rb_sel = ttk.Radiobutton(
            scope_box,
            text=f"Selected Boxes ({sel_count})",
            variable=self.var_scope,
            value="selected",
            style="Panel.TRadiobutton",
            state="disabled" if sel_count == 0 else "normal",
        )
        rb_sel.pack(anchor="w", pady=1)

        rb_all = ttk.Radiobutton(
            scope_box,
            text=f"All Boxes in Document ({total_boxes})",
            variable=self.var_scope,
            value="all",
            style="Panel.TRadiobutton",
            state="disabled" if total_boxes == 0 else "normal",
        )
        rb_all.pack(anchor="w", pady=1)

        opt_box = tk.LabelFrame(
            container,
            text="Line Break Handling",
            bg=t["bg_panel"],
            fg=fg_panel,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=6,
        )
        opt_box.pack(fill="x", pady=(0, 10))

        rb_preserve = ttk.Radiobutton(
            opt_box,
            text="Preserve existing line breaks (wrap long lines only)",
            variable=self.var_preserve_breaks,
            value=True,
            style="Panel.TRadiobutton",
        )
        rb_preserve.pack(anchor="w", pady=1)

        rb_reflow = ttk.Radiobutton(
            opt_box,
            text="Reflow all paragraphs",
            variable=self.var_preserve_breaks,
            value=False,
            style="Panel.TRadiobutton",
        )
        rb_reflow.pack(anchor="w", pady=1)

        smart_box = tk.LabelFrame(
            container,
            text="Smart Options",
            bg=t["bg_panel"],
            fg=fg_panel,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=6,
        )
        smart_box.pack(fill="x", pady=(0, 8))

        chk_tol = ttk.Checkbutton(
            smart_box,
            text="Allow wrap tolerance (55–59d, up to 3 lines)",
            variable=self.var_tier2_tolerance,
            style="Panel.TCheckbutton",
        )
        chk_tol.pack(anchor="w", pady=1)
        tk.Label(
            smart_box,
            text="Leave lines up to 59d (≤3L) unwrapped; wrap ≥60d or ≥4L strictly to 54d.",
            font=("Segoe UI", 8),
            bg=t["bg_panel"],
            fg=t["fg_muted"],
            wraplength=440,
            justify="left",
        ).pack(anchor="w", padx=(20, 0), pady=(0, 4))

        chk_auto_ins = ttk.Checkbutton(
            smart_box,
            text="Auto-insert continuation box when >3 lines",
            variable=self.var_auto_insert_boxes,
            style="Panel.TCheckbutton",
            state="normal" if supports_structural else "disabled",
        )
        chk_auto_ins.pack(anchor="w", pady=1)
        auto_ins_hint = (
            "Spill >3 lines into new continuation box(es) (single-seg boxes; 1-step Undo)."
            if supports_structural
            else "Unavailable for non-structural bundles (e.g. LipSyncOthers)."
        )
        tk.Label(
            smart_box,
            text=auto_ins_hint,
            font=("Segoe UI", 8),
            bg=t["bg_panel"],
            fg=t["fg_muted"],
            wraplength=440,
            justify="left",
        ).pack(anchor="w", padx=(20, 0), pady=(0, 1))

        revert_box = tk.LabelFrame(
            container,
            text="Revert Options",
            bg=t["bg_panel"],
            fg=fg_panel,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=6,
        )
        revert_box.pack(fill="x", pady=(0, 10))

        chk_revert_merge = ttk.Checkbutton(
            revert_box,
            text="Merge verified PA-04 continuation boxes",
            variable=self.var_revert_merge_boxes,
            style="Panel.TCheckbutton",
            state="disabled",
        )
        chk_revert_merge.pack(anchor="w", pady=1)

        chk_revert_para = ttk.Checkbutton(
            revert_box,
            text="Preserve blank-line paragraphs when unwrapping",
            variable=self.var_revert_preserve_paragraphs,
            style="Panel.TCheckbutton",
            state="disabled",
        )
        chk_revert_para.pack(anchor="w", pady=1)

        self._wrap_option_widgets = (rb_preserve, rb_reflow, chk_tol)
        self._chk_auto_ins = chk_auto_ins
        self._chk_revert_merge = chk_revert_merge
        self._chk_revert_para = chk_revert_para

        btn_row = tk.Frame(container, bg=t["bg_panel"])
        btn_row.pack(fill="x", side="bottom")

        ttk.Button(btn_row, text="Cancel", style="TButton", command=self._on_close).pack(side="right", padx=(6, 0))
        self._btn_apply = ttk.Button(btn_row, text="Apply Wrap", style="Pink.TButton", command=self._on_apply)
        self._btn_apply.pack(side="right")

    def _sync_action_state(self) -> None:
        is_revert = self.var_action.get() == "revert"
        wrap_state = "disabled" if is_revert else "normal"
        for widget in self._wrap_option_widgets:
            widget.configure(state=wrap_state)
        self._chk_auto_ins.configure(
            state="normal" if (not is_revert and self._supports_structural) else "disabled"
        )
        self._chk_revert_merge.configure(
            state="normal" if (is_revert and self._supports_structural) else "disabled"
        )
        self._chk_revert_para.configure(state="normal" if is_revert else "disabled")
        self._btn_apply.configure(text="Apply Revert" if is_revert else "Apply Wrap")
        self._btn_apply.configure(state="normal" if self._total_boxes else "disabled")

    def _on_apply(self) -> None:
        if not self._total_boxes:
            return
        scope = self.var_scope.get()
        if self.var_action.get() == "revert":
            self.applied_stats = self.app.revert_auto_word_wrap(
                scope=scope,
                merge_continuations=bool(self.var_revert_merge_boxes.get()),
                preserve_blank_paragraphs=bool(self.var_revert_preserve_paragraphs.get()),
            )
            self._on_close()
            return
        reflow = not bool(self.var_preserve_breaks.get())
        allow_tol = bool(self.var_tier2_tolerance.get())
        auto_ins = bool(self.var_auto_insert_boxes.get())
        self.applied_stats = self.app.apply_auto_word_wrap(
            scope=scope,
            reflow_existing_breaks=reflow,
            allow_tier2_tolerance=allow_tol,
            auto_insert_boxes=auto_ins,
        )
        stats = self.applied_stats or {}
        if stats.get("wrapped") or stats.get("inserted_boxes"):
            self.app._ww_allow_tier2_tolerance = allow_tol
            self.app._ww_auto_insert_boxes = auto_ins
        self._on_close()

    def _on_close(self) -> None:
        if getattr(self.app, "_auto_word_wrap_dialog", None) is self:
            self.app._auto_word_wrap_dialog = None
        safe_grab_release(self)
        if self.winfo_exists():
            self.destroy()
