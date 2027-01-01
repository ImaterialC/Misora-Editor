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
    story_bundle,
    story_config,
    story_dashboard,
    story_dispatch,
    story_kyouka,
    story_launcher,
    story_packet,
    story_parallel,
    story_progress,
    story_resilience,
    story_web,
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
        from threading import Event

        with tempfile.TemporaryDirectory() as td:
            tl = Path(td) / "tl"
            res = tl / "src" / "BepInEx" / "Translation" / "en" / "RedirectedResources"
            res.mkdir(parents=True)
            work = Path(td) / "work"
            paths = story_config.WorkflowPaths(translation_root=tl, work_dir=work)
            items = [
                installed_bundles.Candidate(res / f"storydata_100000{i}.unity3d", Path(f"storydata_100000{i}.unity3d"),
                                            ADV, f"100000{i}", False, None)
                for i in (1, 2)
            ]

            # With one worker the second item is still pending when the first expires.
            for workers in (1, 2):
                with self.subTest(workers=workers):
                    audit = installed_bundles.Audit(paths, progress=lambda *_: None,
                                                    workers=workers, item_timeout=0.15)
                    release = Event()

                    def slow_first(item, gate=release):
                        if item.sid == "1000001":
                            gate.wait(3.0)
                        return bundle_integrity.Health(item, "OK", "a" * 64, 1, "", None, "", ())

                    t0 = time.monotonic()
                    try:
                        out = list(audit.parallel(
                            items, slow_first,
                            timeout_factory=lambda item, exc: bundle_integrity.Health(
                                item, "CORRUPT", "", 0, str(exc), None, "", ()),
                        ))
                    finally:
                        release.set()
                    self.assertLess(time.monotonic() - t0, 1.0)
                    self.assertEqual([r.item for r in out], items)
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
                for i in range(1, 520)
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
            "run": "20261229-aaa1112223", "family": "ADV Story", "mode": "Hybrid",
            "path": r"D:\work\exchange\20261229-aaa1112223", "prompt": "Test prompt <safe>",
            "episodes": [{"id": "1000001", "batch": "b01", "segment": "w01", "status": "Pending"}],
            "batches": [{
                "id": "b01", "count": 1, "first_id": "1000001", "last_id": "1000001",
                "folder": r"D:\work\exchange\r\b01", "agent_prompt": "Full batch agent",
                "segments": [{
                    "id": "w01", "batch": "b01", "segment_index": 1, "segment_total": 1,
                    "count": 1, "first_id": "1000001", "last_id": "1000001",
                    "agent_prompt": "Seg agent", "zip_prompt": "Seg zip", "web_prompt": "Seg mcp",
                    "zip": r"D:\work\zips\r\w01.zip",
                }],
            }],
            "dashboard_path": r"D:\latest_dashboard.html",
        }])
        self.assertIn("Unified Story Translation Dashboard", html)
        self.assertIn("Copy Full Batch Agent Prompt", html)
        self.assertIn("Copy Web AI ZIP Prompt", html)
        self.assertIn("Copy Web AI GitHub MCP Prompt", html)
        self.assertNotIn("<safe>", html)

    def test_nested_hybrid_segments_worker_and_collected_convergence(self):
        ids = [f"100100{i}" for i in range(1, 5)] + [f"100200{i}" for i in range(1, 5)]
        tok_map = {sid: 12000 for sid in ids}
        nested = story_dispatch.partition_nested_hybrid(
            ids, ADV, tok_map, agent_tokens=120000, segment_tokens=30000,
        )
        # 8 * 12k = 96k < 120k -> 1 large parent Agent batch b01, multiple nested segments w01..wK
        self.assertEqual(len(nested), 1)
        self.assertEqual(nested[0]["batch_id"], "b01")
        self.assertGreaterEqual(len(nested[0]["segments"]), 3)
        flat_seg_ids = [sid for s in nested[0]["segments"] for sid in s["ids"]]
        self.assertEqual(flat_seg_ids, sorted(ids))
        self.assertEqual([s["segment_id"] for s in nested[0]["segments"]],
                         [f"w{i:02d}" for i in range(1, len(nested[0]["segments"]) + 1)])

        # Worker --segment w01 + .collected_episodes.json convergence
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "packets").mkdir()
            (root / "results").mkdir()
            p1 = {"lines": {"1": {"role": "dialogue", "text": "おはよう"}},
                  "speakers": {}, "tokens": {}, "terms": {}, "term_rules": {}}
            p2 = {"lines": {"1": {"role": "dialogue", "text": "こんばんは"}},
                  "speakers": {}, "tokens": {}, "terms": {}, "term_rules": {}}
            raw1, raw2 = story_worker.encode(p1), story_worker.encode(p2)
            (root / "packets" / "1000001.json").write_bytes(raw1)
            (root / "packets" / "1000002.json").write_bytes(raw2)
            wbytes = Path(story_worker.__file__).read_bytes()
            agents = b"# rules\n"
            (root / "worker.py").write_bytes(wbytes)
            (root / "AGENTS.md").write_bytes(agents)
            job = {
                "version": 4, "run": "20261230-bbbb111122", "family": "adv",
                "ids": ["1000001", "1000002"],
                "segments": {"w01": ["1000001"], "w02": ["1000002"]},
                "hashes": {
                    "packets/1000001.json": story_worker.digest(raw1),
                    "packets/1000002.json": story_worker.digest(raw2),
                    "worker.py": story_worker.digest(wbytes),
                    "AGENTS.md": story_worker.digest(agents),
                },
            }
            (root / "ASSIGNMENT.json").write_bytes(story_worker.encode(job))

            # Run segment w02 ONLY -> receives 1000002, never touches 1000001
            out_seg = io.StringIO()
            with redirect_stdout(out_seg), mock.patch("sys.stderr", io.StringIO()):
                story_worker.run_worker(root, segment="w02")
            rows_seg = [json.loads(ln) for ln in out_seg.getvalue().splitlines()]
            self.assertTrue(any(r[0] == "batch" and r[2] == "1000002" for r in rows_seg))

            # Mark 1000001 collected in .collected_episodes.json -> full batch skips 1000001 -> jumps to 1000002
            story_worker.save(root / story_worker.COLLECTED_EPISODES_FILE,
                              {"version": 1, "collected_ids": ["1000001"]})
            out_conv = io.StringIO()
            err_conv = io.StringIO()
            with redirect_stdout(out_conv), mock.patch("sys.stderr", err_conv):
                story_worker.run_worker(root)
            rows_conv = [json.loads(ln) for ln in out_conv.getvalue().splitlines()]
            self.assertTrue(any(r[0] == "batch" and r[2] == "1000002" for r in rows_conv))
            self.assertIn("collected=1", err_conv.getvalue())

    def test_github_mcp_prompt_and_direct_api_board(self):
        prompt = story_dispatch._web_prompt(
            story_dispatch.PROMPT, "ImaterialC/Misora-Board", "Misora/20261230-aaaa111122/w01",
            "misora/20261230-aaaa111122/w01", zip_name="w01.zip", pub_sha="a" * 40,
        )
        self.assertTrue(prompt.startswith("@GitHub MCP Server"))
        self.assertIn("push_files", prompt)
        self.assertIn("directly to main", prompt)
        self.assertIn("w01.zip", prompt)
        self.assertIn("PERSONA MANDATE", prompt)

        # Direct GitHub REST API board publish & collect (zero local clone)
        calls = []
        fake_head = "1" * 40
        fake_tree = "2" * 40
        fake_commit = "3" * 40
        stored_blobs = {}

        def fake_request(self_b, endpoint="", *, query=None, method="GET", data=None):
            calls.append((method, endpoint))
            if method == "GET" and endpoint == "/git/ref/heads/main":
                return {"object": {"sha": fake_head}}
            if method == "GET" and endpoint.startswith("/git/commits/"):
                return {"tree": {"sha": fake_tree}}
            if method == "POST" and endpoint == "/git/blobs":
                sha = hashlib.sha1(data["content"].encode()).hexdigest()
                stored_blobs[sha] = data["content"]
                return {"sha": sha}
            if method == "POST" and endpoint == "/git/trees":
                return {"sha": "4" * 40}
            if method == "POST" and endpoint == "/git/commits":
                return {"sha": fake_commit}
            if method == "PATCH" and endpoint == "/git/refs/heads/main":
                return {"object": {"sha": fake_commit}}
            if method == "GET" and endpoint.startswith("/git/trees/"):
                return {"truncated": False, "tree": [
                    {"path": "Misora/r1/w01/results/1000001.txt", "type": "blob",
                     "mode": "100644", "sha": "5" * 40, "size": 12},
                ]}
            if method == "GET" and endpoint == "/git/blobs/" + "5" * 40:
                import base64
                return {"encoding": "base64", "content": base64.b64encode(b"@v4\n@1\nHi\n@end\n"[:12]).decode()}
            raise AssertionError(f"Unexpected call: {method} {endpoint}")

        board = story_web.GitHubBoard("ImaterialC/Misora-Board", token="ghp_" + "A" * 30)
        with mock.patch.object(story_web.GitHubBoard, "request", fake_request):
            sha = board.publish_files({"Misora/r1/w01/PROMPT.txt": b"hello"}, message="test")
            self.assertEqual(sha, fake_commit)
            blobs = board.list_tree_blobs(fake_commit, "Misora/r1")
            self.assertIn("Misora/r1/w01/results/1000001.txt", blobs)
            self.assertEqual(len(board.read_blob("5" * 40, 12)), 12)

    def test_open_dashboard_windows_fallback_and_warning(self):
        with tempfile.TemporaryDirectory() as td:
            html_path = Path(td) / "latest_dashboard.html"
            html_path.write_text("<html></html>", encoding="utf-8")

            # 1. Windows prefers os.startfile
            with (mock.patch.object(story_dashboard.os, "name", "nt"),
                  mock.patch.object(story_dashboard.os, "startfile", create=True) as sf,
                  mock.patch.object(story_dashboard.webbrowser, "open") as wb):
                self.assertTrue(story_dashboard.open_dashboard(html_path, enabled=True))
                sf.assert_called_once_with(str(html_path))
                wb.assert_not_called()

            # 2. Fallback to webbrowser.open when os.startfile raises OSError
            expected_uri = html_path.resolve().as_uri()
            with (mock.patch.object(story_dashboard.os, "name", "nt"),
                  mock.patch.object(story_dashboard.os, "startfile", side_effect=OSError("no assoc"), create=True),
                  mock.patch.object(story_dashboard.webbrowser, "open", return_value=True) as wb):
                self.assertTrue(story_dashboard.open_dashboard(html_path, enabled=True))
                wb.assert_called_once_with(expected_uri)

            # 3. Never fail silently: prints Warning when both fail
            buf = io.StringIO()
            with (mock.patch.object(story_dashboard.os, "name", "nt"),
                  mock.patch.object(story_dashboard.os, "startfile", side_effect=OSError("refused"), create=True),
                  mock.patch.object(story_dashboard.webbrowser, "open", return_value=False),
                  redirect_stdout(buf)):
                self.assertFalse(story_dashboard.open_dashboard(html_path, enabled=True))
            self.assertIn("Warning: Could not open dashboard in browser", buf.getvalue())
            self.assertIn(str(html_path), buf.getvalue())

    def test_loopback_dashboard_server_security_and_live_health(self):
        import urllib.error
        import urllib.request

        sample_views = [{"run": "20261230-cccc111122", "family": "ADV Story", "mode": "Hybrid",
                         "episodes": [{"id": "1000001", "status": "Pending"}], "batches": []}]
        srv = story_dashboard.StoryDashboardServer(lambda: sample_views)
        url = srv.start()
        try:
            self.assertTrue(url.startswith("http://127.0.0.1:"))
            # GET / returns live HTML with token embedded
            with urllib.request.urlopen(url, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                body = resp.read().decode("utf-8")
                self.assertIn("Unified Story Translation Dashboard", body)
                self.assertIn(srv.token, body)

            # GET /api/health without token -> 401
            with self.assertRaises(urllib.error.HTTPError) as ctx401:
                urllib.request.urlopen(url + "api/health", timeout=5)
            self.assertEqual(ctx401.exception.code, 401)

            # GET /api/health with cross-site Sec-Fetch-Site -> 403
            req403 = urllib.request.Request(
                url + "api/health",
                headers={"X-Misora-Token": srv.token, "Sec-Fetch-Site": "cross-site"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx403:
                urllib.request.urlopen(req403, timeout=5)
            self.assertEqual(ctx403.exception.code, 403)

            # POST / -> 405
            req405 = urllib.request.Request(url, data=b"{}", method="POST")
            with self.assertRaises(urllib.error.HTTPError) as ctx405:
                urllib.request.urlopen(req405, timeout=5)
            self.assertEqual(ctx405.exception.code, 405)

            # Valid GET /api/health -> 200 JSON with runs
            req200 = urllib.request.Request(
                url + "api/health",
                headers={"X-Misora-Token": srv.token, "Sec-Fetch-Site": "same-origin"},
            )
            with urllib.request.urlopen(req200, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(data["runs"]), 1)
                self.assertEqual(data["runs"][0]["run"], "20261230-cccc111122")
        finally:
            srv.stop()

    def test_main_menu_d_shortcut_shown_when_active_runs_exist(self):
        from types import SimpleNamespace
        fake_lib = SimpleNamespace(
            family=ADV,
            paths=story_config.WorkflowPaths(work_dir=Path(tempfile.gettempdir())),
            manifest={"1000001": "a"},
            available={"1000001"},
            installed={},
            empty={},
            busy={"1000001": "queued"},
            isolations={},
            proven=set(),
            old=set(),
            skipped={},
            wrap=False,
            manifest_version="10099900",
            manifest_source="disk_manifest",
            manifest_updated_at=None,
            scan_warnings=[],
            runs={"20261230-dddd111122": {
                "version": 4, "run": "20261230-dddd111122", "active": True, "via": "hybrid",
                "created": 1, "bindings": {"1000001": {"lines": 10}},
            }},
            status=lambda _sid: "queued",
            current=lambda run: fake_lib.runs[run],
            root=Path(tempfile.gettempdir()),
        )
        buf = io.StringIO()
        with redirect_stdout(buf):
            story_launcher._show_runs([fake_lib], paths=fake_lib.paths)
        out = buf.getvalue()
        self.assertIn("D  Open Dashboard (HTML)", out)
        self.assertIn("ADV Auto Word Wrap: OFF", out)
        self.assertIn("ADV Auto Insert Box (PA-04): OFF", out)

    def test_auto_insert_box_config_cli_flags_and_gui_sync(self):
        from types import SimpleNamespace
        from ui.kernels import lifecycle_prefs_kernel

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cfg = root / "misora_config.json"
            cdn = root / "cdn"
            tl = root / "tl"
            work = root / "work"
            cdn.mkdir(); (tl / "src/BepInEx/Translation/en/RedirectedResources").mkdir(parents=True)

            # 1. Config persistence via CLI `config --auto-insert-box` & `--no-auto-insert-box`
            with redirect_stdout(io.StringIO()):
                self.assertEqual(story_workflow.main([
                    "config", "--config", str(cfg), "--word-wrap", "on", "--auto-insert-box",
                    "--workers", "8", "--hybrid-agent-tokens", "350000",
                ]), 0)
            raw = story_config.load_misora_config(cfg)
            self.assertTrue(raw["story_workflow"]["word_wrap"])
            self.assertTrue(raw["story_workflow"]["auto_insert_box"])
            self.assertEqual(raw["story_workflow"]["workers"], 8)
            self.assertEqual(raw["story_workflow"]["hybrid_agent_tokens"], 350000)

            # CLI flag precedence in _resolve()
            args = SimpleNamespace(word_wrap=None, auto_insert_box=False, no_db=True)
            paths, sources, wrap, _ = story_launcher._resolve(
                args, cfg, {"cdn_root": str(cdn), "translation_root": str(tl), "work_dir": str(work)}, ADV,
            )
            self.assertTrue(wrap)
            self.assertFalse(paths.auto_insert_box)
            self.assertEqual(sources["auto_insert_box"], "cli")

            # Disable persisted flag via `--no-auto-insert-box`
            with redirect_stdout(io.StringIO()):
                self.assertEqual(story_workflow.main([
                    "config", "--config", str(cfg), "--no-auto-insert-box",
                ]), 0)
            self.assertFalse(story_config.load_misora_config(cfg)["story_workflow"]["auto_insert_box"])

            # 2. Pre-dispatch unified Pre-Flight card quick-toggle in launcher
            fake_adv = SimpleNamespace(
                family=ADV, wrap=False, auto_insert_box=False,
                paths=SimpleNamespace(
                    hybrid_agent_tokens=400000, hybrid_batch_tokens=45000,
                    zip_batch_tokens=30000, web_batch_tokens=25000,
                    web_repo=None, web_repo_dir=None, work_dir=Path(td),
                ),
            )
            with mock.patch("builtins.input", side_effect=["w", "b", ""]), redirect_stdout(io.StringIO()):
                ok = story_launcher._confirm_preflight(
                    fake_adv, [(fake_adv, ["1000001"])], {"via": "agent"},
                    cfg=cfg, sources={"word_wrap": "saved", "auto_insert_box": "saved"},
                )
            self.assertTrue(ok)
            self.assertTrue(fake_adv.wrap)
            self.assertTrue(fake_adv.auto_insert_box)
            persisted = story_config.load_misora_config(cfg)["story_workflow"]
            self.assertTrue(persisted["word_wrap"])
            self.assertTrue(persisted["auto_insert_box"])

            # 3. Bidirectional Desktop GUI _save_user_prefs preserves typed story_workflow values & syncs _ww_auto_insert_boxes
            save_errors = []
            fake_logger = SimpleNamespace(
                get_config_snapshot=lambda: {},
                debug=lambda *_a, **_kw: None,
                error=lambda *_a, **_kw: save_errors.append(_a),
            )
            fake_app = SimpleNamespace(
                adv_command_editing=False,
                adv_default_edit_scope="local",
                _setup_wizard_completed=True,
                prefs={"dialogue_font_family": "Segoe UI", "dialogue_font_size": 11, "raw_font_size": 9, "ui_font_size": 9},
                theme={"bg_dark": "#000"},
                logger=fake_logger,
                backup_folder="",
                project_folder="",
                bepinex_project_folder="",
                datamine_exe="",
                external_editor_path="",
                notepadpp_path="",
                _story_workflow_config={},
                _ww_auto_insert_boxes=False,
                show_line_numbers=False,
                show_column_ruler=False,
                xuat_archive_strategy="combined",
                _cleanup_config_tmp_file=lambda p: p.unlink(missing_ok=True),
            )
            fake_legacy = SimpleNamespace(
                CONFIG_PATH=cfg,
                Path=Path,
                json=json,
                os=os,
                copy=__import__("copy"),
                DPAPISecurityError=type("FakeDPAPIError", (Exception,), {}),
                MecabConfig=lambda: SimpleNamespace(to_dict=lambda: {}),
                MisoraApp=SimpleNamespace(_get_glossary_config=lambda _s: SimpleNamespace(to_dict=lambda: {})),
                default_preset_store=lambda: {},
                DEFAULT_QUICK_LAUNCH_TARGETS={},
                DEFAULT_ARCHIVE_EXT=".xuat.old",
                VALID_ARCHIVE_STRATEGIES=("combined",),
                _resolve_persistable_window_geometry=lambda _s: "",
                tk=SimpleNamespace(TclError=type("FakeTclError", (Exception,), {})),
            )
            with mock.patch.object(lifecycle_prefs_kernel, "legacy", fake_legacy):
                saved_ok = lifecycle_prefs_kernel._save_user_prefs(
                    fake_app,
                    silent=True,
                    story_workflow_updates={
                        "word_wrap": False,
                        "auto_insert_box": True,
                        "workers": 12,
                        "hybrid_agent_tokens": 500000,
                        "hybrid_batch_tokens": 40000,
                        "web_repo": "ImaterialC/Misora-Board",
                    },
                )
            self.assertTrue(saved_ok, f"save failed: {save_errors}")
            self.assertTrue(fake_app._ww_auto_insert_boxes)
            disk_wf = story_config.load_misora_config(cfg)["story_workflow"]
            self.assertIs(disk_wf["word_wrap"], False)
            self.assertIs(disk_wf["auto_insert_box"], True)
            self.assertEqual(disk_wf["workers"], 12)
            self.assertEqual(disk_wf["hybrid_agent_tokens"], 500000)
            self.assertEqual(disk_wf["hybrid_batch_tokens"], 40000)
            self.assertEqual(disk_wf["web_repo"], "ImaterialC/Misora-Board")

    def test_story_parallel_map_and_workers_config(self):
        self.assertEqual(story_parallel.validate_workers(0), 0)
        self.assertEqual(story_parallel.validate_workers(16), 16)
        with self.assertRaises(ValueError):
            story_parallel.validate_workers(-1)
        with self.assertRaises(ValueError):
            story_parallel.validate_workers(True)
        with self.assertRaises(ValueError):
            story_parallel.validate_workers(65)

        self.assertEqual(story_parallel.default_cpu_workers(2), min(2, max(1, os.cpu_count() or 4)))
        with mock.patch.dict(os.environ, {"MISORA_STORY_WORKERS": "3"}):
            self.assertEqual(story_parallel.default_cpu_workers(0), min(3, max(1, os.cpu_count() or 4)))

        # Deterministic ordering under concurrency
        items = list(range(12))
        seen_progress = []

        def _work(x):
            time.sleep(0.005 * (12 - x))
            return x * x

        out = story_parallel.parallel_map(
            items, _work, max_workers=4,
            on_progress=lambda done, total, item: seen_progress.append((done, total, item)),
        )
        self.assertEqual(out, [x * x for x in items])
        self.assertEqual(len(seen_progress), len(items))

        # Per-item timeout isolation via timeout_factory
        def _slow_even(x):
            if x == 1:
                time.sleep(0.4)
            return f"ok:{x}"

        timed = story_parallel.parallel_map(
            [0, 1, 2], _slow_even, max_workers=3,
            per_item_timeout=0.06,
            timeout_factory=lambda item, _err: f"timeout:{item}",
        )
        self.assertEqual(timed, ["ok:0", "timeout:1", "ok:2"])

        # Fallback path on parallel_process_map
        fb = story_parallel.parallel_process_map(
            [1, 2, 3], lambda x: x + 1, allow_processes=False, max_workers=2,
        )
        self.assertEqual(fb, [2, 3, 4])

        # Config persistence for workers
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "misora_config.json"
            saved = story_config.save_workflow_config(cfg, {"workers": 6})
            self.assertEqual(saved["workers"], 6)
            paths, sources = story_config.resolve_workflow_paths(saved, allow_auto=False)
            self.assertEqual(paths.workers, 6)
            self.assertEqual(sources["workers"], "saved")
            paths_cli, sources_cli = story_config.resolve_workflow_paths(
                saved, cli={"workers": 4}, allow_auto=False,
            )
            self.assertEqual(paths_cli.workers, 4)
            self.assertEqual(sources_cli["workers"], "cli")

    def test_character_persona_profile_and_per_episode_refresh(self):
        # 1. Glossary v4 emits first_person_jp & speech_markers_jp in speaker profiles
        with tempfile.TemporaryDirectory() as td:
            gdir = _write_expanded_v4_glossary(Path(td), updated_at="2026-12-30")
            chars_path = gdir / "characters.json"
            chars = json.loads(chars_path.read_text(encoding="utf-8"))
            target_row = chars["entries"][0] if isinstance(chars, dict) else chars[0]
            target_row["self_ref_style"] = "third_person_name"
            target_row["voice"]["first_person_jp"] = ["ヒヨリ"]
            target_row["voice"]["speech_markers_jp"] = ["えへへ", "いくよっ"]
            target_row["voice"]["tl_guidance"] = (
                'Cheerful third-person. Avoid: stiff phrasing. "Hiyori will do her best!"'
            )
            chars_path.write_text(json.dumps(chars, ensure_ascii=False), encoding="utf-8")

            snap = load_glossary(gdir)
            a = Assignment(snap, copy_snapshot=False)
            a.add("1", "えへへ、いくよっ！", context="dialogue", speaker=1001)
            payload = json.loads(a.payload())
            spk = payload["speakers"]["1001"]
            self.assertEqual(spk["self_ref_style"], "third_person_name")
            self.assertEqual(spk["first_person_jp"], ["ヒヨリ"])
            self.assertEqual(spk["speech_markers_jp"], ["えへへ", "いくよっ"])
            self.assertIn("Avoid:", spk["tl_guidance"])

            # 2. Non-blocking persona drift flag on unquoted first-person for third_person_name speaker
            packet_for_audit = {
                "lines": {"1": {"text": "えへへ、いくよっ！", "speaker": 1001}},
                "speakers": {"1001": spk},
            }
            _, flags_drift = story_worker.audit(
                packet_for_audit,
                {"version": 4, "lines": {"1": "Hehe, I'm going!"}},
                a, {"1": "えへへ、いくよっ！"},
            )
            self.assertIn("1", flags_drift)
            self.assertTrue(any("third_person_name" in msg for msg in flags_drift["1"]))

            # Quoted first-person speech must NOT trigger false positive
            _, flags_quoted = story_worker.audit(
                packet_for_audit,
                {"version": 4, "lines": {"1": 'Hehe, Kyaru said "I\'m going!" so Hiyori is ready!'}},
                a, {"1": "えへへ、いくよっ！"},
            )
            self.assertFalse(any("third_person_name" in msg for msg in flags_quoted.get("1", ())))

        # 3. Prompts & BATCH_RULE include strict persona contract
        self.assertIn("PERSONA", story_worker.BATCH_RULE)
        self.assertIn("third_person_name", story_worker.BATCH_RULE)
        self.assertIn("PERSONA MANDATE", story_dispatch.PROMPT)
        self.assertIn("third_person_name", story_dispatch.PROMPT)

        # 4. Worker re-emits speaker persona when moving from Episode 1 to Episode 2
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "packets").mkdir()
            (root / "results").mkdir()
            spk_map = {"1001": {"en": "Hiyori", "tone": "Bright", "first_person_jp": ["ヒヨリ"]}}
            p1 = {"lines": {"1": {"role": "dialogue", "who": "ヒヨリ", "speaker": 1001, "text": "こんにちは"}},
                  "speakers": spk_map, "tokens": {}, "terms": {}, "term_rules": {}}
            p2 = {"lines": {"1": {"role": "dialogue", "who": "ヒヨリ", "speaker": 1001, "text": "ありがとう"}},
                  "speakers": spk_map, "tokens": {}, "terms": {}, "term_rules": {}}
            raw1, raw2 = story_worker.encode(p1), story_worker.encode(p2)
            (root / "packets" / "1000001.json").write_bytes(raw1)
            (root / "packets" / "1000002.json").write_bytes(raw2)
            wbytes = Path(story_worker.__file__).read_bytes()
            agents = b"# rules\n"
            (root / "worker.py").write_bytes(wbytes)
            (root / "AGENTS.md").write_bytes(agents)
            job = {
                "version": 4, "run": "20261230-aaaa111122", "family": "adv",
                "ids": ["1000001", "1000002"],
                "hashes": {
                    "packets/1000001.json": story_worker.digest(raw1),
                    "packets/1000002.json": story_worker.digest(raw2),
                    "worker.py": story_worker.digest(wbytes),
                    "AGENTS.md": story_worker.digest(agents),
                },
            }
            (root / "ASSIGNMENT.json").write_bytes(story_worker.encode(job))

            out1 = io.StringIO()
            with redirect_stdout(out1), mock.patch("sys.stderr", io.StringIO()):
                story_worker.run_worker(root)
            rows1 = [json.loads(ln) for ln in out1.getvalue().splitlines()]
            batch1 = next(r[1] for r in rows1 if r[0] == "batch")
            self.assertTrue(any(r[0] == "speakers" for r in rows1))

            # Complete Episode 1 -> Episode 2 uses token-efficient spk_step staleness:
            # no redundant ~600B speakers re-dump on consecutive episode, tiny spk_pin for 3rd-person speakers.
            out2 = io.StringIO()
            with redirect_stdout(out2), mock.patch("sys.stderr", io.StringIO()):
                story_worker.run_worker(root, {"batch": batch1, "t": {"1": "Hello!"}})
            rows2 = [json.loads(ln) for ln in out2.getvalue().splitlines()]
            self.assertTrue(any(r[0] == "batch" and r[2] == "1000002" for r in rows2))
            self.assertFalse(any(r[0] == "speakers" for r in rows2))

    def test_pipelined_sync_cdn_chunks_and_background_parse(self):
        chunks = list(story_kyouka._bundle_chunks(["a", "b", "c", "d", "e"], max_chunk=2))
        self.assertEqual(chunks, [["a", "b"], ["c", "d"], ["e"]])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cdn = root / "cdn"
            tl = root / "tl"
            work = root / "work"
            kyouka = root / "kyouka"
            (tl / "src/BepInEx/Translation/en/RedirectedResources").mkdir(parents=True)
            (kyouka).mkdir()
            (kyouka / "kyouka_asset_explorer.py").write_text("# stub\n", encoding="utf-8")
            work.mkdir()
            (work / ".local").mkdir()

            # Prepare 3 dummy ADV files to be "downloaded" in 2 chunks (chunk_size=2)
            payloads = {}
            entries = []
            for idx, sid in enumerate(("1000001", "1000002", "1000003"), 1):
                name = f"storydata_{sid}.unity3d"
                raw = f"dummy-bundle-{idx}".encode("utf-8")
                md5 = hashlib.md5(raw).hexdigest()
                payloads[name] = (raw, md5, f"a/storydata/assetbundle/{name}")
                entries.append(story_kyouka.KyoukaInventoryItem(
                    name=name, raw_path=f"a/storydata/assetbundle/{name}",
                    manifest=ADV.manifest, kind="bundle",
                    size_bytes=len(raw), content_md5=md5, family="adv", sid=sid,
                ))

            inv_report = story_kyouka.KyoukaInventoryReport(
                application_version="1.0.150", truth_version="10099900",
                manifests_matched=(ADV.manifest,), complete=True,
                entries=tuple(entries), warnings=(),
            )
            seen_chunks = []

            def fake_sync(_root, out_dir, *, truth_version, manifest_name, bundle_names, **_kw):
                seen_chunks.append(list(bundle_names))
                rows = []
                for nm in bundle_names:
                    raw, md5, rel = payloads[nm]
                    dest = Path(out_dir) / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(raw)
                    rows.append(story_kyouka.KyoukaSyncBundleItem(
                        name=nm, raw_path=rel, manifest=manifest_name, bundle_path=rel,
                        size_bytes=len(raw), content_md5=md5, download_status="downloaded",
                        conversion_status="disabled", integrity_passed=True, error_message=None,
                    ))
                return story_kyouka.KyoukaSyncReport(
                    application_version="1.0.150", truth_version=str(truth_version),
                    status="ok", complete=True, output_dir=str(out_dir),
                    results=tuple(rows), warnings=(), error_message=None,
                )

            paths = story_config.WorkflowPaths(
                cdn_root=cdn, translation_root=tl, work_dir=work, kyouka_root=kyouka, workers=2,
            )
            lib = story_workflow.Library(paths, False, ADV)
            with (mock.patch.object(story_kyouka, "DEFAULT_SYNC_CHUNK_SIZE", 2),
                  mock.patch.object(story_kyouka, "list_story_bundles", return_value=inv_report),
                  mock.patch.object(story_kyouka, "sync_story_bundles", side_effect=fake_sync),
                  redirect_stdout(io.StringIO())):
                rc = story_config.sync_cdn(lib, families=(ADV,))
            self.assertEqual(rc, 0)
            self.assertEqual(len(seen_chunks), 2)
            self.assertTrue((lib.state / "kyouka_inventory.json").is_file())
            self.assertTrue((lib.state / "bundle_parse_cache.json").is_file())
            pcache = story_worker.read(lib.state / "bundle_parse_cache.json")
            self.assertEqual(set(pcache["entries"].keys()), {"adv:1000001", "adv:1000002", "adv:1000003"})

    def test_story_bundle_thread_safety_no_stdout_redirect_off_main_thread(self):
        import threading
        observed_stdout_same = []
        orig_stdout = sys.stdout

        class _FakeUnity:
            @staticmethod
            def load(_raw):
                observed_stdout_same.append(sys.stdout is orig_stdout)
                raise RuntimeError("expected test stop")

        def _run():
            with mock.patch("core.bundle_io.get_unitypy", return_value=_FakeUnity):
                try:
                    story_bundle.load_story_bytes(Path("dummy.unity3d"), b"UnityFS\0", None, sid="1000001")
                except Exception:
                    pass

        t = threading.Thread(target=_run)
        t.start()
        t.join(timeout=5)
        self.assertEqual(observed_stdout_same, [True])


class StoryRev4HardeningAndQCTests(unittest.TestCase):
    def test_managed_git_board_empty_and_populated_push(self):
        import subprocess
        from core import story_web

        if not story_web.has_git_cli():
            self.skipTest("git CLI not installed")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            remote = root / "board.git"
            cache = root / "cache.git"
            stage = root / "stage"
            subprocess.run(["git", "init", "--bare", "--initial-branch=main", str(remote)],
                           check=True, capture_output=True)
            prefix = "Misora/20261230-aaaa111122/deadbeef00"
            (stage / prefix).mkdir(parents=True)
            (stage / prefix / "WORKER_RULES.md").write_text("# rules\n", encoding="utf-8")
            (stage / prefix / "w01").mkdir()
            (stage / prefix / "w01" / "ASSIGNMENT.json").write_text("{}", encoding="utf-8")
            expected = {
                f"{prefix}/WORKER_RULES.md",
                f"{prefix}/w01/ASSIGNMENT.json",
            }
            # 1. Empty repo initial push
            sha1 = story_web._publish_managed_git(
                cache, "example/board", stage, prefix, expected, "20261230-aaaa111122",
                remote_url=str(remote),
            )
            self.assertRegex(sha1, r"^[0-9a-f]{40}$")
            # 2. Populated main subsequent push
            prefix2 = "Misora/20261230-bbbb222233/cafebabe00"
            (stage / prefix2).mkdir(parents=True)
            (stage / prefix2 / "WORKER_RULES.md").write_text("# rules 2\n", encoding="utf-8")
            sha2 = story_web._publish_managed_git(
                cache, "example/board", stage, prefix2, {f"{prefix2}/WORKER_RULES.md"},
                "20261230-bbbb222233", remote_url=str(remote),
            )
            self.assertNotEqual(sha1, sha2)
            cnt = subprocess.run(
                ["git", "-C", str(remote), "rev-list", "--count", "main"],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
            self.assertEqual(cnt, "2")

    def test_github_api_inline_trees_zero_blobs_for_utf8(self):
        from core import story_web

        calls = []
        tree_entry_counts = []

        def fake_request(self_b, endpoint="", *, query=None, method="GET", data=None):
            calls.append((method, endpoint))
            if method == "GET" and endpoint == "/git/ref/heads/main":
                return {"object": {"sha": "1" * 40}}
            if method == "GET" and endpoint.startswith("/git/commits/"):
                return {"tree": {"sha": "2" * 40}}
            if method == "POST" and endpoint == "/git/trees":
                tree_entry_counts.append(len(data["tree"]))
                return {"sha": "3" * 40}
            if method == "POST" and endpoint == "/git/commits":
                return {"sha": "4" * 40}
            if method == "PATCH" and endpoint == "/git/refs/heads/main":
                return {"object": {"sha": "4" * 40}}
            raise AssertionError(f"Unexpected API call: {method} {endpoint}")

        board = story_web.GitHubBoard("ImaterialC/Misora-Board", token="ghp_" + "A" * 30)
        file_map = {f"Misora/r1/p{i:04d}.json": b'{"lines":{}}' for i in range(650)}
        with mock.patch.object(story_web.GitHubBoard, "request", fake_request):
            sha = board.publish_files(file_map, message="bulk inline")
        self.assertEqual(sha, "4" * 40)
        # ZERO POST /git/blobs calls and exactly 3 chunked POST /git/trees calls (300 + 300 + 50).
        self.assertEqual([c for c in calls if c == ("POST", "/git/blobs")], [])
        self.assertEqual(tree_entry_counts, [300, 300, 50])

    def test_whole_episode_partition_invariant(self):
        ids = ["1001001", "1001002", "1001003"]
        tok_map = {"1001001": 60000, "1001002": 10000, "1001003": 10000}
        nested = story_dispatch.partition_nested_hybrid(
            ids, ADV, tok_map, agent_tokens=400000, segment_tokens=45000,
        )
        seen = [sid for b in nested for s in b["segments"] for sid in s["ids"]]
        self.assertEqual(sorted(seen), ids)
        self.assertTrue(any(s["oversized"] for b in nested for s in b["segments"] if s["ids"] == ["1001001"]))

    def test_story_qc_zero_false_positive_and_hard_rejects(self):
        from core import story_qc

        def _make_addr(pairs):
            return [
                {"rows": [i], "arg": 1, "box": i + 1, "segment": 0, "role": "dialogue",
                 "who": "ヒヨリ", "parts": [jp], "ids": {"0": str(i + 1)}, "decisions": {}}
                for i, (jp, _en) in enumerate(pairs)
            ]

        # Valid short natural English translations MUST pass with zero errors.
        valid_pairs = [
            ("おはようございます！", "Morning!"),
            ("分かりました。", "Got it."),
            ("えっ…！", "Huh?!"),
        ]
        addrs = _make_addr(valid_pairs)
        restored = {str(i + 1): en for i, (_jp, en) in enumerate(valid_pairs)}
        errs, _warns = story_qc.check_translation_qc({}, restored, addrs, family=ADV, sid="1000001")
        self.assertEqual(errs, [])

        # Hard reject: <br> / /n break hacks.
        bad_break = [("今日はいい天気だね", "Nice weather<br>today!")]
        errs, _ = story_qc.check_translation_qc(
            {}, {"1": "Nice weather<br>today!"}, _make_addr(bad_break), family=ADV, sid="1000001",
        )
        self.assertTrue(any(e.code == "illegal_break_hack" for e in errs))

        # Hard reject: extreme single-slot stripping (>=25 JP chars -> <15 EN chars).
        long_jp = "今日はみんなで美味しいおにぎりをたくさん作ってピクニックに行きましょうね！"
        errs, _ = story_qc.check_translation_qc(
            {}, {"1": "Okay!"}, _make_addr([(long_jp, "Okay!")]), family=ADV, sid="1000001",
        )
        self.assertTrue(any(e.code == "extreme_stripping_slot" for e in errs))

        for box, sources, level in (
            (1, ("ありがとう", "ありがとうね"), "warning"),
            (1, ("今日はいい天気だ", "明日も晴れるかな"), "error"),
            (None, ("今日はいい天気だ", "明日も晴れるかな"), None),
        ):
            fields = [a | {"box": box} for a in _make_addr([(s, "") for s in sources])]
            errors, warnings = story_qc.check_translation_qc(
                {}, {"1": "Thanks!", "2": "Thanks!"}, fields, family=ADV, sid="1000001")
            hits = [severity for severity, rows in (("error", errors), ("warning", warnings))
                    for finding in rows if finding.code == "duplicate_multiline_slot"]
            self.assertEqual(hits, [level] if level else [])
        choice = _make_addr([(long_jp, "")])[0] | {"role": "choice"}
        for value, rejected in (("OK!", False), ("Yes", False), ("X", True)):
            errors, _ = story_qc.check_translation_qc({}, {"1": value}, [choice], family=ADV, sid="1000001")
            self.assertEqual(any(e.code == "choice_length_mismatch" for e in errors), rejected)

        # Hard reject: intra-box duplicate slot across distinct JP lines.
        dup_addr = [{
            "rows": [0], "arg": 1, "box": 1, "segment": 0, "role": "dialogue",
            "who": "ヒヨリ", "parts": ["今日はいい天気だ", "\n", "明日も晴れるかな"],
            "ids": {"0": "1", "2": "2"}, "decisions": {},
        }]
        errs, _ = story_qc.check_translation_qc(
            {}, {"1": "The weather is nice.", "2": "The weather is nice."}, dup_addr, family=ADV, sid="1000001",
        )
        self.assertTrue(any(e.code == "duplicate_multiline_slot" for e in errs))

    def test_worker_tail_absorption_and_third_person_spk_pin(self):
        # 1. Tail absorption: 140 short lines (~2800 chars) fit in ONE turn.
        lines = {str(i): {"text": "こんにちは！"} for i in range(1, 141)}
        win = story_worker._window(lines, list(lines.keys()))
        self.assertEqual(len(win), 140)

        # 2. Third-person speaker emits compact spk_pin reminder on Episode 2.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "packets").mkdir()
            (root / "results").mkdir()
            spk_map = {"1001": {"en": "Hiyori", "self_ref_style": "third_person_name", "tone": "Bright"}}
            p1 = {"lines": {"1": {"role": "dialogue", "who": "ヒヨリ", "speaker": 1001, "text": "こんにちは"}},
                  "speakers": spk_map, "tokens": {}, "terms": {}, "term_rules": {}}
            p2 = {"lines": {"1": {"role": "dialogue", "who": "ヒヨリ", "speaker": 1001, "text": "ありがとう"}},
                  "speakers": spk_map, "tokens": {}, "terms": {}, "term_rules": {}}
            r1, r2 = story_worker.encode(p1), story_worker.encode(p2)
            (root / "packets" / "1000001.json").write_bytes(r1)
            (root / "packets" / "1000002.json").write_bytes(r2)
            wb = Path(story_worker.__file__).read_bytes()
            (root / "worker.py").write_bytes(wb)
            job = {
                "version": 4, "run": "20261230-aaaa111122", "family": "adv",
                "ids": ["1000001", "1000002"],
                "hashes": {
                    "packets/1000001.json": story_worker.digest(r1),
                    "packets/1000002.json": story_worker.digest(r2),
                    "worker.py": story_worker.digest(wb),
                },
            }
            (root / "ASSIGNMENT.json").write_bytes(story_worker.encode(job))
            out1 = io.StringIO()
            with redirect_stdout(out1), mock.patch("sys.stderr", io.StringIO()):
                story_worker.run_worker(root)
            rows1 = [json.loads(ln) for ln in out1.getvalue().splitlines()]
            b1 = next(r[1] for r in rows1 if r[0] == "batch")
            out2 = io.StringIO()
            with redirect_stdout(out2), mock.patch("sys.stderr", io.StringIO()):
                story_worker.run_worker(root, {"batch": b1, "t": {"1": "Hello!"}})
            rows2 = [json.loads(ln) for ln in out2.getvalue().splitlines()]
            self.assertFalse(any(r[0] == "speakers" for r in rows2))
            self.assertTrue(any(r[0] == "spk_pin" and "1001" in r[1] for r in rows2))

    def test_dashboard_preserves_ui_state_and_unpublished_label(self):
        html = story_dashboard.render_unified([{
            "run": "20261230-aaaa111122", "family": "ADV Story", "mode": "Hybrid",
            "web_configured": True, "web_publish_state": "unpublished",
            "episodes": [{"id": "1000001", "batch": "b01", "segment": "w01", "status": "Pending"}],
            "batches": [],
        }])
        sentinel = story_dashboard.render_unified(
            [{"run": "example", "note": "@LIVE_CONFIG@"}], live_config={"live": True, "token": "only-once"})
        self.assertEqual(sentinel.count("only-once"), 1)
        self.assertIn("@LIVE_CONFIG@", sentinel)
        self.assertNotIn(' style="', html)
        self.assertIn("collapsedBatches", html)
        self.assertIn("runUiState", html)
        self.assertIn("GitHub MCP (Not published yet", html)
        self.assertIn("Local Only", html)

    def test_worker_fix_events_wire_echo_and_corrupt_seen(self):
        fixes = []
        self.assertEqual(story_worker.auto_fix("A・B… Hello !", fixes=fixes), "A·B... Hello!")
        self.assertEqual([event["kind"] for event in fixes], ["latin_middot", "ellipsis", "punctuation"])
        self.assertEqual(fixes[1]["after"], fixes[2]["before"])
        with self.assertRaisesRegex(ValueError, "wire echo"):
            story_worker._prepare_value({"text": "こんにちは"}, "Hello @v4")
        with tempfile.TemporaryDirectory() as td:
            path = story_worker._seen_file(Path(td))
            seen = story_worker._load_seen(Path(td), "job")
            for bad in ({"step": True}, {"batch_count": []}, {"spk_step": {"x": None}}):
                story_worker.save(path, seen | bad)
                with self.assertRaises(ValueError):
                    story_worker._load_seen(Path(td), "job", reset=True)
                self.assertEqual(story_worker.read(path), seen | bad)

    def test_pre_cancel_and_output_folder_guards(self):
        from threading import Event

        event = Event()
        event.set()
        for mapper in (story_parallel.parallel_map, story_parallel.parallel_process_map):
            with self.assertRaises(KeyboardInterrupt):
                mapper([1, 2], abs, cancel_event=event)
        self.assertEqual(story_config.validate_output_subdir("Auto//Misora"), "Auto/Misora")
        for bad in ("C:folder", "//server/share", "Auto/../other", "/Auto"):
            with self.assertRaises((ValueError, story_config.StoryError)):
                story_config.validate_output_subdir(bad)

    def test_dry_run_distinguishes_equal_and_conflicting_returns(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "local.json"
            answer = {"version": 4, "lines": {"1": "Hello"}}
            story_worker.save(path, answer)
            lib = mock.Mock(installed=set())
            lib._reply.return_value = path
            lib.review.return_value = None, None, {}
            record = {"bindings": {"1000001": {"file": "episode"}}, "exchange": True}
            for reply, rc in ((answer, 0), (answer | {"lines": {"1": "Bye"}}, 2)):
                lib._web_results.return_value = [("episode.json", json.dumps(reply).encode(), "main")]
                with redirect_stdout(io.StringIO()) as out:
                    code = story_dispatch._collect_dry_run(
                        lib, "run", None, record, {"episode.json": "1000001"}, [], False, None)
                self.assertEqual(code, rc)
                self.assertIn(f"conflict {int(bool(rc))}", out.getvalue())
            self.assertEqual(story_worker.read(path), answer)

    def test_worker_box_boundary_and_box_atomic_self_heal(self):
        # 1. Box-boundary windowing: must finish active box instead of splitting mid-box.
        lines = {
            str(i): {"text": "あ" * 45, "box": 999 if 310 <= i <= 315 else i}
            for i in range(1, 520)
        }
        win = story_worker._window(lines, list(lines.keys()))
        self.assertEqual(len(win), 315)
        with self.assertRaisesRegex(ValueError, "atomic window"):
            story_worker._window({k: v | {"box": 1} for k, v in lines.items()}, list(lines))
        self.assertEqual(lines[win[-1]]["box"], 999)

        # 2. Box-atomic inline self-heal (1010500 #71-73 pattern) + 2nd-failure partial save.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "packets").mkdir()
            (root / "results").mkdir()
            packet = {
                "lines": {
                    "1": {"role": "dialogue", "who": "マホ", "box": 10, "text": "うちと[[G_M_2005]]をお祝いする、"},
                    "2": {"role": "dialogue", "who": "マホ", "box": 10, "text": "満開の"},
                    "3": {"role": "dialogue", "who": "マホ", "box": 10, "text": "大花火どす♪"},
                    "4": {"role": "dialogue", "who": "マホ", "box": 11, "text": "きれいどすなあ！"},
                },
                "speakers": {},
                "tokens": {"[[G_M_2005]]": "Ouji-han"},
                "terms": {},
                "term_rules": {},
            }
            raw_pkt = story_worker.encode(packet)
            (root / "packets" / "1010500.json").write_bytes(raw_pkt)
            wb = Path(story_worker.__file__).read_bytes()
            (root / "worker.py").write_bytes(wb)
            job = {
                "version": 4, "run": "20261230-bbbb111122", "family": "adv", "ids": ["1010500"],
                "hashes": {
                    "packets/1010500.json": story_worker.digest(raw_pkt),
                    "worker.py": story_worker.digest(wb),
                },
            }
            (root / "ASSIGNMENT.json").write_bytes(story_worker.encode(job))

            out1 = io.StringIO()
            with redirect_stdout(out1), mock.patch("sys.stderr", io.StringIO()):
                story_worker.run_worker(root)
            rows1 = [json.loads(ln) for ln in out1.getvalue().splitlines()]
            b1 = next(r[1] for r in rows1 if r[0] == "batch")

            # 1st attempt: mask shifted from #1 into #3 inside box 10.
            out2 = io.StringIO()
            with redirect_stdout(out2), mock.patch("sys.stderr", io.StringIO()):
                story_worker.run_worker(root, {
                    "batch": b1,
                    "t": {
                        "1": "A sky full of blooming fireworks",
                        "2": "celebrating me",
                        "3": "and [[G_M_2005]]♪",
                        "4": "So pretty!",
                    },
                })
            rows2 = [json.loads(ln) for ln in out2.getvalue().splitlines()]
            ok2 = next(r[1] for r in rows2 if r[0] == "ok")
            self.assertEqual(ok2["confirmed"], 1)  # only #4 (box 11) locked
            self.assertEqual(ok2["isolated"], 0)
            self.assertEqual(ok2["retry"], 3)      # #1, #2, #3 retried together
            self.assertEqual(ok2["box_retry_siblings"], 2)
            # Retry window must emit read-only ctx containing neighbor #4.
            ctx_row = next(r[1] for r in rows2 if r[0] == "ctx")
            self.assertTrue(any(item[0] == "4" for item in ctx_row))
            b2 = next(r[1] for r in rows2 if r[0] == "batch")

            checkpoint = root / "results" / ".ckpt_1010500.json"
            original = checkpoint.read_bytes()
            with redirect_stdout(io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
                story_worker.run_worker(root, {"batch": b2, "t": {"2": "日本語", "3": "[[G_M_2005]]"}})
            partial = story_worker.read(checkpoint)
            self.assertNotIn("box_staged", partial)
            self.assertEqual(set(partial["isolated"]), {"3"})
            self.assertEqual(partial["t"]["2"], "celebrating me")
            self.assertEqual(partial["t"]["1"], "A sky full of blooming fireworks")
            checkpoint.write_bytes(original)

            # 2nd attempt: #3 still fails -> valid siblings #1 & #2 MUST be saved, only #3 isolated!
            out3 = io.StringIO()
            with redirect_stdout(out3), mock.patch("sys.stderr", io.StringIO()):
                story_worker.run_worker(root, {
                    "batch": b2,
                    "t": {
                        "1": "Celebrating me and [[G_M_2005]],",
                        "2": "in full bloom,",
                        "3": "grand [[G_M_2005]] fireworks♪",
                    },
                })
            rows3 = [json.loads(ln) for ln in out3.getvalue().splitlines()]
            ok3 = next(r[1] for r in rows3 if r[0] == "ok")
            self.assertEqual(ok3["confirmed"], 2)
            self.assertEqual(ok3["isolated"], 1)
            ckpt = json.loads((root / "results" / ".ckpt_1010500.json").read_text("utf-8"))
            self.assertNotIn("box_staged", ckpt)
            self.assertEqual(sorted(ckpt["t"].keys()), ["1", "2", "4"])
            self.assertEqual(ckpt["t"]["2"], "in full bloom,")
            self.assertEqual(sorted(ckpt["isolated"].keys()), ["3"])

    def test_worker_inline_self_heal_handles_seven_bracket_errors(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "packets").mkdir()
            (root / "results").mkdir()
            lines = {str(i): {"role": "dialogue", "who": "ペコリーヌ", "text": "【美食殿】の仲間です。"} for i in range(1, 9)}
            raw_pkt = story_worker.encode({"lines": lines, "speakers": {}, "tokens": {}, "terms": {}, "term_rules": {}})
            (root / "packets" / "1008402.json").write_bytes(raw_pkt)
            wb = Path(story_worker.__file__).read_bytes()
            (root / "worker.py").write_bytes(wb)
            job = {
                "version": 4, "run": "20261230-cccc111122", "family": "adv", "ids": ["1008402"],
                "hashes": {"packets/1008402.json": story_worker.digest(raw_pkt), "worker.py": story_worker.digest(wb)},
            }
            (root / "ASSIGNMENT.json").write_bytes(story_worker.encode(job))
            out1 = io.StringIO()
            with redirect_stdout(out1), mock.patch("sys.stderr", io.StringIO()):
                story_worker.run_worker(root)
            b1 = json.loads(out1.getvalue().splitlines()[0])[1]
            # 7 lines convert 【...】 -> [...]; 1 line stays clean.
            replies = {str(i): "Members of [Gourmet Guild]." for i in range(1, 8)}
            replies["8"] = "Members of 【Gourmet Guild】."
            out2 = io.StringIO()
            with redirect_stdout(out2), mock.patch("sys.stderr", io.StringIO()):
                story_worker.run_worker(root, {"batch": b1, "t": replies})
            ok2 = json.loads(out2.getvalue().splitlines()[0])[1]
            # Deterministic _auto_fix_brackets() restores [Gourmet Guild] -> 【Gourmet Guild】 at 0 retries.
            self.assertEqual(ok2["confirmed"], 8)
            self.assertEqual(ok2["isolated"], 0)
            self.assertNotIn("retry", ok2)
            ckpt = json.loads((root / "results" / ".ckpt_1008402.json").read_text("utf-8"))
            self.assertEqual(ckpt["t"]["1"], "Members of 【Gourmet Guild】.")

    def test_worker_agent_groups_and_hygiene(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "packets").mkdir()
            (root / "results").mkdir()
            wb = Path(story_worker.__file__).read_bytes()
            (root / "worker.py").write_bytes(wb)
            hashes = {"worker.py": story_worker.digest(wb)}
            for sid in ("1000001", "1000002"):
                raw = story_worker.encode({"lines": {"1": {"role": "dialogue", "text": "はい。"}}, "speakers": {}, "tokens": {}})
                (root / "packets" / f"{sid}.json").write_bytes(raw)
                hashes[f"packets/{sid}.json"] = story_worker.digest(raw)
            job = {
                "version": 4, "run": "20261230-dddd111122", "family": "adv",
                "ids": ["1000001", "1000002"],
                "segments": {"w01": ["1000001"], "w02": ["1000002"]},
                "agent_groups": {"a01": ["1000001"], "a02": ["1000002"]},
                "hashes": hashes,
            }
            (root / "ASSIGNMENT.json").write_bytes(story_worker.encode(job))
            checked_job = story_worker.check_job_hygiene(root)
            self.assertEqual(story_worker._resolve_segment_ids(checked_job, "a02"), ("a02", ["1000002"]))
            self.assertEqual(story_worker._resolve_segment_ids(checked_job, "w01"), ("w01", ["1000001"]))
            # Reject overlapping agent_groups.
            bad_job = dict(job, agent_groups={"a01": ["1000001", "1000002"], "a02": ["1000002"]})
            (root / "ASSIGNMENT.json").write_bytes(story_worker.encode(bad_job))
            with self.assertRaises(ValueError):
                story_worker.check_job_hygiene(root)

    def test_partition_web_max_slots_and_agent_tail_merge(self):
        from core import story_dispatch
        ids = ["1001001", "1001002", "1001003", "1001004"]
        tmap = {"1001001": 6000, "1001002": 6000, "1001003": 6000, "1001004": 6000}
        smap = {"1001001": 300, "1001002": 300, "1001003": 500, "1001004": 200}
        # Web cap of 450 splits 300+300 and keeps 500 intact as oversized single episode.
        segs = story_dispatch.partition_episodes_by_tokens(
            ids, ADV, tmap, batch_tokens=18000, slot_map=smap, max_slots=450,
        )
        self.assertEqual([g[1] for g in segs], [["1001001"], ["1001002"], ["1001003"], ["1001004"]])
        self.assertTrue(segs[2][3])  # 500 > 450 marked oversized
        # Agent tail-merge folds a <25% trailing micro-group into previous group.
        tmap_merge = {"1001001": 55000, "1001002": 55000, "1002001": 110000, "1003001": 15000}
        ags = story_dispatch.partition_episodes_by_tokens(
            ["1001001", "1001002", "1002001", "1003001"], ADV, tmap_merge,
            batch_tokens=120000, tail_merge_ratio=0.25,
        )
        self.assertEqual(len(ags), 2)
        self.assertEqual(ags[-1][1], ["1002001", "1003001"])

    def test_story_qc_choice_and_speaker_shift_zero_fp(self):
        from core import story_qc
        # 1. Valid cases (proper-noun {0}, ellipsis, normal dialogue) -> 0 errors.
        good_addrs = [
            {"rows": [0], "arg": 1, "box": 1, "segment": 0, "role": "dialogue",
             "who": "コッコロ", "parts": ["おはようございます。"], "ids": {"0": "1"}, "decisions": {}},
            {"rows": [1], "arg": 1, "box": 2, "segment": 0, "role": "narration",
             "who": None, "parts": ["{0}とアカリは歩いた。"], "ids": {"0": "2"}, "decisions": {}},
            {"rows": [2], "arg": 1, "box": 3, "segment": 0, "role": "dialogue",
             "who": "ペコリーヌ", "parts": ["そうそう。"], "ids": {"0": "3"}, "decisions": {}},
            {"rows": [3], "arg": 1, "box": 4, "segment": 0, "role": "dialogue",
             "who": "キャル", "parts": ["だから……"], "ids": {"0": "4"}, "decisions": {}},
            {"rows": [4], "arg": 1, "box": None, "segment": 0, "role": "choice",
             "who": None, "parts": ["ありがとう！"], "ids": {"0": "5"}, "decisions": {}},
        ]
        good_rest = {
            "1": "Good morning.",
            "2": "{0} and Akari walked together.",
            "3": "...and then we ate.",
            "4": "Wait a second!",
            "5": "Thanks!",
        }
        errs, _ = story_qc.check_translation_qc({}, good_rest, good_addrs, family=ADV, sid="1000001")
        self.assertEqual(errs, [])

        # 2. 1407003 #52 pattern: choice continuation fragment -> hard reject.
        bad_choice = [
            {"rows": [0], "arg": 1, "box": None, "segment": 0, "role": "choice",
             "who": None, "parts": ["やった！"], "ids": {"0": "1"}, "decisions": {}},
        ]
        errs, _ = story_qc.check_translation_qc(
            {}, {"1": "plenty of your favorite dishes♪"}, bad_choice, family=ADV, sid="1407003",
        )
        self.assertTrue(any(e.code == "choice_continuation_fragment" for e in errs))

        # 3. 1390003 pattern: >= 2 lowercase continuations across speaker changes -> hard reject.
        shifted_addrs = [
            {"rows": [0], "arg": 1, "box": 1, "segment": 0, "role": "dialogue",
             "who": "キョウカ", "parts": ["家、間違ってませんか？"], "ids": {"0": "1"}, "decisions": {}},
            {"rows": [1], "arg": 1, "box": 2, "segment": 0, "role": "dialogue",
             "who": "貴族の女の子", "parts": ["私が用があるのはこの家ですわ！"], "ids": {"0": "2"}, "decisions": {}},
            {"rows": [2], "arg": 1, "box": 3, "segment": 0, "role": "dialogue",
             "who": "キョウカ", "parts": ["ダメですっ！"], "ids": {"0": "3"}, "decisions": {}},
            {"rows": [3], "arg": 1, "box": 4, "segment": 0, "role": "dialogue",
             "who": "貴族の女の子", "parts": ["執事にも主を選ぶ権利はありますわ。"], "ids": {"0": "4"}, "decisions": {}},
        ]
        shifted_rest = {
            "1": "Have you got the wrong house?",
            "2": "of the rumor I heard!",
            "3": "No way!",
            "4": "that a butler can choose his master.",
        }
        errs, _ = story_qc.check_translation_qc({}, shifted_rest, shifted_addrs, family=ADV, sid="1390003")
        self.assertTrue(any(e.code == "speaker_shift_detected" for e in errs))

    def test_web_prompt_and_dashboard_agent_groups(self):
        from core import story_dispatch
        wp = story_dispatch._web_prompt("BASE\n", "owner/repo", "Misora/r/w01", "misora/r/w01")
        self.assertIn("@v4\n@1\nFirst line translation", wp)
        self.assertIn("【...】", story_dispatch.PROMPT)
        md = story_dispatch.render_agents_md(
            "20261230-aaaa111122", ADV, via="hybrid",
            segments=["w01", "w02"], agent_groups={"a01": ["1000001"], "a02": ["1000002"]},
            slot_counts={"1000001": 100, "1000002": 400},
        )
        self.assertIn("a02 (1 ep, 400 slots), a01 (1 ep, 100 slots)", md)
        html = story_dashboard.render_unified([{
            "run": "20261230-aaaa111122", "family": "ADV Story", "mode": "Hybrid",
            "episodes": [{"id": "1000001", "batch": "b01", "segment": "w01", "status": "Pending"}],
            "batches": [{
                "id": "b01", "count": 1, "first_id": "1000001", "last_id": "1000001",
                "folder": r"D:\work\exchange\r\b01", "agent_prompt": "Full batch",
                "agent_groups": [{
                    "id": "a01", "batch": "b01", "count": 1, "slots": 120,
                    "first_id": "1000001", "last_id": "1000001",
                    "est_tokens": 5000, "agent_prompt": "Group a01 prompt",
                    "counts": {"Pending": 1},
                }],
                "segments": [{
                    "id": "w01", "batch": "b01", "segment_index": 1, "segment_total": 1,
                    "count": 1, "first_id": "1000001", "last_id": "1000001",
                    "agent_prompt": "Seg", "counts": {"Pending": 1},
                }],
            }],
        }])
        self.assertIn("Agent Parallel Groups", html)
        self.assertIn("Copy Agent Group Prompt", html)


if __name__ == "__main__":
    unittest.main()
