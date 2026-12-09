#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pure-Python AI Prompt preset store and fail-closed Quick Launch URL validator.

Zero Tkinter dependency, zero `misora` import, zero `core.mtl_engine` import.
"""
from __future__ import annotations

import ipaddress
import re
import urllib.parse
from typing import Any, Dict, Mapping, Optional, Tuple

SLOT_IDS: Tuple[str, ...] = ("0", "1", "2", "3", "4", "5")
DEFAULT_SLOT_ID: str = "0"
MAX_SLOT_CHARS: int = 65_536
MAX_QUICK_LAUNCH_URL_LEN: int = 2048

DEFAULT_AI_PROMPT_TEMPLATE: str = (
    "You are an expert Japanese-to-English visual novel and game localization translator "
    "for 'Princess Connect! Re:Dive'. Translate the entire story naturally while preserving "
    "each character's voice, tone, and personality.\n"
    "=========================\n"
    "TRANSLATION INSTRUCTIONS & CSIF RULES:\n"
    "1. Strictly preserve all CSIF headers: @@Speaker, @@_ (narration), @@!title, @@!subtitle, and @@!summary.\n"
    "2. Strictly preserve all NGUI tags: [b], [i], [u], [s], [sub], [sup], [c]...[/c], [rub:ruby]base[/rub], [-], [/].\n"
    "3. Strictly preserve placeholders and line breaks: {playername}, {0}, and explicit line breaks.\n"
    "4. Do NOT merge, split, reorder, or omit dialogue blocks.\n"
    "5. Output ONLY the translated story blocks in valid CSIF format without extra commentary.\n"
    "========================="
)

DEFAULT_QUICK_LAUNCH_TARGETS: Dict[str, str] = {
    "ChatGPT": "https://chatgpt.com/",
    "Gemini": "https://gemini.google.com/",
    "Claude": "https://claude.ai/",
    "Qwen": "https://chat.qwen.ai/",
    "Local AI": "http://127.0.0.1:3000",
}

QUICK_LAUNCH_TARGET_ORDER: Tuple[str, ...] = tuple(DEFAULT_QUICK_LAUNCH_TARGETS.keys())

_FORBIDDEN_RAW_CHARS = frozenset({'"', "'", "`", "<", ">", "\\"})
_DNS_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_HEX_LABEL_RE = re.compile(r"^0x[0-9a-f]+$")


def _normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _cap_slot_text(text: str) -> str:
    if len(text) > MAX_SLOT_CHARS:
        return text[:MAX_SLOT_CHARS]
    return text


def default_preset_store() -> Dict[str, Any]:
    """Return a fresh default 6-slot AI Prompt preset store."""
    slots = {slot_id: "" for slot_id in SLOT_IDS}
    slots[DEFAULT_SLOT_ID] = DEFAULT_AI_PROMPT_TEMPLATE
    return {
        "active_slot": DEFAULT_SLOT_ID,
        "slots": slots,
    }


def _extract_legacy_field(legacy_mtl: Any, key: str, default: Any = None) -> Any:
    if isinstance(legacy_mtl, Mapping):
        return legacy_mtl.get(key, default)
    return getattr(legacy_mtl, key, default)


def load_ai_prompt_presets(
    raw_config: Optional[Mapping[str, Any]],
    *,
    legacy_mtl: Any = None,
    default_llm_prompt: str = "",
) -> Dict[str, Any]:
    """Load 6-slot AI Prompt presets or perform lossless legacy migration when absent.

    Strictly separate from MTLConfig.llm_system_prompt. Accepts `default_llm_prompt`
    explicitly so this module never imports `core.mtl_engine`.
    """
    store = default_preset_store()
    raw_dict = raw_config if isinstance(raw_config, Mapping) else {}
    section = raw_dict.get("ai_prompt_presets")

    if isinstance(section, Mapping):
        raw_slots = section.get("slots")
        if isinstance(raw_slots, Mapping):
            for slot_id in SLOT_IDS:
                val = raw_slots.get(slot_id)
                if isinstance(val, str):
                    store["slots"][slot_id] = _cap_slot_text(val)

        raw_active = section.get("active_slot")
        if isinstance(raw_active, str) and raw_active in SLOT_IDS:
            store["active_slot"] = raw_active
        elif isinstance(raw_active, int) and not isinstance(raw_active, bool):
            coerced = str(raw_active)
            if coerced in SLOT_IDS:
                store["active_slot"] = coerced
        return store

    # Lossless legacy migration when "ai_prompt_presets" is absent (or not a mapping)
    mtl_source = legacy_mtl if legacy_mtl is not None else raw_dict.get("mtl")
    used_slot_1 = False
    if mtl_source is not None:
        raw_legacy_prompt = _extract_legacy_field(mtl_source, "llm_system_prompt", "")
        if isinstance(raw_legacy_prompt, str):
            norm_legacy = _normalize_newlines(raw_legacy_prompt)
            norm_default = _normalize_newlines(default_llm_prompt) if isinstance(default_llm_prompt, str) else ""
            if norm_legacy.strip() and norm_legacy.strip() != norm_default.strip():
                store["slots"]["1"] = _cap_slot_text(norm_legacy)
                used_slot_1 = True

        include_header = _extract_legacy_field(mtl_source, "ai_prompt_include_header", True)
        if include_header is False:
            store["active_slot"] = "2" if used_slot_1 else "1"

    return store


def reset_default_preset(store: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Restore slot '0' (★ 0) to DEFAULT_AI_PROMPT_TEMPLATE without modifying slots '1'..'5'."""
    if not isinstance(store, dict):
        return default_preset_store()
    slots = store.get("slots")
    if not isinstance(slots, dict):
        slots = {slot_id: "" for slot_id in SLOT_IDS}
        store["slots"] = slots
    else:
        for slot_id in SLOT_IDS:
            if not isinstance(slots.get(slot_id), str):
                slots[slot_id] = ""
    slots[DEFAULT_SLOT_ID] = DEFAULT_AI_PROMPT_TEMPLATE
    if store.get("active_slot") not in SLOT_IDS:
        store["active_slot"] = DEFAULT_SLOT_ID
    return store


def get_active_preset_text(store: Optional[Mapping[str, Any]]) -> str:
    """Return the active slot's prompt text safely."""
    if not isinstance(store, Mapping):
        return DEFAULT_AI_PROMPT_TEMPLATE
    active = store.get("active_slot", DEFAULT_SLOT_ID)
    if active not in SLOT_IDS:
        active = DEFAULT_SLOT_ID
    slots = store.get("slots")
    if not isinstance(slots, Mapping):
        return DEFAULT_AI_PROMPT_TEMPLATE if active == DEFAULT_SLOT_ID else ""
    val = slots.get(active)
    if isinstance(val, str):
        return val
    return DEFAULT_AI_PROMPT_TEMPLATE if active == DEFAULT_SLOT_ID else ""


def set_preset_slot_text(store: Dict[str, Any], slot_id: str, text: str) -> bool:
    """Update a preset slot in-memory (capped safely). Returns True if text changed."""
    if slot_id not in SLOT_IDS:
        return False
    slots = store.get("slots")
    if not isinstance(slots, dict):
        slots = default_preset_store()["slots"]
        store["slots"] = slots
    capped = _cap_slot_text(text if isinstance(text, str) else "")
    old = slots.get(slot_id, "")
    if old == capped:
        return False
    slots[slot_id] = capped
    return True


def compose_ai_prompt_payload(header_text: str, csif_body: str) -> str:
    """Compose clipboard payload from active preset text and serialized CSIF body.

    An empty or whitespace-only header returns `csif_body` verbatim (byte-identical
    to `on_copy_script()`, zero stray separators, zero hidden toggle state).
    """
    if not isinstance(header_text, str) or not header_text.strip():
        return csif_body
    return f"{header_text.rstrip()}\n\n{csif_body}"


def load_quick_launch_urls(raw_config: Optional[Mapping[str, Any]]) -> Dict[str, str]:
    """Load configured Quick Launch URLs, defaulting missing/empty/non-string keys."""
    urls = dict(DEFAULT_QUICK_LAUNCH_TARGETS)
    if not isinstance(raw_config, Mapping):
        return urls
    saved = raw_config.get("ai_quick_launch_urls")
    if not isinstance(saved, Mapping):
        return urls
    for target in QUICK_LAUNCH_TARGET_ORDER:
        val = saved.get(target)
        if isinstance(val, str) and val != "":
            urls[target] = val
    return urls


def _is_ambiguous_numeric_label(label: str) -> bool:
    return label.isdigit() or bool(_HEX_LABEL_RE.match(label))


def validate_quick_launch_url(url: str) -> Tuple[bool, str, str]:
    """Strict fail-closed validator for Quick Launch URLs.

    Returns `(ok, normalized_url, error)`:
    - Rejects non-string, empty, > 2048 chars, control/whitespace/quote/backtick/`<`/`>`/`\\` chars
      BEFORE calling `urllib.parse.urlsplit()` (guards Python 3.12 silent whitespace stripping).
    - Requires explicit `http://` or `https://` scheme (rejects file, javascript, data, vbscript,
      ftp, mailto, scheme-relative URLs).
    - Rejects userinfo, bare trailing `:`, port 0 / > 65535 / non-numeric ports, IPv6 zone IDs,
      unspecified IPs (`0.0.0.0`, `::`), and non-canonical IPv4 forms (`2130706433`, `127.1`,
      `0177.0.0.1`, `0x7f000001`).
    - Allows `https` for valid hostnames/IPs and `http` strictly for loopback
      (`localhost`, `*.localhost`, `127.0.0.0/8`, `::1`, per AUDIT-002).
    """
    if not isinstance(url, str) or not url:
        return False, "", "URL cannot be empty."
    if len(url) > MAX_QUICK_LAUNCH_URL_LEN:
        return False, "", f"URL exceeds maximum length of {MAX_QUICK_LAUNCH_URL_LEN} characters."

    for ch in url:
        code = ord(ch)
        if code < 0x20 or code == 0x7F or ch.isspace() or ch in _FORBIDDEN_RAW_CHARS:
            return False, "", "URL contains forbidden whitespace, control, quote, or path characters."

    lower_url = url.lower()
    if lower_url.startswith("https://"):
        scheme = "https"
    elif lower_url.startswith("http://"):
        scheme = "http"
    else:
        return False, "", "Only https:// URLs (or http:// on local loopback) are allowed."

    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return False, "", "Malformed URL."

    if (parsed.scheme or "").lower() != scheme:
        return False, "", "Only https:// URLs (or http:// on local loopback) are allowed."

    netloc = parsed.netloc
    if not netloc:
        return False, "", "URL must include a hostname."

    if parsed.username is not None or parsed.password is not None or "@" in netloc:
        return False, "", "URLs with embedded credentials (userinfo) are not allowed."

    # Validate raw authority host/port syntax before relying on parsed.port
    is_bracketed_ipv6 = netloc.startswith("[")
    port_num: Optional[int] = None
    if is_bracketed_ipv6:
        close_idx = netloc.find("]")
        if close_idx <= 1:
            return False, "", "Malformed IPv6 host literal."
        raw_host = netloc[1:close_idx]
        if "%" in raw_host:
            return False, "", "IPv6 zone identifiers are not allowed."
        remainder = netloc[close_idx + 1:]
        if remainder:
            if not remainder.startswith(":") or len(remainder) == 1 or not remainder[1:].isascii() or not remainder[1:].isdigit():
                return False, "", "Malformed port number."
    else:
        if "]" in netloc or "[" in netloc:
            return False, "", "Malformed hostname."
        if netloc.count(":") > 1:
            return False, "", "Malformed host or port."
        if ":" in netloc:
            raw_host, raw_port = netloc.split(":", 1)
            if not raw_port or not raw_port.isascii() or not raw_port.isdigit():
                return False, "", "Malformed port number."
        else:
            raw_host = netloc

    try:
        port_num = parsed.port
    except ValueError:
        return False, "", "Port must be an integer between 1 and 65535."

    if port_num is not None and not (1 <= port_num <= 65535):
        return False, "", "Port must be an integer between 1 and 65535."

    hostname = parsed.hostname
    if not hostname:
        return False, "", "URL must include a valid hostname."

    # Check canonical IP address vs DNS hostname
    is_ip = False
    is_loopback = False
    norm_host = hostname.lower()
    try:
        ip_obj = ipaddress.ip_address(norm_host)
        is_ip = True
    except ValueError:
        ip_obj = None

    if is_ip and ip_obj is not None:
        if is_bracketed_ipv6 and ip_obj.version != 6:
            return False, "", "Malformed bracketed IP host."
        if ip_obj.is_unspecified:
            return False, "", "Unspecified IP addresses (0.0.0.0 / ::) are not allowed."
        is_loopback = ip_obj.is_loopback
        norm_host = f"[{ip_obj.compressed}]" if ip_obj.version == 6 else ip_obj.compressed
    else:
        if is_bracketed_ipv6:
            return False, "", "Invalid IPv6 address literal."
        if len(norm_host) > 253 or norm_host.startswith(".") or norm_host.endswith(".") or ".." in norm_host:
            return False, "", "Invalid hostname syntax."
        labels = norm_host.split(".")
        for label in labels:
            if not label or len(label) > 63 or not _DNS_LABEL_RE.match(label):
                return False, "", "Invalid hostname label."
        # Block non-canonical IPv4 forms (decimal, octal, hex, short dotted IPv4)
        if labels[-1].isdigit() or all(_is_ambiguous_numeric_label(lbl) for lbl in labels):
            return False, "", "Non-canonical numeric hostnames are not allowed."
        is_loopback = (labels == ["localhost"]) or (len(labels) >= 2 and labels[-1] == "localhost")

    if scheme == "http" and not is_loopback:
        return (
            False,
            "",
            "Plaintext http:// is only allowed for local loopback hosts (localhost, 127.0.0.0/8, ::1).",
        )

    norm_netloc = f"{norm_host}:{port_num}" if port_num is not None else norm_host
    normalized_url = urllib.parse.urlunsplit((scheme, norm_netloc, parsed.path, parsed.query, parsed.fragment))
    return True, normalized_url, ""
