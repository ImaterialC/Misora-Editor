#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compact live Windows Tk bidirectional theme check for v1.6.1.

Cycles Light -> Dark -> Light -> Dark verifying:
- btn_tab_search, btn_lock_box, btn_pin_speaker, btn_prev, btn_next colors
- dark menubar visibility vs native menubar restoration
- XUAT Cache pill colors via refresh_card_colors
- Options dark TSpinbox and TNotebook.Tab ttk styles
"""
from __future__ import annotations

import gc
import shutil
import sys
import tempfile
import tkinter as tk
import tkinter.ttk as ttk
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import misora
from core.story_ast import Record, StoryDocument
from ui.theme_utils import THEME_PRESETS, best_contrast_fg, is_light_theme
from ui.xuat_cache import ARCHIVE, DARK_PILLS, PILLS, WARN_PILL, refresh_card_colors


def _write_v2(path: Path, records: list[Record]) -> Path:
    doc = StoryDocument(records)
    path.write_text(doc.to_v2_text(), encoding="utf-8")
    return path


class TestV161BidirectionalThemeLiveTk(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="misora_v161_theme_live_"))
        self.config_path = self.tmp_dir / "misora_config.json"
        self.config_path.write_text("{}", encoding="utf-8")
        self.orig_config_path = misora.CONFIG_PATH
        misora.CONFIG_PATH = self.config_path
        self.app = None
        self.patches = [
            patch.object(misora.messagebox, "askyesno", return_value=False),
            patch.object(misora.messagebox, "askyesnocancel", return_value=False),
            patch.object(misora.messagebox, "showinfo", return_value=None),
            patch.object(misora.messagebox, "showwarning", return_value=None),
            patch.object(misora.messagebox, "showerror", return_value=None),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self) -> None:
        try:
            if self.app is not None:
                try:
                    self.app.destroy()
                except Exception:
                    pass
                self.app = None
        finally:
            for p in reversed(self.patches):
                try:
                    p.stop()
                except Exception:
                    pass
            misora.CONFIG_PATH = self.orig_config_path
            shutil.rmtree(self.tmp_dir, ignore_errors=True)
            gc.collect()

    def _pump(self, app: misora.MisoraApp) -> None:
        app.update_idletasks()
        app.update()

    def test_light_dark_light_dark_roundtrip(self) -> None:
        app = misora.MisoraApp(restore_session=False, show_splash=False)
        self.app = app
        app.backup_folder = str(self.tmp_dir / "backups")
        app.geometry("1280x800+40+40")
        path = _write_v2(self.tmp_dir / "theme.v2.txt", [
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Hello"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
        ])
        self.assertTrue(app.open_file(path))
        self._pump(app)

        # Register a synthetic XUAT Cache card so refresh_card_colors paints its pills.
        card_frame = tk.Frame(app)
        hdr = tk.Frame(card_frame)
        lbl_engine = tk.Label(hdr, text="XUAT Cache")
        btn_row = tk.Frame(card_frame)
        btn_open = tk.Button(btn_row, text="Open")
        pill = tk.Label(btn_row, text="XUAT Archive")
        warn_banner = tk.Label(card_frame, text="warn")
        scratch = tk.Text(card_frame, height=1, width=10)
        app._mtl_drawer_cards = {
            "XUAT Cache": {
                "frame": card_frame,
                "lbl_engine": lbl_engine,
                "btn_open": btn_open,
                "pill": pill,
                "pill_category": ARCHIVE,
                "warn_banner": warn_banner,
                "scratchpad": scratch,
            }
        }

        light_name = "Misora Purple & White"
        dark_name = "Misora Classic (Dark)"
        st = ttk.Style(app)

        snapshots: list[tuple[str, dict[str, tuple[str, str]]]] = []
        for idx, preset in enumerate((light_name, dark_name, light_name, dark_name)):
            app._apply_theme_preset(preset)
            refresh_card_colors(app)
            self._pump(app)
            dark = not is_light_theme(THEME_PRESETS[preset])

            # 1. Core chrome/action buttons are painted with live theme colors (no stale leak).
            btn_colors: dict[str, tuple[str, str]] = {}
            for name in ("btn_tab_search", "btn_lock_box", "btn_pin_speaker", "btn_prev", "btn_next"):
                widget = getattr(app, name, None)
                self.assertIsNotNone(widget, f"Missing expected button {name}")
                btn_colors[name] = (str(widget.cget("bg")).lower(), str(widget.cget("fg")).lower())

            # 2. Dark menubar vs native Light menubar.
            bar = vars(app).get("_dark_menubar")
            if dark:
                self.assertIsNotNone(bar, f"Pass {idx}: expected DarkMenuBar in dark theme")
                self.assertTrue(bar.winfo_ismapped(), f"Pass {idx}: DarkMenuBar must be mapped in dark theme")
                self.assertEqual(str(app.cget("menu")), "", f"Pass {idx}: native menu must be detached in dark theme")
            else:
                if bar is not None:
                    self.assertFalse(bar.winfo_ismapped(), f"Pass {idx}: DarkMenuBar must be hidden in light theme")
                self.assertTrue(str(app.cget("menu")), f"Pass {idx}: native menu must be attached in light theme")

            # 3. XUAT Cache dark vs light pills.
            if dark:
                exp_bg, exp_fg = DARK_PILLS[ARCHIVE]
            else:
                exp_bg, exp_fg = WARN_PILL
            self.assertEqual(str(pill.cget("bg")).lower(), exp_bg.lower(), f"Pass {idx}: XUAT pill bg mismatch")
            self.assertEqual(str(pill.cget("fg")).lower(), exp_fg.lower(), f"Pass {idx}: XUAT pill fg mismatch")

            # 4. Options dark TSpinbox & TNotebook.Tab ttk styling.
            spin_bg = str(st.lookup("TSpinbox", "fieldbackground")).lower()
            spin_fg = str(st.lookup("TSpinbox", "foreground")).lower()
            tab_bg = str(st.lookup("TNotebook.Tab", "background")).lower()
            self.assertTrue(spin_bg and spin_fg and tab_bg, f"Pass {idx}: missing ttk styles")
            if dark:
                self.assertEqual(spin_bg, app.theme["bg_editor"].lower())
                self.assertEqual(spin_fg, best_contrast_fg(app.theme["bg_editor"]).lower())

            snapshots.append((preset, btn_colors))

        # Round-trip parity: Light #1 == Light #2 and Dark #1 == Dark #2.
        self.assertEqual(snapshots[0][1], snapshots[2][1], f"Light round-trip drift: {snapshots[0][1]} vs {snapshots[2][1]}")
        self.assertEqual(snapshots[1][1], snapshots[3][1], f"Dark round-trip drift: {snapshots[1][1]} vs {snapshots[3][1]}")
        self.assertNotEqual(snapshots[0][1], snapshots[1][1], "Light and Dark button palettes must differ")

        # Open Options modal in Dark state to verify TNotebook & TSpinbox live creation.
        modal = app._open_options_dialog("appearance")
        self.assertIsNotNone(modal)
        self._pump(app)
        self.assertEqual(str(st.lookup("TSpinbox", "fieldbackground")).lower(), app.theme["bg_editor"].lower())
        modal.close()
        self._pump(app)


if __name__ == "__main__":
    unittest.main()
