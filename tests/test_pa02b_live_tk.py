"""Live Windows 11 Tkinter tests for PA-02b Dual View, QA fixes, left-rail cards, and Options modal."""
from __future__ import annotations

import gc
import json
import shutil
import sys
import tempfile
import time
import tkinter as tk
import unittest
import weakref
from pathlib import Path
from unittest.mock import patch

TESTS_DIR = Path(__file__).resolve().parent
MISORA_DIR = TESTS_DIR.parent
if str(MISORA_DIR) not in sys.path:
    sys.path.insert(0, str(MISORA_DIR))

import misora as misora_app
from core.story_ast import Record, StoryDocument
from ui.dialogs.options_modal import CATEGORIES
from ui.mixins.bottom_dock import _compute_readonly_tint
from ui.theme_utils import wcag_contrast_ratio


def _make_v2_script(path: Path, box_count: int = 3) -> Path:
    records = [
        Record(cmd_id=0, cmd_name="title", args=["Chapter 1"]),
        Record(cmd_id=32, cmd_name="subtitle", args=["Opening"]),
        Record(cmd_id=1, cmd_name="log", args=["Summary synopsis line for Box 0 Dual View wrapping verification."]),
    ]
    for idx in range(box_count):
        actor = "Pecorine" if idx % 2 == 0 else "Kokkoro"
        records.append(Record(cmd_id=12, cmd_name="touch", args=[f"vo_adv_1001001_{idx + 1:03d}"]))
        records.append(
            Record(
                cmd_id=6,
                cmd_name="print",
                args=[actor, f"日本語セリフ{idx + 1}\\n二行目テスト"],
            )
        )
        records.append(Record(cmd_id=10, cmd_name="touch", args=[]))
    doc = StoryDocument(records)
    path.write_text(doc.to_v2_text(), encoding="utf-8")
    return path


def _make_multiseg_and_box1_script(path: Path) -> Path:
    """Reproduce 0000011.unity3d Box 1 (DEC-07 space sentinels) and Box 2 (5 inline-pause segs)."""
    records = [
        Record(cmd_id=12, cmd_name="touch", args=["vo_adv_0000011_000"]),
        Record(cmd_id=6, cmd_name="print", args=["？？？", " "]),
        Record(cmd_id=6, cmd_name="print", args=["？？？", " "]),
        Record(cmd_id=10, cmd_name="touch", args=[]),
        Record(cmd_id=12, cmd_name="touch", args=["vo_adv_0000011_001"]),
        Record(cmd_id=6, cmd_name="print", args=["覇瞳皇帝", "プリンセスナイト……"]),
        Record(cmd_id=6, cmd_name="print", args=["覇瞳皇帝", "\\nまさかアナタたちがここまでやるなんて……"]),
        Record(cmd_id=6, cmd_name="print", args=["覇瞳皇帝", "\\nでもこれが最後よ。"]),
        Record(cmd_id=6, cmd_name="print", args=["覇瞳皇帝", "全て……"]),
        Record(cmd_id=6, cmd_name="print", args=["覇瞳皇帝", "終わらせてあげる！"]),
        Record(cmd_id=10, cmd_name="touch", args=[]),
    ]
    doc = StoryDocument(records)
    path.write_text(doc.to_v2_text(), encoding="utf-8")
    return path


class TestPA02bLiveTk(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="pa02b_live_"))
        self._orig_config_path = misora_app.CONFIG_PATH
        self._config_path = self.tmp_dir / "misora_config_test.json"
        self._config_path.write_text("{}", encoding="utf-8")
        misora_app.CONFIG_PATH = self._config_path
        self.app = None
        self._patches = [
            patch.object(misora_app.messagebox, "askyesno", return_value=False),
            patch.object(misora_app.messagebox, "askyesnocancel", return_value=False),
            patch.object(misora_app.messagebox, "showinfo", return_value=None),
            patch.object(misora_app.messagebox, "showwarning", return_value=None),
            patch.object(misora_app.messagebox, "showerror", return_value=None),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        try:
            if self.app is not None:
                try:
                    self.app.destroy()
                except Exception:
                    pass
                self.app = None
        finally:
            for p in reversed(self._patches):
                try:
                    p.stop()
                except Exception:
                    pass
            misora_app.CONFIG_PATH = self._orig_config_path
            shutil.rmtree(self.tmp_dir, ignore_errors=True)
            gc.collect()

    def _make_app(self, geometry: str = "1280x800+40+40") -> misora_app.MisoraApp:
        app = misora_app.MisoraApp(restore_session=False, show_splash=False)
        app.geometry(geometry)
        app.update_idletasks()
        app.update()
        self.app = app
        return app

    def test_01_dialogue_dual_symmetry_box1_multiseg_and_dirty_restore_prompt(self):
        app = self._make_app()
        v2_path = _make_multiseg_and_box1_script(self.tmp_dir / "box1_multiseg.v2.txt")
        app.open_file(v2_path)
        app.update_idletasks()
        app.update()

        dual = app._dual_view_controller
        self.assertFalse(dual.active)
        self.assertEqual(app.btn_tab_debug_console.cget("text"), "Log")
        self.assertEqual(app.btn_tab_raw_text.winfo_manager(), "pack")
        self.assertEqual(app.lbl_dual_target.winfo_manager(), "")
        # Contextual Bottom Dock right controls on Raw Commands (Dual OFF): [↺]  |  [v]
        self.assertEqual(app.btn_debug_popout.winfo_manager(), "")
        self.assertEqual(app.cmb_raw_text_transform.winfo_manager(), "")
        self.assertEqual(app.btn_restore_dialogue_box.winfo_manager(), "pack")
        self.assertEqual(app.bottom_dock_ctrl_sep.winfo_manager(), "pack")
        self.assertEqual(app.btn_bottom_collapse.winfo_manager(), "pack")
        self.assertGreater(app.btn_bottom_collapse.winfo_rootx(), app.bottom_dock_ctrl_sep.winfo_rootx())
        self.assertGreater(app.bottom_dock_ctrl_sep.winfo_rootx(), app.btn_restore_dialogue_box.winfo_rootx())
        # Uniform PA-01 vector checkbox on Dialogue gutter & fallback
        self.assertTrue(bool(app.cb_sel_box_gutter.cget("image")))
        self.assertTrue(bool(app.cb_sel_box_fallback.cget("image")))

        # Switching to Log tab reveals [↗ Pop-out]  |  [v] ONLY on Log tab
        app._switch_bottom_tab("debug_console")
        app.update()
        self.assertEqual(app.btn_debug_popout.winfo_manager(), "pack")
        self.assertEqual(app.bottom_dock_ctrl_sep.winfo_manager(), "pack")
        self.assertEqual(app.btn_bottom_collapse.winfo_manager(), "pack")
        self.assertEqual(app.cmb_raw_text_transform.winfo_manager(), "")
        self.assertEqual(app.btn_restore_dialogue_box.winfo_manager(), "")
        self.assertGreater(app.btn_bottom_collapse.winfo_rootx(), app.bottom_dock_ctrl_sep.winfo_rootx())
        self.assertGreater(app.bottom_dock_ctrl_sep.winfo_rootx(), app.btn_debug_popout.winfo_rootx())

        # Switching to Raw Text tab hides Pop-out and shows [MeCab]  [↺]  |  [v]
        app._switch_bottom_tab("raw_text")
        app.update()
        self.assertEqual(app.btn_debug_popout.winfo_manager(), "")
        self.assertIs(app.cmb_raw_text_transform, app.btn_raw_text_mecab)
        self.assertEqual(app.btn_raw_text_mecab.winfo_manager(), "pack")
        self.assertEqual(app.btn_raw_text_mecab.cget("text"), "MeCab")
        self.assertEqual(app.var_raw_text_transform.get(), "Original")
        self.assertEqual(str(app.btn_raw_text_mecab.cget("relief")), "flat")
        self.assertEqual(app.btn_raw_text_mecab.cget("bg"), app.theme["bg_panel"])
        # Toggle MeCab ON -> active accent style + var_raw_text_transform == "MeCab", then back OFF
        app.btn_raw_text_mecab.invoke()
        app.update()
        self.assertEqual(app.var_raw_text_transform.get(), "MeCab")
        self.assertEqual(str(app.btn_raw_text_mecab.cget("relief")), "sunken")
        self.assertEqual(app.btn_raw_text_mecab.cget("bg"), app.theme["misora_pink"])
        app.btn_raw_text_mecab.invoke()
        app.update()
        self.assertEqual(app.var_raw_text_transform.get(), "Original")
        self.assertEqual(str(app.btn_raw_text_mecab.cget("relief")), "flat")
        self.assertEqual(app.btn_restore_dialogue_box.winfo_manager(), "pack")
        self.assertEqual(app.btn_restore_dialogue_box.cget("text"), "↺")
        self.assertEqual(app.bottom_dock_ctrl_sep.winfo_manager(), "pack")
        # [v] sits at far-most right corner, with | immediately to its left: [MeCab] [↺] | [v]
        self.assertGreater(app.btn_bottom_collapse.winfo_rootx(), app.bottom_dock_ctrl_sep.winfo_rootx())
        self.assertGreater(app.bottom_dock_ctrl_sep.winfo_rootx(), app.btn_restore_dialogue_box.winfo_rootx())
        self.assertGreater(app.btn_restore_dialogue_box.winfo_rootx(), app.btn_raw_text_mecab.winfo_rootx())

        # Enable Dual View -> Raw Text tab hides, Bottom Dock switches to Raw Commands,
        # and [MeCab]  [↺]  |  [v] appear in the exact Bottom Dock right bar!
        app.btn_dual_view.invoke()
        app.update_idletasks()
        app.update()
        self.assertTrue(dual.active)
        self.assertEqual(app.lbl_dual_target.winfo_manager(), "pack")
        self.assertEqual(app.btn_tab_raw_text.winfo_manager(), "")
        self.assertEqual(app._bottom_tab, "raw")
        self.assertEqual(app.btn_raw_text_mecab.winfo_manager(), "pack")
        self.assertEqual(app.btn_restore_dialogue_box.winfo_manager(), "pack")
        self.assertEqual(app.bottom_dock_ctrl_sep.winfo_manager(), "pack")
        self.assertEqual(app.btn_debug_popout.winfo_manager(), "")
        self.assertGreater(app.btn_bottom_collapse.winfo_rootx(), app.bottom_dock_ctrl_sep.winfo_rootx())
        self.assertGreater(app.bottom_dock_ctrl_sep.winfo_rootx(), app.btn_restore_dialogue_box.winfo_rootx())
        self.assertGreater(app.btn_restore_dialogue_box.winfo_rootx(), app.btn_raw_text_mecab.winfo_rootx())

        # On Log tab while Dual View is ON: NEVER show [MeCab] or [↺]; show ONLY [↗ Pop-out]  |  [v]
        app._switch_bottom_tab("debug_console")
        app.update()
        self.assertEqual(app.btn_debug_popout.winfo_manager(), "pack")
        self.assertEqual(app.bottom_dock_ctrl_sep.winfo_manager(), "pack")
        self.assertEqual(app.btn_bottom_collapse.winfo_manager(), "pack")
        self.assertEqual(app.btn_raw_text_mecab.winfo_manager(), "")
        self.assertEqual(app.btn_restore_dialogue_box.winfo_manager(), "")
        self.assertGreater(app.btn_bottom_collapse.winfo_rootx(), app.bottom_dock_ctrl_sep.winfo_rootx())
        self.assertGreater(app.bottom_dock_ctrl_sep.winfo_rootx(), app.btn_debug_popout.winfo_rootx())
        app._switch_bottom_tab("raw")
        app.update()
        self.assertEqual(app.btn_raw_text_mecab.winfo_manager(), "pack")
        self.assertEqual(app.btn_restore_dialogue_box.winfo_manager(), "pack")
        self.assertEqual(app.btn_debug_popout.winfo_manager(), "")

        # Box 1 (DEC-07 space sentinels): Source & Target match verbatim (no speaker prepended inside body)
        self.assertEqual(dual.source_text.get("1.0", "end-1c"), "  ")
        self.assertEqual(app.txt_dialogue.get("1.0", "end-1c"), "  ")
        self.assertEqual(dual.source_title.cget("text"), "？？？")
        self.assertEqual(app.lbl_dual_target.cget("text"), "？？？")
        self.assertEqual(app.lbl_char_overflow.cget("text"), "~1/57d · 1/3L")

        # Box 2 (5 inline-pause segments): zero Shadow-Enter mismatch, Source == Target line-for-line!
        app.on_next_box()
        app.update_idletasks()
        app.update()
        expected_box2 = "プリンセスナイト……\nまさかアナタたちがここまでやるなんて……\nでもこれが最後よ。全て……終わらせてあげる！"
        self.assertEqual(dual.source_text.get("1.0", "end-1c"), expected_box2)
        self.assertEqual(app.txt_dialogue.get("1.0", "end-1c"), expected_box2)
        self.assertEqual(dual.source_title.cget("text"), "覇瞳皇帝")
        self.assertEqual(app.lbl_dual_target.cget("text"), "覇瞳皇帝")

        # Exact Dual box geometry parity: top_y_delta == 0, bottom_y_delta == 0, line1_y_delta <= 1
        src_top = dual.source_text.winfo_rooty()
        tgt_top = app.txt_dialogue.winfo_rooty()
        src_bot = src_top + dual.source_text.winfo_height()
        tgt_bot = tgt_top + app.txt_dialogue.winfo_height()
        self.assertEqual(src_top - tgt_top, 0, f"Top border misaligned: src={src_top}, tgt={tgt_top}")
        self.assertEqual(src_bot - tgt_bot, 0, f"Bottom border misaligned: src={src_bot}, tgt={tgt_bot}")
        src_line1 = dual.source_text.dlineinfo("1.0")
        tgt_line1 = app.txt_dialogue.dlineinfo("1.0")
        self.assertIsNotNone(src_line1)
        self.assertIsNotNone(tgt_line1)
        src_y = src_top + src_line1[1]
        tgt_y = tgt_top + tgt_line1[1]
        self.assertLessEqual(abs(src_y - tgt_y), 1, f"Dual Line 1 misaligned: src_y={src_y}, tgt_y={tgt_y}")

        # Softer theme-derived Source border + read-only tint & WCAG contrast
        expected_ro = _compute_readonly_tint(app.theme["bg_editor"])
        self.assertEqual(int(dual.source_text.cget("bd")), 0)
        self.assertEqual(int(dual.source_text.cget("highlightthickness")), 1)
        self.assertEqual(dual.source_text.cget("highlightbackground"), app.theme["border"])
        self.assertEqual(dual.source_text.cget("bg"), expected_ro)
        self.assertGreaterEqual(wcag_contrast_ratio(dual.source_text.cget("fg"), expected_ro), 7.0)

        # Untouched box does NOT prompt askyesno on Restore
        with patch.object(misora_app.messagebox, "askyesno", return_value=False) as mock_untouched:
            app.btn_restore_dialogue_box.invoke()
            app.update()
            mock_untouched.assert_not_called()

        # Dirty box: askyesno=False aborts Restore; askyesno=True restores cleanly in 1 Undo while preserving lock
        app.entry_speaker.delete(0, "end")
        app.entry_speaker.insert(0, "EditedActor")
        app._commit_speaker_edit()
        app.txt_dialogue.delete("1.0", "end")
        app.txt_dialogue.insert("1.0", "Edited Dialogue Line")
        app._flush_active_widget()
        app.on_toggle_lock_current_box()
        app.update()
        self.assertEqual(app.lbl_dual_target.cget("text"), "EditedActor")
        self.assertIn(1, app._locked_boxes)

        with patch.object(misora_app.messagebox, "askyesno", return_value=False) as mock_decline:
            app.btn_restore_dialogue_box.invoke()
            app.update()
            mock_decline.assert_called_once()
            self.assertEqual(app.current_doc.boxes[1].speaker, "EditedActor")
            self.assertEqual(app.current_doc.boxes[1].clean_text, "Edited Dialogue Line")

        with patch.object(misora_app.messagebox, "askyesno", return_value=True) as mock_confirm:
            app.btn_restore_dialogue_box.invoke()
            app.update()
            mock_confirm.assert_called_once()
        self.assertEqual(app.current_doc.boxes[1].speaker, "覇瞳皇帝")
        self.assertEqual(app.current_doc.boxes[1].clean_text, expected_box2)
        self.assertIn(1, app._locked_boxes)

        app._shortcut_undo()
        app.update()
        self.assertEqual(app.current_doc.boxes[1].speaker, "EditedActor")
        self.assertEqual(app.current_doc.boxes[1].clean_text, "Edited Dialogue Line")
        self.assertIn(1, app._locked_boxes)

        # Toggle Dual OFF restores Raw Text tab, hides lbl_dual_target and MeCab on Raw Commands, keeping [↺]  |  [v]
        app.btn_dual_view.invoke()
        app.update_idletasks()
        app.update()
        self.assertFalse(dual.active)
        self.assertEqual(app.lbl_dual_target.winfo_manager(), "")
        self.assertEqual(app.btn_tab_raw_text.winfo_manager(), "pack")
        self.assertEqual(app.cmb_raw_text_transform.winfo_manager(), "")
        self.assertEqual(app.btn_restore_dialogue_box.winfo_manager(), "pack")
        self.assertEqual(app.bottom_dock_ctrl_sep.winfo_manager(), "pack")
        self.assertGreater(app.btn_bottom_collapse.winfo_rootx(), app.bottom_dock_ctrl_sep.winfo_rootx())
        self.assertGreater(app.bottom_dock_ctrl_sep.winfo_rootx(), app.btn_restore_dialogue_box.winfo_rootx())

    def test_02_all_script_left_rail_dual_actor_headers_and_dock_mode_sync(self):
        app = self._make_app()
        v2_path = _make_v2_script(self.tmp_dir / "all_script_120.v2.txt", box_count=120)
        app.open_file(v2_path)
        app.var_continuous_view.set(True)
        app._on_toggle_continuous_view()
        app.update_idletasks()
        app.update()

        # Quick Edit is active in All Script (Dual OFF): [↺]  |  [v]
        self.assertEqual(app._bottom_tab, "quick_edit")
        self.assertEqual(app.tab_quick_edit_frame.winfo_manager(), "pack")
        self.assertEqual(app.btn_raw_text_mecab.winfo_manager(), "")
        self.assertEqual(app.btn_restore_dialogue_box.winfo_manager(), "pack")
        self.assertEqual(app.bottom_dock_ctrl_sep.winfo_manager(), "pack")
        self.assertGreater(app.btn_bottom_collapse.winfo_rootx(), app.bottom_dock_ctrl_sep.winfo_rootx())
        self.assertGreater(app.bottom_dock_ctrl_sep.winfo_rootx(), app.btn_restore_dialogue_box.winfo_rootx())

        dual = app._dual_view_controller
        app.btn_dual_view.invoke()
        app.update_idletasks()
        app.update()
        self.assertTrue(dual.active)
        # Quick Edit (Dual ON): [MeCab]  [↺]  |  [v]
        self.assertEqual(app.btn_raw_text_mecab.winfo_manager(), "pack")
        self.assertEqual(app.btn_restore_dialogue_box.winfo_manager(), "pack")
        self.assertEqual(app.bottom_dock_ctrl_sep.winfo_manager(), "pack")
        self.assertGreater(app.btn_bottom_collapse.winfo_rootx(), app.bottom_dock_ctrl_sep.winfo_rootx())
        self.assertGreater(app.bottom_dock_ctrl_sep.winfo_rootx(), app.btn_restore_dialogue_box.winfo_rootx())
        self.assertGreater(app.btn_restore_dialogue_box.winfo_rootx(), app.btn_raw_text_mecab.winfo_rootx())
        self.assertLessEqual(len(app._as_card_pool), 1000)
        self.assertLess(len(app._as_card_pool), 30)

        card0 = app._as_visible_cards.get(0)
        self.assertIsNotNone(card0)
        # Left rail (~24px) with non-ASCII vector checkbox stacked above lock
        self.assertEqual(card0.left_rail.winfo_width(), 24)
        self.assertEqual(card0.lbl_sel.cget("text"), "")
        self.assertTrue(bool(card0.lbl_sel.cget("image")))
        self.assertGreater(card0.lbl_lock.winfo_rooty(), card0.lbl_sel.winfo_rooty())
        # Badge drops the word BOX and has a recycled 350ms ToolTip
        self.assertEqual(card0.lbl_badge.cget("text"), "▶ #001")
        self.assertNotIn("BOX", card0.lbl_badge.cget("text"))
        self.assertIsNotNone(getattr(card0.lbl_badge, "_tooltip", None))
        self.assertIn("#1", card0.lbl_badge._tooltip.text)
        # Voice cue uses PA-01 speaker volume icon (never ♪)
        self.assertNotIn("♪", card0.lbl_voice.cget("text"))
        self.assertTrue(bool(card0.lbl_voice.cget("image")) or "🔊" in card0.lbl_voice.cget("text"))
        # Dual actor sub-header visible above Source and Target text widgets; clean actor names (no Source/Target prefix)
        self.assertEqual(card0.dual_hdr.winfo_manager(), "pack")
        self.assertEqual(card0.lbl_dual_src_actor.cget("text"), "Pecorine")
        self.assertEqual(card0.lbl_dual_tgt_actor.cget("text"), "Pecorine")
        self.assertEqual(int(card0.txt_source.cget("bd")), 0)
        self.assertEqual(int(card0.txt_source.cget("highlightthickness")), 1)
        self.assertEqual(card0.txt_source.cget("highlightbackground"), app.theme["border"])
        self.assertEqual(card0.txt_source.get("1.0", "end-1c"), "日本語セリフ1\n二行目テスト")
        self.assertEqual(card0.txt_body.get("1.0", "end-1c"), "日本語セリフ1\n二行目テスト")

        # Box 0 also has non-ASCII vector checkbox, #000 badge, and Dual split with wrap="word"
        box0 = app._as_box0_card
        self.assertIsNotNone(box0)
        self.assertEqual(box0.lbl_sel.cget("text"), "")
        self.assertTrue(bool(box0.lbl_sel.cget("image")))
        self.assertNotIn("BOX", box0.lbl_badge.cget("text"))
        self.assertEqual(box0.src_col.winfo_manager(), "grid")
        self.assertEqual(box0.tgt_col.winfo_manager(), "grid")
        self.assertEqual(str(box0.txt_source_summary.cget("wrap")), "word")
        self.assertEqual(str(box0.txt_summary.cget("wrap")), "word")

        # Scroll down and verify pool size stays bounded & recycled tooltips update without reallocating
        first_badge_tip = card0.lbl_badge._tooltip
        app._on_as_scrollbar("moveto", "0.5")
        app.update_idletasks()
        app.update()
        self.assertLessEqual(len(app._as_card_pool), 1000)
        first_vis_idx = next(iter(app._as_visible_cards))
        vis_card = app._as_visible_cards[first_vis_idx]
        self.assertEqual(vis_card.txt_source.winfo_manager(), "pack")
        self.assertEqual(vis_card.txt_source.get("1.0", "end-1c"), f"日本語セリフ{first_vis_idx + 1}\n二行目テスト")
        self.assertIn(f"#{first_vis_idx + 1:03d}", vis_card.lbl_badge.cget("text"))
        self.assertIn(f"#{first_vis_idx + 1}", vis_card.lbl_badge._tooltip.text)
        if vis_card is card0:
            self.assertIs(vis_card.lbl_badge._tooltip, first_badge_tip)

        # Switching back to Dialogue mode switches Bottom Dock away from Quick Edit (zero orphaned frame!)
        app.var_continuous_view.set(False)
        app._on_toggle_continuous_view()
        app.update_idletasks()
        app.update()
        self.assertEqual(app.btn_tab_quick_edit.winfo_manager(), "")
        self.assertEqual(app._bottom_tab, "raw")
        self.assertEqual(app.tab_quick_edit_frame.winfo_manager(), "")
        self.assertEqual(app.tab_raw_frame.winfo_manager(), "pack")

    def test_03_edit_ribbon_toggle_narrow_collapse_and_row_height_hierarchy(self):
        app = self._make_app("1280x800+40+40")
        v2_path = _make_v2_script(self.tmp_dir / "narrow_dual.v2.txt", box_count=4)
        app.open_file(v2_path)
        app.update_idletasks()
        app.update()
        self.assertTrue(bool(app.var_show_edit_ribbon.get()))
        self.assertEqual(app.edit_toolbar_row.winfo_manager(), "pack")

        # Toggle Edit Ribbon OFF -> hides Row 3; NGUI Row 4 still anchors cleanly under Row 2
        app.var_show_edit_ribbon.set(False)
        app._on_toggle_edit_ribbon()
        app.update_idletasks()
        app.update()
        self.assertEqual(app.edit_toolbar_row.winfo_manager(), "")

        app.var_show_ngui_ribbon.set(True)
        app._on_toggle_ngui_ribbon()
        app.update_idletasks()
        app.update()
        self.assertEqual(app.ribbon_actions_row.winfo_manager(), "pack")
        self.assertLess(app.ribbon_actions_row.winfo_rooty(), app.gd_scroll_wrap.winfo_rooty())

        # Toggle Edit Ribbon back ON -> re-packs Row 3 between Row 2 and Row 4
        app.var_show_edit_ribbon.set(True)
        app._on_toggle_edit_ribbon()
        app.update_idletasks()
        app.update()
        self.assertEqual(app.edit_toolbar_row.winfo_manager(), "pack")
        self.assertLess(app.speaker_view_row.winfo_rooty(), app.edit_toolbar_row.winfo_rooty())
        self.assertLess(app.edit_toolbar_row.winfo_rooty(), app.ribbon_actions_row.winfo_rooty())

        dual = app._dual_view_controller
        app.btn_dual_view.invoke()
        app.update_idletasks()
        app.update()
        self.assertTrue(dual.active)

        for geo in ("1280x800+40+40", "960x720+40+40", "768x720+40+40"):
            app.geometry(geo)
            app.update_idletasks()
            app.update()
            self.assertEqual(str(app.btn_dual_view.cget("state")), "normal")
            self.assertGreater(app.gd_header.winfo_height(), app.edit_toolbar_row.winfo_height())
            self.assertGreater(app.edit_toolbar_row.winfo_height(), app.ribbon_actions_row.winfo_height())

        app.geometry("759x640+40+40")
        app.update_idletasks()
        app.update()
        self.assertFalse(dual.active)
        self.assertFalse(dual.requested)
        self.assertEqual(str(app.btn_dual_view.cget("state")), "disabled")
        self.assertEqual(app.lbl_dual_target.winfo_manager(), "")
        self.assertEqual(app.btn_tab_raw_text.winfo_manager(), "pack")

        app.geometry("620x560+40+40")
        app.update_idletasks()
        app.update()
        self.assertEqual(str(app.btn_dual_view.cget("state")), "disabled")
        self.assertGreaterEqual(app.btn_dual_view.winfo_width(), app.btn_dual_view.winfo_reqwidth())
        self.assertGreaterEqual(app.lbl_char_overflow.winfo_width(), app.lbl_char_overflow.winfo_reqwidth())

    def test_04_options_modal_preview_font_stability_grid_layout_and_zero_teardown_leaks(self):
        app = self._make_app()
        ref = weakref.ref(app)

        modal = app._open_options_dialog("appearance")
        app.update_idletasks()
        app.update()
        self.assertIsNotNone(modal)
        self.assertEqual(modal.window.title(), "Options & Settings")
        self.assertEqual(len(modal._category_buttons), len(CATEGORIES))
        self.assertEqual([lbl for _k, lbl in CATEGORIES], [
            "Appearance & Customize", "Paths & Folders", "MTL & XUAT Settings", "AI Quick Launch", "Log",
        ])

        # Live Preview font-size stability: initial font matches resolved dialogue font tuple -> zero jump on toggle!
        initial_font = modal.preview_label.cget("font")
        initial_req_h = modal.preview_label.winfo_reqheight()
        modal._appearance_vars["live_preview"].set(True)
        modal._on_live_preview_toggled()
        app.update_idletasks()
        app.update()
        after_toggle_font = modal.preview_label.cget("font")
        after_toggle_req_h = modal.preview_label.winfo_reqheight()
        self.assertEqual(after_toggle_font, initial_font)
        self.assertEqual(after_toggle_req_h, initial_req_h)

        # Light -> Dark live preview keeps modal & preview readable
        light_panel = app.theme["bg_panel"]
        modal._appearance_vars["preset"].set("Misora Classic (Dark)")
        modal._apply_preset_to_vars()
        app.update_idletasks()
        app.update()
        dark_panel = app.theme["bg_panel"]
        self.assertNotEqual(dark_panel, light_panel)
        self.assertEqual(modal.window.cget("bg"), dark_panel)
        self.assertGreaterEqual(
            wcag_contrast_ratio(modal.preview_label.cget("fg"), modal.preview_label.cget("bg")),
            7.0,
        )

        # Verify categorized grid layouts (no staircase) in Paths, MTL, and Log
        for cat in ("paths", "mtl", "debug"):
            modal.show_category(cat)
            app.update_idletasks()
            app.update()
            canvas = {"paths": modal._paths_scroll_canvas, "mtl": modal._mtl_scroll_canvas}.get(cat)
            page = canvas.winfo_children()[0] if canvas is not None else modal._page
            frames = page.winfo_children()
            grid_buttons = [
                w for f in frames
                if isinstance(f, tk.Frame)
                for w in f.winfo_children()
                if w.winfo_class() == "TButton" and w.winfo_manager() == "grid"
            ]
            self.assertGreaterEqual(len(grid_buttons), 3, f"Expected uniform grid buttons in category {cat}")
            # Uniform columns should give sibling buttons equal widths
            widths = {w.winfo_width() for w in grid_buttons[:2]}
            self.assertLessEqual(max(widths) - min(widths), 2, f"Grid button widths misaligned in {cat}: {widths}")

        # Verify External Editor moved to Paths & Folders with inline Entry + Browse... + Clear
        modal.show_category("paths")
        app.update_idletasks()
        app.update()
        self.assertIsNotNone(modal._ext_editor_entry)
        self.assertEqual(modal._ext_editor_entry.winfo_manager(), "pack")
        self.assertEqual(modal._ext_editor_var.get(), "(System Default)")
        self.assertEqual(str(modal._ext_editor_clear_btn.cget("state")), "disabled")
        dummy_exe = str(self.tmp_dir / "notepadpp.exe")
        with patch.object(misora_app.filedialog, "askopenfilename", return_value=dummy_exe):
            modal._ext_editor_browse_btn.invoke()
            app.update_idletasks()
        self.assertEqual(modal._ext_editor_var.get(), dummy_exe)
        self.assertEqual(str(modal._ext_editor_clear_btn.cget("state")), "normal")
        self.assertIn(dummy_exe, modal._ext_editor_tooltip.text)
        modal._ext_editor_clear_btn.invoke()
        app.update_idletasks()
        self.assertEqual(modal._ext_editor_var.get(), "(System Default)")
        self.assertEqual(str(modal._ext_editor_clear_btn.cget("state")), "disabled")

        # Cancel reverts appearance cleanly
        modal.close()
        app.update_idletasks()
        app.update()
        self.assertEqual(app.theme["bg_panel"], light_panel)
        self.assertIsNone(app._options_modal)

        # Pop-out Log title check
        pop = app._open_debug_console_popout()
        app.update_idletasks()
        self.assertEqual(pop.title(), "Misora Log")
        app._debug_console_controller.close_popout()
        app.update_idletasks()

        # Clean root teardown releases MisoraApp weakref to None
        grid_buttons.clear()
        del frames, page, canvas
        app.destroy()
        self.app = None
        del grid_buttons, modal, pop, app
        gc.collect()
        gc.collect()
        self.assertIsNone(ref())

    def test_05_box0_dual_view_in_dialogue_and_all_script_with_wrap_and_restore_disabled(self):
        app = self._make_app()
        v2_path = _make_v2_script(self.tmp_dir / "box0_dual.v2.txt", box_count=2)
        app.open_file(v2_path)
        app.update_idletasks()
        app.update()

        # Enable Preview on Box 1, then enable Dual View and enter Box 0 (Meta) -> Preview forced OFF & disabled!
        app.var_preview_compiled.set(True)
        app._on_toggle_preview_compiled()
        app.update_idletasks()
        self.assertTrue(bool(app.var_preview_compiled.get()))
        self.assertEqual(str(app.cb_compiled.cget("state")), "normal")

        dual = app._dual_view_controller
        app.btn_dual_view.invoke()
        app.on_prev_box()
        app.update_idletasks()
        app.update()
        self.assertTrue(app.is_box0_active)
        self.assertTrue(dual.active)
        self.assertFalse(bool(app.var_preview_compiled.get()))
        self.assertEqual(str(app.cb_compiled.cget("state")), "disabled")
        # Attempting to toggle Preview while on Box 0 stays fail-closed OFF & disabled
        app.var_preview_compiled.set(True)
        app._on_toggle_preview_compiled()
        self.assertFalse(bool(app.var_preview_compiled.get()))
        self.assertEqual(str(app.cb_compiled.cget("state")), "disabled")
        self.assertEqual(dual.source_title.cget("text"), "Meta (Box 0)")
        self.assertEqual(app.lbl_dual_target.cget("text"), "Meta (Box 0)")
        self.assertEqual(dual.source_box0_meta.winfo_manager(), "pack")
        self.assertEqual(dual.source_scroll_x.winfo_manager(), "")
        self.assertEqual(str(dual.source_text.cget("wrap")), "word")
        self.assertEqual(str(app.txt_box0_summary.cget("wrap")), "word")
        self.assertEqual(str(app.btn_restore_dialogue_box.cget("state")), "disabled")
        self.assertEqual(
            abs(dual.source_box0_meta.winfo_rooty() - app.panel_box0_metadata.winfo_rooty()),
            0,
        )

        # Edit Target Box 0 metadata -> Source keeps immutable original metadata from _original_metadata_by_path
        app.var_box0_title.set("Translated Episode Title")
        app.var_box0_subtitle.set("Translated Subtitle")
        app.txt_box0_summary.delete("1.0", "end")
        app.txt_box0_summary.insert("1.0", "Translated synopsis paragraph.")
        app._on_box0_metadata_edited()
        app.update_idletasks()
        self.assertEqual(dual.source_box0_title.get(), "Chapter 1")
        self.assertEqual(dual.source_box0_subtitle.get(), "Opening")
        self.assertEqual(
            dual.source_text.get("1.0", "end-1c"),
            "Summary synopsis line for Box 0 Dual View wrapping verification.",
        )

        # Switch to All Script + Dual -> Box 0 splits left/right with original vs translated metadata
        app.var_continuous_view.set(True)
        app._on_toggle_continuous_view()
        app.update_idletasks()
        app.update()
        box0 = app._as_box0_card
        self.assertIsNotNone(box0)
        self.assertEqual(box0.src_col.winfo_manager(), "grid")
        self.assertEqual(box0.tgt_col.winfo_manager(), "grid")
        self.assertIsInstance(box0.lbl_src_meta, tk.Text)
        self.assertIsInstance(box0.lbl_meta, tk.Text)
        self.assertEqual(box0.lbl_src_meta.get("1.0", "end-1c"), "Chapter 1  |  Opening")
        self.assertEqual(box0.lbl_meta.get("1.0", "end-1c"), "Translated Episode Title  |  Translated Subtitle")
        self.assertNotIn("·", box0.lbl_src_meta.get("1.0", "end-1c"))
        self.assertNotIn("·", box0.lbl_meta.get("1.0", "end-1c"))
        self.assertNotIn("Title:", box0.lbl_src_meta.get("1.0", "end-1c"))
        self.assertNotIn("Subtitle:", box0.lbl_meta.get("1.0", "end-1c"))
        self.assertEqual(box0.lbl_src_meta.tag_cget("meta_sep", "foreground"), app.theme["misora_pink"])
        self.assertEqual(box0.lbl_meta.tag_cget("meta_sep", "foreground"), app.theme["misora_pink"])
        self.assertNotEqual(box0.lbl_meta.tag_cget("meta_sep", "foreground"), box0.lbl_meta.tag_cget("meta_title", "foreground"))
        self.assertNotEqual(box0.lbl_meta.tag_cget("meta_sep", "foreground"), box0.lbl_meta.tag_cget("meta_subtitle", "foreground"))
        sep_ranges = box0.lbl_meta.tag_ranges("meta_sep")
        self.assertTrue(bool(sep_ranges))
        self.assertIn("|", box0.lbl_meta.get(sep_ranges[0], sep_ranges[1]))

        # Live Light -> Dark -> Light re-theming updates meta_sep accent & background cleanly
        app._apply_theme_preset("Misora Classic (Dark)")
        app.update_idletasks()
        app.update()
        self.assertEqual(box0.lbl_meta.cget("bg"), app.theme["bg_panel"])
        self.assertEqual(box0.lbl_src_meta.cget("bg"), app.theme["bg_panel"])
        self.assertEqual(box0.lbl_meta.tag_cget("meta_sep", "foreground"), app.theme["misora_pink"])
        self.assertEqual(box0.lbl_src_meta.tag_cget("meta_sep", "foreground"), app.theme["misora_pink"])
        app._apply_theme_preset("Misora Purple & White")
        app.update_idletasks()
        app.update()
        self.assertEqual(box0.lbl_meta.tag_cget("meta_sep", "foreground"), app.theme["misora_pink"])

        self.assertEqual(
            box0.txt_source_summary.get("1.0", "end-1c"),
            "Summary synopsis line for Box 0 Dual View wrapping verification.",
        )
        self.assertEqual(box0.txt_summary.get("1.0", "end-1c"), "Translated synopsis paragraph.")

        # Toggle Dual OFF -> Box 0 restores full-width layout with zero ghost half-column
        app.btn_dual_view.invoke()
        app.update_idletasks()
        app.update()
        self.assertEqual(box0.src_col.winfo_manager(), "")
        self.assertGreaterEqual(box0.tgt_col.winfo_width(), box0.box0_split.winfo_width() - 20)

        # Synthetic fallback: absent original metadata falls back safely to current metadata
        app._original_metadata_by_path.clear()
        for entry in app.open_documents.values():
            if isinstance(entry, dict):
                entry.pop("original_metadata", None)
        app.var_continuous_view.set(False)
        app._on_toggle_continuous_view()
        app.btn_dual_view.invoke()
        app.update_idletasks()
        app.update()
        self.assertEqual(dual.source_box0_title.get(), "Translated Episode Title")
        self.assertEqual(dual.source_text.get("1.0", "end-1c"), "Translated synopsis paragraph.")

        # Long wrapped Title & Subtitle in Dual half-width Box 0 card must expand >=2 lines without clipping
        app.var_box0_title.set("Very Long Translated Episode Title For Dual Half Width Wrapping Verification")
        app.var_box0_subtitle.set("Extended Translated Chapter Subtitle Line That Wraps Cleanly")
        self.assertTrue(app._on_box0_metadata_edited())
        app.var_continuous_view.set(True)
        app._on_toggle_continuous_view()
        app.update_idletasks()
        app.update()
        box0 = app._as_box0_card
        self.assertGreaterEqual(int(box0.lbl_meta.cget("height") or 1), 2)
        self.assertGreaterEqual(box0.winfo_height(), box0.lbl_meta.winfo_reqheight() + box0.txt_summary.winfo_reqheight())
        app.var_continuous_view.set(False)
        app._on_toggle_continuous_view()
        app.update_idletasks()
        app.update()

        # Leaving Box 0 back to Box 1 re-enables Preview toggle in Dialogue mode
        app.on_next_box()
        app.update_idletasks()
        self.assertFalse(app.is_box0_active)
        self.assertEqual(str(app.cb_compiled.cget("state")), "normal")

    def test_06_p0_fresh_open_startup_restore_and_cross_file_bleed_guard(self):
        """Failing-first P0 regression probe for Box-1 wipe, cross-file text/actor bleed, and ownership guard."""
        path_a = self.tmp_dir / "storydata_9500017.v2.txt"
        path_b = self.tmp_dir / "storydata_1001012.v2.txt"
        StoryDocument([
            Record(cmd_id=0, cmd_name="title", args=["Title A"]),
            Record(cmd_id=12, cmd_name="touch", args=["vo_9500017_001"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "FileA_Original_JP_Box1"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
        ])
        path_a.write_text(
            StoryDocument([
                Record(cmd_id=0, cmd_name="title", args=["Title A"]),
                Record(cmd_id=12, cmd_name="touch", args=["vo_9500017_001"]),
                Record(cmd_id=6, cmd_name="print", args=["Pecorine", "FileA_Original_JP_Box1"]),
                Record(cmd_id=10, cmd_name="touch", args=[]),
            ]).to_v2_text(),
            encoding="utf-8",
        )
        path_b.write_text(
            StoryDocument([
                Record(cmd_id=0, cmd_name="title", args=["Title B"]),
                Record(cmd_id=12, cmd_name="touch", args=["vo_1001012_001"]),
                Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "FileB_Original_JP_Box1"]),
                Record(cmd_id=10, cmd_name="touch", args=[]),
            ]).to_v2_text(),
            encoding="utf-8",
        )

        # (A1) Fresh app -> on_open_file([path_a]) must leave Box 1 intact and clean
        app = self._make_app()
        with patch.object(misora_app.filedialog, "askopenfilenames", return_value=(str(path_a),)):
            app.on_open_file()
        app.update_idletasks()
        app.update()
        self.assertEqual(app.current_doc.boxes[0].clean_text, "FileA_Original_JP_Box1")
        self.assertEqual(app.current_doc.boxes[0].speaker, "Pecorine")
        self.assertFalse(app.is_dirty)
        self.assertFalse(app.open_documents[path_a.resolve()]["dirty"])
        self.assertEqual(app.txt_dialogue.get("1.0", "end-1c"), "FileA_Original_JP_Box1")

        # (B) File A displayed & edited -> on_open_file([path_b]) must NOT bleed File A text/actor into File B Box 1
        app.txt_dialogue.delete("1.0", "end")
        app.txt_dialogue.insert("1.0", "FileA_Edited_Target")
        app.entry_speaker.focus_set()
        app.update_idletasks()
        with patch.object(misora_app.filedialog, "askopenfilenames", return_value=(str(path_b),)):
            app.on_open_file()
        app.update_idletasks()
        app.update()
        self.assertEqual(app.open_documents[path_a.resolve()]["doc"].boxes[0].clean_text, "FileA_Edited_Target")
        self.assertTrue(app.open_documents[path_a.resolve()]["dirty"])
        self.assertEqual(app.current_doc.boxes[0].clean_text, "FileB_Original_JP_Box1")
        self.assertEqual(app.current_doc.boxes[0].speaker, "Kokkoro")
        self.assertFalse(app.is_dirty)
        self.assertFalse(app.open_documents[path_b.resolve()]["dirty"])
        self.assertEqual(app.txt_dialogue.get("1.0", "end-1c"), "FileB_Original_JP_Box1")

        # (C) All Script mode multi-file refresh_ui=False staging + direct stale widget-ownership guard
        app.var_continuous_view.set(True)
        app._on_toggle_continuous_view()
        app.update_idletasks()
        app.open_file(path_a, refresh_ui=False)
        app.open_file(path_b, refresh_ui=False)
        app.open_file(path_b, refresh_ui=True)
        app.update_idletasks()
        self.assertEqual(app.open_documents[path_b.resolve()]["doc"].boxes[0].clean_text, "FileB_Original_JP_Box1")
        self.assertFalse(app.open_documents[path_b.resolve()]["dirty"])

        # Direct stale-widget guard: switch to Dialogue mode, stage path_b with refresh_ui=False
        # while widgets still hold path_a content -> flush/commit/speaker/quick-edit must refuse mutation
        app.var_continuous_view.set(False)
        app._on_toggle_continuous_view()
        app.open_file(path_a, refresh_ui=True)
        app.update_idletasks()
        self.assertEqual(app.txt_dialogue.get("1.0", "end-1c"), "FileA_Edited_Target")
        app.open_file(path_b, refresh_ui=False)
        self.assertTrue(app._flush_active_widget())
        app._commit_widget_edit(app.txt_dialogue)
        self.assertFalse(app._on_dialogue_edited())
        self.assertFalse(app._commit_speaker_edit(source="flush"))
        self.assertFalse(app._on_quick_edit_changed())
        self.assertEqual(app.current_doc.boxes[0].clean_text, "FileB_Original_JP_Box1")
        self.assertEqual(app.current_doc.boxes[0].speaker, "Kokkoro")
        self.assertFalse(app.is_dirty)

        app.destroy()
        self.app = None

        # (A2) Startup _deferred_restore([path_a, path_b]) must preserve Box 1 and keep both files clean
        self._config_path.write_text(
            json.dumps({
                "saved_opened_files": [str(path_a), str(path_b)],
                "saved_active_file": str(path_a),
            }),
            encoding="utf-8",
        )
        app2 = misora_app.MisoraApp(restore_session=True, show_splash=False)
        app2.geometry("1280x800+40+40")
        app2.update_idletasks()
        app2.update()
        self.app = app2
        self.assertIn(path_a.resolve(), app2.open_documents)
        self.assertIn(path_b.resolve(), app2.open_documents)
        self.assertEqual(app2.open_documents[path_a.resolve()]["doc"].boxes[0].clean_text, "FileA_Original_JP_Box1")
        self.assertEqual(app2.open_documents[path_b.resolve()]["doc"].boxes[0].clean_text, "FileB_Original_JP_Box1")
        self.assertFalse(app2.open_documents[path_a.resolve()]["dirty"])
        self.assertFalse(app2.open_documents[path_b.resolve()]["dirty"])
        self.assertFalse(app2.is_dirty)

    def test_07_all_script_dual_ruler_alignment_and_bottom_dock_order_on_resize(self):
        """All Script + Dual ruler_cont 0 aligns <= 2px with Target txt_body across resize/toggle, and [v] stays far-right."""
        app = self._make_app("1280x800+40+40")
        ref = weakref.ref(app)
        v2_path = _make_v2_script(self.tmp_dir / "ruler_dock_resize.v2.txt", box_count=4)
        app.open_file(v2_path)
        app.update_idletasks()
        app.update()

        def _pump_layout(timeout_s: float = 0.4) -> None:
            deadline = time.monotonic() + timeout_s
            app.update_idletasks()
            app.update()
            while time.monotonic() < deadline:
                if (
                    getattr(app, "_cont_resize_job", None) is None
                    and getattr(app, "_pixel_ruler_redraw_job", None) is None
                ):
                    break
                time.sleep(0.01)
                app.update_idletasks()
                app.update()
            app.update_idletasks()
            app.update()

        def _assert_ruler_zero_aligned(label: str) -> None:
            vis = getattr(app, "_as_visible_cards", {})
            self.assertTrue(vis, f"{label}: expected visible All Script cards")
            card = next(
                (
                    c
                    for _, c in sorted(vis.items())
                    if c and c.winfo_exists() and c.txt_body.winfo_ismapped() and c.txt_body.winfo_width() > 1
                ),
                None,
            )
            self.assertIsNotNone(card, f"{label}: expected mapped visible card")
            zero_items = [
                item
                for item in app.ruler_cont.find_all()
                if app.ruler_cont.type(item) == "text" and app.ruler_cont.itemcget(item, "text") == "0"
            ]
            self.assertEqual(len(zero_items), 1, f"{label}: expected single '0' label on ruler_cont")
            zero_tick_x = float(app.ruler_cont.coords(zero_items[0])[0]) - 2.0
            ruler_zero_rootx = app.ruler_cont.winfo_rootx() + zero_tick_x
            target_origin_rootx = (
                card.txt_body.winfo_rootx()
                + int(card.txt_body.cget("bd") or 0)
                + int(card.txt_body.cget("highlightthickness") or 0)
                + int(card.txt_body.cget("padx") or 8)
            )
            self.assertLessEqual(
                abs(ruler_zero_rootx - target_origin_rootx),
                2.0,
                msg=(
                    f"{label}: ruler_zero_rootx={ruler_zero_rootx}, "
                    f"target_origin_rootx={target_origin_rootx}"
                ),
            )

        def _assert_right_bar_order(label: str, *, dual_active: bool, tab: str) -> None:
            self.assertEqual(app.btn_bottom_collapse.winfo_manager(), "pack", label)
            self.assertEqual(app.bottom_dock_ctrl_sep.winfo_manager(), "pack", label)
            self.assertGreater(
                app.btn_bottom_collapse.winfo_rootx(),
                app.bottom_dock_ctrl_sep.winfo_rootx(),
                label,
            )
            if tab == "debug_console":
                self.assertEqual(app.btn_debug_popout.winfo_manager(), "pack", label)
                self.assertGreater(
                    app.bottom_dock_ctrl_sep.winfo_rootx(),
                    app.btn_debug_popout.winfo_rootx(),
                    label,
                )
            else:
                self.assertEqual(app.btn_restore_dialogue_box.winfo_manager(), "pack", label)
                self.assertGreater(
                    app.bottom_dock_ctrl_sep.winfo_rootx(),
                    app.btn_restore_dialogue_box.winfo_rootx(),
                    label,
                )
                if dual_active:
                    self.assertEqual(app.btn_raw_text_mecab.winfo_manager(), "pack", label)
                    self.assertGreater(
                        app.btn_restore_dialogue_box.winfo_rootx(),
                        app.btn_raw_text_mecab.winfo_rootx(),
                        label,
                    )

        # Enable Column Ruler, enter All Script, and enable Dual at 1280x800
        app.var_show_column_ruler.set(True)
        app._on_toggle_column_ruler()
        app.var_continuous_view.set(True)
        app._on_toggle_continuous_view()
        _pump_layout()
        self.assertEqual(app.ruler_cont.winfo_ismapped(), 1)
        _assert_ruler_zero_aligned("all_script_single_1280")

        app.btn_dual_view.invoke()
        _pump_layout()
        self.assertTrue(app._dual_view_controller.active)
        _assert_ruler_zero_aligned("all_script_dual_1280")
        _assert_right_bar_order("dual_quick_edit_1280", dual_active=True, tab="quick_edit")

        # Simulate maximize/resize 1280x800 -> 1600x900
        app.geometry("1600x900+40+40")
        _pump_layout()
        _assert_ruler_zero_aligned("all_script_dual_1600")
        _assert_right_bar_order("dual_quick_edit_1600", dual_active=True, tab="quick_edit")

        # Exercise Bottom Dock collapse -> expand while in Dual + 1600x900
        app._toggle_bottom_dock()
        _pump_layout()
        self.assertEqual(app.btn_bottom_collapse.cget("text"), "^")
        _assert_right_bar_order("dual_collapsed_1600", dual_active=True, tab="quick_edit")
        app._toggle_bottom_dock()
        _pump_layout()
        self.assertEqual(app.btn_bottom_collapse.cget("text"), "v")
        _assert_right_bar_order("dual_expanded_1600", dual_active=True, tab="quick_edit")

        # Switch Bottom Dock tabs repeatedly and toggle Dual OFF -> ON
        for tab in ("raw", "debug_console", "quick_edit"):
            app._switch_bottom_tab(tab)
            _pump_layout()
            _assert_right_bar_order(f"dual_tab_{tab}", dual_active=True, tab=tab)

        app.btn_dual_view.invoke()
        _pump_layout()
        self.assertFalse(app._dual_view_controller.active)
        _assert_ruler_zero_aligned("all_script_single_after_dual_off_1600")
        _assert_right_bar_order("single_quick_edit_1600", dual_active=False, tab="quick_edit")

        app.btn_dual_view.invoke()
        _pump_layout()
        self.assertTrue(app._dual_view_controller.active)
        _assert_ruler_zero_aligned("all_script_dual_re_enabled_1600")
        _assert_right_bar_order("dual_quick_edit_re_enabled_1600", dual_active=True, tab="quick_edit")

        app.destroy()
        self.app = None
        del _pump_layout, _assert_ruler_zero_aligned, _assert_right_bar_order, app
        gc.collect()
        gc.collect()
        self.assertIsNone(ref())


if __name__ == "__main__":
    unittest.main()
