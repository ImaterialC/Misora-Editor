"""Windows Tk integration coverage for v1.5 Track 4."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import misora
from core.script_codec import DialogueBlock, ParseResult
from core.story_ast import Record, StoryDocument
from tests import test_glossary_desktop
from ui.dialogs.common import ScriptPastePreviewDialog
from ui.dialogs.options_modal import OptionsSettingsModal
from ui.dialogs.setup_wizard import FirstRunSetupWizard


class Track4LiveTk(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="misora_track4_")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = self.root / "config.json"
        self.config.write_text("{}", encoding="utf-8")
        p = patch.object(misora, "CONFIG_PATH", self.config)
        p.start()
        self.addCleanup(p.stop)
        for name in ("askyesno", "askyesnocancel", "showinfo", "showwarning", "showerror"):
            p = patch.object(misora.messagebox, name, return_value=False)
            p.start()
            self.addCleanup(p.stop)
        self.app = None
        self.addCleanup(self.close_app)

    def close_app(self):
        if self.app is not None:
            self.app.destroy()
            self.app = None

    def make_app(self, allow=False):
        self.app = misora.MisoraApp(restore_session=False, show_splash=False, allow_first_run_wizard=allow)
        self.app.geometry("1280x800+40+40")
        self.app.update_idletasks()
        return self.app

    def story_files(self):
        doc = StoryDocument([
            Record(6, "print", ["A", "First"]),
            Record(6, "print", ["B", "Second"]),
            Record(6, "print", ["C", "Third"]),
        ])
        paths = [self.root / f"story{i}.v2.txt" for i in range(3)]
        for path in paths:
            path.write_text(doc.to_v2_text(), encoding="utf-8")
        return paths

    def test_wizard_gate_and_persistence(self):
        app = self.make_app(False)
        app._first_run_wizard_needed = True
        with patch.object(app, "on_open_setup_wizard") as launch:
            self.assertFalse(app._maybe_open_first_run_wizard())
            launch.assert_not_called()
        self.close_app()
        app = self.make_app(True)
        app._first_run_wizard_needed = True
        with patch.object(app, "on_open_setup_wizard") as launch:
            self.assertTrue(app._maybe_open_first_run_wizard())
            launch.assert_called_once_with(first_run=True, from_options=False)

        fixture = test_glossary_desktop.DesktopGlossaryTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        for action in ("finish", "more_settings", "skip"):
            with self.subTest(action=action):
                wizard = FirstRunSetupWizard(app, repo_root=self.root, first_run=False)
                wizard._var_glossary.set(str(fixture.root))
                self.assertTrue(wizard._var_glossary_enabled.get())
                wizard._gloss_cb.invoke()
                self.assertFalse(wizard._var_glossary_enabled.get())
                wizard._on_clear("glossary", wizard._var_glossary)
                self.assertFalse(wizard._var_glossary_enabled.get())
                wizard._var_glossary.set(str(self.root / "missing"))
                wizard._on_next()
                self.assertEqual(wizard._step, 1)
                wizard._var_glossary.set(str(fixture.root))
                wizard._on_next()
                self.assertEqual(wizard._step, 2)
                if action == "skip":
                    wizard._on_skip()
                else:
                    wizard._finish(action)
                with patch.object(app, "_open_options_dialog") as options:
                    app._apply_setup_wizard_result(wizard.result)
                    self.assertEqual(options.call_count, int(action == "more_settings"))
                self.assertTrue(json.loads(self.config.read_text(encoding="utf-8"))["setup_wizard_completed"])

    def test_options_paths_wizard_refresh(self):
        app = self.make_app()
        modal = OptionsSettingsModal(app, "paths")
        self.addCleanup(modal.close)
        app.update_idletasks()
        self.assertTrue(modal._paths_scroll_canvas.winfo_exists())
        self.assertTrue(modal._cdn_folder_entry.winfo_exists())
        self.assertTrue(modal._cdn_folder_browse_btn.winfo_exists())
        self.assertTrue(modal._cdn_folder_clear_btn.winfo_exists())
        with patch.object(app, "on_open_setup_wizard") as launch, \
             patch.object(modal, "show_category", wraps=modal.show_category) as refresh:
            modal._on_run_setup_wizard()
            launch.assert_called_once_with(first_run=False, from_options=True)
            refresh.assert_called_once_with("paths")

    def test_opened_files_keyboard_focus_and_scroll(self):
        app = self.make_app()
        paths = self.story_files()
        for path in paths:
            app.open_file(path)
        app._switch_dock_tab("files")
        app.update()
        widget = app.txt_opened_files
        widget.focus_force()
        app.update()
        line = next(n for n, path in app._opened_files_line_map.items() if path == paths[0])
        bbox = widget.bbox(f"{line}.0")
        self.assertIsNotNone(bbox)
        widget.event_generate("<Button-1>", x=bbox[0] + 2, y=bbox[1] + 2)
        app.update()
        self.assertEqual(app.current_file_path, paths[0])
        self.assertIs(app.focus_get(), widget)
        with patch.object(widget, "see", wraps=widget.see) as see:
            for key, target in (("<Down>", paths[1]), ("<Down>", paths[2]),
                                ("<Up>", paths[1]), ("<End>", paths[2]), ("<Home>", paths[0])):
                widget.event_generate(key)
                app.update()
                self.assertEqual(app.current_file_path, target)
                self.assertIs(app.focus_get(), widget)
            self.assertGreaterEqual(see.call_count, 5)
        # Windows Tk does not dispatch synthetic KP_Enter key events reliably.
        # Exercise its registered binding through the working Return key event.
        return_binding = widget.bind("<Return>")
        keypad_binding = widget.bind("<KP_Enter>")
        self.assertTrue(return_binding)
        self.assertTrue(keypad_binding)
        try:
            for binding in (return_binding, keypad_binding):
                widget.tk.call("bind", str(widget), "<Return>", binding)
                widget.focus_force()
                app.update()
                widget.event_generate("<Return>")
                app.update()
                target = (app.txt_box0_summary if app.is_box0_active else
                          app.txt_continuous if app.var_continuous_view.get() else app.txt_dialogue)
                self.assertIs(app.focus_get(), target)
        finally:
            widget.tk.call("bind", str(widget), "<Return>", return_binding)

    def test_aud14_setup_wizard_restores_options_grab_and_handles_dead_grab(self):
        app = self.make_app()
        modal = OptionsSettingsModal(app, "paths")
        app.update()
        self.assertIs(app.grab_current(), modal.window)
        wizard = FirstRunSetupWizard(app, repo_root=self.root, first_run=False)
        app.update()
        self.assertIs(app.grab_current(), wizard)
        wizard._close()
        app.update()
        self.assertIs(app.grab_current(), modal.window)
        # A stale previous grab must be ignored safely after its owner is destroyed.
        modal.window.destroy()
        wizard = FirstRunSetupWizard(app, repo_root=self.root, first_run=False)
        wizard._previous_grab = modal.window
        wizard._close()
        self.assertIsNone(app.grab_current())

    def test_aud23b_drop_hit_test_rejects_overlapping_nonmodal_toplevel(self):
        app = self.make_app()
        popup = __import__("tkinter").Toplevel(app)
        popup.geometry("260x120+60+60")
        popup.update()
        with patch.object(app, "winfo_containing", return_value=popup):
            self.assertFalse(app._is_point_in_editor_workspace((80, 80)))

    def test_workspace_drop_choices_and_replace_undo(self):
        app = self.make_app()
        app.open_file(self.story_files()[0])
        app.update()
        def center(widget):
            return (widget.winfo_rootx() + widget.winfo_width() // 2,
                    widget.winfo_rooty() + widget.winfo_height() // 2)
        self.assertTrue(app._is_point_in_editor_workspace(center(app.v_paned)))
        for name in ("left_frame", "right_rail"):
            widget = getattr(app, name)
            with self.subTest(widget=name):
                self.assertTrue(widget.winfo_ismapped())
                self.assertFalse(app._is_point_in_editor_workspace(center(widget)))
        app._set_left_panel_visible(False)
        app.update()
        self.assertTrue(app.left_rail.winfo_ismapped())
        self.assertFalse(app._is_point_in_editor_workspace(center(app.left_rail)))
        app._open_side_drawer("mtl")
        app.update()
        self.assertTrue(app.side_drawer.winfo_ismapped())
        self.assertFalse(app._is_point_in_editor_workspace(center(app.side_drawer)))
        bundle = self.root / "source.unity3d"
        xy = center(app.v_paned)
        for choice, handled in (("replace", True), ("open", False), ("cancel", True)):
            with patch.object(misora, "ask_workspace_bundle_drop_action", return_value=choice), \
                 patch.object(app, "on_import_from_unity3d") as replace:
                self.assertEqual(app._handle_workspace_unity3d_drop(bundle, xy), handled)
                self.assertEqual(replace.call_count, int(choice == "replace"))
        before = app.current_doc.to_v2_text()
        with patch.object(app, "is_box_locked", side_effect=lambda i: i == 1):
            result = ParseResult(blocks=[DialogueBlock("A", "New first"), DialogueBlock("B", "New second")])
            self.assertTrue(app._show_paste_preview_and_apply(parsed_result=result, start_box_index=0,
                                                              _force_ordinary=True, confirm=False))
        self.assertEqual(app.current_doc.boxes[1].clean_text, "Second")
        app.on_undo()
        self.assertEqual(app.current_doc.to_v2_text(), before)

    def test_preview_locked_short_source_and_lipsync_speaker(self):
        app = self.make_app()
        app.open_file(self.story_files()[0])
        result = ParseResult(blocks=[DialogueBlock("A", "New")])
        with patch.object(app, "is_box_locked", side_effect=lambda i: i == 0):
            dlg = ScriptPastePreviewDialog(app, result, 0)
        self.assertIn("[LOCKED]", dlg.tree.item(dlg.tree.get_children()[0], "values")[0])
        labels = []
        def collect(widget):
            if "text" in widget.keys():
                labels.append(str(widget.cget("text")))
            for child in widget.winfo_children():
                collect(child)
        collect(dlg)
        self.assertTrue(any("2 remaining box(es)" in label for label in labels))
        self.assertTrue(any("1 locked box(es)" in label for label in labels))
        dlg.on_cancel()
        with patch.object(app.current_doc.__class__, "supports_speaker_edit", False, create=True):
            dlg = ScriptPastePreviewDialog(app, result, 0)
            def find_speaker(widget):
                if "text" in widget.keys() and widget.cget("text") == "Apply speaker names from script":
                    return widget
                return next((found for child in widget.winfo_children() if (found := find_speaker(child))), None)
            checkbox = find_speaker(dlg)
            self.assertIsNotNone(checkbox)
            self.assertIn("disabled", checkbox.state())
            dlg.on_cancel()

    def test_file_menu_import_entry(self):
        app = self.make_app()
        labels = [app.file_menu.entrycget(i, "label") for i in range(app.file_menu.index("end") + 1)
                  if app.file_menu.type(i) != "separator"]
        self.assertIn("Import from .unity3d...", labels)


if __name__ == "__main__":
    unittest.main()
