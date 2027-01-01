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


class TestV153AdvCommandProjection(unittest.TestCase):
    """V153-STEP1 read-only native ADV command projection (core/adv_commands.py)."""

    @staticmethod
    def _print(speaker: str, text: str) -> Record:
        return Record(cmd_id=6, cmd_name="print", args=[speaker, text])

    @staticmethod
    def _size(*args: str) -> Record:
        return Record(cmd_id=36, cmd_name="situation", args=list(args))

    @staticmethod
    def _window(*args: str) -> Record:
        return Record(cmd_id=85, cmd_name="cmd_85", args=list(args))

    @staticmethod
    def _cmd(cid: int, *args: str) -> Record:
        return Record(cmd_id=cid, cmd_name=f"cmd_{cid}", args=list(args))

    def test_official_labels_cover_all_129_ids(self) -> None:
        from core.adv_commands import OFFICIAL_COMMAND_NAMES, format_official_command_label

        self.assertEqual(len(OFFICIAL_COMMAND_NAMES), 129)
        self.assertEqual(set(OFFICIAL_COMMAND_NAMES), set(range(-1, 128)))
        self.assertEqual(OFFICIAL_COMMAND_NAMES[36], "TEXT_SIZE")
        self.assertEqual(OFFICIAL_COMMAND_NAMES[85], "CHANGE_WINDOW")
        self.assertEqual(OFFICIAL_COMMAND_NAMES[123], "TEXT_SPACING_Y")
        self.assertEqual(format_official_command_label(36), "36 TEXT_SIZE")
        self.assertEqual(format_official_command_label(999), "999 UNKNOWN_999")

    def test_default_state_is_assumption_only_and_never_writes(self) -> None:
        from core.adv_commands import CHANGE_WINDOW, TEXT_SIZE, resolve_document_adv_state

        doc = StoryDocument([
            self._print("A", "one"), self._cmd(10),
            self._print("B", "two"), self._cmd(10),
            self._print("C", "three"),
        ])
        self.assertEqual(len(doc.boxes), 3)
        before_records = [(r.uid, r.cmd_id, r.cmd_name, list(r.args)) for r in doc.records]
        before_v2 = doc.to_v2_text()

        states = resolve_document_adv_state(doc)
        self.assertEqual(set(states), {0, 1, 2})
        for state in states.values():
            self.assertEqual(state.field(TEXT_SIZE), "Default (~23)")
            self.assertEqual(state.field(CHANGE_WINDOW), "Default (~Normal)")
            self.assertEqual(state.assumptions, ("Size ~23", "Window ~Normal"))
            self.assertEqual(state.reasons, ())

        # Inspection is pure: no record, argument, UID or serialization drift.
        self.assertEqual(
            [(r.uid, r.cmd_id, r.cmd_name, list(r.args)) for r in doc.records],
            before_records,
        )
        self.assertEqual(doc.to_v2_text(), before_v2)
        self.assertEqual(len(doc.records), 5)

    def test_script_then_inherited_and_explicit_23(self) -> None:
        from core.adv_commands import TEXT_SIZE, resolve_document_adv_state

        doc = StoryDocument([
            self._print("A", "one"),
            self._size("38"),
            self._print("B", "two"),
            self._print("C", "three"),
            self._size("23"),
            self._print("D", "four"),
        ])
        self.assertEqual(len(doc.boxes), 4)
        states = resolve_document_adv_state(doc)

        self.assertEqual(states[0].field(TEXT_SIZE), "Default (~23)")
        self.assertEqual(states[1].field(TEXT_SIZE), "38 · Script")
        self.assertEqual(states[2].field(TEXT_SIZE), "38 · Inherited")
        self.assertEqual(states[3].field(TEXT_SIZE), "23 · Script")

        setting = states[2].segments[0].get(TEXT_SIZE)
        self.assertIsNotNone(setting)
        self.assertEqual((setting.first_box, setting.last_box), (1, 2))
        self.assertEqual(setting.display, "38")
        later = states[3].segments[0].get(TEXT_SIZE)
        self.assertEqual((later.first_box, later.last_box), (3, 3))

    def test_invalid_size_is_labelled_not_substituted(self) -> None:
        from core.adv_commands import TEXT_SIZE, resolve_document_adv_state

        for bad_args in ((), ("abc",), ("23", "extra"), ("0",), ("+5",), (" 38",), ("５",)):
            with self.subTest(args=bad_args):
                doc = StoryDocument([
                    self._size(*bad_args),
                    self._print("A", "one"),
                ])
                state = resolve_document_adv_state(doc)[0]
                self.assertEqual(state.field(TEXT_SIZE), "Invalid")
                self.assertIn("Invalid 36 TEXT_SIZE", state.reasons)
                self.assertIsNone(state.segments[0].get(TEXT_SIZE).value)

    def test_window_values_names_and_invalid(self) -> None:
        from core.adv_commands import CHANGE_WINDOW, WINDOW_VISIBLE, resolve_document_adv_state

        doc = StoryDocument([
            self._window("2"),
            self._print("A", "one"),
            self._window("3"),
            self._print("B", "two"),
            self._window("9"),
            self._print("C", "three"),
        ])
        states = resolve_document_adv_state(doc)
        self.assertEqual(states[0].field(CHANGE_WINDOW), "Feeling · Script")
        self.assertEqual(states[1].field(CHANGE_WINDOW), "Emphasis · Script")
        self.assertEqual(states[2].field(CHANGE_WINDOW), "Invalid")
        self.assertIn("Invalid 85 CHANGE_WINDOW", states[2].reasons)

        vis = StoryDocument([
            self._cmd(41, "true"),
            self._print("A", "one"),
        ])
        seg = resolve_document_adv_state(vis)[0].segments[0]
        self.assertIs(seg.get(WINDOW_VISIBLE).value, True)
        bad_vis = StoryDocument([
            self._cmd(41, "maybe"),
            self._print("A", "one"),
        ])
        bad_state = resolve_document_adv_state(bad_vis)[0]
        self.assertIn("Invalid 41 WINDOW_VISIBLE", bad_state.reasons)

    def test_mixed_segments_and_branch_uncertainty(self) -> None:
        from core.adv_commands import CHANGE_WINDOW, resolve_document_adv_state

        # 85 lands between two segments of the same box -> Mixed, not a guess.
        mixed = StoryDocument([
            self._print("A", "seg one "),
            self._window("2"),
            self._print("A", "seg two"),
        ])
        self.assertEqual(len(mixed.boxes), 1)
        self.assertEqual(len(mixed.boxes[0].segs), 2)
        state = resolve_document_adv_state(mixed)[0]
        self.assertEqual(state.field(CHANGE_WINDOW), "Mixed")
        self.assertIn("Mixed CHANGE_WINDOW sources", state.reasons)
        # Size stays an explicit assumption; the mixed window still suppresses fit.
        self.assertEqual(state.field(36), "Default (~23)")

        # Official branch commands (TAG=7, GOTO=8, CHOICE=11) taint later boxes.
        for branch_id in (7, 8, 11):
            with self.subTest(branch=branch_id):
                doc = StoryDocument([
                    self._print("A", "before"),
                    self._cmd(branch_id),
                    self._print("B", "after"),
                ])
                states = resolve_document_adv_state(doc)
                self.assertEqual(states[0].field(36), "Default (~23)")
                self.assertEqual(states[1].field(36), "Unknown")
                self.assertIn("Branch path unknown", states[1].reasons)

    def test_unresolved_duplicate_uid_is_unknown(self) -> None:
        from core.adv_commands import TEXT_SIZE, resolve_document_adv_state

        doc = StoryDocument([
            self._print("A", "one"),
            self._print("B", "two"),
        ])
        dup = doc.records[0]
        doc.records.append(dup)
        doc._rebuild_boxes()
        states = resolve_document_adv_state(doc)
        touched = [s for s in states.values() if any(seg.uid == dup.uid for seg in s.segments)]
        self.assertTrue(touched)
        for state in touched:
            self.assertEqual(state.field(TEXT_SIZE), "Unknown")

    def test_independent_36_and_85_reach(self) -> None:
        from core.adv_commands import CHANGE_WINDOW, TEXT_SIZE, resolve_document_adv_state

        doc = StoryDocument([
            self._print("A", "one"),
            self._size("38"),
            self._print("B", "two"),
            self._window("2"),
            self._print("C", "three"),
            self._print("D", "four"),
        ])
        self.assertEqual(len(doc.boxes), 4)
        states = resolve_document_adv_state(doc)
        self.assertEqual(states[1].field(TEXT_SIZE), "38 · Script")
        self.assertEqual(states[1].field(CHANGE_WINDOW), "Default (~Normal)")
        self.assertEqual(states[2].field(TEXT_SIZE), "38 · Inherited")
        self.assertEqual(states[2].field(CHANGE_WINDOW), "Feeling · Script")
        self.assertEqual(states[3].field(TEXT_SIZE), "38 · Inherited")
        self.assertEqual(states[3].field(CHANGE_WINDOW), "Feeling · Inherited")
        win = states[3].segments[0].get(CHANGE_WINDOW)
        self.assertEqual((win.first_box, win.last_box), (2, 3))

    def test_spacing_y_and_unmodelled_commands_suppress_fit(self) -> None:
        from core.adv_commands import TEXT_SPACING_Y, resolve_document_adv_state

        for args in (("2",), ("0",)):
            with self.subTest(args=args):
                doc = StoryDocument([
                    self._cmd(TEXT_SPACING_Y, *args),
                    self._print("A", "one"),
                ])
                state = resolve_document_adv_state(doc)[0]
                self.assertTrue(state.reasons)
                self.assertTrue(any("123 TEXT_SPACING_Y" in r for r in state.reasons))

        doc = StoryDocument([
            self._cmd(113, "1"),
            self._print("A", "one"),
        ])
        state = resolve_document_adv_state(doc)[0]
        seg = state.segments[0]
        self.assertIsNotNone(seg.get(113))
        self.assertEqual(seg.get(113).label, "113 TEXT_COLOR")

    def test_removed_setter_is_inactive(self) -> None:
        from core.adv_commands import CHANGE_WINDOW, TEXT_SIZE, resolve_document_adv_state

        keep = self._size("38")
        drop = self._window("2")
        doc = StoryDocument([
            keep,
            self._print("A", "one"),
            drop,
            self._print("B", "two"),
        ])
        doc.removed_records.add(drop.uid)
        doc._rebuild_boxes()
        states = resolve_document_adv_state(doc)
        self.assertEqual(states[0].field(TEXT_SIZE), "38 · Script")
        self.assertEqual(states[1].field(CHANGE_WINDOW), "Default (~Normal)")
        self.assertIsNone(states[1].segments[0].get(CHANGE_WINDOW))
        # Serialization still honours the inactive record.
        self.assertNotIn("cmd_85", doc.to_v2_text())

    def test_projection_is_per_uid_for_repeated_display_ids(self) -> None:
        from core.adv_commands import TEXT_SIZE, resolve_document_adv_state

        doc = StoryDocument([
            self._print("A", "one"),
            self._size("30"),
            self._print("B", "two"),
            self._print("C", "three"),
        ])
        states = resolve_document_adv_state(doc)
        uids = {seg.uid for s in states.values() for seg in s.segments}
        self.assertEqual(len(uids), 3)
        self.assertEqual(states[1].field(TEXT_SIZE), "30 · Script")
        self.assertEqual(states[2].field(TEXT_SIZE), "30 · Inherited")


class TestV154AdvEdits(unittest.TestCase):
    """V154-STEP2 pure planner contracts (core/adv_edits.py). No Tk, no host.

    Owner decision (2026-12-27): after persisted opt-in and a clean structural
    assessment, argument zero of one existing 36/85 setter may be replaced.
    The reviewed QUALIFIED_TRANSITIONS policy set and the policy/transition
    APIs are removed; Size accepts the whole 4-100 range and Window 1-3.
    """

    @staticmethod
    def _print(speaker: str, text: str) -> Record:
        return Record(cmd_id=6, cmd_name="print", args=[speaker, text])

    @staticmethod
    def _size(*args: str) -> Record:
        return Record(cmd_id=36, cmd_name="situation", args=list(args))

    @staticmethod
    def _window(*args: str) -> Record:
        return Record(cmd_id=85, cmd_name="cmd_85", args=list(args))

    @staticmethod
    def _cmd(cid: int, *args: str) -> Record:
        return Record(cmd_id=cid, cmd_name=f"cmd_{cid}", args=list(args))

    def test_assess_ok_lists_full_domain_choices_without_mutation(self) -> None:
        from core import adv_edits

        doc = StoryDocument([
            self._size("50"), self._print("A", "one"), self._print("B", "two"),
            self._size("23"), self._print("C", "three"),
        ])
        before = doc.to_v2_text()
        info = adv_edits.assess_existing_adv_edit(doc, 1, 36)
        self.assertEqual(info.code, "ok")
        self.assertEqual(info.reason, "")
        # Every in-range value except the current one is a choice, including
        # off-preset values and both range boundaries.
        self.assertEqual(info.choices, tuple(v for v in range(4, 101) if v != 50))
        for edge in (4, 7, 99, 100):
            self.assertIn(edge, info.choices)
        self.assertNotIn(50, info.choices)
        self.assertNotIn(3, info.choices)
        self.assertNotIn(101, info.choices)
        target = info.target
        self.assertTrue(target.shared)
        self.assertEqual((target.first, target.last, target.count), (0, 1, 2))
        self.assertEqual(target.args, ("50",))
        self.assertEqual(target.value, 50)
        self.assertEqual(target.boundary, (3, doc.records[3].uid, ("23",)))
        self.assertEqual(doc.records[target.row].args, ["50"])
        self.assertEqual(doc.to_v2_text(), before)

        # Single-consumer Window case offers exactly the other named values.
        single = StoryDocument([
            self._window("2"), self._print("A", "one"), self._window("1"),
            self._print("B", "two"),
        ])
        winfo = adv_edits.assess_existing_adv_edit(single, 0, 85)
        self.assertEqual(winfo.code, "ok")
        self.assertEqual(winfo.choices, (1, 3))
        self.assertFalse(winfo.target.shared)
        wprop = adv_edits.plan_existing_adv_edit(single, 0, 85, 3)
        self.assertIsInstance(wprop, adv_edits.AdvEditProposal)
        self.assertEqual(wprop.argument, "3")
        self.assertEqual(wprop.projected.field(85), "Emphasis · Script")

    def test_size_boundaries_off_preset_and_invalid_destinations(self) -> None:
        from core import adv_edits

        doc = StoryDocument([self._size("050"), self._print("A", "one")])
        info = adv_edits.assess_existing_adv_edit(doc, 0, 36)
        self.assertEqual(info.target.value, 50)
        self.assertEqual(info.target.args, ("050",))
        # Both range edges and off-preset values plan cleanly.
        for value in (4, 7, 23, 99, 100):
            with self.subTest(value=value):
                proposal = adv_edits.plan_existing_adv_edit(doc, 0, 36, value)
                self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
                self.assertEqual(proposal.argument, str(value))
        # Numeric equality is rejected even though "050" spells the same value.
        self.assertEqual(
            adv_edits.plan_existing_adv_edit(doc, 0, 36, 50).code, "value")
        # Out-of-range, non-int, malformed and forged destinations are refused.
        for bad in (3, 101, -4, 23.0, "23", " 23", "023", True, None):
            with self.subTest(value=bad):
                self.assertEqual(
                    adv_edits.plan_existing_adv_edit(doc, 0, 36, bad).code, "value")
        # A current value outside 4-100 stays a valid source but is never a
        # destination; only in-range replacements are offered.
        off = StoryDocument([self._size("150"), self._print("A", "one")])
        oinfo = adv_edits.assess_existing_adv_edit(off, 0, 36)
        self.assertEqual(oinfo.code, "ok")
        self.assertEqual(oinfo.target.value, 150)
        self.assertNotIn(150, oinfo.choices)
        self.assertIn(4, oinfo.choices)
        self.assertIn(100, oinfo.choices)

    def test_window_domain_validation(self) -> None:
        from core import adv_edits

        doc = StoryDocument([self._window("1"), self._print("A", "one")])
        info = adv_edits.assess_existing_adv_edit(doc, 0, 85)
        self.assertEqual(info.code, "ok")
        self.assertEqual(info.choices, (2, 3))
        for value in (2, 3):
            with self.subTest(value=value):
                proposal = adv_edits.plan_existing_adv_edit(doc, 0, 85, value)
                self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
                self.assertEqual(proposal.argument, str(value))
        for bad in (1, 0, 4, "2", 2.0, True, None):
            with self.subTest(value=bad):
                self.assertEqual(
                    adv_edits.plan_existing_adv_edit(doc, 0, 85, bad).code, "value")

    def test_malformed_unknown_and_missing_sources_stay_view_only(self) -> None:
        from core import adv_edits

        cases = (
            [self._size("abc"), self._print("A", "one")],
            [self._size("50", "extra"), self._print("A", "one")],
            [self._size(), self._print("A", "one")],
            [self._size("0"), self._print("A", "one")],
            [self._size("+38"), self._print("A", "one")],
            [self._size(" 38"), self._print("A", "one")],
            [self._size("５"), self._print("A", "one")],
            [self._size("99999999999"), self._print("A", "one")],
        )
        for records in cases:
            with self.subTest(args=records[0].args):
                doc = StoryDocument(list(records))
                info = adv_edits.assess_existing_adv_edit(doc, 0, 36)
                self.assertEqual(info.code, "invalid")
                self.assertIsNone(info.target)
        # Default (no setter) and mixed sources are not editable.
        doc = StoryDocument([self._print("A", "one")])
        self.assertEqual(
            adv_edits.assess_existing_adv_edit(doc, 0, 36).code, "source")
        mixed = StoryDocument([
            self._print("A", "one "), self._window("2"), self._print("A", "two"),
        ])
        self.assertEqual(len(mixed.boxes), 1)
        self.assertEqual(len(mixed.boxes[0].segs), 2)
        for command in (36, 85):
            with self.subTest(command=command):
                self.assertEqual(
                    adv_edits.assess_existing_adv_edit(mixed, 0, command).code,
                    "source")
        # Unsupported command ids and bad indices/modes fail closed.
        doc = StoryDocument([self._size("50"), self._print("A", "one")])
        for command in (41, 113, -1, "36", True):
            with self.subTest(command=command):
                self.assertEqual(
                    adv_edits.assess_existing_adv_edit(doc, 0, command).code,
                    "mode")
        for kwargs in ({"clean": False}, {"trusted": False}):
            with self.subTest(**kwargs):
                self.assertIn(
                    adv_edits.assess_existing_adv_edit(doc, 0, 36, **kwargs).code,
                    ("mode", "trust"))
        self.assertEqual(
            adv_edits.assess_existing_adv_edit(doc, 5, 36).code, "mode")
        # Locks anywhere inside the consumer range block the edit.
        self.assertEqual(
            adv_edits.assess_existing_adv_edit(doc, 0, 36, locked={0}).code,
            "lock")

    def test_branch_barriers_before_within_and_after_last_print(self) -> None:
        from core import adv_edits

        for branch in (7, 8, 11):
            with self.subTest(branch=branch, where="before-setter"):
                doc = StoryDocument([self._cmd(branch), self._size("50"), self._print("A", "one")])
                self.assertEqual(
                    adv_edits.assess_existing_adv_edit(doc, 0, 36).code,
                    "branch")
            with self.subTest(branch=branch, where="before-first-print"):
                doc = StoryDocument([self._size("50"), self._cmd(branch), self._print("A", "one")])
                self.assertEqual(
                    adv_edits.assess_existing_adv_edit(doc, 0, 36).code,
                    "branch")
            with self.subTest(branch=branch, where="after-last-print-eof"):
                doc = StoryDocument([
                    self._size("50"), self._print("A", "one"), self._cmd(branch),
                ])
                self.assertEqual(
                    adv_edits.assess_existing_adv_edit(doc, 0, 36).code,
                    "branch")
            with self.subTest(branch=branch, where="between-prints"):
                doc = StoryDocument([
                    self._size("50"), self._print("A", "one"), self._cmd(branch),
                    self._print("B", "two"),
                ])
                self.assertEqual(
                    adv_edits.assess_existing_adv_edit(doc, 0, 36).code,
                    "branch")
            with self.subTest(branch=branch, where="after-overwrite"):
                # A control after a proven same-ID overwrite does not taint the closed range.
                doc = StoryDocument([
                    self._size("50"), self._print("A", "one"), self._size("23"),
                    self._cmd(branch), self._print("B", "two"),
                ])
                info = adv_edits.assess_existing_adv_edit(doc, 0, 36)
                self.assertEqual(info.code, "ok")
                self.assertIsNotNone(info.target)
                self.assertEqual(info.target.boundary[2], ("23",))
        # A malformed or ambiguous overwrite is an uncertain boundary, not a reset.
        doc = StoryDocument([
            self._size("50"), self._print("A", "one"), self._size("abc"),
            self._print("B", "two"),
        ])
        self.assertEqual(
            adv_edits.assess_existing_adv_edit(doc, 0, 36).code, "boundary")
        # Visibility and other fields never bound or taint the chosen command.
        doc = StoryDocument([
            self._window("2"), self._cmd(41, "false"), self._size("38"),
            self._print("A", "one"), self._print("B", "two"),
        ])
        info = adv_edits.assess_existing_adv_edit(doc, 1, 36)
        self.assertEqual(info.code, "ok")
        self.assertIsNone(info.target.boundary)

    def test_coverage_gaps_repeats_eof_and_removed_setters(self) -> None:
        from core import adv_edits

        # Repeated equal-value setter is still a hard boundary.
        doc = StoryDocument([
            self._size("50"), self._print("A", "one"), self._size("50"),
            self._print("B", "two"),
        ])
        info = adv_edits.assess_existing_adv_edit(doc, 0, 36)
        self.assertEqual(info.code, "ok")
        self.assertEqual(info.target.boundary[2], ("50",))
        self.assertEqual((info.target.first, info.target.last), (0, 0))
        # Removed setters are inactive; the live one owns the range.
        doc = StoryDocument([
            self._size("99"), self._size("38"), self._print("A", "one"),
        ])
        doc.removed_records.add(doc.records[0].uid)
        doc._rebuild_boxes()
        info = adv_edits.assess_existing_adv_edit(doc, 0, 36)
        self.assertEqual(info.code, "ok")
        self.assertEqual(info.target.value, 38)
        # Legacy tag(35) narration inside the range is view-only.
        doc = StoryDocument([
            self._size("50"), Record(cmd_id=35, cmd_name="tag", args=["Narr"]),
            self._print("A", "one"),
        ])
        self.assertEqual(
            adv_edits.assess_existing_adv_edit(doc, 0, 36).code, "role")
        # Locked earlier consumer blocks with box number and count.
        doc = StoryDocument([
            self._size("50"), self._print("A", "one"), self._print("B", "two"),
            self._size("23"), self._print("C", "three"),
        ])
        info = adv_edits.assess_existing_adv_edit(doc, 1, 36, locked={0})
        self.assertEqual(info.code, "lock")
        self.assertIn("#1", info.reason)
        self.assertIn("1 locked", info.reason)
        # Continuation ownership flags fail closed before simulation.
        doc = StoryDocument([self._size("50"), self._print("A", "one")])
        doc.records[1]._pa04_continuation = True
        self.assertEqual(
            adv_edits.assess_existing_adv_edit(doc, 0, 36).code,
            "continuation")

    def test_stale_replan_and_command_only_classification(self) -> None:
        from core import adv_edits

        doc = StoryDocument([
            self._size("50"), self._print("A", "one"), self._print("B", "two"),
            self._size("23"), self._print("C", "three"),
        ])
        first = adv_edits.plan_existing_adv_edit(doc, 1, 36, 23)
        self.assertIsInstance(first, adv_edits.AdvEditProposal)
        # Replanning always re-assesses the live document: once the source
        # turns invalid the same request yields no proposal.
        doc.records[0].args[0] = "abc"
        second = adv_edits.plan_existing_adv_edit(doc, 1, 36, 23)
        self.assertNotIsInstance(second, adv_edits.AdvEditProposal)
        doc.records[0].args[0] = "50"
        # A structural change (branch barrier inside the open range) also
        # invalidates replans.
        doc.records.insert(3, self._cmd(7))
        doc._rebuild_boxes()
        third = adv_edits.plan_existing_adv_edit(doc, 1, 36, 23)
        self.assertNotIsInstance(third, adv_edits.AdvEditProposal)
        # command_only: exactly one native argument token may differ.
        before = adv_edits.snapshot(doc)
        doc.records[0].args[0] = "38"
        self.assertTrue(adv_edits.command_only(before, adv_edits.snapshot(doc)))
        doc.records[1].args[1] = "text"
        self.assertFalse(adv_edits.command_only(before, adv_edits.snapshot(doc)))
        doc.records[1].args[1] = "one"
        doc.records[0].cmd_name = "bogus"
        self.assertFalse(adv_edits.command_only(before, adv_edits.snapshot(doc)))
        # saved_sources tracks only live 36/85 setters by UID.
        sources = dict(adv_edits.saved_sources(doc))
        self.assertEqual(set(sources), {r.uid for r in doc.records if r.cmd_id in (36, 85)})

    def test_binary_and_v2_roundtrip_keep_command_only_classification(self) -> None:
        from core import adv_edits

        doc = StoryDocument([
            self._size("50"), self._print("A", "one"), self._size("23"),
            self._print("B", "two"),
        ])
        baseline = adv_edits.snapshot(doc)
        edited = StoryDocument.from_v2_text(doc.to_v2_text())
        edited.records[0].args[0] = "38"
        self.assertTrue(adv_edits.command_only(baseline, adv_edits.snapshot(edited)))
        # Binary repacking canonicalizes command names on both sides; compare
        # like-for-like canonical snapshots rather than pre/post rename drift.
        canon_base = StoryDocument.from_binary(doc.to_binary())
        canon_edit = StoryDocument.from_binary(edited.to_binary())
        self.assertTrue(
            adv_edits.command_only(
                adv_edits.snapshot(canon_base), adv_edits.snapshot(canon_edit)))
        untouched = StoryDocument.from_v2_text(doc.to_v2_text())
        self.assertFalse(adv_edits.command_only(baseline, adv_edits.snapshot(untouched)))

    def test_replay_matches_requires_lifetime_structure_and_ownership(self) -> None:
        from core import adv_edits
        from core.undo_journal import DocumentRecordsDelta

        doc = StoryDocument([
            self._size("50"), self._print("A", "one"), self._print("B", "two"),
        ])
        lifetime = object()
        doc._adv_lifetime = lifetime
        proposal = adv_edits.plan_existing_adv_edit(doc, 0, 36, 100)
        self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
        self.assertEqual(proposal.argument, "100")
        target = proposal.target
        old_records = [
            type(r)(cmd_id=r.cmd_id, cmd_name=r.cmd_name, args=list(r.args),
                    category=r.category, uid=r.uid)
            for r in doc.records
        ]
        doc.records[target.row].args[0] = proposal.argument
        new_records = [
            type(r)(cmd_id=r.cmd_id, cmd_name=r.cmd_name, args=list(r.args),
                    category=r.category, uid=r.uid)
            for r in doc.records
        ]
        delta = DocumentRecordsDelta(
            "story.v2.txt", old_records, new_records,
            set(doc.removed_records), set(doc.removed_records),
            target.active, target.active,
            native_adv=(lifetime, target, proposal.argument))
        self.assertTrue(adv_edits.replay_matches(doc, delta, reverse=True))
        self.assertTrue(adv_edits.replay_matches(doc, delta, reverse=False))
        doc.records[target.row].args[0] = "50"
        self.assertTrue(adv_edits.replay_matches(doc, delta, reverse=True))
        # Foreign lifetime, forged tokens and structural drift all fail closed.
        doc.records[target.row].args[0] = "38"
        doc._adv_lifetime = object()
        self.assertFalse(adv_edits.replay_matches(doc, delta, reverse=True))
        doc._adv_lifetime = lifetime
        for bad_argument in ("050", "100 ", "099", "150", "999", "", "３８", "2147483648", "50"):
            with self.subTest(argument=bad_argument):
                forged = DocumentRecordsDelta(
                    delta.file_path, delta.old_records, delta.new_records,
                    delta.old_removed_records, delta.new_removed_records,
                    delta.old_box_idx, delta.new_box_idx,
                    native_adv=(lifetime, target, bad_argument))
                self.assertFalse(adv_edits.replay_matches(doc, forged, reverse=True))
        extra = DocumentRecordsDelta(
            delta.file_path,
            [type(r)(cmd_id=r.cmd_id, cmd_name=r.cmd_name, args=list(r.args),
                     category=r.category, uid=r.uid) for r in delta.old_records],
            [type(r)(cmd_id=r.cmd_id, cmd_name=r.cmd_name, args=list(r.args),
                     category=r.category, uid=r.uid) for r in delta.new_records],
            delta.old_removed_records, delta.new_removed_records,
            delta.old_box_idx, delta.new_box_idx,
            native_adv=(lifetime, target, proposal.argument))
        extra.new_records[1].args[1] = "tampered"
        self.assertFalse(adv_edits.replay_matches(doc, extra, reverse=True))


class TestV155LocalAdvOverrides(unittest.TestCase):
    def _cmd(self, cmd_id, *args, name=None, category="Other"):
        return Record(cmd_id=cmd_id, cmd_name=name or f"cmd_{cmd_id}",
                      args=list(args), category=category)

    def _size(self, value, name="situation"):
        return self._cmd(36, value, name=name)

    def _win(self, value, name="cmd_85"):
        return self._cmd(85, value, name=name)

    def _vo(self, cue="vo_001"):
        return self._cmd(103, cue, name="voice", category="Audio")

    def _print(self, speaker, text):
        return Record(cmd_id=6, cmd_name="print", args=[speaker, text], category="Text")

    def _apply_local(self, doc, index, command, value):
        from core import adv_edits
        proposal = adv_edits.plan_local_adv_override(doc, index, command, value)
        self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
        specs, updated = adv_edits.prepare_local_override(doc, proposal)
        trial = StoryDocument(updated)
        trial.removed_records = set(doc.removed_records)
        trial._rebuild_boxes()
        return proposal, specs, trial

    def test_both_commands_default_restore_and_raw_tokens(self) -> None:
        from core import adv_edits
        from core.adv_commands import resolve_document_adv_state

        # Default 23/1 -> local override inserts lead + restore ("23" / "1")
        doc = StoryDocument([
            self._print("A", "one"),
            self._print("B", "two"),
        ])
        for cmd, new_val, default_val in ((36, 38, 23), (85, 2, 1)):
            with self.subTest(command=cmd):
                info = adv_edits.assess_adv_scopes(doc, 0, cmd)
                self.assertEqual(info.code, "ok")
                self.assertEqual(info.reach, ())
                self.assertIsInstance(info.target, adv_edits.LocalAdvTarget)
                self.assertEqual(info.target.value, default_val)
                self.assertEqual(info.target.restore_argument, str(default_val))
                self.assertEqual(info.target.omission, "")
                proposal, specs, trial = self._apply_local(doc, 0, cmd, new_val)
                self.assertEqual(len(specs), 2)
                self.assertEqual(specs[0][5], str(new_val))
                self.assertEqual(specs[1][5], str(default_val))
                states = resolve_document_adv_state(trial)
                self.assertEqual(states[0].segments[0].get(cmd).value, new_val)
                self.assertEqual(states[1].segments[0].get(cmd).value, default_val)
                self.assertEqual(adv_edits._shape(doc), adv_edits._shape(trial))
                # Binary & v2 round-trip preserve effective values and structural shape
                bin_doc = StoryDocument.from_binary(trial.to_binary())
                v2_doc = StoryDocument.from_v2_text(trial.to_v2_text())
                strip_uids = lambda s: tuple((b[1], b[2], b[3], tuple(seg[1] for seg in b[5])) for b in s)
                for rt in (bin_doc, v2_doc):
                    self.assertEqual(strip_uids(adv_edits._shape(rt)), strip_uids(adv_edits._shape(trial)))
                    rt_states = resolve_document_adv_state(rt)
                    self.assertEqual(rt_states[0].segments[0].get(cmd).value, new_val)
                    self.assertEqual(rt_states[1].segments[0].get(cmd).value, default_val)

        # Shared source with non-canonical raw token ("050", "101") restores exact token
        for cmd, raw_tok, new_val in ((36, "050", 38), (36, "101", 38), (85, "02", 3)):
            with self.subTest(raw_token=raw_tok):
                shared_doc = StoryDocument([
                    self._cmd(cmd, raw_tok),
                    self._print("A", "one"),
                    self._print("B", "two"),
                ])
                info = adv_edits.assess_adv_scopes(shared_doc, 0, cmd)
                self.assertEqual(info.code, "ok")
                self.assertEqual(info.reach, (0, 1))
                self.assertEqual(info.local.target.restore_argument, raw_tok)
                _, specs, trial = self._apply_local(shared_doc, 0, cmd, new_val)
                self.assertEqual(specs[1][5], raw_tok)
                self.assertEqual(resolve_document_adv_state(trial)[1].segments[0].get(cmd).args, (raw_tok,))

        # "0" / "abc" for 36 is invalid and refused
        for bad_tok in ("0", "abc"):
            bad_doc = StoryDocument([self._size(bad_tok), self._print("A", "one"), self._print("B", "two")])
            self.assertEqual(adv_edits.assess_local_adv_override(bad_doc, 0, 36).code, "invalid")

    def test_portable_jp_layouts_vo_multiple_prints_visibility_and_taps(self) -> None:
        from core import adv_edits
        from core.adv_commands import resolve_document_adv_state

        # 1. 7023000-style: #2 Default, 41(true) before VO, multiple PRINTs, tap 10, next VO;
        #    #3 edit refuses branch 11 before #4.
        doc_7023 = StoryDocument([
            self._print("A", "box1"),
            self._cmd(41, "true", name="visible"),
            self._vo("vo_2"),
            self._print("B", "box2_a"),
            self._print("B", "box2_b"),
            self._cmd(10, name="touch"),
            self._vo("vo_3"),
            self._print("C", "box3"),
            self._cmd(11, name="branch"),
            self._print("D", "box4"),
        ])
        info = adv_edits.assess_local_adv_override(doc_7023, 1, 36)
        self.assertEqual(info.code, "ok")
        self.assertEqual(info.target.insert_before_idx, 1)  # at 41(true)
        self.assertEqual(info.target.restore_before_idx, 6)  # after tap 10, before vo_3
        _, _, trial = self._apply_local(doc_7023, 1, 36, 38)
        st = resolve_document_adv_state(trial)
        self.assertEqual([s.get(36).value for s in st[1].segments], [38, 38])
        self.assertEqual(st[2].segments[0].get(36).value, 23)
        # Box #3 (index 2) refuses because branch 11 precedes #4
        self.assertEqual(adv_edits.assess_local_adv_override(doc_7023, 2, 36).code, "branch")

        # 2. 9000003-style: #1 has dedicated 85(3)/36(50) before 41(true)+VO -> dedicated routing;
        #    #2 starts shared range with tap 10 in gap -> #3 resolves to 23/Normal.
        doc_9000 = StoryDocument([
            self._win("3"),
            self._size("50"),
            self._cmd(41, "true"),
            self._vo("vo_1"),
            self._print("A", "box1"),
            self._size("23"),
            self._win("1"),
            self._print("B", "box2"),
            self._cmd(10),
            self._print("C", "box3"),
        ])
        ded_36 = adv_edits.assess_adv_scopes(doc_9000, 0, 36)
        ded_85 = adv_edits.assess_adv_scopes(doc_9000, 0, 85)
        self.assertEqual(ded_36.reach, ())
        self.assertIsInstance(ded_36.target, adv_edits.AdvEditTarget)
        self.assertIsInstance(ded_85.target, adv_edits.AdvEditTarget)
        for cmd, val in ((36, 38), (85, 2)):
            _, _, t = self._apply_local(doc_9000, 1, cmd, val)
            self.assertEqual(resolve_document_adv_state(t)[1].segments[0].get(cmd).value, val)
            self.assertEqual(resolve_document_adv_state(t)[2].segments[0].get(cmd).value, 23 if cmd == 36 else 1)

        # 3. 4015001-style #1: #1 Default, native 85(3)/36(28) precede #2 -> reset omission (1 insertion)
        doc_4015_1 = StoryDocument([
            self._cmd(41, "false"),
            self._print("A", "box1"),
            self._win("3"),
            self._size("28"),
            self._print("B", "box2"),
        ])
        for cmd, val, neighbor in ((36, 38, 28), (85, 2, 3)):
            info = adv_edits.assess_local_adv_override(doc_4015_1, 0, cmd)
            self.assertEqual(info.code, "ok")
            self.assertEqual(info.target.omission, "reset")
            self.assertIsNone(info.target.restore_before_idx)
            _, specs, trial = self._apply_local(doc_4015_1, 0, cmd, val)
            self.assertEqual(len(specs), 1)
            self.assertEqual(resolve_document_adv_state(trial)[1].segments[0].get(cmd).value, neighbor)

        # 4. 4015001-style #4: inherited shared setter, Step 2 returns branch, local succeeds independently
        doc_4015_4 = StoryDocument([
            self._size("40"),
            self._win("2"),
            self._print("A", "box1"),
            self._cmd(41, "true"),
            self._print("B", "box2"),
            self._cmd(10),
            self._cmd(41, "true"),
            self._print("C", "box3"),
            self._cmd(11),
            self._print("D", "box4"),
        ])
        scopes = adv_edits.assess_adv_scopes(doc_4015_4, 1, 36)
        self.assertEqual(scopes.local.code, "ok")
        self.assertEqual(scopes.shared.code, "branch")
        self.assertEqual(scopes.code, "ok")
        _, _, trial = self._apply_local(doc_4015_4, 1, 36, 38)
        self.assertEqual(resolve_document_adv_state(trial)[2].segments[0].get(36).value, 40)

    def test_eof_reset_shadowing_removed_and_rejection_cases(self) -> None:
        from core import adv_edits

        # Clean EOF omits restore
        eof_doc = StoryDocument([self._print("A", "one"), self._print("B", "two")])
        info_eof = adv_edits.assess_local_adv_override(eof_doc, 1, 36)
        self.assertEqual(info_eof.code, "ok")
        self.assertEqual(info_eof.target.omission, "eof")
        _, specs, _ = self._apply_local(eof_doc, 1, 36, 38)
        self.assertEqual(len(specs), 1)

        # Branch at EOF after last box refuses
        branch_eof = StoryDocument([self._print("A", "one"), self._cmd(11)])
        self.assertEqual(adv_edits.assess_local_adv_override(branch_eof, 0, 36).code, "branch")

        # Branch after valid reset in gap still refuses
        branch_after_reset = StoryDocument([
            self._print("A", "one"), self._size("23"), self._cmd(7), self._print("B", "two"),
        ])
        self.assertEqual(adv_edits.assess_local_adv_override(branch_after_reset, 0, 36).code, "branch")

        # Invalid next setter in gap refuses as boundary
        bad_boundary = StoryDocument([
            self._print("A", "one"), self._size("abc"), self._print("B", "two"),
        ])
        self.assertEqual(adv_edits.assess_local_adv_override(bad_boundary, 0, 36).code, "boundary")

        # Shadowing between chosen 41(true) and PRINT refuses
        shadow_doc = StoryDocument([
            self._cmd(41, "true"),
            self._size("50"),
            self._print("A", "one"),
            self._print("B", "two"),
        ])
        # Box 0 has dedicated setter 50 -> dedicated; make box 0 shared by adding box 1 without reset,
        # actually 50 is shared across A and B, and 50 sits between 41(true) and A -> lead at 41(true) is shadowed by 50!
        self.assertEqual(adv_edits.assess_local_adv_override(shadow_doc, 0, 36).code, "unsafe")

        # Removed rows are preserved and ignored in gap scan
        rem_doc = StoryDocument([
            self._print("A", "one"),
            self._cmd(11),  # removed branch
            self._print("B", "two"),
        ])
        rem_doc.removed_records.add(rem_doc.records[1].uid)
        rem_doc._rebuild_boxes()
        rem_info = adv_edits.assess_local_adv_override(rem_doc, 0, 36)
        self.assertEqual(rem_info.code, "ok")
        _, _, rem_trial = self._apply_local(rem_doc, 0, 36, 38)
        self.assertEqual(rem_trial.removed_records, rem_doc.removed_records)

        # Locks, no-op, domain limits, duplicate UID, malformed record/span
        self.assertEqual(adv_edits.assess_local_adv_override(eof_doc, 0, 36, locked={0}).code, "lock")
        self.assertNotIsInstance(adv_edits.plan_local_adv_override(eof_doc, 0, 36, 23), adv_edits.AdvEditProposal)
        for bad in (3, 101, "38", True):
            self.assertNotIsInstance(adv_edits.plan_local_adv_override(eof_doc, 0, 36, bad), adv_edits.AdvEditProposal)
        for bad_w in (0, 4, "2"):
            self.assertNotIsInstance(adv_edits.plan_local_adv_override(eof_doc, 0, 85, bad_w), adv_edits.AdvEditProposal)

        dup_doc = StoryDocument([self._print("A", "one"), self._print("B", "two")])
        dup_doc.records[1].uid = dup_doc.records[0].uid
        self.assertEqual(adv_edits.assess_local_adv_override(dup_doc, 0, 36).code, "unsafe")

    def test_command_only_generalized_classifier(self) -> None:
        from core import adv_edits

        doc = StoryDocument([
            self._size("50", name="situation"),
            self._print("A", "one"),
            self._print("B", "two"),
        ])
        base = adv_edits.snapshot(doc)

        # Insertion of valid 36/85 (including alias name)
        with_insert = StoryDocument([
            self._size("50", name="situation"),
            self._print("A", "one"),
            self._size("38", name="cmd_36"),
            self._print("B", "two"),
        ])
        self.assertTrue(adv_edits.command_only(base, adv_edits.snapshot(with_insert)))
        # Removal back to base
        self.assertTrue(adv_edits.command_only(adv_edits.snapshot(with_insert), base))
        # UID-only churn -> False
        re_uid = StoryDocument.from_v2_text(doc.to_v2_text())
        for i, r in enumerate(re_uid.records):
            r.uid = 9000 + i
        self.assertFalse(adv_edits.command_only(base, adv_edits.snapshot(re_uid)))
        # Malformed setter change -> False
        bad = StoryDocument([
            self._size("abc", name="situation"),
            self._print("A", "one"),
            self._print("B", "two"),
        ])
        self.assertFalse(adv_edits.command_only(base, adv_edits.snapshot(bad)))
        # Mixed text + command -> False
        mixed = StoryDocument([
            self._size("38", name="situation"),
            self._print("A", "one!"),
            self._print("B", "two"),
        ])
        self.assertFalse(adv_edits.command_only(base, adv_edits.snapshot(mixed)))


class WaveOneVoiceAndUndo(unittest.TestCase):
    def test_preceding_and_mid_box_voice_order_and_flags(self):
        from core.story_ast import Record, StoryDocument

        doc = StoryDocument([
            Record(9, "voice", ["a", "1"], "Sound"),
            Record(12, "touch", ["vo_b", "2"]),
            Record(6, "print", ["A", "one"]),
            Record(9, "voice", ["c", "3"], "Sound"),
            Record(12, "touch", ["vo_d", "4"]),
            Record(6, "print", ["A", "two"]),
            Record(6, "print", ["B", "next"]),
        ])
        before = doc.to_binary()
        original = doc.records[0]
        snapshot = doc.boxes[0].snapshot()
        self.assertEqual([v[0] for v in snapshot.voices], [0, 1, 1])
        doc.replace_box(0, snapshot)
        self.assertEqual(doc.to_binary(), before)
        self.assertIs(doc.records[0], original)
        self.assertEqual(doc.records[3].category, "Sound")
        self.assertIsNone(doc.boxes[1].voice_record)

    def test_last_edit_can_discard_segment_payload(self):
        from core.undo_journal import BoxEditDelta, MasterUndoJournal

        journal = MasterUndoJournal()
        journal.set_active_file("x")
        journal.record(BoxEditDelta(0, "A", "A", "one", "two", file_path="x",
                                    old_seg_texts=["one"], new_seg_texts=["two"]))
        journal.record(BoxEditDelta(0, "A", "A", "two", "three", file_path="x"))
        self.assertEqual(journal.pop_undo().deltas[0].old_seg_texts, ["one"])
        final = journal.pop_redo().deltas[0]
        self.assertEqual(final.new_text, "three")
        self.assertIsNone(final.new_seg_texts)


if __name__ == "__main__":
    unittest.main()
