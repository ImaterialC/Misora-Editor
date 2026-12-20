#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mtl_plugins.sugoi_plugin - Offline Local / Sugoi & LibreTranslate adapter (DEC-25 S1/S8).
"""
from __future__ import annotations

import json
import ssl
import threading
import time
import urllib.parse
from typing import Any, Optional

from core.mtl_plugins import OfflinePluginRuntime, scrub_secrets
from core.mtl_plugins.atlas_supervisor import RequestCancelledError
from core.mtl_plugins.http_transport import (
    OfflineHTTPError,
    post_offline_raw,
    validate_offline_loopback_url,
)

ENGINE_ID = "Local / Sugoi"
_YOJET_PORTS = frozenset({14366, 14377})
_LEGACY_FALLBACK_STATUSES = frozenset({400, 404, 422, 500})
_MIN_FALLBACK_BUDGET_SEC = 0.05


def _looks_like_html(text: str) -> bool:
    head = text.lstrip().lower()[:128]
    return head.startswith(("<!doctype", "<html", "<head", "<body")) or "<html" in head[:64]


def _has_json_error(data: dict) -> bool:
    return "error" in data and data["error"] is not None and data["error"] is not False


def _validate_output_text(text: str, *, context: str) -> str:
    if not text or not text.strip():
        raise ValueError(f"Invalid {context} response: empty or whitespace-only output.")
    if _looks_like_html(text):
        raise ValueError(f"Invalid {context} response: received HTML error page instead of translation.")
    return text


def _parse_sugoi_response(raw_bytes: bytes) -> str:
    """Strictly parse Sugoi v4 / YOJET / legacy plain-text responses."""
    raw_resp = raw_bytes.decode("utf-8", errors="replace")
    stripped = raw_resp.strip()
    if not stripped:
        raise ValueError("Invalid Local / Sugoi response: empty response body.")
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError:
        if stripped.startswith(("{", "[")):
            raise ValueError("Invalid Local / Sugoi response: malformed JSON payload.") from None
        return _validate_output_text(stripped, context="Local / Sugoi")

    if isinstance(data, str):
        return _validate_output_text(data, context="Local / Sugoi")
    if isinstance(data, list):
        if not data:
            raise ValueError("Invalid Local / Sugoi response: empty JSON array.")
        if not all(isinstance(item, str) for item in data):
            raise ValueError("Invalid Local / Sugoi response: JSON array must contain only strings.")
        joined = data[0] if len(data) == 1 else "\n".join(data)
        return _validate_output_text(joined, context="Local / Sugoi")
    if isinstance(data, dict):
        if _has_json_error(data):
            err_text = scrub_secrets(str(data["error"]))
            raise ValueError(f"Local / Sugoi returned error payload: {err_text}")
        if (
            "error" in data
            and "translation" not in data
            and "result" not in data
            and "translatedText" not in data
        ):
            raise ValueError("Local / Sugoi returned error payload.")
        for key in ("translation", "result", "translatedText"):
            if key in data:
                val = data[key]
                if not isinstance(val, str):
                    raise ValueError(f"Invalid Local / Sugoi response: '{key}' must be a string.")
                return _validate_output_text(val, context="Local / Sugoi")
        raise ValueError(
            "Invalid Local / Sugoi response: JSON object missing 'translation', 'result', or 'translatedText'."
        )
    raise ValueError(
        f"Invalid Local / Sugoi response: unsupported JSON payload type {type(data).__name__}."
    )


def translate(
    text: str,
    cfg: Any,
    *,
    plugin_runtime: Optional[OfflinePluginRuntime],
    ssl_ctx: Optional[ssl.SSLContext] = None,
    cancel_event: Optional[threading.Event] = None,
) -> str:
    """Translate text via Local Sugoi v4 / YOJET or LibreTranslate on loopback IP literals only."""
    if plugin_runtime is None:
        raise ValueError("Local / Sugoi requires an active plugin runtime and saved user consent.")
    raw_url = getattr(cfg, "local_mtl_url", "")
    url = validate_offline_loopback_url(raw_url if isinstance(raw_url, str) else "")

    def _check_consent() -> None:
        plugin_runtime.require_consent(ENGINE_ID, cfg)

    _check_consent()

    timeout_sec = float(getattr(cfg, "timeout_sec", 12.0) or 12.0)
    deadline = time.monotonic() + max(0.5, timeout_sec)
    parsed = urllib.parse.urlsplit(url)
    path_low = (parsed.path or "").rstrip("/").lower()
    port = parsed.port
    is_yojet_translate_route = path_low == "/translate" and port in _YOJET_PORTS
    is_libre = (port == 5000) or (path_low == "/translate" and not is_yojet_translate_route)

    if is_libre:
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
            deadline=deadline,
            ssl_ctx=ssl_ctx,
            cancel_event=cancel_event,
            consent_checker=_check_consent,
        )
        data = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid LibreTranslate response: expected JSON object.")
        if _has_json_error(data):
            err_text = scrub_secrets(str(data["error"]))
            raise ValueError(f"LibreTranslate returned error payload: {err_text}")
        if "translatedText" not in data:
            raise ValueError("Invalid LibreTranslate response: missing 'translatedText'.")
        result = data["translatedText"]
        if not isinstance(result, str):
            raise ValueError("Invalid LibreTranslate response: 'translatedText' must be a string.")
        return _validate_output_text(result, context="LibreTranslate")

    if is_yojet_translate_route:
        payload = {"t": [text]}
        body = json.dumps(payload).encode("utf-8")
        raw_bytes = post_offline_raw(
            url,
            body,
            headers={"Content-Type": "application/json", "User-Agent": "Misora-Sugoi"},
            timeout_sec=timeout_sec,
            deadline=deadline,
            ssl_ctx=ssl_ctx,
            cancel_event=cancel_event,
            consent_checker=_check_consent,
        )
        return _parse_sugoi_response(raw_bytes)

    primary_payload = {"message": "translate sentences", "content": text}
    primary_body = json.dumps(primary_payload).encode("utf-8")
    try:
        raw_bytes = post_offline_raw(
            url,
            primary_body,
            headers={"Content-Type": "application/json", "User-Agent": "Misora-Sugoi"},
            timeout_sec=timeout_sec,
            deadline=deadline,
            ssl_ctx=ssl_ctx,
            cancel_event=cancel_event,
            consent_checker=_check_consent,
        )
    except OfflineHTTPError as primary_exc:
        if primary_exc.status_code not in _LEGACY_FALLBACK_STATUSES:
            raise
        if cancel_event is not None and cancel_event.is_set():
            raise RequestCancelledError("Translation request cancelled.") from None
        if deadline - time.monotonic() <= _MIN_FALLBACK_BUDGET_SEC:
            raise
        _check_consent()
        legacy_payload = {"message": "translate", "content": text}
        legacy_body = json.dumps(legacy_payload).encode("utf-8")
        try:
            raw_bytes = post_offline_raw(
                url,
                legacy_body,
                headers={"Content-Type": "application/json", "User-Agent": "Misora-Sugoi"},
                timeout_sec=timeout_sec,
                deadline=deadline,
                ssl_ctx=ssl_ctx,
                cancel_event=cancel_event,
                consent_checker=_check_consent,
            )
        except OfflineHTTPError as fallback_exc:
            raise OfflineHTTPError(
                fallback_exc.status_code,
                scrub_secrets(
                    f"Primary 'translate sentences' failed ({primary_exc}); "
                    f"legacy 'translate' fallback failed ({fallback_exc})"
                ),
            ) from None
        except RequestCancelledError:
            raise
        except TimeoutError as fallback_exc:
            raise TimeoutError(
                scrub_secrets(
                    f"Primary 'translate sentences' failed ({primary_exc}); "
                    f"legacy 'translate' fallback timed out ({fallback_exc})"
                )
            ) from None
        except Exception as fallback_exc:
            raise ValueError(
                scrub_secrets(
                    f"Primary 'translate sentences' failed ({primary_exc}); "
                    f"legacy 'translate' fallback failed ({fallback_exc})"
                )
            ) from None
    return _parse_sugoi_response(raw_bytes)
