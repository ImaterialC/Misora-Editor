#!/usr/bin/env python3
"""Headless regression tests for MOD-11 ShellIntegrationMixin."""

from __future__ import annotations

import ast
import importlib.util
import subprocess
import sys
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
    AllScriptViewMixin,
    ChromeMixin,
    PanelsMixin,
    SideDrawerMixin,
    ShellIntegrationMixin,
    SpeakerAutocompleteMixin,
)
from ui.mixins import shell_integration

METHODS = (
    "_init_drag_and_drop",
    "_cleanup_drag_and_drop",
    "_check_batch_safety",
    "_on_dnd_settings_dialog",
    "_handle_dropped_paths",
    "_on_open_debug_log_file",
    "_on_results_right_click",
    "_on_opened_files_right_click",
    "_show_file_context_menu",
    "_open_containing_folder",
    "_launch_editor_on_file",
    "_choose_app_and_open",
    "_copy_to_clipboard",
    "on_set_external_editor",
    "on_clear_external_editor",
    "on_launch_datamine",
    "on_select_datamine_exe",
    "on_open_datamine_folder",
    "on_open_backups_folder",
    "on_open_project_folder",
    "on_open_bepinex_folder",
    "on_open_program_folder",
    "on_open_xuat_text_folder",
    "on_open_redirected_resources_folder",
    "on_open_selected_search_folder",
    "on_open_paths_dialog",
    "on_register_unity3d_association",
)

EXCLUDED = (
    "on_force_open_file",
    "_process_opened_folder",
    "_on_clear_debug_log_file",
    "on_about",
    "on_support_me",
    "_on_xuat_cleanup_settings_dialog",
    "safe_clipboard_get",
    "safe_clipboard_set",
    "_on_app_exit",
    "_teardown_app_resources",
    "open_file",
    "on_save",
)


def _class(tree: ast.Module, name: str) -> ast.ClassDef:
    return next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name)


def _method(cls: ast.ClassDef, name: str) -> ast.FunctionDef:
    return next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name)


def _legacy_calls(node: ast.AST) -> set[tuple[str, str]]:
    return {
        (n.func.id, n.args[0].value)
        for n in ast.walk(node)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id.startswith("resolve_legacy_")
        and n.args
        and isinstance(n.args[0], ast.Constant)
        and isinstance(n.args[0].value, str)
    }


class TestMod11ShellIntegrationExtract(unittest.TestCase):
    def test_01_standalone_imports_do_not_import_misora(self) -> None:
        code = (
            "import sys\n"
            "import tkinter as tk\n"
            "import ui.mixins\n"
            "import ui.mixins.shell_integration\n"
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

    def test_02_misora_mro_and_shell_integration_hygiene(self) -> None:
        self.assertIn(ShellIntegrationMixin, misora.MisoraApp.__bases__)
        self.assertIs(misora.MisoraApp.__bases__[-1], tk.Tk)
        self.assertLess(
            misora.MisoraApp.__mro__.index(ShellIntegrationMixin),
            misora.MisoraApp.__mro__.index(tk.Tk),
        )
        self.assertTrue(issubclass(misora.MisoraApp, tk.Tk))

        for module_name in (
            "tk", "ttk", "messagebox", "filedialog", "os", "sys", "subprocess"
        ):
            with self.subTest(shared_module=module_name):
                self.assertIs(
                    getattr(shell_integration, module_name),
                    getattr(misora, module_name),
                )

        for name in METHODS:
            with self.subTest(method=name):
                self.assertIn(name, ShellIntegrationMixin.__dict__)
                self.assertNotIn(name, misora.MisoraApp.__dict__)
                self.assertIs(
                    getattr(misora.MisoraApp, name),
                    getattr(ShellIntegrationMixin, name),
                )
                self.assertEqual(
                    getattr(ShellIntegrationMixin, name).__module__,
                    "ui.mixins.shell_integration",
                )

        callable_names = {
            name
            for name, value in ShellIntegrationMixin.__dict__.items()
            if not name.startswith("__") and callable(value)
        }
        self.assertEqual(len(callable_names), 27)
        self.assertEqual(callable_names, set(METHODS))

        for name in EXCLUDED:
            with self.subTest(excluded=name):
                self.assertIn(name, misora.MisoraApp.__dict__)
                self.assertNotIn(name, ShellIntegrationMixin.__dict__)

        mixins = (
            ChromeMixin,
            PanelsMixin,
            SideDrawerMixin,
            SpeakerAutocompleteMixin,
            AllScriptViewMixin,
            ShellIntegrationMixin,
        )
        callable_sets = [
            {
                name
                for name, value in cls.__dict__.items()
                if not name.startswith("__") and callable(value)
            }
            for cls in mixins
        ]
        for index, left in enumerate(callable_sets):
            for right in callable_sets[index + 1:]:
                self.assertTrue(left.isdisjoint(right), msg=f"Mixin collision: {left & right}")

        for name in ("__init__", "__new__", "__init_subclass__", "destroy"):
            self.assertNotIn(name, ShellIntegrationMixin.__dict__)
        tk_names = set().union(*(set(dir(cls)) for cls in (tk.Tk, tk.Misc, tk.Wm)))
        self.assertFalse(
            {name for name in ShellIntegrationMixin.__dict__ if not name.startswith("__")}
            & tk_names
        )

        path = REPO_ROOT / "ui" / "mixins" / "shell_integration.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        mixin_node = _class(tree, "ShellIntegrationMixin")
        self.assertFalse(any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "super"
            for node in ast.walk(mixin_node)
        ))
        self.assertFalse(any(
            isinstance(node, ast.Import)
            and any(alias.name.split(".")[0] == "misora" for alias in node.names)
            or isinstance(node, ast.ImportFrom)
            and (node.module or "").split(".")[0] == "misora"
            for node in ast.walk(tree)
        ))
        for statement in tree.body:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            self.assertFalse(any(
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id.startswith("resolve_legacy_")
                for node in ast.walk(statement)
            ))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defaults = list(node.args.defaults) + [
                    value for value in node.args.kw_defaults if value is not None
                ]
                self.assertFalse(any(
                    isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Name)
                    and call.func.id.startswith("resolve_legacy_")
                    for default in defaults
                    for call in ast.walk(default)
                ))
        self.assertFalse(any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in {"after_idle", "after_cancel"}
            for node in ast.walk(tree)
        ))

    def test_03_legacy_seam_and_behavioral_interception(self) -> None:
        path = REPO_ROOT / "ui" / "mixins" / "shell_integration.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        mixin_node = _class(tree, "ShellIntegrationMixin")
        requirements = {
            "_on_dnd_settings_dialog": {
                ("resolve_legacy_callable", "best_contrast_fg"),
                ("resolve_legacy_callable", "safe_grab_release"),
            },
            "_handle_dropped_paths": {
                ("resolve_legacy_symbol", "MISORA_WORKSPACE_EXT"),
            },
            "_on_open_debug_log_file": {
                ("resolve_legacy_symbol", "DEBUG_LOG_PATH"),
            },
            "_show_file_context_menu": {
                ("resolve_legacy_callable", "best_contrast_fg"),
            },
            "on_launch_datamine": {
                ("resolve_legacy_callable", "best_contrast_fg"),
                ("resolve_legacy_callable", "safe_grab_release"),
            },
            "on_open_program_folder": {
                ("resolve_legacy_symbol", "SCRIPT_DIR"),
            },
            "on_open_paths_dialog": {
                ("resolve_legacy_symbol", "SCRIPT_DIR"),
                ("resolve_legacy_symbol", "CONFIG_PATH"),
                ("resolve_legacy_symbol", "DEBUG_LOG_PATH"),
                ("resolve_legacy_callable", "best_contrast_fg"),
                ("resolve_legacy_callable", "safe_grab_release"),
            },
            "on_register_unity3d_association": {
                ("resolve_legacy_symbol", "SCRIPT_DIR"),
            },
        }
        for name, expected in requirements.items():
            with self.subTest(consumer=name):
                actual = _legacy_calls(_method(mixin_node, name))
                self.assertTrue(expected.issubset(actual), msg=f"{name}: {expected - actual}")

        self.assertEqual(shell_integration._DEFAULT_SCRIPT_DIR, misora.SCRIPT_DIR)
        self.assertEqual(shell_integration._DEFAULT_CONFIG_PATH, misora.CONFIG_PATH)
        self.assertEqual(shell_integration._DEFAULT_DEBUG_LOG_PATH, misora.DEBUG_LOG_PATH)

        missing_log = Path(REPO_ROOT) / "__mod11_missing_debug_log__.log"
        fake_app = SimpleNamespace(logger=SimpleNamespace(error=mock.Mock()))
        with (
            mock.patch.object(misora, "DEBUG_LOG_PATH", missing_log),
            mock.patch.object(shell_integration.messagebox, "showinfo") as showinfo,
            mock.patch.object(shell_integration.subprocess, "Popen") as popen,
        ):
            ShellIntegrationMixin._on_open_debug_log_file(fake_app)
        showinfo.assert_called_once_with(
            "Debug Log", "Debug log file does not exist yet."
        )
        popen.assert_not_called()

        clipboard = ["old value"]
        status = mock.Mock()
        clipboard_app = SimpleNamespace(
            clipboard_clear=lambda: clipboard.clear(),
            clipboard_append=clipboard.append,
            lbl_status=SimpleNamespace(config=status),
        )
        ShellIntegrationMixin._copy_to_clipboard(clipboard_app, "hello")
        self.assertEqual(clipboard, ["hello"])
        status.assert_called_once_with(text="Copied to clipboard: hello")

        saved = mock.Mock()
        clear_status = mock.Mock()
        editor_app = SimpleNamespace(
            external_editor_path=Path("custom-editor.exe"),
            _save_user_prefs=saved,
            lbl_status=SimpleNamespace(config=clear_status),
        )
        ShellIntegrationMixin.on_clear_external_editor(editor_app)
        self.assertIsNone(editor_app.external_editor_path)
        saved.assert_called_once_with(silent=True)
        clear_status.assert_called_once_with(
            text="External editor selection cleared."
        )

    def test_04_tk_vars_and_teardown_parity(self) -> None:
        path = REPO_ROOT / "ui" / "mixins" / "shell_integration.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        var_calls = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "tk"
            and node.func.attr.endswith("Var")
        ]
        self.assertEqual(len(var_calls), 5)
        for call in var_calls:
            master = next(
                (keyword.value for keyword in call.keywords if keyword.arg == "master"),
                None,
            )
            self.assertIsInstance(master, ast.Name)
            self.assertEqual(master.id, "dlg")

        required_vars = {"scope_var", "folder_path_var"}
        self.assertTrue(required_vars.issubset(set(misora.MisoraApp._TK_VAR_ATTRS)))

        lifecycle_path = REPO_ROOT / "ui" / "kernels" / "lifecycle_prefs_kernel.py"
        lifecycle_tree = ast.parse(lifecycle_path.read_text(encoding="utf-8"), filename=str(lifecycle_path))
        methods = {
            node.name: node for node in lifecycle_tree.body
            if isinstance(node, ast.FunctionDef)
        }
        teardown_source = ast.get_source_segment(
            lifecycle_path.read_text(encoding="utf-8"), methods["_teardown_app_resources"]
        ) or ""
        self.assertIn("_release_tk_resources(self)", teardown_source)
        self.assertTrue(any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "_cleanup_drag_and_drop"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "self"
            for node in ast.walk(methods["_release_tk_resources"])
        ), msg="_release_tk_resources no longer calls _cleanup_drag_and_drop")
        for method_name in ("_teardown_app_resources", "_on_app_exit"):
            method_node = methods[method_name]
            if method_name == "_on_app_exit":
                self.assertTrue(any(
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "_cleanup_drag_and_drop"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "self"
                    for node in ast.walk(method_node)
                ), msg=f"{method_name} no longer calls _cleanup_drag_and_drop")
            host_path = REPO_ROOT / "misora.py"
            host_source = host_path.read_text(encoding="utf-8")
            host_tree = ast.parse(host_source, filename=str(host_path))
            wrapper = _method(_class(host_tree, "MisoraApp"), method_name)
            self.assertIn(
                f"lifecycle_prefs_kernel.{method_name}(self)",
                ast.get_source_segment(host_source, wrapper) or "",
            )

    def test_05_symbol_indexer_includes_shell_integration_mixin(self) -> None:
        indexer_path = REPO_ROOT / "tools" / "generate_symbol_index.py"
        spec = importlib.util.spec_from_file_location("misora_symbol_indexer", indexer_path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        indexed = {path.resolve() for path in module.indexed_paths(REPO_ROOT)}
        self.assertIn(
            (REPO_ROOT / "ui" / "mixins" / "shell_integration.py").resolve(),
            indexed,
        )


if __name__ == "__main__":
    unittest.main()
