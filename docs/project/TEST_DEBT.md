# Test Debt & Verification Ledger

**Role:** historical and outstanding test-environment debt only. Current top-level verification snapshot is in [PROJECT_STATE.md](../../PROJECT_STATE.md); re-run before making current claims.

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

### E.3 `RESOLVED` (Test Hygiene — `STAB-W1-11` `2026-12-02`): `tests/test_s2_dirty_contract.py::test_07_on_save_xuat_failure_keeps_true_retains_modified_boxes`

Pre-Commit-1 baseline on clean `HEAD` `70c6f7dd` reproduced `1 FAIL` (`test_07` swapped `app.current_doc = doc` without populating `_original_jp_by_uid` or registering JP keys on `sync_manager`, causing `STAB-W1-09` `MAP-029`/`MAP-060` to skip ineligible boxes without invoking `batch_sync`). Reconciled in `STAB-W1-11` by populating synthetic English `_original_jp_by_uid` + `sync_manager.register_jp_key()` (strictly test-fixture-only) and asserting `mock_batch_sync.assert_called_once()`. Verified in `tests/test_s2_dirty_contract.py` (`9 PASS + 3 SKIP` for missing bundle fixture, `test_07` PASS).

### E.4 Pre-existing live-Tk test notes (unrelated to `PA-05b` / Issue #46, observed 2026-12-15/16)

1. `tests/test_pa02b_live_tk.py::test_04` — fails on an outdated pre-`PA-03` 3-button assumption for `OptionsSettingsModal(category="mtl")` after `PA-03`/`PA-05a`/`PA-05b`/Issue #46 updates to the `MTL & XUAT Settings` category (re-observed as the same documented baseline failure during Issue #46 live QA: `6 PASS / 1 FAIL`).
2. `tests/test_v15_s01_stability_remediation.py::test_probe_2` — exhibits a pre-existing `PA-05a` `use_xuat_cache=True` async pump interaction (untouched in `PA-05b` and Issue #46).

Both are pre-existing local live-Tk test-hygiene debt items outside the 43 hosted headless suites and require a separate scoped test-reconciliation task rather than silent weakening.

## F. CI / tooling debt — TD-04

| ID | Status | Automated coverage | Remaining verification |
|---|---|---|---|
| TD-04 | **RESOLVED (Headless Scope — Active on main)** | `ci-headless.yml` registers **43 suites** at `main@95d81e07`, including native Glossary v4, Desktop, Story CLI family/workflow and subtitle contracts. See the exact-head matrix below. | Live Tk/DPI, licensed ATLAS, local MeCab/dictionaries, live game-client checks and proprietary bundle fixtures remain separate. See [MANUAL_QA.md](MANUAL_QA.md). |

The hosted gate uses Python 3.12 on Ubuntu and Windows, BOM-safe in-memory compilation, repository-size and bytecode hygiene checks, N-4 parity and the explicit headless unittest list. The selected modules avoid a display, Tk roots, proprietary bundles and licensed DLLs. `tests.test_misora_core` remains excluded because its recorded local run skips two fixture-dependent tests without `storydata_1001005.unity3d`.

### Verification matrix

| Revision and scope | Result |
|---|---|
| PR #72 audited head `8a9026c0`, 43 suites | [Hosted run #51517941817](https://github.com/ImaterialC/Misora-Editor/actions/runs/51517941817) succeeded on Ubuntu and Windows Python 3.12. Recorded local run 433 PASS / 2 SKIP. [Mirror #51517942346](https://github.com/ImaterialC/Misora-Editor/actions/runs/51517942346) succeeded. |
| Post-squash `main@95d81e07`, 43 suites registered | [Hosted run #51518151549](https://github.com/ImaterialC/Misora-Editor/actions/runs/51518151549) failed N-4 on both platforms before the unittest step. The index still embeds pre-squash `4f647fe5`; exact-main hosted test results are unverified. [Mirror #51518152176](https://github.com/ImaterialC/Misora-Editor/actions/runs/51518152176) succeeded. |

DOCS-12 local Windows / Python 3.12 run at the pinned source baseline: 43 suites, 433 PASS / 2 SKIP / 0 FAIL / 0 ERROR. `py -3.12 -B tools/generate_symbol_index.py --check` returned `CHECK FAIL` for the embedded revision alone. The 105 pre-existing `.pyc` files were unchanged, with zero new files.

The E.4 live-Tk notes remain historical local observations outside this gate. PA-05a native DPI/NTFS, Issue #46 native DPI, Desktop Glossary v4 native DPI and live-client QA remain separate checks. Earlier local PA-05b ATLAS and Issue #46 MeCab QA records are linked from [MILESTONES.md](MILESTONES.md). N-4 revision regeneration requires separate authorization.
