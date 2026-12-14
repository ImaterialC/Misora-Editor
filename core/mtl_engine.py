#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mtl_engine - Multi-Source Machine Translation (MTL) and Tag-Safe Preprocessing.
Supports Google (GTX), DeepL API, Local/Offline MT (Sugoi/LibreTranslate), OpenAI/LLM endpoints,
and local XUAT dictionary caching using Python standard library only (urllib.request).
"""
from __future__ import annotations

import ipaddress
import json
import queue
import re
import ssl
import sys
import threading
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.ngui_tags import TagMasker
from core.security import protect_secret, unprotect_secret, redact_secret

# Supported engine names
MTL_ENGINES = ["Google", "DeepL", "Local / Sugoi", "LLM / OpenAI", "XUAT Cache"]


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
def _validate_llm_endpoint_url(base_url: str, api_key: str) -> str:
    """Validate an LLM endpoint and refuse credential-bearing plaintext HTTP off-loopback."""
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

    normalized_host = hostname.lower()
    is_loopback = (
        normalized_host == "localhost"
        or normalized_host.endswith(".localhost")
    )
    if not is_loopback:
        try:
            is_loopback = ipaddress.ip_address(normalized_host).is_loopback
        except ValueError:
            is_loopback = False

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

    def to_dict(self, secure: bool = False) -> Dict[str, Any]:
        deepl_key = protect_secret(self.deepl_api_key) if secure else self.deepl_api_key
        llm_key = protect_secret(self.llm_api_key) if secure else self.llm_api_key
        return {
            "active_engine": self.active_engine,
            "src_lang": self.src_lang,
            "tgt_lang": self.tgt_lang,
            "deepl_api_key": deepl_key,
            "deepl_use_pro": self.deepl_use_pro,
            "local_mtl_url": self.local_mtl_url,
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
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MTLConfig":
        cfg = cls()
        if not isinstance(data, dict):
            return cfg
        for k in (
            "active_engine", "src_lang", "tgt_lang", "local_mtl_url",
            "llm_base_url", "llm_model", "llm_system_prompt"
        ):
            if isinstance(data.get(k), str):
                setattr(cfg, k, data[k])
        # Automatically decrypt DPAPI-protected secrets (Rule 17)
        if "deepl_api_key" in data and isinstance(data["deepl_api_key"], str):
            cfg.deepl_api_key = unprotect_secret(data["deepl_api_key"])
        if "llm_api_key" in data and isinstance(data["llm_api_key"], str):
            cfg.llm_api_key = unprotect_secret(data["llm_api_key"])
        for k in ("deepl_use_pro", "protect_tags", "use_xuat_cache", "ai_prompt_include_header", "ai_prompt_include_speaker"):
            if isinstance(data.get(k), bool):
                setattr(cfg, k, data[k])
        for k in ("timeout_sec", "rate_limit_delay"):
            if isinstance(data.get(k), (int, float)):
                setattr(cfg, k, float(data[k]))
        return cfg


class MTLEngine:
    """
    Unified translation client executing HTTP requests to various MTL providers.
    All calls are synchronous; use translate_async() or threading for UI responsiveness.
    """

    def __init__(self, config: Optional[MTLConfig] = None):
        self.config: MTLConfig = config or MTLConfig()
        # Enforce valid TLS certificate and hostname verification on all outbound requests (Rule 18)
        self._ssl_ctx = _get_shared_ssl_context()

    def translate(self, text: str, config: Optional[MTLConfig] = None, xuat_cache: Optional[Any] = None) -> str:
        """Translate a single text string using the configured active engine."""
        cfg = config or self.config
        raw = text.strip()
        if not raw:
            return ""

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

        # 2. Tag protection
        tag_map: Dict[str, str] = {}
        to_translate = text
        if cfg.protect_tags:
            to_translate, tag_map = TagMasker.mask(text)

        # 3. Route to engine
        engine_name = cfg.active_engine
        if engine_name == "Google":
            translated = self._translate_google(to_translate, cfg)
        elif engine_name == "DeepL":
            translated = self._translate_deepl(to_translate, cfg)
        elif engine_name == "Local / Sugoi":
            translated = self._translate_local(to_translate, cfg)
        elif engine_name == "LLM / OpenAI":
            translated = self._translate_llm(to_translate, cfg)
        elif engine_name == "XUAT Cache":
            raise ValueError("No matching translation found in loaded XUAT dictionary.")
        else:
            # Fallback to Google
            translated = self._translate_google(to_translate, cfg)

        # 4. Demask tags
        if cfg.protect_tags and tag_map:
            translated = TagMasker.unmask(translated, tag_map)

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
        with urllib.request.urlopen(req, timeout=cfg.timeout_sec, context=self._ssl_ctx) as resp:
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
        with urllib.request.urlopen(req, timeout=cfg.timeout_sec, context=self._ssl_ctx) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            translations = data.get("translations", [])
            if not translations:
                raise ValueError("No translation returned by DeepL API")
            return translations[0].get("text", "")

    def _translate_local(self, text: str, cfg: MTLConfig) -> str:
        """Call Local Sugoi Toolkit or LibreTranslate instance."""
        url = cfg.local_mtl_url.strip()
        if not url:
            raise ValueError("Local MT URL is empty.")

        # Check if LibreTranslate format
        if "translate" in url or ":5000" in url:
            payload = {
                "q": text,
                "source": cfg.src_lang,
                "target": cfg.tgt_lang,
                "format": "text",
            }
            body = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json", "User-Agent": "Misora-Local"}
            )
            with urllib.request.urlopen(req, timeout=cfg.timeout_sec, context=self._ssl_ctx) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("translatedText", "")
        else:
            # Default Sugoi Toolkit endpoint format (port 14366)
            payload = {"message": "translate", "content": text}
            body = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json", "User-Agent": "Misora-Sugoi"}
            )
            with urllib.request.urlopen(req, timeout=cfg.timeout_sec, context=self._ssl_ctx) as resp:
                raw_resp = resp.read().decode("utf-8")
                try:
                    data = json.loads(raw_resp)
                    if isinstance(data, str):
                        return data
                    if isinstance(data, dict):
                        return data.get("translation") or data.get("result") or raw_resp
                except Exception:
                    pass
                return raw_resp.strip()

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
        with urllib.request.urlopen(req, timeout=cfg.timeout_sec, context=self._ssl_ctx) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            choices = data.get("choices", [])
            if not choices:
                raise ValueError("No completions returned by LLM endpoint.")
            msg = choices[0].get("message", {})
            return (msg.get("content") or "").strip()

    def _test_deepl_usage(self, cfg: MTLConfig) -> Tuple[bool, str]:
        """Test DeepL connectivity using free /v2/usage endpoint without consuming character quota (DEEPL-TEST-COST)."""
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
        with urllib.request.urlopen(req, timeout=cfg.timeout_sec, context=self._ssl_ctx) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            used = data.get("character_count", 0)
            limit = data.get("character_limit", 0)
            return True, f"DeepL Connected: {used:,} / {limit:,} characters used"

    def test_connection(
        self,
        config: Optional[MTLConfig] = None,
        xuat_cache: Optional[Any] = None,
    ) -> Tuple[bool, str]:
        """Test the specified or active engine with a sample query or usage check."""
        cfg = config or self.config
        if cfg.active_engine == "DeepL":
            try:
                return self._test_deepl_usage(cfg)
            except Exception as exc:
                return False, f"DeepL Connection Failed: {exc}"

        if cfg.active_engine == "XUAT Cache":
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

        # A connection test must exercise the selected provider.
        cfg = MTLConfig.from_dict(cfg.to_dict())
        cfg.use_xuat_cache = False
        test_phrase = "こんにちは、騎士君！"
        try:
            res = self.translate(test_phrase, config=cfg, xuat_cache=xuat_cache)
            if res:
                return True, f"Success: '{test_phrase}' -> '{res}'"
            return False, "Engine returned empty response."
        except Exception as exc:
            return False, f"Connection Failed: {exc}"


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
) -> threading.Thread:
    """Run translation in a background worker thread (Rule 15 Tk-free contract)."""
    def worker():
        if cancel_event is not None and cancel_event.is_set():
            return
        try:
            engine = MTLEngine(config)
            result = engine.translate(text, config=config, xuat_cache=xuat_cache)
            if cancel_event is not None and cancel_event.is_set():
                return
            if out_queue is not None:
                out_queue.put(("success", metadata, result))
            if on_success is not None:
                on_success(result)
        except Exception as exc:
            if cancel_event is not None and cancel_event.is_set():
                return
            if out_queue is not None:
                out_queue.put(("error", metadata, str(exc)))
            if on_error is not None:
                on_error(str(exc))

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return t
