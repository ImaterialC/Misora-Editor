#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_stab_w2_01_t03_all_script_highlight.py
=================================================
Regression suite for STAB-W2-01 (T-03 / MAP-040 / MAP-041):
  - Single-active-card highlight invariant across All Script navigation,
    speaker pin, direct card clicks, Box 0 entry/exit, pool-card scroll reuse,
    lock-toggle / structural edits / lifecycle resets, S15 multi-select
    preservation, reserved lock slot x-position parity, and O(1) nav perf.
  - Uses ONE shared MisoraApp(show_splash=False) root in setUpClass/tearDownClass
    with explicit after/after_idle cancellation, destroy(), _default_root=None,
    and gc.collect().
"""

from __future__ import annotations

import gc
import shutil
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import misora  # noqa: E402
from core.story_ast import BoxSnapshot, Record, StoryDocument  # noqa: E402
from ui.theme_utils import get_all_script_card_palette  # noqa: E402


class TestStabW201T03AllScriptHighlight(unittest.TestCase):
    """Real-root regression tests for T-03 (MAP-040 / MAP-041)."""

    tmp_dir: Path
    config_path: Path
    orig_config_path: Path
    patches: list
    app: misora.MisoraApp

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = Path(tempfile.mkdtemp(prefix="misora_w2_01_"))
        cls.config_path = cls.tmp_dir / "misora_config.json"
        cls.config_path.write_text("{}", encoding="utf-8")
        cls.orig_config_path = misora.CONFIG_PATH
        cls.patches = [
            patch.object(misora, "CONFIG_PATH", cls.config_path),
            patch.object(misora.messagebox, "askyesno", return_value=True),
            patch.object(misora.messagebox, "askyesnocancel", return_value=False),
            patch.object(misora.messagebox, "showinfo", return_value=None),
            patch.object(misora.messagebox, "showwarning", return_value=None),
            patch.object(misora.messagebox, "showerror", return_value=None),
        ]
        for p in cls.patches:
            p.start()
        try:
            cls.app = misora.MisoraApp(restore_session=False, show_splash=False)
            cls.app._test_bypass_dialogs = True
            cls.app.geometry("1220x780+40+40")
            cls.app.withdraw()
            cls.app.backup_folder = str(cls.tmp_dir / "backups")
            cls.app.update_idletasks()
        except Exception:
            for p in reversed(cls.patches):
                try:
                    p.stop()
                except Exception:
                    pass
            misora.CONFIG_PATH = cls.orig_config_path
            shutil.rmtree(cls.tmp_dir, ignore_errors=True)
            raise

    @classmethod
    def tearDownClass(cls) -> None:
        app = getattr(cls, "app", None)
        if app is not None:
            try:
                if hasattr(app, "logger") and app.logger:
                    app.logger.close()
            except Exception:
                pass
            try:
                for job_id in app.tk.call("after", "info"):
                    try:
                        app.after_cancel(job_id)
                    except Exception:
                        pass
            except Exception:
                pass
            try:
                app.destroy()
            except Exception:
                pass
        tk._default_root = None
        for p in reversed(getattr(cls, "patches", [])):
            try:
                p.stop()
            except Exception:
                pass
        misora.CONFIG_PATH = cls.orig_config_path
        shutil.rmtree(cls.tmp_dir, ignore_errors=True)
        gc.collect()

    def setUp(self) -> None:
        app = self.app
        app.is_dirty = False
        app.open_documents.clear()
        app.current_box_idx = 0
        app.is_box0_active = False
        app._selected_boxes.clear()
        app._is_speaker_pinned = False
        app._pinned_speaker_name = None
        app._as_highlighted_idx = None
        app.var_select_box_mode.set(False)
        app.var_continuous_view.set(False)
        self._load_story(n_boxes=12, with_meta=True, name="w2_01_story.v2.txt")
        app.var_continuous_view.set(True)
        app._on_toggle_continuous_view()
        app.update_idletasks()

    def _load_story(self, n_boxes: int = 12, with_meta: bool = True, name: str = "story.v2.txt") -> Path:
        recs: list[Record] = []
        if with_meta:
            recs.extend([
                Record(cmd_id=0, cmd_name="fade", args=["Episode Title"]),
                Record(cmd_id=1, cmd_name="log", args=["Synopsis text."]),
                Record(cmd_id=32, cmd_name="cmd_32", args=["Chapter Sub"]),
            ])
        speakers = ["Pecorine", "Kokkoro", "Kyaru"]
        for i in range(n_boxes):
            if i > 0:
                recs.append(Record(cmd_id=10, cmd_name="touch", args=[]))
            recs.append(Record(cmd_id=6, cmd_name="print", args=[speakers[i % 3], f"Box {i + 1} line."]))
        doc = StoryDocument(recs)
        p = self.tmp_dir / name
        p.write_text(doc.to_v2_text(), encoding="utf-8")
        self.app.open_file(p, reload_from_disk=True)
        self.app.update_idletasks()
        return p

    def _highlighted_visible_indices(self) -> list[int]:
        hl = self.app.theme["highlight_bg"]
        out: list[int] = []
        for b_idx, card in sorted(self.app._as_visible_cards.items()):
            if card.winfo_exists() and card.cget("bg") == hl:
                out.append(b_idx)
        return out

    def _assert_single_active(self, expected_idx: int) -> None:
        hl_list = self._highlighted_visible_indices()
        self.assertEqual(hl_list, [expected_idx], f"Expected strictly [{expected_idx}] highlighted, got {hl_list}")
        card = self.app._as_visible_cards[expected_idx]
        self.assertEqual(card.cget("highlightbackground"), self.app.theme["misora_pink"])
        self.assertIn("▶", card.lbl_badge.cget("text"))
        for b_idx, c in self.app._as_visible_cards.items():
            if b_idx != expected_idx and c.winfo_exists():
                if b_idx in self.app._selected_boxes:
                    bg = get_all_script_card_palette(self.app.theme, is_active=False, is_selected=True)["card_bg"]
                    self.assertNotIn(bg, (self.app.theme["bg_panel"], self.app.theme["highlight_bg"]))
                else:
                    bg = self.app.theme["bg_panel"]
                self.assertEqual(c.cget("bg"), bg)
                self.assertIn("◆", c.lbl_badge.cget("text"))

    def test_01_repro1_repro2_pin_on_navigation_single_active(self) -> None:
        """Repro 1 & 2: Pin ON + on_next_box/on_prev_box keeps strictly 1 active card and leaves _selected_boxes empty."""
        app = self.app
        for sel_mode in (False, True):
            with self.subTest(select_box_mode=sel_mode):
                app.var_select_box_mode.set(sel_mode)
                app._on_toggle_select_box_mode()
                app._selected_boxes.clear()
                app._is_speaker_pinned = True
                app._pinned_speaker_name = "Pecorine"
                app._focus_continuous_box(0)
                self._assert_single_active(0)

                app.on_next_box()
                self._assert_single_active(3)
                app.on_next_box()
                self._assert_single_active(6)
                app.on_prev_box()
                self._assert_single_active(3)
                app.on_prev_box()
                self._assert_single_active(0)

                self.assertEqual(app._selected_boxes, set())
                for c in app._as_visible_cards.values():
                    if c.winfo_exists():
                        txt = c.lbl_sel.cget("text")
                        self.assertNotIn("[x]", txt)

    def test_02_repro8_pin_off_navigation_and_jump_index0_safe(self) -> None:
        """Repro 8: Pin OFF + Select Box OFF navigation and _jump_to_speaker preserve strictly 1 active card (incl. idx 0)."""
        app = self.app
        self._assert_single_active(0)

        # 0 -> 1 -> 2 -> 1 -> 0 (guards index-0 `is not None` discipline)
        app.on_next_box()
        self._assert_single_active(1)
        app.on_next_box()
        self._assert_single_active(2)
        app.on_prev_box()
        self._assert_single_active(1)
        app.on_prev_box()
        self._assert_single_active(0)

        # _jump_to_speaker across visible cards
        app._jump_to_speaker("Kyaru")
        self._assert_single_active(2)
        app._jump_to_speaker("Pecorine")
        self._assert_single_active(0)

    def test_03_repro6_repro7_card_click_interleaved_with_nav(self) -> None:
        """Repro 6 & 7: Direct _on_as_card_click interleaved with on_next_box/Pin leaves zero orphan highlights."""
        app = self.app
        app._on_as_card_click(app._as_visible_cards[2])
        self._assert_single_active(2)
        app.on_next_box()
        self._assert_single_active(3)
        app._on_as_card_click(app._as_visible_cards[0])
        self._assert_single_active(0)

        app._is_speaker_pinned = True
        app._pinned_speaker_name = "Kokkoro"
        app.on_next_box()
        self._assert_single_active(1)
        app._on_as_card_click(app._as_visible_cards[2])
        self._assert_single_active(2)

    def test_04_box0_entry_exit_zero_dialogue_highlighted(self) -> None:
        """Entering Box 0 leaves 0 dialogue cards highlighted and preserves Box 0 styling; returning restores 1."""
        app = self.app
        self._assert_single_active(0)

        app.on_prev_box()  # enters Box 0
        self.assertTrue(app.is_box0_active)
        self.assertEqual(self._highlighted_visible_indices(), [])
        self.assertEqual(app._as_highlighted_idx, -1)
        self.assertEqual(app._as_box0_card.hdr.cget("bg"), app.theme["highlight_bg"])

        app.on_next_box()  # returns to Box 0 -> Dialogue 0
        self.assertFalse(app.is_box0_active)
        self._assert_single_active(0)
        self.assertNotEqual(app._as_box0_card.hdr.cget("bg"), app.theme["highlight_bg"])

        app._on_as_box0_click()
        self.assertTrue(app.is_box0_active)
        self.assertEqual(self._highlighted_visible_indices(), [])
        app._focus_continuous_box(2)
        self._assert_single_active(2)

    def test_05_map041_real_canvas_scroll_reuse_force_rebind_false(self) -> None:
        """MAP-041: Scrolling off-screen and back (force_rebind=False) never leaves stale highlight on recycled cards."""
        app = self.app
        self._load_story(n_boxes=35, with_meta=True, name="w2_01_scroll35.v2.txt")
        app.var_continuous_view.set(True)
        app._render_continuous_view()
        app.update_idletasks()

        # Activate box 1 (visible at top), scroll far down, activate box 25, scroll back to top
        app._focus_continuous_box(1)
        app.update()
        self._assert_single_active(1)

        app._as_scroll_y = float(app._as_total_height)
        app._layout_as_visible_cards()
        app.update()
        self.assertEqual(self._highlighted_visible_indices(), [])

        app._focus_continuous_box(25)
        app.update()
        self._assert_single_active(25)

        app._as_scroll_y = 0.0
        app._layout_as_visible_cards()
        app.update()
        self.assertIn(1, app._as_visible_cards)
        self.assertEqual(app._as_visible_cards[1].cget("bg"), app.theme["bg_panel"])
        self._assert_single_active(25 if 25 in app._as_visible_cards else -999) if 25 in app._as_visible_cards else self.assertEqual(self._highlighted_visible_indices(), [])

        # Also test force_rebind=False reuse branch directly when card stays in reused_cards
        app._focus_continuous_box(1)
        app.update()
        self._assert_single_active(1)
        app.current_box_idx = 2
        app._layout_as_visible_cards(force_rebind=False)
        self._assert_single_active(2)

    def test_06_lock_toggle_structural_shift_and_lifecycle_resets(self) -> None:
        """_on_toggle_card_lock, structural insert/delete, and open/close/view-toggle reset highlight cleanly."""
        app = self.app
        app._focus_continuous_box(2)
        self._assert_single_active(2)

        # Clicking lock on non-active card 0 moves active to 0 and clears 2
        app._on_toggle_card_lock(0)
        self._assert_single_active(0)

        # Structural insert at 0 shifts cards; re-render preserves strictly 1 active card
        snap = BoxSnapshot(speaker="Pecorine", voice_cue="", kind="print", seg_texts=["Inserted"])
        app.current_doc.insert_box(0, snap)
        app.current_box_idx = 1
        app._render_continuous_view()
        self._assert_single_active(1)

        # View toggle resets _as_highlighted_idx
        app.var_continuous_view.set(False)
        app._on_toggle_continuous_view()
        self.assertIsNone(app._as_highlighted_idx)
        app.var_continuous_view.set(True)
        app._on_toggle_continuous_view()
        self._assert_single_active(1)

        # Lifecycle open_file & close_file reset stale _as_highlighted_idx cleanly
        p2 = self._load_story(n_boxes=4, with_meta=False, name="w2_01_second.v2.txt")
        self._assert_single_active(0)
        app.is_dirty = False
        app.open_documents[p2]["dirty"] = False
        self.assertTrue(app.close_file(p2))
        self._assert_single_active(1)
        # Closing remaining file resets to empty state with _as_highlighted_idx == None
        for rem in list(app.open_documents.keys()):
            app.is_dirty = False
            app.open_documents[rem]["dirty"] = False
            self.assertTrue(app.close_file(rem))
        self.assertIsNone(app._as_highlighted_idx)

    def test_07_s15_multiselect_lock_slot_parity_and_o1_perf(self) -> None:
        """S15 multi-select preserved, lock slot x-position unchanged, and 0 _render_continuous_view calls on nav."""
        app = self.app
        app.var_select_box_mode.set(True)
        app._on_toggle_select_box_mode()
        app.update()

        card0 = app._as_visible_cards[0]
        lock_x_on = card0.lbl_lock.winfo_rootx()

        # Select boxes 0 and 2, then navigate with Pin ON & OFF
        app._on_as_card_sel_click(app._as_visible_cards[0])
        app._on_as_card_sel_click(app._as_visible_cards[2])
        self.assertEqual(app._selected_boxes, {0, 2})

        with patch.object(app, "_render_continuous_view", wraps=app._render_continuous_view) as spy_render:
            app.on_next_box()
            self._assert_single_active(1)
            app._is_speaker_pinned = True
            app._pinned_speaker_name = "Pecorine"
            app.on_next_box()
            self._assert_single_active(3)
            app._on_as_card_click(app._as_visible_cards[0])
            self._assert_single_active(0)
            self.assertEqual(spy_render.call_count, 0, "Navigation must NOT call _render_continuous_view()")

        self.assertEqual(app._selected_boxes, {0, 2})
        app.var_select_box_mode.set(False)
        app._on_toggle_select_box_mode()
        app.update()
        lock_x_off = app._as_visible_cards[0].lbl_lock.winfo_rootx()
        self.assertEqual(lock_x_on, lock_x_off, "S15 reserved lock slot x-position must not shift")


if __name__ == "__main__":
    unittest.main()
