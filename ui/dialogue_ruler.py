"""Viewport-limited reference scale for the clean Dialogue canvas."""
from __future__ import annotations

from core.ruler_tiers import PROFILE_CALIBRATED_S23_NORMAL, digit_sample


def bind_zone_help(canvas, origin, font, clean):
    """Show a static viewport scale at the drawing origin, independent of Text xview."""
    from ui.widgets import create_tooltip

    canvas._tier_zones = [(origin + font.measure(digit_sample(s.digits)), s)
                          for s in PROFILE_CALIBRATED_S23_NORMAL.steps]
    if hasattr(canvas, "_tier_help"):
        return
    tip = canvas._tier_help = create_tooltip(canvas, "Dialogue ruler", 350)

    def update(event):
        step = next((s for end, s in canvas._tier_zones if event.x <= end), None)
        zone = (f"Up to {step.digits}d · {step.lines}L · q{step.q}" if step
                else "Beyond 144d · outside the calibrated range")
        title = "Normal, Size 23" if clean else "All Script · Dialogue reference only"
        tip.set_text(f"{title} — {zone}\n"
                     "Digit equivalents × lines. The tighter limit sets the scale.\n"
                     "57d/3L · 60d/3L · 67d/4L · 72d/4L · 96d/5L · 115d/5L · 144d/6L\n"
                     "Amber past 57d, red past 60d. Underlines mark lines 4 and up.")

    canvas.bind("<Enter>", update, add="+")
    canvas.bind("<Motion>", update, add="+")



def draw_calibrated_ruler(canvas, origin, widths, result, palette, font, selector) -> bool:
    if getattr(result, "profile_id", None) != PROFILE_CALIBRATED_S23_NORMAL.profile_id:
        return False
    width, height = canvas.winfo_width(), canvas.winfo_height()
    if not canvas.winfo_ismapped() or width <= origin + 2 or height < 6 or not widths:
        return False
    steps = PROFILE_CALIBRATED_S23_NORMAL.steps
    positions = {s.digits: origin + widths[s.digits] for s in steps if s.digits in widths}
    cap = result.effective_limit_digits
    if (cap is not None and cap not in positions) or len(positions) != len(steps):
        return False
    lane = height - 2
    bounds = []
    if selector is not None and canvas.itemcget(selector, "state") != "hidden":
        box = canvas.bbox(selector)
        if box:
            bounds.append(box)
    tiers = {s.digits: s.tier for s in steps}
    left = origin
    for step in steps:
        right = min(width, positions[step.digits])
        if left < right:
            canvas.create_rectangle(left, 0, right, height, outline="",
                                    fill=palette[step.tier]["band"], tags="reference_band")
        left = right
    if cap is not None and positions[57] < min(positions[cap], width):
        canvas.create_rectangle(positions[57], lane, min(width, positions[cap]), height,
                                outline="", fill=palette[tiers[cap]]["hl_fg"], tags="extension")

    ticks = set()
    for digits, x in positions.items():
        if x >= width:
            continue
        active = cap is not None and digits == cap
        color = palette[tiers[digits]]["hl_fg"]
        canvas.create_rectangle(max(origin, x - int(active)), 0 if active else lane - 5,
                                x + 1, lane, fill=color, outline="", tags="boundary")
        ticks.add(x)
    decades = []
    for digits in range(5, 145, 5):
        if digits in positions:
            continue
        x = origin + font.measure(digit_sample(digits))
        if x >= width or x in ticks:
            continue
        ticks.add(x)
        tier = next(s.tier for s in steps if digits <= s.digits)
        color = palette[tier]["hl_fg"]
        canvas.create_rectangle(x, lane - (4 if digits % 10 == 0 else 2),
                                x + 1, lane, fill=color, outline="", tags="minor_tick")
        if digits % 10 == 0:
            decades.append(digits)
            tiers[digits] = tier
            positions[digits] = x

    label_digits = [57, 60, *((cap,) if cap is not None else ()), *widths, *decades]
    for digits in dict.fromkeys(label_digits):
        x = positions.get(digits)
        tier = tiers.get(digits)
        if x is None or tier is None or x >= width:
            continue
        label = "57d" if digits == 57 else str(digits)
        color = palette[tier]["hl_fg"]
        weight = "bold" if digits in widths else "normal"
        item = canvas.create_text(x - 2, 0, text=label, anchor="ne", fill=color,
                                  font=("Segoe UI", -min(12, lane - 2), weight), tags="ruler_label")
        box = canvas.bbox(item)
        if (not box or box[0] < origin or box[2] > width or box[1] < 0 or box[3] > lane
                or any(box[0] < b[2] + 2 and box[2] + 2 > b[0]
                       and box[1] < b[3] + 2 and box[3] + 2 > b[1] for b in bounds)):
            canvas.delete(item)
        else:
            bounds.append(box)
    if selector is not None:
        canvas.tag_raise(selector)
    return True
