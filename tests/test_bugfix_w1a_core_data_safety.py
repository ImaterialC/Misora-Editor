"""Headless regression tests for BUGFIX-W1A core data-safety defects."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import win_clipboard
from core.text_encoding import (
    BOM_UTF16_BE,
    BOM_UTF16_LE,
    DecodedText,
    detect_encoding_and_decode,
)
from core.undo_journal import BoxEditDelta, MasterUndoJournal
from core.xuat_cleanup import (
    CleanupCandidate,
    _write_per_source_archive,
    execute_cleanup,
)


class TestBugfixW1ACoreDataSafety(unittest.TestCase):
    """Pure-Python regressions; intentionally creates no Tk root or Toplevel."""

    def test_01_undo_does_not_coalesce_across_save_boundary(self) -> None:
        journal = MasterUndoJournal()
        file_path = "story.txt"
        journal.set_active_file(file_path)

        journal.record(
            BoxEditDelta(
                box_index=0,
                old_speaker="Pecorine",
                new_speaker="Pecorine",
                old_text="Initial text",
                new_text="Saved text",
                file_path=file_path,
                box_uid=101,
            )
        )
        journal.mark_saved(file_path)

        # Deliberately well inside COALESCE_WINDOW_SECS.
        journal.record(
            BoxEditDelta(
                box_index=0,
                old_speaker="Pecorine",
                new_speaker="Pecorine",
                old_text="Saved text",
                new_text="Unsaved text",
                file_path=file_path,
                box_uid=101,
            )
        )

        self.assertFalse(journal.is_clean(file_path))
        self.assertEqual(journal.get_undo_depth(file_path), 2)

        undo_saved_edit = journal.pop_undo(file_path)
        self.assertIsNotNone(undo_saved_edit)
        self.assertEqual(undo_saved_edit.deltas[0].old_text, "Saved text")
        self.assertTrue(journal.is_clean(file_path))

        undo_initial_edit = journal.pop_undo(file_path)
        self.assertIsNotNone(undo_initial_edit)
        self.assertEqual(undo_initial_edit.deltas[0].old_text, "Initial text")

    def test_02_undo_does_not_coalesce_when_redo_stack_non_empty(self) -> None:
        journal = MasterUndoJournal()
        file_path = "story.txt"
        journal.set_active_file(file_path)

        journal.record(
            BoxEditDelta(0, "Pecorine", "Pecorine", "A0", "A1", file_path=file_path, box_uid=101)
        )
        journal.record(
            BoxEditDelta(1, "Kokkoro", "Kokkoro", "B0", "B1", file_path=file_path, box_uid=202)
        )
        undone_box_2 = journal.pop_undo(file_path)
        self.assertIsNotNone(undone_box_2)
        self.assertTrue(journal.can_redo(file_path))
        self.assertEqual(journal.get_undo_depth(file_path), 1)

        # Editing Box 1 immediately after undo must make a new operation and clear redo.
        journal.record(
            BoxEditDelta(0, "Pecorine", "Pecorine", "A1", "A2", file_path=file_path, box_uid=101)
        )

        self.assertFalse(journal.can_redo(file_path))
        self.assertEqual(journal.get_undo_depth(file_path), 2)
        state = journal._file_states[file_path]
        self.assertEqual(state.undo_stack[-1].deltas[0].old_text, "A1")
        self.assertEqual(state.undo_stack[0].deltas[0].new_text, "A1")

    def test_03_undo_normal_coalescing_preserved(self) -> None:
        journal = MasterUndoJournal()
        file_path = "story.txt"
        journal.set_active_file(file_path)

        journal.record(
            BoxEditDelta(0, "Pecorine", "Pecorine", "A0", "A1", file_path=file_path, box_uid=101)
        )
        self.assertFalse(journal.is_clean(file_path))
        self.assertFalse(journal.can_redo(file_path))

        journal.record(
            BoxEditDelta(0, "Pecorine", "Pecorine", "A1", "A2", file_path=file_path, box_uid=101)
        )

        self.assertEqual(journal.get_undo_depth(file_path), 1)
        operation = journal._file_states[file_path].undo_stack[-1]
        self.assertTrue(operation.coalesced)
        self.assertEqual(operation.deltas[0].old_text, "A0")
        self.assertEqual(operation.deltas[0].new_text, "A2")

    def test_04_xuat_cleanup_cp932_emptied_and_ascii_only_succeeds(self) -> None:
        scenarios = (
            ("empty", "ペコリーヌ=おいしいごはん\n", b""),
            ("ascii-comment", "ペコリーヌ=おいしいごはん\n# comment\n", b"# comment\n"),
        )
        for label, original_text, expected_source in scenarios:
            with self.subTest(result=label), tempfile.TemporaryDirectory(prefix="misora_w1a_cp932_") as temp_dir:
                root = Path(temp_dir)
                source = root / "Main.txt"
                source.write_bytes(original_text.encode("cp932"))
                original_encoding = detect_encoding_and_decode(source.read_bytes())
                self.assertEqual(original_encoding.encoding, "cp932")
                self.assertFalse(original_encoding.has_bom)

                candidate = CleanupCandidate(
                    file_path=source,
                    rel_path="Main.txt",
                    line_number=1,
                    raw_key="ペコリーヌ",
                    raw_value="おいしいごはん",
                    value="おいしいごはん",
                    tier="applied",
                    selected=True,
                    reason="BUGFIX-W1A regression",
                )
                fingerprint = hashlib.sha256(source.read_bytes()).hexdigest()
                report = execute_cleanup(
                    candidates=[candidate],
                    source_fingerprints={source: fingerprint},
                    archive_dir=root / "archive",
                    archive_strategy="per_source_file",
                    safety_backup_enabled=False,
                )

                self.assertEqual(report.errors, [])
                self.assertIn(source, report.modified_files)
                self.assertNotIn(source, report.rolled_back_files)
                self.assertEqual(source.read_bytes(), expected_source)
                self.assertTrue(report.archived_files)
                for archive_path in report.archived_files:
                    self.assertTrue(archive_path.is_file())
                    archived = detect_encoding_and_decode(archive_path.read_bytes())
                    self.assertIn("ペコリーヌ=おいしいごはん", archived.text)

        # The archive writer has the same CP932/ASCII ambiguity when an archived
        # selection contains only ASCII, even though the originating source was CP932.
        with tempfile.TemporaryDirectory(prefix="misora_w1a_cp932_archive_ascii_") as temp_dir:
            archive = Path(temp_dir) / "ascii-only.xuat.old"
            source_decoded = DecodedText(
                text="日本語 source", encoding="cp932", has_bom=False, newline="\n", bom_bytes=b""
            )
            _write_per_source_archive(
                archive, "Main.txt", source_decoded, ["ASCII=removed"], "op-ascii", "2026-12-04", "", "test"
            )
            # Appending to a valid ASCII-only CP932 archive must retain the same allowance.
            _write_per_source_archive(
                archive, "Main.txt", source_decoded, ["ASCII=removed-again"], "op-ascii-2", "2026-12-04", "", "test"
            )
            self.assertTrue(archive.is_file())
            archive_text = archive.read_bytes().decode("cp932")
            self.assertIn("ASCII=removed", archive_text)
            self.assertIn("ASCII=removed-again", archive_text)

    def test_05_xuat_cleanup_archive_utf16_trailing_eol_handling(self) -> None:
        with tempfile.TemporaryDirectory(prefix="misora_w1a_utf16_be_") as temp_dir:
            archive = Path(temp_dir) / "archive.txt"
            # U+300A has low byte 0x0A in UTF-16-BE but is not a newline.
            archive.write_bytes(BOM_UTF16_BE + "《".encode("utf-16-be"))
            decoded = DecodedText(
                text="source",
                encoding="utf-16-be",
                has_bom=True,
                newline="\r\n",
                bom_bytes=BOM_UTF16_BE,
            )
            _write_per_source_archive(
                archive, "Main.txt", decoded, ["removed line"], "op-be", "2026-12-04", "", "test"
            )
            actual = archive.read_bytes()[len(BOM_UTF16_BE):].decode("utf-16-be")
            self.assertIn("《\r\n# [", actual)

        with tempfile.TemporaryDirectory(prefix="misora_w1a_utf16_le_") as temp_dir:
            archive = Path(temp_dir) / "archive.txt"
            # The existing LF is two bytes (0x0A, 0x00), even though the source newline is CRLF.
            archive.write_bytes(BOM_UTF16_LE + "existing\n".encode("utf-16-le"))
            decoded = DecodedText(
                text="source",
                encoding="utf-16-le",
                has_bom=True,
                newline="\r\n",
                bom_bytes=BOM_UTF16_LE,
            )
            _write_per_source_archive(
                archive, "Main.txt", decoded, ["removed line"], "op-le", "2026-12-04", "", "test"
            )
            actual = archive.read_bytes()[len(BOM_UTF16_LE):].decode("utf-16-le")
            self.assertTrue(actual.startswith("existing\n# ["))
            self.assertNotIn("existing\n\r\n# [", actual)

    def test_win_clipboard_ansi_only_content_falls_back_to_tk(self) -> None:
        class Clipboard:
            closed = False

            def OpenClipboard(self, _owner):
                return True

            def IsClipboardFormatAvailable(self, fmt):
                return fmt == win_clipboard.CF_TEXT

            def CloseClipboard(self):
                self.closed = True
                return True

        clipboard = Clipboard()
        with (
            mock.patch.object(win_clipboard.sys, "platform", "win32"),
            mock.patch.object(win_clipboard, "_user32", clipboard),
            mock.patch.object(win_clipboard, "_kernel32", object()),
        ):
            self.assertIsNone(win_clipboard.win32_clipboard_get())
        self.assertTrue(clipboard.closed)


class WaveOneStructuralSafety(unittest.TestCase):
    def test_adjacent_children_and_natural_taps(self):
        from core import continuation_box as cb
        from core.story_ast import Record, StoryDocument

        for taps in range(3):
            original = [Record(6, "print", ["A", "one"])]
            original.extend(Record(10, "touch", []) for _ in range(taps))
            original.append(Record(6, "print", ["B", "two"]))
            doc = StoryDocument(original.copy())
            cb.insert_continuation_box(doc, 0)
            cb.insert_continuation_box(doc, 1)
            cb.delete_artificial_box(doc, 1)
            cb.delete_artificial_box(doc, 1)
            self.assertEqual(list(map(id, original)), list(map(id, doc.records)))

    def test_nested_children_keep_staging_and_return_terminal_tap(self):
        from core import continuation_box as cb
        from core.story_ast import Record, StoryDocument

        doc = StoryDocument([Record(6, "print", ["A", "one"]), Record(125, "end", [])])
        cb.insert_continuation_box(doc, 0)
        doc.records.insert(1, Record(2, "bg", ["scene"]))
        doc._rebuild_boxes()
        cb.insert_continuation_box(doc, 0)
        cb.delete_artificial_box(doc, 2)
        cb.delete_artificial_box(doc, 1)
        self.assertEqual([r.cmd_id for r in doc.records], [6, 2, 125])

    def test_wrong_parent_never_merges_or_deletes(self):
        from core import continuation_box as cb
        from core.story_ast import Record, StoryDocument

        doc = StoryDocument([Record(6, "print", ["A", "one"])])
        cb.insert_continuation_box(doc, 0)
        doc.boxes[1].segs[0].record._pa04_parent_uid = -1
        before = doc.to_binary()
        self.assertEqual(cb.merge_artificial_continuation_boxes(doc), (0, set()))
        with self.assertRaises(ValueError):
            cb.delete_artificial_box(doc, 1)
        self.assertEqual(doc.to_binary(), before)

    def test_legacy_registry_recovers_only_independently_owned_chains(self):
        from core import continuation_box as cb
        from core.story_ast import Record, StoryDocument

        doc = StoryDocument([Record(6, "print", ["A", "one"]), Record(6, "print", ["B", "two"])])
        cb.insert_continuation_box(doc, 0)
        cb.insert_continuation_box(doc, 2)
        doc.boxes[1].segs[0].record.args[1] = "more"
        doc.records.insert(1, Record(2, "bg", ["scene"]))
        doc._rebuild_boxes()
        raw = doc.to_binary()
        sha = hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as td:
            registry = Path(td) / "misora_artificial_boxes.json"
            cb.save_artificial_box_registry_entry(registry, sha, doc)
            payload = json.loads(registry.read_text(encoding="utf-8"))
            entry = payload["entries"][sha]
            for desc in entry["boxes"]:
                del desc["parent_box_idx"]
            entry["synth_breakers"].pop()  # B lacks proof of ownership.
            registry.write_text(json.dumps(payload), encoding="utf-8")
            reopened = StoryDocument.from_binary(raw)
            self.assertEqual(cb.restore_artificial_box_tags(registry, sha, reopened), 2)

        merge = cb.merge_artificial_continuation_boxes
        self.assertEqual(merge(reopened, target_box_indices={3}), (0, set()))
        self.assertEqual(merge(reopened), (1, {reopened.boxes[0].uid}))
        self.assertEqual(reopened.boxes[0].text, "one more")
        self.assertEqual([r.cmd_id for r in reopened.records], [6, 2, 6, 10, 6])
        with self.assertRaises(ValueError):
            cb.delete_artificial_box(reopened, 2)

    def test_failed_rebuild_restores_live_aliases(self):
        from unittest.mock import patch
        from core import continuation_box as cb
        from core.story_ast import Record, StoryDocument

        doc = StoryDocument([Record(6, "print", ["A", "one"])])
        cb.insert_continuation_box(doc, 0)
        doc.boxes[1].segs[0].record.args[1] = "more"
        doc._rebuild_boxes()
        before, records, boxes = doc.to_binary(), doc.records[:], doc.boxes[:]
        args = records[0].args
        for failure in (None, RuntimeError("broken rebuild")):
            with patch.object(doc, "_rebuild_boxes", side_effect=failure), self.assertRaises(RuntimeError):
                cb.merge_artificial_continuation_boxes(doc)
            self.assertEqual(doc.to_binary(), before)
            self.assertIs(records[0].args, args)
            self.assertEqual(list(map(id, records)), list(map(id, doc.records)))
            self.assertEqual(list(map(id, boxes)), list(map(id, doc.boxes)))
        with patch.object(cb, "_allocate_record_uid") as allocate:
            with patch.object(doc, "_rebuild_boxes", side_effect=RuntimeError), self.assertRaises(RuntimeError):
                cb.insert_continuation_box(doc, 0)
            allocate.assert_not_called()
        self.assertEqual(doc.to_binary(), before)
        cb.delete_artificial_box(doc, 1)
        self.assertEqual(doc.boxes[0].text, "one")

    def test_grapheme_and_custom_break_stability(self):
        from core.word_wrap import iter_graphemes, wrap_text, unwrap_text, _parse_open_tag_meta

        for unit in ("\u0915\u094d\u0937", "\U0001f3f4\U000e0067\U000e0062\U000e007f"):
            self.assertEqual(iter_graphemes(unit), [unit])
        self.assertEqual(iter_graphemes("A\u200d B"), ["A\u200d", " ", "B"])
        self.assertEqual(_parse_open_tag_meta("[aabbcc-11223344]"), ("color", "[-]"))
        text = "one|two"
        for _ in range(2):
            text = wrap_text(text, len, 20, break_char="|").wrapped_text
            self.assertEqual(text, "one|two")
        self.assertEqual(unwrap_text(text, break_char="|").unwrapped_text, "one two")
        literal = r"one\ntwo"
        self.assertEqual(wrap_text(literal, len, 20).wrapped_text, literal)
        self.assertEqual(wrap_text(literal, len, 20, break_char=r"\n").original_lines, 2)

    def test_strict_codec_aliases_and_full_width(self):
        import codecs
        from core.text_encoding import encode_with_metadata, detect_encoding_and_decode

        for alias, bom in (("UTF-16LE", codecs.BOM_UTF16_LE), ("utf_16_be", codecs.BOM_UTF16_BE)):
            data = encode_with_metadata("A\nB", alias, True, "\r\n")
            self.assertEqual(data, bom + "A\r\nB".encode(alias))
        full = "ＡＢＣ１２"
        self.assertEqual(detect_encoding_and_decode(full.encode("cp932")).text, full)
        for data in (b"abc\x00", b"\x81", b"\x01" + full.encode("cp932")):
            with self.assertRaises(UnicodeDecodeError):
                detect_encoding_and_decode(data)
        with self.assertRaises(UnicodeEncodeError):
            encode_with_metadata("🌙", "cp932")


if __name__ == "__main__":
    unittest.main(verbosity=2)
