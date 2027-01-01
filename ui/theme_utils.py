"""Pure theme palettes and WCAG color math."""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, Optional

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

THEME_PRESETS: Dict[str, Dict[str, str]] = {
    "Misora Purple & White": {
        "bg_dark": "#f3eefb",
        "bg_panel": "#ffffff",
        "bg_editor": "#faf8fe",
        "border": "#d4c4ec",
        "fg_text": "#221833",
        "fg_muted": "#6b5a88",
        "misora_pink": "#7b42bc",
        "misora_pink_hover": "#9056d2",
        "misora_pink_active": "#612ea0",
        "accent_blue": "#536dfe",
        "accent_green": "#2e7d32",
        "accent_yellow": "#8e24aa",
        "highlight_bg": "#e8dbfa",
    },
    "Misora Classic (Dark)": {
        "bg_dark": "#181620",
        "bg_panel": "#211e2a",
        "bg_editor": "#14131b",
        "border": "#42394f",
        "fg_text": "#f3eef9",
        "fg_muted": "#c1b8ce",
        "misora_pink": "#d1afe6",
        "misora_pink_hover": "#ddbfef",
        "misora_pink_active": "#ad8bc9",
        "accent_blue": "#68b5f3",
        "accent_green": "#6ad18a",
        "accent_yellow": "#f5c26b",
        "highlight_bg": "#392c46",
    },
    "Midnight Violet": {
        "bg_dark": "#161224",
        "bg_panel": "#201a33",
        "bg_editor": "#130f20",
        "border": "#483b60",
        "fg_text": "#f1ecfa",
        "fg_muted": "#bfb4d2",
        "misora_pink": "#cdb1ed",
        "misora_pink_hover": "#e3c8fa",
        "misora_pink_active": "#b49bd4",
        "accent_blue": "#79c0ff",
        "accent_green": "#7ee787",
        "accent_yellow": "#e3b341",
        "highlight_bg": "#392c50",
    },
    "Clean Daylight": {
        "bg_dark": "#eceef2",
        "bg_panel": "#ffffff",
        "bg_editor": "#f8f9fb",
        "border": "#cfd5e0",
        "fg_text": "#1f2430",
        "fg_muted": "#606a7e",
        "misora_pink": "#6f42c1",
        "misora_pink_hover": "#8458d4",
        "misora_pink_active": "#5932a3",
        "accent_blue": "#0969da",
        "accent_green": "#1a7f37",
        "accent_yellow": "#9a6700",
        "highlight_bg": "#e6dcf8",
    },
}

SEARCH_HIT_PALETTE: Dict[str, Dict[str, str]] = {
    "light": {"bg": "#ffda57", "fg": "#451a03"},
    "dark": {"bg": "#ffc145", "fg": "#321800"},
}


def get_search_hit_palette(theme: Dict[str, str]) -> Dict[str, str]:
    """Return WCAG >= 4.5 readable Amber Light/Dark palette tokens for `search_hit`."""
    is_light = wcag_relative_luminance(theme.get("bg_panel", "#ffffff")) >= 0.179
    base = SEARCH_HIT_PALETTE["light" if is_light else "dark"]
    # Reserve gold for hits even when a custom theme reuses selection or overflow fills.
    bg = base["bg"]
    raw_fg = str(theme.get("search_hit_fg", "")).strip()
    fg_pref = raw_fg if HEX_COLOR_RE.match(raw_fg) else base["fg"]
    fg = _ensure_wcag_fg(fg_pref, bg, "#1a1a1a", "#ffffff", min_ratio=4.5)
    return {"bg": bg, "fg": fg}


def get_text_selection_palette(theme: Dict[str, str]) -> Dict[str, str]:
    """Return WCAG >= 4.5 selection tokens (`bg`, `fg`, `inactive_bg`) distinct from editor/highlight."""
    t = theme if isinstance(theme, dict) else {}
    bg_editor = str(t.get("bg_editor", t.get("bg_panel", "#ffffff")) or "#ffffff")
    bg_panel = str(t.get("bg_panel", bg_editor) or bg_editor)
    hl_bg = str(t.get("highlight_bg", "") or "")
    is_light = is_light_theme(bg_panel)

    if is_light:
        bg = "#b9d5ff"
        inactive_bg = "#dde7f5"
        preferred_fg = "#111827"
        fallback_bgs = ("#9ec5fe", "#a5d8ff", "#c4b5fd")
    else:
        bg = "#2b5b9e"
        inactive_bg = "#2a3447"
        preferred_fg = "#ffffff"
        fallback_bgs = ("#2563eb", "#3b5998", "#3d5a80")

    avoid = {bg_editor.lower(), bg_panel.lower(), hl_bg.lower()}
    if bg.lower() in avoid:
        for cand in fallback_bgs:
            if cand.lower() not in avoid:
                bg = cand
                break
    fg = _ensure_wcag_fg(preferred_fg, bg, "#111827", "#ffffff", min_ratio=4.5)
    return {"bg": bg, "fg": fg, "inactive_bg": inactive_bg}

# -----------------------------------------------------------------------------
# WCAG 2.1 Contrast-Safe Color Utilities (#13)
# -----------------------------------------------------------------------------
def wcag_relative_luminance(hex_color: str) -> float:
    """Compute WCAG 2.1 relative luminance in [0.0, 1.0] for a #RRGGBB hex string."""
    if not HEX_COLOR_RE.match(hex_color):
        return 0.0

    def _lin(c8: int) -> float:
        s = c8 / 255.0
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4

    r = _lin(int(hex_color[1:3], 16))
    g = _lin(int(hex_color[3:5], 16))
    b = _lin(int(hex_color[5:7], 16))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def is_light_theme(theme_or_bg: Dict[str, str] | str) -> bool:
    """Classify a theme or a single surface using the WCAG foreground crossover."""
    if isinstance(theme_or_bg, str):
        bg = theme_or_bg
    else:
        bg = theme_or_bg.get("bg_panel", theme_or_bg.get("bg_dark", "#000000"))
    return wcag_relative_luminance(bg) >= 0.179


def action_colors(theme: Dict[str, str]) -> tuple[str, str, str]:
    """Button fills are separate from the brighter accent used for text."""
    if not is_light_theme(theme):
        return "#4c3563", "#604278", "#3e2b52"
    base = theme.get("misora_pink", "#673b90")
    return base, theme.get("misora_pink_hover", base), theme.get("misora_pink_active", base)



def wcag_contrast_ratio(hex_a: str, hex_b: str) -> float:
    """Compute WCAG 2.1 contrast ratio in [1.0, 21.0] between two #RRGGBB colors."""
    la = wcag_relative_luminance(hex_a)
    lb = wcag_relative_luminance(hex_b)
    hi, lo = (la, lb) if la >= lb else (lb, la)
    return (hi + 0.05) / (lo + 0.05)


def best_contrast_fg(
    bg_hex: str,
    dark_fg: str = "#14141a",
    light_fg: str = "#ffffff",
) -> str:
    """Pick whichever of `dark_fg` or `light_fg` maximizes WCAG contrast on `bg_hex`."""
    if not HEX_COLOR_RE.match(bg_hex):
        return light_fg
    c_dark = wcag_contrast_ratio(bg_hex, dark_fg)
    c_light = wcag_contrast_ratio(bg_hex, light_fg)
    if max(c_dark, c_light) < 4.5:
        return "#000000" if is_light_theme(bg_hex) else "#ffffff"
    return light_fg if c_light >= c_dark else dark_fg


def _ensure_wcag_fg(
    preferred_hex: str,
    bg_hex: str,
    dark_fg: str = "#14141a",
    light_fg: str = "#ffffff",
    min_ratio: float = 4.5,
    *,
    fallback_fn: Optional[Callable[[str, str, str], str]] = None,
) -> str:
    """Return `preferred_hex` if it achieves >= `min_ratio` on `bg_hex`, else fallback contrast pick."""
    if HEX_COLOR_RE.match(preferred_hex) and HEX_COLOR_RE.match(bg_hex):
        if wcag_contrast_ratio(preferred_hex, bg_hex) >= min_ratio:
            return preferred_hex
    resolver = fallback_fn if callable(fallback_fn) else best_contrast_fg
    picked = resolver(bg_hex, dark_fg, light_fg)
    if (
        HEX_COLOR_RE.match(bg_hex)
        and (
            not isinstance(picked, str)
            or not HEX_COLOR_RE.match(picked)
            or wcag_contrast_ratio(picked, bg_hex) < min_ratio
        )
    ):
        return best_contrast_fg(bg_hex, "#000000", "#ffffff")
    return picked


def _wcag_muted_fg(
    muted_hex: str,
    bg_hex: str,
    fallback_fg: str,
    min_ratio: float = 4.6,
) -> str:
    """Adjust `muted_hex` toward `fallback_fg` only as needed to reach WCAG `min_ratio` on `bg_hex`."""
    if not (HEX_COLOR_RE.match(muted_hex) and HEX_COLOR_RE.match(bg_hex) and HEX_COLOR_RE.match(fallback_fg)):
        return fallback_fg
    if wcag_contrast_ratio(muted_hex, bg_hex) >= min_ratio:
        return muted_hex
    mr, mg, mb = int(muted_hex[1:3], 16), int(muted_hex[3:5], 16), int(muted_hex[5:7], 16)
    fr, fg_c, fb = int(fallback_fg[1:3], 16), int(fallback_fg[3:5], 16), int(fallback_fg[5:7], 16)
    for step in range(1, 21):
        alpha = step / 20.0
        cand = f"#{int(mr + (fr - mr) * alpha):02x}{int(mg + (fg_c - mg) * alpha):02x}{int(mb + (fb - mb) * alpha):02x}"
        if wcag_contrast_ratio(cand, bg_hex) >= min_ratio:
            return cand
    return fallback_fg


def blend_hex_color(base_hex: str, tint_hex: str, alpha: float) -> str:
    """Linearly blend `base_hex` toward `tint_hex` by `alpha` clamped to [0.0, 1.0]."""
    if not (HEX_COLOR_RE.match(base_hex) and HEX_COLOR_RE.match(tint_hex)):
        return base_hex
    a = max(0.0, min(1.0, float(alpha)))
    br, bg_c, bb = int(base_hex[1:3], 16), int(base_hex[3:5], 16), int(base_hex[5:7], 16)
    tr, tg, tb = int(tint_hex[1:3], 16), int(tint_hex[3:5], 16), int(tint_hex[5:7], 16)
    r = max(0, min(255, int(round(br + (tr - br) * a))))
    g = max(0, min(255, int(round(bg_c + (tg - bg_c) * a))))
    b = max(0, min(255, int(round(bb + (tb - bb) * a))))
    return f"#{r:02x}{g:02x}{b:02x}"


def contrast_safe_accent_fg(accent_hex: str, bg_hex: str, min_ratio: float = 4.5) -> str:
    """Preserve the accent when possible, otherwise shade or tint it to meet contrast."""
    if wcag_contrast_ratio(accent_hex, bg_hex) >= min_ratio:
        return accent_hex
    target = "#000000" if is_light_theme(bg_hex) else "#ffffff"
    for step in range(1, 101):
        candidate = blend_hex_color(accent_hex, target, step / 100)
        if wcag_contrast_ratio(candidate, bg_hex) >= min_ratio:
            return candidate
    return target


def get_all_script_card_palette(
    theme: Dict[str, str],
    *,
    is_active: bool,
    is_selected: bool,
) -> Dict[str, Any]:
    """Return distinct WCAG-safe visual tokens for All Script card states (WISH-09 / T-10).

    States:
      - Normal (inactive, unselected): bg_panel fill, 1px border
      - Active Pointer only: highlight_bg fill, 2px misora_pink border
      - Selected only: cool-blue sel_bg fill, sel_rail_bg left rail, 1px accent_blue border
      - Active Pointer + Selected: highlight_bg fill, 2px misora_pink border,
        sel_rail_bg left rail stripe, accent_blue body border
    """
    bg_panel = theme.get("bg_panel", "#ffffff")
    hl_bg = theme.get("highlight_bg", bg_panel)
    accent_pink = theme.get("misora_pink", "#7b42bc")
    accent_blue = theme.get("accent_blue", "#536dfe")
    border = theme.get("border", "#d4c4ec")
    is_light = wcag_relative_luminance(bg_panel) >= 0.179

    sel_bg = blend_hex_color(bg_panel, accent_blue, 0.14 if is_light else 0.22)
    sel_rail_bg = blend_hex_color(bg_panel, accent_blue, 0.24 if is_light else 0.34)
    def distinct(color, *used):
        # At most len(used) consecutive 24-bit values can collide.
        occupied = {value.lower() for value in used}
        for step in range(len(used) + 1):
            candidate = f"#{(int(color[1:], 16) + step) % 0x1000000:06x}"
            if candidate not in occupied:
                return candidate

    if sel_bg.lower() in {bg_panel.lower(), hl_bg.lower()}:
        sel_bg = distinct(blend_hex_color(bg_panel, "#3b82f6", 0.18 if is_light else 0.28), bg_panel, hl_bg)
    if sel_rail_bg.lower() in {bg_panel.lower(), hl_bg.lower(), sel_bg.lower()}:
        sel_rail_bg = distinct(blend_hex_color(bg_panel, "#2563eb", 0.28 if is_light else 0.40),
                               bg_panel, hl_bg, sel_bg)

    if is_active and is_selected:
        card_bg = hl_bg
        hdr_bg = hl_bg
        rail_bg = sel_rail_bg
        border_col = accent_pink
        border_w = 2
        body_border = accent_blue
    elif is_active:
        card_bg = hl_bg
        hdr_bg = hl_bg
        rail_bg = hl_bg
        border_col = accent_pink
        border_w = 2
        body_border = border
    elif is_selected:
        card_bg = sel_bg
        hdr_bg = sel_bg
        rail_bg = sel_rail_bg
        border_col = accent_blue
        border_w = 1
        body_border = accent_blue
    else:
        card_bg = bg_panel
        hdr_bg = bg_panel
        rail_bg = bg_panel
        border_col = border
        border_w = 1
        body_border = border

    return {
        "card_bg": card_bg,
        "fg": best_contrast_fg(card_bg, theme.get("fg_text", "#14141a")),
        "rail_fg": best_contrast_fg(rail_bg, theme.get("fg_text", "#14141a")),
        "hdr_bg": hdr_bg,
        "rail_bg": rail_bg,
        "border_col": border_col,
        "border_w": border_w,
        "body_border": body_border,
        "sel_bg": sel_bg,
        "sel_rail_bg": sel_rail_bg,
    }
