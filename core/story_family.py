"""Canonical Story CLI keys and bundle layouts. Only local keys form paths."""
from dataclasses import dataclass
import re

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
        if self.name == "adv":
            return (sid + ".unity3d",)
        return full, full.removeprefix(self.group + "_")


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
