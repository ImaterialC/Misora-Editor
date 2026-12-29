#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Clean-Room Priconne-Style Preview Frame Generator & Bounded PhotoImage Cache.

Generates anti-aliased rounded dialogue capsules, nameplates, pink triangle
indicators, All Script card caps, pale-blue dotted rules, and voice badges
purely via Pillow (NO-02).
"""
from __future__ import annotations

import tkinter as tk
from typing import Any, Dict, Optional, Tuple

MAX_PREVIEW_CACHE: int = 128
_PREVIEW_CACHE: Dict[Tuple[Any, ...], tk.PhotoImage] = {}


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> Tuple[int, int, int, int]:
    s = (hex_color or "#ffffff").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return (255, 255, 255, alpha)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), alpha)


def _resolve_root(master: Optional[tk.Widget]) -> Optional[tk.Misc]:
    root: Optional[tk.Misc] = master
    if root is not None:
        try:
            root = root.winfo_toplevel()
        except Exception:
            pass
    if root is None:
        root = getattr(tk, "_default_root", None)
    return root


def _cache_get(key: Tuple[Any, ...], root: Optional[tk.Misc]) -> Optional[tk.PhotoImage]:
    if key not in _PREVIEW_CACHE:
        return None
    img = _PREVIEW_CACHE[key]
    try:
        target_tk = root.tk if root else getattr(getattr(tk, "_default_root", None), "tk", None)
        if target_tk:
            target_tk.call("image", "type", str(img))
            return img
    except Exception:
        pass
    _PREVIEW_CACHE.pop(key, None)
    return None


def _cache_put(key: Tuple[Any, ...], pil_img: Any, root: Optional[tk.Misc]) -> Optional[tk.PhotoImage]:
    from PIL import ImageTk

    tk_img = ImageTk.PhotoImage(pil_img, master=root) if root else ImageTk.PhotoImage(pil_img)
    while len(_PREVIEW_CACHE) >= MAX_PREVIEW_CACHE:
        try:
            oldest_key = next(iter(_PREVIEW_CACHE))
            _PREVIEW_CACHE.pop(oldest_key, None)
        except (StopIteration, KeyError):
            break
    _PREVIEW_CACHE[key] = tk_img
    return tk_img


def get_dialogue_frame_image(width, height, window_type=1, master=None):
    """Draw the three native window silhouettes at four samples per axis."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    root = _resolve_root(master)
    w, h = max(80, int(width)), max(40, int(height))
    key = (id(root) if root else 0, "dialogue", window_type, w, h)
    cached = _cache_get(key, root)
    if cached is not None:
        return cached

    gold = "#C8A86B"
    image = Image.new("RGBA", (4 * w, 4 * h))
    draw = ImageDraw.Draw(image)
    right, bottom = image.width - 1, image.height - 1
    if window_type == 2:
        # A continuous scalloped perimeter with a pair of detached thought bubbles.
        import math
        cream = "#F7F8FC"
        edge = "#B8AA93"
        radius = min(52, h // 2)
        base = bottom - radius
        path = []
        for x, y, dx, dy in ((radius, radius, right - 2 * radius, 0),
                             (right - radius, radius, 0, base - 2 * radius),
                             (right - radius, base - radius, 2 * radius - right, 0),
                             (radius, base - radius, 0, 2 * radius - base)):
            length = abs(dx or dy)
            waves = max(2, round(length / (radius * 2.4)))
            for i in range(waves * 24):
                u = i / (waves * 24)
                offset = (radius - 6) * math.sin(math.pi * u * waves) ** 2 / length
                path.append((x + dx * u + dy * offset, y + dy * u - dx * offset))
        draw.polygon(path, fill=cream)
        draw.line(path + path[:1], fill=edge, width=6, joint="curve")
        for x, r in ((right // 5, radius // 2), (right // 5 - radius, radius // 4)):
            draw.ellipse((x - r, bottom - 2 * r, x + r, bottom), fill=cream, outline=edge, width=4)
    elif window_type == 3:
        inset = min(56, h // 2)
        path = []
        for x, y, dx, dy in ((inset, inset, right - 2 * inset, 0),
                             (right - inset, inset, 0, bottom - 2 * inset),
                             (right - inset, bottom - inset, 2 * inset - right, 0),
                             (inset, bottom - inset, 0, 2 * inset - bottom)):
            length = abs(dx or dy)
            n = max(5, round(length / 102))
            for i in range(n):
                u = i / n
                peak = u + (0.27 if i % 2 else 0.65) / n
                if dx < 0 and i == n * 3 // 4:
                    peak = u + 1.6 / n
                depth = (inset - 6) * (0.65 if i % 3 == 1 else 1) / length
                path.extend(((x + dx * u, y + dy * u),
                             (x + dx * peak + dy * depth, y + dy * peak - dx * depth)))
        draw.polygon(path, fill="white")
        draw.line(path + path[:1], fill=gold, width=6, joint="curve")
    else:
        # Clean-room Princess Connect! Re:Dive Normal dialogue frame:
        # sleek pearl-white vertical fill (#F9F7F8 -> #F2F0F3) with bronze-gold double rim.
        radius = max(16, min(72, round(image.height * 0.14)))
        grad = Image.new("RGBA", (image.width, image.height), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(grad)
        top_rgb = (249, 247, 248)
        bot_rgb = (242, 240, 243)
        denom = max(1, image.height - 1)
        for y_px in range(image.height):
            ratio = y_px / denom
            r = round(top_rgb[0] + (bot_rgb[0] - top_rgb[0]) * ratio)
            g = round(top_rgb[1] + (bot_rgb[1] - top_rgb[1]) * ratio)
            b = round(top_rgb[2] + (bot_rgb[2] - top_rgb[2]) * ratio)
            gdraw.line([(0, y_px), (right, y_px)], fill=(r, g, b, 255))
        mask = Image.new("L", (image.width, image.height), 0)
        ImageDraw.Draw(mask).rounded_rectangle((12, 12, right - 12, bottom - 12), max(4, radius - 12), fill=255)
        image.paste(grad, (0, 0), mask)
        for pad, outline, stroke in (
            (0, "#8A7153", 6),
            (5, "#DFBA85", 9),
            (13, "#9E855D", 4),
            (17, "#FFFFFF", 4),
        ):
            draw.rounded_rectangle(
                (pad, pad, right - pad, bottom - pad),
                max(4, radius - pad),
                outline=outline,
                width=stroke,
            )
    return _cache_put(key, image.resize((w, h), Image.Resampling.LANCZOS), root)



def get_dialogue_capsule_image(
    width: int,
    height: int,
    fill_hex: str = "#F8F6F0",
    border_hex: str = "#C8A86B",
    inner_rim_hex: str = "#FFFFFF",
    radius: int = 16,
    master: Optional[tk.Widget] = None,
) -> Optional[tk.PhotoImage]:
    """Generate a crisp anti-aliased rounded cream-white capsule with champagne-gold border."""
    w = max(40, int(width))
    h = max(30, int(height))
    r = max(4, min(int(radius), min(w, h) // 2 - 2))
    root = _resolve_root(master)
    key = (id(root) if root else 0, "dlg_capsule", w, h, fill_hex, border_hex, inner_rim_hex, r)
    cached = _cache_get(key, root)
    if cached is not None:
        return cached

    try:
        from PIL import Image, ImageDraw

        scale = 4
        sw, sh, sr = w * scale, h * scale, r * scale
        im = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        draw = ImageDraw.Draw(im)

        pad = scale
        draw.rounded_rectangle(
            [pad, pad, sw - pad - 1, sh - pad - 1],
            radius=sr,
            fill=_hex_to_rgba(fill_hex),
            outline=_hex_to_rgba(border_hex),
            width=max(2, int(1.5 * scale)),
        )
        inset = pad + max(3, int(2 * scale))
        draw.rounded_rectangle(
            [inset, inset, sw - inset - 1, sh - inset - 1],
            radius=max(2, sr - 2 * scale),
            outline=_hex_to_rgba(inner_rim_hex, 210),
            width=max(1, scale),
        )
        out = im.resize((w, h), Image.Resampling.LANCZOS)
        return _cache_put(key, out, root)
    except Exception:
        return None


def get_dialogue_nameplate_image(
    width: int,
    height: int,
    fill_hex: str = "#E787AE",
    border_hex: str = "#8A7153",
    radius: int = 12,
    master: Optional[tk.Widget] = None,
) -> Optional[tk.PhotoImage]:
    """Generate a game-accurate sakura-pink gradient nameplate with bronze-gold rim."""
    w = max(40, int(width))
    h = max(18, int(height))
    r = max(4, min(int(radius), min(w, h) // 2 - 1))
    root = _resolve_root(master)
    key = (id(root) if root else 0, "dlg_plate", w, h, fill_hex, border_hex, r)
    cached = _cache_get(key, root)
    if cached is not None:
        return cached

    try:
        from PIL import Image, ImageDraw

        scale = 4
        sw, sh, sr = w * scale, h * scale, r * scale
        im = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        mid_r, mid_g, mid_b, _ = _hex_to_rgba(fill_hex)
        top_rgb = (min(255, mid_r + 11), min(255, mid_g + 40), min(255, mid_b + 26))
        bot_rgb = (max(0, mid_r - 11), max(0, mid_g - 21), max(0, mid_b - 17))
        grad = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(grad)
        denom = max(1, sh - 1)
        for y_px in range(sh):
            ratio = y_px / denom
            if ratio <= 0.52:
                u = ratio / 0.52
                cr = round(top_rgb[0] + (mid_r - top_rgb[0]) * u)
                cg = round(top_rgb[1] + (mid_g - top_rgb[1]) * u)
                cb = round(top_rgb[2] + (mid_b - top_rgb[2]) * u)
            else:
                u = (ratio - 0.52) / 0.48
                cr = round(mid_r + (bot_rgb[0] - mid_r) * u)
                cg = round(mid_g + (bot_rgb[1] - mid_g) * u)
                cb = round(mid_b + (bot_rgb[2] - mid_b) * u)
            gdraw.line([(0, y_px), (sw - 1, y_px)], fill=(cr, cg, cb, 255))

        pad = scale // 2
        mask = Image.new("L", (sw, sh), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            [pad + 4, pad + 4, sw - pad - 5, sh - pad - 5],
            radius=max(2, sr - 4),
            fill=255,
        )
        im.paste(grad, (0, 0), mask)
        draw = ImageDraw.Draw(im)

        # Double bronze-gold border matching Priconne nameplate chrome
        draw.rounded_rectangle(
            [pad, pad, sw - pad - 1, sh - pad - 1],
            radius=sr,
            outline=_hex_to_rgba(border_hex),
            width=max(2, int(1.3 * scale)),
        )
        inner_pad = pad + scale
        draw.rounded_rectangle(
            [inner_pad, inner_pad, sw - inner_pad - 1, sh - inner_pad - 1],
            radius=max(2, sr - scale),
            outline=_hex_to_rgba("#DFBA85"),
            width=max(2, int(1.35 * scale)),
        )
        # Subtle symmetrical gold curl flourishes at left & right inner ends
        if w >= 120:
            curl_rgba = _hex_to_rgba("#F3D4A0", 230)
            cy = sh // 2
            arc_r = max(8, sh // 5)
            for cx, start_deg, end_deg in (
                (inner_pad + arc_r + 12, 110, 340),
                (sw - inner_pad - arc_r - 12, 200, 430),
            ):
                draw.arc(
                    [cx - arc_r, cy - arc_r, cx + arc_r, cy + arc_r],
                    start=start_deg,
                    end=end_deg,
                    fill=curl_rgba,
                    width=max(2, scale),
                )
        out = im.resize((w, h), Image.Resampling.LANCZOS)
        return _cache_put(key, out, root)
    except Exception:
        return None


def get_dialogue_triangle_image(
    size: int = 16,
    fill_hex: str = "#EF9CB9",
    outline_hex: str = "#FFFFFF",
    master: Optional[tk.Widget] = None,
) -> Optional[tk.PhotoImage]:
    """Generate an anti-aliased pink downward triangle with crisp white outline."""
    sz = max(10, int(size))
    root = _resolve_root(master)
    key = (id(root) if root else 0, "dlg_tri", sz, fill_hex, outline_hex)
    cached = _cache_get(key, root)
    if cached is not None:
        return cached

    try:
        from PIL import Image, ImageDraw

        scale = 4
        ssz = sz * scale
        im = Image.new("RGBA", (ssz, ssz), (0, 0, 0, 0))
        draw = ImageDraw.Draw(im)

        # Outer white outline triangle
        outer_pts = [
            (2 * scale, 3 * scale),
            (ssz - 2 * scale, 3 * scale),
            (ssz // 2, ssz - 2 * scale),
        ]
        draw.polygon(outer_pts, fill=_hex_to_rgba(outline_hex))

        # Inner pink fill triangle
        inner_pts = [
            (3.4 * scale, 4.1 * scale),
            (ssz - 3.4 * scale, 4.1 * scale),
            (ssz / 2.0, ssz - 3.8 * scale),
        ]
        draw.polygon(inner_pts, fill=_hex_to_rgba(fill_hex))

        out = im.resize((sz, sz), Image.Resampling.LANCZOS)
        return _cache_put(key, out, root)
    except Exception:
        return None


def get_all_script_card_top_image(
    width: int,
    height: int = 10,
    radius: int = 10,
    canvas_bg: str = "#F4F2ED",
    card_bg: str = "#FFFFFF",
    border_hex: str = "#B8BCCA",
    master: Optional[tk.Widget] = None,
) -> Optional[tk.PhotoImage]:
    """Generate top rounded cap for an All Script Preview card."""
    w = max(80, int(width))
    h = max(6, int(height))
    r = max(4, min(int(radius), h))
    root = _resolve_root(master)
    key = (id(root) if root else 0, "as_top", w, h, r, canvas_bg, card_bg, border_hex)
    cached = _cache_get(key, root)
    if cached is not None:
        return cached

    try:
        from PIL import Image, ImageDraw

        scale = 4
        sw, sh, sr = w * scale, h * scale, r * scale
        im = Image.new("RGBA", (sw, sh * 2), _hex_to_rgba(canvas_bg))
        draw = ImageDraw.Draw(im)
        draw.rounded_rectangle(
            [0, 0, sw - 1, sh * 2 - 1],
            radius=sr,
            fill=_hex_to_rgba(card_bg),
            outline=_hex_to_rgba(border_hex),
            width=max(2, scale),
        )
        top_half = im.crop((0, 0, sw, sh))
        out = top_half.resize((w, h), Image.Resampling.LANCZOS)
        return _cache_put(key, out, root)
    except Exception:
        return None


def get_all_script_card_bottom_image(
    width: int,
    height: int = 10,
    radius: int = 10,
    canvas_bg: str = "#F4F2ED",
    card_bg: str = "#FFFFFF",
    border_hex: str = "#B8BCCA",
    master: Optional[tk.Widget] = None,
) -> Optional[tk.PhotoImage]:
    """Generate bottom rounded cap for an All Script Preview card."""
    w = max(80, int(width))
    h = max(6, int(height))
    r = max(4, min(int(radius), h))
    root = _resolve_root(master)
    key = (id(root) if root else 0, "as_bot", w, h, r, canvas_bg, card_bg, border_hex)
    cached = _cache_get(key, root)
    if cached is not None:
        return cached

    try:
        from PIL import Image, ImageDraw

        scale = 4
        sw, sh, sr = w * scale, h * scale, r * scale
        im = Image.new("RGBA", (sw, sh * 2), _hex_to_rgba(canvas_bg))
        draw = ImageDraw.Draw(im)
        draw.rounded_rectangle(
            [0, 0, sw - 1, sh * 2 - 1],
            radius=sr,
            fill=_hex_to_rgba(card_bg),
            outline=_hex_to_rgba(border_hex),
            width=max(2, scale),
        )
        bot_half = im.crop((0, sh, sw, sh * 2))
        out = bot_half.resize((w, h), Image.Resampling.LANCZOS)
        return _cache_put(key, out, root)
    except Exception:
        return None


def get_all_script_dotted_rule_image(
    width: int,
    height: int = 5,
    dot_hex: str = "#B8CCE8",
    bg_hex: str = "#FFFFFF",
    master: Optional[tk.Widget] = None,
) -> Optional[tk.PhotoImage]:
    """Generate pale-blue dotted horizontal divider rule for All Script Preview cards."""
    w = max(40, int(width))
    h = max(3, int(height))
    root = _resolve_root(master)
    key = (id(root) if root else 0, "as_dot", w, h, dot_hex, bg_hex)
    cached = _cache_get(key, root)
    if cached is not None:
        return cached

    try:
        from PIL import Image, ImageDraw

        im = Image.new("RGBA", (w, h), _hex_to_rgba(bg_hex))
        draw = ImageDraw.Draw(im)
        y = h // 2
        dot_rgba = _hex_to_rgba(dot_hex)
        for x in range(0, w - 2, 5):
            draw.line([(x, y), (x + 2, y)], fill=dot_rgba, width=1)
        return _cache_put(key, im, root)
    except Exception:
        return None


def get_voice_badge_image(
    size: int = 20,
    bg_hex: str = "#4E8DF5",
    border_hex: str = "#2D599E",
    fg_hex: str = "#FFFFFF",
    master: Optional[tk.Widget] = None,
) -> Optional[tk.PhotoImage]:
    """Generate a clean-room blue circular speaker badge for voiced lines."""
    sz = max(14, int(size))
    root = _resolve_root(master)
    key = (id(root) if root else 0, "voice_badge", sz, bg_hex, border_hex, fg_hex)
    cached = _cache_get(key, root)
    if cached is not None:
        return cached

    try:
        from PIL import Image, ImageDraw

        scale = 4
        ssz = sz * scale
        im = Image.new("RGBA", (ssz, ssz), (0, 0, 0, 0))
        draw = ImageDraw.Draw(im)
        pad = scale
        draw.ellipse(
            [pad, pad, ssz - pad - 1, ssz - pad - 1],
            fill=_hex_to_rgba(bg_hex),
            outline=_hex_to_rgba(border_hex),
            width=max(2, scale),
        )
        # Speaker cone + sound waves
        fg = _hex_to_rgba(fg_hex)
        cx, cy = ssz * 0.42, ssz * 0.50
        cone = [
            (cx - 3.2 * scale, cy - 2.0 * scale),
            (cx - 1.0 * scale, cy - 2.0 * scale),
            (cx + 1.8 * scale, cy - 4.2 * scale),
            (cx + 1.8 * scale, cy + 4.2 * scale),
            (cx - 1.0 * scale, cy + 2.0 * scale),
            (cx - 3.2 * scale, cy + 2.0 * scale),
        ]
        draw.polygon(cone, fill=fg)
        draw.arc(
            [cx + 1.2 * scale, cy - 3.2 * scale, cx + 5.0 * scale, cy + 3.2 * scale],
            start=-55,
            end=55,
            fill=fg,
            width=max(2, int(1.1 * scale)),
        )
        out = im.resize((sz, sz), Image.Resampling.LANCZOS)
        return _cache_put(key, out, root)
    except Exception:
        return None


def prune_preview_cache(root_widget: Optional[tk.Widget] = None) -> int:
    """Evict cached preview PhotoImages associated with destroyed widgets or a specific root."""
    pruned = 0
    target_id = id(root_widget) if root_widget is not None else None
    dead_keys = []
    for key, img in list(_PREVIEW_CACHE.items()):
        rid = key[0]
        if target_id is not None and rid == target_id:
            dead_keys.append(key)
        else:
            try:
                target_tk = (
                    getattr(root_widget, "tk", None)
                    if root_widget
                    else getattr(getattr(tk, "_default_root", None), "tk", None)
                )
                if target_tk and hasattr(img, "_name"):
                    target_tk.call("image", "type", img._name)
            except Exception:
                dead_keys.append(key)
    for k in dead_keys:
        if _PREVIEW_CACHE.pop(k, None) is not None:
            pruned += 1
    return pruned


def clear_preview_cache() -> None:
    """Clear all cached preview PhotoImage references."""
    _PREVIEW_CACHE.clear()
