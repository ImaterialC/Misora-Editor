"""Offline delivery contracts."""
import os
import unittest
from datetime import date
from unittest.mock import patch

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
        for text in ("critical", "major", "UI", "MTL", "story CLI", "fix", "maintenance", "other"):
            self.meta["context"] = context(text)
            self.assertIn("Yui", greeting(self.meta, date(2027, 4, 5)))

    @patch.dict(os.environ, {"MISORA_DISCORD_WEBHOOK": "https://example.org/invalid"})
    def test_invalid_destination(self):
        with patch("tools.release.misora_announce.build_opener") as opener:
            with self.assertRaises(SystemExit):
                send({})
            opener.assert_not_called()
