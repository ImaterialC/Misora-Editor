#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compact live Windows Tk smoke suite for Misora Editor v1.6.2 dialogs.

Verifies:
- BundleIntegrityDialog and TranslationInspectorDialog launch from Tools menu
- Singleton lift (reopening returns the same instance)
- Light -> Dark -> Light live theme switch updates dialog widgets cleanly
- Clean cancel/close teardown (weakref released, zero leaked timers)
- InjectDialog auto-rename notice badge & row label
"""
from __future__ import annotations

import gc
import shutil
import sys
import tempfile
import unittest
import weakref
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import misora
from core.inject_workflow import OpenDocDescriptor, build_inject_plan
from ui.dialogs.inject_dialog import InjectDialog


class TestV162DialogsLiveTk(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="misora_v162_live_"))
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

    def test_tools_menu_dialogs_singleton_theme_and_teardown(self) -> None:
        app = misora.MisoraApp(restore_session=False, show_splash=False)
        self.app = app
        app.backup_folder = str(self.tmp_dir / "backups")
        app.geometry("1280x800+40+40")
        self._pump(app)

        # Open both dialogs via host commands wired to Tools menu
        d_int = app.on_open_bundle_integrity_checker()
        d_tr = app.on_open_translation_inspector()
        self._pump(app)
        self.assertIsNotNone(d_int)
        self.assertIsNotNone(d_tr)
        self.assertTrue(d_int.window.winfo_exists())
        self.assertTrue(d_tr.window.winfo_exists())

        # Singleton lift: reopening returns the exact same dialog instances
        self.assertIs(app.on_open_bundle_integrity_checker(), d_int)
        self.assertIs(app.on_open_translation_inspector(), d_tr)
        self._pump(app)

        # Light -> Dark -> Light live theme switch
        for preset in ("Misora Purple & White", "Misora Classic (Dark)", "Misora Purple & White"):
            app._apply_theme_preset(preset)
            self._pump(app)
            self.assertEqual(str(d_int.window.cget("bg")).lower(), app.theme["bg_dark"].lower())
            self.assertEqual(str(d_tr.window.cget("bg")).lower(), app.theme["bg_dark"].lower())

        # Clean close teardown: weakref released, zero leaked timers
        ref_int = weakref.ref(d_int)
        ref_tr = weakref.ref(d_tr)
        d_int.close()
        d_tr.close()
        self.assertIsNone(d_int.timer)
        self.assertIsNone(d_tr.timer)
        self.assertIsNone(vars(app).get("_bundle_integrity_dialog"))
        self.assertIsNone(vars(app).get("_translation_inspector_dialog"))
        del d_int, d_tr
        self._pump(app)
        gc.collect()
        self.assertIsNone(ref_int())
        self.assertIsNone(ref_tr())

    def test_inject_dialog_auto_rename_notice(self) -> None:
        app = misora.MisoraApp(restore_session=False, show_splash=False)
        self.app = app
        app.backup_folder = str(self.tmp_dir / "backups")
        self._pump(app)

        src = self.tmp_dir / "staging" / "0000021.unity3d"
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_bytes(b"UnityFS\x00test")
        dest_dir = self.tmp_dir / "Game" / "BepInEx" / "Translation" / "en" / "RedirectedResources"
        dest_dir.mkdir(parents=True, exist_ok=True)

        desc = OpenDocDescriptor(
            path=src, doc_kind="story", is_bundle=True, is_dirty=False, is_active=True,
            asset_name="storydata_0000021",
        )
        from core.inject_workflow import InjectDestinationInfo
        dest_info = InjectDestinationInfo(path=dest_dir, source="configured", auto_detected=False, exists=True)
        dlg = InjectDialog(app, docs=[desc], dest_info=dest_info, theme=app.theme)
        self._pump(app)
        badge = str(dlg._lbl_dest_badge.cget("text"))
        self.assertIn("Auto-renamed for game:", badge)
        self.assertIn("0000021.unity3d", badge)
        self.assertIn("storydata_0000021.unity3d", badge)
        dlg.destroy()
        self._pump(app)


if __name__ == "__main__":
    unittest.main()
