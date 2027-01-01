"""Batch translation with document identity and cancellation guards."""

from __future__ import annotations

import queue
import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING, Any, List, Optional, Union

from assets.icon import apply_window_icon
from core.mtl_engine import MTLConfig, MTL_ENGINES, _call_with_supported_kwargs
from core.story_ast import game_to_xuat
from core.undo_journal import BoxEditDelta
from ui import xuat_cache
from ui.dialogs.common import safe_grab_release
from ui.theme_utils import best_contrast_fg

from .mtl_assistant_dialog import (
    _safe_inst_get,
    _resolve_get_box_uid,
    _resolve_hash_mtl_source,
    _resolve_mtl_engine,
    _resolve_norm_meta_path_key,
    _prepare_sources,
)

if TYPE_CHECKING:
    from misora import MisoraApp


class BatchTranslateDialog(tk.Toplevel):
    """Dialog for automated batch translation of an entire story bundle."""
    def __init__(self, parent: "MisoraApp"):
        super().__init__(parent)
        self.app = parent
        self.title("Batch Translate Story")
        self.geometry("560x420")
        self.minsize(500, 380)
        self.transient(parent)

        t = self.app.theme
        self.configure(bg=t["bg_panel"])
        apply_window_icon(self)

        fg_panel = best_contrast_fg(t["bg_panel"])

        self._cache_skipped = self._cache_stale = self._cache_fallbacks = 0
        self._cancelled = False
        self._is_running = False
        self._batch_open: bool = False
        self._close_requested: bool = False
        self._poll_job: Optional[str] = None
        self._target_doc: Optional[Any] = None
        self._target_doc_id: Optional[int] = None
        self._target_file_path: Optional[Union[str, Path]] = None
        self._target_norm_path: str = ""
        self._applied_count: int = 0
        self._aborted_doc_mismatch: bool = False
        self.worker_queue: queue.Queue = queue.Queue()

        content = tk.Frame(self, bg=t["bg_panel"], padx=18, pady=12)
        content.pack(fill="both", expand=True)

        tk.Label(content, text="Batch Translation", font=("Segoe UI", 12, "bold"), bg=t["bg_panel"], fg=t["misora_pink"]).pack(anchor="w", pady=(0, 6))

        # Engine
        r_eng = tk.Frame(content, bg=t["bg_panel"])
        r_eng.pack(fill="x", pady=4)
        tk.Label(r_eng, text="Translation Engine:", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=fg_panel, width=18, anchor="w").pack(side="left")
        self.var_engine = tk.StringVar(master=self, value=self.app.mtl_config.active_engine)
        cb_eng = ttk.Combobox(r_eng, textvariable=self.var_engine, values=MTL_ENGINES, state="readonly", width=25)
        cb_eng.pack(side="left")

        # Scope
        sec_scope = tk.LabelFrame(content, text="Scope & Filter", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["misora_pink"], padx=10, pady=6)
        sec_scope.pack(fill="x", pady=6)

        self.var_scope = tk.StringVar(master=self, value="untranslated")
        tk.Radiobutton(sec_scope, text="Untranslated Only (Contains Japanese characters)", variable=self.var_scope, value="untranslated", bg=t["bg_panel"], fg=fg_panel, selectcolor=t["bg_dark"]).pack(anchor="w")
        tk.Radiobutton(sec_scope, text="All Boxes in Story", variable=self.var_scope, value="all", bg=t["bg_panel"], fg=fg_panel, selectcolor=t["bg_dark"]).pack(anchor="w")
        tk.Radiobutton(sec_scope, text=f"From Current Box ({self.app.current_box_idx + 1}) to End", variable=self.var_scope, value="from_current", bg=t["bg_panel"], fg=fg_panel, selectcolor=t["bg_dark"]).pack(anchor="w")

        # Rate Limit Delay
        r_del = tk.Frame(content, bg=t["bg_panel"])
        r_del.pack(fill="x", pady=4)
        tk.Label(r_del, text="Delay between requests (sec):", bg=t["bg_panel"], fg=fg_panel).pack(side="left")
        self.var_delay = tk.DoubleVar(master=self, value=0.3)
        sp_del = ttk.Spinbox(r_del, from_=0.0, to=5.0, increment=0.1, textvariable=self.var_delay, width=6)
        sp_del.pack(side="left", padx=6)

        # Progress bar
        self.progress = ttk.Progressbar(content, orient="horizontal", mode="determinate")
        self.progress.pack(fill="x", pady=(12, 4))

        self.lbl_status = tk.Label(content, text="Ready to start batch translation.", font=("Segoe UI", 9), bg=t["bg_panel"], fg=t["fg_muted"], anchor="w")
        self.lbl_status.pack(fill="x", pady=2)

        # Bottom Buttons
        btn_bar = tk.Frame(self, bg=t["bg_panel"], padx=18, pady=12)
        btn_bar.pack(fill="x", side="bottom")

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Escape>", lambda _e=None: self._on_close())

        self.btn_close = ttk.Button(btn_bar, text="Close", style="TButton", command=self._on_close)
        self.btn_close.pack(side="right", padx=4)

        self.btn_start = ttk.Button(btn_bar, text="Start Batch", style="Pink.TButton", command=self._start_batch)
        self.btn_start.pack(side="right", padx=4)
        from ui.modal_grab import acquire_modal
        acquire_modal(self)

    def _end_undo_batch(self) -> None:
        """Close open undo batch strictly once on the UI main thread (BUG-14)."""
        if getattr(self, "_batch_open", False):
            self._batch_open = False
            try:
                self.app.undo_journal.end_batch()
            except Exception as exc:
                self.app.logger.warning("MTL", f"end_batch error: {exc}")

    def _is_target_doc_active(
        self,
        msg_norm_path: Optional[str] = None,
        msg_doc_id: Optional[int] = None,
    ) -> bool:
        """Verify target document object identity and canonical path still match active document."""
        active_doc = getattr(self.app, "current_doc", None)
        if active_doc is None or self._target_doc is None or active_doc is not self._target_doc:
            return False
        expected_doc_id = self._target_doc_id if msg_doc_id is None else msg_doc_id
        if expected_doc_id is not None and id(active_doc) != expected_doc_id:
            return False
        active_fp = getattr(self.app, "current_file_path", None)
        active_norm = _resolve_norm_meta_path_key(self.app, active_fp) if active_fp else ""
        expected_norm = self._target_norm_path if msg_norm_path is None else msg_norm_path
        return active_norm == expected_norm

    def _schedule_poll(self):
        if self._poll_job:
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None
        if self.winfo_exists():
            self._poll_job = self.after(50, self._poll_worker_queue)

    def _on_close(self):
        cancel = getattr(self, "_worker_cancel", None)
        if cancel is not None:
            cancel.set()
        if self._is_running and self._poll_job:
            self._cancelled = True
            self._close_requested = True
            try:
                self.withdraw()
            except Exception:
                pass
            return

        if self._poll_job:
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None

        self._end_undo_batch()
        safe_grab_release(self)
        if self.winfo_exists():
            self.destroy()

    def destroy(self) -> None:
        cancel = getattr(self, "_worker_cancel", None)
        if cancel is not None:
            cancel.set()
        self._cancelled = True
        self._is_running = False
        self._end_undo_batch()
        safe_grab_release(self)
        if getattr(self, "_poll_job", None):
            try:
                self.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None
        for attr in ("var_engine", "var_scope", "var_delay", "_target_doc"):
            if hasattr(self, attr):
                setattr(self, attr, None)
        try:
            super().destroy()
        except tk.TclError:
            pass

    def _start_batch(self):
        if self._is_running or vars(self).get("_refresh_owner"):
            return
        doc = self.app.current_doc
        if not doc or not doc.boxes:
            messagebox.showwarning("No Story Open", "Open a story bundle or text file first.")
            return

        jp_regex = re.compile(r"[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]")
        scope = self.var_scope.get()
        targets: List[int] = []
        skipped_locked = 0

        for i, box in enumerate(doc.boxes):
            if scope == "from_current" and i < self.app.current_box_idx:
                continue
            if self.app.is_box_locked(i):
                skipped_locked += 1
                continue
            if scope == "untranslated":
                if jp_regex.search(box.clean_text):
                    targets.append(i)
            else:
                targets.append(i)

        if not targets:
            msg = "No boxes matching selected criteria."
            if skipped_locked > 0:
                msg += f" ({skipped_locked} locked boxes were skipped)"
            self.lbl_status.config(text=msg)
            messagebox.showinfo("Batch Complete", msg)
            return

        cfg = MTLConfig.from_dict(self.app.mtl_config.to_dict())
        cfg.active_engine = self.var_engine.get()
        cache_only = cfg.active_engine == xuat_cache.ENGINE
        _prepare_sources(self, targets, enabled=cfg.use_xuat_cache or cache_only,
                         proceed=lambda sources: self._begin_batch(doc, targets, skipped_locked, cfg, sources))

    def _begin_batch(self, doc, targets, skipped_locked, cfg, sources):
        if self._is_running:
            self.lbl_status.config(text="Batch already running.")
            return
        if cfg.active_engine != self.var_engine.get():
            self.lbl_status.config(text="Engine changed. Start the batch again.")
            return
        cache_only = cfg.active_engine == xuat_cache.ENGINE
        cfg.use_xuat_cache = False
        generation = vars(self.app).get("_xuat_index_cancel") if sources else None
        # Unresolved rows must never fall through to an external service.
        eligible = []
        unresolved = 0
        for i in targets:
            if self.app.is_box_locked(i):
                skipped_locked += 1
                continue
            source = sources.get(i)
            if source and source.row and source.row.value:
                eligible.append(i)
            elif not cache_only and not (source and source.match.rows):
                eligible.append(i)
            else:
                unresolved += 1
        self._cache_skipped = unresolved
        self._cache_fallbacks = sum(i in sources and not sources[i].match.registered for i in eligible)
        self._cache_stale = 0
        if not eligible:
            self.lbl_status.config(text="No resolved XUAT translations. Nothing applied.")
            return
        targets = eligible
        self._cancelled = False
        self._close_requested = False
        self.progress.config(maximum=len(targets), value=0)

        # Drain any stale messages from queue
        while not self.worker_queue.empty():
            try:
                self.worker_queue.get_nowait()
            except queue.Empty:
                break

        try:
            delay = float(self.var_delay.get())
            if not 0 <= delay <= 5:
                raise ValueError("Delay must be between 0 and 5 seconds.")
            plugin_runtime = _safe_inst_get(self.app, "_mtl_plugin_runtime", None)
            engine = _call_with_supported_kwargs(_resolve_mtl_engine(), cfg, plugin_runtime=plugin_runtime)
        except Exception as exc:
            self.btn_start.config(state="normal")
            self.lbl_status.config(text=f"Cannot start batch: {exc}")
            return

        # Snapshot target document identity & box provenance on UI thread (Rule 15 / MAP-017)
        target_doc = doc
        doc_obj_id = id(target_doc)
        target_file_path = getattr(self.app, "current_file_path", None)
        target_norm_path = _resolve_norm_meta_path_key(self.app, target_file_path) if target_file_path else ""
        self._target_doc = target_doc
        self._target_doc_id = doc_obj_id
        self._target_file_path = target_file_path
        self._target_norm_path = target_norm_path
        self._applied_count = 0
        self._aborted_doc_mismatch = False

        target_inputs = [
            (
                b_idx,
                _resolve_get_box_uid()(doc.boxes[b_idx]),
                doc.boxes[b_idx].speaker,
                doc.boxes[b_idx].clean_text,
                _resolve_hash_mtl_source()(doc.boxes[b_idx].clean_text),
                sources.get(b_idx),
            )
            for b_idx in targets
        ]

        cancel = self._worker_cancel = threading.Event()
        out_queue = self.worker_queue

        def worker():
            translated_count = 0
            try:
                for step, (b_idx, box_uid, spk, raw_text, pre_src_hash, source) in enumerate(target_inputs):
                    if cancel.is_set() or (generation and generation.is_set()):
                        break
                    raw_clean = raw_text.strip()
                    cached = source.row if source else None
                    if not raw_clean and not cached:
                        continue
                    src_input = raw_text if cfg.active_engine in ("ATLAS V14 (32-bit Bridge)", "Custom Offline CLI") else raw_clean
                    try:
                        res = (
                            cached.value
                            if cached
                            else _call_with_supported_kwargs(
                                engine.translate,
                                src_input,
                                config=cfg,
                                xuat_cache=None,
                                cancel_event=cancel,
                                plugin_runtime=plugin_runtime,
                            )
                        )
                        translated_count += 1
                        out_queue.put((
                            "progress",
                            step + 1,
                            b_idx,
                            spk,
                            raw_text,
                            res,
                            target_norm_path,
                            doc_obj_id,
                            box_uid,
                            pre_src_hash,
                            source,
                        ))
                    except Exception as exc:
                        out_queue.put(("error", step + 1, b_idx, str(exc)))

                    if not cached and delay > 0 and step < len(target_inputs) - 1:
                        cancel.wait(delay)
            finally:
                out_queue.put(("done", translated_count, skipped_locked))

        try:
            self.app.undo_journal.begin_batch(
                f"Batch Translate ({len(targets)} boxes)", file_path=str(target_file_path or ""),
            )
            self._batch_open = True
            self.btn_start.config(state="disabled")
            self._is_running = True
            self._schedule_poll()
            threading.Thread(target=worker, daemon=True).start()
        except Exception as exc:
            cancel.set()
            self._is_running = False
            if self._poll_job:
                self.after_cancel(self._poll_job)
                self._poll_job = None
            self._end_undo_batch()
            self.btn_start.config(state="normal")
            self.lbl_status.config(text=f"Cannot start batch: {exc}")

    def _poll_worker_queue(self):
        self._poll_job = None
        if not self.winfo_exists():
            return
        done_received = False
        final_count = 0
        final_skipped = 0
        logger = getattr(self.app, "logger", None)
        try:
            while True:
                msg = self.worker_queue.get_nowait()
                kind = msg[0]
                if kind == "progress":
                    if len(msg) >= 10:
                        _, step, b_idx, spk, old_tx, new_tx, msg_norm_path, msg_doc_id, box_uid, pre_src_hash = msg[:10]
                    else:
                        _, step, b_idx, spk, old_tx, new_tx = msg[:6]
                        msg_norm_path = self._target_norm_path
                        msg_doc_id = self._target_doc_id
                        box_uid = None
                        pre_src_hash = _resolve_hash_mtl_source()(old_tx)

                    if not self._is_target_doc_active(msg_norm_path, msg_doc_id):
                        if not self._aborted_doc_mismatch:
                            self._aborted_doc_mismatch = True
                            self._cancelled = True
                            self._worker_cancel.set()
                            if logger is not None:
                                logger.warning(
                                    "MTL",
                                    f"Batch translate aborted: active document changed from '{self._target_norm_path}' "
                                    f"(doc_id={self._target_doc_id}); discarding stale result for box #{b_idx + 1}.",
                                )
                            self._end_undo_batch()
                        continue

                    doc = self.app.current_doc
                    resolved_idx: Optional[int] = None
                    if doc and box_uid is not None:
                        resolved_idx = next(
                            (i for i, b in enumerate(doc.boxes) if _resolve_get_box_uid()(b) == box_uid),
                            None,
                        )
                    elif doc and 0 <= b_idx < len(doc.boxes):
                        resolved_idx = b_idx

                    if self.winfo_exists() and not self._close_requested:
                        self.progress.config(value=step)
                        disp_idx = resolved_idx if resolved_idx is not None else b_idx
                        self.lbl_status.config(
                            text=f"Translating Box {disp_idx + 1} ({step} / {self.progress['maximum']})..."
                        )

                    if resolved_idx is None:
                        if logger is not None:
                            logger.warning(
                                "MTL",
                                f"Batch translate skipped missing box uid={box_uid} (orig idx={b_idx}).",
                            )
                        continue

                    if self.app.is_box_locked(resolved_idx):
                        continue

                    source = msg[10] if len(msg) > 10 else None
                    if self._cancelled:
                        continue
                    if hasattr(self.app, "_flush_quick_edit_session"):
                        self.app._flush_quick_edit_session(sync_from_widget=False)
                    if not self._is_target_doc_active(msg_norm_path, msg_doc_id) or resolved_idx >= len(doc.boxes):
                        continue
                    target_box = doc.boxes[resolved_idx]
                    if box_uid is not None and _resolve_get_box_uid()(target_box) != box_uid:
                        continue
                    if source and not source.current(self.app, target_box):
                        self._cache_stale += 1
                        continue
                    if _resolve_hash_mtl_source()(target_box.clean_text) != pre_src_hash:
                        if logger is not None:
                            logger.warning(
                                "MTL",
                                f"Batch translate skipped stale box #{resolved_idx + 1} (uid={box_uid}): source changed in flight.",
                            )
                        continue

                    # Mutate AST first using live speaker & live text (S07 / BUG-13 / MAP-017)
                    live_spk = target_box.speaker
                    live_old_tx = target_box.clean_text
                    old_seg_texts = (
                        [game_to_xuat(s.text) for s in target_box.segs]
                        if len(target_box.segs) > 1
                        else None
                    )
                    try:
                        doc.inject_box(resolved_idx, live_spk, new_tx)
                        post_idx = resolved_idx
                        if box_uid is not None:
                            found_post = next(
                                (i for i, b in enumerate(doc.boxes) if _resolve_get_box_uid()(b) == box_uid),
                                None,
                            )
                            if found_post is not None:
                                post_idx = found_post
                        updated_box = doc.boxes[post_idx]
                        new_seg_texts = (
                            [game_to_xuat(s.text) for s in updated_box.segs]
                            if len(updated_box.segs) > 1
                            else None
                        )
                        applied_uid = box_uid if box_uid is not None else _resolve_get_box_uid()(updated_box)
                        try:
                            self.app.undo_journal.record(
                                BoxEditDelta(
                                    box_index=post_idx,
                                    old_speaker=live_spk,
                                    new_speaker=live_spk,
                                    old_text=live_old_tx,
                                    new_text=new_tx,
                                    file_path=str(self._target_file_path or ""),
                                    box_uid=applied_uid,
                                    source="mtl",
                                    old_seg_texts=old_seg_texts,
                                    new_seg_texts=new_seg_texts,
                                )
                            )
                        except Exception:
                            try:
                                doc.inject_box(post_idx, live_spk, live_old_tx, seg_texts=old_seg_texts)
                            except Exception as rb_exc:
                                if logger is not None:
                                    logger.warning(
                                        "MTL",
                                        f"Batch translate rollback failed for box #{post_idx + 1} (uid={box_uid}): {rb_exc}",
                                    )
                            raise
                        self.app._modified_boxes.add(post_idx)
                        if applied_uid is not None and hasattr(self.app, "_modified_box_uids"):
                            self.app._modified_box_uids.add(applied_uid)
                        self._applied_count += 1
                        if self._target_file_path:
                            self.app._mark_document_dirty(self._target_file_path)
                        else:
                            self.app.is_dirty = True
                        if applied_uid is not None and self._target_file_path and hasattr(self.app, "open_documents"):
                            open_k = (
                                self.app._find_open_doc_key(self._target_file_path)
                                if hasattr(self.app, "_find_open_doc_key")
                                else (self._target_file_path if self._target_file_path in self.app.open_documents else None)
                            )
                            if open_k is not None and open_k in self.app.open_documents:
                                self.app.open_documents[open_k].setdefault("modified_box_uids", set()).add(applied_uid)
                    except Exception as exc:
                        if logger is not None:
                            logger.exception(
                                f"MTL: Batch translate failed to apply box #{resolved_idx + 1} (uid={box_uid})",
                                exc,
                            )
                elif kind == "error":
                    _, step, b_idx, err_str = msg
                    if logger is not None:
                        logger.warning("MTL", f"Batch translate failed on box {b_idx}: {err_str}")
                elif kind == "done":
                    _, final_count, final_skipped = msg[:3]
                    done_received = True
                    break
        except queue.Empty:
            pass

        if done_received:
            self._is_running = False
            self._end_undo_batch()
            if self._applied_count > 0:
                if self._target_file_path:
                    self.app._mark_document_dirty(self._target_file_path)
                else:
                    self.app.is_dirty = True
                self.app._dirty_state_changed()
                if self._is_target_doc_active():
                    self.app._update_views()

            if self._close_requested:
                safe_grab_release(self)
                if self.winfo_exists():
                    self.destroy()
                return

            if self.winfo_exists():
                self.btn_start.config(state="normal")
                if self._aborted_doc_mismatch:
                    self.lbl_status.config(text="Batch aborted: active document changed.")
                else:
                    stat_txt = f"Completed: {self._applied_count} boxes translated."
                    toast_txt = f"✓ Batch translated {self._applied_count} boxes"
                    if final_skipped > 0:
                        stat_txt += f" ({final_skipped} locked boxes preserved)"
                        toast_txt += f" ({final_skipped} locked boxes preserved)"
                    if self._cache_skipped or self._cache_stale:
                        stat_txt += f" XUAT skipped {self._cache_skipped} unresolved, {self._cache_stale} stale."
                    if self._cache_fallbacks:
                        stat_txt += f" Current text used for {self._cache_fallbacks}."
                    self.lbl_status.config(text=stat_txt)
                    self.app.show_toast(toast_txt)
        elif self._is_running or self._close_requested:
            self._schedule_poll()
