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


if __name__ == "__main__":
    unittest.main()
