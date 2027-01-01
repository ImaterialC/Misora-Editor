#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
STAB-W1-06 Regression Suite — Mixed-EOL Line Splitting, Unreadable-File Safety & XUAT Cleanup/Sync.

Pure-core zero-GDI tests (0 Tk roots, 0 Windows GDI handles) covering:
  - split_lines_preserve_eol() edge cases (empty, trailing EOL, bare CR, mixed, U+2028/U+2029)
  - MAP-024: core/xuat_index.py mixed-EOL indexing & Unicode line-separator safety
  - MAP-033: core/xunity_sync.py batch_sync() & find_and_update() mixed-EOL + scan_error_files
  - MAP-034: core/xuat_cleanup.py execute_cleanup() mixed-EOL filtering & neighbor EOL preservation
  - MAP-037: core/xuat_cleanup.py is_xuat_file_meaningfully_empty() (Path & str) mixed-EOL safety
  - MAP-023: core/xuat_cleanup.py execute_cleanup() rollback restore failure excluded from rolled_back_files
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MISORA_DIR = Path(__file__).resolve().parent.parent
if str(MISORA_DIR) not in sys.path:
    sys.path.insert(0, str(MISORA_DIR))

from core.story_ast import Record, StoryDocument, norm_search  # noqa: E402
from core.text_encoding import (  # noqa: E402
    BOM_UTF8,
    split_lines_preserve_eol,
)
import core.xuat_cleanup as xuat_cleanup_mod  # noqa: E402
from core.xuat_cleanup import (  # noqa: E402
    AppliedXuatRecord,
    classify_cleanup_candidates,
    delete_empty_xuat_files,
    execute_cleanup,
    is_xuat_file_meaningfully_empty,
)
from core.xuat_index import build_xuat_index  # noqa: E402
from core.xunity_sync import BatchSyncTarget, XUnitySyncManager  # noqa: E402


class TestStabW106XuatMixedEolSafety(unittest.TestCase):
    """Zero-GDI tests for MAP-023, MAP-024, MAP-033, MAP-034, MAP-037."""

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

    def test_01_split_lines_preserve_eol_edge_cases(self) -> None:
        """split_lines_preserve_eol handles empty, trailing EOL, bare CR, mixed EOLs, and U+2028/U+2029."""
        self.assertEqual(split_lines_preserve_eol(""), [])
        self.assertEqual(split_lines_preserve_eol("a"), [("a", "")])
        self.assertEqual(split_lines_preserve_eol("a\n"), [("a", "\n")])
        self.assertEqual(split_lines_preserve_eol("a\r\n"), [("a", "\r\n")])
        self.assertEqual(split_lines_preserve_eol("a\r"), [("a", "\r")])
        self.assertEqual(split_lines_preserve_eol("\n"), [("", "\n")])
        self.assertEqual(split_lines_preserve_eol("\r\n\n\r"), [("", "\r\n"), ("", "\n"), ("", "\r")])

        mixed = "L1\r\nL2\nL3\rL4"
        self.assertEqual(
            split_lines_preserve_eol(mixed),
            [("L1", "\r\n"), ("L2", "\n"), ("L3", "\r"), ("L4", "")],
        )

        # Unicode line/paragraph separators and NEL/VT/FF must NOT split lines
        unicode_line = "JP1=EN1\u2028still_1\u2029still_2\x85still_3\x0bstill_4\x0cstill_5\r\n"
        self.assertEqual(
            split_lines_preserve_eol(unicode_line),
            [("JP1=EN1\u2028still_1\u2029still_2\x85still_3\x0bstill_4\x0cstill_5", "\r\n")],
        )

        # Lossless round-trip invariant
        for sample in ("", "a", "a\n", "a\r\n", "a\r", mixed, unicode_line, "X=1\nY=2\r\n"):
            pairs = split_lines_preserve_eol(sample)
            self.assertEqual("".join(f"{line}{eol}" for line, eol in pairs), sample)

    def test_02_map024_xuat_index_mixed_eol_and_unicode_separators(self) -> None:
        """MAP-024: build_xuat_index splits mixed CRLF/LF/bare-CR without merging lines or splitting U+2028."""
        proj, en_text = self._make_en_text_dir("idx_proj")

        f_crlf_dom = en_text / "crlf_dom.txt"
        f_crlf_dom.write_bytes(b"JP1=EN1\r\nJP2=EN2\nJP3=EN3\r\n")

        f_lf_dom = en_text / "lf_dom.txt"
        f_lf_dom.write_bytes(b"LF1=Val1\nLF2=Val2\r\nLF3=Val3\n")

        f_bare_cr_u2028 = en_text / "cr_u2028.txt"
        f_bare_cr_u2028.write_bytes(
            "CR1=V1\rCR2=V2\u2028still_line2\r\nCR3=V3".encode("utf-8")
        )

        f_empty = en_text / "empty.txt"
        f_empty.write_bytes(b"")

        idx = build_xuat_index([proj])
        self.assertEqual(idx.files_scanned, 4)
        self.assertEqual(len(idx.files_indexed), 4)
        self.assertEqual(idx.skipped_files, [])

        self.assertEqual(idx.lookup_translation("JP1"), "EN1")
        self.assertEqual(idx.lookup_translation("JP2"), "EN2")
        self.assertEqual(idx.lookup_translation("JP3"), "EN3")

        self.assertEqual(idx.lookup_translation("LF1"), "Val1")
        self.assertEqual(idx.lookup_translation("LF2"), "Val2")
        self.assertEqual(idx.lookup_translation("LF3"), "Val3")

        self.assertEqual(idx.lookup_translation("CR1"), "V1")
        self.assertEqual(idx.lookup_translation("CR2"), "V2\u2028still_line2")
        self.assertEqual(idx.lookup_translation("CR3"), "V3")

        by_file_lines = {
            (e.file_path.name, e.raw_key): e.line_number for e in idx.entries
        }
        self.assertEqual(by_file_lines[("crlf_dom.txt", "JP1")], 1)
        self.assertEqual(by_file_lines[("crlf_dom.txt", "JP2")], 2)
        self.assertEqual(by_file_lines[("crlf_dom.txt", "JP3")], 3)

    def test_03_map033_batch_sync_and_find_and_update_crlf_dominant_mixed_eol(self) -> None:
        """MAP-033: batch_sync, find_and_update, and preview_matches preserve mixed CRLF/LF + BOM."""
        raw_fixture = BOM_UTF8 + b"JP1=EN1\r\nJP2=EN2\nJP3=EN3\r\n"

        # (a) batch_sync()
        _proj_a, en_a = self._make_en_text_dir("sync_a")
        f_a = en_a / "DictA.txt"
        f_a.write_bytes(raw_fixture)

        mgr = XUnitySyncManager()
        prev_a = mgr.preview_matches("JP2", [en_a])
        self.assertEqual(len(prev_a), 1)
        self.assertEqual(prev_a[0].line_number, 2)
        self.assertEqual(prev_a[0].old_translation, "EN2")

        res = mgr.batch_sync(
            [BatchSyncTarget("tok2", 2, "JP2", norm_search("JP2"), "New2", 0)],
            [en_a],
            backup=False,
        )
        self.assertEqual(res.succeeded_tokens, {"tok2"})
        self.assertEqual(res.total_lines_scanned, 3)
        self.assertEqual(
            f_a.read_bytes(),
            BOM_UTF8 + b"JP1=EN1\r\nJP2=New2\nJP3=EN3\r\n",
        )

        # (b) find_and_update() parity
        _proj_b, en_b = self._make_en_text_dir("sync_b")
        f_b = en_b / "DictB.txt"
        f_b.write_bytes(raw_fixture)

        matches = mgr.find_and_update("JP2", "New2B", [en_b], backup=False)
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].line_number, 2)
        self.assertEqual(matches[0].old_translation, "EN2")
        self.assertEqual(
            f_b.read_bytes(),
            BOM_UTF8 + b"JP1=EN1\r\nJP2=New2B\nJP3=EN3\r\n",
        )

    def test_04_map033_lf_dominant_bare_cr_u2028_and_unreadable_scan_error(self) -> None:
        """MAP-033: LF-dominant, bare-CR/U+2028 mixed EOLs preserved; unreadable files recorded in scan_error_files."""
        _proj, en_text = self._make_en_text_dir("sync_lf")
        f_lf = en_text / "LfDom.txt"
        f_lf.write_bytes(b"JP1=EN1\nJP2=EN2\r\nJP3=EN3\n")

        f_no_eof = en_text / "NoEof.txt"
        f_no_eof.write_bytes(
            "CR1=V1\rCR2=V2\u2028tail\r\nCR3=V3".encode("utf-8")
        )

        # Unreadable / invalid-encoding file in same Text tree
        f_bad = en_text / "Corrupt.txt"
        f_bad.write_bytes(b"\x81")

        # Also simulate an OS read error on a second bad file
        f_perm = en_text / "Locked.txt"
        f_perm.write_bytes(b"LOCKED=Val\n")
        orig_open = open

        def _open_with_perm_err(file, *args, **kwargs):
            if Path(file).name == "Locked.txt":
                raise PermissionError("Simulated sharing violation")
            return orig_open(file, *args, **kwargs)

        mgr = XUnitySyncManager()
        targets = [
            BatchSyncTarget("t_lf", 1, "JP2", norm_search("JP2"), "UpdatedLF", 0),
            BatchSyncTarget("t_cr", 2, "CR2", norm_search("CR2"), "UpdatedCR", 1),
        ]
        with patch("builtins.open", _open_with_perm_err):
            res = mgr.batch_sync(targets, [en_text], backup=False)

        self.assertEqual(res.succeeded_tokens, {"t_lf", "t_cr"})
        self.assertEqual(res.files_scanned, 2)
        self.assertEqual(f_lf.read_bytes(), b"JP1=EN1\nJP2=UpdatedLF\r\nJP3=EN3\n")
        self.assertEqual(f_no_eof.read_bytes(), b"CR1=V1\rCR2=UpdatedCR\r\nCR3=V3")

        err_names = {Path(p).name: msg for p, msg in res.scan_error_files}
        self.assertIn("Corrupt.txt", err_names)
        self.assertIn("Locked.txt", err_names)
        self.assertIn("sharing violation", err_names["Locked.txt"])

        # find_and_update() parity on LF-dominant mixed EOL
        f_lf.write_bytes(b"JP1=EN1\nJP2=EN2\r\nJP3=EN3\n")
        matches = mgr.find_and_update("JP2", "UpdatedFind", [f_lf], backup=False)
        self.assertEqual(len(matches), 1)
        self.assertEqual(f_lf.read_bytes(), b"JP1=EN1\nJP2=UpdatedFind\r\nJP3=EN3\n")

    def test_05_map034_xuat_cleanup_mixed_eol_filtering_preserves_neighbors(self) -> None:
        """MAP-034: execute_cleanup preserves mixed EOLs & neighbors in both remove_line_break and keep_blank_line."""
        proj, en_text = self._make_en_text_dir("clean_proj")
        f_mix = en_text / "MixedClean.txt"
        f_mix.write_bytes(
            BOM_UTF8 + b"# comment\nJP1=AppliedOne\r\nJP2=KeepNeighbor\nJP3=KeepTail\r\n"
        )
        idx = build_xuat_index([proj])
        doc = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Pecorine", "JP1"])])
        applied = [
            AppliedXuatRecord(file_path=f_mix, line_number=2, raw_key="JP1", value="AppliedOne", box_index=0)
        ]
        analysis = classify_cleanup_candidates(idx, doc, applied_records=applied)
        report = execute_cleanup(
            candidates=analysis.candidates,
            source_fingerprints=idx.file_fingerprints,
            archive_dir=self.tmp_dir / "arch_a",
            linebreak_policy="remove_line_break",
            safety_backup_dir=self.tmp_dir / "safe_a",
        )
        self.assertEqual(report.errors, [])
        self.assertEqual(report.empty_files, [])
        self.assertEqual(
            f_mix.read_bytes(),
            BOM_UTF8 + b"# comment\nJP2=KeepNeighbor\nJP3=KeepTail\r\n",
        )

        # (b) keep_blank_line preserves mixed EOLs on untouched lines and removed line's EOL
        f_mix.write_bytes(
            BOM_UTF8 + b"# comment\nJP1=AppliedOne\r\nJP2=KeepNeighbor\nJP3=KeepTail\r\n"
        )
        idx2 = build_xuat_index([proj])
        analysis2 = classify_cleanup_candidates(idx2, doc, applied_records=applied)
        report2 = execute_cleanup(
            candidates=analysis2.candidates,
            source_fingerprints=idx2.file_fingerprints,
            archive_dir=self.tmp_dir / "arch_b",
            linebreak_policy="keep_blank_line",
            safety_backup_dir=self.tmp_dir / "safe_b",
        )
        self.assertEqual(report2.errors, [])
        self.assertEqual(
            f_mix.read_bytes(),
            BOM_UTF8 + b"# comment\n\r\nJP2=KeepNeighbor\nJP3=KeepTail\r\n",
        )

        # (c) Removing the sole CRLF line leaves remaining LF line as LF (not converted to CRLF)
        f_only_lf_left = en_text / "LfSurvives.txt"
        f_only_lf_left.write_bytes(b"JP1=AppliedOne\r\nJP2=KeepLF\n")
        idx3 = build_xuat_index([proj])
        applied3 = [
            AppliedXuatRecord(file_path=f_only_lf_left, line_number=1, raw_key="JP1", value="AppliedOne", box_index=0)
        ]
        analysis3 = classify_cleanup_candidates(idx3, doc, applied_records=applied3)
        report3 = execute_cleanup(
            candidates=[c for c in analysis3.candidates if c.file_path == f_only_lf_left],
            source_fingerprints=idx3.file_fingerprints,
            archive_dir=self.tmp_dir / "arch_c",
            linebreak_policy="remove_line_break",
            safety_backup_dir=self.tmp_dir / "safe_c",
        )
        self.assertEqual(report3.errors, [])
        self.assertEqual(f_only_lf_left.read_bytes(), b"JP2=KeepLF\n")

    def test_06_map037_is_xuat_file_meaningfully_empty_mixed_eol(self) -> None:
        """MAP-037: is_xuat_file_meaningfully_empty returns False on mixed-EOL non-empty files and True only when truly empty."""
        proj, en_text = self._make_en_text_dir("empty_proj")

        # Exact MAP-037 repro: comment ending in \n followed by live entry ending in \r\n
        f_non_empty = en_text / "NotEmpty.txt"
        f_non_empty.write_bytes(b"# comment\nJP=EN\r\n")
        self.assertFalse(is_xuat_file_meaningfully_empty(f_non_empty))
        self.assertFalse(is_xuat_file_meaningfully_empty("# comment\nJP=EN\r\n"))

        # Mixed-EOL comment/directive/whitespace-only file IS meaningfully empty
        f_truly_empty = en_text / "TrulyEmpty.txt"
        f_truly_empty.write_bytes(b"# comment 1\n// comment 2\r\n; comment 3\r   \nr:^foo$=bar\n")
        self.assertTrue(is_xuat_file_meaningfully_empty(f_truly_empty))
        self.assertTrue(
            is_xuat_file_meaningfully_empty("# comment 1\n// comment 2\r\n; comment 3\r   \n")
        )
        self.assertTrue(is_xuat_file_meaningfully_empty(""))

        # execute_cleanup on mixed-EOL file with 2 entries removing only 1 must NOT flag empty_files
        f_partial = en_text / "Partial.txt"
        f_partial.write_bytes(b"# comment\nJP1=EN1\r\nJP2=EN2\n")
        idx = build_xuat_index([proj])
        doc = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["A", "JP1"])])
        applied = [
            AppliedXuatRecord(file_path=f_partial, line_number=2, raw_key="JP1", value="EN1", box_index=0)
        ]
        analysis = classify_cleanup_candidates(idx, doc, applied_records=applied)
        rep_partial = execute_cleanup(
            candidates=[c for c in analysis.candidates if c.file_path == f_partial],
            source_fingerprints=idx.file_fingerprints,
            archive_dir=self.tmp_dir / "arch_partial",
            safety_backup_dir=self.tmp_dir / "safe_partial",
        )
        self.assertEqual(rep_partial.errors, [])
        self.assertEqual(rep_partial.empty_files, [])
        self.assertEqual(f_partial.read_bytes(), b"# comment\nJP2=EN2\n")

        # Removing the sole entry flags empty_files without auto-delete until delete_empty_xuat_files()
        f_last = en_text / "LastOne.txt"
        f_last.write_bytes(b"# comment\nJP1=EN1\r\n")
        idx2 = build_xuat_index([proj])
        applied2 = [
            AppliedXuatRecord(file_path=f_last, line_number=2, raw_key="JP1", value="EN1", box_index=0)
        ]
        analysis2 = classify_cleanup_candidates(idx2, doc, applied_records=applied2)
        rep_empty = execute_cleanup(
            candidates=[c for c in analysis2.candidates if c.file_path == f_last],
            source_fingerprints=idx2.file_fingerprints,
            archive_dir=self.tmp_dir / "arch_last",
            safety_backup_dir=self.tmp_dir / "safe_last",
        )
        self.assertEqual(rep_empty.errors, [])
        self.assertEqual([e.file_path for e in rep_empty.empty_files], [f_last])
        self.assertTrue(f_last.is_file())
        deleted, del_errs = delete_empty_xuat_files([e.file_path for e in rep_empty.empty_files])
        self.assertEqual(deleted, [f_last])
        self.assertEqual(del_errs, [])
        self.assertFalse(f_last.is_file())

    def test_07_map023_execute_cleanup_rollback_failure_excluded_from_rolled_back_files(self) -> None:
        """MAP-023: failed rollback restore is NOT reported in rolled_back_files and IS recorded in errors."""
        proj, en_text = self._make_en_text_dir("rb_proj")
        f1 = en_text / "A_Ok.txt"
        f2 = en_text / "B_Fail.txt"
        f1.write_bytes(b"KEY1=Val1\nKEEP1=K1\n")
        f2_orig = b"KEY2=Val2\nKEEP2=K2\n"
        f2.write_bytes(f2_orig)

        idx = build_xuat_index([proj])
        doc = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["A", "KEY1"]),
            Record(cmd_id=6, cmd_name="print", args=["B", "KEY2"]),
        ])
        applied = [
            AppliedXuatRecord(file_path=f1, line_number=1, raw_key="KEY1", value="Val1", box_index=0),
            AppliedXuatRecord(file_path=f2, line_number=1, raw_key="KEY2", value="Val2", box_index=1),
        ]
        analysis = classify_cleanup_candidates(idx, doc, applied_records=applied)

        orig_atomic = xuat_cleanup_mod._atomic_write_verified_bytes
        calls_for_f2 = {"count": 0}

        def _fail_write_and_fail_rollback(target_path: Path, data: bytes, verify_fn=None) -> None:
            if target_path == f2:
                calls_for_f2["count"] += 1
                if calls_for_f2["count"] == 1:
                    target_path.write_bytes(b"CORRUPTED")
                    raise OSError("Primary write failed on B_Fail.txt")
                raise OSError("Simulated rollback write failure")
            return orig_atomic(target_path, data, verify_fn=verify_fn)

        with patch.object(
            xuat_cleanup_mod,
            "_atomic_write_verified_bytes",
            side_effect=_fail_write_and_fail_rollback,
        ):
            report = execute_cleanup(
                candidates=analysis.candidates,
                source_fingerprints=idx.file_fingerprints,
                archive_dir=self.tmp_dir / "arch_rb",
                safety_backup_dir=self.tmp_dir / "safe_rb",
            )

        self.assertEqual(report.modified_files, [f1])
        self.assertNotIn(f2, report.rolled_back_files)
        f2_errs = [msg for p, msg in report.errors if p == f2]
        self.assertEqual(len(f2_errs), 2)
        self.assertIn("Primary write failed", f2_errs[0])
        self.assertIn("Rollback restore failed", f2_errs[1])

        # Verify successful rollback DOES populate rolled_back_files
        f1.write_bytes(b"KEY1=Val1\nKEEP1=K1\n")
        f2.write_bytes(f2_orig)
        idx_ok = build_xuat_index([proj])
        analysis_ok = classify_cleanup_candidates(idx_ok, doc, applied_records=applied)
        calls_ok = {"count": 0}

        def _fail_write_succeed_rollback(target_path: Path, data: bytes, verify_fn=None) -> None:
            if target_path == f2:
                calls_ok["count"] += 1
                if calls_ok["count"] == 1:
                    target_path.write_bytes(b"CORRUPTED")
                    raise OSError("Primary write failed on B_Fail.txt")
            return orig_atomic(target_path, data, verify_fn=verify_fn)

        with patch.object(
            xuat_cleanup_mod,
            "_atomic_write_verified_bytes",
            side_effect=_fail_write_succeed_rollback,
        ):
            report_ok = execute_cleanup(
                candidates=analysis_ok.candidates,
                source_fingerprints=idx_ok.file_fingerprints,
                archive_dir=self.tmp_dir / "arch_rb_ok",
                safety_backup_dir=self.tmp_dir / "safe_rb_ok",
            )

        self.assertEqual(report_ok.rolled_back_files, [f2])
        self.assertEqual(f2.read_bytes(), f2_orig)
        self.assertEqual(len(report_ok.errors), 1)

    def test_rejected_ancestor_cannot_hide_real_root(self):
        from core.xuat_index import resolve_xuat_text_roots

        project, root = self._make_en_text_dir("actual")
        alias = self.tmp_dir / "alias"
        try:
            alias.symlink_to(project, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        self.assertIn(root, resolve_xuat_text_roots([alias, project]))

    def test_bom_precedes_nul_and_error_names_only_attempted_encodings(self):
        from core.text_encoding import detect_encoding_and_decode

        self.assertEqual(detect_encoding_and_decode(b"\xff\xfeA\x00").text, "A")
        with self.assertRaisesRegex(UnicodeDecodeError, "NUL"):
            detect_encoding_and_decode(b"A\x00")
        with self.assertRaises(UnicodeDecodeError) as error:
            detect_encoding_and_decode(b"\x81")
        self.assertNotIn("utf-16", str(error.exception).lower())

    def test_shared_batch_recovery_and_reconciliation(self):
        import os

        _, root = self._make_en_text_dir("shared")
        x, y = root / "a.txt", root / "b.txt"
        original = BOM_UTF8 + b"JP1=one\r\nJP2=two\n"
        x.write_bytes(original)
        y.write_bytes(b"JP1=one")
        mgr = XUnitySyncManager()
        targets = [BatchSyncTarget(t, i, jp, norm_search(jp), t, i)
                   for i, (t, jp) in enumerate([("A", "JP1"), ("B", "JP2")])]
        replace = os.replace

        for failed, drift in ((x, False), (y, False), (y, True)):
            def fail(src, dst):
                if dst == failed:
                    if drift:
                        x.write_bytes(b"external")
                    raise OSError("injected")
                replace(src, dst)

            with patch("core.xunity_sync.os.replace", side_effect=fail):
                result = mgr.batch_sync(targets, [root], backup=False)
            self.assertEqual(result.io_failed_tokens, {"A", "B"})
            self.assertFalse(result.succeeded_tokens or result.synced_files)
            self.assertEqual(result.synced_file_paths, {x} if drift else set())
            self.assertEqual(result.rolled_back_paths, {x} if failed == y and not drift else set())
            self.assertEqual(x.read_bytes(), b"external" if drift else original)
            self.assertEqual(y.read_bytes(), b"JP1=one")

        self.assertIn(x, mgr.batch_sync(targets, [root], backup=False).reconciliation_required)
        x.write_bytes(original)
        mgr.acknowledge_recovery(x, original)
        replay = mgr.batch_sync(targets, [root], backup=False)
        self.assertEqual(replay.succeeded_tokens, {"A", "B"})
        self.assertEqual(replay.synced_file_paths, {x, y})
        self.assertEqual(x.read_bytes(), BOM_UTF8 + b"JP1=A\r\nJP2=B\n")

    def test_08_aud16_xuat_sync_sha256_freshness_and_delete_empty_toctou(self) -> None:
        """AUD-16: batch_sync/find_and_update detect same-size/same-mtime SHA-256 drift; delete_empty_xuat_files re-verifies emptiness & existence."""
        import os

        proj, en_text = self._make_en_text_dir("aud16_proj")
        target = en_text / "Main.txt"
        orig_bytes = b"JP1=OLD1\nJP2=KEEP\n"
        target.write_bytes(orig_bytes)
        st_orig = os.stat(target)

        # 1. batch_sync Stage 4 aborts when content changes with identical size & preserved mtime_ns
        mgr = XUnitySyncManager()
        c1_file = en_text / "Conflict.txt"
        c1_file.write_bytes(b"JP1=DIFF\n")
        mutated_bytes = b"JP1=OLD1\nJP2=XXXX\n"  # exact same byte length as orig_bytes

        def tamper_during_conflict(_items):
            target.write_bytes(mutated_bytes)
            os.utime(target, ns=(st_orig.st_atime_ns, st_orig.st_mtime_ns))
            return True

        res = mgr.batch_sync(
            targets=[
                BatchSyncTarget(
                    target_token="tok-1",
                    box_uid=1,
                    jp_key="JP1",
                    norm_key="jp1",
                    new_english="NEW1",
                    box_index=0,
                )
            ],
            search_roots=[proj],
            backup=False,
            conflict_callback=tamper_during_conflict,
        )
        self.assertIn("Main.txt", res.freshness_aborted_files)
        self.assertIn("tok-1", res.freshness_failed_tokens)
        self.assertEqual(target.read_bytes(), mutated_bytes)

        # 2. delete_empty_xuat_files refuses repopulated file and never reports absent file as deleted
        repop = en_text / "Repopulated.txt"
        repop.write_text("# comment only\n", encoding="utf-8")
        repop.write_text("NEW_KEY=Restored\n", encoding="utf-8")
        missing = en_text / "DoesNotExist.txt"

        deleted, errs = delete_empty_xuat_files([repop, missing])
        self.assertEqual(deleted, [])
        self.assertEqual(len(errs), 2)
        self.assertTrue(repop.is_file())


if __name__ == "__main__":
    unittest.main()
