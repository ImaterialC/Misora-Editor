# Misora — Open Issues, Test Debt & Manual QA Ledger

**Baseline context:** `v1.4.15.3` (`STAB-W0-03` internal stabilization patch on base `9e6f929ef3104f046de953e4e33630d7509b4252`; latest released `v1.4.15`; historical `S11e` `ead65077a2a6cf3a664543cfb50f855268a29e2a`)<br>
**Purpose:** Preserve reports, proposals, test debt, fixture blockers, manual QA, and deferred limitations without conflating them.

## Status model — separate axes

**Evidence labels:** `REPORTED` (not independently reproduced); `SOURCE-OBSERVED` (seen in source/recorded evidence, runtime may be unverified); `CONFIRMED` (current reproducible or direct verified evidence); `NEEDS-REPRO` (requires a current-version repro); `PROPOSAL` (suggested feature/design, not a proven defect); `DEFERRED` (intentionally unscheduled or not implemented).

**Lifecycle labels:** `ACTIVE`, `SUPERSEDED`, `DEFERRED`, `RETRACTED`, `HISTORICAL-REFERENCE`.

An item may carry multiple evidence notes, e.g. `REPORTED + NEEDS-REPRO`. Do not promote evidence based on repetition in documents. Lifecycle is not an evidence grade.

## A. T-01..T-04 — reported behavior

| ID | Legacy ref | Evidence | Lifecycle | Description / closure criteria |
|---|---|---|---|---|
| **T-01** | `BUG-UI-EMPTY-STATE-01` | `CONFIRMED` | `HISTORICAL-REFERENCE` | **Closed (automated TDD `11/11 PASS` + Windows Manual QA `M-1..M-12 PASS` on `v1.4.15`).** Root cause: `_update_empty_state_visibility()` (`misora.py:9763-9786`) used `winfo_ismapped()` across 8 checks, returning `0` while root `Tk()` was withdrawn (startup / splash / `_deferred_restore()`), leaving `gd_scroll_wrap` and `empty_state_frame` dual-packed. Fixed via 8 `winfo_manager() == "pack"` / `!= "pack"` checks (`8	8	misora.py`, `23912` lines preserved), protected by `tests/test_t01_empty_state_overlay.py`. **Manual QA (`T-01_Walkthrough.md` M-1..M-11 PASS, noting Plan-vs-Walkthrough M-11/M-12 remap; M-12 operator sign-off):** OS Windows 11 (`Microsoft Windows [Version 10.0.26100.6725]`), Display/DPI `1920x1080`, `125% DPI`, Build/HEAD `v1.4.15` @ `33b6f7dc10dcb86b853aa71ab833864eeb843dfa`, Operator Project Lead. |
| **T-02** | `u-08` | `CONFIRMED` | `HISTORICAL-REFERENCE` | **Closed (automated TDD `8/8 PASS` + Windows Manual QA `M-1..M-4 PASS` on `v1.4.15`).** Overflow indicator tooltip (`lbl_char_overflow`, adjacent to `btn_next`; `btn_next` tooltip was already correct) displayed stale `"50 x 3"` / `"50 digit-widths"` instead of `"54d x 3"` / `"54 digit-widths"` after S09 calibration changed `DIALOGUE_MAX_DIGITS` from `50` to `54`. Fixed (`5	5	misora.py`, `23912` lines preserved): `misora.py:5577` converted to dynamic f-string (`DIALOGUE_MAX_DIGITS`/`DIALOGUE_MAX_LINES`), `misora.py:5578` updated to describe dual-font measurement (`active editor font` line widths against `fixed reference boundary`), and 3 stale docstrings (`_get_ruler_measure_font`, `_update_char_overflow_indicator`, `_draw_single_pixel_ruler`) updated from `50d`/`50` to `54d`/`54`. Protected by `tests/test_t02_next_tooltip.py` (`4` Probes + `4` Guards). **Windows Manual QA (`M-1..M-4 PASS`):** `v1.4.15` @ `3edf43e11b3479ac6ab1b20adb03a6e6ad8abfcd`, Windows 11 `10.0.26100.6725`, `1920x1080` 100% & 125% DPI, Project Lead. M-1/M-2 (tooltip text `"Native 54d x 3 dialogue rule..."`) confirmed at both DPI scales; M-3 (Next/Prev tooltips unaffected) confirmed; M-4 (label dynamic update) confirmed `54/54d · 1/3L` with red indicator on overflow. **T-02 addressed the stale tooltip/docstring only; it is not the same scope as T-08a (window position/DPI layout).** `tools/generate_symbol_index.py --check` → `CHECK PASS` at `3edf43e`. |
| **T-03** | `u-05` | `CONFIRMED` + `ROOT-CAUSE: SOURCE-OBSERVED` | `ACTIVE` | **Report:** Pin in All Script turns speaker jumps into multi-select, leaving orphaned purple highlight cards. **Windows 8 reproductions (4 screenshots) on `v1.4.15` @ `3edf43e`, Windows 11 `10.0.26100.6725`, `1920x1080` 100% DPI, Project Lead.** RAW observations (Dialogue → All Script then back): (i) Initial Dialogue → All Script switch renders 1 active card cleanly. (ii) Switching Dialogue and back clears accumulated highlights. **Repro 1:** `#004` active/white, `#003`/`#005`/`#007` orphaned purple. **Repro 5:** `#003` active/white, `#002`/`#004`/`#005`/`#006` orphaned purple. **Repro 6/7:** Clicking `#003` then `#006` turns ONLY the immediately-previous active `#003` white while earlier orphans `#002`/`#004`/`#005` remain purple. **Repro 8:** Shortcuts navigate `#006..#010` purple with Pin OFF & Select Box OFF while `[ ]` checkbox stays empty. **Root cause (`SOURCE-OBSERVED`, `MAP-040` / `MAP-041`):** `_selected_boxes` hypothesis **DISPROVEN** (Select Box ops do not drive card `highlight_bg`). Primary cause (`MAP-040`): `on_next_box` (`misora.py:13409-13412`), `on_prev_box` (`13387-13392`), `_navigate_pinned_speaker` (`13348-13364`), and `_jump_to_speaker` (`7016-7019`) mutate `current_box_idx` / `is_box0_active` *before* calling `_focus_continuous_box` (`12459`), so `_set_as_active_card(old_idx, new_idx)` (`12087-12101`) receives `old_idx == new_idx` and skips un-highlighting the previous card. Secondary cause (`MAP-041`): `_bind_as_pool_card` / `_layout_as_visible_cards` (`12114-12220`) do not reset recycled card visual state. |
| **T-04** | `u-02` | `CONFIRMED` | `HISTORICAL-REFERENCE` | **Closed (automated TDD `12/12 PASS` + Windows Manual QA `M-1..M-9 PASS` on `v1.4.15` @ `02de57f148747d9dbf71574e0748fa66c80a8925`, Project Lead).** Root cause: (1) `_apply_overflow_highlights()` (`misora.py:13639-13668`) tagged only horizontal `overflow_raw_start` tails and omitted full-line highlights for lines `>= 4`; (2) `_update_char_overflow_indicator()` (`misora.py:13613-13637`) rounded sub-digit width overflow (`pixel_width > safe_w` with `round(max_px / digit_w) <= 54`) to `54/54d` without a `>` prefix. Fixed (`7	4	misora.py`, `24,004` lines): added `if ln >= 4:` full-line `line_overflow` branch in `_apply_overflow_highlights()` + `d_prefix = ">"` when `has_width_overflow and d_equiv <= DIALOGUE_MAX_DIGITS` in `_update_char_overflow_indicator()`. Protected by `tests/test_t04_overflow_line4_numerator.py` (`4` Probes + `8` Guards, `12/12 OK`); targeted suites `31/31 OK`; combined split coverage across `516` methods: `473 PASS + 35 SKIP + 6 FAIL + 2 ERROR` (monolithic `discover` hit pre-existing `Tcl_AsyncDelete` teardown abort; `0` new regressions). `tools/generate_symbol_index.py --check` drift is transient N-4 (regeneration deferred to Project Lead post-commit). |

## B. T-05..T-10 — proposals requiring triage/design sign-off

| ID | Legacy ref | Evidence | Lifecycle | Summary / gate |
|---|---|---|---|---|
| **T-05** | `u-01` | `PROPOSAL` | `ACTIVE` | Path/naming redesign: rename Project Folder to Game Folder; expose separate Game Folder, RedirectedResources folder, and XUnity.AutoTranslator Text Folder paths; avoid hardcoded framework assumptions. BepInEx/Daring Tact are possible frameworks; XUnity.AutoTranslator is a plugin, not a framework. Validate auto-detection and multi-language/multi-framework behavior first. |
| **T-06** | `u-03a` | `PROPOSAL` | `ACTIVE` | Remember separate default Save directories for `.misora` project save vs Save/Patch Bundle (`Ctrl+Shift+S`). Confirm UX and persistence semantics. |
| **T-06b** | (split from T-06) | `REPORTED` + `NEEDS-REPRO` / `PROPOSAL` | `ACTIVE` | **Close behavior:** Current close (×) closes individual file without offering `.misora` Save Project — `REPORTED + NEEDS-REPRO` (verify whether this is current behavior). **Unified `.misora` Save Project prompt on close:** `PROPOSAL` — if closing the last file or the window, prompt to save the `.misora` project state. Requires design sign-off on UX flow and dirty-state semantics. |
| **T-07** | `u-07` | `PROPOSAL` | `ACTIVE` | Extend lazy 350 ms tooltips to selected informative labels/panels: voice cue filename, segment count, Opened Files drawer, Box count, Customize/NGUI Glossary, Search Results, Import from XUAT. Avoid noisy blanket coverage. |
| **T-08** | `u-11` | `PROPOSAL` | `ACTIVE` | Ribbon redesign: stabilize Prev/Next positions; evaluate four rows (Info / View Nav / MTL-AI-Edit / NGUI), including select/lock/count/title/subtitle/char-line/selection controls. View-type label default OFF; Title/Subtitle visibility is coupled (turning Title off also hides Subtitle, Title-only remains allowed). Consider removing ribbon Select Box toggle because card checkboxes remain available and can be hidden in View. Measure impact at 768p / 125% DPI. Requires approved mockup and usability sign-off. |
| **T-08a** | (split from T-08/`BUG-39`/`FEAT-04` / `BUG-UI-TOOLTIP-CLIP-01`) | `CONFIRMED` + `ROOT-CAUSE: SOURCE-OBSERVED` | `ACTIVE` | **ToolTip screen-edge clamping: `QA-VERIFIED` (`10/10` TDD `PASS` in `504` suite + Windows Manual QA `M-1..M-6` `PASS`, commit `215bfe8`; symbol index regenerated at `8488fe1`).** Root cause: `ToolTip.show_tip()` (`misora.py`) called `wm_geometry(f"+{x}+{y}")` before packing/measuring tooltip dimensions and without clamping to monitor work-area bounds (`lbl_char_overflow` 702×34px clipped off right edge when maximized at 100%/125% DPI). Fixed (`92	3	misora.py`, `24,001` lines): added `_get_work_area()` (Win32 `MonitorFromPoint`/`GetMonitorInfoW` via `WinDLL("user32", use_last_error=True)` with explicit `ctypes` prototypes + Tk primary-screen fallback, zero DPI mutation) and updated `ToolTip.show_tip()` (`withdraw()` → pack → `update_idletasks()` → 4-edge clamp & bottom flip → `wm_geometry` → `deiconify()`). Protected by `tests/test_t08a_tooltip_clamping.py` (`7` Probes + `3` Guards, `10/10 OK`; full suite `504 = 461 PASS + 35 SKIP + 6 FAIL + 2 ERROR`, `0` new regressions). **Windows Manual QA (`M-1..M-6`):** `PASS` at `100%` & `125%` DPI and dual-monitor setup (`M-5` verified on 2 monitors, Project Lead; screenshots archived in `D:\Reference\Misora-Reference`). **Preserved open sub-item:** initial main-window off-screen title-bar clipping at 100% DPI (`_deferred_restore()` / `sanitize_window_geometry` — `CONFIRMED` + `NEEDS-CODE-VERIFY`) remains open within T-08a scope (`Lifecycle: ACTIVE`). |
| **T-08b** | (split from T-08/snapped layout) | `CONFIRMED` + `ROOT-CAUSE: NEEDS-CODE-VERIFY` | `ACTIVE` | **Snapped half-screen layout (~960px).** Confirmed on `v1.4.15` @ `3edf43e`, Windows 11 `10.0.26100.6725`, `1920x1080`, Project Lead. When window is snapped to half-screen (~960px width), layout has usability issues. **Suspected root cause:** Minimum-width constraints or responsive breakpoints not accounting for snapped window geometry — `NEEDS-CODE-VERIFY`. |
| **T-09** | `u-12` | `PROPOSAL` | `ACTIVE` | Explicit Insert Box / Replace Box / tri-state Select All Box controls. Check overlap with shipped S11e controls before suggesting duplicates. |
| **T-10** | `u-06` | `PROPOSAL` | `ACTIVE` | Selected-box card-level visual highlight in All Script, alongside active-box highlight; measure virtualized card-pool impact. |

## C. T-11..T-14 — future / unscheduled proposals

| ID | Legacy ref | Evidence | Lifecycle | Summary / constraint |
|---|---|---|---|---|
| **T-11** | `u-03b` | `PROPOSAL` + `DEFERRED` | `DEFERRED` | Read-only Original Data panel beside Raw Commands, preserving original speaker/actor/text as durable reference across save/reopen. Not yet an approved "Master Undo" design. Requires identity, provenance, snapshot persistence, and restore semantics. |
| **T-12** | `U-04` / S11b2 | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | XUnity.AutoTranslator sync disk scan/write was recorded at ~2.899 s on 1,814 files / 243k lines and accepted via S11b2 Option A waiver. Async worker IO is deferred; do not promise 0 ms without measurement. Any worker must obey Tk/main-thread and immutable-snapshot rules. |
| **T-13** | `u-10` | `PROPOSAL` + `DEFERRED` | `DEFERRED` | Human-readable XUAT-format backup/revert with provenance, source attribution, encoding/fingerprint, path mapping, preview, and selective re-import. Do not confuse datamine and plugin-generated backups. **Track B dependency:** Strictly after `T-11`, which provides the persistent snapshot model, capture-time provenance, and durable non-uid key required for reliable backup/restore identity. |
| **T-14** | `u-09` / `u-13` | `PROPOSAL` + `DEFERRED` | `DEFERRED` | GitHub Actions release `.zip` + `.exe` pipeline. Deferred because current v1.5.0 campaign is cancelled. Reconsider only with a new release charter covering build, signing, licensing, AV, reproducibility, and rollback. |

## D. Revalidation and MANUAL-PENDING QA

### D.1 Legacy release-blocker observations — current status must be rechecked

- **AGENTS.md §29 Ribbon Cut:** legacy user verification on Windows v1.4.0 reported Ribbon Cut reverted after navigation. Current v1.4.15 status: `NEEDS-REPRO`; explicit manual Windows test required.
- **AGENTS.md §29 Paste Box:** legacy user verification on Windows v1.4.0 reported Paste Box did nothing in Dialogue and All Script. Current v1.4.15 status: `NEEDS-REPRO`; test both views and Insert/Replace semantics.
- **Q-04.1.2 / Q-04.1.3:** `NEEDS-REPRO`; Project Lead reproduction confirmation needed if still applicable.
- **T-01:** `HISTORICAL-REFERENCE` (closed) — automated fix + TDD (`11/11 PASS`) and Windows manual QA `M-1..M-12` (`PASS` on `v1.4.15` @ `33b6f7dc10dcb86b853aa71ab833864eeb843dfa`, Windows 11 `10.0.26100.6725`, `1920x1080`, `125% DPI`, Project Lead).
- **T-02:** `HISTORICAL-REFERENCE` (closed) — automated fix + TDD (`8/8 PASS`) and Windows manual QA `M-1..M-4` (`PASS` on `v1.4.15` @ `3edf43e11b3479ac6ab1b20adb03a6e6ad8abfcd`, Windows 11 `10.0.26100.6725`, `1920x1080` 100% & 125% DPI, Project Lead).

### D.2 MANUAL-PENDING

- S11c: Ctrl+Z Undo after Import from XUAT following a Quick Edit change.
- S11d Q-08: post-import Synopsis Undo/Redo.
- S11d Q-11: DeepL Globe check on the DeepL card and while Box 0 is active.
- Import from XUAT smoke test on `BepInEx\Translation\en\Text` or the approved equivalent real local layout.
- Ribbon Cut after navigation and Paste Box in both Dialogue and All Script views.
- Q-04.1.2 / Q-04.1.3 Project Lead reproduction confirmation.

Manual results must record exact version, OS/DPI, steps, expected vs actual, fixture/path context, and operator confirmation. Unit tests alone do not close manual QA.

## E. Automated test hygiene debt — STAB-W0-01 reconciled

**Three non-fixture failures resolved in `STAB-W0-01` (`v1.4.15.1`):**
1. `tests/test_phase3_performance_config.py::test_05` — resolved by restoring clean `misora_config.default.json`.
2. `tests/test_s9c_workspace_safety.py::test_04` — resolved by restoring clean `misora_config.default.json`.
3. `tests/test_v15_s01_stability_remediation.py::test_probe_8_rebrand_and_derived_version` — resolved via dynamic `__version__` + modal `_about_dialog` check.
*(Post-patch verification tally: targeted 8-suite gate `56/56 OK`; 7-batch split-run across `516` tests = `476 PASS + 35 SKIP + 3 FAIL + 2 ERROR`, `0` new regressions; monolithic `discover` remains subject to `MAP-001` `Tcl_AsyncDelete` abort.)*

**Fixture-dependent failures/errors and skips:**
- Missing proprietary `storydata_1001005.unity3d` was recorded as causing 3 failures + 2 errors in `tests/test_s8b2_memory_guards.py::test_01..test_05`, and 35 skips across fixture-gated tests.
- These are recorded S11e findings, not a fresh reproduction in this ledger. Recheck fixture availability/current environment. Never invent a fixture result or weaken tests.

**Recorded S11e totals:** 475 total = 432 PASS + 35 SKIP + 6 FAIL + 2 ERROR. Post-T-01/T-02 totals: 494 total = 451 PASS + 35 SKIP + 6 FAIL + 2 ERROR. This is not a clean suite and not 494 passing tests.

### E.1 Cross-test Tk teardown watch

`Tcl_AsyncDelete` cross-test GC/teardown abort was observed during older S11c/S11d monolithic discovery, while S11e monolithic discovery completed cleanly. Evidence: `SOURCE-OBSERVED` historically + `NEEDS-REPRO` current. Lifecycle: `ACTIVE` watch item. Do not call it a current deterministic failure without reproducing on the current environment.

### E.2 Phase 6 test hygiene — `tests/test_v15_s02_fonts_ruler_metrics.py:253`

Stale `50x3` docstring at line 253 updated to `54d x 3` in `STAB-W0-01`. Underlying font-metric fragility remains a watch item for cross-environment runs.

## F. DEF-01..DEF-10 — deferred core limitations / blocked definitions

| ID | Evidence | Lifecycle | Recorded definition / constraint |
|---|---|---|---|
| **DEF-01** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | `core/story_ast.py:to_binary()` preserves empty binary-argument arity with a sentinel containing exactly one ASCII space (`" "`). Accepted under S11c Option A. Do not change, strip, or replace without a new decision and live-client evidence. |
| **DEF-02** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | Numeric command IDs 35/32 have synthetic binary/v2 test coverage, but real production bundle verification remains blocked by unavailable `storydata_1001005.unity3d`. Require the real fixture or written Project Lead waiver. |
| **DEF-03** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | Multi-TextAsset target selector remains deferred; recorded `load_bundle_story` behavior selects a single primary story TextAsset. Requires fixture-backed specification. |
| **DEF-04** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | Box 0 Summary overflow was unmeasured/deferred in the recorded ledger. Do not assume ordinary dialogue overflow rules apply without a specific decision/test. |
| **DEF-05** | `SOURCE-OBSERVED` + `NEEDS-REPRO` | `DEFERRED` | Definition unavailable because `Phase_2.5_Canonical_Ledger_LOCKED.md` was missing from recorded disk/Git object store. Do not invent meaning; search authoritative source/history. |
| **DEF-06** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | `_is_speaker_pinned` was recorded as preserved/untouched. Keep behavior until named scope authorizes change; confirm current implementation before acting. |
| **DEF-07** | `SOURCE-OBSERVED` + `NEEDS-REPRO` | `DEFERRED` | Definition unavailable in the recorded missing Phase 2.5 canonical ledger. Do not guess. |
| **DEF-08** | `SOURCE-OBSERVED` + `NEEDS-REPRO` | `DEFERRED` | Definition unavailable in the recorded missing Phase 2.5 canonical ledger. Do not guess. |
| **DEF-09** | `SOURCE-OBSERVED` + `NEEDS-REPRO` | `DEFERRED` | Definition unavailable in the recorded missing Phase 2.5 canonical ledger. Do not guess. |
| **DEF-10** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | Modular decomposition of the ~1.03 MB / ~17k-line `misora.py` was deferred. Cancellation of v1.5.0 removes any implied "after release" date. Future refactor is unscheduled and requires a separate architecture charter. |

## G. Priority Watch — open questions at `3edf43e`

| ID | Evidence | Risk | Note |
|---|---|---|---|
| **F-GPT-07** | `UNVERIFIED` at `3edf43e` | P1 escalation for `T-11` | JP-key drift: If Japanese keys in XUAT files can change between saves (e.g., via speaker edits that alter the original JP text), the stable-key lock `(box_ordinal, sha256(original_jp_text))` used by `.misora` v1 may silently lose lock associations. Unverified — requires source trace of JP key mutation paths before T-11 design. |
| **T-12** | `SOURCE-OBSERVED` | Watch | UI-thread sync at `3edf43e`: Confirm that XUAT disk I/O worker results are marshalled to the UI thread via `queue.Queue` + `after_idle`, not direct Tk calls, per AGENTS.md §6. |

## H. Consensus Roadmap (Planning Order Only — NOT AUTHORIZED)

**Option A** (audit-validated consensus across Gemini, GPT-6, Qwen):

1. **T-08a** — Window position / screen-edge clamp / DPI (source verify + fix)
2. **T-04** — Overflow line-count boundary (verify + fix if needed)
3. **T-03** — All Script highlight orphan cleanup (source verify + fix)
4. **T-08b** — Snapped half-screen layout (source verify + fix)
5. **T-06b** — Close behavior verification + `.misora` Save Project prompt (verify + design)

This is a **planning order only**. Each task requires a separate execution charter with exact baseline, scope, acceptance criteria, independent review, and explicit Project Lead `Proceed`.

## I. Historical and retracted claims

Preserve the full canonical defect ledger, B1–B20, BUG-01..BUG-41, FEAT-01..FEAT-14, HYG-01..HYG-08, NO-01..NO-12, and retracted claims in the verbatim archive + `HISTORY_INDEX.md`. The compact active ledger must not repeat every resolved issue as current work. Keep retractions as `RETRACTED` / `HISTORICAL-REFERENCE`; never reopen without new evidence.

## J. Triage rule

No issue in this ledger authorizes implementation. A new task requires exact baseline, scope, evidence/repro, affected symbols/tests, acceptance criteria, rollback, and explicit Project Lead approval. Track B is unscheduled; "deferred" does not mean automatically queued.

## K. Post-T-04 Audit Map (`MAP-001..065` — 58 Canonical Entries + `CQ-01`, `DOCS-02` Reconciled @ `8affb7c5`)

Consolidated from the 25-artifact Post-T-04 audit in `ImaterialC/Misora-Reference/audit_post_t04/MASTER_AUDIT_MAP.md` (Repo B `63035967`). **Feature Freeze remains active: ZERO code/STAB/dead-code-removal edits are authorized here.**

### K.1 Wave 0 — Test Reliability, Teardown & Worker Lifecycle (`MAP-001..009`, 9 entries)

| ID | Sev | Evidence | Target | Summary |
|---|---|---|---|---|
| **MAP-001** | P2 (infra) | `CONFIRMED → RESOLVED` (`STAB-W0-02` `2026-11-30`) | `misora.py:2630-2890` | **Diagnostic Watch Umbrella (`Tcl_AsyncDelete`):** Resolved by `MAP-007`/`008`/`009` fixes in `STAB-W0-02`. `5/5` consecutive clean monolithic runs (`525` tests) with ZERO `Tcl_AsyncDelete` and ZERO `Tk_GetPixmap` aborts. |
| **MAP-002** | P3 (infra) | `SOURCE-OBSERVED → RESOLVED` (`STAB-W0-02` `2026-11-30`) | `tests/` | `gc.collect()` integrated into `MisoraApp.destroy()` (auto-covers 48 `MisoraApp` modules); 4 raw `tk.Tk()` modules patched with explicit `gc.collect()`; `CONFIG_PATH` isolation added to `test_phase1_manual_verification.py` and `test_phase2_required.py`. |
| **MAP-003** | P3 | `CONFIRMED → RESOLVED` (`STAB-W0-03` `2026-11-30`) | `misora.py:_mtl_single_pending, _mtl_batch_pending, _poll_mtl_drawer_queue, _cancel_mtl_all_batch` | **RESOLVED:** Separated `_mtl_single_pending` (Dialogue-mode + 7-tuple All Script single-box) from `_mtl_batch_pending` (8-tuple per-generation batch). `_cancel_mtl_all_batch()` pops cancelled generation and cancels `_mtl_drawer_poll_id` when idle. Verified by `test_stab_w0_03_timer_dialog_hygiene` (`5/5` MAP-003 tests PASS). |
| **MAP-004** | P2-P3 | `CONFIRMED → RESOLVED` (`STAB-W0-03` `2026-11-30`) | `misora.py:MTLSettingsDialog._cleanup_and_close, _DaemonMTLPool, XuatCleanupDialog._cancel_async_work` | **RESOLVED:** Unified `MTLSettingsDialog` close paths through idempotent `_cleanup_and_close()` (preserving `_on_close`/`_on_cancel` compatibility); wrapped `_on_test_connection` worker in `try/except`; replaced `ThreadPoolExecutor` with daemon `_DaemonMTLPool`; added bounded join of `_scan_thread`. Verified by `test_stab_w0_03_timer_dialog_hygiene` (`5/5` MAP-004 tests PASS, subprocess exit `< 2.0s`). |
| **MAP-005** | P4 (doc) | `RECONCILED-DOC-ERRATUM` (`C-18`, `STAB-W0-02`) | `04_priority_watch_audit.md` | Doc correction confirmed and reconciled: `misora.py:14403` is `_search_thread`, NOT the XUAT index worker (`misora.py:19126`). Zero Repo B edits (immutable artifact, provenance `63035967`). |
| **MAP-006** | P3 | `CONFIRMED → RESOLVED` (`STAB-W0-03` `2026-11-30`) | `misora.py:_poll_xuat_index_queue` | **RESOLVED:** `_poll_xuat_index_queue()` invokes ALL queued pending callbacks `(cb_seq, cb)` with `(latest_idx, latest_err)` on both `xuat_index_ready` and `xuat_index_error`, preventing permanently disabled Reload/Apply buttons on superseded reloads. Verified by `test_stab_w0_03_timer_dialog_hygiene` (`2/2` MAP-006 tests PASS). |
| **MAP-007** | P2 (infra) | `CONFIRMED → RESOLVED` (`STAB-W0-02` `2026-11-30`) | `misora.py:_teardown_app_resources` | **RESOLVED:** `_teardown_app_resources()` detaches all `tk.Variable`, `tk.Image`, `tkfont.Font`, and `ImageTk.PhotoImage` refs + 3 container dicts BEFORE `super().destroy()`; `destroy()` breaks dead widget/helper cycles and `BatchTranslateDialog.destroy()` detaches its vars. |
| **MAP-008** | P2 (infra) | `CONFIRMED → RESOLVED` (`STAB-W0-02` `2026-11-30`) | `misora.py:_install_exception_hooks, _teardown_app_resources` | **RESOLVED:** `_sys_excepthook` captures `weakref.ref(self)` (zero strong ref); `_teardown_app_resources()` restores `sys.excepthook`; `XuatCleanupDialog._on_prog` calls `XuatCleanupDialog._format_scan_progress` (zero `self` capture). |
| **MAP-009** | P3 (infra) | `CONFIRMED → RESOLVED` (`STAB-W0-02` `2026-11-30`) | `misora.py:_teardown_app_resources, _on_root_destroy, destroy` | **RESOLVED:** Extracted idempotent `_teardown_app_resources()` invoked by both `destroy()` and `_on_root_destroy()`; non-interactive child `Toplevel` sweep via `winfo_children()`; `XuatCleanupDialog._on_close(interactive=False)` idempotent. |

> **Wave 0 COMPLETE** (`MAP-001..009` all resolved across `STAB-W0-01`, `STAB-W0-02`, `STAB-W0-03`). Next: `PRE-W1-DOCS` (`DEC-17..21`) before Wave 1.

### K.2 Wave 1 — Data Safety, Silent Failure & Edge Cases (`MAP-010..039`, `MAP-060..061`, `MAP-063..065`, 35 entries)

| ID | Sev | Evidence | Target | Summary |
|---|---|---|---|---|
| **MAP-010** | P2-P3 | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-01` `2026-11-30`) | `misora.py:on_replace_all` | **RESOLVED:** Replaced silent `except Exception: pass` scan handler with `scan_errors` collection + `self.logger.warning`, surfacing skipped/unreadable files in both `"No matches"` and confirmation/completion dialogs. Verified by `test_stab_w1_01_multifile_replace_safety` (`8/8 PASS`). |
| **MAP-011** | P1-P2 | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-01` `2026-11-30`) | `misora.py:_snapshot_and_remap_doc_metadata, _replace_box_preserving_segments, _handle_stale_disk_diverged_before_save, on_replace_all, on_save, _save_document_entry` | **RESOLVED:** Syncs `_save_active_document_state()` pre-scan, enforces structural-signature lock/JP-key verification (`_snapshot_and_remap_doc_metadata`) with abort on swap/ambiguous duplicate layout and Priconne duplicate tie-breaker on unchanged layout, preserves multi-segment boundaries (`_replace_box_preserving_segments`), remaps locks/JP keys + `sync_manager` cache post-reload, and enforces `DEC-21` `stale_disk_diverged` guard before save. Verified by `test_stab_w1_01_multifile_replace_safety` (`8/8 PASS`). |
| **MAP-012** | P2-P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:15940-15975` | `_apply_delta` `BulkFileDelta`: failed `from_v2_text()` (`except pass` `15966`) falls through to `plain_text`, desyncing `entry["doc"]` / `current_doc` / dirty state (`DEC-21`). |
| **MAP-013** | P2-P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:15985-16032` | `_apply_delta` rollback: failed bundle reload (`except pass` `15999`/`16032`) still reports `"safely rolled back"` (`DEC-21`). |
| **MAP-014** | P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:15691-15732, 16311-16318, 9608-9611` | `_apply_delta` / `close_file` fallback does not check `open_file(target)` return, risking delta application to wrong doc or dangling active state. |
| **MAP-015** | P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:10963-10980` | `_record_saved_checkpoint` swallows `to_v2_text()` failure (`except pass` `10979`), leaving stale checkpoint baseline. |
| **MAP-016** | P2 | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-03` `2026-12-01`) | `misora.py:_commit_speaker_edit, _show_paste_preview_and_apply, ScriptPastePreviewDialog` | **RESOLVED:** `_commit_speaker_edit` preserves `[game_to_xuat(s.text) for s in box.segs]` via `seg_texts` on normalized pure speaker rename and syncs `txt_dialogue`; `_show_paste_preview_and_apply` removes corrupt 1-element `new_segs`, adds `saved_records` rollback + `overflow="ignore"`, handles pure `@@_` narration and `@@!`-only metadata deltas cleanly, and uses `DocumentRecordsDelta` on adjacent same-speaker merges. Verified by `test_stab_w1_03_speaker_paste_undo` (`6/6 PASS`). |
| **MAP-017** | P2-P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:23718, 23802, 23919-23947` | `BatchTranslateDialog._poll_worker_queue` applies results by positional index to `current_doc` without document-identity guard (`grab_set` is only barrier). |
| **MAP-018** | P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:3103-3104, 2626` | Failed preferences save on exit (`silent=True`) is invisible to user. |
| **MAP-019** | P4 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:21800-21802` | `_on_apply_import` clears `_xuat_cleanup_dialog = None` even if `_on_close()` fails. |
| **MAP-020** | P2-P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `core/bundle_io.py:204-205, 300-303` | Source bundle fingerprint is captured at save start, not file open; external edits while open are overwritten on save (`DEC-18` Option B1). |
| **MAP-021** | P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `core/bundle_io.py:161-172` | `_get_raw_bytes` `b""` fallback can make non-target SHA-256 verification vacuous. |
| **MAP-022** | P4 (test-only) | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-07` `2026-12-01`) | `core/xunity_sync.py:XUnitySyncManager.find_and_update, XUnitySyncManager.preview_matches, _default_backup_path` | **RESOLVED:** Preserved protected `find_and_update()` signature (`DEC-20`), switched backups to `_default_backup_path()` (`.txt`-preserving, microsecond + counter collision-safe), excluded `.bak_*` via `_is_excluded_xuat_file`, and logged/recorded unreadable files via `_logger.warning` + `last_scan_errors`. Verified by `test_stab_w1_07_xuat_norm_escape_index` (`6/6 PASS`, 0 GDI handles). |
| **MAP-023** | P3 | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-06` `2026-12-01`) | `core/xuat_cleanup.py:execute_cleanup` | **RESOLVED:** Moved `report.rolled_back_files.append(src_path)` inside `try:` after rollback restore succeeds; failed restores append only to `report.errors`. Verified by `test_stab_w1_06_xuat_mixed_eol_safety` (`7/7 PASS`, 0 GDI handles). |
| **MAP-024** | P2-P3 | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-06` `2026-12-01`) | `core/text_encoding.py:split_lines_preserve_eol`, `core/xuat_index.py:build_xuat_index` | **RESOLVED:** Added strict ASCII CRLF/CR/LF `split_lines_preserve_eol()` helper (no U+2028/U+2029 split, zero spurious trailing pair) and replaced `decoded.text.split(nl)` in `build_xuat_index()`. Verified by `test_stab_w1_06_xuat_mixed_eol_safety` (`7/7 PASS`). |
| **MAP-025** | P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `core/story_ast.py:679-710`, `misora.py:9783-9786, 11105, 11437, 11662` | `F-GPT-07` provenance gap: `clone_boxes` (`core/story_ast.py:942-963`) is test-only (zero production callers, protected per `DEC-20`); live provenance path is `insert_box` / `_records_from_snapshot` (`core/story_ast.py:679-710`) + `misora.py` callers where inserted boxes get fresh UIDs with current text registered as JP key. |
| **MAP-026** | P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:10250-10260, 15804-15831` | `_remap_locks_and_jp_keys` / `BoxStructuralDelta` undo/redo edge cases on lock and JP-key remapping. |
| **MAP-027** | P4 (test-only) | `SOURCE-OBSERVED` | `core/text_encoding.py:190-191` | **Test-only:** `write_atomic_encoded` branches on a test-mock attribute in production code (`Qwen4Max SCAN-010`). |
| **MAP-028** | P3 | `SOURCE-OBSERVED` | `core/xunity_sync.py:168-182` | Cross-doc UID collision dismissed (monotonic UIDs); unregister-on-close/reload cache hygiene only. |
| **MAP-029** | P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:9775-9786, 11433-11447` | `open_file` / paste-replace JP-key registration & stale `sync_manager` cache entry on replaced boxes. |
| **MAP-030** | P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:13787-13853` | `_build_xuat_batch_targets` / `_sync_modified_boxes_to_xuat` skips newly inserted/cloned boxes without original JP key silently. |
| **MAP-031** | P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:11433-11560` | Paste-Replace / structural paste UID/JP-key edge cases. |
| **MAP-032** | P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:15665-15684` | `_apply_delta` / undo journal error-handling edge cases. |
| **MAP-033** | P3 | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-06` `2026-12-01`) | `core/xunity_sync.py:BatchSyncResult.scan_error_files, XUnitySyncManager.batch_sync, XUnitySyncManager.find_and_update, XUnitySyncManager.preview_matches` | **RESOLVED:** Updated `batch_sync`, `find_and_update`, and `preview_matches` to use `split_lines_preserve_eol()` and per-line EOL preservation (`write_atomic_encoded(..., newline=None)` on mixed-EOL files); added `BatchSyncResult.scan_error_files` to record unreadable/decode-failing files. Verified by `test_stab_w1_06_xuat_mixed_eol_safety` (`7/7 PASS`). |
| **MAP-034** | P3 | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-06` `2026-12-01`) | `core/xuat_cleanup.py:execute_cleanup` | **RESOLVED:** Replaced `decoded.text.split(nl)` in `execute_cleanup()` with `split_lines_preserve_eol()` and per-line EOL reassembly/encoding (`newline=None` on mixed-EOL files) for both `remove_line_break` and `keep_blank_line`. Verified by `test_stab_w1_06_xuat_mixed_eol_safety` (`7/7 PASS`). |
| **MAP-035** | P4 | `SOURCE-OBSERVED` | `core/story_ast.py:317` | `Box.__deepcopy__` raises `TypeError` by design (`BoxSnapshot` used, preserved per `AGENTS.md §3`); close via 1 isolation guard test. |
| **MAP-036** | P2-low | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-05` `2026-12-01`) | `core/story_ast.py:Box.voice_record, _rebuild_boxes, _get_box_owned_record_indices, _get_box_record_span, set_box_kind, insert_box, replace_box, delete_boxes, move_box` | **RESOLVED:** Added `Box.voice_record` projection in `_rebuild_boxes()`, non-contiguous `_get_box_owned_record_indices()`, and active `voice_record` lookup in `_get_box_record_span()` (eliminating the single-step `break` bug); aligned all 5 callers (`delete_boxes`, `replace_box`, `move_box`, `insert_box`, `set_box_kind`) so intervening staging commands (`face`, `bgm`, `se`) are never deleted, overwritten, or moved. Verified by `test_stab_w1_05_ast_voice_span` (`7/7 PASS`, 0 GDI handles). |
| **MAP-037** | P2 (cond.) | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-06` `2026-12-01`) | `core/xuat_cleanup.py:is_xuat_file_meaningfully_empty, execute_cleanup, delete_empty_xuat_files` | **RESOLVED:** Replaced `text.split(nl)` / `re.split` in both `Path` and `str` branches of `is_xuat_file_meaningfully_empty()` with `split_lines_preserve_eol()`, preventing false-empty detection on mixed-EOL files (`# comment\nJP=EN\r\n` -> `False`) while keeping `delete_empty_xuat_files()` confirmation-gated. Verified by `test_stab_w1_06_xuat_mixed_eol_safety` (`7/7 PASS`). |
| **MAP-038** | P3 | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-07` `2026-12-01`) | `core/xuat_index.py:build_xuat_index, XuatIndex.lookup_candidates`, `misora.py:_poll_xuat_index_queue, ImportFromXUATDialog._populate_rows` | **RESOLVED (verification closure):** Confirmed UTF-8/UTF-16 LE/BE BOM stripping before line-1 key parsing, deterministic `str.casefold` walk + line-number duplicate precedence, `skipped_files` accounting (`files_scanned == len(files_indexed) + len(skipped_files)`), and UI surfacing of `Skipped: N`. Verified by `test_stab_w1_07_xuat_norm_escape_index` (`6/6 PASS`). |
| **MAP-039** | P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:16260-16367` | `close_file` / `close_all_files` edge cases when active file is removed from disk before close/switch. |
| **MAP-060** | P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:13855-13874` (`13866`/`13868`) | **`_clearable_xuat_sets` ineligible/orphan clearing (`DEC-19` Option C1):** Lines `13866` and `13868` fold `ineligible_uids` / `ineligible_indices` into `clearable_uids` / `clearable_indices` without user feedback. Note (`CHANGELOG.md` L79, `### S11b2 (v1.4.12)`): `"Updated on_save() and _save_document_entry() to clear ONLY (succeeded | unmatched) | ineligible/orphan targets across _modified_boxes, _modified_box_uids, and entry[\"modified_box_uids\"] (fixing the premature entry[\"modified_box_uids\"] = set() clear before XUAT sync in _save_document_entry(), and fixing index-vs-UID mapping without swapped tuple unpacking)."` |
| **MAP-061** | P3 | `SOURCE-OBSERVED` | `misora.py:2585-2628` | `_on_app_exit` flush-failure abort is `AGENTS.md §6` compliant; optional UX log only. |
| **MAP-063** | P2-P3 | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-07` `2026-12-01`) | `core/xunity_sync.py:escape_xuat_value, BatchSyncTarget, XUnitySyncManager.batch_sync, XUnitySyncManager.preview_matches, XUnitySyncManager.find_and_update`, `misora.py:MisoraApp._build_xuat_batch_targets` | **RESOLVED:** Added backslash-parity newline/literal-`n` escaping in `escape_xuat_value()` compatible with `unescape_xuat_value()`, added optional `BatchSyncTarget.norm_key_stripped`, and aligned 2-tier normalization (`strip_ngui=False` Tier 1 first, `strip_ngui=True` Tier 2 fallback on miss) across `MisoraApp._build_xuat_batch_targets()` and `core/xunity_sync.py` via function-scope lazy import of `normalize_xuat_key` (preserving bidirectional circular-import safety). Verified by `test_stab_w1_07_xuat_norm_escape_index` (`6/6 PASS`). |
| **MAP-064** | P2 | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-04` `2026-12-01`) | `core/story_ast.py:escape_arg, unescape_arg, from_v2_text` | **RESOLVED:** Added collision-free `\e` empty-string sentinel in `escape_arg()`/`unescape_arg()`, switched `from_v2_text()` to strict ASCII line splitting (`\r\n`/`\n`/`\r`) with exact empty-line (`l == ""`) argument delimiter so empty strings, Unicode whitespace-only args, and `\x1c-\x1f` control chars round-trip losslessly while preserving DEF-01 binary `" "`. Verified by `test_stab_w1_04_v2_empty_and_inject_contract` (`7/7 PASS`). |
| **MAP-065** | P2 | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-03` `2026-12-01`) | `misora.py:_commit_speaker_edit` | **RESOLVED:** `_commit_speaker_edit` mutates first via `inject_box(..., seg_texts=...)`, re-resolves box by `_get_box_uid`, records `BoxEditDelta` with clean/XUAT `old_seg_texts`/`new_seg_texts` (or `DocumentRecordsDelta` on merge) ONLY after mutation succeeds, rolls back `saved_records` on failure, and releases Speaker Pin only after both mutation and journal record succeed. Verified by `test_stab_w1_03_speaker_paste_undo` (`6/6 PASS`). |

### K.3 Wave 2 — UI & Lifecycle (`MAP-040..046`, 7 entries)

| ID | Sev | Evidence | Target | Summary |
|---|---|---|---|---|
| **MAP-040** | P2 | `SOURCE-OBSERVED` (symptom `CONFIRMED`) | `misora.py:7016-7019, 12087-12101, 12459, 13348-13412` | **`T-03` primary root cause:** Nav callers (`on_next_box`, `on_prev_box`, `_navigate_pinned_speaker`, `_jump_to_speaker`) mutate `current_box_idx` before `_focus_continuous_box()`, so `_set_as_active_card(old_idx, new_idx)` sees `old_idx == new_idx` and skips un-highlighting. (`_selected_boxes` disproven.) |
| **MAP-041** | P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:12041-12060, 12114-12220` | **`T-03` secondary:** `_bind_as_pool_card` / `_layout_as_visible_cards` recycle pool cards without resetting active highlight styling. |
| **MAP-042** | P2 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:734-763, 2417-2512, 3067` | **`T-08a` open sub-item:** `sanitize_window_geometry()` regex rejects `+-N` offsets, clamps to primary screen only (ignoring `_get_work_area()`), and `_deferred_restore()` does not re-clamp after `deiconify()`. |
| **MAP-043** | P2 | `SOURCE-OBSERVED` (symptom `CONFIRMED`) | `misora.py:2121-2125, 9092-9132` | **`T-08b` snap-half (~960px):** `minsize(980, 620)` exceeds 960 px half-screen width and right action bar does not wrap. |
| **MAP-044** | P2-P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:7132-7167` | `_get_monitor_work_area()` calls Win32 `MonitorFromPoint` / `GetMonitorInfoW` without `argtypes`/`restype` (64-bit `HMONITOR` truncation risk). |
| **MAP-045** | P4 | `SOURCE-OBSERVED` | `misora.py:10778, 13756, 13767, 13770, 23597` | Exact count: 5 source lines / 6 `winfo_ismapped()` call expressions (`L13756` has 2 calls); majority benign/idempotent, `L10778` low-risk watch. |
| **MAP-046** | P3 | `REPORTED + NEEDS-REPRO` | `misora.py` (`T-06b` / close / `Q-04.1.2/3`) | UI/lifecycle coverage watch items (`T-06b` close behavior, `Q-04.1.2/3` pending manual repro). |

### K.4 Wave 3 — Dead Code & Verification-Only (`MAP-050..056`, 7 entries — ZERO deletion authorized, `DEC-20`)

| ID | Sev | Evidence | Target | Summary |
|---|---|---|---|---|
| **MAP-050** | P4 | `UNVERIFIED-DEAD` / `VERIFIED-UNREFERENCED` | 12 production methods (`01_ast_static_report.md`) | `core/xuat_cleanup.py:110`, `core/font_manager.py:223`, `core/xunity_sync.py:188`, `misora.py:1626, 10632, 10640, 10681, 10689, 12514, 16906, 20768, 21424`. Verification-only (`git grep -w` gate). |
| **MAP-051** | P4 | `VERIFIED-UNREFERENCED` | `misora.py:1604-1630, 5224` | `_ReplaceRowProxy` (incl. `winfo_viewable`/`winfo_manager` shims) instantiated/dead. |
| **MAP-052** | P4 | `VERIFIED-UNREFERENCED` (prod) | `core/xunity_sync.py:184-186`, `assets/icon.py:235` | `has_jp_key` and `clear_icon_cache` are production-unreferenced, test-referenced only. |
| **MAP-053** | P4 | `UNVERIFIED-DEAD` | `assets/preview_frames.py:200-392` | 5 obsolete All Script preview helpers exported from `assets`. |
| **MAP-054** | P4 | `LIVE-ERRATUM + VERIFICATION-ONLY` | `core/xuat_index.py:488-507` | **LIVE Erratum (`DEC-20`):** `core/xuat_index.py:488 build_xuat_index_async` is **LIVE** (imported in `misora.py:72, 134`) and excluded from dead-code candidates (zero edits to immutable `audit_post_t04/`). |
| **MAP-055** | P4 | `DEFERRED` (`DEF-10`) | `misora.py:7634-7639`, unused imports/dead-stores | `apply_ngui_wrapper` dead branch and lint hygiene; deferred to `DEF-10`. |
| **MAP-056** | P4 (doc) | `SOURCE-OBSERVED` | `scan_static_ast.py`, `01_ast_static_report.md` | Exact split is `489 test_* / 12 production` (`501` total; `~465` in `00_AUDIT_SUMMARY.md` was approximate); dynamic dispatch & public top-level functions require manual grep gate. |

### K.5 Separate Non-Defect Contract Question (`CQ-01`, retired `MAP-062` slot)

| ID | Status | Target | Contract Question |
|---|---|---|---|
| **CQ-01** | `RESOLVED` (`STAB-W1-04` `2026-12-01`; `DEC-17` Option A1; retired `MAP-062` slot) | `core/story_ast.py:inject_box`, `misora.py:_apply_delta` | **RESOLVED (`DEC-17` Option A1):** `StoryDocument.inject_box()` now raises `ValueError` BEFORE any mutation whenever `seg_texts is not None and len(seg_texts) != len(box.segs)`, keeping the 3-branch flat redistribution fallback strictly for `seg_texts is None`. Added defensive length/ValueError guard in `MisoraApp._apply_delta(BoxEditDelta)`. Verified by `test_stab_w1_04_v2_empty_and_inject_contract` (`7/7 PASS`). |

### K.6 Non-MAP Findings (`SPLIT-SOURCE RULE` — Outside 58 Canonical `MAP-*` Slots)

| ID | Sev | Evidence | Target | Summary |
|---|---|---|---|---|
| **STAB-EXTRA-01** | P2-P3 | `SOURCE-OBSERVED → RESOLVED` (`STAB-W1-02` `2026-11-30`) | `misora.py:on_replace_all, _replace_box_preserving_segments` | **RESOLVED:** Hardened single-file Replace All with batch exception safety (`try/finally end_batch`), transactional per-box mutation with journal-error rollback, multi-segment preservation via `_replace_box_preserving_segments`, no-op guard, `_modified_box_uids` tracking, and complete status feedback (locked/cross-segment/unchanged/not-found). Verified by `test_stab_w1_02_singlefile_replace_undo` (`7/7 PASS`). |
| **STAB-EXTRA-02** | P3 | `SOURCE-OBSERVED + NEEDS-REPRO` | `misora.py:3090-3092` | `misora_config.json.tmp` orphan cleanup edge case. |
| **STAB-EXTRA-03** | P4 | `SOURCE-OBSERVED` (`DEC-20`) | `misora.py:22447-22450` | No-op `finally` block (verification-only, `DEC-20`). |
