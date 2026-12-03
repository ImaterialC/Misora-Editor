#!/usr/bin/env python3
"""Headless regression tests for the MOD-02 standalone UI widget extraction."""

from __future__ import annotations

import dataclasses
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
from ui import widgets


class TestMod02UIWidgetsExtract(unittest.TestCase):
    def test_01_standalone_import_does_not_import_misora(self) -> None:
        code = (
            "import sys\n"
            "import ui.widgets\n"
            "assert 'misora' not in sys.modules, 'ui.widgets imported misora'\n"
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
            msg=f"standalone ui.widgets import failed\nstdout: {result.stdout}\nstderr: {result.stderr}",
        )

    def test_02_misora_reexports_preserve_object_identity(self) -> None:
        for name in (
            "ToolTip",
            "create_tooltip",
            "NguiColorPickerPopup",
            "_ProgressTask",
            "_ProgressTaskManager",
            "PRICONNE_SWATCHES",
        ):
            with self.subTest(symbol=name):
                self.assertIs(getattr(misora, name), getattr(widgets, name))

    def test_03_tooltip_work_area_resolution_honors_legacy_mock_patch(self) -> None:
        expected = (-1920, 0, 0, 1040)
        with mock.patch.object(
            misora, "_get_work_area", create=True, return_value=expected
        ) as patched:
            actual = widgets._resolve_work_area(120, 240, fallback_widget=None)
        self.assertEqual(actual, expected)
        patched.assert_called_once_with(120, 240, fallback_widget=None)

    def test_04_symbol_indexer_includes_ui_widgets(self) -> None:
        namespace = runpy.run_path(
            str(REPO_ROOT / "tools" / "generate_symbol_index.py"),
            run_name="mod02_symbol_index_generator",
        )
        indexed = namespace["indexed_paths"](REPO_ROOT)
        self.assertIn(REPO_ROOT / "ui" / "widgets.py", indexed)

    def test_05_progress_task_dataclass_contract(self) -> None:
        task_type = widgets._ProgressTask
        self.assertTrue(dataclasses.is_dataclass(task_type))
        self.assertEqual(
            [field.name for field in dataclasses.fields(task_type)],
            ["task_id", "label", "gen", "progress", "is_active"],
        )
        task = task_type("task-1", "Indexing", 7)
        self.assertEqual(task.task_id, "task-1")
        self.assertEqual(task.label, "Indexing")
        self.assertEqual(task.gen, 7)
        self.assertEqual(task.progress, -1.0)
        self.assertTrue(task.is_active)
        task.progress = 0.25
        task.is_active = False
        self.assertEqual(task.progress, 0.25)
        self.assertFalse(task.is_active)


if __name__ == "__main__":
    unittest.main()
