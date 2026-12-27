"""Headless regression guards for the MOD-13 SearchReplaceMixin extraction."""

from __future__ import annotations

import ast
import builtins
import importlib.util
import pathlib
import queue
import re
import subprocess
import symtable
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import tkinter as tk

import misora
import ui.mixins.search_replace as search_replace
from ui.mixins import (
    AllScriptViewMixin,
    ChromeMixin,
    MtlDrawerMixin,
    PanelsMixin,
    SearchReplaceMixin,
    ShellIntegrationMixin,
    SideDrawerMixin,
    SpeakerAutocompleteMixin,
)

ROOT = pathlib.Path(__file__).resolve().parents[1]
MIXIN_PATH = pathlib.Path(search_replace.__file__).resolve()
MIXIN_SOURCE = MIXIN_PATH.read_text(encoding="utf-8")
MISORA_SOURCE = pathlib.Path(misora.__file__).read_text(encoding="utf-8")
MISORA_TREE = ast.parse(MISORA_SOURCE, filename=str(misora.__file__))

METHOD_NAMES = (
    "_resolve_project_search_roots",
    "_get_project_display_path",
    "_on_folder_path_var_trace",
    "_sync_scope_widgets",
    "on_browse_scope_path",
    "on_browse_project_folder",
    "on_show_find",
    "on_show_find_in_files",
    "on_show_replace",
    "on_start_search",
    "_reset_search_results_state",
    "on_cancel_search",
    "_run_background_search",
    "_process_search_queue",
    "_render_search_results",
    "_on_results_click",
    "_on_results_step",
    "_select_result_index",
    "on_clear_search",
    "_apply_compiled_replacement",
)

EXCLUDED_METHODS = (
    "_highlight_dialogue_matches",
    "_on_ctrl_h",
    "_on_ctrl_f",
    "_on_ctrl_shift_f",
    "_replace_box_preserving_segments",
    "_confirm_closed_files_for_op",
    "on_replace_next",
    "on_replace_all",
)

def _class_node(tree, name):
    return next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name)


def _method_node(tree, class_name, method_name):
    cls = _class_node(tree, class_name)
    return next(
        node for node in cls.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method_name
    )


def _calls_named(node, name):
    return [
        child for child in ast.walk(node)
        if isinstance(child, ast.Call)
        and (
            isinstance(child.func, ast.Name) and child.func.id == name
            or isinstance(child.func, ast.Attribute) and child.func.attr == name
        )
    ]


class SearchReplaceExtractionTests(unittest.TestCase):
    def test_01_standalone_imports_do_not_import_misora(self):
        code = (
            "import sys\n"
            "import tkinter as tk\n"
            "import ui.mixins\n"
            "import ui.mixins.search_replace\n"
            "assert 'misora' not in sys.modules, sorted(k for k in sys.modules if k == 'misora' or k.startswith('misora.'))\n"
            "assert tk._default_root is None\n"
        )
        completed = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(completed.returncode, 0)

    def test_02_misora_mro_and_search_replace_hygiene(self):
        app = misora.MisoraApp
        self.assertIn(SearchReplaceMixin, app.__bases__)
        self.assertIs(app.__bases__[-1], tk.Tk)
        self.assertLess(app.__mro__.index(SearchReplaceMixin), app.__mro__.index(tk.Tk))
        self.assertTrue(issubclass(app, tk.Tk))

        self.assertIs(search_replace.tk, misora.tk)
        self.assertIs(search_replace.messagebox, misora.messagebox)
        self.assertIs(search_replace.filedialog, misora.filedialog)

        for name in METHOD_NAMES:
            with self.subTest(method=name):
                self.assertIn(name, SearchReplaceMixin.__dict__)
                self.assertNotIn(name, app.__dict__)
                self.assertIs(getattr(app, name), getattr(SearchReplaceMixin, name))
                self.assertEqual(getattr(SearchReplaceMixin, name).__module__, "ui.mixins.search_replace")

        mixin_callables = [
            value for name, value in vars(SearchReplaceMixin).items()
            if not name.startswith("__") and callable(value)
        ]
        self.assertEqual(len(mixin_callables), 20)

        for name in EXCLUDED_METHODS:
            with self.subTest(excluded=name):
                self.assertIn(name, app.__dict__)
                self.assertNotIn(name, SearchReplaceMixin.__dict__)

        all_mixins = (
            ChromeMixin,
            PanelsMixin,
            SideDrawerMixin,
            SpeakerAutocompleteMixin,
            AllScriptViewMixin,
            ShellIntegrationMixin,
            MtlDrawerMixin,
            SearchReplaceMixin,
        )
        callable_ids = []
        for mixin in all_mixins:
            current = {
                id(value) for name, value in vars(mixin).items()
                if not name.startswith("__") and callable(value)
            }
            for previous in callable_ids:
                self.assertTrue(previous.isdisjoint(current), mixin.__name__)
            callable_ids.append(current)

        for name in ("__init__", "__new__", "__init_subclass__", "destroy"):
            self.assertNotIn(name, SearchReplaceMixin.__dict__)
        own_names = {
            name for name in SearchReplaceMixin.__dict__
            if not name.startswith("__")
        }
        for tk_type in (tk.Tk, tk.Misc, tk.Wm):
            self.assertTrue(own_names.isdisjoint(set(vars(tk_type))), tk_type.__name__)

        source_tree = ast.parse(MIXIN_SOURCE, filename=str(MIXIN_PATH))
        self.assertEqual(compile(MIXIN_SOURCE, str(MIXIN_PATH), "exec").co_name, "<module>")
        for node in ast.walk(source_tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotEqual(node.func.id, "super")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                self.assertNotIn(node.func.attr, ("after_idle", "after_cancel"))
                self.assertFalse(
                    isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "tk"
                    and node.func.attr.endswith("Var")
                )
            if isinstance(node, ast.Name):
                self.assertNotIn(
                    node.id,
                    ("inject_box", "undo_journal", "_modified_boxes", "save_bundle_story", "write_atomic_utf8"),
                )
            if isinstance(node, ast.Attribute):
                self.assertNotIn(
                    node.attr,
                    ("inject_box", "undo_journal", "_modified_boxes", "save_bundle_story", "write_atomic_utf8"),
                )

        for node in source_tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            self.assertEqual(_calls_named(node, "resolve_legacy_symbol"), [])
            self.assertEqual(_calls_named(node, "resolve_legacy_callable"), [])

        for node in ast.walk(source_tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defaults = list(node.args.defaults) + [
                    value for value in node.args.kw_defaults if value is not None
                ]
                for default in defaults:
                    self.assertEqual(_calls_named(default, "resolve_legacy_symbol"), [])
                    self.assertEqual(_calls_named(default, "resolve_legacy_callable"), [])

        after_calls = []
        for cls in [node for node in source_tree.body if isinstance(node, ast.ClassDef)]:
            for fn in [node for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]:
                for call in ast.walk(fn):
                    if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "after":
                        after_calls.append((fn.name, call))
        self.assertEqual({name for name, _ in after_calls}, {"on_start_search", "_process_search_queue"})
        self.assertEqual(len(after_calls), 2)
        for method_name, call in after_calls:
            self.assertIn(method_name, ("on_start_search", "_process_search_queue"))
            self.assertTrue(call.args)
            self.assertIsInstance(call.args[0], ast.Constant)
            self.assertEqual(call.args[0].value, 100)

        imported_names = set()
        for node in source_tree.body:
            if isinstance(node, ast.Import):
                imported_names.update(alias.asname or alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.module == "__future__":
                    continue
                imported_names.update(alias.asname or alias.name for alias in node.names)
        loaded_names = {
            node.id for node in ast.walk(source_tree)
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
        }
        self.assertTrue(imported_names.issubset(loaded_names), sorted(imported_names - loaded_names))

        root_table = symtable.symtable(MIXIN_SOURCE, str(MIXIN_PATH), "exec")
        module_symbols = {symbol.get_name() for symbol in root_table.get_symbols()}
        builtin_names = set(dir(builtins))
        unresolved = set()
        pending = list(root_table.get_children())
        while pending:
            table = pending.pop()
            pending.extend(table.get_children())
            for symbol in table.get_symbols():
                if symbol.is_global() and symbol.is_referenced():
                    if symbol.get_name() not in module_symbols and symbol.get_name() not in builtin_names:
                        unresolved.add(symbol.get_name())
        self.assertEqual(unresolved, set())

        self.assertFalse(any(
            isinstance(node, ast.Import) and any(alias.name == "misora" or alias.name.startswith("misora.") for alias in node.names)
            or isinstance(node, ast.ImportFrom) and (node.module == "misora" or (node.module or "").startswith("misora."))
            for node in ast.walk(source_tree)
        ))

    def test_03_legacy_seam_and_behavioral_interception(self):
        source_tree = ast.parse(MIXIN_SOURCE, filename=str(MIXIN_PATH))
        requirements = {
            "_get_project_display_path": ("resolve_legacy_symbol", "SCRIPT_DIR"),
            "on_start_search": ("resolve_legacy_symbol", "filedialog"),
            "on_browse_project_folder": ("resolve_legacy_symbol", "filedialog"),
            "_run_background_search": ("resolve_legacy_callable", "_put_queue_cancellable"),
        }
        for method_name, (resolver, symbol) in requirements.items():
            fn = _method_node(source_tree, "SearchReplaceMixin", method_name)
            found = [
                call for call in _calls_named(fn, resolver)
                if call.args and isinstance(call.args[0], ast.Constant) and call.args[0].value == symbol
            ]
            self.assertTrue(found, (method_name, resolver, symbol))

        start_fn = _method_node(source_tree, "SearchReplaceMixin", "on_start_search")
        start_symbols = {
            call.args[0].value for call in _calls_named(start_fn, "resolve_legacy_symbol")
            if call.args and isinstance(call.args[0], ast.Constant)
        }
        self.assertTrue({"filedialog", "messagebox"}.issubset(start_symbols))

        def raw_call(node, symbol):
            for call in ast.walk(node):
                if not isinstance(call, ast.Call):
                    continue
                fn = call.func
                if isinstance(fn, ast.Name) and fn.id == symbol:
                    return True
                if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id == symbol:
                    return True
            return False

        for method_name, symbols in (
            ("on_start_search", ("filedialog", "messagebox")),
            ("on_browse_project_folder", ("filedialog",)),
            ("_run_background_search", ("_put_queue_cancellable",)),
        ):
            fn = _method_node(source_tree, "SearchReplaceMixin", method_name)
            for symbol in symbols:
                self.assertFalse(raw_call(fn, symbol), (method_name, symbol))

        project_path_fn = _method_node(source_tree, "SearchReplaceMixin", "_get_project_display_path")
        self.assertFalse(any(
            isinstance(node, ast.Name) and node.id == "SCRIPT_DIR"
            for node in ast.walk(project_path_fn)
        ))
        worker_fn = _method_node(source_tree, "SearchReplaceMixin", "_run_background_search")
        legacy_queue_calls = [
            node for node in ast.walk(worker_fn)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_legacy_put_queue_cancellable"
        ]
        self.assertEqual(len(legacy_queue_calls), 3)

        self.assertEqual(search_replace._DEFAULT_SCRIPT_DIR, misora.SCRIPT_DIR)

        open_queue = queue.Queue()
        token = object()
        self.assertTrue(search_replace._fallback_put_queue_cancellable(open_queue, token))
        self.assertIs(open_queue.get_nowait(), token)

        full_queue = queue.Queue(maxsize=1)
        full_queue.put_nowait("occupied")
        cancelled = threading.Event()
        cancelled.set()
        self.assertFalse(search_replace._fallback_put_queue_cancellable(
            full_queue, "blocked", cancel_event=cancelled
        ))

        sentinel_dir = pathlib.Path(tempfile.gettempdir()) / "mod13-host-patched-script-dir"
        fake_app = SimpleNamespace(
            project_folder=None,
            bepinex_project_folder=None,
            xuat_search_roots=[],
        )
        with patch.object(misora, "SCRIPT_DIR", sentinel_dir):
            self.assertEqual(
                SearchReplaceMixin._get_project_display_path(fake_app),
                str(sentinel_dir.parent),
            )

        event = threading.Event()
        class FakeWidget:
            def config(self, **kwargs):
                self.kwargs = kwargs

        class FakeLogger:
            def info(self, *args, **kwargs):
                self.last = (args, kwargs)

        cancel_app = SimpleNamespace(
            search_cancel_flag=False,
            _search_cancel_event=event,
            _is_searching=True,
            btn_cancel=FakeWidget(),
            _progress_mgr=None,
            lbl_status=FakeWidget(),
            logger=FakeLogger(),
        )
        SearchReplaceMixin.on_cancel_search(cancel_app)
        self.assertTrue(cancel_app.search_cancel_flag)
        self.assertTrue(event.is_set())

        replace_app = SimpleNamespace(
            search_var=SimpleNamespace(get=lambda: "cat"),
            var_case=SimpleNamespace(get=lambda: False),
        )
        literal, literal_count = SearchReplaceMixin._apply_compiled_replacement(
            replace_app,
            "cat and cat",
            lambda value: [(0, 3), (8, 11)],
            "dog",
        )
        self.assertEqual(literal, "dog and dog")
        self.assertEqual(literal_count, 2)

        regex, regex_count = SearchReplaceMixin._apply_compiled_replacement(
            replace_app,
            "cat and CAT",
            lambda value: [],
            r"[\1]",
            is_regex=True,
            regex_pattern=re.compile(r"(cat)", re.IGNORECASE),
        )
        self.assertEqual(regex, "[cat] and [CAT]")
        self.assertEqual(regex_count, 2)

    def test_04_tk_vars_and_teardown_parity(self):
        expected_vars = {
            "search_var", "replace_var", "scope_var", "folder_path_var", "var_case",
            "var_regex", "var_ignore_ws", "var_inc_bundles", "var_inc_text",
            "var_continuous_view", "var_preview_compiled",
        }
        self.assertTrue(expected_vars.issubset(set(misora.MisoraApp._TK_VAR_ATTRS)))

        lifecycle_path = ROOT / "ui" / "kernels" / "lifecycle_prefs_kernel.py"
        lifecycle_source = lifecycle_path.read_text(encoding="utf-8")
        lifecycle_tree = ast.parse(lifecycle_source, filename=str(lifecycle_path))
        next(
            node for node in lifecycle_tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_teardown_app_resources"
        )
        attrs = {node.attr for node in ast.walk(lifecycle_tree) if isinstance(node, ast.Attribute)}
        string_constants = {
            node.value for node in ast.walk(lifecycle_tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        }
        self.assertTrue({"_search_poll_job", "_search_cancel_event", "search_cancel_flag"}.issubset(
            attrs | string_constants
        ))
        host_source = (ROOT / "misora.py").read_text(encoding="utf-8")
        wrapper = _method_node(ast.parse(host_source), "MisoraApp", "_teardown_app_resources")
        self.assertIn("lifecycle_prefs_kernel._teardown_app_resources(self)", ast.get_source_segment(host_source, wrapper) or "")

    def test_05_symbol_indexer_includes_search_replace_mixin(self):
        indexer_path = ROOT / "tools" / "generate_symbol_index.py"
        spec = importlib.util.spec_from_file_location("mod13_symbol_indexer", indexer_path)
        indexer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(indexer)

        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            (root / "ui" / "mixins").mkdir(parents=True)
            (root / "__init__.py").write_text("", encoding="utf-8")
            (root / "misora.py").write_text("", encoding="utf-8")
            target = root / "ui" / "mixins" / "search_replace.py"
            target.write_text("class SearchReplaceMixin:\n    pass\n", encoding="utf-8")
            indexed = indexer.indexed_paths(root)
            self.assertIn(target.resolve(), indexed)


if __name__ == "__main__":
    unittest.main()
