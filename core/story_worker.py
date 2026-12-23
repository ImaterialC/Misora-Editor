"""Bounded JSON exchange and per-line ADV response checks."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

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
    try:
        obj = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique)
        encode(obj)  # Reject non-finite numbers and lone UTF-16 surrogates.
    except RecursionError as exc:
        raise ValueError("excessive JSON nesting") from exc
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


def check_line(src, dst):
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


MASK = re.compile(r"\[\[G_[^\]\r\n]+\]\]")
RUBY = re.compile(r"\[rub:[^\]]*\]|\[/rub\]|</?rub(?:\s[^>]*)?>", re.I)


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


def audit(packet, answer, assignment, sources):
    if (set(answer) != {"version", "lines"} or type(answer["version"]) is not int
            or answer["version"] != 4 or not isinstance(answer["lines"], dict)
            or answer["lines"].keys() != packet["lines"].keys()):
        raise ValueError("expected complete v4 reply with exact line IDs")
    restored, flags = {}, {}
    for key, line in packet["lines"].items():
        value = answer["lines"][key]
        if (not isinstance(value, str)
                or Counter(MASK.findall(value)) != Counter(MASK.findall(line["text"]))):
            raise ValueError(f"{key}: changed mask ownership or count")
        result = assignment.finish(key, sources[key], value)
        if "hold" in result:
            raise ValueError(f"{key}: {result['hold']}")
        text = auto_fix(result["value"])
        error = check_line(sources[key], text)
        if error:
            raise ValueError(f"{key}: {error}")
        check_ruby(text)
        restored[key] = text
        if result["flags"]:
            flags[key] = result["flags"]
    return restored, flags
