"""Focused SUB-02 interchange, session and host routing regressions."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from core.subtitle_doc import SubtitleDocument, f32_bytes
from core.subtitle_scripts import read_script, render_script, write_script
from core.subtitle_session import SubtitleSession
from core.undo_journal import MasterUndoJournal


def document(rows=((0.125, 1.375, "字幕, hello"), (2.0, 3.0, "repeat"))):
    return SubtitleDocument.from_typetree(
        {"m_Name": "movie", "recordList": [
            {"startTime": a, "endTime": b, "text": text} for a, b, text in rows
        ]}, asset_name="movie",
    )


class ScriptTests(unittest.TestCase):
    def test_roundtrips(self):
        doc = document()
        with tempfile.TemporaryDirectory() as tmp:
            for ext in (".srt", ".ass", ".ssa", ".vtt", ".subtitle.json"):
                with self.subTest(ext=ext):
                    path = Path(tmp) / ("track" + ext)
                    content, _ = render_script(doc, ext)
                    write_script(path, content)
                    cues, _ = read_script(path, doc)
                    self.assertEqual([c[2] for c in cues], [r.text for r in doc.rows])
                    self.assertEqual(len(cues), 2)

    def test_ass_and_encoding(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "track.ass"
            text = ("[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
                    "Comment: ignored\nDialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,"
                    r"{\an8}{\i1}Hello, world\Nnext\hline" + "\n")
            path.write_text(text, encoding="utf-16")
            cues, notes = read_script(path, document())
            self.assertEqual(cues[0][2], "Hello, world\nnext\u00a0line")
            self.assertTrue(notes)
            path.write_text(text.replace("Hello, world", r"{\p1}m 0 0"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "vector"):
                read_script(path, document())

    def test_malformed_and_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in (("bad.vtt", "not webvtt"), ("bad.ass", "[Events]\nDialogue: bad"),
                               ("bad.subtitle.json", '{"truncated": true}')):
                with self.subTest(name=name):
                    path = Path(tmp) / name
                    path.write_text(data, encoding="utf-8")
                    with self.assertRaises((ValueError, KeyError)):
                        read_script(path, document())


class SessionTests(unittest.TestCase):
    def test_staging_locks_and_drift(self):
        doc = document()
        session = SubtitleSession(doc)
        session.locked.add(doc.rows[0].uid)
        incoming = [(9, 10, "new"), (8, 9, "changed")]
        draft = session.stage_import(incoming, False)
        self.assertEqual([r.text for r in doc.rows], ["字幕, hello", "repeat"])
        self.assertEqual([r.text for r in draft.rows], ["字幕, hello", "changed"])
        self.assertEqual(f32_bytes(draft.rows[1].start_time), f32_bytes(doc.rows[1].start_time))
        with self.assertRaises(ValueError):
            session.stage_import(incoming, True)
        session.timing_unlocked = True
        with self.assertRaises(ValueError):
            session.stage_import(incoming, True)
        session.locked.clear()
        self.assertEqual(session.stage_import(incoming, True).rows[0].start_time, 9)
        with self.assertRaises(ValueError):
            session.stage_import(incoming[:1], False)

    def test_rows_undo_after_save_and_empty_track(self):
        doc = document(())
        session = SubtitleSession(doc)
        session.timing_unlocked = True
        draft = session.stage_import([(0, 1, "first")], True)
        journal = MasterUndoJournal()
        self.assertTrue(session.commit(journal, "movie", draft, 0, "Import"))
        session.mark_saved()
        op = journal.pop_undo("movie")
        self.assertEqual(len(op.deltas), 1)
        self.assertTrue(session.replay(op.deltas[0], True))
        self.assertFalse(doc.rows)
        op = journal.pop_redo("movie")
        self.assertTrue(session.replay(op.deltas[0], False))
        self.assertEqual(doc.rows[0].text, "first")

    def test_stale_replay_rejected(self):
        session = SubtitleSession(document())
        journal = MasterUndoJournal()
        draft = session.stage_cue()
        draft.set_row_text(0, "edited")
        session.commit(journal, "movie", draft, 0, "Edit", "keyboard")
        delta = journal.pop_undo("movie").deltas[0]
        session.doc.rows[0].text = "external"
        # A mismatched row identity cannot be replayed.
        session.doc.rows[0].uid += 100000
        self.assertFalse(session.replay(delta, True))


class DropTests(unittest.TestCase):
    def test_stale_and_multiple_drop(self):
        from ui.mixins.shell_integration import ShellIntegrationMixin
        class Host(ShellIntegrationMixin):
            pass
        host = Host()
        host.logger = Mock()
        host.subtitle_session = object()
        host.grab_current = Mock(return_value=None)
        host.set_status = Mock()
        host.on_import_script = Mock()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "track.srt"
            path.write_text("x", encoding="utf-8")
            host._dnd_movie_target = object()
            host._handle_dropped_paths([path])
            host.set_status.assert_called()
            host._dnd_movie_target = host.subtitle_session
            with patch("tkinter.messagebox.showwarning") as warning:
                host._handle_dropped_paths([path, path])
                warning.assert_called_once()
            host.on_import_script.assert_not_called()


@unittest.skipUnless(os.environ.get("MISORA_CDN_ROOT"), "local CDN not configured")
class LocalCdnTests(unittest.TestCase):
    def test_read_only_movie(self):
        from core.subtitle_io import load_bundle_subtitle_with_fingerprint
        from core.bundle_io import dispose_unity_env
        path = Path(os.environ["MISORA_CDN_ROOT"]) / "a/storydata/assetbundle/storydata_movie_513700401.unity3d"
        doc, env, _, _, _ = load_bundle_subtitle_with_fingerprint(path)
        try:
            self.assertEqual(len(doc.rows), 69)
        finally:
            dispose_unity_env(env)

