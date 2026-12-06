#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic Pillow supersampled vector-to-PNG generator for PA-01 icons.

Draws clean flat vector line-art icons on a shared 256x256 coordinate grid and
downscales via LANCZOS to 64x64 RGBA PNGs under:
  - assets/icons/pa01/light/<name>.png
  - assets/icons/pa01/dark/<name>.png

Legacy PNGs directly under assets/icons/ are never overwritten (DEC-04).
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Callable, Dict, Iterable, Sequence, Tuple

from PIL import Image, ImageDraw

CANVAS = 256
OUT_SIZE = 64
PAD = 32
STROKE = 20
STROKE_THIN = 16
RADIUS = 24

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_ROOT = REPO_ROOT / "assets" / "icons" / "pa01"

PALETTES: Dict[str, Dict[str, str]] = {
    "light": {
        "primary": "#221833",
        "accent": "#7b42bc",
        "muted": "#6b5a88",
        "inner": "#ffffff",
        "swatch_red": "#d93b6a",
        "swatch_blue": "#3d66e8",
        "swatch_green": "#2e7d32",
    },
    "dark": {
        "primary": "#f3eefb",
        "accent": "#c49dff",
        "muted": "#a99bc2",
        "inner": "#1f172e",
        "swatch_red": "#ff7da7",
        "swatch_blue": "#79b8ff",
        "swatch_green": "#6ad18a",
    },
}


def _cap(draw: ImageDraw.ImageDraw, x: float, y: float, r: float, color: str) -> None:
    draw.ellipse((x - r, y - r, x + r, y + r), fill=color)


def _round_line(
    draw: ImageDraw.ImageDraw,
    pts: Sequence[Tuple[float, float]],
    color: str,
    width: int = STROKE,
) -> None:
    if len(pts) < 2:
        return
    draw.line(list(pts), fill=color, width=width, joint="curve")
    r = width / 2.0
    for x, y in pts:
        _cap(draw, x, y, r, color)


def _round_arc(
    draw: ImageDraw.ImageDraw,
    bbox: Tuple[float, float, float, float],
    start_deg: float,
    end_deg: float,
    color: str,
    width: int = STROKE,
) -> None:
    draw.arc(bbox, start=start_deg, end=end_deg, fill=color, width=width)
    cx = (bbox[0] + bbox[2]) / 2.0
    cy = (bbox[1] + bbox[3]) / 2.0
    rx = (bbox[2] - bbox[0]) / 2.0 - width / 2.0
    ry = (bbox[3] - bbox[1]) / 2.0 - width / 2.0
    r = width / 2.0
    for deg in (start_deg, end_deg):
        rad = math.radians(deg)
        _cap(draw, cx + rx * math.cos(rad), cy + ry * math.sin(rad), r, color)


def _arrow_head(
    draw: ImageDraw.ImageDraw,
    tip: Tuple[float, float],
    wing1: Tuple[float, float],
    wing2: Tuple[float, float],
    color: str,
    width: int = STROKE,
) -> None:
    _round_line(draw, [wing1, tip, wing2], color=color, width=width)


# ---------------------------------------------------------------------------
# Row 1 icons
# ---------------------------------------------------------------------------
def draw_lock_open(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    draw.rounded_rectangle((46, 114, 210, 224), radius=24, outline=p, width=STROKE)
    # Open shackle on left, raised and detached on right
    _round_arc(draw, (78, 32, 178, 134), 180, 345, color=p, width=STROKE)
    _round_line(draw, [(78, 84), (78, 114)], color=p, width=STROKE)
    _cap(draw, 128, 169, 14, p)


def draw_lock_closed(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    a = pal["accent"]
    inn = pal["inner"]
    _round_arc(draw, (78, 32, 178, 134), 180, 360, color=p, width=STROKE)
    _round_line(draw, [(78, 82), (78, 114)], color=p, width=STROKE)
    _round_line(draw, [(178, 82), (178, 114)], color=p, width=STROKE)
    draw.rounded_rectangle((46, 110, 210, 224), radius=24, fill=a, outline=p, width=STROKE_THIN)
    _cap(draw, 128, 160, 15, inn)
    _round_line(draw, [(128, 162), (128, 190)], color=inn, width=16)


def draw_mode_dialogue(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    draw.rounded_rectangle((36, 44, 220, 178), radius=28, outline=p, width=STROKE)
    # Bubble tail
    _round_line(draw, [(76, 178), (62, 218), (118, 178)], color=p, width=STROKE)
    # Two dialogue lines inside
    _round_line(draw, [(74, 94), (182, 94)], color=p, width=STROKE_THIN)
    _round_line(draw, [(74, 130), (150, 130)], color=p, width=STROKE_THIN)


def draw_mode_all_script(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    # Back bubble (top-right)
    _round_line(draw, [(96, 62), (96, 44), (218, 44), (218, 138), (192, 138)], color=p, width=STROKE_THIN)
    # Front bubble (bottom-left)
    draw.rounded_rectangle((34, 86, 184, 194), radius=24, outline=p, width=STROKE)
    _round_line(draw, [(68, 194), (54, 222), (104, 194)], color=p, width=STROKE)
    _round_line(draw, [(66, 126), (152, 126)], color=p, width=STROKE_THIN)
    _round_line(draw, [(66, 156), (132, 156)], color=p, width=STROKE_THIN)


def draw_preview_on(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    a = pal["accent"]
    _round_arc(draw, (28, 66, 228, 220), 205, 335, color=p, width=STROKE)
    _round_arc(draw, (28, 36, 228, 190), 25, 155, color=p, width=STROKE)
    draw.ellipse((94, 94, 162, 162), outline=a, width=STROKE)
    _cap(draw, 128, 128, 16, p)


def draw_preview_off(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    _round_arc(draw, (28, 66, 228, 220), 205, 335, color=p, width=STROKE)
    _round_arc(draw, (28, 36, 228, 190), 25, 155, color=p, width=STROKE)
    _round_line(draw, [(46, 206), (210, 50)], color=p, width=STROKE)


def draw_nav_prev(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    _round_line(draw, [(160, 52), (84, 128), (160, 204)], color=p, width=24)


def draw_nav_next(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    _round_line(draw, [(96, 52), (172, 128), (96, 204)], color=p, width=24)


# ---------------------------------------------------------------------------
# Row 2 icons
# ---------------------------------------------------------------------------
def draw_pin_off(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    # Tilted pushpin outline
    _round_line(draw, [(118, 42), (214, 138)], color=p, width=STROKE)
    _round_line(draw, [(134, 58), (98, 118), (64, 132), (124, 192), (138, 158), (198, 122)], color=p, width=STROKE_THIN)
    _round_line(draw, [(94, 162), (44, 212)], color=p, width=STROKE)


def draw_pin_on(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    a = pal["accent"]
    # Upright filled pushpin
    draw.polygon([(128, 44), (174, 44), (164, 114), (196, 144), (60, 144), (92, 114), (82, 44)], fill=a, outline=p)
    _round_line(draw, [(82, 44), (174, 44)], color=p, width=STROKE)
    _round_line(draw, [(60, 144), (196, 144)], color=p, width=STROKE)
    _round_line(draw, [(86, 44), (94, 114), (62, 144)], color=p, width=STROKE_THIN)
    _round_line(draw, [(170, 44), (162, 114), (194, 144)], color=p, width=STROKE_THIN)
    _round_line(draw, [(128, 144), (128, 222)], color=p, width=STROKE)


def draw_voice_cue(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    a = pal["accent"]
    # Speaker cone
    _round_line(
        draw,
        [(40, 102), (78, 102), (128, 56), (128, 200), (78, 154), (40, 154), (40, 102)],
        color=p,
        width=STROKE_THIN,
    )
    # Sound waves
    _round_arc(draw, (124, 80, 184, 176), 305, 55, color=a, width=STROKE_THIN)
    _round_arc(draw, (144, 52, 224, 204), 310, 50, color=a, width=STROKE_THIN)


# ---------------------------------------------------------------------------
# Row 3 icons (all on identical 256x256 grid -> uniform 16x16 / 20x20 render)
# ---------------------------------------------------------------------------
def draw_text_select_all(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    a = pal["accent"]
    # Four corner brackets
    _round_line(draw, [(40, 82), (40, 40), (82, 40)], color=p, width=STROKE)
    _round_line(draw, [(174, 40), (216, 40), (216, 82)], color=p, width=STROKE)
    _round_line(draw, [(40, 174), (40, 216), (82, 216)], color=p, width=STROKE)
    _round_line(draw, [(174, 216), (216, 216), (216, 174)], color=p, width=STROKE)
    # Three text lines
    _round_line(draw, [(78, 86), (178, 86)], color=a, width=STROKE_THIN)
    _round_line(draw, [(78, 128), (178, 128)], color=a, width=STROKE_THIN)
    _round_line(draw, [(78, 170), (150, 170)], color=a, width=STROKE_THIN)


def draw_text_cut(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    # Two handle rings
    draw.ellipse((40, 152, 106, 218), outline=p, width=STROKE_THIN)
    draw.ellipse((150, 152, 216, 218), outline=p, width=STROKE_THIN)
    # Crossed blades
    _round_line(draw, [(92, 162), (190, 46)], color=p, width=STROKE_THIN)
    _round_line(draw, [(164, 162), (66, 46)], color=p, width=STROKE_THIN)


def draw_text_copy(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    # Back sheet (top-left)
    _round_line(draw, [(44, 166), (44, 38), (162, 38)], color=p, width=STROKE_THIN)
    # Front sheet (bottom-right)
    draw.rounded_rectangle((84, 74, 212, 218), radius=18, outline=p, width=STROKE_THIN)
    _round_line(draw, [(114, 122), (182, 122)], color=p, width=14)
    _round_line(draw, [(114, 160), (168, 160)], color=p, width=14)


def draw_text_paste(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    a = pal["accent"]
    # Clipboard frame
    draw.rounded_rectangle((50, 56, 206, 222), radius=20, outline=p, width=STROKE_THIN)
    # Top clip
    draw.rounded_rectangle((88, 34, 168, 74), radius=12, fill=a, outline=p, width=14)
    # Inner lines
    _round_line(draw, [(86, 118), (170, 118)], color=p, width=14)
    _round_line(draw, [(86, 156), (170, 156)], color=p, width=14)
    _round_line(draw, [(86, 192), (140, 192)], color=p, width=14)


def draw_box_sel_none(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    draw.rounded_rectangle((40, 40, 216, 216), radius=28, outline=p, width=STROKE)


def draw_box_sel_partial(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    a = pal["accent"]
    inn = pal["inner"]
    draw.rounded_rectangle((40, 40, 216, 216), radius=28, fill=a, outline=p, width=12)
    _round_line(draw, [(78, 128), (178, 128)], color=inn, width=24)


def draw_box_sel_all(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    a = pal["accent"]
    inn = pal["inner"]
    draw.rounded_rectangle((40, 40, 216, 216), radius=28, fill=a, outline=p, width=12)
    _round_line(draw, [(74, 130), (112, 170), (184, 88)], color=inn, width=24)


def draw_box_cut(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    a = pal["accent"]
    # Rounded dialogue box outline (top-left)
    _round_line(draw, [(168, 114), (168, 42), (38, 42), (38, 174), (104, 174)], color=p, width=STROKE_THIN)
    # Bold scissors at bottom-right
    draw.ellipse((116, 166, 162, 212), outline=a, width=16)
    draw.ellipse((174, 166, 220, 212), outline=a, width=16)
    _round_line(draw, [(154, 170), (208, 100)], color=a, width=16)
    _round_line(draw, [(182, 170), (128, 100)], color=a, width=16)


def draw_box_copy(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    a = pal["accent"]
    # Back box
    _round_line(draw, [(40, 166), (40, 40), (166, 40)], color=p, width=STROKE_THIN)
    # Front box (clean empty box to contrast with lined text_copy)
    draw.rounded_rectangle((82, 82, 216, 216), radius=24, outline=a, width=STROKE)


def draw_box_insert(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    a = pal["accent"]
    # Box frame
    draw.rounded_rectangle((38, 50, 218, 218), radius=24, outline=p, width=STROKE_THIN)
    # Bold '+' insert mark centered inside
    _round_line(draw, [(128, 92), (128, 176)], color=a, width=STROKE)
    _round_line(draw, [(86, 134), (170, 134)], color=a, width=STROKE)


def draw_box_replace(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    a = pal["accent"]
    # Outer box corners
    _round_line(draw, [(40, 92), (40, 42), (90, 42)], color=p, width=STROKE_THIN)
    _round_line(draw, [(166, 214), (216, 214), (216, 164)], color=p, width=STROKE_THIN)
    # Two curved swap arrows
    _round_arc(draw, (64, 58, 192, 186), 205, 345, color=a, width=STROKE_THIN)
    _arrow_head(draw, (194, 104), (166, 86), (196, 70), color=a, width=STROKE_THIN)
    _round_arc(draw, (64, 70, 192, 198), 25, 165, color=p, width=STROKE_THIN)
    _arrow_head(draw, (62, 152), (90, 170), (60, 186), color=p, width=STROKE_THIN)


def draw_undo(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    _round_arc(draw, (60, 78, 216, 224), 240, 360, color=p, width=STROKE)
    _round_line(draw, [(58, 92), (144, 92)], color=p, width=STROKE)
    _arrow_head(draw, (50, 92), (96, 48), (96, 136), color=p, width=STROKE)


def draw_redo(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    _round_arc(draw, (40, 78, 196, 224), 180, 300, color=p, width=STROKE)
    _round_line(draw, [(112, 92), (198, 92)], color=p, width=STROKE)
    _arrow_head(draw, (206, 92), (160, 48), (160, 136), color=p, width=STROKE)


# ---------------------------------------------------------------------------
# Row 4 icons
# ---------------------------------------------------------------------------
def draw_player(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    # Head
    draw.ellipse((86, 40, 170, 124), outline=p, width=STROKE)
    # Shoulders arc
    _round_arc(draw, (48, 138, 208, 260), 185, 355, color=p, width=STROKE)


def draw_palette(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    p = pal["primary"]
    # Outer palette circle-oval with subtle cutaway at bottom-right
    _round_arc(draw, (38, 42, 218, 214), 55, 345, color=p, width=STROKE_THIN)
    _round_line(draw, [(210, 108), (166, 134), (176, 186)], color=p, width=STROKE_THIN)
    # Three paint dots
    _cap(draw, 94, 102, 16, pal["swatch_red"])
    _cap(draw, 146, 86, 16, pal["swatch_blue"])
    _cap(draw, 96, 158, 16, pal["swatch_green"])


def draw_grad(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    """Flat stepped vertical gradient bars inside a rounded frame."""
    p = pal["primary"]
    # Three stepped horizontal color bars inside a clean rounded container
    draw.rounded_rectangle((46, 52, 210, 94), radius=10, fill=pal["swatch_red"])
    draw.rounded_rectangle((46, 106, 210, 148), radius=10, fill=pal["accent"])
    draw.rounded_rectangle((46, 160, 210, 202), radius=10, fill=pal["swatch_blue"])
    draw.rounded_rectangle((36, 40, 220, 214), radius=24, outline=p, width=STROKE_THIN)


def draw_ruby(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    """Furigana representation: small superscript ruby strokes above a horizontal base bar (====)."""
    p = pal["primary"]
    a = pal["accent"]
    # Small furigana strokes/dots at top
    _round_line(draw, [(60, 68), (106, 68)], color=a, width=22)
    _round_line(draw, [(150, 68), (196, 68)], color=a, width=22)
    # Bold horizontal base bar (====)
    _round_line(draw, [(40, 136), (216, 136)], color=p, width=22)
    _round_line(draw, [(40, 186), (216, 186)], color=p, width=22)


def draw_fmt_sub(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    """Crisp X₂ subscript icon."""
    p = pal["primary"]
    a = pal["accent"]
    _round_line(draw, [(40, 52), (130, 162)], color=p, width=22)
    _round_line(draw, [(130, 52), (40, 162)], color=p, width=22)
    # Subscript '2' at bottom-right
    _round_line(
        draw,
        [(154, 148), (172, 134), (200, 134), (216, 148), (214, 168), (154, 212), (218, 212)],
        color=a,
        width=18,
    )


def draw_fmt_sup(draw: ImageDraw.ImageDraw, pal: Dict[str, str]) -> None:
    """Crisp X² superscript icon."""
    p = pal["primary"]
    a = pal["accent"]
    _round_line(draw, [(40, 94), (130, 204)], color=p, width=22)
    _round_line(draw, [(130, 94), (40, 204)], color=p, width=22)
    # Superscript '2' at top-right
    _round_line(
        draw,
        [(154, 56), (172, 42), (200, 42), (216, 56), (214, 76), (154, 120), (218, 120)],
        color=a,
        width=18,
    )


ICON_SPECS: Dict[str, Callable[[ImageDraw.ImageDraw, Dict[str, str]], None]] = {
    # Row 1
    "lock_open": draw_lock_open,
    "lock_closed": draw_lock_closed,
    "mode_dialogue": draw_mode_dialogue,
    "mode_all_script": draw_mode_all_script,
    "preview_on": draw_preview_on,
    "preview_off": draw_preview_off,
    "nav_prev": draw_nav_prev,
    "nav_next": draw_nav_next,
    # Row 2
    "pin_off": draw_pin_off,
    "pin_on": draw_pin_on,
    "voice_cue": draw_voice_cue,
    # Row 3
    "text_select_all": draw_text_select_all,
    "text_cut": draw_text_cut,
    "text_copy": draw_text_copy,
    "text_paste": draw_text_paste,
    "box_sel_none": draw_box_sel_none,
    "box_sel_partial": draw_box_sel_partial,
    "box_sel_all": draw_box_sel_all,
    "box_cut": draw_box_cut,
    "box_copy": draw_box_copy,
    "box_insert": draw_box_insert,
    "box_replace": draw_box_replace,
    "undo": draw_undo,
    "redo": draw_redo,
    # Row 4
    "player": draw_player,
    "palette": draw_palette,
    "grad": draw_grad,
    "ruby": draw_ruby,
    "fmt_sub": draw_fmt_sub,
    "fmt_sup": draw_fmt_sup,
}


def generate_all(out_root: Path = OUT_ROOT) -> int:
    """Render every PA-01 vector icon into light/ and dark/ 64x64 transparent PNGs."""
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
    print(f"Generated {written} PA-01 icons under {OUT_ROOT}")
