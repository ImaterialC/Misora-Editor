"""Stdlib-only client for Kyouka's versioned Story CLI JSON reports."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_REAL_SUBPROCESS_RUN = subprocess.run

from .story_family import ADV, LIPSYNC, MOVIE
from .story_files import (
    StoryError, assert_no_reparse_in_path, ensure_safe_directory, validate_safe_relative_path,
)

KYOUKA_SCHEMA_VERSION = 1
MIN_KYOUKA_BUNDLE_VERSION = (1, 0, 148)
DEFAULT_KYOUKA_TIMEOUT = 300
MIN_KYOUKA_TIMEOUT = 10
MAX_KYOUKA_TIMEOUT = 3600
MAX_KYOUKA_STDOUT_BYTES = 32 * 1024 * 1024
MAX_BUNDLE_LIST_CHUNK = 9500
DEFAULT_SYNC_CHUNK_SIZE = 150
MAX_BUNDLE_LIST_BYTES = 2 * 1024 * 1024
STORY_MANIFEST_PATTERN = r"^(?:storydata2|lipsyncothers2)_assetmanifest$"
_MANIFESTS = (ADV.manifest, LIPSYNC.manifest)
_UPGRADE = "Upgrade Kyouka to v1.0.148 or later for Story bundle sync."


@dataclass(frozen=True)
class KyoukaInventoryItem:
    name: str
    raw_path: str
    manifest: str
    kind: str
    size_bytes: int | None
    content_md5: str | None
    family: str
    sid: str


@dataclass(frozen=True)
class KyoukaInventoryReport:
    application_version: str
    truth_version: str
    manifests_matched: tuple[str, ...]
    complete: bool
    entries: tuple[KyoukaInventoryItem, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class KyoukaSyncBundleItem:
    name: str
    raw_path: str
    manifest: str
    bundle_path: str | None
    size_bytes: int | None
    content_md5: str | None
    download_status: str
    conversion_status: str
    integrity_passed: bool | None
    error_message: str | None


@dataclass(frozen=True)
class KyoukaSyncReport:
    application_version: str
    truth_version: str
    status: str
    complete: bool
    output_dir: str
    results: tuple[KyoukaSyncBundleItem, ...]
    warnings: tuple[str, ...]
    error_message: str | None


@dataclass(frozen=True)
class KyoukaMasterDbResult:
    application_version: str
    status: str
    truth_version: str | None
    db_path: str
    updated: bool
    warnings: tuple[str, ...]
    error_message: str | None


def validate_timeout(value: int) -> int:
    if type(value) is not int or not MIN_KYOUKA_TIMEOUT <= value <= MAX_KYOUKA_TIMEOUT:
        raise ValueError("kyouka_timeout_seconds must be an integer from 10 to 3600")
    return value


def resolve_kyouka_entrypoint(kyouka_root: Path) -> Path:
    root = assert_no_reparse_in_path(Path(kyouka_root).absolute(), must_exist=True)
    entry = assert_no_reparse_in_path(root / "kyouka_asset_explorer.py", must_exist=True)
    if not root.is_dir() or not entry.is_file():
        raise ValueError(f"Invalid Kyouka installation: {root}")
    return entry


def is_kyouka_root(candidate: Path) -> bool:
    try:
        resolve_kyouka_entrypoint(candidate)
        return True
    except (ValueError, OSError, StoryError):
        return False


def resolve_kyouka_python(kyouka_root: Path, configured_python: str | Path | None = None) -> str:
    # Keep the venv path when it is a symlink so Python finds its pyvenv.cfg.
    if configured_python:
        raw = str(configured_python)
        path = Path(raw).expanduser()
        if path.name == raw:
            resolved = shutil.which(raw)
            if not resolved:
                raise ValueError(f"Kyouka Python interpreter not on PATH: {raw}")
            path = Path(resolved)
        candidates = (path,)
    else:
        venv = Path(kyouka_root) / ".venv"
        candidates = (venv / "Scripts/python.exe", venv / "bin/python")
        interpreter = shutil.which("python.exe") if getattr(sys, "frozen", False) else sys.executable
        if interpreter:
            candidates += (Path(interpreter),)
    for path in candidates:
        if path.is_file():
            return str(path.absolute())
    raise ValueError(f"Kyouka Python interpreter unavailable: {configured_python or 'install Python or configure a venv'}")


def _parse_version_tuple(raw: str) -> tuple[int, ...] | None:
    if isinstance(raw, str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+){2,}", raw):
        return tuple(map(int, raw.split(".")))
    return None


def _decode_strict_json(raw_stdout: bytes, stderr_snippet: str = "") -> dict[str, Any]:
    if len(raw_stdout) > MAX_KYOUKA_STDOUT_BYTES:
        raise ValueError("Kyouka JSON exceeds 32 MiB")

    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate JSON key")
        return obj

    try:
        report = json.loads(raw_stdout.decode("utf-8"), object_pairs_hook=unique)
        # Includes escaped lone surrogates, NaN, Infinity and overflowing exponents.
        json.dumps(report, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"Invalid Kyouka UTF-8 JSON: {exc} {stderr_snippet}") from exc
    if not isinstance(report, dict):
        raise ValueError("Expected a Kyouka JSON object")
    return report


def _classify_story_entry(manifest: str, name: str) -> tuple[str | None, str | None]:
    for family in (ADV, MOVIE, LIPSYNC):
        if manifest == family.manifest:
            sid = family.key(name.lower())
            if sid:
                return family.name, sid
    return None, None


def _validate_bundle_relpath(output_dir: Path, raw_rel: str | None) -> str | None:
    if raw_rel is None:
        return None
    clean = validate_safe_relative_path(raw_rel, field_name="bundle_path")
    target = assert_no_reparse_in_path(output_dir / clean)
    if not target.resolve().is_relative_to(output_dir.resolve()):
        raise ValueError("Kyouka bundle_path escapes output directory")
    return clean


def _text(obj, key):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing or invalid Kyouka {key}")
    return value


def _strings(obj, key):
    values = obj.get(key)
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        raise ValueError(f"Invalid Kyouka {key}")
    return tuple(values)


def _error(obj):
    error = obj.get("error")
    if error is None or isinstance(error, str):
        return error
    if isinstance(error, dict):
        return _text(error, "message")
    raise ValueError("Invalid Kyouka error")


def _run_kyouka_streaming(cmd, *, cwd, env, timeout, progress=None):
    """Stream Kyouka subprocess with DEVNULL stdin, live 32 MiB stdout cap and spinner polling."""
    proc = subprocess.Popen(
        cmd, cwd=cwd, shell=False, env=env,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    stdout_chunks: list[bytes] = []
    stderr_chunks: list[bytes] = []
    stdout_size = 0
    stdout_overflow = threading.Event()
    last_stderr_line: list[str] = [""]

    def _read_stdout() -> None:
        nonlocal stdout_size
        assert proc.stdout is not None
        try:
            while True:
                chunk = proc.stdout.read(65536)
                if not chunk:
                    break
                stdout_size += len(chunk)
                if stdout_size > MAX_KYOUKA_STDOUT_BYTES:
                    stdout_overflow.set()
                    try:
                        proc.kill()
                    except OSError:
                        pass
                    break
                stdout_chunks.append(chunk)
        except OSError:
            pass

    def _read_stderr() -> None:
        assert proc.stderr is not None
        kept = 0
        try:
            while True:
                chunk = proc.stderr.read(4096)
                if not chunk:
                    break
                text = chunk.decode("utf-8", errors="replace")
                lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
                if lines:
                    last_stderr_line[0] = lines[-1][:120]
                if kept < 4096:
                    take = chunk[: 4096 - kept]
                    stderr_chunks.append(take)
                    kept += len(take)
        except OSError:
            pass

    t_out = threading.Thread(target=_read_stdout, name="misora-kyouka-stdout", daemon=True)
    t_err = threading.Thread(target=_read_stderr, name="misora-kyouka-stderr", daemon=True)
    t_out.start()
    t_err.start()
    deadline = time.monotonic() + timeout
    try:
        while proc.poll() is None:
            if stdout_overflow.is_set():
                break
            if time.monotonic() >= deadline:
                try:
                    proc.terminate()
                    proc.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    try:
                        proc.kill()
                    except OSError:
                        pass
                raise ValueError(f"Kyouka timed out after {timeout}s")
            if progress is not None:
                try:
                    progress(last_stderr_line[0] or None)
                except TypeError:
                    progress()
            time.sleep(0.1)
    except KeyboardInterrupt:
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            try:
                proc.kill()
            except OSError:
                pass
        raise
    finally:
        t_out.join(timeout=1.0)
        t_err.join(timeout=1.0)
        for pipe in (proc.stdout, proc.stderr):
            if pipe is not None:
                try:
                    pipe.close()
                except OSError:
                    pass
    if stdout_overflow.is_set():
        raise ValueError("Kyouka JSON exceeds 32 MiB")
    return subprocess.CompletedProcess(cmd, proc.returncode if proc.returncode is not None else 1,
                                       b"".join(stdout_chunks), b"".join(stderr_chunks))


def _invoke(root, args, python_exe, timeout, *, command=None, progress=None):
    entry = resolve_kyouka_entrypoint(root)
    python = resolve_kyouka_python(entry.parent, python_exe)
    bounded = validate_timeout(timeout)
    cmd = [python, str(entry), *args]
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    if subprocess.run is _REAL_SUBPROCESS_RUN:
        proc = _run_kyouka_streaming(cmd, cwd=str(entry.parent), env=env, timeout=bounded, progress=progress)
    else:
        try:
            proc = subprocess.run(
                cmd, cwd=str(entry.parent), shell=False, env=env,
                stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=bounded,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError(f"Kyouka timed out after {bounded}s") from exc
    if proc.returncode == 130:
        raise KeyboardInterrupt
    detail = proc.stderr[:1024].decode("utf-8", errors="replace").strip()
    if proc.returncode == 2:
        raise ValueError(f"{_UPGRADE} {detail}")
    data = _decode_strict_json(proc.stdout, detail)
    version = _parse_version_tuple(data.get("application_version"))
    if not version or (command and version < MIN_KYOUKA_BUNDLE_VERSION):
        raise ValueError(_UPGRADE)
    if type(data.get("schema_version")) is not int or data["schema_version"] != KYOUKA_SCHEMA_VERSION:
        raise ValueError("Unsupported Kyouka schema_version")
    if command and data.get("command") != command:
        raise ValueError(f"Expected Kyouka {command} report")
    status = _text(data, "status")
    partial = command == "sync_bundles" and status in ("partial", "error") and proc.returncode == 1
    if not partial and (proc.returncode or (command and status != "ok")):
        raise ValueError(f"Kyouka {status} (exit {proc.returncode}): {_error(data) or detail}")
    return data


def _truth(raw):
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]+", raw):
        raise ValueError("Expected numeric Kyouka truth_version")
    return raw


def _rows(data, key, count_key):
    rows = data.get(key)
    if (not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows)
            or type(data.get(count_key)) is not int or len(rows) != data[count_key]):
        raise ValueError(f"Invalid Kyouka {key} or {count_key}")
    return rows


def bundle_metadata(row):
    if "size_bytes" not in row or "content_md5" not in row:
        raise ValueError("Missing Kyouka bundle metadata")
    size, md5 = row["size_bytes"], row["content_md5"]
    if size is not None and (type(size) is not int or size <= 0):
        raise ValueError("Invalid Kyouka size_bytes")
    if md5 is not None and (not isinstance(md5, str) or not re.fullmatch("[0-9a-fA-F]{32}", md5)):
        raise ValueError("Invalid Kyouka content_md5")
    return size, md5.lower() if md5 else None


def list_story_bundles(kyouka_root, *, manifests=_MANIFESTS, version=None, python_exe=None,
                       timeout=DEFAULT_KYOUKA_TIMEOUT, progress=None) -> KyoukaInventoryReport:
    manifests = tuple(dict.fromkeys(manifests))
    if not manifests or not set(manifests) <= set(_MANIFESTS):
        raise ValueError("Expected Story manifest names")
    pattern = STORY_MANIFEST_PATTERN if len(manifests) == 2 else f"^{re.escape(manifests[0])}$"
    args = ["--list-bundles", "--manifest", pattern]
    if version is not None:
        args.extend(["--version", _truth(str(version))])
    data = _invoke(kyouka_root, [*args, "--json"], python_exe, timeout, command="list_bundles", progress=progress)
    truth = _truth(data.get("truth_version"))
    if version is not None and truth != str(version):
        raise ValueError("Kyouka returned a different TruthVersion")
    matched = _strings(data, "manifests_matched")
    if data.get("complete") is not True or not matched or not set(matched) <= set(manifests):
        raise ValueError("Incomplete or unexpected Kyouka inventory")
    entries, seen = [], set()
    for row in _rows(data, "entries", "count"):
        name, manifest = _text(row, "name"), _text(row, "manifest")
        if manifest not in matched:
            raise ValueError("Unexpected Kyouka manifest")
        family, sid = _classify_story_entry(manifest, name)
        if family is None:
            continue
        if (family, sid) in seen:
            raise ValueError(f"Duplicate Kyouka identity: {sid}")
        seen.add((family, sid))
        entries.append(KyoukaInventoryItem(name, _text(row, "raw_path"), manifest, _text(row, "kind"),
                                           *bundle_metadata(row), family, sid))
    return KyoukaInventoryReport(data["application_version"], truth, matched, True,
                                 tuple(entries), _strings(data, "warnings"))


def _bundle_chunks(names, *, max_chunk: int = MAX_BUNDLE_LIST_CHUNK):
    limit = max(1, min(MAX_BUNDLE_LIST_CHUNK, int(max_chunk)))
    chunk, size = [], 0
    for name in names:
        length = len(name.encode("utf-8")) + 1
        if (length > MAX_BUNDLE_LIST_BYTES or name.strip() != name
                or name.splitlines() != [name] or "\x00" in name):
            raise ValueError("Invalid literal bundle name")
        if len(chunk) >= limit or size + length > MAX_BUNDLE_LIST_BYTES:
            yield chunk
            chunk, size = [], 0
        chunk.append(name)
        size += length
    if chunk:
        yield chunk


def _download_chunk(root, output, truth, manifest, names, python_exe, timeout, progress=None):
    with tempfile.TemporaryDirectory(prefix="misora-bundles-") as tmp:
        listing = Path(tmp) / "targets.txt"
        listing.write_bytes(("\n".join(names) + "\n").encode("utf-8"))
        args = ["--version", truth, "--manifest", f"^{re.escape(manifest)}$",
                "--bundle-list", str(listing), "--output", str(output), "--mode", "skip",
                "--no-convert", "--content-profile", "all", "--json"]
        return _invoke(root, args, python_exe, timeout, command="sync_bundles", progress=progress)


def sync_story_bundles(kyouka_root, output_dir, *, truth_version, manifest_name, bundle_names,
                       python_exe=None, timeout=DEFAULT_KYOUKA_TIMEOUT, progress=None) -> KyoukaSyncReport:
    truth = _truth(str(truth_version))
    names = sorted(set(bundle_names))
    if not names or manifest_name not in _MANIFESTS:
        raise ValueError("Expected a Story manifest and literal bundle names")
    output = ensure_safe_directory(Path(output_dir).absolute())
    results, warnings, errors = [], [], []
    app = None
    complete = True
    for chunk in _bundle_chunks(names):
        data = _download_chunk(kyouka_root, output, truth, manifest_name, chunk, python_exe, timeout, progress=progress)
        settings = data.get("effective_settings")
        if (not isinstance(settings, dict) or settings.get("enable_convert") is not False
                or settings.get("delete_raw_after_convert") is not False):
            raise ValueError("Expected raw Kyouka sync with conversion and cleanup disabled")
        if (data.get("truth_version") != truth or Path(_text(data, "output_dir")) != output
                or (app and app != data["application_version"])):
            raise ValueError("Kyouka sync version or output directory mismatch")
        app = data["application_version"]
        warnings.extend(_strings(data, "warnings"))
        remaining = set(chunk)
        for row in _rows(data, "results", "match_count"):
            name = _text(row, "name")
            if name not in remaining or row.get("manifest") != manifest_name:
                raise ValueError(f"Unexpected or repeated Kyouka result: {name}")
            remaining.remove(name)
            if "bundle_path" not in row:
                raise ValueError("Missing Kyouka bundle_path")
            rel = _validate_bundle_relpath(output, row["bundle_path"])
            checks = row.get("integrity_checks")
            if (not isinstance(checks, dict) or "passed" not in checks
                    or type(checks["passed"]) not in (bool, type(None))):
                raise ValueError("Invalid Kyouka integrity report")
            if checks["passed"] is False:
                errors.append(f"{name}: integrity check failed")
                complete = False
            results.append(KyoukaSyncBundleItem(
                name, _text(row, "raw_path"), manifest_name, rel, *bundle_metadata(row),
                _text(row, "download_status"), _text(row, "conversion_status"),
                checks["passed"], _error(row),
            ))
        if remaining or data.get("complete") is not True:
            complete = False
        if remaining or data["status"] != "ok" or data.get("complete") is not True or _error(data):
            errors.append(_error(data) or f"Incomplete Kyouka sync ({len(remaining)} missing results)")
    status = "ok"
    if errors:
        status = "partial" if any(r.bundle_path for r in results) else "error"
    return KyoukaSyncReport(app, truth, status, complete, str(output), tuple(results),
                            tuple(warnings), " | ".join(errors) or None)


def download_replacements(paths, output, family, version, expected, *, progress=None):
    """Fetch literal targets into an empty directory so skip mode cannot reuse the suspect copy."""
    if not paths.kyouka_root:
        raise ValueError("Configure Kyouka in Settings before re-downloading")
    names = {family.filename(sid): sid for sid in expected}
    report = sync_story_bundles(
        paths.kyouka_root, output, truth_version=version, manifest_name=family.manifest,
        bundle_names=names, python_exe=paths.kyouka_python, timeout=paths.kyouka_timeout_seconds,
        progress=progress,
    )
    if (report.truth_version != str(version) or Path(report.output_dir) != output
            or report.status != "ok" or report.complete is not True or report.error_message):
        raise ValueError(report.error_message or "Incomplete Kyouka re-download")
    verified = {}
    for row in report.results:
        sid = names.pop(row.name, None)
        if (not sid or row.manifest != family.manifest or row.raw_path != "a/" + row.name
                or row.download_status != "downloaded" or row.conversion_status != "disabled"
                or row.error_message or row.integrity_passed is not True
                or row.content_md5 != expected[sid] or not row.bundle_path):
            continue
        path = output / _validate_bundle_relpath(output, row.bundle_path)
        if (path.parent == output / "a" / family.group / "assetbundle"
                and path.name in family.source_names(sid) and path.is_file()
                and (row.size_bytes is None or path.stat().st_size == row.size_bytes)):
            verified[sid] = path
    return verified


def update_master_db(kyouka_root, *, python_exe=None, timeout=DEFAULT_KYOUKA_TIMEOUT,
                     force=False, progress=None) -> KyoukaMasterDbResult:
    args = ["--update-master-db", "--json", "--lock-timeout", "30"]
    if force:
        args.append("--force")
    data = _invoke(kyouka_root, args, python_exe, timeout, progress=progress)
    status = data["status"]
    changed = status in ("updated", "rebuilt_local")
    if (not changed and status not in ("up_to_date", "offline_fallback")) or data.get("updated") is not changed:
        raise ValueError(f"Invalid Kyouka DB update: {status}")
    truth = data.get("truth_version")
    return KyoukaMasterDbResult(data["application_version"], status, _truth(truth) if truth is not None else None,
                                _text(data, "db_path"), changed, _strings(data, "warnings"), _error(data))
