"""Bounded multi-threaded and multi-CPU parallel execution helpers for Misora Story.

Pure Python standard library at module import time (Rule 22: imports neither
``tkinter`` nor ``UnityPy`` at module scope). Worker functions import UnityPy
and Story modules lazily inside child processes or worker threads.
"""
from __future__ import annotations

import hashlib
import os
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any, Callable, Sequence, TypeVar

T = TypeVar("T")
R = TypeVar("R")

MAX_CONFIGURED_WORKERS = 64
DEFAULT_CPU_CAP = 24
DEFAULT_PROCESS_THRESHOLD = 8
_WORKER_ENV_VAR = "MISORA_STORY_WORKERS"

# Per-process worker state initialized once per spawned ProcessPoolExecutor worker.
_EXTRACT_STATE: dict[str, Any] = {}
_VALIDATE_STATE: dict[str, Any] = {}
_REBUILD_WRAP_CACHE: dict[bool, Any] = {}


def validate_workers(value: int, *, field: str = "workers") -> int:
    """Validate configured worker count: 0 = Auto multi-CPU, 1..64 = explicit cap."""
    if type(value) is not int or not 0 <= value <= MAX_CONFIGURED_WORKERS:
        raise ValueError(f"{field} must be an integer from 0 (auto) to {MAX_CONFIGURED_WORKERS}")
    return value


def default_cpu_workers(configured: int = 0, *, cap: int = DEFAULT_CPU_CAP) -> int:
    """Resolve effective parallel worker count (up to 24 threads by default on 24-thread CPUs)."""
    cpus = max(1, os.cpu_count() or 4)
    if isinstance(configured, int) and not isinstance(configured, bool) and configured > 0:
        return max(1, min(cpus, configured))
    raw_env = (os.environ.get(_WORKER_ENV_VAR) or "").strip()
    if raw_env.isdigit():
        env_val = int(raw_env)
        if env_val > 0:
            return max(1, min(cpus, env_val))
    return max(1, min(cap, cpus))


def parallel_map(
    items: Sequence[T],
    fn: Callable[[T], R],
    *,
    max_workers: int | None = None,
    per_item_timeout: float | None = None,
    on_progress: Callable[[int, int, T], None] | None = None,
    cancel_event: Any = None,
    timeout_factory: Callable[[T, TimeoutError], R] | None = None,
    thread_name_prefix: str = "misora-story",
) -> list[R]:
    """Run ``fn`` across ``items`` on a bounded ThreadPoolExecutor preserving input order."""
    if cancel_event is not None and cancel_event.is_set():
        raise KeyboardInterrupt
    seq = list(items)
    total = len(seq)
    if total == 0:
        return []

    workers = max(1, min(total, int(max_workers) if max_workers else default_cpu_workers()))
    if workers == 1 or total == 1:
        from . import story_resilience as _resilience

        out: list[R] = []
        for idx, item in enumerate(seq, 1):
            if cancel_event is not None and cancel_event.is_set():
                raise KeyboardInterrupt
            if per_item_timeout is not None:
                try:
                    val = _resilience.run_bounded(
                        lambda cur=item: fn(cur),
                        timeout=per_item_timeout,
                        cancel_event=cancel_event,
                    )
                except TimeoutError as exc:
                    if timeout_factory is None:
                        raise
                    val = timeout_factory(item, exc)
                except InterruptedError:
                    raise KeyboardInterrupt
            else:
                val = fn(item)
            out.append(val)
            if on_progress is not None:
                on_progress(idx, total, item)
        return out

    pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix=thread_name_prefix)
    results: list[Any] = [None] * total
    in_flight: dict[Any, tuple[int, T, float]] = {}
    next_idx = 0
    completed = 0
    aborted = False
    timed_out_any = False

    def _submit_more() -> None:
        nonlocal next_idx
        while next_idx < total and len(in_flight) < workers:
            if cancel_event is not None and cancel_event.is_set():
                raise KeyboardInterrupt
            item = seq[next_idx]
            fut = pool.submit(fn, item)
            in_flight[fut] = (next_idx, item, time.monotonic())
            next_idx += 1

    try:
        _submit_more()
        while in_flight:
            if cancel_event is not None and cancel_event.is_set():
                aborted = True
                raise KeyboardInterrupt
            done, _ = wait(in_flight.keys(), timeout=0.05, return_when=FIRST_COMPLETED)
            now = time.monotonic()
            for fut in done:
                idx, item, _started = in_flight.pop(fut)
                results[idx] = fut.result()
                completed += 1
                if on_progress is not None:
                    on_progress(completed, total, item)
            if per_item_timeout is not None:
                expired = [
                    (fut, meta)
                    for fut, meta in list(in_flight.items())
                    if (now - meta[2]) >= per_item_timeout
                ]
                for fut, (idx, item, _started) in expired:
                    in_flight.pop(fut, None)
                    fut.cancel()
                    timed_out_any = True
                    err = TimeoutError(f"Operation timed out after {per_item_timeout:.1f}s")
                    if timeout_factory is None:
                        raise err
                    results[idx] = timeout_factory(item, err)
                    completed += 1
                    if on_progress is not None:
                        on_progress(completed, total, item)
            _submit_more()
        if completed < total:
            raise KeyboardInterrupt
        return results
    except KeyboardInterrupt:
        aborted = True
        raise
    except BaseException:
        aborted = True
        raise
    finally:
        pool.shutdown(wait=not (aborted or timed_out_any), cancel_futures=True)


def parallel_process_map(
    items: Sequence[T],
    worker_fn: Callable[[T], R],
    *,
    initializer: Callable[..., None] | None = None,
    initargs: tuple[Any, ...] = (),
    max_workers: int | None = None,
    process_threshold: int = DEFAULT_PROCESS_THRESHOLD,
    allow_processes: bool = True,
    fallback_fn: Callable[[T], R] | None = None,
    per_item_timeout: float | None = None,
    timeout_factory: Callable[[T, TimeoutError], R] | None = None,
    on_progress: Callable[[int, int, T], None] | None = None,
    cancel_event: Any = None,
) -> list[R]:
    """Run CPU-bound tasks across real CPU cores via ProcessPoolExecutor with safe ThreadPool fallback."""
    if cancel_event is not None and cancel_event.is_set():
        raise KeyboardInterrupt
    seq = list(items)
    total = len(seq)
    if total == 0:
        return []

    workers = max(1, min(total, int(max_workers) if max_workers else default_cpu_workers()))
    use_processes = (
        allow_processes
        and workers > 1
        and total >= max(2, int(process_threshold))
    )
    if not use_processes:
        return parallel_map(
            seq,
            fallback_fn or worker_fn,
            max_workers=workers,
            per_item_timeout=per_item_timeout,
            timeout_factory=timeout_factory,
            on_progress=on_progress,
            cancel_event=cancel_event,
        )

    try:
        pool = ProcessPoolExecutor(
            max_workers=workers,
            initializer=initializer,
            initargs=initargs,
        )
    except (OSError, PermissionError, RuntimeError):
        return parallel_map(
            seq,
            fallback_fn or worker_fn,
            max_workers=workers,
            per_item_timeout=per_item_timeout,
            timeout_factory=timeout_factory,
            on_progress=on_progress,
            cancel_event=cancel_event,
        )

    results: list[Any] = [None] * total
    in_flight: dict[Any, tuple[int, T, float]] = {}
    max_in_flight = max(workers, workers * 2)
    next_idx = 0
    completed = 0
    aborted = False
    timed_out_any = False

    def _submit_more() -> None:
        nonlocal next_idx
        while next_idx < total and len(in_flight) < max_in_flight:
            if cancel_event is not None and cancel_event.is_set():
                raise KeyboardInterrupt
            item = seq[next_idx]
            fut = pool.submit(worker_fn, item)
            in_flight[fut] = (next_idx, item, time.monotonic())
            next_idx += 1

    try:
        _submit_more()
        while in_flight:
            if cancel_event is not None and cancel_event.is_set():
                aborted = True
                raise KeyboardInterrupt
            done, _ = wait(in_flight.keys(), timeout=0.05, return_when=FIRST_COMPLETED)
            now = time.monotonic()
            for fut in done:
                idx, item, _started = in_flight.pop(fut)
                results[idx] = fut.result()
                completed += 1
                if on_progress is not None:
                    on_progress(completed, total, item)
            if per_item_timeout is not None:
                expired = [
                    (fut, meta)
                    for fut, meta in list(in_flight.items())
                    if (now - meta[2]) >= per_item_timeout
                ]
                for fut, (idx, item, _started) in expired:
                    in_flight.pop(fut, None)
                    fut.cancel()
                    timed_out_any = True
                    err = TimeoutError(f"Process task timed out after {per_item_timeout:.1f}s")
                    if timeout_factory is None:
                        raise err
                    results[idx] = timeout_factory(item, err)
                    completed += 1
                    if on_progress is not None:
                        on_progress(completed, total, item)
            _submit_more()
        if completed < total:
            raise KeyboardInterrupt
        return results
    except KeyboardInterrupt:
        aborted = True
        raise
    except BaseException:
        aborted = True
        raise
    finally:
        pool.shutdown(wait=not (aborted or timed_out_any), cancel_futures=True)


# ---------------------------------------------------------------------------
# Picklable top-level worker functions for ProcessPoolExecutor
# ---------------------------------------------------------------------------

def init_extract_worker(glossary_path_str: str, resolution: Any, family_name: str) -> None:
    """Initialize Glossary v4 snapshot and UnityPy once per extraction worker process."""
    from .glossary_v4 import load as load_glossary
    from .story_family import FAMILIES

    _EXTRACT_STATE.clear()
    _EXTRACT_STATE["glossary"] = load_glossary(Path(glossary_path_str))
    _EXTRACT_STATE["resolution"] = resolution
    _EXTRACT_STATE["family"] = FAMILIES[family_name]


def extract_episode_worker(task: tuple[str, str, str, Any]) -> tuple[str, dict[str, Any], dict[str, Any] | None]:
    """Extract one bundle into staged fields/state files and return (sid, binding, packet)."""
    from . import story_holds, story_worker as worker
    from .bundle_io import BundleIOError
    from .story_files import StoryError, write_bytes_atomic
    from .story_packet import build, opened

    sid, source_str, stage_str, evidence = task
    family = _EXTRACT_STATE["family"]
    glossary = _EXTRACT_STATE["glossary"]
    resolution = _EXTRACT_STATE["resolution"]
    stage = Path(stage_str)
    category = "container or story parse failure"
    try:
        with opened(Path(source_str), family, sid) as loaded:
            category = "packet validation"
            binding, fields, state, packet = build(
                loaded, glossary, resolution, evidence, copy_snapshot=False,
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


def inspect_lipsync_worker(task: tuple[str, str, int, int, str]) -> tuple[str, int, int, str, str, str]:
    """Inspect one LipSyncOthers bundle for Japanese translatability inside a worker process."""
    from .lipsync_others import inspect_lipsync_bundle

    sid, src_str, size, mtime_ns, md5 = task
    inspection = inspect_lipsync_bundle(Path(src_str), require_japanese=True)
    return sid, size, mtime_ns, md5, inspection.status, inspection.message or ""


def verify_and_parse_synced_bundle_worker(
    task: tuple[str, str, str, str, str, int | None, str | None],
) -> dict[str, Any]:
    """Verify MD5/size of a freshly Kyouka-downloaded bundle and pre-parse its cache metadata."""
    from .lipsync_others import inspect_lipsync_bundle
    from .story_family import FAMILIES
    from .story_files import StoryError, assert_no_reparse_in_path
    from .story_packet import opened

    family_name, sid, name, cdn_str, rel_path, expected_size, expected_md5 = task
    cdn = Path(cdn_str)
    try:
        full_path = assert_no_reparse_in_path(cdn / rel_path, must_exist=True)
        st = os.lstat(full_path)
    except (OSError, StoryError) as exc:
        return {"family": family_name, "sid": sid, "name": name, "ok": False, "error": str(exc)}

    if not st.st_size or (expected_size is not None and st.st_size != expected_size):
        return {"family": family_name, "sid": sid, "name": name, "ok": False, "error": "size mismatch"}
    if expected_md5:
        try:
            with full_path.open("rb") as fh:
                actual_md5 = hashlib.file_digest(fh, "md5").hexdigest()
        except OSError as exc:
            return {"family": family_name, "sid": sid, "name": name, "ok": False, "error": str(exc)}
        if actual_md5 != expected_md5:
            return {"family": family_name, "sid": sid, "name": name, "ok": False, "error": "MD5 mismatch"}

    out: dict[str, Any] = {
        "family": family_name,
        "sid": sid,
        "name": name,
        "bundle_path": rel_path,
        "ok": True,
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
        "md5": expected_md5 or "",
    }
    if family_name == "lipsync":
        try:
            insp = inspect_lipsync_bundle(full_path, require_japanese=True)
            out["lipsync_cache"] = {
                "size": st.st_size,
                "mtime_ns": st.st_mtime_ns,
                "md5": expected_md5 or "",
                "status": insp.status,
                "message": insp.message or "",
            }
        except Exception as exc:  # noqa: BLE001
            out["lipsync_cache"] = {
                "size": st.st_size,
                "mtime_ns": st.st_mtime_ns,
                "md5": expected_md5 or "",
                "status": "error",
                "message": str(exc)[:200],
            }
    else:
        # Lightweight pre-parse validation cache for ADV and Movie bundles.
        try:
            family = FAMILIES[family_name]
            with opened(full_path, family, sid) as loaded:
                out["parse_cache"] = {
                    "size": st.st_size,
                    "mtime_ns": st.st_mtime_ns,
                    "md5": expected_md5 or "",
                    "sha256": loaded.fingerprint.sha256,
                    "asset": loaded.asset_name,
                    "path_id": str(loaded.asset_path_id),
                    "valid": True,
                }
        except Exception as exc:  # noqa: BLE001
            out["parse_cache"] = {
                "size": st.st_size,
                "mtime_ns": st.st_mtime_ns,
                "md5": expected_md5 or "",
                "valid": False,
                "error": str(exc)[:200],
            }
    return out


def rebuild_episode_worker(
    task: tuple[Any, ...],
) -> tuple[str, Any, str | None, str | None, str | None]:
    """Rebuild one translated bundle into its isolated scratch path inside a worker process."""
    from . import continuation_box, story_apply, story_worker as worker

    if len(task) >= 9:
        sid, source_str, scratch_str, binding, addresses, restored, wrap_enabled, auto_insert, dest_str = task[:9]
    else:
        sid, source_str, scratch_str, binding, addresses, restored, wrap_enabled = task[:7]
        auto_insert, dest_str = False, ""
    try:
        wrap_fn = _REBUILD_WRAP_CACHE.get(wrap_enabled)
        if wrap_fn is None:
            wrap_fn = story_apply.wrapper(wrap_enabled)
            _REBUILD_WRAP_CACHE[wrap_enabled] = wrap_fn
        scratch = Path(scratch_str)
        if auto_insert:
            continuation_doc = story_apply.rebuild(
                Path(source_str), scratch, binding, addresses, restored, wrap_fn,
                sid=sid, auto_insert_box=True, return_continuation_doc=True,
                wrap_enabled=bool(wrap_enabled),
            )
            diagnostics = None
        else:
            diagnostics = story_apply.rebuild(
                Path(source_str), scratch, binding, addresses, restored, wrap_fn,
                sid=sid, wrap_enabled=bool(wrap_enabled),
            )
            continuation_doc = None
        final_sha = worker.digest(scratch.read_bytes())
        temp_reg_str = None
        if continuation_doc is not None:
            temp_reg = scratch.with_suffix(".pa04reg.json")
            continuation_box.save_artificial_box_registry_entry(
                temp_reg, final_sha, continuation_doc, source_path=dest_str, is_bundle=True,
            )
            temp_reg_str = str(temp_reg)
        return sid, diagnostics, final_sha, temp_reg_str, None
    except Exception as exc:  # noqa: BLE001
        return sid, None, None, None, str(exc)


def inspect_installed_bundle_worker(
    task: tuple[str, str, str, str | None, tuple[int, int] | None, str | None, str | None],
) -> tuple[Any, str | None]:
    """Inspect one installed bundle inside a worker process for Tool 1 & Tool 2 Audits."""
    from types import SimpleNamespace
    from .installed_bundles import inspect_file
    from .story_family import FAMILIES

    family_name, sid, path_str, registry_str, source_stat, source_md5, expected_sha = task
    try:
        item = SimpleNamespace(family=FAMILIES[family_name], sid=sid)
        source = (
            SimpleNamespace(stat=source_stat, md5=source_md5)
            if source_stat is not None
            else None
        )
        reg = Path(registry_str) if registry_str else None
        view = inspect_file(item, Path(path_str), reg, source=source, expected=expected_sha)
        return view, None
    except Exception as exc:  # noqa: BLE001
        return None, str(exc)


def init_validate_worker(glossary_path_str: str, run_id: str, job_dir_str: str) -> None:
    """Initialize Glossary v4 snapshot once per spawned job-validation worker process."""
    from .glossary_v4 import load as load_glossary

    _VALIDATE_STATE.clear()
    _VALIDATE_STATE["glossary"] = load_glossary(Path(glossary_path_str))
    _VALIDATE_STATE["run"] = run_id
    _VALIDATE_STATE["job_dir"] = Path(job_dir_str)


def validate_episode_worker(
    task: tuple[str, dict[str, Any], str, list[dict[str, str]] | None],
) -> str:
    """Validate one private job episode in a dedicated worker process (true 24-core parallelism)."""
    from . import story_config as config, story_worker as worker
    from .glossary_v4 import Assignment
    from .story_files import StoryError
    from .story_packet import narrative_packet, sources

    MAX_STATE = 2 * 1024 * 1024
    sid, binding, agent_pkt_str, arc_overview = task
    glossary = _VALIDATE_STATE["glossary"]
    run = _VALIDATE_STATE["run"]
    job = _VALIDATE_STATE["job_dir"]
    try:
        fields_raw = config.checked(job / f"{sid}.json").read_bytes()
        fields = worker.decode(fields_raw)["fields"]
        pkt_raw = config.checked(job / f"{sid}.packet").read_bytes()
        packet = worker.decode(pkt_raw)
        path = config.checked(job / f"{sid}.state")
        if not path.is_file() or path.stat().st_size > MAX_STATE:
            raise ValueError("invalid private state")
        state = path.read_bytes().decode()
        assignment = Assignment.from_state(glossary, state, expected_digest=binding["state"])
        pkt_canon = worker.encode(packet)
        if agent_pkt_str:
            agent = config.checked(Path(agent_pkt_str))
            if agent.exists():
                agent_raw = agent.read_bytes()
                if agent_raw != pkt_raw and worker.encode(worker.decode(agent_raw)) != pkt_canon:
                    raise ValueError("agent packet changed")
        if binding["file"] == sid:
            has_box = any("box" in line for line in packet.get("lines", {}).values())
            projection = narrative_packet(assignment, fields, state, include_box=has_box)
            projection.update(episode=sid, run=run)
            if "arc_overview" in packet and arc_overview is not None:
                projection["arc_overview"] = arc_overview
            expected = worker.encode(projection)
        else:
            expected = assignment.payload().encode()
        if (
            worker.digest(worker.encode(fields)) != binding["addresses"]
            or worker.digest(pkt_canon) != binding["packet"]
            or expected != pkt_canon
            or packet["lines"].keys() != sources(fields).keys()
        ):
            raise ValueError("packet or addresses changed")
        return sid
    except (KeyError, TypeError, OSError, ValueError, StoryError) as exc:
        raise ValueError(f"{run}/{sid}: cannot replay job: {exc}") from exc


def parse_integrity_bundle_worker(
    task: tuple[str, str, str, str | None, str | None, str | None, str | None, tuple | None, bool],
) -> tuple[str, int, Any, bool, str, Any, str]:
    """Open and parse installed + CDN bundles in a dedicated worker process (24-core UnityPy)."""
    from types import SimpleNamespace
    from .installed_bundles import InvalidContainer, inspect_file, read
    from .story_family import FAMILIES

    family_name, sid, path_str, registry_str, src_path_str, src_version, src_md5, src_stat, src_listed = task
    family = FAMILIES[family_name]
    item = SimpleNamespace(family=family, sid=sid)
    reg = Path(registry_str) if registry_str else None
    original = view = None
    cdn_warning = local_err = sha = ""
    size = 0
    invalid_container = False

    if src_path_str:
        try:
            if not src_stat:
                raise ValueError("cdn_missing")
            if not src_listed:
                raise ValueError(f"{sid} absent from TruthVersion {src_version}")
            if not src_version or not src_md5:
                raise ValueError("JP coverage unverified: missing pinned manifest digest")
            source = SimpleNamespace(path=Path(src_path_str), version=src_version, md5=src_md5, stat=src_stat, listed=src_listed)
            orig = inspect_file(item, Path(src_path_str), source=source)
            if orig.hazards:
                raise ValueError("Unsafe CDN content: " + ", ".join(orig.hazards))
            original = orig
        except Exception as exc:  # noqa: BLE001
            cdn_warning = str(exc)

    try:
        raw, sha = read(Path(path_str))
        size = len(raw)
        view = inspect_file(item, Path(path_str), reg, expected=sha)
    except Exception as exc:  # noqa: BLE001
        invalid_container = isinstance(exc, InvalidContainer)
        local_err = f"PARSE_ERROR: {exc}"

    return sha, size, view, invalid_container, local_err, original, cdn_warning
