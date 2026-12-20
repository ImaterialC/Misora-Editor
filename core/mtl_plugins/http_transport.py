#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mtl_plugins.http_transport - DEC-25 S8 Loopback-Only Offline HTTP Transport.

Strictly separate from AUDIT-002 LLM endpoint validation:
- Accepts ONLY http:// or https:// with explicit loopback IP literals (127.0.0.0/8 or [::1]).
- Rejects DNS hostnames (including 'localhost'), userinfo, backslashes, control chars,
  fragments, IPv6 zone IDs, port 0, proxies, and all HTTP redirects.
- Enforces an overall request deadline and strict request/response byte caps.
"""
from __future__ import annotations

import ipaddress
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Iterable, Optional

from core.mtl_plugins import scrub_secrets
from core.mtl_plugins.atlas_supervisor import RequestCancelledError

MAX_OFFLINE_REQUEST_BYTES = 256 * 1024
MAX_OFFLINE_RESPONSE_BYTES = 1024 * 1024
_READ_CHUNK_BYTES = 16 * 1024

_shared_ssl_ctx: Optional[ssl.SSLContext] = None
_shared_ssl_lock = threading.Lock()


class OfflineHTTPError(ValueError):
    """HTTP error raised by offline loopback transport carrying the status code."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = int(status_code)


def _get_ssl_context(ssl_ctx: Optional[ssl.SSLContext] = None) -> ssl.SSLContext:
    if ssl_ctx is not None:
        return ssl_ctx
    global _shared_ssl_ctx
    if _shared_ssl_ctx is None:
        with _shared_ssl_lock:
            if _shared_ssl_ctx is None:
                _shared_ssl_ctx = ssl.create_default_context()
    return _shared_ssl_ctx


class _RejectRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Fail closed on any HTTP redirect response."""

    @staticmethod
    def _close_fp(fp: Any) -> None:
        if fp is not None:
            try:
                fp.close()
            except Exception:
                pass

    def http_error_302(self, req, fp, code, msg, headers):  # type: ignore[override]
        self._close_fp(fp)
        raise ValueError(f"Offline HTTP endpoint attempted redirect (HTTP {code}); redirects are forbidden.")

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        self._close_fp(fp)
        raise ValueError(f"Offline HTTP endpoint attempted redirect (HTTP {code}); redirects are forbidden.")


def _set_response_socket_timeout(resp: Any, timeout_sec: float) -> None:
    """Tighten the underlying response socket timeout to the remaining wall-clock budget."""
    rem = max(0.001, float(timeout_sec))
    fp = getattr(resp, "fp", None)
    for obj in (
        getattr(getattr(fp, "raw", None), "_sock", None),
        getattr(fp, "_sock", None),
        getattr(resp, "_sock", None),
        fp,
    ):
        if obj is not None and hasattr(obj, "settimeout"):
            try:
                obj.settimeout(rem)
                return
            except Exception:
                continue


def validate_offline_loopback_url(raw_url: str) -> str:
    """Validate an offline HTTP URL per DEC-25 S8 (loopback IP literals only, before urlsplit)."""
    if not isinstance(raw_url, str) or not raw_url:
        raise ValueError("Offline HTTP URL is empty.")
    if raw_url != raw_url.strip():
        raise ValueError("Offline HTTP URL must not contain leading or trailing whitespace.")
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F or ch.isspace() for ch in raw_url):
        raise ValueError("Offline HTTP URL must not contain whitespace or control characters.")
    if "\\" in raw_url:
        raise ValueError("Offline HTTP URL must not contain backslashes.")
    if "#" in raw_url:
        raise ValueError("Offline HTTP URL must not contain fragments.")
    if "://" not in raw_url:
        raise ValueError("Offline HTTP URL must use http:// or https:// with a loopback IP literal.")

    scheme_raw, rest = raw_url.split("://", 1)
    scheme = scheme_raw.lower()
    if scheme not in {"http", "https"}:
        raise ValueError("Offline HTTP URL must use http:// or https:// with a loopback IP literal.")

    authority = rest.split("/", 1)[0].split("?", 1)[0]
    if not authority:
        raise ValueError("Offline HTTP URL must use http:// or https:// with a loopback IP literal.")
    if "@" in authority:
        raise ValueError("Offline HTTP URL must not contain userinfo credentials.")
    if "%" in authority:
        raise ValueError("Offline HTTP URL must not contain IPv6 zone IDs or percent-encoded host characters.")

    port_str: Optional[str] = None
    is_bracketed = authority.startswith("[")
    if is_bracketed:
        end_bracket = authority.find("]")
        if end_bracket == -1:
            raise ValueError("Invalid offline HTTP URL: unterminated IPv6 literal.")
        hostname = authority[1:end_bracket]
        remainder = authority[end_bracket + 1 :]
        if remainder:
            if not remainder.startswith(":"):
                raise ValueError("Invalid offline HTTP URL: unexpected characters after IPv6 literal.")
            port_str = remainder[1:]
    else:
        if "]" in authority:
            raise ValueError("Invalid offline HTTP URL: unexpected ']' in host.")
        if ":" in authority:
            if authority.count(":") > 1:
                raise ValueError("Invalid offline HTTP URL: IPv6 literals must be bracketed.")
            hostname, port_str = authority.split(":", 1)
        else:
            hostname = authority

    if port_str is not None:
        if not port_str or not port_str.isascii() or not port_str.isdigit():
            raise ValueError("Offline HTTP URL contains an invalid port.")
        port = int(port_str)
        if port == 0:
            raise ValueError("Port 0 is not permitted for offline HTTP URLs.")
        if port < 1 or port > 65535:
            raise ValueError("Offline HTTP URL contains an invalid port.")

    if not hostname:
        raise ValueError("Offline HTTP URL is missing a valid loopback IP host.")

    try:
        addr = ipaddress.ip_address(hostname)
    except ValueError:
        raise ValueError(
            "Offline HTTP endpoints require a numeric loopback IP literal (e.g. 127.0.0.1 or [::1]); "
            "DNS hostnames including 'localhost' are rejected."
        ) from None

    if is_bracketed and addr.version != 6:
        raise ValueError("Invalid offline HTTP URL: bracketed host must be an IPv6 literal.")
    if not is_bracketed and addr.version != 4:
        raise ValueError("Invalid offline HTTP URL: IPv6 literals must be bracketed.")
    if not addr.is_loopback:
        raise ValueError(
            f"Offline HTTP endpoint '{hostname}' is not a loopback IP literal (127.0.0.0/8 or [::1])."
        )

    return raw_url


def post_offline_raw(
    url: str,
    body: bytes,
    *,
    headers: Optional[Dict[str, str]] = None,
    timeout_sec: float = 12.0,
    deadline: Optional[float] = None,
    ssl_ctx: Optional[ssl.SSLContext] = None,
    cancel_event: Optional[threading.Event] = None,
    consent_checker: Optional[Callable[[], None]] = None,
    max_response_bytes: int = MAX_OFFLINE_RESPONSE_BYTES,
    known_secrets: Iterable[str] = (),
) -> bytes:
    """Execute a bounded, proxy-free, redirect-free loopback POST request."""
    validated_url = validate_offline_loopback_url(url)
    if len(body) > MAX_OFFLINE_REQUEST_BYTES:
        raise ValueError(f"Offline HTTP request exceeds {MAX_OFFLINE_REQUEST_BYTES} byte limit.")
    if cancel_event is not None and cancel_event.is_set():
        raise RequestCancelledError("Translation request cancelled.")

    if deadline is not None:
        active_deadline = float(deadline)
    else:
        budget = max(0.5, float(timeout_sec or 12.0))
        active_deadline = time.monotonic() + budget
    req_headers = dict(headers or {})
    req = urllib.request.Request(validated_url, data=body, headers=req_headers, method="POST")

    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _RejectRedirectHandler(),
        urllib.request.HTTPSHandler(context=_get_ssl_context(ssl_ctx)),
    )

    try:
        if cancel_event is not None and cancel_event.is_set():
            raise RequestCancelledError("Translation request cancelled.")
        if consent_checker is not None:
            consent_checker()
        remaining = active_deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Offline HTTP request timed out before connecting.")
        with opener.open(req, timeout=max(0.001, remaining)) as resp:
            if hasattr(resp, "geturl"):
                validate_offline_loopback_url(resp.geturl())
            read_fn = getattr(resp, "read1", None)
            if not callable(read_fn):
                read_fn = resp.read
            chunks = []
            total = 0
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise RequestCancelledError("Translation request cancelled.")
                rem = active_deadline - time.monotonic()
                if rem <= 0:
                    raise TimeoutError("Offline HTTP request exceeded deadline while reading response.")
                _set_response_socket_timeout(resp, max(0.001, rem))
                chunk = read_fn(_READ_CHUNK_BYTES)
                if not chunk:
                    break
                if time.monotonic() > active_deadline:
                    raise TimeoutError("Offline HTTP request exceeded deadline while reading response.")
                total += len(chunk)
                if total > max_response_bytes:
                    raise ValueError(f"Offline HTTP response exceeded {max_response_bytes} byte limit.")
                chunks.append(chunk)
            if time.monotonic() > active_deadline:
                raise TimeoutError("Offline HTTP request exceeded deadline before completion.")
            return b"".join(chunks)
    except ValueError:
        raise
    except TimeoutError:
        raise
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            rem = active_deadline - time.monotonic()
            if rem > 0.005:
                _set_response_socket_timeout(exc, rem)
                err_body = exc.read(512)
                if err_body:
                    detail = f": {err_body.decode('utf-8', errors='replace').strip()}"
        except Exception:
            pass
        finally:
            try:
                exc.close()
            except Exception:
                pass
        raise OfflineHTTPError(
            exc.code,
            scrub_secrets(f"Offline HTTP error {exc.code}{detail}", known_secrets),
        ) from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise TimeoutError("Offline HTTP request timed out.") from None
        raise ValueError(scrub_secrets(f"Offline HTTP request failed: {exc}", known_secrets)) from None
    except Exception as exc:
        raise ValueError(scrub_secrets(f"Offline HTTP request failed: {exc}", known_secrets)) from None
