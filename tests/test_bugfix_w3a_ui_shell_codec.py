"""Headless behavior regressions for BUGFIX-W3A UI mixins and CSIF parsing."""

from __future__ import annotations

import ast
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core.script_codec import parse, sniff_format
from core.setup_wizard import (
    should_run_first_run_wizard, validate_game_folder, validate_cdn_folder,
    validate_glossary_v4_folder, discover_initial_paths,
)
from ui.mixins import chrome, shell_integration
from ui.mixins.chrome import ChromeMixin
from ui.dialogs.options_modal import OptionsSettingsModal
from ui.mixins.shell_integration import ShellIntegrationMixin
from ui.mixins.speaker_autocomplete import SpeakerAutocompleteMixin


REPO_ROOT = Path(__file__).resolve().parent.parent


class FakeVar:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class TestBugfixW3A(unittest.TestCase):
    def test_setup_wizard_gating_matrix_and_path_validation(self):
        self.assertTrue(should_run_first_run_wizard(None, config_existed=False))
        self.assertTrue(should_run_first_run_wizard({}, config_existed=True))
        self.assertFalse(should_run_first_run_wizard({"setup_wizard_completed": True}, config_existed=True))
        for key in ("project_folder", "bepinex_project_folder", "inject_destination_dir"):
            self.assertFalse(should_run_first_run_wizard({key: "configured"}, config_existed=True), key)
        for config in (
            {"story_workflow": {"cdn_root": "configured"}},
            {"glossary": {"glossary_dir": "configured"}},
        ):
            self.assertFalse(should_run_first_run_wizard(config, config_existed=True))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            self.assertTrue(validate_game_folder(None).ok)
            self.assertTrue(validate_cdn_folder("").ok)
            self.assertFalse(validate_game_folder("relative/path").ok)
            self.assertFalse(validate_cdn_folder(str(root / "missing")).ok)
            (root / "a").mkdir()
            self.assertTrue(validate_cdn_folder(root).ok)
            empty = root / "empty"
            empty.mkdir()
            self.assertIn("no CDN manifests", validate_cdn_folder(empty).status)
            from tests.test_glossary_desktop_preferences import DesktopGlossaryTests
            fixture = DesktopGlossaryTests()
            fixture.setUp()
            self.addCleanup(fixture.temp.cleanup)
            glossary = fixture.root
            self.assertTrue(validate_glossary_v4_folder(glossary).ok)
            self.assertFalse(validate_glossary_v4_folder(empty).ok)
            found = discover_initial_paths(root, {"story_workflow": {"cdn_root": str(root)}})
            self.assertEqual(found.cdn_folder, root)

    def test_glossary_discovery_skips_unreadable_sibling_manifest(self):
        import shutil
        from core.setup_wizard import _discover_glossary_v4_dir
        from tests.test_glossary_desktop_preferences import DesktopGlossaryTests

        fixture = DesktopGlossaryTests()
        fixture.setUp()
        self.addCleanup(fixture.temp.cleanup)
        with tempfile.TemporaryDirectory() as td:
            parent = Path(td)
            repo = parent / "repo"
            repo.mkdir()
            unreadable = parent / "a-unreadable"
            unreadable.mkdir()
            valid = parent / "z-valid"
            shutil.copytree(fixture.root, valid)
            original_is_file = Path.is_file

            def probe(path):
                if path == unreadable / "manifest.json":
                    raise PermissionError("manifest access denied")
                return original_is_file(path)

            with mock.patch.object(Path, "is_file", autospec=True, side_effect=probe) as is_file:
                self.assertEqual(_discover_glossary_v4_dir(repo), valid)
                is_file.assert_any_call(unreadable / "manifest.json")

    def test_workspace_drop_delegation_falls_back_and_is_single_file_only(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            one, two = root / "one.unity3d", root / "two.unity3d"
            one.write_bytes(b"bundle")
            two.write_bytes(b"bundle")
            def app_for(paths, handled):
                app = SimpleNamespace(
                    _dnd_in_progress=True, logger=mock.Mock(), subtitle_session=None,
                    grab_current=lambda: None, _check_batch_safety=lambda _p: True,
                    _handle_workspace_unity3d_drop=mock.Mock(return_value=handled),
                    open_file=mock.Mock(), open_files_dialog=mock.Mock(),
                    _on_search_folder_selected=mock.Mock(),
                    set_status=mock.Mock(),
                    lbl_status=mock.Mock(), dnd_filter_binary=False,
                )
                ShellIntegrationMixin._handle_dropped_paths(app, paths)
                return app
            fallback = app_for([one], False)
            self.assertEqual(fallback._handle_workspace_unity3d_drop.call_count, 1)
            self.assertTrue(fallback.open_file.called or fallback.open_files_dialog.called)
            delegated = app_for([one], True)
            delegated.open_file.assert_not_called()
            multi = app_for([one, two], True)
            multi._handle_workspace_unity3d_drop.assert_not_called()

    def test_redirected_resources_opener_uses_configured_override(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder) / "Game"
            project.mkdir()
            configured = Path(folder) / "custom" / "RedirectedResources"
            configured.mkdir(parents=True)
            app = SimpleNamespace(project_folder=project, inject_destination_dir=configured)
            with (
                mock.patch.object(shell_integration.subprocess, "Popen") as popen,
                mock.patch.object(shell_integration.messagebox, "showinfo") as showinfo,
            ):
                ShellIntegrationMixin.on_open_redirected_resources_folder(app)
            popen.assert_called_once_with(["explorer.exe", str(configured.resolve())])
            showinfo.assert_not_called()

    def test_inject_dialog_standalone_import_has_no_host_or_root_dependency(self):
        code = (
            "import sys, tkinter; "
            "import ui.dialogs.inject_dialog; "
            "assert 'misora' not in sys.modules; "
            "assert tkinter._default_root is None"
        )
        result = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_shell_openers_find_bepinex_english_translation_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            text_dir = project / "BepInEx" / "Translation" / "en" / "Text"
            redirected_dir = project / "BepInEx" / "Translation" / "en" / "RedirectedResources"
            text_dir.mkdir(parents=True)
            redirected_dir.mkdir(parents=True)
            app = SimpleNamespace(project_folder=project)

            with (
                mock.patch.object(shell_integration.subprocess, "Popen") as popen,
                mock.patch.object(shell_integration.messagebox, "showinfo") as showinfo,
            ):
                ShellIntegrationMixin.on_open_xuat_text_folder(app)
                ShellIntegrationMixin.on_open_redirected_resources_folder(app)

            self.assertEqual(
                popen.call_args_list,
                [
                    mock.call(["explorer.exe", str(text_dir)]),
                    mock.call(["explorer.exe", str(redirected_dir)]),
                ],
            )
            showinfo.assert_not_called()

    def test_clipboard_failure_uses_safe_api_and_reports_status(self):
        statuses = []
        toasts = []
        app = SimpleNamespace(
            safe_clipboard_set=lambda _value: False,
            lbl_status=SimpleNamespace(config=lambda **kw: statuses.append(kw["text"])),
            show_toast=toasts.append,
        )

        ShellIntegrationMixin._copy_to_clipboard(app, "clipboard payload")

        self.assertEqual(statuses, ["Clipboard copy failed."])
        self.assertTrue(any("failed" in message.lower() for message in toasts))

    def test_clipboard_fallback_catches_tcl_error(self):
        statuses = []
        toasts = []
        app = SimpleNamespace(
            clipboard_clear=mock.Mock(side_effect=shell_integration.tk.TclError("clipboard busy")),
            clipboard_append=mock.Mock(),
            lbl_status=SimpleNamespace(config=lambda **kw: statuses.append(kw["text"])),
            show_toast=toasts.append,
        )

        ShellIntegrationMixin._copy_to_clipboard(app, "fallback payload")

        self.assertEqual(statuses, ["Clipboard copy failed."])
        app.clipboard_append.assert_not_called()
        self.assertTrue(toasts)

    def test_external_editor_prompts_for_dirty_inactive_tab(self):
        target = Path("/tmp/misora-inactive-tab.txt")
        launches = []
        app = SimpleNamespace(
            current_file_path=Path("/tmp/misora-active-tab.txt"),
            is_dirty=False,
            open_documents={target: {"dirty": True}},
            _find_open_doc_key=lambda _path: target,
            logger=SimpleNamespace(info=lambda *_a: None, exception=lambda *_a: None),
        )

        with (
            mock.patch.object(shell_integration.messagebox, "askokcancel", return_value=False) as ask,
            mock.patch.object(shell_integration.subprocess, "Popen", side_effect=lambda *a, **k: launches.append(a)),
        ):
            ShellIntegrationMixin._launch_editor_on_file(app, "editor.exe", target)

        ask.assert_called_once()
        self.assertEqual(launches, [])

    def test_unity3d_association_has_non_windows_guard(self):
        app = SimpleNamespace()
        with (
            mock.patch.object(shell_integration.sys, "platform", "linux"),
            mock.patch.object(shell_integration.messagebox, "showinfo") as showinfo,
            mock.patch.object(shell_integration.messagebox, "showerror") as showerror,
        ):
            ShellIntegrationMixin.on_register_unity3d_association(app)

        showinfo.assert_called_once()
        showerror.assert_not_called()

    def test_unity3d_unregister_preserves_extension_subkeys(self):
        class FakeKey:
            def __init__(self, subkey):
                self.subkey = subkey

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        class FakeRegistry:
            HKEY_CURRENT_USER = object()
            KEY_SET_VALUE = 2

            def __init__(self):
                self.deleted_keys = []
                self.deleted_values = []

            def OpenKey(self, _hive, subkey, *_args):
                return FakeKey(subkey)

            def QueryValueEx(self, key, value_name):
                self.assert_default_value_name(value_name)
                if key.subkey == r"Software\Classes\.unity3d":
                    return "Misora.Unity3dBundle", 1
                raise FileNotFoundError(key.subkey)

            @staticmethod
            def assert_default_value_name(value_name):
                if value_name != "":
                    raise AssertionError(f"Unexpected registry value name: {value_name!r}")

            def DeleteKey(self, _hive, subkey):
                self.deleted_keys.append(subkey)

            def DeleteValue(self, key, value_name):
                self.deleted_values.append((key.subkey, value_name))

        registry = FakeRegistry()
        app = SimpleNamespace(
            show_toast=lambda _message: None,
            logger=SimpleNamespace(exception=lambda *_a: None),
        )

        with (
            mock.patch.object(shell_integration.sys, "platform", "win32"),
            mock.patch.object(shell_integration, "winreg", registry, create=True),
            mock.patch.object(shell_integration.messagebox, "askyesno", return_value=True),
            mock.patch.object(shell_integration.messagebox, "showinfo") as showinfo,
            mock.patch.object(shell_integration.messagebox, "showerror") as showerror,
        ):
            ShellIntegrationMixin.on_register_unity3d_association(app)

        self.assertEqual(
            registry.deleted_keys,
            [
                r"Software\Classes\Misora.Unity3dBundle\shell\open\command",
                r"Software\Classes\Misora.Unity3dBundle\shell\open",
                r"Software\Classes\Misora.Unity3dBundle\shell",
                r"Software\Classes\Misora.Unity3dBundle",
            ],
        )
        self.assertNotIn(r"Software\Classes\.unity3d", registry.deleted_keys)
        self.assertEqual(registry.deleted_values, [(r"Software\Classes\.unity3d", "")])
        showinfo.assert_called_once()
        showerror.assert_not_called()

    def test_dnd_destroyed_guard_and_after_job_tracking(self):
        app = SimpleNamespace(_destroyed=True, _dnd_in_progress=True, winfo_exists=lambda: False)
        ShellIntegrationMixin._handle_dropped_paths(app, [])
        self.assertTrue(app._dnd_in_progress)

        source = (REPO_ROOT / "ui" / "mixins" / "shell_integration.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        mixin = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "ShellIntegrationMixin")
        init_method = next(node for node in mixin.body if isinstance(node, ast.FunctionDef) and node.name == "_init_drag_and_drop")
        tracked_callback = any(
            isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Attribute) and target.attr == "_dnd_after_job" for target in node.targets)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute)
            and node.value.func.attr == "after"
            for node in ast.walk(init_method)
        )
        self.assertTrue(tracked_callback, "DnD callback job ID must be stored on the host")

    def test_custom_font_survives_size_change_and_builtin_selection_is_explicit(self):
        app = SimpleNamespace(
            prefs={
                "dialogue_font_family": "Custom Display",
                "dialogue_font_size": 12,
                "raw_font_size": 10,
                "ui_font_size": 10,
            },
            theme={},
            _apply_theme_and_fonts_live=lambda **_kw: None,
        )
        modal = object.__new__(OptionsSettingsModal)
        modal.app = app
        modal._appearance_vars = {
            "font_family": FakeVar("Custom Display"),
            "dialogue_font_size": FakeVar("14"),
            "raw_font_size": FakeVar("10"),
            "ui_font_size": FakeVar("10"),
        }
        modal._color_vars = {}
        modal._update_preview_sample = lambda: None

        OptionsSettingsModal._apply_appearance(modal, save=False)
        self.assertEqual(app.prefs["dialogue_font_family"], "Custom Display")
        self.assertEqual(app.prefs["dialogue_font_size"], 14)

        modal._appearance_vars["font_family"].set("Global (Nunito Bold)")
        OptionsSettingsModal._apply_appearance(modal, save=False)
        self.assertEqual(app.prefs["dialogue_font_family"], "Global — Nunito Bold")

    @staticmethod
    def _focus_widget():
        state = {"focused": False}
        widget = SimpleNamespace(
            focus_set=lambda: state.__setitem__("focused", True),
            winfo_exists=lambda: True,
            winfo_viewable=lambda: True,
        )
        return widget, state

    def test_hide_search_focuses_active_virtualized_card(self):
        card_text, card_state = self._focus_widget()
        continuous_text, continuous_state = self._focus_widget()
        card = SimpleNamespace(txt_body=card_text)
        app = SimpleNamespace(
            search_frame=SimpleNamespace(pack_forget=lambda: None),
            var_continuous_view=FakeVar(True),
            current_doc=object(),
            current_box_idx=4,
            _as_visible_cards={4: card},
            txt_continuous=continuous_text,
        )

        ChromeMixin._hide_search_bar(app)

        self.assertTrue(card_state["focused"])
        self.assertFalse(continuous_state["focused"])

    def test_hide_search_uses_box0_summary_and_plain_text_widget(self):
        summary, summary_state = self._focus_widget()
        app_dialogue = SimpleNamespace(
            search_frame=SimpleNamespace(pack_forget=lambda: None),
            var_continuous_view=FakeVar(False),
            current_doc=object(),
            is_box0_active=True,
            txt_box0_summary=summary,
        )
        ChromeMixin._hide_search_bar(app_dialogue)
        self.assertTrue(summary_state["focused"])

        plain, plain_state = self._focus_widget()
        app_plain = SimpleNamespace(
            search_frame=SimpleNamespace(pack_forget=lambda: None),
            var_continuous_view=FakeVar(True),
            current_doc=None,
            txt_continuous=plain,
        )
        ChromeMixin._hide_search_bar(app_plain)
        self.assertTrue(plain_state["focused"])

    def test_speaker_focus_restore_clears_suppression_after_focus(self):
        app = SimpleNamespace(_destroyed=False, _suppress_speaker_popup=True)
        entry = SimpleNamespace(
            winfo_exists=lambda: True,
            cget=lambda _key: "normal",
            focus_force=lambda: SpeakerAutocompleteMixin._on_speaker_focus_in(app),
            icursor=lambda _where: None,
        )
        app.entry_speaker = entry
        app._open_speaker_autocomplete = mock.Mock()

        SpeakerAutocompleteMixin._restore_speaker_entry_focus(app)

        self.assertFalse(app._suppress_speaker_popup)
        app._open_speaker_autocomplete.assert_not_called()

    def test_speaker_jump_flushes_pending_edit_before_navigation(self):
        events = []
        doc = SimpleNamespace(boxes=[SimpleNamespace(speaker="A"), SimpleNamespace(speaker="B")])
        app = SimpleNamespace(
            current_doc=doc,
            current_box_idx=0,
            is_box0_active=False,
            _flush_active_widget=lambda: events.append(("flush", app.current_box_idx)),
            _close_speaker_autocomplete=lambda: None,
            _update_views=lambda: events.append(("update", app.current_box_idx)),
            show_toast=lambda _message: None,
        )

        result = SpeakerAutocompleteMixin._jump_to_speaker(app, "B")

        self.assertEqual(result, 1)
        self.assertEqual(events[0], ("flush", 0))
        self.assertEqual(events[1], ("update", 1))

    def test_csif_parser_accepts_indented_metadata_speaker_and_sparse_headers(self):
        script = (
            "  \t@@!title: Chapter 2\n"
            "    @@#1|Kokkoro\n"
            "Hello\n"
            "\t@@#3|_\n"
            "\\@@literal body\n"
        )
        self.assertEqual(sniff_format(script), "csif")
        result = parse(script)

        self.assertEqual(result.metadata.title, "Chapter 2")
        self.assertTrue(result.is_sparse)
        self.assertEqual([block.index for block in result.blocks], [1, 3])
        self.assertEqual(result.blocks[0].speaker, "Kokkoro")
        self.assertEqual(result.blocks[0].text, "Hello")
        self.assertTrue(result.blocks[1].is_narration)
        self.assertEqual(result.blocks[1].text, "@@literal body")

    def test_csif_indented_standard_headers_and_body_escaping_parity(self):
        result = parse(" \t@@Alice\nLine 1\n  @@_\n\\@@literal\n")
        self.assertEqual(len(result.blocks), 2)
        self.assertEqual(result.blocks[0].speaker, "Alice")
        self.assertEqual(result.blocks[0].text, "Line 1")
        self.assertTrue(result.blocks[1].is_narration)
        self.assertEqual(result.blocks[1].text, "@@literal")


class Track5ChromeAndTitleTests(unittest.TestCase):
    def test_non_windows_noop(self):
        from core import win_chrome as chrome
        with mock.patch.object(chrome.sys, "platform", "linux"):
            self.assertFalse(chrome.apply_windows_dark_title_bar(10, True))
            self.assertFalse(chrome.apply_windows_dark_title_bar_to_tk(object(), True))

    def test_win32_attributes_fallback_and_ownership(self):
        import ctypes
        import os
        from core import win_chrome as chrome

        user = mock.Mock()
        user.IsWindow.side_effect = lambda hwnd: hwnd in (10, 20)
        user.GetAncestor.return_value = 20
        user.GetParent.return_value = 0
        def set_pid(hwnd, pointer):
            ctypes.cast(pointer, ctypes.POINTER(ctypes.c_ulong)).contents.value = os.getpid()
            return 1
        user.GetWindowThreadProcessId.side_effect = set_pid
        dwm = mock.Mock()
        with mock.patch.object(chrome.sys, "platform", "win32"), \
             mock.patch.object(chrome, "_user32", user), mock.patch.object(chrome, "_dwmapi", dwm):
            for results, expected in (([0], [20]), ([-1, 0], [20, 19])):
                with self.subTest(expected=expected):
                    dwm.reset_mock()
                    user.SetWindowPos.reset_mock()
                    dwm.DwmSetWindowAttribute.side_effect = results
                    self.assertTrue(chrome.apply_windows_dark_title_bar(10, True))
                    self.assertEqual([call.args[1] for call in dwm.DwmSetWindowAttribute.call_args_list], expected)
                    flag = dwm.DwmSetWindowAttribute.call_args.args[2]
                    self.assertEqual(ctypes.cast(flag, ctypes.POINTER(ctypes.c_int)).contents.value, 1)
                    user.SetWindowPos.assert_called_once_with(20, 0, 0, 0, 0, 0, chrome.SWP_FRAMECHANGED_FLAGS)
            dwm.reset_mock()
            user.GetWindowThreadProcessId.side_effect = lambda hwnd, pointer: (
                setattr(ctypes.cast(pointer, ctypes.POINTER(ctypes.c_ulong)).contents, "value", os.getpid() + 1) or 1
            )
            self.assertFalse(chrome.apply_windows_dark_title_bar(10, True))
            self.assertFalse(chrome.apply_windows_dark_title_bar(99, True))
            dwm.DwmSetWindowAttribute.assert_not_called()

    def test_tk_override_and_state_cache(self):
        from core import win_chrome as chrome
        window = SimpleNamespace(winfo_exists=lambda: True, winfo_id=lambda: 10,
                                 wm_overrideredirect=lambda: True)
        with mock.patch.object(chrome.sys, "platform", "win32"), \
             mock.patch.object(chrome, "resolve_top_level_hwnd", return_value=20), \
             mock.patch.object(chrome, "apply_windows_dark_title_bar", return_value=True) as apply:
            self.assertFalse(chrome.apply_windows_dark_title_bar_to_tk(window, True))
            apply.assert_not_called()
            window.wm_overrideredirect = lambda: False
            self.assertTrue(chrome.apply_windows_dark_title_bar_to_tk(window, True))
            self.assertTrue(chrome.apply_windows_dark_title_bar_to_tk(window, True))
            self.assertTrue(chrome.apply_windows_dark_title_bar_to_tk(window, False))
            self.assertEqual(apply.call_args_list, [mock.call(20, True), mock.call(20, False)])

    def test_window_title_matrix(self):
        import misora
        base = f"Misora: Story Editor v{misora.__version__}"
        app = SimpleNamespace(current_file_path=None, is_dirty=False, current_doc=None)
        title = lambda: misora.MisoraApp._build_window_title(app)
        self.assertEqual(title(), base)
        app.current_file_path = Path("story.txt")
        self.assertEqual(title(), f"story.txt — {base}")
        app.is_dirty = True
        self.assertEqual(title(), f"*story.txt — {base}")
        app.current_doc = SimpleNamespace(get_metadata=lambda: {"title": " Episode\nOne ", "subtitle": " Morning\tArc "})
        self.assertEqual(title(), f"*story.txt — Episode One (Morning Arc) — {base}")
        app.current_doc = SimpleNamespace(get_metadata=lambda: {"title": "X" * 80, "subtitle": ""})
        self.assertEqual(title().split(" — "), ["*story.txt", "X" * 64 + "…", base])
        app.current_doc = SimpleNamespace(get_metadata=lambda: {"subtitle": "Sub"})
        self.assertEqual(title(), f"*story.txt — Sub — {base}")

    def test_aud18a_workspace_from_dict_strict_type_validation(self):
        """AUD-18a: WorkspaceSession.from_dict rejects bool schema_version, non-bool is_box0_active, unhashable view_mode, and normalizes non-str search_scope to 'current' (v1.6.1 PA-06)."""
        from core.workspace import WorkspaceError, WorkspaceSession

        base = {"schema_version": 1, "files": []}
        for bad_patch in (
            {"schema_version": True},
            {"is_box0_active": "false"},
            {"view_mode": ["dialogue"]},
        ):
            payload = dict(base, **bad_patch)
            with self.subTest(bad_patch=bad_patch):
                with self.assertRaises(WorkspaceError):
                    WorkspaceSession.from_dict(payload)
        self.assertEqual(WorkspaceSession.from_dict(dict(base, search_scope={"a": 1})).search_scope, "current")

    def test_aud18b_win32_clipboard_alloc_before_empty_clipboard(self):
        """AUD-18b: GlobalAlloc/GlobalLock failure returns False without opening or emptying the user clipboard."""
        from core import win_clipboard as wc

        user32 = mock.Mock()
        kernel32 = mock.Mock()
        kernel32.GlobalAlloc.return_value = 0
        with mock.patch.object(wc.sys, "platform", "win32"), \
             mock.patch.object(wc, "_user32", user32), \
             mock.patch.object(wc, "_kernel32", kernel32):
            self.assertFalse(wc.win32_clipboard_set("hello", retries=1))
            user32.OpenClipboard.assert_not_called()
            user32.EmptyClipboard.assert_not_called()

        # GlobalLock failure frees hmem without opening clipboard
        user32.reset_mock()
        kernel32.reset_mock()
        kernel32.GlobalAlloc.return_value = 42
        kernel32.GlobalLock.return_value = 0
        with mock.patch.object(wc.sys, "platform", "win32"), \
             mock.patch.object(wc, "_user32", user32), \
             mock.patch.object(wc, "_kernel32", kernel32):
            self.assertFalse(wc.win32_clipboard_set("hello", retries=1))
            kernel32.GlobalFree.assert_called_once_with(42)
            user32.OpenClipboard.assert_not_called()
            user32.EmptyClipboard.assert_not_called()


if __name__ == "__main__":
    unittest.main()
