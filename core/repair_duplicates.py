"""Transactional grouped duplicate-bundle classification, archiving, and undo."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path

from . import bundle_integrity as integrity, global_reference, story_config as config, story_worker as worker
from .installed_bundles import read
from .story_family import FAMILIES
from .story_files import ensure_safe_directory, write_bytes_atomic
from .translation_inspector import Ledger

PATTERN_BYTE_IDENTICAL = "BYTE_IDENTICAL"
PATTERN_AUTO_MISORA_VS_LEGACY_GLOBAL = "AUTO_MISORA_VS_LEGACY_GLOBAL"
PATTERN_FOLDER_PAIR = "FOLDER_PAIR"
PATTERN_AMBIGUOUS = "AMBIGUOUS"

_AUTO_MISORA_PARTS = tuple(p.casefold() for p in Path(config.DEFAULT_OUTPUT_SUBDIR).parts)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _norm_root(path: Path | str) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def is_auto_misora_path(item) -> bool:
    parts = tuple(p.casefold() for p in item.relative.parts)
    n = len(_AUTO_MISORA_PARTS)
    return len(parts) > n and parts[:n] == _AUTO_MISORA_PARTS


def _canonical_sort_key(row) -> tuple:
    item = row.item
    auto_rank = 0 if is_auto_misora_path(item) else 1
    legacy_rank = 1 if global_reference.is_legacy_global_path(item) else 0
    misnamed_rank = 1 if item.misnamed else 0
    return (auto_rank, legacy_rank, misnamed_rank, len(item.relative.parts), str(item.relative).casefold())


@dataclass(frozen=True)
class DuplicateGroup:
    family: str
    sid: str
    rows: tuple
    pattern: str
    recommended_keep: Path | None = None
    auto_misora_row: object = None
    legacy_global_row: object = None
    folder_pair: tuple[str, str] = ()

    @property
    def key(self) -> str:
        return f"{self.family}/{self.sid}"

    def row_in_folder(self, folder: str):
        want = folder.casefold()
        for r in self.rows:
            if (r.item.relative.parent.as_posix() or ".").casefold() == want:
                return r
        return None


def _untranslated_count(row) -> int:
    return sum(1 for f in getattr(row, "findings", ()) if getattr(f, "status", "") == "UNTRANSLATED_JP")


def _has_hazards_or_corrupt(row) -> bool:
    if not row.sha:
        return True
    if row.status in ("CORRUPT", "UNVERIFIED", "CONTENT_WARNING"):
        return True
    return row.reason.startswith("PARSE_ERROR")


def classify_duplicate_group(family: str, sid: str, rows: tuple) -> DuplicateGroup:
    ordered = tuple(sorted(rows, key=_canonical_sort_key))
    shas = {r.sha for r in ordered if r.sha}
    all_valid = all(not _has_hazards_or_corrupt(r) for r in ordered)

    if len(ordered) >= 2 and all_valid and len(shas) == 1:
        return DuplicateGroup(
            family=family,
            sid=sid,
            rows=ordered,
            pattern=PATTERN_BYTE_IDENTICAL,
            recommended_keep=ordered[0].item.path,
        )

    if len(ordered) == 2 and all_valid:
        dir_a = ordered[0].item.relative.parent.as_posix() or "."
        dir_b = ordered[1].item.relative.parent.as_posix() or "."
        auto_row = next((r for r in ordered if is_auto_misora_path(r.item)), None)
        legacy_row = next((r for r in ordered if global_reference.is_legacy_global_path(r.item)), None)
        if auto_row is not None and legacy_row is not None and auto_row is not legacy_row:
            auto_clean = (
                _untranslated_count(auto_row) == 0
                and auto_row.provenance in ("", global_reference.PROVENANCE_JP_TRANSLATION, global_reference.PROVENANCE_UNCATALOGUED)
            )
            return DuplicateGroup(
                family=family,
                sid=sid,
                rows=ordered,
                pattern=PATTERN_AUTO_MISORA_VS_LEGACY_GLOBAL,
                recommended_keep=auto_row.item.path if auto_clean else None,
                auto_misora_row=auto_row,
                legacy_global_row=legacy_row,
                folder_pair=(dir_a, dir_b),
            )
        if dir_a.casefold() != dir_b.casefold():
            # Group ANY consistent 2-folder duplicate pair (e.g. lipsync_love vs lipsync_love_Partial)
            # so users get 1-click batch resolution instead of 1-by-1 picking.
            pair = tuple(sorted((dir_a, dir_b), key=str.casefold))
            return DuplicateGroup(
                family=family,
                sid=sid,
                rows=ordered,
                pattern=PATTERN_FOLDER_PAIR,
                recommended_keep=None,
                folder_pair=pair,
            )

    return DuplicateGroup(
        family=family,
        sid=sid,
        rows=ordered,
        pattern=PATTERN_AMBIGUOUS,
        recommended_keep=None,
    )


def group_duplicates(rows) -> tuple[DuplicateGroup, ...]:
    by_id: dict[tuple[str, str], list] = defaultdict(list)
    for row in rows:
        if row.item.duplicate:
            by_id[(row.item.family.name, row.item.sid)].append(row)
    groups = [
        classify_duplicate_group(family, sid, tuple(items))
        for (family, sid), items in sorted(by_id.items())
        if len(items) >= 2
    ]
    return tuple(groups)


def receipts_dir(state: Path) -> Path:
    return config.checked(state / "duplicate_resolutions")


def list_duplicate_receipts(state: Path, resources: Path, *, strict: bool = False, warnings=None) -> list[tuple[Path, dict]]:
    folder = receipts_dir(state)
    if not folder.exists():
        return []
    want_root = _norm_root(resources)
    found: list[tuple[Path, dict]] = []
    for path in sorted(folder.glob("*.json")):
        try:
            data = worker.read(config.checked(path))
            checksum = data.pop("checksum", None)
            if checksum != worker.digest(worker.encode(data)):
                raise ValueError(f"Duplicate receipt checksum mismatch: {path.name}")
            if data.get("schema_version") != 1 or data.get("kind") != "duplicate_resolution":
                raise ValueError(f"Unsupported duplicate receipt: {path.name}")
            if _norm_root(data["root"]) != want_root:
                continue
            found.append((path, data))
        except Exception as exc:
            if strict:
                raise
            if warnings is not None:
                warnings.append(f"Skipping unreadable duplicate receipt {path.name}: {exc}")
    return found


def resolve_duplicate_group(audit, group: DuplicateGroup, keep_path: Path) -> Path:
    """Keep exactly one path in a duplicate group; back up and archive all others with an Undo receipt."""
    if audit.read_only:
        raise ValueError("Duplicate resolution requires an installed RedirectedResources folder")
    if audit.cancelled:
        raise ValueError("Cancelled")

    keep_norm = _norm_root(keep_path)
    kept_row = next((r for r in group.rows if _norm_root(r.item.path) == keep_norm), None)
    if kept_row is None:
        raise ValueError("Selected path is not part of this duplicate group")
    to_archive = tuple(r for r in group.rows if r is not kept_row)
    if not to_archive:
        raise ValueError("No redundant paths to archive")

    family = FAMILIES[group.family]
    with config.lock(ensure_safe_directory(audit.state)):
        current = audit.candidates(ids={group.sid}, families=(family,))
        cur_by_norm = {_norm_root(c.path): c for c in current}
        expected_norms = {_norm_root(r.item.path) for r in group.rows}
        if set(cur_by_norm) != expected_norms:
            raise ValueError("Duplicate paths changed on disk. Scan again before resolving.")

        # Verify preimage SHA-256 and link count for EVERY file before mutating disk.
        kept_p = config.checked(kept_row.item.path)
        if kept_p.stat().st_nlink != 1:
            raise ValueError(f"Hard-linked file cannot be resolved safely: {kept_p}")
        read(kept_p, kept_row.sha)

        staged_backups: list[tuple[object, bytes, Path]] = []
        for row in to_archive:
            p = config.checked(row.item.path)
            if p.stat().st_nlink != 1:
                raise ValueError(f"Hard-linked file cannot be archived safely: {p}")
            data, _ = read(p, row.sha)
            backup = integrity._backup(audit, row, data)
            staged_backups.append((row, data, backup))

        tag = integrity._tag()
        receipt_path = receipts_dir(audit.state) / f"{tag}_{group.family}_{group.sid}.json"
        record = {
            "schema_version": 1,
            "kind": "duplicate_resolution",
            "root": str(audit.resources),
            "family": group.family,
            "sid": group.sid,
            "pattern": group.pattern,
            "kept_path": str(kept_row.item.path),
            "kept_sha": kept_row.sha,
            "archived": [
                {
                    "path": str(row.item.path),
                    "relative": row.item.relative.as_posix(),
                    "sha": row.sha,
                    "backup": str(backup),
                }
                for row, _data, backup in staged_backups
            ],
            "created": _now(),
            "phase": "Archived",
        }
        payload = worker.encode(dict(record, checksum=worker.digest(worker.encode(record))))
        ensure_safe_directory(receipt_path.parent)
        write_bytes_atomic(receipt_path, payload, overwrite=False)

        Ledger(audit).invalidate(*(r.item.relative for r in group.rows))
        removed: list[tuple[Path, bytes]] = []
        try:
            for row, data, _backup in staged_backups:
                p = config.checked(row.item.path)
                read(p, row.sha)
                p.unlink()
                removed.append((p, data))
        except Exception:
            for p, data in reversed(removed):
                if not p.exists():
                    write_bytes_atomic(p, data, overwrite=False)
            record["phase"] = "Undone"
            write_bytes_atomic(
                receipt_path,
                worker.encode(dict(record, checksum=worker.digest(worker.encode(record)))),
                overwrite=True,
            )
            raise
        return receipt_path


def undo_duplicate_resolution(audit, receipt_path: Path) -> tuple[Path, ...]:
    """Restore archived duplicate copies from verified .bak files and mark the receipt Undone."""
    if audit.read_only:
        raise ValueError("Undo requires an installed RedirectedResources folder")
    with config.lock(ensure_safe_directory(audit.state)):
        path = config.checked(receipt_path)
        record = worker.read(path)
        checksum = record.pop("checksum", None)
        if checksum != worker.digest(worker.encode(record)):
            raise ValueError("Duplicate receipt checksum mismatch")
        if record.get("phase") != "Archived":
            raise ValueError("Duplicate resolution already undone")
        if _norm_root(record["root"]) != _norm_root(audit.resources):
            raise ValueError("Receipt belongs to a different installation")

        restored: list[Path] = []
        rels: list[Path] = []
        prepared: list[tuple[Path, Path, bytes]] = []
        for entry in record["archived"]:
            dest = config.checked(audit.resources / Path(entry["relative"]))
            if not dest.resolve().is_relative_to(audit.resources.resolve()):
                raise ValueError(f"Unsafe restore target: {dest}")
            if dest.exists():
                raise ValueError(f"Destination already exists: {dest}")
            backup = config.checked(Path(entry["backup"]))
            if backup.parent != audit.backups:
                raise ValueError(f"Unexpected backup directory: {backup}")
            data, _ = read(backup, entry["sha"])
            prepared.append((dest, Path(entry["relative"]), data))

        for dest, rel, data in prepared:
            ensure_safe_directory(dest.parent)
            write_bytes_atomic(dest, data, overwrite=False)
            restored.append(dest)
            rels.append(rel)

        Ledger(audit).invalidate(*rels)
        record["phase"] = "Undone"
        write_bytes_atomic(
            path,
            worker.encode(dict(record, checksum=worker.digest(worker.encode(record)))),
            overwrite=True,
        )
        return tuple(restored)
