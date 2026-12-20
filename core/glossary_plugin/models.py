#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Frozen models, limits, and exception hierarchy for GLOSS-01.

Pure Python standard library only. Zero Tk, Misora host, or external dependencies.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Mapping, Optional, Tuple

# ---------------------------------------------------------------------------
# Contract & Profile Constants (DL-01 / DL-02 / CONTRACT.md rev 1)
# ---------------------------------------------------------------------------
SCHEMA_VERSION: int = 3
CONTRACT_REVISION: int = 1
CONSUMER_PROFILE: str = "misora-gloss01-1"
PARENT_PROFILE: str = "v3-safe-external-1"
REFERENCE_PROFILE: str = "v3-reference-1"

ALLOWED_CONTEXTS: Tuple[str, ...] = ("all", "dialogue", "ui", "unit_name", "profile")
ALLOWED_TAGS: Tuple[str, ...] = ("F", "M", "PL", "IT", "U")

# ---------------------------------------------------------------------------
# Approved Consumer Resource Bounds (DL-02)
# ---------------------------------------------------------------------------
MAX_EXTERNAL_JSON_BYTES: int = 2 * 1024 * 1024        # 2 MiB
MAX_JSON_DEPTH: int = 16
MAX_JSON_NODES: int = 100_000
MAX_ENTRIES: int = 4_096
MAX_VOICES: int = 512
MAX_UNIT_DISPLAY_RECORDS: int = 4_096
MAX_PROSE_STRING_CHARS: int = 4_096
MAX_MATCHING_LITERAL_CHARS: int = 256
MAX_ALIASES_PER_ENTRY: int = 32
MAX_EXCLUDES_OR_AVOID_PER_ENTRY: int = 64
MAX_INDEXED_SURFACES: int = 16_384
SUPPORTED_HONORIFIC_SLOTS: int = 10
MAX_JP_SUFFIX_SPELLINGS: int = 64
MAX_SOURCE_BODY_CHARS: int = 16_384
MAX_RESPONSE_BODY_CHARS: int = 32_768
MAX_EXPORT_TARGETS: int = 1_024
MAX_AGGREGATE_SOURCE_BYTES: int = 1 * 1024 * 1024     # 1 MiB UTF-8
MAX_AGGREGATE_RESPONSE_BYTES: int = 1 * 1024 * 1024   # 1 MiB UTF-8
MAX_CANDIDATES_PER_BOX: int = 4_096
MAX_CANDIDATES_PER_OPERATION: int = 65_536
MAX_LEDGER_PER_BOX: int = 512
MAX_LEDGER_PER_GENERATION: int = 16_384
MAX_WORK_CHAR_INSPECTIONS: int = 32_000_000           # 32M char inspections
MAX_MICRO_PROMPT_CHARS: int = 8_192
MAX_SESSION_PAYLOAD_BYTES: int = 16 * 1024 * 1024     # 16 MiB aggregate


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------
class GlossaryError(ValueError):
    """Base error for all fail-closed glossary plugin rejections."""


class GlossaryPathError(GlossaryError):
    """Raised when an external glossary path fails trust/reparse/regular checks."""


class GlossaryLoadError(GlossaryError):
    """Raised when reading, decoding, or parsing the external file fails."""


class GlossaryLimitError(GlossaryError):
    """Raised when a bounded consumer limit or work budget is exceeded."""


class GlossaryValidationError(GlossaryError):
    """Raised when schema, reference, conflict, or fixed-rule checks fail."""

    def __init__(self, errors: Tuple[str, ...] | list[str]) -> None:
        self.errors: Tuple[str, ...] = tuple(str(e) for e in errors)
        msg = self.errors[0] if len(self.errors) == 1 else f"{len(self.errors)} glossary validation error(s): {self.errors[0]}"
        super().__init__(msg)


class GlossarySessionError(GlossaryError):
    """Raised when session envelope, nonce, drift, or replay validation fails."""


# ---------------------------------------------------------------------------
# Immutable Catalogue Models
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class GlossaryDiagnostic:
    """Structured non-prose-dependent diagnostic record."""

    code: str
    severity: str  # "error" | "soft_flag" | "warning" | "advisory" | "info"
    message: str
    box_index: Optional[int] = None
    detail: str = ""


@dataclass(frozen=True)
class HonorificSuffix:
    """One locked honorific slot definition."""

    slot: str
    jp: Tuple[str, ...]
    en: str


@dataclass(frozen=True)
class CharacterVoice:
    """Immutable character voice guidance profile."""

    voice_id: str
    entity_id: int
    exclude_unit_ids: Tuple[int, ...]
    first_person_jp: Tuple[str, ...]
    calls_yuuki: str
    speech_markers_jp: Tuple[str, ...]
    tone: str
    tl_guidance: str


@dataclass(frozen=True)
class UnitOverrideRecord:
    """Immutable 6-digit unit_overrides entry."""

    unit_id: str
    entry_id: int
    display_en: str
    variant_entry_id: Optional[int] = None
    base_en: Optional[str] = None
    variant_en: Optional[str] = None
    notes: str = ""


@dataclass(frozen=True)
class NonPlayableUnitRecord:
    """Immutable 6-digit non_playable_units entry."""

    unit_id: str
    display_en: str
    entry_id: Optional[int] = None
    notes: str = ""


@dataclass(frozen=True)
class GlossaryEntry:
    """Immutable normalized v3 glossary entry."""

    id: int
    status: str
    replaced_by: Optional[int]
    category: str
    subtype: str
    jp: str
    aliases_jp: Tuple[str, ...]
    en: str
    plural_en: str
    entity_id: Optional[int]
    surface_role: Optional[str]
    gender: Optional[str]
    pronoun: Optional[str]
    number: str
    gender_status: Optional[str]
    self_ref_style: str
    has_explicit_self_ref_style: bool
    members: Tuple[int, ...]
    base_unit_id: Optional[int]
    unit_ids: Tuple[int, ...]
    voice_id: Optional[str]
    mode: str
    contexts: Tuple[str, ...]
    boundary_override: Optional[str]
    allow_honorific_slot: Optional[bool]
    jp_exclude: Tuple[str, ...]
    enforce: str
    avoid: Tuple[str, ...]
    speaker_hint: str
    target_hint: str
    provenance: str
    notes: str

    @property
    def surfaces(self) -> Tuple[str, ...]:
        return (self.jp, *self.aliases_jp)

    @property
    def canonical_entity_id(self) -> int:
        return self.entity_id if self.entity_id is not None else self.id


@dataclass(frozen=True)
class ImmutableCatalogue:
    """Privately owned immutable snapshot of a validated v3 glossary."""

    schema_version: int
    contract_revision: int
    profile: str
    sha256: str
    byte_size: int
    role: str
    updated_at: str
    entries: Tuple[GlossaryEntry, ...]
    entries_by_id: Mapping[int, GlossaryEntry]
    unit_overrides: Mapping[str, UnitOverrideRecord]
    non_playable_units: Mapping[str, NonPlayableUnitRecord]
    honorific_suffixes: Tuple[HonorificSuffix, ...]
    slot_to_en: Mapping[str, str]
    suffix_lexeme_excludes: Tuple[str, ...]
    standalone_or_kinship: Tuple[str, ...]
    voices_by_id: Mapping[str, CharacterVoice]
    voices_by_entity: Mapping[int, CharacterVoice]
    protected_contexts: Tuple[str, ...]
    indexed_surface_count: int = 0

    def estimate_payload_bytes(self) -> int:
        """Conservative memory estimate for session budget accounting."""
        return max(self.byte_size * 4, len(self.entries) * 512 + self.indexed_surface_count * 64)


def freeze_mapping(mapping: Mapping[Any, Any]) -> Mapping[Any, Any]:
    """Return a read-only MappingProxyType over a private dict copy."""
    return MappingProxyType(dict(mapping))


# ---------------------------------------------------------------------------
# Evidence, Engine, and Verification Models
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class SpeakerEvidence:
    """Independent speaker identity evidence (DL-03)."""

    speaker_entity_id: Optional[int] = None
    source: str = "unknown"  # "verified" | "unknown" | "ambiguous" | "narration" | "display_only"
    unit_id: Optional[int] = None
    speaker_label: str = ""
    voice_allowed: bool = False
    spelling_hint: str = ""


@dataclass(frozen=True)
class ReferentEvidence:
    """Independent referent occurrence authority (DL-03)."""

    active_entity_ids: Tuple[int, ...] = ()
    span_entity_ids: Tuple[Tuple[int, int, int], ...] = ()  # (start, end, entity_id)
    chapter_roster_ids: Tuple[int, ...] = ()  # hint only; never grants gated authority
    authority: str = "none"  # "verified" | "none" | "ambiguous"


@dataclass(frozen=True)
class LedgerItem:
    """Immutable placeholder occurrence record."""

    token: str
    tag: str
    token_id: int
    entity_id: int
    source_entry_id: int
    en: str
    slot: Optional[str] = None
    slot_en: Optional[str] = None
    matched_jp: str = ""


@dataclass(frozen=True)
class ActiveUnmaskedTerm:
    """Immutable active prompt-only or stutter-skipped guidance entry."""

    entry_id: int
    category: str
    jp: str
    en: str
    target_hint: str = ""
    speaker_hint: str = ""


@dataclass(frozen=True)
class StutterSkip:
    """Immutable record of a winning match skipped due to stutter rule."""

    snippet: str
    surface: str
    entry_ids: Tuple[int, ...] = ()


@dataclass(frozen=True)
class SubstituteResult:
    """Immutable output of substitution on a single source body."""

    masked_jp: str
    ledger: Tuple[LedgerItem, ...] = ()
    active_unmasked_terms: Tuple[ActiveUnmaskedTerm, ...] = ()
    stutter_skips: Tuple[StutterSkip, ...] = ()
    ambiguous_abstentions: Tuple[str, ...] = ()
    work_units: int = 0


@dataclass(frozen=True)
class ProtectedSignature:
    """Source-aware signature of structural markup, ruby payloads, and placeholders."""

    ordered_tags: Tuple[str, ...] = ()
    ruby_payloads_exact: Tuple[Tuple[str, str], ...] = ()
    ruby_payloads_ws_norm: Tuple[Tuple[str, str], ...] = ()
    placeholders_sorted: Tuple[str, ...] = ()
    newline_count: int = 0
    literal_nl_count: int = 0


@dataclass(frozen=True)
class IntegrityReport:
    """Immutable verification and restoration result."""

    status: str  # "pass" | "soft_flag" | "hard_reject"
    restored_en: Optional[str]
    hard_errors: Tuple[str, ...] = ()
    soft_flags: Tuple[str, ...] = ()
    avoid_warnings: Tuple[str, ...] = ()
    review_reasons: Tuple[str, ...] = ()
    diagnostics: Tuple[GlossaryDiagnostic, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class CastBriefingItem:
    """Compact immutable character profile for active speakers and referenced cast."""

    entity_id: int
    jp: str
    en: str
    pronoun: Optional[str] = None
    number: str = "singular"
    self_ref_style: str = "first_person"
    has_explicit_self_ref_style: bool = False
    avoid: Tuple[str, ...] = ()
    notes: str = ""
    role: str = "referenced"  # "speaker" | "referenced"
    occurrences: int = 1


@dataclass(frozen=True)
class WithheldSpeakerNote:
    """Diagnostic record for a speaker whose identity or voice was intentionally withheld."""

    speaker_label: str
    reason: str
    entity_id: Optional[int] = None


@dataclass(frozen=True)
class PromptBuildResult:
    """Bounded micro-prompt text with visible per-tier omission accounting."""

    text: str
    included_hints: int = 0
    omitted_hints: int = 0
    included_voices: int = 0
    omitted_voices: int = 0
    truncated: bool = False
    included_cast: int = 0
    omitted_cast: int = 0
    resolved_speaker_ids: Tuple[int, ...] = ()
    withheld_speakers: Tuple[WithheldSpeakerNote, ...] = ()
