"""STAB-W0-03 Regression Tests: MTL poll isolation, dialog teardown & daemon executor hygiene.

Covers MAP-003 (per-mode/per-generation MTL poll tracking), MAP-004 (MTLSettingsDialog
close unification, worker exception safety, daemon pool exit), and MAP-006
(ImportFromXUATDialog concurrent reload callback race).

Baseline: 9e6f929ef3104f046de953e4e33630d7509b4252 (v1.4.15.2 -> v1.4.15.3).
"""
import gc
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

TESTS_DIR = Path(__file__).resolve().parent
MISORA_DIR = TESTS_DIR.parent
if str(MISORA_DIR) not in sys.path:
    sys.path.insert(0, str(MISORA_DIR))

import misora as misora_app


class _MisoraTestBase(unittest.TestCase):
    """Shared setUp/tearDown with direct misora.CONFIG_PATH isolation and gc.collect()."""

    @classmethod
    def setUpClass(cls):
        cls._class_tmp_dir = Path(tempfile.mkdtemp(prefix="misora_w03_"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls._class_tmp_dir, ignore_errors=True)

    def setUp(self):
        self._orig_config_path = misora_app.CONFIG_PATH
        misora_app.CONFIG_PATH = self._class_tmp_dir / f"{self._testMethodName}_config.json"
        self.app = None

    def tearDown(self):
        try:
            if self.app is not None:
                try:
                    self.app.destroy()
                except Exception:
                    pass
                self.app = None
        finally:
            misora_app.CONFIG_PATH = self._orig_config_path
            gc.collect()

    def _make_app(self) -> misora_app.MisoraApp:
        app = misora_app.MisoraApp(restore_session=False)
        app.withdraw()
        app.update()
        self.app = app
        return app


class TestMAP003PollTracking(_MisoraTestBase):
    """MAP-003: Per-mode / per-generation MTL poll tracking."""

    def test_cancel_batch_stops_poll_when_idle(self):
        """Cancelling Translate All batch stops 50ms poll when no other pending work."""
        app = self._make_app()
        app._mtl_all_batch_gen = 5
        app._mtl_batch_pending[5] = 10
        app._mtl_single_pending = 0
        app._mtl_drawer_poll_id = app.after(50, app._poll_mtl_drawer_queue)

        app._cancel_mtl_all_batch()

        self.assertNotIn(5, app._mtl_batch_pending)
        self.assertEqual(app._mtl_all_batch_gen, 6)
        self.assertIsNone(app._mtl_drawer_poll_id)

    def test_cancel_batch_discards_stale_generation_results(self):
        """Late results carrying cancelled generation token are discarded."""
        app = self._make_app()
        doc = MagicMock()
        doc.boxes = [MagicMock()]
        doc.boxes[0].clean_text = "テスト"
        doc.boxes[0].segs = [MagicMock(text="テスト")]
        b_uid = 42
        with patch("misora._get_box_uid", return_value=b_uid):
            app.current_doc = doc
            app.current_file_path = Path("test.unity3d")

            app._mtl_all_batch_gen = 0
            app._mtl_batch_pending[0] = 1
            src_hash = misora_app._hash_mtl_source("テスト")
            req_meta = ("test.unity3d", id(doc), b_uid, src_hash, 1, "Google", "all_script", 0)
            app._mtl_drawer_queue.put(("success", req_meta, "Test"))

            app._cancel_mtl_all_batch()
            app._poll_mtl_drawer_queue()
            ctx_key = ("test.unity3d", id(doc), b_uid, "Google")
            self.assertNotIn(ctx_key, app._mtl_all_results)
            self.assertIsNone(app._mtl_drawer_poll_id)

    def test_retry_batch_succeeds_after_cancel(self):
        """A new Translate All batch works cleanly after a previous cancel."""
        app = self._make_app()
        app._mtl_all_batch_gen = 0
        app._mtl_batch_pending[0] = 5
        app._cancel_mtl_all_batch()
        self.assertEqual(app._mtl_all_batch_gen, 1)
        self.assertNotIn(0, app._mtl_batch_pending)

        app._mtl_batch_pending[1] = 3
        self.assertEqual(app._mtl_batch_pending[1], 3)

    def test_dialogue_mode_keeps_polling_during_batch_cancel(self):
        """Concurrent Dialogue-mode request keeps polling alive after batch cancel."""
        app = self._make_app()
        app._mtl_single_pending = 1
        app._mtl_all_batch_gen = 0
        app._mtl_batch_pending[0] = 5
        app._mtl_drawer_poll_id = app.after(50, app._poll_mtl_drawer_queue)

        app._cancel_mtl_all_batch()

        self.assertEqual(app._mtl_single_pending, 1)
        self.assertIsNotNone(app._mtl_drawer_poll_id)
        has_pending = app._mtl_single_pending > 0 or any(app._mtl_batch_pending.values())
        self.assertTrue(has_pending, "Poll should continue while Dialogue-mode request is pending")

    def test_all_script_single_box_refresh_decrements_single_pending(self):
        """All Script single-box refresh (7-tuple, mode='all_script') decrements _mtl_single_pending to 0 and stops polling."""
        app = self._make_app()
        doc = MagicMock()
        doc.boxes = [MagicMock()]
        doc.boxes[0].clean_text = "テスト"
        doc.boxes[0].segs = [MagicMock(text="テスト")]
        b_uid = 99
        app.current_doc = doc
        app.current_file_path = Path("test.unity3d")
        app.open_documents = {Path("test.unity3d").resolve(): {"doc": doc}}
        app._mtl_single_pending = 1
        src_hash = misora_app._hash_mtl_source("テスト")
        # 7-tuple (NO 8th batch_gen element)
        req_meta = (str(app.current_file_path), id(doc), b_uid, src_hash, 1, "Google", "all_script")
        app._mtl_drawer_queue.put(("success", req_meta, "SingleBoxResult"))

        with patch("misora._get_box_uid", return_value=b_uid):
            app._poll_mtl_drawer_queue()

        self.assertEqual(app._mtl_single_pending, 0)
        self.assertIsNone(app._mtl_drawer_poll_id)


class TestMAP004MTLSettingsDialog(_MisoraTestBase):
    """MAP-004: MTLSettingsDialog close unification and worker exception safety."""

    def test_close_paths_cancel_poll_job_without_tclerror(self):
        """Closing via WM_DELETE_WINDOW, _on_cancel, and <Escape> cancels active _poll_job with zero TclError."""
        app = self._make_app()
        for trigger in ("wm_delete", "cancel", "escape"):
            dlg = misora_app.MTLSettingsDialog(app)
            try:
                app.update()
                dlg._poll_job = dlg.after(50, lambda: None)
                if trigger == "wm_delete":
                    handler = dlg.protocol("WM_DELETE_WINDOW")
                    self.assertTrue(bool(handler))
                    dlg.tk.call(handler)
                elif trigger == "cancel":
                    dlg._on_cancel()
                else:
                    esc_binding = dlg.bind("<Escape>")
                    self.assertTrue(bool(esc_binding), "<Escape> binding missing on MTLSettingsDialog")
                    cmd = esc_binding.split("[", 1)[1].split(" ", 1)[0]
                    dlg.tk.call(cmd, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, "", 0, "Escape", 0, str(dlg), 0, 0, 0, 0)
                    app.update()
                self.assertTrue(dlg._closed, f"Dialog not marked _closed via {trigger}")
                self.assertIsNone(dlg._poll_job, f"_poll_job not cleared via {trigger}")
            finally:
                try:
                    dlg._cleanup_and_close()
                except Exception:
                    pass
                app.update()

    def test_close_idempotent(self):
        """Calling _cleanup_and_close twice does not raise."""
        app = self._make_app()
        dlg = misora_app.MTLSettingsDialog(app)
        try:
            app.update()
            dlg._cleanup_and_close()
            dlg._cleanup_and_close()
            self.assertTrue(dlg._closed)
        finally:
            app.update()

    def test_worker_exception_posts_error_result(self):
        """MTLEngine(cfg) raising inside worker posts ('test_result', seq, False, ...) and re-enables btn_tst."""
        app = self._make_app()
        dlg = misora_app.MTLSettingsDialog(app)
        try:
            app.update()
            with patch("misora.MTLEngine", side_effect=RuntimeError("Bad config")):
                dlg._on_test_connection()
                deadline = time.time() + 2.0
                while time.time() < deadline:
                    app.update()
                    time.sleep(0.05)
                    if not dlg.worker_queue.empty():
                        break
                dlg._poll_worker_queue()
                self.assertEqual(
                    str(dlg.btn_tst.cget("state")),
                    "normal",
                    "Test button should be re-enabled after worker error",
                )
                self.assertIn("Error: Bad config", dlg.lbl_tst_result.cget("text"))
                self.assertIsNone(dlg._poll_job)
        finally:
            try:
                dlg._cleanup_and_close()
            except Exception:
                pass
            app.update()

    def test_on_close_compatibility(self):
        """Calling _on_close() directly remains compatible with existing callers."""
        app = self._make_app()
        dlg = misora_app.MTLSettingsDialog(app)
        try:
            app.update()
            dlg._poll_job = dlg.after(50, lambda: None)
            dlg._on_close()
            self.assertTrue(dlg._closed)
            self.assertIsNone(dlg._poll_job)
        finally:
            app.update()


class TestMAP004DaemonPoolExit(_MisoraTestBase):
    """MAP-004: Subprocess process-exit gate proving atexit hang is eliminated."""

    def test_daemon_pool_process_exits_cleanly(self):
        """Child prints WORKER_STARTED, cancels/destroys, prints READY_TO_EXIT, and exits < 2.0s."""
        script = textwrap.dedent("""\
            import gc
            import os
            import sys
            import tempfile
            import threading
            import time
            from pathlib import Path
            from unittest.mock import patch, MagicMock

            sys.path.insert(0, os.getcwd())
            import misora as misora_app
            import core.mtl_engine as mtl_engine

            _test_dir = Path(tempfile.mkdtemp(prefix="misora_exit_"))
            misora_app.CONFIG_PATH = _test_dir / "misora_config.json"

            started_ev = threading.Event()

            def _slow_translate(self_eng, text, config=None, xuat_cache=None, **kw):
                if not started_ev.is_set():
                    started_ev.set()
                    print("WORKER_STARTED", flush=True)
                time.sleep(10.0)
                return "translated"

            with patch.object(mtl_engine.MTLEngine, "translate", _slow_translate):
                app = misora_app.MisoraApp(restore_session=False)
                app.withdraw()
                app.update()
                doc = MagicMock()
                boxes = []
                for i in range(3):
                    b = MagicMock()
                    b.clean_text = f"テスト{i}"
                    b.segs = [MagicMock(text=f"テスト{i}")]
                    boxes.append(b)
                doc.boxes = boxes
                app.current_doc = doc
                app.current_file_path = _test_dir / "test.unity3d"
                app.open_documents = {app.current_file_path.resolve(): {"doc": doc}}
                if hasattr(app, "var_mtl_all_engine"):
                    app.var_mtl_all_engine.set("Google")
                app._mtl_drawer_cache.clear()
                app._on_mtl_all_script_translate_all()
                started_ev.wait(timeout=5.0)
                app._cancel_mtl_all_batch()
                app.destroy()
                gc.collect()
            print("READY_TO_EXIT", flush=True)
            sys.exit(0)
        """)
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False, dir=self._class_tmp_dir, encoding="utf-8"
        ) as f:
            f.write(script)
            script_path = f.name

        try:
            proc = subprocess.Popen(
                [sys.executable, "-B", script_path],
                cwd=str(MISORA_DIR),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            saw_started = False
            ready_time = None
            deadline = time.time() + 15.0
            while time.time() < deadline:
                line = proc.stdout.readline()
                if line:
                    s = line.strip()
                    if s == "WORKER_STARTED":
                        saw_started = True
                    elif s == "READY_TO_EXIT":
                        ready_time = time.time()
                        break
                elif proc.poll() is not None:
                    break

            if ready_time is None:
                proc.kill()
                out, err = proc.communicate(timeout=5.0)
                self.fail(f"Child did not emit READY_TO_EXIT within 15s (saw_started={saw_started}, out={out!r}, err={err!r})")

            try:
                rc = proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5.0)
                self.fail("Process did not exit within 2.0s after READY_TO_EXIT — atexit hang detected")
            exit_latency = time.time() - ready_time
            self.assertTrue(saw_started, "WORKER_STARTED sentinel was not observed")
            self.assertEqual(rc, 0, f"Child exited with non-zero code {rc}")
            self.assertLess(exit_latency, 2.0, f"Post-READY_TO_EXIT latency was {exit_latency:.2f}s")
        finally:
            for stream in (getattr(proc, "stdout", None), getattr(proc, "stderr", None)):
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
            try:
                os.unlink(script_path)
            except Exception:
                pass


class TestMAP006XuatCallbackRace(_MisoraTestBase):
    """MAP-006: ImportFromXUATDialog concurrent XUAT index reload callback race."""

    def test_superseded_reload_ready_invokes_both_callbacks(self):
        """Superseded reload (seq 1 -> seq 2 ready) invokes BOTH callbacks with latest index."""
        app = self._make_app()
        cb1_called = threading.Event()
        cb2_called = threading.Event()
        cb1_args = {}
        cb2_args = {}

        def cb1(idx, err):
            cb1_args["idx"] = idx
            cb1_args["err"] = err
            cb1_called.set()

        def cb2(idx, err):
            cb2_args["idx"] = idx
            cb2_args["err"] = err
            cb2_called.set()

        app._xuat_index_callbacks.append((1, cb1))
        app._xuat_index_callbacks.append((2, cb2))
        app._xuat_index_seq = 2

        mock_idx = MagicMock()
        app._xuat_index_queue.put(("xuat_index_ready", 2, mock_idx))
        app._poll_xuat_index_queue()

        self.assertTrue(cb1_called.is_set(), "Superseded callback (seq 1) was NOT invoked")
        self.assertTrue(cb2_called.is_set(), "Current callback (seq 2) was NOT invoked")
        self.assertIs(cb1_args.get("idx"), mock_idx)
        self.assertIs(cb2_args.get("idx"), mock_idx)
        self.assertIsNone(cb1_args.get("err"))
        self.assertIsNone(cb2_args.get("err"))

    def test_superseded_reload_error_invokes_both_callbacks(self):
        """Error completion ('xuat_index_error' on seq 2) invokes BOTH callbacks with error."""
        app = self._make_app()
        cb1_called = threading.Event()
        cb2_called = threading.Event()
        cb1_args = {}
        cb2_args = {}

        def cb1(idx, err):
            cb1_args["idx"] = idx
            cb1_args["err"] = err
            cb1_called.set()

        def cb2(idx, err):
            cb2_args["idx"] = idx
            cb2_args["err"] = err
            cb2_called.set()

        app._xuat_index_callbacks.append((1, cb1))
        app._xuat_index_callbacks.append((2, cb2))
        app._xuat_index_seq = 2

        app._xuat_index_queue.put(("xuat_index_error", 2, "Index failure"))
        app._poll_xuat_index_queue()

        self.assertTrue(cb1_called.is_set(), "Superseded callback (seq 1) was NOT invoked on error")
        self.assertTrue(cb2_called.is_set(), "Current callback (seq 2) was NOT invoked on error")
        self.assertEqual(cb1_args.get("err"), "Index failure")
        self.assertEqual(cb2_args.get("err"), "Index failure")


if __name__ == "__main__":
    unittest.main()
