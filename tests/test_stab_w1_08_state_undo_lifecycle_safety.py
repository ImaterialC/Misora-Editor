#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_stab_w1_08_state_undo_lifecycle_safety.py
====================================================
STAB-W1-08 regression suite (11 consolidated tests; Windows GDI budget <= 1 shared Tk root):
  Domain A — Undo/Rollback State Integrity (MAP-012, MAP-013, MAP-014, MAP-032):
    1. MAP-012: BulkFileDelta v2 parse failure never falls back to plain_text or dirty=False (DEC-21).
    2. MAP-013: BulkFileDelta rollback reload/disk failures suppress 'safely rolled back', set
       stale_disk_diverged=True, preserve dirty, and restore undo_journal stack consistency.
    3. MAP-014 / MAP-032: Canonical Windows path matching and open_file() failure / wrong-active-doc
       abort guards across all single-document delta types + undo_journal stack restoration.
    4. MAP-014: open_file() strict bool return across failure and success/cache-hit paths.
  Domain B — Checkpoint & Missing-Disk Close Lifecycle (MAP-015, MAP-039):
    5. MAP-015: _record_saved_checkpoint() failure logs warning, invalidates stale hash, avoids
       TypeError/AttributeError on corrupt baselines, and avoids stranding freshly saved docs dirty.
    6. MAP-039: close_file() / close_all_files() with missing-on-disk tabs skips deleted neighbors,
       activates valid remaining tabs, or resets cleanly to empty state without dangling paths.
    7. MAP-012 (success): BulkFileDelta v2 & bundle reload remaps locked UIDs + original JP keys.
  Domain C — Exit, Config .tmp Cleanup & XUAT Dialog Teardown (MAP-061, MAP-018, MAP-019, STAB-EXTRA-02):
    8. MAP-061: _on_app_exit() flush-failure abort preserves AGENTS.md §6 abort control flow + logs.
    9. MAP-018: _save_user_prefs() failure on exit logs warning and guards destroyed widgets (tk.TclError).
   10. STAB-EXTRA-02: misora_config.json.tmp orphan cleanup on PermissionError / read-only / startup.
   11. MAP-019: _close_existing_xuat_cleanup_dialog() / _on_apply_import() / XuatCleanupDialog._on_close()
       preserve _xuat_cleanup_dialog reference on teardown failure and clear cleanly once destroyed.
"""

import gc
import hashlib
import os
import shutil
import stat
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

import misora  # noqa: E402
from core.story_ast import BoxSnapshot, Record, StoryDocument  # noqa: E402
from core.undo_journal import (  # noqa: E402
    BoxEditDelta,
    BoxSnapshotReplaceDelta,
    BoxStructuralDelta,
    BulkFileDelta,
    DocumentRecordsDelta,
    MasterUndoJournal,
    MetadataDelta,
    PlainTextDelta,
)


def _make_story_doc(*texts: str, speaker: str = "Peco") -> StoryDocument:
    records = []
    for idx, tx in enumerate(texts):
        if idx > 0:
            records.append(Record(cmd_id=10, cmd_name="touch", args=[]))
        records.append(Record(cmd_id=6, cmd_name="print", args=[speaker, tx]))
    return StoryDocument(records)


def _make_lightweight_app(tmp_dir: Path) -> misora.MisoraApp:
    """Zero-GDI MisoraApp harness for Domains A & B logic tests."""
    app = misora.MisoraApp.__new__(misora.MisoraApp)
    app.tk = SimpleNamespace()
    app._w = "."
    app.children = {}
    app._tclCommands = set()
    app.open_documents = {}
    app.current_file_path = None
    app.current_doc = None
    app.current_unity_env = None
    app.current_text_obj = None
    app.is_bundle_file = False
    app.is_dirty = False
    app._plain_text_content = ""
    app.current_box_idx = 0
    app.is_box0_active = False
    app._locked_boxes = set()
    app._locked_box_uids = set()
    app._modified_boxes = set()
    app._modified_box_uids = set()
    app._selected_boxes = set()
    app._original_box_texts = {}
    app._original_jp_by_uid = {}
    app._original_metadata_by_path = {}
    app._saved_state_checkpoints = {}
    app.recent_files = []
    app.last_opened_dir = None
    app.backup_folder = str(tmp_dir / "backups")
    app.undo_journal = MasterUndoJournal()
    app.logger = MagicMock()
    app.sync_manager = MagicMock()
    app.lbl_status = MagicMock()
    app.set_status = MagicMock()
    app.show_toast = MagicMock()
    app.title = MagicMock()
    app._build_window_title = MagicMock(return_value="Misora: Story Editor")
    app._update_views = MagicMock()
    app._sync_clean_view_to_current_box = MagicMock()
    app._refresh_opened_files_list = MagicMock()
    app._sync_edit_menu_states = MagicMock()
    app._flush_active_widget = MagicMock(return_value=True)
    app._flush_quick_edit_session = MagicMock()
    app._commit_widget_edit = MagicMock()
    app._save_active_document_state = MagicMock()
    app._exit_raw_edit_mode = MagicMock()
    app._cancel_mtl_all_batch = MagicMock()
    app._clear_card_registry = MagicMock()
    app._reset_speaker_pin = MagicMock()
    app._resync_box_indices_from_uids = MagicMock()
    app._get_active_text_widget = MagicMock(return_value=None)
    app._dirty_state_changed = misora.MisoraApp._dirty_state_changed.__get__(app)
    return app


class TestStabW108UndoStateAndCloseLogic(unittest.TestCase):
    """Zero-GDI tests for Domains A & B (MAP-012..015, MAP-032, MAP-039)."""

    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="misora_w108_logic_"))
        self._msg_patches = [
            patch.object(misora.messagebox, "askyesno", return_value=True),
            patch.object(misora.messagebox, "askyesnocancel", return_value=False),
            patch.object(misora.messagebox, "askokcancel", return_value=True),
            patch.object(misora.messagebox, "showinfo", return_value=None),
            patch.object(misora.messagebox, "showwarning", return_value=None),
            patch.object(misora.messagebox, "showerror", return_value=None),
        ]
        for p in self._msg_patches:
            p.start()

    def tearDown(self) -> None:
        for p in reversed(self._msg_patches):
            try:
                p.stop()
            except Exception:
                pass
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_01_map012_bulk_delta_v2_parse_failure_never_falls_back_clean(self) -> None:
        """MAP-012: Failed from_v2_text() in BulkFileDelta never writes plain_text, sets stale_disk_diverged, keeps dirty."""
        app = _make_lightweight_app(self.tmp_dir)
        v2_file = (self.tmp_dir / "ep_v2.txt").resolve()
        old_doc = _make_story_doc("Old line")
        old_v2 = old_doc.to_v2_text()
        mod_doc = _make_story_doc("New line")
        mod_v2 = mod_doc.to_v2_text()
        v2_file.write_text(mod_v2, encoding="utf-8")

        app.open_documents[v2_file] = {
            "doc": mod_doc,
            "env": None,
            "obj": None,
            "is_bundle": False,
            "dirty": False,
            "plain_text": "",
            "encoding": "utf-8",
            "has_bom": False,
            "newline": "\n",
            "locked_box_uids": set(),
            "original_jp_by_uid": {mod_doc.boxes[0].uid: "Old line"},
        }
        app.current_file_path = v2_file
        app.current_doc = mod_doc
        app._record_saved_checkpoint(v2_file, mod_doc)
        old_cp = app._saved_state_checkpoints[str(v2_file)]

        delta = BulkFileDelta(
            description="Bulk v2 replace",
            per_file=[(str(v2_file), old_v2, mod_v2)],
        )

        with patch.object(misora.StoryDocument, "from_v2_text", side_effect=ValueError("corrupt v2")):
            res = app._apply_delta(delta, reverse=True, refresh_ui=True)

        self.assertTrue(res)
        entry = app.open_documents[v2_file]
        self.assertEqual(entry["plain_text"], "")
        self.assertIs(entry["doc"], mod_doc)
        self.assertTrue(entry.get("stale_disk_diverged"))
        self.assertTrue(entry["dirty"])
        self.assertTrue(app.is_dirty)
        self.assertEqual(app._saved_state_checkpoints[str(v2_file)], old_cp)
        app.logger.error.assert_called()
        app.set_status.assert_called()

    def test_02_map013_bulk_rollback_reload_failure_dec21_and_stack_integrity(self) -> None:
        """MAP-013 (DEC-21): Rollback reload/disk failures suppress 'safely rolled back' and restore undo_journal."""
        app = _make_lightweight_app(self.tmp_dir)
        bundle_p = (self.tmp_dir / "b1.unity3d").resolve()
        bundle_p.write_bytes(b"MOD_BYTES")
        orig_bak = self.tmp_dir / "b1.orig.bak"
        mod_bak = self.tmp_dir / "b1.mod.bak"
        orig_bak.write_bytes(b"ORIG_BYTES")
        mod_bak.write_bytes(b"MOD_BYTES")

        txt_p = (self.tmp_dir / "f2.txt").resolve()
        txt_p.write_text("new_txt", encoding="utf-8")

        doc_mod = _make_story_doc("Mod line")
        app.open_documents[bundle_p] = {
            "doc": doc_mod,
            "env": MagicMock(),
            "obj": MagicMock(),
            "is_bundle": True,
            "dirty": False,
            "plain_text": "",
            "locked_box_uids": set(),
            "original_jp_by_uid": {doc_mod.boxes[0].uid: "Mod line"},
        }
        app.current_file_path = bundle_p
        app.current_doc = doc_mod
        app.is_bundle_file = True
        app._record_saved_checkpoint(bundle_p, doc_mod)

        delta = BulkFileDelta(
            description="Bulk mixed replace",
            per_file=[
                (str(bundle_p), str(orig_bak), str(mod_bak), True),
                (str(txt_p), "old_txt", "new_txt"),
            ],
        )
        app.undo_journal.set_active_file(str(bundle_p))
        app.undo_journal.record(delta, label="Bulk Op")
        self.assertTrue(app.undo_journal.can_undo(str(bundle_p)))

        real_atomic = misora.write_atomic_utf8

        def fail_second_write(path, content, **kwargs):
            if Path(path).resolve() == txt_p:
                raise OSError("Simulated write error")
            return real_atomic(path, content, **kwargs)

        # (a) Rollback disk restore succeeds on bundle_p, but reload fails -> DEC-21 + no "safely rolled back" + journal restored
        with patch.object(misora, "load_bundle_story", side_effect=[(_make_story_doc("Orig"), MagicMock(), MagicMock(), "story"), RuntimeError("reload broken")]), \
             patch.object(misora, "write_atomic_utf8", side_effect=fail_second_write), \
             patch.object(misora, "dispose_unity_env"), \
             patch.object(misora.messagebox, "showerror") as mock_err:
            app.on_undo()

        err_msg = mock_err.call_args[0][1]
        self.assertNotIn("safely rolled back", err_msg.lower())
        self.assertTrue(app.open_documents[bundle_p].get("stale_disk_diverged"))
        self.assertTrue(app.open_documents[bundle_p]["dirty"])
        self.assertTrue(app.is_dirty)
        self.assertTrue(app.undo_journal.can_undo(str(bundle_p)))
        self.assertFalse(app.undo_journal.can_redo(str(bundle_p)))

        # (b) Retry on_undo when disk/reload succeed -> pops cleanly to redo_stack, then fail on_redo -> restores redo_stack
        reloaded_orig = _make_story_doc("Orig line")
        with patch.object(misora, "load_bundle_story", return_value=(reloaded_orig, MagicMock(), MagicMock(), "story")), \
             patch.object(misora, "dispose_unity_env"):
            app.on_undo()
        self.assertFalse(app.undo_journal.can_undo(str(bundle_p)))
        self.assertTrue(app.undo_journal.can_redo(str(bundle_p)))

        # Fail during on_redo including disk rollback failure -> redo_stack remains intact, no "safely rolled back"
        with patch.object(misora, "load_bundle_story", return_value=(doc_mod, MagicMock(), MagicMock(), "story")), \
             patch.object(app, "_restore_bundle_atomic", side_effect=[None, OSError("rb disk fail")]), \
             patch.object(misora, "write_atomic_utf8", side_effect=fail_second_write), \
             patch.object(misora, "dispose_unity_env"), \
             patch.object(misora.messagebox, "showerror") as mock_err_redo:
            app.on_redo()

        self.assertNotIn("safely rolled back", mock_err_redo.call_args[0][1].lower())
        self.assertTrue(app.undo_journal.can_redo(str(bundle_p)))
        self.assertFalse(app.undo_journal.can_undo(str(bundle_p)))
        app.logger.critical.assert_called()

    def test_03_map014_map032_delta_target_switch_and_abort_guards(self) -> None:
        """MAP-014/032: Canonical path match avoids reopen; failed/wrong target switch aborts all 6 delta types & restores journal."""
        app = _make_lightweight_app(self.tmp_dir)
        doc_a = _make_story_doc("Active A")
        path_a = (self.tmp_dir / "StoryA.txt").resolve()
        path_b = (self.tmp_dir / "MissingB.txt").resolve()
        app.current_file_path = path_a
        app.current_doc = doc_a
        app._plain_text_content = "plain A"

        # Case-variant on Windows for the active file must NOT trigger open_file
        alt_case_a = str(path_a).upper() if sys.platform == "win32" else str(path_a)
        same_delta = BoxEditDelta(
            box_index=0,
            old_speaker="Peco",
            new_speaker="Peco",
            old_text="Before A",
            new_text="Active A",
            file_path=alt_case_a,
            box_uid=doc_a.boxes[0].uid,
        )
        with patch.object(app, "open_file") as mock_open:
            self.assertTrue(app._apply_delta(same_delta, reverse=True, refresh_ui=False))
            mock_open.assert_not_called()
        self.assertEqual(doc_a.boxes[0].clean_text, "Before A")

        # When open_file returns False OR truthy without switching current_file_path, all 6 delta types abort cleanly
        snap = BoxSnapshot(speaker="Kokkoro", voice_cue="", kind="print", seg_texts=["X"])
        deltas = [
            BoxEditDelta(0, "Peco", "Kyaru", "Before A", "Corrupt", file_path=str(path_b)),
            MetadataDelta(str(path_b), "T0", "T1", "S0", "S1", "Sum0", "Sum1"),
            DocumentRecordsDelta(str(path_b), [], []),
            BoxSnapshotReplaceDelta(0, snap, snap, file_path=str(path_b)),
            BoxStructuralDelta("insert", 0, [snap], file_path=str(path_b)),
            PlainTextDelta(str(path_b), "old B", "new B"),
        ]
        for ret_val in (False, True):
            app.open_file = MagicMock(return_value=ret_val)
            for d in deltas:
                self.assertFalse(app._apply_delta(d, reverse=True, refresh_ui=False))
        self.assertEqual(doc_a.boxes[0].clean_text, "Before A")
        self.assertEqual(app._plain_text_content, "plain A")
        self.assertEqual(app.current_file_path, path_a)

        # Full on_undo / on_redo stack consistency when target switch fails
        from core.undo_journal import UndoOperation
        app.undo_journal.set_active_file(str(path_a))
        with app.undo_journal._lock:
            app.undo_journal._push_to_state(
                app.undo_journal._get_state(str(path_a)),
                UndoOperation(
                    label="Cross-doc",
                    timestamp=0.0,
                    deltas=[BoxEditDelta(0, "Peco", "Kyaru", "Before A", "Bad", file_path=str(path_b))],
                ),
                app.undo_journal._get_key(str(path_a)),
            )
        app.open_file = MagicMock(return_value=False)
        app.on_undo()
        self.assertTrue(app.undo_journal.can_undo(str(path_a)))
        self.assertFalse(app.undo_journal.can_redo(str(path_a)))

        # Out-of-bounds box index returns False cleanly
        bad_idx = BoxEditDelta(99, "Peco", "Kyaru", "A", "B", file_path=str(path_a))
        self.assertFalse(app._apply_delta(bad_idx, reverse=True, refresh_ui=False))

    def test_04_map014_open_file_returns_strict_bool(self) -> None:
        """MAP-014: open_file() returns strict bool False on error/abort and True on load or cache-hit."""
        app = _make_lightweight_app(self.tmp_dir)
        app.open_file = misora.MisoraApp.open_file.__get__(app)
        missing = self.tmp_dir / "does_not_exist.txt"

        with patch.object(misora.messagebox, "showerror"):
            self.assertIs(app.open_file(missing), False)

        bad_utf8 = self.tmp_dir / "bad.txt"
        bad_utf8.write_bytes(b"bad\x80\xffbytes")
        with patch.object(misora.messagebox, "showerror"):
            self.assertIs(app.open_file(bad_utf8), False)

        good_txt = self.tmp_dir / "good.txt"
        good_txt.write_text("Hello Misora", encoding="utf-8")
        self.assertIs(app.open_file(good_txt), True)
        # Cache hit
        self.assertIs(app.open_file(good_txt), True)
        # Flush failure aborts and returns False
        app._flush_active_widget = MagicMock(return_value=False)
        good_txt_2 = self.tmp_dir / "good2.txt"
        good_txt_2.write_text("Second", encoding="utf-8")
        self.assertIs(app.open_file(good_txt_2), False)
        self.assertEqual(app.current_file_path, good_txt.resolve())

    def test_05_map015_checkpoint_failure_logs_invalidates_and_avoids_false_dirty(self) -> None:
        """MAP-015: Failed _record_saved_checkpoint() logs warning, invalidates stale hash, and never strands clean docs dirty."""
        app = _make_lightweight_app(self.tmp_dir)
        fpath = (self.tmp_dir / "cp_doc.v2.txt").resolve()
        doc = _make_story_doc("Line 0")
        fpath.write_text(doc.to_v2_text(), encoding="utf-8")

        app.open_documents[fpath] = {
            "doc": doc,
            "env": None,
            "obj": None,
            "is_bundle": False,
            "dirty": False,
            "plain_text": "",
        }
        app.current_file_path = fpath
        app.current_doc = doc
        app.undo_journal.set_active_file(str(fpath))
        app._record_saved_checkpoint(fpath, doc)
        key = str(fpath)
        self.assertIn(key, app._saved_state_checkpoints)

        # Simulate save where to_v2_text() fails during checkpoint recording
        doc.inject_box(0, "Peco", "Saved Line")
        app.undo_journal.record(BoxEditDelta(0, "Peco", "Peco", "Line 0", "Saved Line", file_path=str(fpath), box_uid=doc.boxes[0].uid))
        app.undo_journal.mark_saved(str(fpath))
        app.open_documents[fpath]["dirty"] = False
        app.is_dirty = False

        with patch.object(doc, "to_v2_text", side_effect=RuntimeError("serialize boom")):
            app._record_saved_checkpoint(fpath, doc)

        self.assertNotIn(key, app._saved_state_checkpoints)
        app.logger.warning.assert_called()
        self.assertFalse(app.is_dirty)
        self.assertFalse(app.open_documents[fpath]["dirty"])

        # Corrupt/None checkpoint value does not crash _evaluate_checkpoints_for_op with TypeError/AttributeError
        app._saved_state_checkpoints[key] = None  # type: ignore[assignment]
        app._mark_document_dirty(fpath)
        delta2 = BoxEditDelta(0, "Peco", "Peco", "Saved Line", "Temp Edit", file_path=str(fpath), box_uid=doc.boxes[0].uid, source="mtl")
        app.undo_journal.record(delta2)
        # Undo back to freshly saved revision -> fallback uses undo_journal.is_clean(), clearing dirty!
        app.on_undo()
        self.assertFalse(app.open_documents[fpath]["dirty"])
        self.assertFalse(app.is_dirty)

    def test_06_map039_close_file_and_close_all_missing_disk_multi_tab(self) -> None:
        """MAP-039: Closing active/all tabs when backing files are deleted skips dead tabs and never leaves dangling state."""
        app = _make_lightweight_app(self.tmp_dir)
        app.open_file = misora.MisoraApp.open_file.__get__(app)
        app.close_file = misora.MisoraApp.close_file.__get__(app)
        app.close_all_files = misora.MisoraApp.close_all_files.__get__(app)

        f_a = (self.tmp_dir / "a.txt").resolve()
        f_b = (self.tmp_dir / "b.txt").resolve()
        f_c = (self.tmp_dir / "c.txt").resolve()
        for f, txt in ((f_a, "AAA"), (f_b, "BBB"), (f_c, "CCC")):
            f.write_text(txt, encoding="utf-8")
            self.assertTrue(app.open_file(f))

        # Activate f_a, then delete f_a and f_b from disk while open
        self.assertTrue(app.open_file(f_a))
        f_a.unlink()
        f_b.unlink()

        # Closing missing f_a should skip missing f_b and activate existing f_c
        with patch.object(misora.messagebox, "showerror"):
            closed = app.close_file(f_a)
        self.assertTrue(closed)
        self.assertNotIn(f_a, app.open_documents)
        self.assertEqual(app.current_file_path, f_c)

        # Now delete f_c too and close f_c (only missing f_b remains) -> resets cleanly to empty state
        f_c.unlink()
        with patch.object(misora.messagebox, "showerror"):
            closed_c = app.close_file(f_c)
        self.assertTrue(closed_c)
        self.assertIsNone(app.current_file_path)
        self.assertIsNone(app.current_doc)
        self.assertFalse(app.is_dirty)
        self.assertIn(f_b, app.open_documents)

        # Re-add another missing tab and test close_all_files()
        f_d = (self.tmp_dir / "d.txt").resolve()
        f_d.write_text("DDD", encoding="utf-8")
        self.assertTrue(app.open_file(f_d))
        f_d.unlink()
        with patch.object(misora.messagebox, "showerror"):
            app.close_all_files()
        self.assertEqual(app.open_documents, {})
        self.assertIsNone(app.current_file_path)

    def test_07_map012_bulk_delta_v2_and_bundle_metadata_remap_success(self) -> None:
        """MAP-012: Successful BulkFileDelta reload preserves locked UIDs and original JP keys across v2 & bundle."""
        app = _make_lightweight_app(self.tmp_dir)
        v2_file = (self.tmp_dir / "locked_v2.txt").resolve()
        orig_doc = _make_story_doc("Locked JP", "Target word")
        orig_v2 = orig_doc.to_v2_text()
        mod_doc = _make_story_doc("Locked JP", "Replaced word")
        mod_v2 = mod_doc.to_v2_text()
        v2_file.write_text(mod_v2, encoding="utf-8")

        b0_uid = mod_doc.boxes[0].uid
        b1_uid = mod_doc.boxes[1].uid
        app.open_documents[v2_file] = {
            "doc": mod_doc,
            "env": None,
            "obj": None,
            "is_bundle": False,
            "dirty": True,
            "stale_disk_diverged": True,
            "plain_text": "",
            "encoding": "utf-8",
            "has_bom": False,
            "newline": "\n",
            "locked_box_uids": {b0_uid},
            "modified_box_uids": set(),
            "original_jp_by_uid": {b0_uid: "Orig Locked JP", b1_uid: "Orig Target JP"},
        }
        app.current_file_path = v2_file
        app.current_doc = mod_doc

        delta = BulkFileDelta(description="Bulk v2", per_file=[(str(v2_file), orig_v2, mod_v2)])
        self.assertTrue(app._apply_delta(delta, reverse=True, refresh_ui=False))

        entry = app.open_documents[v2_file]
        new_b0_uid = entry["doc"].boxes[0].uid
        new_b1_uid = entry["doc"].boxes[1].uid
        self.assertFalse(entry["dirty"])
        self.assertFalse(entry["stale_disk_diverged"])
        self.assertEqual(entry["locked_box_uids"], {new_b0_uid})
        self.assertEqual(entry["original_jp_by_uid"][new_b0_uid], "Orig Locked JP")
        self.assertEqual(entry["original_jp_by_uid"][new_b1_uid], "Orig Target JP")


class TestStabW108PrefsExitAndDialogTeardown(unittest.TestCase):
    """Domain C tests using 1 shared withdrawn tk.Tk() root (MAP-061, MAP-018, MAP-019, STAB-EXTRA-02)."""

    root: tk.Tk = None  # type: ignore[assignment]

    @classmethod
    def setUpClass(cls) -> None:
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.root is not None:
            try:
                cls.root.destroy()
            except Exception:
                pass
            if getattr(tk, "_default_root", None) is cls.root:
                tk._default_root = None
            cls.root = None  # type: ignore[assignment]
        gc.collect()

    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="misora_w108_ui_"))
        self.orig_config_path = misora.CONFIG_PATH
        misora.CONFIG_PATH = self.tmp_dir / "misora_config.json"

    def tearDown(self) -> None:
        misora.CONFIG_PATH = self.orig_config_path
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _make_prefs_app(self) -> misora.MisoraApp:
        app = _make_lightweight_app(self.tmp_dir)
        app.tk = self.root.tk
        app._w = self.root._w
        app.master = None
        app.children = {}
        app._tclCommands = set()
        app.prefs = dict(misora.DEFAULT_PREFS)
        app.theme = dict(misora.DEFAULT_PREFS["theme"])
        app.logger = MagicMock()
        app.logger.get_config_snapshot.return_value = {"log_to_file": False, "level": "Info", "categories": {}}
        app.backup_folder = None
        app.datamine_exe = None
        app.external_editor_path = None
        app.notepadpp_path = None
        app.show_line_numbers = True
        app.show_column_ruler = True
        app.xuat_safety_backup_enabled = True
        app.xuat_archive_dir = None
        app.xuat_archive_ext = misora.DEFAULT_ARCHIVE_EXT
        app.xuat_archive_strategy = "combined"
        app._cleanup_drag_and_drop = MagicMock()
        app.destroy = MagicMock()
        app._cleanup_config_tmp_file = misora.MisoraApp._cleanup_config_tmp_file.__get__(app)
        app._load_user_prefs = misora.MisoraApp._load_user_prefs.__get__(app)
        app._save_user_prefs = misora.MisoraApp._save_user_prefs.__get__(app)
        app._on_app_exit = misora.MisoraApp._on_app_exit.__get__(app)
        return app

    def test_08_map061_on_app_exit_flush_failure_preserves_abort_control_flow(self) -> None:
        """MAP-061: _on_app_exit() aborts cleanly when _flush_active_widget() returns False and logs warning."""
        app = self._make_prefs_app()
        app._flush_active_widget = MagicMock(return_value=False)
        app._save_user_prefs = MagicMock()

        with patch.object(misora.messagebox, "askyesnocancel") as mock_ask:
            app._on_app_exit()

        mock_ask.assert_not_called()
        app._save_user_prefs.assert_not_called()
        app.destroy.assert_not_called()
        app.logger.warning.assert_called()

    def test_09_map018_exit_prefs_failure_logs_and_guards_destroyed_widgets(self) -> None:
        """MAP-018: Failed _save_user_prefs() on exit logs warning, continues destroy, and guards destroyed widgets."""
        app = self._make_prefs_app()

        with patch("os.replace", side_effect=OSError("disk full")):
            app._on_app_exit()

        app.logger.error.assert_called()
        app.logger.warning.assert_called()
        app._cleanup_drag_and_drop.assert_called_once()
        app.destroy.assert_called_once()

        # Real tk.TclError guard when status widget / show_toast target is destroyed
        dead_lbl = tk.Label(self.root, text="init")
        dead_lbl.destroy()
        app.lbl_status = dead_lbl
        app.set_status = lambda msg, is_error=False: dead_lbl.config(text=msg)
        app.show_toast = lambda msg, is_error=False: dead_lbl.config(text=msg)
        app.winfo_exists = lambda: True

        with patch("os.replace", side_effect=OSError("still full")):
            self.assertFalse(app._save_user_prefs(silent=False))
            app._on_app_exit()

    def test_10_stab_extra_02_config_tmp_orphan_cleanup_and_permission_error(self) -> None:
        """STAB-EXTRA-02: Orphan misora_config.json.tmp is cleaned on PermissionError, read-only bit, and startup load."""
        app = self._make_prefs_app()
        misora.CONFIG_PATH.write_text('{"sentinel": 1}', encoding="utf-8")
        tmp_path = misora.CONFIG_PATH.with_suffix(".json.tmp")

        # (a) os.replace raises PermissionError -> tmp orphan is deleted, original config preserved
        with patch("os.replace", side_effect=PermissionError(5, "Access denied")):
            self.assertFalse(app._save_user_prefs(silent=True))
        self.assertFalse(tmp_path.exists())
        self.assertEqual(misora.CONFIG_PATH.read_text(encoding="utf-8"), '{"sentinel": 1}')

        # (b) Pre-existing read-only .tmp orphan cleaned on _load_user_prefs()
        tmp_path.write_text("stale partial", encoding="utf-8")
        os.chmod(tmp_path, stat.S_IREAD)
        try:
            app._load_user_prefs()
            self.assertFalse(tmp_path.exists())
        finally:
            if tmp_path.exists():
                os.chmod(tmp_path, 0o666)

        # (c) If unlink also raises PermissionError, cleanup logs warning and never crashes
        with patch("os.replace", side_effect=PermissionError("locked")), \
             patch.object(Path, "unlink", side_effect=PermissionError("still locked")):
            self.assertFalse(app._save_user_prefs(silent=True))
        app.logger.warning.assert_called()

    def test_11_map019_xuat_cleanup_dialog_teardown_and_ref_clearing(self) -> None:
        """MAP-019: _xuat_cleanup_dialog ref is preserved if close fails/widget stays alive and cleared once destroyed."""
        app = self._make_prefs_app()
        app._close_existing_xuat_cleanup_dialog = misora.MisoraApp._close_existing_xuat_cleanup_dialog.__get__(app)

        # (a) Failing _on_close leaves Toplevel alive -> ref MUST NOT be cleared
        live_dlg = tk.Toplevel(self.root)
        live_dlg.withdraw()
        live_dlg._on_close = MagicMock(side_effect=RuntimeError("teardown failed"))
        app._xuat_cleanup_dialog = live_dlg
        try:
            self.assertFalse(app._close_existing_xuat_cleanup_dialog())
            self.assertIs(app._xuat_cleanup_dialog, live_dlg)
            self.assertTrue(live_dlg.winfo_exists())
            app.logger.error.assert_called()
        finally:
            if live_dlg.winfo_exists():
                live_dlg.destroy()

        # (b) Already-destroyed Toplevel (tk.TclError) -> safely clears ref
        app._xuat_cleanup_dialog = live_dlg
        self.assertTrue(app._close_existing_xuat_cleanup_dialog())
        self.assertIsNone(app._xuat_cleanup_dialog)

        # (c) Real XuatCleanupDialog._on_close(interactive=False) destroys cleanly & tolerates repeated call
        with patch.object(misora.XuatCleanupDialog, "_start_async_scan"):
            dlg = misora.XuatCleanupDialog(app, None, None, xuat_roots=[])
            dlg.withdraw()
        app._xuat_cleanup_dialog = dlg
        self.assertTrue(app._close_existing_xuat_cleanup_dialog())
        self.assertIsNone(app._xuat_cleanup_dialog)
        self.assertFalse(dlg.winfo_exists())
        dlg._on_close(interactive=False)


if __name__ == "__main__":
    unittest.main()
