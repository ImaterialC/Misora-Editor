"""Standalone Story job runner and host-side v4 reply validation."""
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from collections import Counter
from pathlib import Path

LIMIT = 8 * 1024 * 1024
JP = re.compile(r"[ぁ-ゖァ-ヺ一-鿿㐀-䶿ｦ-ﾝ]")
JUNK = re.compile(r"(?i)\[\[G_|(?:TL|translator(?:'s)?)\s*note\s*[:：]|\b(?:TODO|TBD|FIXME|dummy|placeholder|untranslated|lorem ipsum)\b|^\s*(?:N/A|xxx|test translation)\s*$")
TOKEN = re.compile(r"(\[\[G_[^\]\r\n]+\]\]|\[[^\]\n]*\]|</?(?:size|color|b|i|rub)[^<>]*>|\{[^}\n]*\}|%[sd]|%3D)", re.IGNORECASE)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def decode(data):
    if len(data) > LIMIT:
        raise ValueError("packet exceeds 8 MiB")
    try:
        source = data.decode("utf-8-sig")
        obj = json.loads(source, object_pairs_hook=unique)
        encode(obj)  # Reject non-finite numbers and lone UTF-16 surrogates.
    except RecursionError as exc:
        raise ValueError("excessive JSON nesting") from exc
    if not isinstance(obj, dict):
        raise json.JSONDecodeError("expected JSON object", source, 0)
    return obj


def read(path):
    if path.is_symlink() or path.is_junction() or not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError(f"unsafe or oversized file: {path.name}")
    return decode(path.read_bytes())


# Kept local because workers are also deployed as a single standalone file.
def fsync_directory_best_effort(directory: Path) -> None:
    """Persist directory entry changes on filesystems supporting directory fsync."""
    if os.name != "posix" or not hasattr(os, "O_DIRECTORY"):
        return
    try:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def save(path, obj):
    data = encode(obj)
    if len(data) > LIMIT:
        raise ValueError("checkpoint too large")
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        fsync_directory_best_effort(path.parent)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def auto_fix(text):
    parts = TOKEN.split(text)
    for i in range(0, len(parts), 2):
        plain = re.sub(r"(?<=[A-Za-z]) +(?=[,!?])", "", parts[i])
        parts[i] = re.sub(r"(?<=[A-Za-z])。(?=$|\n)", ".", plain)
    return "".join(parts)


def check_line(src, dst):
    if not isinstance(dst, str) or bool(src.strip()) != bool(dst.strip()) or (not src and dst):
        return "blank/type"
    if TOKEN.findall(src) != TOKEN.findall(dst) or re.search(r"\[rub:[^\]]*\]\s*\[/rub\]", dst, re.IGNORECASE):
        return "tags/variables"
    if (src.count("\n") != dst.count("\n") or "\\n" in dst
            or [bool(x.strip()) for x in src.split("\n")] != [bool(x.strip()) for x in dst.split("\n")]
            or re.search(r"[\x00-\x09\x0b-\x1f\x7f\x85\u2028\u2029]", dst)):
        return "native breaks/control"
    plain = TOKEN.sub("", dst)
    if JUNK.search(dst) and (src != dst or JP.search(src)):
        return "dummy/note"
    if src == dst and JP.search(plain):
        return "unchanged"
    if JP.search(plain):
        return "Japanese remains"
    if len(JP.findall(TOKEN.sub("", src))) > 2 and not re.search(r"[a-zA-Z0-9]", plain) and not TOKEN.search(dst):
        return "empty translation"


MASK = re.compile(r"\[\[G_[^\]\r\n]+\]\]")
RUBY = re.compile(r"\[rub:[^\]]*\]|\[/rub\]|</?rub(?:\s[^>]*)?>", re.IGNORECASE)


def check_ruby(text):
    stack = []
    for match in RUBY.finditer(text):
        tag = match[0]
        if tag[1] == "/":
            if not stack or stack[-1][0] != tag[0] or not text[stack.pop()[1]:match.start()].strip():
                raise ValueError("unpaired or empty ruby")
        else:
            stack.append((tag[0], match.end()))
    if stack:
        raise ValueError("ruby spans a break or is incomplete")


# XUnity forbids '=' even in markup. Quote it only inside recognized tags for
# Assignment, then compare the literal tag sequence again after restoration.
_EQUALS = "\ue000"
ATTR_TAG = re.compile(r"\[(?:size|color|url|rub:)[^\]\r\n]*\]|<(?:size|color|rub)\b[^<>\r\n]*>", re.IGNORECASE)
LEAK = re.compile(r"\[\[g_|(?<![a-z0-9_])g_[a-z]+_\d{4,}", re.IGNORECASE)
SPOKEN = {"dialogue", "narration", "lipsync", "movie"}


def protect_equals(value):
    if _EQUALS in value:
        raise ValueError("reserved markup escape")
    return ATTR_TAG.sub(lambda m: m[0].replace("=", _EQUALS), value)


def expose_equals(value):
    return value.replace(_EQUALS, "=")


def _validate_value(line, value):
    if not isinstance(value, str) or not value.strip() or len(value) > 65536:
        raise ValueError("expected non-blank English, maximum 65536 characters")
    if "=" in protect_equals(value) or re.search(r"[\r\n]|\\n", value):
        raise ValueError("unexpected '=' or break")
    src = line["text"]
    if set(MASK.findall(value)) - set(MASK.findall(src)):
        raise ValueError("changed mask ownership or spelling")
    plain = MASK.sub("", value)
    if LEAK.search(plain) or re.findall(r"\[\[.*?\]\]", plain) != re.findall(r"\[\[.*?\]\]", MASK.sub("", src)):
        raise ValueError("leaked mask or invented double brackets")
    check_ruby(value)


def _avoid(packet, line, text):
    for tid in line.get("terms", ()):
        rule = packet.get("term_rules", {}).get(tid, {})
        if rule.get("enforce") != "error":
            continue
        canonical = packet["terms"][tid][1]
        for bad in rule.get("avoid", ()):
            pattern = rf"(?<![A-Za-z0-9'\u2019]){re.escape(bad)}(?![A-Za-z0-9])"
            flags = re.IGNORECASE
            if re.search(pattern, canonical, flags) or re.search(pattern, rule.get("plural_en") or "", flags):
                flags = 0
            if re.search(pattern, text, flags):
                raise ValueError(f"forbidden {bad!r}, expected {canonical!r}")


def _preview(packet, line, value):
    """Check the wire value without writing a restored token to results."""
    _validate_value(line, value)
    src = line["text"]
    if line.get("role", "dialogue") not in SPOKEN and Counter(MASK.findall(value)) != Counter(MASK.findall(src)):
        raise ValueError("structured token count changed")
    # Dialogue count changes can be licensed or flagged. Only the host has
    # the full occurrence ledger and can make that distinction.
    text = auto_fix(value)
    for token in set(MASK.findall(src)):
        suffix = packet.get("suffixes", {}).get(token)
        if suffix:
            text = re.sub(re.escape(token) + rf"(?:[ \t]*{re.escape(suffix)}(?!\w))+",
                          lambda _, token=token: token, text, flags=re.IGNORECASE)

    def restore(match):
        return packet["tokens"][match[0]]

    text = MASK.sub(restore, text)
    check_ruby(text)
    if len(text) > 65536 or "=" in protect_equals(text):
        raise ValueError("invalid restored value")
    _avoid(packet, line, text)
    error = check_line(MASK.sub(restore, src), text)
    if error:
        raise ValueError(error)
    return auto_fix(value)


def _collapse(lines, translations):
    """Ignore nameplates, repetitions of one cue and short vocalizations."""
    groups = {}
    for key, value in translations.items():
        line = lines[key]
        source = TOKEN.sub("", line["text"]).strip()
        if line.get("role") == "label" or not JP.search(source) or len(source) < 6:
            continue
        normalized = " ".join(value.casefold().split())
        groups.setdefault(normalized, {})[key] = source
    return {key for group in groups.values() if len(set(group.values())) >= 3 for key in group}


def audit(packet, answer, assignment, sources):
    if (set(answer) != {"version", "lines"} or type(answer["version"]) is not int
            or answer["version"] != 4 or not isinstance(answer["lines"], dict)
            or answer["lines"].keys() != packet["lines"].keys()):
        raise ValueError("expected complete v4 reply with exact line IDs")
    restored, flags = {}, {}
    for key, line in packet["lines"].items():
        value = answer["lines"][key]
        try:
            _validate_value(line, value)
            source = protect_equals(sources[key]) if "role" in line else sources[key]
            result = assignment.finish(key, source, protect_equals(value))
            if "hold" in result:
                raise ValueError(result["hold"])
            text = auto_fix(expose_equals(result["value"]))
            error = check_line(sources[key], text)
            if error:
                raise ValueError(error)
            check_ruby(text)
        except ValueError as exc:
            raise ValueError(f"{key}: {exc}") from exc
        restored[key] = text
        if result["flags"]:
            flags[key] = result["flags"]
    collapsed = _collapse(packet["lines"], answer["lines"])
    if collapsed:
        raise ValueError("duplicate translation across distinct sources: " + ", ".join(sorted(collapsed)))
    return restored, flags


BATCH_RULE = (
    'Translate every slot in order. Write {"batch":"token","t":{"id":"English"},'
    '"hold":{"id":"short reason"}} to _out.json. Cover each ID once. '
    'Read who, spk, meta, arc, prev and glossary as context only. Preserve tags, variables '
    'and verbatim masks in their own slot. Structured roles require exact counts. '
    'Dialogue may elide self references according to voice and pronominalize repeats. '
    'Run step _out.json and use its next batch directly until rem=0.'
)
SAFE_NAME = re.compile(r"(?:[0-9]{7}|(?:love|shiori|gacha|movie)_[0-9]+|[0-9a-f]{24})")


def _ordinary(path, directory=False):
    info = path.lstat()
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode)):
        raise ValueError(f"unsafe job entry: {path.name}")


def check_job_hygiene(root, *, allowed=None, expected=None):
    """Allow only transport files. The host supplies its own binding and name set."""
    _ordinary(root, True)
    for item in root.iterdir():
        if item.name in {"packets", "results"}:
            _ordinary(item, True)
        elif item.name in {"PROMPT.txt", "worker.py", "_out.json", "ASSIGNMENT.json"}:
            _ordinary(item)
        else:
            raise ValueError(f"unexpected job file: {item.name}")
    assignment = root / "ASSIGNMENT.json"
    job = None
    if assignment.exists():
        job = read(assignment)
        if expected and digest(encode(job)) != expected:
            raise ValueError("agent assignment changed")
        ids = job["ids"]
        if (job["version"] != 4 or not isinstance(ids, list) or not ids
                or any(not isinstance(sid, str) or not SAFE_NAME.fullmatch(sid) for sid in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("invalid assignment IDs")
        names = {sid + ".json" for sid in ids}
        if allowed is None:
            retained = job.get("retained", [])
            if not isinstance(retained, list) or any(
                    not isinstance(sid, str) or not SAFE_NAME.fullmatch(sid) for sid in retained):
                raise ValueError("invalid retained IDs")
            allowed = names | {sid + ".json" for sid in retained}
        if not names <= allowed:
            raise ValueError("unbound assignment ID")
        paths = {"worker.py", *("packets/" + name for name in names)}
        if not isinstance(job.get("hashes"), dict) or job["hashes"].keys() != paths:
            raise ValueError("incomplete job hashes")
        for name in paths:
            path = root / name
            _ordinary(path)
            if path.stat().st_size > LIMIT or digest(path.read_bytes()) != job["hashes"][name]:
                raise ValueError(f"changed job file: {name}")
    elif expected or allowed is None or (root / "worker.py").exists():
        raise ValueError("missing assignment")
    for folder in ("packets", "results"):
        directory = root / folder
        if directory.exists():
            for entry in directory.iterdir():
                _ordinary(entry)
                name = entry.name.removeprefix(".ckpt_") if folder == "results" else entry.name
                if name not in allowed:
                    raise ValueError(f"unexpected {folder} entry: {entry.name}")
    return job


def checkpoint_status(path, expected, total):
    if not expected or not path.exists():
        return {}, False
    progress = read(path)
    if progress.get("job") != expected:
        return {}, False
    holds, saved = progress.get("hold"), progress.get("t")
    if (not isinstance(holds, dict) or not isinstance(saved, dict)
            or any(not isinstance(v, str) for v in holds.values())):
        raise ValueError("invalid hold checkpoint")
    return holds, len(saved) + len(holds) == total


def _emit(*row):
    print(encode(row).decode())


def _print_window(sid, family, packet, keys, previous, token, counts, first):
    _emit("batch", token, sid, family, len(keys), counts)
    if first:
        _emit("rule", BATCH_RULE)
    if not previous and packet.get("arc_overview") and packet["arc_overview"][0]["id"] == sid:
        _emit("arc", packet["arc_overview"])
    if packet.get("meta"):
        _emit("meta", packet["meta"])
    lines = packet["lines"]
    window = [lines[key] for key in keys]
    speakers = {str(line["speaker"]) for line in window if "speaker" in line}
    tokens = {token for line in window for token in MASK.findall(line["text"])}
    terms = {tid for line in window for tid in line.get("terms", ())}
    if speakers:
        _emit("speakers", {k: packet["speakers"][k] for k in sorted(speakers)})
    if tokens:
        _emit("tok", {k: packet["tokens"][k] for k in sorted(tokens)})
    if terms:
        _emit("terms", [[*packet["terms"][k], packet.get("term_rules", {}).get(k, {}).get("avoid", [])]
                        for k in sorted(terms)])
    if previous:
        _emit("prev", previous)
    for key in keys:
        line = lines[key]
        view = {k: line[k] for k in ("role", "who", "unconfirmed", "self", "text") if k in line}
        if "speaker" in line:
            view["spk"] = line["speaker"]
        _emit(key, view)


def _window(lines, pending):
    keys, chars = [], 0
    for key in pending:
        size = len(lines[key]["text"])
        if keys and (len(keys) >= 80 or chars + size > 4000):
            break
        keys.append(key)
        chars += size
    return keys


def _translate(packet, keys, payload, prior):
    replies, holds = payload.get("t"), payload.get("hold", {})
    if (set(payload) - {"batch", "t", "hold"} or not isinstance(replies, dict)
            or not isinstance(holds, dict)):
        raise ValueError("expected batch, t and optional hold objects")
    overlap = replies.keys() & holds.keys()
    mismatch = set(keys) ^ (replies.keys() | holds.keys())
    if overlap or mismatch:
        raise ValueError("missing, repeated or extra slots: " + ", ".join(sorted(overlap | mismatch)))
    errors, valid = [], {}
    for key in keys:
        if key in holds:
            reason = holds[key]
            if not isinstance(reason, str) or not reason.strip() or len(reason) > 240 or not reason.isprintable():
                errors.append(f"{key}: supply a short hold reason")
            continue
        try:
            valid[key] = _preview(packet, packet["lines"][key], replies[key])
        except ValueError as exc:
            errors.append(f"{key}: {exc}")
    for key in sorted(_collapse(packet["lines"], prior | valid) & valid.keys()):
        errors.append(f"{key}: duplicate translation across distinct sources")
    if errors:
        raise ValueError("\n".join(errors))
    return valid, holds


def run_worker(root, payload=None, *, first=True):
    job = check_job_hygiene(root)
    key = digest(encode(job))
    results = root / "results"
    results.mkdir(exist_ok=True)
    counts = {"saved": 0, "held": 0, "rem": 0}
    current = last = None
    unresolved = {}
    for sid in job["ids"]:
        packet = read(root / "packets" / (sid + ".json"))
        lines = packet["lines"]
        path = results / f".ckpt_{sid}.json"
        state = read(path) if path.exists() else {}
        if state.get("job") != key:
            state = {"job": key, "t": {}, "hold": {}}
        saved, held = state.get("t"), state.get("hold")
        if (not isinstance(saved, dict) or not isinstance(held, dict)
                or ((saved or held) and not isinstance(state.get("last"), dict))):
            raise ValueError(f"{sid}: invalid checkpoint")
        done = saved.keys() | held.keys()
        if (saved.keys() & held.keys() or done != set(list(lines)[:len(done)])
                or any(not isinstance(v, str) for v in (*saved.values(), *held.values()))):
            raise ValueError(f"{sid}: inconsistent checkpoint")
        if done:
            last = state["last"]
        counts["saved"] += len(saved)
        counts["held"] += len(held)
        if held:
            unresolved[sid] = held
        counts["rem"] += len(lines) - len(done)
        if len(done) == len(lines) and not held:
            # Recover a crash between the checkpoint and result writes.
            result = results / (sid + ".json")
            answer = {"version": 4, "lines": saved}
            if result.exists():
                if read(result) != answer:
                    raise ValueError(f"{sid}: existing reply conflicts with checkpoint")
            else:
                save(result, answer)
        elif len(done) < len(lines) and current is None:
            slots = _window(lines, list(lines)[len(done):])
            token = digest(encode([key, sid, slots]))[:8]
            current = sid, packet, path, state, slots, token

    if payload is not None:
        receipt = {"batch": payload.get("batch"), "sha": digest(encode(payload))}
        if last == receipt:
            _emit("ok", {"replay": True, "next_printed": bool(current)})
        else:
            if not current or receipt["batch"] != current[-1]:
                raise ValueError("stale or conflicting batch")
            sid, packet, path, state, slots, token = current
            valid, holds = _translate(packet, slots, payload, state["t"])
            state["t"].update(valid)
            state["hold"].update(holds)
            state["last"] = receipt
            save(path, state)
            _emit("ok", {"confirmed": len(valid), "held": len(holds),
                         "next_printed": counts["rem"] > len(slots)})
            return run_worker(root, first=False)
    if current:
        sid, packet, path, state, slots, token = current
        prior = [k for k in packet["lines"] if k in state["t"]][-3:]
        previous = [[packet["lines"][k].get("who", ""),
                     MASK.sub(lambda m: packet["tokens"][m[0]], state["t"][k])] for k in prior]
        _print_window(sid, job["family"], packet, slots, previous, token, counts, first and payload is None)
    else:
        for sid, reasons in unresolved.items():
            _emit("held", sid, reasons)
        _emit("status", "Needs clarification" if counts["held"] else "Ready for collection", counts)


def main():
    root = Path(__file__).absolute().parent
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if args == ["batch"]:
        run_worker(root)
    elif args in (["step", "_out.json"], ["step", "-"]):
        path = root / "_out.json"
        payload = read(path) if args[1] == "_out.json" else decode(sys.stdin.buffer.read(LIMIT + 1))
        run_worker(root, payload)
        if args[1] == "_out.json":
            path.unlink(missing_ok=True)
    else:
        raise ValueError("use worker.py batch | step _out.json | step -")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(5)
