"""Local Story CLI v4 inventory and job lifecycle."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib
from collections import Counter
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from typing import Any

from . import story_apply, story_holds, story_kyouka, story_parallel as _parallel, story_progress as _progress, story_qc, story_reset
from . import story_dashboard as dashboard
from . import story_resilience as _resilience
from . import story_worker as worker
from .bundle_io import BundleIOError
from .glossary_v4 import Assignment, load, units
from .glossary_v4.catalog import export_snapshot_bundle, load_snapshot_bundle
from .glossary_v4.worker import MAX_STATE
from .lipsync_others import INSPECT_TRANSLATABLE, inspect_lipsync_bundle
from .story_family import ADV, FAMILIES, LIPSYNC, MOVIE
from .story_files import (
    StoryError,
    assert_no_reparse_in_path,
    ensure_safe_directory,
    is_reparse_or_symlink,
    validate_safe_relative_path,
    write_bytes_atomic,
)
from .story_packet import build, narrative_packet, opened, sources

# Keep the original import surface, including private CLI helpers used by callers.
from . import story_config as _config
from .story_config import (
    _REPO_ROOT, _RESOURCES, _WEB_REPO_SLUG, DEFAULT_CONFIG_FILENAME, DEFAULT_WORK_DIR_NAME,
    DEFAULT_OUTPUT_SUBDIR, DEFAULT_HYBRID_AGENT_TOKENS, DEFAULT_HYBRID_AGENT_SEGMENT_TOKENS,
    DEFAULT_HYBRID_BATCH_TOKENS, DEFAULT_ZIP_BATCH_TOKENS, DEFAULT_WEB_BATCH_TOKENS,
    DEFAULT_WEB_MAX_SLOTS, MIN_BATCH_TOKENS, MAX_BATCH_TOKENS,
    MIN_AGENT_BATCH_TOKENS, MAX_AGENT_BATCH_TOKENS, BATCH_OVERHEAD_TOKENS,
    _TOKEN_BUDGET_KEYS, IGNORED_RESOURCE_DIRS, STORY_WORKFLOW_ENV_VARS, _WORKFLOW_PATH_KEYS,
    _CONFIG_ENV_VAR, WorkflowPaths, validate_agent_batch_tokens, validate_batch_tokens,
    validate_output_subdir, normalize_workflow_config, load_misora_config, save_workflow_config,
    _is_translation_root, _is_cdn_root, _safe_child_dirs, _regular_db, discover_workflow_paths,
    resolve_workflow_paths, InstalledBundle, _latest_manifest, _has_disk_manifest, _read,
    _classify_resource_path, _raise_scan_error, _scan_redirected_resources,
    _scan_redirected_resources_all, _paths_overlap_resolved, _resolve_config_path,
    select_targets, manifest_rows, lock, checked, _read_kyouka_inventory, _load_kyouka_inventory,
    _save_kyouka_inventory, _snapshot_path, _source_path, _local_status, _sync_ids,
)
from . import story_dispatch as _dispatch
from .story_dispatch import (
    _MAX_ZIP_ENTRIES, RUN, LEGACY, _RECEIPT_ALERTS, PROMPT, AGENT, DIRECT, _web_prompt,
    _batch_prompts, FAMILY_LABEL, render_agents_md, _check_batch_size, _group_key, partition_episodes,
    estimate_episode_tokens, partition_episodes_by_tokens, partition_nested_hybrid,
    assert_whole_episode_partition, sync_collected_episodes, _dispatch_options, _validate_dispatch,
    _transport, read_record, _read_isolation_ledger, _save_isolation_ledger, record_isolation,
    resolve_isolation, open_isolations, _job_files, _write_job, _write_zip, _prune_backups,
    _publish_dispatch, _reply_name, _same_reply, _read_zip, _archive_return,
)
from . import story_web as _web
from .story_web import (
    _WEB_PREFIX, _GITHUB_HTTPS_REMOTE, _GITHUB_SSH_REMOTE, GitHubBoard, resolve_github_token,
    has_git_cli, preflight_git_board, detect_git_remote_slug, probe_github_auth,
    SHARD_MAX_EPISODES, SHARD_MAX_FILES,
    _git_process, _git_bytes, _git, _infer_web_repo, _validate_web_repo, _sync_web_repo,
    _publish_web, _fetch_web_refs, _web_entries, _web_blob, _web_preference,
)
from . import story_launcher as _interactive
from .story_launcher import (
    choose, _pick_path, _configure, _settings, _collect_now, _choose_dispatch, _start, _undo_latest,
    _browse, _show_runs, _menu, _ERRORS, _resolve, _launcher,
)


_UNSET = object()
_LIPSYNC_CACHE_FILE = "lipsync_inspect_cache.json"
_DEFAULT_OPENED = opened
_DEFAULT_BUILD = build
_DEFAULT_INSPECT_LIPSYNC = inspect_lipsync_bundle
_DEFAULT_APPLY_INSTALL = story_apply.install
_DEFAULT_APPLY_REBUILD = story_apply.rebuild


def _safe_dir_files(directory: Path) -> set[str] | None:
    """Verify directory once against reparse points and return regular child filenames via scandir."""
    try:
        verified = assert_no_reparse_in_path(directory, must_exist=False)
        if not verified.is_dir():
            return set()
        names: set[str] = set()
        with os.scandir(verified) as it:
            for entry in it:
                try:
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                if stat.S_ISREG(st.st_mode) and not is_reparse_or_symlink(st):
                    names.add(entry.name)
        return names
    except (OSError, StoryError):
        return None


def _fast_inspect_receipt(sid, output, journal, *, expected_run=None, expected_source_sha=None,
                          sha_cache=None):
    """Read-only receipt inspection with optional in-session stat-keyed SHA cache for menu scans."""
    if sha_cache is None:
        return story_apply.inspect_receipt(
            sid, output, journal, expected_run=expected_run, expected_source_sha=expected_source_sha,
        )
    try:
        assert_no_reparse_in_path(journal)
        try:
            os.lstat(journal)
        except FileNotFoundError:
            return "missing", None, ""
        receipt = worker.read(journal)
        dest = story_apply._receipt_destination(
            sid, output, receipt, expected_run, expected_source_sha,
        )
        if receipt["state"] == "installed":
            try:
                info = os.lstat(dest)
            except FileNotFoundError:
                return "conflict_blocked", dest, "ownership uncertain, missing or edited"
            if stat.S_ISREG(info.st_mode) and info.st_size > 0:
                key = (str(dest), info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
                cached_sha = sha_cache.get(key)
                if cached_sha is None:
                    cached_sha = worker.digest(dest.read_bytes())
                    sha_cache[key] = cached_sha
                if cached_sha == receipt["sha"].lower():
                    return "installed", dest, ""
                return "conflict_blocked", dest, "ownership uncertain, missing or edited"
    except (StoryError, OSError, ValueError):
        pass
    return story_apply.inspect_receipt(
        sid, output, journal, expected_run=expected_run, expected_source_sha=expected_source_sha,
    )


class Library:
    def __init__(self, paths, word_wrap, family=ADV, *, launch=False, interactive=False,
                 auto_insert_box: bool | None = None):
        self.interactive = interactive
        self.launch = launch
        self.paths = paths
        self.wrap = word_wrap
        self.auto_insert_box = (
            bool(getattr(paths, "auto_insert_box", False))
            if auto_insert_box is None else bool(auto_insert_box)
        )
        self.root = paths.work_dir.absolute()
        self.family = family
        self.sources = paths.cdn_root / "a" / family.group / "assetbundle"
        self.resources = paths.translation_root / _RESOURCES
        self.output = self.resources / DEFAULT_OUTPUT_SUBDIR
        self.glossary_path = paths.translation_root / "docs/glossary"
        self.protected = ((paths.cdn_root, "CDN"), (paths.translation_root, "TL"))
        for directory, label in self.protected:
            if _paths_overlap_resolved(self.root, directory):
                raise ValueError("work_dir overlaps " + label)
        if _REPO_ROOT.is_relative_to(self.root.resolve()):
            raise ValueError("invalid work_dir")
        self.state = checked(self.root / ".local")
        self.jobs = checked(self.root / "jobs")
        self.inventory = _snapshot_path(self.state, family)
        self.skipped = {}
        self.proven = set()
        self.bundle_paths = {}
        self.isolations = {}
        self.manifest_source = None
        self.manifest_updated_at = None
        self.scan_warnings = []
        self.corrupt_runs = {}

    def source(self, sid):
        return _source_path(self.paths.cdn_root, self.family, sid, self.bundle_paths)

    def sync_cdn(self, *, families=None, ids=None, version=None, check_only=False, update_master_db=False):
        """Inventory once. Callers hold the state lock for all mutating syncs."""
        return _config.sync_cdn(self, families=families, ids=ids, version=version,
                                check_only=check_only, update_master_db=update_master_db)

    def read_run(self, run):
        return read_record(self.root, run, self.resources)

    def _warn(self, scope: str, code: str, message: str, path: Path | None = None) -> None:
        self.scan_warnings.append(_resilience.ScanWarning(scope, code, message, path))

    def _load_lipsync_cache(self) -> dict:
        path = checked(self.state / _LIPSYNC_CACHE_FILE)
        try:
            if path.exists():
                data = worker.read(path)
                if (isinstance(data, dict) and data.get("schema_version") == 1
                        and isinstance(data.get("entries"), dict)):
                    return data["entries"]
        except (ValueError, OSError, StoryError):
            self._warn("lipsync_cache", "corrupt_cache", "Corrupt LipSync inspect cache rebuilt", path)
        return {}

    def _save_lipsync_cache(self, entries: dict) -> None:
        try:
            ensure_safe_directory(self.state)
            payload = {"schema_version": 1, "entries": entries}
            worker.save(checked(self.state / _LIPSYNC_CACHE_FILE), payload)
        except (ValueError, OSError, StoryError):
            pass

    def _save_glossary_snapshot(self) -> None:
        try:
            digest_hex, data = export_snapshot_bundle(self.glossary_path)
            folder = ensure_safe_directory(checked(self.state / "glossary_snapshots"))
            target = checked(folder / f"{digest_hex}.json")
            if not target.exists():
                write_bytes_atomic(target, data, overwrite=False)
        except (ValueError, OSError, StoryError):
            pass

    def _load_run_glossary(self, record, *, dispatch: bool = False):
        live = load(self.glossary_path)
        if dispatch and record["phase"] == "queued":
            return live
        wanted = record.get("glossary")
        if wanted == live.digest:
            return live
        if isinstance(wanted, str) and re.fullmatch("[0-9a-f]{64}", wanted):
            snap_path = checked(self.state / "glossary_snapshots" / f"{wanted}.json")
            if snap_path.is_file():
                bound = load_snapshot_bundle(snap_path, expected_digest=wanted)
                old_date = bound.rules.get("meta", {}).get("updated_at", "older")
                new_date = live.rules.get("meta", {}).get("updated_at", "newer")
                print(f"Note: Run {record['run']} using bound glossary snapshot ({old_date}); "
                      f"live glossary is {new_date}.")
                return bound
        raise ValueError(
            f"{record['run']}: unsent job or glossary changed "
            "(no bound snapshot found; cancel & re-queue on the updated glossary)"
        )

    def scan(self, *, inspect_ids=None, kyouka_data=_UNSET, pre_installed=None,
             sha_cache=None, show_progress: bool = False):
        self.scan_warnings = []
        self.corrupt_runs = {}
        cdn = self.paths.cdn_root
        path = self.paths.manifest
        try:
            version, hashes, paths = _load_kyouka_inventory(
                self.state, cdn, self.family,
                data=None if kyouka_data is _UNSET else kyouka_data,
            )
        except (ValueError, KeyError, StoryError, OSError) as exc:
            self._warn("kyouka_inventory", "corrupt_inventory", f"Invalid Kyouka inventory: {exc}")
            if not self.interactive:
                print("Invalid Kyouka inventory:", exc)
            version, hashes, paths = None, {}, {}
        if path is None:
            try:
                path = _latest_manifest(cdn, self.family)
            except (ValueError, OSError, StoryError):
                if version is None:
                    raise
        use_cache = (not self.paths.manifest and version is not None
                     and (path is None or int(version) >= int(path.parent.name)))
        if use_cache:
            self.manifest_version, self.manifest = version, hashes
            self.manifest_source = "kyouka_cache"
            try:
                inv_file = self.state / "kyouka_inventory.json"
                self.manifest_updated_at = inv_file.stat().st_mtime if inv_file.is_file() else None
            except OSError:
                self.manifest_updated_at = None
        else:
            self.manifest_version = path.parent.name
            self.manifest = manifest_rows(path, self.family)
            self.manifest_source = "pinned_manifest" if self.paths.manifest else "disk_manifest"
            try:
                self.manifest_updated_at = path.stat().st_mtime if path.is_file() else None
            except OSError:
                self.manifest_updated_at = None
        self.bundle_paths = {sid: rel for sid, rel in paths.items()
                             if sid in self.manifest and self.manifest[sid] == hashes[sid]}
        self.skipped.clear()
        try:
            self.proven = story_holds.proven_ids(self)
        except (ValueError, OSError, StoryError, KeyError, TypeError) as exc:
            self._warn("holds_ledger", "corrupt_holds", f"Unreadable holds ledger: {exc}")
            self.proven = set()
        if pre_installed is not None:
            self.installed, self.empty = pre_installed
        else:
            self.installed, self.empty = _scan_redirected_resources(self.resources, family=self.family)
        snapshot = self.inventory
        old = None
        if snapshot.exists():
            try:
                candidate = worker.read(snapshot)
                if (not isinstance(candidate, dict) or not isinstance(candidate.get("cdn"), str)
                        or not isinstance(candidate.get("entries"), dict)
                        or not isinstance(candidate.get("new"), list)
                        or not isinstance(candidate.get("changed"), list)):
                    raise ValueError("corrupt inventory snapshot structure")
                if candidate["cdn"] != str(self.sources.resolve()):
                    raise ValueError("work_dir bound to different CDN")
                old = candidate
            except ValueError as exc:
                if "work_dir bound to different CDN" in str(exc):
                    raise
                self._warn("snapshot", "corrupt_snapshot",
                           f"Corrupt snapshot {snapshot.name} ignored: {exc}", snapshot)
            except (OSError, StoryError, KeyError, TypeError) as exc:
                self._warn("snapshot", "corrupt_snapshot",
                           f"Unreadable snapshot {snapshot.name} ignored: {exc}", snapshot)
        if old is None:
            previous = self.manifest
            if use_cache and path and int(version) > int(path.parent.name):
                previous = manifest_rows(path, self.family)
            elif path and path.parent.name.isdigit():
                try:
                    older = sorted((p for p in path.parent.parent.iterdir() if p.name.isdigit()
                                    and int(p.name) < int(path.parent.name)), key=lambda p: int(p.name), reverse=True)
                except OSError:
                    older = []
                for ver_dir in older:
                    try:
                        previous = manifest_rows(ver_dir / self.family.manifest, self.family)
                        break
                    except (ValueError, OSError):
                        continue
            old = {"entries": previous, "new": [], "changed": []}
        prior = old["entries"]
        self.new = set(old["new"]) | (self.manifest.keys() - prior.keys())
        self.changed = set(old["changed"]) | {i for i in prior.keys() & self.manifest.keys()
                                              if prior[i] != self.manifest[i]}
        self.runs, self.busy = {}, {}
        try:
            self.isolations = open_isolations(self.state, self.family)
        except (ValueError, OSError, StoryError, KeyError, TypeError) as exc:
            self._warn("isolation_ledger", "corrupt_isolation", f"Unreadable isolation ledger: {exc}")
            self.isolations = {}
        run_files = sorted(f for f in self.state.glob("*.json") if RUN.fullmatch(f.stem))
        valid_runs = []
        for f in run_files:
            try:
                record = self.read_run(f.stem)
                if not isinstance(record, dict) or not isinstance(record.get("bindings"), dict):
                    raise ValueError("malformed run record")
            except (ValueError, OSError, StoryError, KeyError, TypeError) as exc:
                self.corrupt_runs[f.stem] = str(exc)
                self._warn("run", "corrupt_run", f"Skipped unreadable run {f.name}: {exc}", f)
                continue
            if record.get("family", "adv") != self.family.name:
                continue
            self.runs[f.stem] = record
            if record.get("version") != 4:
                if not self.interactive:
                    print(f.stem, LEGACY)
                continue
            valid_runs.append((f.stem, record))
        total_bindings = sum(len(rec["bindings"]) for _, rec in valid_runs)
        bar_ctx = (_progress.ProgressBar(total_bindings, f"Verifying {self.family.name} runs & receipts")
                   if show_progress and total_bindings > 0 else None)
        bar = bar_ctx.__enter__() if bar_ctx else None
        dir_cache: dict[Path, set[str] | None] = {}

        def _dir_files(folder: Path) -> set[str] | None:
            if folder not in dir_cache:
                dir_cache[folder] = _safe_dir_files(folder)
            return dir_cache[folder]

        try:
            for run_id, record in valid_runs:
                receipt_files = _dir_files(self.state / run_id)
                for sid in record["bindings"]:
                    if bar:
                        bar.advance(1, detail=sid)
                    if not re.fullmatch(self.family.pattern, sid):
                        self._warn("run", "invalid_run_id", f"Run {run_id} has invalid ID {sid!r}")
                        continue
                    binding = record["bindings"][sid]
                    receipt_name = sid + ".json"
                    if receipt_files is not None and receipt_name not in receipt_files:
                        state, reason = "missing", ""
                    else:
                        state, _, reason = _fast_inspect_receipt(
                            sid, self.output, self.state / run_id / receipt_name,
                            expected_run=run_id, expected_source_sha=(binding or {}).get("sha"),
                            sha_cache=sha_cache,
                        )
                    if state in _RECEIPT_ALERTS:
                        if not self.interactive:
                            print(run_id, sid, state, reason)
                        self._warn("receipt", state, f"{run_id}/{sid}: {state} ({reason})")
                        if self.busy.get(sid) != "conflict_blocked":
                            self.busy[sid] = state
                        continue
                    if not _dispatch._reserves_episode(self, record, sid):
                        continue
                    if binding and "hold" in binding:
                        status = "held"
                    else:
                        # Fast directory-cached lookup before touching per-episode reply/checkpoint paths.
                        has_file = bool(binding and "file" in binding)
                        result = None
                        reply_exists = False
                        if has_file:
                            name = binding["file"]
                            batch_id = binding.get("batch")
                            res_dir = self.root / "exchange" / run_id / (batch_id or "") / "results"
                            ret_files = None
                            if record.get("via") == "hybrid" and batch_id:
                                ah = _transport(record, binding).get("agent_hash")
                                if ah and re.fullmatch("[0-9a-f]{64}", ah):
                                    ret_files = _dir_files(self.jobs / run_id / "returns" / ah)
                            local_files = _dir_files(res_dir)
                            json_name, txt_name = name + ".json", name + ".txt"
                            if (ret_files is not None and json_name in ret_files) or (
                                local_files is not None and (json_name in local_files or txt_name in local_files)
                            ) or (ret_files is None and record.get("via") == "hybrid" and batch_id) or local_files is None:
                                result = self._reply(run_id, sid)
                                reply_exists = result.exists()
                        if reply_exists and result is not None:
                            try:
                                worker.decode_episode_reply(result.read_bytes())
                                status = "received"
                            except (ValueError, OSError):
                                status = "invalid result"
                        else:
                            status = "queued"
                            agent_hash = _transport(record, binding).get("agent_hash") if has_file else None
                            if agent_hash:
                                name = binding["file"]
                                batch_id = binding.get("batch")
                                res_dir = self.root / "exchange" / run_id / (batch_id or "") / "results"
                                local_files = _dir_files(res_dir)
                                ckpt_name = f".ckpt_{name}.json"
                                if local_files is None or ckpt_name in local_files:
                                    ckpt_base = self.result(run_id, sid)
                                    checkpoint = checked(ckpt_base.with_name(".ckpt_" + ckpt_base.name))
                                    try:
                                        _, held, isolated, finished = worker.checkpoint_details(
                                            checkpoint, agent_hash, binding["lines"])
                                        if finished and isolated:
                                            # Keep the reservation until apply durably records the case.
                                            status = "Isolated"
                                        elif finished and held:
                                            status = "held"
                                    except (ValueError, OSError):
                                        status = "invalid result"
                    self.busy.setdefault(sid, status)
        finally:
            if bar_ctx:
                bar_ctx.__exit__(None, None, None)
        self.new.intersection_update(self.manifest)
        self.changed.intersection_update(self.manifest)
        from .repair_state import exclusions
        self.repair_reservations = exclusions(self, self.family, self.manifest_version,
                                              self.manifest, self.installed.keys() | self.empty.keys())
        self.new -= self.installed.keys() | self.busy.keys() | self.proven | self.repair_reservations.keys()
        self.available = set()
        candidates = sorted(self.manifest.keys() - self.proven - self.repair_reservations.keys())
        cdn_files = _safe_dir_files(self.sources)
        avail_ctx = (_progress.ProgressBar(len(candidates), f"Checking {self.family.name} CDN sources")
                     if show_progress and len(candidates) > 200 else None)
        avail_bar = avail_ctx.__enter__() if avail_ctx else None
        try:
            for sid in candidates:
                if avail_bar:
                    avail_bar.advance(1, detail=sid)
                if cdn_files is not None and sid not in self.bundle_paths:
                    if any(name in cdn_files for name in self.family.source_names(sid)):
                        self.available.add(sid)
                    continue
                try:
                    if self.source(sid).is_file():
                        self.available.add(sid)
                except (StoryError, OSError):
                    self.skipped[sid] = "unsafe CDN path"
        finally:
            if avail_ctx:
                avail_ctx.__exit__(None, None, None)
        self.inspect(inspect_ids, show_progress=show_progress)

    def inspect(self, inspect_ids, *, show_progress: bool = False):
        if self.family is LIPSYNC:
            targets = self.available if inspect_ids is None else self.available.intersection(inspect_ids)
            to_check = sorted(targets - self.installed.keys() - self.empty.keys() - self.busy.keys())
            cache = self._load_lipsync_cache() if to_check else {}
            dirty_cache = False
            uncached = []
            for sid in to_check:
                src = self.source(sid)
                try:
                    st = os.lstat(src)
                except OSError as exc:
                    self.skipped[sid] = "skip/error"
                    self._warn("lipsync", "stat_error", f"{sid}: {exc}", src)
                    continue
                md5 = self.manifest.get(sid, "")
                hit = cache.get(sid)
                if (isinstance(hit, dict) and hit.get("size") == st.st_size
                        and hit.get("mtime_ns") == st.st_mtime_ns and hit.get("md5") == md5
                        and isinstance(hit.get("status"), str)):
                    if hit["status"] != INSPECT_TRANSLATABLE:
                        self.skipped[sid] = "skip/" + hit["status"]
                        if hit.get("message") and not self.interactive:
                            print(sid, hit["message"])
                    continue
                uncached.append((sid, src, st.st_size, st.st_mtime_ns, md5))
            if uncached:
                cpu_workers = _parallel.default_cpu_workers(getattr(self.paths, "workers", 0))
                use_procs = inspect_lipsync_bundle is _DEFAULT_INSPECT_LIPSYNC
                tasks = [(sid, str(src), size, mtime_ns, md5) for sid, src, size, mtime_ns, md5 in uncached]
                src_by_sid = {sid: src for sid, src, *_ in uncached}

                def _inspect_fallback(task):
                    sid, src_str, size, mtime_ns, md5 = task
                    insp = inspect_lipsync_bundle(Path(src_str), require_japanese=True)
                    return sid, size, mtime_ns, md5, insp.status, insp.message or ""

                def _on_timeout(task, _err):
                    sid, _src_str, size, mtime_ns, md5 = task
                    return sid, size, mtime_ns, md5, "__timeout__", ""

                bar_ctx = (_progress.ProgressBar(len(uncached), f"Inspecting LipSync bundles ({cpu_workers} CPUs)")
                           if show_progress or len(uncached) > 3 else None)
                bar = bar_ctx.__enter__() if bar_ctx else None
                try:
                    results = _parallel.parallel_process_map(
                        tasks,
                        _parallel.inspect_lipsync_worker,
                        max_workers=cpu_workers,
                        allow_processes=use_procs,
                        fallback_fn=_inspect_fallback,
                        per_item_timeout=_resilience.DEFAULT_LIPSYNC_INSPECT_TIMEOUT,
                        timeout_factory=_on_timeout,
                        on_progress=(lambda _n, _t, task: bar.advance(1, detail=task[0])) if bar else None,
                    )
                    for sid, size, mtime_ns, md5, status, message in results:
                        if status == "__timeout__":
                            self.skipped[sid] = "skip/inspect_timeout"
                            self._warn(
                                "lipsync", "inspect_timeout",
                                f"{sid}: LipSync inspect exceeded {_resilience.DEFAULT_LIPSYNC_INSPECT_TIMEOUT:.0f}s (possible corrupt bundle)",
                                src_by_sid.get(sid),
                            )
                            continue
                        cache[sid] = {
                            "size": size, "mtime_ns": mtime_ns, "md5": md5,
                            "status": status, "message": message,
                        }
                        dirty_cache = True
                        if status != INSPECT_TRANSLATABLE:
                            self.skipped[sid] = "skip/" + status
                            if message and not self.interactive:
                                print(sid, message)
                finally:
                    if bar_ctx:
                        bar_ctx.__exit__(None, None, None)
            if dirty_cache:
                self._save_lipsync_cache(cache)
        self.old = {p.name for p in self.root.glob("*")
                    if re.fullmatch(self.family.pattern, p.name) and p.is_dir()}
        if self.old and not self.interactive:
            print("Legacy jobs retained:", len(self.old))

    def snapshot(self):
        worker.save(self.inventory, {"cdn": str(self.sources.resolve()),
                    "entries": self.manifest, "new": sorted(self.new), "changed": sorted(self.changed)})

    def status(self, sid):
        if sid in getattr(self, "repair_reservations", {}):
            return self.repair_reservations[sid]
        if self.busy.get(sid) in _RECEIPT_ALERTS:
            return self.busy[sid]
        if sid in self.installed:
            entry = self.installed[sid]
            return "Installed/" + entry.origin + (" conflict" if entry.duplicates else "")
        if sid in self.empty:
            return "zero-byte conflict"
        if sid in self.proven:
            return "proven non-translatable"
        if sid in self.busy:
            return self.busy[sid]
        if sid not in self.manifest:
            return "not listed"
        if sid in self.skipped:
            return self.skipped[sid]
        if sid not in self.available:
            return "downloading"
        if sid in self.isolations:
            return "Isolated"
        if sid in self.changed:
            return "changed"
        return "new" if sid in self.new else "backlog"

    def show(self, arc=None):
        groups = {}
        for sid in sorted(self.manifest.keys() | self.installed.keys() | self.empty.keys() | self.busy.keys()):
            if arc and not sid.removeprefix("movie_").startswith(arc) and not sid.startswith(arc):
                continue
            group = _group_key(sid, self.family)
            groups.setdefault((group, self.status(sid)), []).append(sid)
        print("  |  ".join(f"{name} {count}" for name, count in sum_counts(groups).items()))
        if arc is not None:
            for key, ids in groups.items():
                print(*key, ", ".join(ids))

    def exchange(self, run, batch_id=None):
        root = self.root / "exchange" / run
        if batch_id is not None:
            if not isinstance(batch_id, str) or not re.fullmatch(r"b[0-9]{2,}", batch_id):
                raise ValueError("invalid batch ID")
            root /= batch_id
        return checked(root)

    def result(self, run, sid):
        binding = self.current(run)["bindings"][sid]
        name = binding["file"]
        if not (re.fullmatch("[0-9a-f]{24}", name) or (name == sid and re.fullmatch(self.family.pattern, sid))):
            raise ValueError("invalid response name")
        return checked(self.exchange(run, binding.get("batch")) / "results" / (name + ".json"))

    def _returned(self, run, sid):
        # A Hybrid worker may still be producing its own final. Keep independent
        # returns out of its results directory so worker replay remains valid.
        path = self.result(run, sid)
        record = self.current(run)
        binding = record["bindings"][sid]
        if record.get("via") == "hybrid" and binding.get("batch"):
            dispatch = _transport(record, binding)["agent_hash"]
            if not re.fullmatch("[0-9a-f]{64}", dispatch):
                raise ValueError("invalid Hybrid assignment hash")
            return checked(self.jobs / run / "returns" / dispatch / path.name)
        return path

    def _reply(self, run, sid):
        returned = self._returned(run, sid)
        if returned.exists():
            return returned
        local_json = self.result(run, sid)
        if local_json.exists():
            return local_json
        local_txt = checked(local_json.with_suffix(".txt"))
        if local_txt.exists():
            return local_txt
        return local_json

    def receipt(self, run, sid):
        return checked(self.state / run / (sid + ".json"))

    def eligible(self, ids, *, retry=False):
        chosen = []
        for sid in sorted(set(ids) if ids is not None else self.new):
            if not re.fullmatch(self.family.pattern, sid):
                if self.family is LIPSYNC and re.fullmatch(r"[a-z0-9]+_[0-9]+", sid):
                    print(sid, "skip/dummy_category")
                    continue
                raise ValueError(f"invalid {self.family.name} ID: {sid}")
            status = self.status(sid)
            if status == "new" or (ids and status in ("backlog", "changed")) or (retry and status == "Isolated"):
                chosen.append(sid)
            elif sid not in self.proven:
                print(sid, "busy/" + status if sid in self.busy else status)
        return chosen

    def dispatch_db(self, no_db):
        if no_db:
            return None
        db = self.paths.master_db or self.paths.cdn_root / "master_cdb_derived.db"
        if not _regular_db(db):
            raise ValueError("configure --master-db or explicitly select --no-db")
        return db

    def create(self, ids, *, no_db, retry_of=None):
        chosen = self.eligible(ids, retry=bool(retry_of))
        if not chosen:
            print("No eligible episodes. Use new --ids for backlog.")
            return
        # A missing DB must not reserve IDs or consume the discovery snapshot.
        self.dispatch_db(no_db)
        run = time.strftime("%Y%m%d-") + secrets.token_hex(5)
        ensure_safe_directory(self.state / run)
        record = {"version": 4, "family": self.family.name, "run": run, "root": str(self.resources.resolve()),
                  "created": time.time_ns(), "active": True, "phase": "queued", "bindings": dict.fromkeys(chosen),
                  "manifest": {sid: self.manifest[sid] for sid in chosen}}
        if retry_of:
            record["retry_of"] = {sid: retry_of[sid] for sid in chosen}
        self.persist(record)
        self.new.difference_update(chosen)
        self.changed.difference_update(chosen)
        self.snapshot()
        print("Run", run, len(chosen), "episodes")
        return run

    def persist(self, record):
        run = record["run"]
        worker.save(checked(self.state / (run + ".json")), record)
        self.runs[run] = record

    def current(self, run):
        record = self.runs[run]
        if record.get("version") != 4:
            raise ValueError(LEGACY)
        return record

    def dispatch(self, record, glossary, no_db):
        run = record["run"]
        job = checked(self.jobs / run)
        if job.exists() or any(v is not None for v in record["bindings"].values()):
            raise ValueError(f"{run}: inconsistent queue, refusing to reconstruct")
        with _progress.Spinner("Resolving Master DB & glossary units", auto_tick=True, cancel_hint=True):
            resolution = units.resolve(self.dispatch_db(no_db), glossary, no_db=no_db)
        evidence = worker.read(checked(self.paths.attribution)) if self.paths.attribution else {}
        bindings = {}
        packets_by_sid: dict[str, dict[str, Any]] = {}
        cpu_workers = _parallel.default_cpu_workers(getattr(self.paths, "workers", 0))
        # The run record is the commit point. Never expose a partly written job.
        with tempfile.TemporaryDirectory(dir=ensure_safe_directory(self.jobs)) as temp:
            stage = Path(temp) / run
            stage.mkdir()

            def stage_episode(sid):
                if self.manifest.get(sid) != record["manifest"][sid]:
                    raise ValueError(f"{sid}: manifest changed before dispatch")
                category = "container or story parse failure"
                try:
                    source = self.source(sid)
                    with opened(source, self.family, sid) as loaded:
                        category = "packet validation"
                        binding, fields, state, packet = build(
                            loaded, glossary, resolution, evidence.get(sid), copy_snapshot=False,
                        )
                except (ValueError, IndexError, StoryError, OSError, BundleIOError) as exc:
                    return sid, {"hold": str(exc), "category": story_holds.category(str(exc), category)}, None
                binding["file"] = sid
                binding["lines"] = len(packet["lines"])
                binding["voices"] = len(packet.get("speakers", {}))
                binding["title"] = packet.get("meta", {}).get("title", "")
                worker.save(stage / f"{sid}.json", {"fields": fields})
                write_bytes_atomic(stage / f"{sid}.state", state.encode(), overwrite=False)
                return sid, binding, packet

            pending_sids = [sid for sid in record["bindings"] if sid not in self.proven]
            use_procs = (
                opened is _DEFAULT_OPENED
                and build is _DEFAULT_BUILD
                and self.glossary_path.is_dir()
                and len(pending_sids) >= _parallel.DEFAULT_PROCESS_THRESHOLD
                and cpu_workers > 1
            )
            extract_tasks = []
            for sid in pending_sids:
                if self.manifest.get(sid) != record["manifest"][sid]:
                    raise ValueError(f"{sid}: manifest changed before dispatch")
                try:
                    src_path = self.source(sid)
                except (ValueError, StoryError, OSError) as exc:
                    bindings[sid] = {"hold": str(exc),
                                     "category": story_holds.category(str(exc), "container or story parse failure")}
                    continue
                extract_tasks.append((sid, str(src_path), str(stage), evidence.get(sid)))

            if extract_tasks:
                bar_label = (f"Extracting {self.family.name} packets ({cpu_workers} CPUs)"
                             if use_procs else f"Extracting {self.family.name} packets")
                with _progress.ProgressBar(len(extract_tasks), bar_label) as bar:
                    extracted = _parallel.parallel_process_map(
                        extract_tasks,
                        _parallel.extract_episode_worker,
                        initializer=_parallel.init_extract_worker,
                        initargs=(str(self.glossary_path), resolution, self.family.name),
                        max_workers=cpu_workers,
                        allow_processes=use_procs,
                        fallback_fn=lambda task: stage_episode(task[0]),
                        on_progress=lambda _n, _t, task: bar.advance(1, detail=task[0]),
                    )
                for sid, binding, packet in extracted:
                    bindings[sid] = binding
                    if packet is not None:
                        packets_by_sid[sid] = packet
            holds = {sid: b["category"] for sid, b in bindings.items() if "hold" in b}
            # UX-19: Silently auto-verify official empty CDN holds (no_translatable_lines / no_text_asset)
            # against manifest MD5 read-only (~1s) so proven empties NEVER interrupt multi-type runs!
            auto_empty_ids = [
                sid for sid, kind in holds.items()
                if kind in ("no translatable lines", "no TextAsset")
            ]
            if auto_empty_ids:
                auto_res = story_holds.verify(self, auto_empty_ids, redownload=False)
                for sid, reason in auto_res.items():
                    if reason in story_holds.EMPTY:
                        del bindings[sid]
                        packets_by_sid.pop(sid, None)
                    elif reason == story_holds.RECOVERED:
                        _, rec_binding, rec_packet = stage_episode(sid)
                        bindings[sid] = rec_binding
                        if rec_packet is not None:
                            packets_by_sid[sid] = rec_packet
                holds = {sid: b["category"] for sid, b in bindings.items() if "hold" in b}
            choice = _interactive.hold_options(holds, interactive=self.interactive)
            if choice in ("1", "2"):
                ids = [sid for sid, kind in holds.items() if kind != "packet validation"]
                results = story_holds.verify(self, ids, redownload=choice == "1")
                for sid, reason in results.items():
                    if reason in story_holds.EMPTY:
                        del bindings[sid]
                        packets_by_sid.pop(sid, None)
                    elif reason == story_holds.RECOVERED:
                        _, rec_binding, rec_packet = stage_episode(sid)
                        bindings[sid] = rec_binding
                        if rec_packet is not None:
                            packets_by_sid[sid] = rec_packet
                remaining = sum("hold" in item for item in bindings.values())
                if remaining:
                    print("Still held:", remaining)
            arcs = {}
            if self.family is ADV:
                for sid, item in bindings.items():
                    if "hold" not in item:
                        arcs.setdefault(sid[:4], []).append({"id": sid, "title": item["title"]})
            ready_items = [(sid, item) for sid, item in bindings.items() if "hold" not in item]

            def _finalize_one(pair):
                sid, item = pair
                path = stage / f"{sid}.packet"
                packet = packets_by_sid.get(sid)
                if packet is None:
                    packet = worker.read(path)
                packet.update(episode=sid, run=run)
                arc = arcs.get(sid[:4], ())
                if len(arc) > 1 and arc[0]["id"] == sid:
                    packet["arc_overview"] = arc
                raw_pkt = worker.encode(packet)
                write_bytes_atomic(path, raw_pkt, overwrite=True)
                return sid, worker.digest(raw_pkt)

            with _progress.ProgressBar(len(ready_items), f"Finalizing {self.family.name} packets") as bar:
                finalized = _parallel.parallel_map(
                    ready_items,
                    _finalize_one,
                    max_workers=cpu_workers,
                    on_progress=lambda _n, _t, pair: bar.advance(1, detail=pair[0]),
                    thread_name_prefix="misora-pkt-write",
                )
            for sid, pkt_digest in finalized:
                bindings[sid]["packet"] = pkt_digest
            stage.rename(job)
        self._save_glossary_snapshot()
        self.persist(record | {"phase": "sent" if bindings else "completed", "active": bool(bindings),
                               "manifest": {sid: record["manifest"][sid] for sid in bindings},
                               "glossary": glossary.digest,
                               "mode": "no-db" if no_db else "db", "bindings": bindings})

    def _arc_index(self, run):
        arcs: dict[str, list[dict[str, str]]] = {}
        for k, b in self.runs[run]["bindings"].items():
            if "hold" not in b:
                arcs.setdefault(k[:4], []).append({"id": k, "title": b.get("title", "")})
        return arcs

    def replay(self, run, sid, glossary, *, arc_index=None):
        binding = self.runs[run]["bindings"][sid]
        job = self.jobs / run
        try:
            fields = worker.read(checked(job / f"{sid}.json"))["fields"]
            pkt_raw = checked(job / f"{sid}.packet").read_bytes()
            packet = worker.decode(pkt_raw)
            path = checked(job / f"{sid}.state")
            if not path.is_file() or path.stat().st_size > MAX_STATE:
                raise ValueError("invalid private state")
            state = path.read_bytes().decode()
            assignment = Assignment.from_state(glossary, state,
                                               expected_digest=binding["state"])
            pkt_canon = worker.encode(packet)
            agent = checked(self.exchange(run, binding.get("batch")) / "packets" / self.result(run, sid).name)
            if agent.exists():
                agent_raw = agent.read_bytes()
                if agent_raw != pkt_raw and worker.encode(worker.decode(agent_raw)) != pkt_canon:
                    raise ValueError("agent packet changed")
            if binding["file"] == sid:
                has_box = any("box" in line for line in packet.get("lines", {}).values())
                projection = narrative_packet(assignment, fields, state, include_box=has_box)
                projection.update(episode=sid, run=run)
                if "arc_overview" in packet:
                    arcs = arc_index if arc_index is not None else self._arc_index(run)
                    projection["arc_overview"] = arcs.get(sid[:4], [])
                expected = worker.encode(projection)
            else:
                expected = assignment.payload().encode()  # Earlier opaque v4 packets.
            if (worker.digest(worker.encode(fields)) != binding["addresses"]
                    or worker.digest(pkt_canon) != binding["packet"]
                    or expected != pkt_canon
                    or packet["lines"].keys() != sources(fields).keys()):
                raise ValueError("packet or addresses changed")
            return fields, packet, assignment
        except (KeyError, TypeError, OSError, ValueError, StoryError) as exc:
            raise ValueError(f"{run}/{sid}: cannot replay job: {exc}") from exc

    def prepare(self, run, *, dispatch=False, no_db=False):
        record = self.current(run)
        reserved = getattr(self, "repair_reservations", {})
        overlap = reserved.keys() & record.get("manifest", {}).keys()
        if overlap:
            raise ValueError(f"Global repair reservation for {sorted(overlap)}")
        if not record["active"] and record["phase"] != "completed":
            raise ValueError("cancelled queue")
        glossary = self._load_run_glossary(record, dispatch=dispatch)
        just_dispatched = False
        if dispatch and record["phase"] == "queued":
            self.dispatch(record, glossary, no_db)
            record = self.runs[run]
            just_dispatched = True
        if record["phase"] not in ("sent", "completed") or record["glossary"] != glossary.digest:
            raise ValueError(f"{run}: unsent job or glossary changed")
        if record.get("mode") not in ("db", "no-db") or record["bindings"].keys() != record["manifest"].keys():
            raise ValueError(f"{run}: incomplete job")
        names = set()
        items = list(record["bindings"].items())
        to_replay = []
        for sid, binding in items:
            if not isinstance(binding, dict) or not binding:
                raise ValueError(f"{run}/{sid}: missing binding")
            if "hold" not in binding:
                name = self.result(run, sid).name
                if name in names:
                    raise ValueError(f"{run}: repeated packet name")
                names.add(name)
                if not just_dispatched and sid not in self.installed:
                    to_replay.append(sid)
        # Validate every private file across real CPU cores (24-process ProcessPool + O(N) arc_index).
        if to_replay:
            cpu_workers = _parallel.default_cpu_workers(getattr(self.paths, "workers", 0))
            arc_index = self._arc_index(run)
            snap_dir = self.state / "glossary_snapshots" / record["glossary"]
            gloss_dir = snap_dir if snap_dir.is_dir() else self.glossary_path
            can_proc = (
                cpu_workers > 1
                and len(to_replay) >= _parallel.DEFAULT_PROCESS_THRESHOLD
                and gloss_dir is not None
                and Path(gloss_dir).is_dir()
                and type(self).replay is Library.replay
                and "replay" not in self.__dict__
            )
            with _progress.ProgressBar(len(to_replay), f"Validating job ({run})") as bar:
                if can_proc:
                    tasks = [
                        (
                            sid,
                            record["bindings"][sid],
                            str(self.exchange(run, record["bindings"][sid].get("batch")) / "packets" / self.result(run, sid).name),
                            arc_index.get(sid[:4], []),
                        )
                        for sid in to_replay
                    ]
                    _parallel.parallel_process_map(
                        tasks,
                        _parallel.validate_episode_worker,
                        initializer=_parallel.init_validate_worker,
                        initargs=(str(gloss_dir), run, str(self.jobs / run)),
                        max_workers=cpu_workers,
                        fallback_fn=lambda t: self.replay(run, t[0], glossary, arc_index=arc_index),
                        on_progress=lambda _n, _t, t: bar.advance(1, detail=t[0]),
                    )
                else:
                    _parallel.parallel_map(
                        to_replay,
                        lambda sid: self.replay(run, sid, glossary, arc_index=arc_index),
                        max_workers=cpu_workers,
                        on_progress=lambda _n, _t, sid: bar.advance(1, detail=sid),
                        thread_name_prefix="misora-prepare",
                    )
        if record.get("batches"):
            assigned = set()
            for bid, meta in record["batches"].items():
                folder = self.exchange(run, bid)
                allowed = set()
                for sid in meta["ids"]:
                    if sid in assigned or record["bindings"][sid].get("batch") != bid:
                        raise ValueError(f"{run}: inconsistent batch membership")
                    assigned.add(sid)
                    allowed.add(self.result(run, sid).name)
                expected = meta.get("agent_hash")
                if record["via"] == "hybrid":
                    if record.get("segments"):
                        if not expected or not meta.get("segments"):
                            raise ValueError(f"{run}: inconsistent nested hybrid batch assignment")
                        seg_assigned = set()
                        for wid in meta["segments"]:
                            smeta = record["segments"].get(wid)
                            if (not smeta or smeta.get("batch") != bid
                                    or not smeta.get("zip_hash") or not smeta.get("ids")):
                                raise ValueError(f"{run}: inconsistent nested hybrid segment {wid}")
                            for sid in smeta["ids"]:
                                if sid in seg_assigned or record["bindings"][sid].get("segment") != wid:
                                    raise ValueError(f"{run}: inconsistent segment membership for {sid}")
                                seg_assigned.add(sid)
                        if seg_assigned != set(meta["ids"]):
                            raise ValueError(f"{run}: nested segments do not cover batch {bid}")
                    elif not expected or expected != meta["zip_hash"]:
                        raise ValueError(f"{run}: inconsistent batch assignment")
                if folder.exists() or expected:
                    worker.check_job_hygiene(folder, allowed=allowed, expected=expected)
            if assigned != {sid for sid, b in record["bindings"].items() if "batch" in b}:
                raise ValueError(f"{run}: missing batch")
        else:
            exchange = self.exchange(run)
            if exchange.exists() or record.get("agent_hash"):
                worker.check_job_hygiene(exchange, allowed=names, expected=record.get("agent_hash"))
        return glossary

    def review(self, run, sid, glossary, answer):
        fields, packet, assignment = self.replay(run, sid, glossary)
        restored, flags, advisories, auto_fixes = worker.audit_with_meta(
            packet, answer, assignment, sources(fields),
        )
        # Check 2a — Deterministic zero-false-positive QC (linebreak hacks, intra-box dupes, anti-stripping).
        qc_errors, qc_warnings = story_qc.check_translation_qc(
            packet, restored, fields, family=self.family, sid=sid,
        )
        if qc_errors:
            summary = "; ".join(f"[{e.code}] {e.message}" for e in qc_errors[:3])
            raise ValueError(f"QC rejected: {summary}")
        for w in qc_warnings:
            flags.setdefault(w.slot or "_episode", []).append(f"qc:{w.code}: {w.message}")
        report = {"flags": flags, "gaps": list(assignment.gaps.items())}
        if advisories:
            report["advisories"] = advisories
        if auto_fixes:
            report["auto_fixes"] = auto_fixes
        return fields, restored, report

    def verify_run(self, run, *, as_json: bool = False):
        """Scriptable 2-gate dry-run verifier (Check 1 Health + Check 2 QC) without installing."""
        glossary = self.prepare(run)
        record = self.current(run)
        wrap_fn = story_apply.wrapper(self.wrap and self.family is ADV)
        reports: list[dict[str, Any]] = []
        health_failed = 0
        qc_failed = 0
        passed = 0
        pending = 0
        with tempfile.TemporaryDirectory(dir=ensure_safe_directory(self.jobs), prefix=".verify-") as tmp:
            stage = Path(tmp)
            for sid, binding in record["bindings"].items():
                if not binding or "hold" in binding or sid in self.installed:
                    continue
                reply_path = self._reply(run, sid)
                if not reply_path.exists():
                    pending += 1
                    continue
                try:
                    answer = worker.decode_episode_reply(reply_path.read_bytes())
                    fields, restored, _report = self.review(run, sid, glossary, answer)
                except (ValueError, OSError) as exc:
                    qc_failed += 1
                    reports.append(story_qc.QCReport(
                        sid=sid, family=self.family.name, ok=False, health_ok=True, qc_ok=False,
                        errors=(story_qc.QCFinding("qc", "error", "qc_failed", str(exc)),),
                    ).to_dict())
                    continue
                try:
                    src = self.source(sid)
                    scratch = stage / f"{sid}-{src.name}"
                    story_apply.rebuild(
                        src, scratch, binding, fields, restored, wrap_fn,
                        sid=sid,
                        auto_insert_box=bool(self.auto_insert_box and self.family is ADV),
                        wrap_enabled=bool(self.wrap and self.family is ADV),
                    )
                    passed += 1
                    reports.append(story_qc.QCReport(
                        sid=sid, family=self.family.name, ok=True, health_ok=True, qc_ok=True,
                    ).to_dict())
                except Exception as exc:  # noqa: BLE001
                    err_str = str(exc)
                    is_qc = any(tok in err_str for tok in (
                        "stripped_native_linebreaks", "unwrapped_overflow_line", "compiled_illegal_break",
                    ))
                    if is_qc:
                        qc_failed += 1
                    else:
                        health_failed += 1
                    reports.append(story_qc.QCReport(
                        sid=sid, family=self.family.name, ok=False,
                        health_ok=is_qc, qc_ok=not is_qc,
                        errors=(story_qc.QCFinding(
                            "qc" if is_qc else "health", "error",
                            "post_compile_qc" if is_qc else "post_compile_health", err_str,
                        ),),
                    ).to_dict())
        summary = {
            "run": run, "family": self.family.name,
            "passed": passed, "health_failed": health_failed,
            "qc_failed": qc_failed, "pending": pending,
            "episodes": reports,
        }
        if as_json:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        else:
            print(
                f"Verify {run} ({self.family.name}): "
                f"PASS {passed} | Health FAIL {health_failed} | QC FAIL {qc_failed} | Pending {pending}"
            )
            for row in reports:
                if not row["ok"]:
                    msgs = "; ".join(e["message"] for e in row["errors"])
                    print(f"  [FAIL] {row['sid']}: {msgs}")
        if health_failed:
            return 1
        if qc_failed:
            return 2
        return 0

    def episodes(self, run):
        return _interactive.episodes(self, run)

    def handoff(self, run, *, present=True):
        return _interactive.handoff(self, run, present=present)

    def _resolve_case(self, sid, run, *, stale=False):
        if sid in self.isolations:
            resolve_isolation(self.state, self.family, sid, run=run, stale=stale)
            del self.isolations[sid]

    def _quarantine(self, run, sid, glossary, answer, reason, *, hints=None, fallback=None, candidates=None):
        fields, packet, assignment = self.replay(run, sid, glossary)
        binding = self.current(run)["bindings"][sid]
        case = self.isolations.get(sid)
        # A truncated retry must not erase earlier progress. Re-audit every
        # reused value against this run, including cross-window collapse.
        prior = {}
        if case and case["source_sha"] == binding["sha"]:
            prior.update(case["preserved_lines"])
        if fallback:
            prior.update(fallback)
        saved, defects = worker.audit_partial(packet, answer, assignment, sources(fields), fallback=prior)
        if hints:
            for key in hints:
                saved.pop(key, None)
            defects.update(hints)
        cand_map = {}
        if case and case["source_sha"] == binding["sha"]:
            for k, v in (case.get("isolated_candidates") or {}).items():
                if k in defects and isinstance(v, str) and v:
                    cand_map[k] = v
        ans_lines = answer.get("lines") if isinstance(answer, dict) else None
        if isinstance(ans_lines, dict):
            for k in defects:
                v = ans_lines.get(k)
                if isinstance(v, str) and v:
                    cand_map[k] = v
        ans_cands = answer.get("isolated_candidates") if isinstance(answer, dict) else None
        if isinstance(ans_cands, dict):
            for k, v in ans_cands.items():
                if k in defects and isinstance(v, str) and v:
                    cand_map[k] = v
        if isinstance(candidates, dict):
            for k, v in candidates.items():
                if k in defects and isinstance(v, str) and v:
                    cand_map[k] = v
        self.isolations[sid] = record_isolation(
            self.state, self.family, sid, run=run, source_sha=binding["sha"],
            preserved_lines=saved, isolated_slots=defects, episode_error=reason,
            isolated_candidates=cand_map or None)
        print(sid, "isolated", reason, "| preserved", len(saved))
        path = self._reply(run, sid)
        return {"isolated": True, "reason": reason, "mtime": path.stat().st_mtime_ns if path.exists() else 0}

    def apply(self, run, *, rejected=None):
        if rejected is None and self.current(run).get("batches"):
            return self.collect(run)
        code = self._apply_prepared(run, self.prepare(run), rejected or {})
        if rejected is None and self.isolations:
            stage0 = _dispatch.recover_isolations_stage0(self)
            if stage0["resolved"] and code == 2 and not self.runs.get(run, {}).get("active"):
                code = 0
        return code

    def _apply_prepared(self, run, glossary, rejected, *, blocked=None):
        record = self.runs[run]
        wrap = story_apply.wrapper(self.wrap and self.family is ADV)
        retrying = {sid for other in self.runs.values() if other.get("active")
                    for sid, origin in other.get("retry_of", {}).items() if origin == run}
        counts = Counter()
        errors = {}
        flags_by_id = record.setdefault("flags", {})
        binding_items = list(record["bindings"].items())
        cpu_workers = _parallel.default_cpu_workers(getattr(self.paths, "workers", 0))
        can_parallel_rebuild = (
            story_apply.install is _DEFAULT_APPLY_INSTALL
            and story_apply.rebuild is _DEFAULT_APPLY_REBUILD
            and cpu_workers > 1
        )
        ready_installs = []
        with _progress.ProgressBar(len(binding_items), f"Applying {self.family.name} ({run})") as bar:
            for sid, binding in binding_items:
                bar.advance(1, detail=sid)
                previous = record.get("errors", {}).get(sid, {})
                if previous.get("isolated") and self.isolations.get(sid, {}).get("run") != run:
                    # A newer retry owns this case, or has already resolved it.
                    errors[sid] = previous
                    counts["superseded"] += 1
                    continue
                if previous.get("isolated") and sid in retrying:
                    # A late return must not consume an active retry's reservation or seed.
                    errors[sid] = previous
                    counts["isolated"] += 1
                    continue
                try:
                    if sid in self.empty or (sid in self.installed and self.installed[sid].duplicates):
                        raise ValueError("installed elsewhere, refusing collision")
                    state, _ = story_apply.reconcile_pending_receipt(
                        sid, self.output, self.receipt(run, sid),
                        expected_run=run, expected_source_sha=binding.get("sha"),
                    )
                    if state in ("already_installed", "promoted"):
                        self._resolve_case(sid, run)
                        counts["already installed"] += 1
                        continue
                    if state == "conflict_blocked" or sid in self.installed:
                        raise ValueError("ownership uncertain, missing or edited, refusing collision")
                except (ValueError, OSError, StoryError) as exc:
                    print(sid, exc)
                    errors[sid] = {"reason": str(exc), "collision": True}
                    counts["failed"] += 1
                    continue
                if "hold" in binding:
                    counts["held"] += 1
                    continue
                path = self._reply(run, sid)
                # Detect conflicting local .json + .txt replies in the same folder.
                local_json = self.result(run, sid)
                local_txt = checked(local_json.with_suffix(".txt"))
                if path in (local_json, local_txt) and local_json.exists() and local_txt.exists():
                    try:
                        if not _same_reply(local_json.read_bytes(), local_txt.read_bytes()):
                            raise ValueError("conflicting local .txt and .json replies")
                    except (ValueError, OSError) as exc:
                        print(sid, "failed", exc)
                        errors[sid] = {"reason": str(exc), "mtime": path.stat().st_mtime_ns}
                        counts["failed"] += 1
                        continue
                if blocked and sid in blocked and not path.exists():
                    errors[sid] = {"reason": blocked[sid], "mtime": 0}
                    counts["held"] += 1
                    continue
                try:
                    saved = {}
                    agent_hash = _transport(record, binding).get("agent_hash")
                    checkpoint = checked(local_json.with_name(".ckpt_" + local_json.name))
                    # A verified final from another lane wins over any partial worker state.
                    if agent_hash and checkpoint.exists():
                        packet = worker.read(checked(self.jobs / run / f"{sid}.packet"))
                        try:
                            saved, held, isolated, finished = worker.checkpoint_details(
                                checkpoint, agent_hash, binding["lines"], lines=packet["lines"])
                        except (ValueError, OSError):
                            if not path.exists():
                                raise
                            held, isolated, finished = {}, {}, False
                        incoming_holds = sid in rejected and "hold" in rejected[sid][0] and rejected[sid][2]
                        if finished and isolated and not incoming_holds and not path.exists():
                            hints = {k: v["reason"] for k, v in isolated.items()} | held
                            cand = {k: v["candidate"] for k, v in isolated.items()
                                    if isinstance(v, dict) and isinstance(v.get("candidate"), str)}
                            reason = f"{len(isolated)} isolated, {len(held)} held"
                            errors[sid] = self._quarantine(
                                run, sid, glossary, {"version": 4, "lines": saved}, reason,
                                hints=hints, candidates=cand)
                            counts["isolated"] += 1
                            continue
                        if finished and held and not incoming_holds and not path.exists():
                            print(sid, "held slots", ", ".join(held))
                            errors[sid] = self._quarantine(
                                run, sid, glossary, {"version": 4, "lines": saved},
                                f"{len(held)} held", hints=held)
                            counts["isolated"] += 1
                            continue
                    if sid in rejected and not path.exists():
                        answer, reason, hints = rejected[sid]
                        errors[sid] = self._quarantine(run, sid, glossary, answer, reason, hints=hints, fallback=saved)
                        counts["isolated"] += 1
                        continue
                    if not path.exists():
                        case = self.isolations.get(sid)
                        if case and case["run"] == run:
                            errors[sid] = {"isolated": True, "reason": case["episode_error"], "mtime": 0}
                            counts["isolated"] += 1
                        else:
                            counts["queued"] += 1
                        continue
                    answer = {}
                    try:
                        raw_reply = path.read_bytes()
                        answer = worker.decode_episode_reply(raw_reply)
                        if "hold" in answer and not raw_reply.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"{"):
                            holds = answer["hold"]
                            errors[sid] = self._quarantine(
                                run, sid, glossary, answer, f"{len(holds)} held", hints=holds, fallback=saved
                            )
                            counts["isolated"] += 1
                            continue
                        fields, restored, report = self.review(run, sid, glossary, answer)
                    except ValueError as exc:
                        reason = blocked[sid] if blocked and sid in blocked else str(exc)
                        errors[sid] = self._quarantine(run, sid, glossary, answer, reason, fallback=saved)
                        counts["isolated"] += 1
                        continue
                except (ValueError, OSError, StoryError) as exc:
                    print(sid, "failed", exc)
                    errors[sid] = {"reason": str(exc), "mtime": path.stat().st_mtime_ns if path.exists() else 0}
                    counts["failed"] += 1
                    continue
                ready_installs.append((sid, binding, fields, restored, report, path))

        if can_parallel_rebuild and len(ready_installs) >= _parallel.DEFAULT_PROCESS_THRESHOLD:
            ensure_safe_directory(self.output)
            with tempfile.TemporaryDirectory(dir=self.output, prefix=".stage-batch-") as batch_tmp:
                stage_root = Path(batch_tmp)
                rebuild_tasks = []
                meta_by_sid = {}
                for sid, binding, fields, restored, report, path in ready_installs:
                    try:
                        if self.manifest.get(sid) != record["manifest"][sid]:
                            raise ValueError("CDN manifest changed")
                        src = self.source(sid)
                        scratch = stage_root / f"{sid}-{src.name}"
                        dest = self.output / self.family.filename(sid)
                        rebuild_tasks.append((
                            sid, str(src), str(scratch), binding, fields, restored,
                            bool(self.wrap and self.family is ADV),
                            bool(self.auto_insert_box and self.family is ADV),
                            str(dest),
                        ))
                        meta_by_sid[sid] = (binding, report, path, src, scratch)
                    except Exception as exc:  # noqa: BLE001
                        counts["failed"] += 1
                        errors[sid] = {"reason": str(exc), "mtime": path.stat().st_mtime_ns if path.exists() else 0}
                        print(sid, exc)

                with _progress.ProgressBar(len(rebuild_tasks),
                                           f"Rebuilding {self.family.name} bundles ({cpu_workers} CPUs)") as rbar:
                    rebuilt = _parallel.parallel_process_map(
                        rebuild_tasks,
                        _parallel.rebuild_episode_worker,
                        max_workers=cpu_workers,
                        allow_processes=True,
                        on_progress=lambda _n, _t, task: rbar.advance(1, detail=task[0]),
                    )
                for sid, diagnostics, scratch_sha, temp_reg_str, err in rebuilt:
                    binding, report, path, src, scratch = meta_by_sid[sid]
                    if err is not None:
                        counts["failed"] += 1
                        errors[sid] = {"reason": err, "mtime": path.stat().st_mtime_ns if path.exists() else 0}
                        print(sid, err)
                        continue
                    try:
                        flags_by_id[sid] = (sum(map(len, report["flags"].values()))
                                            + sum(key[0] != "line" for key, _reason in report["gaps"]))
                        review_path = checked(self.jobs / run / f"{sid}.review.json")
                        if self.family is MOVIE:
                            worker.save(review_path, report | {"cues": diagnostics})
                            mflags = Counter(flag for cue in (diagnostics or ()) for flag in cue["flags"])
                            flags_by_id[sid] += sum(mflags.values())
                            print(sid, "subtitle review", sum(mflags.values()), "flags", review_path)
                        else:
                            worker.save(review_path, report)
                        installed_now, empty_now = _scan_redirected_resources(self.resources, family=self.family)
                        if sid in installed_now or sid in empty_now or worker.digest(src.read_bytes()) != binding["sha"]:
                            raise ValueError("installed elsewhere or source changed")
                        dest = self.output / self.family.filename(sid)
                        journal = self.receipt(run, sid)
                        receipt = {"sha": scratch_sha, "file": dest.name, "state": "pending",
                                   "sid": str(sid), "source_sha": binding["sha"], "run": str(run)}
                        if temp_reg_str:
                            entry = worker.read(Path(temp_reg_str))["entries"][scratch_sha]
                            receipt["pa04"] = {key: entry[key] for key in ("boxes", "synth_breakers")}
                        story_apply.publish_install(scratch, dest, journal, receipt)
                        self._resolve_case(sid, run)
                        counts["installed"] += 1
                    except Exception as exc:  # noqa: BLE001
                        counts["failed"] += 1
                        errors[sid] = {"reason": str(exc), "mtime": path.stat().st_mtime_ns if path.exists() else 0}
                        print(sid, exc)
        else:
            for sid, binding, fields, restored, report, path in ready_installs:
                try:
                    if self.manifest.get(sid) != record["manifest"][sid]:
                        raise ValueError("CDN manifest changed")
                    # Assignment.finish already includes line gaps in its flags.
                    flags_by_id[sid] = (sum(map(len, report["flags"].values()))
                                        + sum(key[0] != "line" for key, _reason in report["gaps"]))
                    review_path = checked(self.jobs / run / f"{sid}.review.json")

                    def report_movie(cues, *, sid=sid, review_path=review_path, report=report):
                        worker.save(review_path, report | {"cues": cues})
                        flags = Counter(flag for cue in cues for flag in cue["flags"])
                        flags_by_id[sid] += sum(flags.values())
                        print(sid, "subtitle review", sum(flags.values()), "flags", review_path)

                    if self.family is not MOVIE:
                        worker.save(review_path, report)

                    def occupied(sid=sid):
                        installed, empty = _scan_redirected_resources(self.resources, family=self.family)
                        return sid in installed or sid in empty

                    extra_kw = {"report_movie": report_movie} if self.family is MOVIE else {}
                    if self.auto_insert_box and self.family is ADV:
                        extra_kw["auto_insert_box"] = True
                    story_apply.install(sid, self.source(sid), self.output, binding, fields,
                                        restored, wrap, self.receipt(run, sid), occupied,
                                        run_id=run, **extra_kw)
                    self._resolve_case(sid, run)
                    counts["installed"] += 1
                except Exception as exc:  # noqa: BLE001 - Isolate third-party bundle failures per episode.
                    counts["failed"] += 1
                    errors[sid] = {"reason": str(exc), "mtime": path.stat().st_mtime_ns if path.exists() else 0}
                    print(sid, exc)
        record["errors"] = errors
        if counts["installed"] + counts["already installed"] + counts["superseded"] == len(record["bindings"]):
            record.update(active=False, phase="completed")
        else:
            record.update(active=True, phase="sent")
        self.persist(record)
        self.installed, self.empty = _scan_redirected_resources(self.resources, family=self.family)
        # Release completed and durably isolated slots just as a fresh scan would.
        for sid in record["bindings"].keys() & self.busy.keys():
            if self.busy[sid] in _RECEIPT_ALERTS:
                continue
            if sid in self.installed or (errors.get(sid, {}).get("isolated")
                                         and not _dispatch._reserved_elsewhere(self, run, sid)):
                self.busy.pop(sid)
        _dispatch.sync_collected_episodes(self, run)
        self.handoff(run, present=False)
        summary = [f"{k} {counts[k]}" for k in
                   ("installed", "already installed", "queued", "held", "isolated", "failed")]
        if counts["superseded"]:
            summary.append(f"superseded {counts['superseded']}")
        summary.append(f"review flags {sum(flags_by_id.values())}")
        if self.family is ADV:
            summary.append("Wrap: ON" if self.wrap else "Wrap: OFF")
            summary.append("Auto Insert Box: ON" if self.auto_insert_box else "Auto Insert Box: OFF")
        print(run, " | ".join(summary))
        if counts["isolated"]:
            print(f"If isolations remain after recovery, run 'story.bat retry-isolated --type {self.family.name}' "
                  "or choose Option 6.")
        return 1 if counts["failed"] else 2 if counts["held"] or counts["isolated"] or counts["queued"] else 0

    def web(self, *, write=True):
        if not self.paths.web_repo_dir:
            raise ValueError("set story_workflow.web_repo_dir to a dedicated GitHub checkout")
        repo, slug = _validate_web_repo(self.paths.web_repo_dir, self.paths.web_repo,
                                       self.protected + ((self.root, "work_dir"), (_REPO_ROOT, "Misora")),
                                       require_clean_main=write)
        for args in (((), ("--push",)) if write else ((),)):
            actual = _infer_web_repo(_git(repo, "remote", "get-url", *args, "origin").strip())
            if not actual or slug.casefold() != actual.casefold():
                raise ValueError("web repository mismatch")
        if not write:
            return repo, slug
        _sync_web_repo(repo)
        if _git(repo, "rev-parse", "HEAD") != _git(repo, "rev-parse", "origin/main"):
            raise ValueError("unexpected local commits")
        return repo, slug

    def retry_isolated(self, ids=None, *, via="agent", no_db=False, batch_size=None, batch_tokens=None,
                       web_publish=False, no_web_publish=False, _remaining=None):
        """Reserve a fresh run under the same lock as scan and dispatch."""
        return _dispatch.retry_isolated(self, ids, via=via, no_db=no_db, batch_size=batch_size,
                                        batch_tokens=batch_tokens, web_publish=web_publish,
                                         no_web_publish=no_web_publish, _remaining=_remaining)

    def _retry_seed(self, run, sid, glossary):
        return _dispatch._retry_seed(self, run, sid, glossary)

    def verify_holds(self, *, run=None, ids=None, redownload=False, prompt=False):
        records = [self.current(run)] if run else list(self.runs.values())
        holds = {}
        for record in records:
            if record.get("version") != 4 or not record["active"]:
                continue
            for sid, binding in record["bindings"].items():
                if (binding and "hold" in binding and self.busy.get(sid) == "held"
                        and self.manifest.get(sid) == record["manifest"][sid]):
                    holds[sid] = binding.get("category") or story_holds.category(binding["hold"])
        if prompt:
            choice = _interactive.hold_options(holds, interactive=self.interactive)
            if choice not in ("1", "2"):
                return 0
            redownload = choice == "1"
        candidates = {sid for sid, kind in holds.items() if kind != "packet validation"}
        selected = set(ids) if ids is not None else candidates
        if (redownload or run) and not selected <= candidates:
            raise ValueError("Select only current extraction holds for this operation")
        if not selected:
            print("No current extraction holds.")
            return 0
        results = story_holds.verify(self, selected, redownload=redownload)
        resolved = {sid for sid, reason in results.items()
                    if reason in story_holds.EMPTY or reason == story_holds.RECOVERED}
        # Sent packets are immutable. Release only resolved holds for the next queue.
        for record in records:
            if record.get("version") != 4 or not record["active"]:
                continue
            remove = {sid for sid in resolved & record["bindings"].keys()
                      if "hold" in (record["bindings"][sid] or {})
                      and self.manifest.get(sid) == record["manifest"][sid]}
            if remove:
                updated = dict(record)
                for key in ("bindings", "manifest"):
                    updated[key] = {k: v for k, v in record[key].items() if k not in remove}
                if not updated["bindings"]:
                    updated.update(active=False, phase="completed")
                self.persist(updated)
        if resolved - self.proven:
            print("Queue recovered episodes with All untranslated or new --ids.")
        self.scan(inspect_ids=())
        return int(resolved != selected)

    def send(self, run, via, *, no_db=False, batch_size=None, batch_tokens=None,
             web_publish=False, no_web_publish=False):
        if self.current(run)["phase"] == "sent":
            self.verify_holds(run=run, prompt=True)
        return _dispatch.send(self, run, via, no_db=no_db, batch_size=batch_size,
                              batch_tokens=batch_tokens, web_publish=web_publish,
                              no_web_publish=no_web_publish)

    def _publish_packets(self, record, packets):
        """Publish only verified private packets. No worker folders or checkpoints are copied."""
        return _web._publish_packets(self, record, packets)

    def publish_web(self, run):
        return _web.publish_web(self, run)

    def _web_results(self, run, names, *, blocked=None):
        return _web._web_results(self, run, names, blocked=blocked)

    def _import_reply(self, run, sid, glossary, data, checkpoint, rejected):
        return _dispatch._import_reply(self, run, sid, glossary, data, checkpoint, rejected)

    def collect(self, run, archive=None, *, dry_run: bool = False):
        return _dispatch.collect(self, run, archive, dry_run=dry_run)

    def remove(self, run, action, yes):
        record = self.runs[run]
        if action != "undo":
            self.current(run)
        ids = record["bindings"]
        if any(not re.fullmatch(self.family.pattern, sid) for sid in ids):
            raise ValueError("invalid receipt address")
        id_list = list(ids)
        preview = ", ".join(id_list[:8]) + (f" ... (+{len(id_list) - 8:,} more)" if len(id_list) > 8 else "")
        print(action, run, f"{len(id_list):,} episodes:", preview)
        if not yes and input("Confirm [y/N] ").lower() != "y":
            return 0
        if action == "cancel":
            record["active"] = False
            self.persist(record)
            return 0
        failed = 0
        with _progress.ProgressBar(len(ids), f"{action.title()} {run}") as bar:
            for sid in ids:
                bar.advance(1, detail=sid)
                try:
                    if action == "undo":
                        binding = ids.get(sid) if isinstance(ids, dict) else None
                        story_apply.undo(sid, self.output, self.receipt(run, sid), expected_run=run,
                                         expected_source_sha=binding.get("sha") if isinstance(binding, dict) else None)
                    elif action == "clear" and ids[sid] and "file" in ids[sid]:
                        reply = self.result(run, sid)
                        self._returned(run, sid).unlink(missing_ok=True)
                        reply.unlink(missing_ok=True)
                        checked(reply.with_suffix(".txt")).unlink(missing_ok=True)
                        checked(reply.with_name(".ckpt_" + reply.name)).unlink(missing_ok=True)
                except (ValueError, OSError, StoryError) as exc:
                    print(sid, exc)
                    failed += 1
        if action == "clear":
            _prune_backups(self.jobs / run, keep=0)
        return int(bool(failed))


def sum_counts(groups):
    counts = Counter()
    for (_, status), ids in groups.items():
        counts[status] += len(ids)
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(description="Misora Story CLI v4", allow_abbrev=False)
    parser.add_argument("action", nargs="?", choices=["new", "resume", "status", "apply", "undo",
                                                       "collect", "cancel", "clear", "config", "sync",
                                                       "retry-isolated", "publish-web", "verify-holds",
                                                       "verify-run", "check-integrity",
                                                       "inspect-translations", "reset", "watch"])
    parser.add_argument("--json", dest="as_json", action="store_true", help="machine-readable JSON output for verify-run")
    parser.add_argument("--auto-apply", action="store_true", help="auto-apply ready episodes during watch")
    parser.add_argument("--scope", choices=story_reset.SCOPES, help="required for reset, across all types")
    parser.add_argument("--dry-run", action="store_true", help="preview reset or inspect collect without writing/installing")
    parser.add_argument("--no-remote", action="store_true", help="skip GitHub Misora/ remote cleanup during reset")
    parser.add_argument("--sync-cdn", action="store_true", help="fetch missing pristine originals only")
    parser.add_argument("--redownload", action="store_true", help="replace suspect held CDN files via Kyouka")
    parser.add_argument("--fix-names", action="store_true", help="rename verified bare installed bundles")
    parser.add_argument("--revert-wrap", action="store_true",
                        help="revert Auto Word Wrap and merge verified PA-04 boxes on eligible ADV bundles")
    parser.add_argument("--keep-boxes", action="store_true",
                        help="keep PA-04 continuation boxes when reverting Auto Word Wrap")
    parser.add_argument("--flatten-all", action="store_true",
                        help="also unwrap multi-break dialogue slots when reverting Auto Word Wrap")
    parser.add_argument("--repair-all", action="store_true",
                        help="batch auto-rename, repair vs CDN, and revert Auto Word Wrap")
    parser.add_argument("--deep", action="store_true", help="bypass both inspection caches")
    parser.add_argument("--clear-cache", action="store_true", help="reset the inspection ledger before scanning")
    parser.add_argument("--interactive", action="store_true", help="offer installed bundle recovery actions")
    parser.add_argument("--type", choices=(*FAMILIES, "all"), help="default all for sync, adv or run type otherwise")
    parser.add_argument("--check-only", action="store_true", help="compare CDN to Kyouka without writing")
    parser.add_argument("--version", help="pin Kyouka TruthVersion for sync")
    parser.add_argument("--update-master-db", action="store_true", help="update Kyouka master DB during sync")
    parser.add_argument("--auto-download", action="store_true", help="fetch missing sources for new")
    parser.add_argument("--kyouka-timeout", type=int, help="Kyouka timeout in seconds (10..3600)")
    parser.add_argument("--workers", type=int, help="Parallel CPU workers (0=auto, 1..64)")
    parser.add_argument("--ids", help="comma-separated IDs, e.g. 1001001, love_1812 or movie_900672401")
    parser.add_argument("--arc", help="status by ID prefix, LipSync category or all")
    parser.add_argument("--via", choices=["agent", "hybrid", "zip", "web"])
    parser.add_argument("--batch-size", type=int, help="override token budgets with 1..500 episodes per batch")
    parser.add_argument("--batch-tokens", type=int, help="run token budget (4000..500000)")
    parser.add_argument("--web-publish", action="store_true", help="require Hybrid Web publication")
    parser.add_argument("--no-web-publish", action="store_true", help="skip automatic Hybrid Web publication")
    for key in _TOKEN_BUDGET_KEYS:
        parser.add_argument("--" + key.replace("_", "-"), type=int, help="default segment token budget (4000..500000)")
    parser.add_argument("--hybrid-agent-tokens", type=int, help="default Hybrid Agent parent batch tokens (25000..2000000)")
    parser.add_argument("--hybrid-agent-segment-tokens", type=int,
                        help="default Hybrid Agent sub-group tokens aXX (4000..500000)")
    parser.add_argument("--run")
    parser.add_argument("--no-db", action="store_true", help="skip unit attribution on first dispatch")
    parser.add_argument("--no-open", action="store_true", help="skip browser and clipboard")
    parser.add_argument("--zip", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--yes", action="store_true", help="confirm deletion (required for scripted reset)")
    parser.add_argument("--word-wrap", choices=["on", "off"])
    parser.add_argument("--auto-insert-box", dest="auto_insert_box", action="store_true", default=None,
                        help="auto-split >3-line ADV dialogue into PA-04 continuation boxes")
    parser.add_argument("--no-auto-insert-box", dest="auto_insert_box", action="store_false",
                        help="disable PA-04 auto continuation box splitting")
    for name in _WORKFLOW_PATH_KEYS:
        parser.add_argument("--" + name.replace("_", "-"))
    args = parser.parse_args(argv)
    if args.action == "reset":
        if not args.scope:
            raise ValueError("reset requires --scope active|work|installed|all")
        if any(value is not None for value in (args.ids, args.arc, args.type)):
            raise ValueError("reset covers all types. Only --scope active can select a --run")
    else:
        if args.scope:
            raise ValueError("--scope requires reset")
        if args.dry_run and args.action != "collect":
            raise ValueError("--dry-run requires reset or collect")
    if args.redownload and args.action != "verify-holds":
        raise ValueError("--redownload requires verify-holds")
    if args.action == "verify-holds" and args.arc is not None:
        raise ValueError("Use --ids to select extraction holds")
    if args.via is not None and args.action not in ("new", "resume", "retry-isolated"):
        raise ValueError("--via requires new, resume or retry-isolated")
    if args.zip is not None and args.action not in ("collect", "apply"):
        raise ValueError("--zip requires collect or apply")
    if args.run is not None and args.action == "new":
        raise ValueError("--run cannot be used with new")
    dispatch = {"batch_size": args.batch_size, "batch_tokens": args.batch_tokens,
                "web_publish": args.web_publish, "no_web_publish": args.no_web_publish}
    if args.batch_size is not None or args.batch_tokens is not None or args.web_publish or args.no_web_publish:
        if args.action not in ("new", "resume", "retry-isolated"):
            raise ValueError("batch and Web publish options require new, resume or retry-isolated")
        _dispatch_options(args.via or "agent", **dispatch)
    if args.action == "publish-web" and not args.run:
        raise ValueError("publish-web requires --run")
    if args.action == "verify-run" and not args.run:
        raise ValueError("verify-run requires --run")
    if args.as_json and args.action != "verify-run":
        raise ValueError("--json requires verify-run")
    audit = args.action in ("check-integrity", "inspect-translations")
    if (args.sync_cdn or args.interactive) and not audit:
        raise ValueError("--sync-cdn and --interactive require an installed bundle scan")
    if args.fix_names and args.action != "check-integrity":
        raise ValueError("--fix-names requires check-integrity")
    if (args.deep or args.clear_cache) and args.action != "inspect-translations":
        raise ValueError("--deep and --clear-cache require inspect-translations")
    if (args.revert_wrap or args.repair_all) and args.action != "check-integrity":
        raise ValueError("--revert-wrap and --repair-all require check-integrity")
    if (args.keep_boxes or args.flatten_all) and not (args.revert_wrap or args.repair_all):
        raise ValueError("--keep-boxes and --flatten-all require --revert-wrap or --repair-all")
    if audit and (args.run or args.arc is not None):
        raise ValueError("Use --ids to select installed episodes")
    if args.action != "sync" and (args.check_only or args.update_master_db or args.version is not None):
        raise ValueError("--check-only, --version and --update-master-db require sync")
    if args.type == "all" and not audit and args.action != "sync":
        raise ValueError("--type all requires sync or an installed bundle scan")
    if args.auto_download and args.action != "new":
        raise ValueError("--auto-download requires new")
    if args.action == "sync" and (args.run or args.arc is not None):
        raise ValueError("Use --ids to select bundles for sync")
    if args.action == "retry-isolated" and (args.run or args.arc is not None):
        raise ValueError("Use --ids to select isolated episodes")
    cfg = _resolve_config_path(args.config)
    overrides = {k: getattr(args, k) for k in _WORKFLOW_PATH_KEYS if getattr(args, k)}
    overrides.update({key: getattr(args, key) for key in _TOKEN_BUDGET_KEYS if getattr(args, key) is not None})
    if args.hybrid_agent_tokens is not None:
        overrides["hybrid_agent_tokens"] = args.hybrid_agent_tokens
    if args.hybrid_agent_segment_tokens is not None:
        overrides["hybrid_agent_segment_tokens"] = args.hybrid_agent_segment_tokens
    if args.kyouka_timeout is not None:
        overrides["kyouka_timeout_seconds"] = args.kyouka_timeout
    if args.workers is not None:
        overrides["workers"] = args.workers
    if args.auto_insert_box is not None:
        overrides["auto_insert_box"] = args.auto_insert_box
    if args.output_subdir and args.output_subdir != DEFAULT_OUTPUT_SUBDIR:
        raise ValueError("CLI v4 only installs in Auto/Misora")
    if args.action == "config":
        if args.word_wrap:
            overrides["word_wrap"] = args.word_wrap == "on"
        if args.no_db:
            overrides.update(master_db=None, no_db=True)
        elif args.master_db:
            overrides["no_db"] = False
        print(save_workflow_config(cfg, overrides))
        return 0
    family = ADV if args.type in (None, "all") else FAMILIES[args.type]
    if not args.action:
        return _launcher(args, cfg, overrides, family)
    paths, _, wrap, no_db = _resolve(args, cfg, overrides, family)
    if args.action == "reset":
        return _interactive.reset_action(
            paths, cfg, args.scope, args.run, yes=args.yes, dry_run=args.dry_run,
            include_remote=not args.no_remote,
        )
    if args.action == "watch":
        return _interactive.watch_active_runs(paths, wrap, no_db, auto_apply=args.auto_apply)
    if audit:
        return _interactive.installed_tools(args, cfg, paths, wrap, no_db, args.action)
    run = args.run
    if run and args.action != "new" and paths.translation_root:
        previous = read_record(paths.work_dir, run, paths.translation_root / _RESOURCES)
        saved_family = previous.get("family", "adv")
        if args.action not in ("undo", "status") and previous.get("version") != 4:
            raise ValueError(LEGACY)
        if saved_family not in FAMILIES or (args.type and args.type != saved_family):
            raise ValueError("run family mismatch")
        family = FAMILIES[saved_family]
        paths, _, wrap, no_db = _resolve(args, cfg, overrides, family)
    if not paths.cdn_root:
        raise ValueError("configure cdn_root")
    if not paths.translation_root or not _is_translation_root(paths.translation_root):
        raise ValueError("configure translation_root")
    lib = Library(paths, wrap, family, launch=not args.no_open)
    if args.action == "sync":
        families = FAMILIES.values() if args.type in (None, "all") else (family,)
        options = {"families": families, "ids": args.ids, "version": args.version,
                   "update_master_db": args.update_master_db}
        if args.check_only:
            return lib.sync_cdn(check_only=True, **options)
        ensure_safe_directory(lib.state)
        with lock(lib.state):
            return lib.sync_cdn(**options)
    ready = _is_cdn_root(paths.cdn_root, family, work_dir=paths.work_dir)
    if not ready and not args.auto_download and args.action != "undo":
        raise ValueError("configure cdn_root or run sync first")
    if args.action == "status":
        lib.scan()
        lib.show("" if args.arc == "all" else args.arc)
        if lib.isolations:
            print("Open isolations", len(lib.isolations))
        return 0
    ensure_safe_directory(lib.state)
    with lock(lib.state):
        if args.action == "undo" and run:
            lib.runs = {run: lib.read_run(run)}
            return lib.remove(run, "undo", args.yes)
        selector = args.ids if args.ids is not None else args.arc
        if args.auto_download and not ready:
            if not selector:
                raise ValueError("Use --ids for the first download or run sync first")
            if lib.sync_cdn(ids=selector):
                return 1
        lib.scan(inspect_ids=())
        if args.action == "verify-holds":
            if run and run not in lib.runs:
                raise ValueError("select an existing --run")
            ids = [sid.strip() for sid in args.ids.split(",")] if args.ids is not None else None
            return lib.verify_holds(run=run, ids=ids, redownload=args.redownload)
        if args.action == "retry-isolated":
            return lib.retry_isolated(args.ids, via=args.via or "agent", no_db=no_db, **dispatch)
        if args.action == "new":
            ids = select_targets(selector, lib.manifest, family, lib.new) if selector is not None else None
            if args.auto_download and ready:
                missing = (set(ids if ids is not None else lib.new) - lib.available
                           - lib.installed.keys() - lib.empty.keys() - lib.busy.keys() - lib.proven)
                if missing:
                    if lib.sync_cdn(ids=sorted(missing)):
                        return 1
                    lib.scan(inspect_ids=())
            lib.inspect(ids if ids is not None else lib.new)
            run = lib.create(ids, no_db=no_db)
            if not run:
                return 0
        elif run not in lib.runs:
            raise ValueError("select an existing --run")
        if args.action in ("new", "resume"):
            record = lib.current(run)
            if (args.action == "resume" and not args.via and record["active"]
                    and (record.get("agent_hash") or record.get("batches"))):
                lib.prepare(run)
                lib.handoff(run)
                return 0
            return lib.send(run, args.via or "agent", no_db=no_db, **dispatch)
        if args.action == "publish-web":
            return lib.publish_web(run)
        if args.action == "verify-run":
            return lib.verify_run(run, as_json=args.as_json)
        if args.action == "collect":
            if args.dry_run:
                return lib.collect(run, args.zip, dry_run=True)
            if not args.zip and lib.current(run).get("via") == "agent":
                return lib.apply(run)
            return lib.collect(run, args.zip)
        if args.action == "apply":
            if args.zip and lib.current(run).get("batches"):
                return lib.collect(run, args.zip)
            return lib.apply(run)
        return lib.remove(run, args.action, args.yes)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (EOFError, KeyboardInterrupt):
        sys.exit(1)
    except _ERRORS as error:
        sys.exit(f"Story: {error}")
