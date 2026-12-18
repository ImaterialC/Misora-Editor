"""Headless regressions for BUGFIX-W2B (CON-08 / CON-13)."""

from __future__ import annotations

import json
import queue
import threading
import time
import unittest
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import misora
from core.mtl_engine import MTLConfig, MTLEngine
from core.story_ast import Record, StoryDocument
from core.xuat_index import CacheSnapshot, CacheSources, XuatIndex
from ui.mixins.mtl_drawer import MtlDrawerMixin


def _install_empty_discovery(app):
    """Drive the real cache gate before exercising the explicit provider worker."""
    app._xuat_index_seq = app._xuat_revision = 0
    app._xuat_loading = False
    app._cache_sources = CacheSources
    app._xuat_choices, app._mtl_all_errors, app._mtl_drawer_cards = {}, {}, {}
    app._on_mtl_all_script_translate_all = misora.MisoraApp._on_mtl_all_script_translate_all.__get__(app)

    def scan(on_ready, on_superseded):
        app._xuat_index_seq += 1
        app.xuat_entries = CacheSnapshot.build(CacheSources(), XuatIndex())
        on_ready(app.xuat_entries.game, None)
        return app._xuat_index_seq

    app._refresh_xuat_index_async = scan


class _FakeText:
    def __init__(self):
        self.parts = []

    def winfo_exists(self):
        return True

    def yview(self):
        return (0.0, 1.0)

    def yview_moveto(self, _fraction):
        pass

    def config(self, **_kwargs):
        pass

    def delete(self, *_args):
        self.parts.clear()

    def insert(self, _index, value, _tags=()):
        self.parts.append(str(value))

    def index(self, _index):
        return f"{1 + sum(part.count(chr(10)) for part in self.parts)}.0"


class _FakeLogger:
    def __init__(self):
        self.warnings = []
        self.exceptions = []
        self.infos = []

    def warning(self, category, message):
        self.warnings.append((category, message))

    def exception(self, message, exc=None):
        self.exceptions.append((message, exc))

    def info(self, category, message):
        self.infos.append((category, message))


class _FakeLabel:
    def __init__(self):
        self.config_calls = []

    def config(self, **kwargs):
        self.config_calls.append(kwargs)


class TestBugfixW2BMTLConcurrencyDrawer(unittest.TestCase):
    """No Tk root or Toplevel is created by this suite."""

    @staticmethod
    def _make_doc(count=2):
        records = [Record(cmd_id=0, cmd_name="title", args=["Test Story"])]
        for idx in range(count):
            records.append(Record(cmd_id=6, cmd_name="print", args=[f"Speaker{idx + 1}", f"Source text {idx + 1}"]))
        return StoryDocument(records)

    @staticmethod
    def _make_refresh_app():
        doc = TestBugfixW2BMTLConcurrencyDrawer._make_doc()
        selected_uid = misora._get_box_uid(doc.boxes[0])
        return SimpleNamespace(
            txt_mtl_all_list=_FakeText(),
            current_doc=doc,
            current_box_idx=0,
            var_mtl_all_engine=SimpleNamespace(get=lambda: "Google"),
            _mtl_all_selected_uid=selected_uid,
            _mtl_all_statuses={},
            _mtl_all_results={},
            _mtl_all_errors={},
            _mtl_drawer_cache={},
            _mtl_all_block_ranges=[],
            _mtl_all_ctx_key=lambda uid, eng: ("story.txt", 1, uid, eng),
            is_box_locked=lambda _idx: False,
            _load_mtl_all_scratchpad=Mock(),
        )

    def test_01_refresh_view_can_preserve_scratchpad_and_default_stays_compatible(self):
        app = self._make_refresh_app()
        MtlDrawerMixin._refresh_mtl_all_script_view(app, preserve_scroll=True, reload_scratchpad=False)
        app._load_mtl_all_scratchpad.assert_not_called()

        app = self._make_refresh_app()
        MtlDrawerMixin._refresh_mtl_all_script_view(app)
        app._load_mtl_all_scratchpad.assert_called_once_with()

    def test_02_background_all_script_completion_does_not_reload_selected_scratchpad(self):
        doc = self._make_doc()
        selected_uid = misora._get_box_uid(doc.boxes[0])
        background_uid = misora._get_box_uid(doc.boxes[1])
        file_path = str(Path("story.txt"))
        batch_gen = 7
        req_meta = (
            file_path,
            id(doc),
            background_uid,
            misora._hash_mtl_source(doc.boxes[1].clean_text),
            11,
            "Google",
            "all_script",
            batch_gen,
        )
        q = queue.Queue()
        q.put(("success", req_meta, "Background translation"))
        app = SimpleNamespace(
            _mtl_drawer_queue=q,
            _destroyed=False,
            winfo_exists=lambda: True,
            _mtl_batch_pending={batch_gen: 1},
            _mtl_single_pending=0,
            current_doc=doc,
            current_file_path=file_path,
            _mtl_all_batch_gen=batch_gen,
            _mtl_all_req_seqs={},
            _mtl_all_selected_uid=selected_uid,
            var_mtl_all_engine=SimpleNamespace(get=lambda: "Google"),
            _mtl_all_results={},
            _mtl_all_statuses={},
            _mtl_all_errors={},
            _mtl_drawer_cache_put=Mock(),
            _mtl_drawer_mode="all_script",
            _refresh_mtl_all_script_view=Mock(),
            _mtl_drawer_poll_id=None,
            _mtl_all_ctx_key=lambda uid, eng: (file_path, id(doc), uid, eng),
            open_documents={},
        )

        MtlDrawerMixin._poll_mtl_drawer_queue(app)

        app._refresh_mtl_all_script_view.assert_called_once_with(
            preserve_scroll=True,
            reload_scratchpad=False,
        )
        self.assertEqual(app._mtl_all_statuses[(file_path, id(doc), background_uid, "Google")], "ready")
        self.assertNotIn((file_path, id(doc), selected_uid, "Google"), app._mtl_all_results)

    def test_03_non_xuat_drawer_engine_forces_xuat_short_circuit_off(self):
        doc = self._make_doc(count=1)
        box = doc.boxes[0]
        captured = []
        app = SimpleNamespace(
            _get_mtl_drawer_active_box=lambda: (0, box),
            show_toast=Mock(),
            _mtl_drawer_cards={},
            _mtl_drawer_cache={},
            _mtl_drawer_req_seq=0,
            _mtl_drawer_latest_seq={},
            mtl_config=MTLConfig(active_engine="Google", use_xuat_cache=True),
            current_file_path=Path("story.txt"),
            current_doc=doc,
            _mtl_drawer_queue=queue.Queue(),
            _mtl_single_pending=0,
            xuat_entries={box.clean_text: "stale XUAT value"},
            _mtl_drawer_poll_id=None,
            winfo_exists=lambda: False,
        )

        with patch.object(misora, "translate_async", side_effect=lambda _text, cfg, **_kw: captured.append(cfg)):
            MtlDrawerMixin._dispatch_mtl_drawer_engine(app, "Google", bypass_cache=True)

        self.assertEqual(len(captured), 1)
        self.assertFalse(captured[0].use_xuat_cache)
        self.assertEqual(captured[0].active_engine, "Google")

    def test_03b_explicit_xuat_cache_card_keeps_xuat_lookup_enabled(self):
        doc = self._make_doc(count=1)
        box = doc.boxes[0]
        captured = []
        app = SimpleNamespace(
            _get_mtl_drawer_active_box=lambda: (0, box),
            show_toast=Mock(),
            _mtl_drawer_cards={},
            _mtl_drawer_cache={},
            _mtl_drawer_req_seq=0,
            _mtl_drawer_latest_seq={},
            mtl_config=MTLConfig(active_engine="Google", use_xuat_cache=False),
            current_file_path=Path("story.txt"),
            current_doc=doc,
            _mtl_drawer_queue=queue.Queue(),
            _mtl_single_pending=0,
            xuat_entries={box.clean_text: "cached XUAT value"},
            _mtl_drawer_poll_id=None,
            winfo_exists=lambda: False,
        )

        with patch.object(misora, "translate_async", side_effect=lambda _text, cfg, **_kw: captured.append(cfg)):
            MtlDrawerMixin._dispatch_mtl_drawer_engine(app, "XUAT Cache")

        self.assertEqual(len(captured), 1)
        self.assertTrue(captured[0].use_xuat_cache)

    def test_04_non_xuat_all_script_box_forces_xuat_short_circuit_off(self):
        doc = self._make_doc(count=1)
        box = doc.boxes[0]
        captured = []
        app = SimpleNamespace(
            is_box_locked=lambda _idx: False,
            _is_mtl_empty_or_punct=lambda text: not bool(text.strip()),
            _mtl_all_ctx_key=lambda uid, eng: ("story.txt", id(doc), uid, eng),
            _mtl_all_statuses={},
            _mtl_all_results={},
            _mtl_drawer_cache=OrderedDict(),
            _mtl_drawer_req_seq=0,
            _mtl_all_req_seqs={},
            mtl_config=MTLConfig(active_engine="Google", use_xuat_cache=True),
            current_file_path=Path("story.txt"),
            current_doc=doc,
            _mtl_drawer_queue=queue.Queue(),
            _mtl_single_pending=0,
            xuat_entries={box.clean_text: "stale XUAT value"},
            _mtl_drawer_poll_id=None,
            winfo_exists=lambda: False,
        )

        with patch.object(misora, "translate_async", side_effect=lambda _text, cfg, **_kw: captured.append(cfg)):
            started = MtlDrawerMixin._dispatch_mtl_all_box(app, 0, box, "Google", bypass_cache=True)

        self.assertTrue(started)
        self.assertEqual(len(captured), 1)
        self.assertFalse(captured[0].use_xuat_cache)

    def test_05_translate_all_uses_explicit_engine_and_does_not_xuat_short_circuit(self):
        doc = self._make_doc(count=1)
        captured = []
        dispatched = threading.Event()
        app = SimpleNamespace(
            current_doc=doc,
            current_file_path=Path("story.txt"),
            var_mtl_all_engine=SimpleNamespace(get=lambda: "Google"),
            _MTL_DRAWER_PAID_ENGINES=(),
            _cancel_mtl_all_batch=lambda: misora.MisoraApp._cancel_mtl_all_batch(app),
            _mtl_all_batch_gen=0,
            _mtl_batch_pending={},
            _mtl_all_batch_cancel=None,
            _mtl_all_executor=None,
            _mtl_single_pending=0,
            _mtl_drawer_poll_id=None,
            _mtl_drawer_queue=queue.Queue(),
            _mtl_drawer_mode="all_script",
            _mtl_drawer_cache=OrderedDict(),
            _mtl_all_results={},
            _mtl_all_statuses={},
            _mtl_all_req_seqs={},
            _mtl_drawer_req_seq=0,
            mtl_config=MTLConfig(active_engine="Google", use_xuat_cache=True, rate_limit_delay=0),
            xuat_entries={doc.boxes[0].clean_text: "stale XUAT value"},
            is_box_locked=lambda _idx: False,
            _is_mtl_empty_or_punct=lambda text: not bool(text.strip()),
            _mtl_all_ctx_key=lambda uid, eng: ("story.txt", id(doc), uid, eng),
            _refresh_mtl_all_script_view=Mock(),
            winfo_exists=lambda: False,
            logger=_FakeLogger(),
        )

        def fake_async(_text, cfg, *, out_queue, metadata, **_kwargs):
            captured.append(cfg)
            out_queue.put(("success", metadata, "fresh Google result"))
            dispatched.set()
            return None

        with patch.object(misora, "translate_async", side_effect=fake_async):
            _install_empty_discovery(app)
            misora.MisoraApp._on_mtl_all_script_translate_all(app)
            self.assertTrue(dispatched.wait(3.0), "batch worker did not dispatch the translation")

        self.assertEqual(len(captured), 1)
        self.assertFalse(captured[0].use_xuat_cache)
        self.assertEqual(captured[0].active_engine, "Google")
        self.assertEqual(len(app._mtl_drawer_queue.queue), 1)
        self.assertEqual(app._mtl_drawer_queue.queue[0][0], "success")

    def test_06_llm_null_content_is_treated_as_empty_translation(self):
        class _Response:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return json.dumps({"choices": [{"message": {"content": None}}]}).encode("utf-8")

        with patch("core.mtl_engine.urllib.request.urlopen", return_value=_Response()):
            result = MTLEngine(MTLConfig(active_engine="LLM / OpenAI"))._translate_llm(
                "source", MTLConfig(active_engine="LLM / OpenAI")
            )
        self.assertEqual(result, "")

    def test_07_xuat_cache_connection_test_accepts_the_loaded_dictionary(self):
        phrase = "こんにちは、騎士君！"
        engine = MTLEngine(MTLConfig(active_engine="XUAT Cache"))
        ok, message = engine.test_connection(
            MTLConfig(active_engine="XUAT Cache"),
            xuat_cache={phrase: "Hello, my knight!"},
        )
        self.assertTrue(ok, message)
        self.assertIn("Hello, my knight!", message)

        empty_ok, empty_message = engine.test_connection(MTLConfig(active_engine="XUAT Cache"), xuat_cache={})
        self.assertFalse(empty_ok)
        self.assertIn("empty or not loaded", empty_message)

    def test_08_cancel_resets_translating_statuses_and_refreshes_active_view(self):
        cached_key = ("story.txt", 1, 101, "Google")
        empty_key = ("story.txt", 1, 102, "Google")
        app = SimpleNamespace(
            _mtl_all_batch_gen=4,
            _mtl_batch_pending={4: 2},
            _mtl_all_batch_cancel=threading.Event(),
            _mtl_all_executor=None,
            _mtl_single_pending=0,
            _mtl_batch_pending_other={},
            _mtl_drawer_queue=queue.Queue(),
            _mtl_drawer_poll_id=None,
            _mtl_all_statuses={cached_key: "translating", empty_key: "translating"},
            _mtl_all_results={cached_key: "Cached translation", empty_key: ""},
            _mtl_drawer_mode="all_script",
            _refresh_mtl_all_script_view=Mock(),
        )

        misora.MisoraApp._cancel_mtl_all_batch(app)

        self.assertEqual(app._mtl_all_statuses[cached_key], "ready")
        self.assertEqual(app._mtl_all_statuses[empty_key], "empty")
        self.assertNotIn(4, app._mtl_batch_pending)
        app._refresh_mtl_all_script_view.assert_called_once_with(
            preserve_scroll=True,
            reload_scratchpad=False,
        )

    def test_09_box0_f8_guard_does_not_dispatch_box1_translation(self):
        doc = self._make_doc(count=1)
        app = SimpleNamespace(
            current_doc=doc,
            current_box_idx=0,
            is_box0_active=True,
            show_toast=Mock(),
            lbl_status=_FakeLabel(),
            mtl_config=MTLConfig(active_engine="Google"),
            current_file_path=Path("story.txt"),
            _mtl_queue=queue.Queue(),
            _mtl_pending=0,
            _mtl_request_seq=0,
            _latest_applied_mtl_seq={},
            is_box_locked=lambda _idx: False,
            winfo_exists=lambda: False,
            xuat_entries=None,
        )

        with patch.object(misora, "translate_async") as translate_async:
            misora.MisoraApp.on_translate_current_box(app)

        translate_async.assert_not_called()
        app.show_toast.assert_called_once()
        self.assertIn("Box 0", app.show_toast.call_args.args[0])
        self.assertTrue(app.lbl_status.config_calls)

    def test_10_ast_injection_failure_is_logged_and_queue_draining_continues(self):
        doc = self._make_doc(count=2)
        file_path = Path("story.txt")
        queue_obj = queue.Queue()
        for idx, box in enumerate(doc.boxes):
            queue_obj.put((
                "box_success",
                (str(file_path), id(doc), misora._get_box_uid(box), misora._hash_mtl_source(box.clean_text), idx + 1),
                f"Translated {idx + 1}",
                "Google",
            ))
        original_inject = doc.inject_box
        logger = _FakeLogger()
        app = SimpleNamespace(
            _mtl_poll_job=None,
            winfo_exists=lambda: True,
            _destroyed=False,
            _mtl_queue=queue_obj,
            _mtl_pending=2,
            current_doc=doc,
            current_file_path=file_path,
            _latest_applied_mtl_seq={},
            is_box_locked=lambda _idx: False,
            _flush_quick_edit_session=Mock(),
            undo_journal=SimpleNamespace(record=Mock()),
            _modified_boxes=set(),
            _modified_box_uids=set(),
            _track_modified_box_uid=lambda idx: None,
            _mark_document_dirty=Mock(),
            _dirty_state_changed=Mock(),
            _update_views=Mock(),
            show_toast=Mock(),
            lbl_status=_FakeLabel(),
            logger=logger,
            mtl_config=MTLConfig(active_engine="Google"),
        )

        calls = {"count": 0}

        def fail_first_injection(index, speaker, result):
            calls["count"] += 1
            if calls["count"] == 1:
                raise RuntimeError("broken AST projection")
            return original_inject(index, speaker, result)

        with patch.object(doc, "inject_box", side_effect=fail_first_injection):
            misora.MisoraApp._poll_mtl_queue(app)

        self.assertEqual(app._mtl_pending, 0)
        self.assertEqual(doc.boxes[1].clean_text, "Translated 2")
        self.assertEqual(len(logger.warnings), 1)
        self.assertIn("broken AST projection", logger.warnings[0][1])
        self.assertTrue(any("could not be applied" in call.args[0].lower() for call in app.show_toast.call_args_list))

    def test_11_batch_worker_exception_posts_error_instead_of_disappearing(self):
        doc = self._make_doc(count=1)
        app = SimpleNamespace(
            current_doc=doc,
            current_file_path=Path("story.txt"),
            var_mtl_all_engine=SimpleNamespace(get=lambda: "Google"),
            _MTL_DRAWER_PAID_ENGINES=(),
            _cancel_mtl_all_batch=lambda: misora.MisoraApp._cancel_mtl_all_batch(app),
            _mtl_all_batch_gen=0,
            _mtl_batch_pending={},
            _mtl_all_batch_cancel=None,
            _mtl_all_executor=None,
            _mtl_single_pending=0,
            _mtl_drawer_poll_id=None,
            _mtl_drawer_queue=queue.Queue(),
            _mtl_drawer_mode="all_script",
            _mtl_drawer_cache=OrderedDict(),
            _mtl_all_results={},
            _mtl_all_statuses={},
            _mtl_all_req_seqs={},
            _mtl_drawer_req_seq=0,
            mtl_config=MTLConfig(active_engine="Google", use_xuat_cache=True, rate_limit_delay=0),
            xuat_entries=None,
            is_box_locked=lambda _idx: False,
            _is_mtl_empty_or_punct=lambda text: not bool(text.strip()),
            _mtl_all_ctx_key=lambda uid, eng: ("story.txt", id(doc), uid, eng),
            _refresh_mtl_all_script_view=Mock(),
            winfo_exists=lambda: False,
            logger=_FakeLogger(),
        )

        with patch.object(misora, "translate_async", side_effect=RuntimeError("patched async crash")):
            _install_empty_discovery(app)
            misora.MisoraApp._on_mtl_all_script_translate_all(app)
            deadline = time.monotonic() + 3.0
            message = None
            while time.monotonic() < deadline:
                try:
                    message = app._mtl_drawer_queue.get(timeout=0.05)
                    break
                except queue.Empty:
                    continue

        self.assertIsNotNone(message, "worker exception was swallowed instead of being queued")
        self.assertEqual(message[0], "error")
        self.assertIn("patched async crash", message[2])

    def test_12_per_engine_refresh_isolation_and_header_pack_order(self):
        import ast

        # Per-engine refresh bypasses _refresh_xuat_index_async and leaves sibling cards untouched.
        dispatched = []
        app = SimpleNamespace(
            _dispatch_mtl_drawer_engine=lambda eng, bypass_cache=False, bypass_xuat_gate=False: dispatched.append(
                (eng, bypass_cache, bypass_xuat_gate)
            ),
            _refresh_xuat_index_async=Mock(side_effect=AssertionError("must not rescan XUAT")),
            _mtl_drawer_cards={"DeepL": {"provider_text": "keep", "lbl_status": _FakeLabel()}},
        )
        MtlDrawerMixin._on_mtl_drawer_refresh_engine(app, "Google")
        self.assertEqual(dispatched, [("Google", True, True)])
        self.assertEqual(app._mtl_drawer_cards["DeepL"]["provider_text"], "keep")
        app._refresh_xuat_index_async.assert_not_called()

        # Verify card header pack order (btn_refresh/btn_globe right-packed before lbl_status width=1)
        # and dedicated _mtl_refresh_bar row in ui/mixins/mtl_drawer.py.
        src = (Path(__file__).resolve().parents[1] / "ui" / "mixins" / "mtl_drawer.py").read_text(encoding="utf-8")
        self.assertIn("self._mtl_refresh_bar = refresh_bar", src)
        tree = ast.parse(src)
        rebuild_src = next(
            ast.get_source_segment(src, n)
            for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "_rebuild_mtl_drawer_cards"
        )
        pos_refresh = rebuild_src.find("btn_refresh.pack(")
        pos_globe = rebuild_src.find("btn_globe.pack(")
        pos_status = rebuild_src.find("lbl_status.pack(")
        self.assertGreater(pos_refresh, 0)
        self.assertGreater(pos_globe, pos_refresh)
        self.assertGreater(pos_status, pos_globe)
        self.assertIn("width=1", rebuild_src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
