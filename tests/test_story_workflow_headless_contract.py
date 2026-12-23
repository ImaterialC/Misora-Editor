"""Pure-stdlib contracts for native Glossary v4 ADV Story CLI & safety modules."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock
import zipfile

from core import bundle_io, story_apply, story_bundle, story_files, story_packet, story_worker, story_workflow
from core.glossary_v4 import Assignment, load as load_v4_glossary, state_digest
from core.glossary_v4.validation import _SUPPORTED_PLACEHOLDER, _SUPPORTED_RULE_PATTERN
from core.story_ast import Record, StoryDocument, _CMD_MAP
from core.story_family import LIPSYNC, MOVIE
from core.lipsync_others import LipSyncOthersDocument
from core.subtitle_doc import SubtitleDocument


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_minimal_v4_glossary(root: Path, *, extra_term: tuple[str, str] | None = None) -> Path:
    gdir = root / "docs" / "glossary"
    gdir.mkdir(parents=True, exist_ok=True)
    names = "characters nicknames guilds locations terms variants units rules honorifics".split()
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


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return proc.stdout.strip()


class StoryFilesAndBundleSafetyTests(unittest.TestCase):
    def test_relative_path_rejects_traversal_and_reserved_names(self) -> None:
        self.assertEqual(story_files.validate_safe_relative_path("Auto/Misora"), "Auto/Misora")
        for bad in ("", "../x", "a/../b", "/abs", "a\\", "C:x", "CON", "a/NUL.txt", "a "):
            with self.subTest(bad=bad):
                with self.assertRaises(story_files.StoryValidationError):
                    story_files.validate_safe_relative_path(bad)

    def test_reparse_guard_rejects_symlink_or_reparse_attribute(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "file.bin"
            target.write_bytes(b"ok")
            fake_stat = SimpleNamespace(st_mode=0o100644, st_file_attributes=0x0400)
            with mock.patch("core.story_files.os.lstat", return_value=fake_stat):
                with self.assertRaises(story_files.StoryValidationError):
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
            with mock.patch("core.bundle_io.get_unitypy", return_value=fake_unity):
                with self.assertRaises(story_bundle.StoryValidationError):
                    story_bundle.open_bundle_story(bundle)

            dup_pid_unity = SimpleNamespace(load=lambda _b: _Env([_Obj(1, "a"), _Obj(1, "a")]))
            with mock.patch("core.bundle_io.get_unitypy", return_value=dup_pid_unity):
                with self.assertRaises(story_bundle.StoryValidationError):
                    story_bundle.open_bundle_story(bundle)

            unreadable_unity = SimpleNamespace(load=lambda _b: _Env([_Obj(1, "a", fail=True)]))
            with mock.patch("core.bundle_io.get_unitypy", return_value=unreadable_unity):
                with self.assertRaises(story_bundle.StoryValidationError):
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
            self.assertEqual(set(packet.keys()), {"lines", "terms", "tokens"})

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
            data = f"bundle-{sid}".encode("utf-8")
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
        sqlite3.connect(db).close()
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
                    "--work-dir", str(work), "--config", str(cfg)]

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
                lip_run = next(p.stem for p in (work / ".local").glob("202612*.json"))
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
                movie_run = next(p.stem for p in (work / ".local").glob("202612*.json") if p.stem != lip_run)
                packet = story_worker.read(work / "jobs" / movie_run / "movie_900672401.packet")
                returned = tmp / "returned.zip"
                with zipfile.ZipFile(returned, "w") as archive:
                    binding = json.loads((work / ".local" / f"{movie_run}.json").read_text())["bindings"]["movie_900672401"]
                    reply = self._valid_reply(packet)
                    for key, value in packet["lines"].items():
                        if value["text"] == "English":
                            reply["lines"][key] = "English"
                    archive.writestr(f"results/{binding['file']}.json", json.dumps(reply))
                self.assertEqual(story_workflow.main(["collect", "--run", movie_run, "--zip", str(returned), *base]), 0)
                review = json.loads((work / "jobs" / movie_run / "movie_900672401.review.json").read_text())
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
                payload = f"installed-{sid}".encode("utf-8")
                dest.write_bytes(payload)
                story_worker.save(journal, {"sha": _sha256(payload), "file": dest.name, "state": "installed"})

            real_resolve = story_workflow.units.resolve
            with (
                mock.patch("core.story_workflow.opened", self._fake_opened_ctx(docs)),
                mock.patch("core.story_workflow.units.resolve", side_effect=lambda _db, g, no_db=False: real_resolve(None, g, no_db=True)),
                mock.patch("core.story_apply.install", side_effect=_fake_install),
            ):
                base = [
                    "--cdn-root", str(cdn), "--translation-root", str(tl),
                    "--work-dir", str(work), "--config", str(cfg),
                ]
                # 1. Legacy pre-v4 job isolation
                (work / ".local").mkdir(parents=True, exist_ok=True)
                (work / ".local" / "20260101-legacy0001.json").write_text(
                    json.dumps({"run": "20260101-legacy0001", "version": 2, "bindings": {}}),
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(ValueError, "Pre-v4 job"):
                    story_workflow.main(["apply", "--run", "20260101-legacy0001", *base])

                # 2. Agent route with DB -> remove DB -> offline apply -> receipt undo (twice, missing, edited)
                rc = story_workflow.main([
                    "new", "--via", "agent", "--ids", "1000001,1000002",
                    "--master-db", str(db), *base,
                ])
                self.assertEqual(rc, 0)
                run_id = sorted(p.stem for p in (work / ".local").glob("202612*.json"))[-1]
                record = json.loads((work / ".local" / f"{run_id}.json").read_text(encoding="utf-8"))
                ex = work / "exchange" / run_id
                for sid, meta in record["bindings"].items():
                    pkt = json.loads((ex / "packets" / f"{meta['file']}.json").read_text(encoding="utf-8"))
                    (ex / "results" / f"{meta['file']}.json").write_text(
                        json.dumps(self._valid_reply(pkt), ensure_ascii=False), encoding="utf-8"
                    )
                db.unlink()
                self.assertEqual(story_workflow.main(["apply", "--run", run_id, *base]), 0)
                self.assertTrue((out_dir / "storydata_1000001.unity3d").is_file())

                # Repeated undo succeeds idempotently.
                self.assertEqual(story_workflow.main(["undo", "--run", run_id, "--yes", *base]), 0)
                self.assertFalse((out_dir / "storydata_1000001.unity3d").exists())
                self.assertEqual(story_workflow.main(["undo", "--run", run_id, "--yes", *base]), 0)

                # Explicit --no-db ZIP route + collect
                before_runs = {p.stem for p in (work / ".local").glob("202612*.json")}
                rc_zip = story_workflow.main([
                    "new", "--via", "zip", "--ids", "1000003", "--no-db", *base,
                ])
                self.assertEqual(rc_zip, 0)
                zip_run = next(iter({p.stem for p in (work / ".local").glob("202612*.json")} - before_runs))
                zip_path = next(work.glob(f"{zip_run}-*.zip"))
                ret_zip = tmp / "returned.zip"
                with zipfile.ZipFile(zip_path) as zin, zipfile.ZipFile(ret_zip, "w") as zout:
                    for name in zin.namelist():
                        if name.startswith("packets/"):
                            pkt = json.loads(zin.read(name).decode("utf-8"))
                            zout.writestr("results/" + Path(name).name, json.dumps(self._valid_reply(pkt)))
                self.assertEqual(story_workflow.main(["collect", "--run", zip_run, "--zip", str(ret_zip), *base]), 0)

                # Changed glossary rejected on apply
                _write_minimal_v4_glossary(tl, extra_term=("魔物", "Monster"))
                with self.assertRaisesRegex(ValueError, "glossary changed"):
                    story_workflow.main(["apply", "--run", zip_run, *base])

                # Edited output blocks undo
                edited = out_dir / "storydata_1000003.unity3d"
                edited.write_bytes(b"tampered")
                self.assertEqual(story_workflow.main(["undo", "--run", zip_run, "--yes", *base]), 1)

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
                with mock.patch("core.story_workflow._sync_web_repo"):
                    self.assertIn("example/story-web", story_workflow._infer_web_repo(
                        _git(web_repo, "remote", "get-url", "origin")
                    ))


if __name__ == "__main__":
    unittest.main()
