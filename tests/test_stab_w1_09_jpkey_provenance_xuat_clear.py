import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import misora
from core.story_ast import BoxSnapshot, Record, StoryDocument
from core.undo_journal import DocumentRecordsDelta, MasterUndoJournal
from core.xunity_sync import BatchSyncResult, XUnitySyncManager


class _DummyVar:
    def __init__(self, value=False):
        self._val = value

    def get(self):
        return self._val

    def set(self, value):
        self._val = value


class _DummyLabel:
    def __init__(self, text=""):
        self._text = text

    def winfo_exists(self):
        return True

    def cget(self, key):
        if key == "text":
            return self._text
        return ""

    def config(self, **kwargs):
        if "text" in kwargs:
            self._text = kwargs["text"]


class _DummyText:
    def __init__(self, text=""):
        self._text = text

    def winfo_exists(self):
        return True

    def get(self, *_args):
        return self._text

    def cget(self, _key):
        return "normal"

    def tag_ranges(self, _tag):
        return ()

    def index(self, _pos):
        return "1.0"


class _DummyLogger:
    def __init__(self):
        self.infos = []
        self.warnings = []
        self.errors = []

    def info(self, cat, msg):
        self.infos.append((cat, msg))

    def warning(self, cat, msg):
        self.warnings.append((cat, msg))

    def error(self, cat, msg):
        self.errors.append((cat, msg))

    def exception(self, msg, exc=None):
        self.errors.append(("Exception", f"{msg} {exc}"))


class TestStabW109JpKeyProvenanceXuatClear(unittest.TestCase):
    """Zero-GDI tests for STAB-W1-09 (MAP-025/026/028/029/030/031/060)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _make_app(self) -> misora.MisoraApp:
        app = misora.MisoraApp.__new__(misora.MisoraApp)
        app.tk = SimpleNamespace()
        app._w = "."
        app.children = {}
        app._tclCommands = set()
        app.logger = _DummyLogger()
        app.sync_manager = XUnitySyncManager()
        app.undo_journal = MasterUndoJournal()
        app.open_documents = {}
        app.recent_files = []
        app.current_file_path = None
        app.current_doc = None
        app.current_unity_env = None
        app.current_text_obj = None
        app.is_bundle_file = False
        app.is_dirty = False
        app.current_box_idx = 0
        app.is_box0_active = False
        app._plain_text_content = ""
        app._locked_boxes = set()
        app._locked_box_uids = set()
        app._modified_boxes = set()
        app._modified_box_uids = set()
        app._selected_boxes = set()
        app._original_box_texts = {}
        app._original_jp_by_uid = {}
        app._original_metadata_by_path = {}
        app._saved_state_checkpoints = {}
        app._box_clipboard = None
        app._box_clipboard_text = None
        app._box_clipboard_jp_keys = None
        app._clipboard_text = ""
        app.var_sync_xuat = _DummyVar(False)
        app.var_continuous_view = _DummyVar(False)
        app.var_preview_compiled = _DummyVar(False)
        app.speaker_var = _DummyVar("")
        app.xuat_search_roots = []
        app.lbl_status = _DummyLabel("Ready")
        app.txt_dialogue = _DummyText("")
        app.txt_continuous = _DummyText("")
        app.txt_raw = _DummyText("")
        app.title = lambda *_a, **_kw: None
        app.show_toast = lambda *_a, **_kw: None
        app.set_status = lambda msg, **_kw: app.lbl_status.config(text=msg)
        app._flush_active_widget = lambda: True
        app._flush_quick_edit_session = lambda: None
        app._commit_widget_edit = lambda: None
        app._exit_raw_edit_mode = lambda **_kw: None
        app._cancel_mtl_all_batch = lambda: None
        app._update_views = lambda: None
        app._sync_clean_view_to_current_box = lambda: None
        app._dirty_state_changed = lambda: None
        app._refresh_opened_files_list = lambda: None
        app._get_backup_dir = lambda: None
        app._handle_stale_disk_diverged_before_save = lambda *_a, **_kw: (True, False)
        app._record_saved_checkpoint = lambda *_a, **_kw: None
        app.safe_clipboard_set = lambda text: setattr(app, "_clipboard_text", text)
        app.safe_clipboard_get = lambda: app._clipboard_text
        return app

    def _write_v2(self, name: str, records) -> Path:
        doc = StoryDocument(records)
        p = self.tmp_dir / name
        p.write_text(doc.to_v2_text(), encoding="utf-8")
        return p

    def test_01_internal_copy_paste_insert_provenance_and_caret_modified_uids(self):
        app = self._make_app()
        p = self._write_v2("s01.v2.txt", [
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "日本語A"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "日本語B"]),
        ])
        app.open_file(p)
        u0 = misora._get_box_uid(app.current_doc.boxes[0])
        app.current_doc.inject_box(0, "Pecorine", "English A")
        # Override 3: prior edit in _modified_boxes={0} with empty _modified_box_uids survives structural ops
        app._modified_boxes = {0}
        app._modified_box_uids = set()
        app.current_box_idx = 0
        app._selected_boxes = {0}
        app.on_box_copy()

        # Paste Insert after box 1
        app._selected_boxes = set()
        app.current_box_idx = 1
        app.on_box_paste(confirm=False, mode="insert")
        self.assertEqual(len(app.current_doc.boxes), 3)
        pasted_uid = misora._get_box_uid(app.current_doc.boxes[2])
        self.assertNotEqual(pasted_uid, u0)
        self.assertEqual(app._original_jp_by_uid.get(pasted_uid), "日本語A")
        self.assertEqual(app.sync_manager.get_jp_key(pasted_uid), "日本語A")
        self.assertEqual(app.open_documents[p.resolve()]["original_jp_by_uid"].get(pasted_uid), "日本語A")
        self.assertIn(u0, app._modified_box_uids)
        self.assertIn(0, app._modified_boxes)
        self.assertIn(pasted_uid, app._modified_box_uids)
        self.assertIn(2, app._modified_boxes)

        # on_box_new adds to _modified_box_uids without registering JP key
        app.current_box_idx = 2
        app.on_box_new()
        new_uid = misora._get_box_uid(app.current_doc.boxes[3])
        self.assertIn(new_uid, app._modified_box_uids)
        self.assertNotIn(new_uid, app._original_jp_by_uid)
        self.assertFalse(app.sync_manager.has_jp_key(new_uid))

        # _on_card_paste_caret overflow adds both mutated & overflow UIDs without JP key
        app._clipboard_text = "Part1\n\n\nOverflowPart"
        txt = _DummyText("Base")
        app._on_card_paste_caret(3, txt)
        self.assertEqual(len(app.current_doc.boxes), 5)
        ov_uid = misora._get_box_uid(app.current_doc.boxes[4])
        self.assertIn(ov_uid, app._modified_box_uids)
        self.assertFalse(app.sync_manager.has_jp_key(ov_uid))
        self.assertIn(u0, app._modified_box_uids)

    def test_02_multicycle_cut_undo_redo_undo_provenance_and_unregister(self):
        app = self._make_app()
        p = self._write_v2("s02.v2.txt", [
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "元セリフ1"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "元セリフ2"]),
        ])
        app.open_file(p)
        u0 = misora._get_box_uid(app.current_doc.boxes[0])
        app.current_doc.inject_box(0, "Pecorine", "Translated 1")
        app._modified_box_uids.add(u0)
        app._selected_boxes = {0}
        app.on_box_cut()

        self.assertEqual(len(app.current_doc.boxes), 1)
        self.assertNotIn(u0, app._original_jp_by_uid)
        self.assertNotIn(u0, app._modified_box_uids)
        self.assertFalse(app.sync_manager.has_jp_key(u0))

        # Cycle 1 Undo
        app.on_undo()
        self.assertEqual(len(app.current_doc.boxes), 2)
        u_undo1 = misora._get_box_uid(app.current_doc.boxes[0])
        self.assertEqual(app._original_jp_by_uid.get(u_undo1), "元セリフ1")
        self.assertEqual(app.sync_manager.get_jp_key(u_undo1), "元セリフ1")

        # Cycle 1 Redo
        app.on_redo()
        self.assertEqual(len(app.current_doc.boxes), 1)
        self.assertNotIn(u_undo1, app._original_jp_by_uid)
        self.assertFalse(app.sync_manager.has_jp_key(u_undo1))

        # Cycle 2 Undo
        app.on_undo()
        self.assertEqual(len(app.current_doc.boxes), 2)
        u_undo2 = misora._get_box_uid(app.current_doc.boxes[0])
        self.assertEqual(app._original_jp_by_uid.get(u_undo2), "元セリフ1")
        self.assertEqual(app.sync_manager.get_jp_key(u_undo2), "元セリフ1")

    def test_03_antipoisoning_external_clipboard_cache_hit_and_empty_save(self):
        app = self._make_app()
        p1 = self._write_v2("s03a.v2.txt", [
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "日本語1"]),
        ])
        p2 = self._write_v2("s03b.v2.txt", [
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "日本語2"]),
        ])
        app.open_file(p1)
        app.on_box_new()
        app.current_doc.inject_box(1, "Pecorine", "BrandNewEnglish")
        new_uid = misora._get_box_uid(app.current_doc.boxes[1])

        # External clipboard paste must NOT register English text as JP key
        app._clipboard_text = "@@Pecorine\nExternalEnglish\n"
        app.current_box_idx = 1
        app.on_box_paste(confirm=False, mode="insert")
        ext_uid = misora._get_box_uid(app.current_doc.boxes[2])
        self.assertNotIn(ext_uid, app._original_jp_by_uid)
        self.assertFalse(app.sync_manager.has_jp_key(ext_uid))

        # Tab switch away & cache-hit back must NOT backfill missing UIDs
        app.open_file(p2)
        app.open_file(p1)
        self.assertNotIn(new_uid, app._original_jp_by_uid)
        self.assertNotIn(ext_uid, app._original_jp_by_uid)
        self.assertFalse(app.sync_manager.has_jp_key(new_uid))
        self.assertFalse(app.sync_manager.has_jp_key(ext_uid))

        # on_save with intentionally empty _original_jp_by_uid == {} must NOT poison
        xuat_dir = self.tmp_dir / "Translation" / "en" / "Text"
        xuat_dir.mkdir(parents=True, exist_ok=True)
        app.var_sync_xuat.set(True)
        app.xuat_search_roots = [xuat_dir]
        app._original_jp_by_uid = {}
        app.sync_manager.clear_jp_keys()
        self.assertTrue(app.on_save())
        self.assertEqual(app._original_jp_by_uid, {})
        self.assertEqual(app.sync_manager.jp_source_cache, {})

    def test_04_paste_replace_provenance_unregister_and_rollback_safety(self):
        app = self._make_app()
        p = self._write_v2("s04.v2.txt", [
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "JP_SRC"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "JP_DEST1"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Kyaru", "JP_DEST2"]),
        ])
        app.open_file(p)
        dest1_old_uid = misora._get_box_uid(app.current_doc.boxes[1])
        app._modified_box_uids.add(dest1_old_uid)
        app._selected_boxes = {0}
        app.on_box_copy()

        # Replace box 1: preserves destination slot's JP_DEST1, unregisters old_uid, discards old_uid from _modified_box_uids
        app._selected_boxes = {1}
        app.on_box_paste(confirm=False, mode="replace")
        dest1_new_uid = misora._get_box_uid(app.current_doc.boxes[1])
        self.assertEqual(app._original_jp_by_uid.get(dest1_new_uid), "JP_DEST1")
        self.assertNotIn(dest1_old_uid, app._original_jp_by_uid)
        self.assertFalse(app.sync_manager.has_jp_key(dest1_old_uid))
        self.assertEqual(app.sync_manager.get_jp_key(dest1_new_uid), "JP_DEST1")
        self.assertNotIn(dest1_old_uid, app._modified_box_uids)
        self.assertIn(dest1_new_uid, app._modified_box_uids)
        self.assertEqual(app.open_documents[p.resolve()]["original_jp_by_uid"].get(dest1_new_uid), "JP_DEST1")

        # Override 4(a): Paste-Replace onto an unregistered target box from clipboard WITH JP key leaves target unregistered
        app.current_box_idx = 2
        app.on_box_new()  # box 3 (unregistered)
        unreg_uid = misora._get_box_uid(app.current_doc.boxes[3])
        app._selected_boxes = {0}
        app.on_box_copy()
        app._selected_boxes = {3}
        app.on_box_paste(confirm=False, mode="replace")
        replaced_unreg_uid = misora._get_box_uid(app.current_doc.boxes[3])
        self.assertNotEqual(replaced_unreg_uid, unreg_uid)
        self.assertNotIn(replaced_unreg_uid, app._original_jp_by_uid)
        self.assertFalse(app.sync_manager.has_jp_key(replaced_unreg_uid))

        # Override 4(b): Mid-batch failure leaves _modified_box_uids AND sync_manager completely unchanged
        dest2_uid = misora._get_box_uid(app.current_doc.boxes[2])
        snap1 = BoxSnapshot(speaker="A", voice_cue="", kind="print", seg_texts=["R1"])
        snap2 = BoxSnapshot(speaker="B", voice_cue="", kind="print", seg_texts=["R2"])
        app._box_clipboard = [snap1, snap2]
        app._box_clipboard_text = "MOCK"
        app._clipboard_text = "MOCK"
        app._selected_boxes = {1, 2}
        pre_mod_uids = set(app._modified_box_uids)
        pre_cache = dict(app.sync_manager.jp_source_cache)
        orig_replace = app.current_doc.replace_box
        calls = {"n": 0}

        def _boom(idx, snap):
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("boom")
            return orig_replace(idx, snap)

        with patch.object(app.current_doc, "replace_box", side_effect=_boom):
            app.on_box_paste(confirm=False, mode="replace")

        self.assertEqual(app._modified_box_uids, pre_mod_uids)
        self.assertEqual(app.sync_manager.jp_source_cache, pre_cache)
        self.assertTrue(app.sync_manager.has_jp_key(dest1_new_uid))
        self.assertTrue(app.sync_manager.has_jp_key(dest2_uid))

    def test_05_raw_v2_structural_signature_remap_and_s19_compat(self):
        app = self._make_app()
        p = self._write_v2("s05.v2.txt", [
            Record(cmd_id=9, cmd_name="voice", args=["vo_old_001"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "{playername}さん、100点！"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "JP_B"]),
        ])
        app.open_file(p)
        u0 = misora._get_box_uid(app.current_doc.boxes[0])
        u1 = misora._get_box_uid(app.current_doc.boxes[1])
        app._locked_box_uids.add(u0)
        app.current_doc.inject_box(0, "Pecorine", "Translated A")
        app._resync_box_indices_from_uids()

        # Override 1(a): 2-box swap [Box A, Box B] -> [Box B, Box A] moves Lock AND JP-key A to index 1
        swapped_doc = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "JP_B"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=9, cmd_name="voice", args=["vo_new_999"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Translated A"]),
        ])
        app.txt_raw = _DummyText(swapped_doc.to_v2_text())
        with patch.object(misora.messagebox, "askyesno", return_value=True):
            app.on_apply_raw_commands()

        new_b0_uid = misora._get_box_uid(app.current_doc.boxes[0])
        new_b1_uid = misora._get_box_uid(app.current_doc.boxes[1])
        self.assertEqual(app._original_jp_by_uid.get(new_b0_uid), "JP_B")
        self.assertEqual(app._original_jp_by_uid.get(new_b1_uid), "{playername}さん、100点！")
        self.assertIn(new_b1_uid, app._locked_box_uids)
        self.assertNotIn(new_b0_uid, app._locked_box_uids)
        self.assertFalse(app.sync_manager.has_jp_key(u0))
        self.assertFalse(app.sync_manager.has_jp_key(u1))

        # S19 compat: voice-cue edit at same ordinal preserves Lock + JP key; in-place text edit preserves JP key
        app._locked_box_uids.add(new_b0_uid)
        s19_doc = StoryDocument([
            Record(cmd_id=9, cmd_name="voice", args=["vo_s19_new"]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "JP_B"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=9, cmd_name="voice", args=["vo_new_999"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Edited In-Place A"]),
        ])
        app.txt_raw = _DummyText(s19_doc.to_v2_text())
        with patch.object(misora.messagebox, "askyesno", return_value=True):
            app.on_apply_raw_commands()
        s19_b0_uid = misora._get_box_uid(app.current_doc.boxes[0])
        s19_b1_uid = misora._get_box_uid(app.current_doc.boxes[1])
        self.assertIn(s19_b0_uid, app._locked_box_uids)
        self.assertEqual(app._original_jp_by_uid.get(s19_b0_uid), "JP_B")
        self.assertEqual(app._original_jp_by_uid.get(s19_b1_uid), "{playername}さん、100点！")

        # Override 1(b): Ambiguous duplicate swap where Box 0 was locked must NOT falsely lock new_boxes[0]
        app2 = self._make_app()
        p2 = self._write_v2("s05_dup.v2.txt", [
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "SameEN"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "SameEN"]),
        ])
        app2.open_file(p2)
        du0 = misora._get_box_uid(app2.current_doc.boxes[0])
        du1 = misora._get_box_uid(app2.current_doc.boxes[1])
        app2._original_jp_by_uid = {du0: "JP_DUP_1", du1: "JP_DUP_2"}
        app2._locked_box_uids = {du0}
        app2.txt_raw = _DummyText(app2.current_doc.to_v2_text())
        with patch.object(misora.messagebox, "askyesno", return_value=True):
            app2.on_apply_raw_commands()
        self.assertEqual(app2._original_jp_by_uid, {})
        self.assertEqual(app2._locked_box_uids, set())
        self.assertTrue(any("ambiguous duplicate" in msg for _c, msg in app2.logger.warnings))

        # Override 2: Swapped + edited boxes with swapped voice_cues are NOT cross-bound by Pass 2
        app3 = self._make_app()
        p3 = self._write_v2("s05_vc.v2.txt", [
            Record(cmd_id=9, cmd_name="voice", args=["vo_101"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Line 1"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=9, cmd_name="voice", args=["vo_102"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Line 2"]),
        ])
        app3.open_file(p3)
        swapped_vc_doc = StoryDocument([
            Record(cmd_id=9, cmd_name="voice", args=["vo_102"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Edited Line 2"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=9, cmd_name="voice", args=["vo_101"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Edited Line 1"]),
        ])
        app3.txt_raw = _DummyText(swapped_vc_doc.to_v2_text())
        with patch.object(misora.messagebox, "askyesno", return_value=True):
            app3.on_apply_raw_commands()
        self.assertEqual(app3._original_jp_by_uid, {})
        self.assertTrue(any("swapped voice_cue" in msg for _c, msg in app3.logger.warnings))

    def test_06_unregister_hygiene_all_paths(self):
        app = self._make_app()
        p1 = self._write_v2("s06a.v2.txt", [
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "DOC1_JP"]),
        ])
        p2 = self._write_v2("s06b.v2.txt", [
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "DOC2_JP"]),
        ])
        app.open_file(p1)
        u1 = misora._get_box_uid(app.current_doc.boxes[0])
        # Override 5: active-tab UID added directly to _original_jp_by_uid is unregistered even when open_documents entry is non-empty
        app._original_jp_by_uid[999991] = "ACTIVE_EXTRA_JP"
        app.sync_manager.register_jp_key(999991, "ACTIVE_EXTRA_JP")
        app.open_file(p2)
        u2 = misora._get_box_uid(app.current_doc.boxes[0])
        app.open_file(p1)  # make p1 active again

        # close_file unregisters p1's UIDs (both cached and active-only) without touching p2's UID
        self.assertTrue(app.close_file(p1))
        self.assertFalse(app.sync_manager.has_jp_key(u1))
        self.assertFalse(app.sync_manager.has_jp_key(999991))
        self.assertTrue(app.sync_manager.has_jp_key(u2))

        # reload_from_disk with Windows case-variant key prunes old UID and avoids duplicate key
        upper_p2 = Path(str(p2).upper())
        alt_p2 = upper_p2 if upper_p2.exists() else p2
        app.open_file(alt_p2, reload_from_disk=True)
        u2_reloaded = misora._get_box_uid(app.current_doc.boxes[0])
        self.assertFalse(app.sync_manager.has_jp_key(u2))
        self.assertTrue(app.sync_manager.has_jp_key(u2_reloaded))
        self.assertEqual(len(app.open_documents), 1)

        # Override 6(a): DocumentRecordsDelta Undo/Redo sharing a live UID never unregisters the shared UID
        old_recs = list(app.current_doc.records)
        new_doc = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "NEW_JP"])])
        new_uid = misora._get_box_uid(new_doc.boxes[0])
        shared_uid = 888881
        app._original_jp_by_uid[shared_uid] = "SHARED_JP"
        app.sync_manager.register_jp_key(shared_uid, "SHARED_JP")
        delta = DocumentRecordsDelta(
            file_path=str(app.current_file_path),
            old_records=old_recs,
            new_records=list(new_doc.records),
            old_removed_records=set(),
            new_removed_records=set(),
            old_box_idx=0,
            new_box_idx=0,
            old_is_box0=False,
            new_is_box0=False,
            old_locked_uids=set(),
            new_locked_uids=set(),
            old_jp_by_uid={u2_reloaded: "DOC2_JP", shared_uid: "SHARED_JP"},
            new_jp_by_uid={new_uid: "NEW_JP", shared_uid: "SHARED_JP"},
        )
        app._apply_delta(delta, reverse=False, refresh_ui=False)
        self.assertFalse(app.sync_manager.has_jp_key(u2_reloaded))
        self.assertTrue(app.sync_manager.has_jp_key(new_uid))
        self.assertTrue(app.sync_manager.has_jp_key(shared_uid))

    def test_07_map060_deduped_ineligible_notice_and_box0_guard(self):
        app = self._make_app()
        xuat_dir = self.tmp_dir / "Translation" / "en" / "Text"
        xuat_dir.mkdir(parents=True, exist_ok=True)
        p = self._write_v2("s07.v2.txt", [
            Record(cmd_id=0, cmd_name="title", args=["Ep 1"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "JP_1"]),
        ])
        app.open_file(p)
        app.var_sync_xuat.set(True)
        app.xuat_search_roots = [xuat_dir]

        # Box 0 active with no _modified_boxes must NOT emit false "skipped" notice
        app.is_box0_active = True
        app._modified_boxes = set()
        app._on_box0_metadata_edited = lambda: None
        self.assertTrue(app.on_save())
        self.assertNotIn("skipped", app.lbl_status.cget("text"))

        # Ineligible newly created box (no JP key) -> targets==[] but INFO log + status suffix emitted
        app.is_box0_active = False
        app.on_box_new()
        app.logger.infos.clear()
        self.assertTrue(app.on_save())
        self.assertIn("XUAT skipped 1 box(es) without JP key", app.lbl_status.cget("text"))
        self.assertTrue(any("in 0.000s (scanned" in msg and "skipped 1 ineligible box(es)" in msg for _c, msg in app.logger.infos))

        # Override 6(a): direct _build_xuat_batch_targets([1, 99]) + _clearable_xuat_sets -> ineligible_box_count == 2 (not 3)
        _t, meta = app._build_xuat_batch_targets(app.current_doc, [1, 99], app._original_jp_by_uid)
        self.assertEqual(meta["ineligible_box_count"], 2)
        c_uids, c_idxs, _failed = app._clearable_xuat_sets(BatchSyncResult(), meta)
        self.assertIn(misora._get_box_uid(app.current_doc.boxes[1]), c_uids)
        self.assertEqual(c_idxs, {1, 99})

        # Override 6(b): is_box0_active=True with non-empty _modified_boxes still syncs modified dialogue box
        app.is_box0_active = True
        app._modified_boxes = {1}
        app.logger.infos.clear()
        self.assertTrue(app.on_save())
        self.assertIn("XUAT skipped 1 box(es) without JP key", app.lbl_status.cget("text"))

        # Override 6(c): var_sync_xuat=False emits zero skipped INFO logs
        app.is_box0_active = False
        app.var_sync_xuat.set(False)
        app._modified_boxes = {1}
        app.logger.infos.clear()
        self.assertTrue(app.on_save())
        self.assertFalse(any("ineligible box(es)" in msg for _c, msg in app.logger.infos))

        # Override 6(d): _save_document_entry() with orphan_uids logs INFO without mutating active lbl_status
        app.var_sync_xuat.set(True)
        p2 = self._write_v2("s07b.v2.txt", [
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "JP_2"]),
        ])
        app.open_file(p2)
        app.open_file(p)  # switch away so p2 is inactive
        app.lbl_status.config(text="ActiveTabStatus")
        app.logger.infos.clear()
        p2_entry = app.open_documents[app._find_open_doc_key(p2)]
        p2_entry["modified_box_uids"] = {777771}  # orphan UID not in p2.doc.boxes
        self.assertTrue(app._save_document_entry(p2))
        self.assertEqual(app.lbl_status.cget("text"), "ActiveTabStatus")
        self.assertTrue(any("orphan modified box UID(s)" in msg for _c, msg in app.logger.infos))
