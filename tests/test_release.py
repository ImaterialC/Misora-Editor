"""Offline delivery contracts."""
import json
import os
import unittest
from datetime import date
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from tests.run_tier import classify_path, resolve_tier
from tools.release import read_repo_version
from tools.release import misora_announce, release_notes

from tools.release.misora_announce import greeting, payload, send, units
from tools.release.release_notes import context


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.meta = {"tag": "v2.0.0", "previous": "v1.9.9", "context": context("critical fix"),
                         "release": "https://example.org/release", "download": "https://example.org/app.exe",
                         "compare": "https://example.org/compare", "highlights": ["🌸" * 500] * 4, "note": "🌸" * 500}

    @patch.dict(os.environ, {"MISORA_MESSAGE": "@everyone", "MISORA_DISCORD_ROLE_ID": ""})
    def test_unicode_and_mentions(self):
        message = payload(self.meta, date(2027, 1, 1))
        self.assertLessEqual(units(message["content"]), 2000)
        self.assertIn("Important update", message["content"])
        for name in ("release", "download", "compare"):
            self.assertIn(self.meta[name], message["content"])
        self.assertEqual(message["allowed_mentions"], {"parse": [], "roles": []})

    @patch.dict(os.environ, {"MISORA_MESSAGE": ""})
    def test_contexts(self):
        data = json.loads(Path(misora_announce.__file__).with_name("misora_greetings.json").read_text("utf-8"))
        phrases = {key: entry["en"] for key, entry in data["serifu"].items()}
        for text, expected in (("critical", "Critical"), ("major", "Major"), ("UI", "UI"),
                               ("MTL", "MTL"), ("story CLI", "AutoStory"), ("fix", "Bugfix"),
                               ("maintenance", "Maintenance"), ("Discord", "Discord"), ("other", "Default")):
            self.meta["context"] = context(text)
            self.assertEqual(self.meta["context"], expected)
            message = greeting(self.meta, date(2027, 2, 1))
            self.assertTrue(message.strip())
            self.assertIn("Yui", greeting(self.meta, date(2027, 4, 5)))
            self.assertTrue(any(message.startswith(s.format(**phrases)) for s in data["contexts"][expected]))

    def test_version_and_tag_formats(self):
        for version in ("1.6.10", "1.6.10.1", "1.7.0-rc1"):
            with patch.object(Path, "read_text", return_value=f'__version__ = "{version}"'):
                if version == "1.6.10":
                    self.assertEqual(read_repo_version(), version)
                else:
                    with self.assertRaises(ValueError):
                        read_repo_version()
            with patch.object(release_notes, "git", return_value=f"vbad\nv{version}"):
                self.assertEqual(release_notes.previous_tag(), "v" + version)
        for version in ("1.6", "v1.6.10", "1.6.10-", "1.2.3.4.5"):
            with patch.object(Path, "read_text", return_value=f'__version__ = "{version}"'):
                with self.assertRaises(ValueError):
                    read_repo_version()

        for extra in ('__version__ = "1.6.11"', '__version__ = "bad"'):
            with patch.object(Path, "read_text", return_value='__version__ = "1.6.10"\n' + extra):
                with self.assertRaises(ValueError):
                    read_repo_version()

    @patch.dict(os.environ, {"RELEASE_PUSH": "true"})
    @patch("tools.release.read_repo_version", return_value="1.6.10")
    @patch("tools.release.git")
    @patch("tests.run_tier.detect_changed_files")
    def test_release_requires_full_tier_on_index_followup(self, changed, git, reader):
        changed.return_value = ["docs/architecture/MISORA_SYMBOL_INDEX.md"]
        git.return_value = ""
        self.assertEqual(resolve_tier("auto", "base")[0], "2")
        git.assert_called_once_with("tag", "--list", "v1.6.10")
        git.return_value = "v1.6.10"
        self.assertEqual(resolve_tier("auto", "base")[0], "0")
        self.assertEqual(resolve_tier("2", None)[0], "2")
        for paths in (None, ["__init__.py", "docs/a.md"], ["docs/a.md", "__init__.py"]):
            changed.return_value = paths
            self.assertEqual(resolve_tier("auto", "base")[0], "2")

    @patch.dict(os.environ, {"RELEASE_PUSH": "false"})
    def test_unknown_base_cannot_certify_smoke(self):
        for base in (None, "0" * 40):
            self.assertEqual(resolve_tier("auto", base), ("2", None))

    def test_tier_routing(self):
        for path in ("__init__.py", "misora.py", "core/mecab/formatter.py", "core/search_engine.py",
                     "core/inject_workflow.py", "tools/generate_symbol_index.py", ".github/workflows/release.yml"):
            self.assertEqual(classify_path(path), 2, path)
        self.assertEqual(classify_path("requirements-dev.txt"), 1)
        self.assertEqual(classify_path("docs/Requirements-CI.TXT"), 1)
        self.assertEqual(classify_path("docs/release.md"), 0)

    @patch.dict(os.environ, {"MISORA_DISCORD_WEBHOOK": "https://discord.com/api/webhooks/123/test"})
    @patch.object(misora_announce.time, "sleep")
    @patch.object(misora_announce, "build_opener")
    def test_retry_only_rate_limits(self, build, sleep):
        post = build.return_value.open
        post.return_value = BytesIO(b'{"id":"1"}')
        send({})
        self.assertEqual(post.call_count, 1)
        post.reset_mock()
        post.side_effect = [BytesIO(b'{}')]
        with self.assertRaises(SystemExit):
            send({})
        self.assertEqual(post.call_count, 1)
        sleep.assert_not_called()
        post.reset_mock()
        post.side_effect = [HTTPError("", 429, "", {"Retry-After": "invalid"}, None), BytesIO(b'{"id":"2"}')]
        send({})
        sleep.assert_called_once_with(1.0)
        sleep.reset_mock()
        post.reset_mock()
        post.side_effect = [HTTPError("", 429, "", {"Retry-After": "12"}, None), BytesIO(b'{"id":"123"}')]
        send({})
        sleep.assert_called_once_with(10.0)
        self.assertEqual(post.call_count, 2)
        for failure in (HTTPError("", 500, "", {}, None), OSError(), TimeoutError()):
            post.reset_mock()
            sleep.reset_mock()
            post.side_effect = failure
            with self.assertRaises(SystemExit):
                send({})
            self.assertEqual(post.call_count, 1)
            sleep.assert_not_called()
        post.reset_mock()
        post.side_effect = [HTTPError("", 429, "", {}, BytesIO(b'{"retry_after":0.1}')) for _ in range(3)]
        with self.assertRaises(SystemExit):
            send({})
        self.assertEqual(post.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        sleep.assert_called_with(0.5)

    @patch.dict(os.environ, {}, clear=True)
    def test_missing_webhooks_skip_delivery(self):
        with patch.object(misora_announce, "build_opener") as opener:
            send({})
            opener.assert_not_called()

    @patch.dict(os.environ, {"MISORA_DISCORD_WEBHOOK": "https://example.org/invalid"})
    def test_invalid_destination(self):
        with patch("tools.release.misora_announce.build_opener") as opener:
            with self.assertRaises(SystemExit):
                send({})
            opener.assert_not_called()
