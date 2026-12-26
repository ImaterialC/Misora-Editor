"""Live Windows Tk regressions for Track 5 selection, chrome and titles."""
from __future__ import annotations

import gc
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from pathlib import Path
from unittest.mock import patch

import misora
from core.story_ast import Record, StoryDocument
from ui.dialogs.options_modal import OptionsSettingsModal
from ui.theme_utils import THEME_PRESETS, get_all_script_card_palette


class Track5LiveTk(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="misora_track5_")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        config = self.root / "config.json"
        config.write_text("{}", encoding="utf-8")
        for target, name, value in (
            (misora, "CONFIG_PATH", config),
            *((misora.messagebox, name, False) for name in
              ("askyesno", "askyesnocancel", "showinfo", "showwarning", "showerror")),
        ):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.app = None
        self.addCleanup(self.close_app)
        self.app = misora.MisoraApp(restore_session=False, show_splash=False,
                                    allow_first_run_wizard=False)
        self.app._test_bypass_dialogs = True
        self.app.geometry("1220x780+40+40")
        self.app.deiconify()
        self.app.update()

    def close_app(self):
        if self.app is None:
            return
        try:
            for job in self.app.tk.call("after", "info"):
                self.app.after_cancel(job)
            if getattr(self.app, "logger", None):
                self.app.logger.close()
        finally:
            self.app.destroy()
            self.app = None
            tk._default_root = None
            gc.collect()

    def load_story(self, name="story.v2.txt"):
        records = [Record(0, "fade", ["Episode"]), Record(32, "cmd_32", ["Arc"])]
        for i in range(35):
            if i:
                records.append(Record(10, "touch", []))
            records.append(Record(6, "print", ["Speaker", f"Box {i + 1} line one\\nLine two"]))
        path = self.root / name
        path.write_text(StoryDocument(records).to_v2_text(), encoding="utf-8")
        self.app.open_file(path, reload_from_disk=True)
        self.app.update()
        return path

    def all_script(self):
        self.app.var_continuous_view.set(True)
        self.app._on_toggle_continuous_view()
        self.app.update()

    def pointer(self):
        return -1 if self.app.is_box0_active else self.app.current_box_idx

    def key_on_focus(self, key):
        widget = self.app.focus_get()
        self.assertIsNotNone(widget)
        widget.event_generate(key)
        self.app.update()

    def test_shift_walk_recycling_and_escape(self):
        self.load_story()
        self.all_script()
        app = self.app
        app._focus_continuous_box(0)
        app._as_selection_anchor = None
        app._as_shift_range = None
        app._selected_boxes.clear()
        app.update()
        app._as_visible_cards[0].txt_body.focus_force()
        app.update()
        initial_bindings = {id(card): card.bound_box_idx for card in app._as_card_pool}
        self.assertLessEqual(len(app._as_card_pool), 1000)
        self.assertLess(len(app._as_card_pool), 35)
        with patch.object(app, "_render_continuous_view", wraps=app._render_continuous_view) as render:
            for index in range(1, 35):
                self.key_on_focus("<Shift-Down>")
                self.assertEqual(self.pointer(), index)
                self.assertEqual(app._selected_boxes, set(range(index + 1)))
                self.assertIs(app.focus_get(), app._as_visible_cards[index].txt_body)
            self.assertTrue(any(initial_bindings.get(id(c)) != c.bound_box_idx
                                for c in app._as_card_pool))
            for index in range(33, -2, -1):
                self.key_on_focus("<Shift-Up>")
                self.assertEqual(self.pointer(), index)
                self.assertEqual(app._selected_boxes, set(range(min(index, 0), max(index, 0) + 1)))
            self.assertIn(-1, app._selected_boxes)
            self.key_on_focus("<Shift-Down>")
            self.assertEqual((self.pointer(), app._selected_boxes), (0, {0}))
            self.key_on_focus("<Escape>")
            self.assertFalse(app._selected_boxes)
            render.assert_not_called()

    def test_shift_click_body_checkbox_and_native_quick_edit(self):
        self.load_story()
        self.all_script()
        app = self.app
        app._focus_continuous_box(0)
        app._selected_boxes.clear()
        app._as_selection_anchor = 0
        app._as_shift_range = None
        app.update()
        card = app._as_visible_cards[2]
        card.txt_body.event_generate("<Shift-Button-1>", x=8, y=5)
        app.update()
        self.assertEqual((self.pointer(), app._selected_boxes), (2, {0, 1, 2}))
        self.assertFalse(card.txt_body.tag_ranges("sel"))
        card = app._as_visible_cards[1]
        card.lbl_sel.event_generate("<Shift-Button-1>")
        app.update()
        self.assertEqual((self.pointer(), app._selected_boxes), (2, {0, 1}))
        self.assertFalse(card.txt_body.tag_ranges("sel"))
        edit = app.txt_quick_edit
        edit.focus_force()
        edit.mark_set("insert", "1.0")
        app.update()
        self.key_on_focus("<Shift-Down>")
        self.assertTrue(edit.tag_ranges("sel"))
        self.key_on_focus("<Shift-Up>")
        self.assertEqual(self.pointer(), 2)

    def test_four_rendered_card_states_in_light_and_dark(self):
        self.load_story()
        self.all_script()
        app = self.app
        for name in ("Misora Purple & White", "Misora Classic (Dark)"):
            with self.subTest(theme=name):
                app.theme = dict(THEME_PRESETS[name])
                app._apply_theme_and_fonts_live(save=False)
                app._focus_continuous_box(0)
                app._selected_boxes = {1, 2}
                app._focus_continuous_box(2)
                app.update()
                for index, active, selected in ((0, False, False), (1, False, True), (2, True, True)):
                    card = app._as_visible_cards[index]
                    pal = get_all_script_card_palette(app.theme, is_active=active, is_selected=selected)
                    self.assertEqual(card.cget("bg"), pal["card_bg"])
                    self.assertEqual(card.left_rail.cget("bg"), pal["rail_bg"])
                    self.assertEqual(card.cget("highlightbackground"), pal["border_col"])
                    self.assertEqual(card.txt_body.cget("highlightbackground"), pal["body_border"])
                app._selected_boxes.clear()
                app._refresh_as_visible_selection_slots()
                card = app._as_visible_cards[2]
                pal = get_all_script_card_palette(app.theme, is_active=True, is_selected=False)
                self.assertEqual(card.left_rail.cget("bg"), pal["rail_bg"])
                self.assertEqual(card.txt_body.cget("highlightbackground"), pal["body_border"])

    def test_scrollbars_and_native_chrome_lifecycle(self):
        app = self.app
        with patch.object(misora, "apply_windows_dark_title_bar_to_tk", return_value=True) as apply:
            app.theme = dict(THEME_PRESETS["Misora Classic (Dark)"])
            app._apply_theme_and_fonts_live(save=False)
            apply.reset_mock()
            app.deiconify()
            apply.assert_any_call(app, True)
            apply.reset_mock()
            modal = OptionsSettingsModal(app, "paths")
            self.addCleanup(modal.close)
            app.update()
            apply.assert_any_call(modal.window, True)
            style = ttk.Style(app)
            def scrollbars(widget):
                found = [widget] if isinstance(widget, ttk.Scrollbar) else []
                for child in widget.winfo_children():
                    found.extend(scrollbars(child))
                return found
            bars = scrollbars(app)
            self.assertTrue(bars)
            self.assertTrue(any(str(bar).startswith(str(modal.window) + ".") for bar in bars))
            dark_trough = style.lookup("Vertical.TScrollbar", "troughcolor")
            self.assertTrue(dark_trough)
            apply.reset_mock()
            app.theme = dict(THEME_PRESETS["Misora Purple & White"])
            app._apply_theme_and_fonts_live(save=False)
            app.update()
            apply.assert_any_call(app, False)
            apply.assert_any_call(modal.window, False)
            self.assertNotEqual(dark_trough, style.lookup("Vertical.TScrollbar", "troughcolor"))
            for bar in bars:
                self.assertTrue(style.lookup("Horizontal.TScrollbar" if str(bar.cget("orient")) == "horizontal"
                                             else "Vertical.TScrollbar", "background"))

    def test_startup_dirty_metadata_undo_and_close_titles(self):
        app = self.app
        base = f"Misora: Story Editor v{misora.__version__}"
        self.assertEqual(app.title(), base)
        first = self.load_story()
        self.assertEqual(app.title(), f"story.v2.txt — Episode (Arc) — {base}")
        app.is_box0_active = True
        app._update_views()
        app.var_box0_title.set("Changed Episode")
        self.assertTrue(app._on_box0_metadata_edited())
        app._dirty_state_changed()
        self.assertEqual(app.title(), f"*story.v2.txt — Changed Episode (Arc) — {base}")
        app.on_undo()
        self.assertIn("Episode (Arc)", app.title())
        self.assertNotIn("Changed Episode", app.title())
        second = self.load_story("second.v2.txt")
        self.assertTrue(app.title().endswith(base))
        app.close_file(second)
        if first in app.open_documents:
            app.open_documents[first]["dirty"] = False
        app.is_dirty = False
        app.close_file(first)
        self.assertEqual(app.title(), base)

    def test_aud13_shift_click_checkbox_then_shift_down_uses_selection_cursor(self):
        self.load_story()
        self.all_script()
        app = self.app
        app._focus_continuous_box(0)
        app._selected_boxes.clear()
        app._as_selection_anchor = None
        app._as_shift_range = None
        app._as_shift_cursor = None
        app.update()
        app._as_visible_cards[2].lbl_sel.event_generate("<Shift-Button-1>")
        app.update()
        self.assertEqual((self.pointer(), app._selected_boxes), (0, {0, 1, 2}))
        self.assertEqual(app._as_shift_cursor, 2)
        app._as_visible_cards[2].txt_body.focus_force()
        app.update()
        self.key_on_focus("<Shift-Down>")
        self.assertEqual((self.pointer(), app._selected_boxes), (3, {0, 1, 2, 3}))
        self.assertEqual(app._as_shift_cursor, 3)
        self.key_on_focus("<Down>")
        self.assertEqual(self.pointer(), 4)
        self.assertIsNone(app._as_shift_cursor)
        self.assertIsNone(app._as_shift_range)
        self.assertEqual(app._as_selection_anchor, 4)
        self.assertEqual(app._selected_boxes, {0, 1, 2, 3})
        self.key_on_focus("<Shift-Down>")
        self.assertEqual((self.pointer(), app._selected_boxes), (5, {0, 1, 2, 3, 4, 5}))
        self.assertEqual(app._as_shift_range, {4, 5})
        self.assertEqual(app._as_shift_cursor, 5)

    def test_aud23a_shift_drag_does_not_select_readonly_card_text(self):
        self.load_story()
        self.all_script()
        app = self.app
        card = app._as_visible_cards[0]
        box0 = app._as_box0_card
        for widget in (card.txt_body, card.txt_source, box0.txt_summary, box0.lbl_meta):
            with self.subTest(widget=str(widget)):
                widget.event_generate("<Shift-Button-1>", x=4, y=4)
                widget.event_generate("<Shift-B1-Motion>", x=30, y=4)
                app.update()
                self.assertFalse(widget.tag_ranges("sel"))
                widget.event_generate("<Button-1>", x=4, y=4)
                widget.event_generate("<B1-Motion>", x=30, y=4)
                app.update()

    def test_aud07_custom_midgray_theme_keeps_text_contrast_across_dock_tabs(self):
        from ui.theme_utils import _ensure_wcag_fg, wcag_contrast_ratio

        self.load_story()
        self.all_script()
        app = self.app
        app.theme = dict(THEME_PRESETS["Misora Purple & White"])
        app.theme.update(bg_dark="#888888", bg_panel="#888888", bg_editor="#888888",
                         highlight_bg="#888888", fg_text="#888888", fg_muted="#888888")
        app._apply_theme_and_fonts_live(save=False)
        app.update()
        for bg_key in ("bg_panel", "bg_editor", "highlight_bg", "bg_dark"):
            fg = _ensure_wcag_fg(app.theme["fg_text"], app.theme[bg_key], "#14141a", "#ffffff")
            self.assertGreaterEqual(wcag_contrast_ratio(fg, app.theme[bg_key]), 4.5)
        for tab in ("quick_edit", "raw_text", "all_script"):
            app._switch_dock_tab(tab)
            app.update()
            self.assertGreaterEqual(wcag_contrast_ratio(
                str(app.txt_quick_edit.cget("fg")), str(app.txt_quick_edit.cget("bg"))), 4.5)


if __name__ == "__main__":
    unittest.main()
