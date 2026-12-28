"""PA-02b static/headless integration contracts for Dual View and centralized Options."""
from __future__ import annotations

import ast
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from core.raw_text_snapshot import (
    capture_raw_text_snapshot,
    format_snapshot_clean_text,
)
from core.story_ast import Record, StoryDocument
from ui.dialogs.options_modal import APPEARANCE_COLORS, CATEGORIES, OptionsSettingsModal
from ui.dual_view import DualViewController, format_dual_actor_label
from ui.widgets import ToolTip


ROOT = Path(__file__).resolve().parent.parent


def _source(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def _class(tree: ast.Module, name: str) -> ast.ClassDef:
    return next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name)


def _method(tree: ast.Module, class_name: str, method_name: str) -> ast.FunctionDef:
    cls = _class(tree, class_name)
    return next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == method_name)


def _has_module_scope_misora_import(source: str, path: str) -> bool:
    tree = ast.parse(source, filename=path)
    return any(
        isinstance(node, ast.Import) and any(alias.name == "misora" for alias in node.names)
        or isinstance(node, ast.ImportFrom) and node.module == "misora"
        for node in tree.body
    )


class TestPA02BHeadlessContract(unittest.TestCase):
    def test_aud07_custom_theme_foregrounds_meet_wcag_and_presets_keep_identity(self) -> None:
        from ui.theme_utils import _ensure_wcag_fg, wcag_contrast_ratio
        from ui.theme_utils import best_contrast_fg
        from ui.theme_utils import THEME_PRESETS

        custom = ("#888888", "#777777", "#9a9a9a", "#111111", "#eeeeee")
        for color in custom:
            for bg in custom:
                chosen = _ensure_wcag_fg(color, bg, "#14141a", "#ffffff", min_ratio=4.5)
                with self.subTest(preferred=color, background=bg):
                    self.assertGreaterEqual(wcag_contrast_ratio(chosen, bg), 4.5)

        fallback_calls = []
        def fallback(bg, dark, light):
            fallback_calls.append((bg, dark, light))
            return best_contrast_fg(bg, dark, light)
        self.assertEqual(_ensure_wcag_fg("#888888", "#888888", fallback_fn=fallback), "#14141a")
        self.assertEqual(fallback_calls, [("#888888", "#14141a", "#ffffff")])

        for name, preset in THEME_PRESETS.items():
            fg = preset["fg_text"]
            for key in ("bg_panel", "bg_editor", "highlight_bg", "bg_dark"):
                actual = _ensure_wcag_fg(fg, preset[key], "#14141a", "#ffffff", min_ratio=4.5)
                with self.subTest(theme=name, background=key):
                    self.assertEqual(actual, fg)
                    self.assertGreaterEqual(wcag_contrast_ratio(actual, preset[key]), 4.5)

    def test_paths_page_clear_resets_track4_scalar_refs(self) -> None:
        modal = type("Modal", (), {
            "_cancel_mecab_test": lambda self: None,
            "_set_mecab_spawn_hold": lambda self, _enabled: None,
            "_trace_ids": [], "_tooltips": [], "_page": None,
            "_appearance_vars": {}, "_color_vars": {}, "_color_buttons": {},
            "_ql_vars": {}, "_ql_entries": {}, "_ql_target_labels": {},
            "_ql_status_labels": {}, "_pa03_icon_refs": {}, "_mecab_vars": {},
        })()
        modal._cancel_mtl_background_tasks = None
        OptionsSettingsModal._clear_page(modal)
        self.assertIsNone(modal._paths_scroll_canvas)
        for name in ("_cdn_folder_var", "_cdn_folder_entry", "_cdn_folder_browse_btn",
                     "_cdn_folder_clear_btn", "_cdn_folder_tooltip", "_cdn_folder_status_lbl"):
            self.assertIsNone(getattr(modal, name))

    def test_story_workflow_preference_merge_and_clear_are_scoped(self) -> None:
        import misora
        from unittest.mock import Mock, patch
        with tempfile.TemporaryDirectory() as td:
            config = Path(td) / "misora_config.json"
            original = {"story_workflow": {"master_db": "db", "output_subdir": "out",
                         "web_repo": "repo", "word_wrap": True, "cdn_root": "old"}}
            config.write_text(json.dumps(original), encoding="utf-8")
            from types import MethodType
            app = SimpleNamespace()
            app._cleanup_config_tmp_file = MethodType(misora.MisoraApp._cleanup_config_tmp_file, app)
            app.logger = Mock(); app.prefs = {"dialogue_font_family":"x", "dialogue_font_size":10,
                "raw_font_size":9, "ui_font_size":9}; app.theme = {}; app.backup_folder = None
            app.logger.get_config_snapshot.return_value = {}
            app.project_folder = app.bepinex_project_folder = app.datamine_exe = None
            app.external_editor_path = app.notepadpp_path = app.last_opened_dir = None
            app.last_project_dir = app.inject_destination_dir = app.selected_search_folder = None
            app.inject_mode = "destination"; app.open_documents = {}; app.current_file_path = None
            app.xuat_archive_strategy = "combined"
            app.recent_files = []; app.show_line_numbers = False; app.show_column_ruler = False; app.xuat_cache_enabled = {}
            with patch.object(misora, "CONFIG_PATH", config):
                self.assertTrue(misora.MisoraApp._save_user_prefs(app, silent=True, story_workflow_updates={"cdn_root":"new"}), app.logger.error.call_args_list)
                data = json.loads(config.read_text(encoding="utf-8"))["story_workflow"]
                self.assertEqual(data, {**original["story_workflow"], "cdn_root":"new"})
                config.write_text("{broken", encoding="utf-8")
                self.assertTrue(misora.MisoraApp._save_user_prefs(app, silent=True, story_workflow_updates={"cdn_root":"new"}), app.logger.error.call_args_list)
                config.write_text(json.dumps(original), encoding="utf-8")
                self.assertTrue(misora.MisoraApp._save_user_prefs(app, silent=True, story_workflow_updates={"cdn_root":None}), app.logger.error.call_args_list)
                data = json.loads(config.read_text(encoding="utf-8"))["story_workflow"]
                self.assertEqual(data, {k:v for k,v in original["story_workflow"].items() if k != "cdn_root"})

    def test_dual_visibility_narrow_collapse_and_raw_text_deduplication(self) -> None:
        self.assertEqual(DualViewController.MIN_WIDTH, 760)
        self.assertIn("PA01_COMPACT_TOOLBAR_WIDTH", _source("ui/dual_view.py"))
        state = {"active": True, "requested": True, "set": [], "sync": 0}

        class Button:
            def __init__(self) -> None:
                self.options = {}

            def configure(self, **kwargs) -> None:
                self.options.update(kwargs)

        app = SimpleNamespace(btn_dual_view=Button(), _as_card_pool=[])
        controller = object.__new__(DualViewController)
        controller.app = app
        controller.destroyed = False
        controller.requested = True
        controller.button_tooltip = None
        controller.active = True
        controller._set_active = lambda enabled: (
            state["set"].append(enabled),
            setattr(controller, "active", bool(enabled)),
        )
        controller._sync_pool_cards = lambda: state.__setitem__("sync", state["sync"] + 1)

        controller.on_width_changed(1)
        self.assertNotIn("state", app.btn_dual_view.options)
        self.assertEqual(state["set"], [])
        self.assertEqual(state["sync"], 0)

        controller.on_width_changed(759)
        self.assertFalse(controller.requested)
        self.assertFalse(controller.active)
        self.assertEqual(app.btn_dual_view.options["state"], "disabled")
        self.assertEqual(state["set"], [False])
        self.assertEqual(state["sync"], 1)

        controller.on_width_changed(760)
        self.assertEqual(app.btn_dual_view.options["state"], "normal")
        self.assertEqual(state["set"], [False], "Dual must not silently re-open after a narrow auto-collapse")

        raw_state = {"manager": "pack", "calls": []}

        class TabButton:
            def winfo_exists(self) -> bool:
                return True

            def winfo_manager(self) -> str:
                return raw_state["manager"]

            def pack_forget(self) -> None:
                raw_state["manager"] = ""
                raw_state["calls"].append(("forget",))

            def pack(self, **kwargs) -> None:
                raw_state["manager"] = "pack"
                raw_state["calls"].append(("pack", kwargs))

        raw = TabButton()
        anchor = TabButton()
        app._bottom_tab = "raw_text"
        app._switch_bottom_tab = lambda tab, flush=False: raw_state["calls"].append(("switch", tab, flush))
        app.btn_tab_raw_text = raw
        app.btn_tab_quick_edit = anchor
        controller._hide_raw_tab()
        self.assertEqual(raw_state["calls"][0], ("switch", "raw", False))
        self.assertEqual(raw_state["calls"][1], ("forget",))
        controller._restore_raw_tab_visibility()
        self.assertEqual(raw_state["manager"], "pack")
        self.assertEqual(raw_state["calls"][-1][0], "pack")

        dual_source = _source("ui/dual_view.py")
        dock_source = _source("ui/mixins/bottom_dock.py")
        self.assertIn('if tab_name == "raw_text" and dual is not None', dock_source)
        self.assertIn("self._hide_raw_tab()", dual_source)
        self.assertIn("self._restore_raw_tab_visibility()", dual_source)
        self.assertIn('switch("raw", flush=False)', dual_source)

    def test_dialogue_dual_reuses_canonical_snapshot_restore_and_editor_host(self) -> None:
        dual = _source("ui/dual_view.py")
        panels = _source("ui/mixins/panels.py")
        dock = _source("ui/mixins/bottom_dock.py")
        chrome = _source("ui/mixins/chrome.py")
        pa01 = _source("ui/pa01_layout.py")
        all_script = _source("ui/mixins/all_script_view.py")

        # Pure-Python snapshot formatting parity with Box.clean_text (no Shadow-Enter, DEC-07 spaces preserved)
        doc_space = StoryDocument([
            Record(cmd_id=12, cmd_name="touch", args=["vo_adv_0000011_000"]),
            Record(cmd_id=6, cmd_name="print", args=["？？？", " "]),
            Record(cmd_id=6, cmd_name="print", args=["？？？", " "]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
        ])
        snap_space = capture_raw_text_snapshot(doc_space).boxes[0]
        self.assertEqual(format_snapshot_clean_text(snap_space), doc_space.boxes[0].clean_text)
        self.assertEqual(snap_space.clean_text, "  ")

        doc_multi = StoryDocument([
            Record(cmd_id=12, cmd_name="touch", args=["vo_adv_0000011_001"]),
            Record(cmd_id=6, cmd_name="print", args=["覇瞳皇帝", "プリンセスナイト……"]),
            Record(cmd_id=6, cmd_name="print", args=["覇瞳皇帝", "\\nまさかアナタたちがここまでやるなんて……"]),
            Record(cmd_id=6, cmd_name="print", args=["覇瞳皇帝", "\\nでもこれが最後よ。"]),
            Record(cmd_id=6, cmd_name="print", args=["覇瞳皇帝", "全て……"]),
            Record(cmd_id=6, cmd_name="print", args=["覇瞳皇帝", "終わらせてあげる！"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
        ])
        snap_multi = capture_raw_text_snapshot(doc_multi).boxes[0]
        self.assertEqual(format_snapshot_clean_text(snap_multi), doc_multi.boxes[0].clean_text)
        self.assertEqual(
            snap_multi.clean_text,
            "プリンセスナイト……\nまさかアナタたちがここまでやるなんて……\nでもこれが最後よ。全て……終わらせてあげる！",
        )
        self.assertEqual(format_dual_actor_label("Source", "覇瞳皇帝"), "覇瞳皇帝")
        self.assertEqual(format_dual_actor_label("Target", ""), "(Narration)")
        self.assertEqual(format_dual_actor_label("Source", "", is_box0=True), "Meta (Box 0)")
        self.assertEqual(format_dual_actor_label("Source", "X", snapshot_available=False), "Snapshot Unavailable")
        self.assertNotIn("Source — ", dual)
        self.assertNotIn("Target — ", dual)
        self.assertNotIn("Source — ", all_script)
        self.assertNotIn("Target — ", all_script)

        self.assertIn("format_snapshot_clean_text(original)", dual)
        self.assertIn("format_snapshot_clean_text(original)", dock)
        self.assertNotIn('"\n\n".join', dual)
        self.assertNotIn('"\n\n".join', dock)
        self.assertNotIn("ttk.Combobox(", dual, "Dual header must not duplicate MeCab combobox")
        self.assertIn('text="XUAT Backup…"', dual)
        self.assertIn('text="Restore…"', dual)
        self.assertIn("Target (Editable Translation)", panels)
        self.assertIn('text="◫ Dual"', panels)
        self.assertNotIn('text="[ ◫ Dual ]"', panels)
        self.assertNotIn("self.lbl_dual_target.pack(", panels)
        self.assertIn("target_header.pack(**pack_options)", dual)
        self.assertIn("target_header.pack_forget()", dual)
        self.assertIn("self.ruler_clean", panels)
        self.assertIn("self.cb_sel_box_gutter", panels)
        self.assertIn("sync_dialogue_select_checkbox_icons", panels)
        self.assertIn("sync_dialogue_select_checkbox_icons", pa01)
        self.assertIn("sync_edit_ribbon_visibility", pa01)
        self.assertIn('label="Edit Toolbar"', chrome)
        self.assertIn('label="NGUI Formatting Toolbar"', chrome)
        self.assertNotIn('label="Toggle Edit Ribbon"', chrome)
        self.assertNotIn('label="NGUI Formatting Row"', chrome)
        self.assertIn("self.txt_dialogue", panels)
        self.assertIn("self.dual_split", panels)
        self.assertIn("str(self.source_frame) in pane_names", dual)
        self.assertNotIn("ttk.Combobox(", dock, "Bottom Dock must use a compact MeCab toggle button, not a dropdown")
        self.assertIn('text="MeCab"', dock)
        self.assertIn("self.cmb_raw_text_transform = self.btn_raw_text_mecab", dock)
        self.assertIn('active_tab in ("raw", "quick_edit")', dock)
        self.assertIn('text="↺"', dock)
        self.assertIn("_sync_bottom_dock_right_controls", dock)
        self.assertIn('text="Log"', dock)
        self.assertIn("mb.askyesno(", dock)
        self.assertNotIn("Title: ", all_script)
        self.assertNotIn("Subtitle: ", all_script)
        self.assertNotIn("Title: ", dual)
        self.assertNotIn("Subtitle: ", dual)
        self.assertIn("is_box0 = bool(getattr(self, \"is_box0_active\", False))", panels)
        self.assertIn("is_box0 = bool(getattr(app, \"is_box0_active\", False))", pa01)
        from ui.mixins.all_script_view import _format_box0_meta_header, _set_box0_meta_header_widget
        self.assertEqual(_format_box0_meta_header("Ch 1", "Intro"), "Ch 1  |  Intro")
        self.assertEqual(_format_box0_meta_header("Ch 1", ""), "Ch 1")
        self.assertEqual(_format_box0_meta_header("", "Intro"), "Intro")
        self.assertEqual(_format_box0_meta_header("", ""), "")
        self.assertNotIn("  ·  ", _format_box0_meta_header("Ch 1", "Intro"))
        self.assertNotIn("  ·  ", all_script)
        self.assertNotIn("  ·  ", dual)
        self.assertIn("_set_box0_meta_header_widget(", all_script)
        self.assertIn("_set_box0_meta_header_widget(", dual)
        self.assertIn('widget.tag_configure("meta_sep", foreground=fg_sep', all_script)
        self.assertIn('self.lbl_src_meta = tk.Text(', all_script)
        self.assertIn('self.lbl_meta = tk.Text(', all_script)
        self.assertIn("original_for_current_index", dual)
        self.assertIn("transform_raw_text", dual)
        self.assertIn("restore = getattr(app, \"_restore_raw_text_dialogue_box\", None)", dual)
        self.assertIn("self._restore_raw_text_dialogue_box", dock)
        self.assertIn("bool(getattr(app, \"is_box0_active\", False))", dual)
        self.assertIn("_original_box0_metadata", dual)
        self.assertIn("_original_metadata_by_path", dual)
        self.assertIn("self.source_box0_title", dual)
        self.assertIn("self.source_box0_subtitle", dual)
        self.assertIn('wrap="word"', dual)
        self.assertIn("_compute_readonly_tint", dual)
        self.assertIn("highlightthickness=1", dual)
        self.assertIn("Restore is disabled (fail-closed)", dual)
        self.assertNotIn("[BOX #", all_script)
        self.assertNotIn('"[ ] "', all_script)
        self.assertNotIn('"[x] "', all_script)
        self.assertNotIn("♪ ", all_script)

    def test_all_script_dual_extends_the_bounded_recycled_pool_only(self) -> None:
        source = _source("ui/mixins/all_script_view.py")
        dual = _source("ui/dual_view.py")
        tree = ast.parse(source)
        pool = _method(tree, "_AllScriptViewMixin", "_ensure_as_pool_capacity") if any(
            isinstance(node, ast.ClassDef) and node.name == "_AllScriptViewMixin" for node in tree.body
        ) else None
        if pool is None:
            pool = next(
                node for node in ast.walk(tree)
                if isinstance(node, ast.FunctionDef) and node.name == "_ensure_as_pool_capacity"
            )
        pool_text = ast.get_source_segment(source, pool) or ""
        self.assertIn("min(1000", pool_text)
        self.assertIn("keep = min(1000", pool_text)
        self.assertIn("self.txt_source = tk.Text(", source)
        self.assertIn("dual.populate_pool_card_source(card, box_idx)", source)
        self.assertIn('source.pack(side="left", fill="both", expand=True, before=target)', dual)
        self.assertIn('source.pack_forget()', dual)
        self.assertIn('raw_widget = getattr(app, "txt_raw_text", None)', dual)
        self.assertIn('getattr(app, "_as_card_pool", ())', dual)
        self.assertNotIn("_AllScriptPoolCard(", dual, "Dual must not create a second card tree")
        self.assertNotIn("_AllScriptBox0Card(", dual)
        self.assertIn("class _AllScriptBox0Card", source)
        self.assertIn("self.box0_split", source)
        self.assertIn("self.txt_source_summary", source)
        self.assertIn("populate_box0_card_source", dual)
        self.assertIn("_apply_box0_card_dual_layout", dual)
        self.assertIn("self._as_box0_card", source)
        self.assertIn("self._as_card_pool", source)
        self.assertNotIn("_dual_card_pool", source)
        focus = _method(tree, "AllScriptViewMixin", "_focus_continuous_box")
        focus_source = ast.get_source_segment(source, focus) or ""
        self.assertIn("dual.refresh_source()", focus_source)

    def test_full_theme_preset_switch_applies_non_swatch_palette_keys(self) -> None:
        from ui.theme_utils import THEME_PRESETS

        class FakeVar:
            def __init__(self, value):
                self.value = value

            def get(self):
                return self.value

            def set(self, value):
                self.value = value

        light = dict(THEME_PRESETS["Misora Purple & White"])
        dark = dict(THEME_PRESETS["Misora Classic (Dark)"])
        app = SimpleNamespace(
            theme=dict(light),
            prefs={},
            _shift_hex=lambda color, _amount: color,
            _apply_theme_and_fonts_live=lambda **_kwargs: None,
        )
        modal = object.__new__(OptionsSettingsModal)
        modal.app = app
        modal.theme_presets = dict(THEME_PRESETS)
        modal._pending_base_theme = None
        modal._closing = False
        modal._color_buttons = {}
        modal._appearance_vars = {
            "preset": FakeVar("Misora Classic (Dark)"),
            "font_family": FakeVar("Global (Nunito Bold)"),
            "dialogue_font_size": FakeVar("11"),
            "raw_font_size": FakeVar("9"),
            "ui_font_size": FakeVar("9"),
        }
        modal._color_vars = {
            key: FakeVar(light[key]) for key in APPEARANCE_COLORS
        }
        modal._update_preview_sample = lambda: None

        modal._apply_preset_to_vars()
        modal._apply_appearance(save=False)

        for key in (
            "bg_dark", "fg_muted", "highlight_bg", "border",
            "misora_pink_hover", "misora_pink_active", "accent_blue",
            "accent_green", "accent_yellow",
        ):
            with self.subTest(theme_key=key):
                self.assertEqual(app.theme[key], dark[key])
        self.assertEqual(app.theme["bg_panel"], dark["bg_panel"])

    def test_options_modal_has_five_categories_and_tears_down_traces(self) -> None:
        self.assertEqual(
            CATEGORIES,
            (
                ("appearance", "Appearance & Customize"),
                ("paths", "Paths & Folders"),
                ("mtl", "MTL & XUAT Settings"),
                ("ai_quick_launch", "AI Quick Launch"),
                ("debug", "Log"),
            ),
        )
        modal = _source("ui/dialogs/options_modal.py")
        tabs = "\n".join(
            path.read_text(encoding="utf-8-sig")
            for path in sorted((ROOT / "ui" / "dialogs" / "options_tabs").glob("*.py"))
        )
        self.assertIn('tk.Toplevel(app)', modal)
        self.assertIn('self.window.title("Options & Settings")', modal)
        self.assertIn('"Global (Nunito Bold)", "JP"', tabs)
        self.assertIn("APPEARANCE_COLOR_LABELS = {", tabs)
        self.assertIn('getattr(app, "_current_project_path", None)', tabs)
        self.assertIn('"Game Folder", game or "Not configured"', tabs)
        self.assertIn('"Translation Root", translation', tabs)
        self.assertIn('"Backups", backups', tabs)
        self.assertIn("font=self._resolve_preview_font_tuple()", tabs)
        self.assertIn("def _button_grid(", tabs)
        for wrapper in (
            "appearance_tab._build_appearance(self, parent)",
            "paths_tab._build_paths(self, parent)",
            "mtl_xuat_tab._build_mtl_xuat(self, parent)",
            "ai_log_tab._build_ai_quick_launch(self, parent)",
        ):
            self.assertIn(wrapper, modal)
        for label in (
            "Project", "Game Folder", "Translation Root", "Backups",
            "Dialogue Font", "Live Preview (JP + EN)", "Reset Defaults",
            "Cancel", "Apply & Save", "Fonts Folder...",
            "MTL & XUAT Settings", "Log Level", "Log to File",
            "↗ Pop-out Log",
        ):
            self.assertIn(label, tabs)
        for command_label in (
            "Open Redirected Resources Folder", "Open Misora Program Folder",
            "Register .unity3d Association (Current User)...",
            "Open AI Prompt Drawer", "Edit LLM System Prompt...",
            "Apply Translation from Clipboard...",
            "Copy AI Translation Prompt", "Drag & Drop Safety Settings...",
            "EXTERNAL EDITOR", "(System Default)", "Browse...", '"Clear"',
            "self.window.lift()", 'text="SAFETY"',
        ):
            self.assertIn(command_label, tabs)
        for retired_label in (
            "Set / Change Editor Program...", "Clear Editor Selection",
            "SAFETY & EXTERNAL EDITOR", "External Editor:",
        ):
            self.assertNotIn(retired_label, modal + tabs)
        self.assertNotIn("Offline Plugins", modal)
        self.assertIn("controller.open_popout(master=app)", tabs)
        self.assertIn('variable.trace_remove("write", trace_id)', modal)
        self.assertIn("tooltip.on_destroy()", modal)
        self.assertIn("self.app = None", modal)
        self.assertIn('self.window.protocol("WM_DELETE_WINDOW", self.close)', modal)

    def test_customize_drawer_retirement_compatibility_redirect_and_menu_routes(self) -> None:
        drawer = _source("ui/mixins/side_drawer.py")
        panels = _source("ui/mixins/panels.py")
        chrome = _source("ui/mixins/chrome.py")
        host = _source("misora.py")

        for retired in (
            "tab_customize_frame", "btn_tab_customize", "_build_customize_tab",
            "_theme_hex_vars", "_theme_swatch_buttons",
        ):
            self.assertNotIn(retired, drawer)
            self.assertNotIn(retired, host)
        self.assertIn('def _open_side_drawer(self, tab: str = "mtl")', drawer)
        self.assertIn('def _toggle_side_drawer(self, tab: str = "mtl")', drawer)
        self.assertNotIn('if tab == "customize":', drawer)
        self.assertIn('self._switch_side_drawer_tab("mtl")', drawer)
        self.assertIn('self._build_mtl_tab(self.tab_mtl_frame)', drawer)
        self.assertIn("AIPromptPanel(self.tab_ai_prompt_frame, self)", drawer)

        self.assertIn("self.btn_rail_options", panels)
        self.assertIn('self._open_options_dialog("appearance")', panels)
        self.assertIn('command=lambda: self._open_options_dialog("appearance")', chrome)
        self.assertIn('lambda e: self._open_options_dialog("appearance")', host)
        for category, key in (
            ("Appearance & Customize", "appearance"),
            ("Paths & Folders", "paths"),
            ("MTL & XUAT Settings", "mtl"),
            ("AI Quick Launch", "ai_quick_launch"),
            ("Log", "debug"),
        ):
            self.assertIn(f'label="{category}"', chrome)
            self.assertIn(f'self._open_options_dialog("{key}")', chrome)

    def test_tooltip_teardown_breaks_widget_backlinks_and_event_bindings(self) -> None:
        class FakeWidget:
            def __init__(self) -> None:
                self._tooltip = None
                self.bindings = []
                self.unbound = []

            def bind(self, sequence, callback, add=None):
                func_id = f"bind-{len(self.bindings)}"
                self.bindings.append((sequence, callback, add, func_id))
                return func_id

            def unbind(self, sequence, func_id=None):
                self.unbound.append((sequence, func_id))

        widget = FakeWidget()
        tip = ToolTip(widget, "Dialogue Box tooltip", delay_ms=350)
        self.assertIs(widget._tooltip, tip)
        self.assertIs(tip.widget, widget)
        tip.on_destroy()
        self.assertIsNone(widget._tooltip)
        self.assertIsNone(tip.widget)
        self.assertEqual(
            widget.unbound,
            [(sequence, func_id) for sequence, _callback, _add, func_id in widget.bindings],
        )
        self.assertEqual(tip._bindings, [])

    def test_new_modules_and_modified_mixins_have_no_module_scope_misora_import(self) -> None:
        paths = (
            "ui/dual_view.py",
            "ui/dialogs/options_modal.py",
            "ui/mixins/side_drawer.py",
            "ui/mixins/panels.py",
            "ui/mixins/chrome.py",
            "ui/mixins/bottom_dock.py",
            "ui/mixins/all_script_view.py",
        )
        for path in paths:
            with self.subTest(path=path):
                self.assertFalse(_has_module_scope_misora_import(_source(path), path))
        self.assertIn("resolve_legacy_symbol", _source("ui/legacy_seam.py"))
        self.assertIn("PA-02b", _source("docs/project/MILESTONES.md"))
        workflow = _source(".github/workflows/ci-headless.yml")
        self.assertIn("tests.test_pa02b_headless_contract", workflow)
        self.assertIn("permissions:\n  contents: read", workflow)
        self.assertNotIn("actions/upload-artifact", workflow)
        self.assertIn("0 .pyc files", workflow)

    def test_bottom_dock_right_bar_visibility_and_packing_order_matrix(self) -> None:
        from ui.mixins.bottom_dock import BottomDockMixin

        packed_order: list[str] = []

        class FakeBarWidget:
            def __init__(self, name: str) -> None:
                self.name = name
                self.manager = ""

            def winfo_exists(self) -> bool:
                return True

            def winfo_manager(self) -> str:
                return self.manager

            def pack_forget(self) -> None:
                self.manager = ""

            def pack(self, **kwargs) -> None:
                if kwargs.get("side") != "right":
                    raise AssertionError(f"Expected side='right', got {kwargs}")
                self.manager = "pack"
                packed_order.append(self.name)

        app = SimpleNamespace(
            _bottom_tab="raw",
            _dual_view_controller=SimpleNamespace(active=False),
            btn_restore_dialogue_box=FakeBarWidget("restore"),
            btn_raw_text_mecab=FakeBarWidget("mecab"),
            cmb_raw_text_transform=None,
            bottom_dock_ctrl_sep=FakeBarWidget("sep"),
            btn_bottom_collapse=FakeBarWidget("collapse"),
            btn_debug_popout=FakeBarWidget("popout"),
        )
        app.cmb_raw_text_transform = app.btn_raw_text_mecab

        expected_right_to_left = {
            ("raw_text", False): ["collapse", "sep", "restore", "mecab"],
            ("raw", False): ["collapse", "sep", "restore"],
            ("quick_edit", False): ["collapse", "sep", "restore"],
            ("raw", True): ["collapse", "sep", "restore", "mecab"],
            ("quick_edit", True): ["collapse", "sep", "restore", "mecab"],
            ("debug_console", False): ["collapse", "sep", "popout"],
            ("debug_console", True): ["collapse", "sep", "popout"],
        }
        for (tab, dual_active), expected in expected_right_to_left.items():
            with self.subTest(tab=tab, dual_active=dual_active):
                packed_order.clear()
                app._bottom_tab = tab
                app._dual_view_controller.active = dual_active
                BottomDockMixin._sync_bottom_dock_right_controls(app)
                self.assertEqual(packed_order, expected)

    def test_box0_meta_header_widget_tags_and_theme_wcag_colors(self) -> None:
        from ui.mixins.all_script_view import _set_box0_meta_header_widget
        from ui.theme_utils import THEME_PRESETS, wcag_contrast_ratio

        class FakeMetaText:
            def __init__(self) -> None:
                self.opts = {"height": 1}
                self.tags: dict[str, dict] = {}
                self.segments: list[tuple[str, str]] = []

            def winfo_exists(self) -> bool:
                return True

            def winfo_width(self) -> int:
                return 0

            def cget(self, key: str):
                return self.opts.get(key)

            def configure(self, **kwargs) -> None:
                self.opts.update(kwargs)

            def tag_configure(self, tag: str, **kwargs) -> None:
                self.tags[tag] = dict(kwargs)

            def delete(self, *_args) -> None:
                self.segments.clear()

            def insert(self, _index, text: str, tag: str = "") -> None:
                self.segments.append((text, tag))

            def get(self, *_args) -> str:
                return "".join(seg for seg, _tag in self.segments)

        for preset_name in ("Misora Purple & White", "Misora Classic (Dark)"):
            theme = THEME_PRESETS[preset_name]
            widget = FakeMetaText()
            _set_box0_meta_header_widget(widget, "Ch 1", "Opening", theme, ("Segoe UI", 9, "bold"))
            self.assertEqual(widget.get("1.0", "end-1c"), "Ch 1  |  Opening")
            self.assertEqual(
                widget.segments,
                [("Ch 1", "meta_title"), ("  |  ", "meta_sep"), ("Opening", "meta_subtitle")],
            )
            self.assertEqual(widget.opts["bg"], theme["bg_panel"])
            self.assertEqual(widget.opts["state"], "disabled")
            self.assertEqual(widget.tags["meta_title"]["foreground"], theme["fg_text"])
            self.assertEqual(widget.tags["meta_sep"]["foreground"], theme["misora_pink"])
            self.assertNotEqual(widget.tags["meta_sep"]["foreground"], widget.tags["meta_title"]["foreground"])
            self.assertNotEqual(widget.tags["meta_sep"]["foreground"], widget.tags["meta_subtitle"]["foreground"])
            self.assertGreaterEqual(
                wcag_contrast_ratio(widget.tags["meta_subtitle"]["foreground"], theme["bg_panel"]),
                4.5,
            )

        single_title = FakeMetaText()
        _set_box0_meta_header_widget(single_title, "Only Title", "", THEME_PRESETS["Misora Purple & White"], ("Segoe UI", 9, "bold"))
        self.assertEqual(single_title.segments, [("Only Title", "meta_title")])
        empty = FakeMetaText()
        _set_box0_meta_header_widget(empty, "", "", THEME_PRESETS["Misora Purple & White"], ("Segoe UI", 9, "bold"))
        self.assertEqual(empty.segments, [])


class Track5SelectionAndStyleTests(unittest.TestCase):
    def test_selectable_order_and_shift_ranges(self):
        from ui.mixins.all_script_view import _compute_as_selectable_order, _compute_as_shift_selection

        doc = SimpleNamespace(boxes=[None] * 7, has_metadata=lambda: True)
        order = _compute_as_selectable_order(doc)
        self.assertEqual(order, [-1, 0, 1, 2, 3, 4, 5, 6])
        doc.has_metadata = lambda: False
        self.assertEqual(_compute_as_selectable_order(doc), list(range(7)))
        self.assertEqual(_compute_as_selectable_order(None), [])
        selected, span, anchor = _compute_as_shift_selection(order, {0}, 2, 5)
        self.assertEqual((selected, span, anchor), ({0, 2, 3, 4, 5}, {2, 3, 4, 5}, 2))
        selected, span, anchor = _compute_as_shift_selection(order, selected, anchor, 4, span)
        self.assertEqual((selected, span), ({0, 2, 3, 4}, {2, 3, 4}))
        selected, span, anchor = _compute_as_shift_selection(order, selected, anchor, -1, span)
        self.assertEqual((selected, span, anchor), ({-1, 0, 1, 2}, {-1, 0, 1, 2}, 2))
        selected, span, anchor = _compute_as_shift_selection(order, selected, anchor, 3, span)
        self.assertEqual((selected, span), ({2, 3}, {2, 3}))
        self.assertEqual(_compute_as_shift_selection(order, {6}, 99, 0), ({0, 6}, {0}, 0))
        self.assertEqual(_compute_as_shift_selection(order, {6}, 0, 99), ({6}, set(), 99))

    def test_card_palette_states_and_contrast(self):
        from ui.theme_utils import THEME_PRESETS, best_contrast_fg, get_all_script_card_palette, wcag_contrast_ratio

        self.assertEqual(len(THEME_PRESETS), 4)
        for name, theme in THEME_PRESETS.items():
            signatures = set()
            for active, selected in ((False, False), (True, False), (False, True), (True, True)):
                with self.subTest(theme=name, active=active, selected=selected):
                    pal = get_all_script_card_palette(theme, is_active=active, is_selected=selected)
                    signatures.add(tuple(pal[k] for k in ("card_bg", "rail_bg", "border_col", "border_w", "body_border")))
                    self.assertEqual(pal["border_w"], 2 if active else 1)
                    for bg in (pal["card_bg"], pal["rail_bg"]):
                        fg = best_contrast_fg(bg, "#000000", "#ffffff")
                        self.assertGreaterEqual(wcag_contrast_ratio(bg, fg), 4.5)
            self.assertEqual(len(signatures), 4)
        custom = dict(THEME_PRESETS["Misora Purple & White"], accent_blue="#ffffff")
        pal = get_all_script_card_palette(custom, is_active=False, is_selected=True)
        self.assertNotIn(pal["card_bg"], (custom["bg_panel"], custom["highlight_bg"]))

    def test_scrollbars_use_ttk_and_have_styles(self):
        paths = [ROOT / "misora.py", *(ROOT / "ui").rglob("*.py")]
        for path in paths:
            tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
            calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                     and isinstance(node.func, ast.Attribute) and node.func.attr == "Scrollbar"
                     and isinstance(node.func.value, ast.Name) and node.func.value.id == "tk"]
            self.assertFalse(calls, str(path))
        style_path = ROOT / "ui" / "kernels" / "theme_style_kernel.py"
        style_source = style_path.read_text(encoding="utf-8-sig")
        tree = ast.parse(style_source, filename=str(style_path))
        method = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_apply_styles"
        )
        literals = {node.value for node in ast.walk(method) if isinstance(node, ast.Constant)
                    and isinstance(node.value, str)}
        self.assertTrue({"TScrollbar", "Vertical.TScrollbar", "Horizontal.TScrollbar"} <= literals)
        self.assertTrue(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                            and node.func.attr == "configure" for node in ast.walk(method)))
        host_source = _source("misora.py")
        host_tree = ast.parse(host_source)
        wrapper = _method(host_tree, "MisoraApp", "_apply_styles")
        self.assertIn(
            "theme_style_kernel._apply_styles(self)",
            ast.get_source_segment(host_source, wrapper) or "",
        )


class TestV154AdvEditingOption(unittest.TestCase):
    """V154-STEP2 Options modal truth table for the default-off ADV editing pref.

    Headless: the modal is built via __new__ with stubbed widgets; no Tk root.
    """

    _MISSING = object()

    def _modal(self, candidate, *, closing=False, saving=False, adv_var=_MISSING,
               save_result=True, save_exc=None):
        modal = OptionsSettingsModal.__new__(OptionsSettingsModal)
        prefs_calls = []

        def _save(*a, **kw):
            prefs_calls.append((a, kw))
            if save_exc is not None:
                raise save_exc
            return save_result

        app = SimpleNamespace(
            adv_command_editing=False,
            _save_user_prefs=_save,
            adv_inspector=Mock(),
            _update_char_overflow_indicator=Mock(),
            show_toast=Mock(),
        )
        modal.app = app
        modal._closing = closing
        modal._adv_saving = saving
        modal._adv_var = (SimpleNamespace(get=lambda: candidate)
                          if adv_var is self._MISSING else adv_var)
        modal._adv_scope = SimpleNamespace(get=lambda: "local")
        modal._adv_error = Mock()
        modal._apply_appearance = Mock()
        modal._restore_original_appearance = Mock()
        modal.close = Mock()
        modal._live_preview_started = True
        return modal, app, prefs_calls

    def test_apply_and_save_truth_table(self) -> None:
        # Guards: closing, already saving, missing var -> no persistence call.
        for kwargs in ({"closing": True}, {"saving": True}, {"adv_var": None}):
            modal, app, calls = self._modal(True, **kwargs)
            modal.apply_and_save()
            self.assertEqual(calls, [])
            app.adv_inspector.cancel_edit.assert_not_called()
            modal.close.assert_not_called()

        # Save failure (return False or raise): pref unchanged, error shown,
        # appearance restored, modal stays open, saving flag released.
        for save_kwargs in ({"save_result": False}, {"save_exc": RuntimeError("disk")}):
            modal, app, calls = self._modal(True, **save_kwargs)
            modal.apply_and_save()
            self.assertEqual(len(calls), 1)
            self.assertIs(calls[0][1]["adv_command_editing_override"], True)
            self.assertIs(app.adv_command_editing, False)
            modal._adv_error.configure.assert_called_once()
            modal._restore_original_appearance.assert_called_once()
            modal.close.assert_not_called()
            self.assertIs(modal._adv_saving, False)
            app.adv_inspector.cancel_edit.assert_not_called()

        # Save success: candidate applied only after persistence succeeds,
        # inspector cancelled, toast shown, modal closed with commit.
        modal, app, calls = self._modal(True)
        modal.apply_and_save()
        self.assertEqual(len(calls), 1)
        self.assertIs(app.adv_command_editing, True)
        app.adv_inspector.cancel_edit.assert_called_once_with()
        app._update_char_overflow_indicator.assert_called_once_with()
        app.show_toast.assert_called_once()
        modal.close.assert_called_once_with(commit=True)
        self.assertIs(modal._live_preview_started, False)

        # Success with no inspector attribute still closes cleanly.
        modal, app, calls = self._modal(False)
        del app.adv_inspector
        modal.apply_and_save()
        self.assertIs(app.adv_command_editing, False)
        modal.close.assert_called_once_with(commit=True)

        # Re-entrancy: a second call while saving is a no-op.
        modal, app, calls = self._modal(True, saving=True)
        modal.apply_and_save()
        self.assertEqual(calls, [])

    def test_adv_var_defaults_off_and_reads_app_state(self) -> None:
        # The checkbox is seeded from the app attribute and defaults to off.
        source = _source("ui/dialogs/options_modal.py")
        appearance = _source("ui/dialogs/options_tabs/appearance_tab.py")
        self.assertIn('getattr(app, "adv_command_editing", False) is True', appearance)
        self.assertIn("adv_command_editing_override=candidate", source)
        # Persistence failure must not flip the live app flag.
        tree = ast.parse(source, filename="options_modal.py")
        method = _method(tree, "OptionsSettingsModal", "apply_and_save")
        assigns = [n for n in ast.walk(method)
                   if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Attribute) and t.attr == "adv_command_editing"
                           for t in n.targets)]
        self.assertEqual(len(assigns), 1)
        # The single assignment sits after the `if not saved` early return.
        not_saved = next(
            n for n in ast.walk(method)
            if isinstance(n, ast.If)
            and isinstance(n.test, ast.UnaryOp) and isinstance(n.test.op, ast.Not)
            and isinstance(n.test.operand, ast.Name) and n.test.operand.id == "saved")
        self.assertGreater(assigns[0].lineno, not_saved.lineno)


if __name__ == "__main__":
    unittest.main()
