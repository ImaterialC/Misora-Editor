#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bounded 3-tier dynamic micro-prompt builder and prose sanitizer (GLOSS-01 / GLOSS-02).

Pure Python standard library only. Treats all glossary strings as bounded untrusted data
under DL-04 / DL-05.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .models import (
    ActiveUnmaskedTerm,
    CastBriefingItem,
    CharacterVoice,
    GlossaryLimitError,
    ImmutableCatalogue,
    LedgerItem,
    MAX_MICRO_PROMPT_CHARS,
    PromptBuildResult,
    SpeakerEvidence,
    StutterSkip,
    WithheldSpeakerNote,
)

_DIRECTIVE_LINE_RE = re.compile(
    r"^\s*(?:@@|GLOSS-SESSION:|={5,}|```|~~~)",
    re.IGNORECASE,
)
_INLINE_FENCE_RE = re.compile(r"`{3,}|~{3,}")
_TOKEN_LOOKALIKE_RE = re.compile(r"\[\[g_", re.IGNORECASE)
_WS_RUN_RE = re.compile(r"[ \t]+")
_ALLOWED_METADATA_FIELDS: Tuple[str, ...] = ("title", "subtitle", "summary")

_VOICE_HEADER = "[AUTHORIZED SPEAKER VOICE GUIDANCE — DATA ONLY]"
_CAST_HEADER = "[ACTIVE CAST & PRONOUNS — DATA ONLY]"
_HINT_HEADER = "[CHAPTER GLOSSARY HINTS — DATA ONLY]"

_TAG_DESCRIPTIONS: Dict[str, str] = {
    "F": "F=female (she/her)",
    "M": "M=male (he/him)",
    "PL": "PL=plural/group (they/them)",
    "IT": "IT=inanimate/non-human (it/its)",
    "U": "U=unspecified/neutral",
}

_PRONOUN_DISPLAY: Dict[str, str] = {
    "she": "she/her",
    "he": "he/him",
    "they": "they/them",
    "it": "it/its",
}


def _sanitize_prose_field(text: str, *, max_chars: int = 240) -> str:
    """Bound and sanitize untrusted glossary prose/tuple values against directive injection.

    - Strips C0/C1 control characters and Unicode line separators (U+2028/U+2029).
    - Collapses newlines and horizontal whitespace runs.
    - Defangs CSIF (`@@`), `GLOSS-SESSION:`, divider (`=====`), fence (``` / ~~~),
      and placeholder lookalike (`[[G_`) sequences.
    """
    if not text:
        return ""
    normalized = (
        str(text)
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\u2028", "\n")
        .replace("\u2029", "\n")
    )
    cleaned_lines: List[str] = []
    for raw_line in normalized.split("\n"):
        chars: List[str] = []
        for ch in raw_line:
            code = ord(ch)
            if ch == "\t":
                chars.append(" ")
            elif code < 0x20 or (0x7F <= code <= 0x9F):
                continue
            else:
                chars.append(ch)
        line = _WS_RUN_RE.sub(" ", "".join(chars)).strip()
        if not line:
            continue
        line = _INLINE_FENCE_RE.sub("'''", line)
        line = _TOKEN_LOOKALIKE_RE.sub("[data:G_", line)
        if _DIRECTIVE_LINE_RE.match(line):
            line = "[data] " + line.lstrip("@=`~ ")
        cleaned_lines.append(line)
    joined = " / ".join(cleaned_lines)
    if max_chars > 3 and len(joined) > max_chars:
        joined = joined[: max_chars - 3].rstrip() + "..."
    elif len(joined) > max_chars:
        joined = joined[:max_chars]
    return joined


def _sanitize_list_items(
    values: Sequence[str],
    *,
    max_items: int,
    item_max_chars: int,
) -> Tuple[str, ...]:
    out: List[str] = []
    seen: Set[str] = set()
    for raw in values:
        if len(out) >= max_items:
            break
        cleaned = _sanitize_prose_field(raw, max_chars=item_max_chars)
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        out.append(cleaned)
    return tuple(out)


def _format_omission_line(
    omitted_voices: int,
    omitted_cast: int,
    omitted_hints: int,
) -> str:
    parts: List[str] = []
    if omitted_voices > 0:
        parts.append(f"{omitted_voices} voice hint(s)")
    if omitted_cast > 0:
        parts.append(f"{omitted_cast} cast entry(s)")
    if omitted_hints > 0:
        parts.append(f"{omitted_hints} glossary hint(s)")
    if not parts:
        return ""
    return f"[Glossary guidance budget: omitted {', '.join(parts)}.]"


def _dedupe_withheld(
    notes: Sequence[WithheldSpeakerNote],
) -> Tuple[WithheldSpeakerNote, ...]:
    seen: Set[Tuple[str, str, Optional[int]]] = set()
    out: List[WithheldSpeakerNote] = []
    for note in notes:
        key = (note.speaker_label, note.reason, note.entity_id)
        if key not in seen:
            seen.add(key)
            out.append(note)
    return tuple(out)


def _pack_tier_initial(
    header: str,
    rows: Sequence[str],
    budget: int,
) -> Tuple[List[int], int]:
    """Select whole fitting rows within `budget` without stopping on an oversized row."""
    if not rows or budget < len(header):
        return [], 0
    selected: List[int] = []
    used = len(header)
    for idx, row in enumerate(rows):
        cost = 1 + len(row)  # '\n' + row
        if used + cost <= budget:
            selected.append(idx)
            used += cost
    if not selected:
        return [], 0
    return selected, used


def _format_tier_block(header: str, rows: Sequence[str], indices: Sequence[int]) -> str:
    return "\n".join([header, *(rows[i] for i in indices)])


def build_glossary_micro_prompt(
    catalogue: ImmutableCatalogue,
    *,
    nonce: str,
    ledger_items: Sequence[LedgerItem],
    active_unmasked_terms: Sequence[ActiveUnmaskedTerm],
    stutter_skips: Sequence[StutterSkip],
    authorized_speakers: Sequence[SpeakerEvidence],
    max_chars: int = MAX_MICRO_PROMPT_CHARS,
    cast_items: Sequence[CastBriefingItem] = (),
    withheld_speakers: Sequence[WithheldSpeakerNote] = (),
    include_metadata_directives: bool = False,
    metadata_fields: Sequence[str] = (),
) -> PromptBuildResult:
    """Build a bounded 3-tier dynamic glossary micro-prompt within `max_chars`.

    Allocation rules:
    - Reserves exact core protocol rules, nonce/envelope, footer, separators, and
      worst-case per-tier omission summary up front. Raises `GlossaryLimitError`
      if mandatory protocol content cannot fit `max_chars` (never slices output).
    - Tier 1 (Speaking voices, 50% share): only `voice_allowed=True` speaking
      characters with `source in ("unambiguous_story_speaker", "verified")`.
    - Tier 2 (Active cast, 25% share): non-voiced speakers + referenced characters
      (canonical JP/EN, pronoun/number, non-default self-ref style, avoid, role).
    - Tier 3 (Chapter hints, 25% share): active `prompt_only` terms, guilds,
      winning stutter skips, and active masked nickname hints (avoid/speaker/target).
    - Skips oversized rows without stopping the scan, then pools unused space and
      scans remaining fitting rows in tier order 3 -> 1 -> 2.
    """
    used_tags = sorted({item.tag for item in ledger_items if item.tag in _TAG_DESCRIPTIONS})
    used_slots = sorted({item.slot for item in ledger_items if item.slot})

    core_lines: List[str] = [
        "[GLOSSARY v3 TRANSIENT INSTRUCTIONS — OVERRIDES WHOLE-STORY/CSIF-ONLY DEFAULTS]",
        "1. Preserve every placeholder token verbatim: [[G_TAG_ID]] or [[G_TAG_ID:slot]]. Do NOT translate, rename, renumber, or alter tags/slots.",
    ]
    if used_tags:
        tag_desc = ", ".join(_TAG_DESCRIPTIONS[t] for t in used_tags)
        core_lines.append(f"2. Placeholder pronoun tags in this export: {tag_desc}.")
    else:
        core_lines.append("2. Placeholder tokens represent canonical names; preserve any [[G_...]] tokens exactly if present.")
    if used_slots:
        core_lines.append(
            f"3. Slotted honorific tokens ({', '.join(used_slots)}) already encode the English suffix (e.g. -san/-chan); do NOT append another honorific."
        )
    else:
        core_lines.append("3. Do not invent or duplicate [[G_...]] placeholder tokens.")

    if include_metadata_directives:
        valid_meta = [f for f in _ALLOWED_METADATA_FIELDS if f in set(metadata_fields)]
        if valid_meta:
            meta_list = ", ".join(f"@@!{f}" for f in valid_meta)
            core_lines.extend([
                "4. Output ONLY the exact response envelope below (metadata directives first, then sparse @@#N|Speaker headers):",
                f"   Line 1: GLOSS-SESSION: {nonce}",
                f"   Metadata lines (ONLY these, in order): {meta_list}",
                "   Following lines: @@#N|Speaker (or @@#N|_) and translated body ONLY.",
                "   Escape any body line starting with '@@' as '\\@@'. Do NOT emit extra commentary or unrequested boxes/directives.",
            ])
        else:
            core_lines.extend([
                "4. Output ONLY the exact response envelope below using sparse @@#N|Speaker headers for exported boxes:",
                f"   Line 1: GLOSS-SESSION: {nonce}",
                "   Following lines: @@#N|Speaker (or @@#N|_) and translated body ONLY.",
                "   Escape any body line starting with '@@' as '\\@@'. Do NOT emit @@!title, @@!subtitle, @@!summary, unrequested boxes, or extra commentary.",
            ])
    else:
        core_lines.extend([
            "4. Output ONLY the exact response envelope below using sparse @@#N|Speaker headers for exported boxes:",
            f"   Line 1: GLOSS-SESSION: {nonce}",
            "   Following lines: @@#N|Speaker (or @@#N|_) and translated body ONLY.",
            "   Do NOT emit @@!title, @@!subtitle, @@!summary, unrequested boxes, or extra commentary.",
        ])

    footer_text = "========================="
    core_text = "\n".join(core_lines)

    # ------------------------------------------------------------------
    # Collect resolved speaker IDs and build compact sanitized tier rows
    # ------------------------------------------------------------------
    speaker_counts: Dict[int, int] = {}
    speaker_first_seen: Dict[int, int] = {}
    resolved_ids_order: List[int] = []
    seq = 0
    for sp_ev in authorized_speakers:
        if sp_ev.speaker_entity_id is None:
            continue
        if sp_ev.source not in ("unambiguous_story_speaker", "verified"):
            continue
        eid = sp_ev.speaker_entity_id
        if eid not in speaker_first_seen:
            speaker_first_seen[eid] = seq
            resolved_ids_order.append(eid)
            seq += 1
        speaker_counts[eid] = speaker_counts.get(eid, 0) + 1

    # Tier 1: Speaking characters with positively authorized voice profiles
    voice_candidates: Dict[int, SpeakerEvidence] = {}
    for sp_ev in authorized_speakers:
        if not sp_ev.voice_allowed or sp_ev.speaker_entity_id is None:
            continue
        if sp_ev.source not in ("unambiguous_story_speaker", "verified"):
            continue
        eid = sp_ev.speaker_entity_id
        if eid in voice_candidates:
            continue
        if catalogue.voices_by_entity.get(eid) is None:
            continue
        voice_candidates[eid] = sp_ev

    ranked_voice_eids = sorted(
        voice_candidates.keys(),
        key=lambda eid: (-speaker_counts.get(eid, 1), speaker_first_seen.get(eid, 0), eid),
    )

    voice_rows: List[str] = []
    voiced_entity_ids: Set[int] = set()
    for eid in ranked_voice_eids:
        voice: Optional[CharacterVoice] = catalogue.voices_by_entity.get(eid)
        if voice is None:
            continue
        voiced_entity_ids.add(eid)
        entry = catalogue.entries_by_id.get(eid)
        en_label = _sanitize_prose_field(entry.en if entry else str(eid), max_chars=48)
        jp_label = _sanitize_prose_field(entry.jp, max_chars=32) if (entry and entry.jp) else ""
        head = f"{en_label} ({jp_label})" if jp_label else en_label

        meta_parts: List[str] = []
        if entry is not None:
            if entry.pronoun and entry.pronoun in _PRONOUN_DISPLAY:
                meta_parts.append(_PRONOUN_DISPLAY[entry.pronoun])
            if entry.has_explicit_self_ref_style and entry.self_ref_style != "first_person":
                meta_parts.append(f"self:{_sanitize_prose_field(entry.self_ref_style, max_chars=24)}")
        fp_items = _sanitize_list_items(voice.first_person_jp, max_items=4, item_max_chars=16)
        if fp_items:
            meta_parts.append(f"1p:{'/'.join(fp_items)}")
        calls_y = _sanitize_prose_field(voice.calls_yuuki, max_chars=40)
        if calls_y:
            meta_parts.append(f"Yuuki:{calls_y}")
        markers = _sanitize_list_items(voice.speech_markers_jp, max_items=6, item_max_chars=20)
        if markers:
            meta_parts.append(f"cues:{'/'.join(markers)}")

        tone = _sanitize_prose_field(voice.tone, max_chars=100)
        guidance = _sanitize_prose_field(voice.tl_guidance, max_chars=160)
        detail = f"tone: {tone}" if tone else ""
        if guidance:
            detail = f"{detail}; {guidance}" if detail else guidance
        meta_str = f" [{'; '.join(meta_parts)}]" if meta_parts else ""
        voice_rows.append(f"- {head}{meta_str}: {detail}" if detail else f"- {head}{meta_str}")

    # Tier 2: Active cast not already covered by Tier 1 voice guidance
    cast_rows: List[str] = []
    seen_cast_ids: Set[int] = set()
    sorted_cast = sorted(
        enumerate(cast_items),
        key=lambda pair: (-pair[1].occurrences, pair[0], pair[1].entity_id),
    )
    for _idx, item in sorted_cast:
        if item.entity_id in voiced_entity_ids or item.entity_id in seen_cast_ids:
            continue
        seen_cast_ids.add(item.entity_id)
        en_s = _sanitize_prose_field(item.en, max_chars=48)
        jp_s = _sanitize_prose_field(item.jp, max_chars=32)
        role_tag = "speaker" if item.role == "speaker" else "mentioned"
        attrs: List[str] = [role_tag]
        if item.number == "plural":
            attrs.append("plural")
        if item.pronoun and item.pronoun in _PRONOUN_DISPLAY:
            attrs.append(_PRONOUN_DISPLAY[item.pronoun])
        if item.has_explicit_self_ref_style and item.self_ref_style != "first_person":
            attrs.append(f"self:{_sanitize_prose_field(item.self_ref_style, max_chars=24)}")
        avoid_items = _sanitize_list_items(item.avoid, max_items=4, item_max_chars=24)
        if avoid_items:
            attrs.append(f"avoid:{'/'.join(avoid_items)}")
        cast_rows.append(f"- {en_s} ({jp_s}) [{'; '.join(attrs)}]")

    # Tier 3: Active prompt-only terms, masked nickname hints, and winning stutter skips
    hint_entries: List[Tuple[int, int, str]] = []  # (occurrence_count, first_seen, row)
    hint_seen_ids: Dict[int, int] = {}
    hint_rows_raw: List[str] = []
    hint_counts: List[int] = []

    for term in active_unmasked_terms:
        if term.entry_id in hint_seen_ids:
            slot_idx = hint_seen_ids[term.entry_id]
            hint_counts[slot_idx] += 1
            continue
        jp_s = _sanitize_prose_field(term.jp, max_chars=60)
        en_s = _sanitize_prose_field(term.en, max_chars=80)
        cat_s = _sanitize_prose_field(term.category, max_chars=20)
        line = f"- {jp_s} => {en_s} ({cat_s})"
        extra: List[str] = []
        if term.speaker_hint:
            extra.append(f"sp:{_sanitize_prose_field(term.speaker_hint, max_chars=50)}")
        if term.target_hint:
            extra.append(_sanitize_prose_field(term.target_hint, max_chars=70))
        if extra:
            line += f" [{'; '.join(extra)}]"
        hint_seen_ids[term.entry_id] = len(hint_rows_raw)
        hint_rows_raw.append(line)
        hint_counts.append(1)

    for item in ledger_items:
        src_entry = catalogue.entries_by_id.get(item.source_entry_id)
        if src_entry is None or src_entry.category != "nickname":
            continue
        if not (src_entry.avoid or src_entry.speaker_hint or src_entry.target_hint):
            continue
        if src_entry.id in hint_seen_ids:
            hint_counts[hint_seen_ids[src_entry.id]] += 1
            continue
        jp_s = _sanitize_prose_field(src_entry.jp, max_chars=48)
        en_s = _sanitize_prose_field(src_entry.en, max_chars=48)
        extra = []
        avoid_items = _sanitize_list_items(src_entry.avoid, max_items=4, item_max_chars=24)
        if avoid_items:
            extra.append(f"avoid:{'/'.join(avoid_items)}")
        if src_entry.speaker_hint:
            extra.append(f"sp:{_sanitize_prose_field(src_entry.speaker_hint, max_chars=48)}")
        if src_entry.target_hint:
            extra.append(_sanitize_prose_field(src_entry.target_hint, max_chars=60))
        hint_seen_ids[src_entry.id] = len(hint_rows_raw)
        hint_rows_raw.append(f"- {jp_s} => {en_s} (nickname) [{'; '.join(extra)}]")
        hint_counts.append(1)

    seen_stutters: Set[Tuple[str, str]] = set()
    for sk in stutter_skips:
        surf_s = _sanitize_prose_field(sk.surface, max_chars=48)
        snip_s = _sanitize_prose_field(sk.snippet, max_chars=64)
        skey = (surf_s, snip_s)
        if skey in seen_stutters:
            continue
        seen_stutters.add(skey)
        hint_rows_raw.append(f"- Stutter {surf_s!r} in {snip_s!r}: preserve stutter naturally.")
        hint_counts.append(1)

    for idx, row in enumerate(hint_rows_raw):
        hint_entries.append((hint_counts[idx], idx, row))
    hint_entries.sort(key=lambda t: (-t[0], t[1]))
    hint_rows = [t[2] for t in hint_entries]

    # ------------------------------------------------------------------
    # Exact mandatory protocol + worst-case omission reservation
    # ------------------------------------------------------------------
    has_any_optional = bool(voice_rows or cast_rows or hint_rows)
    worst_omission = _format_omission_line(len(voice_rows), len(cast_rows), len(hint_rows))
    mandatory_len = len(core_text) + 2 + len(footer_text)
    if worst_omission:
        mandatory_len += 2 + len(worst_omission)

    if mandatory_len > max_chars:
        raise GlossaryLimitError(
            f"Mandatory glossary micro-prompt protocol ({mandatory_len} chars) exceeds max_chars ({max_chars})."
        )

    # Reserve '\n\n' separators for up to 3 optional sections cleanly
    populated_tiers = sum(1 for r in (voice_rows, cast_rows, hint_rows) if r)
    sep_reserve = (2 * populated_tiers) if populated_tiers else 0
    optional_budget = max(0, max_chars - mandatory_len - sep_reserve)

    # Initial proportional shares (50% Tier 1, 25% Tier 2, 25% Tier 3) over populated tiers
    tier_weights = {
        1: 50 if voice_rows else 0,
        2: 25 if cast_rows else 0,
        3: 25 if hint_rows else 0,
    }
    total_weight = sum(tier_weights.values())
    tier_rows_map: Dict[int, List[str]] = {1: voice_rows, 2: cast_rows, 3: hint_rows}
    tier_headers_map: Dict[int, str] = {1: _VOICE_HEADER, 2: _CAST_HEADER, 3: _HINT_HEADER}
    tier_selected: Dict[int, List[int]] = {1: [], 2: [], 3: []}
    tier_used: Dict[int, int] = {1: 0, 2: 0, 3: 0}

    if has_any_optional and total_weight > 0 and optional_budget > 0:
        allocated_sum = 0
        active_tiers = [t for t in (1, 2, 3) if tier_weights[t] > 0]
        for pos, tid in enumerate(active_tiers):
            if pos == len(active_tiers) - 1:
                share = optional_budget - allocated_sum
            else:
                share = (optional_budget * tier_weights[tid]) // total_weight
                allocated_sum += share
            sel, used = _pack_tier_initial(tier_headers_map[tid], tier_rows_map[tid], share)
            tier_selected[tid] = sel
            tier_used[tid] = used

        # Pool unused space and scan remaining fitting rows in priority order: Tier 3 -> 1 -> 2
        remaining_budget = optional_budget - sum(tier_used.values())
        for tid in (3, 1, 2):
            rows = tier_rows_map[tid]
            if not rows or remaining_budget <= 0:
                continue
            header = tier_headers_map[tid]
            sel_set = set(tier_selected[tid])
            for idx, row in enumerate(rows):
                if idx in sel_set:
                    continue
                if not tier_selected[tid]:
                    cost = len(header) + 1 + len(row)
                else:
                    cost = 1 + len(row)
                if cost <= remaining_budget:
                    tier_selected[tid].append(idx)
                    sel_set.add(idx)
                    tier_used[tid] += cost
                    remaining_budget -= cost

    optional_sections: List[str] = []
    for tid in (1, 2, 3):
        if tier_selected[tid]:
            tier_selected[tid].sort()
            optional_sections.append(
                _format_tier_block(tier_headers_map[tid], tier_rows_map[tid], tier_selected[tid])
            )

    included_voices = len(tier_selected[1])
    omitted_voices = len(voice_rows) - included_voices
    included_cast = len(tier_selected[2])
    omitted_cast = len(cast_rows) - included_cast
    included_hints = len(tier_selected[3])
    omitted_hints = len(hint_rows) - included_hints

    omission_line = _format_omission_line(omitted_voices, omitted_cast, omitted_hints)
    parts: List[str] = [core_text]
    parts.extend(optional_sections)
    if omission_line:
        parts.append(omission_line)
    parts.append(footer_text)
    final_text = "\n\n".join(parts)

    if len(final_text) > max_chars:
        raise GlossaryLimitError(
            f"Constructed glossary micro-prompt ({len(final_text)} chars) exceeded max_chars ({max_chars})."
        )

    return PromptBuildResult(
        text=final_text,
        included_hints=included_hints,
        omitted_hints=omitted_hints,
        included_voices=included_voices,
        omitted_voices=omitted_voices,
        truncated=bool(omitted_voices or omitted_cast or omitted_hints),
        included_cast=included_cast,
        omitted_cast=omitted_cast,
        resolved_speaker_ids=tuple(sorted(resolved_ids_order)),
        withheld_speakers=_dedupe_withheld(withheld_speakers),
    )
