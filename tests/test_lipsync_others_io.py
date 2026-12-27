"""Headless unit tests for the LipSyncOthersData document model and MonoBehavior I/O.

Zero Tk. Zero committed machine paths: the optional live-CDN smoke test is gated on
``MISORA_CDN_ROOT`` and never hardcodes ``D:\\CDN\\...``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core import lipsync_others as lo
from core.monobehaviour_io import find_unique_monobehaviour, save_monobehaviour_typetree


def _make_tree(
    asset_name: str,
    rows: list,
    *,
    category: str | None = None,
    common_param: dict | None = None,
) -> dict:
    """Build a realistic ``Elements.LipSyncOthersData`` TypeTree dictionary.

    ``rows`` is a list of ``(voice_id, lines, is_enable, face)`` tuples.
    """
    record_list = []
    for idx, (voice_id, lines, is_enable, face) in enumerate(rows):
        record_list.append(
            {
                "record_id": idx,
                "voice_id": voice_id,
                "lines": lines,
                "time": idx * 2.0,
                "is_enable": is_enable,
                "face": face,
            }
        )
    name = asset_name
    if category is None:
        category = asset_name.split("_")[1] if asset_name.startswith("lipsync_") else "love"
    return {
        "m_Name": name,
        "CommonParam": common_param if common_param is not None else {"value": 0},
        "Params": [],
        "recordList": record_list,
    }


class TestRule22Imports(unittest.TestCase):
    """Rule 22: importing core must NOT load UnityPy or tkinter."""

    def test_import_core_lazy_load(self):
        cmd = [
            sys.executable,
            "-B",
            "-c",
            "import sys, core; "
            "assert 'UnityPy' not in sys.modules, 'UnityPy imported unexpectedly'; "
            "assert 'tkinter' not in sys.modules, 'tkinter imported unexpectedly'; "
            "print('RULE22_OK')",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        self.assertIn("RULE22_OK", res.stdout)


class TestParseIdentity(unittest.TestCase):
    def test_m_name_wins(self):
        self.assertEqual(lo.parse_lipsync_identity("lipsync_love_101", "x.unity3d"), ("love", "101"))

    def test_filename_fallback(self):
        self.assertEqual(
            lo.parse_lipsync_identity("", "lipsyncothers_lipsync_gacha_07.unity3d"),
            ("gacha", "07"),
        )

    def test_unknown_raises(self):
        with self.assertRaises(lo.UnsupportedLipSyncBundleError):
            lo.parse_lipsync_identity("not_a_lipsync", "whatever.bin")


class TestPlaceholderAndNewlines(unittest.TestCase):
    def test_is_placeholder_lines(self):
        self.assertTrue(lo.is_placeholder_lines("lines"))
        self.assertTrue(lo.is_placeholder_lines("Lines"))
        self.assertTrue(lo.is_placeholder_lines("lipsync"))
        self.assertTrue(lo.is_placeholder_lines("   "))
        self.assertTrue(lo.is_placeholder_lines(""))
        self.assertFalse(lo.is_placeholder_lines("こんにちは"))
        self.assertFalse(lo.is_placeholder_lines("lines here"))

    def test_contains_japanese(self):
        self.assertTrue(lo.contains_japanese("こんにちは"))
        self.assertTrue(lo.contains_japanese("ABCあ"))
        self.assertFalse(lo.contains_japanese("hello world"))
        self.assertFalse(lo.contains_japanese("12345"))

    def test_detect_newline_style(self):
        self.assertEqual(lo.detect_newline_style("a\\nb"), "literal_bs_n")
        self.assertEqual(lo.detect_newline_style("a\nb"), "lf")
        self.assertEqual(lo.detect_newline_style("a\r\nb"), "crlf")
        self.assertEqual(lo.detect_newline_style("a"), "none")
        self.assertEqual(lo.detect_newline_style("a\r\nb\nc"), "mixed")

    def test_display_roundtrip_literal(self):
        original = "a\\nb"
        raw = lo.display_to_lipsync_raw("a\nb", original_raw=original, newline_style="literal_bs_n")
        self.assertEqual(raw, "a\\nb")

    def test_display_roundtrip_lf(self):
        original = "a\nb"
        raw = lo.display_to_lipsync_raw("a\nb", original_raw=original, newline_style="lf")
        self.assertEqual(raw, "a\nb")

    def test_display_noop_returns_original_verbatim(self):
        # CRLF original, display CRLF normalized: normalization must be a no-op.
        original = "a\r\nb"
        raw = lo.display_to_lipsync_raw("a\r\nb", original_raw=original, newline_style="crlf")
        self.assertEqual(raw, original)

    def test_display_crlf_preserved(self):
        original = "a\r\nb"
        raw = lo.display_to_lipsync_raw("a\nb", original_raw=original, newline_style="crlf")
        self.assertEqual(raw, "a\r\nb")

    def test_lipsync_raw_to_display(self):
        self.assertEqual(lo.lipsync_raw_to_display("a\\nb\r\nc"), "a\nb\nc")


class TestDocumentModel(unittest.TestCase):
    def test_from_typetree_classification(self):
        tree = _make_tree(
            "lipsync_love_1",
            [
                ("v1", "こんにちは", True, []),
                ("v2", "lines", True, []),            # placeholder
                ("v3", "hello", True, []),            # non-JP
                ("v4", "またね", False, []),           # disabled
                ("v5", "うん", True, []),              # JP
            ],
        )
        doc = lo.LipSyncOthersDocument.from_typetree(
            tree, asset_name="lipsync_love_1", filename="lipsyncothers_lipsync_love_1.unity3d",
            path_id=42, serialized_file="assets/lipsync_love_1.asset", require_japanese=True,
        )
        self.assertEqual(doc.meta.category, "love")
        self.assertEqual(doc.meta.asset_id, "1")
        self.assertEqual(doc.meta.total_record_count, 5)
        self.assertEqual(doc.meta.translatable_count, 2)
        self.assertEqual(doc.meta.japanese_count, 3)  # includes the disabled JP row
        self.assertEqual(doc.meta.skipped_placeholder_count, 1)
        self.assertEqual(doc.meta.disabled_count, 1)
        self.assertEqual([r.record_index for r in doc.boxes], [0, 4])
        self.assertEqual([r.record_index for r in doc.all_records], [0, 1, 2, 3, 4])

        recs = {r.record_index: r for r in doc.all_records}
        self.assertEqual(recs[1].skip_reason, lo.SKIP_PLACEHOLDER)
        self.assertEqual(recs[2].skip_reason, lo.SKIP_NON_JAPANESE)
        self.assertEqual(recs[3].skip_reason, lo.SKIP_DISABLED)
        self.assertEqual(recs[0].skip_reason, lo.SKIP_NONE)
        self.assertFalse(recs[0].is_modified)

    def test_require_japanese_false_includes_non_japanese(self):
        tree = _make_tree(
            "lipsync_love_2",
            [("v1", "こんにちは", True, []), ("v2", "hello", True, [])],
        )
        doc = lo.LipSyncOthersDocument.from_typetree(
            tree, asset_name="lipsync_love_2", filename="x.unity3d", require_japanese=False
        )
        self.assertEqual(len(doc.boxes), 2)

    def test_dummy_category_rejected(self):
        tree = _make_tree("lipsync_dummy_01", [("v1", "こんにちは", True, [])])
        with self.assertRaises(lo.DummyLipSyncBundleError):
            lo.LipSyncOthersDocument.from_typetree(
                tree, asset_name="lipsync_dummy_01", filename="x.unity3d"
            )

    def test_dummy_category_allowed_inspect(self):
        tree = _make_tree("lipsync_dummy_01", [("v1", "こんにちは", True, [])])
        doc = lo.LipSyncOthersDocument.from_typetree(
            tree, asset_name="lipsync_dummy_01", filename="x.unity3d", enforce_category=False
        )
        self.assertTrue(doc.meta.is_translatable_category is False)
        self.assertEqual(len(doc.boxes), 0)

    def test_inject_box_rejects_placeholder(self):
        tree = _make_tree("lipsync_love_3", [("v1", "こんにちは", True, [])])
        doc = lo.LipSyncOthersDocument.from_typetree(
            tree, asset_name="lipsync_love_3", filename="x.unity3d"
        )
        with self.assertRaises(ValueError):
            doc.inject_box(0, None, "lines")
        with self.assertRaises(ValueError):
            doc.inject_box(0, None, "   ")

    def test_inject_box_persists_newline_style(self):
        tree = _make_tree(
            "lipsync_love_4",
            [("v1", "a\\nb", True, [])],  # literal \n row
        )
        doc = lo.LipSyncOthersDocument.from_typetree(
            tree, asset_name="lipsync_love_4", filename="x.unity3d"
        )
        self.assertEqual(doc.boxes[0].record.newline_style, "literal_bs_n")
        doc.inject_box(0, None, "x\ny")
        self.assertEqual(doc.boxes[0].record.lines, "x\\ny")

    def test_inject_box_out_of_range(self):
        tree = _make_tree("lipsync_love_5", [("v1", "こんにちは", True, [])])
        doc = lo.LipSyncOthersDocument.from_typetree(
            tree, asset_name="lipsync_love_5", filename="x.unity3d"
        )
        with self.assertRaises(IndexError):
            doc.inject_box(5, None, "x")

    def test_replace_box_from_snapshot(self):
        tree = _make_tree(
            "lipsync_love_6",
            [("v1", "a\r\nb", True, [{"Skin": "Skin1", "Time": 0.5}])],
        )
        doc = lo.LipSyncOthersDocument.from_typetree(
            tree, asset_name="lipsync_love_6", filename="x.unity3d"
        )
        snap = doc.boxes[0].snapshot()
        self.assertEqual(snap.kind, "lipsync")
        doc.replace_box(0, snap)
        self.assertEqual(doc.boxes[0].record.lines, "a\r\nb")  # untouched by replace
        doc.replace_box(0, {"seg_texts": ["x\r\ny"]})
        self.assertEqual(doc.boxes[0].record.lines, "x\r\ny")
        self.assertTrue(doc.boxes[0].record.is_modified)
        self.assertEqual(doc.boxes[0].record.faces[0].skin, "Skin1")

    def test_to_typetree_only_patches_edits(self):
        tree = _make_tree(
            "lipsync_love_7",
            [("v1", "こんにちは", True, []), ("v2", "lines", True, [])],
        )
        doc = lo.LipSyncOthersDocument.from_typetree(
            tree, asset_name="lipsync_love_7", filename="x.unity3d"
        )
        doc.inject_box(0, None, "changed text")
        patched = doc.to_typetree()
        self.assertEqual(patched["recordList"][0]["lines"], "changed text")
        self.assertEqual(patched["recordList"][1]["lines"], "lines")
        # untouched structural data preserved
        self.assertEqual(patched["m_Name"], "lipsync_love_7")
        self.assertEqual(patched["CommonParam"], tree["CommonParam"])

    def test_to_checkpoint_text_deterministic(self):
        tree = _make_tree("lipsync_love_8", [("v1", "a", True, [])])
        doc = lo.LipSyncOthersDocument.from_typetree(
            tree, asset_name="lipsync_love_8", filename="x.unity3d"
        )
        a = doc.to_checkpoint_text()
        doc.inject_box(0, None, "b")
        b = doc.to_checkpoint_text()
        self.assertNotEqual(a, b)
        self.assertEqual(doc.to_checkpoint_text(), b)  # deterministic after edit

    def test_render_raw_view_lines(self):
        tree = _make_tree("lipsync_love_9", [("v1", "こんにちは", True, [])])
        doc = lo.LipSyncOthersDocument.from_typetree(
            tree, asset_name="lipsync_love_9", filename="x.unity3d"
        )
        lines, active = doc.render_raw_view_lines(0)
        self.assertIsNotNone(active)
        self.assertIn("lipsync_love_9", "\n".join(lines))
        lines2, active2 = doc.render_raw_view_lines(None)
        self.assertIsNone(active2)

    def test_mark_saved_baseline(self):
        tree = _make_tree("lipsync_love_10", [("v1", "a", True, [])])
        doc = lo.LipSyncOthersDocument.from_typetree(
            tree, asset_name="lipsync_love_10", filename="x.unity3d"
        )
        doc.inject_box(0, None, "b")
        self.assertTrue(doc.is_modified)
        doc.mark_saved_baseline(doc.to_typetree())
        self.assertFalse(doc.is_modified)


class TestBundleIOIntegration(unittest.TestCase):
    """Integration checks against real bundles, gated on MISORA_CDN_ROOT."""

    def setUp(self):
        cdn_root = os.environ.get("MISORA_CDN_ROOT")
        if not cdn_root:
            self.skipTest("MISORA_CDN_ROOT not set")
        self.cdn_dir = Path(cdn_root)
        if not self.cdn_dir.is_dir():
            self.skipTest(f"MISORA_CDN_ROOT not a directory: {cdn_root}")

    def _sample_bundles(self, category: str) -> list:
        return sorted(self.cdn_dir.glob(f"lipsyncothers_lipsync_{category}_*.unity3d"))

    def test_inspect_translatable_bundles(self):
        bundles = self._sample_bundles("love") + self._sample_bundles("shiori")
        if not bundles:
            self.skipTest("No love/shiori bundles in CDN root")
        for b in bundles[:5]:
            insp = lo.inspect_lipsync_bundle(b, require_japanese=True)
            self.assertEqual(insp.status, lo.INSPECT_TRANSLATABLE, msg=str(b))
            self.assertIsNotNone(insp.meta)
            self.assertEqual(insp.meta.category, "love" if "love" in b.name else "shiori")
            self.assertGreater(insp.meta.translatable_count, 0)

    def test_roundtrip_noop_logical_identity(self):
        """No-op patch + save + reopen must preserve every row verbatim (text-level)."""
        bundles = self._sample_bundles("love") + self._sample_bundles("shiori")
        if not bundles:
            self.skipTest("No love/shiori bundles in CDN root")
        for b in bundles[:2]:
            doc, env, mb_obj, _name = lo.load_bundle_lipsync(b, require_japanese=True)
            try:
                patched = doc.to_typetree()
                self.assertEqual(patched, doc._raw_typetree, msg=f"no-op patch diverged for {b.name}")
                with tempfile.TemporaryDirectory() as tmpdir:
                    out = Path(tmpdir) / b.name
                    lo.save_bundle_lipsync(env, mb_obj, doc, out)
                    reopened_doc, _, _, _ = lo.load_bundle_lipsync(out, require_japanese=True)
                    self.assertEqual(len(reopened_doc.all_records), len(doc.all_records), msg=str(b))
                    for r_orig, r_reopen in zip(doc.all_records, reopened_doc.all_records):
                        self.assertEqual(r_orig.record_index, r_reopen.record_index)
                        self.assertEqual(r_orig.original_lines, r_reopen.original_lines, msg=f"row {r_orig.record_index} text changed: {b.name}")
                        self.assertEqual(r_orig.newline_style, r_reopen.newline_style)
            finally:
                from core.bundle_io import dispose_unity_env
                dispose_unity_env(env)

    def test_roundtrip_edit_preserves_structure(self):
        bundles = self._sample_bundles("gacha")
        if not bundles:
            self.skipTest("No gacha bundles in CDN root")
        for b in bundles[:1]:
            doc, env, mb_obj, _name = lo.load_bundle_lipsync(b, require_japanese=False)
            try:
                self.assertGreater(len(doc.boxes), 0, msg=f"no translatable rows in {b.name}")
                target = doc.boxes[0]
                orig = target.record.lines
                doc.inject_box(0, None, "edited\\ntext")
                patched = doc.to_typetree()
                # Only that row changed; structure elsewhere identical
                for rec in doc.all_records:
                    idx = rec.record_index
                    if idx == target.record_index:
                        continue
                    self.assertEqual(patched["recordList"][idx]["lines"], rec.original_lines)
                with tempfile.TemporaryDirectory() as tmpdir:
                    out = Path(tmpdir) / b.name
                    lo.save_bundle_lipsync(env, mb_obj, doc, out)
                    reopened_doc, _, _, _ = lo.load_bundle_lipsync(out, require_japanese=False)
                    self.assertEqual(
                        reopened_doc.meta.total_record_count, doc.meta.total_record_count
                    )
                    self.assertEqual(
                        reopened_doc.meta.translatable_count, doc.meta.translatable_count
                    )
                    # untouched row still original
                    for rec in doc.all_records:
                        if rec.record_index == target.record_index:
                            continue
                        self.assertEqual(
                            reopened_doc.all_records[rec.record_index].original_lines,
                            rec.original_lines,
                        )
            finally:
                from core.bundle_io import dispose_unity_env
                dispose_unity_env(env)


if __name__ == "__main__":
    unittest.main()
