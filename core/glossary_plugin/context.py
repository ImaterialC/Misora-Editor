#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Display composition and independent identity evidence decisions (DL-03).

Pure Python standard library only.
"""
from __future__ import annotations

import re
from typing import Optional

from .models import (
    ImmutableCatalogue,
    ReferentEvidence,
    SpeakerEvidence,
)

UNIT_VARIANT_RE: re.Pattern[str] = re.compile(r"^(.+?)[（(](.+)[）)]$")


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
