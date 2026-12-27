# Segment 6 — Blind Adversarial Audit: `ImaterialC/Misora-Editor` @ v1.5.9
Pins: `main@24380f09`, `ai-slices@3af4fae6afbffd86d6be7cc1605fe9594890e502`
Scope (ONLY the 7 pinned raw artifacts): `core/adv_commands.py`, `core/adv_edits.py` (slices 01_L1-332 + 02_L333-683), `core/ruler_tiers.py`, `ui/dialogue_ruler.py`, `ui/adv_inspector.py` (slices 01_L1-267 + 02_L268-617).

## Methodology & integrity notes (read first)
- **Sandbox:** Python 3.10.9, no network egress (raw fetch into the sandbox was blocked), no `_tkinter`. Sources were retrieved via the pinned raw URLs and executed against synthetic `StoryDocument`/`Record`/`Box`/`Seg` ASTs plus a contract-faithful stub of `core.continuation_box.build_artificial_box_descriptors` and a fake `tkinter` (logic-level method tests only; no live Tk).
- **Line-number calibration:** the raw extractor collapses PEP8 double blank lines to single. I reconstructed canonical spacing and **calibrated to the guaranteed slice lengths**: `adv_edits.py` = 683 lines (332+351) and `adv_inspector.py` = 617 lines (267+350) — these citations are exact. Full-file citations (`adv_commands.py`=326, `ruler_tiers.py`≈283, `dialogue_ruler.py`=74) use the same double-blank reconstruction and are internally consistent (±1–2 on `ruler_tiers.py` only).
- **Proof status:** only findings marked `PROVEN-IN-SANDBOX` were executed to completion (T1–T4 below). Tool quota was exhausted before the local-override/replay/UI-method stress battery could run; all other findings are `SOURCE-OBSERVED` with a concrete trigger that follows deterministically from the pinned code. They are **not** claimed as sandbox-proven.
- **Prompt discrepancy:** the brief lists “`125 END`”, but the pinned `OFFICIAL_COMMAND_NAMES` transcribes `125: "REPLACE_ATLAS"` (there is no `END`; `127: "MAX"`). `125` was treated as a non-tracked passthrough. Flagging so the segment brief can be corrected.
- **Out-of-scope dependencies** (not read, per instructions): `core/story_ast.py`, `core/continuation_box.py`, `ui/theme_utils.py` (`_wcag_muted_fg`, `best_contrast_fg`), `ui/widgets.py`, `ui/pa01_layout.py`, and the host `app._adv_*` methods. Findings that depend on them are annotated.

---

## LENS 1 — BUG / DATA CORRUPTION / CRASH (P0/P1/P2)

### B1 · P2 · PROVEN-IN-SANDBOX — `ruler_help` treats a HIDDEN window (`41 false`) as “visibility known”
- **Cite:** `ui/adv_inspector.py:70` (`if not any(s.get(WINDOW_VISIBLE) for s in state.segments):` → `rows.append("Visibility unknown")` at :71).
- **Mechanism:** `SegmentAdvState.get()` returns an `AdvSetting` dataclass instance, which is always truthy (no `__bool__`/`__len__`). A `41 WINDOW_VISIBLE false` setting therefore satisfies `any(...)` exactly like `true`, suppressing the “Visibility unknown” warning even though the window is explicitly hidden and the capacity reference is meaningless.
- **Repro (executed):** doc `[41 false, 36 23, PRINT]` → `ruler_help(...)` contains **no** “Visibility unknown”; doc `[36 23, PRINT]` (no visibility setter) → warning **present**. Confirmed both branches in-sandbox.
- **Minimal fix:** test the parsed value, e.g. `if not any((s.get(WINDOW_VISIBLE) or AdvSetting(...)).value is True ...)` → practically: `vis = [s.get(WINDOW_VISIBLE) for s in state.segments]; if not any(v is not None and v.value is True for v in vis): rows.append("Visibility unknown")` (and optionally a distinct “Window hidden” note when a `false` is present).

### B2 · P1 (conditional on host apply) · SOURCE-OBSERVED — `replay_matches` is blind to live text edits outside the target (undo clobber risk)
- **Cite:** `core/adv_edits.py:292-294` (live doc compared to expected **only** by `(uid, cmd_id, cmd_name)`); contrast the local path which deliberately tolerates/preserves intervening text via `_same_structure` (`:620`) and `local_override_records` (`:667`).
- **Mechanism:** for a shared/existing edit, `replay_matches` returns `True` even when a non-target PRINT’s `args` differ from both `delta.old_records` and `delta.new_records`. It validates structure, not content. If the host applies `delta.old_records` wholesale on undo (the natural reading of a record-snapshot delta), intervening dialogue text edits are silently reverted. The local-override path was explicitly engineered to avoid this; the shared path lacks the equivalent guard.
- **Trigger:** shared `36` edit on box #1 → edit text of box #9 → undo the shared edit. `replay_matches(doc, delta, reverse=True)` still returns `True` although box #9 text ≠ `delta.old_records`.
- **Minimal fix:** mirror the local path — compare live vs expected with a `_same_structure`-style tolerant check and re-apply only the target row onto the live records (preserve surviving live `Record` objects), or reject when non-target live args differ.
- **Caveat:** actual data loss depends on the host’s apply semantics (out of scope); the asymmetry itself is in the pinned file.

### B3 · P2 · SOURCE-OBSERVED — `prepare_local_override` trusts stale `target.gaps`; no neighbor revalidation
- **Cite:** `core/adv_edits.py:563-566` (`prepare_local_override`) + `_prove_override` `:437-463` (proves semantics/shape/ownership but **never** checks that each inserted record actually landed between `spec[6]`/`spec[7]`).
- **Mechanism:** gaps are physical positions captured at plan time. If the document mutates between preview and commit, `_splice` inserts at the stale offsets. `_prove_override` can still pass when the projection is semantically unchanged, yielding a delta whose recorded `(pos, prev, following)` no longer matches live adjacency. Later `replay_local_override_matches` re-derives `_local_candidate(before,…)` and requires `info.target == target` (`:638`), so the mismatch makes the edit **un-undoable** through the validated path.
- **Trigger:** `plan_local_adv_override(doc, i, 36, 40)` → insert an unrelated `9 BGM` record before the gap → `prepare_local_override(doc, stale_proposal)` succeeds; specs keep old positions/neighbors.
- **Minimal fix:** in `prepare_local_override` (or `_prove_override`) assert the live neighbors of each inserted uid equal `spec[6]`/`spec[7]`, else raise; the docstring already delegates revalidation to the host — enforce it here too.

### B4 · P2 · SOURCE-OBSERVED — any tombstone before a PA-04 continuation disables ALL adv edits (“unsafe”)
- **Cite:** `core/adv_edits.py:163-164` (`active[d["record_idx"]] is not doc.records[d["record_idx"]]` inside `_ownership`).
- **Mechanism:** `active` is the compacted live list; the check indexes it with a descriptor index and compares identity against the physical `doc.records`. With any `removed_records` entry preceding a continuation, active-index ≠ physical-index, the identity test fails → `ValueError("Unsafe continuation descriptors")` → every `assess_*` returns `unsafe`, regardless of how far the tombstone is from the edited box.
- **Trigger:** doc with a tombstoned record at row 1 and a PA-04 continuation pair at rows 40–41; edit box #1 → `unsafe`.
- **Minimal fix:** compare by record **uid** (or map descriptor indices through the live compaction) instead of positional identity.
- **Caveat:** depends on the real `continuation_box` descriptor index convention (out of scope); the failure holds under either active- or physical-index conventions once tombstones precede continuations. Reproduced against a contract-faithful stub, not the real builder.

### B5 · P2 · SOURCE-OBSERVED — `_context()` crashes on an unsaved document (`current_file_path is None`)
- **Cite:** `ui/adv_inspector.py:413` (`path = Path(self.app.current_file_path).resolve()`), vs `refresh` which guards it at `:285` (`key = str(Path(path).resolve()) if path else None`).
- **Mechanism:** `Path(None)` raises `TypeError`. `refresh` tolerates a `None` path, but `_context()` (called from `open`, `_choose`, and `refresh` when editing) does not. If an unsaved story reaches the inspector edit path, the trace/callback raises an unhandled `TypeError`.
- **Trigger:** `app.current_file_path = None`; open the Size editor → `_context()` `TypeError`.
- **Minimal fix:** guard identically to `refresh`: `p = self.app.current_file_path; path = Path(p).resolve() if p else None`.

### B6 · P2 (latent) · SOURCE-OBSERVED — `draw_calibrated_ruler` KeyErrors on a foreign profile/widths
- **Cite:** `ui/dialogue_ruler.py:28` (`positions[cap]`) and `:58-59` (`positions[digits]` / `tiers[digits]` over `*widths`).
- **Mechanism:** the function assumes `result.effective_limit_digits` and every `widths` key belong to `PROFILE_CALIBRATED_S23_NORMAL.steps`. A legacy result (cap 54/59/66/74) or extra/legacy widths keys raise `KeyError`; there is no `profile_id` guard.
- **Trigger:** call with `evaluate_dialogue_resize(..., PROFILE_LEGACY_54, ...)` result, or widths containing key 54.
- **Minimal fix:** early-return unless `result.profile_id == "s23-normal"` and `set(widths) ⊆ {s.digits for s in steps}` (or `.get` with a skip).

### B7 · P3 · SOURCE-OBSERVED — `exceeds_tier2` semantics diverge between legacy and calibrated profiles
- **Cite:** `core/ruler_tiers.py:241` (legacy passes `legacy.exceeds_tier2`, i.e. effective `tier >= 3`, includes 4-line vertical coupling) vs `:266` (calibrated passes `ht > 2`, horizontal-only).
- **Mechanism:** a narrow 4-line box is `exceeds_tier2=True` under legacy but `False` under calibrated. Any UI that keys “red” styling off `exceeds_tier2` will flag inconsistently across profiles.
- **Trigger:** `line_count=4`, `max_line_px ≤ w57` → compare legacy vs calibrated `exceeds_tier2`.
- **Minimal fix:** unify on the effective tier (`max(ht, vt) > 2`) or document the intentional divergence at the field.

### B8 · P3 · SOURCE-OBSERVED — source listing order is command-first-seen, not script order
- **Cite:** `core/adv_commands.py:302` (`snapshots[uid] = (tuple(current.values()), branch)`); surfaced by `describe_sources`/`ruler_help`.
- **Mechanism:** `current` is keyed by cmd_id; re-setting a command updates its value but keeps its original insertion slot. `tuple(current.values())` can therefore list a higher row before a lower one (e.g. `36@row9` before `85@row5`), so the details pane shows sources out of script order.
- **Trigger:** `36` at row 2, `85` at row 5, `36` again at row 9 → segment settings ordered `[36@9, 85@5]`.
- **Minimal fix:** sort the snapshot rows (`tuple(sorted(current.values()))`) before building settings.

### B9 · P3 · SOURCE-OBSERVED — `_field_value` mangles “Default/Unknown” unsaved markers
- **Cite:** `ui/adv_inspector.py:261-266`.
- **Mechanism:** for values without `" · "` the code appends `"* · Unsaved"`, producing `"Default (~23)* · Unsaved"` / `"Unknown* · Unsaved"`. Color logic still catches it via `endswith(" · Unsaved")`, so this is cosmetic, but the asterisk placement is inconsistent with the `"23* · Script · Unsaved"` form.
- **Minimal fix:** normalize the marker insertion for the no-origin case.

> Contrast note (not a proven defect): `get_tier_palette` (`core/ruler_tiers.py:119`) docstrings “WCAG AA (>= 4.5:1)”. Hand-computed fg-on-band pairs (e.g. dark T1 `#a09ab0`/`#2d2d30` ≈ 5.0:1, light T2 `#8a5300`/`#fff1cc` ≈ 5.6:1) pass; `tick` colors (dark T1 `#858585` ≈ 3.9:1) are below 4.5 but are non-text (3:1 rule). No AA failure is asserted; the blanket claim is simply untested in code. `_wcag_muted_fg`/`best_contrast_fg` are out of scope and were not audited.

---

## LENS 2 — OPERATIONAL / UX BLOCKER (BLOCK)

### L1 · BLOCK · SOURCE-OBSERVED — default `bundle=True` refuses the whole document over one empty-speaker PRINT
- **Cite:** `core/adv_edits.py:174-175` (`if bundle and any(r.cmd_name == "print" and (len(r.args) < 2 or not r.args[0]) for r in active): raise ValueError("Serialization changes PRINT role")`).
- **Mechanism:** the check scans **all** active records, not just consumers. A single narration PRINT with empty `args[0]` anywhere makes `_ownership` raise → every `assess_*` returns `unsafe`, blocking Size/Window editing document-wide.
- **Trigger:** doc with an empty-speaker PRINT in box #900; edit box #1 → `unsafe`.
- **Minimal fix:** scope the role check to the target’s consumer records, or model empty-speaker PRINTs in `_shape`/`_rebuild_boxes` so they are provably stable.
- **Caveat:** assumes real scripts contain empty-speaker PRINTs (narration); the unconditional doc-wide scan is in the pinned file.

### L2 · BLOCK · SOURCE-OBSERVED — branch uncertainty is sticky and includes `TAG` labels; editing dies after any label/choice
- **Cite:** `core/adv_commands.py:156` (`BRANCH_COMMANDS = frozenset({7, 8, 11}` — 7=TAG) and `:300` (`branch |= record.cmd_id in BRANCH_COMMANDS`, never reset).
- **Mechanism:** one TAG/GOTO/CHOICE before the target sets `branch=True` for **all** subsequent PRINTs forever (no convergence reset). `field()` → “Unknown”, `effective_value()` → `None`, and both local/shared assess return `branch`. Since TAG is a jump-target label (common), large portions of real scripts become uneditable; an unconditional GOTO also keeps projecting linearly past unreachable code.
- **Trigger:** `[7 TAG, 36 30, PRINT, TOUCH, PRINT]` → every box “Unknown”/`branch`.
- **Minimal fix:** exclude pure labels (7) from `BRANCH_COMMANDS` or bound the uncertainty to the actual branch region / reset at convergence; at minimum distinguish “label present” from “branch taken”.
- **Note:** this is a deliberate read-only-estimate design, but the operational effect is a hard edit block; classified BLOCK for UX impact.

### L3 · BLOCK/P2 · SOURCE-OBSERVED — `_apply` omits the `_context()` re-check that `_choose` performs (focus-out commit race)
- **Cite:** `ui/adv_inspector.py:556-559` (`_apply` checks only `target == review` and picked value) vs `:538-539` (`_choose` re-checks `self._context() != self.edit_context`).
- **Mechanism:** between preview and Apply, a focus-out commit can rebuild boxes / change the doc. `_apply` delegates all staleness detection to `app._apply_native_adv`; if that host revalidation is incomplete, a stale proposal is applied. The inspector’s own guard is asymmetric.
- **Trigger:** preview a value → trigger a deferred focus-out commit that rebuilds boxes → click Apply before any new `_choose`.
- **Minimal fix:** add `and self._context() == self.edit_context` to the `_apply` condition (defense-in-depth independent of the host).

### L4 · P2 · SOURCE-OBSERVED — every keystroke runs a full-document propose+simulate and a filesystem `Path.resolve()`
- **Cite:** `ui/adv_inspector.py:523-539` (`_choose` write-trace → `app._adv_propose` → plan → assess → `resolve` + deepcopy `_simulate`) and `:413` (`Path(...).resolve()` inside `_context`, called per keystroke).
- **Mechanism:** the `_selection` write-trace fires `_choose` on each character; each call deep-copies/rebuilds/resolves the whole document and issues `stat`/`readlink` syscalls via `Path.resolve`. Typing “40” = two full simulations + two resolves. On large stories this is visible input lag.
- **Trigger:** open Size editor on a multi-thousand-record doc; type a 2–3 digit value.
- **Minimal fix:** debounce `_choose` via `after_idle`/`after(120)`; cache the resolved path (resolve once in `refresh`/`open`, not per keystroke).

### L5 · P3 · SOURCE-OBSERVED — ruler labels deleted by a horizontal-only overlap test
- **Cite:** `ui/dialogue_ruler.py:68-69` (`any(box[0] < b[2] + 2 and box[2] + 2 > b[0] for b in bounds)`).
- **Mechanism:** overlap against the selector bbox ignores vertical separation; top-anchored labels are dropped whenever they horizontally intersect the selector even if vertically disjoint → missing decade labels near the cursor.
- **Minimal fix:** add a vertical overlap conjunct (`box[1] < b[3] + 2 and box[3] + 2 > b[1]`).

---

## LENS 3 — OVERENGINEERING / BLOAT (OVERENG)

### O1 · OVERENG · SOURCE-OBSERVED — 4–6 redundant full-document simulations per single edit interaction
- **Cite:** `core/adv_edits.py:517-525` (`assess_local_adv_override` probes `_simulate_local_override(..., choices[0])`), `:541-561` (`assess_adv_scopes` then calls `assess_existing_adv_edit`, which simulates again at `:199`/`_simulate`), plus `open()` re-assess and `_choose` propose in the inspector.
- **Mechanism:** the assess probe simulates an arbitrary value purely to validate, then `plan_*` re-simulates the real value; scope derivation simulates both branches; the UI re-assesses on open and on every keystroke. Each is O(N) deepcopy + rebuild + resolve. The safety goal is met, but the same proof is recomputed many times per click.
- **Minimal fix:** memoize the simulation per `(doc-version, target, argument)`; skip the assess probe when a plan will immediately re-simulate; compute local/shared reach without full simulation when only availability is needed.

### O2 · OVERENG · SOURCE-OBSERVED — validator sprawl / oversized result surface
- **Cite:** `core/adv_edits.py` (assess/plan/simulate/prove/replay/`valid_native_payload`/`_same_structure`/`local_result_matches` — 8+ overlapping layers, ~683 lines for “change one token / insert 1–2 records”); `core/ruler_tiers.py:186-204` (17-field `DialogueResizeResult`, several derivable from others, e.g. `horiz_step`↔`horiz_tier`).
- **Mechanism:** heavy defensive machinery (much of it justified by prior corruption risk) but with overlapping responsibilities and redundant fields that increase maintenance surface and the cost in O1.
- **Minimal fix:** consolidate replay validators around a single structural-diff primitive (`_same_structure`), and trim derivable result fields to a computed property.

### O3 · OVERENG · SOURCE-OBSERVED — `id()`-based context guard is ABA-fragile and does FS work in the hot path
- **Cite:** `ui/adv_inspector.py:411-414` (`_context` returns `id(doc)`, `id(doc.boxes)`, `id(open_documents.get(path))`, `id(_adv_lifetime)` + `Path.resolve`).
- **Mechanism:** identity-of-transient-object guards are vulnerable to address reuse after GC (a new doc at a freed address compares equal), and `open_documents.get(path)` uses a resolved `Path` key that may not match the host’s key type (silently `id(None)`). Combined with per-keystroke `Path.resolve` (L4), this is both fragile and costly.
- **Minimal fix:** use a monotonic document/version token (the existing `_adv_epoch`/`_adv_lifetime`) instead of `id()` of GC-able objects; resolve the path once.

### O4 · OVERENG · SOURCE-OBSERVED — teardown side effects in `_on_destroy`
- **Cite:** `ui/adv_inspector.py:233-238` (`trace_remove` on vars whose master is being destroyed; `_invalidate()` bumps `app._adv_epoch` during destroy).
- **Mechanism:** removing traces during `<Destroy>` can raise `TclError` if the variable is already gone, and mutating app-wide epoch state during widget teardown is an unnecessary cross-component side effect.
- **Minimal fix:** wrap `trace_remove` in `try/except tk.TclError`; skip `_invalidate` on destroy (the widget is gone).

---

## Verified-correct baselines (executed in-sandbox)
- **T1:** shared `36` projection + consumer ranges + `Script`/`Inherited` origin correct (`30 · Script`, `30 · Inherited`, `23 · Script`); reasons include `36 TEXT_SIZE = 30`.
- **T2:** tombstoned setter (`removed_records`) is ignored; box falls back to `Default (~23)`.
- **T3:** multi-segment PRINT with a setter between segments correctly yields `Mixed`.
- **T4:** the B1 visibility bug (both branches) reproduced.
- Calibrated `s23-normal` profile constructs cleanly; `__post_init__` monotonicity guards (digits↑, lines↑, q↓, u↓, tier↑) hold for the shipped ladder; `evaluate_dialogue_resize` returns `selected=None`/`uncalibrated` for non-23 sizes and inline tags (by design), and `out-of-range` beyond 144d / 6 lines.

## Coverage gaps (honest limits)
- Tool quota ended before executing the local-override isolation / repeated-override “dedicated” routing / `prepare_local_override` stale-gap / `replay_*` undo-redo symmetry / boundary-value (1/3/4/100) / PA-04-shift / tombstone+continuation / scope-radio-transition / WCAG-ratio batteries. Those behaviors are analyzed from source (B2–B6, L1–L5, O1–O4) with deterministic triggers but are **SOURCE-OBSERVED**, not sandbox-proven.
- `core/story_ast.py`, `core/continuation_box.py`, `ui/theme_utils.py`, and host `app._adv_*` were not read (per scope); B2/B4/L1/L3 carry explicit host/contract caveats.
- Full-file line numbers (`adv_commands.py`, `ruler_tiers.py`, `dialogue_ruler.py`) use calibrated PEP8 reconstruction; slice citations (`adv_edits.py`, `adv_inspector.py`) are exact against the pinned slice boundaries.