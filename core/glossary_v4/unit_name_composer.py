"""Compose approved names without inferring a speaker."""
from __future__ import annotations

import re
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from .catalog import Snapshot

UNIT_VARIANT_RE = re.compile(r"^([^（）()]+)[（(]([^（）()]+)[）)]$")


def normalize_jp_key(value: str) -> str:
    """Normalize JP character/variant keys across full-width/ASCII ampersands and spacing."""
    value = value.replace("＆", "&")
    value = re.sub(r"\s+", " ", value).strip()
    return re.sub(r"\s*&\s*", "&", value)


def normalize_variant_jp(value: str) -> str:
    """Normalize variant tags across full-width/ASCII ampersands and spacing."""
    return normalize_jp_key(value)


class UnitNameComposer:
    def __init__(self, snapshot: Snapshot) -> None:
        self.displays = {uid: item["display_en"] for uid, item in snapshot.units["exceptions"].items()}
        for uid, owner in snapshot.units["references"].items():
            row = snapshot.character(owner)
            if "\uff08" in row["jp"] and row["jp"].endswith("\uff09"):
                self.displays[uid] = row["en"]
        self.char_by_jp = {}
        self.variant_by_jp = {}
        for domain, index in (("characters", self.char_by_jp), ("variants", self.variant_by_jp)):
            for row in snapshot.domain(domain):
                if row.get("status") != "deprecated":
                    for surface in (row["jp"], *row.get("aliases_jp", ())):
                        index[normalize_jp_key(surface)] = row["en"]

    def compose(self, jp_unit_name: str, unit_id: Optional[int] = None) -> str:
        """Deterministically compose English unit_name from JP name and optional unit_id."""
        if unit_id is not None and str(unit_id) in self.displays:
            return self.displays[str(unit_id)]

        raw = jp_unit_name.strip()
        if normalize_jp_key(raw) in self.char_by_jp:
            return self.char_by_jp[normalize_jp_key(raw)]
        if ("（" in raw or "）" in raw) and ("(" in raw or ")" in raw):
            raise KeyError(f"Mixed parentheses: {raw!r}")
        m = UNIT_VARIANT_RE.match(raw)
        if m:
            base_jp, var_jp = m.group(1).strip(), m.group(2).strip()
            base_en = self.char_by_jp.get(normalize_jp_key(base_jp))
            var_en = self.variant_by_jp.get(normalize_variant_jp(var_jp))
            if base_en is None:
                raise KeyError(f"Unknown character base name in unit_name: {base_jp!r}")
            if var_en is None:
                raise KeyError(f"Unknown variant tag in unit_name: {var_jp!r}")
            return f"{base_en} ({var_en})"

        raise KeyError(f"Unknown unit_name: {raw!r}")
