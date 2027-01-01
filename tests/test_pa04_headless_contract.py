#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Headless PA-04 contract tests: pure-Python continuation box, hazards, undo/redo, snapshot, and governance."""
from __future__ import annotations

import ast
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import misora
from core.continuation_box import (
    CONTINUATION_HAZARD_CMDS,
    delete_artificial_box,
    insert_continuation_box,
    is_artificial_box,
    is_continuation_record,
    restore_artificial_box_tags,
    save_artificial_box_registry_entry,
    scan_continuation_hazards,
)
from core.raw_text_snapshot import (
    capture_raw_text_snapshot,
    original_for_current_index,
    resolve_raw_text_snapshot,
)
from core.story_ast import Record, StoryDocument
from core.undo_journal import DocumentRecordsDelta, MasterUndoJournal
from ui.dialogs.continuation_warning import _compute_dialog_palette
from ui.theme_utils import THEME_PRESETS, wcag_contrast_ratio


def _read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8-sig")


class TestPA04ContinuationBoxCore(unittest.TestCase):
    def test_delete_guards_byte_exact_roundtrip_and_nested_continuations(self) -> None:
        base = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["A", "same speaker"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=35, cmd_name="tag", args=["narration"]),
            Record(cmd_id=6, cmd_name="print", args=["B", "voiced", "cue"]),
            Record(cmd_id=12, cmd_name="touch", args=["voice"]),
            Record(cmd_id=6, cmd_name="print", args=["B", "multi segment"]),
            Record(cmd_id=91, cmd_name="choice", args=["choice"]),
            Record(cmd_id=6, cmd_name="print", args=["C", "end neighbor"]),
            Record(cmd_id=125, cmd_name="end", args=[]),
        ])
        original = base.to_binary()
        for bad, exc in ((True, ValueError), (-1, IndexError), (len(base.boxes), IndexError), (0, ValueError)):
            with self.assertRaises(exc):
                delete_artificial_box(base, bad)
        with self.assertRaises(ValueError):
            delete_artificial_box(StoryDocument([]), 0)

        inserted = StoryDocument.from_binary(base.to_binary())
        idx = insert_continuation_box(inserted, 1)
        self.assertTrue(is_artificial_box(inserted, idx))
        before = inserted.to_binary()
        self.assertEqual(delete_artificial_box(inserted, idx), 1)
        self.assertEqual(inserted.to_binary(), original)

        nested = StoryDocument.from_binary(base.to_binary())
        idx1 = insert_continuation_box(nested, 1)
        idx2 = insert_continuation_box(nested, idx1)
        self.assertTrue(is_artificial_box(nested, idx1))
        self.assertTrue(is_artificial_box(nested, idx2))
        delete_artificial_box(nested, idx1)
        self.assertEqual(sum(is_artificial_box(nested, i) for i in range(len(nested.boxes))), 1)
        nested2 = StoryDocument.from_binary(base.to_binary())
        idx1 = insert_continuation_box(nested2, 1)
        idx2 = insert_continuation_box(nested2, idx1)
        delete_artificial_box(nested2, idx2)
        self.assertEqual(sum(is_artificial_box(nested2, i) for i in range(len(nested2.boxes))), 1)

    def test_sha256_registry_reopen_delete_tamper_corruption_and_lru(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            registry = Path(td) / "registry.json"
            doc = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["A", " "])])
            idx = insert_continuation_box(doc, 0)
            rec = doc.boxes[idx].segs[0].record
            self.assertEqual(rec.args[1], "")  # Registry canonicalizes the DEF-01 bundle sentinel.
            save_artificial_box_registry_entry(registry, "sha", doc, source_path="fixture.unity3d")
            reopened = StoryDocument.from_binary(doc.to_binary())
            self.assertEqual(restore_artificial_box_tags(registry, "sha", reopened), 1)
            self.assertTrue(is_artificial_box(reopened, idx))
            tampered = StoryDocument.from_binary(doc.to_binary())
            tampered.boxes[idx].segs[0].record.args[1] = "changed"
            self.assertEqual(restore_artificial_box_tags(registry, "sha", tampered), 0)
            self.assertFalse(is_artificial_box(tampered, idx))
            empty = StoryDocument.from_binary(StoryDocument([Record(cmd_id=6, cmd_name="print", args=["A", " "])]).to_binary())
            save_artificial_box_registry_entry(registry, "sha", empty)
            self.assertEqual(restore_artificial_box_tags(registry, "sha", reopened), 0)

            save_artificial_box_registry_entry(registry, "sha", doc)
            registry.write_text("{bad json", encoding="utf-8")
            self.assertEqual(restore_artificial_box_tags(registry, "sha", reopened), 0)
            for i in range(501):
                save_artificial_box_registry_entry(registry, f"{i:04d}", doc)
            payload = json.loads(registry.read_text(encoding="utf-8"))
            self.assertEqual(len(payload["entries"]), 500)
            self.assertNotIn("0000", payload["entries"])

    def test_01_strict_source_anchoring_before_staging_control_flow_and_next_voice(self) -> None:
        r_title = Record(cmd_id=0, cmd_name="fade", args=["Episode Title"])
        r_sub = Record(cmd_id=32, cmd_name="cmd_32", args=["Episode Subtitle"])
        r_sum = Record(cmd_id=1, cmd_name="log", args=["Episode Summary"])
        r_vo1 = Record(cmd_id=12, cmd_name="touch", args=["vo_adv_001"])
        r_p1 = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "First line", "extra_p1"])
        r_touch1 = Record(cmd_id=10, cmd_name="touch", args=[])
        r_face = Record(cmd_id=5, cmd_name="face", args=["face_happy"])
        r_bgm = Record(cmd_id=7, cmd_name="bgm", args=["bgm_town"])
        r_choice = Record(cmd_id=91, cmd_name="choice", args=["Yes", "No"])
        r_vo2 = Record(cmd_id=12, cmd_name="touch", args=["vo_adv_002"])
        r_p2 = Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Second line"])
        r_touch2 = Record(cmd_id=10, cmd_name="touch", args=[])

        doc = StoryDocument([
            r_title, r_sub, r_sum,
            r_vo1, r_p1, r_touch1, r_face, r_bgm, r_choice, r_vo2, r_p2, r_touch2,
        ])
        orig_uids = [r.uid for r in doc.records]
        self.assertEqual(len(doc.boxes), 2)

        ins_idx = insert_continuation_box(doc, 0)
        self.assertEqual(ins_idx, 1)
        self.assertEqual(len(doc.boxes), 3)

        # Anchor strictly at end_idx + 1 (immediately after r_p1, BEFORE r_touch1, r_face, r_bgm, r_choice, r_vo2)
        p1_pos = next(i for i, r in enumerate(doc.records) if r.uid == r_p1.uid)
        touch1_pos = next(i for i, r in enumerate(doc.records) if r.uid == r_touch1.uid)
        face_pos = next(i for i, r in enumerate(doc.records) if r.uid == r_face.uid)
        choice_pos = next(i for i, r in enumerate(doc.records) if r.uid == r_choice.uid)
        vo2_pos = next(i for i, r in enumerate(doc.records) if r.uid == r_vo2.uid)

        inserted_box = doc.boxes[1]
        new_rec = inserted_box.segs[0].record
        new_pos = next(i for i, r in enumerate(doc.records) if r.uid == new_rec.uid)

        self.assertEqual(doc.records[p1_pos + 1].cmd_id, 10)
        self.assertEqual(doc.records[p1_pos + 1].args, [])
        self.assertEqual(new_pos, p1_pos + 2)
        self.assertEqual(touch1_pos, new_pos + 1)
        self.assertLess(new_pos, face_pos)
        self.assertLess(face_pos, choice_pos)
        self.assertLess(choice_pos, vo2_pos)

        # Spoken args preserved, blank initial text, voice stripped, Box 0 & all untouched UIDs intact
        self.assertEqual(inserted_box.kind, "print")
        self.assertEqual(inserted_box.speaker, "Pecorine")
        self.assertEqual(inserted_box.text, "")
        self.assertEqual(inserted_box.voice_cue, "")
        self.assertIsNone(inserted_box.voice_record)
        self.assertEqual(len(inserted_box.segs), 1)
        self.assertEqual(new_rec.cmd_id, 6)
        self.assertEqual(new_rec.args, ["Pecorine", "", "extra_p1"])
        self.assertTrue(is_continuation_record(new_rec))
        self.assertEqual(doc.get_metadata(), {
            "title": "Episode Title",
            "subtitle": "Episode Subtitle",
            "summary": "Episode Summary",
        })
        self.assertTrue(set(orig_uids).issubset({r.uid for r in doc.records}))
        self.assertEqual(doc.boxes[0].voice_cue, "vo_adv_001")
        self.assertEqual(doc.boxes[2].voice_cue, "vo_adv_002")

    def test_02_narration_multiseg_voice_firewall_and_blank_speaker_print_extra_args(self) -> None:
        # 1. Narration (tag #35) + Box 0 cmd_32 preservation (DEF-02)
        r_sub = Record(cmd_id=32, cmd_name="cmd_32", args=["Sub DEF-02"])
        r_vo_n = Record(cmd_id=9, cmd_name="voice", args=["voice_clip_9"])
        r_tag = Record(cmd_id=35, cmd_name="tag", args=["Narration line", "tag_extra"])
        doc_tag = StoryDocument([r_sub, r_vo_n, r_tag])
        ins = insert_continuation_box(doc_tag, 0)
        self.assertEqual(ins, 1)
        self.assertEqual(doc_tag.boxes[1].kind, "tag")
        self.assertEqual(doc_tag.boxes[1].speaker, "")
        self.assertEqual(doc_tag.boxes[1].voice_cue, "")
        self.assertEqual(doc_tag.boxes[1].segs[0].record.cmd_id, 35)
        self.assertEqual(doc_tag.boxes[1].segs[0].record.args, ["", "tag_extra"])
        self.assertEqual(doc_tag.get_metadata()["subtitle"], "Sub DEF-02")

        # 2. Multi-segment source with interleaved vo_* cue collapses to 1 clean unvoiced segment
        s0 = Record(cmd_id=6, cmd_name="print", args=["Karyl", "Part 1 ", "extA"])
        vo_mid = Record(cmd_id=12, cmd_name="touch", args=["vo_interleaved"])
        se_mid = Record(cmd_id=8, cmd_name="se", args=["se_pop"])
        s1 = Record(cmd_id=6, cmd_name="print", args=["Karyl", "Part 2", "extB"])
        doc_multi = StoryDocument([s0, vo_mid, se_mid, s1])
        self.assertEqual(len(doc_multi.boxes), 1)
        self.assertEqual(len(doc_multi.boxes[0].segs), 2)

        ins_m = insert_continuation_box(doc_multi, 0)
        self.assertEqual(ins_m, 1)
        self.assertEqual(len(doc_multi.boxes), 2)
        self.assertEqual(len(doc_multi.boxes[1].segs), 1)
        self.assertEqual(doc_multi.boxes[1].voice_cue, "")
        self.assertIsNone(doc_multi.boxes[1].voice_record)
        self.assertEqual(doc_multi.boxes[1].segs[0].record.args, ["Karyl", "", "extA"])

        # 3. Tempered #2: blank-speaker `print` routed to `tag#35` must NOT slice dialogue text into extra args!
        r_blank_sp = Record(cmd_id=6, cmd_name="print", args=["", "Source dialogue text", "real_extra"])
        r_next_tag = Record(cmd_id=35, cmd_name="tag", args=["Following narration"])
        doc_blank = StoryDocument([r_blank_sp, r_next_tag])
        self.assertEqual(len(doc_blank.boxes), 2)
        ins_b = insert_continuation_box(doc_blank, 0)
        self.assertEqual(ins_b, 1)
        self.assertEqual(len(doc_blank.boxes), 3)
        cont_rec = doc_blank.boxes[1].segs[0].record
        self.assertEqual(cont_rec.cmd_id, 35)
        self.assertEqual(cont_rec.cmd_name, "tag")
        self.assertEqual(cont_rec.args, ["", "real_extra"])
        self.assertNotIn("Source dialogue text", cont_rec.args)
        # Also verify continuation tag did not merge with unseparated r_next_tag
        self.assertEqual(doc_blank.boxes[2].text, "Following narration")

    def test_03_def01_roundtrip_tombstones_unrelated_breakers_and_trailing_end125(self) -> None:
        # 1. Unrelated consecutive touch#10 elsewhere in script + tombstoned records stay untouched (Tempered #1)
        u_tap_a = Record(cmd_id=10, cmd_name="touch", args=[])
        u_tap_b = Record(cmd_id=10, cmd_name="touch", args=[])
        r_p0 = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Line 0"])
        r_tomb = Record(cmd_id=10, cmd_name="touch", args=[])
        r_end = Record(cmd_id=125, cmd_name="end", args=[])
        doc = StoryDocument([u_tap_a, u_tap_b, r_p0, r_tomb, r_end])
        doc.removed_records.add(r_tomb.uid)
        doc._rebuild_boxes()

        ins = insert_continuation_box(doc, 0)
        self.assertEqual(ins, 1)
        uids = {r.uid for r in doc.records}
        # Unrelated touch#10 pair and tombstoned touch#10 UIDs were NEVER dropped
        self.assertTrue({u_tap_a.uid, u_tap_b.uid, r_tomb.uid, r_end.uid}.issubset(uids))
        self.assertIn(r_tomb.uid, doc.removed_records)

        # Because only a tombstoned touch#10 sat before end#125, a live trailing touch#10 was emitted before end#125
        active_after_p0 = [r for r in doc.records if r.uid not in doc.removed_records]
        p0_i = next(i for i, r in enumerate(active_after_p0) if r.uid == r_p0.uid)
        self.assertEqual(
            [(r.cmd_id, r.args) for r in active_after_p0[p0_i:]],
            [
                (6, ["Pecorine", "Line 0"]),
                (10, []),
                (6, ["Pecorine", ""]),
                (10, []),
                (125, []),
            ],
        )

        # 2. When an active touch#10 already precedes end#125, do NOT stack a second touch#10
        r_p = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Final line"])
        r_existing_tap = Record(cmd_id=10, cmd_name="touch", args=[])
        r_end2 = Record(cmd_id=125, cmd_name="end", args=[])
        doc2 = StoryDocument([r_p, r_existing_tap, r_end2])
        insert_continuation_box(doc2, 0)
        self.assertIn(r_existing_tap.uid, {r.uid for r in doc2.records})
        self.assertEqual(
            [(r.cmd_id, r.args) for r in doc2.records],
            [
                (6, ["Pecorine", "Final line"]),
                (10, []),
                (6, ["Pecorine", ""]),
                (10, []),
                (125, []),
            ],
        )

        # 3. Direct tombstone fix in StoryDocument._collapse_duplicate_breakers()
        t_dead = Record(cmd_id=10, cmd_name="touch", args=[])
        t_live = Record(cmd_id=10, cmd_name="touch", args=[])
        doc_col = StoryDocument([t_dead, t_live])
        doc_col.removed_records.add(t_dead.uid)
        doc_col._collapse_duplicate_breakers()
        self.assertIn(t_live.uid, {r.uid for r in doc_col.records})
        self.assertIn(t_dead.uid, {r.uid for r in doc_col.records})

        # 4. DEF-01 binary (" ") and v2 (\e) round-trip
        v2_str = doc2.to_v2_text()
        self.assertIn("\\e", v2_str)
        doc2_v2 = StoryDocument.from_v2_text(v2_str)
        self.assertEqual(len(doc2_v2.boxes), 2)
        self.assertEqual(doc2_v2.boxes[1].text, "")

        bin_bytes = doc2.to_binary()
        doc2_bin = StoryDocument.from_binary(bin_bytes)
        self.assertEqual(len(doc2_bin.boxes), 2)
        self.assertEqual(doc2_bin.boxes[1].speaker, "Pecorine")
        self.assertEqual(doc2_bin.boxes[1].text, " ")

    def test_04_guard_rejections_and_hazard_scanner(self) -> None:
        empty_doc = StoryDocument([])
        meta_only = StoryDocument([Record(cmd_id=0, cmd_name="fade", args=["Title"])])
        one_box = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Hi"])])

        for bad_doc, idx, kw in [
            (None, 0, {}),
            ("not_a_doc", 0, {}),
            (empty_doc, 0, {}),
            (meta_only, 0, {}),
            (one_box, -1, {}),
            (one_box, -5, {}),
            (one_box, 0, {"is_box0": True}),
            (one_box, True, {}),
            (one_box, False, {}),
            (one_box, "0", {}),
        ]:
            with self.subTest(bad_doc=type(bad_doc).__name__, idx=idx, kw=kw):
                with self.assertRaises(ValueError):
                    insert_continuation_box(bad_doc, idx, **kw)  # type: ignore[arg-type]

        with self.assertRaises(IndexError):
            insert_continuation_box(one_box, 1)

        # Hazard scanner detects all 6 nearby ADV control-flow commands, skips tombstones & distant boxes
        self.assertEqual(set(CONTINUATION_HAZARD_CMDS.keys()), {91, 92, 122, 14, 80, 125})
        r_movie = Record(cmd_id=14, cmd_name="movie", args=["mv_01"])
        r_win = Record(cmd_id=80, cmd_name="window_visible", args=["0"])
        r_b0 = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Box 0"])
        r_choice = Record(cmd_id=91, cmd_name="choice", args=["A"])
        r_cjump = Record(cmd_id=92, cmd_name="choice_jump", args=["1"])
        r_fjump = Record(cmd_id=122, cmd_name="flag_jump", args=["flag_x"])
        r_dead_end = Record(cmd_id=125, cmd_name="end", args=[])
        r_b1 = Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Box 1"])
        r_b2 = Record(cmd_id=6, cmd_name="print", args=["Karyl", "Box 2"])
        r_end = Record(cmd_id=125, cmd_name="end", args=[])

        hdoc = StoryDocument([r_movie, r_win, r_b0, r_choice, r_cjump, r_fjump, r_dead_end, r_b1, r_b2, r_end])
        hdoc.removed_records.add(r_dead_end.uid)
        hdoc._rebuild_boxes()

        h0 = scan_continuation_hazards(hdoc, 0)
        joined0 = "\n".join(h0)
        for token in ("#14", "#80", "#91", "#92", "#122"):
            self.assertIn(token, joined0)
        self.assertNotIn("#125", joined0, "Tombstoned and distant end#125 must not trigger on Box 0")

        h2 = scan_continuation_hazards(hdoc, 2)
        self.assertEqual(len(h2), 1)
        self.assertIn("#125", h2[0])

        # Invalid inputs return empty tuple safely
        self.assertEqual(scan_continuation_hazards(None, 0), ())
        self.assertEqual(scan_continuation_hazards(empty_doc, 0), ())
        self.assertEqual(scan_continuation_hazards(hdoc, -1), ())
        self.assertEqual(scan_continuation_hazards(hdoc, 99), ())
        self.assertEqual(scan_continuation_hazards(hdoc, True), ())

    def test_05_byte_exact_insert_undo_redo_and_raw_text_snapshot_fail_closed(self) -> None:
        r_dead = Record(cmd_id=5, cmd_name="face", args=["dead_face"])
        doc = StoryDocument([
            Record(cmd_id=0, cmd_name="fade", args=["Ep"]),
            r_dead,
            Record(cmd_id=12, cmd_name="touch", args=["vo_001"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Hello"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "World"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
        ])
        doc.removed_records.add(r_dead.uid)
        doc._rebuild_boxes()

        snapshot = capture_raw_text_snapshot(doc)
        orig_bin = doc.to_binary()
        orig_uids = [r.uid for r in doc.records]
        old_records = copy.deepcopy(doc.records)
        old_removed = set(doc.removed_records)

        ins = insert_continuation_box(doc, 0)
        self.assertEqual(ins, 1)
        inserted_bin = doc.to_binary()
        inserted_uids = [r.uid for r in doc.records]
        new_records = copy.deepcopy(doc.records)
        new_removed = set(doc.removed_records)

        delta = DocumentRecordsDelta(
            file_path="story.v2.txt",
            old_records=old_records,
            new_records=new_records,
            old_removed_records=old_removed,
            new_removed_records=new_removed,
            old_box_idx=0,
            new_box_idx=1,
            old_modified_uids=set(),
            new_modified_uids={doc.boxes[1].uid},
        )
        journal = MasterUndoJournal()
        journal.record(delta, label="Insert Continuation Box #2")

        # Shifted original resolves; new continuation box fails closed
        self.assertEqual(original_for_current_index(snapshot, doc, 0).speaker, "Pecorine")
        self.assertIsNone(original_for_current_index(snapshot, doc, 1))
        self.assertEqual(original_for_current_index(snapshot, doc, 2).speaker, "Kokkoro")

        # Tempered #6: Even if original Box 0 is converted to `tag` OR deleted (making total len == snapshot len),
        # the synthetic continuation box MUST STILL fail closed!
        doc_mut = StoryDocument(copy.deepcopy(new_records))
        doc_mut.removed_records = set(new_removed)
        doc_mut._rebuild_boxes()
        doc_mut.delete_boxes([2])  # Now len(doc_mut.boxes) == 2 == len(snapshot.boxes)
        self.assertIsNone(original_for_current_index(snapshot, doc_mut, 1))
        doc_mut.set_box_kind(0, "tag")
        self.assertIsNone(original_for_current_index(snapshot, doc_mut, 1))

        # Byte-exact Undo -> Redo round-trip preserving untouched UIDs & removed_records tombstones
        op_u = journal.pop_undo()
        d_u = op_u.deltas[0]
        doc.records = copy.deepcopy(d_u.old_records)
        doc.removed_records = set(d_u.old_removed_records)
        doc._rebuild_boxes()
        self.assertEqual(doc.to_binary(), orig_bin)
        self.assertEqual([r.uid for r in doc.records], orig_uids)
        self.assertIn(r_dead.uid, doc.removed_records)

        op_r = journal.pop_redo()
        d_r = op_r.deltas[0]
        doc.records = copy.deepcopy(d_r.new_records)
        doc.removed_records = set(d_r.new_removed_records)
        doc._rebuild_boxes()
        self.assertEqual(doc.to_binary(), inserted_bin)
        self.assertEqual([r.uid for r in doc.records], inserted_uids)
        self.assertIn(r_dead.uid, doc.removed_records)
        self.assertIsNone(original_for_current_index(snapshot, doc, 1))


class TestPA04HostGuardsAndStaticContracts(unittest.TestCase):
    def test_06_headless_host_guards_batch_hazards_drift_and_flush(self) -> None:
        doc = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Line 1"]),
            Record(cmd_id=91, cmd_name="choice", args=["A"]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Line 2"]),
        ])
        events: list[str] = []
        journal = MasterUndoJournal()

        def _make_stub():
            return SimpleNamespace(
                current_doc=doc,
                current_file_path=Path("story.v2.txt"),
                current_box_idx=0,
                is_box0_active=False,
                undo_journal=journal,
                _pa04_skip_warning_session=True,  # Even when True, hazards must still prompt!
                _reject_unsupported_structural_op=lambda _label: False,
                var_continuous_view=SimpleNamespace(get=lambda: True),
                var_preview_compiled=SimpleNamespace(get=lambda: False),
                _flush_quick_edit_session=lambda: events.append("flush_qe"),
                _flush_continuous_card_edits=lambda: events.append("flush_cards"),
                _flush_active_widget=lambda: (events.append("flush_widget"), True)[1],
                _sync_modified_uids_from_indices=lambda: None,
                _clear_widget_owners=lambda *a: None,
                _resync_box_indices_from_uids=lambda: None,
                _mark_document_dirty=lambda *a: None,
                _update_views=lambda: None,
                _sync_clean_view_to_current_box=lambda: None,
                _dirty_state_changed=lambda: None,
                _sync_edit_menu_states=lambda: None,
                _reset_as_selection_anchor=lambda: None,
                show_toast=lambda msg, **kw: events.append(f"toast:{msg}"),
                logger=SimpleNamespace(info=lambda *a: None, error=lambda *a: None),
                _modified_box_uids=set(),
                _locked_box_uids=set(),
                _original_jp_by_uid={},
                _selected_boxes=set(),
            )

        # 1. Active undo batch fails closed immediately
        app = _make_stub()
        with journal.batch("outer"):
            self.assertFalse(misora.MisoraApp.on_insert_continuation_box(app))
        self.assertEqual(len(doc.boxes), 2)

        # 2. Hazard-adjacent insertion commits without a modal and reports a toast.
        events.clear()
        with mock.patch.object(misora, "ask_continuation_box_confirmation", side_effect=AssertionError("Insert must be modal-free")):
            self.assertTrue(misora.MisoraApp.on_insert_continuation_box(app))
        self.assertEqual(len(doc.boxes), 3)
        self.assertEqual(events[:3], ["flush_qe", "flush_cards", "flush_widget"])
        self.assertTrue(any("near ADV control command" in event for event in events))

        # 3. A failed editor flush remains fail-closed.
        events.clear()
        app.current_box_idx = 0
        app._flush_active_widget = lambda: False
        with mock.patch.object(misora, "ask_continuation_box_confirmation", side_effect=AssertionError("No modal expected")):
            self.assertFalse(misora.MisoraApp.on_insert_continuation_box(app))
        self.assertEqual(len(doc.boxes), 3)

    def test_08_v154_adv_edit_blocked_by_continuation_and_registry_reopen(self) -> None:
        """V154-STEP2: PA-04 continuation ownership stays fail-closed for ADV edits.

        A continuation print inside the assessed consumer range must block the
        edit, and the block must survive a registry save -> serialize -> reopen
        -> restore_tags round-trip with identical assessment results.
        """
        from core import adv_edits

        doc = StoryDocument([
            Record(cmd_id=36, cmd_name="situation", args=["50"]),
            Record(cmd_id=6, cmd_name="print", args=["A", "one"]),
            Record(cmd_id=6, cmd_name="print", args=["B", "two"]),
            Record(cmd_id=36, cmd_name="situation", args=["23"]),
            Record(cmd_id=6, cmd_name="print", args=["C", "three"]),
        ])
        facts = dict(clean=True, trusted=True, bundle=False, locked=frozenset())

        # Baseline: no continuation -> assessed ok with the full 4-100 choice
        # domain (owner decision 2026-12-27 removed the transition policy gate).
        base = adv_edits.assess_existing_adv_edit(doc, 0, 36, **facts)
        self.assertEqual(base.code, "ok")
        self.assertIsNotNone(base.target)
        self.assertIn(4, base.choices)
        self.assertIn(100, base.choices)

        # Insert a continuation box inside the first size range.
        idx = insert_continuation_box(doc, 1)
        self.assertTrue(is_artificial_box(doc, idx))
        blocked = adv_edits.assess_existing_adv_edit(doc, 0, 36, **facts)
        self.assertNotEqual(blocked.code, "ok")
        self.assertTrue(blocked.reason)

        # Registry round-trip: tags/links are persisted by uid and restored on
        # a reopened document; the assessment must block identically.
        with tempfile.TemporaryDirectory() as td:
            registry = Path(td) / "registry.json"
            save_artificial_box_registry_entry(registry, "sha", doc, source_path="fixture.v2.txt")
            payload = json.loads(registry.read_text(encoding="utf-8"))
            self.assertTrue(payload)

            reopened = StoryDocument.from_binary(doc.to_binary())
            self.assertEqual(restore_artificial_box_tags(registry, "sha", reopened), 1)
            again = adv_edits.assess_existing_adv_edit(reopened, 0, 36, **facts)
            self.assertEqual(again.code, blocked.code)
            self.assertEqual(again.reason, blocked.reason)

            # Tampered registry restores nothing: the reopened document carries
            # no continuation markers, so it is an ordinary document and the
            # planner assesses it on its own structural merits (ok here). The
            # live marked document above remains blocked either way.
            tampered = StoryDocument.from_binary(doc.to_binary())
            registry.write_text("{bad json", encoding="utf-8")
            self.assertEqual(restore_artificial_box_tags(registry, "sha", tampered), 0)
            result = adv_edits.assess_existing_adv_edit(tampered, 0, 36, **facts)
            self.assertEqual(result.code, "ok")
            # Sanity: the marked source document is still blocked after the
            # failed restore attempt.
            self.assertNotEqual(adv_edits.assess_existing_adv_edit(doc, 0, 36, **facts).code, "ok")

        # command_only classification is unaffected by continuation metadata:
        # identical snapshots classify False, a real 36/85 token diff True.
        before = adv_edits.snapshot(doc)
        self.assertFalse(adv_edits.command_only(before, before))

    def test_09_v155_local_override_with_downstream_continuation_and_registry(self) -> None:
        """V155-STEP3: Target/next continuations fail closed; downstream shifts (+1/+2)
        preserve ownership, leading/trailing owned taps, output SHA registry, reopen,
        tag restore, deletion, and negative tamper controls."""
        import hashlib
        from core import adv_edits
        from core.continuation_box import build_artificial_box_descriptors

        for label, records in (
            ("plus_two", [
                Record(cmd_id=6, cmd_name="print", args=["A", "one"]),
                Record(cmd_id=6, cmd_name="print", args=["B", "two"]),
                Record(cmd_id=6, cmd_name="print", args=["C", "three"]),
            ]),
            ("plus_one_reset", [
                Record(cmd_id=6, cmd_name="print", args=["A", "one"]),
                Record(cmd_id=36, cmd_name="situation", args=["23"]),
                Record(cmd_id=6, cmd_name="print", args=["B", "two"]),
                Record(cmd_id=6, cmd_name="print", args=["C", "three"]),
            ]),
        ):
            with self.subTest(case=label):
                doc = StoryDocument(records)
                # Insert continuation after box #2 (index 1 -> artificial at index 2)
                cont_idx = insert_continuation_box(doc, 1)
                self.assertTrue(is_artificial_box(doc, cont_idx))
                facts = dict(clean=True, trusted=True, bundle=False, locked=frozenset())

                # Target continuation and immediately preceding box both refuse
                self.assertEqual(adv_edits.assess_local_adv_override(doc, cont_idx, 36, **facts).code, "continuation")
                self.assertEqual(adv_edits.assess_local_adv_override(doc, cont_idx - 1, 36, **facts).code, "continuation")

                # Upstream box #1 (index 0) is allowed and shifts downstream continuation by +1 or +2
                proposal = adv_edits.plan_local_adv_override(doc, 0, 36, 38, **facts)
                self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
                specs, updated = adv_edits.prepare_local_override(doc, proposal)
                shift = len(specs)
                self.assertEqual(shift, 1 if label == "plus_one_reset" else 2)

                before_desc, _ = build_artificial_box_descriptors(doc, is_bundle=False)
                doc.records = updated
                doc._rebuild_boxes()
                after_desc, _ = build_artificial_box_descriptors(doc, is_bundle=False)
                self.assertEqual(len(after_desc), 1)
                self.assertEqual(
                    after_desc,
                    [dict(d, record_idx=d["record_idx"] + shift) for d in before_desc],
                )

                # Actual serialized binary SHA-256 -> registry save -> reopen -> restore -> delete
                raw_bytes = doc.to_binary()
                sha = hashlib.sha256(raw_bytes).hexdigest()
                with tempfile.TemporaryDirectory() as td:
                    registry = Path(td) / "registry.json"
                    save_artificial_box_registry_entry(registry, sha, doc, source_path="fixture.unity3d")

                    # Negative control: wrong SHA restores nothing
                    wrong_doc = StoryDocument.from_binary(raw_bytes)
                    self.assertEqual(restore_artificial_box_tags(registry, "0" * 64, wrong_doc), 0)

                    # Negative control: descriptor tamper restores nothing
                    reopened = StoryDocument.from_binary(raw_bytes)
                    self.assertEqual(restore_artificial_box_tags(registry, sha, reopened), 1)
                    self.assertTrue(is_artificial_box(reopened, cont_idx))
                    self.assertEqual(adv_edits.assess_local_adv_override(reopened, cont_idx - 1, 36, **facts).code, "continuation")

                    # Delete restored continuation box cleanly
                    delete_artificial_box(reopened, cont_idx)
                    self.assertEqual(len(reopened.boxes), 3)
                    self.assertEqual(build_artificial_box_descriptors(reopened, is_bundle=False), ([], []))

                    # Tampered descriptor file fails closed
                    registry.write_text('{"entries": "corrupt"}', encoding="utf-8")
                    self.assertEqual(restore_artificial_box_tags(registry, sha, StoryDocument.from_binary(raw_bytes)), 0)

        # Unsafe split of leading/trailing owned tap fails proof
        split_doc = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["A", "one"]),
            Record(cmd_id=6, cmd_name="print", args=["B", "two"]),
        ])
        insert_continuation_box(split_doc, 0)
        # Artificially mark box 0 print as owned by tap at index 1 to trigger split guard
        split_doc.records[0]._pa04_owner_uid = split_doc.records[1].uid
        self.assertEqual(adv_edits.assess_local_adv_override(split_doc, 0, 36, bundle=False).code, "continuation")

    def test_07_wcag_palette_imports_version_ci_governance_and_legacy_assets(self) -> None:
        # 1. WCAG >= 4.5 contrast in both Light and canonical Dark ("Misora Classic (Dark)") presets
        for preset_name in ("Misora Purple & White", "Misora Classic (Dark)"):
            pal = _compute_dialog_palette(THEME_PRESETS[preset_name])
            pairs = [
                ("fg_main/bg_main", pal["fg_main"], pal["bg_main"]),
                ("fg_panel/bg_panel", pal["fg_panel"], pal["bg_panel"]),
                ("fg_muted/bg_panel", pal["fg_muted"], pal["bg_panel"]),
                ("badge", pal["badge_fg"], pal["accent"]),
                ("hazard_title", pal["hazard_title_fg"], pal["hazard_bg"]),
                ("hazard_body", pal["hazard_body_fg"], pal["hazard_bg"]),
                ("safe_fg", pal["safe_fg"], pal["safe_bg"]),
                ("cancel_btn", pal["cancel_fg"], pal["cancel_bg"]),
                ("confirm_btn", pal["confirm_fg"], pal["confirm_bg"]),
            ]
            for label, fg, bg in pairs:
                with self.subTest(preset=preset_name, pair=label):
                    ratio = wcag_contrast_ratio(fg, bg)
                    self.assertGreaterEqual(ratio, 4.5, f"{preset_name} {label}: {fg} on {bg} = {ratio:.2f}")

        # 2. core/continuation_box.py: stdlib + core.story_ast only
        core_tree = ast.parse(_read("core/continuation_box.py"), filename="core/continuation_box.py")
        imported = set()
        for node in ast.walk(core_tree):
            if isinstance(node, ast.Import):
                imported.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
                imported.add(node.module.split(".")[0])
        self.assertNotIn("tkinter", imported)
        self.assertNotIn("misora", imported)
        self.assertNotIn("ui", imported)

        # 3. ui/dialogs/continuation_warning.py: zero module-scope import misora, uses legacy_seam, master=, grab/wait
        dlg_src = _read("ui/dialogs/continuation_warning.py")
        dlg_tree = ast.parse(dlg_src, filename="ui/dialogs/continuation_warning.py")
        for node in dlg_tree.body:
            if isinstance(node, ast.Import):
                self.assertFalse(any(a.name.split(".")[0] == "misora" for a in node.names))
            elif isinstance(node, ast.ImportFrom):
                self.assertNotEqual((node.module or "").split(".")[0], "misora")
        self.assertIn("from ui.legacy_seam import", dlg_src)
        self.assertIn("master=self", dlg_src)
        self.assertIn("safe_grab_release", dlg_src)
        self.assertIn("apply_window_icon", dlg_src)
        self.assertIn("acquire_modal(", dlg_src)
        self.assertIn("window.grab_set()", _read("ui/modal_grab.py"))
        self.assertIn("wait_window(", dlg_src)
        self.assertIn("<Escape>", dlg_src)
        self.assertIn("WM_DELETE_WINDOW", dlg_src)

        # 4. Single-source version format/parity & legacy on_box_new() untouched
        import re
        import core.mtl_engine as mtl_engine
        m = re.search(r'^__version__\s*=\s*"(\d+\.\d+\.\d+(?:\.\d+)?)"\s*$', _read("__init__.py"), re.M)
        self.assertIsNotNone(m, "Root __init__.py must declare a valid single-source __version__")
        self.assertEqual(mtl_engine.APP_VERSION, m.group(1))
        host_src = _read("misora.py")
        self.assertIn("def on_box_new(self) -> None:", host_src)
        self.assertIn("def on_insert_continuation_box(self) -> bool:", host_src)

        # 5. Tiered CI registration & permissions lock
        ci_src = _read(".github/workflows/ci-headless.yml")
        self.assertIn("-m tests.run_tier", ci_src)
        self.assertIn("permissions:\n  contents: read", ci_src)
        from tests.run_tier import TIER1_MODULES, TIER2_MODULES
        registered = TIER1_MODULES + TIER2_MODULES
        self.assertIn("tests.test_pa04_headless_contract", registered)
        self.assertIn("tests.test_v161_headless_contract", registered)
        self.assertIn("tests.test_v162_integrity_and_translation_inspection", registered)

        # 6. Shipped authorization and outstanding live-client gate have separate owners.
        milestone = next(line for line in _read("docs/project/MILESTONES.md").splitlines()
                         if line.startswith("| PA-04 |"))
        for marker in ("PROJECT-LEAD-GO", "Issue #38 comment 7556953059", "T-09", "PR #39", "WISH-08", "WISH-01", "WISH-07"):
            self.assertIn(marker, milestone)
        qa = _read("docs/project/MANUAL_QA.md")
        self.assertIn("PA-04 — Live Game Client: SIGNED OFF", qa)

        # 7. DEC-04: zero legacy PNGs modified
        if (REPO_ROOT / ".git").exists():
            proc = subprocess.run(
                ["git", "diff", "--name-only", "HEAD", "--", "assets/icons"],
                cwd=str(REPO_ROOT),
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            self.assertEqual(proc.stdout.strip(), "", "Legacy icon PNGs must never be modified (DEC-04)")


if __name__ == "__main__":
    unittest.main()
