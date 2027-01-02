"""Interactive Story CLI launcher, settings and dashboard presentation."""
from __future__ import annotations

import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import zipfile
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from . import story_kyouka, story_progress as _progress, story_reset, story_resilience as _resilience, story_web
from . import story_dashboard as dashboard
from . import story_worker as worker
from .bundle_io import BundleIOError
from .story_family import ADV, FAMILIES
from .story_files import StoryError, ensure_safe_directory, write_bytes_atomic
from .story_config import (
    _REPO_ROOT, _RESOURCES, _TOKEN_BUDGET_KEYS, DEFAULT_OUTPUT_SUBDIR,
    validate_agent_batch_tokens, validate_batch_tokens, normalize_workflow_config,
    load_misora_config, save_workflow_config, _is_translation_root, _regular_db,
    resolve_workflow_paths, select_targets, lock, checked, _workflow_module,
    _read_kyouka_inventory, _scan_redirected_resources_all, is_path_within,
)
from . import story_dispatch as _dispatch
from .story_dispatch import (
    _batch_prompts, FAMILY_LABEL, _check_batch_size, _transport, _archive_return,
    estimate_episode_tokens,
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
        print("Opening native folder/file dialog (check taskbar if hidden)...")
        try:
            selected = subprocess.run(
                ["powershell.exe", "-NoProfile", "-STA", "-Command", script],
                env=dict(os.environ, STORY_PICKER=title), stdin=subprocess.DEVNULL,
                capture_output=True, encoding="utf-8-sig", check=True,
            ).stdout
            return Path(selected).absolute() if selected else None
        except KeyboardInterrupt:
            print("Picker cancelled.")
            return None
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


def _settings(cfg, paths, sources, family, wrap, *, args=None, overrides=None):
    """Loop cleanly inside Settings until 0 Back (UX-18), verifying web_repo connectivity on save."""
    changed = False
    while True:
        if args is not None:
            paths, sources, wrap, _no_db = _resolve(args, cfg, overrides or {}, family)
        auto_box = bool(getattr(paths, "auto_insert_box", False))
        print("\nCurrent Settings")
        print(_RULE)
        for key, source in sources.items():
            if key == "word_wrap":
                value = "ON" if wrap else "OFF"
            elif key == "auto_insert_box":
                value = "ON" if auto_box else "OFF"
            else:
                value = getattr(paths, key)
            if key == "web_repo_dir" and not value:
                continue
            print(f"  {key:<22} [{source:<7}]  {value if value not in (None, '') else '-'}")
        print(f"  ADV Auto Word Wrap: {'ON' if wrap else 'OFF'}  |  "
              f"ADV Auto Insert Box (PA-04): {'ON' if auto_box else 'OFF'}")
        choose_fn = _workflow_module().choose
        action = choose_fn("Settings / Paths", {
            ("CDN", "Local source folder for all three story types."): "cdn_root",
            ("Translation project", "Locate installed files and docs/glossary."): "translation_root",
            ("Master DB", "Optional derived database for additional story context."): "master_db",
            ("Disable DB", "Prepare jobs without database context."): "off",
            ("Auto-detect DB", "Clear saved override and search for a DB automatically."): "auto",
            ("Work folder", "Where to store jobs, caches and receipts."): "work_dir",
            ("GitHub board repo (owner/repo)", "Primary setting: auto Git push & collect (zero manual clone needed)."): "web_repo",
            ("Local Web checkout (optional / advanced)", "Only if you prefer a manual local Git clone instead of auto cache."): "web_repo_dir",
            ("Toggle ADV Auto Word Wrap (" + ("ON -> OFF" if wrap else "OFF -> ON") + ")",
             "Automatic 54d line wrapping when installing ADV translations."): "wrap",
            ("Toggle ADV Auto Insert Box (PA-04) (" + ("ON -> OFF" if auto_box else "OFF -> ON") + ")",
             "Auto-split >3-line ADV dialogue into safe PA-04 continuation boxes."): "auto_insert_box",
            ("Kyouka folder", "Locate Kyouka Asset Explorer for CDN downloads."): "kyouka_root",
            ("Token budgets (Agent & Web/ZIP)", "Set Hybrid Agent batch (bXX) & Web/ZIP segment (wXX) token caps."): "tokens",
            ("Parallel CPU workers", "Set multi-CPU worker count (0 = Auto, 1..64)."): "workers",
        })
        if not action:
            return changed
        try:
            if action in ("off", "auto"):
                if sources["master_db"] in ("cli", "env"):
                    raise ValueError("Clear the master_db override first.")
                save_workflow_config(cfg, {"master_db": None, "no_db": action == "off"})
                changed = True
            elif action == "web_repo":
                if sources.get("web_repo") in ("cli", "env"):
                    raise ValueError(f"Clear the {sources['web_repo']} override for web_repo first.")
                cur = paths.web_repo or ""
                val = input(f"GitHub board repo owner/repo [{cur or 'none'}] ('-' clears, blank keeps) > ").strip()
                if val == "-":
                    save_workflow_config(cfg, {"web_repo": None})
                    print("Cleared GitHub board repo.")
                    changed = True
                elif val:
                    save_workflow_config(cfg, {"web_repo": val})
                    changed = True
                    work_remote = story_web.detect_git_remote_slug(paths.work_dir)
                    if work_remote and work_remote.casefold() == val.casefold():
                        print(f"  [!] Note: {val} is also the Git remote of your work_dir ({paths.work_dir}). "
                              "A dedicated board repo (e.g. owner/Misora-Board) is recommended.")
                    if story_web.has_git_cli():
                        ok, detail = story_web.preflight_git_board(val)
                        print(f"  {'[OK]' if ok else '[!]'} GitHub board check: {detail}")
                    else:
                        try:
                            story_web.GitHubBoard(val).verify_access()
                            print(f"  [OK] GitHub board API check: connected to {val}")
                        except ValueError as exc:
                            print(f"  [!] GitHub board API check: {exc}")
            elif action == "workers":
                from . import story_parallel as _parallel
                if sources.get("workers") == "cli":
                    raise ValueError("Clear the CLI --workers override first.")
                auto_n = _parallel.default_cpu_workers(0)
                val = input(f"CPU workers [current {paths.workers}, 0=Auto ({auto_n}), 1..64, blank keeps] > ").strip()
                if val:
                    save_workflow_config(cfg, {"workers": _parallel.validate_workers(int(val))})
                    changed = True
            elif action == "tokens":
                updates = {}
                agent_val = input(
                    f"HYBRID AGENT batch tokens (bXX) [{paths.hybrid_agent_tokens}] (25000..2000000, blank keeps) > "
                ).strip()
                if agent_val:
                    try:
                        if sources.get("hybrid_agent_tokens") == "cli":
                            raise ValueError("Clear the CLI override for hybrid_agent_tokens first.")
                        updates["hybrid_agent_tokens"] = validate_agent_batch_tokens(int(agent_val))
                    except ValueError as exc:
                        print(f"Invalid HYBRID AGENT: {exc}")
                ag_seg_val = input(
                    f"HYBRID AGENT sub-group tokens (aXX) [{paths.hybrid_agent_segment_tokens}] (4000..500000, blank keeps) > "
                ).strip()
                if ag_seg_val:
                    try:
                        if sources.get("hybrid_agent_segment_tokens") == "cli":
                            raise ValueError("Clear the CLI override for hybrid_agent_segment_tokens first.")
                        updates["hybrid_agent_segment_tokens"] = validate_batch_tokens(
                            int(ag_seg_val), field="hybrid_agent_segment_tokens",
                        )
                    except ValueError as exc:
                        print(f"Invalid HYBRID AGENT sub-group: {exc}")
                for key in _TOKEN_BUDGET_KEYS:
                    label = "HYBRID WEB/ZIP" if key == "hybrid_batch_tokens" else key.split("_")[0].upper()
                    value = input(f"{label} segment tokens [{getattr(paths, key)}] (4000..500000, blank keeps current) > ").strip()
                    if value:
                        try:
                            if sources[key] == "cli":
                                raise ValueError(f"Clear the CLI override for {key} first.")
                            updates[key] = validate_batch_tokens(int(value), field=key)
                        except ValueError as exc:
                            print(f"Invalid {label}: {exc}")
                if updates:
                    save_workflow_config(cfg, updates)
                    changed = True
            elif action == "wrap":
                if sources.get("word_wrap") == "cli":
                    print("CLI --word-wrap overrides saved settings for this session; "
                          "restart without --word-wrap to use the saved value.")
                else:
                    save_workflow_config(cfg, {"word_wrap": not wrap})
                    wrap = not wrap
                    changed = True
            elif action == "auto_insert_box":
                if sources.get("auto_insert_box") == "cli":
                    print("CLI --auto-insert-box / --no-auto-insert-box overrides saved settings for this session; "
                          "restart without that flag to use the saved value.")
                else:
                    save_workflow_config(cfg, {"auto_insert_box": not auto_box})
                    changed = True
            elif action:
                if _configure(cfg, action, family, sources):
                    changed = True
        except _ERRORS as exc:
            print("Settings:", exc)
        if args is None:
            return changed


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


def _choose_dispatch(lib, *, ask_github: bool = False):
    choose_fn = _workflow_module().choose
    via = choose_fn("Dispatch Mode", {
        ("Agent", "One local queue per type for local coding agent. No ZIP or GitHub push."): "agent",
        ("Hybrid", "Nested 2-Tier Hybrid: Agent batches (b01..bM) + whole-episode Web/ZIP segments (w01..wN)."): "hybrid",
        ("ZIP", "Export whole-episode ZIP archives to share manually."): "zip",
        ("Web", "Publish whole-episode segments to GitHub (auto Git push) without ZIP files."): "web",
    })
    if not via:
        return None
    if via == "web" and not (lib.paths.web_repo or lib.paths.web_repo_dir):
        raise ValueError("Configure GitHub board repo (owner/repo) in 5. Settings first.")
    options = {"via": via}
    # UX-15: Obsolete interactive token-budget / #N episode split prompt removed completely;
    # uses configured token budgets from 5. Settings / Desktop Options automatically.
    if via == "hybrid" and (lib.paths.web_repo or lib.paths.web_repo_dir):
        if ask_github:
            target = lib.paths.web_repo or str(lib.paths.web_repo_dir)
            transport = "local Git" if lib.paths.web_repo_dir else ("Git push" if story_web.has_git_cli() else "GitHub API")
            answer = input(f"Publish nested segments to GitHub board '{target}' ({transport})? [Y/n] ").strip().lower()
            if answer not in ("", "y", "yes", "n", "no"):
                raise ValueError("Choose Y or N")
            options["no_web_publish"] = answer in ("n", "no")
        else:
            # Default ON when web_repo is configured; toggleable via [G] on the Pre-Flight Card.
            options["no_web_publish"] = False
    elif via == "hybrid":
        print("Note: GitHub board repo not configured — Hybrid stays local (Agent + ZIP). "
              "Set GitHub board repo (owner/repo) in 5. Settings to enable GitHub push.")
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


def _app_version() -> str:
    try:
        from pathlib import Path as _P
        init = (_REPO_ROOT / "__init__.py").read_text(encoding="utf-8")
        m = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', init)
        if m:
            return m.group(1)
    except OSError:
        pass
    return ""


def _inspect_glossary_health(translation_root: Path | None) -> _resilience.PathHealth:
    if translation_root is None:
        return _resilience.PathHealth("UNSET")
    glossary_dir = translation_root / "docs" / "glossary"
    base = _resilience.probe_path_health(glossary_dir, expect="dir")
    if not base.ok:
        return base
    try:
        from .glossary_v4 import load as load_glossary
        snap = load_glossary(glossary_dir)
        updated = snap.rules.get("meta", {}).get("updated_at", "")
        entries = len(snap._index)
        voices = sum(1 for row in snap.domain("characters") if "voice" in row)
        parts = ["v4"]
        if updated:
            parts.append(str(updated))
        parts.append(f"{entries:,} entries")
        parts.append(f"{voices:,} voices")
        return _resilience.PathHealth(
            "OK", drive_type=base.drive_type,
            extra={"badge_detail": " · ".join(parts), "digest": snap.digest, "updated_at": str(updated)},
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return _resilience.PathHealth("CORRUPT", str(exc)[:80], drive_type=base.drive_type)


def _probe_workspace(paths, no_db: bool, cfg: Path) -> dict[str, _resilience.PathHealth]:
    """Parallel non-blocking preflight health check for every configured directory/DB/glossary."""
    health: dict[str, _resilience.PathHealth] = {}
    with _progress.Spinner("Checking workspace paths & drives (parallel)", auto_tick=True, cancel_hint=True) as sp:
        tasks = {
            "cdn_root": lambda: _resilience.probe_path_health(
                paths.cdn_root, expect="dir", allow_missing=True,
            ),
            "translation_root": lambda: _resilience.probe_path_health(
                paths.translation_root, expect="dir", validator=_is_translation_root,
            ),
            "work_dir": lambda: _resilience.probe_path_health(
                paths.work_dir, expect="dir", allow_missing=True,
            ),
            "master_db": lambda: _resilience.inspect_master_db_health(
                paths.master_db, disabled=no_db,
            ),
            "kyouka_root": lambda: _resilience.probe_path_health(
                paths.kyouka_root, expect="dir", validator=story_kyouka.is_kyouka_root,
            ),
            "web_repo_dir": lambda: _resilience.probe_path_health(
                paths.web_repo_dir, expect="dir",
            ),
            "config": lambda: _resilience.probe_path_health(
                cfg, expect="file", allow_missing=True,
            ),
        }
        with ThreadPoolExecutor(max_workers=len(tasks), thread_name_prefix="misora-probe") as pool:
            futs = {key: pool.submit(fn) for key, fn in tasks.items()}
            for key, fut in futs.items():
                health[key] = fut.result()
                sp.tick(key)
        sp.tick("Glossary v4")
        health["glossary"] = _inspect_glossary_health(
            paths.translation_root if health["translation_root"].ok else None
        )
        ok_web, web_detail = story_web.probe_github_auth(paths.web_repo)
        health["web_repo"] = _resilience.PathHealth(
            "OK" if ok_web else ("UNSET" if not paths.web_repo else "ERROR"),
            detail="" if ok_web else web_detail,
            extra={"badge_detail": web_detail} if ok_web else {},
        )
        work_remote = story_web.detect_git_remote_slug(paths.work_dir)
        health["work_dir_remote"] = _resilience.PathHealth(
            "OK" if work_remote else "UNSET",
            extra={"slug": work_remote} if work_remote else {},
        )
    return health


def _scan_libraries(base, *, snapshot=False, inspect=True, sha_cache=None, show_progress=True):
    """Single-pass shared scan under the workflow lock, tolerating missing/corrupt families."""
    libraries = []
    stage = _progress.StageProgress(4) if show_progress else None
    kyouka_data = None
    if stage:
        with stage.spin("Loading Kyouka inventory cache", auto_tick=True, cancel_hint=True):
            try:
                kyouka_data = _read_kyouka_inventory(base.state)
            except (ValueError, StoryError, OSError):
                kyouka_data = None
    else:
        try:
            kyouka_data = _read_kyouka_inventory(base.state)
        except (ValueError, StoryError, OSError):
            kyouka_data = None

    installed_all = None
    if stage:
        with stage.bar("Scanning RedirectedResources", 0, unit="files") as bar:
            try:
                installed_all = _scan_redirected_resources_all(
                    base.resources, families=tuple(FAMILIES[k] for k in _TYPES),
                    on_item=lambda rel: bar.advance(1, detail=rel.name),
                )
            except _ERRORS as exc:
                print(f"  RedirectedResources scan error: {exc}")
                installed_all = None
    else:
        try:
            installed_all = _scan_redirected_resources_all(
                base.resources, families=tuple(FAMILIES[k] for k in _TYPES),
            )
        except _ERRORS:
            installed_all = None

    wf_mod = _workflow_module()
    keys = list(_TYPES.keys())

    def _scan_one(key):
        family = FAMILIES[key]
        try:
            lib = base if family == base.family else wf_mod.Library(
                base.paths, base.wrap, family, launch=base.launch, interactive=True)
            pre = installed_all.get(family.name) if installed_all is not None else None
            lib.scan(
                inspect_ids=None if inspect else (),
                kyouka_data=kyouka_data if kyouka_data is not None else {},
                pre_installed=pre,
                sha_cache=sha_cache,
                show_progress=False,
            )
            if snapshot:
                lib.snapshot()
            return key, lib, None
        except _ERRORS as exc:
            return key, None, exc

    if stage:
        with stage.spin("Scanning ADV, LipSync & Movie inventories (parallel)", auto_tick=True, cancel_hint=True):
            with ThreadPoolExecutor(max_workers=len(keys), thread_name_prefix="misora-scan") as pool:
                scanned = list(pool.map(_scan_one, keys))
    else:
        with ThreadPoolExecutor(max_workers=len(keys), thread_name_prefix="misora-scan") as pool:
            scanned = list(pool.map(_scan_one, keys))

    for key, lib, exc in scanned:
        if exc is not None:
            print(f"  {_TYPES[key]} unavailable, excluded from totals: {exc}")
            continue
        if lib is not None:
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
        return _resume(no_db, active) or []
    print(examples[lib.family.name])
    print("Enter a selector, 'all' for all untranslated or 'new' for new only.")
    query = input("Selection (blank to cancel) > ").strip()
    if not query:
        return []
    ids = select_targets(query, lib.manifest, lib.family, lib.new)
    return [(lib, lib.eligible(ids))]


def _preflight_github_if_needed(lib, options) -> None:
    """Run 1-second GitHub connectivity/auth preflight BEFORE extracting episodes (BUG-04)."""
    via = options.get("via", "agent")
    wants_web = via == "web" or (
        via == "hybrid"
        and bool(lib.paths.web_repo or lib.paths.web_repo_dir)
        and not options.get("no_web_publish")
    )
    if not wants_web:
        return
    if lib.paths.web_repo_dir:
        lib.web(write=False)
        return
    slug = lib.paths.web_repo
    if not slug:
        raise ValueError("Configure GitHub board repo (owner/repo) in 5. Settings first.")
    with _progress.Spinner(f"Preflight checking GitHub board {slug}", auto_tick=True, cancel_hint=True):
        if story_web.has_git_cli():
            ok, detail = story_web.preflight_git_board(slug)
            if not ok:
                raise ValueError(detail)
        else:
            story_web.GitHubBoard(slug).verify_access()


def _confirm_preflight(lib, plans, options, *, cfg=None, sources=None):
    """Unified Pre-Flight Summary Card (UX-16): 1 confirmation screen with live W/B/G toggles."""
    adv_libs = [item for item, ids in plans if ids and item.family is ADV]
    adv_lib = adv_libs[0] if adv_libs else None
    src_map = sources or {}
    via = options["via"]
    has_web = bool(lib.paths.web_repo or lib.paths.web_repo_dir)
    can_toggle_gh = via == "hybrid" and has_web
    work_remote = story_web.detect_git_remote_slug(lib.paths.work_dir) if has_web else None
    total = sum(len(ids) for _, ids in plans)
    type_count = sum(1 for _, ids in plans if ids)
    transport_label = (
        "local Git" if lib.paths.web_repo_dir else ("Git push" if story_web.has_git_cli() else "GitHub API")
    )
    while True:
        print("\n" + _RULE)
        print(f"  Ready to Dispatch ({type_count} type{'s' if type_count != 1 else ''} · {_episodes(total)})")
        for item, ids in plans:
            if not ids:
                continue
            detail = ", ".join(ids[:3]) + (f" ... +{len(ids) - 3:,}" if len(ids) > 3 else "")
            extra = ""
            if item.family is ADV:
                w_st = "ON" if item.wrap else "OFF"
                b_st = "ON" if getattr(item, "auto_insert_box", False) else "OFF"
                extra = f"  |  Wrap: {w_st}  |  PA-04 Box: {b_st}"
            print(f"  {_TYPES[item.family.name]:<8} {len(ids):>6,} ep  ({detail}){extra}")
        if via == "hybrid":
            a_k = lib.paths.hybrid_agent_tokens // 1000
            s_k = lib.paths.hybrid_batch_tokens // 1000
            print(f"  Mode     Hybrid  (Agent {a_k}k tok · Web/ZIP {s_k}k tok · whole episodes)")
        elif via in ("zip", "web"):
            b_k = getattr(lib.paths, f"{via}_batch_tokens") // 1000
            print(f"  Mode     {via.upper()}  ({b_k}k tok/batch · whole episodes)")
        else:
            print("  Mode     Agent  (1 local queue per type)")
        if via in ("hybrid", "web"):
            target = lib.paths.web_repo or str(lib.paths.web_repo_dir or "-")
            if via == "web":
                print(f"  GitHub   {target}  [ON · via {transport_label}]")
            elif has_web:
                gh_on = not options.get("no_web_publish", False)
                st = f"ON · via {transport_label}" if gh_on else "OFF · local Agent + ZIP only"
                print(f"  GitHub   {target}  [{st}]")
            else:
                print("  GitHub   - (not configured · local Agent + ZIP only)")
            if (work_remote and lib.paths.web_repo
                    and work_remote.casefold() == lib.paths.web_repo.casefold()
                    and not options.get("no_web_publish", False)):
                print(f"  [!] Note: web_repo '{lib.paths.web_repo}' matches work_dir's Git remote "
                      "(dedicated board repo recommended).")
        print(_RULE)
        keys = ["[Enter] Start"]
        if adv_lib is not None:
            keys.extend(["W=Wrap", "B=Auto Box"])
        if can_toggle_gh:
            keys.append("G=GitHub ON/OFF")
        keys.append("0=Cancel")
        ans = input("  " + "  |  ".join(keys) + " > ").strip().lower()
        if ans in ("", "y", "yes"):
            return True
        if ans in ("0", "n", "no"):
            return False
        if ans == "w" and adv_lib is not None:
            if src_map.get("word_wrap") == "cli":
                print("  Locked by CLI --word-wrap override for this session.")
                continue
            new_val = not adv_lib.wrap
            for item in adv_libs:
                item.wrap = new_val
            if cfg is not None:
                save_workflow_config(cfg, {"word_wrap": new_val})
        elif ans == "b" and adv_lib is not None:
            if src_map.get("auto_insert_box") == "cli":
                print("  Locked by CLI --auto-insert-box override for this session.")
                continue
            new_val = not getattr(adv_lib, "auto_insert_box", False)
            for item in adv_libs:
                item.auto_insert_box = new_val
            if cfg is not None:
                save_workflow_config(cfg, {"auto_insert_box": new_val})
        elif ans == "g" and can_toggle_gh:
            options["no_web_publish"] = not options.get("no_web_publish", False)
        else:
            print("  Enter blank to start, W/B/G to toggle, or 0 to cancel.")


def _start(lib, no_db, run=None, *, libraries=None, server_url=None, cfg=None, sources=None):
    if run:
        _check_db(lib, no_db, run)
        options = _choose_dispatch(lib, ask_github=False)
        if not options:
            return
        record = lib.current(run)
        rem_ids = [
            sid for sid, b in record.get("bindings", {}).items()
            if "hold" not in b and sid not in lib.installed
        ]
        if not _confirm_preflight(lib, [(lib, rem_ids or list(record.get("bindings", {})))], options, cfg=cfg, sources=sources):
            return
        _preflight_github_if_needed(lib, options)
        orig_url = getattr(lib, "_dashboard_server_url", None)
        lib._dashboard_server_url = server_url
        try:
            lib.send(run, no_db=no_db, **options)
        finally:
            lib._dashboard_server_url = orig_url
        return

    libraries = libraries or [lib]
    groups = [_targets(item) for item in libraries]
    _target_menu(_counts(groups))
    choice = input("Target > ").strip()
    if choice in ("", "0"):
        return
    plans = _select_runs(libraries, groups, choice, no_db)
    if plans in ("watch", "watch_auto"):
        return plans
    if not plans:
        return
    total = sum(len(ids) for _, ids in plans)
    if not total:
        print("No eligible episodes.")
        return
    _check_db(lib, no_db)
    options = _choose_dispatch(lib, ask_github=False)
    if not options:
        return
    if not _confirm_preflight(lib, plans, options, cfg=cfg, sources=sources):
        return
    _preflight_github_if_needed(lib, options)
    results = []
    multi_plan = sum(1 for _, ids in plans if ids) > 1
    for item, ids in plans:
        if not ids:
            continue
        name = _TYPES[item.family.name]
        run_id = None
        orig_launch = item.launch
        orig_suppress = getattr(item, "_suppress_handoff_present", False)
        orig_url = getattr(item, "_dashboard_server_url", None)
        try:
            run_id = item.create(ids, no_db=no_db)
            if not run_id:
                results.append(f"{name}  No eligible episodes")
                continue
            if multi_plan:
                item.launch = False
                item._suppress_handoff_present = True
            else:
                item._dashboard_server_url = server_url
            code = item.send(run_id, no_db=no_db, **options)
            record = item.current(run_id)
            state = record["phase"]
            saved_slots = sum(int((b or {}).get("saved_slots", 0)) for b in record.get("bindings", {}).values())
            total_slots = sum(int((b or {}).get("lines", 0)) for b in record.get("bindings", {}).values())
            slot_note = f" ({total_slots:,} slots, {saved_slots:,} auto-saved)" if saved_slots else f" ({total_slots:,} slots)"
            gh_state = record.get("web_publish_state")
            gh_note = f" · GitHub {gh_state}" if gh_state else ""
            label = "Needs review" if code else "Completed" if state == "completed" else "Dispatched"
            results.append(f"{name}  {run_id}  {label}{slot_note}{gh_note}")
        except _ERRORS as exc:
            results.append(f"{name}  {run_id or 'Creation'} failed: {exc}")
        finally:
            item.launch = orig_launch
            item._suppress_handoff_present = orig_suppress
            item._dashboard_server_url = orig_url
    if multi_plan:
        all_views = _collect_active_views(libraries)
        if all_views:
            unified_path = checked(lib.root / "dashboards" / "latest_dashboard.html")
            write_bytes_atomic(unified_path, dashboard.render_unified(all_views).encode())
            dashboard.open_dashboard(
                unified_path, enabled=lib.launch, url=server_url,
                active_run=all_views[0].get("run") if all_views else None,
            )
            print("\nDashboard:", server_url or unified_path)
    print("\nRun summary", *results, sep="\n  ")
    if len(results) > 1:
        print("Use Option 2 (Collect / Watch), D (Dashboard), W (Watch), or Option 9 to manage runs.")


def _check_db(lib, no_db, run=None):
    if not no_db and not _regular_db(lib.paths.master_db) and (
        not run or lib.current(run)["phase"] == "queued"
    ):
        raise ValueError("Configured DB unavailable. Fix or clear it in 5. Settings / Paths.")


def _undo_latest(libraries):
    latest = {}
    total_checks = sum(len(r.get("bindings", {})) for lib in libraries for r in lib.runs.values())
    with _progress.ProgressBar(total_checks, "Scanning installation receipts") as bar:
        for lib in libraries:
            for run, record in lib.runs.items():
                installed = []
                for sid in record.get("bindings", {}):
                    bar.advance(1, detail=sid)
                    if not isinstance(sid, str) or not re.fullmatch(lib.family.pattern, sid):
                        print("Skipping invalid receipt ID:", sid)
                        continue
                    path = lib.receipt(run, sid)
                    try:
                        if path.exists() and worker.read(path)["state"] in ("installed", "pending", "undo_pending"):
                            installed.append((path.stat().st_mtime_ns, lib.family.filename(sid)))
                    except (OSError, ValueError, KeyError):
                        continue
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
    print("Filter tips: enter an arc/prefix, 'status:<kind>' (new|backlog|nocdn|ready|active|held|isolated|installed|conflict), or blank for all.")
    raw = input("Filter (blank for all) > ").strip().lower()
    status_filter = None
    prefix = ""
    for part in raw.split():
        if part.startswith("status:"):
            status_filter = part.partition(":")[2]
        else:
            prefix = part
    ids = sorted(sid for sid in lib.manifest.keys() | lib.installed.keys() | lib.empty.keys()
                 if not prefix or sid.startswith(prefix) or sid.removeprefix("movie_").startswith(prefix))
    lib.inspect(ids, show_progress=True)
    rows = []
    status_counts = Counter()
    for sid in ids:
        st = lib.status(sid)
        status_counts[st] += 1
        if status_filter:
            key = st.lower()
            if status_filter == "nocdn" and key != "downloading":
                continue
            elif status_filter == "ready" and key != "received":
                continue
            elif status_filter == "active" and key not in ("queued", "received", "held", "isolated"):
                continue
            elif status_filter == "installed" and not key.startswith("installed/"):
                continue
            elif status_filter == "conflict" and "conflict" not in key:
                continue
            elif status_filter not in ("nocdn", "ready", "active", "installed", "conflict") and status_filter not in key:
                continue
        entry = lib.installed.get(sid)
        rows.append((sid, st, entry.rel_path if entry else ""))
    print("Summary:", " | ".join(f"{k}={v:,}" for k, v in sorted(status_counts.items())))
    print(f"Showing {len(rows):,} matching episode(s).")
    page_size = 40
    show_all = False
    for idx, (sid, st, rel) in enumerate(rows, 1):
        print(f"  {sid:<18} {st:<24} {rel}")
        if not show_all and idx % page_size == 0 and idx < len(rows):
            ans = input(f"-- {idx}/{len(rows)} shown (Enter=next, a=all, q=quit) > ").strip().lower()
            if ans == "q":
                break
            if ans == "a":
                show_all = True


def _run_choices(libraries):
    records = [(lib, r) for lib in libraries for r in _active(lib)]
    records.sort(key=lambda pair: pair[1].get("created", 0), reverse=True)
    return {(f"{_TYPES[lib.family.name]} - {r['run']}",
             f"{r.get('via', 'queued')} - {_episodes(len(r['bindings']))}. Select this run only."):
            (lib, r["run"]) for lib, r in records}


_MAIN = {
    "1": ("Start / Resume Translation", "Queue new, all untranslated, or specific target."),
    "2": ("Collect & Apply / Watch Live", "Validate (Check 1+2), install verified work, or Watch Live."),
    "3": ("Undo Last Apply", "Undo the most recent installation using saved receipts."),
    "4": ("Browse Episodes", "Inspect episode IDs, status, and installed paths."),
    "5": ("Settings / Paths", "Configure folders, GitHub board, wrap/PA-04, budgets & CPUs."),
    "6": ("Retry Isolated", "Retry quarantined/rejected translations across all types."),
    "7": ("Check Installed Integrity", "Verify installed bundle structure vs CDN originals."),
    "8": ("Inspect Installed Translations", "Find leftover JP or blank slots in installed scripts."),
    "9": ("Manage Active Run", "Inspect, verify (Check 1+2), publish GitHub, resend or cancel."),
    "10": ("Sync CDN via Kyouka (S)", "Download missing/updated CDN story bundles."),
    "11": ("Delete / Reset", "Delete active runs, local work, or Misora-installed bundles."),
    "0": ("Exit", "Close the wizard (saved runs persist)."),
}


def _show_reset_menu():
    print("\nMISORA STORY - Delete / Reset")
    print(_RULE)
    _option(1, "Delete active queue / run(s)",
            "Delete selected run(s) locally AND on GitHub (Misora/).\n"
            "Installed translations, settings and folders stay untouched.")
    _option(2, "Clear all local jobs, work & caches",
            "Delete local runs, inbox files, caches and undo receipts.\n"
            "Installed translations, settings and GitHub runs stay in place.")
    _option(3, "Remove all Misora-installed translations",
            "Undo verified installs and remove remaining Auto/Misora bundles.\n"
            "Keep edited installs, Global, settings and manual translations.")
    _option(4, "Reset All (Delete local work, GitHub runs & Misora installs)",
            "Remove installs, local work AND old GitHub Misora/ runs in one step.\n"
            "Keeps your settings, folders, CDN sources, Global & glossary. Requires RESET.")
    _option(0, "Back to Main Menu", "Return without deleting anything.")
    print(_RULE)


def _show_reset_preview(plan, *, compact=False):
    print(f"\nDelete / Reset preview ({plan.scope})")
    if plan.runs:
        print("Active runs:", ", ".join(plan.runs))
    if plan.scope in ("installed", "all"):
        print(f"Auto/Misora: {len(plan.bundles):,} bundles to remove, {plan.disputed:,} protected, "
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
    print(f"Local to delete: {plan.file_count:,} files and {plan.directory_count:,} directories")
    if plan.remote_runs:
        preview_list = ", ".join(plan.remote_runs[:6]) + ("..." if len(plan.remote_runs) > 6 else "")
        print(f"GitHub ({plan.remote_slug}): {len(plan.remote_runs)} run folder(s) under Misora/ to remove: {preview_list}")
    if plan.scope == "work":
        print("This erases undo receipts and edit protection. Installed files stay in place.")
    if plan.scope == "all":
        print("Preserved: misora_config.json settings, configured folders, CDN, Global & glossary.")
    for warning in plan.warnings:
        print("WARNING:", warning)
    for note in plan.remote_warnings:
        print("Note:", note)


def reset_action(paths, cfg, scope, run=None, *, interactive=False, yes=False, dry_run=False, include_remote=True):
    plan = story_reset.preview_reset(
        paths, scope, run, config_path=cfg, show_progress=interactive, include_remote=include_remote,
    )
    compact = interactive and len(plan.paths) > 30
    _show_reset_preview(plan, compact=compact)
    if plan.disputed and scope == "all":
        print("Reset All blocked. Resolve the disputed files first. Nothing deleted.")
        return 1
    if dry_run or not (plan.paths or plan.receipts or plan.remote_runs):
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
    story_reset.execute_reset(paths, plan, config_path=cfg, show_progress=interactive)
    remote_msg = f" and {len(plan.remote_runs)} GitHub run(s)" if plan.remote_runs else ""
    print(f"Deleted {plan.file_count:,} files, {plan.directory_count:,} directories{remote_msg}.")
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


def _format_truth_versions(libraries) -> str:
    by_tv: dict[tuple[str, str], list[str]] = {}
    latest_ts = None
    for lib in libraries:
        tv = str(getattr(lib, "manifest_version", None) or "unknown")
        src = getattr(lib, "manifest_source", None) or "manifest"
        src_label = {"kyouka_cache": "Kyouka cache", "disk_manifest": "disk manifest",
                     "pinned_manifest": "pinned manifest"}.get(src, src)
        by_tv.setdefault((tv, src_label), []).append(_TYPES[lib.family.name])
        ts = getattr(lib, "manifest_updated_at", None)
        if ts is not None and (latest_ts is None or ts > latest_ts):
            latest_ts = ts
    updated_str = ""
    if latest_ts is not None:
        try:
            updated_str = " · updated " + datetime.fromtimestamp(latest_ts).strftime("%Y-%m-%d %H:%M")
        except (OSError, OverflowError, ValueError):
            updated_str = ""
    if len(by_tv) == 1:
        (tv, src_label), _ = next(iter(by_tv.items()))
        return f"{tv} ({src_label}{updated_str})"
    return " · ".join(f"{'/'.join(names)}: {tv} ({src_label})"
                      for (tv, src_label), names in by_tv.items())


def _active_run_summary_line(lib, record) -> str:
    run = record["run"]
    rows = episodes(lib, run)
    counts = Counter(r["status"] for r in rows)
    total = len(rows)
    via = record.get("via", "queued")
    gh_state = record.get("web_publish_state")
    if via == "hybrid":
        if gh_state == "published":
            mode_tag = "hybrid · GitHub live"
        elif gh_state == "partial":
            mode_tag = "hybrid · GitHub partial"
        else:
            mode_tag = "hybrid · local only"
    else:
        mode_tag = via
    parts = [f"{counts['Installed']}/{total} installed"]
    if counts["Ready"]:
        parts.append(f"{counts['Ready']} READY")
    translating = [r for r in rows if r["status"] == "Translating"]
    if translating:
        sample = translating[0]
        parts.append(f"{len(translating)} translating ({sample['id']}: {sample['reason']})")
    if counts["Pending"]:
        parts.append(f"{counts['Pending']} pending")
    if counts["Isolated"]:
        parts.append(f"{counts['Isolated']} iso")
    if counts["Held"]:
        parts.append(f"{counts['Held']} held")
    return f"  • {_TYPES[lib.family.name]:<7} {run} [{mode_tag}]  " + " · ".join(parts)


def _inbox_zip_count(work_dir: Path | None) -> int:
    if not work_dir:
        return 0
    try:
        inbox = work_dir / "inbox"
        if inbox.is_dir():
            return sum(1 for p in inbox.glob("*.zip") if p.is_file())
    except OSError:
        pass
    return 0


def _show_runs(libraries, *, paths=None, sources=None, no_db=False, config_path=None, health=None, warnings=()):
    base_paths = paths or libraries[0].paths
    src_map = sources or {}
    health_map = health or {}
    ver = _app_version()
    title = f"MISORA STORY v{ver} - Main Menu" if ver else "MISORA STORY - Main Menu"
    print("\n" + "=" * 66)
    print(f"  {title}")
    print(f"  {_ALL_TYPES}")
    print("=" * 66)

    def _path_row(label, key, value, *, fallback_status=""):
        src = src_map.get(key, "")
        src_tag = f"[{src}]" if src else ""
        h = health_map.get(key)
        badge = h.badge() if h is not None else (f"[{fallback_status}]" if fallback_status else "")
        text = str(value) if value else "- (not configured)"
        print(f"  {label:<12} {src_tag:<9} {text}  {badge}".rstrip())

    print("  Workspace & Paths")
    _path_row("CDN root", "cdn_root", base_paths.cdn_root)
    _path_row("TL project", "translation_root", base_paths.translation_root)
    if base_paths.translation_root:
        out_dir = base_paths.translation_root / _RESOURCES / base_paths.output_subdir
        gloss_dir = base_paths.translation_root / "docs" / "glossary"
        print(f"    Output     [fixed]   {out_dir}")
        g_health = health_map.get("glossary")
        g_badge = g_health.badge() if g_health is not None else ""
        print(f"    Glossary   [auto]    {gloss_dir}  {g_badge}".rstrip())
    _path_row("Work dir", "work_dir", base_paths.work_dir)
    # UX-13: Honest Master DB status — never falsely say "--no-db" when user never passed it.
    db_src = src_map.get("master_db", "")
    if no_db:
        if db_src == "cli":
            print(f"  {'Master DB':<12} {'[cli]':<9} - (disabled via --no-db)")
        elif src_map.get("no_db") == "saved":
            print(f"  {'Master DB':<12} {'[saved]':<9} - (disabled in Settings)")
        elif not base_paths.master_db:
            print(f"  {'Master DB':<12} {'[auto]':<9} - (not found · optional)")
        else:
            print(f"  {'Master DB':<12} {'[off]':<9} - (disabled)")
    else:
        _path_row("Master DB", "master_db", base_paths.master_db)
    _path_row("Kyouka", "kyouka_root", base_paths.kyouka_root)
    # BUG-05: Display primary GitHub board repo (`web_repo`) honestly instead of `web_repo_dir [unset]`.
    _path_row("Web board", "web_repo", base_paths.web_repo)
    if base_paths.web_repo_dir:
        _path_row("Web git", "web_repo_dir", base_paths.web_repo_dir)
    if config_path is not None:
        print(f"  {'Config':<12} {'[active]':<9} {config_path}")

    print(_RULE)
    print("  Metadata & Inventory")
    if len(libraries) != len(_TYPES):
        print("  Available only:", ", ".join(_TYPES[lib.family.name] for lib in libraries))
    print(f"  TruthVersion  {_format_truth_versions(libraries)}")
    print(f"  {'Type':<8} {'Listed':>6} {'Local':>6} {'NoCDN':>5} {'Inst':>6} {'Ready':>5} "
          f"{'Activ':>5} {'Hld/I':>5} {'New':>4} {'Chg':>4} {'Bklg':>5}")
    totals = Counter()
    for lib in libraries:
        g = _targets(lib)
        listed = len(lib.manifest)
        local = len(lib.available)
        inst = len(lib.installed)
        ready = sum(1 for s in lib.busy.values() if s == "received")
        active_q = sum(1 for s in lib.busy.values() if s == "queued")
        # BUG-12: Deduplicate Hld/I via SID set union (avoid double-counting isolated SIDs).
        held_iso_sids = {
            sid for sid, st in lib.busy.items()
            if st in ("held", "Isolated", "invalid result") or st in _RECEIPT_ALERTS
        } | set(lib.isolations.keys())
        held_iso = len(held_iso_sids)
        no_cdn = sum(1 for sid in lib.manifest if lib.status(sid) == "downloading")
        row = {
            "listed": listed, "local": local, "no_cdn": no_cdn, "inst": inst,
            "ready": ready, "active": active_q, "held_iso": held_iso,
            "new": len(g["new"]), "changed": len(g["changed"]), "backlog": len(g["backlog"]),
        }
        totals.update(row)
        print(f"  {_TYPES[lib.family.name]:<8} {row['listed']:>6,} {row['local']:>6,} {row['no_cdn']:>5,} "
              f"{row['inst']:>6,} {row['ready']:>5,} {row['active']:>5,} {row['held_iso']:>5,} "
              f"{row['new']:>4,} {row['changed']:>4,} {row['backlog']:>5,}")
    if len(libraries) > 1:
        print(f"  {'TOTAL':<8} {totals['listed']:>6,} {totals['local']:>6,} {totals['no_cdn']:>5,} "
              f"{totals['inst']:>6,} {totals['ready']:>5,} {totals['active']:>5,} {totals['held_iso']:>5,} "
              f"{totals['new']:>4,} {totals['changed']:>4,} {totals['backlog']:>5,}")
    print(f"  Proven non-translatable: {sum(len(lib.proven) for lib in libraries):,} skipped")
    active_count = sum(len(_active(lib)) for lib in libraries)
    iso_count = sum(len(lib.isolations) for lib in libraries)
    held_count = sum(
        1 for lib in libraries for st in lib.busy.values() if st == "held"
    )
    alert_count = sum(
        1 for lib in libraries for st in lib.busy.values() if st in _RECEIPT_ALERTS
    )
    legacy = sum(len(lib.old) + sum(r.get("version") != 4 for r in lib.runs.values()) for lib in libraries)
    auto_box_on = bool(getattr(libraries[0], "auto_insert_box", getattr(base_paths, "auto_insert_box", False)))
    from . import story_parallel as _parallel
    eff_workers = _parallel.default_cpu_workers(getattr(base_paths, "workers", 0))
    worker_label = f"Auto ({eff_workers})" if getattr(base_paths, "workers", 0) == 0 else str(eff_workers)
    summary_bits = [f"Active runs  {active_count:,}", f"Isolated  {iso_count:,}"]
    if held_count:
        summary_bits.append(f"Held  {held_count:,}")
    if alert_count:
        summary_bits.append(f"Receipt alerts  {alert_count:,}")
    summary_bits.append(f"CPU Workers  {worker_label}")
    if legacy:
        summary_bits.append(f"Legacy jobs  {legacy:,} retained")
    print("  " + "  |  ".join(summary_bits))
    print(f"  ADV Auto Word Wrap: {'ON' if libraries[0].wrap else 'OFF'}  |  "
          f"ADV Auto Insert Box (PA-04): {'ON' if auto_box_on else 'OFF'}")
    for lib in libraries:
        for reason, n in Counter(lib.skipped.values()).items():
            print(f"  {_TYPES[lib.family.name]} excluded ({reason.removeprefix('skip/')}): {n:,}")

    active_records = [(lib, r) for lib in libraries for r in _active(lib)]
    active_records.sort(key=lambda pair: pair[1].get("created", 0), reverse=True)
    inbox_zips = _inbox_zip_count(base_paths.work_dir)
    if totals["ready"] or inbox_zips:
        drift_parts = []
        if totals["ready"]:
            drift_parts.append(f"{totals['ready']:,} ready episode(s)")
        if inbox_zips:
            drift_parts.append(f"{inbox_zips:,} inbox ZIP(s)")
        print(f"  Unapplied drift: {', '.join(drift_parts)} — choose Option 2 (Collect & Apply) to install.")
    if active_records or inbox_zips:
        print(_RULE)
        print(f"  Active Runs ({len(active_records)}) · Inbox ZIPs: {inbox_zips}")
        for lib, rec in active_records[:8]:
            print(_active_run_summary_line(lib, rec))
        if len(active_records) > 8:
            print(f"  ... and {len(active_records) - 8} more active runs")

    from . import repair_state as _repair_state
    lib_state = getattr(libraries[0], "state", None) if libraries else None
    lib_resources = getattr(libraries[0], "resources", None) if libraries else None
    repair_summary = (
        _repair_state.summarize_jobs(lib_state, lib_resources)
        if lib_state is not None and lib_resources is not None
        else _repair_state.RepairJobSummary()
    )
    if repair_summary.has_any:
        print(f"  Repair Jobs: {repair_summary.one_line()}  (Option 7 -> Manage Repair Jobs)")
    all_warnings: list[str] = [w.message if hasattr(w, "message") else str(w) for w in warnings]
    all_warnings.extend(repair_summary.warnings)
    if base_paths.work_dir and not is_path_within(base_paths.work_dir, _REPO_ROOT):
        all_warnings.append(
            f"work_dir ({base_paths.work_dir}) is outside Misora workspace ({_REPO_ROOT}) — "
            "IDE-scoped Agents may report workspace-inaccessible unless added to the workspace or moved inside it."
        )
    work_rem_h = health_map.get("work_dir_remote")
    work_remote_slug = work_rem_h.extra.get("slug") if work_rem_h and work_rem_h.ok else None
    if work_remote_slug and base_paths.web_repo and work_remote_slug.casefold() == base_paths.web_repo.casefold():
        all_warnings.append(
            f"web_repo ({base_paths.web_repo}) matches work_dir's Git remote — "
            "a dedicated board repo (e.g. owner/Misora-Board) is recommended to keep reports separate."
        )
    live_gloss_digest = (health_map.get("glossary").extra.get("digest")
                         if health_map.get("glossary") and health_map["glossary"].ok else None)
    if live_gloss_digest:
        older_runs = sum(1 for _, r in active_records if r.get("glossary") and r.get("glossary") != live_gloss_digest)
        if older_runs:
            all_warnings.append(
                f"{older_runs} active run(s) bound to an older glossary snapshot; "
                "Collect/Apply uses their saved snapshot while new runs use the latest glossary."
            )
    seen_warn = set()
    for lib in libraries:
        for w in getattr(lib, "scan_warnings", ()):
            msg = w.message if hasattr(w, "message") else str(w)
            if msg not in seen_warn:
                seen_warn.add(msg)
                all_warnings.append(msg)
    for key, h in health_map.items():
        if key == "work_dir_remote":
            continue
        if h.status in ("DRIVE_OFFLINE", "IO_TIMEOUT", "CORRUPT", "ERROR"):
            msg = f"{key}: {h.status} ({h.detail})" if h.detail else f"{key}: {h.status}"
            if msg not in seen_warn:
                seen_warn.add(msg)
                all_warnings.append(msg)
    if all_warnings:
        print(_RULE)
        print(f"  Health / Warnings ({len(all_warnings)})")
        for msg in all_warnings[:10]:
            print(f"    [!] {msg}")
        if len(all_warnings) > 10:
            print(f"    ... and {len(all_warnings) - 10} more warnings")

    print(_RULE)
    if active_records or repair_summary.active_total:
        print(f"  {'D':>2}  Open Dashboard (HTML)       · Unified live dashboard for all active runs")
    if active_records:
        print(f"  {'W':>2}  Watch Live (terminal)       · Monitor active runs in real time (Ctrl+C stops)")
    for key, (title, desc) in _MAIN.items():
        first_line = desc.splitlines()[0]
        print(f"  {key:>2}  {title:<28}· {first_line}")
    print(_RULE)


def _collect_all(libraries):
    """Collect all families under the menu's shared state lock."""
    exit_code = 0
    active_pairs = []
    for lib in libraries:
        runs = _active(lib)
        if runs:
            active_pairs.extend((lib, r) for r in runs)
        elif lib.isolations:
            # Active families already run Stage 0 at the end of collect/apply.
            try:
                _dispatch.recover_isolations_stage0(lib)
            except _ERRORS as exc:
                print(f"  {_TYPES[lib.family.name]} recovery failed: {exc}")
                exit_code = 1
    if not active_pairs:
        print("No active runs.")
    for idx, (lib, record) in enumerate(active_pairs, 1):
        if not record["active"]:  # An earlier collect may have recovered this run.
            continue
        run = record["run"]
        print(f"\n[{idx}/{len(active_pairs)}] Collecting {_TYPES[lib.family.name]} · {run}")
        try:
            code = _collect_now(lib, run)
            if code:
                exit_code = max(exit_code, code)
        except _ERRORS as exc:
            print(f"  {_TYPES[lib.family.name]} {run} failed: {exc}")
            exit_code = 1
    return exit_code


def watch_active_runs(paths, wrap, no_db, *, auto_apply: bool = False, interval: float = 2.5):
    """Foreground live terminal monitor for active runs (polls checkpoints/results/inbox)."""
    print("\nMISORA STORY - Live Watch Mode (Ctrl+C to return)")
    print(f"Auto-apply: {'ON' if auto_apply else 'OFF'} · Poll interval: {interval:.1f}s")
    print(_RULE)
    sha_cache = {}
    base = _workflow_module().Library(paths, wrap, ADV, launch=False, interactive=True)
    ensure_safe_directory(base.state)
    last_snapshot = None
    try:
        while True:
            with lock(base.state, action="watch"):
                libraries = _scan_libraries(base, snapshot=False, inspect=False,
                                            sha_cache=sha_cache, show_progress=False)
                active_pairs = [(lib, r) for lib in libraries for r in _active(lib)]
                if not active_pairs:
                    print(f"[{time.strftime('%H:%M:%S')}] All runs completed! Exiting Watch Mode.")
                    return 0
                lines = []
                ready_runs = []
                for lib, rec in active_pairs:
                    run = rec["run"]
                    rows = episodes(lib, run)
                    counts = Counter(r["status"] for r in rows)
                    if counts["Ready"] > 0:
                        ready_runs.append((lib, run))
                    lines.append(_active_run_summary_line(lib, rec))
                    try:
                        lib.handoff(run, present=False)
                    except _ERRORS:
                        pass
                inbox_zips = _inbox_zip_count(paths.work_dir)
                rendered = "\n".join(lines) + f"\n  Inbox ZIPs: {inbox_zips}"
                if rendered != last_snapshot:
                    print(f"\n[{time.strftime('%H:%M:%S')}] Live Status:")
                    print(rendered)
                    last_snapshot = rendered
                if auto_apply and (ready_runs or inbox_zips):
                    targets = ready_runs or [(lib, r["run"]) for lib, r in active_pairs]
                    for lib, run in targets:
                        try:
                            print(f"[{time.strftime('%H:%M:%S')}] Auto-applying {run}...")
                            _collect_now(lib, run)
                        except _ERRORS as exc:
                            print(f"  Auto-apply {run} paused: {exc}")
                    last_snapshot = None
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nWatch stopped.")
        return 0


def _resume(no_db, active, *, collect=False, libraries=None, server_url=None, cfg=None, sources=None):
    if not active:
        if collect and libraries:
            return _collect_all(libraries)
        print("No active runs.")
        return
    if collect:
        choices = {}
        offer_all = len(active) > 1 or any(item.isolations and not _active(item) for item in libraries or ())
        if offer_all:
            choices[(f"Collect & Apply ALL active runs ({len(active)})",
                     "Validate and install verified work and recover open isolations across all story types.")] = "all"
        else:
            only_lib, only_run = next(iter(active.values()))
            choices[(f"Collect & Apply {_TYPES[only_lib.family.name]} · {only_run}",
                     "Validate (Check 1+2) and install verified work for this run.")] = (only_lib, only_run)
        choices[("Watch Live (monitor progress)",
                 "Poll active runs in-place without opening extra browser tabs. Ctrl+C stops.")] = "watch"
        choices[("Watch Live + Auto-Apply",
                 "Monitor active runs and automatically install verified episodes as they finish.")] = "watch_auto"
        if offer_all:
            choices.update(active)
        selected = _workflow_module().choose("Collect & Apply", choices)
        if not selected:
            return
        if selected == "all":
            _collect_all(libraries or list({lib for lib, _ in active.values()}))
            return
        if selected in ("watch", "watch_auto"):
            return selected
    else:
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
    # UX-17: Do NOT spam a new browser tab just for entering Option 9; print concise status summary.
    print("\n" + _active_run_summary_line(lib, record))
    actions = {
        ("Open Dashboard (HTML)", "Open the unified HTML dashboard for active runs in your browser."): "dashboard",
        ("Collect & Apply", "Validate (Check 1+2) returned work and install verified results."): "collect",
        ("Inspect / Dry-Run Collect (No Apply)",
         "Audit local, ZIP & Web returns (format, shift & QC) without installing or mutating state."): "dry_run_collect",
        ("Verify Returned Work (Check 1 Health + Check 2 QC)",
         "Dry-run compile & QC check on returned episodes without installing."): "verify_run",
        ("Watch Live (monitor progress)", "Show live line-by-line progress from worker checkpoints."): "watch",
        ("Watch Live + Auto-Apply", "Monitor and automatically install verified episodes."): "watch_auto",
        ("Resend unfinished from scratch", "Choose a dispatch mode for unfinished episodes only."): "resend",
        ("Cancel run", "Close this run after confirmation. Leave installed files in place."): "cancel",
    }
    if any(b and "hold" in b for b in record["bindings"].values()):
        actions[("Verify extraction holds", "Check local files or re-download suspect CDN copies.")] = "verify"
    if (record.get("via") == "hybrid" and (record.get("segments") or record.get("batches"))
            and record.get("web_publish_state") != "published"):
        transport = "local Git" if lib.paths.web_repo_dir else ("Git push" if story_web.has_git_cli() else "GitHub API")
        actions[("Publish / Retry GitHub Push",
                 f"Push unpublished Hybrid segments to GitHub via {transport}.")] = "publish"
    action = _workflow_module().choose(f"Run {run}", actions)
    if action == "dashboard":
        if libraries:
            _open_unified_dashboard(libraries, enabled=lib.launch, server_url=server_url)
        else:
            lib.handoff(run)
    elif action == "verify":
        lib.verify_holds(run=run, prompt=True)
    elif action == "verify_run":
        lib.verify_run(run, as_json=False)
    elif action == "dry_run_collect":
        lib.collect(run, dry_run=True)
    elif action == "publish":
        lib.publish_web(run)
    elif action == "collect":
        _collect_now(lib, run)
    elif action in ("watch", "watch_auto"):
        return action
    elif action == "resend":
        _start(lib, no_db, run, cfg=cfg, sources=sources)
    elif action == "cancel" and input(f"Cancel {run}? [y/N] ").strip().lower() in ("y", "yes"):
        lib.remove(run, "cancel", False)


def _menu(lib, no_db, active, command, *, libraries=None, server_url=None, cfg=None, sources=None):
    libraries = libraries or [lib]
    if command == "1":
        return _start(lib, no_db, libraries=libraries, server_url=server_url, cfg=cfg, sources=sources)
    elif command in ("2", "9"):
        return _resume(no_db, active, collect=command == "2", libraries=libraries, server_url=server_url, cfg=cfg, sources=sources)
    elif command == "3":
        _undo_latest(libraries)
    elif command == "4":
        item = _workflow_module().choose("Browse Episodes", {
            (_TYPES[item.family.name], f"Browse {len(item.manifest):,} listed episodes and installed files."): item
            for item in libraries})
        if item:
            _browse(item)
    elif command == "6":
        # The launcher holds the same lock from scan through dispatch. Recover
        # every family before asking for a mode or touching GitHub.
        pending = []
        for item in libraries:
            if not item.isolations:
                continue
            try:
                stage0 = _dispatch.recover_isolations_stage0(item)
            except _ERRORS as exc:
                print(f"{_TYPES[item.family.name]} recovery failed: {exc}")
                continue
            if item.isolations:
                pending.append((item, stage0["remaining"]))
        if not pending:
            if not any(item.isolations for item in libraries):
                print("No open isolations.")
            return
        options = _choose_dispatch(lib, ask_github=True)
        if options:
            _preflight_github_if_needed(lib, options)
            for item, remaining in pending:
                try:
                    retry = dict(options)
                    if remaining:
                        retry["_remaining"] = remaining
                    item.retry_isolated(no_db=no_db, **retry)
                except _ERRORS as exc:
                    print(f"{_TYPES[item.family.name]} retry failed: {exc}")


_ERRORS = (
    OSError, sqlite3.Error, ValueError, KeyError, TypeError, RuntimeError,
    StoryError, zipfile.BadZipFile, zlib.error, BundleIOError,
)
_RECEIPT_ALERTS = {"recoverable_clear", "recoverable_promote", "recoverable_undo", "conflict_blocked"}


def _resolve(args, cfg, overrides, family):
    raw = load_misora_config(cfg)
    saved = normalize_workflow_config(raw.get("story_workflow"))
    cli_map = dict(overrides or {})
    if getattr(args, "auto_insert_box", None) is not None:
        cli_map["auto_insert_box"] = bool(args.auto_insert_box)
    paths, sources = resolve_workflow_paths(saved, cli=cli_map, raw_config=raw,
                                            repo_root=_REPO_ROOT, family=family)
    wrap = args.word_wrap == "on" if args.word_wrap else saved.get("word_wrap", False)
    if args.word_wrap is not None:
        sources["word_wrap"] = "cli"
    else:
        sources["word_wrap"] = "saved" if "word_wrap" in (raw.get("story_workflow") or {}) else "default"
    if args.no_db:
        sources["master_db"] = "cli"
        sources["no_db"] = "cli"
    elif saved.get("no_db") is True:
        sources["no_db"] = "saved"
    no_db = args.no_db or (not paths.master_db and saved.get("no_db") is True)
    return paths, sources, wrap, no_db


def _scope(title, verb):
    choices = {(_ALL_TYPES, f"{verb} ADV, LipSync and Movie in one pass."): tuple(FAMILIES.values())}
    choices.update({(FAMILY_LABEL[key], f"{verb} {name} only. Skip the other two types."): (FAMILIES[key],)
                    for key, name in _TYPES.items()})
    return _workflow_module().choose(title, choices)


def _backup_corrupt_config(cfg: Path) -> Path | None:
    try:
        if cfg.exists():
            stamp = time.strftime("%Y%m%d-%H%M%S")
            backup = cfg.with_name(f"{cfg.stem}.corrupt-{stamp}{cfg.suffix}")
            cfg.replace(backup)
            return backup
    except OSError as exc:
        print(f"Could not back up {cfg}: {exc}")
    return None


def _collect_active_views(libraries) -> list[dict]:
    records = [(lib, r) for lib in libraries for r in _active(lib)]
    records.sort(key=lambda pair: pair[1].get("created", 0), reverse=True)
    views = [_build_dashboard_view(lib, rec["run"]) for lib, rec in records]
    if libraries:
        from . import repair_story as _repair_story
        views.extend(_repair_story.dashboard_views(libraries[0].paths))
    return views


def _open_unified_dashboard(libraries, *, enabled=True, server_url=None):
    views = _collect_active_views(libraries)
    if not views:
        print("No active runs to display in dashboard.")
        return None
    unified_path = checked(libraries[0].root / "dashboards" / "latest_dashboard.html")
    write_bytes_atomic(unified_path, dashboard.render_unified(views).encode())
    dashboard.open_dashboard(
        unified_path, enabled=enabled, url=server_url,
        active_run=views[0].get("run") if views else None,
    )
    print("Dashboard:", server_url or unified_path)
    return unified_path


def _pause_after_action() -> None:
    """Pause briefly in interactive TTY so summaries & errors aren't immediately scrolled away (UX-20)."""
    try:
        if sys.stdin.isatty() and sys.stdout.isatty():
            input("\nPress Enter to return to Main Menu... ")
    except (EOFError, KeyboardInterrupt, OSError):
        pass


def _launcher(args, cfg, overrides, family):
    guided = True
    snapshot = True
    sha_cache = {}
    live_sha_cache = {}
    live_lock = threading.Lock()
    live_ctx: dict[str, object] = {"paths": None, "wrap": False, "views": []}

    def _live_views():
        p = live_ctx.get("paths")
        if p is None or not getattr(p, "work_dir", None):
            return list(live_ctx.get("views") or ())
        with live_lock:
            try:
                wf = _workflow_module()
                base = wf.Library(p, bool(live_ctx.get("wrap", False)), family, launch=False, interactive=True)
                libs = _scan_libraries(base, snapshot=False, inspect=False,
                                       sha_cache=live_sha_cache, show_progress=False)
                views = _collect_active_views(libs)
                live_ctx["views"] = views
                return views
            except _ERRORS:
                return list(live_ctx.get("views") or ())

    server = None
    server_url = None
    if not args.no_open:
        try:
            server = dashboard.StoryDashboardServer(_live_views)
            server_url = server.start()
        except OSError:
            server = None
            server_url = None

    need_rescan = True
    paths = sources = wrap = no_db = None
    health = {}
    lib = None
    libraries = []
    try:
        while True:
            config_corrupt = False
            try:
                if need_rescan or not libraries or lib is None:
                    paths, sources, wrap, no_db = _resolve(args, cfg, overrides, family)
                    no_db = no_db or not paths.master_db
                    health = _probe_workspace(paths, no_db, cfg)
                    for key, valid in (("cdn_root", lambda p: not checked(p).exists() or p.is_dir()),
                                       ("translation_root", _is_translation_root)):
                        path = getattr(paths, key)
                        h = health.get(key)
                        if h and h.status in ("DRIVE_OFFLINE", "IO_TIMEOUT"):
                            raise ValueError(f"{key} unavailable: {h.status} ({h.detail})")
                        if not path or not valid(path):
                            if guided and sources[key] not in ("cli", "env") and _configure(cfg, key, family, sources):
                                break
                            raise ValueError("Configure " + key + " in Settings.")
                    else:
                        guided = False
                        if health.get("work_dir") and health["work_dir"].status in ("DRIVE_OFFLINE", "IO_TIMEOUT"):
                            raise ValueError(f"work_dir unavailable: {health['work_dir'].status} ({health['work_dir'].detail})")
                        lib = _workflow_module().Library(paths, wrap, family, launch=not args.no_open, interactive=True)
                        ensure_safe_directory(lib.state)
                        with lock(lib.state, action="scan"):
                            libraries = _scan_libraries(lib, snapshot=snapshot, sha_cache=sha_cache)
                            snapshot = True
                            live_ctx["paths"] = paths
                            live_ctx["wrap"] = wrap
                            live_ctx["views"] = _collect_active_views(libraries)
                        need_rescan = False
                    if need_rescan:
                        continue  # Reload configuration after each guided pick.

                _show_runs(libraries, paths=paths, sources=sources, no_db=no_db,
                           config_path=cfg, health=health)
                # Waiting at the main prompt must not block a scripted apply.
                try:
                    command = input("Story > ").strip()
                except (EOFError, KeyboardInterrupt):
                    return 0
                if command.lower() == "d":
                    _open_unified_dashboard(libraries, enabled=not args.no_open, server_url=server_url)
                    continue
                if command.lower() == "w":
                    watch_active_runs(paths, wrap, no_db, auto_apply=False)
                    need_rescan = True
                    continue
                if command in ("1", "2", "3", "4", "6", "9"):
                    try:
                        with lock(lib.state, action=f"menu:{command}"):
                            # UX-14/BUG-07: Avoid redundant double-scan on Option 4 (read-only) and
                            # avoid redundant LipSync re-inspection on Option 1 when just scanned.
                            if command in ("2", "3", "6", "9"):
                                libraries = _scan_libraries(lib, inspect=False, sha_cache=sha_cache, show_progress=False)
                            action = _menu(libraries[0], no_db, _run_choices(libraries), command,
                                           libraries=libraries, server_url=server_url, cfg=cfg, sources=sources)
                        # Watch acquires the state lock independently for each poll.
                        if action in ("watch", "watch_auto"):
                            watch_active_runs(paths, wrap, no_db, auto_apply=action == "watch_auto")
                    except KeyboardInterrupt:
                        print("\nCancelled. Returning to Main Menu.")
                    except _ERRORS as exc:
                        print("Story:", exc)
                    if command != "4":
                        need_rescan = True
                        _pause_after_action()
                    continue
            except KeyboardInterrupt:
                print("\nScan cancelled. Returning to recovery prompt.")
                command = ""
                lib = None
                need_rescan = True
            except _ERRORS as exc:
                print("\nStory:", exc)
                if paths is None:
                    config_corrupt = True
                    print(f"Config file: {cfg}")
                guided = False
                need_rescan = True
                _option("Enter", "Retry", "Scan again after correcting paths or downloading sources.")
                if config_corrupt:
                    _option("R", "Backup corrupt config & reset", "Move unreadable misora_config.json aside and start fresh.")
                else:
                    for key in ("5", "7", "8", "10", "11"):
                        _option(key, *_MAIN[key])
                _option("0", *_MAIN["0"])
                try:
                    command = input("Story > ").strip()
                except (EOFError, KeyboardInterrupt):
                    return 0
                lib = None
            try:
                if command == "0":
                    return 0
                if config_corrupt and command.lower() == "r":
                    backed = _backup_corrupt_config(cfg)
                    if backed:
                        print("Backed up corrupt config to:", backed)
                    need_rescan = True
                    continue
                if paths is None:
                    continue
                if command == "11":
                    # Do not immediately recreate inventory caches after a work reset.
                    snapshot = _reset_menu(paths, cfg) not in ("work", "all")
                    need_rescan = True
                    _pause_after_action()
                elif command in ("7", "8"):
                    action = "check-integrity" if command == "7" else "inspect-translations"
                    installed_tools(args, cfg, paths, wrap, no_db, action, launcher=True)
                    need_rescan = True
                    _pause_after_action()
                elif command.lower() in ("s", "10"):
                    if not paths.cdn_root or not paths.translation_root or not _is_translation_root(paths.translation_root):
                        raise ValueError("Configure CDN and translation project in Settings first.")
                    scope = _scope("Sync CDN via Kyouka", "Download sources for")
                    if not scope:
                        continue
                    lib = lib or _workflow_module().Library(paths, wrap, family, launch=not args.no_open, interactive=True)
                    ensure_safe_directory(lib.state)
                    with lock(lib.state, action="sync"):
                        if lib.sync_cdn(families=scope):
                            print("Some Kyouka downloads failed.")
                    need_rescan = True
                    _pause_after_action()
                elif command == "5":
                    if _settings(cfg, paths, sources, family, wrap, args=args, overrides=overrides):
                        need_rescan = True
                elif command:
                    print("Invalid command. Enter 1-11, D, S, W, or 0.")
            except KeyboardInterrupt:
                print("\nCancelled. Returning to Main Menu.")
                need_rescan = True
            except _ERRORS as exc:
                print("Story:", exc)
                need_rescan = True
                _pause_after_action()
    finally:
        if server is not None:
            server.stop()


def _report_installed(rows, *, summary=False):
    from .bundle_integrity import INFORMATIONAL

    counts = Counter(r.status for r in rows)
    groups = {(r.item.family.name, r.item.sid) for r in rows}
    print("Installed", len(rows), "paths in", len(groups), "groups",
          *(f"{key}={n}" for key, n in sorted(counts.items())))
    origins = Counter(r.comparison.origin for r in rows if getattr(r, "comparison", None))
    if origins:
        print("Origins", dict(origins), "protected", sum(r.protected for r in rows))
    affected = {}
    for row in rows:
        if summary:
            if row.status not in INFORMATIONAL:
                label = f"{row.item.relative}  {row.status}"
                affected[(label, "Inspect this file.")] = row
            continue
        if getattr(row, "cdn_missing", False):
            print(row.item.relative, "cdn_missing", row.cdn_warning)
        if getattr(row, "jp_labels", 0):
            print(row.item.relative, "JP nameplates (info)", row.jp_labels)
        if row.status in INFORMATIONAL or row.status in ("CLEAN", "CLEAN_CACHED"):
            if len(rows) == 1 and row.status == "REGIONAL_DIFFERENCE":
                print(row.item.relative, row.reason)
            continue
        label = f"{row.item.relative}  {row.status}"
        affected[(label, "Review this file and its available recovery options.")] = row
        print(label, row.reason)
        if hasattr(row, "size"):
            print(" ", row.size, "bytes", row.sha, "verified backups", len(row.backups))
        if getattr(row, "has_health_issues", False):
            metrics = []
            if getattr(row, "wrapped_slots", 0):
                metrics.append(f"wrapped={row.wrapped_slots}")
            if getattr(row, "continuation_boxes", 0):
                metrics.append(f"pa04={row.continuation_boxes}")
            if getattr(row, "overflow_boxes", 0):
                metrics.append(f"over3L={row.overflow_boxes}")
            if getattr(row, "illegal_break_slots", 0):
                metrics.append(f"illegal={row.illegal_break_slots}")
            if getattr(row, "stripped_break_slots", 0):
                metrics.append(f"stripped={row.stripped_break_slots}")
            if getattr(row, "empty_continuations", 0):
                metrics.append(f"empty_pa04={row.empty_continuations}")
            if metrics:
                print("  health:", " ".join(metrics))
        for finding in getattr(row, "findings", ()):
            slot = finding.slot
            print(" ", finding.status, slot.key, "box", slot.box, "segment", slot.segment,
                  "voice", slot.cues, "current", repr(slot.text[:160]), "JP", repr(finding.original[:160]))
    return affected


def _pick_installed(message, options, affected, regional, audio):
    """Browse informational results without rescanning or exposing recovery via audio."""
    if regional:
        options[(
            f"Compare regional differences ({len(regional)})",
            "Verified Global files with JP differences. No repair required.",
        )] = "regional"
    if audio:
        options[(
            f"Audio diagnostics ({len(audio)})",
            "Audio evidence unavailable. View details without modifying bundles.",
        )] = "audio"
    groups = {"regional": regional, "audio": audio}
    if len(affected) > 12:
        groups["problems"] = tuple(affected.values())
        options[(
            f"Problems requiring review ({len(affected)})",
            "Inspect a file and its recovery options.",
        )] = "problems"
    else:
        options.update(affected)
    while True:
        picked = choose(message, options)
        if not isinstance(picked, str) or picked not in groups:
            return picked
        group = groups[picked]
        start = 0
        while True:
            page = {(str(r.item.relative), r.status): r for r in group[start:start + 50]}
            if len(groups[picked]) > 50:
                page[("Find by path or ID", "Leave blank to show all files.")] = "find"
            if start:
                page[("Previous page", "")] = "prev"
            if start + 50 < len(group):
                page[("Next page", "")] = "next"
            row = choose(f"{picked.title()} · {start + 1}–{min(start + 50, len(group))} of {len(group)}", page)
            if not row:
                break
            if row in ("prev", "next"):
                start += 50 if row == "next" else -50
            elif row == "find":
                query = input("Path or ID > ").strip().casefold()
                matches = [r for r in groups[picked] if query in str(r.item.relative).casefold()]
                if matches:
                    group, start = matches, 0
                else:
                    print("No matching files.")
            elif picked == "audio":
                print(row.item.relative, *row.audio_unverified, sep="\n  ")
                input("Press Enter to return to audio diagnostics... ")
            else:
                print(row.item.relative, row.reason)
                return row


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
    from . import bundle_integrity as health, regional_merge as merge

    integrity = isinstance(row, health.Health)
    actions = {}

    def select(title):
        while True:
            action = choose(title, actions)
            if action != "compare":
                return action
            print(merge.compare_with_jp(audit, row))

    if integrity and merge.can_compare(row):
        actions[("Compare with JP", "Read-only. View aligned and unmatched fields.")] = "compare"
    if getattr(row, "protected", False) and not row.sha:
        print(row.reason or "No stable bundle fingerprint. Scan again.")
        return
    if getattr(row, "protected", False):
        if merge.PREVIEW_ENABLED and row.item.global_sha and merge.can_compare(row):
            actions[("Preview merge with JP", "Compare Global and all local variants.")] = "preview"
            actions[("Load review.json", "Review mappings and missing translations.")] = "load"
        if merge.INSTALL_ENABLED and not row.item.duplicate:
            actions[("Undo merge", "Restore only a matching receipt.")] = "undo"
        if not row.cdn_sha:
            actions[("Sync CDN", "Retry this ID via Kyouka.")] = "sync"
        if row.status in ("CONTENT_WARNING", "MISSING_CONTENT", "REVIEW") and not row.item.duplicate:
            actions[(
                "Backup & Remove from RedirectedResources (.bak saved in backups/)",
                "Move this problematic bundle to backups/ so it can be re-translated cleanly.",
            )] = "park_protected"
        actions[("Keep installed (Back)", "Leave this file untouched and return.")] = "keep"
        title = "Protected bundle"
        if row.item.global_sha and row.cdn_sha and not merge.PREVIEW_ENABLED:
            title += "\n  --  Preview merge with JP · Opt-in only (MISORA_MERGE_PREVIEW=1)"
        action = select(title)
        if action == "sync":
            return action
        if action == "park_protected":
            if input(f"Back up {row.item.relative} to {audit.backups} and remove from RedirectedResources [y/N] > ").strip().lower() == "y":
                data, _ = health.read(row.item.path, row.sha)
                bak = health._backup(audit, row, data)
                row.item.path.unlink()
                print(f"Backup saved: {bak}\nRemoved from RedirectedResources: {row.item.relative}")
                return "check-integrity"
            return None
        if action == "undo" and input("Restore verified backup [y/N] > ").lower() == "y":
            print("Restored", merge.undo_merge(audit, row))
            return "check-integrity"
        if action not in ("load", "preview"):
            return None
        review = None
        if action == "load":
            path = input("review.json path > ").strip().strip('"')
            if not path:
                return
            review = merge.load_review(path)
        preview = merge.preview_merge(audit, row, review)
        print(preview.display())
        label = "Export findings" if preview.blocked else "Export verified draft"
        options = {(label, "Includes missing lines and review.json outside the installation."): "export",
                   ("Keep installed", "Exit without writing."): "keep"}
        if merge.INSTALL_ENABLED and not row.item.duplicate and not preview.blocked and not preview.audio:
            options[("Install reviewed merge", "One path with rollback.")] = "apply"
        decision = choose("Review merge", options)
        if decision == "export":
            print("Exported", merge.export_merge(audit, row, preview))
        elif decision == "apply":
            prompt = f"Replace {row.item.relative} and accept {len(preview.remaining)} JP fields [y/N] > "
            if input(prompt).lower() == "y":
                print("Receipt", merge.apply_merge(audit, row, preview, accept_untranslated=True))
                return "check-integrity"
        return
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
        if (
            integrity
            and row.item.family is ADV
            and row.status not in ("CORRUPT", "REPAIRABLE", "MISNAMED", "DUPLICATE_CONFLICT")
        ):
            actions[(
                "Revert Auto Word Wrap (unwrap & merge PA-04 boxes)",
                "Deterministically unwrap soft breaks and merge verified PA-04 continuation boxes.",
            )] = "revert_wrap"
            if getattr(row, "continuation_boxes", 0) > 0:
                actions[(
                    "Revert Auto Word Wrap (keep PA-04 boxes)",
                    "Unwrap soft breaks while keeping PA-04 continuation boxes and updating the registry.",
                )] = "revert_wrap_keep"
        if integrity and row.can_repair:
            actions[("Auto Repair vs CDN", "Rebuild from the original while keeping the aligned script.")] = "repair"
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
    action = select(str(row.item.relative))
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
    elif action in ("revert_wrap", "revert_wrap_keep"):
        rollback, info = health.revert_autowrap(
            audit,
            row,
            merge_continuations=(action == "revert_wrap"),
        )
        print(
            f"Reverted {row.item.relative}: unwrapped={info['unwrapped_slots']} "
            f"merged_pa04={info['merged_continuations']} fixed_illegal={info['fixed_illegal_breaks']} "
            f"skipped_multibreak={info['skipped_multibreak']} | Rollback: {rollback}"
        )
        return "check-integrity"
    else:
        rollback, inspection = health.recover(audit, row, backup=backup, fill=action == "fill")
        print("Rollback", rollback, "·", inspection.status)
        return "inspect-translations"


def _make_audit_progress(action: str):
    """Turn Audit progress strings ('12/2714 rel STATUS' or stage prose) into a live ProgressBar."""
    bar = _progress.ProgressBar(0, action)
    bar.__enter__()
    pattern = re.compile(r"^(\d+)/(\d+)\s+(.*)$")

    def callback(message: str) -> None:
        m = pattern.match(str(message))
        if m:
            bar.update(int(m.group(1)), total=int(m.group(2)), detail=m.group(3))
        else:
            bar.update(bar.current, total=bar.total, detail=str(message))

    return bar, callback


def _confirm_batch(title: str, lines: list[str], *, yes: bool, interactive: bool) -> bool:
    print(f"\n{title}")
    for line in lines:
        print(" ", line)
    if yes:
        return True
    if not interactive:
        print("Dry-run preview only. Re-run with --yes to apply.")
        return False
    return input("Proceed with batch operation [y/N] > ").strip().lower() == "y"


def _run_batch_revert(
    audit,
    eligible,
    *,
    merge_continuations: bool = True,
    flatten_all: bool = False,
) -> int:
    from .bundle_integrity import revert_autowrap

    reverted = failed = 0
    total_unwrapped = total_merged = total_illegal = 0
    with _progress.ProgressBar(len(eligible), "Reverting Auto Word Wrap") as bar:
        for row in eligible:
            try:
                _rb, info = revert_autowrap(
                    audit,
                    row,
                    merge_continuations=merge_continuations,
                    flatten_all=flatten_all,
                )
                reverted += 1
                total_unwrapped += int(info.get("unwrapped_slots", 0))
                total_merged += int(info.get("merged_continuations", 0))
                total_illegal += int(info.get("fixed_illegal_breaks", 0))
            except _ERRORS as exc:
                failed += 1
                print(f"Revert skipped/failed for {row.item.relative}: {exc}")
            bar.advance(1, detail=str(row.item.relative))
    print(
        f"Batch Revert Auto-Wrap: reverted={reverted}/{len(eligible)} "
        f"unwrapped={total_unwrapped} merged_pa04={total_merged} "
        f"fixed_illegal={total_illegal} failed={failed}"
    )
    if reverted:
        print(f"  Backups (.bak) saved in: {audit.backups}")
    return reverted


def _run_batch_rename(audit, misnamed) -> int:
    from .bundle_integrity import auto_rename

    renamed = failed = 0
    with _progress.ProgressBar(len(misnamed), "Auto-Renaming misnamed bundles") as bar:
        for row in misnamed:
            try:
                dest = auto_rename(audit, row)
                renamed += 1
                print("Renamed", dest)
            except _ERRORS as exc:
                failed += 1
                print(f"Rename failed for {row.item.relative}: {exc}")
            bar.advance(1, detail=str(row.item.relative))
    print(f"Batch Auto-Rename: renamed={renamed}/{len(misnamed)} failed={failed}")
    return renamed


def _run_batch_repair(audit, repairable) -> int:
    from .bundle_integrity import recover

    repaired = failed = 0
    with _progress.ProgressBar(len(repairable), "Repairing bundles vs CDN") as bar:
        for row in repairable:
            try:
                rollback, inspection = recover(audit, row)
                repaired += 1
                print(f"Repaired {row.item.relative} ({inspection.status}) | Rollback: {rollback}")
            except _ERRORS as exc:
                failed += 1
                print(f"Repair failed for {row.item.relative}: {exc}")
            bar.advance(1, detail=str(row.item.relative))
    print(f"Batch Repair vs CDN: repaired={repaired}/{len(repairable)} failed={failed}")
    return repaired


def _resolve_duplicates_cli(audit, session) -> bool:
    """Dynamic folder-pair 1-click batch duplicate resolution (zero 1-by-1 trap)."""
    from collections import defaultdict
    from . import repair_duplicates as dups

    changed = False
    while session.duplicate_groups:
        groups = session.duplicate_groups
        ident = [g for g in groups if g.pattern == dups.PATTERN_BYTE_IDENTICAL]
        am_lg = [g for g in groups if g.pattern == dups.PATTERN_AUTO_MISORA_VS_LEGACY_GLOBAL]
        folder_buckets: dict[tuple[str, str], list] = defaultdict(list)
        for g in groups:
            if g.pattern == dups.PATTERN_FOLDER_PAIR and len(g.folder_pair) == 2:
                folder_buckets[g.folder_pair].append(g)
        ambig = [g for g in groups if g.pattern == dups.PATTERN_AMBIGUOUS]

        print("\n" + "-" * 66)
        print(f"  DUPLICATE EPISODES ({len(groups)} pair(s) / {sum(len(g.rows) for g in groups)} files)")
        print(f"  Backups (.bak) are stored outside RedirectedResources in: {audit.backups}")
        print("-" * 66)
        choices = {}
        if ident:
            choices[(
                f"Byte-Identical ({len(ident)} pairs) — 1-Click Keep Canonical",
                "Identical bytes. Archive redundant copies to backups/ (undoable).",
            )] = ("batch_identical", ident, None)
        if am_lg:
            all_auto_clean = all(g.recommended_keep is not None for g in am_lg)
            rec_tag = " (Recommended)" if all_auto_clean else ""
            choices[(
                f"Auto/Misora vs Legacy_Global ({len(am_lg)} pairs) — Keep Auto/Misora{rec_tag}",
                "Archive Legacy_Global copies to backups/ (undoable).",
            )] = ("batch_keep_auto", am_lg, None)
            choices[(
                f"Auto/Misora vs Legacy_Global ({len(am_lg)} pairs) — Keep Legacy_Global",
                "Archive Auto/Misora copies to backups/ (undoable).",
            )] = ("batch_keep_legacy", am_lg, None)
        for (fa, fb), fgroups in sorted(folder_buckets.items()):
            choices[(
                f"{fa} vs {fb} ({len(fgroups)} pairs) — Keep {fa}",
                f"1-click batch: keep {fa}, archive {fb} to backups/ (undoable).",
            )] = ("batch_keep_folder", fgroups, fa)
            choices[(
                f"{fa} vs {fb} ({len(fgroups)} pairs) — Keep {fb}",
                f"1-click batch: keep {fb}, archive {fa} to backups/ (undoable).",
            )] = ("batch_keep_folder", fgroups, fb)
        if ambig or am_lg or folder_buckets:
            choices[(
                f"Inspect Pair-by-Pair ({len(ambig) if ambig else len(groups)} pairs)",
                "Compare sizes, provenance, and JP counts one pair at a time.",
            )] = ("inspect", ambig if ambig else list(groups), None)

        picked = choose("Resolve Duplicate Conflicts", choices)
        if not picked:
            break
        mode, target_groups, keep_folder = picked
        affected: set[tuple[str, str]] = set()
        if mode in ("batch_identical", "batch_keep_auto", "batch_keep_legacy", "batch_keep_folder"):
            label = {
                "batch_identical": f"Keep canonical for {len(target_groups)} byte-identical pair(s)",
                "batch_keep_auto": f"Keep Auto/Misora and archive Legacy_Global ({len(target_groups)} pairs)",
                "batch_keep_legacy": f"Keep Legacy_Global and archive Auto/Misora ({len(target_groups)} pairs)",
                "batch_keep_folder": f"Keep '{keep_folder}' and archive the other folder ({len(target_groups)} pairs)",
            }[mode]
            if input(f"Confirm: {label} [y/N] > ").strip().lower() != "y":
                continue
            ok = failed = 0
            for grp in target_groups:
                if mode == "batch_identical":
                    keep_path = grp.recommended_keep
                elif mode == "batch_keep_auto":
                    keep_path = grp.auto_misora_row.item.path
                elif mode == "batch_keep_legacy":
                    keep_path = grp.legacy_global_row.item.path
                else:
                    row_k = grp.row_in_folder(keep_folder)
                    keep_path = row_k.item.path if row_k is not None else None
                if keep_path is None:
                    failed += 1
                    continue
                try:
                    dups.resolve_duplicate_group(audit, grp, keep_path)
                    affected.add((grp.family, grp.sid))
                    ok += 1
                except _ERRORS as exc:
                    failed += 1
                    print(f"Failed for {grp.key}: {exc}")
            print(f"Duplicate batch complete: resolved={ok}/{len(target_groups)} failed={failed}")
            if ok:
                print(f"  Backups (.bak) saved in: {audit.backups}")
        else:
            for grp in target_groups:
                print(f"\nPair {grp.key} [{grp.pattern}]")
                pair_choices = {}
                for r in grp.rows:
                    untr = sum(1 for f in getattr(r, "findings", ()) if getattr(f, "status", "") == "UNTRANSLATED_JP")
                    rec = " (Recommended)" if (
                        grp.recommended_keep and str(r.item.path).casefold() == str(grp.recommended_keep).casefold()
                    ) else ""
                    desc = (
                        f"{r.provenance or 'Unknown'} · {r.size:,} B · SHA {r.sha[:12] if r.sha else '—'} · "
                        f"JP left: {untr} · wrap issues: {r.wrapped_slots + r.glued_multiseg_boxes}"
                    )
                    pair_choices[(f"Keep {r.item.relative}{rec}", desc)] = r.item.path
                pair_choices[("Skip this pair", "Leave both files untouched for now.")] = "__skip__"
                keep_path = choose(f"Choose copy to keep for {grp.key}", pair_choices)
                if not keep_path:
                    break
                if keep_path == "__skip__":
                    continue
                if input(f"Keep {keep_path.name} and archive other copy(ies) to {audit.backups} [y/N] > ").strip().lower() != "y":
                    continue
                try:
                    dups.resolve_duplicate_group(audit, grp, keep_path)
                    affected.add((grp.family, grp.sid))
                    print(f"Resolved {grp.key}. Backup saved in: {audit.backups}")
                except _ERRORS as exc:
                    print(f"Failed for {grp.key}: {exc}")
        if affected:
            changed = True
            session.refresh_sids(audit, affected)
    return changed


def _search_browse_cli(audit, session, wrap, no_db, launch) -> None:
    """Interactive search/browse across all scanned files (ID, path, Regional diff, Audio info)."""
    query = input("Search by ID or path (blank = browse Regional/Audio, 0 = cancel) > ").strip()
    if query == "0":
        return
    if not query:
        pick = choose("Browse Scanned Files", {
            (f"Regional differences ({sum(1 for e in session.entries if e.row.status == 'REGIONAL_DIFFERENCE'):,})",
             "Verified official Global files with JP differences (healthy)."): "regional",
            (f"Audio unverified ({session.audio_unverified_count:,})",
             "Files without local voice banks (info only)."): "audio",
            (f"All files ({len(session.entries):,})", "Browse all scanned files."): "all",
        })
        if not pick:
            return
        if pick == "regional":
            matches = [e for e in session.entries if e.row.status == "REGIONAL_DIFFERENCE"]
        elif pick == "audio":
            matches = [e for e in session.entries if getattr(e.row, "audio_unverified", ())]
        else:
            matches = list(session.entries)
    else:
        q = query.casefold()
        matches = [
            e for e in session.entries
            if q in e.key.casefold() or q in str(e.row.item.relative).casefold()
        ]
    if not matches:
        print("No matching files.")
        return
    start = 0
    while True:
        page_items = matches[start:start + 25]
        page = {
            (f"{e.row.item.relative}  [{e.bucket}]", f"{e.row.status} · {e.provenance}"): e
            for e in page_items
        }
        if start:
            page[("Previous page", "")] = "prev"
        if start + 25 < len(matches):
            page[("Next page", "")] = "next"
        sel = choose(f"Matches · {start + 1}–{min(start + 25, len(matches))} of {len(matches)}", page)
        if not sel:
            return
        if sel in ("prev", "next"):
            start += 25 if sel == "next" else -25
            continue
        row = sel.row
        print(f"\n{row.item.relative}  [{sel.bucket} / {row.status} / {sel.provenance}]")
        print(" ", sel.decision.reason or row.reason)
        if row.audio_unverified:
            print("  Audio info:", "; ".join(row.audio_unverified[:3]))
        res = _installed_action(audit, row, wrap, no_db, launch)
        if res is not None:
            session.refresh_sids(audit, {(row.item.family.name, row.item.sid)})
            return


def _review_unresolved_cli(audit, session, wrap, no_db, launch) -> None:
    """Grouped review hub with batch actions and zero no-op loops."""
    from . import bundle_integrity as health, repair_session as rs

    while session.review_groups:
        groups_map = session.groups()
        choices = {}
        for cause, entries in sorted(session.review_groups.items()):
            choices[(f"{cause} ({len(entries)})", "Batch action or inspect individual files.")] = ("cause", cause, entries)
        if groups_map[rs.EXPORT]:
            choices[(f"{rs.EXPORT} ({len(groups_map[rs.EXPORT])})", rs.IMPACT[rs.EXPORT])] = ("repair_action", rs.EXPORT, groups_map[rs.EXPORT])
        if groups_map[rs.IMPORT]:
            choices[(f"{rs.IMPORT} ({len(groups_map[rs.IMPORT])})", rs.IMPACT[rs.IMPORT])] = ("repair_action", rs.IMPORT, groups_map[rs.IMPORT])
        if groups_map[rs.REBUILD]:
            choices[(f"{rs.REBUILD} ({len(groups_map[rs.REBUILD])})", rs.IMPACT[rs.REBUILD])] = ("repair_action", rs.REBUILD, groups_map[rs.REBUILD])
        if groups_map[rs.INDEPENDENT]:
            choices[(f"{rs.INDEPENDENT} ({len(groups_map[rs.INDEPENDENT])})", rs.IMPACT[rs.INDEPENDENT])] = (
                "repair_action", rs.INDEPENDENT, groups_map[rs.INDEPENDENT]
            )
        picked = choose("Review Remaining Issues", choices)
        if not picked:
            return
        kind = picked[0]
        if kind == "repair_action":
            _, act, available = picked
            keys = rs._pick_keys(act, available)
            if not keys:
                continue
            print(session.describe(act, keys))
            if input(f"Confirm {act} [y/N] > ").strip().lower() != "y":
                continue
            session.run(audit, act, keys)
            print(session.message)
            continue

        _, cause, entries = picked
        if cause == rs.REVIEW_MISSING_CDN:
            sync_keys = [e.key for e in entries if e.row.cdn_missing]
            if sync_keys and input(f"Sync missing CDN via Kyouka for {len(sync_keys)} file(s) [Y/n] > ").strip().lower() in ("", "y"):
                sids = {e.row.item.sid for e in entries}
                fams = tuple({e.row.item.family for e in entries})
                audit.candidates(ids=sids, families=fams, sync_cdn=True)
                session.refresh_sids(audit, {(e.row.item.family.name, e.row.item.sid) for e in entries})
                continue

        mode = choose(f"{cause} ({len(entries)} file(s))", {
            (f"Backup & Remove ALL {len(entries)} file(s) to backups/ for clean re-translation",
             f"Saves verified .bak copies in {audit.backups} and removes broken copies from RedirectedResources."): "batch_park",
            ("Inspect 1-by-1", "View details and choose action per file."): "single",
        })
        if not mode:
            continue
        if mode == "batch_park":
            if input(f"Back up {len(entries)} file(s) to {audit.backups} and remove from RedirectedResources [y/N] > ").strip().lower() != "y":
                continue
            from .translation_inspector import Ledger

            ok = failed = 0
            affected = set()
            with lock(ensure_safe_directory(audit.state)):
                ledger = Ledger(audit)
                for e in entries:
                    r = e.row
                    try:
                        if r.sha:
                            data, _ = health.read(r.item.path, r.sha)
                            target_row = r
                        else:
                            data, sha = health.read(r.item.path)
                            target_row = health.replace(r, sha=sha) if hasattr(health, "replace") else r
                            if not getattr(target_row, "sha", ""):
                                from dataclasses import replace as _dc_replace
                                target_row = _dc_replace(r, sha=sha)
                        health._backup(audit, target_row, data)
                        ledger.invalidate(r.item.relative)
                        r.item.path.unlink()
                        affected.add((r.item.family.name, r.item.sid))
                        ok += 1
                    except _ERRORS as exc:
                        failed += 1
                        print(f"Failed for {r.item.relative}: {exc}")
            print(f"Batch backup & remove complete: moved={ok}/{len(entries)} failed={failed}")
            if ok:
                print(f"  Backups (.bak) saved in: {audit.backups}")
                session.refresh_sids(audit, affected)
            continue

        start = 0
        while True:
            page_entries = entries[start:start + 25]
            page = {(f"{e.row.item.relative}  [{e.row.status}]", (e.decision.reason or e.row.reason)[:90]): e for e in page_entries}
            if start:
                page[("Previous page", "")] = "prev"
            if start + 25 < len(entries):
                page[("Next page", "")] = "next"
            sel = choose(f"{cause} · {start + 1}–{min(start + 25, len(entries))} of {len(entries)}", page)
            if not sel:
                break
            if sel in ("prev", "next"):
                start += 25 if sel == "next" else -25
                continue
            row = sel.row
            print(f"\n{row.item.relative}  [{row.status}]")
            print(" ", sel.decision.reason or row.reason)
            try:
                res = _installed_action(audit, row, wrap, no_db, launch)
                if res is not None:
                    session.refresh_sids(audit, {(row.item.family.name, row.item.sid)})
                    break
            except _ERRORS as exc:
                print("Recovery stopped:", exc)


def _integrity_hub_cli(audit, session, wrap, no_db, launch, *, full_rescan_cb) -> int:
    """Single flat English CLI hub for Option 7 — zero nested two-layer menus or rescan loops."""
    from . import repair_session as rs, repair_state

    while True:
        total_files = len(session.entries)
        total_groups = len({(e.row.item.family.name, e.row.item.sid) for e in session.entries})
        healthy_n = session.bucket_counts.get(rs.BUCKET_HEALTHY, 0)
        official_ok = sum(
            1 for e in session.entries
            if e.bucket == rs.BUCKET_HEALTHY and e.provenance == "OFFICIAL_GLOBAL"
        )
        jp_ok = healthy_n - official_ok
        dup_pairs = len(session.duplicate_groups)
        review_n = session.bucket_counts.get(rs.BUCKET_NEEDS_REVIEW, 0)
        wrap_entries = session.bucket_entries(rs.BUCKET_AUTO_WRAP)
        misnamed_entries = session.bucket_entries(rs.BUCKET_MISNAMED)
        container_entries = session.bucket_entries(rs.BUCKET_CONTAINER_REPAIR)
        groups_map = session.groups()
        job_summary = repair_state.summarize_jobs(audit.state, audit.resources)
        dup_undo_n = sum(1 for _p, d in session.duplicate_receipts if d.get("phase") == "Archived")

        truth_versions = sorted({
            str(e.row.item.source.version)
            for e in session.entries
            if e.row.item.source and e.row.item.source.version
        })
        tv_label = ", ".join(truth_versions) if truth_versions else "offline"

        print("\n" + "=" * 66)
        print(f"  INSTALLATION INTEGRITY · TruthVersion {tv_label}")
        print("=" * 66)
        print(f"  Scanned:    {total_files:,} files ({total_groups:,} episodes)")
        print(f"  Healthy:    {healthy_n:,} OK ({official_ok:,} official Global · {jp_ok:,} JP-layout)")
        act_bits = []
        if wrap_entries:
            act_bits.append(f"{len(wrap_entries):,} Auto-Wrap")
        if misnamed_entries:
            act_bits.append(f"{len(misnamed_entries):,} Misnamed")
        if container_entries:
            act_bits.append(f"{len(container_entries):,} Container")
        if groups_map[rs.EMPTY]:
            act_bits.append(f"{len(groups_map[rs.EMPTY]):,} No-Text")
        if groups_map[rs.REPLACE]:
            act_bits.append(f"{len(groups_map[rs.REPLACE]):,} JP-Only Global")
        if groups_map[rs.QUEUE]:
            act_bits.append(f"{len(groups_map[rs.QUEUE]):,} Untranslated JP")
        if groups_map[rs.REPAIR]:
            act_bits.append(f"{len(groups_map[rs.REPAIR]):,} Global Auto-Repair")
        if dup_pairs:
            act_bits.append(f"{dup_pairs:,} Duplicate Pairs")
        if review_n:
            act_bits.append(f"{review_n:,} Review")
        print(f"  Actionable: {' · '.join(act_bits) if act_bits else '0 — All installed bundles are healthy.'}")
        if job_summary.has_any or dup_undo_n:
            job_line = job_summary.one_line()
            if dup_undo_n:
                job_line = (job_line + " · " if job_line else "") + f"{dup_undo_n} Duplicate Undo"
            print(f"  Jobs:       {job_line}")
        if session.audio_unverified_count:
            print(
                f"  Info:       Audio banks absent locally for {session.audio_unverified_count:,} files "
                "(voice check skipped; not an error)"
            )
        print(f"  Report:     {session.report}")
        print("-" * 66)

        options = {}
        if wrap_entries:
            options[(
                f"Revert Auto-Wrap & Spacing ({len(wrap_entries):,} ADV bundles)",
                "Unwrap soft breaks, merge PA-04 splits, and fix glued spaces (.bak per file).",
            )] = ("batch_wrap", wrap_entries)
        if misnamed_entries:
            options[(
                f"Auto-Rename Misnamed ({len(misnamed_entries):,})",
                "Rename verified bare bundles to canonical filenames (.bak per file).",
            )] = ("batch_rename", misnamed_entries)
        if container_entries:
            options[(
                f"Container Repair vs CDN ({len(container_entries):,})",
                "Rebuild aligned JP-layout containers from CDN (.bak per file).",
            )] = ("batch_container", container_entries)
        if groups_map[rs.EMPTY]:
            options[(
                f"Remove Verified No-Text ({len(groups_map[rs.EMPTY]):,})",
                rs.IMPACT[rs.EMPTY],
            )] = ("repair_action", rs.EMPTY, groups_map[rs.EMPTY])
        if groups_map[rs.REPLACE]:
            options[(
                f"Replace JP-Only Global & Queue Auto Story ({len(groups_map[rs.REPLACE]):,})",
                rs.IMPACT[rs.REPLACE],
            )] = ("compound_replace", groups_map[rs.REPLACE])
        if groups_map[rs.QUEUE]:
            options[(
                f"Queue Untranslated JP to Auto Story ({len(groups_map[rs.QUEUE]):,})",
                rs.IMPACT[rs.QUEUE],
            )] = ("compound_queue", groups_map[rs.QUEUE])
        if groups_map[rs.REPAIR]:
            options[(
                f"Auto Repair Global ({len(groups_map[rs.REPAIR]):,})",
                rs.IMPACT[rs.REPAIR],
            )] = ("repair_action", rs.REPAIR, groups_map[rs.REPAIR])
        if dup_pairs:
            options[(
                f"Resolve Duplicate Conflicts ({dup_pairs:,} pairs / {sum(len(g.rows) for g in session.duplicate_groups):,} files)",
                "Grouped by episode pair (Byte-Identical, Auto/Misora vs Legacy_Global, Ambiguous).",
            )] = ("duplicates", None)
        if review_n or groups_map[rs.EXPORT] or groups_map[rs.IMPORT] or groups_map[rs.REBUILD]:
            options[(
                f"Review Unresolved Issues ({review_n:,} files in {len(session.review_groups)} group(s))",
                "Grouped by defect type (Missing CDN, Corrupt, Hazard, Missing Text, Mapping Conflict).",
            )] = ("review", None)
        if job_summary.has_any or dup_undo_n:
            options[(
                f"Manage Repair Jobs ({job_summary.one_line() or f'{dup_undo_n} duplicate undo'})",
                "Dispatch Pending, Collect & Apply, Re-queue QC Blocked, Recover, or Undo.",
            )] = ("jobs", None)
        options[("Search / Inspect Any File", "Find by ID or path, compare Regional diff, or check Audio info.")] = ("search", None)
        options[("Open HTML Report", str(session.report))] = ("open_report", None)

        picked = choose("Installation Integrity Hub", options)
        if not picked:
            return 0
        kind = picked[0]
        if kind == "open_report":
            msg = session.open(session.report)
            if msg:
                print(msg)
        elif kind == "search":
            _search_browse_cli(audit, session, wrap, no_db, launch)
        elif kind == "duplicates":
            _resolve_duplicates_cli(audit, session)
        elif kind == "review":
            _review_unresolved_cli(audit, session, wrap, no_db, launch)
        elif kind == "jobs":
            mutated = rs.manage_active_jobs_cli(audit, choose, return_mutated=True, launch=launch)
            if mutated:
                session.refresh_sids(audit, mutated)
            else:
                session.refresh_metadata(audit)
        elif kind == "batch_wrap":
            entries = picked[1]
            rows = [e.row for e in entries]
            print(
                f"\nRevert Auto-Wrap & Spacing: {len(rows):,} ADV bundle(s) | "
                f"wrapped={sum(r.wrapped_slots for r in rows)} "
                f"pa04={sum(r.continuation_boxes for r in rows)} "
                f"glued={sum(r.glued_multiseg_boxes for r in rows)}"
            )
            if input("Proceed with batch Revert Auto-Wrap (.bak per file) [y/N] > ").strip().lower() == "y":
                _run_batch_revert(audit, rows, merge_continuations=True, flatten_all=False)
                session.refresh_sids(audit, {(r.item.family.name, r.item.sid) for r in rows})
            else:
                print("Cancelled.")
        elif kind == "batch_rename":
            rows = [e.row for e in picked[1]]
            if input(f"Confirm Auto-Rename for {len(rows):,} misnamed bundle(s) [y/N] > ").strip().lower() == "y":
                _run_batch_rename(audit, rows)
                session.refresh_sids(audit, {(r.item.family.name, r.item.sid) for r in rows})
            else:
                print("Cancelled.")
        elif kind == "batch_container":
            rows = [e.row for e in picked[1]]
            if input(f"Confirm Container Repair vs CDN for {len(rows):,} bundle(s) [y/N] > ").strip().lower() == "y":
                _run_batch_repair(audit, rows)
                session.refresh_sids(audit, {(r.item.family.name, r.item.sid) for r in rows})
            else:
                print("Cancelled.")
        elif kind == "repair_action":
            _, act, available = picked
            keys = rs._pick_keys(act, available)
            if not keys:
                print("Cancelled.")
                continue
            print(session.describe(act, keys))
            if input(f"Confirm {act} [y/N] > ").strip().lower() != "y":
                print("Cancelled.")
                continue
            session.run(audit, act, keys)
            print(session.message)
        elif kind == "compound_replace":
            from . import repair_story as _repair_story
            available = picked[1]
            keys = rs._pick_keys(rs.REPLACE, available)
            if not keys:
                print("Cancelled.")
                continue
            print(session.describe(rs.REPLACE, keys))
            if input(f"Back up and detach {len(keys)} JP-only Global file(s) [y/N] > ").strip().lower() != "y":
                print("Cancelled.")
                continue
            session.run(audit, rs.REPLACE, keys)
            print(session.message)
            queued_ready = [k for k in keys if k in session.groups()[rs.QUEUE]]
            if queued_ready and input(f"Queue {len(queued_ready)} detached episode(s) to Auto Story now? [Y/n] > ").strip().lower() in ("", "y"):
                session.run(audit, rs.QUEUE, queued_ready)
                print(session.message)
                sendable = [k for k in queued_ready if k in session.groups()[rs.SEND]]
                if sendable and input(f"Dispatch {len(sendable)} queued episode(s) now? [y/N] > ").strip().lower() == "y":
                    chosen = rs._prompt_transport(cfg_path=audit.config_path)
                    if chosen is not None:
                        via, publish = chosen
                        session.run(audit, rs.SEND, sendable, via=via, publish=publish)
                        print(session.message)
                        if "0 failed" in session.message:
                            _repair_story.open_repair_dashboard(audit.paths, enabled=launch)
                    else:
                        print("Cancelled.")
        elif kind == "compound_queue":
            from . import repair_story as _repair_story
            available = picked[1]
            keys = rs._pick_keys(rs.QUEUE, available)
            if not keys:
                print("Cancelled.")
                continue
            print(session.describe(rs.QUEUE, keys))
            if input(f"Queue {len(keys)} episode(s) into one combined repair job [y/N] > ").strip().lower() != "y":
                print("Cancelled.")
                continue
            session.run(audit, rs.QUEUE, keys)
            print(session.message)
            sendable = [k for k in keys if k in session.groups()[rs.SEND]]
            if sendable and input(f"Dispatch {len(sendable)} queued episode(s) now? [y/N] > ").strip().lower() == "y":
                chosen = rs._prompt_transport(cfg_path=audit.config_path)
                if chosen is not None:
                    via, publish = chosen
                    session.run(audit, rs.SEND, sendable, via=via, publish=publish)
                    print(session.message)
                    if "0 failed" in session.message:
                        _repair_story.open_repair_dashboard(audit.paths, enabled=launch)
                else:
                    print("Cancelled.")


def installed_tools(args, cfg, paths, wrap, no_db, action, *, launcher=False):
    from .bundle_integrity import Audit, auto_rename, check_integrity, check_integrity_with_views
    from . import repair_duplicates, repair_session as rs, repair_state
    from .story_family import family_for
    from .translation_inspector import inspect_translations

    families = tuple(FAMILIES.values()) if args.type in (None, "all") else (FAMILIES[args.type],)
    ids = None
    if args.ids is not None:
        ids = {sid.strip() for sid in args.ids.split(",")}
        if any(family_for(sid) not in families for sid in ids):
            raise ValueError("ID does not match --type")
    backup_dir = load_misora_config(cfg).get("backup_folder")
    sync = bool(getattr(args, "sync_cdn", False))
    deep = bool(getattr(args, "deep", False))
    clear = bool(getattr(args, "clear_cache", False))
    fix = bool(getattr(args, "fix_names", False))
    revert_wrap = bool(getattr(args, "revert_wrap", False))
    keep_boxes = bool(getattr(args, "keep_boxes", False))
    flatten_all = bool(getattr(args, "flatten_all", False))
    repair_all = bool(getattr(args, "repair_all", False))
    yes_flag = bool(getattr(args, "yes", False))
    interactive = bool(launcher or getattr(args, "interactive", False))

    if launcher and action == "check-integrity":
        # Fast-Path (<50 ms): let user manage active repair jobs without scanning 3,000+ bundles.
        fast_audit = Audit(paths, config_path=cfg.absolute(), backup_dir=backup_dir, progress=lambda _m: None)
        job_summary = repair_state.summarize_jobs(fast_audit.state, fast_audit.resources)
        dup_undo_n = sum(
            1 for _p, d in repair_duplicates.list_duplicate_receipts(fast_audit.state, fast_audit.resources, strict=False)
            if d.get("phase") == "Archived"
        )
        if job_summary.has_any or dup_undo_n:
            status_text = job_summary.one_line() or f"{dup_undo_n} duplicate archive(s) undoable"
            entry = choose("Check Installed Integrity", {
                (f"Manage Active Repair Jobs ({status_text} — instant, no scan)",
                 "Dispatch Pending, Collect & Apply, Recover, or Undo immediately."): "jobs",
                ("Run Full Integrity Scan",
                 "Scan installed bundles across All / ADV / LipSync / Movie."): "scan",
            })
            if not entry:
                return 0
            if entry == "jobs":
                return rs.manage_active_jobs_cli(fast_audit, choose)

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

    def _scan_integrity(*, do_sync=False):
        rbar, rprog = _make_audit_progress("check-integrity")
        raudit = Audit(paths, config_path=cfg.absolute(), backup_dir=backup_dir, progress=rprog)
        try:
            triples = check_integrity_with_views(raudit, families=families, ids=ids, sync_cdn=do_sync)
            rows_out = [row for row, _lv, _jv in triples]
            views_out = {str(row.item.path): (lv, jv) for row, lv, jv in triples}
            return raudit, rows_out, views_out
        finally:
            rbar.close(clear=True)

    if action == "check-integrity":
        audit, rows, views = _scan_integrity(do_sync=sync)
        selection = dict(families=families, ids=ids, sync_cdn=False)
        if fix and not repair_all:
            renamed_any = False
            for row in rows:
                if row.status == "MISNAMED" and not getattr(row, "protected", False):
                    print("Renamed", auto_rename(audit, row))
                    renamed_any = True
            if renamed_any:
                audit, rows, views = _scan_integrity(do_sync=False)

        if repair_all:
            misnamed = [r for r in rows if r.status == "MISNAMED" and not getattr(r, "protected", False)]
            repairable = [r for r in rows if r.can_repair]
            revertable = [r for r in rows if getattr(r, "can_revert_wrap", False)]
            if not (misnamed or repairable or revertable):
                print("Repair-All: no misnamed, repairable, or auto-wrapped bundles found.")
            else:
                mode_desc = "keep PA-04 boxes" if keep_boxes else "merge PA-04 boxes"
                if flatten_all:
                    mode_desc += ", flatten-all"
                preview = [
                    f"Phase 1 (Auto-Rename): {len(misnamed)} misnamed bundle(s)",
                    f"Phase 2 (Repair vs CDN): {len(repairable)} repairable bundle(s)",
                    f"Phase 3 (Revert Auto-Wrap, {mode_desc}): {len(revertable)} eligible ADV bundle(s) (+ any unlocked after rename/repair)",
                ]
                if _confirm_batch("Batch Repair-All Preview", preview, yes=yes_flag, interactive=interactive):
                    if misnamed and _run_batch_rename(audit, misnamed):
                        audit, rows, views = _scan_integrity(do_sync=False)
                    repairable = [r for r in rows if r.can_repair]
                    if repairable and _run_batch_repair(audit, repairable):
                        audit, rows, views = _scan_integrity(do_sync=False)
                    revertable = [r for r in rows if getattr(r, "can_revert_wrap", False)]
                    if revertable and _run_batch_revert(
                        audit, revertable, merge_continuations=not keep_boxes, flatten_all=flatten_all,
                    ):
                        audit, rows, views = _scan_integrity(do_sync=False)
        elif revert_wrap:
            revertable = [r for r in rows if getattr(r, "can_revert_wrap", False)]
            if not revertable:
                print("Revert Auto-Wrap: no eligible ADV bundles with wrap/PA-04 health issues found.")
            else:
                mode_desc = "keep PA-04 boxes" if keep_boxes else "merge PA-04 boxes"
                if flatten_all:
                    mode_desc += ", flatten-all"
                preview = [
                    f"Target bundles: {len(revertable)} ADV bundle(s) ({mode_desc})",
                    f"Wrapped slots: {sum(r.wrapped_slots for r in revertable)} | "
                    f"PA-04 splits: {sum(r.continuation_boxes for r in revertable)} | "
                    f">3L boxes: {sum(r.overflow_boxes for r in revertable)} | "
                    f"Illegal breaks: {sum(r.illegal_break_slots for r in revertable)} | "
                    f"Glued multi-seg: {sum(r.glued_multiseg_boxes for r in revertable)}",
                ]
                if _confirm_batch("Batch Revert Auto-Wrap Preview", preview, yes=yes_flag, interactive=interactive):
                    if _run_batch_revert(
                        audit, revertable, merge_continuations=not keep_boxes, flatten_all=flatten_all,
                    ):
                        audit, rows, views = _scan_integrity(do_sync=False)

        # Build single-pass triage session (auto=False so Chrome never steals terminal focus).
        bar, prog_cb = _make_audit_progress("Building triage")
        triage_audit = Audit(paths, config_path=cfg.absolute(), backup_dir=backup_dir, progress=prog_cb)
        try:
            session = rs.Session(triage_audit, rows, selection, auto=False, views=views)
        finally:
            bar.close(clear=True)
        hub_audit = Audit(paths, config_path=cfg.absolute(), backup_dir=backup_dir, progress=lambda _m: None)

        if not interactive:
            print(session.summary)
            print("Report:", session.report)
            print("Log:   ", session.log)
            return int(bool(session.actionable_count()) and not launcher)
        return _integrity_hub_cli(
            hub_audit, session, wrap, no_db, not args.no_open,
            full_rescan_cb=lambda: _scan_integrity(do_sync=False),
        )

    # Option 8: Inspect Installed Translations
    while True:
        bar, prog_cb = _make_audit_progress(action)
        audit = Audit(paths, config_path=cfg.absolute(), backup_dir=backup_dir, progress=prog_cb)
        selection = dict(families=families, ids=ids, sync_cdn=sync)
        try:
            rows = inspect_translations(audit, deep=deep, clear_cache=clear, **selection)
        finally:
            bar.close(clear=True)
        audit = Audit(paths, config_path=cfg.absolute(), backup_dir=backup_dir, progress=lambda _m: None)
        affected = _report_installed(rows, summary=False)
        sync = clear = False
        if not interactive or not affected:
            return int(bool(affected) and not launcher)
        picked = choose("Inspect or recover one installed file", affected)
        if not picked:
            return 0
        try:
            next_action = _installed_action(audit, picked, wrap, no_db, not args.no_open)
        except _ERRORS as exc:
            print("Recovery stopped:", exc)
            continue
        if not next_action:
            return 0
        ids = {picked.item.sid}
        sync = next_action == "sync"
        if not sync:
            action = next_action
            if action == "check-integrity":
                return installed_tools(args, cfg, paths, wrap, no_db, "check-integrity", launcher=False)
        deep, clear = True, False


def episodes(lib, run):
    record = lib.current(run)
    rows = []
    safe_dir_files = getattr(_workflow_module(), "_safe_dir_files", None)
    dir_cache: dict[Path, set[str] | None] = {}

    def _dir_files(folder: Path) -> set[str] | None:
        if safe_dir_files is None:
            return None
        if folder not in dir_cache:
            dir_cache[folder] = safe_dir_files(folder)
        return dir_cache[folder]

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
            name = item["file"]
            batch_id = item.get("batch")
            res_dir = lib.root / "exchange" / run / (batch_id or "") / "results"
            local_files = _dir_files(res_dir)
            ret_files = None
            if record.get("via") == "hybrid" and batch_id:
                ah = _transport(record, item).get("agent_hash")
                if ah and re.fullmatch("[0-9a-f]{64}", ah):
                    ret_files = _dir_files(lib.jobs / run / "returns" / ah)
            json_name, txt_name, ckpt_name = name + ".json", name + ".txt", f".ckpt_{name}.json"
            maybe_reply = (
                local_files is None
                or json_name in local_files
                or txt_name in local_files
                or (record.get("via") == "hybrid" and batch_id and (ret_files is None or json_name in ret_files))
            )
            maybe_ckpt = local_files is None or ckpt_name in local_files
            reply = None
            reply_exists = False
            try:
                if maybe_reply:
                    reply = lib._reply(run, sid)
                    reply_exists = reply.exists()
                if reply_exists and reply is not None:
                    answer = worker.decode_episode_reply(reply.read_bytes())
                    if answer.get("version") != 4 or not isinstance(answer.get("lines"), dict):
                        raise ValueError("invalid reply")
                    status = "Ready"
                elif maybe_ckpt and _transport(record, item).get("agent_hash"):
                    ckpt_base = lib.result(run, sid)
                    checkpoint = checked(ckpt_base.with_name(".ckpt_" + ckpt_base.name))
                    if checkpoint.exists():
                        saved, held, isolated, finished = worker.checkpoint_details(
                            checkpoint, _transport(record, item)["agent_hash"], item.get("lines"))
                        if isolated and finished:
                            status, reason = "Isolated", f"{len(isolated)} isolated, {len(held)} held"
                        elif held:
                            reason = ", ".join(f"{k}: {v}" for k, v in held.items())
                            status = "Held" if finished else "Pending"
                        elif saved and not finished:
                            status = "Translating"
                            reason = f"{len(saved)}/{item.get('lines', 0)} lines"
            except (OSError, ValueError) as exc:
                status, reason = "Held", str(exc)
            failure = record.get("errors", {}).get(sid)
            if (failure and not failure.get("collision")
                    and (not reply_exists or (reply is not None and failure["mtime"] == reply.stat().st_mtime_ns))):
                status = "Isolated" if failure.get("isolated") else "Held"
                reason = failure["reason"]
        rows.append({"id": sid, "batch": item.get("batch", ""), "segment": item.get("segment", ""),
                     "title": item.get("title", ""), "lines": item.get("lines", 0),
                     "voices": item.get("voices", 0), "status": status, "reason": reason,
                     "flags": record.get("flags", {}).get(sid, 0)})
    return rows


def _build_dashboard_view(lib, run):
    record = lib.current(run)
    via = record.get("via", "agent")
    prompt = record.get("prompt", "")
    dest = record.get("destination", str(lib.exchange(run)))
    rows = lib.episodes(run)
    statuses = {row["id"]: row["status"] for row in rows}
    batches = []
    groups = record.get("batches", {})
    segments_map = record.get("segments") or {}
    pub_sha = record.get("web_pub_sha")
    web_shards = record.get("web_shards") or {}
    exchange_base = record.get("exchange")
    rules_path = f"{exchange_base}/WORKER_RULES.md" if exchange_base else None

    def _slug_from_url(raw_url: str | None) -> str | None:
        if not raw_url:
            return None
        tail = raw_url.removeprefix("https://github.com/")
        for marker in ("/tree/", "/blob/"):
            if marker in tail:
                return tail.split(marker, 1)[0]
        return None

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
        slug = record.get("web_slug") or _slug_from_url(meta.get("web_url"))
        b_shard = meta.get("web_shard")
        b_pub_sha = (web_shards.get(b_shard, {}).get("pub_sha") if b_shard and isinstance(web_shards.get(b_shard), dict) else None) or pub_sha
        prompts = _batch_prompts(run, lib.family, folder=meta.get("folder"), zip_path=meta.get("zip"),
                                 web_slug=slug, web_prefix=meta.get("web_prefix"),
                                 web_branch=meta.get("web_branch", f"misora/{run}/{bid}"),
                                 pub_sha=b_pub_sha, rules_path=rules_path)
        seg_cards = []
        for wid in meta.get("segments") or ():
            smeta = segments_map.get(wid)
            if not smeta:
                continue
            sids = smeta["ids"]
            scounts = Counter(statuses[sid] for sid in sids)
            sslug = slug or _slug_from_url(smeta.get("web_url"))
            s_shard = smeta.get("web_shard")
            s_pub_sha = (web_shards.get(s_shard, {}).get("pub_sha") if s_shard and isinstance(web_shards.get(s_shard), dict) else None) or pub_sha
            sprompts = _batch_prompts(
                run, lib.family,
                folder=meta.get("folder"),
                zip_path=smeta.get("zip"),
                web_slug=sslug,
                web_prefix=smeta.get("web_prefix"),
                web_branch=smeta.get("web_branch", f"misora/{run}/{wid}"),
                segment_id=wid,
                pub_sha=s_pub_sha,
                rules_path=rules_path,
            )
            seg_cards.append({
                "id": wid,
                "batch": bid,
                "segment_index": smeta.get("segment_index", 1),
                "segment_total": smeta.get("segment_total", len(meta.get("segments") or ())),
                "count": len(sids),
                "first_id": sids[0],
                "last_id": sids[-1],
                "est_tokens": smeta.get("est_tokens"),
                "oversized": smeta.get("oversized", False),
                "zip": smeta.get("zip"),
                "web_url": smeta.get("web_url"),
                "web_shard": s_shard,
                **{f"{lane}_prompt": text for lane, text in sprompts.items()},
                "counts": {s: scounts[s] for s in ("Installed", "Ready", "Translating", "Pending", "Isolated", "Held")},
            })
        ag_cards = []
        for gid, gmeta in (meta.get("agent_groups") or {}).items():
            gids = gmeta.get("ids") or ()
            if not gids:
                continue
            gcounts = Counter(statuses[sid] for sid in gids)
            gprompts = _batch_prompts(
                run, lib.family,
                folder=meta.get("folder"),
                segment_id=gid,
            )
            ag_cards.append({
                "id": gid,
                "batch": bid,
                "count": len(gids),
                "slots": gmeta.get("slots", 0),
                "first_id": gids[0],
                "last_id": gids[-1],
                "est_tokens": gmeta.get("est_tokens"),
                "agent_prompt": gprompts.get("agent", ""),
                "counts": {s: gcounts[s] for s in ("Installed", "Ready", "Translating", "Pending", "Isolated", "Held")},
            })
        card = {
            "id": bid, "count": len(ids), "first_id": ids[0], "last_id": ids[-1],
            "est_tokens": meta.get("est_tokens"), "slots": meta.get("slots", 0),
            "oversized": meta.get("oversized", False),
            "folder": meta.get("folder"), "zip": meta.get("zip"), "web_url": meta.get("web_url"),
            **{f"{lane}_prompt": text for lane, text in prompts.items()},
            "counts": {s: counts[s] for s in ("Installed", "Ready", "Translating", "Pending", "Isolated", "Held")},
        }
        if ag_cards:
            card["agent_groups"] = ag_cards
        if seg_cards:
            card["segments"] = seg_cards
        batches.append(card)
    path = checked(lib.root / "dashboards" / "latest_dashboard.html")
    web_configured = bool(lib.paths.web_repo or lib.paths.web_repo_dir or record.get("web_slug"))
    view = {"run": run, "family": FAMILY_LABEL[lib.family.name], "mode": "ZIP" if via == "zip" else via.title(),
            "db": record.get("mode", "queued"), "path": dest, "prompt": "" if batches else prompt, "episodes": rows,
            "batches": batches, "open_isolations": len(lib.isolations), "complete": record["phase"] == "completed",
            "web_configured": web_configured, "web_publish_state": record.get("web_publish_state", ""),
            "dashboard_path": str(path)}
    if lib.family is ADV:
        view["wrap"] = "ADV Wrap ON" if lib.wrap else "ADV Wrap OFF"
        view["auto_insert_box"] = (
            "PA-04 Auto Insert Box ON"
            if getattr(lib, "auto_insert_box", False)
            else "PA-04 Auto Insert Box OFF"
        )
    return view


def handoff(lib, run, *, present=True):
    record = lib.current(run)
    via = record.get("via", "agent")
    prompt = record.get("prompt", "")
    dest = record.get("destination", str(lib.exchange(run)))
    view = _build_dashboard_view(lib, run)
    rows = view["episodes"]
    batches = view["batches"]
    statuses = {row["id"]: row["status"] for row in rows}
    # Preserve sibling active runs inside latest_dashboard.html instead of erasing them (BUG-09a).
    all_views = [view]
    seen_runs = {run}
    for other_id, other_rec in sorted(lib.runs.items(), key=lambda kv: kv[1].get("created", 0), reverse=True):
        if other_id in seen_runs or other_rec.get("version") != 4 or not other_rec.get("active"):
            continue
        try:
            all_views.append(_build_dashboard_view(lib, other_id))
            seen_runs.add(other_id)
        except _ERRORS:
            continue
    path = checked(lib.root / "dashboards" / "latest_dashboard.html")
    write_bytes_atomic(path, dashboard.render_unified(all_views, active_run=run).encode())
    effective_present = present and not getattr(lib, "_suppress_handoff_present", False)
    if effective_present:
        if via in ("agent", "hybrid") and not is_path_within(lib.paths.work_dir, _REPO_ROOT):
            print(
                f"  [!] Note: Agent job folder ({lib.exchange(run)}) is outside Misora workspace ({_REPO_ROOT}) — "
                "ensure your Agent has access or move Work folder inside the workspace."
            )
        if via == "agent" and prompt and any(r["status"] in ("Pending", "Translating") for r in rows):
            if record.get("agent_hash"):
                worker.check_job_hygiene(lib.exchange(run), expected=record["agent_hash"])
            if lib.launch and dashboard.copy_to_clipboard(prompt):
                print("Prompt copied. Press Ctrl+V in your Agent.")
            else:
                print("Agent prompt:", lib.exchange(run) / "PROMPT.txt")
        server_url = getattr(lib, "_dashboard_server_url", None)
        dashboard.open_dashboard(path, enabled=lib.launch, url=server_url, active_run=run)
        print("Dashboard:", server_url or path)
        if record.get("batches"):
            seg_total = sum(len(b.get("segments") or ()) for b in batches)
            seg_note = f" ({seg_total} nested segments)" if seg_total else ""
            print(f"{len(batches)} batches{seg_note} | {len(rows)} episodes | {dict(Counter(statuses.values()))}")
        else:
            print({"agent": "Job directory:", "zip": "ZIP:", "web": "Web:"}[via], dest)
        print("When ready, choose 2 in story.bat (or D for Dashboard / W to watch live) or run story.bat apply --run"
              if via == "agent" else "Collect with Option 2 in story.bat for run", run)
    return rows
