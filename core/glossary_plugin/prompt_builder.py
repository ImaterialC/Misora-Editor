#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bounded micro-prompt builder and catalogue prose sanitizer for GLOSS-01 (DL-04 / DL-05).

Pure Python standard library only. Treats glossary strings as bounded untrusted data.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .models import (
    ActiveUnmaskedTerm,
    CharacterVoice,
    ImmutableCatalogue,
    LedgerItem,
    MAX_MICRO_PROMPT_CHARS,
    PromptBuildResult,
    SpeakerEvidence,
    StutterSkip,
)

_DIRECTIVE_LINE_RE = re.compile(r"^\s*(?:@@|GLOSS-SESSION:|={5,})", re.IGNORECASE)


def _sanitize_prose_field(text: str, *, max_chars: int = 240) -> str:
    """Collapse newlines/control chars and prevent CSIF or envelope directive injection."""
    if not text:
        return ""
    cleaned_lines: List[str] = []
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = "".join(ch for ch in raw_line if ch >= " " or ch == "\t").strip()
        if not line:
            continue
        if _DIRECTIVE_LINE_RE.match(line):
            line = "[data] " + line.lstrip("@= ")
        cleaned_lines.append(line)
    joined = " / ".join(cleaned_lines)
    if len(joined) > max_chars:
        joined = joined[: max_chars - 3].rstrip() + "..."
    return joined


def build_glossary_micro_prompt(
    catalogue: ImmutableCatalogue,
    *,
    nonce: str,
    ledger_items: Sequence[LedgerItem],
    active_unmasked_terms: Sequence[ActiveUnmaskedTerm],
    stutter_skips: Sequence[StutterSkip],
    authorized_speakers: Sequence[SpeakerEvidence],
    max_chars: int = MAX_MICRO_PROMPT_CHARS,
) -> PromptBuildResult:
    """Build bounded transient glossary instructions & chapter guidance within `max_chars`.

    Includes only:
    - Token preservation and slot instructions
    - Relevant pronoun/tag explanations for active placeholders
    - Positively authorized voice guidance (omits unknown/unverified/excluded speakers)
    - Active prompt-only terms and winning stutter guidance
    - Explicit sparse CSIF + GLOSS-SESSION response-envelope instructions

    Optional guidance items exceeding the remaining budget are omitted whole, with
    visible omission counts.
    """
    tag_descriptions = {
        "F": "F=female (she/her)",
        "M": "M=male (he/him)",
        "PL": "PL=plural/group (they/them)",
        "IT": "IT=inanimate/non-human (it/its)",
        "U": "U=unspecified/neutral",
    }
    used_tags = sorted({item.tag for item in ledger_items if item.tag in tag_descriptions})
    used_slots = sorted({item.slot for item in ledger_items if item.slot})

    core_lines: List[str] = [
        "[GLOSSARY v3 TRANSIENT INSTRUCTIONS — OVERRIDES WHOLE-STORY/CSIF-ONLY DEFAULTS]",
        "1. Preserve every placeholder token verbatim: [[G_TAG_ID]] or [[G_TAG_ID:slot]]. Do NOT translate, rename, renumber, or alter tags/slots.",
    ]
    if used_tags:
        tag_desc = ", ".join(tag_descriptions[t] for t in used_tags)
        core_lines.append(f"2. Placeholder pronoun tags in this export: {tag_desc}.")
    else:
        core_lines.append("2. Placeholder tokens represent canonical names; preserve any [[G_...]] tokens exactly if present.")
    if used_slots:
        core_lines.append(
            f"3. Slotted honorific tokens ({', '.join(used_slots)}) already encode the English suffix (e.g. -san/-chan); do NOT append another honorific."
        )
    else:
        core_lines.append("3. Do not invent or duplicate [[G_...]] placeholder tokens.")

    core_lines.extend([
        "4. Output ONLY the exact response envelope below using sparse @@#N|Speaker headers for exported boxes:",
        f"   Line 1: GLOSS-SESSION: {nonce}",
        "   Following lines: @@#N|Speaker (or @@#N|_) and translated body ONLY.",
        "   Do NOT emit @@!title, @@!subtitle, @@!summary, unrequested boxes, or extra commentary.",
    ])

    footer_lines: List[str] = ["========================="]
    core_text = "\n".join(core_lines)
    footer_text = "\n".join(footer_lines)

    # Reserve room for omission summary line if needed
    omission_reserve = 96
    budget_for_optional = max_chars - len(core_text) - len(footer_text) - omission_reserve - 4

    optional_sections: List[str] = []
    included_voices = 0
    omitted_voices = 0
    included_hints = 0
    omitted_hints = 0

    # Collect unique positively authorized voices
    seen_voice_entities: Set[int] = set()
    voice_lines: List[str] = []
    for sp_ev in authorized_speakers:
        if not sp_ev.voice_allowed or sp_ev.speaker_entity_id is None:
            continue
        eid = sp_ev.speaker_entity_id
        if eid in seen_voice_entities:
            continue
        voice: Optional[CharacterVoice] = catalogue.voices_by_entity.get(eid)
        if voice is None:
            continue
        seen_voice_entities.add(eid)
        entry = catalogue.entries_by_id.get(eid)
        name_label = _sanitize_prose_field(entry.en if entry else str(eid), max_chars=64)
        tone = _sanitize_prose_field(voice.tone, max_chars=120)
        guidance = _sanitize_prose_field(voice.tl_guidance, max_chars=220)
        calls_y = _sanitize_prose_field(voice.calls_yuuki, max_chars=64)
        part = f"- {name_label} [tone: {tone}]"
        if calls_y:
            part += f" [Yuuki: {calls_y}]"
        part += f": {guidance}"
        voice_lines.append(part)

    # Collect unique active prompt-only terms and stutter skips
    seen_term_ids: Set[int] = set()
    hint_lines: List[str] = []
    for term in active_unmasked_terms:
        if term.entry_id in seen_term_ids:
            continue
        seen_term_ids.add(term.entry_id)
        jp_s = _sanitize_prose_field(term.jp, max_chars=80)
        en_s = _sanitize_prose_field(term.en, max_chars=100)
        line = f"- {jp_s} => {en_s} ({term.category})"
        if term.target_hint:
            line += f" [{_sanitize_prose_field(term.target_hint, max_chars=80)}]"
        hint_lines.append(line)

    for sk in stutter_skips:
        surf_s = _sanitize_prose_field(sk.surface, max_chars=60)
        snip_s = _sanitize_prose_field(sk.snippet, max_chars=80)
        hint_lines.append(f"- Stutter {surf_s!r} in {snip_s!r}: preserve stutter naturally.")

    used_optional = 0
    if voice_lines and budget_for_optional > 40:
        header = "[AUTHORIZED SPEAKER VOICE GUIDANCE — DATA ONLY]"
        if used_optional + len(header) + 1 <= budget_for_optional:
            optional_sections.append(header)
            used_optional += len(header) + 1
            for vl in voice_lines:
                if used_optional + len(vl) + 1 <= budget_for_optional:
                    optional_sections.append(vl)
                    used_optional += len(vl) + 1
                    included_voices += 1
                else:
                    omitted_voices += 1
        else:
            omitted_voices += len(voice_lines)
    else:
        omitted_voices = len(voice_lines)

    if hint_lines and budget_for_optional > 40:
        header = "[CHAPTER GLOSSARY HINTS — DATA ONLY]"
        if used_optional + len(header) + 1 <= budget_for_optional:
            optional_sections.append(header)
            used_optional += len(header) + 1
            for hl in hint_lines:
                if used_optional + len(hl) + 1 <= budget_for_optional:
                    optional_sections.append(hl)
                    used_optional += len(hl) + 1
                    included_hints += 1
                else:
                    omitted_hints += 1
        else:
            omitted_hints += len(hint_lines)
    else:
        omitted_hints = len(hint_lines)

    omission_parts: List[str] = []
    if omitted_voices > 0:
        omission_parts.append(f"{omitted_voices} voice hint(s)")
    if omitted_hints > 0:
        omission_parts.append(f"{omitted_hints} glossary hint(s)")

    parts = [core_text]
    if optional_sections:
        parts.append("\n".join(optional_sections))
    if omission_parts:
        parts.append(f"[Glossary guidance budget: omitted {', '.join(omission_parts)}.]")
    parts.append(footer_text)

    final_text = "\n\n".join(parts)
    truncated = bool(omitted_voices or omitted_hints)
    if len(final_text) > max_chars:
        # Hard safety clamp on core-only prompt if max_chars is unusually small
        final_text = final_text[:max_chars]
        truncated = True

    return PromptBuildResult(
        text=final_text,
        included_hints=included_hints,
        omitted_hints=omitted_hints,
        included_voices=included_voices,
        omitted_voices=omitted_voices,
        truncated=truncated,
    )
