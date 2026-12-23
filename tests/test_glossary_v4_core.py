"""Functional tests for native glossary assignments."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from core.glossary_v4 import Assignment, load, state_digest, units
from core.glossary_v4.validation import _SUPPORTED_PLACEHOLDER, _SUPPORTED_RULE_PATTERN


class NativeGlossaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        names = "characters nicknames guilds locations terms variants units rules honorifics".split()
        files = {name: name + ".json" for name in names}
        self.write("manifest", {"schema_version": 4, "files": files})
        self.write("characters", [{"id": 1001, "category": "character", "jp": "\u30df\u30e9",
                                  "en": "Mira", "gender": "F", "pronoun": "she",
                                  "gender_status": "verified", "mode": "auto"}])
        for name, category, eid in [("nicknames", "nickname", 2001), ("guilds", "guild", 3001),
                                     ("locations", "term", 4001), ("terms", "term", 4002),
                                     ("variants", "variant", 5001)]:
            row = {"id": eid, "category": category, "jp": name, "en": name}
            if name == "locations":
                row["subtype"] = "location"
            self.write(name, [row])
        self.write("units", {"references": {"100101": 1001}, "exceptions": {}})
        self.write("rules", {"meta": {"role": "test", "updated_at": "2026-12-23", "policy": {},
                                      "id_ranges": {k: [1, 9999] for k in
                                      ("character", "nickname_or_title", "guild", "term_or_location", "variant")},
                                      "placeholder": dict(_SUPPORTED_PLACEHOLDER, tags=["F", "M", "PL", "IT", "U"])},
                             "guardrails": {"forbidden_rhs_patterns": [{"id": "TL_NOTE_LEAK",
                             "pattern": _SUPPORTED_RULE_PATTERN, "reason": "Translator note"}],
                             "protected_contexts": ["Preserve source"]}})
        self.write("honorifics", {"policy": "Preserve", "suffixes": [
            {"slot": "chan", "jp": ["\u3061\u3083\u3093"], "en": "-chan"}],
            "suffix_lexeme_excludes": [], "standalone_or_kinship": []})
        self.g = load(self.root)

    def write(self, name, value):
        (self.root / (name + ".json")).write_text(json.dumps(value), encoding="utf-8")

    def test_snapshot_and_lookup(self):
        self.assertEqual(self.g.character(1001)["en"], "Mira")
        self.assertEqual(self.g.unit(100101), 1001)
        with self.assertRaises(TypeError):
            self.g.character(1001)["en"] = "Changed"
        self.assertEqual(self.g.digest, load(self.root).digest)

    def test_mask_restore_and_replay(self):
        job = Assignment(self.g)
        source = "\u30df\u30e9\u3061\u3083\u3093"
        job.add("s1", source, speaker=1001)
        self.assertIn("[[G_F_1001:chan]]", job.payload())
        state = job.dump_state()
        replay = Assignment.from_state(self.g, state, expected_digest=state_digest(state))
        self.assertEqual(job.payload(), replay.payload())
        self.assertEqual(replay.finish("s1", source, "[[G_F_1001:chan]]")["value"], "Mira-chan")

    def test_ambiguous_and_no_db(self):
        self.assertIsNone(units.resolve(None, self.g, no_db=True))
        job = Assignment(self.g)
        job.add(1, "Hello", review_reason="Ambiguous speaker")
        result = job.finish(1, "Hello", "Hi")
        self.assertEqual(result["value"], "Hi")
        self.assertIn("Ambiguous speaker", result["flags"])

    def test_regex_bypass(self):
        job = Assignment(self.g)
        job.add(1, "r:example")
        self.assertEqual(json.loads(job.payload()), {})
