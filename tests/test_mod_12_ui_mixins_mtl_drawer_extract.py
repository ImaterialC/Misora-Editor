#!/usr/bin/env python3
"""Headless regression tests for the MOD-12 MtlDrawerMixin extraction."""

from __future__ import annotations

import ast
import builtins
import importlib.util
import queue
import subprocess
import symtable
import sys
import tempfile
import unittest
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import tkinter as tk
import misora
from ui.mixins import (
    AllScriptViewMixin,
    ChromeMixin,
    MtlDrawerMixin,
    PanelsMixin,
    ShellIntegrationMixin,
    SideDrawerMixin,
    SpeakerAutocompleteMixin,
)
from ui.mixins import mtl_drawer


MTL_DRAWER_METHODS = (
    "on_open_translator_assistant",
    "_build_mtl_tab",
    "_build_mtl_all_script_pane",
    "_apply_mtl_all_script_theme_tags",
    "_set_mtl_drawer_mode",
    "_set_mtl_drawer_engine_enabled",
    "_on_mtl_drawer_engine_toggled",
    "_rebuild_mtl_drawer_cards",
    "_on_mtl_globe_open",
    "_get_mtl_drawer_active_box",
    "_refresh_mtl_drawer_box",
    "_mtl_drawer_cache_put",
    "_on_mtl_drawer_refresh_all",
    "_on_mtl_drawer_refresh_engine",
    "_dispatch_mtl_drawer_engine",
    "_poll_mtl_drawer_queue",
    "_is_mtl_empty_or_punct",
    "_mtl_all_ctx_key",
    "_find_box_index_by_uid",
    "_flush_mtl_all_scratchpad",
    "_load_mtl_all_scratchpad",
    "_on_mtl_all_engine_changed",
    "_on_mtl_all_list_click",
    "_refresh_mtl_all_script_view",
    "_dispatch_mtl_all_box",
    "_on_mtl_all_script_refresh_selected",
)
MTL_DRAWER_CONSTANTS = (
    "_MTL_DRAWER_ENGINE_ORDER",
    "_MTL_DRAWER_PAID_ENGINES",
    "_MTL_DRAWER_CACHE_MAX",
    "_MTL_GLOBE_URLS",
)
EXCLUDED_KERNEL_METHODS = (
    "on_open_mtl_settings",
    "on_open_ai_prompt_settings",
    "_on_mtl_drawer_apply_engine",
    "_cancel_mtl_all_batch",
    "_on_mtl_all_script_apply_selected",
    "_on_mtl_all_script_translate_all",
    "_on_mtl_all_script_apply_all",
    "on_translate_current_box",
    "_poll_mtl_queue",
    "on_batch_translate",
)
MIXINS = (
    ChromeMixin,
    PanelsMixin,
    SideDrawerMixin,
    SpeakerAutocompleteMixin,
    AllScriptViewMixin,
    ShellIntegrationMixin,
    MtlDrawerMixin,
)


def _get_method(tree: ast.Module, class_name: str, method_name: str) -> ast.FunctionDef:
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    return next(
        node for node in cls.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method_name
    )


def _call_name(node: ast.Call) -> str:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return ""


def _resolver_map(method: ast.FunctionDef) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for node in ast.walk(method):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        if node.func.id not in {"resolve_legacy_callable", "resolve_legacy_symbol"}:
            continue
        if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            found.setdefault(node.func.id, set()).add(node.args[0].value)
    return found


def _callable_names(cls: type) -> set[str]:
    return {
        name for name, value in cls.__dict__.items()
        if not name.startswith("__") and (callable(value) or isinstance(value, staticmethod))
    }


class TestMod12UIMixinsMtlDrawerExtract(unittest.TestCase):
    def test_01_standalone_imports_do_not_import_misora(self) -> None:
        code = (
            "import sys\n"
            "import tkinter as tk\n"
            "import ui.mixins\n"
            "import ui.mixins.mtl_drawer\n"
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

    def test_02_misora_mro_and_mtl_drawer_hygiene(self) -> None:
        self.assertIn(MtlDrawerMixin, misora.MisoraApp.__bases__)
        self.assertIs(misora.MisoraApp.__bases__[-1], tk.Tk)
        self.assertLess(
            misora.MisoraApp.__mro__.index(MtlDrawerMixin),
            misora.MisoraApp.__mro__.index(tk.Tk),
        )
        self.assertTrue(issubclass(misora.MisoraApp, tk.Tk))

        for name in MTL_DRAWER_CONSTANTS:
            with self.subTest(constant=name):
                self.assertIn(name, MtlDrawerMixin.__dict__)
                self.assertNotIn(name, misora.MisoraApp.__dict__)
                self.assertIs(getattr(misora.MisoraApp, name), getattr(MtlDrawerMixin, name))

        for name in MTL_DRAWER_METHODS:
            with self.subTest(method=name):
                self.assertIn(name, MtlDrawerMixin.__dict__)
                self.assertNotIn(name, misora.MisoraApp.__dict__)
                self.assertIs(getattr(misora.MisoraApp, name), getattr(MtlDrawerMixin, name))
                self.assertEqual(getattr(MtlDrawerMixin, name).__module__, "ui.mixins.mtl_drawer")

        drawer_callables = _callable_names(MtlDrawerMixin)
        self.assertEqual(len(drawer_callables), 26)
        self.assertEqual(drawer_callables, set(MTL_DRAWER_METHODS))

        for name in EXCLUDED_KERNEL_METHODS:
            with self.subTest(excluded=name):
                self.assertIn(name, misora.MisoraApp.__dict__)
                self.assertNotIn(name, MtlDrawerMixin.__dict__)

        callable_sets = {cls.__name__: _callable_names(cls) for cls in MIXINS}
        for i, left in enumerate(MIXINS):
            for right in MIXINS[i + 1:]:
                self.assertTrue(
                    callable_sets[left.__name__].isdisjoint(callable_sets[right.__name__]),
                    f"{left.__name__} collides with {right.__name__}",
                )

        for name in ("__init__", "__new__", "__init_subclass__", "destroy"):
            self.assertNotIn(name, MtlDrawerMixin.__dict__)
        tk_names = set(dir(tk.Tk)) | set(dir(tk.Misc)) | set(dir(tk.Wm))
        self.assertTrue(drawer_callables.isdisjoint(tk_names))

        mixin_path = REPO_ROOT / "ui" / "mixins" / "mtl_drawer.py"
        source = mixin_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(mixin_path))
        mixin_class = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MtlDrawerMixin")
        mixin_nodes = [child for child in mixin_class.body if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))]
        self.assertEqual(len(mixin_nodes), 26)

        self.assertFalse(
            any(
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "super"
                for node in ast.walk(mixin_class)
            ),
            "MtlDrawerMixin must not call super()",
        )
        self.assertFalse(
            any(
                isinstance(node, ast.Call)
                and _call_name(node) in {"destroy", "after_idle", "after_cancel"}
                for node in ast.walk(mixin_class)
            ),
            "MtlDrawerMixin must not call destroy(), after_idle(), or after_cancel()",
        )
        self.assertFalse(
            any(
                isinstance(node, ast.Import) and any(alias.name == "misora" for alias in node.names)
                or isinstance(node, ast.ImportFrom) and node.module == "misora"
                for node in ast.walk(tree)
            )
        )

        module_level_resolvers = []
        for statement in tree.body:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            module_level_resolvers.extend(
                node for node in ast.walk(statement)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id.startswith("resolve_legacy_")
            )
        self.assertEqual(module_level_resolvers, [])

        parameter_resolvers = []
        for function in (
            node for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
        ):
            defaults = list(function.args.defaults) + [
                value for value in function.args.kw_defaults if value is not None
            ]
            parameter_resolvers.extend(
                node for default in defaults for node in ast.walk(default)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id.startswith("resolve_legacy_")
            )
        self.assertEqual(parameter_resolvers, [])

        forbidden_names = {"inject_box", "undo_journal", "_modified_boxes"}
        forbidden_references = [
            node for node in ast.walk(mixin_class)
            if isinstance(node, ast.Name) and node.id in forbidden_names
            or isinstance(node, ast.Attribute) and node.attr in forbidden_names
        ]
        self.assertEqual(forbidden_references, [])

        after_calls = [
            node for node in ast.walk(mixin_class)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "after"
        ]
        self.assertEqual(len(after_calls), 3)
        for call in after_calls:
            self.assertEqual(call.args[0].value, 50)
        after_methods = {
            method.name
            for method in mixin_nodes
            if any(
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "after"
                for node in ast.walk(method)
            )
        }
        self.assertEqual(
            after_methods,
            {"_dispatch_mtl_drawer_engine", "_poll_mtl_drawer_queue", "_dispatch_mtl_all_box"},
        )

        imported = set()
        for node in tree.body:
            if isinstance(node, ast.Import):
                imported.update(alias.asname or alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.update(alias.asname or alias.name for alias in node.names)
        used_names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        runtime_imports = imported - {"annotations", "Box"}
        self.assertEqual(runtime_imports - used_names, set(), "unused runtime imports")

        table = symtable.symtable(source, str(mixin_path), "exec")
        module_names = {
            item.get_name()
            for item in table.get_symbols()
            if item.is_assigned() or item.is_imported() or item.is_namespace()
        }
        builtin_names = set(dir(builtins))
        undefined_globals = set()

        def inspect_scope(scope: symtable.SymbolTable) -> None:
            for symbol in scope.get_symbols():
                if symbol.is_referenced() and symbol.is_global():
                    name = symbol.get_name()
                    if name not in module_names and name not in builtin_names:
                        undefined_globals.add(name)
            for child in scope.get_children():
                inspect_scope(child)

        inspect_scope(table)
        self.assertEqual(undefined_globals, set(), f"undefined global names: {sorted(undefined_globals)}")

    def test_03_legacy_seam_and_behavioral_interception(self) -> None:
        mixin_path = REPO_ROOT / "ui" / "mixins" / "mtl_drawer.py"
        tree = ast.parse(mixin_path.read_text(encoding="utf-8"), filename=str(mixin_path))
        expected = {
            "_build_mtl_tab": {"resolve_legacy_callable": {"create_tooltip"}},
            "_build_mtl_all_script_pane": {"resolve_legacy_callable": {"best_contrast_fg", "create_tooltip"}},
            "_apply_mtl_all_script_theme_tags": {"resolve_legacy_callable": {"best_contrast_fg"}},
            "_rebuild_mtl_drawer_cards": {"resolve_legacy_callable": {"best_contrast_fg", "create_tooltip"}},
            "_on_mtl_globe_open": {"resolve_legacy_symbol": {"webbrowser"}},
            "_refresh_mtl_drawer_box": {"resolve_legacy_callable": {"_get_box_uid", "_hash_mtl_source"}},
            "_on_mtl_drawer_refresh_all": {
                "resolve_legacy_symbol": {"messagebox"},
                "resolve_legacy_callable": {"_hash_mtl_source"},
            },
            "_dispatch_mtl_drawer_engine": {
                "resolve_legacy_symbol": {"MTLConfig"},
                "resolve_legacy_callable": {"translate_async", "_get_box_uid", "_hash_mtl_source"},
            },
            "_poll_mtl_drawer_queue": {"resolve_legacy_callable": {"_get_box_uid", "_hash_mtl_source"}},
            "_find_box_index_by_uid": {"resolve_legacy_callable": {"_get_box_uid"}},
            "_load_mtl_all_scratchpad": {"resolve_legacy_callable": {"_hash_mtl_source"}},
            "_refresh_mtl_all_script_view": {"resolve_legacy_callable": {"_get_box_uid", "_hash_mtl_source"}},
            "_dispatch_mtl_all_box": {
                "resolve_legacy_symbol": {"MTLConfig"},
                "resolve_legacy_callable": {"translate_async", "_get_box_uid", "_hash_mtl_source"},
            },
        }
        for method_name, requirements in expected.items():
            method = _get_method(tree, "MtlDrawerMixin", method_name)
            actual = _resolver_map(method)
            for resolver, symbols in requirements.items():
                self.assertTrue(
                    symbols.issubset(actual.get(resolver, set())),
                    f"{method_name} is missing {resolver} for {symbols - actual.get(resolver, set())}",
                )

        callable_raw = {"best_contrast_fg", "create_tooltip", "translate_async", "_get_box_uid", "_hash_mtl_source"}
        symbol_raw = {"messagebox", "webbrowser", "MTLConfig"}
        for method_name in expected:
            method = _get_method(tree, "MtlDrawerMixin", method_name)
            raw_calls = [
                node for node in ast.walk(method)
                if isinstance(node, ast.Call)
                and (
                    isinstance(node.func, ast.Name) and node.func.id in callable_raw
                    or isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id in symbol_raw
                )
            ]
            self.assertEqual(raw_calls, [], f"{method_name} retained raw host-patched calls")

        fallback_box = SimpleNamespace(
            uid=0,
            segs=[SimpleNamespace(record=SimpleNamespace(uid=4711))],
        )
        self.assertEqual(mtl_drawer._fallback_get_box_uid(fallback_box), misora._get_box_uid(fallback_box))
        self.assertIsNone(mtl_drawer._fallback_get_box_uid(None))
        source_text = "  source text\n"
        self.assertEqual(mtl_drawer._fallback_hash_mtl_source(source_text), misora._hash_mtl_source(source_text))

        opened = []
        globe_app = SimpleNamespace(
            _MTL_GLOBE_URLS=MtlDrawerMixin._MTL_GLOBE_URLS,
            _get_mtl_drawer_active_box=lambda: None,
            safe_clipboard_set=lambda _text: True,
            show_toast=lambda _message, **_kwargs: None,
        )
        with mock.patch.object(
            misora,
            "webbrowser",
            SimpleNamespace(open=lambda *args, **kwargs: opened.append((args, kwargs))),
        ):
            MtlDrawerMixin._on_mtl_globe_open(globe_app, "Google")
        self.assertEqual(len(opened), 1)
        self.assertEqual(opened[0][0][0], MtlDrawerMixin._MTL_GLOBE_URLS["Google"])
        self.assertEqual(opened[0][1], {"new": 2})

        translated = []
        scheduled = []
        poll_callback = lambda: None

        class FakeConfig:
            def __init__(self) -> None:
                self.active_engine = ""
                self.protect_tags = False

        class FakeMTLConfig:
            @staticmethod
            def from_dict(_value):
                return FakeConfig()

        fake_box = SimpleNamespace(uid=88, clean_text="Japanese source")
        fake_app = SimpleNamespace(
            _get_mtl_drawer_active_box=lambda: (2, fake_box),
            show_toast=lambda _message: None,
            _mtl_drawer_cards={},
            _mtl_drawer_cache=OrderedDict(),
            _mtl_drawer_req_seq=0,
            _mtl_drawer_latest_seq={},
            _mtl_single_pending=0,
            _mtl_drawer_queue=queue.Queue(),
            _mtl_drawer_poll_id=None,
            mtl_config=SimpleNamespace(to_dict=lambda: {"active_engine": "Google"}),
            current_file_path=None,
            current_doc=SimpleNamespace(boxes=[fake_box]),
            xuat_entries=None,
            winfo_exists=lambda: True,
            after=lambda delay, callback: (scheduled.append((delay, callback)) or "scheduled-id"),
            _poll_mtl_drawer_queue=poll_callback,
        )

        def translate_spy(*args, **kwargs):
            translated.append((args, kwargs))

        with (
            mock.patch.object(misora, "MTLConfig", FakeMTLConfig),
            mock.patch.object(misora, "translate_async", translate_spy),
        ):
            MtlDrawerMixin._dispatch_mtl_drawer_engine(fake_app, "Google", bypass_cache=True)

        self.assertEqual(len(translated), 1)
        self.assertEqual(translated[0][0][0], "Japanese source")
        self.assertEqual(fake_app._mtl_single_pending, 1)
        self.assertEqual(scheduled, [(50, poll_callback)])
        self.assertEqual(fake_app._mtl_drawer_poll_id, "scheduled-id")

        cache_app = SimpleNamespace(
            _mtl_drawer_cache=OrderedDict(),
            _MTL_DRAWER_CACHE_MAX=MtlDrawerMixin._MTL_DRAWER_CACHE_MAX,
        )
        for index in range(cache_app._MTL_DRAWER_CACHE_MAX + 1):
            MtlDrawerMixin._mtl_drawer_cache_put(cache_app, "Google", str(index), "translated")
        self.assertEqual(len(cache_app._mtl_drawer_cache), MtlDrawerMixin._MTL_DRAWER_CACHE_MAX)
        self.assertNotIn(("Google", "0"), cache_app._mtl_drawer_cache)
        self.assertTrue(MtlDrawerMixin._is_mtl_empty_or_punct(" \n!? "))
        self.assertTrue(MtlDrawerMixin._is_mtl_empty_or_punct(""))
        self.assertFalse(MtlDrawerMixin._is_mtl_empty_or_punct("hello"))

    def test_04_tk_vars_and_teardown_parity(self) -> None:
        mixin_path = REPO_ROOT / "ui" / "mixins" / "mtl_drawer.py"
        mixin_tree = ast.parse(mixin_path.read_text(encoding="utf-8"), filename=str(mixin_path))
        variable_calls = [
            node for node in ast.walk(mixin_tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "tk"
            and node.func.attr.endswith("Var")
        ]
        self.assertEqual(len(variable_calls), 1)
        self.assertEqual(variable_calls[0].func.attr, "StringVar")
        master = next((kw.value for kw in variable_calls[0].keywords if kw.arg == "master"), None)
        self.assertIsInstance(master, ast.Name)
        self.assertEqual(master.id, "self")
        self.assertIn("var_mtl_all_engine", misora.MisoraApp._TK_VAR_ATTRS)

        lifecycle_path = REPO_ROOT / "ui" / "kernels" / "lifecycle_prefs_kernel.py"
        lifecycle_tree = ast.parse(lifecycle_path.read_text(encoding="utf-8"), filename=str(lifecycle_path))
        next(
            node for node in lifecycle_tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_teardown_app_resources"
        )
        attributes = {
            node.attr for node in ast.walk(lifecycle_tree)
            if isinstance(node, ast.Attribute)
        }
        string_constants = {
            node.value for node in ast.walk(lifecycle_tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        }
        self.assertIn("_mtl_drawer_poll_id", attributes | string_constants)
        self.assertIn("_mtl_drawer_engine_vars", attributes | string_constants)
        self.assertTrue(
            any(
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "_cancel_mtl_all_batch"
                for node in ast.walk(lifecycle_tree)
            )
        )
        misora_path = REPO_ROOT / "misora.py"
        misora_source = misora_path.read_text(encoding="utf-8")
        misora_tree = ast.parse(misora_source, filename=str(misora_path))
        wrapper = _get_method(misora_tree, "MisoraApp", "_teardown_app_resources")
        self.assertIn("lifecycle_prefs_kernel._teardown_app_resources(self)", ast.get_source_segment(misora_source, wrapper) or "")

    def test_05_symbol_indexer_includes_mtl_drawer_mixin(self) -> None:
        indexer_path = REPO_ROOT / "tools" / "generate_symbol_index.py"
        spec = importlib.util.spec_from_file_location("_mod12_symbol_indexer", indexer_path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        indexer = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = indexer
        spec.loader.exec_module(indexer)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "__init__.py").write_text("", encoding="utf-8")
            (root / "misora.py").write_text("", encoding="utf-8")
            mixin_file = root / "ui" / "mixins" / "mtl_drawer.py"
            mixin_file.parent.mkdir(parents=True)
            mixin_file.write_text("class MtlDrawerMixin:\n    pass\n", encoding="utf-8")
            self.assertIn(mixin_file.resolve(), indexer.indexed_paths(root))


if __name__ == "__main__":
    unittest.main()
