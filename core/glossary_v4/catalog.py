"""Read one complete native glossary. Snapshot identity covers the exact input bytes."""
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from types import MappingProxyType
from typing import Any, Literal

from .validation import validate

Domain = Literal["characters", "nicknames", "guilds", "locations", "terms", "variants"]
Record = Mapping[str, Any]
DOMAINS = ("characters", "nicknames", "guilds", "locations", "terms", "variants")
FILES = (*DOMAINS, "units", "rules", "honorifics")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _invalid(value):
    raise ValueError(f"invalid JSON constant {value}")



def decode(text: str):
    try:
        return json.loads(text, object_pairs_hook=_unique, parse_constant=_invalid,
                          parse_float=_invalid)
    except RecursionError as exc:
        raise ValueError("Excessive JSON nesting") from exc


def _freeze(value):
    if isinstance(value, dict):
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(map(_freeze, value))
    return value


@dataclass(frozen=True, slots=True)
class Snapshot:
    digest: str
    manifest: Record
    _domains: Mapping[Domain, tuple[Record, ...]]
    _index: Mapping[int, Record]
    units: Record
    rules: Record
    honorifics: Record

    @property
    def entry_count(self) -> int:
        return len(self._index)

    def domain(self, name: Domain) -> tuple[Record, ...]:
        return self._domains[name]

    def entry(self, entry_id: int) -> Record:
        if type(entry_id) is not int:
            raise TypeError("Expected integer entry ID")
        return self._index[entry_id]

    def character(self, entry_id: int) -> Record:
        row = self.entry(entry_id)
        if row["category"] != "character" or "entity_id" in row or row.get("status") == "deprecated":
            raise KeyError(entry_id)
        return row

    def voice(self, entry_id: int) -> Record | None:
        return self.character(entry_id).get("voice")

    def unit(self, unit_id: int) -> int | None:
        """Reviewed owner only. Derived cards require units.resolve."""
        uid = str(unit_id)
        return self.units["references"].get(uid, self.units["exceptions"].get(uid, {}).get("owner"))


def load(root: str | Path) -> Snapshot:
    try:
        return _load(Path(root))
    except (KeyError, TypeError, AttributeError, OSError) as exc:
        raise ValueError(f"Invalid or inaccessible v4 glossary: {exc}") from exc


def _checked_lstat(path: Path) -> os.stat_result:
    st = os.lstat(path)
    if (stat.S_ISLNK(st.st_mode)
            or getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)):
        raise ValueError(f"Symlink or reparse point rejected: {path}")
    return st


def _reject_reparse_ancestors(path: Path) -> Path:
    raw = Path(os.path.abspath(str(path)))
    cur = Path(raw.anchor)
    for part in raw.parts[1:]:
        cur /= part
        _checked_lstat(cur)
    return raw


def _finalize_snapshot(digest_hex: str, manifest: dict, result: dict) -> Snapshot:
    seen = set()
    for key in FILES:
        value = result[key]
        if key in DOMAINS:
            if not isinstance(value, list) or not value:
                raise ValueError(f"Expected nonempty {key} array")
            for row in value:
                if not isinstance(row, dict) or "id" not in row or "category" not in row:
                    raise ValueError(f"Malformed {key} entry")
                if type(row["id"]) is not int or row["id"] in seen:
                    raise ValueError(f"Invalid or duplicate entry ID: {row['id']}")
                seen.add(row["id"])
                expected = "locations" if row.get("subtype") == "location" else row["category"] + "s"
                if expected != key or (key == "locations" and row["category"] != "term"):
                    raise ValueError(f"Misplaced {key} entry")
                if {"voice_id", "db_ref", "character_voices"} & row.keys():
                    raise ValueError(f"Legacy ownership in {key}")
                if "voice" in row:
                    voice = row["voice"]
                    if (key != "characters" or "entity_id" in row or "members" in row
                            or "key" not in voice or {"entity_id", "voice_id", "exclude_unit_ids"} & voice.keys()):
                        raise ValueError(f"Invalid voice ownership: {row['id']}")
    unit_links(result["units"], result["characters"])
    validate(result)
    frozen = _freeze(result)
    domains = MappingProxyType({name: frozen[name] for name in DOMAINS})
    index = MappingProxyType({row["id"]: row for rows in domains.values() for row in rows})
    return Snapshot(digest_hex, _freeze(manifest), domains, index,
                    frozen["units"], frozen["rules"], frozen["honorifics"])


def _read_raw_domain_files(root: Path) -> tuple[str, dict[str, bytes]]:
    root = _reject_reparse_ancestors(root)
    digest = sha256()
    raw_files: dict[str, bytes] = {}

    def read_raw(rel_name: str):
        path = root / rel_name
        if os.path.islink(path) or not stat.S_ISREG(_checked_lstat(path).st_mode):
            raise ValueError(f"Expected regular domain file: {path.name}")
        limit = 4 * 1024 * 1024
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise ValueError(f"Oversized domain file: {path.name}")
        digest.update(len(raw).to_bytes(8, "big"))
        digest.update(raw)
        raw_files[rel_name] = raw
        return decode(raw.decode("utf-8"))

    if (root / "glossary.json").exists():
        raise ValueError("Expected a single native v4 glossary")
    manifest = read_raw("manifest.json")
    if (not isinstance(manifest, dict) or set(manifest) != {"schema_version", "files"} or
            type(manifest["schema_version"]) is not int or manifest["schema_version"] != 4):
        raise ValueError("Expected a v4 manifest")
    paths = manifest["files"]
    if not isinstance(paths, dict) or set(paths) != set(FILES) or len({str(v).lower() for v in paths.values()}) != len(FILES):
        raise ValueError("Missing or duplicate glossary domains")
    for name in paths.values():
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_-]*\.json", name) or name == "manifest.json":
            raise ValueError(f"Invalid domain path: {name}")
    for key in FILES:
        read_raw(paths[key])
    return digest.hexdigest(), raw_files


def _load(root: Path) -> Snapshot:
    digest_hex, raw_files = _read_raw_domain_files(root)
    manifest = decode(raw_files["manifest.json"].decode("utf-8"))
    paths = manifest["files"]
    result = {key: decode(raw_files[paths[key]].decode("utf-8")) for key in FILES}
    return _finalize_snapshot(digest_hex, manifest, result)


MAX_BUNDLE_BYTES = 32 * 1024 * 1024


def export_snapshot_bundle(root: str | Path) -> tuple[str, bytes]:
    """Serialize a validated v4 glossary directory into a single content-addressed snapshot."""
    digest_hex, raw_files = _read_raw_domain_files(Path(root))
    # Validate before exporting.
    manifest = decode(raw_files["manifest.json"].decode("utf-8"))
    paths = manifest["files"]
    result = {key: decode(raw_files[paths[key]].decode("utf-8")) for key in FILES}
    _finalize_snapshot(digest_hex, manifest, result)
    bundle = {
        "schema_version": 4,
        "digest": digest_hex,
        "files": {name: raw.decode("utf-8") for name, raw in raw_files.items()},
    }
    data = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(data) > MAX_BUNDLE_BYTES:
        raise ValueError("Oversized glossary snapshot bundle")
    return digest_hex, data


def load_snapshot_bundle(path: str | Path, *, expected_digest: str | None = None) -> Snapshot:
    """Load and cryptographically verify a saved v4 glossary snapshot bundle."""
    target = _reject_reparse_ancestors(Path(path))
    if not stat.S_ISREG(_checked_lstat(target).st_mode):
        raise ValueError(f"Invalid glossary snapshot: {target}")
    limit = MAX_BUNDLE_BYTES
    with target.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Oversized glossary snapshot bundle")
    bundle = decode(raw.decode("utf-8"))
    if (not isinstance(bundle, dict) or bundle.get("schema_version") != 4
            or not isinstance(bundle.get("files"), dict) or "manifest.json" not in bundle["files"]):
        raise ValueError("Malformed glossary snapshot bundle")
    files_map = bundle["files"]
    manifest_text = files_map["manifest.json"]
    if not isinstance(manifest_text, str):
        raise ValueError("Malformed glossary snapshot manifest")
    manifest_bytes = manifest_text.encode("utf-8")
    manifest = decode(manifest_text)
    if (not isinstance(manifest, dict) or set(manifest) != {"schema_version", "files"}
            or manifest.get("schema_version") != 4 or not isinstance(manifest.get("files"), dict)):
        raise ValueError("Invalid snapshot manifest")
    paths = manifest["files"]
    if set(paths) != set(FILES):
        raise ValueError("Incomplete snapshot glossary domains")
    digest = sha256()
    digest.update(len(manifest_bytes).to_bytes(8, "big"))
    digest.update(manifest_bytes)
    result = {}
    for key in FILES:
        fname = paths[key]
        text = files_map.get(fname)
        if not isinstance(text, str):
            raise ValueError(f"Missing snapshot domain file: {fname}")
        data_bytes = text.encode("utf-8")
        digest.update(len(data_bytes).to_bytes(8, "big"))
        digest.update(data_bytes)
        result[key] = decode(text)
    actual_digest = digest.hexdigest()
    if bundle.get("digest") != actual_digest:
        raise ValueError("Glossary snapshot digest mismatch")
    if expected_digest is not None and actual_digest != expected_digest:
        raise ValueError("Glossary snapshot does not match expected run digest")
    return _finalize_snapshot(actual_digest, manifest, result)


def unit_links(units, characters):
    if not isinstance(units, dict) or set(units) != {"references", "exceptions"}:
        raise ValueError("Expected references and exceptions")
    owners = {row["id"] for row in characters if "entity_id" not in row
              and row.get("status", "active") == "active"}
    refs = units["references"]
    exceptions = units["exceptions"]
    if not isinstance(refs, dict) or not isinstance(exceptions, dict) or not refs:
        raise ValueError("Invalid unit tables")
    if any(type(owner) is not int for owner in refs.values()):
        raise ValueError("Invalid reference owner")
    if set(refs) & set(exceptions) or len(set(refs.values())) != len(refs):
        raise ValueError("Conflicting unit ownership")
    for uid in (*refs, *exceptions):
        if not re.fullmatch("[1-9][0-9]{5}", uid):
            raise ValueError(f"Invalid unit ID: {uid}")
        if uid in refs:
            target = refs[uid]
        else:
            row = exceptions[uid]
            if not isinstance(row, dict) or not {"owner", "entry_id", "display_en"} <= row.keys():
                raise ValueError(f"Incomplete exception: {uid}")
            target = row["entry_id"]
            if row["owner"] is not None and (type(row["owner"]) is not int or row["owner"] != target):
                raise ValueError(f"Conflicting exception owner: {uid}")
        if type(target) is not int or target not in owners:
            raise ValueError(f"Unknown unit target: {uid}")
    return refs, exceptions
