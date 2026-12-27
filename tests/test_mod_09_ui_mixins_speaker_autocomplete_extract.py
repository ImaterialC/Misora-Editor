#!/usr/bin/env python3
"""Headless regression tests for the MOD-09 SpeakerAutocompleteMixin extraction."""

from __future__ import annotations

import ast
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import tkinter as tk
import misora
from ui.mixins import ChromeMixin, PanelsMixin, SideDrawerMixin, SpeakerAutocompleteMixin
from ui.mixins import speaker_autocomplete


SPEAKER_AUTOCOMPLETE_METHODS = (
    "_on_speaker_dropdown_clicked",
    "_jump_to_speaker",
    "_is_widget_in_speaker_popup",
    "_is_speaker_popup_open",
    "_get_speaker_autocomplete_candidates",
    "_open_speaker_autocomplete",
    "_refresh_speaker_autocomplete",
    "_close_speaker_autocomplete",
    "_on_speaker_focus_in",
    "_on_speaker_entry_clicked",
    "_on_speaker_key_release",
    "_on_speaker_nav_down",
    "_on_speaker_nav_up",
    "_on_speaker_enter",
    "_on_speaker_escape",
    "_on_speaker_listbox_click",
    "_accept_speaker_autocomplete_selection",
    "_restore_speaker_entry_focus",
    "_on_speaker_focus_out",
    "_on_speaker_focus_out_deferred",
    "_on_speaker_virtual_edit",
)


def _get_method(tree: ast.Module, class_name: str, method_name: str) -> ast.FunctionDef:
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    return next(
        node for node in cls.body
        if isinstance(node, ast.FunctionDef) and node.name == method_name
    )


class TestMod09UIMixinsSpeakerAutocompleteExtract(unittest.TestCase):
    def test_01_standalone_imports_do_not_import_misora(self) -> None:
        code = (
            "import sys\n"
            "import tkinter as tk\n"
            "import ui.mixins\n"
            "import ui.mixins.speaker_autocomplete\n"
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

    def test_02_misora_mro_and_speaker_autocomplete_hygiene(self) -> None:
        self.assertIn(SpeakerAutocompleteMixin, misora.MisoraApp.__bases__)
        self.assertIs(misora.MisoraApp.__bases__[-1], tk.Tk)
        self.assertLess(
            misora.MisoraApp.__mro__.index(SpeakerAutocompleteMixin),
            misora.MisoraApp.__mro__.index(tk.Tk),
        )
        self.assertTrue(issubclass(misora.MisoraApp, tk.Tk))
        self.assertIs(speaker_autocomplete.tk, misora.tk)

        for name in SPEAKER_AUTOCOMPLETE_METHODS:
            with self.subTest(method=name):
                self.assertIn(name, SpeakerAutocompleteMixin.__dict__)
                self.assertNotIn(name, misora.MisoraApp.__dict__)
                self.assertIs(getattr(misora.MisoraApp, name), getattr(SpeakerAutocompleteMixin, name))
                self.assertEqual(
                    getattr(SpeakerAutocompleteMixin, name).__module__,
                    "ui.mixins.speaker_autocomplete",
                )

        callable_names = {
            name for name, value in SpeakerAutocompleteMixin.__dict__.items()
            if not name.startswith("__") and callable(value)
        }
        self.assertEqual(len(callable_names), 21)
        self.assertEqual(callable_names, set(SPEAKER_AUTOCOMPLETE_METHODS))

        for name in (
            "_get_monitor_work_area",
            "_assign_speaker_to_current_box",
            "_append_speaker_attribute",
            "_prompt_append_speaker_attribute",
            "_commit_speaker_edit",
            "_on_speaker_edited",
            "_flush_active_widget",
            "_on_toggle_pin_speaker",
            "withdraw",
            "deiconify",
        ):
            self.assertIn(name, misora.MisoraApp.__dict__)
            self.assertNotIn(name, SpeakerAutocompleteMixin.__dict__)

        def callable_names_for(cls: type) -> set[str]:
            return {
                name for name, value in cls.__dict__.items()
                if not name.startswith("__") and callable(value)
            }

        chrome_names = callable_names_for(ChromeMixin)
        panels_names = callable_names_for(PanelsMixin)
        drawer_names = callable_names_for(SideDrawerMixin)
        speaker_names = callable_names_for(SpeakerAutocompleteMixin)
        self.assertTrue(chrome_names.isdisjoint(panels_names))
        self.assertTrue(chrome_names.isdisjoint(drawer_names))
        self.assertTrue(chrome_names.isdisjoint(speaker_names))
        self.assertTrue(panels_names.isdisjoint(drawer_names))
        self.assertTrue(panels_names.isdisjoint(speaker_names))
        self.assertTrue(drawer_names.isdisjoint(speaker_names))

        for name in ("__init__", "__new__", "__init_subclass__", "destroy"):
            self.assertNotIn(name, SpeakerAutocompleteMixin.__dict__)
        tk_names = set(dir(tk.Tk)) | set(dir(tk.Misc)) | set(dir(tk.Wm))
        self.assertTrue(speaker_names.isdisjoint(tk_names))

        module_path = REPO_ROOT / "ui" / "mixins" / "speaker_autocomplete.py"
        tree = ast.parse(module_path.read_text(encoding="utf-8"), filename=str(module_path))
        self.assertFalse(
            any(
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "super"
                for node in ast.walk(tree)
            ),
            "SpeakerAutocompleteMixin must not call super()",
        )
        self.assertFalse(
            any(
                isinstance(node, ast.Import)
                and any(alias.name == "misora" for alias in node.names)
                for node in tree.body
            )
            or any(isinstance(node, ast.ImportFrom) and node.module == "misora" for node in tree.body),
            "speaker_autocomplete.py must not import misora at module level",
        )
        module_level_calls = []
        for statement in tree.body:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            module_level_calls.extend(
                node for node in ast.walk(statement)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id.startswith("resolve_legacy_")
            )
        self.assertEqual(module_level_calls, [], "legacy resolvers must only run inside method bodies")

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defaults = list(node.args.defaults) + [default for default in node.args.kw_defaults if default is not None]
                self.assertFalse(
                    any(
                        isinstance(call, ast.Call)
                        and isinstance(call.func, ast.Name)
                        and call.func.id.startswith("resolve_legacy_")
                        for default in defaults for call in ast.walk(default)
                    ),
                    f"resolver call misplaced in parameters for {node.name}",
                )

    def test_03_legacy_seam_and_behavioral_parity(self) -> None:
        module_path = REPO_ROOT / "ui" / "mixins" / "speaker_autocomplete.py"
        tree = ast.parse(module_path.read_text(encoding="utf-8"), filename=str(module_path))
        for method_name in ("_on_speaker_dropdown_clicked", "_open_speaker_autocomplete"):
            method = _get_method(tree, "SpeakerAutocompleteMixin", method_name)
            resolver_calls = [
                node for node in ast.walk(method)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "resolve_legacy_callable"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and node.args[0].value == "best_contrast_fg"
            ]
            self.assertEqual(len(resolver_calls), 1, method_name)

        class FakeDoc:
            def actors(self) -> list[str]:
                return ["Malice", "Alice", "Alicia", "Alice"]

        candidates_app = SimpleNamespace(current_doc=FakeDoc())
        candidates = SpeakerAutocompleteMixin._get_speaker_autocomplete_candidates(candidates_app, "ali")
        self.assertEqual(
            candidates,
            [("Alice", "Alice"), ("Alicia", "Alicia"), ("Malice", "Malice")],
        )

        calls = []
        virtual_edit_app = SimpleNamespace(
            _commit_speaker_edit=lambda *, source: calls.append(("commit", source)),
            _is_speaker_popup_open=lambda: True,
            _refresh_speaker_autocomplete=lambda: calls.append(("refresh",)),
        )
        SpeakerAutocompleteMixin._on_speaker_virtual_edit(virtual_edit_app)
        self.assertEqual(calls, [("commit", "virtual"), ("refresh",)])

        class FakePopup:
            def __init__(self) -> None:
                self.exists = True
                self.was_withdrawn = False
                self.was_destroyed = False

            def winfo_exists(self) -> bool:
                return self.exists

            def withdraw(self) -> None:
                self.was_withdrawn = True

            def destroy(self) -> None:
                self.was_destroyed = True
                self.exists = False

        cancelled = []
        popup = FakePopup()
        close_app = SimpleNamespace(
            _speaker_focus_out_after_id="speaker-focus-job",
            after_cancel=lambda job_id: cancelled.append(job_id),
            _speaker_popup=popup,
            _speaker_listbox=object(),
            _speaker_popup_items=[("Alice", "Alice")],
            _speaker_popup_navigated=True,
        )
        SpeakerAutocompleteMixin._close_speaker_autocomplete(close_app)
        self.assertEqual(cancelled, ["speaker-focus-job"])
        self.assertIsNone(close_app._speaker_focus_out_after_id)
        self.assertIsNone(close_app._speaker_popup)
        self.assertIsNone(close_app._speaker_listbox)
        self.assertEqual(close_app._speaker_popup_items, [])
        self.assertFalse(close_app._speaker_popup_navigated)
        self.assertTrue(popup.was_withdrawn)
        self.assertTrue(popup.was_destroyed)

    def test_04_tk_vars_and_teardown_parity(self) -> None:
        module_path = REPO_ROOT / "ui" / "mixins" / "speaker_autocomplete.py"
        module_tree = ast.parse(module_path.read_text(encoding="utf-8"), filename=str(module_path))
        speaker_class = next(
            node for node in module_tree.body
            if isinstance(node, ast.ClassDef) and node.name == "SpeakerAutocompleteMixin"
        )
        tk_var_calls = [
            node for node in ast.walk(speaker_class)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "tk"
            and node.func.attr.endswith("Var")
        ]
        self.assertEqual(tk_var_calls, [])
        self.assertIn("speaker_var", misora.MisoraApp._TK_VAR_ATTRS)
        self.assertIn("var_continuous_view", misora.MisoraApp._TK_VAR_ATTRS)

        lifecycle_path = REPO_ROOT / "ui" / "kernels" / "lifecycle_prefs_kernel.py"
        lifecycle_tree = ast.parse(lifecycle_path.read_text(encoding="utf-8"), filename=str(lifecycle_path))
        next(
            node for node in lifecycle_tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_teardown_app_resources"
        )
        attrs = {
            node.attr for node in ast.walk(lifecycle_tree)
            if isinstance(node, ast.Attribute)
        }
        str_consts = {
            node.value for node in ast.walk(lifecycle_tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
        }
        self.assertIn("_speaker_focus_out_after_id", attrs | str_consts)
        self.assertTrue(
            any(
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "self"
                and node.func.attr == "_close_speaker_autocomplete"
                for node in ast.walk(lifecycle_tree)
            )
        )
        misora_path = REPO_ROOT / "misora.py"
        misora_source = misora_path.read_text(encoding="utf-8")
        misora_tree = ast.parse(misora_source, filename=str(misora_path))
        wrapper = _get_method(misora_tree, "MisoraApp", "_teardown_app_resources")
        self.assertIn("lifecycle_prefs_kernel._teardown_app_resources(self)", ast.get_source_segment(misora_source, wrapper) or "")

    def test_05_symbol_indexer_includes_speaker_autocomplete_mixin(self) -> None:
        indexer_path = REPO_ROOT / "tools" / "generate_symbol_index.py"
        spec = importlib.util.spec_from_file_location("_mod09_symbol_indexer", indexer_path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        indexer = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = indexer
        spec.loader.exec_module(indexer)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "__init__.py").write_text("", encoding="utf-8")
            (root / "misora.py").write_text("", encoding="utf-8")
            speaker_file = root / "ui" / "mixins" / "speaker_autocomplete.py"
            speaker_file.parent.mkdir(parents=True)
            speaker_file.write_text("class SpeakerAutocompleteMixin:\n    pass\n", encoding="utf-8")
            indexed = indexer.indexed_paths(root)
            self.assertIn(speaker_file.resolve(), indexed)


if __name__ == "__main__":
    unittest.main()
