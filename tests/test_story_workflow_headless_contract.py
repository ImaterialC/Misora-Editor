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
from contextlib import closing, contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import (
    bundle_io,
    story_apply,
    story_bundle,
    story_files,
    story_packet,
    story_worker,
    story_workflow,
)
from core.glossary_v4 import Assignment, state_digest
from core.glossary_v4 import load as load_v4_glossary
from core.glossary_v4.validation import _SUPPORTED_PLACEHOLDER, _SUPPORTED_RULE_PATTERN
from core.lipsync_others import LipSyncOthersDocument
from core.story_ast import _CMD_MAP, Record, StoryDocument
from core.story_family import LIPSYNC, MOVIE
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
        for bad in ("", "../x", "a/../b", "/abs", "a\\", "C:x", "CON", "a/NUL.txt", "a "):
            with self.subTest(bad=bad), self.assertRaises(story_files.StoryValidationError):
                story_files.validate_safe_relative_path(bad)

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
            self.assertEqual(set(packet), {"lines", "terms", "tokens", "speakers", "meta"})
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
        code = (
            "import sys; import core; import core.story_workflow; import core.story_dashboard; "
            "assert 'tkinter' not in sys.modules and 'UnityPy' not in sys.modules"
        )
        proc = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode(errors="replace"))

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
        def _cm(path):
            p = Path(path)
            raw = p.read_bytes()
            sid = next(k for k in docs_by_sid if k in p.name)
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
                         *, report_movie=None):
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
                story_worker.save(journal, {"sha": _sha256(payload), "file": dest.name, "state": "installed"})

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
                self.assertEqual(story_workflow.main(["status", "--run", movie_run, *base]), 0)
                with self.assertRaisesRegex(ValueError, "run family mismatch"):
                    story_workflow.main(["apply", "--run", movie_run, "--type", "lipsync", *base])
                self.assertEqual(story_workflow.main(["undo", "--run", movie_run, "--yes", *base]), 0)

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

            def _fake_install(sid, source, output, binding, addresses, restored, wrap, journal, occupied):
                output.mkdir(parents=True, exist_ok=True)
                dest = output / f"storydata_{sid}.unity3d"
                payload = f"installed-{sid}".encode()
                dest.write_bytes(payload)
                story_worker.save(journal, {"sha": _sha256(payload), "file": dest.name, "state": "installed"})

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
                    "new", "--via", "zip", "--ids", "1000003", "--no-db", *base,
                ])
                self.assertEqual(rc_zip, 0)
                (zip_run,) = _run_ids(work) - before_runs
                zip_path = next(work.glob(f"{zip_run}-*.zip"))
                ret_zip = tmp / "returned.zip"
                with zipfile.ZipFile(zip_path) as zin, zipfile.ZipFile(ret_zip, "w") as zout:
                    for name in zin.namelist():
                        if name.startswith("packets/"):
                            pkt = json.loads(zin.read(name).decode("utf-8"))
                            zout.writestr("results/" + Path(name).name, json.dumps(self._valid_reply(pkt)))
                self.assertEqual(story_workflow.main(["collect", "--run", zip_run, "--zip", str(ret_zip), *base]), 0)

                # An installed receipt alone cannot authorize a modified output.
                edited = out_dir / "storydata_1000003.unity3d"
                self.assertTrue(edited.is_file())
                edited.write_bytes(b"tampered")
                self.assertEqual(story_workflow.main(["apply", "--run", zip_run, *base]), 1)
                self.assertEqual(edited.read_bytes(), b"tampered")

                # Changed glossary rejected on apply
                _write_minimal_v4_glossary(tl, extra_term=("魔物", "Monster"))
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


if __name__ == "__main__":
    unittest.main()
