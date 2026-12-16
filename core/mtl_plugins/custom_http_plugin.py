#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mtl_plugins.custom_http_plugin - Custom Offline HTTP loopback JSON adapter (DEC-25 S1/S8).

Frozen wire contract:
  POST UTF-8 JSON {"text": ..., "source": ..., "target": ...}
  -> JSON {"translation": "..."}
Optional Authorization: Bearer <token> (never sends unresolved 'dpapi:' ciphertext).
"""
from __future__ import annotations

import json
import ssl
import threading
from typing import Any, Optional

from core.mtl_plugins import OfflinePluginRuntime, scrub_secrets
from core.mtl_plugins.http_transport import post_offline_raw, validate_offline_loopback_url

ENGINE_ID = "Custom Offline HTTP"


def translate(
    text: str,
    cfg: Any,
    *,
    plugin_runtime: Optional[OfflinePluginRuntime],
    ssl_ctx: Optional[ssl.SSLContext] = None,
    cancel_event: Optional[threading.Event] = None,
) -> str:
    """Translate text via Custom Offline HTTP loopback JSON endpoint."""
    if plugin_runtime is None:
        raise ValueError("Custom Offline HTTP requires an active plugin runtime and saved user consent.")
    raw_url = getattr(cfg, "custom_offline_http_url", "")
    url = validate_offline_loopback_url(raw_url if isinstance(raw_url, str) else "")

    def _check_consent() -> None:
        plugin_runtime.require_consent(ENGINE_ID, cfg)

    _check_consent()

    token = (getattr(cfg, "custom_offline_http_token", "") or "").strip()
    if token.startswith("dpapi:"):
        raise ValueError(
            "Custom Offline HTTP bearer token is locked by unreadable DPAPI ciphertext. "
            "Re-enter the token in MTL Settings before translating."
        )

    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "application/json",
        "User-Agent": "Misora-CustomOfflineHTTP",
    }
    known_secrets = ()
    if token:
        headers["Authorization"] = f"Bearer {token}"
        known_secrets = (token,)

    payload = {
        "text": text,
        "source": getattr(cfg, "src_lang", "ja"),
        "target": getattr(cfg, "tgt_lang", "en"),
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    timeout_sec = float(getattr(cfg, "timeout_sec", 12.0) or 12.0)
    raw_bytes = post_offline_raw(
        url,
        body,
        headers=headers,
        timeout_sec=timeout_sec,
        ssl_ctx=ssl_ctx,
        cancel_event=cancel_event,
        consent_checker=_check_consent,
        known_secrets=known_secrets,
    )
    try:
        data = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"Invalid JSON from Custom Offline HTTP endpoint: {exc}") from None
    if not isinstance(data, dict):
        raise ValueError("Custom Offline HTTP response must be a JSON object with a string 'translation' field.")
    if "error" in data and data["error"] not in (None, False, ""):
        raise ValueError(
            scrub_secrets(f"Custom Offline HTTP returned error payload: {data['error']}", known_secrets)
        )
    if not isinstance(data.get("translation"), str):
        raise ValueError("Custom Offline HTTP response must be a JSON object with a string 'translation' field.")
    return data["translation"]
