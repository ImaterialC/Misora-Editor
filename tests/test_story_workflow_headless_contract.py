"""Pure-stdlib contracts for native Glossary v4 ADV Story CLI & safety modules."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import closing, contextmanager, redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import (
    bundle_io,
    story_apply,
    story_bundle,
    story_dashboard,
    story_files,
    story_kyouka,
    story_launcher,
    story_packet,
    story_qc,
    story_reset,
    story_worker,
    story_workflow,
)
from core.glossary_v4 import Assignment, state_digest
from core.glossary_v4 import load as load_v4_glossary
from core.glossary_v4.validation import _SUPPORTED_PLACEHOLDER, _SUPPORTED_RULE_PATTERN
from core.lipsync_others import LipSyncOthersDocument
from core.story_ast import _CMD_MAP, Record, StoryDocument
from core.story_family import ADV, LIPSYNC, MOVIE
from core.subtitle_doc import SubtitleDocument


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_minimal_v4_glossary(root: Path, *, extra_term: tuple[str, str] | None = None) -> Path:
    gdir = root / "docs" / "glossary"
    gdir.mkdir(parents=True, exist_ok=True)
    names = ["characters", "nicknames", "guilds", "locations", "terms", "variants", "units", "rules", "honorifics"]
    terms = [{"id": 4002, "category": "term", "jp": "魔石", "en": "Magic Stone"}]
    if extra_term:
        terms.append({"id": 4003, "category": "term", "jp": extra_term[0], "en": extra_term[1]})
    files = {
        "manifest.json": {"schema_version": 4, "files": {n: f"{n}.json" for n in names}},
        "characters.json": [
            {"id": 1001, "category": "character", "jp": "ヒヨリ", "en": "Hiyori",
             "gender": "F", "pronoun": "she", "gender_status": "verified", "mode": "auto"},
            {"id": 1191, "category": "character", "jp": "リン", "en": "Rin (Derere)",
             "gender": "F", "pronoun": "she", "gender_status": "verified", "mode": "auto"},
        ],
        "nicknames.json": [{"id": 2001, "category": "nickname", "jp": "あだ名", "en": "Nickname"}],
        "guilds.json": [{"id": 3001, "category": "guild", "jp": "美食殿", "en": "Gourmet Guild"}],
        "locations.json": [{"id": 4001, "category": "term", "subtype": "location", "jp": "ランドソル", "en": "Landsol"}],
        "terms.json": terms,
        "variants.json": [{"id": 5001, "category": "variant", "jp": "正月", "en": "New Year"}],
        "units.json": {"references": {"100101": 1001}, "exceptions": {}},
        "rules.json": {
            "meta": {
                "role": "test", "updated_at": "2026-12-23", "policy": {},
                "id_ranges": {k: [1, 9999] for k in (
                    "character", "nickname_or_title", "guild", "term_or_location", "variant"
                )},
                "placeholder": dict(_SUPPORTED_PLACEHOLDER, tags=["F", "M", "PL", "IT", "U"]),
            },
            "guardrails": {
                "forbidden_rhs_patterns": [{
                    "id": "TL_NOTE_LEAK", "pattern": _SUPPORTED_RULE_PATTERN, "reason": "Translator note",
                }],
                "protected_contexts": ["Preserve source"],
            },
        },
        "honorifics.json": {
            "policy": "Preserve",
            "suffixes": [{"slot": "chan", "jp": ["ちゃん"], "en": "-chan"}],
            "suffix_lexeme_excludes": [],
            "standalone_or_kinship": [],
        },
    }
    for name, payload in files.items():
        (gdir / name).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return gdir


def _make_doc(records: list[tuple[int, list[str]]]) -> StoryDocument:
    doc = StoryDocument()
    doc.records = [Record(cid, _CMD_MAP.get(cid, f"cmd_{cid}"), list(args)) for cid, args in records]
    doc._rebuild_boxes()
    return doc


def _fake_loaded(doc: StoryDocument, *, raw: bytes = b"RAW", name: str = "story", path_id: str = "42"):
    return SimpleNamespace(
        doc=doc,
        env=object(),
        text_asset_obj=object(),
        asset_name=name,
        asset_path_id=path_id,
        raw_script_bytes=raw,
        raw_script_sha256=_sha256(raw),
        fingerprint=bundle_io.FileFingerprint(size=len(raw), mtime_ns=1, sha256=_sha256(raw)),
    )


def _run_ids(work: Path) -> set[str]:
    return {p.stem for p in (work / ".local").glob("*.json") if story_workflow.RUN.fullmatch(p.stem)}


def _git(cwd: Path, *args: str) -> str:
    # Keep the disposable repository independent of parent Git overrides and hooks.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    if proc.returncode:
        raise AssertionError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


class StoryFilesAndBundleSafetyTests(unittest.TestCase):
    def test_relative_path_rejects_traversal_and_reserved_names(self) -> None:
        self.assertEqual(story_files.validate_safe_relative_path("Auto/Misora"), "Auto/Misora")
        for bad in ("", "../x", "a/../b", "/abs", "a\\", "C:x", "CON", "CONIN$", "conout$.txt", "CLOCK$", "a/NUL.txt", "a "):
            with self.subTest(bad=bad), self.assertRaises(story_files.StoryValidationError):
                story_files.validate_safe_relative_path(bad)

    def test_atomic_preimage_refuses_replacement_disappearance_and_new_collision(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "bundle"
            target.write_bytes(b"other")
            for expected in ({"expected_dest_sha256": _sha256(b"prior")}, {"must_exist": False}):
                with self.assertRaises(story_files.StoryError):
                    story_files.write_bytes_atomic(target, b"new", **expected)
                self.assertEqual(target.read_bytes(), b"other")
            target.unlink()
            with self.assertRaises(story_files.StoryError):
                story_files.write_bytes_atomic(target, b"new", must_exist=True)
            self.assertFalse(target.exists())

    def test_reparse_guard_rejects_symlink_or_reparse_attribute(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "file.bin"
            target.write_bytes(b"ok")
            fake_stat = SimpleNamespace(st_mode=0o100644, st_file_attributes=0x0400)
            with (
                mock.patch("core.story_files.os.lstat", return_value=fake_stat),
                self.assertRaises(story_files.StoryValidationError),
            ):
                story_files.assert_no_reparse_in_path(target, must_exist=True)

    def test_atomic_publish_protects_existing_destination(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "src.bin"
            dst = root / "dst.bin"
            src.write_bytes(b"new-bytes")
            dst.write_bytes(b"old-bytes")
            with self.assertRaises(story_files.StoryValidationError):
                story_files.publish_file_atomic(src, dst, overwrite=False)
            self.assertEqual(dst.read_bytes(), b"old-bytes")
            story_files.publish_file_atomic(src, dst, overwrite=True)
            self.assertEqual(dst.read_bytes(), b"new-bytes")

    def test_open_bundle_story_rejects_ambiguous_or_unreadable_text_assets(self) -> None:
        class _Type:
            def __init__(self, name: str):
                self.name = name

        class _Obj:
            def __init__(self, path_id: int, name: str, *, fail: bool = False):
                self.type = _Type("TextAsset")
                self.path_id = path_id
                self._name = name
                self._fail = fail

            def read(self):
                if self._fail:
                    raise RuntimeError("corrupt text asset")
                return SimpleNamespace(m_Name=self._name, m_Script=b"")

        class _Env:
            def __init__(self, objs):
                self.objects = objs

        with tempfile.TemporaryDirectory() as td:
            bundle = Path(td) / "storydata_1234567.unity3d"
            bundle.write_bytes(b"fake-bundle")
            fake_unity = SimpleNamespace(load=lambda _b: _Env([_Obj(1, "a"), _Obj(2, "b")]))
            dup_pid_unity = SimpleNamespace(load=lambda _b: _Env([_Obj(1, "a"), _Obj(1, "a")]))
            unreadable_unity = SimpleNamespace(load=lambda _b: _Env([_Obj(1, "a", fail=True)]))
            for case, unity in (("ambiguous", fake_unity), ("duplicate", dup_pid_unity),
                                ("unreadable", unreadable_unity)):
                with (
                    self.subTest(case=case),
                    mock.patch("core.bundle_io.get_unitypy", return_value=unity),
                    self.assertRaises(story_bundle.StoryValidationError),
                ):
                    story_bundle.open_bundle_story(bundle)


class StoryPacketAndWorkerV4Tests(unittest.TestCase):
    def test_choices_cmd11_and_location_cmd100_extraction_and_legacy_cmd91_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            gdir = _write_minimal_v4_glossary(Path(td))
            glossary = load_v4_glossary(gdir)
            doc = _make_doc([
                (0, ["エピソード"]),
                (100, ["ランドソル"]),
                (91, ["3"]),
                (6, ["ヒヨリ", "こんにちは\\n[rub:漢字]かんじ[/rub] {0}"]),
                (11, ["選択肢A", "1"]),
                (11, ["選択肢B", "2"]),
                (11, ["99", "3"]),
            ])
            loaded = _fake_loaded(doc, raw=b"bundle-bytes")
            binding, addresses, _state, packet = story_packet.build(loaded, glossary, None)
            roles = [a["role"] for a in addresses]
            self.assertEqual(roles.count("choice"), 2)
            self.assertEqual(roles.count("location"), 1)
            self.assertNotIn("3", story_packet.sources(addresses).values())
            self.assertEqual(binding["sha"], _sha256(b"bundle-bytes"))
            # Pure-masked speaker label 'ヒヨリ' is auto-resolved host-side, so tokens stays omitted
            # when no dialogue tokens remain.
            self.assertEqual(set(packet), {"lines", "terms", "speakers", "meta"})
            self.assertEqual(packet["meta"]["title"], "エピソード")
            dialogue = next(line for line in packet["lines"].values() if line.get("role") == "dialogue")
            self.assertEqual(dialogue["who"], "ヒヨリ")
            self.assertEqual(dialogue["speaker"], 1001)

    def test_dashboard_escapes_snapshot_and_rule22_imports(self) -> None:
        html = story_workflow.dashboard.render({
            "family": "ADV", "run": "r1", "mode": "Agent", "db": "Off",
            "path": "job", "prompt": "<img src=x onerror=alert(1)>", "episodes": [],
            "complete": False,
        })
        self.assertNotIn("<img src=x", html)
        self.assertIn(r"\u003cimg", html)
        self.assertLess(html.index("await navigator.clipboard.writeText(text)"),
                        html.index("if(group===controls && mark)mark()"))
        code = (
            "import sys; import core; import core.story_kyouka; import core.story_workflow; "
            "import core.story_dashboard; "
            "assert 'tkinter' not in sys.modules and 'UnityPy' not in sys.modules"
        )
        proc = subprocess.run(
            [sys.executable, "-B", "-W", "error::SyntaxWarning", "-c", code],
            capture_output=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr.decode(errors="replace"))

    def test_dashboard_renders_complete_batched_queue_and_controls(self) -> None:
        episodes = [
            {"id": f"1000{i:03d}", "title": f"title <{i}>", "lines": 2, "voices": 1,
             "status": ("Installed", "Ready", "Pending", "Isolated", "Held")[i % 5],
             "batch": f"b{i // 10 + 1:02d}", "reason": "review" if i % 5 == 3 else "", "flags": i % 2}
            for i in range(57)
        ]
        batches = [{"id": f"b{i:02d}", "count": 10, "prompt": f"prompt {i} <safe>",
                    "folder": f"exchange/run/b{i:02d}", "zip": f"zips/run/b{i:02d}.zip",
                    "web_url": f"https://example.invalid/run/b{i:02d}"} for i in range(1, 7)]
        html = story_dashboard.render({"family": "ADV", "run": "r1", "mode": "Hybrid", "db": "Off",
                                       "wrap": "Wrap ON", "episodes": episodes, "batches": batches,
                                       "complete": False})
        self.assertEqual(html.count('"id": "1000'), 57)
        self.assertEqual(html.count('"id": "b'), 6)
        self.assertIn(r"title \u003c0\u003e", html)
        self.assertNotIn("title <0>", html)
        self.assertIn("textContent", html)
        self.assertNotIn("innerHTML", html)
        for label in ("All", "Installed", "Ready", "Pending", "Isolated", "Held", "Copy Agent Prompt",
                      "Copy Folder", "Copy ZIP Path", "View prompt", "Search episodes", "Review Flags"):
            self.assertIn(label, html)
        self.assertIn("retry-isolated", html)
        self.assertIn("Wrap ON", html)
        minimal = story_dashboard.render({"family": "ADV", "run": "legacy", "mode": "Agent", "episodes": []})
        self.assertIn("legacy", minimal)

    def test_partition_and_dispatch_option_guards(self) -> None:
        ids = ["1000001", "1000002", "1000003"]
        self.assertEqual(story_workflow.partition_episodes(ids, ADV, batch_size=2),
                         [("b01", ["1000001", "1000002"]), ("b02", ["1000003"])])
        oversized = [f"100000{i}" for i in range(1, 6)]
        batches = story_workflow.partition_episodes(oversized, ADV, batch_size=2)
        self.assertEqual([sid for _, batch in batches for sid in batch], oversized)
        self.assertEqual([len(batch) for _, batch in batches], [2, 2, 1])
        self.assertEqual([bid for bid, _ in batches], ["b01", "b02", "b03"])
        for size in (0, -1, 501):
            with self.subTest(size=size), self.assertRaises(ValueError):
                story_workflow._dispatch_options("hybrid", size, False)
        with self.assertRaises(ValueError):
            story_workflow._dispatch_options("agent", 2, False)
        with self.assertRaisesRegex(ValueError, "--web-publish and --no-web-publish require --via hybrid"):
            story_workflow._dispatch_options("web", None, True)
        story_workflow._dispatch_options("hybrid", 2, True)
        with self.assertRaises(ValueError):
            story_workflow.main(["new", "--via", "agent", "--batch-size", "1"])
        with self.assertRaisesRegex(ValueError, "require new, resume or retry-isolated"):
            story_workflow.main(["status", "--batch-size", "1"])
        with self.assertRaisesRegex(ValueError, "--web-publish and --no-web-publish require --via hybrid"):
            story_workflow.main(["new", "--via", "web", "--web-publish"])

    def test_phase4_token_config_direct_reply_and_oversized_contract(self) -> None:
        short = {"lines": {"1": {"text": "Hello"}}, "speakers": {}, "terms": {}, "term_rules": {},
                 "tokens": {}, "meta": {}}
        long = {"lines": {"1": {"text": ("Hello " * 400) + "こんにちは" * 400}},
                "speakers": {"ヒヨリ": "Hiyori"}, "terms": {"魔石": "Magic Stone"},
                "term_rules": {}, "tokens": {}, "meta": {"title": "長い会話"}}
        short_tokens = story_workflow.estimate_episode_tokens(short)
        long_tokens = story_workflow.estimate_episode_tokens(long)
        self.assertGreater(long_tokens, short_tokens)
        self.assertGreaterEqual(short_tokens, 500)

        ids = ["1000001", "1000002", "1000003"]
        token_map = {"1000001": 2000, "1000002": 2000, "1000003": 50000}
        groups = story_workflow.partition_episodes_by_tokens(
            ids, ADV, token_map, batch_tokens=4000)
        covered = [sid for _bid, batch, _estimate, _oversized in groups for sid in batch]
        self.assertEqual(covered, sorted(ids))
        oversized = [row for row in groups if row[3]]
        self.assertTrue(oversized)
        self.assertEqual(len(oversized[0][1]), 1)
        self.assertTrue(oversized[0][1][0] in ids)

        for key in story_workflow._TOKEN_BUDGET_KEYS:
            for bad in (True, 3999, 500001, 4000.0, "45000", None):
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    story_workflow.validate_batch_tokens(bad, field=key)
            self.assertEqual(story_workflow.validate_batch_tokens(4000, field=key), 4000)
            self.assertEqual(story_workflow.validate_batch_tokens(500000, field=key), 500000)

        with tempfile.TemporaryDirectory() as td:
            config = Path(td) / "misora_config.json"
            saved = story_workflow.save_workflow_config(config, {
                "hybrid_batch_tokens": 41000,
                "zip_batch_tokens": 31000,
                "web_batch_tokens": 26000,
            })
            self.assertEqual(saved["hybrid_batch_tokens"], 41000)
            loaded = story_workflow.load_misora_config(config)["story_workflow"]
            self.assertEqual(loaded["zip_batch_tokens"], 31000)
            resolved, sources = story_workflow.resolve_workflow_paths(
                loaded, env={}, cli={}, raw_config={"story_workflow": loaded},
                repo_root=Path(td), allow_auto=False)
            self.assertEqual(resolved.hybrid_batch_tokens, 41000)
            self.assertEqual(resolved.zip_batch_tokens, 31000)
            self.assertEqual(resolved.web_batch_tokens, 26000)
            self.assertEqual(sources["web_batch_tokens"], "saved")

        for bad in (True, 3999, 500001, 4000.0, "4000"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                story_workflow.normalize_workflow_config({"hybrid_batch_tokens": bad})

        valid = b"@v4\n@1\nHello @@Hiyori\n@hold 2\nWaiting for cast\n@end\n"
        parsed = story_worker.decode_episode_reply(valid)
        self.assertEqual(parsed["lines"]["1"], "Hello @@Hiyori")
        self.assertEqual(
            story_worker.parse_direct_block_reply(valid.decode("utf-8"))["lines"]["1"],
            "Hello @@Hiyori",
        )
        leading_escape = b"@v4\n@1\n@@Hello\n@end\n"
        self.assertEqual(story_worker.decode_episode_reply(leading_escape)["lines"]["1"], "@Hello")
        self.assertEqual(
            story_worker.parse_direct_block_reply(leading_escape.decode("utf-8"))["lines"]["1"],
            "@Hello",
        )
        self.assertEqual(parsed["hold"]["2"], "Waiting for cast")
        self.assertEqual(story_worker.decode_episode_reply(b'{"version":4,"lines":{"1":"Hello"}}')["lines"]["1"], "Hello")
        for bad in (
            b"@batch deadbeef\n@1\nHello\n@end\n",
            b"@1\nHello",
            b"@1\nHello\n@1\nAgain\n@end\n",
            b"@1\nFirst\nSecond\n@end\n",
            b"@1\nHello\r@end\n",
            b"@1\nHello\0\n@end\n",
            b"@1\nHello\n@end\ntrailing",
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                story_worker.decode_episode_reply(bad)

        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "reply.zip"
            same_json = story_worker.encode({"version": 4, "lines": {"1": "Hello"}})
            same_txt = b"@v4\n@1\nHello\n@end\n"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("results/1000001.json", same_json)
                zf.writestr("results/1000001.txt", same_txt)
            self.assertIn("1000001.json", story_workflow._read_zip(
                archive, {"1000001.json": "1000001"}))
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("results/1000001.json", same_json)
                zf.writestr("results/1000001.txt", b"@v4\n@1\nDifferent\n@end\n")
            with self.assertRaisesRegex(ValueError, "conflicting"):
                story_workflow._read_zip(archive, {"1000001.json": "1000001"})

    def test_worker_json_bounds_duplicates_and_v4_mask_ruby_variable_checks(self) -> None:
        self.assertEqual(story_worker.decode(story_worker.encode({"ok": "✓"})), {"ok": "✓"})
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            story_worker.decode(b'{"x":1,"x":2}')
        with self.assertRaisesRegex(ValueError, "8 MiB"):
            story_worker.decode(b" " * (story_worker.LIMIT + 1))

        with self.assertRaises(ValueError):
            story_worker.check_ruby("[rub:漢字]")
        story_worker.check_ruby("[rub:漢字]かんじ[/rub]")

        with tempfile.TemporaryDirectory() as td:
            gdir = _write_minimal_v4_glossary(Path(td))
            glossary = load_v4_glossary(gdir)
            a = Assignment(glossary, None)
            a.add("l1", "ランドソルへようこそ {0}", context="dialogue")
            a.add("l2", "ヒヨリの声", context="dialogue")
            state = a.dump_state()
            pkt = story_worker.decode(a.payload().encode())
            replay = Assignment.from_state(glossary, state, expected_digest=state_digest(state))
            srcs = {"l1": "ランドソルへようこそ {0}", "l2": "ヒヨリの声"}

            # Tampered mask ownership/count across segments fails closed.
            bad_lines = {k: v["text"] for k, v in pkt["lines"].items()}
            bad_lines["l1"], bad_lines["l2"] = bad_lines["l2"], bad_lines["l1"]
            with self.assertRaisesRegex(ValueError, "mask ownership"):
                story_worker.audit(pkt, {"version": 4, "lines": bad_lines}, replay, srcs)

            # Valid reply restores masks cleanly with no leftover [[G_...]].
            good_lines = {
                k: " ".join(story_worker.MASK.findall(v["text"])) + (" Welcome {0}" if "{0}" in v["text"] else " voice")
                for k, v in pkt["lines"].items()
            }
            restored, flags = story_worker.audit(pkt, {"version": 4, "lines": good_lines}, replay, srcs)
            self.assertEqual(flags, {})
            for text in restored.values():
                self.assertNotIn("[[G_", text)

    def test_fresh_worker_import_has_no_tk_or_unitypy(self) -> None:
        code = (
            "import sys; import core.story_worker; "
            "assert 'tkinter' not in sys.modules and 'UnityPy' not in sys.modules"
        )
        probe = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, check=False)
        self.assertEqual(probe.returncode, 0, probe.stderr.decode(errors="replace"))


class StoryWorkflowLifecycleAndRoutesTests(unittest.TestCase):
    def _setup_workspace(self, tmp: Path):
        cdn = tmp / "cdn"
        tl = tmp / "tl"
        work = tmp / "work"
        cfg = tmp / "misora_config.json"
        ab = cdn / "a" / "storydata" / "assetbundle"
        ab.mkdir(parents=True)
        (cdn / "manifests" / "10071810").mkdir(parents=True)
        _write_minimal_v4_glossary(tl)
        (tl / "src" / "BepInEx" / "Translation" / "en" / "RedirectedResources").mkdir(parents=True)

        bundles = {}
        manifest_lines = []
        for sid in ("1000001", "1000002", "1000003"):
            data = f"bundle-{sid}".encode()
            p = cdn / "a" / f"storydata_{sid}.unity3d"
            p.write_bytes(data)
            (ab / f"{sid}.unity3d").write_bytes(data)
            bundles[sid] = p
            manifest_lines.append(
                f"a/storydata_{sid}.unity3d,{hashlib.md5(data).hexdigest()},0000000000000000,common,{len(data)},"
            )
        (cdn / "manifests" / "10071810" / "storydata2_assetmanifest").write_text(
            "\n".join(manifest_lines) + "\n", encoding="utf-8"
        )
        db = tmp / "master_cdb_derived.db"
        with closing(sqlite3.connect(db)) as conn:
            conn.executescript("""
                CREATE TABLE unit_data (unit_id INTEGER, unit_name TEXT, kana TEXT);
                CREATE TABLE unit_profile (unit_id INTEGER, voice TEXT);
                INSERT INTO unit_data VALUES (100101, 'ヒヨリ', 'ヒヨリ');
            """)
        return cdn, tl, work, cfg, db, bundles

    def _fake_opened_ctx(self, docs_by_sid: dict[str, StoryDocument]):
        @contextmanager
        def _cm(path, family=ADV, sid=None):
            p = Path(path)
            raw = p.read_bytes()
            self.assertIs(family, ADV)
            self.assertEqual(sid, next(k for k in docs_by_sid if k in p.name))
            yield _fake_loaded(docs_by_sid[sid], raw=raw, name=f"storydata_{sid}", path_id="1")
        return _cm

    def _valid_reply(self, pkt: dict) -> dict:
        return {
            "version": 4,
            "lines": {
                k: (" ".join(story_worker.MASK.findall(v["text"])) + " EN_LINE").strip()
                for k, v in pkt["lines"].items()
            },
        }

    def _setup_typed_workspace(self, tmp: Path):
        cdn, tl, work, cfg = tmp / "cdn", tmp / "tl", tmp / "work", tmp / "misora_config.json"
        resources = tl / "src" / "BepInEx" / "Translation" / "en" / "RedirectedResources"
        resources.mkdir(parents=True)
        _write_minimal_v4_glossary(tl)
        specs = {
            "lipsync": ("lipsyncothers", "lipsyncothers_lipsync_love_1812.unity3d"),
            "movie": ("storydata", "storydata_movie_900672401.unity3d"),
        }
        docs = {}
        for kind, (group, filename) in specs.items():
            data = (kind + "-bundle").encode()
            path = cdn / "a" / group / "assetbundle" / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            manifest = cdn / "manifests" / "10071810" / (group + "2_assetmanifest")
            manifest.parent.mkdir(parents=True, exist_ok=True)
            manifest.write_text(
                f"a/{filename},{hashlib.md5(data).hexdigest()},0000000000000000,common,{len(data)},\n",
                encoding="utf-8",
            )
            if kind == "lipsync":
                docs["love_1812"] = LipSyncOthersDocument.from_typetree(
                    {"recordList": [
                        {"lines": "日本語\\nphysical\nbreak", "is_enable": True},
                        {"lines": "lines", "is_enable": True},
                        {"lines": "disabled", "is_enable": False},
                        {"lines": "English only", "is_enable": True},
                    ]}, filename=filename, require_japanese=True,
                )
            else:
                docs["movie_900672401"] = SubtitleDocument.from_typetree(
                    {"recordList": [
                        {"startTime": 0.10000000149, "endTime": 1.20000004768, "text": "日本語"},
                        {"startTime": 1.2, "endTime": 2.4, "text": "English"},
                    ]}, filename=filename,
                )
        return cdn, tl, work, cfg, docs

    def test_lipsync_movie_cli_lifecycles_infer_family_and_preserve_data(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cdn, tl, work, cfg, docs = self._setup_typed_workspace(tmp)
            base = ["--cdn-root", str(cdn), "--translation-root", str(tl),
                    "--work-dir", str(work), "--config", str(cfg), "--no-open"]

            @contextmanager
            def _typed_open(path, family=None, sid=None):
                sid = sid or next(k for k in docs if k in Path(path).name)
                doc = docs[sid]
                raw = Path(path).read_bytes()
                meta = doc.meta
                loaded = SimpleNamespace(
                    doc=doc, env=object(), mb_obj=object(), text_asset_obj=object(),
                    asset_name=getattr(meta, "asset_name", "LipSyncOthersData"),
                    asset_path_id=getattr(meta, "path_id", 1), raw_script_bytes=raw,
                    raw_script_sha256=_sha256(raw),
                    fingerprint=bundle_io.FileFingerprint(size=len(raw), mtime_ns=1, sha256=_sha256(raw)),
                )
                yield loaded

            def _install(sid, source, output, binding, addresses, restored, wrap, journal, occupied,
                         *, report_movie=None, run_id=None):
                doc = docs[sid]
                family = LIPSYNC if sid.startswith(("love_", "shiori_", "gacha_")) else MOVIE
                loaded = SimpleNamespace(doc=doc)
                diagnostics = story_apply.patch_rows(loaded, family, addresses, restored)
                if report_movie is not None:
                    report_movie(diagnostics)
                output.mkdir(parents=True, exist_ok=True)
                dest = output / ("storydata_" + sid + ".unity3d" if family is MOVIE else
                                 "lipsyncothers_lipsync_" + sid + ".unity3d")
                payload = ("installed-" + sid).encode()
                dest.write_bytes(payload)
                receipt = {"sha": _sha256(payload), "file": dest.name, "state": "installed"}
                if run_id is not None:
                    receipt.update(sid=sid, source_sha=binding["sha"], run=run_id)
                story_worker.save(journal, receipt)

            with (mock.patch("core.story_workflow.opened", side_effect=_typed_open),
                  mock.patch("core.story_workflow.inspect_lipsync_bundle",
                             return_value=SimpleNamespace(status="translatable", message="")),
                  mock.patch("core.story_apply.install", side_effect=_install)):
                # LipSync: dummy, placeholder, disabled and non-JP rows stay out of the packet.
                self.assertEqual(story_workflow.main([
                    "new", "--type", "lipsync", "--via", "agent", "--no-db",
                    "--ids", "love_1812,home_1001", *base,
                ]), 0)
                (lip_run,) = _run_ids(work)
                lip_record = json.loads((work / ".local" / f"{lip_run}.json").read_text(encoding="utf-8"))
                lip_sid = "love_1812"
                lip_packet = story_worker.read(work / "jobs" / lip_run / f"{lip_sid}.packet")
                self.assertEqual(len(lip_packet["lines"]), 3)
                self.assertEqual(story_workflow.main(["apply", "--run", lip_run, *base]), 2)
                response = self._valid_reply(lip_packet)
                result = work / "exchange" / lip_run / "results" / f"{lip_record['bindings'][lip_sid]['file']}.json"
                result.write_text(json.dumps(response), encoding="utf-8")
                self.assertEqual(story_workflow.main(["apply", "--run", lip_run, *base]), 0)
                self.assertIn("\\n", docs[lip_sid].all_records[0].lines)
                self.assertIn("\n", docs[lip_sid].all_records[0].lines)
                self.assertEqual(story_workflow.main(["undo", "--run", lip_run, "--yes", *base]), 0)

                # Movie: result via ZIP collect, inferred family, cue review and float32 timing.
                times = [(struct.pack("<f", r.start_time), struct.pack("<f", r.end_time))
                         for r in docs["movie_900672401"].rows]
                self.assertEqual(story_workflow.main([
                    "new", "--type", "movie", "--via", "zip", "--no-db",
                    "--ids", "movie_900672401", *base,
                ]), 0)
                (movie_run,) = _run_ids(work) - {lip_run}
                packet = story_worker.read(work / "jobs" / movie_run / "movie_900672401.packet")
                returned = tmp / "returned.zip"
                with zipfile.ZipFile(returned, "w") as archive:
                    record = json.loads((work / ".local" / f"{movie_run}.json").read_text(encoding="utf-8"))
                    binding = record["bindings"]["movie_900672401"]
                    reply = self._valid_reply(packet)
                    for key, value in packet["lines"].items():
                        if value["text"] == "English":
                            reply["lines"][key] = "English"
                    archive.writestr(f"results/{binding['file']}.json", json.dumps(reply))
                self.assertEqual(story_workflow.main(["collect", "--run", movie_run, "--zip", str(returned), *base]), 0)
                review_path = work / "jobs" / movie_run / "movie_900672401.review.json"
                review = json.loads(review_path.read_text(encoding="utf-8"))
                self.assertEqual(len(review["cues"]), 2)
                self.assertTrue(any("NON_JP" in cue["flags"] for cue in review["cues"]))
                self.assertEqual(docs["movie_900672401"].rows[1].text, "English")
                self.assertEqual(times, [(struct.pack("<f", r.start_time), struct.pack("<f", r.end_time))
                                         for r in docs["movie_900672401"].rows])
                status_before = StoryKyoukaContractTests._file_snapshot(cdn, tl, work)
                self.assertEqual(story_workflow.main(["status", "--run", movie_run, *base]), 0)
                self.assertEqual(StoryKyoukaContractTests._file_snapshot(cdn, tl, work), status_before)
                with self.assertRaisesRegex(ValueError, "run family mismatch"):
                    story_workflow.main(["apply", "--run", movie_run, "--type", "lipsync", *base])
                self.assertEqual(story_workflow.main(["undo", "--run", movie_run, "--yes", *base]), 0)

    def test_apply_reconciles_pending_receipts_before_and_after_publish(self) -> None:
        for sid, published in (("1000001", False), ("1000002", True)):
            with self.subTest(published=published), tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                cdn, tl, work, cfg, _db, _bundles = self._setup_workspace(tmp)
                docs = {sid: _make_doc([(0, ["題名"]), (6, ["ヒヨリ", "おはよう"])])}
                base = [
                    "--cdn-root", str(cdn), "--translation-root", str(tl),
                    "--work-dir", str(work), "--config", str(cfg), "--no-db", "--no-open",
                ]
                with mock.patch("core.story_workflow.opened", self._fake_opened_ctx(docs)):
                    self.assertEqual(story_workflow.main([
                        "new", "--via", "agent", "--ids", sid, *base,
                    ]), 0)
                    (run,) = _run_ids(work)
                    record = json.loads((work / ".local" / f"{run}.json").read_text(encoding="utf-8"))
                    binding = record["bindings"][sid]
                    result = work / "exchange" / run / "results" / f"{binding['file']}.json"
                    if not published:
                        packet = story_worker.read(work / "jobs" / run / f"{sid}.packet")
                        result.write_text(json.dumps(self._valid_reply(packet), ensure_ascii=False), encoding="utf-8")
                    output = tl / "src" / "BepInEx" / "Translation" / "en" / "RedirectedResources" / "Auto" / "Misora"
                    dest = output / ADV.filename(sid)
                    receipt_path = work / ".local" / run / f"{sid}.json"
                    payload = f"published {sid}".encode()
                    receipt = {
                        "sha": _sha256(payload), "file": dest.name, "state": "pending",
                        "sid": sid, "source_sha": binding["sha"], "run": run,
                    }
                    story_worker.save(receipt_path, receipt)
                    if published:
                        output.mkdir(parents=True)
                        dest.write_bytes(payload)

                    if published:
                        self.assertEqual(story_workflow.main(["apply", "--run", run, *base]), 0)
                        self.assertEqual(story_worker.read(receipt_path)["state"], "installed")
                        self.assertEqual(dest.read_bytes(), payload)
                    else:
                        def fake_rebuild(_source, scratch, _binding, _addresses, _restored, _wrap,
                                         *, sid=None, payload=payload):
                            scratch.write_bytes(payload)

                        with mock.patch("core.story_apply.rebuild", side_effect=fake_rebuild):
                            self.assertEqual(story_workflow.main(["apply", "--run", run, *base]), 0)
                        self.assertEqual(story_worker.read(receipt_path)["state"], "installed")
                        self.assertEqual(dest.read_bytes(), payload)

    def test_agent_zip_web_routes_offline_apply_drift_and_receipt_undo(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cdn, tl, work, cfg, db, _bundles = self._setup_workspace(tmp)
            docs = {
                "1000001": _make_doc([(0, ["題名"]), (6, ["ヒヨリ", "おはよう"]), (11, ["はい", "1"])]),
                "1000002": _make_doc([(100, ["ランドソル"]), (6, ["ナレーション", "物語"])]),
                "1000003": _make_doc([(100, ["ランドソル"]), (11, ["いいえ", "2"])]),
            }
            out_dir = tl / "src" / "BepInEx" / "Translation" / "en" / "RedirectedResources" / "Auto" / "Misora"

            def _fake_install(sid, source, output, binding, addresses, restored, wrap, journal, occupied,
                              *, run_id=None, report_movie=None):
                output.mkdir(parents=True, exist_ok=True)
                dest = output / f"storydata_{sid}.unity3d"
                payload = f"installed-{sid}".encode()
                dest.write_bytes(payload)
                receipt = {"sha": _sha256(payload), "file": dest.name, "state": "installed"}
                if run_id is not None:
                    receipt.update(sid=sid, source_sha=binding["sha"], run=run_id)
                story_worker.save(journal, receipt)

            with (
                mock.patch("core.story_workflow.opened", self._fake_opened_ctx(docs)),
                mock.patch("core.story_workflow.units.resolve", wraps=story_workflow.units.resolve) as resolve_units,
                mock.patch("core.story_apply.install", side_effect=_fake_install),
            ):
                base = [
                    "--cdn-root", str(cdn), "--translation-root", str(tl),
                    "--work-dir", str(work), "--config", str(cfg), "--no-open",
                ]
                # 1. Legacy pre-v4 job isolation
                (work / ".local").mkdir(parents=True, exist_ok=True)
                legacy = "20260101-0123456789"
                (work / ".local" / f"{legacy}.json").write_text(
                    json.dumps({"run": legacy, "root": str(out_dir.parents[1].resolve()),
                                "version": 2, "bindings": {}}),
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(ValueError, "Pre-v4 job"):
                    story_workflow.main(["apply", "--run", legacy, *base])

                # A stale explicit DB must not leave the episode busy.
                with self.assertRaisesRegex(ValueError, "--master-db"):
                    story_workflow.main([
                        "new", "--ids", "1000001", "--master-db", str(tmp / "missing.db"), *base,
                    ])
                self.assertEqual(_run_ids(work), {legacy})

                # Dispatch through real SQLite, then repeat apply with the DB gone.
                rc = story_workflow.main([
                    "new", "--via", "agent", "--ids", "1000001,1000002",
                    "--master-db", str(db), *base,
                ])
                self.assertEqual(rc, 0)
                resolve_units.assert_called_once_with(db, mock.ANY, no_db=False)
                (run_id,) = _run_ids(work) - {legacy}
                record = json.loads((work / ".local" / f"{run_id}.json").read_text(encoding="utf-8"))
                ex = work / "exchange" / run_id
                for meta in record["bindings"].values():
                    pkt = json.loads((ex / "packets" / f"{meta['file']}.json").read_text(encoding="utf-8"))
                    (ex / "results" / f"{meta['file']}.json").write_text(
                        json.dumps(self._valid_reply(pkt), ensure_ascii=False), encoding="utf-8"
                    )
                db.unlink()
                resolve_units.reset_mock()
                self.assertEqual(story_workflow.main(["apply", "--run", run_id, *base]), 0)
                self.assertEqual(story_workflow.main(["apply", "--run", run_id, *base]), 0)
                resolve_units.assert_not_called()
                self.assertTrue((out_dir / "storydata_1000001.unity3d").is_file())

                # Repeated undo succeeds idempotently.
                self.assertEqual(story_workflow.main(["undo", "--run", run_id, "--yes", *base]), 0)
                self.assertFalse((out_dir / "storydata_1000001.unity3d").exists())
                self.assertEqual(story_workflow.main(["undo", "--run", run_id, "--yes", *base]), 0)

                # Explicit --no-db ZIP route + collect
                before_runs = _run_ids(work)
                rc_zip = story_workflow.main([
                    "new", "--via", "zip", "--ids", "1000002,1000003", "--no-db", *base,
                ])
                self.assertEqual(rc_zip, 0)
                (zip_run,) = _run_ids(work) - before_runs
                zip_path = next(work.glob(f"{zip_run}-*.zip"))
                ret_zip = tmp / "returned.zip"
                with zipfile.ZipFile(zip_path) as zin, zipfile.ZipFile(ret_zip, "w") as zout:
                    for name in zin.namelist():
                        if name.startswith("packets/"):
                            pkt = json.loads(zin.read(name).decode("utf-8"))
                            reply = self._valid_reply(pkt)
                            if "1000002" in Path(name).name:
                                reply["lines"][next(iter(reply["lines"]))] = "@batch deadbeef"
                            zout.writestr("results/" + Path(name).name, json.dumps(reply))
                self.assertEqual(story_workflow.main(["collect", "--run", zip_run, "--zip", str(ret_zip), *base]), 2)
                zip_ledger = story_worker.read(work / ".local" / "isolation.json")
                self.assertEqual(zip_ledger["adv:1000002"]["state"], "open")
                self.assertTrue((out_dir / "storydata_1000003.unity3d").is_file())

                # An installed receipt alone cannot authorize a modified output.
                edited = out_dir / "storydata_1000003.unity3d"
                self.assertTrue(edited.is_file())
                edited.write_bytes(b"tampered")
                self.assertEqual(story_workflow.main(["apply", "--run", zip_run, *base]), 1)
                self.assertEqual(edited.read_bytes(), b"tampered")

                # Changed glossary uses bound snapshot transparently; removing snapshot fails closed
                _write_minimal_v4_glossary(tl, extra_term=("魔物", "Monster"))
                self.assertEqual(story_workflow.main(["apply", "--run", zip_run, *base]), 1)
                snap_dir = work / ".local" / "glossary_snapshots"
                self.assertTrue(snap_dir.is_dir())
                for snap in snap_dir.glob("*.json"):
                    snap.unlink()
                with self.assertRaisesRegex(ValueError, "glossary changed"):
                    story_workflow.main(["apply", "--run", zip_run, *base])

                # Edited output blocks undo
                self.assertEqual(story_workflow.main(["undo", "--run", zip_run, "--yes", *base]), 1)
                self.assertEqual(edited.read_bytes(), b"tampered")

                # Bare-git web route validation
                remote = tmp / "remote.git"
                remote.mkdir()
                _git(remote, "init", "--bare", "-b", "main")
                web_repo = tmp / "web_repo"
                _git(tmp, "clone", str(remote), str(web_repo))
                _git(web_repo, "config", "user.email", "test@example.invalid")
                _git(web_repo, "config", "user.name", "Test User")
                (web_repo / "README.md").write_text("seed\n", encoding="utf-8")
                _git(web_repo, "add", "README.md")
                _git(web_repo, "commit", "-m", "seed")
                _git(web_repo, "push", "-u", "origin", "main")
                _git(web_repo, "remote", "set-url", "origin", "https://github.com/example/story-web.git")
                _git(web_repo, "remote", "set-url", "--push", "origin", str(remote))
                with mock.patch("core.story_workflow._git", side_effect=_git):
                    directory, slug = story_workflow._validate_web_repo(
                        web_repo, None, ((tl, "TL"), (cdn, "CDN"), (work, "work_dir"))
                    )
                self.assertEqual(directory.resolve(), web_repo.resolve())
                self.assertEqual(slug, "example/story-web")

    def test_web_partial_collect_installs_and_quarantines_wire_echo(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cdn, tl, work, cfg, _db, _ = self._setup_workspace(tmp)
            remote = tmp / "remote.git"
            remote.mkdir()
            _git(remote, "init", "--bare", "-b", "main")
            web_repo = tmp / "web_repo"
            _git(tmp, "clone", str(remote), str(web_repo))
            _git(web_repo, "config", "user.email", "test@example.invalid")
            _git(web_repo, "config", "user.name", "Test User")
            (web_repo / "README.md").write_text("seed\n", encoding="utf-8")
            _git(web_repo, "add", "README.md")
            _git(web_repo, "commit", "-m", "seed")
            _git(web_repo, "push", "-u", "origin", "main")
            github_url = "https://github.com/example/story-web.git"
            _git(web_repo, "remote", "set-url", "origin", str(remote))
            _git(web_repo, "remote", "set-url", "--push", "origin", str(remote))
            docs = {"1000001": _make_doc([(0, ["Title"]), (6, ["ヒヨリ", "おはよう"])]),
                    "1000002": _make_doc([(0, ["Title"]), (6, ["ヒヨリ", "こんにちは"])])}
            installed = []

            def install(sid, source, output, binding, addresses, restored, wrap, journal, occupied,
                        *, run_id=None, report_movie=None):
                installed.append(sid)
                output.mkdir(parents=True, exist_ok=True)
                target = output / f"storydata_{sid}.unity3d"
                target.write_bytes(f"installed-{sid}".encode())
                story_worker.save(journal, {"sha": _sha256(target.read_bytes()), "file": target.name,
                                             "state": "installed", "sid": sid,
                                             "source_sha": binding["sha"], "run": run_id})

            base = ["--cdn-root", str(cdn), "--translation-root", str(tl), "--work-dir", str(work),
                    "--config", str(cfg), "--web-repo-dir", str(web_repo), "--web-repo", "example/story-web",
                    "--no-open", "--no-db"]
            def local_github_git(repo, *args, **kwargs):
                if args[:2] == ("remote", "get-url"):
                    return github_url + "\n"
                return _git(Path(repo), *args)

            with (mock.patch("core.story_workflow.opened", self._fake_opened_ctx(docs)),
                  mock.patch("core.story_apply.install", side_effect=install),
                  mock.patch("core.story_workflow._git", side_effect=local_github_git)):
                self.assertEqual(story_workflow.main(["new", "--ids", "1000001,1000002", "--via", "web", *base]), 0)
                (run,) = _run_ids(work)
                record = story_worker.read(work / ".local" / f"{run}.json")
                packets = {}
                for sid, binding in record["bindings"].items():
                    packet = story_worker.read(work / "jobs" / run / f"{sid}.packet")
                    packets[sid] = packet
                    reply = self._valid_reply(packet)
                    if sid == "1000002":
                        reply["lines"][next(iter(reply["lines"]))] = "@batch deadbeef"
                    result = web_repo / record["exchange"] / "results" / f"{binding['file']}.json"
                    result.parent.mkdir(parents=True, exist_ok=True)
                    result.write_bytes(story_worker.encode(reply))
                _git(web_repo, "add", record["exchange"])
                _git(web_repo, "commit", "-m", "return partial story results")
                _git(web_repo, "push", "origin", "main")
                self.assertEqual(story_workflow.main(["collect", "--run", run, *base]), 2)
                self.assertEqual(installed, ["1000001"])
                ledger = story_worker.read(work / ".local" / "isolation.json")
                case = ledger["adv:1000002"]
                self.assertEqual(case["state"], "open")
                self.assertTrue(case["preserved_lines"])

    def test_hybrid_midrun_collect_preserves_in_progress_batch_and_completes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cdn, tl, work, cfg, _db, _bundles = self._setup_workspace(tmp)
            remote = tmp / "remote.git"
            remote.mkdir()
            _git(remote, "init", "--bare", "-b", "main")
            web_repo = tmp / "web_repo"
            _git(tmp, "clone", str(remote), str(web_repo))
            _git(web_repo, "config", "user.email", "test@example.invalid")
            _git(web_repo, "config", "user.name", "Test User")
            (web_repo / "README.md").write_text("seed\n", encoding="utf-8")
            _git(web_repo, "add", "README.md")
            _git(web_repo, "commit", "-m", "seed")
            _git(web_repo, "push", "-u", "origin", "main")
            github_url = "https://github.com/example/story-web.git"
            docs = {
                "1000001": _make_doc([(0, ["Title"]), (6, ["ヒヨリ", "おはよう"])]),
                "1000002": _make_doc([(0, ["Title"]), (6, ["ヒヨリ", "こんにちは"])]),
            }
            installed = []

            def install(sid, source, output, binding, addresses, restored, wrap, journal, occupied,
                        *, run_id=None, report_movie=None):
                installed.append(sid)
                output.mkdir(parents=True, exist_ok=True)
                target = output / f"storydata_{sid}.unity3d"
                payload = f"installed-{sid}".encode()
                target.write_bytes(payload)
                story_worker.save(journal, {"sha": _sha256(payload), "file": target.name,
                                             "state": "installed", "sid": sid,
                                             "source_sha": binding["sha"], "run": run_id})

            base = ["--cdn-root", str(cdn), "--translation-root", str(tl), "--work-dir", str(work),
                    "--config", str(cfg), "--web-repo-dir", str(web_repo), "--web-repo", "example/story-web",
                    "--no-open", "--no-db"]
            def local_github_git(repo, *args, **kwargs):
                if args[:2] == ("remote", "get-url"):
                    return github_url + "\n"
                return _git(Path(repo), *args)

            with (mock.patch("core.story_workflow.opened", self._fake_opened_ctx(docs)),
                  mock.patch("core.story_apply.install", side_effect=install),
                  mock.patch("core.story_workflow._git", side_effect=local_github_git)):
                self.assertEqual(story_workflow.main([
                    "new", "--ids", "1000001,1000002", "--via", "hybrid", "--batch-size", "1",
                    "--web-publish", *base,
                ]), 0)
                self.assertEqual(_git(remote, "rev-list", "--count", "main").strip(), "2")
                (run,) = _run_ids(work)
                record = story_worker.read(work / ".local" / f"{run}.json")
                self.assertEqual(set(record["batches"]), {"b01"})
                self.assertEqual(set(record["segments"]), {"w01", "w02"})
                for bid in record["batches"]:
                    folder = work / "exchange" / run / bid
                    self.assertTrue((folder / "ASSIGNMENT.json").is_file())
                for wid in record["segments"]:
                    self.assertTrue((work / "zips" / run / f"{wid}.zip").is_file())
                first = next(sid for sid, binding in record["bindings"].items() if binding["segment"] == "w01")
                pending = next(sid for sid, binding in record["bindings"].items() if binding["segment"] == "w02")
                first_packet = story_worker.read(work / "jobs" / run / f"{first}.packet")
                story_worker.save(work / "exchange" / run / "b01" / "results" / f"{record['bindings'][first]['file']}.json",
                                  self._valid_reply(first_packet))
                pending_folder = work / "exchange" / run / "b01"
                out_file = pending_folder / "_out.txt"
                out_file.write_bytes(b"unfinished output\r\n")
                pending_meta = record["bindings"][pending]
                checkpoint = pending_folder / "results" / f".ckpt_{pending_meta['file']}.json"
                checkpoint.write_bytes(story_worker.encode({
                    "job": record["batches"]["b01"]["agent_hash"], "t": {}, "hold": {},
                }))
                before_out, before_checkpoint = out_file.read_bytes(), checkpoint.read_bytes()
                dashboard = work / "dashboards" / "latest_dashboard.html"
                per_run_dashboard = work / "dashboards" / run / "story_dashboard.html"
                self.assertEqual(story_workflow.main(["apply", "--run", run, *base]), 2)
                partial = story_worker.read(work / ".local" / f"{run}.json")
                self.assertTrue(partial["active"])
                self.assertEqual(installed, [first])
                self.assertEqual(out_file.read_bytes(), before_out)
                self.assertEqual(checkpoint.read_bytes(), before_checkpoint)
                self.assertTrue(dashboard.is_file())
                self.assertFalse(per_run_dashboard.exists())
                self.assertIn(b'"Installed"', dashboard.read_bytes())
                second_packet = story_worker.read(work / "jobs" / run / f"{pending}.packet")
                story_worker.save(pending_folder / "results" / f"{pending_meta['file']}.json",
                                  self._valid_reply(second_packet))
                self.assertEqual(story_workflow.main(["collect", "--run", run, *base]), 0)
                complete = story_worker.read(work / ".local" / f"{run}.json")
                self.assertFalse(complete["active"])
                self.assertEqual(complete["phase"], "completed")
                self.assertEqual(set(installed), {first, pending})

    def test_cancel_and_clear_remove_returns_from_all_hybrid_batches(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cdn, tl, work, cfg, _db, _bundles = self._setup_workspace(tmp)
            docs = {
                "1000001": _make_doc([(0, ["Title"]), (6, ["ヒヨリ", "おはよう"])]),
                "1000002": _make_doc([(0, ["Title"]), (6, ["ヒヨリ", "こんにちは"])]),
            }
            base = ["--cdn-root", str(cdn), "--translation-root", str(tl), "--work-dir", str(work),
                    "--config", str(cfg), "--no-open", "--no-db"]
            with mock.patch("core.story_workflow.opened", self._fake_opened_ctx(docs)):
                self.assertEqual(story_workflow.main([
                    "new", "--ids", "1000001,1000002", "--via", "hybrid", "--batch-size", "1", *base,
                ]), 0)
                (run,) = _run_ids(work)
                record = story_worker.read(work / ".local" / f"{run}.json")
                first = next(sid for sid, binding in record["bindings"].items() if binding["segment"] == "w01")
                pending = next(sid for sid, binding in record["bindings"].items() if binding["segment"] == "w02")
                first_result = work / "exchange" / run / "b01" / "results" / f"{record['bindings'][first]['file']}.json"
                checkpoint = work / "exchange" / run / "b01" / "results" / f".ckpt_{record['bindings'][pending]['file']}.json"
                first_result.write_bytes(b"partial return")
                checkpoint.write_bytes(b"unfinished checkpoint")
                self.assertEqual(story_workflow.main(["cancel", "--run", run, "--yes", *base]), 0)
                self.assertFalse(story_worker.read(work / ".local" / f"{run}.json")["active"])
                self.assertTrue(first_result.is_file())
                self.assertTrue(checkpoint.is_file())
                self.assertEqual(story_workflow.main(["clear", "--run", run, "--yes", *base]), 0)
                self.assertFalse(first_result.exists())
                self.assertFalse(checkpoint.exists())

    def test_zip_batch_size_creates_separate_archives(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            cdn, tl, work, cfg, _db, _bundles = self._setup_workspace(tmp)
            docs = {
                "1000001": _make_doc([(0, ["Title"]), (6, ["ヒヨリ", "おはよう"])]),
                "1000002": _make_doc([(0, ["Title"]), (6, ["ヒヨリ", "こんにちは"])]),
            }
            base = ["--cdn-root", str(cdn), "--translation-root", str(tl), "--work-dir", str(work),
                    "--config", str(cfg), "--no-open", "--no-db"]
            with mock.patch("core.story_workflow.opened", self._fake_opened_ctx(docs)):
                self.assertEqual(story_workflow.main([
                    "new", "--ids", "1000001,1000002", "--via", "zip", "--batch-size", "1", *base,
                ]), 0)
            (run,) = _run_ids(work)
            record = story_worker.read(work / ".local" / f"{run}.json")
            self.assertEqual(set(record["batches"]), {"b01", "b02"})
            self.assertEqual(sorted(p.name for p in (work / "zips" / run).glob("*.zip")),
                             ["b01.zip", "b02.zip"])


def _unity_bytes(*pairs):
    return b"UnityFS\0" + json.dumps([(name, raw.hex()) for name, raw in pairs]).encode()


def _unity_load(raw):
    if not raw.startswith(b"UnityFS\0"):
        raise bundle_io.BundleIOError("not UnityFS")
    objects = []
    for pid, (name, script) in enumerate(json.loads(raw[8:]), 1):
        data = SimpleNamespace(m_Name=name, m_Script=bytes.fromhex(script), save=lambda: None)
        objects.append(SimpleNamespace(type=SimpleNamespace(name="TextAsset"), path_id=pid,
                                       read=lambda obj=data: obj, raw_data=data.m_Script))

    def save(*, packer):
        return _unity_bytes(*[(obj.read().m_Name, obj.read().m_Script) for obj in objects])

    container = SimpleNamespace(signature="UnityFS", files={}, save=save)
    return SimpleNamespace(file=container, objects=objects)


class StoryHoldRecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.helper = StoryKyoukaContractTests()
        self.cdn, self.tl, self.work, _, self.lib = self.helper._workspace(self.root)
        self.lib.sources.mkdir(parents=True)
        self.manifest = self.cdn / "manifests" / "123" / ADV.manifest
        self.manifest.parent.mkdir(parents=True)
        self.ledger = self.lib.state / "cdn_non_translatable.json"
        self.sid = "1000001"
        self.story = _make_doc([(0, ["Title"])]).to_binary()
        self.empty = _make_doc([(10, [])]).to_binary()
        self.enterContext(mock.patch.object(bundle_io, "get_unitypy", return_value=SimpleNamespace(load=_unity_load)))

    def _populate(self, entries):
        lines = []
        for sid, (local, official) in entries.items():
            name = ADV.filename(sid)
            (self.lib.sources / name).write_bytes(local)
            lines.append(f"a/{name},{hashlib.md5(official).hexdigest()}")
        self.manifest.write_text("\n".join(lines), encoding="utf-8")
        self.lib.scan()

    def _cli(self, *args):
        return story_workflow.main(["verify-holds", "--cdn-root", str(self.cdn),
                                    "--translation-root", str(self.tl), "--work-dir", str(self.work),
                                    "--config", str(self.root / "config.json"), "--no-open", *args])

    def test_exact_multi_asset_roundtrip_and_ambiguous_rejection(self):
        source, scratch = self.root / "storydata_5209000.unity3d", self.root / "scratch.unity3d"
        sibling = ("storydata_5206000", self.empty)
        target = ("storydata_5209000", self.story)
        source.write_bytes(_unity_bytes(sibling, target))
        with story_packet.opened(source, ADV, "5209000") as loaded:
            binding = story_packet.identity(loaded)
            self.assertEqual((binding["asset"], binding["path_id"]), (target[0], "2"))
        field = dict(parts=["Title"], ids={"0": "1"}, role="title", rows=[0], arg=0)
        story_apply.rebuild(source, scratch, binding, [field], {"1": "Changed"}, str)
        with story_packet.opened(scratch, ADV, "5209000") as loaded:
            self.assertEqual(loaded.doc.records[0].args, ["Changed"])
            self.assertEqual(loaded.env.objects[0].read().m_Script, self.empty)
        for pair in (target, (target[0].upper(), self.story)):
            source.write_bytes(_unity_bytes(target if pair == target else sibling, pair))
            with self.assertRaises(story_files.StoryValidationError):
                with story_packet.opened(source, ADV, "5209000"):
                    self.fail("ambiguous selection")

    def test_multichunk_rollback_restores_live_aliases(self):
        from core import continuation_box

        doc = _make_doc([(6, ["A", "original"])])
        record, box = doc.records[0], doc.boxes[0]
        args = record.args
        insert = continuation_box.insert_continuation_box

        def fail_second(doc, index):
            if index:
                raise ValueError("second chunk")
            return insert(doc, index)

        with mock.patch.object(continuation_box, "insert_continuation_box", side_effect=fail_second):
            with self.assertRaisesRegex(ValueError, "second chunk"):
                story_apply._split_box(doc, 0, ["one", "two", "three"])
        self.assertEqual(doc.records, [record])
        self.assertIs(doc.boxes[0], box)
        self.assertIs(record.args, args)
        self.assertEqual(args, ["A", "original"])

    def test_auto_insert_box_pa04_split_roundtrip_registry_and_hazard_skip(self):
        from core import continuation_box

        # Script with:
        # - Box 0 (record 0): Title
        # - Dialogue Box #1 (record 1): Kyaru >3 lines with NGUI color tag -> MUST split into 2 boxes
        # - touch#10 (record 2)
        # - Dialogue Box #2 (record 3): Hiyori >3 lines followed immediately by choice#91 -> MUST skip (PA-04 hazard)
        # - choice#91 (record 4)
        # - touch#10 (record 5)
        # - Dialogue Box #3 (record 6): Kokkoro 5 lines -> MUST split into 2 boxes in reverse order
        doc_in = _make_doc([
            (0, ["Title"]),
            (6, ["キャル", "orig1"]),
            (10, []),
            (6, ["ヒヨリ", "orig2"]),
            (91, ["opt"]),
            (10, []),
            (6, ["ペコリーヌ", "sep"]),
            (10, []),
            (6, ["コッコロ", "orig3"]),
        ])
        source = self.root / "storydata_5209001.unity3d"
        source.write_bytes(_unity_bytes(("storydata_5209001", doc_in.to_binary())))
        with story_packet.opened(source, ADV, "5209001") as loaded:
            binding = story_packet.identity(loaded)
        addresses = [
            dict(parts=["orig1"], ids={"0": "1"}, role="dialogue", rows=[1], arg=1),
            dict(parts=["orig2"], ids={"0": "2"}, role="dialogue", rows=[3], arg=1),
            dict(parts=["orig3"], ids={"0": "3"}, role="dialogue", rows=[8], arg=1),
        ]
        restored = {
            "1": "[FF0000]Line 1\nLine 2\nLine 3\nLine 4[-]",
            "2": "Hazard 1\nHazard 2\nHazard 3\nHazard 4",
            "3": "K1\nK2\nK3\nK4\nK5",
        }
        out_dir = self.root / "out"
        journal = self.root / "receipt.json"
        registry = self.root / "misora_artificial_boxes.json"

        story_apply.install(
            "5209001", source, out_dir, binding, addresses, restored, lambda t: t,
            journal, lambda: False, run_id="20261230-aaaa111122",
            auto_insert_box=True, registry_path=registry,
        )
        installed_path = out_dir / "storydata_5209001.unity3d"
        self.assertTrue(installed_path.is_file())
        self.assertTrue(registry.is_file())

        pending = story_worker.read(journal) | {"state": "pending"}
        self.assertEqual(len(pending["pa04"]["boxes"]), 2)
        registry.unlink()
        for _ in range(2):  # crash before merge, then after merge but before final receipt
            story_worker.save(journal, pending)
            status, _ = story_apply.reconcile_pending_receipt(
                "5209001", out_dir, journal, registry_path=registry,
                expected_run=pending["run"], expected_source_sha=binding["sha"])
            self.assertEqual(status, "promoted")
            self.assertEqual(story_worker.read(journal)["state"], "installed")
        changed = story_worker.read(registry)
        changed["entries"][pending["sha"]]["boxes"][0]["speaker"] = "conflict"
        story_worker.save(journal, pending)
        prior = registry.read_bytes()
        story_worker.save(registry, changed)
        with self.assertRaisesRegex(ValueError, "conflicting PA-04"):
            story_apply.reconcile_pending_receipt("5209001", out_dir, journal, registry_path=registry)
        self.assertEqual(story_worker.read(journal), pending)
        self.assertEqual(story_worker.read(registry), changed)
        registry.write_bytes(prior)
        story_apply.reconcile_pending_receipt("5209001", out_dir, journal, registry_path=registry)

        with story_packet.opened(installed_path, ADV, "5209001") as reopened:
            # Originally 4 dialogue boxes -> Box #1 (+1) and Box #4 (+1) split, Box #2 (choice#91 hazard) skipped -> 6 boxes total
            self.assertEqual(len(reopened.doc.boxes), 6)
            # NGUI color tag closed on Box #1 and reopened on its continuation box
            self.assertTrue(reopened.doc.boxes[0].text.endswith("[-]"))
            self.assertTrue(reopened.doc.boxes[1].text.startswith("[FF0000]"))
            self.assertEqual(reopened.doc.boxes[1].speaker, "キャル")
            # Box #2 (now index 2) stayed intact (4 lines, unsplit due to choice#91 hazard)
            self.assertEqual(reopened.doc.boxes[2].speaker, "ヒヨリ")
            self.assertIn("Hazard 4", reopened.doc.boxes[2].text)
            # Box #3 (now index 3) is the separator box; Box #4 (now index 4 & 5) split cleanly into 3 + 2 lines
            self.assertEqual(reopened.doc.boxes[3].speaker, "ペコリーヌ")
            self.assertEqual(reopened.doc.boxes[4].speaker, "コッコロ")
            self.assertEqual(reopened.doc.boxes[5].speaker, "コッコロ")
            self.assertIn("K4", reopened.doc.boxes[5].text)

            # Verify misora_artificial_boxes.json restores exact PA-04 continuation tags on reopen
            restored_count = continuation_box.restore_artificial_box_tags(
                registry, reopened.fingerprint.sha256, reopened.doc, is_bundle=True,
            )
            self.assertEqual(restored_count, 2)
            self.assertTrue(continuation_box.is_artificial_box(reopened.doc, 1))
            self.assertTrue(continuation_box.is_artificial_box(reopened.doc, 5))
            self.assertFalse(continuation_box.is_artificial_box(reopened.doc, 0))
            self.assertFalse(continuation_box.is_artificial_box(reopened.doc, 2))

    def test_verify_holds_rejects_suspects_and_invalidates_on_manifest_change(self):
        empty = _unity_bytes(("storydata_1000001", self.empty))
        none = _unity_bytes()
        bad = [b"", b"<html>403</html>", b"302 Location: /blocked", b"UnityFS\0broken",
               _unity_bytes(("bad", b"\x00"))]
        entries = {self.sid: (empty, empty), "1000002": (none, none), "1000003": (none, empty)}
        entries.update({str(1000004 + i): (data, data) for i, data in enumerate(bad)})
        self._populate(entries)
        with redirect_stdout(StringIO()) as output, mock.patch.object(story_kyouka, "sync_story_bundles") as sync:
            self.assertEqual(self._cli("--ids", ",".join(entries)), 1)
            sync.assert_not_called()
        self.assertIn("MD5 mismatch", output.getvalue())
        self.assertIn("1000003", output.getvalue())
        rows = story_worker.read(self.ledger)
        self.assertEqual(set(rows), {"adv:1000001", "adv:1000002"})
        self.assertEqual(rows["adv:1000002"]["reason"], "no_text_asset")
        row = rows["adv:1000001"]
        self.assertEqual(row["reason"], "no_translatable_lines")
        self.assertEqual(row["sha256"], _sha256(empty))
        self.assertEqual(row["size"], len(empty))
        self.assertTrue(row["verified_at"])
        self.lib.scan()
        self.assertEqual(self.lib.eligible([self.sid, "1000002"]), [])
        self.assertNotIn(self.sid, story_workflow._interactive._targets(self.lib)["backlog"])
        with redirect_stdout(StringIO()) as menu:
            story_workflow._show_runs([self.lib])
        self.assertIn("Proven non-translatable: 2 skipped", menu.getvalue())
        self._populate({self.sid: (empty, b"new version")})
        self.assertEqual(self.lib.eligible([self.sid]), [self.sid])

    def _download(self, payload, *, passed=True, reported_md5=None):
        catalogue, files = self.helper._catalogue("123")
        entry = catalogue["entries"][0]
        entry.update(content_md5=reported_md5 or hashlib.md5(payload).hexdigest(), size_bytes=len(payload))
        files[entry["name"]] = payload, files[entry["name"]][1]
        self.enterContext(mock.patch.object(self.helper, "_catalogue", return_value=(catalogue, files)))
        runner = self.helper._runner({"version": "123"}, [])

        def invoke(*args, **kwargs):
            proc = runner(*args, **kwargs)
            data = json.loads(proc.stdout)
            data["results"][0]["integrity_checks"]["passed"] = passed
            proc.stdout = json.dumps(data).encode()
            return proc
        return self.enterContext(mock.patch.object(story_kyouka.subprocess, "run", side_effect=invoke))

    def test_redownload_replaces_only_held_file_and_retries_current_dispatch(self):
        payload = _unity_bytes(("storydata_1000002", self.empty), ("storydata_1000001", self.story))
        self._populate({self.sid: (b"403", payload)})
        other = self.lib.sources / "research.unity3d"
        other.write_bytes(b"keep")
        self.lib.interactive = True
        run = self.lib.create([self.sid], no_db=True)
        call = self._download(payload)
        with mock.patch("builtins.input", return_value="1"), redirect_stdout(StringIO()) as output:
            self.assertEqual(self.lib.send(run, "agent", no_db=True), 0)
        self.assertIn("container or story parse failure: 1", output.getvalue())
        self.assertEqual(call.call_count, 1)
        self.assertEqual(self.lib.source(self.sid).read_bytes(), payload)
        self.assertEqual(other.read_bytes(), b"keep")
        self.assertEqual(self.lib.current(run)["bindings"][self.sid]["asset"], "storydata_1000001")
        self.assertFalse(self.ledger.exists())

    def test_interactive_local_verification_preserves_packets_and_releases_repaired_hold(self):
        empty = _unity_bytes(("storydata_1000001", self.empty))
        none = _unity_bytes()
        valid = _unity_bytes(("storydata_1000003", self.story))
        repaired = _unity_bytes(("storydata_1000004", self.story))
        self._populate({self.sid: (empty, empty), "1000002": (none, none),
                        "1000003": (valid, valid), "1000004": (b"403", repaired)})
        self.lib.interactive = True
        run = self.lib.create(list(self.lib.manifest), no_db=True)
        with (mock.patch("builtins.input", return_value="2"), redirect_stdout(StringIO()) as output,
              mock.patch.object(story_kyouka, "sync_story_bundles") as sync):
            self.lib.send(run, "agent", no_db=True)
            sync.assert_not_called()
        # UX-19: Official empty holds are silently auto-verified; only suspect MD5 mismatch prompts user.
        self.assertIn("Proven (no_translatable_lines): 1", output.getvalue())
        self.assertIn("Proven (no_text_asset): 1", output.getvalue())
        self.assertIn("MD5 mismatch", output.getvalue())
        self.assertEqual(self.lib.proven, {self.sid, "1000002"})
        self.lib.scan()
        self.assertEqual(self.lib.busy["1000004"], "held")
        packet = self.lib.jobs / run / "1000003.packet"
        before = packet.read_bytes()
        self.lib.source("1000004").write_bytes(repaired)
        self.assertEqual(self._cli("--run", run), 0)
        self.lib.scan()
        self.lib.prepare(run)
        self.assertEqual(packet.read_bytes(), before)
        self.assertEqual(set(self.lib.current(run)["bindings"]), {"1000003"})
        self.assertEqual(self.lib.eligible(["1000004"]), ["1000004"])

    def test_redownload_requires_positive_integrity_matching_report_and_bytes(self):
        payload = _unity_bytes(("storydata_1000001", self.empty))
        self._populate({self.sid: (b"404", payload)})
        run = self.lib.create([self.sid], no_db=True)
        self.assertEqual(self.lib.send(run, "agent", no_db=True), 2)
        self.lib.scan()
        for passed, md5, raw in [(False, None, payload), (None, None, payload),
                                 (True, "b" * 32, payload), (True, hashlib.md5(payload).hexdigest(), b"403")]:
            with self.subTest(passed=passed, md5=md5):
                self._download(raw, passed=passed, reported_md5=md5)
                self.assertEqual(self.lib.verify_holds(run=run, redownload=True), 1)
                self.assertFalse(self.ledger.exists())
                self.assertEqual(self.lib.source(self.sid).read_bytes(), b"404")
                self.assertEqual(self.lib.busy[self.sid], "held")
        self._download(payload)
        self.assertEqual(self._cli("--run", run, "--redownload", "--kyouka-root", str(self.root / "kyouka")), 0)
        self.lib.scan()
        self.assertEqual(self.lib.source(self.sid).read_bytes(), payload)
        self.assertEqual(self.lib.proven, {self.sid})
        self.assertFalse(self.lib.current(run)["active"])
        self.assertNotIn(self.sid, self.lib.busy)

    def test_unsafe_target_and_unheld_id_never_replaced(self):
        self._populate({self.sid: (b"bad", _unity_bytes())})
        with self.assertRaises(ValueError):
            self.lib.verify_holds(ids=[self.sid], redownload=True)
        run = self.lib.create([self.sid], no_db=True)
        self.lib.send(run, "agent", no_db=True)
        self.lib.scan()
        outside = self.cdn / ADV.filename(self.sid)
        outside.write_bytes(b"research")
        self.lib.bundle_paths[self.sid] = outside.name
        with mock.patch.object(story_kyouka, "sync_story_bundles") as sync:
            self.assertEqual(self.lib.verify_holds(run=run, redownload=True), 1)
            sync.assert_not_called()
        self.assertEqual(outside.read_bytes(), b"research")
        self.assertFalse(self.ledger.exists())

    def test_redownload_does_not_clobber_a_file_changed_during_download(self):
        data = _unity_bytes()
        self._populate({self.sid: (b"bad", data)})
        run = self.lib.create([self.sid], no_db=True)
        self.lib.send(run, "agent", no_db=True)
        self.lib.scan()
        target = self.lib.source(self.sid)
        download = story_kyouka.download_replacements
        self._download(data)

        def changed(*args):
            files = download(*args)
            target.write_bytes(b"concurrent update")
            return files

        with mock.patch.object(story_kyouka, "download_replacements", side_effect=changed):
            self.assertEqual(self.lib.verify_holds(run=run, redownload=True), 1)
        self.assertEqual(target.read_bytes(), b"concurrent update")
        self.assertFalse(self.ledger.exists())


class StoryKyoukaContractTests(unittest.TestCase):
    _BUNDLES = (
        ("adv", "storydata2_assetmanifest", "storydata_1000001.unity3d",
         "a/storydata/assetbundle/storydata_1000001.unity3d", "a/storydata_1000001.unity3d"),
        ("movie", "storydata2_assetmanifest", "storydata_movie_900672401.unity3d",
         "a/storydata/assetbundle/storydata_movie_900672401.unity3d",
         "a/storydata_movie_900672401.unity3d"),
        ("lipsync", "lipsyncothers2_assetmanifest", "lipsyncothers_lipsync_love_1812.unity3d",
         "a/lipsyncothers/assetbundle/lipsyncothers_lipsync_love_1812.unity3d",
         "a/lipsyncothers_lipsync_love_1812.unity3d"),
    )

    def _workspace(self, root: Path):
        cdn, tl, work, kyouka = root / "cdn", root / "tl", root / "work", root / "kyouka"
        cdn.mkdir()
        (tl / "src" / "BepInEx" / "Translation" / "en" / "RedirectedResources").mkdir(parents=True)
        _write_minimal_v4_glossary(tl)
        (work / ".local").mkdir(parents=True)
        kyouka.mkdir()
        (kyouka / "kyouka_asset_explorer.py").write_text("# disposable mocked entrypoint\n", encoding="utf-8")
        paths = story_workflow.WorkflowPaths(
            cdn_root=cdn, translation_root=tl, work_dir=work, kyouka_root=kyouka,
        )
        return cdn, tl, work, kyouka, story_workflow.Library(paths, False)

    def _catalogue(self, truth_version: str, *, app_version: str = "1.0.148"):
        entries, data_by_name = [], {}
        for family, manifest, name, bundle_path, raw_path in self._BUNDLES:
            payload = f"{truth_version}:{name}".encode()
            data_by_name[name] = (payload, bundle_path)
            entries.append({
                "name": name, "raw_path": raw_path, "manifest": manifest, "kind": "assetbundle",
                "size_bytes": len(payload), "content_md5": hashlib.md5(payload).hexdigest(),
            })
        return ({
            "schema_version": 1, "application_version": app_version, "command": "list_bundles",
            "status": "ok", "truth_version": truth_version,
            "manifest_filter": story_kyouka.STORY_MANIFEST_PATTERN,
            "manifests_matched": ["storydata2_assetmanifest", "lipsyncothers2_assetmanifest"],
            "complete": True, "count": len(entries), "entries": entries, "warnings": [], "error": None,
        }, data_by_name)

    def _runner(self, truth, calls):
        def run(args, **kwargs):
            args = list(args)
            calls.append((args, kwargs))
            if "--update-master-db" in args:
                report = {
                    "schema_version": 1, "application_version": "1.0.148", "status": "updated",
                    "truth_version": truth["version"], "db_path": "master_cdb_derived.db",
                    "updated": True, "warnings": [], "error": None,
                }
            elif "--list-bundles" in args:
                report, _ = self._catalogue(truth["version"])
            else:
                catalogue, data_by_name = self._catalogue(truth["version"])
                names_path = Path(args[args.index("--bundle-list") + 1])
                names = names_path.read_text(encoding="utf-8").splitlines()
                output = Path(args[args.index("--output") + 1])
                rows = []
                for name in names:
                    item = next(row for row in catalogue["entries"] if row["name"] == name)
                    payload, bundle_path = data_by_name[name]
                    target = output / Path(bundle_path)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(payload)
                    rows.append({
                        **item, "bundle_path": bundle_path, "download_status": "downloaded",
                        "integrity_checks": {"size_checked": True, "md5_checked": True, "passed": True},
                        "conversion_status": "disabled", "output_paths": [], "error": None,
                    })
                report = {
                    "schema_version": 1, "application_version": "1.0.148", "command": "sync_bundles",
                    "status": "ok", "truth_version": truth["version"],
                    "manifest_filter": args[args.index("--manifest") + 1],
                    "manifests_matched": [args[args.index("--manifest") + 1].strip("^$")],
                    "output_dir": str(output),
                    "effective_settings": {"enable_convert": False, "delete_raw_after_convert": False},
                    "match_count": len(rows), "complete": True,
                    "summary": {"matched": len(rows), "downloaded": len(rows), "reused": 0,
                                "skipped": 0, "failed_downloads": 0, "converted": 0,
                                "failed_conversions": 0},
                    "results": rows, "warnings": [], "error": None,
                }
            return SimpleNamespace(
                returncode=0, stdout=json.dumps(report, ensure_ascii=False).encode("utf-8"), stderr=b"",
            )
        return run

    @staticmethod
    def _file_snapshot(*roots: Path):
        return {
            str(path): hashlib.sha256(path.read_bytes()).hexdigest()
            for root in roots for path in root.rglob("*") if path.is_file()
        }

    def test_kyouka_reports_strict_json_and_upgrade_gate(self):
        for raw in (
            b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}', b'{"x":-Infinity}',
            b'{"x":"\\ud800"}', b'{"x":"\\udfff"}',
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                story_kyouka._decode_strict_json(raw)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "kyouka_asset_explorer.py").write_text("# entry\n", encoding="utf-8")
            truth = {"version": "123"}
            calls = []
            with mock.patch("core.story_kyouka.subprocess.run", side_effect=self._runner(truth, calls)):
                report = story_kyouka.list_story_bundles(root, version="123")
            args, kwargs = calls[-1]
            self.assertEqual(report.truth_version, "123")
            self.assertEqual(len(report.entries), 3)
            self.assertEqual(
                {item.manifest for item in report.entries},
                {"storydata2_assetmanifest", "lipsyncothers2_assetmanifest"},
            )
            self.assertEqual(args[args.index("--manifest") + 1], story_kyouka.STORY_MANIFEST_PATTERN)
            self.assertIn("--version", args)
            self.assertEqual(args[args.index("--version") + 1], "123")
            self.assertEqual(args[-1], "--json")
            self.assertIs(kwargs["shell"], False)
            self.assertEqual(kwargs["env"]["PYTHONUTF8"], "1")
            self.assertEqual(kwargs["env"]["PYTHONDONTWRITEBYTECODE"], "1")

            old, _ = self._catalogue("123", app_version="1.0.147")
            with mock.patch("core.story_kyouka.subprocess.run", return_value=SimpleNamespace(
                    returncode=0, stdout=json.dumps(old).encode(), stderr=b"")), \
                    self.assertRaisesRegex(ValueError, "Upgrade Kyouka"):
                story_kyouka.list_story_bundles(root)
            with mock.patch("core.story_kyouka.subprocess.run", return_value=SimpleNamespace(
                    returncode=2, stdout=b"", stderr=b"unrecognized --list-bundles")), \
                    self.assertRaisesRegex(ValueError, "Upgrade Kyouka"):
                story_kyouka.list_story_bundles(root)

    def test_kyouka_inventory_requires_object_and_recovers_missing_truth_version(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cdn, _tl, work, _kyouka, _lib = self._workspace(root)
            cache = work / ".local" / "kyouka_inventory.json"
            cache.write_text("[]", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Kyouka JSON object"):
                story_workflow._read_kyouka_inventory(cache.parent)
            with self.assertRaisesRegex(ValueError, "inventory payload"):
                story_workflow._load_kyouka_inventory(cache.parent, cdn, ADV, data=[])

            response = {
                "status": "updated", "updated": True, "application_version": "1.0.148",
                "db_path": "master_cdb_derived.db", "warnings": [], "error": None,
            }
            with mock.patch("core.story_kyouka._invoke", return_value=response):
                result = story_kyouka.update_master_db(root / "kyouka")
            self.assertTrue(result.updated)
            self.assertIsNone(result.truth_version)

    def test_gui_datamine_launcher_auto_resolves_kyouka_before_sibling(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "Misora-Editor"
            repo.mkdir()
            sibling = repo.parent / "other-kyouka"
            sibling.mkdir()
            (sibling / "kyouka_asset_explorer.py").touch()
            kyouka = repo.parent / "tools" / "Kyouka"
            launcher = kyouka / "scripts" / "run_gui.bat"
            launcher.parent.mkdir(parents=True)
            launcher.touch()
            (kyouka / "kyouka_asset_explorer.py").touch()
            config = repo / "misora_config.json"
            config.write_text(json.dumps({"datamine_exe": str(launcher)}), encoding="utf-8")

            raw = story_workflow.load_misora_config(config)
            paths, sources = story_workflow.resolve_workflow_paths(
                raw.get("story_workflow"), env={}, raw_config=raw, repo_root=repo)

            self.assertEqual(paths.kyouka_root, kyouka)
            self.assertEqual(sources["kyouka_root"], "auto")

    def test_kyouka_root_guard_interpreter_path_and_bundle_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            entry = root / "kyouka_asset_explorer.py"
            entry.write_text("# entry\n", encoding="utf-8")
            python_shim = root / "python-shim.exe"
            python_shim.write_bytes(b"disposable executable shim")
            truth = {"version": "123"}
            calls = []
            with (
                mock.patch("core.story_kyouka.subprocess.run", side_effect=self._runner(truth, calls)),
                mock.patch.object(story_kyouka, "assert_no_reparse_in_path",
                                  wraps=story_kyouka.assert_no_reparse_in_path) as guard,
            ):
                story_kyouka.list_story_bundles(root, python_exe=python_shim)
            guarded = {Path(call.args[0]).resolve() for call in guard.call_args_list}
            self.assertIn(root.resolve(), guarded)
            self.assertIn(entry.resolve(), guarded)
            self.assertNotIn(python_shim.resolve(), guarded)
            self.assertEqual(calls[-1][0][0], str(python_shim.absolute()))
            with mock.patch.object(
                story_kyouka, "assert_no_reparse_in_path",
                side_effect=story_files.StoryValidationError("reparse root"),
            ):
                self.assertFalse(story_kyouka.is_kyouka_root(root))

            with self.assertRaises(story_files.StoryValidationError):
                story_kyouka._validate_bundle_relpath(root, "../outside.unity3d")
            with self.assertRaises(story_files.StoryValidationError):
                story_kyouka._validate_bundle_relpath(root, "a/../../outside.unity3d")

    def test_kyouka_update_db_timeout_and_config_persistence(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "kyouka_asset_explorer.py").write_text("# entry\n", encoding="utf-8")
            truth, calls = {"version": "456"}, []
            with mock.patch("core.story_kyouka.subprocess.run", side_effect=self._runner(truth, calls)):
                result = story_kyouka.update_master_db(root, force=True, timeout=47)
            self.assertTrue(result.updated)
            args, kwargs = calls[-1]
            self.assertIn("--update-master-db", args)
            self.assertIn("--force", args)
            self.assertEqual(kwargs["timeout"], 47)

            config = root / "misora_config.json"
            saved = story_workflow.save_workflow_config(config, {
                "kyouka_root": str(root), "kyouka_python": sys.executable, "kyouka_timeout_seconds": 47,
            })
            loaded = story_workflow.load_misora_config(config)["story_workflow"]
            self.assertEqual(saved["kyouka_timeout_seconds"], 47)
            self.assertEqual(loaded["kyouka_root"], str(root))
            self.assertEqual(loaded["kyouka_python"], sys.executable)
            self.assertEqual(story_kyouka.validate_timeout(47), 47)
            for invalid in (True, 9, 3601, 10.0):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    story_workflow.save_workflow_config(config, {"kyouka_timeout_seconds": invalid})

            cli_root = root / "cli"
            cli_root.mkdir()
            cdn, tl, work, kyouka, _lib = self._workspace(cli_root)
            cli_truth, cli_calls = {"version": "456"}, []
            with mock.patch("core.story_kyouka.subprocess.run",
                            side_effect=self._runner(cli_truth, cli_calls)):
                self.assertEqual(story_workflow.main([
                    "sync", "--type", "adv", "--ids", "1000001", "--update-master-db",
                    "--kyouka-timeout", "47", "--cdn-root", str(cdn),
                    "--translation-root", str(tl), "--work-dir", str(work),
                    "--kyouka-root", str(kyouka), "--config", str(root / "cli-config.json"),
                ]), 0)
            self.assertIn("--update-master-db", cli_calls[0][0])
            self.assertIn("--list-bundles", cli_calls[1][0])
            self.assertEqual(cli_calls[0][1]["timeout"], 47)

    def test_sync_check_only_grouped_download_inventory_precedence_and_baselines(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cdn, tl, work, _kyouka, lib = self._workspace(root)
            truth, calls = {"version": "100"}, []
            outdated_path = cdn / Path(self._BUNDLES[0][3])
            outdated_path.parent.mkdir(parents=True)
            outdated_path.write_bytes(b"wrong bundle")
            before = self._file_snapshot(cdn, work, tl)
            with mock.patch("core.story_kyouka.subprocess.run", side_effect=self._runner(truth, calls)):
                status = StringIO()
                with redirect_stdout(status):
                    self.assertEqual(lib.sync_cdn(families=(ADV, LIPSYNC, MOVIE), check_only=True), 0)
                self.assertIn("outdated_local=1", status.getvalue())
                self.assertIn("missing_local=1", status.getvalue())
                self.assertEqual(self._file_snapshot(cdn, work, tl), before)
                self.assertEqual(lib.sync_cdn(families=(ADV, LIPSYNC, MOVIE)), 0)
                first_sync_calls = [args for args, _kwargs in calls if "--bundle-list" in args]
                self.assertEqual(len(first_sync_calls), 2)
                self.assertEqual(
                    {args[args.index("--manifest") + 1] for args in first_sync_calls},
                    {"^storydata2_assetmanifest$", "^lipsyncothers2_assetmanifest$"},
                )
                for args in first_sync_calls:
                    self.assertIn("--no-convert", args)
                    self.assertEqual(args[args.index("--content-profile") + 1], "all")
                    self.assertEqual(args[args.index("--mode") + 1], "skip")
                    self.assertTrue(args[args.index("--bundle-list") + 1].endswith("targets.txt"))
                    self.assertEqual(args[-1], "--json")
                inventory_path = work / ".local" / "kyouka_inventory.json"
                self.assertTrue(inventory_path.is_file())
                inventory_entries = json.loads(inventory_path.read_text(encoding="utf-8"))["entries"]
                self.assertEqual(inventory_entries["adv"]["1000001"]["bundle_path"], self._BUNDLES[0][3])
                self.assertEqual(
                    inventory_entries["lipsync"]["love_1812"]["content_md5"],
                    hashlib.md5(f"100:{self._BUNDLES[2][2]}".encode()).hexdigest(),
                )
                self.assertFalse((cdn / "manifests").exists())
                for family in (ADV, LIPSYNC, MOVIE):
                    family_lib = story_workflow.Library(lib.paths, False, family)
                    with mock.patch(
                        "core.story_workflow.inspect_lipsync_bundle",
                        return_value=SimpleNamespace(status="translatable", message=""),
                    ):
                        family_lib.scan()
                    self.assertEqual(family_lib.manifest_version, "100")
                    self.assertEqual(len(family_lib.available), 1)

                truth["version"] = "101"
                self.assertEqual(lib.sync_cdn(families=(ADV, LIPSYNC, MOVIE)), 0)
                baseline_paths = [
                    work / ".local" / "inventory.json",
                    work / ".local" / "inventory-lipsync.json",
                    work / ".local" / "inventory-movie.json",
                ]
                baselines = [path.read_bytes() for path in baseline_paths]
                self.assertTrue(all(json.loads(data)["entries"] for data in baselines))
                truth["version"] = "102"
                self.assertEqual(lib.sync_cdn(families=(ADV, LIPSYNC, MOVIE)), 0)
                self.assertEqual([path.read_bytes() for path in baseline_paths], baselines)
                self.assertEqual(json.loads(inventory_path.read_text(encoding="utf-8"))["truth_version"], "102")

                lower = cdn / "manifests" / "99"
                lower.mkdir(parents=True)
                data, _ = self._catalogue("99")
                row = data["entries"][0]
                (lower / "storydata2_assetmanifest").write_text(
                    f"a/{row['name']},{row['content_md5']},0000000000000000,common,{row['size_bytes']},\n",
                    encoding="utf-8",
                )
                lib.scan()
                self.assertEqual(lib.manifest_version, "102")

                higher = cdn / "manifests" / "103"
                higher.mkdir(parents=True)
                (higher / "storydata2_assetmanifest").write_text(
                    "a/storydata_1000001.unity3d," + "0" * 32 + ",0000000000000000,common,20,\n",
                    encoding="utf-8",
                )
                lib.scan()
                self.assertEqual(lib.manifest_version, "103")
                self.assertEqual(lib.manifest["1000001"], "0" * 32)
                calls_list = [args for args, _kwargs in calls if "--list-bundles" in args]
                self.assertEqual(len(calls_list), 4)

    def test_local_bundle_missing_and_outdated_detection(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "bundle.unity3d"
            payload = b"verified bundle"
            item = SimpleNamespace(size_bytes=len(payload), content_md5=hashlib.md5(payload).hexdigest())
            self.assertEqual(story_workflow._local_status(path, item), "missing_local")
            path.write_bytes(b"x" * len(payload))
            self.assertEqual(story_workflow._local_status(path, item), "outdated_local")
            path.write_bytes(payload)
            self.assertEqual(story_workflow._local_status(path, item), "up_to_date")

    def test_new_auto_download_requires_selector_then_uses_manifest_free_inventory(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cdn, tl, work, kyouka, _lib = self._workspace(root)
            truth, calls = {"version": "123"}, []
            base = [
                "--cdn-root", str(cdn), "--translation-root", str(tl), "--work-dir", str(work),
                "--config", str(root / "config.json"), "--kyouka-root", str(kyouka),
                "--no-db", "--no-open",
            ]
            with mock.patch("core.story_kyouka.subprocess.run", side_effect=self._runner(truth, calls)):
                with self.assertRaisesRegex(ValueError, "Use --ids"):
                    story_workflow.main(["new", "--auto-download", *base])
                self.assertFalse(any("--list-bundles" in args for args, _ in calls))

                docs = {
                    "1000001": _make_doc([(0, ["Title"]), (6, ["ヒヨリ", "おはよう"])]),
                }
                opened = StoryWorkflowLifecycleAndRoutesTests()._fake_opened_ctx(docs)
                with mock.patch("core.story_workflow.opened", side_effect=opened):
                    self.assertEqual(story_workflow.main([
                        "new", "--auto-download", "--ids", "1000001", "--via", "agent", *base,
                    ]), 0)
                run_ids = _run_ids(work)
                self.assertEqual(len(run_ids), 1)
                record = json.loads((work / ".local" / f"{next(iter(run_ids))}.json").read_text(encoding="utf-8"))
                self.assertIn("1000001", record["bindings"])
                self.assertTrue((work / "jobs" / next(iter(run_ids)) / "1000001.packet").is_file())
                self.assertFalse((cdn / "manifests").exists())
                self.assertTrue(any("--bundle-list" in args for args, _ in calls))


class StoryReceiptDurabilityTests(unittest.TestCase):
    def _journal(self, root: Path, family, sid: str, receipt: dict):
        output = root / "output"
        output.mkdir(exist_ok=True)
        journal = root / "state" / "run" / f"{sid}.json"
        journal.parent.mkdir(parents=True, exist_ok=True)
        story_worker.save(journal, receipt)
        return output, journal

    @staticmethod
    def _receipt(sid: str, family, payload: bytes, *, state="pending", run="20261227-0123456789",
                 source_sha=None):
        return {
            "sha": _sha256(payload), "file": family.filename(sid), "state": state,
            "sid": sid, "source_sha": source_sha or _sha256(b"source"), "run": run,
        }

    def test_pending_crash_reconciliation_on_apply_and_direct_undo_all_families(self):
        for family, sid in ((ADV, "1000001"), (MOVIE, "movie_900672401"),
                            (LIPSYNC, "love_1812")):
            with self.subTest(family=family.name), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                run = "20261227-0123456789"
                payload = ("installed " + sid).encode()
                output, journal = self._journal(root, family, sid, self._receipt(sid, family, payload, run=run))
                status, dest, reason = story_apply.inspect_receipt(
                    sid, output, journal, expected_run=run, expected_source_sha=_sha256(b"source"),
                )
                self.assertEqual((status, reason), ("recoverable_clear", "interrupted before publish"))
                self.assertEqual(story_apply.reconcile_pending_receipt(
                    sid, output, journal, expected_run=run, expected_source_sha=_sha256(b"source"),
                )[0], "cleared_unpublished")
                self.assertEqual(story_worker.read(journal)["state"], "undone")
                story_worker.save(journal, self._receipt(sid, family, payload, run=run))
                story_apply.undo(sid, output, journal, expected_run=run,
                                 expected_source_sha=_sha256(b"source"))
                self.assertFalse(dest.exists())
                self.assertEqual(story_worker.read(journal)["state"], "undone")

                story_worker.save(journal, self._receipt(sid, family, payload, run=run))
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(payload)
                state, promoted = story_apply.reconcile_pending_receipt(
                    sid, output, journal, expected_run=run, expected_source_sha=_sha256(b"source"),
                )
                self.assertEqual((state, promoted), ("promoted", dest))
                self.assertEqual(story_worker.read(journal)["state"], "installed")
                story_worker.save(journal, self._receipt(sid, family, payload, run=run))
                story_apply.undo(sid, output, journal, expected_run=run,
                                 expected_source_sha=_sha256(b"source"))
                self.assertFalse(dest.exists())
                self.assertEqual(story_worker.read(journal)["state"], "undone")

    def test_interrupted_undo_and_cleared_blocked_receipts_recover_safely(self):
        sid, run, payload = "1000001", "20261227-0123456789", b"receipt bytes"
        source_sha = _sha256(b"source")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            output, journal = self._journal(
                root, ADV, sid, self._receipt(sid, ADV, payload, state="undo_pending", run=run),
            )
            dest = output / ADV.filename(sid)
            dest.write_bytes(payload)
            state, _path, reason = story_apply.inspect_receipt(
                sid, output, journal, expected_run=run, expected_source_sha=source_sha,
            )
            self.assertEqual((state, reason), ("recoverable_undo", "interrupted undo before unlink"))
            self.assertEqual(story_apply.reconcile_pending_receipt(
                sid, output, journal, expected_run=run, expected_source_sha=source_sha, for_undo=True,
            )[0], "cleared_unpublished")
            self.assertFalse(dest.exists())
            self.assertEqual(story_worker.read(journal)["state"], "undone")

            story_worker.save(journal, self._receipt(sid, ADV, payload, state="blocked", run=run))
            dest.write_bytes(b"independent collision")
            self.assertEqual(story_apply.inspect_receipt(sid, output, journal)[0], "conflict_blocked")
            dest.unlink()
            self.assertEqual(story_apply.reconcile_pending_receipt(sid, output, journal)[0],
                             "cleared_unpublished")
            self.assertFalse(dest.exists())
            self.assertEqual(story_worker.read(journal)["state"], "undone")

    def test_receipt_provenance_hash_leaf_reparse_and_legacy_compatibility(self):
        sid, run, payload = "1000001", "20261227-0123456789", b"receipt bytes"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            receipt = self._receipt(sid, ADV, payload, state="installed", run=run)
            output, journal = self._journal(root, ADV, sid, receipt)
            dest = output / ADV.filename(sid)
            dest.write_bytes(payload)
            self.assertEqual(story_apply.inspect_receipt(
                sid, output, journal, expected_run=run, expected_source_sha=_sha256(b"source"),
            )[0], "installed")
            for expected_run, expected_source, changed in (
                ("20261227-9999999999", _sha256(b"source"), receipt),
                (run, _sha256(b"other"), receipt),
                (run, _sha256(b"source"), receipt | {"file": "wrong.unity3d"}),
                (run, _sha256(b"source"), receipt | {"sha": "0" * 64}),
            ):
                story_worker.save(journal, changed)
                state, _path, _reason = story_apply.inspect_receipt(
                    sid, output, journal, expected_run=expected_run,
                    expected_source_sha=expected_source,
                )
                self.assertEqual(state, "conflict_blocked")

            story_worker.save(journal, {"sha": _sha256(payload), "file": ADV.filename(sid), "state": "installed"})
            self.assertEqual(story_apply.inspect_receipt(sid, output, journal)[0], "installed")
            with self.assertRaises(ValueError):
                story_apply.undo(sid, output, journal, expected_run=run)
            self.assertEqual(dest.read_bytes(), payload)

            story_worker.save(journal, self._receipt(sid, ADV, payload, state="pending", run=run))
            original = story_apply.assert_no_reparse_in_path

            def reject_destination(path, **kwargs):
                if Path(path) == dest:
                    raise story_files.StoryValidationError("reparse destination")
                return original(path, **kwargs)

            with mock.patch("core.story_apply.assert_no_reparse_in_path", side_effect=reject_destination):
                self.assertEqual(story_apply.inspect_receipt(sid, output, journal)[0], "conflict_blocked")

    def test_publish_collision_blocks_equal_byte_adoption(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source, output, journal = root / "source.unity3d", root / "output", root / "state" / "run.json"
            source.write_bytes(b"source")
            output.mkdir()
            dest = output / ADV.filename("1000001")
            dest.write_bytes(b"same staged bytes")
            journal.parent.mkdir()

            def fake_rebuild(_source, scratch, _binding, _addresses, _restored, _wrap, *, sid=None):
                scratch.write_bytes(b"same staged bytes")

            with mock.patch("core.story_apply.rebuild", side_effect=fake_rebuild), \
                    self.assertRaises(story_files.StoryValidationError):
                story_apply.install(
                    "1000001", source, output, {"sha": _sha256(b"source")}, [], {}, lambda text: text,
                    journal, lambda: False, run_id="20261227-0123456789",
                )
            receipt = story_worker.read(journal)
            self.assertEqual(receipt["state"], "blocked")
            self.assertEqual(dest.read_bytes(), b"same staged bytes")
            self.assertEqual(story_apply.inspect_receipt(
                "1000001", output, journal, expected_run="20261227-0123456789",
            )[0], "conflict_blocked")

    def test_fsync_happens_before_publish_and_after_directory_entry_changes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            target = root / "receipt.json"
            events = []
            real_replace = os.replace
            with (
                mock.patch("core.story_worker.os.fsync", side_effect=lambda _fd: events.append("file_fsync")),
                mock.patch("core.story_worker.os.replace",
                           side_effect=lambda src, dst: (events.append("replace"), real_replace(src, dst))),
                mock.patch("core.story_worker.fsync_directory_best_effort",
                           side_effect=lambda _path: events.append("directory_fsync")),
            ):
                story_worker.save(target, {"state": "pending"})
            self.assertLess(events.index("file_fsync"), events.index("replace"))
            self.assertLess(events.index("replace"), events.index("directory_fsync"))

            staged, published = root / "staged", root / "published"
            staged.write_bytes(b"publish")
            events.clear()
            if os.name == "nt":
                real_publish = os.rename
                publisher = "rename"
                patch_target = "core.story_files.os.rename"
            else:
                real_publish = os.link
                publisher = "link"
                patch_target = "core.story_files.os.link"
            with (
                mock.patch(patch_target, side_effect=lambda *args: (events.append(publisher), real_publish(*args))),
                mock.patch("core.story_files.fsync_directory_best_effort",
                           side_effect=lambda _path: events.append("directory_fsync")),
            ):
                story_files.publish_file_atomic(staged, published, overwrite=False)
            self.assertEqual(events, [publisher, "directory_fsync"])


class StoryResetTests(unittest.TestCase):
    first, second, third = (f"20261229-{i:010x}" for i in range(1, 4))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.work, self.tl, self.cdn = (self.root / name for name in ("work", "tl", "cdn"))
        self.cfg = self.root / "misora_config.json"
        self.cfg.write_bytes(b"{}")
        self.state = self.work / ".local"
        self.resources = self.tl / story_workflow._RESOURCES
        self.output = self.resources / "Auto/Misora"
        self.paths = story_workflow.WorkflowPaths(self.cdn, self.tl, work_dir=self.work)
        self.protected = (self.resources / "Global/storydata_1000001.unity3d",
                          self.resources / "Manual/movie.unity3d", self.tl / "docs/glossary/terms.json",
                          self.cdn / "a/storydata_1000001.unity3d", self.output / "notes.txt")
        for path in self.protected:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"keep")

    def tearDown(self):
        self.assertEqual(self.cfg.read_bytes(), b"{}")
        for path in self.protected:
            self.assertEqual(path.read_bytes(), b"keep")

    def _run(self, run, family=ADV, sid="1000001", *, active=True):
        (self.state / run).mkdir(parents=True)
        record = self.state / f"{run}.json"
        story_worker.save(record, {"run": run, "root": str(self.resources.resolve()), "version": 4,
                                   "family": family.name, "active": active,
                                   "bindings": {sid: {"sha": _sha256(b"source")}}})
        return record

    def _install(self, run, family=ADV, sid="1000001", *, state="installed"):
        self._run(run, family, sid)
        dest = self.output / family.filename(sid)
        dest.write_bytes(b"owned")
        journal = self.state / run / f"{sid}.json"
        story_worker.save(journal, StoryReceiptDurabilityTests._receipt(
            sid, family, b"owned", run=run, state=state))
        return dest, journal

    def _cli(self, *args):
        with redirect_stdout(StringIO()) as out, mock.patch("builtins.input", side_effect=AssertionError):
            code = story_workflow.main(["reset", "--config", str(self.cfg), "--work-dir", str(self.work),
                                        "--cdn-root", str(self.cdn), "--translation-root", str(self.tl), *args])
        return code, out.getvalue()

    def test_active_selection_retains_partial_receipts_and_closed_runs(self):
        dest, journal = self._install(self.first)
        second = self._run(self.second)
        closed = self._run(self.third, active=False)
        for name in ("exchange", "jobs", "zips", "dashboards"):
            folder = self.work / name / self.first
            folder.mkdir(parents=True)
            (folder / "reply").write_bytes(b"data")
        archive = self.work / f"{self.first}-abcdef.zip"
        archive.touch()
        plan = story_reset.preview_reset(self.paths, "active", self.first)
        self.assertEqual((plan.file_count, plan.directory_count), (6, 4))
        self.assertIn(archive, plan.paths)
        self.assertFalse((self.state / ".lock").exists())
        self.assertEqual(self._cli("--scope", "active", "--run", self.first, "--yes")[0], 0)
        self.assertFalse(any(path.exists() for path in plan.paths))
        self.assertTrue(second.exists())
        self.assertEqual(len(story_reset.preview_reset(self.paths, "installed").receipts), 1)
        story_reset.execute_reset(self.paths, story_reset.preview_reset(self.paths, "active"))
        self.assertFalse(second.exists())
        self.assertTrue(all(p.exists() for p in (dest, journal, closed)))
        with self.assertRaisesRegex(ValueError, "Not an active run"):
            story_reset.preview_reset(self.paths, "active", self.third)

    def test_work_dry_run_consent_and_managed_cache_cleanup(self):
        self.assertEqual(self._cli("--scope", "work", "--dry-run")[0], 0)
        self.assertFalse(self.work.exists())
        dest, journal = self._install(self.first)
        for name in ("inventory.json", "inventory-lipsync.json", "inventory-movie.json",
                     "cdn_non_translatable.json", "kyouka_inventory.json", "isolation.json",
                     "translation_inspection_ledger.json"):
            (self.state / name).write_bytes(b"{}")
        for name in ("inbox", "1419001", "jobs", "dashboards", "exchange", "zips"):
            folder = self.work / name
            folder.mkdir()
            (folder / "batch_manifest.json").touch()
        notes = self.work / "research.txt"
        notes.touch()
        paths = story_reset.preview_reset(self.paths, "work").paths
        code, output = self._cli("--scope", "work", "--dry-run", "--yes")
        self.assertEqual(code, 0)
        self.assertTrue(all(p.exists() and str(p) in output for p in paths))
        self.assertEqual(self._cli("--scope", "work")[0], 1)
        self.assertFalse((self.state / ".lock").exists())
        self.assertEqual(self._cli("--scope", "work", "--yes")[0], 0)
        self.assertFalse(journal.exists())
        self.assertEqual(set(self.work.iterdir()), {self.state, notes})
        # UX-22: scope="work" preserves cdn_non_translatable.json (only wiped on scope="all").
        self.assertEqual(
            set(self.state.iterdir()),
            {self.state / ".lock", self.state / "cdn_non_translatable.json"},
        )
        self.assertEqual(dest.read_bytes(), b"owned")

    def test_large_active_menu_expands_before_consent_and_respects_lock(self):
        record = self._run(self.first)
        other = self._run(self.second)
        folder = self.work / "jobs" / self.first
        folder.mkdir(parents=True)
        for i in range(32):
            (folder / f"{i}.packet").touch()
        with story_workflow.lock(self.state), self.assertRaises(OSError):
            self._cli("--scope", "active", "--yes")
        self.assertTrue(record.exists())
        with redirect_stdout(StringIO()) as out, mock.patch("builtins.input", side_effect=["1", "2", "d", "y"]):
            story_launcher._reset_menu(self.paths, self.cfg)
        self.assertIn(f"33 items  {folder}", out.getvalue())
        self.assertIn(str(folder / "31.packet"), out.getvalue())
        self.assertFalse(folder.exists() or record.exists())
        self.assertTrue(other.exists())

    def test_installed_uses_undo_for_each_family_and_removes_only_remaining_bundles(self):
        entries = (self._install(self.first), self._install(self.second, LIPSYNC, "love_1812", state="pending"),
                   self._install(self.third, MOVIE, "movie_900672401", state="undo_pending"))
        orphan = self.output / "old/1000002.unity3d"
        orphan.parent.mkdir()
        orphan.touch()
        hidden = self.output / ".manual.unity3d"
        hidden.touch()
        plan = story_reset.preview_reset(self.paths, "installed")
        self.assertEqual(set(plan.paths), {orphan.parent, orphan, *(dest for dest, _ in entries)})
        self.assertEqual(story_worker.read(entries[1][1])["state"], "pending")
        with mock.patch.object(story_apply, "undo", wraps=story_apply.undo) as undo:
            story_reset.execute_reset(self.paths, plan)
        self.assertEqual(undo.call_count, 3)
        for dest, journal in entries:
            self.assertFalse(dest.exists())
            self.assertEqual(story_worker.read(journal)["state"], "undone")
        self.assertTrue(hidden.exists())
        self.assertFalse(orphan.parent.exists())
        self.assertFalse(story_reset.preview_reset(self.paths, "installed").paths)

    def test_reset_binds_remote_head_tree_and_empty_selection_before_local_undo(self):
        dest, journal = self._install(self.first)
        paths = replace(self.paths, web_repo="owner/repo")
        with (mock.patch.object(story_reset.story_web, "inspect_remote_misora_runs") as inspect,
              mock.patch.object(story_reset.story_web, "prune_remote_misora_runs") as prune):
            inspect.return_value = ("a" * 40, {self.first: "b" * 40})
            plan = story_reset.preview_reset(paths, "all")
            for head, tree in (("c", "b"), ("a", "d")):
                inspect.return_value = (head * 40, {self.first: tree * 40})
                with self.assertRaisesRegex(ValueError, "targets changed"):
                    story_reset.execute_reset(paths, plan)
                self.assertTrue(dest.exists() and journal.exists())
            inspect.return_value = ("e" * 40, {})
            story_reset.execute_reset(paths, story_reset.preview_reset(paths, "all"))
            prune.assert_not_called()
            self.assertFalse(dest.exists())

    def test_edited_install_never_falls_through_to_unreceipted_cleanup(self):
        edited, journal = self._install(self.first)
        edited.write_bytes(b"manual edit")
        healthy, _ = self._install(self.second, MOVIE, "movie_900672401")
        self.assertEqual(self._cli("--scope", "all", "--yes")[0], 1)
        self.assertTrue(healthy.exists())
        code, message = self._cli("--scope", "installed", "--yes")
        self.assertEqual(code, 1)
        self.assertIn("manually edited", message)
        self.assertFalse(healthy.exists())
        self.assertEqual(edited.read_bytes(), b"manual edit")
        self.assertEqual(story_worker.read(journal)["state"], "installed")

    def test_reset_all_requires_exact_confirmation_and_uninstalls_first(self):
        dest, journal = self._install(self.first)
        record = self.state / f"{self.first}.json"
        extra = self.output / "storydata_1000003.unity3d"
        extra.touch()
        with redirect_stdout(StringIO()), mock.patch("builtins.input", side_effect=["4", "y", "2", ""]):
            story_launcher._reset_menu(self.paths, self.cfg)
            story_launcher._reset_menu(self.paths, self.cfg)
        self.assertTrue(all(p.exists() for p in (record, journal, dest, extra)))
        with mock.patch.object(story_apply, "undo", side_effect=OSError("busy")), self.assertRaises(OSError):
            self._cli("--scope", "all", "--yes")
        self.assertTrue(all(p.exists() for p in (record, journal, dest, extra)))
        with redirect_stdout(StringIO()), mock.patch("builtins.input", side_effect=["4", "RESET"]):
            story_launcher._reset_menu(self.paths, self.cfg)
        self.assertFalse(any(p.exists() for p in (record, journal, dest, extra)))
        self.assertEqual(list(self.state.iterdir()), [self.state / ".lock"])

    def test_forbidden_roots_selectors_and_forged_global_receipt(self):
        dest, journal = self._install(self.first)
        for path in (self.cdn, self.cdn / "a", self.tl, self.resources / "Global",
                     Path.home(), Path(self.root.anchor), story_workflow._REPO_ROOT):
            with self.subTest(path=path), self.assertRaises(ValueError):
                story_reset.preview_reset(replace(self.paths, work_dir=path), "work")
        with self.assertRaises(ValueError):
            story_reset.preview_reset(replace(self.paths, output_subdir="Global"), "installed")
        for args in (("--scope", "active", "--run", "../Global"), ("--scope", "work", "--run", self.first),
                     ("--scope", "all", "--type", "movie"), ()):
            with self.assertRaises(ValueError):
                self._cli(*args, "--yes")
        story_worker.save(journal, story_worker.read(journal) | {"file": str(self.protected[0])})
        with self.assertRaisesRegex(ValueError, "Unsafe receipt"):
            self._cli("--scope", "all", "--yes")
        self.assertTrue(dest.exists())

    def test_symlink_or_windows_junction_and_stale_preview_rejected(self):
        dest, _ = self._install(self.first)
        plan = story_reset.preview_reset(self.paths, "all")
        jobs = self.work / "jobs"
        jobs.mkdir()
        with self.assertRaisesRegex(ValueError, "targets changed"):
            story_reset.execute_reset(self.paths, plan)
        for link in (jobs / "link", self.output / "link"):
            if os.name == "nt":
                import _winapi
                _winapi.CreateJunction(str(self.resources / "Global"), str(link))
            else:
                link.symlink_to(self.resources / "Global", target_is_directory=True)
            try:
                with self.assertRaises(story_files.StoryValidationError):
                    self._cli("--scope", "all", "--yes")
            finally:
                if os.name == "nt":
                    link.rmdir()
                else:
                    link.unlink()
        self.assertTrue(dest.exists())


class StoryPacketHardeningTests(unittest.TestCase):
    def test_adv_repair_only_writes_bound_arguments(self):
        for selected, expected in (((), ["you", "again"]), ((0,), ["you ", "again"]),
                                   ((1,), ["you", " again"]), ((0, 1), ["you ", "again"])):
            words = ["you", "again"]
            source = ["今年" if 0 in selected else words[0], "再び" if 1 in selected else words[1]]
            doc = _make_doc([(6, ["A", text]) for text in source])
            fields = [{"role": "dialogue", "rows": [i], "arg": 1, "parts": [source[i]],
                       "ids": {0: str(i)}} for i in selected]
            owned = {doc.records[i].uid for i in selected}
            result = story_apply.inject(doc, fields, {str(i): words[i] for i in selected}, str)
            self.assertEqual(result, owned)
            self.assertEqual([r.args for r in doc.records], [["A", word] for word in expected])

    def test_adv_spacing_survives_binary_and_qc_catches_bypass(self):
        source = ["今年も", "よろしく"]
        doc = _make_doc([(6, ["All Three", source[0]]), (8, ["se"]),
                         (6, ["All Three", source[1]]), (10, []), (6, ["A", "Next"])])
        uids = [r.uid for r in doc.records]
        fields = [{"role": "dialogue", "box": 1, "rows": [2 * i], "arg": 1, "parts": [text],
                   "ids": {0: str(i)}} for i, text in enumerate(source)]
        restored = {"0": "We're counting on you", "1": "again this year too♪"}
        self.assertEqual(story_apply.inject(doc, fields, restored, str), {uids[0], uids[2]})
        self.assertEqual([r.uid for r in doc.records], uids)
        reopened = StoryDocument.from_binary(doc.to_binary())
        self.assertEqual([(r.cmd_id, r.args) for r in reopened.records], [
            (6, ["All Three", restored["0"] + " "]), (8, ["se"]),
            (6, ["All Three", restored["1"]]), (10, []), (6, ["A", "Next"])])
        self.assertEqual(reopened.boxes[0].text, "We're counting on you again this year too♪")

        def findings():
            with mock.patch.object(story_qc, "story_packet_opened") as opened:
                raw = reopened.to_binary()
                opened.return_value.__enter__.return_value = _fake_loaded(StoryDocument.from_binary(raw), raw=raw)
                scratch = mock.Mock()
                scratch.read_bytes.return_value = b"UnityFS\0test"
                errors, _ = story_qc.check_compiled_bundle_health(
                    scratch, ADV, "0000021", {"asset": "story", "path_id": "42"}, fields, restored
                )
                return [e.code for e in errors]

        self.assertEqual(findings(), [])
        for glued in (restored["0"], "[FF0000]you[-]", "Hello!", "{playername}", "…"):
            reopened.records[0].args[1] = glued
            self.assertIn("glued_multisegment_boundary", findings(), glued)
        for field, part in zip(fields, ("some", "thing")):
            field["parts"] = [part]
        self.assertNotIn("glued_multisegment_boundary", findings())
        original = _make_doc([(6, ["A", "some"]), (8, ["se"]), (6, ["A", "thing"])])
        story_apply.inject(original, fields, restored, lambda value: value)
        self.assertEqual(original.records[0].args[1], restored["0"])


    def test_numeric_and_blank_meta_nameplates_warning_and_literal_wrap_roundtrip(self):
        doc = _make_doc([
            (0, ["0"]), (0, [""]), (1, ["1"]), (1, [""]),
            (32, ["32"]), (32, [""]), (0, ["Episode title"]),
            (6, ["ヒヨリ", "source\\ntext"]),
        ])
        fields = list(story_packet.fields(doc))
        self.assertEqual([field[0] for field in fields], [[6], [7], [7]])
        # The first occurrence is the shared label and the second is dialogue.

        code = (
            "from core.story_packet import _nameplates; "
            "rows=[{'id':1,'category':'character','jp':'リン（ユニット(alt)','aliases_jp':[]}]; "
            "owners,candidates=_nameplates(rows); assert candidates"
        )
        proc = subprocess.run(
            [sys.executable, "-B", "-W", "error::DeprecationWarning", "-c", code],
            capture_output=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr.decode(errors="replace"))

        wrapped = _make_doc([(6, ["ヒヨリ", "source\\ntext"])])
        wrapped.break_char = "\\n"
        field = {"parts": ["source\\ntext"], "ids": {0: "line"}, "role": "dialogue",
                 "rows": [0], "arg": 1}
        self.assertEqual(wrapped.break_char, "\\n")
        story_apply.inject(wrapped, [field], {"line": "first\nsecond"}, lambda value: value)
        self.assertEqual(wrapped.records[0].args[1], "first\\nsecond")
        blob = wrapped.to_binary()
        self.assertEqual(blob.count(b"\n"), 0)
        restored = StoryDocument.from_binary(blob)
        self.assertEqual(restored.break_char, "\\n")
        self.assertEqual(restored.records[0].args[1], "first\\nsecond")
        self.assertEqual(restored.to_binary().count(b"\n"), 0)
        self.assertEqual(restored.to_binary(), blob)
        self.assertEqual(restored.records[0].cmd_id, 6)
        self.assertEqual(restored.records[0].args[0], "ヒヨリ")
        self.assertIn("\\n", restored.records[0].args[1])
        self.assertNotIn("\n", restored.records[0].args[1])
        self.assertNotIn("\r", restored.records[0].args[1])
        self.assertEqual(restored.records[0].args[1].count("\\n"), 1)
        self.assertEqual(restored.records[0].args[1].split("\\n"), ["first", "second"])
        self.assertEqual(len(restored.to_binary()), len(blob))


class StoryPhase2WorkerProtocolTests(unittest.TestCase):
    def _job(self, root: Path, packets: dict[str, dict], *, seeds=None) -> tuple[Path, dict]:
        (root / "packets").mkdir(parents=True)
        (root / "results").mkdir()
        worker_bytes = Path(story_worker.__file__).read_bytes()
        (root / "worker.py").write_bytes(worker_bytes)
        (root / "AGENTS.md").write_text(story_workflow.render_agents_md("20261227-aabbccdde0", ADV),
                                         encoding="utf-8")
        files = {"worker.py": worker_bytes, "AGENTS.md": (root / "AGENTS.md").read_bytes()}
        for sid, packet in packets.items():
            data = story_worker.encode(packet)
            (root / "packets" / f"{sid}.json").write_bytes(data)
            files[f"packets/{sid}.json"] = data
        job = {"version": 4, "run": "20261227-aabbccdde0", "family": "adv",
               "ids": list(packets), "hashes": {name: story_worker.digest(data)
                                                 for name, data in files.items()}}
        assignment = story_worker.encode(job)
        (root / "ASSIGNMENT.json").write_bytes(assignment)
        expected = story_worker.digest(assignment)
        for sid, seed in (seeds or {}).items():
            state = {"job": expected, "t": seed, "hold": {}, "isolated": {}, "hints": {},
                     "last": {"batch": "seed", "sha": story_worker.digest(story_worker.encode(seed))}}
            story_worker.save(root / "results" / f".ckpt_{sid}.json", state)
        return root, job

    def test_block_reply_escaping_malformed_and_json_compatibility(self) -> None:
        decoded = story_worker.parse_block_reply(
            "\ufeff@batch deadbeef\r\n@1\r\n@@literal at\r\n@hold 2\r\nNeed context\r\n@end\r\n"
        )
        self.assertEqual(decoded, {"batch": "deadbeef", "t": {"1": "@literal at"},
                                   "hold": {"2": "Need context"}})
        for bad in (
            "@1\nvalue\n@end", "@batch deadbeef\n@1\nvalue",
            "@batch deadbeef\n@1\nvalue\n@1\nagain\n@end",
            "@batch deadbeef\n@1\nfirst\nsecond\n@end",
            "@batch deadbeef\n@wat\nvalue\n@end", "@batch deadbeef\n@end\ntrailing",
        ):
            with self.subTest(reply=bad), self.assertRaises(ValueError):
                story_worker.parse_block_reply(bad)
        payload = {"batch": "deadbeef", "t": {"1": "Hello"}, "hold": {}}
        self.assertEqual(story_worker.decode_reply(story_worker.encode(payload)), payload)
        self.assertEqual(story_worker.decode_reply(b"\xef\xbb\xbf  {\"batch\":\"deadbeef\",\"t\":{},\"hold\":{}}"),
                         {"batch": "deadbeef", "t": {}, "hold": {}})

    def test_same_reply_normalizes_wire_format_and_preserves_version_type(self) -> None:
        json_reply = b'{"version":4,"lines":{"1":"Hello","2":"Thanks"}}'
        reordered = b'{ "lines" : {"2":"Thanks","1":"Hello"}, "version":4 }'
        block_reply = b"@v4\n@1\nHello\n@2\nThanks\n@end\n"
        self.assertTrue(story_workflow._same_reply(json_reply, reordered))
        self.assertTrue(story_workflow._same_reply(json_reply, block_reply))
        self.assertFalse(story_workflow._same_reply(
            json_reply, b'{"version":true,"lines":{"1":"Hello","2":"Thanks"}}',
        ))

    def test_mixed_slot_isolation_holds_replay_and_healthy_episode_progress(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "job"
            packets = {
                "1000001": {"lines": {"1": {"text": "こんにちは"},
                                       "2": {"text": "ありがとう"},
                                       "3": {"text": "さようなら"}}, "tokens": {}},
                "1000002": {"lines": {"1": {"text": "おはよう"}}, "tokens": {}},
            }
            self._job(root, packets)
            out = StringIO()
            with redirect_stdout(out):
                story_worker.run_worker(root)
            batch = json.loads(out.getvalue().splitlines()[0])
            token = batch[1]
            reply = {"batch": token, "t": {"1": "Hello there", "2": "TODO"},
                     "hold": {"3": "Need the character name"}}
            stderr = StringIO()
            with redirect_stdout(StringIO()), mock.patch("sys.stderr", stderr):
                story_worker.run_worker(root, reply)
            state = story_worker.read(root / "results" / ".ckpt_1000001.json")
            self.assertEqual(state["t"], {"1": "Hello there"})
            self.assertEqual(state["hold"], {"3": "Need the character name"})
            # 1-pass inline self-heal: first failure queues slot 2 for immediate retry with hint.
            self.assertEqual(state["hints"]["2"], "dummy/note")
            self.assertIn("2", state["retried"])
            self.assertIn("#2: dummy/note", stderr.getvalue())
            self.assertFalse((root / "results" / "1000001.json").exists())
            out = StringIO()
            with redirect_stdout(out):
                story_worker.run_worker(root)
            retry_batch = json.loads(out.getvalue().splitlines()[0])
            with redirect_stdout(StringIO()), mock.patch("sys.stderr", StringIO()):
                story_worker.run_worker(root, {"batch": retry_batch[1], "t": {"2": "TODO"}})
            state = story_worker.read(root / "results" / ".ckpt_1000001.json")
            self.assertEqual(state["isolated"]["2"]["reason"], "dummy/note")
            out = StringIO()
            with redirect_stdout(out):
                story_worker.run_worker(root)
            next_batch = json.loads(out.getvalue().splitlines()[0])
            with redirect_stdout(StringIO()):
                story_worker.run_worker(root, {"batch": next_batch[1], "t": {"1": "Good morning"}})

    def test_sparse_retry_context_hints_and_step_json_stdin_compatibility(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "job"
            packet = {"lines": {str(i): {"text": text} for i, text in enumerate(
                ("こんにちは", "ありがとう", "さようなら", "おはよう"), 1)}, "tokens": {}}
            self._job(root, {"1000001": packet}, seeds={
                "1000001": {"1": "Hello", "3": "Goodbye"},
            })
            seed = story_worker.read(root / "results" / ".ckpt_1000001.json")
            seed["hints"] = {"2": "previous defect"}
            story_worker.save(root / "results" / ".ckpt_1000001.json", seed)
            first = subprocess.run([sys.executable, "-B", "worker.py", "batch"], cwd=root,
                                   capture_output=True, check=False)
            self.assertEqual(first.returncode, 0, first.stderr.decode(errors="replace"))
            rows = [json.loads(line) for line in first.stdout.decode().splitlines()]
            self.assertEqual(next(row[1] for row in rows if row[0] == "2"),
                             {"text": "ありがとう", "hint": "previous defect"})
            prev = next(row[1] for row in rows if row[0] == "prev")
            self.assertEqual(prev, [["", "Hello"]])
            batch = next(row for row in rows if row[0] == "batch")
            payload = {"batch": batch[1], "t": {"2": "Thank you", "4": "Good morning"}}
            (root / "_out.json").write_bytes(story_worker.encode(payload))
            stepped = subprocess.run([sys.executable, "-B", "worker.py", "step", "_out.json"], cwd=root,
                                     capture_output=True, check=False)
            self.assertEqual(stepped.returncode, 0, stepped.stderr.decode(errors="replace"))
            self.assertFalse((root / "_out.json").exists())
            self.assertTrue((root / "results" / "1000001.json").exists())
            replay = subprocess.run([sys.executable, "-B", "worker.py", "step", "-"], cwd=root,
                                    input=story_worker.encode(payload), capture_output=True, check=False)
            self.assertEqual(replay.returncode, 0, replay.stderr.decode(errors="replace"))
            self.assertIn(b'"replay":true', replay.stdout)

    def test_durable_isolation_ledger_open_stale_and_resolved(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            state = Path(td) / ".local"
            state.mkdir()
            story_workflow.record_isolation(
                state, ADV, "1000001", run="20261227-aabbccdde0", source_sha="a" * 64,
                isolated_slots={"2": "wire echo leak"}, preserved_lines={"1": "Hello"},
                episode_error="partial reply",
            )
            path = state / "isolation.json"
            self.assertTrue(path.is_file())
            opened = story_workflow.open_isolations(state, ADV)
            self.assertEqual(opened["1000001"]["preserved_lines"], {"1": "Hello"})
            story_workflow.resolve_isolation(state, ADV, "1000001", run="20261227-aabbccdde0", stale=True)
            ledger = story_workflow._read_isolation_ledger(state)
            self.assertEqual(ledger["adv:1000001"]["state"], "stale")
            story_workflow.record_isolation(
                state, ADV, "1000001", run="20261227-aabbccdde1", source_sha="b" * 64,
                isolated_slots={"2": "wire echo leak"}, preserved_lines={"1": "Hello"},
            )
            story_workflow.resolve_isolation(state, ADV, "1000001", run="20261227-aabbccdde1")
            self.assertEqual(story_workflow._read_isolation_ledger(state)["adv:1000001"]["state"], "resolved")
    def test_wire_echo_guard_collapse_and_partial_host_audit(self) -> None:
        for echo in ("@batch deadbeef", '{"version":4,"lines":{}}', '"arc_overview"'):
            with self.subTest(echo=echo), self.assertRaisesRegex(ValueError, "wire echo leak"):
                story_worker._validate_value({"text": "日本語"}, echo)
        story_worker._validate_value({"text": "Literal @batch deadbeef"}, "Literal @batch deadbeef")
        story_worker._validate_value({"text": "日本語"}, "The @batch process is ready")
        story_worker._validate_value({"text": "日本語"}, "This @batch is ordinary prose")
        for junk in ("TODO list", "Translator note: check", "placeholder"):
            with self.subTest(junk=junk):
                self.assertEqual(story_worker.check_line("日本語", junk), "dummy/note")
        lines = {str(i): {"text": f"日本語 source line number {i}", "role": "dialogue"}
                 for i in range(1, 4)}
        # Short natural English (< 18 chars) allows up to 4 distinct sources before collapse
        self.assertEqual(story_worker._collapse(lines, {k: "Same English" for k in lines}), set())
        self.assertEqual(
            story_worker._collapse(lines, {k: "Repeated longer sentence here" for k in lines}),
            set(lines),
        )

        with tempfile.TemporaryDirectory() as td:
            glossary = load_v4_glossary(_write_minimal_v4_glossary(Path(td)))
            assignment = Assignment(glossary, None)
            srcs = {"1": "こんにちは", "2": "ありがとう"}
            for key, source in srcs.items():
                assignment.add(key, source, context="dialogue")
            packet = story_worker.decode(assignment.payload().encode())
            replay = Assignment.from_state(glossary, assignment.dump_state(),
                                           expected_digest=state_digest(assignment.dump_state()))
            answer = {"version": 4, "lines": {k: "@end" if k == "1" else "Thank you" for k in srcs}}
            with self.assertRaisesRegex(ValueError, "wire echo leak"):
                story_worker.audit(packet, answer, replay, srcs)
            partial, defects = story_worker.audit_partial(packet, answer, replay, srcs)
            self.assertEqual(set(partial), {"2"})
            self.assertEqual(defects["1"], "wire echo leak")

    def test_job_agents_hygiene_tampering_and_rule22_fresh_process(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "job"
            self._job(root, {"1000001": {"lines": {"1": {"text": "こんにちは"}}, "tokens": {}}})
            job = story_worker.check_job_hygiene(root)
            self.assertIn("AGENTS.md", job["hashes"])
            (root / "AGENTS.md").write_text("tampered", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "changed job file: AGENTS.md"):
                story_worker.check_job_hygiene(root)
        code = ("import sys, core, core.story_worker, core.story_workflow; "
                "assert 'tkinter' not in sys.modules and 'UnityPy' not in sys.modules")
        proc = subprocess.run([sys.executable, "-B", "-W", "error::SyntaxWarning", "-c", code],
                              capture_output=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode(errors="replace"))


class StoryPhase2WorkflowTests(unittest.TestCase):
    def test_mixed_install_quarantine_retry_and_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            helper = StoryWorkflowLifecycleAndRoutesTests()
            cdn, tl, work, cfg, _db, _bundles = helper._setup_workspace(tmp)
            docs = {
                "1000001": _make_doc([(0, ["題名"]), (6, ["ヒヨリ", "おはよう"])]),
                "1000002": _make_doc([(0, ["別の題名"]), (6, ["ヒヨリ", "おはよう"]),
                                      (6, ["ヒヨリ", "ありがとう"]), (6, ["ヒヨリ", "さようなら"])]),
            }
            base = ["--cdn-root", str(cdn), "--translation-root", str(tl),
                    "--work-dir", str(work), "--config", str(cfg), "--no-db", "--no-open"]
            installed = []

            def fake_install(sid, source, output, binding, addresses, restored, wrap, journal, occupied,
                             *, run_id=None, report_movie=None):
                output.mkdir(parents=True, exist_ok=True)
                dest = output / ADV.filename(sid)
                payload = ("installed-" + sid).encode()
                dest.write_bytes(payload)
                installed.append(sid)
                story_worker.save(journal, {"sha": _sha256(payload), "file": dest.name,
                                             "state": "installed", "sid": sid,
                                             "source_sha": binding["sha"], "run": run_id})

            with mock.patch("core.story_workflow.opened", helper._fake_opened_ctx(docs)), \
                    mock.patch("core.story_apply.install", side_effect=fake_install):
                self.assertEqual(story_workflow.main([
                    "new", "--via", "agent", "--ids", "1000001,1000002", *base,
                ]), 0)
                (run,) = _run_ids(work)
                record = story_worker.read(work / ".local" / f"{run}.json")
                for sid, binding in record["bindings"].items():
                    packet = story_worker.read(work / "jobs" / run / f"{sid}.packet")
                    lines = list(packet["lines"])
                    answer = {
                        key: " ".join(story_worker.MASK.findall(packet["lines"][key]["text"]))
                        + f" English line {i}"
                        for i, key in enumerate(lines, 1)
                    }
                    if sid == "1000002":
                        answer[lines[1]] = " ".join(story_worker.MASK.findall(
                            packet["lines"][lines[1]]["text"])) + " @end"
                    result = {"version": 4, "lines": answer}
                    target = work / "exchange" / run / "results" / f"{binding['file']}.json"
                    target.write_bytes(story_worker.encode(result))
                self.assertEqual(story_workflow.main(["apply", "--run", run, *base]), 2)
                self.assertEqual(installed, ["1000001"])
                ledger = story_worker.read(work / ".local" / "isolation.json")
                case = ledger["adv:1000002"]
                self.assertEqual(case["state"], "open")
                # Pure-masked label slot is auto-resolved host-side, so preserved count is len(lines) - 1.
                self.assertEqual(len(case["preserved_lines"]), len(lines) - 1)
                self.assertEqual(len(case["isolated_slots"]), 1)

                self.assertEqual(story_workflow.main([
                    "retry-isolated", "--ids", "1000002", "--via", "hybrid", "--batch-size", "1", *base,
                ]), 0)
                retries = [r for r in _run_ids(work) if r != run]
                self.assertEqual(len(retries), 1)
                retry = retries[0]
                retry_record = story_worker.read(work / ".local" / f"{retry}.json")
                binding = retry_record["bindings"]["1000002"]
                self.assertEqual(set(retry_record["batches"]), {"b01"})
                exchange = work / "exchange" / retry / "b01"
                state = story_worker.read(exchange / "results" / f".ckpt_{binding['file']}.json")
                self.assertEqual(len(state["t"]), len(case["preserved_lines"]))
                self.assertEqual(len(state["hints"]), 1)
                out = StringIO()
                with redirect_stdout(out):
                    story_worker.run_worker(exchange)
                rows = [json.loads(line) for line in out.getvalue().splitlines()]
                current = [row[0] for row in rows if row[0].isdigit()]
                self.assertEqual(len(current), 1)
                self.assertIn("hint", next(row[1] for row in rows if row[0] == current[0]))
                self.assertEqual(len(next(row[1] for row in rows if row[0] == "prev")), 1)
                retry_packet = story_worker.read(work / "jobs" / retry / f"{binding['file']}.packet")
                retry_answer = {
                    key: " ".join(story_worker.MASK.findall(value["text"])) + " Resolved line"
                    for key, value in retry_packet["lines"].items()
                }
                (exchange / "results" / f"{binding['file']}.json").write_bytes(
                    story_worker.encode({"version": 4, "lines": retry_answer}))
                self.assertEqual(story_workflow.main(["apply", "--run", retry, *base]), 0)
                ledger = story_worker.read(work / ".local" / "isolation.json")
                self.assertEqual(ledger["adv:1000002"]["state"], "resolved")

    def test_retry_parser_launcher_option_and_wrap_override_font_order(self) -> None:
        lib = SimpleNamespace(isolations={"1000001": {}}, retry_isolated=mock.Mock(return_value=0))
        with mock.patch.object(story_workflow, "choose", return_value="agent"):
            story_workflow._menu(lib, False, {}, "6")
        lib.retry_isolated.assert_called_once_with(via="agent", no_db=False)
        with tempfile.TemporaryDirectory() as td:
            from types import ModuleType
            fake_image = SimpleNamespace(truetype=mock.Mock(return_value=SimpleNamespace(getlength=lambda s: len(s))))
            fake_pil = ModuleType("PIL")
            fake_pil.ImageFont = fake_image
            with mock.patch.dict(sys.modules, {"PIL": fake_pil}), \
                    mock.patch("core.story_apply.Path", return_value=SimpleNamespace(resolve=lambda: Path(td))), \
                    mock.patch("core.word_wrap.wrap_text", return_value=SimpleNamespace(wrapped_text="wrapped")):
                wrapped = story_apply.wrapper(True)
                self.assertEqual(wrapped("text"), "wrapped")
                first = Path(fake_image.truetype.call_args.args[0])
                self.assertEqual(first, Path(td).parents[1] / "assets" / "fonts" / "Nunito-Bold.ttf")

            cdn, tl, work = (Path(td) / name for name in ("cdn", "tl", "work"))
            cdn.mkdir(); tl.mkdir()
            cfg = Path(td) / "config.json"
            cfg.write_text('{"story_workflow":{"word_wrap":false}}', encoding="utf-8")
            overrides = {"cdn_root": str(cdn), "translation_root": str(tl), "work_dir": str(work)}
            args = SimpleNamespace(word_wrap="on", no_db=False)
            self.assertTrue(story_workflow._resolve(args, cfg, overrides, ADV)[2])
            args.word_wrap = "off"
            self.assertFalse(story_workflow._resolve(args, cfg, overrides, ADV)[2])

    def test_check_line_and_glossary_v4_gasp_particle_and_ruby_rules(self) -> None:
        from core.glossary_v4.masking import PROTECTED_SPAN_RE
        from core.glossary_v4.worker import _protected_spans_match

        for src, dst in (("[rub:]職業[/rub]", "[rub:]Class[/rub]"),
                         ("参照 https://example.com/ミラ", "See https://example.com/ミラ")):
            self.assertIsNone(story_worker.check_line(src, dst))
            self.assertTrue(_protected_spans_match(PROTECTED_SPAN_RE, src, dst))
        src, dst = "[rub:ジョブ]職業[/rub]", "[rub:]Class[/rub]"
        self.assertEqual(story_worker.check_line(src, dst), "tags/variables")
        self.assertFalse(_protected_spans_match(PROTECTED_SPAN_RE, src, dst))

        # Pure gasp/pause and token+particle fragments must pass Gate-1.
        self.assertIsNone(story_worker.check_line("……っ！", "...!"))
        self.assertIsNone(story_worker.check_line("っ！！", "!!"))
        self.assertIsNone(story_worker.check_line("{0}は、", "{0},"))
        self.assertIsNone(story_worker.check_line("{0}が", "{0}"))

        # Genuine empty truncations of meaningful JP must still fail.
        self.assertEqual(story_worker.check_line("の？", "..."), "empty translation")
        self.assertEqual(story_worker.check_line("こんにちは", "...!"), "empty translation")

        # Translated ruby, consolidated emphasis dots, and ruby/token reordering must pass both gates.
        self.assertIsNone(story_worker.check_line("[rub:ジョブ]職業[/rub]の特性", "The [rub:Job]Class[/rub]'s nature"))
        self.assertTrue(_protected_spans_match(PROTECTED_SPAN_RE, "[rub:ジョブ]職業[/rub]の特性", "The [rub:Job]Class[/rub]'s nature"))
        src_dots = "[rub:・]貴[/rub][rub:・]方[/rub][rub:・]を[/rub]"
        dst_dots = "[rub:・]I believe in you.[/rub]"
        self.assertIsNone(story_worker.check_line(src_dots, dst_dots))
        self.assertTrue(_protected_spans_match(PROTECTED_SPAN_RE, src_dots, dst_dots))
        src_swap = "[rub:あちら]『現実』[/rub]側の{0}"
        dst_swap = "with {0} on [rub:over there]reality[/rub]"
        self.assertIsNone(story_worker.check_line(src_swap, dst_swap))
        self.assertTrue(_protected_spans_match(PROTECTED_SPAN_RE, src_swap, dst_swap))

        # Dropped, invented, unbalanced, empty, or hallucinated JP ruby must fail.
        self.assertEqual(story_worker.check_line("[rub:ジョブ]職業[/rub]", "Class"), "tags/variables")
        self.assertFalse(_protected_spans_match(PROTECTED_SPAN_RE, "[rub:ジョブ]職業[/rub]", "Class"))
        self.assertEqual(story_worker.check_line("職業", "[rub:Job]Class[/rub]"), "tags/variables")
        self.assertFalse(_protected_spans_match(PROTECTED_SPAN_RE, "職業", "[rub:Job]Class[/rub]"))
        self.assertEqual(story_worker.check_line("[rub:ジョブ]職業[/rub]", "[rub:謎]Class[/rub]"), "tags/variables")
        self.assertEqual(story_worker.check_line("[rub:ジョブ]職業[/rub]", "[rub:Job]Class"), "tags/variables")

    def test_api_collect_compares_both_replies_and_blocks_divergence(self):
        from core import story_web

        run = "20261230-aaaaaaaaaa"
        prefix = f"Misora/{run}/0123456789"
        lib = mock.Mock()
        lib.current.return_value = {"exchange": prefix, "bindings": {"1000001": {}}}
        with (mock.patch.object(story_web, "_select_transport", return_value=("api", "owner/repo")),
              mock.patch.object(story_web, "GitHubBoard") as factory):
            board = factory.return_value
            board.head_sha.return_value = "a" * 40
            board.worker_branch_refs.return_value = {"b01": "b" * 40}
            board.list_tree_blobs.side_effect = lambda ref, _: {f"{prefix}/results/x.json": (ref, 99)}
            board.read_blob.side_effect = lambda sha, _: story_worker.encode({"version": 4, "lines": {"1": sha}})
            for status, want in (("behind", "main"), ("ahead", f"misora/{run}/b01"), ("diverged", None)):
                board.request.return_value = {"status": status}
                blocked = {}
                hits = list(story_web._web_results(lib, run, {"x.json": "1000001"}, blocked=blocked))
                self.assertEqual([h[2] for h in hits], [want] if want else [])
                self.assertEqual(bool(blocked), want is None)

    def test_remote_misora_prune_and_reset_all_integration(self) -> None:
        from core import story_web
        if not story_web.has_git_cli():
            self.skipTest("git CLI not available")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            remote = root / "remote.git"
            work = root / "seed"
            remote.mkdir()
            work.mkdir()
            env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
            def git(cwd, *args):
                return subprocess.run(
                    ["git", "-C", str(cwd), *args],
                    check=True, capture_output=True, text=True, env=env,
                ).stdout.strip()
            git(remote, "init", "--bare", "--initial-branch=main")
            git(work, "init", "--initial-branch=main")
            git(work, "config", "user.name", "Test")
            git(work, "config", "user.email", "test@local.invalid")
            (work / "README.md").write_text("keep me\n", encoding="utf-8")
            for rid in ("20261230-aaaaaaaaaa", "20261230-bbbbbbbbbb"):
                p = work / "Misora" / rid / "0123456789" / "WORKER_RULES.md"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(f"rules {rid}\n", encoding="utf-8")
            git(work, "add", ".")
            git(work, "commit", "-m", "seed")
            git(work, "remote", "add", "origin", str(remote))
            git(work, "push", "origin", "main")

            found = story_web.list_remote_misora_runs("owner/repo", remote_url=str(remote))
            self.assertEqual(found, ("20261230-aaaaaaaaaa", "20261230-bbbbbbbbbb"))

            head, trees = story_web.inspect_remote_misora_runs("owner/repo", remote_url=str(remote))
            self.assertEqual(head, git(work, "rev-parse", "HEAD"))
            self.assertEqual(tuple(sorted(trees)), found)
            sha1, removed1 = story_web.prune_remote_misora_runs(
                "owner/repo", runs=("20261230-aaaaaaaaaa",), remote_url=str(remote),
            )
            self.assertTrue(sha1)
            self.assertEqual(removed1, ("20261230-aaaaaaaaaa",))
            self.assertEqual(
                story_web.list_remote_misora_runs("owner/repo", remote_url=str(remote)),
                ("20261230-bbbbbbbbbb",),
            )

            with self.assertRaisesRegex(ValueError, "Remote main changed"):
                story_web.prune_remote_misora_runs(
                    "owner/repo", runs=found[1:], remote_url=str(remote), expected_head_sha=head)
            sha2, removed2 = story_web.prune_remote_misora_runs(
                "owner/repo", all_runs=True, remote_url=str(remote),
            )
            self.assertTrue(sha2)
            self.assertEqual(removed2, ("20261230-bbbbbbbbbb",))
            self.assertEqual(story_web.list_remote_misora_runs("owner/repo", remote_url=str(remote)), ())
            # Non-Misora files in the repository must remain completely untouched.
            tree = git(remote, "ls-tree", "-r", "--name-only", "refs/heads/main").splitlines()
            self.assertEqual(tree, ["README.md"])

    def test_dashboard_stale_run_guard_and_query_url(self) -> None:
        from core import story_dashboard
        html = story_dashboard.render_unified([{
            "run": "20261230-caef09a54e", "family": "ADV Story", "mode": "Hybrid",
            "episodes": [], "batches": [], "complete": False,
        }])
        self.assertIn('id="staleBanner"', html)
        self.assertIn("was reset or removed", html)
        self.assertIn('new URLSearchParams(location.search).get("run")', html)

        opened = []
        with mock.patch.object(story_dashboard.webbrowser, "open", side_effect=lambda u: opened.append(u) or True):
            ok = story_dashboard.open_dashboard(
                Path("latest_dashboard.html"), enabled=True,
                url="http://127.0.0.1:8765/", active_run="20261230-caef09a54e",
            )
        self.assertTrue(ok)
        self.assertEqual(len(opened), 1)
        self.assertIn("run=20261230-caef09a54e", opened[0])
        self.assertIn("ts=", opened[0])

if __name__ == "__main__":
    unittest.main()
