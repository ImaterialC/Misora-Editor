"""Functional tests for native glossary assignments."""
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from core.glossary_v4 import Assignment, UnitNameComposer, load, state_digest, units
from core.glossary_v4.validation import _SUPPORTED_PLACEHOLDER, _SUPPORTED_RULE_PATTERN
from core.glossary_v4.masking import PROTECTED_SPAN_RE
from core.glossary_v4.worker import ADAPTER, ADAPTER_V1, ADAPTER_V2
from core.story_worker import protect_equals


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

    def test_snapshot_bytes_and_missing_domain(self):
        path = self.root / "characters.json"
        path.write_bytes(path.read_bytes() + b"\n")
        self.assertNotEqual(self.g.digest, load(self.root).digest)
        self.assertEqual(self.g.character(1001)["en"], "Mira")
        path.unlink()
        with self.assertRaises(ValueError):
            load(self.root)

    def test_name_composition(self):
        composer = UnitNameComposer(self.g)
        self.assertEqual(composer.compose("\u30df\u30e9"), "Mira")
        with self.assertRaises(KeyError):
            composer.compose("\u30df\u30e9\uff08unknown\uff09")

    def test_structured_counts_and_changed_key(self):
        source = "\u30df\u30e9\u306f\u6765\u305f\u3002\u30df\u30e9\u306f\u5e30\u308b\u3002"
        job = Assignment(self.g)
        job.add(1, source, context="ui")
        token = "[[G_F_1001]]"
        self.assertIn("hold", job.finish(1, source + "!", token))
        self.assertIn("hold", job.finish(1, source, token))
        self.assertEqual(job.finish(1, source, token + ", " + token)["value"], "Mira, Mira")

    def test_replay_and_duplicate_line_ids(self):
        job = Assignment(self.g)
        job.add(1, "\u30df\u30e9", speaker=1001)
        with self.assertRaises(ValueError):
            job.add("1", "another line")
        state = job.dump_state()
        replay = Assignment.from_state(self.g, state, expected_digest=state_digest(state))
        self.assertEqual(replay.payload(), job.payload())
        self.assertEqual(replay.finish(1, "\u30df\u30e9", "[[G_F_1001]]")["value"], "Mira")

    def test_replay_after_database_removal(self):
        db = self.root / "units.db"
        with closing(sqlite3.connect(db)) as conn:
            conn.executescript("""
                CREATE TABLE unit_data (unit_id INTEGER, unit_name TEXT, kana TEXT);
                CREATE TABLE unit_profile (unit_id INTEGER, voice TEXT);
            """)
            conn.execute("INSERT INTO unit_data VALUES (?, ?, ?)", (100101, "\u30df\u30e9", "mira"))
            conn.commit()
        job = Assignment(self.g, units.resolve(db, self.g))
        job.add(1, "\u30df\u30e9", unit=100101)
        state = job.dump_state()
        db.unlink()
        replay = Assignment.from_state(self.g, state, expected_digest=state_digest(state))
        self.assertEqual(replay.payload(), job.payload())
        self.assertEqual(replay.finish(1, "\u30df\u30e9", "[[G_F_1001]]")["value"], "Mira")

    def test_setup_uses_snapshot_count_and_reports_loader_failures(self):
        from unittest.mock import patch
        from core.setup_wizard import validate_glossary_v4_folder

        self.assertEqual(validate_glossary_v4_folder(self.root).entry_count, self.g.entry_count)
        with patch("core.setup_wizard.load_glossary_v4_directory",
                   side_effect=[object(), RuntimeError("resolution loop")]):
            self.assertFalse(validate_glossary_v4_folder(self.root).ok)
            self.assertIn("resolution loop", validate_glossary_v4_folder(self.root).error)

    def test_url_adapter_replay(self):
        source = "ミラ https://example.org/ミラ。ミラ"
        self.assertEqual(PROTECTED_SPAN_RE.findall(source), ["https://example.org/ミラ"])
        for adapter in (ADAPTER_V1, ADAPTER_V2, ADAPTER):
            job = Assignment(self.g, adapter=adapter)
            job.add("line", source)
            masked = json.loads(job.payload())["lines"]["line"]["text"]
            self.assertEqual(masked.count("G_F_"), 2 if adapter == ADAPTER else 3)
            state = job.dump_state()
            replay = Assignment.from_state(self.g, state, expected_digest=state_digest(state))
            self.assertEqual(job.payload(), replay.payload())

    def test_snapshot_limit_includes_envelope(self):
        from unittest.mock import patch
        from core.glossary_v4 import catalog

        digest, data = catalog.export_snapshot_bundle(self.root)
        path = self.root / "snapshot.bin"
        path.write_bytes(data)
        with patch.object(catalog, "MAX_BUNDLE_BYTES", len(data)):
            self.assertEqual(catalog.export_snapshot_bundle(self.root)[1], data)
            self.assertEqual(catalog.load_snapshot_bundle(path).digest, digest)
        with patch.object(catalog, "MAX_BUNDLE_BYTES", len(data) - 1):
            with self.assertRaisesRegex(ValueError, "Oversized"):
                catalog.export_snapshot_bundle(self.root)
            with self.assertRaisesRegex(ValueError, "Oversized"):
                catalog.load_snapshot_bundle(path)

    def test_color_markup_is_protected_by_versioned_assignment_adapter(self):
        protected_pattern = PROTECTED_SPAN_RE
        raw_source = "[color=ミラ]x[/color][color=FF0000]y[/color] ミラ"
        source = protect_equals(raw_source)
        raw_spans = PROTECTED_SPAN_RE.findall(raw_source)
        escaped_spans = PROTECTED_SPAN_RE.findall(source)
        self.assertEqual(len(raw_spans), 4)
        self.assertEqual(len(escaped_spans), 4)
        self.assertIn("[color=ミラ]", raw_spans)
        self.assertIn("[color\ue000ミラ]", escaped_spans)
        jobs = []
        for index, adapter in enumerate((ADAPTER_V1, ADAPTER_V2, ADAPTER)):
            job = Assignment(self.g, adapter=adapter)
            line_id = f"line-{index}"
            job.add(line_id, source)
            payload = json.loads(job.payload())
            masked = payload["lines"][line_id]["text"]
            self.assertEqual(masked.count("G_T_"), 0)
            self.assertEqual(masked.count("G_F_"), 2 if adapter == ADAPTER_V1 else 1)
            self.assertIn("[color", masked)
            if adapter == ADAPTER:
                self.assertIn("[color\ue000ミラ]", masked)
            jobs.append((job, source))

        v2, source = jobs[1]
        request = json.loads(v2.payload())["lines"]
        line_id, = request
        token = request[line_id]["text"]
        protected = PROTECTED_SPAN_RE.findall(source)
        for mutated in (token.replace("[/color]", "[/b]", 1),
                        token.replace("[color\ue000ミラ]", "[color\ue000000000]", 1)):
            self.assertIn("hold", v2.finish(line_id, source, mutated))
        reordered = (token.replace("[color\ue000ミラ]", "[color\ue000TEMP]", 1)
                     .replace("[color\ue000FF0000]", "[color\ue000ミラ]", 1)
                     .replace("[color\ue000TEMP]", "[color\ue000FF0000]", 1))
        self.assertNotEqual(protected, PROTECTED_SPAN_RE.findall(reordered))
        self.assertIn("hold", v2.finish(line_id, source, reordered))

        # Interleave v1/v2 replay to ensure adapter choice is state-local.
        for job, _source in jobs:
            state = job.dump_state()
            replay = Assignment.from_state(self.g, state, expected_digest=state_digest(state))
            self.assertEqual(replay.payload(), job.payload())
        self.assertIs(PROTECTED_SPAN_RE, protected_pattern)
        with self.assertRaisesRegex(ValueError, "Unknown assignment adapter"):
            Assignment(self.g, adapter="misora-v4-unknown")

    def test_fresh_process_headless_import(self):
        subprocess.run(
            [sys.executable, "-B", "-W", "error::SyntaxWarning", "-c",
             "import sys, core.glossary_v4; "
             "assert not {'tkinter', 'UnityPy', 'jsonschema', 'tiktoken'} & sys.modules.keys()"],
            check=True,
        )
