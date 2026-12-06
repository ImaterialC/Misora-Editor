"""Static/headless contract tests for PA-01 menu, ribbon, shortcuts, fallbacks and snap wiring."""
from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8-sig")


def _tree(rel: str) -> ast.Module:
    return ast.parse(_read(rel), filename=rel)


def _class_method(tree: ast.Module, class_name: str, method_name: str) -> ast.FunctionDef:
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    return next(node for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method_name)


def _call_label(call: ast.Call) -> str | None:
    for kw in call.keywords:
        if kw.arg == "label" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
            return kw.value.value
    return None


def _calls(method: ast.FunctionDef, attr_name: str) -> list[ast.Call]:
    return [
        node for node in ast.walk(method)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == attr_name
    ]


def _receiver_name(call: ast.Call) -> str | None:
    func = call.func
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Attribute):
        return func.value.attr
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        return func.value.id
    return None


class TestPA01StaticHeadlessContracts(unittest.TestCase):
    def test_six_item_menubar_and_menu_routing(self) -> None:
        tree = _tree("ui/mixins/chrome.py")
        method = _class_method(tree, "ChromeMixin", "_build_menu")
        top_labels = [
            _call_label(call)
            for call in _calls(method, "add_cascade")
            if _receiver_name(call) == "menubar"
        ]
        self.assertEqual(top_labels, ["File", "Edit", "View", "Tools", "Options", "Help"])

        source = _read("ui/mixins/chrome.py")
        self.assertIn('label="Find..."', source)
        self.assertIn('label="Find in Files..."', source)
        self.assertIn('label="Replace..."', source)
        self.assertIn('label="Preview Compiled NGUI Attributes"', source)
        self.assertIn('label="Show Left Panel"', source)
        self.assertIn('label="Kyouka Connection"', source)
        self.assertIn('label="Clear Dialogue (Keep Skeleton Only)..."', source)
        self.assertIn('command=self.on_clear_dialogue_skeleton', source)
        self.assertIn('label="Appearance / Customize"', source)
        self.assertIn('label="Paths & Folders"', source)
        self.assertIn('label="MTL & XUAT Settings"', source)
        self.assertIn('label="Debug"', source)
        self.assertIn('command=self.on_open_paths_dialog', source)
        self.assertIn('command=self.on_open_mtl_settings', source)
        self.assertIn('postcommand=self._sync_debug_menu_states', source)
        self.assertIn(
            'view_menu.add_command(label="Toggle MTL Panel", command=lambda: self._toggle_side_drawer("mtl"))',
            source,
        )
        self.assertIn(
            'tools_menu.add_command(label="Translator Assistant...", command=self.on_open_translator_assistant, accelerator="Ctrl+T")',
            source,
        )
        self.assertNotIn('menubar.add_cascade(label="Search"', source)
        self.assertNotIn('menubar.add_cascade(label="Datamine"', source)
        self.assertNotIn('menubar.add_cascade(label="Customize"', source)

    def test_four_row_ownership_and_interim_omissions(self) -> None:
        source = _read("ui/mixins/panels.py")
        row_markers = [
            "# Row 1: segmented mode",
            "# Row 2: Speaker Controls",
            "# Row 3 — Text | Box | History",
            "# Row 4 — Player insertion",
        ]
        positions = [source.index(marker) for marker in row_markers]
        self.assertEqual(positions, sorted(positions))

        self.assertIn('self.cb_cont = self._tag_role(', source)
        self.assertIn('self.cb_dialogue_mode = self.cb_cont', source)
        self.assertIn('variable=self.var_continuous_view, onvalue=True, offvalue=False', source)
        self.assertIn('command=self._on_toggle_preview_compiled', source)
        self.assertIn('self.nav_capsule = self._tag_role(', source)
        self.assertIn('self.btn_prev = self._tag_role(', source)
        self.assertIn('self.btn_next = self._tag_role(', source)
        self.assertIn('self.lbl_char_overflow = tk.Label(\n            header_right', source)
        self.assertIn('header_center.grid(row=0, column=1, sticky="n")', source)
        self.assertNotIn('header_center.place(', source)
        self.assertIn('sync_pa01_header_grid(self, event.width)', source)
        self.assertNotIn('width=34', source)

        self.assertIn('tk.Label(self.speaker_view_row, text="Actor:"', source)
        self.assertIn('self.btn_pin_speaker.pack(side="left"', source)
        self.assertIn('self.lbl_voice_cue.pack(side="left"', source)

        self.assertIn('tk.Frame(self.edit_toolbar_row', source)
        self.assertIn('self.text_actions_cluster.pack(side="left"', source)
        self.assertIn('self.box_actions_cluster.pack(side="left"', source)
        self.assertIn('self.history_actions_cluster.pack(side="left"', source)
        self.assertIn('self.btn_box_select_toggle = self._tag_role(', source)
        self.assertIn('command=lambda: self.on_box_paste(mode="insert")', source)
        self.assertIn('command=lambda: self.on_box_paste(mode="replace")', source)
        self.assertIn('self.ribbon_actions_row.pack_forget()', source)

        self.assertIn('self.btn_player = self._tag_role(', source)
        self.assertIn('self.ribbon_actions_row, text="Player"', source)
        self.assertNotIn('text="Dual"', source)
        self.assertNotIn('label="Dual"', source)
        self.assertIn('self.box_actions_cluster, text="Insert Box"', source)
        self.assertIn('self.box_actions_cluster, text="Replace Box"', source)

    def test_text_select_all_and_whole_story_shortcuts_are_disjoint(self) -> None:
        panels = _read("ui/mixins/panels.py")
        chrome = _read("ui/mixins/chrome.py")
        host = _read("misora.py")

        self.assertIn('command=lambda: select_active_editor_text(self)', panels)
        self.assertIn('Select All — Select text in the active editor (Ctrl+A)', panels)
        self.assertIn('label="Select Whole Story Dialogue"', chrome)
        self.assertIn('accelerator="Ctrl+Alt+A"', chrome)
        self.assertIn('self.bind("<Control-Alt-a>", lambda e: self.on_select_whole_story())', host)
        self.assertIn('elif key_lower == "a":\n                    self.on_select_whole_story()', host)
        self.assertNotIn('self.txt_all_script.bind("<Control-a>"', panels)
        self.assertNotIn('self.txt_all_script.bind("<Control-A>"', panels)

        helper_tree = _tree("ui/pa01_layout.py")
        imports = [
            alias.name
            for node in helper_tree.body
            if isinstance(node, ast.Import)
            for alias in node.names
        ]
        self.assertNotIn("misora", imports, "PA-01 helper must not import the legacy host")

    def test_select_box_fallback_and_snap_handlers_are_wired(self) -> None:
        panels = _read("ui/mixins/panels.py")
        helper = _read("ui/pa01_layout.py")

        self.assertIn('self.ruler_clean.create_window(', panels)
        self.assertIn('self.selection_fallback_strip =', panels)
        self.assertIn('self.cb_sel_box_fallback', panels)
        self.assertIn('self.cb_sel_box_gutter =', panels)
        self.assertIn('self.cb_sel_box_gutter = self._tag_role(', panels)
        self.assertIn('variable=self.var_dialogue_box_sel', panels)
        self.assertIn('command=self._on_dialogue_box_sel_toggle', panels)
        self.assertIn('self.cb_dialogue_select = self.cb_sel_box_gutter', panels)
        self.assertIn('self.cb_sel_box_toolbar = self.cb_sel_box_gutter', panels)
        self.assertIn('self.cb_sel_box = self.cb_sel_box_fallback', panels)
        self.assertNotIn('self.cb_sel_box_toolbar = self._tag_role(', panels)
        self.assertNotIn('self.cb_dialogue_select = self._tag_role(', panels)
        self.assertNotIn('variable=self.var_select_box_mode, command=self._on_toggle_select_box_mode', panels)
        self.assertIn('self.panel_box0_metadata =', panels)
        self.assertIn('show_line_numbers', helper)
        self.assertIn('show_column_ruler', helper)
        self.assertIn('is_box0_active', helper)
        self.assertIn('panel_box0_metadata', helper)
        self.assertIn('clean_editor_row', helper)
        self.assertIn('classic_image_widget = widget_class in {"Button", "Checkbutton"} and has_image', helper)
        self.assertIn('widget.tk.call("image", "width"', helper)
        self.assertIn('image_pixel_width + 8', helper)
        self.assertIn('pixel_width = max(26, image_pixel_width + 8) if compact else 0', helper)
        all_script = _read("ui/mixins/all_script_view.py")
        self.assertIn('self.var_select_box_mode.set(True)', all_script)
        self.assertIn('self.var_select_box_mode.set(False)', all_script)
        self.assertIn('self.show_toast(', all_script)
        self.assertIn('Box #0 (Metadata)', all_script)
        self.assertIn('({len(self._selected_boxes)} selected)', all_script)

        self.assertIn('PA01_NARROW_WIDTH = 1000', helper)
        self.assertIn('apply_pa01_adaptive_controls(self, event.width)', panels)
        self.assertIn('apply_pa01_responsive_panels(self, event.width)', panels)
        self.assertIn('self.left_rail', panels)
        self.assertIn('self.right_rail', panels)
        self.assertIn('self.btn_rail_search', panels)
        self.assertIn('self.btn_rail_files', panels)
        self.assertIn('self.btn_rail_mtl', panels)
        self.assertIn('self.btn_rail_ai', panels)
        self.assertIn('self.btn_rail_glossary', panels)
        self.assertIn('self.btn_rail_customize', panels)

    def test_preview_and_speaker_pin_existing_behavior_are_preserved(self) -> None:
        panels = _read("ui/mixins/panels.py")
        host = _read("misora.py")
        chrome = _read("ui/mixins/chrome.py")

        self.assertIn('command=self._on_toggle_preview_compiled', panels)
        self.assertIn('self._idx_view_preview = view_menu.index("end")', chrome)
        self.assertIn('def _sync_preview_toggle_availability', panels)
        self.assertIn('self._is_speaker_pinned', host)
        self.assertIn('command=self._on_toggle_pin_speaker', panels)
        self.assertIn('def _on_toggle_pin_speaker', host)

    def test_new_headless_tests_are_registered_in_ci(self) -> None:
        workflow = _read(".github/workflows/ci-headless.yml")
        self.assertIn("tests.test_pa01_layout_helpers", workflow)
        self.assertIn("tests.test_pa01_layout_contract", workflow)


if __name__ == "__main__":
    unittest.main()
