#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mecab.runtime — App-owned async MeCab coordinator, live S1 consent & LRU cache (DEC-26).

Design guarantees:
- Short non-I/O _state_lock never held during subprocess or tagger I/O.
- Cache key isolates (text, resolved_backend, exe_identity, effective_dic_identity, charset, reading_target, wakati, ruby_scope)
  so cached results can NEVER leak across backend or executable identity changes.
- Retained probed metadata survives stop_worker() and 120 s idle timeouts for instant toggle OFF/ON hits,
  and automatically invalidates the LRU cache if a subsequent cold probe detects changed dic/charset.
- Deterministic shutdown() prevents in-flight workers from enqueuing callbacks after queue drain,
  preserving weakref.ref(app)() is None.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import replace
import queue
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from core.mecab.config import MecabConfig, MecabResult, MecabToken, canonical_mecab_identity
from core.mecab.formatter import format_mecab_text
from core.mecab.python_backend import PythonMecabBackend, detect_python_backend
from core.mecab.supervisor import MecabProbeMetadata, MecabSupervisor, RequestCancelledError

MAX_LRU_CACHE_SIZE = 512


class _SpawnHoldActiveError(RequestCancelledError):
    """Internal signal that a draft-edit spawn hold paused mecab.exe launches silently."""


class MecabRuntime:
    """App-owned coordinator for dual-backend MeCab tokenization and render-only caching."""

    def __init__(
        self,
        config: Optional[MecabConfig] = None,
        *,
        supervisor: Optional[MecabSupervisor] = None,
        python_backend: Optional[PythonMecabBackend] = None,
        cache_size: int = MAX_LRU_CACHE_SIZE,
    ) -> None:
        self._state_lock = threading.RLock()
        self._work_cond = threading.Condition(self._state_lock)

        self._config: MecabConfig = MecabConfig()
        self._config_epoch: int = 0
        self._stop_epoch: int = 0
        self._dispatch_epoch: int = 0
        self._exe_trusted: bool = False
        self._exe_trusted_identity: str = ""
        self._spawn_holds: Set[object] = set()
        self._python_backend_probe: Optional[Tuple[bool, str]] = None

        # Retained metadata for the last probed exe_identity (survives stop_worker & 120 s idle)
        self._last_probed_identity: str = ""
        self._last_probed_dic: str = ""
        self._last_probed_charset: str = ""

        self._cache_maxsize = max(16, int(cache_size))
        self._lru_cache: "OrderedDict[Tuple[Any, ...], MecabResult]" = OrderedDict()

        # Latest-wins per-slot pending map + completion queue drained on the UI thread
        self._pending_slots: "OrderedDict[str, Tuple[Any, ...]]" = OrderedDict()
        self._completed_queue: "queue.Queue[Tuple[Callable[[MecabResult], None], MecabResult]]" = queue.Queue()
        self._in_flight_count: int = 0
        self._active_job_cancel: Optional[threading.Event] = None
        self._active_callback: Optional[Callable[[MecabResult], None]] = None
        self._shutting_down: bool = False
        self._worker_thread: Optional[threading.Thread] = None

        self.supervisor: MecabSupervisor = supervisor if supervisor is not None else MecabSupervisor()
        self.python_backend: PythonMecabBackend = (
            python_backend if python_backend is not None else PythonMecabBackend()
        )
        if config is not None:
            self.sync_from_config(config)

    @property
    def config(self) -> MecabConfig:
        with self._state_lock:
            return replace(self._config)

    @property
    def config_epoch(self) -> int:
        with self._state_lock:
            return self._config_epoch

    @property
    def dispatch_epoch(self) -> int:
        with self._state_lock:
            return self._dispatch_epoch

    @property
    def config_signature(self) -> Tuple[Any, ...]:
        with self._state_lock:
            return self._config.config_signature

    def sync_from_config(self, cfg: Optional[MecabConfig]) -> None:
        """Synchronize authoritative committed config and live S1 consent."""
        if cfg is None:
            return
        new_cfg = MecabConfig.from_dict(cfg.to_dict())
        new_ident = new_cfg.current_identity
        new_trusted = new_cfg.is_exe_trusted
        py_probe = detect_python_backend()

        should_stop_worker = False
        with self._state_lock:
            prev_ident = self._config.current_identity
            prev_trusted = self._exe_trusted
            prev_backend = self._config.backend

            if new_ident != self._last_probed_identity:
                self._last_probed_identity = ""
                self._last_probed_dic = ""
                self._last_probed_charset = ""
                self._lru_cache.clear()

            if (
                (prev_trusted and not new_trusted)
                or (prev_ident and prev_ident != new_ident)
                or (prev_backend != "python" and new_cfg.backend == "python")
            ):
                should_stop_worker = True

            self._config = new_cfg
            self._exe_trusted = new_trusted
            self._exe_trusted_identity = new_ident if new_trusted else ""
            self._python_backend_probe = py_probe
            self._config_epoch += 1
            self._dispatch_epoch += 1

        if should_stop_worker:
            self.stop_worker(reason="MeCab config changed or consent revoked")

    def set_spawn_hold(self, token: object, held: bool) -> None:
        """Pause/resume mecab.exe spawns during Options draft path edits without mutating committed consent."""
        stop_now = False
        with self._state_lock:
            if held:
                if token not in self._spawn_holds:
                    self._spawn_holds.add(token)
                    self._dispatch_epoch += 1
                stop_now = True
            else:
                if token in self._spawn_holds:
                    self._spawn_holds.discard(token)
                    self._dispatch_epoch += 1
        if stop_now:
            self.supervisor.stop_worker(reason="Options draft path edit hold")

    def require_exe_consent(self, expected_identity: Optional[str] = None) -> None:
        """Verify live S1 consent, non-shutdown, and absence of draft-edit spawn holds (fail closed)."""
        with self._state_lock:
            if self._shutting_down:
                raise RequestCancelledError("MeCab runtime is shutting down.")
            if self._spawn_holds:
                raise _SpawnHoldActiveError("MeCab executable launch paused while editing settings.")
            cur_ident = self._config.current_identity
            if not (
                self._exe_trusted
                and self._config.is_exe_trusted
                and cur_ident
                and self._exe_trusted_identity == cur_ident
            ):
                raise ValueError(
                    "Supervised mecab.exe requires saved user trust in Options -> MTL & XUAT Settings -> MeCab Furigana."
                )
            if expected_identity is not None and expected_identity != cur_ident:
                raise ValueError("MeCab executable target changed; saved trust no longer matches.")

    def _detect_python_backend_locked(self) -> Tuple[bool, str]:
        """Return cached detect_python_backend() probe under _state_lock (refreshed on sync_from_config)."""
        if self._python_backend_probe is None:
            self._python_backend_probe = detect_python_backend()
        return self._python_backend_probe

    def _resolve_backend_locked(self) -> Tuple[str, str]:
        """Return (resolved_backend, hint_or_error). Must be called under _state_lock."""
        cfg = self._config
        mode = cfg.backend
        if mode == "python":
            ok, _ = self._detect_python_backend_locked()
            if ok:
                return "python", ""
            return "none", "Python MeCab backend selected, but neither 'fugashi' nor 'MeCab' is installed."

        if mode == "mecab_exe":
            if self._spawn_holds:
                return "held", ""
            if cfg.current_identity and self._exe_trusted and self._exe_trusted_identity == cfg.current_identity:
                return "mecab_exe", ""
            if not cfg.exe_path:
                return "none", "mecab.exe path is not configured (Options -> MTL & XUAT Settings -> MeCab Furigana)."
            return "none", "Trust and save mecab.exe in Options -> MTL & XUAT Settings -> MeCab Furigana."

        # mode == "auto"
        if cfg.current_identity and self._exe_trusted and self._exe_trusted_identity == cfg.current_identity:
            if self._spawn_holds:
                return "held", ""
            return "mecab_exe", ""
        ok, _ = self._detect_python_backend_locked()
        if ok:
            return "python", ""
        if cfg.exe_path and not cfg.is_exe_trusted:
            return "none", "Trust and save mecab.exe in Options -> MTL & XUAT Settings, or install fugashi."
        return "none", "Configure mecab.exe in Options -> MTL & XUAT Settings, or install fugashi."

    def _cache_key_for_locked(
        self,
        text: str,
        resolved_backend: str,
        reading_target: str,
        *,
        wakati: Optional[bool] = None,
        ruby_scope: Optional[str] = None,
        exe_identity: str = "",
        probed_dic: str = "",
        probed_charset: str = "",
    ) -> Optional[Tuple[Any, ...]]:
        """Use the job snapshot on insertion and the current settings on lookup."""
        presentation = (
            reading_target,
            self._config.wakati if wakati is None else wakati,
            self._config.ruby_scope if ruby_scope is None else ruby_scope,
        )
        if resolved_backend == "python":
            return (text, "python", "", "", "utf-8", *presentation)
        if resolved_backend == "mecab_exe":
            if not exe_identity or not probed_dic or not probed_charset:
                return None
            return (text, "mecab_exe", exe_identity, probed_dic, probed_charset, *presentation)
        return None

    def get_cached(self, text: str) -> Optional[MecabResult]:
        """Non-blocking O(1) UI-thread cache lookup; returns None on miss or unprobed target."""
        original = str(text or "")
        with self._state_lock:
            resolved, _ = self._resolve_backend_locked()
            target = self._config.reading_target
            if resolved == "mecab_exe":
                exe_ident = self._config.current_identity
                if self._last_probed_identity != exe_ident:
                    return None
                key = self._cache_key_for_locked(
                    original,
                    "mecab_exe",
                    target,
                    exe_identity=exe_ident,
                    probed_dic=self._last_probed_dic,
                    probed_charset=self._last_probed_charset,
                )
            elif resolved == "python":
                key = self._cache_key_for_locked(original, "python", target)
            else:
                return None
            if key is None:
                return None
            hit = self._lru_cache.get(key)
            if hit is not None:
                self._lru_cache.move_to_end(key)
            return hit

    def _put_cached_locked(self, key: Tuple[Any, ...], result: MecabResult) -> None:
        self._lru_cache[key] = result
        self._lru_cache.move_to_end(key)
        while len(self._lru_cache) > self._cache_maxsize:
            self._lru_cache.popitem(last=False)

    def _record_probe_metadata_locked(self, exe_ident: str, meta: MecabProbeMetadata) -> None:
        """Retain probed (dic, charset) for exe_ident; invalidate LRU if external mecabrc changed."""
        if (
            self._last_probed_identity == exe_ident
            and self._last_probed_dic
            and (self._last_probed_dic != meta.effective_dic_identity or self._last_probed_charset != meta.charset)
        ):
            self._lru_cache.clear()
        self._last_probed_identity = exe_ident
        self._last_probed_dic = meta.effective_dic_identity
        self._last_probed_charset = meta.charset

    def _check_job_active(
        self,
        cancel_event: Optional[threading.Event],
        expected_stop_epoch: Optional[int],
    ) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise RequestCancelledError("MeCab request cancelled.")
        with self._state_lock:
            if self._shutting_down:
                raise RequestCancelledError("MeCab runtime is shutting down.")
            if expected_stop_epoch is not None and self._stop_epoch != expected_stop_epoch:
                raise RequestCancelledError("MeCab worker stopped.")

    def _tokenize_sync_internal(
        self,
        text: str,
        *,
        cancel_event: Optional[threading.Event] = None,
        expected_stop_epoch: Optional[int] = None,
    ) -> Tuple[MecabResult, Optional[Tuple[Any, ...]]]:
        """Run tokenization off the UI thread and return (MecabResult, cache_key_or_None)."""
        original = str(text or "")
        if cancel_event is not None and cancel_event.is_set():
            raise RequestCancelledError("MeCab request cancelled.")
        with self._state_lock:
            if self._shutting_down:
                raise RequestCancelledError("MeCab runtime is shutting down.")
            if expected_stop_epoch is not None and self._stop_epoch != expected_stop_epoch:
                raise RequestCancelledError("MeCab worker stopped.")
            cfg = self.config
            resolved, err_hint = self._resolve_backend_locked()
            exe_ident = cfg.current_identity
            target = cfg.reading_target

        if resolved == "held":
            raise _SpawnHoldActiveError("MeCab launch paused during settings edit.")

        if resolved == "none":
            return (
                MecabResult(
                    tokens=(MecabToken(surface=original),) if original else (),
                    inline_text=original,
                    clean_text=original,
                    backend_used="none",
                    reading_target=target,
                    error=err_hint,
                ),
                None,
            )

        if resolved == "python":
            used_kind = ["python"]

            def _py_line(chunk: str) -> List[Tuple[str, str]]:
                self._check_job_active(cancel_event, expected_stop_epoch)
                rows, kind = self.python_backend.tokenize_line(chunk)
                used_kind[0] = kind
                return rows

            res = format_mecab_text(
                original,
                _py_line,
                reading_target=target,
                wakati=cfg.wakati,
                ruby_scope=cfg.ruby_scope,
                charset="utf-8",
                backend_used=used_kind[0],
            )
            if res.backend_used != used_kind[0]:
                res = MecabResult(
                    tokens=res.tokens,
                    inline_text=res.inline_text,
                    clean_text=res.clean_text,
                    backend_used=used_kind[0],
                    reading_target=res.reading_target,
                    error=None,
                )
            with self._state_lock:
                key = self._cache_key_for_locked(
                    original, "python", target, wakati=cfg.wakati, ruby_scope=cfg.ruby_scope,
                )
            return res, key

        # resolved == "mecab_exe"
        def _consent_checker() -> None:
            self._check_job_active(cancel_event, expected_stop_epoch)
            self.require_exe_consent(expected_identity=exe_ident)

        # Always verify warm worker / cold -D charset via ensure_worker_ready() (fast-path when warm)
        # before chunking/CP932 splitting so external mecabrc charset changes never fail on stale charset.
        probed_meta: List[Optional[MecabProbeMetadata]] = [None]
        meta = self.supervisor.ensure_worker_ready(
            cfg.exe_path,
            cfg.dic_dir,
            consent_checker=_consent_checker,
            cancel_event=cancel_event,
        )
        probed_meta[0] = meta
        active_charset = meta.charset
        with self._state_lock:
            self._record_probe_metadata_locked(exe_ident, meta)

        def _exe_line(chunk: str) -> List[Tuple[str, str]]:
            rows, meta = self.supervisor.tokenize_line(
                chunk,
                cfg.exe_path,
                cfg.dic_dir,
                consent_checker=_consent_checker,
                cancel_event=cancel_event,
            )
            probed_meta[0] = meta
            return rows

        res = format_mecab_text(
            original,
            _exe_line,
            reading_target=target,
            wakati=cfg.wakati,
            ruby_scope=cfg.ruby_scope,
            charset=active_charset or "utf-8",
            backend_used="mecab_exe",
        )

        # If text had no plain spans (e.g. tags/newlines only), meta still comes from initial probe or retained meta
        final_meta = probed_meta[0]
        with self._state_lock:
            if final_meta is not None:
                self._record_probe_metadata_locked(exe_ident, final_meta)
            key = (
                self._cache_key_for_locked(
                    original,
                    "mecab_exe",
                    target,
                    wakati=cfg.wakati,
                    ruby_scope=cfg.ruby_scope,
                    exe_identity=exe_ident,
                    probed_dic=self._last_probed_dic,
                    probed_charset=self._last_probed_charset,
                )
                if self._last_probed_identity == exe_ident
                else None
            )
        return res, key

    def _ensure_worker_started_locked(self) -> None:
        if self._shutting_down:
            return
        if self._worker_thread is not None and self._worker_thread.is_alive():
            return
        th = threading.Thread(target=self._worker_loop, name="MisoraMecabRuntimeWorker", daemon=True)
        self._worker_thread = th
        th.start()

    def request_async(
        self,
        slot_key: str,
        text: str,
        callback: Callable[[MecabResult], None],
    ) -> Optional[MecabResult]:
        """Return cached MecabResult immediately on hit, or queue latest-wins async tokenization."""
        hit = self.get_cached(text)
        if hit is not None:
            return hit

        with self._state_lock:
            if self._shutting_down:
                return None
            epoch = self._config_epoch
            stop_epoch = self._stop_epoch
            self._pending_slots[str(slot_key)] = (str(text or ""), callback, epoch, stop_epoch)
            self._pending_slots.move_to_end(str(slot_key))
            self._ensure_worker_started_locked()
            self._work_cond.notify()
        return None

    def _worker_loop(self) -> None:
        while True:
            callback: Optional[Callable[[MecabResult], None]] = None
            text = ""
            req_epoch = 0
            req_stop_epoch = 0
            job_cancel: Optional[threading.Event] = None
            in_flight_inc = False
            try:
                with self._state_lock:
                    while not self._shutting_down and not self._pending_slots:
                        self._work_cond.wait(timeout=0.5)
                    if self._shutting_down:
                        return
                    _slot_key, item = self._pending_slots.popitem(last=False)
                    if len(item) == 4:
                        text, callback, req_epoch, req_stop_epoch = item
                    else:
                        text, callback, req_epoch = item
                        req_stop_epoch = self._stop_epoch
                    del item
                    if req_stop_epoch != self._stop_epoch:
                        self._dispatch_epoch += 1
                        continue
                    job_cancel = threading.Event()
                    self._active_job_cancel = job_cancel
                    self._active_callback = callback
                    callback = None
                    self._in_flight_count += 1
                    in_flight_inc = True

                # Re-check cache in case an earlier queued item populated the same text
                hit = self.get_cached(text)
                if hit is not None:
                    result: Optional[MecabResult] = hit
                    cache_key = None
                else:
                    try:
                        result, cache_key = self._tokenize_sync_internal(
                            text,
                            cancel_event=job_cancel,
                            expected_stop_epoch=req_stop_epoch,
                        )
                    except (_SpawnHoldActiveError, RequestCancelledError):
                        result = None
                        cache_key = None
                        with self._state_lock:
                            self._dispatch_epoch += 1
                    except Exception as exc:
                        with self._state_lock:
                            if self._stop_epoch != req_stop_epoch or job_cancel.is_set():
                                result = None
                                self._dispatch_epoch += 1
                            else:
                                target = self._config.reading_target
                                result = MecabResult(
                                    tokens=(MecabToken(surface=text),) if text else (),
                                    inline_text=text,
                                    clean_text=text,
                                    backend_used="error",
                                    reading_target=target,
                                    error=str(exc),
                                )
                        cache_key = None

                with self._state_lock:
                    if self._active_job_cancel is job_cancel:
                        self._active_job_cancel = None
                        callback, self._active_callback = self._active_callback, None
                    self._in_flight_count = max(0, self._in_flight_count - 1)
                    in_flight_inc = False
                    # Atomically guard enqueue against shutdown(), stop_worker(), and stale config epochs!
                    if self._shutting_down or result is None or self._stop_epoch != req_stop_epoch or job_cancel.is_set():
                        continue
                    if cache_key is not None and result.error is None and self._config_epoch == req_epoch:
                        self._put_cached_locked(cache_key, result)
                    if callback is not None:
                        self._completed_queue.put((callback, result))
            finally:
                if in_flight_inc or job_cancel is not None:
                    with self._state_lock:
                        if job_cancel is not None and self._active_job_cancel is job_cancel:
                            self._active_job_cancel = None
                            self._active_callback = None
                        if in_flight_inc:
                            self._in_flight_count = max(0, self._in_flight_count - 1)
                # Ensure closure/widget references are never retained across idle waits.
                callback = None

    def has_pending_work(self) -> bool:
        """Return True while any job is queued, in flight, or waiting to be drained."""
        with self._state_lock:
            return bool(self._pending_slots or self._in_flight_count > 0 or not self._completed_queue.empty())

    def drain_completed(self) -> List[Tuple[Callable[[MecabResult], None], MecabResult]]:
        """Drain all completed (callback, result) pairs for UI-thread dispatch."""
        items: List[Tuple[Callable[[MecabResult], None], MecabResult]] = []
        while True:
            try:
                items.append(self._completed_queue.get_nowait())
            except queue.Empty:
                break
        return items

    def stop_worker(self, reason: str = "") -> None:
        """Stop supervised mecab.exe and fence queued/active work while retaining metadata and LRU cache."""
        with self._state_lock:
            self._stop_epoch += 1
            self._dispatch_epoch += 1
            self._pending_slots.clear()
            self._active_callback = None
            if self._active_job_cancel is not None:
                self._active_job_cancel.set()
        self.supervisor.stop_worker(reason=reason)

    def test_configuration(
        self,
        cancel_event: Optional[threading.Event] = None,
    ) -> Tuple[bool, str]:
        """Pure-Python diagnostic test against committed runtime config (safe for background thread)."""
        sample_a = "新しい物語が始まる"
        sample_b = "食べた"
        try:
            t0 = time.perf_counter()
            res_a, _ = self._tokenize_sync_internal(sample_a, cancel_event=cancel_event)
            t1 = time.perf_counter()
            if res_a.error:
                return False, res_a.error
            res_b, _ = self._tokenize_sync_internal(sample_b, cancel_event=cancel_event)
            t2 = time.perf_counter()
            if res_b.error:
                return False, res_b.error

            cold_ms = (t1 - t0) * 1000.0
            warm_ms = (t2 - t1) * 1000.0
            with self._state_lock:
                charset = self._last_probed_charset if res_a.backend_used == "mecab_exe" else "utf-8"
            return (
                True,
                f"OK ({res_a.backend_used}, {charset}) · {res_a.inline_text} / {res_b.inline_text} "
                f"({cold_ms:.1f} ms / {warm_ms:.1f} ms)",
            )
        except RequestCancelledError:
            return False, "Test cancelled."
        except Exception as exc:
            return False, str(exc)

    def shutdown(self) -> None:
        """Fence delivery immediately. Native cleanup may outlive the join budget."""
        deadline = time.monotonic() + 1.5
        with self._state_lock:
            if self._shutting_down:
                return
            self._shutting_down = True
            self._stop_epoch += 1
            self._dispatch_epoch += 1
            self._exe_trusted = False
            self._exe_trusted_identity = ""
            self._spawn_holds.clear()
            self._pending_slots.clear()
            self._active_callback = None
            if self._active_job_cancel is not None:
                self._active_job_cancel.set()
            self._lru_cache.clear()
            worker = self._worker_thread
            self._work_cond.notify_all()

        # Drain completion queue to immediately release any callback/widget refs
        self.drain_completed()

        def release(backend):
            try:
                backend.shutdown()
            except Exception:
                pass

        # A native binding can hold its lock indefinitely. Start both cleanups
        # independently and share one deadline with the translation worker.
        cleaners = [threading.Thread(target=release, args=(backend,), daemon=True)
                    for backend in (self.supervisor, self.python_backend)]
        for thread in cleaners:
            thread.start()
        for thread in [worker, *cleaners]:
            if thread is not None and thread is not threading.current_thread() and thread.is_alive():
                thread.join(timeout=max(0.0, deadline - time.monotonic()))

        # Second drain after join guarantees zero straggler callbacks remain
        self.drain_completed()
        with self._state_lock:
            self._worker_thread = None
