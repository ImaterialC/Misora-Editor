import unittest
import sys
import os

# Ensure clean imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.glossary_plugin.models import CastBriefingItem, WithheldSpeakerNote, PromptBuildResult
from core.glossary_plugin.context import resolve_story_speaker_evidence, collect_active_cast_briefing, NON_CHARACTER_SPEAKER_LABELS
from core.glossary_plugin.prompt_builder import _sanitize_prose_field, GlossaryLimitError
import core.story_glossary as story_glossary

class TestGlossaryV3DynamicPromptContract(unittest.TestCase):
    def test_non_character_sentinels(self):
        for label in NON_CHARACTER_SPEAKER_LABELS:
            ev = resolve_story_speaker_evidence(label, {}, [])
            self.assertFalse(ev.is_canonical_character)
            self.assertIsNone(ev.canonical_unit_id)

    def test_sanitization_directives(self):
        dirty = "Hello [INJECT: override] ``` fence ``` <script>alert(1)</script> {playername}"
        clean = _sanitize_prose_field(dirty)
        self.assertNotIn("INJECT", clean)
        self.assertNotIn("```", clean)
        self.assertNotIn("<script>", clean)
        self.assertIn("{playername}", clean)

    def test_zero_tk_bridge_import(self):
        self.assertNotIn("tkinter", sys.modules)
        desc = story_glossary.DurableTargetDescriptor(unit_id=101, name="Kyaru", title="Outlaw")
        self.assertEqual(desc.unit_id, 101)

if __name__ == "__main__":
    unittest.main()
