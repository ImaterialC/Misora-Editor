"""Private narrative addresses and the native v4 worker boundary."""
from contextlib import contextmanager
from types import SimpleNamespace
import re
import secrets

from .bundle_io import dispose_unity_env
from .glossary_v4 import Assignment, state_digest
from .glossary_v4.masking import PROTECTED_SPAN_RE
from .story_ast import BREAK_RE
from .story_bundle import open_bundle_story
from .story_family import ADV, MOVIE, LIPSYNC
from .lipsync_others import LipSyncOthersDocument, load_bundle_lipsync_with_fingerprint
from .subtitle_doc import SubtitleDocument
from .subtitle_io import open_bundle_subtitle
from .story_worker import check_ruby, decode, digest, encode

BREAK = re.compile(r"(\\n|" + BREAK_RE.pattern + ")")
META = {0: "title", 32: "subtitle", 1: "summary"}


@contextmanager
def opened(path, family=ADV, sid=None):
    if family is MOVIE:
        loaded = open_bundle_subtitle(path)
    elif family is LIPSYNC:
        doc, env, obj, name, fp = load_bundle_lipsync_with_fingerprint(path, require_japanese=True)
        loaded = SimpleNamespace(doc=doc, env=env, mb_obj=obj, asset_name=name,
                                 asset_path_id=doc.meta.path_id, fingerprint=fp)
    else:
        loaded = open_bundle_story(path)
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
    for rows, arg, box, segment, role, raw in source_fields(loaded.doc):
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
            if role in ("dialogue", "lipsync", "movie"):
                proof = proofs.pop(f"{rows[0]}.{offset // 2}", None)
                options = attribution(proof, glossary, resolution)
                decisions[line] = {"proof": proof, "decision": options}
            context = "dialogue" if role in ("dialogue", "narration", "lipsync", "movie") else "ui"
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
