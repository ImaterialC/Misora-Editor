#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_stab_w2_04_t15_cross_file_clipboard_meta.py
=========================================================
Regression suite for STAB-W2-04 (T-15 / P1):
  - Clearing & defocusing hidden Box 0 metadata widgets on file switch / hide
    so stale Box 0 values from File A never overwrite File B on Copy/Commit.
  - Defensive inactive/unpacked guards in _get_active_text_widget(),
    _commit_widget_edit(), and _on_box0_metadata_edited().
  - Per-document _selected_boxes isolation across open_file() switches.
  - Honest safe_clipboard_set() bool failure reporting & on_box_copy() handling
    for {-1} Box 0-only selection.
  - Round-trip regression guard for genuine Box 0 editing.
  - Uses ONE shared real MisoraApp(restore_session=False, show_splash=False)
    root in setUpClass/tearDownClass.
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
from core.story_ast import Record, StoryDocument  # noqa: E402


class TestStabW204T15CrossFileClipboardMeta(unittest.TestCase):
    """Shared-root regression tests for STAB-W2-04 (T-15)."""

    tmp_dir: Path
    config_path: Path
    orig_config_path: Path
    patches: list
    app: misora.MisoraApp

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = Path(tempfile.mkdtemp(prefix="misora_w2_04_"))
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
            cls.app.backup_folder = str(cls.tmp_dir / "backups")
            cls.app.geometry("1280x820+40+40")
            cls.app.update_idletasks()
            cls.app.update()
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
        self.app._close_all_documents_without_prompt()
        self.app.var_continuous_view.set(False)
        self.app.var_preview_compiled.set(False)
        self.app.var_select_box_mode.set(False)
        self.app._box_clipboard = []
        self.app._box_clipboard_jp_keys = None
        self.app._box_clipboard_text = None
        self.app.update()

    @staticmethod
    def _make_v2_file(path: Path, title: str, subtitle: str, summary: str, lines: list[tuple[str, str]]) -> Path:
        recs = [
            Record(cmd_id=0, cmd_name="fade", args=[title]),
            Record(cmd_id=32, cmd_name="cmd_32", args=[subtitle]),
            Record(cmd_id=1, cmd_name="log", args=[summary]),
        ]
        for sp, tx in lines:
            recs.append(Record(cmd_id=6, cmd_name="print", args=[sp, tx]))
            recs.append(Record(cmd_id=10, cmd_name="touch", args=[]))
        path.write_text(StoryDocument(recs).to_v2_text(), encoding="utf-8")
        return path

    def test_01_file_switch_from_focused_box0_does_not_corrupt_target_metadata_on_copy(self) -> None:
        """Exact T-15 S1 repro: File A Box 0 focus -> open_file(B) -> copy must keep File B metadata intact."""
        fa = self._make_v2_file(
            self.tmp_dir / "t01_a.txt", "Title A", "Sub A", "Summary A",
            [("Yuuki", "A box 1"), ("Pecorine", "A box 2")],
        )
        fb = self._make_v2_file(
            self.tmp_dir / "t01_b.txt", "Title B", "Sub B", "Summary B",
            [("Kokkoro", "B box 1"), ("Karyl", "B box 2"), ("Karyl", "B box 3")],
        )

        self.assertTrue(self.app.open_file(fa))
        self.app.is_box0_active = True
        self.app._update_views()
        self.app.txt_box0_summary.focus_force()
        self.app.update()
        self.assertIs(self.app.focus_get(), self.app.txt_box0_summary)

        self.app.on_copy_script()
        self.assertIn("Title A", self.app.safe_clipboard_get())

        self.assertTrue(self.app.open_file(fb))
        self.app.update()
        self.assertFalse(self.app.is_box0_active)
        self.assertIsNot(self.app.focus_get(), self.app.txt_box0_summary)
        self.assertEqual(self.app.var_box0_title.get(), "")
        self.assertEqual(self.app.var_box0_subtitle.get(), "")
        self.assertEqual(self.app.txt_box0_summary.get("1.0", "end-1c"), "")

        self.app.on_copy_script()
        self.assertEqual(
            self.app.current_doc.get_metadata(),
            {"title": "Title B", "subtitle": "Sub B", "summary": "Summary B"},
        )
        self.assertFalse(self.app.is_dirty)
        clip_b = self.app.safe_clipboard_get()
        self.assertIn("Title B", clip_b)
        self.assertIn("B box 1", clip_b)
        self.assertNotIn("Title A", clip_b)

    def test_02_hidden_box0_widgets_and_stray_commits_are_strict_noops(self) -> None:
        """Hidden/unpacked Box 0 edits, _get_active_text_widget, and _commit_widget_edit must never mutate File B."""
        fb = self._make_v2_file(
            self.tmp_dir / "t02_b.txt", "Title B", "Sub B", "Summary B",
            [("Kokkoro", "B box 1")],
        )
        self.assertTrue(self.app.open_file(fb))
        self.app.is_box0_active = False
        self.app._update_views()

        self.app.var_box0_title.set("Stale A Title")
        self.app.var_box0_subtitle.set("Stale A Sub")
        self.app.txt_box0_summary.delete("1.0", "end")
        self.app.txt_box0_summary.insert("1.0", "Stale A Summary")

        self.assertIsNot(self.app._get_active_text_widget(), self.app.txt_box0_summary)
        self.assertFalse(self.app._on_box0_metadata_edited())
        self.app._commit_widget_edit(self.app.txt_box0_summary)
        self.app._commit_widget_edit(self.app.entry_box0_title)
        self.app._commit_widget_edit(self.app.entry_box0_subtitle)

        self.assertEqual(
            self.app.current_doc.get_metadata(),
            {"title": "Title B", "subtitle": "Sub B", "summary": "Summary B"},
        )
        self.assertFalse(self.app.is_dirty)

    def test_03_per_document_selected_boxes_isolation_across_open_file(self) -> None:
        """_selected_boxes must not leak from File A to File B and must restore cleanly on switch back."""
        fa = self._make_v2_file(
            self.tmp_dir / "t03_a.txt", "Title A", "Sub A", "Summary A",
            [("Yuuki", "A1"), ("Pecorine", "A2")],
        )
        fb = self._make_v2_file(
            self.tmp_dir / "t03_b.txt", "Title B", "Sub B", "Summary B",
            [("Kokkoro", "B1"), ("Karyl", "B2"), ("Karyl", "B3")],
        )

        self.assertTrue(self.app.open_file(fa))
        self.app._on_select_all_boxes()
        self.app._selected_boxes.add(-1)
        self.assertEqual(self.app._selected_boxes, {-1, 0, 1})

        self.assertTrue(self.app.open_file(fb))
        self.assertEqual(self.app._selected_boxes, set())

        self.app.on_box_copy()
        clip_b = self.app.safe_clipboard_get()
        self.assertIn("B1", clip_b)
        self.assertNotIn("A1", clip_b)

        self.assertTrue(self.app.open_file(fa))
        self.assertEqual(self.app._selected_boxes, {-1, 0, 1})

    def test_04_on_box_copy_with_only_box0_selected_updates_clipboard_honestly(self) -> None:
        """on_box_copy() with _selected_boxes == {-1} must copy Box 0 metadata instead of retaining File A."""
        fa = self._make_v2_file(
            self.tmp_dir / "t04_a.txt", "Title A", "Sub A", "Summary A",
            [("Yuuki", "A1")],
        )
        fb = self._make_v2_file(
            self.tmp_dir / "t04_b.txt", "Title B", "Sub B", "Summary B",
            [("Kokkoro", "B1")],
        )

        self.assertTrue(self.app.open_file(fa))
        self.app.on_copy_script()
        self.assertIn("Title A", self.app.safe_clipboard_get())

        self.assertTrue(self.app.open_file(fb))
        self.app._selected_boxes = {-1}
        self.app.on_box_copy()

        clip_now = self.app.safe_clipboard_get()
        self.assertIn("Title B", clip_now)
        self.assertIn("Summary B", clip_now)
        self.assertNotIn("Title A", clip_now)
        self.assertEqual(self.app._box_clipboard, [])

    def test_05_safe_clipboard_set_returns_bool_and_reports_failure_honestly(self) -> None:
        """safe_clipboard_set() returns True on success, False on TclError; callers do not report false success."""
        fb = self._make_v2_file(
            self.tmp_dir / "t05_b.txt", "Title B", "Sub B", "Summary B",
            [("Kokkoro", "B1")],
        )
        self.assertTrue(self.app.open_file(fb))
        self.assertTrue(self.app.safe_clipboard_set("OK_CLIP"))
        self.assertEqual(self.app.safe_clipboard_get(), "OK_CLIP")

        with patch.object(self.app, "clipboard_clear", side_effect=tk.TclError("clipboard locked")), \
             patch("misora.time.sleep", return_value=None), \
             patch.object(self.app, "show_toast") as mock_toast:
            self.assertFalse(self.app.safe_clipboard_set("SHOULD_FAIL"))
            self.app.on_copy_script()
            self.assertTrue(any(c.kwargs.get("is_error") for c in mock_toast.call_args_list))
            self.assertFalse(any("Copied" in str(c.args[0]) for c in mock_toast.call_args_list))

            mock_toast.reset_mock()
            self.app._box_clipboard = ["SENTINEL"]
            self.app.on_box_copy()
            self.assertTrue(any(c.kwargs.get("is_error") for c in mock_toast.call_args_list))
            self.assertEqual(self.app._box_clipboard, ["SENTINEL"])

        self.assertEqual(self.app.safe_clipboard_get(), "OK_CLIP")

    def test_06_genuine_box0_editing_when_active_still_commits_and_marks_dirty(self) -> None:
        """Regression guard: legitimate Box 0 editing while active still updates model and dirty state."""
        fb = self._make_v2_file(
            self.tmp_dir / "t06_b.txt", "Title B", "Sub B", "Summary B",
            [("Kokkoro", "B1")],
        )
        self.assertTrue(self.app.open_file(fb))
        self.app.on_prev_box()
        self.assertTrue(self.app.is_box0_active)
        self.assertTrue(self.app._is_widget_packed(self.app.panel_box0_metadata))

        self.app.var_box0_title.set("Edited Title B")
        self.app.var_box0_subtitle.set("Edited Sub B")
        self.app.txt_box0_summary.delete("1.0", "end")
        self.app.txt_box0_summary.insert("1.0", "Edited Summary B")
        self.assertTrue(self.app._on_box0_metadata_edited())

        self.assertEqual(
            self.app.current_doc.get_metadata(),
            {"title": "Edited Title B", "subtitle": "Edited Sub B", "summary": "Edited Summary B"},
        )
        self.assertTrue(self.app.is_dirty)

    def test_07_safe_clipboard_set_none_mock_backward_compatible(self) -> None:
        """Callers checking `is False` preserve compatibility with mocks returning None (e.g. STAB-W1-09)."""
        fb = self._make_v2_file(
            self.tmp_dir / "t07_b.txt", "Title B", "Sub B", "Summary B",
            [("Kokkoro", "B1")],
        )
        self.assertTrue(self.app.open_file(fb))
        captured = {}
        with patch.object(self.app, "safe_clipboard_set", side_effect=lambda t: captured.setdefault("txt", t) and None):
            self.app.on_box_copy()
        self.assertIn("B1", captured.get("txt", ""))
        self.assertEqual(len(self.app._box_clipboard), 1)

    def test_08_on_box_copy_on_active_box0_with_empty_selection_copies_only_box0(self) -> None:
        """M-4: on_box_copy() on active Box 0 with empty selection must copy Box 0 metadata ONLY, never Box 1."""
        fb = self._make_v2_file(
            self.tmp_dir / "t08_b.txt", "Title B", "Sub B", "Summary B",
            [("Kokkoro", "B1"), ("Karyl", "B2")],
        )
        self.assertTrue(self.app.open_file(fb))
        self.app.on_prev_box()
        self.assertTrue(self.app.is_box0_active)
        self.assertEqual(self.app.current_box_idx, 0)

        self.app._on_select_all_boxes()
        self.app._on_deselect_all_boxes()
        self.assertEqual(self.app._selected_boxes, set())

        self.app.on_box_copy()
        clip_now = self.app.safe_clipboard_get()
        self.assertIn("Title B", clip_now)
        self.assertIn("Sub B", clip_now)
        self.assertIn("Summary B", clip_now)
        self.assertNotIn("Kokkoro", clip_now)
        self.assertNotIn("B1", clip_now)
        self.assertNotIn("Karyl", clip_now)
        self.assertNotIn("B2", clip_now)
        self.assertEqual(self.app._box_clipboard, [])
        self.assertIsNone(self.app._box_clipboard_jp_keys)

    def test_09_on_box_copy_with_explicit_dialogue_selection_while_on_box0_excludes_unchecked_box0(self) -> None:
        """Explicit dialogue selection without -1 while standing on Box 0 must copy only selected boxes (no Box 0 bleed)."""
        fb = self._make_v2_file(
            self.tmp_dir / "t09_b.txt", "Title B", "Sub B", "Summary B",
            [("Kokkoro", "B1"), ("Karyl", "B2")],
        )
        self.assertTrue(self.app.open_file(fb))
        self.app.on_prev_box()
        self.assertTrue(self.app.is_box0_active)

        self.app._selected_boxes = {1}
        self.app.on_box_copy()
        clip_now = self.app.safe_clipboard_get()
        self.assertIn("Karyl", clip_now)
        self.assertIn("B2", clip_now)
        self.assertNotIn("Title B", clip_now)
        self.assertNotIn("Sub B", clip_now)
        self.assertNotIn("Summary B", clip_now)
        self.assertNotIn("Kokkoro", clip_now)
        self.assertNotIn("B1", clip_now)
        self.assertEqual(len(self.app._box_clipboard), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
