#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Live Windows 11 Tkinter tests for PA-04 Experimental Continuation Box."""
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
from core.story_ast import Record, StoryDocument
from ui.dialogs.continuation_warning import ContinuationWarningDialog
from ui.theme_utils import THEME_PRESETS, wcag_contrast_ratio


def _write_v2(path: Path, records: list[Record]) -> Path:
    doc = StoryDocument(records)
    path.write_text(doc.to_v2_text(), encoding="utf-8")
    return path


class TestPA04LiveTk(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="misora_pa04_live_"))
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

    def test_01_edit_menu_states_and_box0_transitions(self) -> None:
        app = self._make_app()
        idx_menu = app._idx_edit_insert_continuation
        idx_paste = app._idx_edit_paste_boxes
        self.assertIsNotNone(idx_menu)
        self.assertIsNotNone(idx_paste)

        # No document -> disabled
        app._sync_edit_menu_states()
        self.assertEqual(app.edit_menu.entrycget(idx_menu, "state"), "disabled")
        self.assertEqual(app.edit_menu.entrycget(idx_paste, "state"), "disabled")
        self.assertEqual(app.btn_box_insert.cget("state"), "disabled")
        self.assertFalse(app.on_insert_continuation_box())

        # Metadata-only document: continuation is disabled, but Paste may seed dialogue boxes.
        p_meta = _write_v2(self.tmp_dir / "meta_only.v2.txt", [
            Record(cmd_id=0, cmd_name="fade", args=["Only Title"]),
            Record(cmd_id=32, cmd_name="cmd_32", args=["Only Sub"]),
        ])
        app.open_file(p_meta)
        self._pump(app)
        self.assertEqual(app.edit_menu.entrycget(idx_menu, "state"), "disabled")
        self.assertEqual(app.edit_menu.entrycget(idx_paste, "state"), "normal")
        self.assertFalse(app.on_insert_continuation_box())

        # Story with Box 0 + 2 dialogue boxes
        p_story = _write_v2(self.tmp_dir / "story_menu.v2.txt", [
            Record(cmd_id=0, cmd_name="fade", args=["Chapter 1"]),
            Record(cmd_id=32, cmd_name="cmd_32", args=["Sub 1"]),
            Record(cmd_id=1, cmd_name="log", args=["Summary"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Line 1"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Line 2"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
        ])
        app.open_file(p_story)
        self._pump(app)
        self.assertEqual(app.edit_menu.entrycget(idx_menu, "state"), "normal")
        self.assertEqual(app.edit_menu.entrycget(idx_paste, "state"), "normal")
        self.assertEqual(app.btn_box_insert.cget("state"), "normal")

        # The Row 3 Insert invokes PA-04, while Edit Paste still reaches the chooser.
        box_count = len(app.current_doc.boxes)
        with patch.object(misora, "ask_continuation_box_confirmation", return_value=(False, False)):
            app.btn_box_insert.invoke()
        self.assertEqual(len(app.current_doc.boxes), box_count)
        chooser_calls = []

        def _capture_paste_chooser(**kwargs):
            chooser_calls.append(kwargs)
            return None

        with patch.object(app, "safe_clipboard_get", return_value="Pecorine: clipboard line"), patch.object(
            app, "_show_box_paste_mode_dialog", side_effect=_capture_paste_chooser,
        ):
            app.edit_menu.invoke(idx_paste)
        self.assertEqual(len(chooser_calls), 1)
        self.assertEqual(chooser_calls[0]["total_boxes"], 2)

        # Transition to Box 0 -> disabled immediately via _update_views()
        app.is_box0_active = True
        app._update_views()
        self._pump(app)
        self.assertEqual(app.edit_menu.entrycget(idx_menu, "state"), "disabled")
        self.assertEqual(app.edit_menu.entrycget(idx_paste, "state"), "normal")
        self.assertEqual(app.btn_box_insert.cget("state"), "disabled")
        self.assertFalse(app.on_insert_continuation_box())

        # Transition to Dialogue Box #1 -> enabled immediately
        app.is_box0_active = False
        app.current_box_idx = 0
        app._update_views()
        self._pump(app)
        self.assertEqual(app.edit_menu.entrycget(idx_menu, "state"), "normal")
        self.assertEqual(app.edit_menu.entrycget(idx_paste, "state"), "normal")
        self.assertEqual(app.btn_box_insert.cget("state"), "normal")

        # All Script view uses the same transition hook for Box 0 <-> a dialogue box.
        app.var_continuous_view.set(True)
        app._on_toggle_continuous_view()
        self._pump(app)
        app.is_box0_active = True
        app._update_views()
        self._pump(app)
        self.assertEqual(app.edit_menu.entrycget(idx_menu, "state"), "disabled")
        self.assertEqual(app.edit_menu.entrycget(idx_paste, "state"), "normal")
        app.is_box0_active = False
        app.current_box_idx = 1
        app._update_views()
        self._pump(app)
        self.assertEqual(app.edit_menu.entrycget(idx_menu, "state"), "normal")
        self.assertEqual(app.btn_box_insert.cget("state"), "normal")

    def test_02_warning_dialog_cancel_confirm_session_skip_hazards_and_wcag(self) -> None:
        app = self._make_app()
        p_story = _write_v2(self.tmp_dir / "story_warn.v2.txt", [
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Safe box 1"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Safe box 2"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Karyl", "Hazard box 3"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=91, cmd_name="choice", args=["Option A"]),
            Record(cmd_id=125, cmd_name="end", args=[]),
        ])
        app.open_file(p_story)
        self._pump(app)
        config_before = self.config_path.read_bytes()

        # Verify live WCAG >= 4.5 contrast + clean weakref teardown in Light & Dark themes
        for theme_name in ("Misora Purple & White", "Misora Classic (Dark)"):
            app.theme = dict(THEME_PRESETS[theme_name])
            dlg = ContinuationWarningDialog(
                app,
                source_box_idx=2,
                total_boxes=3,
                hazards=("choice (#91) — branching choice menu adjacent to this box",),
                speaker="Karyl",
                kind="print",
                auto_grab=False,
            )
            self._pump(app)
            dlg_ref = weakref.ref(dlg)
            for w in (dlg.lbl_badge, dlg.lbl_title, dlg.lbl_context, dlg.lbl_risk, dlg.lbl_hazard_title, dlg.lbl_hazard_body, dlg.chk_skip_session, dlg.btn_cancel, dlg.btn_confirm):
                ratio = wcag_contrast_ratio(str(w.cget("fg")), str(w.cget("bg")))
                self.assertGreaterEqual(ratio, 4.5, f"{theme_name} widget {w}: ratio={ratio:.2f}")
            del w
            # Cancel via Escape never sets confirmed or skip_session
            dlg.var_skip_session.set(True)
            dlg.focus_force()
            self._pump(app)
            dlg.event_generate("<Escape>")
            self._pump(app)
            self.assertFalse(dlg.confirmed)
            self.assertFalse(dlg.skip_session)
            self.assertFalse(dlg.winfo_exists())
            del dlg
            gc.collect()
            self.assertIsNone(dlg_ref())

        # Drive real synchronous modal via after(): Cancel -> zero mutation, skip flag still False
        def _cancel_modal() -> None:
            for child in app.winfo_children():
                if isinstance(child, ContinuationWarningDialog):
                    child.var_skip_session.set(True)
                    child._on_cancel()
                    return

        app.after(40, _cancel_modal)
        self.assertFalse(app.on_insert_continuation_box())
        self.assertEqual(len(app.current_doc.boxes), 3)
        self.assertFalse(app._pa04_skip_warning_session)
        self.assertEqual(self.config_path.read_bytes(), config_before)

        # Drive real synchronous modal via after(): Confirm with session-skip checked
        def _confirm_with_skip() -> None:
            for child in app.winfo_children():
                if isinstance(child, ContinuationWarningDialog):
                    child.var_skip_session.set(True)
                    child._on_confirm()
                    return

        app.after(40, _confirm_with_skip)
        self.assertTrue(app.on_insert_continuation_box())
        self.assertEqual(len(app.current_doc.boxes), 4)
        self.assertTrue(app._pa04_skip_warning_session)
        # Session-skip NEVER writes to misora_config.json
        self.assertEqual(self.config_path.read_bytes(), config_before)

        # Second hazard-free insert skips modal completely
        app.current_box_idx = 0
        with patch.object(misora, "ask_continuation_box_confirmation", side_effect=AssertionError("Modal should be skipped on hazard-free insert")):
            self.assertTrue(app.on_insert_continuation_box())
        self.assertEqual(len(app.current_doc.boxes), 5)

        # Hazard-bearing box (index 4: Karyl before choice#91 & end#125) STILL prompts even with session-skip True!
        app.current_box_idx = 4
        prompted_hazards = []

        def _capture_hazard_modal(*a, **kw):
            prompted_hazards.append(kw.get("hazards"))
            return (False, False)

        with patch.object(misora, "ask_continuation_box_confirmation", side_effect=_capture_hazard_modal):
            self.assertFalse(app.on_insert_continuation_box())
        self.assertEqual(len(prompted_hazards), 1)
        self.assertTrue(any("#91" in h for h in prompted_hazards[0]))

    def test_03_dialogue_all_script_dual_view_locked_boxes_and_flush(self) -> None:
        app = self._make_app()
        p_story = _write_v2(self.tmp_dir / "story_views.v2.txt", [
            Record(cmd_id=0, cmd_name="fade", args=["Ep Views"]),
            Record(cmd_id=12, cmd_name="touch", args=["vo_001"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Original Box 1"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=12, cmd_name="touch", args=["vo_002"]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Original Box 2"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
        ])
        app.open_file(p_story)
        self._pump(app)

        # Lock BOTH source Box 0 and downstream Box 1
        app.current_box_idx = 0
        app.on_toggle_lock_current_box()
        app.current_box_idx = 1
        app.on_toggle_lock_current_box()
        app.current_box_idx = 0
        app._update_views()
        self._pump(app)
        self.assertEqual(app._locked_boxes, {0, 1})

        # Enable Dual View in Dialogue mode
        app.btn_dual_view.invoke()
        self._pump(app)
        self.assertTrue(app._dual_view_controller.active)

        # Insert continuation box after locked source Box 0
        with patch.object(misora, "ask_continuation_box_confirmation", return_value=(True, True)):
            self.assertTrue(app.on_insert_continuation_box())
        self._pump(app)

        # Locked source unchanged & still locked at 0; new box at 1 unlocked; downstream lock shifted to 2
        self.assertEqual(len(app.current_doc.boxes), 3)
        self.assertEqual(app.current_doc.boxes[0].clean_text, "Original Box 1")
        self.assertEqual(app.current_doc.boxes[1].speaker, "Pecorine")
        self.assertEqual(app.current_doc.boxes[1].clean_text, "")
        self.assertEqual(app.current_doc.boxes[1].voice_cue, "")
        self.assertEqual(app._locked_boxes, {0, 2})

        # Dual View on new box #2 (idx 1): fail-closed, Restore disabled
        self.assertEqual(app.current_box_idx, 1)
        src_new = app._dual_view_controller.source_text.get("1.0", "end-1c")
        self.assertIn("Restore is disabled", src_new)
        self.assertEqual(str(app.btn_restore_dialogue_box.cget("state")), "disabled")

        # Navigate to shifted original Box #3 (idx 2): resolves cleanly, Restore enabled
        app.current_box_idx = 2
        app._update_views()
        self._pump(app)
        src_shifted = app._dual_view_controller.source_text.get("1.0", "end-1c")
        self.assertIn("Original Box 2", src_shifted)
        self.assertEqual(str(app.btn_restore_dialogue_box.cget("state")), "normal")

        # Switch to All Script + Dual View, insert another continuation box, verify pool cards + Undo/Redo sync
        app.var_continuous_view.set(True)
        app._on_toggle_continuous_view()
        self._pump(app)
        app.current_box_idx = 2
        app._update_views()
        self._pump(app)
        self.assertTrue(app.on_insert_continuation_box())
        self._pump(app)
        self.assertEqual(len(app.current_doc.boxes), 4)
        self.assertEqual(app.current_box_idx, 3)

        card_new = app._as_visible_cards.get(3)
        if card_new is not None:
            self.assertIn("unavailable", card_new.txt_source.get("1.0", "end-1c").lower())

        # Undo in All Script + Dual View restores 3 boxes and re-syncs pool cards cleanly
        app.on_undo()
        self._pump(app)
        self.assertEqual(len(app.current_doc.boxes), 3)
        card_shifted = app._as_visible_cards.get(2)
        if card_shifted is not None:
            self.assertIn("Original Box 2", card_shifted.txt_source.get("1.0", "end-1c"))

    def test_04_undo_redo_widget_owners_dec19_save_and_weakref_teardown(self) -> None:
        app = self._make_app()
        xuat_dir = self.tmp_dir / "Translation" / "en" / "Text"
        xuat_dir.mkdir(parents=True, exist_ok=True)
        p_story = _write_v2(self.tmp_dir / "story_undo_dec19.v2.txt", [
            Record(cmd_id=0, cmd_name="fade", args=["Ep DEC19"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "JP_LINE_1"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "JP_LINE_2"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
        ])
        app.open_file(p_story)
        self._pump(app)
        app.var_sync_xuat.set(True)
        app.xuat_search_roots = [xuat_dir]

        orig_bin = app.current_doc.to_binary()
        orig_uids = [r.uid for r in app.current_doc.records]
        app._selected_boxes = {1}

        with patch.object(misora, "ask_continuation_box_confirmation", return_value=(True, False)):
            self.assertTrue(app.on_insert_continuation_box())
        self._pump(app)

        new_uid = misora._get_box_uid(app.current_doc.boxes[1])
        inserted_bin = app.current_doc.to_binary()
        # Selection remapped from old index 1 -> shifted index 2
        self.assertEqual(app._selected_boxes, {2})
        # Zero JP-key registration for new continuation box (MAP-025 / DEC-19)
        self.assertNotIn(new_uid, app._original_jp_by_uid)
        self.assertFalse(app.sync_manager.has_jp_key(new_uid))
        # _widget_owners points strictly to the new box UID (zero bleed)
        self.assertEqual(app._widget_owners["dialogue"][1], new_uid)

        # Undo -> byte-exact original binary, UIDs, empty _modified_box_uids (zero orphans), selection remapped back
        app.on_undo()
        self._pump(app)
        self.assertEqual(app.current_doc.to_binary(), orig_bin)
        self.assertEqual([r.uid for r in app.current_doc.records], orig_uids)
        self.assertEqual(app._modified_box_uids, set())
        self.assertEqual(app._selected_boxes, {1})
        self.assertEqual(app._widget_owners["dialogue"][1], misora._get_box_uid(app.current_doc.boxes[0]))

        # Redo -> byte-exact inserted binary, modified UID restored, selection remapped to 2
        app.on_redo()
        self._pump(app)
        self.assertEqual(app.current_doc.to_binary(), inserted_bin)
        self.assertEqual(app._modified_box_uids, {new_uid})
        self.assertEqual(app._selected_boxes, {2})
        self.assertEqual(app._widget_owners["dialogue"][1], new_uid)

        # DEC-19 Save emits deduped ineligible notice for the continuation box (no JP key)
        self.assertTrue(app.on_save())
        self.assertIn("XUAT skipped 1 box(es) without JP key", app.lbl_status.cget("text"))

        # Clean weakref teardown
        app_ref = weakref.ref(app)
        app.destroy()
        self.app = None
        del app
        gc.collect()
        self.assertIsNone(app_ref())


if __name__ == "__main__":
    unittest.main()
