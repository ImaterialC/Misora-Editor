#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_stab_w1_02_singlefile_replace_undo.py
===================================================
STAB-W1-02 regression suite covering STAB-EXTRA-01 (single-file Replace All
hardening) and two micro-polish fixes from STAB-W1-01:
  1. Mid-loop inject_box() error closes batch and syncs partial UI.
  2. Journal record() error rolls back multi-segment box and closes batch.
  3. Multi-segment Replace -> Undo -> Redo with \\n, \\\\n, \\r\\n, and {0} preservation.
  4. Cross-segment skip, locked box, combined feedback, and no-op guard (1-seg & 2-seg).
  5. _snapshot_and_remap_doc_metadata catches expected_doc mismatch on dirty unlocked diff-count.
  6. Failed _reload_diverged_entry_from_disk preserves existing caches and disposes leaked env.
  7. Plain-text single-file Replace All parity.

Windows GDI Budget: 1 shared MisoraApp root (setUpClass/tearDownClass).
"""

import gc
import shutil
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Optional
from unittest.mock import MagicMock, patch

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

import misora  # noqa: E402
from core.story_ast import Record, StoryDocument, game_to_xuat  # noqa: E402


def _get_box_uid(box):
    """Mirror misora._get_box_uid for test assertions."""
    if box and hasattr(box, "segs") and box.segs and hasattr(box.segs[0], "record"):
        return box.segs[0].record.uid
    return None


def _make_doc(*texts, speaker="Hero", kind="print"):
    """Build a StoryDocument from text strings, one box per text."""
    records = []
    for i, tx in enumerate(texts):
        if kind == "print":
            records.append(Record(cmd_id=6, cmd_name="print", args=[speaker, tx]))
        else:
            records.append(Record(cmd_id=35, cmd_name="tag", args=[tx]))
        if i < len(texts) - 1:
            records.append(Record(cmd_id=10, cmd_name="touch", args=[]))
    return StoryDocument(records)


def _make_multiseg_doc(seg0_text: str, seg1_text: str, speaker: str = "Hero"):
    """Build a 1-box, 2-segment StoryDocument."""
    return StoryDocument([
        Record(cmd_id=6, cmd_name="print", args=[speaker, seg0_text]),
        Record(cmd_id=6, cmd_name="print", args=[speaker, seg1_text]),
    ])


class TestStabW102SinglefileReplaceUndo(unittest.TestCase):
    """STAB-W1-02 regression suite: single-file Replace All + micro-polish."""

    app: Optional[misora.MisoraApp] = None
    _orig_config_path = None
    _tmp_dir: Optional[Path] = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp_dir = Path(tempfile.mkdtemp(prefix="misora_stab_w1_02_"))
        cls._orig_config_path = misora.CONFIG_PATH
        tmp_config = cls._tmp_dir / "misora_config.json"
        tmp_config.write_text("{}", encoding="utf-8")
        misora.CONFIG_PATH = tmp_config
        try:
            cls.app = misora.MisoraApp(restore_session=False, show_splash=False)
            cls.app.withdraw()
            cls.app.backup_folder = str(cls._tmp_dir / "backups")
        except Exception:
            if cls.app is not None:
                try:
                    cls.app.destroy()
                except Exception:
                    pass
                cls.app = None
            raise

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            app_ref = cls.app
            cls.app = None
            if app_ref is not None:
                try:
                    app_ref.destroy()
                except Exception:
                    pass
            if getattr(tk, "_default_root", None) is app_ref:
                tk._default_root = None
        finally:
            misora.CONFIG_PATH = cls._orig_config_path
            if cls._tmp_dir is not None and cls._tmp_dir.exists():
                shutil.rmtree(cls._tmp_dir, ignore_errors=True)
            gc.collect()

    @staticmethod
    def _reset_app_state(app: misora.MisoraApp) -> None:
        app.current_doc = None
        app.current_file_path = None
        app.open_documents.clear()
        app.is_dirty = False
        app.is_bundle_file = False
        app.current_box_idx = 0
        app.is_box0_active = False
        app.current_unity_env = None
        app.current_text_obj = None
        app._plain_text_content = ""
        app._qe_session = None
        app._locked_boxes.clear()
        app._locked_box_uids.clear()
        app._modified_boxes.clear()
        app._modified_box_uids.clear()
        app._original_jp_by_uid.clear()
        app._original_box_texts.clear()
        app._selected_boxes.clear()
        app._original_metadata_by_path.clear()
        app._saved_state_checkpoints.clear()
        app.undo_journal.clear()
        app.sync_manager.clear_jp_keys()
        app.var_case.set(False)
        app.var_regex.set(False)
        app.var_ignore_ws.set(False)
        app.var_preview_compiled.set(False)
        app.var_continuous_view.set(False)
        app.scope_var.set("current")
        app.search_var.set("")
        app.replace_var.set("")
        if getattr(app, "speaker_var", None) is not None:
            app.speaker_var.set("")
        if getattr(app, "txt_dialogue", None) is not None and app.txt_dialogue.winfo_exists():
            app.txt_dialogue.config(state="normal")
            app.txt_dialogue.delete("1.0", tk.END)
        if hasattr(app, "_dismiss_toast"):
            app._dismiss_toast()

    def setUp(self) -> None:
        app = self.__class__.app
        assert app is not None, "MisoraApp not initialized"
        self._reset_app_state(app)
        self.assertEqual(app.undo_journal._batch_depth, 0)
        self.assertIsNone(app.undo_journal._batch)

    def tearDown(self) -> None:
        app = self.__class__.app
        if app is not None:
            try:
                self.assertEqual(app.undo_journal._batch_depth, 0)
                self.assertIsNone(app.undo_journal._batch)
            finally:
                self._reset_app_state(app)

    # ------------------------------------------------------------------
    # Test 01: Mid-loop inject_box() error
    # ------------------------------------------------------------------
    def test_01_mid_loop_inject_box_error_closes_batch_and_syncs_partial_ui(self) -> None:
        """Box 0 succeeds, Box 1 raises inside inject_box() -> error surfaced, batch closed, partial undo."""
        app = self.__class__.app
        doc = _make_doc("Target alpha", "Target beta", "No match")
        fp = Path("C:/fake/story.unity3d").resolve()
        app.current_doc = doc
        app.current_file_path = fp
        app.undo_journal.set_active_file(fp)
        app.search_var.set("Target")
        app.replace_var.set("Fixed")

        call_count = [0]
        orig_inject = doc.inject_box

        def inject_side_effect(idx, *a, **kw):
            call_count[0] += 1
            if call_count[0] == 2:
                raise RuntimeError("Simulated inject failure")
            return orig_inject(idx, *a, **kw)

        with patch.object(doc, "inject_box", side_effect=inject_side_effect), \
             patch("misora.messagebox.showerror") as mock_err, \
             patch("misora.messagebox.showinfo"):
            app.on_replace_all()

        self.assertEqual(app.undo_journal._batch_depth, 0)
        self.assertIsNone(app.undo_journal._batch)
        mock_err.assert_called_once()
        self.assertIn("Replace All", mock_err.call_args[0][0])
        self.assertEqual(doc.boxes[0].clean_text, "Fixed alpha")
        self.assertEqual(doc.boxes[1].clean_text, "Target beta")
        self.assertTrue(app.undo_journal.can_undo(fp))
        with app.undo_journal._lock:
            state = app.undo_journal._get_state(fp)
            self.assertEqual(len(state.undo_stack), 1)
            self.assertEqual(len(state.undo_stack[0].deltas), 1)
            self.assertEqual(state.undo_stack[0].deltas[0].box_index, 0)
        self.assertTrue(app.is_dirty)

    # ------------------------------------------------------------------
    # Test 02: Journal record() error rolls back multi-segment box
    # ------------------------------------------------------------------
    def test_02_journal_record_error_rolls_back_box_and_closes_batch(self) -> None:
        """record() raises on 2-segment Box 1 -> Box 1 rolled back losslessly, error surfaced, batch closed."""
        app = self.__class__.app
        doc = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Hero", "Target line 0"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Hero", "Target seg0 "]),
            Record(cmd_id=6, cmd_name="print", args=["Hero", "Target seg1"]),
        ])
        fp = Path("C:/fake/story2.unity3d").resolve()
        app.current_doc = doc
        app.current_file_path = fp
        app.undo_journal.set_active_file(fp)
        app.search_var.set("Target")
        app.replace_var.set("Updated")

        orig_b1_text = doc.boxes[1].clean_text
        orig_b1_segs = [s.text for s in doc.boxes[1].segs]
        orig_b1_kind = doc.boxes[1].kind
        self.assertEqual(len(orig_b1_segs), 2)

        record_call_count = [0]
        orig_record = app.undo_journal.record

        def record_side_effect(delta, **kw):
            record_call_count[0] += 1
            if record_call_count[0] == 2:
                raise RuntimeError("Simulated journal failure")
            return orig_record(delta, **kw)

        with patch.object(app.undo_journal, "record", side_effect=record_side_effect), \
             patch("misora.messagebox.showerror") as mock_err, \
             patch("misora.messagebox.showinfo"):
            app.on_replace_all()

        self.assertEqual(app.undo_journal._batch_depth, 0)
        self.assertIsNone(app.undo_journal._batch)
        mock_err.assert_called_once()
        rolled_back_box = doc.boxes[1]
        self.assertEqual(rolled_back_box.clean_text, orig_b1_text)
        self.assertEqual(len(rolled_back_box.segs), 2)
        self.assertEqual([s.text for s in rolled_back_box.segs], orig_b1_segs)
        self.assertEqual(rolled_back_box.kind, orig_b1_kind)

    # ------------------------------------------------------------------
    # Test 03: Multi-segment replace -> undo -> redo
    # ------------------------------------------------------------------
    def test_03_multi_segment_replace_undo_redo_and_modified_uids(self) -> None:
        """2-segment box with \\n, \\\\n, \\r\\n, and {0}: replace preserves segments, undo/redo restores them."""
        app = self.__class__.app

        # Case 1: default break_char == "\n"
        doc = _make_multiseg_doc("Hello {0}\nworld seg0", "Target seg1")
        fp = Path("C:/fake/multiseg.unity3d").resolve()
        app.current_doc = doc
        app.current_file_path = fp
        app.undo_journal.set_active_file(fp)

        self.assertEqual(len(doc.boxes), 1)
        self.assertEqual(len(doc.boxes[0].segs), 2)

        orig_seg0 = doc.boxes[0].segs[0].text
        orig_seg1 = doc.boxes[0].segs[1].text
        box_uid = _get_box_uid(doc.boxes[0])

        app.search_var.set("Target")
        app.replace_var.set("Updated")

        with patch("misora.messagebox.showinfo"):
            app.on_replace_all()

        self.assertEqual(len(doc.boxes), 1)
        self.assertEqual(len(doc.boxes[0].segs), 2)
        self.assertEqual(doc.boxes[0].segs[0].text, "Hello {0}\nworld seg0")
        self.assertEqual(doc.boxes[0].segs[1].text, "Updated seg1")
        self.assertIn(box_uid, app._modified_box_uids)

        with patch("misora.messagebox.askyesno", return_value=True):
            app.on_undo()
        self.assertEqual(len(doc.boxes[0].segs), 2)
        self.assertEqual(doc.boxes[0].segs[0].text, "Hello {0}\nworld seg0")
        self.assertEqual(doc.boxes[0].segs[1].text, orig_seg1)

        with patch("misora.messagebox.askyesno", return_value=True):
            app.on_redo()
        self.assertEqual(len(doc.boxes[0].segs), 2)
        self.assertEqual(doc.boxes[0].segs[0].text, "Hello {0}\nworld seg0")
        self.assertEqual(doc.boxes[0].segs[1].text, "Updated seg1")

        # Case 2: literal "\\n" with break_char == "\\n"
        doc2 = _make_multiseg_doc("Alpha {0}\\nseg0", "Target seg1")
        doc2.break_char = "\\n"
        app.current_doc = doc2
        app.undo_journal.clear()
        app.undo_journal.set_active_file(fp)
        app._modified_box_uids.clear()
        app._modified_boxes.clear()

        with patch("misora.messagebox.showinfo"):
            app.on_replace_all()

        self.assertEqual(len(doc2.boxes), 1)
        self.assertEqual(len(doc2.boxes[0].segs), 2)
        self.assertEqual(game_to_xuat(doc2.boxes[0].segs[0].text), game_to_xuat("Alpha {0}\\nseg0"))
        self.assertIn("{0}", doc2.boxes[0].segs[0].text)
        self.assertEqual(game_to_xuat(doc2.boxes[0].segs[1].text), "Updated seg1")

        with patch("misora.messagebox.askyesno", return_value=True):
            app.on_undo()
        self.assertEqual(len(doc2.boxes[0].segs), 2)
        self.assertEqual(game_to_xuat(doc2.boxes[0].segs[0].text), game_to_xuat("Alpha {0}\\nseg0"))
        self.assertEqual(game_to_xuat(doc2.boxes[0].segs[1].text), game_to_xuat("Target seg1"))
        self.assertIn("{0}", doc2.boxes[0].segs[0].text)

        with patch("misora.messagebox.askyesno", return_value=True):
            app.on_redo()
        self.assertEqual(len(doc2.boxes[0].segs), 2)
        self.assertEqual(game_to_xuat(doc2.boxes[0].segs[0].text), game_to_xuat("Alpha {0}\\nseg0"))
        self.assertEqual(game_to_xuat(doc2.boxes[0].segs[1].text), "Updated seg1")
        self.assertIn("{0}", doc2.boxes[0].segs[0].text)

        # Case 3: real "\r\n" preserved by BREAK_RE across Replace -> Undo -> Redo
        doc3 = _make_multiseg_doc("Alpha {0}\r\nseg0", "Target seg1")
        app.current_doc = doc3
        app.undo_journal.clear()
        app.undo_journal.set_active_file(fp)
        app._modified_box_uids.clear()
        app._modified_boxes.clear()

        with patch("misora.messagebox.showinfo"):
            app.on_replace_all()
        self.assertEqual(doc3.boxes[0].segs[0].text, "Alpha {0}\r\nseg0")
        self.assertEqual(doc3.boxes[0].segs[1].text, "Updated seg1")

        with patch("misora.messagebox.askyesno", return_value=True):
            app.on_undo()
        self.assertEqual(doc3.boxes[0].segs[0].text, "Alpha {0}\r\nseg0")
        self.assertEqual(doc3.boxes[0].segs[1].text, "Target seg1")

        with patch("misora.messagebox.askyesno", return_value=True):
            app.on_redo()
        self.assertEqual(doc3.boxes[0].segs[0].text, "Alpha {0}\r\nseg0")
        self.assertEqual(doc3.boxes[0].segs[1].text, "Updated seg1")

    # ------------------------------------------------------------------
    # Test 04: Cross-segment skip, locked, combined, and no-op guard
    # ------------------------------------------------------------------
    def test_04_cross_segment_skip_locked_and_noop_guard(self) -> None:
        """Cross-segment match skipped; locked preserved; combined feedback; 1-seg & 2-seg no-op guard."""
        app = self.__class__.app

        # (a) Cross-segment skip (count == 0)
        doc_cross = _make_multiseg_doc("seg0 Alpha ", "Beta seg1")
        fp = Path("C:/fake/cross.unity3d").resolve()
        app.current_doc = doc_cross
        app.current_file_path = fp
        app.undo_journal.set_active_file(fp)
        app.search_var.set("Alpha Beta")
        app.replace_var.set("FLATTENED")

        with patch("misora.messagebox.showinfo") as mock_info:
            app.on_replace_all()

        mock_info.assert_called_once()
        info_msg = mock_info.call_args[0][1].lower()
        self.assertIn("segment boundaries", info_msg)
        self.assertFalse(app.undo_journal.can_undo(fp))
        self.assertFalse(app.is_dirty)

        # (b) Combined skipped_locked > 0 and cross_segment_skipped_count > 0 (count == 0)
        doc_both = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Hero", "Alpha Beta locked"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Hero", "seg0 Alpha "]),
            Record(cmd_id=6, cmd_name="print", args=["Hero", "Beta seg1"]),
        ])
        fp_both = Path("C:/fake/both.unity3d").resolve()
        app.current_doc = doc_both
        app.current_file_path = fp_both
        app.undo_journal.clear()
        app.undo_journal.set_active_file(fp_both)
        app._locked_boxes = {0}
        app._locked_box_uids = {_get_box_uid(doc_both.boxes[0])}
        app.is_dirty = False
        app.search_var.set("Alpha Beta")
        app.replace_var.set("FLATTENED")

        with patch("misora.messagebox.showinfo") as mock_both_info:
            app.on_replace_all()

        both_msg = mock_both_info.call_args[0][1].lower()
        self.assertIn("locked", both_msg)
        self.assertIn("segment boundaries", both_msg)
        self.assertFalse(app.undo_journal.can_undo(fp_both))
        self.assertFalse(app.is_dirty)

        # (c) Mixed count > 0 + skipped_locked > 0 + cross_segment_skipped_count > 0
        doc_mixed = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Hero", "Alpha Beta locked"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Hero", "seg0 Alpha "]),
            Record(cmd_id=6, cmd_name="print", args=["Hero", "Beta seg1"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Hero", "Alpha Beta single"]),
        ])
        fp2 = Path("C:/fake/mixed.unity3d").resolve()
        app.current_doc = doc_mixed
        app.current_file_path = fp2
        app.undo_journal.clear()
        app.undo_journal.set_active_file(fp2)
        app._locked_boxes = {0}
        app._locked_box_uids = {_get_box_uid(doc_mixed.boxes[0])}
        app.is_dirty = False
        app.search_var.set("Alpha Beta")
        app.replace_var.set("REPLACED")

        with patch.object(app, "set_status", wraps=app.set_status) as spy_status, \
             patch("misora.messagebox.showinfo"):
            app.on_replace_all()

        self.assertEqual(doc_mixed.boxes[0].clean_text, "Alpha Beta locked")
        self.assertEqual(len(doc_mixed.boxes[1].segs), 2)
        self.assertEqual(doc_mixed.boxes[2].clean_text, "REPLACED single")
        self.assertTrue(app.is_dirty)
        status_text = spy_status.call_args[0][0].lower()
        self.assertIn("locked", status_text)
        self.assertIn("cross-segment", status_text)

        # (d) No-op guard on BOTH single-segment AND 2-segment boxes: inject_box NOT called
        doc_noop_1seg = _make_doc("Target noop", "No match")
        fp3 = Path("C:/fake/noop1.unity3d").resolve()
        app.current_doc = doc_noop_1seg
        app.current_file_path = fp3
        app.undo_journal.clear()
        app.undo_journal.set_active_file(fp3)
        app._locked_boxes.clear()
        app._locked_box_uids.clear()
        app.is_dirty = False
        app.search_var.set("Target")
        app.replace_var.set("Target")

        with patch.object(doc_noop_1seg, "inject_box", wraps=doc_noop_1seg.inject_box) as spy_inject1, \
             patch("misora.messagebox.showinfo") as mock_noop1_info:
            app.on_replace_all()

        spy_inject1.assert_not_called()
        self.assertFalse(app.undo_journal.can_undo(fp3))
        self.assertFalse(app.is_dirty)
        noop1_msg = mock_noop1_info.call_args[0][1].lower()
        self.assertIn("no changes", noop1_msg)
        self.assertNotIn("not found", noop1_msg)

        doc_noop_2seg = _make_multiseg_doc("Target seg0 ", "Target seg1")
        fp4 = Path("C:/fake/noop2.unity3d").resolve()
        app.current_doc = doc_noop_2seg
        app.current_file_path = fp4
        app.undo_journal.clear()
        app.undo_journal.set_active_file(fp4)
        app.is_dirty = False

        with patch.object(doc_noop_2seg, "inject_box", wraps=doc_noop_2seg.inject_box) as spy_inject2, \
             patch("misora.messagebox.showinfo") as mock_noop2_info:
            app.on_replace_all()

        spy_inject2.assert_not_called()
        self.assertFalse(app.undo_journal.can_undo(fp4))
        self.assertFalse(app.is_dirty)
        noop2_msg = mock_noop2_info.call_args[0][1].lower()
        self.assertIn("no changes", noop2_msg)
        self.assertNotIn("not found", noop2_msg)

    # ------------------------------------------------------------------
    # Test 05: Micro-polish #1 — _snapshot_and_remap_doc_metadata
    # ------------------------------------------------------------------
    def test_05_snapshot_remap_catches_expected_doc_mismatch_on_dirty_unlocked_diff_count(self) -> None:
        """Dirty unlocked bundle with len(old)==3, len(expected)==2, disk has 2 boxes with modified text."""
        app = self.__class__.app
        old_doc = _make_doc("Box A", "Box B", "Box C")
        expected_doc = _make_doc("Box A", "Box B")
        new_doc = _make_doc("Box A MODIFIED", "Box B MODIFIED")

        old_entry = {
            "locked_box_uids": set(),
            "original_jp_by_uid": {},
            "modified_box_uids": set(),
        }

        ok, locked, jp, modified, reason = app._snapshot_and_remap_doc_metadata(
            old_doc, old_entry, new_doc,
            expected_doc=expected_doc,
            allow_unlocked_mismatch=True,
        )

        self.assertFalse(ok)
        self.assertIn("mismatch", reason.lower())

    # ------------------------------------------------------------------
    # Test 06: Micro-polish #2 — _reload_diverged_entry_from_disk
    # ------------------------------------------------------------------
    def test_06_failed_diverged_reload_preserves_existing_caches(self) -> None:
        """Failed reload preserves sync_manager, _original_metadata_by_path, entry fields, and disposes leaked env."""
        app = self.__class__.app
        fp = Path("C:/fake/diverged.unity3d").resolve()
        old_doc = _make_doc("Original text")
        old_env = MagicMock(name="old_env")

        entry = {
            "doc": old_doc,
            "env": old_env,
            "obj": MagicMock(),
            "is_bundle": True,
            "dirty": True,
            "plain_text": "",
            "encoding": "utf-8",
            "newline": "\r\n",
            "has_bom": False,
            "boxes_count": 1,
            "current_box_idx": 0,
            "is_box0_active": False,
            "locked_box_uids": set(),
            "modified_box_uids": set(),
            "original_jp_by_uid": {999: "JP_text"},
            "stale_disk_diverged": True,
        }

        app.sync_manager.register_jp_key(999, "JP_text")
        meta_key = app._norm_meta_path_key(fp)
        if meta_key:
            app._original_metadata_by_path[meta_key] = {"test": True}

        # (i) Bundle load_bundle_story raises
        with patch("misora.load_bundle_story", side_effect=RuntimeError("disk error")), \
             patch("misora.messagebox.showerror"):
            result = app._reload_diverged_entry_from_disk(fp, entry)

        self.assertFalse(result)
        self.assertTrue(app.sync_manager.has_jp_key(999))
        if meta_key:
            self.assertIn(meta_key, app._original_metadata_by_path)
        self.assertIs(entry["doc"], old_doc)
        self.assertIs(entry["env"], old_env)
        self.assertEqual(entry["encoding"], "utf-8")
        self.assertEqual(entry["newline"], "\r\n")

        # (ii) Post-load bundle failure: sync_manager.register_jp_keys raises
        new_doc = _make_doc("New text")
        new_env_leaked = MagicMock(name="new_env_leaked")
        new_obj = MagicMock(name="new_obj")
        with patch("misora.load_bundle_story", return_value=(new_doc, new_env_leaked, new_obj, "story")), \
             patch.object(app.sync_manager, "register_jp_keys", side_effect=RuntimeError("sync error")), \
             patch("misora.dispose_unity_env") as mock_dispose, \
             patch("misora.messagebox.showerror"):
            result2 = app._reload_diverged_entry_from_disk(fp, entry)

        self.assertFalse(result2)
        mock_dispose.assert_any_call(new_env_leaked)
        for call_arg in mock_dispose.call_args_list:
            self.assertIsNot(call_arg[0][0], old_env)
        self.assertIs(entry["env"], old_env)
        self.assertIs(entry["doc"], old_doc)
        self.assertTrue(app.sync_manager.has_jp_key(999))
        if meta_key:
            self.assertIn(meta_key, app._original_metadata_by_path)

        # (iii) Non-bundle: read_text_file_strictly raises
        txt_entry = {
            "doc": None,
            "env": None,
            "obj": None,
            "is_bundle": False,
            "dirty": True,
            "plain_text": "original content",
            "encoding": "utf-8-sig",
            "newline": "\n",
            "has_bom": True,
            "boxes_count": 0,
            "current_box_idx": 0,
            "is_box0_active": False,
            "locked_box_uids": set(),
            "modified_box_uids": set(),
            "original_jp_by_uid": {},
            "stale_disk_diverged": True,
        }
        txt_fp = Path("C:/fake/diverged.txt").resolve()

        with patch("misora.read_text_file_strictly", side_effect=OSError("read error")), \
             patch("misora.messagebox.showerror"):
            txt_result = app._reload_diverged_entry_from_disk(txt_fp, txt_entry)

        self.assertFalse(txt_result)
        self.assertEqual(txt_entry["encoding"], "utf-8-sig")
        self.assertTrue(txt_entry["has_bom"])
        self.assertEqual(txt_entry["newline"], "\n")

        # (iv) Non-bundle: StoryDocument.from_v2_text raises AFTER read_text_file_strictly succeeds
        decoded_fake = SimpleNamespace(
            text="#!priconne-story\ninvalid v2 body",
            encoding="cp932",
            has_bom=False,
            newline="\r\n",
        )
        with patch("misora.read_text_file_strictly", return_value=decoded_fake), \
             patch("misora.StoryDocument.from_v2_text", side_effect=ValueError("bad v2")), \
             patch("misora.messagebox.showerror"):
            txt_result2 = app._reload_diverged_entry_from_disk(txt_fp, txt_entry)

        self.assertFalse(txt_result2)
        self.assertEqual(txt_entry["encoding"], "utf-8-sig")
        self.assertTrue(txt_entry["has_bom"])
        self.assertEqual(txt_entry["newline"], "\n")

    # ------------------------------------------------------------------
    # Test 07: Plain-text single-file Replace All parity
    # ------------------------------------------------------------------
    def test_07_plain_text_single_file_replace_all_parity(self) -> None:
        """Plain-text (current_doc is None) Replace All records PlainTextDelta, undo/redo works."""
        app = self.__class__.app
        fp = Path("C:/fake/plain.txt").resolve()
        app.current_doc = None
        app.current_file_path = fp
        app._plain_text_content = "Hello Target world Target end"
        app.undo_journal.set_active_file(fp)

        app.open_documents[fp] = {
            "doc": None,
            "env": None,
            "obj": None,
            "is_bundle": False,
            "dirty": False,
            "plain_text": app._plain_text_content,
            "encoding": "utf-8",
            "newline": "\r\n",
            "has_bom": False,
            "boxes_count": 0,
            "current_box_idx": 0,
            "is_box0_active": False,
            "locked_box_uids": set(),
            "modified_box_uids": set(),
            "original_jp_by_uid": {},
        }

        app.search_var.set("Target")
        app.replace_var.set("Fixed")

        with patch("misora.messagebox.showinfo"):
            app.on_replace_all()

        self.assertEqual(app._plain_text_content, "Hello Fixed world Fixed end")
        self.assertTrue(app.is_dirty)
        self.assertTrue(app.undo_journal.can_undo(fp))

        app.on_undo()
        self.assertEqual(app._plain_text_content, "Hello Target world Target end")

        app.on_redo()
        self.assertEqual(app._plain_text_content, "Hello Fixed world Fixed end")


if __name__ == "__main__":
    unittest.main()
