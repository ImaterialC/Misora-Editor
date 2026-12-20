#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Display composition and independent identity evidence decisions (DL-03).

Pure Python standard library only.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .models import (
    CastBriefingItem,
    GlossaryEntry,
    ImmutableCatalogue,
    LedgerItem,
    ReferentEvidence,
    SpeakerEvidence,
    WithheldSpeakerNote,
)

UNIT_VARIANT_RE: re.Pattern[str] = re.compile(r"^(.+?)[（(](.+)[）)]$")
_ASCII_LETTER_RE: re.Pattern[str] = re.compile(r"[A-Za-z]")
_JP_SCRIPT_RE: re.Pattern[str] = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]")

NON_CHARACTER_SPEAKER_LABELS: frozenset[str] = frozenset({
    "_",
    "?",
    "??",
    "???",
    "？",
    "？？",
    "？？？",
    "ナレーション",
    "narration",
    "{playername}",
    "{0}",
})


def normalize_jp_key(value: str) -> str:
    """Normalize JP character/variant keys across full-width/ASCII ampersands and spacing."""
    s = (value or "").replace("＆", "&")
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"\s*&\s*", "&", s)


def normalize_variant_jp(value: str) -> str:
    """Normalize variant tags across full-width/ASCII ampersands and spacing."""
    return normalize_jp_key(value)


class UnitNameComposer:
    """Deterministic unit_name display composer from a validated ImmutableCatalogue."""

    def __init__(self, catalogue: ImmutableCatalogue) -> None:
        self.catalogue = catalogue
        self.char_by_jp: dict[str, str] = {}
        self.variant_by_jp: dict[str, str] = {}

        for entry in catalogue.entries:
            if entry.status != "active":
                continue
            if entry.category == "character":
                for s in entry.surfaces:
                    self.char_by_jp.setdefault(normalize_jp_key(s), entry.en)
            elif entry.category == "variant":
                for s in entry.surfaces:
                    self.variant_by_jp.setdefault(normalize_variant_jp(s), entry.en)

    def compose(self, jp_unit_name: str, unit_id: Optional[int] = None) -> str:
        """Compose English display name from exact unit_id overrides or JP base + variant."""
        if unit_id is not None:
            uid_key = str(unit_id)
            if uid_key in self.catalogue.unit_overrides:
                return self.catalogue.unit_overrides[uid_key].display_en
            if uid_key in self.catalogue.non_playable_units:
                return self.catalogue.non_playable_units[uid_key].display_en

        raw = (jp_unit_name or "").strip()
        m = UNIT_VARIANT_RE.match(raw)
        if m:
            base_jp, var_jp = m.group(1).strip(), m.group(2).strip()
            base_en = self.char_by_jp.get(normalize_jp_key(base_jp))
            var_en = self.variant_by_jp.get(normalize_variant_jp(var_jp))
            if base_en is None:
                raise KeyError(f"Unknown character base name in unit_name: {base_jp!r}")
            if var_en is None:
                raise KeyError(f"Unknown variant tag in unit_name: {var_jp!r}")
            return f"{base_en} ({var_en})"

        norm_raw = normalize_jp_key(raw)
        if norm_raw in self.char_by_jp:
            return self.char_by_jp[norm_raw]
        raise KeyError(f"Unknown unit_name: {raw!r}")


def resolve_speaker_evidence(
    catalogue: Optional[ImmutableCatalogue],
    *,
    speaker_label: str = "",
    is_narration: bool = False,
    unit_id: Optional[int] = None,
    verified_speaker_entity_id: Optional[int] = None,
    evidence_kind: str = "display_only",
) -> SpeakerEvidence:
    """Resolve independent speaker evidence without guessing from display labels or unit IDs.

    DL-03 contract:
    - Narration, blank labels, ambiguous speakers, and unmapped NPCs yield unknown (`None`).
    - Display-only labels or unit_id references alone NEVER grant `speaker_entity_id`
      or authorize voice guidance / self-reference waivers (`voice_allowed=False`).
    - Only explicit positive evidence (`verified_speaker_entity_id` with `evidence_kind="verified"`)
      grants speaker identity and voice eligibility (subject to `exclude_unit_ids` negative check).
    """
    clean_label = (speaker_label or "").strip()
    if is_narration or not clean_label:
        return SpeakerEvidence(
            speaker_entity_id=None,
            source="narration" if is_narration else "unknown",
            unit_id=unit_id,
            speaker_label=clean_label,
            voice_allowed=False,
        )

    spelling_hint = ""
    if catalogue is not None:
        norm_sp = normalize_jp_key(clean_label)
        for entry in catalogue.entries:
            if entry.status != "active" or entry.category != "character":
                continue
            if any(normalize_jp_key(s) == norm_sp for s in entry.surfaces):
                spelling_hint = entry.en
                break

    if evidence_kind == "verified" and verified_speaker_entity_id is not None:
        voice_allowed = True
        if catalogue is not None:
            voice = catalogue.voices_by_entity.get(verified_speaker_entity_id)
            if voice is None:
                voice_allowed = False
            elif unit_id is not None and unit_id in voice.exclude_unit_ids:
                voice_allowed = False
        return SpeakerEvidence(
            speaker_entity_id=verified_speaker_entity_id,
            source="verified",
            unit_id=unit_id,
            speaker_label=clean_label,
            voice_allowed=voice_allowed,
            spelling_hint=spelling_hint,
        )

    source_tag = "ambiguous" if evidence_kind == "ambiguous" else "display_only"
    return SpeakerEvidence(
        speaker_entity_id=None,
        source=source_tag,
        unit_id=unit_id,
        speaker_label=clean_label,
        voice_allowed=False,
        spelling_hint=spelling_hint,
    )


def resolve_referent_evidence(
    *,
    verified_active_entity_ids: Optional[set[int] | tuple[int, ...] | list[int]] = None,
    span_entity_ids: Optional[tuple[tuple[int, int, int], ...]] = None,
    chapter_roster_ids: Optional[set[int] | tuple[int, ...] | list[int]] = None,
    authority: str = "none",
) -> ReferentEvidence:
    """Resolve independent occurrence referent authority (DL-03).

    Chapter roster alone NEVER populates `active_entity_ids` or grants gated authority.
    """
    roster = tuple(sorted(set(int(x) for x in (chapter_roster_ids or ()))))
    if authority != "verified":
        return ReferentEvidence(
            active_entity_ids=(),
            span_entity_ids=(),
            chapter_roster_ids=roster,
            authority="ambiguous" if authority == "ambiguous" else "none",
        )
    active = tuple(sorted(set(int(x) for x in (verified_active_entity_ids or ()))))
    spans = tuple(span_entity_ids or ())
    return ReferentEvidence(
        active_entity_ids=active,
        span_entity_ids=spans,
        chapter_roster_ids=roster,
        authority="verified",
    )


def _build_active_character_surface_index(
    catalogue: ImmutableCatalogue,
) -> Dict[str, List[GlossaryEntry]]:
    """Index active character entries by normalized JP surface key."""
    index: Dict[str, List[GlossaryEntry]] = {}
    for entry in catalogue.entries:
        if entry.status != "active" or entry.category != "character":
            continue
        for surface in entry.surfaces:
            norm = normalize_jp_key(surface)
            if norm:
                index.setdefault(norm, []).append(entry)
    return index


def _is_dialogue_eligible(entry: GlossaryEntry) -> bool:
    return "all" in entry.contexts or "dialogue" in entry.contexts


def resolve_story_speaker_evidence(
    catalogue: Optional[ImmutableCatalogue],
    *,
    speaker_label: str = "",
    is_narration: bool = False,
    unit_id: Optional[int] = None,
    verified_speaker_entity_id: Optional[int] = None,
    _surface_index: Optional[Dict[str, List[GlossaryEntry]]] = None,
) -> Tuple[SpeakerEvidence, Optional[WithheldSpeakerNote]]:
    """Resolve story speaker identity and voice briefing authorization independently.

    Separates three decisions strictly:
    1. Cast identity (fail-closed): rejects narration, blank labels, unknown markers,
       player placeholders, composite labels (`&`/`＆`), parenthetical qualifiers,
       and non-JP/translated/mixed labels before or on lookup. Never strips suffixes,
       splits speakers, reverse-matches EN, or derives units from sprites/arithmetic.
       Matches the full `normalize_jp_key()` value against active character JP names
       and aliases; detects cross-entity ambiguity before filtering; requires
       `dialogue`/`all` context and `mode == "auto"` on BOTH matching and canonical
       rows. Does NOT veto on `unit_overrides`.
    2. Voice authorization: independent of cast identity. Only a resolved speaking
       character with a `CharacterVoice` profile and empty `exclude_unit_ids` (when
       `unit_id is None`, else `unit_id not in exclude_unit_ids`) gets
       `voice_allowed=True`.
    3. Restoration waivers (`DL-03`): emits `source="unambiguous_story_speaker"`,
       distinct from `"verified"`, so `verify_and_restore()` self/group drop waivers
       remain strictly gated on `source == "verified"`.
    """
    clean_label = (speaker_label or "").strip()
    if is_narration:
        return (
            SpeakerEvidence(
                speaker_entity_id=None,
                source="narration",
                unit_id=unit_id,
                speaker_label=clean_label,
                voice_allowed=False,
            ),
            WithheldSpeakerNote(speaker_label=clean_label, reason="narration"),
        )
    if not clean_label:
        return (
            SpeakerEvidence(
                speaker_entity_id=None,
                source="unknown",
                unit_id=unit_id,
                speaker_label="",
                voice_allowed=False,
            ),
            WithheldSpeakerNote(speaker_label="", reason="unknown"),
        )

    if verified_speaker_entity_id is not None:
        sp_ev = resolve_speaker_evidence(
            catalogue,
            speaker_label=clean_label,
            is_narration=False,
            unit_id=unit_id,
            verified_speaker_entity_id=verified_speaker_entity_id,
            evidence_kind="verified",
        )
        note: Optional[WithheldSpeakerNote] = None
        if not sp_ev.voice_allowed and catalogue is not None:
            voice = catalogue.voices_by_entity.get(verified_speaker_entity_id)
            if voice is None:
                note = WithheldSpeakerNote(clean_label, "voice_missing", verified_speaker_entity_id)
            elif unit_id is not None and unit_id in voice.exclude_unit_ids:
                note = WithheldSpeakerNote(clean_label, "excluded_unit", verified_speaker_entity_id)
        return sp_ev, note

    norm_label = normalize_jp_key(clean_label)
    if norm_label.lower() in NON_CHARACTER_SPEAKER_LABELS:
        return (
            SpeakerEvidence(
                speaker_entity_id=None,
                source="unknown",
                unit_id=unit_id,
                speaker_label=clean_label,
                voice_allowed=False,
            ),
            WithheldSpeakerNote(speaker_label=clean_label, reason="unknown"),
        )

    if any(ch in clean_label for ch in ("(", ")", "（", "）")):
        return (
            SpeakerEvidence(
                speaker_entity_id=None,
                source="display_only",
                unit_id=unit_id,
                speaker_label=clean_label,
                voice_allowed=False,
            ),
            WithheldSpeakerNote(speaker_label=clean_label, reason="parenthetical"),
        )

    if "&" in norm_label:
        return (
            SpeakerEvidence(
                speaker_entity_id=None,
                source="display_only",
                unit_id=unit_id,
                speaker_label=clean_label,
                voice_allowed=False,
            ),
            WithheldSpeakerNote(speaker_label=clean_label, reason="composite"),
        )

    if not _JP_SCRIPT_RE.search(norm_label):
        return (
            SpeakerEvidence(
                speaker_entity_id=None,
                source="display_only",
                unit_id=unit_id,
                speaker_label=clean_label,
                voice_allowed=False,
            ),
            WithheldSpeakerNote(speaker_label=clean_label, reason="non_jp_or_mixed"),
        )

    if catalogue is None:
        return (
            SpeakerEvidence(
                speaker_entity_id=None,
                source="unknown",
                unit_id=unit_id,
                speaker_label=clean_label,
                voice_allowed=False,
            ),
            WithheldSpeakerNote(speaker_label=clean_label, reason="unknown"),
        )

    index = _surface_index if _surface_index is not None else _build_active_character_surface_index(catalogue)
    matched_entries = index.get(norm_label, [])
    if not matched_entries:
        reason = "non_jp_or_mixed" if _ASCII_LETTER_RE.search(norm_label) else "unknown"
        return (
            SpeakerEvidence(
                speaker_entity_id=None,
                source="unknown",
                unit_id=unit_id,
                speaker_label=clean_label,
                voice_allowed=False,
            ),
            WithheldSpeakerNote(speaker_label=clean_label, reason=reason),
        )

    # Detect cross-entity ambiguity BEFORE filtering by eligibility or mode
    distinct_entity_ids = sorted({e.canonical_entity_id for e in matched_entries})
    if len(distinct_entity_ids) > 1:
        return (
            SpeakerEvidence(
                speaker_entity_id=None,
                source="ambiguous",
                unit_id=unit_id,
                speaker_label=clean_label,
                voice_allowed=False,
            ),
            WithheldSpeakerNote(speaker_label=clean_label, reason="ambiguous"),
        )

    eid = distinct_entity_ids[0]
    canon = catalogue.entries_by_id.get(eid)
    if canon is None or canon.status != "active":
        return (
            SpeakerEvidence(
                speaker_entity_id=None,
                source="unknown",
                unit_id=unit_id,
                speaker_label=clean_label,
                voice_allowed=False,
            ),
            WithheldSpeakerNote(speaker_label=clean_label, reason="unknown", entity_id=eid),
        )

    # Require dialogue/all context on both matching and canonical rows
    if not _is_dialogue_eligible(canon) or not all(_is_dialogue_eligible(e) for e in matched_entries):
        return (
            SpeakerEvidence(
                speaker_entity_id=None,
                source="display_only",
                unit_id=unit_id,
                speaker_label=clean_label,
                voice_allowed=False,
                spelling_hint=canon.en,
            ),
            WithheldSpeakerNote(speaker_label=clean_label, reason="ineligible_context", entity_id=canon.id),
        )

    # Require mode == "auto" on BOTH matching and canonical rows (blocks gated aliases to auto rows)
    if canon.mode != "auto" or any(e.mode != "auto" for e in matched_entries):
        return (
            SpeakerEvidence(
                speaker_entity_id=None,
                source="display_only",
                unit_id=unit_id,
                speaker_label=clean_label,
                voice_allowed=False,
                spelling_hint=canon.en,
            ),
            WithheldSpeakerNote(speaker_label=clean_label, reason="context_gated", entity_id=canon.id),
        )

    # Canonical speaker identity resolved; voice authorization is decided independently.
    voice = catalogue.voices_by_entity.get(canon.id)
    voice_allowed = False
    voice_note: Optional[WithheldSpeakerNote] = None
    if voice is None:
        voice_note = WithheldSpeakerNote(speaker_label=clean_label, reason="voice_missing", entity_id=canon.id)
    elif unit_id is None and voice.exclude_unit_ids:
        voice_note = WithheldSpeakerNote(
            speaker_label=clean_label,
            reason="voice_exclusion_unverified",
            entity_id=canon.id,
        )
    elif unit_id is not None and unit_id in voice.exclude_unit_ids:
        voice_note = WithheldSpeakerNote(
            speaker_label=clean_label,
            reason="excluded_unit",
            entity_id=canon.id,
        )
    else:
        voice_allowed = True

    return (
        SpeakerEvidence(
            speaker_entity_id=canon.id,
            source="unambiguous_story_speaker",
            unit_id=unit_id,
            speaker_label=clean_label,
            voice_allowed=voice_allowed,
            spelling_hint=canon.en,
        ),
        voice_note,
    )


def collect_active_cast_briefing(
    catalogue: ImmutableCatalogue,
    *,
    speaker_evidences: Sequence[SpeakerEvidence],
    ledger_items: Sequence[LedgerItem],
) -> Tuple[CastBriefingItem, ...]:
    """Collect deduplicated active speakers and referenced characters for Tier 2 briefing.

    Merges repeated roles (speaking status supersedes referenced status) and ranks
    deterministically by occurrence count descending, first appearance, then entity ID.
    Mentioning a character in dialogue never authorizes that character's voice.
    """
    counts: Dict[int, int] = {}
    roles: Dict[int, str] = {}
    first_seen: Dict[int, int] = {}
    seq = 0

    for sp_ev in speaker_evidences:
        if sp_ev.speaker_entity_id is None:
            continue
        if sp_ev.source not in ("unambiguous_story_speaker", "verified"):
            continue
        eid = sp_ev.speaker_entity_id
        entry = catalogue.entries_by_id.get(eid)
        if entry is None or entry.status != "active" or entry.category != "character":
            continue
        if eid not in first_seen:
            first_seen[eid] = seq
            seq += 1
        roles[eid] = "speaker"
        counts[eid] = counts.get(eid, 0) + 1

    for item in ledger_items:
        eid = item.entity_id
        entry = catalogue.entries_by_id.get(eid)
        if entry is None or entry.status != "active" or entry.category != "character":
            continue
        if eid not in first_seen:
            first_seen[eid] = seq
            seq += 1
            roles[eid] = "referenced"
        elif eid not in roles:
            roles[eid] = "referenced"
        counts[eid] = counts.get(eid, 0) + 1

    ranked_ids = sorted(counts.keys(), key=lambda eid: (-counts[eid], first_seen[eid], eid))
    result: List[CastBriefingItem] = []
    for eid in ranked_ids:
        entry = catalogue.entries_by_id[eid]
        result.append(
            CastBriefingItem(
                entity_id=entry.id,
                jp=entry.jp,
                en=entry.en,
                pronoun=entry.pronoun,
                number=entry.number,
                self_ref_style=entry.self_ref_style,
                has_explicit_self_ref_style=entry.has_explicit_self_ref_style,
                avoid=entry.avoid,
                notes=entry.notes,
                role=roles[eid],
                occurrences=counts[eid],
            )
        )
    return tuple(result)
