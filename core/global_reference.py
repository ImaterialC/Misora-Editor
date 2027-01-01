"""Pinned local Global catalog. Only exact member hashes can supply a base."""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import story_config as config, story_worker as worker

CATALOG = Path(__file__).resolve().parents[1] / "assets" / "global_reference.json"
CATALOG_SHA = "9cbd85eaa32f9f140da23642ddc8e35c7c0450e8661d17e9b14d5a76e310a1f9"


def load_catalog():
    data = config.checked(CATALOG).read_bytes().replace(b"\r\n", b"\n")
    if worker.digest(data) != CATALOG_SHA:
        raise ValueError("Global catalog digest mismatch")
    doc = worker.decode(data)
    if doc["schema_version"] != 1:
        raise ValueError("Unsupported Global catalog")
    result = {}
    for group, count in (("storydata", 2492), ("lipsyncothers", 850)):
        members = doc[group]["member_sha256"]
        if len(members) != count or doc[group]["member_count"] != count:
            raise ValueError("Incomplete Global catalog")
        for name, sha in members.items():
            if (name.casefold() in result or Path(name).name != name
                    or not re.fullmatch("[a-f0-9]{64}", sha)):
                raise ValueError("Invalid Global catalog member")
            result[name.casefold()] = sha
    return result


def reference_path(item):
    key = "MISORA_GLOBAL_" + item.family.group.upper()
    root = os.getenv(key)
    if root:
        directory = Path(root)
        if not directory.is_absolute():
            raise ValueError(f"{key} must point to an absolute extracted directory")
        return config.checked(directory / item.canonical.name)


def protect(item, sha, cdn_sha=None):
    # Catalog membership alone does not identify a translated derivative.
    # Only a distinct, verified JP original outside Legacy_Global is exempt.
    legacy = any(p.casefold() == "legacy_global" for p in item.relative.parts)
    regional = item.global_sha or item.family.name == "lipsync"
    proven_jp = cdn_sha and sha == cdn_sha and item.source and item.source.md5 and item.source.listed
    return bool(item.catalog_error or legacy or item.duplicate
                or (regional and (sha == item.global_sha or not proven_jp)))


def baseline(item, view, siblings=(), audit=None):
    from .installed_bundles import inspect_file

    if item.catalog_error:
        raise ValueError(item.catalog_error)
    if not item.global_sha:
        return None
    for candidate in (view, *siblings):
        if candidate.sha == item.global_sha:
            return candidate
    if audit and not audit.read_only:
        seen = set()
        current = view.sha
        while current not in seen:
            seen.add(current)
            record = receipt(audit, item, current)
            if not record:
                break
            backup = config.checked(Path(record["backup"]))
            if backup.parent != audit.backups:
                raise ValueError("Global backup outside configured directory")
            current = record["before"]
            prior = inspect_file(item, backup, expected=current)
            if current == item.global_sha:
                return prior
    path = reference_path(item)
    if path is None:
        raise ValueError(f"Set MISORA_GLOBAL_{item.family.group.upper()} to the extracted Global directory")
    return inspect_file(item, path, expected=item.global_sha)


def receipt_path(audit, item, sha):
    key = worker.digest(worker.encode([str(item.path), sha]))
    return config.checked(audit.state / "regional_merge" / (key + ".json"))


def receipt(audit, item, sha):
    path = receipt_path(audit, item, sha)
    if not path.exists() or config.checked(path.with_suffix(".undone.json")).exists():
        return None
    data = worker.read(path)
    if (data.get("path") != str(item.path) or data.get("after") != sha
            or data.get("before") != data["ledger"]["inputs"]["hashes"]["Installed"]):
        raise ValueError("Unbound merge receipt")
    return data
