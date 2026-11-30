"""
tests/test_stab_w0_02_teardown_lifecycle.py — STAB-W0-02 Teardown Lifecycle Regression Tests

Covers:
  1. MisoraApp weakref release after destroy() + gc.collect()
  2. sys.excepthook restoration with zero strong MisoraApp reference
  3. Idempotent _teardown_app_resources() / destroy() (double-call safety)
  4. Non-interactive child Toplevel sweep (including XuatCleanupDialog)
  5. XuatCleanupDialog._on_close(interactive=False) signature & idempotency
  6. XuatCleanupDialog._worker closure holds zero strong reference to dialog/app
  7. 5-cycle create/destroy resource guard (weakref=None, zero tk.Variable/tk.Image growth)
  8. ImportFromXUATDialog._on_close() clears row var_skip/var_scope references
  9. Queue-only worker teardown under MisoraApp.destroy() bounded join

Target: v1.4.15.2 (STAB-W0-02, internal stabilization)
Baseline: 6176c162b1ddda730a9209d5993e47556fc1ee1b
"""

import gc
import inspect
import os
import queue
import shutil
import sys
import tempfile
import threading
import tkinter as tk
import unittest
import weakref
from pathlib import Path
from unittest.mock import patch

TESTS_DIR = Path(__file__).resolve().parent
MISORA_DIR = TESTS_DIR.parent
if str(MISORA_DIR) not in sys.path:
    sys.path.insert(0, str(MISORA_DIR))

import misora as misora_app


def _make_app() -> misora_app.MisoraApp:
    """Create a withdrawn MisoraApp suitable for headless testing."""
    app = misora_app.MisoraApp(restore_session=False)
    app.withdraw()
    return app


def _safe_destroy(app) -> None:
    if app is not None:
        try:
            app.destroy()
        except Exception:
            pass


class TestStabW002TeardownLifecycle(unittest.TestCase):
    """STAB-W0-02 regression tests for Tk teardown, hook restore, and resource release."""

    def setUp(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="stab_w0_02_"))
        self._orig_config_path = misora_app.CONFIG_PATH
        misora_app.CONFIG_PATH = self.tmp_dir / "misora_config_test.json"
        self._patches = [
            patch.object(misora_app.messagebox, "askyesno", return_value=True),
            patch.object(misora_app.messagebox, "showinfo", return_value=None),
            patch.object(misora_app.messagebox, "showwarning", return_value=None),
            patch.object(misora_app.messagebox, "showerror", return_value=None),
            patch.object(misora_app.messagebox, "askokcancel", return_value=True),
            patch.object(misora_app.messagebox, "askyesnocancel", return_value=True),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in reversed(self._patches):
            try:
                p.stop()
            except Exception:
                pass
        shutil.rmtree(self.tmp_dir, ignore_errors=True)
        misora_app.CONFIG_PATH = self._orig_config_path
        gc.collect()

    def test_01_weakref_release_after_destroy(self):
        """weakref.ref(app)() becomes None after app.destroy() + gc.collect()."""
        app = _make_app()
        ref = weakref.ref(app)
        try:
            self.assertIsNotNone(ref(), "app should be alive before destroy")
            app.destroy()
        finally:
            _safe_destroy(app)
            del app
        gc.collect()
        gc.collect()
        self.assertIsNone(ref(), "app should be collected after destroy + gc.collect()")

    def test_02_excepthook_restored_no_strong_ref(self):
        """sys.excepthook is restored and holds zero strong reference to MisoraApp."""
        orig_hook = sys.excepthook
        app = _make_app()
        ref = weakref.ref(app)
        try:
            installed = getattr(app, "_installed_excepthook", None)
            self.assertIsNotNone(installed, "_installed_excepthook should be set")
            self.assertIs(sys.excepthook, installed, "hook should be installed")
            if installed.__closure__:
                for cell in installed.__closure__:
                    self.assertIsNot(
                        cell.cell_contents,
                        app,
                        "_sys_excepthook closure must not hold a strong ref to self",
                    )
            app.destroy()
            self.assertIs(
                sys.excepthook,
                orig_hook,
                "sys.excepthook should be restored to original after destroy",
            )
        finally:
            _safe_destroy(app)
            if sys.excepthook is not orig_hook:
                sys.excepthook = orig_hook
            del app
        gc.collect()
        gc.collect()
        self.assertIsNone(ref(), "app must be collectable after hook restore")

    def test_03_double_destroy_idempotent(self):
        """Calling _teardown_app_resources() / destroy() twice is safe."""
        app = _make_app()
        try:
            app._teardown_app_resources()
            app._teardown_app_resources()
            app.destroy()
            app.destroy()
        finally:
            _safe_destroy(app)

    def test_04_toplevel_sweep_closes_children(self):
        """destroy() sweeps live child Toplevel instances non-interactively."""
        app = _make_app()
        try:
            child = tk.Toplevel(app)
            close_called = []

            def mock_on_close(interactive=True):
                close_called.append(interactive)
                if child.winfo_exists():
                    child.destroy()

            child._on_close = mock_on_close
            app.destroy()
            self.assertEqual(
                close_called,
                [False],
                "_on_close should be called once with interactive=False",
            )
        finally:
            _safe_destroy(app)

    def test_05_xuat_cleanup_on_close_interactive_param(self):
        """XuatCleanupDialog._on_close(interactive=False) works cleanly and is idempotent."""
        sig = inspect.signature(misora_app.XuatCleanupDialog._on_close)
        self.assertIn("interactive", sig.parameters)
        self.assertEqual(sig.parameters["interactive"].default, True)

        app = _make_app()
        try:
            with patch.object(misora_app.XuatCleanupDialog, "_start_async_scan"):
                dlg = misora_app.XuatCleanupDialog(app, None, None, xuat_roots=[])
                app._xuat_cleanup_dialog = dlg
                dlg._on_close(interactive=False)
                dlg._on_close(interactive=False)  # idempotent second call
                self.assertIsNone(app._xuat_cleanup_dialog)
                self.assertFalse(dlg.winfo_exists())
        finally:
            _safe_destroy(app)

    def test_06_xuat_worker_no_strong_self_ref(self):
        """XuatCleanupDialog._worker closure holds zero strong reference to dialog/app."""
        app = _make_app()
        captured_targets = []
        try:
            with patch.object(misora_app.XuatCleanupDialog, "_start_async_scan"):
                dlg = misora_app.XuatCleanupDialog(app, None, None, xuat_roots=[])
            orig_thread = misora_app.threading.Thread

            class CaptureThread:
                def __init__(self, target=None, daemon=None, **kw):
                    captured_targets.append(target)

                def start(self):
                    pass

                def is_alive(self):
                    return False

            with patch.object(misora_app.threading, "Thread", CaptureThread):
                dlg._start_async_scan()

            self.assertEqual(len(captured_targets), 1)
            worker_fn = captured_targets[0]
            seen = set()
            stack = [worker_fn]
            found_refs = []
            while stack:
                obj = stack.pop()
                oid = id(obj)
                if oid in seen:
                    continue
                seen.add(oid)
                if obj is dlg or obj is app:
                    found_refs.append(type(obj).__name__)
                if callable(obj) and getattr(obj, "__closure__", None):
                    for cell in obj.__closure__:
                        stack.append(cell.cell_contents)
            self.assertEqual(
                found_refs,
                [],
                f"_worker closure must not retain dialog/app, found: {found_refs}",
            )
            dlg._on_close(interactive=False)
        finally:
            _safe_destroy(app)

    def test_07_five_cycle_resource_guard(self):
        """5 consecutive create/destroy cycles: weakref=None and zero tk.Variable/tk.Image growth."""
        gc.collect()
        gc.collect()
        base_vars = sum(1 for o in gc.get_objects() if isinstance(o, tk.Variable))
        base_imgs = sum(1 for o in gc.get_objects() if isinstance(o, tk.Image))

        for cycle in range(5):
            app = _make_app()
            ref = weakref.ref(app)
            try:
                app.destroy()
            finally:
                _safe_destroy(app)
                del app
            gc.collect()
            gc.collect()
            self.assertIsNone(
                ref(),
                f"Cycle {cycle + 1}: app must be collected after destroy + gc.collect()",
            )

        after_vars = sum(1 for o in gc.get_objects() if isinstance(o, tk.Variable))
        after_imgs = sum(1 for o in gc.get_objects() if isinstance(o, tk.Image))
        self.assertLessEqual(
            after_vars,
            base_vars,
            f"Leaked tk.Variable objects across 5 cycles: base={base_vars}, after={after_vars}",
        )
        self.assertLessEqual(
            after_imgs,
            base_imgs,
            f"Leaked tk.Image objects across 5 cycles: base={base_imgs}, after={after_imgs}",
        )

    def test_08_import_xuat_clears_row_vars(self):
        """ImportFromXUATDialog._on_close() clears var_skip/var_scope from all row lists."""
        app = _make_app()
        try:
            dlg = tk.Toplevel(app)
            dlg.app = app
            dlg._focused_box_widget = None
            var_skip = tk.BooleanVar(master=dlg, value=False)
            var_scope = tk.StringVar(master=dlg, value="This Box")
            row_dict = {"var_skip": var_skip, "var_scope": var_scope}
            dlg._rows = [row_dict]
            dlg._metadata_rows = [{"var_skip": tk.BooleanVar(master=dlg), "var_scope": tk.StringVar(master=dlg)}]
            dlg._actor_rows = [{"var_skip": tk.BooleanVar(master=dlg), "var_scope": tk.StringVar(master=dlg)}]
            dlg._group_select_buttons = {}
            dlg._group_select_states = {}
            dlg._lbl_empty_state = None
            dlg._filter_buttons = {}
            dlg._target_doc_ref = None
            dlg.list_canvas = None
            dlg.rows_frame = None

            misora_app.ImportFromXUATDialog._on_close(dlg)
            self.assertNotIn("var_skip", row_dict)
            self.assertNotIn("var_scope", row_dict)
            self.assertEqual(dlg._rows, [])
            self.assertEqual(dlg._metadata_rows, [])
            self.assertEqual(dlg._actor_rows, [])
        finally:
            _safe_destroy(app)

    def test_09_queue_only_worker_teardown(self):
        """MisoraApp.destroy() signals _xuat_index_cancel and bounded-joins queue-only _xuat_index_thread."""
        app = _make_app()
        try:
            cancel_ev = threading.Event()
            q: queue.Queue = queue.Queue()

            def _dummy_worker():
                while not cancel_ev.is_set():
                    cancel_ev.wait(0.05)
                q.put("done")

            t = threading.Thread(target=_dummy_worker, daemon=True)
            t.start()
            app._xuat_index_cancel = cancel_ev
            app._xuat_index_thread = t

            app.destroy()
            self.assertTrue(cancel_ev.is_set(), "_xuat_index_cancel must be signalled")
            self.assertFalse(t.is_alive(), "_xuat_index_thread must be joined cleanly")
            self.assertEqual(q.get_nowait(), "done")
        finally:
            _safe_destroy(app)


if __name__ == "__main__":
    unittest.main()
