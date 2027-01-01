"""Read-only JP sound manifest and bounded CRI CueName evidence."""
from __future__ import annotations

import hashlib
import re
import struct
from collections import defaultdict
from functools import lru_cache

from . import story_config as config
from .installed_bundles import stamp


@lru_cache(maxsize=4)
def _manifest(path, identity):
    entries = {}
    for line in config.checked(path).read_text(encoding="utf-8-sig").splitlines():
        fields = line.split(",")
        if len(fields) < 5 or not fields[0].startswith("v/t/vo_adv_"):
            continue
        name = fields[0][4:]
        if name in entries or not re.fullmatch("[0-9a-fA-F]{32}", fields[1]):
            raise ValueError("Invalid or ambiguous audio manifest")
        entries[name] = (fields[1].lower(), int(fields[4]))
    if stamp(path) != identity:
        raise ValueError("Sound manifest changed")
    return entries, identity


def _cue_names(data):
    # Read only the known two-column UTF schema. Unfamiliar layouts stay unknown.
    for match in re.finditer(b"@UTF", data):
        start = match.start()
        size, flags, rows, strings, blobs, name, cols, width, count = struct.unpack_from(
            ">IHHIIIHHI", data, start + 4)
        base = start + 8
        if not (0 <= rows <= strings <= blobs <= size <= len(data) - base):
            continue
        table = data[base + strings:base + blobs]
        if table[name:name + 8] != b"CueName\0":
            continue
        if (flags or cols != 2 or width != 6 or rows + count * width > strings
                or data[start + 32:base + rows] != bytes.fromhex("5a000000085200000010")):
            raise ValueError("Unsupported CueName layout")
        names = set()
        for i in range(count):
            offset, _ = struct.unpack_from(">IH", data, base + rows + i * width)
            end = table.index(b"\0", offset)
            names.add(table[offset:end].decode("utf-8"))
        return names
    raise ValueError("No readable CueName table")


def _bank(root, name, entries, full):
    if name not in entries:
        raise ValueError(f"{name} absent from soundmanifest")
    digest, size = entries[name]
    path = config.checked(root / "v" / "t" / "awb" / name)
    if not path.is_file():
        path = config.checked(root / "v" / "t" / name)
    if not path.is_file() or path.stat().st_size != size:
        raise ValueError(f"{name} missing locally or wrong size")
    if name.endswith(".awb") and not full:
        return
    if name.endswith(".acb") and size > 16 * 1024 * 1024:
        raise ValueError("Oversized ACB")
    with path.open("rb") as stream:
        if name.endswith(".acb"):
            data = stream.read(size + 1)
            actual = hashlib.md5(data, usedforsecurity=False)
        else:
            actual = hashlib.md5(usedforsecurity=False)
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                actual.update(chunk)
    if actual.hexdigest() != digest:
        raise ValueError(f"{name} manifest hash mismatch")
    if name.endswith(".acb"):
        return _cue_names(data)


def check(audit, item, voices, *, full=False, evidence=None, unverified=None):
    """Scan can separate unavailable evidence. Merge must still receive every warning."""
    warnings = []
    unknown = warnings if unverified is None else unverified
    if not item.source or not item.source.version or not audit.paths.cdn_root:
        unknown.append("Audio unverified: no pinned JP version")
        return tuple(warnings)
    root = audit.paths.cdn_root
    groups = defaultdict(set)
    for voice in voices:
        match = re.fullmatch(r"(vo_adv_[0-9]+)_[0-9]+", voice)
        if match:
            groups[match[1]].add(voice)
        else:
            unknown.append(f"Unresolved voice alias {voice}")
    try:
        if not str(item.source.version).isdigit():
            raise ValueError("Unknown audio TruthVersion")
        manifest = config.checked(root / "manifests" / str(item.source.version) / "soundmanifest")
        entries, identity = _manifest(manifest, stamp(manifest))
    except (OSError, ValueError, config.StoryError) as exc:
        unknown.append(f"Audio unverified: {exc}")
        return tuple(warnings)
    if evidence is not None:
        evidence.update(path=str(manifest), stamp=identity)
    for bank, cues in groups.items():
        for name in (bank + ".acb", bank + ".awb"):
            if evidence is not None:
                evidence[name] = entries.get(name)
            try:
                names = _bank(root, name, entries, full)
                if names is not None and cues - names:
                    warnings.append(f"Absent from {bank} CueName table: " + ", ".join(sorted(cues - names)))
            except (OSError, ValueError, struct.error, config.StoryError) as exc:
                unknown.append(f"Audio unverified ({name}): {exc}")
    return tuple(warnings)
