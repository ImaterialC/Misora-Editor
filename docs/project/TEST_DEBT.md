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

Both are pre-existing local live-Tk test-hygiene debt items outside the 36 hosted headless suites and require a separate scoped test-reconciliation task rather than silent weakening.

## F. CI / tooling debt — TD-04

| ID | Status | Automated coverage | Remaining verification |
|---|---|---|---|
| TD-04 | **RESOLVED (Headless Scope — Active on main)** | Merged via PR `#26` and expanded through PA-01 PR `#30`, PA-02a PR `#32`, PA-02b PR `#33`, PA-03 PR `#36`, PA-04 PR `#39`, PA-05a PR `#42`, PA-05b PR `#44`, and Issue #46 PR `#47`: `ci-headless.yml` covers **36 suites / 370 tests** (`windows-latest`: **369 PASS / 1 platform-only SKIP** — `test_non_windows_token_is_not_persisted`, with real Windows Job Object grandchild kill & `wait_exit` tests `PASS`; `ubuntu-latest`: **364 PASS / 6 platform-only SKIP** — Windows-only DPAPI/Win32/Job Object checks skipped cleanly) on `ubuntu-latest` and `windows-latest` with Python `3.12`, BOM-safe compile, repository-size / zero-`.pyc` hygiene, and N-4 LF-canonical parity (`CHECK PASS`). | Windows live-Tk/DPI suites (including `tests/test_pa05a_live_tk.py` native Windows 125% DPI / Developer-Mode `test_ntfs_symlink` and Issue #46 native Windows 125% OS DPI visual QA in [MANUAL_QA.md](MANUAL_QA.md)), real licensed `ATLAS V14` + `AtleCont.dll` / real `Local / Sugoi` server checks (`DEC-25` S10), local `mecab.exe` + dictionary / optional `fugashi` live checks (`DEC-26`), live *Princess Connect! Re:Dive* client smoke tests, and tests requiring proprietary `.unity3d` fixtures remain outside hosted headless CI; they are separate local/manual verification. |

The selected hosted test gate is intentionally limited to modules verified to run without `DISPLAY`, `tk.Tk()`, `Toplevel`, proprietary `.unity3d` fixtures, licensed third-party DLLs, or local MeCab binaries/dictionaries. Windows live-Tk/DPI suites remain local/manual; PA-02a/b acceptance was signed off in Issue #31 closure comment `#7514478350`, PA-03 Windows 11 live-Tk/DPI acceptance was signed off in Issue #35 closure comment `#7539533133`, PA-04 + `right_rail` Windows 11 live-Tk/DPI verification was recorded in Issue #38 closure comment `#7575659695` (with live game client testing deferred to [MANUAL_QA.md](MANUAL_QA.md)), PA-05a Windows 11 live-Tk/Light+Dark verification was recorded in Issue #40 `#7709850692` / `ImaterialC/Misora-Reference@151831b1` (`test_pa05a_live_tk`: `3 PASS, 1 SKIP` `winerror=1314`, captures at 96 native DPI with Tk scaled ~125%; native Windows 125% display scaling caveat tracked in [MANUAL_QA.md](MANUAL_QA.md)), PA-05b Windows 11 live `ATLAS V14.0L10` (`7/7 PASS`, cold `433.87 ms` / warm `47.52 ms`, PID `2880` reused & Job Object killed, `0` orphan processes) and 125% DPI Light/Dark Tk QA was recorded in Issue #40 `#7754956444` / `ImaterialC/Misora-Reference@d44e110c`, and Issue #46 Windows 11 live `mecab.exe` (`47.8 ms` cold / `0.4 ms` warm explicit `dic_dir`; `40.0 ms` cold / `0.3 ms` warm blank `dic_dir` via `bin\mecabrc`), real `fugashi` inflected/OOV checks, `test_stab_w0_02_teardown_lifecycle` (`9/9 PASS`), `0` orphan processes, and 8 Light/Dark `PrintWindow` PNGs (at native 96 DPI with Tk scaling `~1.25`; native 125% Windows OS DPI visual QA tracked in [MANUAL_QA.md](MANUAL_QA.md)) were recorded in Issue #46 closure comment `#7783328979` / `ImaterialC/Misora-Reference@ea09d458` — none are part of the 36 hosted suites. `tests.test_misora_core` remains excluded because its recorded local run skips two fixture-dependent tests when the proprietary `storydata_1001005.unity3d` fixture is unavailable.

Latest verified hosted matrix (PR #47 exact audited HEAD `393ef04c`, squash-merged as `main@041bf23f`, post-merge N-4 sync `main@9a1b1e66`, GitHub Actions run [#49879383086](https://github.com/ImaterialC/Misora-Editor/actions/runs/49879383086)): both `ubuntu-latest` (`364 PASS / 6 platform-only SKIP`) and `windows-latest` (`369 PASS / 1 platform-only SKIP`, including real Windows Job Object grandchild kill & `wait_exit` tests `PASS`) on Python `3.12` passed Steps A–E across all **36 headless suites / 370 tests**. N-4 `tools/generate_symbol_index.py --check` returned `CHECK PASS`; the pre-/post-run hygiene assertions found `0 .pyc` files; LF-canonical parity passed across native Windows CRLF and Ubuntu LF checkouts (Publish AI Code Slices PR mirror run `#49879383966` and post-merge `ai-slices` mirror `068ce9c5` also succeeded).
