"""Bounded native data checks. Never compile patterns supplied by the directory."""
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from .unit_name_composer import normalize_variant_jp

IDENTITY_FIELDS: Set[str] = {
    "gender",
    "pronoun",
    "number",
    "gender_status",
    "self_ref_style",
    "members",
    "voice",
}
ALLOWED_CATEGORIES: Set[str] = {"character", "nickname", "guild", "term", "variant"}
ALLOWED_STATUS: Set[str] = {"active", "deprecated"}
ALLOWED_SURFACE_ROLES: Set[str] = {"alias", "nickname"}
ALLOWED_GENDERS: Set[str] = {"F", "M", "U", "N"}
ALLOWED_PRONOUNS: Set[str] = {"she", "he", "they", "it"}
ALLOWED_NUMBERS: Set[str] = {"singular", "plural"}
ALLOWED_GENDER_STATUS: Set[str] = {"verified", "unverified"}
ALLOWED_SELF_REF: Set[str] = {"first_person", "third_person_name", "mixed"}
ALLOWED_MODES: Set[str] = {"auto", "context_gated", "scoped", "prompt_only"}
ALLOWED_CONTEXTS: Set[str] = {"all", "dialogue", "ui", "unit_name", "profile"}
ALLOWED_BOUNDARIES: Set[str] = {"katakana_word", "none"}
ALLOWED_ENFORCE: Set[str] = {"error", "warning", "advisory", "none"}
ALLOWED_TAGS: Set[str] = {"F", "M", "PL", "IT", "U"}
FORBIDDEN_TOOL_KEYS: Set[str] = {"files_glob", "file_glob", "repo_path", "repo_paths"}

ALLOWED_ENTRY_KEYS: Set[str] = {
    "id",
    "status",
    "replaced_by",
    "category",
    "subtype",
    "jp",
    "aliases_jp",
    "en",
    "plural_en",
    "entity_id",
    "surface_role",
    "gender",
    "pronoun",
    "number",
    "gender_status",
    "self_ref_style",
    "members",
    "voice",
    "mode",
    "contexts",
    "boundary_override",
    "allow_honorific_slot",
    "jp_exclude",
    "enforce",
    "avoid",
    "speaker_hint",
    "target_hint",
    "provenance",
    "notes",
}


# Fixed declaration semantics from CONTRACT.md sections 3, 5 and 6.
# Do not derive these constants from candidate glossary data.
_SUPPORTED_PLACEHOLDER = {
    "template": "[[G_{tag}_{id}]]",
    "slotted_template": "[[G_{tag}_{id}:{slot}]]",
    "regex": r"\[\[G_(F|M|PL|IT|U)_(\d{4,})(?::([a-z0-9_]+))?\]\]",
    "leak_regex": r"\[\[[Gg]_[^\]]*\]\]|\[\[[Gg]_|(?<![A-Za-z0-9_])[Gg]_[A-Za-z]+_\d{4,}(?::[A-Za-z0-9_]+)?(?![A-Za-z0-9_])",
}
_SUPPORTED_RULE_ID = "TL_NOTE_LEAK"
_SUPPORTED_RULE_PATTERN = r"\bTL\s*Note\s*:"


def validate_supported_rule_declarations(data: Any) -> List[str]:
    """Check the fixed rule declarations only, without compiling candidate regex.

    This is one acceptance predicate, not a complete safe-external loader.
    Shape, duplicate keys, resource bounds, identity and runtime checks are
    separate obligations. Rule reason/protected-context prose is not policy.
    """
    if not isinstance(data, dict):
        return ["Supported rule declarations require a glossary object."]
    errors: List[str] = []
    meta = data.get("meta")
    ph = meta.get("placeholder") if isinstance(meta, dict) else None
    if not isinstance(ph, dict):
        errors.append("Unsupported meta.placeholder declaration.")
    else:
        for key, expected in _SUPPORTED_PLACEHOLDER.items():
            if ph.get(key) != expected:
                errors.append(f"Unsupported meta.placeholder.{key} declaration.")
        tags = ph.get("tags")
        if (
            not isinstance(tags, list)
            or len(tags) != len(ALLOWED_TAGS)
            or any(not isinstance(tag, str) for tag in tags)
            or set(tags) != ALLOWED_TAGS
        ):
            errors.append("Unsupported meta.placeholder.tags declaration.")

    guardrails = data.get("guardrails")
    rules = guardrails.get("forbidden_rhs_patterns") if isinstance(guardrails, dict) else None
    if (
        not isinstance(rules, list)
        or len(rules) != 1
        or not isinstance(rules[0], dict)
        or rules[0].get("id") != _SUPPORTED_RULE_ID
        or rules[0].get("pattern") != _SUPPORTED_RULE_PATTERN
    ):
        errors.append("Unsupported guardrails.forbidden_rhs_patterns: expected exactly the fixed TL_NOTE_LEAK rule.")
    return errors


def validate_candidate_conflicts(entries) -> List[str]:
    """Conservative safe-profile equal-priority collision predicate.

    Run on structurally validated entries. Identical literal surfaces with
    distinct source IDs, equal nickname priority and overlapping contexts can
    be simultaneous regardless of gating, boundary or exclusion policy.
    Different-length and nickname-vs-character precedence remain intentional.
    """
    errors: List[str] = []
    seen: Dict[Tuple[str, bool], List[Tuple[int, Set[str]]]] = {}
    for entry in entries:
        if entry.get("status", "active") != "active":
            continue
        if entry["category"] not in ("character", "nickname"):
            continue
        if entry.get("mode", "prompt_only") not in ("auto", "context_gated"):
            continue
        eid = entry["id"]
        contexts = set(entry.get("contexts", ["all"]))
        for surface in dict.fromkeys([entry["jp"], *entry.get("aliases_jp", [])]):
            key = (surface, entry["category"] == "nickname")
            previous = seen.setdefault(key, [])
            for other_id, other_contexts in previous:
                if eid != other_id and (
                    "all" in contexts or "all" in other_contexts or contexts & other_contexts
                ):
                    errors.append(
                        f"Conflicting equal-priority candidates {other_id} and {eid} for {surface!r}."
                    )
                    return errors
            previous.append((eid, contexts))
    return errors


def _is_entry_id(value: Any) -> bool:
    return type(value) is int and value > 0


def validate_replacement_chains(by_id: Dict[int, Dict[str, Any]]) -> List[str]:
    """Validate explicit successor chains, without rewriting any references."""
    errors: List[str] = []
    resolved: Dict[int, Optional[str]] = {}
    for eid, entry in by_id.items():
        if "replaced_by" not in entry:
            continue
        if entry.get("status", "active") != "deprecated":
            errors.append(f"Entry {eid}: replaced_by is only allowed when status == 'deprecated'.")
            continue
        path: Set[int] = set()
        current = eid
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
            if node.get("status", "active") == "active":
                if "replaced_by" in node:
                    reason = "active terminal declares replaced_by"
                break
            if "replaced_by" not in node:
                reason = "replacement chain ends at non-active entry"
                break
            successor = node["replaced_by"]
            if not _is_entry_id(successor) or successor not in by_id:
                reason = "invalid or missing replaced_by target"
                break
            current = successor
        for visited in path:
            resolved[visited] = reason
        if reason is not None:
            errors.append(f"Entry {eid}: {reason}.")
    return errors


def validate_display_conflicts(entries) -> List[str]:
    """Check normalized composer keys; do not change reference composition."""
    errors: List[str] = []
    seen: Dict[Tuple[str, str], Tuple[int, str]] = {}
    for entry in entries:
        if entry.get("status", "active") != "active" or entry["category"] not in ("character", "variant"):
            continue
        for surface in [entry["jp"], *entry.get("aliases_jp", [])]:
            key = (entry["category"], normalize_variant_jp(surface))
            previous = seen.setdefault(key, (entry["id"], entry["en"]))
            if previous[1] != entry["en"]:
                errors.append(
                    f"Conflicting normalized display values for {key!r}: entries {previous[0]} and {entry['id']}."
                )
    return errors



def _require(ok, label):
    if not ok:
        raise ValueError(f"Invalid glossary field or reference: {label}")


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _strings(values):
    return isinstance(values, list) and len(values) <= 256 and all(map(_text, values))


def _bounded(value, depth=0):
    _require(depth <= 16, "nesting depth")
    if isinstance(value, dict):
        _require(not FORBIDDEN_TOOL_KEYS.intersection(value), "tool-specific field")
        for key, item in value.items():
            _bounded(key, depth + 1)
            _bounded(item, depth + 1)
    elif isinstance(value, list):
        _require(len(value) <= 10000, "array size")
        for item in value:
            _bounded(item, depth + 1)
    elif isinstance(value, str):
        _require(len(value) <= 16384 and "\0" not in value, "string")
        value.encode("utf-8")


def _rules(rules, hon):
    _require(isinstance(rules, dict) and isinstance(hon, dict), "rule domains")
    _require(set(rules) == {"meta", "guardrails"}, "rules")
    errors = validate_supported_rule_declarations(rules)
    if errors:
        raise ValueError(errors[0])
    meta = rules["meta"]
    _require(_text(meta["role"]) and _text(meta["updated_at"]) and isinstance(meta["policy"], dict),
             "metadata")
    ranges = meta["id_ranges"]
    for name in ("character", "nickname_or_title", "guild", "term_or_location", "variant"):
        pair = ranges[name]
        _require(isinstance(pair, list) and len(pair) == 2 and all(map(_is_entry_id, pair))
                 and pair[0] <= pair[1], name)
    guard = rules["guardrails"]
    _require(_text(guard["forbidden_rhs_patterns"][0]["reason"])
             and _strings(guard["protected_contexts"]), "guardrails")
    _require(set(hon) == {"policy", "suffixes", "suffix_lexeme_excludes", "standalone_or_kinship"},
             "honorific fields")
    _require(_text(hon["policy"]) and _strings(hon["suffix_lexeme_excludes"])
             and _strings(hon["standalone_or_kinship"]), "honorifics")
    slots, surfaces = set(), set()
    _require(isinstance(hon["suffixes"], list) and 0 < len(hon["suffixes"]) <= 64, "suffixes")
    for item in hon["suffixes"]:
        slot = item["slot"]
        _require(set(item) == {"slot", "jp", "en"} and re.fullmatch("[a-z0-9_]{1,64}", slot)
                 and slot not in slots and _text(item["en"]) and len(item["en"]) <= 64
                 and item["jp"] and _strings(item["jp"]), slot)
        slots.add(slot)
        for surface in item["jp"]:
            _require(surface not in surfaces, "duplicate honorific")
            surfaces.add(surface)


_ENUMS = {
    "status": ALLOWED_STATUS, "mode": ALLOWED_MODES, "enforce": ALLOWED_ENFORCE,
    "boundary_override": ALLOWED_BOUNDARIES, "gender": ALLOWED_GENDERS,
    "pronoun": ALLOWED_PRONOUNS, "gender_status": ALLOWED_GENDER_STATUS,
    "number": ALLOWED_NUMBERS, "self_ref_style": ALLOWED_SELF_REF,
}


def _entry(row, index, voices):
    eid, cat = row["id"], row["category"]
    active = row.get("status") != "deprecated"
    mode = row.get("mode", "prompt_only")
    _require(0 < eid <= 999999999 and cat in ALLOWED_CATEGORIES and row.keys() <= ALLOWED_ENTRY_KEYS, eid)
    _require(_text(row["jp"]) and _text(row["en"]) and len(row["en"]) <= 1024, eid)
    _require("[[g_" not in row["en"].lower(), eid)
    for key in ("subtype", "speaker_hint", "target_hint", "plural_en", "notes", "provenance"):
        if key in row:
            _require(isinstance(row[key], str), (eid, key))
    for key, allowed in _ENUMS.items():
        if key in row:
            _require(row[key] in allowed, (eid, key))
    _require(mode != "scoped" or cat == "variant", eid)
    _require(type(row.get("allow_honorific_slot", True)) is bool, eid)
    contexts = row.get("contexts", ["all"])
    _require(_strings(contexts) and contexts and set(contexts) <= ALLOWED_CONTEXTS, eid)
    for key in ("aliases_jp", "jp_exclude", "avoid"):
        _require(_strings(row.get(key, [])), (eid, key))

    def target(key):
        _require(_is_entry_id(key) and key != eid and key in index, (eid, key))
        other = index[key]
        _require("entity_id" not in other and (not active or other.get("status") != "deprecated"), eid)
        return other

    canonical = row
    if "entity_id" in row:
        canonical = target(row["entity_id"])
        _require(row.get("surface_role") in ALLOWED_SURFACE_ROLES and not IDENTITY_FIELDS.intersection(row), eid)
    else:
        _require("surface_role" not in row, eid)
    if cat == "character" or (cat == "nickname" and mode in ("auto", "context_gated")):
        _require({"gender", "pronoun", "gender_status"} <= canonical.keys(), eid)
    if active and mode == "auto":
        _require(canonical.get("gender_status") == "verified", eid)
    if "members" in row:
        members = row["members"]
        _require(cat == "character" and isinstance(members, list) and members
                 and len(members) == len(set(members)), eid)
        for mid in members:
            other = target(mid)
            _require(other["category"] == "character" and "members" not in other, eid)
    if "voice" in row:
        voice = row["voice"]
        key = voice["key"]
        _require(active and re.fullmatch("[a-z0-9_]+", key) and key not in voices, eid)
        voices.add(key)
        _require(_strings(voice["first_person_jp"]) and _strings(voice["speech_markers_jp"])
                 and isinstance(voice["calls_yuuki"], str) and _text(voice["tone"])
                 and _text(voice["tl_guidance"]), key)


def validate(files):
    _bounded(files)
    _rules(files["rules"], files["honorifics"])
    index = {row["id"]: row for rows in files.values() if isinstance(rows, list) for row in rows}
    voices = set()
    _require(len(index) <= 10000, "entry count")
    for row in index.values():
        _entry(row, index, voices)
    _require(sum(1 + len(r.get("aliases_jp", ())) for r in index.values()) <= 32768, "surfaces")
    for check, arg in ((validate_replacement_chains, index),
                       (validate_candidate_conflicts, index.values()),
                       (validate_display_conflicts, index.values())):
        errors = check(arg)
        if errors:
            raise ValueError(errors[0])
    for uid, item in files["units"]["exceptions"].items():
        _require(item.keys() <= {"entry_id", "owner", "display_en", "notes"}
                 and _text(item["display_en"]), uid)
    chars = {r["id"]: r for r in files["characters"]}
    refs = files["units"]["references"]
    for uid, owner in refs.items():
        row = chars[owner]
        qualified = re.fullmatch(r"([^（）]+)（([^（）]+)）", row["jp"])
        if not qualified:
            continue
        bases = [c for c in chars.values() if c["jp"] == qualified[1]
                 and "entity_id" not in c and c.get("status", "active") == "active"]
        variants = [v for v in files["variants"] if v["jp"] == qualified[2]
                    and v.get("status", "active") == "active"]
        if len(bases) != 1 or len(variants) != 1:
            raise ValueError(f"Unresolved qualified display: {uid}")
        base, variant = bases[0], variants[0]
        if row["en"] != f"{base['en']} ({variant['en']})":
            raise ValueError(f"Inconsistent qualified display: {uid}")
