# Segment 6 — ADV Commands, Local Overrides, Dialogue Ruler & Inspector

**Repository:** `ImaterialC/Misora-Editor`  
**Target:** `v1.5.9` · `main@24380f09d8db820cfea581655af3e73e7e49800a`  
**Review:** blind, adversarial Segment 6  
**Status:** completed; one reproducible operational defect found  
**Auditor basis:** uploaded `Misora-Editor-main.zip` plus uploaded CDN samples

## Executive result

| Lens | Result | Summary |
|---|---|---|
| Bug / data corruption / crash | **1 × P2** | PA-04 continuation ownership validation confuses physical record indexes with compacted active-record indexes after a tombstone. It fails closed; no record corruption was observed. |
| Operational / UX blocker | **1 × BLOCK** | A normal dialogue box after the PA-04 group becomes uneditable (both local override and existing-setter simulation can report `unsafe`) after an unrelated earlier record is tombstoned. |
| Overengineering / bloat | **No finding** | The reviewed pure planning/replay helpers and UI responsibilities are reasonably separated; no material complexity or redundant abstraction was demonstrated in this scope. |

**No P0/P1, destructive splice, binary round-trip, or Undo/Redo corruption was reproduced.** The only actionable finding is the PA-04/tombstone index-space defect below.

Evidence labels used here:
- **PROVEN-IN-SANDBOX** — reproduced with executable tests against the uploaded source snapshot and/or actual uploaded bundle.
- **SOURCE-OBSERVED** — directly established by the pinned source; no claim of runtime reproduction beyond the stated tests.

## Pin and scope verification

The six scoped source files were fetched from GitHub at the requested commit and their Git blob SHA-1 values were independently recomputed from the uploaded ZIP. All six matched exactly:

| File | Blob SHA-1 at requested pin | Uploaded ZIP |
|---|---|---|
| `core/adv_commands.py` | `0bafe2f85dc3c7b81488af1bdc97c60b814313ac` | MATCH |
| `core/adv_edits.py` | `e61d00a6d037fbd7df95f1a74890ae2c244cfb6e` | MATCH |
| `core/ruler_tiers.py` | `3e3d68285bffcdb97e4050d9f895794737e3e2e3` | MATCH |
| `ui/dialogue_ruler.py` | `90f78a604c9f98574ed8cf241c1b16ad5a45a6d0` | MATCH |
| `ui/adv_inspector.py` | `fdc93d38e8a7fc6eb13f53f2ed9bbdbf388f50cb` | MATCH |
| `core/undo_journal.py` | `32c3dd186aab5be91f6f88587c35a117bb6d5e8f` | MATCH |

Deep review was limited to the five requested implementation/UI files, with `core/undo_journal.py` and the host Undo/Redo adapter inspected only for the requested native ADV interface. Other files are referenced only where required to establish a boundary condition or a cross-file inconsistency.

**Requested symbol-name correction:** this snapshot does not define `assess_adv_edit()` or `plan_adv_edit()` in `core/adv_edits.py`. The existing-setter equivalents are `assess_existing_adv_edit()` (`core/adv_edits.py:199`) and `plan_existing_adv_edit()` (`core/adv_edits.py:300`). The sandbox matrix invoked those actual APIs. The local APIs are `assess_local_adv_override()`, `plan_local_adv_override()`, and `prepare_local_override()` (`core/adv_edits.py:517`, `:528`, `:563`).

## 1. Finding

### F-01 — PA-04 ownership validator uses a physical descriptor index as an active-list index

**Severity:** `P2`  
**Operational classification:** `BLOCK`  
**Evidence:** **PROVEN-IN-SANDBOX**  
**Location:** `core/adv_edits.py:154-173`, especially `:163-169`

`build_artificial_box_descriptors()` supplies descriptor `record_idx` values in the physical `doc.records` coordinate space. `_ownership()` first builds `active` by removing tombstoned records (`:155`), and separately builds `positions` keyed by UID (`:159`). It then indexes the compacted `active` array using the physical descriptor index (`:163-164`) and later repeats the same assumption when retrieving the continuation record and its predecessor (`:166-169`). These coordinate systems cease to align as soon as any record before a PA-04 descriptor is tombstoned.

**Concrete trigger reproduced:**

1. Create a document with three ordinary PRINT boxes separated by TOUCH records: `PRINT A → TOUCH → PRINT B → TOUCH → PRINT C`.
2. Insert a PA-04 continuation box in the middle group with `insert_continuation_box()`.
3. Assess a local ADV override on the final, ordinary PRINT box. Before any tombstone, the assessment is `ok`.
4. Tombstone the first, unrelated record (`doc.removed_records.add(doc.records[0].uid)`) and rebuild boxes.
5. Re-assess the same logical final PRINT box at its shifted box index.

**Observed result:** `before=ok`; `after=unsafe` with reason `Cannot isolate this box safely`. Direct `_ownership()` invocation raises `ValueError: Unsafe continuation descriptors`. This is a false negative: the target is not part of the continuation group and the continuation metadata itself has not changed. The same validation is reached by existing-setter simulation via `_simulate()` (`:179-187`) and local override proof via `_prove_override()` (`:437-462`), so the failure is not limited to one UI action.

**Impact:** the application does not write malformed data—the validator fails closed—but a record tombstone earlier in the document can make an unrelated later dialogue box uneditable while a PA-04 descriptor exists. This is an operational editing blocker, not a demonstrated data-corruption path.

**Minimal fix:** keep descriptor indexes in physical coordinates throughout. Resolve each descriptor record from `doc.records[d["record_idx"]]`, then resolve its active position through `positions[record.uid]`; use that active position for predecessor/adjacency checks against `active`. Do the same for both `descriptors` and `breakers`. Do not use `active[d["record_idx"]]` or `active[i-1]` where `i` is a physical descriptor index. Add a regression test that creates a PA-04 descriptor, tombstones an unrelated earlier record, and verifies that the later ordinary box remains assessable, plannable, binary-round-trippable, and undoable.

## 2. Real CDN `storydata` experiment

### Input recovery and integrity

`storydata_5012006.unity3d` was decoded in the sandbox without installing `UnityPy`: UnityFS v8 → LZ4 block → SerializedFile v22 → `TextAsset.m_Script`. The resulting TextAsset is `storydata_5012006`, with a 35,026-byte script. `StoryDocument.from_binary()` parsed **1,103 records / 68 dialogue boxes**, and `doc.to_binary() == original_script` was **True**.

The other uploaded files were not additional standard storydata scripts: `storydata_movie_501200601.unity3d` contained no `TextAsset`; the two `lipsyncothers_*` samples contained no `TextAsset` either. They were therefore not misrepresented as ADV dialogue AST inputs.

### Per-box / per-command matrix

Every one of the 68 real boxes was assessed for both native commands (36 TEXT_SIZE and 85 CHANGE_WINDOW), with state resolution, existing edit assessment, local assessment, scope assessment, and local planning/preparation wherever a proposal was available. This is **136 box/command evaluations**.

| Metric | ID 36 · TEXT_SIZE | ID 85 · CHANGE_WINDOW |
|---|---:|---:|
| `resolve_document_adv_state`: default value | 6 | 6 |
| `resolve_document_adv_state`: Unknown | 62 | 62 |
| Existing-edit assessment `source` | 68 | 12 |
| Existing-edit assessment `branch` | 0 | 56 |
| Local assessment `ok` | 5 | 5 |
| Local assessment `branch` | 63 | 63 |
| `assess_adv_scopes`: `ok` / `branch` | 5 / 63 | 5 / 63 |
| Local plans passed to `prepare_local_override()` | 5 | 5 |

The sample contains no ID-36 setter, hence the existing-setter path cannot edit it (`source` refusal). The real state resolver marks the post-branch path as unknown: `resolve_document_adv_state()` latches `branch` once any command in `BRANCH_COMMANDS` (7/8/11) is seen (`core/adv_commands.py:295-302`). The five local candidates per command occur before that conservative branch barrier; 63 later/covered boxes per command are refused. This is consistent with the module's declared script-order-only/read-only projection (`core/adv_commands.py:1-4`) and is **not** reported as a defect: no CFG/runtime reachability claim is made.

`assess_adv_scopes()` produced the same 5 eligible / 63 branch-refused split for both commands. All ten available local proposals successfully reached `prepare_local_override()`.

## 3. Synthetic local splice stress matrix

For successful cases, the harness checked all of the following: preview plan → `prepare_local_override()` → `DocumentRecordsDelta.native_adv_override` payload validation → `command_only()` classification → effective-value invariance for every non-target box → `StoryDocument.to_binary()` / `StoryDocument.from_binary()` round-trip → `replay_local_override_matches()` in both directions → local undo restoration with `local_result_matches()` → exact pre-edit snapshot restoration.

**PROVEN-IN-SANDBOX — successful cases:**

- First box / first PRINT, multi-segment box: both 36 and 85.
- Last box / EOF omission: both 36 and 85; one setter inserted, no unnecessary restore.
- Consecutive boxes sharing a 36 setter, and consecutive boxes sharing an 85 setter followed by a native reset.
- Multi-segment PRINT boxes and surrounding voice cues (ID 12 / VO).
- `41 WINDOW_VISIBLE=true` before and after a target box; visibility is treated as an insertion boundary and preserved.
- `10 TOUCH` before and after a target box; touch boundaries are preserved.
- `125` records before and after target boxes using the AST fixture's `end` name.
- Sequential mixed edits (36 followed by 85) on the same target; target effective state became `(size=38, window=3)` while all non-target effective states remained unchanged.
- `command_only()` returned true for native-only splices; serialization and replay checks passed.

A CHOICE (ID 11) before the later target produced the expected refusal: `branch / Branch path unknown`. This is a safety refusal, not a failed test.

**PROVEN-IN-SANDBOX — failing regression:** F-01 above. The PA-04 descriptor/tombstone case was the only reproduced unexpected failure in the synthetic splice matrix.

### Value-domain boundaries

A separate exhaustive plan loop checked every TEXT_SIZE integer **4 through 100 inclusive** (excluding the unchanged current value, which is correctly a no-op), and each valid CHANGE_WINDOW value **1, 2, 3** from a current value of 2. All valid alternatives produced proposals and were preparable. Values `3`, `101`, `0`, window `0`/`4`, booleans, and strings were rejected. The UI parser independently rejects malformed numeric text and leading-zero forms (`ui/adv_inspector.py:512-520`).

## 4. Native `DocumentRecordsDelta` Undo/Redo interface

**PROVEN-IN-SANDBOX:** the local override payload is carried as `native_adv_override=(lifetime, target, specs)` while the single-source setter operation uses `native_adv=(lifetime, target, argument)`. `DocumentRecordsDelta.is_native_adv` includes either form (`core/undo_journal.py:103-125`). The journal rejects batched or invalid native payloads and restores both history stacks/revision if publication fails (`core/undo_journal.py:371-383`); normal pop_undo/pop_redo transfers the operation between stacks (`:418-436`).

The host adapter routes override deltas through `valid_native_payload()` and `replay_local_override_matches()` before `_commit_adv_change()` (`misora.py:13853-13870`); the ordinary native path separately checks lifetime, target source, and current argument before mutation (`:13872-13899`). The v1.5.5 host-kernel tests verified deterministic preview IDs, stale-preview refusal, two inserted records, Undo/Redo restoration, preservation of an unrelated text edit outside the target, rejection of tampered/tombstoned deltas, and rollback on publish/checkpoint failures.

Relevant test run:

```text
python -m pytest -q tests/test_bugfix_w1b_replace_undo_save_kernel.py \
  -k 'local_preview_stable_apply_undo_redo_and_baselines or \
      rollback_on_rebuild_publish_checkpoint_and_undo_redo_failures or \
      tampered_delta_tombstone_and_lifetime_rejected'
3 passed, 47 deselected
```

No native ADV Undo/Redo inconsistency was reproduced. F-01 is a preflight availability failure before a delta is committed, not a failure in the delta replay contract.

## 5. Ruler and Inspector review

### `core/ruler_tiers.py`

**SOURCE-OBSERVED:** the legacy adapter retains the 54d / 59d / 66d / 74d breakpoints and five-tier behavior (`core/ruler_tiers.py:23-40`, `:76-117`). The `s23-normal` profile is the explicit seven-step calibration ladder: `57/3`, `60/3`, `67/4`, `72/4`, `96/5`, `115/5`, `144/6` (digits / maximum lines) (`:174-183`). Width mappings must contain positive, nondecreasing integer measurements (`:208-226`); the calibrated evaluator rejects invalid measurements and uses inclusive thresholds (`:229-268`).

**PROVEN-IN-SANDBOX:** all existing `TestV153DialogueResize` tests passed, including exact and ±1 horizontal boundaries, vertical limits 1/3/4/5/6/7 lines, missing/invalid measurements, the legacy adapter, and calibrated profile validation. No off-by-one or out-of-range selection defect was reproduced.

### `ui/dialogue_ruler.py`

**SOURCE-OBSERVED:** drawing returns early for an unmapped canvas, insufficient width/height, or unavailable measurements (`ui/dialogue_ruler.py:7-10`). The only production caller passes `metrics["tier_widths_px"]` from `_measure_clean_dialogue()` (`misora.py:10513-10518`); the calibrated measurement helper returns either a complete valid mapping or `{}`. Thus the indexed width lookups in the drawing routine are supplied by a guarded caller, and no partial-width `KeyError` was reproduced. Label/tick drawing is clipped against the viewport and selection bounds (`ui/dialogue_ruler.py:19-72`).

### `ui/adv_inspector.py`

**SOURCE-OBSERVED:** `open()` cancels any prior edit, checks availability, flushes/reconciles pending dialogue/speaker/Quick Edit state, rechecks availability, then snapshots its edit context (`ui/adv_inspector.py:417-433`). `_choose()` rejects a changed proposal target or context (`:523-547`); `_apply()` checks the selected value and target again before delegating to host validation (`:556-565`). The host `_adv_flush()` verifies widget ownership, pending speaker focus-out, single-source dirty state, commits the pending editor source, and verifies post-commit document/box identity (`misora.py:10058-10089`). No focus/dirty-flush race was reproduced.

Teardown cancels the pending `after_idle` alignment and removes both `StringVar` traces before invalidating pending work (`ui/adv_inspector.py:224-238`). Theme handling uses contrast helpers for field text and menu labels (`:275-328`).

**PROVEN-IN-SANDBOX:** Xvfb-backed Tk tests covered edit keyboard flow, paste/preset validation, Escape/Tab/focus, hide/destroy during a pending edit, weak-reference collection of a destroyed inspector, callback cancellation, missing file path, unsaved marker behavior, layout placement, persistence failure, and Dark/Light theme contrast/clipping at 125% scaling / 1366×768. They all passed.

```text
Xvfb :97; DISPLAY=:97 python -m pytest -q tests/test_v154_adv_live_tk.py
8 passed, 7 subtests passed
```

## 6. Scope-boundary observations (not additional Segment 6 findings)

1. **Native setter API naming:** the requested names `assess_adv_edit` / `plan_adv_edit` are absent; use the explicit `*_existing_adv_edit` names documented above. This is an audit-call contract mismatch, not an application defect.
2. **Command-ID naming discrepancy outside the deep scope:** `core/adv_commands.py:30-31,60,144` identifies IDs 11/12/41/125 as CHOICE/VO/WINDOW_VISIBLE/REPLACE_ATLAS. The out-of-scope AST map labels those IDs as `wait`/`touch`/`bloom`/`end` (`core/story_ast.py:45-59`); PA-04 also treats ID 125 as an end marker (`core/continuation_box.py:210`). The actual sample's ID-12 records carry `vo_...` arguments and ID-41 records carry boolean arguments, consistent with the ADV table for those two IDs. The sample has no ID-125 records. Therefore the requested synthetic “125 END” adjacency was exercised structurally, but this Segment 6 run does **not** claim to resolve the semantic authority for ID 125. That should be reconciled in the AST/command-table audit, not silently inferred here.

## 7. Test run summary

| Experiment / suite | Result |
|---|---:|
| Real `storydata_5012006` parse + original binary round-trip | 1,103 records / 68 boxes; exact round-trip |
| Real ADV matrix | 136 box/command evaluations; 10 local proposals prepared |
| Synthetic splice matrix | All listed boundary/mixed cases passed; PA-04/tombstone reproduced F-01 |
| Exhaustive size/window proposal domains | 4–100 and 1–3 accepted; invalid boundaries/types refused |
| `tests/test_pa04_headless_contract.py`, `tests/test_stab_w1_05_ast_voice_span.py`, `tests/test_pa01_layout_helpers.py` | 66 passed, 136 subtests passed |
| Focused host native ADV Undo/Redo kernel | 3 passed, 47 deselected |
| `tests/test_v154_adv_live_tk.py` under Xvfb | 8 passed, 7 subtests passed |
| `TestV153DialogueResize` focused rerun | 7 passed, 25 subtests passed |

## 8. Recommendation

Fix F-01 by consistently translating physical descriptor indexes through the descriptor record UID into the active-record coordinate space. Add the tombstone-before-PA04 regression at both local and existing-setter preflight layers. No broader redesign of the local splice planner, native delta payload, ruler model, or inspector lifecycle is justified by this Segment 6 evidence.
