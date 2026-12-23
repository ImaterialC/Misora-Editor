"""Private ADV addresses and the native v4 worker boundary."""
from contextlib import contextmanager
import re
import secrets

from .bundle_io import dispose_unity_env
from .glossary_v4 import Assignment, state_digest
from .glossary_v4.masking import PROTECTED_SPAN_RE
from .story_ast import BREAK_RE
from .story_bundle import open_bundle_story
from .story_worker import check_ruby, decode, digest, encode

BREAK = re.compile(r"(\\n|" + BREAK_RE.pattern + ")")
META = {0: "title", 32: "subtitle", 1: "summary"}


@contextmanager
def opened(path):
    loaded = open_bundle_story(path)
    try:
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
                role = "dialogue" if args[0].strip() not in ("", "\u30ca\u30ec\u30fc\u30b7\u30e7\u30f3") else "narration"
                yield [i], 1, box, segment, role
            else:
                yield [i], 0, box, segment, "narration"
        elif record.cmd_id in META and args:
            yield [i], 0, 0, 0, META[record.cmd_id]
        # Real ADV layouts differ from the legacy AST command labels.
        elif record.cmd_id in (11, 100) and args:
            if not args[0].strip() or re.fullmatch(r"[+-]?\d+", args[0].strip()):
                continue
            if record.cmd_id == 11 and len(args) == 2 and re.fullmatch(r"[+-]?\d+", args[1].strip()):
                yield [i], 0, None, 0, "choice"
            elif record.cmd_id == 100 and len(args) == 1:
                yield [i], 0, None, 0, "location"


def attribution(proof, glossary, resolution):
    """Only an explicit, source-bound line decision can activate a profile."""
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
    for rows, arg, box, segment, role in fields(loaded.doc):
        raw = loaded.doc.records[rows[0]].args[arg]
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
            line = secrets.token_hex(12)
            ids[str(offset)] = line
            options = {}
            if role == "dialogue":
                proof = proofs.pop(f"{rows[0]}.{offset // 2}", None)
                options = attribution(proof, glossary, resolution)
                decisions[line] = {"proof": proof, "decision": options}
            context = "dialogue" if role in ("dialogue", "narration") else "ui"
            assignment.add(line, text, context=context, **options)
        if ids:
            addresses.append(dict(rows=rows, arg=arg, box=box, segment=segment,
                                  role=role, parts=parts, ids=ids, decisions=decisions))
    if proofs or not addresses:
        raise ValueError("unused attribution or no translatable lines")
    packet = decode(assignment.payload().encode())
    state = assignment.dump_state()
    binding.update(state=state_digest(state), packet=digest(encode(packet)),
                   addresses=digest(encode(addresses)))
    return binding, addresses, state, packet


def sources(addresses):
    return {key: field["parts"][int(index)] for field in addresses
            for index, key in field["ids"].items()}
