"""Canonical Story CLI keys and bundle layouts. Only local keys form paths."""
import re
from dataclasses import dataclass
from pathlib import Path

from .lipsync_others import TRANSLATABLE_LIPSYNC_CATEGORIES


@dataclass(frozen=True)
class Family:
    name: str
    group: str
    prefix: str
    pattern: str

    @property
    def manifest(self):
        return self.group + "2_assetmanifest"

    def filename(self, sid):
        if not re.fullmatch(self.pattern, sid):
            raise ValueError(f"invalid {self.name} ID: {sid}")
        return self.prefix + sid + ".unity3d"

    def key(self, filename):
        match = re.fullmatch(rf"{self.prefix}({self.pattern})\.unity3d", filename)
        return match[1] if match else None

    def source_names(self, sid):
        full = self.filename(sid)
        names = (full, full.removeprefix(self.group + "_"))
        return (*names, sid + ".unity3d") if self.name == "lipsync" else names


ADV = Family("adv", "storydata", "storydata_", r"[0-9]{7}")
MOVIE = Family("movie", "storydata", "storydata_", r"movie_[0-9]{9}")
_categories = "|".join(sorted(TRANSLATABLE_LIPSYNC_CATEGORIES))
LIPSYNC = Family("lipsync", "lipsyncothers", "lipsyncothers_lipsync_", rf"(?:{_categories})_[0-9]+")
FAMILIES = {f.name: f for f in (ADV, MOVIE, LIPSYNC)}


def family_for(sid):
    for family in FAMILIES.values():
        if re.fullmatch(family.pattern, sid):
            return family
    raise ValueError(f"invalid bundle ID: {sid}")


DOC_KINDS = {ADV: "story", MOVIE: "movie_subtitle", LIPSYNC: "lipsync_others"}


def installed_identity(path_or_name):
    """A filename is only a candidate until the embedded asset confirms the ID."""
    name = Path(path_or_name).name.lower()
    if name.endswith(".unity3d"):
        for family in FAMILIES.values():
            stem = name[:-8].removeprefix(family.group + "_")
            if family is LIPSYNC:
                stem = stem.removeprefix("lipsync_")
            if re.fullmatch(family.pattern, stem) and name in family.source_names(stem):
                return family, stem
    return None


def matches_asset(family, sid, asset_name):
    name = str(asset_name or "").casefold()
    return name in {Path(n).stem for n in family.source_names(sid)}


def canonical_install_filename(path_or_name, *, doc_kind=None, asset_name=None):
    name = Path(path_or_name).name
    identity = installed_identity(name)
    if not identity:
        return name, None
    family, sid = identity
    canonical = family.filename(sid)
    if name.casefold() == canonical:
        return name, None
    if doc_kind is not None and doc_kind != DOC_KINDS[family]:
        return name, None
    if asset_name is not None and not matches_asset(family, sid, asset_name):
        return name, None
    if family is LIPSYNC and name.casefold() == sid + ".unity3d" and not (doc_kind or asset_name):
        return name, None
    return canonical, f"Auto-renamed for game: {name} → {canonical}"
