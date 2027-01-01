"""Headless regression coverage for BUGFIX-W3B audit hardening."""
from __future__ import annotations

import ast
import contextlib
import hashlib
import io
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from core.logger import MisoraLogger
from core.mtl_engine import MTLConfig, MTLEngine
from core.xuat_cleanup import (
    CleanupCandidate,
    StaleSourceError,
    _atomic_write_verified_bytes,
    execute_cleanup,
    verify_source_fingerprints,
)

_REPO = Path(__file__).resolve().parent.parent
_SECRET = "sk-secret-value-123"


class _FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return json.dumps(
            {"choices": [{"message": {"content": "translated"}}]}
        ).encode("utf-8")


def _llm_config(url: str, api_key: str = _SECRET) -> MTLConfig:
    return MTLConfig(
        active_engine="LLM / OpenAI",
        llm_base_url=url,
        llm_api_key=api_key,
        protect_tags=False,
        use_xuat_cache=False,
    )


def _cleanup_case(root: Path):
    source = root / "Main.txt"
    original = "ペコリーヌ=おいしいごはん\nOther=keep this line\n".encode("utf-8")
    source.write_bytes(original)
    candidate = CleanupCandidate(
        file_path=source,
        rel_path="Main.txt",
        line_number=1,
        raw_key="ペコリーヌ",
        raw_value="おいしいごはん",
        value="おいしいごはん",
        tier="applied",
        selected=True,
        reason="BUGFIX-W3B regression",
    )
    fingerprint = hashlib.sha256(original).hexdigest()
    return source, original, candidate, fingerprint


class TestBugfixW3BAuditHardening(unittest.TestCase):
    """All tests run without creating any Tk window or using third-party packages."""

    def test_logger_flush_timeout_tracks_inflight_write(self) -> None:
        import threading

        from core.logger import LogEntry, MisoraLogger

        with tempfile.TemporaryDirectory() as td:
            logger = MisoraLogger(Path(td) / "flush.log")
            entered, release = threading.Event(), threading.Event()

            def blocked_write(_entry):
                entered.set()
                release.wait(timeout=1.0)

            logger._write_entry_to_file = blocked_write
            logger._file_queue.put(LogEntry("now", "INFO", "File I/O", "flush timeout probe"))
            logger._start_writer_thread_if_needed()
            self.assertTrue(entered.wait(timeout=1.0))
            self.assertFalse(logger.flush(timeout=0.01))
            release.set()
            self.assertTrue(logger.flush(timeout=1.0))
            self.assertTrue(logger.close(timeout=1.0))

    def test_01_llm_allows_https_and_loopback_http_with_api_key(self) -> None:
        urls = (
            "https://api.example.com/v1",
            "http://127.0.0.1:11434/v1",
            "http://localhost:1234/v1",
            "http://[::1]:11434/v1",
        )
        engine = MTLEngine()
        for base_url in urls:
            with self.subTest(url=base_url):
                captured = []

                def fake_urlopen(request, **kwargs):
                    captured.append((request, kwargs))
                    return _FakeResponse()

                with patch("core.mtl_engine.urllib.request.urlopen", side_effect=fake_urlopen):
                    result = engine._translate_llm("hello", _llm_config(base_url))
                self.assertEqual(result, "translated")
                self.assertEqual(len(captured), 1)
                request, _kwargs = captured[0]
                self.assertEqual(request.get_header("Authorization"), f"Bearer {_SECRET}")

    def test_02_llm_rejects_non_loopback_http_with_api_key_without_leaking_secret(self) -> None:
        engine = MTLEngine()
        urls = ("http://192.168.1.50:8000/v1", "http://example.com/v1")
        for base_url in urls:
            with self.subTest(url=base_url):
                with patch("core.mtl_engine.urllib.request.urlopen", return_value=_FakeResponse()) as urlopen:
                    with self.assertRaises(ValueError) as raised:
                        engine._translate_llm("hello", _llm_config(base_url))
                    self.assertNotIn(_SECRET, str(raised.exception))
                    urlopen.assert_not_called()

                    ok, message = engine.test_connection(config=_llm_config(base_url))
                    self.assertFalse(ok)
                    self.assertNotIn(_SECRET, message)
                    urlopen.assert_not_called()

    def test_03_llm_allows_non_loopback_http_without_key_and_rejects_malformed_url(self) -> None:
        engine = MTLEngine()
        with patch("core.mtl_engine.urllib.request.urlopen", return_value=_FakeResponse()) as urlopen:
            self.assertEqual(
                engine._translate_llm(
                    "hello", _llm_config("http://example.com/v1", api_key="")
                ),
                "translated",
            )
            urlopen.assert_called_once()

        for malformed in ("ftp://example.com/v1", "http:///missing-host"):
            with self.subTest(url=malformed):
                with patch("core.mtl_engine.urllib.request.urlopen", return_value=_FakeResponse()) as urlopen:
                    with self.assertRaises(ValueError):
                        engine._translate_llm("hello", _llm_config(malformed, api_key=""))
                    urlopen.assert_not_called()

    def test_04_xuat_cleanup_detects_post_preflight_stale_source_before_archive(self) -> None:
        with tempfile.TemporaryDirectory(prefix="misora_w3b_stale_preflight_") as temp_dir:
            root = Path(temp_dir)
            source, original, candidate, fingerprint = _cleanup_case(root)
            external = b"# external edit after preflight\n" + original
            archive_dir = root / "archive"
            original_verify = verify_source_fingerprints

            def mutate_after_preflight(paths, fingerprints):
                original_verify(paths, fingerprints)
                source.write_bytes(external)

            with patch("core.xuat_cleanup.verify_source_fingerprints", side_effect=mutate_after_preflight):
                with self.assertRaises(StaleSourceError):
                    execute_cleanup(
                        [candidate], {source: fingerprint}, archive_dir,
                        safety_backup_enabled=False,
                    )

            self.assertEqual(source.read_bytes(), external)
            self.assertFalse(archive_dir.exists() and any(archive_dir.iterdir()))

    def test_05_xuat_cleanup_detects_pre_commit_external_edit_before_replace(self) -> None:
        with tempfile.TemporaryDirectory(prefix="misora_w3b_precommit_stale_") as temp_dir:
            root = Path(temp_dir)
            source, original, candidate, fingerprint = _cleanup_case(root)
            external = b"# independent editor change\n" + original

            def mutate_via_backup_path(_src, backup_dir, _reason):
                source.write_bytes(external)
                return backup_dir / "Main.txt.bak"

            report = execute_cleanup(
                [candidate], {source: fingerprint}, root / "archive",
                safety_backup_enabled=True,
                safety_backup_dir=root / "safety",
                backup_path_fn=mutate_via_backup_path,
            )

            self.assertEqual(source.read_bytes(), external)
            self.assertNotIn(source, report.modified_files)
            self.assertNotIn(source, report.rolled_back_files)
            self.assertTrue(any("stale" in msg.lower() or "conflict" in msg.lower() for _, msg in report.errors))

    def test_06_xuat_cleanup_rollback_preserves_independent_external_edit(self) -> None:
        with tempfile.TemporaryDirectory(prefix="misora_w3b_rollback_conflict_") as temp_dir:
            root = Path(temp_dir)
            source, original, candidate, fingerprint = _cleanup_case(root)
            external = b"# external bytes must win\n" + original
            archive_writer = _atomic_write_verified_bytes

            def race_then_fail(target_path, data, verify_fn=None):
                if Path(target_path) == source:
                    source.write_bytes(external)
                    if verify_fn is not None:
                        verify_fn(data)
                    raise OSError("simulated source commit failure")
                return archive_writer(target_path, data, verify_fn=verify_fn)

            with patch("core.xuat_cleanup._atomic_write_verified_bytes", side_effect=race_then_fail):
                report = execute_cleanup(
                    [candidate], {source: fingerprint}, root / "archive",
                    safety_backup_enabled=False,
                )

            self.assertEqual(source.read_bytes(), external)
            self.assertNotIn(source, report.rolled_back_files)
            self.assertTrue(any("rollback conflict" in msg.lower() for _, msg in report.errors))

    def test_07_deferred_restore_batches_open_file_without_per_file_ui_refresh(self) -> None:
        source_path = _REPO / "misora.py"
        module = ast.parse(source_path.read_text(encoding="utf-8-sig"), filename=str(source_path))
        deferred = None
        for node in ast.walk(module):
            if isinstance(node, ast.FunctionDef) and node.name == "_deferred_restore":
                deferred = node
                break
        self.assertIsNotNone(deferred, "MisoraApp.__init__ must define _deferred_restore")

        namespace = {
            "Path": Path,
            "os": os,
            "splash_owns_reveal": False,
            "restore_session": True,
            "initial_path": None,
            "_rpt": lambda *_args, **_kwargs: None,
        }
        isolated = ast.Module(body=[deferred], type_ignores=[])
        exec(compile(isolated, str(source_path), "exec"), namespace)
        deferred_restore = namespace["_deferred_restore"]

        with tempfile.TemporaryDirectory(prefix="misora_w3b_restore_") as temp_dir:
            root = Path(temp_dir)
            saved = [root / f"tab_{index}.txt" for index in range(3)]
            for path in saved:
                path.write_text("plain text", encoding="utf-8")

            class FakeApp:
                def __init__(self):
                    self._destroyed = False
                    self._saved_opened_files = saved
                    self._saved_active_file = saved[1]
                    self.xuat_search_roots = []
                    self.xuat_index = object()
                    self.open_calls = []
                    self.current_file_path = None

                def winfo_exists(self):
                    return True

                def open_file(self, path, **kwargs):
                    path = Path(path)
                    self.open_calls.append((path, kwargs.get("refresh_ui", True)))
                    self.current_file_path = path
                    return True

                def _close_splash_safely(self):
                    pass

                def _clamp_window_to_work_area(self):
                    pass

            app = FakeApp()
            namespace["self"] = app
            deferred_restore()
            self.assertEqual([p for p, _refresh in app.open_calls[:3]], saved)
            self.assertEqual([refresh for _p, refresh in app.open_calls[:3]], [False, False, False])
            self.assertEqual(app.open_calls[3], (saved[1], True))
            self.assertEqual(sum(1 for _path, refresh in app.open_calls if refresh), 1)
            self.assertEqual(app.current_file_path, saved[1])

            # A missing saved-active path must fall back to the last file that opened successfully.
            fallback_app = FakeApp()
            fallback_app._saved_active_file = root / "missing_saved_active.txt"
            namespace["self"] = fallback_app
            deferred_restore()
            self.assertEqual(fallback_app.open_calls[-1], (saved[-1], True))
            self.assertEqual(
                sum(1 for _path, refresh in fallback_app.open_calls if refresh), 1
            )
            self.assertEqual(fallback_app.current_file_path, saved[-1])

    def test_no_dispatch_or_secret_echo_on_credential_failure(self):
        from core.mtl_plugins import scrub_secrets

        engine = MTLEngine()
        with patch("core.mtl_engine.urllib.request.urlopen") as transport:
            urls = ["https://user:sentinel@example.org"]
            urls.extend("http://example.org/?%s=sentinel" % key for key in (
                "ApiKey", "auth_key", "ToKeN", "access%5Ftoken", "secret",
                "client-secret", "%61Uth", "password",
            ))
            for url in urls:
                self.assertNotIn("sentinel", scrub_secrets(url))
                with self.assertRaises(ValueError) as caught:
                    engine._translate_llm("hello", _llm_config(url, ""))
                self.assertNotIn("sentinel", str(caught.exception))
            cfg = _llm_config("https://example.org", "dpapi:sentinel")
            cfg.deepl_api_key = cfg.llm_api_key
            for call in (engine._translate_llm, engine._translate_deepl):
                with self.assertRaisesRegex(ValueError, "decrypted"):
                    call("hello", cfg)
            with self.assertRaisesRegex(ValueError, "decrypted"):
                engine._test_deepl_usage(cfg)
            transport.assert_not_called()

    def test_writer_error_during_close(self):
        with tempfile.TemporaryDirectory() as directory:
            log = MisoraLogger(Path(directory) / "error.log")
            log.configure(log_to_file=True)
            release = threading.Event()

            def fail_write(_entry):
                release.wait(timeout=1)
                raise OSError("writer error")

            log._write_entry_to_file = fail_write
            with contextlib.redirect_stdout(io.StringIO()):
                log.info("File I/O", "in flight")
            flush = log.flush

            def release_at_flush(timeout):
                release.set()
                return flush(timeout)

            with patch.object(log, "flush", side_effect=release_at_flush):
                self.assertFalse(log.close())
            self.assertEqual(log.dropped_on_close_count, 1)
            self.assertTrue(log.flush(timeout=0))

    def test_logger_stop_and_late_producer_are_accounted_once(self):
        from core.logger import LogEntry

        with tempfile.TemporaryDirectory() as directory:
            log = MisoraLogger(Path(directory) / "stop.log")
            log.configure(log_to_file=True)
            log._file_queue.put(LogEntry("now", "INFO", "File I/O", "queued"))
            log._stop_event.set()
            log._file_writer_loop()
            self.assertTrue(log.flush(timeout=0))
            self.assertFalse(log.close())
            with contextlib.redirect_stdout(io.StringIO()):
                log.info("File I/O", "late")
            self.assertFalse(log.close())
            self.assertEqual(log.dropped_on_close_count, 2)

    def test_07_aud02_tagmasker_preserves_literal_markers_across_engines(self) -> None:
        """AUD-02: Literal __M_0__ in text is preserved untouched on all non-ATLAS engines while ATLAS stays fail-closed."""
        from core.ngui_tags import TagMasker

        src = "literal __M_0__ plus [b]bold[/b] and [url=http://x/__M_1__]link[/url]"
        masked, tag_map = TagMasker.mask(src)
        self.assertIn("literal __M_0__", masked)
        self.assertNotIn("0", tag_map)
        self.assertNotIn("1", tag_map)
        self.assertEqual(TagMasker.unmask(masked, tag_map), src)
        self.assertEqual(TagMasker.unmask(masked, tag_map, strict=True, source=src), src)
        tags = "[rub:]字[/rub]\r[/rub]\r\n"
        protected, mapping = TagMasker.mask(tags)
        self.assertEqual(TagMasker.unmask(protected, mapping, strict=True), tags)
        for bad in ("", protected * 2, protected + "__ m _ 99 __"):
            with self.assertRaises(RuntimeError):
                TagMasker.unmask(bad, mapping, strict=True)

        engine = MTLEngine()
        for eng_name, method_name in (
            ("Google", "_translate_google"),
            ("DeepL", "_translate_deepl"),
            ("LLM / OpenAI", "_translate_llm"),
        ):
            with self.subTest(engine=eng_name):
                cfg = MTLConfig(active_engine=eng_name, protect_tags=True, use_xuat_cache=False)
                with patch.object(engine, method_name, side_effect=lambda txt, _c: txt):
                    out = engine.translate("literal __M_0__ plus [b]formatted[/b]", config=cfg)
                self.assertEqual(out, "literal __M_0__ plus [b]formatted[/b]")
                with patch.object(engine, method_name, return_value="__ M _ 999 __"):
                    with self.assertRaises(RuntimeError):
                        engine.translate("plain", config=cfg)

    def test_08_aud17_safe_redirect_handler_blocks_downgrade_and_strips_cross_origin_auth(self) -> None:
        """AUD-17: _SafeRedirectHandler blocks https->http downgrade and strips Authorization on cross-origin redirect."""
        import urllib.error
        import urllib.request

        from core.mtl_engine import _SafeRedirectHandler, _validate_llm_endpoint_url

        handler = _SafeRedirectHandler(validator=lambda _req, url: _validate_llm_endpoint_url(url, _SECRET))
        orig_req = urllib.request.Request(
            "https://api.example.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {_SECRET}", "X-Keep": "yes"},
        )

        # 1. https -> http downgrade is rejected
        with self.assertRaises(urllib.error.URLError):
            handler.redirect_request(orig_req, None, 302, "Found", {}, "http://api.example.com/v1/chat/completions")

        # 2. Cross-origin https -> https strips Authorization, keeps safe header
        redir_cross = handler.redirect_request(
            orig_req, None, 302, "Found", {}, "https://other.example.net/v1/chat/completions"
        )
        self.assertIsNotNone(redir_cross)
        self.assertIsNone(redir_cross.get_header("Authorization"))
        self.assertEqual(redir_cross.get_header("X-keep"), "yes")

        # 3. Same-origin https -> https preserves Authorization
        redir_same = handler.redirect_request(
            orig_req, None, 302, "Found", {}, "https://api.example.com:443/v2/chat/completions"
        )
        self.assertIsNotNone(redir_same)
        self.assertEqual(redir_same.get_header("Authorization"), f"Bearer {_SECRET}")

    def test_09_aud15_logger_close_drains_cleanly_and_reports_timeout_drops(self) -> None:
        """AUD-15: MisoraLogger.close() drains within timeout and reports dropped count explicitly on forced timeout."""
        with tempfile.TemporaryDirectory(prefix="misora_aud15_") as td:
            # 1. Clean drain within timeout -> returns True, dropped_on_close_count == 0
            log_ok = MisoraLogger(Path(td) / "ok.log")
            log_ok.configure(log_to_file=True)
            wrote = []

            def medium_write(entry):
                time.sleep(0.03)
                wrote.append(entry.message)

            log_ok._write_entry_to_file = medium_write  # type: ignore
            with contextlib.redirect_stdout(io.StringIO()):
                for i in range(4):
                    log_ok.info("File I/O", f"ok-{i}")  # noqa: PLE1205
                drained = log_ok.close(timeout=1.5)
            self.assertTrue(drained)
            self.assertEqual(log_ok.dropped_on_close_count, 0)
            self.assertEqual(wrote, ["ok-0", "ok-1", "ok-2", "ok-3"])

            # 2. Forced timeout -> returns False and counts abandoned entries instead of silent loss
            log_to = MisoraLogger(Path(td) / "timeout.log")
            log_to.configure(log_to_file=True)
            entered = threading.Event()
            release = threading.Event()

            def blocked_write(entry):
                entered.set()
                release.wait(timeout=0.3)

            log_to._write_entry_to_file = blocked_write  # type: ignore
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                for i in range(5):
                    log_to.info("File I/O", f"drop-{i}")  # noqa: PLE1205
                entered.wait(timeout=1.0)
                drained_to = log_to.close(timeout=0.05)
                release.set()
            self.assertFalse(drained_to)
            self.assertGreater(log_to.dropped_on_close_count, 0)


if __name__ == "__main__":
    unittest.main()
