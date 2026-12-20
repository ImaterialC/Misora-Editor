#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""STORY-BATCH-01 (Phase A3 / PR 2) pure-stdlib headless contract suite.

Zero Tk imports, zero UnityPy dependency, zero binary .unity3d fixtures.
Uses an in-memory fake UnityPy environment over real `StoryDocument.to_binary()` / `from_binary()`.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import core.bundle_io as bio
import core.glossary_plugin as gp
from core.glossary_plugin.session import (
    extract_glossary_envelope,
    parse_canonical_sparse_csif,
    parse_canonical_sparse_csif_with_metadata,
)
from core.story_ast import Record, StoryDocument
import core.story_batch as sb
from core.story_batch.cli import main as cli_main
from core.story_batch.models import (
    StoryBatchValidationError,
    normalize_cli_absolute_path,
)


def _minimal_glossary_dict(*, updated_at: str = "2026-12-21") -> dict:
    return {
        "schema_version": 3,
        "meta": {
            "role": "Synthetic STORY-BATCH-01 fixture",
            "updated_at": updated_at,
            "policy": {},
            "id_ranges": {
                "character": [1000, 1999],
                "nickname_or_title": [2000, 2999],
                "guild": [3000, 3999],
                "term_or_location": [4000, 4999],
                "variant": [5000, 5999],
            },
            "placeholder": {
                "template": "[[G_{tag}_{id}]]",
                "slotted_template": "[[G_{tag}_{id}:{slot}]]",
                "regex": r"\[\[G_(F|M|PL|IT|U)_(\d{4,})(?::([a-z0-9_]+))?\]\]",
                "leak_regex": r"\[\[[Gg]_[^\]]*\]\]|\[\[[Gg]_|(?<![A-Za-z0-9_])[Gg]_[A-Za-z]+_\d{4,}(?::[A-Za-z0-9_]+)?(?![A-Za-z0-9_])",
                "tags": ["F", "M", "PL", "IT", "U"],
            },
        },
        "entries": [
            {
                "id": 1901,
                "category": "character",
                "jp": "ヒヨリ",
                "en": "Hiyori",
                "gender": "F",
                "pronoun": "she",
                "gender_status": "verified",
                "mode": "auto",
            },
            {
                "id": 1902,
                "category": "character",
                "jp": "マツリ",
                "en": "Matsuri",
                "gender": "F",
                "pronoun": "she",
                "gender_status": "verified",
                "mode": "auto",
            },
        ],
        "honorifics": {
            "policy": "Synthetic fixture using contract slots.",
            "suffixes": [
                {"slot": "san", "jp": ["さん"], "en": "-san"},
                {"slot": "kun", "jp": ["くん"], "en": "-kun"},
                {"slot": "chan", "jp": ["ちゃん"], "en": "-chan"},
                {"slot": "sama", "jp": ["さま", "様"], "en": "-sama"},
                {"slot": "senpai", "jp": ["せんぱい", "先輩"], "en": "-senpai"},
                {"slot": "sensei", "jp": ["せんせい", "先生"], "en": "-sensei"},
                {"slot": "dono", "jp": ["殿"], "en": "-dono"},
                {"slot": "han", "jp": ["はん"], "en": "-han"},
                {"slot": "tan", "jp": ["たん"], "en": "-tan"},
                {"slot": "cchi", "jp": ["っち"], "en": "-cchi"},
            ],
            "suffix_lexeme_excludes": [],
            "standalone_or_kinship": [],
        },
        "character_voices": [],
        "unit_overrides": {},
        "non_playable_units": {},
        "guardrails": {
            "forbidden_rhs_patterns": [
                {
                    "id": "TL_NOTE_LEAK",
                    "pattern": r"\bTL\s*Note\s*:",
                    "reason": "Translation note leakage",
                }
            ],
            "protected_contexts": ["dialogue"],
        },
    }


def _make_story_doc(*, with_metadata: bool = True, with_dialogue: bool = True) -> StoryDocument:
    records = []
    if with_metadata:
        records.extend([
            Record(cmd_id=0, cmd_name="fade", args=["第1話 タイトル"]),
            Record(cmd_id=1, cmd_name="log", args=["ヒヨリと{0}の物語。"]),
            Record(cmd_id=32, cmd_name="cmd_32", args=["サブタイトル"]),
        ])
    if with_dialogue:
        records.extend([
            Record(cmd_id=6, cmd_name="print", args=["ヒヨリ", "こんにちは、マツリ！"]),
            Record(cmd_id=13, cmd_name="wait", args=["0.5"]),
            Record(cmd_id=6, cmd_name="print", args=["ヒヨリ", "一緒に進もう。"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["マツリ", "ヒヨリ、任せて！"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=35, cmd_name="tag", args=["静かな夜だった。"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
        ])
    return StoryDocument(records)


def _encode_fake_bundle(assets: list[dict]) -> bytes:
    """Serialize fake bundle objects as JSON bytes for our mocked UnityPy loader."""
    payload = []
    for a in assets:
        item = dict(a)
        if isinstance(item.get("script"), bytes):
            item["script_hex"] = item.pop("script").hex()
        if isinstance(item.get("raw"), bytes):
            item["raw_hex"] = item.pop("raw").hex()
        payload.append(item)
    return json.dumps({"assets": payload}, ensure_ascii=False).encode("utf-8")


class _FakeTextAssetData:
    def __init__(self, obj: "_FakeBundleObj") -> None:
        self._obj = obj
        self.m_Name = obj._name
        self.m_Script = obj._script

    def save(self) -> None:
        if isinstance(self.m_Script, str):
            self._obj._script = self.m_Script.encode("utf-8", "surrogateescape")
        else:
            self._obj._script = bytes(self.m_Script)
        self._obj._name = self.m_Name


class _FakeBundleObj:
    def __init__(self, type_name: str, path_id: int, name: str, script: bytes, *, readable: bool = True, raw: bytes = b"") -> None:
        self.type = SimpleNamespace(name=type_name)
        self.path_id = path_id
        self._name = name
        self._script = script
        self._readable = readable
        self._raw = raw or script
        self.assets_file = SimpleNamespace(name="CAB-fake")

    def read(self) -> _FakeTextAssetData:
        if not self._readable:
            raise RuntimeError("unreadable asset")
        return _FakeTextAssetData(self)

    def get_raw_data(self) -> bytes:
        return self._raw


class _FakeBundleFile:
    def __init__(self, env: "_FakeUnityEnv") -> None:
        self._env = env

    def save(self, packer: str = "original") -> bytes:
        assets = []
        for o in self._env.objects:
            assets.append(
                {
                    "type": o.type.name,
                    "path_id": o.path_id,
                    "name": o._name,
                    "script": o._script,
                    "readable": o._readable,
                    "raw": o._raw,
                }
            )
        return _encode_fake_bundle(assets)


class _FakeUnityEnv:
    def __init__(self, raw_bytes: bytes) -> None:
        data = json.loads(raw_bytes.decode("utf-8"))
        self.objects = [
            _FakeBundleObj(
                a["type"],
                a["path_id"],
                a.get("name", ""),
                bytes.fromhex(a.get("script_hex", "")),
                readable=a.get("readable", True),
                raw=bytes.fromhex(a.get("raw_hex", "")),
            )
            for a in data["assets"]
        ]
        self.file = _FakeBundleFile(self)
        self.files = {}
        self.assets = []
        self.cabs = {}
        self.container = {}


class _FakeUnityPy:
    @staticmethod
    def load(raw_bytes: bytes) -> _FakeUnityEnv:
        return _FakeUnityEnv(raw_bytes)


class StoryBatchHeadlessContractTests(unittest.TestCase):
    def test_fresh_process_zero_tk_zero_unitypy_and_help(self) -> None:
        probe = subprocess.run(
            [
                sys.executable,
                "-B",
                "-W",
                "error::SyntaxWarning",
                "-c",
                (
                    "import sys, core.story_batch as sb; "
                    "bad = [m for m in ('tkinter', '_tkinter', 'UnityPy', 'misora', 'ui') if m in sys.modules]; "
                    "assert not bad, bad; "
                    "print('OK', len(sb.__all__))"
                ),
            ],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertTrue(probe.stdout.startswith("OK "))

        help_run = subprocess.run(
            [sys.executable, "-B", "-W", "error::SyntaxWarning", "-m", "core.story_batch", "--help"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("extract", help_run.stdout)
        self.assertIn("export", help_run.stdout)
        self.assertIn("verify", help_run.stdout)
        self.assertIn("rebuild", help_run.stdout)

    def test_session_fence_hardening_and_metadata_parser(self) -> None:
        nonce = "A" * 24
        # Single clean backtick fence containing literal ~~~ inside dialogue body MUST pass
        single_ok = f"```text\nGLOSS-SESSION: {nonce}\n@@#1|_\n~~~\nhello\n```\n"
        got_nonce, body = extract_glossary_envelope(single_ok)
        self.assertEqual(got_nonce, nonce)
        parsed = parse_canonical_sparse_csif(body)
        self.assertEqual(parsed[0].text, "~~~\nhello")

        # Mismatched fence delimiters must reject
        with self.assertRaises(gp.GlossarySessionError):
            extract_glossary_envelope(f"```\nGLOSS-SESSION: {nonce}\n@@#1|_\nhi\n~~~\n")

        # Multi-fence smuggling must reject
        with self.assertRaises(gp.GlossarySessionError):
            extract_glossary_envelope(
                f"```\nGLOSS-SESSION: {nonce}\n@@#1|_\nhi\n```\nchatty\n```\n@@#2|_\nbye\n```\n"
            )

        # Metadata directives rejected when allow_metadata=False (GUI default)
        with self.assertRaises(gp.GlossarySessionError):
            parse_canonical_sparse_csif("@@!title\nHello\n@@#1|_\nLine\n")

        # Metadata-only accepted only when allow_metadata=True & allow_metadata_only=True
        with self.assertRaises(gp.GlossarySessionError):
            parse_canonical_sparse_csif_with_metadata("@@!title\nHello\n", allow_metadata=True, allow_metadata_only=False)
        meta_doc = parse_canonical_sparse_csif_with_metadata(
            "@@!title\nHello\n@@!summary\n\\@@escaped\n",
            allow_metadata=True,
            allow_metadata_only=True,
            allowed_metadata_fields=("title", "summary"),
        )
        self.assertEqual(meta_doc.metadata_order, ("title", "summary"))
        self.assertEqual(meta_doc.metadata["summary"], "@@escaped")
        self.assertEqual(meta_doc.blocks, ())

        # Out-of-order / duplicate / inline / indented metadata rejected
        for bad_meta in (
            "@@!summary\nA\n@@!title\nB\n",
            "@@!title\nA\n@@!title\nB\n",
            "@@!title: Inline\n",
            "  @@!title\nIndented\n",
            "@@#1|_\nLine\n@@!title\nLate\n",
        ):
            with self.assertRaises(gp.GlossarySessionError):
                parse_canonical_sparse_csif_with_metadata(bad_meta, allow_metadata=True, allow_metadata_only=True)

    def test_raw_parent_traversal_rejected_before_cwd_join(self) -> None:
        with self.assertRaises(StoryBatchValidationError):
            normalize_cli_absolute_path("some_dir/../glossary.json", allow_relative=True)
        with self.assertRaises(StoryBatchValidationError):
            normalize_cli_absolute_path("../escape.unity3d", allow_relative=True)

    def test_multi_textasset_fail_closed_and_asset_name_selector(self) -> None:
        doc = _make_story_doc(with_metadata=False, with_dialogue=True)
        raw_story = doc.to_binary()
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            bundle = tmp / "mixed.unity3d"
            bundle.write_bytes(
                _encode_fake_bundle([
                    {"type": "TextAsset", "path_id": 10, "name": "notes", "script": b'{"not":"story"}'},
                    {"type": "TextAsset", "path_id": -839459561337789838, "name": "storydata_1", "script": raw_story},
                ])
            )
            with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                # Default fails closed listing both assets
                with self.assertRaises(StoryBatchValidationError) as ctx:
                    sb.extract_bundles(bundle)
                self.assertIn("notes", str(ctx.exception))
                self.assertIn("-839459561337789838", str(ctx.exception))

                # Explicit --asset-name succeeds and preserves signed 64-bit string path_id
                exts = sb.extract_bundles(bundle, asset_name="storydata_1")
                self.assertEqual(len(exts), 1)
                self.assertEqual(exts[0].asset_name, "storydata_1")
                self.assertEqual(exts[0].asset_path_id, "-839459561337789838")

            # Duplicate m_Name must fail closed even with --asset-name
            dup_bundle = tmp / "dup.unity3d"
            dup_bundle.write_bytes(
                _encode_fake_bundle([
                    {"type": "TextAsset", "path_id": 1, "name": "storydata_1", "script": raw_story},
                    {"type": "TextAsset", "path_id": 2, "name": "storydata_1", "script": raw_story},
                ])
            )
            with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                with self.assertRaises(StoryBatchValidationError):
                    sb.extract_bundles(dup_bundle, asset_name="storydata_1")

    def test_full_pipeline_snapshot_pin_soft_flags_overwrite_and_metadata_only(self) -> None:
        doc = _make_story_doc(with_metadata=True, with_dialogue=True)
        raw_story = doc.to_binary()
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            src_bundle = tmp / "src" / "story1.unity3d"
            src_bundle.parent.mkdir(parents=True)
            src_bundle.write_bytes(
                _encode_fake_bundle([
                    {"type": "GameObject", "path_id": 99, "name": "meta", "raw": b"\x01\x02\x03"},
                    {"type": "TextAsset", "path_id": -839459561337789838, "name": "storydata_1", "script": raw_story},
                ])
            )
            orig_src_sha = hashlib.sha256(src_bundle.read_bytes()).hexdigest()

            gloss_path = tmp / "glossary.json"
            gloss_path.write_text(json.dumps(_minimal_glossary_dict(), ensure_ascii=False), encoding="utf-8")
            orig_gloss_sha = hashlib.sha256(gloss_path.read_bytes()).hexdigest()

            pack_dir = tmp / "pack"
            with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                batch = sb.export_workpacks(
                    src_bundle,
                    glossary_path=gloss_path,
                    out_dir=pack_dir,
                    max_boxes=2,
                )
            self.assertEqual(len(batch.bundles), 1)
            entry = batch.bundles[0]
            self.assertEqual(entry.part_count, 2)
            self.assertEqual(entry.metadata_field_count, 3)
            self.assertEqual(batch.glossary_sha256, orig_gloss_sha)

            # Mutate live glossary; verify must still succeed via pinned snapshot
            gloss_path.write_text(
                json.dumps(_minimal_glossary_dict(updated_at="2099-01-01"), ensure_ascii=False),
                encoding="utf-8",
            )
            bdir = pack_dir / "bundles" / entry.bundle_id
            rdir = bdir / "responses"
            p1_in = (bdir / "part_001.input.csif.txt").read_text(encoding="utf-8")
            p2_in = (bdir / "part_002.input.csif.txt").read_text(encoding="utf-8")
            p1_resp = p1_in.replace("第1話 タイトル", "Ep 1 Title").replace("こんにちは、[[G_F_1902]]！", "Hi, [[G_F_1902]]!")
            (rdir / "part_001.response.txt").write_text(f"```\n{p1_resp}```\n", encoding="utf-8")
            (rdir / "part_002.response.txt").write_text(p2_in, encoding="utf-8")

            with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                ver = sb.verify_workpacks(pack_dir, source_path=src_bundle)
            self.assertTrue(ver.ok, ver.bundles[0].hard_errors)
            self.assertEqual(ver.exit_code, 0)

            out_bundle = tmp / "out" / "story1.unity3d"
            with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                reb = sb.rebuild_bundles(pack_dir, source_path=src_bundle, out_path=out_bundle)
            self.assertTrue(reb.ok, reb.bundles[0].errors)
            self.assertTrue(reb.bundles[0].reopen_verified)
            self.assertTrue(reb.bundles[0].xu003_clean)
            self.assertEqual(hashlib.sha256(src_bundle.read_bytes()).hexdigest(), orig_src_sha)

            # Default create-if-absent refuses existing output; --overwrite succeeds
            with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                reb_dup = sb.rebuild_bundles(pack_dir, source_path=src_bundle, out_path=out_bundle)
            self.assertEqual(reb_dup.exit_code, 2)
            with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                reb_ow = sb.rebuild_bundles(pack_dir, source_path=src_bundle, out_path=out_bundle, overwrite=True)
            self.assertEqual(reb_ow.exit_code, 0)

            # Metadata TOKEN_DROP must hard-reject (exit 2)
            (rdir / "part_001.response.txt").write_text(
                p1_resp.replace("[[G_F_1901]]", "Someone"), encoding="utf-8"
            )
            with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                ver_mdrop = sb.verify_workpacks(pack_dir, source_path=src_bundle)
            self.assertEqual(ver_mdrop.exit_code, 2)
            self.assertEqual(ver_mdrop.bundles[0].status, "hard_reject")

            # Dialogue TOKEN_DROP yields typed soft_flag & requires review_sha256 match
            (rdir / "part_001.response.txt").write_text(
                p1_resp.replace("[[G_F_1902]]", "Someone"), encoding="utf-8"
            )
            with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                ver_sf = sb.verify_workpacks(pack_dir, source_path=src_bundle)
            self.assertEqual(ver_sf.exit_code, 2)
            self.assertEqual(ver_sf.bundles[0].status, "soft_flag")
            review_sha = ver_sf.bundles[0].review_sha256
            self.assertTrue(any(f.code == "TOKEN_DROP" for f in ver_sf.bundles[0].soft_flags))

            out_sf = tmp / "out_sf" / "story1.unity3d"
            with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                reb_sf_bad = sb.rebuild_bundles(
                    pack_dir,
                    source_path=src_bundle,
                    out_path=out_sf,
                    accept_soft_flag_codes=("TOKEN_DROP",),
                    review_sha256="0" * 64,
                )
            self.assertEqual(reb_sf_bad.exit_code, 2)
            with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                reb_sf_ok = sb.rebuild_bundles(
                    pack_dir,
                    source_path=src_bundle,
                    out_path=out_sf,
                    accept_soft_flag_codes=("TOKEN_DROP",),
                    review_sha256=review_sha,
                )
            self.assertEqual(reb_sf_ok.exit_code, 0)
            self.assertTrue(len(reb_sf_ok.bundles[0].accepted_soft_flags) >= 1)

            # Metadata-only bundle round-trip (0 dialogue boxes, 3 Box 0 metadata fields)
            meta_only_doc = _make_story_doc(with_metadata=True, with_dialogue=False)
            meta_bundle = tmp / "meta_only.unity3d"
            meta_bundle.write_bytes(
                _encode_fake_bundle([
                    {"type": "TextAsset", "path_id": 7, "name": "meta_story", "script": meta_only_doc.to_binary()},
                ])
            )
            gloss_orig = tmp / "glossary_orig.json"
            gloss_orig.write_text(json.dumps(_minimal_glossary_dict(), ensure_ascii=False), encoding="utf-8")
            meta_pack = tmp / "meta_pack"
            with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                mb = sb.export_workpacks(meta_bundle, glossary_path=gloss_orig, out_dir=meta_pack)
            me = mb.bundles[0]
            self.assertEqual(me.dialogue_target_count, 0)
            self.assertEqual(me.metadata_field_count, 3)
            mp_dir = meta_pack / "bundles" / me.bundle_id
            mp_in = (mp_dir / "part_001.input.csif.txt").read_text(encoding="utf-8")
            (mp_dir / "responses" / "part_001.response.txt").write_text(
                mp_in.replace("第1話 タイトル", "Meta Only Title"), encoding="utf-8"
            )
            meta_out = tmp / "meta_out.unity3d"
            with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                mreb = sb.rebuild_bundles(meta_pack, source_path=meta_bundle, out_path=meta_out)
            self.assertEqual(mreb.exit_code, 0, mreb.bundles[0].errors)
            self.assertEqual(mreb.bundles[0].changed_dialogue_count, 0)
            self.assertEqual(mreb.bundles[0].changed_metadata_count, 2)

    def test_sparse_locked_boxes_and_cli_exit_codes(self) -> None:
        doc = _make_story_doc(with_metadata=False, with_dialogue=True)
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp = Path(tmp_str)
            src_dir = tmp / "bundles"
            src_dir.mkdir()
            b1 = src_dir / "a.unity3d"
            b2 = src_dir / "b.unity3d"
            raw = _encode_fake_bundle([
                {"type": "TextAsset", "path_id": 11, "name": "story_a", "script": doc.to_binary()},
            ])
            b1.write_bytes(raw)
            b2.write_bytes(raw)
            sha = hashlib.sha256(raw).hexdigest()

            gloss = tmp / "glossary.json"
            gloss.write_text(json.dumps(_minimal_glossary_dict(), ensure_ascii=False), encoding="utf-8")

            lock_path = tmp / "locks.json"
            lock_path.write_text(
                json.dumps({
                    "schema_version": 1,
                    "files": {
                        "a.unity3d": {
                            "source_bundle_sha256": sha,
                            "asset_name": "story_a",
                            "asset_path_id": "11",
                            "locked_addresses": [1],
                        }
                    },
                }),
                encoding="utf-8",
            )
            pack_dir = tmp / "pack"
            with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                # Sparse sidecar passes by default
                rc = cli_main([
                    "export", "--input", str(src_dir), "--glossary", str(gloss),
                    "--out", str(pack_dir), "--locked-boxes", str(lock_path), "--json",
                ])
                self.assertEqual(rc, 0)
                # --require-all-locked-rows rejects missing b.unity3d row (exit 2)
                rc_req = cli_main([
                    "export", "--input", str(src_dir), "--glossary", str(gloss),
                    "--out", str(tmp / "pack2"), "--locked-boxes", str(lock_path),
                    "--require-all-locked-rows", "--json",
                ])
                self.assertEqual(rc_req, 2)

            # Reject Box 0 / bool / extra file row
            for bad_payload in (
                {"schema_version": 1, "files": {"a.unity3d": {"source_bundle_sha256": sha, "asset_name": "story_a", "asset_path_id": "11", "locked_addresses": [0]}}},
                {"schema_version": 1, "files": {"a.unity3d": {"source_bundle_sha256": sha, "asset_name": "story_a", "asset_path_id": "11", "locked_addresses": [True]}}},
                {"schema_version": 1, "files": {"extra.unity3d": {"source_bundle_sha256": sha, "asset_name": "story_a", "asset_path_id": "11", "locked_addresses": [1]}}},
            ):
                lock_path.write_text(json.dumps(bad_payload), encoding="utf-8")
                with patch.object(bio, "get_unitypy", return_value=_FakeUnityPy):
                    with self.assertRaises(StoryBatchValidationError):
                        sb.export_workpacks(src_dir, glossary_path=gloss, out_dir=tmp / "bad_out", locked_boxes_path=lock_path)


if __name__ == "__main__":
    unittest.main()
