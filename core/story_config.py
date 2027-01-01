"""Story paths, configuration, resource discovery and Kyouka inventory."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
from collections import Counter
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import story_kyouka
from . import story_parallel as _parallel
from .boot_guard import application_directory
from . import story_progress as _progress
from . import story_resilience as _resilience
from . import story_worker as worker
from .story_family import ADV, FAMILIES, LIPSYNC, MOVIE
from .story_files import (
    StoryError, StoryIOError, assert_no_reparse_in_path, ensure_safe_directory,
    is_reparse_or_symlink, validate_safe_relative_path, write_bytes_atomic,
)

_REPO_ROOT = application_directory()
_RESOURCES = "src/BepInEx/Translation/en/RedirectedResources"
_WEB_REPO_SLUG = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
DEFAULT_CONFIG_FILENAME = "misora_config.json"
DEFAULT_WORK_DIR_NAME = "story_work"
DEFAULT_OUTPUT_SUBDIR = "Auto/Misora"
DEFAULT_HYBRID_AGENT_TOKENS = 400000
DEFAULT_HYBRID_AGENT_SEGMENT_TOKENS = 120000
DEFAULT_HYBRID_BATCH_TOKENS = 18000
DEFAULT_ZIP_BATCH_TOKENS = 25000
DEFAULT_WEB_BATCH_TOKENS = 18000
DEFAULT_WEB_MAX_SLOTS = 450
MIN_BATCH_TOKENS = 4000
MAX_BATCH_TOKENS = 500000
MIN_AGENT_BATCH_TOKENS = 25000
MAX_AGENT_BATCH_TOKENS = 2000000
BATCH_OVERHEAD_TOKENS = 1500
_TOKEN_BUDGET_KEYS = ("hybrid_batch_tokens", "zip_batch_tokens", "web_batch_tokens")
IGNORED_RESOURCE_DIRS: frozenset[str] = frozenset({"_disabled", "_backup"})

STORY_WORKFLOW_ENV_VARS: dict[str, str] = {
    "kyouka_root": "MISORA_STORY_KYOUKA_ROOT",
    "kyouka_python": "MISORA_STORY_KYOUKA_PYTHON",
    "master_db": "MISORA_STORY_MASTER_DB",
    "attribution": "MISORA_STORY_ATTRIBUTION",
    "cdn_root": "MISORA_CDN_ROOT",
    "translation_root": "MISORA_TRANSLATION_ROOT",
    "manifest": "MISORA_STORY_MANIFEST",
    "work_dir": "MISORA_STORY_WORK_DIR",
    "output_subdir": "MISORA_STORY_OUTPUT_SUBDIR",
    "web_repo_dir": "MISORA_STORY_WEB_DIR",
    "web_repo": "MISORA_STORY_WEB_REPO",
}
_WORKFLOW_PATH_KEYS: tuple[str, ...] = tuple(STORY_WORKFLOW_ENV_VARS.keys())
_CONFIG_ENV_VAR = "MISORA_STORY_CONFIG"


@dataclass(frozen=True)
class WorkflowPaths:
    cdn_root: Path | None = None
    translation_root: Path | None = None
    manifest: Path | None = None
    work_dir: Path | None = None
    output_subdir: str = DEFAULT_OUTPUT_SUBDIR
    web_repo_dir: Path | None = None
    web_repo: str | None = None
    master_db: Path | None = None
    attribution: Path | None = None
    kyouka_root: Path | None = None
    kyouka_python: Path | None = None
    kyouka_timeout_seconds: int = story_kyouka.DEFAULT_KYOUKA_TIMEOUT
    hybrid_agent_tokens: int = DEFAULT_HYBRID_AGENT_TOKENS
    hybrid_agent_segment_tokens: int = DEFAULT_HYBRID_AGENT_SEGMENT_TOKENS
    hybrid_batch_tokens: int = DEFAULT_HYBRID_BATCH_TOKENS
    zip_batch_tokens: int = DEFAULT_ZIP_BATCH_TOKENS
    web_batch_tokens: int = DEFAULT_WEB_BATCH_TOKENS
    workers: int = 0
    auto_insert_box: bool = False

    def __post_init__(self):
        validate_agent_batch_tokens(self.hybrid_agent_tokens, field="hybrid_agent_tokens")
        validate_batch_tokens(self.hybrid_agent_segment_tokens, field="hybrid_agent_segment_tokens")
        for key in _TOKEN_BUDGET_KEYS:
            validate_batch_tokens(getattr(self, key), field=key)
        _parallel.validate_workers(self.workers, field="workers")


def validate_agent_batch_tokens(value: int, *, field: str = "hybrid_agent_tokens") -> int:
    if type(value) is not int or not MIN_AGENT_BATCH_TOKENS <= value <= MAX_AGENT_BATCH_TOKENS:
        raise ValueError(
            f"{field} must be an integer from {MIN_AGENT_BATCH_TOKENS} to {MAX_AGENT_BATCH_TOKENS}"
        )
    return value


def validate_batch_tokens(value: int, *, field: str = "batch_tokens") -> int:
    if type(value) is not int or not MIN_BATCH_TOKENS <= value <= MAX_BATCH_TOKENS:
        raise ValueError(f"{field} must be an integer from {MIN_BATCH_TOKENS} to {MAX_BATCH_TOKENS}")
    return value


def validate_output_subdir(raw: str) -> str:
    """Validate and normalize a relative RedirectedResources/ install subfolder."""
    normalized = str(raw).strip().replace("\\", "/").rstrip("/")
    if not normalized or normalized == ".":
        raise ValueError(
            "output_subdir must be a non-empty subfolder inside RedirectedResources/ "
            "(flat root '.' is disallowed so Misora output stays below Manual/Global)"
        )
    if normalized.startswith("/") or ":" in normalized:
        raise ValueError("output_subdir must be a relative folder")
    clean = validate_safe_relative_path(re.sub(r"/+", "/", normalized), field_name="output_subdir")
    for seg in clean.split("/"):
        if seg.startswith("."):
            raise ValueError(f"output_subdir cannot contain dot-prefixed segment: {seg!r}")
        if seg.casefold() in IGNORED_RESOURCE_DIRS:
            raise ValueError(f"output_subdir cannot use ignored folder name: {seg!r}")
    return clean


def normalize_workflow_config(raw: Any) -> dict[str, Any]:
    """Normalize known paths without discarding CLI-owned typed settings."""
    if not isinstance(raw, Mapping):
        return {}
    out = {k:v for k,v in raw.items() if k not in _WORKFLOW_PATH_KEYS}
    if "hybrid_agent_tokens" in out:
        validate_agent_batch_tokens(out["hybrid_agent_tokens"], field="hybrid_agent_tokens")
    if "hybrid_agent_segment_tokens" in out:
        validate_batch_tokens(out["hybrid_agent_segment_tokens"], field="hybrid_agent_segment_tokens")
    for key in _TOKEN_BUDGET_KEYS:
        if key in out:
            validate_batch_tokens(out[key], field=key)
    if "kyouka_timeout_seconds" in out:
        story_kyouka.validate_timeout(out["kyouka_timeout_seconds"])
    if "workers" in out:
        out["workers"] = _parallel.validate_workers(out["workers"], field="workers")
    for key in _WORKFLOW_PATH_KEYS:
        val = raw.get(key)
        if isinstance(val, str):
            text = val.strip()
            if text:
                out[key] = text
    out["word_wrap"] = raw.get("word_wrap") is True
    if "auto_insert_box" in raw:
        out["auto_insert_box"] = raw.get("auto_insert_box") is True
    return out


def load_misora_config(config_path: Path) -> dict[str, Any]:
    """Load local misora_config.json tolerantly (returns {} if missing)."""
    if not config_path.exists():
        return {}
    if not config_path.is_file():
        raise ValueError(f"Config path is not a regular file: {config_path}")
    try:
        source = config_path.read_text(encoding="utf-8-sig")
        data = json.loads(source)
        if not isinstance(data, dict):
            raise json.JSONDecodeError("Config file must contain a JSON object", source, 0)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read config file {config_path}: {exc}") from exc
    return data


def save_workflow_config(
    config_path: Path,
    updates: Mapping[str, Any],
    *,
    clear: bool = False,
) -> dict[str, Any]:
    """Atomically update only 'story_workflow' inside misora_config.json."""
    target = assert_no_reparse_in_path(os.path.abspath(config_path), must_exist=False)
    data = load_misora_config(target) if target.exists() else {}
    if clear:
        wf: dict[str, Any] = {}
    else:
        wf = normalize_workflow_config(data.get("story_workflow"))
        for key, raw_val in updates.items():
            if key == "verified_no_text":
                if not isinstance(raw_val, dict) or not all(
                    isinstance(k, str) and re.fullmatch(r"[0-9a-f]{64}", k)
                    and isinstance(v, dict) and all(isinstance(v.get(h), str)
                    and re.fullmatch(r"[0-9a-f]{64}", v[h]) for h in ("G", "L", "J", "manifest"))
                    and all(v.get(h) for h in ("root", "family", "sid", "truth", "md5", "rules",
                                                "created", "backup", "reason", "evidence"))
                    for k, v in raw_val.items()
                ):
                    raise ValueError("Invalid verified_no_text evidence")
                wf[key] = raw_val
                continue
            if key == "hybrid_agent_tokens":
                wf[key] = validate_agent_batch_tokens(raw_val, field=key)
                continue
            if key == "hybrid_agent_segment_tokens":
                wf[key] = validate_batch_tokens(raw_val, field=key)
                continue
            if key in _TOKEN_BUDGET_KEYS:
                wf[key] = validate_batch_tokens(raw_val, field=key)
                continue
            if key == "kyouka_timeout_seconds":
                wf[key] = story_kyouka.validate_timeout(raw_val)
                continue
            if key == "workers":
                wf[key] = _parallel.validate_workers(raw_val, field="workers")
                continue
            if key in ("word_wrap", "auto_insert_box", "no_db"):
                wf[key] = raw_val is True
                continue
            if key not in _WORKFLOW_PATH_KEYS:
                raise ValueError(f"Unknown workflow config key: {key!r}")
            if raw_val is None or not str(raw_val).strip():
                wf.pop(key, None)
            else:
                text = str(raw_val).strip()
                if key == "output_subdir":
                    text = validate_output_subdir(text)
                elif key == "web_repo" and not _WEB_REPO_SLUG.fullmatch(text):
                    raise ValueError(f"Invalid web_repo slug (expected owner/repo): {text!r}")
                wf[key] = text
    data["story_workflow"] = wf
    try:
        payload = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    except UnicodeEncodeError:
        payload = (json.dumps(data, indent=2, ensure_ascii=True) + "\n").encode("utf-8")
    ensure_safe_directory(target.parent)
    write_bytes_atomic(target, payload, overwrite=True)
    return dict(wf)


def _is_translation_root(candidate: Path) -> bool:
    try:
        if not _resilience.is_drive_mounted(candidate):
            return False
        return (candidate / _RESOURCES).is_dir()
    except OSError:
        return False


def _is_cdn_root(candidate: Path, family=ADV, *, work_dir=None) -> bool:
    try:
        if not _resilience.is_drive_mounted(candidate):
            return False
        if not checked(candidate).is_dir():
            return False
        if (candidate / "manifests").is_dir() and (candidate / "a" / family.group / "assetbundle").is_dir():
            return True
        return bool(work_dir and _load_kyouka_inventory(work_dir / ".local", candidate, family)[0])
    except (OSError, StoryError, ValueError, KeyError):
        return False


def _safe_child_dirs(parent: Path) -> list[Path]:
    try:
        if not _resilience.is_drive_mounted(parent) or not parent.is_dir():
            return []
        return sorted(p for p in parent.iterdir() if p.is_dir())
    except OSError:
        return []


def _regular_db(path):
    try:
        return (path is not None and _resilience.is_drive_mounted(path)
                and path.is_file() and checked(path).is_file())
    except (OSError, ValueError, StoryError):
        return False


def discover_workflow_paths(repo_root, raw_config=None, *, cdn_root=None, family=ADV,
                            master_db=None, work_dir=None):
    """Use ordered desktop hints, then unique immediate siblings only."""
    cfg = raw_config if isinstance(raw_config, Mapping) else {}
    recent = [cfg.get("last_opened_dir")]
    for key in ("saved_opened_files", "recent_files"):
        values = cfg.get(key)
        if isinstance(values, (list, tuple)):
            recent.extend(values)
    glossary = cfg.get("glossary")
    hints = [cfg.get("bepinex_project_folder"), cfg.get("project_folder")]
    if isinstance(glossary, Mapping):
        hints.append(glossary.get("glossary_dir"))
    siblings = _safe_child_dirs(repo_root.resolve().parent)
    work_dir = Path(work_dir or repo_root / DEFAULT_WORK_DIR_NAME).absolute()
    # Avoid decoding a potentially large inventory for each sibling and recent-file parent.
    cached_root = None
    if not cdn_root:
        try:
            cached_root = _read_kyouka_inventory(work_dir / ".local").get("cdn_root")
        except (ValueError, StoryError, OSError):
            pass

    def cdn_candidate(path):
        path = path.absolute()
        return _is_cdn_root(path, family, work_dir=work_dir if str(path) == cached_root else None)

    def first_hint(values, valid):
        for raw in values:
            if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
                continue
            path = Path(raw.strip())
            if not _resilience.is_drive_mounted(path):
                continue
            match = next((p for p in (path, *path.parents) if valid(p)), None)
            if match:
                return match
        return None

    found = {}
    for name, values, valid in (
        ("translation_root", hints + recent, _is_translation_root),
        ("cdn_root", recent, cdn_candidate),
    ):
        if name == "cdn_root" and cdn_root:
            continue
        if match := first_hint(values, valid):
            found[name] = str(match)
        else:
            matches = {p.resolve(): p for p in siblings if valid(p)}
            if len(matches) == 1:
                found[name] = str(next(iter(matches.values())))
    cdn = cdn_root or found.get("cdn_root")
    filename = "master_cdb_derived.db"
    if cdn and _regular_db(Path(cdn) / filename):
        found["master_db"] = str(Path(cdn) / filename)
    else:
        databases = [p / filename for p in siblings if _regular_db(p / filename)]
        if len(databases) == 1:
            found["master_db"] = str(databases[0])
    db = master_db or found.get("master_db")
    if db and story_kyouka.is_kyouka_root(Path(db).parent):
        found["kyouka_root"] = str(Path(db).parent)
    elif match := first_hint([cfg.get("datamine_exe")], story_kyouka.is_kyouka_root):
        found["kyouka_root"] = str(match)
    else:
        matches = [p for p in siblings if story_kyouka.is_kyouka_root(p)]
        if len(matches) == 1:
            found["kyouka_root"] = str(matches[0])
    return found


def resolve_workflow_paths(
    saved: Mapping[str, Any] | None = None,
    env: Mapping[str, str] | None = None,
    *,
    cli: Mapping[str, Any] | None = None,
    raw_config: Mapping[str, Any] | None = None,
    repo_root: Path | None = None,
    allow_auto: bool = True,
    family=ADV,
) -> tuple[WorkflowPaths, dict[str, str]]:
    """Resolve workflow paths: CLI > MISORA_* env > saved config > auto-discovery > defaults.

    Returns ``(paths, sources)`` where each source is one of
    ``"cli"``, ``"env"``, ``"saved"``, ``"auto"``, ``"default"``, or ``"unset"``.
    """
    norm_cli = normalize_workflow_config(
        {k: str(v) if k in _WORKFLOW_PATH_KEYS else v
         for k, v in (cli or {}).items() if v is not None}
    )
    norm_saved = normalize_workflow_config(saved)
    environ = os.environ if env is None else env
    auto: dict[str, str] = {}
    if allow_auto and repo_root is not None:
        def hint(key):
            return (norm_cli.get(key) or (environ.get(STORY_WORKFLOW_ENV_VARS[key]) or "").strip()
                    or norm_saved.get(key))

        auto = discover_workflow_paths(repo_root, raw_config, family=family, cdn_root=hint("cdn_root"),
                                       master_db=hint("master_db"), work_dir=hint("work_dir"))
        if norm_saved.get("no_db") is True:
            auto.pop("master_db", None)

    defaults: dict[str, str] = {"output_subdir": DEFAULT_OUTPUT_SUBDIR}
    if allow_auto and repo_root is not None:
        defaults["work_dir"] = str(repo_root / DEFAULT_WORK_DIR_NAME)

    resolved: dict[str, Any] = {}
    sources: dict[str, str] = {}
    for key in _WORKFLOW_PATH_KEYS:
        cli_val = norm_cli.get(key, "")
        env_val = (environ.get(STORY_WORKFLOW_ENV_VARS[key]) or "").strip()
        saved_val = norm_saved.get(key, "")
        auto_val = auto.get(key, "")
        default_val = defaults.get(key, "")

        if cli_val:
            text, sources[key] = cli_val, "cli"
        elif env_val:
            text, sources[key] = env_val, "env"
        elif saved_val:
            text, sources[key] = saved_val, "saved"
        elif auto_val:
            text, sources[key] = auto_val, "auto"
        elif default_val:
            text, sources[key] = default_val, "default"
        else:
            text, sources[key] = "", "unset"

        if key == "output_subdir":
            resolved[key] = validate_output_subdir(text or DEFAULT_OUTPUT_SUBDIR)
        elif key == "web_repo":
            resolved[key] = text or None
        elif key == "kyouka_python" and text and Path(text).name == text:
            resolved[key] = Path(text)  # A command on PATH, resolved only when syncing.
        else:
            resolved[key] = Path(text).expanduser().absolute() if text else None
    for key in ("kyouka_timeout_seconds", "hybrid_agent_tokens", "hybrid_agent_segment_tokens",
                *_TOKEN_BUDGET_KEYS, "workers"):
        resolved[key] = norm_cli.get(key, norm_saved.get(key, getattr(WorkflowPaths, key)))
        sources[key] = "cli" if key in norm_cli else "saved" if key in norm_saved else "default"
    raw_cli = cli or {}
    if "auto_insert_box" in raw_cli and raw_cli["auto_insert_box"] is not None:
        resolved["auto_insert_box"] = raw_cli["auto_insert_box"] is True
        sources["auto_insert_box"] = "cli"
    elif isinstance(saved, Mapping) and "auto_insert_box" in saved:
        resolved["auto_insert_box"] = norm_saved.get("auto_insert_box", False) is True
        sources["auto_insert_box"] = "saved"
    else:
        resolved["auto_insert_box"] = False
        sources["auto_insert_box"] = "default"
    return WorkflowPaths(**resolved), sources


@dataclass(frozen=True)
class InstalledBundle:
    story_id: str
    origin: str
    rel_path: str
    abs_path: Path
    priority_rank: int
    depth: int
    duplicates: tuple[str, ...] = ()

def _latest_manifest(cdn: Path, family=ADV) -> Path:
    if not _resilience.is_drive_mounted(cdn):
        raise ValueError(f"CDN drive offline: {cdn}")
    root = cdn / "manifests"
    try:
        if not root.is_dir():
            raise ValueError(f"Manifest directory not found: {root}")
        versions = sorted(
            (p for p in root.iterdir() if p.name.isascii() and p.name.isdigit() and p.is_dir()),
            key=lambda p: int(p.name),
            reverse=True,
        )
    except OSError as exc:
        raise ValueError(f"Cannot read manifest directory {root}: {exc}") from exc
    for version in versions:
        candidate = version / family.manifest
        try:
            if candidate.is_file():
                manifest_rows(candidate, family)
                return candidate
        except (ValueError, OSError, StoryError, MemoryError) as exc:
            print("Invalid manifest:", exc)
            continue
    raise ValueError(f"No numeric version with {family.manifest} under {root}")


def _has_disk_manifest(cdn, family):
    try:
        _latest_manifest(cdn, family)
    except (ValueError, OSError, StoryError):
        return False
    return True


def _read(path: Path) -> str:
    if path.resolve().suffix.lower() == ".unity3d" or path.suffix.lower() == ".unity3d":
        raise ValueError(f"Expected a text file, got a Unity bundle: {path}")
    try:
        st = os.lstat(path)
        if st.st_size > _resilience.MAX_MANIFEST_BYTES:
            raise ValueError(
                f"Text file exceeds {_resilience.MAX_MANIFEST_BYTES // (1024 * 1024)} MiB safety limit: {path}"
            )
        return path.read_text(encoding="utf-8-sig")
    except UnicodeError as exc:
        raise ValueError(f"Invalid UTF-8 in {path}: {exc}") from exc


def _classify_resource_path(
    dir_parts: tuple[str, ...],
    output_subdir_parts: tuple[str, ...],
) -> tuple[int, str]:
    """Return ``(priority_rank, origin)`` matching PrincessRedirector 2.0.0 default order.

    Default ``FolderPriorityOrder = ., Manual, Global, *, Auto`` maps:
    ``.`` -> 0, ``Manual`` -> 1, ``Global`` -> 2, ``*`` (incl. ``Legacy_Global``) -> 3, ``Auto`` -> 4.
    """
    depth = len(dir_parts)
    folded = tuple(seg.casefold() for seg in dir_parts)
    out_folded = tuple(seg.casefold() for seg in output_subdir_parts)

    if depth == 0:
        priority_rank = 0
    elif folded[0] == "manual":
        priority_rank = 1
    elif folded[0] == "global":
        priority_rank = 2
    elif folded[0] == "auto":
        priority_rank = 4
    else:
        priority_rank = 3

    if len(folded) >= len(out_folded) and folded[: len(out_folded)] == out_folded:
        origin = "Misora"
    elif depth > 0 and folded[0] in ("global", "legacy_global"):
        origin = "Global"
    elif depth > 0 and folded[0] == "manual":
        origin = "Manual"
    elif depth > 0 and folded[0] == "auto":
        origin = "Auto"
    else:
        origin = "Custom"
    return priority_rank, origin


def _raise_scan_error(exc):
    raise exc


def iter_resource_bundles(resources: Path, cancel_event=None, *, on_item=None):
    """Include zero-byte and misnamed candidates without treating them as installed translations."""
    if not _resilience.is_drive_mounted(resources):
        raise StoryIOError(f"Drive offline for RedirectedResources: {resources}")
    root_abs = assert_no_reparse_in_path(os.path.abspath(resources), must_exist=True)
    if not root_abs.is_dir():
        raise ValueError(f"RedirectedResources path is not a directory: {root_abs}")

    for dirpath, dirnames, filenames in os.walk(root_abs, topdown=True, followlinks=False, onerror=_raise_scan_error):
        if cancel_event and cancel_event.is_set():
            return
        cur_dir = Path(dirpath)
        kept_dirs: list[str] = []
        for dname in dirnames:
            if dname.startswith(".") or dname.casefold() in IGNORED_RESOURCE_DIRS:
                continue
            try:
                dst = os.lstat(cur_dir / dname)
            except FileNotFoundError:
                continue
            if is_reparse_or_symlink(dst) or not stat.S_ISDIR(dst.st_mode):
                continue
            kept_dirs.append(dname)
        dirnames[:] = sorted(kept_dirs, key=str.casefold)

        for fname in filenames:
            if cancel_event and cancel_event.is_set():
                return
            if not fname.lower().endswith(".unity3d"):
                continue
            full_path = cur_dir / fname
            try:
                fst = os.lstat(full_path)
            except FileNotFoundError:
                continue
            if is_reparse_or_symlink(fst) or not stat.S_ISREG(fst.st_mode):
                continue
            rel = full_path.relative_to(root_abs)
            if on_item is not None:
                on_item(rel)
            yield full_path, rel, fst


def _scan_redirected_resources_all(
    resources: Path,
    *,
    output_subdir: str = DEFAULT_OUTPUT_SUBDIR,
    families=None,
    on_item=None,
) -> dict[str, tuple[dict[str, InstalledBundle], dict[str, tuple[str, ...]]]]:
    """Single-pass walk of RedirectedResources classifying all requested families at once."""
    out_parts = tuple(validate_output_subdir(output_subdir).split("/"))
    target_families = tuple(families or FAMILIES.values())
    candidates: dict[str, dict[str, list[tuple[tuple[int, int, str], InstalledBundle]]]] = {
        f.name: {} for f in target_families
    }
    zero_byte_lists: dict[str, dict[str, list[str]]] = {f.name: {} for f in target_families}
    for full_path, relative, fst in iter_resource_bundles(resources, on_item=on_item):
        lower = full_path.name.lower()
        for family in target_families:
            sid = family.key(lower)
            if not sid:
                continue
            rel_posix = relative.as_posix()
            if fst.st_size == 0:
                zero_byte_lists[family.name].setdefault(sid, []).append(rel_posix)
            else:
                dir_parts = relative.parent.parts
                rank, origin = _classify_resource_path(dir_parts, out_parts)
                depth = len(dir_parts)
                entry = InstalledBundle(sid, origin, rel_posix, full_path, rank, depth)
                candidates[family.name].setdefault(sid, []).append(((rank, depth, rel_posix.casefold()), entry))
            break

    result: dict[str, tuple[dict[str, InstalledBundle], dict[str, tuple[str, ...]]]] = {}
    for family in target_families:
        installed: dict[str, InstalledBundle] = {}
        for sid, items in candidates[family.name].items():
            items.sort(key=lambda pair: pair[0])
            winner = items[0][1]
            dups = tuple(item[1].rel_path for item in items[1:])
            installed[sid] = (
                InstalledBundle(
                    story_id=winner.story_id,
                    origin=winner.origin,
                    rel_path=winner.rel_path,
                    abs_path=winner.abs_path,
                    priority_rank=winner.priority_rank,
                    depth=winner.depth,
                    duplicates=dups,
                )
                if dups
                else winner
            )
        zero_byte = {
            sid: tuple(sorted(paths, key=str.casefold))
            for sid, paths in zero_byte_lists[family.name].items()
        }
        result[family.name] = (installed, zero_byte)
    return result


def _scan_redirected_resources(
    resources: Path,
    *,
    output_subdir: str = DEFAULT_OUTPUT_SUBDIR,
    family=ADV,
    on_item=None,
) -> tuple[dict[str, InstalledBundle], dict[str, tuple[str, ...]]]:
    """Only canonical, nonempty files participate in Auto Story ownership."""
    return _scan_redirected_resources_all(
        resources, output_subdir=output_subdir, families=(family,), on_item=on_item
    )[family.name]


def is_path_within(child: Path | None, parent: Path | None) -> bool:
    """Return True when child resolves inside parent (cross-drive / OSError safe)."""
    if child is None or parent is None:
        return False
    try:
        return Path(child).resolve().is_relative_to(Path(parent).resolve())
    except (OSError, ValueError):
        return False


def _paths_overlap_resolved(path_a: Path, path_b: Path) -> bool:
    ra = path_a.resolve()
    rb = path_b.resolve()
    return ra.is_relative_to(rb) or rb.is_relative_to(ra)


def _resolve_config_path(explicit: Path | None) -> Path:
    if explicit is not None:
        return explicit
    env_cfg = (os.environ.get(_CONFIG_ENV_VAR) or "").strip()
    if env_cfg:
        return Path(env_cfg)
    return _REPO_ROOT / DEFAULT_CONFIG_FILENAME


def select_targets(text, manifest, family=ADV, new=(), *, quiet=False):
    """Expand only explicit selectors. An empty match must never mean all new."""
    selected = set()
    for part in re.split(r"[,\s]+", text.strip().lower()):
        if not part:
            continue
        if part == "new":
            selected.update(set(new) & manifest.keys())
            continue
        if part == "all":
            selected.update(manifest)
            continue
        if family is LIPSYNC and re.fullmatch(r"[a-z0-9]+_[0-9]+", part):
            selected.add(part)
            continue
        prefix = part.removeprefix("movie_") if family is MOVIE else part
        separator = r"-(?:movie_)?" if family is MOVIE else "-"
        interval = re.fullmatch(r"([0-9]+)" + separator + r"([0-9]+)", prefix)
        if interval and family is not LIPSYNC:
            lo, hi = interval.groups()
            width = 9 if family is MOVIE else 7
            if len(lo) != width or len(hi) != width or lo > hi:
                raise ValueError(f"invalid range: {part}")
            matches = {sid for sid in manifest if lo <= sid.removeprefix("movie_") <= hi}
        elif re.fullmatch(family.pattern, part):
            matches = {part}
        else:
            matches = {sid for sid in manifest if sid.startswith(part)
                       or (family is MOVIE and sid.removeprefix("movie_").startswith(prefix))}
        if not matches and not quiet:
            print(part, "not listed")
        selected.update(matches)
    return sorted(selected)


def manifest_rows(path, family=ADV):
    rows = {}
    saw_lipsync = False
    for line in _read(path).splitlines():
        fields = line.split(",")
        sid = family.key(fields[0][2:]) if fields[0].startswith("a/") else None
        if (not sid and family is LIPSYNC
                and re.fullmatch(r"a/lipsyncothers_lipsync_[a-z0-9]+_[0-9]+\.unity3d", fields[0])):
            saw_lipsync = True
        if sid:
            if len(fields) < 2 or not re.fullmatch("[0-9a-fA-F]{32}", fields[1]) or sid in rows:
                raise ValueError(f"invalid manifest entry {sid}")
            rows[sid] = fields[1].lower()
    if not rows and not saw_lipsync:
        raise ValueError(f"empty story manifest {path}")
    return rows


def _read_lock_owner(info_path: Path) -> str:
    try:
        if info_path.is_file() and info_path.stat().st_size <= 4096:
            data = json.loads(info_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                parts = []
                if data.get("pid"):
                    parts.append(f"PID {data['pid']}")
                if data.get("started_at"):
                    parts.append(f"since {data['started_at']}")
                if data.get("action"):
                    parts.append(str(data["action"]))
                if parts:
                    return " · ".join(parts)
    except (OSError, ValueError):
        pass
    return ""


def _win32_lock_fd(fd: int, *, unlock: bool = False) -> None:
    import ctypes
    import msvcrt

    class _OVERLAPPED(ctypes.Structure):
        _fields_ = [
            ("Internal", ctypes.c_void_p),
            ("InternalHigh", ctypes.c_void_p),
            ("Offset", ctypes.c_uint32),
            ("OffsetHigh", ctypes.c_uint32),
            ("hEvent", ctypes.c_void_p),
        ]

    handle = ctypes.c_void_p(msvcrt.get_osfhandle(fd))
    overlapped = _OVERLAPPED()
    k32 = ctypes.windll.kernel32
    if unlock:
        k32.UnlockFileEx.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(_OVERLAPPED)
        ]
        k32.UnlockFileEx.restype = ctypes.c_int
        k32.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(overlapped))
        return
    # LOCKFILE_FAIL_IMMEDIATELY (0x1) | LOCKFILE_EXCLUSIVE_LOCK (0x2) — zero 10s C-runtime sleep!
    k32.LockFileEx.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.POINTER(_OVERLAPPED),
    ]
    k32.LockFileEx.restype = ctypes.c_int
    ok = k32.LockFileEx(handle, 0x00000003, 0, 1, 0, ctypes.byref(overlapped))
    if not ok:
        err = ctypes.get_last_error() or k32.GetLastError()
        raise PermissionError(err, f"LockFileEx failed (WinError {err})")


@contextmanager
def lock(root, *, action: str = ""):
    if not _resilience.is_drive_mounted(root):
        raise StoryIOError(f"Work folder drive is offline: {root}")
    lock_path = assert_no_reparse_in_path(Path(root) / ".lock")
    info_path = Path(root) / ".lock.info"
    with lock_path.open("a+b") as stream:
        stream.seek(0)
        locked = False
        try:
            if os.name == "nt":
                _win32_lock_fd(stream.fileno(), unlock=False)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            locked = True
        except OSError as exc:
            owner = _read_lock_owner(info_path)
            detail = f" ({owner})" if owner else ""
            raise PermissionError(
                getattr(exc, "errno", 13),
                f"Work folder is locked by another Misora Story process{detail}. "
                "Close the other window or retry.",
            ) from exc
        try:
            try:
                import time as _time
                payload = json.dumps(
                    {"pid": os.getpid(), "started_at": _time.strftime("%H:%M:%S"), "action": action},
                    ensure_ascii=False,
                ).encode("utf-8")
                write_bytes_atomic(info_path, payload, overwrite=True)
            except (OSError, StoryError):
                pass
            yield
        finally:
            try:
                info_path.unlink(missing_ok=True)
            except OSError:
                pass
            if locked:
                if os.name == "nt":
                    try:
                        _win32_lock_fd(stream.fileno(), unlock=True)
                    except OSError:
                        pass
                else:
                    import fcntl
                    try:
                        fcntl.flock(stream, fcntl.LOCK_UN)
                    except OSError:
                        pass


def checked(path):
    return assert_no_reparse_in_path(path, must_exist=False)


def _read_kyouka_inventory(state_dir):
    path = checked(state_dir / "kyouka_inventory.json")
    if not path.exists():
        return {}
    if not path.is_file() or path.stat().st_size > story_kyouka.MAX_KYOUKA_STDOUT_BYTES:
        raise ValueError("Invalid Kyouka inventory file")
    data = story_kyouka._decode_strict_json(path.read_bytes())
    if not isinstance(data, dict):
        raise ValueError("Invalid Kyouka inventory payload")
    return data


def _load_kyouka_inventory(state_dir, cdn_root, family, *, data=None):
    """Treat the cache as local input. Never trust a stored path across CDN roots."""
    if data is None:
        data = _read_kyouka_inventory(state_dir)
    if not isinstance(data, dict):
        raise ValueError("Invalid Kyouka inventory payload")
    if data.get("cdn_root") != str(cdn_root.resolve()):
        return None, {}, {}
    version = data.get("truth_version")
    if (type(data.get("schema_version")) is not int or data["schema_version"] != 1
            or not isinstance(version, str) or not re.fullmatch("[0-9]+", version)
            or not isinstance(data.get("manifests"), list) or not isinstance(data.get("entries"), dict)):
        raise ValueError("Invalid Kyouka inventory header")
    if family.manifest not in data["manifests"]:
        return None, {}, {}
    rows = data["entries"].get(family.name)
    if not isinstance(rows, dict):
        raise ValueError("Invalid Kyouka inventory family")
    hashes, paths = {}, {}
    for sid, row in rows.items():
        if (not isinstance(row, dict) or row.get("manifest") != family.manifest
                or not isinstance(row.get("name"), str) or family.key(row["name"].lower()) != sid
                or not isinstance(row.get("raw_path"), str) or "bundle_path" not in row):
            raise ValueError(f"Invalid Kyouka inventory entry: {sid}")
        _, hashes[sid] = story_kyouka.bundle_metadata(row)
        rel = story_kyouka._validate_bundle_relpath(cdn_root, row["bundle_path"])
        if rel:
            paths[sid] = rel
    return version, hashes, paths


def _save_kyouka_inventory(state_dir, cdn_root, report, downloaded_paths):
    entries = {name: {} for name in FAMILIES}
    for item in report.entries:
        entries[item.family][item.sid] = {
            "name": item.name, "raw_path": item.raw_path, "manifest": item.manifest,
            "bundle_path": downloaded_paths.get((item.family, item.sid)),
            "size_bytes": item.size_bytes, "content_md5": item.content_md5,
        }
    data = {"schema_version": 1, "cdn_root": str(cdn_root.resolve()),
            "truth_version": report.truth_version, "manifests": report.manifests_matched,
            "entries": entries}
    payload = worker.encode(data)
    if len(payload) > story_kyouka.MAX_KYOUKA_STDOUT_BYTES:
        raise ValueError("Kyouka inventory exceeds 32 MiB")
    write_bytes_atomic(state_dir / "kyouka_inventory.json", payload, overwrite=True)


def _snapshot_path(state_dir, family):
    name = "inventory.json" if family is ADV else f"inventory-{family.name}.json"
    return checked(state_dir / name)


def _source_path(cdn, family, sid, paths):
    names = family.source_names(sid)
    if sid in paths:
        path = checked(cdn / paths[sid])
        if path.is_file():
            return path
    for name in names:
        path = checked(cdn / "a" / family.group / "assetbundle" / name)
        if path.is_file():
            return path
    return path


def _local_status(path, item):
    if not path.is_file():
        return "missing_local"
    size = path.stat().st_size
    if not size or (item.size_bytes is not None and size != item.size_bytes):
        return "outdated_local"
    if item.content_md5:
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "md5").hexdigest() != item.content_md5:
                return "outdated_local"
    return "up_to_date"


def _sync_ids(ids, families, entries):
    if ids is None:
        return None
    # Route mixed-family selectors without interpreting a movie range as an ADV range.
    tokens = (re.split(r"[,\s]+", ids.strip().lower()) if isinstance(ids, str)
              else [str(t).strip().lower() for t in ids])
    selected = set()
    for token in tokens:
        if not token:
            continue
        found = set()
        for family in families:
            if family is MOVIE and ADV in families and re.fullmatch(ADV.pattern, token):
                continue
            if "-" in token:
                if family is LIPSYNC:
                    continue
                first = token.partition("-")[0].removeprefix("movie_")
                if len(first) != (9 if family is MOVIE else 7):
                    continue
            matches = select_targets(token, entries[family.name], family, quiet=True)
            found.update(entries[family.name].keys() & set(matches))
        if not found:
            raise ValueError(f"No matching Kyouka bundle: {token}")
        selected.update(found)
    if not selected:
        raise ValueError("Empty Kyouka selection")
    return selected


def sync_cdn(lib, *, families=None, ids=None, version=None, check_only=False, update_master_db=False,
             missing_only=False, cancel_event=None, progress=None):
    """Inventory once. Callers hold the state lock for all mutating syncs."""
    if check_only and update_master_db:
        raise ValueError("--check-only cannot update the master DB")
    root = lib.paths.kyouka_root
    if not root:
        raise ValueError("Configure --kyouka-root or select Kyouka folder in Settings")
    cdn = checked(lib.paths.cdn_root)
    if cdn.exists() and not cdn.is_dir():
        raise ValueError("Expected a CDN directory")
    options = {"python_exe": lib.paths.kyouka_python, "timeout": lib.paths.kyouka_timeout_seconds}
    if update_master_db:
        with _progress.Spinner("Kyouka updating Master DB", timeout=options["timeout"], cancel_hint=True) as sp:
            db = story_kyouka.update_master_db(root, progress=sp.tick, **options)
        print("Kyouka Master DB", db.status, db.db_path)
        for warning in db.warnings:
            print("Kyouka:", warning)
    with _progress.Spinner("Kyouka fetching Story bundle inventory", timeout=options["timeout"], cancel_hint=True) as sp:
        report = story_kyouka.list_story_bundles(root, version=version, progress=sp.tick, **options)
    print("Kyouka", report.application_version, "TruthVersion", report.truth_version)
    for warning in report.warnings:
        print("Kyouka:", warning)
    families = tuple(families or (lib.family,))
    entries = {name: {} for name in FAMILIES}
    for item in report.entries:
        entries[item.family][item.sid] = item
    selected = set(ids) if missing_only else _sync_ids(ids, families, entries)
    paths, groups = {}, {}
    try:
        previous = _read_kyouka_inventory(lib.state)
    except (ValueError, StoryError, OSError):
        previous = {}
    baselines = {}
    installed_all = _scan_redirected_resources_all(lib.resources, families=families)
    for family in FAMILIES.values():
        if family.manifest not in report.manifests_matched:
            if family in families:
                raise ValueError(f"Missing Kyouka manifest: {family.manifest}")
            continue
        try:
            old_version, old_hashes, cached = _load_kyouka_inventory(lib.state, cdn, family, data=previous)
        except (ValueError, StoryError, KeyError, OSError):
            old_version, old_hashes, cached = None, {}, {}
        if missing_only and old_version and int(old_version) > int(report.truth_version):
            raise ValueError("Refusing to downgrade the cached Kyouka TruthVersion")
        if old_version and int(old_version) < int(report.truth_version):
            baselines[family] = old_hashes
        rows = entries[family.name]
        for sid, rel in cached.items():
            if sid in rows and old_hashes[sid] == rows[sid].content_md5:
                paths[family.name, sid] = rel
        if family not in families:
            continue
        installed, _ = installed_all[family.name]
        counts = Counter()
        from .repair_state import exclusions
        reserved = exclusions(lib, family, report.truth_version,
                              {k: v.content_md5 for k, v in rows.items()}, installed)
        check_rows = [(sid, item) for sid, item in rows.items()
                      if sid not in reserved and (selected is None or sid in selected)]
        cpu_workers = _parallel.default_cpu_workers(getattr(lib.paths, "workers", 0))
        with _progress.ProgressBar(len(check_rows), f"Checking local {family.name} CDN files") as bar:
            def _check_one(pair, *, _family=family, _cached=cached, _installed=installed):
                sid, item = pair
                if sid in _installed and selected is None:
                    return sid, item, "already_installed", None
                path = _source_path(cdn, _family, sid, _cached)
                return sid, item, _local_status(path, item), path

            try:
                checked_rows = _parallel.parallel_map(
                    check_rows,
                    _check_one,
                    max_workers=min(8, cpu_workers),
                    on_progress=lambda _n, _t, pair: bar.advance(1, detail=pair[0]),
                    cancel_event=cancel_event,
                    thread_name_prefix="misora-cdn-check",
                )
            except KeyboardInterrupt:
                return 1
            for sid, item, status, path in checked_rows:
                if sid in installed:
                    counts["already_installed"] += 1
                    if selected is None:
                        continue
                if sid not in installed:
                    counts[status] += 1
                if status == "up_to_date":
                    paths[family.name, sid] = path.relative_to(cdn).as_posix()
                elif not missing_only or status == "missing_local":
                    paths.pop((family.name, sid), None)
                    groups.setdefault(item.manifest, {})[item.name] = item
        print(family.name, *(f"{key}={counts[key]}" for key in
                             ("already_installed", "up_to_date", "missing_local", "outdated_local")))
    if check_only:
        return 0
    ensure_safe_directory(cdn)
    failed = False
    chunk_size = story_kyouka.DEFAULT_SYNC_CHUNK_SIZE
    chunk_list = [(manifest, group, names) for manifest, group in groups.items()
                  for names in story_kyouka._bundle_chunks(group, max_chunk=chunk_size)]
    total_to_sync = sum(len(names) for _, _, names in chunk_list)
    cpu_workers = _parallel.default_cpu_workers(getattr(lib.paths, "workers", 0))
    use_proc_pool = total_to_sync >= _parallel.DEFAULT_PROCESS_THRESHOLD and cpu_workers > 1
    bg_pool = None
    if total_to_sync > 0:
        from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
        if use_proc_pool:
            try:
                bg_pool = ProcessPoolExecutor(max_workers=cpu_workers)
            except (OSError, PermissionError, RuntimeError):
                bg_pool = ThreadPoolExecutor(max_workers=min(cpu_workers, max(1, total_to_sync)),
                                             thread_name_prefix="misora-sync-parse")
        else:
            bg_pool = ThreadPoolExecutor(max_workers=min(cpu_workers, max(1, total_to_sync)),
                                         thread_name_prefix="misora-sync-parse")
    pending_futures: list[Any] = []
    lipsync_updates: dict[str, dict[str, Any]] = {}
    parse_updates: dict[str, dict[str, Any]] = {}

    def _consume_parsed(res: dict[str, Any]) -> None:
        nonlocal failed
        if not res.get("ok"):
            print(res.get("name") or res.get("sid"), res.get("error") or "raw bundle verification failed")
            failed = True
            return
        paths[res["family"], res["sid"]] = res["bundle_path"]
        if "lipsync_cache" in res:
            lipsync_updates[res["sid"]] = res["lipsync_cache"]
        if "parse_cache" in res:
            parse_updates[f"{res['family']}:{res['sid']}"] = res["parse_cache"]

    aborted_sync = False
    try:
        for idx, (manifest, requested, names) in enumerate(chunk_list, 1):
            if cancel_event and cancel_event.is_set():
                aborted_sync = True
                return 1
            label = f"Kyouka sync [{idx}/{len(chunk_list)}] {manifest} ({len(names)} bundles, TV {report.truth_version})"
            if progress:
                progress(f"Kyouka {manifest} · {len(names)} bundles · TruthVersion {report.truth_version}")
            with _progress.Spinner(label, timeout=options["timeout"], cancel_hint=True) as sp:
                result = story_kyouka.sync_story_bundles(
                    root, cdn, truth_version=report.truth_version, manifest_name=manifest,
                    bundle_names=names, progress=sp.tick, **options,
                )
            for warning in result.warnings:
                print("Kyouka:", warning)
            if not result.complete or result.status != "ok":
                print("Kyouka:", result.error_message or result.status)
                failed = True
            # Immediately submit freshly downloaded chunk to Multi-CPU parser while Kyouka fetches next chunk.
            submitted = 0
            for row in result.results:
                item = requested[row.name]
                if (row.error_message or not row.bundle_path or row.integrity_passed is False
                        or row.download_status not in ("downloaded", "reused_cache", "skipped")
                        or row.conversion_status != "disabled" or row.raw_path != item.raw_path
                        or row.size_bytes != item.size_bytes or row.content_md5 != item.content_md5):
                    print(row.name, row.error_message or "raw bundle verification failed")
                    failed = True
                    continue
                task = (item.family, item.sid, row.name, str(cdn), row.bundle_path,
                        row.size_bytes, row.content_md5)
                if bg_pool is not None:
                    pending_futures.append(
                        bg_pool.submit(_parallel.verify_and_parse_synced_bundle_worker, task)
                    )
                    submitted += 1
                else:
                    _consume_parsed(_parallel.verify_and_parse_synced_bundle_worker(task))
            # Non-blocking harvest of any completed background parse futures from earlier chunks.
            still_pending = []
            for fut in pending_futures:
                if fut.done():
                    _consume_parsed(fut.result())
                else:
                    still_pending.append(fut)
            pending_futures = still_pending
            if submitted and idx < len(chunk_list):
                print(f"  Chunk {idx}/{len(chunk_list)}: {submitted} bundle(s) parsing in background "
                      f"on {cpu_workers} CPUs while downloading next batch...")

        if pending_futures:
            from concurrent.futures import as_completed
            with _progress.ProgressBar(len(pending_futures),
                                       f"Finalizing background parse ({cpu_workers} CPUs)") as pbar:
                for fut in as_completed(pending_futures):
                    if cancel_event and cancel_event.is_set():
                        aborted_sync = True
                        return 1
                    res = fut.result()
                    pbar.advance(1, detail=res.get("sid", ""))
                    _consume_parsed(res)
    except KeyboardInterrupt:
        aborted_sync = True
        raise
    finally:
        if bg_pool is not None:
            bg_pool.shutdown(wait=not aborted_sync, cancel_futures=aborted_sync)

    # Persist pipelined LipSync inspection and ADV/Movie pre-parse caches atomically.
    if lipsync_updates:
        try:
            cache_path = checked(lib.state / "lipsync_inspect_cache.json")
            existing = {}
            if cache_path.exists():
                raw_c = worker.read(cache_path)
                if isinstance(raw_c, dict) and isinstance(raw_c.get("entries"), dict):
                    existing = dict(raw_c["entries"])
            existing.update(lipsync_updates)
            ensure_safe_directory(lib.state)
            worker.save(cache_path, {"schema_version": 1, "entries": existing})
        except (OSError, ValueError, StoryError):
            pass
    if parse_updates:
        try:
            pcache_path = checked(lib.state / "bundle_parse_cache.json")
            existing_p = {}
            if pcache_path.exists():
                raw_p = worker.read(pcache_path)
                if isinstance(raw_p, dict) and isinstance(raw_p.get("entries"), dict):
                    existing_p = dict(raw_p["entries"])
            existing_p.update(parse_updates)
            ensure_safe_directory(lib.state)
            worker.save(pcache_path, {"schema_version": 1, "entries": existing_p})
        except (OSError, ValueError, StoryError):
            pass
    # A cache-only CDN has no previous on-disk manifest. Preserve its first
    # discovery baseline before replacing the only copy on a later sync.
    for family, hashes in baselines.items():
        if _has_disk_manifest(cdn, family):
            continue
        snapshot = _snapshot_path(lib.state, family)
        if not snapshot.exists():
            sources = cdn / "a" / family.group / "assetbundle"
            worker.save(snapshot, {"cdn": str(sources.resolve()), "entries": hashes,
                                   "new": [], "changed": []})
    _save_kyouka_inventory(lib.state, cdn, report, paths)
    return int(failed)


def _workflow_module():
    """Resolve the live facade, including story.bat's python -m entry point."""
    main = sys.modules.get("__main__")
    if getattr(getattr(main, "__spec__", None), "name", None) == f"{__package__}.story_workflow":
        return main
    from . import story_workflow
    return story_workflow
