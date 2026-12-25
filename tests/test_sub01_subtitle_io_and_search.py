"""Headless unit tests for SUB-01 SubtitleData TypeTree I/O, undo deltas, and search fallback.

Zero Tk. Zero hardcoded machine paths: the optional live-CDN smoke test is gated
strictly on ``MISORA_CDN_ROOT``.
"""
from __future__ import annotations

import copy
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core import bundle_io, search_engine, subtitle_doc as sd, subtitle_io as sio
from core.monobehaviour_io import MonoBehaviourNotFoundError
from core.undo_journal import MasterUndoJournal, SubtitleEditDelta, SubtitleRowsDelta


def _make_tree(rows: list[tuple[float, float, str]], *, m_name: str = "movie_900672401") -> dict:
    return {
        "m_GameObject": {"m_FileID": 0, "m_PathID": 0},
        "m_Enabled": 1,
        "m_Script": {"m_FileID": 1, "m_PathID": 77},
        "m_Name": m_name,
        "recordList": [
            {"startTime": st, "endTime": en, "text": txt}
            for st, en, txt in rows
        ],
    }


class TestVerifySubtitleTypeTree(unittest.TestCase):
    def test_exact_match_passes(self) -> None:
        tree = _make_tree([(1.0, 2.5, "こんにちは"), (3.0, 4.0, " うわっ\u3000")])
        self.assertTrue(sio.verify_subtitle_typetree(tree, copy.deepcopy(tree)))

    def test_rejects_header_drift(self) -> None:
        patched = _make_tree([(1.0, 2.0, "A")])
        reopened = copy.deepcopy(patched)
        reopened["m_Enabled"] = 0
        with self.assertRaises(bundle_io.BundleIOError):
            sio.verify_subtitle_typetree(patched, reopened)

    def test_rejects_row_count_mismatch(self) -> None:
        patched = _make_tree([(1.0, 2.0, "A")])
        reopened = _make_tree([(1.0, 2.0, "A"), (2.0, 3.0, "B")])
        with self.assertRaises(bundle_io.BundleIOError):
            sio.verify_subtitle_typetree(patched, reopened)

    def test_rejects_text_mismatch(self) -> None:
        patched = _make_tree([(1.0, 2.0, "A")])
        reopened = _make_tree([(1.0, 2.0, "A ")])
        with self.assertRaises(bundle_io.BundleIOError):
            sio.verify_subtitle_typetree(patched, reopened)

    def test_rejects_one_ulp_float32_mismatch(self) -> None:
        patched = _make_tree([(1.0, 2.0, "A")])
        reopened = copy.deepcopy(patched)
        bits = struct.unpack("<I", struct.pack("<f", 1.0))[0]
        reopened["recordList"][0]["startTime"] = struct.unpack("<f", struct.pack("<I", bits + 1))[0]
        with self.assertRaises(bundle_io.BundleIOError):
            sio.verify_subtitle_typetree(patched, reopened)


class TestSubtitleBundleIOMocked(unittest.TestCase):
    def test_save_bundle_subtitle_reuses_monobehaviour_io(self) -> None:
        tree = _make_tree([(0.5, 2.0, "元テキスト")])
        doc = sd.SubtitleDocument.from_typetree(
            tree, asset_name="movie_900672401", filename="storydata_movie_900672401.unity3d", path_id=10
        )
        mb_obj = SimpleNamespace(path_id=10)
        env = object()

        with mock.patch.object(sio, "save_monobehaviour_typetree", return_value=2048) as save_mock:
            written = sio.save_bundle_subtitle(env, mb_obj, doc, Path("out.unity3d"))

        self.assertEqual(written, 2048)
        save_mock.assert_called_once()
        kwargs = save_mock.call_args.kwargs
        self.assertEqual(kwargs["expected_script"], ("Elements", "SubtitleData"))
        self.assertIs(kwargs["verify_tree_fn"], sio.verify_subtitle_typetree)
        self.assertTrue(kwargs["verify_raw_noop"])

    def test_save_bundle_subtitle_rejects_wrong_type_or_path_id(self) -> None:
        with self.assertRaises(bundle_io.BundleIOError):
            sio.save_bundle_subtitle(object(), SimpleNamespace(path_id=1), object(), Path("out.unity3d"))  # type: ignore[arg-type]

        doc = sd.SubtitleDocument.from_typetree(_make_tree([(0.0, 1.0, "A")]), path_id=10)
        with self.assertRaises(bundle_io.BundleIOError):
            sio.save_bundle_subtitle(object(), SimpleNamespace(path_id=99), doc, Path("out.unity3d"))

    def test_opened_subtitle_disposes_env_on_error(self) -> None:
        fake_env = object()
        fake_doc = sd.SubtitleDocument.from_typetree(_make_tree([(0.0, 1.0, "A")]), path_id=1)
        fake_fp = bundle_io.FileFingerprint(size=10, mtime_ns=1, sha256="a" * 64)
        with (
            mock.patch.object(sio, "load_bundle_subtitle_with_fingerprint", return_value=(fake_doc, fake_env, object(), "movie_900672401", fake_fp)),
            mock.patch.object(sio, "dispose_unity_env") as dispose_mock,
        ):
            with self.assertRaises(RuntimeError):
                with sio.opened_subtitle("fake.unity3d") as loaded:
                    self.assertIs(loaded.doc, fake_doc)
                    raise RuntimeError("boom")
            dispose_mock.assert_called_once_with(fake_env)

    def test_inspect_subtitle_bundle_statuses(self) -> None:
        fake_env = object()
        fake_fp = bundle_io.FileFingerprint(size=10, mtime_ns=1, sha256="b" * 64)
        with (
            mock.patch.object(sio, "load_unity_env_with_fingerprint", return_value=(fake_env, fake_fp)),
            mock.patch.object(sio, "find_unique_monobehaviour", side_effect=MonoBehaviourNotFoundError("no sub")),
            mock.patch.object(sio, "dispose_unity_env") as dispose_mock,
        ):
            insp = sio.inspect_subtitle_bundle("lipsync.unity3d")
        self.assertEqual(insp.status, sio.INSPECT_NOT_SUBTITLE)
        dispose_mock.assert_called_once_with(fake_env)

        with mock.patch.object(sio, "load_unity_env_with_fingerprint", side_effect=OSError("bad")):
            insp_err = sio.inspect_subtitle_bundle("missing.unity3d")
        self.assertEqual(insp_err.status, sio.INSPECT_ERROR)


class TestSubtitleUndoJournal(unittest.TestCase):
    def test_subtitle_edit_delta_coalescing(self) -> None:
        j = MasterUndoJournal()
        j.set_active_file("movie.unity3d")
        j.record(SubtitleEditDelta(0, "a", "ab", 1.0, 1.0, 2.0, 2.0, file_path="movie.unity3d", row_uid=101))
        j.record(SubtitleEditDelta(0, "ab", "abc", 1.0, 1.0, 2.0, 2.0, file_path="movie.unity3d", row_uid=101))
        self.assertEqual(j.get_undo_depth("movie.unity3d"), 1)
        self.assertEqual(j.undo_label("movie.unity3d"), "Edit cue #1")

        # Saved revision blocks coalescing
        j.mark_saved("movie.unity3d")
        j.record(SubtitleEditDelta(0, "abc", "abcd", 1.0, 1.0, 2.0, 2.0, file_path="movie.unity3d", row_uid=101))
        self.assertEqual(j.get_undo_depth("movie.unity3d"), 2)

        # Redo stack blocks coalescing
        op = j.pop_undo("movie.unity3d")
        self.assertIsNotNone(op)
        j.record(SubtitleEditDelta(0, "abc", "xyz", 1.0, 1.0, 2.0, 2.0, file_path="movie.unity3d", row_uid=101))
        self.assertEqual(j.get_undo_depth("movie.unity3d"), 2)

    def test_subtitle_rows_delta_label(self) -> None:
        j = MasterUndoJournal()
        j.record(SubtitleRowsDelta(file_path="m.unity3d", old_rows=[], new_rows=[], label="Shift Timings"))
        self.assertEqual(j.undo_label("m.unity3d"), "Shift Timings")


class TestSearchEngineSubtitleFallback(unittest.TestCase):
    def test_in_memory_subtitle_doc_search(self) -> None:
        doc = sd.SubtitleDocument.from_typetree(
            _make_tree([(1.0, 2.5, "チェンジ・プリンセスフォーム！"), (3.0, 4.0, "……")])
        )
        eng = search_engine.ProjectSearchEngine()
        opts = search_engine.SearchOptions(query="プリンセス", include_bundles=True)
        hits = eng.search_file("storydata_movie_900672401.unity3d", opts, doc=doc)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].file_type, "subtitle_bundle")
        self.assertEqual(hits[0].box_index, 0)
        self.assertIn("00:01.00", hits[0].speaker)

    def test_no_text_asset_falls_back_to_subtitle(self) -> None:
        sub_doc = sd.SubtitleDocument.from_typetree(_make_tree([(2.0, 4.0, "Found me!")]))
        sub_env = object()
        eng = search_engine.ProjectSearchEngine()
        opts = search_engine.SearchOptions(query="Found me", include_bundles=True)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "storydata_movie_900672401.unity3d"
            p.write_bytes(b"placeholder")
            with (
                mock.patch.object(search_engine, "load_bundle_story", side_effect=bundle_io.NoTextAssetBundleError("no ta")),
                mock.patch.object(search_engine, "load_bundle_subtitle", return_value=(sub_doc, sub_env, object(), "movie_900672401")),
                mock.patch.object(search_engine, "dispose_unity_env") as dispose_mock,
            ):
                hits = eng.search_file(p, opts)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].file_type, "subtitle_bundle")
        dispose_mock.assert_called_once_with(sub_env)

    def test_non_subtitle_monobehaviour_is_silently_skipped(self) -> None:
        eng = search_engine.ProjectSearchEngine()
        opts = search_engine.SearchOptions(query="anything", include_bundles=True)
        errors: list[tuple[Path, str]] = []
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "lipsyncothers_lipsync_love_1001.unity3d"
            p.write_bytes(b"placeholder")
            with (
                mock.patch.object(search_engine, "load_bundle_story", side_effect=bundle_io.NoTextAssetBundleError("no ta")),
                mock.patch.object(search_engine, "load_bundle_subtitle", side_effect=MonoBehaviourNotFoundError("not sub")),
                mock.patch.object(search_engine, "load_bundle_lipsync", side_effect=MonoBehaviourNotFoundError("not lipsync")),
            ):
                hits = eng.search_file(p, opts, on_error=lambda fp, msg: errors.append((fp, msg)))
        self.assertEqual(hits, [])
        self.assertEqual(errors, [])

    def test_aud19d_subtitle_session_undo_preserves_negative_cdn_timing(self) -> None:
        """AUD-19d: Undoing text or timing edits on pre-existing negative-timing CDN cues never raises ValueError."""
        from core.subtitle_session import SubtitleSession
        from core.undo_journal import MasterUndoJournal

        doc = sd.SubtitleDocument.from_typetree(_make_tree([(-1.25, 2.5, "Original JP")]))
        session = SubtitleSession(doc)
        journal = MasterUndoJournal()
        journal.set_active_file("movie.unity3d")

        # 1. Text-only edit -> undo -> redo on negative-start cue
        draft = session.stage_cue()
        draft.set_row_text(0, "Translated EN")
        self.assertTrue(session.commit(journal, "movie.unity3d", draft, 0, "Edit cue", source="keyboard"))
        op = journal.pop_undo("movie.unity3d")
        self.assertIsNotNone(op)
        self.assertTrue(session.replay(op.deltas[0], reverse=True))
        self.assertEqual(doc.rows[0].text, "Original JP")
        self.assertEqual(sd.f32_bytes(doc.rows[0].start_time), sd.f32_bytes(-1.25))

        # 2. Timing edit from negative -> non-negative -> undo back to original negative
        draft2 = session.stage_cue()
        draft2.set_row_timing(0, 0.5, 2.5)
        self.assertTrue(session.commit(journal, "movie.unity3d", draft2, 0, "Fix timing", source="timing"))
        op2 = journal.pop_undo("movie.unity3d")
        self.assertIsNotNone(op2)
        self.assertTrue(session.replay(op2.deltas[0], reverse=True))
        self.assertEqual(sd.f32_bytes(doc.rows[0].start_time), sd.f32_bytes(-1.25))


class TestSubtitleCDNSmokeOptional(unittest.TestCase):
    """Optional real-bundle smoke test gated strictly on MISORA_CDN_ROOT."""

    def setUp(self) -> None:
        cdn_root = os.environ.get("MISORA_CDN_ROOT")
        if not cdn_root:
            self.skipTest("MISORA_CDN_ROOT not set")
        root = Path(cdn_root)
        if not root.is_dir():
            self.skipTest(f"MISORA_CDN_ROOT is not a directory: {cdn_root}")
        self.bundles = sorted(root.glob("storydata_movie_*.unity3d"))
        if not self.bundles:
            nested = root / "a" / "storydata" / "assetbundle"
            if nested.is_dir():
                self.bundles = sorted(nested.glob("storydata_movie_*.unity3d"))
        if not self.bundles:
            self.skipTest("No storydata_movie_*.unity3d bundles found under MISORA_CDN_ROOT")

    def test_noop_edit_timing_and_structural_roundtrip(self) -> None:
        sample = self.bundles[0]
        insp = sio.inspect_subtitle_bundle(sample)
        self.assertEqual(insp.status, sio.INSPECT_SUBTITLE)

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / sample.name
            with sio.opened_subtitle(sample) as loaded:
                sio.save_bundle_subtitle(loaded.env, loaded.mb_obj, loaded.doc, out)
            with sio.opened_subtitle(out) as reopened:
                self.assertEqual(reopened.doc.meta.total_record_count, insp.meta.total_record_count)
                reopened.doc.set_row_text(0, "Smoke Edit UTF-8 ♪")
                reopened.doc.set_row_timing(0, 1.25, 3.75)
                reopened.doc.insert_row(len(reopened.doc.rows), 99.0, 101.0, "Inserted Cue")
                sio.save_bundle_subtitle(reopened.env, reopened.mb_obj, reopened.doc, out)
            with sio.opened_subtitle(out) as check:
                self.assertEqual(check.doc.rows[0].text, "Smoke Edit UTF-8 ♪")
                self.assertEqual(sd.f32_bytes(check.doc.rows[0].start_time), sd.f32_bytes(1.25))
                self.assertEqual(sd.f32_bytes(check.doc.rows[0].end_time), sd.f32_bytes(3.75))
                self.assertEqual(check.doc.rows[-1].text, "Inserted Cue")


if __name__ == "__main__":
    unittest.main()
