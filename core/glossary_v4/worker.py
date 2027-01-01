"""Host-owned assignment. Only payload() crosses the worker boundary."""
from collections import Counter, OrderedDict
from collections.abc import Iterable
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
import re
import threading

from .catalog import Snapshot, decode
from .masking import (
    GlossaryPlaceholderEngine,
    MAX_TRANSLATION,
    PROTECTED_SPAN_RE,
    STRUCTURAL_PROTECTED_RE,
    _PROTECTED_SPAN_RE_V1,
    _PROTECTED_SPAN_RE_V2,
    _STRUCTURAL_PROTECTED_RE_V2,
    _STRUCTURAL_PROTECTED_RE_V1,
)

# Bump on changes to resolution, selection, masking or restoration semantics.
ADAPTER_V1 = "misora-v4-01/b3b12ded/1"
ADAPTER_V2 = "misora-v4-01/b3b12ded/2"
ADAPTER = "misora-v4-01/b3b12ded/3"
_ADAPTER_SPAN_RE = {
    ADAPTER_V1: _PROTECTED_SPAN_RE_V1, ADAPTER_V2: _PROTECTED_SPAN_RE_V2, ADAPTER: PROTECTED_SPAN_RE,
}
_ADAPTER_STRUCTURAL_RE = {
    ADAPTER_V1: _STRUCTURAL_PROTECTED_RE_V1, ADAPTER_V2: _STRUCTURAL_PROTECTED_RE_V2,
    ADAPTER: STRUCTURAL_PROTECTED_RE,
}
MAX_STATE = 32 * 1024 * 1024
_RUBY_SPAN_RE = re.compile(r"\[rub:[^\]]*\]|\[/rub\]|</?rub(?:\s[^>]*)?>", re.IGNORECASE)
_RUBY_EMPTY_BODY_RE = re.compile(r"\[rub:[^\]]*\]\s*\[/rub\]", re.IGNORECASE)
_RUBY_OPEN_READING_RE = re.compile(r"\[rub:([^\]]*)\]", re.IGNORECASE)


def _protected_spans_match(spans_re, source: str, restored: str) -> bool:
    src_all = spans_re.findall(source)
    dst_all = spans_re.findall(restored)
    src_ruby = [s for s in src_all if _RUBY_SPAN_RE.fullmatch(s)]
    dst_ruby = [s for s in dst_all if _RUBY_SPAN_RE.fullmatch(s)]
    src_hard = [s for s in src_all if not _RUBY_SPAN_RE.fullmatch(s)]
    dst_hard = [s for s in dst_all if not _RUBY_SPAN_RE.fullmatch(s)]
    if src_hard != dst_hard:
        return False
    if _RUBY_EMPTY_BODY_RE.search(restored):
        return False
    if not src_ruby:
        return not dst_ruby
    if not dst_ruby:
        return False
    stack = []
    for m in _RUBY_SPAN_RE.finditer(restored):
        tag = m[0]
        if tag[1] == "/":
            if not stack or stack[-1][0] != tag[0] or not restored[stack.pop()[1]:m.start()].strip():
                return False
        else:
            stack.append((tag[0], m.end()))
    if stack:
        return False
    if dst_ruby.count("[rub:]") > src_ruby.count("[rub:]"):
        return False
    for m in _RUBY_OPEN_READING_RE.finditer(restored):
        if not m.group(1).strip() and m[0] != "[rub:]":
            return False
    return True
_ENGINE_CACHE: "OrderedDict[tuple[str, str], tuple[GlossaryPlaceholderEngine, dict, dict, dict]]" = OrderedDict()
_ENGINE_CACHE_LOCK = threading.Lock()
_ENGINE_CACHE_MAX = 4


def _cached_engine_bundle(root: Snapshot, adapter: str):
    key = (root.digest, adapter)
    with _ENGINE_CACHE_LOCK:
        bundle = _ENGINE_CACHE.get(key)
        if bundle is not None:
            _ENGINE_CACHE.move_to_end(key)
            return bundle
    engine = GlossaryPlaceholderEngine(
        root, protected_span_re=_ADAPTER_SPAN_RE[adapter], structural_re=_ADAPTER_STRUCTURAL_RE[adapter],
    )
    people = {r["id"]: r for r in engine.active_entries
              if r["category"] == "character" and "entity_id" not in r}
    voices = {eid: r["voice"] for eid, r in people.items() if "voice" in r}
    # Confirm only a documented address, never all aliases of Yuuki.
    gated = [r for r in engine.active_entries
             if r.get("subtype") == "protagonist_nickname" and r.get("mode") == "context_gated"]
    addresses = {
        eid: {r["id"] for r in gated if r.get("speaker_hint") == person["en"]
              and f"({r['jp']})" in (voices.get(eid, {}).get("calls_yuuki") or "")}
        for eid, person in people.items()
    }
    bundle = (engine, people, voices, addresses)
    with _ENGINE_CACHE_LOCK:
        _ENGINE_CACHE[key] = bundle
        _ENGINE_CACHE.move_to_end(key)
        while len(_ENGINE_CACHE) > _ENGINE_CACHE_MAX:
            _ENGINE_CACHE.popitem(last=False)
    return bundle


def _cached_engine(root: Snapshot, adapter: str) -> GlossaryPlaceholderEngine:
    return _cached_engine_bundle(root, adapter)[0]


def state_digest(text: str) -> str:
    """Store separately in the host job alongside source and packet bindings."""
    return sha256(text.encode("utf-8")).hexdigest()


class Assignment:
    def __init__(self, root: Snapshot, snapshot: dict | None = None, *, adapter: str = ADAPTER,
                 copy_snapshot: bool = True):
        """Pass a loaded glossary and, optionally, the result of units.resolve."""
        self._root = root
        if snapshot is not None and snapshot.get("glossary") != root.digest:
            raise ValueError("Unit resolution is for another glossary")
        self._requests = []
        self._sealed = False
        if not isinstance(adapter, str) or adapter not in _ADAPTER_SPAN_RE:
            raise ValueError("Unknown assignment adapter")
        self._adapter = adapter
        self.engine, self._people, self._voices, self._addresses = _cached_engine_bundle(root, adapter)
        self._snapshot = deepcopy(snapshot) if copy_snapshot else snapshot
        self.gaps = {}
        self._original = {}
        self._line_keys = set()
        self._prompt = {"lines": {}, "speakers": {}, "terms": {}, "tokens": {}}

    def _evidence(self):
        if self._snapshot is None:
            return None
        selected = {"glossary": self._root.digest}
        used = {str(req["unit"]) for req in self._requests if req["unit"] is not None}
        for name in ("units", "comment_sources", "comment_members"):
            table = self._snapshot[name]
            selected[name] = {uid: table[uid] for uid in used if uid in table}
        return selected

    def dump_state(self) -> str:
        """Private replay data. Persist atomically before dispatch, separate from payload()."""
        lines = []
        for request in self._requests:
            _, speaker, _, sub, _ = self._original[request["line_id"]]
            lines.append({"request": request, "speaker": speaker, "substitution": asdict(sub)})
        state = {"adapter": self._adapter, "glossary": self._root.digest,
                 "resolution": self._evidence(), "lines": lines,
                 "gaps": list(self.gaps.items())}
        text = json.dumps(state, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        if len(text.encode("utf-8")) > MAX_STATE:
            raise ValueError("Assignment too large to persist")
        return text

    @classmethod
    def from_state(cls, root: Snapshot, text: str, *, expected_digest: str) -> "Assignment":
        """Replay against the same glossary, never against a live game database."""
        if len(text.encode("utf-8")) > MAX_STATE or state_digest(text) != expected_digest:
            raise ValueError("Invalid assignment digest or size")
        state = decode(text)
        if (not isinstance(state, dict) or not isinstance(state.get("adapter"), str)
                or state["adapter"] not in _ADAPTER_SPAN_RE or state.get("glossary") != root.digest):
            raise ValueError("Assignment adapter or glossary changed")
        try:
            job = cls(root, state["resolution"], adapter=state["adapter"])
            for line in state["lines"]:
                job.add(**line["request"])
            if job.dump_state() != text:
                raise ValueError("Assignment does not replay exactly")
        except (KeyError, TypeError, AttributeError, RecursionError) as exc:
            raise ValueError("Malformed assignment state") from exc
        job._sealed = True
        return job

    def payload(self) -> str:
        """Compact JSON for the worker, excluding private audit data and unused sections."""
        return json.dumps({k: v for k, v in self._prompt.items() if v},
                          ensure_ascii=False, separators=(",", ":"))

    def add(self, line_id: str | int, source: str, *, speaker: int | None = None,
            unit: int | None = None, comment_target: int | None = None,
            confirmed_mentions: Iterable[int] = (), context: str = "dialogue",
            review_reason: str | None = None) -> None:
        """Supply only independently confirmed attribution. Regex keys stay outside translation."""
        if self._sealed:
            raise ValueError("Cannot extend a replayed assignment")
        if type(line_id) not in (str, int) or not str(line_id).strip():
            raise ValueError("Expected a string or integer line ID")
        if line_id in self._original or str(line_id) in self._line_keys:
            raise ValueError("Duplicate line ID")
        if not isinstance(source, str):
            raise ValueError("Expected literal source text")
        if source.startswith(("r:", "sr:")):
            return
        mentions = tuple(confirmed_mentions)
        for eid in (speaker, unit, comment_target):
            if eid is not None and (type(eid) is not int or eid <= 0):
                raise ValueError("Expected a positive integer identity")
        if any(type(eid) is not int or eid not in self._people for eid in mentions):
            raise ValueError("Expected confirmed character IDs")
        if review_reason is not None and (speaker is not None or unit is not None
                                          or not isinstance(review_reason, str) or not review_reason.strip()):
            raise ValueError("An ambiguous line needs a reason and no attribution")
        request = dict(line_id=line_id, source=source, speaker=speaker, unit=unit,
                       comment_target=comment_target, confirmed_mentions=sorted(set(mentions)),
                       context=context, review_reason=review_reason)
        gaps = {}
        profile = None
        if comment_target and unit is None:
            raise ValueError("A comment target needs a source unit")
        if unit is not None:
            if self._snapshot is None:
                raise ValueError("Unit attribution requires a DB snapshot")
            info = self._snapshot["units"].get(str(unit), {})
            owner = info.get("owner")
            if not info and not comment_target and context == "dialogue":
                owner = self._snapshot.get("comment_sources", {}).get(str(unit))
            if comment_target:
                member = self._snapshot["comment_members"].get(str(unit), {}).get(str(comment_target))
                if member is None:
                    if not self._people.get(owner, {}).get("members"):
                        owner = None
                    gaps[("target", unit, comment_target)] = "unconfirmed member"
                else:
                    owner = member
            if owner is None or (speaker is not None and speaker != owner):
                gaps[("unit", unit)] = info.get("reason", "missing unit") if owner is None else "conflicting attribution"
                speaker = None
            else:
                speaker = owner
        if speaker is not None:
            person = self._people.get(speaker)
            if not person:
                gaps[("character", speaker)] = "unknown identity"
                speaker = None
            elif context == "dialogue":
                profile = {"en": person["en"]}
                if not person.get("members"):
                    if speaker not in self._voices and person.get("subtype") != "npc_name":
                        gaps[("character", speaker)] = "missing guidance"
                    for key in ("pronoun", "self_ref_style"):
                        if person.get(key):
                            profile[key] = person[key]
                    voice = self._voices.get(speaker, {})
                    for key in ("tone", "calls_yuuki", "first_person_jp", "speech_markers_jp", "tl_guidance"):
                        if voice.get(key):
                            profile[key] = voice[key]
                # Avoid emitting hollow speaker entries for minor NPCs with no voice/pronoun guidance.
                if person.get("subtype") == "npc_name" and len(profile) <= 1:
                    profile = None
        addresses = self._addresses.get(speaker) if context == "dialogue" else None
        mentions = set(mentions)
        # BondStory_1124 links Uzuki's comparison and the Mio pairing to Rin Shibuya.
        # Do not activate the same spelling elsewhere in a mixed line.
        if (context == "dialogue" and speaker == 1060 and 1130 not in mentions
                and source.count("リン") == 1
                and any(cue in source.replace("\\n", "") for cue in (
                    "私もリンちゃんみたいな必殺技", "リンちゃんミオちゃん二人に負けない"))):
            addresses = addresses | {2100}
        sub = self.engine.substitute(source, context=context, active_entry_ids=addresses,
                                     active_entity_ids=mentions)
        if profile is not None:
            self._prompt["speakers"][speaker] = profile
        if review_reason:
            gaps[("line", line_id)] = review_reason
        self.gaps.update(gaps)
        self._requests.append(request)
        cautions = sub.unconfirmed
        self._line_keys.add(str(line_id))
        self._original[line_id] = source, speaker, context, sub, cautions
        line = {"text": sub.masked_jp}
        if speaker and context == "dialogue":
            line["speaker"] = speaker
        if cautions:
            line["unconfirmed"] = cautions
        self._prompt["lines"][line_id] = line
        for item in sub.ledger:
            self._prompt["tokens"][item.token] = item.en + (item.slot_en or "")
        for term in sub.active_unmasked_terms:
            self._prompt["terms"][term["id"]] = [term["jp"], term["en"]]

    def finish(self, line_id: str | int, key: str, value: str) -> dict:
        """Check a translated XUnity value. Never emit an edited key."""
        if (type(line_id) not in (str, int) or line_id not in self._original
                or self._original[line_id][0] != key):
            return {"line": line_id, "hold": "unknown line or changed key"}
        source, speaker, context, sub, cautions = self._original[line_id]
        if not isinstance(value, str) or len(value) > MAX_TRANSLATION or not value.strip() or any(c in value for c in "=\r\n"):
            return {"line": line_id, "hold": "invalid XUnity value"}
        report = self.engine.verify_and_restore(
            value, sub.ledger, context=context, speaker_id=speaker,
            active_unmasked_terms=sub.active_unmasked_terms, stutter_skips=sub.stutter_skips)
        if context in ("ui", "profile", "unit_name"):
            expected = Counter(item.token for item in sub.ledger)
            if any(value.count(token) != count for token, count in expected.items()):
                return {"line": line_id, "hold": "structured token count changed"}
        if report.hard_errors:
            return {"line": line_id, "hold": report.hard_errors}
        if any(c in report.restored_en for c in "=\r\n") or len(report.restored_en) > MAX_TRANSLATION:
            return {"line": line_id, "hold": "invalid restored value"}
        spans = _ADAPTER_STRUCTURAL_RE[self._adapter]
        if not _protected_spans_match(spans, source, report.restored_en):
            return {"line": line_id, "hold": "protected spans changed"}
        flags = list(dict.fromkeys(report.soft_flags + report.avoid_warnings))
        advisories = list(dict.fromkeys(report.advisories))
        if ("line", line_id) in self.gaps:
            flags.append(self.gaps[("line", line_id)])
        if cautions:
            msg = "Review ambiguous reference: " + ", ".join(cautions)
            flags.append(msg)
            advisories.append(msg)
        out = {"line": line_id, "value": report.restored_en, "flags": flags}
        if advisories:
            out["advisories"] = advisories
        if report.auto_fixes:
            out["auto_fixes"] = report.auto_fixes
        return out

    def fix_name(self, line_id: str | int, source: str, value: str) -> dict:
        """Only for an entire literal name field. An avoid list alone is not approval."""
        result = {"line": line_id, "value": value}
        if source.startswith(("r:", "sr:")):
            return result
        if not isinstance(value, str):
            return dict(result, flag="invalid name field")
        rows = self.engine.active_entries
        matches = [r for r in rows if source in (r["jp"], *r.get("aliases_jp", []))]
        if len(matches) != 1:
            return dict(result, flag="ambiguous or unknown name")
        row = matches[0]
        if row.get("enforce") == "advisory":
            return result
        spelling = row.get("en")
        if not isinstance(spelling, str) or not spelling.strip() or " / " in spelling:
            return dict(result, flag="review name in context")
        if value == spelling:
            return result
        # Only literal avatar fields with a mandatory, unambiguous spelling.
        competing = any(other["en"].casefold() == value.casefold() or
                        (other["id"] != row["id"] and any(
                            bad.casefold() == value.casefold() for bad in other.get("avoid", [])))
                        for other in rows)
        if (row["category"] == "character" and row.get("subtype") == "avatar_name"
                and row.get("mode") == "auto" and row.get("enforce") == "error"
                and "entity_id" not in row
                and not competing):
            return dict(result, value=spelling, before=value)
        return dict(result, flag="review name in context")
