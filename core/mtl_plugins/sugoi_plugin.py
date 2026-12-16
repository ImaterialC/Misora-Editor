#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mtl_plugins.sugoi_plugin - Offline Local / Sugoi & LibreTranslate adapter (DEC-25 S1/S8).
"""
from __future__ import annotations

import json
import ssl
import threading
from typing import Any, Optional

from core.mtl_plugins import OfflinePluginRuntime
from core.mtl_plugins.http_transport import post_offline_raw, validate_offline_loopback_url

ENGINE_ID = "Local / Sugoi"


def translate(
    text: str,
    cfg: Any,
    *,
    plugin_runtime: Optional[OfflinePluginRuntime],
    ssl_ctx: Optional[ssl.SSLContext] = None,
    cancel_event: Optional[threading.Event] = None,
) -> str:
    """Translate text via Local Sugoi Toolkit or LibreTranslate on loopback IP literals only."""
    if plugin_runtime is None:
        raise ValueError("Local / Sugoi requires an active plugin runtime and saved user consent.")
    raw_url = getattr(cfg, "local_mtl_url", "")
    url = validate_offline_loopback_url(raw_url if isinstance(raw_url, str) else "")

    def _check_consent() -> None:
        plugin_runtime.require_consent(ENGINE_ID, cfg)

    _check_consent()

    timeout_sec = float(getattr(cfg, "timeout_sec", 12.0) or 12.0)
    if "translate" in url or ":5000" in url:
        payload = {
            "q": text,
            "source": getattr(cfg, "src_lang", "ja"),
            "target": getattr(cfg, "tgt_lang", "en"),
            "format": "text",
        }
        body = json.dumps(payload).encode("utf-8")
        raw_bytes = post_offline_raw(
            url,
            body,
            headers={"Content-Type": "application/json", "User-Agent": "Misora-Local"},
            timeout_sec=timeout_sec,
            ssl_ctx=ssl_ctx,
            cancel_event=cancel_event,
            consent_checker=_check_consent,
        )
        data = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid LibreTranslate response: expected JSON object.")
        if "error" in data and data["error"] not in (None, False):
            raise ValueError(f"LibreTranslate returned error payload: {data['error']}")
        if "translatedText" not in data:
            raise ValueError("Invalid LibreTranslate response: missing 'translatedText'.")
        result = data["translatedText"]
        if not isinstance(result, str):
            raise ValueError("Invalid LibreTranslate response: 'translatedText' must be a string.")
        return result

    payload = {"message": "translate", "content": text}
    body = json.dumps(payload).encode("utf-8")
    raw_bytes = post_offline_raw(
        url,
        body,
        headers={"Content-Type": "application/json", "User-Agent": "Misora-Sugoi"},
        timeout_sec=timeout_sec,
        ssl_ctx=ssl_ctx,
        cancel_event=cancel_event,
        consent_checker=_check_consent,
    )
    raw_resp = raw_bytes.decode("utf-8")
    stripped = raw_resp.strip()
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError:
        if stripped.startswith(("{", "[")):
            raise ValueError("Invalid Local / Sugoi response: malformed JSON payload.") from None
        return stripped

    if isinstance(data, str):
        return data
    if isinstance(data, dict):
        if "error" in data and data["error"] not in (None, False):
            raise ValueError(f"Local / Sugoi returned error payload: {data['error']}")
        if "error" in data and "translation" not in data and "result" not in data and "translatedText" not in data:
            raise ValueError("Local / Sugoi returned error payload.")
        for key in ("translation", "result", "translatedText"):
            if key in data:
                val = data[key]
                if isinstance(val, str):
                    return val
                raise ValueError(f"Invalid Local / Sugoi response: '{key}' must be a string.")
        raise ValueError("Invalid Local / Sugoi response: JSON object missing 'translation', 'result', or 'translatedText'.")
    raise ValueError(
        f"Invalid Local / Sugoi response: unsupported JSON payload type {type(data).__name__}."
    )
