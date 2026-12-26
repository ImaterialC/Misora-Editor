#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.ruler_tiers - Pure-Python empirical auto-resize tier rules (DEC-08 / WISH-01).

Clean story Dialogue uses a fitted Normal profile. Legacy callers retain these tiers:
  - Tier 1: <= 54d (Lines 1-3) — default font scale
  - Tier 2: 55..59d (Lines 1-3) — 1st horizontal shrink step (slight tolerance zone)
  - Tier 3: 60..66d (Lines 1-3) OR 4 lines (vertical coupling -> 66d capacity)
  - Tier 4: 67..74d (Lines 1-4) — 3rd horizontal shrink step
  - Tier 5: >= 75d OR 5+ lines (vertical coupling -> 75+d capacity)

Dependencies: Python standard library only (Rule 22 compliant; zero tkinter/UnityPy).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Dict, Mapping, Optional, Tuple

if TYPE_CHECKING:
    from .adv_commands import BoxAdvState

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



@dataclass(frozen=True)
class ResizeStepSpec:
    q: int
    u: int
    digits: int
    lines: int
    tier: int


@dataclass(frozen=True)
class RulerCalibrationProfile:
    profile_id: str
    steps: Tuple[ResizeStepSpec, ...]

    def __post_init__(self) -> None:
        if not self.profile_id or not isinstance(self.steps, tuple):
            raise ValueError("Expected a named profile with immutable steps")
        if self.profile_id == "legacy-54" and not self.steps:
            return
        if not self.steps or self.profile_id == "legacy-54":
            raise ValueError("Only the legacy adapter has no fitted steps")
        previous = None
        for step in self.steps:
            if not isinstance(step, ResizeStepSpec) or any(
                type(n) is not int or n <= 0
                for n in (step.q, step.u, step.digits, step.lines, step.tier)
            ) or step.tier > 5:
                raise ValueError("Invalid resize step")
            if previous and (step.digits <= previous.digits or step.lines < previous.lines
                             or step.q >= previous.q or step.u >= previous.u
                             or step.tier < previous.tier):
                raise ValueError("Resize steps must progress in order")
            previous = step


PROFILE_LEGACY_54 = RulerCalibrationProfile("legacy-54", ())
PROFILE_CALIBRATED_S23_NORMAL = RulerCalibrationProfile("s23-normal", (
    ResizeStepSpec(23, 20, 57, 3, 1),
    ResizeStepSpec(21, 19, 60, 3, 2),
    ResizeStepSpec(19, 17, 67, 4, 3),
    ResizeStepSpec(17, 16, 72, 4, 4),
    ResizeStepSpec(13, 12, 96, 5, 5),
    ResizeStepSpec(11, 10, 115, 5, 5),
    ResizeStepSpec(9, 8, 144, 6, 5),
))


@dataclass(frozen=True)
class DialogueResizeResult:
    """One-based step numbers. A palette tier alone cannot identify a fitted row."""
    profile_id: str
    horiz_step: Optional[int]
    vert_step: Optional[int]
    selected_step: Optional[int]
    q: Optional[int]
    horiz_tier: int
    vert_tier: int
    tier: int
    effective_limit_digits: Optional[int]
    effective_cap_w: Optional[int]
    width_pressure: bool
    vertical_pressure: bool
    exceeds_tier2: bool
    range_status: str
    confidence: str
    reasons: Tuple[str, ...]
    assumptions: Tuple[str, ...]


def _valid_widths(widths: Mapping[int, int], profile: RulerCalibrationProfile) -> bool:
    last = 0
    for step in profile.steps:
        value = widths.get(step.digits)
        if type(value) is not int or value <= 0 or value < last:
            return False
        last = value
    return True


def measure_resize_widths(measure: Callable[[str], int],
                          profile: RulerCalibrationProfile) -> Dict[int, int]:
    if profile == PROFILE_LEGACY_54:
        return compute_tier_reference_widths(measure)
    try:
        widths = {step.digits: measure(digit_sample(step.digits)) for step in profile.steps}
    except (TypeError, ValueError, OverflowError, LookupError):
        return {}
    return widths if _valid_widths(widths, profile) else {}


def evaluate_dialogue_resize(
    max_line_px: int, line_count: int, widths: Mapping[int, int],
    profile: RulerCalibrationProfile, adv_state: Optional[BoxAdvState] = None,
    *, inline_size: bool = False,
) -> DialogueResizeResult:
    """Use inclusive pixel boundaries, independently of text wrapping and editing."""
    pid = profile.profile_id
    if profile == PROFILE_LEGACY_54:
        legacy = compute_dialogue_tier(max_line_px, line_count, widths)
        limit = legacy.effective_limit_digits
        return DialogueResizeResult(
            pid, legacy.horiz_tier, legacy.vert_tier, legacy.tier, None,
            legacy.horiz_tier, legacy.vert_tier, legacy.tier, limit, widths.get(limit) if limit else None,
            legacy.horiz_tier > 1, legacy.vert_tier > 1, legacy.exceeds_tier2,
            "legacy", "legacy", (), (),
        )
    reasons = adv_state.reasons if adv_state is not None else ()
    assumptions = adv_state.assumptions if adv_state is not None else ()
    if inline_size:
        reasons += ("Inline size tag",)
    if (type(max_line_px) is not int or max_line_px < 0 or type(line_count) is not int
            or line_count < 1 or not widths or not _valid_widths(widths, profile)):
        return DialogueResizeResult(
            pid, None, None, None, None, 1, 1, 1, None, None, False, False, False,
            "unavailable", "unavailable", reasons + ("Measurement unavailable",), assumptions,
        )
    steps = profile.steps
    h = next((i for i, s in enumerate(steps, 1) if max_line_px <= widths[s.digits]), None)
    v = next((i for i, s in enumerate(steps, 1) if line_count <= s.lines), None)
    ht = steps[h - 1].tier if h else 5
    vt = steps[v - 1].tier if v else 5
    status = "in-range" if h and v else "out-of-range"
    selected = max(h, v) if h and v and not reasons else None
    fit = steps[selected - 1] if selected else None
    confidence = "uncalibrated" if reasons else ("assumed" if assumptions else "estimated")
    return DialogueResizeResult(
        pid, h, v, selected, fit.q if fit else None, ht, vt, max(ht, vt),
        fit.digits if fit else None, widths[fit.digits] if fit else None,
        h != 1, v != 1, ht > 2, status, confidence, reasons, assumptions,
    )


__all__ = [
    "ResizeStepSpec", "RulerCalibrationProfile", "DialogueResizeResult",
    "PROFILE_LEGACY_54", "PROFILE_CALIBRATED_S23_NORMAL", "measure_resize_widths",
    "evaluate_dialogue_resize",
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
