"""PA-05a behavioral contract, no display or game assets required."""
import hashlib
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
    build_xuat_index, match_box, resolve_xuat_text_roots,
)
from ui.theme_utils import wcag_contrast_ratio
from ui.xuat_cache import ENGINE, PILLS, lookup, valid

ROOT = Path(__file__).resolve().parents[1]


class TestProvenance(unittest.TestCase):
    def setUp(self):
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
        for method in ("_flush_mtl_all_scratchpad","_flush_quick_edit_session","undo_journal",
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
        self.assertIn("tests.test_pa05a_headless_contract",ci.split("Step D —")[1].split("Step E —")[0])


if __name__ == "__main__":
    unittest.main()
