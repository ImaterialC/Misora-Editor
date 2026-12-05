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

## F. CI / tooling debt — TD-04

| ID | Status | Automated coverage | Remaining verification |
|---|---|---|---|
| TD-04 | **In review — hosted Ubuntu/Windows headless suites passing; updated PR head pending push** | GitHub Actions on `ubuntu-latest` and `windows-latest`, Python 3.12; BOM-safe compile of 143 tracked Python files, size/bytecode hygiene, N-4 symbol-index comparison, and 26 selected pure-Python headless suites (`179/179` passing per OS) | Tk/GUI suites and tests requiring proprietary `.unity3d` fixtures remain local Windows manual/targeted verification; they are not represented as hosted CI coverage. `tools/generate_symbol_index.py` now uses LF-canonical SHA-256 hashing and `--check` comparison for cross-platform parity across native Windows CRLF and Ubuntu LF checkouts; live Ubuntu/Windows CI confirmation on the updated PR head is pending push. |

The selected hosted test gate is intentionally limited to modules verified to run without `DISPLAY`, `tk.Tk()`, `Toplevel`, or production `.unity3d` fixtures. `tests.test_misora_core` is excluded because its current local run skips two fixture-dependent tests when the proprietary fixture is unavailable.

Latest verified hosted matrix (prior commit): both Ubuntu and Windows completed with `179/179 PASS` and a post-run zero-`.pyc` assertion. `tools/generate_symbol_index.py` now computes LF-canonical file fingerprints and normalizes CRLF during `--check` for cross-platform parity with `docs/architecture/MISORA_SYMBOL_INDEX.md` (regenerated locally on Windows); live Ubuntu/Windows CI confirmation on the updated PR head is pending push.
