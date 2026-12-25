#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.win_chrome — Pure-stdlib Win32 DWM dark title bar helpers.

Zero Tkinter dependency. Applies Windows 10/11 immersive dark mode
(DWMWA_USE_IMMERSIVE_DARK_MODE = 20, fallback 19) to top-level window HWNDs
owned by the current process and triggers a non-client frame refresh so live
Light <-> Dark theme switches repaint without stealing focus. Safe no-op on
non-Windows platforms.
"""
from __future__ import annotations

import ctypes
import os
import sys
from typing import Any, Optional

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_USE_IMMERSIVE_DARK_MODE_BEFORE_20H1 = 19
GA_ROOT = 2

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_FRAMECHANGED_FLAGS = (
    SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
)

if sys.platform == "win32":
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    try:
        _dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
    except OSError:
        _dwmapi = None

    _user32.IsWindow.argtypes = [wintypes.HWND]
    _user32.IsWindow.restype = wintypes.BOOL
    _user32.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetAncestor.restype = wintypes.HWND
    _user32.GetParent.argtypes = [wintypes.HWND]
    _user32.GetParent.restype = wintypes.HWND
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    _user32.SetWindowPos.restype = wintypes.BOOL

    if _dwmapi is not None:
        _dwmapi.DwmSetWindowAttribute.argtypes = [
            wintypes.HWND,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        _dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
else:
    _user32 = None
    _dwmapi = None


def _is_own_window(hwnd: int) -> bool:
    """Return True iff hwnd is a valid Win32 window owned by the current process."""
    if not hwnd or _user32 is None or not _user32.IsWindow(hwnd):
        return False
    pid = ctypes.c_ulong(0)
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value) == os.getpid()


def resolve_top_level_hwnd(hwnd: int) -> Optional[int]:
    """Resolve the same-process top-level wrapper HWND for a Tk window handle."""
    if not hwnd or _user32 is None:
        return None
    try:
        root = int(_user32.GetAncestor(hwnd, GA_ROOT) or 0)
    except Exception:
        root = 0
    if root and _is_own_window(root):
        return root
    try:
        parent = int(_user32.GetParent(hwnd) or 0)
    except Exception:
        parent = 0
    if parent and _is_own_window(parent):
        return parent
    if _is_own_window(hwnd):
        return int(hwnd)
    return None


def apply_windows_dark_title_bar(hwnd: int, enabled: bool) -> bool:
    """Apply or clear Windows DWM immersive dark title bar on `hwnd`.

    Returns True on S_OK (0) from DwmSetWindowAttribute, False otherwise
    (including non-Windows platforms or invalid/foreign HWNDs).
    """
    if sys.platform != "win32" or _user32 is None or _dwmapi is None:
        return False
    top_hwnd = resolve_top_level_hwnd(int(hwnd or 0))
    if not top_hwnd:
        return False
    flag = ctypes.c_int(1 if enabled else 0)
    size = ctypes.sizeof(flag)
    applied = False
    for attr in (
        DWMWA_USE_IMMERSIVE_DARK_MODE,
        DWMWA_USE_IMMERSIVE_DARK_MODE_BEFORE_20H1,
    ):
        try:
            hr = int(
                _dwmapi.DwmSetWindowAttribute(
                    top_hwnd,
                    attr,
                    ctypes.byref(flag),
                    size,
                )
            )
        except Exception:
            hr = -1
        if hr == 0:
            applied = True
            break
    if applied:
        try:
            _user32.SetWindowPos(top_hwnd, 0, 0, 0, 0, 0, SWP_FRAMECHANGED_FLAGS)
        except Exception:
            pass
    return applied


def apply_windows_dark_title_bar_to_tk(window: Any, enabled: bool) -> bool:
    """Duck-typed helper applying Windows dark title bar to a Tk root or Toplevel.

    Skips non-existent or `wm_overrideredirect()` borderless windows (tooltips,
    splash screens, autocomplete popups) and deduplicates repeated calls for
    the same `(top_hwnd, enabled)` pair.
    """
    if sys.platform != "win32" or window is None:
        return False
    try:
        exists_fn = getattr(window, "winfo_exists", None)
        if callable(exists_fn) and not exists_fn():
            return False
    except Exception:
        return False
    try:
        override_fn = getattr(window, "wm_overrideredirect", None)
        if callable(override_fn) and bool(override_fn()):
            return False
    except Exception:
        pass
    try:
        winfo_id = getattr(window, "winfo_id", None)
        raw_hwnd = int(winfo_id()) if callable(winfo_id) else 0
    except Exception:
        return False
    if not raw_hwnd:
        return False
    top_hwnd = resolve_top_level_hwnd(raw_hwnd)
    if not top_hwnd:
        return False
    desired = (top_hwnd, bool(enabled))
    if getattr(window, "_misora_dwm_dark_state", None) == desired:
        return True
    ok = apply_windows_dark_title_bar(top_hwnd, bool(enabled))
    if ok:
        try:
            setattr(window, "_misora_dwm_dark_state", desired)
        except Exception:
            pass
    return ok
