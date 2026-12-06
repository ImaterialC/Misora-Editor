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
    original_for_current_index, register_raw_text_transform, transform_raw_text,
)
from core.story_ast import BoxSnapshot, Record, Seg, Box
from core.logger import MisoraLogger, LogEntry
from core import boot_guard
from ui.dialogs.debug_console import DebugConsoleController, filter_log_entries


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

    def test_restore_snapshot_restores_actor_text_and_preserves_structure(self):
        current = BoxSnapshot(
            speaker="Changed", voice_cue="current-voice", kind="print",
            seg_texts=["translated"], raw_breaks=["\r\n"], extra_args=[["current-extra"]],
        )
        original = capture_raw_text_snapshot(SimpleNamespace(boxes=[_box("Original Actor", "Japanese")])).boxes[0]
        restored = build_restore_snapshot(current, original)
        self.assertEqual(restored.speaker, "Original Actor")
        self.assertEqual(restored.seg_texts, ["Japanese"])
        self.assertEqual(restored.voice_cue, "current-voice")
        self.assertEqual(restored.raw_breaks, ["\r\n"])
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
                self.assertTrue(crash.exists())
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
        controller.close_popout()
        self.assertEqual(len(controller.views), 1)
        self.assertTrue(window.destroyed)
        self.assertEqual(logger.close_calls, 0)
        self.assertEqual(controller._poll_job, poller)
        controller.shutdown()
        self.assertEqual(logger.close_calls, 0)
        self.assertTrue(app.cancelled)


class TestPA02aStaticContracts(unittest.TestCase):
    def test_scope_version_launcher_and_ci_locks(self):
        root = Path(__file__).resolve().parent.parent
        version = (root / "__init__.py").read_text(encoding="utf-8")
        self.assertIn('__version__ = "1.4.15.38"', version)
        self.assertIn("pyw -3.12", (root / "misora.bat").read_text(encoding="utf-8"))
        self.assertTrue((root / "misora_console.bat").is_file())
        workflow = (root / ".github/workflows/ci-headless.yml").read_text(encoding="utf-8")
        self.assertIn("contents: read", workflow)
        self.assertIn("tests.test_pa02a_headless_contract", workflow)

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

    def test_pa02b_implementation_files_are_not_added_by_pa02a(self):
        root = Path(__file__).resolve().parent.parent
        self.assertFalse((root / "ui/dual_view.py").exists())
        self.assertFalse((root / "ui/dialogs/options_modal.py").exists())


if __name__ == "__main__":
    unittest.main()
