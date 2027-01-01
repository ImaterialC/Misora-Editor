#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pure-Python First-Run Setup Wizard config, discovery, and validation helpers.

Zero tkinter, zero UnityPy, and zero misora imports (Rule 22).
"""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Union

from core.glossary_v4.desktop import load_directory as load_glossary_v4_directory
from core.inject_workflow import (
    resolve_redirected_resources_dir,
    validate_inject_destination_dir,
)
from core.story_workflow import _is_cdn_root, discover_workflow_paths

_LEGACY_GAME_CANDIDATES: tuple[Path, ...] = (
    Path(r"C:\[Gacha]\PriconneRe-TL\src\BepInEx\Translation\en"),
    Path(r"C:\[Gacha]\PriconneRe-TL\src\BepInEx"),
)
_XUAT_TEXT_REL_CANDIDATES: tuple[Path, ...] = (
    Path("src") / "BepInEx" / "Translation" / "en" / "Text",
    Path("BepInEx") / "Translation" / "en" / "Text",
    Path("Translation") / "en" / "Text",
    Path("Text"),
)
_MAX_GLOSSARY_SCAN_DIRS = 64


@dataclass(frozen=True)
class PathValidationResult:
    ok: bool
    path: Optional[Path]
    status: str
    error: str = ""
    detail: str = ""
    entry_count: int = 0


@dataclass(frozen=True)
class DiscoveredPaths:
    game_folder: Optional[Path] = None
    cdn_folder: Optional[Path] = None
    glossary_dir: Optional[Path] = None


@dataclass(frozen=True)
class SetupWizardResult:
    action: str  # "finish" | "more_settings" | "skip"
    game_folder: Optional[Path] = None
    cdn_folder: Optional[Path] = None
    glossary_dir: str = ""
    glossary_enabled: bool = False


def _non_empty_str(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def should_run_first_run_wizard(
    raw_config: Optional[Mapping[str, Any]],
    *,
    config_existed: bool,
) -> bool:
    """Return True iff the user has neither completed setup nor configured any core path."""
    if not config_existed or not isinstance(raw_config, Mapping):
        return True
    if raw_config.get("setup_wizard_completed") is True:
        return False

    for key in ("project_folder", "bepinex_project_folder", "inject_destination_dir"):
        if _non_empty_str(raw_config.get(key)):
            return False

    workflow = raw_config.get("story_workflow")
    if isinstance(workflow, Mapping) and _non_empty_str(workflow.get("cdn_root")):
        return False

    glossary = raw_config.get("glossary")
    if isinstance(glossary, Mapping) and _non_empty_str(glossary.get("glossary_dir")):
        return False

    return True


def _format_path_error(err: str, label: str) -> str:
    return err.replace("Destination path", f"{label} path")


def _safe_is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _safe_is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _has_cdn_hints(path: Path) -> bool:
    if _is_cdn_root(path):
        return True
    try:
        for child in path.iterdir():
            name_cf = child.name.casefold()
            if child.is_dir() and name_cf == "a":
                return True
            if "assetmanifest" in name_cf:
                return True
            if child.is_file() and name_cf.startswith("storydata_") and name_cf.endswith(".unity3d"):
                return True
    except OSError:
        return False
    return False


def validate_readable_folder(raw: Optional[Union[str, Path]], label: str) -> PathValidationResult:
    """Inspect an optional existing folder, including all ancestors, without writing a probe."""
    text = str(raw).strip() if raw is not None else ""
    if not text:
        return PathValidationResult(ok=True, path=None, status="Not set (optional)")
    checked, err = validate_inject_destination_dir(text)
    if checked is None or err:
        return PathValidationResult(False, None, "", _format_path_error(err or "Invalid path", label))
    try:
        with os.scandir(checked) as entries:
            next(entries, None)
    except FileNotFoundError:
        return PathValidationResult(False, None, "", f"{label} does not exist: '{checked}'")
    except OSError as exc:
        return PathValidationResult(False, None, "", f"Cannot read {label}: {exc}")
    return PathValidationResult(True, checked, "Readable folder")


def validate_game_folder(raw: Optional[Union[str, Path]]) -> PathValidationResult:
    """Recognize an install, a translation tree, direct Text or a custom working folder."""
    result = validate_readable_folder(raw, "Game Folder")
    checked = result.path
    if not checked:
        return result

    text_dir = checked if checked.name.casefold() == "text" else None
    if text_dir is None:
        for rel in _XUAT_TEXT_REL_CANDIDATES:
            candidate, error = validate_inject_destination_dir(checked / rel)
            if error:
                return PathValidationResult(False, None, "", _format_path_error(error, "Translation"))
            if candidate and candidate.exists():
                child = validate_readable_folder(candidate, "Translation folder")
                if not child.ok:
                    return child
                text_dir = child.path
                break

    rr_info = resolve_redirected_resources_dir(project_folder=checked)
    notes = ["Readable Game Folder"]
    if text_dir:
        notes.append(r"XUAT en\Text detected")
    else:
        notes.append(r"No BepInEx\Translation\en\Text found")
    if rr_info.exists and rr_info.path:
        child = validate_readable_folder(rr_info.path, "RedirectedResources")
        if not child.ok:
            return child
        notes.append("RedirectedResources detected")
    return PathValidationResult(True, checked, " · ".join(notes),
                                detail=str(rr_info.path) if rr_info.path else "")


def validate_cdn_folder(raw: Optional[Union[str, Path]]) -> PathValidationResult:
    """Validate an optional CDN root folder (shared with story_workflow.cdn_root)."""
    text = str(raw).strip() if raw is not None else ""
    if not text:
        return PathValidationResult(ok=True, path=None, status="Not set (optional)")

    checked, err = validate_inject_destination_dir(text)
    if checked is None or err is not None:
        return PathValidationResult(
            ok=False,
            path=None,
            status="",
            error=_format_path_error(err or "Invalid CDN folder path.", "CDN folder"),
        )
    if not _safe_is_dir(checked):
        return PathValidationResult(
            ok=False,
            path=None,
            status="",
            error=f"CDN folder does not exist: '{checked}'",
        )

    if _has_cdn_hints(checked):
        return PathValidationResult(
            ok=True,
            path=checked,
            status="Priconne CDN root detected",
        )
    return PathValidationResult(
        ok=True,
        path=checked,
        status="Valid folder (no CDN manifests found yet)",
    )


def validate_glossary_v4_folder(raw: Optional[Union[str, Path]]) -> PathValidationResult:
    """Validate an optional native Canonical Glossary v4 directory."""
    text = str(raw).strip() if raw is not None else ""
    if not text:
        return PathValidationResult(ok=True, path=None, status="Not set (optional)")

    try:
        snapshot = load_glossary_v4_directory(text)
        entry_count = snapshot.entry_count
        if type(entry_count) is not int or entry_count < 0:
            raise ValueError("Invalid Glossary v4 entry count")
    except (ValueError, OSError, AttributeError, RuntimeError, TypeError, KeyError) as exc:
        return PathValidationResult(
            ok=False,
            path=None,
            status="",
            error=str(exc),
        )

    return PathValidationResult(
        ok=True,
        path=Path(text),
        status=f"Valid Glossary v4 ({entry_count} entries)",
        entry_count=entry_count,
    )


def _discover_glossary_v4_dir(repo_root: Path) -> Optional[Path]:
    """Return an unambiguous local Glossary v4 folder beneath repo_root or its parent."""
    candidates: list[Path] = []
    seen: set[str] = set()
    roots = (repo_root, repo_root.parent)
    scanned = 0
    for base in roots:
        if not _safe_is_dir(base):
            continue
        try:
            children = sorted(p for p in base.iterdir() if _safe_is_dir(p))
        except OSError:
            continue
        for child in children:
            if scanned >= _MAX_GLOSSARY_SCAN_DIRS:
                break
            scanned += 1
            try:
                key = str(child.resolve()).casefold() if child.exists() else str(child).casefold()
            except (OSError, RuntimeError):
                continue
            if key in seen:
                continue
            seen.add(key)
            if not _safe_is_file(child / "manifest.json"):
                continue
            if validate_glossary_v4_folder(child).ok:
                candidates.append(child)
        if scanned >= _MAX_GLOSSARY_SCAN_DIRS:
            break
    if len(candidates) == 1:
        return candidates[0]
    return None


def discover_initial_paths(
    repo_root: Path,
    raw_config: Optional[Mapping[str, Any]] = None,
) -> DiscoveredPaths:
    """Read-only auto-detection of Game, CDN, and Glossary v4 folders."""
    cfg = raw_config if isinstance(raw_config, Mapping) else {}
    try:
        wf_found = discover_workflow_paths(Path(repo_root), cfg)
    except Exception:
        wf_found = {}

    game_folder: Optional[Path] = None
    for raw_game in (
        cfg.get("project_folder"),
        cfg.get("bepinex_project_folder"),
        wf_found.get("translation_root"),
        *_LEGACY_GAME_CANDIDATES,
    ):
        text = _non_empty_str(str(raw_game)) if raw_game else ""
        if not text:
            continue
        res = validate_game_folder(text)
        if res.ok and res.path is not None:
            game_folder = res.path
            break

    cdn_folder: Optional[Path] = None
    wf_cfg = cfg.get("story_workflow")
    wf_cdn = wf_cfg.get("cdn_root") if isinstance(wf_cfg, Mapping) else None
    for raw_cdn in (wf_cdn, wf_found.get("cdn_root")):
        text = _non_empty_str(raw_cdn)
        if not text:
            continue
        res = validate_cdn_folder(text)
        if res.ok and res.path is not None:
            cdn_folder = res.path
            break

    glossary_dir: Optional[Path] = None
    gloss_cfg = cfg.get("glossary")
    cfg_gloss = gloss_cfg.get("glossary_dir") if isinstance(gloss_cfg, Mapping) else None
    if _non_empty_str(cfg_gloss):
        res = validate_glossary_v4_folder(cfg_gloss)
        if res.ok and res.path is not None:
            glossary_dir = res.path
    if glossary_dir is None:
        glossary_dir = _discover_glossary_v4_dir(Path(repo_root))

    return DiscoveredPaths(
        game_folder=game_folder,
        cdn_folder=cdn_folder,
        glossary_dir=glossary_dir,
    )
