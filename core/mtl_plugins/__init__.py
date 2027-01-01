#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mtl_plugins - Static built-in offline MTL plugin registry and live S1 consent runtime.

Supports only static built-in offline engines behind core/mtl_engine.py (DEC-25):
- "Local / Sugoi"
- "Custom Offline HTTP"
- "Custom Offline CLI"
- "ATLAS V14 (32-bit Bridge)"
"""
from __future__ import annotations

import math
import os
from urllib.parse import unquote_plus
import re
import threading
from typing import Any, Callable, Dict, Iterable, Optional, Tuple

OFFLINE_ENGINES: Tuple[str, ...] = (
    "Local / Sugoi",
    "Custom Offline HTTP",
    "ATLAS V14 (32-bit Bridge)",
    "Custom Offline CLI",
)

_BEARER_RE = re.compile(r"(Bearer\s+)([^\s,;\"']+)", re.IGNORECASE)
_DEEPL_KEY_RE = re.compile(r"(DeepL-Auth-Key\s+)([^\s,;\"']+)", re.IGNORECASE)
_DPAPI_RE = re.compile(r"dpapi:[^\s,;\"'&]+", re.IGNORECASE)
_QUERY_SECRET_RE = re.compile(r"([?&;])([^?&;=\s]+)=([^&;\s]*)")
_USERINFO_RE = re.compile(r"(https?://)[^/\s?#]*@", re.IGNORECASE)
_SK_TOKEN_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b")


def credential_name(name: str) -> bool:
    return re.sub(r"[-_\s]", "", unquote_plus(name).casefold()) in {
        "apikey", "authkey", "key", "token", "accesstoken", "secret", "clientsecret",
        "auth", "authorization", "password", "passwd", "pwd",
    }


def checked_seconds(value: float, *, allow_zero: bool = False) -> float:
    # Bound even finite JSON numbers before converting huge integers to float.
    if (type(value) not in (float, int) or not 0 <= value <= 86400
            or not math.isfinite(value) or (not value and not allow_zero)):
        raise ValueError("Invalid service timeout or delay")
    return float(value)


def scrub_secrets(text: str, known_secrets: Iterable[str] = ()) -> str:
    """Scrub only matched secret tokens/patterns from diagnostics while preserving surrounding text."""
    if not text or not isinstance(text, str):
        return ""
    out = text
    for secret in known_secrets:
        if isinstance(secret, str):
            s = secret.strip()
            if len(s) >= 4:
                out = out.replace(s, "[REDACTED]")
    out = _DPAPI_RE.sub("[REDACTED_DPAPI]", out)
    out = _BEARER_RE.sub(r"\1[REDACTED]", out)
    out = _DEEPL_KEY_RE.sub(r"\1[REDACTED]", out)
    out = _USERINFO_RE.sub(r"\1[REDACTED]@", out)
    out = _QUERY_SECRET_RE.sub(
        lambda m: f"{m[1]}{m[2]}=[REDACTED]" if credential_name(m[2]) else m[0], out,
    )
    out = _SK_TOKEN_RE.sub("[REDACTED]", out)
    return out


def canonical_atlas_identity(python32_path: str, dll_dir: str) -> str:
    """Return a canonical identity string for an ATLAS 32-bit bridge target without resolving symlinks."""
    py_str = (python32_path or "").strip()
    dll_str = (dll_dir or "").strip()
    if not py_str or not dll_str:
        return ""
    norm_py = os.path.normcase(os.path.normpath(py_str))
    norm_dll = os.path.normcase(os.path.normpath(dll_str))
    return f"{norm_py}|{norm_dll}"


def canonical_cli_identity(exe, args, protocol):
    from core.mtl_plugins.custom_cli_plugin import canonical_cli_identity as identity
    return identity(exe, args, protocol)


def _trusted_cli(cfg):
    from core.mtl_plugins.custom_cli_plugin import config_identity
    identity = config_identity(cfg)
    if (getattr(cfg, "custom_cli_trusted", False) is True
            and getattr(cfg, "custom_cli_trusted_identity", "") == identity):
        return identity
    return ""


class OfflinePluginRuntime:
    """App-owned runtime holding authoritative live S1 consent/identity state and the ATLAS supervisor."""

    def __init__(self, config: Optional[Any] = None, *, atlas_supervisor: Optional[Any] = None) -> None:
        self._lock = threading.RLock()
        self._sugoi_trusted: bool = False
        self._sugoi_trusted_url: str = ""
        self._custom_http_trusted: bool = False
        self._custom_http_trusted_url: str = ""
        self._cli_identity = ""
        self._atlas_trusted: bool = False
        self._atlas_trusted_identity: str = ""
        if atlas_supervisor is None:
            from core.mtl_plugins.atlas_supervisor import AtlasSupervisor

            atlas_supervisor = AtlasSupervisor()
        self.atlas_supervisor = atlas_supervisor
        if config is not None:
            self.sync_from_config(config)

    def sync_from_config(self, cfg: Any) -> None:
        """Synchronize authoritative live S1 consent/identity state from a committed MTLConfig."""
        if cfg is None:
            return
        local_url = (getattr(cfg, "local_mtl_url", "") or "").strip()
        local_trusted_url = (getattr(cfg, "local_mtl_trusted_url", "") or "").strip()
        local_trusted = bool(getattr(cfg, "local_mtl_trusted", False)) and bool(local_url) and (local_trusted_url == local_url)

        custom_url = (getattr(cfg, "custom_offline_http_url", "") or "").strip()
        custom_trusted_url = (getattr(cfg, "custom_offline_http_trusted_url", "") or "").strip()
        custom_trusted = bool(getattr(cfg, "custom_offline_http_trusted", False)) and bool(custom_url) and (custom_trusted_url == custom_url)

        atlas_ident = canonical_atlas_identity(
            getattr(cfg, "atlas_python32_path", ""),
            getattr(cfg, "atlas_dll_dir", ""),
        )
        atlas_trusted_ident = (getattr(cfg, "atlas_trusted_identity", "") or "").strip()
        atlas_trusted = bool(getattr(cfg, "atlas_trusted", False)) and bool(atlas_ident) and (atlas_trusted_ident == atlas_ident)

        stop_atlas = False
        with self._lock:
            if (self._atlas_trusted and not atlas_trusted) or (
                self._atlas_trusted_identity and self._atlas_trusted_identity != atlas_ident
            ):
                stop_atlas = True
            self._sugoi_trusted = local_trusted
            self._sugoi_trusted_url = local_trusted_url if local_trusted else ""
            self._custom_http_trusted = custom_trusted
            self._custom_http_trusted_url = custom_trusted_url if custom_trusted else ""
            self._cli_identity = _trusted_cli(cfg)
            self._atlas_trusted = atlas_trusted
            self._atlas_trusted_identity = atlas_trusted_ident if atlas_trusted else ""

        if stop_atlas and self.atlas_supervisor is not None:
            self.atlas_supervisor.stop_worker(reason="ATLAS consent revoked or target changed")

    def require_consent(self, engine_id: str, cfg: Any) -> None:
        """Verify live S1 consent and bound provider identity immediately before I/O (fail closed)."""
        with self._lock:
            if engine_id == "Custom Offline CLI":
                if not self._cli_identity or _trusted_cli(cfg) != self._cli_identity:
                    raise ValueError("Custom Offline CLI requires saved consent for this executable, arguments and protocol.")
                return

            if engine_id == "Local / Sugoi":
                cur_url = (getattr(cfg, "local_mtl_url", "") or "").strip()
                cfg_trusted = bool(getattr(cfg, "local_mtl_trusted", False))
                cfg_bound = (getattr(cfg, "local_mtl_trusted_url", "") or "").strip()
                if not (
                    self._sugoi_trusted
                    and cfg_trusted
                    and cur_url
                    and self._sugoi_trusted_url == cur_url
                    and cfg_bound == cur_url
                ):
                    raise ValueError(
                        "Local / Sugoi requires saved user consent for the configured loopback endpoint "
                        "(configure and save in MTL Settings)."
                    )
                return

            if engine_id == "Custom Offline HTTP":
                cur_url = (getattr(cfg, "custom_offline_http_url", "") or "").strip()
                cfg_trusted = bool(getattr(cfg, "custom_offline_http_trusted", False))
                cfg_bound = (getattr(cfg, "custom_offline_http_trusted_url", "") or "").strip()
                if not (
                    self._custom_http_trusted
                    and cfg_trusted
                    and cur_url
                    and self._custom_http_trusted_url == cur_url
                    and cfg_bound == cur_url
                ):
                    raise ValueError(
                        "Custom Offline HTTP requires saved user consent for the configured loopback endpoint "
                        "(configure and save in MTL Settings)."
                    )
                return

            if engine_id == "ATLAS V14 (32-bit Bridge)":
                cur_ident = canonical_atlas_identity(
                    getattr(cfg, "atlas_python32_path", ""),
                    getattr(cfg, "atlas_dll_dir", ""),
                )
                cfg_trusted = bool(getattr(cfg, "atlas_trusted", False))
                cfg_bound = (getattr(cfg, "atlas_trusted_identity", "") or "").strip()
                if not (
                    self._atlas_trusted
                    and cfg_trusted
                    and cur_ident
                    and self._atlas_trusted_identity == cur_ident
                    and cfg_bound == cur_ident
                ):
                    raise ValueError(
                        "ATLAS V14 (32-bit Bridge) requires saved user consent for the configured 32-bit Python "
                        "and ATLAS directory (configure and save in MTL Settings)."
                    )
                return

            raise ValueError(f"Unsupported offline engine: {engine_id!r}")

    def shutdown(self) -> None:
        """Deterministically shut down all offline plugin workers and clear consent cache."""
        with self._lock:
            self._sugoi_trusted = False
            self._sugoi_trusted_url = ""
            self._custom_http_trusted = False
            self._custom_http_trusted_url = ""
            self._cli_identity = ""
            self._atlas_trusted = False
            self._atlas_trusted_identity = ""
        if self.atlas_supervisor is not None:
            self.atlas_supervisor.shutdown()


def get_offline_plugin(engine_id: str) -> Optional[Callable[..., str]]:
    """Return the static built-in offline plugin translate callable, or None if unknown."""
    if engine_id == "Local / Sugoi":
        from core.mtl_plugins.sugoi_plugin import translate

        return translate
    if engine_id == "Custom Offline HTTP":
        from core.mtl_plugins.custom_http_plugin import translate

        return translate
    if engine_id == "ATLAS V14 (32-bit Bridge)":
        from core.mtl_plugins.atlas_plugin import translate

        return translate
    if engine_id == "Custom Offline CLI":
        from core.mtl_plugins.custom_cli_plugin import translate

        return translate
    return None
