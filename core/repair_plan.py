"""Read-only, occurrence-addressed Global / installed / JP comparison."""
from collections import Counter
from dataclasses import dataclass, field
import re

from . import global_reference, regional_merge as merge, story_packet, story_worker as worker, voice_evidence
from .installed_bundles import _adv, _MARKUP, inspect_file, opened, structural_warnings
from .regional_integrity import units
from .story_family import ADV, LIPSYNC
from .translation_inspector import japanese

RULES = "global-repair-3.2"
ROLES = {"dialogue", "narration", "lipsync", "movie"}
_FORMAT = re.compile(r"</?(?:size|color|b|i|rub)(?:=[^<>]*)?>|\{(?:\d+|[A-Za-z_]\w*)\}|%[sd]", re.I)
_WORD = re.compile(r"[A-Za-z\u00C0-\u024F]+(?:'[A-Za-z\u00C0-\u024F]+)?")
_NEUTRAL_ONLY = re.compile(r"^[\d\s.,!?;:'\"()\-–—…~·•/%+*=#@&♪♫♡♥★☆○●◎◇◆□■△▲▽▼→←↑↓「」『』【】（）！？、。]+$")
_SUSPICIOUS_CHARS = re.compile(r"[_\\<>{}\[\]]|[^\x00-\x7f\u00C0-\u024F…’‘“”–—♪♫♡♥★☆·•※±×÷°]")
_RESOLVABLE_BLOCKER_HINTS = (
    "no safe destination",
    "conflicting edits or deletion",
    "incompatible blank or variable placeholders",
)


def language(value):
    plain = _FORMAT.sub("", "".join(story_packet.BREAK.split(value)[::2])).strip()
    if not plain:
        return "format" if value else "empty"
    plain = _MARKUP.sub("", plain).strip()
    if not plain:
        return "format"
    stripped = worker.TOKEN.sub("", plain).strip()
    if not stripped:
        return "format"
    if japanese(stripped):
        words = _WORD.findall(stripped)
        return "mixed" if words else "JP"
    if _NEUTRAL_ONLY.fullmatch(stripped):
        return "format"
    words = _WORD.findall(stripped)
    if _SUSPICIOUS_CHARS.search(stripped):
        return "uncertain"
    if words:
        return "EN"
    return "uncertain"


def stats(view):
    counts = Counter(language(s.text) for s in view.slots)
    return dict(sha=view.sha, asset=view.asset, logical=units(view), physical=view.physical,
                PRINT=sum(s.role == "dialogue" for s in view.slots), VO=len(view.voices),
                fields=len(view.slots), inactive=len(view.inactive), languages=dict(counts),
                samples=[(s.key, s.text[:120]) for s in view.slots if s.text][:4])


@dataclass
class Decision:
    row: object
    action: str = "Review"
    reason: str = ""
    evidence: dict = field(default_factory=dict)
    expected: dict = field(default_factory=dict)
    parts: dict = field(default_factory=dict)
    provenance: dict = field(default_factory=dict)
    outside: list = field(default_factory=list)
    base: str = "J"
    review: bytes = b""
    registry: str | None = None
    local: object = None
    jp: object = None
    provenance_kind: str = ""

    @property
    def key(self):
        item = self.row.item
        return f"{item.family.name}/{item.sid}"

    @property
    def path(self):
        return str(self.row.item.path)

    @property
    def binding(self):
        item = self.row.item
        signature = item.source.signature if item.source else None
        return worker.digest(worker.encode([RULES, self.key, str(item.path), item.global_sha,
                                            self.row.sha, self.row.cdn_sha, signature,
                                            self.action, self.base, self.registry, self.expected, self.parts,
                                            worker.digest(self.review)]))


def _prove_additions(item, local, jp, rows):
    mapped = [r for r in rows if any(s["from"] == "Installed" for s in r["sources"])]
    added = {r["key"] for r in rows if r not in mapped}
    if not added:
        return
    if any(any(s["from"] == "Global" for s in r["sources"]) for r in rows if r["key"] in added):
        raise ValueError("Local deletion requires comparison with Global")
    order = [s["key"] for r in mapped for s in r["sources"] if s["from"] == "Installed"]
    if order != [s.key for s in local.slots] or not order:
        raise ValueError("Unproven insertion boundaries")
    if item.family is not ADV:
        if len({s.metadata for s in jp.slots}) != len(jp.slots):
            raise ValueError("Non-unique row metadata")
        return
    # Removing only the new voiced PRINTs and their optional TOUCH must reproduce
    # the complete installed command stream, including branches and arguments.
    extra = [s for s in jp.slots if s.key in added]
    if any(s.role not in {"label", "dialogue"} or len(s.cues) != 1
           or s.cues[0] in local.voices or not s.box for s in extra):
        raise ValueError("Unanchored PRINT / scene change")
    if not any(s.cues for s in local.slots):
        raise ValueError("No voiced anchors")
    with opened(item.path, item.family, item.sid) as loaded:
        before = _adv(loaded.doc)[0]
    with opened(item.source.path, item.family, item.sid) as loaded:
        after = _adv(loaded.doc)[0]
    existing = {s.box for s in jp.slots if s.key not in added}
    deleted = set()
    for s in extra:
        if s.role != "dialogue":
            continue
        i = s.index
        if i < 1 or after[i-1][0] != 12 or after[i][0] != 6:
            raise ValueError(f"{s.key} missing adjacent VO")
        deleted.update((i-1, i))
        if s.box not in existing and i+1 < len(after) and after[i+1][0] == 10:
            deleted.add(i+1)
    if len(after) - len(deleted) != len(before):
        raise ValueError("Extra or missing commands outside approved insertions")
    if [cmd for i, cmd in enumerate(after) if i not in deleted] != before:
        raise ValueError("Unexplained command, TOUCH, branch or scene differences")


def _select_parts(d, eligible=None):
    for s in d.jp.slots:
        if eligible is not None and s.key not in eligible:
            continue
        value = d.expected[s.key]
        if not japanese(value) or s.placeholder is not None:
            continue
        if s.role not in ROLES:
            d.outside.append(s.key)
            continue
        source = story_packet.BREAK.split(s.text)
        parts = story_packet.BREAK.split(value)
        if len(parts) != len(source) or s.continuation:
            raise ValueError(f"{s.key} ambiguous line breaks")
        for offset in range(0, len(parts), 2):
            text = parts[offset]
            if not japanese(text):
                continue
            # Accept exact untouched CDN JP copies even when they contain ASCII loanwords (OK, HP, MP, VS).
            exact_source = text == source[offset]
            if not exact_source or language(text) not in ("JP", "mixed"):
                raise ValueError(f"{s.key} edited or inseparable mixed text")
            address = f"{s.key}@{offset}"
            if s.role == "dialogue" and not s.box:
                raise ValueError(f"{s.key} missing logical box")
            d.parts[address] = dict(key=s.key, record=s.index, arg=s.arg, offset=offset,
                                    box=s.box, segment=s.segment, text=text,
                                    sha=worker.digest(text.encode()))


def _is_lipsync_slot_aligned(item, local, jp) -> bool:
    """True when LipSync local and JP share exact slot keys, count, and placeholder flags."""
    if item.family is not LIPSYNC or local is None or jp is None:
        return False
    if len(local.slots) != len(jp.slots):
        return False
    jp_by_key = {s.key: s for s in jp.slots}
    if len(jp_by_key) != len(local.slots):
        return False
    for s in local.slots:
        ref = jp_by_key.get(s.key)
        if ref is None or s.placeholder != ref.placeholder:
            return False
    return True


def _is_safe_lipsync_inplace(item, local, jp) -> bool:
    """True when LipSync local and JP share exact slot keys/count and all JP rows match CDN verbatim."""
    if not _is_lipsync_slot_aligned(item, local, jp):
        return False
    jp_by_key = {s.key: s for s in jp.slots}
    has_jp = False
    for s in local.slots:
        ref = jp_by_key[s.key]
        if s.placeholder is None and japanese(s.text):
            if s.text != ref.text:
                return False
            has_jp = True
    return has_jp


def _try_base_l_translate(d, audit, row, item) -> bool:
    """Extract untouched JP segments in-place on Base L without modifying existing EN translations."""
    if (
        d.jp is None
        or not row.cdn_sha
        or d.jp.sha != row.cdn_sha
        or audit.read_only
        or not item.source
        or not item.source.md5
        or not item.source.version
        or any(s.continuation for s in d.local.slots)
    ):
        return False
    layout_ok = d.local.layout == d.jp.layout or _is_safe_lipsync_inplace(item, d.local, d.jp)
    if not layout_ok:
        return False
    d.base = "L"
    d.review = b""
    d.expected = {s.key: merge._value(s) for s in d.local.slots}
    d.provenance = {s.key: ["Installed", [("Installed", s.key)]] for s in d.local.slots}
    _select_parts(d)
    if not d.parts:
        return False
    d.action = "Translate"
    d.reason = f"Base L · {len(d.parts)} untranslated JP segment(s)"
    return True
def _has_resolvable_review(preview) -> bool:
    if not preview.review:
        return False
    if preview.remaining:
        return True
    return any(any(hint in issue for hint in _RESOLVABLE_BLOCKER_HINTS) for issue in preview.blocked)


def assess_from_views(audit, row, *, view=None, jp=None, base=None, review=None):
    """Single-pass assessment reusing pre-parsed views whenever available."""
    d = Decision(row)
    item = row.item
    try:
        if not row.sha or item.catalog_error:
            raise ValueError(item.catalog_error or row.reason)
        from .translation_inspector import _content_signature
        d.registry = _content_signature(audit.registry)
        d.local = view if view is not None else inspect_file(item, item.path, audit.registry, expected=row.sha)
        d.evidence["L"] = stats(d.local)
        if jp is not None:
            d.jp = jp
            d.evidence["J"] = stats(d.jp)
        elif row.cdn_sha:
            d.jp = audit.pristine(item)
            d.evidence["J"] = stats(d.jp)

        provenance = global_reference.classify_provenance(item, d.local, d.jp)
        d.provenance_kind = provenance

        # JP-origin files (UNCATALOGUED or unlocked Auto/Misora JP_TRANSLATION overlaps):
        # never require global_reference.baseline() or MISORA_GLOBAL_*.
        if provenance in (global_reference.PROVENANCE_UNCATALOGUED, global_reference.PROVENANCE_JP_TRANSLATION):
            if row.can_repair:
                d.action = "Container"
                d.reason = row.reason or "Container rebuild vs CDN"
                return d
            if item.duplicate or item.misnamed:
                d.action = "Review"
                d.reason = row.reason or ("Duplicate ID" if item.duplicate else "Misnamed file")
                return d
            if d.local.hazards or structural_warnings(d.local, d.jp):
                raise ValueError(str(d.local.hazards or structural_warnings(d.local, d.jp)))
            has_untranslated_jp = any(
                s.role in ROLES and s.placeholder is None and japanese(s.text)
                for s in d.local.slots
            )
            if (
                has_untranslated_jp
                and d.jp is not None
                and row.cdn_sha
                and d.jp.sha == row.cdn_sha
                and not audit.read_only
                and item.source
                and item.source.md5
                and item.source.version
                and d.local.layout == d.jp.layout
                and not any(s.continuation for s in d.local.slots)
            ):
                d.base = "L"
                d.expected = {s.key: merge._value(s) for s in d.local.slots}
                d.provenance = {s.key: ["Installed", [("Installed", s.key)]] for s in d.local.slots}
                _select_parts(d)
                if d.parts:
                    d.action = "Translate"
                    d.reason = f"Base L · {len(d.parts)} untranslated JP segment(s)"
                    return d
            if row.status in ("OK", "GLOBAL_OK", "HEALTH_ISSUE"):
                d.action = "Healthy"
                d.reason = row.reason or "Verified JP-layout translation"
            else:
                d.action = "Review"
                d.reason = row.reason or "Manual review required"
            return d

        # Global-origin paths (OFFICIAL_GLOBAL or GLOBAL_DERIVATIVE):
        g = base
        if g is None:
            try:
                g = global_reference.baseline(item, d.local, (), audit)
            except Exception:
                # If MISORA_GLOBAL_* is not configured for a GLOBAL_DERIVATIVE (e.g. Legacy_Global/lipsync_love_Partial),
                # still allow safe Base L in-place JP translation whenever layout matches JP CDN or LipSync slots align.
                if (
                    provenance == global_reference.PROVENANCE_GLOBAL_DERIVATIVE
                    and not item.duplicate
                    and not item.misnamed
                    and not d.local.hazards
                    and not structural_warnings(d.local, d.jp)
                ):
                    if _try_base_l_translate(d, audit, row, item):
                        return d
                    has_untranslated_jp = any(
                        s.role in ROLES and s.placeholder is None and japanese(s.text)
                        for s in d.local.slots
                    )
                    has_missing_content = row.status == "MISSING_CONTENT" or any(
                        getattr(f, "status", "") == "MISSING_EMPTY" for f in getattr(row, "findings", ())
                    )
                    if (
                        d.jp is not None
                        and (d.local.layout == d.jp.layout or _is_lipsync_slot_aligned(item, d.local, d.jp))
                        and not has_untranslated_jp
                        and not has_missing_content
                        and "EN" in d.evidence["L"]["languages"]
                    ):
                        d.action = "Healthy"
                        d.review = b""
                        d.reason = "Verified JP-layout translation (Global-derived)"
                        return d
                raise
        d.evidence["G"] = stats(g)
        if not row.cdn_sha or d.jp is None:
            if (
                provenance == global_reference.PROVENANCE_OFFICIAL_GLOBAL
                and not item.duplicate
                and not item.misnamed
                and not d.local.hazards
                and not structural_warnings(d.local)
                and not any(s.role in ROLES and s.placeholder is None and japanese(s.text) for s in d.local.slots)
                and "EN" in d.evidence["L"]["languages"]
            ):
                d.action = "Healthy"
                d.reason = "Verified official Global (no repair needed)"
                return d
            raise ValueError(row.cdn_warning or "CDN unavailable")
        if (d.jp.sha != row.cdn_sha or item.misnamed or item.duplicate or item.siblings
                or audit.read_only or not item.source or not item.source.md5 or not item.source.version):
            raise ValueError("Unverified source, path, variant or manifest")
        for v in (g, d.local, d.jp):
            bad_warnings = structural_warnings(v, d.jp)
            if v.hazards or bad_warnings or any(s.continuation for s in v.slots):
                raise ValueError(str(v.hazards or bad_warnings or "PA-04 continuation requires review"))
        kinds = {k: set(v["languages"]) - {"empty", "format"} for k, v in d.evidence.items()}
        has_any_english = "EN" in (kinds["G"] | kinds["L"])
        if not has_any_english and not (kinds["G"] | kinds["L"]) - {"JP", "mixed"}:
            if d.local.sha != g.sha:
                raise ValueError("Review local edits before removing Global")
            if not any(kinds.values()):
                d.action = "Empty"
                d.reason = ("No displayable text found on Global, Installed, or JP CDN. "
                            "Verified empty.")
                return d
            if not (kinds["J"] & {"JP", "mixed"}):
                raise ValueError("CDN text cannot be classified")
            added = tuple(v for v in d.jp.voices if v not in d.local.voices)
            if added and item.family is ADV:
                warnings = voice_evidence.check(audit, item, added, full=True)
                if warnings:
                    raise ValueError(" · ".join(warnings))
            d.expected = {s.key: merge._value(s) for s in d.jp.slots}
            _select_parts(d)
            if not d.parts:
                raise ValueError("No supported JP dialogue or active subtitle")
            d.action = "Replace"
            d.reason = "No English text displayable in game was found. Use full JP CDN."
            return d
        if not kinds["L"] and kinds["G"]:
            raise ValueError("Installed file empty. Compare with Global.")

        # Short-circuit healthy untouched OFFICIAL_GLOBAL without running regional_merge.preview_merge().
        has_untranslated_jp = any(
            s.role in ROLES and s.placeholder is None and japanese(s.text)
            for s in d.local.slots
        )
        has_missing_content = row.status == "MISSING_CONTENT" or any(
            getattr(f, "status", "") == "MISSING_EMPTY" for f in getattr(row, "findings", ())
        )
        if (
            review is None
            and provenance == global_reference.PROVENANCE_OFFICIAL_GLOBAL
            and not has_untranslated_jp
            and not has_missing_content
        ):
            d.action = "Healthy"
            d.reason = "Verified official Global (no repair needed)"
            return d

        preview = merge.preview_merge(audit, row, review, verified=(d.local, d.jp, g))
        d.review = preview.review if _has_resolvable_review(preview) else b""
        ledger = worker.decode(preview.ledger)
        d.provenance = {r["key"]: [r["chosen"], [(s["from"], s["key"]) for s in r["sources"]]]
                        for r in ledger["rows"]}
        if preview.blocked or preview.audio:
            # For LipSync files where only timing/typed metadata differs on a row (e.g. love_1033),
            # safe Base L in-place JP-row translation preserves 100% of installed timings and EN text;
            # once all JP rows are translated, recognize the aligned file as Healthy.
            if review is None and not preview.audio and not d.local.hazards:
                if _try_base_l_translate(d, audit, row, item):
                    return d
                if (
                    not structural_warnings(d.local, d.jp)
                    and _is_lipsync_slot_aligned(item, d.local, d.jp)
                    and not has_untranslated_jp
                    and not has_missing_content
                    and "EN" in d.evidence["L"]["languages"]
                ):
                    d.action = "Healthy"
                    d.review = b""
                    d.reason = "Verified LipSync translation (timing metadata preserved)"
                    return d
            d.evidence["comparison"] = dict(ledger["sequences"], JP=ledger["rows"])
            reason = " · ".join((*preview.blocked, *preview.audio))
            # A text conflict elsewhere cannot move an address in identical ADV layouts.
            # Only translate exact, uniquely voiced JP copies shared by all three views.
            if (review is None and not preview.audio and item.family is ADV
                    and d.local.asset == g.asset == d.jp.asset
                    and d.local.layout == g.layout == d.jp.layout
                    and d.local.voices == g.voices == d.jp.voices):
                counts = Counter(d.jp.voices)
                original = {s.key: s for s in g.slots}
                local = {s.key: s for s in d.local.slots}
                eligible = {s.key for s in d.jp.slots if s.role == "dialogue"
                            and len(s.cues) == 1 and counts[s.cues[0]] == 1
                            and original.get(s.key) == s == local.get(s.key)}
                d.expected = {k: merge._value(s) for k, s in local.items()}
                _select_parts(d, eligible)
                if d.parts:
                    d.action, d.base = "Independent", "L"
                    d.reason = f"Independent JP only. Other conflicts remain for review. {reason}"
                    d.provenance = {k: ["Installed", [("Installed", k)]] for k in local}
                    return d
            raise ValueError(reason)
        _prove_additions(item, d.local, d.jp, ledger["rows"])
        d.expected = {r["key"]: r["output"] for r in ledger["rows"]}
        original = {s.key: merge._value(s) for s in d.local.slots}
        if d.local.layout == d.jp.layout and original == d.expected:
            d.base = "L"
        elif d.local.layout != d.jp.layout and set(original) == set(d.expected):
            raise ValueError("No proven insertion to explain changed structure")
        _select_parts(d)
        if d.base == "J" and not d.parts and d.outside and any(
                d.provenance[k][0] == "JP" for k in d.outside):
            raise ValueError("New Japanese text outside Auto Story needs manual review")
        d.action = "Repair" if d.base == "J" else ("Translate" if d.parts else "Healthy")
        d.reason = f"Base {d.base} · {len(d.parts)} JP · {len(d.outside)} outside Auto Story"
    except Exception as exc:
        d.action, d.reason = "Review", str(exc)
        d.parts.clear()
    return d


def assess(audit, row, review=None):
    return assess_from_views(audit, row, review=review)
