#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.ruler_tiers - Pure-Python empirical auto-resize tier rules (DEC-08 / WISH-01).

Models Princess Connect! Re:Dive's live-measured dialogue auto-resize tiers:
  - Tier 1: <= 54d (Lines 1-3) — default font scale
  - Tier 2: 55..59d (Lines 1-3) — 1st horizontal shrink step (slight tolerance zone)
  - Tier 3: 60..66d (Lines 1-3) OR 4 lines (vertical coupling -> 66d capacity)
  - Tier 4: 67..74d (Lines 1-4) — 3rd horizontal shrink step
  - Tier 5: >= 75d OR 5+ lines (vertical coupling -> 75+d capacity)

Dependencies: Python standard library only (Rule 22 compliant; zero tkinter/UnityPy).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, Mapping, Optional, Tuple

TIER_1_MAX_DIGITS: int = 54
TIER_2_MAX_DIGITS: int = 59
TIER_3_MAX_DIGITS: int = 66
TIER_4_MAX_DIGITS: int = 74
TIER_BOUNDARY_DIGITS: Tuple[int, int, int, int] = (
    TIER_1_MAX_DIGITS,
    TIER_2_MAX_DIGITS,
    TIER_3_MAX_DIGITS,
    TIER_4_MAX_DIGITS,
)
DIALOGUE_SAFE_MAX_LINES: int = 3

_TIER_LIMIT_DIGITS: Dict[int, Optional[int]] = {
    1: TIER_1_MAX_DIGITS,
    2: TIER_2_MAX_DIGITS,
    3: TIER_3_MAX_DIGITS,
    4: TIER_4_MAX_DIGITS,
    5: None,  # 75+ (upper bound not yet researched)
}


@dataclass(frozen=True)
class DialogueTierResult:
    """Effective auto-resize tier combining horizontal pixel width and 4L/5L vertical coupling."""

    tier: int
    horiz_tier: int
    vert_tier: int
    effective_limit_digits: Optional[int]
    exceeds_tier1: bool
    exceeds_tier2: bool
    label_suffix: str


def digit_sample(count: int) -> str:
    """Return canonical repeating '1234567890' sample of exact length *count*."""
    n = max(0, int(count))
    return ("1234567890" * (n // 10)) + "1234567890"[: (n % 10)]


def compute_tier_reference_widths(measure_fn: Callable[[str], int]) -> Dict[int, int]:
    """Measure pixel boundaries {54: w54, 59: w59, 66: w66, 74: w74} with monotonic floor."""
    widths: Dict[int, int] = {}
    prev_w = 0
    for limit in TIER_BOUNDARY_DIGITS:
        measured = max(1, int(measure_fn(digit_sample(limit))))
        if measured < prev_w:
            measured = prev_w
        widths[limit] = measured
        prev_w = measured
    return widths


def compute_dialogue_tier(
    max_line_px: int,
    line_count: int,
    tier_widths_px: Mapping[int, int],
) -> DialogueTierResult:
    """Compute effective auto-resize tier from max rendered line pixel width and line count."""
    px = max(0, int(max_line_px))
    lines = max(1, int(line_count))
    w54 = max(1, int(tier_widths_px.get(TIER_1_MAX_DIGITS, 1)))
    w59 = max(w54, int(tier_widths_px.get(TIER_2_MAX_DIGITS, round(w54 * TIER_2_MAX_DIGITS / TIER_1_MAX_DIGITS))))
    w66 = max(w59, int(tier_widths_px.get(TIER_3_MAX_DIGITS, round(w54 * TIER_3_MAX_DIGITS / TIER_1_MAX_DIGITS))))
    w74 = max(w66, int(tier_widths_px.get(TIER_4_MAX_DIGITS, round(w54 * TIER_4_MAX_DIGITS / TIER_1_MAX_DIGITS))))

    if px <= w54:
        horiz_tier = 1
    elif px <= w59:
        horiz_tier = 2
    elif px <= w66:
        horiz_tier = 3
    elif px <= w74:
        horiz_tier = 4
    else:
        horiz_tier = 5

    if lines <= DIALOGUE_SAFE_MAX_LINES:
        vert_tier = 1
    elif lines == 4:
        vert_tier = 3
    else:
        vert_tier = 5

    tier = max(horiz_tier, vert_tier)
    return DialogueTierResult(
        tier=tier,
        horiz_tier=horiz_tier,
        vert_tier=vert_tier,
        effective_limit_digits=_TIER_LIMIT_DIGITS[tier],
        exceeds_tier1=(tier >= 2),
        exceeds_tier2=(tier >= 3),
        label_suffix="" if tier == 1 else f" · T{tier}",
    )


def get_tier_palette(is_light: bool) -> Dict[int, Dict[str, str]]:
    """Return WCAG AA (>= 4.5:1) Light/Dark foreground and ruler band tints for Tiers 1..5."""
    if is_light:
        return {
            1: {"fg": "#554b66", "band": "#e8e8e8", "tick": "#707070", "hl_bg": "#e8e8e8", "hl_fg": "#221833"},
            2: {"fg": "#8a5300", "band": "#fff1cc", "tick": "#8a5300", "hl_bg": "#fff3cd", "hl_fg": "#663c00"},
            3: {"fg": "#a84300", "band": "#ffe0cc", "tick": "#a84300", "hl_bg": "#ffe0cc", "hl_fg": "#7a2e00"},
            4: {"fg": "#b52b12", "band": "#ffd4cc", "tick": "#b52b12", "hl_bg": "#ffd4cc", "hl_fg": "#7d1908"},
            5: {"fg": "#c9184a", "band": "#ffd6dc", "tick": "#c9184a", "hl_bg": "#ffd6dc", "hl_fg": "#9b111e"},
        }
    return {
        1: {"fg": "#a09ab0", "band": "#2d2d30", "tick": "#858585", "hl_bg": "#2d2d30", "hl_fg": "#e6e1f0"},
        2: {"fg": "#f5c542", "band": "#3d3317", "tick": "#f5c542", "hl_bg": "#423714", "hl_fg": "#ffe082"},
        3: {"fg": "#ff9f43", "band": "#452c15", "tick": "#ff9f43", "hl_bg": "#452c15", "hl_fg": "#ffc078"},
        4: {"fg": "#ff785a", "band": "#4a231c", "tick": "#ff785a", "hl_bg": "#4a231c", "hl_fg": "#ffb3a1"},
        5: {"fg": "#ff5c7c", "band": "#4a1c24", "tick": "#ff5c7c", "hl_bg": "#4a1c24", "hl_fg": "#ff8fa3"},
    }


__all__ = [
    "TIER_1_MAX_DIGITS",
    "TIER_2_MAX_DIGITS",
    "TIER_3_MAX_DIGITS",
    "TIER_4_MAX_DIGITS",
    "TIER_BOUNDARY_DIGITS",
    "DIALOGUE_SAFE_MAX_LINES",
    "DialogueTierResult",
    "digit_sample",
    "compute_tier_reference_widths",
    "compute_dialogue_tier",
    "get_tier_palette",
]
