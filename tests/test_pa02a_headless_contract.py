"""Headless PA-02a snapshot, boot, logger console and static-contract tests."""
from __future__ import annotations

import ast
import tempfile
import unittest
from collections import deque
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from core.raw_text_snapshot import (
    RawTextLoadSnapshot, build_restore_snapshot, capture_raw_text_snapshot,
    original_for_current_index, register_raw_text_transform, resolve_raw_text_snapshot,
    transform_raw_text,
)
from core.story_ast import BoxSnapshot, Record, Seg, Box, StoryDocument
from core.logger import MisoraLogger, LogEntry
from core import boot_guard
from ui.dialogs.debug_console import DebugConsoleController, filter_log_entries
from ui.mixins.bottom_dock import BottomDockMixin


def _box(speaker, text, voice="", kind="print", extra="name"):
    args = [speaker, text, extra] if kind == "print" else [text, extra]
    record = Record(cmd_id=6 if kind == "print" else 35, cmd_name=kind, args=args)
    return Box(speaker=speaker, voice_cue=voice,
               segs=[Seg(record=record, text=text, raw=text)], kind=kind)


class _FakeLogger:
    def __init__(self):
        self.history = []
        self.queue = deque()
        self.drains = 0
        self.log_file_path = None
        self.close_calls = 0

    def get_history(self):
        return list(self.history)

    def drain_ui_entries(self):
        self.drains += 1
        items = list(self.queue)
        self.queue.clear()
        return items

    def close(self):
        self.close_calls += 1


class _FakeApp:
    def __init__(self):
        self.callbacks = {}
        self.cancelled = []
        self._next = 0

    def after(self, _ms, callback):
        self._next += 1
        key = f"after-{self._next}"
        self.callbacks[key] = callback
        return key

    def after_cancel(self, key):
        self.cancelled.append(key)
        self.callbacks.pop(key, None)

    def run_next(self):
        key, callback = next(iter(self.callbacks.items()))
        self.callbacks.pop(key)
        callback()


class _FakeView:
    def __init__(self, parent=None, controller=None, is_popout=False):
        self.entries = []
        self.paused = False
        self.destroyed = False

    def pack(self, **_kwargs):
        pass

    def set_entries(self, entries):
        self.entries = list(entries)

    def set_paused(self, paused):
        self.paused = paused

    def destroy(self):
        self.destroyed = True


class _FakeWindow:
    def __init__(self, _master=None):
        self.destroyed = False
        self.protocol_handler = None

    def title(self, _value):
        pass

    def geometry(self, _value):
        pass

    def protocol(self, _name, callback):
        self.protocol_handler = callback

    def winfo_exists(self):
        return not self.destroyed

    def lift(self):
        pass

    def focus_set(self):
        pass

    def destroy(self):
        self.destroyed = True


class TestPA02aRawTextSnapshot(unittest.TestCase):
    def test_capture_is_frozen_and_contains_no_runtime_uid(self):
        doc = SimpleNamespace(boxes=[_box("A", "original")])
        snapshot = capture_raw_text_snapshot(doc)
        self.assertIsInstance(snapshot, RawTextLoadSnapshot)
        self.assertEqual(snapshot.boxes[0].seg_texts, ("original",))
        self.assertEqual(snapshot.boxes[0].extra_args, (("name",),))
        with self.assertRaises(FrozenInstanceError):
            snapshot.boxes = ()

    def test_unique_remap_survives_reorder_and_insert(self):
        a = _box("A", "one", voice="vo_a")
        b = _box("B", "two", voice="vo_b")
        original = capture_raw_text_snapshot(SimpleNamespace(boxes=[a, b]))
        current = SimpleNamespace(boxes=[_box("New", "inserted", voice="vo_new"), b, a])
        self.assertEqual(original_for_current_index(original, current, 2).speaker, "A")
        self.assertEqual(original_for_current_index(original, current, 1).speaker, "B")

    def test_structural_identity_remaps_unique_text_changes_but_not_duplicates(self):
        original = capture_raw_text_snapshot(SimpleNamespace(boxes=[_box("A", "before")]))
        changed = SimpleNamespace(boxes=[_box("A", "edited")])
        self.assertIsNotNone(original_for_current_index(original, changed, 0))
        duplicate = SimpleNamespace(boxes=[_box("A", "x"), _box("A", "y")])
        self.assertIsNone(original_for_current_index(original, duplicate, 0))

    def test_unmatched_and_identical_ambiguous_duplicates_fail_closed(self):
        original = capture_raw_text_snapshot(SimpleNamespace(boxes=[_box("A", "same")]))
        self.assertIsNone(original_for_current_index(original, SimpleNamespace(boxes=[]), 0))
        duplicated = SimpleNamespace(boxes=[_box("A", "same"), _box("A", "same")])
        self.assertIsNone(original_for_current_index(original, duplicated, 0))

    def test_same_speaker_duplicate_identity_uses_direct_mapping_without_structure_change(self):
        original = capture_raw_text_snapshot(SimpleNamespace(boxes=[
            _box("A", "original one"),
            _box("A", "original two"),
            _box("A", "original three"),
        ]))
        for edited_count in (1, 2):
            current_boxes = [
                _box("A", f"translated {i + 1}" if i < edited_count else f"original {i + 1}")
                for i in range(3)
            ]
            resolved = resolve_raw_text_snapshot(
                original, SimpleNamespace(boxes=current_boxes)
            )
            self.assertTrue(all(item.restorable for item in resolved))
            self.assertEqual([item.current_index for item in resolved], [0, 1, 2])

    def test_structural_duplicate_ambiguity_still_fails_closed_after_exact_elimination(self):
        original = capture_raw_text_snapshot(SimpleNamespace(boxes=[
            _box("A", "original A", voice="voice-a"),
            _box("B", "original B", voice="voice-b"),
        ]))
        # B is an exact unique survivor and is locked first. A was duplicated
        # structurally, so neither modified A candidate can be guessed.
        current = SimpleNamespace(boxes=[
            _box("A", "edited A one", voice="voice-a"),
            _box("A", "edited A two", voice="voice-a"),
            _box("B", "original B", voice="voice-b"),
        ])
        resolved = resolve_raw_text_snapshot(original, current)
        self.assertFalse(resolved[0].restorable)
        self.assertEqual(resolved[0].reason, "ambiguous structure")
        self.assertTrue(resolved[1].restorable)
        self.assertEqual(resolved[1].current_index, 2)

    def test_structural_change_locks_exact_candidates_before_modified_boxes(self):
        original = capture_raw_text_snapshot(SimpleNamespace(boxes=[
            _box("A", "original A"),
            _box("A", "original B"),
        ]))
        current = SimpleNamespace(boxes=[
            _box("A", "edited A"),
            _box("A", "original B"),
            _box("Z", "inserted", voice="new-voice"),
        ])
        resolved = resolve_raw_text_snapshot(original, current)
        self.assertTrue(all(item.restorable for item in resolved))
        self.assertEqual([item.current_index for item in resolved], [0, 1])

    def test_restore_snapshot_restores_actor_text_and_preserves_structure(self):
        current = BoxSnapshot(
            speaker="Changed", voice_cue="current-voice", kind="print",
            seg_texts=["translated"], raw_breaks=["translated"], extra_args=[["current-extra"]],
        )
        original = capture_raw_text_snapshot(
            SimpleNamespace(boxes=[_box("Original Actor", "Japanese", extra="original-extra")])
        ).boxes[0]
        restored = build_restore_snapshot(current, original)
        self.assertEqual(restored.speaker, "Original Actor")
        self.assertEqual(restored.seg_texts, ["Japanese"])
        self.assertEqual(restored.voice_cue, "current-voice")
        self.assertEqual(restored.raw_breaks, ["Japanese"])
        self.assertEqual(restored.extra_args, [["current-extra"]])

    def test_restore_segment_mismatch_is_rejected(self):
        current = BoxSnapshot("A", "", "print", ["one", "two"])
        original = capture_raw_text_snapshot(SimpleNamespace(boxes=[_box("A", "one")])).boxes[0]
        with self.assertRaises(ValueError):
            build_restore_snapshot(current, original)

    def test_transform_hook_and_failure_fallback(self):
        register_raw_text_transform("TestUpper", lambda value, context: value.upper())
        try:
            self.assertEqual(transform_raw_text("raw", transform="TestUpper"), "RAW")
        finally:
            from core.raw_text_snapshot import unregister_raw_text_transform
            unregister_raw_text_transform("TestUpper")
        register_raw_text_transform("TestFailure", lambda _value, _context: (_ for _ in ()).throw(RuntimeError("bad plugin")))
        try:
            self.assertEqual(transform_raw_text("原文", transform="TestFailure"), "原文")
        finally:
            unregister_raw_text_transform("TestFailure")
        with patch("core.raw_text_snapshot.importlib.import_module", side_effect=ImportError):
            self.assertEqual(transform_raw_text("日本語", transform="MeCab"), "日本語")


class TestPA02aBootGuardAndLogger(unittest.TestCase):
    def test_console_flag_and_null_streams(self):
        self.assertTrue(boot_guard.console_requested(["--console"]))
        self.assertFalse(boot_guard.console_requested(["--no-splash"]))
        import sys
        saved_out, saved_err = sys.stdout, sys.stderr
        with tempfile.TemporaryDirectory() as td:
            crash = Path(td) / "boot.log"
            try:
                sys.stdout = None
                sys.stderr = None
                out, err = boot_guard.guard_null_streams(crash)
                self.assertIsNotNone(out)
                self.assertIsNotNone(err)
                self.assertFalse(crash.exists())
                self.assertEqual(err.write(""), 0)
                err.flush()
                self.assertFalse(crash.exists())
                err.write("first diagnostic\\n")
                err.flush()
                self.assertTrue(crash.exists())
                self.assertIn("first diagnostic", crash.read_text(encoding="utf-8"))
            finally:
                try:
                    if sys.stdout is not None:
                        sys.stdout.close()
                except Exception:
                    pass
                try:
                    if sys.stderr is not None and sys.stderr is not saved_err:
                        sys.stderr.close()
                except Exception:
                    pass
                sys.stdout, sys.stderr = saved_out, saved_err

    def test_early_crash_writes_pre_tk_log(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "misora_boot_crash.log"
            try:
                raise RuntimeError("early boot marker")
            except RuntimeError as exc:
                boot_guard.write_early_crash(path, type(exc), exc, exc.__traceback__)
            self.assertIn("early boot marker", path.read_text(encoding="utf-8"))

    def test_clear_log_file_never_raises_with_null_stderr(self):
        import sys
        with tempfile.TemporaryDirectory() as td:
            bad_path = Path(td) / "is-a-directory"
            bad_path.mkdir()
            logger = MisoraLogger(bad_path)
            saved_err = sys.stderr
            try:
                sys.stderr = None
                self.assertFalse(logger.clear_log_file())
            finally:
                sys.stderr = saved_err
                logger.close()


class TestPA02aDebugConsoleController(unittest.TestCase):
    def _entry(self, level, message, timestamp):
        return LogEntry(timestamp, level, "Test", message)

    def test_seed_dedupes_history_and_queue_and_uses_one_poller(self):
        logger, app = _FakeLogger(), _FakeApp()
        first = self._entry("Info", "seed", "t1")
        logger.history.append(first)
        logger.queue.append(first)
        view = _FakeView()
        controller = DebugConsoleController(app, logger, None)
        controller.attach(view)
        controller.start()
        self.assertEqual(len(controller.entries), 1)
        self.assertEqual(len(view.entries), 1)
        self.assertEqual(len(app.callbacks), 1)
        self.assertEqual(logger.drains, 1)
        controller.start()
        self.assertEqual(len(app.callbacks), 1)
        controller.shutdown()

    def test_fanout_pause_resume_filter_clear_and_logger_history_survives(self):
        logger, app = _FakeLogger(), _FakeApp()
        view_a, view_b = _FakeView(), _FakeView()
        controller = DebugConsoleController(app, logger, None)
        controller.attach(view_a)
        controller.attach(view_b)
        controller.start()
        logger.queue.extend([
            self._entry("Info", "alpha", "t2"),
            self._entry("Warning", "beta", "t3"),
            self._entry("Error", "gamma", "t4"),
        ])
        app.run_next()
        self.assertEqual(len(view_a.entries), 3)
        self.assertEqual(view_b.entries, view_a.entries)
        self.assertEqual([e.message for e in filter_log_entries(view_a.entries, "WARN")], ["beta"])
        self.assertEqual([e.message for e in filter_log_entries(view_a.entries, "ERROR", "GAM")], ["gamma"])

        controller.set_paused(True)
        logger.queue.append(self._entry("Error", "paused", "t5"))
        app.run_next()
        self.assertEqual(view_a.entries, view_b.entries)
        controller.set_paused(False)
        self.assertEqual([e.message for e in view_a.entries][-1], "paused")

        logger.history.append(self._entry("Info", "persistent", "t6"))
        controller.clear_display()
        self.assertEqual(view_a.entries, [])
        self.assertEqual(len(logger.history), 1)
        controller.shutdown()

    def test_popout_redock_never_closes_shared_logger_or_poller(self):
        logger, app = _FakeLogger(), _FakeApp()
        controller = DebugConsoleController(
            app, logger, None,
            view_factory=lambda parent, owner, is_popout=False: _FakeView(parent, owner, is_popout),
            window_factory=lambda master: _FakeWindow(master),
        )
        dock = _FakeView()
        controller.attach(dock)
        controller.start()
        poller = controller._poll_job
        window = controller.open_popout()
        self.assertIsNotNone(window)
        self.assertEqual(len(controller.views), 2)
        self.assertTrue(callable(window.protocol_handler))
        window.protocol_handler()
        self.assertEqual(len(controller.views), 1)
        self.assertTrue(window.destroyed)
        self.assertEqual(logger.close_calls, 0)
        self.assertEqual(controller._poll_job, poller)
        controller.shutdown()
        self.assertEqual(logger.close_calls, 0)
        self.assertTrue(app.cancelled)


class _FakeUndoJournal:
    def __init__(self):
        self.events = []

    def record(self, delta, label=""):
        self.events.append((delta, label))


class _FakeDockFrame:
    def __init__(self, packed=False):
        self.manager = "pack" if packed else ""

    def pack(self, **_kwargs):
        self.manager = "pack"

    def pack_forget(self):
        self.manager = ""

    def winfo_manager(self):
        return self.manager


class _FakeDockButton:
    def __init__(self):
        self.options = {}

    def configure(self, **kwargs):
        self.options.update(kwargs)


class _FakePanedWindow:
    def __init__(self):
        self.options = []
        self.forgotten = []

    def paneconfigure(self, widget, **kwargs):
        self.options.append((widget, kwargs))

    def forget(self, widget):
        self.forgotten.append(widget)


class TestPA02aRestoreLifecycle(unittest.TestCase):
    def test_open_cache_capture_reload_and_close_lifecycle_contract(self):
        root = Path(__file__).resolve().parent.parent
        document_io_path = root / "ui" / "kernels" / "document_io_kernel.py"
        document_io = document_io_path.read_text(encoding="utf-8")
        document_tree = ast.parse(document_io, filename=str(document_io_path))
        open_node = next(node for node in document_tree.body if isinstance(node, ast.FunctionDef) and node.name == "open_file")
        open_source = ast.get_source_segment(document_io, open_node) or ""
        lifecycle_path = root / "ui" / "kernels" / "lifecycle_prefs_kernel.py"
        lifecycle = lifecycle_path.read_text(encoding="utf-8")
        lifecycle_tree = ast.parse(lifecycle, filename=str(lifecycle_path))
        close_node = next(node for node in lifecycle_tree.body if isinstance(node, ast.FunctionDef) and node.name == "close_file")
        close_source = ast.get_source_segment(lifecycle, close_node) or ""
        self.assertIn("if not reload_from_disk and cache_k is not None", open_source)
        self.assertIn("capture_raw_text_snapshot(doc)", open_source)
        self.assertIn('staged["cache"]["raw_text_snapshot"]', open_source)
        self.assertIn('self.open_documents[file_path] = staged["cache"]', open_source)
        self.assertIn("del self.open_documents[doc_key]", close_source)
        host_path = root / "misora.py"
        host = host_path.read_text(encoding="utf-8")
        host_tree = ast.parse(host, filename=str(host_path))
        app = next(node for node in host_tree.body if isinstance(node, ast.ClassDef) and node.name == "MisoraApp")
        methods = {node.name: node for node in app.body if isinstance(node, ast.FunctionDef)}
        self.assertIn("document_io_kernel.open_file(self", ast.get_source_segment(host, methods["open_file"]) or "")
        self.assertIn("lifecycle_prefs_kernel.close_file(self", ast.get_source_segment(host, methods["close_file"]) or "")
        # Snapshot capture is on the new-load/reload path, not the cache-hit path.
        self.assertLess(open_source.index('if staged["kind"] == "cache"'), open_source.index("capture_raw_text_snapshot(doc)"))

    def test_restore_records_one_delta_preserves_lock_and_can_undo(self):
        import misora

        doc = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Actor", "translated", "extras"])])
        original = capture_raw_text_snapshot(
            SimpleNamespace(boxes=[_box("Actor", "Japanese", extra="extras")])
        ).boxes[0]
        original_uid = doc.boxes[0].uid
        file_path = Path(tempfile.gettempdir()) / "pa02a-restore-contract.v2"

        app = SimpleNamespace(
            current_doc=doc,
            current_box_idx=0,
            current_file_path=file_path,
            is_box0_active=False,
            _locked_box_uids={original_uid},
            _locked_boxes={0},
            _modified_box_uids=set(),
            _modified_boxes=set(),
            _original_jp_by_uid={},
            open_documents={},
            sync_manager=None,
            undo_journal=_FakeUndoJournal(),
            _current_raw_text_original=lambda: original,
            _get_active_text_widget=lambda: None,
            _ensure_delta_target_active=lambda _path: True,
            _find_open_doc_key=lambda path: Path(path).resolve(),
            _mark_document_dirty=lambda _path: None,
            _update_views=lambda: None,
            _track_modified_box_uid=lambda _idx: None,
            show_toast=lambda *_a, **_k: None,
        )

        def _resync():
            app._locked_boxes = {
                i for i, box in enumerate(app.current_doc.boxes)
                if box.uid in app._locked_box_uids
            }
        app._resync_box_indices_from_uids = _resync
        app._apply_delta = lambda delta, reverse=False, refresh_ui=True: misora.MisoraApp._apply_delta(
            app, delta, reverse=reverse, refresh_ui=refresh_ui,
        )

        with patch.object(misora.messagebox, "askyesno", return_value=False) as mock_decline:
            self.assertFalse(BottomDockMixin._restore_raw_text_dialogue_box(app))
            mock_decline.assert_called_once()
            self.assertEqual(doc.boxes[0].text, "translated")
            self.assertEqual(app.undo_journal.events, [])

        with patch.object(misora.messagebox, "askyesno", return_value=True) as mock_confirm:
            self.assertTrue(BottomDockMixin._restore_raw_text_dialogue_box(app))
            mock_confirm.assert_called_once()
        self.assertEqual(doc.boxes[0].text, "Japanese")
        self.assertEqual(doc.boxes[0].speaker, "Actor")
        self.assertEqual(len(app.undo_journal.events), 1)
        delta, label = app.undo_journal.events[0]
        from core.undo_journal import BoxSnapshotReplaceDelta
        self.assertIsInstance(delta, BoxSnapshotReplaceDelta)
        self.assertEqual(delta.source, "raw_text_restore")
        self.assertEqual(label, "Restore Dialogue Box #1")
        restored_uid = doc.boxes[0].uid
        self.assertNotEqual(restored_uid, original_uid)
        self.assertEqual(app._locked_box_uids, {restored_uid})
        self.assertEqual(app._locked_boxes, {0})

        self.assertTrue(misora.MisoraApp._apply_delta(app, delta, reverse=True, refresh_ui=False))
        self.assertEqual(doc.boxes[0].text, "translated")
        self.assertEqual(app._locked_box_uids, {doc.boxes[0].uid})
        self.assertEqual(app._locked_boxes, {0})

    def test_restore_is_disabled_for_box_zero_meta(self):
        doc = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Actor", "text"])])
        app = SimpleNamespace(
            current_doc=doc,
            current_box_idx=0,
            is_box0_active=True,
            _current_raw_text_original=lambda: capture_raw_text_snapshot(doc).boxes[0],
            undo_journal=_FakeUndoJournal(),
            show_toast=lambda *_a, **_k: None,
        )
        self.assertFalse(BottomDockMixin._restore_raw_text_dialogue_box(app))
        self.assertEqual(app.undo_journal.events, [])


class TestPA02aBottomDockCollapse(unittest.TestCase):
    def test_collapse_keeps_toggle_reachable_and_tab_click_reopens(self):
        paned = _FakePanedWindow()
        dock = _FakeDockFrame(packed=True)
        raw = _FakeDockFrame(packed=True)
        raw_text = _FakeDockFrame()
        quick_edit = _FakeDockFrame()
        debug = _FakeDockFrame()
        button = _FakeDockButton()
        app = SimpleNamespace(
            v_paned=paned,
            bottom_view=dock,
            tab_raw_frame=raw,
            tab_raw_text_frame=raw_text,
            tab_quick_edit_frame=quick_edit,
            tab_debug_console_frame=debug,
            btn_bottom_collapse=button,
            _bottom_tab="raw",
            _bottom_dock_collapsed=False,
            _is_widget_packed=lambda widget: widget.winfo_manager() == "pack",
        )
        app._toggle_bottom_dock = lambda: BottomDockMixin._toggle_bottom_dock(app)
        BottomDockMixin._toggle_bottom_dock(app)
        self.assertTrue(app._bottom_dock_collapsed)
        self.assertFalse(paned.forgotten)
        self.assertEqual(dock.winfo_manager(), "pack")
        self.assertEqual(raw.winfo_manager(), "")
        self.assertEqual(button.options.get("text"), "^")
        self.assertEqual(paned.options[-1][1]["minsize"], 32)

        app._flush_quick_edit_session = lambda: True
        app._exit_raw_edit_mode = lambda **_kw: None
        app._refresh_quick_edit_pane = lambda **_kw: None
        app._refresh_raw_text_panel = lambda: None
        app._update_bottom_tab_styles = lambda: None
        app._update_quick_edit_tab_visibility = lambda: None
        app._switch_bottom_tab = lambda tab, flush=True: BottomDockMixin._switch_bottom_tab(app, tab, flush)
        BottomDockMixin._switch_bottom_tab(app, "raw_text")
        self.assertFalse(app._bottom_dock_collapsed)
        self.assertEqual(raw_text.winfo_manager(), "pack")
        self.assertEqual(button.options.get("text"), "v")


class TestPA02aStaticContracts(unittest.TestCase):
    def test_scope_version_launcher_and_ci_locks(self):
        import re
        import core.mtl_engine as mtl_engine
        root = Path(__file__).resolve().parent.parent
        version = (root / "__init__.py").read_text(encoding="utf-8")
        m = re.search(r'^__version__\s*=\s*"(\d+\.\d+\.\d+(?:\.\d+)?)"\s*$', version, re.M)
        self.assertIsNotNone(m, "Root __init__.py must declare a valid single-source __version__")
        self.assertEqual(mtl_engine.APP_VERSION, m.group(1))
        self.assertIn("pyw -3.12", (root / "misora.bat").read_text(encoding="utf-8"))
        self.assertTrue((root / "misora_console.bat").is_file())
        workflow = (root / ".github/workflows/ci-headless.yml").read_text(encoding="utf-8")
        self.assertIn("contents: read", workflow)
        self.assertIn("-m tests.run_tier", workflow)
        from tests.run_tier import TIER1_MODULES, TIER2_MODULES
        self.assertIn("tests.test_pa02a_headless_contract", TIER1_MODULES + TIER2_MODULES)
        self.assertNotIn("pa02a-n4-symbol-index", workflow)
        self.assertNotIn("Regenerate N-4 symbol index for review artifact", workflow)
        launcher = (root / "misora.bat").read_text(encoding="utf-8")
        self.assertIn('start "" pyw -3.12 "%~dp0misora.py" %*', launcher)
        self.assertIn('start "" pyw -%%V "%~dp0misora.py" %*', launcher)
        self.assertIn('start "" pythonw "%~dp0misora.py" %*', launcher)

    def test_no_module_scope_import_misora_in_new_modules(self):
        root = Path(__file__).resolve().parent.parent
        paths = (
            root / "core/raw_text_snapshot.py",
            root / "core/boot_guard.py",
            root / "ui/mixins/bottom_dock.py",
            root / "ui/dialogs/debug_console.py",
        )
        for path in paths:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in tree.body:
                if isinstance(node, ast.Import):
                    self.assertFalse(any(alias.name.split(".")[0] == "misora" for alias in node.names), path.name)
                elif isinstance(node, ast.ImportFrom):
                    self.assertNotEqual((node.module or "").split(".")[0], "misora", path.name)

    def test_pa02b_implementation_files_follow_the_separate_governance_gate(self):
        root = Path(__file__).resolve().parent.parent
        milestones = (root / "docs/project/MILESTONES.md").read_text(encoding="utf-8")
        self.assertIn("PA-02b", milestones)
        self.assertTrue((root / "ui/dual_view.py").is_file())
        self.assertTrue((root / "ui/dialogs/options_modal.py").is_file())


if __name__ == "__main__":
    unittest.main()
