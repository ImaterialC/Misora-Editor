"""Story Web repository validation, publication and pinned reply collection."""
from __future__ import annotations

import os
import re
import secrets
import subprocess
import tempfile
from pathlib import Path

from . import story_progress as _progress
from . import story_worker as worker
from .story_files import assert_no_reparse_in_path
from .story_config import _WEB_REPO_SLUG, _paths_overlap_resolved, checked, _workflow_module
from .story_dispatch import (
    RUN, _batch_prompts, _job_files, _write_job, _reply_name, _same_reply,
)

_WEB_PREFIX = "Misora"
_GITHUB_HTTPS_REMOTE = re.compile(
    r"^https?://(?:[^/@\s]+@)?github\.com/([A-Za-z0-9._-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?$",
    re.IGNORECASE,
)
_GITHUB_SSH_REMOTE = re.compile(
    r"^(?:ssh://)?git@github\.com[:/]([A-Za-z0-9._-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?$",
    re.IGNORECASE,
)


def _git_process(web_dir: Path, *git_args: str, timeout: int = 30, allowed=(0,), index=None):
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    if index is not None:
        env["GIT_INDEX_FILE"] = str(index)
    try:
        proc = subprocess.run(
            ["git", "-C", str(web_dir), *git_args],
            check=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            env=env,
        )
    except FileNotFoundError as exc:
        raise ValueError("git CLI is required for --via web but was not found on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"git {' '.join(git_args)} timed out after {timeout}s") from exc
    if proc.returncode not in allowed:
        detail = (proc.stderr or proc.stdout).decode("utf-8", "replace").strip() or f"exit code {proc.returncode}"
        detail = re.sub(r"://[^/\s@]+@", "://<redacted>@", detail)
        raise ValueError(f"git {' '.join(git_args)} failed: {detail}")
    return proc


def _git_bytes(web_dir: Path, *git_args: str, timeout: int = 30) -> bytes:
    return _git_process(web_dir, *git_args, timeout=timeout).stdout


def _git(web_dir: Path, *git_args: str, timeout: int = 30) -> str:
    return _git_bytes(web_dir, *git_args, timeout=timeout).decode("utf-8", "replace")


def _infer_web_repo(remote_url: str) -> str | None:
    url = remote_url.strip()
    for pattern in (_GITHUB_HTTPS_REMOTE, _GITHUB_SSH_REMOTE):
        if match := pattern.fullmatch(url):
            return match[1]
    return None


def _validate_web_repo(
    web_repo_dir: Path,
    web_repo: str | None,
    protected_roots: tuple[tuple[Path, str], ...],
    *, require_clean_main: bool = True,
) -> tuple[Path, str]:
    _git = _workflow_module()._git
    web_dir = assert_no_reparse_in_path(os.path.abspath(web_repo_dir), must_exist=True)
    if not web_dir.is_dir():
        raise ValueError(f"web-repo-dir is not a directory: {web_dir}")
    for root, label in protected_roots:
        if _paths_overlap_resolved(web_dir, root):
            raise ValueError(f"web-repo-dir overlaps {label}")

    toplevel = assert_no_reparse_in_path(
        os.path.abspath(_git(web_dir, "rev-parse", "--show-toplevel").strip()),
        must_exist=True,
    )
    if toplevel.resolve() != web_dir.resolve():
        raise ValueError(f"web-repo-dir must be the git repository root ({toplevel}), not {web_dir}")
    for root, label in protected_roots:
        if _paths_overlap_resolved(toplevel, root):
            raise ValueError(f"web-repo-dir git root overlaps {label}")

    if require_clean_main:
        _git(web_dir, "rev-parse", "--verify", "HEAD")
        branch = _git(web_dir, "symbolic-ref", "--short", "HEAD").strip()
        if branch != "main":
            raise ValueError(f"Web exchange repo must be checked out on branch 'main', got {branch!r}")
        if _git(web_dir, "status", "--porcelain").strip():
            raise ValueError(f"Web exchange repo has uncommitted changes: {web_dir}")
    remote_url = _git(web_dir, "remote", "get-url", "origin").strip()
    if not remote_url:
        raise ValueError(f"Web exchange repo has no 'origin' remote: {web_dir}")

    if web_repo:
        slug = web_repo.strip()
        if not _WEB_REPO_SLUG.fullmatch(slug):
            raise ValueError(f"Invalid --web-repo slug (expected owner/repo): {slug!r}")
    else:
        slug = _infer_web_repo(remote_url) or "<configured-web-repo>"
    return web_dir, slug


def _sync_web_repo(web_dir: Path) -> None:
    _git = _workflow_module()._git
    with _progress.Spinner("Git syncing Web exchange repo", timeout=60, auto_tick=True, cancel_hint=True):
        _git(web_dir, "fetch", "origin", "main", timeout=60)
        _git(web_dir, "pull", "--ff-only", "origin", "main", timeout=60)


def _publish_web(repo, stage, prefix, expected, run):
    """Build the commit with a private index so a failed push leaves clean main retryable."""
    _git = _workflow_module()._git
    base = _git(repo, "rev-parse", "origin/main").strip()
    git_dir = _git(repo, "rev-parse", "--absolute-git-dir").strip()

    def staged(*args):
        return _git_process(stage, f"--git-dir={git_dir}", f"--work-tree={stage}", *args,
                            index=stage.parent / "index").stdout.decode("utf-8").strip()

    staged("read-tree", base)
    staged("add", "--", prefix)
    if set(staged("diff", "--cached", "--name-only", base).splitlines()) != expected:
        raise ValueError("unexpected staged paths")
    commit = staged("commit-tree", staged("write-tree"), "-p", base, "-m", "Translate story " + run)
    if (_git(repo, "symbolic-ref", "--short", "HEAD").strip() != "main"
            or _git(repo, "rev-parse", "HEAD").strip() != base
            or _git(repo, "status", "--porcelain").strip()):
        raise ValueError("Web checkout changed while preparing publication")
    with _progress.Spinner(f"Git pushing Web batch ({run})", timeout=60, auto_tick=True, cancel_hint=True):
        _git(repo, "push", "origin", f"{commit}:refs/heads/main", timeout=60)
    # The remote dispatch is live even if the checkout changed during the push.
    try:
        if (_git(repo, "symbolic-ref", "--short", "HEAD").strip() == "main"
                and _git(repo, "rev-parse", "HEAD").strip() == base
                and not _git(repo, "status", "--porcelain").strip()):
            _git(repo, "merge", "--ff-only", "--no-overwrite-ignore", commit, timeout=60)
        else:
            print("Warning: Web published. Checkout changed, skipping local fast-forward.")
    except (OSError, ValueError) as exc:
        print("Warning: Web published. Local fast-forward failed:", exc)


def _fetch_web_refs(repo, run):
    """Fetch only this run and main. Pin object IDs throughout inspection and reads."""
    _git = _workflow_module()._git
    main = "refs/remotes/origin/main"
    workers = f"refs/remotes/origin/misora/{run}/"
    # Include main in the same fetch so an empty wildcard is a successful fetch.
    # Explicit refspecs and pruning prevent reusing deleted worker branches.
    with _progress.Spinner(f"Git fetching Web results ({run})", timeout=60, auto_tick=True, cancel_hint=True):
        _git(repo, "fetch", "--atomic", "--no-write-fetch-head", "--no-recurse-submodules",
             "--no-tags", "--no-prune-tags", "--prune", "--refmap=", "origin",
             f"+refs/heads/main:{main}", f"+refs/heads/misora/{run}/*:{workers}*", timeout=60)
    refs = {}
    listing = _git(repo, "for-each-ref", "--format=%(refname) %(objectname)", main, workers.rstrip("/"))
    for row in listing.splitlines():
        ref, oid = row.split()
        if ref == main or (ref.startswith(workers) and re.fullmatch(r"b[0-9]{2,}", ref[len(workers):])):
            refs[ref] = oid
    if main not in refs:
        raise ValueError("missing fetched main")
    return main, workers, refs


def _web_entries(repo, oid, prefix, allowed):
    """Index only exact bound result paths. Never dereference a tree entry as a local path."""
    entries = {}
    tree = _git_bytes(repo, "ls-tree", "-r", "-l", "-z", oid, "--", prefix)
    for row in tree.split(b"\0"):
        if not row:
            continue
        header, relative = row.split(b"\t", 1)
        directory, _, filename = relative.decode("utf-8", "surrogateescape").rpartition("/")
        name = _reply_name(filename)
        if name is None or (directory, name) not in allowed:
            continue
        mode, kind, _, size = header.split()
        safe = (mode in (b"100644", b"100755") and kind == b"blob" and size.isdigit()
                and 0 < int(size) <= worker.LIMIT)
        entries.setdefault(name, []).append((f"{oid}:{directory}/{filename}", int(size) if safe else None))
    return entries


def _web_blob(repo, entries):
    if any(size is None for _, size in entries):
        raise ValueError("unsafe or oversized web result")
    result = None
    for spec, size in entries:
        data = _git_bytes(repo, "show", spec)
        if len(data) != size:
            raise ValueError("web result size mismatch")
        if result is None:
            # A malformed single blob must fail within its own branch.
            worker.decode_episode_reply(data)
        if result is not None and not _same_reply(result, data):
            raise ValueError("conflicting .txt and .json replies")
        result = data
    return result


def _web_preference(repo, main, branch):
    for older, newer in ((main, branch), (branch, main)):
        proc = _git_process(repo, "merge-base", "--is-ancestor", older, newer, allowed=(0, 1))
        if proc.returncode == 0:
            return newer
    raise ValueError("conflicting web results across main and worker branch")


def _publish_packets(lib, record, packets):
    """Publish only verified private packets. No worker folders or checkpoints are copied."""
    run = record["run"]
    repo, slug = lib.web()
    base = f"{_WEB_PREFIX}/{run}/{secrets.token_hex(5)}"
    if checked(repo / base).exists():
        raise ValueError("web destination exists")
    url = f"https://github.com/{slug}"
    published = dict(record, exchange=base, web_slug=slug)
    if record.get("batches"):
        batches = {bid: dict(meta) for bid, meta in record["batches"].items()}
        published["batches"] = batches
        if record["via"] == "web":
            published["destination"] = f"{url}/tree/main/{base}"
    else:
        batches = {None: published}
    expected = set()
    with tempfile.TemporaryDirectory(dir=lib.root) as temp:
        stage = Path(temp) / "web"
        for bid, meta in batches.items():
            ids = [sid for sid in meta["ids"] if sid in packets] if bid else list(packets)
            if not ids:
                continue
            batch = {record["bindings"][sid]["file"]: packets[sid] for sid in ids}
            files, _ = _job_files(run, lib.family, "web", bid, batch, {}, [])
            prefix = f"{base}/{bid}" if bid else base
            branch = f"misora/{run}/{bid or 'b01'}"
            prompt = _batch_prompts(run, lib.family, web_slug=slug, web_prefix=prefix,
                                    web_branch=branch)["web"]
            _write_job(stage / prefix, files, prompt)
            expected.update(f"{prefix}/{name}" for name in (*files, "PROMPT.txt"))
            meta.update(web_prefix=prefix, web_branch=branch, web_url=f"{url}/blob/main/{prefix}/PROMPT.txt")
            if not bid:
                meta.update(destination=meta["web_url"], prompt=prompt)
            elif ids != meta["ids"]:
                meta["web_ids"] = ids
        published["web_publish_state"] = "published"
        if not expected or len(worker.encode(published)) > worker.LIMIT:
            raise ValueError("empty or oversized Web dispatch")
        lib.persist(published | {"web_publish_state": "pending"})
        try:
            _publish_web(repo, stage, base, expected, run)
        except BaseException:
            lib.persist(record)
            raise
    return published


def publish_web(lib, run):
    record = lib.current(run)
    if (record.get("via") != "hybrid" or not record.get("active") or not record.get("batches")
            or record.get("exchange")):
        raise ValueError("select an active Hybrid run without Web publication")
    lib.prepare(run)
    packets = {}
    for row in lib.episodes(run):
        if not row["batch"] or row["status"] != "Pending":
            continue
        sid = row["id"]
        binding = record["bindings"][sid]
        packet = worker.encode(worker.read(checked(lib.jobs / run / f"{sid}.packet")))
        if (worker.digest(packet) != binding["packet"] or lib.manifest.get(sid) != record["manifest"][sid]
                or worker.digest(lib.source(sid).read_bytes()) != binding["sha"]):
            raise ValueError(f"{run}/{sid}: packet or source changed")
        packets[sid] = packet
    if packets:
        lib.persist(lib._publish_packets(record, packets))
    else:
        print("No pending Hybrid episodes to publish.")
    lib.handoff(run)
    return 0


def _web_results(lib, run, names, *, blocked=None):
    record = lib.current(run)
    prefix = record["exchange"]
    if not RUN.fullmatch(run) or not re.fullmatch(rf"{_WEB_PREFIX}/{run}/[a-f0-9]{{10}}", prefix):
        raise ValueError("invalid web dispatch for run")
    folders = {}
    for bid, meta in record.get("batches", {}).items():
        if not meta.get("web_prefix"):
            continue  # Already finished when publish-web was requested.
        if meta["web_prefix"] != f"{prefix}/{bid}":
            raise ValueError("web batch prefix mismatch")
        folders[bid] = (meta["web_prefix"], set(meta.get("web_ids", meta["ids"])))
    if not record.get("batches"):
        folders[None] = (prefix, set(names.values()))
    allowed = set()
    by_batch = {bid: [] for bid in folders}
    for name, sid in names.items():
        bid = record["bindings"][sid].get("batch")
        if bid in folders and sid in folders[bid][1]:
            allowed.add((folders[bid][0] + "/results", name))
            by_batch[bid].append(name)

    repo, slug = lib.web(write=False)
    if record.get("web_slug", slug).casefold() != slug.casefold():
        raise ValueError("web repository changed since dispatch")
    main, workers, refs = _fetch_web_refs(repo, run)
    legacy = _web_entries(repo, refs[main], prefix, allowed)
    total_candidates = sum(len(v) for v in by_batch.values())
    with _progress.ProgressBar(total_candidates, f"Reading Web results ({run})") as bar:
        for bid, (folder, _) in folders.items():
            branch = workers + (bid or "b01")
            remote = {}
            if branch in refs:
                remote = _web_entries(repo, refs[branch], folder + "/results", allowed)
            preferred = None
            for name in by_batch[bid]:
                bar.advance(1, detail=name)
                if name not in legacy and name not in remote:
                    continue
                failures = []
                try:
                    new = _web_blob(repo, remote.get(name, ()))
                except (OSError, ValueError) as exc:
                    new = None
                    failures.append(str(exc))
                try:
                    old = _web_blob(repo, legacy.get(name, ()))
                except (OSError, ValueError) as exc:
                    old = None
                    failures.append(str(exc))
                try:
                    if new is None and old is None:
                        raise ValueError(" | ".join(failures) or "missing web result")
                    source = branch if new is not None else main
                    if old is not None and new is not None and not _same_reply(old, new):
                        if preferred is None:
                            preferred = _web_preference(repo, refs[main], refs[branch])
                        source = branch if preferred == refs[branch] else main
                except (OSError, ValueError) as exc:
                    print(name, "web hold", exc)
                    if blocked is not None:
                        blocked[names[name]] = str(exc)
                    continue
                yield name, new if source == branch else old, source
