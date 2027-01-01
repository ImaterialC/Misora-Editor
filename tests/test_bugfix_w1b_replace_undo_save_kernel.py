"""Headless behavior regressions for BUGFIX-W1B (Replace / Undo / Save kernels).

These tests deliberately use MisoraApp.__new__ and lightweight stubs. They never
instantiate a Tk root or toplevel widget, so the suite is runnable on a display-less host.
"""
from __future__ import annotations

import ntpath
import queue
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import misora
from core.story_ast import BoxSnapshot, Record, StoryDocument
from core.inject_workflow import (
    OpenDocDescriptor,
    build_inject_plan,
    resolve_default_inject_scope,
    resolve_redirected_resources_dir,
    validate_inject_destination_dir,
)
from core.undo_journal import BoxEditDelta, MasterUndoJournal
from core import bundle_import
from core.bundle_import import build_parse_result_from_document
from core.bundle_io import NoTextAssetBundleError
from core.monobehaviour_io import MonoBehaviourNotFoundError


V2_TWO_SEGMENTS = (
    "#!priconne-story v2\n\n"
    "print\nPecorine\nAlpha Beta\nOther\n\n"
    "print\nPecorine\nBeta Gamma\nOther\n"
)
V2_PASTE_BOXES = V2_TWO_SEGMENTS + "\nprint\nKokkoro\nOriginal two\nOther\n"


class _Value:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class _Text:
    def __init__(self, value=""):
        self.value = value

    def get(self, *_args):
        return self.value

    def winfo_exists(self):
        return True


class TestBugfixW1BReplaceUndoSaveKernel(unittest.TestCase):
    """Seven behavior-focused regressions; no real Tk root or Toplevel."""

    def _make_app(self, root: Path, *, query="old", replacement="new", scope="project"):
        app = misora.MisoraApp.__new__(misora.MisoraApp)
        app.current_file_path = None
        app.current_doc = None
        app.current_box_idx = 0
        app.is_box0_active = False
        app.is_bundle_file = False
        app.is_dirty = False
        app._plain_text_content = ""
        app.open_documents = {}
        app.project_folder = None
        app.bepinex_project_folder = None
        app.xuat_search_roots = []
        app.search_var = _Value(query)
        app.replace_var = _Value(replacement)
        app.scope_var = _Value(scope)
        app.folder_path_var = _Value("")
        app.var_case = _Value(False)
        app.var_regex = _Value(False)
        app.var_ignore_ws = _Value(False)
        app.var_inc_text = _Value(True)
        app.var_inc_bundles = _Value(False)
        app.var_preview_compiled = _Value(False)
        app.var_continuous_view = _Value(False)
        app.var_sync_xuat = _Value(False)
        app._modified_boxes = set()
        app._modified_box_uids = set()
        app._locked_box_uids = set()
        app._original_jp_by_uid = {}
        app.undo_journal = MasterUndoJournal()
        app._saved_state_checkpoints = {}
        app.sync_manager = None
        app.search_engine = None
        app.mtl_config = None
        app._card_widgets = {}
        app.txt_dialogue = None
        app._test_bypass_dialogs = True
        app.logger = Mock()
        app.lbl_status = Mock()
        app.set_status = Mock()
        app.show_toast = Mock()
        app._flush_quick_edit_session = Mock()
        app._save_active_document_state = Mock()
        app._get_backup_dir = Mock(return_value=root / "backups")
        app._dirty_state_changed = Mock()
        app._update_views = Mock()
        app._sync_clean_view_to_current_box = Mock()
        app._sync_edit_menu_states = Mock()
        app._evaluate_checkpoints_for_op = Mock()
        app._commit_widget_edit = Mock()
        app._confirm_closed_files_for_op = Mock(return_value=True)
        app._mark_document_dirty = Mock()
        app._get_active_text_widget = Mock(return_value=None)
        app.is_box_locked = Mock(return_value=False)
        app._record_saved_checkpoint = Mock()
        app._prune_document_caches = Mock()
        app._resync_box_indices_from_uids = Mock()
        app._snapshot_and_remap_doc_metadata = Mock(
            side_effect=lambda old_doc, _entry, new_doc, **_kwargs: (
                True,
                set(),
                {misora._get_box_uid(b): b.clean_text for b in new_doc.boxes if misora._get_box_uid(b) is not None},
                set(),
                "",
            )
        )
        return app

    def _replace_all_dialogs(self):
        return (
            patch.object(misora.messagebox, "askyesno", return_value=True),
            patch.object(misora.messagebox, "showinfo"),
            patch.object(misora.messagebox, "showerror"),
        )

    def test_bundle_paste_targets_zero_preserves_locks_segments_and_single_history_step(self):
        from core.script_codec import DialogueBlock, ParseResult
        with tempfile.TemporaryDirectory() as td:
            app = self._make_app(Path(td))
            app.current_file_path = Path(td) / "story.txt"
            app.current_doc = StoryDocument.from_v2_text(V2_PASTE_BOXES)
            app.current_box_idx = 1
            app.undo_journal.set_active_file(str(app.current_file_path))
            app.is_box_locked = lambda idx: idx == 1
            app._is_glossary_armed = Mock(return_value=True)
            app._ensure_delta_target_active = Mock(return_value=True)
            app._should_sync_clean_view_after_history = Mock(return_value=False)
            app._after_undo_redo_jump = Mock(return_value="")
            app._original_jp_by_uid = {misora._get_box_uid(b): b.clean_text for b in app.current_doc.boxes}
            originals = dict(app._original_jp_by_uid)
            before = app.current_doc.to_v2_text()
            incoming = ParseResult(blocks=[
                DialogueBlock("Pecorine", "FirstSecond", seg_texts=("First", "Second")),
                DialogueBlock("Other", "Locked"),
                DialogueBlock("Extra", "Excess"),
            ], format="unity3d")
            with patch.object(app, "_has_active_glossary_session", side_effect=AssertionError("unexpected prompt")):
                self.assertTrue(app._show_paste_preview_and_apply(
                    parsed_result=incoming, start_box_index=0, _force_ordinary=True, confirm=False))
            self.assertEqual([s.text for s in app.current_doc.boxes[0].segs], ["First", "Second"])
            self.assertEqual(app.current_doc.boxes[1].clean_text, "Original two")
            self.assertEqual(app._original_jp_by_uid, originals)
            after = app.current_doc.to_v2_text()
            self.assertEqual(app.undo_journal.undo_depth, 1)
            app.on_undo()
            self.assertEqual(app.current_doc.to_v2_text(), before)
            app.on_redo()
            self.assertEqual(app.current_doc.to_v2_text(), after)
            self.assertEqual(app._original_jp_by_uid, originals)

    def test_bundle_paste_short_source_flattening_and_placeholder_guard(self):
        from core.script_codec import DialogueBlock, ParseResult
        with tempfile.TemporaryDirectory() as td:
            for wrap, segments in ((False, ("one", "two", "three")), (True, ("one", "two"))):
                with self.subTest(wrap=wrap):
                    app = self._make_app(Path(td))
                    app.current_file_path = Path(td) / "story.txt"
                    app.current_doc = StoryDocument.from_v2_text(V2_PASTE_BOXES)
                    app.undo_journal.set_active_file(str(app.current_file_path))
                    app._is_glossary_armed = Mock(return_value=True)
                    app._get_word_wrap_params = Mock(return_value=(lambda s: len(s), 100))
                    app._measure_dialogue_metrics = Mock(return_value={"has_line_overflow": False})
                    untouched = app.current_doc.boxes[1].clean_text
                    incoming = ParseResult(blocks=[DialogueBlock("Pecorine", "onetwo", seg_texts=segments)], format="unity3d")
                    with patch.object(misora, "wrap_text", return_value=SimpleNamespace(wrapped_text="onetwo")):
                        self.assertTrue(app._show_paste_preview_and_apply(
                            parsed_result=incoming, start_box_index=0, _force_ordinary=True,
                            auto_word_wrap=wrap, confirm=False))
                    self.assertEqual(app.current_doc.boxes[0].clean_text, "onetwo")
                    self.assertNotEqual([s.text for s in app.current_doc.boxes[0].segs], ["one", "two"])
                    self.assertEqual(app.current_doc.boxes[1].clean_text, untouched)
            for field in ("body", "speaker", "segment"):
                with self.subTest(field=field):
                    app = self._make_app(Path(td))
                    app.current_doc = StoryDocument.from_v2_text(V2_TWO_SEGMENTS)
                    app._is_glossary_armed = Mock(return_value=True)
                    block = DialogueBlock("[[G_F_0001]]" if field == "speaker" else "A",
                                          "[[G_F_0001]]" if field == "body" else "safe",
                                          seg_texts=("[[G_F_0001]]", "safe") if field == "segment" else None)
                    before = app.current_doc.to_v2_text()
                    with patch.object(misora.messagebox, "showerror") as error:
                        self.assertFalse(app._show_paste_preview_and_apply(
                            parsed_result=ParseResult(blocks=[block]), start_box_index=0,
                            _force_ordinary=True, confirm=False))
                    error.assert_called_once()
                    self.assertEqual(app.current_doc.to_v2_text(), before)

    def test_import_rejects_cross_kind_before_apply(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "bundle.unity3d"
            path.write_bytes(b"x")
            app = self._make_app(Path(td))
            app.current_doc = StoryDocument.from_v2_text(V2_TWO_SEGMENTS)
            app._show_paste_preview_and_apply = Mock()
            for active, incoming in (("story", "lipsync_others"), ("story", "movie_subtitle"),
                                     ("lipsync_others", "story"), ("movie_subtitle", "story")):
                with self.subTest(active=active, incoming=incoming), \
                     patch.object(app, "_is_lipsync_doc", return_value=active == "lipsync_others"), \
                     patch.object(bundle_import, "extract_bundle_import_payload",
                                  return_value=SimpleNamespace(bundle_kind=incoming)), \
                     patch.object(misora, "extract_bundle_import_payload",
                                  return_value=SimpleNamespace(bundle_kind=incoming)), \
                     patch.object(misora.messagebox, "showerror") as error:
                    app.subtitle_session = object() if active == "movie_subtitle" else None
                    self.assertFalse(app.on_import_from_unity3d(path, confirm=False))
                    self.assertEqual(error.call_args.args[0], "Bundle Type Mismatch")
                    app._show_paste_preview_and_apply.assert_not_called()

    def test_bundle_import_projection_preserves_literal_headers_and_segments(self):
        doc = SimpleNamespace(
            supports_speaker_edit=True, has_metadata=lambda: False,
            boxes=[SimpleNamespace(speaker="#Lead", kind="dialogue", clean_text="  @@hello\nbody",
                                   segs=[SimpleNamespace(text="  @@hello"), SimpleNamespace(text="body")]),
                   SimpleNamespace(speaker="!Title", kind="dialogue", clean_text="Title", segs=[])],
        )
        parsed = build_parse_result_from_document(doc)
        self.assertEqual([b.speaker for b in parsed.blocks], ["#Lead", "!Title"])
        self.assertEqual(parsed.blocks[0].text, "  @@hello\nbody")
        self.assertEqual(parsed.blocks[0].seg_texts, ("  @@hello", "body"))
        no_speaker = SimpleNamespace(supports_speaker_edit=False, boxes=[doc.boxes[0]], has_metadata=lambda: False)
        self.assertIsNone(build_parse_result_from_document(no_speaker).blocks[0].seg_texts)

    def test_bundle_import_disposes_env_for_each_kind_on_success_and_failure(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "bundle.unity3d"; path.write_bytes(b"x")
            doc = SimpleNamespace(boxes=[], supports_speaker_edit=True, has_metadata=lambda: False)
            class Loaded:
                asset_name = "movie"
                doc = SimpleNamespace(rows=[])
                def __enter__(self): return self
                def __exit__(self, *_args): return False
            for fail in (False, True):
                for kind in ("story", "lipsync_others"):
                    env = object()
                    loader = Mock(return_value=(doc, env, None, "asset", None) if kind == "lipsync_others"
                                                else (doc, env, None, "asset"))
                    story = Mock(side_effect=NoTextAssetBundleError("no story")) if kind == "lipsync_others" else loader
                    lip = loader if kind == "lipsync_others" else Mock(side_effect=AssertionError("unexpected"))
                    with patch.object(bundle_import, "load_bundle_story", story), \
                         patch.object(bundle_import, "load_bundle_lipsync_with_fingerprint", lip), \
                         patch.object(bundle_import, "dispose_unity_env") as dispose, \
                         patch.object(bundle_import, "build_parse_result_from_document", side_effect=RuntimeError("bad") if fail else None):
                        if not fail:
                            bundle_import.build_parse_result_from_document.side_effect = lambda *_a, **_k: bundle_import.ParseResult([], bundle_import.MetadataBlock(), False, "unity3d", [])
                        if fail:
                            with self.assertRaises(RuntimeError): bundle_import.extract_bundle_import_payload(path)
                        else:
                            bundle_import.extract_bundle_import_payload(path)
                        dispose.assert_called_once_with(env)
            for fail in (False, True):
                with patch.object(bundle_import, "load_bundle_story", side_effect=NoTextAssetBundleError("no story")), \
                     patch.object(bundle_import, "load_bundle_lipsync_with_fingerprint", side_effect=MonoBehaviourNotFoundError("no lip")), \
                     patch.object(bundle_import, "opened_subtitle", return_value=Loaded()):
                    if fail:
                        with patch.object(bundle_import, "opened_subtitle", side_effect=RuntimeError("bad")), self.assertRaises(RuntimeError):
                            bundle_import.extract_bundle_import_payload(path)
                    else:
                        self.assertEqual(bundle_import.extract_bundle_import_payload(path).bundle_kind, "movie_subtitle")

    def test_08_redirected_resources_resolution_layouts_priority_and_validation(self):
        with tempfile.TemporaryDirectory(prefix="misora_inject_layouts_") as td:
            root = Path(td)
            layouts = (
                ("direct", root, root / "RedirectedResources"),
                ("src_bepinex", root / "src" / "BepInEx" / "Translation" / "en", root / "src" / "BepInEx" / "Translation" / "en" / "RedirectedResources"),
                ("bepinex", root / "BepInEx" / "Translation" / "en", root / "BepInEx" / "Translation" / "en" / "RedirectedResources"),
                ("translation", root / "Translation" / "en", root / "Translation" / "en" / "RedirectedResources"),
                ("en", root / "en", root / "en" / "RedirectedResources"),
                ("text_sibling", root / "Translation" / "en" / "Text", root / "Translation" / "en" / "RedirectedResources"),
                ("userdata", root, root / "UserData" / "RedirectedResources"),
                ("mods", root, root / "Mods" / "RedirectedResources"),
            )
            for label, probe, dest in layouts:
                with self.subTest(layout=label):
                    layout_root = root / label
                    probe = layout_root / probe.relative_to(root)
                    dest = layout_root / dest.relative_to(root)
                    dest.mkdir(parents=True, exist_ok=True)
                    resolved = resolve_redirected_resources_dir(project_folder=probe)
                    self.assertEqual(resolved.path, dest)
                    self.assertEqual(resolved.source, "game_folder")

            custom = root / "explicit destination"
            chosen = root / "Mods" / "RedirectedResources"
            configured = resolve_redirected_resources_dir(
                configured_dest=custom,
                project_folder=root / "Mods",
            )
            self.assertEqual(configured.path, custom.resolve())
            self.assertEqual(configured.source, "configured")
            self.assertFalse(configured.exists)
            self.assertEqual(resolve_redirected_resources_dir().source, "unset")

            self.assertEqual(validate_inject_destination_dir("relative/path")[0], None)
            self.assertEqual(validate_inject_destination_dir(root / "bad" / ".." / "path")[0], None)
            self.assertEqual(validate_inject_destination_dir(str(root) + "\x00bad")[0], None)
            file_path = root / "not-a-folder"
            file_path.write_text("x", encoding="utf-8")
            self.assertEqual(validate_inject_destination_dir(file_path)[0], None)

    def test_09_inject_plan_scope_defaults_collisions_and_text_safeguard(self):
        with tempfile.TemporaryDirectory(prefix="misora_inject_plan_") as td:
            root = Path(td)
            dest = root / "RedirectedResources"
            dest.mkdir()
            bundle_a = root / "a" / "story.unity3d"
            bundle_b = root / "b" / "story.unity3d"
            text = root / "dialogue.v2.txt"
            dirty_bundle = OpenDocDescriptor(bundle_a, True, "story", True, False)
            clean_bundle = OpenDocDescriptor(bundle_b, True, "story", False, True)
            text_doc = OpenDocDescriptor(text, False, "v2_text", True, True)

            self.assertEqual(resolve_default_inject_scope([dirty_bundle, clean_bundle]), "all_dirty")
            dirty_active = OpenDocDescriptor(bundle_a, True, "story", True, True)
            dirty_sibling = OpenDocDescriptor(bundle_b, True, "story", True, False)
            self.assertEqual(resolve_default_inject_scope([dirty_active, dirty_sibling]), "current")
            current = build_inject_plan([dirty_active, dirty_sibling], scope="current", mode="destination", dest_dir=dest)
            self.assertEqual(len(current.targets), 1)
            self.assertEqual(current.other_dirty_count, 1)
            all_dirty = build_inject_plan([dirty_bundle, clean_bundle], scope="all_dirty", mode="in_place", dest_dir=None)
            self.assertEqual([t.source_path for t in all_dirty.targets], [bundle_a])
            self.assertEqual([d.path for d in all_dirty.skipped_clean], [bundle_b])

            collision = build_inject_plan([dirty_active, dirty_sibling], scope="all_dirty", mode="destination", dest_dir=dest)
            self.assertFalse(collision.can_execute)
            self.assertEqual(len(collision.collisions), 1)
            forced = build_inject_plan([text_doc], scope="current", mode="destination", dest_dir=dest)
            self.assertTrue(forced.can_execute)
            self.assertTrue(forced.targets[0].forced_in_place)
            self.assertTrue(forced.targets[0].same_as_source)
            self.assertEqual(forced.targets[0].status_label, "Text -> In-place")

    def test_10_destination_inject_preserves_source_and_tracks_destination_backup_and_hash(self):
        with tempfile.TemporaryDirectory(prefix="misora_inject_write_") as td:
            root = Path(td)
            source = root / "storydata_1001.unity3d"
            source.write_bytes(b"raw source bytes")
            destination_dir = root / "RedirectedResources"
            destination_dir.mkdir()
            destination = destination_dir / source.name
            destination.write_bytes(b"previous destination")
            doc = StoryDocument([])
            entry = {
                "doc": doc,
                "env": object(),
                "obj": object(),
                "is_bundle": True,
                "dirty": True,
                "source_fingerprint": "source-fingerprint-before",
                "stale_disk_diverged": True,
                "modified_box_uids": set(),
            }
            app = misora.MisoraApp.__new__(misora.MisoraApp)
            app.current_file_path = None
            app.open_documents = {source.resolve(): entry}
            app.is_bundle_file = False
            app.is_dirty = True
            app._modified_boxes = set()
            app._modified_box_uids = set()
            app.var_sync_xuat = _Value(False)
            app.xuat_search_roots = []
            app.undo_journal = MasterUndoJournal()
            app.search_engine = None
            app.logger = Mock()
            app._get_backup_dir = Mock(return_value=root / "backups")
            app._find_open_doc_key = misora.MisoraApp._find_open_doc_key.__get__(app)
            app._guard_save_story_xu003 = Mock(return_value=True)
            app._record_saved_checkpoint = Mock()
            app._save_bundle_for_doc = Mock(side_effect=lambda _e, _o, _d, path, **_kw: (Path(path).write_bytes(b"patched destination") or 23))
            app._get_artificial_box_registry_path = Mock(return_value=root / "registry.json")

            with (
                patch.object(misora, "compute_file_fingerprint", return_value=SimpleNamespace(sha256="destination-sha256")) as fingerprint,
                patch.object(misora, "save_artificial_box_registry_entry") as registry,
            ):
                ok, message = app._inject_document_entry(source, dest_path=destination, is_active=False)

            self.assertTrue(ok, message)
            self.assertEqual(source.read_bytes(), b"raw source bytes")
            self.assertEqual(destination.read_bytes(), b"patched destination")
            self.assertEqual(entry["source_fingerprint"], "source-fingerprint-before")
            self.assertTrue(entry["stale_disk_diverged"])
            self.assertFalse(entry["dirty"])
            self.assertEqual(entry["last_injected_path"], destination)
            backups = list((root / "backups").glob("*.bak_*.unity3d"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_bytes(), b"previous destination")
            fingerprint.assert_called_once_with(destination)
            registry.assert_called_once_with(
                root / "registry.json", "destination-sha256", doc,
                source_path=str(destination), is_bundle=True,
            )

    def test_11_xu003_guard_blocks_destination_before_writer(self):
        with tempfile.TemporaryDirectory(prefix="misora_inject_xu003_") as td:
            root = Path(td)
            source = root / "story.unity3d"
            source.write_bytes(b"source")
            destination = root / "RedirectedResources" / source.name
            doc = StoryDocument([])
            app = misora.MisoraApp.__new__(misora.MisoraApp)
            app.current_file_path = None
            app.open_documents = {source.resolve(): {"doc": doc, "is_bundle": True}}
            app._find_open_doc_key = misora.MisoraApp._find_open_doc_key.__get__(app)
            app._guard_save_story_xu003 = Mock(return_value=False)
            app._get_backup_dir = Mock(return_value=root / "backups")
            app._save_bundle_for_doc = Mock()
            app.logger = Mock()
            ok, reason = app._inject_document_entry(source, dest_path=destination, is_active=False)
            self.assertFalse(ok)
            self.assertIn("XU003", reason)
            app._save_bundle_for_doc.assert_not_called()
            self.assertFalse(destination.exists())
            self.assertEqual(source.read_bytes(), b"source")


    def test_01_replace_all_project_scope_uses_resolved_roots_and_skips_plugins_config(self):
        with tempfile.TemporaryDirectory(prefix="misora_w1b_project_") as td:
            root = Path(td)
            base = root / "BepInEx" / "Translation" / "en"
            text_root = base / "Text"
            redirected_root = base / "RedirectedResources"
            plugins_root = root / "BepInEx" / "plugins"
            config_root = root / "BepInEx" / "config"
            for directory in (text_root, redirected_root, plugins_root, config_root):
                directory.mkdir(parents=True, exist_ok=True)

            text_file = text_root / "story.txt"
            redirected_file = redirected_root / "resource.txt"
            plugin_file = plugins_root / "plugin.txt"
            config_file = config_root / "config.txt"
            backup_file = text_root / "story.bak_20261205.txt"
            missing_file = text_root / "story.missing.txt"
            for path in (text_file, redirected_file, plugin_file, config_file, backup_file, missing_file):
                path.write_text("old text\n", encoding="utf-8")

            app = self._make_app(root)
            app.project_folder = root
            app._get_backup_dir.return_value.mkdir(parents=True, exist_ok=True)
            original_resolver = app._resolve_project_search_roots
            app._resolve_project_search_roots = Mock(wraps=original_resolver)

            with patch.object(misora.messagebox, "askyesno", return_value=True), patch.object(
                misora.messagebox, "showinfo"
            ), patch.object(misora.messagebox, "showerror"):
                app.on_replace_all()

            app._resolve_project_search_roots.assert_called_once_with(root)
            self.assertIn(text_root.resolve(), [Path(p).resolve() for p in original_resolver(root)])
            self.assertIn(redirected_root.resolve(), [Path(p).resolve() for p in original_resolver(root)])
            self.assertEqual(text_file.read_text(encoding="utf-8"), "new text\n")
            self.assertEqual(redirected_file.read_text(encoding="utf-8"), "new text\n")
            self.assertEqual(plugin_file.read_text(encoding="utf-8"), "old text\n")
            self.assertEqual(config_file.read_text(encoding="utf-8"), "old text\n")
            self.assertEqual(backup_file.read_text(encoding="utf-8"), "old text\n")
            self.assertEqual(missing_file.read_text(encoding="utf-8"), "old text\n")

    def test_02_replace_all_open_v2_script_reparses_doc_and_preserves_dirty_on_parse_failure(self):
        with tempfile.TemporaryDirectory(prefix="misora_w1b_v2_") as td:
            root = Path(td)
            file_path = root / "chapter.v2.txt"
            file_path.write_text(V2_TWO_SEGMENTS, encoding="utf-8")
            old_doc = StoryDocument.from_v2_text(V2_TWO_SEGMENTS)
            app = self._make_app(root, query="Beta", replacement="new")
            app.project_folder = root
            app.current_file_path = file_path
            app.current_doc = old_doc
            app.undo_journal.set_active_file(str(file_path))
            entry = {
                "doc": old_doc,
                "plain_text": "",
                "dirty": False,
                "stale_disk_diverged": False,
                "locked_box_uids": set(),
                "original_jp_by_uid": {},
                "modified_box_uids": set(),
            }
            app.open_documents = {file_path.resolve(): entry}
            app.is_dirty = False

            with patch.object(misora.messagebox, "askyesno", return_value=True), patch.object(
                misora.messagebox, "showinfo"
            ), patch.object(misora.messagebox, "showerror"):
                app.on_replace_all()

            self.assertIsNot(entry["doc"], old_doc)
            self.assertIs(app.current_doc, entry["doc"])
            self.assertIn("Alpha new", app.current_doc.boxes[0].clean_text)
            self.assertEqual(file_path.read_text(encoding="utf-8"), app.current_doc.to_v2_text())
            self.assertFalse(entry["dirty"])
            self.assertFalse(entry["stale_disk_diverged"])
            self.assertFalse(app.is_dirty)
            app._record_saved_checkpoint.assert_called()
            self.assertTrue(any(call.args[1] is not None for call in app._record_saved_checkpoint.call_args_list))

            # A v2 parse failure must retain the pre-existing dirty state and mark the cache divergent.
            file_path.write_text(V2_TWO_SEGMENTS, encoding="utf-8")
            failed_doc = StoryDocument.from_v2_text(V2_TWO_SEGMENTS)
            entry.update({"doc": failed_doc, "dirty": True, "stale_disk_diverged": False})
            app.current_doc = failed_doc
            app.is_dirty = True
            app.undo_journal = MasterUndoJournal()
            app.undo_journal.set_active_file(str(file_path))
            with patch.object(misora.StoryDocument, "from_v2_text", side_effect=ValueError("bad v2 payload")), patch.object(
                misora.messagebox, "askyesno", return_value=True
            ), patch.object(misora.messagebox, "showinfo"), patch.object(misora.messagebox, "showerror"):
                app.on_replace_all()
            self.assertTrue(entry["stale_disk_diverged"])
            self.assertTrue(entry["dirty"])
            self.assertTrue(app.is_dirty)

    def test_03_replace_next_guards_box0_active_without_mutating_dialogue_box(self):
        with tempfile.TemporaryDirectory(prefix="misora_w1b_box0_") as td:
            app = self._make_app(Path(td), query="Alpha", replacement="Changed", scope="current")
            app.current_file_path = Path(td) / "story.txt"
            app.current_doc = StoryDocument.from_v2_text(V2_TWO_SEGMENTS)
            before = app.current_doc.to_v2_text()
            app.is_box0_active = True
            app.on_replace_next()
            self.assertEqual(app.current_doc.to_v2_text(), before)
            app.show_toast.assert_called_once()
            self.assertIn("Box 0 metadata", app.show_toast.call_args.args[0])
            app.set_status.assert_called_once()

    def test_04_replace_next_preserves_multisegment_boundaries_and_records_uid(self):
        with tempfile.TemporaryDirectory(prefix="misora_w1b_segments_") as td:
            app = self._make_app(Path(td), query="Beta", replacement="Zeta", scope="current")
            app.current_file_path = Path(td) / "story.txt"
            app.current_doc = StoryDocument.from_v2_text(V2_TWO_SEGMENTS)
            app.undo_journal.set_active_file(str(app.current_file_path))
            box_uid = misora._get_box_uid(app.current_doc.boxes[0])
            app.on_replace_next()
            self.assertEqual(len(app.current_doc.boxes[0].segs), 2)
            self.assertEqual([misora.game_to_xuat(s.text) for s in app.current_doc.boxes[0].segs], ["Alpha Zeta", "Beta Gamma"])
            operation = app.undo_journal._get_state(str(app.current_file_path)).undo_stack[-1]
            delta = operation.deltas[0]
            self.assertIsInstance(delta, BoxEditDelta)
            self.assertEqual(delta.old_seg_texts, ["Alpha Beta", "Beta Gamma"])
            self.assertEqual(delta.new_seg_texts, ["Alpha Zeta", "Beta Gamma"])
            self.assertEqual(delta.new_text, "Alpha ZetaBeta Gamma")
            self.assertEqual(box_uid, delta.box_uid)
            self.assertIn(box_uid, app._modified_box_uids)

            # A query that exists only in the flattened text must not flatten the
            # AST or destroy its pause boundary when no individual segment matches.
            app = self._make_app(Path(td), query="BetaBeta", replacement="Joined", scope="current")
            app.current_file_path = Path(td) / "cross-boundary.txt"
            app.current_doc = StoryDocument.from_v2_text(V2_TWO_SEGMENTS)
            before = app.current_doc.to_v2_text()
            app.on_replace_next()
            self.assertEqual(app.current_doc.to_v2_text(), before)
            self.assertEqual(len(app.current_doc.boxes[0].segs), 2)
            self.assertTrue(
                any("pause boundaries were preserved" in str(call) for call in app.show_toast.call_args_list)
            )

    def _make_atomic_undo_app(self, root: Path, *, redo=False):
        app = self._make_app(root)
        app.current_file_path = root / "undo.txt"
        app.undo_journal.set_active_file(str(app.current_file_path))
        app.undo_journal.begin_batch("two-delta operation", file_path=str(app.current_file_path))
        # Undo traverses in reverse; redo traverses forward. Arrange the pair so the
        # first attempted delta succeeds in either direction.
        if redo:
            app.undo_journal.record("first")
            app.undo_journal.record("second")
        else:
            app.undo_journal.record("second")
            app.undo_journal.record("first")
        app.undo_journal.end_batch()
        if redo:
            op = app.undo_journal.pop_undo(str(app.current_file_path))
            self.assertIsNotNone(op)
        return app

    def test_05_on_undo_and_on_redo_rollback_atomic_on_mid_batch_false_or_exception(self):
        with tempfile.TemporaryDirectory(prefix="misora_w1b_undo_") as td:
            root = Path(td)
            for action in ("undo", "redo"):
                for failure in ("false", "exception"):
                    with self.subTest(action=action, failure=failure):
                        app = self._make_atomic_undo_app(root, redo=(action == "redo"))
                        state = {"first": 0 if action == "redo" else 1}
                        calls = []

                        def apply(delta, reverse=False, refresh_ui=True):
                            calls.append((delta, reverse, refresh_ui))
                            if delta == "first":
                                state["first"] = 0 if reverse else 1
                                return True
                            if failure == "false":
                                return False
                            raise RuntimeError("second delta failed")

                        app._apply_delta = apply
                        restore = app._restore_failed_undo_op = Mock(wraps=app._restore_failed_undo_op)
                        getattr(app, "on_redo" if action == "redo" else "on_undo")()
                        self.assertEqual(state["first"], 0 if action == "redo" else 1)
                        self.assertEqual(calls[-1], ("first", action == "redo", False))
                        restore.assert_called_once()
                        journal_state = app.undo_journal._get_state(str(app.current_file_path))
                        if action == "redo":
                            self.assertEqual(journal_state.redo_stack[-1].label, "two-delta operation")
                        else:
                            self.assertEqual(journal_state.undo_stack[-1].label, "two-delta operation")

            for action in ("undo", "redo"):
                with self.subTest(action=action, rollback="fails"):
                    app = self._make_atomic_undo_app(root, redo=(action == "redo"))
                    state = {"first": 0 if action == "redo" else 1}
                    calls = []

                    def apply_with_failed_rollback(delta, reverse=False, refresh_ui=True):
                        calls.append((delta, reverse, refresh_ui))
                        if delta == "first":
                            if reverse == (action == "redo"):
                                return False
                            state["first"] = 0 if reverse else 1
                            return True
                        return False

                    app._apply_delta = apply_with_failed_rollback
                    restore = app._restore_failed_undo_op = Mock(wraps=app._restore_failed_undo_op)
                    getattr(app, "on_redo" if action == "redo" else "on_undo")()
                    restore.assert_not_called()
                    journal_state = app.undo_journal._get_state(str(app.current_file_path))
                    # Wave 4 (S04-B21): incomplete compensation quarantines the half-applied
                    # op off both stacks and invalidates saved_revision until reconciliation.
                    self.assertEqual(journal_state.undo_stack, [])
                    self.assertEqual(journal_state.redo_stack, [])
                    self.assertEqual([o.label for o in journal_state.quarantined_ops], ["two-delta operation"])
                    self.assertIsNone(journal_state.saved_revision)
                    self.assertFalse(app.undo_journal.is_clean(str(app.current_file_path)))
                    self.assertIn("rollback failed", app.set_status.call_args.args[0].lower())

    def test_06_on_save_uses_canonical_matched_key_for_case_variant_open_documents(self):
        with tempfile.TemporaryDirectory(prefix="misora_w1b_save_") as td:
            root = Path(td)
            file_path = root / "story.txt"
            file_path.write_bytes(b"old")
            stored_key = Path(str(file_path).upper())
            entry = {
                "doc": None,
                "encoding": "utf-8",
                "has_bom": True,
                "newline": "\r\n",
                "dirty": True,
                "plain_text": "old",
            }
            app = self._make_app(root)
            app.current_file_path = file_path
            app.current_doc = None
            app.is_bundle_file = False
            app.open_documents = {stored_key: entry}
            app._find_open_doc_key = Mock(return_value=stored_key)
            app._get_backup_dir.return_value = None
            app._handle_stale_disk_diverged_before_save = Mock(return_value=(True, False))
            app.txt_dialogue = _Text("alpha\nbeta")
            app.txt_continuous = _Text("")
            app.var_continuous_view = _Value(False)
            app.var_preview_compiled = _Value(False)
            app.on_save()
            self.assertFalse(entry["dirty"])
            self.assertEqual(entry["plain_text"], "alpha\nbeta")
            self.assertTrue(file_path.read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertEqual(file_path.read_bytes()[3:].decode("utf-8"), "alpha\r\nbeta")
            app._find_open_doc_key.assert_called_once()

    def test_07_modified_box_uids_updated_on_mtl_apply_and_undo_box_edit_delta(self):
        with tempfile.TemporaryDirectory(prefix="misora_w1b_uid_") as td:
            root = Path(td)
            file_path = root / "story.txt"

            # Undo delta mutation registers the stable UID, even if no UID cache existed yet.
            app = self._make_app(root)
            app.current_file_path = file_path
            app.current_doc = StoryDocument.from_v2_text(V2_TWO_SEGMENTS)
            uid = misora._get_box_uid(app.current_doc.boxes[0])
            delta = BoxEditDelta(0, "Pecorine", "Pecorine", "Alpha BetaBeta Gamma", "Updated", str(file_path), uid)
            app._ensure_delta_target_active = Mock(return_value=True)
            app._modified_box_uids = set()
            self.assertTrue(app._apply_delta(delta, refresh_ui=False))
            self.assertIn(uid, app._modified_box_uids)

            # MTL drawer card apply.
            app = self._make_app(root)
            app.current_file_path = file_path
            app.current_doc = StoryDocument.from_v2_text(V2_TWO_SEGMENTS)
            uid = misora._get_box_uid(app.current_doc.boxes[0])
            app._get_mtl_drawer_active_box = Mock(return_value=(0, app.current_doc.boxes[0]))
            app._mtl_drawer_cards = {"Engine": {"scratchpad": _Text("Card translation")}}
            app._on_mtl_drawer_apply_engine("Engine")
            self.assertIn(uid, app._modified_box_uids)

            # MTL All Script Apply Selected.
            app = self._make_app(root)
            app.current_file_path = file_path
            app.current_doc = StoryDocument.from_v2_text(V2_TWO_SEGMENTS)
            uid = misora._get_box_uid(app.current_doc.boxes[0])
            app._mtl_all_selected_uid = uid
            app._find_box_index_by_uid = Mock(return_value=(0, app.current_doc.boxes[0]))
            app._flush_mtl_all_scratchpad = Mock()
            app.txt_mtl_all_scratchpad = _Text("Selected translation")
            self.assertTrue(app._on_mtl_all_script_apply_selected())
            self.assertIn(uid, app._modified_box_uids)

            # MTL All Script Apply All.
            app = self._make_app(root)
            app.current_file_path = file_path
            app.current_doc = StoryDocument.from_v2_text(V2_TWO_SEGMENTS)
            uid = misora._get_box_uid(app.current_doc.boxes[0])
            app.var_mtl_all_engine = _Value("Engine")
            app._mtl_all_statuses = {}
            app._mtl_all_results = {app._mtl_all_ctx_key(uid, "Engine"): "Batch translation"}
            app._mtl_drawer_cache = {}
            app._find_box_index_by_uid = Mock(return_value=(0, app.current_doc.boxes[0]))
            app._flush_mtl_all_scratchpad = Mock()
            self.assertEqual(app._on_mtl_all_script_apply_all(), 1)
            self.assertIn(uid, app._modified_box_uids)

            # Async MTL queue completion also tracks the same stable UID.
            app = self._make_app(root)
            app.current_file_path = file_path
            app.current_doc = StoryDocument.from_v2_text(V2_TWO_SEGMENTS)
            uid = misora._get_box_uid(app.current_doc.boxes[0])
            app.winfo_exists = Mock(return_value=True)
            app._mtl_queue = queue.Queue()
            app._mtl_pending = 1
            app._mtl_poll_job = None
            app._destroyed = False
            app._latest_applied_mtl_seq = {}
            app.is_box_locked = Mock(return_value=False)
            req_meta = (str(file_path), id(app.current_doc), uid, misora._hash_mtl_source(app.current_doc.boxes[0].clean_text), 1)
            app._mtl_queue.put(("box_success", req_meta, "Queued translation", "Engine"))
            app._poll_mtl_queue()
            self.assertIn(uid, app._modified_box_uids)

    def test_12_aud06_undo_batch_single_file_ownership_and_exception_discard(self):
        """AUD-06: Single-file batch rejects cross-file deltas and discards partial deltas on exception."""
        from core.undo_journal import MasterUndoJournal

        j = MasterUndoJournal()
        j.set_active_file("a.txt")

        with self.assertRaises(ValueError):
            with j.batch("Mixed", file_path="a.txt"):
                j.record(BoxEditDelta(0, "P", "P", "old", "new", file_path="a.txt"))
                j.record(BoxEditDelta(0, "P", "P", "old", "new", file_path="b.txt"))
        self.assertEqual(j.get_undo_depth("a.txt"), 0)
        self.assertEqual(j.get_undo_depth("b.txt"), 0)

        # Nested exception caught inside outer batch discards ONLY inner deltas
        with j.batch("Outer", file_path="a.txt"):
            j.record(BoxEditDelta(0, "P", "P", "0", "1", file_path="a.txt"))
            try:
                with j.batch("Inner", file_path="a.txt"):
                    j.record(BoxEditDelta(1, "P", "P", "a", "b", file_path="a.txt"))
                    raise RuntimeError("inner fail")
            except RuntimeError:
                pass
        self.assertEqual(j.get_undo_depth("a.txt"), 1)
        op = j.pop_undo("a.txt")
        self.assertEqual(len(op.deltas), 1)
        self.assertEqual(op.deltas[0].box_index, 0)

    def test_13_aud08_inject_reserved_names_and_post_mkdir_reparse_toctou(self):
        """AUD-08: validate_inject_destination_dir rejects Windows reserved names and _inject_document_entry re-validates post-mkdir."""
        import os

        if os.name == "nt":
            self.assertIsNone(validate_inject_destination_dir("C:\\RedirectedResources\\CON")[0])
            self.assertIsNone(validate_inject_destination_dir("C:\\RedirectedResources\\NUL.txt")[0])
            self.assertIsNone(validate_inject_destination_dir("C:\\RedirectedResources\\trailing. ")[0])

        with tempfile.TemporaryDirectory(prefix="misora_aud08_") as td:
            root = Path(td)
            src = (root / "src.unity3d").resolve()
            src.write_bytes(b"SRC")
            dest = root / "out" / "src.unity3d"
            app = self._make_app(root)
            app.current_file_path = src
            app.current_doc = StoryDocument.from_v2_text(V2_TWO_SEGMENTS)
            app.current_unity_env = object()
            app.current_text_obj = object()
            app.is_bundle_file = True
            app.open_documents = {
                src: {"doc": app.current_doc, "env": app.current_unity_env, "obj": app.current_text_obj, "is_bundle": True, "dirty": True}
            }
            app._guard_save_story_xu003 = Mock(return_value=True)
            app._get_backup_dir = Mock(return_value=None)
            app._save_bundle_for_doc = Mock()

            with patch.object(misora, "_ensure_safe_directory", side_effect=misora._StoryPathError("reparse detected post-mkdir")):
                ok, msg = app._inject_document_entry(src, dest_path=dest, is_active=True)
            self.assertFalse(ok)
            self.assertIn("reparse detected post-mkdir", msg)
            app._save_bundle_for_doc.assert_not_called()

    def test_14_aud09_auto_word_wrap_unconditional_rollback_when_auto_insert_false(self):
        """AUD-09: apply_auto_word_wrap rolls back partial mutations even when auto_insert_boxes=False."""
        with tempfile.TemporaryDirectory(prefix="misora_aud09_") as td:
            root = Path(td)
            doc = StoryDocument([
                Record(cmd_id=6, cmd_name="print", args=["Peco", "This is a fairly long line that will wrap cleanly across two lines"]),
                Record(cmd_id=10, cmd_name="touch", args=[]),
                Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Second box triggers failure"]),
            ])
            orig_texts = [b.clean_text for b in doc.boxes]
            app = self._make_app(root)
            app.current_file_path = root / "wrap.v2.txt"
            app.current_doc = doc
            app.current_box_idx = 0
            app.is_box0_active = False
            app._selected_boxes = {0, 1}
            app._modified_boxes = set()
            app._modified_box_uids = set()
            app.is_box_locked = Mock(return_value=False)
            app._commit_widget_edit = Mock()
            app._flush_quick_edit_session = Mock()
            app._sync_modified_uids_from_indices = Mock()
            app._resync_box_indices_from_uids = Mock()
            app._track_modified_box_uid = Mock()
            app._get_word_wrap_params = Mock(return_value=(lambda s: len(s) * 10, 200))
            app._get_tier_reference_widths = Mock(return_value={54: 200, 59: 220})
            app._measure_dialogue_metrics = Mock(return_value={"has_line_overflow": False})
            app.undo_journal.set_active_file(str(app.current_file_path))

            orig_inject = doc.inject_box
            calls = {"n": 0}

            def fail_on_second(box_index, *args, **kwargs):
                calls["n"] += 1
                if calls["n"] == 2:
                    raise RuntimeError("boom on box 2")
                return orig_inject(box_index, *args, **kwargs)

            doc.inject_box = fail_on_second
            stats = app.apply_auto_word_wrap(scope="all", auto_insert_boxes=False)
            self.assertEqual(stats["wrapped"], 0)
            self.assertEqual([b.clean_text for b in doc.boxes], orig_texts)
            self.assertEqual(app.undo_journal.get_undo_depth(str(app.current_file_path)), 0)
            self.assertEqual(app._modified_boxes, set())

    def test_15_aud10_apply_delta_box_structural_and_records_atomicity(self):
        """AUD-10: Failed BoxStructuralDelta and DocumentRecordsDelta leave zero partial AST mutation."""
        from core.story_ast import BoxSnapshot
        from core.undo_journal import BoxStructuralDelta, DocumentRecordsDelta

        with tempfile.TemporaryDirectory(prefix="misora_aud10_") as td:
            root = Path(td)
            fp = root / "atomic.v2.txt"
            doc = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Peco", "Orig"])])
            app = self._make_app(root)
            app.current_file_path = fp
            app.current_doc = doc
            app._ensure_delta_target_active = Mock(return_value=True)
            app._exit_raw_edit_mode = Mock()
            app._clear_widget_owners = Mock()
            app._resync_box_indices_from_uids = Mock()

            # 1. BoxStructuralDelta multi-insert fails on 2nd snapshot -> 1st insert rolled back
            snap1 = BoxSnapshot(speaker="Kokkoro", voice_cue="", kind="print", seg_texts=["S1"])
            snap2 = BoxSnapshot(speaker="Kyaru", voice_cue="", kind="print", seg_texts=["S2"])
            delta = BoxStructuralDelta("insert", 1, [snap1, snap2], file_path=str(fp))
            orig_insert = doc.insert_box
            count = {"n": 0}

            def fail_second_insert(*args, **kwargs):
                count["n"] += 1
                if count["n"] == 2:
                    raise RuntimeError("insert 2 failed")
                return orig_insert(*args, **kwargs)

            doc.insert_box = fail_second_insert
            with self.assertRaises(RuntimeError):
                app._apply_delta(delta, reverse=False, refresh_ui=False)
            doc.insert_box = orig_insert
            self.assertEqual([b.clean_text for b in doc.boxes], ["Orig"])

            # 2. DocumentRecordsDelta fails in _rebuild_boxes -> old records restored
            rec_delta = DocumentRecordsDelta(
                file_path=str(fp),
                old_records=[Record(cmd_id=6, cmd_name="print", args=["Peco", "Orig"])],
                new_records=[Record(cmd_id=6, cmd_name="print", args=["Kyaru", "Mutated"])],
            )
            orig_rebuild = doc._rebuild_boxes
            rb_calls = {"n": 0}

            def fail_first_rebuild():
                rb_calls["n"] += 1
                if rb_calls["n"] == 1:
                    raise RuntimeError("rebuild boom")
                return orig_rebuild()

            doc._rebuild_boxes = fail_first_rebuild
            with self.assertRaises(RuntimeError):
                app._apply_delta(rec_delta, reverse=False, refresh_ui=False)
            doc._rebuild_boxes = orig_rebuild
            self.assertEqual([b.clean_text for b in doc.boxes], ["Orig"])

    def test_16_aud19bc_bundle_io_rollback_and_textasset_disambiguation(self):
        """AUD-19b/c: save_bundle_story rolls back in-memory script on failure; load_bundle_story_with_fingerprint disambiguates TextAssets."""
        from types import SimpleNamespace
        from core import bundle_io

        with tempfile.TemporaryDirectory(prefix="misora_aud19_") as td:
            root = Path(td)
            bp = root / "sample.unity3d"
            bp.write_bytes(b"BUNDLE")

            # AUD-19c: unreadable TextAsset raises BundleIOError (NOT NoTextAssetBundleError)
            bad_ta = SimpleNamespace(type=SimpleNamespace(name="TextAsset"), path_id=1, read=Mock(side_effect=RuntimeError("corrupt")))
            fake_env_bad = SimpleNamespace(objects=[bad_ta])
            with patch.object(bundle_io, "get_unitypy", return_value=SimpleNamespace(load=lambda _b: fake_env_bad)):
                with self.assertRaises(bundle_io.BundleIOError) as ctx:
                    bundle_io.load_bundle_story_with_fingerprint(bp)
                self.assertNotIsInstance(ctx.exception, bundle_io.NoTextAssetBundleError)

            # AUD-19c: two ambiguous storydata* TextAssets fail closed
            ta1 = SimpleNamespace(type=SimpleNamespace(name="TextAsset"), path_id=1, read=lambda: SimpleNamespace(m_Name="storydata_1", m_Script=b""))
            ta2 = SimpleNamespace(type=SimpleNamespace(name="TextAsset"), path_id=2, read=lambda: SimpleNamespace(m_Name="storydata_2", m_Script=b""))
            fake_env_ambig = SimpleNamespace(objects=[ta1, ta2])
            with patch.object(bundle_io, "get_unitypy", return_value=SimpleNamespace(load=lambda _b: fake_env_ambig)):
                with self.assertRaisesRegex(bundle_io.BundleIOError, "ambiguous"):
                    bundle_io.load_bundle_story_with_fingerprint(bp)

            # AUD-19b: save_bundle_story restores d.m_Script and calls d.save() on verification failure
            saved_vals = []

            class _FakeData:
                m_Name = "storydata_1"
                m_Script = b"ORIGINAL_BYTES"

                def save(self):
                    saved_vals.append(self.m_Script)

            fake_data = _FakeData()
            fake_obj = SimpleNamespace(path_id=1, read=lambda: fake_data)
            fake_env = SimpleNamespace(
                objects=[fake_obj],
                file=SimpleNamespace(save=lambda packer="original": b"REPACKED"),
            )
            doc = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Peco", "Hi"])])
            with patch.object(bundle_io, "get_unitypy", return_value=SimpleNamespace(load=Mock(side_effect=RuntimeError("reopen fail")))):
                with self.assertRaises(bundle_io.BundleIOError):
                    bundle_io.save_bundle_story(fake_env, fake_obj, doc, bp)
            self.assertEqual(fake_data.m_Script, b"ORIGINAL_BYTES")
            self.assertEqual(saved_vals[-1], b"ORIGINAL_BYTES")

    def test_17_aud03_selection_uid_remap_and_subtitle_structural_guards(self):
        with tempfile.TemporaryDirectory(prefix="misora_aud03_") as td:
            app = self._make_app(Path(td))
            app.current_file_path = Path(td) / "selection.v2.txt"
            app.current_doc = StoryDocument([
                Record(cmd_id=6, cmd_name="print", args=["Pecorine", "Zero"]),
                Record(cmd_id=10, cmd_name="touch", args=[]),
                Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "One"]),
                Record(cmd_id=10, cmd_name="touch", args=[]),
                Record(cmd_id=6, cmd_name="print", args=["Kyaru", "Two"]),
            ])
            app._selected_boxes = {1, 2}
            app._as_selection_anchor = 1
            app._as_shift_range = {1, 2}
            app._as_shift_cursor = 2
            app.var_select_box_mode = _Value(True)
            app.open_documents = {app.current_file_path: {"selected_boxes": {1, 2}}}
            selected_uids, box0 = app._snapshot_selected_box_uids()
            app.current_doc.insert_box(
                0,
                BoxSnapshot(speaker="Inserted", voice_cue="", kind="print", seg_texts=["new"]),
            )
            app._restore_selected_box_uids(selected_uids, box0)
            self.assertEqual(app._selected_boxes, {2, 3})
            self.assertEqual(app.open_documents[app.current_file_path]["selected_boxes"], {2, 3})
            self.assertIsNone(app._as_selection_anchor)
            self.assertIsNone(app._as_shift_range)
            self.assertIsNone(app._as_shift_cursor)
            self.assertTrue(app.var_select_box_mode.get())

        app = self._make_app(Path("."))
        app.subtitle_session = object()
        app.on_box_new()
        app.on_box_copy()
        app.on_box_cut()
        app._update_views.assert_not_called()

    def test_18_aud23d_teardown_cancels_pending_dnd_after_job(self):
        app = SimpleNamespace(
            _teardown_done=False,
            _dnd_after_job="after#dnd",
            _TK_VAR_ATTRS=misora.MisoraApp._TK_VAR_ATTRS,
            _cleanup_drag_and_drop=Mock(),
            after_cancel=Mock(),
            search_cancel_flag=False,
        )
        misora.MisoraApp._teardown_app_resources(app)
        app.after_cancel.assert_any_call("after#dnd")
        self.assertIsNone(app._dnd_after_job)
        app._cleanup_drag_and_drop.assert_called_once()


class TestV154NativeAdvEditing(unittest.TestCase):
    """V154-STEP2 host bindings: real journal, checkpoint and XUAT decision paths.

    All apps are MisoraApp.__new__ stubs; no Tk root is created. Owner decision
    (2026-12-27) removed the QUALIFIED_TRANSITIONS policy gate: a clean
    structural assessment plus the persisted opt-in permits the edit, so
    positive cases propose directly and negatives exercise the real guards.
    """

    @staticmethod
    def _print(speaker: str, text: str) -> Record:
        return Record(cmd_id=6, cmd_name="print", args=[speaker, text])

    @staticmethod
    def _size(*args: str) -> Record:
        return Record(cmd_id=36, cmd_name="situation", args=list(args))

    @staticmethod
    def _window(*args: str) -> Record:
        return Record(cmd_id=85, cmd_name="cmd_85", args=list(args))

    def _adv_app(self, td: str, records, box_idx: int):
        from core import adv_edits

        root = Path(td)
        file_path = (root / "story.v2.txt").resolve()
        file_path.write_text("", encoding="utf-8")
        doc = StoryDocument(list(records))
        doc._adv_lifetime = object()
        entry = {
            "doc": doc,
            "dirty": False,
            "modified_box_uids": set(),
            "encoding": "utf-8",
            "has_bom": False,
            "newline": "\n",
        }
        app = TestBugfixW1BReplaceUndoSaveKernel._make_app(self, root)
        app.current_file_path = file_path
        app.current_doc = doc
        app.current_box_idx = box_idx
        app.is_bundle_file = False
        app.is_dirty = False
        app.open_documents = {file_path: entry}
        app.undo_journal.set_active_file(str(file_path))
        app.adv_command_editing = True
        app._adv_baselines = {}
        app._adv_saved_sources = {}
        app._adv_saved_effective = {}
        app._adv_pending = None
        app._adv_consent = None
        app._adv_epoch = 0
        app._adv_projection = None
        app.prefs = {}
        app.dialogue_font_size = 16
        app.tk = SimpleNamespace(call=lambda *a, **k: 1.0)
        app._raw_edit_mode = False
        app._locked_boxes = set()
        app._locked_box_uids = set()
        app._original_jp_by_uid = {}
        app._modified_boxes = set()
        app._modified_box_uids = set()
        owners = {"dialogue": object(), "speaker": object()}
        app._widget_owners = dict(owners)
        app._widget_owner_matches = Mock(return_value=True)
        app._expected_widget_owner = Mock(side_effect=lambda k: owners[k])
        app.txt_dialogue = _Text(doc.boxes[box_idx].clean_text)
        app.speaker_var = _Value(doc.boxes[box_idx].speaker)
        app._bottom_tab = "dialogue"
        app._qe_seg_widgets = {}
        app._qe_session = None
        app._speaker_focus_out_after_id = None
        app._on_quick_edit_changed = Mock(return_value=True)
        app._flush_quick_edit_session = Mock(return_value=True)
        app._commit_speaker_edit = Mock(return_value=True)
        app._commit_widget_edit = Mock()
        app.adv_inspector = Mock()
        app._update_raw_view = Mock()
        app._update_char_overflow_indicator = Mock()
        app._apply_overflow_highlights = Mock()
        app._schedule_pixel_ruler_redraw = Mock()
        app._clean_metrics = None
        app._record_saved_checkpoint = misora.MisoraApp._record_saved_checkpoint.__get__(app)
        app._evaluate_checkpoints_for_op = misora.MisoraApp._evaluate_checkpoints_for_op.__get__(app)
        app._find_open_doc_key = misora.MisoraApp._find_open_doc_key.__get__(app)
        app._mark_document_dirty = misora.MisoraApp._mark_document_dirty.__get__(app)
        app._current_adv_state = misora.MisoraApp._current_adv_state.__get__(app)
        app._adv_facts = misora.MisoraApp._adv_facts.__get__(app)
        app._adv_propose = misora.MisoraApp._adv_propose.__get__(app)
        app._adv_flush = misora.MisoraApp._adv_flush.__get__(app)
        app._apply_native_adv = misora.MisoraApp._apply_native_adv.__get__(app)
        app._apply_delta = misora.MisoraApp._apply_delta.__get__(app)
        app._refresh_native_adv = misora.MisoraApp._refresh_native_adv.__get__(app)
        # Establish the saved baseline + companion marker exactly like a fresh load.
        app._record_saved_checkpoint(file_path, doc, "")
        return app, file_path, doc, entry

    def test_01_apply_commits_one_native_delta_with_exact_rollback_state(self):
        from core import adv_edits

        with tempfile.TemporaryDirectory() as td:
            records = [
                self._size("050"), self._print("A", "one"), self._print("B", "two"),
                self._size("23"), self._print("C", "three"),
            ]
            app, file_path, doc, entry = self._adv_app(td, records, 1)
            proposal = app._adv_propose(36, 23)
            self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
            self.assertTrue(proposal.target.shared)
            app._adv_pending = proposal
            # Shared ranges require explicit consent bound to this proposal.
            self.assertFalse(app._apply_native_adv(proposal))
            self.assertEqual(doc.records[0].args, ["050"])
            app._adv_pending = proposal
            app._adv_consent = proposal
            self.assertTrue(app._apply_native_adv(proposal))
            self.assertEqual(doc.records[0].args, ["23"])
            self.assertTrue(app.is_dirty)
            self.assertTrue(entry["dirty"])
            state = app.undo_journal._get_state(str(file_path))
            self.assertEqual(len(state.undo_stack), 1)
            op = state.undo_stack[-1]
            self.assertEqual(len(op.deltas), 1)
            delta = op.deltas[0]
            self.assertIsInstance(delta, misora.DocumentRecordsDelta)
            self.assertIsNotNone(delta.native_adv)
            lifetime, target, argument = delta.native_adv
            self.assertIs(lifetime, doc._adv_lifetime)
            self.assertEqual(argument, "23")
            self.assertEqual((delta.old_box_idx, delta.new_box_idx), (1, 1))
            self.assertFalse(delta.old_is_box0)
            self.assertFalse(delta.new_is_box0)
            self.assertIsNone(delta.old_modified_uids)
            self.assertIsNone(delta.new_modified_uids)
            # Untouched records are deep-copied snapshots, not live aliases.
            self.assertIsNot(delta.old_records[1], doc.records[1])
            self.assertEqual(delta.old_records[0].args, ["050"])
            self.assertEqual(delta.new_records[0].args, ["23"])
            # Star source marker: saved 050 vs current 23.
            saved = dict(app._adv_saved_sources[str(file_path)])
            self.assertEqual(saved[doc.records[0].uid][2], ("050",))

    def test_02_denied_stale_reentrant_and_unconfirmed_calls_have_no_side_effects(self):
        from core import adv_edits

        with tempfile.TemporaryDirectory() as td:
            records = [self._size("50"), self._print("A", "one")]
            app, file_path, doc, entry = self._adv_app(td, records, 0)
            # Opt-out: the persisted preference gates every proposal.
            app.adv_command_editing = False
            self.assertEqual(app._adv_availability(36).code, "locked")
            denied = app._adv_propose(36, 23)
            self.assertNotIsInstance(denied, adv_edits.AdvEditProposal)
            self.assertFalse(app._apply_native_adv(denied))
            self.assertEqual(app.undo_journal.get_undo_depth(str(file_path)), 0)
            app.adv_command_editing = True
            # Out-of-domain and no-op destinations never produce a proposal.
            for bad in (3, 101, 50, "23", True):
                with self.subTest(value=bad):
                    self.assertNotIsInstance(app._adv_propose(36, bad),
                                             adv_edits.AdvEditProposal)
            # No pending proposal at all.
            self.assertFalse(app._apply_native_adv(None))
            proposal = app._adv_propose(36, 23)
            self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
            app._adv_pending = proposal
            # Wrong pending identity and reentrancy are refused.
            self.assertFalse(app._apply_native_adv(object()))
            app._adv_busy = True
            self.assertFalse(app._apply_native_adv(proposal))
            app._adv_busy = False
            # Single consumer needs no consent; stale re-plan after drift fails.
            doc.records[0].args[0] = "60"
            self.assertFalse(app._apply_native_adv(proposal))
            doc.records[0].args[0] = "50"
            self.assertEqual(app.undo_journal.get_undo_depth(str(file_path)), 0)
            self.assertFalse(app.is_dirty)
            self.assertFalse(entry["dirty"])

    def test_03_undo_redo_native_restores_exact_token_and_saved_baseline(self):
        from core import adv_edits

        with tempfile.TemporaryDirectory() as td:
            records = [self._size("050"), self._print("A", "one")]
            app, file_path, doc, entry = self._adv_app(td, records, 0)
            proposal = app._adv_propose(36, 100)
            self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
            self.assertEqual(proposal.argument, "100")
            app._adv_pending = proposal
            self.assertTrue(app._apply_native_adv(proposal))
            self.assertEqual(doc.records[0].args, ["100"])
            self.assertTrue(app.is_dirty)

            # Successful primary write rebases the saved comparison.
            app._save_document_entry = misora.MisoraApp._save_document_entry.__get__(app)
            app._handle_stale_disk_diverged_before_save = Mock(return_value=(True, False))
            app._sync_active_doc_from_widgets = Mock()
            app._guard_save_story_xu003 = Mock(return_value=True)
            app._get_backup_dir = Mock(return_value=None)
            app._get_artificial_box_registry_path = Mock(return_value=Path(td) / "reg.json")
            app.var_sync_xuat = _Value(False)
            app._save_user_prefs = Mock()
            self.assertTrue(app.on_save())
            self.assertEqual(file_path.read_text(encoding="utf-8"), doc.to_v2_text())
            self.assertFalse(app.is_dirty)
            self.assertFalse(entry["dirty"])
            saved_sources = dict(app._adv_saved_sources[str(file_path)])
            self.assertEqual(saved_sources[doc.records[0].uid][2], ("100",))

            # Undo restores the exact original token "050", not a canonicalized form.
            app.on_undo()
            self.assertEqual(doc.records[0].args, ["050"])
            self.assertTrue(app.is_dirty)
            self.assertTrue(entry["dirty"])
            app.on_redo()
            self.assertEqual(doc.records[0].args, ["100"])
            self.assertFalse(app.is_dirty)
            self.assertFalse(entry["dirty"])

    def test_04_journal_failure_restores_args_dirty_and_stacks(self):
        from core import adv_edits

        with tempfile.TemporaryDirectory() as td:
            records = [self._size("50"), self._print("A", "one")]
            app, file_path, doc, entry = self._adv_app(td, records, 0)
            proposal = app._adv_propose(36, 23)
            self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
            app._adv_pending = proposal
            state = app.undo_journal._get_state(str(file_path))
            depth, revision = len(state.undo_stack), state.revision
            last_active = app.undo_journal._last_active_file
            with patch.object(app.undo_journal, "record_native_adv",
                              side_effect=RuntimeError("journal boom")):
                self.assertFalse(app._apply_native_adv(proposal))
            self.assertEqual(doc.records[0].args, ["50"])
            self.assertFalse(app.is_dirty)
            self.assertFalse(entry["dirty"])
            self.assertEqual(len(state.undo_stack), depth)
            self.assertEqual(state.revision, revision)
            self.assertEqual(state.redo_stack, [])
            self.assertEqual(app.undo_journal._last_active_file, last_active)

    def test_04b_checkpoint_failure_restores_args_dirty_and_stacks(self):
        """Journal publication precedes checkpoint evaluation; a checkpoint
        failure after the push must roll back args, dirty flags, undo/redo
        stacks, revision and the active-file marker exactly."""
        from core import adv_edits

        with tempfile.TemporaryDirectory() as td:
            records = [self._size("050"), self._print("A", "one")]
            app, file_path, doc, entry = self._adv_app(td, records, 0)
            proposal = app._adv_propose(36, 100)
            self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
            app._adv_pending = proposal
            # The setup checkpoint exists, so evaluation really runs.
            self.assertIn(str(file_path), app._saved_state_checkpoints)
            state = app.undo_journal._get_state(str(file_path))
            depth, revision = len(state.undo_stack), state.revision
            redo_depth = len(state.redo_stack)
            last_active = app.undo_journal._last_active_file
            with patch.object(app, "_evaluate_checkpoints_for_op",
                              side_effect=RuntimeError("checkpoint boom")):
                self.assertFalse(app._apply_native_adv(proposal))
            self.assertEqual(doc.records[0].args, ["050"])
            self.assertFalse(app.is_dirty)
            self.assertFalse(entry["dirty"])
            self.assertEqual(len(state.undo_stack), depth)
            self.assertEqual(len(state.redo_stack), redo_depth)
            self.assertEqual(state.revision, revision)
            self.assertEqual(app.undo_journal._last_active_file, last_active)
            # Retry after the transient failure still commits cleanly.
            app._adv_pending = app._adv_propose(36, 100)
            self.assertTrue(app._apply_native_adv(app._adv_pending))
            self.assertEqual(doc.records[0].args, ["100"])

    def test_05_history_trim_at_cap_and_redo_cleared(self):
        from core import adv_edits
        from core.undo_journal import BoxEditDelta

        with tempfile.TemporaryDirectory() as td:
            records = [self._size("50"), self._print("A", "one")]
            app, file_path, doc, entry = self._adv_app(td, records, 0)
            state = app.undo_journal._get_state(str(file_path))
            for i in range(200):
                state.undo_stack.append(
                    misora.UndoOperation(f"filler {i}", 0.0, [
                        BoxEditDelta(0, "A", "A", "x", "y", str(file_path))]))
            state.revision = 200
            state.redo_stack.append(
                misora.UndoOperation("redoable", 0.0, [
                    BoxEditDelta(0, "A", "A", "x", "y", str(file_path))]))
            proposal = app._adv_propose(36, 23)
            self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
            app._adv_pending = proposal
            self.assertTrue(app._apply_native_adv(proposal))
            self.assertEqual(len(state.undo_stack), 200)
            self.assertEqual(state.undo_stack[-1].label, "36 TEXT_SIZE boxes #1–#1")
            self.assertNotIn("filler 0", [o.label for o in state.undo_stack])
            self.assertEqual(state.redo_stack, [])
            # Undo of the native op still works at the cap.
            app.on_undo()
            self.assertEqual(doc.records[0].args, ["50"])
            self.assertEqual(len(state.undo_stack), 199)
            self.assertEqual(len(state.redo_stack), 1)

    def test_06_apply_delta_native_guards_path_batch_raw_and_lifetime(self):
        from core import adv_edits
        from core.undo_journal import DocumentRecordsDelta

        with tempfile.TemporaryDirectory() as td:
            records = [self._size("50"), self._print("A", "one")]
            app, file_path, doc, entry = self._adv_app(td, records, 0)
            proposal = app._adv_propose(36, 23)
            self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
            app._adv_pending = proposal
            self.assertTrue(app._apply_native_adv(proposal))
            state = app.undo_journal._get_state(str(file_path))
            delta = state.undo_stack[-1].deltas[0]
            # Document stays at the post-edit state so only the probed guard fails.
            # Wrong document path.
            foreign = DocumentRecordsDelta(
                str(Path(td) / "other.v2.txt"), delta.old_records, delta.new_records,
                delta.old_removed_records, delta.new_removed_records,
                delta.old_box_idx, delta.new_box_idx, native_adv=delta.native_adv)
            self.assertFalse(app._apply_delta(foreign, reverse=True, refresh_ui=False))
            # Nested journal batch.
            app.undo_journal._batch_depth = 1
            self.assertFalse(app._apply_delta(delta, reverse=True, refresh_ui=False))
            app.undo_journal._batch_depth = 0
            # Raw edit mode.
            app._raw_edit_mode = True
            self.assertFalse(app._apply_delta(delta, reverse=True, refresh_ui=False))
            app._raw_edit_mode = False
            # Stale lifetime after document replacement.
            doc._adv_lifetime = object()
            self.assertFalse(app._apply_delta(delta, reverse=True, refresh_ui=False))
            doc._adv_lifetime = delta.native_adv[0]
            # Structural drift: an extra live record breaks replay validation.
            doc.records.append(Record(cmd_id=6, cmd_name="print", args=["X", "extra"]))
            doc._rebuild_boxes()
            self.assertFalse(app._apply_delta(delta, reverse=True, refresh_ui=False))
            self.assertEqual(doc.records[0].args, ["23"])

    def test_07_on_undo_redo_raw_mode_guard_preserves_native_op(self):
        with tempfile.TemporaryDirectory() as td:
            records = [self._size("50"), self._print("A", "one")]
            app, file_path, doc, entry = self._adv_app(td, records, 0)
            from core import adv_edits

            proposal = app._adv_propose(36, 23)
            self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
            app._adv_pending = proposal
            self.assertTrue(app._apply_native_adv(proposal))
            app._raw_edit_mode = True
            app.on_undo()
            self.assertEqual(doc.records[0].args, ["23"])
            state = app.undo_journal._get_state(str(file_path))
            self.assertEqual(len(state.undo_stack), 1)
            app.on_redo()
            self.assertEqual(len(state.redo_stack), 0)
            app._raw_edit_mode = False

    def test_08_command_only_save_skips_xuat_but_mixed_and_retry_do_not(self):
        from core import adv_edits

        with tempfile.TemporaryDirectory() as td:
            records = [
                self._size("50"), self._print("A", "one"), self._size("23"),
                self._print("B", "two"),
            ]
            app, file_path, doc, entry = self._adv_app(td, records, 0)
            app._save_document_entry = misora.MisoraApp._save_document_entry.__get__(app)
            app._handle_stale_disk_diverged_before_save = Mock(return_value=(True, False))
            app._sync_active_doc_from_widgets = Mock()
            app._guard_save_story_xu003 = Mock(return_value=True)
            app._get_backup_dir = Mock(return_value=None)
            app._get_artificial_box_registry_path = Mock(return_value=Path(td) / "reg.json")
            app.var_sync_xuat = _Value(True)
            app.xuat_search_roots = [Path(td)]
            app.sync_manager = Mock()
            app._sync_modified_boxes_to_xuat = Mock(
                return_value=(SimpleNamespace(synced_files=set()), {"ineligible_box_count": 0}))
            app._clearable_xuat_sets = Mock(return_value=(set(), set(), set()))
            proposal = app._adv_propose(36, 23)
            self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
            app._adv_pending = proposal
            self.assertTrue(app._apply_native_adv(proposal))
            self.assertTrue(app.on_save())
            # Command-only difference: zero XUAT work despite sync enabled + roots.
            app._sync_modified_boxes_to_xuat.assert_not_called()
            app.sync_manager.register_jp_key.assert_not_called()
            app.sync_manager.assert_not_called()
            self.assertFalse(app.is_dirty)
            # Second save with no content difference keeps the ordinary contract:
            # eligible current-box fallback runs when sync is enabled.
            app._sync_modified_boxes_to_xuat.reset_mock()
            self.assertTrue(app.on_save())
            app._sync_modified_boxes_to_xuat.assert_called_once()
            # A retained UID-only retry on a non-current box forces real selection.
            other_uid = misora._get_box_uid(doc.boxes[1])
            app._modified_box_uids = {other_uid}
            app._modified_boxes = set()
            doc.records[0].args[0] = "38"
            app.is_dirty = True
            entry["dirty"] = True
            app._sync_modified_boxes_to_xuat.reset_mock()
            self.assertTrue(app.on_save())
            call = app._sync_modified_boxes_to_xuat.call_args
            self.assertEqual(call.kwargs["boxes_or_indices"], [1])
            app.sync_manager.assert_not_called()

    def test_09_uncertain_baseline_withholds_speculative_fallback(self):
        from core import adv_edits

        with tempfile.TemporaryDirectory() as td:
            records = [self._size("50"), self._print("A", "one")]
            app, file_path, doc, entry = self._adv_app(td, records, 0)
            app._handle_stale_disk_diverged_before_save = Mock(return_value=(True, False))
            app._sync_active_doc_from_widgets = Mock()
            app._guard_save_story_xu003 = Mock(return_value=True)
            app._get_backup_dir = Mock(return_value=None)
            app._get_artificial_box_registry_path = Mock(return_value=Path(td) / "reg.json")
            app.var_sync_xuat = _Value(True)
            app.xuat_search_roots = [Path(td)]
            app.sync_manager = Mock()
            app._sync_modified_boxes_to_xuat = Mock(
                return_value=(SimpleNamespace(synced_files=set()), {"ineligible_box_count": 0}))
            app._clearable_xuat_sets = Mock(return_value=(set(), set(), set()))
            proposal = app._adv_propose(36, 23)
            self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
            app._adv_pending = proposal
            self.assertTrue(app._apply_native_adv(proposal))
            # Comparison baseline becomes unavailable before the save.
            app._adv_baselines.pop(str(file_path), None)
            doc._adv_outstanding = True
            app.is_dirty = True
            entry["dirty"] = True
            self.assertTrue(app.on_save())
            app._sync_modified_boxes_to_xuat.assert_not_called()
            self.assertTrue(any("comparison unavailable" in str(c).lower()
                                for c in app.logger.warning.call_args_list))

    def test_10_stale_uid_cache_is_dropped_and_mixed_edit_syncs(self):
        """Command-only save with a stale cached UID stays XUAT-free; the
        write-back clears the stale entry set. A live retry UID still forces
        selection, and a mixed text+command change takes the ordinary path."""
        from core import adv_edits

        with tempfile.TemporaryDirectory() as td:
            records = [
                self._size("50"), self._print("A", "one"), self._size("23"),
                self._print("B", "two"),
            ]
            app, file_path, doc, entry = self._adv_app(td, records, 0)
            app._save_document_entry = misora.MisoraApp._save_document_entry.__get__(app)
            app._handle_stale_disk_diverged_before_save = Mock(return_value=(True, False))
            app._sync_active_doc_from_widgets = Mock()
            app._guard_save_story_xu003 = Mock(return_value=True)
            app._get_backup_dir = Mock(return_value=None)
            app._get_artificial_box_registry_path = Mock(return_value=Path(td) / "reg.json")
            app.var_sync_xuat = _Value(True)
            app.xuat_search_roots = [Path(td)]
            app.sync_manager = Mock()
            app._sync_modified_boxes_to_xuat = Mock(
                return_value=(SimpleNamespace(synced_files=set()), {"ineligible_box_count": 0}))
            app._clearable_xuat_sets = Mock(return_value=(set(), set(), set()))
            proposal = app._adv_propose(36, 23)
            self.assertIsInstance(proposal, adv_edits.AdvEditProposal)
            app._adv_pending = proposal
            self.assertTrue(app._apply_native_adv(proposal))

            # Stale cached UID (not present on any live box) is not a retry
            # obligation: the command-only save performs zero XUAT work and
            # the entry cache is rewritten from the authoritative live set.
            stale_uid = max(r.uid for r in doc.records) + 1000
            entry["modified_box_uids"] = {stale_uid}
            self.assertTrue(app.on_save())
            app._sync_modified_boxes_to_xuat.assert_not_called()
            self.assertEqual(entry["modified_box_uids"], set())

            # A still-valid retry UID on a non-current box forces real
            # selection even though the content diff stays command-only.
            other_uid = misora._get_box_uid(doc.boxes[1])
            app._modified_box_uids = {other_uid}
            app._modified_boxes = set()
            doc.records[0].args[0] = "38"
            app.is_dirty = True
            entry["dirty"] = True
            self.assertTrue(app.on_save())
            call = app._sync_modified_boxes_to_xuat.call_args
            self.assertEqual(call.kwargs["boxes_or_indices"], [1])
            # The live retry UID survives the save for the next attempt.
            self.assertEqual(entry["modified_box_uids"], {other_uid})
            app._modified_box_uids = set()

            # Mixed text + command change: command_only is False, so the
            # speculative suppression does not apply and XUAT runs.
            doc.records[1].args[1] = "one!"
            doc.records[0].args[0] = "45"
            app.is_dirty = True
            entry["dirty"] = True
            app._sync_modified_boxes_to_xuat.reset_mock()
            self.assertTrue(app.on_save())
            app._sync_modified_boxes_to_xuat.assert_called()


class TestV155LocalAdvHostKernel(TestV154NativeAdvEditing):
    def test_01_local_preview_stable_apply_undo_redo_and_baselines(self):
        from core import adv_edits

        with tempfile.TemporaryDirectory() as td:
            records = [
                self._size("050"), self._print("A", "one"), self._print("B", "two"),
                self._size("23"), self._print("C", "three"),
            ]
            app, file_path, doc, entry = self._adv_app(td, records, 0)
            p1 = app._adv_propose(36, 38, "local")
            p2 = app._adv_propose(36, 38, "local")
            self.assertIsInstance(p1, adv_edits.AdvEditProposal)
            self.assertEqual(p1, p2)  # deterministic preview UIDs
            self.assertIsInstance(p1.target, adv_edits.LocalAdvTarget)

            # Stale proposal fails
            doc.records[0].args[0] = "40"
            app._adv_pending = p1
            self.assertFalse(app._apply_native_adv(p1))
            doc.records[0].args[0] = "050"

            # Apply local (+2 insertions: lead 38, restore "050")
            p1 = app._adv_propose(36, 38, "local")
            app._adv_pending = p1
            self.assertTrue(app._apply_native_adv(p1))
            self.assertEqual(len(doc.records), 7)
            state = app.undo_journal._get_state(str(file_path))
            delta = state.undo_stack[-1].deltas[0]
            self.assertIsNone(delta.native_adv)
            self.assertIsNotNone(delta.native_adv_override)
            inserted_uids = [spec[1] for spec in delta.native_adv_override[2]]
            self.assertEqual(len(inserted_uids), 2)
            self.assertTrue(all(uid > 0 for uid in inserted_uids))

            # Effective values: box 0 -> 38 (changed), box 1 -> 50 (unchanged from saved 50)
            eff_saved = dict((r[0], r[1:]) for r in app._adv_saved_effective[str(file_path)])
            self.assertEqual(eff_saved[doc.boxes[0].segs[0].record.uid], (38 if False else 50, 1))
            self.assertEqual(eff_saved[doc.boxes[1].segs[0].record.uid], (50, 1))
            live_eff = dict((r[0], r[1:]) for r in adv_edits.saved_box_effective_values(doc))
            self.assertEqual(live_eff[doc.boxes[0].segs[0].record.uid][0], 38)
            self.assertEqual(live_eff[doc.boxes[1].segs[0].record.uid][0], 50)

            # Unrelated text edit outside target survives Undo/Redo
            doc.boxes[2].segs[0].record.args[1] = "three-edited"
            doc._rebuild_boxes()
            app.on_undo()
            self.assertEqual(len(doc.records), 5)
            self.assertEqual(doc.boxes[2].segs[0].record.args[1], "three-edited")
            app.on_redo()
            self.assertEqual(len(doc.records), 7)
            self.assertEqual([spec[1] for spec in delta.native_adv_override[2]], inserted_uids)
            self.assertTrue(all(any(r.uid == u for r in doc.records) for u in inserted_uids))
            self.assertEqual(doc.boxes[2].segs[0].record.args[1], "three-edited")

    def test_02_dedicated_and_shared_consent_routing(self):
        from core import adv_edits

        with tempfile.TemporaryDirectory() as td:
            # Dedicated box 0 -> local scope refused, replace succeeds
            records = [self._size("50"), self._print("A", "one"), self._size("23"), self._print("B", "two")]
            app, file_path, doc, entry = self._adv_app(td, records, 0)
            self.assertNotIsInstance(app._adv_propose(36, 38, "local"), adv_edits.AdvEditProposal)
            rep = app._adv_propose(36, 38, "replace")
            self.assertIsInstance(rep, adv_edits.AdvEditProposal)
            app._adv_pending = rep
            self.assertTrue(app._apply_native_adv(rep))
            self.assertEqual(doc.records[0].args, ["38"])

            # Shared range: consent substitution fails
            records2 = [self._size("50"), self._print("A", "one"), self._print("B", "two")]
            app2, fp2, doc2, _ = self._adv_app(td, records2, 0)
            shared_p = app2._adv_propose(36, 38, "shared")
            other_p = app2._adv_propose(36, 40, "shared")
            app2._adv_pending = shared_p
            app2._adv_consent = other_p
            self.assertFalse(app2._apply_native_adv(shared_p))

    def test_03_rollback_on_rebuild_publish_checkpoint_and_undo_redo_failures(self):
        from core import adv_edits
        from core.undo_journal import BoxEditDelta

        with tempfile.TemporaryDirectory() as td:
            records = [self._print("A", "one"), self._print("B", "two")]
            app, file_path, doc, entry = self._adv_app(td, records, 0)
            entry.pop("dirty", None)  # verify absent "dirty" key is restored on rollback
            state = app.undo_journal._get_state(str(file_path))
            for i in range(200):
                state.undo_stack.append(misora.UndoOperation(f"f{i}", 0.0, [
                    BoxEditDelta(0, "A", "A", "x", "y", str(file_path))]))
            state.revision = 200
            state.redo_stack.append(misora.UndoOperation("r0", 0.0, [
                BoxEditDelta(0, "A", "A", "x", "y", str(file_path))]))

            proposal = app._adv_propose(36, 38, "local")
            self.assertIsInstance(proposal, adv_edits.AdvEditProposal)

            # 1. Rebuild failure
            app._adv_pending = proposal
            with patch.object(doc, "_rebuild_boxes", side_effect=RuntimeError("rebuild boom")):
                self.assertFalse(app._apply_native_adv(proposal))
            self.assertEqual(len(doc.records), 2)
            self.assertNotIn("dirty", entry)
            self.assertEqual(len(state.undo_stack), 200)
            self.assertEqual(len(state.redo_stack), 1)
            self.assertEqual(state.revision, 200)

            # 2. Publication failure
            app._adv_pending = proposal
            with patch.object(app.undo_journal, "record_native_adv", side_effect=RuntimeError("pub boom")):
                self.assertFalse(app._apply_native_adv(proposal))
            self.assertEqual(len(doc.records), 2)
            self.assertNotIn("dirty", entry)
            self.assertEqual(len(state.undo_stack), 200)
            self.assertEqual(len(state.redo_stack), 1)

            # 3. Checkpoint failure at cap with nonempty redo restores both stacks + revision
            app._adv_pending = proposal
            with patch.object(app, "_evaluate_checkpoints_for_op", side_effect=RuntimeError("cp boom")):
                self.assertFalse(app._apply_native_adv(proposal))
            self.assertEqual(len(doc.records), 2)
            self.assertNotIn("dirty", entry)
            self.assertEqual(len(state.undo_stack), 200)
            self.assertEqual(len(state.redo_stack), 1)
            self.assertEqual(state.revision, 200)

            # 4. Real commit succeeds (+2 records), trims filler 0, clears redo
            app._adv_pending = proposal
            self.assertTrue(app._apply_native_adv(proposal))
            self.assertEqual(len(doc.records), 4)
            self.assertEqual(len(state.undo_stack), 200)
            self.assertEqual(state.redo_stack, [])

            # 5. Checkpoint failure during Undo restores model & stacks once
            with patch.object(app, "_evaluate_checkpoints_for_op", side_effect=RuntimeError("undo cp")):
                app.on_undo()
            self.assertEqual(len(doc.records), 4)
            self.assertEqual(len(state.undo_stack), 200)
            self.assertEqual(state.redo_stack, [])

            # Real Undo succeeds, then checkpoint failure during Redo restores model & stacks
            app.on_undo()
            self.assertEqual(len(doc.records), 2)
            self.assertEqual(len(state.redo_stack), 1)
            with patch.object(app, "_evaluate_checkpoints_for_op", side_effect=RuntimeError("redo cp")):
                app.on_redo()
            self.assertEqual(len(doc.records), 2)
            self.assertEqual(len(state.redo_stack), 1)

    def test_04_tampered_delta_tombstone_and_lifetime_rejected(self):
        from core import adv_edits
        from core.undo_journal import DocumentRecordsDelta

        with tempfile.TemporaryDirectory() as td:
            records = [self._print("A", "one"), self._print("B", "two")]
            app, file_path, doc, entry = self._adv_app(td, records, 0)
            p = app._adv_propose(36, 38, "local")
            app._adv_pending = p
            self.assertTrue(app._apply_native_adv(p))
            delta = app.undo_journal._get_state(str(file_path)).undo_stack[-1].deltas[0]

            # Wrong lifetime
            doc._adv_lifetime = object()
            self.assertFalse(app._apply_delta(delta, reverse=True, refresh_ui=False))
            doc._adv_lifetime = delta.native_adv_override[0]

            # Both native_adv and native_adv_override set -> rejected
            both = DocumentRecordsDelta(
                delta.file_path, delta.old_records, delta.new_records,
                delta.old_removed_records, delta.new_removed_records,
                delta.old_box_idx, delta.new_box_idx,
                native_adv=(doc._adv_lifetime, p.target, "38"),
                native_adv_override=delta.native_adv_override)
            self.assertFalse(adv_edits.valid_native_payload(both))
            self.assertFalse(app._apply_delta(both, reverse=True, refresh_ui=False))

            # Tombstone drift -> rejected
            doc.removed_records.add(doc.records[0].uid)
            self.assertFalse(app._apply_delta(delta, reverse=True, refresh_ui=False))
            doc.removed_records.clear()

    def test_05_eof_plus_one_save_inactive_inject_and_write_failure(self):
        from core import adv_edits

        with tempfile.TemporaryDirectory() as td:
            records = [self._print("A", "one"), self._print("B", "two")]
            app, file_path, doc, entry = self._adv_app(td, records, 1)  # last box -> +1 EOF
            p = app._adv_propose(85, 2, "local")
            app._adv_pending = p
            self.assertTrue(app._apply_native_adv(p))
            self.assertEqual(len(doc.records), 3)  # +1 insertion

            app._save_document_entry = misora.MisoraApp._save_document_entry.__get__(app)
            app._inject_document_entry = misora.MisoraApp._inject_document_entry.__get__(app)
            app._handle_stale_disk_diverged_before_save = Mock(return_value=(True, False))
            app._sync_active_doc_from_widgets = Mock()
            app._guard_save_story_xu003 = Mock(return_value=True)
            app._get_backup_dir = Mock(return_value=None)
            app._get_artificial_box_registry_path = Mock(return_value=Path(td) / "reg.json")
            app.var_sync_xuat = _Value(True)
            app.xuat_search_roots = [Path(td)]
            app.sync_manager = Mock()
            app._sync_modified_boxes_to_xuat = Mock(
                return_value=(SimpleNamespace(synced_files=set()), {"ineligible_box_count": 0}))
            app._clearable_xuat_sets = Mock(return_value=(set(), set(), set()))
            app._save_user_prefs = Mock()

            # Write failure preserves dirty and baselines
            with patch.object(misora, "write_atomic_encoded", side_effect=OSError("disk full")), \
                 patch.object(misora.messagebox, "showerror", return_value=None):
                self.assertFalse(app.on_save())
                self.assertTrue(entry["dirty"])
                self.assertTrue(app.is_dirty)

            # Inactive _save_document_entry (simulate non-active path)
            other_path = (Path(td) / "other.v2.txt").resolve()
            other_path.write_text("", encoding="utf-8")
            app.current_file_path = other_path
            self.assertTrue(app._save_document_entry(file_path))
            app._sync_modified_boxes_to_xuat.assert_not_called()
            self.assertFalse(entry["dirty"])
            self.assertIn(str(file_path), app._adv_saved_effective)

            # Inject to destination path (bundle Branch B)
            app.current_file_path = file_path
            entry["is_bundle"] = True
            app.is_bundle_file = True
            dest = (Path(td) / "inject" / "story.unity3d").resolve()
            dest.parent.mkdir(parents=True, exist_ok=True)
            doc.records[1].args[0] = "3"
            entry["dirty"] = True
            app.is_dirty = True
            with patch.object(
                misora, "save_bundle_story",
                side_effect=lambda *a, **kw: (dest.write_bytes(b"BUNDLE_BYTES"), 12)[1],
            ):
                ok, msg = app._inject_document_entry(file_path, dest_path=dest, is_active=True)
                self.assertTrue(ok, msg)
                self.assertEqual(dest.read_bytes(), b"BUNDLE_BYTES")
            app._sync_modified_boxes_to_xuat.assert_not_called()


class TestWave4DesktopCoreKernels(unittest.TestCase):
    """Focused headless regressions for Wave 4 (S04-B01..B23) without real Tk roots."""

    def _make_base_app(self, root: Path):
        app = TestBugfixW1BReplaceUndoSaveKernel._make_app(self, root)
        app._active_doc_lifetime_id = "life-1"
        app._widget_owners = {
            "dialogue": None, "continuous": None, "box0": None,
            "quick_edit": None, "speaker": None, "subtitle": None,
        }
        app._widget_owner_meta = {}
        app._selected_boxes = set()
        app._locked_boxes = set()
        app._original_metadata_by_path = {}
        app._raw_edit_mode = False
        app._is_glossary_armed = Mock(return_value=False)
        app._guard_save_plain_text_xu003 = Mock(return_value=True)
        app._guard_save_story_xu003 = Mock(return_value=True)
        return app

    def test_w4a_bulk_text_undo_redo_conflict_compensation_and_legacy_refusal(self):
        """S04-B01/B08: Bulk text Undo/Redo enforces SHA preflight, live-preimage rollback, and ownership-aware compensation."""
        from core.text_encoding import ExternalFileModifiedError, write_atomic_encoded
        from core.undo_journal import BulkFileDelta

        with tempfile.TemporaryDirectory(prefix="misora_w4a_") as td:
            root = Path(td)
            f1 = (root / "a.txt").resolve()
            f2 = (root / "b.txt").resolve()
            f1.write_bytes(b"old one\r\n")
            f2.write_bytes(b"old two\r\n")
            app = self._make_base_app(root)
            app.current_file_path = f1
            app.scope_var.set("folder")
            app.folder_path_var.set(str(root))
            app.undo_journal.set_active_file(str(f1))
            app.open_documents = {
                f1: {"doc": None, "encoding": "utf-8", "has_bom": False, "newline": "\r\n",
                     "dirty": False, "plain_text": "old one\r\n", "saved_text": "old one\r\n",
                     "source_fingerprint": misora.compute_file_fingerprint(f1)},
                f2: {"doc": None, "encoding": "utf-8", "has_bom": False, "newline": "\r\n",
                     "dirty": False, "plain_text": "old two\r\n", "saved_text": "old two\r\n",
                     "source_fingerprint": misora.compute_file_fingerprint(f2)},
            }

            with patch.object(misora.messagebox, "askyesno", return_value=True), \
                 patch.object(misora.messagebox, "showinfo", return_value=None):
                app.on_replace_all()

            self.assertEqual(f1.read_bytes(), b"new one\r\n")
            self.assertEqual(f2.read_bytes(), b"new two\r\n")

            # 1) External edit on f2 before Undo -> refused with zero writes and stacks intact
            f2.write_bytes(b"external edit\r\n")
            app.on_undo()
            self.assertEqual(f1.read_bytes(), b"new one\r\n")
            self.assertEqual(f2.read_bytes(), b"external edit\r\n")
            self.assertEqual(app.undo_journal.get_undo_depth(f1), 1)
            self.assertEqual(app.undo_journal.get_redo_depth(f1), 0)

            # Restore f2 to post-replace bytes -> Undo -> Redo round-trip succeeds exactly
            f2.write_bytes(b"new two\r\n")
            app.on_undo()
            self.assertEqual(f1.read_bytes(), b"old one\r\n")
            self.assertEqual(f2.read_bytes(), b"old two\r\n")
            app.on_redo()
            self.assertEqual(f1.read_bytes(), b"new one\r\n")
            self.assertEqual(f2.read_bytes(), b"new two\r\n")

            # 2) f2 fails mid-Undo AND a third party edits f1 during compensation -> f1 external edit preserved & op quarantined
            real_write = misora.write_atomic_utf8
            writes = {"n": 0}

            def _fail_second_and_race_first(path, content, **kwargs):
                writes["n"] += 1
                if writes["n"] == 1:
                    real_write(path, content, **kwargs)
                    return
                f1.write_bytes(b"third party won\r\n")
                raise OSError("f2 write failure")

            with patch.object(misora, "write_atomic_utf8", side_effect=_fail_second_and_race_first), \
                 patch.object(misora.messagebox, "showerror", return_value=None):
                app.on_undo()

            self.assertEqual(f1.read_bytes(), b"third party won\r\n")
            self.assertTrue(app.open_documents[f1]["stale_disk_diverged"])
            self.assertTrue(app.undo_journal.has_quarantined_ops(f1))
            self.assertFalse(app.undo_journal.is_clean(f1))

            # 3) Ambiguous legacy text BulkFileDelta without file_digests is refused
            legacy_delta = BulkFileDelta("legacy", [(str(f2), "old two\r\n", "new two\r\n")])
            self.assertFalse(app._apply_delta(legacy_delta, reverse=True, refresh_ui=False))

            # 4) Conditional write_atomic_encoded rejects mismatched expected_source_sha256
            with self.assertRaises(ExternalFileModifiedError):
                write_atomic_encoded(f2, "other", expected_source_sha256="0" * 64)

    def test_w4b_flush_gate_structural_snapshot_rollback_and_prune_mixed_bulk(self):
        """S04-B02/B12/B21/B22: Failed flush blocks Undo, sync_manager error rolls back snapshot delta, prune_file drops whole mixed BulkFileDelta."""
        from core.story_ast import BoxSnapshot
        from core.undo_journal import BoxSnapshotReplaceDelta, BulkFileDelta

        with tempfile.TemporaryDirectory(prefix="misora_w4b_") as td:
            root = Path(td)
            fp = (root / "story.v2.txt").resolve()
            other = (root / "other.txt").resolve()
            doc = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Peco", "Orig"])])
            app = self._make_base_app(root)
            app.current_file_path = fp
            app.current_doc = doc
            app.open_documents = {
                fp: {"doc": doc, "dirty": False, "locked_box_uids": set(),
                     "original_jp_by_uid": {doc.boxes[0].uid: "OrigJP"}, "modified_box_uids": set()}
            }
            app._original_jp_by_uid = {doc.boxes[0].uid: "OrigJP"}
            app._ensure_delta_target_active = Mock(return_value=True)
            app._resync_box_indices_from_uids = Mock()
            app.undo_journal.set_active_file(str(fp))

            # 1) Failed active flush blocks on_undo before popping stack
            snap_old = BoxSnapshot("Peco", "", "print", ["Orig"])
            snap_new = BoxSnapshot("Peco", "", "print", ["New"])
            delta = BoxSnapshotReplaceDelta(0, snap_old, snap_new, file_path=str(fp))
            app.undo_journal.record(delta, label="Replace Box")
            app._flush_active_widget = Mock(return_value=False)
            app.on_undo()
            self.assertEqual(app.undo_journal.get_undo_depth(fp), 1)

            # 2) sync_manager.register_jp_key failure inside BoxSnapshotReplaceDelta rolls back AST + metadata
            sync_mgr = Mock()
            sync_mgr.unregister_jp_keys = Mock()
            sync_mgr.register_jp_key = Mock(side_effect=[RuntimeError("sync boom"), None])
            app.sync_manager = sync_mgr
            with self.assertRaises(RuntimeError):
                app._apply_delta(delta, reverse=False, refresh_ui=False)
            self.assertEqual(doc.boxes[0].clean_text, "Orig")
            self.assertIn(doc.boxes[0].uid, app._original_jp_by_uid)

            # 3) prune_file(other) drops whole mixed BulkFileDelta from fp's stack (never partial)
            app.undo_journal.record(BulkFileDelta("Bulk", [(str(fp), "a", "b"), (str(other), "c", "d")]))
            app.undo_journal.prune_file(str(other))
            state = app.undo_journal._get_state(str(fp))
            self.assertFalse(any(isinstance(d, BulkFileDelta) for op in state.undo_stack for d in op.deltas))

    def test_w4c_render_ownership_continuous_speaker_folder_and_case_aliases(self):
        """S04-B03/B09/B10/B11/B19/B20: Partial render unowned, cross-box fallback removed, speaker error returns False, folder count/scope guarded."""
        with tempfile.TemporaryDirectory(prefix="misora_w4c_") as td:
            root = Path(td)
            fp = (root / "Story.txt").resolve()
            doc = StoryDocument([
                Record(cmd_id=6, cmd_name="print", args=["Peco", "Box1"]),
                Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Box2"]),
            ])
            app = self._make_base_app(root)
            app.current_file_path = fp
            app.current_doc = doc
            app.current_box_idx = 0

            # 1) S04-B10: Cross-box mismatch rejected even if widget.edit_modified() is True
            class _ModText(_Text):
                def edit_modified(self, *_a):
                    return True
            app.txt_dialogue = _ModText("Box1 edited")
            app._stamp_widget_owner("dialogue", app._expected_widget_owner("dialogue"))
            self.assertTrue(app._widget_owner_matches("dialogue"))
            app.current_box_idx = 1
            self.assertFalse(app._widget_owner_matches("dialogue"))

            # 2) S04-B09: Speaker commit exception in _flush_active_widget returns False
            app.current_box_idx = 0
            app.entry_speaker = object()
            app.focus_get = Mock(return_value=app.entry_speaker)
            app._is_widget_in_speaker_popup = Mock(return_value=False)
            app._close_speaker_autocomplete = Mock()
            app.speaker_var = _Value("NewSpeaker")
            app.is_box_locked = Mock(return_value=False)
            app._stamp_widget_owner("speaker", app._expected_widget_owner("speaker"))
            app._commit_speaker_edit = Mock(side_effect=RuntimeError("speaker boom"))
            with patch.object(misora.messagebox, "showerror", return_value=None):
                self.assertFalse(app._flush_active_widget())

            # 3) S04-B11: Compiled/disabled txt_continuous is never flushed
            app.current_doc = None
            app.var_continuous_view.set(True)
            app.var_preview_compiled.set(True)
            app.txt_continuous = _Text("compiled view")
            app.focus_get = Mock(return_value=None)
            app._commit_widget_edit = Mock()
            self.assertTrue(app._flush_active_widget())
            app._commit_widget_edit.assert_not_called()

            # 4) S04-B19: _save_active_document_state resolves Windows case alias
            upper_k = Path(str(fp).upper())
            app.open_documents = {upper_k: {"dirty": False, "plain_text": ""}}
            app.current_file_path = Path(str(fp).lower())
            app._plain_text_content = "updated"
            app.is_dirty = True
            app._save_active_document_state = misora.MisoraApp._save_active_document_state.__get__(app)
            with patch.object(misora.os.path, "normcase", ntpath.normcase):
                app._save_active_document_state()
            self.assertTrue(app.open_documents[upper_k]["dirty"])
            self.assertEqual(app.open_documents[upper_k]["plain_text"], "updated")

            # 5) S04-B20: _process_opened_folder keeps scope unchanged when 0 files open
            (root / "one.txt").write_text("x", encoding="utf-8")
            (root / "two.txt").write_text("y", encoding="utf-8")
            app.scope_var.set("project")
            app._sync_scope_widgets = Mock()
            app._save_user_prefs = Mock()
            app._check_batch_safety = Mock(return_value=True)
            app.open_file = Mock(return_value=False)
            with patch.object(misora.messagebox, "askyesnocancel", return_value=True):
                app._process_opened_folder(root, source_label="Test")
            self.assertEqual(app.scope_var.get(), "project")

    def test_w4d_text_conflict_cache_miss_bookkeeping_raw_and_cut(self):
        """S04-B05/B06/B07/B15/B16/B17: Text conflict preflight, strict cache-miss recovery, isolated bookkeeping, Raw/Cut rollback."""
        with tempfile.TemporaryDirectory(prefix="misora_w4d_") as td:
            root = Path(td)
            fp = (root / "notes.txt").resolve()
            fp.write_bytes(b"\xef\xbb\xbfhello\r\n")
            app = self._make_base_app(root)
            app.current_file_path = fp
            app.current_doc = None
            app.is_bundle_file = False
            app.txt_dialogue = _Text("edited")
            app.txt_continuous = _Text("")
            app.var_continuous_view.set(False)
            app.var_preview_compiled.set(False)
            app._get_backup_dir.return_value = None

            # 1) S04-B17: Cache miss recovers BOM/CRLF strictly; missing source on cache miss refuses save
            app.open_documents = {}
            self.assertTrue(app.on_save())
            self.assertEqual(fp.read_bytes(), b"\xef\xbb\xbfedited")

            missing_fp = (root / "missing.txt").resolve()
            app.current_file_path = missing_fp
            with patch.object(misora.messagebox, "showerror", return_value=None):
                self.assertFalse(app.on_save())
            self.assertFalse(missing_fp.exists())

            # 2) S04-B05: External text edit prompts Cancel/Overwrite; Overwrite binds to reviewed version
            app.current_file_path = fp
            init_fp = misora.compute_file_fingerprint(fp)
            app.open_documents = {
                fp: {"doc": None, "encoding": "utf-8", "has_bom": True, "newline": "\r\n",
                     "dirty": True, "plain_text": "edited", "saved_text": "edited",
                     "source_fingerprint": init_fp}
            }
            fp.write_bytes(b"\xef\xbb\xbfexternal\r\n")
            with patch.object(misora.messagebox, "askyesnocancel", return_value=None):
                self.assertFalse(app.on_save())
            self.assertEqual(fp.read_bytes(), b"\xef\xbb\xbfexternal\r\n")

            # 3) S04-B15: Preflight exception restores stale_disk_diverged
            app.open_documents[fp]["stale_disk_diverged"] = True
            app._handle_stale_disk_diverged_before_save = Mock(side_effect=RuntimeError("preflight boom"))
            with patch.object(misora.messagebox, "showerror", return_value=None):
                self.assertFalse(app.on_save())
            self.assertTrue(app.open_documents[fp]["stale_disk_diverged"])
            app._handle_stale_disk_diverged_before_save = misora.MisoraApp._handle_stale_disk_diverged_before_save.__get__(app)
            app.open_documents[fp]["stale_disk_diverged"] = False

            # 4) S04-B16: Post-write bookkeeping error does NOT report Save Failed
            app.open_documents[fp]["source_fingerprint"] = misora.compute_file_fingerprint(fp)
            app._record_saved_checkpoint = Mock(side_effect=RuntimeError("cp boom"))
            with patch.object(misora.messagebox, "showerror", return_value=None) as err_box:
                self.assertTrue(app.on_save())
                err_box.assert_not_called()

            # 5) S04-B06 & S04-B07: Raw entry blocks on failed flush; save_project preserves dirty raw draft on Cancel; cut rolls back on journal error
            doc = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Peco", "Hello"])])
            app.current_doc = doc
            app.txt_raw = _Text("#!priconne-story\nprint#6\nPeco\nChanged\n")
            app._flush_active_widget = Mock(return_value=False)
            app._raw_edit_mode = False
            app.on_enter_raw_edit_mode()
            self.assertFalse(app._raw_edit_mode)

            app._raw_edit_mode = True
            app._flush_active_widget = Mock(return_value=True)
            with patch.object(misora.messagebox, "askyesnocancel", return_value=None):
                self.assertFalse(app.save_project(root / "proj.misora"))
            self.assertTrue(app._raw_edit_mode)

            app._selected_boxes = {0}
            app.is_box_locked = Mock(return_value=False)
            app.on_box_copy = Mock(return_value=True)
            app._resync_box_indices_from_uids = Mock()
            app.sync_manager = Mock()
            app.undo_journal.record = Mock(side_effect=RuntimeError("journal boom"))
            app.on_box_cut()
            self.assertEqual(len(doc.boxes), 1)
            app.sync_manager.unregister_jp_keys.assert_not_called()

    def test_w4e_prescan_base_exception_and_grab_failure_cleanup(self):
        """S04-B23: Worker BaseException does not hang run_scan; _wait cleans up on grab_set TclError."""
        import tkinter as tk
        from ui import replace_prescan_dialog as prescan

        class _CustomBase(BaseException):
            pass

        parent = SimpleNamespace(_test_bypass_dialogs=True)
        with self.assertRaises(_CustomBase):
            prescan.run_scan(parent, lambda _stopped: (_ for _ in ()).throw(_CustomBase("boom")))

        # Verify _wait cleans up window and restores prior grab when grab_set raises TclError
        prev_grab = Mock()
        prev_grab.winfo_exists.return_value = True
        fake_parent = Mock()
        fake_parent.grab_current.return_value = prev_grab
        fake_parent.winfo_rootx.return_value = 0
        fake_parent.winfo_rooty.return_value = 0
        fake_parent.winfo_width.return_value = 800
        fake_parent.winfo_height.return_value = 600

        fake_win = Mock()
        fake_win.winfo_reqwidth.return_value = 200
        fake_win.winfo_reqheight.return_value = 100
        fake_win.winfo_exists.return_value = True
        fake_win.grab_set.side_effect = tk.TclError("grab failed")
        cancelled = []
        with self.assertRaises(tk.TclError):
            prescan._wait(fake_parent, fake_win, lambda: cancelled.append(True), Mock())
        self.assertEqual(cancelled, [True])
        fake_win.destroy.assert_called()
        prev_grab.grab_set.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
