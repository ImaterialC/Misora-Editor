#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pure-headless contract suite #48 for Misora Editor v1.6.2.

Covers:
1. Canonical Kyouka auto-rename in core/story_family.py, build_inject_plan()
   (post-rename collision guard + in_place unchanged), and installed discovery.
2. Tool 1 (core/bundle_integrity.py): OK, MISNAMED, REPAIRABLE, CORRUPT,
   DUPLICATE_CONFLICT, PA-04 continuation recognition, CDN TruthVersion drift
   blocking unsafe repair, verified backup restore, quarantine + receipt
   ownership guard, and Kyouka missing-CDN sync mock.
3. Tool 2 (core/translation_inspector.py): UNTRANSLATED_JP, conservative JP
   punctuation/kaomoji non-false-positive, MISSING_EMPTY vs LEGIT_JP_EMPTY,
   UNVERIFIED_EMPTY_NO_CDN advisory-only guard, persistent
   translation_inspection_ledger.json (pristine_empty_slots & verified_bundles,
   invalidation on file/CDN/registry change, --deep override), and XUAT
   autofill revalidation.
4. Host kernel & CLI contracts (bundle_tools_kernel open-doc dirty refusal /
   clean close+reopen / cache invalidation, story.bat CLI argument routing,
   ChromeMixin 16/16 AST lock, Rule 22 zero runtime `import misora`).

Cross-platform: uses tempfile.TemporaryDirectory() / Path only (no drive literals).
Pure stdlib: mocks UnityPy bundle I/O so ubuntu-latest CI passes without UnityPy.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core import bundle_integrity as integrity
from core import inject_workflow, needs_inter_segment_space, unwrap_text
from core import installed_bundles as installed
from core import story_config as config
from core import story_worker as worker
from core import story_workflow
from core import translation_inspector as inspector
from core.story_ast import Record, StoryDocument, game_to_xuat
from core.undo_journal import BoxEditDelta
from core.story_family import ADV, LIPSYNC, MOVIE, canonical_install_filename, installed_identity
from ui.kernels import bundle_tools_kernel, word_wrap_kernel


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_bytes(path: Path, data: bytes) -> tuple[Path, str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path, _sha(data)


def _make_fake_bundle_bytes(tag: str) -> bytes:
    return b"UnityFS\x00" + tag.encode("utf-8")


def _make_view(
    sha: str,
    slots: tuple[installed.Slot, ...],
    *,
    asset: str = "storydata_0000021",
    path_id: int = 1,
    layout: str = "L0",
    others: str = "O0",
    hazards: tuple[str, ...] = (),
) -> installed.View:
    return installed.View(sha=sha, asset=asset, path_id=path_id, layout=layout,
                          others=others, slots=slots, hazards=hazards)


def _make_audit_layout(root: Path):
    tl_root = root / "tl"
    resources = tl_root / config._RESOURCES
    cdn_root = root / "cdn"
    kyouka_root = root / "kyouka"
    work_dir = root / "work"
    backups = root / "backups"
    cfg_path = root / "misora_config.json"
    for d in (resources, cdn_root, kyouka_root, work_dir, backups):
        d.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text("{}", encoding="utf-8")
    paths = config.WorkflowPaths(
        work_dir=work_dir,
        translation_root=tl_root,
        cdn_root=cdn_root,
        kyouka_root=kyouka_root,
        kyouka_python=sys.executable,
    )
    audit = installed.Audit(paths, config_path=cfg_path, backup_dir=backups,
                            progress=lambda _msg: None)
    return SimpleNamespace(
        tl_root=tl_root, resources=resources, cdn_root=cdn_root,
        kyouka_root=kyouka_root, work_dir=work_dir, backups=backups,
        cfg_path=cfg_path, paths=paths, audit=audit,
    )


class TestKyoukaAutoRenameAndInjectPlan(unittest.TestCase):
    def test_canonical_install_filename_adv_movie_lipsync(self) -> None:
        self.assertEqual(
            canonical_install_filename("0000021.unity3d"),
            ("storydata_0000021.unity3d", "Auto-renamed for game: 0000021.unity3d → storydata_0000021.unity3d"),
        )
        self.assertEqual(
            canonical_install_filename("storydata_0000021.unity3d"),
            ("storydata_0000021.unity3d", None),
        )
        self.assertEqual(
            canonical_install_filename("movie_900672401.unity3d"),
            ("storydata_movie_900672401.unity3d",
             "Auto-renamed for game: movie_900672401.unity3d → storydata_movie_900672401.unity3d"),
        )
        self.assertEqual(
            canonical_install_filename("lipsync_love_12345.unity3d"),
            ("lipsyncothers_lipsync_love_12345.unity3d",
             "Auto-renamed for game: lipsync_love_12345.unity3d → lipsyncothers_lipsync_love_12345.unity3d"),
        )
        # Bare lipsync ID without doc_kind/asset_name is refused for safety
        self.assertEqual(canonical_install_filename("love_12345.unity3d"), ("love_12345.unity3d", None))
        # Confirmed by doc_kind or asset_name it renames
        renamed, msg = canonical_install_filename("love_12345.unity3d", doc_kind="lipsync_others")
        self.assertEqual(renamed, "lipsyncothers_lipsync_love_12345.unity3d")
        self.assertIsNotNone(msg)
        # Mismatched doc_kind refuses rename
        self.assertEqual(canonical_install_filename("0000021.unity3d", doc_kind="movie_subtitle"), ("0000021.unity3d", None))
        # Mismatched asset_name refuses rename
        self.assertEqual(canonical_install_filename("0000021.unity3d", asset_name="storydata_9999999"), ("0000021.unity3d", None))
        # Non-story bundle unchanged
        self.assertEqual(canonical_install_filename("random_file.unity3d"), ("random_file.unity3d", None))

    def test_installed_identity_discovery(self) -> None:
        self.assertEqual(installed_identity("0000021.unity3d"), (ADV, "0000021"))
        self.assertEqual(installed_identity("storydata_0000021.unity3d"), (ADV, "0000021"))
        self.assertEqual(installed_identity("movie_900672401.unity3d"), (MOVIE, "movie_900672401"))
        self.assertEqual(installed_identity("storydata_movie_900672401.unity3d"), (MOVIE, "movie_900672401"))
        self.assertEqual(installed_identity("lipsync_love_12345.unity3d"), (LIPSYNC, "love_12345"))
        self.assertEqual(installed_identity("lipsyncothers_lipsync_love_12345.unity3d"), (LIPSYNC, "love_12345"))
        self.assertIsNone(installed_identity("notes.txt"))

    def test_build_inject_plan_auto_renames_detects_collision_and_preserves_in_place(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src_dir = root / "staging"
            dest_dir = root / "Game" / "BepInEx" / "Translation" / "en" / "RedirectedResources"
            src_dir.mkdir(parents=True)
            dest_dir.mkdir(parents=True)

            bare = src_dir / "0000021.unity3d"
            canon = src_dir / "storydata_0000021.unity3d"
            bare.write_bytes(_make_fake_bundle_bytes("bare"))
            canon.write_bytes(_make_fake_bundle_bytes("canon"))

            d_bare = inject_workflow.OpenDocDescriptor(
                path=bare, doc_kind="story", is_bundle=True, is_dirty=True, is_active=True,
                asset_name="storydata_0000021",
            )
            d_canon = inject_workflow.OpenDocDescriptor(
                path=canon, doc_kind="story", is_bundle=True, is_dirty=True, is_active=False,
                asset_name="storydata_0000021",
            )

            # Single bare file into RedirectedResources auto-renames
            plan_single = inject_workflow.build_inject_plan(
                [d_bare], scope="current", dest_dir=dest_dir, mode="destination",
            )
            self.assertEqual(plan_single.targets[0].dest_path, dest_dir / "storydata_0000021.unity3d")
            self.assertFalse(plan_single.targets[0].collision)

            # Both bare and canonical targeting RedirectedResources collide after rename
            plan_collide = inject_workflow.build_inject_plan(
                [d_bare, d_canon], scope="all_dirty", dest_dir=dest_dir, mode="destination",
            )
            self.assertEqual(len(plan_collide.collisions), 1)
            self.assertTrue(all(t.collision for t in plan_collide.targets))
            self.assertTrue(all("COLLISION" in t.status_label for t in plan_collide.targets))

            # in_place mode leaves bare filename untouched
            plan_inplace = inject_workflow.build_inject_plan(
                [d_bare], scope="current", dest_dir=dest_dir, mode="in_place",
            )
            self.assertEqual(plan_inplace.targets[0].dest_path, bare)
            self.assertTrue(plan_inplace.targets[0].same_as_source)


class TestBundleIntegrityTool1(unittest.TestCase):
    def test_adv_segment_edges(self):
        for pair in (("you", "again"), ("[FF0000]you[-]", "[00FF00]again[-]"),
                     ("Hello!", "Let's go!"), ("…", "Next")):
            self.assertTrue(needs_inter_segment_space(*pair), pair)
        for pair in (("", "again"), ("you [-]", "again"), ("you", "[FF0000] again"),
                     ("Don", "'t"), ("Kishi", "-san"), ("Wait", "..."), ("今年", "も"),
                     ("you\\n[-]", "again"), ("you", "♪"), ("you", "\u3000again")):
            self.assertFalse(needs_inter_segment_space(*pair), pair)
        for sep in (" ", "\n", "\\n", "\r", "\t", "<NL>"):
            self.assertFalse(needs_inter_segment_space("you" + sep, "again", break_char="<NL>"))
            self.assertFalse(needs_inter_segment_space("you", sep + "again", break_char="<NL>"))

    def test_revert_visible_separator_normalization(self):
        from core.word_wrap import repair_adv_separator

        for pair, expected in (
            (("you ", " again"), ("you ", "again")),
            (("you", "   again"), ("you", " again")),
            (("[FF0000]you  [-]", " again"), ("[FF0000]you [-]", "again")),
            (("some", "thing"), ("some ", "thing")),
            (("you  today", "{playername}"), ("you  today ", "{playername}")),
        ):
            self.assertEqual(repair_adv_separator(*pair), expected)
            self.assertEqual(repair_adv_separator(*expected), expected)
        for pair in (("you ", "again"), ("you", " again"), ("you\t", " again"),
                     ("you\u00a0 ", " again"), ("今年  ", "も"), ("you\\n ", " again"),
                     ("you<NL> ", " again"), ("Don", "'t")):
            self.assertEqual(repair_adv_separator(*pair, break_char="<NL>"), pair)
        split = ("some", "thing")
        self.assertEqual(repair_adv_separator(*split, original=split), split)
        doc = StoryDocument([Record(6, "print", ["A", t]) for t in ("you ", " again")])
        view = _make_view("source", tuple(installed._adv(doc)[1]))
        self.assertEqual(integrity._adv_health_metrics(view, None)[-1], 1)
        self.assertEqual(integrity._adv_health_metrics(view, _make_view("cdn", ()))[-1], 0)
        self.assertEqual([r.args[1] for r in doc.records], ["you ", " again"])

    def test_revert_glued_only_counts_boxes_and_repairs_each_boundary(self):
        doc = StoryDocument([Record(6, "print", ["A", t]) for t in ("you", "again", "today")] +
                            [Record(10, "touch", []), Record(6, "print", ["A", "keep\nbreak"])])
        self._check_installed_revert(doc, [["A", "you "], ["A", "again "], ["A", "today"]], 2)

    def test_installed_revert_repairs_across_se_and_stops_at_touch(self):
        doc = StoryDocument([Record(6, "print", ["All Three", "We're counting on you"]),
                             Record(8, "se", ["se"]),
                             Record(6, "print", ["All Three", "again this year too♪"]),
                             Record(10, "touch", []), Record(6, "print", ["All Three", "Next"])])
        self._check_installed_revert(doc, [["All Three", "We're counting on you "], ["se"],
                                           ["All Three", "again this year too♪"]], 1)

    def _check_installed_revert(self, doc, expected, count):
        tail = [(r.uid, r.cmd_id, list(r.args)) for r in doc.records[3:]]
        view = _make_view("source", tuple(installed._adv(doc)[1]))
        metrics = integrity._adv_health_metrics(view, None)
        self.assertEqual(metrics[-1], 1)
        self.assertEqual(integrity._adv_health_metrics(view, view)[-1], 0)
        with tempfile.TemporaryDirectory() as tmp:
            env = _make_audit_layout(Path(tmp))
            raw = _make_fake_bundle_bytes("glued")
            path, sha = _write_bytes(env.resources / "storydata_0000021.unity3d", raw)
            item = installed.Candidate(path, Path(path.name), ADV, "0000021", False, None)
            health = integrity.Health(item, "HEALTH_ISSUE", sha, len(raw),
                                      integrity._health_issue_reason(*metrics), None, "", glued_multiseg_boxes=1)
            self.assertTrue(health.has_health_issues and health.can_revert_wrap)
            self.assertEqual(health.reason, "Glued multi-seg (1)")
            staged = _make_fake_bundle_bytes("fixed")
            with (mock.patch.object(env.audit, "candidates", return_value=[item]),
                  mock.patch.object(integrity, "opened") as opened,
                  mock.patch.object(integrity.bundle_io, "save_bundle_story") as save,
                  mock.patch.object(integrity, "inspect_file", return_value=_make_view(_sha(staged), ()))):
                opened.return_value.__enter__.return_value = SimpleNamespace(
                    fingerprint=SimpleNamespace(sha256=sha), doc=doc, env=None, text_asset_obj=None)
                save.side_effect = lambda env, obj, doc, dest, **kw: dest.write_bytes(staged)
                backup, result = integrity.revert_autowrap(env.audit, health, merge_continuations=False)
            self.assertEqual(result["fixed_glued_boundaries"], count)
            self.assertEqual(result["fixed_glued_boxes"], 1)
            self.assertEqual([r.args for r in doc.records[:3]], expected)
            self.assertEqual([(r.uid, r.cmd_id, r.args) for r in doc.records[3:]], tail)
            with (mock.patch.object(env.audit, "candidates", return_value=[item]),
                  mock.patch.object(integrity, "opened") as reopened,
                  mock.patch.object(integrity.bundle_io, "save_bundle_story") as second_save,
                  mock.patch.object(integrity, "_backup") as second_backup):
                health = integrity.Health(item, "OK", _sha(staged), len(staged), "", None, "")
                reopened.return_value.__enter__.return_value = SimpleNamespace(
                    fingerprint=SimpleNamespace(sha256=health.sha), doc=doc)
                with self.assertRaisesRegex(ValueError, "Nothing written"):
                    integrity.revert_autowrap(env.audit, health, merge_continuations=False)
                second_save.assert_not_called()
                second_backup.assert_not_called()
            self.assertEqual(backup.read_bytes(), raw)
            self.assertEqual(path.read_bytes(), staged)

    def test_live_adv_revert_preserves_commands_and_undo(self):
        from contextlib import nullcontext
        from ui.kernels import undo_kernel

        for left, right in (("We're counting on you", "again this year too♪"),
                            ("We're counting on you ", " again this year too♪")):
            doc = StoryDocument([Record(6, "print", ["All Three", left]), Record(8, "se", ["se"]),
                                 Record(6, "print", ["All Three", right]), Record(10, "touch", []),
                                 Record(6, "print", ["All Three", "Next"])])
            original = doc.to_binary()
            uids = [r.uid for r in doc.records]
            app = mock.MagicMock(current_doc=doc, current_box_idx=0, current_file_path="test",
                                 _modified_boxes=set(), _modified_box_uids=set(), _selected_boxes=set(),
                                 _original_jp_by_uid={}, _locked_box_uids=set(), is_box0_active=False)
            app.is_box_locked.return_value = False
            host = SimpleNamespace(copy=copy, _get_box_uid=lambda box: box.segs[0].record.uid,
                                   unwrap_text=unwrap_text, game_to_xuat=game_to_xuat, BoxEditDelta=BoxEditDelta,
                                   Path=Path, _document_edit_checkpoint=lambda app: nullcontext())
            with mock.patch.object(word_wrap_kernel, "host", host), mock.patch.object(undo_kernel, "host", host):
                for expected in (1, 0):
                    stats = word_wrap_kernel.revert_auto_word_wrap(app, merge_continuations=False)
                    self.assertEqual(stats["fixed_glued_boundaries"], expected)
                app.undo_journal.record.assert_called_once()
                delta = app.undo_journal.record.call_args.args[0]
                repaired = doc.to_binary()
                self.assertEqual([r.uid for r in doc.records], uids)
                self.assertEqual([r.args for r in StoryDocument.from_binary(repaired).records], [
                    ["All Three", "We're counting on you "], ["se"], ["All Three", "again this year too♪"],
                    [], ["All Three", "Next"]])
                for reverse, wire in ((True, original), (False, repaired)):
                    self.assertTrue(undo_kernel._apply_box_edit_delta(app, delta, reverse, False))
                    self.assertEqual(doc.to_binary(), wire)

    def test_revert_ui_records_one_segment_aware_delta(self):
        doc = StoryDocument([Record(6, "print", ["A", t]) for t in ("you\n", "again")])
        app = mock.MagicMock(current_doc=doc, current_box_idx=0, current_file_path="test",
                             _modified_boxes=set(), _modified_box_uids=set(), _selected_boxes=set(),
                             _original_jp_by_uid={}, _locked_box_uids=set(), is_box0_active=False)
        app.is_box_locked.return_value = False
        host = SimpleNamespace(copy=copy, _get_box_uid=lambda box: box.segs[0].record.uid,
                               unwrap_text=unwrap_text, game_to_xuat=game_to_xuat, BoxEditDelta=BoxEditDelta)
        with mock.patch.object(word_wrap_kernel, "host", host):
            stats = word_wrap_kernel.revert_auto_word_wrap(
                app, merge_continuations=False, preserve_blank_paragraphs=False)
        self.assertEqual(stats["unwrapped"], 1)
        app.undo_journal.record.assert_called_once()
        delta = app.undo_journal.record.call_args.args[0]
        self.assertEqual(delta.old_seg_texts, ["you\n", "again"])
        self.assertEqual(delta.new_seg_texts, ["you ", "again"])


    def test_statuses_ok_misnamed_repairable_corrupt_duplicate_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = _make_audit_layout(Path(tmp))
            ok_path, ok_sha = _write_bytes(
                env.resources / "storydata_0000001.unity3d", _make_fake_bundle_bytes("ok"))
            mis_path, mis_sha = _write_bytes(
                env.resources / "0000002.unity3d", _make_fake_bundle_bytes("mis"))
            rep_path, rep_sha = _write_bytes(
                env.resources / "storydata_0000003.unity3d", _make_fake_bundle_bytes("rep"))
            cor_path, cor_sha = _write_bytes(
                env.resources / "storydata_0000004.unity3d", _make_fake_bundle_bytes("cor"))
            dup_a, dup_a_sha = _write_bytes(
                env.resources / "0000005.unity3d", _make_fake_bundle_bytes("dup_a"))
            dup_b, dup_b_sha = _write_bytes(
                env.resources / "storydata_0000005.unity3d", _make_fake_bundle_bytes("dup_b"))

            cdn_views = {}
            inst_views = {}
            for sid, sha, p, layout, others, hazards in (
                ("0000001", ok_sha, ok_path, "L1", "O1", ()),
                ("0000002", mis_sha, mis_path, "L2", "O2", ()),
                ("0000003", rep_sha, rep_path, "L3", "O3_BAD", ()),
                ("0000004", cor_sha, cor_path, "L4", "O4", ("XU003",)),
                ("0000005", dup_a_sha, dup_a, "L5", "O5", ()),
                ("0000005", dup_b_sha, dup_b, "L5", "O5", ()),
            ):
                slot = installed.Slot("0:1:dialogue", "dialogue", "Hello", 0, 1, 1)
                inst_views[p] = _make_view(sha, (slot,), asset=f"storydata_{sid}",
                                           layout=layout, others=others, hazards=hazards)
                cdn_views[sid] = _make_view(f"cdn_{sid}".ljust(64, "0")[:64], (slot,),
                                            asset=f"storydata_{sid}", layout=layout, others=f"O{int(sid)}")

            def fake_inspect(item, path, registry=None, *, source=None, expected=None):
                return inst_views[path]

            def fake_pristine(item):
                return cdn_views[item.sid]

            with mock.patch.object(integrity, "inspect_file", side_effect=fake_inspect), \
                 mock.patch.object(env.audit, "pristine", side_effect=fake_pristine):
                results = integrity.check_integrity(env.audit)

            by_name = {r.item.path.name: r.status for r in results}
            self.assertEqual(by_name["storydata_0000001.unity3d"], "OK")
            self.assertEqual(by_name["0000002.unity3d"], "MISNAMED")
            self.assertEqual(by_name["storydata_0000003.unity3d"], "REPAIRABLE")
            self.assertEqual(by_name["storydata_0000004.unity3d"], "CORRUPT")
            self.assertEqual(by_name["0000005.unity3d"], "DUPLICATE_CONFLICT")
            self.assertEqual(by_name["storydata_0000005.unity3d"], "DUPLICATE_CONFLICT")

    def test_pa04_continuation_record_ignored_in_layout(self) -> None:
        base_print = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Hello"])
        cont_print = Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Part 2"])
        cont_print._pa04_owner_uid = base_print.uid
        doc_plain = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Hello"])])
        doc_pa04 = StoryDocument([base_print, cont_print])
        layout_plain, slots_plain = installed._adv(doc_plain)
        layout_pa04, slots_pa04 = installed._adv(doc_pa04)
        self.assertEqual(layout_plain, layout_pa04)
        self.assertEqual([s.key for s in slots_plain], [s.key for s in slots_pa04])

    def test_cdn_truthversion_drift_blocks_unsafe_repair(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = _make_audit_layout(Path(tmp))
            path, sha = _write_bytes(
                env.resources / "storydata_0000021.unity3d", _make_fake_bundle_bytes("inst"))
            cdn_path, cdn_sha = _write_bytes(
                env.cdn_root / "storydata_0000021.unity3d", _make_fake_bundle_bytes("cdn_v1"))
            src = installed.Source(cdn_path, "100", None, installed.stamp(cdn_path), True)
            item = installed.Candidate(path, Path("storydata_0000021.unity3d"), ADV, "0000021", False, src)
            result = integrity.Health(item, "REPAIRABLE", sha, len(_make_fake_bundle_bytes("inst")),
                                      "CDN mismatch: others", "a" * 64, "")
            # Simulate TruthVersion drift: current source returns a different version
            drifted_src = installed.Source(cdn_path, "200", None, installed.stamp(cdn_path), True)
            drifted_item = installed.Candidate(path, item.relative, ADV, "0000021", False, drifted_src)
            with mock.patch.object(env.audit, "candidates", return_value=[drifted_item]):
                with self.assertRaisesRegex(ValueError, "CDN TruthVersion or source changed"):
                    integrity.recover(env.audit, result)

    def test_verified_backup_restore_and_quarantine_owned_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = _make_audit_layout(Path(tmp))
            bad_bytes = _make_fake_bundle_bytes("bad")
            good_bytes = _make_fake_bundle_bytes("good")
            cdn_bytes = _make_fake_bundle_bytes("cdn")
            inst_path, inst_sha = _write_bytes(env.resources / "storydata_0000021.unity3d", bad_bytes)
            bak_path, bak_sha = _write_bytes(env.backups / "storydata_0000021.bak_20261229.unity3d", good_bytes)
            cdn_path, cdn_sha = _write_bytes(env.cdn_root / "storydata_0000021.unity3d", cdn_bytes)

            src = installed.Source(cdn_path, "100", None, installed.stamp(cdn_path), True)
            item = installed.Candidate(inst_path, Path("storydata_0000021.unity3d"), ADV, "0000021", False, src)
            slot_en = installed.Slot("0:1:dialogue", "dialogue", "Hello", 0, 1, 1)
            good_view = _make_view(bak_sha, (slot_en,), layout="L1", others="O1")
            cdn_view = _make_view(cdn_sha, (slot_en,), layout="L1", others="O1")
            bad_view = _make_view(inst_sha, (slot_en,), layout="L1", others="O1", hazards=("XU003",))

            def fake_inspect(_item, path, registry=None, *, source=None, expected=None):
                if Path(path) == bak_path or expected == bak_sha:
                    return good_view
                if Path(path) == cdn_path:
                    return cdn_view
                return bad_view

            health = integrity.Health(
                item, "CORRUPT", inst_sha, len(bad_bytes), "XU003", cdn_sha, "",
                (integrity.Backup(bak_path, bak_sha, bak_path.stat().st_mtime_ns, len(good_bytes)),),
            )
            with mock.patch.object(integrity, "inspect_file", side_effect=fake_inspect), \
                 mock.patch.object(installed, "inspect_file", side_effect=fake_inspect), \
                 mock.patch.object(env.audit, "candidates", return_value=[item]), \
                 mock.patch.object(env.audit, "pristine", return_value=cdn_view):
                rollback, inspected = integrity.recover(env.audit, health, backup=health.backups[0])
            self.assertTrue(rollback.is_file())
            self.assertEqual(inst_path.read_bytes(), good_bytes)
            self.assertEqual(inspected.status, "CLEAN")

            # Now test quarantine + receipt retirement guard on the restored file
            output_dir = env.resources / config.DEFAULT_OUTPUT_SUBDIR
            out_path, out_sha = _write_bytes(output_dir / "storydata_0000021.unity3d", bad_bytes)
            out_item = installed.Candidate(
                out_path, Path(config.DEFAULT_OUTPUT_SUBDIR) / "storydata_0000021.unity3d",
                ADV, "0000021", False, src,
            )
            run_id = "20261229-0123456789"
            run_record_path = env.state_path if hasattr(env, "state_path") else (env.audit.state / f"{run_id}.json")
            run_record_path.parent.mkdir(parents=True, exist_ok=True)
            run_record = {"version": 4, "bindings": {"0000021": {"sha": out_sha}}}
            run_record_path.write_bytes(worker.encode(run_record))
            journal = env.audit.state / run_id / "0000021.json"
            journal.parent.mkdir(parents=True, exist_ok=True)
            receipt = {"state": "installed", "sha": out_sha, "run": run_id, "sid": "0000021"}
            journal.write_bytes(worker.encode(receipt))

            out_health = integrity.Health(out_item, "CORRUPT", out_sha, len(bad_bytes), "XU003", cdn_sha, "")
            with mock.patch.object(env.audit, "candidates", return_value=[out_item]), \
                 mock.patch("core.story_dispatch.read_record", return_value=run_record), \
                 mock.patch("core.story_apply.owned_output", return_value=out_path):
                dest = integrity.quarantine(env.audit, out_health)
            self.assertTrue(dest.is_file())
            self.assertFalse(out_path.exists())
            retired = worker.read(journal)
            self.assertEqual(retired["state"], "undone")

    def test_kyouka_missing_cdn_sync_mock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = _make_audit_layout(Path(tmp))
            _write_bytes(env.resources / "storydata_0000021.unity3d", _make_fake_bundle_bytes("inst"))
            calls = []

            def fake_sync(audit, *, families, ids, missing_only, cancel_event, progress):
                calls.append((families, ids, missing_only))
                return 0

            with mock.patch.object(config, "sync_cdn", side_effect=fake_sync):
                env.audit.candidates(sync_cdn=True)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][1], {"0000021"})
            self.assertTrue(calls[0][2])


class TestTranslationInspectorTool2(unittest.TestCase):
    def test_japanese_punctuation_and_kaomoji_non_false_positive(self) -> None:
        # Pure kaomoji with symbolic eyes must NOT be flagged as Japanese
        self.assertFalse(inspector.japanese("(・ω・)"))
        self.assertFalse(inspector.japanese("(´；ω；`)"))
        self.assertFalse(inspector.japanese("（＞▽＜）"))
        # Protected spans / ASCII / punctuation are not JP
        self.assertFalse(inspector.japanese("Hello! ... — 123"))
        # Real JP utterances ARE flagged
        self.assertTrue(inspector.japanese("こんにちは"))
        self.assertTrue(inspector.japanese("(あはは)"))
        self.assertTrue(inspector.japanese("ペコリーヌ"))

    def test_classify_statuses_and_unverified_empty_cannot_quarantine(self) -> None:
        item = installed.Candidate(Path("storydata_0000021.unity3d"), Path("storydata_0000021.unity3d"),
                                   ADV, "0000021", False, None)
        s_label = installed.Slot("0:0:label", "label", "ペコリーヌ", 0, 0, 1)
        s_jp = installed.Slot("0:1:dialogue", "dialogue", "おはよう", 0, 1, 1)
        s_empty_miss = installed.Slot("1:1:dialogue", "dialogue", "", 1, 1, 2)
        s_empty_legit = installed.Slot("2:1:dialogue", "dialogue", "   ", 2, 1, 3)

        orig = _make_view("c" * 64, (
            s_label,
            installed.Slot("0:1:dialogue", "dialogue", "おはよう", 0, 1, 1),
            installed.Slot("1:1:dialogue", "dialogue", "元のセリフ", 1, 1, 2),
            installed.Slot("2:1:dialogue", "dialogue", "", 2, 1, 3),
        ))
        view = _make_view("a" * 64, (s_label, s_jp, s_empty_miss, s_empty_legit))

        res = inspector.classify(item, view, orig)
        self.assertEqual(res.status, "MIXED_INCOMPLETE")
        self.assertEqual(res.legit_empty_count, 1)
        self.assertEqual(res.jp_labels, 1)
        by_key = {f.slot.key: f.status for f in res.findings}
        self.assertEqual(by_key["0:1:dialogue"], "UNTRANSLATED_JP")
        self.assertEqual(by_key["1:1:dialogue"], "MISSING_EMPTY")
        self.assertNotIn("2:1:dialogue", by_key)

        # Without CDN, blank slot is advisory-only UNVERIFIED_EMPTY_NO_CDN
        unverified_view = _make_view("b" * 64, (s_empty_miss,))
        unverified_res = inspector.classify(item, unverified_view, None)
        self.assertEqual(unverified_res.status, "UNVERIFIED_EMPTY_NO_CDN")
        self.assertFalse(unverified_res.confirmed)

        # Quarantine MUST refuse unverified-empty-only result
        with tempfile.TemporaryDirectory() as tmp:
            env = _make_audit_layout(Path(tmp))
            with self.assertRaisesRegex(ValueError, "Unverified blanks alone"):
                integrity.quarantine(env.audit, unverified_res)

    def test_persistent_ledger_cache_hits_invalidation_and_deep_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = _make_audit_layout(Path(tmp))
            inst_path, inst_sha = _write_bytes(
                env.resources / "storydata_0000021.unity3d", _make_fake_bundle_bytes("clean"))
            cdn_path, cdn_sha = _write_bytes(
                env.cdn_root / "storydata_0000021.unity3d", _make_fake_bundle_bytes("cdn"))
            src = installed.Source(cdn_path, "100", None, installed.stamp(cdn_path), True)
            item = installed.Candidate(inst_path, Path("storydata_0000021.unity3d"), ADV, "0000021", False, src)

            slot_en = installed.Slot("0:1:dialogue", "dialogue", "Hello", 0, 1, 1)
            slot_empty = installed.Slot("1:1:dialogue", "dialogue", "", 1, 1, 2)
            view_clean = _make_view(inst_sha, (slot_en, slot_empty), layout="L1", others="O1")
            view_cdn = _make_view(cdn_sha, (slot_en, slot_empty), layout="L1", others="O1")

            inspect_calls = []
            pristine_calls = []

            def fake_inspect(_item, _path, _reg=None, *, source=None, expected=None):
                inspect_calls.append(_path)
                return view_clean

            def fake_pristine(_item):
                pristine_calls.append(_item.sid)
                return view_cdn

            # Run 1: populates both pristine_empty_slots and verified_bundles
            with mock.patch.object(env.audit, "candidates", return_value=[item]), \
                 mock.patch.object(inspector, "inspect_file", side_effect=fake_inspect), \
                 mock.patch.object(env.audit, "pristine", side_effect=fake_pristine):
                r1 = inspector.inspect_translations(env.audit)
            self.assertEqual(r1[0].status, "CLEAN")
            self.assertEqual(r1[0].legit_empty_count, 1)
            self.assertEqual(len(inspect_calls), 1)
            self.assertEqual(len(pristine_calls), 1)
            ledger_file = env.audit.state / "translation_inspection_ledger.json"
            self.assertTrue(ledger_file.is_file())

            # Run 2: verified_bundles skips re-parsing unchanged clean file
            inspect_calls.clear()
            pristine_calls.clear()
            with mock.patch.object(env.audit, "candidates", return_value=[item]), \
                 mock.patch.object(inspector, "inspect_file", side_effect=fake_inspect), \
                 mock.patch.object(env.audit, "pristine", side_effect=fake_pristine):
                r2 = inspector.inspect_translations(env.audit)
            self.assertEqual(r2[0].status, "CLEAN_CACHED")
            self.assertEqual(len(inspect_calls), 0)
            self.assertEqual(len(pristine_calls), 0)

            # Run 3: invalidate verified_bundles only (simulate registry change) —
            # pristine_empty_slots proves 0 CDN opens for proven-empty slot!
            inspect_calls.clear()
            pristine_calls.clear()
            env.audit.registry.write_text('{"v": 1}', encoding="utf-8")
            with mock.patch.object(env.audit, "candidates", return_value=[item]), \
                 mock.patch.object(inspector, "inspect_file", side_effect=fake_inspect), \
                 mock.patch.object(env.audit, "pristine", side_effect=fake_pristine):
                r3 = inspector.inspect_translations(env.audit)
            self.assertEqual(r3[0].status, "CLEAN")
            self.assertEqual(len(inspect_calls), 1)
            self.assertEqual(len(pristine_calls), 0)

            # Run 4: --deep bypasses BOTH caches and re-opens CDN
            inspect_calls.clear()
            pristine_calls.clear()
            with mock.patch.object(env.audit, "candidates", return_value=[item]), \
                 mock.patch.object(inspector, "inspect_file", side_effect=fake_inspect), \
                 mock.patch.object(env.audit, "pristine", side_effect=fake_pristine):
                r4 = inspector.inspect_translations(env.audit, deep=True)
            self.assertEqual(r4[0].status, "CLEAN")
            self.assertEqual(len(inspect_calls), 1)
            self.assertEqual(len(pristine_calls), 1)

            # Run 5: file byte change automatically invalidates verified_bundles
            inspect_calls.clear()
            new_bytes = _make_fake_bundle_bytes("clean_modified")
            inst_path.write_bytes(new_bytes)
            new_sha = _sha(new_bytes)
            view_clean_2 = _make_view(new_sha, (slot_en, slot_empty), layout="L1", others="O1")
            with mock.patch.object(env.audit, "candidates", return_value=[item]), \
                 mock.patch.object(inspector, "inspect_file", return_value=view_clean_2) as m_insp, \
                 mock.patch.object(env.audit, "pristine", side_effect=fake_pristine):
                r5 = inspector.inspect_translations(env.audit)
            self.assertEqual(r5[0].status, "CLEAN")
            self.assertEqual(m_insp.call_count, 1)

    def test_xuat_autofill_preview_and_revalidation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env = _make_audit_layout(Path(tmp))
            inst_path, inst_sha = _write_bytes(
                env.resources / "storydata_0000021.unity3d", _make_fake_bundle_bytes("inst"))
            cdn_path, cdn_sha = _write_bytes(
                env.cdn_root / "storydata_0000021.unity3d", _make_fake_bundle_bytes("cdn"))
            src = installed.Source(cdn_path, "100", None, installed.stamp(cdn_path), True)
            item = installed.Candidate(inst_path, Path("storydata_0000021.unity3d"), ADV, "0000021", False, src)
            slot_jp = installed.Slot("0:1:dialogue", "dialogue", "おはよう", 0, 1, 1)
            orig = _make_view(cdn_sha, (slot_jp,))
            res = inspector.Inspection(item, "UNTRANSLATED_JP", inst_sha,
                                       (inspector.Finding("UNTRANSLATED_JP", slot_jp, "おはよう"),),
                                       cdn_sha=cdn_sha)

            with mock.patch.object(env.audit, "candidates", return_value=[item]), \
                 mock.patch.object(env.audit, "pristine", return_value=orig), \
                 mock.patch.object(integrity, "inspect_file",
                                   return_value=_make_view(inst_sha, (slot_jp,))) as inspect_installed, \
                 mock.patch.object(integrity, "_literals", return_value={"おはよう": "Good morning"}):
                preview = integrity.preview_fill(env.audit, res)
                inspect_installed.assert_called_once_with(item, inst_path, env.audit.registry, expected=inst_sha)
                inspect_installed.return_value = _make_view(inst_sha, (slot_jp,), hazards=("unsafe layout",))
                with self.assertRaisesRegex(ValueError, "Unsafe or changed translation"):
                    integrity.preview_fill(env.audit, res)
            self.assertEqual(preview[0], cdn_sha)
            self.assertEqual(preview[1], (("0:1:dialogue", "Good morning"),))


class TestHostKernelCliAndGovernance(unittest.TestCase):
    def test_prepare_open_doc_dirty_refusal_and_clean_close(self) -> None:
        p = Path("storydata_0000021.unity3d").resolve()
        # Dirty active doc refused
        dirty_app = SimpleNamespace(
            open_documents={p: {"dirty": True}},
            current_file_path=p,
            is_dirty=True,
            _flush_active_widget=lambda: True,
            close_file=lambda _k: True,
        )
        with self.assertRaisesRegex(ValueError, "unsaved edits"):
            bundle_tools_kernel.prepare_open_document_for_disk_mutation(dirty_app, p)

        # Clean open doc closes cleanly
        closed = []
        clean_app = SimpleNamespace(
            open_documents={p: {"dirty": False}},
            current_file_path=p,
            is_dirty=False,
            _flush_active_widget=lambda: True,
            close_file=lambda k: (closed.append(k), clean_app.open_documents.pop(k), True)[-1],
        )
        opened, active = bundle_tools_kernel.prepare_open_document_for_disk_mutation(clean_app, p)
        self.assertTrue(opened)
        self.assertTrue(active)
        self.assertEqual(len(closed), 1)

    def test_invalidate_after_bundle_mutation(self) -> None:
        p = Path("storydata_0000021.unity3d").resolve()
        invalidated = []
        fake_dlg = SimpleNamespace(invalidate=lambda msg, rename=None: invalidated.append((msg, rename)))
        fake_app = SimpleNamespace(
            _bundle_integrity_dialog=fake_dlg,
            _translation_inspector_dialog=None,
        )
        with mock.patch.object(bundle_tools_kernel.persistence_kernel, "_invalidate_search_cache_path") as m_inv:
            bundle_tools_kernel.invalidate_after_bundle_mutation(fake_app, (p,), renamed=False)
        m_inv.assert_called_once_with(fake_app, p)
        self.assertEqual(len(invalidated), 1)

    def test_story_cli_check_integrity_and_inspect_translations_routing(self) -> None:
        with mock.patch("core.story_workflow._interactive.installed_tools", return_value=0) as m_tools, \
             mock.patch("core.story_workflow._resolve", return_value=(
                 SimpleNamespace(work_dir=Path("w"), translation_root=Path("tl")), None, False, False)):
            rc1 = story_workflow.main(["check-integrity", "--sync-cdn", "--fix-names"])
            rc2 = story_workflow.main(["inspect-translations", "--deep", "--clear-cache"])
        self.assertEqual(rc1, 0)
        self.assertEqual(rc2, 0)
        self.assertEqual(m_tools.call_count, 2)
        self.assertEqual(m_tools.call_args_list[0].args[-1], "check-integrity")
        self.assertEqual(m_tools.call_args_list[1].args[-1], "inspect-translations")

        # Misplaced flags raise ValueError
        with self.assertRaisesRegex(ValueError, "--fix-names requires check-integrity"):
            story_workflow.main(["inspect-translations", "--fix-names"])
        with self.assertRaisesRegex(ValueError, "--deep and --clear-cache require inspect-translations"):
            story_workflow.main(["check-integrity", "--deep"])

    def test_chrome_mixin_16_lock_and_rule_22_zero_misora_import(self) -> None:
        # ChromeMixin still has exactly 16 callables
        chrome_src = (REPO_ROOT / "ui" / "mixins" / "chrome.py").read_text(encoding="utf-8-sig")
        tree = ast.parse(chrome_src)
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ChromeMixin")
        methods = [n.name for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                   and not n.name.startswith("__")]
        self.assertEqual(len(methods), 16)

        # Rule 22: zero runtime `import misora` in new v1.6.2 ui/ modules
        for rel in (
            "ui/kernels/bundle_tools_kernel.py",
            "ui/dialogs/bundle_audit_common.py",
            "ui/dialogs/bundle_integrity_dialog.py",
            "ui/dialogs/translation_inspector_dialog.py",
        ):
            src = (REPO_ROOT / rel).read_text(encoding="utf-8-sig")
            mod = ast.parse(src, filename=rel)
            for node in ast.walk(mod):
                if isinstance(node, ast.Import):
                    self.assertFalse(any(a.name == "misora" for a in node.names), f"Forbidden import misora in {rel}")
                elif isinstance(node, ast.ImportFrom):
                    self.assertFalse(node.module == "misora" or (node.module or "").startswith("misora."),
                                     f"Forbidden from misora import in {rel}")


if __name__ == "__main__":
    unittest.main()
