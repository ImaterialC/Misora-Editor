"""Conservative cross-release comparisons on immutable views."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from . import global_reference
from .installed_bundles import inspect_file
from .story_family import ADV, LIPSYNC, MOVIE


def units(view):
    return len({s.box for s in view.slots if s.box and not s.continuation})


def address(family, slot):
    if slot.continuation:
        return None
    if family is MOVIE:
        return slot.metadata or None
    if slot.cues:
        return slot.role, slot.context, slot.cues
    if family is ADV and slot.role in {"title", "summary", "subtitle", "choice", "location"}:
        return slot.role, slot.context
    return None


def _bounded(view):
    """Single unvoiced PRINT between two unique voiced anchors in the same scene."""
    lines = [s for s in view.slots if s.role == "dialogue"]
    voices = Counter(view.voices)
    bounded = {}
    for before, line, after in zip(lines, lines[1:], lines[2:]):
        if (line.cues or not line.control or before.context != line.context
                or after.context != line.context or before.continuation
                or line.continuation or after.continuation
                or any(len(s.cues) != 1 or voices[s.cues[0]] != 1 for s in (before, after))):
            continue
        bounded[line.index] = (before.cues, line.control, after.control, after.cues)
    return bounded


def align(family, source, target):
    """Return source-key -> target slot. Never zip on drift or reuse a destination."""
    if (source.layout == target.layout and source.asset == target.asset
            and not any(s.continuation for s in (*source.slots, *target.slots))
            and family is not LIPSYNC):
        return {s.key: s for s in target.slots}
    if family is ADV and source.voices and target.voices and set(source.voices).isdisjoint(target.voices):
        return {}
    left = Counter(address(family, s) for s in source.slots)
    right = defaultdict(list)
    for s in target.slots:
        right[address(family, s)].append(s)
    result = {}
    for s in source.slots:
        identity = address(family, s)
        if identity and left[identity] == 1 and len(right[identity]) == 1:
            result[s.key] = right[identity][0]
    if family is ADV and not (source.warnings or target.warnings):
        bounds = _bounded(target)
        gaps = {(bounds[s.index], s.context, s.role): s for s in target.slots if s.index in bounds}
        bounds = _bounded(source)
        for s in source.slots:
            if s.index in bounds:
                other = gaps.get((bounds[s.index], s.context, s.role))
                if other:
                    result[s.key] = other
    return result


def variants(item, view, registry, audit=None, *, jp=None):
    siblings = tuple((path, inspect_file(item, path, registry)) for path in item.siblings)
    provenance = global_reference.classify_provenance(item, view, jp)
    if provenance in (global_reference.PROVENANCE_JP_TRANSLATION, global_reference.PROVENANCE_UNCATALOGUED):
        return siblings, None
    base = global_reference.baseline(item, view, (v for _, v in siblings), audit)
    return siblings, base


def _delta(current, reference):
    have, want = Counter(current), Counter(reference)
    return tuple((want - have).elements()), tuple((have - want).elements())


@dataclass(frozen=True)
class Comparison:
    origin: str
    summary: str
    details: tuple[str, ...]
    review: bool
    regional_difference: bool = False
    audio_unverified: tuple[str, ...] = ()
    provenance: str = ""


def compare(audit, item, view, jp, inspection):
    from . import voice_evidence
    from .installed_bundles import structural_warnings

    notes = list(view.warnings)
    audio = []
    regional_difference = False
    provenance = global_reference.classify_provenance(item, view, jp)
    exact = provenance == global_reference.PROVENANCE_OFFICIAL_GLOBAL
    same_jp = bool(jp and jp.sha == view.sha)
    jp_translation = provenance == global_reference.PROVENANCE_JP_TRANSLATION
    origin = (
        "Global + JP" if exact and same_jp else
        "Global" if exact else
        "JP" if same_jp else
        "JP translation (Global overlap)" if jp_translation else
        "Unknown"
    )
    local_bad_warnings = structural_warnings(view, jp)
    has_real_findings = any(f.status in ("UNTRANSLATED_JP", "MISSING_EMPTY") for f in inspection.findings)
    if exact:
        review = bool(view.hazards or local_bad_warnings or has_real_findings)
    else:
        review = bool(view.hazards or local_bad_warnings or inspection.findings or not jp)
    siblings, base, receipt = (), None, None
    need_global_base = provenance in (
        global_reference.PROVENANCE_OFFICIAL_GLOBAL,
        global_reference.PROVENANCE_GLOBAL_DERIVATIVE,
    )
    try:
        siblings = tuple((path, inspect_file(item, path, audit.registry)) for path in item.siblings)
        if not audit.read_only and item.global_sha and need_global_base:
            receipt = global_reference.receipt(audit, item, view.sha)
        if need_global_base:
            base = global_reference.baseline(item, view, (v for _, v in siblings), audit)
        if not base and not item.global_sha:
            notes.append("No Global catalog entry")
    except Exception as exc:
        if need_global_base:
            notes.append(f"Global comparison incomplete: {exc}")
            if not exact:
                review = True
    if base and not exact:
        mapping = align(item.family, view, base)
        changed = [s.cues or s.key for s in view.slots
                   if s.key in mapping and (s.text, s.placeholder) !=
                   (mapping[s.key].text, mapping[s.key].placeholder)]
        notes.append(f"Compared to Global: {len(mapping)} aligned fields, "
                     f"{len(changed)} changed: {changed[:30]}")
        missing_g, extra_g = _delta(view.voices, base.voices)
        if missing_g:
            notes.append("Present in Global but not installed here: " + ", ".join(missing_g))
        if extra_g:
            notes.append("Additional local cues vs Global: " + ", ".join(extra_g))
        diff = view.differences(base)
        if diff:
            notes.append("Global differences: " + ", ".join(diff))
        if not same_jp:
            if not diff and len(mapping) == len(view.slots) == len(base.slots):
                origin = "Global-compatible edits" if changed else "Global repack"
            elif mapping:
                origin = "Mixed / uncertain"
    if jp and not exact and not same_jp and view.layout == jp.layout:
        if jp_translation:
            origin = "JP translation (Global overlap)"
        elif not base:
            origin = "JP-compatible"
        elif origin == "Mixed / uncertain":
            origin = "JP layout / Global overlap"
    if provenance == global_reference.PROVENANCE_GLOBAL_DERIVATIVE and not same_jp:
        review = True
    if receipt:
        origin = "Reviewed merge"
    if inspection.jp_labels:
        notes.append(f"Japanese nameplates: {inspection.jp_labels}")
        if not exact and not jp_translation and provenance == global_reference.PROVENANCE_GLOBAL_DERIVATIVE:
            review = True
    if inspection.findings:
        copies = sum(f.status == "UNTRANSLATED_JP" and f.slot.text == f.original
                     for f in inspection.findings)
        notes.append(f"Translation findings: {len(inspection.findings)} · exact JP copies: {copies}")
    if not jp:
        notes.append("JP coverage unavailable")
    else:
        if item.source:
            notes.append(f"JP TruthVersion {item.source.version}")
        notes.extend(f"JP: {w}" for w in jp.warnings)
        jp_bad_warnings = structural_warnings(jp)
        if not exact:
            review |= bool(jp_bad_warnings)
        missing, extra = _delta(view.voices, jp.voices)
        regional_difference = bool(view.differences(jp) or units(view) != units(jp)
                                   or view.voices != jp.voices)
        if units(view) != units(jp):
            notes.append(f"Net JP unit difference: {units(jp)-units(view):+d}")
        for side, v in (("Local", view), ("JP", jp)):
            repeated = [cue for cue, n in Counter(v.voices).items() if n > 1]
            if repeated:
                notes.append(f"{side} repeated cues: " + ", ".join(repeated))
                if not exact and not jp_translation and provenance == global_reference.PROVENANCE_GLOBAL_DERIVATIVE:
                    review = True
        if item.family is ADV and view.voices and jp.voices:
            common = sum((Counter(view.voices) & Counter(jp.voices)).values())
            notes.append(f"Common cue occurrences: {common}")
            def bindings(v):
                return [(s.cues, s.context, s.box, s.segment) for s in v.slots
                        if s.role == "dialogue" and s.cues]
            if view.voices == jp.voices and bindings(view) != bindings(jp):
                notes.append("Cue-to-segment bindings differ")
                regional_difference = True
                if not exact:
                    review = True
        if missing:
            notes.append("Unmatched JP cues: " + ", ".join(missing))
        if extra:
            notes.append("Local-only cues: " + ", ".join(extra))
        if not missing and not extra and view.voices != jp.voices:
            notes.append("Cue order differs")
        if not exact and not jp_translation and (units(view) != units(jp) or view.voices != jp.voices):
            review = True
        if view.layout != jp.layout:
            mapping = align(item.family, view, jp)
            bound = {s.key for s in mapping.values()}
            unknown = [s.key for s in jp.slots if s.key not in bound and s.role != "label"]
            local = [s.key for s in view.slots if s.key not in mapping and s.role != "label"]
            if unknown or local:
                notes.append(f"Unresolved fields (not proven omissions) JP {len(unknown)}, "
                             f"local {len(local)}. Compare before merging.")
                if not exact:
                    review = True
        if siblings:
            union = Counter(view.voices)
            for path, sibling in siblings:
                union |= Counter(sibling.voices)
                absent, local_only = _delta(sibling.voices, jp.voices)
                notes.append(f"Variant {path}: {len(sibling.voices)} VO · "
                             f"{len(absent)} JP unmatched, {len(local_only)} local only · {sibling.sha}")
            notes.append(f"Unmatched JP cues across variants: {sum((Counter(jp.voices)-union).values())}. "
                         "Active variant unknown.")
        if item.family is ADV and jp.voices:
            evidence = voice_evidence.check(audit, item, jp.voices, unverified=audio)
            if evidence:
                notes.extend(evidence)
                if not exact:
                    review = True
            elif not audio:
                notes.append("JP CueName and ACB digest checked. AWB size only. Playback unverified.")
    def counts(v):
        if not v:
            return "?"
        if item.family is ADV:
            lines = sum(s.role == "dialogue" and not s.continuation for s in v.slots)
            return f"{units(v)} boxes ({v.physical} physical, {lines} PRINT), {len(v.voices)} VO"
        return f"{len(v.slots)} rows ({len(v.inactive)} disabled separately), {len(v.voices)} VO"
    summary = f"{origin} · Local {counts(view)} · Global {counts(base)} · JP {counts(jp)}"
    return Comparison(origin, summary, tuple(notes), review, regional_difference, tuple(audio), provenance)
