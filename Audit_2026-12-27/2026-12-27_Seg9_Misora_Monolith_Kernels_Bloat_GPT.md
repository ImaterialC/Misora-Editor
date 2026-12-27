# Segment 9 — Independent Adversarial Audit: Misora-Editor v1.5.9

| Field | Value |
|---|---|
| Repository | ImaterialC/Misora-Editor |
| Requested target | main@24380f09d8db820cfea581655af3e73e7e49800a (v1.5.9) |
| Inspected file | misora.py — 18,630 lines |
| Review date | 2026-12-28 (Asia/Jakarta) |
| Method | AST inventory, source tracing, isolated MisoraApp.__new__ headless probes with deterministic fault injection |

## Executive summary

**Disposition: NOT SAFE TO ACCEPT without fixing the P1 reload/data-loss path and the transactional P2 defects.** The audit reproduced one silent unsaved-edit loss path, three mutation/rollback consistency failures, and one teardown-abort failure. Preferences atomic replacement, metadata remapping, external-bundle conflict preflight, native ADV rollback, and stale MTL/XUAT result gating passed the specific probes described below; these passes do not certify untested branches.

| ID | Lens | Severity | Finding | Evidence |
|---|---|---:|---|---|
| S9-01 | BUG / DATA LOSS + BLOCK | P1 | Reload discards dirty story/text documents without confirmation | PROVEN-IN-SANDBOX + SOURCE-OBSERVED |
| S9-02 | BUG / DATA INTEGRITY | P2 | Box Paste Insert can leave partial boxes without Undo or dirty mark | PROVEN-IN-SANDBOX |
| S9-03 | BUG / DATA INTEGRITY | P2 | Failed Undo delta can mutate model before throwing; operation is restored as if rolled back | PROVEN-IN-SANDBOX |
| S9-04 | BUG / DISK-STATE CONSISTENCY | P2 | Replace All may write a bundle but record/count it as failed when post-write backup fails | PROVEN-IN-SANDBOX |
| S9-05 | CRASH / OPERATIONAL | P2 | One child cleanup exception short-circuits teardown and prevents root destruction | PROVEN-IN-SANDBOX |

No P0 finding. P1 is direct user-triggerable loss of uncommitted document state. P2 findings require a collaborator or I/O failure at a narrow point, but violate transaction, undo, or shutdown guarantees.

## Artifact provenance and limitations

The supplied ZIP has no .git metadata. Its PROJECT_STATE.md identifies v1.5.9 / 2026-12-27 and __init__.py:2 reports version 1.5.9, but the archive cannot cryptographically prove byte identity with the requested commit. This review is therefore pinned to the requested target by supplied identification; hashes of inspected bytes:

- misora.py SHA-256: 96af4803ffc88b0d38cb8723a5379c3bf9cdba5f0697027fb6cec82052356565
- Uploaded ZIP SHA-256: aa4f787fc9b0d43920154527637bf05b18a00c671ecf6c87e8751944ff46ecb3

Headless probes isolate the application object and inject deterministic faults; they are not a full Tk GUI integration test, Unity bundle corpus test, or multi-process race test. PROVEN-IN-SANDBOX means the described behavior was observed in a controlled probe. SOURCE-OBSERVED means the flow exists in source but was not separately reproduced.

---

# 1. BUG / DATA CORRUPTION / CRASH

## S9-01 — P1: Reload silently discards dirty non-subtitle documents

**Evidence:** PROVEN-IN-SANDBOX + SOURCE-OBSERVED  
**Locations:** misora.py:12337–12346 (on_reload); 5478–5821 (open_file); destructive cache replacement at 5716–5740 and 5791–5804; state-only helper at 12082–12120.

**Trigger:** Open a story bundle, v2 document, or plain text document; make an unsaved edit; invoke Reload.

on_reload() prompts to discard only when vars(self).get("subtitle_session") is truthy. For every non-subtitle document, it falls directly through to open_file(current_file_path, reload_from_disk=True), even when self.is_dirty is true.

open_file() stages bytes from disk, calls _save_active_document_state() (which writes active view/document state to the in-memory open_documents cache, not the source file), then removes and disposes the prior cache entry during reload. The staged disk copy replaces it. There is no corresponding dirty-document confirmation on that path.

**Probe:**
- open_file_called /tmp/unsaved.unity3d True
- reload_probe {'reload': 1, 'prompt': 0}

The probe observed reload_from_disk=True and zero messagebox.askyesno calls. Source tracing confirms the old cached document is evicted and the disk-staged copy installed; _save_active_document_state() is not a disk save.

**Impact:** Unsaved story/text edits can disappear immediately on Reload without a destructive-action prompt.

**Minimal fix:** Before staging or mutating caches, determine dirty state from both the active state and matching open_documents entry. Ask for explicit Save / Discard / Cancel for every document kind. Cancel must leave document, cache, dirty flags, lifetime, and file untouched. Add regression tests for story, v2, plain text, and subtitle documents.

## S9-02 — P2: Box Paste Insert is not exception-atomic

**Evidence:** PROVEN-IN-SANDBOX  
**Locations:** misora.py:8354–8395 (Insert transaction inside on_box_paste, 8236–8534).

**Trigger:** Paste multiple boxes in Insert mode and make sync_manager.register_jp_key() or _track_modified_box_uid() raise after the first insert_box() mutation.

The method begins an Undo batch at 8354, mutates boxes at 8358, then registers UID/JP-key state and modified-UID tracking at 8366–8369. It records BoxStructuralDelta only after the full loop at 8371. The finally block only calls end_batch() at 8380–8381; it does not restore the document. Dirty marking occurs later at 8392.

**Probe:**
- injected JP cache registration RuntimeError
- resulting boxes: ['existing', 'one'] (original count was one)
- Undo stack: 0; batch depth: 0; active batch: None
- dirty marker called: False

The first inserted box remained; no Undo operation or dirty mark was produced.

**Impact:** The document can be modified while the application considers it clean and has no Undo path.

**Minimal fix:** Stage all boxes and metadata off-document, then publish and record one delta only after all preconditions succeed; or snapshot document/metadata/JP-key state and restore it on any exception. Dirty marking must be inside the same commit boundary. end_batch() is not rollback.

**Related SOURCE-OBSERVED window:** Replace mode also performs JP-key unregister/register after replacing boxes but before recording its structural delta (8500–8523). An exception there can similarly leave a changed document without the journal record.

## S9-03 — P2: Undo reports rollback although the failing delta may already have mutated the model

**Evidence:** PROVEN-IN-SANDBOX  
**Locations:** misora.py:13458–13506 (on_undo); 13917–13969 (_apply_delta BoxEditDelta); 13469–13474 (_restore_failed_undo_op).

**Trigger:** Create a Box Edit Undo operation; make _mark_document_dirty() raise after current_doc.inject_box() succeeds during reverse application; invoke Undo.

The Box Edit branch mutates the model at 13951, then updates modified state and calls _track_modified_box_uid() / _mark_document_dirty() at 13966–13967 without local rollback. on_undo() appends a delta to applied_deltas only after _apply_delta() returns successfully. If the first delta mutates and then throws, it is absent from applied_deltas. The failure handler therefore restores the operation to the Undo stack without applying the forward delta to reverse the partial mutation, then reports “the batch was rolled back and restored.”

**Probe:**
- direct _apply_delta fault: model changed before exception
- on_undo status: “Undo aborted; the batch was rolled back and restored” with injected post-mutation failure
- after abort: model reflected the reverse edit; undo_stack=1; redo_stack=0; revision=1

**Impact:** Model and Undo stack diverge. Since dirty marking failed, the altered model may also remain unsaved without normal dirty/checkpoint behavior.

**Minimal fix:** Make every _apply_delta branch locally exception-safe: capture pre-operation values/flags and restore them if post-mutation bookkeeping, dirty marking, or refresh throws. The outer Undo transaction must also include the currently failing delta in rollback once it has begun mutating. Do not claim rollback unless it actually occurred. Add fault-injection tests for BoxEditDelta and MetadataDelta.

**Adjacent SOURCE-OBSERVED risk:** MetadataDelta calls set_metadata() at 13978 and _mark_document_dirty() at 13981 without a compensating restore if dirty marking fails.

## S9-04 — P2: Replace All can write a bundle but report zero replacements and omit its Undo delta

**Evidence:** PROVEN-IN-SANDBOX  
**Locations:** misora.py:13142–13165 (bundle write/backup order); 13193–13196 (per-file exception handler); 13310+ (BulkFileDelta aggregation).

**Trigger:** Run Replace All on a matching bundle; allow the original backup and _save_bundle_for_doc() to succeed; force the second shutil.copy2()—the post-write “mod” backup—to fail.

The method copies the original file to an orig backup, writes the bundle, then creates the mod backup. The per-file delta is appended only after both backups. If the second copy raises, the exception handler records an error but does not restore the just-written bundle. There is no per-file delta for Undo aggregation.

**Probe:** Initial bytes were ORIGINAL_BUNDLE. The save stub wrote REPLACED_BUNDLE, then the second backup copy raised an injected disk-full error. Result:
- status: Updated 0 file(s), 1 warning/error
- completion dialog: replaced across 0 files
- target bytes after: REPLACED_BUNDLE
- original backup exists; no normal delta was recorded

The original backup exists, so this probe does not demonstrate unrecoverable byte loss. It demonstrates a disk write absent from success count and Undo journal.

**Impact:** Disk state changes while the operation reports failure/zero replacements and leaves no normal Undo entry. The backup is only a manual recovery artifact.

**Minimal fix:** Treat a successful _save_bundle_for_doc() as the transaction mutation point. If a later step fails, atomically restore the original backup and refresh/reload affected caches; alternatively record a recoverable delta immediately after the write and make post-write backup optional. Report the actual disk state accurately if rollback fails.

## S9-05 — P2: Teardown is not failure-isolated

**Evidence:** PROVEN-IN-SANDBOX  
**Locations:** misora.py:1438–1445 (_teardown_app_resources); 1673 (_cleanup_drag_and_drop); 1679–1726 (destroy).

**Trigger:** Set _subtitle_workspace to a child whose destroy() raises (for example, an already-destroyed Tk child); call teardown/destroy, then retry.

_teardown_app_resources() sets _teardown_done=True at 1442 before calling _subtitle_workspace.destroy() at 1444, outside a try. If that call raises, _destroyed=True at 1445, controller/modal/worker cleanup, Tk reference detachment, and _cleanup_drag_and_drop() at 1673 are skipped. A second teardown returns immediately because _teardown_done is already true. destroy() calls teardown before reaching environment disposal and super().destroy() at 1726, without protecting the first call with finally.

**Probe:**
- first teardown: RuntimeError; child destroy called once; _teardown_done=True
- second teardown: child destroy still called once; _destroyed remained unset

**Impact:** One stale child can abort application shutdown; later cleanup and root destruction are skipped, and the early idempotence flag prevents retry.

**Minimal fix:** Isolate cleanup per resource, catch/log expected tk.TclError, and continue. Track per-resource completion or set the global done flag after all cleanup phases have been attempted. Protect final super().destroy() with finally.

---

# 2. OPERATIONAL / UX BLOCKER (BLOCK)

The confirmed blocker is S9-01: Reload is presented as a normal action for story/text documents but silently discards dirty state without a destructive-action prompt. Acceptance criterion: all document kinds share one dirty-state policy, and Cancel causes no cache, journal, lifetime, or file mutation.

No separate async-worker UX blocker was confirmed in the tested queue paths. Stale MTL document results and stale XUAT generations were correctly discarded in the probes.

---

# 3. OVERENGINEERING / BLOAT (OVERENG)

## AST inventory

| Measure | Result |
|---|---:|
| MisoraApp methods | 323 |
| Methods over 200 lines | 15 |
| Largest method: on_replace_all | 668 lines |
| _apply_delta | 520 lines |
| on_replace_all + _apply_delta | 1,188 lines |
| except Exception: pass handlers | 141 |
| Pass-only handlers of all exception types | 168 |
| Conservative same-block unreachable scan | 0 |
| Full-repo private zero-reference candidates | 4 |

The 141 count is specifically handlers catching Exception whose entire handler body is pass. The 168 total also includes typed TclError, queue.Empty, I/O/Unicode/JSON, and other exception tuples.

The duplicate-name scan flagged two pairs, but both are valid property getter/setter pairs, not overwritten implementations:
- dialogue_font_family: getter 2451–2453; setter 2456–2458.
- dialogue_font_size: getter 2461–2463; setter 2466–2468.

No same-block statements after unconditional Return/Raise/Break/Continue were found by the conservative scan. This does not rule out dynamic dead code.

## Concrete extraction candidates

| Method | Lines | LOC | Candidate seam |
|---|---:|---:|---|
| on_replace_all | 12686–13353 | 668 | Separate match planning, dirty-document conflict review, per-file backup/write/rollback, cache refresh, delta aggregation, UX summary. |
| _apply_delta | 13853–14372 | 520 | Dispatch by delta type; each handler owns preconditions, mutation, rollback, dirty marking, and refresh. |
| __init__ | 656–1171 | 516 | Extract config/state, Tk shell/layout, controllers/menus, worker queues, and event bindings; preserve initialization order. |
| _show_paste_preview_and_apply | 16843–17270 | 428 | Separate decode/validation, target mapping, candidate staging, delta construction, and commit/rollback. |
| _apply_styles | 3185–3607 | 423 | Extract style appliers by widget family. |
| _apply_theme_and_fonts_live | 2495–2901 | 407 | Separate theme normalization, font derivation, widget application, and cache invalidation. |
| apply_auto_word_wrap | 18009–18380 | 372 | Move measurement/line breaking/wrap policy into pure helpers; retain Tk selection/text publication in UI adapter. |
| open_file | 5478–5821 | 344 | Separate disk staging, dirty preflight, current-document transition, cache eviction/disposal, UI publication. |
| on_box_paste | 8236–8534 | 299 | Split clipboard decode, Insert transaction, and Replace transaction; share atomic journal/metadata commit. |
| _on_mtl_all_script_translate_all | 15399–15687 | 289 | Separate request-batch planning/invalidation from presentation and result application. |
| on_save | 11819–12080 | 262 | Split preflight/conflict, serialization/write, fingerprint/checkpoint publication, and secondary XUAT sync. |
| _update_views | 5823–6082 | 260 | Separate page/body render, sidebar/card refresh, and selection/scroll restoration. |
| _commit_speaker_edit | 9228–9484 | 257 | Separate validation, model+journal commit, and post-commit view/metadata effects. |
| _teardown_app_resources | 1438–1673 | 236 | Split failure-isolated cleanup groups with per-resource idempotence. |
| on_delete_artificial_box | 7686–7920 | 235 | Separate policy/confirmation, structural mutation+journal, and cache/JP-key reconciliation. |

Near-threshold kernels: _load_user_prefs (1812–2010, 199 lines), _save_document_entry (12139–12335, 197), _save_user_prefs (2125–2278, 154), _poll_mtl_queue (15887–16037, 151), _snapshot_and_remap_doc_metadata (10948–11056, 109), _reload_diverged_entry_from_disk (11058–11182, 125), and _poll_xuat_index_queue (17667–17789, 123). Do not split solely to meet an arbitrary size threshold.

## Dead-code candidates and shadowing review

The initial scan found 43 private methods without an in-file self reference. After scanning Python sources across the repository, four had no direct Python reference:
- _detect_active_preset_name — 2419–2424
- _copy_single_card_dialogue — 6848–6854
- _card_shortcut_wrap — 6856–6866
- _push_undo — 7023–7025; documented as a fallback compatibility hook/no-op

These are candidates only. Dynamic getattr, decorators, callback registrations, external integrations, and plugin code may create references that a static scan cannot see. Confirm runtime contracts before removal.

## Silent exception suppression

Classify each of the 141 broad Exception/pass handlers as expected cleanup, optional UI decoration, or state/data operation. For cleanup, catch narrow expected exceptions and record a debug trace; for UI decoration, retain best-effort behavior but log once; for state/data operations, propagate or return explicit failure while restoring transaction state. Do not apply a global broad-exception replacement.

---

# 4. Mandatory kernel probes — results

| Kernel | Result | Evidence |
|---|---|---|
| _save_user_prefs (2125–2278) | PASS | Successful save preserved existing keys and persisted new workflow/default key. Injected os.replace failure returned False, preserved original target, and removed temp file. |
| _snapshot_and_remap_doc_metadata (10948–11056) | PASS | Matching structural signatures with regenerated record UID remapped lock and JP metadata; changed locked structure rejected. |
| _check_external_bundle_conflict_before_save (11250–11309) | PASS | External byte change refused and baseline fingerprint retained; matching fingerprint passed with expected SHA. Tested preflight only, not every write race. |
| _commit_adv_change / _apply_native_adv (510–561; 10133–10174) | PASS | _mark_document_dirty failure restored original doc.records and dirty flags. |
| _poll_mtl_queue (15887–16037) | PASS | Stale result with old document lifetime drained/discarded and did not mutate new document. |
| _poll_xuat_index_queue (17667–17789) | PASS | Stale generation dropped; current index preserved and poll rescheduled. |
| _teardown_app_resources (1438–1673) | FAIL | S9-05 reproduced. |
| on_reload / open_file (12337–12346; 5478–5821) | FAIL | S9-01 reproduced; no confirmation prompt. |
| on_box_paste (8236–8534) | FAIL | S9-02 reproduced; partial mutation, empty Undo stack, no dirty mark. |
| _apply_delta / on_undo (13853–14372; 13458–13506) | FAIL | S9-03 reproduced; operation restored but failing delta not reverted. |
| on_replace_all (12686–13353) | FAIL | S9-04 reproduced; disk bytes changed, success count zero, no normal delta for file. |

### tk.Misc / __new__ stub caveat

A completely uninitialized MisoraApp.__new__(MisoraApp) has no Tk interpreter attribute. tk.Misc.__getattr__ can recurse while resolving missing Tk attributes; a bare raw.winfo_exists() probe produced RecursionError. The application has _safe_host_attr at misora.py:576, but direct getattr(self, ...) calls remain common, including _teardown_done at line 1440. This is a headless-stub construction hazard, not evidence of a production crash after Tk initialization. Probe harnesses should set a minimal .tk sentinel or override __getattr__ to raise AttributeError without delegating to tk.Misc.

---

# 5. Recommended remediation order

1. **P1 / BLOCK — S9-01:** add shared dirty-state reload preflight for all document kinds.
2. **P2 — S9-02 and S9-03:** make Box Paste and each Undo delta exception-atomic; add post-mutation fault-injection tests.
3. **P2 — S9-04:** restore the original bundle or preserve a recovery/Undo delta if post-write backup creation fails; align status with actual disk state.
4. **P2 — S9-05:** make teardown best-effort per resource and guarantee root destruction in finally.
5. **OVERENG:** extract transaction helpers only after characterization tests; prioritize on_replace_all, _apply_delta, open_file, on_box_paste, and _teardown_app_resources. Avoid a broad rewrite as part of these fixes.

## Final assessment

The most important defect is not method size: non-subtitle Reload can silently erase unsaved work. Several transaction paths also mutate before all fallible bookkeeping/journal steps succeed, while their error handlers assume the mutation never happened. Save-conflict and native ADV code demonstrate existing patterns for explicit preflight and rollback; apply those patterns consistently to reload, Box Paste, Undo delta application, and Replace All. The asynchronous stale-result gates examined here behaved correctly in the tested stale-generation/document-lifetime probes.
