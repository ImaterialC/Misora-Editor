#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
tests/test_stab_w1_05_ast_voice_span.py
=========================================
STAB-W1-05 regression suite covering MAP-036 (AST voice-cue span ownership):
  - Box.voice_record projection in _rebuild_boxes()
  - Non-contiguous _get_box_owned_record_indices() & _get_box_record_span()
  - Alignment of all 5 callers: delete_boxes, replace_box, move_box, insert_box, set_box_kind

Zero Tk roots / zero Windows GDI handles created.
"""

import sys
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from core.story_ast import BoxSnapshot, Record, StoryDocument  # noqa: E402


class TestStabW105AstVoiceSpan(unittest.TestCase):
    """STAB-W1-05 regression suite (MAP-036 AST voice-cue ownership)."""

    def test_01_delete_box0_with_intervening_face_preserves_face_no_orphan_and_undo(self) -> None:
        """[vo_A, face_X, print_0, print_1]: delete Box 0 keeps face_X, leaves Box 1 unvoiced, Undo restores."""
        vo_a = Record(cmd_id=12, cmd_name="touch", args=["vo_A"])
        face_x = Record(cmd_id=5, cmd_name="face", args=["face_X"])
        p0 = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Line Zero"])
        p1 = Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Line One"])
        doc = StoryDocument([vo_a, face_x, p0, p1])

        self.assertEqual(len(doc.boxes), 2)
        self.assertEqual(doc.boxes[0].voice_cue, "vo_A")
        self.assertIs(doc.boxes[0].voice_record, vo_a)
        self.assertEqual(doc.boxes[1].voice_cue, "")
        self.assertIsNone(doc.boxes[1].voice_record)

        snaps = doc.delete_boxes([0])
        self.assertEqual(len(snaps), 1)
        self.assertEqual(snaps[0].voice_cue, "vo_A")
        self.assertEqual(len(doc.boxes), 1)
        self.assertEqual(doc.boxes[0].speaker, "Kokkoro")
        self.assertEqual(doc.boxes[0].clean_text, "Line One")
        self.assertEqual(doc.boxes[0].voice_cue, "")
        self.assertIsNone(doc.boxes[0].voice_record)
        self.assertTrue(any(r.uid == face_x.uid for r in doc.records))
        self.assertFalse(any(r.uid == vo_a.uid for r in doc.records))
        self.assertFalse(any(r.uid == p0.uid for r in doc.records))

        # Undo via insert_box(0, snap) restores exact semantic/structural projection
        doc.insert_box(0, snaps[0])
        self.assertEqual(len(doc.boxes), 2)
        self.assertEqual(doc.boxes[0].speaker, "Pecorine")
        self.assertEqual(doc.boxes[0].clean_text, "Line Zero")
        self.assertEqual(doc.boxes[0].voice_cue, "vo_A")
        self.assertEqual(doc.boxes[1].speaker, "Kokkoro")
        self.assertEqual(doc.boxes[1].voice_cue, "")
        self.assertTrue(any(r.uid == face_x.uid for r in doc.records))

        rt = StoryDocument.from_binary(doc.to_binary())
        self.assertEqual(len(rt.boxes), 2)
        self.assertEqual(rt.boxes[0].voice_cue, "vo_A")
        self.assertEqual(rt.boxes[1].voice_cue, "")

    def test_02_delete_box1_and_insert_before_box1_keeps_vo_b_attached(self) -> None:
        """[print_0, vo_B, face_Y, print_1]: insert_box(1) keeps vo_B on Box 2; delete_boxes([1]) keeps face_Y."""
        p0 = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Line Zero"])
        vo_b = Record(cmd_id=12, cmd_name="touch", args=["vo_B"])
        face_y = Record(cmd_id=5, cmd_name="face", args=["face_Y"])
        p1 = Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Line One"])

        # (a) insert_box(1, snap) must anchor touch#10 BEFORE vo_B (never between vo_B and print_1)
        doc_ins = StoryDocument([p0, vo_b, face_y, p1])
        doc_ins.insert_box(1, BoxSnapshot(speaker="Kyaru", voice_cue="vo_INS", kind="print", seg_texts=["Inserted"]))
        self.assertEqual(len(doc_ins.boxes), 3)
        self.assertEqual([b.speaker for b in doc_ins.boxes], ["Pecorine", "Kyaru", "Kokkoro"])
        self.assertEqual([b.voice_cue for b in doc_ins.boxes], ["", "vo_INS", "vo_B"])
        self.assertIs(doc_ins.boxes[2].voice_record, vo_b)
        self.assertTrue(any(r.uid == face_y.uid for r in doc_ins.records))

        # (b) delete_boxes([1]) removes vo_B + print_1, preserves Box 0 and face_Y
        p0_b = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Line Zero"])
        vo_b2 = Record(cmd_id=12, cmd_name="touch", args=["vo_B"])
        face_y2 = Record(cmd_id=5, cmd_name="face", args=["face_Y"])
        p1_b = Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Line One"])
        doc_del = StoryDocument([p0_b, vo_b2, face_y2, p1_b])

        snaps = doc_del.delete_boxes([1])
        self.assertEqual(len(doc_del.boxes), 1)
        self.assertEqual(doc_del.boxes[0].speaker, "Pecorine")
        self.assertEqual(doc_del.boxes[0].voice_cue, "")
        self.assertTrue(any(r.uid == face_y2.uid for r in doc_del.records))
        self.assertFalse(any(r.uid == vo_b2.uid for r in doc_del.records))

        doc_del.insert_box(1, snaps[0])
        self.assertEqual(len(doc_del.boxes), 2)
        self.assertEqual(doc_del.boxes[1].voice_cue, "vo_B")
        self.assertTrue(any(r.uid == face_y2.uid for r in doc_del.records))

    def test_03_multiple_voice_cues_and_box0_metadata_interaction(self) -> None:
        """Multiple voice cues [vo_A, vo_B, face_X, print_0, print_1], cmd_name='voice', and Box 0 metadata."""
        vo_a = Record(cmd_id=12, cmd_name="touch", args=["vo_A"])
        vo_b = Record(cmd_id=12, cmd_name="touch", args=["vo_B"])
        face_x = Record(cmd_id=5, cmd_name="face", args=["face_X"])
        p0 = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Box 0"])
        p1 = Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Box 1"])
        doc = StoryDocument([vo_a, vo_b, face_x, p0, p1])

        self.assertEqual(doc.boxes[0].voice_cue, "vo_B")
        self.assertIs(doc.boxes[0].voice_record, vo_b)
        self.assertEqual(doc._get_box_owned_record_indices(doc.boxes[0]), {1, 3})
        self.assertEqual(doc._get_box_record_span(doc.boxes[0]), (1, 3, vo_b))

        # Deleting Box 0 removes only effective vo_B + p0; superseded unowned vo_A stays in records
        # and attaches to Box 1 (single-owner conservation avoids unrecoverable BoxSnapshot data loss).
        doc.delete_boxes([0])
        self.assertEqual(len(doc.boxes), 1)
        self.assertTrue(any(r.uid == vo_a.uid for r in doc.records))
        self.assertTrue(any(r.uid == face_x.uid for r in doc.records))
        self.assertFalse(any(r.uid == vo_b.uid for r in doc.records))
        self.assertEqual(doc.boxes[0].voice_cue, "vo_A")

        # Override 2: cmd_id=9 cmd_name="voice" ownership across intervening face_V
        vo_cmd = Record(cmd_id=9, cmd_name="voice", args=["vo_VOICE_CMD"])
        face_v = Record(cmd_id=5, cmd_name="face", args=["face_V"])
        pv0 = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Voice Cmd Zero"])
        pv1 = Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Voice Cmd One"])
        doc_vcmd = StoryDocument([vo_cmd, face_v, pv0, pv1])
        self.assertEqual(doc_vcmd.boxes[0].voice_cue, "vo_VOICE_CMD")
        self.assertIs(doc_vcmd.boxes[0].voice_record, vo_cmd)
        doc_vcmd.delete_boxes([0])
        self.assertEqual(len(doc_vcmd.boxes), 1)
        self.assertFalse(any(r.uid == vo_cmd.uid for r in doc_vcmd.records))
        self.assertFalse(any(r.uid == pv0.uid for r in doc_vcmd.records))
        self.assertTrue(any(r.uid == face_v.uid for r in doc_vcmd.records))
        self.assertEqual(doc_vcmd.boxes[0].voice_cue, "")
        self.assertIsNone(doc_vcmd.boxes[0].voice_record)

        # Box 0 metadata (cmd_id=0 title, 1 summary, 32 subtitle): breakers reset stale vo_*,
        # and deleting Box 0 preserves all metadata + staging records.
        r_title = Record(cmd_id=0, cmd_name="fade", args=["Ep Title"])
        r_sum = Record(cmd_id=1, cmd_name="log", args=["Ep Summary"])
        r_sub = Record(cmd_id=32, cmd_name="cmd_32", args=["Ep Sub"])
        vo_meta = Record(cmd_id=12, cmd_name="touch", args=["vo_M"])
        face_m = Record(cmd_id=5, cmd_name="face", args=["face_M"])
        pm0 = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "First"])
        pm1 = Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Second"])
        doc_meta = StoryDocument([r_title, r_sum, r_sub, vo_meta, face_m, pm0, pm1])

        doc_meta.delete_boxes([0])
        self.assertEqual(doc_meta.get_metadata(), {"title": "Ep Title", "subtitle": "Ep Sub", "summary": "Ep Summary"})
        self.assertTrue(any(r.uid == face_m.uid for r in doc_meta.records))
        self.assertEqual(doc_meta.boxes[0].voice_cue, "")

        # Stale voice cue BEFORE cmd_id=0 title breaker must never be owned by Box 0
        vo_stale = Record(cmd_id=12, cmd_name="touch", args=["vo_stale"])
        r_brk0 = Record(cmd_id=0, cmd_name="fade", args=["Ep Title"])
        face_s = Record(cmd_id=5, cmd_name="face", args=["face_S"])
        ps0 = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "After Title"])
        doc_brk = StoryDocument([vo_stale, r_brk0, face_s, ps0])
        self.assertEqual(doc_brk.boxes[0].voice_cue, "")
        self.assertIsNone(doc_brk.boxes[0].voice_record)
        self.assertEqual(doc_brk._get_box_owned_record_indices(doc_brk.boxes[0]), {3})

    def test_04_move_box_forward_and_backward_preserves_staging_and_voice(self) -> None:
        """move_box (0->1 and 1->0) moves only owned vo_* + segs, keeps face_* in place, preserves dest vo_*."""
        def _build():
            vo_a = Record(cmd_id=12, cmd_name="touch", args=["vo_A"])
            fx = Record(cmd_id=5, cmd_name="face", args=["face_X"])
            p0 = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Zero"])
            vo_b = Record(cmd_id=12, cmd_name="touch", args=["vo_B"])
            fy = Record(cmd_id=5, cmd_name="face", args=["face_Y"])
            p1 = Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "One"])
            return StoryDocument([vo_a, fx, p0, vo_b, fy, p1]), fx.uid, fy.uid

        # Forward 0 -> 1
        doc_f, fx_uid, fy_uid = _build()
        doc_f.move_box(0, 1)
        self.assertEqual([b.clean_text for b in doc_f.boxes], ["One", "Zero"])
        self.assertEqual([b.voice_cue for b in doc_f.boxes], ["vo_B", "vo_A"])
        rec_uids_f = [r.uid for r in doc_f.records]
        self.assertIn(fx_uid, rec_uids_f)
        self.assertIn(fy_uid, rec_uids_f)
        self.assertLess(rec_uids_f.index(fx_uid), rec_uids_f.index(doc_f.boxes[0].voice_record.uid))

        # Backward 1 -> 0
        doc_b, fx_uid_b, fy_uid_b = _build()
        doc_b.move_box(1, 0)
        self.assertEqual([b.clean_text for b in doc_b.boxes], ["One", "Zero"])
        self.assertEqual([b.voice_cue for b in doc_b.boxes], ["vo_B", "vo_A"])
        rec_uids_b = [r.uid for r in doc_b.records]
        self.assertIn(fx_uid_b, rec_uids_b)
        self.assertIn(fy_uid_b, rec_uids_b)

        # Same-speaker gap-breaker insertion must stay BEFORE surviving Box's vo_*
        p_prev = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Prev"])
        vo_m = Record(cmd_id=12, cmd_name="touch", args=["vo_M"])
        fm = Record(cmd_id=5, cmd_name="face", args=["face_M"])
        p_mid = Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Mid"])
        vo_n = Record(cmd_id=12, cmd_name="touch", args=["vo_N"])
        p_next = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Next"])
        doc_gap = StoryDocument([p_prev, vo_m, fm, p_mid, vo_n, p_next])
        doc_gap.move_box(1, 2)
        self.assertEqual([b.clean_text for b in doc_gap.boxes], ["Prev", "Next", "Mid"])
        self.assertEqual([b.voice_cue for b in doc_gap.boxes], ["", "vo_N", "vo_M"])
        self.assertTrue(any(r.uid == fm.uid for r in doc_gap.records))

    def test_05_replace_box_preserves_staging_no_stranded_voice_and_qwb01(self) -> None:
        """replace_box on [vo_A, face_X, print_0, print_1] keeps face_X, removes vo_A, enforces QW-B01."""
        vo_a = Record(cmd_id=12, cmd_name="touch", args=["vo_A"])
        face_x = Record(cmd_id=5, cmd_name="face", args=["face_X"])
        p0 = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Old Zero"])
        p1 = Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "One"])
        doc = StoryDocument([vo_a, face_x, p0, p1])

        old_snap = doc.replace_box(
            0,
            BoxSnapshot(speaker="Kokkoro", voice_cue="", kind="print", seg_texts=["Replaced Zero"]),
        )
        self.assertEqual(old_snap.voice_cue, "vo_A")
        self.assertEqual(len(doc.boxes), 2)
        self.assertEqual([b.speaker for b in doc.boxes], ["Kokkoro", "Kokkoro"])
        self.assertEqual([b.clean_text for b in doc.boxes], ["Replaced Zero", "One"])
        self.assertEqual([b.voice_cue for b in doc.boxes], ["", ""])
        self.assertTrue(any(r.uid == face_x.uid for r in doc.records))
        self.assertFalse(any(r.uid == vo_a.uid for r in doc.records))

        # Replacing with a new voice cue preceded by same speaker keeps new voice attached
        p_prev = Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Prev"])
        vo_old = Record(cmd_id=12, cmd_name="touch", args=["vo_OLD"])
        face_y = Record(cmd_id=5, cmd_name="face", args=["face_Y"])
        p_cur = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Cur"])
        doc2 = StoryDocument([p_prev, vo_old, face_y, p_cur])
        doc2.replace_box(
            1,
            BoxSnapshot(speaker="Kokkoro", voice_cue="vo_NEW", kind="print", seg_texts=["New Cur"]),
        )
        self.assertEqual(len(doc2.boxes), 2)
        self.assertEqual(doc2.boxes[1].voice_cue, "vo_NEW")
        self.assertTrue(any(r.uid == face_y.uid for r in doc2.records))
        self.assertFalse(any(r.uid == vo_old.uid for r in doc2.records))

    def test_06_set_box_kind_preserves_voice_and_staging_across_breakers(self) -> None:
        """set_box_kind (print <-> tag) anchors touch#10 before vo_B, keeping vo_B and face_Y intact."""
        t0 = Record(cmd_id=35, cmd_name="tag", args=["Narration Zero"])
        vo_b = Record(cmd_id=12, cmd_name="touch", args=["vo_B"])
        face_y = Record(cmd_id=5, cmd_name="face", args=["face_Y"])
        p1 = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Spoken One"])
        doc = StoryDocument([t0, vo_b, face_y, p1])

        doc.set_box_kind(1, "tag")
        self.assertEqual(len(doc.boxes), 2)
        self.assertEqual([b.kind for b in doc.boxes], ["tag", "tag"])
        self.assertEqual(doc.boxes[1].voice_cue, "vo_B")
        self.assertIs(doc.boxes[1].voice_record, vo_b)
        self.assertTrue(any(r.uid == face_y.uid for r in doc.records))

        # Reverse: print_0(Narrator) + vo_B + face_Y + tag_1 -> print
        p0_n = Record(cmd_id=6, cmd_name="print", args=["Narrator", "Spoken Zero"])
        vo_b2 = Record(cmd_id=12, cmd_name="touch", args=["vo_B"])
        face_y2 = Record(cmd_id=5, cmd_name="face", args=["face_Y"])
        t1 = Record(cmd_id=35, cmd_name="tag", args=["Narration One"])
        doc2 = StoryDocument([p0_n, vo_b2, face_y2, t1])

        doc2.set_box_kind(1, "print")
        self.assertEqual(len(doc2.boxes), 2)
        self.assertEqual([b.kind for b in doc2.boxes], ["print", "print"])
        self.assertEqual(doc2.boxes[1].voice_cue, "vo_B")
        self.assertIs(doc2.boxes[1].voice_record, vo_b2)
        self.assertTrue(any(r.uid == face_y2.uid for r in doc2.records))

    def test_07_multisegment_intervening_command_and_binary_v2_roundtrip_35_32(self) -> None:
        """Multi-seg [vo_A, face_X, p0_seg0, se_Z, p0_seg1] preserves staging + cmd_id 35/32 round-trip."""
        def _build_multi():
            sub = Record(cmd_id=32, cmd_name="cmd_32", args=["SubLine"])
            vo_a = Record(cmd_id=12, cmd_name="touch", args=["vo_A"])
            fx = Record(cmd_id=5, cmd_name="face", args=["face_X"])
            s0 = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Seg Zero "])
            se_z = Record(cmd_id=8, cmd_name="se", args=["se_Z"])
            s1 = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Seg One"])
            t1 = Record(cmd_id=35, cmd_name="tag", args=["Narr"])
            return StoryDocument([sub, vo_a, fx, s0, se_z, s1, t1]), (sub, vo_a, fx, s0, se_z, s1, t1)

        doc_del, (sub, vo_a, fx, s0, se_z, s1, t1) = _build_multi()
        self.assertEqual(len(doc_del.boxes), 2)
        self.assertEqual(len(doc_del.boxes[0].segs), 2)
        self.assertEqual(doc_del._get_box_owned_record_indices(doc_del.boxes[0]), {1, 3, 5})

        doc_del.delete_boxes([0])
        self.assertEqual(len(doc_del.boxes), 1)
        self.assertEqual(doc_del.boxes[0].kind, "tag")
        self.assertEqual(doc_del.boxes[0].voice_cue, "")
        uids_del = {r.uid for r in doc_del.records}
        self.assertTrue({sub.uid, fx.uid, se_z.uid, t1.uid}.issubset(uids_del))
        self.assertFalse(any(u in uids_del for u in (vo_a.uid, s0.uid, s1.uid)))

        # Replace on multi-segment box preserves fx + se_z + cmd_32 + cmd_35
        doc_rep, (sub2, vo_a2, fx2, s0_2, se_z2, s1_2, t1_2) = _build_multi()
        doc_rep.replace_box(
            0,
            BoxSnapshot(speaker="Kokkoro", voice_cue="vo_R", kind="print", seg_texts=["R0 ", "R1"]),
        )
        uids_rep = {r.uid for r in doc_rep.records}
        self.assertTrue({sub2.uid, fx2.uid, se_z2.uid, t1_2.uid}.issubset(uids_rep))
        self.assertFalse(any(u in uids_rep for u in (vo_a2.uid, s0_2.uid, s1_2.uid)))
        self.assertEqual(doc_rep.boxes[0].voice_cue, "vo_R")
        self.assertEqual(doc_rep.boxes[1].voice_cue, "")

        # Binary + v2 round-trip preserves cmd_id 32 and 35 unchanged
        bin_rt = StoryDocument.from_binary(doc_rep.to_binary())
        v2_rt = StoryDocument.from_v2_text(doc_rep.to_v2_text())
        for rt in (bin_rt, v2_rt):
            self.assertEqual([r.cmd_id for r in rt.records], [r.cmd_id for r in doc_rep.records])
            self.assertTrue(any(r.cmd_id == 32 and r.args == ["SubLine"] for r in rt.records))
            self.assertTrue(any(r.cmd_id == 35 and r.args == ["Narr"] for r in rt.records))


if __name__ == "__main__":
    unittest.main()
