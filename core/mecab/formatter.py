#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mecab.formatter — Tag-safe splitting, CSV reading extraction, okurigana stripping,
and clean-room MIT Hiragana / Katakana / Hepburn Romaji / Wakati formatting (DEC-26).

Invariants:
- Never invokes TagMasker.mask() and never passes __M_<n>__ markers into MeCab.
- Always splits explicit EOLs (\r\n|\r|\n), never str.splitlines().
- Unconditionally guarantees "".join(t.surface for t in result.tokens) == original_text == result.clean_text.
"""
from __future__ import annotations

import csv
import re
import unicodedata
from dataclasses import replace
from typing import Callable, List, Optional, Sequence, Tuple

from core.mecab.config import MecabResult, MecabToken, READING_TARGETS
from core.ngui_tags import TagMasker

MAX_CHUNK_BYTES = 16384

# Derive protected NGUI/placeholder regex directly from live TagMasker.TOKEN_REGEX,
# widening only [rub:...] to allow empty [rub:]...[/rub] spans as well.
_BASE_PATTERN = TagMasker.TOKEN_REGEX.pattern
_WIDENED_PATTERN = _BASE_PATTERN.replace(r"\[rub:[^\]]+\]", r"\[rub:[^\]]*\]", 1)
if _WIDENED_PATTERN == _BASE_PATTERN:
    raise RuntimeError("TagMasker.TOKEN_REGEX no longer contains expected [rub:[^\\]]+] segment.")

_PROTECTED_TOKEN_RE = re.compile(_WIDENED_PATTERN, re.IGNORECASE | re.DOTALL)
_EOL_RE = re.compile(r"\r\n|\r|\n")

# BMP CJK Unified Ideographs + Ext A + Compatibility + SMP Ext B–F & Compat Supplement
_KANJI_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff\U00020000-\U0002fa1f]")

_KANA_RE = re.compile(r"[\u3041-\u3096\u3099\u309a\u309d-\u309f\u30a1-\u30fa\u30fc-\u30ff\uff66-\uff9f]")
_JAPANESE_RE = re.compile(rf"(?:{_KANJI_RE.pattern}|{_KANA_RE.pattern}|[々〇])+")
_DAKUTEN_MARKS = frozenset(("\u3099", "\u309a", "\uff9e", "\uff9f"))
_CHUNK_BREAK_CHARS = frozenset(("。", "！", "？", "、", ".", ","))

# Clean-room MIT Hepburn romanization tables (normalized Hiragana -> ASCII Hepburn)
_HEPBURN_DIGRAPHS = {
    "きゃ": "kya", "きゅ": "kyu", "きょ": "kyo",
    "しゃ": "sha", "しゅ": "shu", "しょ": "sho", "しぇ": "she",
    "ちゃ": "cha", "ちゅ": "chu", "ちょ": "cho", "ちぇ": "che",
    "にゃ": "nya", "にゅ": "nyu", "にょ": "nyo",
    "ひゃ": "hya", "ひゅ": "hyu", "ひょ": "hyo",
    "みゃ": "mya", "みゅ": "myu", "みょ": "myo",
    "りゃ": "rya", "りゅ": "ryu", "りょ": "ryo",
    "ぎゃ": "gya", "ぎゅ": "gyu", "ぎょ": "gyo",
    "じゃ": "ja",  "じゅ": "ju",  "じょ": "jo",  "じぇ": "je",
    "ぢゃ": "ja",  "ぢゅ": "ju",  "ぢょ": "jo",
    "びゃ": "bya", "びゅ": "byu", "びょ": "byo",
    "ぴゃ": "pya", "ぴゅ": "pyu", "ぴょ": "pyo",
    "ふぁ": "fa",  "ふぃ": "fi",  "ふぇ": "fe",  "ふぉ": "fo", "ふゅ": "fyu",
    "てぃ": "ti",  "でぃ": "di",  "とぅ": "tu",  "どぅ": "du",
    "てゅ": "tyu", "でゅ": "dyu",
    "うぃ": "wi",  "うぇ": "we",  "うぉ": "wo",
    "ゔぁ": "va",  "ゔぃ": "vi",  "ゔぇ": "ve",  "ゔぉ": "vo", "ゔゅ": "vyu",
    "つぁ": "tsa", "つぃ": "tsi", "つぇ": "tse", "つぉ": "tso",
    "くぁ": "kwa", "くぃ": "kwi", "くぇ": "kwe", "くぉ": "kwo",
    "ぐぁ": "gwa",
}

_HEPBURN_MONOGRAPHS = {
    "あ": "a",  "い": "i",  "う": "u",  "え": "e",  "お": "o",
    "か": "ka", "き": "ki", "く": "ku", "け": "ke", "こ": "ko",
    "さ": "sa", "し": "shi", "す": "su", "せ": "se", "そ": "so",
    "た": "ta", "ち": "chi", "つ": "tsu", "て": "te", "と": "to",
    "な": "na", "に": "ni", "ぬ": "nu", "ね": "ne", "の": "no",
    "は": "ha", "ひ": "hi", "ふ": "fu", "へ": "he", "ほ": "ho",
    "ま": "ma", "み": "mi", "む": "mu", "め": "me", "も": "mo",
    "や": "ya",             "ゆ": "yu",             "よ": "yo",
    "ら": "ra", "り": "ri", "る": "ru", "れ": "re", "ろ": "ro",
    "わ": "wa", "ゐ": "wi",             "ゑ": "we", "を": "wo",
    "が": "ga", "ぎ": "gi", "ぐ": "gu", "げ": "ge", "ご": "go",
    "ざ": "za", "じ": "ji", "ず": "zu", "ぜ": "ze", "ぞ": "zo",
    "だ": "da", "ぢ": "ji", "づ": "zu", "で": "de", "ど": "do",
    "ば": "ba", "び": "bi", "ぶ": "bu", "べ": "be", "ぼ": "bo",
    "ぱ": "pa", "ぴ": "pi", "ぷ": "pu", "ぺ": "pe", "ぽ": "po",
    "ゔ": "vu",
    "ぁ": "a",  "ぃ": "i",  "ぅ": "u",  "ぇ": "e",  "ぉ": "o",
    "ゃ": "ya", "ゅ": "yu", "ょ": "yo", "ゎ": "wa",
    "ゕ": "ka", "ゖ": "ke", "ヵ": "ka", "ヶ": "ke",
}

_ASCII_VOWELS = frozenset(("a", "e", "i", "o", "u"))
_ASCII_CONSONANTS = frozenset("bcdfghjklmnpqrstvwxyz")


def _is_ws_or_ctrl(ch: str) -> bool:
    return ch.isspace() or ord(ch) < 0x20 or ch in ("\u200b", "\ufeff")


def _split_line_ws_and_plain(segment: str, out: List[Tuple[str, str]]) -> None:
    """Split a single-line plain segment into verbatim whitespace/control runs and plain runs."""
    if not segment:
        return
    n = len(segment)
    i = 0
    while i < n:
        ws = _is_ws_or_ctrl(segment[i])
        j = i + 1
        while j < n and _is_ws_or_ctrl(segment[j]) == ws:
            j += 1
        out.append(("whitespace" if ws else "plain", segment[i:j]))
        i = j


def _emit_with_eol_split(chunk: str, kind: str, out: List[Tuple[str, str]]) -> None:
    """Split chunk on explicit \\r\\n|\\r|\\n so zero tokens ever embed CR or LF."""
    if not chunk:
        return
    pos = 0
    for m in _EOL_RE.finditer(chunk):
        if m.start() > pos:
            part = chunk[pos : m.start()]
            if kind == "plain":
                _split_line_ws_and_plain(part, out)
            else:
                out.append((kind, part))
        out.append(("newline", m.group(0)))
        pos = m.end()
    if pos < len(chunk):
        tail = chunk[pos:]
        if kind == "plain":
            _split_line_ws_and_plain(tail, out)
        else:
            out.append((kind, tail))


def split_protected_spans(text: str) -> List[Tuple[str, str]]:
    """Split text into tagged ('newline' | 'protected' | 'whitespace' | 'plain') spans.

    Preserves exact character concatenation: ''.join(s for _, s in spans) == text.
    """
    if not text:
        return []
    out: List[Tuple[str, str]] = []
    pos = 0
    for m in _PROTECTED_TOKEN_RE.finditer(text):
        if m.start() > pos:
            _emit_with_eol_split(text[pos : m.start()], "plain", out)
        matched = m.group(0)
        if matched in ("\r\n", "\n", "\r"):
            out.append(("newline", matched))
        else:
            _emit_with_eol_split(matched, "protected", out)
        pos = m.end()
    if pos < len(text):
        _emit_with_eol_split(text[pos:], "plain", out)
    return out


def split_cp932_encodable(text: str) -> List[Tuple[bool, str]]:
    """Sub-split text into runs of strict CP932-encodable vs non-encodable characters."""
    if not text:
        return []
    try:
        text.encode("cp932", errors="strict")
        return [(True, text)]
    except UnicodeEncodeError:
        pass

    out: List[Tuple[bool, str]] = []
    buf: List[str] = []
    cur_ok: Optional[bool] = None
    for ch in text:
        try:
            ch.encode("cp932", errors="strict")
            ok = True
        except UnicodeEncodeError:
            ok = False
        if cur_ok is None:
            cur_ok = ok
            buf.append(ch)
        elif ok == cur_ok:
            buf.append(ch)
        else:
            out.append((cur_ok, "".join(buf)))
            buf = [ch]
            cur_ok = ok
    if buf and cur_ok is not None:
        out.append((cur_ok, "".join(buf)))
    return out


def chunk_plain_run(
    text: str,
    charset: str = "utf-8",
    max_bytes: int = MAX_CHUNK_BYTES,
) -> List[str]:
    """Chunk a single-line plain run so each chunk encodes to <= max_bytes."""
    if not text:
        return []
    limit = max(64, int(max_bytes))
    try:
        if len(text.encode(charset, errors="strict")) <= limit:
            return [text]
    except Exception:
        if len(text.encode("utf-8", errors="replace")) <= limit:
            return [text]

    chunks: List[str] = []
    start = 0
    n = len(text)
    while start < n:
        byte_acc = 0
        end = start
        last_punct = -1
        while end < n:
            ch = text[end]
            try:
                ch_len = len(ch.encode(charset, errors="strict"))
            except Exception:
                ch_len = len(ch.encode("utf-8", errors="replace"))
            if byte_acc + ch_len > limit and end > start:
                break
            byte_acc += ch_len
            end += 1
            if ch in _CHUNK_BREAK_CHARS:
                last_punct = end
        if end < n and last_punct > start:
            end = last_punct
        chunks.append(text[start:end])
        start = end
    return chunks


def parse_feature_csv(feature_str: str) -> List[str]:
    """Parse MeCab feature CSV with quote awareness and fail-safe split(',') fallback."""
    if not feature_str:
        return []
    try:
        return next(csv.reader([feature_str]))
    except (csv.Error, StopIteration):
        return feature_str.split(",")


def extract_reading_from_features(
    features: Sequence[str],
    *,
    named_kana: Optional[str] = None,
) -> str:
    """Extract inflected kana reading from IPADic / UniDic feature columns.

    Priority:
    1. Explicit named_kana (e.g. fugashi UnidicFeatures26.kana) if non-empty and not '*'.
    2. IPADic (8..10 cols): col[7] (yomi).
    3. UniDic-26 (26 cols): col[17] (inflected kana), fallback col[9] (pron).
    4. UniDic-29 (29 cols): col[20] (inflected kana), fallback col[9] (pron).
    5. UniDic-17 / other >=10 cols: col[9] (pron; NEVER col[6] lForm!).
    """
    if isinstance(named_kana, str):
        nk = named_kana.strip()
        if nk and nk != "*":
            return nk

    cols = list(features or ())
    n = len(cols)
    cand = ""
    if 8 <= n <= 10:
        cand = cols[7] if len(cols) > 7 else ""
    elif n == 26:
        cand = cols[17] if cols[17] and cols[17] != "*" else cols[9]
    elif n == 29:
        cand = cols[20] if cols[20] and cols[20] != "*" else cols[9]
    elif n >= 10:
        cand = cols[9]

    if not isinstance(cand, str):
        return ""
    cand = cand.strip()
    return "" if (not cand or cand == "*") else cand


def align_surface_tokens(
    plain_chunk: str,
    raw_tokens: Sequence[Tuple[str, str]],
) -> List[Tuple[str, str]]:
    """Align backend (surface, reading) rows strictly to plain_chunk; fail closed on mismatch."""
    if not plain_chunk:
        return []
    aligned: List[Tuple[str, str]] = []
    pos = 0
    n = len(plain_chunk)
    for surface, reading in raw_tokens:
        if not surface:
            continue
        if plain_chunk.startswith(surface, pos):
            aligned.append((surface, reading))
            pos += len(surface)
            continue
        j = pos
        while j < n and plain_chunk[j].isspace():
            j += 1
        if j > pos and plain_chunk.startswith(surface, j):
            aligned.append((plain_chunk[pos:j], ""))
            aligned.append((surface, reading))
            pos = j + len(surface)
            continue
        return [(plain_chunk, "")]

    if pos < n:
        tail = plain_chunk[pos:]
        if tail.isspace():
            aligned.append((tail, ""))
        else:
            return [(plain_chunk, "")]
    return aligned


def katakana_to_hiragana(text: str) -> str:
    """Convert full-width Katakana (U+30A1..U+30F6) to Hiragana."""
    if not text:
        return ""
    out: List[str] = []
    for ch in text:
        code = ord(ch)
        if 0x30A1 <= code <= 0x30F6:
            out.append(chr(code - 0x60))
        else:
            out.append(ch)
    return "".join(out)


def hiragana_to_katakana(text: str) -> str:
    """Convert Hiragana (U+3041..U+3096) to Katakana."""
    if not text:
        return ""
    out: List[str] = []
    for ch in text:
        code = ord(ch)
        if 0x3041 <= code <= 0x3096:
            out.append(chr(code + 0x60))
        else:
            out.append(ch)
    return "".join(out)


def _to_hira_units(text: str) -> List[Tuple[int, int, str]]:
    """Build index-tracked (orig_start, orig_end, normalized_hira) units for safe okurigana slicing.

    Groups base + combining/half-width dakuten/handakuten (e.g. 'ｶﾞ' -> (i, i+2, 'が')) so
    slicing the original surface string never splits a combining pair or suffers index skew.
    """
    units: List[Tuple[int, int, str]] = []
    n = len(text)
    i = 0
    while i < n:
        end = i + 2 if (i + 1 < n and text[i + 1] in _DAKUTEN_MARKS) else i + 1
        raw_unit = text[i:end]
        norm_unit = katakana_to_hiragana(unicodedata.normalize("NFKC", raw_unit))
        units.append((i, end, norm_unit))
        i = end
    return units


def kana_to_hepburn(text: str) -> str:
    """Clean-room MIT Hepburn romanizer from Hiragana/Katakana to ASCII Romaji."""
    if not text:
        return ""
    hira = katakana_to_hiragana(unicodedata.normalize("NFKC", text))
    # First tokenize into romanization items so sokuon 'っ' and syllabic 'ん' can peek ahead cleanly.
    items: List[Tuple[str, str]] = []
    i = 0
    n = len(hira)
    while i < n:
        ch = hira[i]
        if ch == "っ":
            items.append(("sokuon", ch))
            i += 1
        elif ch == "ん":
            items.append(("n", ch))
            i += 1
        elif ch == "ー":
            items.append(("long", ch))
            i += 1
        elif i + 1 < n and hira[i : i + 2] in _HEPBURN_DIGRAPHS:
            items.append(("roma", _HEPBURN_DIGRAPHS[hira[i : i + 2]]))
            i += 2
        elif ch in _HEPBURN_MONOGRAPHS:
            items.append(("roma", _HEPBURN_MONOGRAPHS[ch]))
            i += 1
        else:
            items.append(("lit", ch))
            i += 1

    out: List[str] = []
    total = len(items)
    for idx, (kind, val) in enumerate(items):
        if kind == "roma" or kind == "lit":
            out.append(val)
        elif kind == "sokuon":
            nxt_val = items[idx + 1][1] if (idx + 1 < total and items[idx + 1][0] == "roma") else ""
            if nxt_val.startswith("ch"):
                out.append("t")
            elif nxt_val and nxt_val[0] in _ASCII_CONSONANTS:
                out.append(nxt_val[0])
            else:
                out.append("'")
        elif kind == "n":
            nxt_val = items[idx + 1][1] if (idx + 1 < total and items[idx + 1][0] == "roma") else ""
            if nxt_val and (nxt_val[0] in _ASCII_VOWELS or nxt_val[0] == "y"):
                out.append("n'")
            else:
                out.append("n")
        elif kind == "long":
            last_str = out[-1] if out else ""
            if last_str and last_str[-1] in _ASCII_VOWELS:
                out.append(last_str[-1])
            else:
                out.append("-")
    return "".join(out)


def convert_reading(reading: str, target: str) -> str:
    """Convert a kana reading string to the requested reading target."""
    if not reading or target in ("none", "wakati"):
        return ""
    norm = unicodedata.normalize("NFKC", reading)
    if target == "hiragana":
        return katakana_to_hiragana(norm)
    if target == "katakana":
        return hiragana_to_katakana(norm)
    if target == "romaji":
        return kana_to_hepburn(norm)
    return katakana_to_hiragana(norm)


def split_okurigana_token(surface: str, reading: str, reading_target: str) -> List[MecabToken]:
    """Strip matching leading/trailing non-kanji kana conservatively with exact index safety."""
    if not surface:
        return []
    if reading_target in ("none", "wakati"):
        return [MecabToken(surface=surface)]
    if not reading or not _KANJI_RE.search(surface):
        return [MecabToken(surface=surface)]

    s_units = _to_hira_units(surface)
    r_units = _to_hira_units(reading)
    if not s_units or not r_units:
        return [MecabToken(surface=surface)]

    # Strip matching leading non-kanji kana prefixes (e.g. お届け -> お + 届[とど] + け)
    prefix = 0
    while (
        prefix < len(s_units) - 1
        and prefix < len(r_units) - 1
        and s_units[prefix][2] == r_units[prefix][2]
        and not _KANJI_RE.search(surface[s_units[prefix][0] : s_units[prefix][1]])
    ):
        prefix += 1

    # Strip matching trailing non-kanji kana suffixes (e.g. 新しい -> 新[あたら] + しい)
    suffix = 0
    while (
        (len(s_units) - prefix - suffix) > 1
        and (len(r_units) - prefix - suffix) > 1
        and s_units[-1 - suffix][2] == r_units[-1 - suffix][2]
        and not _KANJI_RE.search(surface[s_units[-1 - suffix][0] : s_units[-1 - suffix][1]])
    ):
        suffix += 1

    stem_start = s_units[prefix][0]
    stem_end = s_units[len(s_units) - suffix - 1][1]
    stem_surface = surface[stem_start:stem_end]
    stem_reading_hira = "".join(u[2] for u in r_units[prefix : len(r_units) - suffix])
    converted = convert_reading(stem_reading_hira, reading_target)

    if not stem_surface or not converted or not _KANJI_RE.search(stem_surface):
        return [MecabToken(surface=surface)]

    tokens: List[MecabToken] = []
    if stem_start > 0:
        tokens.append(MecabToken(surface=surface[:stem_start]))
    tokens.append(MecabToken(surface=stem_surface, reading=converted, has_ruby=True))
    if stem_end < len(surface):
        tokens.append(MecabToken(surface=surface[stem_end:]))
    return tokens


def _format_word(surface: str, reading: str, target: str, scope: str) -> List[MecabToken]:
    if scope != "all_japanese":
        return split_okurigana_token(surface, reading, target)
    if target == "none" or not _JAPANESE_RE.fullmatch(surface):
        return [MecabToken(surface)]
    if not reading or reading == "*":
        # Only kana can supply its own reading. Never guess an unknown kanji.
        reading = surface if all(_KANA_RE.fullmatch(c) for c in surface) else ""
    converted = convert_reading(reading, target)
    return [MecabToken(surface, converted, has_ruby=bool(converted))]


def format_inline_tokens(tokens: Sequence[MecabToken], reading_target: str = "") -> str:
    """Share inline rendering with selection copy, omitting a trailing partial gap."""
    parts: List[str] = []
    for i, tok in enumerate(tokens):
        parts.append(tok.surface)
        if tok.has_ruby and tok.reading and reading_target not in ("none", "wakati"):
            parts.append(f"({tok.reading})")
        if tok.word_break_after and i + 1 < len(tokens):
            parts.append(" ")
    return "".join(parts)


def format_mecab_text(
    text: str,
    tokenize_line_fn: Callable[[str], Sequence[Tuple[str, str]]],
    *,
    reading_target: str = "hiragana",
    wakati: bool = False,
    ruby_scope: str = "kanji_only",
    charset: str = "utf-8",
    backend_used: str = "",
) -> MecabResult:
    """Split, chunk, tokenize, align, strip okurigana, and format text into a MecabResult."""
    original = str(text or "")
    if reading_target == "wakati":
        reading_target, wakati = "none", True
    target = reading_target if reading_target in READING_TARGETS else "hiragana"
    if not original:
        return MecabResult(
            tokens=(),
            inline_text="",
            clean_text="",
            backend_used=backend_used,
            reading_target=target,
            error=None,
        )

    spans = split_protected_spans(original)
    tokens: List[MecabToken] = []
    is_cp932 = (charset or "").lower() in ("cp932", "shift_jis", "shift-jis", "sjis", "ms932")

    for kind, span in spans:
        if kind == "newline":
            tokens.append(MecabToken(surface=span, is_newline=True))
        elif kind == "protected":
            tokens.append(MecabToken(surface=span, is_protected=True))
        elif kind == "whitespace":
            tokens.append(MecabToken(surface=span))
        else:
            # Only mark boundaries between backend words within this plain span.
            # Prefix/stem/suffix display pieces belong to the same morpheme.
            span_start = len(tokens)
            sub_runs = split_cp932_encodable(span) if is_cp932 else [(True, span)]
            for encodable, sub in sub_runs:
                if not encodable:
                    tokens.append(MecabToken(surface=sub))
                    span_start = len(tokens)
                    continue
                for chunk in chunk_plain_run(sub, charset=charset, max_bytes=MAX_CHUNK_BYTES):
                    raw_rows = tokenize_line_fn(chunk)
                    aligned = align_surface_tokens(chunk, raw_rows)
                    for surf, reading in aligned:
                        if wakati and len(tokens) > span_start:
                            tokens[-1] = replace(tokens[-1], word_break_after=True)
                        tokens.extend(_format_word(surf, reading, target, ruby_scope))

    # Defensive surface-parity verification
    if "".join(t.surface for t in tokens) != original:
        tokens = [MecabToken(surface=original)]

    tok_tuple = tuple(tokens)
    inline_text = format_inline_tokens(tok_tuple, target)
    return MecabResult(
        tokens=tok_tuple,
        inline_text=inline_text,
        clean_text=original,
        backend_used=backend_used,
        reading_target=target,
        error=None,
    )
