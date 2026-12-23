"""Headless integration contracts for the LipSyncOthers desktop editor adapter."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import misora
from core import bundle_io, search_engine
from core.lipsync_others import LipSyncOthersDocument, UnsupportedLipSyncBundleError
from core.monobehaviour_io import MonoBehaviourNotFoundError


def _document() -> LipSyncOthersDocument:
    return LipSyncOthersDocument.from_typetree(
        {
            "m_Name": "lipsync_love_1001",
            "recordList": [
                {
                    "voice_id": 1001,
                    "lines": "こんにちは\\nお元気ですか？",
                    "time": 1.0,
                    "is_enable": 1,
                    "face": [],
                }
            ],
        },
        filename="lipsyncothers_lipsync_love_1001.unity3d",
    )


class TestLipSyncEditorIntegration(unittest.TestCase):
    def test_bundle_adapter_falls_back_only_for_missing_textasset(self) -> None:
        path = Path("fixture.unity3d")
        doc = _document()
        env, obj = object(), object()
        with (
            mock.patch.object(misora, "load_bundle_story", side_effect=bundle_io.NoTextAssetBundleError("no TextAsset")),
            mock.patch.object(
                misora,
                "load_bundle_lipsync_with_fingerprint",
                return_value=(doc, env, obj, doc.meta.asset_name, object()),
            ) as lipsync_load,
        ):
            loaded = misora.MisoraApp._load_supported_bundle(path)
        self.assertEqual(loaded, (doc, env, obj, "lipsync_love_1001", "lipsync_others"))
        lipsync_load.assert_called_once_with(path, require_japanese=False)

        for exc in (RuntimeError("load failure"), bundle_io.BundleIOError("bad story bundle")):
            with (
                mock.patch.object(misora, "load_bundle_story", side_effect=exc),
                mock.patch.object(misora, "load_bundle_lipsync_with_fingerprint") as lipsync_load,
                self.assertRaises(type(exc)),
            ):
                misora.MisoraApp._load_supported_bundle(path)
            lipsync_load.assert_not_called()

    def test_read_only_speaker_context_and_structural_guard(self) -> None:
        doc = _document()
        calls: list[tuple[str, str]] = []
        app = SimpleNamespace(
            current_doc=doc,
            _is_lipsync_doc=misora.MisoraApp._is_lipsync_doc,
            _lipsync_context_tag=lambda current: misora.MisoraApp._lipsync_context_tag(current),
            entry_speaker=SimpleNamespace(config=lambda **kw: calls.append(("entry", kw["state"]))),
            btn_speaker_dropdown=SimpleNamespace(config=lambda **kw: calls.append(("button", kw["state"]))),
            speaker_var=SimpleNamespace(set=lambda value: calls.append(("speaker", value))),
            _clear_widget_owners=lambda name: calls.append(("owners", name)),
            show_toast=lambda value: calls.append(("toast", value)),
        )
        misora.MisoraApp._sync_speaker_controls_for_doc(app, doc, doc.boxes[0])
        self.assertEqual(calls[:3], [("entry", "disabled"), ("button", "disabled"), ("speaker", "[lipsync_love_1001]")])
        self.assertEqual(doc.boxes[0].speaker, "")
        self.assertTrue(misora.MisoraApp._reject_unsupported_structural_op(app, "New"))
        self.assertEqual(len(doc.boxes), 1)

    def test_search_fallback_snapshot_and_silent_skip(self) -> None:
        eng = search_engine.ProjectSearchEngine()
        doc = _document()
        snapshot = LipSyncOthersDocument.from_typetree(
            doc.to_typetree(), asset_name=doc.meta.asset_name, filename=doc.meta.filename
        )
        opts = search_engine.SearchOptions(query="お元気", include_bundles=True)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lipsyncothers_lipsync_love_1001.unity3d"
            path.write_bytes(b"placeholder")
            hits = eng.search_file(path, opts, doc=snapshot)
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0].file_type, "lipsync_bundle")
            self.assertEqual(hits[0].speaker, "[lipsync_love_1001]")

            env = object()
            with (
                mock.patch.object(search_engine, "load_bundle_story", side_effect=bundle_io.NoTextAssetBundleError("no TextAsset")),
                mock.patch.object(search_engine, "load_bundle_subtitle", side_effect=MonoBehaviourNotFoundError("not SubtitleData")),
                mock.patch.object(search_engine, "load_bundle_lipsync", return_value=(doc, env, object(), doc.meta.asset_name)),
                mock.patch.object(search_engine, "dispose_unity_env") as dispose,
            ):
                hits = eng.search_file(path, opts)
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0].file_type, "lipsync_bundle")
            dispose.assert_called_once_with(env)

            errors: list[tuple[Path, str]] = []
            skipped: list[tuple[Path, str]] = []
            with (
                mock.patch.object(search_engine, "load_bundle_story", side_effect=bundle_io.NoTextAssetBundleError("no TextAsset")),
                mock.patch.object(search_engine, "load_bundle_subtitle", side_effect=MonoBehaviourNotFoundError("not SubtitleData")),
                mock.patch.object(search_engine, "load_bundle_lipsync", side_effect=UnsupportedLipSyncBundleError("dummy/empty")),
            ):
                hits = eng.search_file(
                    path,
                    opts,
                    on_error=lambda fp, msg: errors.append((fp, msg)),
                    on_skipped_lipsync=lambda fp, msg: skipped.append((fp, msg)),
                )
            self.assertEqual(hits, [])
            self.assertEqual(errors, [])
            self.assertEqual(len(skipped), 1)

    def test_rule22_core_import_remains_lazy(self) -> None:
        code = (
            "import sys, core; "
            "assert 'UnityPy' not in sys.modules; "
            "assert 'tkinter' not in sys.modules"
        )
        subprocess.run([sys.executable, "-B", "-c", code], check=True, capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
