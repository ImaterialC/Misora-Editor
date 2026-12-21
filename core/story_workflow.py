"""Read-only episode inventory. Run python -B -m core.story_workflow scan --help."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import os
from pathlib import Path
import re
import sys

from .story_batch.models import (
    BatchWorkpackManifest,
    StoryBatchError,
    StoryWorkpackManifest,
    make_bundle_slug,
    read_strict_json_file,
)

_RESOURCES = "src/BepInEx/Translation/en/RedirectedResources"
_ID = r"[0-9]{7}"
_SOURCE = re.compile(rf"({_ID})\.unity3d")
_TARGET = re.compile(rf"storydata_({_ID})\.unity3d")
_GLOBAL = re.compile(rf"/?{re.escape(_RESOURCES)}/storydata_({_ID})\.unity3d")
_INDEX = re.compile(rf"-\s+storydata_({_ID})(\s+\(Misora\))?")


@dataclass(frozen=True)
class Story:
    story_id: str
    status: str
    origin: str
    source_available: bool
    detail: str = ""


@dataclass(frozen=True)
class Inventory:
    manifest: Path
    rows: tuple[Story, ...]
    work_dir: Path | None


def _latest_manifest(cdn: Path) -> Path:
    root = cdn / "manifests"
    versions = sorted((p for p in root.iterdir() if p.name.isascii() and p.name.isdigit()),
                      key=lambda p: int(p.name), reverse=True)
    for version in versions:
        candidate = version / "storydata2_assetmanifest"
        if candidate.is_file():
            return candidate
    raise ValueError(f"No numeric version with storydata2_assetmanifest under {root}")


def _read(path: Path) -> str:
    if path.resolve().suffix.lower() == ".unity3d" or path.suffix.lower() == ".unity3d":
        raise ValueError(f"Expected a text file, got a Unity bundle: {path}")
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeError as exc:
        raise ValueError(f"Invalid UTF-8 in {path}: {exc}") from exc


def _global_ids(path: Path) -> set[str]:
    ids = set()
    active = found = False
    for line in _read(path).splitlines():
        rule = line.strip()
        if rule.startswith("#"):
            active = rule == "##CR ignore"
            found |= active
        elif active and (match := _GLOBAL.fullmatch(rule)):
            ids.add(match[1])
    if not found:
        raise ValueError(f"Missing ##CR ignore section in {path}")
    return ids


def _completed(path: Path) -> dict[str, str]:
    labels = {}
    for line in _read(path).splitlines():
        match = _INDEX.fullmatch(line.strip())
        if match:
            origin = "Misora" if match[2] else "Manual"
            if labels.setdefault(match[1], origin) != origin:
                raise ValueError(f"Conflicting labels for {match[1]} in {path}")
    return labels


def _files(directory: Path, pattern: re.Pattern[str]) -> set[str]:
    return {m[1] for p in directory.iterdir() if (m := pattern.fullmatch(p.name)) and p.is_file()}


def _progress(pack: Path) -> tuple[str, str]:
    """Only open fixed manifest filenames. Check response presence, never its contents."""
    batch = BatchWorkpackManifest.from_dict(read_strict_json_file(pack / "batch_manifest.json"))
    source = pack.name + ".unity3d"
    slug = make_bundle_slug(source)
    if len(batch.bundles) != 1:
        raise ValueError("Expected a single episode")
    entry = batch.bundles[0]
    if (entry.relative_path != source or entry.bundle_id != slug
            or entry.manifest_file != f"bundles/{slug}/manifest.json"):
        raise ValueError("Unexpected episode or manifest path")
    folder = pack / "bundles" / slug
    bundle = StoryWorkpackManifest.from_dict(read_strict_json_file(folder / "manifest.json"))
    if (bundle.bundle_id != slug or bundle.relative_path != source
            or bundle.source_bundle_sha256 != entry.source_bundle_sha256
            or bundle.glossary_sha256 != batch.glossary_sha256
            or len(bundle.parts) != entry.part_count):
        raise ValueError("Inconsistent episode manifests")
    received = 0
    for part in bundle.parts:
        name = f"responses/part_{part.part_index:03d}.response.txt"
        if part.default_response_file != name:
            raise ValueError("Unexpected response path")
        received += (folder / name).is_file()
    status = "Ready to verify" if received == entry.part_count else "Queued"
    return status, f"{received}/{entry.part_count}"


def scan(cdn_root: Path, translation_root: Path, *, manifest: Path | None = None,
         work_dir: Path | None = None) -> Inventory:
    """Join by literal episode ID, including completed stories absent from the current CDN."""
    manifest = manifest or _latest_manifest(cdn_root)
    listed = set()
    for line in _read(manifest).splitlines():
        asset = line.partition(",")[0]
        if asset.startswith("a/") and (match := _TARGET.fullmatch(asset[2:])):
            listed.add(match[1])
    if not listed:
        raise ValueError(f"No seven-digit story entries in {manifest}")

    resources = translation_root / _RESOURCES
    sources = _files(cdn_root / "a/storydata/assetbundle", _SOURCE)
    installed = _files(resources, _TARGET)
    global_ids = _global_ids(translation_root / ".gitignore")
    completed = _completed(resources / "!!Index.md")
    packs = {}
    if work_dir is not None:
        packs = {p.name: p for p in work_dir.iterdir() if re.fullmatch(_ID, p.name) and p.is_dir()}

    rows = []
    for sid in sorted(listed | sources | installed | global_ids | completed.keys() | packs.keys()):
        origin = "Global" if sid in global_ids else completed.get(sid, "-")
        detail = ""
        if sid in installed:
            status = "Installed"
            if origin == "-":
                origin = "Manual"
        elif origin != "-":
            status = "Translated / Not installed"
        elif sid in packs:
            try:
                status, detail = _progress(packs[sid])
            except (StoryBatchError, OSError, ValueError) as exc:
                status, detail = "Broken workpack", str(exc)
        else:
            status = "Untranslated" if sid in sources else "Source missing"
        rows.append(Story(sid, status, origin, sid in sources, detail))
    return Inventory(manifest, tuple(rows), work_dir)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="List local story translations without opening bundles.")
    parser.add_argument("command", choices=["scan"], nargs="?", default="scan")
    for flag, env, description in (
        ("--cdn-root", "MISORA_CDN_ROOT", "CDN directory containing a/ and manifests/"),
        ("--translation-root", "MISORA_TRANSLATION_ROOT", "Translation repository containing src/"),
        ("--manifest", "MISORA_STORY_MANIFEST", "Override the latest storydata2_assetmanifest"),
        ("--work-dir", "MISORA_STORY_WORK_DIR", "Optional directory of episode workpacks"),
    ):
        default = (os.environ.get(env) or "").strip() or None
        parser.add_argument(flag, type=Path, default=default,
                            required=not default and flag in ("--cdn-root", "--translation-root"),
                            help=f"{description} (or set {env})")
    parser.add_argument("--summary", action="store_true", help="Only show totals")
    args = parser.parse_args(argv)
    try:
        inventory = scan(args.cdn_root, args.translation_root,
                         manifest=args.manifest, work_dir=args.work_dir)
    except (OSError, ValueError) as exc:
        print(f"Cannot scan: {exc}", file=sys.stderr)
        return 1

    print(f"Manifest: {inventory.manifest}")
    print(f"CDN sources: {args.cdn_root / 'a/storydata/assetbundle'}")
    if inventory.work_dir is None:
        print("Workpacks not checked. Set --work-dir to include queued and ready stories.", file=sys.stderr)
    if not args.summary:
        print("ID\tStatus\tOrigin\tCDN\tParts / issue")
        for row in inventory.rows:
            source = "present" if row.source_available else "missing"
            print(row.story_id, row.status, row.origin, source, row.detail, sep="\t")
    print(f"Total: {len(inventory.rows)}")
    print("Local sources:", sum(row.source_available for row in inventory.rows))
    counts = Counter((row.status, row.origin) for row in inventory.rows)
    for (status, origin), count in sorted(counts.items()):
        print(f"{status} [{origin}]: {count}")
    return int(any(row.status == "Broken workpack" for row in inventory.rows))


if __name__ == "__main__":
    raise SystemExit(main())
