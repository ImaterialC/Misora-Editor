#!/usr/bin/env python3
"""Headless regression tests for the MOD-04 MTL dialog extraction."""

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
from ui.dialogs import mtl


class TestMod04UIDialogsMtlExtract(unittest.TestCase):
    def test_01_standalone_import_does_not_import_misora(self) -> None:
        code = (
            "import sys\n"
            "import ui.dialogs.mtl\n"
            "assert 'misora' not in sys.modules, 'ui.dialogs.mtl imported misora'\n"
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
            msg=f"standalone MTL import failed\nstdout: {result.stdout}\nstderr: {result.stderr}",
        )

    def test_02_misora_reexports_preserve_object_identity(self) -> None:
        for name in (
            "MTLSettingsDialog",
            "AIPromptSettingsDialog",
            "TranslatorAssistantDialog",
            "BatchTranslateDialog",
        ):
            with self.subTest(symbol=name):
                self.assertIs(getattr(misora, name), getattr(mtl, name))

    def test_03_legacy_worker_helpers_remain_patchable(self) -> None:
        sentinels = {
            "translate_async": mock.Mock(),
            "_get_box_uid": mock.Mock(),
            "_put_queue_cancellable": mock.Mock(),
            "_hash_mtl_source": mock.Mock(),
        }
        resolvers = {
            "translate_async": mtl._resolve_translate_async,
            "_get_box_uid": mtl._resolve_get_box_uid,
            "_put_queue_cancellable": mtl._resolve_put_queue_cancellable,
            "_hash_mtl_source": mtl._resolve_hash_mtl_source,
        }
        for name, resolver in resolvers.items():
            with self.subTest(symbol=name):
                with mock.patch.object(misora, name, sentinels[name]):
                    self.assertIs(resolver(), sentinels[name])

    def test_04_symbol_indexer_recursively_includes_mtl_module(self) -> None:
        namespace = runpy.run_path(
            str(REPO_ROOT / "tools" / "generate_symbol_index.py"),
            run_name="mod04_symbol_index_generator",
        )
        indexed = set(namespace["indexed_paths"](REPO_ROOT))
        self.assertIn(REPO_ROOT / "ui" / "dialogs" / "mtl.py", indexed)

    def test_05_hyg08_dialog_contracts_remain_intact(self) -> None:
        self.assertTrue(hasattr(mtl.TranslatorAssistantDialog, "_toggle_pin_top"))
        self.assertFalse(hasattr(mtl.BatchTranslateDialog, "_toggle_pin_top"))
        import inspect

        source = inspect.getsource(mtl.AIPromptSettingsDialog)
        self.assertIn("Include Speaker Names in CSIF headers (@@Speaker / @@_)", source)


if __name__ == "__main__":
    unittest.main()
