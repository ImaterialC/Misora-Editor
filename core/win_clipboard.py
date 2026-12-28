#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.win_clipboard — Eager Win32 CF_UNICODETEXT clipboard helpers.

Pure stdlib (zero Tkinter dependency). On Windows, Tk's clipboard_clear /
clipboard_append uses delayed rendering (WM_RENDERFORMAT) and an in-process
selection ownership cache, which can leave a second running Misora instance
reading stale local text or seeing an empty clipboard. These helpers read and
write eager UTF-16LE CF_UNICODETEXT directly via Win32 user32/kernel32 APIs.
"""
from __future__ import annotations

import ctypes
import os
import sys
import time
from typing import Iterator, Optional

CF_TEXT = 1
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

if sys.platform == "win32":
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _user32.GetParent.argtypes = [wintypes.HWND]
    _user32.GetParent.restype = wintypes.HWND
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _user32.IsWindow.argtypes = [wintypes.HWND]
    _user32.IsWindow.restype = wintypes.BOOL
    _user32.OpenClipboard.argtypes = [wintypes.HWND]
    _user32.OpenClipboard.restype = wintypes.BOOL
    _user32.CloseClipboard.argtypes = []
    _user32.CloseClipboard.restype = wintypes.BOOL
    _user32.EmptyClipboard.argtypes = []
    _user32.EmptyClipboard.restype = wintypes.BOOL
    _user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
    _user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
    _user32.GetClipboardData.argtypes = [wintypes.UINT]
    _user32.GetClipboardData.restype = wintypes.HANDLE
    _user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    _user32.SetClipboardData.restype = wintypes.HANDLE

    _kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    _kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    _kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalLock.restype = ctypes.c_void_p
    _kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalUnlock.restype = wintypes.BOOL
    _kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalFree.restype = wintypes.HGLOBAL
    _kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
    _kernel32.GlobalSize.restype = ctypes.c_size_t
else:
    _user32 = None
    _kernel32 = None


def _is_own_window(hwnd: int) -> bool:
    """Return True iff hwnd is a valid Win32 window owned by the current process."""
    if not hwnd or _user32 is None or not _user32.IsWindow(hwnd):
        return False
    pid = wintypes.DWORD(0)
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value) == os.getpid()


def _resolve_owner_hwnd(hwnd: int) -> Optional[int]:
    """Resolve top-level same-process Win32 wrapper HWND, falling back to hwnd or None."""
    if not hwnd or _user32 is None:
        return None
    parent = _user32.GetParent(hwnd)
    if parent and _is_own_window(int(parent)):
        return int(parent)
    if _is_own_window(hwnd):
        return int(hwnd)
    return None


def _clipboard_attempts(retries: int, delay: float) -> Iterator[int]:
    deadline = time.monotonic() + 0.5
    for attempt in range(max(1, int(retries))):
        if attempt:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(remaining, 0.1, max(0.0, delay * attempt)))
            if time.monotonic() >= deadline:
                break
        yield attempt


def win32_clipboard_set(
    text: str,
    hwnd: int = 0,
    retries: int = 35,
    delay: float = 0.02,
) -> bool:
    """Write text eagerly as CF_UNICODETEXT (UTF-16LE). Returns True on success."""
    if sys.platform != "win32" or _user32 is None or _kernel32 is None:
        return False
    raw = text.encode("utf-16-le") + b"\x00\x00"
    # Allocate and populate global memory BEFORE opening/emptying the clipboard so
    # an allocation or lock failure never destroys the user's existing clipboard (AUD-18b).
    hmem = _kernel32.GlobalAlloc(GMEM_MOVEABLE, len(raw))
    if not hmem:
        return False
    ptr = _kernel32.GlobalLock(hmem)
    if not ptr:
        _kernel32.GlobalFree(hmem)
        return False
    try:
        ctypes.memmove(ptr, raw, len(raw))
    finally:
        _kernel32.GlobalUnlock(hmem)

    # Use the top-level same-process Win32 wrapper HWND rather than Tk's inner
    # client frame: OpenClipboard(top) still sends WM_DESTROYCLIPBOARD to revoke
    # stale owners in other Tk instances, while surviving Tk's inner-frame destroy.
    owner = _resolve_owner_hwnd(hwnd)
    transferred = False
    try:
        for _ in _clipboard_attempts(retries, delay):
            if _user32.OpenClipboard(owner):
                try:
                    if _user32.EmptyClipboard():
                        # Once SetClipboardData succeeds, the OS owns hmem; free only on failure.
                        if _user32.SetClipboardData(CF_UNICODETEXT, hmem):
                            transferred = True
                            return True
                finally:
                    _user32.CloseClipboard()
        return False
    finally:
        if not transferred:
            _kernel32.GlobalFree(hmem)


def win32_clipboard_get(
    hwnd: int = 0,
    retries: int = 35,
    delay: float = 0.02,
) -> Optional[str]:
    """Read CF_UNICODETEXT with CRLF/CR normalization.

    Returns "" if the clipboard opened cleanly with no text format available,
    or None on contention or ANSI-only text so callers can fall back to Tk.
    """
    if sys.platform != "win32" or _user32 is None or _kernel32 is None:
        return None
    owner = _resolve_owner_hwnd(hwnd)
    for _ in _clipboard_attempts(retries, delay):
        if _user32.OpenClipboard(owner):
            try:
                if not _user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
                    return None if _user32.IsClipboardFormatAvailable(CF_TEXT) else ""
                handle = _user32.GetClipboardData(CF_UNICODETEXT)
                if not handle:
                    return ""
                byte_len = int(_kernel32.GlobalSize(handle))
                ptr = _kernel32.GlobalLock(handle)
                if not ptr:
                    return ""
                try:
                    if byte_len >= 2:
                        val = ctypes.wstring_at(ptr, byte_len // 2).split("\x00", 1)[0]
                    elif byte_len == 0:
                        val = ctypes.wstring_at(ptr)
                    else:
                        return ""
                finally:
                    _kernel32.GlobalUnlock(handle)
                return val.replace("\r\n", "\n").replace("\r", "\n")
            finally:
                _user32.CloseClipboard()
    return None
