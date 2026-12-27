#!/usr/bin/env python3
"""Headless regression tests for MOD-10 AllScriptViewMixin."""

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
from ui.mixins import AllScriptViewMixin, BottomDockMixin, ChromeMixin, PanelsMixin, SideDrawerMixin, SpeakerAutocompleteMixin
from ui.mixins import all_script_view

METHODS = (
    "_sync_continuous_gutter_scroll", "_on_continuous_vscroll", "_on_toggle_continuous_view",
    "_toggle_continuous_shortcut", "_on_cont_mousewheel", "_resize_cont_canvas", "_on_toggle_select_box_mode",
    "_update_select_all_boxes_ui", "_on_select_all_boxes", "_on_deselect_all_boxes",
    "_update_dialogue_select_box_ui", "_on_dialogue_box_sel_toggle", "_get_as_viewport_size",
    "_compute_as_card_metrics", "_ensure_as_pool_capacity", "_recompute_as_pool_for_height",
    "_on_as_viewport_resized", "_recompute_as_box0_height", "_rebuild_as_slots", "_ensure_as_box0_card",
    "_bind_as_box0_card", "_apply_as_card_visual_state", "_patch_as_card_header", "_populate_as_card_body",
    "_bind_as_pool_card", "_patch_as_visible_card_body", "_patch_as_visible_card_header",
    "_refresh_as_visible_selection_slots", "_sync_as_active_highlight", "_set_as_active_card",
    "_update_as_scrollbar_thumb", "_layout_as_visible_cards", "_on_as_scrollbar", "_on_as_mousewheel",
    "_on_as_card_shift_mousewheel", "_on_as_card_key_scroll", "_on_as_card_sel_click",
    "_on_as_card_lock_click", "_on_as_box0_sel_click", "_on_as_box0_click", "_on_as_box0_double_click",
    "_on_as_card_click", "_on_as_card_double_click", "_render_continuous_view", "_focus_continuous_box",
    "_find_continuous_box_at_index", "_nearest_continuous_box_to_index", "_on_continuous_cursor_moved",
    "_on_continuous_key_guard", "_on_continuous_copy", "_on_continuous_paste_guard",
    "_on_continuous_cut_guard", "_on_continuous_key_release", "_sync_continuous_box_from_widget",
    "_highlight_continuous_matches",
)


def _class(tree: ast.Module, name: str) -> ast.ClassDef:
    return next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name)


def _method(cls: ast.ClassDef, name: str) -> ast.FunctionDef:
    return next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name)


class TestMod10AllScriptViewExtract(unittest.TestCase):
    def test_01_standalone_imports_do_not_import_misora(self) -> None:
        code = (
            "import sys\n"
            "import tkinter as tk\n"
            "import ui.mixins\n"
            "import ui.mixins.all_script_view\n"
            "assert 'misora' not in sys.modules\n"
            "assert tk._default_root is None\n"
        )
        result = subprocess.run(
            [sys.executable, "-B", "-c", code], cwd=str(REPO_ROOT),
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, msg=f"{result.stdout}\n{result.stderr}")

    def test_02_misora_reexports_mro_and_all_script_hygiene(self) -> None:
        self.assertIn(AllScriptViewMixin, misora.MisoraApp.__bases__)
        self.assertIs(misora.MisoraApp.__bases__[-1], tk.Tk)
        self.assertLess(misora.MisoraApp.__mro__.index(AllScriptViewMixin), misora.MisoraApp.__mro__.index(tk.Tk))
        self.assertTrue(issubclass(misora.MisoraApp, tk.Tk))
        self.assertIs(misora._AllScriptPoolCard, all_script_view._AllScriptPoolCard)
        self.assertIs(misora._AllScriptBox0Card, all_script_view._AllScriptBox0Card)
        self.assertIs(all_script_view.tk, misora.tk)

        for name in METHODS:
            with self.subTest(method=name):
                self.assertIn(name, AllScriptViewMixin.__dict__)
                self.assertNotIn(name, misora.MisoraApp.__dict__)
                self.assertIs(getattr(misora.MisoraApp, name), getattr(AllScriptViewMixin, name))
                self.assertEqual(getattr(AllScriptViewMixin, name).__module__, "ui.mixins.all_script_view")

        callable_names = {n for n, v in AllScriptViewMixin.__dict__.items() if not n.startswith("__") and callable(v)}
        self.assertEqual(len(callable_names), 55)
        self.assertEqual(callable_names, set(METHODS))

        for name in (
            "_highlight_dialogue_matches", "_redraw_pixel_rulers", "_update_gutter_clean",
            "_flush_continuous_card_edits", "_on_card_text_edited", "_clear_card_registry",
            "_on_card_paste_caret", "_commit_widget_edit", "_flush_active_widget", "_update_views", "_apply_delta",
        ):
            self.assertIn(name, misora.MisoraApp.__dict__)
            self.assertNotIn(name, AllScriptViewMixin.__dict__)

        self.assertIn(BottomDockMixin, misora.MisoraApp.__bases__)
        for name in ("_build_bottom_dock", "_update_bottom_tab_styles", "_switch_bottom_tab",
                     "_update_quick_edit_tab_visibility", "_restore_raw_text_dialogue_box"):
            self.assertIn(name, BottomDockMixin.__dict__)
            self.assertNotIn(name, misora.MisoraApp.__dict__)
            self.assertEqual(getattr(misora.MisoraApp, name).__module__, "ui.mixins.bottom_dock")

        mixins = (ChromeMixin, PanelsMixin, BottomDockMixin, SideDrawerMixin, SpeakerAutocompleteMixin, AllScriptViewMixin)
        callable_sets = [
            {n for n, v in cls.__dict__.items() if not n.startswith("__") and callable(v)}
            for cls in mixins
        ]
        for i, left in enumerate(callable_sets):
            for right in callable_sets[i + 1:]:
                self.assertTrue(left.isdisjoint(right), msg=f"Mixin collision: {left & right}")

        for name in ("__init__", "__new__", "__init_subclass__", "destroy"):
            self.assertNotIn(name, AllScriptViewMixin.__dict__)
        tk_names = set().union(*(set(dir(cls)) for cls in (tk.Tk, tk.Misc, tk.Wm)))
        self.assertFalse({n for n in AllScriptViewMixin.__dict__ if not n.startswith("__")} & tk_names)

        path = REPO_ROOT / "ui" / "mixins" / "all_script_view.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        mixin_node = _class(tree, "AllScriptViewMixin")
        self.assertFalse(any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "super"
            for n in ast.walk(mixin_node)
        ))
        self.assertFalse(any(
            isinstance(n, ast.Import) and any(a.name.split(".")[0] == "misora" for a in n.names)
            or isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "misora"
            for n in ast.walk(tree)
        ))
        for statement in tree.body:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            self.assertFalse(any(
                isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id.startswith("resolve_legacy_")
                for n in ast.walk(statement)
            ))
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defaults = list(n.args.defaults) + [v for v in n.args.kw_defaults if v is not None]
                self.assertFalse(any(
                    isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id.startswith("resolve_legacy_")
                    for d in defaults for c in ast.walk(d)
                ))
        self.assertFalse(any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and n.func.attr in {"after", "after_idle", "after_cancel"}
            for n in ast.walk(tree)
        ))
        self.assertFalse(any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Name) and n.func.value.id == "tk" and n.func.attr.endswith("Var")
            for n in ast.walk(tree)
        ))

    def test_03_legacy_seam_and_behavioral_interception(self) -> None:
        path = REPO_ROOT / "ui" / "mixins" / "all_script_view.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        mixin_node = _class(tree, "AllScriptViewMixin")
        requirements = {
            "_ensure_as_pool_capacity": {("resolve_legacy_symbol", "_AllScriptPoolCard")},
            "_ensure_as_box0_card": {("resolve_legacy_symbol", "_AllScriptBox0Card")},
            "_bind_as_box0_card": {("resolve_legacy_callable", "best_contrast_fg")},
            "_apply_as_card_visual_state": {("resolve_legacy_callable", "best_contrast_fg")},
            "_populate_as_card_body": {("resolve_legacy_callable", "best_contrast_fg"), ("resolve_legacy_symbol", "NGUI_TAG_RE")},
            "_bind_as_pool_card": {("resolve_legacy_callable", "_get_box_uid")},
            "_layout_as_visible_cards": {("resolve_legacy_callable", "_get_box_uid")},
            "_render_continuous_view": {("resolve_legacy_callable", "best_contrast_fg")},
        }
        for name, expected in requirements.items():
            fn = _method(mixin_node, name)
            calls = {
                (n.func.id, n.args[0].value)
                for n in ast.walk(fn)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                and n.func.id.startswith("resolve_legacy_") and n.args
                and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)
            }
            self.assertTrue(expected.issubset(calls), msg=f"{name}: {expected - calls}")

        cases = (
            None, SimpleNamespace(uid=41), SimpleNamespace(uid=0),
            SimpleNamespace(uid=0, segs=[SimpleNamespace(record=SimpleNamespace(uid=73))]),
            SimpleNamespace(),
        )
        for box in cases:
            self.assertEqual(all_script_view._fallback_get_box_uid(box), misora._get_box_uid(box))

        box = SimpleNamespace(uid=0)
        card = SimpleNamespace(
            bound_box_idx=None, bound_box_uid=None,
            txt_body=SimpleNamespace(yview_moveto=lambda _v: None, xview_moveto=lambda _v: None),
        )
        app = SimpleNamespace(
            current_doc=SimpleNamespace(boxes=[box]),
            _patch_as_card_header=lambda _card, _idx: None,
            _populate_as_card_body=lambda _card, _idx: None,
        )
        with mock.patch.object(misora, "_get_box_uid", return_value=991) as patched:
            AllScriptViewMixin._bind_as_pool_card(app, card, 0)
        patched.assert_called_once_with(box)
        self.assertEqual(card.bound_box_uid, 991)

        refreshes = []
        app = SimpleNamespace(
            current_doc=SimpleNamespace(boxes=[object(), object(), object()]),
            _selected_boxes=set(), var_continuous_view=SimpleNamespace(get=lambda: False),
            _update_dialogue_select_box_ui=lambda: refreshes.append("dialogue"),
            _update_select_all_boxes_ui=lambda: refreshes.append("toolbar"),
            show_toast=lambda *_a, **_k: None,
        )
        AllScriptViewMixin._on_select_all_boxes(app)
        self.assertEqual(app._selected_boxes, {0, 1, 2})
        self.assertEqual(refreshes, ["dialogue", "toolbar"])
        AllScriptViewMixin._on_deselect_all_boxes(app)
        self.assertEqual(app._selected_boxes, set())
        self.assertEqual(refreshes, ["dialogue", "toolbar", "dialogue", "toolbar"])

    def test_04_tk_vars_and_teardown_parity(self) -> None:
        required = {"var_continuous_view", "var_preview_compiled", "var_select_box_mode", "var_dialogue_box_sel"}
        self.assertTrue(required.issubset(set(misora.MisoraApp._TK_VAR_ATTRS)))
        path = REPO_ROOT / "ui" / "kernels" / "lifecycle_prefs_kernel.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_teardown_app_resources"
        )
        attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        strings = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        self.assertIn("_cont_resize_job", attrs | strings)
        host_path = REPO_ROOT / "misora.py"
        host_source = host_path.read_text(encoding="utf-8")
        host_tree = ast.parse(host_source, filename=str(host_path))
        wrapper = _method(_class(host_tree, "MisoraApp"), "_teardown_app_resources")
        self.assertIn("lifecycle_prefs_kernel._teardown_app_resources(self)", ast.get_source_segment(host_source, wrapper) or "")

    def test_05_symbol_indexer_includes_all_script_view_mixin(self) -> None:
        indexer_path = REPO_ROOT / "tools" / "generate_symbol_index.py"
        spec = importlib.util.spec_from_file_location("misora_symbol_indexer", indexer_path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        paths = {p.resolve() for p in module.indexed_paths(REPO_ROOT)}
        self.assertIn((REPO_ROOT / "ui" / "mixins" / "all_script_view.py").resolve(), paths)


if __name__ == "__main__":
    unittest.main()
