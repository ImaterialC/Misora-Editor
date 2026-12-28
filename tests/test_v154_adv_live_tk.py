#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Live Windows Tkinter tests for v1.5.4/v1.5.5/v1.6.1 native ADV inline editing.

Covers the relocated inline AdvInspector on speaker_view_row (compact Size /
Type controls, ('Normal', 'Feeling', 'Emphasis') readonly picker, double-click
and keyboard activation, tooltip provenance, adv_default_edit_scope in
Options -> Appearance, shared-range confirmation modal, lock gating, Undo/Redo,
hide/destroy cleanup, and 125% scaling layout/contrast).
"""
from __future__ import annotations

import gc
import shutil
import sys
import tempfile
import tkinter as tk
import tkinter.ttk as ttk
import unittest
import weakref
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import misora
from core.adv_commands import CHANGE_WINDOW, TEXT_SIZE
from core.story_ast import Record, StoryDocument
from ui.adv_inspector import AdvInspector
from ui.theme_utils import THEME_PRESETS, wcag_contrast_ratio


def _write_v2(path: Path, records: list[Record]) -> Path:
    doc = StoryDocument(records)
    path.write_text(doc.to_v2_text(), encoding="utf-8")
    return path


def _shared_records() -> list[Record]:
    """Size 050 + Window Feeling cover dialogue boxes #1-#2; a second setter
    pair bounds the range before box #3."""
    return [
        Record(cmd_id=0, cmd_name="fade", args=["Chapter 1"]),
        Record(cmd_id=32, cmd_name="cmd_32", args=["Sub"]),
        Record(cmd_id=1, cmd_name="log", args=["Summary"]),
        Record(cmd_id=36, cmd_name="situation", args=["050"]),
        Record(cmd_id=85, cmd_name="cmd_85", args=["2"]),
        Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Hello there"]),
        Record(cmd_id=10, cmd_name="touch", args=[]),
        Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Second line"]),
        Record(cmd_id=10, cmd_name="touch", args=[]),
        Record(cmd_id=36, cmd_name="situation", args=["23"]),
        Record(cmd_id=85, cmd_name="cmd_85", args=["1"]),
        Record(cmd_id=6, cmd_name="print", args=["Rion", "Third"]),
        Record(cmd_id=10, cmd_name="touch", args=[]),
    ]


class TestV154AdvLiveTk(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="misora_v154_adv_live_"))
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

    def _pump(self, app: misora.MisoraApp) -> None:
        app.update_idletasks()
        app.update()

    def _open_shared_story(self, app: misora.MisoraApp) -> Path:
        path = _write_v2(self.tmp_dir / "shared.v2.txt", _shared_records())
        self.assertTrue(app.open_file(path))
        app.is_box0_active = False
        app.current_box_idx = 0
        app._update_views()
        self._pump(app)
        return path

    @staticmethod
    def _find_scope_dialog(app: misora.MisoraApp) -> tk.Toplevel | None:
        for child in app.winfo_children():
            if isinstance(child, tk.Toplevel) and child.title() == "Shared ADV command":
                return child
        return None

    @staticmethod
    def _find_button(root: tk.Widget, text: str) -> ttk.Button | None:
        for child in root.winfo_children():
            if isinstance(child, ttk.Button) and str(child.cget("text")) == text:
                return child
            found = TestV154AdvLiveTk._find_button(child, text)
            if found is not None:
                return found
        return None

    def _submit_choice_with_scope(
        self,
        app: misora.MisoraApp,
        inspector: AdvInspector,
        value: str,
        button_text: str,
        *,
        expected_states: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Set picker value, trigger <Return>, click the requested scope modal button."""
        observed: dict[str, str] = {}

        def _drive_dialog() -> None:
            dlg = self._find_scope_dialog(app)
            if dlg is None:
                app.after(15, _drive_dialog)
                return
            dlg.update_idletasks()
            for label in ("Apply to All", "This Box Only", "Cancel"):
                btn = self._find_button(dlg, label)
                if btn is not None:
                    observed[label] = str(btn.cget("state"))
            target = self._find_button(dlg, button_text)
            if target is not None:
                target.invoke()

        inspector.picker.set(value)
        self._pump(app)
        app.after(20, _drive_dialog)
        inspector._choose(type("E", (), {"widget": inspector.picker})())
        self._pump(app)
        if expected_states:
            for k, v in expected_states.items():
                self.assertEqual(observed.get(k), v, f"Unexpected button state for {k!r}: {observed}")
        return observed

    def test_01_inline_relocation_size_validation_escape_wheel_and_shared_apply(self) -> None:
        app = self._make_app()
        self._open_shared_story(app)
        inspector = app.adv_inspector
        self.assertIsNotNone(inspector.state)
        self.assertIs(inspector.master, app.speaker_view_row)
        self.assertEqual(inspector.captions[TEXT_SIZE].cget("text"), "Size:")
        self.assertEqual(inspector.captions[CHANGE_WINDOW].cget("text"), "Type:")

        # Opt-in off keeps field view-only: open() shows toast and does not create picker.
        app.adv_command_editing = False
        toasts: list[str] = []
        with patch.object(app, "show_toast", side_effect=toasts.append):
            self.assertEqual(inspector.open(TEXT_SIZE), "break")
        self._pump(app)
        self.assertIsNone(inspector.editing)
        self.assertIsNone(inspector.picker)
        self.assertTrue(toasts)
        self.assertIn("Options", inspector.fields[TEXT_SIZE]._tooltip.text)

        # Opt-in on: tooltip shows provenance + <Double-Button-1> is bound and open() activates combobox.
        app.adv_command_editing = True
        inspector.refresh(app._current_adv_state(), "help", False)
        self._pump(app)
        tip = inspector.fields[TEXT_SIZE]._tooltip.text
        self.assertIn("Effective 50", tip)
        self.assertIn("Saved 50", tip)
        self.assertIn("Double-click", tip)
        self.assertTrue(inspector.fields[TEXT_SIZE].bind("<Double-Button-1>"))

        self.assertEqual(inspector.open(TEXT_SIZE), "break")
        self._pump(app)
        self.assertEqual(inspector.editing, TEXT_SIZE)
        self.assertIsNotNone(inspector.picker)
        self.assertEqual(str(inspector.picker.cget("state")), "normal")
        self.assertEqual(inspector.picker.get(), "50")

        # Mouse wheel over picker is swallowed without closing editor.
        inspector.picker.event_generate("<MouseWheel>", delta=120)
        inspector.picker.event_generate("<MouseWheel>", delta=-120)
        self._pump(app)
        self.assertEqual(inspector.editing, TEXT_SIZE)

        # Invalid inputs show guidance toast and do not mutate records.
        for bad in ("3", "101", "abc", " 5", "050"):
            with self.subTest(bad=bad):
                bad_toasts: list[str] = []
                inspector.picker.set(bad)
                with patch.object(app, "show_toast", side_effect=bad_toasts.append):
                    inspector._choose(type("E", (), {"widget": inspector.picker})())
                self._pump(app)
                self.assertEqual(app.current_doc.records[3].args, ["050"])
                self.assertTrue(any("4 to 100" in m for m in bad_toasts), f"Expected guidance toast for {bad!r}: {bad_toasts}")

        # Cancel clears edit state without touching records and returns focus to invoking field.
        inspector._cancel()
        self._pump(app)
        self.assertIsNone(inspector.editing)
        self.assertIsNone(inspector.picker)
        self.assertIsNone(app._adv_pending)
        self.assertIsNone(app._adv_consent)
        self.assertEqual(app.current_doc.records[3].args, ["050"])

        # Re-open, enter 100, confirm "Apply to All" in shared-range modal -> commits one delta.
        self.assertEqual(inspector.open(TEXT_SIZE), "break")
        self._pump(app)
        self._submit_choice_with_scope(app, inspector, "100", "Apply to All")
        self._pump(app)
        self.assertEqual(app.current_doc.records[3].args, ["100"])
        self.assertTrue(app.is_dirty)
        self.assertIn("*", inspector.fields[TEXT_SIZE].cget("text"))
        self.assertIn("Unsaved", inspector.fields[TEXT_SIZE]._tooltip.text)

        # Undo restores exact original token "050"; Redo restores "100".
        app.on_undo()
        self._pump(app)
        self.assertEqual(app.current_doc.records[3].args, ["050"])
        app.on_redo()
        self._pump(app)
        self.assertEqual(app.current_doc.records[3].args, ["100"])

    def test_02_window_readonly_picker_and_tooltip_provenance(self) -> None:
        app = self._make_app()
        self._open_shared_story(app)
        app.adv_command_editing = True
        inspector = app.adv_inspector
        inspector.refresh(app._current_adv_state(), "help", False)
        self._pump(app)

        self.assertIn("Effective Feeling", inspector.fields[CHANGE_WINDOW]._tooltip.text)
        self.assertEqual(inspector.open(CHANGE_WINDOW), "break")
        self._pump(app)
        self.assertEqual(inspector.editing, CHANGE_WINDOW)
        self.assertEqual(str(inspector.picker.cget("state")), "readonly")
        self.assertEqual(tuple(inspector.picker.cget("values")),
                         ("Normal", "Feeling", "Emphasis"))
        self.assertEqual(inspector.picker.get(), "Feeling")

        # Shared Cancel leaves records untouched.
        self._submit_choice_with_scope(app, inspector, "Emphasis", "Cancel")
        self._pump(app)
        self.assertEqual(app.current_doc.records[4].args, ["2"])
        self.assertIsNone(inspector.editing)

        # Shared Apply to All updates window token to "3" (Emphasis).
        self.assertEqual(inspector.open(CHANGE_WINDOW), "break")
        self._pump(app)
        self._submit_choice_with_scope(app, inspector, "Emphasis", "Apply to All")
        self._pump(app)
        self.assertEqual(app.current_doc.records[4].args, ["3"])
        self.assertIn("Emphasis", inspector.fields[CHANGE_WINDOW].cget("text"))

        # Forged invalid selection fails closed without mutating record.
        self.assertEqual(inspector.open(CHANGE_WINDOW), "break")
        self._pump(app)
        inspector.picker.set("Bogus")
        inspector._choose(type("E", (), {"widget": inspector.picker})())
        self._pump(app)
        self.assertEqual(app.current_doc.records[4].args, ["3"])
        self.assertIsNone(inspector.editing)

    def test_03_hide_and_destroy_cancel_pending_callbacks(self) -> None:
        app = self._make_app()
        self._open_shared_story(app)
        app.adv_command_editing = True
        inspector = app.adv_inspector
        inspector.open(TEXT_SIZE)
        self._pump(app)
        self.assertIsNotNone(inspector.picker)

        # hide() cancels active edit and destroys inline picker.
        inspector.hide()
        self._pump(app)
        self.assertIsNone(inspector.editing)
        self.assertIsNone(inspector.picker)
        self.assertIsNone(app._adv_pending)
        self.assertIsNone(app._adv_consent)

        # A second inspector destroyed mid-edit cleans up cleanly.
        tmp = AdvInspector(app)
        state = app._current_adv_state()
        tmp.refresh(state, "help", False)
        self.assertEqual(tmp.open(TEXT_SIZE), "break")
        self.assertIsNotNone(tmp.picker)
        tmp_ref = weakref.ref(tmp)
        tmp.destroy()
        del tmp
        gc.collect()
        self.assertIsNone(tmp_ref())
        self.assertIsNone(app._adv_pending)

    def test_04_refresh_without_path_and_unsaved_marker(self) -> None:
        app = self._make_app()
        self._open_shared_story(app)
        app.adv_command_editing = True
        inspector = app.adv_inspector
        state = app._current_adv_state()

        # No current file path -> saved comparison unavailable, no crash.
        saved_path = app.current_file_path
        app.current_file_path = None
        try:
            inspector.refresh(state, "help text", False)
            self._pump(app)
            self.assertEqual(inspector.originals, {})
            self.assertTrue(inspector.state is state)
        finally:
            app.current_file_path = saved_path
        inspector.refresh(state, "help text", False)
        self._pump(app)
        self.assertTrue(inspector.originals)

        # Apply shared edit; field label and tooltip show unsaved marker.
        inspector.open(TEXT_SIZE)
        self._pump(app)
        self._submit_choice_with_scope(app, inspector, "32", "Apply to All")
        self._pump(app)
        self.assertIn("*", inspector.fields[TEXT_SIZE].cget("text"))
        self.assertIn("Unsaved", inspector.fields[TEXT_SIZE]._tooltip.text)

    def test_05_inline_controls_ordered_and_packed_before_voice_cue(self) -> None:
        app = self._make_app()
        self._open_shared_story(app)
        app.adv_command_editing = True
        inspector = app.adv_inspector
        inspector.refresh(app._current_adv_state(), "help", False)
        self._pump(app)
        # Compact Size and Type captions/fields sit side-by-side in row 0.
        self.assertLess(
            inspector.captions[TEXT_SIZE].winfo_rootx(),
            inspector.fields[TEXT_SIZE].winfo_rootx(),
        )
        self.assertLess(
            inspector.fields[TEXT_SIZE].winfo_rootx(),
            inspector.captions[CHANGE_WINDOW].winfo_rootx(),
        )
        self.assertLess(
            inspector.captions[CHANGE_WINDOW].winfo_rootx(),
            inspector.fields[CHANGE_WINDOW].winfo_rootx(),
        )
        self.assertEqual(inspector.pack_info()["side"], "left")

    def test_06_options_checkbox_default_scope_persist_failure_and_dark_contrast(self) -> None:
        app = self._make_app()
        self._open_shared_story(app)
        self.assertIs(app.adv_command_editing, False)
        self.assertEqual(app.adv_default_edit_scope, "local")

        modal = app._open_options_dialog("appearance")
        self.assertIsNotNone(modal)
        self._pump(app)
        self.assertIsNotNone(modal._adv_check)
        self.assertIsNotNone(modal._adv_var)
        self.assertIsNotNone(modal._adv_scope)
        self.assertFalse(modal._adv_var.get())
        self.assertEqual(modal._adv_scope.get(), "local")

        # Panel.TLabel / Panel.TCheckbutton keep WCAG contrast in Dark theme.
        dark = dict(THEME_PRESETS["Misora Classic (Dark)"])
        original_theme = dict(app.theme)
        try:
            app.theme = dark
            app._apply_styles()
            self._pump(app)
            st = ttk.Style(app)
            fg = st.lookup("Panel.TLabel", "foreground")
            bg = st.lookup("Panel.TLabel", "background")
            self.assertTrue(fg and bg)
            self.assertGreaterEqual(wcag_contrast_ratio(fg, bg), 4.5)
            fg2 = st.lookup("Panel.TCheckbutton", "foreground")
            bg2 = st.lookup("Panel.TCheckbutton", "background")
            self.assertTrue(fg2 and bg2)
            self.assertGreaterEqual(wcag_contrast_ratio(fg2, bg2), 4.5)
        finally:
            app.theme = original_theme
            app._apply_styles()
            self._pump(app)

        # Persistence success flips both live flags and writes preferences.
        modal._adv_var.set(True)
        modal._adv_scope.set("shared")
        modal.apply_and_save()
        self._pump(app)
        self.assertIs(app.adv_command_editing, True)
        self.assertEqual(app.adv_default_edit_scope, "shared")
        cfg_text = self.config_path.read_text(encoding="utf-8").lower()
        self.assertIn('"adv_command_editing": true', cfg_text)
        self.assertIn('"adv_default_edit_scope": "shared"', cfg_text)

        # Reopen modal; save failure rolls back both live flags.
        modal = app._open_options_dialog("appearance")
        self._pump(app)
        modal._adv_var.set(False)
        modal._adv_scope.set("local")
        with patch.object(app, "_save_user_prefs", return_value=False):
            modal.apply_and_save()
        self._pump(app)
        self.assertIs(app.adv_command_editing, True)
        self.assertEqual(app.adv_default_edit_scope, "shared")
        self.assertTrue(modal._adv_error.cget("text"))
        modal.close()

    def test_07_local_override_locked_sibling_dedicated_and_neighbor_badge_lifecycle(self) -> None:
        app = self._make_app()
        self._open_shared_story(app)
        app.adv_command_editing = True
        inspector = app.adv_inspector

        # 1. Apply Local override on box #1 (38) -> box #1 has Unsaved *, box #2 does NOT.
        inspector.open(TEXT_SIZE)
        self._pump(app)
        self._submit_choice_with_scope(app, inspector, "38", "This Box Only")
        self._pump(app)
        self.assertIn("*", inspector.fields[TEXT_SIZE].cget("text"))
        self.assertIn("Unsaved", inspector.fields[TEXT_SIZE]._tooltip.text)
        app.current_box_idx = 1
        app._update_views()
        self._pump(app)
        self.assertNotIn("*", inspector.fields[TEXT_SIZE].cget("text"))
        self.assertNotIn("Unsaved", inspector.fields[TEXT_SIZE]._tooltip.text)

        # Save clears box #1 Unsaved; Undo after Save marks box #1 again; Redo clears it.
        app.current_box_idx = 0
        app._update_views()
        self._pump(app)
        with patch.object(app, "_guard_save_story_xu003", return_value=True):
            self.assertTrue(app.on_save())
        self._pump(app)
        self.assertNotIn("*", inspector.fields[TEXT_SIZE].cget("text"))
        app.on_undo()
        self._pump(app)
        self.assertIn("*", inspector.fields[TEXT_SIZE].cget("text"))
        app.on_redo()
        self._pump(app)
        self.assertNotIn("*", inspector.fields[TEXT_SIZE].cget("text"))

        # 2. Locked sibling (#2) disables "Apply to All" while "This Box Only" stays enabled.
        app2 = self._make_app()
        self._open_shared_story(app2)
        app2.adv_command_editing = True
        app2._locked_box_uids = {app2.current_doc.boxes[1].uid}
        app2._locked_boxes = {1}
        insp2 = app2.adv_inspector
        insp2.open(TEXT_SIZE)
        self._pump(app2)
        self._submit_choice_with_scope(
            app2,
            insp2,
            "38",
            "Cancel",
            expected_states={"Apply to All": "disabled", "This Box Only": "normal", "Cancel": "normal"},
        )
        self._pump(app2)

        # 3. Clean Default story (no setters) -> applies directly without shared modal.
        default_path = _write_v2(self.tmp_dir / "default.v2.txt", [
            Record(cmd_id=6, cmd_name="print", args=["A", "one"]),
            Record(cmd_id=6, cmd_name="print", args=["B", "two"]),
        ])
        self.assertTrue(app2.open_file(default_path))
        app2.is_box0_active = False
        app2.current_box_idx = 0
        app2._update_views()
        self._pump(app2)
        insp2.open(TEXT_SIZE)
        self._pump(app2)
        insp2.picker.set("40")
        insp2._choose(type("E", (), {"widget": insp2.picker})())
        self._pump(app2)
        self.assertIsNone(self._find_scope_dialog(app2))
        self.assertIn("40", insp2.fields[TEXT_SIZE].cget("text"))

        # 4. Dedicated setter -> applies directly in-place without shared modal.
        ded_path = _write_v2(self.tmp_dir / "dedicated.v2.txt", [
            Record(cmd_id=36, cmd_name="situation", args=["50"]),
            Record(cmd_id=6, cmd_name="print", args=["A", "one"]),
            Record(cmd_id=36, cmd_name="situation", args=["23"]),
            Record(cmd_id=6, cmd_name="print", args=["B", "two"]),
        ])
        self.assertTrue(app2.open_file(ded_path))
        app2.is_box0_active = False
        app2.current_box_idx = 0
        app2._update_views()
        self._pump(app2)
        insp2.open(TEXT_SIZE)
        self._pump(app2)
        insp2.picker.set("60")
        insp2._choose(type("E", (), {"widget": insp2.picker})())
        self._pump(app2)
        self.assertIsNone(self._find_scope_dialog(app2))
        self.assertEqual(app2.current_doc.records[0].args, ["60"])

    def test_08_narrow_dual_view_125_768p_dark_light_clipping_and_contrast(self) -> None:
        for theme_name in ("Misora Classic (Dark)", "Misora Purple & White"):
            with self.subTest(theme=theme_name):
                app = self._make_app("1366x768+0+0")
                app.tk.call("tk", "scaling", 1.25)
                app.theme = dict(THEME_PRESETS[theme_name])
                app._apply_styles()
                self._open_shared_story(app)
                app.adv_command_editing = True
                inspector = app.adv_inspector
                inspector.refresh(app._current_adv_state(), "help", False)
                self._pump(app)
                app.after(50, lambda: None)
                self._pump(app)

                dpi = float(app.winfo_fpixels("1i"))
                scaling = float(app.tk.call("tk", "scaling"))
                insp_w = inspector.winfo_width()
                insp_h = inspector.winfo_height()
                self.assertGreater(insp_w, 0)
                self.assertGreater(insp_h, 0)

                # Unclipped inline controls inside AdvInspector.
                for w in (
                    inspector.captions[TEXT_SIZE],
                    inspector.fields[TEXT_SIZE],
                    inspector.captions[CHANGE_WINDOW],
                    inspector.fields[CHANGE_WINDOW],
                ):
                    if w.winfo_ismapped():
                        self.assertLessEqual(
                            w.winfo_x() + w.winfo_width(),
                            w.master.winfo_width() + 2,
                            f"Clipped {w} in {theme_name} (dpi={dpi:.1f}, scaling={scaling})",
                        )

                # Enabled text contrast >= 4.5:1 on both ttk styles and inline fields.
                st = ttk.Style(app)
                for style_name in ("Panel.TLabel", "Panel.TRadiobutton", "Panel.TCheckbutton"):
                    fg = st.lookup(style_name, "foreground")
                    bg = st.lookup(style_name, "background")
                    if fg and bg:
                        ratio = wcag_contrast_ratio(fg, bg)
                        self.assertGreaterEqual(
                            ratio, 4.5,
                            f"{theme_name} {style_name}: {fg} on {bg} = {ratio:.2f}",
                        )
                for command in (TEXT_SIZE, CHANGE_WINDOW):
                    fld = inspector.fields[command]
                    ratio = wcag_contrast_ratio(str(fld.cget("fg")), str(fld.cget("bg")))
                    self.assertGreaterEqual(
                        ratio, 4.5,
                        f"{theme_name} inline field {command}: {ratio:.2f}",
                    )
                print(
                    f"[LIVE_TK] theme={theme_name!r} dpi={dpi:.1f} scaling={scaling:.2f} "
                    f"win={app.winfo_width()}x{app.winfo_height()} inspector={insp_w}x{insp_h}"
                )
                app.destroy()
                self.app = None


if __name__ == "__main__":
    unittest.main()
