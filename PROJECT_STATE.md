# Misora — Project State

**Snapshot:** `v1.4.15.20` (`refactor/mod-01-ui-foundation-geometry-theme`, based on `main@f97cf7f70dc157883350aeb7a6ce4845cae8d5c7`) · 2026-12-03 `MOD-01` UI foundation extraction.
**Version authority:** root `__init__.py`. Latest public release: `1.4.15`; internal stabilization: `1.4.15.20`.
**Release:** `v1.5.0` campaign `CANCELLED`; `NOT RELEASED`; promotion `NOT AUTHORIZED`.

## Current engineering state
- Stabilization Wave 0 and Wave 1: complete.
- Stabilization Wave 2 (`STAB-W2-01..04b`):
  - `T-03` (`MAP-040/041`) and `T-08a` (`MAP-042/044`): `QA-VERIFIED / CLOSED` on Windows 11 (`v1.4.15.17` @ `84da761c`, 2 monitors, 100% & 125% DPI; archived in [ISSUE_HISTORY.md](docs/archive/ISSUE_HISTORY.md)).
  - `T-15` (`STAB-W2-04` `v1.4.15.18` + `STAB-W2-04b` `v1.4.15.19`): `QA-VERIFIED / CLOSED` on Windows 11 (`M-1`, `M-2`, `M-3`, `M-5` `PASS` on `v1.4.15.18` @ `b9d716c1`; `M-4a/M-4b` `PASS` on `v1.4.15.19` @ `568bdb6f`; archived in [ISSUE_HISTORY.md](docs/archive/ISSUE_HISTORY.md)).
  - `T-08b` (`MAP-043`): remains `ACTIVE` (`M-3..M-5 PASS`; `M-1/M-2 NOT PASS`, tied to post-freeze `T-08` ribbon redesign). `MAP-045` resolved; `MAP-046` dispositioned.
- `T-16` remains `NOT-FOUND` (`NEEDS-REPRO` awaiting screenshot/log); prioritized UX/terminology proposals `T-17..T-22` remain logged in [ISSUES.md](docs/project/ISSUES.md).
- **`DEF-10` modular decomposition:** active under `DEC-23` using small, behavior-preserving Strangler Fig PRs. `MOD-01` (`v1.4.15.20`) extracts only pure geometry/DPI and theme/WCAG foundations into `ui/`, retaining direct `misora.py` re-exports. `T-08` ribbon redesign remains separate and has pending Project Lead icon & button-function revisions.
- Feature Freeze remains active; Wave 3 (`MAP-050..056`, `STAB-EXTRA-03`) remains verification-only under `DEC-20`.

## Verification snapshot (STAB-W2-04b)
- Discovered: `647` test cases (`+2` in `tests/test_stab_w2_04_t15_cross_file_clipboard_meta.py`, `9/9 OK`); this is not a pass count.
- `STAB-W2-04b` targeted 8-suite gate: `72` tests run (`51 PASS / 21 SKIP / 0 FAIL / 0 ERROR`; `9/9 OK` in `test_stab_w2_04_t15_cross_file_clipboard_meta`; `63` run `OK (skipped=21)` in sub-batch 2; skips solely missing proprietary `storydata_1001005.unity3d`).
- Monolithic `unittest discover -s tests -v`: `TCL_ASYNC_DELETE=0`, `0` single-line `FAIL`/`ERROR` matches before Windows GDI bitmap allocation ceiling (`Fail to allocate bitmap`, exit `2147483651`) in trailing `test_v15_s11e_polish_splash_menu_tooltips`; standalone `test_v15_s11e`: `9/9 PASS` (`OK` in `27.694s`).
- Re-run on the target Windows/Python 3.12 environment before treating this snapshot as current.

## Context loading
Read [AGENTS.md](AGENTS.md) and [Context Router](docs/ai/CONTEXT_ROUTER.md). Load only the one topic ledger selected by the router; do not bulk-load project history.

## MOD-01 verification status
- Scope is limited to the new `ui/` foundation modules, their `misora.py` re-exports, the symbol-index generator, and the allowlisted project documentation/test file.
- The requested local Python compile, symbol-index generation/check, and pure non-Tk unittest commands were **NOT RUN** in this remote API-only authoring environment; do not treat this status as a pass.
- Windows Tk/GDI verification is **PENDING local verification on Windows / Python 3.12**. GUI/Tk suites were not run in a Linux headless environment.
