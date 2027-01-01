"""PA-05a behavioral contract, no display or game assets required."""
import hashlib
import inspect
import json
import re
import os
from pathlib import Path
import queue
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import misora
from core.mtl_engine import MTLConfig, MTLEngine
from core.story_ast import Record, StoryDocument
from core.text_encoding import detect_encoding_and_decode
from core.xuat_cleanup import _write_combined_archive, _write_per_source_archive
from core.xuat_index import (
    ACTIVE, ARCHIVE, BACKUP, CacheSnapshot, CacheSources, ConflictChoices,
    CacheState, ScanHealth, read_indexed_source,
    build_xuat_index, match_box, resolve_xuat_text_roots,
)
from ui.theme_utils import wcag_contrast_ratio
from ui import xuat_cache
from ui.xuat_cache import ENGINE, PILLS, lookup, valid

ROOT = Path(__file__).resolve().parents[1]


class TestProvenance(unittest.TestCase):
    def setUp(self):
        self.confirm_paid = self.enterContext(patch(
            "ui.dialogs.mtl_assistant_dialog.messagebox.askyesno", return_value=True,
        ))
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.game = self.root / "BepInEx" / "Translation" / "en" / "Text"
        self.backup = self.root / BACKUP
        self.archive = self.root / "archive"
        for path in (self.game, self.backup, self.archive):
            path.mkdir(parents=True)
        self.sources = CacheSources(True, self.backup, self.archive)
        self.file = self.game / "story.txt"
        self.file.write_text("空=Sky\n空=Sky\n", encoding="utf8")

    def build(self, previous=None):
        game = build_xuat_index([self.root], previous=previous.game if previous else None)
        return CacheSnapshot.build(self.sources, game, previous)

    def archive_file(self):
        dec = detect_encoding_and_decode("海=Sea\n".encode())
        dest = self.archive / "combined.xuat.old"
        _write_combined_archive(dest, [
            (self.file, "a.txt", dec, ["空=Sky"]),
            (self.file, "b.txt", dec, ["海=Sea"]),
        ], "operation", "2026-12-14", "story", "test")
        return dest

    def test_all_tiers_and_distinct_physical_rows(self):
        self.file.write_text("空=Sky\n空=Sky\n 空 =Heaven\n[FF0000]空[-]=Blue", encoding="utf8")
        (self.backup/"export.txt").write_text("空=Air", encoding="utf8")
        self.archive_file()
        snapshot = self.build()
        match = match_box(snapshot, 1, "edited", {1:"空"})
        self.assertEqual([(r.category, r.line_number) for r in match.rows],
                         [(ACTIVE, 1), (ACTIVE, 2), (ACTIVE, 3), (ACTIVE, 4), (BACKUP, 1), (ARCHIVE, 2)])
        self.assertTrue(match.conflict)
        self.assertIsNone(match.preferred)
        self.assertEqual(snapshot.game.lookup_translation("空"), "Sky")
        for engine, cache in (("Google", True), (ENGINE, False), (ENGINE, True)):
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                MTLEngine(MTLConfig(active_engine=engine, use_xuat_cache=cache)).translate("空", xuat_cache=snapshot)

    def test_agreement_and_disabled_sources(self):
        (self.backup/"export.txt").write_text("空=Sky", encoding="utf8")
        self.archive_file()
        for active, backup, category in [(True,self.backup,ACTIVE), (False,self.backup,BACKUP), (False,None,ARCHIVE)]:
            self.sources = CacheSources(active, backup, self.archive)
            match = match_box(self.build(), 7, "空", {})
            self.assertFalse(match.conflict)
            self.assertEqual(match.preferred.category, category)
        self.assertFalse(match_box(self.build(), 8, "unknown", {}).rows)

    def test_archive_blocks_labels_and_physical_lines(self):
        combined = self.archive_file()
        per_file = self.archive/"old.xuat.old"
        dec = detect_encoding_and_decode("鍵=Key\r\n".encode("utf-16"))
        for label in ("original.txt", "second.txt"):
            _write_per_source_archive(per_file, label, dec, ["鍵=Key"], "op", "date", "story", "reason")
        (self.archive/"invalid.xuat.old").write_text("鍵=Wrong\n# [bad]\n海=Wrong", encoding="utf8")
        cache = self.build()
        sea, = cache.lookup_provenance("海")
        self.assertEqual((sea.file_path, sea.line_number, sea.source_label), (combined,5,"b.txt"))
        self.assertEqual([(r.line_number,r.source_label) for r in cache.lookup_provenance("鍵")],
                         [(2,"original.txt"),(4,"second.txt")])

    def test_fence_and_no_reingestion(self):
        bad = self.game / BACKUP
        bad.mkdir()
        (bad/"bad.txt").write_text("bad=Bad")
        (self.game/"renamed.txt").write_bytes(self.archive_file().read_bytes())
        (self.game/"old.xuat.old").write_bytes((self.archive/"combined.xuat.old").read_bytes())
        (self.backup/"other.misora.json").write_text("bad=json")
        self.assertEqual(resolve_xuat_text_roots([self.backup, self.archive]), [])
        cache = self.build()
        self.assertEqual(cache.game.files_indexed, [self.file])
        self.assertFalse(cache.lookup_provenance("bad"))
        self.sources = CacheSources(False,bad,self.game)
        self.assertFalse(self.build().lookup_provenance("海"))
        self.sources = CacheSources(False,self.root,None)
        with self.assertRaises(ValueError):
            self.build()

    def test_resolved_alias_rejected(self):
        alias = self.backup/"alias.txt"
        original = Path.resolve

        def resolve(path, *args, **kwargs):
            return self.file if path == alias else original(path, *args, **kwargs)

        alias.write_text("bad=alias")
        with patch.object(Path,"resolve",resolve):
            self.assertFalse(self.build().lookup_provenance("bad"))

    def test_unchanged_files_are_never_rehashed(self):
        self.archive_file()
        export = self.backup/"existing.txt"
        export.write_text("a=AAA")
        first = self.build()
        with patch("core.xuat_index.hashlib.sha256", wraps=hashlib.sha256) as sha:
            self.assertEqual(self.build(first), first)
            sha.assert_not_called()
            stamp = export.stat().st_mtime_ns
            export.write_text("a=BBB")
            os.utime(export, ns=(stamp,stamp+2_000_000_000))
            second = self.build(first)
            self.assertEqual(sha.call_count,1)
            self.assertEqual(second.lookup_provenance("a")[0].value,"BBB")
            self.assertEqual(first.lookup_provenance("a")[0].value,"AAA")
            export.unlink()
            # Exercise size alone. The previous fixture was exactly the same
            # byte length as the CRLF original and could share its timestamp.
            old = self.file.stat()
            self.file.write_text("new=changed", encoding="utf8")
            os.utime(self.file, ns=(old.st_atime_ns, old.st_mtime_ns))
            self.assertNotEqual(self.file.stat().st_size, old.st_size)
            (self.game/"added.txt").write_text("add=added")
            third = self.build(second)
            self.assertEqual(sha.call_count,3)
            self.assertEqual(third.lookup_provenance("new")[0].value, "changed")
            self.assertFalse(third.lookup_provenance("a"))
            self.assertEqual(third.lookup_provenance("add")[0].value,"added")

    def test_jp_and_drift(self):
        cache = self.build()
        manager = Mock()
        manager.get_jp_key.return_value = "空"
        for mapping, sync in (({1:"空"},None), ({},manager)):
            match = match_box(cache,1,"changed",mapping,sync)
            self.assertTrue(match.registered)
            self.assertEqual(match.preferred.value,"Sky")
        fallback = match_box(cache,1,"空",{})
        self.assertFalse(fallback.registered)
        self.assertIsNone(fallback.group)
        with self.assertRaises(ValueError):
            ConflictChoices().choose(fallback, fallback.rows[0], group=True)

    def test_apply_all_preserves_override_skips_unresolved_and_stale(self):
        (self.backup/"alt.txt").write_text("空=Air",encoding="utf8")
        records = []
        for i in range(20):
            records.extend([Record(cmd_id=6,cmd_name="print",args=["Yui","空"]),
                            Record(cmd_id=10,cmd_name="touch",args=[])])
        doc = StoryDocument(records)
        app = misora.MisoraApp.__new__(misora.MisoraApp)
        app.current_doc, app.current_file_path = doc, self.root/"story.txt"
        app._original_jp_by_uid = {misora._get_box_uid(b):"空" for b in doc.boxes}
        app.sync_manager = None
        app.xuat_entries = self.build()
        app._cache_sources = lambda: self.sources
        app._xuat_loading = False
        app._xuat_revision, app._mtl_all_batch_gen = 5, 3
        app._mtl_all_results, app._mtl_all_statuses, app._xuat_choices = {}, {}, {}
        app._mtl_drawer_cache = {(ENGINE,misora._hash_mtl_source("空")):"WRONG"}
        app.var_mtl_all_engine = SimpleNamespace(get=lambda:ENGINE)
        app.is_box_locked = lambda i:False
        app._modified_boxes = set()
        app.undo_journal = misora.MasterUndoJournal()
        app.undo_journal.set_active_file(str(app.current_file_path))
        for method in ("_flush_mtl_all_scratchpad","_flush_quick_edit_session",
                       "_track_modified_box_uid","_dirty_state_changed","_mark_document_dirty",
                       "show_toast","_update_views"):
            setattr(app,method,Mock())
        choices = ConflictChoices()
        matches = [lookup(app, b) for b in doc.boxes]
        choices.choose(matches[6], matches[6].rows[-1])
        choices.choose(matches[0], matches[0].rows[0], group=True)
        for i,m in enumerate(matches):
            ctx = app._mtl_all_ctx_key(m.uid, ENGINE)
            row = choices.selected(m)
            if i == 19:
                continue
            app._xuat_choices[ctx] = (4 if i==18 else 5, 2 if i==17 else 3, m, row)
            app._mtl_all_results[ctx] = row.value
        doc.inject_box(16,"Yui","edited")
        self.assertFalse(valid(app,doc.boxes[16]))
        self.assertEqual(app._on_mtl_all_script_apply_all(),16)
        self.assertEqual(app.undo_journal.get_undo_depth(app.current_file_path), 1)
        values = [b.clean_text for b in doc.boxes]
        self.assertEqual(values[6],"Air")
        self.assertEqual(values.count("Sky"),15)
        self.assertEqual(values[16:],["edited","空","空","空"])

    def test_generation_supersedes_empty_roots_and_sync(self):
        app = misora.MisoraApp.__new__(misora.MisoraApp)
        app._xuat_index_seq = 9
        app._xuat_loading = app._destroyed = False
        app._xuat_index_poll_id = None
        app._xuat_index_cancel = token = threading.Event()
        app._xuat_index_queue = queue.Queue()
        app._xuat_revision = 0
        app._mtl_all_results, app._mtl_all_statuses, app._mtl_all_errors = {},{},{}
        app._mtl_drawer_cards, app._xuat_choices = {},{}
        app._progress_mgr = app.xuat_entries = app.xuat_index = None
        app._cache_sources = lambda: self.sources
        self.sources = CacheSources()
        app._get_xuat_index_roots = lambda:[]
        old, current = Mock(), Mock()
        app._xuat_on_superseded = cleanup = Mock()
        app._xuat_index_callbacks = [(9,old)]
        app._refresh_xuat_index_async(current)
        current.assert_called_once_with(None,None)
        self.assertTrue(token.is_set())
        app._get_xuat_index_roots = lambda:[self.game]
        app._xuat_index_callbacks.append((10,old))
        app._get_or_build_xuat_index()
        self.assertEqual(app._xuat_index_seq,11)
        app.winfo_exists = lambda:True
        app._xuat_index_callbacks.append((11,current))
        app._xuat_index_queue.put(("xuat_index_ready",11,self.build()))
        app._xuat_index_queue.put(("xuat_index_ready",9,None))
        app._poll_xuat_index_queue()
        old.assert_not_called()
        cleanup.assert_called_once_with()
        self.assertEqual(current.call_count,2)
        self.assertTrue(app.xuat_entries)

    def _legacy_dialogs(self):
        # Reuse the established MAP-017 host and batch harness with a real story and undo journal.
        from tests.test_stab_w1_10_batch_rawbytes_mock_deepcopy import TestStabW110BatchRawbytesMockDeepcopy as Harness

        doc = Harness._make_doc(["Edited", "Edited", "Edited"])
        app, batch = Harness._make_batch_app_and_dialog(doc, self.root / "story.txt")
        app._xuat_index_seq = app._xuat_revision = 1
        app._xuat_loading = False
        app._cache_sources = lambda: self.sources
        app.xuat_entries = self.build()

        def discover(on_ready, on_superseded):
            app._xuat_index_seq += 1
            app.xuat_entries = self.build(app.xuat_entries)
            on_ready(app.xuat_entries.game, None)

        app._refresh_xuat_index_async = discover
        app._original_jp_by_uid = {b.uid: "空" for b in doc.boxes}
        app._original_jp_by_uid[doc.boxes[-1].uid] = "雪"
        app.mtl_config.use_xuat_cache = True
        batch.var_engine = SimpleNamespace(get=lambda: ENGINE)
        assistant = misora.TranslatorAssistantDialog.__new__(misora.TranslatorAssistantDialog)
        assistant.app = app
        assistant._req_seq = 0
        assistant._preview_source = None
        assistant.worker_queue = queue.Queue()
        assistant.var_engine = batch.var_engine
        assistant.txt_trans = Mock()
        assistant.lbl_status = Mock()
        assistant.winfo_exists = lambda: True
        assistant._schedule_poll = Mock()
        return app, assistant, batch

    def test_assistant_checks_jp_key_queued_preview_use_and_apply(self):
        app, dlg, _ = self._legacy_dialogs()
        with patch.object(misora, "translate_async") as dispatch:
            dlg._on_translate()
            app._xuat_index_seq += 1
            dlg._poll_worker_queue()
            dlg.txt_trans.insert.assert_not_called()
            dlg._on_translate()
            dlg._poll_worker_queue()
            dlg.txt_trans.insert.assert_called_once_with("1.0", "Sky")
            dispatch.assert_not_called()
            dlg._on_translate()
            _, meta, value = dlg.worker_queue.get_nowait()
            app._xuat_revision += 1
            dlg._use_comp_text(value, meta)
            self.assertEqual(dlg.txt_trans.insert.call_count, 1)
            self.assertFalse(dlg._on_apply())
            self.assertEqual(app.current_doc.boxes[0].clean_text, "Edited")

    def test_dialog_conflict_never_falls_through_to_network(self):
        (self.backup / "saved.txt").write_text("空=Air", encoding="utf8")
        app, dlg, batch = self._legacy_dialogs()
        app._original_jp_by_uid[app.current_doc.boxes[2].uid] = "空"
        dlg.var_engine = batch.var_engine = SimpleNamespace(get=lambda: "Google")
        with patch("ui.xuat_cache.review_matches", return_value=ConflictChoices()) as review, \
                patch.object(misora, "translate_async") as dispatch, \
                patch.object(misora.MTLEngine, "translate") as translate:
            dlg._on_translate()
            dlg._poll_worker_queue()
            dlg.txt_trans.insert.assert_not_called()
            batch._start_batch()
            self.assertEqual(review.call_count, 2)
            self.assertEqual(len(review.call_args.args[1]), 3)
            self.assertFalse(batch._batch_open)
            dispatch.assert_not_called()
            translate.assert_not_called()

    def test_legacy_batch_review_skips_stale_rows_preserves_individual_choices(self):
        (self.backup / "saved.txt").write_text("空=Air", encoding="utf8")
        app, _, batch = self._legacy_dialogs()

        def choose(parent, items):
            picks = ConflictChoices()
            first, second = items[0][1], items[1][1]
            picks.choose(second, second.rows[-1])
            picks.choose(first, first.rows[0], group=True)
            return picks

        class InlineThread:
            def __init__(self, target, daemon):
                self.start = target

        with patch("ui.xuat_cache.review_matches", side_effect=choose) as review, \
                patch("ui.dialogs.mtl.threading.Thread", InlineThread):
            batch._start_batch()
            app._xuat_revision += 1
            batch._poll_worker_queue()
            self.assertEqual(batch._cache_stale, 2)
            self.assertEqual(batch._applied_count, 0)
            batch._start_batch()
            batch._poll_worker_queue()
            self.assertEqual(review.call_count, 2)
            self.assertEqual([b.clean_text for b in app.current_doc.boxes], ["Sky", "Air", "Edited"])
            self.assertEqual(batch._applied_count, 2)
            self.assertFalse(batch._batch_open)
            self.assertTrue(app.undo_journal.can_undo())

    def _host(self):
        harness, _, _ = self._legacy_dialogs()
        app = misora.MisoraApp.__new__(misora.MisoraApp)
        vars(app).update(vars(harness))
        app._xuat_state = CacheState.UNINITIALIZED
        app.xuat_search_roots = [self.game]
        app._mtl_request_seq = app._mtl_pending = 0
        app._mtl_poll_job = app._xuat_index_poll_id = app._xuat_index_cancel = None
        app._xuat_index_queue, app._mtl_queue = queue.Queue(), queue.Queue()
        app._xuat_index_callbacks = []
        app._mtl_all_results, app._mtl_all_statuses, app._mtl_all_errors = {}, {}, {}
        app._mtl_drawer_cards, app._xuat_choices = {}, {}
        app._mtl_drawer_mode = "dialogue"
        app._destroyed = app.is_box0_active = False
        app._progress_mgr = app.xuat_entries = app.xuat_index = app.sync_manager = None
        app.lbl_status = Mock()
        app.winfo_exists = lambda: True
        app.after, app.after_cancel = Mock(return_value="id"), Mock()
        del app._refresh_xuat_index_async
        return app

    def _drain(self, app):
        app._xuat_index_thread.join(5)
        self.assertFalse(app._xuat_index_thread.is_alive())
        app._poll_xuat_index_queue()
        self.assertFalse(app._xuat_loading)

    def test_f8_cold_start_conflict_failure_retry_and_verified_miss(self):
        app = self._host()
        app.mtl_config.active_engine = "Google"
        thread_ids = []
        original = Path.stat

        def checked(path, *args, **kwargs):
            thread_ids.append(threading.get_ident())
            return original(path, *args, **kwargs)

        with patch.object(misora, "translate_async") as provider:
            with patch.object(Path, "stat", checked):
                app.on_translate_current_box()
                self.assertEqual(app._xuat_state, CacheState.LOADING)
                provider.assert_not_called()
                self._drain(app)
            self.assertTrue(thread_ids)
            self.assertNotIn(threading.get_ident(), thread_ids)
            self.assertEqual(app._xuat_state, CacheState.READY_WITH_DATA)
            self.assertEqual(app._mtl_queue.get_nowait()[2], "Sky")
            provider.assert_not_called()
            (self.backup/"alt.txt").write_text("空=Air", encoding="utf8")
            with patch.object(xuat_cache, "review_matches", return_value=None):
                app.on_translate_current_box()
                self._drain(app)
            provider.assert_not_called()
            self.assertIn("cancelled", app.lbl_status.config.call_args.kwargs["text"])
            with patch.object(misora, "build_xuat_index", side_effect=PermissionError("sharing")):
                app.on_translate_current_box()
                self._drain(app)
            self.assertEqual(app._xuat_state, CacheState.FAILED)
            self.assertIn("sharing", app.lbl_status.config.call_args.kwargs["text"])
            provider.assert_not_called()
            (self.backup/"alt.txt").unlink()
            self.file.unlink()
            app.on_translate_current_box()
            provider.assert_not_called()
            self._drain(app)
            self.assertEqual(app._xuat_state, CacheState.READY_EMPTY)
            provider.assert_called_once()

    def test_category_totals_before_legacy_import(self):
        app = self._host()
        self.file.unlink()
        (self.backup/"saved.txt").write_text("A=B")
        mgr = app._progress_mgr = Mock()
        mgr._progress_lock = threading.Lock()
        mgr._latest_progress = {}
        order = []
        mgr.complete.side_effect = lambda *args: order.append(args[-1])
        app._refresh_xuat_index_async(lambda idx, err: order.append((idx, err)))
        self._drain(app)
        self.assertIn(f"{BACKUP}: 1 entry", order[0])
        self.assertEqual(order[1], (app.xuat_entries.game, None))
        self.assertEqual(app.xuat_index.entries_read, 0)

    def test_incomplete_read_and_traversal_block_selection_apply_and_dispatch(self):
        app = self._host()
        export = self.backup/"locked.txt"
        export.write_text("空=Air", encoding="utf8")
        app.mtl_config.active_engine = "Google"
        app._refresh_xuat_index_async()
        self._drain(app)
        old = lookup(app, app.current_doc.boxes[0])
        picks = ConflictChoices()
        picks.choose(old, old.rows[0])
        original_open = Path.open
        original_scan = os.scandir

        def locked(path, *args, **kwargs):
            if path == export:
                raise PermissionError(13, "sharing violation", str(path), 32)
            return original_open(path, *args, **kwargs)

        def denied(path):
            if Path(path) == self.backup:
                raise PermissionError("traversal refused")
            return original_scan(path)

        for fault in (patch.object(Path, "open", locked), patch.object(os, "scandir", denied)):
            with fault, patch.object(misora, "translate_async") as dispatch:
                app.on_translate_current_box()
                self._drain(app)
                dispatch.assert_not_called()
                snapshot = app.xuat_entries
                self.assertEqual(snapshot.backup.health, ScanHealth.ERROR)
                self.assertIn(BACKUP, app.lbl_status.config.call_args.kwargs["text"])
                self.assertEqual(snapshot.state, CacheState.FAILED)
                self.assertEqual(snapshot.game.lookup_translation("空"), "Sky")
                match = lookup(app, app.current_doc.boxes[0])
                self.assertTrue(match.rows)
                self.assertIsNone(match.preferred)
                self.assertIsNone(picks.selected(match))
                with self.assertRaises(ValueError):
                    picks.choose(match, match.rows[0])
                self.assertFalse(valid(app, app.current_doc.boxes[0]))
                self.assertFalse(xuat_cache.card_valid(app, app.current_doc.boxes[0], {"source": old.rows[0]}))
                engine = MTLEngine(app.mtl_config)
                with patch.object(engine, "_translate_google") as provider:
                    for cache in (None, snapshot, CacheSnapshot(CacheSources(False, self.backup),
                                                               snapshot.game, snapshot.backup, snapshot.archive)):
                        with self.assertRaisesRegex(ValueError, "incomplete"):
                            engine.translate("missing", xuat_cache=cache)
                    provider.assert_not_called()
        self.sources = CacheSources(True, None, self.archive)
        app._refresh_xuat_index_async()
        self._drain(app)
        self.assertTrue(xuat_cache.usable(app))

    def test_optional_missing_cancelled_and_alias_policy(self):
        self.backup.rmdir()
        self.assertEqual(self.build().backup.health, ScanHealth.MISSING)
        cancel = threading.Event()
        cancel.set()
        self.assertEqual(build_xuat_index([self.game], cancel_event=cancel).health, ScanHealth.CANCELLED)
        aliases = [self.game, self.file]
        if os.name == "nt":
            aliases += [Path(str(self.game).upper()), Path("\\\\?\\" + str(self.game))]
        index = build_xuat_index(aliases)
        self.assertEqual(index.files_indexed, [self.file])
        self.assertEqual(list(index.file_fingerprints), [self.file])
        self.assertEqual(len(index.lookup_provenance("空")), 2)
        alias = self.game / "hard.txt"
        os.link(self.file, alias)
        self.assertEqual(build_xuat_index([self.game]).health, ScanHealth.EXCLUDED)
        self.assertFalse(build_xuat_index([self.game]).entries)

    def test_actual_open_swap_rejected_for_scan_and_viewer(self):
        outside = self.root / "outside.txt"
        outside.write_bytes(self.file.read_bytes())
        snapshot = self.build()
        row = snapshot.game.entries[0]
        original = Path.open

        def redirect(path, *args, **kwargs):
            return original(outside if path == self.file else path, *args, **kwargs)

        with patch.object(Path, "open", redirect):
            changed = self.build(snapshot)
            self.assertFalse(changed.complete)
            self.assertFalse(changed.game.files_indexed)
            with self.assertRaisesRegex(ValueError, "replaced"):
                read_indexed_source(snapshot.game, row)

    def test_legacy_disk_refresh_and_added_conflict_each_request(self):
        class Inline:
            def __init__(self, target, daemon):
                self.start = target

        for action in ("translate", "fetch", "batch"):
            for conflict in (False, True):
                with self.subTest(action=action, conflict=conflict):
                    self.file.write_text("空=Sky", encoding="utf8")
                    other = self.backup/"new.txt"
                    other.unlink(missing_ok=True)
                    app, dlg, batch = self._legacy_dialogs()
                    app._original_jp_by_uid = {b.uid: "空" for b in app.current_doc.boxes}
                    dlg.var_engine = batch.var_engine = SimpleNamespace(get=lambda: "Google")
                    dlg.comp_frame = Mock()
                    dlg.comp_frame.winfo_children.return_value = []
                    dlg._comp_widgets = {}
                    app.theme = misora.THEME_PRESETS["Misora Classic (Dark)"]
                    (other if conflict else self.file).write_text("空=Changed", encoding="utf8")
                    with (patch("ui.dialogs.mtl.tk.Frame"), patch("ui.dialogs.mtl.tk.Label"),
                          patch("ui.dialogs.mtl.ttk.Button"), patch("ui.dialogs.mtl.threading.Thread", Inline),
                          patch.object(misora, "translate_async") as provider,
                          patch.object(misora.MTLEngine, "translate") as engine,
                          patch.object(xuat_cache, "review_matches", return_value=ConflictChoices()) as review):
                        if action == "translate":
                            dlg._on_translate()
                            dlg._poll_worker_queue()
                            if conflict:
                                dlg.txt_trans.insert.assert_not_called()
                            else:
                                dlg.txt_trans.insert.assert_called_once_with("1.0", "Changed")
                        elif action == "fetch":
                            dlg._on_fetch_all()
                            results = list(dlg.worker_queue.queue)
                            self.assertEqual(len(results), 5)
                            self.assertTrue(all(r[3] == (not conflict) for r in results))
                            if not conflict:
                                self.assertTrue(all(r[4] == "Changed" for r in results))
                        else:
                            batch._start_batch()
                            if conflict:
                                self.assertFalse(batch._batch_open)
                            else:
                                batch._poll_worker_queue()
                                self.assertEqual([b.clean_text for b in app.current_doc.boxes], ["Changed"]*3)
                        self.assertEqual(review.call_args.args[1][0][1].conflict, conflict)
                        provider.assert_not_called()
                        engine.assert_not_called()

    def test_legacy_cold_discovery_terminal_ownership_and_destroyed_widgets(self):
        app, dlg, batch = self._legacy_dialogs()
        app.xuat_entries = None
        pending = []
        app._refresh_xuat_index_async = lambda **kw: pending.append(kw)
        dlg.btn_translate = Mock()
        dlg.var_engine = SimpleNamespace(get=lambda: "Google")
        with patch.object(misora, "translate_async") as provider:
            dlg._on_translate()
            dlg._on_translate()
            pending[0]["on_superseded"]()
            dlg.btn_translate.config.assert_called_with(state="disabled")
            pending[1]["on_ready"](None, "access error")
            dlg.btn_translate.config.assert_called_with(state="normal")
            dlg.lbl_status.config.assert_called_with(text="XUAT: access error")
            provider.assert_not_called()
            dlg._on_translate()
            provider.assert_not_called()
            self.file.unlink()
            app.xuat_entries = self.build()
            pending[2]["on_ready"](app.xuat_entries.game, None)
            provider.assert_called_once()
        batch.btn_start = Mock()
        batch._start_batch()
        batch.btn_start.config.assert_called_with(state="disabled")
        pending[-1]["on_superseded"]()
        batch.btn_start.config.assert_called_with(state="normal")
        self.assertFalse(batch._batch_open)
        self.assertIn("self._cache_skipped = self._cache_stale = self._cache_fallbacks = 0",
                      inspect.getsource(misora.BatchTranslateDialog.__init__))
        label, button = Mock(), Mock()
        label.winfo_exists.return_value = False
        dlg._comp_widgets = {"Google": (label, button)}
        for eng in ("unknown", "Google"):
            dlg.worker_queue.put(("fetch_all_result", (None,)*7, eng, True, "ignored"))
        with patch.object(dlg, "_request_current", return_value=True):
            dlg._poll_worker_queue()
        label.config.assert_not_called()
        button.config.assert_not_called()

    def test_terminal_once_on_cancel_error_or_supersession(self):
        app = self._host()
        for reason, status in [("Refresh cancelled", "cancelled"), ("failed", "failed"), (None, "superseded")]:
            pending, terminal = Mock(return_value=app._xuat_index_seq), Mock()
            app._refresh_xuat_index_async = pending
            xuat_cache.refresh(app, [(0, app.current_doc.boxes[0])], on_terminal=terminal)
            callbacks = pending.call_args.kwargs
            if reason:
                callbacks["on_ready"](None, reason)
            callbacks["on_superseded"]()
            callbacks["on_ready"](None, "late failure")
            terminal.assert_called_once()
            self.assertEqual(terminal.call_args.args[0], status)

    def test_symlink_exclusion_preserves_real_root_and_surviving_rows(self):
        from core.xuat_index import _canonical
        import stat
        fake = self.backup / "linked.txt"
        fake.write_text("A=B")
        lstat = Path.lstat

        def linked(path):
            if path == fake:
                return SimpleNamespace(st_mode=stat.S_IFLNK)
            return lstat(path)

        with patch.object(Path, "lstat", linked):
            with self.assertRaises(ValueError):
                _canonical(fake, BACKUP)
            snapshot = self.build()
            self.assertEqual(snapshot.backup.health, ScanHealth.EXCLUDED)
            self.assertFalse(snapshot.lookup_provenance("A"))
            self.assertTrue(snapshot.lookup_provenance("空"))

    def test_identical_clock_tick_does_not_reuse_different_bytes(self):
        from core.xuat_index import _verify_open
        with patch("core.xuat_index.time.time_ns", return_value=0):
            first = self.build()
        original = first.game.file_stats[self.file]

        def same_tick(stream, path, category, roots):
            _verify_open(stream, path, category, roots)
            return original

        self.file.write_text("空=Air\n空=Air\n", encoding="utf8")
        with patch("core.xuat_index._verify_open", same_tick):
            self.assertEqual(self.build(first).lookup_provenance("空")[0].value, "Air")

    def test_same_size_same_write_time_change_and_deleted_optional_directory(self):
        export = self.backup / "one.txt"
        export.write_text("A=B")
        old = export.stat()
        first = self.build()
        export.write_text("A=C")
        os.utime(export, ns=(old.st_atime_ns, old.st_mtime_ns))
        self.assertEqual(self.build(first).lookup_provenance("A")[0].value, "C")
        original = os.scandir

        def vanished(path):
            if Path(path) == self.backup:
                raise FileNotFoundError("removed after discovery")
            return original(path)

        with patch.object(os, "scandir", vanished):
            self.assertEqual(self.build().backup.health, ScanHealth.ERROR)

    def test_no_external_drawer_dispatch_with_hit_failed_or_superseded_discovery(self):
        app = self._host()
        app._dispatch_mtl_drawer_engine = Mock()
        app._mtl_all_batch_gen = 1
        app.var_mtl_all_engine = SimpleNamespace(get=lambda: "Google")
        app._cancel_mtl_all_batch = Mock()
        engines = ["Google", "DeepL", ENGINE]
        with patch.object(misora, "translate_async") as spy:
            xuat_cache.refresh_engines(app, engines, True)
            app._dispatch_mtl_drawer_engine.assert_not_called()
            self._drain(app)
            app._dispatch_mtl_drawer_engine.assert_not_called()
            app._original_jp_by_uid = {b.uid: "空" for b in app.current_doc.boxes}
            app._on_mtl_all_script_translate_all()
            self._drain(app)
            spy.assert_not_called()
            self.file.unlink()
            xuat_cache.refresh_engines(app, engines, True)
            with patch.object(misora, "build_xuat_index", side_effect=PermissionError("denied")):
                xuat_cache.refresh_engines(app, engines, True)
                self._drain(app)
            app._dispatch_mtl_drawer_engine.assert_not_called()
            xuat_cache.refresh_engines(app, engines, True)
            self._drain(app)
            self.assertEqual([c.args[0] for c in app._dispatch_mtl_drawer_engine.call_args_list], engines[:2])

    def test_legacy_fetch_and_batch_wait_for_first_scan(self):
        for action in ("fetch", "batch"):
            app, dlg, batch = self._legacy_dialogs()
            app.xuat_entries = None
            pending = []
            app._refresh_xuat_index_async = lambda **kw: pending.append(kw)
            batch.var_engine = SimpleNamespace(get=lambda: "Google")
            app.theme = misora.THEME_PRESETS["Misora Classic (Dark)"]
            dlg.comp_frame = Mock()
            dlg.comp_frame.winfo_children.return_value = []
            dlg._comp_widgets = {}
            with (patch("ui.dialogs.mtl.tk.Frame"), patch("ui.dialogs.mtl.tk.Label"),
                  patch("ui.dialogs.mtl.ttk.Button"),
                  patch("ui.dialogs.mtl.threading.Thread", side_effect=lambda target, daemon:
                        SimpleNamespace(start=target)),
                  patch.object(misora.MTLEngine, "translate", return_value="online") as spy):
                request = dlg._on_fetch_all if action == "fetch" else batch._start_batch
                request()
                pending.pop()["on_ready"](None, "sharing violation")
                request()
                self.assertFalse(batch._batch_open)
                spy.assert_not_called()
                app.xuat_entries = CacheSnapshot.build(CacheSources(), build_xuat_index([]))
                self.sources = app.xuat_entries.sources
                pending.pop()["on_ready"](app.xuat_entries.game, None)
                self.assertEqual(spy.call_count, 4 if action == "fetch" else 3)
                if action == "batch":
                    batch._poll_worker_queue()
                    self.assertFalse(batch._batch_open)

    def test_tier2_golden_vectors(self):
        spec = (ROOT/"docs/specs/TIER2_BACKUP_CONTRACT.md").read_text(encoding="utf8")
        vectors = re.findall(r"\x60(\w+_sha256)\x60 = \x60([0-9a-f]{64})\x60\n\n\x60{3}json\n([^\n]+)", spec)
        self.assertEqual(len(vectors), 3)
        for field, expected, line in vectors:
            value = json.loads(line)
            self.assertEqual(json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")), line)
            domain = b"original" if field.startswith("original") else b"group"
            self.assertEqual(hashlib.sha256(b"misora.tier2.v1/" + domain + b"\0" + line.encode()).hexdigest(), expected)
            if domain == b"original":
                self.assertEqual([s["raw_break"] for s in value["segments"]], ["A\nB", r"C\nD", ""])
        for token in ("manifest_sha256", "asset.path_id", "BoxSnapshotReplaceDelta", "_apply_delta"):
            self.assertIn(token, spec)

    def test_governance_and_palette(self):
        for _,bg,fg in PILLS.values():
            self.assertGreaterEqual(wcag_contrast_ratio(bg,fg),4.5)
        read = lambda path: (ROOT/path).read_text(encoding="utf8")
        features = read("docs/project/FEATURES.md")
        for token in ("PA-05a","PROJECT-LEAD-GO","7582739626","TIER2_BACKUP_CONTRACT.md"):
            self.assertIn(token,features)
        self.assertNotIn("7556953059",features)
        self.assertNotIn("Issue #35 comment 7526835784", features)
        self.assertLessEqual((ROOT / "PROJECT_STATE.md").stat().st_size, 15 * 1024)
        self.assertIn("TIER2_BACKUP_CONTRACT.md",read("docs/specs/TECHNICAL_SPEC.md"))
        self.assertTrue((ROOT/"docs/specs/TIER2_BACKUP_CONTRACT.md").is_file())
        ci = read(".github/workflows/ci-headless.yml")
        self.assertIn("contents: read",ci)
        self.assertIn("-m tests.run_tier",ci.split("Step D —")[1].split("Step E —")[0])
        from tests.run_tier import TIER1_MODULES, TIER2_MODULES
        self.assertIn("tests.test_pa05a_headless_contract", TIER1_MODULES + TIER2_MODULES)

    @unittest.skipUnless(os.name == "nt", "Windows GetFinalPathNameByHandleW check")
    def test_same_file_final_handle_path_substitution_rejected(self):
        import ctypes
        outside = self.root / "outside.txt"
        outside.write_bytes(self.file.read_bytes())
        snapshot = self.build()
        row = snapshot.game.entries[0]

        def spoof_path(_handle, buf, _size, _flags):
            target = "\\\\?\\" + str(outside)
            buf.value = target
            return len(target)

        with patch.object(ctypes.windll.kernel32, "GetFinalPathNameByHandleW", side_effect=spoof_path) as mocked:
            with self.assertRaisesRegex(ValueError, "Opened handle points outside the indexed path"):
                read_indexed_source(snapshot.game, row)
            self.assertGreaterEqual(mocked.call_count, 1)
            changed = self.build(snapshot)
            self.assertFalse(changed.complete)
            self.assertEqual(changed.game.health, ScanHealth.ERROR)
            self.assertFalse(changed.game.files_indexed)
            self.assertFalse(changed.lookup_provenance("空"))

        with patch.object(ctypes.windll.kernel32, "GetFinalPathNameByHandleW", return_value=0):
            with self.assertRaisesRegex(ValueError, "Opened handle points outside the indexed path"):
                read_indexed_source(snapshot.game, row)

    def _make_drawer_provenance_app(self, texts):
        from collections import OrderedDict
        from core.undo_journal import MasterUndoJournal

        class _TextStub:
            def __init__(self, initial=""):
                self.value = initial

            def winfo_exists(self):
                return True

            def get(self, *_args):
                return self.value

            def delete(self, *_args):
                self.value = ""

            def insert(self, _idx, text, *_tags):
                self.value += str(text)

            def edit_reset(self):
                pass

            def config(self, **_kwargs):
                pass

            def yview(self):
                return (0.0, 1.0)

            def yview_moveto(self, _frac):
                pass

            def index(self, _idx):
                return "1.0"

        class _LblStub:
            def __init__(self, text="Ready"):
                self.text = text

            def winfo_exists(self):
                return True

            def config(self, **kwargs):
                if "text" in kwargs:
                    self.text = kwargs["text"]

            def cget(self, key):
                return self.text if key == "text" else ""

        records = []
        for t in texts:
            records.extend([
                Record(cmd_id=6, cmd_name="print", args=["Yui", t]),
                Record(cmd_id=10, cmd_name="touch", args=[]),
            ])
        doc = StoryDocument(records)
        app = misora.MisoraApp.__new__(misora.MisoraApp)
        app.current_doc = doc
        app.current_file_path = self.root / "story.txt"
        app.open_documents = {}
        app.current_box_idx = 0
        app.is_box0_active = False
        app._destroyed = False
        app.winfo_exists = lambda: True
        app.after = Mock(return_value="poll_id")
        app.after_cancel = Mock()
        app.logger = Mock()
        app.show_toast = Mock()
        app.set_status = Mock()
        app._flush_quick_edit_session = Mock()
        app._track_modified_box_uid = Mock()
        app._mark_document_dirty = Mock()
        app._dirty_state_changed = Mock()
        app._update_views = Mock()
        app._modified_boxes = set()
        app.undo_journal = MasterUndoJournal()
        app.is_box_locked = lambda _idx: False
        app._original_jp_by_uid = {misora._get_box_uid(b): b.clean_text for b in doc.boxes}
        app.sync_manager = None
        app._cache_sources = lambda: self.sources
        app._xuat_candidates = lambda: (self.root,)
        app._xuat_build_candidates = (self.root,)
        app._xuat_index_seq = 1
        app._xuat_revision = 0
        app._xuat_loading = False
        app._xuat_state = CacheState.UNINITIALIZED
        app.xuat_entries = None
        app.xuat_index = None
        app._xuat_choices = {}
        app.mtl_config = MTLConfig(active_engine="Google", use_xuat_cache=True)
        app._mtl_drawer_queue = queue.Queue()
        app._mtl_drawer_poll_id = None
        app._mtl_single_pending = 0
        app._mtl_batch_pending = {}
        app._mtl_drawer_req_seq = 0
        app._mtl_drawer_latest_seq = {}
        app._mtl_drawer_cache = OrderedDict()
        app._mtl_drawer_cache_provenance = {}
        app._mtl_drawer_mode = "dialogue"
        app.theme = None
        app._mtl_drawer_active_context = None
        app._mtl_all_req_seqs = {}
        app._mtl_all_results = {}
        app._mtl_all_provenance = {}
        app._mtl_all_statuses = {}
        app._mtl_all_errors = {}
        app._mtl_all_batch_gen = 1
        app._mtl_all_selected_uid = misora._get_box_uid(doc.boxes[1])
        app._mtl_all_last_ctx = app._mtl_all_ctx_key(app._mtl_all_selected_uid, "Google")
        app.var_mtl_all_engine = SimpleNamespace(get=lambda: "Google")
        app.txt_mtl_all_list = _TextStub()
        app.txt_mtl_all_scratchpad = _TextStub()
        app.lbl_mtl_all_scratch_hdr = _LblStub()
        app._mtl_drawer_cards = {
            ENGINE: {
                "pill": SimpleNamespace(configure=Mock(), _tooltip=SimpleNamespace(set_text=Mock())),
                "btn_open": SimpleNamespace(configure=Mock(), _tooltip=SimpleNamespace(set_text=Mock())),
                "btn_apply": SimpleNamespace(configure=Mock()),
                "scratchpad": _TextStub(),
                "source": None,
                "context": None,
            },
            "Google": {
                "lbl_status": _LblStub("Ready"),
                "btn_apply": SimpleNamespace(configure=Mock()),
                "scratchpad": _TextStub(),
                "provenance": None,
                "stale": False,
            },
        }
        return app

    def test_draft_clear_survives_late_result_and_stays_scoped(self):
        app = self._make_drawer_provenance_app(["空", "海"])
        box, other = app.current_doc.boxes
        pad = app._mtl_drawer_cards["Google"]
        key = xuat_cache.draft_key(app, box, "Google", "dialogue")
        xuat_cache.display_result(app, pad, key, "Sky")
        pad["scratchpad"].delete("1.0", "end")
        self.assertTrue(xuat_cache.display_result(app, pad, key, "Heavens", arrival=True))
        self.assertEqual(app._mtl_pending_results[key], "Heavens")
        second = xuat_cache.draft_key(app, other, "Google", "dialogue")
        xuat_cache.display_result(app, pad, second, "Sea")
        self.assertEqual(pad["scratchpad"].get(), "Sea")
        xuat_cache.display_result(app, pad, key, "Sky")
        self.assertEqual(pad["scratchpad"].get(), "")
        self.assertEqual(xuat_cache.all_draft(app, box, "Google", "Sky"), "Sky")
        app._active_doc_lifetime_id = "reopened"
        self.assertNotEqual(key, xuat_cache.draft_key(app, box, "Google", "dialogue"))

    def test_supersession_settles_joiners_once(self):
        app = self._host()
        app._xuat_loading = True
        joined = Mock()
        app._xuat_index_callbacks.append((app._xuat_index_seq, joined))
        app._supersede_xuat_build()
        app._supersede_xuat_build()
        joined.assert_called_once_with(None, "XUAT scan superseded")

    def test_declining_paid_fetch_leaves_generation_intact(self):
        _, dlg, _ = self._legacy_dialogs()
        self.confirm_paid.return_value = False
        dlg._on_fetch_all()
        self.assertEqual(dlg._req_seq, 0)
        self.assertTrue(dlg.worker_queue.empty())

    def test_stale_external_results_invalidated_and_blocked_across_apply_paths(self):
        self.file.unlink()
        app = self._make_drawer_provenance_app(["空", "海"])
        app._publish_xuat(self.build())
        self.assertEqual(app._xuat_revision, 1)

        with patch.object(misora, "translate_async", side_effect=lambda text, cfg, **kw:
                          kw["out_queue"].put(("success", kw["metadata"], f"G:{text}"))):
            app._dispatch_mtl_drawer_engine("Google", bypass_cache=True)
            app._dispatch_mtl_all_box(1, app.current_doc.boxes[1], "Google", bypass_cache=True)
            app._poll_mtl_drawer_queue()

        g_card = app._mtl_drawer_cards["Google"]
        ctx1 = app._mtl_all_ctx_key(misora._get_box_uid(app.current_doc.boxes[1]), "Google")
        h0 = misora._hash_mtl_source("空")
        h1 = misora._hash_mtl_source("海")
        self.assertEqual(g_card["scratchpad"].get("1.0", "end-1c"), "G:空")
        self.assertEqual(app._mtl_all_results[ctx1], "G:海")
        self.assertEqual(xuat_cache.cached_external(app, "Google", h0, app.current_doc.boxes[0]), "G:空")

        # 1. Subsequent XUAT refresh fails / becomes incomplete -> invalidates & blocks all applies.
        app._publish_xuat(None)
        self.assertEqual(g_card["scratchpad"].get("1.0", "end-1c"), "")
        self.assertEqual(g_card["lbl_status"].text, "Refresh required")
        self.assertNotIn(("Google", h0), app._mtl_drawer_cache)
        self.assertNotIn(ctx1, app._mtl_all_results)
        self.assertEqual(app.txt_mtl_all_scratchpad.get("1.0", "end-1c"), "")
        self.assertFalse(app._on_mtl_drawer_apply_engine("Google"))
        self.assertFalse(app._on_mtl_all_script_apply_selected())
        self.assertEqual(app._on_mtl_all_script_apply_all(), 0)

        # Even if stale entries are left/injected in scratchpad or _mtl_drawer_cache, apply & reuse refuse them.
        g_card["scratchpad"].insert("1.0", "StaleGoogle")
        app.txt_mtl_all_scratchpad.insert("1.0", "StaleAll")
        app._mtl_drawer_cache[("Google", h0)] = "StaleCache"
        app._mtl_all_results[ctx1] = "StaleAll"
        self.assertIsNone(xuat_cache.cached_external(app, "Google", h0, app.current_doc.boxes[0]))
        self.assertFalse(app._on_mtl_drawer_apply_engine("Google"))
        self.assertFalse(app._on_mtl_all_script_apply_selected())
        self.assertEqual(app._on_mtl_all_script_apply_all(), 0)
        self.assertEqual([b.clean_text for b in app.current_doc.boxes], ["空", "海"])

        # 2. Fresh verified miss succeeds, then newly-matching & conflicting XUAT refresh invalidates & blocks.
        app._publish_xuat(self.build())
        with patch.object(misora, "translate_async", side_effect=lambda text, cfg, **kw:
                          kw["out_queue"].put(("success", kw["metadata"], f"G2:{text}"))):
            app._dispatch_mtl_drawer_engine("Google", bypass_cache=True)
            app._dispatch_mtl_all_box(1, app.current_doc.boxes[1], "Google", bypass_cache=True)
            app._poll_mtl_drawer_queue()
        self.assertEqual(g_card["scratchpad"].get("1.0", "end-1c"), "G2:空")
        self.assertEqual(app._mtl_all_results[ctx1], "G2:海")

        # Write a match for 空 and conflict for 海, then test direct stale provenance before & after _publish_xuat.
        self.file.write_text("空=Sky\n海=Sea\n", encoding="utf8")
        (self.backup / "conflict.txt").write_text("海=Ocean\n", encoding="utf8")
        new_snap = self.build()
        # Simulate stale card/cache/all_results remaining against the new matching/conflicting snapshot.
        saved_prov = g_card["provenance"]
        app.xuat_entries = new_snap
        app._xuat_revision += 1
        self.assertIsNone(xuat_cache.cached_external(app, "Google", h0, app.current_doc.boxes[0]))
        self.assertIsNone(xuat_cache.cached_external(app, "Google", h1, app.current_doc.boxes[1]))
        self.assertFalse(app._on_mtl_drawer_apply_engine("Google"))
        self.assertFalse(app._on_mtl_all_script_apply_selected())
        self.assertEqual(app._on_mtl_all_script_apply_all(), 0)
        self.assertEqual(saved_prov[0] + 1, app._xuat_revision)

        # Full _publish_xuat also clears card, _mtl_drawer_cache, _mtl_all_results, and All Script scratchpad.
        app._xuat_revision -= 1
        app.xuat_entries = None
        app._publish_xuat(new_snap)
        self.assertEqual(g_card["scratchpad"].get("1.0", "end-1c"), "")
        self.assertEqual(app._mtl_drawer_cache, {})
        self.assertNotIn(ctx1, app._mtl_all_results)
        self.assertEqual(app.txt_mtl_all_scratchpad.get("1.0", "end-1c"), "")

        # 3. use_xuat_cache=False preserves non-XUAT behavior; toggling back to True immediately gates.
        app.mtl_config.use_xuat_cache = False
        with patch.object(misora, "translate_async", side_effect=lambda text, cfg, **kw:
                          kw["out_queue"].put(("success", kw["metadata"], f"NoXuat:{text}"))):
            app._dispatch_mtl_drawer_engine("Google", bypass_cache=True)
            app._dispatch_mtl_all_box(1, app.current_doc.boxes[1], "Google", bypass_cache=True)
            app._poll_mtl_drawer_queue()
        self.assertEqual(xuat_cache.cached_external(app, "Google", h0, app.current_doc.boxes[0]), "NoXuat:空")
        app._publish_xuat(None)
        self.assertEqual(g_card["scratchpad"].get("1.0", "end-1c"), "NoXuat:空")
        app.mtl_config.use_xuat_cache = True
        self.assertIsNone(xuat_cache.cached_external(app, "Google", h0, app.current_doc.boxes[0]))
        self.assertFalse(app._on_mtl_drawer_apply_engine("Google"))
        app.mtl_config.use_xuat_cache = False
        self.assertTrue(app._on_mtl_drawer_apply_engine("Google"))
        self.assertEqual(app.current_doc.boxes[0].clean_text, "NoXuat:空")
        self.assertEqual(app._on_mtl_all_script_apply_all(), 1)
        self.assertEqual(app.current_doc.boxes[1].clean_text, "NoXuat:海")

    def test_fetch_all_cancellation_and_supersession_clears_fetching_rows(self):
        app, dlg, _ = self._legacy_dialogs()
        app.theme = misora.THEME_PRESETS["Misora Classic (Dark)"]
        app._xuat_index_cancel = threading.Event()
        dlg.comp_frame = Mock()
        dlg.comp_frame.winfo_children.return_value = []
        dlg._comp_widgets = {}
        dlg._comp_seq = None
        dlg.btn_fetch = Mock()
        dlg.btn_translate = Mock()
        self.file.unlink()
        app.xuat_entries = self.build()

        class _RowLabel:
            def __init__(self, text="Fetching..."):
                self.text = text
                self.exists = True
                self.configs = []

            def winfo_exists(self):
                return self.exists

            def pack(self, **_kw):
                pass

            def cget(self, key):
                return self.text if key == "text" else ""

            def config(self, **kwargs):
                self.configs.append(kwargs)
                if "text" in kwargs:
                    self.text = kwargs["text"]

        class _RowButton:
            def __init__(self):
                self.state = "normal"
                self.exists = True

            def winfo_exists(self):
                return self.exists

            def pack(self, **_kw):
                pass

            def config(self, **kwargs):
                if "state" in kwargs:
                    self.state = kwargs["state"]

        # 1. Cancelled via _xuat_index_cancel before workers run -> rows leave Fetching... and Use stays disabled.
        created_labels = []
        created_buttons = []
        pending_workers = []

        def make_label(*_a, **kw):
            lbl = _RowLabel(kw.get("text", ""))
            created_labels.append(lbl)
            return lbl

        def make_button(*_a, **_kw):
            btn = _RowButton()
            created_buttons.append(btn)
            return btn

        def defer_thread(target, daemon=True):
            return SimpleNamespace(start=lambda: pending_workers.append(target))

        with (patch("ui.dialogs.mtl.tk.Frame"),
              patch("ui.dialogs.mtl.tk.Label", side_effect=make_label),
              patch("ui.dialogs.mtl.ttk.Button", side_effect=make_button),
              patch("ui.dialogs.mtl.threading.Thread", side_effect=defer_thread)):
            dlg._on_fetch_all()
            self.assertEqual(len(pending_workers), 4)
            app._xuat_index_cancel.set()
            for fn in pending_workers:
                fn()
            dlg._poll_worker_queue()

        for eng in ("Google", "DeepL", "Local / Sugoi", "LLM / OpenAI", "XUAT Cache"):
            lbl_val, btn_use = dlg._comp_widgets[eng]
            self.assertNotEqual(lbl_val.text, "Fetching...")
            self.assertEqual(btn_use.state, "disabled")
            if eng != "XUAT Cache":
                self.assertIn("Cancelled", lbl_val.text)

        # 2. Late fetch_all_result after XUAT revision change updates stale Fetching... rows cleanly.
        app._xuat_index_cancel.clear()
        with (patch("ui.dialogs.mtl.tk.Frame"),
              patch("ui.dialogs.mtl.tk.Label", side_effect=make_label),
              patch("ui.dialogs.mtl.ttk.Button", side_effect=make_button),
              patch("ui.dialogs.mtl.threading.Thread", side_effect=lambda target, daemon=True:
                    SimpleNamespace(start=target)),
              patch.object(misora.MTLEngine, "translate", return_value="late")):
            dlg._on_fetch_all()
            app._xuat_revision += 1
            dlg._poll_worker_queue()

        for eng in ("Google", "DeepL", "Local / Sugoi", "LLM / OpenAI"):
            lbl_val, btn_use = dlg._comp_widgets[eng]
            self.assertEqual(lbl_val.text, "Refresh required (XUAT changed)")
            self.assertEqual(btn_use.state, "disabled")
        dlg.txt_trans.insert.assert_not_called()

        # 3. Superseded Fetch All #1 does not overwrite Fetch All #2's widgets; _prepare_sources cancel clears Fetching...
        with (patch("ui.dialogs.mtl.tk.Frame"),
              patch("ui.dialogs.mtl.tk.Label", side_effect=make_label),
              patch("ui.dialogs.mtl.ttk.Button", side_effect=make_button),
              patch("ui.dialogs.mtl.threading.Thread", side_effect=defer_thread)):
            pending_workers.clear()
            dlg._on_fetch_all()
            first_seq = dlg._comp_seq
            stale_meta = (str(self.root / "story.txt"), id(app.current_doc),
                          misora._get_box_uid(app.current_doc.boxes[0]),
                          misora._hash_mtl_source(app.current_doc.boxes[0].clean_text),
                          first_seq, "Google", None)
            dlg._on_fetch_all()
            self.assertNotEqual(dlg._comp_seq, first_seq)
            dlg.worker_queue.put(("fetch_all_cancelled", stale_meta, "Google", "Cancelled — refresh required"))
            dlg._poll_worker_queue()
            self.assertEqual(dlg._comp_widgets["Google"][0].text, "Fetching...")

        # _prepare_sources failure/cancellation clears any remaining Fetching... rows and keeps Use disabled.
        pending = []
        app._refresh_xuat_index_async = lambda **kw: pending.append(kw)
        dlg._on_fetch_all()
        pending.pop()["on_ready"](None, "Refresh cancelled")
        self.assertEqual(dlg._comp_widgets["Google"][0].text, "Cancelled — refresh required")
        self.assertEqual(dlg._comp_widgets["Google"][1].state, "disabled")

        # 4. Destroyed widgets remain guarded during cancelled Fetch All delivery.
        dead_lbl = _RowLabel("Fetching...")
        dead_lbl.exists = False
        dead_btn = _RowButton()
        dlg._comp_widgets = {"Google": (dead_lbl, dead_btn)}
        dlg._comp_seq = dlg._req_seq
        dlg.worker_queue.put(("fetch_all_cancelled", (None, None, None, None, dlg._req_seq, "Google", None),
                              "Google", "Cancelled — refresh required"))
        dlg._poll_worker_queue()
        self.assertEqual(dead_lbl.configs, [])
        self.assertEqual(dead_btn.state, "normal")

    def test_f8_pre_toggle_response_rejected_after_xuat_enable_and_settings_save(self):
        from ui.dialogs.mtl import MTLSettingsDialog

        app = self._host()
        app.theme = None
        app.logger = Mock()
        app._latest_applied_mtl_seq = {}
        app._track_modified_box_uid = Mock()
        app._save_user_prefs = Mock()
        app.mtl_config = MTLConfig(active_engine="Google", use_xuat_cache=False)
        self.file.write_text("別=Other\n", encoding="utf8")

        app._refresh_xuat_index_async()
        self._drain(app)
        self.assertTrue(xuat_cache.usable(app))
        self.assertIsNotNone(xuat_cache.external_miss_decision(app, app.current_doc.boxes[0]))

        dispatched = []

        def capture_async(_text, cfg, on_success=None, on_error=None, **_kwargs):
            dispatched.append((cfg, on_success, on_error))

        with patch.object(misora, "translate_async", side_effect=capture_async):
            # 1. Delayed F8 response dispatched under use_xuat_cache=False carries no XUAT provenance.
            app.on_translate_current_box()
            self.assertEqual(len(dispatched), 1)
            self.assertFalse(dispatched[0][0].use_xuat_cache)
            app.mtl_config.use_xuat_cache = True
            dispatched[0][1]("PreToggleDirect")
            app._poll_mtl_queue()
            self.assertEqual(app.current_doc.boxes[0].clean_text, "Edited")
            self.assertEqual(app._mtl_pending, 0)
            self.assertEqual(app._latest_applied_mtl_seq, {})
            self.assertFalse(app.undo_journal.can_undo())

            # 2. MTLSettingsDialog._on_save() on False -> True invalidates outstanding F8 sequences.
            app.mtl_config.use_xuat_cache = False
            app.on_translate_current_box()
            self.assertEqual(len(dispatched), 2)
            seq_before = app._mtl_request_seq

            dlg = MTLSettingsDialog.__new__(MTLSettingsDialog)
            dlg.app = app
            dlg._get_draft_config = lambda: MTLConfig(active_engine="Google", use_xuat_cache=True)
            dlg._cleanup_and_close = Mock()
            with patch("ui.dialogs.mtl.messagebox.showinfo"):
                dlg._on_save()

            self.assertGreater(app._mtl_request_seq, seq_before)
            dispatched[1][1]("PreToggleSaved")
            app._poll_mtl_queue()
            self.assertEqual(app.current_doc.boxes[0].clean_text, "Edited")
            self.assertEqual(app._latest_applied_mtl_seq, {})
            self.assertFalse(app.undo_journal.can_undo())

            # Even if toggled back False after _on_save(), the invalidated sequence stays rejected.
            app.mtl_config.use_xuat_cache = False
            dispatched[1][1]("PreToggleSavedReverted")
            dispatched[1][2]("PreToggleErr")
            app._poll_mtl_queue()
            self.assertEqual(app.current_doc.boxes[0].clean_text, "Edited")
            self.assertFalse(app.undo_journal.can_undo())
            self.assertFalse(any("PreToggleErr" in t for t in app.toasts))

            # 3. Post-toggle F8 requests (both gated with provenance and ungated) still apply cleanly.
            app.mtl_config.use_xuat_cache = True
            app.on_translate_current_box()
            self._drain(app)
            self.assertEqual(len(dispatched), 3)
            dispatched[2][1]("PostToggleGated")
            app._poll_mtl_queue()
            self.assertEqual(app.current_doc.boxes[0].clean_text, "PostToggleGated")

            app.mtl_config.use_xuat_cache = False
            app.on_translate_current_box()
            self.assertEqual(len(dispatched), 4)
            dispatched[3][1]("PostToggleUngated")
            app._poll_mtl_queue()
            self.assertEqual(app.current_doc.boxes[0].clean_text, "PostToggleUngated")

    def test_disguised_cleanup_archive_excluded_vs_read_source_swap_error(self):
        disguised = self.game / "disguised.txt"
        dec = detect_encoding_and_decode("空=Sky\n".encode("utf-8"))
        _write_combined_archive(
            disguised,
            [(self.file, "a.txt", dec, ["空=Sky"])],
            "operation",
            "2026-12-18",
            "story",
            "test",
        )
        snap = self.build()
        self.assertTrue(snap.complete)
        self.assertEqual(snap.game.health, ScanHealth.EXCLUDED)
        self.assertIn(disguised.resolve(), [p.resolve() for p in snap.game.excluded_paths])
        self.assertEqual(snap.total_failure_count(), 0)

        # Post-discovery _read_source swap still records ScanHealth.ERROR (complete=False).
        from core import xuat_index as xi
        real_read = xi._read_source
        swapped = self.game / "swapped.txt"
        swapped.write_text("海=Sea\n", encoding="utf-8")

        def fail_swap(path, *args, **kwargs):
            if Path(path).resolve() == swapped.resolve():
                raise xi._UnsafePath("post-discovery symlink/junction swap")
            return real_read(path, *args, **kwargs)

        with patch.object(xi, "_read_source", side_effect=fail_swap):
            snap_err = self.build()
        self.assertFalse(snap_err.complete)
        self.assertEqual(snap_err.game.health, ScanHealth.ERROR)
        self.assertEqual(snap_err.total_failure_count(), 1)
        self.assertTrue(any(p is not None and p.resolve() == swapped.resolve() for _, p, _ in snap_err.failure_details()))

    def test_cr_only_decode_error_offset(self):
        from core.xuat_index import _format_decode_error
        raw = b"a=1\rb=2\r\xff"
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            self.assertIn("line 3, byte 8:", _format_decode_error(raw, exc))
        else:
            self.fail("Expected a decoding error")

    def test_bom_aware_decode_error_diagnostics_logging_tooltip_and_zero_hit_review(self):
        # Test UTF-8 no BOM, UTF-8 BOM, UTF-16 LE BOM, UTF-16 BE BOM line/byte offsets.
        from core.xuat_index import _format_decode_error
        cases = (
            ("utf8", b"a=1\nb=2\n\xff", 3, 8),
            ("utf8_bom", b"\xef\xbb\xbfa=1\n\xff", 2, 7),
            ("utf16_le", b"\xff\xfe" + "a=1\n".encode("utf-16-le") + b"\x00\xd8", 2, 10),
            ("utf16_be", b"\xfe\xff" + "a=1\n".encode("utf-16-be") + b"\xd8\x00", 2, 10),
        )
        for name, raw, exp_line, exp_byte in cases:
            with self.subTest(name=name):
                try:
                    detect_encoding_and_decode(raw)
                except UnicodeDecodeError as exc:
                    msg = _format_decode_error(raw, exc)
                    self.assertIn(f"line {exp_line}, byte {exp_byte}:", msg)
                else:
                    self.fail(f"{name} did not raise UnicodeDecodeError")

        # Full scan with one invalid UTF-8 file inside Active Game.
        bad_file = self.game / "broken.txt"
        bad_file.write_bytes(b"a=1\nb=2\n\xff\xfe\xfd")
        snap = self.build()
        self.assertTrue(snap.complete)
        self.assertEqual(snap.game.health, ScanHealth.PARTIAL)
        self.assertEqual(snap.total_failure_count(), 0)
        self.assertEqual(snap.decode_warning_count(), 1)
        summary = snap.first_warning_summary()
        self.assertIn("broken.txt", summary)
        self.assertIn("line 3, byte 8", summary)
        diag_lines = snap.warning_diagnostic_lines()
        self.assertEqual(len(diag_lines), 1)
        self.assertIn("broken.txt", diag_lines[0])
        self.assertIn("line 3, byte 8", diag_lines[0])

        # The completed scan logs its warning and reports completion to the progress manager.
        app = self._host()
        app.theme = None
        app.logger = Mock()
        mgr = Mock()
        app._progress_mgr = mgr
        app._refresh_xuat_index_async()
        self._drain(app)
        app.logger.warning.assert_called()
        warn_texts = " | ".join(str(c.args[1]) for c in app.logger.warning.call_args_list)
        self.assertIn("broken.txt", warn_texts)
        self.assertIn("line 3, byte 8", warn_texts)
        mgr.fail.assert_not_called()
        mgr.complete.assert_called_once()
        self.assertIn("broken.txt", mgr.complete.call_args.args[2])

        # The warning remains inspectable on a zero-hit card.
        class _FakeWidget:
            def __init__(self):
                self.cfg = {}
                self._tooltip = SimpleNamespace(text="", set_text=lambda t: setattr(self._tooltip, "text", t))
            def configure(self, **kw):
                self.cfg.update(kw)
            def winfo_exists(self):
                return True

        pill = _FakeWidget()
        btn_open = _FakeWidget()
        btn_apply = _FakeWidget()
        scratch = SimpleNamespace(winfo_exists=lambda: True, delete=lambda *_a: None, insert=lambda *_a: None, edit_reset=lambda: None)
        app._mtl_drawer_cards = {ENGINE: {"pill": pill, "btn_open": btn_open, "btn_apply": btn_apply, "scratchpad": scratch}}
        app.current_doc.inject_box(0, "", "NoMatchSource")
        app._original_jp_by_uid = {}
        app._get_mtl_drawer_active_box = lambda: (0, app.current_doc.boxes[0])
        xuat_cache.sync_card(app)
        self.assertIn("corrupt skipped", pill.cfg.get("text", ""))
        self.assertEqual(pill.cfg.get("cursor"), "hand2")
        self.assertIn("broken.txt", pill._tooltip.text)
        self.assertEqual(btn_open.cfg.get("state"), "disabled")

        # A decode warning leaves a usable, empty match for inspection.
        zero_match = xuat_cache.lookup(app, app.current_doc.boxes[0])
        self.assertEqual(zero_match.rows, ())
        self.assertFalse(zero_match.problem)
        fake_review = SimpleNamespace(choices=ConflictChoices(), accepted=False)
        parent = SimpleNamespace(grab_current=lambda: None, grab_set=Mock(), wait_window=Mock(), app=app)
        with patch.object(xuat_cache, "Review", return_value=fake_review) as review_cls:
            res = xuat_cache.review_matches(parent, [(1, zero_match)], inspect=True)
        review_cls.assert_not_called()
        self.assertIsInstance(res, ConflictChoices)

    def test_per_engine_manual_override_four_tuple_bypass_and_bulk_fail_closed(self):
        from ui.mixins.mtl_drawer import MtlDrawerMixin
        app = self._host()
        app.mtl_config = MTLConfig(active_engine="Google", use_xuat_cache=True)
        # A read failure remains blocking even though decode warnings are non-blocking.
        from core import xuat_index as xi
        bad_file = self.game / "broken.txt"
        bad_file.write_text("a=1\n", encoding="utf-8")
        real_read = xi._read_source
        def deny_one_file(path, *args, **kwargs):
            if Path(path).resolve() == bad_file.resolve():
                raise PermissionError("access denied")
            return real_read(path, *args, **kwargs)
        with patch.object(xi, "_read_source", side_effect=deny_one_file):
            app._refresh_xuat_index_async()
            self._drain(app)
        self.assertFalse(xuat_cache.usable(app))

        box = app.current_doc.boxes[0]
        uid = misora._get_box_uid(box)
        src_hash = misora._hash_mtl_source(box.clean_text)
        prov = xuat_cache.make_manual_override_provenance(app, box)
        self.assertEqual(prov, ("manual_override", id(app.current_doc), uid, src_hash))
        self.assertTrue(xuat_cache.is_manual_override_provenance(prov, app, box))

        # Reject 3-tuple, cross-doc, cross-uid, and cross-hash variants.
        other_app = SimpleNamespace(current_doc=SimpleNamespace(boxes=[box]))
        self.assertFalse(xuat_cache.is_manual_override_provenance(("manual_override", uid, src_hash), app, box))
        self.assertFalse(xuat_cache.is_manual_override_provenance(prov, other_app, box))
        self.assertFalse(xuat_cache.is_manual_override_provenance(("manual_override", id(app.current_doc), uid + 99, src_hash), app, box))
        self.assertFalse(xuat_cache.is_manual_override_provenance(("manual_override", id(app.current_doc), uid, "badhash"), app, box))

        # Prepare minimal Dialogue card + All Script state.
        class _FakeLbl:
            def __init__(self, text="Ready"):
                self.text = text
            def winfo_exists(self): return True
            def config(self, **kw): self.text = kw.get("text", self.text)
            def cget(self, _k): return self.text

        class _FakeScratch:
            def __init__(self, text=""): self.text = text
            def winfo_exists(self): return True
            def delete(self, *_a): self.text = ""
            def insert(self, _i, v): self.text = v
            def get(self, *_a): return self.text
            def edit_reset(self): pass

        google_card = {
            "lbl_status": _FakeLbl("Ready"),
            "status_tooltip": SimpleNamespace(text="", set_text=lambda t: setattr(google_card["status_tooltip"], "text", t)),
            "scratchpad": _FakeScratch(),
            "provider_text": None,
            "provenance": None,
            "stale": False,
        }
        deepl_card = {
            "lbl_status": _FakeLbl("Cached"),
            "status_tooltip": SimpleNamespace(text="", set_text=lambda t: setattr(deepl_card["status_tooltip"], "text", t)),
            "scratchpad": _FakeScratch("ExistingDeepL"),
            "provider_text": "ExistingDeepL",
            "provenance": ("ungated",),
            "stale": False,
        }
        app._mtl_drawer_cards = {"Google": google_card, "DeepL": deepl_card}
        app._mtl_drawer_cache = {}
        app._mtl_drawer_cache_provenance = {}
        app._mtl_drawer_queue = queue.Queue()
        app._mtl_drawer_poll_id = None
        app._mtl_drawer_req_seq = 0
        app._mtl_drawer_req_revs = {}
        app._mtl_drawer_latest_seq = {}
        app._mtl_drawer_min_seq = {}
        app._mtl_drawer_req_meta = {}
        app._mtl_provider_rev = 0
        app._mtl_single_pending = 0
        app._mtl_batch_pending = {}
        app._mtl_all_req_seqs = {}
        app._mtl_all_provenance = {}
        app._mtl_all_selected_uid = uid
        app._mtl_all_last_ctx = None
        app._mtl_all_ctx_key = lambda u, e: (str(app.current_file_path or ""), id(app.current_doc), u, e)
        app._get_mtl_drawer_active_box = lambda: (0, box)
        app._find_box_index_by_uid = lambda u: (0, box) if u == uid else None
        app.is_box_locked = lambda _i: False
        app._is_mtl_empty_or_punct = lambda text: not bool(text.strip())
        app.var_mtl_all_engine = SimpleNamespace(get=lambda: "Google")
        app._refresh_mtl_all_script_view = Mock()
        app._mtl_drawer_cache_put = Mock()
        app._refresh_xuat_index_async = Mock(side_effect=AssertionError("must not rescan XUAT"))

        captured = []
        def cap_async(_text, cfg, out_queue=None, metadata=None, **_kw):
            captured.append((cfg, out_queue, metadata))

        with (
            patch.object(misora, "translate_async", side_effect=cap_async),
            patch.object(xuat_cache, "record_external_cache") as rec_ext,
        ):
            # 1. Dialogue per-engine Google refresh isolates sibling DeepL card & skips both cache writes.
            MtlDrawerMixin._on_mtl_drawer_refresh_engine(app, "Google")
            self.assertEqual(len(captured), 1)
            self.assertEqual(deepl_card["scratchpad"].text, "ExistingDeepL")
            captured[0][1].put(("success", captured[0][2], "DirectGoogle"))
            MtlDrawerMixin._poll_mtl_drawer_queue(app)
            self.assertEqual(google_card["lbl_status"].text, "✓ Ready (Direct)")
            self.assertEqual(google_card["scratchpad"].text, "DirectGoogle")
            self.assertEqual(google_card["provenance"], prov)
            self.assertEqual(deepl_card["scratchpad"].text, "ExistingDeepL")
            app._mtl_drawer_cache_put.assert_not_called()
            rec_ext.assert_not_called()
            self.assertTrue(xuat_cache.external_card_valid(app, box, google_card))

            # 2. All Script Refresh Selected binds 4-tuple provenance, skips both cache writes, preserves in flush.
            app.txt_mtl_all_scratchpad = _FakeScratch("")
            app.lbl_mtl_all_scratch_hdr = _FakeLbl("")
            MtlDrawerMixin._on_mtl_all_script_refresh_selected(app)
            self.assertEqual(len(captured), 2)
            captured[1][1].put(("success", captured[1][2], "DirectAllScript"))
            MtlDrawerMixin._poll_mtl_drawer_queue(app)
            ctx_key = app._mtl_all_ctx_key(uid, "Google")
            self.assertEqual(app._mtl_all_results[ctx_key], "DirectAllScript")
            self.assertEqual(app._mtl_all_provenance[ctx_key], prov)
            app._mtl_drawer_cache_put.assert_not_called()
            rec_ext.assert_not_called()

            # all_result_valid: manual override allowed ONLY when allow_manual_override=True.
            self.assertTrue(xuat_cache.all_result_valid(app, box, ctx_key, allow_manual_override=True))
            self.assertFalse(xuat_cache.all_result_valid(app, box, ctx_key, allow_manual_override=False))

            # _flush_mtl_all_scratchpad preserves valid manual_override provenance.
            app._mtl_all_last_ctx = ctx_key
            app.txt_mtl_all_scratchpad = _FakeScratch("EditedDirect")
            MtlDrawerMixin._flush_mtl_all_scratchpad(app)
            self.assertEqual(app._mtl_all_results[ctx_key], "EditedDirect")
            self.assertEqual(app._mtl_all_provenance[ctx_key], prov)

    def test_refresh_engines_status_differentiation(self):
        app = self._host()
        lbl_g = SimpleNamespace(text="Ready", winfo_exists=lambda: True, config=lambda **kw: setattr(lbl_g, "text", kw.get("text", lbl_g.text)), cget=lambda _k: lbl_g.text)
        tip_g = SimpleNamespace(text="", set_text=lambda t: setattr(tip_g, "text", t))
        app._mtl_drawer_cards = {"Google": {"lbl_status": lbl_g, "status_tooltip": tip_g}}
        app._get_mtl_drawer_active_box = lambda: (0, app.current_doc.boxes[0])
        app._dispatch_mtl_drawer_engine = Mock()

        def run_case(status, msg, usable_val, decisions, expected_text):
            lbl_g.text = "Ready"
            def fake_refresh(_a, _t, *, on_terminal, **_kw):
                on_terminal(status, msg, decisions)
            with (
                patch.object(xuat_cache, "refresh", side_effect=fake_refresh),
                patch.object(xuat_cache, "usable", return_value=usable_val),
            ):
                xuat_cache.refresh_engines(app, ["Google"], False)
            self.assertEqual(lbl_g.text, expected_text)

        app.xuat_entries = None
        run_case("cancelled", "Cancelled", False, None, "Cancelled")
        run_case("superseded", "Superseded", False, None, "Refresh required")
        app.xuat_entries = CacheSnapshot.build(self.sources, build_xuat_index([self.root]))
        run_case("failed", "Incomplete", False, None, "Blocked (XUAT)")
        run_case("failed", "Boom", True, None, "XUAT error")
        hit_match = SimpleNamespace(rows=(object(),))
        run_case("success", "OK", True, {0: (hit_match, None)}, "Skipped (XUAT hit)")
        # Preserve already-ready card on XUAT hit.
        lbl_g.text = "✓ Ready (Direct)"
        with (
            patch.object(xuat_cache, "refresh", side_effect=lambda _a, _t, *, on_terminal, **_kw: on_terminal("success", "OK", {0: (hit_match, None)})),
            patch.object(xuat_cache, "usable", return_value=True),
        ):
            xuat_cache.refresh_engines(app, ["Google"], False)
        self.assertEqual(lbl_g.text, "✓ Ready (Direct)")


if __name__ == "__main__":
    unittest.main()
