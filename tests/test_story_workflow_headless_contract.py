"""Pure-stdlib headless contract suite for Option B Slice 1 (`core/story_workflow.py`)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from core.story_batch.models import (
    BATCH_MANIFEST_SCHEMA_VERSION,
    MULTISEGMENT_POLICY,
    WORKPACK_SCHEMA_VERSION,
    make_bundle_slug,
)
from core.story_workflow import _latest_manifest, main, scan

REPO_ROOT = Path(__file__).resolve().parent.parent
_ZERO_SHA = "0" * 64


def _write_workpack(work_dir: Path, story_id: str, part_count: int, present_parts: int) -> Path:
    pack = work_dir / story_id
    source = f"{story_id}.unity3d"
    slug = make_bundle_slug(source)
    folder = pack / "bundles" / slug
    (folder / "responses").mkdir(parents=True, exist_ok=True)
    parts = []
    for idx in range(1, part_count + 1):
        resp_rel = f"responses/part_{idx:03d}.response.txt"
        parts.append({
            "part_index": idx,
            "part_count": part_count,
            "generation_nonce": f"nonce-{idx}",
            "binding_sha256": _ZERO_SHA,
            "prompt_file": f"prompts/part_{idx:03d}.prompt.md",
            "input_file": f"inputs/part_{idx:03d}.input.txt",
            "default_response_file": resp_rel,
            "metadata_targets": [],
            "box_targets": [],
            "prompt_stats": {},
        })
        if idx <= present_parts:
            (folder / resp_rel).write_bytes(b"")
    batch_manifest = {
        "schema_version": BATCH_MANIFEST_SCHEMA_VERSION,
        "glossary_snapshot_file": "glossary_snapshot.json",
        "glossary_sha256": _ZERO_SHA,
        "multisegment_policy": MULTISEGMENT_POLICY,
        "include_metadata": True,
        "max_boxes": 25,
        "max_chars": 8000,
        "bundles": [{
            "bundle_id": slug,
            "relative_path": source,
            "source_bundle_sha256": _ZERO_SHA,
            "asset_name": story_id,
            "asset_path_id": "1",
            "manifest_file": f"bundles/{slug}/manifest.json",
            "part_count": part_count,
            "dialogue_target_count": 0,
            "metadata_field_count": 0,
        }],
    }
    story_manifest = {
        "schema_version": WORKPACK_SCHEMA_VERSION,
        "bundle_id": slug,
        "relative_path": source,
        "source_bundle_sha256": _ZERO_SHA,
        "asset_name": story_id,
        "asset_path_id": "1",
        "raw_script_sha256": _ZERO_SHA,
        "glossary_snapshot_file": "glossary_snapshot.json",
        "glossary_sha256": _ZERO_SHA,
        "multisegment_policy": MULTISEGMENT_POLICY,
        "include_metadata": True,
        "locked_addresses": [],
        "excluded_locked": 0,
        "excluded_continuation": 0,
        "multisegment_count": 0,
        "parts": parts,
    }
    (pack / "batch_manifest.json").write_text(json.dumps(batch_manifest), encoding="utf-8")
    (folder / "manifest.json").write_text(json.dumps(story_manifest), encoding="utf-8")
    return pack


class StoryWorkflowContract(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cdn = self.root / "cdn"
        self.repo = self.root / "repo"
        self.work = self.root / "work"
        self.resources = self.repo / "src/BepInEx/Translation/en/RedirectedResources"
        (self.cdn / "a/storydata/assetbundle").mkdir(parents=True)
        self.resources.mkdir(parents=True)
        self.work.mkdir()
        self.manifest = self.cdn / "manifests/1/storydata2_assetmanifest"
        self.manifest.parent.mkdir(parents=True)
        self.manifest.write_text(
            "a/storydata_0000001.unity3d,x\n"
            "a/storydata_0000002.unity3d,x\n"
            "a/storydata_0000003.unity3d,x\n",
            encoding="utf-8",
        )
        (self.repo / ".gitignore").write_text(
            "##CR ignore\n"
            "src/BepInEx/Translation/en/RedirectedResources/storydata_0000001.unity3d\n"
            "\n## other\n",
            encoding="utf-8",
        )
        (self.resources / "!!Index.md").write_text(
            "## Manual\n"
            "- storydata_0000002\n"
            "## Misora\n"
            "- storydata_0000003 (Misora)\n"
            "- storydata_0000004 (Misora)\n",
            encoding="utf-8",
        )
        # Global > Misora > Manual precedence fixture (0000001 listed in both Global and index? Add it.)
        for sid in ("0000001", "0000002", "0000003", "0000009"):
            (self.resources / f"storydata_{sid}.unity3d").touch()
        (self.resources / "storydata_movie_504000001.unity3d").touch()
        (self.cdn / "a/storydata/assetbundle/0000005.unity3d").touch()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_precedence_outside_manifest_leading_zeros_and_movies(self) -> None:
        # 0000001 is in Global AND also listed as (Misora) in !!Index.md -> Global wins.
        (self.resources / "!!Index.md").write_text(
            "## Manual\n"
            "- storydata_0000002\n"
            "## Misora\n"
            "- storydata_0000001 (Misora)\n"
            "- storydata_0000003 (Misora)\n"
            "- storydata_0000004 (Misora)\n",
            encoding="utf-8",
        )
        # 0000009 is installed outside manifest and not indexed -> Installed [Manual].
        # 0000004 is indexed outside manifest and not installed -> Translated / Not installed [Misora].
        rows = {r.story_id: r for r in scan(self.cdn, self.repo, manifest=self.manifest).rows}
        self.assertEqual((rows["0000001"].status, rows["0000001"].origin), ("Installed", "Global"))
        self.assertEqual((rows["0000002"].status, rows["0000002"].origin), ("Installed", "Manual"))
        self.assertEqual((rows["0000003"].status, rows["0000003"].origin), ("Installed", "Misora"))
        self.assertEqual((rows["0000004"].status, rows["0000004"].origin), ("Translated / Not installed", "Misora"))
        self.assertEqual((rows["0000009"].status, rows["0000009"].origin, rows["0000009"].source_available),
                         ("Installed", "Manual", False))
        self.assertEqual((rows["0000005"].status, rows["0000005"].source_available), ("Untranslated", True))
        self.assertNotIn("5040000", rows)
        self.assertNotIn("504000001", rows)

    def test_newest_numeric_manifest(self) -> None:
        for name in ("9", "10", "non_numeric"):
            d = self.cdn / "manifests" / name
            d.mkdir()
            (d / "storydata2_assetmanifest").write_text("a/storydata_0000010.unity3d,x\n", encoding="utf-8")
        self.assertEqual(_latest_manifest(self.cdn).parent.name, "10")

    def test_workpack_queued_ready_broken_and_no_override(self) -> None:
        for sid in ("0000006", "0000007", "0000008"):
            (self.cdn / f"a/storydata/assetbundle/{sid}.unity3d").touch()
        _write_workpack(self.work, "0000006", part_count=2, present_parts=1)  # Queued 1/2
        _write_workpack(self.work, "0000007", part_count=2, present_parts=2)  # Ready to verify 2/2
        bad = self.work / "0000008"
        bad.mkdir()
        (bad / "batch_manifest.json").write_text("{broken", encoding="utf-8")
        # Malformed packs on already-installed (0000001) and already-indexed (0000004) must not override.
        for sid in ("0000001", "0000004"):
            p = self.work / sid
            p.mkdir()
            (p / "batch_manifest.json").write_text("{broken", encoding="utf-8")

        rows = {
            r.story_id: r
            for r in scan(self.cdn, self.repo, manifest=self.manifest, work_dir=self.work).rows
        }
        self.assertEqual((rows["0000006"].status, rows["0000006"].detail), ("Queued", "1/2"))
        self.assertEqual((rows["0000007"].status, rows["0000007"].detail), ("Ready to verify", "2/2"))
        self.assertEqual(rows["0000008"].status, "Broken workpack")
        self.assertEqual((rows["0000001"].status, rows["0000001"].origin), ("Installed", "Global"))
        self.assertEqual((rows["0000004"].status, rows["0000004"].origin), ("Translated / Not installed", "Misora"))
        # Broken workpack makes CLI exit 1.
        rc = main([
            "scan",
            "--cdn-root", str(self.cdn),
            "--translation-root", str(self.repo),
            "--manifest", str(self.manifest),
            "--work-dir", str(self.work),
            "--summary",
        ])
        self.assertEqual(rc, 1)

    def test_cli_exit_codes_and_flag_precedence(self) -> None:
        with patch.dict(os.environ, {
            "MISORA_CDN_ROOT": str(self.root / "bad"),
            "MISORA_TRANSLATION_ROOT": str(self.root / "bad"),
        }):
            self.assertEqual(
                main([
                    "scan",
                    "--cdn-root", str(self.cdn),
                    "--translation-root", str(self.repo),
                    "--manifest", str(self.manifest),
                    "--summary",
                ]),
                0,
            )
            self.assertEqual(main(["scan"]), 1)
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(SystemExit) as ctx:
                main(["scan"])
            self.assertEqual(ctx.exception.code, 2)

    def test_fresh_process_does_not_import_ui_or_unitypy(self) -> None:
        code = (
            "import sys, core.story_workflow; "
            "assert not any(x in sys.modules for x in ('tkinter','_tkinter','UnityPy','misora','ui'))"
        )
        subprocess.run(
            [sys.executable, "-B", "-W", "error::SyntaxWarning", "-c", code],
            check=True,
            cwd=REPO_ROOT,
        )

    def test_committed_source_has_no_personal_paths(self) -> None:
        forbidden = (
            "d:\\" + "cdn",
            "c:\\[" + "gacha]",
            "priconnere" + "-tl",
            "imaterialc/" + "mimi",
        )
        for name in ("core/story_workflow.py", "story.bat"):
            text = (REPO_ROOT / name).read_text(encoding="utf-8").casefold()
            for token in forbidden:
                self.assertNotIn(token, text, f"{name} contains forbidden path token {token!r}")


if __name__ == "__main__":
    unittest.main()
