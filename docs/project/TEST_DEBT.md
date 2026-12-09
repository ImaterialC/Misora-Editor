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
| TD-04 | **RESOLVED (Headless Scope — Active on main)** | Merged via PR `#26` and expanded through PA-01 PR `#30`, PA-02a PR `#32`, PA-02b PR `#33`, and PA-03 PR `#36`: `ci-headless.yml` covers exactly 32 suites (`247/247 PASS` per OS) on `ubuntu-latest` and `windows-latest` with Python `3.12`, BOM-safe compile, repository-size / zero-`.pyc` hygiene, and N-4 LF-canonical parity (`CHECK PASS`). | Windows live-Tk/DPI suites and tests requiring proprietary `.unity3d` fixtures remain outside hosted headless CI; they are separate local/manual verification. |

The selected hosted test gate is intentionally limited to modules verified to run without `DISPLAY`, `tk.Tk()`, `Toplevel`, or production `.unity3d` fixtures. Windows live-Tk/DPI suites remain local/manual; PA-02a/b acceptance was signed off in Issue #31 closure comment `#7514478350` and PA-03 Windows 11 live-Tk/DPI acceptance was signed off separately in Issue #35 closure comment `#7539533133` — neither is part of the 32 hosted suites. `tests.test_misora_core` remains excluded because its recorded local run skips two fixture-dependent tests when the proprietary `storydata_1001005.unity3d` fixture is unavailable.

Latest verified hosted matrix (`main@f20d33c9`, GitHub Actions run `#48216111364`): both `ubuntu-latest` and `windows-latest` (Python `3.12`) completed with `247/247 PASS` across exactly 32 headless suites. N-4 `tools/generate_symbol_index.py --check` returned `CHECK PASS`; the pre-/post-run hygiene assertions found `0 .pyc` files. LF-canonical parity passed across native Windows CRLF and Ubuntu LF checkouts.
