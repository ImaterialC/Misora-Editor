#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T-04 (u-02) Verification Suite: Line 4+ Overflow Highlight & 54/54d Numerator Boundary."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

import misora  # noqa: E402
from core.story_ast import Record, StoryDocument  # noqa: E402


class _T04OverflowTestBase(unittest.TestCase):
    """Isolated MisoraApp harness for T-04 probes and regression guards."""

    def setUp(self) -> None:
        self.temp_dir = Path(tempfile.mkdtemp(prefix="misora_t04_"))
        self.addCleanup(shutil.rmtree, self.temp_dir, True)

        self.config_path = self.temp_dir / "misora_config.json"
        self.config_path.write_text("{}", encoding="utf-8")

        self._orig_config_path = misora.CONFIG_PATH
        self.addCleanup(setattr, misora, "CONFIG_PATH", self._orig_config_path)
        misora.CONFIG_PATH = self.config_path

        mb_patch = mock.patch.object(misora, "messagebox")
        mb_patch.start()
        self.addCleanup(mb_patch.stop)

        self.app = misora.MisoraApp(restore_session=False, show_splash=False)
        self.addCleanup(self._safe_destroy_app)
        self.app._test_bypass_dialogs = True
        self.app.backup_folder = str(self.temp_dir / "backups")
        self.app.withdraw()
        self.app.update_idletasks()

    def _safe_destroy_app(self) -> None:
        app = getattr(self, "app", None)
        if app is not None:
            try:
                app.destroy()
            except Exception:
                pass
            self.app = None

    def _open_story(self, records: list[Record], name: str = "t04_story.v2.txt") -> Path:
        doc = StoryDocument(records)
        p = self.temp_dir / name
        p.write_text(doc.to_v2_text(), encoding="utf-8")
        self.app.open_file(p, reload_from_disk=True)
        self.app.var_continuous_view.set(False)
        self.app.var_preview_compiled.set(False)
        self.app._update_views()
        self.app.update_idletasks()
        return p

    @staticmethod
    def _tag_ranges(widget, tag_name: str) -> tuple[str, ...]:
        return tuple(str(idx) for idx in widget.tag_ranges(tag_name))

    def _expected_ov_fg(self) -> str:
        from core.ruler_tiers import get_tier_palette
        return get_tier_palette(self.app._is_light_theme())[2]["fg"]

    def _expected_tier_fg(self, tier: int) -> str:
        from core.ruler_tiers import get_tier_palette
        return get_tier_palette(self.app._is_light_theme())[tier]["fg"]


class TestT04DefectProbes(_T04OverflowTestBase):
    """4 failing-first Probes for T-04 (MUST fail pre-patch with 0 errors, pass post-patch)."""

    def test_probe_1_line4_gets_line_overflow_tag_in_dialogue(self) -> None:
        """Probe 1: 4-line short text gets line_overflow highlight across line 4 and red 4/3L header."""
        self._open_story([
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "L1\nL2\nL3\nLine 4"]),
        ])
        ranges = self._tag_ranges(self.app.txt_dialogue, "line_overflow")
        self.assertEqual(ranges, ("4.0", "4.6"))
        self.assertEqual(str(self.app.lbl_char_overflow.cget("text")), "5/66d · 4/3L · T3")
        self.assertEqual(str(self.app.lbl_char_overflow.cget("fg")), self._expected_tier_fg(3))

    def test_probe_2_line5_gets_line_overflow_tag_in_dialogue(self) -> None:
        """Probe 2: 5-line short text gets line_overflow highlight on both line 4 and line 5."""
        self._open_story([
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "L1\nL2\nL3\nLine 4\nLine 5"]),
        ])
        ranges = self._tag_ranges(self.app.txt_dialogue, "line_overflow")
        self.assertEqual(ranges, ("4.0", "4.6", "5.0", "5.6"))
        self.assertEqual(str(self.app.lbl_char_overflow.cget("text")), "5/75+d · 5/3L · T5")
        self.assertEqual(str(self.app.lbl_char_overflow.cget("fg")), self._expected_tier_fg(5))

    def test_probe_3_boundary_54d_numerator_shows_gt_prefix(self) -> None:
        """Probe 3: Sub-digit overflow (541px -> round 54) shows '>54/54d' RED; 546px -> '55/54d' RED."""
        self._open_story([
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Placeholder"]),
        ])
        sub_digit_metrics = {
            "safe_w": 540,
            "digit_w": 10.0,
            "line_count": 1,
            "has_line_overflow": False,
            "has_width_overflow": True,
            "lines": [{"line_no": 1, "pixel_width": 541, "overflow_raw_start": 53, "raw_len": 54}],
        }
        normal_55_metrics = {
            "safe_w": 540,
            "digit_w": 10.0,
            "line_count": 1,
            "has_line_overflow": False,
            "has_width_overflow": True,
            "lines": [{"line_no": 1, "pixel_width": 546, "overflow_raw_start": 54, "raw_len": 55}],
        }
        with mock.patch.object(self.app, "_measure_dialogue_metrics", return_value=sub_digit_metrics):
            self.app._update_char_overflow_indicator("x" * 54)
        self.assertEqual(str(self.app.lbl_char_overflow.cget("text")), ">54/59d · 1/3L · T2")
        self.assertEqual(str(self.app.lbl_char_overflow.cget("fg")), self._expected_ov_fg())

        with mock.patch.object(self.app, "_measure_dialogue_metrics", return_value=normal_55_metrics):
            self.app._update_char_overflow_indicator("x" * 55)
        self.assertEqual(str(self.app.lbl_char_overflow.cget("text")), "55/59d · 1/3L · T2")
        self.assertEqual(str(self.app.lbl_char_overflow.cget("fg")), self._expected_ov_fg())

    def test_probe_4_line4_with_width_overflow_highlights_full_line(self) -> None:
        """Probe 4: Line 4 that also exceeds 54d highlights from 4.0..4.end (not only 4.<ov_start>..4.end)."""
        overwide_l4 = "1234567890" * 6
        self._open_story([
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", f"L1\nL2\nL3\n{overwide_l4}"]),
        ])
        ranges = self._tag_ranges(self.app.txt_dialogue, "line_overflow")
        self.assertEqual(ranges, ("4.0", f"4.{len(overwide_l4)}"))


class TestT04RegressionGuards(_T04OverflowTestBase):
    """8 Regression Guards for T-04 (MUST pass both pre-patch and post-patch)."""

    def test_guard_1_width_overflow_still_tagged(self) -> None:
        """Guard 1: Horizontal width overflow on line 1 remains tagged from overflow_raw_start to 1.end."""
        overwide = "1234567890" * 6
        self._open_story([
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", overwide]),
        ])
        metrics = self.app._measure_dialogue_metrics(overwide)
        ov_start = metrics["lines"][0]["overflow_raw_start"]
        self.assertIsNotNone(ov_start)
        ranges = self._tag_ranges(self.app.txt_dialogue, "line_overflow")
        self.assertEqual(ranges, (f"1.{ov_start}", f"1.{len(overwide)}"))

    def test_guard_2_gutter_overflow_line4_still_tagged(self) -> None:
        """Guard 2: Gutter line-number widget keeps gutter_overflow tag on lines 4+."""
        self._open_story([
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "L1\nL2\nL3\nLine 4"]),
        ])
        gutter_ranges = self._tag_ranges(self.app.gutter_clean, "gutter_overflow")
        self.assertTrue(len(gutter_ranges) >= 2)
        self.assertEqual(gutter_ranges[0], "4.0")

    def test_guard_3_all_script_cards_zero_overflow(self) -> None:
        """Guard 3: All Script virtualized cards keep zero line_overflow and gutter_overflow markers."""
        overwide = "1234567890" * 6
        self._open_story([
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", f"{overwide}\nL2\nL3\nLine 4"]),
        ])
        self.app.var_continuous_view.set(True)
        self.app._on_toggle_continuous_view()
        self.app.update_idletasks()
        card0 = self.app._as_visible_cards.get(0)
        self.assertIsNotNone(card0)
        self.assertEqual(self._tag_ranges(card0.txt_body, "line_overflow"), ())
        self.assertEqual(self._tag_ranges(card0.txt_body, "gutter_overflow"), ())

    def test_guard_4_preview_zero_overflow(self) -> None:
        """Guard 4: Dialogue Preview keeps zero line_overflow tags even on 4-line + wide boxes."""
        overwide = "1234567890" * 6
        self._open_story([
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", f"{overwide}\nL2\nL3\nLine 4"]),
        ])
        self.app.var_preview_compiled.set(True)
        self.app._on_toggle_preview_compiled()
        self.app.update_idletasks()
        self.assertEqual(self._tag_ranges(self.app.txt_dialogue_preview, "line_overflow"), ())

    def test_guard_5_quick_edit_zero_overflow(self) -> None:
        """Guard 5: Unified Quick Edit retains zero line_overflow and gutter_overflow markers."""
        overwide = "1234567890" * 6
        self._open_story([
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", f"{overwide}\nL2\nL3\nLine 4"]),
        ])
        self.app._switch_bottom_tab("quick_edit")
        self.app.update_idletasks()
        self.assertEqual(self._tag_ranges(self.app.txt_quick_edit, "line_overflow"), ())
        self.assertEqual(self._tag_ranges(self.app.txt_quick_edit, "gutter_overflow"), ())

    def test_guard_6_box0_immune(self) -> None:
        """Guard 6: Box 0 remains unmeasured with zero overflow highlights."""
        self._open_story([
            Record(cmd_id=0, cmd_name="fade", args=["1234567890" * 7]),
            Record(cmd_id=1, cmd_name="log", args=["L1\nL2\nL3\nLine 4"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Hello"]),
        ])
        self.app.is_box0_active = True
        self.app._update_views()
        self.app.update_idletasks()
        self.assertRegex(str(self.app.lbl_char_overflow.cget("text")), r"^\d+/57d · \d+/5L$")
        self.assertEqual(self._tag_ranges(self.app.txt_dialogue, "line_overflow"), ())

    def test_guard_7_header_label_muted_at_54d_no_width_overflow(self) -> None:
        """Guard 7: Exact 540px/540px without width overflow stays muted '54/54d · 1/3L' with no '>'."""
        self._open_story([
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Placeholder"]),
        ])
        exact_54_metrics = {
            "safe_w": 540,
            "digit_w": 10.0,
            "line_count": 1,
            "has_line_overflow": False,
            "has_width_overflow": False,
            "lines": [{"line_no": 1, "pixel_width": 540, "overflow_raw_start": None, "raw_len": 54}],
        }
        with mock.patch.object(self.app, "_measure_dialogue_metrics", return_value=exact_54_metrics):
            self.app._update_char_overflow_indicator("x" * 54)
        self.assertEqual(str(self.app.lbl_char_overflow.cget("text")), "54/54d · 1/3L")
        self.assertEqual(str(self.app.lbl_char_overflow.cget("fg")), self.app.theme["fg_muted"])

    def test_guard_8_line3_no_overflow_tag(self) -> None:
        """Guard 8: 3-line non-width-overflow text produces zero line_overflow ranges."""
        self._open_story([
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Line 1\nLine 2\nLine 3"]),
        ])
        self.assertEqual(self._tag_ranges(self.app.txt_dialogue, "line_overflow"), ())
        self.assertEqual(self._tag_ranges(self.app.gutter_clean, "gutter_overflow"), ())


if __name__ == "__main__":
    unittest.main()
