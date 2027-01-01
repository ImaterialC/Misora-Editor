"""Machine translation dispatch, lock state, cancellation and result handling."""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from ui.legacy_seam import legacy_host as host


def _put_queue_cancellable(
    q: host.queue.Queue,
    item: Any,
    cancel_event: Optional[host.threading.Event] = None,
    legacy_flag_getter: Optional[Callable[[], bool]] = None,
) -> bool:
    """Put item into a bounded queue with cooperative cancellation on queue.Full (BUG-01)."""
    while True:
        cancelled = (cancel_event is not None and cancel_event.is_set()) or (
            legacy_flag_getter is not None and legacy_flag_getter()
        )
        try:
            q.put(item, timeout=0.05)
            return True
        except host.queue.Full:
            cancelled = (cancel_event is not None and cancel_event.is_set()) or (
                legacy_flag_getter is not None and legacy_flag_getter()
            )
            if cancelled:
                return False


def _hash_mtl_source(text: str) -> str:
    """Canonical SHA-256 hash helper for MTL source text identity matching (BUG-27)."""
    return host.hashlib.sha256((text or "").strip().encode("utf-8")).hexdigest()


def compute_stable_lock_key(box_ordinal: int, original_jp_text: str) -> Tuple[int, str]:
    """Compute stable lock identity (box_ordinal, sha256(original_jp_text)) (S06 / BUG-12 / Invariant 6)."""
    return (box_ordinal, host.hashlib.sha256(original_jp_text.encode("utf-8")).hexdigest())


def get_document_stable_locks(
    doc: Any,
    locked_uids: Set[int],
    original_jp_by_uid: Dict[int, str],
) -> List[Tuple[int, str]]:
    """Extract list of stable lock keys (box_ordinal, sha256(jp)) for locked boxes in doc."""
    if not doc or not getattr(doc, "boxes", None):
        return []
    stable_locks: List[Tuple[int, str]] = []
    for i, box in enumerate(doc.boxes):
        b_uid = host._get_box_uid(box)
        if b_uid is not None and b_uid in locked_uids:
            jp_text = original_jp_by_uid.get(b_uid, box.clean_text)
            stable_locks.append(host.compute_stable_lock_key(i, jp_text))
    return stable_locks


def restore_stable_locks(
    doc: Any,
    stable_locks: Iterable[Tuple[int, str]],
    original_jp_by_uid: Optional[Dict[int, str]] = None,
) -> Tuple[Set[int], List[Tuple[int, str]]]:
    """Restore stable lock keys against doc.boxes, returning (matched_uids, unresolved_locks) (S06 / BUG-12)."""
    matched_uids: Set[int] = set()
    unresolved: List[Tuple[int, str]] = []
    if not doc or not getattr(doc, "boxes", None):
        return matched_uids, list(stable_locks)

    orig_map = original_jp_by_uid or {}
    for ordinal, expected_hash in stable_locks:
        if 0 <= ordinal < len(doc.boxes):
            box = doc.boxes[ordinal]
            b_uid = host._get_box_uid(box)
            jp_text = orig_map.get(b_uid, box.clean_text)
            actual_hash = host.hashlib.sha256(jp_text.encode("utf-8")).hexdigest()
            if actual_hash == expected_hash:
                if b_uid is not None:
                    matched_uids.add(b_uid)
                continue
        unresolved.append((ordinal, expected_hash))
    return matched_uids, unresolved


def _cancel_mtl_box_requests(self) -> None:
    """Cancel in-flight single-box F8 and Dialogue drawer translation events."""
    from ui.mtl_drawer_helpers import disarm
    disarm(self)
    self_vars = vars(self) if hasattr(self, "__dict__") else {}
    ev = self_vars.get("_mtl_box_cancel_event")
    if ev is not None:
        try:
            ev.set()
        except Exception:
            pass
        self._mtl_box_cancel_event = None
    for ev_map_attr in ("_mtl_drawer_cancel_events", "_mtl_all_box_cancel_events"):
        ev_map = self_vars.get(ev_map_attr)
        if isinstance(ev_map, dict):
            for item_ev in list(ev_map.values()):
                try:
                    item_ev.set()
                except Exception:
                    pass
            ev_map.clear()


def _remap_locks_and_jp_keys(
    self,
    stable_locks: List[Tuple[int, str]],
    old_jp_by_ordinal: Dict[int, Optional[str]],
    old_clean_by_ordinal: Dict[int, str],
    old_boxes: Optional[List[Any]] = None,
    old_locked_uids: Optional[Set[int]] = None,
) -> None:
    """Remap _original_jp_by_uid, _locked_box_uids, and _modified_box_uids via structural signature (MAP-026)."""
    new_jp_by_uid: Dict[int, str] = {}
    new_boxes = list(self.current_doc.boxes) if (self.current_doc and self.current_doc.boxes) else []
    prev_boxes = list(old_boxes) if old_boxes is not None else []
    verified_old_to_new: Dict[int, int] = {}

    if new_boxes:
        matched_old: Set[int] = set()
        handled_new: Set[int] = set()

        if prev_boxes:
            old_buckets: Dict[Tuple[Any, ...], List[int]] = {}
            for oi, ob in enumerate(prev_boxes):
                sig = self._box_structural_signature(ob)
                old_buckets.setdefault(sig, []).append(oi)

            new_buckets: Dict[Tuple[Any, ...], List[int]] = {}
            for ni, nb in enumerate(new_boxes):
                sig = self._box_structural_signature(nb)
                new_buckets.setdefault(sig, []).append(ni)

            # Pass 1: Exact structural signature across any position
            for sig, new_idxs in new_buckets.items():
                old_idxs = old_buckets.get(sig, [])
                if not old_idxs:
                    continue
                if len(old_idxs) == 1 and len(new_idxs) == 1:
                    oi = old_idxs[0]
                    ni = new_idxs[0]
                    matched_old.add(oi)
                    handled_new.add(ni)
                    verified_old_to_new[oi] = ni
                    n_uid = host._get_box_uid(new_boxes[ni])
                    jp_val = old_jp_by_ordinal.get(oi)
                    if n_uid is not None and jp_val is not None:
                        new_jp_by_uid[n_uid] = jp_val
                else:
                    vo_old: Dict[str, List[int]] = {}
                    vo_new: Dict[str, List[int]] = {}
                    for oi in old_idxs:
                        vo_old.setdefault(str(getattr(prev_boxes[oi], "voice_cue", "") or ""), []).append(oi)
                    for ni in new_idxs:
                        vo_new.setdefault(str(getattr(new_boxes[ni], "voice_cue", "") or ""), []).append(ni)
                    rem_old: List[int] = []
                    rem_new: List[int] = []
                    for ni in new_idxs:
                        vc = str(getattr(new_boxes[ni], "voice_cue", "") or "")
                        o_cand = vo_old.get(vc, [])
                        n_cand = vo_new.get(vc, [])
                        if len(o_cand) == 1 and len(n_cand) == 1:
                            oi = o_cand[0]
                            matched_old.add(oi)
                            handled_new.add(ni)
                            verified_old_to_new[oi] = ni
                            n_uid = host._get_box_uid(new_boxes[ni])
                            jp_val = old_jp_by_ordinal.get(oi)
                            if n_uid is not None and jp_val is not None:
                                new_jp_by_uid[n_uid] = jp_val
                        else:
                            rem_new.append(ni)
                    for oi in old_idxs:
                        if oi not in matched_old:
                            rem_old.append(oi)
                    if rem_new and rem_old:
                        cand_jps = {old_jp_by_ordinal.get(oi) for oi in rem_old}
                        if len(cand_jps) == 1:
                            only_jp = next(iter(cand_jps))
                            for ni in rem_new:
                                n_uid = host._get_box_uid(new_boxes[ni])
                                if n_uid is not None and only_jp is not None:
                                    new_jp_by_uid[n_uid] = only_jp
                        else:
                            if getattr(self, "logger", None):
                                self.logger.warning(
                                    "Raw Commands",
                                    f"Left {len(rem_new)} ambiguous duplicate box(es) unregistered after Raw v2 remap.",
                                )
                        matched_old.update(rem_old)
                        handled_new.update(rem_new)

            # Pass 2: In-place text-only edit with voice_cue swap-detection guard
            if len(new_boxes) == len(prev_boxes):
                def _box_shell(b: Any) -> Tuple[str, str, int, Tuple[int, ...]]:
                    s = self._box_structural_signature(b)
                    return (s[0], s[1], s[2], s[4])

                prev_voice_cues = {
                    str(getattr(b, "voice_cue", "") or "")
                    for b in prev_boxes
                    if getattr(b, "voice_cue", "")
                }
                for ni, nb in enumerate(new_boxes):
                    if ni in handled_new or ni in matched_old:
                        continue
                    ob = prev_boxes[ni]
                    if _box_shell(nb) == _box_shell(ob):
                        old_vc = str(getattr(ob, "voice_cue", "") or "")
                        new_vc = str(getattr(nb, "voice_cue", "") or "")
                        if old_vc and new_vc and old_vc != new_vc and new_vc in prev_voice_cues:
                            if getattr(self, "logger", None):
                                self.logger.warning(
                                    "Raw Commands",
                                    f"Skipped Pass 2 remap for box #{ni + 1} due to swapped voice_cue '{new_vc}'.",
                                )
                            continue
                        verified_old_to_new[ni] = ni
                        n_uid = host._get_box_uid(nb)
                        jp_val = old_jp_by_ordinal.get(ni)
                        if n_uid is not None and jp_val is not None:
                            new_jp_by_uid[n_uid] = jp_val
        else:
            for i, box in enumerate(new_boxes):
                n_uid = host._get_box_uid(box)
                if n_uid is None:
                    continue
                if i in old_jp_by_ordinal and box.clean_text == old_clean_by_ordinal.get(i):
                    jp_val = old_jp_by_ordinal[i]
                    if jp_val is not None:
                        new_jp_by_uid[n_uid] = jp_val

    if prev_boxes and old_locked_uids is not None:
        new_locked_uids: Set[int] = set()
        for oi, ni in verified_old_to_new.items():
            o_uid = host._get_box_uid(prev_boxes[oi])
            n_uid = host._get_box_uid(new_boxes[ni])
            if o_uid is not None and n_uid is not None and o_uid in old_locked_uids:
                new_locked_uids.add(n_uid)
        self._locked_box_uids = new_locked_uids
    else:
        matched_uids, _unresolved = host.restore_stable_locks(self.current_doc, stable_locks, new_jp_by_uid)
        self._locked_box_uids = set(matched_uids)
    self._original_jp_by_uid = new_jp_by_uid

    old_mod_uids = set(getattr(self, "_modified_box_uids", set()) or ())
    new_box_uids = {host._get_box_uid(nb) for nb in new_boxes if host._get_box_uid(nb) is not None}
    new_mod_uids = {u for u in old_mod_uids if u in new_box_uids}
    if prev_boxes:
        for oi, ni in verified_old_to_new.items():
            o_uid = host._get_box_uid(prev_boxes[oi])
            n_uid = host._get_box_uid(new_boxes[ni])
            if o_uid is not None and n_uid is not None and o_uid in old_mod_uids:
                new_mod_uids.add(n_uid)
    self._modified_box_uids = new_mod_uids

    if hasattr(self, "sync_manager") and self.sync_manager is not None:
        for b_uid, jp_txt in new_jp_by_uid.items():
            if jp_txt:
                self.sync_manager.register_jp_key(b_uid, jp_txt)

    if self.current_file_path:
        open_k = (
            self._find_open_doc_key(self.current_file_path)
            if hasattr(self, "_find_open_doc_key")
            else host.Path(self.current_file_path).resolve()
        )
        if open_k and open_k in self.open_documents:
            self.open_documents[open_k]["locked_box_uids"] = set(self._locked_box_uids)
            self.open_documents[open_k]["original_jp_by_uid"] = dict(self._original_jp_by_uid)
            self.open_documents[open_k]["modified_box_uids"] = set(self._modified_box_uids)
    self._resync_box_indices_from_uids()


def is_box_locked(self, box_idx: int) -> bool:
    """Check if dialogue box at box_idx is locked against translation / batch mutations (Rule 20 D8 / S06)."""
    if self.current_doc and 0 <= box_idx < len(self.current_doc.boxes):
        b_uid = host._get_box_uid(self.current_doc.boxes[box_idx])
        if b_uid is not None and b_uid in getattr(self, "_locked_box_uids", set()):
            return True
    return box_idx in getattr(self, "_locked_boxes", set())


def _on_toggle_card_lock(self, box_idx: int) -> None:
    """Toggle Translation Lock on a specific dialogue box card."""
    if not self.current_doc or not self.current_doc.boxes:
        return
    if not (0 <= box_idx < len(self.current_doc.boxes)):
        return
    self.current_box_idx = box_idx
    self.is_box0_active = False
    host.sync_box_actions(self)
    self.on_toggle_lock_current_box()


def on_toggle_lock_current_box(self) -> None:
    """Toggle Translation Lock on active dialogue box (Ctrl+L / Rule 20 D8 / S06)."""
    if vars(self).get("subtitle_session"):
        return self._subtitle_workspace.toggle_lock()
    if not self.current_doc or not self.current_doc.boxes:
        return
    if getattr(self, "is_box0_active", False):
        self.show_toast("Meta (Dialogue Box #0) cannot be locked.")
        return
    b_idx = self.current_box_idx
    if not (0 <= b_idx < len(self.current_doc.boxes)):
        return
    box = self.current_doc.boxes[b_idx]
    b_uid = host._get_box_uid(box)

    if not hasattr(self, "_locked_box_uids"):
        self._locked_box_uids = set()
    if not hasattr(self, "_locked_boxes"):
        self._locked_boxes = set()

    if vars(self).get("adv_inspector"):
        self.adv_inspector.cancel_edit()
    is_currently_locked = (b_uid is not None and b_uid in self._locked_box_uids) or (b_idx in self._locked_boxes)
    if is_currently_locked:
        if b_uid is not None:
            self._locked_box_uids.discard(b_uid)
        self._locked_boxes.discard(b_idx)
        self.show_toast(f"🔓 Dialogue Box #{b_idx + 1} unlocked")
    else:
        if b_uid is not None:
            self._locked_box_uids.add(b_uid)
        self._locked_boxes.add(b_idx)
        self.show_toast(f"🔒 Dialogue Box #{b_idx + 1} locked from batch/paste edits")

    if self.current_file_path:
        cur_p = host.Path(self.current_file_path).resolve()
        if cur_p in self.open_documents:
            self.open_documents[cur_p]["locked_box_uids"] = set(self._locked_box_uids)
    if getattr(self, "var_continuous_view", None) and self.var_continuous_view.get():
        if hasattr(self, "_patch_as_visible_card_header"):
            self._patch_as_visible_card_header(b_idx)
        if hasattr(self, "_sync_as_active_highlight"):
            self._sync_as_active_highlight()
        self._update_raw_view()
    else:
        self._update_views()


def _resync_box_indices_from_uids(self) -> None:
    """Re-sync positional indices (_locked_boxes, _modified_boxes, _original_box_texts) from authoritative UIDs (S06 / S07)."""
    if self.current_doc and self.current_doc.boxes:
        if hasattr(self, "_locked_box_uids"):
            self._locked_boxes = {i for i, b in enumerate(self.current_doc.boxes) if host._get_box_uid(b) in self._locked_box_uids}
        if hasattr(self, "_modified_box_uids"):
            self._modified_boxes = {i for i, b in enumerate(self.current_doc.boxes) if host._get_box_uid(b) in self._modified_box_uids}
        if hasattr(self, "_original_jp_by_uid"):
            self._original_box_texts = {i: self._original_jp_by_uid.get(host._get_box_uid(b), "") for i, b in enumerate(self.current_doc.boxes)}
    else:
        self._locked_boxes = set()
        self._modified_boxes = set()
        self._original_box_texts = {}


def on_open_mtl_settings(self) -> None:
    """Open the Machine Translation sources & configuration dialog."""
    host.MTLSettingsDialog(self)


def _on_mtl_drawer_apply_engine(self, engine_name: str) -> bool:
    """Apply a card's scratchpad text to the active box (enforces lock, preserves whitespace)."""
    self._flush_quick_edit_session(sync_from_widget=False)
    active = self._get_mtl_drawer_active_box()
    if active is None:
        self.show_toast("Select a dialogue box before applying translation.")
        return False
    b_idx, old_box = active

    if self.is_box_locked(b_idx):
        self.show_toast(f"🔒 Box {b_idx + 1} is locked against translation.")
        if hasattr(self, "lbl_status") and self.lbl_status.winfo_exists():
            self.lbl_status.config(text=f"Box {b_idx + 1} is locked against translation.")
        return False

    card = self._mtl_drawer_cards.get(engine_name)
    if not card or not card["scratchpad"].winfo_exists():
        return False

    if engine_name == "XUAT Cache":
        from ui.xuat_cache import card_valid
        if not card_valid(self, old_box, card):
            self.show_toast("Refresh and resolve the XUAT source first.")
            return False
    else:
        from ui.xuat_cache import external_card_valid, external_gated, lookup, usable
        if external_gated(self) and not external_card_valid(self, old_box, card):
            if not usable(self):
                self.show_toast("Refresh XUAT Cache before applying external translation.")
            elif lookup(self, old_box).rows:
                self.show_toast("XUAT matched. Refresh and apply from XUAT Cache.")
            else:
                self.show_toast("XUAT changed. Refresh and re-translate first.")
            return False

    new_text = card["scratchpad"].get("1.0", "end-1c")
    old_sp = old_box.speaker
    old_tx = old_box.clean_text
    box_uid = host._get_box_uid(old_box)
    old_segs = [s.text for s in old_box.segs]

    try:
        with host._document_edit_checkpoint(self):
            self.current_doc.inject_box(b_idx, old_sp, new_text)
            new_segs = [s.text for s in self.current_doc.boxes[b_idx].segs]
            self.undo_journal.record(
                host.BoxEditDelta(
                    box_index=b_idx,
                    old_speaker=old_sp,
                    new_speaker=old_sp,
                    old_text=old_tx,
                    new_text=new_text,
                    file_path=str(self.current_file_path) if self.current_file_path else "",
                    box_uid=box_uid,
                    source="mtl",
                    old_seg_texts=old_segs,
                    new_seg_texts=new_segs,
                )
            )
    except Exception as exc:
        self.logger.exception(f"MTL drawer apply failed for box {b_idx}:", exc)
        self.set_status(f"Error applying translation to Box #{b_idx + 1}: {exc}", is_error=True)
        return False
    self._modified_boxes.add(b_idx)
    self._track_modified_box_uid(b_idx)
    self._mark_document_dirty(self.current_file_path)
    self._dirty_state_changed()
    self._update_views()
    from ui.mtl_drawer_helpers import display_name
    self.show_toast(f"✓ Applied {display_name(engine_name, self.mtl_config)} translation to Box {b_idx + 1}")
    return True


def _cancel_mtl_all_batch(self) -> None:
    """Cooperatively cancel any in-flight All Script Translate All batch and shut down its executor.

    Note: Blocking urllib socket reads already in flight cannot always be forcefully killed
    mid-flight; pending queued items abort immediately, no new requests start, and any late
    in-flight reply is discarded by batch_gen/doc_id/req_seq guards on arrival.
    """
    old_gen = getattr(self, "_mtl_all_batch_gen", 0)
    self._mtl_all_batch_gen = old_gen + 1
    if hasattr(self, "_mtl_batch_pending"):
        self._mtl_batch_pending.pop(old_gen, None)
    for ctx_key, status in getattr(self, "_mtl_all_statuses", {}).items():
        if status == "translating":
            cached_result = getattr(self, "_mtl_all_results", {}).get(ctx_key)
            self._mtl_all_statuses[ctx_key] = (
                "ready" if isinstance(cached_result, str) and cached_result.strip() else "empty"
            )
    if getattr(self, "_mtl_drawer_mode", "dialogue") == "all_script":
        try:
            self._refresh_mtl_all_script_view(
                preserve_scroll=True,
                reload_scratchpad=False,
            )
        except Exception as exc:
            logger = getattr(self, "logger", None)
            if logger is not None:
                logger.warning("MTL", f"Failed refreshing All Script view after batch cancellation: {exc}")
    cancel_ev = getattr(self, "_mtl_all_batch_cancel", None)
    if cancel_ev is not None:
        try:
            cancel_ev.set()
        except Exception:
            pass
    executor = getattr(self, "_mtl_all_executor", None)
    if executor is not None:
        try:
            executor.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass
        self._mtl_all_executor = None
    if (
        getattr(self, "_mtl_single_pending", 0) == 0
        and not any(getattr(self, "_mtl_batch_pending", {}).values())
        and getattr(self, "_mtl_drawer_queue", None) is not None
        and self._mtl_drawer_queue.empty()
        and getattr(self, "_mtl_drawer_poll_id", None) is not None
    ):
        try:
            self.after_cancel(self._mtl_drawer_poll_id)
        except host.tk.TclError:
            pass
        except Exception:
            pass
        self._mtl_drawer_poll_id = None


def _on_mtl_all_script_apply_selected(self) -> bool:
    """Apply scratchpad text to the selected box by box.uid (enforces lock, preserves whitespace)."""
    self._flush_quick_edit_session(sync_from_widget=False)
    self._flush_mtl_all_scratchpad()
    doc = getattr(self, "current_doc", None)
    if not doc or not doc.boxes:
        self.show_toast("Open a story document first.")
        return False
    found = self._find_box_index_by_uid(getattr(self, "_mtl_all_selected_uid", None))
    if found is None:
        self.show_toast("Select a box before applying translation.")
        return False
    b_idx, old_box = found
    if self.is_box_locked(b_idx):
        self.show_toast(f"🔒 Box {b_idx + 1} is locked against translation.")
        return False

    all_eng = self.var_mtl_all_engine.get() if vars(self).get("var_mtl_all_engine") is not None else None
    if all_eng == "XUAT Cache":
        from ui.xuat_cache import valid
        if (self._mtl_all_last_ctx != self._mtl_all_ctx_key(host._get_box_uid(old_box), "XUAT Cache")
                or not valid(self, old_box)):
            self.show_toast("Refresh and resolve the selected XUAT source first.")
            return False
    elif all_eng is not None:
        from ui.xuat_cache import all_result_valid, external_gated, lookup, usable
        ctx_key = self._mtl_all_ctx_key(host._get_box_uid(old_box), all_eng)
        if external_gated(self) and not all_result_valid(
            self,
            old_box,
            ctx_key,
            allow_untracked=True,
            allow_manual_override=True,
        ):
            if not usable(self):
                self.show_toast("Refresh XUAT Cache before applying external translation.")
            elif lookup(self, old_box).rows:
                self.show_toast("XUAT matched. Refresh and apply from XUAT Cache.")
            else:
                self.show_toast("XUAT changed. Refresh and re-translate first.")
            return False
    new_text = self.txt_mtl_all_scratchpad.get("1.0", "end-1c")
    old_sp = old_box.speaker
    old_tx = old_box.clean_text
    box_uid = host._get_box_uid(old_box)
    old_segs = [s.text for s in old_box.segs]

    try:
        with host._document_edit_checkpoint(self):
            doc.inject_box(b_idx, old_sp, new_text)
            new_segs = [s.text for s in doc.boxes[b_idx].segs]
            self.undo_journal.record(
                host.BoxEditDelta(
                    box_index=b_idx,
                    old_speaker=old_sp,
                    new_speaker=old_sp,
                    old_text=old_tx,
                    new_text=new_text,
                    file_path=str(self.current_file_path) if self.current_file_path else "",
                    box_uid=box_uid,
                    source="mtl",
                    old_seg_texts=old_segs,
                    new_seg_texts=new_segs,
                )
            )
    except Exception as exc:
        self.logger.exception(f"All Script Apply Selected failed for box {b_idx}:", exc)
        self.set_status(f"Error applying translation to Box #{b_idx + 1}: {exc}", is_error=True)
        return False
    self._modified_boxes.add(b_idx)
    self._track_modified_box_uid(b_idx)
    self._mark_document_dirty(self.current_file_path)
    self._dirty_state_changed()
    self._update_views()
    self.show_toast(f"✓ Applied translation to Box {b_idx + 1}")
    return True


def _on_mtl_all_script_translate_all(self, *, verified_misses=None) -> None:
    """Batch-translate all unlocked, non-empty boxes using bounded workers + finite pending backpressure (BUG-02)."""
    doc = getattr(self, "current_doc", None)
    if not doc or not doc.boxes:
        self.show_toast("Open a story document to translate.")
        return
    eng = self.var_mtl_all_engine.get()

    if eng != "XUAT Cache":
        from ui.mixins.mtl_drawer import _check_offline_engine_readiness, _engine_display_label

        readiness = _check_offline_engine_readiness(self, eng)
        if readiness is not None:
            short_st, detail = readiness
            if hasattr(self, "show_toast"):
                self.show_toast(f"{_engine_display_label(eng)}: {short_st} — configure and save in MTL Settings.")
            if hasattr(self, "lbl_status") and hasattr(self.lbl_status, "winfo_exists") and self.lbl_status.winfo_exists():
                self.lbl_status.config(text=detail)
            return

    if verified_misses is None and (eng == "XUAT Cache" or self.mtl_config.use_xuat_cache):
        from ui.xuat_cache import refresh
        self._cancel_mtl_all_batch()
        targets = [(i, box) for i, box in enumerate(doc.boxes) if not self.is_box_locked(i)]

        if eng == "XUAT Cache":
            refresh(self, targets, batch=self._mtl_all_batch_gen)
            return

        def ready(status, message, decisions):
            if getattr(self, "_destroyed", False) or eng != self.var_mtl_all_engine.get():
                return
            if status != "success":
                self.show_toast(message)
                return
            misses = {i: match for i, (match, _) in decisions.items() if not match.rows}
            if len(misses) != len(decisions):
                self.show_toast("Matched boxes are available under XUAT Cache.")
            if misses:
                self._on_mtl_all_script_translate_all(verified_misses=misses)

        refresh(self, targets, batch=self._mtl_all_batch_gen, on_terminal=ready)
        return

    generation = vars(self).get("_xuat_index_cancel") if verified_misses is not None else None
    request_path, request_batch = self.current_file_path, self._mtl_all_batch_gen
    if eng in self._MTL_DRAWER_PAID_ENGINES:
        from ui.xuat_cache import cached_external
        uncached_count = 0
        for idx, box in enumerate(doc.boxes):
            if verified_misses is not None and idx not in verified_misses:
                continue
            if self.is_box_locked(idx) or self._is_mtl_empty_or_punct(box.clean_text):
                continue
            if cached_external(self, eng, host._hash_mtl_source(box.clean_text), box) is None:
                uncached_count += 1
        if uncached_count > 0:
            ok = host.messagebox.askyesno(
                "Confirm Paid API Batch Call",
                f"Translate All will call paid API '{eng}' for {uncached_count} uncached box(es).\n\nContinue?",
                parent=self,
            )
            if not ok:
                return

    if verified_misses is not None:
        from ui.xuat_cache import lookup, usable
        if (self.current_doc is not doc or self.current_file_path != request_path
                or request_batch != self._mtl_all_batch_gen or not usable(self)
                or (generation and generation.is_set())
                or eng != self.var_mtl_all_engine.get()
                or any(match.rows or i >= len(doc.boxes) or lookup(self, doc.boxes[i]) != match
                       for i, match in verified_misses.items())):
            return
    else:
        self._cancel_mtl_all_batch()
    batch_cancel = host.threading.Event()
    self._mtl_all_batch_cancel = batch_cancel
    batch_gen = self._mtl_all_batch_gen

    file_p_str = str(self.current_file_path or "")
    doc_id = id(doc)
    xuat_cache = getattr(self, "xuat_entries", None)
    base_cfg = host.MTLConfig.from_dict(self.mtl_config.to_dict())
    base_cfg.active_engine = eng
    base_cfg.use_xuat_cache = eng == "XUAT Cache"
    base_cfg.protect_tags = True

    from ui.xuat_cache import all_draft, cached_external, external_gated, external_miss_decision, record_all_result
    gated = external_gated(self)
    tasks: List[Tuple[str, Tuple[Any, ...]]] = []
    for idx, box in enumerate(doc.boxes):
        if verified_misses is not None and idx not in verified_misses:
            continue
        b_uid = host._get_box_uid(box)
        ctx = self._mtl_all_ctx_key(b_uid, eng)
        orig_text = box.clean_text
        if self.is_box_locked(idx):
            self._mtl_all_statuses[ctx] = "locked"
            continue
        if self._is_mtl_empty_or_punct(orig_text):
            self._mtl_all_statuses[ctx] = "empty"
            continue
        src_hash = host._hash_mtl_source(orig_text)
        cached_val = cached_external(self, eng, src_hash, box)
        if cached_val is not None:
            self._mtl_all_results[ctx] = all_draft(self, box, eng, cached_val)
            record_all_result(
                self,
                ctx,
                external_miss_decision(self, box) if gated else ("ungated",),
            )
            self._mtl_all_statuses[ctx] = "ready"
            continue

        miss_decision = None
        if gated:
            miss_decision = external_miss_decision(self, box)
            if miss_decision is None:
                self._mtl_all_statuses[ctx] = "empty"
                continue

        self._mtl_all_statuses[ctx] = "translating"
        self._mtl_drawer_req_seq += 1
        req_seq = self._mtl_drawer_req_seq
        self._mtl_all_req_seqs[(b_uid, eng)] = req_seq
        req_meta = (file_p_str, doc_id, b_uid, src_hash, req_seq, eng, "all_script", batch_gen)
        if gated:
            req_meta += (self._xuat_index_seq, miss_decision)
        tasks.append((orig_text, req_meta))

    if tasks:
        self._mtl_batch_pending[batch_gen] = self._mtl_batch_pending.get(batch_gen, 0) + len(tasks)
        out_q = self._mtl_drawer_queue
        use_monkeypatched_async = host.translate_async is not host._ORIG_TRANSLATE_ASYNC
        self_vars = vars(self) if hasattr(self, "__dict__") else {}
        plugin_runtime = self_vars.get("_mtl_plugin_runtime")
        prov_rev = self_vars.get("_mtl_provider_rev", 0)
        req_revs = self_vars.get("_mtl_drawer_req_revs")
        if isinstance(req_revs, dict):
            for _orig_t, _rmeta in tasks:
                req_revs[_rmeta[4]] = prov_rev
        pending_sem = host.threading.Semaphore(8)  # Finite pending-work bound (never 100s of queued Futures)
        worker_local = host.threading.local()

        def _run_one(orig_text: str, req_meta: Tuple[Any, ...]) -> None:
            try:
                if batch_cancel.is_set():
                    return
                count = getattr(worker_local, "count", 0)
                delay = float(getattr(base_cfg, "rate_limit_delay", 0.0) or 0.0)
                if count > 0 and delay > 0.0:
                    if batch_cancel.wait(delay):
                        return
                worker_local.count = count + 1
                if generation and generation.is_set():
                    out_q.put(("error", req_meta, "XUAT request superseded"))
                    return
                if use_monkeypatched_async:
                    t = host._call_with_supported_kwargs(
                        host.translate_async,
                        orig_text,
                        base_cfg,
                        out_queue=out_q,
                        metadata=req_meta,
                        xuat_cache=xuat_cache,
                        cancel_event=batch_cancel,
                        plugin_runtime=plugin_runtime,
                    )
                    if isinstance(t, host.threading.Thread) and t.is_alive():
                        t.join()
                else:
                    engine = host._call_with_supported_kwargs(host.MTLEngine, base_cfg, plugin_runtime=plugin_runtime)
                    res = host._call_with_supported_kwargs(
                        engine.translate,
                        orig_text,
                        config=base_cfg,
                        xuat_cache=xuat_cache,
                        cancel_event=batch_cancel,
                        plugin_runtime=plugin_runtime,
                    )
                    if not batch_cancel.is_set():
                        out_q.put(("success", req_meta, res))
            except host.RequestCancelledError:
                return
            except Exception as exc:
                if not batch_cancel.is_set():
                    out_q.put(("error", req_meta, str(exc)))
            finally:
                pending_sem.release()

        worker_logger = getattr(self, "logger", None)

        class _DaemonMTLPool:
            """Lightweight daemon-thread worker pool replacing ThreadPoolExecutor (MAP-004)."""

            def __init__(self, max_workers: int, cancel_ev: host.threading.Event):
                self._q: host.queue.Queue = host.queue.Queue(maxsize=max_workers * 4)
                self._batch_cancel = cancel_ev
                self._shutdown_ev = host.threading.Event()
                self._cancel_ev = host.threading.Event()
                self._workers: List[host.threading.Thread] = []
                for i in range(max_workers):
                    t = host.threading.Thread(
                        target=self._worker_loop,
                        name=f"MisoraMTLAll-{i}",
                        daemon=True,
                    )
                    try:
                        t.start()
                    except RuntimeError:
                        self._cancel_ev.set()
                        raise
                    self._workers.append(t)

            def _worker_loop(self) -> None:
                while not self._cancel_ev.is_set():
                    if self._shutdown_ev.is_set() and self._q.empty():
                        break
                    try:
                        fn, args = self._q.get(timeout=0.05)
                    except host.queue.Empty:
                        if self._shutdown_ev.is_set():
                            break
                        continue
                    if self._cancel_ev.is_set():
                        break
                    try:
                        fn(*args)
                    except Exception as exc:
                        if worker_logger is not None:
                            worker_logger.exception("Unexpected MTL All Script worker failure:", exc)
                        req_meta = args[1] if len(args) > 1 else None
                        if not self._batch_cancel.is_set() and isinstance(req_meta, tuple):
                            out_q.put(("error", req_meta, str(exc)))

            def submit(self, fn: Any, *args: Any) -> None:
                if self._shutdown_ev.is_set() or self._cancel_ev.is_set():
                    raise RuntimeError("Pool is shut down")
                while not self._shutdown_ev.is_set() and not self._cancel_ev.is_set():
                    try:
                        self._q.put((fn, args), timeout=0.05)
                        return
                    except host.queue.Full:
                        continue
                raise RuntimeError("Pool is shut down")

            def shutdown(self, wait: bool = False, cancel_futures: bool = False) -> None:
                self._shutdown_ev.set()
                if cancel_futures:
                    self._cancel_ev.set()
                    while not self._q.empty():
                        try:
                            self._q.get_nowait()
                        except host.queue.Empty:
                            break
                if wait:
                    for t in self._workers:
                        if t.is_alive():
                            t.join(timeout=1.0)


        def _dispatch_loop() -> None:
            try:
                for orig_text, req_meta in tasks:
                    if batch_cancel.is_set():
                        break
                    while not pending_sem.acquire(timeout=0.05):
                        if batch_cancel.is_set():
                            return
                    if batch_cancel.is_set():
                        pending_sem.release()
                        break
                    try:
                        executor.submit(_run_one, orig_text, req_meta)
                    except RuntimeError:
                        pending_sem.release()
                        break
            finally:
                try:
                    executor.shutdown(wait=False, cancel_futures=batch_cancel.is_set())
                except Exception:
                    pass
                if getattr(self, "_mtl_all_executor", None) is executor:
                    self._mtl_all_executor = None

        try:
            executor = _DaemonMTLPool(max_workers=3, cancel_ev=batch_cancel)
            self._mtl_all_executor = executor
            host.threading.Thread(target=_dispatch_loop, name="MisoraMTLDispatcher", daemon=True).start()
        except RuntimeError as exc:
            batch_cancel.set()
            for _, meta in tasks:
                if isinstance(req_revs, dict):
                    req_revs.pop(meta[4], None)
                self._mtl_all_req_seqs.pop((meta[2], eng), None)
            self._cancel_mtl_all_batch()
            self.show_toast(f"Could not start translation workers: {exc}")
            return
        if self._mtl_drawer_poll_id is None and self.winfo_exists():
            self._mtl_drawer_poll_id = self.after(50, self._poll_mtl_drawer_queue)

    self._refresh_mtl_all_script_view(preserve_scroll=True)


def _on_mtl_all_script_apply_all(self) -> int:
    """Apply all ready/edited translations to unlocked boxes in one Undo batch."""
    self._flush_quick_edit_session(sync_from_widget=False)
    self._flush_mtl_all_scratchpad()
    doc = getattr(self, "current_doc", None)
    if not doc or not doc.boxes:
        self.show_toast("Open a story document first.")
        return 0
    eng = self.var_mtl_all_engine.get()

    from ui.xuat_cache import all_draft, all_result_valid, cached_external, valid
    candidates: List[Tuple[Any, str]] = []
    for idx, box in enumerate(doc.boxes):
        if self.is_box_locked(idx):
            continue
        b_uid = host._get_box_uid(box)
        ctx = self._mtl_all_ctx_key(b_uid, eng)
        st = self._mtl_all_statuses.get(ctx)
        if st in ("locked", "translating", "error"):
            continue
        tr_text = self._mtl_all_results.get(ctx)
        if eng == "XUAT Cache":
            if not valid(self, box):
                continue
        elif tr_text is not None:
            if not all_result_valid(self, box, ctx, allow_manual_override=True):
                continue
        else:
            src_hash = host._hash_mtl_source(box.clean_text)
            tr_text = cached_external(self, eng, src_hash, box)
            if tr_text is None:
                continue
        tr_text = all_draft(self, box, eng, tr_text)
        if tr_text is None or tr_text == "":
            continue
        candidates.append((b_uid, tr_text))

    if not candidates:
        self.show_toast("No ready translations to apply.")
        return 0

    applied_count = 0
    with host._document_edit_checkpoint(self), self.undo_journal.batch("MTL Apply All"):
        for b_uid, new_text in candidates:
            found = self._find_box_index_by_uid(b_uid)
            if found is None:
                continue
            b_idx, old_box = found
            if self.is_box_locked(b_idx):
                continue
            old_sp = old_box.speaker
            old_tx = old_box.clean_text
            old_segs = [s.text for s in old_box.segs]
            try:
                doc.inject_box(b_idx, old_sp, new_text)
            except Exception as exc:
                self.logger.exception(f"MTL Apply All failed for box {b_idx}:", exc)
                continue
            new_segs = [s.text for s in doc.boxes[b_idx].segs]
            self.undo_journal.record(
                host.BoxEditDelta(
                    box_index=b_idx,
                    old_speaker=old_sp,
                    new_speaker=old_sp,
                    old_text=old_tx,
                    new_text=new_text,
                    file_path=str(self.current_file_path) if self.current_file_path else "",
                    box_uid=b_uid,
                    source="mtl",
                    old_seg_texts=old_segs,
                    new_seg_texts=new_segs,
                )
            )
            self._modified_boxes.add(b_idx)
            self._track_modified_box_uid(b_idx)
            applied_count += 1

    if applied_count > 0:
        self._mark_document_dirty(self.current_file_path)
        self._dirty_state_changed()
        self._update_views()
        self.show_toast(f"✓ Applied {eng} translations to {applied_count} box(es)")
    else:
        self.show_toast("No translations were applied.")
    return applied_count


def on_translate_current_box(self) -> None:
    """Translate the dialogue in the active box using configured active engine (F8 / Rule 15 / BUG-27)."""
    if getattr(self, "is_box0_active", False):
        notice = "F8 translation is unavailable while Box 0 metadata is active. Select a dialogue box first."
        self.show_toast(notice)
        self.lbl_status.config(text=notice)
        return
    if not self.current_doc or not self.current_doc.boxes:
        self.show_toast("No story document loaded")
        return
    b_idx = self.current_box_idx
    if b_idx < 0 or b_idx >= len(self.current_doc.boxes):
        return
    if self.is_box_locked(b_idx):
        self.show_toast(f"🔒 Box {b_idx + 1} is locked against translation edits.")
        return
    box = self.current_doc.boxes[b_idx]
    raw_text = box.clean_text
    if not raw_text.strip():
        self.show_toast("Current box has no text to translate")
        return
    orig_text = raw_text if self.mtl_config.active_engine in ("ATLAS V14 (32-bit Bridge)", "Custom Offline CLI") else raw_text.strip()

    cfg = host.MTLConfig.from_dict(self.mtl_config.to_dict())
    engine_name = cfg.active_engine
    self.show_toast(f"Translating Box {b_idx + 1} with {engine_name}...")
    self.lbl_status.config(text=f"Translating Box {b_idx + 1} with {engine_name}...")

    b_uid = host._get_box_uid(box)
    doc_id = id(self.current_doc)
    file_path_str = str(self.current_file_path or "")
    src_hash = host._hash_mtl_source(raw_text)
    self._mtl_request_seq += 1
    req_seq = self._mtl_request_seq
    req_meta = (file_path_str, doc_id, b_uid, src_hash, req_seq)

    self_vars = vars(self)
    plugin_runtime = self_vars.get("_mtl_plugin_runtime")
    req_revs = self_vars.get("_mtl_box_req_revs")
    revision = self_vars.get("_mtl_provider_rev", 0)

    def register():
        prev = self_vars.get("_mtl_box_cancel_event")
        if prev is not None:
            prev.set()
        self._mtl_box_cancel_event = event = host.threading.Event()
        if isinstance(req_revs, dict):
            req_revs[req_seq] = revision
        self._mtl_pending = getattr(self, "_mtl_pending", 0) + 1
        return event

    mtl_q = self._mtl_queue

    def on_success(result: str):
        mtl_q.put(("box_success", req_meta, result, engine_name))

    def on_error(err: str):
        mtl_q.put(("box_error", req_meta, str(err), engine_name))

    def on_cancel():
        mtl_q.put(("box_cancelled", req_meta, "", engine_name))

    def dispatch():
        # The UI already checked the registered key. Do not look up edited text again.
        cfg.use_xuat_cache = False
        cancel_ev = register()
        try:
            host._call_with_supported_kwargs(
                host.translate_async,
                orig_text,
                cfg,
                on_success=on_success,
                on_error=on_error,
                xuat_cache=None,
                cancel_event=cancel_ev,
                plugin_runtime=plugin_runtime,
                on_cancel=on_cancel,
            )
        except Exception as exc:
            cancel_ev.set()
            self._mtl_box_cancel_event = None
            self._mtl_pending -= 1
            if isinstance(req_revs, dict):
                req_revs.pop(req_seq, None)
            self.lbl_status.config(text=f"Could not start translation: {exc}")
            return
        if getattr(self, "_mtl_poll_job", None) is None and self.winfo_exists():
            self._mtl_poll_job = self.after(50, self._poll_mtl_queue)

    if engine_name != "XUAT Cache" and not cfg.use_xuat_cache:
        dispatch()
        return

    from ui.xuat_cache import refresh

    def resolved(status, message, decisions):
        nonlocal req_meta
        if getattr(self, "_destroyed", False) or req_seq != self._mtl_request_seq:
            return
        if status != "success":
            self.lbl_status.config(text=message)
            return
        if (engine_name != self.mtl_config.active_engine or b_idx != self.current_box_idx
                or self.is_box_locked(b_idx) or self.is_box0_active):
            self.lbl_status.config(text="Translation target changed. Retry F8.")
            return
        match, row = decisions[b_idx]
        req_meta += (self._xuat_index_seq, match)
        if not match.rows and engine_name != "XUAT Cache":
            dispatch()
            return
        if row is None or not row.value:
            self.show_toast("No resolved XUAT translation.")
            self.lbl_status.config(text="No resolved XUAT translation.")
            return
        register()
        mtl_q.put(("box_success", req_meta, row.value, "XUAT Cache"))
        if self._mtl_poll_job is None:
            self._mtl_poll_job = self.after(50, self._poll_mtl_queue)

    refresh(self, [(b_idx, box)], on_terminal=resolved)


def _poll_mtl_queue(self) -> None:
    """Poll queued machine translation results on the main UI thread (Rule 15 / BUG-27 / BONUS-03)."""
    self._mtl_poll_job = None
    if not self.winfo_exists() or getattr(self, "_destroyed", False):
        return

    try:
        while True:
            msg = self._mtl_queue.get_nowait()
            try:
                self._mtl_pending = max(0, getattr(self, "_mtl_pending", 0) - 1)
                kind = msg[0]
                if kind in ("box_success", "success"):
                    if kind == "box_success":
                        _, req_meta, result, engine_name = msg
                    else:
                        _, req_meta, result = msg
                        engine_name = self.mtl_config.active_engine
                    file_path_str, doc_id, b_uid, src_hash, req_seq = req_meta[:5]
                    req_revs = vars(self).get("_mtl_box_req_revs") if hasattr(self, "__dict__") else None
                    req_rev = req_revs.pop(req_seq, None) if isinstance(req_revs, dict) else None
                    cur_rev = vars(self).get("_mtl_provider_rev", 0) if hasattr(self, "__dict__") else 0
                    if req_rev is not None and req_rev != cur_rev:
                        continue

                    # Identity guard 1: Verify active document has not changed
                    if not self.current_doc or id(self.current_doc) != doc_id:
                        self.logger.info("MTL", f"Discarded stale MTL result for doc_id {doc_id} (active doc switched)")
                        continue
                    if str(self.current_file_path or "") != file_path_str:
                        self.logger.info("MTL", f"Discarded stale MTL result for path {file_path_str} (path changed)")
                        continue

                    # Identity guard 2: Re-resolve target box by box_uid
                    found_idx = None
                    if b_uid is not None and b_uid != 0:
                        for idx, b in enumerate(self.current_doc.boxes):
                            if host._get_box_uid(b) == b_uid:
                                found_idx = idx
                                break
                    if found_idx is None:
                        self.logger.info("MTL", f"Discarded stale MTL result: box_uid {b_uid} not found in document")
                        continue

                    # Identity guard 3: Re-verify source text has not changed in flight
                    target_box = self.current_doc.boxes[found_idx]
                    from ui.xuat_cache import external_gated, lookup, usable
                    if len(req_meta) > 5:
                        if (not usable(self) or req_seq != self._mtl_request_seq
                                or req_meta[5:] != (self._xuat_index_seq, lookup(self, target_box))):
                            continue
                    elif external_gated(self):
                        continue
                    curr_hash = host._hash_mtl_source(target_box.clean_text)
                    if curr_hash != src_hash:
                        self.logger.info("MTL", f"Discarded stale MTL result: source text for box {found_idx + 1} changed in flight")
                        continue

                    # Identity guard 4: Re-verify box is not locked against edits
                    if self.is_box_locked(found_idx):
                        self.logger.info("MTL", f"Discarded MTL result: box {found_idx + 1} is locked")
                        continue

                    # Identity guard 5: Re-verify monotonic request sequence
                    min_seq = vars(self).get("_mtl_min_request_seq", 0) if hasattr(self, "__dict__") else 0
                    latest_seq = max(self._latest_applied_mtl_seq.get(b_uid, 0), min_seq)
                    if req_seq < latest_seq:
                        self.logger.info("MTL", f"Discarded superseded MTL seq {req_seq} < {latest_seq} for box {b_uid}")
                        continue

                    # Mutate AST first (S07 / BUG-13 mutate-before-undo)
                    self._flush_quick_edit_session(sync_from_widget=False)
                    old_speaker = target_box.speaker
                    old_text = target_box.clean_text
                    old_segs = [s.text for s in target_box.segs]
                    try:
                        with host._document_edit_checkpoint(self):
                            self.current_doc.inject_box(found_idx, old_speaker, result)
                            updated_idx = host._resolve_edited_box_index(self.current_doc.boxes, b_uid, found_idx)
                            if updated_idx is None:
                                raise ValueError("Translation target disappeared after injection.")
                            found_idx = updated_idx
                            new_box = self.current_doc.boxes[found_idx]
                            new_segs = [s.text for s in new_box.segs]

                            self.undo_journal.record(
                                host.BoxEditDelta(
                                    box_index=found_idx,
                                    old_speaker=old_speaker,
                                    new_speaker=old_speaker,
                                    old_text=old_text,
                                    new_text=new_box.clean_text,
                                    file_path=str(self.current_file_path) if self.current_file_path else "",
                                    box_uid=b_uid,
                                    source="mtl",
                                    old_seg_texts=old_segs,
                                    new_seg_texts=new_segs,
                                )
                            )
                    except Exception as exc:
                        self.logger.warning(
                            "MTL",
                            f"Failed applying translation to Box {found_idx + 1}: {exc}",
                        )
                        notice = f"Translation result could not be applied: {exc}"
                        self.show_toast(notice)
                        self.lbl_status.config(text=notice)
                        continue
                    self._latest_applied_mtl_seq[b_uid] = req_seq
                    self._modified_boxes.add(found_idx)
                    self._track_modified_box_uid(found_idx)
                    self._mark_document_dirty(self.current_file_path)
                    self._dirty_state_changed()
                    self._update_views()
                    self.show_toast(f"✓ Translated Box {found_idx + 1} via {engine_name}")
                    self.lbl_status.config(text=f"Box {found_idx + 1} translated via {engine_name}")

                elif kind in ("box_error", "error"):
                    if kind == "box_error":
                        _, req_meta, err_str, engine_name = msg
                    else:
                        _, req_meta, err_str = msg
                        engine_name = self.mtl_config.active_engine
                    file_path_str, doc_id, b_uid, src_hash, req_seq = req_meta[:5]
                    req_revs = vars(self).get("_mtl_box_req_revs") if hasattr(self, "__dict__") else None
                    req_rev = req_revs.pop(req_seq, None) if isinstance(req_revs, dict) else None
                    cur_rev = vars(self).get("_mtl_provider_rev", 0) if hasattr(self, "__dict__") else 0
                    if req_rev is not None and req_rev != cur_rev:
                        self.logger.info("MTL", f"Discarded superseded MTL error seq {req_seq} (provider changed)")
                        continue
                    from ui.xuat_cache import external_gated
                    min_seq = vars(self).get("_mtl_min_request_seq", 0) if hasattr(self, "__dict__") else 0
                    if (req_seq != self._mtl_request_seq
                            or req_seq < min_seq
                            or (len(req_meta) > 5 and req_meta[5] != self._xuat_index_seq)
                            or (len(req_meta) <= 5 and external_gated(self))):
                        self.logger.info("MTL", f"Discarded superseded MTL error seq {req_seq} for box {b_uid}")
                        continue
                    if self.current_doc and id(self.current_doc) == doc_id:
                        self.logger.error("MTL", f"Translation failed via {engine_name}: {err_str}")
                        self.show_toast(f"❌ Translation failed: {err_str}")
                        self.lbl_status.config(text=f"Translation failed: {err_str}")

                elif kind == "box_cancelled":
                    req_meta = msg[1] if len(msg) > 1 and isinstance(msg[1], tuple) else ()
                    if len(req_meta) >= 5:
                        req_revs = vars(self).get("_mtl_box_req_revs") if hasattr(self, "__dict__") else None
                        if isinstance(req_revs, dict):
                            req_revs.pop(req_meta[4], None)
            except Exception as exc:
                self.logger.exception("MTL", exc)

    except host.queue.Empty:
        pass
    finally:
        if (
            (getattr(self, "_mtl_pending", 0) > 0 or not self._mtl_queue.empty())
            and self.winfo_exists()
            and not getattr(self, "_destroyed", False)
        ):
            self._mtl_poll_job = self.after(50, self._poll_mtl_queue)


def on_batch_translate(self) -> None:
    """Open automated batch translation dialog."""
    if not self.current_doc or not self.current_doc.boxes:
        host.messagebox.showwarning("No Story Open", "Open a story bundle or text file first.")
        return
    host.BatchTranslateDialog(self)
