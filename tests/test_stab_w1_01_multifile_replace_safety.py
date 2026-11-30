#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_stab_w1_01_multifile_replace_safety.py
===================================================
STAB-W1-01 regression suite covering MAP-010, MAP-011, and DEC-21:
  1. Clean open .unity3d bundle (Box 0 locked, Box 1 unlocked): Box 0 preserved verbatim,
     Box 1 updated, Box 0 lock + JP-key cache survive post-replace reload (including active tab).
  2. 2-box swap ([Dialog B, Dialog A] on disk vs [Dialog A (locked), Dialog B] in memory,
     same box count 2): aborts safely without migrating Lock A onto Dialog B.
  3. Duplicate-content ambiguity on a reordered/changed file aborts safely; legitimate repeated
     interjections ("……") in an unchanged sequence tie-break cleanly and preserve locks.
  4. Multi-segment box replaced via Multi-File Replace All preserves 2 segments (including \n
     and {0} placeholders without double conversion) and cross-segment match is skipped.
  5. Dirty open .unity3d bundle respects BUG-24 guard; confirmed BUG-24 overwrite on a dirty
     unlocked bundle with differing box count succeeds without false stale_disk_diverged.
  6. Corrupt/unreadable file during scan is logged AND reported in both "No matches" and summary.
  7. Failed post-replace cache refresh marks stale_disk_diverged = True and triggers DEC-21
     prompt on on_save() / _save_document_entry() (Cancel, Reload success/failure for both
     bundle and .txt, and Overwrite success/failure).
"""

import gc
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

import misora  # noqa: E402
from core.story_ast import Record, StoryDocument  # noqa: E402


def _make_two_box_doc(text0: str, text1: str, speaker0: str = "Hero", speaker1: str = "Hero") -> StoryDocument:
    return StoryDocument([
        Record(cmd_id=6, cmd_name="print", args=[speaker0, text0]),
        Record(cmd_id=10, cmd_name="touch", args=[]),
        Record(cmd_id=6, cmd_name="print", args=[speaker1, text1]),
    ])


def _make_three_box_doc(text0: str, text1: str, text2: str, speaker: str = "Hero") -> StoryDocument:
    return StoryDocument([
        Record(cmd_id=6, cmd_name="print", args=[speaker, text0]),
        Record(cmd_id=10, cmd_name="touch", args=[]),
        Record(cmd_id=6, cmd_name="print", args=[speaker, text1]),
        Record(cmd_id=10, cmd_name="touch", args=[]),
        Record(cmd_id=6, cmd_name="print", args=[speaker, text2]),
    ])


class TestStabW101MultifileReplaceSafety(unittest.TestCase):
    """Regression suite for STAB-W1-01 (MAP-010, MAP-011, DEC-21)."""

    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="misora_stab_w1_01_"))
        self.orig_config_path = misora.CONFIG_PATH
        self.tmp_config = self.tmp_dir / "misora_config.json"
        self.tmp_config.write_text("{}", encoding="utf-8")
        misora.CONFIG_PATH = self.tmp_config
        self.app = None

    def tearDown(self) -> None:
        if self.app is not None:
            try:
                self.app.destroy()
            finally:
                self.app = None
        misora.CONFIG_PATH = self.orig_config_path
        if self.tmp_dir.exists():
            shutil.rmtree(self.tmp_dir, ignore_errors=True)
        gc.collect()

    def _create_app(self) -> misora.MisoraApp:
        app = misora.MisoraApp(show_splash=False)
        app.withdraw()
        app.backup_folder = str(self.tmp_dir / "backups")
        app.var_sync_xuat.set(False)
        app.var_inc_bundles.set(True)
        app.var_inc_text.set(False)
        app.scope_var.set("folder")
        app.folder_path_var.set(str(self.tmp_dir))
        self.app = app
        return app

    def test_01_clean_active_bundle_lock_and_jp_key_survive_reload(self) -> None:
        """Scenario 1: Clean active .unity3d preserves locked Box 0, updates Box 1, remaps lock & JP key."""
        bundle_path = (self.tmp_dir / "active_story.unity3d").resolve()
        bundle_path.write_bytes(b"INITIAL_BUNDLE")

        mem_doc = _make_two_box_doc("Target line 0", "Target line 1")
        box0_uid = mem_doc.boxes[0].uid
        box1_uid = mem_doc.boxes[1].uid

        disk_scan_doc = _make_two_box_doc("Target line 0", "Target line 1")
        disk_replace_doc = _make_two_box_doc("Target line 0", "Target line 1")
        reloaded_doc = _make_two_box_doc("Target line 0", "Updated line 1")

        old_env = MagicMock(name="old_env")
        old_obj = MagicMock(name="old_obj")
        new_env = MagicMock(name="new_env")
        new_obj = MagicMock(name="new_obj")

        app = self._create_app()
        try:
            app.open_documents[bundle_path] = {
                "doc": mem_doc,
                "env": old_env,
                "obj": old_obj,
                "is_bundle": True,
                "dirty": False,
                "plain_text": "",
                "boxes_count": 2,
                "current_box_idx": 0,
                "is_box0_active": False,
                "locked_box_uids": {box0_uid},
                "modified_box_uids": set(),
                "original_jp_by_uid": {box0_uid: "元のセリフ0", box1_uid: "元のセリフ1"},
            }
            app.current_file_path = bundle_path
            app.current_doc = mem_doc
            app.current_unity_env = old_env
            app.current_text_obj = old_obj
            app.is_bundle_file = True
            app.is_dirty = False
            app._locked_box_uids = {box0_uid}
            app._original_jp_by_uid = {box0_uid: "元のセリフ0", box1_uid: "元のセリフ1"}
            app._resync_box_indices_from_uids()
            app.sync_manager.register_jp_keys(app._original_jp_by_uid)

            app.search_var.set("Target")
            app.replace_var.set("Updated")

            with patch(
                "misora.load_bundle_story",
                side_effect=[
                    (disk_scan_doc, MagicMock(), MagicMock(), "story"),
                    (disk_replace_doc, MagicMock(), MagicMock(), "story"),
                    (reloaded_doc, new_env, new_obj, "story"),
                ],
            ), patch("misora.save_bundle_story") as mock_save, patch("misora.dispose_unity_env") as mock_dispose, patch(
                "misora.messagebox.askyesno", return_value=True
            ), patch("misora.messagebox.showinfo"):
                app.on_replace_all()

            mock_save.assert_called_once()
            mock_dispose.assert_any_call(old_env)

            self.assertEqual(disk_replace_doc.boxes[0].clean_text, "Target line 0")
            self.assertEqual(disk_replace_doc.boxes[1].clean_text, "Updated line 1")

            new_b0_uid = reloaded_doc.boxes[0].uid
            new_b1_uid = reloaded_doc.boxes[1].uid
            entry = app.open_documents[bundle_path]
            self.assertIs(app.current_doc, reloaded_doc)
            self.assertIs(app.current_unity_env, new_env)
            self.assertEqual(entry["locked_box_uids"], {new_b0_uid})
            self.assertEqual(app._locked_box_uids, {new_b0_uid})
            self.assertEqual(app._locked_boxes, {0})
            self.assertEqual(entry["original_jp_by_uid"][new_b0_uid], "元のセリフ0")
            self.assertEqual(entry["original_jp_by_uid"][new_b1_uid], "元のセリフ1")
            self.assertFalse(app.sync_manager.has_jp_key(box0_uid))
            self.assertFalse(app.sync_manager.has_jp_key(box1_uid))
            self.assertEqual(app.sync_manager.get_jp_key(new_b0_uid), "元のセリフ0")
            self.assertEqual(app.sync_manager.get_jp_key(new_b1_uid), "元のセリフ1")
        finally:
            app.destroy()
            self.app = None
            gc.collect()

    def test_02_two_box_swap_aborts_without_migrating_lock(self) -> None:
        """Scenario 2: Swapped [Dialog B, Dialog A] on disk vs [Dialog A (locked), Dialog B] aborts safely."""
        bundle_path = (self.tmp_dir / "swapped.unity3d").resolve()
        bundle_path.write_bytes(b"SWAPPED_BUNDLE")

        mem_doc = _make_two_box_doc("Dialog A Target", "Dialog B Target")
        box_a_uid = mem_doc.boxes[0].uid
        disk_swapped_doc = _make_two_box_doc("Dialog B Target", "Dialog A Target")

        app = self._create_app()
        try:
            app.open_documents[bundle_path] = {
                "doc": mem_doc,
                "env": MagicMock(),
                "obj": MagicMock(),
                "is_bundle": True,
                "dirty": False,
                "locked_box_uids": {box_a_uid},
                "original_jp_by_uid": {box_a_uid: "Dialog A Target"},
            }
            app.current_file_path = bundle_path
            app.current_doc = mem_doc
            app.is_bundle_file = True
            app._locked_box_uids = {box_a_uid}
            app._resync_box_indices_from_uids()

            app.search_var.set("Target")
            app.replace_var.set("Changed")

            with patch(
                "misora.load_bundle_story",
                return_value=(disk_swapped_doc, MagicMock(), MagicMock(), "story"),
            ), patch("misora.save_bundle_story") as mock_save, patch(
                "misora.messagebox.askyesno", return_value=True
            ), patch("misora.messagebox.showinfo") as mock_info:
                app.on_replace_all()

            mock_save.assert_not_called()
            self.assertEqual(app._locked_box_uids, {box_a_uid})
            self.assertEqual(mem_doc.boxes[0].clean_text, "Dialog A Target")
            self.assertEqual(disk_swapped_doc.boxes[0].clean_text, "Dialog B Target")
            mock_info.assert_called_once()
            self.assertIn("swapped.unity3d", mock_info.call_args[0][1])
        finally:
            app.destroy()
            self.app = None
            gc.collect()

    def test_03a_duplicate_content_reordered_or_ambiguous_aborts(self) -> None:
        """Scenario 3a: Duplicate locked content under reordered or changed layout aborts safely."""
        bundle_path = (self.tmp_dir / "dup_reordered.unity3d").resolve()
        bundle_path.write_bytes(b"DUP_REORDERED")

        mem_doc = _make_three_box_doc("……", "Keyword line", "……")
        box0_uid = mem_doc.boxes[0].uid
        disk_reordered_doc = _make_three_box_doc("……", "……", "Keyword line")

        app = self._create_app()
        try:
            app.open_documents[bundle_path] = {
                "doc": mem_doc,
                "env": MagicMock(),
                "obj": MagicMock(),
                "is_bundle": True,
                "dirty": False,
                "locked_box_uids": {box0_uid},
                "original_jp_by_uid": {box0_uid: "……"},
            }
            app.search_var.set("Keyword")
            app.replace_var.set("Edited")

            with patch(
                "misora.load_bundle_story",
                return_value=(disk_reordered_doc, MagicMock(), MagicMock(), "story"),
            ), patch("misora.save_bundle_story") as mock_save, patch(
                "misora.messagebox.askyesno", return_value=True
            ), patch("misora.messagebox.showinfo") as mock_info:
                app.on_replace_all()

            mock_save.assert_not_called()
            self.assertEqual(app.open_documents[bundle_path]["locked_box_uids"], {box0_uid})
            self.assertIn("dup_reordered.unity3d", mock_info.call_args[0][1])

            # Ambiguous duplicate locked box under non-reordered changed layout
            disk_changed_doc = _make_three_box_doc("……", "Changed line", "……")
            ok, _, _, _, reason = app._snapshot_and_remap_doc_metadata(
                mem_doc, app.open_documents[bundle_path], disk_changed_doc
            )
            self.assertFalse(ok)
            self.assertEqual(reason, "ambiguous duplicate locked box under changed layout")
        finally:
            app.destroy()
            self.app = None
            gc.collect()

    def test_03b_duplicate_content_unchanged_sequence_tiebreaks_cleanly(self) -> None:
        """Scenario 3b: Repeated interjections ('……') in unchanged sequence tie-break cleanly."""
        bundle_path = (self.tmp_dir / "dup_unchanged.unity3d").resolve()
        bundle_path.write_bytes(b"DUP_UNCHANGED")

        mem_doc = _make_three_box_doc("……", "Target line", "……")
        box0_uid = mem_doc.boxes[0].uid
        disk_scan_doc = _make_three_box_doc("……", "Target line", "……")
        disk_replace_doc = _make_three_box_doc("……", "Target line", "……")
        reloaded_doc = _make_three_box_doc("……", "Replaced line", "……")

        app = self._create_app()
        try:
            app.open_documents[bundle_path] = {
                "doc": mem_doc,
                "env": MagicMock(),
                "obj": MagicMock(),
                "is_bundle": True,
                "dirty": False,
                "locked_box_uids": {box0_uid},
                "original_jp_by_uid": {box0_uid: "……"},
            }
            app.search_var.set("Target")
            app.replace_var.set("Replaced")

            with patch(
                "misora.load_bundle_story",
                side_effect=[
                    (disk_scan_doc, MagicMock(), MagicMock(), "story"),
                    (disk_replace_doc, MagicMock(), MagicMock(), "story"),
                    (reloaded_doc, MagicMock(), MagicMock(), "story"),
                ],
            ), patch("misora.save_bundle_story") as mock_save, patch("misora.dispose_unity_env"), patch(
                "misora.messagebox.askyesno", return_value=True
            ), patch("misora.messagebox.showinfo"):
                app.on_replace_all()

            mock_save.assert_called_once()
            self.assertEqual(disk_replace_doc.boxes[1].clean_text, "Replaced line")
            self.assertEqual(app.open_documents[bundle_path]["locked_box_uids"], {reloaded_doc.boxes[0].uid})
            self.assertNotIn(reloaded_doc.boxes[2].uid, app.open_documents[bundle_path]["locked_box_uids"])
        finally:
            app.destroy()
            self.app = None
            gc.collect()

    def test_04_multi_segment_preserved_and_cross_segment_skipped(self) -> None:
        """Scenario 4: 2-segment box preserves both segments (with \\n/{0}) and skips cross-segment match."""
        bundles_dir = self.tmp_dir / "bundles"
        bundles_dir.mkdir(parents=True, exist_ok=True)
        bundle_path = (bundles_dir / "multiseg.unity3d").resolve()
        bundle_path.write_bytes(b"MULTISEG")

        def _make_multiseg_doc() -> StoryDocument:
            return StoryDocument([
                Record(cmd_id=6, cmd_name="print", args=["Hero", "Alpha {0}\nseg0 "]),
                Record(cmd_id=6, cmd_name="print", args=["Hero", "Beta seg1"]),
            ])

        scan_doc = _make_multiseg_doc()
        replace_doc = _make_multiseg_doc()
        reloaded_doc = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Hero", "Alpha {0}\\nseg0 "]),
            Record(cmd_id=6, cmd_name="print", args=["Hero", "Gamma seg1"]),
        ])

        app = self._create_app()
        app.folder_path_var.set(str(bundles_dir))
        try:
            app.search_var.set("Beta")
            app.replace_var.set("Gamma")
            with patch(
                "misora.load_bundle_story",
                side_effect=[
                    (scan_doc, MagicMock(), MagicMock(), "story"),
                    (replace_doc, MagicMock(), MagicMock(), "story"),
                    (reloaded_doc, MagicMock(), MagicMock(), "story"),
                ],
            ), patch("misora.save_bundle_story") as mock_save, patch("misora.dispose_unity_env"), patch(
                "misora.messagebox.askyesno", return_value=True
            ), patch("misora.messagebox.showinfo"):
                app.on_replace_all()

            mock_save.assert_called_once()
            self.assertEqual(len(replace_doc.boxes), 1)
            self.assertEqual(len(replace_doc.boxes[0].segs), 2)
            self.assertEqual([s.text for s in replace_doc.boxes[0].segs], ["Alpha {0}\nseg0 ", "Gamma seg1"])

            cross_scan = _make_multiseg_doc()
            cross_replace = _make_multiseg_doc()
            app.search_var.set("seg0 Beta")
            app.replace_var.set("FLATTENED")
            with patch(
                "misora.load_bundle_story",
                side_effect=[
                    (cross_scan, MagicMock(), MagicMock(), "story"),
                    (cross_replace, MagicMock(), MagicMock(), "story"),
                ],
            ), patch("misora.save_bundle_story") as mock_save_cross, patch("misora.dispose_unity_env"), patch(
                "misora.messagebox.askyesno", return_value=True
            ), patch("misora.messagebox.showinfo") as mock_info_cross:
                app.on_replace_all()

            mock_save_cross.assert_not_called()
            self.assertEqual(len(cross_replace.boxes[0].segs), 2)
            self.assertEqual([s.text for s in cross_replace.boxes[0].segs], ["Alpha {0}\nseg0 ", "Beta seg1"])
            self.assertIn("cross-segment", mock_info_cross.call_args[0][1].lower())
        finally:
            app.destroy()
            self.app = None
            gc.collect()

    def test_05_dirty_open_bundle_respects_bug24_guard(self) -> None:
        """Scenario 5: Dirty open .unity3d triggers BUG-24 guard; confirmed overwrite with differing count succeeds."""
        bundle_path = (self.tmp_dir / "dirty_story.unity3d").resolve()
        bundle_path.write_bytes(b"DIRTY_BUNDLE")

        mem_doc = _make_three_box_doc("Unsaved edit 0", "Extra box 1", "Target on disk")
        disk_doc = _make_two_box_doc("Disk line 0", "Target on disk")

        app = self._create_app()
        try:
            app.open_documents[bundle_path] = {
                "doc": mem_doc,
                "env": MagicMock(),
                "obj": MagicMock(),
                "is_bundle": True,
                "dirty": True,
                "locked_box_uids": set(),
                "modified_box_uids": {mem_doc.boxes[0].uid},
                "original_jp_by_uid": {},
            }
            app.current_file_path = bundle_path
            app.current_doc = mem_doc
            app.is_bundle_file = True
            app.is_dirty = True
            app._modified_box_uids = {mem_doc.boxes[0].uid}

            app.search_var.set("Target")
            app.replace_var.set("Replaced")

            # 1) User cancels BUG-24 prompt -> unsaved edits preserved
            with patch(
                "misora.load_bundle_story",
                return_value=(disk_doc, MagicMock(), MagicMock(), "story"),
            ), patch("misora.save_bundle_story") as mock_save, patch(
                "misora.messagebox.askyesno", return_value=False
            ) as mock_ask, patch("misora.messagebox.showinfo"):
                app.on_replace_all()

            mock_ask.assert_called_once()
            self.assertEqual(mock_ask.call_args[0][0], "Unsaved Changes in Open Files")
            mock_save.assert_not_called()
            self.assertTrue(app.open_documents[bundle_path]["dirty"])
            self.assertEqual(app.current_doc.boxes[0].clean_text, "Unsaved edit 0")

            # 2) User confirms BUG-24 overwrite on dirty unlocked doc with differing box count (OVERRIDE 6)
            disk_scan = _make_two_box_doc("Disk line 0", "Target on disk")
            disk_replace = _make_two_box_doc("Disk line 0", "Target on disk")
            reloaded = _make_two_box_doc("Disk line 0", "Replaced on disk")
            with patch(
                "misora.load_bundle_story",
                side_effect=[
                    (disk_scan, MagicMock(), MagicMock(), "story"),
                    (disk_replace, MagicMock(), MagicMock(), "story"),
                    (reloaded, MagicMock(), MagicMock(), "story"),
                ],
            ), patch("misora.save_bundle_story") as mock_save2, patch("misora.dispose_unity_env"), patch(
                "misora.messagebox.askyesno", return_value=True
            ), patch("misora.messagebox.showinfo"):
                app.on_replace_all()

            mock_save2.assert_called_once()
            entry = app.open_documents[bundle_path]
            self.assertFalse(entry.get("stale_disk_diverged", False))
            self.assertEqual(entry.get("modified_box_uids"), set())
            self.assertEqual(app._modified_box_uids, set())
            self.assertIs(app.current_doc, reloaded)
        finally:
            app.destroy()
            self.app = None
            gc.collect()

    def test_06_corrupt_scan_error_logged_and_reported_in_no_matches_and_summary(self) -> None:
        """Scenario 6: Corrupt/unreadable file during scan is logged and surfaced in both dialogs."""
        corrupt_bundle = (self.tmp_dir / "corrupt.unity3d").resolve()
        corrupt_bundle.write_bytes(b"NOT_A_VALID_BUNDLE")
        good_bundle = (self.tmp_dir / "good.unity3d").resolve()

        app = self._create_app()
        try:
            app.logger = MagicMock()
            app.search_var.set("Target")
            app.replace_var.set("Replaced")

            with patch("misora.load_bundle_story", side_effect=OSError("Corrupt UnityFS header")), patch(
                "misora.messagebox.showinfo"
            ) as mock_info_no_match:
                app.on_replace_all()

            app.logger.warning.assert_called()
            mock_info_no_match.assert_called_once()
            self.assertEqual(mock_info_no_match.call_args[0][0], "Replace All")
            self.assertIn("corrupt.unity3d", mock_info_no_match.call_args[0][1])
            self.assertIn("Corrupt UnityFS header", mock_info_no_match.call_args[0][1])

            good_bundle.write_bytes(b"GOOD_BUNDLE")
            good_doc = _make_two_box_doc("Target line", "Other")

            def _selective_load(path):
                if Path(path).name == "corrupt.unity3d":
                    raise OSError("Corrupt UnityFS header")
                return (good_doc, MagicMock(), MagicMock(), "story")

            with patch("misora.load_bundle_story", side_effect=_selective_load), patch(
                "misora.save_bundle_story"
            ), patch("misora.dispose_unity_env"), patch(
                "misora.messagebox.askyesno", return_value=True
            ), patch("misora.messagebox.showinfo") as mock_info_done:
                app.on_replace_all()

            mock_info_done.assert_called_once()
            self.assertEqual(mock_info_done.call_args[0][0], "Replace All Complete")
            self.assertIn("corrupt.unity3d", mock_info_done.call_args[0][1])
        finally:
            app.destroy()
            self.app = None
            gc.collect()

    def test_07_refresh_failure_sets_stale_disk_diverged_and_triggers_dec21_guard(self) -> None:
        """Scenario 7: Post-replace reload failure sets stale_disk_diverged and enforces DEC-21 on save."""
        active_bundle = (self.tmp_dir / "active_div.unity3d").resolve()
        inactive_bundle = (self.tmp_dir / "inactive_div.unity3d").resolve()
        active_bundle.write_bytes(b"ACTIVE_DIV")
        inactive_bundle.write_bytes(b"INACTIVE_DIV")

        active_doc = _make_two_box_doc("Target active", "Keep active")
        inactive_doc = _make_two_box_doc("Target inactive", "Keep inactive")

        app = self._create_app()
        try:
            app.open_documents[active_bundle] = {
                "doc": active_doc,
                "env": MagicMock(),
                "obj": MagicMock(),
                "is_bundle": True,
                "dirty": False,
                "locked_box_uids": set(),
                "original_jp_by_uid": {},
            }
            app.open_documents[inactive_bundle] = {
                "doc": inactive_doc,
                "env": MagicMock(),
                "obj": MagicMock(),
                "is_bundle": True,
                "dirty": False,
                "locked_box_uids": set(),
                "original_jp_by_uid": {},
            }
            app.current_file_path = active_bundle
            app.current_doc = active_doc
            app.current_unity_env = app.open_documents[active_bundle]["env"]
            app.current_text_obj = app.open_documents[active_bundle]["obj"]
            app.is_bundle_file = True
            app.is_dirty = False

            app.search_var.set("Target")
            app.replace_var.set("Updated")

            load_counts = {"active": 0, "inactive": 0}

            def _fail_third_load(path):
                name = Path(path).name
                if "inactive" in name:
                    load_counts["inactive"] += 1
                    if load_counts["inactive"] >= 3:
                        raise RuntimeError("Simulated reload failure on inactive")
                    return (_make_two_box_doc("Target inactive", "Keep inactive"), MagicMock(), MagicMock(), "story")
                load_counts["active"] += 1
                if load_counts["active"] >= 3:
                    raise RuntimeError("Simulated reload failure on active")
                return (_make_two_box_doc("Target active", "Keep active"), MagicMock(), MagicMock(), "story")

            with patch("misora.load_bundle_story", side_effect=_fail_third_load), patch(
                "misora.save_bundle_story"
            ), patch("misora.dispose_unity_env"), patch(
                "misora.messagebox.askyesno", return_value=True
            ), patch("misora.messagebox.showinfo") as mock_info:
                app.on_replace_all()

            self.assertTrue(app.open_documents[active_bundle].get("stale_disk_diverged"))
            self.assertTrue(app.open_documents[inactive_bundle].get("stale_disk_diverged"))
            self.assertIn("stale_disk_diverged", mock_info.call_args[0][1])

            # 1) Cancel on active on_save() and inactive _save_document_entry()
            with patch("misora.messagebox.askyesnocancel", return_value=None) as mock_prompt, patch(
                "misora.save_bundle_story"
            ) as mock_save:
                self.assertFalse(app.on_save())
                mock_prompt.assert_called_once()
                mock_save.assert_not_called()
            self.assertTrue(app.open_documents[active_bundle].get("stale_disk_diverged"))

            with patch("misora.messagebox.askyesnocancel", return_value=None) as mock_prompt, patch(
                "misora.save_bundle_story"
            ) as mock_save:
                self.assertFalse(app._save_document_entry(inactive_bundle))
                mock_prompt.assert_called_once()
                mock_save.assert_not_called()
            self.assertTrue(app.open_documents[inactive_bundle].get("stale_disk_diverged"))

            # 2) Failed active reload retains stale_disk_diverged == True (OVERRIDE 2)
            with patch("misora.messagebox.askyesnocancel", return_value=True), patch(
                "misora.load_bundle_story", side_effect=RuntimeError("Still corrupt")
            ), patch("misora.messagebox.showerror"):
                self.assertFalse(app.on_save())
            self.assertTrue(app.open_documents[active_bundle].get("stale_disk_diverged"))

            # 3) Successful active Reload from Disk clears flag
            reloaded_active = _make_two_box_doc("Updated active", "Keep active")
            with patch("misora.messagebox.askyesnocancel", return_value=True), patch(
                "misora.load_bundle_story",
                return_value=(reloaded_active, MagicMock(), MagicMock(), "story"),
            ), patch("misora.dispose_unity_env"), patch("misora.save_bundle_story") as mock_save:
                self.assertFalse(app.on_save())
                mock_save.assert_not_called()
            self.assertFalse(app.open_documents[active_bundle].get("stale_disk_diverged"))
            self.assertIs(app.current_doc, reloaded_active)

            # 4) Failed inactive reload retains flag; successful inactive reload clears flag
            with patch("misora.messagebox.askyesnocancel", return_value=True), patch(
                "misora.load_bundle_story", side_effect=RuntimeError("Still corrupt inactive")
            ), patch("misora.messagebox.showerror"):
                self.assertFalse(app._save_document_entry(inactive_bundle))
            self.assertTrue(app.open_documents[inactive_bundle].get("stale_disk_diverged"))

            reloaded_inactive = _make_two_box_doc("Updated inactive", "Keep inactive")
            with patch("misora.messagebox.askyesnocancel", return_value=True), patch(
                "misora.load_bundle_story",
                return_value=(reloaded_inactive, MagicMock(), MagicMock(), "story"),
            ), patch("misora.dispose_unity_env"):
                self.assertFalse(app._save_document_entry(inactive_bundle))
            self.assertFalse(app.open_documents[inactive_bundle].get("stale_disk_diverged"))
            self.assertIs(app.open_documents[inactive_bundle]["doc"], reloaded_inactive)

            # 5) Failed Overwrite restores stale_disk_diverged == True; confirmed Overwrite clears flag
            app.open_documents[inactive_bundle]["stale_disk_diverged"] = True
            with patch("misora.messagebox.askyesnocancel", return_value=False), patch(
                "misora.save_bundle_story", side_effect=OSError("Disk write error")
            ):
                self.assertFalse(app._save_document_entry(inactive_bundle))
            self.assertTrue(app.open_documents[inactive_bundle].get("stale_disk_diverged"))

            with patch("misora.messagebox.askyesnocancel", return_value=False), patch(
                "misora.save_bundle_story", return_value=256
            ) as mock_save:
                self.assertTrue(app._save_document_entry(inactive_bundle))
                mock_save.assert_called_once()
            self.assertFalse(app.open_documents[inactive_bundle].get("stale_disk_diverged"))

            # 6) Inactive non-bundle .txt (v2 script + plain text) reload via _reload_diverged_entry_from_disk (OVERRIDE 2)
            v2_txt = (self.tmp_dir / "inactive_v2.txt").resolve()
            v2_doc_disk = _make_two_box_doc("V2 line 0", "V2 line 1")
            v2_txt.write_text(v2_doc_disk.to_v2_text(), encoding="utf-8")
            app.open_documents[v2_txt] = {
                "doc": _make_two_box_doc("Stale", "Stale"),
                "env": None,
                "obj": None,
                "is_bundle": False,
                "dirty": True,
                "stale_disk_diverged": True,
                "locked_box_uids": set(),
                "modified_box_uids": set(),
                "original_jp_by_uid": {},
            }
            with patch("misora.messagebox.askyesnocancel", return_value=True):
                self.assertFalse(app._save_document_entry(v2_txt))
            self.assertFalse(app.open_documents[v2_txt]["stale_disk_diverged"])
            self.assertEqual(app.open_documents[v2_txt]["doc"].boxes[0].clean_text, "V2 line 0")

            plain_txt = (self.tmp_dir / "inactive_plain.txt").resolve()
            plain_txt.write_text("Fresh plain text", encoding="utf-8")
            app.open_documents[plain_txt] = {
                "doc": None,
                "env": None,
                "obj": None,
                "is_bundle": False,
                "dirty": True,
                "stale_disk_diverged": True,
                "plain_text": "Stale plain",
                "locked_box_uids": set(),
                "modified_box_uids": set(),
                "original_jp_by_uid": {},
            }
            with patch("misora.messagebox.askyesnocancel", return_value=True):
                self.assertFalse(app._save_document_entry(plain_txt))
            self.assertFalse(app.open_documents[plain_txt]["stale_disk_diverged"])
            self.assertEqual(app.open_documents[plain_txt]["plain_text"], "Fresh plain text")
        finally:
            app.destroy()
            self.app = None
            gc.collect()


if __name__ == "__main__":
    unittest.main()
