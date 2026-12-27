"""Dynamic lookup for legacy symbols exposed by the monolithic misora module.

This module intentionally does not import misora and does not cache host lookups.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Optional


_MISSING = object()


def _get_legacy_host_module() -> Optional[ModuleType]:
    mod = sys.modules.get("misora")
    if mod is not None:
        if hasattr(mod, "MisoraApp"):
            return mod
        main_mod = sys.modules.get("__main__")
        if (
            main_mod is not None
            and hasattr(main_mod, "MisoraApp")
            and Path(str(getattr(main_mod, "__file__", ""))).name == "misora.py"
        ):
            return main_mod
        return mod

    main_mod = sys.modules.get("__main__")
    if (
        main_mod is not None
        and hasattr(main_mod, "MisoraApp")
        and Path(str(getattr(main_mod, "__file__", ""))).name == "misora.py"
    ):
        return main_mod
    return None


def resolve_legacy_symbol(name: str, fallback: Any) -> Any:
    mod = _get_legacy_host_module()
    if mod is None:
        return fallback
    candidate = getattr(mod, name, _MISSING)
    return fallback if candidate is _MISSING else candidate


def resolve_legacy_callable(
    name: str,
    fallback: Callable[..., Any],
) -> Callable[..., Any]:
    candidate = resolve_legacy_symbol(name, _MISSING)
    return candidate if callable(candidate) else fallback


class _LegacyHost:
    """Resolve kernel dependencies on each access, including patches made after import."""

    def __getattr__(self, name: str) -> Any:
        value = resolve_legacy_symbol(name, _MISSING)
        if value is _MISSING:
            raise AttributeError(f"Legacy host symbol {name!r} is unavailable")
        return value


legacy_host = _LegacyHost()

__all__ = ["resolve_legacy_symbol", "resolve_legacy_callable", "legacy_host"]
