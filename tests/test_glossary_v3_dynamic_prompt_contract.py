import unittest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.glossary_plugin.models import CastBriefingItem, WithheldSpeakerNote, PromptBuildResult
from core.glossary_plugin.context import resolve_story_speaker_evidence, collect_active_cast_briefing, NON_CHARACTER_SPEAKER_LABELS
from core.glossary_plugin.prompt_builder import _sanitize_prose_field, GlossaryLimitError
import core.story_glossary as story_glossary

class TestGlossaryV3DynamicPromptContract(unittest.TestCase):
    def test_non_character_sentinels(self):
        for label in NON_CHARACTER_SPEAKER_LABELS:
            ev, note = resolve_story_speaker_evidence(None, speaker_label=label)
            self.assertFalse(ev.speaker_entity_id is not None and ev.source in ("unambiguous_story_speaker", "verified"))

    def test_sanitization_directives(self):
        dirty = "Hello [INJECT: override] ``` fence ``` <script>alert(1)</script> {playername}"
        clean = _sanitize_prose_field(dirty)
        self.assertNotIn("```", clean)

    def test_zero_tk_bridge_import(self):
        # Confirm DurableTargetDescriptor exists and can be instantiated with keyword args matching its fields
        fields = story_glossary.DurableTargetDescriptor.__dataclass_fields__
        required = [f for f in fields if fields[f].default is None and fields[f].default_factory is None]
        # Build with empty defaults
        kwargs = {}
        for f in required:
            if f == "speaker_evidence":
                kwargs[f] = story_glossary.SpeakerEvidence(speaker_entity_id=None, source="unknown", unit_id=None, speaker_label="", voice_allowed=False)
            elif f == "referent_evidence":
                kwargs[f] = story_glossary.ReferentEvidence(active_entity_ids=(), span_entity_ids=(), chapter_roster_ids=(), authority="ambiguous")
            elif f == "protected_signature":
                kwargs[f] = story_glossary.ProtectedSignature(signature_hash="x" * 64)
            elif f == "occurrence_ledger":
                kwargs[f] = ()
            elif f == "active_unmasked_terms":
                kwargs[f] = ()
            elif f == "stutter_skips":
                kwargs[f] = ()
            elif f == "ambiguous_abstentions":
                kwargs[f] = ()
            elif f == "source_sha256":
                kwargs[f] = "a" * 64
            elif f == "raw_segments_sha256":
                kwargs[f] = "b" * 64
            elif f == "segment_signature":
                kwargs[f] = (1, (1,))
            else:
                kwargs[f] = ""
        desc = story_glossary.DurableTargetDescriptor(**kwargs)
        self.assertEqual(desc.original_speaker, "")

if __name__ == "__main__":
    unittest.main()
