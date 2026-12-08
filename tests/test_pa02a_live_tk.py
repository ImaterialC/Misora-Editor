"""Live Windows 11 Tkinter tests for PA-02a Bottom Dock, Debug Console & Raw Text polish."""
from __future__ import annotations

import gc
import shutil
import sys
import tempfile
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
from ui.mixins.bottom_dock import _compute_readonly_tint
from ui.theme_utils import wcag_contrast_ratio


def _make_v2_script(path: Path) -> Path:
    doc = StoryDocument([
        Record(cmd_id=0, cmd_name="title", args=["Chapter 1"]),
        Record(cmd_id=32, cmd_name="subtitle", args=["Opening"]),
        Record(cmd_id=34, cmd_name="outline", args=["Summary line"]),
        Record(cmd_id=6, cmd_name="print", args=["ActorA", "日本語セリフ1", "vo_001"]),
        Record(cmd_id=6, cmd_name="print", args=["ActorB", "日本語セリフ2", "vo_002"]),
    ])
    path.write_text(doc.to_v2_text(), encoding="utf-8")
    return path


class TestPA02aLiveTk(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="pa02a_live_"))
        self._orig_config_path = misora_app.CONFIG_PATH
        misora_app.CONFIG_PATH = self.tmp_dir / "misora_config_test.json"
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

    def _make_app(self) -> misora_app.MisoraApp:
        app = misora_app.MisoraApp(restore_session=False, show_splash=False)
        app.withdraw()
        app.update()
        self.app = app
        return app

    def test_01_debug_console_level_pill_and_popout_theme_parity(self):
        app = self._make_app()
        app._apply_theme_preset("Misora Purple & White")
        app._switch_bottom_tab("debug_console")
        app.update()

        dock_view = app.debug_console_view
        dock_view._set_level("WARN")
        app.update()
        light_accent = app.theme["misora_pink"]
        light_panel = app.theme["bg_panel"]
        self.assertEqual(dock_view._level_buttons["WARN"].cget("bg"), light_accent)
        self.assertEqual(dock_view._level_buttons["All"].cget("bg"), light_panel)

        popout = app._open_debug_console_popout()
        self.assertIsNotNone(popout)
        app.update()
        ctrl = app._debug_console_controller
        pop_view = ctrl._popout_view
        self.assertIsNotNone(pop_view)
        self.assertEqual(popout.cget("bg"), light_panel)
        self.assertEqual(pop_view.cget("bg"), light_panel)
        self.assertEqual(pop_view._level_buttons["All"].cget("bg"), light_accent)

        pop_view._set_level("ERROR")
        app.update()
        self.assertEqual(pop_view._level_buttons["ERROR"].cget("bg"), light_accent)
        self.assertEqual(pop_view._level_buttons["All"].cget("bg"), light_panel)

        # Live Light -> Dark theme switch updates both docked and pop-out views + Toplevel
        app._apply_theme_preset("Misora Classic (Dark)")
        app.update()
        dark_accent = app.theme["misora_pink"]
        dark_panel = app.theme["bg_panel"]
        self.assertEqual(popout.cget("bg"), dark_panel)
        self.assertEqual(pop_view.cget("bg"), dark_panel)
        self.assertEqual(dock_view.cget("bg"), dark_panel)
        self.assertEqual(dock_view._level_buttons["WARN"].cget("bg"), dark_accent)
        self.assertEqual(pop_view._level_buttons["ERROR"].cget("bg"), dark_accent)
        self.assertEqual(pop_view._level_buttons["All"].cget("bg"), dark_panel)

        # Verify subtle read-only tint on txt_raw_text in both themes with high contrast
        dark_ro = _compute_readonly_tint(app.theme["bg_editor"])
        self.assertNotEqual(dark_ro, app.theme["bg_editor"])
        self.assertEqual(app.txt_raw_text.cget("bg"), dark_ro)
        self.assertGreaterEqual(wcag_contrast_ratio(app.txt_raw_text.cget("fg"), dark_ro), 7.0)

        app._apply_theme_preset("Misora Purple & White")
        app.update()
        light_ro = _compute_readonly_tint(app.theme["bg_editor"])
        self.assertNotEqual(light_ro, app.theme["bg_editor"])
        self.assertEqual(app.txt_raw_text.cget("bg"), light_ro)
        self.assertGreaterEqual(wcag_contrast_ratio(app.txt_raw_text.cget("fg"), light_ro), 7.0)

    def test_02_popout_wm_delete_and_redock_keep_logger_and_teardown_clean(self):
        app = self._make_app()
        ref = weakref.ref(app)
        app._switch_bottom_tab("debug_console")
        app.update()

        ctrl = app._debug_console_controller
        pop1 = app._open_debug_console_popout()
        app.update()
        self.assertEqual(len(ctrl.views), 2)
        handler_name = pop1.protocol("WM_DELETE_WINDOW")
        self.assertTrue(bool(handler_name))
        pop1.tk.call(handler_name)
        app.update()
        self.assertEqual(len(ctrl.views), 1)
        self.assertIsNotNone(ctrl._poll_job)
        self.assertFalse(getattr(app.logger, "_closed", False))

        pop2 = app._open_debug_console_popout()
        app.update()
        self.assertEqual(len(ctrl.views), 2)
        ctrl._popout_view.btn_redock.invoke()
        app.update()
        self.assertEqual(len(ctrl.views), 1)
        self.assertFalse(pop2.winfo_exists())

        app.logger.info("Debug Console", "after-redock-probe")
        ctrl._poll()
        app.update()
        rendered = app.debug_console_view.text.get("1.0", "end")
        self.assertIn("after-redock-probe", rendered)

        app.destroy()
        self.app = None
        del pop1, pop2, ctrl, app
        gc.collect()
        gc.collect()
        self.assertIsNone(ref())

    def test_03_bottom_dock_collapse_expand_and_tab_reopen_with_tooltip_sync(self):
        app = self._make_app()
        self.assertFalse(app._bottom_dock_collapsed)
        self.assertEqual(app.btn_bottom_collapse.cget("text"), "v")
        self.assertEqual(app.btn_bottom_collapse._tooltip.text, "Collapse Bottom Dock")

        app.btn_bottom_collapse.invoke()
        app.update()
        self.assertTrue(app._bottom_dock_collapsed)
        self.assertEqual(app.btn_bottom_collapse.cget("text"), "^")
        self.assertEqual(app.btn_bottom_collapse._tooltip.text, "Expand Bottom Dock")
        self.assertEqual(app.bottom_tab_bar.winfo_manager(), "pack")
        self.assertEqual(app.tab_raw_frame.winfo_manager(), "")

        app.btn_tab_raw_text.invoke()
        app.update()
        self.assertFalse(app._bottom_dock_collapsed)
        self.assertEqual(app._bottom_tab, "raw_text")
        self.assertEqual(app.btn_bottom_collapse.cget("text"), "v")
        self.assertEqual(app.btn_bottom_collapse._tooltip.text, "Collapse Bottom Dock")
        self.assertEqual(app.tab_raw_text_frame.winfo_manager(), "pack")

    def test_04_raw_text_display_restore_locked_box_and_box0_meta(self):
        app = self._make_app()
        v2_path = _make_v2_script(self.tmp_dir / "sample_pa02a.v2")
        app.open_file(v2_path)
        app.update()

        # Dialogue mode: Quick Edit tab is hidden, other 3 visible
        self.assertFalse(bool(app.var_continuous_view.get()))
        self.assertEqual(app.btn_tab_quick_edit.winfo_manager(), "")
        self.assertEqual(app.btn_tab_raw_commands.winfo_manager(), "pack")
        self.assertEqual(app.btn_tab_raw_text.winfo_manager(), "pack")
        self.assertEqual(app.btn_tab_debug_console.winfo_manager(), "pack")

        # Box 0 Meta -> Restore disabled with explanatory message
        app.current_box_idx = 0
        app.is_box0_active = False
        app.on_prev_box()
        app._switch_bottom_tab("raw_text")
        app.update()
        self.assertTrue(app.is_box0_active)
        self.assertEqual(str(app.btn_restore_dialogue_box.cget("state")), "disabled")
        self.assertIn("Meta (Box 0)", app.txt_raw_text.get("1.0", "end"))
        self.assertIn("Unavailable for Meta (Box 0)", app.btn_restore_dialogue_box._tooltip.text)

        # Normal dialogue box 0: edit speaker & text -> Raw Text keeps original -> Restore -> 1 Undo
        app.on_next_box()
        app.update()
        self.assertFalse(app.is_box0_active)
        self.assertEqual(app.current_box_idx, 0)
        self.assertEqual(str(app.btn_restore_dialogue_box.cget("state")), "normal")
        raw_snapshot_text = app.txt_raw_text.get("1.0", "end")
        self.assertIn("ActorA", app.lbl_raw_text_title.cget("text"))
        self.assertIn("日本語セリフ1", raw_snapshot_text)
        self.assertNotIn("ActorA\n\n", raw_snapshot_text)

        app.entry_speaker.delete(0, "end")
        app.entry_speaker.insert(0, "EditedActor")
        app._commit_speaker_edit()
        app.txt_dialogue.delete("1.0", "end")
        app.txt_dialogue.insert("1.0", "Translated Line 1")
        app._flush_active_widget()
        app.update()
        self.assertEqual(app.current_doc.boxes[0].speaker, "EditedActor")
        self.assertEqual(app.current_doc.boxes[0].text, "Translated Line 1")

        with patch.object(misora_app.messagebox, "askyesno", return_value=True):
            app.btn_restore_dialogue_box.invoke()
            app.update()
        self.assertEqual(app.current_doc.boxes[0].speaker, "ActorA")
        self.assertEqual(app.current_doc.boxes[0].text, "日本語セリフ1")
        app._shortcut_undo()
        app.update()
        self.assertEqual(app.current_doc.boxes[0].speaker, "EditedActor")
        self.assertEqual(app.current_doc.boxes[0].text, "Translated Line 1")

        # Locked Box 1: edit -> lock -> Restore preserves lock + 1 Undo preserves lock
        app.on_next_box()
        app.update()
        self.assertEqual(app.current_box_idx, 1)
        app.txt_dialogue.delete("1.0", "end")
        app.txt_dialogue.insert("1.0", "Edited Locked Line 2")
        app._flush_active_widget()
        app.on_toggle_lock_current_box()
        app.update()
        self.assertIn(1, app._locked_boxes)

        with patch.object(misora_app.messagebox, "askyesno", return_value=True):
            app.btn_restore_dialogue_box.invoke()
            app.update()
        self.assertEqual(app.current_doc.boxes[1].speaker, "ActorB")
        self.assertEqual(app.current_doc.boxes[1].text, "日本語セリフ2")
        self.assertIn(1, app._locked_boxes)
        self.assertIn(app.current_doc.boxes[1].uid, app._locked_box_uids)

        app._shortcut_undo()
        app.update()
        self.assertEqual(app.current_doc.boxes[1].text, "Edited Locked Line 2")
        self.assertIn(1, app._locked_boxes)
        self.assertIn(app.current_doc.boxes[1].uid, app._locked_box_uids)

        # All Script mode makes Quick Edit tab visible
        app.var_continuous_view.set(True)
        app._on_toggle_continuous_view()
        app.update()
        self.assertEqual(app.btn_tab_quick_edit.winfo_manager(), "pack")


if __name__ == "__main__":
    unittest.main()
