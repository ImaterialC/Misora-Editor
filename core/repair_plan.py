"""Read-only, occurrence-addressed Global / installed / JP comparison."""
from collections import Counter
from dataclasses import dataclass, field
import re

from . import global_reference, regional_merge as merge, story_packet, story_worker as worker, voice_evidence
from .installed_bundles import _adv, _MARKUP, inspect_file, opened
from .regional_integrity import units
from .story_family import ADV
from .translation_inspector import japanese

RULES = "global-repair-3.1"
ROLES = {"dialogue", "narration", "lipsync", "movie"}
_FORMAT = re.compile(r"</?(?:size|color|b|i|rub)(?:=[^<>]*)?>|\{(?:\d+|[A-Za-z_]\w*)\}|%[sd]", re.I)
_WORD = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")


def language(value):
    plain = _FORMAT.sub("", "".join(story_packet.BREAK.split(value)[::2])).strip()
    if not plain:
        return "format" if value else "empty"
    plain = _MARKUP.sub("", plain).strip()
    if not plain:
        return "format"
    words = _WORD.findall(worker.TOKEN.sub("", plain))
    if japanese(plain):
        return "mixed" if words else "JP"
    if re.search(r"[_/\\<>{}\[\]]|[^\x00-\x7f…’“”–—♪♡]", plain):
        return "uncertain"
    if len(words) >= 2 or (words and words[0].lower() in {
            "hello", "welcome", "thanks", "yes", "no", "okay", "wait", "hey", "sorry",
            "what", "help", "goodbye", "please", "look", "why", "stop", "hi", "go"}):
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

    @property
    def key(self):
        item = self.row.item
        return f"{item.family.name}/{item.sid}"

    @property
    def binding(self):
        item = self.row.item
        return worker.digest(worker.encode([RULES, self.key, str(item.path), item.global_sha,
                                            self.row.sha, self.row.cdn_sha, item.source.signature,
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
            if text != source[offset] or language(text) != "JP":
                raise ValueError(f"{s.key} edited or inseparable mixed text")
            address = f"{s.key}@{offset}"
            if s.role == "dialogue" and not s.box:
                raise ValueError(f"{s.key} missing logical box")
            d.parts[address] = dict(key=s.key, record=s.index, arg=s.arg, offset=offset,
                                    box=s.box, segment=s.segment, text=text,
                                    sha=worker.digest(text.encode()))


def assess(audit, row, review=None):
    d = Decision(row)
    item = row.item
    try:
        if not row.sha or item.catalog_error:
            raise ValueError(item.catalog_error or row.reason)
        from .translation_inspector import _content_signature
        d.registry = _content_signature(audit.registry)
        d.local = inspect_file(item, item.path, audit.registry, expected=row.sha)
        d.evidence["L"] = stats(d.local)
        if not item.global_sha:
            d.action = "Container" if row.can_repair else ("Healthy" if row.status in ("OK", "GLOBAL_OK") else "Review")
            d.reason = row.reason or "Outside Global catalog"
            return d
        g = global_reference.baseline(item, d.local, (), audit)
        d.evidence["G"] = stats(g)
        if not row.cdn_sha:
            raise ValueError(row.cdn_warning or "CDN unavailable")
        d.jp = audit.pristine(item)
        d.evidence["J"] = stats(d.jp)
        if (d.jp.sha != row.cdn_sha or item.misnamed or item.duplicate or item.siblings
                or audit.read_only or not item.source.md5 or not item.source.version):
            raise ValueError("Unverified source, path, variant or manifest")
        for v in (g, d.local, d.jp):
            if v.warnings or v.hazards or any(s.continuation for s in v.slots):
                raise ValueError(str(v.warnings or v.hazards or "PA-04 continuation requires review"))
        kinds = {k: set(v["languages"]) - {"empty", "format"} for k, v in d.evidence.items()}
        if not (kinds["G"] | kinds["L"]) - {"JP"}:
            if d.local.sha != g.sha:
                raise ValueError("Review local edits before removing Global")
            if not any(kinds.values()):
                d.action = "Empty"
                d.reason = ("Tidak ditemukan teks Inggris yang bermanfaat untuk ditampilkan dalam game. "
                            "G, L dan CDN JP terbukti tanpa teks.")
                return d
            if "JP" not in kinds["J"]:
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
            d.reason = "Tidak ditemukan teks Inggris yang dapat ditampilkan dalam game. Gunakan seluruh CDN JP."
            return d
        if not kinds["L"] and kinds["G"]:
            raise ValueError("Installed file empty. Compare with Global.")
        preview = merge.preview_merge(audit, row, review, verified=(d.local, d.jp, g))
        d.review = preview.review
        ledger = worker.decode(preview.ledger)
        d.provenance = {r["key"]: [r["chosen"], [(s["from"], s["key"]) for s in r["sources"]]]
                        for r in ledger["rows"]}
        if preview.blocked or preview.audio:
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
                    d.reason = f"Hanya JP independen. Konflik lain tetap untuk ditinjau. {reason}"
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
