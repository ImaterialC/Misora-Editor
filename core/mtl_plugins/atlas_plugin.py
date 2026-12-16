#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mtl_plugins.atlas_plugin - ATLAS V14 (32-bit Bridge) translation adapter (DEC-25).

Handles:
- Strict ja -> en gating and live S1 consent rechecks
- Exact leading/trailing whitespace & newline preservation
- Single-pass TagMasker __M_<n>__ marker integrity (skipping non-translatable spans)
- CP932 compatibility mapping (U+301C, U+2014, U+2212) + pre-ctypes strict CP932 validation
"""
from __future__ import annotations

import re
import threading
from typing import Any, List, Optional, Tuple

from core.mtl_plugins import OfflinePluginRuntime

ENGINE_ID = "ATLAS V14 (32-bit Bridge)"

_MARKER_SPLIT_RE = re.compile(r"(__M_\d+__)")
_CORRUPT_MARKER_RE = re.compile(r"__\s*[Mm]_\s*\d+\s*__")
_LINE_SPLIT_RE = re.compile(r"(\r?\n)")
_EDGE_WS_RE = re.compile(r"^([ \t]*)(.*?)([ \t]*)$", re.DOTALL)

_CP932_COMPAT_TABLE = str.maketrans({
    "\u301c": "\uff5e",  # WAVE DASH -> FULLWIDTH TILDE
    "\u2014": "\u2015",  # EM DASH -> HORIZONTAL BAR
    "\u2212": "\uff0d",  # MINUS SIGN -> FULLWIDTH HYPHEN-MINUS
})


def _normalize_cp932_input(text: str) -> str:
    if "\x00" in text:
        raise ValueError("Input contains NUL byte, which is invalid for ATLAS.")
    mapped = text.translate(_CP932_COMPAT_TABLE)
    try:
        mapped.encode("cp932", errors="strict")
    except UnicodeEncodeError as exc:
        bad_ch = mapped[exc.start : exc.end]
        raise ValueError(
            f"Character {bad_ch!r} (U+{ord(bad_ch[0]):04X}) cannot be encoded in CP932 for ATLAS."
        ) from None
    return mapped


def _has_translatable_letters(text: str) -> bool:
    return any(ch.isalpha() for ch in text)


def translate(
    text: str,
    cfg: Any,
    *,
    plugin_runtime: Optional[OfflinePluginRuntime],
    cancel_event: Optional[threading.Event] = None,
    expected_markers: Optional[Tuple[str, ...]] = None,
) -> str:
    """Translate text through ATLAS V14 (32-bit Bridge) while preserving newlines and __M_<n>__ tokens."""
    if plugin_runtime is None:
        raise ValueError("ATLAS V14 (32-bit Bridge) requires an active plugin runtime and saved user consent.")

    src_lang = (getattr(cfg, "src_lang", "") or "").strip().lower()
    tgt_lang = (getattr(cfg, "tgt_lang", "") or "").strip().lower()
    if src_lang != "ja" or tgt_lang != "en":
        raise ValueError(
            f"ATLAS V14 (32-bit Bridge) only supports ja -> en translation (got {src_lang or '?'} -> {tgt_lang or '?'})."
        )

    def _check_consent() -> None:
        plugin_runtime.require_consent(ENGINE_ID, cfg)

    _check_consent()
    if "\x00" in text:
        raise ValueError("Input contains NUL byte, which is invalid for ATLAS.")

    supervisor = plugin_runtime.atlas_supervisor
    python32_path = (getattr(cfg, "atlas_python32_path", "") or "").strip()
    dll_dir = (getattr(cfg, "atlas_dll_dir", "") or "").strip()
    timeout_sec = float(getattr(cfg, "timeout_sec", 12.0) or 12.0)

    protect_tags = bool(getattr(cfg, "protect_tags", True))
    observed_markers: List[str] = []
    line_parts = _LINE_SPLIT_RE.split(text)
    out_line_parts: List[str] = []

    for part in line_parts:
        if part in ("\n", "\r\n"):
            out_line_parts.append(part)
            continue
        if not part:
            out_line_parts.append("")
            continue

        tokens = _MARKER_SPLIT_RE.split(part) if protect_tags else [part]
        out_tokens: List[str] = []
        for tok in tokens:
            if not tok:
                continue
            if protect_tags and _MARKER_SPLIT_RE.fullmatch(tok):
                observed_markers.append(tok)
                out_tokens.append(tok)
                continue

            norm_tok = _normalize_cp932_input(tok)
            m = _EDGE_WS_RE.match(norm_tok)
            lead_ws, norm_core, trail_ws = m.groups() if m else ("", norm_tok, "")
            if not norm_core or not _has_translatable_letters(norm_core):
                out_tokens.append(tok)
                continue

            tr_core = supervisor.translate_span(
                norm_core,
                python32_path=python32_path,
                dll_dir=dll_dir,
                timeout_sec=timeout_sec,
                cancel_event=cancel_event,
                consent_checker=_check_consent,
            )
            if protect_tags and _CORRUPT_MARKER_RE.search(tr_core):
                raise ValueError("ATLAS output introduced or corrupted a protected __M_<n>__ marker.")
            out_tokens.append(f"{lead_ws}{tr_core}{trail_ws}")

        out_line_parts.append("".join(out_tokens))

    result = "".join(out_line_parts)
    if protect_tags:
        expected_list = list(expected_markers) if expected_markers is not None else observed_markers
        actual_markers = _MARKER_SPLIT_RE.findall(result)
        if actual_markers != expected_list or _CORRUPT_MARKER_RE.sub("", result) != _MARKER_SPLIT_RE.sub("", result):
            raise ValueError("ATLAS output failed placeholder marker integrity verification.")
    return result
