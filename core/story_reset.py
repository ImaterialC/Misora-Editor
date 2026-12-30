"""Read-only Story reset plans and locked execution. Never follow job-supplied paths."""
from __future__ import annotations

import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from . import story_apply, story_progress as _progress, story_web
from .story_config import (
    DEFAULT_CONFIG_FILENAME, DEFAULT_OUTPUT_SUBDIR, IGNORED_RESOURCE_DIRS, WorkflowPaths,
    _REPO_ROOT, _RESOURCES, checked, lock,
)
from .story_dispatch import RUN, read_record
from .story_family import FAMILIES, family_for
from .story_files import StoryError, assert_no_reparse_in_path, ensure_safe_directory, validate_safe_relative_path
from .story_holds import LEDGER

SCOPES = ("active", "work", "installed", "all")
_RUN_FOLDERS = ("exchange", "zips", "jobs", "dashboards")
# Preserve cdn_non_translatable.json during scope="work" (only wipe on scope="all" Reset All).
_WORK_CACHES = {"inventory.json", "inventory-lipsync.json", "inventory-movie.json",
                "kyouka_inventory.json", "isolation.json", "translation_inspection_ledger.json",
                "lipsync_inspect_cache.json"}
_ALL_CACHES = _WORK_CACHES | {LEDGER}
_SINGLE_ZIP = re.compile(rf"({RUN.pattern})-[0-9a-f]{{6}}\.zip", re.ASCII)


@dataclass(frozen=True)
class _Entry:
    path: Path
    directory: bool
    identity: tuple[int, ...]


@dataclass(frozen=True)
class _Undo:
    journal: _Entry
    source_sha: str | None
    destination: _Entry | None


@dataclass(frozen=True)
class ResetPreview:
    scope: str
    selected_run: str | None
    runs: tuple[str, ...]
    work: tuple[_Entry, ...]
    receipts: tuple[_Undo, ...]
    remaining: tuple[_Entry, ...]
    warnings: tuple[str, ...]
    remote_slug: str | None = None
    remote_runs: tuple[str, ...] = ()
    remote_warnings: tuple[str, ...] = ()

    @property
    def bundles(self) -> tuple[Path, ...]:
        return (tuple(r.destination.path for r in self.receipts if r.destination is not None)
                + tuple(item.path for item in self.remaining))

    @property
    def paths(self) -> tuple[Path, ...]:
        """Exact deletion order, excluding journal updates and the persistent lock."""
        return self.bundles + tuple(item.path for item in self.work)

    @property
    def directory_count(self) -> int:
        return sum(item.directory for item in self.work)

    @property
    def file_count(self) -> int:
        return len(self.paths) - self.directory_count


def _root(path: Path | None, label: str) -> Path:
    if not path or not path.is_absolute() or path == path.parent:
        raise ValueError(f"Unsafe or missing {label}: {path}")
    validate_safe_relative_path(path.relative_to(path.anchor).as_posix(), field_name=label)
    root = checked(path).resolve()
    if Path.home().resolve().is_relative_to(root) or _REPO_ROOT.is_relative_to(root):
        raise ValueError(f"Refusing {label} at home, repository or drive root: {root}")
    return root


def _roots(paths, installed, config_path):
    work = _root(paths.work_dir, "work_dir")
    output = None
    if installed:
        if paths.output_subdir != DEFAULT_OUTPUT_SUBDIR:
            raise ValueError("Reset only supports Auto/Misora")
        resources = _root(paths.translation_root, "translation_root") / _RESOURCES
        output = checked(resources / DEFAULT_OUTPUT_SUBDIR)
        if not resources.is_dir():
            raise ValueError("Configure translation_root with RedirectedResources first")
    protected = [paths.cdn_root, paths.master_db, paths.manifest, paths.attribution,
                 paths.web_repo_dir, paths.kyouka_root, _REPO_ROOT / DEFAULT_CONFIG_FILENAME,
                 _REPO_ROOT / "assets", _REPO_ROOT / "docs", _REPO_ROOT / ".git"]
    if config_path is not None and config_path.resolve() != work / DEFAULT_CONFIG_FILENAME:
        protected.append(config_path)
    if os.name == "nt":
        protected.append(Path(r"D:\CDN"))
    for target in (work, output):
        if target is None:
            continue
        for path in protected + ([paths.translation_root] if target == work else []):
            if path is not None:
                other = path.resolve()
                if target.is_relative_to(other) or other.is_relative_to(target):
                    raise ValueError(f"Reset target {target} overlaps protected path {other}")
    if any(part.casefold() in ("redirectedresources", "glossary") for part in work.parts):
        raise ValueError("work_dir cannot be inside RedirectedResources or a glossary")
    checked(work / ".local" / ".lock")
    return work, output


def _entry(path: Path) -> _Entry:
    validate_safe_relative_path(path.name)
    info = assert_no_reparse_in_path(path, must_exist=True).lstat()
    directory = stat.S_ISDIR(info.st_mode)
    if not directory and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
        raise ValueError(f"Unsafe reset target: {path}")
    # Directory timestamps change as we unlink their children.
    identity = (info.st_dev, info.st_ino)
    if not directory:
        identity += (info.st_size, info.st_mtime_ns)
    return _Entry(path, directory, identity)


def _children(path):
    return sorted(path.iterdir()) if checked(path).exists() else ()


def _tree(path, *, bundles=False, directory=None):
    """Postorder enumeration. No recursive delete can absorb an unreviewed addition."""
    item = _entry(path)
    if directory is not None and item.directory != directory:
        raise ValueError(f"Unexpected reset target type: {path}")
    if item.directory:
        if bundles and (path.name.startswith(".") or path.name.casefold() in IGNORED_RESOURCE_DIRS):
            return
        for child in sorted(path.iterdir()):
            yield from _tree(child, bundles=bundles)
    if bundles:
        if not item.directory and path.suffix.lower() == ".unity3d":
            yield item
    elif path.name.casefold() == DEFAULT_CONFIG_FILENAME:
        raise ValueError(f"Protected file in job folder: {path}")
    else:
        yield item


def active_runs(paths: WorkflowPaths) -> tuple[str, ...]:
    work, _ = _roots(paths, False, None)
    if not paths.translation_root:
        raise ValueError("Configure translation_root to identify active runs")
    runs = []
    for path in _children(work / ".local"):
        if path.suffix == ".json" and RUN.fullmatch(path.stem):
            try:
                record = read_record(work, path.stem, paths.translation_root / _RESOURCES)
            except (ValueError, OSError, StoryError, KeyError, TypeError) as exc:
                print(f"Warning: Skipping unreadable run record {path.name}: {exc}")
                continue
            if record.get("version") == 4 and record.get("active") is True:
                runs.append(path.stem)
    return tuple(runs)


def _work_entries(work, runs, *, include_proven_ledger: bool = False):
    # None means all work. An empty selection must never widen to all work.
    state = work / ".local"
    caches = _ALL_CACHES if include_proven_ledger else _WORK_CACHES
    if runs is None:
        for path in _children(work):
            if _SINGLE_ZIP.fullmatch(path.name):
                yield from _tree(path, directory=False)
            elif path.name in (*_RUN_FOLDERS, "inbox"):
                yield from _tree(path, directory=True)
            elif any(re.fullmatch(f.pattern, path.name) for f in FAMILIES.values()) and checked(path).is_dir():
                yield from _tree(path, directory=True)
        for path in _children(state):
            if RUN.fullmatch(path.name) or path.name in ("glossary_snapshots", "web_cache"):
                yield from _tree(path, directory=True)
            elif path.name in caches or (path.suffix == ".json" and RUN.fullmatch(path.stem)):
                yield from _tree(path, directory=False)
        return
    for run in runs:
        for name in _RUN_FOLDERS:
            path = checked(work / name / run)
            if path.exists():
                yield from _tree(path, directory=True)
        # A partially applied queue can still own installed bundles. Keep its journals.
        journals = checked(state / run)
        if journals.is_dir() and not any(journals.iterdir()):
            yield _entry(journals)
        yield _entry(state / (run + ".json"))
    for path in _children(work):
        match = _SINGLE_ZIP.fullmatch(path.name)
        if match and match[1] in runs:
            yield from _tree(path, directory=False)
    # Remove stale latest_dashboard.html when active runs are deleted so deleted runs don't linger.
    latest_html = checked(work / "dashboards" / "latest_dashboard.html")
    if runs and latest_html.is_file():
        yield _entry(latest_html)


def _install_plan(work, output):
    bundles = {item.path: item for item in _tree(output, bundles=True, directory=True)} if output.exists() else {}
    receipts, warnings = [], []
    claimed = set()
    for folder in _children(work / ".local"):
        if not RUN.fullmatch(folder.name):
            continue
        run = folder.name
        record = checked(folder.with_suffix(".json"))
        saved = read_record(work, run, output.parent.parent) if record.exists() else None
        for journal in _children(folder):
            if journal.suffix.lower() != ".json":
                continue
            evidence = _entry(journal)
            sid = journal.stem
            family = family_for(sid)
            source_sha = None
            if saved is not None:
                bindings = saved.get("bindings")
                if (saved.get("family", "adv") != family.name
                        or not isinstance(bindings, dict) or sid not in bindings):
                    raise ValueError(f"Receipt does not belong to run: {journal}")
                binding = bindings[sid]
                if isinstance(binding, dict):
                    source_sha = binding.get("sha")
            status, dest, reason = story_apply.inspect_receipt(
                sid, output, journal, expected_run=run, expected_source_sha=source_sha)
            if dest != output / family.filename(sid):
                raise ValueError(f"Unsafe receipt {journal}: {reason}")
            if status == "undone":
                continue
            if dest in claimed:
                raise ValueError(f"Multiple live receipts for {dest}")
            claimed.add(dest)
            item = bundles.pop(dest, None)
            if status == "conflict_blocked":
                if dest.exists():
                    warnings.append(f"Preserving {dest} (possibly manually edited): {reason}")
                continue
            if status == "recoverable_clear":
                receipts.append(_Undo(evidence, source_sha, None))
            elif status in ("installed", "recoverable_promote", "recoverable_undo") and item:
                receipts.append(_Undo(evidence, source_sha, item))
            else:
                raise ValueError(f"Receipt or output changed during preview: {journal}")
    return tuple(receipts), tuple(bundles.values()), tuple(warnings)


def _remote_plan(paths: WorkflowPaths, scope: str, runs: tuple[str, ...], *,
                 include_remote: bool = True,
                 remote_url_override: str | None = None) -> tuple[str | None, tuple[str, ...], tuple[str, ...]]:
    if not include_remote or scope not in ("active", "all") or not paths.web_repo:
        return None, (), ()
    slug = paths.web_repo.strip()
    try:
        existing = story_web.list_remote_misora_runs(slug, state_dir=None, remote_url=remote_url_override)
    except (OSError, ValueError) as exc:
        return slug, (), (f"GitHub remote cleanup skipped ({exc}). Local reset can still proceed.",)
    if scope == "all":
        return slug, existing, ()
    matched = tuple(sorted(set(existing) & set(runs)))
    return slug, matched, ()


def preview_reset(paths: WorkflowPaths, scope: str, run: str | None = None, *,
                  config_path: Path | None = None, show_progress: bool = False,
                  include_remote: bool = True,
                  remote_url_override: str | None = None) -> ResetPreview:
    """Plan without creating directories, taking a write lock or repairing receipts."""
    if scope not in SCOPES or run is not None and (scope != "active" or not RUN.fullmatch(run)):
        raise ValueError("Select a reset scope. --run requires active and a valid run ID")
    work, output = _roots(paths, scope in ("installed", "all"), config_path)
    runs = ()
    if scope == "active":
        runs = active_runs(paths)
        if run is not None:
            if run not in runs:
                raise ValueError(f"Not an active run: {run}")
            runs = (run,)
    if show_progress:
        with _progress.Spinner(f"Scanning reset targets ({scope})", auto_tick=True, cancel_hint=True):
            receipts, remaining, warnings = _install_plan(work, output) if output else ((), (), ())
            entries = () if scope == "installed" else tuple(
                _work_entries(work, runs if scope == "active" else None, include_proven_ledger=scope == "all")
            )
            remote_slug, remote_runs, remote_warnings = _remote_plan(
                paths, scope, runs, include_remote=include_remote, remote_url_override=remote_url_override,
            )
    else:
        receipts, remaining, warnings = _install_plan(work, output) if output else ((), (), ())
        entries = () if scope == "installed" else tuple(
            _work_entries(work, runs if scope == "active" else None, include_proven_ledger=scope == "all")
        )
        remote_slug, remote_runs, remote_warnings = _remote_plan(
            paths, scope, runs, include_remote=include_remote, remote_url_override=remote_url_override,
        )
    return ResetPreview(scope, run, runs, entries, receipts, remaining, warnings,
                        remote_slug=remote_slug, remote_runs=remote_runs, remote_warnings=remote_warnings)


def execute_reset(paths: WorkflowPaths, preview: ResetPreview, *,
                  config_path: Path | None = None, show_progress: bool = False,
                  remote_url_override: str | None = None) -> None:
    """Rebuild the confirmed plan under the workflow lock before the first deletion."""
    work, output = _roots(paths, preview.scope in ("installed", "all"), config_path)
    if preview.scope == "all" and preview.warnings:
        raise ValueError("Reset All stopped to preserve disputed files and their receipts")
    with lock(ensure_safe_directory(work / ".local"), action=f"reset:{preview.scope}"):
        plan = preview_reset(
            paths, preview.scope, preview.selected_run, config_path=config_path,
            include_remote=bool(preview.remote_runs), remote_url_override=remote_url_override,
        )
        if (plan.scope != preview.scope or plan.selected_run != preview.selected_run
                or plan.runs != preview.runs or plan.work != preview.work
                or plan.receipts != preview.receipts or plan.remaining != preview.remaining
                or plan.warnings != preview.warnings):
            raise ValueError("Reset targets changed. Preview again before deleting.")
        updated = {}
        total_ops = len(plan.receipts) + len(plan.remaining) + len(plan.work)
        bar_ctx = _progress.ProgressBar(total_ops, f"Executing reset ({preview.scope})") if (show_progress and total_ops) else None
        bar = bar_ctx.__enter__() if bar_ctx else None
        try:
            for receipt in plan.receipts:
                journal = receipt.journal.path
                if bar:
                    bar.advance(1, detail=f"undo {journal.stem}")
                dest = checked(output / family_for(journal.stem).filename(journal.stem))
                current = _entry(dest) if dest.exists() else None
                if _entry(journal) != receipt.journal or current != receipt.destination:
                    raise ValueError(f"Receipt or bundle changed: {journal}")
                story_apply.undo(journal.stem, output, journal, expected_run=journal.parent.name,
                                 expected_source_sha=receipt.source_sha)
                # Undo replaces its own journal atomically before a full work wipe.
                updated[journal] = _entry(journal)
            for item in (*plan.remaining, *plan.work):
                if bar:
                    bar.advance(1, detail=item.path.name)
                if _entry(item.path) != updated.get(item.path, item):
                    raise ValueError(f"Reset target changed: {item.path}")
                if item.directory:
                    item.path.rmdir()
                else:
                    item.path.unlink()
        finally:
            if bar_ctx:
                bar_ctx.__exit__(None, None, None)
        if preview.remote_slug and preview.remote_runs:
            story_web.prune_remote_misora_runs(
                preview.remote_slug,
                runs=preview.remote_runs,
                all_runs=(preview.scope == "all"),
                state_dir=None,
                remote_url=remote_url_override,
            )
