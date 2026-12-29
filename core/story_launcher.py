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

from . import story_kyouka, story_reset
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


def _option(key, title, description):
    print(f"  {key!s:>2}  {title}")
    for line in description.splitlines():
        print("      " + line)


def choose(message, options):
    print(f"\n{message}")
    print(_RULE)
    for i, entry in enumerate(options, 1):
        _option(i, *entry)
    _option(0, "Back", "Leave this selection without taking action.")
    print(_RULE)
    choice = input("Choice > ").strip()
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
    action = choose("Settings / Paths", {
        ("CDN", "Choose the local source folder for all three story types."): "cdn_root",
        ("Translation project", "Locate installed files and the project glossary under src and docs."): "translation_root",
        ("Master DB", "Choose a derived database for additional story context."): "master_db",
        ("Disable DB", "Prepare jobs without database context. Keep the database file."): "off",
        ("Auto-detect DB", "Clear the saved override and search for a database automatically."): "auto",
        ("Work folder", "Choose where to store jobs and receipts. Existing jobs stay put."): "work_dir",
        ("Web checkout", "Choose the Git checkout used to exchange Web batches."): "web_repo_dir",
        ("Turn word wrap " + ("off" if wrap else "on"), "Change automatic line wrapping for future ADV jobs only."): "wrap",
        ("Kyouka folder", "Locate Kyouka Asset Explorer for CDN downloads."): "kyouka_root",
        ("Token budgets", "Set batch sizes for Hybrid, ZIP and Web. Agent has no limit."): "tokens",
    })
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
        options = {(p.name, f"Use this returned archive for {run}."): p for p in candidates}
        archive = "browse"
        if options:
            options[("Browse...", "Pick another returned ZIP file.")] = "browse"
            archive = _workflow_module().choose("Returned ZIP", options)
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
    via = choose("Dispatch Mode", {
        ("Agent", "Give a local agent one queue per type, with no batch limit.\nNo ZIP files or Web publishing."): "agent",
        ("Hybrid", "Split work into batches for local agents and ZIP sharing.\nOptionally publish to Web if a checkout is configured."): "hybrid",
        ("ZIP", "Export batches as archives to share manually. Collect returned\nZIP files later. No Web checkout needed."): "zip",
        ("Web", "Publish batches to worker branches in the configured Git repo.\nCollect replies from Git without exchanging ZIP files."): "web",
    })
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


def _scan_libraries(base, *, snapshot=False, inspect=True):
    """Scan under the shared state lock, even when one family lacks a manifest."""
    libraries = []
    for key in _TYPES:
        family = FAMILIES[key]
        try:
            lib = base if family == base.family else _workflow_module().Library(
                base.paths, base.wrap, family, launch=base.launch, interactive=True)
            lib.scan(inspect_ids=None if inspect else ())
            if snapshot:
                lib.snapshot()
        except _ERRORS as exc:
            print(f"  {_TYPES[family.name]} unavailable, excluded from totals: {exc}")
            continue
        libraries.append(lib)
    if not libraries:
        raise ValueError("No story inventories available. Check paths or sync the CDN.")
    return libraries


def _counts(groups):
    return Counter({key: sum(len(group[key]) for group in groups)
                    for key in ("new", "changed", "backlog")})


def _target_menu(counts):
    print("\nStart / Resume Translation")
    print(_ALL_TYPES)
    print(_RULE)
    _option(1, f"New only ({_episodes(counts['new'])})",
            "Queue newly added episodes across all types. Automatically skip\n"
            "Installed/Global files, changed episodes and older backlog.")
    _option(2, f"All untranslated ({_episodes(counts.total())})",
            "Queue New + Changed + Backlog across all types. Automatically skip\n"
            "Installed/Global files. Confirm before queuing more than 12 episodes.")
    _option(3, "Specific target (Arc / IDs / Range / Single Type)",
            "Choose ADV, LipSync or Movie, then filter or queue that type only.\n"
            "Installed/Global files are skipped. You can also resume an active run.")
    _option(0, "Back to Main Menu", "Return without creating or changing a run.")
    print(_RULE)


def _select_runs(libraries, groups, choice, no_db):
    if choice in ("1", "2"):
        return [(lib, group["new"] if choice == "1" else
                 group["new"] + group["changed"] + group["backlog"])
                for lib, group in zip(libraries, groups)]
    if choice != "3":
        raise ValueError("Choose a listed target number.")
    examples = {
        "adv": "Arc 1419, IDs 5222000,5222007 or range 5222000-5222007.",
        "lipsync": "Category love or IDs love_1812,shiori_1001.",
        "movie": "Prefix 900, ID movie_900672401 or range 900672401-900672405.",
    }
    choices = {(_TYPES[item.family.name], examples[item.family.name]): item for item in libraries}
    active = _run_choices(libraries)
    if active:
        choices[("Resume an active run", "Open an existing job without queuing new episodes.")] = "resume"
    lib = _workflow_module().choose("Specific target", choices)
    if not lib:
        return []
    if lib == "resume":
        _resume(no_db, active)
        return []
    print(examples[lib.family.name])
    print("Enter a selector, 'all' for all untranslated or 'new' for new only.")
    query = input("Selection (blank to cancel) > ").strip()
    if not query:
        return []
    ids = select_targets(query, lib.manifest, lib.family, lib.new)
    return [(lib, lib.eligible(ids))]


def _start(lib, no_db, run=None, *, libraries=None):
    if run:
        _check_db(lib, no_db, run)
        options = _choose_dispatch(lib)
        if options:
            lib.send(run, no_db=no_db, **options)
        return

    libraries = libraries or [lib]
    groups = [_targets(item) for item in libraries]
    _target_menu(_counts(groups))
    choice = input("Target > ").strip()
    if choice in ("", "0"):
        return
    plans = _select_runs(libraries, groups, choice, no_db)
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
            state = item.current(run_id)["phase"]
            label = "Needs review" if code else "Completed" if state == "completed" else "Dispatched"
            results.append(f"{name}  {run_id}  {label}")
        except _ERRORS as exc:
            results.append(f"{name}  {run_id or 'Creation'} failed: {exc}")
    print("\nRun summary", *results, sep="\n  ")
    if len(results) > 1:
        print("Use 9 to resume or 2 to collect a run from any type.")


def _check_db(lib, no_db, run=None):
    if not no_db and not _regular_db(lib.paths.master_db) and (
        not run or lib.current(run)["phase"] == "queued"
    ):
        raise ValueError("Configured DB unavailable. Fix or clear it in 5. Settings / Paths.")


def _undo_latest(libraries):
    latest = {}
    for lib in libraries:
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
                latest[run] = (lib, installed)
    if not latest:
        print("No installed receipts found.")
        return
    run = max(latest, key=lambda r: max(latest[r][1]))
    lib, installed = latest[run]
    print("Undo", run, *[name for _, name in installed], sep="\n")
    lib.remove(run, "undo", False)


def _browse(lib):
    prefix = input("Arc or category (blank for all) > ").strip().lower()
    ids = sorted(sid for sid in lib.manifest.keys() | lib.installed.keys() | lib.empty.keys()
                 if sid.startswith(prefix) or sid.removeprefix("movie_").startswith(prefix))
    lib.inspect(ids)
    for sid in ids:
        entry = lib.installed.get(sid)
        print(sid, lib.status(sid), entry.rel_path if entry else "")


def _run_choices(libraries):
    records = [(lib, r) for lib in libraries for r in _active(lib)]
    records.sort(key=lambda pair: pair[1].get("created", 0), reverse=True)
    return {(f"{_TYPES[lib.family.name]} - {r['run']}",
             f"{r.get('via', 'queued')} - {_episodes(len(r['bindings']))}. Select this run only."):
            (lib, r["run"]) for lib, r in records}


_MAIN = {
    "1": ("Start / Resume Translation",
          "Queue new or all untranslated episodes, filter a target or resume a run.\n"
          "New queues automatically skip Installed/Global files."),
    "2": ("Collect & Apply",
          "Check returned work for one active run and install verified results.\n"
          "Unfinished work stays open."),
    "3": ("Undo Last Apply",
          "Review the most recent installation across all types. Confirm to undo\n"
          "that run using its saved receipts."),
    "4": ("Browse Episodes",
          "View IDs, status and installed paths by type. No jobs are created."),
    "5": ("Settings / Paths",
          "Set folders, database, word wrap and batch budgets for future work."),
    "6": ("Retry Isolated",
          "Retry open translation failures across all types. Skip busy, stale\n"
          "and installed episodes. Web retries start from scratch."),
    "7": ("Check Installed Integrity",
          "Check bundle names, structure and alignment against CDN originals.\n"
          "Review repairs without checking for untranslated lines."),
    "8": ("Inspect Installed Translations",
          "Find Japanese text and missing lines in installed scripts.\n"
          "Review findings before making any repairs."),
    "9": ("Resume Active Run",
          "Open a job from any type to view instructions, collect, resend or cancel.\n"
          "No new queue is created."),
    "10": ("Sync CDN via Kyouka (S)",
           "Download story sources for all types or one selected type.\n"
           "This does not install translations."),
    "11": ("Delete / Reset (Queue, Jobs, Installed, Reset All)",
           "Review active runs, local work or installed translations before\n"
           "deleting them. CDN sources and Global translations stay safe."),
    "0": ("Exit", "Close the wizard. Saved runs remain available next time."),
}


def _show_reset_menu():
    print("\nMISORA STORY - Delete / Reset")
    print(_RULE)
    _option(1, "Delete active queue / run(s)",
            "Select one or all active runs. Delete their jobs and replies.\n"
            "Keep installed files and their undo receipts.")
    _option(2, "Clear all jobs, work & caches",
            "Delete all runs, inbox files, caches and undo receipts.\n"
            "Installed translations stay in the game.")
    _option(3, "Remove all Misora-installed translations",
            "Undo verified installs and remove remaining Auto/Misora bundles.\n"
            "Keep edited installs, Global and manual translations.")
    _option(4, "Reset All (Delete queue, all work & Misora-installed files)",
            "Remove installs first, then clear local work. Keep CDN sources,\n"
            "Global translations, glossary and settings. Requires RESET.")
    _option(0, "Back to Main Menu", "Return without deleting anything.")
    print(_RULE)


def _show_reset_preview(plan, *, compact=False):
    print(f"\nDelete / Reset preview ({plan.scope})")
    if plan.runs:
        print("Active runs:", ", ".join(plan.runs))
    if plan.scope in ("installed", "all"):
        print(f"Auto/Misora: {len(plan.bundles):,} bundles to remove, {len(plan.warnings):,} protected, "
              f"{len(plan.receipts):,} receipts to undo, {len(plan.remaining):,} without receipts")
    if compact:
        # Group work under the outermost reviewed directory. A run never includes its siblings.
        folders = {item.path for item in plan.work if item.directory}
        groups = Counter(path.parent for path in plan.bundles)
        for item in plan.work:
            root = item.path
            while root.parent in folders:
                root = root.parent
            groups[root] += 1
        for path, count in groups.items():
            print(f"  {count:>7,} items  {path}")
    else:
        for receipt in plan.receipts:
            print("  Undo receipt", receipt.journal.path)
        for path in plan.paths:
            print("  Delete", path)
    print(f"Total to delete: {plan.file_count:,} files and {plan.directory_count:,} directories")
    if plan.scope == "work":
        print("This erases undo receipts and edit protection. Installed files stay in place.")
    for warning in plan.warnings:
        print("WARNING:", warning)


def reset_action(paths, cfg, scope, run=None, *, interactive=False, yes=False, dry_run=False):
    plan = story_reset.preview_reset(paths, scope, run, config_path=cfg)
    compact = interactive and len(plan.paths) > 30
    _show_reset_preview(plan, compact=compact)
    if plan.warnings and scope == "all":
        print("Reset All blocked. Resolve the disputed files first. Nothing deleted.")
        return 1
    if dry_run or not (plan.paths or plan.receipts):
        print("Dry run. Nothing deleted." if dry_run else "Nothing to delete.")
        return int(bool(plan.warnings))
    if interactive:
        prompt = "Type RESET to confirm > " if scope == "all" else "Delete these items? [y/N] "
        answer = input(("D for full paths. " if compact else "") + prompt)
        if compact and answer.lower() == "d":
            _show_reset_preview(plan)
            answer = input(prompt)
        yes = answer == "RESET" if scope == "all" else answer.strip().lower() == "y"
    if not yes:
        print("Cancelled." if interactive else "Nothing deleted. Supply --yes to confirm.")
        return 0 if interactive else 1
    story_reset.execute_reset(paths, plan, config_path=cfg)
    print(f"Deleted {plan.file_count:,} files and {plan.directory_count:,} directories.")
    return int(bool(plan.warnings))


def _reset_menu(paths, cfg):
    _show_reset_menu()
    command = input("Choice > ").strip()
    if command in ("", "0"):
        return
    scopes = dict(zip(("1", "2", "3", "4"), story_reset.SCOPES))
    if command not in scopes:
        raise ValueError("Choose 1-4 or 0 to go back.")
    scope = scopes[command]
    run = None
    if scope == "active":
        runs = story_reset.active_runs(paths)
        if not runs:
            print("No active runs.")
            return
        options = {("All active runs", f"Delete all {len(runs):,} active queues across all types."): "all"}
        options.update({(key, "Delete only this run and its job files."): key for key in runs})
        selection = choose("Select active runs", options)
        if selection is None:
            return
        if selection != "all":
            run = selection
    if reset_action(paths, cfg, scope, run, interactive=True) == 0:
        return scope


def hold_options(categories, *, interactive):
    if not categories:
        return "0"
    print("Extraction holds:", len(categories))
    for reason, count in Counter(categories.values()).items():
        print(f"  {reason}: {count}")
    if not interactive or set(categories.values()) == {"packet validation"}:
        return "0"
    _option(1, "Delete suspect CDN copies, re-download via Kyouka & re-verify",
            "Replace only the affected CDN files after a verified download succeeds.")
    _option(2, "Verify existing CDN files against official manifest MD5",
            "Keep local files unchanged. No download.")
    _option(0, "Keep as Held and continue", "")
    return input("Choice [0]: ").strip() or "0"


def _show_runs(libraries):
    counts = _counts([_targets(lib) for lib in libraries])
    print("\nMISORA STORY - Main Menu")
    print(_ALL_TYPES)
    print(_RULE)
    if len(libraries) != len(_TYPES):
        print("  Available only:", ", ".join(_TYPES[lib.family.name] for lib in libraries))
    print(f"  Installed    {sum(len(lib.installed) for lib in libraries):,}")
    print(f"  New          {counts['new']:,}")
    print(f"  Changed      {counts['changed']:,}")
    print(f"  Backlog      {counts['backlog']:,}")
    print(f"  Proven non-translatable: {sum(len(lib.proven) for lib in libraries):,} skipped")
    print(f"  Active runs  {sum(len(_active(lib)) for lib in libraries):,}")
    print(f"  Isolated     {sum(len(lib.isolations) for lib in libraries):,}")
    print(f"  ADV wrap     {'ON' if libraries[0].wrap else 'OFF'}")
    legacy = sum(len(lib.old) + sum(r.get("version") != 4 for r in lib.runs.values()) for lib in libraries)
    if legacy:
        print(f"  Legacy jobs  {legacy:,} retained")
    for lib in libraries:
        for reason, n in Counter(lib.skipped.values()).items():
            print(f"  {_TYPES[lib.family.name]} excluded ({reason.removeprefix('skip/')}): {n:,}")
    print(_RULE)
    for key, entry in _MAIN.items():
        _option(key, *entry)
    print(_RULE)


def _resume(no_db, active, *, collect=False):
    if not active:
        print("No active runs.")
        return
    selected = next(iter(active.values())) if len(active) == 1 else _workflow_module().choose("Active run", active)
    if not selected:
        return
    lib, run = selected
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
    actions = {
        ("Collect & Apply", "Validate returned work and install verified results."): "collect",
        ("Resend unfinished from scratch", "Choose a dispatch mode for unfinished episodes only."): "resend",
        ("Cancel run", "Close this run after confirmation. Leave installed files in place."): "cancel",
    }
    if any(b and "hold" in b for b in record["bindings"].values()):
        actions[("Verify extraction holds", "Check local files or re-download suspect CDN copies.")] = "verify"
    if record.get("via") == "hybrid" and record.get("batches") and not record.get("exchange"):
        actions[("Publish batches to Web", "Share the existing Hybrid batches through Git.")] = "publish"
    action = _workflow_module().choose(f"Run {run}", actions)
    if action == "verify":
        lib.verify_holds(run=run, prompt=True)
    elif action == "publish":
        lib.publish_web(run)
    elif action == "collect":
        _collect_now(lib, run)
    elif action == "resend":
        _start(lib, no_db, run)
    elif action == "cancel" and input(f"Cancel {run}? [y/N] ").strip().lower() in ("y", "yes"):
        lib.remove(run, "cancel", False)


def _menu(lib, no_db, active, command, *, libraries=None):
    libraries = libraries or [lib]
    if command == "1":
        _start(lib, no_db, libraries=libraries)
    elif command in ("2", "9"):
        _resume(no_db, active, collect=command == "2")
    elif command == "3":
        _undo_latest(libraries)
    elif command == "4":
        item = _workflow_module().choose("Browse Episodes", {
            (_TYPES[item.family.name], f"Browse {len(item.manifest):,} listed episodes and installed files."): item
            for item in libraries})
        if item:
            _browse(item)
    elif command == "6":
        pending = [item for item in libraries if item.isolations]
        if not pending:
            print("No open isolations.")
            return
        options = _choose_dispatch(lib)
        if options:
            for item in pending:
                try:
                    item.retry_isolated(no_db=no_db, **options)
                except _ERRORS as exc:
                    print(f"{_TYPES[item.family.name]} retry failed: {exc}")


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


def _scope(title, verb):
    choices = {(_ALL_TYPES, f"{verb} ADV, LipSync and Movie in one pass."): tuple(FAMILIES.values())}
    choices.update({(FAMILY_LABEL[key], f"{verb} {name} only. Skip the other two types."): (FAMILIES[key],)
                    for key, name in _TYPES.items()})
    return _workflow_module().choose(title, choices)


def _launcher(args, cfg, overrides, family):
    guided = True
    snapshot = True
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
                    raise ValueError("Configure " + key + " in Settings.")
            else:
                guided = False
                lib = _workflow_module().Library(paths, wrap, family, launch=not args.no_open, interactive=True)
                ensure_safe_directory(lib.state)
                with lock(lib.state):
                    libraries = _scan_libraries(lib, snapshot=snapshot)
                    snapshot = True
                    _show_runs(libraries)
                # Waiting at the main prompt must not block a scripted apply.
                command = input("Story > ").strip()
                if command in ("1", "2", "3", "4", "6", "9"):
                    try:
                        with lock(lib.state):
                            libraries = _scan_libraries(lib, inspect=command == "1")
                            _menu(libraries[0], no_db, _run_choices(libraries), command, libraries=libraries)
                    except _ERRORS as exc:
                        print("Story:", exc)
                    continue
            if not lib:
                continue  # Reload configuration after each successful pick.
        except _ERRORS as exc:
            print("Story:", exc)
            guided = False
            _option("Enter", "Retry", "Scan again after correcting paths or downloading sources.")
            for key in ("5", "7", "8", "10", "11", "0"):
                _option(key, *_MAIN[key])
            command = input("Story > ").strip()
            lib = None
        try:
            if command == "0":
                return 0
            if command == "11":
                # Do not immediately recreate inventory caches after a work reset.
                snapshot = _reset_menu(paths, cfg) not in ("work", "all")
            elif command in ("7", "8"):
                action = "check-integrity" if command == "7" else "inspect-translations"
                installed_tools(args, cfg, paths, wrap, no_db, action, launcher=True)
            elif command.lower() in ("s", "10"):
                if not paths.cdn_root or not paths.translation_root or not _is_translation_root(paths.translation_root):
                    raise ValueError("Configure CDN and translation project in Settings first.")
                scope = _scope("Sync CDN via Kyouka", "Download sources for")
                if not scope:
                    continue
                lib = lib or _workflow_module().Library(paths, wrap, family, launch=not args.no_open, interactive=True)
                ensure_safe_directory(lib.state)
                with lock(lib.state):
                    if lib.sync_cdn(families=scope):
                        print("Some Kyouka downloads failed.")
            elif command == "5":
                _settings(cfg, paths, sources, family, wrap)
            elif command:
                print("Invalid command. Enter 1-11, S, or 0.")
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
        affected[(label, "Review this file and its available recovery options.")] = row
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
    sync = ("Sync missing CDN for this ID and retry", "Fetch this original via Kyouka and repeat the check.")
    check = ("Check Installed Integrity", "Compare this bundle with the original before editing its text.")
    if not integrity and not row.confirmed:
        return choose("Blank slots need pristine evidence", {sync: "sync", check: "check-integrity"})
    if row.status == "MISNAMED":
        actions[(f"Auto-Rename to {row.item.canonical.name}", "Correct the installed filename without editing text.")] = "rename"
    elif not row.item.misnamed:
        if row.status == "REPAIRABLE":
            actions[("Repair vs CDN", "Rebuild from the original while keeping the aligned script.")] = "repair"
        if integrity and row.status == "CORRUPT" and row.cdn_sha:
            actions[("Rebuild from pristine + XUAT", "Replace the whole script using the original and cached translations.")] = "fill"
        elif not integrity:
            actions[("Fill affected slots from XUAT", "Use cached translations for flagged slots only.")] = "fill"
        if not integrity or row.backups:
            actions[("Restore Verified Backup", "Choose a verified copy to replace this installed translation.")] = "restore"
    if row.item.source and row.item.source.stat and row.item.source.version:
        actions[("Quarantine & Re-translate", "Move the installed copy aside and start a new translation job.")] = "queue"
    actions[("Quarantine only", "Move the installed copy aside without creating a job.")] = "park"
    actions[sync] = "sync"
    if not integrity:
        actions[check] = "check-integrity"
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
            choices[(f"{date} · {b.size} bytes · {b.path}{suffix}", "Select this backup for review before restoring.")] = b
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
        title = "Check Installed Integrity" if action == "check-integrity" else "Inspect Installed Translations"
        families = _scope(title, "Scan installed files for")
        if not families:
            return 0
        sync = input("Sync missing CDN originals via Kyouka [y/N] > ").strip().lower() == "y"
        if action == "inspect-translations":
            mode = choose("Inspection Mode", {
                ("Incremental", "Reuse unchanged clean results and inspect the remaining files."): "incremental",
                ("Deep", "Recheck every selected file without trusting cached results."): "deep",
                ("Clear cache and rescan", "Reset the inspection ledger and rescan the selected files."): "clear",
            })
            if not mode:
                return 0
            deep, clear = mode == "deep", mode == "clear"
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
