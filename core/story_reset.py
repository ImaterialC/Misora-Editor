"""Read-only Story reset plans and locked execution. Never follow job-supplied paths."""
from __future__ import annotations

import hashlib
import os
from contextlib import nullcontext
import re
import stat
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from . import story_apply, story_parallel as _parallel, story_progress as _progress, story_web
from .story_config import (
    DEFAULT_CONFIG_FILENAME, DEFAULT_OUTPUT_SUBDIR, IGNORED_RESOURCE_DIRS, WorkflowPaths,
    _REPO_ROOT, _RESOURCES, checked, lock,
)
from .story_dispatch import RUN, read_record
from .story_family import FAMILIES, family_for
from .story_files import (
    StoryError, StoryValidationError, assert_no_reparse_in_path, ensure_safe_directory,
    is_reparse_or_symlink, validate_safe_relative_path,
)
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
    hashed: bool = True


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

    remote_head_sha: str | None = None
    remote_run_trees: tuple[tuple[str, str], ...] = ()
    include_remote: bool = True
    endpoint_digest: str = ""
    roots: tuple[Path | None, ...] = ()
    disputed: int = 0

    @property
    def bundles(self) -> tuple[Path, ...]:
        return (tuple(r.destination.path for r in self.receipts if r.destination is not None)
                + tuple(item.path for item in self.remaining if not item.directory))

    @property
    def paths(self) -> tuple[Path, ...]:
        """Exact deletion order, excluding journal updates and the persistent lock."""
        return (tuple(r.destination.path for r in self.receipts if r.destination is not None)
                + tuple(item.path for item in (*self.remaining, *self.work)))

    @property
    def directory_count(self) -> int:
        return sum(item.directory for item in (*self.remaining, *self.work))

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
    if cdn := os.environ.get("MISORA_CDN_ROOT"):
        protected.append(Path(cdn).expanduser())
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
    return work, output, tuple(p.resolve() if p else None for p in (work, output, paths.translation_root, config_path, *protected))


def _entry(path: Path, *, strict_hash: bool = True, verify_ancestors: bool = True) -> _Entry:
    validate_safe_relative_path(path.name)
    if verify_ancestors:
        info = assert_no_reparse_in_path(path, must_exist=True).lstat()
    else:
        info = os.lstat(path)
        if is_reparse_or_symlink(info):
            raise StoryValidationError(f"Symlink or reparse point rejected at '{path}'.")
    directory = stat.S_ISDIR(info.st_mode)
    if not directory and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
        raise ValueError(f"Unsafe reset target: {path}")
    # Directory timestamps change as we unlink their children.
    identity = (info.st_dev, info.st_ino)
    hashed = False
    if not directory:
        if strict_hash:
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").digest()
            identity += (info.st_size, info.st_mtime_ns, int.from_bytes(digest, "big"))
            hashed = True
        else:
            identity += (info.st_size, info.st_mtime_ns)
    return _Entry(path, directory, identity, hashed=hashed)


def _children(path):
    try:
        checked(path).stat()
    except FileNotFoundError:
        return ()
    return sorted(path.iterdir())


def _tree(
    path,
    *,
    bundles=False,
    directory=None,
    warnings=None,
    strict_hash: bool = True,
    verify_root: bool = True,
    progress_cb=None,
):
    """Postorder enumeration. No recursive delete can absorb an unreviewed addition."""
    item = _entry(path, strict_hash=strict_hash, verify_ancestors=verify_root)
    if directory is not None and item.directory != directory:
        if warnings is not None:
            warnings.append(f"Skipping unrelated entry of unexpected type: {path}")
            return
        raise ValueError(f"Unexpected reset target type: {path}")
    if bundles and (path.name.startswith(".") or path.name.casefold() in IGNORED_RESOURCE_DIRS):
        return
    if item.directory:
        removable = True
        with os.scandir(path) as it:
            children = sorted((Path(e.path) for e in it), key=lambda p: p.name)
        for child in children:
            last = None
            for last in _tree(
                child,
                bundles=bundles,
                strict_hash=strict_hash,
                verify_root=False,
                progress_cb=progress_cb,
            ):
                yield last
            if last is None or last.path != child:
                removable = False
        if bundles and directory is None and removable:
            if progress_cb is not None:
                progress_cb(1)
            yield item
    if bundles:
        if not item.directory and path.suffix.lower() == ".unity3d":
            if progress_cb is not None:
                progress_cb(1)
            yield item
    elif path.name.casefold() == DEFAULT_CONFIG_FILENAME:
        raise ValueError(f"Protected file in job folder: {path}")
    else:
        if progress_cb is not None:
            progress_cb(1)
        yield item


def active_runs(paths: WorkflowPaths, *, warnings=None) -> tuple[str, ...]:
    work, _, _ = _roots(paths, False, None)
    if not paths.translation_root:
        raise ValueError("Configure translation_root to identify active runs")
    runs = []
    for path in _children(work / ".local"):
        if path.suffix == ".json" and RUN.fullmatch(path.stem):
            try:
                record = read_record(work, path.stem, paths.translation_root / _RESOURCES)
            except (ValueError, OSError, StoryError, KeyError, TypeError) as exc:
                if warnings is not None:
                    warnings.append(f"Skipping unreadable run record {path.name}: {exc}")
                continue
            if record.get("version") == 4 and record.get("active") is True:
                runs.append(path.stem)
    return tuple(runs)


def _active_repair_runs_and_protected(work: Path, state: Path, resources: Path | None):
    """Inspect global_repair journals and duplicate receipts without failing on unreadable files."""
    from . import repair_duplicates, repair_state

    active_runs: set[str] = set()
    protected_journals: set[Path] = set()
    protected_dup_receipts: set[Path] = set()
    notes: list[str] = []
    repair_root = state / "global_repair"
    if repair_root.is_dir():
        for root_dir in sorted(repair_root.iterdir()):
            if not root_dir.is_dir():
                continue
            for path in sorted(root_dir.glob("*.json")):
                try:
                    data = repair_state.worker.read(checked(path))
                    phase = data.get("phase", "")
                    if phase in repair_state.ACTIVE_PHASES or phase in ("Installed", "Verified No Text") or data.get("backup"):
                        if phase != "Undone":
                            protected_journals.add(path.resolve())
                    if phase in repair_state.ACTIVE_PHASES:
                        run_id = (data.get("attempt") or {}).get("run")
                        if run_id:
                            active_runs.add(run_id)
                except Exception:
                    # Preserve unreadable journals on work reset rather than silently discarding backup metadata.
                    protected_journals.add(path.resolve())
                    notes.append(f"Preserving unreadable repair journal: {path.name}")
    dup_root = state / "duplicate_resolutions"
    if dup_root.is_dir():
        for path in sorted(dup_root.glob("*.json")):
            try:
                data = repair_duplicates.worker.read(checked(path))
                if data.get("phase") != "Undone":
                    protected_dup_receipts.add(path.resolve())
            except Exception:
                protected_dup_receipts.add(path.resolve())
                notes.append(f"Preserving unreadable duplicate receipt: {path.name}")
    return active_runs, protected_journals, protected_dup_receipts, notes


def _work_entries(
    work,
    runs,
    warnings,
    *,
    include_proven_ledger: bool = False,
    resources: Path | None = None,
    workers: int = 1,
    progress_cb=None,
):
    # None means all work. An empty selection must never widen to all work.
    state = work / ".local"
    caches = _ALL_CACHES if include_proven_ledger else _WORK_CACHES
    if runs is None:
        active_repair_runs, protected_journals, protected_dups, repair_notes = _active_repair_runs_and_protected(
            work, state, resources
        )
        # Collect independent top-level targets in deterministic order, then scan in parallel.
        # Throwaway caches/job directories use stat-only identity (no 3x multi-GB SHA-256 reads)
        # while active run JSON records keep strict SHA-256.
        tasks: list[tuple[Path, bool | None, bool, str]] = []
        for path in _children(work):
            if _SINGLE_ZIP.fullmatch(path.name):
                tasks.append((path, False, False, path.name))
            elif path.name in (*_RUN_FOLDERS, "inbox"):
                tasks.append((path, True, False, path.name))
            elif path.name == "RepairJobs":
                if not include_proven_ledger and active_repair_runs:
                    for child in _children(path):
                        stem = child.name.removesuffix(".results.zip").removesuffix(".zip")
                        if stem in active_repair_runs:
                            warnings.append(f"Preserving active RepairJobs artifact: {child.name}")
                            continue
                        tasks.append((child, None, False, f"RepairJobs/{child.name}"))
                else:
                    tasks.append((path, True, False, "RepairJobs"))
            elif any(re.fullmatch(f.pattern, path.name) for f in FAMILIES.values()):
                tasks.append((path, True, False, path.name))
        for path in _children(state):
            if RUN.fullmatch(path.name) or path.name in (
                "glossary_snapshots", "web_cache", "IntegrityReports", "repair_reviews",
            ):
                tasks.append((path, True, False, f".local/{path.name}"))
            elif path.name == "global_repair":
                if not include_proven_ledger:
                    if protected_journals:
                        warnings.append(
                            f"Preserving {len(protected_journals)} repair rollback journal(s) in .local/global_repair/ "
                            "(use Undo in Option 7 or Reset All to clear)."
                        )
                    for root_dir in _children(path):
                        if root_dir.is_dir():
                            for child in _children(root_dir):
                                if child.is_file() and child.resolve() not in protected_journals:
                                    tasks.append((child, False, False, ".local/global_repair"))
                else:
                    if protected_journals:
                        warnings.append(
                            f"Reset All will remove {len(protected_journals)} repair journal(s) in .local/global_repair/ "
                            "(backups in backup folder remain intact)."
                        )
                    tasks.append((path, True, False, ".local/global_repair"))
            elif path.name == "duplicate_resolutions":
                if not include_proven_ledger:
                    if protected_dups:
                        warnings.append(
                            f"Preserving {len(protected_dups)} active duplicate-resolution receipt(s) for Undo."
                        )
                    for child in _children(path):
                        if child.is_file() and child.resolve() not in protected_dups:
                            tasks.append((child, False, False, ".local/duplicate_resolutions"))
                else:
                    if protected_dups:
                        warnings.append(
                            f"Reset All will remove {len(protected_dups)} duplicate-resolution receipt(s) "
                            "(backups in backup folder remain intact)."
                        )
                    tasks.append((path, True, False, ".local/duplicate_resolutions"))
            elif path.name in caches:
                tasks.append((path, False, False, f".local/{path.name}"))
            elif path.suffix == ".json" and RUN.fullmatch(path.stem):
                tasks.append((path, False, True, f".local/{path.name}"))

        def _scan_task(spec: tuple[Path, bool | None, bool, str]) -> tuple[list[_Entry], list[str]]:
            target, is_dir, strict_h, label = spec
            local_warns: list[str] = []
            cb = (lambda n, lbl=label: progress_cb(n, lbl)) if progress_cb is not None else None
            entries = list(_tree(target, directory=is_dir, warnings=local_warns, strict_hash=strict_h, progress_cb=cb))
            return entries, local_warns

        if len(tasks) > 1 and workers > 1:
            scanned = _parallel.parallel_map(
                tasks, _scan_task, max_workers=min(len(tasks), workers), thread_name_prefix="misora-reset-scan"
            )
        else:
            scanned = [_scan_task(t) for t in tasks]

        for entries, local_warns in scanned:
            warnings.extend(local_warns)
            yield from entries
        warnings.extend(repair_notes)
        return
    for run in runs:
        for name in _RUN_FOLDERS:
            path = checked(work / name / run)
            if path.exists():
                cb = (lambda n, lbl=f"{name}/{run}": progress_cb(n, lbl)) if progress_cb is not None else None
                yield from _tree(path, directory=True, strict_hash=False, progress_cb=cb)
        # A partially applied queue can still own installed bundles. Keep its journals.
        journals = checked(state / run)
        if journals.is_dir() and not any(journals.iterdir()):
            yield _entry(journals, strict_hash=False)
        yield _entry(state / (run + ".json"), strict_hash=True)
    for path in _children(work):
        match = _SINGLE_ZIP.fullmatch(path.name)
        if match and match[1] in runs:
            yield from _tree(path, directory=False, strict_hash=False)
    # Remove stale latest_dashboard.html when active runs are deleted so deleted runs don't linger.
    latest_html = checked(work / "dashboards" / "latest_dashboard.html")
    if runs and latest_html.is_file():
        yield _entry(latest_html, strict_hash=False)


def _install_plan(work, output):
    bundles = {item.path: item for item in _tree(output, bundles=True, directory=True)} if output.exists() else {}
    receipts, warnings = [], []
    claimed = set()
    for folder in _children(work / ".local"):
        if not RUN.fullmatch(folder.name):
            continue
        run = folder.name
        record = checked(folder.with_suffix(".json"))
        if not checked(folder).is_dir():
            continue
        journals = _children(folder)
        if not any(p.suffix.lower() == ".json" for p in journals):
            continue
        saved = read_record(work, run, output.parent.parent) if record.exists() else None
        for journal in journals:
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
                 remote_url_override: str | None = None):
    if not include_remote or scope not in ("active", "all") or not paths.web_repo:
        return None, (), (), None, ()
    slug = paths.web_repo.strip()
    try:
        head, trees = story_web.inspect_remote_misora_runs(slug, state_dir=None, remote_url=remote_url_override)
    except (OSError, ValueError) as exc:
        return slug, (), (f"GitHub remote cleanup skipped ({exc}). Local reset can still proceed.",), None, ()
    selected = tuple(sorted(trees if scope == "all" else set(trees).intersection(runs)))
    return slug, selected, (), head, tuple(sorted(trees.items()))


def preview_reset(paths: WorkflowPaths, scope: str, run: str | None = None, *,
                  config_path: Path | None = None, show_progress: bool = False,
                  include_remote: bool = True,
                  remote_url_override: str | None = None) -> ResetPreview:
    """Plan without creating directories, taking a write lock or repairing receipts."""
    if scope not in SCOPES or run is not None and (scope != "active" or not RUN.fullmatch(run)):
        raise ValueError("Select a reset scope. --run requires active and a valid run ID")
    work, output, roots = _roots(paths, scope in ("installed", "all"), config_path)
    warnings = []
    runs = ()
    if scope == "active":
        runs = active_runs(paths, warnings=warnings)
        if run is not None:
            if run not in runs:
                raise ValueError(f"Not an active run: {run}")
            runs = (run,)
    spinner = (_progress.Spinner(f"Scanning reset targets ({scope})", auto_tick=True, cancel_hint=True)
               if show_progress else nullcontext())
    scan_workers = _parallel.default_cpu_workers(getattr(paths, "workers", 0))
    with spinner as sp:
        prog_lock = threading.Lock()
        prog_state = [0, 0.0]

        def _on_scan_progress(delta: int, label: str = "") -> None:
            if not show_progress or sp is None:
                return
            with prog_lock:
                prog_state[0] += delta
                now_t = time.monotonic()
                if prog_state[0] % 250 == 0 or (now_t - prog_state[1]) >= 0.15:
                    prog_state[1] = now_t
                    suffix = f" · {label}" if label else ""
                    sp.tick(f"{prog_state[0]:,} items{suffix}")

        receipts, remaining, disputes = _install_plan(work, output) if output else ((), (), ())
        entries = () if scope == "installed" else tuple(
            _work_entries(
                work,
                runs if scope == "active" else None,
                warnings,
                include_proven_ledger=scope == "all",
                resources=(paths.translation_root / _RESOURCES) if paths.translation_root else None,
                workers=scan_workers,
                progress_cb=_on_scan_progress if show_progress else None,
            )
        )
        slug, remote, notices, head, trees = _remote_plan(
            paths, scope, runs, include_remote=include_remote, remote_url_override=remote_url_override,
        )
    return ResetPreview(scope, run, runs, entries, receipts, remaining, (*warnings, *disputes),
                        remote_slug=slug, remote_runs=remote, remote_warnings=notices,
                        remote_head_sha=head, remote_run_trees=trees, include_remote=include_remote,
                        endpoint_digest=hashlib.sha256((remote_url_override or "").encode()).hexdigest(),
                        roots=roots, disputed=len(disputes))


def _unlink_verified(item: _Entry, expected: _Entry) -> None:
    """Verify non-symlink identity before unlinking; clear Windows read-only attribute if needed."""
    if _entry(item.path, strict_hash=expected.hashed, verify_ancestors=False) != expected:
        raise ValueError(f"Reset target changed: {item.path}")
    try:
        item.path.unlink()
    except PermissionError:
        os.chmod(item.path, stat.S_IWRITE | stat.S_IREAD)
        item.path.unlink()


def _rmdir_verified(item: _Entry, expected: _Entry) -> None:
    """Verify non-symlink directory identity before rmdir; clear read-only attribute if needed."""
    if _entry(item.path, strict_hash=False, verify_ancestors=False) != expected:
        raise ValueError(f"Reset target changed: {item.path}")
    try:
        item.path.rmdir()
    except PermissionError:
        os.chmod(item.path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
        item.path.rmdir()


def execute_reset(paths: WorkflowPaths, preview: ResetPreview, *,
                  config_path: Path | None = None, show_progress: bool = False,
                  remote_url_override: str | None = None) -> None:
    """Rebuild the confirmed plan under the workflow lock before the first deletion."""
    work, output, roots = _roots(paths, preview.scope in ("installed", "all"), config_path)
    if roots != preview.roots:
        raise ValueError("Reset targets changed. Preview again before deleting.")
    if preview.scope == "all" and preview.disputed:
        raise ValueError("Reset All stopped to preserve disputed files and their receipts")
    with lock(ensure_safe_directory(work / ".local"), action=f"reset:{preview.scope}"):
        plan = preview_reset(
            paths, preview.scope, preview.selected_run, config_path=config_path,
            show_progress=show_progress,
            include_remote=preview.include_remote, remote_url_override=remote_url_override,
        )
        if plan != preview:
            raise ValueError("Reset targets changed. Preview again before deleting.")
        remote_commit = None
        if preview.remote_runs:
            if not preview.remote_head_sha:
                raise ValueError("Missing reviewed remote head")
            remote_commit, removed = story_web.prune_remote_misora_runs(
                preview.remote_slug, runs=preview.remote_runs, all_runs=False,
                expected_head_sha=preview.remote_head_sha, state_dir=None, remote_url=remote_url_override,
            )
            if not remote_commit or removed != preview.remote_runs:
                raise ValueError("Remote cleanup not confirmed. Preview again before local reset.")
        updated: dict[Path, _Entry] = {}
        total_ops = len(plan.receipts) + len(plan.remaining) + len(plan.work)
        bar_ctx = _progress.ProgressBar(total_ops, f"Executing reset ({preview.scope})") if (show_progress and total_ops) else None
        bar = bar_ctx.__enter__() if bar_ctx else None
        try:
            for receipt in plan.receipts:
                journal = receipt.journal.path
                if bar:
                    bar.advance(1, detail=f"undo {journal.stem}")
                dest = checked(output / family_for(journal.stem).filename(journal.stem))
                current = _entry(dest, strict_hash=True) if dest.exists() else None
                if _entry(journal, strict_hash=True) != receipt.journal or current != receipt.destination:
                    raise ValueError(f"Receipt or bundle changed: {journal}")
                story_apply.undo(journal.stem, output, journal, expected_run=journal.parent.name,
                                 expected_source_sha=receipt.source_sha)
                # Undo replaces its own journal atomically before a full work wipe.
                updated[journal] = _entry(journal, strict_hash=True)
            for item in plan.remaining:
                if bar:
                    bar.advance(1, detail=item.path.name)
                expected = updated.get(item.path, item)
                if item.directory:
                    _rmdir_verified(item, expected)
                else:
                    _unlink_verified(item, expected)
            work_files = [item for item in plan.work if not item.directory]
            work_dirs = [item for item in plan.work if item.directory]
            del_workers = min(16, _parallel.default_cpu_workers(getattr(paths, "workers", 0)))
            if len(work_files) > 32 and del_workers > 1:
                def _del_file(item: _Entry) -> None:
                    _unlink_verified(item, updated.get(item.path, item))

                _parallel.parallel_map(
                    work_files,
                    _del_file,
                    max_workers=del_workers,
                    on_progress=(lambda _n, _t, it: bar.advance(1, detail=it.path.name)) if bar else None,
                    thread_name_prefix="misora-reset-del",
                )
            else:
                for item in work_files:
                    if bar:
                        bar.advance(1, detail=item.path.name)
                    _unlink_verified(item, updated.get(item.path, item))
            for item in work_dirs:
                if bar:
                    bar.advance(1, detail=item.path.name)
                _rmdir_verified(item, updated.get(item.path, item))
            if preview.scope == "all" and config_path is not None:
                from .story_config import load_misora_config, save_workflow_config
                wf_cfg = load_misora_config(checked(config_path)).get("story_workflow", {})
                if wf_cfg.get("verified_no_text"):
                    save_workflow_config(checked(config_path), {"verified_no_text": {}})
        except (Exception, KeyboardInterrupt) as exc:
            if remote_commit:
                exc.add_note(f"Remote cleanup committed at {remote_commit}. Preview local reset again.")
            raise
        finally:
            if bar_ctx:
                bar_ctx.__exit__(None, None, None)
