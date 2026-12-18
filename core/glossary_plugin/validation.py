#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Full schema, semantic, reference, conflict, and fixed-rule validation for GLOSS-01 (DL-02).

Pure Python standard library only. Never compiles external regexes.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from .context import normalize_variant_jp
from .guardrails import (
    SUPPORTED_LEAK_REGEX_STR,
    SUPPORTED_PLACEHOLDER_TEMPLATE,
    SUPPORTED_RULE_ID,
    SUPPORTED_RULE_PATTERN,
    SUPPORTED_SLOTTED_TEMPLATE,
    SUPPORTED_TOKEN_REGEX_STR,
)
from .models import (
    ALLOWED_CONTEXTS,
    ALLOWED_TAGS,
    CharacterVoice,
    GlossaryEntry,
    GlossaryLimitError,
    GlossaryValidationError,
    HonorificSuffix,
    ImmutableCatalogue,
    MAX_ALIASES_PER_ENTRY,
    MAX_ENTRIES,
    MAX_EXCLUDES_OR_AVOID_PER_ENTRY,
    MAX_INDEXED_SURFACES,
    MAX_JP_SUFFIX_SPELLINGS,
    MAX_MATCHING_LITERAL_CHARS,
    MAX_PROSE_STRING_CHARS,
    MAX_UNIT_DISPLAY_RECORDS,
    MAX_VOICES,
    NonPlayableUnitRecord,
    SCHEMA_VERSION,
    CONTRACT_REVISION,
    CONSUMER_PROFILE,
    SUPPORTED_HONORIFIC_SLOTS,
    UnitOverrideRecord,
    freeze_mapping,
)

# ---------------------------------------------------------------------------
# Constants matching glossary.schema.json
# ---------------------------------------------------------------------------
ALLOWED_CATEGORIES: Set[str] = {"character", "nickname", "guild", "term", "variant"}
ALLOWED_STATUS: Set[str] = {"active", "deprecated"}
ALLOWED_SURFACE_ROLES: Set[str] = {"alias", "nickname"}
ALLOWED_GENDERS: Set[str] = {"F", "M", "U", "N"}
ALLOWED_PRONOUNS: Set[str] = {"she", "he", "they", "it"}
ALLOWED_NUMBERS: Set[str] = {"singular", "plural"}
ALLOWED_GENDER_STATUS: Set[str] = {"verified", "unverified"}
ALLOWED_SELF_REF: Set[str] = {"first_person", "third_person_name", "mixed"}
ALLOWED_MODES: Set[str] = {"auto", "context_gated", "scoped", "prompt_only"}
ALLOWED_CONTEXT_SET: Set[str] = set(ALLOWED_CONTEXTS)
ALLOWED_BOUNDARIES: Set[str] = {"katakana_word", "none"}
ALLOWED_ENFORCE: Set[str] = {"error", "warning", "advisory", "none"}
ALLOWED_TAG_SET: Set[str] = set(ALLOWED_TAGS)

IDENTITY_FIELDS: Set[str] = {
    "gender",
    "pronoun",
    "number",
    "gender_status",
    "self_ref_style",
    "members",
    "db_ref",
    "voice_id",
}
FORBIDDEN_TOOL_KEYS: Set[str] = {"files_glob", "file_glob", "repo_path", "repo_paths"}

ALLOWED_TOP_KEYS: Set[str] = {
    "$schema",
    "schema_version",
    "meta",
    "entries",
    "unit_overrides",
    "non_playable_units",
    "honorifics",
    "character_voices",
    "guardrails",
}
REQUIRED_TOP_KEYS: Set[str] = {
    "schema_version",
    "meta",
    "entries",
    "unit_overrides",
    "honorifics",
    "character_voices",
    "guardrails",
}
ALLOWED_META_KEYS: Set[str] = {"role", "updated_at", "policy", "id_ranges", "placeholder"}
ALLOWED_ID_RANGE_KEYS: Set[str] = {"character", "nickname_or_title", "guild", "term_or_location", "variant"}
ALLOWED_PLACEHOLDER_KEYS: Set[str] = {"template", "slotted_template", "regex", "leak_regex", "tags"}
ALLOWED_ENTRY_KEYS: Set[str] = {
    "id", "status", "replaced_by", "category", "subtype", "jp", "aliases_jp",
    "en", "plural_en", "entity_id", "surface_role", "gender", "pronoun",
    "number", "gender_status", "self_ref_style", "members", "db_ref", "voice_id",
    "mode", "contexts", "boundary_override", "allow_honorific_slot",
    "jp_exclude", "enforce", "avoid", "speaker_hint", "target_hint",
    "provenance", "notes",
}
ALLOWED_OVERRIDE_KEYS: Set[str] = {"entry_id", "variant_entry_id", "display_en", "base_en", "variant_en", "notes"}
ALLOWED_NPU_KEYS: Set[str] = {"display_en", "entry_id", "notes"}
ALLOWED_HONORIFICS_KEYS: Set[str] = {"policy", "suffixes", "suffix_lexeme_excludes", "standalone_or_kinship"}
ALLOWED_SUFFIX_KEYS: Set[str] = {"slot", "jp", "en"}
ALLOWED_VOICE_KEYS: Set[str] = {
    "voice_id", "entity_id", "exclude_unit_ids", "first_person_jp",
    "calls_yuuki", "speech_markers_jp", "tone", "tl_guidance",
}
ALLOWED_GUARDRAILS_KEYS: Set[str] = {"forbidden_rhs_patterns", "protected_contexts"}
ALLOWED_RULE_KEYS: Set[str] = {"id", "pattern", "reason"}

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_VOICE_ID_RE = re.compile(r"^[a-z0-9_]+$")
_SLOT_RE = re.compile(r"^[a-z0-9_]+$")
_EN_SUFFIX_RE = re.compile(r"^-[a-z]+$")
_SIX_DIGIT_RE = re.compile(r"^\d{6}$")

_SUPPORTED_PLACEHOLDER = {
    "template": SUPPORTED_PLACEHOLDER_TEMPLATE,
    "slotted_template": SUPPORTED_SLOTTED_TEMPLATE,
    "regex": SUPPORTED_TOKEN_REGEX_STR,
    "leak_regex": SUPPORTED_LEAK_REGEX_STR,
}


def _is_int(val: Any) -> bool:
    return type(val) is int


def _is_pos_int(val: Any) -> bool:
    return type(val) is int and val >= 1


def _is_unit_id(val: Any) -> bool:
    return type(val) is int and 100000 <= val <= 999999


def _is_nonempty_str(val: Any, *, max_chars: int = MAX_PROSE_STRING_CHARS) -> bool:
    return isinstance(val, str) and len(val) >= 1 and len(val) <= max_chars


def _check_str_array(
    arr: Any,
    *,
    label: str,
    errors: List[str],
    unique: bool = False,
    min_items: int = 0,
    max_items: Optional[int] = None,
    max_item_chars: int = MAX_PROSE_STRING_CHARS,
    require_nonempty: bool = True,
) -> Tuple[str, ...]:
    if not isinstance(arr, list):
        errors.append(f"{label} must be an array.")
        return ()
    if len(arr) < min_items:
        errors.append(f"{label} must contain at least {min_items} item(s).")
    if max_items is not None and len(arr) > max_items:
        raise GlossaryLimitError(f"{label} exceeds maximum of {max_items} item(s).")
    out: List[str] = []
    seen: Set[str] = set()
    for idx, item in enumerate(arr):
        if not isinstance(item, str):
            errors.append(f"{label}[{idx}] must be a string.")
            continue
        if require_nonempty and len(item) < 1:
            errors.append(f"{label}[{idx}] must be a non-empty string.")
            continue
        if len(item) > max_item_chars:
            raise GlossaryLimitError(f"{label}[{idx}] exceeds {max_item_chars} character limit.")
        if unique and item in seen:
            errors.append(f"{label} contains duplicate item {item!r}.")
        seen.add(item)
        out.append(item)
    return tuple(out)


def _scan_forbidden_keys(obj: Any, path: str, errors: List[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in FORBIDDEN_TOOL_KEYS:
                errors.append(f"{path}.{k}: forbidden repo-specific key.")
            _scan_forbidden_keys(v, f"{path}.{k}", errors)
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            _scan_forbidden_keys(item, f"{path}[{i}]", errors)


def _validate_meta(data: Mapping[str, Any], errors: List[str]) -> Tuple[str, str]:
    meta = data.get("meta")
    if not isinstance(meta, dict):
        errors.append("meta must be an object.")
        return "", ""
    extra = set(meta.keys()) - ALLOWED_META_KEYS
    if extra:
        errors.append(f"meta has unexpected keys: {sorted(extra)}")
    for req in ALLOWED_META_KEYS:
        if req not in meta:
            errors.append(f"meta missing required key {req!r}.")

    role = meta.get("role", "")
    if not _is_nonempty_str(role):
        errors.append("meta.role must be a bounded non-empty string.")
    updated_at = meta.get("updated_at", "")
    if not isinstance(updated_at, str) or not _DATE_RE.fullmatch(updated_at):
        errors.append("meta.updated_at must be a YYYY-MM-DD date string.")

    policy = meta.get("policy")
    if not isinstance(policy, dict):
        errors.append("meta.policy must be an object.")
    else:
        for pk, pv in policy.items():
            if not isinstance(pv, str) or len(pv) > MAX_PROSE_STRING_CHARS:
                errors.append(f"meta.policy[{pk!r}] must be a bounded string.")

    id_ranges = meta.get("id_ranges")
    if not isinstance(id_ranges, dict):
        errors.append("meta.id_ranges must be an object.")
    else:
        extra_r = set(id_ranges.keys()) - ALLOWED_ID_RANGE_KEYS
        if extra_r:
            errors.append(f"meta.id_ranges has unexpected keys: {sorted(extra_r)}")
        for rk in ALLOWED_ID_RANGE_KEYS:
            if rk not in id_ranges:
                errors.append(f"meta.id_ranges missing {rk!r}.")
                continue
            rng = id_ranges[rk]
            if not isinstance(rng, list) or len(rng) != 2 or not all(_is_pos_int(x) for x in rng) or rng[0] > rng[1]:
                errors.append(f"meta.id_ranges.{rk} must be [min, max] positive integers.")

    ph = meta.get("placeholder")
    if not isinstance(ph, dict):
        errors.append("meta.placeholder must be an object.")
    else:
        extra_p = set(ph.keys()) - ALLOWED_PLACEHOLDER_KEYS
        if extra_p:
            errors.append(f"meta.placeholder has unexpected keys: {sorted(extra_p)}")
        for k, expected in _SUPPORTED_PLACEHOLDER.items():
            if ph.get(k) != expected:
                errors.append(f"Unsupported meta.placeholder.{k} declaration.")
        tags = ph.get("tags")
        if (
            not isinstance(tags, list)
            or len(tags) != len(ALLOWED_TAG_SET)
            or any(not isinstance(t, str) for t in tags)
            or set(tags) != ALLOWED_TAG_SET
        ):
            errors.append("Unsupported meta.placeholder.tags declaration.")

    return str(role) if isinstance(role, str) else "", str(updated_at) if isinstance(updated_at, str) else ""


def _validate_guardrails(data: Mapping[str, Any], errors: List[str]) -> Tuple[str, ...]:
    guardrails = data.get("guardrails")
    if not isinstance(guardrails, dict):
        errors.append("guardrails must be an object.")
        return ()
    extra = set(guardrails.keys()) - ALLOWED_GUARDRAILS_KEYS
    if extra:
        errors.append(f"guardrails has unexpected keys: {sorted(extra)}")
    for req in ALLOWED_GUARDRAILS_KEYS:
        if req not in guardrails:
            errors.append(f"guardrails missing required key {req!r}.")

    rules = guardrails.get("forbidden_rhs_patterns")
    if (
        not isinstance(rules, list)
        or len(rules) != 1
        or not isinstance(rules[0], dict)
        or set(rules[0].keys()) != ALLOWED_RULE_KEYS
        or rules[0].get("id") != SUPPORTED_RULE_ID
        or rules[0].get("pattern") != SUPPORTED_RULE_PATTERN
        or not _is_nonempty_str(rules[0].get("reason"))
    ):
        errors.append(
            "Unsupported guardrails.forbidden_rhs_patterns: expected exactly the fixed TL_NOTE_LEAK declaration."
        )

    return _check_str_array(
        guardrails.get("protected_contexts"),
        label="guardrails.protected_contexts",
        errors=errors,
        max_item_chars=MAX_PROSE_STRING_CHARS,
    )


def _validate_honorifics(
    data: Mapping[str, Any],
    errors: List[str],
) -> Tuple[Tuple[HonorificSuffix, ...], Dict[str, str], Tuple[str, ...], Tuple[str, ...]]:
    hon = data.get("honorifics")
    if not isinstance(hon, dict):
        errors.append("honorifics must be an object.")
        return (), {}, (), ()
    extra = set(hon.keys()) - ALLOWED_HONORIFICS_KEYS
    if extra:
        errors.append(f"honorifics has unexpected keys: {sorted(extra)}")
    for req in ALLOWED_HONORIFICS_KEYS:
        if req not in hon:
            errors.append(f"honorifics missing required key {req!r}.")

    if not _is_nonempty_str(hon.get("policy")):
        errors.append("honorifics.policy must be a non-empty bounded string.")

    raw_suffixes = hon.get("suffixes")
    suffix_objs: List[HonorificSuffix] = []
    slot_to_en: Dict[str, str] = {}
    seen_slots: Set[str] = set()
    seen_jp: Set[str] = set()
    total_jp = 0

    if not isinstance(raw_suffixes, list) or len(raw_suffixes) != SUPPORTED_HONORIFIC_SLOTS:
        errors.append(
            f"honorifics.suffixes must define exactly {SUPPORTED_HONORIFIC_SLOTS} supported slots."
        )
    else:
        for idx, item in enumerate(raw_suffixes):
            if not isinstance(item, dict):
                errors.append(f"honorifics.suffixes[{idx}] must be an object.")
                continue
            extra_s = set(item.keys()) - ALLOWED_SUFFIX_KEYS
            if extra_s:
                errors.append(f"honorifics.suffixes[{idx}] unexpected keys: {sorted(extra_s)}")
            slot = item.get("slot")
            en_suf = item.get("en")
            if not isinstance(slot, str) or not _SLOT_RE.fullmatch(slot):
                errors.append(f"honorifics.suffixes[{idx}].slot invalid: {slot!r}")
                continue
            if slot in seen_slots:
                errors.append(f"Duplicate honorific slot {slot!r}.")
                continue
            seen_slots.add(slot)
            if not isinstance(en_suf, str) or not _EN_SUFFIX_RE.fullmatch(en_suf):
                errors.append(f"honorifics.suffixes[{idx}].en invalid: {en_suf!r}")
                continue
            jps = _check_str_array(
                item.get("jp"),
                label=f"honorifics.suffixes[{idx}].jp",
                errors=errors,
                unique=True,
                min_items=1,
                max_item_chars=MAX_MATCHING_LITERAL_CHARS,
            )
            total_jp += len(jps)
            if total_jp > MAX_JP_SUFFIX_SPELLINGS:
                raise GlossaryLimitError(
                    f"honorifics.suffixes JP spellings exceed {MAX_JP_SUFFIX_SPELLINGS}."
                )
            for sjp in jps:
                if sjp in seen_jp:
                    errors.append(f"Duplicate honorific JP suffix {sjp!r}.")
                seen_jp.add(sjp)
            slot_to_en[slot] = en_suf
            suffix_objs.append(HonorificSuffix(slot=slot, jp=jps, en=en_suf))

    lex_excl = _check_str_array(
        hon.get("suffix_lexeme_excludes"),
        label="honorifics.suffix_lexeme_excludes",
        errors=errors,
        unique=True,
        max_item_chars=MAX_MATCHING_LITERAL_CHARS,
    )
    standalone = _check_str_array(
        hon.get("standalone_or_kinship"),
        label="honorifics.standalone_or_kinship",
        errors=errors,
        unique=True,
        max_item_chars=MAX_MATCHING_LITERAL_CHARS,
    )
    return tuple(suffix_objs), slot_to_en, lex_excl, standalone


def _validate_replacement_chains(by_id: Mapping[int, GlossaryEntry], errors: List[str]) -> None:
    resolved: Dict[int, Optional[str]] = {}
    for eid, entry in by_id.items():
        if entry.replaced_by is None:
            continue
        if entry.status != "deprecated":
            errors.append(f"Entry {eid}: replaced_by is only allowed when status == 'deprecated'.")
            continue
        path: Set[int] = set()
        current: int = eid
        reason: Optional[str] = None
        while True:
            if current in resolved:
                reason = resolved[current]
                break
            if current in path:
                reason = "replacement cycle"
                break
            path.add(current)
            node = by_id[current]
            if node.status == "active":
                if node.replaced_by is not None:
                    reason = "active terminal declares replaced_by"
                break
            if node.replaced_by is None:
                reason = "replacement chain ends at non-active entry"
                break
            succ = node.replaced_by
            if succ not in by_id:
                reason = "invalid or missing replaced_by target"
                break
            current = succ
        for visited in path:
            resolved[visited] = reason
        if reason is not None:
            errors.append(f"Entry {eid}: {reason}.")


def _validate_candidate_and_display_conflicts(entries: Sequence[GlossaryEntry], errors: List[str]) -> None:
    seen_candidates: Dict[Tuple[str, bool], List[Tuple[int, Set[str]]]] = {}
    seen_display: Dict[Tuple[str, str], Tuple[int, str]] = {}

    for entry in entries:
        if entry.status != "active":
            continue
        if entry.category in ("character", "variant"):
            for surf in entry.surfaces:
                d_key = (entry.category, normalize_variant_jp(surf))
                prev_disp = seen_display.setdefault(d_key, (entry.id, entry.en))
                if prev_disp[1] != entry.en:
                    errors.append(
                        f"Conflicting normalized display values for {d_key!r}: entries {prev_disp[0]} and {entry.id}."
                    )
        if entry.category in ("character", "nickname") and entry.mode in ("auto", "context_gated"):
            ctxs = set(entry.contexts)
            for surf in dict.fromkeys(entry.surfaces):
                c_key = (surf, entry.category == "nickname")
                prev_list = seen_candidates.setdefault(c_key, [])
                for other_id, other_ctxs in prev_list:
                    if entry.id != other_id and (
                        "all" in ctxs or "all" in other_ctxs or bool(ctxs & other_ctxs)
                    ):
                        errors.append(
                            f"Conflicting equal-priority candidates {other_id} and {entry.id} for {surf!r}."
                        )
                prev_list.append((entry.id, ctxs))


def build_validated_catalogue(
    data: Any,
    *,
    sha256: Optional[str] = None,
    byte_size: Optional[int] = None,
) -> ImmutableCatalogue:
    """Validate raw glossary v3 dict under misora-gloss01-1 and return ImmutableCatalogue.

    Raises GlossaryLimitError or GlossaryValidationError on any violation.
    """
    if not isinstance(data, dict):
        raise GlossaryValidationError(["Top-level glossary JSON must be an object."])

    if not _is_int(data.get("schema_version")) or data.get("schema_version") != SCHEMA_VERSION:
        raise GlossaryValidationError([f"Expected integer schema_version == {SCHEMA_VERSION}."])

    errors: List[str] = []
    _scan_forbidden_keys(data, "$", errors)

    keys = set(data.keys())
    missing_top = REQUIRED_TOP_KEYS - keys
    extra_top = keys - ALLOWED_TOP_KEYS
    if missing_top:
        errors.append(f"Missing required top-level keys: {sorted(missing_top)}")
    if extra_top:
        errors.append(f"Unexpected top-level keys: {sorted(extra_top)}")
    if "$schema" in data and not isinstance(data["$schema"], str):
        errors.append("$schema must be a string.")

    role, updated_at = _validate_meta(data, errors)
    protected_contexts = _validate_guardrails(data, errors)
    if errors:
        raise GlossaryValidationError(errors)

    suffixes, slot_to_en, lex_excl, standalone = _validate_honorifics(data, errors)

    raw_entries = data.get("entries")
    if not isinstance(raw_entries, list) or not raw_entries:
        raise GlossaryValidationError(["entries must be a non-empty array."])
    if len(raw_entries) > MAX_ENTRIES:
        raise GlossaryLimitError(f"entries count {len(raw_entries)} exceeds maximum {MAX_ENTRIES}.")

    parsed_entries: List[GlossaryEntry] = []
    by_id: Dict[int, GlossaryEntry] = {}
    indexed_surface_count = 0

    for idx, raw_e in enumerate(raw_entries):
        if not isinstance(raw_e, dict):
            errors.append(f"entries[{idx}] must be an object.")
            continue
        extra_ek = set(raw_e.keys()) - ALLOWED_ENTRY_KEYS
        if extra_ek:
            errors.append(f"entries[{idx}] has unexpected keys: {sorted(extra_ek)}")

        eid = raw_e.get("id")
        if not _is_pos_int(eid):
            errors.append(f"entries[{idx}].id must be a positive integer (bool rejected).")
            continue
        if eid in by_id:
            errors.append(f"Duplicate entry id: {eid}.")
            continue

        cat = raw_e.get("category")
        if cat not in ALLOWED_CATEGORIES:
            errors.append(f"Entry {eid}: invalid category {cat!r}.")
            continue

        jp = raw_e.get("jp")
        en = raw_e.get("en")
        if not _is_nonempty_str(jp, max_chars=MAX_MATCHING_LITERAL_CHARS):
            if isinstance(jp, str) and len(jp) > MAX_MATCHING_LITERAL_CHARS:
                raise GlossaryLimitError(f"Entry {eid}.jp exceeds {MAX_MATCHING_LITERAL_CHARS} characters.")
            errors.append(f"Entry {eid}: 'jp' must be a non-empty string.")
            continue
        if not _is_nonempty_str(en, max_chars=MAX_PROSE_STRING_CHARS):
            if isinstance(en, str) and len(en) > MAX_PROSE_STRING_CHARS:
                raise GlossaryLimitError(f"Entry {eid}.en exceeds {MAX_PROSE_STRING_CHARS} characters.")
            errors.append(f"Entry {eid}: 'en' must be a non-empty string.")
            continue

        status = raw_e.get("status", "active")
        if status not in ALLOWED_STATUS:
            errors.append(f"Entry {eid}: invalid status {status!r}.")
        replaced_by = raw_e.get("replaced_by")
        if "replaced_by" in raw_e and not _is_pos_int(replaced_by):
            errors.append(f"Entry {eid}: invalid replaced_by {replaced_by!r}.")
            replaced_by = None

        subtype = raw_e.get("subtype", "")
        if "subtype" in raw_e and not _is_nonempty_str(subtype):
            errors.append(f"Entry {eid}: subtype must be a non-empty string.")

        aliases_jp: Tuple[str, ...] = ()
        if "aliases_jp" in raw_e:
            aliases_jp = _check_str_array(
                raw_e["aliases_jp"],
                label=f"Entry {eid}.aliases_jp",
                errors=errors,
                unique=True,
                max_items=MAX_ALIASES_PER_ENTRY,
                max_item_chars=MAX_MATCHING_LITERAL_CHARS,
            )

        plural_en = raw_e.get("plural_en", "")
        if "plural_en" in raw_e and not _is_nonempty_str(plural_en, max_chars=MAX_MATCHING_LITERAL_CHARS):
            if isinstance(plural_en, str) and len(plural_en) > MAX_MATCHING_LITERAL_CHARS:
                raise GlossaryLimitError(f"Entry {eid}.plural_en exceeds limit.")
            errors.append(f"Entry {eid}: plural_en must be a non-empty string.")

        mode = raw_e.get("mode", "prompt_only")
        if mode not in ALLOWED_MODES:
            errors.append(f"Entry {eid}: invalid mode {mode!r}.")
        if mode == "scoped" and cat != "variant":
            errors.append(f"Entry {eid}: mode='scoped' is only valid on category='variant'.")

        enforce = raw_e.get("enforce", "advisory")
        if enforce not in ALLOWED_ENFORCE:
            errors.append(f"Entry {eid}: invalid enforce {enforce!r}.")

        if "contexts" in raw_e:
            contexts = _check_str_array(
                raw_e["contexts"],
                label=f"Entry {eid}.contexts",
                errors=errors,
                unique=True,
                min_items=1,
                max_item_chars=32,
            )
            if any(c not in ALLOWED_CONTEXT_SET for c in contexts):
                errors.append(f"Entry {eid}: invalid contexts {list(contexts)!r}.")
        else:
            contexts = ("all",)

        boundary_override = raw_e.get("boundary_override")
        if "boundary_override" in raw_e and boundary_override not in ALLOWED_BOUNDARIES:
            errors.append(f"Entry {eid}: invalid boundary_override {boundary_override!r}.")

        allow_honorific_slot = raw_e.get("allow_honorific_slot")
        if "allow_honorific_slot" in raw_e and type(allow_honorific_slot) is not bool:
            errors.append(f"Entry {eid}: allow_honorific_slot must be boolean.")
            allow_honorific_slot = None

        jp_exclude: Tuple[str, ...] = ()
        if "jp_exclude" in raw_e:
            jp_exclude = _check_str_array(
                raw_e["jp_exclude"],
                label=f"Entry {eid}.jp_exclude",
                errors=errors,
                unique=True,
                max_items=MAX_EXCLUDES_OR_AVOID_PER_ENTRY,
                max_item_chars=MAX_MATCHING_LITERAL_CHARS,
            )

        avoid: Tuple[str, ...] = ()
        if "avoid" in raw_e:
            avoid = _check_str_array(
                raw_e["avoid"],
                label=f"Entry {eid}.avoid",
                errors=errors,
                unique=True,
                max_items=MAX_EXCLUDES_OR_AVOID_PER_ENTRY,
                max_item_chars=MAX_MATCHING_LITERAL_CHARS,
            )

        for opt_prose in ("speaker_hint", "target_hint", "provenance", "notes"):
            if opt_prose in raw_e and not _is_nonempty_str(raw_e[opt_prose]):
                if isinstance(raw_e[opt_prose], str) and len(raw_e[opt_prose]) > MAX_PROSE_STRING_CHARS:
                    raise GlossaryLimitError(f"Entry {eid}.{opt_prose} exceeds prose string limit.")
                errors.append(f"Entry {eid}.{opt_prose} must be a non-empty string.")

        # Canonical vs non-canonical split
        has_entity_id = "entity_id" in raw_e
        entity_id: Optional[int] = None
        surface_role: Optional[str] = None
        gender: Optional[str] = None
        pronoun: Optional[str] = None
        number = "singular"
        gender_status: Optional[str] = None
        has_explicit_self_ref = "self_ref_style" in raw_e
        self_ref_style = "first_person"
        members: Tuple[int, ...] = ()
        base_unit_id: Optional[int] = None
        unit_ids: Tuple[int, ...] = ()
        voice_id: Optional[str] = None

        if has_entity_id:
            ref_id = raw_e["entity_id"]
            if not _is_pos_int(ref_id) or ref_id == eid:
                errors.append(f"Entry {eid}: entity_id must be a distinct positive integer.")
            else:
                entity_id = ref_id
            surface_role = raw_e.get("surface_role")
            if surface_role not in ALLOWED_SURFACE_ROLES:
                errors.append(f"Entry {eid}: non-canonical entry must declare valid surface_role.")
            forbidden_id = sorted(IDENTITY_FIELDS & set(raw_e.keys()))
            if forbidden_id:
                errors.append(f"Entry {eid}: non-canonical entry must not declare {forbidden_id}.")
        else:
            if "surface_role" in raw_e:
                errors.append(f"Entry {eid}: canonical entry must not declare surface_role.")
            requires_identity = cat == "character" or (cat == "nickname" and mode in ("auto", "context_gated"))
            gender = raw_e.get("gender")
            pronoun = raw_e.get("pronoun")
            gender_status = raw_e.get("gender_status")
            if requires_identity or "gender" in raw_e:
                if gender not in ALLOWED_GENDERS:
                    errors.append(f"Entry {eid}: missing/invalid gender {gender!r}.")
            if requires_identity or "pronoun" in raw_e:
                if pronoun not in ALLOWED_PRONOUNS:
                    errors.append(f"Entry {eid}: missing/invalid pronoun {pronoun!r}.")
            if requires_identity or "gender_status" in raw_e:
                if gender_status not in ALLOWED_GENDER_STATUS:
                    errors.append(f"Entry {eid}: missing/invalid gender_status {gender_status!r}.")
            number = raw_e.get("number", "singular")
            if "number" in raw_e and number not in ALLOWED_NUMBERS:
                errors.append(f"Entry {eid}: invalid number {number!r}.")
            self_ref_style = raw_e.get("self_ref_style", "first_person")
            if "self_ref_style" in raw_e and self_ref_style not in ALLOWED_SELF_REF:
                errors.append(f"Entry {eid}: invalid self_ref_style {self_ref_style!r}.")
            if "members" in raw_e:
                raw_mems = raw_e["members"]
                if not isinstance(raw_mems, list) or len(raw_mems) < 2:
                    errors.append(f"Entry {eid}: members must be an array of at least 2 unique positive IDs.")
                else:
                    seen_m: Set[int] = set()
                    mem_list: List[int] = []
                    for mid in raw_mems:
                        if not _is_pos_int(mid):
                            errors.append(f"Entry {eid}: invalid member id {mid!r}.")
                        elif mid in seen_m:
                            errors.append(f"Entry {eid}: duplicate member id {mid}.")
                        else:
                            seen_m.add(mid)
                            mem_list.append(mid)
                    members = tuple(mem_list)
            if "db_ref" in raw_e:
                dbr = raw_e["db_ref"]
                if not isinstance(dbr, dict) or (set(dbr.keys()) - {"base_unit_id", "unit_ids"}):
                    errors.append(f"Entry {eid}: invalid db_ref object.")
                else:
                    if "base_unit_id" in dbr:
                        if not _is_unit_id(dbr["base_unit_id"]):
                            errors.append(f"Entry {eid}: db_ref.base_unit_id must be a 6-digit unit ID.")
                        else:
                            base_unit_id = dbr["base_unit_id"]
                    if "unit_ids" in dbr:
                        uids = dbr["unit_ids"]
                        if not isinstance(uids, list) or not uids:
                            errors.append(f"Entry {eid}: db_ref.unit_ids must be a non-empty list.")
                        else:
                            seen_u: Set[int] = set()
                            u_list: List[int] = []
                            for uid in uids:
                                if not _is_unit_id(uid):
                                    errors.append(f"Entry {eid}: invalid db_ref.unit_ids item {uid!r}.")
                                elif uid in seen_u:
                                    errors.append(f"Entry {eid}: duplicate db_ref.unit_ids item {uid}.")
                                else:
                                    seen_u.add(uid)
                                    u_list.append(uid)
                            unit_ids = tuple(u_list)
            if "voice_id" in raw_e:
                vid = raw_e["voice_id"]
                if not isinstance(vid, str) or not _VOICE_ID_RE.fullmatch(vid):
                    errors.append(f"Entry {eid}: invalid voice_id {vid!r}.")
                else:
                    voice_id = vid

        if status == "active":
            indexed_surface_count += 1 + len(aliases_jp)
            if indexed_surface_count > MAX_INDEXED_SURFACES:
                raise GlossaryLimitError(
                    f"Total indexed surfaces exceed maximum {MAX_INDEXED_SURFACES}."
                )

        entry_obj = GlossaryEntry(
            id=eid,
            status=status,
            replaced_by=replaced_by,
            category=cat,
            subtype=subtype if isinstance(subtype, str) else "",
            jp=jp,
            aliases_jp=aliases_jp,
            en=en,
            plural_en=plural_en if isinstance(plural_en, str) else "",
            entity_id=entity_id,
            surface_role=surface_role,
            gender=gender,
            pronoun=pronoun,
            number=number,
            gender_status=gender_status,
            self_ref_style=self_ref_style,
            has_explicit_self_ref_style=has_explicit_self_ref,
            members=members,
            base_unit_id=base_unit_id,
            unit_ids=unit_ids,
            voice_id=voice_id,
            mode=mode,
            contexts=contexts,
            boundary_override=boundary_override,
            allow_honorific_slot=allow_honorific_slot,
            jp_exclude=jp_exclude,
            enforce=enforce,
            avoid=avoid,
            speaker_hint=str(raw_e.get("speaker_hint", "")),
            target_hint=str(raw_e.get("target_hint", "")),
            provenance=str(raw_e.get("provenance", "")),
            notes=str(raw_e.get("notes", "")),
        )
        by_id[eid] = entry_obj
        parsed_entries.append(entry_obj)

    # Voices validation
    raw_voices = data.get("character_voices")
    voices_by_id: Dict[str, CharacterVoice] = {}
    voices_by_entity: Dict[int, CharacterVoice] = {}
    voice_referenced_entities: Set[int] = set()
    if not isinstance(raw_voices, list):
        errors.append("character_voices must be an array.")
    else:
        if len(raw_voices) > MAX_VOICES:
            raise GlossaryLimitError(f"character_voices count {len(raw_voices)} exceeds {MAX_VOICES}.")
        for vi, rv in enumerate(raw_voices):
            if not isinstance(rv, dict):
                errors.append(f"character_voices[{vi}] must be an object.")
                continue
            extra_vk = set(rv.keys()) - ALLOWED_VOICE_KEYS
            if extra_vk:
                errors.append(f"character_voices[{vi}] unexpected keys: {sorted(extra_vk)}")
            for req in ("voice_id", "entity_id", "first_person_jp", "calls_yuuki", "speech_markers_jp", "tone", "tl_guidance"):
                if req not in rv:
                    errors.append(f"character_voices[{vi}] missing required key {req!r}.")
            vid = rv.get("voice_id")
            if not isinstance(vid, str) or not _VOICE_ID_RE.fullmatch(vid):
                errors.append(f"character_voices[{vi}].voice_id invalid: {vid!r}.")
                continue
            if vid in voices_by_id:
                errors.append(f"Duplicate voice_id {vid!r}.")
                continue
            veid = rv.get("entity_id")
            if not _is_pos_int(veid) or veid not in by_id or by_id[veid].entity_id is not None:
                errors.append(f"character_voices[{vi}] ({vid}): entity_id {veid!r} must reference a canonical entry.")
                continue
            voice_referenced_entities.add(veid)
            if by_id[veid].voice_id != vid:
                errors.append(f"character_voices[{vi}] ({vid}): voice reciprocity mismatch for entity {veid}.")

            ex_uids: Tuple[int, ...] = ()
            if "exclude_unit_ids" in rv:
                raw_ex = rv["exclude_unit_ids"]
                if not isinstance(raw_ex, list):
                    errors.append(f"character_voices[{vi}].exclude_unit_ids must be an array.")
                else:
                    seen_ex: Set[int] = set()
                    ex_list: List[int] = []
                    for u in raw_ex:
                        if not _is_unit_id(u):
                            errors.append(f"character_voices[{vi}].exclude_unit_ids invalid id {u!r}.")
                        elif u in seen_ex:
                            errors.append(f"character_voices[{vi}].exclude_unit_ids duplicate {u}.")
                        else:
                            seen_ex.add(u)
                            ex_list.append(u)
                    ex_uids = tuple(ex_list)

            fp_jp = _check_str_array(
                rv.get("first_person_jp", []),
                label=f"character_voices[{vi}].first_person_jp",
                errors=errors,
                max_item_chars=MAX_MATCHING_LITERAL_CHARS,
            )
            sm_jp = _check_str_array(
                rv.get("speech_markers_jp", []),
                label=f"character_voices[{vi}].speech_markers_jp",
                errors=errors,
                max_item_chars=MAX_MATCHING_LITERAL_CHARS,
            )
            calls_yuuki = rv.get("calls_yuuki", "")
            if not isinstance(calls_yuuki, str) or len(calls_yuuki) > MAX_PROSE_STRING_CHARS:
                errors.append(f"character_voices[{vi}].calls_yuuki invalid.")
            tone = rv.get("tone", "")
            if not _is_nonempty_str(tone):
                errors.append(f"character_voices[{vi}].tone must be a bounded non-empty string.")
            tl_guidance = rv.get("tl_guidance", "")
            if not _is_nonempty_str(tl_guidance):
                errors.append(f"character_voices[{vi}].tl_guidance must be a bounded non-empty string.")

            v_obj = CharacterVoice(
                voice_id=vid,
                entity_id=veid,
                exclude_unit_ids=ex_uids,
                first_person_jp=fp_jp,
                calls_yuuki=calls_yuuki if isinstance(calls_yuuki, str) else "",
                speech_markers_jp=sm_jp,
                tone=tone if isinstance(tone, str) else "",
                tl_guidance=tl_guidance if isinstance(tl_guidance, str) else "",
            )
            voices_by_id[vid] = v_obj
            voices_by_entity[veid] = v_obj

    # Unit overrides & non_playable_units validation
    raw_overrides = data.get("unit_overrides")
    raw_npu = data.get("non_playable_units")
    combined_unit_records = 0
    if isinstance(raw_overrides, dict):
        combined_unit_records += len(raw_overrides)
    if isinstance(raw_npu, dict):
        combined_unit_records += len(raw_npu)
    if combined_unit_records > MAX_UNIT_DISPLAY_RECORDS:
        raise GlossaryLimitError(
            f"Combined unit_overrides and non_playable_units ({combined_unit_records}) exceeds {MAX_UNIT_DISPLAY_RECORDS}."
        )

    unit_overrides: Dict[str, UnitOverrideRecord] = {}
    override_ref_ids: Set[int] = set()
    if not isinstance(raw_overrides, dict):
        errors.append("unit_overrides must be an object.")
    else:
        for uid_str, ov in raw_overrides.items():
            if not isinstance(uid_str, str) or not _SIX_DIGIT_RE.fullmatch(uid_str):
                errors.append(f"unit_overrides key {uid_str!r} must be a 6-digit string.")
                continue
            if not isinstance(ov, dict):
                errors.append(f"unit_overrides[{uid_str!r}] must be an object.")
                continue
            extra_ok = set(ov.keys()) - ALLOWED_OVERRIDE_KEYS
            if extra_ok:
                errors.append(f"unit_overrides[{uid_str!r}] unexpected keys: {sorted(extra_ok)}")
            ref_char = ov.get("entry_id")
            disp_en = ov.get("display_en")
            if not _is_nonempty_str(disp_en):
                errors.append(f"unit_overrides[{uid_str!r}].display_en must be a non-empty bounded string.")
            char_entry: Optional[GlossaryEntry] = None
            if not _is_pos_int(ref_char) or ref_char not in by_id:
                errors.append(f"unit_overrides[{uid_str!r}].entry_id={ref_char!r} does not exist.")
            else:
                override_ref_ids.add(ref_char)
                char_entry = by_id[ref_char]
                if char_entry.entity_id is not None or char_entry.category != "character":
                    errors.append(f"unit_overrides[{uid_str!r}].entry_id must reference a canonical 'character'.")
            ref_var: Optional[int] = None
            var_entry: Optional[GlossaryEntry] = None
            if "variant_entry_id" in ov:
                rv_id = ov["variant_entry_id"]
                if not _is_pos_int(rv_id) or rv_id not in by_id:
                    errors.append(f"unit_overrides[{uid_str!r}].variant_entry_id={rv_id!r} does not exist.")
                else:
                    ref_var = rv_id
                    override_ref_ids.add(rv_id)
                    var_entry = by_id[rv_id]
                    if var_entry.entity_id is not None or var_entry.category != "variant":
                        errors.append(
                            f"unit_overrides[{uid_str!r}].variant_entry_id must reference a canonical 'variant'."
                        )
            if "base_en" in ov:
                if not _is_nonempty_str(ov["base_en"]):
                    errors.append(f"unit_overrides[{uid_str!r}].base_en must be a non-empty string.")
                elif char_entry is not None and ov["base_en"] != char_entry.en:
                    errors.append(f"unit_overrides[{uid_str!r}].base_en mismatch with canonical character.")
            if "variant_en" in ov:
                if not _is_nonempty_str(ov["variant_en"]):
                    errors.append(f"unit_overrides[{uid_str!r}].variant_en must be a non-empty string.")
                elif var_entry is not None and ov["variant_en"] != var_entry.en:
                    errors.append(f"unit_overrides[{uid_str!r}].variant_en mismatch with canonical variant.")
            if "notes" in ov and (not isinstance(ov["notes"], str) or len(ov["notes"]) > MAX_PROSE_STRING_CHARS):
                errors.append(f"unit_overrides[{uid_str!r}].notes must be a bounded string.")

            if isinstance(disp_en, str) and isinstance(ref_char, int):
                unit_overrides[uid_str] = UnitOverrideRecord(
                    unit_id=uid_str,
                    entry_id=ref_char,
                    display_en=disp_en,
                    variant_entry_id=ref_var,
                    base_en=ov.get("base_en") if isinstance(ov.get("base_en"), str) else None,
                    variant_en=ov.get("variant_en") if isinstance(ov.get("variant_en"), str) else None,
                    notes=ov.get("notes", "") if isinstance(ov.get("notes"), str) else "",
                )

    non_playable_units: Dict[str, NonPlayableUnitRecord] = {}
    npu_ref_ids: Set[int] = set()
    if raw_npu is not None:
        if not isinstance(raw_npu, dict):
            errors.append("non_playable_units must be an object.")
        else:
            for uid_str, val in raw_npu.items():
                if not isinstance(uid_str, str) or not _SIX_DIGIT_RE.fullmatch(uid_str):
                    errors.append(f"non_playable_units key {uid_str!r} must be a 6-digit string.")
                    continue
                if not isinstance(val, dict):
                    errors.append(f"non_playable_units[{uid_str!r}] must be an object.")
                    continue
                extra_nk = set(val.keys()) - ALLOWED_NPU_KEYS
                if extra_nk:
                    errors.append(f"non_playable_units[{uid_str!r}] unexpected keys: {sorted(extra_nk)}")
                disp = val.get("display_en")
                if not _is_nonempty_str(disp):
                    errors.append(f"non_playable_units[{uid_str!r}].display_en must be a non-empty bounded string.")
                ref_eid: Optional[int] = None
                if "entry_id" in val:
                    reid = val["entry_id"]
                    if not _is_pos_int(reid) or reid not in by_id or by_id[reid].entity_id is not None:
                        errors.append(
                            f"non_playable_units[{uid_str!r}].entry_id={reid!r} must reference a canonical entry."
                        )
                    else:
                        ref_eid = reid
                        npu_ref_ids.add(reid)
                if "notes" in val and (not isinstance(val["notes"], str) or len(val["notes"]) > MAX_PROSE_STRING_CHARS):
                    errors.append(f"non_playable_units[{uid_str!r}].notes must be a bounded string.")
                if isinstance(disp, str):
                    non_playable_units[uid_str] = NonPlayableUnitRecord(
                        unit_id=uid_str,
                        display_en=disp,
                        entry_id=ref_eid,
                        notes=val.get("notes", "") if isinstance(val.get("notes"), str) else "",
                    )

    # Cross-entry references, gender_status gate, replacement chains, deprecation safety
    active_ref_targets: Set[int] = set()
    for eid, entry in by_id.items():
        canon = entry
        if entry.entity_id is not None:
            if entry.entity_id not in by_id:
                errors.append(f"Entry {eid}: entity_id {entry.entity_id} does not exist.")
                continue
            target = by_id[entry.entity_id]
            if target.entity_id is not None:
                errors.append(f"Entry {eid}: entity_id {entry.entity_id} points to a non-canonical entry.")
            canon = target
            if entry.status == "active":
                active_ref_targets.add(entry.entity_id)

        for mid in entry.members:
            if mid not in by_id or by_id[mid].entity_id is not None:
                errors.append(f"Entry {eid}: members contains invalid/non-canonical id {mid}.")
            elif entry.status == "active":
                active_ref_targets.add(mid)

        if entry.voice_id is not None:
            if entry.voice_id not in voices_by_id:
                errors.append(f"Entry {eid}: voice_id {entry.voice_id!r} not found in character_voices.")
            elif voices_by_id[entry.voice_id].entity_id != eid:
                errors.append(f"Entry {eid}: voice reciprocity mismatch for {entry.voice_id!r}.")

        if entry.status == "active" and entry.mode == "auto":
            if canon.gender_status != "verified":
                errors.append(
                    f"Entry {eid}: mode='auto' forbidden when canonical entity {canon.id} has gender_status={canon.gender_status!r}."
                )

    _validate_replacement_chains(by_id, errors)

    for eid, entry in by_id.items():
        if entry.status == "deprecated":
            if eid in active_ref_targets:
                errors.append(f"Deprecated entry {eid} is still referenced by active alias/nickname/members.")
            if eid in override_ref_ids:
                errors.append(f"Deprecated entry {eid} is still referenced by unit_overrides.")
            if eid in npu_ref_ids:
                errors.append(f"Deprecated entry {eid} is still referenced by non_playable_units.")
            if eid in voice_referenced_entities:
                errors.append(f"Deprecated entry {eid} is still referenced by character_voices.")

    if not errors:
        _validate_candidate_and_display_conflicts(parsed_entries, errors)

    if errors:
        raise GlossaryValidationError(errors)

    if sha256 is None or byte_size is None:
        canonical_bytes = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if sha256 is None:
            sha256 = hashlib.sha256(canonical_bytes).hexdigest()
        if byte_size is None:
            byte_size = len(canonical_bytes)

    return ImmutableCatalogue(
        schema_version=SCHEMA_VERSION,
        contract_revision=CONTRACT_REVISION,
        profile=CONSUMER_PROFILE,
        sha256=sha256,
        byte_size=byte_size,
        role=role,
        updated_at=updated_at,
        entries=tuple(parsed_entries),
        entries_by_id=freeze_mapping(by_id),
        unit_overrides=freeze_mapping(unit_overrides),
        non_playable_units=freeze_mapping(non_playable_units),
        honorific_suffixes=suffixes,
        slot_to_en=freeze_mapping(slot_to_en),
        suffix_lexeme_excludes=lex_excl,
        standalone_or_kinship=standalone,
        voices_by_id=freeze_mapping(voices_by_id),
        voices_by_entity=freeze_mapping(voices_by_entity),
        protected_contexts=protected_contexts,
        indexed_surface_count=indexed_surface_count,
    )
