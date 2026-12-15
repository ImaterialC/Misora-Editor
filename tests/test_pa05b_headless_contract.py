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


class TestRegistryAndFailClosedRouting(unittest.TestCase):
    def test_static_registry_and_no_module_scope_misora_import(self):
        self.assertEqual(OFFLINE_ENGINES, ("Local / Sugoi", "Custom Offline HTTP", "ATLAS V14 (32-bit Bridge)"))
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

    def test_localhost_migration_only_occurs_in_load_path(self):
        from misora import MisoraApp
        self.assertEqual(MisoraApp._migrate_legacy_localhost_url("http://localhost:14366/a"),
                         "http://127.0.0.1:14366/a")
        self.assertEqual(MTLConfig.from_dict({"local_mtl_url": "http://localhost:14366"}).local_mtl_url,
                         "http://localhost:14366")
        source = inspect.getsource(MisoraApp._load_user_prefs)
        self.assertIn("_migrate_legacy_localhost_url", source)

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

    @unittest.skipUnless(sys.platform == "win32", "production launcher and Job Objects require Windows")
    def test_real_launcher_job_object_terminates_grandchild(self):
        py32 = Path(r"C:\Users\Cornelia\AppData\Local\Python\pythoncore-3.12-32\python.exe")
        dll_dir = Path(r"C:\Program Files (x86)\ATLAS V14")
        if not py32.is_file() or not (dll_dir / "AtleCont.dll").is_file():
            self.skipTest("provided local 32-bit Python or ATLAS V14 installation is unavailable")
        with tempfile.TemporaryDirectory() as d:
            child_file = Path(d) / "child.pid"
            worker_script = Path(d) / "worker.py"
            code = "import json,os,subprocess,sys; c=subprocess.Popen([sys.executable,'-I','-B','-c','import time;time.sleep(60)']);open(%r,'w').write(str(c.pid));\nfor l in sys.stdin:\n q=json.loads(l);print(json.dumps({'v':1,'id':q.get('id'),'ok':True,'text':'x'}),flush=True)" % str(child_file)
            worker_script.write_text(code, encoding="utf-8")
            try:
                worker = atlas_supervisor._spawn_win32_atlas_worker(999, str(py32), str(dll_dir), worker_script)
            except OSError as exc:
                msg = str(exc).lower()
                if "nested" in msg and "job" in msg:
                    self.skipTest(f"Windows runner does not support nested Job Object membership: {exc}")
                raise
            try:
                worker.stdin_file.write(b'{"v":1,"id":1,"op":"hello"}\\n'); worker.stdin_file.flush()
                deadline = time.monotonic() + 8
                while not child_file.exists() and time.monotonic() < deadline: time.sleep(.02)
                self.assertTrue(child_file.exists(), "test child process did not start")
                child_pid = int(child_file.read_text())
            finally:
                worker.terminate()
            import ctypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, child_pid)
            if h:
                ctypes.windll.kernel32.CloseHandle(h)
                self.fail(f"Job Object left grandchild process {child_pid} alive")


class TestGovernanceLocks(unittest.TestCase):
    def read(self, rel): return (ROOT / rel).read_text(encoding="utf-8-sig")
    def test_version_decision_spec_feature_and_ci_locks(self):
        self.assertIn('__version__ = "1.4.15.38"', self.read("__init__.py"))
        self.assertIn("DEC-25", self.read("docs/project/DECISIONS.md"))
        spec = self.read("docs/specs/TECHNICAL_SPEC.md")
        self.assertIn("DEC-25", spec)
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
        self.assertEqual(sum(line.strip().startswith("tests.test_") for line in ci.splitlines()), 35)
        self.assertIn("tests.test_pa05b_headless_contract", ci)

    def test_pa05a_selective_invalidation_preserves_manual_scratchpad(self):
        from ui.xuat_cache import invalidate_engines
        class Scratch:
            def __init__(self, value): self.value = value
            def winfo_exists(self): return True
            def get(self, *_): return self.value
            def delete(self, *_): self.value = ""
            def edit_reset(self): pass
        untouched = Scratch("manual edit")
        affected = Scratch("old result")
        app = SimpleNamespace(
            _mtl_drawer_cache={("Google", 1): "x", ("DeepL", 1): "y"},
            _mtl_drawer_cache_provenance={("Google", 1): "p", ("DeepL", 1): "p"},
            _mtl_drawer_cards={"Google": {"scratchpad": untouched, "provenance": "manual", "stale": False},
                               "DeepL": {"scratchpad": affected, "provenance": "provider", "stale": False}},
            var_mtl_all_engine=SimpleNamespace(get=lambda: "Google"),
        )
        invalidate_engines(app, {"DeepL"})
        self.assertEqual(untouched.value, "manual edit")
        self.assertEqual(affected.value, "")
        self.assertIn(("Google", 1), app._mtl_drawer_cache)
        self.assertNotIn(("DeepL", 1), app._mtl_drawer_cache)


if __name__ == "__main__":
    unittest.main()
