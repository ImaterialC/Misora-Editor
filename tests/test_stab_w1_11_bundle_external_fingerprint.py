#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_stab_w1_11_bundle_external_fingerprint.py
====================================================
Zero-GDI (0 Tk roots / 0 GDI handles) regression suite for STAB-W1-11:
  - MAP-020 / DEC-18 Option B1: FileFingerprint, ExternalBundleModifiedError,
    single-FD compute_file_fingerprint, zero-TOCTOU load_bundle_story_with_fingerprint,
    authoritative save_bundle_story(..., expected_source_sha256=...),
    Layer 1 UI preflight + Layer 2 catch, DEC-21 precedence, all 6 refresh paths,
    and multi-document _on_app_exit() / close_file() conflict safety.
"""

import hashlib
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import misora
from core import bundle_io
from core.bundle_io import (
    BundleIOError,
    ExternalBundleModifiedError,
    FileFingerprint,
    compute_file_fingerprint,
    load_bundle_story,
    load_bundle_story_with_fingerprint,
    save_bundle_story,
)
from core.story_ast import Record, StoryDocument
from core.undo_journal import BulkFileDelta, MasterUndoJournal
from core.xunity_sync import XUnitySyncManager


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
        return self._text if key == "text" else ""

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


def _make_doc(text: str = "Hello line", speaker: str = "Hero") -> StoryDocument:
    return StoryDocument([Record(cmd_id=6, cmd_name="print", args=[speaker, text])])


def _make_fake_unity_bundle_factory(doc_bytes: bytes, *, extra_obj_raw: bytes = b"EXTRA_RAW"):
    """Build minimal fake UnityPy environment/object mimicking save_bundle_story invariants."""
    state = {"saved_bytes": doc_bytes}

    class _FakeTextData:
        def __init__(self):
            self.m_Name = "storydata_100"
            self.m_Script = state["saved_bytes"]

        def save(self):
            val = self.m_Script
            state["saved_bytes"] = val.encode("utf-8", "surrogateescape") if isinstance(val, str) else bytes(val)

    text_obj = SimpleNamespace(
        type=SimpleNamespace(name="TextAsset"),
        path_id=101,
        read=lambda: _FakeTextData(),
    )
    extra_obj = SimpleNamespace(
        type=SimpleNamespace(name="MonoBehaviour"),
        path_id=202,
        get_raw_data=lambda: extra_obj_raw,
    )

    class _FakeEnvFile:
        def save(self, packer="original"):
            return b"PACKED:" + state["saved_bytes"]

    class _FakeEnv:
        def __init__(self):
            self.objects = [text_obj, extra_obj]
            self.file = _FakeEnvFile()
            self.files = {}
            self.assets = []
            self.cabs = {}
            self.container = {}

    return _FakeEnv(), text_obj, state


class TestStabW111BundleExternalFingerprint(unittest.TestCase):
    """Zero-GDI tests for STAB-W1-11 (MAP-020 / DEC-18 / DEC-21)."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="misora_w1_11_")
        self.tmp_dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_both_writers_recheck_content_on_sharing_retry(self):
        import os
        from core import monobehaviour_io as mb

        doc = _make_doc()
        for mono in (False, True):
            with self.subTest(mono=mono):
                path = self.tmp_dir / "retry.unity3d"
                path.write_bytes(b"source")
                stamp = path.stat().st_mtime_ns
                sha = bundle_io.compute_file_fingerprint(path).sha256
                env, target, _ = _make_fake_unity_bundle_factory(doc.to_binary())
                check, _, _ = _make_fake_unity_bundle_factory(doc.to_binary())
                writer, payload = bundle_io.save_bundle_story, doc
                if mono:
                    payload = {"m_Name": "asset", "recordList": []}
                    writer = mb.save_monobehaviour_typetree
                    for bundle in (env, check):
                        obj = bundle.objects[0]
                        obj.type.name = "MonoBehaviour"
                        obj.get_raw_data = lambda: b"orig"
                        obj.set_raw_data = lambda raw: None
                        obj.read_typetree = lambda: payload
                        obj.save_typetree = lambda tree: None
                for bundle in (env, check):
                    for obj, name in zip(bundle.objects, ("A", "B")):
                        obj.path_id = 101
                        obj.assets_file = SimpleNamespace(name=name)

                def external_write(delay):
                    path.write_bytes(b"edited")
                    os.utime(path, ns=(stamp, stamp))

                with (
                    patch.object(bundle_io, "get_unitypy", return_value=SimpleNamespace(load=lambda data: check)),
                    patch.object(mb, "has_embedded_game_typetree", return_value=True),
                    patch.object(mb, "read_monoscript_metadata", return_value=("", "", "")),
                    patch.object(bundle_io.os, "replace", side_effect=PermissionError) as replace,
                    patch.object(bundle_io.time, "sleep", side_effect=external_write),
                    self.assertRaises(bundle_io.ExternalBundleModifiedError),
                ):
                    writer(env, target, payload, path, expected_source_sha256=sha)
                replace.assert_called_once()
                self.assertEqual(path.read_bytes(), b"edited")
                self.assertFalse(list(self.tmp_dir.glob("*.tmp")))

    def test_staged_target_cannot_fall_back_to_matching_name(self):
        doc = _make_doc()
        env, target, _ = _make_fake_unity_bundle_factory(doc.to_binary())
        path = self.tmp_dir / "wrong_id.unity3d"

        def reopen(raw):
            check, obj, _ = _make_fake_unity_bundle_factory(doc.to_binary())
            obj.path_id = 303
            return check

        with patch.object(bundle_io, "get_unitypy", return_value=SimpleNamespace(load=reopen)):
            with self.assertRaises(bundle_io.BundleIOError):
                bundle_io.save_bundle_story(env, target, doc, path)
        self.assertFalse(path.exists())

    def test_partial_or_failed_copy_never_publishes_backup(self):
        path = self.tmp_dir / "a.unity3d"
        path.write_bytes(b"source")
        accepted = bundle_io._destination(path)
        backups = self.tmp_dir / "backups"
        backups.mkdir()
        prior = backups / "previous"
        prior.write_bytes(b"prior")
        for failure, error in ((OSError("full"), OSError),
                               (lambda src, dst: dst.write(b"s"), bundle_io.BundleIOError)):
            with patch.object(bundle_io.shutil, "copyfileobj", side_effect=failure), self.assertRaises(error):
                bundle_io._backup_bundle(path, backups, accepted)
            self.assertEqual(list(backups.iterdir()), [prior])
            self.assertEqual(prior.read_bytes(), b"prior")

    def test_backup_collision_preserves_both_complete_copies(self):
        path = self.tmp_dir / "a.unity3d"
        path.write_bytes(b"source")
        backups = self.tmp_dir / "backups"
        backups.mkdir()
        prior = backups / "a.bak_fixed.unity3d"
        prior.write_bytes(b"prior")
        with patch.object(bundle_io, "datetime") as clock, patch.object(os, "link", wraps=os.link) as link:
            clock.now.return_value.strftime.return_value = "fixed"
            if os.name == "nt":
                link.side_effect = OSError("hard links unavailable")
            bundle_io._backup_bundle(path, backups, bundle_io._destination(path))
        self.assertEqual({p.name: p.read_bytes() for p in backups.iterdir()},
                         {prior.name: b"prior", "a.bak_fixed_1.unity3d": b"source"})

    def test_late_creation_vetoes_replace(self):
        path = self.tmp_dir / "new.unity3d"
        stage = self.tmp_dir / "stage"
        stage.write_bytes(b"mine")
        accepted = bundle_io._destination(path)
        path.write_bytes(b"theirs")
        with self.assertRaises(bundle_io.ExternalBundleModifiedError):
            bundle_io.replace_file_with_retry(stage, path, accepted)
        self.assertEqual(path.read_bytes(), b"theirs")

    def _make_app(self) -> misora.MisoraApp:
        app = misora.MisoraApp.__new__(misora.MisoraApp)
        app.tk = SimpleNamespace(call=lambda *_a, **_kw: ())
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
        app._exit_in_progress = False
        app.var_sync_xuat = _DummyVar(False)
        app.var_continuous_view = _DummyVar(False)
        app.var_preview_compiled = _DummyVar(False)
        app.var_inc_bundles = _DummyVar(True)
        app.var_inc_text = _DummyVar(False)
        app.var_case = _DummyVar(False)
        app.var_regex = _DummyVar(False)
        app.var_ignore_ws = _DummyVar(False)
        app.scope_var = _DummyVar("folder")
        app.folder_path_var = _DummyVar(str(self.tmp_dir))
        app.search_var = _DummyVar("")
        app.replace_var = _DummyVar("")
        app.speaker_var = _DummyVar("")
        app.xuat_search_roots = []
        app.selected_search_folder = None
        app._card_widgets = {}
        app._test_bypass_dialogs = True
        app.lbl_status = _DummyLabel("Ready")
        app.txt_dialogue = _DummyText("")
        app.txt_continuous = _DummyText("")
        app.txt_raw = _DummyText("")
        app.backup_dir_path = self.tmp_dir / "backups"
        app.winfo_exists = lambda: True
        app.after_cancel = lambda *_a, **_kw: None
        app._cleanup_drag_and_drop = lambda: None
        app._save_user_prefs = lambda **_kw: True
        app.destroy = MagicMock(name="destroy")
        app.title = lambda *_a, **_kw: None
        app.show_toast = lambda *_a, **_kw: None
        app.set_status = lambda msg, **_kw: app.lbl_status.config(text=msg)
        app._build_window_title = lambda: "Misora"
        app._flush_active_widget = lambda: True
        app._flush_quick_edit_session = lambda: None
        app._commit_widget_edit = lambda: None
        app._exit_raw_edit_mode = lambda **_kw: None
        app._cancel_mtl_all_batch = lambda: None
        app._reset_speaker_pin = lambda **_kw: None
        app._update_views = MagicMock(name="_update_views")
        app._sync_clean_view_to_current_box = lambda: None
        app._dirty_state_changed = lambda: None
        app._refresh_opened_files_list = lambda: None
        app._get_backup_dir = lambda: app.backup_dir_path
        app._record_saved_checkpoint = lambda *_a, **_kw: None
        app._reset_editor_to_empty_state = lambda: setattr(app, "current_file_path", None)
        return app

    def test_01_fingerprint_compute_and_zero_toctou_load(self) -> None:
        """FileFingerprint, 64 KiB streaming compute, zero-TOCTOU load, thin wrapper & BUG-04 disposal."""
        large_file = self.tmp_dir / "large.unity3d"
        payload = (b"0123456789ABCDEF" * 9600)  # 153,600 bytes (> 2 * 64 KiB chunks)
        large_file.write_bytes(payload)

        fp = compute_file_fingerprint(large_file)
        self.assertIsInstance(fp, FileFingerprint)
        self.assertEqual(fp.size, len(payload))
        self.assertGreater(fp.mtime_ns, 0)
        self.assertEqual(fp.sha256, hashlib.sha256(payload).hexdigest())

        with self.assertRaises(FileNotFoundError):
            compute_file_fingerprint(self.tmp_dir / "missing.unity3d")

        # Zero-TOCTOU load_bundle_story_with_fingerprint + thin wrapper load_bundle_story
        doc_bin = _make_doc("Box 0").to_binary()
        good_data = SimpleNamespace(m_Name="storydata_1", m_Script=doc_bin)
        good_obj = SimpleNamespace(type=SimpleNamespace(name="TextAsset"), read=lambda: good_data)
        good_env = SimpleNamespace(objects=[good_obj])
        fake_unitypy = MagicMock()
        fake_unitypy.load.return_value = good_env

        with patch.object(bundle_io, "get_unitypy", return_value=fake_unitypy), \
             patch.object(bundle_io, "dispose_unity_env") as mock_dispose:
            d5, e5, o5, nm5, fp5 = load_bundle_story_with_fingerprint(large_file)
            self.assertEqual(fp5, fp)
            self.assertEqual(getattr(d5, "_source_fingerprint", None), fp)
            self.assertIs(e5, good_env)
            self.assertIs(o5, good_obj)
            self.assertEqual(nm5, "storydata_1")
            mock_dispose.assert_not_called()

            d4, e4, o4, nm4 = load_bundle_story(large_file)
            self.assertEqual(getattr(d4, "_source_fingerprint", None), fp)
            self.assertIs(e4, good_env)
            self.assertIs(o4, good_obj)
            self.assertEqual(nm4, "storydata_1")

        # BUG-04: post-load failure disposes env; UnityPy.load failure never disposes None
        bad_env = SimpleNamespace(objects=[])
        fake_unitypy.load.return_value = bad_env
        with patch.object(bundle_io, "get_unitypy", return_value=fake_unitypy), \
             patch.object(bundle_io, "dispose_unity_env") as mock_dispose:
            with self.assertRaises(BundleIOError):
                load_bundle_story_with_fingerprint(large_file)
            mock_dispose.assert_called_once_with(bad_env)

        fake_unitypy.load.side_effect = RuntimeError("corrupt header")
        with patch.object(bundle_io, "get_unitypy", return_value=fake_unitypy), \
             patch.object(bundle_io, "dispose_unity_env") as mock_dispose:
            with self.assertRaises(BundleIOError):
                load_bundle_story_with_fingerprint(large_file)
            mock_dispose.assert_not_called()

    def test_02_layer2_save_bundle_story_expected_sha256(self) -> None:
        """save_bundle_story verifies expected_source_sha256 before d.save()/repack and resets _is_saving."""
        bundle_p = self.tmp_dir / "target.unity3d"
        initial_bytes = b"ORIGINAL_ON_DISK"
        bundle_p.write_bytes(initial_bytes)
        expected_sha = hashlib.sha256(initial_bytes).hexdigest()

        doc = _make_doc("Updated text")
        doc_bin = doc.to_binary()
        fake_env, text_obj, _state = _make_fake_unity_bundle_factory(doc_bin)
        fake_unitypy = MagicMock()
        fake_unitypy.load.side_effect = lambda b: _make_fake_unity_bundle_factory(b.removeprefix(b"PACKED:"))[0]

        # 1) Mismatched disk content raises ExternalBundleModifiedError BEFORE touching d.save() or env.file.save()
        bundle_p.write_bytes(b"EXTERNAL_EDIT_BYTES")
        spy_d = MagicMock()
        spy_obj = SimpleNamespace(type=SimpleNamespace(name="TextAsset"), path_id=101, read=lambda: spy_d)
        spy_env = MagicMock()
        with self.assertRaises(ExternalBundleModifiedError) as ctx:
            save_bundle_story(spy_env, spy_obj, doc, bundle_p, expected_source_sha256=expected_sha)
        self.assertIsInstance(ctx.exception, BundleIOError)
        self.assertEqual(ctx.exception.path, bundle_p)
        self.assertEqual(ctx.exception.expected_sha256, expected_sha)
        self.assertEqual(ctx.exception.actual_sha256, hashlib.sha256(b"EXTERNAL_EDIT_BYTES").hexdigest())
        self.assertFalse(bundle_io._is_saving)
        spy_d.save.assert_not_called()
        spy_env.file.save.assert_not_called()
        self.assertEqual(bundle_p.read_bytes(), b"EXTERNAL_EDIT_BYTES")

        # 2) Missing file with expected_source_sha256 (and Override 1 raced FileNotFoundError) raises ExternalBundleModifiedError
        missing_p = self.tmp_dir / "deleted.unity3d"
        with self.assertRaises(ExternalBundleModifiedError) as ctx_miss:
            save_bundle_story(spy_env, spy_obj, doc, missing_p, expected_source_sha256=expected_sha)
        self.assertIsNone(ctx_miss.exception.actual_sha256)
        self.assertFalse(bundle_io._is_saving)

        with patch.object(bundle_io, "compute_file_fingerprint", side_effect=FileNotFoundError("raced deletion")):
            with self.assertRaises(ExternalBundleModifiedError) as ctx_race:
                save_bundle_story(spy_env, spy_obj, doc, bundle_p, expected_source_sha256=expected_sha)
            self.assertIsNone(ctx_race.exception.actual_sha256)
            self.assertFalse(bundle_io._is_saving)

        # 3) Matching hash succeeds
        bundle_p.write_bytes(initial_bytes)
        with patch.object(bundle_io, "get_unitypy", return_value=fake_unitypy):
            written = save_bundle_story(fake_env, text_obj, doc, bundle_p, expected_source_sha256=expected_sha)
        self.assertGreater(written, 0)
        self.assertEqual(bundle_p.read_bytes(), b"PACKED:" + doc_bin)
        self.assertFalse(bundle_io._is_saving)

        # 4) expected_source_sha256=None overwrites cleanly while preserving Gate 7 intra-save check
        bundle_p.write_bytes(b"DIFFERENT_BYTES")
        fake_env2, text_obj2, _ = _make_fake_unity_bundle_factory(doc_bin)
        with patch.object(bundle_io, "get_unitypy", return_value=fake_unitypy):
            written2 = save_bundle_story(fake_env2, text_obj2, doc, bundle_p, expected_source_sha256=None)
        self.assertGreater(written2, 0)
        self.assertEqual(bundle_p.read_bytes(), b"PACKED:" + doc_bin)

    def test_03_layer1_preflight_fast_path_mtime_nonconflict_and_cache_hit(self) -> None:
        """Unchanged stat skips hashing; mtime-only non-conflict refreshes; tab-switch cache hit keeps fp."""
        bundle_a = (self.tmp_dir / "bundle_a.unity3d").resolve()
        bundle_a.write_bytes(b"BUNDLE_A_V1")
        doc_b = (self.tmp_dir / "doc_b.txt").resolve()
        doc_b.write_text("Plain B", encoding="utf-8")

        doc_a = _make_doc("Line A")
        fp_a = compute_file_fingerprint(bundle_a)
        doc_a._source_fingerprint = fp_a

        app = self._make_app()
        with patch("misora.load_bundle_story", return_value=(doc_a, MagicMock(), MagicMock(), "story")):
            self.assertTrue(app.open_file(bundle_a))
        self.assertEqual(app.open_documents[bundle_a]["source_fingerprint"], fp_a)

        # Tab switch Bundle A -> Doc B -> Bundle A (cache hit) preserves source_fingerprint
        self.assertTrue(app.open_file(doc_b))
        self.assertTrue(app.open_file(bundle_a))
        self.assertEqual(app.open_documents[bundle_a]["source_fingerprint"], fp_a)

        # Sync widgets so on_save doesn't mutate text
        app.txt_dialogue._text = "Line A"
        app.speaker_var.set("Hero")

        # (a) Unchanged (size, mtime_ns) fast-path skips compute_file_fingerprint during preflight
        #     (only post-save refresh computes the newly saved fingerprint)
        call_order = []

        def _track_fp(path_arg):
            call_order.append("fp")
            return compute_file_fingerprint(path_arg)

        def _track_save(*_a, **kwargs):
            call_order.append(("save", kwargs.get("expected_source_sha256")))
            return 11

        with patch("misora.compute_file_fingerprint", side_effect=_track_fp), \
             patch("misora.save_bundle_story", side_effect=_track_save), \
             patch("misora.messagebox.askyesnocancel") as mock_ask:
            self.assertTrue(app.on_save())
            mock_ask.assert_not_called()
        self.assertEqual(call_order, [("save", fp_a.sha256), "fp"])

        # Restore stored fp_a and touch mtime_ns ONLY (identical bytes) -> zero prompt & silent refresh
        app.open_documents[bundle_a]["source_fingerprint"] = fp_a
        st = bundle_a.stat()
        os.utime(bundle_a, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
        expected_refreshed = compute_file_fingerprint(bundle_a)
        self.assertNotEqual(expected_refreshed.mtime_ns, fp_a.mtime_ns)
        self.assertEqual(expected_refreshed.sha256, fp_a.sha256)

        with patch("misora.save_bundle_story", return_value=11) as mock_save, \
             patch("misora.messagebox.askyesnocancel") as mock_ask:
            self.assertTrue(app.on_save())
            mock_ask.assert_not_called()
            self.assertEqual(mock_save.call_args.kwargs["expected_source_sha256"], fp_a.sha256)
        self.assertEqual(app.open_documents[bundle_a]["source_fingerprint"], expected_refreshed)

        # Subsequent external edit after cache-hit tab switch is detected
        bundle_a.write_bytes(b"BUNDLE_A_EXTERNAL_EDIT")
        with patch("misora.messagebox.askyesnocancel", return_value=None) as mock_ask, \
             patch("misora.save_bundle_story") as mock_save:
            self.assertFalse(app.on_save())
            mock_ask.assert_called_once()
            mock_save.assert_not_called()

    def test_04_ui_conflict_resolution_matrix_active_and_inactive(self) -> None:
        """Conflict resolution matrix (Cancel/Reload/Overwrite + Deleted) on active & inactive save."""
        for mode in ("active", "inactive"):
            with self.subTest(mode=mode):
                bundle_p = (self.tmp_dir / f"{mode}_bundle.unity3d").resolve()
                other_p = (self.tmp_dir / f"{mode}_other.txt").resolve()
                other_p.write_text("Other tab", encoding="utf-8")

                bundle_p.write_bytes(b"INIT_BYTES")
                orig_fp = compute_file_fingerprint(bundle_p)
                mem_doc = _make_doc("Unsaved memory edit")
                mem_doc.inject_box = MagicMock(wraps=mem_doc.inject_box)

                app = self._make_app()
                app.backup_dir_path = self.tmp_dir / f"backups_{mode}"
                app.open_documents[bundle_p] = {
                    "doc": mem_doc,
                    "env": MagicMock(name="old_env"),
                    "obj": MagicMock(name="old_obj"),
                    "is_bundle": True,
                    "dirty": True,
                    "plain_text": "",
                    "boxes_count": 1,
                    "current_box_idx": 0,
                    "is_box0_active": False,
                    "locked_box_uids": set(),
                    "modified_box_uids": set(),
                    "original_jp_by_uid": {},
                    "source_fingerprint": orig_fp,
                }
                if mode == "active":
                    app.current_file_path = bundle_p
                    app.current_doc = mem_doc
                    app.current_unity_env = app.open_documents[bundle_p]["env"]
                    app.current_text_obj = app.open_documents[bundle_p]["obj"]
                    app.is_bundle_file = True
                    app.is_dirty = True
                    app.txt_dialogue._text = "Unsaved memory edit"
                    app.speaker_var.set("Hero")
                else:
                    other_doc = _make_doc("Other active")
                    app.current_file_path = other_p
                    app.current_doc = other_doc
                    app.is_bundle_file = False
                    app.is_dirty = False
                    app.open_documents[other_p] = {
                        "doc": other_doc, "env": None, "obj": None,
                        "is_bundle": False, "dirty": False, "plain_text": "",
                    }

                save_fn = app.on_save if mode == "active" else (lambda: app._save_document_entry(bundle_p))

                # 1) Modified externally -> Cancel: False, zero .bak, zero inject_box, zero save_bundle_story
                bundle_p.write_bytes(b"EXT_MODIFIED")
                with patch("misora.messagebox.askyesnocancel", return_value=None) as mock_ask, \
                     patch("misora.save_bundle_story") as mock_save:
                    self.assertFalse(save_fn())
                    mock_ask.assert_called_once()
                    mock_save.assert_not_called()
                if mode == "active":
                    mem_doc.inject_box.assert_not_called()
                self.assertFalse(app.backup_dir_path.exists() and any(app.backup_dir_path.iterdir()))
                self.assertTrue(app.open_documents[bundle_p]["dirty"])

                # 2) Modified externally -> Reload: False, refreshes fp, inactive does not steal active tab
                reloaded_doc = _make_doc("Reloaded from disk")
                ext_fp = compute_file_fingerprint(bundle_p)
                reloaded_doc._source_fingerprint = ext_fp
                app._update_views.reset_mock()
                with patch("misora.messagebox.askyesnocancel", return_value=True), \
                     patch("misora.load_bundle_story", return_value=(reloaded_doc, MagicMock(), MagicMock(), "story")), \
                     patch("misora.dispose_unity_env"), \
                     patch("misora.save_bundle_story") as mock_save:
                    self.assertFalse(save_fn())
                    mock_save.assert_not_called()
                self.assertFalse(app.open_documents[bundle_p]["dirty"])
                self.assertEqual(app.open_documents[bundle_p]["source_fingerprint"], ext_fp)
                if mode == "inactive":
                    self.assertEqual(app.current_file_path, other_p)
                    app._update_views.assert_not_called()

                # 3) Modified externally -> Overwrite Anyway: True, expected_source_sha256=None, refreshes fp
                app.open_documents[bundle_p]["dirty"] = True
                app.open_documents[bundle_p]["source_fingerprint"] = orig_fp
                if mode == "active":
                    app.is_dirty = True

                def _fake_write(_env, _obj, _doc, out_p, **_kw):
                    Path(out_p).write_bytes(b"OVERWRITTEN_BY_MISORA")
                    return 21

                with patch("misora.messagebox.askyesnocancel", return_value=False), \
                     patch("misora.save_bundle_story", side_effect=_fake_write) as mock_save:
                    self.assertTrue(save_fn())
                    self.assertIsNone(mock_save.call_args.kwargs["expected_source_sha256"])
                self.assertFalse(app.open_documents[bundle_p]["dirty"])
                self.assertEqual(
                    app.open_documents[bundle_p]["source_fingerprint"],
                    compute_file_fingerprint(bundle_p),
                )

                # 4) Externally deleted on disk: Cancel / Reload (keeps edits + stale_disk_diverged) / Overwrite
                stale_fp = app.open_documents[bundle_p]["source_fingerprint"]
                bundle_p.unlink()
                app.open_documents[bundle_p]["dirty"] = True
                if mode == "active":
                    app.is_dirty = True

                baks_before = len(list(app.backup_dir_path.glob("*"))) if app.backup_dir_path.exists() else 0
                with patch("misora.messagebox.askyesnocancel", return_value=None), \
                     patch("misora.save_bundle_story") as mock_save:
                    self.assertFalse(save_fn())
                    mock_save.assert_not_called()
                self.assertFalse(bundle_p.exists())
                self.assertEqual(len(list(app.backup_dir_path.glob("*"))), baks_before)

                with patch("misora.messagebox.askyesnocancel", return_value=True), \
                     patch("misora.messagebox.showerror") as mock_err:
                    self.assertFalse(save_fn())
                    mock_err.assert_called_once()
                self.assertTrue(app.open_documents[bundle_p]["dirty"])
                self.assertTrue(app.open_documents[bundle_p].get("stale_disk_diverged"))
                app.open_documents[bundle_p]["stale_disk_diverged"] = False
                app.open_documents[bundle_p]["source_fingerprint"] = stale_fp

                with patch("misora.messagebox.askyesnocancel", return_value=False), \
                     patch("misora.save_bundle_story", side_effect=_fake_write) as mock_save:
                    self.assertTrue(save_fn())
                    self.assertIsNone(mock_save.call_args.kwargs["expected_source_sha256"])
                self.assertTrue(bundle_p.is_file())
                self.assertFalse(app.open_documents[bundle_p]["dirty"])

    def test_05_layer2_toctou_catch_single_retry_no_dup_bak_no_showerror(self) -> None:
        """Layer 2 ExternalBundleModifiedError catch prompts without showerror and retries once with 1 .bak."""
        for mode in ("active", "inactive"):
            with self.subTest(mode=mode):
                bundle_p = (self.tmp_dir / f"toctou_{mode}.unity3d").resolve()
                bundle_p.write_bytes(b"LAYER1_MATCH")
                fp_init = compute_file_fingerprint(bundle_p)
                doc = _make_doc("TOCTOU edit")

                app = self._make_app()
                app.backup_dir_path = self.tmp_dir / f"baks_toctou_{mode}"
                app.open_documents[bundle_p] = {
                    "doc": doc,
                    "env": MagicMock(),
                    "obj": MagicMock(),
                    "is_bundle": True,
                    "dirty": True,
                    "plain_text": "",
                    "boxes_count": 1,
                    "current_box_idx": 0,
                    "is_box0_active": False,
                    "locked_box_uids": set(),
                    "modified_box_uids": set(),
                    "original_jp_by_uid": {},
                    "source_fingerprint": fp_init,
                }
                if mode == "active":
                    app.current_file_path = bundle_p
                    app.current_doc = doc
                    app.current_unity_env = app.open_documents[bundle_p]["env"]
                    app.current_text_obj = app.open_documents[bundle_p]["obj"]
                    app.is_bundle_file = True
                    app.is_dirty = True
                    app.txt_dialogue._text = "TOCTOU edit"
                    app.speaker_var.set("Hero")
                else:
                    app.current_file_path = (self.tmp_dir / f"other_{mode}.txt").resolve()

                save_fn = app.on_save if mode == "active" else (lambda: app._save_document_entry(bundle_p))

                # (a) Cancel on Layer 2 conflict -> returns False, ZERO showerror("Save Failed", ...)
                with patch("misora.save_bundle_story", side_effect=ExternalBundleModifiedError("race", path=bundle_p)), \
                     patch("misora.messagebox.askyesnocancel", return_value=None), \
                     patch("misora.messagebox.showerror") as mock_err:
                    self.assertFalse(save_fn())
                    mock_err.assert_not_called()

                # (b) Overwrite Anyway on Layer 2 conflict -> ONE retry with expected_source_sha256=None & 1 .bak total
                shutil.rmtree(app.backup_dir_path, ignore_errors=True)
                calls = []

                def _race_then_succeed(_env, _obj, _doc, out_p, **kwargs):
                    calls.append(kwargs.get("expected_source_sha256"))
                    if len(calls) == 1:
                        raise ExternalBundleModifiedError("race", path=out_p)
                    Path(out_p).write_bytes(b"RETRY_SAVED")
                    return 11

                with patch("misora.save_bundle_story", side_effect=_race_then_succeed), \
                     patch("misora.messagebox.askyesnocancel", return_value=False), \
                     patch("misora.messagebox.showerror") as mock_err:
                    self.assertTrue(save_fn())
                    mock_err.assert_not_called()

                self.assertEqual(calls, [fp_init.sha256, None])
                baks = list(app.backup_dir_path.glob("*"))
                self.assertEqual(len(baks), 1, f"Expected exactly 1 .bak file, got {baks}")
                self.assertEqual(app.open_documents[bundle_p]["source_fingerprint"], compute_file_fingerprint(bundle_p))

    def test_06_dec21_precedence_over_dec18_and_non_sticky_bypass(self) -> None:
        """DEC-21 evaluates before DEC-18; Overwrite skips DEC-18 once; failed Overwrite does not stick."""
        bundle_p = (self.tmp_dir / "diverged.unity3d").resolve()
        bundle_p.write_bytes(b"DISK_NEWER")
        old_fp = FileFingerprint(size=5, mtime_ns=12345, sha256="0" * 64)
        doc = _make_doc("Stale mem")

        app = self._make_app()
        app.open_documents[bundle_p] = {
            "doc": doc,
            "env": MagicMock(),
            "obj": MagicMock(),
            "is_bundle": True,
            "dirty": True,
            "stale_disk_diverged": True,
            "plain_text": "",
            "boxes_count": 1,
            "current_box_idx": 0,
            "is_box0_active": False,
            "locked_box_uids": set(),
            "modified_box_uids": set(),
            "original_jp_by_uid": {},
            "source_fingerprint": old_fp,
        }
        app.current_file_path = bundle_p
        app.current_doc = doc
        app.current_unity_env = app.open_documents[bundle_p]["env"]
        app.current_text_obj = app.open_documents[bundle_p]["obj"]
        app.is_bundle_file = True
        app.is_dirty = True
        app.txt_dialogue._text = "Stale mem"
        app.speaker_var.set("Hero")

        # (a) Failed DEC-21 Overwrite restores stale_disk_diverged=True and does NOT stick bypass_dec18
        with patch("misora.messagebox.askyesnocancel", return_value=False) as mock_ask, \
             patch("misora.save_bundle_story", side_effect=OSError("disk error")), \
             patch("misora.messagebox.showerror"):
            self.assertFalse(app.on_save())
            self.assertEqual(mock_ask.call_count, 1)
            self.assertIn("Disk Copy Diverged", mock_ask.call_args[0][0])
        self.assertTrue(app.open_documents[bundle_p]["stale_disk_diverged"])

        # Next Save still prompts DEC-21 first; Cancel aborts cleanly
        with patch("misora.messagebox.askyesnocancel", return_value=None) as mock_ask, \
             patch("misora.save_bundle_story") as mock_save:
            self.assertFalse(app.on_save())
            self.assertEqual(mock_ask.call_count, 1)
            self.assertIn("Disk Copy Diverged", mock_ask.call_args[0][0])
            mock_save.assert_not_called()

        # (b) Confirmed DEC-21 Overwrite fires ONLY 1 prompt, passes expected_source_sha256=None, refreshes fp
        def _write_ok(_env, _obj, _doc, out_p, **_kw):
            Path(out_p).write_bytes(b"DEC21_OVERWRITE_OK")
            return 18

        with patch("misora.messagebox.askyesnocancel", return_value=False) as mock_ask, \
             patch("misora.save_bundle_story", side_effect=_write_ok) as mock_save:
            self.assertTrue(app.on_save())
            self.assertEqual(mock_ask.call_count, 1)
            self.assertIsNone(mock_save.call_args.kwargs["expected_source_sha256"])
        self.assertFalse(app.open_documents[bundle_p]["stale_disk_diverged"])
        self.assertEqual(app.open_documents[bundle_p]["source_fingerprint"], compute_file_fingerprint(bundle_p))

    def test_07_all_six_refresh_paths_update_fingerprint(self) -> None:
        """All 6 .unity3d write/reload paths refresh entry['source_fingerprint']."""
        bundle_dir = self.tmp_dir / "bundles"
        bundle_dir.mkdir(parents=True, exist_ok=True)
        bundle_p = (bundle_dir / "six_paths.unity3d").resolve()
        app = self._make_app()
        app.folder_path_var.set(str(bundle_dir))

        # Path 1: open_file()
        bundle_p.write_bytes(b"V1")
        doc1 = _make_doc("Target V1")
        doc1._source_fingerprint = compute_file_fingerprint(bundle_p)
        with patch("misora.load_bundle_story", return_value=(doc1, MagicMock(), MagicMock(), "story")):
            self.assertTrue(app.open_file(bundle_p))
        self.assertEqual(app.open_documents[bundle_p]["source_fingerprint"], doc1._source_fingerprint)

        # Path 2: on_save()
        app.txt_dialogue._text = "Target V1"
        app.speaker_var.set("Hero")

        def _write_v2(_env, _obj, _doc, out_p, **_kw):
            Path(out_p).write_bytes(b"V2_ONSAVE")
            return 9

        with patch("misora.save_bundle_story", side_effect=_write_v2):
            self.assertTrue(app.on_save())
        self.assertEqual(app.open_documents[bundle_p]["source_fingerprint"], compute_file_fingerprint(bundle_p))

        # Path 3: _save_document_entry() (inactive)
        other_p = (self.tmp_dir / "other_active.txt").resolve()
        other_p.write_text("Other", encoding="utf-8")
        self.assertTrue(app.open_file(other_p))

        def _write_v3(_env, _obj, _doc, out_p, **_kw):
            Path(out_p).write_bytes(b"V3_ENTRY_SAVE")
            return 13

        with patch("misora.save_bundle_story", side_effect=_write_v3):
            self.assertTrue(app._save_document_entry(bundle_p))
        self.assertEqual(app.open_documents[bundle_p]["source_fingerprint"], compute_file_fingerprint(bundle_p))

        # Path 4a & 4b: reload_from_disk=True and _reload_diverged_entry_from_disk()
        bundle_p.write_bytes(b"V4A_RELOAD")
        doc4a = _make_doc("Target V4A")
        doc4a._source_fingerprint = compute_file_fingerprint(bundle_p)
        with patch("misora.load_bundle_story", return_value=(doc4a, MagicMock(), MagicMock(), "story")), \
             patch("misora.dispose_unity_env"):
            self.assertTrue(app.open_file(bundle_p, reload_from_disk=True))
        self.assertEqual(app.open_documents[bundle_p]["source_fingerprint"], doc4a._source_fingerprint)

        # Switch to other_p so bundle_p is genuinely inactive when _reload_diverged_entry_from_disk runs
        self.assertTrue(app.open_file(other_p))
        bundle_p.write_bytes(b"V4B_DIVERGED_RELOAD")
        doc4b = _make_doc("Target V4B")
        doc4b._source_fingerprint = compute_file_fingerprint(bundle_p)
        with patch("misora.load_bundle_story", return_value=(doc4b, MagicMock(), MagicMock(), "story")), \
             patch("misora.dispose_unity_env"):
            self.assertTrue(app._reload_diverged_entry_from_disk(bundle_p, app.open_documents[bundle_p]))
        self.assertEqual(app.open_documents[bundle_p]["source_fingerprint"], doc4b._source_fingerprint)

        # Path 5: on_replace_all() (passes rep_fp.sha256 to save_bundle_story & refreshes on post-write reload)
        app.search_var.set("Target")
        app.replace_var.set("Replaced")
        doc5_scan = _make_doc("Target V4B")
        doc5_rep = _make_doc("Target V4B")
        doc5_rep._source_fingerprint = doc4b._source_fingerprint
        doc5_rel = _make_doc("Replaced V4B")

        def _write_v5(_env, _obj, _doc, out_p, **_kw):
            Path(out_p).write_bytes(b"V5_REPLACE_ALL")
            return 14

        with patch("misora.load_bundle_story", side_effect=[
            (doc5_scan, MagicMock(), MagicMock(), "story"),
            (doc5_rep, MagicMock(), MagicMock(), "story"),
            (doc5_rel, MagicMock(), MagicMock(), "story"),
        ]), patch("misora.save_bundle_story", side_effect=_write_v5) as mock_save, \
             patch("misora.dispose_unity_env"), \
             patch("misora.messagebox.askyesno", return_value=True), \
             patch("misora.messagebox.showinfo"):
            app.on_replace_all()
        self.assertEqual(mock_save.call_args.kwargs["expected_source_sha256"], doc4b._source_fingerprint.sha256)
        self.assertEqual(app.open_documents[bundle_p]["source_fingerprint"], compute_file_fingerprint(bundle_p))

        # Path 6: _sync_open_bundle_after_disk_restore() (BulkFileDelta Undo/Redo, single load call)
        orig_bak = self.tmp_dir / "orig_v6.unity3d"
        mod_bak = self.tmp_dir / "mod_v6.unity3d"
        orig_bak.write_bytes(b"V6_RESTORED")
        mod_bak.write_bytes(b"V5_REPLACE_ALL")
        app._restore_bundle_atomic = lambda src, dst: Path(dst).write_bytes(Path(src).read_bytes())
        doc6 = _make_doc("Restored V6")
        delta = BulkFileDelta("Bulk restore", [(str(bundle_p), str(orig_bak), str(mod_bak), True)])
        with patch("misora.load_bundle_story", return_value=(doc6, MagicMock(), MagicMock(), "story")) as mock_load, \
             patch("misora.dispose_unity_env"):
            self.assertTrue(app._apply_delta(delta, reverse=True, refresh_ui=False))
        self.assertEqual(mock_load.call_count, 1)
        self.assertEqual(app.open_documents[bundle_p]["source_fingerprint"], compute_file_fingerprint(bundle_p))

    def test_08_multi_doc_exit_reentrancy_and_close_file_conflict_safety(self) -> None:
        """Multi-doc _on_app_exit() conflict abort + re-entrancy guard + close_file() conflict abort."""
        b_a = (self.tmp_dir / "doc_a.unity3d").resolve()
        b_b = (self.tmp_dir / "doc_b.unity3d").resolve()
        b_a.write_bytes(b"DOC_A_INIT")
        b_b.write_bytes(b"DOC_B_INIT")
        fp_a = compute_file_fingerprint(b_a)
        fp_b = compute_file_fingerprint(b_b)

        doc_a = _make_doc("A text")
        doc_b = _make_doc("B text")

        app = self._make_app()
        app.open_documents[b_a] = {
            "doc": doc_a, "env": MagicMock(), "obj": MagicMock(),
            "is_bundle": True, "dirty": True, "plain_text": "",
            "boxes_count": 1, "current_box_idx": 0, "is_box0_active": False,
            "locked_box_uids": set(), "modified_box_uids": set(), "original_jp_by_uid": {},
            "source_fingerprint": fp_a,
        }
        app.open_documents[b_b] = {
            "doc": doc_b, "env": MagicMock(), "obj": MagicMock(),
            "is_bundle": True, "dirty": True, "plain_text": "",
            "boxes_count": 1, "current_box_idx": 0, "is_box0_active": False,
            "locked_box_uids": set(), "modified_box_uids": set(), "original_jp_by_uid": {},
            "source_fingerprint": fp_b,
        }
        app.current_file_path = b_b
        app.current_doc = doc_b
        app.current_unity_env = app.open_documents[b_b]["env"]
        app.current_text_obj = app.open_documents[b_b]["obj"]
        app.is_bundle_file = True
        app.is_dirty = True
        app.txt_dialogue._text = "B text"
        app.speaker_var.set("Hero")

        # External edit on Doc B only
        b_b.write_bytes(b"DOC_B_EXTERNAL_CHANGE")

        def _save_a(_env, _obj, _doc, out_p, **_kw):
            Path(out_p).write_bytes(b"DOC_A_SAVED")
            return 11

        # (a) _on_app_exit(): Doc A saves cleanly; Doc B conflict -> Cancel aborts exit, resets _exit_in_progress,
        #     and re-entrancy call during prompt is blocked.
        reentrant_attempted = []

        def _prompt_with_reentrancy(title, *_args, **_kw):
            if len(reentrant_attempted) == 0:
                reentrant_attempted.append(True)
                app._on_app_exit()  # must be blocked by _exit_in_progress!
            if "External Bundle Modified" in title:
                return None  # Cancel on Doc B conflict
            return True  # Save on exit prompt

        with patch("misora.messagebox.askyesnocancel", side_effect=_prompt_with_reentrancy) as mock_ask, \
             patch("misora.save_bundle_story", side_effect=_save_a):
            app._on_app_exit()

        app.destroy.assert_not_called()
        self.assertFalse(app._exit_in_progress)
        self.assertFalse(app.open_documents[b_a]["dirty"])
        self.assertEqual(app.open_documents[b_a]["source_fingerprint"], compute_file_fingerprint(b_a))
        self.assertTrue(app.open_documents[b_b]["dirty"])
        self.assertEqual(mock_ask.call_count, 3)  # Save A? -> Save B? -> Conflict B (re-entrant call added 0)

        # (b) _on_app_exit() with Reload on Doc B conflict also aborts exit cleanly
        reloaded_b = _make_doc("B reloaded")
        reloaded_b._source_fingerprint = compute_file_fingerprint(b_b)
        with patch("misora.messagebox.askyesnocancel", side_effect=[True, True]), \
             patch("misora.load_bundle_story", return_value=(reloaded_b, MagicMock(), MagicMock(), "story")), \
             patch("misora.dispose_unity_env"):
            app._on_app_exit()
        app.destroy.assert_not_called()
        self.assertFalse(app._exit_in_progress)
        self.assertIs(app.current_doc, reloaded_b)
        self.assertFalse(app.is_dirty)

        # (c) close_file() on dirty conflicting bundle with Save -> Cancel keeps tab open
        app.is_dirty = True
        app.open_documents[b_b]["dirty"] = True
        b_b.write_bytes(b"DOC_B_EXTERNAL_CHANGE_2")
        with patch("misora.messagebox.askyesnocancel", side_effect=[True, None]):
            self.assertFalse(app.close_file(b_b))
        self.assertIn(b_b, app.open_documents)

    def test_09_w4_bulk_bundle_replay_refusal_and_diverged_reload_parity(self) -> None:
        """S04-B01/B13: BulkFileDelta refuses externally edited/missing-backup bundles; diverged bundle reload refreshes metadata, lifetime, and history."""
        b1 = (self.tmp_dir / "b1.unity3d").resolve()
        b2 = (self.tmp_dir / "b2.unity3d").resolve()
        b1.write_bytes(b"B1_AFTER")
        b2.write_bytes(b"B2_EXTERNAL_EDIT")
        orig1 = self.tmp_dir / "b1.orig"
        mod1 = self.tmp_dir / "b1.mod"
        orig2 = self.tmp_dir / "b2.orig"
        mod2 = self.tmp_dir / "b2.mod"
        orig1.write_bytes(b"B1_BEFORE")
        mod1.write_bytes(b"B1_AFTER")
        orig2.write_bytes(b"B2_BEFORE")
        mod2.write_bytes(b"B2_AFTER")

        app = self._make_app()
        delta = BulkFileDelta(
            "Two-bundle replace",
            [(str(b1), str(orig1), str(mod1), True), (str(b2), str(orig2), str(mod2), True)],
        )
        # Second bundle externally edited -> refused before modifying first bundle
        self.assertFalse(app._apply_delta(delta, reverse=True, refresh_ui=False))
        self.assertEqual(b1.read_bytes(), b"B1_AFTER")
        self.assertEqual(b2.read_bytes(), b"B2_EXTERNAL_EDIT")

        # Missing backup -> refused cleanly
        orig1.unlink()
        b2.write_bytes(b"B2_AFTER")
        self.assertFalse(app._apply_delta(delta, reverse=True, refresh_ui=False))
        self.assertEqual(b1.read_bytes(), b"B1_AFTER")

        # S04-B13: _reload_diverged_entry_from_disk refreshes original_metadata, rotates glossary_lifetime_id, and prunes undo
        doc_old = _make_doc("Old")
        doc_new = _make_doc("Reloaded")
        doc_new._source_fingerprint = compute_file_fingerprint(b2)
        old_env = MagicMock()
        app.open_documents[b2] = {
            "doc": doc_old, "env": old_env, "obj": MagicMock(),
            "is_bundle": True, "dirty": True, "stale_disk_diverged": True,
            "glossary_lifetime_id": "old-life", "original_metadata": {"title": "Stale"},
            "locked_box_uids": set(), "modified_box_uids": set(), "original_jp_by_uid": {},
            "source_fingerprint": compute_file_fingerprint(b1),
        }
        app.undo_journal.record(BulkFileDelta("old-op", [(str(b2), "a", "b")]), label="old")
        app._original_metadata_by_path = {}
        app._invalidate_glossary_lifetime = MagicMock()
        app._new_doc_lifetime_id = MagicMock(return_value="new-life")
        with patch("misora.load_bundle_story", return_value=(doc_new, MagicMock(), MagicMock(), "story")), \
             patch("misora.dispose_unity_env"):
            self.assertTrue(app._reload_diverged_entry_from_disk(b2, app.open_documents[b2]))
        self.assertEqual(app.open_documents[b2]["glossary_lifetime_id"], "new-life")
        app._invalidate_glossary_lifetime.assert_called_once_with("old-life")
        self.assertIn("original_metadata", app.open_documents[b2])
        self.assertEqual(app.undo_journal.get_undo_depth(b2), 0)


if __name__ == "__main__":
    unittest.main()
