"""Issue #46 DEC-26 contracts. All runtime tests are headless and fixture-local."""
from __future__ import annotations

import ast
from collections import namedtuple
import io
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
import weakref
from unittest.mock import Mock, patch

from core.mecab.config import MecabConfig, MecabResult, MecabToken, canonical_mecab_identity
from core.mecab.config import BACKEND_MODE_LABELS, READING_TARGET_LABELS, RENDER_STYLE_LABELS
from core.mecab.formatter import (
    MAX_CHUNK_BYTES,
    convert_reading,
    extract_reading_from_features,
    format_mecab_text,
    parse_feature_csv,
    split_protected_spans,
)
from core.mecab.python_backend import PythonMecabBackend
from core.mecab.runtime import MecabRuntime
from core.mecab.supervisor import (
    MecabProbeMetadata,
    MecabSupervisor,
    normalize_mecab_charset,
    parse_probe_output,
    validate_raw_user_path_no_reparse,
    validate_resolved_path_with_dotdot_no_reparse,
    validate_mecab_paths,
    inspect_pe_binary,
    _validate_win32_local_drive_path,
    _WorkerHandle,
    _spawn_win32_process,
)
from core.mecab.supervisor import RequestCancelledError
from core.raw_text_snapshot import transform_raw_text
from ui.ruby_layout import (
    RubyLayoutMetrics,
    compute_ruby_layout,
    extract_selected_inline,
    extract_selected_surface,
    hit_test_token,
)

ROOT = Path(__file__).resolve().parents[1]


class _FakeWorker:
    def __init__(self, *, rows=None, frames=None, stderr=b"", exit_code=None,
                 response_kind=None, no_response=False):
        import queue

        self.stdin_file = self
        self.line_queue = queue.Queue()
        self.stderr_tail = stderr.decode("utf-8", "replace")
        self.exit_code = exit_code
        self.charset = "utf-8"
        self.identity = "x|"
        self.effective_dic_identity = "dic"
        self.response_kind = response_kind
        self.no_response = no_response
        self.terminated = False
        self.writes = []
        self.closed = False
        self._rows = list(rows or ["word\t名詞,*,*,*,*,*,*,word,word\n".encode("utf-8")])
        self._frames = list(frames or [])

    def write(self, data):
        self.writes.append(data)
        if self.no_response:
            return
        if self.response_kind == "eof":
            self.line_queue.put(("eof", b""))
            return
        if self.response_kind == "oversize":
            self.line_queue.put(("oversize", b""))
            return
        frame = self._frames.pop(0) if self._frames else self._rows
        for row in frame:
            self.line_queue.put(("line", row))
        self.line_queue.put(("line", b"EOS\n"))

    def flush(self):
        pass

    def get_stderr_tail(self):
        return self.stderr_tail

    def wait_exit(self, timeout_sec):
        return self.exit_code

    def terminate(self, **_kwargs):
        self.terminated = True

    def close_stdin(self):
        self.closed = True


class TestMecabConfig(unittest.TestCase):
    class _ValueVar:
        def __init__(self, value):
            self.value = value

        def get(self):
            return self.value

        def set(self, value):
            self.value = value

    class _Widget:
        def __init__(self):
            self.options = {}

        def winfo_exists(self):
            return True

        def configure(self, **kwargs):
            self.options.update(kwargs)

    def _make_options_modal(self, committed):
        from ui.dialogs.options_modal import OptionsSettingsModal

        app = type("App", (), {})()
        app.mecab_config = committed
        modal = type("Modal", (), {})()
        modal._closing = False
        modal.app = app
        modal._mecab_vars = {
            "backend": self._ValueVar(BACKEND_MODE_LABELS[committed.backend]),
            "render_style": self._ValueVar(RENDER_STYLE_LABELS[committed.render_style]),
            "reading_target": self._ValueVar(READING_TARGET_LABELS[committed.reading_target]),
            "exe_path": self._ValueVar(committed.exe_path),
            "dic_dir": self._ValueVar(committed.dic_dir),
            "trusted": self._ValueVar(committed.is_exe_trusted),
            "ruby_scope": self._ValueVar("Kanji only"),
            "wakati": self._ValueVar(getattr(committed, "wakati_enabled", False)),
        }
        modal._mecab_suppress_draft_traces = False
        modal._mecab_hold_active = False
        modal._mecab_hold_token = object()
        modal._mecab_test_running = False
        modal._mecab_trust_cb = self._Widget()
        modal._mecab_test_btn = self._Widget()
        modal._mecab_status_label = self._Widget()
        modal._cancel_mecab_test = Mock()

        def set_status(text, **_kwargs):
            modal._mecab_status_label.configure(text=text)

        modal._set_mecab_status = Mock(side_effect=set_status)

        def set_spawn_hold(held, **_kwargs):
            modal._mecab_hold_active = held

        modal._set_mecab_spawn_hold = Mock(side_effect=set_spawn_hold)
        modal._build_mecab_candidate_config = lambda: OptionsSettingsModal._build_mecab_candidate_config(modal)
        modal._mecab_draft_matches_committed = lambda: OptionsSettingsModal._mecab_draft_matches_committed(modal)
        modal._sync_mecab_controls_state = lambda: OptionsSettingsModal._sync_mecab_controls_state(modal)
        return OptionsSettingsModal, modal

    def test_total_deserialization_and_enum_type_guards(self):
        for bad in (None, [], "bad", 3, {"backend": [], "exe_path": 7, "dic_dir": {},
                                              "trusted": "yes", "trusted_identity": 4,
                                              "render_style": [], "reading_target": {}}):
            cfg = MecabConfig.from_dict(bad)
            self.assertIsInstance(cfg, MecabConfig)
            self.assertIn(cfg.backend, ("auto", "mecab_exe", "python"))
            self.assertFalse(cfg.is_exe_trusted)

    def test_canonical_identity_is_non_resolving_and_trust_is_bound(self):
        missing = os.path.join(tempfile.gettempdir(), "mecab-does-not-exist", "..", "mecab.exe")
        ident = canonical_mecab_identity(missing, "")
        self.assertTrue(ident)
        cfg = MecabConfig.from_dict({"exe_path": missing, "trusted": True, "trusted_identity": ident})
        self.assertTrue(cfg.is_exe_trusted)
        mismatch = MecabConfig.from_dict({"exe_path": missing, "trusted": True,
                                          "trusted_identity": ident + "-other"})
        self.assertFalse(mismatch.is_exe_trusted)
        self.assertEqual(mismatch.trusted_identity, "")
        cleared = MecabConfig.from_dict({"exe_path": missing, "trusted": True, "trusted_identity": ident})
        cleared.exe_path = missing + ".changed"
        self.assertFalse(cleared.is_exe_trusted)

    def test_config_serialization_is_isolated_from_mtl(self):
        cfg = MecabConfig(exe_path="mecab.exe", backend="python", reading_target="romaji")
        data = cfg.to_dict()
        self.assertEqual(data["reading_target"], "romaji")
        self.assertNotIn("mtl", data)
        self.assertNotIn("active_engine", data)

    def test_s1_runtime_consent_fail_closed_and_draft_hold(self):
        cfg = MecabConfig(backend="mecab_exe", exe_path="mecab.exe", trusted=True)
        cfg.trusted_identity = cfg.current_identity
        runtime = MecabRuntime()
        try:
            with self.assertRaises(ValueError):
                runtime.require_exe_consent()
            runtime.sync_from_config(cfg)
            committed = runtime.config
            runtime.require_exe_consent(committed.current_identity)
            token = object()
            runtime.set_spawn_hold(token, True)
            with self.assertRaises(Exception):
                runtime.require_exe_consent()
            runtime.set_spawn_hold(token, False)
            runtime.require_exe_consent()
            self.assertTrue(runtime.config.is_exe_trusted)
            runtime.sync_from_config(MecabConfig(backend="mecab_exe", exe_path="other.exe"))
            with self.assertRaises(ValueError):
                runtime.require_exe_consent()
        finally:
            runtime.shutdown()

    def test_options_save_failure_keeps_committed_config(self):
        from ui.dialogs.options_modal import OptionsSettingsModal
        previous = MecabConfig(backend="python", render_style="inline")
        candidate = MecabConfig(backend="mecab_exe", exe_path="draft.exe")
        app = type("App", (), {})()
        app.mecab_config = previous
        app._save_user_prefs = lambda **_kwargs: False
        modal = type("Modal", (), {})()
        modal._closing = False
        modal.app = app
        modal._mecab_vars = {"backend": object()}
        modal._cancel_mecab_test = Mock()
        modal._build_mecab_candidate_config = lambda: candidate
        modal._set_mecab_status = Mock()
        modal._sync_mecab_controls_state = Mock()
        self.assertFalse(OptionsSettingsModal._save_mecab_settings(modal))
        self.assertIs(app.mecab_config, previous)
        modal._set_mecab_status.assert_called_once()

    def test_options_save_syncs_reverted_trusted_candidate_before_releasing_hold(self):
        from ui.dialogs.options_modal import OptionsSettingsModal
        committed = MecabConfig(backend="mecab_exe", exe_path="C:\\MeCab\\mecab.exe", trusted=True)
        committed.trusted_identity = committed.current_identity
        events = []
        runtime = MecabRuntime(committed)
        token = object()
        runtime.set_spawn_hold(token, True)
        app = type("App", (), {
            "_save_user_prefs": lambda self, **_kw: True,
            "_mecab_runtime": runtime,
        })()
        app.mecab_config = committed
        modal = type("Modal", (), {})()
        modal._closing = False
        modal.app = app
        modal._mecab_vars = {"backend": object()}
        modal._cancel_mecab_test = Mock()
        modal._build_mecab_candidate_config = lambda: committed
        modal._set_mecab_status = Mock()
        modal._sync_mecab_controls_state = Mock()
        real_sync = runtime.sync_from_config
        real_hold = runtime.set_spawn_hold
        def sync(candidate):
            events.append(("sync", candidate.current_identity))
            real_sync(candidate)
        runtime.sync_from_config = sync
        def release(held, **_kw):
            events.append(("release", held))
            real_hold(token, held)
        modal._set_mecab_spawn_hold = release
        app._on_mecab_config_committed = Mock(side_effect=lambda: events.append(("committed", None)))
        try:
            self.assertTrue(OptionsSettingsModal._save_mecab_settings(modal))
            self.assertEqual([event[0] for event in events], ["sync", "release", "committed"])
            app._on_mecab_config_committed.assert_called_once()
            self.assertIs(app.mecab_config, committed)
            runtime.require_exe_consent()
            meta = MecabProbeMetadata("utf-8", "dic", ("dic",))
            runtime.supervisor.ensure_worker_ready = Mock(return_value=meta)
            runtime.supervisor.tokenize_line = Mock(
                side_effect=lambda line, *_args, **_kwargs: ([(line, "")], meta))
            ok, message = runtime.test_configuration()
            self.assertTrue(ok, message)
            self.assertIn("OK (mecab_exe", message)
        finally:
            runtime.shutdown()

    def test_options_path_draft_revert_restores_saved_trust_and_releases_hold(self):
        from ui.dialogs.options_modal import OptionsSettingsModal

        committed = MecabConfig(
            backend="mecab_exe", exe_path="C:\\MeCab\\mecab.exe",
            dic_dir="C:\\MeCab\\dic", trusted=True,
        )
        committed.trusted_identity = committed.current_identity
        for key, changed_value in (("exe_path", "C:\\MeCab\\other.exe"),
                                   ("dic_dir", "C:\\MeCab\\other-dic")):
            with self.subTest(changed_path=key):
                _modal_class, modal = self._make_options_modal(committed)
                variable = modal._mecab_vars[key]
                variable.set(changed_value)
                OptionsSettingsModal._on_mecab_path_draft_edited(modal)
                self.assertFalse(modal._mecab_vars["trusted"].get())
                self.assertTrue(modal._mecab_hold_active)
                self.assertEqual(modal._mecab_test_btn.options["state"], "disabled")
                self.assertEqual(
                    modal._set_mecab_status.call_args.args[0],
                    "Path changed — confirm trust and click Save MeCab Settings.",
                )

                variable.set(getattr(committed, key))
                OptionsSettingsModal._on_mecab_path_draft_edited(modal)
                self.assertTrue(modal._mecab_vars["trusted"].get())
                self.assertFalse(modal._mecab_hold_active)
                modal._set_mecab_spawn_hold.assert_any_call(False)
                self.assertEqual(modal._mecab_status_label.options.get("text", ""), "")
                self.assertEqual(modal._mecab_test_btn.options["state"], "normal")

    def test_options_path_draft_edits_fail_closed_for_trust(self):
        from ui.dialogs.options_modal import OptionsSettingsModal

        trusted = MecabConfig(backend="mecab_exe", exe_path="C:\\MeCab\\mecab.exe", trusted=True)
        trusted.trusted_identity = trusted.current_identity
        for key, changed_value in (("exe_path", "C:\\MeCab\\other.exe"),
                                   ("dic_dir", "C:\\MeCab\\other-dic")):
            with self.subTest(committed_trusted=True, changed_path=key):
                _modal_class, modal = self._make_options_modal(trusted)
                modal._mecab_vars[key].set(changed_value)
                OptionsSettingsModal._on_mecab_path_draft_edited(modal)
                self.assertFalse(modal._mecab_vars["trusted"].get())
                self.assertTrue(modal._mecab_hold_active)

        untrusted = MecabConfig(backend="mecab_exe", exe_path="C:\\MeCab\\mecab.exe")
        _modal_class, modal = self._make_options_modal(untrusted)
        modal._mecab_vars["trusted"].set(True)  # Unsaved checkbox state cannot create S1 consent.
        modal._mecab_vars["exe_path"].set("C:\\MeCab\\other.exe")
        OptionsSettingsModal._on_mecab_path_draft_edited(modal)
        self.assertFalse(modal._mecab_vars["trusted"].get())
        modal._mecab_vars["exe_path"].set(untrusted.exe_path)
        OptionsSettingsModal._on_mecab_path_draft_edited(modal)
        self.assertFalse(modal._mecab_vars["trusted"].get())
        self.assertFalse(modal._mecab_hold_active)
        self.assertEqual(modal._mecab_test_btn.options["state"], "disabled")

    def test_options_path_revert_releases_path_hold_but_preserves_other_option_edit(self):
        from ui.dialogs.options_modal import OptionsSettingsModal

        committed = MecabConfig(
            backend="mecab_exe", exe_path="C:\\MeCab\\mecab.exe", trusted=True,
        )
        committed.trusted_identity = committed.current_identity
        _modal_class, modal = self._make_options_modal(committed)
        modal._mecab_vars["backend"].set(BACKEND_MODE_LABELS["python"])
        OptionsSettingsModal._on_mecab_option_draft_changed(modal)
        self.assertEqual(modal._mecab_test_btn.options["state"], "disabled")

        modal._mecab_vars["exe_path"].set("C:\\MeCab\\other.exe")
        OptionsSettingsModal._on_mecab_path_draft_edited(modal)
        self.assertTrue(modal._mecab_hold_active)
        self.assertEqual(modal._mecab_test_btn.options["state"], "disabled")

        modal._mecab_vars["exe_path"].set(committed.exe_path)
        OptionsSettingsModal._on_mecab_path_draft_edited(modal)
        self.assertFalse(modal._mecab_hold_active)
        modal._set_mecab_spawn_hold.assert_any_call(False)
        self.assertEqual(modal._mecab_status_label.options.get("text", ""), "")
        self.assertEqual(modal._mecab_test_btn.options["state"], "disabled")

        modal._mecab_vars["backend"].set(BACKEND_MODE_LABELS[committed.backend])
        OptionsSettingsModal._on_mecab_option_draft_changed(modal)
        self.assertEqual(modal._mecab_test_btn.options["state"], "normal")

    def test_cache_key_isolates_backend_executable_dictionary_charset_and_target(self):
        runtime = MecabRuntime(MecabConfig(backend="python"))
        try:
            base = runtime._cache_key_for_locked("文", "python", "hiragana")
            self.assertIsNotNone(base)
            self.assertNotEqual(base, runtime._cache_key_for_locked("文", "python", "katakana"))
            self.assertNotEqual(base, runtime._cache_key_for_locked("文", "mecab_exe", "hiragana",
                                                                     exe_identity="exe-a", probed_dic="dic-a",
                                                                     probed_charset="utf-8"))
            k1 = runtime._cache_key_for_locked("文", "mecab_exe", "hiragana", exe_identity="exe-a",
                                                probed_dic="dic-a", probed_charset="utf-8")
            for kwargs in ({"exe_identity": "exe-b", "probed_dic": "dic-a", "probed_charset": "utf-8"},
                           {"exe_identity": "exe-a", "probed_dic": "dic-b", "probed_charset": "utf-8"},
                           {"exe_identity": "exe-a", "probed_dic": "dic-a", "probed_charset": "cp932"}):
                self.assertNotEqual(k1, runtime._cache_key_for_locked("文", "mecab_exe", "hiragana", **kwargs))
        finally:
            runtime.shutdown()

    def test_fugashi_namedtuple_oov_kana_and_pron_are_empty(self):
        for size, kana_index in ((26, 17), (29, 20)):
            names = [f"field_{i}" for i in range(size)]
            names[9] = "pron"
            names[kana_index] = "kana"
            Feature = namedtuple(f"Feature{size}", names)
            values = ["*" for _ in range(size)]
            values[9] = None
            values[kana_index] = None
            feature = Feature(*values)
            node = type("Node", (), {"surface": "漢字", "feature": feature})()
            backend = PythonMecabBackend()
            backend._tagger, backend._kind = (lambda _line, n=node: [n]), "fugashi"
            try:
                rows, kind = backend.tokenize_line("漢字")
                self.assertEqual(kind, "python:fugashi")
                self.assertEqual(rows, [("漢字", "")])
                self.assertNotIn("None", repr(rows))
                rendered = format_mecab_text("漢字", lambda _line: rows)
                self.assertEqual(rendered.tokens[0].reading, "")
                self.assertFalse(rendered.tokens[0].has_ruby)
            finally:
                backend.shutdown()


class TestMecabFormatter(unittest.TestCase):
    @staticmethod
    def rows(text):
        return [(text, "" )]

    def test_live_tag_masker_splitter_empty_multiline_and_surface_parity(self):
        original = "前[rub:]空[/rub][rub:漢字\n読み][/rub][c]AABBCC[/c]\\n\r\n\r\n後"
        spans = split_protected_spans(original)
        self.assertEqual("".join(part for _, part in spans), original)
        protected = [part for kind, part in spans if kind == "protected"]
        self.assertIn("[rub:漢字", protected)
        self.assertIn("読み][/rub]", protected)
        self.assertIn("[rub:]空[/rub]", protected)
        sent = []
        result = format_mecab_text(original, lambda s: sent.append(s) or [(s, "")])
        self.assertEqual("".join(t.surface for t in result.tokens), original)
        self.assertEqual(result.clean_text, original)
        self.assertTrue(all("__M_" not in value for value in sent))
        self.assertEqual([t.surface for t in result.tokens if t.is_newline], ["\n", "\r\n", "\r\n"])
        eol_result = format_mecab_text("A\r\nB\rC\nD", lambda s: [(s, "")])
        self.assertEqual([t.surface for t in eol_result.tokens if t.is_newline], ["\r\n", "\r", "\n"])

    def test_euc_jp_ruby_and_unencodable_passthrough(self):
        sent = []
        original = "漢🙂字[rub:]文[/rub]\r[/rub]"
        result = format_mecab_text(original, lambda s: sent.append(s) or [(s, "")], charset="euc_jp")
        self.assertEqual(result.clean_text, original)
        self.assertEqual(sent, ["漢", "字"])

    def test_unicode_whitespace_controls_and_cp932_passthrough(self):
        original = "漢\u2003字\x01\ufeff🙂"
        called = []
        result = format_mecab_text(original, lambda s: called.append(s) or [(s, "")], charset="cp932")
        self.assertEqual("".join(t.surface for t in result.tokens), original)
        self.assertEqual(result.clean_text, original)
        self.assertEqual("".join(called), "漢字")
        self.assertIn("\u2003", [t.surface for t in result.tokens])
        self.assertIn("🙂", [t.surface for t in result.tokens])

    def test_chunks_features_and_quote_fallback(self):
        huge = "漢" * (MAX_CHUNK_BYTES + 20)
        seen = []
        result = format_mecab_text(huge, lambda s: seen.append(s) or [(s, "")])
        self.assertGreater(len(seen), 1)
        self.assertLessEqual(max(len(s.encode("utf-8")) for s in seen), MAX_CHUNK_BYTES)
        self.assertEqual(result.clean_text, "".join(t.surface for t in result.tokens))
        self.assertEqual(parse_feature_csv('名詞,"a,b",終'), ["名詞", "a,b", "終"])
        import csv
        with patch("core.mecab.formatter.csv.reader", side_effect=csv.Error("bad csv")):
            self.assertEqual(parse_feature_csv('a,"unterminated,b'), ['a', '"unterminated', 'b'])
        unidic26 = ["*"] * 26
        unidic26[6], unidic26[9], unidic26[17] = "WRONG-LFORM", "pron26", "kana26"
        unidic29 = ["*"] * 29
        unidic29[6], unidic29[9], unidic29[20] = "WRONG-LFORM", "pron29", "kana29"
        ipad = ["*"] * 8
        ipad[6], ipad[7] = "WRONG", "ipad-yomi"
        self.assertEqual(extract_reading_from_features(unidic26), "kana26")
        self.assertEqual(extract_reading_from_features(unidic29), "kana29")
        self.assertEqual(extract_reading_from_features(["*"] * 10), "")
        self.assertEqual(extract_reading_from_features(ipad), "ipad-yomi")
        self.assertEqual(extract_reading_from_features(unidic26, named_kana="named"), "named")

    def test_okurigana_and_four_reading_targets(self):
        for surface, reading in (("食べた", "タベタ"), ("ｶﾞ漢字", "がかんじ"),
                                 ("𠀀く", "かく"), ("𪛖る", "ある")):
            result = format_mecab_text(surface, lambda s, r=reading: [(s, r)])
            self.assertEqual(result.clean_text, surface)
            self.assertEqual("".join(t.surface for t in result.tokens), surface)
        kana_only = format_mecab_text("かな", lambda s: [(s, "かな")])
        self.assertFalse(any(t.has_ruby for t in kana_only.tokens))
        inflected = format_mecab_text("食べた", lambda s: [(s, "タベタ")])
        self.assertEqual([(t.surface, t.reading) for t in inflected.tokens if t.has_ruby], [("食", "た")])
        half_width = format_mecab_text("ｶﾞ漢字", lambda s: [(s, "がかんじ")])
        self.assertEqual(half_width.tokens[0].surface, "ｶﾞ")
        self.assertTrue(any(t.has_ruby and t.surface == "漢字" for t in half_width.tokens))
        for surface, reading in (("𠀀く", "かく"), ("𪛖る", "ある")):
            smp = format_mecab_text(surface, lambda s, r=reading: [(s, r)])
            self.assertTrue(any(t.has_ruby for t in smp.tokens), surface)
        self.assertEqual(convert_reading("まっちゃ", "romaji"), "matcha")
        self.assertEqual(convert_reading("あっ", "romaji"), "a'")
        self.assertEqual(convert_reading("こー", "romaji"), "koo")
        self.assertEqual(convert_reading("んあ", "romaji"), "n'a")
        self.assertEqual(convert_reading("んや", "romaji"), "n'ya")
        self.assertEqual(convert_reading("カナ", "hiragana"), "かな")
        self.assertEqual(convert_reading("かな", "katakana"), "カナ")
        wakati = format_mecab_text("猫犬", lambda _s: [("猫", "ねこ"), ("犬", "いぬ")],
                                   reading_target="wakati")
        self.assertEqual(wakati.inline_text, "猫 犬")


class TestMecabSupervisor(unittest.TestCase):
    @staticmethod
    def _write_pe(path: Path, machine: int, subsystem: int, *, dll: bool = False) -> None:
        import struct
        data = bytearray(512)
        data[:2] = b"MZ"
        struct.pack_into("<I", data, 0x3C, 0x80)
        data[0x80:0x84] = b"PE\0\0"
        opt_magic = 0x10B if machine == 0x014C else 0x20B
        characteristics = 0x0002 | (0x2000 if dll else 0)
        struct.pack_into("<HHIIIHH", data, 0x84, machine, 1, 0, 0, 0, 0xE0, characteristics)
        struct.pack_into("<H", data, 0x84 + 20, opt_magic)
        struct.pack_into("<H", data, 0x84 + 20 + 68, subsystem)
        path.write_bytes(data)

    def test_inspect_pe_and_adjacent_dll_synthetic_headers(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for machine in (0x014C, 0x8664):
                exe = root / f"mecab-{machine:x}.exe"
                self._write_pe(exe, machine, 3)
                self.assertEqual(inspect_pe_binary(exe, expect_dll=False, require_cui=True), machine)
            gui = root / "gui.exe"
            self._write_pe(gui, 0x014C, 2)
            with self.assertRaisesRegex(ValueError, "GUI"):
                inspect_pe_binary(gui, expect_dll=False, require_cui=True)
            dll_exe = root / "dll.exe"
            self._write_pe(dll_exe, 0x014C, 3, dll=True)
            with self.assertRaisesRegex(ValueError, "DLL"):
                inspect_pe_binary(dll_exe, expect_dll=False, require_cui=True)

            exe = root / "bin" / "mecab.exe"
            exe.parent.mkdir()
            self._write_pe(exe, 0x8664, 3)
            adjacent = exe.parent / "libmecab.dll"
            self._write_pe(adjacent, 0x8664, 2, dll=True)
            rc = exe.parent / "mecabrc"
            rc.write_text("", encoding="utf-8")
            self.assertEqual(validate_mecab_paths(str(exe)), (exe, None, str(rc)))
            self._write_pe(adjacent, 0x014C, 2, dll=True)
            with self.assertRaisesRegex(ValueError, "architecture"):
                validate_mecab_paths(str(exe))

    def test_win32_path_root_contract_is_platform_independent(self):
        invalid = (r"\\server\share\mecab.exe", r"\\?\C:\mecab.exe",
                   r"\\.\C:\mecab.exe", r"\foo\bar", "C:foo")
        for bad in invalid:
            with self.subTest(path=bad), self.assertRaises(ValueError):
                _validate_win32_local_drive_path(bad, "MeCab")
        _validate_win32_local_drive_path(r"C:\MeCab\mecab.exe", "MeCab")
        with patch("core.mecab.supervisor.sys.platform", "win32"), \
             patch("core.mecab.supervisor.os.path.isabs", return_value=True), \
             patch("core.mecab.supervisor._is_reparse_point", return_value=False):
            for bad in invalid:
                with self.subTest(raw_path=bad), self.assertRaises(ValueError):
                    validate_raw_user_path_no_reparse(bad, "MeCab")
                with self.subTest(resolved_path=bad), self.assertRaises(ValueError):
                    validate_resolved_path_with_dotdot_no_reparse(bad, "MeCab")
            self.assertTrue(validate_raw_user_path_no_reparse(r"C:\MeCab\mecab.exe", "MeCab"))
            with patch("core.mecab.supervisor._split_raw_path_parts",
                       return_value=("C:\\", ["MeCab", "bin", "mecab.exe"])):
                self.assertTrue(validate_resolved_path_with_dotdot_no_reparse(
                    r"C:\MeCab\bin\mecab.exe", "MeCab"))

    def test_wait_exit_cancel_and_stop_worker_are_prompt(self):
        killed = threading.Event()
        entered = threading.Event()

        def wait_exit(_timeout, cancel_event=None):
            entered.set()
            while not killed.is_set():
                if cancel_event is not None and cancel_event.wait(0.01):
                    raise RequestCancelledError("cancelled")
            return None

        handle = _WorkerHandle(generation=1, identity="probe", stdin_file=io.BytesIO(),
                               stdout_file=io.BytesIO(), stderr_file=None,
                               kill_fn=killed.set, wait_exit_fn=wait_exit)
        cancel = threading.Event()
        errors = []
        waiter = threading.Thread(target=lambda: self._capture_wait_error(handle, cancel, errors))
        waiter.start()
        self.assertTrue(entered.wait(1))
        cancel.set()
        waiter.join(0.5)
        self.assertFalse(waiter.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], RequestCancelledError)

        stalled = _WorkerHandle(generation=2, identity="probe", stdin_file=io.BytesIO(),
                                stdout_file=io.BytesIO(), stderr_file=None,
                                kill_fn=killed.set, wait_exit_fn=wait_exit)
        supervisor = MecabSupervisor()
        supervisor._active_probe = stalled
        start = time.monotonic()
        supervisor.stop_worker()
        self.assertLess(time.monotonic() - start, 0.5)
        self.assertTrue(stalled._closed)
        supervisor.shutdown()

        shutdown_handle = _WorkerHandle(generation=3, identity="probe", stdin_file=io.BytesIO(),
                                        stdout_file=io.BytesIO(), stderr_file=None,
                                        kill_fn=threading.Event().set, wait_exit_fn=wait_exit)
        supervisor = MecabSupervisor()
        supervisor._active_probe = shutdown_handle
        start = time.monotonic()
        supervisor.shutdown()
        self.assertLess(time.monotonic() - start, 0.75)
        self.assertTrue(shutdown_handle._closed)

    @unittest.skipUnless(sys.platform == "win32", "real Win32 process wait/kill race")
    def test_win32_spawn_wait_exit_is_cancelled_by_concurrent_kill(self):
        worker = _spawn_win32_process(
            1, Path(sys.executable), [sys.executable, "-c", "import time; time.sleep(30)"],
            "dec26-wait-kill-test", name_prefix="MisoraMecabWaitTest",
        )
        errors = []
        entered = threading.Event()
        def wait():
            entered.set()
            try:
                worker.wait_exit(20)
            except Exception as exc:
                errors.append(exc)
        thread = threading.Thread(target=wait)
        thread.start()
        self.assertTrue(entered.wait(1))
        start = time.monotonic()
        worker.terminate()
        thread.join(1)
        self.assertLess(time.monotonic() - start, 1)
        self.assertFalse(thread.is_alive())

    def test_probe_and_worker_spawns_are_fenced_by_generation(self):
        entered, release = threading.Event(), threading.Event()
        spawned_probe, spawned_worker = [], []

        def probe_spawn(*_args, **_kwargs):
            entered.set()
            self.assertTrue(release.wait(2))
            h = _WorkerHandle(generation=1, identity="probe", stdin_file=io.BytesIO(),
                              stdout_file=io.BytesIO(), stderr_file=None, kill_fn=lambda: None)
            h.line_queue.put(("eof", None))
            spawned_probe.append(h)
            return h

        supervisor = MecabSupervisor()
        errors = []
        with patch("core.mecab.supervisor.validate_mecab_paths",
                   return_value=(Path("mecab.exe"), None, "")), \
             patch("core.mecab.supervisor._spawn_win32_mecab_probe", side_effect=probe_spawn), \
             patch("core.mecab.supervisor.parse_probe_output",
                   return_value=MecabProbeMetadata("utf-8", "dic", ("dic",))):
            thread = threading.Thread(target=lambda: self._capture_probe_error(supervisor, errors))
            thread.start()
            self.assertTrue(entered.wait(1))
            supervisor.stop_worker()
            release.set()
            thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertTrue(errors)
        self.assertIsInstance(errors[0], RequestCancelledError)
        self.assertEqual(len(spawned_probe), 1)
        self.assertTrue(spawned_probe[0]._closed)

        entered.clear()
        release.clear()
        def worker_spawn(*_args, **_kwargs):
            entered.set()
            self.assertTrue(release.wait(2))
            worker = _FakeWorker()
            spawned_worker.append(worker)
            return worker
        supervisor = MecabSupervisor(
            spawner=worker_spawn,
            prober=lambda *_a, **_kw: MecabProbeMetadata("utf-8", "dic", ("dic",)),
        )
        errors.clear()
        def ensure():
            try:
                supervisor.ensure_worker_ready("mecab.exe", consent_checker=lambda: None)
            except Exception as exc:
                errors.append(exc)
        thread = threading.Thread(target=ensure)
        thread.start()
        self.assertTrue(entered.wait(1))
        supervisor.stop_worker()
        release.set()
        thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertTrue(errors)
        self.assertIsInstance(errors[0], RequestCancelledError)
        self.assertEqual(len(spawned_worker), 1)
        self.assertTrue(spawned_worker[0].terminated)
        supervisor.shutdown()

    @staticmethod
    def _capture_probe_error(supervisor, errors):
        try:
            supervisor.probe_dictionary_metadata("mecab.exe", consent_checker=lambda: None)
        except Exception as exc:
            errors.append(exc)

    @staticmethod
    def _capture_wait_error(handle, cancel, errors):
        try:
            handle.wait_exit(10, cancel_event=cancel)
        except Exception as exc:
            errors.append(exc)

    def test_raw_path_traversal_and_reparse_rejection(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with self.assertRaises(ValueError):
                validate_raw_user_path_no_reparse(str(root / ".." / "x"), "exe")
            target = root / "real"
            target.mkdir()
            link = root / "symlink"
            link.mkdir()
            userdic = root / "userdic"
            userdic.mkdir()
            with patch("core.mecab.supervisor._is_reparse_point",
                       side_effect=lambda p: Path(p).name in {"symlink", "userdic"}):
                with self.assertRaises(ValueError):
                    validate_raw_user_path_no_reparse(str(link / "file.exe"), "exe")
                with self.assertRaises(ValueError):
                    validate_raw_user_path_no_reparse(str(root / "userdic" / "sys.dic"), "userdic")
                with self.assertRaises(ValueError):
                    validate_resolved_path_with_dotdot_no_reparse(str(link / ".." / "real"), "dic")

    def test_charset_aliases_and_raw_probe_validation(self):
        self.assertEqual(normalize_mecab_charset("SHIFT-JIS"), "cp932")
        self.assertEqual(normalize_mecab_charset("sjis"), "cp932")
        with tempfile.TemporaryDirectory() as td:
            dic = Path(td) / "sys.dic"
            dic.write_bytes(b"x")
            raw = [b"charset: SHIFT-JIS\n", f"filename: {dic}\n".encode("ascii")]
            meta = parse_probe_output(raw, 0)
            self.assertEqual(meta.charset, "cp932")
            self.assertIn(os.path.normcase(str(dic)), meta.effective_dic_identity)
            self.assertEqual(parse_probe_output(raw, 1).charset, "cp932")
            with self.assertRaises(ValueError):
                parse_probe_output(raw, 2)
            with self.assertRaises(ValueError):
                parse_probe_output([b"charset: \xff\n", raw[1]], 0)

    def test_mecabrc_fallback_order_and_pe_contract_call(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exe = root / "bin" / "mecab.exe"
            exe.parent.mkdir()
            exe.write_bytes(b"MZ")
            bin_rc = exe.parent / "mecabrc"
            etc_rc = root / "etc" / "mecabrc"
            bin_rc.write_text("bin", encoding="utf-8")
            etc_rc.parent.mkdir()
            etc_rc.write_text("etc", encoding="utf-8")
            with patch("core.mecab.supervisor.inspect_pe_binary", return_value=0x8664) as pe:
                exe_p, dic, rc = validate_mecab_paths(str(exe))
                self.assertEqual(exe_p, exe)
                self.assertIsNone(dic)
                self.assertEqual(Path(rc), bin_rc)
                pe.assert_called_once_with(exe, expect_dll=False, require_cui=True)
            bin_rc.unlink()
            with patch("core.mecab.supervisor.inspect_pe_binary", return_value=0x014C):
                self.assertEqual(Path(validate_mecab_paths(str(exe))[2]), etc_rc)

    def test_probe_dotdot_segment_validation(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "bin").mkdir()
            dic = root / "dic" / "ipadic" / "sys.dic"
            dic.parent.mkdir(parents=True)
            dic.write_bytes(b"x")
            allowed = str(root / "bin" / ".." / "dic" / "ipadic" / "sys.dic")
            raw = [b"charset: UTF-8\n", f"filename: {allowed}\n".encode()]
            self.assertTrue(parse_probe_output(raw, 0).dic_filenames)
            link = root / "symlink"
            link.mkdir()
            bad = str(link / ".." / "real" / "sys.dic")
            with patch("core.mecab.supervisor._is_reparse_point", side_effect=lambda p: Path(p).name == "symlink"):
                with self.assertRaises(ValueError):
                    validate_resolved_path_with_dotdot_no_reparse(bad, "dic")

    def test_worker_continuous_stderr_drain_and_unbuffered_stdout_reader(self):
        stdout = io.BytesIO(b"row\tfeature\nEOS\n")
        stderr = io.BytesIO(b"x" * 20000)
        worker = _WorkerHandle(generation=1, identity="test", stdin_file=io.BytesIO(),
                               stdout_file=stdout, stderr_file=stderr, kill_fn=lambda: None)
        worker._stdout_thread.join(timeout=2)
        worker._stderr_thread.join(timeout=2)
        self.assertTrue(stdout.closed)
        self.assertTrue(stderr.closed)
        self.assertLess(len(worker.get_stderr_tail()), 20000)
        self.assertGreater(len(worker.get_stderr_tail()), 0)

    def test_tokenize_rejects_record_delimiters_and_s1_spawn_race(self):
        made = []
        def spawn(*_a, **_kw):
            worker = _FakeWorker()
            made.append(worker)
            return worker
        supervisor = MecabSupervisor(spawner=spawn, prober=lambda *_a, **_kw:
                                     MecabProbeMetadata("utf-8", "dic", ("dic",)))
        try:
            for line in ("a\rb", "a\nb", "a\x00b"):
                with self.assertRaises(ValueError):
                    supervisor.tokenize_line(line, "x", consent_checker=lambda: None)
            checks = [0]
            def consent():
                checks[0] += 1
                if checks[0] >= 4:
                    raise PermissionError("consent revoked")
            with patch("core.mecab.supervisor.validate_mecab_paths",
                return_value=(Path("mecab.exe"), None, "")):
                with self.assertRaises(PermissionError):
                    supervisor.tokenize_line("word", "x", consent_checker=consent, timeout_sec=1)
            self.assertTrue(made)
            self.assertTrue(made[0].terminated)
            self.assertEqual(made[0].writes, [])
        finally:
            supervisor.shutdown()

    def test_chunked_stdout_large_stderr_and_queued_cancel_retains_worker(self):
        worker = _FakeWorker(stderr=b"e" * 20000, frames=[
            [f"w{i}\t名詞,*,*,*,*,*,*,w{i},w{i}\n".encode() for i in range(4000)],
            ["next\t名詞,*,*,*,*,*,*,next,next\n".encode("utf-8")],
        ])
        supervisor = MecabSupervisor(spawner=lambda *_a, **_kw: worker,
                                     prober=lambda *_a, **_kw: MecabProbeMetadata("utf-8", "dic", ("dic",)))
        try:
            rows, _ = supervisor.tokenize_line("many", "x", consent_checker=lambda: None, timeout_sec=3)
            self.assertEqual(len(rows), 4000)
            self.assertGreater(len(worker.stderr_tail), 16384)
            cancel = threading.Event()
            cancel.set()
            with self.assertRaises(Exception):
                supervisor.tokenize_line("cancelled", "x", consent_checker=lambda: None,
                                         cancel_event=cancel, timeout_sec=1)
            self.assertFalse(worker.terminated)
            rows2, _ = supervisor.tokenize_line("next", "x", consent_checker=lambda: None, timeout_sec=1)
            self.assertEqual(rows2[0][0], "next")
            self.assertEqual(len(worker.writes), 2)
        finally:
            supervisor.shutdown()

    def test_timeout_eof_and_oversize_evict_worker(self):
        for worker, error in ((_FakeWorker(no_response=True), TimeoutError),
                              (_FakeWorker(response_kind="eof"), RuntimeError),
                              (_FakeWorker(response_kind="oversize"), ValueError)):
            supervisor = MecabSupervisor(spawner=lambda *_a, w=worker, **_kw: w,
                                         prober=lambda *_a, **_kw: MecabProbeMetadata("utf-8", "dic", ("dic",)))
            try:
                with patch("core.mecab.supervisor.validate_mecab_paths",
                           return_value=(Path("mecab.exe"), None, "")):
                    with self.assertRaises(error):
                        supervisor.tokenize_line("text", "x", consent_checker=lambda: None, timeout_sec=0.5)
                self.assertTrue(worker.terminated)
            finally:
                supervisor.shutdown()

    def test_idle_timer_generation_guard_and_shutdown(self):
        worker = _FakeWorker()
        supervisor = MecabSupervisor(idle_timeout_sec=1, spawner=lambda *_a, **_kw: worker,
                                     prober=lambda *_a, **_kw: MecabProbeMetadata("utf-8", "dic", ("dic",)))
        # Stale timer callbacks from a prior generation must not stop a newer worker.
        supervisor._generation = 2
        supervisor._worker = worker
        supervisor._on_idle_timeout(1, 0)
        self.assertFalse(worker.terminated)
        supervisor.shutdown()
        self.assertTrue(supervisor._shutting_down)

    @unittest.skipUnless(sys.platform == "win32", "real Win32 Job Object process-tree test")
    def test_real_win32_job_object_kills_grandchild(self):
        script = (
            "import subprocess,sys,time; "
            "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
            "print(p.pid, flush=True); time.sleep(60)"
        )
        worker = _spawn_win32_process(1, Path(sys.executable), [sys.executable, "-c", script],
                                      "dec26-job-object-test", name_prefix="MisoraMecabTest")
        try:
            kind, data = worker.line_queue.get(timeout=10)
            self.assertEqual(kind, "line")
            grandchild_pid = int(data.strip())
        finally:
            worker.terminate()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                os.kill(grandchild_pid, 0)
            except OSError:
                break
            time.sleep(0.05)
        else:
            self.fail(f"grandchild PID {grandchild_pid} survived Job Object termination")


class TestMecabRuntimeAndLayout(unittest.TestCase):
    def test_shutdown_while_native_lock_is_held(self):
        runtime = MecabRuntime(MecabConfig(backend="python"))
        with runtime.python_backend._lock:
            closer = threading.Thread(target=runtime.shutdown, daemon=True)
            closer.start()
            closer.join(timeout=2)
            self.assertFalse(closer.is_alive())


    def test_stop_fences_active_and_multislot_queue_but_on_replacement_is_latest_wins(self):
        runtime = MecabRuntime(MecabConfig(backend="none"))
        entered, release = threading.Event(), threading.Event()
        calls, callbacks = [], []
        def tokenize(text, **_kwargs):
            calls.append(text)
            if text == "active":
                entered.set()
                release.wait(2)
            return MecabResult((), text, text, "none", "hiragana"), None
        runtime._tokenize_sync_internal = tokenize
        try:
            runtime.request_async("active", "active", callbacks.append)
            self.assertTrue(entered.wait(1))
            for i in range(8):
                runtime.request_async(f"slot-{i}", f"queued-{i}", callbacks.append)
            runtime.stop_worker("disable")
            release.set()
            deadline = time.monotonic() + 2
            while runtime.has_pending_work() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertFalse(runtime.has_pending_work())
            self.assertEqual(calls, ["active"])
            self.assertEqual(callbacks, [])

            entered.clear()
            release.clear()
            calls.clear()
            runtime.request_async("active", "active", callbacks.append)
            self.assertTrue(entered.wait(1))
            runtime.request_async("same-slot", "superseded", callbacks.append)
            runtime.request_async("same-slot", "latest", callbacks.append)
            release.set()
            deadline = time.monotonic() + 2
            while runtime.has_pending_work() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(calls, ["active", "latest"])
        finally:
            release.set()
            runtime.shutdown()

    def test_ensure_worker_before_cp932_format_and_cached_python_probe(self):
        from core.mecab.supervisor import MecabProbeMetadata
        cfg = MecabConfig(backend="mecab_exe", exe_path="mecab.exe", trusted=True)
        cfg.trusted_identity = cfg.current_identity
        supervisor = Mock()
        supervisor.ensure_worker_ready.return_value = MecabProbeMetadata("cp932", "dic", ("dic",))
        supervisor.tokenize_line.return_value = ([ ("🙂", "") ], MecabProbeMetadata("cp932", "dic", ("dic",)))
        runtime = MecabRuntime(cfg, supervisor=supervisor)
        order = []
        real_formatter = format_mecab_text
        try:
            with patch("core.mecab.runtime.format_mecab_text",
                       side_effect=lambda *a, **kw: order.append(("format", kw["charset"])) or
                       real_formatter(*a, **kw)):
                runtime._tokenize_sync_internal("🙂")
            self.assertEqual(order, [("format", "cp932")])
            supervisor.ensure_worker_ready.assert_called_once()
        finally:
            runtime.shutdown()

        runtime = MecabRuntime(MecabConfig(backend="python"))
        try:
            with patch("core.mecab.runtime.detect_python_backend", return_value=(True, "fugashi")) as detect:
                runtime.sync_from_config(MecabConfig(backend="python"))
                detect.reset_mock()
                runtime._put_cached_locked(runtime._cache_key_for_locked("x", "python", "hiragana"),
                                           MecabResult((), "x", "x", "python", "hiragana"))
                self.assertIsNotNone(runtime.get_cached("x"))
                detect.assert_not_called()
                runtime.sync_from_config(MecabConfig(backend="python"))
                detect.assert_called_once()
        finally:
            runtime.shutdown()

    def test_convert_reading_small_kana_ka_and_ke(self):
        self.assertEqual(convert_reading("一ヵ月", "romaji"), "一ka月")
        self.assertEqual(convert_reading("一ヶ月", "romaji"), "一ke月")

    def test_cancelled_jobs_do_not_retain_slot_keys_and_error_toasts_deduplicate(self):
        runtime = MecabRuntime(MecabConfig(backend="none"))
        entered, release = threading.Event(), threading.Event()
        called = []
        invocations = []
        def tokenize(_text, **_kwargs):
            invocations.append(_text)
            entered.set()
            release.wait(2)
            raise RequestCancelledError("cancel")
        runtime._tokenize_sync_internal = tokenize
        try:
            runtime.request_async("raw_text", "same", called.append)
            self.assertTrue(entered.wait(1))
            runtime.stop_worker()
            release.set()
            deadline = time.monotonic() + 2
            while runtime.has_pending_work() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertFalse(runtime.has_pending_work())
            self.assertEqual(called, [])
            entered.clear()
            release.clear()
            runtime.request_async("raw_text", "same", called.append)
            self.assertTrue(entered.wait(1))
            self.assertEqual(invocations, ["same", "same"])
        finally:
            release.set()
            runtime.shutdown()

        import misora
        class QueueRuntime:
            def __init__(self, results): self.results = list(results)
            def drain_completed(self): return self.results
            def has_pending_work(self): return False
        err = MecabResult((), "x", "x", "error", "hiragana", error="same error")
        ok = MecabResult((), "x", "x", "python", "hiragana")
        surfaced = []
        host = type("Host", (), {})()
        host._destroyed = False
        host._mecab_runtime = QueueRuntime([(lambda _r: None, err), (lambda _r: None, err),
                                             (lambda _r: None, ok), (lambda _r: None, err)])
        host.show_toast = lambda message, **_kw: surfaced.append(message)
        misora.MisoraApp._poll_mecab_queue(host)
        self.assertEqual(surfaced, ["MeCab: same error", "MeCab: same error"])

    def test_disabling_mecab_clears_all_surface_inflight_keys_and_options_cancel_releases_hold(self):
        from ui.dual_view import DualViewController
        from ui.mixins.bottom_dock import BottomDockMixin
        runtime = Mock()
        app = type("App", (), {})()
        app.var_raw_text_transform = type("Var", (), {"get": lambda self: "Original"})()
        app._mecab_runtime = runtime
        app._mecab_raw_text_inflight = ("same",)
        app._mecab_raw_text_gen = 4
        app._sync_raw_text_mecab_button = Mock()
        app._refresh_raw_text_panel = Mock()
        BottomDockMixin._on_raw_text_transform_var_changed(app)
        self.assertIsNone(app._mecab_raw_text_inflight)

        dual = type("Dual", (), {
            "app": app, "destroyed": False, "_dual_source_inflight": ("same",),
            "_dual_source_gen": 3, "_as_slot_inflight": {"slot": ("same",)},
            "refresh_source": Mock(), "_sync_pool_cards": Mock(),
        })()
        DualViewController._on_transform_changed(dual)
        self.assertIsNone(dual._dual_source_inflight)
        self.assertEqual(dual._as_slot_inflight, {})
        runtime.stop_worker.assert_called()

        from ui.dialogs.options_modal import OptionsSettingsModal
        modal = type("Modal", (), {
            "_cancel_mecab_test": Mock(), "_set_mecab_spawn_hold": Mock(),
            "_trace_ids": [], "_tooltips": [], "_page": None,
            "_appearance_vars": {}, "_color_vars": {}, "_color_buttons": {},
            "_ql_vars": {}, "_ql_entries": {}, "_ql_target_labels": {},
            "_ql_status_labels": {}, "_pa03_icon_refs": {}, "_mecab_vars": {},
        })()
        for attr in ("_ext_editor_var", "_ext_editor_entry", "_ext_editor_browse_btn",
                     "_ext_editor_clear_btn", "_ext_editor_tooltip", "_ql_feedback_label",
                     "_ql_save_btn", "_ql_reset_btn", "_mtl_scroll_canvas", "_mecab_test_btn",
                     "_mecab_save_btn", "_mecab_trust_cb", "_mecab_status_label"):
            setattr(modal, attr, None)
        OptionsSettingsModal._clear_page(modal)
        modal._cancel_mecab_test.assert_called_once()
        modal._set_mecab_spawn_hold.assert_called_once_with(False)

    def test_python_backend_serializes_concurrent_parses(self):
        backend = PythonMecabBackend()
        active = 0
        peak = 0
        lock = threading.Lock()
        class Tagger:
            def __call__(self, line):
                nonlocal active, peak
                with lock:
                    active += 1
                    peak = max(peak, active)
                time.sleep(.01)
                with lock:
                    active -= 1
                return []
        backend._tagger, backend._kind = Tagger(), "fugashi"
        threads = [threading.Thread(target=backend.tokenize_line, args=("text",)) for _ in range(6)]
        for t in threads: t.start()
        for t in threads: t.join()
        self.assertEqual(peak, 1)
        backend.shutdown()

    def test_ui_cache_miss_does_not_import_mecab_and_metadata_survives_stop(self):
        runtime = MecabRuntime(MecabConfig(backend="python"))
        try:
            with patch("core.raw_text_snapshot.importlib.import_module") as imp:
                self.assertEqual(transform_raw_text("原文", {"mecab_runtime": runtime}, "MeCab"), "原文")
                imp.assert_not_called()
            cfg = MecabConfig(backend="mecab_exe", exe_path="mecab.exe", trusted=True)
            cfg.trusted_identity = cfg.current_identity
            runtime.sync_from_config(cfg)
            with runtime._state_lock:
                runtime._record_probe_metadata_locked(cfg.current_identity,
                    MecabProbeMetadata("utf-8", "dic-1", ("dic-1",)))
            runtime.stop_worker()
            self.assertEqual(runtime._last_probed_dic, "dic-1")
            self.assertEqual(runtime._last_probed_charset, "utf-8")
            with runtime._state_lock:
                runtime._record_probe_metadata_locked(cfg.current_identity,
                    MecabProbeMetadata("cp932", "dic-2", ("dic-2",)))
            self.assertFalse(runtime._lru_cache)
        finally:
            runtime.shutdown()

    def test_pending_work_shutdown_weakref_and_error_dedup_basics(self):
        import gc
        runtime = MecabRuntime(MecabConfig(backend="none"))
        class Host:
            pass
        host = Host()
        host_ref = weakref.ref(host)
        callback = lambda _result, owner=host: getattr(owner, "alive", True)
        try:
            runtime.request_async("slot", "x", lambda _r: None)
            self.assertTrue(runtime.has_pending_work())
            runtime._completed_queue.put((callback, MecabResult((), "", "", "", "hiragana")))
            del callback
            del host
            self.assertIsNotNone(host_ref())
            runtime.shutdown()
            gc.collect()
            self.assertIsNone(host_ref())
            self.assertIsNone(runtime.request_async("later", "y", lambda _r: None))
            self.assertFalse(runtime.has_pending_work())
        finally:
            runtime.shutdown()

    def test_has_pending_work_tracks_queued_inflight_and_completion(self):
        runtime = MecabRuntime()
        cb = lambda _r: None
        result = MecabResult((), "", "", "", "hiragana")
        try:
            self.assertFalse(runtime.has_pending_work())
            runtime._pending_slots["queued"] = ("x", cb, 0)
            self.assertTrue(runtime.has_pending_work())
            runtime._pending_slots.clear()
            runtime._in_flight_count = 1
            self.assertTrue(runtime.has_pending_work())
            runtime._in_flight_count = 0
            runtime._completed_queue.put((cb, result))
            self.assertTrue(runtime.has_pending_work())
            runtime.drain_completed()
            self.assertFalse(runtime.has_pending_work())
            runtime.shutdown()
            self.assertIsNone(runtime.request_async("later", "y", lambda _r: None))
            self.assertFalse(runtime.has_pending_work())
        finally:
            runtime.shutdown()

    def test_ruby_layout_wrap_center_hit_test_and_selection(self):
        tokens = (MecabToken("漢", "かん", True), MecabToken("字", "じ", True),
                  MecabToken("\n", is_newline=True), MecabToken("abc"))
        layout = compute_ruby_layout(tokens, 60, lambda s: len(s) * 12, lambda s: len(s) * 6,
                                     RubyLayoutMetrics(18, 8, pad_x=4, pad_y=3))
        self.assertGreaterEqual(layout.line_count, 2)
        item = layout.items[0]
        self.assertLessEqual(abs((item.base_x + item.base_w / 2) -
                                 (item.ruby_x + item.ruby_w / 2)), 0.01)
        self.assertEqual(hit_test_token(layout, item.base_x + 1, item.base_y + 1), 0)
        self.assertEqual(extract_selected_surface(layout, 0, 3), "漢字\nabc")
        self.assertEqual(extract_selected_inline(layout, 0, 3), "漢(かん)字(じ)\nabc")
        huge = compute_ruby_layout((MecabToken("超長い文字列"),), 40, lambda s: len(s) * 10,
                                   lambda s: 0, RubyLayoutMetrics(18, 8))
        self.assertEqual(huge.line_count, 1)
        self.assertEqual(huge.items[0].x, 8)


class TestMecabIntegrationAndGovernance(unittest.TestCase):
    def read(self, path):
        return (ROOT / path).read_text(encoding="utf-8-sig")

    def test_host_routing_fallback_pool_and_refresh_dedup_contracts(self):
        dock = self.read("ui/mixins/bottom_dock.py")
        dual = self.read("ui/dual_view.py")
        self.assertIn('cfg.reading_target != "none"', dock)
        self.assertIn('cfg.render_style == "ruby"', dock)
        self.assertIn('"text"', dock)
        all_script = self.read("ui/mixins/all_script_view.py")
        self.assertIn("dual.populate_pool_card_source(card, box_idx)", all_script)
        self.assertLess(all_script.find("dual.populate_pool_card_source(card, box_idx)"),
                        all_script.find('itemconfigure(card.win_id, state="normal"'))
        self.assertIn("bound_box_idx == box_index", dual)
        self.assertIn("_mecab_raw_text_inflight", dock)
        self.assertIn("_dual_source_inflight", dual)
        self.assertIn("_as_slot_inflight", dual)

    def test_docs_and_scope_locks(self):
        decisions = self.read("docs/project/DECISIONS.md")
        spec = self.read("docs/specs/TECHNICAL_SPEC.md")
        feature = self.read("docs/project/FEATURES.md")
        arch = self.read("docs/architecture/ARCHITECTURE.md")
        for doc in (decisions, spec):
            self.assertIn("DEC-26", doc)
            self.assertIn("not a security sandbox", doc.lower())
            self.assertIn("Tier-1", doc)
        self.assertIn("Exactly one `tk.Tk()` root", spec)
        self.assertIn("DEC-25", decisions)
        self.assertIn("MeCab Render-Only Furigana & Dual-Backend Tokenizer", feature)
        self.assertIn("PROJECT-LEAD-GO", feature)
        for marker in ("PA-05b2", "PA-05c", "PA-06", "Q-18"):
            self.assertIn(marker, self.read("docs/project/FEATURES.md"))
        self.assertIn("120 s", decisions)
        self.assertIn("Commit zero MeCab binaries or dictionaries", decisions)
        self.assertIn("If `dic_dir` is empty, validation fails closed unless an adjacent", decisions)
        self.assertIn("canonical_mecab_identity` does not hash `mecabrc`", decisions)
        self.assertIn("canonical_mecab_identity` does not hash `mecabrc`", spec)
        for module in ("core/mecab/", "config.py", "formatter.py", "supervisor.py", "python_backend.py",
                       "runtime.py", "ui/ruby_layout.py", "ui/ruby_view.py"):
            self.assertIn(module, arch)

    def test_static_import_version_production_scope_and_ci_pins(self):
        files = ["core/mecab/__init__.py", "core/mecab/config.py", "core/mecab/formatter.py",
                 "core/mecab/supervisor.py", "core/mecab/python_backend.py", "core/mecab/runtime.py",
                 "ui/ruby_layout.py", "ui/ruby_view.py"]
        for rel in files:
            tree = ast.parse(self.read(rel), filename=rel)
            for node in tree.body:
                self.assertFalse(isinstance(node, ast.Import) and any(a.name == "misora" for a in node.names), rel)
                self.assertFalse(isinstance(node, ast.ImportFrom) and node.module == "misora", rel)
        self.assertNotIn("import tkinter", self.read("ui/ruby_layout.py"))
        import re
        import core.mtl_engine as mtl_engine
        m = re.search(r'^__version__\s*=\s*"(\d+\.\d+\.\d+(?:\.\d+)?)"\s*$', self.read("__init__.py"), re.M)
        self.assertIsNotNone(m, "Root __init__.py must declare a valid single-source __version__")
        self.assertEqual(mtl_engine.APP_VERSION, m.group(1))
        self.assertIn("permissions:\n  contents: read", self.read(".github/workflows/ci-headless.yml"))
        ci = self.read(".github/workflows/ci-headless.yml")
        self.assertIn("-m tests.run_tier", ci)
        self.assertNotIn("upload-artifact", ci)
        from tests.run_tier import TIER1_MODULES, TIER2_MODULES
        registered = TIER1_MODULES + TIER2_MODULES
        self.assertIn("tests.test_release", registered)
        self.assertIn("tests.test_mecab_ruby_headless_contract", registered)
        self.assertIn("tests.test_pa05b_headless_contract", registered)
        opts = self.read("ui/dialogs/options_modal.py")
        from ui.dialogs.options_modal import CATEGORIES
        self.assertEqual(CATEGORIES, (("appearance", "Appearance & Customize"),
                                      ("paths", "Paths & Folders"),
                                      ("mtl", "MTL & XUAT Settings"),
                                      ("ai_quick_launch", "AI Quick Launch"),
                                      ("debug", "Log")))
        self.assertNotIn("Offline Plugins", opts)
        dual_src = self.read("ui/dual_view.py")
        self.assertIn("lbl_src.configure(text=src_actor)", dual_src)
        self.assertIn("lbl_dual_src_provenance", dual_src)
        for rel in ("ui/dual_view.py", "ui/mixins/bottom_dock.py"):
            source = self.read(rel)
            self.assertNotIn("ttk.Combobox(", source)
        for rel in ("core/mtl_plugins/atlas_supervisor.py", "ui/mixins/all_script_view.py", "ui/mixins/mtl_drawer.py"):
            tree = ast.parse(self.read(rel), filename=rel)
            for node in tree.body:
                self.assertFalse(isinstance(node, ast.Import) and any(a.name == "misora" for a in node.names), rel)
                self.assertFalse(isinstance(node, ast.ImportFrom) and node.module == "misora", rel)


if __name__ == "__main__":
    unittest.main()
