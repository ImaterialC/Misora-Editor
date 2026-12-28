"""Consolidated pure-headless regression tests for Misora Editor v1.6.1 (Batches 1–6)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.mecab.config import (
    READING_TARGETS,
    RUBY_SCOPES,
    MecabConfig,
)
from core.mecab.formatter import _format_word, format_inline_tokens
from core.mtl_engine import OFFLINE_ENGINES
from core.mtl_plugins import custom_cli_plugin
from core.search_engine import ProjectSearchEngine, SearchOptions
from core import tier2_backup
from core.workspace import SEARCH_SCOPES, WorkspaceSession, normalize_search_scope
from core.xuat_index import build_xuat_index


class TestV161Batch1ThemeAndMenubar(unittest.TestCase):
    def test_theme_utils_action_colors_and_dark_menubar_importable(self):
        from ui.theme_utils import action_colors, is_light_theme
        from ui import dark_menubar

        self.assertTrue(callable(dark_menubar.sync_menubar))
        self.assertTrue(is_light_theme({"bg_panel": "#ffffff"}))
        self.assertFalse(is_light_theme({"bg_panel": "#1e1e1e"}))
        light_bg, light_hover, light_active = action_colors({"bg_panel": "#ffffff"})
        dark_bg, dark_hover, dark_active = action_colors({"bg_panel": "#1e1e1e"})
        self.assertTrue(all(c.startswith("#") for c in (light_bg, light_hover, light_active, dark_bg, dark_hover, dark_active)))


class TestV161Batch2MtlDrawerHelpers(unittest.TestCase):
    def test_display_names_pin_partition_and_neighbor(self):
        from ui.mtl_drawer_helpers import display_name, neighbor, ordered_engines

        self.assertEqual(display_name("Local / Sugoi"), "Sugoi")
        self.assertEqual(display_name("Custom Offline HTTP"), "Local")
        self.assertEqual(display_name("ATLAS V14 (32-bit Bridge)"), "ATLAS V14")
        self.assertEqual(display_name("Custom Offline CLI"), "Custom CLI")

        cfg = SimpleNamespace(
            mtl_display_names={"Local / Sugoi": "My Sugoi"},
            mtl_engine_order=["Google", "Local / Sugoi", "Custom Offline HTTP", "DeepL"],
            mtl_pinned_engines=("Custom Offline HTTP",),
        )
        self.assertEqual(display_name("Local / Sugoi", cfg), "My Sugoi")
        ordered = ordered_engines(cfg)
        self.assertEqual(ordered[0], "Custom Offline HTTP")
        self.assertEqual(ordered[1:], ["Google", "Local / Sugoi", "DeepL"])
        # Pin boundary prevents swapping pinned with unpinned.
        self.assertIsNone(neighbor(cfg, "Custom Offline HTTP", 1))
        self.assertIsNone(neighbor(cfg, "Google", -1))
        self.assertEqual(neighbor(cfg, "Google", 1), "Local / Sugoi")


class TestV161Batch3Mecab02AndQ18(unittest.TestCase):
    def test_wakati_independent_and_ruby_scope_migration(self):
        self.assertIn("all_japanese", RUBY_SCOPES)
        self.assertNotIn("wakati", READING_TARGETS)
        self.assertIn("romaji", READING_TARGETS)

        legacy = MecabConfig.from_dict({"reading_target": "wakati", "render_style": "ruby"})
        self.assertIsInstance(legacy, MecabConfig)
        self.assertTrue(legacy.wakati)
        self.assertEqual(legacy.reading_target, "none")

        modern = MecabConfig.from_dict({
            "reading_target": "romaji",
            "ruby_scope": "all_japanese",
            "wakati": True,
        })
        self.assertEqual(modern.reading_target, "romaji")
        self.assertEqual(modern.ruby_scope, "all_japanese")
        self.assertTrue(modern.wakati)
        self.assertIn("wakati", modern.to_dict())
        self.assertIn("ruby_scope", modern.to_dict())

    def test_formatter_and_preview_ruby_pure_parse(self):
        from ui.preview_ruby import parse_preview_ruby

        tokens = _format_word("今日", "キョウ", "romaji", "all_japanese") + _format_word("は", "ハ", "romaji", "all_japanese")
        formatted = format_inline_tokens(tokens, reading_target="romaji")
        self.assertIn("ky", formatted.lower())
        lines = parse_preview_ruby("今日は", tokens)
        self.assertEqual(len(lines), 1)
        self.assertGreaterEqual(len(lines[0]), 2)


class TestV161Batch4SearchScopes(unittest.TestCase):
    def test_four_scopes_and_legacy_normalization(self):
        self.assertEqual(tuple(SEARCH_SCOPES.keys()), ("current", "opened", "folder", "project"))
        self.assertEqual(normalize_search_scope("Current File"), "current")
        self.assertEqual(normalize_search_scope("Opened Files"), "opened")
        self.assertEqual(normalize_search_scope("open"), "opened")
        self.assertEqual(normalize_search_scope("Selected Folder"), "folder")
        self.assertEqual(normalize_search_scope("Whole Game"), "project")
        self.assertEqual(normalize_search_scope("whole project"), "project")
        self.assertEqual(normalize_search_scope("unknown-scope"), "current")
        self.assertEqual(normalize_search_scope({"bad": 1}), "current")
        ws = WorkspaceSession.from_dict({"schema_version": 1, "files": [], "search_scope": "opened"})
        self.assertEqual(ws.search_scope, "opened")


class TestV161Batch5Tier2BackupAndCustomCli(unittest.TestCase):
    def test_tier2_canonical_hash_and_strict_json(self):
        raw_a = tier2_backup.canonical_json_bytes({"b": 1, "a": "x"})
        raw_b = tier2_backup.canonical_json_bytes({"a": "x", "b": 1})
        self.assertEqual(raw_a, raw_b)
        self.assertEqual(raw_a, b'{"a":"x","b":1}')

        # Duplicate keys and NaN must be rejected.
        with self.assertRaises(ValueError):
            tier2_backup.parse_json(b'{"a":1,"a":2}')
        with self.assertRaises(ValueError):
            tier2_backup.parse_json(b'{"a":NaN}')

        h1 = tier2_backup.compute_group_sha256({"speaker": "A", "text": "hello"})
        h2 = tier2_backup.compute_original_payload_sha256({"speaker": "A", "text": "hello"})
        self.assertEqual(len(h1), 64)
        self.assertEqual(len(h2), 64)
        self.assertNotEqual(h1, h2)

        with tempfile.TemporaryDirectory(prefix="misora_v161_t2_") as td:
            root = Path(td).resolve()
            (root / "story.unity3d").write_bytes(b"data")
            key = tier2_backup.compute_bundle_key("story.unity3d", root=root)
            self.assertEqual(len(key), 64)
            with self.assertRaises(ValueError):
                tier2_backup.compute_bundle_key("../escape.unity3d", root=root)

    def test_custom_cli_registry_and_identity_guards(self):
        self.assertIn("Custom Offline CLI", OFFLINE_ENGINES)
        self.assertEqual(len(OFFLINE_ENGINES), 4)

        self.assertEqual(custom_cli_plugin.parse_arguments('["--mode", "fast"]'), ["--mode", "fast"])
        with self.assertRaises(ValueError):
            custom_cli_plugin.parse_arguments("not-json")
        with self.assertRaises(ValueError):
            custom_cli_plugin.parse_arguments('["bad\\u0000arg"]')

        tools = Path.cwd() / "Tools"
        exe = str(tools / "translator.exe")
        ident = custom_cli_plugin.canonical_cli_identity(exe, '["--stdin"]', "json_stdin")
        self.assertTrue(ident)
        self.assertEqual(json.loads(ident), [exe, ["--stdin"], "json_stdin"])
        # Traversal / relative paths fail closed.
        traversal = str(tools / ".." / "translator.exe")
        self.assertEqual(custom_cli_plugin.canonical_cli_identity(traversal, "[]", "json_stdin"), "")
        self.assertEqual(custom_cli_plugin.canonical_cli_identity(r"..\translator.exe", "[]", "json_stdin"), "")
        self.assertEqual(custom_cli_plugin.canonical_cli_identity("translator.exe", "[]", "json_stdin"), "")


class TestV161Batch6Perf01XuatAndSearch(unittest.TestCase):
    def test_xuat_index_and_search_engine_warm_cache_and_invalidation(self):
        with tempfile.TemporaryDirectory(prefix="misora_v161_perf_") as td:
            root = Path(td).resolve()
            text_root = root / "BepInEx" / "Translation" / "en" / "Text"
            text_root.mkdir(parents=True, exist_ok=True)
            for i in range(12):
                p = text_root / f"chapter_{i:02d}.txt"
                p.write_text(f"こんにちは{i}=Hello world {i}\nテスト{i}=Sample line {i}\n", encoding="utf-8")

            snap1 = build_xuat_index([text_root])
            snap2 = build_xuat_index([text_root], previous=snap1)
            self.assertTrue(snap1.complete)
            self.assertTrue(snap2.complete)
            self.assertEqual(len(snap1.entries), len(snap2.entries))
            self.assertEqual(len(snap1.entries), 24)

            engine = ProjectSearchEngine()
            opts = SearchOptions(query="Sample line", include_text=True, include_bundles=False)
            res1 = engine.search_directory(text_root, opts)
            res2 = engine.search_directory(text_root, opts)
            self.assertEqual(len(res1), 12)
            self.assertEqual([(r.file_path, r.line_number, r.match_snippet) for r in res1],
                             [(r.file_path, r.line_number, r.match_snippet) for r in res2])

            target = text_root / "chapter_00.txt"
            target.write_text("こんにちは0=Hello world 0\nテスト0=Changed line 0\n", encoding="utf-8")
            self.assertTrue(engine.invalidate_path(target))
            res3 = engine.search_directory(text_root, opts)
            self.assertEqual(len(res3), 11)


if __name__ == "__main__":
    unittest.main()
