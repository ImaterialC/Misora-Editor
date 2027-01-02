"""Private narrative addresses and the native v4 worker boundary."""
import json
import re
import threading
import unicodedata
from collections import OrderedDict, defaultdict
from contextlib import contextmanager
from types import SimpleNamespace

from .bundle_io import dispose_unity_env
from .glossary_v4 import Assignment, state_digest
from .glossary_v4.masking import PROTECTED_SPAN_RE
from .glossary_v4.unit_name_composer import normalize_jp_key
from .lipsync_others import LipSyncOthersDocument, load_bundle_lipsync_with_fingerprint
from .story_ast import BREAK_RE
from .story_bundle import open_bundle_story
from .story_family import ADV, LIPSYNC, MOVIE
from .story_worker import (
    JP,
    MASK,
    check_ruby,
    decode,
    digest,
    encode,
    expose_equals,
    protect_equals,
)
from .subtitle_doc import SubtitleDocument
from .subtitle_io import open_bundle_subtitle

BREAK = re.compile(r"(\\n|" + BREAK_RE.pattern + ")")
META = {0: "title", 32: "subtitle", 1: "summary"}
_NUMERIC_RE = re.compile(r"[+-]?\d+")


def _is_numeric(value: str) -> bool:
    return bool(_NUMERIC_RE.fullmatch(unicodedata.normalize("NFKC", value.strip())))
_PURE_PUNCT_RE = re.compile(r"^[…・―─\-!?！？。、♪☆♡★～〜\s()（）「」『』.,:;]+$")
_PUNCT_MAP = str.maketrans({
    "！": "!",
    "？": "?",
    "（": "(",
    "）": ")",
    "「": '"',
    "」": '"',
    "『": '"',
    "』": '"',
    "、": ",",
    "。": ".",
    "～": "~",
    "〜": "~",
})


def _auto_resolve_punctuation(text: str) -> str | None:
    """Deterministically translate pure punctuation/symbol lines containing zero kana/kanji/alnum."""
    stripped = text.strip()
    if not stripped or JP.search(stripped) or re.search(r"[A-Za-z0-9\[\]{}<>%=]", stripped):
        return None
    if not _PURE_PUNCT_RE.fullmatch(stripped):
        return None
    out = stripped.translate(_PUNCT_MAP)
    out = re.sub(r"…+", "...", out)
    out = re.sub(r"[―─]{2,}", "—", out)
    out = re.sub(r"[―─]", "-", out)
    out = re.sub(r"・+", "...", out)
    out = re.sub(r" {2,}", " ", out).strip()
    if not out or "=" in out or "\n" in out or "\r" in out or JP.search(out):
        return None
    return out


def _auto_resolve_masked_label(engine, text: str) -> str | None:
    """Resolve 100%-masked canonical speaker nameplates host-side without spending worker tokens."""
    protected = protect_equals(text)
    sub = engine.substitute(protected, context="ui")
    if not sub.ledger:
        return None
    remainder = MASK.sub("", sub.masked_jp).strip()
    if remainder and (JP.search(remainder) or re.search(r"[A-Za-z0-9]", remainder)):
        return None
    token_map = {item.token: item.en + (item.slot_en or "") for item in sub.ledger}
    restored = expose_equals(MASK.sub(lambda m: token_map[m[0]], sub.masked_jp)).strip()
    if not restored or "=" in protect_equals(restored) or "\n" in restored or "\r" in restored:
        return None
    if JP.search(restored):
        return None
    try:
        check_ruby(restored)
    except ValueError:
        return None
    return restored


@contextmanager
def opened(path, family=ADV, sid=None, *, asset_name=None):
    if family is MOVIE:
        loaded = open_bundle_subtitle(path)
    elif family is LIPSYNC:
        doc, env, obj, name, fp = load_bundle_lipsync_with_fingerprint(path, require_japanese=True)
        loaded = SimpleNamespace(doc=doc, env=env, mb_obj=obj, asset_name=name,
                                 asset_path_id=doc.meta.path_id, fingerprint=fp)
    else:
        loaded = open_bundle_story(path, sid=sid, asset_name=asset_name)
    try:
        if family is not ADV:
            meta = loaded.doc.meta
            actual = (f"movie_{meta.movie_id}" if family is MOVIE
                      else f"{meta.category}_{meta.asset_id}")
            if actual != sid:
                raise ValueError("bundle identity disagrees with manifest")
        yield loaded
    finally:
        dispose_unity_env(loaded.env)


def identity(loaded):
    return {"sha": loaded.fingerprint.sha256, "asset": loaded.asset_name,
            "path_id": loaded.asset_path_id}


def fields(doc):
    """Yield original record positions. A shared box label is translated once."""
    positions = {r.uid: i for i, r in enumerate(doc.records)}
    slots = {}
    for number, box in enumerate(doc.boxes, 1):
        rows = [positions[s.record.uid] for s in box.segs]
        for segment, row in enumerate(rows):
            slots[row] = number, segment, rows
    for i, record in enumerate(doc.records):
        args = record.args
        if i in slots:
            box, segment, rows = slots[i]
            if record.cmd_name == "print":
                if segment == 0:
                    yield rows, 0, box, segment, "label"
                role = "dialogue" if args[0].strip().casefold() not in ("", "narration", "\u30ca\u30ec\u30fc\u30b7\u30e7\u30f3") else "narration"
                yield [i], 1, box, segment, role
            else:
                yield [i], 0, box, segment, "narration"
        # Real ADV layouts differ from the legacy AST command labels.
        elif args and (record.cmd_id in META or record.cmd_id in (11, 100)):
            text_norm = unicodedata.normalize("NFKC", args[0].strip())
            if not text_norm or re.fullmatch(r"[+-]?\d+", text_norm):
                continue
            if record.cmd_id in META:
                yield [i], 0, 0, 0, META[record.cmd_id]
            elif record.cmd_id == 11 and len(args) == 2 and re.fullmatch(
                    r"[+-]?\d+", unicodedata.normalize("NFKC", args[1].strip())):
                yield [i], 0, None, 0, "choice"
            elif record.cmd_id == 100 and len(args) == 1:
                yield [i], 0, None, 0, "location"


def _homonym_npc_labels(entries, protected_contexts=()):
    """Extract normalized JP surfaces for NPCs explicitly flagged as homonyms in rules.json."""
    homonym_notes = [c for c in (protected_contexts or ()) if isinstance(c, str) and "homonym" in c.lower()]
    if not homonym_notes:
        return set()
    joined = "\n".join(homonym_notes)
    flagged = set()
    for row in entries:
        if row.get("category") != "character" or row.get("subtype") != "npc_name":
            continue
        for raw in (row["jp"], *row.get("aliases_jp", ())):
            if raw and raw in joined:
                flagged.add(normalize_jp_key(raw))
    return flagged


def _nameplates(entries, protected_contexts=()):
    """Count even ineligible aliases as competitors, never as positive evidence."""
    people = {r["id"] for r in entries if r["category"] == "character"
              and "entity_id" not in r and not r.get("members")}
    homonyms = _homonym_npc_labels(entries, protected_contexts)
    owners, candidates = defaultdict(set), {}
    for row in entries:
        category = row["category"]
        if category not in ("character", "nickname"):
            continue
        eid = row.get("entity_id", row["id"])
        is_prompt_only_rw = (
            row.get("subtype") == "real_world_given_name"
            and row.get("mode", "prompt_only") == "prompt_only"
        )
        allowed = (
            category == "character"
            and row.get("subtype") != "npc_role"
            and not is_prompt_only_rw
            or category == "nickname" and row.get("subtype") == "nickname"
            and row.get("mode") == "auto"
        )
        for raw in (row["jp"], *row.get("aliases_jp", ())):
            label = normalize_jp_key(raw)
            owners[label].add(eid)
            # A qualified crossover identity also makes the bare name unsafe.
            if category == "character":
                owners[re.split(r"[（(]", label, maxsplit=1)[0].strip()].add(eid)
            if allowed and eid in people and not row.get("speaker_hint") and label not in homonyms:
                candidates[label] = eid
    return owners, candidates


def resolve_adv_speaker(label, index, *, homonyms=()):
    name = normalize_jp_key(label)
    if (name.casefold() in ("", "ナレーション", "narration")
            or re.search(r"[?？・･&()（）{}]", name)):
        return {}
    owners, candidates = index
    if name in homonyms:
        return {"review_reason": f"Homonym NPC (verify story identity): {label}"}
    if len(owners.get(name, ())) > 1:
        return {"review_reason": f"Ambiguous speaker: {label}"}
    return {"speaker": candidates[name]} if name in candidates else {}


def attribution(proof, glossary, resolution):
    """Validate a source-bound override without falling back to inference."""
    unknown = {"review_reason": "Unconfirmed speaker"}
    if proof is None:
        return unknown
    if (not isinstance(proof, dict) or set(proof) - {"speaker", "unit", "evidence"}
            or not isinstance(proof.get("evidence"), str) or not proof["evidence"].strip()):
        raise ValueError("expected documented line attribution")
    speaker = proof.get("speaker")
    unit = proof.get("unit") if resolution is not None else None
    if unit is not None:
        if type(unit) is not int or unit <= 0:
            raise ValueError("invalid unit")
        owner = resolution["units"].get(str(unit), {}).get("owner")
        if owner is None or (speaker is not None and speaker != owner):
            return {"review_reason": "Unknown unit or conflicting speaker"}
        speaker = owner
    if type(speaker) is not int:
        return unknown
    try:
        glossary.character(speaker)
    except KeyError:
        return unknown
    return {"speaker": speaker, "unit": unit}


def source_fields(doc):
    """Keep original recordList indices, including gaps and repeated cues."""
    if isinstance(doc, LipSyncOthersDocument):
        for box in doc.boxes:
            yield [box.record_index], None, None, 0, "lipsync", box.record.lines
    elif isinstance(doc, SubtitleDocument):
        for index, row in enumerate(doc.rows):
            yield [index], None, None, 0, "movie", row.text
    else:
        for rows, arg, box, segment, role in fields(doc):
            yield rows, arg, box, segment, role, doc.records[rows[0]].args[arg]


def narrative_packet(assignment, addresses, state, *, include_box: bool = True):
    """Recreate the public projection on replay. Never ship the private ledger."""
    packet = decode(assignment.payload().encode())
    meta = {}
    for field in addresses:
        role = field["role"]
        box_id = field.get("box")
        if role in META.values():
            meta.setdefault(role, "".join(field["parts"]))
        for key in field["ids"].values():
            line = packet["lines"][key]
            line["role"] = role
            line["text"] = expose_equals(line["text"])
            if role == "dialogue":
                line["who"] = field["who"]
            if include_box and box_id is not None and role in ("dialogue", "narration"):
                line["box"] = box_id
    if meta:
        packet["meta"] = meta

    entries = assignment.engine.entries_by_id
    rules = {}
    for item in json.loads(state)["lines"]:
        line = packet["lines"][item["request"]["line_id"]]
        sub = item["substitution"]
        terms = [str(t["id"]) for t in sub["active_unmasked_terms"]]
        if terms:
            line["terms"] = terms
        for tid in terms:
            row = entries[int(tid)]
            if row.get("avoid"):
                rules[tid] = {k: row[k] for k in ("avoid", "enforce", "plural_en") if k in row}
        for token in sub["ledger"]:
            # A nickname's token ID can differ from the speaking entity.
            if token["entity_id"] == line.get("speaker"):
                line.setdefault("self", []).append(token["token"])
            if token["slot_en"]:
                packet.setdefault("suffixes", {})[token["token"]] = token["slot_en"]
    if rules:
        packet["term_rules"] = rules
    return packet


_ADV_TABLES_CACHE: "OrderedDict[tuple[str, tuple[str, ...]], tuple[set[str], tuple[dict, dict]]]" = OrderedDict()
_ADV_TABLES_LOCK = threading.Lock()


def _cached_adv_tables(glossary, active_entries):
    protected_contexts = glossary.rules.get("guardrails", {}).get("protected_contexts", ())
    key = (glossary.digest, tuple(e["id"] for e in active_entries))
    with _ADV_TABLES_LOCK:
        hit = _ADV_TABLES_CACHE.get(key)
        if hit is not None:
            _ADV_TABLES_CACHE.move_to_end(key)
            return hit
    homonyms = _homonym_npc_labels(active_entries, protected_contexts)
    index = _nameplates(active_entries, protected_contexts)
    val = (homonyms, index)
    with _ADV_TABLES_LOCK:
        _ADV_TABLES_CACHE[key] = val
        _ADV_TABLES_CACHE.move_to_end(key)
        while len(_ADV_TABLES_CACHE) > 4:
            _ADV_TABLES_CACHE.popitem(last=False)
    return val


def build(loaded, glossary, resolution, evidence=None, *, auto_resolve_labels=True,
          dedup_labels=True, auto_resolve_punct=True, copy_snapshot=True, selected=None):
    if selected is not None:
        auto_resolve_labels = dedup_labels = auto_resolve_punct = False
        allowed = set(selected)
        records = {(i, arg) for i, arg, _ in allowed}
    assignment = Assignment(glossary, resolution, copy_snapshot=copy_snapshot)
    binding = identity(loaded)
    proofs = {}
    if evidence is not None:
        if (not isinstance(evidence, dict) or evidence.get("sha") != binding["sha"]
                or not isinstance(evidence.get("lines"), dict)):
            raise ValueError("line evidence needs matching bundle sha and lines")
        proofs = evidence["lines"].copy()
    addresses = []
    if not isinstance(loaded.doc, (LipSyncOthersDocument, SubtitleDocument)):
        homonyms, index = _cached_adv_tables(glossary, assignment.engine.active_entries)
    else:
        homonyms, index = set(), None
    raw_fields = list(source_fields(loaded.doc))
    # Pre-check whether the episode has at least one real non-punctuation worker line
    # so pure-punctuation auto-resolution never leaves an episode with 0 worker lines.
    has_non_punct_dialogue = False
    for _rows, _arg, _box, _seg, _role, _raw in raw_fields:
        if _role in ("dialogue", "narration", "lipsync", "movie", "choice", "location", *META.values()):
            for _part in BREAK.split(_raw)[::2]:
                if _part.strip() and _auto_resolve_punctuation(_part) is None:
                    has_non_punct_dialogue = True
                    break
        if has_non_punct_dialogue:
            break
    effective_auto_punct = auto_resolve_punct and has_non_punct_dialogue

    serial = 0
    auto_resolved_count = 0
    dedup_label_count = 0
    seen_labels: dict[tuple[int | None, str], dict] = {}
    for rows, arg, box, segment, role, raw in raw_fields:
        if selected is not None and (rows[0], arg or 0) not in records:
            continue
        who = loaded.doc.records[rows[0]].args[0] if role == "dialogue" else None
        if role == "label" and dedup_labels and (arg, raw) in seen_labels:
            seen_labels[(arg, raw)]["rows"].extend(rows)
            dedup_label_count += 1
            continue
        parts = BREAK.split(raw)
        if [m[0] for m in PROTECTED_SPAN_RE.finditer(raw)] != [
                m[0] for part in parts for m in PROTECTED_SPAN_RE.finditer(part)]:
            raise ValueError("break inside protected content")
        ids, auto, decisions = {}, {}, {}
        for offset in range(0, len(parts), 2):
            if selected is not None and (rows[0], arg or 0, offset) not in allowed:
                continue
            text = parts[offset]
            if not text.strip():
                continue
            if text.startswith(("r:", "sr:")) or "[[g_" in text.lower():
                raise ValueError("unrepresentable source")
            check_ruby(text)
            if role == "label" and auto_resolve_labels:
                resolved = _auto_resolve_masked_label(assignment.engine, text)
                if resolved is not None:
                    auto[str(offset)] = resolved
                    auto_resolved_count += 1
                    continue
            if role in ("dialogue", "narration", "lipsync", "movie") and effective_auto_punct:
                address = f"{rows[0]}.{offset // 2}"
                if address not in proofs:
                    punct = _auto_resolve_punctuation(text)
                    if punct is not None:
                        auto[str(offset)] = punct
                        auto_resolved_count += 1
                        continue
            serial += 1
            line = str(serial)
            ids[str(offset)] = line
            options = {}
            if role in ("dialogue", "lipsync", "movie"):
                address = f"{rows[0]}.{offset // 2}"
                if address in proofs:
                    proof = proofs.pop(address)
                    if proof is None:
                        raise ValueError("empty line attribution")
                    options = attribution(proof, glossary, resolution)
                else:
                    proof = None
                    options = (resolve_adv_speaker(who, index, homonyms=homonyms) if who is not None
                               else attribution(None, glossary, resolution))
                decisions[line] = {"proof": proof, "decision": options}
            context = "dialogue" if role in ("dialogue", "narration", "lipsync", "movie") else "ui"
            assignment.add(line, protect_equals(text), context=context, **options)
        if ids or auto:
            entry = {"rows": list(rows), "arg": arg, "box": box, "segment": segment,
                     "role": role, "who": who, "parts": parts, "ids": ids, "decisions": decisions}
            if auto:
                entry["auto"] = auto
            addresses.append(entry)
            if role == "label" and dedup_labels:
                seen_labels[(arg, raw)] = entry
    if proofs:
        raise ValueError("unused attribution")
    if not addresses or serial == 0:
        if auto_resolve_labels or dedup_labels or auto_resolve_punct:
            return build(loaded, glossary, resolution, evidence,
                         auto_resolve_labels=False, dedup_labels=False, auto_resolve_punct=False)
        raise ValueError("no translatable lines")
    state = assignment.dump_state()
    packet = narrative_packet(assignment, addresses, state)
    if selected is not None:
        actual = [(f["rows"][0], f["arg"] or 0, int(offset))
                  for f in addresses for offset in f["ids"]]
        if len(actual) != len(allowed) or set(actual) != allowed or any(len(f["rows"]) != 1 for f in addresses):
            raise ValueError("Incomplete or ambiguous repair packet")
        packet.pop("meta", None)
        packet.pop("arc_overview", None)
        # Preserve read-only episode title/summary context for repair translators without making Box 0 editable.
        context_meta = {}
        if not isinstance(loaded.doc, (LipSyncOthersDocument, SubtitleDocument)):
            for rec in loaded.doc.records:
                if rec.cmd_id in META and rec.args and rec.args[0].strip() and not _is_numeric(rec.args[0]):
                    role = META[rec.cmd_id]
                    context_meta.setdefault(role, rec.args[0].strip()[:240])
        if context_meta:
            packet["context_meta"] = context_meta
    binding.update(state=state_digest(state), packet=digest(encode(packet)),
                   addresses=digest(encode(addresses)))
    if auto_resolved_count or dedup_label_count:
        binding["saved_slots"] = auto_resolved_count + dedup_label_count
    return binding, addresses, state, packet


def sources(addresses):
    return {key: field["parts"][int(index)] for field in addresses
            for index, key in field["ids"].items()}
