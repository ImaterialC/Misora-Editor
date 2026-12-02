# Misora — Project State

**Snapshot:** `v1.4.15.18` (`STAB-W2-04`, base `main@c15b2b651d08fe4a1a0ee8220f5b70415d8f0e4b`) · 2026-12-03 `T-15` P1 fix + `T-16` audit.
**Version authority:** root `__init__.py`. Latest public release: `1.4.15`; internal stabilization: `1.4.15.18`.
**Release:** `v1.5.0` campaign `CANCELLED`; `NOT RELEASED`; promotion `NOT AUTHORIZED`.

## Current engineering state
- Stabilization Wave 0 and Wave 1: complete.
- Stabilization Wave 2 (`STAB-W2-01..03`):
  - `T-03` (`MAP-040/041`) and `T-08a` (`MAP-042/044`): `QA-VERIFIED / CLOSED` on Windows 11 (`v1.4.15.17` @ `84da761c`, 2 monitors, 100% & 125% DPI; archived in [ISSUE_HISTORY.md](docs/archive/ISSUE_HISTORY.md)).
  - `T-08b` (`MAP-043`): remains `ACTIVE` (`M-3..M-5 PASS`; `M-1/M-2 NOT PASS`, tied to post-freeze `T-08` ribbon redesign). `MAP-045` resolved; `MAP-046` dispositioned.
- Stabilization Wave 2 Slice 4 (`STAB-W2-04`, `v1.4.15.18`): `T-15` (P1 cross-file Box 0 metadata overwrite, `_selected_boxes` leak, silent `on_box_copy` `{-1}` no-op & `safe_clipboard_set` failure) is `CODE-FIXED / MANUAL-PENDING` (`M-1..M-5`); `T-16` audited as `NOT-FOUND` (`NEEDS-REPRO` awaiting screenshot/log). Prioritized UX/terminology proposals `T-17..T-22` remain logged in [ISSUES.md](docs/project/ISSUES.md).
- Feature Freeze remains active. `T-08` ribbon redesign requires mockup/usability sign-off.
- `DEF-10` decomposition remains deferred/unscheduled; Wave 3 (`MAP-050..056`, `STAB-EXTRA-03`) remains verification-only under `DEC-20`.

## Verification snapshot (STAB-W2-04)
- Discovered: `645` test cases (`+7` in `tests/test_stab_w2_04_t15_cross_file_clipboard_meta.py`); this is not a pass count.
- Targeted 12-suite gate: `121` tests run (`108 PASS / 13 SKIP / 0 FAIL / 0 ERROR`; skips are missing proprietary `storydata_1001005.unity3d` in `test_misora_ui_integration`).
- Monolithic discovery: `586` parsed `PASS / 35 SKIP / 3 FAIL / 2 ERROR` (`TCL_ASYNC_DELETE=0`; all `5` FAIL/ERROR solely in fixture-blocked `test_s8b2_memory_guards` `test_01..test_05`) before Windows GDI bitmap allocation ceiling (`exit -2147483645`) in final suite `test_v15_s11e_polish_splash_menu_tooltips`; standalone `test_v15_s11e`: `9/9 PASS` (`OK`).
- Re-run on the target Windows/Python 3.12 environment before treating this snapshot as current.

## Context loading
Read [AGENTS.md](AGENTS.md) and [Context Router](docs/ai/CONTEXT_ROUTER.md). Load only the one topic ledger selected by the router; do not bulk-load project history.
