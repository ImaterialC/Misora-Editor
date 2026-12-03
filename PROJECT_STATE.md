# Misora — Project State

**Snapshot:** `v1.4.15.19` (`STAB-W2-04b`, base `main@b9d716c126a0bd17916ef6a7582c0237d0f55768`) · 2026-12-03 `T-15` `M-4` `on_box_copy()` Box 0 micro-hotfix.
**Version authority:** root `__init__.py`. Latest public release: `1.4.15`; internal stabilization: `1.4.15.19`.
**Release:** `v1.5.0` campaign `CANCELLED`; `NOT RELEASED`; promotion `NOT AUTHORIZED`.

## Current engineering state
- Stabilization Wave 0 and Wave 1: complete.
- Stabilization Wave 2 (`STAB-W2-01..03`):
  - `T-03` (`MAP-040/041`) and `T-08a` (`MAP-042/044`): `QA-VERIFIED / CLOSED` on Windows 11 (`v1.4.15.17` @ `84da761c`, 2 monitors, 100% & 125% DPI; archived in [ISSUE_HISTORY.md](docs/archive/ISSUE_HISTORY.md)).
  - `T-08b` (`MAP-043`): remains `ACTIVE` (`M-3..M-5 PASS`; `M-1/M-2 NOT PASS`, tied to post-freeze `T-08` ribbon redesign). `MAP-045` resolved; `MAP-046` dispositioned.
- Stabilization Wave 2 Slice 4 (`STAB-W2-04` `v1.4.15.18` + `STAB-W2-04b` `v1.4.15.19`): `T-15` Windows Manual QA on `v1.4.15.18` (`b9d716c1`) recorded `M-1`, `M-2`, `M-3`, `M-5` `PASS`; `M-4` `NOT PASS` (`on_box_copy()` while active on Box 0 with empty selection copied Box 0 + Box 1). `STAB-W2-04b` (`v1.4.15.19`) hotfixes `on_box_copy()` -> `CODE-FIXED / MANUAL-PENDING` (`M-4` re-check). `T-16` remains `NOT-FOUND` (`NEEDS-REPRO`); proposals `T-17..T-22` remain logged in [ISSUES.md](docs/project/ISSUES.md).
- Feature Freeze remains active. `T-08` ribbon redesign requires mockup/usability sign-off.
- `DEF-10` decomposition remains deferred/unscheduled; Wave 3 (`MAP-050..056`, `STAB-EXTRA-03`) remains verification-only under `DEC-20`.

## Verification snapshot (STAB-W2-04b)
- Discovered: `647` test cases (`+2` in `tests/test_stab_w2_04_t15_cross_file_clipboard_meta.py`, `9/9 OK`); this is not a pass count.
- `STAB-W2-04b` targeted 8-suite gate: `72` tests run (`51 PASS / 21 SKIP / 0 FAIL / 0 ERROR`; `9/9 OK` in `test_stab_w2_04_t15_cross_file_clipboard_meta`; `63` run `OK (skipped=21)` in sub-batch 2; skips solely missing proprietary `storydata_1001005.unity3d`).
- Monolithic `unittest discover -s tests -v`: `TCL_ASYNC_DELETE=0`, `0` single-line `FAIL`/`ERROR` matches before Windows GDI bitmap allocation ceiling (`Fail to allocate bitmap`, exit `2147483651`) in trailing `test_v15_s11e_polish_splash_menu_tooltips`; standalone `test_v15_s11e`: `9/9 PASS` (`OK` in `27.694s`).
- Re-run on the target Windows/Python 3.12 environment before treating this snapshot as current.

## Context loading
Read [AGENTS.md](AGENTS.md) and [Context Router](docs/ai/CONTEXT_ROUTER.md). Load only the one topic ledger selected by the router; do not bulk-load project history.
