#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.ui.ruby_layout — Pure headless above-kanji ruby layout and hit-test geometry.

Zero tkinter imports, zero module-scope import misora.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, Tuple

from core.mecab.config import MecabToken
from core.mecab.formatter import format_inline_tokens


@dataclass(frozen=True)
class RubyLayoutMetrics:
    """Pixel metrics used to lay out above-kanji ruby rows."""

    base_line_h: int
    ruby_line_h: int
    pad_x: int = 8
    pad_y: int = 6
    ruby_gap: int = 1
    line_gap: int = 4
    word_gap_px: int = 4


@dataclass(frozen=True)
class PositionedToken:
    """Laid-out visual bounding box for one non-newline MecabToken."""

    index: int
    token: MecabToken
    line_idx: int
    x: float
    y: float
    cell_w: float
    cell_h: float
    base_x: float
    base_y: float
    base_w: float
    ruby_x: float
    ruby_y: float
    ruby_w: float


@dataclass(frozen=True)
class RubyLayoutResult:
    """Complete immutable layout result for drawing and hit-testing."""

    tokens: Tuple[MecabToken, ...]
    items: Tuple[PositionedToken, ...]
    content_width: float
    content_height: float
    line_count: int
    row_height: float
    line_gap: float


def compute_ruby_layout(
    tokens: Sequence[MecabToken],
    max_width: float,
    measure_base: Callable[[str], float],
    measure_ruby: Callable[[str], float],
    metrics: RubyLayoutMetrics,
) -> RubyLayoutResult:
    """Compute wrapped above-kanji ruby token positions without any Tk dependency."""
    tok_tuple = tuple(tokens or ())
    pad_x = max(0, int(metrics.pad_x))
    pad_y = max(0, int(metrics.pad_y))
    base_h = max(8, int(metrics.base_line_h))
    ruby_h = max(6, int(metrics.ruby_line_h))
    ruby_gap = max(0, int(metrics.ruby_gap))
    line_gap = max(0, int(metrics.line_gap))

    has_any_ruby = any(t.has_ruby and bool(t.reading) for t in tok_tuple)
    ruby_band = (ruby_h + ruby_gap) if has_any_ruby else 0
    row_h = float(ruby_band + base_h)
    pitch = row_h + float(line_gap)

    if not tok_tuple:
        return RubyLayoutResult(
            tokens=(),
            items=(),
            content_width=float(pad_x * 2),
            content_height=float(pad_y * 2 + base_h),
            line_count=0,
            row_height=row_h,
            line_gap=float(line_gap),
        )

    usable_w = max(40.0, float(max_width) - (2.0 * pad_x))
    items: List[PositionedToken] = []
    x = float(pad_x)
    y = float(pad_y)
    line_idx = 0
    line_has_token = False
    max_right = float(pad_x * 2)

    for idx, tok in enumerate(tok_tuple):
        if tok.is_newline:
            y += pitch
            x = float(pad_x)
            line_idx += 1
            line_has_token = False
            continue

        base_w = max(0.0, float(measure_base(tok.surface))) if tok.surface else 0.0
        ruby_w = (
            max(0.0, float(measure_ruby(tok.reading)))
            if (tok.has_ruby and tok.reading)
            else 0.0
        )
        cell_w = max(base_w, ruby_w)

        # Wrap to next line when current line already has a token and this cell would overflow.
        # Single oversized tokens stay on the empty line without infinite wrapping.
        gap = max(0, metrics.word_gap_px) if line_has_token and tok_tuple[idx - 1].word_break_after else 0
        if line_has_token and (x - pad_x) + gap + cell_w > usable_w:
            y += pitch
            x = float(pad_x)
            line_idx += 1
        else:
            x += gap

        base_x = x + (cell_w - base_w) * 0.5
        base_y = y + float(ruby_band)
        ruby_x = x + (cell_w - ruby_w) * 0.5
        ruby_y = y

        items.append(
            PositionedToken(
                index=idx,
                token=tok,
                line_idx=line_idx,
                x=x,
                y=y,
                cell_w=cell_w,
                cell_h=row_h,
                base_x=base_x,
                base_y=base_y,
                base_w=base_w,
                ruby_x=ruby_x,
                ruby_y=ruby_y,
                ruby_w=ruby_w,
            )
        )
        x += cell_w
        line_has_token = True
        if x + pad_x > max_right:
            max_right = x + pad_x

    content_height = y + row_h + float(pad_y)
    return RubyLayoutResult(
        tokens=tok_tuple,
        items=tuple(items),
        content_width=max_right,
        content_height=content_height,
        line_count=line_idx + 1,
        row_height=row_h,
        line_gap=float(line_gap),
    )


def hit_test_token(layout: Optional[RubyLayoutResult], x: float, y: float) -> Optional[int]:
    """Return the token index under canvas coordinates (x, y), or nearest token on that visual row."""
    if layout is None or not layout.items:
        return None

    row_items: List[PositionedToken] = []
    half_gap = layout.line_gap * 0.5
    for item in layout.items:
        if (item.y - half_gap) <= y <= (item.y + item.cell_h + half_gap):
            row_items.append(item)

    if row_items:
        row = min(row_items, key=lambda item: (
            not (item.y <= y <= item.y + item.cell_h),
            abs(item.y + item.cell_h * 0.5 - y),
            item.y,
        ))
        row_items = [item for item in row_items if item.line_idx == row.line_idx]
        for item in row_items:
            if item.x <= x <= item.x + item.cell_w:
                return item.index
        if x < row_items[0].x:
            return row_items[0].index
        if x > row_items[-1].x + row_items[-1].cell_w:
            return row_items[-1].index
        best = min(row_items, key=lambda it: abs((it.x + it.cell_w * 0.5) - x))
        return best.index

    # Click above first row or below last row snaps cleanly when dragging
    if y < layout.items[0].y:
        return layout.items[0].index
    if y > layout.items[-1].y + layout.items[-1].cell_h:
        return layout.items[-1].index
    return None


def _clamp_range(layout: Optional[RubyLayoutResult], start_idx: int, end_idx: int) -> Optional[Tuple[int, int]]:
    if layout is None or not layout.tokens:
        return None
    n = len(layout.tokens)
    if max(start_idx, end_idx) < 0 or min(start_idx, end_idx) >= n:
        return None
    lo = max(0, min(n - 1, int(min(start_idx, end_idx))))
    hi = max(0, min(n - 1, int(max(start_idx, end_idx))))
    return lo, hi


def extract_selected_surface(layout: Optional[RubyLayoutResult], start_idx: int, end_idx: int) -> str:
    """Return clean original surface text (including newlines) across [start_idx..end_idx]."""
    bounds = _clamp_range(layout, start_idx, end_idx)
    if bounds is None or layout is None:
        return ""
    lo, hi = bounds
    return "".join(t.surface for t in layout.tokens[lo : hi + 1])


def extract_selected_inline(layout: Optional[RubyLayoutResult], start_idx: int, end_idx: int) -> str:
    """Return inline furigana text ('漢字(かんじ)') across [start_idx..end_idx]."""
    bounds = _clamp_range(layout, start_idx, end_idx)
    if bounds is None or layout is None:
        return ""
    lo, hi = bounds
    return format_inline_tokens(layout.tokens[lo : hi + 1])
