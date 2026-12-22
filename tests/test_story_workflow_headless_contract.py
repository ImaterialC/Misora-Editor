"""Pure-stdlib contracts for the Story CLI v2 packet and worker boundary."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from core.story_worker import audit, auto_fix, decode, encode, hygiene


def packet() -> dict:
    return {
        "batch": "20261222-0000000000-1234567",
        "meta": {"title": "Kururu Christmas", "subtitle": "Holiday episode", "summary": "A story"},
        "canonical": {"meta.title": [["Kururu", "character"]]},
        "errors": {"1": ["Knight-chan"]},
        "boxes": [[1, "Mimi", ["Hello, Hero-san!", "Come along!"]],
                  [2, "Narrator", "Mimi says the story begins."]],
    }


def answer(p: dict, *, title="Kururu Christmas", first=None, second="Mimi says the story begins.") -> dict:
    return {"batch": p["batch"], "meta": {"title": title, "subtitle": "Holiday episode", "summary": "A story"},
            "t": {"1": [first or "Hello, Hero-san!", "Come along!"], "2": second}}


class StoryCliV2WorkerContract(unittest.TestCase):
    def test_json_is_bounded_duplicate_safe_and_canonical(self) -> None:
        self.assertEqual(decode(encode({"ok": "✓"})), {"ok": "✓"})
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            decode(b'{"x":1,"x":2}')
        with self.assertRaisesRegex(ValueError, "8 MiB"):
            decode(b" " * (8 * 1024 * 1024 + 1))

    def test_auto_fix_only_normalizes_plain_text(self) -> None:
        self.assertEqual(auto_fix("Hello , world, [tag] A."), "Hello, world, [tag] A.")

    def test_valid_multisegment_packet_preserves_layout(self) -> None:
        p = packet()
        result, errors = audit(p, answer(p))
        self.assertEqual(errors, {})
        self.assertEqual(result["t"]["1"], ["Hello, Hero-san!", "Come along!"])
        self.assertEqual(result["meta"]["title"], "Kururu Christmas")

    def test_audit_rejects_name_avoid_japanese_notes_tags_and_echo(self) -> None:
        p = packet()
        cases = (
            (answer(p, title="Cleuru Christmas"), "expected Kururu"),
            (answer(p, first="Hello, Knight-chan!"), "glossary avoid"),
            (answer(p, first="こんにちは"), "Japanese remains"),
            (answer(p, first="TL Note: fill this"), "dummy/note"),
            (answer(p, first="[rub:]broken[/rub]"), "tags/variables"),
            (answer(p, first="Hello, Hero-san!", second="Mimi says the story begins."), None),
        )
        for candidate, expected in cases:
            with self.subTest(expected=expected):
                _, errors = audit(p, candidate)
                if expected:
                    self.assertTrue(any(expected in value for value in errors.values()), errors)

    def test_unchanged_japanese_and_duplicate_collapse_hold(self) -> None:
        p = packet()
        p["meta"] = {}
        p["boxes"] = [[1, "Mimi", "こんにちは"], [2, "Mimi", "さようなら"],
                       [3, "Mimi", "おはよう"]]
        p["canonical"] = {}
        repeated = {"batch": p["batch"], "meta": {}, "t":
                    {"1": "This is the same translation.", "2": "This is the same translation.",
                     "3": "This is the same translation."}}
        result, errors = audit(p, repeated)
        self.assertEqual(set(errors.values()), {"duplicate collapse"})
        self.assertEqual(set(result["hold"]), {"1", "2", "3"})
        repeated["t"]["1"] = "こんにちは"
        self.assertIn("unchanged", audit(p, repeated)[1]["1"])

    def test_single_hold_result_keeps_other_episode_available(self) -> None:
        p = packet()
        bad = answer(p, first="まだ日本語")
        result, errors = audit(p, bad)
        self.assertIn("1", errors)
        self.assertIn("2", result["t"])
        self.assertEqual(result["hold"]["1"], "Japanese remains")

    def test_worker_hygiene_rejects_stray_script_and_git_config_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "packets").mkdir()
            (root / "results").mkdir()
            worker = Path(__import__("core.story_worker", fromlist=["__file__"]).__file__)
            (root / "worker.py").write_bytes(worker.read_bytes())
            (root / "ASSIGNMENT.json").write_text("{}", encoding="utf-8")
            (root / "PROMPT.txt").write_text("", encoding="utf-8")
            assignment = {"ids": ["1234567"], "worker": __import__("core.story_worker", fromlist=["digest"]).digest(worker.read_bytes())}
            (root / "stray.py").write_text("pass", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unexpected job entry"):
                hygiene(root, assignment)

        env = os.environ.copy()
        for key in tuple(env):
            if key.startswith("GIT_CONFIG_"):
                env.pop(key)
        probe = subprocess.run([sys.executable, "-B", "-c", "import os; assert not any(k.startswith('GIT_CONFIG_') for k in os.environ)"],
                               env=env, capture_output=True, check=False)
        self.assertEqual(probe.returncode, 0, probe.stderr.decode(errors="replace"))

    def test_fresh_worker_import_has_no_tk_or_unitypy(self) -> None:
        code = "import sys; import core.story_worker; assert 'tkinter' not in sys.modules and 'UnityPy' not in sys.modules"
        probe = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True)
        self.assertEqual(probe.returncode, 0, probe.stderr.decode(errors="replace"))


if __name__ == "__main__":
    unittest.main()
