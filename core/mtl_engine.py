#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mtl_engine - Multi-Source Machine Translation (MTL) and Tag-Safe Preprocessing.
Supports Google (GTX), DeepL API, Local/Offline MT (Sugoi/LibreTranslate), OpenAI/LLM endpoints,
and local XUAT dictionary caching using Python standard library only (urllib.request).
"""
from __future__ import annotations

import inspect
import ipaddress
import json
import queue
import re
import ssl
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.mtl_plugins import (
    OFFLINE_ENGINES,
    OfflinePluginRuntime,
    checked_seconds,
    credential_name,
    get_offline_plugin,
    scrub_secrets,
)
from core.mtl_plugins.atlas_supervisor import RequestCancelledError
from core.ngui_tags import TagMasker
from core.security import protect_secret, unprotect_secret, redact_secret

# Supported engine names
MTL_ENGINES = [
    "Google",
    "DeepL",
    "Local / Sugoi",
    "Custom Offline HTTP",
    "ATLAS V14 (32-bit Bridge)",
    "LLM / OpenAI",
    "Custom Offline CLI",
    "XUAT Cache",
]

EXTERNAL_ENGINES = tuple(engine for engine in MTL_ENGINES if engine != "XUAT Cache")


def _engine_ids(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    return list(dict.fromkeys(e for e in value if isinstance(e, str) and e in EXTERNAL_ENGINES))


def normalize_display_names(names: Any) -> Dict[str, str]:
    if not isinstance(names, dict):
        return {}
    return {
        engine: label
        for engine, raw in names.items()
        if engine in EXTERNAL_ENGINES and isinstance(raw, str)
        and (label := " ".join(raw.splitlines()).strip()[:32].rstrip()) and label.isprintable()
    }


_MARKER_COLLISION_RE = TagMasker.MARKER_RE
_STDLIB_URLOPEN = urllib.request.urlopen
_SENSITIVE_REDIRECT_HEADERS = frozenset({"authorization", "proxy-authorization", "cookie"})


def _url_origin(url: str) -> Tuple[str, str, int]:
    """Return normalized (scheme, host, port) tuple for redirect origin comparison."""
    parsed = urllib.parse.urlparse(url)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    port = parsed.port
    if port is None:
        port = 443 if scheme == "https" else (80 if scheme == "http" else 0)
    return scheme, host, port


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Block https->http downgrades, validate redirect targets, and strip auth cross-origin."""

    def __init__(self, validator: Optional[Callable[[urllib.request.Request, str], None]] = None):
        super().__init__()
        self._validator = validator

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        orig_scheme, orig_host, orig_port = _url_origin(req.full_url)
        new_scheme, new_host, new_port = _url_origin(newurl)
        if orig_scheme == "https" and new_scheme != "https":
            raise urllib.error.URLError(
                f"Refusing insecure redirect downgrade from https:// to {new_scheme or '?'}://"
            )
        if new_scheme not in ("http", "https") or not new_host:
            raise urllib.error.URLError("Refusing redirect to unsupported or malformed URL.")
        if self._validator is not None:
            try:
                self._validator(req, newurl)
            except ValueError as exc:
                raise urllib.error.URLError(str(exc)) from exc
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is None:
            return None
        if (orig_scheme, orig_host, orig_port) != (new_scheme, new_host, new_port):
            for hdr_dict in (new_req.headers, new_req.unredirected_hdrs):
                for key in list(hdr_dict.keys()):
                    if key.lower() in _SENSITIVE_REDIRECT_HEADERS:
                        hdr_dict.pop(key, None)
        return new_req


def _open_url_safe(
    req: urllib.request.Request,
    *,
    timeout: float,
    ssl_ctx: ssl.SSLContext,
    validator: Optional[Callable[[urllib.request.Request, str], None]] = None,
):
    """Open URL with redirect hardening while preserving legacy urllib.request.urlopen test patches."""
    if urllib.request.urlopen is not _STDLIB_URLOPEN:
        return urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx)
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ssl_ctx),
        _SafeRedirectHandler(validator=validator),
    )
    return opener.open(req, timeout=timeout)


def _call_with_supported_kwargs(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Forward only kwargs accepted by fn's signature (preserves monkeypatch test doubles without **kwargs)."""
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return fn(*args)
    params = sig.parameters
    has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    filtered = kwargs if has_var_kw else {k: v for k, v in kwargs.items() if k in params}
    return fn(*args, **filtered)


def _get_app_version() -> str:
    """Retrieve application version from root __init__.py as single source of truth (Rule 21 / HYG-06)."""
    try:
        init_file = Path(__file__).resolve().parent.parent / "__init__.py"
        if init_file.is_file():
            for line in init_file.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("__version__"):
                    parts = line.split("=")
                    if len(parts) == 2:
                        return parts[1].strip().strip('"\'')
    except Exception:
        pass
    return "0.0.0-unknown"


APP_VERSION = _get_app_version()

_shared_ssl_ctx: Optional[ssl.SSLContext] = None
_shared_ssl_lock = threading.Lock()


def _get_shared_ssl_context() -> ssl.SSLContext:
    """Return a shared module-level SSLContext (avoids per-instance Windows cert store reloads)."""
    global _shared_ssl_ctx
    if _shared_ssl_ctx is None:
        with _shared_ssl_lock:
            if _shared_ssl_ctx is None:
                _shared_ssl_ctx = ssl.create_default_context()
    return _shared_ssl_ctx

# Default system prompt for LLM translation
def _require_resolved(key: str) -> None:
    if key.strip().casefold().startswith("dpapi:"):
        raise ValueError("Stored credential could not be decrypted. Re-enter the API key.")


def _validate_llm_endpoint_url(base_url: str, api_key: str) -> str:
    """Validate an LLM endpoint and refuse credential-bearing plaintext HTTP off-loopback."""
    _require_resolved(api_key)
    invalid_message = "Invalid LLM endpoint URL; expected an http:// or https:// URL with a hostname."
    try:
        parsed = urllib.parse.urlparse(base_url)
        scheme = (parsed.scheme or "").lower()
        hostname = parsed.hostname
        # Accessing .port validates malformed and out-of-range ports without connecting.
        parsed.port
    except (TypeError, ValueError):
        raise ValueError(invalid_message) from None

    if scheme not in {"http", "https"} or not hostname:
        raise ValueError(invalid_message)

    if parsed.username is not None or any(
        credential_name(field.partition("=")[0]) for field in re.split("[&;]", parsed.query)
    ):
        raise ValueError("Credentials embedded in the endpoint URL are not supported.")

    try:
        is_loopback = ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        is_loopback = hostname.lower() == "localhost"

    if scheme == "http" and api_key.strip() and not is_loopback:
        raise ValueError(
            "Refusing to send LLM API key over insecure plaintext HTTP to a non-loopback host. "
            "Use https:// or a local loopback endpoint."
        )
    return base_url


DEFAULT_LLM_PROMPT = (
    "You are an expert Japanese-to-English visual novel and game localization translator "
    "for 'Princess Connect! Re:Dive'. Translate the dialogue naturally while maintaining character "
    "voice and personality. Strictly preserve all placeholders and tags such as __TAG_0__, "
    "__VAR_0__, {playername}, and {0}. Output only the translated dialogue without commentary."
)


@dataclass
class MTLConfig:
    active_engine: str = "Google"
    src_lang: str = "ja"
    tgt_lang: str = "en"
    deepl_api_key: str = ""
    deepl_use_pro: bool = False
    local_mtl_url: str = "http://127.0.0.1:14366"
    local_mtl_trusted: bool = False
    local_mtl_trusted_url: str = ""
    custom_offline_http_url: str = "http://127.0.0.1:8080/translate"
    custom_offline_http_token: str = ""
    custom_offline_http_trusted: bool = False
    custom_offline_http_trusted_url: str = ""
    custom_cli_exe: str = ""
    custom_cli_args: str = "[]"
    custom_cli_protocol: str = "json_stdin"
    custom_cli_trusted: bool = False
    custom_cli_trusted_identity: str = ""
    atlas_python32_path: str = ""
    atlas_dll_dir: str = ""
    atlas_trusted: bool = False
    atlas_trusted_identity: str = ""
    llm_base_url: str = "http://127.0.0.1:11434/v1"
    llm_api_key: str = ""
    llm_model: str = "qwen2.5:7b"
    llm_system_prompt: str = DEFAULT_LLM_PROMPT
    protect_tags: bool = True
    use_xuat_cache: bool = True
    timeout_sec: float = 12.0
    rate_limit_delay: float = 0.4
    ai_prompt_include_header: bool = True
    ai_prompt_include_speaker: bool = True
    mtl_display_names: Dict[str, str] = field(default_factory=dict)
    mtl_auto_translate: bool = True
    mtl_pinned_engines: List[str] = field(default_factory=list)
    mtl_engine_order: List[str] = field(default_factory=lambda: list(EXTERNAL_ENGINES))

    def __setattr__(self, name, value):
        if name in ("custom_cli_exe", "custom_cli_args", "custom_cli_protocol"):
            if name in vars(self) and vars(self)[name] != value:
                self.custom_cli_trusted = False
                self.custom_cli_trusted_identity = ""
        super().__setattr__(name, value)

    def to_dict(self, secure: bool = False) -> Dict[str, Any]:
        deepl_key = protect_secret(self.deepl_api_key) if secure else self.deepl_api_key
        llm_key = protect_secret(self.llm_api_key) if secure else self.llm_api_key
        if not secure:
            custom_token = self.custom_offline_http_token
        elif sys.platform == "win32":
            custom_token = protect_secret(self.custom_offline_http_token)
        elif isinstance(self.custom_offline_http_token, str) and self.custom_offline_http_token.startswith("dpapi:"):
            # Preserve Windows-encrypted DPAPI blobs untouched when saving on non-Windows.
            custom_token = self.custom_offline_http_token
        else:
            # Never persist plaintext custom HTTP bearer tokens on non-Windows without DPAPI.
            custom_token = ""
        return {
            "active_engine": self.active_engine,
            "src_lang": self.src_lang,
            "tgt_lang": self.tgt_lang,
            "deepl_api_key": deepl_key,
            "deepl_use_pro": self.deepl_use_pro,
            "local_mtl_url": self.local_mtl_url,
            "local_mtl_trusted": self.local_mtl_trusted,
            "local_mtl_trusted_url": self.local_mtl_trusted_url,
            "custom_offline_http_url": self.custom_offline_http_url,
            "custom_offline_http_token": custom_token,
            "custom_offline_http_trusted": self.custom_offline_http_trusted,
            "custom_offline_http_trusted_url": self.custom_offline_http_trusted_url,
            "custom_cli_exe": self.custom_cli_exe,
            "custom_cli_args": self.custom_cli_args,
            "custom_cli_protocol": self.custom_cli_protocol,
            "custom_cli_trusted": self.custom_cli_trusted,
            "custom_cli_trusted_identity": self.custom_cli_trusted_identity,
            "atlas_python32_path": self.atlas_python32_path,
            "atlas_dll_dir": self.atlas_dll_dir,
            "atlas_trusted": self.atlas_trusted,
            "atlas_trusted_identity": self.atlas_trusted_identity,
            "llm_base_url": self.llm_base_url,
            "llm_api_key": llm_key,
            "llm_model": self.llm_model,
            "llm_system_prompt": self.llm_system_prompt,
            "protect_tags": self.protect_tags,
            "use_xuat_cache": self.use_xuat_cache,
            "timeout_sec": self.timeout_sec,
            "rate_limit_delay": self.rate_limit_delay,
            "ai_prompt_include_header": self.ai_prompt_include_header,
            "ai_prompt_include_speaker": self.ai_prompt_include_speaker,
            "mtl_display_names": dict(self.mtl_display_names),
            "mtl_auto_translate": self.mtl_auto_translate,
            "mtl_pinned_engines": list(self.mtl_pinned_engines),
            "mtl_engine_order": list(self.mtl_engine_order),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MTLConfig":
        cfg = cls()
        if not isinstance(data, dict):
            return cfg
        cfg.mtl_display_names = normalize_display_names(data.get("mtl_display_names"))
        cfg.mtl_pinned_engines = _engine_ids(data.get("mtl_pinned_engines"))
        order = _engine_ids(data.get("mtl_engine_order"))
        cfg.mtl_engine_order = order + [e for e in EXTERNAL_ENGINES if e not in order]
        if "active_engine" in data:
            raw_eng = data["active_engine"]
            cfg.active_engine = raw_eng if isinstance(raw_eng, str) else ""
        for k in (
            "src_lang", "tgt_lang", "local_mtl_url", "local_mtl_trusted_url",
            "custom_offline_http_url", "custom_offline_http_trusted_url",
            "custom_cli_exe", "custom_cli_args", "custom_cli_protocol", "custom_cli_trusted_identity",
            "atlas_python32_path", "atlas_dll_dir", "atlas_trusted_identity",
            "llm_base_url", "llm_model", "llm_system_prompt",
        ):
            if isinstance(data.get(k), str):
                setattr(cfg, k, data[k])
        # Automatically decrypt DPAPI-protected secrets (Rule 17)
        if "deepl_api_key" in data and isinstance(data["deepl_api_key"], str):
            cfg.deepl_api_key = unprotect_secret(data["deepl_api_key"])
        if "llm_api_key" in data and isinstance(data["llm_api_key"], str):
            cfg.llm_api_key = unprotect_secret(data["llm_api_key"])
        if "custom_offline_http_token" in data and isinstance(data["custom_offline_http_token"], str):
            cfg.custom_offline_http_token = unprotect_secret(data["custom_offline_http_token"])
        for k in (
            "deepl_use_pro",
            "local_mtl_trusted",
            "custom_offline_http_trusted",
            "atlas_trusted",
            "protect_tags",
            "use_xuat_cache",
            "ai_prompt_include_header",
            "ai_prompt_include_speaker",
            "mtl_auto_translate",
        ):
            if isinstance(data.get(k), bool):
                setattr(cfg, k, data[k])
        from core.mtl_plugins.custom_cli_plugin import config_identity
        cfg.custom_cli_trusted = (data.get("custom_cli_trusted") is True
                                  and bool(cfg.custom_cli_trusted_identity)
                                  and cfg.custom_cli_trusted_identity == config_identity(cfg))
        if not cfg.custom_cli_trusted:
            cfg.custom_cli_trusted_identity = ""
        for k in ("timeout_sec", "rate_limit_delay"):
            if isinstance(data.get(k), (int, float)) and not isinstance(data.get(k), bool):
                try:
                    setattr(cfg, k, checked_seconds(data[k], allow_zero=k == "rate_limit_delay"))
                except ValueError:
                    continue  # Retain the finite default for malformed persisted settings.
        return cfg


class MTLEngine:
    """
    Unified translation client executing HTTP requests to various MTL providers.
    All calls are synchronous; use translate_async() or threading for UI responsiveness.
    """

    def __init__(
        self,
        config: Optional[MTLConfig] = None,
        *,
        plugin_runtime: Optional[OfflinePluginRuntime] = None,
    ):
        self.config: MTLConfig = config or MTLConfig()
        self._plugin_runtime: Optional[OfflinePluginRuntime] = plugin_runtime
        # Enforce valid TLS certificate and hostname verification on all outbound requests (Rule 18)
        self._ssl_ctx = _get_shared_ssl_context()

    def translate(
        self,
        text: str,
        config: Optional[MTLConfig] = None,
        xuat_cache: Optional[Any] = None,
        *,
        cancel_event: Optional[threading.Event] = None,
        plugin_runtime: Optional[OfflinePluginRuntime] = None,
    ) -> str:
        """Translate a single text string using the configured active engine."""
        cfg = config or self.config
        runtime = plugin_runtime if plugin_runtime is not None else self._plugin_runtime
        if cancel_event is not None and cancel_event.is_set():
            raise RequestCancelledError("Translation request cancelled.")
        if not isinstance(text, str) or not text.strip():
            return ""
        raw = text.strip()

        if cfg.use_xuat_cache or cfg.active_engine == "XUAT Cache":
            if xuat_cache is None or not getattr(xuat_cache, "complete", True):
                raise ValueError("XUAT discovery incomplete. Refresh before translating.")
            if hasattr(xuat_cache, "lookup_provenance"):
                values = {entry.value for entry in xuat_cache.lookup_provenance(text)}
            elif hasattr(xuat_cache, "lookup_candidates"):
                values = {entry.value for entry in xuat_cache.lookup_candidates(raw).candidates}
            elif hasattr(xuat_cache, "lookup_translation"):
                values = {xuat_cache.lookup_translation(raw)}
            else:
                norm = re.sub(r"[\s\u3000]+", "", raw)
                values = {v for k, v in xuat_cache.items() if re.sub(r"[\s\u3000]+", "", k) == norm}
            values.discard(None)
            if len(values) > 1:
                raise ValueError("Conflicting XUAT translations. Review the sources in the MTL drawer.")
            if values:
                return values.pop()

        engine_name = getattr(cfg, "active_engine", None)
        if not isinstance(engine_name, str) or not engine_name.strip():
            raise ValueError(f"Unsupported or unknown MTL engine: {engine_name!r}")

        checked_seconds(cfg.timeout_sec)
        checked_seconds(cfg.rate_limit_delay, allow_zero=True)

        # 2. Tag protection (single pass)
        tag_map: Dict[str, str] = {}
        to_translate = text
        if cfg.protect_tags:
            if engine_name in ("ATLAS V14 (32-bit Bridge)", "Custom Offline CLI") and _MARKER_COLLISION_RE.search(text):
                raise ValueError(
                    "Input contains literal '__M_<n>__' text that collides with protected tag placeholders."
                )
            to_translate, tag_map = TagMasker.mask(text)

        # 3. Fail-closed route to engine (zero implicit Google fallback)
        if engine_name == "Google":
            translated = self._translate_google(to_translate, cfg)
        elif engine_name == "DeepL":
            translated = self._translate_deepl(to_translate, cfg)
        elif engine_name == "LLM / OpenAI":
            translated = self._translate_llm(to_translate, cfg)
        elif engine_name == "XUAT Cache":
            raise ValueError("No matching translation found in loaded XUAT dictionary.")
        else:
            offline_fn = get_offline_plugin(engine_name)
            if offline_fn is None:
                raise ValueError(f"Unsupported or unknown MTL engine: {engine_name!r}")
            expected_markers = tuple(f"__M_{k}__" for k in tag_map) if cfg.protect_tags else None
            translated = _call_with_supported_kwargs(
                offline_fn,
                to_translate,
                cfg,
                plugin_runtime=runtime,
                ssl_ctx=self._ssl_ctx,
                cancel_event=cancel_event,
                expected_markers=expected_markers,
            )

        # 4. Demask tags
        if cfg.protect_tags:
            translated = TagMasker.unmask(translated, tag_map, strict=True, source=text)

        return translated

    def _translate_google(self, text: str, cfg: MTLConfig) -> str:
        """Call free Google Translate (GTX) endpoint."""
        url = (
            "https://translate.googleapis.com/translate_a/single?"
            + urllib.parse.urlencode({
                "client": "gtx",
                "sl": cfg.src_lang,
                "tl": cfg.tgt_lang,
                "dt": "t",
                "q": text,
            })
        )
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                )
            }
        )
        def _validate_google_redirect(_req: urllib.request.Request, newurl: str) -> None:
            if _url_origin(newurl)[0] != "https":
                raise ValueError("Google Translate redirect must use https://")

        with _open_url_safe(
            req,
            timeout=cfg.timeout_sec,
            ssl_ctx=self._ssl_ctx,
            validator=_validate_google_redirect,
        ) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if not data or not isinstance(data, list) or not data[0]:
                raise ValueError("Empty response from Google Translate")
            chunks = []
            for item in data[0]:
                if item and isinstance(item, list) and len(item) > 0 and item[0]:
                    chunks.append(item[0])
            return "".join(chunks)

    def _translate_deepl(self, text: str, cfg: MTLConfig) -> str:
        """Call DeepL API (Free or Pro)."""
        _require_resolved(cfg.deepl_api_key)
        if not cfg.deepl_api_key.strip():
            raise ValueError("DeepL API Key is not configured. Please set it in Translator settings.")

        base_url = "https://api.deepl.com/v2/translate" if cfg.deepl_use_pro else "https://api-free.deepl.com/v2/translate"
        payload = {
            "text": [text],
            "target_lang": cfg.tgt_lang.upper(),
        }
        if cfg.src_lang and cfg.src_lang.lower() != "auto":
            payload["source_lang"] = cfg.src_lang.upper()

        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            base_url,
            data=body,
            headers={
                "Authorization": f"DeepL-Auth-Key {cfg.deepl_api_key.strip()}",
                "Content-Type": "application/json",
                "User-Agent": f"Misora-Story-Editor/{APP_VERSION}",
            }
        )
        def _validate_deepl_redirect(_req: urllib.request.Request, newurl: str) -> None:
            if _url_origin(newurl)[0] != "https":
                raise ValueError("DeepL redirect must use https://")

        with _open_url_safe(
            req,
            timeout=cfg.timeout_sec,
            ssl_ctx=self._ssl_ctx,
            validator=_validate_deepl_redirect,
        ) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            translations = data.get("translations", [])
            if not translations:
                raise ValueError("No translation returned by DeepL API")
            return translations[0].get("text", "")

    def _translate_local(self, text: str, cfg: MTLConfig) -> str:
        """Delegate Local / Sugoi translation through DEC-25 S1/S8 offline plugin."""
        from core.mtl_plugins.sugoi_plugin import translate as sugoi_translate

        return sugoi_translate(
            text,
            cfg,
            plugin_runtime=self._plugin_runtime,
            ssl_ctx=self._ssl_ctx,
        )

    def _translate_llm(self, text: str, cfg: MTLConfig) -> str:
        """Call OpenAI-compatible chat completion endpoint (Ollama, OpenRouter, etc.)."""
        base_url = cfg.llm_base_url.strip().rstrip("/")
        _validate_llm_endpoint_url(base_url, cfg.llm_api_key)
        if not base_url.endswith("/chat/completions"):
            endpoint = f"{base_url}/chat/completions"
        else:
            endpoint = base_url

        payload = {
            "model": cfg.llm_model.strip() or "qwen2.5:7b",
            "messages": [
                {"role": "system", "content": cfg.llm_system_prompt},
                {"role": "user", "content": text},
            ],
            "temperature": 0.3,
        }
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "Misora-LLM-Client",
        }
        if cfg.llm_api_key.strip():
            headers["Authorization"] = f"Bearer {cfg.llm_api_key.strip()}"

        req = urllib.request.Request(endpoint, data=body, headers=headers)
        def _validate_llm_redirect(_req: urllib.request.Request, newurl: str) -> None:
            _validate_llm_endpoint_url(newurl, cfg.llm_api_key)

        with _open_url_safe(
            req,
            timeout=cfg.timeout_sec,
            ssl_ctx=self._ssl_ctx,
            validator=_validate_llm_redirect,
        ) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            choices = data.get("choices", [])
            if not choices:
                raise ValueError("No completions returned by LLM endpoint.")
            msg = choices[0].get("message", {})
            return (msg.get("content") or "").strip()

    def _test_deepl_usage(self, cfg: MTLConfig) -> Tuple[bool, str]:
        """Test DeepL connectivity using free /v2/usage endpoint without consuming character quota (DEEPL-TEST-COST)."""
        checked_seconds(cfg.timeout_sec)
        _require_resolved(cfg.deepl_api_key)
        key = cfg.deepl_api_key.strip()
        if not key:
            return False, "DeepL API Key is not configured."
        base_url = "https://api.deepl.com/v2/usage" if cfg.deepl_use_pro else "https://api-free.deepl.com/v2/usage"
        req = urllib.request.Request(
            base_url,
            headers={
                "Authorization": f"DeepL-Auth-Key {key}",
                "User-Agent": f"Misora-Story-Editor/{APP_VERSION}",
            }
        )
        def _validate_deepl_usage_redirect(_req: urllib.request.Request, newurl: str) -> None:
            if _url_origin(newurl)[0] != "https":
                raise ValueError("DeepL redirect must use https://")

        with _open_url_safe(
            req,
            timeout=cfg.timeout_sec,
            ssl_ctx=self._ssl_ctx,
            validator=_validate_deepl_usage_redirect,
        ) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            used = data.get("character_count", 0)
            limit = data.get("character_limit", 0)
            return True, f"DeepL Connected: {used:,} / {limit:,} characters used"

    def test_connection(
        self,
        config: Optional[MTLConfig] = None,
        xuat_cache: Optional[Any] = None,
        *,
        cancel_event: Optional[threading.Event] = None,
        plugin_runtime: Optional[OfflinePluginRuntime] = None,
    ) -> Tuple[bool, str]:
        """Test the specified or active engine with a sample query or usage check."""
        cfg = config or self.config
        runtime = plugin_runtime if plugin_runtime is not None else self._plugin_runtime
        engine_name = getattr(cfg, "active_engine", None)
        if not isinstance(engine_name, str) or engine_name not in MTL_ENGINES:
            return False, f"Unsupported or unknown MTL engine: {engine_name!r}"

        if engine_name == "DeepL":
            try:
                return self._test_deepl_usage(cfg)
            except Exception as exc:
                return False, f"DeepL Connection Failed: {scrub_secrets(str(exc), (cfg.deepl_api_key,))}"

        if engine_name == "XUAT Cache":
            if not getattr(xuat_cache, "complete", True):
                return False, "XUAT discovery incomplete. Refresh before translating."
            if xuat_cache is None or not xuat_cache:
                return False, "XUAT Cache is empty or not loaded. Load a XUAT dictionary first."
            if hasattr(xuat_cache, "lookup_provenance") or hasattr(xuat_cache, "lookup_translation"):
                entry_count = getattr(xuat_cache, "entry_count", None)
                suffix = f" ({entry_count} entries)" if entry_count is not None else ""
                return True, f"XUAT Cache is ready{suffix}."
            try:
                sample_source, sample_translation = next(iter(xuat_cache.items()))
            except (AttributeError, StopIteration, TypeError):
                return False, "XUAT Cache is empty or invalid."
            if not sample_translation:
                return False, "XUAT Cache has no usable translations."
            return True, f"XUAT Cache ready: '{sample_source}' -> '{sample_translation}'"

        if engine_name in OFFLINE_ENGINES:
            if runtime is None:
                return False, f"{engine_name} requires saved user consent and active plugin runtime."
            try:
                runtime.require_consent(engine_name, cfg)
            except Exception as exc:
                return False, str(exc)

        # A connection test must exercise the selected provider without XUAT bypass.
        probe_cfg = MTLConfig.from_dict(cfg.to_dict())
        probe_cfg.use_xuat_cache = False
        test_phrase = "こんにちは、騎士君！"
        try:
            res = _call_with_supported_kwargs(
                self.translate,
                test_phrase,
                config=probe_cfg,
                xuat_cache=xuat_cache,
                cancel_event=cancel_event,
                plugin_runtime=runtime,
            )
            if res:
                return True, f"Success: '{test_phrase}' -> '{res}'"
            return False, "Engine returned empty response."
        except Exception as exc:
            cleaned = scrub_secrets(
                str(exc),
                (cfg.deepl_api_key, cfg.llm_api_key, cfg.custom_offline_http_token),
            )
            return False, f"Connection Failed: {cleaned}"


def translate_async(
    text: str,
    config: MTLConfig,
    on_success: Optional[Callable[[str], None]] = None,
    on_error: Optional[Callable[[str], None]] = None,
    xuat_cache: Optional[Dict[str, str]] = None,
    *,
    out_queue: Optional[queue.Queue] = None,
    metadata: Optional[Any] = None,
    cancel_event: Optional[threading.Event] = None,
    plugin_runtime: Optional[OfflinePluginRuntime] = None,
    on_cancel: Optional[Callable[[], None]] = None,
) -> threading.Thread:
    """Run translation in a background worker thread (Rule 15 Tk-free contract)."""
    def _emit_cancelled() -> None:
        if out_queue is not None:
            out_queue.put(("cancelled", metadata, "Cancelled"))
        if on_cancel is not None:
            on_cancel()

    def worker():
        if cancel_event is not None and cancel_event.is_set():
            _emit_cancelled()
            return
        try:
            engine = _call_with_supported_kwargs(MTLEngine, config, plugin_runtime=plugin_runtime)
            result = _call_with_supported_kwargs(
                engine.translate,
                text,
                config=config,
                xuat_cache=xuat_cache,
                cancel_event=cancel_event,
                plugin_runtime=plugin_runtime,
            )
            if cancel_event is not None and cancel_event.is_set():
                _emit_cancelled()
                return
            if out_queue is not None:
                out_queue.put(("success", metadata, result))
            if on_success is not None:
                on_success(result)
        except RequestCancelledError:
            _emit_cancelled()
        except Exception as exc:
            if cancel_event is not None and cancel_event.is_set():
                _emit_cancelled()
                return
            cleaned = scrub_secrets(
                str(exc),
                (
                    getattr(config, "deepl_api_key", ""),
                    getattr(config, "llm_api_key", ""),
                    getattr(config, "custom_offline_http_token", ""),
                ),
            )
            if out_queue is not None:
                out_queue.put(("error", metadata, cleaned))
            if on_error is not None:
                on_error(cleaned)

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return t
