#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pure-Python Inject workflow planner & canonical RedirectedResources resolver.

Uses the shared story path and family helpers. No Tk or UnityPy calls.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

from core.story_files import StoryError, assert_no_reparse_in_path, is_windows_reserved_name
from core.story_family import canonical_install_filename

_DOC_TYPE_LABELS: Dict[str, str] = {
    "story": "ADV",
    "lipsync_others": "LipSync",
    "movie_subtitle": "Subtitle",
    "v2_text": "V2 Script",
    "plain_text": "Text",
}

_VALID_SCOPES = frozenset({"current", "all_dirty"})
_VALID_MODES = frozenset({"destination", "in_place"})


@dataclass(frozen=True)
class InjectDestinationInfo:
    path: Optional[Path]
    source: str            # "configured" | "game_folder" | "story_workflow" | "xuat_root" | "unset"
    auto_detected: bool
    exists: bool


@dataclass(frozen=True)
class OpenDocDescriptor:
    path: Path
    is_bundle: bool
    doc_kind: str          # "story" | "lipsync_others" | "movie_subtitle" | "v2_text" | "plain_text"
    is_dirty: bool
    is_active: bool
    stale_disk_diverged: bool = False
    asset_name: Optional[str] = None

    @property
    def type_label(self) -> str:
        return _DOC_TYPE_LABELS.get(self.doc_kind, self.doc_kind)


@dataclass(frozen=True)
class InjectTarget:
    source_path: Path
    dest_path: Optional[Path]
    is_bundle: bool
    doc_kind: str
    is_dirty: bool
    is_active: bool
    same_as_source: bool
    forced_in_place: bool
    dest_exists: bool
    collision: bool
    stale_disk_diverged: bool
    status_label: str

    @property
    def type_label(self) -> str:
        return _DOC_TYPE_LABELS.get(self.doc_kind, self.doc_kind)


@dataclass(frozen=True)
class InjectPlan:
    scope: str
    mode: str
    dest_dir: Optional[Path]
    targets: Tuple[InjectTarget, ...]
    skipped_clean: Tuple[OpenDocDescriptor, ...]
    collisions: Tuple[Tuple[Path, Tuple[Path, ...]], ...]
    blocking_reason: Optional[str]
    other_dirty_count: int

    @property
    def can_execute(self) -> bool:
        return self.blocking_reason is None and len(self.targets) > 0


def canonical_path_key(path: Union[str, Path]) -> str:
    """Return a normalized absolute path key safe for Windows case-folding and missing targets."""
    return os.path.normcase(os.path.abspath(str(path)))


def is_path_inside_redirected_resources(path: Union[str, Path]) -> bool:
    """Return True when path resides beneath a RedirectedResources directory."""
    try:
        parts = Path(path).parent.parts
    except Exception:
        return False
    return any(part.casefold() == "redirectedresources" for part in parts)


def validate_inject_destination_dir(
    raw: Union[str, Path, None],
) -> Tuple[Optional[Path], Optional[str]]:
    """Validate an inject destination folder path without creating directories.

    Rejects empty input, NUL bytes, relative paths, Windows UNC/device paths, NTFS ADS,
    parent '..' segments, symlink/reparse ancestors, and existing regular files.
    """
    if raw is None:
        return None, "Choose a destination folder."
    text = str(raw).strip()
    if not text:
        return None, "Choose a destination folder."
    if "\x00" in text:
        return None, "Destination path contains a NUL byte."

    if os.name == "nt":
        s_norm = text.replace("/", "\\")
        if s_norm.startswith("\\\\"):
            return None, "UNC and Win32 device paths are not allowed as inject destination."
        has_drive = (
            len(s_norm) >= 2
            and s_norm[0].isascii()
            and s_norm[0].isalpha()
            and s_norm[1] == ":"
        )
        if not has_drive or len(s_norm) < 3 or s_norm[2] != "\\":
            return None, "Destination path must be an absolute folder path (e.g. C:\\...)."
        if ":" in s_norm[2:]:
            return None, "NTFS alternate data streams are not allowed in destination path."
        raw_segs = [seg for seg in s_norm[3:].split("\\") if seg]
        if any(seg == ".." for seg in raw_segs):
            return None, "Destination path must not contain '..' traversal segments."
        if any(seg.endswith((" ", ".")) or is_windows_reserved_name(seg) for seg in raw_segs):
            return None, "Destination path contains a reserved or ambiguous Windows path segment."
        abs_path = Path(os.path.abspath(s_norm))
    else:
        if not text.startswith("/"):
            return None, "Destination path must be an absolute folder path."
        if any(seg == ".." for seg in text.split("/") if seg):
            return None, "Destination path must not contain '..' traversal segments."
        abs_path = Path(os.path.abspath(text))

    try:
        checked = assert_no_reparse_in_path(abs_path, must_exist=False)
    except StoryError as exc:
        return None, str(exc)
    except OSError as exc:
        return None, f"Cannot inspect destination path: {exc}"

    try:
        if checked.exists() and not checked.is_dir():
            return None, f"Destination path is not a directory: '{checked}'"
    except OSError as exc:
        return None, f"Cannot inspect destination path: {exc}"

    return checked, None


def _safe_is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _find_redirected_resources_from_root(root: Path) -> Optional[Path]:
    """Probe a single root directory across canonical RedirectedResources layouts."""
    try:
        if not root or not str(root).strip():
            return None
        r = Path(os.path.abspath(str(root)))
    except Exception:
        return None

    # If the root itself is RedirectedResources or inside one, return that RedirectedResources dir.
    if _safe_is_dir(r):
        for cand in (r, *r.parents):
            if cand.name.casefold() == "redirectedresources" and _safe_is_dir(cand):
                valid, err = validate_inject_destination_dir(cand)
                if valid is not None and err is None:
                    return valid
                break

    candidates: List[Path] = [
        r / "RedirectedResources",
        r / "src" / "BepInEx" / "Translation" / "en" / "RedirectedResources",
        r / "BepInEx" / "Translation" / "en" / "RedirectedResources",
        r / "Translation" / "en" / "RedirectedResources",
        r / "en" / "RedirectedResources",
        r.parent / "RedirectedResources",
        r / "UserData" / "RedirectedResources",
        r / "Mods" / "RedirectedResources",
    ]
    for cand in candidates:
        if _safe_is_dir(cand):
            valid, err = validate_inject_destination_dir(cand)
            if valid is not None and err is None:
                return valid
    return None


def resolve_redirected_resources_dir(
    *,
    configured_dest: Optional[Union[str, Path]] = None,
    project_folder: Optional[Union[str, Path]] = None,
    story_workflow_translation_root: Optional[Union[str, Path]] = None,
    xuat_search_roots: Sequence[Union[str, Path]] = (),
) -> InjectDestinationInfo:
    """Resolve the canonical RedirectedResources target folder in priority order.

    1. Explicit user-configured destination override (when non-empty and valid).
    2. Auto-detected from Game/Project folder -> Story CLI translation_root -> XUAT search roots.
    3. Unset (never silently guess an unconfirmed path).
    """
    if configured_dest is not None and str(configured_dest).strip():
        valid_cfg, cfg_err = validate_inject_destination_dir(configured_dest)
        if valid_cfg is not None and cfg_err is None:
            return InjectDestinationInfo(
                path=valid_cfg,
                source="configured",
                auto_detected=False,
                exists=_safe_is_dir(valid_cfg),
            )

    sources: List[Tuple[Union[str, Path], str]] = []
    if project_folder is not None and str(project_folder).strip():
        sources.append((project_folder, "game_folder"))
    if story_workflow_translation_root is not None and str(story_workflow_translation_root).strip():
        sources.append((story_workflow_translation_root, "story_workflow"))
    for xr in xuat_search_roots or ():
        if xr is not None and str(xr).strip():
            sources.append((xr, "xuat_root"))

    seen_keys = set()
    for raw_root, source_name in sources:
        try:
            key = canonical_path_key(raw_root)
        except Exception:
            continue
        if key in seen_keys:
            continue
        seen_keys.add(key)
        found = _find_redirected_resources_from_root(Path(str(raw_root)))
        if found is not None:
            return InjectDestinationInfo(
                path=found,
                source=source_name,
                auto_detected=True,
                exists=True,
            )

    return InjectDestinationInfo(path=None, source="unset", auto_detected=False, exists=False)


def resolve_default_inject_scope(
    docs: Sequence[OpenDocDescriptor],
    *,
    requested_scope: Optional[str] = None,
) -> str:
    """Choose the safe default scope for InjectDialog.

    - Honors explicit requested_scope (falling back to 'current' if 'all_dirty' has 0 dirty docs).
    - Otherwise defaults to 'current' when active file is dirty (or nothing is dirty),
      and 'all_dirty' when the active file is clean while sibling opened file(s) are dirty.
    """
    any_dirty = any(d.is_dirty for d in docs)
    if requested_scope in _VALID_SCOPES:
        if requested_scope == "all_dirty" and not any_dirty:
            return "current"
        return requested_scope

    active = next((d for d in docs if d.is_active), None)
    if active is not None and not active.is_dirty and any_dirty:
        return "all_dirty"
    return "current"


def build_inject_plan(
    docs: Sequence[OpenDocDescriptor],
    *,
    scope: str,
    mode: str,
    dest_dir: Optional[Union[str, Path]],
) -> InjectPlan:
    """Build a deterministic, fail-closed pre-flight InjectPlan."""
    eff_scope = scope if scope in _VALID_SCOPES else "current"
    eff_mode = mode if mode in _VALID_MODES else "destination"

    if eff_scope == "all_dirty":
        selected = tuple(d for d in docs if d.is_dirty)
        skipped_clean = tuple(d for d in docs if not d.is_dirty)
        other_dirty_count = 0
    else:
        active = next((d for d in docs if d.is_active), None)
        if active is None and len(docs) == 1:
            active = docs[0]
        selected = (active,) if active is not None else ()
        skipped_clean = ()
        other_dirty_count = sum(1 for d in docs if d.is_dirty and d is not active)

    needs_dest = eff_mode == "destination" and any(d.is_bundle for d in selected)
    valid_dest_dir: Optional[Path] = None
    dest_error: Optional[str] = None
    if needs_dest:
        valid_dest_dir, dest_error = validate_inject_destination_dir(dest_dir)
    elif eff_mode == "destination" and dest_dir is not None and str(dest_dir).strip():
        cand_dir, cand_err = validate_inject_destination_dir(dest_dir)
        if cand_err is None:
            valid_dest_dir = cand_dir

    preliminary: List[Tuple[OpenDocDescriptor, Optional[Path], bool, bool, bool]] = []
    dest_groups: Dict[str, List[Path]] = {}
    dest_rep_path: Dict[str, Path] = {}

    for d in selected:
        if eff_mode == "in_place":
            t_dest: Optional[Path] = d.path
            same = True
            forced_in_place = False
        elif not d.is_bundle:
            # Never drop plain .txt / .v2.txt scripts into RedirectedResources.
            t_dest = d.path
            same = True
            forced_in_place = True
        elif valid_dest_dir is not None:
            t_dest = valid_dest_dir / d.path.name
            if is_path_inside_redirected_resources(t_dest):
                name, _ = canonical_install_filename(d.path, doc_kind=d.doc_kind, asset_name=d.asset_name)
                t_dest = valid_dest_dir / name
            same = canonical_path_key(t_dest) == canonical_path_key(d.path)
            forced_in_place = False
        else:
            t_dest = None
            same = False
            forced_in_place = False

        dest_exists = False
        if t_dest is not None:
            try:
                dest_exists = t_dest.is_file()
            except OSError:
                dest_exists = False
            k = canonical_path_key(t_dest)
            dest_groups.setdefault(k, []).append(d.path)
            dest_rep_path.setdefault(k, t_dest)

        preliminary.append((d, t_dest, same, forced_in_place, dest_exists))

    collision_keys = {k for k, srcs in dest_groups.items() if len(srcs) > 1}
    collisions = tuple(
        (dest_rep_path[k], tuple(dest_groups[k]))
        for k in sorted(collision_keys)
    )

    targets: List[InjectTarget] = []
    for d, t_dest, same, forced_in_place, dest_exists in preliminary:
        is_collision = False
        if t_dest is not None and canonical_path_key(t_dest) in collision_keys:
            is_collision = True

        if d.stale_disk_diverged:
            status_label = "Changed on disk (blocked)"
        elif is_collision:
            status_label = "COLLISION (blocked)"
        elif t_dest is None:
            status_label = "No destination folder"
        elif forced_in_place:
            status_label = "Text -> In-place"
        elif same:
            status_label = "In-place"
        elif dest_exists:
            status_label = "Overwrites destination"
        else:
            status_label = "New in destination"

        targets.append(
            InjectTarget(
                source_path=d.path,
                dest_path=t_dest,
                is_bundle=d.is_bundle,
                doc_kind=d.doc_kind,
                is_dirty=d.is_dirty,
                is_active=d.is_active,
                same_as_source=same,
                forced_in_place=forced_in_place,
                dest_exists=dest_exists,
                collision=is_collision,
                stale_disk_diverged=d.stale_disk_diverged,
                status_label=status_label,
            )
        )

    blocking_reason: Optional[str] = None
    if not selected:
        blocking_reason = "No files selected to inject."
    elif any(d.stale_disk_diverged for d in selected):
        blocking_reason = "Source changed on disk. Resolve the stale document before injecting."
    elif needs_dest and dest_error is not None:
        blocking_reason = dest_error
    elif collisions:
        names = ", ".join(p.name for p, _srcs in collisions[:3])
        if len(collisions) > 3:
            names += f" (+{len(collisions) - 3} more)"
        blocking_reason = f"Filename collision detected in destination folder: {names}"

    return InjectPlan(
        scope=eff_scope,
        mode=eff_mode,
        dest_dir=valid_dest_dir,
        targets=tuple(targets),
        skipped_clean=skipped_clean,
        collisions=collisions,
        blocking_reason=blocking_reason,
        other_dirty_count=other_dirty_count,
    )


__all__ = [
    "InjectDestinationInfo",
    "InjectPlan",
    "InjectTarget",
    "OpenDocDescriptor",
    "build_inject_plan",
    "canonical_path_key",
    "is_path_inside_redirected_resources",
    "resolve_default_inject_scope",
    "resolve_redirected_resources_dir",
    "validate_inject_destination_dir",
]
