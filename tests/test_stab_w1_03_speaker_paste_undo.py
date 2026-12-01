#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_stab_w1_03_speaker_paste_undo.py
===================================================
STAB-W1-03 regression suite covering MAP-016 (apply-path multi-segment
flattening in _commit_speaker_edit and _show_paste_preview_and_apply) and
MAP-065 (undo-path missing old_seg_texts/new_seg_texts & pre-mutation recording
in _commit_speaker_edit).

Windows GDI Budget: 1 shared MisoraApp root (setUpClass/tearDownClass).
"""

import gc
import shutil
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from typing import Optional
from unittest.mock import patch

_REPO = Path(__file__).resolve().parent.parent
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

import misora  # noqa: E402
from core.script_codec import parse  # noqa: E402
from core.story_ast import Record, StoryDocument, game_to_xuat  # noqa: E402
from core.undo_journal import BoxEditDelta, DocumentRecordsDelta  # noqa: E402


def _get_box_uid(box):
    """Mirror misora._get_box_uid for test assertions."""
    if box and hasattr(box, "segs") and box.segs and hasattr(box.segs[0], "record"):
        return box.segs[0].record.uid
    return None


def _make_multiseg_doc(seg0_text: str, seg1_text: str, speaker: str = "Pecorine") -> StoryDocument:
    """Build a 1-box, 2-segment StoryDocument."""
    return StoryDocument([
        Record(cmd_id=6, cmd_name="print", args=[speaker, seg0_text]),
        Record(cmd_id=6, cmd_name="print", args=[speaker, seg1_text]),
    ])


class TestStabW103SpeakerPasteUndo(unittest.TestCase):
    """STAB-W1-03 regression suite: speaker rename & paste-script multi-seg + transactional undo."""

    app: Optional[misora.MisoraApp] = None
    _orig_config_path = None
    _tmp_dir: Optional[Path] = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp_dir = Path(tempfile.mkdtemp(prefix="misora_stab_w1_03_"))
        cls._orig_config_path = misora.CONFIG_PATH
        tmp_config = cls._tmp_dir / "misora_config.json"
        tmp_config.write_text("{}", encoding="utf-8")
        misora.CONFIG_PATH = tmp_config
        try:
            cls.app = misora.MisoraApp(restore_session=False, show_splash=False)
            cls.app.withdraw()
            cls.app.backup_folder = str(cls._tmp_dir / "backups")
        except Exception:
            if cls.app is not None:
                try:
                    cls.app.destroy()
                except Exception:
                    pass
                cls.app = None
            raise

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            app_ref = cls.app
            if app_ref is not None:
                cls.app = None
                try:
                    app_ref.destroy()
                except Exception:
                    pass
            if getattr(tk, "_default_root", None) is app_ref:
                tk._default_root = None
        finally:
            misora.CONFIG_PATH = cls._orig_config_path
            if cls._tmp_dir is not None and cls._tmp_dir.exists():
                shutil.rmtree(cls._tmp_dir, ignore_errors=True)
            gc.collect()

    @staticmethod
    def _reset_app_state(app: misora.MisoraApp) -> None:
        app.current_doc = None
        app.current_file_path = None
        app.open_documents.clear()
        app.is_dirty = False
        app.is_bundle_file = False
        app.current_box_idx = 0
        app.is_box0_active = False
        app.current_unity_env = None
        app.current_text_obj = None
        app._plain_text_content = ""
        app._qe_session = None
        app.var_sync_xuat.set(False)
        app.xuat_search_roots = []
        app.var_continuous_view.set(False)
        app.var_preview_compiled.set(False)
        app._locked_boxes.clear()
        app._locked_box_uids.clear()
        app._modified_boxes.clear()
        app._modified_box_uids.clear()
        app._original_jp_by_uid.clear()
        app._original_box_texts.clear()
        app._selected_boxes.clear()
        app._original_metadata_by_path.clear()
        app._saved_state_checkpoints.clear()
        app.undo_journal.clear()
        app.sync_manager.clear_jp_keys()
        app._is_speaker_pinned = False
        app._pinned_speaker_name = None
        app._suppress_continuous_events = False
        app._suppress_qe_events = False
        app._current_edit_source = "keyboard"
        if hasattr(app, "_close_speaker_autocomplete"):
            app._close_speaker_autocomplete()
        if getattr(app, "speaker_var", None) is not None:
            app.speaker_var.set("")
        if getattr(app, "txt_dialogue", None) is not None and app.txt_dialogue.winfo_exists():
            app.txt_dialogue.config(state="normal")
            app.txt_dialogue.delete("1.0", tk.END)
            app.txt_dialogue.edit_modified(False)
        if hasattr(app, "_dismiss_toast"):
            app._dismiss_toast()
        app.var_case.set(False)
        app.var_regex.set(False)
        app.var_ignore_ws.set(False)
        app.scope_var.set("current")
        app.search_var.set("")
        app.replace_var.set("")

    def setUp(self) -> None:
        app = self.__class__.app
        assert app is not None, "MisoraApp not initialized"
        self._reset_app_state(app)
        self.assertEqual(app.undo_journal._batch_depth, 0)
        self.assertIsNone(app.undo_journal._batch)

    def tearDown(self) -> None:
        app = self.__class__.app
        if app is not None:
            try:
                self.assertEqual(app.undo_journal._batch_depth, 0)
                self.assertIsNone(app.undo_journal._batch)
            finally:
                self._reset_app_state(app)

    # ------------------------------------------------------------------
    # Test 01: Full pipeline (Speaker Rename -> Apply -> Undo -> Redo -> Save -> Reload)
    # ------------------------------------------------------------------
    def test_01_multiseg_speaker_rename_apply_undo_redo_save_reload_and_noop_focusout(self) -> None:
        """Multi-seg Speaker Rename -> Undo -> Redo -> Save -> Reload + {playername}/{0} & FocusOut."""
        app = self.__class__.app
        doc_init = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Hello {0}\\nseg0 "]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "World {0}\\nseg1"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["{0}", "Second box {0}"]),
        ])
        doc_init.break_char = "\\n"
        v2_path = self.__class__._tmp_dir / "speaker_pipeline.txt"
        v2_path.write_text(doc_init.to_v2_text(), encoding="utf-8")

        app.open_file(v2_path)
        self.assertIsNotNone(app.current_doc)
        self.assertEqual(len(app.current_doc.boxes), 2)
        self.assertEqual(len(app.current_doc.boxes[0].segs), 2)

        # Verify non-trivial s.text != game_to_xuat(s.text)
        for seg in app.current_doc.boxes[0].segs:
            self.assertNotEqual(seg.text, game_to_xuat(seg.text))
        orig_seg_texts = [game_to_xuat(s.text) for s in app.current_doc.boxes[0].segs]

        # {playername}/{0} no-op syncs speaker_var to old_sp, and FocusOut on unmodified locked box emits no toast
        app.current_box_idx = 1
        app._update_views()
        self.assertEqual(app.current_doc.boxes[1].speaker, "{0}")
        app.speaker_var.set("{playername}")
        self.assertFalse(app._commit_speaker_edit(source="keyboard"))
        self.assertEqual(app.speaker_var.get(), "{0}")
        self.assertFalse(app.undo_journal.can_undo(v2_path))

        app.on_toggle_lock_current_box()
        self.assertTrue(app.is_box_locked(1))
        with patch.object(app, "show_toast", wraps=app.show_toast) as spy_toast:
            self.assertFalse(app._commit_speaker_edit(source="focusout"))
        spy_toast.assert_not_called()
        app.on_toggle_lock_current_box()

        # Navigate back to Box 0 and rename speaker
        app.current_box_idx = 0
        app._update_views()
        box0_uid = _get_box_uid(app.current_doc.boxes[0])
        app.speaker_var.set("Kokkoro")
        committed = app._commit_speaker_edit(source="keyboard")
        self.assertTrue(committed)
        self.assertEqual(app.current_doc.boxes[0].speaker, "Kokkoro")
        self.assertEqual(len(app.current_doc.boxes[0].segs), 2)
        self.assertEqual([game_to_xuat(s.text) for s in app.current_doc.boxes[0].segs], orig_seg_texts)
        self.assertIn(box0_uid, app._modified_box_uids)

        # Undo -> restores Pecorine and both segments
        app.on_undo()
        self.assertEqual(app.current_doc.boxes[0].speaker, "Pecorine")
        self.assertEqual(len(app.current_doc.boxes[0].segs), 2)
        self.assertEqual([game_to_xuat(s.text) for s in app.current_doc.boxes[0].segs], orig_seg_texts)

        # Redo -> restores Kokkoro and both segments
        app.on_redo()
        self.assertEqual(app.current_doc.boxes[0].speaker, "Kokkoro")
        self.assertEqual(len(app.current_doc.boxes[0].segs), 2)
        self.assertEqual([game_to_xuat(s.text) for s in app.current_doc.boxes[0].segs], orig_seg_texts)

        # Verify speaker_var == box.speaker before on_save()
        self.assertEqual(app.speaker_var.get(), app.current_doc.boxes[0].speaker)
        self.assertTrue(app.on_save())

        reloaded = StoryDocument.from_v2_text(v2_path.read_text(encoding="utf-8"))
        self.assertEqual(reloaded.boxes[0].speaker, "Kokkoro")
        self.assertEqual(len(reloaded.boxes[0].segs), 2)
        self.assertEqual([game_to_xuat(s.text) for s in reloaded.boxes[0].segs], orig_seg_texts)

    # ------------------------------------------------------------------
    # Test 02: Real-widget pure rename vs pre-rename text edit & pin/lock safety
    # ------------------------------------------------------------------
    def test_02_real_widget_pure_rename_vs_pre_rename_text_edit_and_pin_safety(self) -> None:
        """Pure rename syncs txt_dialogue; failure preserves Pin; text edit preserved; Override 1 lock/pin check."""
        app = self.__class__.app
        doc = _make_multiseg_doc("Seg0 {0}\\nfirst", "Seg1 {0}\\nsecond", speaker="Pecorine")
        doc.break_char = "\\n"
        fp = (self.__class__._tmp_dir / "widget_sync.unity3d").resolve()
        app.current_doc = doc
        app.current_file_path = fp
        app.undo_journal.set_active_file(fp)
        app.current_box_idx = 0
        app._update_views()

        orig_seg_texts = [game_to_xuat(s.text) for s in doc.boxes[0].segs]

        # Part A: Pure rename with {0} normalized form in txt_dialogue -> synced to clean_text, no phantom Undo
        app._on_toggle_pin_speaker()
        self.assertTrue(app._is_speaker_pinned)
        app.txt_dialogue.delete("1.0", tk.END)
        app.txt_dialogue.insert("1.0", "Seg0 {0}\nfirstSeg1 {0}\nsecond")
        app.speaker_var.set("Kyaru")

        self.assertTrue(app._commit_speaker_edit(source="keyboard"))
        self.assertFalse(app._is_speaker_pinned)
        self.assertEqual(doc.boxes[0].speaker, "Kyaru")
        self.assertEqual([game_to_xuat(s.text) for s in doc.boxes[0].segs], orig_seg_texts)
        self.assertEqual(app.txt_dialogue.get("1.0", "end-1c"), doc.boxes[0].clean_text)
        self.assertFalse(bool(app.txt_dialogue.edit_modified()))

        app.on_undo()
        self.assertEqual(doc.boxes[0].speaker, "Pecorine")
        self.assertEqual([game_to_xuat(s.text) for s in doc.boxes[0].segs], orig_seg_texts)
        self.assertFalse(app.undo_journal.can_undo(fp))

        # Part B: Journal failure rolls back AST and keeps Speaker Pin intact
        app._on_toggle_pin_speaker()
        self.assertTrue(app._is_speaker_pinned)
        app.speaker_var.set("Kokkoro")
        with patch.object(app.undo_journal, "record", side_effect=RuntimeError("journal fail")):
            res = app._commit_speaker_edit(source="keyboard")
        self.assertFalse(res)
        self.assertEqual(doc.boxes[0].speaker, "Pecorine")
        self.assertEqual(app.speaker_var.get(), "Pecorine")
        self.assertTrue(app._is_speaker_pinned)
        self.assertEqual(app._pinned_speaker_name, "Pecorine")
        self.assertEqual([game_to_xuat(s.text) for s in doc.boxes[0].segs], orig_seg_texts)
        app._reset_speaker_pin(notify=False)

        # Part C: Genuine pre-rename widget text edit -> preserves typed text & restores both segments on Undo
        app.txt_dialogue.delete("1.0", tk.END)
        app.txt_dialogue.insert("1.0", "Edited widget text before rename")
        app.speaker_var.set("Kokkoro")
        self.assertTrue(app._commit_speaker_edit(source="edit_then_rename"))
        self.assertEqual(doc.boxes[0].speaker, "Kokkoro")
        self.assertEqual(doc.boxes[0].clean_text, "Edited widget text before rename")

        app.on_undo()
        self.assertEqual(doc.boxes[0].speaker, "Pecorine")
        self.assertEqual(len(doc.boxes[0].segs), 2)
        self.assertEqual([game_to_xuat(s.text) for s in doc.boxes[0].segs], orig_seg_texts)

        # Part D (Override 1): Locked & pinned Box 0 with uncommitted txt_dialogue + unchanged speaker_var
        app.on_toggle_lock_current_box()
        self.assertTrue(app.is_box_locked(0))
        app._on_toggle_pin_speaker()
        self.assertTrue(app._is_speaker_pinned)
        app.txt_dialogue.delete("1.0", tk.END)
        app.txt_dialogue.insert("1.0", "Uncommitted text while speaker unchanged")
        app.speaker_var.set("Pecorine")
        with patch.object(app, "show_toast", wraps=app.show_toast) as spy_toast:
            res_noop = app._commit_speaker_edit(source="focusout")
        self.assertFalse(res_noop)
        spy_toast.assert_not_called()
        self.assertTrue(app._is_speaker_pinned)
        self.assertEqual(doc.boxes[0].speaker, "Pecorine")
        self.assertEqual([game_to_xuat(s.text) for s in doc.boxes[0].segs], orig_seg_texts)
        app.on_toggle_lock_current_box()
        app._reset_speaker_pin(notify=False)

    # ------------------------------------------------------------------
    # Test 03: MAP-065 permanent post-patch probe
    # ------------------------------------------------------------------
    def test_03_map065_permanent_post_patch_probe(self) -> None:
        """Permanent MAP-065 probe: caller passes orig_seg_texts, delta carries clean/XUAT seg_texts."""
        app = self.__class__.app
        doc = _make_multiseg_doc("Alpha {0}\\nseg0", "Beta {0}\\nseg1", speaker="Pecorine")
        doc.break_char = "\\n"
        fp = (self.__class__._tmp_dir / "map065_probe.unity3d").resolve()
        app.current_doc = doc
        app.current_file_path = fp
        app.undo_journal.set_active_file(fp)
        app.current_box_idx = 0
        app._update_views()

        orig_seg_texts = [game_to_xuat(s.text) for s in doc.boxes[0].segs]
        observed_caller_seg_texts = []
        orig_inject = doc.inject_box

        def spy_inject(box_index, new_speaker, new_text, fill="", seg_texts=None):
            observed_caller_seg_texts.append(seg_texts)
            return orig_inject(box_index, new_speaker, new_text, fill=fill, seg_texts=seg_texts)

        app.speaker_var.set("Kokkoro")
        doc.inject_box = spy_inject
        try:
            committed = app._commit_speaker_edit(source="keyboard")
        finally:
            doc.inject_box = orig_inject

        self.assertTrue(committed)
        self.assertEqual(observed_caller_seg_texts, [orig_seg_texts])
        self.assertEqual(len(doc.boxes[0].segs), 2)
        self.assertEqual([game_to_xuat(s.text) for s in doc.boxes[0].segs], orig_seg_texts)

        with app.undo_journal._lock:
            state = app.undo_journal._get_state(fp)
            self.assertEqual(len(state.undo_stack), 1)
            delta = state.undo_stack[-1].deltas[0]
        self.assertIsInstance(delta, BoxEditDelta)
        self.assertEqual(delta.old_seg_texts, orig_seg_texts)
        self.assertEqual(delta.new_seg_texts, orig_seg_texts)

        app.on_undo()
        self.assertEqual(doc.boxes[0].speaker, "Pecorine")
        self.assertEqual([game_to_xuat(s.text) for s in doc.boxes[0].segs], orig_seg_texts)

        app.on_redo()
        self.assertEqual(doc.boxes[0].speaker, "Kokkoro")
        self.assertEqual([game_to_xuat(s.text) for s in doc.boxes[0].segs], orig_seg_texts)

    # ------------------------------------------------------------------
    # Test 04: Pure @@_ narration paste & @@!title-only metadata paste
    # ------------------------------------------------------------------
    def test_04_pure_narration_paste_and_partial_metadata_only_paste(self) -> None:
        """Pure @@_ narration converts speaker to '' (and dialog default); @@!title preserves subtitle/summary."""
        app = self.__class__.app
        doc = StoryDocument([
            Record(cmd_id=0, cmd_name="fade", args=["OrigTitle"]),
            Record(cmd_id=1, cmd_name="log", args=["OrigSum"]),
            Record(cmd_id=32, cmd_name="cmd_32", args=["OrigSub"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Spoken line"]),
        ])
        fp = (self.__class__._tmp_dir / "narr_meta.unity3d").resolve()
        app.current_doc = doc
        app.current_file_path = fp
        app.undo_journal.set_active_file(fp)
        app.current_box_idx = 0
        app._update_views()

        # ScriptPastePreviewDialog defaults: True for @@_ CSIF narration, False for plain text
        dlg_csif = misora.ScriptPastePreviewDialog(app, parse("@@_\nNarrated line\n"), start_idx=0)
        try:
            self.assertTrue(dlg_csif.var_apply_speakers.get())
            self.assertTrue(dlg_csif.apply_speakers)
        finally:
            misora.safe_grab_release(dlg_csif)
            dlg_csif.destroy()

        dlg_plain = misora.ScriptPastePreviewDialog(app, parse("Plain line"), start_idx=0)
        try:
            self.assertFalse(dlg_plain.var_apply_speakers.get())
            self.assertFalse(dlg_plain.apply_speakers)
        finally:
            misora.safe_grab_release(dlg_plain)
            dlg_plain.destroy()

        # Pure @@_ narration paste (confirm=False)
        self.assertTrue(app._show_paste_preview_and_apply("@@_\nNarrated line\n", confirm=False))
        self.assertEqual(doc.boxes[0].speaker, "")
        self.assertEqual(doc.boxes[0].kind, "tag")
        self.assertEqual(doc.boxes[0].clean_text, "Narrated line")

        app.on_undo()
        self.assertEqual(doc.boxes[0].speaker, "Pecorine")
        self.assertEqual(doc.boxes[0].kind, "print")
        self.assertEqual(doc.boxes[0].clean_text, "Spoken line")

        app.on_redo()
        self.assertEqual(doc.boxes[0].speaker, "")
        self.assertEqual(doc.boxes[0].kind, "tag")
        self.assertEqual(doc.boxes[0].clean_text, "Narrated line")

        # Partial @@!title-only metadata paste preserves untouched subtitle & summary across Undo/Redo
        self.assertTrue(app._show_paste_preview_and_apply("@@!title\nNewTitle\n", confirm=False))
        self.assertEqual(doc.get_metadata(), {"title": "NewTitle", "subtitle": "OrigSub", "summary": "OrigSum"})

        app.on_undo()
        self.assertEqual(doc.get_metadata(), {"title": "OrigTitle", "subtitle": "OrigSub", "summary": "OrigSum"})

        app.on_redo()
        self.assertEqual(doc.get_metadata(), {"title": "NewTitle", "subtitle": "OrigSub", "summary": "OrigSum"})

    # ------------------------------------------------------------------
    # Test 05: Partial multi-box apply failure & mid-batch journal rollback
    # ------------------------------------------------------------------
    def test_05_paste_partial_apply_and_mid_batch_journal_rollback(self) -> None:
        """Both apply_to_document() failure and mid-batch record() failure roll back losslessly."""
        app = self.__class__.app
        doc = StoryDocument([
            Record(cmd_id=0, cmd_name="fade", args=["SafeTitle"]),
            Record(cmd_id=6, cmd_name="print", args=["S0", "Orig box 0"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["S1", "Seg0 {0}"]),
            Record(cmd_id=6, cmd_name="print", args=["S1", "Seg1"]),
        ])
        fp = (self.__class__._tmp_dir / "rollback.unity3d").resolve()
        app.current_doc = doc
        app.current_file_path = fp
        app.undo_journal.set_active_file(fp)
        app.current_box_idx = 0
        app._update_views()

        orig_rec_count = len(doc.records)
        orig_b0 = (doc.boxes[0].speaker, doc.boxes[0].clean_text)
        orig_b1_segs = [game_to_xuat(s.text) for s in doc.boxes[1].segs]
        payload = "@@!title\nHacked\n@@New0\nChanged 0\n@@New1\nChanged 1\n"

        # (a) Partial multi-box failure inside apply_to_document() (call 2 raises)
        call_cnt = [0]
        orig_inject = doc.inject_box

        def fail_second_inject(idx, *a, **kw):
            call_cnt[0] += 1
            if call_cnt[0] == 2:
                raise RuntimeError("Simulated partial apply error")
            return orig_inject(idx, *a, **kw)

        with (
            patch.object(doc, "inject_box", side_effect=fail_second_inject),
            patch("misora.messagebox.showerror") as mock_err,
        ):
            ok = app._show_paste_preview_and_apply(payload, confirm=False)

        self.assertFalse(ok)
        mock_err.assert_called_once()
        self.assertEqual(app.undo_journal._batch_depth, 0)
        self.assertFalse(app.undo_journal.can_undo(fp))
        self.assertEqual(len(doc.records), orig_rec_count)
        self.assertEqual(doc.get_metadata()["title"], "SafeTitle")
        self.assertEqual((doc.boxes[0].speaker, doc.boxes[0].clean_text), orig_b0)
        self.assertEqual([game_to_xuat(s.text) for s in doc.boxes[1].segs], orig_b1_segs)
        self.assertEqual(len(app._modified_box_uids), 0)
        self.assertFalse(app.is_dirty)

        # (b) Mid-batch undo_journal.record() failure (delta 2 raises)
        rec_cnt = [0]
        orig_record = app.undo_journal.record

        def fail_second_record(delta, **kw):
            rec_cnt[0] += 1
            if rec_cnt[0] == 2:
                raise RuntimeError("Simulated journal error")
            return orig_record(delta, **kw)

        with (
            patch.object(app.undo_journal, "record", side_effect=fail_second_record),
            patch("misora.messagebox.showerror") as mock_err2,
        ):
            ok2 = app._show_paste_preview_and_apply(payload, confirm=False)

        self.assertFalse(ok2)
        mock_err2.assert_called_once()
        self.assertEqual(app.undo_journal._batch_depth, 0)
        self.assertFalse(app.undo_journal.can_undo(fp))
        self.assertEqual(len(doc.records), orig_rec_count)
        self.assertEqual(doc.get_metadata()["title"], "SafeTitle")
        self.assertEqual((doc.boxes[0].speaker, doc.boxes[0].clean_text), orig_b0)
        self.assertEqual([game_to_xuat(s.text) for s in doc.boxes[1].segs], orig_b1_segs)
        self.assertEqual(len(app._modified_box_uids), 0)
        self.assertFalse(app.is_dirty)

    # ------------------------------------------------------------------
    # Test 06: Multi-segment Paste-Script & adjacent same-speaker merge
    # ------------------------------------------------------------------
    def test_06_multiseg_paste_script_and_adjacent_same_speaker_merge(self) -> None:
        """Multi-seg Paste-Script preserves N-seg delta parity; adjacent print->print merge uses DocumentRecordsDelta."""
        app = self.__class__.app
        doc = _make_multiseg_doc("Orig {0}\\nA", "Orig {0}\\nB", speaker="Pecorine")
        doc.break_char = "\\n"
        fp = (self.__class__._tmp_dir / "paste_multiseg.unity3d").resolve()
        app.current_doc = doc
        app.current_file_path = fp
        app.undo_journal.set_active_file(fp)
        app.current_box_idx = 0
        app._update_views()

        orig_seg_texts = [game_to_xuat(s.text) for s in doc.boxes[0].segs]
        self.assertTrue(app._show_paste_preview_and_apply("@@Kokkoro\nPasted {0}\nLine\n", confirm=False))

        self.assertEqual(doc.boxes[0].speaker, "Kokkoro")
        self.assertEqual(len(doc.boxes[0].segs), 2)
        with app.undo_journal._lock:
            state = app.undo_journal._get_state(fp)
            delta = state.undo_stack[-1].deltas[0]
        self.assertIsInstance(delta, BoxEditDelta)
        self.assertEqual(delta.old_seg_texts, orig_seg_texts)
        self.assertEqual(len(delta.new_seg_texts), len(doc.boxes[0].segs))
        self.assertEqual(delta.new_seg_texts, [game_to_xuat(s.text) for s in doc.boxes[0].segs])

        app.on_undo()
        self.assertEqual(doc.boxes[0].speaker, "Pecorine")
        self.assertEqual(len(doc.boxes[0].segs), 2)
        self.assertEqual([game_to_xuat(s.text) for s in doc.boxes[0].segs], orig_seg_texts)

        app.on_redo()
        self.assertEqual(doc.boxes[0].speaker, "Kokkoro")
        self.assertEqual(delta.new_seg_texts, [game_to_xuat(s.text) for s in doc.boxes[0].segs])

        # Adjacent print->print same-speaker merge (no touch#10 breaker) -> DocumentRecordsDelta
        doc_merge = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "First {0}"]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Second {0}"]),
        ])
        fp2 = (self.__class__._tmp_dir / "merge.unity3d").resolve()
        app.current_doc = doc_merge
        app.current_file_path = fp2
        app.undo_journal.clear()
        app.undo_journal.set_active_file(fp2)
        app.current_box_idx = 1
        app._update_views()

        # (a) Merge via _commit_speaker_edit()
        app.speaker_var.set("Pecorine")
        self.assertTrue(app._commit_speaker_edit(source="keyboard"))
        self.assertEqual(len(doc_merge.boxes), 1)
        self.assertIn(0, app._modified_boxes)
        with app.undo_journal._lock:
            m_delta = app.undo_journal._get_state(fp2).undo_stack[-1].deltas[0]
        self.assertIsInstance(m_delta, DocumentRecordsDelta)

        app.on_undo()
        self.assertEqual(len(doc_merge.boxes), 2)
        self.assertEqual(doc_merge.boxes[0].speaker, "Pecorine")
        self.assertEqual(doc_merge.boxes[1].speaker, "Kokkoro")

        app.on_redo()
        self.assertEqual(len(doc_merge.boxes), 1)

        # (b) Merge via _show_paste_preview_and_apply()
        app.on_undo()
        app.current_box_idx = 1
        app._update_views()
        self.assertTrue(app._show_paste_preview_and_apply("@@Pecorine\nMerged {0}\n", confirm=False))
        self.assertEqual(len(doc_merge.boxes), 1)
        self.assertIn(0, app._modified_boxes)
        with app.undo_journal._lock:
            p_delta = app.undo_journal._get_state(fp2).undo_stack[-1].deltas[0]
        self.assertIsInstance(p_delta, DocumentRecordsDelta)

        app.on_undo()
        self.assertEqual(len(doc_merge.boxes), 2)
        self.assertEqual(doc_merge.boxes[1].speaker, "Kokkoro")
        self.assertEqual(doc_merge.boxes[1].clean_text, "Second {playername}")

        app.on_redo()
        self.assertEqual(len(doc_merge.boxes), 1)


if __name__ == "__main__":
    unittest.main()
