#!/usr/bin/env python3
"""Headless regression tests for the MOD-05 XUAT dialog extraction."""

from __future__ import annotations

import os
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
from ui.dialogs import xuat


class TestMod05UIDialogsXuatExtract(unittest.TestCase):
    def test_01_standalone_import_does_not_import_misora(self) -> None:
        code = (
            "import sys\n"
            "import ui.dialogs.xuat\n"
            "assert 'misora' not in sys.modules, 'ui.dialogs.xuat imported misora'\n"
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
            msg=f"standalone XUAT import failed\nstdout: {result.stdout}\nstderr: {result.stderr}",
        )

    def test_02_legacy_reexports_preserve_object_identity(self) -> None:
        for name in (
            "ImportFromXUATDialog",
            "XuatCleanupSettingsDialog",
            "XuatCleanupDialog",
            "_XuatBoxSnapshot",
            "_XuatDocSnapshot",
        ):
            with self.subTest(symbol=name):
                self.assertIs(getattr(misora, name), getattr(xuat, name))

    def test_03_legacy_dynamic_helper_and_cross_dialog_seams(self) -> None:
        self.assertIs(xuat.messagebox, misora.messagebox)
        self.assertIs(xuat.filedialog, misora.filedialog)
        self.assertIs(xuat.ttk, misora.ttk)

        fallback_names = (
            "analyze_story_matches",
            "normalize_xuat_key",
            "build_xuat_index",
            "classify_cleanup_candidates",
            "apply_duplicate_scope",
            "validate_archive_target",
            "default_archive_dir",
            "execute_cleanup",
            "delete_empty_xuat_files",
            "safe_grab_release",
            "create_tooltip",
            "best_contrast_fg",
            "apply_window_icon",
        )
        for name in fallback_names:
            fallback = getattr(xuat, name)
            sentinel = mock.Mock(name=f"legacy_{name}")
            with self.subTest(symbol=name), mock.patch.object(misora, name, sentinel):
                self.assertIs(xuat._resolve_legacy_callable(name, fallback), sentinel)

        special_fallbacks = {
            "_get_box_uid": xuat._fallback_get_box_uid,
            "make_collision_resistant_backup_path": xuat._fallback_make_collision_resistant_backup_path,
        }
        for name, fallback in special_fallbacks.items():
            sentinel = mock.Mock(name=f"legacy_{name}")
            with self.subTest(symbol=name), mock.patch.object(misora, name, sentinel):
                self.assertIs(xuat._resolve_legacy_callable(name, fallback), sentinel)

        replacement = mock.Mock(name="patched_XuatCleanupDialog")
        with mock.patch.object(misora, "XuatCleanupDialog", replacement):
            self.assertIs(
                xuat._resolve_legacy_symbol("XuatCleanupDialog", xuat.XuatCleanupDialog),
                replacement,
            )

    def test_04_static_helper_parity(self) -> None:
        sample = REPO_ROOT / "tests" / "sample_story.txt"
        expected = os.path.normcase(os.path.normpath(str(sample.resolve())))
        self.assertEqual(xuat.ImportFromXUATDialog._norm_file_str(sample), expected)
        self.assertEqual(xuat.ImportFromXUATDialog._norm_file_str(None), "")

        self.assertEqual(
            xuat.XuatCleanupDialog._format_scan_progress(0, 9),
            "Pass 1/3 — Matching applied imports (0/3)...",
        )
        self.assertEqual(
            xuat.XuatCleanupDialog._format_scan_progress(4, 9),
            "Pass 2/3 — Finding duplicate key occurrences (1/3)...",
        )
        self.assertEqual(
            xuat.XuatCleanupDialog._format_scan_progress(1, 2),
            "Scanning XUAT entries... (1/2)",
        )

    def test_05_symbol_indexer_recursively_includes_xuat_module(self) -> None:
        namespace = runpy.run_path(
            str(REPO_ROOT / "tools" / "generate_symbol_index.py"),
            run_name="mod05_symbol_index_generator",
        )
        indexed = set(namespace["indexed_paths"](REPO_ROOT))
        self.assertIn(REPO_ROOT / "ui" / "dialogs" / "xuat.py", indexed)


if __name__ == "__main__":
    unittest.main()
