#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
tests/test_stab_w1_04_v2_empty_and_inject_contract.py
=====================================================
STAB-W1-04 regression suite covering:
  - MAP-064: Collision-free v2 round-trip for empty strings (\e), whitespace-only args,
    and ASCII control separators (\x1c-\x1f), preserving DEF-01 binary " " sentinel.
  - CQ-01 (DEC-17 Option A1): Strict ValueError BEFORE any mutation when inject_box()
    receives seg_texts with len(seg_texts) != len(box.segs), plus defensive guard in
    MisoraApp._apply_delta(BoxEditDelta).

Zero Tk roots / zero Windows GDI handles created.
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

import misora  # noqa: E402
from core.story_ast import (  # noqa: E402
    Record,
    StoryDocument,
    escape_arg,
    game_to_xuat,
    unescape_arg,
)
from core.undo_journal import BoxEditDelta  # noqa: E402


class TestStabW104V2EmptyAndInjectContract(unittest.TestCase):
    """STAB-W1-04 regression suite (MAP-064 + CQ-01 / DEC-17)."""

    def test_01_map064_empty_and_whitespace_control_v2_roundtrip(self) -> None:
        """Exact MAP-064 round-trip vector preserves args, zero spurious records, and DEF-01 binary."""
        tricky_args = [
            "",
            " ",
            "hello",
            r"\e",
            r"\\e",
            "\u00a0",
            "\u2003",
            "\u202f",
            "\x1f",
            "a\x1cb",
            "",
        ]
        doc = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Peco", ""], category="Other"),
            Record(cmd_id=32, cmd_name="cmd_32", args=list(tricky_args), category="System"),
            Record(cmd_id=35, cmd_name="tag", args=[""], category="Other"),
        ])

        v2 = doc.to_v2_text()
        rt = StoryDocument.from_v2_text(v2)

        self.assertEqual(len(rt.records), 3)
        self.assertEqual(
            [(r.cmd_id, r.cmd_name, r.args, r.category) for r in rt.records],
            [(r.cmd_id, r.cmd_name, r.args, r.category) for r in doc.records],
        )
        self.assertFalse(
            any(r.cmd_id == 0 and r.cmd_name == "Other" and r.args == [] for r in rt.records)
        )

        # DEF-01 preservation: binary serialization still encodes empty arg as " "
        bin_doc = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Peco", ""])])
        raw_bin = bin_doc.to_binary()
        rt_bin = StoryDocument.from_binary(raw_bin)
        self.assertEqual(len(rt_bin.records), 1)
        self.assertEqual(rt_bin.records[0].args, ["Peco", " "])
        self.assertEqual(StoryDocument.from_v2_text(bin_doc.to_v2_text()).to_binary(), raw_bin)

    def test_02_map064_escape_unescape_sentinel_collision_freedom(self) -> None:
        """escape_arg / unescape_arg have zero collisions across sentinels, categories, and control chars."""
        self.assertEqual(escape_arg(""), r"\e")
        self.assertEqual(unescape_arg(r"\e"), "")
        self.assertEqual(escape_arg(" "), r"\s")
        self.assertEqual(escape_arg(r"\e"), r"\\e")
        self.assertEqual(unescape_arg(r"\\e"), r"\e")

        samples = [
            "",
            " ",
            "   ",
            "\u3000",
            r"\e",
            r"\\e",
            r"a\eb",
            "Other",
            "Sound",
            r"\Sound",
            r"\b64:literal",
            "\x1c\x1d\x1e\x1f",
            "\t\r\n\u2028\u2029\x85\x0b\x0c",
            "bad\udc80byte",
        ]
        for s in samples:
            with self.subTest(sample=repr(s)):
                enc = escape_arg(s)
                self.assertNotEqual(enc, "")
                self.assertEqual(unescape_arg(enc), s)

    def test_03_map064_legacy_v2_golden_parsing_parity(self) -> None:
        """Legacy v2 scripts with LF/CRLF, explicit #id, categories, and empty touch parse identically."""
        legacy_lf = (
            "#!priconne-story v2\n"
            "\n"
            "fade#0\n"
            "Chapter Title\n"
            "System\n"
            "\n"
            "print\n"
            "Pecorine\n"
            "Hello\\nWorld\\s\n"
            "Other\n"
            "\n"
            "touch#10\n"
            "Other\n"
            "\n"
            "tag\n"
            "\\Sound\n"
            "Other\n"
            "\n"
        )
        legacy_crlf = legacy_lf.replace("\n", "\r\n")

        for label, payload in (("LF", legacy_lf), ("CRLF", legacy_crlf)):
            with self.subTest(eol=label):
                doc = StoryDocument.from_v2_text(payload)
                self.assertEqual(len(doc.records), 4)
                self.assertEqual(doc.records[0].cmd_id, 0)
                self.assertEqual(doc.records[0].args, ["Chapter Title"])
                self.assertEqual(doc.records[0].category, "System")
                self.assertEqual(doc.records[1].args, ["Pecorine", "Hello\nWorld "])
                self.assertEqual(doc.records[2].cmd_id, 10)
                self.assertEqual(doc.records[2].args, [])
                self.assertEqual(doc.records[3].cmd_id, 35)
                self.assertEqual(doc.records[3].args, ["Sound"])

    def test_04_cq01_inject_box_none_and_matching_length_succeed(self) -> None:
        """DEC-17: seg_texts=None uses redistribution fallback; matching len(seg_texts) updates segments."""
        doc1 = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Peco", "Old {0}"])])
        doc1.inject_box(0, None, "New {playername}", seg_texts=None)
        self.assertEqual(doc1.boxes[0].segs[0].text, "New {0}")

        doc1.inject_box(0, "Kokkoro", "Ignored flat", seg_texts=["Seg {playername}"])
        self.assertEqual(doc1.boxes[0].speaker, "Kokkoro")
        self.assertEqual(doc1.boxes[0].segs[0].text, "Seg {0}")

        doc2 = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Peco", "Part A "]),
            Record(cmd_id=6, cmd_name="print", args=["Peco", "Part B"]),
        ])
        doc2.inject_box(0, None, "Flat redistributed", seg_texts=None)
        self.assertEqual(len(doc2.boxes[0].segs), 2)
        self.assertEqual([s.text for s in doc2.boxes[0].segs], ["Flat redistributed", ""])

        doc2.inject_box(0, None, "Joined", seg_texts=["Seg0 {playername}", "Seg1\nline2"])
        self.assertEqual(len(doc2.boxes[0].segs), 2)
        self.assertEqual([s.text for s in doc2.boxes[0].segs], ["Seg0 {0}", "Seg1\nline2"])

    def test_05_cq01_inject_box_mismatch_raises_value_error_with_zero_mutation(self) -> None:
        """DEC-17: Mismatched seg_texts raises ValueError BEFORE any mutation (records/speaker/kind/raw)."""
        # 1-segment box with too-short ([]) and too-long (len 2) seg_texts + speaker conversion attempt
        doc1 = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Peco", "Orig 1", "extra"])])
        snap1_records = [(r.uid, r.cmd_id, r.cmd_name, list(r.args), r.category) for r in doc1.records]
        snap1_removed = set(doc1.removed_records)

        for bad_segs in ([], ["A", "B"]):
            with self.subTest(box_segs=1, bad_len=len(bad_segs)):
                with self.assertRaises(ValueError):
                    doc1.inject_box(0, "", "Should not mutate", seg_texts=bad_segs)
                self.assertEqual(
                    [(r.uid, r.cmd_id, r.cmd_name, list(r.args), r.category) for r in doc1.records],
                    snap1_records,
                )
                self.assertEqual(doc1.removed_records, snap1_removed)
                self.assertEqual(doc1.boxes[0].kind, "print")
                self.assertEqual(doc1.boxes[0].speaker, "Peco")
                self.assertEqual(doc1.boxes[0].segs[0].text, "Orig 1")
                self.assertEqual(doc1.boxes[0].segs[0].raw, "Orig 1")

        # 2-segment box with too-short ([], ["only1"]) and too-long (["a", "b", "c"]) + kind conversion attempt
        doc2 = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Peco", "Seg0"]),
            Record(cmd_id=6, cmd_name="print", args=["Peco", "Seg1"]),
        ])
        snap2_records = [(r.uid, r.cmd_id, r.cmd_name, list(r.args), r.category) for r in doc2.records]
        snap2_removed = set(doc2.removed_records)

        for bad_segs in ([], ["only1"], ["a", "b", "c"]):
            with self.subTest(box_segs=2, bad_len=len(bad_segs)):
                with self.assertRaises(ValueError):
                    doc2.inject_box(0, "", "Should not mutate", seg_texts=bad_segs)
                self.assertEqual(
                    [(r.uid, r.cmd_id, r.cmd_name, list(r.args), r.category) for r in doc2.records],
                    snap2_records,
                )
                self.assertEqual(doc2.removed_records, snap2_removed)
                self.assertEqual(len(doc2.boxes), 1)
                self.assertEqual(len(doc2.boxes[0].segs), 2)
                self.assertEqual(doc2.boxes[0].kind, "print")
                self.assertEqual([s.text for s in doc2.boxes[0].segs], ["Seg0", "Seg1"])
                self.assertEqual([s.raw for s in doc2.boxes[0].segs], ["Seg0", "Seg1"])

    def test_06_apply_delta_box_edit_defensive_guard_on_segment_mismatch(self) -> None:
        """DEC-17: MisoraApp._apply_delta(BoxEditDelta) aborts cleanly without mutating on seg mismatch."""
        doc = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Peco", "Seg0"]),
            Record(cmd_id=6, cmd_name="print", args=["Peco", "Seg1"]),
        ])
        box_uid = doc.boxes[0].uid

        app = misora.MisoraApp.__new__(misora.MisoraApp)
        app.current_file_path = None
        app.current_doc = doc
        app.current_box_idx = 0
        app._modified_boxes = set()
        app.logger = MagicMock()
        app.set_status = MagicMock()
        app._mark_document_dirty = MagicMock()
        app._update_views = MagicMock()
        app._get_active_text_widget = MagicMock(return_value=None)

        # (a) Pre-check catches mismatched target_segs cleanly without mutating or marking dirty
        bad_delta = BoxEditDelta(
            box_index=0,
            old_speaker="Peco",
            new_speaker="Kokkoro",
            old_text="Seg0Seg1",
            new_text="Corrupt",
            file_path="",
            box_uid=box_uid,
            source="test",
            old_seg_texts=["OnlyOne"],
            new_seg_texts=["A", "B", "C"],
        )
        app._apply_delta(bad_delta, reverse=True, refresh_ui=True)
        self.assertEqual(doc.boxes[0].speaker, "Peco")
        self.assertEqual([s.text for s in doc.boxes[0].segs], ["Seg0", "Seg1"])
        app.logger.warning.assert_called_once()
        app.set_status.assert_called_once()
        self.assertTrue(app.set_status.call_args.kwargs.get("is_error"))
        app._mark_document_dirty.assert_not_called()
        app._update_views.assert_not_called()

        # (b) Defense-in-depth except ValueError branch catches inject_box ValueError cleanly
        app.logger.reset_mock()
        app.set_status.reset_mock()
        good_len_delta = BoxEditDelta(
            box_index=0,
            old_speaker="Peco",
            new_speaker="Kokkoro",
            old_text="Seg0Seg1",
            new_text="New0New1",
            file_path="",
            box_uid=box_uid,
            source="test",
            old_seg_texts=["Seg0", "Seg1"],
            new_seg_texts=["New0", "New1"],
        )
        orig_inject = doc.inject_box
        doc.inject_box = MagicMock(side_effect=ValueError("Simulated inject_box contract failure"))
        try:
            app._apply_delta(good_len_delta, reverse=False, refresh_ui=True)
        finally:
            doc.inject_box = orig_inject

        app.logger.warning.assert_called_once()
        app.set_status.assert_called_once()
        app._mark_document_dirty.assert_not_called()
        self.assertEqual([s.text for s in doc.boxes[0].segs], ["Seg0", "Seg1"])

    def test_07_map064_paste_script_empty_secondary_segment_v2_roundtrip(self) -> None:
        """STAB-W1-03 handoff: 2-segment box with empty secondary segment survives v2 save/reload."""
        doc = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Peco", "Seg0 {0}"]),
            Record(cmd_id=6, cmd_name="print", args=["Peco", "Seg1"]),
        ])
        doc.inject_box(0, "Kokkoro", "Pasted {playername}\nLine", seg_texts=None)
        self.assertEqual(len(doc.boxes[0].segs), 2)
        self.assertEqual(doc.boxes[0].segs[1].text, "")

        v2 = doc.to_v2_text()
        rt = StoryDocument.from_v2_text(v2)
        self.assertEqual(len(rt.records), 2)
        self.assertEqual(len(rt.boxes), 1)
        self.assertEqual(len(rt.boxes[0].segs), 2)
        self.assertEqual(rt.boxes[0].speaker, "Kokkoro")
        self.assertEqual(
            [game_to_xuat(s.text) for s in rt.boxes[0].segs],
            [game_to_xuat(s.text) for s in doc.boxes[0].segs],
        )

    def test_08_aud11_insert_and_clone_same_speaker_preceding_breaker_and_voiced_uid(self) -> None:
        """AUD-11: insert_box/clone_boxes prevents same-speaker merge and returns exact inserted Box even when voiced."""
        from core.story_ast import BoxSnapshot

        doc = StoryDocument([
            Record(cmd_id=12, cmd_name="touch", args=["vo_adv_001"]),
            Record(cmd_id=6, cmd_name="print", args=["Yui", "aaa"]),
            Record(cmd_id=6, cmd_name="print", args=["Peco", "bbb"]),
        ])
        self.assertEqual(len(doc.boxes), 2)
        cloned = doc.clone_boxes([0], 0)
        self.assertEqual(len(cloned), 1)
        self.assertEqual(len(doc.boxes), 3)
        self.assertEqual(cloned[0].speaker, "Yui")
        self.assertEqual(cloned[0].clean_text, "aaa")
        self.assertEqual(cloned[0].voice_cue, "vo_adv_001")
        self.assertEqual([b.clean_text for b in doc.boxes], ["aaa", "aaa", "bbb"])

        # Direct insert_box between two boxes where preceding has same speaker and no breaker
        doc2 = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "first"]),
            Record(cmd_id=6, cmd_name="print", args=["Kyaru", "second"]),
        ])
        snap = BoxSnapshot(speaker="Kokkoro", voice_cue="vo_adv_002", kind="print", seg_texts=["middle"])
        inserted = doc2.insert_box(1, snap)
        self.assertEqual(len(doc2.boxes), 3)
        self.assertEqual(inserted.clean_text, "middle")
        self.assertEqual(inserted.uid, doc2.boxes[1].uid)
        self.assertEqual([b.clean_text for b in doc2.boxes], ["first", "middle", "second"])

    def test_09_aud12_literal_backslash_n_break_char_and_xuat_to_game_roundtrip(self) -> None:
        """AUD-12: Literal \\n scripts detect break_char == r'\\n' and preserve literal \\n on inject/multi-seg."""
        from core.story_ast import xuat_to_game

        self.assertEqual(xuat_to_game("line1\nline2", "\\n"), "line1\\nline2")
        self.assertNotIn("\n", xuat_to_game("line1\nline2", "\\n"))

        doc = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Peco", "Hello\\nWorld"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Seg0\\nA"]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Seg1\\nB"]),
        ])
        self.assertEqual(doc.break_char, "\\n")
        orig_bin = doc.to_binary()

        # No-op inject preserves exact binary bytes
        doc.inject_box(0, None, doc.boxes[0].clean_text)
        self.assertEqual(doc.to_binary(), orig_bin)

        # Real multi-line edit writes literal \n, never physical LF
        doc.inject_box(0, None, "Edited 1\nEdited 2")
        self.assertEqual(doc.boxes[0].segs[0].text, "Edited 1\\nEdited 2")
        self.assertNotIn("\n", doc.boxes[0].segs[0].text)

        # Multi-segment flat redistribution preserves trailing literal \n on last segment
        doc.inject_box(1, None, "Merged line\n", seg_texts=None)
        self.assertEqual(doc.boxes[1].segs[0].text, "Merged line")
        self.assertEqual(doc.boxes[1].segs[1].text, "\\n")

    def test_10_aud19a_decode_arg_rejects_malformed_base64_and_allows_whitespace(self) -> None:
        """AUD-19a: decode_arg fails closed on invalid non-Base64 bytes while tolerating ASCII whitespace."""
        import base64
        from core.story_ast import _invert3, decode_arg, encode_arg

        valid_raw = encode_arg("Priconne ADV")
        self.assertEqual(decode_arg(valid_raw), "Priconne ADV")

        ws_b64 = b" " + base64.b64encode(b"Hello") + b"\r\n"
        self.assertEqual(decode_arg(_invert3(ws_b64)), "Hello")

        corrupt_b64 = base64.b64encode(b"Hello") + b"!"
        with self.assertRaises(ValueError):
            decode_arg(_invert3(corrupt_b64))


if __name__ == "__main__":
    unittest.main()
