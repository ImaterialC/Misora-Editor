"""Story Web repository validation, Git-First publication, API fallback and pinned reply collection."""
from __future__ import annotations

import ctypes
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import time
from base64 import b64decode, b64encode
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from . import story_progress as _progress
from . import story_worker as worker
from .story_config import _WEB_REPO_SLUG, _paths_overlap_resolved, checked, _workflow_module
from .story_dispatch import (
    RUN, _batch_prompts, _job_files, _write_job, _reply_name, _same_reply, render_agents_md,
)
from .story_files import assert_no_reparse_in_path, ensure_safe_directory, write_bytes_atomic

_WEB_PREFIX = "Misora"
_TOKEN_RE = re.compile(r"[A-Za-z0-9_]{20,300}")
_TOKEN_ENV = ("MISORA_GITHUB_TOKEN", "GITHUB_TOKEN", "GH_TOKEN")
_GIT_SHA_RE = re.compile(r"[a-f0-9]{40}")
SHARD_MAX_EPISODES = 1500
SHARD_MAX_FILES = 2500
TREE_BATCH_MAX_ENTRIES = 300
TREE_BATCH_MAX_BYTES = 4 * 1024 * 1024
_GITHUB_HTTPS_REMOTE = re.compile(
    r"^https?://(?:[^/@\s]+@)?github\.com/([A-Za-z0-9._-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?$",
    re.IGNORECASE,
)
_GITHUB_SSH_REMOTE = re.compile(
    r"^(?:ssh://)?git@github\.com[:/]([A-Za-z0-9._-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?$",
    re.IGNORECASE,
)
_AUTH_REDACT_RE = re.compile(r"(?:://[^/\s@]+@|AUTHORIZATION:\s*[^\r\n\"']+|gh[pousr]_[A-Za-z0-9_]+)", re.IGNORECASE)


class _GitHubAPIError(ValueError):
    def __init__(self, message: str, *, status: int | None = None, retry_after: float | None = None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _redact_auth(text: str) -> str:
    return _AUTH_REDACT_RE.sub("<redacted>", text or "")


def has_git_cli() -> bool:
    """Return True when the git executable is available on PATH."""
    return bool(shutil.which("git"))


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


def _env_github_token() -> str:
    for key in _TOKEN_ENV:
        token = (os.environ.get(key) or "").strip()
        if _TOKEN_RE.fullmatch(token):
            return token
    return ""


def resolve_github_token() -> str:
    """Resolve a GitHub token automatically (env -> Windows Credential -> git credential -> gh auth)."""
    token = _env_github_token()
    if token:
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


def probe_github_auth(slug: str | None) -> tuple[bool, str]:
    """Fast local (zero-network) probe of GitHub board transport readiness for Main Menu badges."""
    if not slug:
        return False, "unset"
    if not _WEB_REPO_SLUG.fullmatch(slug.strip()):
        return False, "invalid slug"
    if has_git_cli():
        return True, "Git push"
    try:
        resolve_github_token()
        return True, "API fallback"
    except ValueError:
        return False, "API · NO TOKEN"


def detect_git_remote_slug(directory: Path | None) -> str | None:
    """Return GitHub owner/repo if ``directory`` sits inside a Git repo with a GitHub origin."""
    if not directory or not has_git_cli():
        return None
    try:
        if not Path(directory).exists():
            return None
        proc = subprocess.run(
            ["git", "-C", str(directory), "remote", "get-url", "origin"],
            check=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=5,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
        if proc.returncode != 0:
            return None
        return _infer_web_repo(proc.stdout.decode("utf-8", "replace").strip())
    except (OSError, subprocess.SubprocessError):
        return None


def _git_extra_auth_args() -> list[str]:
    """If an explicit env token is configured, pass it cleanly via one-shot HTTP header (never saved)."""
    token = _env_github_token()
    if not token:
        return []
    basic = b64encode(f"x-access-token:{token}".encode("ascii")).decode("ascii")
    return ["-c", f"http.extraheader=AUTHORIZATION: basic {basic}"]


def preflight_git_board(slug: str, *, remote_url: str | None = None, timeout: int = 15) -> tuple[bool, str]:
    """Fast 1-second connectivity & credential check via ``git ls-remote`` BEFORE extraction."""
    if not _WEB_REPO_SLUG.fullmatch(slug or ""):
        return False, f"Invalid GitHub board repo slug: {slug!r} (expected owner/repo)"
    if not has_git_cli():
        return False, "git CLI not found on PATH"
    url = remote_url or f"https://github.com/{slug}.git"
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    cmd = ["git", *_git_extra_auth_args(), "ls-remote", "--heads", url, "main"]
    try:
        proc = subprocess.run(
            cmd, check=False, stdin=subprocess.DEVNULL, capture_output=True,
            timeout=timeout, env=env,
        )
    except subprocess.TimeoutExpired:
        return False, f"Git preflight timed out after {timeout}s for {slug}"
    except OSError as exc:
        return False, f"Git preflight failed: {exc}"
    if proc.returncode != 0:
        detail = _redact_auth((proc.stderr or proc.stdout).decode("utf-8", "replace").strip())
        first_line = detail.splitlines()[0][:180] if detail else f"exit code {proc.returncode}"
        return False, (
            f"Cannot access GitHub board {slug}: {first_line}. "
            "Verify the repository exists and sign in via Git / 'gh auth login'."
        )
    out = proc.stdout.decode("utf-8", "replace").strip()
    if out:
        sha = out.split()[0][:10]
        return True, f"connected (main @ {sha})"
    return True, "connected (empty repository — will initialize main)"


def _managed_cache_dir(state_dir: Path, slug: str) -> Path:
    safe_name = slug.replace("/", "__")
    if not re.fullmatch(r"[A-Za-z0-9._-]+__[A-Za-z0-9._-]+", safe_name):
        raise ValueError(f"Invalid GitHub board repo slug: {slug!r}")
    return checked(ensure_safe_directory(checked(state_dir / "web_cache")) / f"{safe_name}.git")


def _managed_remote_url(slug: str) -> str:
    return f"https://github.com/{slug}.git"


def _ensure_managed_bare_repo(cache_dir: Path, remote_url: str) -> Path:
    """Create or reuse an internal bare Git cache under ``work_dir/.local/web_cache/``."""
    if not (cache_dir / "HEAD").is_file():
        ensure_safe_directory(cache_dir.parent)
        if cache_dir.exists():
            shutil.rmtree(cache_dir, ignore_errors=True)
        cache_dir.mkdir(parents=True, exist_ok=True)
        _git_process(cache_dir, "init", "--bare", "--initial-branch=main", timeout=30)
        _git_process(cache_dir, "remote", "add", "origin", remote_url, timeout=15)
        _git_process(cache_dir, "config", "core.autocrlf", "false", timeout=15)
        _git_process(cache_dir, "config", "gc.auto", "0", timeout=15)
    else:
        cur = _git(cache_dir, "remote", "get-url", "origin", timeout=15).strip()
        if cur != remote_url:
            _git_process(cache_dir, "remote", "set-url", "origin", remote_url, timeout=15)
    return cache_dir


def _git_push_with_progress(
    repo: Path,
    refspec: str,
    *,
    label: str,
    extra_args: list[str] | None = None,
    timeout: int = 300,
    expected_head_sha: str | None = None,
) -> subprocess.CompletedProcess:
    """Run ``git push --progress`` streaming Git's live object/MB progress onto stderr."""
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    lease = [f"--force-with-lease=refs/heads/main:{expected_head_sha}"] if expected_head_sha else []
    cmd = ["git", *(extra_args or ()), "-C", str(repo), "push", "--progress", *lease, "origin", refspec]
    captured: list[str] = []
    with _progress.Spinner(label, auto_tick=True, cancel_hint=True) as sp:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        deadline = time.monotonic() + timeout
        try:
            assert proc.stderr is not None
            buf = bytearray()
            while True:
                if time.monotonic() > deadline:
                    proc.kill()
                    raise ValueError(f"git push timed out after {timeout}s")
                chunk = proc.stderr.read(256)
                if not chunk:
                    break
                buf.extend(chunk)
                while b"\r" in buf or b"\n" in buf:
                    r_idx = buf.find(b"\r")
                    n_idx = buf.find(b"\n")
                    cut = min(i for i in (r_idx, n_idx) if i >= 0)
                    line = _redact_auth(bytes(buf[:cut]).decode("utf-8", "replace").strip())
                    del buf[:cut + 1]
                    if line:
                        captured.append(line)
                        sp.tick(line[:72])
            if buf:
                tail = _redact_auth(bytes(buf).decode("utf-8", "replace").strip())
                if tail:
                    captured.append(tail)
            out_bytes = proc.stdout.read() if proc.stdout else b""
            rc = proc.wait(timeout=15)
        except BaseException:
            try:
                proc.kill()
                proc.wait(timeout=5)
            except OSError:
                pass
            raise
    return subprocess.CompletedProcess(cmd, rc, out_bytes, "\n".join(captured).encode("utf-8"))


def _publish_managed_git(
    cache_dir: Path,
    slug: str,
    stage: Path,
    prefix: str,
    expected: set[str],
    run: str,
    *,
    remote_url: str | None = None,
) -> str:
    """Publish staged tree onto ``origin/main`` via managed bare Git cache (zero REST API calls)."""
    url = remote_url or _managed_remote_url(slug)
    _ensure_managed_bare_repo(cache_dir, url)
    auth_args = _git_extra_auth_args()
    file_count = len(expected)
    last_err = ""

    for attempt in range(1, 4):
        stage_prog = _progress.StageProgress(4)
        with stage_prog.spin(f"Git fetching {slug} main (attempt {attempt}/3)", auto_tick=True, cancel_hint=True):
            # Shallow treeless fetch keeps bandwidth tiny even on huge board repos.
            fetch_proc = _git_process(
                cache_dir, *auth_args, "fetch", "--no-tags", "--depth=1",
                "origin", "+refs/heads/main:refs/remotes/origin/main",
                timeout=120, allowed=(0, 1, 128),
            )
            base = ""
            if fetch_proc.returncode == 0:
                rev = _git_process(cache_dir, "rev-parse", "--verify", "refs/remotes/origin/main",
                                   timeout=15, allowed=(0, 128))
                if rev.returncode == 0:
                    base = rev.stdout.decode("utf-8", "replace").strip()
            else:
                detail = _redact_auth((fetch_proc.stderr or fetch_proc.stdout).decode("utf-8", "replace").strip())
                if "couldn't find remote ref" not in detail.lower():
                    raise ValueError(f"git fetch failed for {slug}: {detail}")

        index_file = stage.parent / f"index.{attempt}"
        if index_file.exists():
            index_file.unlink(missing_ok=True)

        def staged(*args):
            return _git_process(
                stage, f"--git-dir={cache_dir}", f"--work-tree={stage}", *args,
                index=index_file, timeout=180,
            ).stdout.decode("utf-8", "replace").strip()

        with stage_prog.spin(f"Git staging {file_count:,} files into compressed pack", auto_tick=True, cancel_hint=True):
            if base:
                staged("read-tree", base)
            staged("add", "--", prefix)
            if base:
                actual_paths = set(staged("diff", "--cached", "--name-only", base).splitlines())
            else:
                actual_paths = set(staged("ls-files", "--cached").splitlines())
            if actual_paths != expected:
                raise ValueError("unexpected staged paths in managed Git publish")

        with stage_prog.spin(f"Git committing {run}", auto_tick=True, cancel_hint=True):
            tree_sha = staged("write-tree")
            commit_args = ["commit-tree", tree_sha]
            if base:
                commit_args.extend(["-p", base])
            commit_args.extend(["-m", "Translate story " + run])
            # Ensure author/committer identity exists even on fresh Windows installs.
            commit = _git_process(
                stage,
                "-c", "user.name=Misora Story",
                "-c", "user.email=misora-story@local.invalid",
                f"--git-dir={cache_dir}", f"--work-tree={stage}",
                *commit_args, index=index_file, timeout=60,
            ).stdout.decode("utf-8", "replace").strip()

        push_res = _git_push_with_progress(
            cache_dir,
            f"{commit}:refs/heads/main",
            label=f"[4/4] Git pushing {file_count:,} files to {slug}",
            extra_args=auth_args,
            timeout=300,
        )
        if push_res.returncode == 0:
            return commit
        detail = _redact_auth((push_res.stderr or push_res.stdout).decode("utf-8", "replace").strip())
        last_err = detail or f"exit code {push_res.returncode}"
        lower = last_err.lower()
        if any(tok in lower for tok in ("non-fast-forward", "fetch first", "[rejected]", "cannot lock ref")):
            if attempt < 3:
                continue
        raise ValueError(f"git push failed for {slug}: {last_err}")

    raise ValueError(f"git push failed after 3 attempts due to concurrent main updates: {last_err}")


class GitHubBoard:
    """Stdlib-only GitHub REST API board fallback (inline tree batching, zero per-file /git/blobs)."""

    def __init__(self, slug: str, *, token: str | None = None):
        if not _WEB_REPO_SLUG.fullmatch(slug or ""):
            raise ValueError(f"Invalid GitHub board repo slug: {slug!r}")
        self.slug = slug
        self._api = f"https://api.github.com/repos/{slug}"
        self._token = token or resolve_github_token()
        self._http = build_opener(ProxyHandler({}), _NoRedirect())

    def request(self, endpoint: str = "", *, query=None, method: str = "GET", data=None):
        url = self._api + endpoint + ("?" + urlencode(query) if query else "")
        if endpoint == "/graphql":
            url = "https://api.github.com/graphql"
        payload = None if data is None else worker.encode(data)
        timeout = 60 if method in ("POST", "PATCH", "PUT") else 20
        for attempt in range(2 if endpoint == "/graphql" else 0, 3):
            req = Request(url, data=payload, method=method)
            req.add_header("Authorization", "Bearer " + self._token)
            req.add_header("Accept", "application/vnd.github+json")
            req.add_header("Content-Type", "application/json")
            req.add_header("X-GitHub-Api-Version", "2022-11-28")
            try:
                with self._http.open(req, timeout=timeout) as resp:
                    raw = resp.read(24 * 1024 * 1024 + 1)
                if len(raw) > 24 * 1024 * 1024:
                    raise _GitHubAPIError("GitHub API response exceeds limit")
                return worker.decode(raw)
            except HTTPError as exc:
                status = exc.code
                retry_hdr = exc.headers.get("Retry-After") if exc.headers else None
                rem_hdr = exc.headers.get("X-RateLimit-Remaining") if exc.headers else None
                try:
                    err_body = exc.read(4096).decode("utf-8", "replace")
                except OSError:
                    err_body = ""
                finally:
                    exc.close()
                msg_detail = ""
                try:
                    parsed = json.loads(err_body)
                    if isinstance(parsed, dict) and parsed.get("message"):
                        msg_detail = _redact_auth(str(parsed["message"]))[:200]
                except ValueError:
                    pass
                retry_after = float(retry_hdr) if retry_hdr and retry_hdr.isdigit() else None
                if status in (502, 503, 504) and attempt < 2:
                    time.sleep(1.0 * (attempt + 1))
                    continue
                if status == 429 and retry_after is not None and retry_after <= 15 and attempt < 1:
                    time.sleep(retry_after)
                    continue
                extra = []
                if msg_detail:
                    extra.append(msg_detail)
                if rem_hdr is not None:
                    extra.append(f"rate_remaining={rem_hdr}")
                if retry_after is not None:
                    extra.append(f"retry_after={int(retry_after)}s")
                suffix = f" — {'; '.join(extra)}" if extra else ""
                raise _GitHubAPIError(
                    f"GitHub API refused {method} {endpoint} (HTTP {status}){suffix}",
                    status=status,
                    retry_after=retry_after,
                ) from None
            except (URLError, TimeoutError, OSError) as exc:
                if attempt < 2:
                    time.sleep(1.0 * (attempt + 1))
                    continue
                raise _GitHubAPIError(
                    f"GitHub API unavailable during {method} {endpoint}: {_redact_auth(str(exc))}"
                ) from None
        raise _GitHubAPIError(f"GitHub API failed after retries for {method} {endpoint}")

    def verify_access(self) -> dict:
        repo = self.request("")
        if repo.get("archived"):
            raise ValueError(f"GitHub board repository {self.slug} is archived (read-only)")
        if repo.get("default_branch") not in (None, "main"):
            raise ValueError(
                f"GitHub board repository {self.slug} default branch is {repo.get('default_branch')!r}, expected 'main'"
            )
        perms = repo.get("permissions")
        if isinstance(perms, dict) and perms.get("push") is False:
            raise ValueError(f"GitHub token lacks push permission on {self.slug}")
        return repo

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

    def _create_tree_chunks(self, base_tree: str, items: list[tuple[str, bytes]], *, on_progress=None) -> str:
        cur_tree = base_tree
        entries: list[dict] = []
        chunk_bytes = 0
        done_files = 0
        total_files = len(items)

        def _flush():
            nonlocal cur_tree, entries, chunk_bytes, done_files
            if not entries:
                return
            created = self.request("/git/trees", method="POST", data={
                "base_tree": cur_tree,
                "tree": entries,
            })
            cur_tree = created["sha"]
            done_files += len(entries)
            entries, chunk_bytes = [], 0
            if on_progress is not None:
                on_progress(done_files, total_files)

        for rel_path, raw in items:
            try:
                text = raw.decode("utf-8")
                entry = {"path": rel_path, "mode": "100644", "type": "blob", "content": text}
                entry_size = len(worker.encode(entry))
                if entry_size > TREE_BATCH_MAX_BYTES:
                    raise UnicodeError("oversized inline entry")
            except UnicodeError:
                blob = self.request("/git/blobs", method="POST", data={
                    "content": b64encode(raw).decode("ascii"),
                    "encoding": "base64",
                })
                entry = {"path": rel_path, "mode": "100644", "type": "blob", "sha": blob["sha"]}
                entry_size = len(worker.encode(entry))
            if entries and (len(entries) >= TREE_BATCH_MAX_ENTRIES or chunk_bytes + entry_size > TREE_BATCH_MAX_BYTES):
                _flush()
            entries.append(entry)
            chunk_bytes += entry_size
        _flush()
        return cur_tree

    def publish_files(self, file_map: dict[str, bytes], *, message: str, on_progress=None) -> str:
        """Publish file_map onto main via inline-content Git Trees API (zero per-file /git/blobs)."""
        if not file_map:
            raise ValueError("No files to publish")
        items = sorted(file_map.items())
        for attempt in range(3):
            head = self.head_sha("main")
            base_tree = self.commit_tree_sha(head)
            cur_tree = self._create_tree_chunks(base_tree, items, on_progress=on_progress)
            commit = self.request("/git/commits", method="POST", data={
                "message": message,
                "tree": cur_tree,
                "parents": [head],
            })
            new_sha = commit["sha"]
            try:
                self.request("/git/refs/heads/main", method="PATCH", data={
                    "sha": new_sha,
                    "force": False,
                })
                return new_sha
            except _GitHubAPIError as exc:
                if exc.status in (409, 422) and attempt < 2:
                    continue
                raise
        raise ValueError("GitHub API ref update failed after 3 attempts due to concurrent head changes")

    def _tree_rows(self, tree_sha: str, *, recursive: bool = False) -> tuple[list[dict], bool]:
        obj = self.request(f"/git/trees/{tree_sha}", query={"recursive": "1"} if recursive else None)
        return list(obj.get("tree", ())), bool(obj.get("truncated"))

    def _resolve_subtree(self, root_tree_sha: str, parts: list[str]) -> str | None:
        cur_sha = root_tree_sha
        for part in parts:
            rows, _ = self._tree_rows(cur_sha, recursive=False)
            match = next((r for r in rows if r.get("path") == part and r.get("type") == "tree"), None)
            if match is None:
                return None
            cur_sha = match["sha"]
        return cur_sha

    def _walk_subtree_blobs(self, tree_sha: str, lead: str, out: dict[str, tuple[str, int]], *, depth: int = 0) -> None:
        if depth > 6:
            return
        rows, truncated = self._tree_rows(tree_sha, recursive=True)
        if not truncated:
            for row in rows:
                rel = row.get("path", "")
                if row.get("type") == "blob" and row.get("mode") in ("100644", "100755"):
                    size = int(row.get("size", 0))
                    if 0 < size <= worker.LIMIT:
                        out[f"{lead}{rel}"] = (row["sha"], size)
            return
        # Subtree itself truncated -> descend non-recursively one level at a time.
        direct_rows, _ = self._tree_rows(tree_sha, recursive=False)
        for row in direct_rows:
            name = row.get("path", "")
            if row.get("type") == "tree":
                self._walk_subtree_blobs(row["sha"], f"{lead}{name}/", out, depth=depth + 1)
            elif row.get("type") == "blob" and row.get("mode") in ("100644", "100755"):
                size = int(row.get("size", 0))
                if 0 < size <= worker.LIMIT:
                    out[f"{lead}{name}"] = (row["sha"], size)

    def misora_run_trees(self, head: str) -> dict[str, str]:
        rows, truncated = self._tree_rows(self.commit_tree_sha(head))
        if truncated:
            raise ValueError("Incomplete GitHub root tree")
        folder = next((r for r in rows if r["path"] == _WEB_PREFIX and r["type"] == "tree"), None)
        if not folder:
            return {}
        rows, truncated = self._tree_rows(folder["sha"])
        if truncated:
            raise ValueError("Incomplete GitHub run tree")
        trees = {r["path"]: r["sha"] for r in rows if r["type"] == "tree" and RUN.fullmatch(r["path"])}
        if any(not _GIT_SHA_RE.fullmatch(sha) for sha in trees.values()):
            raise ValueError("Invalid GitHub run tree")
        return trees

    def list_misora_runs(self, ref_sha: str | None = None) -> tuple[str, ...]:
        return tuple(sorted(self.misora_run_trees(ref_sha or self.head_sha())))

    def delete_misora_runs(self, run_ids: tuple[str, ...], *, message: str,
                           expected_head_sha: str | None = None) -> tuple[str | None, tuple[str, ...]]:
        # REST PATCH force=false only enforces fast-forward. A rewind can still
        # satisfy it, so use GitHub's conditional commit for the final write.
        head = self.head_sha()
        if expected_head_sha is not None and head != expected_head_sha:
            raise ValueError("Remote main changed. Preview again.")
        trees = self.misora_run_trees(head)
        targets = tuple(sorted(set(run_ids) & trees.keys()))
        if expected_head_sha is not None and set(targets) != set(run_ids):
            raise ValueError("Remote run selection changed")
        if not targets:
            return None, ()
        deletes = []
        for run in targets:
            rows, truncated = self._tree_rows(trees[run], recursive=True)
            if truncated or not rows:
                raise ValueError("Cannot enumerate complete remote run")
            for row in rows:
                if row["type"] == "tree":
                    continue
                rel = row["path"]
                if (row["type"] != "blob" or "\\" in rel
                        or any(part in ("", ".", "..") for part in rel.split("/"))):
                    raise ValueError("Unsafe remote run entry")
                deletes.append({"path": f"{_WEB_PREFIX}/{run}/{rel}"})
        result = self.request("/graphql", method="POST", data={
            "query": ("mutation($input:CreateCommitOnBranchInput!){"
                      "createCommitOnBranch(input:$input){commit{oid}}}"),
            "variables": {"input": {
                "branch": {"repositoryNameWithOwner": self.slug, "refName": "main"},
                "expectedHeadOid": head, "message": {"headline": message},
                "fileChanges": {"deletions": deletes},
            }},
        })
        if result.get("errors"):
            raise ValueError("GitHub refused conditional reset. Preview again.")
        try:
            commit = result["data"]["createCommitOnBranch"]["commit"]["oid"]
            if not _GIT_SHA_RE.fullmatch(commit):
                raise ValueError("Invalid GitHub reset commit")
        except (KeyError, TypeError) as exc:
            raise ValueError("Unconfirmed GitHub reset. Preview again.") from exc
        return commit, targets

    def list_tree_blobs(self, ref_sha: str, prefix: str) -> dict[str, tuple[str, int]]:
        """Walk only the targeted subtree under ``prefix`` — never calls root ``?recursive=1``."""
        root_tree_sha = self.commit_tree_sha(ref_sha)
        parts = [p for p in prefix.strip("/").split("/") if p]
        lead = "/".join(parts) + "/" if parts else ""
        sub_sha = self._resolve_subtree(root_tree_sha, parts) if parts else root_tree_sha
        if sub_sha is None:
            # Compatibility fallback for mocked unit tests returning full root-prefixed rows directly.
            rows, truncated = self._tree_rows(root_tree_sha, recursive=True)
            if truncated:
                return {}
            out: dict[str, tuple[str, int]] = {}
            for row in rows:
                path = row.get("path", "")
                if path.startswith(lead) and row.get("type") == "blob" and row.get("mode") in ("100644", "100755"):
                    size = int(row.get("size", 0))
                    if 0 < size <= worker.LIMIT:
                        out[path] = (row["sha"], size)
            return out
        out = {}
        self._walk_subtree_blobs(sub_sha, lead, out)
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
    env["GCM_INTERACTIVE"] = "never"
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
        raise ValueError(f"git {' '.join(_redact_auth(a) for a in git_args)} timed out after {timeout}s") from exc
    if proc.returncode not in allowed:
        detail = _redact_auth((proc.stderr or proc.stdout).decode("utf-8", "replace").strip()) or f"exit code {proc.returncode}"
        raise ValueError(f"git {' '.join(_redact_auth(a) for a in git_args)} failed: {detail}")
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
    with _progress.Spinner("Git syncing Web exchange repo", auto_tick=True, cancel_hint=True):
        _git(web_dir, "fetch", "origin", "main", timeout=120)
        if not _git(web_dir, "status", "--porcelain").strip():
            _git(web_dir, "pull", "--ff-only", "origin", "main", timeout=120)


def _publish_web(repo, stage, prefix, expected, run):
    """Build the commit with a private index so a dirty working tree never blocks publish."""
    _git = _workflow_module()._git
    base = _git(repo, "rev-parse", "origin/main").strip()
    git_dir = _git(repo, "rev-parse", "--absolute-git-dir").strip()

    def staged(*args):
        return _git_process(stage, f"--git-dir={git_dir}", f"--work-tree={stage}", *args,
                            index=stage.parent / "index", timeout=180).stdout.decode("utf-8").strip()

    staged("read-tree", base)
    staged("add", "--", prefix)
    if set(staged("diff", "--cached", "--name-only", base).splitlines()) != expected:
        raise ValueError("unexpected staged paths")
    commit = staged("commit-tree", staged("write-tree"), "-p", base, "-m", "Translate story " + run)
    with _progress.Spinner(f"Git pushing Web batch ({run})", auto_tick=True, cancel_hint=True):
        _git(repo, "push", "origin", f"{commit}:refs/heads/main", timeout=300)
    try:
        if (_git(repo, "symbolic-ref", "--short", "HEAD").strip() == "main"
                and _git(repo, "rev-parse", "HEAD").strip() == base
                and not _git(repo, "status", "--porcelain").strip()):
            _git(repo, "merge", "--ff-only", "--no-overwrite-ignore", commit, timeout=60)
        else:
            print("Note: Web published directly to origin/main (local checkout left untouched).")
    except (OSError, ValueError) as exc:
        print("Warning: Web published. Local fast-forward failed:", exc)
    return commit


def _fetch_web_refs(repo, run, *, auth_args: list[str] | None = None):
    """Fetch only this run and main. Pin object IDs throughout inspection and reads."""
    _git = _workflow_module()._git
    main = "refs/remotes/origin/main"
    workers = f"refs/remotes/origin/misora/{run}/"
    extra = list(auth_args or ())
    with _progress.Spinner(f"Git fetching Web results ({run})", auto_tick=True, cancel_hint=True):
        if extra:
            _git_process(
                repo, *extra, "fetch", "--atomic", "--no-write-fetch-head", "--no-recurse-submodules",
                "--no-tags", "--no-prune-tags", "--prune", "--refmap=", "origin",
                f"+refs/heads/main:{main}", f"+refs/heads/misora/{run}/*:{workers}*", timeout=120,
            )
        else:
            _git(repo, "fetch", "--atomic", "--no-write-fetch-head", "--no-recurse-submodules",
                 "--no-tags", "--no-prune-tags", "--prune", "--refmap=", "origin",
                 f"+refs/heads/main:{main}", f"+refs/heads/misora/{run}/*:{workers}*", timeout=120)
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
    tree = _git_bytes(repo, "ls-tree", "-r", "-l", "-z", oid, "--", prefix, timeout=60)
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
        data = _git_bytes(repo, "show", spec, timeout=60)
        if len(data) != size:
            raise ValueError("web result size mismatch")
        if result is None:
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


def _select_transport(lib, record=None) -> tuple[str, str]:
    """Choose Web transport: explicit local checkout -> Managed Bare Git (default) -> REST API fallback."""
    if lib.paths.web_repo_dir:
        return "local_git", lib.paths.web_repo or ""
    slug = lib.paths.web_repo or (record or {}).get("web_slug")
    if not slug:
        raise ValueError("Configure GitHub board repo (owner/repo) in 5. Settings first.")
    if has_git_cli():
        return "managed_git", slug
    return "api", slug


def repair_board(lib):
    transport, slug = _select_transport(lib)
    if transport == "local_git":
        _, slug = lib.web(write=False)
    return slug


def repair_publication(lib, run, slug):
    """Read one pinned remote run. Return paths relative to its run directory."""
    transport, configured = _select_transport(lib)
    if transport == "local_git":
        repo, configured = lib.web(write=False)
    if not RUN.fullmatch(run) or configured.casefold() != slug.casefold():
        raise ValueError("Web board or repair run changed")
    blobs = {}
    if transport == "api":
        board = GitHubBoard(slug)
        head = board.head_sha()
        tree = board.misora_run_trees(head).get(run)
        if tree is None:
            # Unlike best-effort result collection, an unreadable ref list must
            # never be taken as evidence that a job was not published.
            if board.request(f"/git/matching-refs/heads/misora/{run}/") != []:
                raise ValueError("Worker refs exist without a Web assignment")
            return head, None
        rows, truncated = board._tree_rows(tree, recursive=True)
        if truncated or not rows:
            raise ValueError("Incomplete Web assignment tree")
        for row in rows:
            if row["type"] == "tree":
                continue
            if row["type"] != "blob" or row["mode"] not in ("100644", "100755"):
                raise ValueError("Unsafe Web assignment entry")
            blobs[row["path"]] = row["sha"]
        return head, blobs

    auth = None
    if transport == "managed_git":
        repo = _managed_cache_dir(lib.state, slug)
        _ensure_managed_bare_repo(repo, _managed_remote_url(slug))
        auth = _git_extra_auth_args()
    main, workers, refs = _fetch_web_refs(repo, run, auth_args=auth)
    head = refs[main]
    root = f"{_WEB_PREFIX}/{run}"
    listing = _git_bytes(repo, "ls-tree", "-r", "-z", head, "--", root, timeout=60)
    if not listing:
        if any(ref.startswith(workers) for ref in refs):
            raise ValueError("Worker refs exist without a Web assignment")
        return head, None
    for entry in listing.rstrip(b"\0").split(b"\0"):
        meta, path = entry.decode().split("\t", 1)
        mode, kind, oid = meta.split()
        if kind != "blob" or mode not in ("100644", "100755") or not path.startswith(root + "/"):
            raise ValueError("Unsafe Web assignment entry")
        blobs[path[len(root) + 1:]] = oid
    return head, blobs


def _plan_web_shards(targets: dict, packets: dict) -> dict[str | None, str]:
    """Assign shard folders s01..sK when a run exceeds SHARD_MAX_EPISODES or SHARD_MAX_FILES."""
    shard_map: dict[str | None, str] = {}
    if None in targets:
        return shard_map
    total_eps = sum(sum(1 for sid in m["ids"] if sid in packets) for m in targets.values())
    total_files = total_eps + len(targets)  # packets + ASSIGNMENT.json per unit
    if total_eps <= SHARD_MAX_EPISODES and total_files <= SHARD_MAX_FILES:
        return shard_map
    cur_shard, cur_eps, cur_files = 1, 0, 0
    for key, meta in targets.items():
        cnt = sum(1 for sid in meta["ids"] if sid in packets)
        unit_files = cnt + 1
        if cur_eps > 0 and (cur_eps + cnt > SHARD_MAX_EPISODES or cur_files + unit_files > SHARD_MAX_FILES):
            cur_shard += 1
            cur_eps, cur_files = 0, 0
        shard_map[key] = f"s{cur_shard:02d}"
        cur_eps += cnt
        cur_files += unit_files
    return shard_map


def _publish_packets(lib, record, packets, *, remote_url_override: str | None = None):
    """Publish verified private packets via local Git, Managed Bare Git (default), or inline-tree API."""
    run = record["run"]
    transport, slug_hint = _select_transport(lib, record)
    board = None
    repo = None
    if transport == "local_git":
        repo, slug = lib.web()
    elif transport == "managed_git":
        slug = slug_hint
    else:
        board = GitHubBoard(slug_hint)
        slug = board.slug

    if (record.get("web_publish_state") == "publishing"
            and record["web_slug"].casefold() != slug.casefold()):
        raise ValueError("Web board changed after reservation")

    # Reuse existing exchange prefix when resuming a partial API/Git publish.
    existing_base = record.get("exchange")
    if existing_base and re.fullmatch(rf"{_WEB_PREFIX}/{run}/[a-f0-9]{{10}}", existing_base):
        base = existing_base
    else:
        base = f"{_WEB_PREFIX}/{run}/{secrets.token_hex(5)}"
    if repo is not None and checked(repo / base).exists():
        raise ValueError("web destination exists")

    url = f"https://github.com/{slug}"
    published = dict(record, exchange=base, web_slug=slug, web_transport=transport)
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

    shard_map = _plan_web_shards(targets, packets)
    existing_shards = dict(record.get("web_shards") or {})
    shared_rules = render_agents_md(run, lib.family, via="web").encode("utf-8")

    expected: set[str] = {f"{base}/WORKER_RULES.md"}
    shard_files: dict[str, dict[str, bytes]] = {}
    shard_units: dict[str, list[str]] = {}

    with tempfile.TemporaryDirectory(dir=lib.root) as temp:
        stage = Path(temp) / "web"
        if transport in ("local_git", "managed_git"):
            write_bytes_atomic(checked(stage / base / "WORKER_RULES.md"), shared_rules, overwrite=False)

        for key, meta in targets.items():
            ids = [sid for sid in meta["ids"] if sid in packets] if key else list(packets)
            if not ids:
                continue
            batch = {record["bindings"][sid]["file"]: packets[sid] for sid in ids}
            # Omit redundant per-segment AGENTS.md and PROMPT.txt on GitHub (1 shared WORKER_RULES.md at root).
            files, _ = _job_files(run, lib.family, "web", key, batch, {}, [], include_agents_md=False)
            shard = shard_map.get(key)
            shard_key = shard or "s00"
            prefix = f"{base}/{shard}/{key}" if (key and shard) else (f"{base}/{key}" if key else base)
            branch = f"misora/{run}/{key or 'b01'}"
            prompt = _batch_prompts(
                run, lib.family,
                zip_path=meta.get("zip"),
                web_slug=slug, web_prefix=prefix, web_branch=branch,
                segment_id=key if record.get("segments") else None,
                rules_path=f"{base}/WORKER_RULES.md",
            )["web"]
            if transport == "api":
                s_map = shard_files.setdefault(shard_key, {})
                for name, raw in files.items():
                    s_map[f"{prefix}/{name}"] = raw
                shard_units.setdefault(shard_key, []).append(key or "b01")
            else:
                for name, raw in files.items():
                    write_bytes_atomic(checked(stage / prefix / name), raw, overwrite=False)
            expected.update(f"{prefix}/{name}" for name in files)
            meta.update(web_prefix=prefix, web_branch=branch, web_url=f"{url}/tree/main/{prefix}")
            if shard:
                meta["web_shard"] = shard
            if not key:
                meta.update(destination=meta["web_url"], prompt=prompt)
            elif ids != meta["ids"]:
                meta["web_ids"] = ids

        if len(expected) <= 1 or len(worker.encode(published)) > worker.LIMIT:
            raise ValueError("empty or oversized Web dispatch")

        if transport == "managed_git":
            cache_dir = _managed_cache_dir(lib.state, slug)
            pub_sha = _publish_managed_git(
                cache_dir, slug, stage, base, expected, run,
                remote_url=remote_url_override,
            )
            published["web_pub_sha"] = pub_sha
            published["web_publish_state"] = "published"
            if shard_map:
                published["web_shards"] = {
                    s: {"pub_sha": pub_sha} for s in sorted(set(shard_map.values()))
                }
        elif transport == "local_git":
            pub_sha = _publish_web(repo, stage, base, expected, run)
            published["web_pub_sha"] = pub_sha
            published["web_publish_state"] = "published"
        else:
            # Resumable per-shard inline-tree API publish (fallback when git CLI unavailable).
            assert board is not None
            shards_state = dict(existing_shards)
            shard_keys = sorted(shard_files.keys())
            if shard_keys:
                shard_files[shard_keys[0]][f"{base}/WORKER_RULES.md"] = shared_rules
            published["web_shards"] = shards_state
            published["web_publish_state"] = "partial"
            lib.persist(published)
            last_sha = record.get("web_pub_sha")
            for idx, skey in enumerate(shard_keys, 1):
                if isinstance(shards_state.get(skey), dict) and shards_state[skey].get("pub_sha"):
                    last_sha = shards_state[skey]["pub_sha"]
                    continue
                s_files = shard_files[skey]
                label = (
                    f"GitHub API publishing {skey} ({idx}/{len(shard_keys)} · {len(s_files):,} files)"
                    if len(shard_keys) > 1 else f"GitHub API publishing {len(s_files):,} files ({run})"
                )
                with _progress.ProgressBar(len(s_files), label) as bar:
                    last_sha = board.publish_files(
                        s_files,
                        message=f"Translate story {run}" + (f" ({skey})" if len(shard_keys) > 1 else ""),
                        on_progress=lambda done, _tot: bar.update(done),
                    )
                shards_state[skey] = {"pub_sha": last_sha, "units": shard_units.get(skey, [])}
                published["web_shards"] = shards_state
                published["web_pub_sha"] = last_sha
                lib.persist(published)
            published["web_publish_state"] = "published"

    return published


def publish_web(lib, run):
    record = lib.current(run)
    if (record.get("via") != "hybrid" or not record.get("active")
            or not (record.get("segments") or record.get("batches"))
            or record.get("web_publish_state") == "published"):
        raise ValueError("select an active Hybrid run that is not yet fully published to GitHub")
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


def _collect_git_results(repo, run, prefix, allowed, folders, by_unit, names, *, blocked=None, auth_args=None):
    main, workers, refs = _fetch_web_refs(repo, run, auth_args=auth_args)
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


def _web_results(lib, run, names, *, blocked=None, remote_url_override: str | None = None):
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
                continue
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

    transport, slug_hint = _select_transport(lib, record)
    if transport == "local_git":
        repo, slug = lib.web(write=False)
        if record.get("web_slug", slug).casefold() != slug.casefold():
            raise ValueError("web repository changed since dispatch")
        yield from _collect_git_results(repo, run, prefix, allowed, folders, by_unit, names, blocked=blocked)
        return

    if transport == "managed_git":
        slug = slug_hint
        if record.get("web_slug", slug).casefold() != slug.casefold():
            raise ValueError("web repository changed since dispatch")
        cache_dir = _managed_cache_dir(lib.state, slug)
        _ensure_managed_bare_repo(cache_dir, remote_url_override or _managed_remote_url(slug))
        yield from _collect_git_results(
            cache_dir, run, prefix, allowed, folders, by_unit, names,
            blocked=blocked, auth_args=_git_extra_auth_args(),
        )
        return

    # API fallback (when git CLI is absent): subtree walk + bounded parallel blob reads.
    slug = slug_hint
    if record.get("web_slug", slug).casefold() != slug.casefold():
        raise ValueError("web repository changed since dispatch")
    board = GitHubBoard(slug)
    main_sha = board.head_sha("main")
    main_blobs = board.list_tree_blobs(main_sha, prefix)
    branch_refs = board.worker_branch_refs(run)
    hit_jobs = []
    for unit, (folder, _) in folders.items():
        br_key = unit or "b01"
        br_blobs = (board.list_tree_blobs(branch_refs[br_key], folder + "/results")
                    if br_key in branch_refs else {})
        for name in by_unit[unit]:
            res_dir = folder + "/results"
            stem = name[:-5] if name.endswith(".json") else name
            cand_paths = (f"{res_dir}/{stem}.txt", f"{res_dir}/{stem}.json")
            for bmap, src in ((br_blobs, f"misora/{run}/{br_key}"), (main_blobs, "main")):
                hits = [(p, bmap[p]) for p in cand_paths if p in bmap]
                if hits:
                    hit_jobs.append((name, hits, src))

    def _fetch_one(job):
        name, found, source = job
        try:
            data = None
            for _p, (bsha, bsize) in found:
                raw = board.read_blob(bsha, bsize)
                if data is None:
                    worker.decode_episode_reply(raw)
                    data = raw
                elif not _same_reply(data, raw):
                    raise ValueError("conflicting .txt and .json replies")
            return name, data, source, None
        except (OSError, ValueError) as exc:
            return name, None, source, str(exc)

    with _progress.ProgressBar(len(hit_jobs), f"Reading GitHub API results ({run})") as bar:
        if len(hit_jobs) <= 1:
            fetched = [_fetch_one(j) for j in hit_jobs]
            if hit_jobs:
                bar.advance(len(hit_jobs))
        else:
            with ThreadPoolExecutor(max_workers=min(6, len(hit_jobs)), thread_name_prefix="misora-api-read") as pool:
                fetched = []
                for res in pool.map(_fetch_one, hit_jobs):
                    bar.advance(1, detail=res[0])
                    fetched.append(res)
    results = {}
    comparisons = {}
    for name, data, source, err in fetched:
        results.setdefault(name, {})[source] = (data, err)
    for name, hits in results.items():
        try:
            valid = {src: raw for src, (raw, err) in hits.items() if err is None}
            if not valid:
                raise ValueError(" | ".join(err for _, err in hits.values()))
            source = next(iter(valid))
            if len(valid) == 2 and not _same_reply(valid[source], valid["main"]):
                branch = branch_refs[source.rsplit("/", 1)[1]]
                if branch not in comparisons:
                    try:
                        comparison = board.request(f"/compare/{main_sha}...{branch}")
                    except (OSError, ValueError):
                        comparison = None
                    comparisons[branch] = comparison.get("status") if isinstance(comparison, dict) else None
                status = comparisons[branch]
                if status in ("behind", "identical"):
                    source = "main"
                elif status != "ahead":
                    raise ValueError("conflicting web results: unknown or diverged ancestry")
            yield name, valid[source], source
        except (OSError, ValueError) as exc:
            print(name, "web hold", exc)
            if blocked is not None:
                blocked[names[name]] = str(exc)


def _git_run_trees(cache_dir: Path, base: str) -> dict[str, str]:
    rows = _git_process(cache_dir, "ls-tree", "-d", base, f"{_WEB_PREFIX}/").stdout
    trees = {}
    for line in rows.decode("utf-8").splitlines():
        meta, path = line.split("\t", 1)
        name = path.removeprefix(f"{_WEB_PREFIX}/")
        if RUN.fullmatch(name):
            trees[name] = meta.split()[2]
    return trees


def list_remote_misora_runs(slug: str | None, *, state_dir: Path | None = None,
                            remote_url: str | None = None) -> tuple[str, ...]:
    _, trees = inspect_remote_misora_runs(slug, state_dir=state_dir, remote_url=remote_url)
    return tuple(sorted(trees))


def inspect_remote_misora_runs(slug: str | None, *, state_dir: Path | None = None,
                               remote_url: str | None = None) -> tuple[str | None, dict[str, str]]:
    """List RUN-formatted folders under ``Misora/`` on ``origin/main`` (read-only)."""
    if not slug or not _WEB_REPO_SLUG.fullmatch(slug.strip()):
        return None, {}
    slug = slug.strip()
    if has_git_cli():
        url = remote_url or _managed_remote_url(slug)
        auth_args = _git_extra_auth_args()
        tmp_ctx = tempfile.TemporaryDirectory(prefix="misora_remote_list_") if state_dir is None else None
        try:
            cache_dir = (
                Path(tmp_ctx.name) / "repo.git"
                if tmp_ctx is not None
                else _managed_cache_dir(state_dir, slug)
            )
            _ensure_managed_bare_repo(cache_dir, url)
            fetch_proc = _git_process(
                cache_dir, *auth_args, "fetch", "--no-tags", "--depth=1",
                "origin", "+refs/heads/main:refs/remotes/origin/main",
                timeout=60, allowed=(0, 1, 128),
            )
            if fetch_proc.returncode != 0:
                detail = _redact_auth((fetch_proc.stderr or fetch_proc.stdout).decode("utf-8", "replace").strip())
                if "couldn't find remote ref" in detail.lower():
                    return None, {}
                raise ValueError(f"git fetch failed for {slug}: {detail}")
            head = _git_process(cache_dir, "rev-parse", "--verify", "refs/remotes/origin/main").stdout.decode().strip()
            return head, _git_run_trees(cache_dir, head)
        finally:
            if tmp_ctx is not None:
                tmp_ctx.cleanup()
    board = GitHubBoard(slug)
    head = board.head_sha()
    return head, board.misora_run_trees(head)


def prune_remote_misora_runs(
    slug: str | None,
    *,
    runs: tuple[str, ...] | None = None,
    all_runs: bool = False,
    expected_head_sha: str | None = None,
    state_dir: Path | None = None,
    remote_url: str | None = None,
) -> tuple[str | None, tuple[str, ...]]:
    """Atomically delete validated ``Misora/<run_id>/`` folders from ``origin/main``.

    Fail-closed guard: only paths strictly under ``Misora/<RUN_ID>/`` may ever be deleted.
    """
    if not slug or not _WEB_REPO_SLUG.fullmatch(slug.strip()):
        return None, ()
    slug = slug.strip()
    requested = tuple(sorted({r for r in (runs or ()) if RUN.fullmatch(r)}))
    if not all_runs and not requested:
        return None, ()
    if not has_git_cli():
        board = GitHubBoard(slug)
        targets = board.list_misora_runs() if all_runs else requested
        if not targets:
            return None, ()
        msg = "Reset Story remote runs: " + (", ".join(targets[:4]) + ("..." if len(targets) > 4 else ""))
        return board.delete_misora_runs(targets, message=msg, expected_head_sha=expected_head_sha)

    url = remote_url or _managed_remote_url(slug)
    auth_args = _git_extra_auth_args()
    last_err = ""
    tmp_ctx = tempfile.TemporaryDirectory(prefix="misora_remote_prune_")
    try:
        tmp_root = Path(tmp_ctx.name)
        cache_dir = (
            tmp_root / "repo.git"
            if state_dir is None
            else _managed_cache_dir(state_dir, slug)
        )
        _ensure_managed_bare_repo(cache_dir, url)
        for attempt in range(1, 4):
            fetch_proc = _git_process(
                cache_dir, *auth_args, "fetch", "--no-tags", "--depth=1",
                "origin", "+refs/heads/main:refs/remotes/origin/main",
                timeout=90, allowed=(0, 1, 128),
            )
            if fetch_proc.returncode != 0:
                detail = _redact_auth((fetch_proc.stderr or fetch_proc.stdout).decode("utf-8", "replace").strip())
                if expected_head_sha is None and "couldn't find remote ref" in detail.lower():
                    return None, ()
                raise ValueError(f"git fetch failed for {slug}: {detail}")
            rev = _git_process(cache_dir, "rev-parse", "--verify", "refs/remotes/origin/main",
                               timeout=15, allowed=(0, 128))
            if rev.returncode != 0:
                raise ValueError("Cannot resolve remote main")
            base = rev.stdout.decode("utf-8", "replace").strip()
            if expected_head_sha is not None and base != expected_head_sha:
                raise ValueError("Remote main changed. Preview again.")
            existing = set(_git_run_trees(cache_dir, base))
            if expected_head_sha is not None and not existing.issuperset(requested):
                raise ValueError("Remote run selection changed")
            targets = tuple(sorted(existing if all_runs else (existing & set(requested))))
            if not targets:
                return None, ()

            index_file = tmp_root / f"index.{attempt}"
            if index_file.exists():
                index_file.unlink(missing_ok=True)
            _git_process(cache_dir, "read-tree", base, index=index_file, timeout=60)
            for run_id in targets:
                _git_process(
                    cache_dir, "rm", "--cached", "-r", "--ignore-unmatch", "--",
                    f"{_WEB_PREFIX}/{run_id}", index=index_file, timeout=60,
                )

            # Fail-closed verification: ONLY deletions strictly under Misora/<target>/ allowed.
            non_del = _git_process(
                cache_dir, "diff", "--cached", "--name-only", "--diff-filter=AMCR", base,
                index=index_file, timeout=60,
            ).stdout.decode("utf-8", "replace").splitlines()
            if non_del:
                raise ValueError("Refusing remote prune: unexpected non-deletion changes staged")
            deleted = _git_process(
                cache_dir, "diff", "--cached", "--name-only", "--diff-filter=D", base,
                index=index_file, timeout=60,
            ).stdout.decode("utf-8", "replace").splitlines()
            if not deleted:
                return None, ()
            allowed_prefixes = tuple(f"{_WEB_PREFIX}/{run_id}/" for run_id in targets)
            for rel in deleted:
                if not rel.startswith(allowed_prefixes):
                    raise ValueError(f"Refusing remote prune outside Misora/<run>: {rel}")

            tree_sha = _git_process(
                cache_dir, "write-tree", index=index_file, timeout=60,
            ).stdout.decode("utf-8", "replace").strip()
            msg = "Reset Story remote runs: " + (", ".join(targets[:4]) + ("..." if len(targets) > 4 else ""))
            commit = _git_process(
                cache_dir,
                "-c", "user.name=Misora Story",
                "-c", "user.email=misora-story@local.invalid",
                "commit-tree", tree_sha, "-p", base, "-m", msg,
                index=index_file, timeout=60,
            ).stdout.decode("utf-8", "replace").strip()

            push_res = _git_push_with_progress(
                cache_dir,
                f"{commit}:refs/heads/main",
                label=f"Cleaning {len(targets)} old run(s) on GitHub ({slug})",
                extra_args=auth_args,
                timeout=180, expected_head_sha=base,
            )
            if push_res.returncode == 0:
                return commit, targets
            detail = _redact_auth((push_res.stderr or push_res.stdout).decode("utf-8", "replace").strip())
            last_err = detail or f"exit code {push_res.returncode}"
            if any(tok in last_err.lower() for tok in ("non-fast-forward", "fetch first", "[rejected]", "cannot lock ref")):
                if expected_head_sha is None and attempt < 3:
                    continue
            raise ValueError(f"git push failed for {slug}: {last_err}")
        raise ValueError(f"git push failed after 3 attempts due to concurrent main updates: {last_err}")
    finally:
        tmp_ctx.cleanup()
