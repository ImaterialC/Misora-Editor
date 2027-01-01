"""Standalone Story job runner and host-side v4 reply validation."""
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from collections import Counter
from itertools import chain
from pathlib import Path

LIMIT = 8 * 1024 * 1024
JP = re.compile(r"[ぁ-ゖァ-ヺ一-鿿㐀-䶿ｦ-ﾝ々〇ヽヾー]")
JUNK = re.compile(
    r"(?i)\[\[G_|(?:TL|translator(?:'s)?)\s*note\s*[:：]"
    r"|\b(?:TODO|TBD|FIXME|untranslated|lorem ipsum)\b"
    r"|^\s*(?:N/A|xxx|test translation|dummy|placeholder)\s*$"
)
# Mirror the v3 bare URL alternative in glossary_v4/masking.py without host imports.
_URL = r"""|https?://[^\s\\<>\[\]{}"「」『』。、！？（）]+(?<![.,!?:;'…)])"""
TOKEN = re.compile(r"(\[\[G_[^\]\r\n]+\]\]|\[[^\]\n]*\]|</?(?:size|color|b|i|rub)[^<>]*>|\{[^}\n]*\}|%[sd]" + _URL + ")", re.IGNORECASE)
_LATIN_MIDDOT_RE = re.compile(r"(?<=[A-Za-z])・(?=[A-Za-z])")
_SINGLE_ASCII_BRACKET_RE = re.compile(r"(?<!\[)\[([^\[\]\r\n]+)\](?!\])")
_MARKUP_BRACKET_RE = re.compile(
    r"^\[(?:"
    r"(?:[0-9A-Fa-f]{6,8}(?:[,-][0-9A-Fa-f]{6,8})?|-)"
    r"|/?(?:b|i|u|s|sub|sup|c|rub|color|size|url)"
    r"|(?:rub:|(?:color|size|url)(?:=|%3D|\ue000)).*"
    r"|/"
    r")\]$",
    re.IGNORECASE,
)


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


def _read_bytes(path):
    if (path.is_symlink() or getattr(path, "is_junction", lambda: False)()
            or not path.is_file() or path.stat().st_size > LIMIT):
        raise ValueError(f"unsafe or oversized file: {path.name}")
    return path.read_bytes()


def read(path):
    return decode(_read_bytes(path))


def _block_rows(text):
    text = text.removeprefix("\ufeff").replace("\r\n", "\n")
    if "\r" in text or "\0" in text:
        raise ValueError("bare CR or NUL in block reply")
    rows = iter(text.split("\n"))
    header = next((row for row in rows if row.strip()), "")
    return header, rows


def parse_block_reply(text: str) -> dict:
    header, rows = _block_rows(text)
    match = re.fullmatch(r"@batch ([0-9a-f]{8})[ \t]*", header)
    if not match:
        raise ValueError("expected @batch <8-hex>")
    lines, holds = _parse_slots(rows)
    return {"batch": match[1], "t": lines, "hold": holds}


def _parse_slots(rows):
    lines, holds = {}, {}
    line_no = 1
    for row in rows:
        line_no += 1
        if row.rstrip(" \t") == "@end":
            if any(rest.strip() for rest in rows):
                raise ValueError(f"line {line_no}: unexpected content after @end")
            return lines, holds
        marker = re.fullmatch(r"@(hold )?([1-9][0-9]*)[ \t]*", row)
        if not marker:
            raise ValueError(f"line {line_no}: expected @<id>, @hold <id> or @end")
        key = marker[2]
        if key in lines or key in holds:
            raise ValueError(f"line {line_no}: duplicate slot {key}")
        line_no += 1
        body = next(rows, "")
        if not body.strip() or (body.startswith("@") and not body.startswith("@@")):
            raise ValueError(f"line {line_no} (#{key}): expected one non-empty line, escape leading @ with @@")
        value = body[1:] if body.startswith("@@") else body
        if marker[1]:
            _check_hold(key, value)
            holds[key] = value
        else:
            lines[key] = value
    raise ValueError("missing @end")


def _check_hold(key, reason):
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 240 or not reason.isprintable():
        raise ValueError(f"{key}: supply a short hold reason")


def parse_direct_block_reply(text: str) -> dict:
    """Parse an entire episode without the local worker's batch token."""
    header, rows = _block_rows(text)
    if header.startswith("@batch"):
        raise ValueError("expected direct @v4 episode reply, not @batch")
    if header.rstrip(" \t") != "@v4":
        rows = chain((header,), rows)
    lines, holds = _parse_slots(rows)
    reply = {"version": 4, "lines": lines}
    if holds:
        reply["hold"] = holds
    return reply


def decode_episode_reply(data: bytes) -> dict:
    if len(data) > LIMIT:
        raise ValueError("reply exceeds 8 MiB")
    if data.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"{"):
        return decode(data)
    return parse_direct_block_reply(data.decode("utf-8"))


def decode_reply(data: bytes) -> dict:
    if len(data) > LIMIT:
        raise ValueError("reply exceeds 8 MiB")
    if data.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"{"):
        return decode(data)
    return parse_block_reply(data.decode("utf-8"))


def read_reply(path: Path) -> dict:
    return decode_reply(_read_bytes(path))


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


def auto_fix(text, *, fixes=None):
    parts = TOKEN.split(text)
    for kind, rules in (
        ("latin_middot", ((_LATIN_MIDDOT_RE, "·"),)),
        ("ellipsis", ((r"…+", "..."),)),
        ("punctuation", ((r"(?<=[A-Za-z]) +(?=[,!?])", ""), (r"(?<=[A-Za-z])。(?=$|\n)", "."))),
    ):
        for i in range(0, len(parts), 2):
            for pattern, replacement in rules:
                parts[i] = re.sub(pattern, replacement, parts[i])
        after = "".join(parts)
        if fixes is not None and after != text:
            fixes.append({"kind": kind, "before": text, "after": after})
        text = after
    return text


def _auto_fix_brackets(src, value):
    """Deterministically restore 【...】 when source uses 【...】 and reply used non-markup ASCII [...]."""
    deficit = src.count("【") - value.count("【")
    if deficit <= 0 or "】" not in src or "[" not in value:
        return value
    spans = []
    for m in _SINGLE_ASCII_BRACKET_RE.finditer(value):
        raw = m.group(0)
        if _MARKUP_BRACKET_RE.fullmatch(raw) or raw in src:
            continue
        spans.append((m.start(), m.end(), m.group(1)))
    if not spans or len(spans) > deficit:
        return value
    out = value
    for s, e, inner in reversed(spans):
        out = out[:s] + f"【{inner}】" + out[e:]
    return out


_GASP_ONLY_SRC = re.compile(r"^[\s\u3000…・ー―─\-～〜っッ！!？?。、.,「」『』（）()♪☆♡♥]+$")
_PARTICLE_ONLY_SRC = re.compile(r"^[\s\u3000、。,.…・ー―─\-「」『』（）()はがをにへのともでよねか]+$")
_RUBY_OPEN_READING = re.compile(r"\[rub:([^\]]*)\]", re.IGNORECASE)


def check_line(src, dst):
    if not isinstance(dst, str) or bool(src.strip()) != bool(dst.strip()) or (not src and dst):
        return "blank/type"
    src_tokens = TOKEN.findall(src)
    dst_tokens = TOKEN.findall(dst)
    src_ruby = [t for t in src_tokens if RUBY.fullmatch(t)]
    dst_ruby = [t for t in dst_tokens if RUBY.fullmatch(t)]
    src_hard = [t for t in src_tokens if not RUBY.fullmatch(t)]
    dst_hard = [t for t in dst_tokens if not RUBY.fullmatch(t)]
    if src_hard != dst_hard or re.search(r"\[rub:[^\]]*\]\s*\[/rub\]", dst, re.IGNORECASE):
        return "tags/variables"
    if not src_ruby:
        if dst_ruby:
            return "tags/variables"
    else:
        if not dst_ruby:
            return "tags/variables"
        try:
            check_ruby(dst)
        except ValueError:
            return "tags/variables"
        if dst_ruby.count("[rub:]") > src_ruby.count("[rub:]"):
            return "tags/variables"
        src_ruby_set = set(src_ruby)
        for m in _RUBY_OPEN_READING.finditer(dst):
            reading = m.group(1)
            if ((not reading.strip() and m[0] != "[rub:]")
                    or (JP.search(reading) and m.group(0) not in src_ruby_set)):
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
    if re.search(r"[ぁ-んァ-ヶ一-龥]", TOKEN.sub("", src)) and not re.search(r"[A-Za-z0-9]", plain):
        src_plain = TOKEN.sub("", src)
        is_gasp_only = bool(_GASP_ONLY_SRC.fullmatch(src))
        is_token_particle = bool(src_tokens and _PARTICLE_ONLY_SRC.fullmatch(src_plain))
        if not (is_gasp_only or is_token_particle):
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


# Quote equals only inside recognized tags and protected URLs for
# Assignment, then compare the literal tag sequence again after restoration.
_EQUALS = "\ue000"
ATTR_TAG = re.compile(r"\[(?:size|color|url|rub:)[^\]\r\n]*\]|<(?:size|color|rub)\b[^<>\r\n]*>", re.IGNORECASE)
_PROTECTED_EQUALS = re.compile(ATTR_TAG.pattern + _URL, re.IGNORECASE)
LEAK = re.compile(r"\[\[g_|(?<![a-z0-9_])g_[a-z]+_\d{4,}", re.IGNORECASE)
SPOKEN = {"dialogue", "narration", "lipsync", "movie"}
WIRE_ECHO = re.compile(
    r'(?:^|\s)@(?:batch\s+[0-9a-f]{8}\b|hold\s+[1-9][0-9]*\b|end[ \t]*$)'
    r'|\{\s*"(?:batch"\s*:|version"\s*:\s*4\b)'
    r'|"(?:arc_overview|term_rules|unconfirmed|suffixes)"'
    r'|"speakers"\s*:'
    r'|\[\s*"(?:batch|rule)"\s*,'
)
COLLAPSE_REASON = "duplicate translation across distinct sources"


def protect_equals(value):
    if _EQUALS in value:
        raise ValueError("reserved markup escape")
    return _PROTECTED_EQUALS.sub(lambda m: m[0].replace("=", _EQUALS), value)


def expose_equals(value):
    return value.replace(_EQUALS, "=")


_BREAK_HACK = re.compile(r"<\s*br\s*/?\s*>|(?<![A-Za-z0-9:/\\])/n(?![A-Za-z0-9_])", re.IGNORECASE)


def _validate_value(line, value):
    if not isinstance(value, str) or not value.strip() or len(value) > 65536:
        raise ValueError("expected non-blank English, maximum 65536 characters")
    src = line["text"]
    if ("\ufeff" in value or "\u200b" in value
            or any(char in value and char not in src for char in ("\u200c", "\u200d"))):
        raise ValueError("unexpected invisible format character")
    if (len(re.findall(r"(?<!\S)@v4(?!\S)", value)) > len(re.findall(r"(?<!\S)@v4(?!\S)", src))
            or any(match[0] not in src for match in WIRE_ECHO.finditer(value))):
        raise ValueError("wire echo leak")
    if "=" in protect_equals(value) or re.search(r"[\r\n]|\\n", value):
        raise ValueError("unexpected '=' or break")
    if _BREAK_HACK.search(value) and not _BREAK_HACK.search(src):
        raise ValueError("unexpected <br> or /n break hack")
    if set(MASK.findall(value)) - set(MASK.findall(src)):
        raise ValueError("changed mask ownership or spelling")
    plain = MASK.sub("", value)
    if LEAK.search(plain) or re.findall(r"\[\[.*?\]\]", plain) != re.findall(r"\[\[.*?\]\]", MASK.sub("", src)):
        raise ValueError("leaked mask or invented double brackets")
    check_ruby(value)


def _auto_fix_avoid(packet, line, value):
    """Deterministically replace unambiguous enforce=='error' avoid hits outside TOKEN spans."""
    candidates = []
    for tid in line.get("terms", ()):
        rule = packet.get("term_rules", {}).get(tid, {})
        if rule.get("enforce") != "error":
            continue
        pair = packet.get("terms", {}).get(tid)
        if not pair or len(pair) < 2:
            continue
        canonical = str(pair[1]).strip()
        if not canonical or " / " in canonical or any(c in canonical for c in "=\r\n"):
            continue
        for bad in rule.get("avoid", ()):
            pattern = rf"(?<![A-Za-z0-9'\u2019]){re.escape(bad)}(?![A-Za-z0-9])"
            flags = re.IGNORECASE
            if re.search(pattern, canonical, flags) or re.search(pattern, rule.get("plural_en") or "", flags):
                flags = 0
            for m in re.finditer(pattern, value, flags):
                if m.group(0) != canonical:
                    candidates.append((m.start(), m.end(), canonical))
    if not candidates:
        return value
    protected = [(m.start(), m.end()) for m in TOKEN.finditer(value)]
    candidates.sort(key=lambda item: (-(item[1] - item[0]), item[0]))
    chosen = []
    for s, e, rec in candidates:
        if any(ps < e and s < pe for ps, pe in protected):
            continue
        if any(cs < e and s < ce for cs, ce, _ in chosen):
            continue
        chosen.append((s, e, rec))
    if not chosen:
        return value
    out = value
    for s, e, rec in sorted(chosen, key=lambda item: item[0], reverse=True):
        out = out[:s] + rec + out[e:]
    try:
        _validate_value(line, out)
    except ValueError:
        return value
    return out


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


def _prepare_value(line, value, *, fixes=None):
    """Guard the raw wire first. Check prose only after deterministic repairs."""
    _validate_value(line, value)
    fixed = auto_fix(value, fixes=fixes)
    bracketed = _auto_fix_brackets(line["text"], fixed)
    if bracketed != fixed:
        if fixes is not None:
            fixes.append({"kind": "bracket_restore", "before": fixed, "after": bracketed})
        # ASCII brackets shielded their contents from the first punctuation pass.
        fixed = auto_fix(bracketed, fixes=fixes)
    if fixed != value:
        _validate_value(line, fixed)
    return fixed


def _preview(packet, line, value):
    """Check the wire value without writing a restored token to results."""
    fixed = _prepare_value(line, value)
    src = line["text"]
    if line.get("role", "dialogue") not in SPOKEN and Counter(MASK.findall(fixed)) != Counter(MASK.findall(src)):
        raise ValueError("structured token count changed")
    # Dialogue count changes can be licensed or flagged. Only the host has
    # the full occurrence ledger and can make that distinction.
    fixed = _auto_fix_avoid(packet, line, fixed)
    text = fixed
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
    return fixed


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
    out = set()
    for normalized, group in groups.items():
        # Short everyday responses alone are insufficient evidence of collapse.
        if len(normalized) >= 18 and len(set(group.values())) >= 3:
            out.update(group)
    return out


def _audit_line_detailed(key, line, value, assignment, sources):
    auto_fixes = []
    pre = _prepare_value(line, value, fixes=auto_fixes)
    source = protect_equals(sources[key]) if "role" in line else sources[key]
    result = assignment.finish(key, source, protect_equals(pre))
    if "hold" in result:
        raise ValueError(result["hold"])
    auto_fixes.extend(result.get("auto_fixes") or ())
    text = expose_equals(result["value"])
    if text != pre:
        text = auto_fix(text, fixes=auto_fixes)
    error = check_line(sources[key], text)
    if error:
        raise ValueError(error)
    check_ruby(text)
    return text, result["flags"], list(result.get("advisories") or ()), auto_fixes


def _audit_line(key, line, value, assignment, sources):
    text, flags, _advisories, _auto_fixes = _audit_line_detailed(key, line, value, assignment, sources)
    return text, flags


def audit_partial(packet, answer, assignment, sources, *, fallback=None):
    """Keep only host-validated wire values. A partial reply is never installable."""
    values = answer.get("lines")
    if type(answer.get("version")) is not int or answer["version"] != 4 or not isinstance(values, dict):
        values = None
    valid, defects = {}, {}
    for key, line in packet["lines"].items():
        reason = "invalid v4 reply" if values is None else "missing translation"
        for candidates in (values, fallback):
            if candidates is None or key not in candidates:
                continue
            try:
                _audit_line(key, line, candidates[key], assignment, sources)
            except ValueError as exc:
                reason = str(exc)
                continue
            valid[key] = candidates[key]
            break
        else:
            defects[key] = reason
    for key in _collapse(packet["lines"], valid):
        del valid[key]
        defects[key] = COLLAPSE_REASON
    return valid, defects


_QUOTED_SPAN_RE = re.compile(r'"[^"\n]*"|“[^”\n]*”|「[^」\n]*」')
_FIRST_PERSON_RE = re.compile(r"\b(?:I|I'm|I've|I'll|I'd|my|mine|myself)\b")


def _persona_drift_warnings(packet, line, text):
    """Non-blocking mechanical persona check for review visibility."""
    spk_id = line.get("speaker")
    if spk_id is None:
        return []
    profile = packet.get("speakers", {}).get(str(spk_id))
    if not isinstance(profile, dict):
        return []
    out = []
    if profile.get("self_ref_style") == "third_person_name":
        unquoted = _QUOTED_SPAN_RE.sub("", text)
        if _FIRST_PERSON_RE.search(unquoted):
            name = profile.get("en") or str(spk_id)
            out.append(f"persona: {name} uses third_person_name self-reference (avoid first-person I/my)")
    return out


def audit_with_meta(packet, answer, assignment, sources):
    if (set(answer) != {"version", "lines"} or type(answer["version"]) is not int
            or answer["version"] != 4 or not isinstance(answer["lines"], dict)
            or answer["lines"].keys() != packet["lines"].keys()):
        raise ValueError("expected complete v4 reply with exact line IDs")
    restored, flags, advisories, auto_fixes = {}, {}, {}, {}
    for key, line in packet["lines"].items():
        value = answer["lines"][key]
        try:
            text, warnings, line_adv, line_fixes = _audit_line_detailed(key, line, value, assignment, sources)
        except ValueError as exc:
            raise ValueError(f"{key}: {exc}") from exc
        restored[key] = text
        persona_warns = _persona_drift_warnings(packet, line, text)
        merged = list(warnings or ()) + persona_warns
        if merged:
            flags[key] = merged
        merged_adv = list(line_adv or ()) + persona_warns
        if merged_adv:
            advisories[key] = list(dict.fromkeys(merged_adv))
        if line_fixes:
            auto_fixes[key] = line_fixes
    collapsed = _collapse(packet["lines"], answer["lines"])
    if collapsed:
        raise ValueError(COLLAPSE_REASON + ": " + ", ".join(sorted(collapsed)))
    return restored, flags, advisories, auto_fixes


def audit(packet, answer, assignment, sources):
    restored, flags, _advisories, _auto_fixes = audit_with_meta(packet, answer, assignment, sources)
    return restored, flags


BATCH_RULE = (
    'Write _out.txt: @batch <tok>, @ID + newline + 1 line (or @hold ID + newline + reason), @end '
    '(escape leading @ as @@). Keep tags/vars/ruby/【...】 brackets & each [[G_...]] mask on its exact source line ID; '
    'no <br>/breaks. '
    'PERSONA: Match speakers (tone, calls_yuuki, self_ref_style: third_person_name never uses I/my, Avoid rules). '
    'Run step _out.txt until rem=0.'
)
SAFE_NAME = re.compile(r"(?:[0-9]{7}|(?:love|shiori|gacha|movie)_[0-9]+|[0-9a-f]{24})")
COLLECTED_EPISODES_FILE = ".collected_episodes.json"
_SEGMENT_ID_RE = re.compile(r"^[aw][0-9]{2,}$")
_SEG_OUT_RE = re.compile(r"^_out_[aw][0-9]{2,}\.(?:txt|json)$")
_SEG_SEEN_RE = re.compile(r"^\.worker_seen_[aw][0-9]{2,}\.json$")
_SEEN_CTX = ".worker_seen.json"
_SPEAKER_STALE_STEPS = 12
_MAX_INLINE_SELF_HEAL = 12
_WINDOW_MAX_LINES = 350
_WINDOW_MAX_CHARS = 14000
_WINDOW_TAIL_MAX_LINES = 480
_WINDOW_TAIL_MAX_CHARS = 20000
_WINDOW_BOX_OVERFLOW_MAX = 15


def _ordinary(path, directory=False):
    info = path.lstat()
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode)):
        raise ValueError(f"unsafe job entry: {path.name}")


def read_collected_episode_ids(root, *, valid_ids=None):
    """Read host-written .collected_episodes.json convergence ledger fail-closed."""
    path = Path(root) / COLLECTED_EPISODES_FILE
    if not path.exists():
        return set()
    _ordinary(path)
    doc = read(path)
    if (not isinstance(doc, dict) or not set(doc) <= {"version", "collected_ids"}
            or "collected_ids" not in doc):
        raise ValueError(f"invalid {COLLECTED_EPISODES_FILE}")
    if "version" in doc and (type(doc["version"]) is not int or doc["version"] != 1):
        raise ValueError(f"unsupported {COLLECTED_EPISODES_FILE} version")
    raw = doc["collected_ids"]
    if not isinstance(raw, list) or any(type(x) is not str or not x for x in raw):
        raise ValueError(f"invalid {COLLECTED_EPISODES_FILE}: collected_ids must be strings")
    ids = set(raw)
    if len(ids) != len(raw):
        raise ValueError(f"duplicate IDs in {COLLECTED_EPISODES_FILE}")
    if valid_ids is not None:
        unknown = sorted(ids - set(valid_ids))
        if unknown:
            raise ValueError(f"unknown IDs in {COLLECTED_EPISODES_FILE}: {', '.join(unknown[:5])}")
    return ids


def _resolve_segment_ids(job, segment):
    if segment is None:
        return None, list(job["ids"])
    seg = str(segment).strip()
    if not _SEGMENT_ID_RE.fullmatch(seg):
        raise ValueError(f"invalid segment ID: {segment!r}")
    mapping_key = "agent_groups" if seg.startswith("a") else "segments"
    seg_map = job.get(mapping_key)
    if not isinstance(seg_map, dict) or seg not in seg_map:
        raise ValueError(f"unknown segment ID: {seg!r}")
    return seg, list(seg_map[seg])


def _validate_partition_map(job_ids, mapping, key_pattern, label):
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError(f"invalid assignment {label}")
    seen_ids = set()
    id_set = set(job_ids)
    for seg_key, seg_ids in mapping.items():
        if (not isinstance(seg_key, str) or not key_pattern.fullmatch(seg_key)
                or not isinstance(seg_ids, list) or not seg_ids
                or any(not isinstance(sid, str) or sid not in id_set for sid in seg_ids)
                or len(set(seg_ids)) != len(seg_ids)
                or seen_ids & set(seg_ids)):
            raise ValueError(f"invalid {label} mapping: {seg_key!r}")
        seen_ids.update(seg_ids)


def check_job_hygiene(root, *, allowed=None, expected=None):
    """Allow only transport files. The host supplies its own binding and name set."""
    _ordinary(root, True)
    for item in root.iterdir():
        if item.name in {"packets", "results"}:
            _ordinary(item, True)
        elif (item.name in {"PROMPT.txt", "AGENTS.md", "worker.py", "_out.txt", "_out.json",
                            "ASSIGNMENT.json", COLLECTED_EPISODES_FILE}
              or _SEG_OUT_RE.fullmatch(item.name)):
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
        if "segments" in job:
            _validate_partition_map(ids, job["segments"], re.compile(r"^w[0-9]{2,}$"), "segments")
        if "agent_groups" in job:
            _validate_partition_map(ids, job["agent_groups"], re.compile(r"^a[0-9]{2,}$"), "agent_groups")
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
        if (root / "AGENTS.md").exists():
            paths.add("AGENTS.md")
        if not isinstance(job.get("hashes"), dict) or job["hashes"].keys() != paths:
            raise ValueError("incomplete job hashes")
        for name in paths:
            path = root / name
            _ordinary(path)
            if path.stat().st_size > LIMIT or digest(path.read_bytes()) != job["hashes"][name]:
                raise ValueError(f"changed job file: {name}")
    elif expected or allowed is None or (root / "worker.py").exists() or (root / "AGENTS.md").exists():
        raise ValueError("missing assignment")
    for folder in ("packets", "results"):
        directory = root / folder
        if directory.exists():
            for entry in directory.iterdir():
                _ordinary(entry)
                if folder == "results" and (entry.name == _SEEN_CTX or _SEG_SEEN_RE.fullmatch(entry.name)):
                    continue
                name = entry.name.removeprefix(".ckpt_") if folder == "results" else entry.name
                if folder == "results" and name.endswith(".txt"):
                    name = name[:-4] + ".json"
                if name not in allowed:
                    raise ValueError(f"unexpected {folder} entry: {entry.name}")
    return job


def _checkpoint_parts(state, lines, *, revalidate=False):
    saved, held = state.get("t"), state.get("hold")
    isolated, hints = state.get("isolated", {}), state.get("hints", {})
    box_staged = state.get("box_staged", {})
    if not all(isinstance(part, dict) for part in (saved, held, isolated, hints, box_staged)):
        raise ValueError("invalid checkpoint")
    done = saved.keys() | held.keys() | isolated.keys()
    if (len(done) != len(saved) + len(held) + len(isolated)
            or (lines is not None and not (done | hints.keys() | box_staged.keys()) <= lines.keys())
            or (done & box_staged.keys())
            or any(not isinstance(v, str) for v in hints.values())
            or any(not isinstance(v, str) for v in box_staged.values())
            or (not revalidate and any(not isinstance(v, str) for part in (saved, held) for v in part.values()))
            or any(not isinstance(v, dict) or not isinstance(v.get("reason"), str)
                   or not isinstance(v.get("candidate"), str) for v in isolated.values())):
        raise ValueError("inconsistent checkpoint")
    return saved, held, isolated, done


def checkpoint_details(path, expected, total, *, lines=None):
    if not expected or not path.exists():
        return {}, {}, {}, False
    progress = read(path)
    if progress.get("job") != expected:
        return {}, {}, {}, False
    return checkpoint_progress(progress, total, lines=lines)


def checkpoint_progress(progress, total, *, lines=None):
    saved, holds, isolated, done = _checkpoint_parts(progress, lines)
    if len(done) > total:
        raise ValueError("oversized checkpoint")
    return saved, holds, isolated, len(done) == total


def checkpoint_status(path, expected, total):
    _, holds, _, finished = checkpoint_details(path, expected, total)
    return holds, finished


def _emit(*row):
    print(encode(row).decode())


def _seen_file(results: Path, segment: str | None = None) -> Path:
    return results / (f".worker_seen_{segment}.json" if segment else _SEEN_CTX)


def _load_seen(results: Path, key: str, *, reset: bool = False, segment: str | None = None) -> dict:
    path = _seen_file(results, segment)
    empty = {"job": key, "speakers": [], "spk_step": {}, "tok": [], "terms": [], "episode": None, "step": 0}
    if not path.exists():
        return empty
    data = read(path)
    if data.get("job") != key:
        return empty
    for name in ("speakers", "tok", "terms"):
        if not isinstance(data.get(name), list) or not all(isinstance(v, str) for v in data[name]):
            raise ValueError(f"invalid seen {name}")
    data.setdefault("episode", None)
    data.setdefault("step", data.get("batch_count", 0))
    steps = data.setdefault("spk_step", dict.fromkeys(data["speakers"], data["step"]))
    if (not isinstance(steps, dict) or any(type(v) is not int or v < 0
            for v in (data["step"], data.get("batch_count", 0), *steps.values()))):
        raise ValueError("invalid seen step counters")
    return empty if reset else data


def _save_seen(results: Path, seen: dict, *, segment: str | None = None) -> None:
    try:
        save(_seen_file(results, segment), seen)
    except (ValueError, OSError):
        pass


def _print_window(sid, family, packet, keys, previous, token, counts, first, state, *,
                  seen=None, retry_ctx=None):
    _emit("batch", token, sid, family, len(keys), counts)
    if packet.get("repair_family") == "movie":
        _emit("rule", "Concise subtitles. Preserve repetitions and vocalizations. Never infer speakers.")
    if first:
        _emit("rule", BATCH_RULE)
    opening = not state.get("last") or state["last"].get("batch") == "seed"
    if opening and packet.get("arc_overview") and packet["arc_overview"][0]["id"] == sid:
        _emit("arc", packet["arc_overview"])
    if opening and packet.get("meta"):
        _emit("meta", packet["meta"])
    lines = packet["lines"]
    window = [lines[key] for key in keys]
    win_speakers = sorted({str(line["speaker"]) for line in window if "speaker" in line})
    all_spk_meta = packet.get("speakers", {})
    if seen is not None:
        ep_changed = seen.get("episode") not in (None, sid)
        step = int(seen.get("step", 0)) + 1
        spk_step = seen.setdefault("spk_step", {})
        # Token-efficient per-speaker staleness refresh: emit full ~600B profile only on first
        # appearance or when stale (>= _SPEAKER_STALE_STEPS), never wiping recently-seen cast.
        speakers = [
            k for k in win_speakers
            if k not in spk_step or (step - int(spk_step[k])) >= _SPEAKER_STALE_STEPS
        ]
        # On episode boundary, emit a tiny ~15B pin reminder ONLY for recently-seen third_person_name speakers.
        spk_pins = {}
        if ep_changed:
            for k in win_speakers:
                if k not in speakers:
                    prof = all_spk_meta.get(k)
                    if isinstance(prof, dict) and prof.get("self_ref_style") == "third_person_name":
                        spk_pins[k] = f"{prof.get('en', k)} (3rd-person, no I/my)"
        seen["episode"] = sid
        seen["step"] = step
    else:
        speakers = win_speakers
        spk_pins = {}
    seen_tok = set(seen["tok"]) if seen is not None else set()
    seen_terms = set(seen["terms"]) if seen is not None else set()
    tokens = sorted({tok for line in window for tok in MASK.findall(line["text"])} - seen_tok)
    terms = sorted({tid for line in window for tid in line.get("terms", ())} - seen_terms)
    if speakers:
        emitted = {k: all_spk_meta[k] for k in speakers if k in all_spk_meta}
        if emitted:
            _emit("speakers", emitted)
        if seen is not None:
            for k in speakers:
                seen["spk_step"][k] = seen["step"]
            seen["speakers"] = sorted(set(seen["speakers"]) | set(speakers))
    if spk_pins:
        _emit("spk_pin", spk_pins)
    if tokens:
        _emit("tok", {k: packet["tokens"][k] for k in tokens if k in packet.get("tokens", {})})
        if seen is not None:
            seen["tok"] = sorted(seen_tok | set(tokens))
    if terms:
        _emit("terms", [[*packet["terms"][k], packet.get("term_rules", {}).get(k, {}).get("avoid", [])]
                        for k in terms if k in packet.get("terms", {})])
        if seen is not None:
            seen["terms"] = sorted(seen_terms | set(terms))
    if retry_ctx:
        _emit("ctx", retry_ctx)
    elif previous:
        _emit("prev", previous)
    for key in keys:
        line = lines[key]
        view = {}
        role = line.get("role")
        if role and role != "dialogue":
            view["role"] = role
        if "box" in line:
            view["box"] = line["box"]
        if "speaker" in line:
            view["spk"] = line["speaker"]
        elif "who" in line:
            view["who"] = line["who"]
        for opt in ("unconfirmed", "self"):
            if opt in line:
                view[opt] = line[opt]
        view["text"] = line["text"]
        if key in state.get("hints", {}):
            view["hint"] = state["hints"][key]
        _emit(key, view)


def _window(lines, pending):
    # Smart tail-absorption: if the entire remaining episode fits within the relaxed tail cap,
    # finish it in 1 turn instead of leaving a tiny stub turn.
    if len(pending) <= _WINDOW_TAIL_MAX_LINES:
        total_chars = sum(len(lines[k]["text"]) for k in pending)
        if total_chars <= _WINDOW_TAIL_MAX_CHARS:
            return list(pending)
    keys, chars = [], 0
    for idx, key in enumerate(pending):
        size = len(lines[key]["text"])
        if keys and (len(keys) >= _WINDOW_MAX_LINES or chars + size > _WINDOW_MAX_CHARS):
            # Finish the active dialogue box so a box is never split across turns.
            last_box = lines[keys[-1]].get("box")
            if last_box is not None:
                extra = 0
                for tail_key in pending[idx:]:
                    if lines[tail_key].get("box") != last_box:
                        break
                    if extra >= _WINDOW_BOX_OVERFLOW_MAX:
                        # Defer the entire box or explicitly refuse an indivisible oversized box.
                        while keys and lines[keys[-1]].get("box") == last_box:
                            keys.pop()
                        if not keys:
                            raise ValueError(f"box {last_box} exceeds the atomic window")
                        break
                    keys.append(tail_key)
                    extra += 1
            break
        keys.append(key)
        chars += size
    return keys


_SOFT_FIRST_PERSON_RE = re.compile(r"\b(?:I'm|I've|I'll|I'd|myself|mine|my|me|I)(?![\w'\u2019-])")
_JP_FIRST_PERSON_SRC = re.compile(r"私|わたし|あたし|アタシ|僕|ぼく|ボク|俺|おれ|オレ|うち|ウチ|自分|我")
_PAREN_JP_RE = re.compile(r"[（(]([^()（）]+)[)）]")


def _kana_fold(text):
    return "".join(chr(ord(c) - 0x60) if "\u30a1" <= c <= "\u30f6" else c for c in text)


def _third_person_profile(packet, line):
    """Resolve a third-person speaker by ID, or by an unambiguous kana-folded `who` alias."""
    speakers = packet.get("speakers", {})
    if line.get("speaker") is not None:
        prof = speakers.get(str(line["speaker"]))
        return prof if isinstance(prof, dict) and prof.get("self_ref_style") == "third_person_name" else None
    who = _kana_fold(str(line.get("who") or "").strip())
    if not who:
        return None
    hits = [p for p in speakers.values()
            if isinstance(p, dict) and p.get("self_ref_style") == "third_person_name"
            and any(_kana_fold(j) == who for j in p.get("first_person_jp", ()))]
    return hits[0] if len(hits) == 1 else None


def _address_terms(packet):
    """Term IDs whose JP surface is a speaker's form of address for Yuuki (calls_yuuki)."""
    forms = set()
    for prof in packet.get("speakers", {}).values():
        if isinstance(prof, dict):
            for inner in _PAREN_JP_RE.findall(str(prof.get("calls_yuuki") or "")):
                forms.update(f.strip() for f in inner.split("/") if f.strip())
    out = {}
    for tid, pair in packet.get("terms", {}).items():
        if isinstance(pair, list) and len(pair) == 2 and pair[0] in forms:
            en = str(pair[1]).split(" / ")[0].strip()
            if en and en.casefold() != "you":
                out[tid] = (pair[0], en)
    return out


def _soft_checks(packet, valid, prior, retried):
    """Advisory one-shot retry triggers. A slot already retried once is always accepted."""
    lines = packet["lines"]
    out = {}
    for key, value in valid.items():
        if key in retried:
            continue
        line = lines[key]
        prof = _third_person_profile(packet, line)
        if (prof and line.get("role", "dialogue") in SPOKEN
                and not _JP_FIRST_PERSON_SRC.search(line["text"])
                and _SOFT_FIRST_PERSON_RE.search(_QUOTED_SPAN_RE.sub("", MASK.sub("", value)))):
            name = prof.get("en") or "the speaker"
            out[key] = (f"persona: {name} speaks in third person; refer to self as {name}, not I/me/my "
                        "(resend unchanged only if quoting someone else)")
    address = _address_terms(packet)
    if address:
        merged = {**prior, **valid}
        boxes = {}
        for key, line in lines.items():
            if line.get("box") is not None and line.get("role", "dialogue") in SPOKEN:
                boxes.setdefault(line["box"], []).append(key)
        for box_id, keys in boxes.items():
            if not any(k in valid for k in keys) or not all(k in merged for k in keys):
                continue
            text = " ".join(merged[k] for k in keys).casefold()
            for key in keys:
                if key not in valid or key in retried or key in out:
                    continue
                for tid in lines[key].get("terms", ()):
                    if tid in address and address[tid][1].casefold() not in text:
                        jp, en = address[tid]
                        out[key] = f"address: box #{box_id} drops {en!r} ({jp}); keep the speaker's form of address"
                        break
    return out


def _translate(packet, keys, payload, prior, *, staged=None):
    replies, holds = payload.get("t"), payload.get("hold", {})
    if (set(payload) - {"batch", "t", "hold"} or not isinstance(replies, dict)
            or not isinstance(holds, dict)):
        raise ValueError("expected batch, t and optional hold objects")
    if staged:
        omitted = set(keys) - replies.keys() - holds.keys()
        replies = {k: staged[k] for k in omitted if k in staged} | replies
    overlap = replies.keys() & holds.keys()
    mismatch = set(keys) ^ (replies.keys() | holds.keys())
    if overlap or mismatch:
        raise ValueError("missing, repeated or extra slots: " + ", ".join(sorted(overlap | mismatch)))
    for key, reason in holds.items():
        _check_hold(key, reason)
    valid, isolated = {}, {}

    def isolate(key, reason):
        isolated[key] = {"reason": reason, "candidate": str(replies[key])[:500]}
        print(f"#{key}: {reason}", file=sys.stderr)

    for key in keys:
        if key in holds:
            continue
        try:
            valid[key] = _preview(packet, packet["lines"][key], replies[key])
        except ValueError as exc:
            isolate(key, str(exc))
    for key in sorted(_collapse(packet["lines"], prior | valid) & valid.keys()):
        del valid[key]
        isolate(key, COLLAPSE_REASON)
    return valid, holds, isolated


def _resume_checkpoint(sid, path, state, packet):
    lines = packet["lines"]
    saved, held, isolated, done = _checkpoint_parts(state, lines, revalidate=True)
    last = state.get("last")
    if (done or "last" in state) and not isinstance(last, dict):
        raise ValueError(f"{sid}: invalid checkpoint")
    try:
        for key, reason in held.items():
            _check_hold(key, reason)
    except ValueError as exc:
        raise ValueError(f"{sid}: invalid checkpoint") from exc

    # Moving a slot to isolation preserves the completed slot set.
    before = len(saved)
    for key, value in list(saved.items()):
        try:
            _preview(packet, lines[key], value)
        except ValueError as exc:
            isolated[key] = {"reason": f"invalid cached value: {exc}", "candidate": str(value)[:500]}
            del saved[key]
    for key in sorted(_collapse(lines, saved)):
        isolated[key] = {"reason": COLLAPSE_REASON, "candidate": saved.pop(key)[:500]}
    if len(saved) != before:
        state["isolated"] = isolated
        save(path, state)
    return saved, held, isolated, done


def _speaker_label(packet, line_obj):
    spk_map = packet.get("speakers", {})
    if "speaker" in line_obj:
        prof = spk_map.get(str(line_obj["speaker"]))
        if isinstance(prof, dict) and prof.get("en"):
            return prof["en"]
    return line_obj.get("who", "")


def _build_retry_ctx(packet, state, slots, *, radius=2, max_items=24):
    """Build compact read-only surrounding lines around each disjoint retry cluster."""
    order = list(packet["lines"])
    pos = {k: i for i, k in enumerate(order)}
    slot_set = set(slots)
    indices = sorted(pos[k] for k in slots if k in pos)
    if not indices:
        return []
    clusters = []
    for idx in indices:
        if clusters and idx - clusters[-1][1] <= 3:
            clusters[-1][1] = idx
        else:
            clusters.append([idx, idx])
    tokens = packet.get("tokens", {})
    saved = state.get("t", {})
    seen_ctx = set()
    ctx = []
    for start, end in clusters:
        lo = max(0, start - radius)
        hi = min(len(order) - 1, end + radius)
        for i in range(lo, hi + 1):
            k = order[i]
            if k in slot_set or k in seen_ctx:
                continue
            seen_ctx.add(k)
            line_obj = packet["lines"][k]
            if k in saved:
                text = MASK.sub(lambda m: tokens.get(m[0], m[0]), saved[k])
                kind = "saved"
            else:
                text = line_obj["text"]
                kind = "src"
            ctx.append([k, _speaker_label(packet, line_obj), text, kind])
            if len(ctx) >= max_items:
                return ctx
    return ctx


def _box_mask_drop_warnings(sid, packet, saved, *, limit=30):
    """Detect dialogue/narration boxes where a non-self [[G_...]] mask disappeared completely."""
    lines = packet["lines"]
    by_box = {}
    for k, line in lines.items():
        if k not in saved:
            continue
        box_id = line.get("box")
        if box_id is not None and line.get("role", "dialogue") in SPOKEN:
            by_box.setdefault(box_id, []).append(k)
    warnings = []
    for box_id, box_keys in by_box.items():
        non_self_src = set()
        dst_masks = set()
        for k in box_keys:
            line = lines[k]
            self_set = set(line.get("self", ()))
            for tok in MASK.findall(line["text"]):
                if tok not in self_set:
                    non_self_src.add(tok)
            dst_masks.update(MASK.findall(saved[k]))
        dropped = sorted(non_self_src - dst_masks)
        if dropped:
            warnings.append(("qa", sid, {"box": box_id, "slots": box_keys, "dropped_masks": dropped}))
            if len(warnings) >= limit:
                break
    return warnings


def run_worker(root, payload=None, *, first=True, full_context=False, segment=None, _job=None):
    job = _job if _job is not None else check_job_hygiene(root)
    seg, active_ids = _resolve_segment_ids(job, segment)
    collected_ids = read_collected_episode_ids(root, valid_ids=job["ids"])
    key = digest(encode(job))
    results = root / "results"
    results.mkdir(exist_ok=True)
    seen = _load_seen(results, key, reset=(first and payload is None) or full_context, segment=seg)
    counts = {"saved": 0, "held": 0, "isolated": 0, "rem": 0}
    collected_lines = 0
    current = None
    seen_receipts = set()
    unresolved = []
    qa_warnings = []
    for sid in active_ids:
        packet = read(root / "packets" / (sid + ".json"))
        lines = packet["lines"]
        if sid in collected_ids:
            collected_lines += len(lines)
            continue
        path = results / f".ckpt_{sid}.json"
        state = read(path) if path.exists() else {}
        if state.get("job") != key:
            state = {"job": key, "t": {}, "hold": {}}
        saved, held, isolated, done = _resume_checkpoint(sid, path, state, packet)
        last = state.get("last")
        if isinstance(last, dict) and last.get("batch") != "seed":
            if not isinstance(last.get("batch"), str) or not isinstance(last.get("sha"), str):
                raise ValueError(f"{sid}: invalid checkpoint")
            seen_receipts.add((last["batch"], last["sha"]))
        counts["saved"] += len(saved)
        counts["held"] += len(held)
        counts["isolated"] += len(isolated)
        if isolated:
            unresolved.append(("isolated", sid, {k: v["reason"] for k, v in isolated.items()}))
        if held:
            unresolved.append(("held", sid, held))
        counts["rem"] += len(lines) - len(done)
        if len(saved) == len(lines):
            # Recover a crash between the checkpoint and result writes.
            result = results / (sid + ".json")
            answer = {"version": 4, "lines": saved}
            if result.exists():
                if read(result) != answer:
                    raise ValueError(f"{sid}: existing reply conflicts with checkpoint")
            else:
                save(result, answer)
            if len(qa_warnings) < 30:
                qa_warnings.extend(_box_mask_drop_warnings(sid, packet, saved, limit=30 - len(qa_warnings)))
        elif len(done) < len(lines) and current is None:
            pending = [k for k in lines if k not in done]
            # Prioritize inline self-heal retry slots first while context is hot.
            retry_hints = [k for k in pending if k in state.get("retried", [])]
            is_retry = bool(retry_hints)
            slots = retry_hints if is_retry else _window(lines, pending)
            token = digest(encode([key, sid, slots]))[:8]
            current = sid, packet, path, state, slots, token, is_retry

    if collected_lines:
        counts["collected"] = collected_lines

    if payload is not None:
        receipt = {"batch": payload.get("batch"), "sha": digest(encode(payload))}
        if not isinstance(receipt["batch"], str):
            raise ValueError("stale or conflicting batch")
        if (receipt["batch"], receipt["sha"]) in seen_receipts:
            _emit("ok", {"replay": True})
        else:
            if not current or receipt["batch"] != current[5]:
                raise ValueError("stale or conflicting batch")
            sid, packet, path, state, slots, token, _is_retry = current
            valid, holds, isolated = _translate(packet, slots, payload, state["t"],
                                                staged=state.get("box_staged") if _is_retry else None)
            # 1-pass box-atomic inline self-heal: if 1.._MAX_INLINE_SELF_HEAL slots fail for the
            # first time, hold sibling slots of any failed dialogue box back from state["t"] for
            # one coherent whole-box retry before falling back to per-slot partial save + isolation.
            prior_retried = set(state.get("retried", []))
            # Advisory persona/address checks: one retry, never permanent isolation.
            soft = {}
            for k, reason in _soft_checks(packet, valid, state["t"], prior_retried).items():
                soft[k] = {"reason": reason, "candidate": str(valid.pop(k))[:500]}
                print(f"#{k}: {reason}", file=sys.stderr)
            retryable = (
                {k: v for k, v in isolated.items() if k not in prior_retried}
                if 1 <= len(isolated) <= _MAX_INLINE_SELF_HEAL
                else {}
            )
            permanent_isolated = {k: v for k, v in isolated.items() if k not in retryable}
            retryable.update(soft)
            box_staged = state.setdefault("box_staged", {})
            for k in sorted(permanent_isolated.keys() & box_staged.keys() & prior_retried):
                try:
                    candidate = _preview(packet, packet["lines"][k], box_staged[k])
                except ValueError:
                    continue
                if k not in _collapse(packet["lines"], state["t"] | valid | {k: candidate}):
                    valid[k] = candidate
                    del permanent_isolated[k]
            box_siblings = {}
            if retryable and not packet.get("repair_family"):
                pkt_lines = packet["lines"]
                failed_by_box = {}
                for fk in retryable:
                    b_id = pkt_lines[fk].get("box")
                    if b_id is not None and pkt_lines[fk].get("role", "dialogue") in SPOKEN:
                        failed_by_box.setdefault(b_id, []).append(fk)
                if failed_by_box:
                    for vk in list(valid.keys()):
                        b_id = pkt_lines[vk].get("box")
                        if b_id in failed_by_box and vk not in prior_retried:
                            box_siblings[vk] = (b_id, valid.pop(vk), failed_by_box[b_id])
            state["t"].update(valid)
            state["hold"].update(holds)
            state.setdefault("isolated", {}).update(permanent_isolated)
            hints = state.setdefault("hints", {})
            for k in valid.keys() | holds.keys() | permanent_isolated.keys():
                hints.pop(k, None)
                box_staged.pop(k, None)
            if retryable or box_siblings:
                for k, info in retryable.items():
                    hints[k] = info["reason"][:240]
                for k, (b_id, val, failed_list) in box_siblings.items():
                    box_staged[k] = val
                    fl = ", ".join(f"#{fk}" for fk in failed_list[:4])
                    hints[k] = f"re-translate coherently as part of box #{b_id} with failed slot(s) {fl}"[:240]
                state["retried"] = sorted(prior_retried | retryable.keys() | box_siblings.keys())
            if not box_staged:
                state.pop("box_staged", None)
            state["last"] = receipt
            save(path, state)
            remaining_after = counts["rem"] - (len(valid) + len(holds) + len(permanent_isolated))
            retry_total = len(retryable) + len(box_siblings)
            _emit("ok", {
                "confirmed": len(valid),
                "held": len(holds),
                "isolated": len(permanent_isolated),
                **({"retry": retry_total} if retry_total else {}),
                **({"box_retry_siblings": len(box_siblings)} if box_siblings else {}),
                "next_printed": remaining_after > 0,
            })
            return run_worker(root, first=False, full_context=full_context, segment=seg, _job=job)
    print(" ".join(f"{k}={v}" for k, v in counts.items()), file=sys.stderr)
    if current:
        sid, packet, path, state, slots, token, is_retry = current
        order = list(packet["lines"])
        retry_ctx = _build_retry_ctx(packet, state, slots) if is_retry and not packet.get("repair_family") else None
        prior = [k for k in order[:order.index(slots[0])] if k in state["t"]][-3:] if not retry_ctx and not packet.get("repair_family") else []
        previous = [[_speaker_label(packet, packet["lines"][k]),
                     MASK.sub(lambda m: packet["tokens"][m[0]], state["t"][k])] for k in prior]
        _print_window(sid, packet.get("repair_family", job["family"]), packet, slots, previous, token, counts,
                      first and payload is None, state, seen=None if full_context else seen,
                      retry_ctx=retry_ctx)
        if not full_context:
            _save_seen(results, seen, segment=seg)
    else:
        for row in unresolved:
            _emit(*row)
        for row in qa_warnings:
            _emit(*row)
        status = ("Needs clarification" if counts["held"] else
                  "Completed with isolations" if counts["isolated"] else "Ready for collection")
        _emit("status", status, counts)


def main():
    root = Path(__file__).absolute().parent
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raw_args = list(sys.argv[1:])
    full_context = False
    segment = None
    args = []
    i = 0
    while i < len(raw_args):
        tok = raw_args[i]
        if tok == "--full":
            full_context = True
            i += 1
        elif tok == "--segment":
            if i + 1 >= len(raw_args):
                raise ValueError("--segment requires a segment/group ID (e.g. a01 or w01)")
            segment = raw_args[i + 1]
            i += 2
        elif tok.startswith("--segment="):
            segment = tok.split("=", 1)[1]
            i += 1
        else:
            args.append(tok)
            i += 1
    if args == ["batch"]:
        run_worker(root, full_context=full_context, segment=segment)
    elif len(args) == 2 and args[0] == "step" and (
        args[1] in ("_out.txt", "_out.json", "-") or _SEG_OUT_RE.fullmatch(args[1])
    ):
        path = root / args[1]
        payload = read_reply(path) if args[1] != "-" else decode_reply(sys.stdin.buffer.read(LIMIT + 1))
        run_worker(root, payload, full_context=full_context, segment=segment)
        if args[1] != "-":
            path.unlink(missing_ok=True)
    else:
        raise ValueError(
            "use worker.py batch [--segment aXX|wXX] [--full] | "
            "step <_out.txt|_out.json|_out_aXX.txt|_out_wXX.txt|-> [--segment aXX|wXX] [--full]"
        )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(5)
