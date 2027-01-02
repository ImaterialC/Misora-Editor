"""Focused headless regression tests for v1.6.11 Integrity & Global Repair UX Redesign."""
from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from core import (
    bundle_integrity as integrity,
    global_reference,
    installed_bundles as installed,
    repair_duplicates as dups,
    repair_plan,
    repair_session as rs,
    repair_state,
    story_config as config,
    story_worker as worker,
)
from core.story_family import ADV, LIPSYNC

REPO_ROOT = Path(__file__).resolve().parents[1]
_INDONESIAN_RE = re.compile(
    r"\b(Integritas|Buang|Bukti|Pratinjau|Lanjutkan|Nanti|Pilih semua|Terpasang|Hapus)\b"
)


def _make_view(sha: str, layout: str = "L1", slots: tuple = (), warnings: tuple = ()) -> installed.View:
    return installed.View(sha, "storydata_1000001", 1, layout, "O1", slots, (), (), 1, warnings)


class TestIntegrityGlobalRepairRedesign(unittest.TestCase):
    def test_english_only_guard_on_repair_and_integrity_modules(self) -> None:
        targets = (
            "core/global_reference.py",
            "core/regional_integrity.py",
            "core/regional_merge.py",
            "core/repair_duplicates.py",
            "core/repair_plan.py",
            "core/repair_session.py",
            "core/repair_state.py",
            "core/repair_story.py",
            "ui/dialogs/bundle_audit_common.py",
            "ui/dialogs/bundle_integrity_dialog.py",
            "ui/dialogs/translation_inspector_dialog.py",
        )
        for rel in targets:
            text = (REPO_ROOT / rel).read_text(encoding="utf-8-sig")
            hits = _INDONESIAN_RE.findall(text)
            self.assertEqual(hits, [], f"Non-English UI string(s) found in {rel}: {hits}")

    def test_four_way_provenance_and_lipsync_unlock(self) -> None:
        p_auto = Path("C:/tl/src/Auto/Misora/storydata_1000001.unity3d")
        p_leg = Path("C:/tl/src/Legacy_Global/storydata_1000001.unity3d")
        p_lip = Path("C:/tl/src/Auto/Misora/lipsyncothers_1000001.unity3d")
        g_sha = "a" * 64
        j_sha = "b" * 64
        t_sha = "c" * 64

        jp_view = _make_view(j_sha, layout="L_JP")
        tr_view = _make_view(t_sha, layout="L_JP")
        off_view = _make_view(g_sha, layout="L_G")

        # OFFICIAL_GLOBAL is protected
        c_off = installed.Candidate(p_leg, Path("Legacy_Global/storydata_1000001.unity3d"), ADV, "1000001", False, None, global_sha=g_sha)
        self.assertEqual(global_reference.classify_provenance(c_off, off_view, jp_view), global_reference.PROVENANCE_OFFICIAL_GLOBAL)
        self.assertTrue(global_reference.protect(c_off, g_sha, j_sha, view=off_view, jp=jp_view))

        # Auto/Misora JP-layout overlap is JP_TRANSLATION and unlocked (BUG-05)
        c_ov = installed.Candidate(p_auto, Path("Auto/Misora/storydata_1000001.unity3d"), ADV, "1000001", False, None, global_sha=g_sha)
        self.assertEqual(global_reference.classify_provenance(c_ov, tr_view, jp_view), global_reference.PROVENANCE_JP_TRANSLATION)
        self.assertFalse(global_reference.protect(c_ov, t_sha, j_sha, view=tr_view, jp=jp_view))

        # Uncatalogued translated LipSync is unlocked (BUG-21)
        c_lip = installed.Candidate(p_lip, Path("Auto/Misora/lipsyncothers_1000001.unity3d"), LIPSYNC, "1000001", False, None, global_sha="")
        self.assertEqual(global_reference.classify_provenance(c_lip, tr_view, jp_view), global_reference.PROVENANCE_UNCATALOGUED)
        self.assertFalse(global_reference.protect(c_lip, t_sha, j_sha, view=tr_view, jp=jp_view))

    def test_benign_cygames_quirks_filtered(self) -> None:
        self.assertTrue(installed.is_benign_cygames_quirk("Uncertain legacy narration / SHAKE_TEXT at 12"))
        self.assertTrue(installed.is_benign_cygames_quirk("Unbound VO before 40: ['vo_adv_1']"))
        self.assertTrue(installed.is_benign_cygames_quirk("Multiple VO at PRINT 7: ['a', 'b']"))
        self.assertFalse(installed.is_benign_cygames_quirk("Unknown command 999 at 5"))
        view = _make_view("a" * 64, warnings=("Unbound VO before 40: ['x']", "Unknown command 999 at 5"))
        self.assertEqual(installed.structural_warnings(view), ("Unknown command 999 at 5",))

    def test_language_classifier_loanwords_short_en_and_neutral_symbols(self) -> None:
        self.assertEqual(repair_plan.language("..."), "format")
        self.assertEqual(repair_plan.language("!?"), "format")
        self.assertEqual(repair_plan.language("Huh?"), "EN")
        self.assertEqual(repair_plan.language("Sure!"), "EN")
        self.assertEqual(repair_plan.language("Master!"), "EN")
        self.assertEqual(repair_plan.language("Café"), "EN")
        self.assertEqual(repair_plan.language("OKです！"), "mixed")
        self.assertEqual(repair_plan.language("こんにちは"), "JP")

    def test_duplicate_group_resolve_and_undo_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            tl = tmp / "tl"
            res = tl / config._RESOURCES
            auto_dir = res / "Auto" / "Misora"
            leg_dir = res / "Legacy_Global"
            auto_dir.mkdir(parents=True)
            leg_dir.mkdir(parents=True)
            work = tmp / "work"
            backups = tmp / "backups"
            work.mkdir()
            backups.mkdir()
            paths = config.WorkflowPaths(translation_root=tl, work_dir=work)
            audit = integrity.Audit(paths, config_path=tmp / "misora_config.json", backup_dir=backups, progress=lambda _m: None)

            raw = b"UnityFS\x00DUPLICATE_ROUNDTRIP_PAYLOAD"
            p1 = auto_dir / "storydata_1000001.unity3d"
            p2 = leg_dir / "storydata_1000001.unity3d"
            p1.write_bytes(raw)
            p2.write_bytes(raw)
            sha = worker.digest(raw)
            c1 = installed.Candidate(p1, Path("Auto/Misora/storydata_1000001.unity3d"), ADV, "1000001", True, None, (p2,))
            c2 = installed.Candidate(p2, Path("Legacy_Global/storydata_1000001.unity3d"), ADV, "1000001", True, None, (p1,))
            r1 = integrity.Health(c1, "DUPLICATE_CONFLICT", sha, len(raw), "", None, "", protected=True)
            r2 = integrity.Health(c2, "DUPLICATE_CONFLICT", sha, len(raw), "", None, "", protected=True)

            groups = dups.group_duplicates((r1, r2))
            self.assertEqual(len(groups), 1)
            self.assertEqual(groups[0].pattern, dups.PATTERN_BYTE_IDENTICAL)
            receipt = dups.resolve_duplicate_group(audit, groups[0], groups[0].recommended_keep)
            self.assertTrue(p1.exists())
            self.assertFalse(p2.exists())
            dups.undo_duplicate_resolution(audit, receipt)
            self.assertTrue(p2.exists())
            self.assertEqual(p2.read_bytes(), raw)

    def test_repair_state_failsoft_and_case_insensitive_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            tl = tmp / "tl"
            res = tl / config._RESOURCES
            res.mkdir(parents=True)
            work = tmp / "work"
            backups = tmp / "backups"
            work.mkdir()
            backups.mkdir()
            state_dir = work / ".local"
            jdir = repair_state.folder(state_dir, res)
            jdir.mkdir(parents=True, exist_ok=True)
            rec = dict(
                key="adv/1000002",
                root=str(res).lower(),
                path=str(res / "storydata_1000002.unity3d"),
                relative="storydata_1000002.unity3d",
                family="adv",
                sid="1000002",
                phase="Pending",
                action="Translate",
            )
            rec["checksum"] = worker.digest(worker.encode(rec))
            (jdir / "adv_1000002.json").write_bytes(worker.encode(rec))
            (jdir / "adv_9999999.json").write_text("{CORRUPT", encoding="utf-8")

            summary = repair_state.summarize_jobs(state_dir, res)
            self.assertEqual(summary.pending, 1)
            self.assertEqual(len(summary.warnings), 1)

    def test_triage_entry_single_bucket_and_html_csp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            tl = tmp / "tl"
            res = tl / config._RESOURCES
            res.mkdir(parents=True)
            work = tmp / "work"
            backups = tmp / "backups"
            work.mkdir()
            backups.mkdir()
            paths = config.WorkflowPaths(translation_root=tl, work_dir=work)
            audit = integrity.Audit(paths, config_path=tmp / "misora_config.json", backup_dir=backups, progress=lambda _m: None)

            p = res / "storydata_1000001.unity3d"
            p.write_bytes(b"UnityFS\x00OK")
            cand = installed.Candidate(p, Path("storydata_1000001.unity3d"), ADV, "1000001", False, None, global_sha="a" * 64)
            en_slot = installed.Slot("0:1:dialogue", "dialogue", "Hello there!", 0, 1, 1)
            v_ok = _make_view("a" * 64, layout="L_G", slots=(en_slot,))
            row = integrity.Health(cand, "GLOBAL_OK", "a" * 64, 10, "", None, "", protected=True, provenance="OFFICIAL_GLOBAL")
            session = rs.Session(audit, [row], dict(families=None, ids=None, sync_cdn=False), auto=False, views={str(p): (v_ok, None)})
            self.assertEqual(sum(session.bucket_counts.values()), 1)
            self.assertEqual(session.bucket_counts[rs.BUCKET_HEALTHY], 1)
            html = session.report.read_text(encoding="utf-8")
            self.assertIn("Content-Security-Policy", html)
            self.assertIn("nonce-", html)
            self.assertEqual(html.count("<pre"), 0)

    def test_v1612_edge_break_unwrap_and_legacy_journal(self) -> None:
        from core import repair_duplicates, repair_state, story_parallel, story_progress
        import io

        # Leading/trailing native breaks are preserved while inner wrapped breaks are unwrapped.
        orig = "\nこんにちは、世界！"
        cur = "\nHello,\nworld!"
        planned, did_unwrap, did_ill, skip = integrity._plan_slot_unwrap(
            cur, orig, brk="\n", is_continuation=False, flatten_all=False, fix_illegal_breaks=True,
        )
        self.assertTrue(did_unwrap)
        self.assertFalse(did_ill)
        self.assertFalse(skip)
        self.assertEqual(planned, "\nHello, world!")

        # Default CPU cap supports up to 24 logical cores.
        self.assertEqual(story_parallel.DEFAULT_CPU_CAP, 24)

        # Dynamic folder-pair duplicate pattern is defined.
        self.assertEqual(repair_duplicates.PATTERN_FOLDER_PAIR, "FOLDER_PAIR")

        # Legacy global-repair-3.1 is accepted for backward compatibility.
        self.assertIn("global-repair-3.1", repair_state._COMPAT_RULES)

        # ProgressBar emits zero newlines during live single-line redraws.
        buf = io.StringIO()
        buf.isatty = lambda: True  # type: ignore[method-assign]
        bar = story_progress.ProgressBar(10, "Job\nLine2", stream=buf, min_interval=0.0)
        bar._vt = True
        bar.advance(5, detail="test\r\nitem")
        self.assertNotIn("\n", buf.getvalue())
        bar.close()

    def test_try_base_l_translate_clears_stale_review(self) -> None:
        from types import SimpleNamespace
        from core import repair_plan
        from core.story_family import LIPSYNC

        jp_slot = installed.Slot("0:0:lipsync", "lipsync", "こんにちは", 0, 0, 0)
        v_local = _make_view("1" * 64, layout="L_A", slots=(jp_slot,))
        v_jp = _make_view("2" * 64, layout="L_A", slots=(jp_slot,))
        src = installed.Source(Path("cdn.unity3d"), "10072000", "abc", (1, 1, 1, 1), True)
        cand = installed.Candidate(
            Path("lipsyncothers_lipsync_love_1033.unity3d"),
            Path("Legacy_Global/lipsync_love/lipsyncothers_lipsync_love_1033.unity3d"),
            LIPSYNC,
            "love_1033",
            False,
            src,
            global_sha="1" * 64,
        )
        row = integrity.Health(cand, "REVIEW", "1" * 64, 10, "", "2" * 64, "")
        d = repair_plan.Decision(row, local=v_local, jp=v_jp, review=b'{"stale":true}')
        audit = SimpleNamespace(read_only=False)
        self.assertTrue(repair_plan._try_base_l_translate(d, audit, row, cand))
        self.assertEqual(d.action, "Translate")
        self.assertEqual(d.base, "L")
        self.assertEqual(d.review, b"")

    def test_v1613_story_packet_build_selected_no_nameerror(self) -> None:
        from types import MappingProxyType, SimpleNamespace
        from core import story_packet
        from core.glossary_v4.catalog import DOMAINS, Snapshot
        from core.lipsync_others import LipSyncOthersDocument
        from core.story_ast import Record, StoryDocument
        from core.story_family import ADV, LIPSYNC

        glossary = Snapshot(
            "0" * 64,
            MappingProxyType({}),
            MappingProxyType({d: () for d in DOMAINS}),
            MappingProxyType({}),
            (),
            MappingProxyType({"guardrails": MappingProxyType({"forbidden_rhs_patterns": ()})}),
            MappingProxyType({}),
        )
        # ADV repair packet with META title + numeric cmd 0 arg
        adv_doc = StoryDocument([
            Record(0, "title", ["1001001"]),
            Record(0, "title", ["Episode One"]),
            Record(6, "print", ["Pecorine", "こんにちは"]),
        ])
        loaded_adv = SimpleNamespace(
            doc=adv_doc,
            family=ADV,
            sid="1001001",
            asset_name="storydata_1001001",
            asset_path_id=1,
            fingerprint=SimpleNamespace(sha256="a" * 64),
        )
        _b, _f, _s, pkt = story_packet.build(loaded_adv, glossary, None, selected={(2, 1, 0)})
        self.assertEqual(pkt.get("context_meta"), {"title": "Episode One"})

        # LipSync repair packet (must not access doc.records)
        ls_doc = LipSyncOthersDocument.from_typetree(
            {"m_Name": "lipsync_love_1033", "recordList": [{"lines": "こんにちは", "is_enable": 1, "voice_id": "vo_1"}]}
        )
        loaded_ls = SimpleNamespace(
            doc=ls_doc,
            family=LIPSYNC,
            sid="love_1033",
            asset_name="lipsyncothers_lipsync_love_1033",
            asset_path_id=2,
            fingerprint=SimpleNamespace(sha256="b" * 64),
        )
        _b2, _f2, _s2, pkt2 = story_packet.build(loaded_ls, glossary, None, selected={(0, 0, 0)})
        self.assertNotIn("context_meta", pkt2)
        self.assertEqual(len(pkt2["lines"]), 1)

    def test_v1613_story_reset_readonly_web_cache_and_toctou(self) -> None:
        import os
        import stat
        from core import story_reset

        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            tl = tmp / "tl"
            res = tl / config._RESOURCES
            (res / config.DEFAULT_OUTPUT_SUBDIR).mkdir(parents=True)
            work = tmp / "work"
            git_obj = work / ".local" / "web_cache" / "repo.git" / "objects" / "00" / "abc123"
            git_obj.parent.mkdir(parents=True)
            git_obj.write_bytes(b"git-loose-object")
            os.chmod(git_obj, stat.S_IREAD)
            try:
                paths = config.WorkflowPaths(translation_root=tl, work_dir=work)
                plan = story_reset.preview_reset(paths, "all", include_remote=False)
                self.assertIn(git_obj, plan.paths)

                # TOCTOU guard must still detect file mutation between preview and execute.
                extra = work / ".local" / "web_cache" / "repo.git" / "objects" / "00" / "new_file"
                extra.write_bytes(b"surprise")
                with self.assertRaisesRegex(ValueError, "targets changed"):
                    story_reset.execute_reset(paths, plan)
                extra.unlink()

                # Fresh preview + execute cleanly removes read-only Windows Git objects.
                plan2 = story_reset.preview_reset(paths, "all", include_remote=False)
                story_reset.execute_reset(paths, plan2)
                self.assertFalse(git_obj.exists())
                self.assertFalse((work / ".local" / "web_cache").exists())
            finally:
                if git_obj.exists():
                    os.chmod(git_obj, stat.S_IWRITE | stat.S_IREAD)

    def test_v1614_repair_partition_batches_and_dashboard_cards(self) -> None:
        from types import SimpleNamespace
        from core import repair_story, repair_state

        # 44 synthetic episodes (~1,200 tok / 18 slots each -> ~53k tok / 792 slots) must split into >=2 hybrid batches.
        prepared = [
            ({"key": f"lipsync/love_{1000 + i}"}, f"lipsync_love_{1000 + i}", b"{}", {}, 1200, 18)
            for i in range(44)
        ]
        paths = config.WorkflowPaths(hybrid_batch_tokens=45000, zip_batch_tokens=45000, web_batch_tokens=45000)
        chunks = repair_story._partition_batches(prepared, "hybrid", paths)
        self.assertGreaterEqual(len(chunks), 2)
        self.assertEqual(sum(len(c) for c in chunks), 44)
        for ch in chunks:
            self.assertLessEqual(config.BATCH_OVERHEAD_TOKENS + sum(e[4] for e in ch), 45000)
            self.assertLessEqual(sum(e[5] for e in ch), config.DEFAULT_WEB_MAX_SLOTS)

        # Agent mode stays a single batch.
        self.assertEqual(len(repair_story._partition_batches(prepared, "agent", paths)), 1)

        # Multi-batch dashboard_views renders one card per batch (b01, b02) cleanly.
        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            tl = tmp / "tl"
            res = tl / config._RESOURCES
            res.mkdir(parents=True)
            work = tmp / "work"
            work.mkdir()
            audit = SimpleNamespace(state=work / ".local", resources=res, paths=config.WorkflowPaths(translation_root=tl, work_dir=work))
            for bid, sid in (("b01", "love_1016"), ("b02", "love_1050")):
                rec = dict(
                    key=f"lipsync/{sid}",
                    root=str(res),
                    path=str(res / f"lipsyncothers_lipsync_{sid}.unity3d"),
                    relative=f"lipsyncothers_lipsync_{sid}.unity3d",
                    family="lipsync",
                    sid=sid,
                    config=str(tmp / "cfg.json"),
                    rules=repair_state.RULES,
                    phase="Running",
                    action="Translate",
                    base="L",
                    binding="b" * 64,
                    parts={"0:0": {"text": "あ"}},
                    accepted={},
                    attempt={"run": "20270102-1234567890", "batch": bid, "fid": f"lipsync_{sid}", "via": "hybrid", "est_tokens": 10000, "slots": 18, "destination": str(work / "RepairJobs" / "20270102-1234567890" / bid)},
                )
                repair_state.save(audit, rec)
            views = repair_story.dashboard_views(audit.paths)
            self.assertEqual(len(views), 1)
            self.assertEqual([b["id"] for b in views[0]["batches"]], ["b01", "b02"])

            # open_repair_dashboard renders unified HTML cleanly without opening browser when enabled=False.
            dash = repair_story.open_repair_dashboard(audit.paths, enabled=False)
            self.assertIsNotNone(dash)
            self.assertTrue(dash.is_file())
            html = dash.read_text(encoding="utf-8")
            self.assertIn("b01", html)
            self.assertIn("b02", html)

    def test_v1614_manage_active_jobs_returns_mutated_sids(self) -> None:
        from unittest import mock
        from core import repair_session as rs, repair_state

        with tempfile.TemporaryDirectory() as tmp_s:
            tmp = Path(tmp_s)
            tl = tmp / "tl"
            res = tl / config._RESOURCES
            res.mkdir(parents=True)
            work = tmp / "work"
            backups = tmp / "backups"
            work.mkdir()
            backups.mkdir()
            paths = config.WorkflowPaths(translation_root=tl, work_dir=work)
            audit = integrity.Audit(paths, config_path=tmp / "cfg.json", backup_dir=backups, progress=lambda _m: None)
            rec = dict(
                key="lipsync/love_1016",
                root=str(res),
                path=str(res / "lipsyncothers_lipsync_love_1016.unity3d"),
                relative="lipsyncothers_lipsync_love_1016.unity3d",
                family="lipsync",
                sid="love_1016",
                config=str(tmp / "cfg.json"),
                rules=repair_state.RULES,
                phase="Running",
                action="Translate",
                base="L",
                parts={"0:0": {"text": "あ"}},
                accepted={},
            )
            repair_state.save(audit, rec)

            def fake_collect(_audit, r, _cache):
                r["phase"] = "Installed"
                repair_state.save(_audit, r)

            picks = iter([(rs.COLLECT, ["lipsync/love_1016"]), None])
            with (
                mock.patch("core.repair_session.repair_story.collect", side_effect=fake_collect),
                mock.patch("builtins.input", side_effect=["a", "y"]),
            ):
                mutated = rs.manage_active_jobs_cli(audit, lambda _t, _o: next(picks), return_mutated=True, launch=False)
            self.assertEqual(mutated, {("lipsync", "love_1016")})


if __name__ == "__main__":
    unittest.main()
