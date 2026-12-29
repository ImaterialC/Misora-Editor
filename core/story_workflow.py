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

from . import story_apply, story_holds, story_kyouka, story_reset
from . import story_dashboard as dashboard
from . import story_worker as worker
from .bundle_io import BundleIOError
from .glossary_v4 import Assignment, load, units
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
    DEFAULT_OUTPUT_SUBDIR, DEFAULT_HYBRID_BATCH_TOKENS, DEFAULT_ZIP_BATCH_TOKENS,
    DEFAULT_WEB_BATCH_TOKENS, MIN_BATCH_TOKENS, MAX_BATCH_TOKENS, BATCH_OVERHEAD_TOKENS,
    _TOKEN_BUDGET_KEYS, IGNORED_RESOURCE_DIRS, STORY_WORKFLOW_ENV_VARS, _WORKFLOW_PATH_KEYS,
    _CONFIG_ENV_VAR, WorkflowPaths, validate_batch_tokens, validate_output_subdir,
    normalize_workflow_config, load_misora_config, save_workflow_config, _is_translation_root,
    _is_cdn_root, _safe_child_dirs, _regular_db, discover_workflow_paths, resolve_workflow_paths,
    InstalledBundle, _latest_manifest, _has_disk_manifest, _read, _classify_resource_path,
    _raise_scan_error, _scan_redirected_resources, _paths_overlap_resolved, _resolve_config_path,
    select_targets, manifest_rows, lock, checked, _read_kyouka_inventory, _load_kyouka_inventory,
    _save_kyouka_inventory, _snapshot_path, _source_path, _local_status, _sync_ids,
)
from . import story_dispatch as _dispatch
from .story_dispatch import (
    _MAX_ZIP_ENTRIES, RUN, LEGACY, _RECEIPT_ALERTS, PROMPT, AGENT, DIRECT, _web_prompt,
    _batch_prompts, FAMILY_LABEL, render_agents_md, _check_batch_size, _group_key, partition_episodes,
    estimate_episode_tokens, partition_episodes_by_tokens, _dispatch_options, _validate_dispatch,
    _transport, read_record, _read_isolation_ledger, _save_isolation_ledger, record_isolation,
    resolve_isolation, open_isolations, _job_files, _write_job, _write_zip, _prune_backups,
    _publish_dispatch, _reply_name, _same_reply, _read_zip, _archive_return,
)
from . import story_web as _web
from .story_web import (
    _WEB_PREFIX, _GITHUB_HTTPS_REMOTE, _GITHUB_SSH_REMOTE, _git_process, _git_bytes, _git,
    _infer_web_repo, _validate_web_repo, _sync_web_repo, _publish_web, _fetch_web_refs, _web_entries,
    _web_blob, _web_preference,
)
from . import story_launcher as _interactive
from .story_launcher import (
    choose, _pick_path, _configure, _settings, _collect_now, _choose_dispatch, _start, _undo_latest,
    _browse, _show_runs, _menu, _ERRORS, _resolve, _launcher,
)


class Library:
    def __init__(self, paths, word_wrap, family=ADV, *, launch=False, interactive=False):
        self.interactive = interactive
        self.launch = launch
        self.paths = paths
        self.wrap = word_wrap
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

    def source(self, sid):
        return _source_path(self.paths.cdn_root, self.family, sid, self.bundle_paths)

    def sync_cdn(self, *, families=None, ids=None, version=None, check_only=False, update_master_db=False):
        """Inventory once. Callers hold the state lock for all mutating syncs."""
        return _config.sync_cdn(self, families=families, ids=ids, version=version,
                                check_only=check_only, update_master_db=update_master_db)

    def read_run(self, run):
        return read_record(self.root, run, self.resources)

    def scan(self, *, inspect_ids=None):
        cdn = self.paths.cdn_root
        path = self.paths.manifest
        try:
            version, hashes, paths = _load_kyouka_inventory(self.state, cdn, self.family)
        except (ValueError, KeyError, StoryError, OSError) as exc:
            print("Invalid Kyouka inventory:", exc)
            version, hashes, paths = None, {}, {}
        if path is None:
            try:
                path = _latest_manifest(cdn, self.family)
            except ValueError:
                if version is None:
                    raise
        use_cache = (not self.paths.manifest and version is not None
                     and (path is None or int(version) >= int(path.parent.name)))
        if use_cache:
            self.manifest_version, self.manifest = version, hashes
        else:
            self.manifest_version = path.parent.name
            self.manifest = manifest_rows(path, self.family)
        self.bundle_paths = {sid: rel for sid, rel in paths.items()
                             if sid in self.manifest and self.manifest[sid] == hashes[sid]}
        self.skipped.clear()
        self.proven = story_holds.proven_ids(self)
        self.installed, self.empty = _scan_redirected_resources(self.resources, family=self.family)
        snapshot = self.inventory
        if snapshot.exists():
            old = worker.read(snapshot)
            if old["cdn"] != str(self.sources.resolve()):
                raise ValueError("work_dir bound to different CDN")
        else:
            previous = self.manifest
            if use_cache and path and int(version) > int(path.parent.name):
                previous = manifest_rows(path, self.family)
            elif path and path.parent.name.isdigit():
                older = sorted((p for p in path.parent.parent.iterdir() if p.name.isdigit()
                                and int(p.name) < int(path.parent.name)), key=lambda p: int(p.name), reverse=True)
                for version in older:
                    try:
                        previous = manifest_rows(version / self.family.manifest, self.family)
                        break
                    except (ValueError, OSError):
                        continue
            old = {"entries": previous, "new": [], "changed": []}
        prior = old["entries"]
        self.new = set(old["new"]) | (self.manifest.keys() - prior.keys())
        self.changed = set(old["changed"]) | {i for i in prior.keys() & self.manifest.keys()
                                              if prior[i] != self.manifest[i]}
        self.runs, self.busy = {}, {}
        self.isolations = open_isolations(self.state, self.family)
        for f in sorted(self.state.glob("*.json")):
            if not RUN.fullmatch(f.stem):
                continue
            record = self.read_run(f.stem)
            if record.get("family", "adv") != self.family.name:
                continue
            self.runs[f.stem] = record
            if record.get("version") != 4:
                if not self.interactive:
                    print(f.stem, LEGACY)
                continue
            for sid in record["bindings"]:
                if not re.fullmatch(self.family.pattern, sid):
                    raise ValueError("invalid run ID")
                binding = record["bindings"][sid]
                result = self._reply(f.stem, sid) if binding and "hold" not in binding else None
                state, _, reason = story_apply.inspect_receipt(
                    sid, self.output, self.state / f.stem / (sid + ".json"),
                    expected_run=f.stem, expected_source_sha=(binding or {}).get("sha"),
                )
                if state in _RECEIPT_ALERTS:
                    print(f.stem, sid, state, reason)
                    if self.busy.get(sid) != "conflict_blocked":
                        self.busy[sid] = state
                    continue
                if sid in self.installed or not record["active"]:
                    continue
                if record.get("errors", {}).get(sid, {}).get("isolated"):
                    # Release just this run's reservation. An active retry still owns its SID.
                    continue
                if binding and "hold" in binding:
                    if sid in self.proven or record["manifest"][sid] != self.manifest.get(sid):
                        continue
                    status = "held"
                elif result and result.exists():
                    try:
                        worker.read(result)
                        status = "received"
                    except (ValueError, OSError):
                        status = "invalid result"
                else:
                    status = "queued"
                    agent_hash = _transport(record, binding).get("agent_hash") if result else None
                    if agent_hash:
                        checkpoint = checked(result.with_name(".ckpt_" + result.name))
                        try:
                            _, _, isolated, finished = worker.checkpoint_details(
                                checkpoint, agent_hash, binding["lines"])
                            if finished and isolated:
                                # Keep the reservation until apply durably records the case.
                                status = "Isolated"
                        except (ValueError, OSError):
                            status = "invalid result"
                self.busy.setdefault(sid, status)
        self.new.intersection_update(self.manifest)
        self.changed.intersection_update(self.manifest)
        self.new -= self.installed.keys() | self.busy.keys() | self.proven
        self.available = set()
        for sid in self.manifest.keys() - self.proven:
            try:
                if self.source(sid).is_file():
                    self.available.add(sid)
            except (StoryError, OSError):
                self.skipped[sid] = "unsafe CDN path"
        self.inspect(inspect_ids)

    def inspect(self, inspect_ids):
        if self.family is LIPSYNC:
            targets = self.available if inspect_ids is None else self.available.intersection(inspect_ids)
            for sid in sorted(targets - self.installed.keys() - self.empty.keys() - self.busy.keys()):
                inspection = inspect_lipsync_bundle(self.source(sid), require_japanese=True)
                if inspection.status != INSPECT_TRANSLATABLE:
                    self.skipped[sid] = "skip/" + inspection.status
                    if inspection.message and not self.interactive:
                        print(sid, inspection.message)
        self.old = {p.name for p in self.root.glob("*")
                    if re.fullmatch(self.family.pattern, p.name) and p.is_dir()}
        if self.old and not self.interactive:
            print("Legacy jobs retained:", len(self.old))

    def snapshot(self):
        worker.save(self.inventory, {"cdn": str(self.sources.resolve()),
                    "entries": self.manifest, "new": sorted(self.new), "changed": sorted(self.changed)})

    def status(self, sid):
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
        return returned if returned.exists() else self.result(run, sid)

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
        resolution = units.resolve(self.dispatch_db(no_db), glossary, no_db=no_db)
        evidence = worker.read(checked(self.paths.attribution)) if self.paths.attribution else {}
        bindings = {}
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
                        binding, fields, state, packet = build(loaded, glossary, resolution, evidence.get(sid))
                except (ValueError, IndexError, StoryError, OSError, BundleIOError) as exc:
                    bindings[sid] = {"hold": str(exc), "category": story_holds.category(str(exc), category)}
                    return
                binding["file"] = sid
                binding["lines"] = len(packet["lines"])
                binding["voices"] = len(packet.get("speakers", {}))
                binding["title"] = packet.get("meta", {}).get("title", "")
                bindings[sid] = binding
                worker.save(stage / f"{sid}.json", {"fields": fields})
                write_bytes_atomic(stage / f"{sid}.state", state.encode(), overwrite=False)
                worker.save(stage / f"{sid}.packet", packet)

            for sid in record["bindings"]:
                if sid not in self.proven:
                    stage_episode(sid)
            holds = {sid: b["category"] for sid, b in bindings.items() if "hold" in b}
            choice = _interactive.hold_options(holds, interactive=self.interactive)
            if choice in ("1", "2"):
                ids = [sid for sid, kind in holds.items() if kind != "packet validation"]
                results = story_holds.verify(self, ids, redownload=choice == "1")
                for sid, reason in results.items():
                    if reason in story_holds.EMPTY:
                        del bindings[sid]
                    elif reason == story_holds.RECOVERED:
                        stage_episode(sid)
                remaining = sum("hold" in item for item in bindings.values())
                if remaining:
                    print("Still held:", remaining)
            arcs = {}
            if self.family is ADV:
                for sid, item in bindings.items():
                    if "hold" not in item:
                        arcs.setdefault(sid[:4], []).append({"id": sid, "title": item["title"]})
            for sid, item in bindings.items():
                if "hold" in item:
                    continue
                path = stage / f"{sid}.packet"
                packet = worker.read(path)
                packet.update(episode=sid, run=run)
                if len(arcs.get(sid[:4], ())) > 1:
                    packet["arc_overview"] = arcs[sid[:4]]
                worker.save(path, packet)
                item["packet"] = worker.digest(worker.encode(packet))
            stage.rename(job)
        self.persist(record | {"phase": "sent" if bindings else "completed", "active": bool(bindings),
                               "manifest": {sid: record["manifest"][sid] for sid in bindings},
                               "glossary": glossary.digest,
                               "mode": "no-db" if no_db else "db", "bindings": bindings})

    def replay(self, run, sid, glossary):
        binding = self.runs[run]["bindings"][sid]
        job = self.jobs / run
        try:
            fields = worker.read(checked(job / f"{sid}.json"))["fields"]
            packet = worker.read(checked(job / f"{sid}.packet"))
            path = checked(job / f"{sid}.state")
            if not path.is_file() or path.stat().st_size > MAX_STATE:
                raise ValueError("invalid private state")
            state = path.read_bytes().decode()
            assignment = Assignment.from_state(glossary, state,
                                               expected_digest=binding["state"])
            agent = checked(self.exchange(run, binding.get("batch")) / "packets" / self.result(run, sid).name)
            if agent.exists() and worker.encode(worker.read(agent)) != worker.encode(packet):
                raise ValueError("agent packet changed")
            if binding["file"] == sid:
                projection = narrative_packet(assignment, fields, state)
                projection.update(episode=sid, run=run)
                if "arc_overview" in packet:
                    projection["arc_overview"] = [
                        {"id": k, "title": b["title"]} for k, b in self.runs[run]["bindings"].items()
                        if k[:4] == sid[:4] and "hold" not in b]
                expected = worker.encode(projection)
            else:
                expected = assignment.payload().encode()  # Earlier opaque v4 packets.
            if (worker.digest(worker.encode(fields)) != binding["addresses"]
                    or worker.digest(worker.encode(packet)) != binding["packet"]
                    or expected != worker.encode(packet)
                    or packet["lines"].keys() != sources(fields).keys()):
                raise ValueError("packet or addresses changed")
            return fields, packet, assignment
        except (KeyError, TypeError, OSError, ValueError, StoryError) as exc:
            raise ValueError(f"{run}/{sid}: cannot replay job: {exc}") from exc

    def prepare(self, run, *, dispatch=False, no_db=False):
        record = self.current(run)
        if not record["active"] and record["phase"] != "completed":
            raise ValueError("cancelled queue")
        glossary = load(self.glossary_path)
        if dispatch and record["phase"] == "queued":
            self.dispatch(record, glossary, no_db)
            record = self.runs[run]
        if record["phase"] not in ("sent", "completed") or record["glossary"] != glossary.digest:
            raise ValueError(f"{run}: unsent job or glossary changed")
        if record.get("mode") not in ("db", "no-db") or record["bindings"].keys() != record["manifest"].keys():
            raise ValueError(f"{run}: incomplete job")
        names = set()
        # Validate every private file before publishing or installing anything.
        for sid, binding in record["bindings"].items():
            if not isinstance(binding, dict) or not binding:
                raise ValueError(f"{run}/{sid}: missing binding")
            if "hold" not in binding:
                self.replay(run, sid, glossary)
                name = self.result(run, sid).name
                if name in names:
                    raise ValueError(f"{run}: repeated packet name")
                names.add(name)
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
                if record["via"] == "hybrid" and (not expected or expected != meta["zip_hash"]):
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
        restored, flags = worker.audit(packet, answer, assignment, sources(fields))
        return fields, restored, {"flags": flags, "gaps": list(assignment.gaps.items())}

    def episodes(self, run):
        return _interactive.episodes(self, run)

    def handoff(self, run, *, present=True):
        return _interactive.handoff(self, run, present=present)

    def _resolve_case(self, sid, run, *, stale=False):
        if sid in self.isolations:
            resolve_isolation(self.state, self.family, sid, run=run, stale=stale)
            del self.isolations[sid]

    def _quarantine(self, run, sid, glossary, answer, reason, *, hints=None, fallback=None):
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
        self.isolations[sid] = record_isolation(
            self.state, self.family, sid, run=run, source_sha=binding["sha"],
            preserved_lines=saved, isolated_slots=defects, episode_error=reason)
        print(sid, "isolated", reason, "| preserved", len(saved))
        path = self._reply(run, sid)
        return {"isolated": True, "reason": reason, "mtime": path.stat().st_mtime_ns if path.exists() else 0}

    def apply(self, run, *, rejected=None):
        if rejected is None and self.current(run).get("batches"):
            return self.collect(run)
        return self._apply_prepared(run, self.prepare(run), rejected or {})

    def _apply_prepared(self, run, glossary, rejected, *, blocked=None):
        record = self.runs[run]
        wrap = story_apply.wrapper(self.wrap and self.family is ADV)
        retrying = {sid for other in self.runs.values() if other.get("active")
                    for sid, origin in other.get("retry_of", {}).items() if origin == run}
        counts = Counter()
        errors = {}
        flags_by_id = record.setdefault("flags", {})
        for sid, binding in record["bindings"].items():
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
            if blocked and sid in blocked and not path.exists():
                errors[sid] = {"reason": blocked[sid], "mtime": 0}
                counts["held"] += 1
                continue
            try:
                saved = {}
                agent_hash = _transport(record, binding).get("agent_hash")
                checkpoint = checked(path.with_name(".ckpt_" + path.name))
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
                        reason = f"{len(isolated)} isolated, {len(held)} held"
                        errors[sid] = self._quarantine(
                            run, sid, glossary, {"version": 4, "lines": saved}, reason, hints=hints)
                        counts["isolated"] += 1
                        continue
                    if finished and held and not incoming_holds and not path.exists():
                        print(sid, "held slots", ", ".join(held))
                        counts["held"] += 1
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
                    answer = worker.read(path)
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

                story_apply.install(sid, self.source(sid), self.output, binding, fields,
                                    restored, wrap, self.receipt(run, sid), occupied,
                                    run_id=run,
                                    **({"report_movie": report_movie} if self.family is MOVIE else {}))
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
        self.handoff(run, present=False)
        summary = [f"{k} {counts[k]}" for k in
                   ("installed", "already installed", "queued", "held", "isolated", "failed")]
        if counts["superseded"]:
            summary.append(f"superseded {counts['superseded']}")
        summary.append(f"review flags {sum(flags_by_id.values())}")
        if self.family is ADV:
            summary.append("Wrap: ON" if self.wrap else "Wrap: OFF")
        print(run, " | ".join(summary))
        if counts["isolated"]:
            print(f"Run 'story.bat retry-isolated --type {self.family.name}' or choose Option 6 to retry.")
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
                       web_publish=False, no_web_publish=False):
        """Reserve a fresh run under the same lock as scan and dispatch."""
        return _dispatch.retry_isolated(self, ids, via=via, no_db=no_db, batch_size=batch_size,
                                        batch_tokens=batch_tokens, web_publish=web_publish,
                                        no_web_publish=no_web_publish)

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

    def collect(self, run, archive=None):
        return _dispatch.collect(self, run, archive)

    def remove(self, run, action, yes):
        record = self.runs[run]
        if action != "undo":
            self.current(run)
        ids = record["bindings"]
        if any(not re.fullmatch(self.family.pattern, sid) for sid in ids):
            raise ValueError("invalid receipt address")
        print(action, run, len(ids), "episodes", ", ".join(ids))
        if not yes and input("Confirm [y/N] ").lower() != "y":
            return 0
        if action == "cancel":
            record["active"] = False
            self.persist(record)
            return 0
        failed = 0
        for sid in ids:
            try:
                if action == "undo":
                    binding = ids.get(sid) if isinstance(ids, dict) else None
                    story_apply.undo(sid, self.output, self.receipt(run, sid), expected_run=run,
                                     expected_source_sha=binding.get("sha") if isinstance(binding, dict) else None)
                elif action == "clear" and ids[sid] and "file" in ids[sid]:
                    reply = self.result(run, sid)
                    self._returned(run, sid).unlink(missing_ok=True)
                    reply.unlink(missing_ok=True)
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
                                                       "check-integrity", "inspect-translations", "reset"])
    parser.add_argument("--scope", choices=story_reset.SCOPES, help="required for reset, across all types")
    parser.add_argument("--dry-run", action="store_true", help="preview reset without writing anything")
    parser.add_argument("--sync-cdn", action="store_true", help="fetch missing pristine originals only")
    parser.add_argument("--redownload", action="store_true", help="replace suspect held CDN files via Kyouka")
    parser.add_argument("--fix-names", action="store_true", help="rename verified bare installed bundles")
    parser.add_argument("--deep", action="store_true", help="bypass both inspection caches")
    parser.add_argument("--clear-cache", action="store_true", help="reset the inspection ledger before scanning")
    parser.add_argument("--interactive", action="store_true", help="offer installed bundle recovery actions")
    parser.add_argument("--type", choices=(*FAMILIES, "all"), help="default all for sync, adv or run type otherwise")
    parser.add_argument("--check-only", action="store_true", help="compare CDN to Kyouka without writing")
    parser.add_argument("--version", help="pin Kyouka TruthVersion for sync")
    parser.add_argument("--update-master-db", action="store_true", help="update Kyouka master DB during sync")
    parser.add_argument("--auto-download", action="store_true", help="fetch missing sources for new")
    parser.add_argument("--kyouka-timeout", type=int, help="Kyouka timeout in seconds (10..3600)")
    parser.add_argument("--ids", help="comma-separated IDs, e.g. 1001001, love_1812 or movie_900672401")
    parser.add_argument("--arc", help="status by ID prefix, LipSync category or all")
    parser.add_argument("--via", choices=["agent", "hybrid", "zip", "web"])
    parser.add_argument("--batch-size", type=int, help="override token budgets with 1..500 episodes per batch")
    parser.add_argument("--batch-tokens", type=int, help="run token budget (4000..500000)")
    parser.add_argument("--web-publish", action="store_true", help="require Hybrid Web publication")
    parser.add_argument("--no-web-publish", action="store_true", help="skip automatic Hybrid Web publication")
    for key in _TOKEN_BUDGET_KEYS:
        parser.add_argument("--" + key.replace("_", "-"), type=int, help="default token budget (4000..500000)")
    parser.add_argument("--run")
    parser.add_argument("--no-db", action="store_true", help="skip unit attribution on first dispatch")
    parser.add_argument("--no-open", action="store_true", help="skip browser and clipboard")
    parser.add_argument("--zip", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--yes", action="store_true", help="confirm deletion (required for scripted reset)")
    parser.add_argument("--word-wrap", choices=["on", "off"])
    for name in _WORKFLOW_PATH_KEYS:
        parser.add_argument("--" + name.replace("_", "-"))
    args = parser.parse_args(argv)
    if args.action == "reset":
        if not args.scope:
            raise ValueError("reset requires --scope active|work|installed|all")
        if any(value is not None for value in (args.ids, args.arc, args.type)):
            raise ValueError("reset covers all types. Only --scope active can select a --run")
    elif args.scope or args.dry_run:
        raise ValueError("--scope and --dry-run require reset")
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
    audit = args.action in ("check-integrity", "inspect-translations")
    if (args.sync_cdn or args.interactive) and not audit:
        raise ValueError("--sync-cdn and --interactive require an installed bundle scan")
    if args.fix_names and args.action != "check-integrity":
        raise ValueError("--fix-names requires check-integrity")
    if (args.deep or args.clear_cache) and args.action != "inspect-translations":
        raise ValueError("--deep and --clear-cache require inspect-translations")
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
    if args.kyouka_timeout is not None:
        overrides["kyouka_timeout_seconds"] = args.kyouka_timeout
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
        return _interactive.reset_action(paths, cfg, args.scope, args.run, yes=args.yes, dry_run=args.dry_run)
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
        if args.action == "collect":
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
