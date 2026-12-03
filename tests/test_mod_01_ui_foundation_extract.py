"""Pure, headless regression tests for the MOD-01 UI foundation extraction."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


class TestMod01UIFoundationExtract(unittest.TestCase):
    def test_ui_modules_import_without_importing_misora(self) -> None:
        code = (
            "import sys; import ui.geometry; import ui.theme_utils; "
            "assert 'misora' not in sys.modules"
        )
        subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )

    def test_misora_reexports_preserve_object_identity(self) -> None:
        import misora
        from ui import geometry, theme_utils

        for name in (
            "_get_work_area", "init_process_dpi_awareness",
            "_parse_tk_geometry", "_resolve_persistable_window_geometry",
            "sanitize_window_geometry",
        ):
            with self.subTest(module="geometry", symbol=name):
                self.assertIs(getattr(misora, name), getattr(geometry, name))
        for name in (
            "HEX_COLOR_RE", "THEME_PRESETS", "wcag_relative_luminance",
            "wcag_contrast_ratio", "best_contrast_fg",
            "_ensure_wcag_fg", "_wcag_muted_fg",
        ):
            with self.subTest(module="theme_utils", symbol=name):
                self.assertIs(getattr(misora, name), getattr(theme_utils, name))

    def test_legacy_mock_patches_reach_geometry_module(self) -> None:
        import misora
        from ui import geometry

        class FallbackWidget:
            def winfo_screenwidth(self) -> int:
                return 1600

            def winfo_screenheight(self) -> int:
                return 900

        with (
            mock.patch.object(misora.sys, "platform", "win32"),
            mock.patch.object(
                misora.ctypes, "WinDLL",
                side_effect=OSError("user32 unavailable"), create=True,
            ) as win_dll,
        ):
            result = geometry._get_work_area(10, 20, fallback_widget=FallbackWidget())
        self.assertEqual(result, (0, 0, 1600, 900))
        win_dll.assert_called_once_with("user32", use_last_error=True)

    def test_geometry_helpers_keep_existing_contract(self) -> None:
        from ui.geometry import (
            _parse_tk_geometry, _resolve_persistable_window_geometry,
            sanitize_window_geometry,
        )
        self.assertEqual(_parse_tk_geometry("1200x800+-1920+0"), (1200, 800, -1920, 0))
        self.assertIsNone(_parse_tk_geometry("0x800+0+0"))
        self.assertEqual(
            sanitize_window_geometry("1200x800+2500+200", 1920, 1080,
                                      work_area=(0, 0, 1920, 1040)),
            "1200x800+720+200",
        )
        self.assertEqual(
            sanitize_window_geometry("3000x2000+0+0", 1920, 1080,
                                      work_area=(0, 0, 320, 240)),
            "320x240+0+0",
        )
        app = SimpleNamespace(
            _saved_geometry="1200x800+10+10",
            state=lambda: "iconic",
            geometry=lambda: "1x1+0+0",
        )
        self.assertEqual(_resolve_persistable_window_geometry(app), "1200x800+10+10")

    def test_wcag_color_helpers_keep_existing_contract(self) -> None:
        from ui.theme_utils import (
            _ensure_wcag_fg, _wcag_muted_fg, best_contrast_fg,
            wcag_contrast_ratio, wcag_relative_luminance,
        )
        self.assertAlmostEqual(wcag_relative_luminance("#ffffff"), 1.0)
        self.assertAlmostEqual(wcag_contrast_ratio("#000000", "#ffffff"), 21.0)
        self.assertEqual(best_contrast_fg("#ffffff"), "#14141a")
        self.assertEqual(_ensure_wcag_fg("#777777", "#ffffff"), "#14141a")
        muted = _wcag_muted_fg("#777777", "#ffffff", "#14141a")
        self.assertGreaterEqual(wcag_contrast_ratio(muted, "#ffffff"), 4.6)

    def test_symbol_indexer_recursively_includes_ui_package(self) -> None:
        from tools.generate_symbol_index import indexed_paths
        paths = {p.relative_to(ROOT).as_posix() for p in indexed_paths(ROOT)}
        self.assertTrue({
            "ui/__init__.py", "ui/geometry.py", "ui/theme_utils.py"
        }.issubset(paths))


if __name__ == "__main__":
    unittest.main()
