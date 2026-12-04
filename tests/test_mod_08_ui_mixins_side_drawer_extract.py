#!/usr/bin/env python3
"""Headless regression tests for the MOD-08 SideDrawerMixin extraction."""

from __future__ import annotations

import ast
import importlib.util
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import tkinter as tk
import misora
from ui.mixins import (
    ChromeMixin,
    NGUI_GLOSSARY_ITEMS,
    PanelsMixin,
    SideDrawerMixin,
    _ReplaceRowProxy,
)
from ui.mixins import chrome, panels, side_drawer

SIDE_DRAWER_METHODS = (
    "_build_side_drawer",
    "_build_customize_tab",
    "_build_glossary_tab",
    "_open_side_drawer",
    "_close_side_drawer",
    "_toggle_side_drawer",
    "_switch_side_drawer_tab",
    "_on_font_pref_changed",
    "_on_custom_font_selected",
    "_refresh_custom_fonts",
    "_open_fonts_folder",
    "_adjust_dialogue_font_size",
    "_pick_theme_color",
    "_commit_theme_hex",
    "_apply_theme_preset",
    "_reset_customization_defaults",
    "_filter_glossary",
    "_render_glossary_list",
    "_on_glossary_click",
    "_on_glossary_double_click",
    "_insert_selected_glossary_tag",
    "_toggle_side_drawer_pin",
)


def _get_method(tree: ast.Module, class_name: str, method_name: str) -> ast.FunctionDef:
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    return next(
        node for node in cls.body
        if isinstance(node, ast.FunctionDef) and node.name == method_name
    )


class TestMod08UIMixinsSideDrawerExtract(unittest.TestCase):
    def test_01_standalone_imports_do_not_import_misora(self) -> None:
        code = (
            "import sys\n"
            "import tkinter as tk\n"
            "import ui.mixins\n"
            "import ui.mixins.side_drawer\n"
            "assert 'misora' not in sys.modules\n"
            "assert tk._default_root is None\n"
        )
        result = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, msg=f"{result.stdout}\n{result.stderr}")

    def test_02_misora_reexports_mro_and_side_drawer_hygiene(self) -> None:
        self.assertIn(SideDrawerMixin, misora.MisoraApp.__bases__)
        self.assertIs(misora.MisoraApp.__bases__[-1], tk.Tk)
        self.assertLess(
            misora.MisoraApp.__mro__.index(SideDrawerMixin),
            misora.MisoraApp.__mro__.index(tk.Tk),
        )
        self.assertTrue(issubclass(misora.MisoraApp, tk.Tk))

        self.assertIs(misora.NGUI_GLOSSARY_ITEMS, side_drawer.NGUI_GLOSSARY_ITEMS)
        self.assertIs(NGUI_GLOSSARY_ITEMS, side_drawer.NGUI_GLOSSARY_ITEMS)
        self.assertIs(side_drawer.tk, misora.tk)
        self.assertIs(side_drawer.ttk, misora.ttk)
        self.assertIs(side_drawer.colorchooser, misora.colorchooser)
        self.assertIs(_ReplaceRowProxy, chrome._ReplaceRowProxy)

        for name in SIDE_DRAWER_METHODS:
            with self.subTest(method=name):
                self.assertIn(name, SideDrawerMixin.__dict__)
                self.assertNotIn(name, misora.MisoraApp.__dict__)
                self.assertIs(getattr(misora.MisoraApp, name), getattr(SideDrawerMixin, name))
                self.assertEqual(getattr(SideDrawerMixin, name).__module__, "ui.mixins.side_drawer")

        callables = {
            name for name, value in SideDrawerMixin.__dict__.items()
            if not name.startswith("__") and callable(value)
        }
        self.assertEqual(len(callables), 22)
        self.assertEqual(callables, set(SIDE_DRAWER_METHODS))

        for name in ("_apply_theme_and_fonts_live", "_apply_styles", "_insert_text_wrapper"):
            self.assertIn(name, misora.MisoraApp.__dict__)
            self.assertNotIn(name, SideDrawerMixin.__dict__)
        self.assertNotIn("_build_mtl_tab", SideDrawerMixin.__dict__)
        self.assertTrue(hasattr(misora.MisoraApp, "_build_mtl_tab"))

        def callable_names(cls: type) -> set[str]:
            return {
                name for name, value in cls.__dict__.items()
                if not name.startswith("__") and callable(value)
            }

        chrome_names = callable_names(ChromeMixin)
        panel_names = callable_names(PanelsMixin)
        drawer_names = callable_names(SideDrawerMixin)
        self.assertTrue(chrome_names.isdisjoint(panel_names))
        self.assertTrue(chrome_names.isdisjoint(drawer_names))
        self.assertTrue(panel_names.isdisjoint(drawer_names))

        for name in ("__init__", "__new__", "__init_subclass__", "destroy"):
            self.assertNotIn(name, SideDrawerMixin.__dict__)
        tk_names = set(dir(tk.Tk)) | set(dir(tk.Misc)) | set(dir(tk.Wm))
        self.assertTrue(drawer_names.isdisjoint(tk_names))

        side_path = REPO_ROOT / "ui" / "mixins" / "side_drawer.py"
        tree = ast.parse(side_path.read_text(encoding="utf-8"), filename=str(side_path))
        self.assertFalse(
            any(
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "super"
                for node in ast.walk(tree)
            ),
            "SideDrawerMixin must not call super()",
        )
        self.assertFalse(
            any(
                isinstance(node, ast.Import)
                and any(alias.name == "misora" for alias in node.names)
                for node in tree.body
            )
            or any(isinstance(node, ast.ImportFrom) and node.module == "misora" for node in tree.body),
            "side_drawer.py must not import misora at module level",
        )
        module_level_calls = []
        for statement in tree.body:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            module_level_calls.extend(
                node for node in ast.walk(statement)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in {"resolve_legacy_symbol", "resolve_legacy_callable"}
            )
        self.assertEqual(module_level_calls, [], "legacy resolvers must only run inside method bodies")

        forbidden_tk_calls = {"after", "after_idle", "after_cancel"}
        found_tk_calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and (
                (isinstance(node.func, ast.Name) and node.func.id in forbidden_tk_calls)
                or (isinstance(node.func, ast.Attribute) and node.func.attr in forbidden_tk_calls)
            )
        ]
        self.assertEqual(found_tk_calls, [])

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defaults = list(node.args.defaults) + [default for default in node.args.kw_defaults if default is not None]
                self.assertFalse(
                    any(
                        isinstance(call, ast.Call)
                        and isinstance(call.func, ast.Name)
                        and call.func.id in {"resolve_legacy_symbol", "resolve_legacy_callable"}
                        for default in defaults for call in ast.walk(default)
                    ),
                    f"resolver call misplaced in parameters for {node.name}",
                )

    def test_03_legacy_seam_and_behavioral_interception(self) -> None:
        side_path = REPO_ROOT / "ui" / "mixins" / "side_drawer.py"
        tree = ast.parse(side_path.read_text(encoding="utf-8"), filename=str(side_path))
        expected = {
            "_build_side_drawer": {"resolve_legacy_callable": {"create_tooltip"}},
            "_build_customize_tab": {
                "resolve_legacy_symbol": {"BUILTIN_FONT_PRESETS", "PRESET_GLOBAL", "THEME_PRESETS"},
                "resolve_legacy_callable": {"create_tooltip"},
            },
            "_build_glossary_tab": {"resolve_legacy_callable": {"create_tooltip"}},
            "_on_font_pref_changed": {"resolve_legacy_symbol": {"BUILTIN_FONT_PRESETS"}},
            "_open_fonts_folder": {"resolve_legacy_symbol": {"SCRIPT_DIR"}},
            "_pick_theme_color": {"resolve_legacy_symbol": {"colorchooser"}},
            "_commit_theme_hex": {"resolve_legacy_symbol": {"HEX_COLOR_RE"}},
            "_apply_theme_preset": {"resolve_legacy_symbol": {"THEME_PRESETS"}},
            "_reset_customization_defaults": {"resolve_legacy_symbol": {"DEFAULT_PREFS"}},
            "_filter_glossary": {"resolve_legacy_symbol": {"NGUI_GLOSSARY_ITEMS"}},
        }
        for method_name, requirements in expected.items():
            method = _get_method(tree, "SideDrawerMixin", method_name)
            actual: dict[str, set[str]] = {}
            for node in ast.walk(method):
                if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                    continue
                if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    actual.setdefault(node.func.id, set()).add(node.args[0].value)
            for resolver, symbols in requirements.items():
                self.assertTrue(
                    symbols.issubset(actual.get(resolver, set())),
                    f"{method_name} lacks {resolver} for {symbols - actual.get(resolver, set())}",
                )

        self.assertEqual(side_drawer._DEFAULT_SCRIPT_DIR, misora.SCRIPT_DIR)
        fallback_keys = {"dialogue_font_family", "dialogue_font_size", "raw_font_size", "ui_font_size", "theme"}
        self.assertEqual(set(side_drawer._FALLBACK_DEFAULT_PREFS), fallback_keys)
        for key in fallback_keys:
            self.assertEqual(side_drawer._FALLBACK_DEFAULT_PREFS[key], misora.DEFAULT_PREFS[key])

        class FakeVar:
            def __init__(self, value: str) -> None:
                self.value = value

            def get(self) -> str:
                return self.value

            def set(self, value: str) -> None:
                self.value = value

        legacy_items = [{
            "tag": "[legacy]",
            "title": "Legacy-only needle",
            "syntax": "[legacy]text[-]",
            "desc": "Patched glossary content",
        }]
        filtered = SimpleNamespace(
            var_glossary_filter=FakeVar("legacy-only"),
            _render_glossary_list=lambda: None,
        )
        with mock.patch.object(misora, "NGUI_GLOSSARY_ITEMS", legacy_items):
            SideDrawerMixin._filter_glossary(filtered)
        self.assertEqual(filtered._filtered_glossary_items, legacy_items)
        self.assertIs(filtered._filtered_glossary_items[0], legacy_items[0])
        self.assertEqual(filtered._selected_glossary_idx, 0)

        fallback = SimpleNamespace(
            var_glossary_filter=FakeVar(""),
            _render_glossary_list=lambda: None,
        )
        SideDrawerMixin._filter_glossary(fallback)
        self.assertEqual(fallback._filtered_glossary_items, side_drawer.NGUI_GLOSSARY_ITEMS)
        self.assertEqual(len(fallback._filtered_glossary_items), len(NGUI_GLOSSARY_ITEMS))

        theme_calls = []
        fake_theme_app = SimpleNamespace(
            _theme_hex_vars={"bg_panel": FakeVar("legacy")},
            theme={"bg_panel": "#111111"},
            _theme_swatch_buttons={},
            _apply_theme_and_fonts_live=lambda *, save: theme_calls.append(save),
        )
        with mock.patch.object(misora, "HEX_COLOR_RE", re.compile(r"^#legacy$")):
            SideDrawerMixin._commit_theme_hex(fake_theme_app, "bg_panel")
        self.assertEqual(fake_theme_app.theme["bg_panel"], "#legacy")
        self.assertEqual(theme_calls, [True])

        pin_calls = []

        class FakeButton:
            def __init__(self) -> None:
                self.options = {}

            def config(self, **kwargs) -> None:
                self.options.update(kwargs)

        pin_button = FakeButton()
        pin_app = SimpleNamespace(
            _side_drawer_pinned=False,
            btn_drawer_pin=pin_button,
            show_toast=lambda message: pin_calls.append(message),
        )
        SideDrawerMixin._toggle_side_drawer_pin(pin_app)
        self.assertTrue(pin_app._side_drawer_pinned)
        self.assertEqual(pin_button.options["text"], "📌")
        self.assertEqual(pin_calls, ["Side drawer pinned"])
        SideDrawerMixin._toggle_side_drawer_pin(pin_app)
        self.assertFalse(pin_app._side_drawer_pinned)
        self.assertEqual(pin_button.options["text"], "📍")
        self.assertEqual(pin_calls[-1], "Side drawer unpinned")

    def test_04_tk_vars_master_and_teardown_parity(self) -> None:
        side_path = REPO_ROOT / "ui" / "mixins" / "side_drawer.py"
        side_tree = ast.parse(side_path.read_text(encoding="utf-8"), filename=str(side_path))
        tk_var_calls = [
            node for node in ast.walk(side_tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "tk"
            and node.func.attr.endswith("Var")
        ]
        self.assertEqual(len(tk_var_calls), 8)
        for call in tk_var_calls:
            master = next((kw.value for kw in call.keywords if kw.arg == "master"), None)
            self.assertIsInstance(master, ast.Name)
            self.assertEqual(master.id, "self")

        customize = _get_method(side_tree, "SideDrawerMixin", "_build_customize_tab")
        glossary = _get_method(side_tree, "SideDrawerMixin", "_build_glossary_tab")
        variable_attributes = set()
        for method in (customize, glossary):
            for node in ast.walk(method):
                if not isinstance(node, (ast.Assign, ast.AnnAssign)):
                    continue
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                value = node.value
                is_tk_var = (
                    isinstance(value, ast.Call)
                    and isinstance(value.func, ast.Attribute)
                    and isinstance(value.func.value, ast.Name)
                    and value.func.value.id == "tk"
                    and value.func.attr.endswith("Var")
                )
                if is_tk_var:
                    for target in targets:
                        if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id == "self":
                            variable_attributes.add(target.attr)

        expected_attributes = {
            "var_font_family","var_custom_font","var_dlg_font_sz","var_raw_font_sz",
            "var_ui_font_sz","var_preset","var_glossary_filter",
        }
        self.assertEqual(variable_attributes, expected_attributes)
        self.assertTrue(variable_attributes.issubset(set(misora.MisoraApp._TK_VAR_ATTRS)))

        misora_path = REPO_ROOT / "misora.py"
        misora_tree = ast.parse(misora_path.read_text(encoding="utf-8"), filename=str(misora_path))
        teardown = _get_method(misora_tree, "MisoraApp", "_teardown_app_resources")
        direct_clear = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "clear"
            and isinstance(node.func.value, ast.Attribute)
            and node.func.value.attr == "_theme_hex_vars"
            for node in ast.walk(teardown)
        )
        loop_clear = any(
            isinstance(node, ast.For)
            and any(
                isinstance(c, ast.Constant) and c.value == "_theme_hex_vars"
                for c in ast.walk(node.iter)
            )
            and any(
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr == "clear"
                for call in ast.walk(node)
            )
            for node in ast.walk(teardown)
        )
        self.assertTrue(direct_clear or loop_clear)

    def test_05_symbol_indexer_includes_side_drawer_mixin(self) -> None:
        indexer_path = REPO_ROOT / "tools" / "generate_symbol_index.py"
        spec = importlib.util.spec_from_file_location("_mod08_symbol_indexer", indexer_path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        indexer = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = indexer
        spec.loader.exec_module(indexer)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "__init__.py").write_text("", encoding="utf-8")
            (root / "misora.py").write_text("", encoding="utf-8")
            side_file = root / "ui" / "mixins" / "side_drawer.py"
            side_file.parent.mkdir(parents=True)
            side_file.write_text("class SideDrawerMixin:\n    pass\n", encoding="utf-8")
            indexed = indexer.indexed_paths(root)
            self.assertIn(side_file.resolve(), indexed)


if __name__ == "__main__":
    unittest.main()
