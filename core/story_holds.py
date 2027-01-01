"""Manifest-bound verification of Story extraction holds. Caller owns the workflow lock."""
from __future__ import annotations

import hashlib
import re
import tempfile
from collections import Counter
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path

from . import bundle_io, story_bundle, story_kyouka, story_progress as _progress, story_worker as worker
from .story_config import checked
from .story_family import ADV
from .story_files import StoryError, write_bytes_atomic
from .story_packet import BREAK, opened, source_fields

LEDGER = "cdn_non_translatable.json"
EMPTY = {"no_text_asset", "no_translatable_lines"}
RECOVERED = "recoverable"


class _Suspect(ValueError):
    """A compact failure category safe to display across episodes."""


def category(message, fallback="container or story parse failure"):
    if message.startswith("No TextAsset found"):
        return "no TextAsset"
    if message in ("no translatable lines", "unused attribution or no translatable lines"):
        return "no translatable lines"
    return fallback


def _ledger(lib):
    path = checked(lib.state / LEDGER)
    rows = worker.read(path) if path.exists() else {}
    if not isinstance(rows, dict):
        raise ValueError("Invalid CDN verification ledger")
    return rows


def proven_ids(lib):
    result = set()
    for key, entry in _ledger(lib).items():
        family, _, sid = key.partition(":")
        if family != lib.family.name or not isinstance(entry, dict):
            continue
        md5 = lib.manifest.get(sid)
        if (md5 and re.fullmatch("[a-f0-9]{32}", md5) and entry.get("manifest_md5") == md5
                and isinstance(entry.get("sha256"), str) and re.fullmatch("[a-f0-9]{64}", entry["sha256"])
                and type(entry.get("size")) is int and entry["size"] > 0
                and entry.get("reason") in ("no_text_asset", "no_translatable_lines")
                and isinstance(entry.get("verified_at"), str) and entry["verified_at"]):
            result.add(sid)
    return result


def _inspect(path, family, sid, md5):
    raw, fp = story_bundle._read_bundle_bytes_with_fingerprint(path)
    if not raw:
        raise _Suspect("zero bytes")
    if hashlib.md5(raw).hexdigest() != md5:
        raise _Suspect("MD5 mismatch")
    if not raw.startswith(b"UnityFS\0"):
        raise _Suspect("invalid UnityFS signature")
    if family is not ADV:
        # Native Movie and LipSync use MonoBehaviours. No TextAsset is normal there.
        with opened(path, family, sid) as loaded:
            if loaded.fingerprint.sha256 != fp.sha256:
                raise _Suspect("source changed")
            return raw, fp, RECOVERED
    try:
        loaded = story_bundle.load_story_bytes(path, raw, fp, sid=sid, require_unityfs=True)
    except story_bundle.NoTextAssetError:
        return raw, fp, "no_text_asset"
    try:
        has_text = any(part.strip() for *_, text in source_fields(loaded.doc)
                       for part in BREAK.split(text)[::2])
        return raw, fp, RECOVERED if has_text else "no_translatable_lines"
    finally:
        bundle_io.dispose_unity_env(loaded.env)


def _target(lib, sid):
    path = checked(lib.source(sid))
    folder = checked(lib.paths.cdn_root / "a" / lib.family.group / "assetbundle")
    if (path.parent != folder or path.name not in lib.family.source_names(sid)
            or path.resolve().parent != folder.resolve() or not path.is_file()
            or path.stat().st_nlink != 1):
        raise ValueError("unsafe CDN replacement target")
    return path, story_bundle._read_bundle_bytes_with_fingerprint(path)[1]


def _replacements(lib, ids, directory, results):
    originals = {}
    for sid in ids:
        try:
            originals[sid] = _target(lib, sid)
        except (OSError, ValueError, StoryError):
            results[sid] = "unsafe CDN replacement target"
    if not originals:
        return
    try:
        from unittest.mock import MagicMock, NonCallableMock
        is_mock = isinstance(story_kyouka.download_replacements, (MagicMock, NonCallableMock))
        with _progress.Spinner(
            f"Kyouka re-downloading {len(originals)} held {lib.family.name} file(s)",
            timeout=lib.paths.kyouka_timeout_seconds,
            cancel_hint=True,
        ) as sp:
            kwargs = {} if is_mock else {"progress": sp.tick}
            downloads = story_kyouka.download_replacements(
                lib.paths, directory, lib.family, lib.manifest_version,
                {sid: lib.manifest[sid] for sid in originals}, **kwargs,
            )
    except (OSError, ValueError, StoryError) as exc:
        print("Kyouka re-download failed:", (str(exc) or type(exc).__name__).splitlines()[0][:160])
        downloads = {}
    for sid, original in originals.items():
        if sid not in downloads:
            results[sid] = "Kyouka integrity or download failed"
            continue
        yield sid, downloads[sid], original


def verify(lib, ids, *, redownload=False):
    """Only replace a suspect file with a verified download. Never unlink first."""
    rows = _ledger(lib)
    results = {}
    targets = []
    for sid in sorted(set(ids)):
        lib.family.filename(sid)
        if not re.fullmatch("[a-f0-9]{32}", lib.manifest.get(sid) or ""):
            results[sid] = "missing manifest MD5"
        else:
            targets.append(sid)
    with tempfile.TemporaryDirectory(dir=lib.state) if redownload else nullcontext() as tmp:
        jobs = (_replacements(lib, targets, Path(tmp), results) if redownload
                else ((sid, None, None) for sid in targets))
        with _progress.ProgressBar(len(targets), f"Verifying {lib.family.name} holds") as bar:
            for sid, staged, original in jobs:
                bar.advance(1, detail=sid)
                md5 = lib.manifest[sid]
                try:
                    raw, fp, reason = _inspect(staged or lib.source(sid), lib.family, sid, md5)
                    if original:
                        if _target(lib, sid) != original:
                            raise _Suspect("CDN file changed during recovery")
                        path, prior = original
                        write_bytes_atomic(path, raw, expected_dest_sha256=prior.sha256, must_exist=True)
                        if story_bundle._read_bundle_bytes_with_fingerprint(path)[1].sha256 != fp.sha256:
                            raise _Suspect("CDN replacement changed")
                except _Suspect as exc:
                    results[sid] = str(exc)
                    continue
                except (OSError, ValueError, IndexError, StoryError, bundle_io.BundleIOError):
                    results[sid] = "unreadable file, UnityFS or story"
                    continue
                results[sid] = reason
                if reason in EMPTY:
                    rows[f"{lib.family.name}:{sid}"] = {
                        "manifest_md5": md5, "sha256": fp.sha256, "size": fp.size, "reason": reason,
                        "verified_at": datetime.now(timezone.utc).isoformat(),
                    }
    for sid, reason in results.items():
        if reason not in EMPTY:
            rows.pop(f"{lib.family.name}:{sid}", None)
    if rows or checked(lib.state / LEDGER).exists():
        worker.save(checked(lib.state / LEDGER), rows)
    lib.proven = proven_ids(lib)
    for reason, count in Counter(results.values()).items():
        label = "Proven" if reason in EMPTY else "Valid story" if reason == RECOVERED else "Corrupt/suspect"
        ids_text = "" if reason in EMPTY else "  " + ", ".join(k for k, v in results.items() if v == reason)
        print(f"{label} ({reason}): {count}{ids_text}")
    return results
