# Misora — Project State

**Snapshot:** `v1.4.15.21` (`refactor/mod-02-ui-widgets`, based on `main@4c248633963bfa86fdcbd8b49db2db0714277f79`) · 2026-12-03 `MOD-02` standalone widgets & progress-task extraction.
**Version authority:** root `__init__.py`. Latest public release: `1.4.15`; internal stabilization: `1.4.15.21`.
**Release:** `v1.5.0` campaign `CANCELLED`; `NOT RELEASED`; promotion `NOT AUTHORIZED`.

## Current engineering state
- Stabilization Wave 0 and Wave 1: complete.
- Stabilization Wave 2 (`STAB-W2-01..04b`):
  - `T-03` (`MAP-040/041`) and `T-08a` (`MAP-042/044`): `QA-VERIFIED / CLOSED` on Windows 11 (`v1.4.15.17` @ `84da761c`, 2 monitors, 100% & 125% DPI; archived in [ISSUE_HISTORY.md](docs/archive/ISSUE_HISTORY.md)).
  - `T-15` (`STAB-W2-04` `v1.4.15.18` + `STAB-W2-04b` `v1.4.15.19`): `QA-VERIFIED / CLOSED` on Windows 11 (`M-1`, `M-2`, `M-3`, `M-5` `PASS` on `v1.4.15.18` @ `b9d716c1`; `M-4a/M-4b` `PASS` on `v1.4.15.19` @ `568bdb6f`; archived in [ISSUE_HISTORY.md](docs/archive/ISSUE_HISTORY.md)).
  - `T-08b` (`MAP-043`): remains `ACTIVE` (`M-3..M-5 PASS`; `M-1/M-2 NOT PASS`, tied to post-freeze `T-08` ribbon redesign). `MAP-045` resolved; `MAP-046` dispositioned.
- `T-16` remains `NOT-FOUND` (`NEEDS-REPRO` awaiting screenshot/log); prioritized UX/terminology proposals `T-17..T-22` remain logged in [ISSUES.md](docs/project/ISSUES.md).
- **`DEF-10` modular decomposition:** active under `DEC-23` using small, behavior-preserving Strangler Fig PRs. `MOD-01` (`v1.4.15.20`) extracts pure geometry/DPI and theme/WCAG foundations into `ui/`; `MOD-02` (`v1.4.15.21`) extracts only `ToolTip`, `create_tooltip`, `NguiColorPickerPopup`, `_ProgressTask`, and `_ProgressTaskManager` into `ui/widgets.py`, retaining direct `misora.py` re-exports and the legacy `PRICONNE_SWATCHES` name. `T-08` ribbon redesign remains separate and has pending Project Lead icon & button-function revisions.
- Feature Freeze remains active; Wave 3 (`MAP-050..056`, `STAB-EXTRA-03`) remains verification-only under `DEC-20`.

## Verification snapshot (STAB-W2-04b)
- Discovered: `647` test cases (`+2` in `tests/test_stab_w2_04_t15_cross_file_clipboard_meta.py`, `9/9 OK`); this is not a pass count.
- `STAB-W2-04b` targeted 8-suite gate: `72` tests run (`51 PASS / 21 SKIP / 0 FAIL / 0 ERROR`; `9/9 OK` in `test_stab_w2_04_t15_cross_file_clipboard_meta`; `63` run `OK (skipped=21)` in sub-batch 2; skips solely missing proprietary `storydata_1001005.unity3d`).
- Monolithic `unittest discover -s tests -v`: `TCL_ASYNC_DELETE=0`, `0` single-line `FAIL`/`ERROR` matches before Windows GDI bitmap allocation ceiling (`Fail to allocate bitmap`, exit `2147483651`) in trailing `test_v15_s11e_polish_splash_menu_tooltips`; standalone `test_v15_s11e`: `9/9 PASS` (`OK` in `27.694s`).
- Re-run on the target Windows/Python 3.12 environment before treating this snapshot as current.

## Context loading
Read [AGENTS.md](AGENTS.md) and [Context Router](docs/ai/CONTEXT_ROUTER.md). Load only the one topic ledger selected by the router; do not bulk-load project history.

## MOD-02 verification status
- Scope is limited to `__init__.py`, `ui/widgets.py`, `misora.py`, `tests/test_s8b4_ui_polishing.py` (Rule 23 source loading only), `tests/test_mod_02_ui_widgets_extract.py`, `PROJECT_STATE.md`, and `CHANGELOG.md`. `docs/architecture/MISORA_SYMBOL_INDEX.md` is intentionally unchanged pending local N-4 regeneration.
- Local execution: **NOT RUN**. No local repository checkout was present and shell network access to GitHub was unavailable. Python compilation, the new headless test, existing tooltip/Tk tests, and all other unittest suites remain **NOT RUN / PENDING local verification on Windows / Python 3.12**.
- Full `unittest discover` and GUI/Tkinter tests were not run in the Linux headless environment.
- `tools/generate_symbol_index.py` already discovers `ui/**/*.py` recursively; run its N-4 regeneration and `--check` locally on Windows after checking out this branch.

## MOD-01 verification status
- Scope is limited to the new `ui/` foundation modules (`ui/__init__.py`, `ui/geometry.py`, `ui/theme_utils.py`), their `misora.py` re-exports, `tools/generate_symbol_index.py`, `tests/test_mod_01_ui_foundation_extract.py`, and allowlisted project documentation.
- Windows 11 / Python 3.12.10 verification completed (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`utf-8-sig`) clean across all 7 touched/entry Python files; pure `CRLF` (`bare_cr=0`, `bare_lf=0`) verified on `misora.py`, `ui/*.py`, and `tests/test_mod_01_ui_foundation_extract.py`.
  - Discovered test cases: `653` (`647 + 6` in `tests/test_mod_01_ui_foundation_extract.py`); this is not a pass count.
  - Targeted 11-suite Windows/Tk gate: `83` tests run (`83 PASS / 0 SKIP / 0 FAIL / 0 ERROR`): `test_mod_01_ui_foundation_extract` (`6/6`), `test_t08a_tooltip_clamping` (`10/10`), `test_stab_w2_02_t08a_geometry_win64` (`8/8`), `test_v15_s04_layout_drawer_controls` (`8/8`), `test_s8b4_ui_polishing` (`8/8`), `test_s9c_workspace_safety` (`4/4`), `test_phase3_performance_config` (`6/6`), `test_p3_s02_hygiene` (`5/5`), `test_v15_s01_stability_remediation` (`11/11`), `test_v15_s08_release_gate_stress` (`8/8`), `test_v15_s11e_polish_splash_menu_tooltips` (`9/9`).
  - `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed via `tools/generate_symbol_index.py` in the N-4 follow-up commit.
