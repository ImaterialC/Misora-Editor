#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic Pillow supersampled vector-to-PNG generator for PA-03 AI icons.

Draws crisp, recognizable AI brand emblems on a shared 256x256 coordinate grid
(4x supersampled) and downscales via LANCZOS to 64x64 transparent RGBA PNGs:
  - assets/icons/pa03/light/<name>.png
  - assets/icons/pa03/dark/<name>.png

Legacy PNGs under assets/icons/ and PA-01 PNGs under assets/icons/pa01/ are
never modified (DEC-04).
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Callable, Dict, List, Sequence, Tuple

from PIL import Image, ImageDraw

CANVAS = 256
OUT_SIZE = 64

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_ROOT = REPO_ROOT / "assets" / "icons" / "pa03"

PALETTES: Dict[str, Dict[str, str]] = {
    "light": {
        "chatgpt": "#0d8a6a",
        "gemini_primary": "#4355e8",
        "gemini_accent": "#7b61ff",
        "claude": "#cc5a34",
        "qwen": "#5a42d4",
        "qwen_accent": "#7c66eb",
        "local_ai": "#364152",
        "local_ai_core": "#52627a",
    },
    "dark": {
        "chatgpt": "#34d399",
        "gemini_primary": "#7aa7ff",
        "gemini_accent": "#b59dff",
        "claude": "#f29472",
        "qwen": "#a794ff",
        "qwen_accent": "#c8bdff",
        "local_ai": "#e2e8f0",
        "local_ai_core": "#cbd5e1",
    },
}


def _cap(draw: ImageDraw.ImageDraw, x: float, y: float, r: float, color: str) -> None:
    draw.ellipse((x - r, y - r, x + r, y + r), fill=color)


def _round_line(
    draw: ImageDraw.ImageDraw,
    pts: Sequence[Tuple[float, float]],
    color: str,
    width: int,
) -> None:
    if len(pts) < 2:
        return
    draw.line(list(pts), fill=color, width=width, joint="curve")
    r = width / 2.0
    for x, y in pts:
        _cap(draw, x, y, r, color)


def _sample_quad_bezier(
    p0: Tuple[float, float],
    c: Tuple[float, float],
    p1: Tuple[float, float],
    steps: int = 24,
) -> List[Tuple[float, float]]:
    pts: List[Tuple[float, float]] = []
    for i in range(steps):
        t = i / float(steps)
        mt = 1.0 - t
        x = (mt * mt) * p0[0] + 2.0 * mt * t * c[0] + (t * t) * p1[0]
        y = (mt * mt) * p0[1] + 2.0 * mt * t * c[1] + (t * t) * p1[1]
        pts.append((x, y))
    return pts


def _sample_arc(
    cx: float,
    cy: float,
    radius: float,
    start_rad: float,
    end_rad: float,
    steps: int = 24,
) -> List[Tuple[float, float]]:
    pts: List[Tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / float(steps)
        ang = start_rad + (end_rad - start_rad) * t
        pts.append((cx + radius * math.cos(ang), cy + radius * math.sin(ang)))
    return pts


def draw_chatgpt(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    """Minimal 6-fold interlocking hexagonal knot/swirl emblem."""
    color = pal["chatgpt"]
    cx, cy = 128.0, 128.0
    stroke = 20

    # 6 interlocking petals around a central regular hexagon
    # Each petal consists of a rounded outer arc centered at distance R_c from
    # center plus two straight legs tangent to the central hexagon.
    r_center = 50.0
    r_arc = 44.0
    leg_len = 52.0

    for k in range(6):
        ang = math.radians(k * 60.0 - 90.0)
        # Center of this lobe's outer semicircle
        lx = cx + r_center * math.cos(ang)
        ly = cy + r_center * math.sin(ang)

        # Semicircle spanning 190 deg around the outward direction
        arc_pts = _sample_arc(
            lx,
            ly,
            r_arc,
            ang - math.radians(95.0),
            ang + math.radians(85.0),
            steps=24,
        )

        # Inward leg from the leading end of the arc toward the central hexagon
        end_x, end_y = arc_pts[-1]
        in_ang = ang + math.radians(175.0)
        leg_end = (end_x + leg_len * math.cos(in_ang), end_y + leg_len * math.sin(in_ang))

        poly = arc_pts + [leg_end]
        _round_line(draw, poly, color=color, width=stroke)


def draw_gemini(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    """Crisp 4-point sparkle star emblem with subtle secondary accent star."""
    primary = pal["gemini_primary"]
    accent = pal["gemini_accent"]

    # Main 4-point sparkle centered slightly left-down for balanced composition
    cx, cy = 116.0, 136.0
    r_out = 96.0
    waist = 22.0

    top = (cx, cy - r_out)
    right = (cx + r_out, cy)
    bottom = (cx, cy + r_out)
    left = (cx - r_out, cy)

    pts: List[Tuple[float, float]] = []
    pts.extend(_sample_quad_bezier(top, (cx + waist, cy - waist), right, steps=24))
    pts.extend(_sample_quad_bezier(right, (cx + waist, cy + waist), bottom, steps=24))
    pts.extend(_sample_quad_bezier(bottom, (cx - waist, cy + waist), left, steps=24))
    pts.extend(_sample_quad_bezier(left, (cx - waist, cy - waist), top, steps=24))
    draw.polygon(pts, fill=primary)

    # Small companion 4-point sparkle at upper-right
    sx, sy = 202.0, 56.0
    sr = 34.0
    sw = 8.0
    s_top = (sx, sy - sr)
    s_right = (sx + sr, sy)
    s_bottom = (sx, sy + sr)
    s_left = (sx - sr, sy)

    s_pts: List[Tuple[float, float]] = []
    s_pts.extend(_sample_quad_bezier(s_top, (sx + sw, sy - sw), s_right, steps=16))
    s_pts.extend(_sample_quad_bezier(s_right, (sx + sw, sy + sw), s_bottom, steps=16))
    s_pts.extend(_sample_quad_bezier(s_bottom, (sx - sw, sy + sw), s_left, steps=16))
    s_pts.extend(_sample_quad_bezier(s_left, (sx - sw, sy - sw), s_top, steps=16))
    draw.polygon(s_pts, fill=accent)


def draw_claude(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    """Crisp 8-ray sunburst emblem in warm coral/terracotta."""
    color = pal["claude"]
    cx, cy = 128.0, 128.0

    # Solid core disc
    _cap(draw, cx, cy, 34.0, color)

    # 8 alternating rays (cardinal slightly longer than diagonal)
    for k in range(8):
        ang = math.radians(k * 45.0)
        r_outer = 98.0 if (k % 2 == 0) else 86.0
        w = 24 if (k % 2 == 0) else 22
        x1 = cx + 22.0 * math.cos(ang)
        y1 = cy + 22.0 * math.sin(ang)
        x2 = cx + r_outer * math.cos(ang)
        y2 = cy + r_outer * math.sin(ang)
        _round_line(draw, [(x1, y1), (x2, y2)], color=color, width=w)


def draw_qwen(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    """Clean geometric prism/Q emblem in indigo/purple."""
    color = pal["qwen"]
    accent = pal["qwen_accent"]
    cx, cy = 122.0, 122.0
    r_outer = 82.0
    stroke = 24

    # Regular hexagon ring (pointy-top)
    hex_pts: List[Tuple[float, float]] = []
    for k in range(7):
        ang = math.radians(k * 60.0 - 90.0)
        hex_pts.append((cx + r_outer * math.cos(ang), cy + r_outer * math.sin(ang)))
    _round_line(draw, hex_pts, color=color, width=stroke)

    # Inner faceted prism diamond
    inner_r = 30.0
    diamond = [
        (cx, cy - inner_r),
        (cx + inner_r * 0.85, cy),
        (cx, cy + inner_r),
        (cx - inner_r * 0.85, cy),
    ]
    draw.polygon(diamond, fill=accent)

    # Crisp diagonal Q tail at bottom-right
    _round_line(draw, [(154.0, 154.0), (218.0, 218.0)], color=color, width=26)


def draw_local_ai(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    """Minimal microchip / local-server emblem in crisp neutral slate / silver-white."""
    color = pal["local_ai"]
    core = pal["local_ai_core"]
    stroke = 20
    pin_w = 18

    # Outer chip body
    draw.rounded_rectangle((64, 64, 192, 192), radius=24, outline=color, width=stroke)

    # Inner processor core die
    draw.rounded_rectangle((100, 100, 156, 156), radius=10, fill=core)

    # 2 symmetric pins on each of the 4 sides
    pin_offsets = (102.0, 154.0)
    for pos in pin_offsets:
        # Top pins
        _round_line(draw, [(pos, 26.0), (pos, 60.0)], color=color, width=pin_w)
        # Bottom pins
        _round_line(draw, [(pos, 196.0), (pos, 230.0)], color=color, width=pin_w)
        # Left pins
        _round_line(draw, [(26.0, pos), (60.0, pos)], color=color, width=pin_w)
        # Right pins
        _round_line(draw, [(196.0, pos), (230.0, pos)], color=color, width=pin_w)


ICON_SPECS: Dict[str, Callable[[ImageDraw.ImageDraw, Dict[str, str]], None]] = {
    "chatgpt": draw_chatgpt,
    "gemini": draw_gemini,
    "claude": draw_claude,
    "qwen": draw_qwen,
    "local_ai": draw_local_ai,
}


def generate_all(out_root: Path = OUT_ROOT) -> int:
    """Render every PA-03 AI icon into light/ and dark/ 64x64 transparent PNGs."""
    count = 0
    for theme_name, palette in PALETTES.items():
        target_dir = out_root / theme_name
        target_dir.mkdir(parents=True, exist_ok=True)
        for name, renderer in ICON_SPECS.items():
            hi = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
            draw = ImageDraw.Draw(hi)
            renderer(draw, palette)
            lo = hi.resize((OUT_SIZE, OUT_SIZE), Image.Resampling.LANCZOS)
            lo.save(target_dir / f"{name}.png", format="PNG")
            count += 1
    return count


if __name__ == "__main__":
    written = generate_all()
    print(f"Generated {written} PA-03 icons under {OUT_ROOT}")
