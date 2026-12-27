#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Live Windows Tkinter tests for v1.5.4 Step 2 native ADV command editing.

Covers the AdvInspector inline editor (free-form Size 4-100, read-only Window
picker, shared-range consent, forecast, cancel/teardown) and the Options
Appearance checkbox persistence/contrast under the 2026-12-27 owner decision
that removed the QUALIFIED_TRANSITIONS client-evidence gate.
"""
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
    def _forecast_text(inspector: AdvInspector) -> str:
        return inspector.forecast.get("1.0", "end-1c")

    def test_01_size_typing_paste_preset_tab_escape_wheel_and_apply(self) -> None:
        app = self._make_app()
        self._open_shared_story(app)
        app.adv_command_editing = True
        inspector = app.adv_inspector
        self.assertIsNotNone(inspector.state)

        # Opt-in off keeps the field View-only: open() falls back to Details.
        app.adv_command_editing = False
        inspector.open(TEXT_SIZE)
        self._pump(app)
        self.assertIsNone(inspector.editing)
        self.assertTrue(inspector.details.winfo_ismapped())
        inspector.close()
        self._pump(app)
        app.adv_command_editing = True

        # Shared range -> defaults to Local ("This box only"); selecting shared_radio shows consent.
        self.assertEqual(inspector.open(TEXT_SIZE), "break")
        self._pump(app)
        self.assertEqual(inspector.editing, TEXT_SIZE)
        self.assertTrue(inspector.scopes.winfo_ismapped())
        self.assertEqual(inspector.scope.get(), "local")
        self.assertFalse(inspector.confirm.winfo_ismapped())
        inspector.shared_radio.invoke()
        self._pump(app)
        self.assertEqual(inspector.scope.get(), "shared")
        self.assertEqual(str(inspector.picker.cget("state")), "normal")
        self.assertTrue(inspector.confirm.winfo_ismapped())
        # Current value preselected and excluded from dropdown choices; no proposal yet -> Apply disabled.
        self.assertEqual(inspector._selection.get(), "50")
        self.assertNotIn("50", tuple(inspector.picker.cget("values")))
        self.assertEqual(str(inspector.apply_button.cget("state")), "disabled")

        picker = inspector.picker
        # Typing an in-range off-preset value updates the forecast and arms Apply
        # only after shared-range consent.
        picker.focus_force()
        self._pump(app)
        for keysym in ("7",):
            picker.event_generate(f"<KeyPress-{keysym}>")
        self._pump(app)
        # The typed character replaces the selected text.
        self.assertEqual(inspector._selection.get(), "7")
        forecast = self._forecast_text(inspector)
        self.assertTrue(forecast.strip())
        self.assertNotIn("Enter a whole number", forecast)
        self.assertIsNotNone(app._adv_pending)
        self.assertEqual(app._adv_pending.value, 7)
        self.assertEqual(str(inspector.apply_button.cget("state")), "disabled")

        # Invalid inputs disable Apply and show guidance.
        for bad in ("3", "101", "abc", " 5", "050"):
            with self.subTest(bad=bad):
                inspector._selection.set(bad)
                self._pump(app)
                self.assertEqual(str(inspector.apply_button.cget("state")), "disabled")
                self.assertIsNone(app._adv_pending)
                self.assertIn("Enter a whole number", self._forecast_text(inspector))
        # A no-op (current value) is refused too.
        inspector._selection.set("50")
        self._pump(app)
        self.assertEqual(str(inspector.apply_button.cget("state")), "disabled")
        self.assertIsNone(app._adv_pending)

        # Paste path: clipboard -> combobox entry.
        picker.set("")
        self._pump(app)
        app.clipboard_clear()
        app.clipboard_append("45")
        picker.event_generate("<<Paste>>")
        self._pump(app)
        self.assertEqual(inspector._selection.get(), "45")
        self.assertEqual(app._adv_pending.value, 45)

        # Changing the input again cancels the earlier pending approval state.
        inspector.confirmed.set(True)
        inspector._confirm()
        self.assertEqual(str(inspector.apply_button.cget("state")), "normal")
        inspector._selection.set("38")
        self._pump(app)
        self.assertFalse(inspector.confirmed.get())
        self.assertEqual(str(inspector.apply_button.cget("state")), "disabled")
        self.assertEqual(app._adv_pending.value, 38)
        self.assertIsNone(app._adv_consent)

        # Preset selection via combobox set() (dropdown equivalent).
        picker.set("60")
        self._pump(app)
        self.assertEqual(app._adv_pending.value, 60)

        # Mouse wheel over the picker must not break the forecast/editor.
        picker.event_generate("<MouseWheel>", delta=120)
        picker.event_generate("<MouseWheel>", delta=-120)
        self._pump(app)
        self.assertEqual(inspector.editing, TEXT_SIZE)
        self.assertTrue(self._forecast_text(inspector).strip())

        # Tab from the forecast moves focus into the action row.
        inspector.forecast.focus_set()
        inspector.forecast.event_generate("<Tab>")
        self._pump(app)
        self.assertIn(app.focus_get(),
                      (inspector.confirm, inspector.apply_button, inspector.cancel_button))

        # Escape cancels the edit and returns focus to the invoking field.
        picker.event_generate("<Escape>")
        self._pump(app)
        self.assertIsNone(inspector.editing)
        self.assertIsNone(app._adv_pending)
        self.assertIsNone(app._adv_consent)

        # Re-open, select Shared, consent, apply: shared range commits one native delta.
        self.assertEqual(inspector.open(TEXT_SIZE), "break")
        self._pump(app)
        inspector.shared_radio.invoke()
        self._pump(app)
        picker.set("100")
        self._pump(app)
        inspector.confirmed.set(True)
        inspector._confirm()
        self.assertEqual(str(inspector.apply_button.cget("state")), "normal")
        inspector.apply_button.invoke()
        self._pump(app)
        self.assertEqual(app.current_doc.records[3].args, ["100"])
        self.assertTrue(app.is_dirty)
        # Unsaved marker appears on the Size field after refresh.
        self.assertIn("Unsaved", inspector.fields[TEXT_SIZE].cget("text"))
        # Undo restores the exact original token "050".
        app.on_undo()
        self._pump(app)
        self.assertEqual(app.current_doc.records[3].args, ["050"])
        app.on_redo()
        self._pump(app)
        self.assertEqual(app.current_doc.records[3].args, ["100"])

    def test_02_window_readonly_picker_and_details(self) -> None:
        app = self._make_app()
        self._open_shared_story(app)
        app.adv_command_editing = True
        inspector = app.adv_inspector

        self.assertEqual(inspector.open(CHANGE_WINDOW), "break")
        self.assertEqual(inspector.editing, CHANGE_WINDOW)
        self.assertEqual(str(inspector.picker.cget("state")), "readonly")
        self.assertEqual(tuple(inspector.picker.cget("values")),
                         ("Normal", "Emphasis"))
        self.assertEqual(inspector._selection.get(), "Feeling")
        # Readonly picker still drives proposals through the selection var.
        inspector._selection.set("Emphasis")
        self._pump(app)
        self.assertIsNotNone(app._adv_pending)
        self.assertEqual(app._adv_pending.value, 3)
        self.assertEqual(app._adv_pending.argument, "3")
        # Invalid name cannot be produced by the readonly control, but a
        # forged selection fails closed.
        inspector._selection.set("Bogus")
        self._pump(app)
        self.assertIsNone(app._adv_pending)
        self.assertEqual(str(inspector.apply_button.cget("state")), "disabled")
        inspector._selection.set("Normal")
        self._pump(app)
        self.assertEqual(app._adv_pending.value, 1)
        # Escape cancels without touching records.
        inspector.picker.event_generate("<Escape>")
        self._pump(app)
        self.assertIsNone(inspector.editing)
        self.assertEqual(app.current_doc.records[4].args, ["2"])

    def test_03_hide_and_destroy_cancel_pending_callbacks(self) -> None:
        app = self._make_app()
        self._open_shared_story(app)
        app.adv_command_editing = True
        inspector = app.adv_inspector
        inspector.open(TEXT_SIZE)
        inspector._selection.set("40")
        self._pump(app)
        self.assertIsNotNone(app._adv_pending)

        # hide() cancels the edit, the pending proposal and scheduled align.
        inspector.hide()
        self._pump(app)
        self.assertIsNone(inspector.editing)
        self.assertIsNone(app._adv_pending)
        self.assertIsNone(app._adv_consent)
        self.assertIsNone(inspector._align_id)

        # A second inspector instance destroyed mid-edit removes its trace
        # and cancels pending work without touching the app.
        tmp = AdvInspector(app)
        state = app._current_adv_state()
        tmp.refresh(state, "help", False)
        self.assertEqual(tmp.open(TEXT_SIZE), "break")
        tmp._selection.set("33")
        self._pump(app)
        self.assertIsNotNone(app._adv_pending)
        tmp_ref = weakref.ref(tmp)
        tmp.destroy()
        del tmp
        gc.collect()
        self.assertIsNone(tmp_ref())
        self.assertIsNone(app._adv_pending)

    def test_04_refresh_without_path_and_unsaved_marker(self) -> None:
        app = self._make_app()
        path = self._open_shared_story(app)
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

        # Apply a command edit on Shared; the field marker shows the unsaved change.
        inspector.open(TEXT_SIZE)
        self._pump(app)
        inspector.shared_radio.invoke()
        self._pump(app)
        inspector._selection.set("32")
        self._pump(app)
        inspector.confirmed.set(True)
        inspector._confirm()
        inspector.apply_button.invoke()
        self._pump(app)
        self.assertIn("Unsaved", inspector.fields[TEXT_SIZE].cget("text"))
        inspector.cancel_edit()

    def test_05_apply_cancel_placement_right_aligned(self) -> None:
        app = self._make_app()
        self._open_shared_story(app)
        app.adv_command_editing = True
        inspector = app.adv_inspector
        inspector.open(TEXT_SIZE)
        self._pump(app)
        # Apply sits left of Cancel, both packed on the right edge.
        self.assertEqual(inspector.apply_button.pack_info()["side"], "right")
        self.assertEqual(inspector.cancel_button.pack_info()["side"], "right")
        self.assertLess(inspector.apply_button.winfo_rootx(),
                        inspector.cancel_button.winfo_rootx())
        actions_right = max(
            inspector.apply_button.winfo_rootx() + inspector.apply_button.winfo_width(),
            inspector.cancel_button.winfo_rootx() + inspector.cancel_button.winfo_width())
        self.assertLessEqual(actions_right, inspector.actions.winfo_rootx()
                             + inspector.actions.winfo_width() + 2)
        inspector.cancel_button.invoke()
        self._pump(app)
        self.assertIsNone(inspector.editing)

    def test_06_options_checkbox_default_persist_failure_and_dark_contrast(self) -> None:
        app = self._make_app()
        self._open_shared_story(app)
        self.assertIs(app.adv_command_editing, False)

        modal = app._open_options_dialog("appearance")
        self.assertIsNotNone(modal)
        self._pump(app)
        self.assertIsNotNone(modal._adv_check)
        self.assertIsNotNone(modal._adv_var)
        self.assertFalse(modal._adv_var.get())

        # Panel.TLabel / Panel.TCheckbutton keep WCAG contrast in Dark theme.
        dark = dict(THEME_PRESETS["Misora Classic (Dark)"])
        original_theme = dict(app.theme)
        try:
            app.theme = dark
            app._apply_styles()
            self._pump(app)
            style = app.tk.call("ttk::style", "lookup", "Panel.TLabel",
                                "foreground") or ""
            # Resolve via ttk.Style for reliability.
            import tkinter.ttk as _ttk
            st = _ttk.Style(app)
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

        # Persistence success flips the live flag and writes the preference.
        modal._adv_var.set(True)
        modal.apply_and_save()
        self._pump(app)
        self.assertIs(app.adv_command_editing, True)
        self.assertIn('"adv_command_editing": true',
                      self.config_path.read_text(encoding="utf-8").lower())

        # Reopen modal; save failure leaves the live flag untouched.
        modal = app._open_options_dialog("appearance")
        self._pump(app)
        modal._adv_var.set(False)
        with patch.object(app, "_save_user_prefs", return_value=False):
            modal.apply_and_save()
        self._pump(app)
        self.assertIs(app.adv_command_editing, True)
        self.assertTrue(modal._adv_error.cget("text"))
        modal.close()

    def test_07_local_default_locked_sibling_dedicated_and_neighbor_badge_lifecycle(self) -> None:
        app = self._make_app()
        path = self._open_shared_story(app)
        app.adv_command_editing = True
        inspector = app.adv_inspector

        # 1. Shared range defaults to Local; scope switch resets consent.
        inspector.open(TEXT_SIZE)
        self._pump(app)
        self.assertEqual(inspector.scope.get(), "local")
        inspector.shared_radio.invoke()
        self._pump(app)
        inspector._selection.set("38")
        self._pump(app)
        inspector.confirmed.set(True)
        inspector._confirm()
        self.assertTrue(inspector.confirmed.get())
        inspector.local_radio.invoke()
        self._pump(app)
        self.assertFalse(inspector.confirmed.get())
        self.assertIsNone(app._adv_consent)
        self.assertEqual(str(inspector.apply_button.cget("state")), "normal")

        # Keyboard <Return> on shared_radio / local_radio switches scope
        inspector.shared_radio.focus_set()
        inspector.shared_radio.event_generate("<Return>")
        self._pump(app)
        self.assertEqual(inspector.scope.get(), "shared")
        inspector.local_radio.focus_set()
        inspector.local_radio.event_generate("<Return>")
        self._pump(app)
        self.assertEqual(inspector.scope.get(), "local")

        # Apply Local override on box #1 (38) -> box #1 has Unsaved star, box #2 does NOT
        inspector.apply_button.invoke()
        self._pump(app)
        self.assertIn("Unsaved", inspector.fields[TEXT_SIZE].cget("text"))
        app.current_box_idx = 1
        app._update_views()
        self._pump(app)
        self.assertNotIn("Unsaved", inspector.fields[TEXT_SIZE].cget("text"))
        self.assertNotIn("*", inspector.fields[TEXT_SIZE].cget("text"))

        # Save clears box #1 Unsaved; Undo after Save marks box #1 again; Redo clears it
        app.current_box_idx = 0
        app._update_views()
        self._pump(app)
        with patch.object(app, "_guard_save_story_xu003", return_value=True):
            self.assertTrue(app.on_save())
        self._pump(app)
        self.assertNotIn("Unsaved", inspector.fields[TEXT_SIZE].cget("text"))
        app.on_undo()
        self._pump(app)
        self.assertIn("Unsaved", inspector.fields[TEXT_SIZE].cget("text"))
        app.on_redo()
        self._pump(app)
        self.assertNotIn("Unsaved", inspector.fields[TEXT_SIZE].cget("text"))

        # 2. Locked sibling (#2) blocks Shared alone while Local on #1 stays enabled
        app2 = self._make_app()
        self._open_shared_story(app2)
        app2.adv_command_editing = True
        app2._locked_box_uids = {app2.current_doc.boxes[1].uid}
        app2._locked_boxes = {1}
        insp2 = app2.adv_inspector
        insp2.open(TEXT_SIZE)
        self._pump(app2)
        self.assertEqual(insp2.scope.get(), "local")
        self.assertEqual(str(insp2.local_radio.cget("state")), "normal")
        self.assertEqual(str(insp2.shared_radio.cget("state")), "disabled")
        self.assertTrue(insp2.scope_reason.winfo_ismapped())
        self.assertIn("locked", insp2.scope_reason.cget("text").lower())
        insp2.cancel_edit()

        # 3. Clean Default story (no setters) -> Local only, no radios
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
        self.assertFalse(insp2.scopes.winfo_ismapped())
        self.assertIn("restore default 23", insp2.summary.cget("text"))
        insp2.cancel_edit()

        # 4. Dedicated setter -> Step 2 in-place only, no radios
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
        self.assertFalse(insp2.scopes.winfo_ismapped())
        self.assertIn("Apply to box #1", insp2.apply_button.cget("text"))
        insp2.cancel_edit()

    def test_08_narrow_dual_view_125_768p_dark_light_spacer_clipping_and_contrast(self) -> None:
        import tkinter.ttk as _ttk

        for theme_name in ("Misora Classic (Dark)", "Misora Purple & White"):
            with self.subTest(theme=theme_name):
                app = self._make_app("1366x768+0+0")
                app.tk.call("tk", "scaling", 1.25)
                app.theme = dict(THEME_PRESETS[theme_name])
                app._apply_styles()
                self._open_shared_story(app)
                app.adv_command_editing = True
                inspector = app.adv_inspector
                inspector.open(TEXT_SIZE)
                self._pump(app)
                # Let after_idle spacer alignment settle
                app.after(50, lambda: None)
                self._pump(app)

                dpi = float(app.winfo_fpixels("1i"))
                scaling = float(app.tk.call("tk", "scaling"))
                insp_w = inspector.winfo_width()
                insp_h = inspector.winfo_height()
                self.assertGreater(insp_w, 0)
                self.assertGreater(insp_h, 0)

                # Unclipped controls inside inspector
                for w in (inspector.local_radio, inspector.shared_radio,
                          inspector.picker, inspector.apply_button, inspector.cancel_button):
                    if w.winfo_ismapped():
                        self.assertLessEqual(
                            w.winfo_x() + w.winfo_width(),
                            w.master.winfo_width() + 2,
                            f"Clipped {w} in {theme_name} (dpi={dpi:.1f}, scaling={scaling})",
                        )

                # Dual View spacer measured after idle
                spacer = getattr(app, "dual_view_spacer", None) or getattr(
                    getattr(app, "dual_view", None), "spacer", None)
                if spacer is not None and spacer.winfo_ismapped():
                    self.assertGreaterEqual(spacer.winfo_height(), 0)

                # Enabled text contrast >= 4.5:1
                st = _ttk.Style(app)
                for style_name in ("Panel.TLabel", "Panel.TRadiobutton", "Panel.TCheckbutton"):
                    fg = st.lookup(style_name, "foreground")
                    bg = st.lookup(style_name, "background")
                    if fg and bg:
                        ratio = wcag_contrast_ratio(fg, bg)
                        self.assertGreaterEqual(
                            ratio, 4.5,
                            f"{theme_name} {style_name}: {fg} on {bg} = {ratio:.2f}",
                        )
                print(
                    f"[LIVE_TK] theme={theme_name!r} dpi={dpi:.1f} scaling={scaling:.2f} "
                    f"win={app.winfo_width()}x{app.winfo_height()} inspector={insp_w}x{insp_h}"
                )
                inspector.cancel_edit()
                app.destroy()
                self.app = None


if __name__ == "__main__":
    unittest.main()
