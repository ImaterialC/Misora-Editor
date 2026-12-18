"""Headless regression tests for BUGFIX-W2A (CON-07/09/11/12)."""

from __future__ import annotations

import ast
import queue
import re
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from core.search_engine import ProjectSearchEngine, SearchOptions, SearchResult
from core.story_ast import Record, StoryDocument
from ui.mixins.search_replace import SearchReplaceMixin


class _Widget:
    def __init__(self, state="normal"):
        self.state = state
        self.config_calls = []

    def config(self, **kwargs):
        self.config_calls.append(kwargs)
        if "state" in kwargs:
            self.state = kwargs["state"]

    def cget(self, name):
        if name == "state":
            return self.state
        return ""

    def tag_remove(self, *_args):
        pass

    def tag_add(self, *_args):
        pass

    def see(self, *_args):
        pass


class _FakeThread:
    def __init__(self, target, args=(), kwargs=None, daemon=None):
        self.target = target
        self.args = args
        self.kwargs = kwargs or {}
        self.daemon = daemon
        self.started = False

    def start(self):
        self.started = True

    def is_alive(self):
        return self.started


class BugfixW2ASearchEngineMixinTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="misora_w2a_")
        self.root = Path(self.temp.name)
        self.engine = ProjectSearchEngine()

    def tearDown(self):
        self.temp.cleanup()

    def test_01_empty_unsaved_buffer_shadows_disk_for_directory_search(self):
        real_root = self.root / "real"
        real_root.mkdir()
        path = real_root / "empty.txt"
        path.write_text("stale disk needle", encoding="utf-8")
        alias_root = real_root / ".." / real_root.name
        alias_path = alias_root / path.name
        results = self.engine.search_directory(
            alias_root,
            SearchOptions("needle", include_bundles=False, include_text=True),
            in_memory_docs={alias_path: ""},
        )
        self.assertEqual(results, [])

    def test_02_empty_unsaved_buffer_shadows_disk_in_single_file_worker(self):
        real_root = self.root / "real"
        real_root.mkdir()
        disk_path = real_root / "empty.txt"
        disk_path.write_text("stale disk needle", encoding="utf-8")
        alias_root = real_root / ".." / real_root.name
        alias_path = alias_root / disk_path.name
        captured = {}

        class _Engine:
            def search_file(self, _path, _options, doc=None, **_kwargs):
                captured["doc"] = doc
                return []

        app = SimpleNamespace(
            search_queue=queue.Queue(),
            search_engine=_Engine(),
            _destroyed=False,
            _search_cancel_event=None,
            search_cancel_flag=False,
        )
        SearchReplaceMixin._run_background_search(
            app,
            [alias_path],
            SearchOptions("needle", include_bundles=False),
            {alias_path: ""},
        )
        self.assertEqual(captured["doc"], "")

    def test_02_story_document_snapshot_is_searched_as_v2_text(self):
        path = self.root / "active.v2.txt"
        path.write_text("stale disk snapshot", encoding="utf-8")
        doc = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Hero", "live in-memory text"])])
        results = self.engine.search_file(
            path,
            SearchOptions("live in-memory", include_bundles=False, include_text=True),
            doc=doc,
        )
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].file_type, "bundle")
        self.assertEqual(results[0].full_text, "live in-memory text")

    def test_03_directory_search_includes_csv_tsv_and_prunes_bepinex_plugins_config(self):
        (self.root / "rows.csv").write_text("csv needle", encoding="utf-8")
        (self.root / "rows.tsv").write_text("tsv needle", encoding="utf-8")
        bepinex = self.root / "BepInEx"
        (bepinex / "plugins").mkdir(parents=True)
        (bepinex / "config").mkdir()
        (bepinex / "Translation" / "en" / "Text").mkdir(parents=True)
        (bepinex / "plugins" / "plugin.txt").write_text("needle", encoding="utf-8")
        (bepinex / "config" / "config.txt").write_text("needle", encoding="utf-8")
        (bepinex / "Translation" / "en" / "Text" / "game.txt").write_text("needle", encoding="utf-8")

        results = self.engine.search_directory(
            self.root,
            SearchOptions("needle", include_bundles=False, include_text=True),
        )
        names = {result.file_path.name for result in results}
        self.assertTrue({"rows.csv", "rows.tsv", "game.txt"}.issubset(names))
        self.assertNotIn("plugin.txt", names)
        self.assertNotIn("config.txt", names)

    def test_04_unicode_line_separators_do_not_increment_ascii_line_number(self):
        path = self.root / "unicode.txt"
        path.write_text("prefix\u2028needle\r\nneedle", encoding="utf-8", newline="")
        results = self.engine.search_file(path, SearchOptions("needle", include_bundles=False))
        self.assertEqual([r.line_number for r in results], [1, 2])
        self.assertEqual(results[0].full_text, "prefix\u2028needle")

    def test_05_case_insensitive_matcher_preserves_original_offsets_for_expanding_lowercase(self):
        matcher = self.engine._compile_matcher(
            SearchOptions("x", match_case=False, ignore_whitespace=False)
        )
        self.assertEqual(matcher("İx"), [(1, 2, "x")])

    def test_06_regex_replacement_skips_zero_length_matches_and_honors_count_backrefs(self):
        app = SimpleNamespace(
            search_var=SimpleNamespace(get=lambda: r"(?=a)|(a)"),
            var_case=SimpleNamespace(get=lambda: True),
        )
        rx = re.compile(r"(?=a)|(a)")
        replaced, count = SearchReplaceMixin._apply_compiled_replacement(
            app, "aa", lambda _text: [], r"[\1]", is_regex=True,
            count=1, regex_pattern=rx,
        )
        self.assertEqual((replaced, count), ("[a]a", 1))
        replaced_all, count_all = SearchReplaceMixin._apply_compiled_replacement(
            app, "aa", lambda _text: [], r"[\1]", is_regex=True,
            regex_pattern=rx,
        )
        self.assertEqual((replaced_all, count_all), ("[a][a]", 2))

    def test_07_start_search_flushes_then_snapshots_only_active_records(self):
        path = (self.root / "opened.v2.txt").resolve()
        live = Record(cmd_id=6, cmd_name="print", args=["A", "live phrase"])
        deleted = Record(cmd_id=6, cmd_name="print", args=["B", "deleted phrase"])
        doc = StoryDocument([live, deleted])
        doc.removed_records.add(deleted.uid)
        calls = []
        captured = {}

        def run_search(paths, options, mem_docs=None, *args, **kwargs):
            captured["mem_docs"] = mem_docs

        app = SimpleNamespace(
            search_var=SimpleNamespace(get=lambda: "live"),
            var_regex=SimpleNamespace(get=lambda: False),
            var_case=SimpleNamespace(get=lambda: False),
            var_ignore_ws=SimpleNamespace(get=lambda: False),
            var_inc_bundles=SimpleNamespace(get=lambda: False),
            var_inc_text=SimpleNamespace(get=lambda: True),
            scope_var=SimpleNamespace(get=lambda: "current"),
            open_documents={path: {"doc": doc}},
            current_file_path=path,
            _flush_active_widget=lambda: calls.append("flush"),
            _save_active_document_state=lambda: calls.append("save"),
            _reset_search_results_state=lambda: None,
            _switch_dock_tab=lambda _name: None,
            lbl_results_title=_Widget(),
            btn_find=_Widget(),
            btn_cancel=_Widget(),
            _progress_mgr=None,
            logger=SimpleNamespace(info=lambda *_args: None, warning=lambda *_args: None),
            search_queue=queue.Queue(),
            _search_seq=0,
            _search_poll_job=None,
            _is_searching=False,
            _run_background_search=run_search,
            winfo_exists=lambda: True,
            after=lambda _delay, _callback: "poll-token",
            _process_search_queue=lambda: None,
        )
        with patch("ui.mixins.search_replace.threading.Thread", _FakeThread):
            SearchReplaceMixin.on_start_search(app)

        self.assertEqual(calls, ["flush", "save"])
        snapshot = app._search_thread.args[2][path]
        self.assertEqual([record.args[-1] for record in snapshot.records], ["live phrase"])
        self.assertEqual(snapshot.removed_records, set())

    def test_08_cancel_reenables_find_button_immediately(self):
        event = threading.Event()
        app = SimpleNamespace(
            search_cancel_flag=False,
            _search_cancel_event=event,
            _is_searching=True,
            btn_find=_Widget("disabled"),
            btn_cancel=_Widget("normal"),
            _progress_mgr=None,
            lbl_status=_Widget(),
            logger=SimpleNamespace(info=lambda *_args: None),
        )
        SearchReplaceMixin.on_cancel_search(app)
        self.assertTrue(event.is_set())
        self.assertEqual(app.btn_find.state, "normal")
        self.assertEqual(app.btn_cancel.state, "disabled")

    def test_09_queue_poll_exception_always_clears_job_and_reschedules(self):
        path = self.root / "hit.txt"
        result = SearchResult(path, "text", 1, None, "", "needle", "needle", 0, 6)
        work_queue = queue.Queue()
        work_queue.put(("batch", [result], 1))
        scheduled = []
        app = SimpleNamespace(
            search_queue=work_queue,
            _search_poll_job="previous-job",
            _search_seq=1,
            active_search_results=[],
            _file_group_lookup={},
            search_file_groups=[],
            _render_search_results=lambda: (_ for _ in ()).throw(RuntimeError("fake widget TclError")),
            _is_searching=True,
            _search_thread=SimpleNamespace(is_alive=lambda: True),
            _destroyed=False,
            winfo_exists=lambda: True,
            after=lambda delay, callback: scheduled.append((delay, callback)) or "next-job",
            logger=SimpleNamespace(warning=lambda *_args: None),
            _process_search_queue=lambda: None,
            btn_find=_Widget("disabled"),
            btn_cancel=_Widget("normal"),
            search_cancel_flag=False,
        )
        SearchReplaceMixin._process_search_queue(app)
        self.assertEqual(app._search_poll_job, "next-job")
        self.assertEqual(scheduled[0][0], 100)

    def test_10_poll_shutdown_repairs_controls_when_finished_sentinel_is_missing(self):
        app = SimpleNamespace(
            search_queue=queue.Queue(),
            _search_poll_job="previous-job",
            _is_searching=False,
            _search_thread=SimpleNamespace(is_alive=lambda: False),
            _destroyed=False,
            winfo_exists=lambda: True,
            btn_find=_Widget("disabled"),
            btn_cancel=_Widget("normal"),
            search_cancel_flag=True,
        )
        SearchReplaceMixin._process_search_queue(app)
        self.assertIsNone(app._search_poll_job)
        self.assertEqual(app.btn_find.state, "normal")
        self.assertEqual(app.btn_cancel.state, "disabled")

    def test_11_result_jump_aborts_if_open_file_fails_or_does_not_switch_document(self):
        result_path = self.root / "target.txt"
        old_path = self.root / "old.txt"
        result = SearchResult(result_path, "bundle", 1, 0, "A", "needle", "needle", 0, 6)
        for open_result in (False, True):
            with self.subTest(open_result=open_result):
                app = SimpleNamespace(
                    active_search_results=[result],
                    _selected_result_idx=None,
                    _file_group_lookup={},
                    txt_results=_Widget(),
                    _result_idx_to_line={},
                    _flush_quick_edit_session=lambda: None,
                    var_preview_compiled=SimpleNamespace(get=lambda: False, set=lambda _v: None),
                    current_file_path=old_path,
                    open_file=lambda _path, value=open_result: value,
                    current_doc=SimpleNamespace(boxes=[object()]),
                    current_box_idx=0,
                    var_continuous_view=SimpleNamespace(get=lambda: False),
                    _update_views=lambda: self.fail("must not update the previous document"),
                )
                SearchReplaceMixin._select_result_index(app, 0, jump=True)
                self.assertEqual(app.current_box_idx, 0)

    def test_12_result_jump_bounds_checks_box_index(self):
        result_path = (self.root / "same.txt").resolve()
        result = SearchResult(result_path, "bundle", 1, 9, "A", "needle", "needle", 0, 6)
        app = SimpleNamespace(
            active_search_results=[result],
            _selected_result_idx=None,
            _file_group_lookup={},
            txt_results=_Widget(),
            _result_idx_to_line={},
            _flush_quick_edit_session=lambda: None,
            var_preview_compiled=SimpleNamespace(get=lambda: False, set=lambda _v: None),
            current_file_path=result_path.parent / "." / result_path.name,
            current_doc=SimpleNamespace(boxes=[object()]),
            current_box_idx=0,
            var_continuous_view=SimpleNamespace(get=lambda: False),
            _update_views=lambda: self.fail("invalid box index must be rejected"),
        )
        SearchReplaceMixin._select_result_index(app, 0, jump=True)
        self.assertEqual(app.current_box_idx, 0)

    def test_13_project_folder_trace_ignores_partial_and_unchanged_paths(self):
        existing = self.root / "project"
        existing.mkdir()
        called = []
        app = SimpleNamespace(
            _syncing_folder_path_var=False,
            scope_var=SimpleNamespace(get=lambda: "project"),
            folder_path_var=SimpleNamespace(get=lambda: str(self.root / "part")),
            project_folder=existing,
            _set_project_folder=lambda path: called.append(Path(path)),
        )
        SearchReplaceMixin._on_folder_path_var_trace(app)
        app.folder_path_var = SimpleNamespace(get=lambda: str(existing / "."))
        SearchReplaceMixin._on_folder_path_var_trace(app)
        self.assertEqual(called, [])

        other = self.root / "other"
        other.mkdir()
        app.folder_path_var = SimpleNamespace(get=lambda: str(other))
        SearchReplaceMixin._on_folder_path_var_trace(app)
        self.assertEqual(called, [other])

    def test_14_mod13_class_hygiene_remains_unchanged(self):
        import ui.mixins.search_replace as module

        cls = SearchReplaceMixin
        callables = [
            value for name, value in vars(cls).items()
            if not name.startswith("__") and callable(value)
        ]
        self.assertEqual(len(callables), 20)
        source = Path(module.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertFalse(any(a.name == "misora" or a.name.startswith("misora.") for a in node.names))
            elif isinstance(node, ast.ImportFrom):
                self.assertFalse(node.module == "misora" or (node.module or "").startswith("misora."))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotEqual(node.func.id, "super")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                self.assertNotIn(node.func.attr, ("after_idle", "after_cancel"))

        after_calls = []
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                for call in ast.walk(node):
                    if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "after":
                        after_calls.append((node.name, call))
        self.assertEqual({name for name, _call in after_calls}, {"on_start_search", "_process_search_queue"})
        self.assertEqual(len(after_calls), 2)
        self.assertTrue(all(call.args and isinstance(call.args[0], ast.Constant) and call.args[0].value == 100
                            for _name, call in after_calls))

    def test_15_search_highlight_lifecycle_and_amber_wcag_palette(self):
        import misora
        from ui.mixins.all_script_view import AllScriptViewMixin
        from ui.mixins.chrome import ChromeMixin
        from ui.mixins.panels import PanelsMixin
        from ui.theme_utils import THEME_PRESETS, get_search_hit_palette, wcag_contrast_ratio

        class _TagWidget:
            def __init__(self, text="needle"):
                self.text = text
                self.tags = {"search_hit"}
                self.removed = []
                self.added = []
            def winfo_exists(self): return True
            def tag_remove(self, tag, *_args):
                self.tags.discard(tag)
                self.removed.append(tag)
            def tag_add(self, tag, *_args):
                self.tags.add(tag)
                self.added.append(tag)
            def get(self, *_args): return self.text
            def index(self, _i): return "1.0"
            def see(self, *_args): pass
            def focus_set(self): pass
            def pack_forget(self): pass

        txt_d = _TagWidget()
        txt_c = _TagWidget()
        txt_b0 = _TagWidget()
        card_body = _TagWidget()
        card = SimpleNamespace(winfo_exists=lambda: True, txt_body=card_body)
        results = [SearchResult(self.root / "a.txt", "b", 1, 0, "A", "needle", "needle", 0, 6)]
        opts = SearchOptions(query="needle")

        app = SimpleNamespace(
            _search_highlights_active=True,
            active_search_results=list(results),
            search_file_groups={"a": list(results)},
            active_search_options=opts,
            txt_dialogue=txt_d,
            txt_continuous=txt_c,
            txt_box0_summary=txt_b0,
            _as_visible_cards={0: card},
            _as_card_pool=[card],
            search_frame=SimpleNamespace(pack_forget=lambda: None),
            _search_bar_visible=True,
            var_continuous_view=SimpleNamespace(get=lambda: False),
            var_preview_compiled=SimpleNamespace(get=lambda: False, set=lambda _v: None),
            show_toast=lambda _m: None,
            is_dirty=False,
            undo_journal=SimpleNamespace(can_undo=lambda: False),
            current_doc=SimpleNamespace(boxes=[SimpleNamespace(clean_text="needle")]),
            current_box_idx=0,
            current_file_path=self.root / "a.txt",
            _left_dock_tab="search",
            _dock_collapsed=False,
            h_paned=SimpleNamespace(winfo_exists=lambda: True, panes=lambda: [], forget=lambda _w: None),
            left_frame=SimpleNamespace(winfo_exists=lambda: True, winfo_width=lambda: 0),
            theme=dict(THEME_PRESETS["Misora Purple & White"]),
            _tag_role=lambda w, _r: w,
            search_engine=ProjectSearchEngine(),
        )
        app.on_clear_search_highlights = misora.MisoraApp.on_clear_search_highlights.__get__(app)

        # 1. on_clear_search_highlights clears tags across all widgets without mutating text/results/dirty/Undo.
        app.on_clear_search_highlights()
        self.assertFalse(app._search_highlights_active)
        for w in (txt_d, txt_c, txt_b0, card_body):
            self.assertNotIn("search_hit", w.tags)
            self.assertEqual(w.text, "needle")
        self.assertEqual(app.active_search_results, results)
        self.assertFalse(app.is_dirty)
        self.assertFalse(app.undo_journal.can_undo())

        # 2. Suppressed re-highlighting in _highlight_dialogue_matches, _populate_as_card_body, and _highlight_continuous_matches.
        misora.MisoraApp._highlight_dialogue_matches(app)
        self.assertEqual(txt_d.added, [])
        AllScriptViewMixin._highlight_continuous_matches(app)
        self.assertEqual(card_body.added, [])

        # _populate_as_card_body skips search_hit when _search_highlights_active is False.
        card_body.config = lambda **_kw: None
        card_body.delete = lambda *_a: None
        card_body.insert = lambda *_a: None
        card_body.edit_reset = lambda: None
        card_body.tag_raise = lambda *_a: None
        card_body.tag_configure = lambda *_a, **_kw: None
        pop_card = SimpleNamespace(body_wrap=SimpleNamespace(configure=lambda **_kw: None), txt_body=card_body)
        app.prefs = {"dialogue_font_family": "Consolas", "dialogue_font_size": 11}
        app._get_dialogue_font_tuple = lambda sz: ("Consolas", sz)
        app._as_body_w = 400
        app._as_body_h = 80
        app._as_font_line_h = 16
        app._as_card_height = 100
        app._configure_editor_rich_tags = lambda *_a: None
        app._apply_overflow_highlights = lambda _w: None
        app._search_highlights_active = False
        app.current_doc.boxes[0].raw_text = "needle"
        AllScriptViewMixin._populate_as_card_body(app, pop_card, 0)
        self.assertNotIn("search_hit", card_body.added)

        # 3. _hide_search_bar, _set_left_panel_visible(False) on "search", and _switch_dock_tab("files") all clear.
        app._search_highlights_active = True
        ChromeMixin._hide_search_bar(app)
        self.assertFalse(app._search_highlights_active)

        app._search_highlights_active = True
        PanelsMixin._set_left_panel_visible(app, False)
        self.assertFalse(app._search_highlights_active)

        app._search_highlights_active = True
        app._left_dock_tab = "search"
        _noop_w = SimpleNamespace(pack_forget=lambda: None, pack=lambda **_kw: None, config=lambda **_kw: None, configure=lambda **_kw: None)
        app.tab_search_frame = _noop_w
        app.tab_files_frame = _noop_w
        app.btn_tab_search = _noop_w
        app.btn_tab_files = _noop_w
        app._refresh_opened_files_list = lambda: None
        misora.MisoraApp._switch_dock_tab(app, "files")
        self.assertFalse(app._search_highlights_active)

        # 4. _select_result_index(..., jump=True) re-enables _search_highlights_active.
        app._selected_result_idx = None
        app._file_group_lookup = {}
        app.txt_results = _Widget()
        app._result_idx_to_line = {}
        app._flush_quick_edit_session = lambda: None
        app.var_preview_compiled = SimpleNamespace(get=lambda: False, set=lambda _v: None)
        app._update_views = lambda: None
        app._highlight_dialogue_matches = misora.MisoraApp._highlight_dialogue_matches.__get__(app)
        SearchReplaceMixin._select_result_index(app, 0, jump=True)
        self.assertTrue(app._search_highlights_active)
        self.assertIn("search_hit", txt_d.tags)

        # 5. Amber Light/Dark palette WCAG >= 4.5 without mutating THEME_PRESETS keys.
        preset_keys_snapshot = {k: set(v.keys()) for k, v in THEME_PRESETS.items()}
        for preset_name, preset in THEME_PRESETS.items():
            pal = get_search_hit_palette(preset)
            ratio = wcag_contrast_ratio(pal["fg"], pal["bg"])
            self.assertGreaterEqual(ratio, 4.5, f"{preset_name}: {ratio}")
            self.assertNotEqual(pal["bg"].lower(), preset["highlight_bg"].lower())
        self.assertEqual({k: set(v.keys()) for k, v in THEME_PRESETS.items()}, preset_keys_snapshot)


if __name__ == "__main__":
    unittest.main(verbosity=2)
