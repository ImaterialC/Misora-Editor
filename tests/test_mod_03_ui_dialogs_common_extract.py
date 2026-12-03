#!/usr/bin/env python3
"""Headless regression tests for the MOD-03 common dialog extraction."""

from __future__ import annotations

import runpy
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import misora
from ui.dialogs import common


class TestMod03UIDialogsCommonExtract(unittest.TestCase):
    def test_01_standalone_import_does_not_import_misora(self) -> None:
        code = (
            "import sys\n"
            "import ui.dialogs\n"
            "import ui.dialogs.common\n"
            "assert 'misora' not in sys.modules, 'ui.dialogs imported misora'\n"
        )
        result = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            result.returncode,
            0,
            msg=f"standalone ui.dialogs import failed\nstdout: {result.stdout}\nstderr: {result.stderr}",
        )

    def test_02_misora_reexports_preserve_object_identity(self) -> None:
        for name in (
            "safe_grab_release",
            "ProjectDiffDialog",
            "SupportMeDialog",
            "ScriptPastePreviewDialog",
            "AutoWordWrapDialog",
            "DIALOGUE_MAX_DIGITS",
            "DIALOGUE_MAX_LINES",
            "SUPPORT_URL_KOFI",
            "SUPPORT_URL_PATREON",
            "SUPPORT_URL_PAYPAL",
            "SUPPORT_CAPTION_EN",
            "SUPPORT_CAPTION_ID",
        ):
            with self.subTest(symbol=name):
                self.assertIs(getattr(misora, name), getattr(common, name))

    def test_03_support_dialog_honors_legacy_paypal_toggle(self) -> None:
        with mock.patch.object(misora, "SHOW_PAYPAL_BUTTON", False):
            self.assertFalse(common._resolve_show_paypal_button())
        with mock.patch.object(misora, "SHOW_PAYPAL_BUTTON", True):
            self.assertTrue(common._resolve_show_paypal_button())

    def test_04_safe_grab_release_accepts_none(self) -> None:
        self.assertIsNone(common.safe_grab_release(None))

    def test_05_symbol_indexer_recursively_includes_dialog_package(self) -> None:
        namespace = runpy.run_path(
            str(REPO_ROOT / "tools" / "generate_symbol_index.py"),
            run_name="mod03_symbol_index_generator",
        )
        indexed = set(namespace["indexed_paths"](REPO_ROOT))
        self.assertIn(REPO_ROOT / "ui" / "dialogs" / "__init__.py", indexed)
        self.assertIn(REPO_ROOT / "ui" / "dialogs" / "common.py", indexed)


if __name__ == "__main__":
    unittest.main()
