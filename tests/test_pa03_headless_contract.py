#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Headless PA-03 contract tests: 6-slot presets, URL security, copy matrix, and AST/seam guards."""
from __future__ import annotations

import ast
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import misora
from core.ai_prompt_presets import (
    DEFAULT_AI_PROMPT_TEMPLATE,
    DEFAULT_QUICK_LAUNCH_TARGETS,
    MAX_QUICK_LAUNCH_URL_LEN,
    MAX_SLOT_CHARS,
    QUICK_LAUNCH_TARGET_ORDER,
    SLOT_IDS,
    compose_ai_prompt_payload,
    default_preset_store,
    load_ai_prompt_presets,
    load_quick_launch_urls,
    reset_default_preset,
    set_preset_slot_text,
    validate_quick_launch_url,
)
from core.mtl_engine import DEFAULT_LLM_PROMPT
from core.script_codec import serialize
from core.story_ast import Record, StoryDocument
from ui.dialogs.options_modal import CATEGORIES


def _read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


class TestPA03PresetsAndMigration(unittest.TestCase):
    def test_default_store_has_six_slots_and_separator_template(self) -> None:
        store = default_preset_store()
        self.assertEqual(store["active_slot"], "0")
        self.assertEqual(tuple(store["slots"].keys()), SLOT_IDS)
        self.assertEqual(store["slots"]["0"], DEFAULT_AI_PROMPT_TEMPLATE)
        self.assertIn("=========================", DEFAULT_AI_PROMPT_TEMPLATE)
        for sid in ("1", "2", "3", "4", "5"):
            self.assertEqual(store["slots"][sid], "")

    def test_reset_default_preset_restores_slot_zero_only(self) -> None:
        store = default_preset_store()
        store["slots"]["0"] = "Custom modified slot 0"
        store["slots"]["1"] = "User preset one"
        store["slots"]["5"] = "User preset five"
        store["active_slot"] = "1"

        reset_default_preset(store)
        self.assertEqual(store["slots"]["0"], DEFAULT_AI_PROMPT_TEMPLATE)
        self.assertEqual(store["slots"]["1"], "User preset one")
        self.assertEqual(store["slots"]["5"], "User preset five")
        self.assertEqual(store["active_slot"], "1")

    def test_compose_payload_empty_header_is_byte_identical_to_csif(self) -> None:
        doc = StoryDocument([
            Record(cmd_id=0, cmd_name="fade", args=["Episode 1"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Yabai desu ne!"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
        ])
        csif_body = serialize(doc, scope="all", include_metadata="auto")
        self.assertEqual(compose_ai_prompt_payload("", csif_body), csif_body)
        self.assertEqual(compose_ai_prompt_payload("   \n\t  ", csif_body), csif_body)
        self.assertNotIn("=========================", compose_ai_prompt_payload("", csif_body))

        composed = compose_ai_prompt_payload("Translate accurately.   \n", csif_body)
        self.assertEqual(composed, f"Translate accurately.\n\n{csif_body}")

    def test_lossless_legacy_migration_matrix_and_crlf_normalization(self) -> None:
        # 1. Default legacy prompt (even with CRLF line endings) keeps slot 1 empty & slot 0 clean
        crlf_default = DEFAULT_LLM_PROMPT.replace("\n", "\r\n")
        store_def = load_ai_prompt_presets(
            {"mtl": {"llm_system_prompt": crlf_default, "ai_prompt_include_header": True}},
            default_llm_prompt=DEFAULT_LLM_PROMPT,
        )
        self.assertEqual(store_def["active_slot"], "0")
        self.assertEqual(store_def["slots"]["0"], DEFAULT_AI_PROMPT_TEMPLATE)
        self.assertEqual(store_def["slots"]["1"], "")

        # 2. Custom legacy prompt with CRLF migrates into slot 1, leaving ★ 0 clean default
        custom_crlf = "Custom JP->EN prompt\r\nKeep honorifics."
        store_custom = load_ai_prompt_presets(
            {"mtl": {"llm_system_prompt": custom_crlf, "ai_prompt_include_header": True}},
            default_llm_prompt=DEFAULT_LLM_PROMPT,
        )
        self.assertEqual(store_custom["slots"]["0"], DEFAULT_AI_PROMPT_TEMPLATE)
        self.assertEqual(store_custom["slots"]["1"], "Custom JP->EN prompt\nKeep honorifics.")
        self.assertEqual(store_custom["active_slot"], "0")

        # 3. ai_prompt_include_header=False with default prompt -> active_slot defaults to empty slot "1"
        store_no_hdr = load_ai_prompt_presets(
            {"mtl": {"llm_system_prompt": DEFAULT_LLM_PROMPT, "ai_prompt_include_header": False}},
            default_llm_prompt=DEFAULT_LLM_PROMPT,
        )
        self.assertEqual(store_no_hdr["active_slot"], "1")
        self.assertEqual(store_no_hdr["slots"]["1"], "")

        # 4. ai_prompt_include_header=False WITH custom prompt -> custom in "1", active_slot = empty "2"
        store_both = load_ai_prompt_presets(
            {"mtl": {"llm_system_prompt": custom_crlf, "ai_prompt_include_header": False}},
            default_llm_prompt=DEFAULT_LLM_PROMPT,
        )
        self.assertEqual(store_both["slots"]["0"], DEFAULT_AI_PROMPT_TEMPLATE)
        self.assertEqual(store_both["slots"]["1"], "Custom JP->EN prompt\nKeep honorifics.")
        self.assertEqual(store_both["slots"]["2"], "")
        self.assertEqual(store_both["active_slot"], "2")

        # 5. Existing ai_prompt_presets is never overwritten by legacy mtl
        existing = {
            "mtl": {"llm_system_prompt": "Ignored legacy", "ai_prompt_include_header": False},
            "ai_prompt_presets": {
                "active_slot": "3",
                "slots": {"0": "", "1": "A", "2": "B", "3": "C", "4": "", "5": ""},
            },
        }
        store_existing = load_ai_prompt_presets(existing, default_llm_prompt=DEFAULT_LLM_PROMPT)
        self.assertEqual(store_existing["active_slot"], "3")
        self.assertEqual(store_existing["slots"]["0"], "")
        self.assertEqual(store_existing["slots"]["3"], "C")

    def test_corrupted_config_shapes_and_slot_cap(self) -> None:
        for bad_raw in (None, [], "bad", {"ai_prompt_presets": None}, {"ai_prompt_presets": []}):
            store = load_ai_prompt_presets(bad_raw, default_llm_prompt=DEFAULT_LLM_PROMPT)  # type: ignore[arg-type]
            self.assertEqual(store["active_slot"], "0")
            self.assertEqual(store["slots"]["0"], DEFAULT_AI_PROMPT_TEMPLATE)

        # Int active_slot coerced if valid, out-of-range / bool falls back to "0"
        s_int = load_ai_prompt_presets({"ai_prompt_presets": {"active_slot": 4, "slots": {"4": "ok"}}})
        self.assertEqual(s_int["active_slot"], "4")
        self.assertEqual(s_int["slots"]["4"], "ok")

        for bad_active in (True, False, -1, 6, "99", None, []):
            s_bad = load_ai_prompt_presets(
                {"ai_prompt_presets": {"active_slot": bad_active, "slots": {"0": 123, "1": None, "2": ["x"]}}}
            )
            self.assertEqual(s_bad["active_slot"], "0")
            self.assertEqual(s_bad["slots"]["0"], DEFAULT_AI_PROMPT_TEMPLATE)
            self.assertEqual(s_bad["slots"]["1"], "")
            self.assertEqual(s_bad["slots"]["2"], "")

        # 64 KB slot text cap
        huge = "X" * (MAX_SLOT_CHARS + 500)
        capped_store = default_preset_store()
        self.assertTrue(set_preset_slot_text(capped_store, "1", huge))
        self.assertEqual(len(capped_store["slots"]["1"]), MAX_SLOT_CHARS)


class TestPA03QuickLaunchURLValidator(unittest.TestCase):
    def test_default_targets_and_valid_urls_pass(self) -> None:
        self.assertEqual(
            QUICK_LAUNCH_TARGET_ORDER,
            ("ChatGPT", "Gemini", "Claude", "Qwen", "Local AI"),
        )
        self.assertEqual(
            DEFAULT_QUICK_LAUNCH_TARGETS,
            {
                "ChatGPT": "https://chatgpt.com/",
                "Gemini": "https://gemini.google.com/",
                "Claude": "https://claude.ai/",
                "Qwen": "https://chat.qwen.ai/",
                "Local AI": "http://127.0.0.1:3000",
            },
        )
        valid_cases = [
            *DEFAULT_QUICK_LAUNCH_TARGETS.values(),
            "https://example.com:8443/v1/chat?model=test#top",
            "http://localhost",
            "http://localhost:3000/chat",
            "HTTP://LOCALHOST:3000",
            "http://127.0.0.1:11434/",
            "http://127.0.1.5:8080",
            "http://[::1]:3000/v1",
            "https://a.example/" + ("x" * (MAX_QUICK_LAUNCH_URL_LEN - len("https://a.example/"))),
        ]
        for url in valid_cases:
            with self.subTest(url=url[:80]):
                ok, norm, err = validate_quick_launch_url(url)
                self.assertTrue(ok, msg=f"Expected valid for {url!r}, got error={err!r}")
                self.assertTrue(norm)
                self.assertEqual(err, "")
        self.assertFalse(validate_quick_launch_url("http://sub.localhost:8080/ui")[0])

        ok_norm, norm_lc, err_lc = validate_quick_launch_url("HTTP://LOCALHOST:3000")
        self.assertTrue(ok_norm)
        self.assertEqual(norm_lc, "http://localhost:3000")
        self.assertEqual(err_lc, "")

    def test_security_rejection_matrix(self) -> None:
        invalid_cases = [
            "",
            None,
            123,
            "https://chatgpt.com/" + ("a" * MAX_QUICK_LAUNCH_URL_LEN),
            # Python 3.12 urlsplit silent-strip bypass probes (control & whitespace)
            "https://chatgpt.com/\t",
            "https://chatgpt.com/\r",
            "https://chatgpt.com/\n",
            "https://chat\tgpt.com/",
            "https://chat\ngpt.com/",
            "https://chatgpt.com/ path",
            " https://chatgpt.com/",
            "https://chatgpt.com/\x00",
            "https://chatgpt.com/\x1f",
            "https://chatgpt.com/\x7f",
            # Quotes, backtick, angle brackets, backslash
            'https://chatgpt.com/"x"',
            "https://chatgpt.com/'x'",
            "https://chatgpt.com/`id`",
            "https://chatgpt.com/<script>",
            "https://chatgpt.com\\@evil.com",
            # Non-HTTP schemes
            "file:///C:/Windows/win.ini",
            "javascript:alert(1)",
            "data:text/html,<h1>x</h1>",
            "vbscript:msgbox(1)",
            "ftp://example.com/file",
            "mailto:user@example.com",
            "//chatgpt.com/",
            "http:localhost:3000",
            # Userinfo
            "https://user:pass@chatgpt.com/",
            "https://user@chatgpt.com/",
            # Malformed ports
            "https://example.com:0/",
            "https://example.com:/",
            "https://example.com:65536/",
            "https://example.com:abc/",
            "http://[::1]:/",
            "http://[::1]:0/",
            # Non-loopback plaintext HTTP & unspecified IPs
            "http://chatgpt.com/",
            "http://0.0.0.0:3000",
            "https://0.0.0.0/",
            "http://[::]:3000",
            "http://192.168.1.50:3000",
            "http://10.0.0.5:8080",
            "http://172.16.0.5:3000",
            # Non-canonical IPv4 & malformed DNS / localhost forms
            "https://2130706433/",
            "https://127.1/",
            "https://0177.0.0.1/",
            "https://0x7f000001/",
            "http://2130706433/",
            "http://0x7f000001/",
            "http://..localhost",
            "http://.localhost",
            "http://localhost.",
            "http://-bad.localhost",
            "http://[::1%eth0]:3000",
        ]
        for bad in invalid_cases:
            with self.subTest(url=bad):
                ok, norm, err = validate_quick_launch_url(bad)  # type: ignore[arg-type]
                self.assertFalse(ok, msg=f"Expected rejection for {bad!r}, got norm={norm!r}")
                self.assertEqual(norm, "")
                self.assertTrue(err)

    def test_load_quick_launch_urls_defaults_missing_and_preserves_strings(self) -> None:
        loaded = load_quick_launch_urls({"ai_quick_launch_urls": {"ChatGPT": "https://custom.example/", "Qwen": ""}})
        self.assertEqual(loaded["ChatGPT"], "https://custom.example/")
        self.assertEqual(loaded["Qwen"], DEFAULT_QUICK_LAUNCH_TARGETS["Qwen"])
        self.assertEqual(loaded["Local AI"], DEFAULT_QUICK_LAUNCH_TARGETS["Local AI"])


class TestPA03HeadlessCopyMatrix(unittest.TestCase):
    def _make_fake_app(self, doc, *, prompt_text: str, clip_return=True):
        events: list[str] = []
        captured: dict[str, object] = {}

        class _FakeStatus:
            def config(self, **kw) -> None:
                captured["status_lbl"] = kw.get("text")

        app = SimpleNamespace(
            current_doc=doc,
            _ai_prompt_presets={
                "active_slot": "0",
                "slots": {"0": prompt_text, "1": "", "2": "", "3": "", "4": "", "5": ""},
            },
            _ai_prompt_panel=None,
            lbl_status=_FakeStatus(),
            _flush_quick_edit_session=lambda: events.append("flush_qe"),
            _commit_widget_edit=lambda: events.append("commit_widget"),
            show_toast=lambda msg, **kw: captured.setdefault("toasts", []).append((msg, kw)),
            set_status=lambda msg, **kw: captured.setdefault("status_calls", []).append((msg, kw)),
            safe_clipboard_set=lambda payload: (captured.__setitem__("clipboard", payload), clip_return)[1],
        )
        return app, events, captured

    def test_copy_matrix_no_doc_empty_meta_only_dialogue_empty_preset_and_clipboard_errors(self) -> None:
        # 1. No document
        app_none, _ev, cap = self._make_fake_app(None, prompt_text=DEFAULT_AI_PROMPT_TEMPLATE)
        misora.MisoraApp.on_copy_ai_prompt(app_none)
        self.assertNotIn("clipboard", cap)
        self.assertTrue(cap.get("toasts"))

        # 2. Empty document (0 boxes, no metadata) -> must NOT copy standalone header
        app_empty, _ev, cap_empty = self._make_fake_app(StoryDocument([]), prompt_text=DEFAULT_AI_PROMPT_TEMPLATE)
        misora.MisoraApp.on_copy_ai_prompt(app_empty)
        self.assertNotIn("clipboard", cap_empty)

        # 3. Metadata-only document (Box 0 only, 0 dialogue boxes)
        meta_doc = StoryDocument([
            Record(cmd_id=0, cmd_name="fade", args=["Chapter Title"]),
            Record(cmd_id=32, cmd_name="cmd_32", args=["Subtitle"]),
            Record(cmd_id=1, cmd_name="log", args=["Story summary"]),
        ])
        app_meta, ev_meta, cap_meta = self._make_fake_app(meta_doc, prompt_text="HEADER")
        misora.MisoraApp.on_copy_ai_prompt(app_meta)
        self.assertEqual(ev_meta, ["flush_qe", "commit_widget"])
        expected_meta_csif = serialize(meta_doc, scope="all", include_metadata="auto")
        self.assertEqual(cap_meta["clipboard"], f"HEADER\n\n{expected_meta_csif}")

        # 4. Box 0 + dialogue with empty active preset -> byte-identical to on_copy_script()
        full_doc = StoryDocument([
            Record(cmd_id=0, cmd_name="fade", args=["Title 1"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Hello"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
        ])
        app_raw, _ev, cap_raw = self._make_fake_app(full_doc, prompt_text="")
        misora.MisoraApp.on_copy_ai_prompt(app_raw)
        expected_full_csif = serialize(full_doc, scope="all", include_metadata="auto")
        self.assertEqual(cap_raw["clipboard"], expected_full_csif)

        # 5. safe_clipboard_set returning None (legacy mock compat) succeeds
        app_mock_none, _ev, cap_mn = self._make_fake_app(full_doc, prompt_text="HDR", clip_return=None)
        misora.MisoraApp.on_copy_ai_prompt(app_mock_none)
        self.assertEqual(cap_mn["clipboard"], f"HDR\n\n{expected_full_csif}")
        self.assertFalse(cap_mn["toasts"][-1][1].get("is_error", False))

        # 6. safe_clipboard_set returning False reports error honestly
        app_fail, _ev, cap_fail = self._make_fake_app(full_doc, prompt_text="HDR", clip_return=False)
        misora.MisoraApp.on_copy_ai_prompt(app_fail)
        self.assertTrue(cap_fail["toasts"][-1][1].get("is_error"))
        self.assertTrue(cap_fail["status_calls"][-1][1].get("is_error"))


class TestPA03StaticAndGovernanceContracts(unittest.TestCase):
    def test_imports_seams_version_ci_and_governance(self) -> None:
        # core/ai_prompt_presets.py: pure Python, zero tk / misora / mtl_engine imports
        core_tree = ast.parse(_read("core/ai_prompt_presets.py"), filename="core/ai_prompt_presets.py")
        imported = set()
        for node in ast.walk(core_tree):
            if isinstance(node, ast.Import):
                imported.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
                imported.add(node.module.split(".")[0])
        self.assertNotIn("tkinter", imported)
        self.assertNotIn("misora", imported)
        self.assertNotIn("core.mtl_engine", imported)

        # ui/ai_prompt_panel.py: zero module-scope import misora, uses legacy_seam
        panel_src = _read("ui/ai_prompt_panel.py")
        panel_tree = ast.parse(panel_src, filename="ui/ai_prompt_panel.py")
        for node in panel_tree.body:
            if isinstance(node, ast.Import):
                self.assertFalse(any(a.name.split(".")[0] == "misora" for a in node.names))
            elif isinstance(node, ast.ImportFrom):
                self.assertNotEqual((node.module or "").split(".")[0], "misora")
        self.assertIn('resolve_legacy_symbol("webbrowser", webbrowser)', panel_src)
        self.assertIn('resolve_legacy_callable("create_tooltip", create_tooltip)', panel_src)

        # Options modal has exact 5 categories with AI Quick Launch between mtl and debug
        self.assertEqual(
            CATEGORIES,
            (
                ("appearance", "Appearance & Customize"),
                ("paths", "Paths & Folders"),
                ("mtl", "MTL & XUAT Settings"),
                ("ai_quick_launch", "AI Quick Launch"),
                ("debug", "Log"),
            ),
        )

        # PA-02b temporary customize shim retired
        drawer_src = _read("ui/mixins/side_drawer.py")
        self.assertNotIn('if tab == "customize":', drawer_src)
        self.assertIn("AIPromptPanel(self.tab_ai_prompt_frame, self)", drawer_src)
        self.assertIn('self._switch_side_drawer_tab("mtl")', drawer_src)

        # Single-source version format and parity check
        import re
        import core.mtl_engine as mtl_engine
        m = re.search(r'^__version__\s*=\s*"(\d+\.\d+\.\d+(?:\.\d+)?)"\s*$', _read("__init__.py"), re.M)
        self.assertIsNotNone(m, "Root __init__.py must declare a valid single-source __version__")
        self.assertEqual(mtl_engine.APP_VERSION, m.group(1))

        # CI registration & permissions lock
        ci_src = _read(".github/workflows/ci-headless.yml")
        self.assertIn("-m tests.run_tier", ci_src)
        self.assertIn("permissions:\n  contents: read", ci_src)
        from tests.run_tier import TIER1_MODULES, TIER2_MODULES
        self.assertIn("tests.test_pa03_headless_contract", TIER1_MODULES + TIER2_MODULES)

        # Governance lock migrated to MILESTONES.md (temporary PA-03 pointer retired from FEATURES.md in PA-04)
        milestones_src = _read("docs/project/MILESTONES.md")
        self.assertIn("PA-03", milestones_src)
        self.assertIn("PR #36", milestones_src)
        self.assertIn("Issue #35", milestones_src)
        self.assertIn("7539533133", milestones_src)
        feat_src = _read("docs/project/FEATURES.md")
        self.assertNotIn("Issue #35 comment 7526835784", feat_src)
        self.assertNotIn("Issue #31 comment 7471963528", feat_src)

    def test_pa03_additive_icons_exist_and_legacy_pngs_untouched(self) -> None:
        expected_names = ("chatgpt", "gemini", "claude", "qwen", "local_ai")
        pa03_root = REPO_ROOT / "assets" / "icons" / "pa03"
        self.assertTrue((REPO_ROOT / "tools" / "generate_pa03_icons.py").is_file())
        for variant in ("light", "dark"):
            for name in expected_names:
                png_path = pa03_root / variant / f"{name}.png"
                with self.subTest(icon=f"pa03/{variant}/{name}.png"):
                    self.assertTrue(png_path.is_file(), msg=f"Missing additive PA-03 icon: {png_path}")
                    raw = png_path.read_bytes()
                    self.assertGreater(len(raw), 100)
                    self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))

        # DEC-04: zero legacy PNGs under assets/icons/ (including assets/icons/pa01/) modified
        if (REPO_ROOT / ".git").exists():
            proc = subprocess.run(
                ["git", "diff", "--name-only", "HEAD", "--", "assets/icons"],
                cwd=str(REPO_ROOT),
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            modified_legacy = [
                line.strip()
                for line in proc.stdout.splitlines()
                if line.strip() and not line.strip().startswith("assets/icons/pa03/")
            ]
            self.assertEqual(
                modified_legacy,
                [],
                msg=f"Legacy icon PNGs must never be modified (DEC-04): {modified_legacy}",
            )


if __name__ == "__main__":
    unittest.main()
