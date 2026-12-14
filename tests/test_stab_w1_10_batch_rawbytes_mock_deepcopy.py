#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
STAB-W1-10 Regression Suite — Zero Tk Roots / Zero GDI Handles
===============================================================
Covers:
  - MAP-017: BatchTranslateDialog document-identity guard, UID re-resolution, lock/staleness
             skip, multi-segment BoxEditDelta undo parity, _modified_box_uids, partial-apply
             dirty/open_documents sync, A->B->A bounce view refresh, destroy() teardown,
             live speaker/whitespace preservation, and undo_journal.record() AST rollback.
  - MAP-021: core/bundle_io._get_raw_bytes & save_bundle_story fail-closed verification.
  - MAP-027: Production mock-branch removal in core/text_encoding.write_atomic_encoded.
  - MAP-035: Box.__deepcopy__ isolation guard + BoxSnapshot / clone_boxes independence.
"""

import ast
import copy
import inspect
import queue
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

import misora  # noqa: E402
from core import bundle_io, text_encoding  # noqa: E402
from core.mtl_engine import MTLConfig  # noqa: E402
from core.story_ast import BoxSnapshot, Record, StoryDocument  # noqa: E402
from core.undo_journal import MasterUndoJournal  # noqa: E402


class _FakeLogger:
    def __init__(self):
        self.warnings = []
        self.exceptions = []

    def warning(self, category, message):
        self.warnings.append((category, message))

    def exception(self, message, exc=None):
        self.exceptions.append((message, exc))


class _FakeProgress:
    def __init__(self):
        self.data = {"maximum": 0, "value": 0}

    def config(self, **kwargs):
        self.data.update(kwargs)

    def __getitem__(self, key):
        return self.data[key]


class TestStabW110BatchRawbytesMockDeepcopy(unittest.TestCase):
    """Isolated zero-GDI regression suite for MAP-017, MAP-021, MAP-027, MAP-035."""

    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="misora_w1_10_"))

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    @staticmethod
    def _make_doc(texts):
        recs = [Record(cmd_id=0, cmd_name="title", args=["Title"])]
        for idx, item in enumerate(texts):
            if idx > 0:
                recs.append(Record(cmd_id=10, cmd_name="touch", args=[]))
            if isinstance(item, list):
                for seg_txt in item:
                    recs.append(Record(cmd_id=6, cmd_name="print", args=["Pecorine", seg_txt]))
            else:
                recs.append(Record(cmd_id=6, cmd_name="print", args=["Pecorine", item]))
        return StoryDocument(recs)

    @staticmethod
    def _make_batch_app_and_dialog(doc, file_path):
        app = SimpleNamespace()
        app.current_doc = doc
        app.current_file_path = file_path
        app.current_box_idx = 0
        app.is_dirty = False
        app.open_documents = {}
        if file_path is not None:
            app.open_documents[file_path] = {
                "doc": doc,
                "dirty": False,
                "modified_box_uids": set(),
            }
        # This isolated provider/undo harness has no cache discovery service.
        app.mtl_config = MTLConfig(active_engine="Google", use_xuat_cache=False)
        app.xuat_entries = None
        app.undo_journal = MasterUndoJournal()
        app.logger = _FakeLogger()
        app.locked_indices = set()
        app.is_box_locked = lambda idx: idx in app.locked_indices
        app._modified_boxes = set()
        app._modified_box_uids = set()
        app.dirty_marks = []
        app.dirty_state_changes = 0
        app.view_updates = 0
        app.toasts = []
        app.flush_calls = 0

        def _find_open_doc_key(fp):
            norm = misora.MisoraApp._norm_meta_path_key(fp)
            for k in app.open_documents:
                if misora.MisoraApp._norm_meta_path_key(k) == norm:
                    return k
            return None

        def _flush_qe(sync_from_widget=True):
            app.flush_calls += 1
            return True

        def _mark_dirty(fp):
            app.dirty_marks.append(fp)
            k = _find_open_doc_key(fp)
            if k is not None:
                app.open_documents[k]["dirty"] = True
            if app.current_file_path and misora.MisoraApp._norm_meta_path_key(app.current_file_path) == misora.MisoraApp._norm_meta_path_key(fp):
                app.is_dirty = True

        def _dirty_changed():
            app.dirty_state_changes += 1
            if app.current_file_path:
                k = _find_open_doc_key(app.current_file_path)
                if k is not None:
                    app.is_dirty = bool(app.open_documents[k].get("dirty", False))

        def _update_views():
            app.view_updates += 1

        def _show_toast(msg):
            app.toasts.append(msg)

        app._find_open_doc_key = _find_open_doc_key
        app._flush_quick_edit_session = _flush_qe
        app._mark_document_dirty = _mark_dirty
        app._dirty_state_changed = _dirty_changed
        app._update_views = _update_views
        app.show_toast = _show_toast

        dlg = misora.BatchTranslateDialog.__new__(misora.BatchTranslateDialog)
        dlg.app = app
        dlg._cancelled = False
        dlg._is_running = False
        dlg._batch_open = False
        dlg._close_requested = False
        dlg._poll_job = None
        dlg._target_doc = None
        dlg._target_doc_id = None
        dlg._target_file_path = None
        dlg._target_norm_path = ""
        dlg._applied_count = 0
        dlg._aborted_doc_mismatch = False
        dlg.worker_queue = queue.Queue()
        dlg.var_engine = SimpleNamespace(get=lambda: "Google")
        dlg.var_scope = SimpleNamespace(get=lambda: "all")
        dlg.var_delay = SimpleNamespace(get=lambda: 0.0)
        dlg.btn_start = SimpleNamespace(config=lambda **_kw: None)
        dlg.progress = _FakeProgress()
        dlg.lbl_status = SimpleNamespace(
            text="",
            config=lambda **kw: setattr(dlg.lbl_status, "text", kw.get("text", dlg.lbl_status.text)),
        )
        dlg.winfo_exists = lambda: True
        dlg.after = lambda _ms, _fn: "poll_job_1"
        dlg.after_cancel = lambda _job: None
        dlg.grab_release = lambda: None

        return app, dlg

    # ------------------------------------------------------------------
    # MAP-017 Test 1: Doc switch/close, partial apply, A->B->A, destroy
    # ------------------------------------------------------------------
    def test_01_map017_batch_doc_switch_partial_bounce_and_destroy(self):
        path_a = self.tmp_dir / "doc_a.unity3d"
        path_b = self.tmp_dir / "doc_b.unity3d"
        doc_a = self._make_doc(["Orig A1", "Orig A2"])
        doc_b = self._make_doc(["Orig B1", "Orig B2"])
        app, dlg = self._make_batch_app_and_dialog(doc_a, path_a)
        app.open_documents[path_b] = {"doc": doc_b, "dirty": False, "modified_box_uids": set()}

        end_calls = []
        orig_end = app.undo_journal.end_batch

        def spy_end():
            end_calls.append(1)
            return orig_end()

        class _InlineThread:
            def __init__(self, target, daemon=True):
                self._target = target

            def start(self):
                self._target()

        with patch.object(app.undo_journal, "end_batch", side_effect=spy_end), \
             patch("misora.MTLEngine.translate", side_effect=lambda tx, **_kw: f"EN:{tx}"), \
             patch("misora.threading.Thread", _InlineThread):
            dlg._start_batch()
            app.current_doc = doc_b
            app.current_file_path = path_b
            dlg._poll_worker_queue()

        # Doc B and Doc A must both remain untouched
        self.assertEqual(doc_b.boxes[0].clean_text, "Orig B1")
        self.assertEqual(doc_b.boxes[1].clean_text, "Orig B2")
        self.assertEqual(doc_a.boxes[0].clean_text, "Orig A1")
        self.assertEqual(doc_a.boxes[1].clean_text, "Orig A2")
        self.assertTrue(dlg._aborted_doc_mismatch)
        self.assertTrue(dlg._cancelled)
        self.assertFalse(dlg._batch_open)
        self.assertFalse(dlg._is_running)
        self.assertEqual(len(end_calls), 1, "end_batch() must be called strictly once (BUG-14)")
        self.assertTrue(any("active document changed" in msg for _c, msg in app.logger.warnings))
        self.assertEqual(app.dirty_marks, [], "Switched-to Doc B must never be marked dirty")
        self.assertFalse(app.open_documents[path_b]["dirty"])
        self.assertEqual(app.dirty_state_changes, 0)
        self.assertEqual(app.view_updates, 0)

        # Case 2: Zero applied mutations on still-active clean Doc A (e.g. all boxes error) -> no false-dirty
        app2, dlg2 = self._make_batch_app_and_dialog(doc_a, path_a)
        with patch("misora.MTLEngine.translate", side_effect=RuntimeError("API down")), \
             patch("misora.threading.Thread", _InlineThread):
            dlg2._start_batch()
            dlg2._poll_worker_queue()

        self.assertEqual(dlg2._applied_count, 0)
        self.assertEqual(app2.dirty_marks, [], "Doc A must stay clean when _applied_count == 0")
        self.assertEqual(app2.dirty_state_changes, 0)
        self.assertEqual(app2.view_updates, 0)

        # Case 3: Closing active document (current_doc = None) mid-flight aborts cleanly
        app3, dlg3 = self._make_batch_app_and_dialog(doc_a, path_a)
        with patch("misora.MTLEngine.translate", side_effect=lambda tx, **_kw: f"EN:{tx}"), \
             patch("misora.threading.Thread", _InlineThread):
            dlg3._start_batch()
            app3.current_doc = None
            app3.current_file_path = None
            dlg3._poll_worker_queue()

        self.assertTrue(dlg3._aborted_doc_mismatch)
        self.assertEqual(app3.dirty_marks, [])
        self.assertEqual(doc_a.boxes[0].clean_text, "Orig A1")

        # Case 4 (Override 1a): Partial apply on Doc A -> switch to Doc B -> remaining box & done
        doc_a4 = self._make_doc(["Orig A1", "Orig A2"])
        uid_a0 = misora._get_box_uid(doc_a4.boxes[0])
        app4, dlg4 = self._make_batch_app_and_dialog(doc_a4, path_a)
        app4.open_documents[path_b] = {"doc": doc_b, "dirty": False, "modified_box_uids": set()}

        with patch("misora.MTLEngine.translate", side_effect=lambda tx, **_kw: f"EN:{tx}"), \
             patch("misora.threading.Thread", _InlineThread):
            dlg4._start_batch()
            all_msgs = []
            while not dlg4.worker_queue.empty():
                all_msgs.append(dlg4.worker_queue.get_nowait())

        # Deliver only first progress msg while Doc A is active
        dlg4.worker_queue.put(all_msgs[0])
        dlg4._poll_worker_queue()
        self.assertEqual(doc_a4.boxes[0].clean_text, "EN:Orig A1")
        self.assertTrue(app4.open_documents[path_a]["dirty"])
        self.assertIn(uid_a0, app4.open_documents[path_a]["modified_box_uids"])

        # Switch to clean Doc B before second box & done arrive
        app4.current_doc = doc_b
        app4.current_file_path = path_b
        app4.is_dirty = False
        app4.view_updates = 0
        for m in all_msgs[1:]:
            dlg4.worker_queue.put(m)
        dlg4._poll_worker_queue()

        self.assertTrue(app4.open_documents[path_a]["dirty"])
        self.assertFalse(app4.open_documents[path_b]["dirty"])
        self.assertFalse(app4.is_dirty, "Active clean Doc B must stay clean")
        self.assertEqual(doc_b.boxes[0].clean_text, "Orig B1")
        self.assertEqual(doc_a4.boxes[1].clean_text, "Orig A2")
        self.assertEqual(app4.view_updates, 0, "Must not refresh views onto Doc B")

        # Case 5 (Override 1b): Doc A -> Doc B -> Doc A bounce still refreshes Doc A views at done
        doc_a5 = self._make_doc(["Orig A1", "Orig A2"])
        app5, dlg5 = self._make_batch_app_and_dialog(doc_a5, path_a)
        app5.open_documents[path_b] = {"doc": doc_b, "dirty": False, "modified_box_uids": set()}
        with patch("misora.MTLEngine.translate", side_effect=lambda tx, **_kw: f"EN:{tx}"), \
             patch("misora.threading.Thread", _InlineThread):
            dlg5._start_batch()
            msgs5 = []
            while not dlg5.worker_queue.empty():
                msgs5.append(dlg5.worker_queue.get_nowait())

        dlg5.worker_queue.put(msgs5[0])
        dlg5._poll_worker_queue()
        app5.current_doc = doc_b
        app5.current_file_path = path_b
        dlg5.worker_queue.put(msgs5[1])
        dlg5._poll_worker_queue()
        self.assertTrue(dlg5._aborted_doc_mismatch)

        # Bounce back to Doc A before done arrives
        app5.current_doc = doc_a5
        app5.current_file_path = path_a
        app5.view_updates = 0
        dlg5.worker_queue.put(msgs5[2])
        dlg5._poll_worker_queue()
        self.assertEqual(app5.view_updates, 1, "Doc A->B->A bounce must still refresh Doc A views")
        self.assertTrue(app5.open_documents[path_a]["dirty"])

        # Case 6 (Override 3): Forced destroy() while running cancels & closes undo batch cleanly
        app6, dlg6 = self._make_batch_app_and_dialog(doc_a, path_a)
        app6.undo_journal.begin_batch("Forced destroy test", file_path=str(path_a))
        dlg6._is_running = True
        dlg6._batch_open = True
        dlg6._target_doc = doc_a
        with patch.object(misora.tk.Toplevel, "destroy", lambda _self: None):
            dlg6.destroy()
        self.assertTrue(dlg6._cancelled)
        self.assertFalse(dlg6._is_running)
        self.assertFalse(dlg6._batch_open)
        self.assertIsNone(app6.undo_journal._batch)

    # ------------------------------------------------------------------
    # MAP-017 Test 2: UID resolution, live speaker/ws, record rollback
    # ------------------------------------------------------------------
    def test_02_map017_uid_resolution_live_speaker_multiseg_and_rollback(self):
        path = self.tmp_dir / "multi.unity3d"
        doc = self._make_doc([["Seg1", "Seg2"], "Box1", "Box2", "Box3", "  Orig WS  "])
        uid_b0 = misora._get_box_uid(doc.boxes[0])
        uid_b1 = misora._get_box_uid(doc.boxes[1])
        uid_b2 = misora._get_box_uid(doc.boxes[2])
        uid_b3 = misora._get_box_uid(doc.boxes[3])
        uid_b4 = misora._get_box_uid(doc.boxes[4])
        app, dlg = self._make_batch_app_and_dialog(doc, path)

        class _InlineThread:
            def __init__(self, target, daemon=True):
                self._target = target

            def start(self):
                self._target()

        with patch("misora.MTLEngine.translate", side_effect=lambda tx, **_kw: f"TR:{tx}"), \
             patch("misora.threading.Thread", _InlineThread):
            dlg._start_batch()

        # Mutate document structure & state while messages are queued in flight:
        # 1) Insert a new box at index 0 so old Box 0..4 shift to indices 1..5
        doc.insert_box(0, BoxSnapshot(speaker="Kokkoro", voice_cue="", kind="print", seg_texts=["Inserted"]))
        # 2) Lock shifted orig Box 1 (now index 2)
        app.locked_indices.add(2)
        # 3) Edit shifted orig Box 2 (now index 3) in-flight -> stale pre_src_hash
        doc.inject_box(3, "Pecorine", "Edited in flight")
        # 4) Rename speaker on shifted orig Box 4 (now index 5) in-flight without changing clean_text
        doc.inject_box(5, "Kokkoro", "  Orig WS  ")

        # 5) Force undo_journal.record() to raise ONLY for orig Box 3 (now index 4) -> must rollback AST!
        orig_record = app.undo_journal.record

        def flaky_record(delta, *args, **kwargs):
            if getattr(delta, "box_uid", None) == uid_b3:
                raise RuntimeError("Simulated journal record failure")
            return orig_record(delta, *args, **kwargs)

        with patch.object(app.undo_journal, "record", side_effect=flaky_record):
            dlg._poll_worker_queue()

        # Shifted orig Box 0 (now index 1) translated accurately at resolved_idx=1
        self.assertEqual(doc.boxes[1].clean_text, "TR:Seg1Seg2")
        self.assertIn(1, app._modified_boxes)
        self.assertIn(uid_b0, app._modified_box_uids)

        # Locked shifted orig Box 1 (index 2) & stale shifted orig Box 2 (index 3) preserved
        self.assertEqual(doc.boxes[2].clean_text, "Box1")
        self.assertNotIn(uid_b1, app._modified_box_uids)
        self.assertEqual(doc.boxes[3].clean_text, "Edited in flight")
        self.assertNotIn(uid_b2, app._modified_box_uids)

        # record() failure on index 4 rolled back AST to "Box3" and logged exception cleanly
        self.assertEqual(doc.boxes[4].clean_text, "Box3")
        self.assertNotIn(uid_b3, app._modified_box_uids)
        self.assertEqual(len(app.logger.exceptions), 1)

        # Shifted orig Box 4 (index 5) preserved live speaker "Kokkoro" & whitespace "  Orig WS  "
        self.assertEqual(doc.boxes[5].speaker, "Kokkoro")
        self.assertEqual(doc.boxes[5].clean_text, "TR:Orig WS")
        self.assertIn(uid_b4, app._modified_box_uids)

        self.assertFalse(dlg._is_running)
        self.assertFalse(dlg._batch_open)
        self.assertEqual(dlg._applied_count, 2)

        # Verify Undo restores live speaker & whitespace AND multi-segment BoxEditDelta parity
        op = app.undo_journal.pop_undo(path)
        self.assertIsNotNone(op)
        self.assertEqual(len(op.deltas), 2)
        d_b0, d_b4 = op.deltas[0], op.deltas[1]
        self.assertEqual(d_b0.box_index, 1)
        self.assertEqual(d_b0.box_uid, uid_b0)
        self.assertEqual(d_b0.old_seg_texts, ["Seg1", "Seg2"])
        self.assertEqual(len(d_b0.new_seg_texts), 2)
        self.assertEqual(d_b4.old_speaker, "Kokkoro")
        self.assertEqual(d_b4.old_text, "  Orig WS  ")

        doc.inject_box(d_b0.box_index, d_b0.old_speaker, d_b0.old_text, seg_texts=d_b0.old_seg_texts)
        self.assertEqual([s.text for s in doc.boxes[1].segs], ["Seg1", "Seg2"])

    # ------------------------------------------------------------------
    # MAP-021 Test 3: _get_raw_bytes & save_bundle_story fail-closed
    # ------------------------------------------------------------------
    def test_03_map021_get_raw_bytes_and_save_bundle_fail_closed(self):
        # 1) Raising get_raw_data() must raise BundleIOError immediately (even if raw_data exists!)
        class _RaisingGetter:
            path_id = 99
            raw_data = b"stale_should_never_be_used"

            def get_raw_data(self):
                raise OSError("corrupt stream")

        with self.assertRaises(bundle_io.BundleIOError):
            bundle_io._get_raw_bytes(_RaisingGetter())

        # 2) Non-bytes returns from get_raw_data() / raw_data must raise BundleIOError
        for bad_val in (None, 5, "abc", MagicMock()):
            obj = SimpleNamespace(path_id=10, get_raw_data=lambda v=bad_val: v)
            with self.assertRaises(bundle_io.BundleIOError):
                bundle_io._get_raw_bytes(obj)

        obj_bad_raw_attr = SimpleNamespace(path_id=11, raw_data="not_bytes")
        with self.assertRaises(bundle_io.BundleIOError):
            bundle_io._get_raw_bytes(obj_bad_raw_attr)

        # 3) Missing both accessors must raise BundleIOError
        with self.assertRaises(bundle_io.BundleIOError):
            bundle_io._get_raw_bytes(SimpleNamespace(path_id=12))

        # 4) Genuine empty b"", bytearray, and memoryview must all succeed cleanly
        empty_obj = SimpleNamespace(path_id=13, get_raw_data=lambda: b"")
        self.assertEqual(bundle_io._get_raw_bytes(empty_obj), b"")
        ba_obj = SimpleNamespace(path_id=14, get_raw_data=lambda: bytearray(b"ok_ba"))
        self.assertEqual(bundle_io._get_raw_bytes(ba_obj), b"ok_ba")
        mv_obj = SimpleNamespace(path_id=15, get_raw_data=lambda: memoryview(b"ok_mv"))
        self.assertEqual(bundle_io._get_raw_bytes(mv_obj), b"ok_mv")

        # 5) End-to-end save_bundle_story fail-closed checks
        class _MockAsset:
            def __init__(self, path_id, type_name, raw_bytes, name="asset", get_fn=None):
                self.path_id = path_id
                self.type = SimpleNamespace(name=type_name)
                self.assets_file = SimpleNamespace(name="archive")
                self._data = SimpleNamespace(m_Name=name, m_Script=raw_bytes, save=lambda: None)
                self._raw = raw_bytes
                if get_fn is not None:
                    self.get_raw_data = get_fn
                else:
                    self.get_raw_data = lambda: self._raw

            def read(self):
                return self._data

        doc = self._make_doc(["Modified line"])
        orig_bin = self._make_doc(["Orig line"]).to_binary()
        target_obj = _MockAsset(1, "TextAsset", orig_bin, name="storydata_1")
        out_path = self.tmp_dir / "bundle.unity3d"
        out_path.write_bytes(b"ORIGINAL_BUNDLE_CONTENT")

        # (a) Pre-save failing non-target raises BundleIOError and preserves file & _is_saving=False
        env_pre_fail = SimpleNamespace(
            objects=[target_obj, _MockAsset(2, "MonoBehaviour", b"x", get_fn=lambda: (_ for _ in ()).throw(RuntimeError("boom")))],
            file=SimpleNamespace(save=lambda **_kw: b"rep"),
        )
        with self.assertRaises(bundle_io.BundleIOError):
            bundle_io.save_bundle_story(env_pre_fail, target_obj, doc, out_path)
        self.assertEqual(out_path.read_bytes(), b"ORIGINAL_BUNDLE_CONTENT")
        self.assertFalse(bundle_io._is_saving)

        # (b) Post-save non-target returning None raises BundleIOError and preserves original
        env_ok = SimpleNamespace(
            objects=[target_obj, _MockAsset(2, "MonoBehaviour", b"valid")],
            file=SimpleNamespace(save=lambda **_kw: b"REPACKED"),
        )
        check_env_bad = SimpleNamespace(
            objects=[
                _MockAsset(1, "TextAsset", doc.to_binary(), name="storydata_1"),
                _MockAsset(2, "MonoBehaviour", b"valid", get_fn=lambda: None),
            ]
        )
        with patch("core.bundle_io.get_unitypy") as mock_upy:
            mock_upy.return_value.load.return_value = check_env_bad
            with self.assertRaises(bundle_io.BundleIOError):
                bundle_io.save_bundle_story(env_ok, target_obj, doc, out_path)
        self.assertEqual(out_path.read_bytes(), b"ORIGINAL_BUNDLE_CONTENT")
        self.assertFalse(bundle_io._is_saving)

        # (c) Genuinely empty b"" non-target object succeeds cleanly
        env_empty_ok = SimpleNamespace(
            objects=[target_obj, _MockAsset(2, "MonoBehaviour", b"")],
            file=SimpleNamespace(save=lambda **_kw: b"REPACKED_EMPTY_OK"),
        )
        check_env_empty_ok = SimpleNamespace(
            objects=[
                _MockAsset(1, "TextAsset", doc.to_binary(), name="storydata_1"),
                _MockAsset(2, "MonoBehaviour", b""),
            ]
        )
        with patch("core.bundle_io.get_unitypy") as mock_upy:
            mock_upy.return_value.load.return_value = check_env_empty_ok
            size = bundle_io.save_bundle_story(env_empty_ok, target_obj, doc, out_path)
        self.assertEqual(size, len(b"REPACKED_EMPTY_OK"))
        self.assertEqual(out_path.read_bytes(), b"REPACKED_EMPTY_OK")

    # ------------------------------------------------------------------
    # MAP-027 Test 4: No mock-name branch in text_encoding + write_bytes fail
    # ------------------------------------------------------------------
    def test_04_map027_no_mock_branch_in_text_encoding_and_write_bytes_failure(self):
        src = inspect.getsource(text_encoding.write_atomic_encoded)
        self.assertNotIn("_mock_name", src)
        self.assertNotIn("write_text", src)

        tree = ast.parse(src)
        attr_names = {
            node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)
        }
        self.assertNotIn("_mock_name", attr_names)
        self.assertNotIn("write_text", attr_names)

        # Confirm write_text mock is never triggered during real write_atomic_encoded
        safe_target = self.tmp_dir / "safe.txt"
        with patch.object(Path, "write_text", side_effect=AssertionError("must not be called")):
            text_encoding.write_atomic_encoded(safe_target, "SAFE")
        self.assertEqual(safe_target.read_bytes(), b"SAFE")

        target = self.tmp_dir / "sample.txt"
        target.write_bytes(b"ORIGINAL_BYTES")

        with patch.object(Path, "write_bytes", side_effect=OSError("Disk full")):
            with self.assertRaises(OSError):
                text_encoding.write_atomic_encoded(target, "NEW_CONTENT")

        self.assertEqual(target.read_bytes(), b"ORIGINAL_BYTES")
        leftover_tmps = list(self.tmp_dir.glob("*.tmp"))
        self.assertEqual(leftover_tmps, [], "No orphaned .tmp files may remain after write_bytes failure")

    # ------------------------------------------------------------------
    # MAP-035 Test 5: Box.__deepcopy__ isolation guard & BoxSnapshot/clone
    # ------------------------------------------------------------------
    def test_05_map035_box_deepcopy_isolation_guard(self):
        doc = StoryDocument([
            Record(cmd_id=9, cmd_name="voice", args=["vo_001"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Part 1"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Part 2"]),
        ])
        orig_box = doc.boxes[0]

        with self.assertRaises(TypeError) as ctx:
            copy.deepcopy(orig_box)
        self.assertIn("BoxSnapshot", str(ctx.exception))

        # Memo propagation: deepcopying container or StoryDocument holding Box also raises TypeError
        with self.assertRaises(TypeError):
            copy.deepcopy([orig_box])
        with self.assertRaises(TypeError):
            copy.deepcopy(doc)

        snap_from_method = orig_box.snapshot()
        snap_from_cls = BoxSnapshot.from_box(orig_box)
        self.assertEqual(snap_from_method.seg_texts, ["Part 1", "Part 2"])
        self.assertEqual(snap_from_cls.seg_texts, ["Part 1", "Part 2"])

        # Mutating snapshot list must not affect orig_box or snap_from_cls
        snap_from_method.seg_texts[0] = "Mutated Snap"
        self.assertEqual([s.text for s in orig_box.segs], ["Part 1", "Part 2"])
        self.assertEqual(snap_from_cls.seg_texts, ["Part 1", "Part 2"])

        # StoryDocument.clone_boxes([0], 0) allocates distinct UIDs with independent Record.args
        cloned = doc.clone_boxes([0], 0)
        self.assertEqual(len(cloned), 1)
        self.assertEqual(len(doc.boxes), 2)
        self.assertNotEqual(cloned[0].uid, orig_box.uid)
        self.assertIsNot(orig_box.segs[0].record.args, doc.boxes[1].segs[0].record.args)
        self.assertEqual([s.text for s in cloned[0].segs], ["Part 1", "Part 2"])

        doc.inject_box(1, "Kokkoro", "Replaced", seg_texts=["New 1", "New 2"])
        self.assertEqual(doc.boxes[0].speaker, "Pecorine")
        self.assertEqual([s.text for s in doc.boxes[0].segs], ["Part 1", "Part 2"])
        self.assertEqual(doc.boxes[1].speaker, "Kokkoro")
        self.assertEqual([s.text for s in doc.boxes[1].segs], ["New 1", "New 2"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
