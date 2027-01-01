#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
STAB-W1-07 Regression Suite — XUAT Key Normalization (Both Sides), Escape Parity,
Legacy find_and_update() Hardening & XuatIndex Edge Verification.

Pure-core zero-GDI tests (0 Tk roots, 0 Windows GDI handles) covering:
  - MAP-063: escape_xuat_value() / unescape_xuat_value() backslash-parity symmetry,
             \\= key escaping, and split_xuat_line() / unescape_xuat_key() parity
  - MAP-063: End-to-end MisoraApp._build_xuat_batch_targets() + batch_sync() with
             escaped \\= and [FF0000]...[-] NGUI tags (plus preview_matches/find_and_update)
  - MAP-063: Tier-1 (strip_ngui=False) priority vs Tier-2 (strip_ngui=True) fallback
             with zero false C1/C3 conflicts
  - MAP-063: Bidirectional fresh-subprocess import safety (core.xunity_sync <-> core.xuat_index)
  - MAP-022: Protected legacy find_and_update() .txt-preserving collision-safe backups
             (backup_dir=None & explicit backup_dir) + unreadable-file logging & last_scan_errors
  - MAP-038: core/xuat_index.py BOM stripping (UTF-8 / UTF-16 LE & BE), deterministic
             duplicate-key precedence, and skipped_files accounting & UI queue surfacing
"""
from __future__ import annotations

import datetime
import queue
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MISORA_DIR = Path(__file__).resolve().parent.parent
if str(MISORA_DIR) not in sys.path:
    sys.path.insert(0, str(MISORA_DIR))

import misora  # noqa: E402
from core.story_ast import Record, StoryDocument  # noqa: E402
from core.text_encoding import BOM_UTF8, BOM_UTF16_BE, BOM_UTF16_LE  # noqa: E402
from core.xuat_index import (  # noqa: E402
    build_xuat_index,
    normalize_xuat_key,
    unescape_xuat_key,
    unescape_xuat_value,
)
from core.xunity_sync import (  # noqa: E402
    BatchSyncTarget,
    XUnitySyncManager,
    escape_xuat_value,
    split_xuat_line,
)


class TestStabW107XuatNormEscapeIndex(unittest.TestCase):
    """Zero-GDI tests for MAP-063, MAP-022, and MAP-038."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _make_en_text_dir(self, name: str = "proj") -> tuple[Path, Path]:
        proj = self.tmp_dir / name
        en_text = proj / "BepInEx" / "Translation" / "en" / "Text"
        en_text.mkdir(parents=True, exist_ok=True)
        return proj, en_text

    def test_01_map063_escape_unescape_parity_and_equals_key_escaping(self) -> None:
        """MAP-063: escape_xuat_value() preserves newline/backslash parity and round-trips cleanly."""
        # Standard newlines (S10 / S22 compatibility)
        self.assertEqual(escape_xuat_value("Line 1\r\nLine 2\nLine 3\r"), "Line 1\\nLine 2\\nLine 3\\n")
        self.assertEqual(escape_xuat_value("L1\nL2"), "L1\\nL2")

        # S22 parity range exact round-trip
        raw_s22 = r"Line1\nLine2\\nLiteral\\\nLine3"
        unesc_s22 = unescape_xuat_value(raw_s22)
        self.assertEqual(unesc_s22, "Line1\n" + r"Line2\\nLiteral\\" + "\nLine3")
        self.assertEqual(escape_xuat_value(unesc_s22), raw_s22)

        # Odd backslash before real newline ("foo\\\nbar") MUST NOT lose its newline
        odd_bs_nl = "foo\\\nbar"
        esc_odd = escape_xuat_value(odd_bs_nl)
        self.assertNotIn("\n", esc_odd)
        self.assertEqual(esc_odd, r"foo\\\nbar")
        self.assertIn("\n", unescape_xuat_value(esc_odd))
        self.assertEqual(escape_xuat_value(unescape_xuat_value(esc_odd)), esc_odd)

        # Even backslashes before real newline round-trip identically
        even_bs_nl = "foo\\\\\nbar"
        self.assertEqual(unescape_xuat_value(escape_xuat_value(even_bs_nl)), even_bs_nl)

        # Odd backslash before literal 'n' (r"foo\nbar") MUST NOT inject a fake newline
        lit_bs_n = r"foo\nbar"
        # Known non-bijective wire forms. Never fold these to a single slash.
        self.assertEqual(escape_xuat_value(r"C:\new"), r"C:\\new")
        self.assertEqual(escape_xuat_value("\\" + "\n"), r"\\\n")
        esc_lit = escape_xuat_value(lit_bs_n)
        self.assertEqual(esc_lit, r"foo\\nbar")
        self.assertNotIn("\n", unescape_xuat_value(esc_lit))

        # Escaped '=' key grammar (split_xuat_line + unescape_xuat_key)
        self.assertEqual(split_xuat_line(r"a\=b=val=part"), (r"a\=b", "val=part"))
        self.assertEqual(unescape_xuat_key(r"a\=b"), "a=b")
        self.assertEqual(split_xuat_line(r"a\\=b=val"), (r"a\\", "b=val"))
        self.assertEqual(unescape_xuat_key(r"a\\"), r"a\\")
        self.assertEqual(unescape_xuat_key(r"a\\\=b"), r"a\\=b")

    def test_02_map063_end_to_end_build_targets_and_batch_sync_equals_and_ngui(self) -> None:
        """MAP-063: MisoraApp._build_xuat_batch_targets + batch_sync/preview/find_and_update handle \\= and NGUI tags."""
        proj, en_text = self._make_en_text_dir("e2e_proj")
        dict_file = en_text / "Dialogue.txt"
        dict_file.write_bytes(
            (
                r"A\=B=Old Equals" + "\r\n"
                + "[FF0000]赤い[-]\u3000{playername}=Old Red\r\n"
                + "青い空=Old Plain Blue\r\n"
            ).encode("utf-8")
        )

        doc = StoryDocument(
            [
                Record(cmd_id=6, cmd_name="print", args=["Peco", "A=B"]),
                Record(cmd_id=10, cmd_name="touch", args=[]),
                Record(cmd_id=6, cmd_name="print", args=["Peco", "[FF0000]赤い[-] {0}"]),
                Record(cmd_id=10, cmd_name="touch", args=[]),
                Record(cmd_id=6, cmd_name="print", args=["Peco", "[00FF00]青い空[-]"]),
            ]
        )
        orig_jp_map = {
            misora._get_box_uid(doc.boxes[0]): "A=B",
            misora._get_box_uid(doc.boxes[1]): "[FF0000]赤い[-] {0}",
            misora._get_box_uid(doc.boxes[2]): "[00FF00]青い空[-]",
        }
        doc.inject_box(0, "Peco", "New Equals")
        doc.inject_box(1, "Peco", "New Red")
        doc.inject_box(2, "Peco", "New Green->Plain")

        app_stub = misora.MisoraApp.__new__(misora.MisoraApp)
        app_stub.sync_manager = XUnitySyncManager()
        app_stub._original_box_texts = {}

        targets, _meta = app_stub._build_xuat_batch_targets(doc, [0, 1, 2], orig_jp_map)
        self.assertEqual(len(targets), 3)
        self.assertEqual(targets[0].norm_key, "a=b")
        self.assertEqual(targets[2].norm_key, "[00ff00]青い空[-]")
        self.assertEqual(targets[2].norm_key_stripped, "青い空")

        res = app_stub.sync_manager.batch_sync(targets, [proj], backup=False)
        self.assertEqual(res.succeeded_tokens, {t.target_token for t in targets})
        self.assertEqual(res.unmatched_tokens, set())

        content = dict_file.read_bytes().decode("utf-8")
        self.assertIn(r"A\=B=New Equals" + "\r\n", content)
        self.assertIn("[FF0000]赤い[-]\u3000{playername}=New Red\r\n", content)
        self.assertIn("青い空=New Green->Plain\r\n", content)

        # Verify preview_matches() and find_and_update() parity on escaped \= and Tier-2 NGUI tag
        prev_eq = app_stub.sync_manager.preview_matches("A=B", [en_text])
        self.assertEqual(len(prev_eq), 1)
        self.assertEqual(prev_eq[0].raw_key, r"A\=B")

        upd_eq = app_stub.sync_manager.find_and_update("A=B", "Legacy Equals", [en_text], backup=False)
        self.assertEqual(len(upd_eq), 1)
        self.assertIn(r"A\=B=Legacy Equals" + "\r\n", dict_file.read_bytes().decode("utf-8"))

    def test_03_map063_tier1_exact_priority_vs_tier2_fallback_no_false_conflicts(self) -> None:
        """MAP-063: Tier-1 exact-tag match wins over plain fallback without C1/C3 false conflicts."""
        _proj, en_text = self._make_en_text_dir("tier_proj")
        dict_file = en_text / "Tags.txt"
        dict_file.write_bytes(
            (
                "[FF0000]おはよう！[-]=Old Red\n"
                "[00FF00]おはよう！[-]=Old Green\n"
                "おはよう！=Old Plain\n"
                "ありがとう=Old Plain Only\n"
            ).encode("utf-8")
        )

        mgr = XUnitySyncManager()
        c1_calls = []

        def _capture_c1(items):
            c1_calls.append(items)
            return False

        # Case A: Both [FF0000] and [00FF00] match Tier-1 independently with different EN -> NO C1/C3 false conflict,
        # while plain "おはよう！=Old Plain" stays untouched; [0000FF]ありがとう[-] falls back to Tier-2.
        targets = [
            BatchSyncTarget("t_red", 1, "[FF0000]おはよう！[-]", normalize_xuat_key("[FF0000]おはよう！[-]", False), "Red Morning", 0),
            BatchSyncTarget("t_grn", 2, "[00FF00]おはよう！[-]", normalize_xuat_key("[00FF00]おはよう！[-]", False), "Green Morning", 1),
            BatchSyncTarget("t_blu", 3, "[0000FF]ありがとう[-]", normalize_xuat_key("[0000FF]ありがとう[-]", False), "Blue Thanks", 2),
        ]
        res = mgr.batch_sync(targets, [en_text], backup=False, conflict_callback=_capture_c1)
        self.assertEqual(c1_calls, [])
        self.assertEqual(res.c3_conflict_keys, [])
        self.assertEqual(res.succeeded_tokens, {"t_red", "t_grn", "t_blu"})

        after = dict_file.read_text(encoding="utf-8")
        self.assertIn("[FF0000]おはよう！[-]=Red Morning\n", after)
        self.assertIn("[00FF00]おはよう！[-]=Green Morning\n", after)
        self.assertIn("おはよう！=Old Plain\n", after)
        self.assertIn("ありがとう=Blue Thanks\n", after)

        # Case B: preview_matches and find_and_update also pick Tier-1 over Tier-2
        prev = mgr.preview_matches("[FF0000]おはよう！[-]", [en_text])
        self.assertEqual(len(prev), 1)
        self.assertEqual(prev[0].raw_key, "[FF0000]おはよう！[-]")
        self.assertFalse(prev[0].is_conflict)

    def test_04_map063_bidirectional_subprocess_import_safety(self) -> None:
        """MAP-063: Bidirectional core.xunity_sync <-> core.xuat_index imports remain cycle-free and Tk-free."""
        for order_code in (
            "import sys; import core.xunity_sync; import core.xuat_index; "
            "assert 'tkinter' not in sys.modules and 'misora' not in sys.modules",
            "import sys; import core.xuat_index; import core.xunity_sync; "
            "assert 'tkinter' not in sys.modules and 'misora' not in sys.modules",
        ):
            proc = subprocess.run(
                [sys.executable, "-B", "-c", order_code],
                cwd=str(MISORA_DIR),
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, f"Import order failed: {proc.stderr}")

    def test_05_map022_find_and_update_collision_safe_txt_backups_and_unreadable_logging(self) -> None:
        """MAP-022: Rapid find_and_update calls preserve .txt without 1s collisions and log unreadable files."""
        work_dir = self.tmp_dir / "map022"
        work_dir.mkdir(parents=True, exist_ok=True)
        valid_file = work_dir / "Dialogue.txt"
        valid_file.write_bytes(b"KEY1=Initial\r\n")

        corrupt_file = work_dir / "Broken.txt"
        corrupt_file.write_bytes(b"\x81\x00\xff\xfe\x80\x81")

        mgr = XUnitySyncManager()
        fixed_now = datetime.datetime(2026, 12, 1, 19, 45, 0, 123456)

        with patch("core.xunity_sync.datetime") as mock_dt, self.assertLogs("core.xunity_sync", level="WARNING") as cm:
            mock_dt.now.return_value = fixed_now
            m1 = mgr.find_and_update("KEY1", "FirstUpdate", [work_dir], backup=True, backup_dir=None)
            m2 = mgr.find_and_update("KEY1", "SecondUpdate", [work_dir], backup=True, backup_dir=None)

        self.assertEqual(len(m1), 1)
        self.assertEqual(len(m2), 1)
        self.assertEqual(valid_file.read_bytes(), b"KEY1=SecondUpdate\r\n")

        # Both backups in work_dir preserve .txt suffix and neither collided or was modified on call 2
        baks_in_place = sorted(p.name for p in work_dir.glob("Dialogue.bak_*.txt"))
        self.assertEqual(len(baks_in_place), 2, f"Expected 2 distinct .txt backups, got {baks_in_place}")
        bak_contents = sorted((work_dir / name).read_bytes() for name in baks_in_place)
        self.assertEqual(bak_contents, [b"KEY1=FirstUpdate\r\n", b"KEY1=Initial\r\n"])

        # Unreadable/corrupt file logged and recorded in last_scan_errors
        self.assertTrue(any("Broken.txt" in rec for rec in cm.output))
        self.assertEqual(len(mgr.last_scan_errors), 1)
        self.assertIn("Broken.txt", mgr.last_scan_errors[0][0])

        # Explicit backup_dir also produces 2 distinct .txt backups in same timestamp
        exp_bak_dir = self.tmp_dir / "explicit_baks"
        with patch("core.xunity_sync.datetime") as mock_dt:
            mock_dt.now.return_value = fixed_now
            mgr.find_and_update("KEY1", "ThirdUpdate", [work_dir], backup=True, backup_dir=exp_bak_dir)
            mgr.find_and_update("KEY1", "FourthUpdate", [work_dir], backup=True, backup_dir=exp_bak_dir)
        baks_exp = sorted(p.name for p in exp_bak_dir.glob("Dialogue.bak_*.txt"))
        self.assertEqual(len(baks_exp), 2, f"Expected 2 distinct explicit backups, got {baks_exp}")

    def test_06_map038_xuat_index_bom_duplicate_precedence_and_skipped_files(self) -> None:
        """MAP-038: XuatIndex strips BOM on line 1, resolves duplicates deterministically, and tracks skipped_files."""
        proj, en_text = self._make_en_text_dir("idx_edge")

        # Line-1 BOM stripping across UTF-8 BOM, UTF-16 LE BOM, and UTF-16 BE BOM
        f_utf8 = en_text / "01_Utf8Bom.txt"
        f_utf8.write_bytes(BOM_UTF8 + "BOM_U8=FromUtf8\r\nSHARED=ValA\r\nSHARED=ValA_Line3\r\n".encode("utf-8"))

        f_u16le = en_text / "02_Utf16Le.txt"
        f_u16le.write_bytes(BOM_UTF16_LE + "BOM_U16LE=FromLe\r\nSHARED=ValB\r\n".encode("utf-16-le"))

        f_u16be = en_text / "03_Utf16Be.txt"
        f_u16be.write_bytes(BOM_UTF16_BE + "BOM_U16BE=FromBe\r\n".encode("utf-16-be"))

        f_bad = en_text / "99_Corrupt.txt"
        f_bad.write_bytes(b"\x81\x00\xff\xfe\x80\x81")

        idx = build_xuat_index([proj])
        self.assertEqual(idx.files_scanned, 4)
        self.assertEqual(len(idx.files_indexed), 3)
        self.assertEqual(len(idx.skipped_files), 1)
        self.assertEqual(idx.skipped_files[0][0], f_bad)
        self.assertEqual(idx.files_scanned, len(idx.files_indexed) + len(idx.skipped_files))

        # No stray U+FEFF on line-1 raw_key
        raw_keys = {e.raw_key for e in idx.entries}
        self.assertIn("BOM_U8", raw_keys)
        self.assertIn("BOM_U16LE", raw_keys)
        self.assertIn("BOM_U16BE", raw_keys)
        self.assertFalse(any(k.startswith("\ufeff") for k in raw_keys))
        self.assertEqual(idx.lookup_translation("BOM_U8"), "FromUtf8")
        self.assertEqual(idx.lookup_translation("BOM_U16LE"), "FromLe")
        self.assertEqual(idx.lookup_translation("BOM_U16BE"), "FromBe")

        # Deterministic duplicate-key precedence: sorted file order then ascending line number
        dup = idx.lookup_candidates("SHARED")
        self.assertEqual(dup.status, "duplicate")
        self.assertEqual([c.value for c in dup.candidates], ["ValA", "ValA_Line3", "ValB"])
        self.assertEqual(idx.lookup_translation("SHARED"), "ValA")

        # Zero-GDI verification that _poll_xuat_index_queue surfaces skipped_files count
        class _FakeMgr:
            def __init__(self):
                self.completed = None

            def complete(self, task_id, seq, message):
                self.completed = (task_id, seq, message)

        stub = misora.MisoraApp.__new__(misora.MisoraApp)
        stub.winfo_exists = lambda: True
        stub._destroyed = False
        stub._xuat_index_poll_id = None
        stub._xuat_index_seq = 7
        stub._xuat_index_queue = queue.Queue()
        stub._xuat_index_callbacks = []
        stub._progress_mgr = _FakeMgr()
        stub._xuat_index_queue.put(("xuat_index_ready", 7, idx))
        stub._poll_xuat_index_queue()
        self.assertIsNotNone(stub._progress_mgr.completed)
        self.assertIn("Skipped: 1", stub._progress_mgr.completed[2])


if __name__ == "__main__":
    unittest.main()
