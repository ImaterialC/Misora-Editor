#!/usr/bin/env python3
"""Headless regression tests for the MOD-07 PanelsMixin extraction."""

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
from ui.mixins import ChromeMixin, PanelsMixin, _ReplaceRowProxy
from ui.mixins import chrome, panels

PANEL_METHODS = (
    "_build_main_panels",
    "_set_ribbon_colors",
    "_apply_active_ribbon_color",
    "_apply_active_ribbon_gradient",
    "on_open_color_picker",
    "_sync_preview_toggle_availability",
    "_update_top_header_title",
    "_on_toggle_ngui_ribbon",
    "_on_dialogue_preview_configure",
    "_update_empty_state_visibility",
    "_set_left_panel_visible",
    "_on_toggle_left_panel",
    "_toggle_dock_collapse",
)


def _get_method(tree: ast.Module, class_name: str, method_name: str) -> ast.FunctionDef:
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    return next(
        node for node in cls.body
        if isinstance(node, ast.FunctionDef) and node.name == method_name
    )


class TestMod07UIMixinsPanelsExtract(unittest.TestCase):
    def test_01_standalone_imports_do_not_import_misora(self) -> None:
        code = (
            "import sys\n"
            "import tkinter as tk\n"
            "import ui.mixins\n"
            "import ui.mixins.panels\n"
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

    def test_02_misora_mro_and_panels_mixin_hygiene(self) -> None:
        self.assertIn(PanelsMixin, misora.MisoraApp.__bases__)
        self.assertIs(misora.MisoraApp.__bases__[-1], tk.Tk)
        self.assertLess(
            misora.MisoraApp.__mro__.index(PanelsMixin),
            misora.MisoraApp.__mro__.index(tk.Tk),
        )
        self.assertTrue(issubclass(misora.MisoraApp, tk.Tk))
        self.assertIs(panels.tk, misora.tk)
        self.assertIs(panels.ttk, misora.ttk)
        self.assertIs(_ReplaceRowProxy, chrome._ReplaceRowProxy)

        for name in PANEL_METHODS:
            with self.subTest(method=name):
                self.assertIn(name, PanelsMixin.__dict__)
                self.assertNotIn(name, misora.MisoraApp.__dict__)
                self.assertIs(getattr(misora.MisoraApp, name), getattr(PanelsMixin, name))
                self.assertEqual(getattr(PanelsMixin, name).__module__, "ui.mixins.panels")

        callables = [
            name for name, value in PanelsMixin.__dict__.items()
            if not name.startswith("__") and callable(value)
        ]
        self.assertEqual(len(callables), 13)
        self.assertIn("apply_ngui_wrapper", misora.MisoraApp.__dict__)
        self.assertNotIn("apply_ngui_wrapper", PanelsMixin.__dict__)

        chrome_callables = {
            name for name, value in ChromeMixin.__dict__.items()
            if not name.startswith("__") and callable(value)
        }
        self.assertTrue(chrome_callables.isdisjoint(callables))

        for name in ("__init__", "__new__", "__init_subclass__", "destroy"):
            self.assertNotIn(name, PanelsMixin.__dict__)
        tk_names = set(dir(tk.Tk)) | set(dir(tk.Misc)) | set(dir(tk.Wm))
        self.assertTrue(set(PANEL_METHODS).isdisjoint(tk_names))

        panel_path = REPO_ROOT / "ui" / "mixins" / "panels.py"
        tree = ast.parse(panel_path.read_text(encoding="utf-8"), filename=str(panel_path))
        self.assertFalse(
            any(
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "super"
                for node in ast.walk(tree)
            ),
            "PanelsMixin must not call super()",
        )
        self.assertFalse(
            any(
                isinstance(node, ast.Import)
                and any(alias.name == "misora" for alias in node.names)
                for node in tree.body
            )
            or any(
                isinstance(node, ast.ImportFrom) and node.module == "misora"
                for node in tree.body
            ),
            "panels.py must not import misora at module level",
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
        self.assertEqual(module_level_calls, [], "legacy resolvers must only be called inside method bodies")

    def test_03_legacy_seam_and_behavioral_interception(self) -> None:
        panel_path = REPO_ROOT / "ui" / "mixins" / "panels.py"
        tree = ast.parse(panel_path.read_text(encoding="utf-8"), filename=str(panel_path))
        expected_resolvers = {
            "_build_main_panels": {"resolve_legacy_symbol", "resolve_legacy_callable"},
            "_set_ribbon_colors": {"resolve_legacy_symbol"},
            "on_open_color_picker": {"resolve_legacy_callable"},
        }
        for method_name, required in expected_resolvers.items():
            method = _get_method(tree, "PanelsMixin", method_name)
            actual = {
                node.func.id for node in ast.walk(method)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            }
            self.assertTrue(required.issubset(actual), method_name)

        class FakeSwatch:
            def __init__(self) -> None:
                self.options = {}

            def configure(self, **kwargs) -> None:
                self.options.update(kwargs)

        swatch = FakeSwatch()
        fake_app = SimpleNamespace(btn_ribbon_swatch=swatch)
        PanelsMixin._set_ribbon_colors(fake_app, "#112233", "#445566")
        self.assertEqual(fake_app._active_ngui_color, "#112233")
        self.assertEqual(fake_app._active_ngui_grad_end, "#445566")
        self.assertEqual(swatch.options["bg"], "#112233")

        with mock.patch.object(misora, "HEX_COLOR_RE", re.compile(r"^#legacy$")):
            PanelsMixin._set_ribbon_colors(fake_app, "#legacy", "#legacy")
        self.assertEqual(fake_app._active_ngui_color, "#legacy")
        self.assertEqual(fake_app._active_ngui_grad_end, "#legacy")
        self.assertEqual(swatch.options["activebackground"], "#legacy")

        constructed = {}

        class FakePicker:
            def __init__(self, master, *, primary_hex, secondary_hex) -> None:
                constructed["master"] = master
                constructed["primary_hex"] = primary_hex
                constructed["secondary_hex"] = secondary_hex

        picker_app = SimpleNamespace(
            logger=SimpleNamespace(info=lambda *args: None),
            _color_picker_win=None,
            _active_ngui_color="#123456",
            _active_ngui_grad_end="#ABCDEF",
        )
        with mock.patch.object(misora, "NguiColorPickerPopup", FakePicker):
            PanelsMixin.on_open_color_picker(picker_app)
        self.assertIsInstance(picker_app._color_picker_win, FakePicker)
        self.assertIs(constructed["master"], picker_app)
        self.assertEqual(constructed["primary_hex"], "#123456")
        self.assertEqual(constructed["secondary_hex"], "#ABCDEF")

        calls = []
        wrapper_app = SimpleNamespace(
            _active_ngui_color="#123456",
            _active_ngui_grad_end="#ABCDEF",
            apply_ngui_wrapper=lambda opening, closing: calls.append((opening, closing)),
        )
        PanelsMixin._apply_active_ribbon_color(wrapper_app)
        PanelsMixin._apply_active_ribbon_gradient(wrapper_app)
        self.assertEqual(calls, [("[123456]", "[-]"), ("[123456-ABCDEF]", "[-]")])

    def test_04_tk_vars_master_safeguard_and_teardown_parity(self) -> None:
        panel_path = REPO_ROOT / "ui" / "mixins" / "panels.py"
        panel_tree = ast.parse(panel_path.read_text(encoding="utf-8"), filename=str(panel_path))
        build = _get_method(panel_tree, "PanelsMixin", "_build_main_panels")
        tk_var_attributes = set()
        for node in ast.walk(build):
            if not isinstance(node, (ast.Assign, ast.AnnAssign)):
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            call = node.value
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
                continue
            if not isinstance(call.func.value, ast.Name) or call.func.value.id != "tk" or not call.func.attr.endswith("Var"):
                continue
            for target in targets:
                if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id == "self":
                    tk_var_attributes.add(target.attr)
                    master = next((kw.value for kw in call.keywords if kw.arg == "master"), None)
                    self.assertIsInstance(master, ast.Name)
                    self.assertEqual(master.id, "self")
        self.assertEqual(tk_var_attributes, {"var_dialogue_box_sel", "speaker_var"})
        self.assertTrue(tk_var_attributes.issubset(set(misora.MisoraApp._TK_VAR_ATTRS)))

        dash_assignment = next(
            node for node in ast.walk(build)
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Name)
                and target.value.id == "self"
                and target.attr == "btn_dash"
                for target in node.targets
            )
        )
        dash_calls = [
            node for node in ast.walk(dash_assignment.value)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "Button"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "tk"
        ]
        self.assertEqual(len(dash_calls), 1)
        self.assertTrue(dash_calls[0].args)
        self.assertIsInstance(dash_calls[0].args[0], ast.Name)
        self.assertEqual(dash_calls[0].args[0].id, "self")
        mapped_dash = any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in {"pack", "grid", "place"}
            and isinstance(node.func.value, ast.Attribute)
            and node.func.value.attr == "btn_dash"
            for node in ast.walk(build)
        )
        self.assertFalse(mapped_dash, "self.btn_dash must remain parented to self and unmapped")

        lifecycle_path = REPO_ROOT / "ui" / "kernels" / "lifecycle_prefs_kernel.py"
        lifecycle_tree = ast.parse(lifecycle_path.read_text(encoding="utf-8"), filename=str(lifecycle_path))
        teardown = next(
            node for node in lifecycle_tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_teardown_app_resources"
        )
        identifiers = {
            node.attr for node in ast.walk(lifecycle_tree) if isinstance(node, ast.Attribute)
        } | {
            node.value for node in ast.walk(lifecycle_tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        }
        self.assertIn("_cont_resize_job", identifiers)
        self.assertIn("_color_picker_win", identifiers)
        teardown_source = ast.get_source_segment(lifecycle_path.read_text(encoding="utf-8"), teardown) or ""
        self.assertIn("_cancel_pending_jobs(self)", teardown_source)
        self.assertIn("_release_tk_resources(self)", teardown_source)
        misora_path = REPO_ROOT / "misora.py"
        misora_tree = ast.parse(misora_path.read_text(encoding="utf-8"), filename=str(misora_path))
        wrapper = _get_method(misora_tree, "MisoraApp", "_teardown_app_resources")
        self.assertIn(
            "lifecycle_prefs_kernel._teardown_app_resources(self)",
            ast.get_source_segment(misora_path.read_text(encoding="utf-8"), wrapper) or "",
        )

    def test_05_symbol_indexer_includes_panels_mixin(self) -> None:
        indexer_path = REPO_ROOT / "tools" / "generate_symbol_index.py"
        spec = importlib.util.spec_from_file_location("_mod07_symbol_indexer", indexer_path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        indexer = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = indexer
        spec.loader.exec_module(indexer)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "__init__.py").write_text("", encoding="utf-8")
            (root / "misora.py").write_text("", encoding="utf-8")
            panel_file = root / "ui" / "mixins" / "panels.py"
            panel_file.parent.mkdir(parents=True)
            panel_file.write_text("class PanelsMixin:\n    pass\n", encoding="utf-8")
            indexed = indexer.indexed_paths(root)
            self.assertIn(panel_file.resolve(), indexed)


if __name__ == "__main__":
    unittest.main()
