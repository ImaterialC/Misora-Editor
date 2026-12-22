"""Portable Story v2 worker. Keep imports in the standard library."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from collections import defaultdict

LIMIT = 8 * 1024 * 1024
JP = re.compile(r"[ぁ-ゖァ-ヺ一-鿿㐀-䶿ｦ-ﾝ]")
JUNK = re.compile(r"(?i)\[\[G_|(?:TL|translator(?:'s)?)\s*note\s*[:：]|\b(?:TODO|TBD|FIXME|dummy|placeholder|untranslated|lorem ipsum)\b|^\s*(?:N/A|xxx|test translation)\s*$")
TOKEN = re.compile(r"(\[[^\]\n]*\]|</?size[^>]*>|\{[^}\n]*\})", re.I)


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
    obj = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique)
    encode(obj)  # Reject non-finite numbers and lone UTF-16 surrogates.
    if not isinstance(obj, dict):
        raise ValueError("expected JSON object")
    return obj


def read(path):
    if path.is_symlink() or path.is_junction() or not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError(f"unsafe or oversized file: {path.name}")
    return decode(path.read_bytes())


def save(path, obj):
    data = encode(obj)
    if len(data) > LIMIT:
        raise ValueError("checkpoint too large")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def auto_fix(text):
    parts = TOKEN.split(text)
    for i in range(0, len(parts), 2):
        plain = re.sub(r"(?<=[A-Za-z]) +(?=[,!?])", "", parts[i])
        parts[i] = re.sub(r"(?<=[A-Za-z])。(?=$|\n)", ".", plain)
    return "".join(parts)


def check_line(src, dst, forbidden):
    if not isinstance(dst, str) or bool(src.strip()) != bool(dst.strip()) or (not src and dst):
        return "blank/type"
    if TOKEN.findall(src) != TOKEN.findall(dst) or re.search(r"\[rub:[^\]]*\]\s*\[/rub\]", dst, re.I):
        return "tags/variables"
    if (src.count("\n") != dst.count("\n") or "\\n" in dst
            or [bool(x.strip()) for x in src.split("\n")] != [bool(x.strip()) for x in dst.split("\n")]
            or re.search(r"[\x00-\x09\x0b-\x1f\x7f\x85\u2028\u2029]", dst)):
        return "native breaks/control"
    plain = TOKEN.sub("", dst)
    if JUNK.search(dst):
        return "dummy/note"
    if src == dst and JP.search(plain):
        return "unchanged"
    if JP.search(plain):
        return "Japanese remains"
    if len(JP.findall(TOKEN.sub("", src))) > 2 and not re.search(r"[a-zA-Z0-9]", plain) and not TOKEN.search(dst):
        return "empty translation"
    if any(re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", plain, re.I) for word in forbidden if word):
        return "glossary avoid"


PRONOUN = re.compile(r"\b(?:I|me|my|mine|we|us|our|ours|he|him|his|she|her|hers|they|them|their|theirs|you|your|yours|it|its)\b", re.I)


def canonical_error(packet, key, lines):
    """Check across the whole box, since names can move between segments."""
    plain = TOKEN.sub("", " ".join(lines))
    for name, category in packet.get("canonical", {}).get(key, []):
        if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", plain):
            continue
        if category == "character" and key not in ("meta.title", "meta.subtitle") and PRONOUN.search(plain):
            # A pronoun is legitimate. Still catch an explicit near-spelling of the name.
            from difflib import SequenceMatcher
            if len(name) < 5 or not any(
                    SequenceMatcher(None, name.lower(), word.lower()).ratio() >= .8
                    for word in re.findall(r"\b[A-Z][a-zA-Z]{3,}\b", plain)):
                continue
        return "expected " + name


def audit(packet, answer):
    """Return canonical checkpoint and compact errors. Never trust supplied QA flags."""
    if (answer.get("batch") != packet["batch"] or not {"meta", "t"} <= answer.keys()
            or set(answer) - {"batch", "meta", "t", "hold"}):
        raise ValueError("batch/schema")
    meta, texts, hold = (answer.get(k, {}) for k in ("meta", "t", "hold"))
    if not all(isinstance(v, dict) for v in (meta, texts, hold)):
        raise ValueError("expected meta, t, hold objects")
    source = {"meta." + k: v for k, v in packet["meta"].items()}
    source.update({str(i): text for i, _, text in packet["boxes"]})
    if set(meta) - packet["meta"].keys() or any(not k.isascii() or not k.isdigit() for k in texts):
        raise ValueError("unexpected key")
    values = {"meta." + k: v for k, v in meta.items()} | texts
    if (values.keys() | hold.keys()) - source.keys() or values.keys() & hold.keys():
        raise ValueError("extra or overlapping slots")
    if any(not isinstance(v, str) or not v.strip() or len(v) > 160 for v in hold.values()):
        raise ValueError("invalid hold reason")
    errors, groups = {}, defaultdict(list)
    for key, original in source.items():
        if key in hold:
            continue
        value = values.get(key)
        many = isinstance(original, list)
        lines = original if many else [original]
        outputs = value if many else [value]
        if not isinstance(outputs, list) or len(lines) != len(outputs) or not all(isinstance(v, str) for v in outputs):
            errors[key] = "missing/segment count"
            continue
        fixed = [auto_fix(v) for v in outputs]
        for src, dst in zip(lines, fixed):
            error = check_line(src, dst, packet.get("errors", {}).get(key, []))
            if error:
                errors[key] = error
                break
        if key not in errors:
            missing = canonical_error(packet, key, fixed)
            if missing:
                errors[key] = missing
        if key not in errors:
            values[key] = fixed if many else fixed[0]
            norm = " ".join(" ".join(fixed).lower().split())
            if len(norm) >= 12:
                groups[norm].append((key, "".join(lines)))
    for rows in groups.values():
        if len({s for _, s in rows}) >= 3:
            errors.update({k: "duplicate collapse" for k, _ in rows})
    result = {"batch": packet["batch"], "meta": {}, "t": {}}
    for key, val in values.items():
        if key not in errors:
            if key.startswith("meta."):
                result["meta"][key[5:]] = val
            else:
                result["t"][key] = val
    if errors or hold:
        result["hold"] = hold | errors
    return result, errors


def hygiene(root, assignment):
    allowed = {"worker.py", "ASSIGNMENT.json", "PROMPT.txt", "packets", "results", "_out.json"}
    files = {sid + ".json" for sid in assignment["ids"]}
    retries = {"retry-" + name for name in files}
    arcs = {"arc-" + sid[:4] + ".json" for sid in assignment["ids"]}
    for folder, names in ((root, allowed), (root/"packets", files | arcs), (root/"results", files | retries)):
        for item in folder.iterdir():
            directory = folder == root and item.name in ("packets", "results")
            if (item.is_symlink() or item.is_junction() or item.name not in names
                    or (not item.is_dir() if directory else not item.is_file())):
                raise ValueError("unexpected job entry: " + item.name)
    if digest((root/"worker.py").read_bytes()) != assignment["worker"]:
        raise ValueError("worker changed")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(__file__).resolve().parent
    args = sys.argv[1:]
    if args not in (["batch"], ["step", "_out.json"]):
        raise ValueError("use batch or step _out.json")
    a = read(root/"ASSIGNMENT.json")
    if a["version"] != 2 or not all(re.fullmatch("[0-9]{7}", i) for i in a["ids"]):
        raise ValueError("assignment")
    results = root/"results"
    results.mkdir(exist_ok=True)
    hygiene(root, a)
    step = args[0] == "step"
    last = None

    def packet(name):
        obj = read(root/"packets"/(name + ".json"))
        if digest(encode(obj)) != a["hashes"][name]:
            raise ValueError("packet changed: " + name)
        return obj

    for sid in a["ids"]:
        target = results/(sid + ".json")
        repair = results/("retry-" + sid + ".json")
        if target.exists():
            if repair.exists():
                repair.unlink()
            continue
        p = packet(sid)
        if step:
            answer = read(root/"_out.json")
            retry = repair.exists()
            if retry:
                prev = read(repair)
                if prev["batch"] != p["batch"]:
                    raise ValueError("stale repair")
                keys = prev.pop("hold")
                for field in ("meta", "t", "hold"):
                    prefix = "meta." if field == "meta" else ""
                    patch = answer.get(field, {})
                    if not isinstance(patch, dict) or any(prefix+k not in keys for k in patch):
                        raise ValueError("repair only requested slots")
                    answer[field] = prev.get(field, {}) | patch
            result, errors = audit(p, answer)
            if errors and not retry:
                save(repair, result)
                print(encode({"repair": result["hold"], "batch": p["batch"]}).decode())
                return
            save(target, result)
            repair.unlink(missing_ok=True)
            (root/"_out.json").unlink(missing_ok=True)
            last, step = sid[:4], False
            continue
        if last != sid[:4]:
            print(encode(packet("arc-" + sid[:4])).decode())
        if repair.exists():
            held = read(repair)["hold"]
            p["boxes"] = [b for b in p["boxes"] if str(b[0]) in held]
            p["meta"] = {k:v for k,v in p["meta"].items() if "meta."+k in held}
            p["repair"] = held
        print(encode(p).decode())
        return
    held = []
    for sid in a["ids"]:
        try:
            result = read(results / (sid + ".json"))
        except (ValueError, OSError):
            result = None
        if not isinstance(result, dict) or result.get("hold"):
            held.append(sid)
    print("DONE", a["run"], "ready", len(a["ids"]) - len(held), "held", *held)


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, TypeError, ValueError) as exc:
        sys.exit(str(exc))

