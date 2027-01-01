"""PA-05b offline MTL contracts; all tests are display-free and use local fixtures."""
from __future__ import annotations

import http.server
import inspect
import json
import os
from pathlib import Path
import queue
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core.mtl_engine import MTLConfig, MTLEngine, TagMasker
from core.mtl_plugins import OFFLINE_ENGINES, OfflinePluginRuntime, canonical_atlas_identity, scrub_secrets
from core.mtl_plugins import atlas_plugin, atlas_supervisor, custom_http_plugin, http_transport, sugoi_plugin

ROOT = Path(__file__).resolve().parents[1]


def _trusted_sugoi(url="http://127.0.0.1:1"):
    cfg = MTLConfig(active_engine="Local / Sugoi", use_xuat_cache=False,
                    local_mtl_url=url, local_mtl_trusted=True, local_mtl_trusted_url=url)
    return cfg, OfflinePluginRuntime(cfg)


class _Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class _Handler(http.server.BaseHTTPRequestHandler):
    response = b'{"translation":"ok"}'
    status = 200
    last = None
    def do_POST(self):
        type(self).last = (self.path, self.headers, self.rfile.read(int(self.headers.get("Content-Length", 0))))
        self.send_response(type(self).status)
        self.end_headers()
        self.wfile.write(type(self).response)
    def log_message(self, *_args):
        pass


class TestSugoiResponseFormatting(unittest.TestCase):
    def test_response_values_and_invalid_output(self):
        self.assertEqual(sugoi_plugin._parse_sugoi_response(b'{"error":false,"translation":"ok"}'), "ok")
        for raw in (b'{"error":0,"translation":"ok"}', b"", b"  ", b"<html>error</html>", b'{"translation":" "}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                sugoi_plugin._parse_sugoi_response(raw)


class TestRegistryAndFailClosedRouting(unittest.TestCase):
    def test_static_registry_and_no_module_scope_misora_import(self):
        self.assertEqual(
            OFFLINE_ENGINES,
            ("Local / Sugoi", "Custom Offline HTTP", "ATLAS V14 (32-bit Bridge)", "Custom Offline CLI"),
        )
        for path in (ROOT / "core/mtl_plugins").glob("*.py"):
            source = path.read_text(encoding="utf-8-sig")
            self.assertNotRegex(source, r"(?m)^\s*(?:import\s+misora(?:\s|$)|from\s+misora\s+import\b)")

    def test_malformed_and_unknown_active_engine_remains_fail_closed(self):
        for value in (None, 1, "", "Unknown provider"):
            cfg = MTLConfig.from_dict({"active_engine": value, "use_xuat_cache": False})
            with self.subTest(value=value), patch("urllib.request.urlopen") as online:
                with self.assertRaises(ValueError):
                    MTLEngine(cfg).translate("test")
                self.assertFalse(MTLEngine(cfg).test_connection()[0])
                online.assert_not_called()

    def test_offline_without_runtime_and_selected_engine_never_falls_back_online(self):
        for engine in OFFLINE_ENGINES:
            cfg = MTLConfig(active_engine=engine, use_xuat_cache=False,
                            atlas_python32_path="x", atlas_dll_dir="y")
            with self.subTest(engine=engine), patch("urllib.request.urlopen") as online:
                with self.assertRaises(ValueError):
                    MTLEngine(cfg).translate("hello")
                self.assertFalse(MTLEngine(cfg).test_connection()[0])
                online.assert_not_called()

    def test_xuat_enabled_without_complete_snapshot_does_not_bypass_to_provider(self):
        cfg = MTLConfig(active_engine="Google", use_xuat_cache=True)
        engine = MTLEngine(cfg)
        with patch.object(engine, "_translate_google") as online:
            with self.assertRaisesRegex(ValueError, "XUAT discovery incomplete"):
                engine.translate("unmatched", xuat_cache=None)
            online.assert_not_called()

    def test_static_imports_are_lazy(self):
        source = (ROOT / "core/mtl_plugins/__init__.py").read_text(encoding="utf-8-sig")
        self.assertIn("def get_offline_plugin", source)
        self.assertIn("from core.mtl_plugins.atlas_plugin import translate", source)


class TestConsentAndPersistence(unittest.TestCase):
    def test_s1_defaults_runtime_requirement_and_identity_binding(self):
        cfg = MTLConfig(active_engine="Local / Sugoi", use_xuat_cache=False)
        runtime = OfflinePluginRuntime(atlas_supervisor=Mock())
        self.assertFalse(cfg.local_mtl_trusted)
        self.assertFalse(cfg.custom_offline_http_trusted)
        self.assertFalse(cfg.atlas_trusted)
        with self.assertRaisesRegex(ValueError, "runtime"):
            sugoi_plugin.translate("x", cfg, plugin_runtime=None)
        trusted, runtime = _trusted_sugoi()
        runtime.require_consent("Local / Sugoi", trusted)
        trusted.local_mtl_url = "http://127.0.0.1:2"
        with self.assertRaisesRegex(ValueError, "consent"):
            runtime.require_consent("Local / Sugoi", trusted)

    def test_revocation_blocks_queued_and_warm_atlas_calls(self):
        supervisor = Mock()
        cfg = MTLConfig(atlas_python32_path="C:/py32/python.exe", atlas_dll_dir="C:/atlas",
                        atlas_trusted=True)
        cfg.atlas_trusted_identity = canonical_atlas_identity(cfg.atlas_python32_path, cfg.atlas_dll_dir)
        runtime = OfflinePluginRuntime(cfg, atlas_supervisor=supervisor)
        runtime.require_consent("ATLAS V14 (32-bit Bridge)", cfg)
        cfg.atlas_trusted = False
        runtime.sync_from_config(cfg)
        supervisor.stop_worker.assert_called_once()
        with self.assertRaisesRegex(ValueError, "consent"):
            runtime.require_consent("ATLAS V14 (32-bit Bridge)", cfg)

    def test_dpapi_token_rejected_before_http_io(self):
        cfg = MTLConfig(custom_offline_http_url="http://127.0.0.1:1", custom_offline_http_trusted=True,
                        custom_offline_http_trusted_url="http://127.0.0.1:1",
                        custom_offline_http_token="dpapi:opaque")
        runtime = OfflinePluginRuntime(cfg, atlas_supervisor=Mock())
        with patch.object(custom_http_plugin, "post_offline_raw") as post:
            with self.assertRaisesRegex(ValueError, "DPAPI"):
                custom_http_plugin.translate("hi", cfg, plugin_runtime=runtime)
            post.assert_not_called()

    def test_save_false_rolls_back_mtl_config(self):
        from ui.dialogs import mtl as mtl_dialog
        previous = MTLConfig(active_engine="Google")
        draft = MTLConfig(active_engine="Local / Sugoi")
        class Dialog:
            app = SimpleNamespace(mtl_config=previous, _save_user_prefs=lambda **_kw: False,
                                  theme={},)
            lbl_tst_result = SimpleNamespace(config=lambda **_kw: None)
            def _get_draft_config(self): return draft
        self.assertFalse(mtl_dialog.MTLSettingsDialog._commit_save(Dialog(), close_after=False))
        self.assertIs(Dialog.app.mtl_config, previous)

    def test_apply_invalidates_inflight_connection_test_and_stale_reply(self):
        from ui.dialogs.mtl import MTLSettingsDialog
        previous = MTLConfig(active_engine="Google", use_xuat_cache=False)
        draft = MTLConfig.from_dict(previous.to_dict())
        cancelled = threading.Event(); cancelled_calls = []
        class Harness(SimpleNamespace):
            def _get_draft_config(self): return draft
            def after_cancel(self, job): cancelled_calls.append(job)
            def _sync_test_button_state(self): pass
            def _test_gate_reason(self): return None
        app = SimpleNamespace(mtl_config=previous, theme={}, show_toast=lambda *_: None,
                              _save_user_prefs=lambda **_kw: True)
        h = Harness(app=app, _saved_snapshot_cfg=previous, _test_cancel_event=cancelled,
                    _test_seq=7, _poll_job="after#9", _preserved_deepl_dpapi="", _deepl_unresolved=False,
                    _preserved_llm_dpapi="", _llm_unresolved=False, _preserved_custom_dpapi="",
                    _custom_unresolved=False, _custom_token_cleared=False,
                    lbl_tst_result=SimpleNamespace(config=lambda **_kw: None))
        h._cancel_in_flight_test = lambda: MTLSettingsDialog._cancel_in_flight_test(h)
        self.assertTrue(MTLSettingsDialog._commit_save(h, close_after=False))
        self.assertTrue(cancelled.is_set())
        self.assertEqual(h._test_seq, 8)
        self.assertIsNone(h._poll_job)
        self.assertEqual(cancelled_calls, ["after#9"])

        stale_queue = queue.Queue(); stale_queue.put(("test_result", 7, True, "old result"))
        button = SimpleNamespace(cget=lambda _k: "normal")
        poll = SimpleNamespace(worker_queue=stale_queue, _test_seq=8, _poll_job=None, _closed=False,
                               winfo_exists=lambda: True, btn_tst=button, _test_gate_reason=lambda: None)
        MTLSettingsDialog._poll_worker_queue(poll)
        self.assertTrue(stale_queue.empty())

    def test_apply_then_clear_replaced_dpapi_values_persists_empty(self):
        from ui.dialogs.mtl import MTLSettingsDialog
        fields = ("custom_offline_http_token", "deepl_api_key", "llm_api_key")
        for field in fields:
            with self.subTest(field=field):
                previous = MTLConfig(active_engine="Google", use_xuat_cache=False)
                setattr(previous, field, "dpapi:unreadable-old")
                replacement = MTLConfig(active_engine="Google", use_xuat_cache=False)
                setattr(replacement, field, "new-secret")
                cleared = MTLConfig.from_dict(replacement.to_dict()); setattr(cleared, field, "")
                drafts = iter((replacement, cleared)); snapshots = []
                def save(mtl_config_override):
                    snapshots.append((getattr(mtl_config_override, field),
                                      mtl_config_override.to_dict(secure=True)[field]))
                    return True
                app = SimpleNamespace(mtl_config=previous, theme={}, show_toast=lambda *_: None,
                                      _save_user_prefs=save)
                class Harness(SimpleNamespace):
                    def _get_draft_config(self): return next(drafts)
                    def _sync_test_button_state(self): pass
                    def _test_gate_reason(self): return None
                    def after_cancel(self, _job): pass
                h = Harness(app=app, _saved_snapshot_cfg=previous, _test_cancel_event=None,
                            _test_seq=0, _poll_job=None, _preserved_deepl_dpapi="dpapi:unreadable-old",
                            _deepl_unresolved=True, _preserved_llm_dpapi="dpapi:unreadable-old",
                            _llm_unresolved=True, _preserved_custom_dpapi="dpapi:unreadable-old",
                            _custom_unresolved=True, _custom_token_cleared=False,
                            lbl_tst_result=SimpleNamespace(config=lambda **_kw: None))
                h._cancel_in_flight_test = lambda: MTLSettingsDialog._cancel_in_flight_test(h)
                self.assertTrue(MTLSettingsDialog._commit_save(h, close_after=False))
                preserved_attr, unresolved_attr = {
                    "deepl_api_key": ("_preserved_deepl_dpapi", "_deepl_unresolved"),
                    "llm_api_key": ("_preserved_llm_dpapi", "_llm_unresolved"),
                    "custom_offline_http_token": ("_preserved_custom_dpapi", "_custom_unresolved"),
                }[field]
                self.assertEqual(getattr(h, preserved_attr), "")
                self.assertFalse(getattr(h, unresolved_attr))
                self.assertTrue(MTLSettingsDialog._commit_save(h, close_after=False))
                self.assertEqual(len(snapshots), 2)
                live_values = [live for live, _persisted in snapshots]
                persisted_values = [persisted for _live, persisted in snapshots]
                self.assertEqual(live_values, ["new-secret", ""])
                self.assertNotIn("dpapi:unreadable-old", persisted_values)
                self.assertEqual(persisted_values[1], "")
                if sys.platform == "win32":
                    self.assertTrue(persisted_values[0].startswith("dpapi:"))
                elif field == "custom_offline_http_token":
                    self.assertEqual(persisted_values[0], "")
                else:
                    self.assertEqual(persisted_values[0], "new-secret")

    def test_noop_and_timeout_only_apply_do_not_bump_provider_revision(self):
        from ui.dialogs.mtl import MTLSettingsDialog
        previous = MTLConfig(active_engine="Google", use_xuat_cache=False, timeout_sec=12)
        draft = MTLConfig.from_dict(previous.to_dict()); draft.timeout_sec = 21
        app = SimpleNamespace(mtl_config=previous, _mtl_provider_rev=4, theme={},
                              show_toast=lambda *_: None, _save_user_prefs=lambda **_kw: True)
        class Harness(SimpleNamespace):
            def _get_draft_config(self): return draft
            def _sync_test_button_state(self): pass
            def _test_gate_reason(self): return None
            def after_cancel(self, _job): pass
        h = Harness(app=app, _saved_snapshot_cfg=previous, _test_cancel_event=None, _test_seq=0,
                    _poll_job=None, _preserved_deepl_dpapi="", _deepl_unresolved=False,
                    _preserved_llm_dpapi="", _llm_unresolved=False, _preserved_custom_dpapi="",
                    _custom_unresolved=False, _custom_token_cleared=False,
                    lbl_tst_result=SimpleNamespace(config=lambda **_kw: None))
        h._cancel_in_flight_test = lambda: MTLSettingsDialog._cancel_in_flight_test(h)
        self.assertTrue(MTLSettingsDialog._commit_save(h, close_after=False))
        self.assertEqual(app._mtl_provider_rev, 4)

    def test_localhost_migration_only_occurs_in_load_path(self):
        from misora import MisoraApp
        self.assertEqual(MisoraApp._migrate_legacy_localhost_url("http://localhost:14366/a"),
                         "http://127.0.0.1:14366/a")
        self.assertEqual(MTLConfig.from_dict({"local_mtl_url": "http://localhost:14366"}).local_mtl_url,
                         "http://localhost:14366")
        source = inspect.getsource(MisoraApp._load_user_prefs)
        kernel_source = (Path(__file__).resolve().parent.parent / "ui" / "kernels" / "lifecycle_prefs_kernel.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("_migrate_legacy_localhost_url", kernel_source)
        self.assertIn("lifecycle_prefs_kernel._load_user_prefs(self)", source)

    @unittest.skipUnless(sys.platform == "win32", "DPAPI persistence is Windows-only")
    def test_secure_token_persistence_uses_dpapi_prefix(self):
        cfg = MTLConfig(custom_offline_http_token="test-token")
        self.assertTrue(cfg.to_dict(secure=True)["custom_offline_http_token"].startswith("dpapi:"))

    @unittest.skipIf(sys.platform == "win32", "non-Windows persistence is session-only")
    def test_non_windows_token_is_not_persisted(self):
        self.assertEqual(MTLConfig(custom_offline_http_token="secret").to_dict(secure=True)["custom_offline_http_token"], "")


class TestLoopbackTransport(unittest.TestCase):
    def test_url_rejections_happen_before_urlsplit(self):
        bad = (" http://127.0.0.1", "http://127.0.0.1/a b", "http://127.0.0.1\\x", "http://127.0.0.1/#x",
               "http://u@127.0.0.1", "http://@127.0.0.1", "http://[::1%lo]/", "http://127.0.0.1:0",
               "http://localhost", "http://x.localhost", "http://8.8.8.8", "http://0.0.0.0")
        for url in bad:
            with self.subTest(url=url), patch.object(http_transport.urllib.parse, "urlsplit", side_effect=AssertionError("urlsplit reached")):
                with self.assertRaises(ValueError):
                    http_transport.validate_offline_loopback_url(url)

    def test_loopback_ranges_and_ipv6_acceptance(self):
        for url in ("http://127.0.0.1", "http://127.255.255.254:8080", "http://[::1]:8080"):
            self.assertEqual(http_transport.validate_offline_loopback_url(url), url)

    def test_proxy_bypass_redirect_refusal_and_response_cap(self):
        server = _Server(("127.0.0.1", 0), _Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        self.addCleanup(thread.join); self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}/"
        with patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9"}):
            with patch.object(http_transport.urllib.request, "build_opener", wraps=http_transport.urllib.request.build_opener) as build:
                _Handler.status = 200; _Handler.response = b"ok"
                self.assertEqual(http_transport.post_offline_raw(url, b"x"), b"ok")
                self.assertTrue(any(isinstance(c.args[0], http_transport.urllib.request.ProxyHandler) and c.args[0].proxies == {}
                                    for c in build.call_args_list))
                _Handler.status = 302; _Handler.response = b""
                with self.assertRaisesRegex(ValueError, "redirect"):
                    http_transport.post_offline_raw(url, b"x")
                _Handler.status = 200; _Handler.response = b"12345"
                with self.assertRaisesRegex(ValueError, "byte limit"):
                    http_transport.post_offline_raw(url, b"x", max_response_bytes=4)

    def test_custom_frozen_json_schema_and_sugoi_wire_compatibility(self):
        server = _Server(("127.0.0.1", 0), _Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        self.addCleanup(thread.join); self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        cfg = MTLConfig(custom_offline_http_url=base, custom_offline_http_trusted=True,
                        custom_offline_http_trusted_url=base, src_lang="ja", tgt_lang="en",
                        use_xuat_cache=False)
        runtime = OfflinePluginRuntime(cfg, atlas_supervisor=Mock())
        _Handler.status = 200; _Handler.response = b'{"translation":"translated"}'
        self.assertEqual(custom_http_plugin.translate("日本語", cfg, plugin_runtime=runtime), "translated")
        body = json.loads(_Handler.last[2].decode("utf-8"))
        self.assertEqual(body, {"text": "日本語", "source": "ja", "target": "en"})
        self.assertEqual(set(body), {"text", "source", "target"})
        cfg.active_engine = "Local / Sugoi"; cfg.local_mtl_url = base
        cfg.local_mtl_trusted = True; cfg.local_mtl_trusted_url = base
        runtime.sync_from_config(cfg)
        _Handler.response = b"plain Sugoi text"
        self.assertEqual(sugoi_plugin.translate("hi", cfg, plugin_runtime=runtime), "plain Sugoi text")
        _Handler.response = b'{"translatedText":"Libre result"}'
        self.assertEqual(sugoi_plugin.translate("hi", cfg, plugin_runtime=runtime), "Libre result")
        _Handler.status = 503; _Handler.response = b'{"error":"unavailable"}'
        with self.assertRaises(ValueError): sugoi_plugin.translate("hi", cfg, plugin_runtime=runtime)
        _Handler.status = 200; _Handler.response = b'{"error":"bad request"}'
        with self.assertRaises(ValueError):
            # LibreTranslate shape is explicit; error-shaped JSON cannot become successful source text.
            sugoi_plugin.translate("hi", cfg, plugin_runtime=runtime)

    def test_slow_drip_total_deadline_and_transport_hygiene(self):
        started = threading.Event()
        class SlowHandler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                self.send_response(200); self.send_header("Content-Length", "8"); self.end_headers()
                try:
                    for b in b"12345678":
                        self.wfile.write(bytes((b,))); self.wfile.flush(); started.set(); time.sleep(.22)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError): pass
            def log_message(self, *_args): pass
        server = _Server(("127.0.0.1", 0), SlowHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        self.addCleanup(thread.join); self.addCleanup(server.shutdown)
        begin = time.monotonic()
        with self.assertRaises(TimeoutError):
            http_transport.post_offline_raw(f"http://127.0.0.1:{server.server_port}/", b"x", timeout_sec=.6)
        elapsed = time.monotonic() - begin
        self.assertTrue(started.is_set())
        self.assertLess(elapsed, 1.2, f"slow-drip exceeded bounded total budget: {elapsed:.3f}s")

        fp = Mock(); handler = http_transport._RejectRedirectHandler()
        with self.assertRaisesRegex(ValueError, "redirect"):
            handler.http_error_302(None, fp, 302, "Found", {})
        fp.close.assert_called_once()

        cancelled = threading.Event()
        class Response:
            def __enter__(self): return self
            def __exit__(self, *_): return False
            def geturl(self): return "http://127.0.0.1/"
            def read1(self, _n): cancelled.set(); return b"x"
        opener = SimpleNamespace(open=Mock(return_value=Response()))
        with patch.object(http_transport.urllib.request, "build_opener", return_value=opener):
            with self.assertRaises(http_transport.RequestCancelledError):
                http_transport.post_offline_raw("http://127.0.0.1/", b"x", cancel_event=cancelled)

    def test_consent_is_rechecked_before_open_and_raw_adapter_urls_rejected(self):
        opener = SimpleNamespace(open=Mock())
        with patch.object(http_transport.urllib.request, "build_opener", return_value=opener):
            with self.assertRaisesRegex(ValueError, "revoked"):
                http_transport.post_offline_raw(
                    "http://127.0.0.1/", b"x",
                    consent_checker=lambda: (_ for _ in ()).throw(ValueError("revoked")),
                )
        opener.open.assert_not_called()
        for module, url_field in ((sugoi_plugin, "local_mtl_url"), (custom_http_plugin, "custom_offline_http_url")):
            for raw in (" http://127.0.0.1:9", "http://127.0.0.1:9 "):
                cfg = MTLConfig(**{url_field: raw, "local_mtl_trusted": True, "custom_offline_http_trusted": True})
                runtime = OfflinePluginRuntime(cfg, atlas_supervisor=Mock())
                with self.subTest(adapter=module.__name__, raw=raw), self.assertRaisesRegex(ValueError, "whitespace"):
                    module.translate("x", cfg, plugin_runtime=runtime)

    def test_custom_http_error_field_scrubs_token_even_with_translation(self):
        cfg = MTLConfig(custom_offline_http_url="http://127.0.0.1:1", custom_offline_http_trusted=True,
                        custom_offline_http_trusted_url="http://127.0.0.1:1", custom_offline_http_token="topsecret")
        runtime = OfflinePluginRuntime(cfg, atlas_supervisor=Mock())
        with patch.object(custom_http_plugin, "post_offline_raw", return_value=b'{"translation":"ok","error":"bad topsecret"}'):
            with self.assertRaises(ValueError) as caught:
                custom_http_plugin.translate("x", cfg, plugin_runtime=runtime)
        self.assertIn("[REDACTED]", str(caught.exception))
        self.assertNotIn("topsecret", str(caught.exception))


def _fake_spawner(mode="echo", pid_path=None):
    code = r'''import json,sys,time,subprocess,os
mode=sys.argv[1]
child_file=sys.argv[2] if len(sys.argv)>2 else ""
if mode=="grandchild":
 p=subprocess.Popen([sys.executable,"-I","-B","-c","import time; time.sleep(60)"])
 open(child_file,"w").write(str(p.pid))
for line in sys.stdin:
 try: q=json.loads(line)
 except Exception: continue
 rid=q.get("id")
 if mode=="badversion": r={"v":99,"id":rid,"ok":True,"text":"x"}
 elif mode=="badid": r={"v":1,"id":rid+1,"ok":True,"text":"x"}
 elif mode=="oversize": sys.stdout.write("x"*131073+"\\n");sys.stdout.flush();break
 elif q.get("op")=="translate": r={"v":1,"id":rid,"ok":True,"text":q.get("text","")}
 else: r={"v":1,"id":rid,"ok":True,"engine":"fake"}
 print(json.dumps(r),flush=True)
'''
    args = [mode] + ([str(pid_path)] if pid_path else [])
    proc = subprocess.Popen([sys.executable, "-I", "-B", "-u", "-c", code, *args],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
    return atlas_supervisor._WorkerHandle(generation=1, identity="fake", stdin_file=proc.stdin,
        stdout_file=proc.stdout, stderr_file=proc.stderr, kill_fn=lambda: (proc.kill(), proc.wait(timeout=3)))


class _ProtocolWorker:
    """In-memory NDJSON worker for deterministic supervisor lifecycle tests."""
    identity = atlas_supervisor.canonical_atlas_identity("p", "d")
    def __init__(self, *, on_op=None, fail=None):
        self.frame_queue = queue.Queue()
        self.terminated = threading.Event()
        self.on_op = on_op
        self.fail = fail
        self.application_error = fail == "application"
        self.pending = b""
        self.stdin_file = self
    def write(self, data):
        if self.fail == "write" and json.loads(data).get("op") == "translate":
            raise BrokenPipeError("closed")
        self.pending = data
        return len(data)
    def flush(self):
        if self.fail == "flush" and json.loads(self.pending).get("op") == "translate":
            raise OSError("flush failed")
        request = json.loads(self.pending)
        op = request.get("op")
        if self.on_op is not None: self.on_op(op)
        if op == "translate" and self.fail == "json":
            self.frame_queue.put(("frame", b"{")); return
        if op == "translate" and self.fail == "unicode":
            self.frame_queue.put(("frame", b"\xff")); return
        if op == "translate" and self.application_error:
            response = {"v": 1, "id": request["id"], "ok": False, "error": "application failure"}
        else:
            response = {"v": 1, "id": request["id"], "ok": True,
                        "text": request.get("text", ""), "engine": "fake"}
        self.frame_queue.put(("frame", json.dumps(response).encode("utf-8")))
    def get_stderr_tail(self): return ""
    def terminate(self): self.terminated.set()


class TestAtlasSupervisorAndAdapter(unittest.TestCase):
    def test_fake_ndjson_worker_protocol_correlation_and_oversize(self):
        sup = atlas_supervisor.AtlasSupervisor(spawner=lambda *_: _fake_spawner())
        self.addCleanup(sup.shutdown)
        self.assertEqual(sup.translate_span("hello", python32_path="py", dll_dir="dll"), "hello")
        for mode, phrase in (("badversion", "protocol"), ("badid", "mismatch"), ("oversize", "128 KiB")):
            sup.stop_worker()
            sup._spawner = lambda *_, _m=mode: _fake_spawner(_m)
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, phrase):
                sup.translate_span("x", python32_path="py", dll_dir="dll")

    def test_bounded_stderr_scrubs_secrets_and_keeps_diagnostics(self):
        import io
        worker = atlas_supervisor._WorkerHandle(generation=1, identity="x", stdin_file=io.BytesIO(),
            stdout_file=io.BytesIO(), stderr_file=io.BytesIO(b"diagnostic Bearer abcdefgh DeepL-Auth-Key secretkey dpapi:AAAA configured-token"), kill_fn=lambda: None)
        worker._read_stderr_loop()
        tail = worker.get_stderr_tail()
        for word in ("diagnostic", "Bearer", "DeepL-Auth-Key", "[REDACTED_DPAPI]"):
            self.assertIn(word, tail)
        for secret in ("abcdefgh", "secretkey", "AAAA"):
            self.assertNotIn(secret, tail)
        self.assertIn("[REDACTED]", scrub_secrets("value configured-token", ("configured-token",)))

    def test_stderr_tail_is_continuously_bounded(self):
        import io
        worker = atlas_supervisor._WorkerHandle(generation=1, identity="x", stdin_file=io.BytesIO(),
            stdout_file=io.BytesIO(), stderr_file=io.BytesIO(("d" * 1000 + "\n").encode() * 80), kill_fn=lambda: None)
        worker._read_stderr_loop()
        self.assertLessEqual(len(worker.get_stderr_tail().encode("utf-8")), atlas_supervisor.MAX_STDERR_BYTES)

    def test_reparse_component_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "python.exe"
            with patch.object(atlas_supervisor, "_is_reparse_point", side_effect=lambda p: Path(p) == Path(d)):
                with self.assertRaisesRegex(ValueError, "reparse point"):
                    atlas_supervisor.validate_no_reparse_points(path, "test executable")

    def test_tier1_queued_cancel_does_not_kill_but_tier2_kills_generation(self):
        sup = atlas_supervisor.AtlasSupervisor(spawner=lambda *_: _fake_spawner())
        self.addCleanup(sup.shutdown)
        worker = Mock(); sup._worker = worker; sup._busy = True
        cancel = threading.Event(); cancel.set()
        with self.assertRaises(atlas_supervisor.RequestCancelledError):
            sup.translate_span("x", python32_path="p", dll_dir="d", cancel_event=cancel)
        worker.terminate.assert_not_called()
        with sup._cond:
            sup._busy = False
            sup._cond.notify_all()
        # A cancelled in-flight response is a tier-2 cancellation and discards the worker generation.
        event = threading.Event()
        blocker = threading.Event()
        class Slow:
            identity = atlas_supervisor.canonical_atlas_identity("p", "d")
            def __init__(self): self.frame_queue = queue.Queue(); self.stdin_file = SimpleNamespace(write=lambda b: None, flush=lambda: None)
            def get_stderr_tail(self): return ""
            def terminate(self): blocker.set()
        slow = Slow()
        sup._spawner = lambda *_: slow
        def cancel_later(): time.sleep(.12); event.set()
        t = threading.Thread(target=cancel_later); t.start()
        with self.assertRaises(atlas_supervisor.RequestCancelledError):
            sup.translate_span("x", python32_path="p", dll_dir="d", cancel_event=event)
        t.join(1); self.assertTrue(blocker.is_set()); self.assertIsNone(sup._worker)

    def test_idle_timer_generation_guard(self):
        sup = atlas_supervisor.AtlasSupervisor(spawner=lambda *_: _fake_spawner(), idle_timeout_sec=1)
        self.addCleanup(sup.shutdown)
        old = Mock(); sup._worker = old; sup._generation = 4; sup._idle_seq = 2
        sup._on_idle_timeout(3, 2); old.terminate.assert_not_called()
        sup._on_idle_timeout(4, 1); old.terminate.assert_not_called()

    def test_idle_timeout_uses_guarded_generation_after_deadline(self):
        sup = atlas_supervisor.AtlasSupervisor(spawner=lambda *_: _fake_spawner(), idle_timeout_sec=1)
        self.addCleanup(sup.shutdown)
        worker = Mock(); sup._worker = worker; sup._generation = 6; sup._idle_seq = 7
        sup._on_idle_timeout(6, 7)
        worker.terminate.assert_called_once()
        self.assertIsNone(sup._worker)

    def test_spawn_races_with_stop_shutdown_and_consent_revocation(self):
        for action in ("stop", "shutdown", "revoke"):
            with self.subTest(action=action):
                entered = threading.Event(); release = threading.Event(); dispatched = []
                worker = _ProtocolWorker(on_op=dispatched.append)
                def spawner(*_args):
                    entered.set()
                    if not release.wait(2): raise TimeoutError("spawner barrier timeout")
                    return worker
                sup = atlas_supervisor.AtlasSupervisor(spawner=spawner)
                cfg = MTLConfig(atlas_python32_path="p", atlas_dll_dir="d", atlas_trusted=True)
                cfg.atlas_trusted_identity = canonical_atlas_identity("p", "d")
                runtime = OfflinePluginRuntime(cfg, atlas_supervisor=sup)
                runtime.require_consent("ATLAS V14 (32-bit Bridge)", cfg)
                errors = []
                def call():
                    try:
                        sup.translate_span("x", python32_path="p", dll_dir="d", consent_checker=lambda: runtime.require_consent("ATLAS V14 (32-bit Bridge)", cfg))
                    except Exception as exc: errors.append(exc)
                t = threading.Thread(target=call); t.start()
                self.assertTrue(entered.wait(2), "spawner was not entered")
                if action == "stop": sup.stop_worker()
                elif action == "shutdown": sup.shutdown()
                else:
                    cfg.atlas_trusted = False
                    runtime.sync_from_config(cfg)
                release.set(); t.join(3)
                try:
                    self.assertFalse(t.is_alive())
                    self.assertTrue(errors)
                    self.assertIsNone(sup._worker)
                    self.assertTrue(worker.terminated.is_set())
                    self.assertNotIn("translate", dispatched)
                finally:
                    release.set(); sup.shutdown()

    def test_atlas_revocation_after_hello_prevents_translate_dispatch(self):
        revoked = threading.Event(); dispatched = []
        worker = _ProtocolWorker(on_op=lambda op: (dispatched.append(op), revoked.set() if op == "hello" else None))
        sup = atlas_supervisor.AtlasSupervisor(spawner=lambda *_: worker)
        def check():
            if revoked.is_set(): raise ValueError("consent revoked")
        with self.assertRaisesRegex(ValueError, "consent revoked"):
            sup.translate_span("x", python32_path="p", dll_dir="d", consent_checker=check)
        self.assertEqual(dispatched, ["hello"])
        self.assertIsNone(sup._worker)
        self.assertTrue(worker.terminated.is_set())
        sup.shutdown()

    def test_pipe_and_corrupt_stdout_fail_closed_and_next_call_respawns(self):
        for failure in ("write", "flush", "json", "unicode"):
            with self.subTest(failure=failure):
                first = _ProtocolWorker(fail=failure); second = _ProtocolWorker()
                workers = iter((first, second))
                sup = atlas_supervisor.AtlasSupervisor(spawner=lambda *_: next(workers))
                with self.assertRaises((BrokenPipeError, OSError, json.JSONDecodeError, UnicodeDecodeError)):
                    sup.translate_span("x", python32_path="p", dll_dir="d")
                self.assertIsNone(sup._worker)
                self.assertTrue(first.terminated.is_set())
                self.assertEqual(sup.translate_span("y", python32_path="p", dll_dir="d"), "y")
                self.assertIs(sup._worker, second)
                sup.shutdown()

    def test_application_error_and_oversize_request_keep_warm_worker(self):
        worker = _ProtocolWorker(fail="application")
        sup = atlas_supervisor.AtlasSupervisor(spawner=lambda *_: worker)
        with self.assertRaises(atlas_supervisor._AtlasApplicationError):
            sup.translate_span("x", python32_path="p", dll_dir="d")
        self.assertIs(sup._worker, worker)
        self.assertFalse(worker.terminated.is_set())
        worker.application_error = False
        with self.assertRaisesRegex(atlas_supervisor._AtlasApplicationError, "64 KiB"):
            sup.translate_span("x" * (65 * 1024), python32_path="p", dll_dir="d")
        self.assertIs(sup._worker, worker)
        self.assertFalse(worker.terminated.is_set())
        sup.shutdown()

    @unittest.skipUnless(sys.platform == "win32", "Windows process polling")
    def test_process_wait_outcomes(self):
        from core.win32_process import _poll_process_exit

        kernel = Mock()
        kernel.WaitForSingleObject.side_effect = [0x102, 0xFFFFFFFF, 0]
        self.assertEqual(_poll_process_exit(kernel, 1), (False, None))
        with self.assertRaises(OSError):
            _poll_process_exit(kernel, 1)
        kernel.GetExitCodeProcess.assert_not_called()
        self.assertEqual(_poll_process_exit(kernel, 1), (True, 0))

    def test_cli_primary_failure_survives_cleanup_error(self):
        from io import BytesIO
        from core.mtl_plugins import custom_cli_plugin as cli

        control = SimpleNamespace(kill=Mock(side_effect=TimeoutError("cleanup")))
        pipes = (BytesIO(), BytesIO(), BytesIO(), control)
        with patch.object(cli, "_spawn", return_value=pipes):
            with self.assertRaisesRegex(ValueError, "original"):
                cli._exchange("unused", [], b"x", 1, Mock(side_effect=[None, ValueError("original")]))
        control.kill.assert_called_once()

    def test_invalid_service_seconds(self):
        for bad in (float("nan"), float("inf"), 10 ** 500):
            cfg = MTLConfig.from_dict({"timeout_sec": bad, "rate_limit_delay": bad})
            self.assertEqual(cfg.timeout_sec, MTLConfig().timeout_sec)
            self.assertEqual(cfg.rate_limit_delay, MTLConfig().rate_limit_delay)
            with self.assertRaises(ValueError):
                atlas_supervisor.AtlasSupervisor(idle_timeout_sec=bad)

    def test_atlas_language_markers_newlines_cp932_and_strict_rejection(self):
        cfg = MTLConfig(active_engine="ATLAS V14 (32-bit Bridge)", src_lang="ja", tgt_lang="en", use_xuat_cache=False)
        sup = Mock(); sup.translate_span.side_effect = lambda text, **kw: "EN:" + text
        runtime = OfflinePluginRuntime(atlas_supervisor=sup)
        runtime.require_consent = Mock()
        cfg.atlas_python32_path = "python32"; cfg.atlas_dll_dir = "atlas"
        cfg.atlas_trusted = True; cfg.atlas_trusted_identity = canonical_atlas_identity("python32", "atlas")
        text = "\n[b]ありがとう[/b]！\nおはよ〜！\n"
        markers = ("__M_0__",)
        got = atlas_plugin.translate("\n__M_0__ありがとう__M_1__\nおはよ〜！\n", cfg,
                                     plugin_runtime=runtime, expected_markers=("__M_0__", "__M_1__"))
        self.assertTrue(got.startswith("\n__M_0__EN:ありがとう__M_1__\n")); self.assertTrue(got.endswith("\n"))
        self.assertEqual(sup.translate_span.call_args_list[0].args[0], "ありがとう")
        mapped = atlas_plugin._normalize_cp932_input("〜—−")
        self.assertEqual(mapped, "～―－")
        self.assertEqual(atlas_plugin.translate("123!?", cfg, plugin_runtime=runtime), "123!?")
        with self.assertRaisesRegex(ValueError, "ja -> en"):
            atlas_plugin.translate("hi", MTLConfig(src_lang="en", tgt_lang="ja"), plugin_runtime=runtime)
        with self.assertRaisesRegex(ValueError, "collides"):
            MTLEngine(cfg, plugin_runtime=runtime).translate("literal __M_4__")
        for bad in ("😀", "\x00"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                atlas_plugin.translate(bad, cfg, plugin_runtime=runtime)

    def test_pe32_rejects_x64_dll_and_gui_subsystem(self):
        def pe(machine=0x14c, characteristics=0x2, subsystem=3, magic=0x10b):
            data = bytearray(256); data[:2] = b"MZ"; struct.pack_into("<I", data, 0x3c, 64); data[64:68] = b"PE\0\0"
            struct.pack_into("<HHIIIHH", data, 68, machine, 1, 0, 0, 0, 96, characteristics)
            struct.pack_into("<H", data, 64+24, magic); struct.pack_into("<H", data, 64+24+68, subsystem)
            return bytes(data)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "python.exe"
            for blob, reason in ((pe(machine=0x8664), "32-bit"), (pe(characteristics=0x2002), "DLL"), (pe(subsystem=2), "GUI")):
                p.write_bytes(blob)
                with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                    atlas_supervisor.inspect_pe32_x86(p, expect_dll=False, require_cui=True)
            p.write_bytes(pe())
            atlas_supervisor.inspect_pe32_x86(p, expect_dll=False, require_cui=True)

    @unittest.skipUnless(sys.platform == "win32", "Win32 handle ownership is Windows-only")
    def test_win32_partial_pipe_conversion_unwinds_every_owned_resource(self):
        from ctypes import wintypes
        class Kernel:
            def __init__(self): self.next_handle = 100; self.closed = []; self.proc = 7001; self.thread = 7002
            def CreatePipe(self, r, w, *_):
                self.next_handle += 1; r._obj.value = self.next_handle
                self.next_handle += 1; w._obj.value = self.next_handle
                return 1
            def SetHandleInformation(self, *_): return 1
            def CreateJobObjectW(self, *_): return 7003
            def SetInformationJobObject(self, *_): return 1
            def InitializeProcThreadAttributeList(self, ptr, _count, _flags, size):
                if ptr is None: size._obj.value = 64; return 0
                return 1
            def UpdateProcThreadAttribute(self, *_): return 1
            def DeleteProcThreadAttributeList(self, *_): pass
            def CreateProcessW(self, *_args):
                pi = _args[-1]._obj; pi.hProcess = self.proc; pi.hThread = self.thread; return 1
            def IsProcessInJob(self, _proc, _job, out): out._obj.value = 1; return 1
            def ResumeThread(self, *_): return 0
            def TerminateProcess(self, *_): return 1
            def CloseHandle(self, h): self.closed.append(getattr(h, "value", h)); return 1
        class Stream:
            def __init__(self, fd): self.fd = fd; self.closed = 0
            def close(self): self.closed += 1

        for conversion, fail_at in (("open", 2), ("open", 3), ("fdopen", 2), ("fdopen", 3)):
            with self.subTest(conversion=conversion, fail_at=fail_at), tempfile.TemporaryDirectory() as d:
                root = Path(d); worker_script = root / "worker.py"; worker_script.write_text("pass", encoding="utf-8")
                kernel = Kernel(); opened_fds = []; closed_fds = []; streams = []
                def open_osfhandle(_handle, _flags):
                    opened_fds.append(len(opened_fds) + 2000)
                    if conversion == "open" and len(opened_fds) == fail_at: raise OSError("open conversion failed")
                    return opened_fds[-1]
                def fdopen(fd, *_args, **_kwargs):
                    if conversion == "fdopen" and len(streams) + 1 == fail_at: raise OSError("fdopen failed")
                    stream = Stream(fd); streams.append(stream); return stream
                with patch.object(atlas_supervisor, "_load_kernel32", return_value=kernel), \
                     patch.object(atlas_supervisor, "validate_atlas_paths", return_value=(root / "python.exe", root, root / "AtleCont.dll")), \
                     patch.object(atlas_supervisor, "validate_no_reparse_points"), \
                     patch.object(atlas_supervisor.msvcrt, "open_osfhandle", side_effect=open_osfhandle), \
                     patch.object(atlas_supervisor.os, "fdopen", side_effect=fdopen), \
                     patch.object(atlas_supervisor.os, "close", side_effect=closed_fds.append):
                    with self.assertRaises(OSError):
                        atlas_supervisor._spawn_win32_atlas_worker(1, "unused", d, worker_script)
                self.assertEqual(len(kernel.closed), len(set(kernel.closed)), "raw/Win32 handle closed twice")
                self.assertEqual(len(closed_fds), len(set(closed_fds)), "CRT fd closed twice")
                self.assertTrue(all(stream.closed == 1 for stream in streams))
                # All child-side raw pipe ends close once; any parent-side raw handles not transferred to an fd close once.
                self.assertTrue({101, 104, 106}.issubset(set(kernel.closed)))
                self.assertEqual(len(opened_fds), fail_at if conversion == "open" else 3)
                self.assertEqual(len(streams), fail_at - 1 if conversion == "fdopen" else 0)
                parent_pipe_handles_closed = set(kernel.closed) & {102, 103, 105}
                if conversion == "open":
                    self.assertEqual(parent_pipe_handles_closed, set((102, 103, 105)[fail_at - 1:]))
                    self.assertEqual(closed_fds, [2000 + i for i in range(fail_at - 1)])
                else:
                    self.assertFalse(parent_pipe_handles_closed)
                    self.assertEqual(closed_fds, [2000 + i for i in range(fail_at - 1, 3)])

    @unittest.skipUnless(sys.platform == "win32", "production launcher and Job Objects require Windows")
    def test_real_launcher_job_object_terminates_grandchild(self):
        with tempfile.TemporaryDirectory() as d:
            child_file = Path(d) / "child.pid"
            worker_script = Path(d) / "worker.py"
            code = "import json,subprocess,sys; c=subprocess.Popen([sys.executable,'-I','-B','-c','import time;time.sleep(60)']);open(%r,'w').write(str(c.pid));\nfor l in sys.stdin:\n q=json.loads(l);print(json.dumps({'v':1,'id':q.get('id'),'ok':True,'text':'x'}),flush=True)" % str(child_file)
            worker_script.write_text(code, encoding="utf-8")
            try:
                with patch.object(atlas_supervisor, "validate_atlas_paths",
                                  return_value=(Path(sys.executable), Path(d), Path(d) / "AtleCont.dll")):
                    worker = atlas_supervisor._spawn_win32_atlas_worker(
                        999, sys.executable, d, worker_script
                    )
            except OSError as exc:
                msg = str(exc).lower()
                if "job" in msg and ("nested" in msg or "cannot be assigned" in msg or "not permitted" in msg):
                    self.skipTest(f"Windows runner does not support nested Job Object membership: {exc}")
                raise
            try:
                worker.stdin_file.write(b'{"v":1,"id":1,"op":"hello"}\n'); worker.stdin_file.flush()
                deadline = time.monotonic() + 8
                while not child_file.exists() and time.monotonic() < deadline: time.sleep(.02)
                self.assertTrue(child_file.exists(), "test child process did not start")
                child_pid = int(child_file.read_text())
            finally:
                worker.terminate()
            import ctypes
            from ctypes import wintypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, child_pid)
            if h:
                try:
                    exit_code = wintypes.DWORD(STILL_ACTIVE)
                    deadline = time.monotonic() + 5
                    while time.monotonic() < deadline:
                        if not ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(exit_code)):
                            break
                        if exit_code.value != STILL_ACTIVE:
                            break
                        time.sleep(.025)
                    self.assertNotEqual(exit_code.value, STILL_ACTIVE,
                                       f"Job Object left grandchild process {child_pid} active")
                finally:
                    ctypes.windll.kernel32.CloseHandle(h)


class TestGovernanceLocks(unittest.TestCase):
    def read(self, rel): return (ROOT / rel).read_text(encoding="utf-8-sig")
    def test_version_decision_spec_feature_and_ci_locks(self):
        import re
        import core.mtl_engine as mtl_engine
        m = re.search(r'^__version__\s*=\s*"(\d+\.\d+\.\d+(?:\.\d+)?)"\s*$', self.read("__init__.py"), re.M)
        self.assertIsNotNone(m, "Root __init__.py must declare a valid single-source __version__")
        self.assertEqual(mtl_engine.APP_VERSION, m.group(1))
        decisions = self.read("docs/project/DECISIONS.md")
        self.assertIn("DEC-25", decisions)
        self.assertIn("not a security sandbox", decisions.lower())
        spec = self.read("docs/specs/TECHNICAL_SPEC.md")
        self.assertIn("DEC-25", spec)
        self.assertIn("not a security sandbox", spec.lower())
        self.assertIn("Exactly one `tk.Tk()` root", spec)
        feature = self.read("docs/project/FEATURES.md")
        for marker in ("`PA-05b` (offline translator plugins", "authorized by `PROJECT-LEAD-GO`", "7710610334", "7712053472", "7718916477", "7725923694"):
            self.assertIn(marker, feature)
        for marker in ("PA-05a", "PROJECT-LEAD-GO", "7582739626", "TIER2_BACKUP_CONTRACT.md"):
            self.assertIn(marker, feature)
        for parked in ("PA-05b2", "PA-05c", "PA-06"):
            self.assertIn(parked, feature)
        ci = self.read(".github/workflows/ci-headless.yml")
        self.assertIn("permissions:\n  contents: read", ci)
        self.assertIn("-m tests.run_tier", ci)
        from tests.run_tier import TIER1_MODULES, TIER2_MODULES
        self.assertIn("tests.test_pa05b_headless_contract", TIER1_MODULES + TIER2_MODULES)

    def test_pa05a_selective_invalidation_preserves_manual_scratchpad(self):
        from ui.xuat_cache import invalidate_engines
        class Scratch:
            def __init__(self, value): self.value = value
            def winfo_exists(self): return True
            def get(self, *_): return self.value
            def delete(self, *_): self.value = ""
            def edit_reset(self): pass
        for text, provenance, provider_text, expected in (
            ("manual text", None, None, "manual text"),
            ("user edited result", "provider", "provider result", "user edited result"),
            ("provider result", "provider", "provider result", ""),
        ):
            scratch = Scratch(text)
            app = SimpleNamespace(
                _mtl_drawer_cache={("Google", 1): "x", ("DeepL", 1): "y"},
                _mtl_drawer_cache_provenance={("Google", 1): "p", ("DeepL", 1): "p"},
                _mtl_drawer_cards={"DeepL": {"scratchpad": scratch, "provenance": provenance,
                                               "provider_text": provider_text, "stale": False}},
                var_mtl_all_engine=SimpleNamespace(get=lambda: "Google"),
            )
            invalidate_engines(app, {"DeepL"})
            self.assertEqual(scratch.value, expected)
            self.assertIn(("Google", 1), app._mtl_drawer_cache)
            self.assertNotIn(("DeepL", 1), app._mtl_drawer_cache)

    def test_stale_drawer_completions_clear_translating_status(self):
        from ui.mixins.mtl_drawer import MtlDrawerMixin
        for mode, stale_by in (("dialogue", "rev"), ("dialogue", "min"), ("all_script", "rev"), ("all_script", "min")):
            with self.subTest(mode=mode, stale_by=stale_by):
                doc = object(); queue_ = queue.Queue(); status = SimpleNamespace(value="Translating...")
                label = SimpleNamespace(winfo_exists=lambda: True, cget=lambda _k: status.value,
                                        config=lambda **kw: setattr(status, "value", kw.get("text", status.value)))
                uid, engine, seq, docid = 42, "Local / Sugoi", 3, id(doc)
                meta = ("sample.script", docid, uid, "hash", seq, engine, mode)
                queue_.put(("result", meta, {"text": "late"}))
                ctx = ("sample.script", docid, uid, engine)
                app = SimpleNamespace(
                    _mtl_drawer_queue=queue_, _mtl_drawer_poll_id="after#1", _destroyed=False,
                    winfo_exists=lambda: True, _mtl_single_pending=1, _mtl_batch_pending={},
                    _mtl_drawer_req_revs={seq: 0 if stale_by == "rev" else 1}, _mtl_provider_rev=1,
                    _mtl_drawer_min_seq={engine: seq + 1 if stale_by == "min" else 0},
                    _mtl_drawer_latest_seq={engine: seq}, current_doc=doc,
                    current_file_path="sample.script", _mtl_drawer_cards={engine: {"lbl_status": label}},
                    _mtl_all_req_seqs={(uid, engine): seq}, _mtl_all_statuses={ctx: "translating"},
                    _mtl_all_results={}, _mtl_drawer_mode="all_script",
                    _refresh_mtl_all_script_view=lambda **_kw: None,
                )
                MtlDrawerMixin._poll_mtl_drawer_queue(app)
                if mode == "dialogue": self.assertEqual(status.value, "Refresh required")
                else: self.assertEqual(app._mtl_all_statuses[ctx], "empty")

    def test_offline_engine_readiness_fail_closed_and_atlas_display_label(self):
        from ui.mixins.mtl_drawer import (
            MtlDrawerMixin,
            _check_offline_engine_readiness,
            _engine_display_label,
        )
        from core.mtl_plugins import OFFLINE_ENGINES

        # Display-only short label; internal IDs preserved everywhere.
        self.assertEqual(_engine_display_label("ATLAS V14 (32-bit Bridge)"), "ATLAS V14")
        self.assertEqual(_engine_display_label("Google"), "Google")
        self.assertIn("ATLAS V14 (32-bit Bridge)", OFFLINE_ENGINES)
        self.assertIn("ATLAS V14 (32-bit Bridge)", MtlDrawerMixin._MTL_DRAWER_ENGINE_ORDER)

        # Missing runtime or config fails closed ("Consent required").
        for runtime, cfg in ((None, SimpleNamespace()), (SimpleNamespace(require_consent=Mock()), None)):
            app_missing = SimpleNamespace(_mtl_plugin_runtime=runtime, mtl_config=cfg)
            res = _check_offline_engine_readiness(app_missing, "ATLAS V14 (32-bit Bridge)")
            self.assertIsNotNone(res)
            self.assertEqual(res[0], "Consent required")

        # Blank paths / URLs surface "Not configured".
        def reject_consent(engine, _cfg):
            raise ValueError(f"{engine} requires saved user consent")

        rt = SimpleNamespace(require_consent=reject_consent)
        cases = (
            ("ATLAS V14 (32-bit Bridge)", SimpleNamespace(atlas_python32_path="", atlas_dll_dir=""), "Not configured"),
            ("ATLAS V14 (32-bit Bridge)", SimpleNamespace(atlas_python32_path="py32.exe", atlas_dll_dir="C:/atlas"), "Consent required"),
            ("Local / Sugoi", SimpleNamespace(local_mtl_url=""), "Not configured"),
            ("Custom Offline HTTP", SimpleNamespace(custom_offline_http_url=""), "Not configured"),
        )
        for eng, cfg, expected_short in cases:
            with self.subTest(eng=eng, expected_short=expected_short):
                app = SimpleNamespace(_mtl_plugin_runtime=rt, mtl_config=cfg)
                res = _check_offline_engine_readiness(app, eng)
                self.assertIsNotNone(res)
                self.assertEqual(res[0], expected_short)

        # Dispatching an unconfigured offline engine spawns 0 threads/subprocesses.
        lbl = SimpleNamespace(text="Ready", winfo_exists=lambda: True, config=lambda **kw: setattr(lbl, "text", kw.get("text", lbl.text)))
        tip = SimpleNamespace(text="", set_text=lambda t: setattr(tip, "text", t))
        card = {"lbl_status": lbl, "status_tooltip": tip, "provider_text": "old", "provenance": "old", "stale": True}
        box = SimpleNamespace(clean_text="空", speaker="A")
        app = SimpleNamespace(
            _mtl_plugin_runtime=rt,
            mtl_config=SimpleNamespace(atlas_python32_path="", atlas_dll_dir=""),
            _mtl_drawer_cards={"ATLAS V14 (32-bit Bridge)": card},
            _get_mtl_drawer_active_box=lambda: (0, box),
            show_toast=Mock(),
            _is_mtl_empty_or_punct=lambda t: not bool(t.strip()),
        )
        with (
            patch("threading.Thread") as thread_cls,
            patch("subprocess.Popen") as popen_cls,
        ):
            MtlDrawerMixin._dispatch_mtl_drawer_engine(app, "ATLAS V14 (32-bit Bridge)", bypass_cache=True, bypass_xuat_gate=True)
        thread_cls.assert_not_called()
        popen_cls.assert_not_called()
        self.assertEqual(lbl.text, "Not configured")
        self.assertIsNone(card["provider_text"])
        self.assertIsNone(card["provenance"])
        self.assertFalse(card["stale"])
        app.show_toast.assert_called_once()
        self.assertIn("ATLAS V14", app.show_toast.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
