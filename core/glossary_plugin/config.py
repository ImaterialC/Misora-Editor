#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Immutable configuration and activation predicate for GLOSS-01 (DL-01).

Pure Python standard library only. Default-OFF and total fail-closed parsing.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping

RUNTIME_DORMANT = "Dormant"
RUNTIME_ARMED_UNCHECKED = "Armed (Unchecked)"
RUNTIME_ARMED_READY = "Armed (Ready)"
RUNTIME_ARMED_UNAVAILABLE = "Armed (Unavailable)"


@dataclass(frozen=True)
class GlossaryConfig:
    """Committed user configuration for the read-only Canonical Glossary v3 plugin."""

    enabled: bool = False
    glossary_path: str = ""

    @property
    def is_armed(self) -> bool:
        """Arming depends strictly on committed configuration, never catalogue validity."""
        return (
            type(self.enabled) is bool
            and self.enabled is True
            and isinstance(self.glossary_path, str)
            and bool(self.glossary_path.strip())
        )

    def runtime_state(self, last_load_status: str = "unchecked") -> str:
        """Return human-readable runtime state label."""
        if not self.is_armed:
            return RUNTIME_DORMANT
        if last_load_status == "ready":
            return RUNTIME_ARMED_READY
        if last_load_status == "unavailable":
            return RUNTIME_ARMED_UNAVAILABLE
        return RUNTIME_ARMED_UNCHECKED

    @classmethod
    def from_dict(cls, data: Any) -> "GlossaryConfig":
        """Total, fail-closed deserialization from misora_config.json['glossary'].

        - Accepts only real Booleans (`type(val) is bool`) for `enabled`.
        - Accepts only strings for `glossary_path`.
        - Preserves configured `glossary_path` even when `enabled` is False.
        - Never raises on malformed startup configuration.
        """
        if not isinstance(data, Mapping):
            return cls(enabled=False, glossary_path="")

        raw_enabled = data.get("enabled")
        enabled = raw_enabled if type(raw_enabled) is bool else False

        raw_path = data.get("glossary_path")
        glossary_path = raw_path if isinstance(raw_path, str) else ""

        return cls(enabled=enabled, glossary_path=glossary_path)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dedicated top-level 'glossary' config block."""
        return {
            "enabled": bool(self.enabled) if type(self.enabled) is bool else False,
            "glossary_path": self.glossary_path if isinstance(self.glossary_path, str) else "",
        }
