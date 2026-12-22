"""Headless unit tests for SUB-01 SubtitleDocument model and interchange codecs.

Zero Tk. Zero UnityPy dependency for model/codec tests. Zero hardcoded machine paths.
"""
from __future__ import annotations

import json
import struct
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core import subtitle_codec as sc
from core import subtitle_doc as sd


def _make_subtitle_tree(
    rows: list[tuple[float, float, str]],
    *,
    m_name: str = "movie_900672401",
    extra_top: dict | None = None,
    extra_row: dict | None = None,
) -> dict:
    tree: dict = {
        "m_GameObject": {"m_FileID": 0, "m_PathID": 0},
        "m_Enabled": 1,
        "m_Script": {"m_FileID": 1, "m_PathID": 12345},
        "m_Name": m_name,
        "recordList": [],
    }
    if extra_top:
        tree.update(extra_top)
    for st, en, txt in rows:
        item = {"startTime": st, "endTime": en, "text": txt}
        if extra_row:
            item.update(extra_row)
        tree["recordList"].append(item)
    return tree


class TestRule22Imports(unittest.TestCase):
    """Rule 22: importing core must NOT load UnityPy or tkinter."""

    def test_import_core_is_lazy(self) -> None:
        cmd = [
            sys.executable,
            "-B",
            "-W",
            "error::SyntaxWarning",
            "-c",
            "import sys, core; "
            "assert 'UnityPy' not in sys.modules, 'UnityPy imported unexpectedly'; "
            "assert 'tkinter' not in sys.modules, 'tkinter imported unexpectedly'; "
            "print('RULE22_OK')",
        ]
        res = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, check=True)
        self.assertIn("RULE22_OK", res.stdout)


class TestFloat32AndHelpers(unittest.TestCase):
    def test_canonical_f32_and_f32_bytes(self) -> None:
        val = sd.canonical_f32(12.05)
        expected = struct.unpack("<f", struct.pack("<f", 12.05))[0]
        self.assertEqual(val, expected)
        self.assertEqual(sd.f32_bytes(val), struct.pack("<f", expected))

    def test_canonical_f32_rejects_invalid(self) -> None:
        for bad in (True, False, float("nan"), float("inf"), float("-inf"), "nope", None, 1e300):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    sd.canonical_f32(bad)

    def test_parse_movie_id(self) -> None:
        self.assertEqual(sd.parse_movie_id("movie_900672401", "other.unity3d"), "900672401")
        self.assertEqual(sd.parse_movie_id("", "storydata_movie_180100301.unity3d"), "180100301")
        self.assertEqual(sd.parse_movie_id("custom", "renamed.unity3d"), "")

    def test_contains_japanese(self) -> None:
        self.assertTrue(sd.contains_japanese("こんにちは"))
        self.assertTrue(sd.contains_japanese("Let's Go! いくよ"))
        self.assertFalse(sd.contains_japanese("……！？"))
        self.assertFalse(sd.contains_japanese("Let's Go!"))


class TestSubtitleDocumentModel(unittest.TestCase):
    def test_from_typetree_preserves_whitespace_and_anomalies(self) -> None:
        tree = _make_subtitle_tree([
            (10.0, 6.9, " うわっ！？\u3000"),     # negative duration + leading/trailing ws
            (6.9, 6.9, "……"),                      # zero duration + out-of-order + non-JP
            (6.5, 8.0, "同じセリフ"),               # overlap + repeat
            (8.0, 10.0, "同じセリフ"),              # consecutive repeat
        ])
        doc = sd.SubtitleDocument.from_typetree(
            tree,
            asset_name="movie_900672401",
            filename="storydata_movie_900672401.unity3d",
            path_id=99,
            serialized_file="CAB-abc",
        )
        self.assertEqual(doc.meta.movie_id, "900672401")
        self.assertEqual(doc.meta.path_id, 99)
        self.assertEqual(doc.doc_kind, "movie_subtitle")
        self.assertTrue(doc.supports_timing_edit)
        self.assertFalse(doc.supports_xuat_sync)
        # Never auto-strip whitespace
        self.assertEqual(doc.rows[0].text, " うわっ！？\u3000")

        diags = doc.analyze_row_diagnostics()
        self.assertIn(sd.FLAG_NEGATIVE_DURATION, diags[0].flags)
        self.assertIn(sd.FLAG_ZERO_DURATION, diags[1].flags)
        self.assertIn(sd.FLAG_OUT_OF_ORDER, diags[1].flags)
        self.assertIn(sd.FLAG_NON_JP, diags[1].flags)
        self.assertIn(sd.FLAG_OVERLAP_PREV, diags[2].flags)
        self.assertIn(sd.FLAG_REPEAT_CONSECUTIVE, diags[2].flags)
        self.assertIn(sd.FLAG_REPEAT_CONSECUTIVE, diags[3].flags)
        self.assertEqual(diags[2].repeat_siblings, (2, 3))

    def test_from_typetree_validation_failures(self) -> None:
        with self.assertRaises(ValueError):
            sd.SubtitleDocument.from_typetree("not-a-dict")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            sd.SubtitleDocument.from_typetree({"recordList": "bad"})
        with self.assertRaises(ValueError):
            sd.SubtitleDocument.from_typetree({"recordList": [{"startTime": 0.0, "text": "x"}]})
        with self.assertRaises(ValueError):
            sd.SubtitleDocument.from_typetree(
                {"recordList": [{"startTime": 0.0, "endTime": 1.0, "text": 123}]}
            )
        with self.assertRaises(ValueError):
            sd.SubtitleDocument.from_typetree(
                {"recordList": [{"startTime": float("nan"), "endTime": 1.0, "text": "x"}]}
            )
        with self.assertRaises(ValueError):
            sd.SubtitleDocument.from_typetree(
                {"recordList": [{"startTime": 0.0, "endTime": 1.0, "text": "x" * (sd.MAX_SUBTITLE_TEXT_LENGTH + 1)}]}
            )

    def test_text_edit_preserves_float32_bits_and_extra_fields(self) -> None:
        tree = _make_subtitle_tree(
            [(12.05, 14.3, "元の字幕")],
            extra_top={"customHeader": 7},
            extra_row={"styleId": 3},
        )
        doc = sd.SubtitleDocument.from_typetree(tree, asset_name="movie_900672401")
        st_before = sd.f32_bytes(doc.rows[0].start_time)
        en_before = sd.f32_bytes(doc.rows[0].end_time)
        doc.set_row_text(0, "Translated line")
        out = doc.to_typetree()
        self.assertEqual(out["customHeader"], 7)
        self.assertEqual(out["recordList"][0]["styleId"], 3)
        self.assertEqual(out["recordList"][0]["text"], "Translated line")
        self.assertEqual(sd.f32_bytes(out["recordList"][0]["startTime"]), st_before)
        self.assertEqual(sd.f32_bytes(out["recordList"][0]["endTime"]), en_before)

    def test_structural_and_timing_mutations(self) -> None:
        doc = sd.SubtitleDocument.from_typetree(
            _make_subtitle_tree([(5.0, 7.0, "B"), (1.0, 3.0, "A")]),
            asset_name="movie_900672401",
        )
        with self.assertRaises(ValueError):
            doc.set_row_timing(0, -1.0, 2.0)
        doc.sort_by_start_time()
        self.assertEqual([r.text for r in doc.rows], ["A", "B"])

        doc.insert_row(1, 3.5, 4.5, "Mid")
        self.assertEqual([r.text for r in doc.rows], ["A", "Mid", "B"])

        with self.assertRaises(ValueError):
            doc.shift_timings(-2.0)
        doc.shift_timings(-2.0, clamp_zero=True)
        self.assertEqual(doc.rows[0].start_time, 0.0)
        self.assertEqual(doc.rows[0].end_time, 1.0)

        removed = doc.delete_row(1)
        self.assertEqual(removed.text, "Mid")
        self.assertEqual(len(doc.rows), 2)

    def test_snapshot_repeat_siblings_and_checkpoint_digest(self) -> None:
        doc = sd.SubtitleDocument.from_typetree(
            _make_subtitle_tree([
                (0.0, 1.0, "同じ"),
                (2.0, 3.0, "別"),
                (4.0, 5.0, "同じ"),
            ]),
            asset_name="movie_900672401",
        )
        snap = sd.capture_subtitle_snapshot(doc)
        d0 = doc.canonical_checkpoint_digest()
        doc.set_row_text(0, "Same")
        d1 = doc.canonical_checkpoint_digest()
        self.assertNotEqual(d0, d1)
        # Snapshot still tracks original source text for repeat sibling lookup
        self.assertEqual(doc.repeat_sibling_indices(0, snapshot=snap), [0, 2])
        # Non-consecutive repeat flag
        diags = doc.analyze_row_diagnostics(snapshot=snap)
        self.assertIn(sd.FLAG_REPEAT_NONCONSECUTIVE, diags[0].flags)
        self.assertIn(sd.FLAG_REPEAT_NONCONSECUTIVE, diags[2].flags)

    def test_translation_slots_bridge(self) -> None:
        doc = sd.SubtitleDocument.from_typetree(
            _make_subtitle_tree([
                (0.0, 1.0, "同じ"),
                (1.0, 2.0, "！？"),
                (2.0, 3.0, "同じ"),
            ]),
            asset_name="movie_900672401",
        )
        slots = doc.to_translation_slots()
        self.assertEqual(slots[0]["repeat_of"], None)
        self.assertTrue(slots[1]["is_non_jp"])
        self.assertEqual(slots[2]["repeat_of"], 0)

        with self.assertRaises(ValueError):
            doc.apply_translation_slots({0: "Same"}, require_complete=True)
        with self.assertRaises(IndexError):
            doc.apply_translation_slots({99: "Bad"})
        # Verify failed validation did not mutate row 0
        self.assertEqual(doc.rows[0].text, "同じ")

        modified = doc.apply_translation_slots(
            {0: "Same", 1: "LockedSkip", 2: "Same"},
            locked_indices={1},
            require_complete=True,
        )
        self.assertEqual(modified, [0, 2])
        self.assertEqual(doc.rows[1].text, "！？")


class TestSubtitleCodecs(unittest.TestCase):
    def test_timecode_format_and_parse(self) -> None:
        self.assertEqual(sc.format_timecode(12.05, "mmss_cc"), "00:12.05")
        self.assertEqual(sc.format_timecode(12.05, "mmss_ms"), "00:12.050")
        self.assertEqual(sc.format_timecode(3661.25, "srt"), "01:01:01,250")
        self.assertEqual(sc.format_timecode(2.5, "seconds"), "2.500s")
        self.assertEqual(sc.format_timecode(-1.5, "srt"), "00:00:00,000")

        self.assertAlmostEqual(sc.parse_timecode("01:01:01,250"), 3661.25, places=3)
        self.assertAlmostEqual(sc.parse_timecode("02:05.500"), 125.5, places=3)
        self.assertAlmostEqual(sc.parse_timecode("12.25s"), 12.25, places=3)
        for bad in ("", "abc", "-1.0", "00:99:00,000"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    sc.parse_timecode(bad)

    def test_srt_export_and_parse_with_negative_duration_warning(self) -> None:
        doc = sd.SubtitleDocument.from_typetree(
            _make_subtitle_tree([
                (5.0, 2.0, "Negative dur"),
                (6.0, 8.5, "Hello\nWorld"),
            ]),
            asset_name="movie_900672401",
        )
        srt_text, warnings = sc.export_srt(doc)
        self.assertEqual(len(warnings), 1)
        # Document itself is never mutated
        self.assertEqual(doc.rows[0].end_time, 2.0)

        parsed = sc.parse_srt("\ufeff" + srt_text.replace("\n", "\r\n"))
        self.assertEqual(len(parsed), 2)
        self.assertAlmostEqual(parsed[0][0], 5.0, places=3)
        self.assertAlmostEqual(parsed[0][1], 5.0, places=3)
        self.assertEqual(parsed[1][2], "Hello\nWorld")

    def test_kyouka_json_roundtrip_and_errors(self) -> None:
        doc = sd.SubtitleDocument.from_typetree(
            _make_subtitle_tree([(1.0, 3.0, "テスト")]),
            asset_name="movie_900672401",
            filename="storydata_movie_900672401.unity3d",
        )
        payload = sc.export_subtitle_json(doc)
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["source_type"], "Elements.SubtitleData")
        self.assertEqual(payload["record_count"], 1)

        parsed = sc.parse_subtitle_json(json.dumps(payload, ensure_ascii=False))
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0][2], "テスト")

        with self.assertRaises(ValueError):
            sc.parse_subtitle_json({"schema_version": 2, "records": []})
        with self.assertRaises(ValueError):
            sc.parse_subtitle_json({"schema_version": 1, "source_type": "Other", "records": []})

    def test_prompt_script_serialize_and_strict_parse(self) -> None:
        doc = sd.SubtitleDocument.from_typetree(
            _make_subtitle_tree([
                (1.2, 3.5, "一行目"),
                (4.0, 6.0, "二行目"),
            ]),
            asset_name="movie_900672401",
        )
        script = sc.serialize_subtitle_prompt_script(doc)
        fenced = f"```text\n{script}\n```"
        parsed = sc.parse_subtitle_prompt_script(fenced, expected_count=2)
        self.assertEqual(parsed, {0: "一行目", 1: "二行目"})

        with self.assertRaises(ValueError):
            sc.parse_subtitle_prompt_script("#1\nA\n\n#1\nB", expected_count=2)
        with self.assertRaises(ValueError):
            sc.parse_subtitle_prompt_script("#3\nOut of range", expected_count=2)
        with self.assertRaises(ValueError):
            sc.parse_subtitle_prompt_script("Preamble\n#1\nA", expected_count=2)


if __name__ == "__main__":
    unittest.main()
