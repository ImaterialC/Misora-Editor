#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.ngui_tags — Centralized Priconne NGUI tag definitions, masking, and validation.

Single source of truth for all NGUI rich-text patterns and placeholders (AGENTS.md Rule 19).
"""
from __future__ import annotations

import re
from typing import Dict, List, Mapping, Tuple


# -----------------------------------------------------------------------------
# Regular Expression Patterns (Single Source of Truth - Rule 19)
# -----------------------------------------------------------------------------

# Individual component patterns
RUBY_RE = re.compile(r"\[rub:([^\]]*)\](.*?)\[/rub\]", re.IGNORECASE | re.DOTALL)
SIZE_RE = re.compile(r"\[/?size(?:=[^\]]*)?\]|</?size(?:=[^>]*)?>", re.IGNORECASE)
STYLE_RE = re.compile(r"\[/?(?:b|i|u|s|sub|sup|c)\]|\[/\]|\[-\]", re.IGNORECASE)
COLOR_HEX_RE = re.compile(r"\[[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?\]")
GRADIENT_RE = re.compile(
    r"\[([0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?)[-,]([0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?)\]"
)
PLACEHOLDER_RE = re.compile(r"\{playername\}|\{\d+\}", re.IGNORECASE)
URL_RE = re.compile(r"\[url=[^\]]*\]|\[/url\]", re.IGNORECASE)

_COLOR_MARKUP = r"\[color=[^\]\r\n]*\]|\[/color\]|\[c\][0-9a-fA-F]{6,8}\[/c\]"

# All NGUI tags and placeholders combined (matches any tag or placeholder token)
NGUI_TAG_RE = re.compile(
    rf"({_COLOR_MARKUP}|"
    r"\[(?:/|/?(?:"
    r"rub(?::[^\]]*)?|"
    r"size(?:=[^\]]*)?|"
    r"b|i|u|s|sub|sup|c|"
    r"url(?:=[^\]]*)?|"
    r"-|"
    r"[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?(?:[-,][0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?)?"
    r"))\]|"
    r"<(?:/|/?)size(?:=[^>]*)?>|"
    r"\{playername\}|\{\d+\})",
    re.IGNORECASE
)

# Tokenizer for UI preview rendering
NGUI_TOKEN_RE = re.compile(
    rf"({_COLOR_MARKUP}|"
    r"\[rub:([^\]]*)\](.*?)\[/rub\]|"
    r"\[rub:[^\]\r\n]*\]|\[/rub\]|"
    r"\[/?(?:b|i|u|s|sub|sup|c)\]|"
    r"\[/?size(?:=[^\]]*)?\]|"
    r"</?size(?:=[^>]*)?>|"
    r"\[/\]|"
    r"\[url=[^\]]*\]|\[/url\]|"
    r"\[-\]|"
    r"\[([0-9a-fA-F]{6})(?:[0-9a-fA-F]{2})?(?:[-,]([0-9a-fA-F]{6})(?:[0-9a-fA-F]{2})?)?\]|"
    r"\{playername\}|\{\d+\})",
    re.IGNORECASE | re.DOTALL,
)


# -----------------------------------------------------------------------------
# Tag Normalization & Render Measurement
# -----------------------------------------------------------------------------

def normalize_gradient_syntax(text: str) -> str:
    """
    Normalize comma gradient syntax [c0,c1] to canonical hyphen syntax [c0-c1] (Rule 19).
    Leaves valid hyphen gradients [c0-c1] untouched.
    """
    def repl(m: re.Match) -> str:
        return f"[{m.group(1)}-{m.group(2)}]"

    return GRADIENT_RE.sub(repl, text)


def strip_tags(text: str) -> str:
    """
    Remove all NGUI formatting tags, size tags, colors, ruby tags, and placeholders.
    For ruby tags [rub:ruby]base[/rub], preserves the base text and strips the annotation.
    """
    if not text:
        return ""

    # First collapse ruby tags to their base text
    s = RUBY_RE.sub(r"\2", text)
    # Then strip all other tags and placeholders
    s = NGUI_TAG_RE.sub("", s)
    return s


def get_rendered_length(text: str) -> int:
    """
    Calculate the rendered character count of text, ignoring all NGUI markup (Rule 19).
    Excludes newlines and carriage returns.
    """
    clean = strip_tags(text)
    clean_no_breaks = clean.replace("\r", "").replace("\n", "")
    return len(clean_no_breaks)


def measure_line_lengths(text: str) -> List[Tuple[int, int, str]]:
    """
    Measure rendered character length for each physical line in dialogue text.
    Returns list of (1-based line number, rendered length, stripped line text).
    """
    lines = text.splitlines()
    results = []
    for idx, line in enumerate(lines, start=1):
        clean_line = strip_tags(line)
        results.append((idx, len(clean_line), clean_line))
    return results


# -----------------------------------------------------------------------------
# Central TagMasker (Shields all tags & variables during MTL - Rule 19)
# -----------------------------------------------------------------------------

class TagMasker:
    """
    Protects Princess Connect NGUI tags, playername tokens, size, ruby, and control
    sequences from being translated, mangled, or dropped by translation engines.
    """

    # Comprehensive token regex covering all tags, placeholders, and line breaks
    TOKEN_REGEX = re.compile(
        r"(\{playername\}|\{\d+\}|"
        r"\[rub:[^\]]+\](?:.*?)\[/rub\]|"
        r"\[size=[^\]]*\]|\[/size\]|<size=[^>]*>|</size>|"
        r"\[[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?(?:[-,][0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?)?\]|"
        rf"{_COLOR_MARKUP}|"
        r"\[c\][0-9a-fA-F]{6,8}|\[/c\]|\[c\]|"
        r"\[/?(?:b|i|u|s|sub|sup)\]|\[-\]|\[/\]|"
        r"\[url=[^\]]*\]|\[/url\]|"
        r"\\n|\r?\n)",
        re.IGNORECASE | re.DOTALL,
    )

    _EXISTING_MARKER_ID_RE = re.compile(r"(?=__\s*[Mm]_\s*(\d+)\s*__)")

    @classmethod
    def mask(cls, text: str) -> Tuple[str, Dict[str, str]]:
        """Replace all tags and placeholders with non-colliding __M_n__ tokens."""
        used_ids = {int(m.group(1)) for m in cls._EXISTING_MARKER_ID_RE.finditer(text)}
        tag_map: Dict[str, str] = {}
        counter = [0]

        def repl(match: re.Match) -> str:
            token = match.group(0)
            while counter[0] in used_ids:
                counter[0] += 1
            tag_id = str(counter[0])
            used_ids.add(counter[0])
            counter[0] += 1
            tag_map[tag_id] = token
            return f"__M_{tag_id}__"

        masked = cls.TOKEN_REGEX.sub(repl, text)
        return masked, tag_map

    _PAIRED_TAG = re.compile(
        r"\[(/?)(b|i|u|s|sub|sup|color|size|url|rub|c)(?:[=:][^\]]*)?\]|<(/?)(size)(?:=[^>]*)?>",
        re.IGNORECASE,
    )

    @classmethod
    def _validate_pairs(cls, order: List[str], tag_map: Mapping[str, str]) -> None:
        # Only bind pairs present in the source. A segment can start or end
        # inside a style, and complete ruby tokens are already indivisible.
        openings: Dict[str, List[str]] = {}
        pairs: Dict[str, str] = {}
        for key, token in tag_map.items():
            match = cls._PAIRED_TAG.fullmatch(token)
            if match:
                name = (match[2] or match[4]).lower()
                closing = bool(match[1] or match[3])
            elif token in ("[-]", "[/]") or COLOR_HEX_RE.fullmatch(token) or GRADIENT_RE.fullmatch(token):
                name = "hex"
                closing = token in ("[-]", "[/]")
            else:
                continue
            stack = openings.setdefault(name, [])
            if not closing:
                stack.append(key)
            elif stack:
                pairs[key] = stack.pop()

        paired_openers = set(pairs.values())
        active: List[str] = []
        for key in order:
            if key in paired_openers:
                active.append(key)
            elif key in pairs and (not active or active.pop() != pairs[key]):
                raise RuntimeError("unbalanced protected tag markers")

    @classmethod
    def unmask(cls, text: str, tag_map: Mapping[str, str], *, strict: bool = False) -> str:
        """
        Restore original tags from placeholder tokens in a single pass, resilient to
        MT engine spacing variations (e.g., '__ M _ 0 __' or '__m_0__').
        """
        if not tag_map:
            return text
        keys_alt = "|".join(re.escape(k) for k in sorted(tag_map.keys(), key=len, reverse=True))
        pattern = re.compile(r"__\s*[Mm]_\s*(" + keys_alt + r")\s*__")
        if not strict:
            return pattern.sub(lambda m: tag_map[m.group(1)], text)

        order: List[str] = []
        seen: set[str] = set()

        # Look ahead so a shared "__" cannot hide a second marker.
        for match in cls._EXISTING_MARKER_ID_RE.finditer(text):
            key = match[1]
            if key not in tag_map:
                continue
            if key in seen:
                raise RuntimeError("duplicated protected tag marker")
            seen.add(key)
            order.append(key)

        restored, count = pattern.subn(lambda m: tag_map[m[1]], text)
        if len(seen) != len(tag_map) or count != len(tag_map):
            raise RuntimeError("missing protected tag marker")
        cls._validate_pairs(order, tag_map)
        return restored
