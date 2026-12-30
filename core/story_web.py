"""Story Web repository validation, publication and pinned reply collection."""
from __future__ import annotations

import ctypes
import os
import re
import secrets
import subprocess
import tempfile
from base64 import b64decode, b64encode
from ctypes import wintypes
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from . import story_progress as _progress
from . import story_worker as worker
from .story_files import assert_no_reparse_in_path
from .story_config import _WEB_REPO_SLUG, _paths_overlap_resolved, checked, _workflow_module
from .story_dispatch import (
    RUN, _batch_prompts, _job_files, _write_job, _reply_name, _same_reply,
)

_WEB_PREFIX = "Misora"
_TOKEN_RE = re.compile(r"[A-Za-z0-9_]{20,300}")
_TOKEN_ENV = ("MISORA_GITHUB_TOKEN", "GITHUB_TOKEN", "GH_TOKEN")
_GIT_SHA_RE = re.compile(r"[a-f0-9]{40}")
SHARD_MAX_EPISODES = 1500
TREE_BATCH_MAX_ENTRIES = 300
_GITHUB_HTTPS_REMOTE = re.compile(
    r"^https?://(?:[^/@\s]+@)?github\.com/([A-Za-z0-9._-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?$",
    re.IGNORECASE,
)
_GITHUB_SSH_REMOTE = re.compile(
    r"^(?:ssh://)?git@github\.com[:/]([A-Za-z0-9._-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?$",
    re.IGNORECASE,
)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _windows_github_credential(target="git:https://github.com"):
    if os.name != "nt":
        return ""

    class _Credential(ctypes.Structure):
        _fields_ = [
            ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
            ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
            ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
            ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", wintypes.DWORD),
            ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
            ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR),
        ]

    try:
        advapi = ctypes.WinDLL("Advapi32", use_last_error=True)
        ptr = ctypes.POINTER(_Credential)()
        advapi.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(type(ptr))]
        advapi.CredReadW.restype = wintypes.BOOL
        advapi.CredFree.argtypes = [ctypes.c_void_p]
        advapi.CredFree.restype = None
        if not advapi.CredReadW(target, 1, 0, ctypes.byref(ptr)):
            return ""
        try:
            blob = ctypes.string_at(ptr.contents.CredentialBlob, ptr.contents.CredentialBlobSize)
            return blob.decode("utf-16le" if b"\x00" in blob else "ascii").rstrip("\x00")
        finally:
            advapi.CredFree(ptr)
    except (OSError, UnicodeError, AttributeError):
        return ""


def _auth_helper_output(cmd, payload=b""):
    env = os.environ.copy()
    for key in (*_TOKEN_ENV, "GIT_ASKPASS", "SSH_ASKPASS", "GH_DEBUG"):
        env.pop(key, None)
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", GH_PROMPT_DISABLED="1")
    try:
        res = subprocess.run(cmd, input=payload, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             env=env, timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return b""
    return res.stdout if res.returncode == 0 else b""


def resolve_github_token() -> str:
    """Resolve a GitHub token automatically (env -> Windows Credential -> git credential -> gh auth)."""
    for key in _TOKEN_ENV:
        token = (os.environ.get(key) or "").strip()
        if _TOKEN_RE.fullmatch(token):
            return token
    token = _windows_github_credential()
    if _TOKEN_RE.fullmatch(token):
        return token
    out = _auth_helper_output(
        ["git", "-c", "core.askPass=", "credential", "fill"],
        b"protocol=https\nhost=github.com\n\n",
    )
    for line in out.splitlines():
        if line.startswith(b"password="):
            cand = line.removeprefix(b"password=").decode("ascii", "replace").strip()
            if _TOKEN_RE.fullmatch(cand):
                return cand
    cand = _auth_helper_output(["gh", "auth", "token", "--hostname", "github.com"]).rstrip(b"\r\n").decode("ascii", "replace")
    if _TOKEN_RE.fullmatch(cand):
        return cand
    raise ValueError(
        "GitHub token unavailable for direct API board. Run 'gh auth login', sign in via Git, "
        "or set MISORA_GITHUB_TOKEN / GITHUB_TOKEN."
    )


class GitHubBoard:
    """Stdlib-only GitHub REST API board client (Mimi-parity sharded publish & collect, zero local clone)."""

    def __init__(self, slug: str, *, token: str | None = None):
        if not _WEB_REPO_SLUG.fullmatch(slug or ""):
            raise ValueError(f"Invalid GitHub board repo slug: {slug!r}")
        self.slug = slug
        self._api = f"https://api.github.com/repos/{slug}"
        self._token = token or resolve_github_token()
        self._http = build_opener(ProxyHandler({}), _NoRedirect())

    def request(self, endpoint: str = "", *, query=None, method: str = "GET", data=None):
        url = self._api + endpoint + ("?" + urlencode(query) if query else "")
        req = Request(url, data=None if data is None else worker.encode(data), method=method)
        req.add_header("Authorization", "Bearer " + self._token)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("Content-Type", "application/json")
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        timeout = 60 if method in ("POST", "PATCH", "PUT") else 20
        try:
            with self._http.open(req, timeout=timeout) as resp:
                raw = resp.read(24 * 1024 * 1024 + 1)
        except HTTPError as exc:
            exc.close()
            raise ValueError(f"GitHub API refused {method} {endpoint} (HTTP {exc.code})") from None
        except (URLError, TimeoutError, OSError) as exc:
            raise ValueError(f"GitHub API unavailable during {method} {endpoint}: {exc}") from None
        if len(raw) > 24 * 1024 * 1024:
            raise ValueError("GitHub API response exceeds limit")
        return worker.decode(raw)

    def head_sha(self, branch: str = "main") -> str:
        sha = self.request(f"/git/ref/heads/{branch}")["object"]["sha"]
        if not isinstance(sha, str) or not _GIT_SHA_RE.fullmatch(sha):
            raise ValueError("Invalid GitHub commit SHA")
        return sha

    def commit_tree_sha(self, commit_sha: str) -> str:
        sha = self.request(f"/git/commits/{commit_sha}")["tree"]["sha"]
        if not isinstance(sha, str) or not _GIT_SHA_RE.fullmatch(sha):
            raise ValueError("Invalid GitHub tree SHA")
        return sha

    def publish_files(self, file_map: dict[str, bytes], *, message: str) -> str:
        """Publish file_map onto main via chunked Git Data API trees (no local clone needed)."""
        if not file_map:
            raise ValueError("No files to publish")
        head = self.head_sha("main")
        base_tree = self.commit_tree_sha(head)
        items = sorted(file_map.items())
        cur_tree = base_tree
        for offset in range(0, len(items), TREE_BATCH_MAX_ENTRIES):
            chunk = items[offset:offset + TREE_BATCH_MAX_ENTRIES]
            tree_entries = []
            for rel_path, raw in chunk:
                blob = self.request("/git/blobs", method="POST", data={
                    "content": b64encode(raw).decode("ascii"),
                    "encoding": "base64",
                })
                tree_entries.append({
                    "path": rel_path,
                    "mode": "100644",
                    "type": "blob",
                    "sha": blob["sha"],
                })
            created = self.request("/git/trees", method="POST", data={
                "base_tree": cur_tree,
                "tree": tree_entries,
            })
            cur_tree = created["sha"]
        commit = self.request("/git/commits", method="POST", data={
            "message": message,
            "tree": cur_tree,
            "parents": [head],
        })
        new_sha = commit["sha"]
        self.request("/git/refs/heads/main", method="PATCH", data={
            "sha": new_sha,
            "force": False,
        })
        return new_sha

    def list_tree_blobs(self, ref_sha: str, prefix: str) -> dict[str, tuple[str, int]]:
        tree_sha = self.commit_tree_sha(ref_sha)
        obj = self.request(f"/git/trees/{tree_sha}", query={"recursive": "1"})
        if obj.get("truncated"):
            raise ValueError("GitHub tree listing truncated; reduce shard size")
        lead = prefix.rstrip("/") + "/"
        out = {}
        for row in obj.get("tree", ()):
            path = row.get("path", "")
            if path.startswith(lead) and row.get("type") == "blob" and row.get("mode") in ("100644", "100755"):
                size = int(row.get("size", 0))
                if 0 < size <= worker.LIMIT:
                    out[path] = (row["sha"], size)
        return out

    def read_blob(self, blob_sha: str, expected_size: int) -> bytes:
        blob = self.request(f"/git/blobs/{blob_sha}")
        if blob.get("encoding") != "base64":
            raise ValueError("Unsupported GitHub blob encoding")
        raw = b64decode("".join(blob["content"].split()), validate=True)
        if len(raw) != expected_size or len(raw) > worker.LIMIT:
            raise ValueError("GitHub blob size mismatch")
        return raw

    def worker_branch_refs(self, run: str) -> dict[str, str]:
        refs = {}
        try:
            rows = self.request(f"/git/matching-refs/heads/misora/{run}/")
        except ValueError:
            return refs
        if isinstance(rows, list):
            for row in rows:
                name = str(row.get("ref", ""))
                tail = name.rsplit("/", 1)[-1]
                sha = (row.get("object") or {}).get("sha", "")
                if re.fullmatch(r"[bw][0-9]{2,}", tail) and _GIT_SHA_RE.fullmatch(sha):
                    refs[tail] = sha
        return refs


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
        if not _git(web_dir, "status", "--porcelain").strip():
            _git(web_dir, "pull", "--ff-only", "origin", "main", timeout=60)


def _publish_web(repo, stage, prefix, expected, run):
    """Build the commit with a private index so a dirty working tree never blocks publish."""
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
    with _progress.Spinner(f"Git pushing Web batch ({run})", timeout=60, auto_tick=True, cancel_hint=True):
        _git(repo, "push", "origin", f"{commit}:refs/heads/main", timeout=60)
    # The remote dispatch is live even if the checkout had local edits.
    try:
        if (_git(repo, "symbolic-ref", "--short", "HEAD").strip() == "main"
                and _git(repo, "rev-parse", "HEAD").strip() == base
                and not _git(repo, "status", "--porcelain").strip()):
            _git(repo, "merge", "--ff-only", "--no-overwrite-ignore", commit, timeout=60)
        else:
            print("Note: Web published directly to origin/main (local checkout left untouched).")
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
        if ref == main or (ref.startswith(workers) and re.fullmatch(r"[bw][0-9]{2,}", ref[len(workers):])):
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
    """Publish verified private packets via local git checkout OR direct GitHub REST API (sharded)."""
    run = record["run"]
    use_api = not lib.paths.web_repo_dir and bool(lib.paths.web_repo)
    if use_api:
        board = GitHubBoard(lib.paths.web_repo)
        repo, slug = None, board.slug
    else:
        board = None
        repo, slug = lib.web()
    base = f"{_WEB_PREFIX}/{run}/{secrets.token_hex(5)}"
    if repo is not None and checked(repo / base).exists():
        raise ValueError("web destination exists")
    url = f"https://github.com/{slug}"
    published = dict(record, exchange=base, web_slug=slug)
    if record.get("segments"):
        targets = {wid: dict(meta) for wid, meta in record["segments"].items()}
        published["segments"] = targets
    elif record.get("batches"):
        targets = {bid: dict(meta) for bid, meta in record["batches"].items()}
        published["batches"] = targets
        if record["via"] == "web":
            published["destination"] = f"{url}/tree/main/{base}"
    else:
        targets = {None: published}

    # Shard large runs (e.g. 6,904 ADV episodes) into SHARD_MAX_EPISODES subtrees for GitHub limits.
    shard_map: dict[str | None, str] = {}
    total_eps = sum(len([s for s in m["ids"] if s in packets]) if k else len(packets)
                    for k, m in targets.items())
    if total_eps > SHARD_MAX_EPISODES and None not in targets:
        cur_shard, cur_count = 1, 0
        for key, meta in targets.items():
            cnt = sum(1 for sid in meta["ids"] if sid in packets)
            if cur_count > 0 and cur_count + cnt > SHARD_MAX_EPISODES:
                cur_shard += 1
                cur_count = 0
            shard_map[key] = f"s{cur_shard:02d}"
            cur_count += cnt

    expected = set()
    api_files: dict[str, bytes] = {}
    with tempfile.TemporaryDirectory(dir=lib.root) as temp:
        stage = Path(temp) / "web"
        for key, meta in targets.items():
            ids = [sid for sid in meta["ids"] if sid in packets] if key else list(packets)
            if not ids:
                continue
            batch = {record["bindings"][sid]["file"]: packets[sid] for sid in ids}
            files, _ = _job_files(run, lib.family, "web", key, batch, {}, [])
            shard = shard_map.get(key)
            prefix = f"{base}/{shard}/{key}" if (key and shard) else (f"{base}/{key}" if key else base)
            branch = f"misora/{run}/{key or 'b01'}"
            prompt = _batch_prompts(
                run, lib.family,
                zip_path=meta.get("zip"),
                web_slug=slug, web_prefix=prefix, web_branch=branch,
                segment_id=key if record.get("segments") else None,
            )["web"]
            if use_api:
                for name, raw in files.items():
                    api_files[f"{prefix}/{name}"] = raw
                api_files[f"{prefix}/PROMPT.txt"] = prompt.encode()
            else:
                _write_job(stage / prefix, files, prompt)
            expected.update(f"{prefix}/{name}" for name in (*files, "PROMPT.txt"))
            meta.update(web_prefix=prefix, web_branch=branch, web_url=f"{url}/blob/main/{prefix}/PROMPT.txt")
            if shard:
                meta["web_shard"] = shard
            if not key:
                meta.update(destination=meta["web_url"], prompt=prompt)
            elif ids != meta["ids"]:
                meta["web_ids"] = ids
        published["web_publish_state"] = "published"
        if not expected or len(worker.encode(published)) > worker.LIMIT:
            raise ValueError("empty or oversized Web dispatch")
        lib.persist(published | {"web_publish_state": "pending"})
        try:
            if use_api:
                with _progress.Spinner(f"GitHub API publishing {len(api_files)} files ({run})",
                                       timeout=180, auto_tick=True, cancel_hint=True):
                    pub_sha = board.publish_files(api_files, message=f"Translate story {run}")
                published["web_pub_sha"] = pub_sha
            else:
                _publish_web(repo, stage, base, expected, run)
        except BaseException:
            lib.persist(record)
            raise
    return published


def publish_web(lib, run):
    record = lib.current(run)
    if (record.get("via") != "hybrid" or not record.get("active")
            or not (record.get("segments") or record.get("batches"))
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
    if record.get("segments"):
        for wid, meta in record["segments"].items():
            if not meta.get("web_prefix"):
                continue
            shard = meta.get("web_shard")
            expected_prefix = f"{prefix}/{shard}/{wid}" if shard else f"{prefix}/{wid}"
            if meta["web_prefix"] != expected_prefix:
                raise ValueError("web segment prefix mismatch")
            folders[wid] = (meta["web_prefix"], set(meta.get("web_ids", meta["ids"])))
        key_field = "segment"
    elif record.get("batches"):
        for bid, meta in record["batches"].items():
            if not meta.get("web_prefix"):
                continue  # Already finished when publish-web was requested.
            shard = meta.get("web_shard")
            expected_prefix = f"{prefix}/{shard}/{bid}" if shard else f"{prefix}/{bid}"
            if meta["web_prefix"] != expected_prefix:
                raise ValueError("web batch prefix mismatch")
            folders[bid] = (meta["web_prefix"], set(meta.get("web_ids", meta["ids"])))
        key_field = "batch"
    else:
        folders[None] = (prefix, set(names.values()))
        key_field = None
    allowed = set()
    by_unit = {unit: [] for unit in folders}
    for name, sid in names.items():
        unit = record["bindings"][sid].get(key_field) if key_field else None
        if unit in folders and sid in folders[unit][1]:
            allowed.add((folders[unit][0] + "/results", name))
            by_unit[unit].append(name)

    use_api = not lib.paths.web_repo_dir and bool(lib.paths.web_repo or record.get("web_slug"))
    if use_api:
        slug = lib.paths.web_repo or record.get("web_slug")
        if record.get("web_slug", slug).casefold() != slug.casefold():
            raise ValueError("web repository changed since dispatch")
        board = GitHubBoard(slug)
        main_sha = board.head_sha("main")
        main_blobs = board.list_tree_blobs(main_sha, prefix)
        branch_refs = board.worker_branch_refs(run)
        total_candidates = sum(len(v) for v in by_unit.values())
        with _progress.ProgressBar(total_candidates, f"Reading GitHub API results ({run})") as bar:
            for unit, (folder, _) in folders.items():
                br_key = unit or "b01"
                br_blobs = (board.list_tree_blobs(branch_refs[br_key], folder + "/results")
                            if br_key in branch_refs else {})
                for name in by_unit[unit]:
                    bar.advance(1, detail=name)
                    res_dir = folder + "/results"
                    stem = name[:-5] if name.endswith(".json") else name
                    cand_paths = (f"{res_dir}/{stem}.txt", f"{res_dir}/{stem}.json")
                    found = []
                    source = "main"
                    for bmap, src in ((br_blobs, f"misora/{run}/{br_key}"), (main_blobs, "main")):
                        hits = [(p, bmap[p]) for p in cand_paths if p in bmap]
                        if hits:
                            found = hits
                            source = src
                            break
                    if not found:
                        continue
                    try:
                        data = None
                        for _p, (bsha, bsize) in found:
                            raw = board.read_blob(bsha, bsize)
                            if data is None:
                                worker.decode_episode_reply(raw)
                                data = raw
                            elif not _same_reply(data, raw):
                                raise ValueError("conflicting .txt and .json replies")
                    except (OSError, ValueError) as exc:
                        print(name, "web hold", exc)
                        if blocked is not None:
                            blocked[names[name]] = str(exc)
                        continue
                    yield name, data, source
        return

    repo, slug = lib.web(write=False)
    if record.get("web_slug", slug).casefold() != slug.casefold():
        raise ValueError("web repository changed since dispatch")
    main, workers, refs = _fetch_web_refs(repo, run)
    legacy = _web_entries(repo, refs[main], prefix, allowed)
    total_candidates = sum(len(v) for v in by_unit.values())
    with _progress.ProgressBar(total_candidates, f"Reading Web results ({run})") as bar:
        for unit, (folder, _) in folders.items():
            branch = workers + (unit or "b01")
            remote = {}
            if branch in refs:
                remote = _web_entries(repo, refs[branch], folder + "/results", allowed)
            preferred = None
            for name in by_unit[unit]:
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
