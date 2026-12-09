#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Live Windows 11 Tkinter tests for PA-03 Right Drawer AI Prompt, Quick Launch, and Options."""
from __future__ import annotations

import gc
import json
import shutil
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
import weakref
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import misora
from core.ai_prompt_presets import DEFAULT_AI_PROMPT_TEMPLATE, DEFAULT_QUICK_LAUNCH_TARGETS
from core.script_codec import serialize
from core.story_ast import Record, StoryDocument
from ui.dialogs.options_modal import CATEGORIES
from ui.theme_utils import wcag_contrast_ratio


def _make_v2_story(path: Path) -> Path:
    doc = StoryDocument([
        Record(cmd_id=0, cmd_name="fade", args=["Episode Title"]),
        Record(cmd_id=32, cmd_name="cmd_32", args=["Episode Subtitle"]),
        Record(cmd_id=1, cmd_name="log", args=["Episode summary text."]),
        Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Original Box 1"]),
        Record(cmd_id=10, cmd_name="touch", args=[]),
        Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Original Box 2"]),
        Record(cmd_id=10, cmd_name="touch", args=[]),
    ])
    path.write_text(doc.to_v2_text(), encoding="utf-8")
    return path


class TestPA03LiveTk(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="misora_pa03_live_"))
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

    def _make_app(self, geometry: str = "1280x800+40+40") -> misora.MisoraApp:
        app = misora.MisoraApp(restore_session=False, show_splash=False)
        app.backup_folder = str(self.tmp_dir / "backups")
        app.geometry(geometry)
        app.update_idletasks()
        app.update()
        self.app = app
        return app

    def test_01_right_drawer_tab_order_rail_toggle_customize_retirement_and_theme_contrast(self) -> None:
        app = self._make_app()
        self.assertEqual(app._side_drawer_tab, "mtl")

        # Retiring customize shim: _open_side_drawer("customize") opens Right Drawer on default "mtl", NOT Options modal
        app._open_side_drawer("customize")
        app.update_idletasks()
        app.update()
        self.assertTrue(app._side_drawer_visible)
        self.assertEqual(app._side_drawer_tab, "mtl")
        self.assertIsNone(app._options_modal)

        # Exact left-to-right tab order: MTL | AI Prompt | NGUI Glossary + unclipped Pin & Close
        self.assertLess(app.btn_tab_mtl.winfo_rootx(), app.btn_tab_ai_prompt.winfo_rootx())
        self.assertLess(app.btn_tab_ai_prompt.winfo_rootx(), app.btn_tab_glossary.winfo_rootx())
        self.assertLess(app.btn_tab_glossary.winfo_rootx(), app.btn_drawer_pin.winfo_rootx())
        self.assertLess(app.btn_drawer_pin.winfo_rootx(), app.btn_close_drawer.winfo_rootx())
        drawer_right = app.side_drawer.winfo_rootx() + app.side_drawer.winfo_width()
        self.assertLessEqual(app.btn_close_drawer.winfo_rootx() + app.btn_close_drawer.winfo_width(), drawer_right)

        # Rail AI button toggles AI Prompt drawer tab
        app.btn_rail_ai.invoke()
        app.update_idletasks()
        app.update()
        self.assertTrue(app._side_drawer_visible)
        self.assertEqual(app._side_drawer_tab, "ai_prompt")
        self.assertEqual(app.tab_ai_prompt_frame.winfo_manager(), "pack")
        self.assertIn("AI Prompt Drawer", app.btn_rail_ai._tooltip.text)

        panel = app._ai_prompt_panel
        self.assertIsNotNone(panel)
        self.assertNotIn("MisoraShortcuts", panel.txt_ai_prompt.bindtags())

        # Light & Dark WCAG >= 4.5 contrast on AIPromptPanel surfaces and buttons + PA-03 brand icons
        icon_refs_by_theme = {}
        icon_names_by_theme = {}
        for preset in ("Misora Purple & White", "Misora Classic (Dark)"):
            with self.subTest(theme=preset):
                app._apply_theme_preset(preset)
                app.update_idletasks()
                app.update()
                txt_ratio = wcag_contrast_ratio(
                    panel.txt_ai_prompt.cget("fg"),
                    panel.txt_ai_prompt.cget("bg"),
                )
                tip_ratio = wcag_contrast_ratio(
                    panel.lbl_usage_tip.cget("fg"),
                    panel.lbl_usage_tip.cget("bg"),
                )
                hdr_ratio = wcag_contrast_ratio(
                    panel.lbl_quick_launch.cget("fg"),
                    panel.lbl_quick_launch.cget("bg"),
                )
                style = ttk.Style(app)
                act_bg = style.lookup("AIPresetActive.TButton", "background")
                act_fg = style.lookup("AIPresetActive.TButton", "foreground")
                inact_bg = style.lookup("AIPreset.TButton", "background")
                inact_fg = style.lookup("AIPreset.TButton", "foreground")
                self.assertGreaterEqual(txt_ratio, 4.5)
                self.assertGreaterEqual(tip_ratio, 4.5)
                self.assertGreaterEqual(hdr_ratio, 4.5)
                self.assertGreaterEqual(wcag_contrast_ratio(act_fg, act_bg), 4.5)
                self.assertGreaterEqual(wcag_contrast_ratio(inact_fg, inact_bg), 4.5)

                # All 5 Quick Launch buttons carry live icons with compound="left"
                self.assertEqual(len(panel.quick_launch_buttons), 5)
                self.assertEqual(len(panel._pa03_icon_refs), 5)
                theme_imgs = {}
                for target, btn in panel.quick_launch_buttons.items():
                    img_name = str(btn.cget("image"))
                    self.assertTrue(img_name, msg=f"Missing PA-03 icon on {target} ({preset})")
                    self.assertEqual(str(btn.cget("compound")), "left")
                    self.assertIn(target, panel._pa03_icon_refs)
                    theme_imgs[target] = img_name
                icon_refs_by_theme[preset] = dict(panel._pa03_icon_refs)
                icon_names_by_theme[preset] = theme_imgs

        # Light <-> Dark themes switch icon PhotoImage refs cleanly
        light_refs = icon_refs_by_theme["Misora Purple & White"]
        dark_refs = icon_refs_by_theme["Misora Classic (Dark)"]
        light_names = icon_names_by_theme["Misora Purple & White"]
        dark_names = icon_names_by_theme["Misora Classic (Dark)"]
        for target in panel.quick_launch_buttons:
            self.assertIsNot(light_refs[target], dark_refs[target])
            self.assertNotEqual(light_names[target], dark_names[target])

        # Toggle AI Prompt rail button again closes drawer
        app.btn_rail_ai.invoke()
        app.update_idletasks()
        self.assertFalse(app._side_drawer_visible)

    def test_02_presets_persistence_reset_and_empty_preset_copy_parity(self) -> None:
        app = self._make_app()
        story_p = _make_v2_story(self.tmp_dir / "story_presets.v2.txt")
        app.open_file(story_p)
        app._open_side_drawer("ai_prompt")
        app.update_idletasks()
        app.update()

        panel = app._ai_prompt_panel
        self.assertEqual(panel.txt_ai_prompt.get("1.0", "end-1c"), DEFAULT_AI_PROMPT_TEMPLATE)

        # Modify slot 0 and slot 1
        panel.txt_ai_prompt.delete("1.0", "end")
        panel.txt_ai_prompt.insert("1.0", "Modified Slot 0")
        panel.select_preset("1")
        panel.txt_ai_prompt.delete("1.0", "end")
        panel.txt_ai_prompt.insert("1.0", "Custom Slot 1 Prompt")
        panel.flush_edits(save=True)

        # Reset Default restores ★ 0 ONLY and keeps slot 1 intact
        panel.on_reset_default()
        self.assertEqual(app._ai_prompt_presets["slots"]["0"], DEFAULT_AI_PROMPT_TEMPLATE)
        self.assertEqual(app._ai_prompt_presets["slots"]["1"], "Custom Slot 1 Prompt")

        # Empty slot 2 -> on_copy_ai_prompt matches serialize() byte-for-byte
        panel.select_preset("2")
        self.assertEqual(panel.txt_ai_prompt.get("1.0", "end-1c"), "")
        app.on_copy_ai_prompt()
        expected_csif = serialize(app.current_doc, scope="all", include_metadata="auto")
        self.assertEqual(app.safe_clipboard_get(), expected_csif)

        # Persistence across config reload
        panel.select_preset("1")
        saved = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["ai_prompt_presets"]["active_slot"], "1")
        self.assertEqual(saved["ai_prompt_presets"]["slots"]["1"], "Custom Slot 1 Prompt")

        app.destroy()
        self.app = None

        app2 = self._make_app()
        app2._open_side_drawer("ai_prompt")
        app2.update_idletasks()
        self.assertEqual(app2._ai_prompt_presets["active_slot"], "1")
        self.assertEqual(app2._ai_prompt_panel.txt_ai_prompt.get("1.0", "end-1c"), "Custom Slot 1 Prompt")

    def test_03_shortcut_isolation_active_widget_guard_and_paste_autosave(self) -> None:
        app = self._make_app()
        story_p = _make_v2_story(self.tmp_dir / "story_shortcuts.v2.txt")
        app.open_file(story_p)
        app._open_side_drawer("ai_prompt")
        app.update_idletasks()
        app.update()

        # Make one story edit so undo_journal has a real story operation
        app.txt_dialogue.delete("1.0", "end")
        app.txt_dialogue.insert("1.0", "Edited Story Box 1")
        app._commit_widget_edit(app.txt_dialogue)
        self.assertEqual(app.current_doc.boxes[0].clean_text, "Edited Story Box 1")
        self.assertTrue(app.undo_journal.can_undo(str(app.current_file_path)))

        panel = app._ai_prompt_panel
        panel.select_preset("3")
        txt = panel.txt_ai_prompt
        txt.focus_force()
        app.update()

        # _get_active_text_widget() returns None immediately for txt_ai_prompt and any AIPromptPanel child
        self.assertIsNone(app._get_active_text_widget())
        panel.btn_copy_prompt.focus_force()
        app.update()
        self.assertIsNone(app._get_active_text_widget())
        txt.focus_force()
        app.update()

        # Empty undo stack Ctrl+Z raises no TclError and does NOT undo story undo_journal
        txt.event_generate("<Control-z>")
        app.update()
        self.assertEqual(app.current_doc.boxes[0].clean_text, "Edited Story Box 1")

        # Type into txt_ai_prompt, then local Ctrl+Z / Ctrl+Y / Ctrl+A
        txt.insert("1.0", "Prompt alpha")
        txt.edit_separator()
        txt.insert("end", " beta")
        txt.event_generate("<Control-z>")
        app.update()
        self.assertEqual(txt.get("1.0", "end-1c"), "Prompt alpha")
        self.assertEqual(app.current_doc.boxes[0].clean_text, "Edited Story Box 1")

        txt.event_generate("<Control-y>")
        app.update()
        self.assertEqual(txt.get("1.0", "end-1c"), "Prompt alpha beta")

        txt.event_generate("<Control-a>")
        app.update()
        self.assertEqual(txt.get("sel.first", "sel.last"), "Prompt alpha beta")

        # Ctrl+B / Ctrl+I / Ctrl+H focused in txt_ai_prompt must NOT mutate story or open Find/Replace
        txt.event_generate("<Control-b>")
        txt.event_generate("<Control-i>")
        txt.event_generate("<Control-h>")
        app.update()
        self.assertEqual(txt.get("1.0", "end-1c"), "Prompt alpha beta")
        self.assertEqual(app.current_doc.boxes[0].clean_text, "Edited Story Box 1")
        self.assertFalse(app._search_bar_visible)

        # Ribbon wrappers (apply_ngui_wrapper, on_insert_font_size) must NEVER mutate txt_ai_prompt
        before_prompt = txt.get("1.0", "end-1c")
        app.apply_ngui_wrapper("[b]", "[/b]")
        app.on_insert_font_size("20")
        self.assertEqual(txt.get("1.0", "end-1c"), before_prompt)

        # <<Paste>> triggers <<Modified>> and schedules debounced autosave
        txt.focus_force()
        app.safe_clipboard_set(" pasted")
        panel._cancel_autosave_job()
        txt.event_generate("<<Paste>>")
        app.update()
        self.assertIsNotNone(panel._autosave_after_id)

        # Ctrl+Shift+T flushes edits and invokes on_copy_ai_prompt()
        with patch.object(app, "on_copy_ai_prompt") as mock_copy:
            txt.event_generate("<Control-Shift-T>")
            app.update()
            mock_copy.assert_called_once()

    def test_04_quick_launch_options_modal_dpi_fit_and_destroy_no_write(self) -> None:
        app = self._make_app("1280x800+40+40")
        ref = weakref.ref(app)
        app._open_side_drawer("ai_prompt")
        app.update_idletasks()
        app.update()

        panel = app._ai_prompt_panel
        # Quick Launch calls webbrowser.open(url, new=2) via legacy seam
        with patch.object(misora.webbrowser, "open", return_value=True) as mock_open:
            self.assertTrue(panel.launch_target("ChatGPT"))
            mock_open.assert_called_once_with(DEFAULT_QUICK_LAUNCH_TARGETS["ChatGPT"], new=2)

        # Invalid URL in memory is blocked fail-closed with error toast and NEVER calls webbrowser.open
        app._ai_quick_launch_urls["ChatGPT"] = "javascript:alert(1)"
        toasts = []
        orig_toast = app.show_toast
        app.show_toast = lambda msg, **kw: (toasts.append((msg, kw)), orig_toast(msg, **kw))
        with patch.object(misora.webbrowser, "open", return_value=True) as mock_open_bad:
            self.assertFalse(panel.launch_target("ChatGPT"))
            mock_open_bad.assert_not_called()
        self.assertTrue(any(kw.get("is_error") for _m, kw in toasts))

        # 5-category Options modal -> AI Quick Launch validation, icons, save, and Reset Defaults
        modal = app._open_options_dialog("ai_quick_launch")
        app.update_idletasks()
        app.update()
        self.assertEqual(len(modal._category_buttons), 5)
        self.assertEqual(len(CATEGORIES), 5)
        self.assertEqual(len(modal._ql_target_labels), 5)
        self.assertEqual(len(modal._pa03_icon_refs), 5)
        for target, lbl in modal._ql_target_labels.items():
            self.assertTrue(str(lbl.cget("image")), msg=f"Missing PA-03 modal icon on {target}")
            self.assertEqual(str(lbl.cget("compound")), "left")

        # Invalid URL fails closed and does NOT mutate saved URLs
        modal._ql_vars["ChatGPT"].set("http://192.168.1.10:3000")
        self.assertFalse(modal._save_quick_launch_urls())
        self.assertEqual(modal._ql_status_labels["ChatGPT"].cget("text"), "Invalid")

        # Reset Defaults populates entries without saving until Save URLs is clicked
        modal._reset_quick_launch_defaults()
        self.assertEqual(modal._ql_vars["ChatGPT"].get(), DEFAULT_QUICK_LAUNCH_TARGETS["ChatGPT"])
        self.assertEqual(app._ai_quick_launch_urls["ChatGPT"], "javascript:alert(1)")

        # Valid Save URLs persists normalized URLs
        modal._ql_vars["Local AI"].set("HTTP://LOCALHOST:3000")
        self.assertTrue(modal._save_quick_launch_urls())
        self.assertEqual(app._ai_quick_launch_urls["Local AI"], "http://localhost:3000")

        # Compact 760x520 Options modal fit check (all 5 URL entries + Save button fit cleanly)
        modal.window.geometry("760x520+40+40")
        modal.window.update_idletasks()
        modal.window.update()
        win_bottom = modal.window.winfo_rooty() + modal.window.winfo_height()
        save_bottom = modal._ql_save_btn.winfo_rooty() + modal._ql_save_btn.winfo_height()
        self.assertLessEqual(save_bottom, win_bottom)
        modal.close()
        self.assertEqual(modal._pa03_icon_refs, {})

        # Compact drawer width fit check (preset row + Quick Launch with icons fit within 330px drawer)
        drawer_w = app.side_drawer.winfo_width()
        drawer_right = app.side_drawer.winfo_rootx() + drawer_w
        self.assertLessEqual(panel.preset_row.winfo_reqwidth(), max(drawer_w, 330))
        self.assertLessEqual(panel.ql_grid.winfo_reqwidth(), 310)
        for target, btn in panel.quick_launch_buttons.items():
            self.assertLessEqual(
                btn.winfo_rootx() + btn.winfo_width(),
                drawer_right,
                msg=f"Quick Launch button {target} clipped past drawer right edge",
            )

        # destroy() while txt_ai_prompt has focus & unsaved text MUST NOT write to misora_config.json
        panel.select_preset("4")
        panel.txt_ai_prompt.focus_force()
        panel.txt_ai_prompt.insert("1.0", "Unsaved on destroy")
        app.update_idletasks()
        with patch.object(app, "_save_user_prefs") as mock_save:
            app.destroy()
            self.app = None
            mock_save.assert_not_called()
        self.assertEqual(panel._pa03_icon_refs, {})

        del panel, modal, app, orig_toast, toasts, lbl, btn
        gc.collect()
        gc.collect()
        self.assertIsNone(ref())


if __name__ == "__main__":
    unittest.main()
