"""Pure Win32/Tk display geometry and DPI helpers."""
from __future__ import annotations

import ctypes
import re
import sys
import tkinter as tk
from typing import Any, Callable, Optional, Tuple

def _get_work_area(x: int, y: int, fallback_widget: Optional[tk.Widget] = None) -> Tuple[int, int, int, int]:
    """Return (work_left, work_top, work_right, work_bottom) for the monitor containing (x, y).

    Uses Win32 MonitorFromPoint/GetMonitorInfoW on Windows with explicit ctypes
    prototypes (use_last_error=True) for taskbar-excluded multi-monitor bounds.
    Falls back to Tk primary screen dimensions (not per-monitor/taskbar-excluded)
    when non-Windows, Win32 DLL is unavailable, or Win32 API returns failure.
    ZERO changes to DPI awareness (Rule 23).
    """
    if sys.platform == "win32":
        from ctypes import wintypes as _wt

        class _RECT(ctypes.Structure):
            _fields_ = [
                ("left", _wt.LONG),
                ("top", _wt.LONG),
                ("right", _wt.LONG),
                ("bottom", _wt.LONG),
            ]

        class _MONITORINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", _wt.DWORD),
                ("rcMonitor", _RECT),
                ("rcWork", _RECT),
                ("dwFlags", _wt.DWORD),
            ]

        try:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
        except OSError:
            user32 = None

        if user32 is not None:
            hmonitor_type = getattr(_wt, "HMONITOR", _wt.HANDLE)
            monitor_from_point = user32.MonitorFromPoint
            monitor_from_point.argtypes = [_wt.POINT, _wt.DWORD]
            monitor_from_point.restype = hmonitor_type

            get_monitor_info = user32.GetMonitorInfoW
            get_monitor_info.argtypes = [hmonitor_type, ctypes.POINTER(_MONITORINFO)]
            get_monitor_info.restype = _wt.BOOL

            pt = _wt.POINT(int(x), int(y))
            hmon = monitor_from_point(pt, 2)  # MONITOR_DEFAULTTONEAREST = 2
            if hmon:
                mi = _MONITORINFO()
                mi.cbSize = ctypes.sizeof(_MONITORINFO)
                if get_monitor_info(hmon, ctypes.byref(mi)):
                    r = mi.rcWork
                    return (int(r.left), int(r.top), int(r.right), int(r.bottom))
    try:
        if fallback_widget is not None:
            sw = int(fallback_widget.winfo_screenwidth() or 1920)
            sh = int(fallback_widget.winfo_screenheight() or 1080)
            return (0, 0, sw, sh)
    except (tk.TclError, ValueError, TypeError, AttributeError):
        pass
    return (0, 0, 1920, 1080)

def init_process_dpi_awareness() -> None:
    """Set process DPI awareness once at application startup before creating Tk root (Rule 23).

    Ensures consistent rendering scale across displays without mutating process DPI
    awareness dynamically during GUI execution.
    """
    if sys.platform != "win32":
        return
    try:
        # Try SetProcessDpiAwarenessContext (Windows 10 1703+)
        # -2 = DPI_AWARENESS_CONTEXT_SYSTEM_AWARE
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-2))
    except Exception:
        try:
            # Fallback to shcore (Windows 8.1+)
            # 1 = PROCESS_SYSTEM_DPI_AWARE
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                # Fallback to user32 (Vista+)
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


def _parse_tk_geometry(geom_str: str) -> Optional[Tuple[int, int, int, int]]:
    """Keep the signed four-value facade for callers that do not need edge anchoring."""
    parsed = _parse_tk_geometry_detailed(geom_str)
    return parsed[:4] if parsed is not None else None


def _parse_tk_geometry_detailed(geom_str: str) -> Optional[Tuple[int, int, int, int, bool, bool]]:
    """Retain bare minus signs (including -0) separately from absolute +-N coordinates."""
    if not isinstance(geom_str, str) or not geom_str.strip():
        return None
    m = re.match(
        r"^\s*(\d+)x(\d+)(?:\+([+-]?\d+)|(-\d+))(?:\+([+-]?\d+)|(-\d+))\s*$",
        geom_str,
    )
    if not m:
        return None
    w = int(m.group(1))
    h = int(m.group(2))
    if w <= 0 or h <= 0:
        return None
    x = int(m.group(3) if m.group(3) is not None else m.group(4))
    y = int(m.group(5) if m.group(5) is not None else m.group(6))
    return w, h, x, y, m.group(4) is not None, m.group(6) is not None


def _resolve_persistable_window_geometry(app_obj: Any) -> str:
    """Resolve main-window geometry for persistence, keeping _saved_geometry when minimized/withdrawn/degenerate (MAP-042)."""
    fallback = getattr(app_obj, "_saved_geometry", "")
    fallback_str = fallback.strip() if isinstance(fallback, str) else ""
    try:
        state_fn = getattr(app_obj, "state", None)
        cur_state = state_fn() if callable(state_fn) else "normal"
    except Exception:
        cur_state = "normal"
    if isinstance(cur_state, str) and cur_state in ("iconic", "withdrawn"):
        return fallback_str
    geom_fn = getattr(app_obj, "geometry", None)
    if not callable(geom_fn):
        return fallback_str
    try:
        cur_geom = geom_fn()
    except Exception:
        return fallback_str
    if not isinstance(cur_geom, str):
        return fallback_str
    parsed = _parse_tk_geometry(cur_geom)
    if parsed is None:
        return fallback_str
    gw, gh, gx, gy = parsed
    if gw < 200 or gh < 150 or gx <= -30000 or gy <= -30000:
        return fallback_str
    clean_geom = cur_geom.strip()
    try:
        app_obj._saved_geometry = clean_geom
    except Exception:
        pass
    return clean_geom


def sanitize_window_geometry(
    geom_str: str,
    screen_w: int,
    screen_h: int,
    work_area: Optional[Tuple[int, int, int, int]] = None,
    work_area_fn: Optional[Callable[[int, int], Tuple[int, int, int, int]]] = None,
) -> str:
    """Validate and clamp a Tk geometry string strictly inside monitor work-area bounds (S9c / MAP-042)."""
    parsed = _parse_tk_geometry_detailed(geom_str)
    if parsed is None:
        return ""
    w, h, x, y, from_right, from_bottom = parsed

    resolved_wa: Optional[Tuple[int, int, int, int]] = None
    if work_area is not None:
        try:
            if len(work_area) == 4:
                wl, wt, wr, wb = (int(v) for v in work_area)
                if wr > wl and wb > wt:
                    resolved_wa = (wl, wt, wr, wb)
        except (TypeError, ValueError):
            resolved_wa = None

    if resolved_wa is None and work_area_fn is not None:
        try:
            # Estimate the center from the screen edges until the work area is known.
            probe_x = int(screen_w) - w + x if from_right else x
            probe_y = int(screen_h) - h + y if from_bottom else y
            cand = work_area_fn(probe_x + w // 2, probe_y + h // 2)
            if cand is not None and len(cand) == 4:
                wl, wt, wr, wb = (int(v) for v in cand)
                if wr > wl and wb > wt:
                    resolved_wa = (wl, wt, wr, wb)
        except Exception:
            resolved_wa = None

    if resolved_wa is None:
        resolved_wa = (0, 0, int(screen_w), int(screen_h))

    wa_left, wa_top, wa_right, wa_bottom = resolved_wa
    wa_w = wa_right - wa_left
    wa_h = wa_bottom - wa_top

    if from_right:
        x = wa_right - w + x
    if from_bottom:
        y = wa_bottom - h + y

    # Clamp dimensions first (safe even if work area is smaller than 400x300)
    if wa_w > 0:
        w = max(min(400, wa_w), min(w, wa_w))
    if wa_h > 0:
        h = max(min(300, wa_h), min(h, wa_h))

    # Full-containment clamp with wa_top / wa_left enforced last
    if wa_w > 0:
        x = max(wa_left, min(x, max(wa_left, wa_right - w)))
    if wa_h > 0:
        y = max(wa_top, min(y, max(wa_top, wa_bottom - h)))

    return f"{w}x{h}+{x}+{y}"
