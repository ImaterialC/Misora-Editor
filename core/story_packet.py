"""Private narrative addresses and the native v4 worker boundary."""
import json
import re
import unicodedata
from collections import defaultdict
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


def _nameplates(entries):
    """Count even ineligible aliases as competitors, never as positive evidence."""
    people = {r["id"] for r in entries if r["category"] == "character"
              and "entity_id" not in r and not r.get("members")}
    owners, candidates = defaultdict(set), {}
    for row in entries:
        category = row["category"]
        if category not in ("character", "nickname"):
            continue
        eid = row.get("entity_id", row["id"])
        allowed = (category == "character" and row.get("subtype") != "npc_role"
                   or category == "nickname" and row.get("subtype") == "nickname"
                   and row.get("mode") == "auto")
        for raw in (row["jp"], *row.get("aliases_jp", ())):
            label = normalize_jp_key(raw)
            owners[label].add(eid)
            # A qualified crossover identity also makes the bare name unsafe.
            if category == "character":
                owners[re.split(r"[（(]", label, maxsplit=1)[0].strip()].add(eid)
            if allowed and eid in people and not row.get("speaker_hint"):
                candidates[label] = eid
    return owners, candidates


def resolve_adv_speaker(label, index):
    name = normalize_jp_key(label)
    if (name.casefold() in ("", "ナレーション", "narration")
            or re.search(r"[?？・･&()（）{}]", name)):
        return {}
    owners, candidates = index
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


def narrative_packet(assignment, addresses, state):
    """Recreate the public projection on replay. Never ship the private ledger."""
    packet = decode(assignment.payload().encode())
    meta = {}
    for field in addresses:
        role = field["role"]
        if role in META.values():
            meta.setdefault(role, "".join(field["parts"]))
        for key in field["ids"].values():
            line = packet["lines"][key]
            line["role"] = role
            line["text"] = expose_equals(line["text"])
            if role == "dialogue":
                line["who"] = field["who"]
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


def build(loaded, glossary, resolution, evidence=None):
    assignment = Assignment(glossary, resolution)
    binding = identity(loaded)
    proofs = {}
    if evidence is not None:
        if (not isinstance(evidence, dict) or evidence.get("sha") != binding["sha"]
                or not isinstance(evidence.get("lines"), dict)):
            raise ValueError("line evidence needs matching bundle sha and lines")
        proofs = evidence["lines"].copy()
    addresses = []
    index = (_nameplates(assignment.engine.active_entries)
             if not isinstance(loaded.doc, (LipSyncOthersDocument, SubtitleDocument)) else None)
    serial = 0
    for rows, arg, box, segment, role, raw in source_fields(loaded.doc):
        who = loaded.doc.records[rows[0]].args[0] if role == "dialogue" else None
        parts = BREAK.split(raw)
        if [m[0] for m in PROTECTED_SPAN_RE.finditer(raw)] != [
                m[0] for part in parts for m in PROTECTED_SPAN_RE.finditer(part)]:
            raise ValueError("break inside protected content")
        ids, decisions = {}, {}
        for offset in range(0, len(parts), 2):
            text = parts[offset]
            if not text.strip():
                continue
            if text.startswith(("r:", "sr:")) or "[[g_" in text.lower():
                raise ValueError("unrepresentable source")
            check_ruby(text)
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
                    options = (resolve_adv_speaker(who, index) if who is not None
                               else attribution(None, glossary, resolution))
                decisions[line] = {"proof": proof, "decision": options}
            context = "dialogue" if role in ("dialogue", "narration", "lipsync", "movie") else "ui"
            assignment.add(line, protect_equals(text), context=context, **options)
        if ids:
            addresses.append({"rows": rows, "arg": arg, "box": box, "segment": segment,
                                  "role": role, "who": who, "parts": parts, "ids": ids, "decisions": decisions})
    if proofs:
        raise ValueError("unused attribution")
    if not addresses:
        raise ValueError("no translatable lines")
    state = assignment.dump_state()
    packet = narrative_packet(assignment, addresses, state)
    binding.update(state=state_digest(state), packet=digest(encode(packet)),
                   addresses=digest(encode(addresses)))
    return binding, addresses, state, packet


def sources(addresses):
    return {key: field["parts"][int(index)] for field in addresses
            for index, key in field["ids"].items()}
