"""Focused tests for Misora Story CLI Phase 1-4 overhaul & Glossary v4 expansion guards."""
from __future__ import annotations

import hashlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from core import (
    bundle_integrity,
    installed_bundles,
    lipsync_others,
    story_apply,
    story_config,
    story_dashboard,
    story_kyouka,
    story_launcher,
    story_packet,
    story_progress,
    story_resilience,
    story_worker,
    story_workflow,
)
from core.glossary_v4 import Assignment, load as load_glossary
from core.glossary_v4.catalog import export_snapshot_bundle, load_snapshot_bundle
from core.story_ast import Record, StoryDocument
from core.story_family import ADV


def _make_doc(specs):
    doc = StoryDocument()
    doc.records = [
        Record(cid, "print" if cid == 6 else "tag" if cid == 7 else str(cid), list(args))
        for cid, args in specs
    ]
    doc._rebuild_boxes()
    return doc


def _fake_loaded(doc, *, raw=b"bundle-bytes", asset_name="storydata_1000001", path_id="100"):
    from types import SimpleNamespace
    return SimpleNamespace(
        doc=doc,
        env=None,
        text_asset_obj=None,
        asset_name=asset_name,
        asset_path_id=path_id,
        raw_script_bytes=raw,
        raw_script_sha256=hashlib.sha256(raw).hexdigest(),
        fingerprint=SimpleNamespace(size=len(raw), mtime_ns=1, sha256=hashlib.sha256(raw).hexdigest()),
    )


def _write_expanded_v4_glossary(root: Path, *, updated_at="2026-12-29") -> Path:
    gloss = root / "docs" / "glossary"
    gloss.mkdir(parents=True, exist_ok=True)
    files = {
        "characters": "characters.json",
        "nicknames": "nicknames.json",
        "guilds": "guilds.json",
        "locations": "locations.json",
        "terms": "terms.json",
        "variants": "variants.json",
        "units": "units.json",
        "rules": "rules.json",
        "honorifics": "honorifics.json",
    }
    (gloss / "manifest.json").write_text(
        json.dumps({"schema_version": 4, "files": files}, ensure_ascii=False),
        encoding="utf-8",
    )
    characters = [
        {
            "id": 1001, "category": "character", "jp": "ヒヨリ", "en": "Hiyori",
            "gender": "F", "pronoun": "she", "gender_status": "verified", "mode": "auto",
            "voice": {
                "key": "hiyori", "first_person_jp": ["あたし"], "speech_markers_jp": ["～だよ"],
                "calls_yuuki": "Kishi-kun", "tone": "Bright", "tl_guidance": "Energetic tone.",
            },
        },
        {
            "id": 1002, "category": "character", "jp": "ヨリ", "en": "Yori",
            "gender": "F", "pronoun": "she", "gender_status": "verified", "mode": "auto",
        },
        {
            "id": 1003, "category": "character", "entity_id": 1002, "surface_role": "alias",
            "subtype": "real_world_given_name", "jp": "より", "en": "Yori",
            "mode": "prompt_only", "notes": "Common particle collision",
        },
        {
            "id": 1195, "category": "character", "subtype": "npc_name", "jp": "モーラ", "en": "Mora",
            "gender": "F", "pronoun": "she", "gender_status": "unverified", "mode": "prompt_only",
            "notes": "Appears in: Event 'Magical Girls' (Ep. 1-6). Minor mascot.",
        },
        {
            "id": 1196, "category": "character", "subtype": "npc_name", "jp": "マリア", "en": "Maria",
            "gender": "F", "pronoun": "she", "gender_status": "unverified", "mode": "prompt_only",
            "notes": "Appears in: Event 'Sacred Academy' (Opening-Ending).",
            "voice": {
                "key": "maria_npc", "first_person_jp": ["私"], "speech_markers_jp": [],
                "calls_yuuki": "you", "tone": "Stern", "tl_guidance": "Formal speech.",
            },
        },
    ]
    nicknames = [
        {"id": 2001, "category": "nickname", "entity_id": 1001, "surface_role": "nickname",
         "subtype": "nickname", "jp": "ひよちゃん", "en": "Hiyo-chan", "mode": "prompt_only"},
    ]
    guilds = [{"id": 3001, "category": "guild", "jp": "トゥインクルウィッシュ", "en": "Twinkle Wish", "mode": "prompt_only"}]
    locations = [{"id": 4001, "category": "term", "subtype": "location", "jp": "エルピス島", "en": "Elpis Island", "mode": "prompt_only"}]
    terms = [{"id": 4005, "category": "term", "jp": "魔物", "en": "Monsters", "mode": "prompt_only"}]
    variants = [{"id": 5001, "category": "variant", "jp": "ニューイヤー", "en": "New Year", "mode": "scoped"}]
    units = {"references": {"100101": 1001}, "exceptions": {}}
    rules = {
        "meta": {
            "role": "canonical",
            "updated_at": updated_at,
            "policy": {},
            "id_ranges": {
                "character": [1001, 1999], "nickname_or_title": [2001, 2999],
                "guild": [3001, 3999], "term_or_location": [4001, 4999], "variant": [5001, 5999],
            },
            "placeholder": {
                "template": "[[G_{tag}_{id}]]",
                "slotted_template": "[[G_{tag}_{id}:{slot}]]",
                "regex": r"\[\[G_(F|M|PL|IT|U)_(\d{4,})(?::([a-z0-9_]+))?\]\]",
                "leak_regex": r"\[\[[Gg]_[^\]]*\]\]|\[\[[Gg]_|(?<![A-Za-z0-9_])[Gg]_[A-Za-z]+_\d{4,}(?::[A-Za-z0-9_]+)?(?![A-Za-z0-9_])",
                "tags": ["F", "M", "PL", "IT", "U"],
            },
        },
        "guardrails": {
            "forbidden_rhs_patterns": [{"id": "TL_NOTE_LEAK", "pattern": r"\bTL\s*Note\s*:", "reason": "no notes"}],
            "protected_contexts": ["Homonym NPCs: マリア, アリス, ジャック, ハナ — verify per-story identity"],
        },
    }
    honorifics = {
        "policy": "standard",
        "suffixes": [{"slot": "chan", "jp": ["ちゃん"], "en": "-chan"}],
        "suffix_lexeme_excludes": [],
        "standalone_or_kinship": [],
    }
    for key, obj in (
        ("characters", characters), ("nicknames", nicknames), ("guilds", guilds),
        ("locations", locations), ("terms", terms), ("variants", variants),
        ("units", units), ("rules", rules), ("honorifics", honorifics),
    ):
        (gloss / files[key]).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return gloss


class _FakeTTY(io.StringIO):
    def __init__(self, encoding="utf-8"):
        super().__init__()
        self._encoding = encoding

    @property
    def encoding(self):
        return self._encoding

    def isatty(self):
        return True


class StoryProgressTests(unittest.TestCase):
    def test_progress_bar_tty_ascii_fallback_and_non_tty_silence(self):
        tty = _FakeTTY("utf-8")
        with story_progress.ProgressBar(10, "Scanning", stream=tty, min_interval=0.01) as bar:
            time.sleep(0.02)
            bar.advance(5, detail="storydata_1001001")
        out = tty.getvalue()
        self.assertIn("50%", out)
        self.assertIn("Scanning", out)
        self.assertIn("storydata_1001001", out)

        ascii_tty = _FakeTTY("ascii")
        bar_ascii = story_progress.ProgressBar(4, "Sync", stream=ascii_tty, min_interval=0.01)
        line = bar_ascii.format_line(width=80)
        line.encode("ascii")  # must not raise UnicodeEncodeError
        self.assertIn("[", line)

        plain = io.StringIO()
        with story_progress.ProgressBar(5, "Quiet", stream=plain) as bar:
            bar.advance(5)
        self.assertEqual(plain.getvalue(), "")

    def test_spinner_clears_line_on_interrupt(self):
        tty = _FakeTTY("utf-8")
        with self.assertRaises(KeyboardInterrupt):
            with story_progress.Spinner("Waiting", timeout=5, stream=tty) as sp:
                sp.tick("tick1", force=True)
                raise KeyboardInterrupt
        self.assertTrue(tty.getvalue().endswith("\r"))


class StoryResilienceTests(unittest.TestCase):
    def test_offline_drive_short_circuits_without_lstat(self):
        if os.name != "nt":
            self.skipTest("Windows drive letter check")
        with mock.patch.object(story_resilience, "_get_logical_drives_mask", return_value=0b1100):  # C:, D: only
            with mock.patch("core.story_resilience.os.lstat") as lstat:
                t0 = time.monotonic()
                health = story_resilience.probe_path_health(Path(r"Z:\CDN"))
                elapsed = time.monotonic() - t0
                lstat.assert_not_called()
        self.assertEqual(health.status, "DRIVE_OFFLINE")
        self.assertLess(elapsed, 0.1)

    def test_stalling_disk_times_out_cleanly(self):
        def slow_lstat(_p):
            time.sleep(2.0)
            raise OSError("slow")

        with mock.patch.object(story_resilience, "is_drive_mounted", return_value=True), \
             mock.patch("core.story_resilience.assert_no_reparse_in_path", side_effect=lambda p, **_: Path(p)), \
             mock.patch("core.story_resilience.os.lstat", side_effect=slow_lstat):
            t0 = time.monotonic()
            health = story_resilience.probe_path_health(Path(__file__).parent, timeout=0.15)
            elapsed = time.monotonic() - t0
        self.assertEqual(health.status, "IO_TIMEOUT")
        self.assertLess(elapsed, 0.8)

    def test_master_db_health_and_truth_version(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "master.db"
            conn = sqlite3.connect(db)
            conn.execute("CREATE TABLE meta (key TEXT, value TEXT)")
            conn.execute("INSERT INTO meta VALUES ('truth_version', '10066800')")
            conn.commit()
            conn.close()
            health = story_resilience.inspect_master_db_health(db)
            self.assertTrue(health.ok)
            self.assertEqual(health.extra.get("truth_version"), "10066800")

            bad = Path(td) / "bad.db"
            bad.write_bytes(b"not a sqlite file at all")
            self.assertEqual(story_resilience.inspect_master_db_health(bad).status, "CORRUPT")

    def test_win32_lock_fails_immediately_with_pid(self):
        with tempfile.TemporaryDirectory() as td:
            state = Path(td)
            code = (
                "import sys, time; from pathlib import Path; from core.story_config import lock; "
                "p = Path(sys.argv[1]); "
                "\nwith lock(p, action='holder'):\n print('LOCKED', flush=True); time.sleep(5)"
            )
            proc = subprocess.Popen(
                [sys.executable, "-B", "-c", code, str(state)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            try:
                self.assertEqual(proc.stdout.readline().strip(), "LOCKED")
                t0 = time.monotonic()
                with self.assertRaises(PermissionError) as ctx:
                    with story_config.lock(state, action="contender"):
                        pass
                elapsed = time.monotonic() - t0
                self.assertLess(elapsed, 0.8)
                self.assertIn(str(proc.pid), str(ctx.exception))
            finally:
                proc.terminate()
                proc.wait(timeout=3)

    def test_lipsync_preflight_rejects_garbage_and_zero_byte(self):
        with tempfile.TemporaryDirectory() as td:
            zero = Path(td) / "lipsyncothers_lipsync_love_1001.unity3d"
            zero.write_bytes(b"")
            res = lipsync_others.inspect_lipsync_bundle(zero)
            self.assertEqual(res.status, lipsync_others.INSPECT_ERROR)
            self.assertIn("zero-byte", res.message)

            html = Path(td) / "lipsyncothers_lipsync_love_1002.unity3d"
            html.write_bytes(b"<html>403 Forbidden</html>")
            res2 = lipsync_others.inspect_lipsync_bundle(html)
            self.assertEqual(res2.status, lipsync_others.INSPECT_ERROR)
            self.assertIn("invalid Unity bundle header", res2.message)

    def test_audit_parallel_timeout_does_not_deadlock(self):
        with tempfile.TemporaryDirectory() as td:
            tl = Path(td) / "tl"
            res = tl / "src" / "BepInEx" / "Translation" / "en" / "RedirectedResources"
            res.mkdir(parents=True)
            work = Path(td) / "work"
            paths = story_config.WorkflowPaths(translation_root=tl, work_dir=work)
            audit = installed_bundles.Audit(paths, progress=lambda *_: None, workers=2, item_timeout=0.15)
            items = [
                installed_bundles.Candidate(res / f"storydata_100000{i}.unity3d", Path(f"storydata_100000{i}.unity3d"),
                                            ADV, f"100000{i}", False, None)
                for i in (1, 2)
            ]

            def slow_first(item):
                if item.sid == "1000001":
                    time.sleep(3.0)
                return bundle_integrity.Health(item, "OK", "a" * 64, 1, "", None, "", ())

            t0 = time.monotonic()
            out = list(audit.parallel(
                items, slow_first,
                timeout_factory=lambda item, exc: bundle_integrity.Health(item, "CORRUPT", "", 0, str(exc), None, "", ()),
            ))
            self.assertLess(time.monotonic() - t0, 1.0)
            self.assertEqual([r.status for r in out], ["CORRUPT", "OK"])
            self.assertIn("PARSE_TIMEOUT", out[0].reason)

    def test_kyouka_streaming_popen_timeout_and_stdout_cap(self):
        with tempfile.TemporaryDirectory() as td:
            kroot = Path(td)
            (kroot / "kyouka_asset_explorer.py").write_text(
                "import sys, time\n"
                "if '--hang' in sys.argv: time.sleep(10)\n"
                "if '--flood' in sys.argv: sys.stdout.buffer.write(b'x' * (33 * 1024 * 1024)); sys.stdout.flush()\n",
                encoding="utf-8",
            )
            env = {**os.environ, "PYTHONUTF8": "1"}
            with self.assertRaisesRegex(ValueError, "exceeds 32 MiB"):
                story_kyouka._run_kyouka_streaming(
                    [sys.executable, "-B", str(kroot / "kyouka_asset_explorer.py"), "--flood"],
                    cwd=str(kroot), env=env, timeout=5,
                )


class GlossaryV4ExpansionAdaptationTests(unittest.TestCase):
    def test_real_world_given_name_homonym_npc_and_zero_notes_leak(self):
        with tempfile.TemporaryDirectory() as td:
            gloss_dir = _write_expanded_v4_glossary(Path(td))
            snap = load_glossary(gloss_dir)
            doc = _make_doc([
                (6, ["ヒヨリ", "前より強くなったよ"]),
                (6, ["ヒヨリ", "また明日ね"]),
                (6, ["マリア", "こんにちは"]),
                (6, ["モーラ", "やあ！"]),
            ])
            binding, addresses, state, packet = story_packet.build(_fake_loaded(doc), snap, None)
            # 'より' prompt_only real_world_given_name must NOT leak into packet terms!
            encoded = json.dumps(packet, ensure_ascii=False)
            self.assertNotIn("Yori", encoded)
            self.assertNotIn("Appears in:", encoded)
            # Pure-masked label ヒヨリ auto-resolved + deduped across 2 boxes!
            hiyori_labels = [a for a in addresses if a["role"] == "label" and a.get("auto")]
            self.assertEqual(len(hiyori_labels), 1)
            self.assertEqual(hiyori_labels[0]["rows"], [0, 1])
            self.assertEqual(hiyori_labels[0]["auto"]["0"], "Hiyori")
            # Minor NPC モーラ has no voice -> zero 'missing guidance' gap flag!
            a = Assignment(snap)
            a.add("1", "やあ！", speaker=1195, context="dialogue")
            self.assertEqual(a.gaps, {})
            self.assertNotIn(1195, json.loads(a.payload()).get("speakers", {}))
            # Homonym NPC マリア must NOT auto-attach voice across stories!
            decisions = [d for addr in addresses for d in addr.get("decisions", {}).values()]
            maria_dec = next(d for d in decisions if "Homonym NPC" in d["decision"].get("review_reason", ""))
            self.assertNotIn("speaker", maria_dec["decision"])

    def test_snapshot_bundle_export_and_verify(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gloss_dir = _write_expanded_v4_glossary(root)
            digest, blob = export_snapshot_bundle(gloss_dir)
            snap_file = root / f"{digest}.json"
            snap_file.write_bytes(blob)
            # Modify live glossary; snapshot must still verify cleanly!
            _write_expanded_v4_glossary(root, updated_at="2026-12-30")
            loaded = load_snapshot_bundle(snap_file, expected_digest=digest)
            self.assertEqual(loaded.digest, digest)
            self.assertEqual(loaded.rules["meta"]["updated_at"], "2026-12-29")


class StoryWorkerAndDashboardTests(unittest.TestCase):
    def test_session_delta_context_and_compact_wire(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "job"
            (root / "packets").mkdir(parents=True)
            (root / "results").mkdir(parents=True)
            (root / "worker.py").write_bytes(Path(story_worker.__file__).read_bytes())
            lines = {
                str(i): {
                    "role": "dialogue",
                    "who": "ヒヨリ",
                    "speaker": 1001,
                    "text": f"台詞{i}番目 " + ("あ" * 45),
                }
                for i in range(1, 130)
            }
            packet = {
                "lines": lines,
                "speakers": {"1001": {"en": "Hiyori", "tone": "Bright"}},
                "tokens": {},
            }
            (root / "packets" / "1000001.json").write_bytes(story_worker.encode(packet))
            job = {
                "version": 4, "run": "20261229-abcdef0123", "family": "adv", "ids": ["1000001"],
                "hashes": {
                    "worker.py": story_worker.digest((root / "worker.py").read_bytes()),
                    "packets/1000001.json": story_worker.digest((root / "packets" / "1000001.json").read_bytes()),
                },
            }
            (root / "ASSIGNMENT.json").write_bytes(story_worker.encode(job))

            out1 = io.StringIO()
            with redirect_stdout(out1), mock.patch("sys.stderr", io.StringIO()):
                story_worker.run_worker(root)
            rows1 = [json.loads(ln) for ln in out1.getvalue().splitlines()]
            self.assertTrue(any(r[0] == "speakers" for r in rows1))
            batch1 = rows1[0][1]
            # Default role='dialogue' & redundant who omitted on compact wire line
            first_line = next(r[1] for r in rows1 if r[0] == "1")
            self.assertNotIn("role", first_line)
            self.assertNotIn("who", first_line)
            self.assertEqual(first_line["spk"], 1001)

            # Submit the actual first window slots; second window must NOT repeat speaker 1001!
            first_slots = [r[0] for r in rows1 if r[0].isdigit()]
            self.assertGreater(len(first_slots), 80)
            payload = {"batch": batch1, "t": {k: f"English line {k}." for k in first_slots}}
            out2 = io.StringIO()
            with redirect_stdout(out2), mock.patch("sys.stderr", io.StringIO()):
                story_worker.run_worker(root, payload)
            rows2 = [json.loads(ln) for ln in out2.getvalue().splitlines()]
            self.assertFalse(any(r[0] == "speakers" for r in rows2))

            # Fresh `worker.py batch` resets seen cache and re-emits speaker context!
            out3 = io.StringIO()
            with redirect_stdout(out3), mock.patch("sys.stderr", io.StringIO()):
                story_worker.run_worker(root)
            rows3 = [json.loads(ln) for ln in out3.getvalue().splitlines()]
            self.assertTrue(any(r[0] == "speakers" for r in rows3))

    def test_main_menu_and_multi_dashboard(self):
        html = story_dashboard.render_multi([{
            "run": "20261229-aaa1112223", "family": "ADV Story", "mode": "Agent",
            "path": r"D:\work\exchange\20261229-aaa1112223", "prompt": "Test prompt <safe>",
            "episodes": [{"id": "1000001"}], "batches": [], "dashboard_path": r"D:\dash.html",
        }])
        self.assertIn("Multi-Type Dispatch Summary", html)
        self.assertNotIn("<safe>", html)


if __name__ == "__main__":
    unittest.main()
