#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Protected spans, newline exclusion shadow, ruby protection, and bracket safety (DL-07).

Independent of core/ngui_tags.py TagMasker and core/mecab/. Pure stdlib only.
"""
from __future__ import annotations

import re
from typing import List, Optional, Sequence, Tuple

from .models import GlossaryError, ProtectedSignature

# ---------------------------------------------------------------------------
# Protected Span & Shadow Expressions
# ---------------------------------------------------------------------------
# Complete valid ruby span: opening [rub:...] (single-line annotation) + base + [/rub] (multiline allowed)
VALID_RUBY_SPAN_RE: re.Pattern[str] = re.compile(
    r"\[rub:([^\]\r\n]*)\](.*?)\[/rub\]",
    re.IGNORECASE | re.DOTALL,
)
_OPEN_RUBY_RE: re.Pattern[str] = re.compile(r"\[rub:", re.IGNORECASE)
_CLOSE_RUBY_RE: re.Pattern[str] = re.compile(r"\[/rub\]", re.IGNORECASE)

# Recognized structural markup & placeholders (excluding layout newlines when building signature)
STRUCTURAL_MARKUP_RE: re.Pattern[str] = re.compile(
    r"<(?:color|size|b|i|rub|/color|/size|/b|/i|/rub)(?:[^<>]*)?>"
    r"|\[(?:[0-9A-Fa-f]{6,8}(?:[,-][0-9A-Fa-f]{6,8})?|-)\]"
    r"|\[/?size(?:=[^\]\r\n]*)?\]"
    r"|\[url=[^\]\r\n]*\]|\[/url\]"
    r"|\[/\]"
    r"|\[/?(?:b|i|u|s|sub|sup|c)\]"
    r"|%3D",
    re.IGNORECASE,
)

PLACEHOLDER_LITERAL_RE: re.Pattern[str] = re.compile(
    r"\{[A-Za-z0-9_]+\}|%[sd]",
)

# Reference-compatible protected span unioned with Misora ruby/color/gradient/style support
PROTECTED_SPAN_RE: re.Pattern[str] = re.compile(
    r"\[rub:[^\]\r\n]*\].*?\[/rub\]"
    r"|<(?:color|size|b|i|rub|/color|/size|/b|/i|/rub)(?:[^<>]*)?>"
    r"|\[(?:[0-9A-Fa-f]{6,8}(?:[,-][0-9A-Fa-f]{6,8})?|-)\]"
    r"|\[/?size(?:=[^\]\r\n]*)?\]"
    r"|\[url=[^\]\r\n]*\]|\[/url\]"
    r"|\[/\]"
    r"|\[/?(?:b|i|u|s|sub|sup|c)\]"
    r"|\{[A-Za-z0-9_]+\}"
    r"|%[sd]"
    r"|\\n|\r\n|\r|\n|%3D",
    re.IGNORECASE | re.DOTALL,
)

# Recognized markup delimiters for bracket-adjacency distinction (excludes plain placeholders/newlines)
RECOGNIZED_BRACKET_MARKUP_RE: re.Pattern[str] = re.compile(
    r"\[rub:[^\]\r\n]*\].*?\[/rub\]"
    r"|\[(?:[0-9A-Fa-f]{6,8}(?:[,-][0-9A-Fa-f]{6,8})?|-)\]"
    r"|\[/?size(?:=[^\]\r\n]*)?\]"
    r"|\[url=[^\]\r\n]*\]|\[/url\]"
    r"|\[/\]"
    r"|\[/?(?:b|i|u|s|sub|sup|c)\]",
    re.IGNORECASE | re.DOTALL,
)

REGEX_LINE_EXTRA_RE: re.Pattern[str] = re.compile(r"\([^)]*\)|\[[^\]]*\]|\\.")
_WS_NL_RE: re.Pattern[str] = re.compile(r"\\n|\r\n|\r|\n")


def find_malformed_ruby_error(text: str) -> Optional[str]:
    """Detect unmatched, unclosed, nested, or stray ruby tags (DL-07 fail-closed)."""
    if not text:
        return None

    # Mask valid non-overlapping ruby spans and verify no leftover [rub: or [/rub] exists,
    # and no nested [rub: appears inside a valid span's base content.
    cursor = 0
    for m in VALID_RUBY_SPAN_RE.finditer(text):
        prefix = text[cursor : m.start()]
        if _OPEN_RUBY_RE.search(prefix):
            return "Malformed or unclosed [rub:...] span."
        if _CLOSE_RUBY_RE.search(prefix):
            return "Unmatched [/rub] closing tag."
        base_part = m.group(2)
        if _OPEN_RUBY_RE.search(base_part):
            return "Nested [rub:...] inside ruby span is not supported."
        cursor = m.end()

    tail = text[cursor:]
    if _OPEN_RUBY_RE.search(tail):
        return "Malformed or unclosed [rub:...] span."
    if _CLOSE_RUBY_RE.search(tail):
        return "Unmatched [/rub] closing tag."
    return None


def compute_protected_spans(
    text: str,
    *,
    is_regex_line: bool = False,
    protect_full_ruby: bool = True,
    fail_on_malformed_ruby: bool = True,
) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
    """Return (protected_intervals, recognized_bracket_markup_intervals).

    `recognized_bracket_markup_intervals` tracks bracketed NGUI markup spans (`[FF0000]`,
    `[url=...]`, `[/url]`, `[-]`, `[rub:...]...[/rub]`, etc.) so DL-07 can distinguish
    legitimate markup-adjacent names from literal `[Name]` brackets.
    """
    if fail_on_malformed_ruby:
        ruby_err = find_malformed_ruby_error(text)
        if ruby_err is not None:
            raise GlossaryError(ruby_err)

    protected: List[Tuple[int, int]] = []
    bracket_markup: List[Tuple[int, int]] = []

    if protect_full_ruby:
        for m in PROTECTED_SPAN_RE.finditer(text):
            protected.append((m.start(), m.end()))
        for m in RECOGNIZED_BRACKET_MARKUP_RE.finditer(text):
            bracket_markup.append((m.start(), m.end()))
    else:
        # Reference compatibility helper if requested explicitly
        ref_re = re.compile(
            r"<(?:color|size|b|i|rub|/color|/size|/b|/i|/rub)(?:[^<>]*)?>"
            r"|\[(?:[0-9A-Fa-f]{6,8}(?:[,-][0-9A-Fa-f]{6,8})?|-)\]"
            r"|\[rub:[^\]\r\n]*\]|\[/rub\]"
            r"|\[/?size(?:=[^\]\r\n]*)?\]"
            r"|\[url=[^\]\r\n]*\]|\[/url\]"
            r"|\[/\]"
            r"|\[/?(?:b|i|u|s|sub|sup|c)\]"
            r"|\{[A-Za-z0-9_]+\}"
            r"|%[sd]"
            r"|\\n|\r\n|\r|\n|%3D",
            re.IGNORECASE,
        )
        for m in ref_re.finditer(text):
            protected.append((m.start(), m.end()))
            if text[m.start()] == "[":
                bracket_markup.append((m.start(), m.end()))

    if is_regex_line:
        for m in REGEX_LINE_EXTRA_RE.finditer(text):
            protected.append((m.start(), m.end()))

    return protected, bracket_markup


def is_unexplained_bracket_adjacent(
    text: str,
    start: int,
    end: int,
    recognized_bracket_markup: Sequence[Tuple[int, int]],
) -> bool:
    """Return True if [start, end) touches a literal '[' or ']' not owned by recognized markup."""
    if start > 0 and text[start - 1] in "[]":
        if not any(m_end == start for _, m_end in recognized_bracket_markup):
            return True
    if end < len(text) and text[end] in "[]":
        if not any(m_start == end for m_start, _ in recognized_bracket_markup):
            return True
    return False


def build_shadow_view(raw_text: str) -> Tuple[str, List[int]]:
    """Strip literal '\\n' escapes and real newlines while mapping shadow chars to raw offsets."""
    chars: List[str] = []
    raw_indices: List[int] = []
    i = 0
    n = len(raw_text)
    while i < n:
        if i + 1 < n and raw_text[i] == "\\" and raw_text[i + 1] == "n":
            i += 2
            continue
        if i + 1 < n and raw_text[i] == "\r" and raw_text[i + 1] == "\n":
            i += 2
            continue
        if raw_text[i] in ("\r", "\n"):
            i += 1
            continue
        chars.append(raw_text[i])
        raw_indices.append(i)
        i += 1
    return "".join(chars), raw_indices


def find_all_intervals(text: str, needle: str) -> List[Tuple[int, int]]:
    """Return all overlapping [start, end) intervals of `needle` in `text`."""
    if not needle:
        return []
    out: List[Tuple[int, int]] = []
    pos = 0
    n_len = len(needle)
    while True:
        idx = text.find(needle, pos)
        if idx == -1:
            break
        out.append((idx, idx + n_len))
        pos = idx + 1
    return out


def overlaps_any(start: int, end: int, intervals: Sequence[Tuple[int, int]]) -> bool:
    for a, b in intervals:
        if start < b and a < end:
            return True
    return False


def shadow_exclude_intervals(
    raw_text: str,
    shadow_text: str,
    shadow_to_raw: Sequence[int],
    excludes: Sequence[str],
) -> List[Tuple[int, int]]:
    """Compute raw [start, end) excluded intervals from raw and unwrapped shadow text."""
    intervals: List[Tuple[int, int]] = []
    for ex in excludes:
        if not ex:
            continue
        if ex in raw_text:
            intervals.extend(find_all_intervals(raw_text, ex))
        if ex in shadow_text:
            for s_start, s_end in find_all_intervals(shadow_text, ex):
                r_start = shadow_to_raw[s_start]
                r_end = shadow_to_raw[s_end - 1] + 1
                intervals.append((r_start, r_end))
    return intervals


def compute_protected_signature(text: str) -> ProtectedSignature:
    """Compute source-aware protected structure signature ignoring layout newline wrapping."""
    if not text:
        return ProtectedSignature()

    ruby_exact: List[Tuple[str, str]] = []
    ruby_norm: List[Tuple[str, str]] = []
    ruby_spans: List[Tuple[int, int]] = []
    for m in VALID_RUBY_SPAN_RE.finditer(text):
        ann = m.group(1)
        base = m.group(2)
        ruby_exact.append((ann, base))
        ruby_norm.append((ann, _WS_NL_RE.sub(" ", base)))
        ruby_spans.append((m.start(), m.end()))

    ordered_tags: List[str] = []
    for m in STRUCTURAL_MARKUP_RE.finditer(text):
        if overlaps_any(m.start(), m.end(), ruby_spans):
            continue
        ordered_tags.append(m.group(0).lower())

    placeholders: List[str] = []
    for m in PLACEHOLDER_LITERAL_RE.finditer(text):
        if overlaps_any(m.start(), m.end(), ruby_spans):
            continue
        placeholders.append(m.group(0))
    placeholders.sort()

    literal_nl_count = text.count("\\n")
    newline_count = len(re.findall(r"\r\n|\r|\n", text))

    return ProtectedSignature(
        ordered_tags=tuple(ordered_tags),
        ruby_payloads_exact=tuple(ruby_exact),
        ruby_payloads_ws_norm=tuple(ruby_norm),
        placeholders_sorted=tuple(placeholders),
        newline_count=newline_count,
        literal_nl_count=literal_nl_count,
    )


def validate_protected_output(
    source_signature: ProtectedSignature,
    restored_text: str,
) -> Tuple[str, ...]:
    """Compare restored output against source ProtectedSignature (DL-07).

    Distinguishes structural markup, ruby payloads, and placeholders from layout
    newline changes introduced by Auto Word Wrap.
    """
    errors: List[str] = []
    ruby_err = find_malformed_ruby_error(restored_text)
    if ruby_err is not None:
        errors.append(f"Protected markup error: {ruby_err}")
        return tuple(errors)

    out_sig = compute_protected_signature(restored_text)
    if out_sig.ruby_payloads_ws_norm != source_signature.ruby_payloads_ws_norm:
        errors.append("Protected [rub:...]...[/rub] span was added, removed, or modified.")
    if out_sig.ordered_tags != source_signature.ordered_tags:
        errors.append(
            "Protected NGUI/angle markup tags were added, removed, reordered, or modified."
        )
    if out_sig.placeholders_sorted != source_signature.placeholders_sorted:
        errors.append("Protected placeholders ({playername}, {0}, %s, %d) were added, dropped, or mutated.")
    return tuple(errors)
