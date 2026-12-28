#!/usr/bin/env python3
"""Headless regression tests for the MOD-06 ChromeMixin extraction."""

from __future__ import annotations

import ast
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import tkinter as tk
import misora
from ui import legacy_seam
from ui.mixins import ChromeMixin, _ReplaceRowProxy
from ui.mixins import chrome

METHODS = (
    "set_status", "_reset_status", "show_toast", "_display_toast", "_dismiss_toast",
    "_build_menu", "_build_search_bar", "_show_replace_row", "_hide_replace_row",
    "_sync_debug_menu_states", "_build_status_bar", "_sync_recent_files_menu",
    "_clear_recent_files", "_hide_search_bar", "_sync_edit_menu_states",
    "_sync_external_editor_menu",
)
TK_VARS = {
    "var_continuous_view", "var_preview_compiled", "var_show_ngui_ribbon",
    "var_show_left_panel", "var_show_line_numbers", "var_show_column_ruler",
    "search_var", "replace_var", "var_case", "var_regex", "var_ignore_ws",
    "var_inc_bundles", "var_inc_text", "scope_var", "folder_path_var", "var_sync_xuat",
}


def read_source(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def get_method(tree: ast.Module, class_name: str, method_name: str):
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    return next(n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == method_name)


class TestMod06UIMixinsChromeExtract(unittest.TestCase):
    def test_01_standalone_imports_do_not_import_misora(self) -> None:
        code = (
            "import sys\n"
            "import tkinter as tk\n"
            "import ui.legacy_seam\n"
            "import ui.mixins\n"
            "import ui.mixins.chrome\n"
            "assert 'misora' not in sys.modules\n"
            "assert tk._default_root is None\n"
        )
        result = subprocess.run(
            [sys.executable, "-B", "-c", code], cwd=str(REPO_ROOT),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, msg=f"{result.stdout}\n{result.stderr}")

    def test_02_misora_reexports_mro_and_mixin_hygiene(self) -> None:
        self.assertIn(ChromeMixin, misora.MisoraApp.__bases__)
        self.assertIs(misora.MisoraApp.__bases__[-1], tk.Tk)
        self.assertLess(misora.MisoraApp.__mro__.index(ChromeMixin), misora.MisoraApp.__mro__.index(tk.Tk))
        self.assertTrue(issubclass(misora.MisoraApp, tk.Tk))
        self.assertIs(misora._ReplaceRowProxy, chrome._ReplaceRowProxy)
        self.assertIs(chrome.tk, misora.tk)
        self.assertIs(chrome.ttk, misora.ttk)
        for name in METHODS:
            with self.subTest(method=name):
                self.assertIn(name, ChromeMixin.__dict__)
                self.assertNotIn(name, misora.MisoraApp.__dict__)
                self.assertIs(getattr(misora.MisoraApp, name), getattr(ChromeMixin, name))
                self.assertEqual(getattr(ChromeMixin, name).__module__, "ui.mixins.chrome")

        callables = [n for n,v in ChromeMixin.__dict__.items() if not n.startswith("__") and callable(v)]
        self.assertEqual(len(callables), 16)
        for name in ("__init__", "__new__", "__init_subclass__", "destroy"):
            self.assertNotIn(name, ChromeMixin.__dict__)
        for name in METHODS:
            for base in (tk.Tk, tk.Misc, tk.Wm):
                self.assertFalse(hasattr(base, name), f"{name} collides with {base.__name__}")

        path = REPO_ROOT / "ui/mixins/chrome.py"
        tree = ast.parse(read_source(path), filename=str(path))
        self.assertFalse(any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "super"
            for n in ast.walk(tree)
        ))
        for node in tree.body:
            if isinstance(node, ast.Import):
                self.assertFalse(any(a.name == "misora" for a in node.names))
            if isinstance(node, ast.ImportFrom):
                self.assertFalse(node.module == "misora" or (node.module or "").startswith("misora."))

        def top_executable(node):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                return
            yield node
            for child in ast.iter_child_nodes(node):
                yield from top_executable(child)
        calls = [
            n for stmt in tree.body for n in top_executable(stmt)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
            and n.func.id.startswith("resolve_legacy_")
        ]
        self.assertEqual(calls, [])

    def test_03_legacy_seam_and_consumer_interception(self) -> None:
        fallback = object()
        fn_fallback = lambda: None
        with mock.patch.dict(sys.modules, {}, clear=False):
            sys.modules.pop("misora", None)
            self.assertIs(legacy_seam.resolve_legacy_symbol("absent", fallback), fallback)
            self.assertIs(legacy_seam.resolve_legacy_callable("absent", fn_fallback), fn_fallback)
        with mock.patch.dict(sys.modules, {"misora": None}, clear=False):
            self.assertIs(legacy_seam.resolve_legacy_symbol("absent", fallback), fallback)

        stub = ModuleType("misora")
        with mock.patch.dict(sys.modules, {"misora": stub}, clear=False):
            self.assertIs(legacy_seam.resolve_legacy_symbol("missing", fallback), fallback)
            for value in (False, 0, "", {}):
                stub.value = value
                self.assertEqual(legacy_seam.resolve_legacy_symbol("value", fallback), value)
            stub.explicit_none = None
            self.assertIsNone(legacy_seam.resolve_legacy_symbol("explicit_none", fallback))
            sentinel = object()
            stub.sentinel = sentinel
            self.assertIs(legacy_seam.resolve_legacy_symbol("sentinel", fallback), sentinel)
            fn = lambda value: value + 1
            stub.fn = fn
            self.assertIs(legacy_seam.resolve_legacy_callable("fn", fn_fallback), fn)
            stub.not_fn = sentinel
            self.assertIs(legacy_seam.resolve_legacy_callable("not_fn", fn_fallback), fn_fallback)

        main_host = ModuleType("__main__")
        main_host.__file__ = "/tmp/misora.py"
        main_host.MisoraApp = type("MisoraApp", (), {})
        with mock.patch.dict(sys.modules, {"__main__": main_host}, clear=False):
            with mock.patch.dict(sys.modules, {}, clear=False):
                sys.modules.pop("misora", None)
                self.assertIs(legacy_seam._get_legacy_host_module(), main_host)
            with mock.patch.dict(sys.modules, {"misora": ModuleType("misora")}, clear=False):
                self.assertIs(legacy_seam._get_legacy_host_module(), main_host)
        wrong_main = ModuleType("__main__")
        wrong_main.__file__ = "/tmp/runner.py"
        wrong_main.MisoraApp = main_host.MisoraApp
        stub_host = ModuleType("misora")
        with mock.patch.dict(sys.modules, {"__main__": wrong_main, "misora": stub_host}, clear=False):
            self.assertIs(legacy_seam._get_legacy_host_module(), stub_host)

        path = REPO_ROOT / "ui/mixins/chrome.py"
        tree = ast.parse(read_source(path), filename=str(path))
        required = {
            "_build_menu": {"resolve_legacy_symbol", "resolve_legacy_callable"},
            "_build_search_bar": {"resolve_legacy_symbol", "resolve_legacy_callable"},
            "_build_status_bar": {"resolve_legacy_callable"},
            "_display_toast": {"resolve_legacy_callable"},
            "_sync_debug_menu_states": {"resolve_legacy_symbol"},
            "_sync_recent_files_menu": {"resolve_legacy_symbol"},
        }
        for name, req in required.items():
            method = get_method(tree, "ChromeMixin", name)
            called = {n.func.id for n in ast.walk(method) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
            self.assertTrue(req.issubset(called), name)

        self.assertEqual(chrome._DEFAULT_DEBUG_LOG_PATH, misora.DEBUG_LOG_PATH)
        menu = mock.Mock()
        fake_app = SimpleNamespace(debug_menu=menu, _idx_open_log=1, _idx_clear_log=2)
        with tempfile.TemporaryDirectory() as folder:
            present, absent = Path(folder) / "present.log", Path(folder) / "absent.log"
            present.write_text("log", encoding="utf-8")
            with mock.patch.object(misora, "DEBUG_LOG_PATH", present):
                ChromeMixin._sync_debug_menu_states(fake_app)
            self.assertEqual(menu.entryconfig.call_args_list, [
                mock.call(1, state="normal"), mock.call(2, state="normal")
            ])
            menu.reset_mock()
            with mock.patch.object(misora, "DEBUG_LOG_PATH", absent):
                ChromeMixin._sync_debug_menu_states(fake_app)
            self.assertEqual(menu.entryconfig.call_args_list, [
                mock.call(1, state="disabled"), mock.call(2, state="disabled")
            ])

        app = SimpleNamespace(_replace_row_visible=False)
        app._show_replace_row = mock.Mock(side_effect=lambda: setattr(app, "_replace_row_visible", True))
        app._hide_replace_row = mock.Mock(side_effect=lambda: setattr(app, "_replace_row_visible", False))
        proxy = _ReplaceRowProxy(app)
        proxy.pack()
        self.assertTrue(proxy.winfo_viewable())
        self.assertEqual(proxy.winfo_manager(), "grid")
        proxy.pack_forget()
        self.assertFalse(proxy.winfo_viewable())
        self.assertEqual(proxy.winfo_manager(), "")
        proxy.grid()
        self.assertTrue(proxy.winfo_viewable())
        proxy.grid_remove()
        self.assertFalse(proxy.winfo_viewable())
        self.assertEqual(app._show_replace_row.call_count, 2)
        self.assertEqual(app._hide_replace_row.call_count, 2)

    def test_04_tk_vars_master_and_teardown_parity(self) -> None:
        path = REPO_ROOT / "ui/mixins/chrome.py"
        tree = ast.parse(read_source(path), filename=str(path))
        mixin = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ChromeMixin")
        found, calls = set(), []
        for node in ast.walk(mixin):
            if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Call):
                continue
            call = node.value
            if not (isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name)
                    and call.func.value.id == "tk" and call.func.attr.endswith("Var")):
                continue
            calls.append(call)
            for target in node.targets:
                if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id == "self":
                    found.add(target.attr)
            self.assertTrue(any(k.arg == "master" and isinstance(k.value, ast.Name) and k.value.id == "self"
                                for k in call.keywords), call.func.attr)
        self.assertEqual(len(calls), 16)
        self.assertEqual(found, TK_VARS)
        self.assertTrue(TK_VARS.issubset(set(misora.MisoraApp._TK_VAR_ATTRS)))
        self.assertFalse(any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "after_idle"
            for n in ast.walk(tree)
        ))

        lifecycle_path = REPO_ROOT / "ui" / "kernels" / "lifecycle_prefs_kernel.py"
        lifecycle_source = read_source(lifecycle_path)
        lifecycle_tree = ast.parse(lifecycle_source, filename=str(lifecycle_path))
        teardown = next(
            n for n in lifecycle_tree.body
            if isinstance(n, ast.FunctionDef) and n.name == "_teardown_app_resources"
        )
        attrs = {n.attr for n in ast.walk(lifecycle_tree) if isinstance(n, ast.Attribute)}
        str_consts = {
            n.value
            for n in ast.walk(lifecycle_tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
        }
        for name in ("_status_after_id", "_toast_after_id"):
            self.assertIn(name, attrs | str_consts)
        for name in ("_toast_queue", "_toast_widget", "_toast_active"):
            self.assertIn(name, attrs)
        teardown_source = ast.get_source_segment(lifecycle_source, teardown) or ""
        self.assertIn("_cancel_pending_jobs(self)", teardown_source)
        src_path = REPO_ROOT / "misora.py"
        misora_tree = ast.parse(read_source(src_path), filename=str(src_path))
        wrapper = get_method(misora_tree, "MisoraApp", "_teardown_app_resources")
        self.assertIn(
            "lifecycle_prefs_kernel._teardown_app_resources(self)",
            ast.get_source_segment(read_source(src_path), wrapper) or "",
        )

    def test_05_symbol_indexer_includes_legacy_seam_and_mixins(self) -> None:
        namespace = runpy.run_path(
            str(REPO_ROOT / "tools/generate_symbol_index.py"),
            run_name="mod06_symbol_index_generator",
        )
        indexed = {p.relative_to(REPO_ROOT).as_posix() for p in namespace["indexed_paths"](REPO_ROOT)}
        for path in ("ui/legacy_seam.py", "ui/mixins/__init__.py", "ui/mixins/chrome.py"):
            self.assertIn(path, indexed)


if __name__ == "__main__":
    unittest.main()
