"""Interactive Story CLI launcher, settings and dashboard presentation."""
from __future__ import annotations

import os
import re
import sqlite3
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

from . import story_kyouka
from . import story_dashboard as dashboard
from . import story_worker as worker
from .bundle_io import BundleIOError
from .story_family import ADV, FAMILIES
from .story_files import StoryError, ensure_safe_directory, write_bytes_atomic
from .story_config import (
    _REPO_ROOT, _TOKEN_BUDGET_KEYS, validate_batch_tokens, normalize_workflow_config,
    load_misora_config, save_workflow_config, _is_translation_root, _regular_db,
    resolve_workflow_paths, select_targets, lock, checked, _workflow_module,
)
from .story_dispatch import (
    _batch_prompts, FAMILY_LABEL, _check_batch_size, _transport, _archive_return,
)


def choose(message, options):
    for i, label in enumerate(options, 1):
        print(i, label)
    choice = input(message + " (0 to cancel) > ").strip()
    if not choice or choice == "0":
        return None
    if not choice.isdigit() or not 1 <= int(choice) <= len(options):
        raise ValueError("invalid selection")
    return list(options.values())[int(choice) - 1]


def _pick_path(title, *, file=False):
    """Use a native picker only on demand. Cancel never saves a default path."""
    print(title)
    if os.name == "nt" and sys.stdin.isatty():
        dialog = "OpenFileDialog" if file else "FolderBrowserDialog"
        field = "FileName" if file else "SelectedPath"
        caption = "Title" if file else "Description"
        script = (
            "$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Windows.Forms; "
            "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
            f"$d=New-Object System.Windows.Forms.{dialog}; $d.{caption}=$env:STORY_PICKER; "
            f"if ($d.ShowDialog() -eq 'OK') {{ [Console]::Write($d.{field}) }}"
        )
        try:
            selected = subprocess.run(
                ["powershell.exe", "-NoProfile", "-STA", "-Command", script],
                env=dict(os.environ, STORY_PICKER=title), capture_output=True,
                encoding="utf-8-sig", check=True,
            ).stdout
            return Path(selected).absolute() if selected else None
        except (OSError, UnicodeError, subprocess.SubprocessError):
            print("Native picker unavailable.")
    selected = input("Path (blank to cancel) > ").strip().strip('"')
    return Path(selected).absolute() if selected else None


def _configure(cfg, key, family, sources):
    if sources[key] in ("cli", "env"):
        raise ValueError(f"Change the {sources[key]} override for {key} first.")
    title = {"translation_root": "Translation project containing src/BepInEx",
             "cdn_root": "Local CDN folder (may be empty for Kyouka sync)",
             "kyouka_root": "Kyouka folder containing kyouka_asset_explorer.py",
             "master_db": "Optional derived master database",
             "work_dir": "Local Story working folder", "web_repo_dir": "Web exchange checkout"}[key]
    path = _pick_path(title, file=key == "master_db")
    if not path:
        return False
    if key == "master_db":
        if not _regular_db(path):
            raise ValueError("Invalid database file")
        save_workflow_config(cfg, {key: str(path), "no_db": False})
    else:
        if (not checked(path).is_dir() or (key == "kyouka_root" and not story_kyouka.is_kyouka_root(path))
                or (key == "translation_root" and not _is_translation_root(path))):
            raise ValueError("Invalid " + key)
        save_workflow_config(cfg, {key: str(path)})
    return True


def _settings(cfg, paths, sources, family, wrap):
    for key, source in sources.items():
        value = ("on" if wrap else "off") if key == "word_wrap" else getattr(paths, key)
        print(f"{key} [{source}]  {value or '-'}")
    choose = _workflow_module().choose
    action = choose("Settings", {"CDN": "cdn_root", "Translation project": "translation_root",
                                 "Master DB": "master_db", "Disable DB": "off", "Auto-detect DB": "auto",
                                 "Work folder": "work_dir", "Web checkout": "web_repo_dir",
                                 "Turn word wrap " + ("off" if wrap else "on"): "wrap",
                                 "Kyouka folder": "kyouka_root", "Token budgets": "tokens"})
    if action in ("off", "auto"):
        if sources["master_db"] in ("cli", "env"):
            raise ValueError("Clear the master_db override first.")
        save_workflow_config(cfg, {"master_db": None, "no_db": action == "off"})
    elif action == "tokens":
        updates = {}
        for key in _TOKEN_BUDGET_KEYS:
            label = key.split("_")[0].upper()
            value = input(f"{label} tokens [{getattr(paths, key)}] (4000..500000, blank keeps current) > ").strip()
            if value:
                try:
                    if sources[key] == "cli":
                        raise ValueError(f"Clear the CLI override for {key} first.")
                    updates[key] = validate_batch_tokens(int(value), field=key)
                except ValueError as exc:
                    print(f"Invalid {label}: {exc}")
        if updates:
            save_workflow_config(cfg, updates)
    elif action == "wrap":
        if sources.get("word_wrap") == "cli":
            print("CLI --word-wrap overrides saved settings for this session; "
                  "restart without --word-wrap to use the saved value.")
            return
        save_workflow_config(cfg, {"word_wrap": not wrap})
    elif action:
        _configure(cfg, action, family, sources)


def _collect_now(lib, run):
    record = lib.current(run)
    via = record.get("via", "agent")
    if record.get("batches"):
        return lib.collect(run)
    if via == "agent":
        return lib.apply(run)
    if via == "web":
        return lib.collect(run, None)
    inbox = ensure_safe_directory(checked(lib.root / "inbox"))
    candidates = sorted(p for p in inbox.glob("*.zip") if checked(p).is_file())
    if len(candidates) == 1:
        archive = candidates[0]
    else:
        options = {p.name: p for p in candidates}
        archive = _workflow_module().choose("Returned ZIP", options | {"Browse...": "browse"}) if options else "browse"
        if archive == "browse":
            archive = _pick_path("Select returned results ZIP", file=True)
    if not archive:
        return
    if archive.suffix.lower() != ".zip" or not checked(archive).is_file():
        raise ValueError("Invalid ZIP path")
    if run not in archive.name and input(f"Collect {archive.name} for {run}? [y/N] ").strip().lower() not in ("y", "yes"):
        return
    code = lib.collect(run, archive)
    if lib.accepted_archive and archive.parent == inbox:
        _archive_return(inbox, run, archive)
    return code


def _choose_dispatch(lib):
    choose = _workflow_module().choose
    via = choose("Worker", {"Agent (single unbounded queue)": "agent",
                            "Hybrid (parallel Agent + ZIP batches)": "hybrid",
                            "ZIP": "zip", "Web": "web"})
    if not via:
        return None
    options = {"via": via}
    if via != "agent":
        default = getattr(lib.paths, f"{via}_batch_tokens")
        value = input(f"Token budget [default {default}] or #N episodes > ").strip()
        try:
            if value.startswith("#"):
                options["batch_size"] = int(value[1:])
                _check_batch_size(options["batch_size"])
            elif value:
                options["batch_tokens"] = validate_batch_tokens(int(value))
        except ValueError as exc:
            raise ValueError("Enter a token budget (4000..500000) or #N episodes (1..500)") from exc
    if via == "hybrid" and lib.paths.web_repo_dir:
        answer = input("Also publish batches to Web? [Y/n] ").strip().lower()
        if answer not in ("", "y", "yes", "n", "no"):
            raise ValueError("Choose Y or N")
        options["no_web_publish"] = answer in ("n", "no")
    elif via == "hybrid":
        print("Note: web_repo_dir is not configured — Hybrid batches will stay local (Agent + ZIP). "
              "Configure Web checkout in 5. Settings to enable Web publishing.")
    return options


_TYPES = {"adv": "ADV", "lipsync": "LipSync", "movie": "Movie"}
_ALL_TYPES = "All types (ADV + LipSync + Movie)"
_RULE = "-" * 66


def _targets(lib):
    """Use the same disjoint statuses as Library.eligible, without printing exclusions."""
    groups = {"new": [], "changed": [], "backlog": []}
    for sid in sorted(lib.manifest):
        status = lib.status(sid)
        if status in groups:
            groups[status].append(sid)
    return groups


def _episodes(count):
    return f"{count:,} episode" + ("" if count == 1 else "s")


def _active(lib):
    return [r for r in lib.runs.values() if r.get("version") == 4 and r["active"]]


def _all_libraries(lib):
    # All families share this launcher's paths and the caller's state lock.
    for family in _TYPES:
        if family == lib.family.name:
            yield lib
            continue
        try:
            other = _workflow_module().Library(lib.paths, lib.wrap, FAMILIES[family],
                                               launch=lib.launch, interactive=True)
            other.scan()
        except _ERRORS as exc:
            print(f"  {_TYPES[family]} unavailable, skipped: {exc}")
            continue
        yield other


def _overview(lib):
    print("Checking all types, including LipSync bundle contents...")
    libraries = list(_all_libraries(lib))
    print(f"\n{_ALL_TYPES}  |  All = new + changed + backlog")
    print("-" * 72)
    print("  Type      Manifest   Installed  Backlog  Changed    New      All  Runs")
    plans = []
    for item in libraries:
        groups = _targets(item)
        new = groups["new"]
        all_ids = new + groups["changed"] + groups["backlog"]
        plans.append((item, new, all_ids))
        print(f"  {_TYPES[item.family.name]:<9} {item.manifest_version:<10} "
              f"{len(item.installed):>9,} {len(groups['backlog']):>8,} "
              f"{len(groups['changed']):>8,} {len(new):>6,} "
              f"{len(all_ids):>8,} {len(_active(item)):>5,}")
        _show_skipped(item)
    print("-" * 72)
    return plans


def _show_skipped(lib):
    if lib.skipped:
        counts = Counter(lib.skipped.values())
        print("  Excluded:", ", ".join(f"{key.removeprefix('skip/')} {n:,}" for key, n in counts.items()))


def _target_menu(lib, groups, active):
    name = _TYPES[lib.family.name]
    total = sum(map(len, groups.values()))
    print(f"\nSTART / RESUME  |  {name}")
    _show_skipped(lib)
    print(_RULE)
    print(f"  1  New episodes only                        {_episodes(len(groups['new']))}")
    print(f"  2  All untranslated in {name:<19}  {_episodes(total)}")
    print("     Includes new, changed and backlog")
    print(f"  3  {_ALL_TYPES}")
    print("  4  Specific arc, category, IDs or range")
    if active:
        print(f"  5  Resume an active run ({len(active)})")
    print("  0  Back / Cancel")
    print(_RULE)


def _select_runs(lib, groups, choice):
    if choice == "3":
        plans = _overview(lib)
        new_count = sum(len(new) for _, new, _ in plans)
        total = sum(len(ids) for _, _, ids in plans)
        mode = _workflow_module().choose("Across available types", {
            f"New only ({_episodes(new_count)})": "new",
            f"All untranslated ({_episodes(total)})": "all",
        })
        if not mode:
            return []
        return [(item, new if mode == "new" else ids) for item, new, ids in plans]
    if choice == "4":
        examples = {
            "adv": "Arc 1419 | IDs 5222000,5222007 | Range 5222000-5222007",
            "lipsync": "Category love | IDs love_1812,shiori_1001",
            "movie": "Prefix 900 | ID movie_900672401 | Range 900672401-900672405",
        }
        print(examples[lib.family.name])
        query = input("Selection (blank to cancel) > ").strip()
        if not query:
            return []
        ids = select_targets(query, lib.manifest, lib.family, lib.new)
        return [(lib, lib.eligible(ids))]
    if choice == "1":
        return [(lib, groups["new"])]
    if choice == "2":
        return [(lib, groups["new"] + groups["changed"] + groups["backlog"])]
    raise ValueError("Choose a listed target number.")


def _start(lib, no_db, run=None):
    if run:
        _check_db(lib, no_db, run)
        options = _choose_dispatch(lib)
        if options:
            lib.send(run, no_db=no_db, **options)
        return

    active = _run_choices(lib)
    groups = _targets(lib)
    _target_menu(lib, groups, active)
    choice = input("Target > ").strip()
    if choice in ("", "0"):
        return
    if choice == "5" and active:
        _resume(lib, no_db, active)
        return
    plans = _select_runs(lib, groups, choice)
    if not plans:
        return
    total = sum(len(ids) for _, ids in plans)
    if not total:
        print("No eligible episodes.")
        return
    _check_db(lib, no_db)
    for item, ids in plans:
        detail = ", ".join(ids[:3]) + (f" ... +{len(ids)-3:,}" if len(ids) > 3 else "")
        print(f"  {_TYPES[item.family.name]}  {_episodes(len(ids))}  {detail or 'Skipped'}")
    if total > 12 and input(f"Queue all {_episodes(total)}? [y/N] ").strip().lower() not in ("y", "yes"):
        return
    options = _choose_dispatch(lib)
    if not options:
        return
    results = []
    for item, ids in plans:
        if not ids:
            continue
        name = _TYPES[item.family.name]
        run_id = None
        try:
            run_id = item.create(ids, no_db=no_db)
            if not run_id:
                results.append(f"{name}  No eligible episodes")
                continue
            code = item.send(run_id, no_db=no_db, **options)
            sent = not code and item.current(run_id)["phase"] == "sent"
            results.append(f"{name}  {run_id}  " + ("Dispatched" if sent else "Needs review"))
        except _ERRORS as exc:
            results.append(f"{name}  {run_id or 'Creation'} failed: {exc}")
    print("\nRun summary", *results, sep="\n  ")
    if len(results) > 1:
        print("Switch type with 4 to resume or collect each run.")


def _check_db(lib, no_db, run=None):
    if not no_db and not _regular_db(lib.paths.master_db) and (
        not run or lib.current(run)["phase"] == "queued"
    ):
        raise ValueError("Configured DB unavailable. Fix or clear it in 5. Settings / Paths.")


def _undo_latest(lib):
    latest = {}
    for run, record in lib.runs.items():
        installed = []
        for sid in record.get("bindings", {}):
            if not isinstance(sid, str) or not re.fullmatch(lib.family.pattern, sid):
                print("Skipping invalid receipt ID:", sid)
                continue
            path = lib.receipt(run, sid)
            if path.exists() and worker.read(path)["state"] in ("installed", "pending", "undo_pending"):
                installed.append((path.stat().st_mtime_ns, lib.family.filename(sid)))
        if installed:
            latest[run] = installed
    if not latest:
        print("No installed receipts for this type.")
        return
    run = max(latest, key=lambda r: max(latest[r]))
    print("Undo", run, *[name for _, name in latest[run]], sep="\n")
    lib.remove(run, "undo", False)


def _browse(lib):
    prefix = input("Arc or category (blank for all) > ").strip().lower()
    ids = sorted(sid for sid in lib.manifest.keys() | lib.installed.keys() | lib.empty.keys()
                 if sid.startswith(prefix) or sid.removeprefix("movie_").startswith(prefix))
    lib.inspect(ids)
    for sid in ids:
        entry = lib.installed.get(sid)
        print(sid, lib.status(sid), entry.rel_path if entry else "")


def _run_choices(lib):
    records = sorted(_active(lib), key=lambda r: r.get("created", 0), reverse=True)
    return {f"{r['run']}  [{r.get('via', 'queued')}]  {_episodes(len(r['bindings']))}": r["run"]
            for r in records}


def _show_runs(lib):
    active = _run_choices(lib)
    groups = _targets(lib)
    print(f"\nMISORA STORY  |  {_TYPES[lib.family.name]}  |  Manifest {lib.manifest_version}"
          f"  |  Wrap {'ON' if lib.wrap else 'OFF'}")
    print(_RULE)
    print(f"  Installed {len(lib.installed):,}    Backlog {len(groups['backlog']):,}"
          f"    Changed {len(groups['changed']):,}    New {len(groups['new']):,}")
    print(f"  Active runs {len(active)}    Busy {len(lib.busy):,}    Isolated {len(lib.isolations):,}")
    if lib.family.name == "lipsync":
        print("  LipSync estimates are checked before target selection.")
    legacy = len(lib.old) + sum(r.get("version") != 4 for r in lib.runs.values())
    if legacy:
        print(f"  (Legacy jobs retained: {legacy})")
    print(_RULE)
    print("  TRANSLATION / RUNS")
    print("   1  Start / Resume              2  Collect & Apply to Game")
    print("   3  Undo Last Apply             6  Retry Isolated Episodes")
    print("\n  INTEGRITY & INSPECTION")
    print("   7  Check Installed Integrity   8  Inspect Translations")
    print("   9  All Types Overview")
    print("\n  SYNC & SETTINGS")
    print("   4  Switch Type / Browse        5  Settings / Paths")
    print("  10  Sync CDN via Kyouka (S)")
    print(_RULE)
    print("   0  Exit")
    return active


def _resume(lib, no_db, active, *, collect=False):
    if not active:
        print("No active run for this type.")
        return
    run = next(iter(active.values())) if len(active) == 1 else _workflow_module().choose("Active run", active)
    if not run:
        return
    record = lib.current(run)
    if not record["active"]:
        raise ValueError("Run closed while waiting. Refresh the menu.")
    if collect:
        _collect_now(lib, run)
        return
    try:
        lib.handoff(run)
    except (OSError, ValueError, StoryError) as exc:
        print("Cannot present this job:", exc)
    actions = {"Collect & Apply": "collect", "Resend unfinished from scratch": "resend",
               "Cancel run": "cancel"}
    if record.get("via") == "hybrid" and record.get("batches") and not record.get("exchange"):
        actions["Publish batches to Web"] = "publish"
    action = _workflow_module().choose(f"Run {run}", actions)
    if action == "publish":
        lib.publish_web(run)
    elif action == "collect":
        _collect_now(lib, run)
    elif action == "resend":
        _start(lib, no_db, run)
    elif action == "cancel" and input(f"Cancel {run}? [y/N] ").strip().lower() in ("y", "yes"):
        lib.remove(run, "cancel", False)


def _menu(lib, no_db, active, command):
    if command == "1":
        _start(lib, no_db)
    elif command == "2":
        _resume(lib, no_db, active, collect=True)
    elif command == "9":
        _overview(lib)
    elif command == "3":
        _undo_latest(lib)
    elif command == "6":
        if not lib.isolations:
            print("No open isolations for this type.")
            return
        options = _choose_dispatch(lib)
        if options:
            lib.retry_isolated(no_db=no_db, **options)


_ERRORS = (OSError, sqlite3.Error, ValueError, KeyError, StoryError, zipfile.BadZipFile, BundleIOError)


def _resolve(args, cfg, overrides, family):
    raw = load_misora_config(cfg)
    saved = normalize_workflow_config(raw.get("story_workflow"))
    paths, sources = resolve_workflow_paths(saved, cli=overrides, raw_config=raw,
                                            repo_root=_REPO_ROOT, family=family)
    wrap = args.word_wrap == "on" if args.word_wrap else saved.get("word_wrap", False)
    if args.word_wrap is not None:
        sources["word_wrap"] = "cli"
    no_db = args.no_db or (not paths.master_db and saved.get("no_db") is True)
    return paths, sources, wrap, no_db


def _launcher(args, cfg, overrides, family):
    guided = True
    while True:
        paths, sources, wrap, no_db = _resolve(args, cfg, overrides, family)
        no_db = no_db or not paths.master_db
        if not no_db and not _regular_db(paths.master_db):
            print("Configured DB unavailable. Fix or clear it in 5. Settings / Paths before dispatch.")
        lib = None
        try:
            for key, valid in (("cdn_root", lambda p: not checked(p).exists() or p.is_dir()),
                               ("translation_root", _is_translation_root)):
                path = getattr(paths, key)
                if not path or not valid(path):
                    if guided and sources[key] not in ("cli", "env") and _configure(cfg, key, family, sources):
                        break
                    raise ValueError("Configure " + key + " or switch type.")
            else:
                guided = False
                lib = _workflow_module().Library(paths, wrap, family, launch=not args.no_open, interactive=True)
                ensure_safe_directory(lib.state)
                with lock(lib.state):
                    lib.scan(inspect_ids=())
                    lib.snapshot()
                    _show_runs(lib)
                # Waiting at the main prompt must not block a scripted apply.
                command = input("Story > ").strip()
                if command in ("1", "2", "3", "6", "9"):
                    try:
                        with lock(lib.state):
                            if family.name == "lipsync" and command in ("1", "9"):
                                print("Checking LipSync bundle contents...")
                            lib.scan(inspect_ids=None if command in ("1", "9") else ())
                            _menu(lib, no_db, _run_choices(lib), command)
                    except _ERRORS as exc:
                        print("Story:", exc)
                    continue
            if not lib:
                continue  # Reload configuration after each successful pick.
        except _ERRORS as exc:
            print("Story:", exc)
            guided = False
            print("7 Check Installed Integrity     8 Inspect Installed Translations")
            command = input("Enter Retry | S. Sync CDN via Kyouka | 4 Switch Type | 5 Settings | 0 Exit > ").strip()
            lib = None
        try:
            if command == "0":
                return 0
            if command in ("7", "8"):
                action = "check-integrity" if command == "7" else "inspect-translations"
                installed_tools(args, cfg, paths, wrap, no_db, action, launcher=True)
            elif command.lower() in ("s", "10"):
                if not paths.cdn_root or not paths.translation_root or not _is_translation_root(paths.translation_root):
                    raise ValueError("Configure CDN and translation project in Settings first.")
                scope = _workflow_module().choose("Sync CDN", {
                    f"Current type ({_TYPES[family.name]})": (family,),
                    _ALL_TYPES: tuple(FAMILIES.values()),
                })
                if not scope:
                    continue
                lib = lib or _workflow_module().Library(paths, wrap, family, launch=not args.no_open, interactive=True)
                ensure_safe_directory(lib.state)
                with lock(lib.state):
                    if lib.sync_cdn(families=scope):
                        print("Some Kyouka downloads failed.")
            elif command == "5":
                _settings(cfg, paths, sources, family, wrap)
            elif command == "4":
                options = {FAMILY_LABEL[k]: value for k, value in FAMILIES.items()}
                if lib:
                    options["Browse current type"] = "browse"
                choice = _workflow_module().choose("Type", options)
                if choice == "browse":
                    _browse(lib)
                elif choice:
                    family = choice
            elif command:
                print("Invalid command. Enter 1-10, S, or 0.")
        except _ERRORS as exc:
            print("Story:", exc)


def _report_installed(rows):
    counts = Counter(r.status for r in rows)
    print("Installed", len(rows), *(f"{key}={n}" for key, n in sorted(counts.items())))
    affected = {}
    for row in rows:
        if getattr(row, "cdn_missing", False):
            print(row.item.relative, "cdn_missing", row.cdn_warning)
        if getattr(row, "jp_labels", 0):
            print(row.item.relative, "JP nameplates (info)", row.jp_labels)
        if row.status in ("OK", "CLEAN", "CLEAN_CACHED"):
            continue
        label = f"{row.item.relative}  {row.status}"
        affected[label] = row
        print(label, row.reason)
        if hasattr(row, "size"):
            print(" ", row.size, "bytes", row.sha, "verified backups", len(row.backups))
        for finding in getattr(row, "findings", ()):
            slot = finding.slot
            print(" ", finding.status, slot.key, "box", slot.box, "segment", slot.segment,
                  repr(finding.original or slot.text[:160]))
    return affected


def _retranslate(audit, row, wrap, no_db, launch):
    from .bundle_integrity import quarantine

    item = row.item
    original = audit.pristine(item)
    if not audit.paths.work_dir or not item.source.version:
        raise ValueError("Configure Auto Story with a work directory and manifest before dispatch")
    lib = _workflow_module().Library(audit.paths, wrap, item.family, launch=launch)
    options = _choose_dispatch(lib)
    if not options:
        return
    lib.dispatch_db(no_db)
    with lock(ensure_safe_directory(lib.state)):
        lib.scan(inspect_ids=[item.sid])
        if (lib.manifest_version != item.source.version or item.sid not in lib.manifest
                or lib.source(item.sid) != item.source.path):
            raise ValueError("Auto Story selected a different CDN source. Refresh before dispatch.")
        if item.sid in lib.busy or item.sid in lib.isolations or item.sid in lib.skipped:
            raise ValueError(f"Resolve Auto Story status before dispatch: {lib.status(item.sid)}")
    parked = quarantine(audit, row, original=original)
    print("Quarantined", parked)
    with lock(lib.state):
        lib.scan(inspect_ids=[item.sid])
        if (lib.manifest_version != item.source.version or item.sid not in lib.manifest
                or audit.source(item.family, item.sid) != item.source
                or lib.source(item.sid) != item.source.path or audit.pristine(item).sha != original.sha):
            raise ValueError("CDN changed. Quarantine preserved, refresh before dispatch.")
        run = lib.create([item.sid], no_db=no_db)
        if run:
            lib.send(run, no_db=no_db, **options)
        else:
            print("Quarantine preserved. Resolve the reservation or receipt before starting a new run.")


def _installed_action(audit, row, wrap, no_db, launch):
    from datetime import datetime
    from . import bundle_integrity as health

    integrity = isinstance(row, health.Health)
    actions = {}
    if row.status == "NEEDS_INTEGRITY_CHECK":
        return "check-integrity"
    if row.status == "DUPLICATE_CONFLICT":
        print("Duplicate installed ID. Compare both paths and hashes before resolving manually.")
        return
    if not integrity and not row.confirmed:
        return choose("Blank slots need pristine evidence", {
            "Sync missing CDN for this ID and retry": "sync",
            "Check Installed Integrity": "check-integrity",
        })
    if row.status == "MISNAMED":
        actions[f"Auto-Rename to {row.item.canonical.name}"] = "rename"
    elif not row.item.misnamed:
        if row.status == "REPAIRABLE":
            actions["Repair vs CDN (preserve the aligned script)"] = "repair"
        if not integrity or (row.status == "CORRUPT" and row.cdn_sha):
            label = "Rebuild from pristine + XUAT (replaces the entire script)" if integrity else "Fill affected slots from XUAT"
            actions[label + " / BackUp Translation"] = "fill"
        if not integrity or row.backups:
            actions["Restore Verified Backup"] = "restore"
    if row.item.source and row.item.source.stat and row.item.source.version:
        actions["Quarantine & Re-translate"] = "queue"
    actions["Quarantine only"] = "park"
    actions["Sync missing CDN for this ID and retry"] = "sync"
    if not integrity:
        actions["Check Installed Integrity"] = "check-integrity"
    action = choose(str(row.item.relative), actions)
    if not action or action in ("check-integrity", "sync"):
        return action
    backup = None
    if action == "restore":
        backups = health.verified_backups(audit, row)
        if not backups:
            print("No verified, eligible backup found.")
            return
        choices = {}
        for b in backups:
            suffix = "" if b.remaining is None else f" · {b.remaining} issues remaining"
            date = datetime.fromtimestamp(b.mtime_ns / 1e9).isoformat(timespec="seconds")
            choices[f"{date} · {b.size} bytes · {b.path}{suffix}"] = b
        backup = choose("Verified backup", choices)
        if not backup:
            return
    if input(f"Confirm {action} for {row.item.relative} [y/N] > ").strip().lower() != "y":
        return
    if action == "queue":
        _retranslate(audit, row, wrap, no_db, launch)
    elif action == "park":
        print("Quarantined", health.quarantine(audit, row))
    elif action == "rename":
        print("Renamed", health.auto_rename(audit, row))
        return "check-integrity"
    else:
        rollback, inspection = health.recover(audit, row, backup=backup, fill=action == "fill")
        print("Rollback", rollback, "·", inspection.status)
        return "inspect-translations"


def installed_tools(args, cfg, paths, wrap, no_db, action, *, launcher=False):
    from .bundle_integrity import Audit, auto_rename, check_integrity
    from .story_family import family_for
    from .translation_inspector import inspect_translations

    families = tuple(FAMILIES.values()) if args.type in (None, "all") else (FAMILIES[args.type],)
    ids = None
    if args.ids is not None:
        ids = {sid.strip() for sid in args.ids.split(",")}
        if any(family_for(sid) not in families for sid in ids):
            raise ValueError("ID does not match --type")
    audit = Audit(paths, config_path=cfg.absolute(), backup_dir=load_misora_config(cfg).get("backup_folder"))
    sync, deep, clear, fix = args.sync_cdn, args.deep, args.clear_cache, args.fix_names
    if launcher:
        choices = {_ALL_TYPES: tuple(FAMILIES.values())}
        choices.update({FAMILY_LABEL[f.name]: (f,) for f in FAMILIES.values()})
        families = choose("Scope", choices)
        if not families:
            return 0
        sync = input("Sync missing CDN originals via Kyouka [y/N] > ").strip().lower() == "y"
        if action == "inspect-translations":
            mode = input("Enter Incremental | D Deep | C Clear cache and rescan > ").strip().lower()
            deep, clear = mode == "d", mode == "c"
    while True:
        selection = dict(families=families, ids=ids, sync_cdn=sync)
        if action == "check-integrity":
            rows = check_integrity(audit, **selection)
            if fix:
                for row in rows:
                    if row.status == "MISNAMED":
                        print("Renamed", auto_rename(audit, row))
                rows = check_integrity(audit, families=families, ids=ids)
        else:
            rows = inspect_translations(audit, deep=deep, clear_cache=clear, **selection)
        affected = _report_installed(rows)
        sync = clear = fix = False
        if not (launcher or args.interactive) or not affected:
            return int(bool(affected) and not launcher)
        row = choose("Recover or inspect one installed file", affected)
        if not row:
            return 0
        try:
            next_action = _installed_action(audit, row, wrap, no_db, not args.no_open)
        except _ERRORS as exc:
            print("Recovery stopped:", exc)
            continue
        if not next_action:
            return 0
        ids = {row.item.sid}
        sync = next_action == "sync"
        if not sync:
            action = next_action
        deep, clear, fix = True, False, False


def episodes(lib, run):
    record = lib.current(run)
    rows = []
    for sid, binding in record["bindings"].items():
        item = binding or {}
        reason = item.get("hold", "")
        status = "Held" if reason else "Pending"
        if sid in lib.installed or sid in lib.empty:
            failure = record.get("errors", {}).get(sid)
            if failure and failure.get("collision"):
                status, reason = "Held", failure["reason"]
            elif sid in lib.empty or lib.installed[sid].duplicates:
                status, reason = "Held", "conflicting output files"
            else:
                status = "Installed"
        elif "file" in item:
            reply = lib._reply(run, sid)
            checkpoint = checked(reply.with_name(".ckpt_" + reply.name))
            try:
                if reply.exists():
                    answer = worker.read(reply)
                    if answer.get("version") != 4 or not isinstance(answer.get("lines"), dict):
                        raise ValueError("invalid reply")
                    status = "Ready"
                elif checkpoint.exists() and _transport(record, item).get("agent_hash"):
                    _, held, isolated, finished = worker.checkpoint_details(
                        checkpoint, _transport(record, item)["agent_hash"], item.get("lines"))
                    if isolated and finished:
                        status, reason = "Isolated", f"{len(isolated)} isolated, {len(held)} held"
                    elif held:
                        reason = ", ".join(f"{k}: {v}" for k, v in held.items())
                        status = "Held" if finished else "Pending"
            except (OSError, ValueError) as exc:
                status, reason = "Held", str(exc)
            failure = record.get("errors", {}).get(sid)
            if (failure and not failure.get("collision")
                    and (not reply.exists() or failure["mtime"] == reply.stat().st_mtime_ns)):
                status = "Isolated" if failure.get("isolated") else "Held"
                reason = failure["reason"]
        rows.append({"id": sid, "batch": item.get("batch", ""), "title": item.get("title", ""),
                     "lines": item.get("lines", 0), "voices": item.get("voices", 0),
                     "status": status, "reason": reason, "flags": record.get("flags", {}).get(sid, 0)})
    return rows


def handoff(lib, run, *, present=True):
    record = lib.current(run)
    via = record.get("via", "agent")
    prompt = record.get("prompt", "")
    dest = record.get("destination", str(lib.exchange(run)))
    rows = lib.episodes(run)
    statuses = {row["id"]: row["status"] for row in rows}
    batches = []
    groups = record.get("batches", {})
    if not groups and via in ("zip", "web") and record.get("outstanding"):
        # Display a single card without changing legacy transport paths or bindings.
        outstanding = set(record["outstanding"])
        ids = sorted(sid for sid, b in record["bindings"].items() if b.get("file") in outstanding)
        if ids:
            meta = dict(record, ids=ids)
            if via == "zip":
                meta["zip"] = dest
            else:
                meta.update(web_url=dest, web_prefix=record.get("exchange"))
            groups = {"b01": meta}
            for row in rows:
                if record["bindings"][row["id"]].get("file") in outstanding:
                    row["batch"] = "b01"
    for bid, meta in groups.items():
        ids = meta["ids"]
        counts = Counter(statuses[sid] for sid in ids)
        slug = record.get("web_slug")
        if not slug and meta.get("web_url"):
            slug = meta["web_url"].removeprefix("https://github.com/").split("/blob/", 1)[0]
        prompts = _batch_prompts(run, lib.family, folder=meta.get("folder"), zip_path=meta.get("zip"),
                                 web_slug=slug, web_prefix=meta.get("web_prefix"),
                                 web_branch=meta.get("web_branch", f"misora/{run}/{bid}"))
        batches.append({"id": bid, "count": len(ids), "first_id": ids[0], "last_id": ids[-1],
                        "est_tokens": meta.get("est_tokens"), "oversized": meta.get("oversized", False),
                        "folder": meta.get("folder"), "zip": meta.get("zip"), "web_url": meta.get("web_url"),
                        **{f"{lane}_prompt": text for lane, text in prompts.items()},
                        "counts": {s: counts[s] for s in ("Installed", "Ready", "Pending", "Isolated", "Held")}})
    view = {"run": run, "family": FAMILY_LABEL[lib.family.name], "mode": "ZIP" if via == "zip" else via.title(),
            "db": record.get("mode", "queued"), "path": dest, "prompt": "" if batches else prompt, "episodes": rows,
            "batches": batches, "open_isolations": len(lib.isolations), "complete": record["phase"] == "completed"}
    if lib.family is ADV:
        view["wrap"] = "Wrap ON" if lib.wrap else "Wrap OFF"
    path = checked(lib.root / "dashboards" / run / "story_dashboard.html")
    write_bytes_atomic(path, dashboard.render(view).encode())
    if present:
        if via == "agent" and prompt and any(r["status"] == "Pending" for r in rows):
            if record.get("agent_hash"):
                worker.check_job_hygiene(lib.exchange(run), expected=record["agent_hash"])
            if lib.launch and dashboard.copy_to_clipboard(prompt):
                print("Prompt copied. Press Ctrl+V in your Agent.")
            else:
                print("Agent prompt:", lib.exchange(run) / "PROMPT.txt")
        dashboard.open_dashboard(path, enabled=lib.launch)
        print("Dashboard:", path)
        if record.get("batches"):
            print(len(batches), "batches |", len(rows), "episodes |", dict(Counter(statuses.values())))
        else:
            print({"agent": "Job directory:", "zip": "ZIP:", "web": "Web:"}[via], dest)
        print("When ready, choose 2 in story.bat or run story.bat apply --run" if via == "agent"
              else "Collect with Option 2 in story.bat for run", run)
    return rows
