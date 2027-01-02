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


if __name__ == "__main__":
    unittest.main()
