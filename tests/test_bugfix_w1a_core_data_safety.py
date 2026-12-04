"""Headless regression tests for BUGFIX-W1A core data-safety defects."""
from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from core.story_ast import Record, StoryDocument
from core.text_encoding import BOM_UTF16_BE, BOM_UTF16_LE, DecodedText, detect_encoding_and_decode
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

    def test_04_inject_box_same_speaker_change_does_not_merge_adjacent_boxes(self) -> None:
        doc = StoryDocument(
            [
                Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Line A"]),
                Record(cmd_id=5, cmd_name="face", args=["smile"]),
                Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Line B"]),
            ]
        )
        original_uids = [box.uid for box in doc.boxes]
        self.assertEqual(len(doc.boxes), 2)

        doc.inject_box(1, "Pecorine", "Line B")

        self.assertEqual(len(doc.boxes), 2)
        self.assertEqual([box.uid for box in doc.boxes], original_uids)
        self.assertEqual([box.clean_text for box in doc.boxes], ["Line A", "Line B"])
        inserted_breakers = [
            record for record in doc.records
            if record.cmd_id == 10 and record.cmd_name == "touch" and not record.args
        ]
        self.assertEqual(len(inserted_breakers), 1)

        # Reverting the second speaker still leaves the boxes independently addressable.
        doc.inject_box(1, "Kokkoro", "Line B")
        self.assertEqual(len(doc.boxes), 2)
        self.assertEqual([box.uid for box in doc.boxes], original_uids)

    def test_05_inject_box_same_speaker_text_edit_preserves_multibox_segments(self) -> None:
        for new_speaker in (None, "Pecorine"):
            with self.subTest(new_speaker=new_speaker):
                doc = StoryDocument(
                    [
                        Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Old A"]),
                        Record(cmd_id=5, cmd_name="face", args=["smile"]),
                        Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Old B"]),
                    ]
                )
                self.assertEqual(len(doc.boxes), 1)
                original_seg_count = len(doc.boxes[0].segs)
                original_uid = doc.boxes[0].uid
                self.assertEqual(original_seg_count, 2)

                doc.inject_box(
                    0,
                    new_speaker,
                    "Updated A\nUpdated B",
                    seg_texts=["Updated A", "Updated B"],
                )

                self.assertEqual(len(doc.boxes), 1)
                self.assertEqual(doc.boxes[0].uid, original_uid)
                self.assertEqual(len(doc.boxes[0].segs), original_seg_count)
                self.assertEqual([seg.text for seg in doc.boxes[0].segs], ["Updated A", "Updated B"])
                self.assertFalse(
                    any(record.cmd_id == 10 and record.cmd_name == "touch" and not record.args for record in doc.records)
                )

    def test_06_xuat_cleanup_cp932_emptied_and_ascii_only_succeeds(self) -> None:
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

    def test_07_xuat_cleanup_archive_utf16_trailing_eol_handling(self) -> None:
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
