"""Desktop glossary behavior with disposable native catalogues."""
import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from core.glossary_v4 import load
from core.glossary_v4.desktop import (
    GlossaryConfig, GlossarySessionStore, prepare_story_glossary_export,
    verify_and_restore_response,
)
from core.glossary_v4.desktop_story import (
    build_live_target_snapshots, stage_glossary_candidates, scan_story_doc_xu003,
)
from core.glossary_v4.validation import _SUPPORTED_PLACEHOLDER, _SUPPORTED_RULE_PATTERN
from core.story_ast import Record, StoryDocument

class DesktopGlossaryTests(unittest.TestCase):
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

    def story(self):
        return StoryDocument([
            Record(0, "print", ["Mira", "ミラ"]),
            Record(0, "print", ["Mira", "ちゃん"]),
        ])

    def export(self, doc, store):
        return prepare_story_glossary_export(
            doc, self.g, document_lifetime_id="doc", store=store,
            locked_indices=set(), header_text="",
        )

    def test_preferences(self):
        self.assertFalse(GlossaryConfig().is_armed)
        self.assertFalse(GlossaryConfig.from_dict(
            {"enabled": True, "glossary_path": "old.json", "glossary_dir": str(self.root)}
        ).is_armed)
        cfg = GlossaryConfig.from_dict({"enabled": True, "glossary_dir": str(self.root)})
        self.assertTrue(cfg.is_armed)
        cfg.validate()
        self.assertFalse(GlossaryConfig.from_dict({"enabled": True, "glossary_dir": "old.json"}).is_armed)

    def test_export_restore_stage(self):
        doc, store = self.story(), GlossarySessionStore()
        plan = self.export(doc, store)
        store.publish_generation(plan.generation)
        nonce = plan.generation.generation_nonce
        live = build_live_target_snapshots(doc, locked_indices=set())
        result = verify_and_restore_response(
            f"GLOSS-SESSION: {nonce}\n@@#1|Mira\nHello",
            generation=plan.generation, live_targets_by_uid=live,
        )
        self.assertTrue(result.ok, result.hard_errors)
        staged, uids = stage_glossary_candidates(doc, result.changed_candidates, locked_indices=set())
        self.assertEqual(staged.boxes[0].clean_text, "Hello")
        self.assertNotEqual(doc.boxes[0].clean_text, "Hello")
        store.consume_targets("doc", nonce, uids)
        replay = verify_and_restore_response(
            f"GLOSS-SESSION: {nonce}\n@@#1|Mira\nHello",
            generation=store.get_generation("doc") or replace(plan.generation, remaining_target_uids=frozenset()),
            live_targets_by_uid=live,
        )
        self.assertFalse(replay.ok)

    def test_stale_and_wrong_nonce(self):
        doc, store = self.story(), GlossarySessionStore()
        gen = self.export(doc, store).generation
        live = build_live_target_snapshots(doc, locked_indices=set())
        self.assertFalse(verify_and_restore_response(
            "GLOSS-SESSION: wrong\n@@#1|Mira\nHello",
            generation=gen, live_targets_by_uid=live,
        ).ok)
        doc.inject_box(0, None, "changed")
        self.assertFalse(verify_and_restore_response(
            f"GLOSS-SESSION: {gen.generation_nonce}\n@@#1|Mira\nHello",
            generation=gen, live_targets_by_uid=build_live_target_snapshots(doc, locked_indices=set()),
        ).ok)