# Misora — Project State

**Snapshot:** `v1.4.15.23` (`refactor/mod-04-ui-dialogs-mtl`, based on `main@31d85de3a242fccecb586573f4171e7c2892defd`) · 2026-12-03 `MOD-04` MTL/AI dialog extraction.
**Version authority:** root `__init__.py`. Latest public release: `1.4.15`; internal stabilization: `1.4.15.23`.
**Release:** `v1.5.0` campaign `CANCELLED`; `NOT RELEASED`; promotion `NOT AUTHORIZED`.

## Current engineering state
- Stabilization Wave 0 and Wave 1: complete.
- Stabilization Wave 2 (`STAB-W2-01..04b`):
  - `T-03` (`MAP-040/041`) and `T-08a` (`MAP-042/044`): `QA-VERIFIED / CLOSED` on Windows 11 (`v1.4.15.17` @ `84da761c`, 2 monitors, 100% & 125% DPI; archived in [ISSUE_HISTORY.md](docs/archive/ISSUE_HISTORY.md)).
  - `T-15` (`STAB-W2-04` `v1.4.15.18` + `STAB-W2-04b` `v1.4.15.19`): `QA-VERIFIED / CLOSED` on Windows 11 (`M-1`, `M-2`, `M-3`, `M-5` `PASS` on `v1.4.15.18` @ `b9d716c1`; `M-4a/M-4b` `PASS` on `v1.4.15.19` @ `568bdb6f`; archived in [ISSUE_HISTORY.md](docs/archive/ISSUE_HISTORY.md)).
  - `T-08b` (`MAP-043`): remains `ACTIVE` (`M-3..M-5 PASS`; `M-1/M-2 NOT PASS`, tied to post-freeze `T-08` ribbon redesign). `MAP-045` resolved; `MAP-046` dispositioned.
- `T-16` remains `NOT-FOUND` (`NEEDS-REPRO` awaiting screenshot/log); prioritized UX/terminology proposals `T-17..T-22` remain logged in [ISSUES.md](docs/project/ISSUES.md).
- **`DEF-10` modular decomposition:** active under `DEC-23` using small, behavior-preserving Strangler Fig PRs. `MOD-01` (`v1.4.15.20`) extracts pure geometry/DPI and theme/WCAG foundations into `ui/`; `MOD-02` (`v1.4.15.21`) extracts only `ToolTip`, `create_tooltip`, `NguiColorPickerPopup`, `_ProgressTask`, and `_ProgressTaskManager` into `ui/widgets.py`, retaining direct `misora.py` re-exports and the legacy `PRICONNE_SWATCHES` name. `MOD-03` (`v1.4.15.22`) extracts `safe_grab_release`, `ProjectDiffDialog`, `SupportMeDialog`, `ScriptPastePreviewDialog`, and `AutoWordWrapDialog` into `ui/dialogs/common.py`, retaining the `misora.py` facade and dynamic PayPal toggle seam. `MOD-04` (`v1.4.15.23`) extracts only `MTLSettingsDialog`, `AIPromptSettingsDialog`, `TranslatorAssistantDialog`, and `BatchTranslateDialog` into `ui/dialogs/mtl.py`, retaining dynamic worker-helper patch seams and the `misora.py` facade. `T-08` ribbon redesign remains separate and has pending Project Lead icon & button-function revisions.
- Feature Freeze remains active; Wave 3 (`MAP-050..056`, `STAB-EXTRA-03`) remains verification-only under `DEC-20`.

## Verification snapshot (STAB-W2-04b)
- Discovered: `647` test cases (`+2` in `tests/test_stab_w2_04_t15_cross_file_clipboard_meta.py`, `9/9 OK`); this is not a pass count.
- `STAB-W2-04b` targeted 8-suite gate: `72` tests run (`51 PASS / 21 SKIP / 0 FAIL / 0 ERROR`; `9/9 OK` in `test_stab_w2_04_t15_cross_file_clipboard_meta`; `63` run `OK (skipped=21)` in sub-batch 2; skips solely missing proprietary `storydata_1001005.unity3d`).
- Monolithic `unittest discover -s tests -v`: `TCL_ASYNC_DELETE=0`, `0` single-line `FAIL`/`ERROR` matches before Windows GDI bitmap allocation ceiling (`Fail to allocate bitmap`, exit `2147483651`) in trailing `test_v15_s11e_polish_splash_menu_tooltips`; standalone `test_v15_s11e`: `9/9 PASS` (`OK` in `27.694s`).
- Re-run on the target Windows/Python 3.12 environment before treating this snapshot as current.

## Context loading
Read [AGENTS.md](AGENTS.md) and [Context Router](docs/ai/CONTEXT_ROUTER.md). Load only the one topic ledger selected by the router; do not bulk-load project history.

## MOD-04 verification status
- Scope is limited to `__init__.py`, `ui/dialogs/mtl.py`, `ui/dialogs/__init__.py`, `misora.py`, `tests/test_p3_s11_mtl_threading.py` (nested `get_function_src` helper only), `tests/test_p3_s20_mtl_drawer_dialogue.py` (Guard 1 source loader only), `tests/test_mod_04_ui_dialogs_mtl_extract.py`, `PROJECT_STATE.md`, and `CHANGELOG.md`. No other tests, `core/**`, `assets/**`, `tools/**`, or `AGENTS.md` files were changed.
- Windows 11 / Python 3.12.10 verification completed (`py -3.12 -B -W error::SyntaxWarning`) after Gatekeeper fixes in `ui/dialogs/mtl.py` (`game_to_xuat` import, `_resolve_mtl_engine`, `_resolve_norm_meta_path_key`, unused `copy` removal):
  - BOM-safe in-memory `compile()` (`utf-8-sig`) clean across `__init__.py`, `ui/dialogs/__init__.py`, `ui/dialogs/mtl.py`, `misora.py`, `tests/test_p3_s11_mtl_threading.py`, `tests/test_p3_s20_mtl_drawer_dialogue.py`, and `tests/test_mod_04_ui_dialogs_mtl_extract.py`; pure `CRLF` (`bare_cr=0`, `bare_lf=0`) verified on all 7 Python files plus `PROJECT_STATE.md` and `CHANGELOG.md`.
  - Discovered test cases: `668` (`663 + 5` in `tests/test_mod_04_ui_dialogs_mtl_extract.py`); this is not a pass count.
  - Targeted 14-suite Windows/Tk gate: `90` tests run (`90 PASS / 0 SKIP / 0 FAIL / 0 ERROR`): `test_mod_04_ui_dialogs_mtl_extract` (`5/5`), `test_mod_03_ui_dialogs_common_extract` (`5/5`), `test_mod_02_ui_widgets_extract` (`5/5`), `test_mod_01_ui_foundation_extract` (`6/6`), `test_p3_s11_mtl_threading` (`9/9`), `test_p3_s20_mtl_drawer_dialogue` (`3/3`), `test_p3_s21_mtl_drawer_all_script` (`3/3`), `test_s6_threading_decoupling` (`8/8`), `test_stab_w0_03_timer_dialog_hygiene` (`12/12`), `test_stab_w1_10_batch_rawbytes_mock_deepcopy` (`5/5`), `test_s8a_dialog_grab_safety` (`10/10`), `test_p3_s23_dead_code_cleanup` (`4/4`), `test_phase5_mtl_security_preview` (`7/7`), and `test_v15_s08_release_gate_stress` (`8/8`); `post_pyc_count == pre_pyc_count` (`131`).
- `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed via `tools/generate_symbol_index.py` in the N-4 follow-up commit (`tools/generate_symbol_index.py` already recursively discovers `ui/**/*.py`).

## MOD-03 verification status
- Scope is limited to `__init__.py`, `ui/dialogs/__init__.py`, `ui/dialogs/common.py`, `misora.py`, `tests/test_mod_03_ui_dialogs_common_extract.py`, `PROJECT_STATE.md`, and `CHANGELOG.md`. Existing unrelated tests, `core/**`, `assets/**`, `tools/**`, and `AGENTS.md` are untouched.
- Windows 11 / Python 3.12.10 verification completed (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`utf-8-sig`) clean across `__init__.py`, `ui/dialogs/__init__.py`, `ui/dialogs/common.py`, `misora.py`, and `tests/test_mod_03_ui_dialogs_common_extract.py`; pure `CRLF` (`bare_cr=0`, `bare_lf=0`) verified on all 5 Python files plus `PROJECT_STATE.md` and `CHANGELOG.md`.
  - Discovered test cases: `663` (`658 + 5` in `tests/test_mod_03_ui_dialogs_common_extract.py`); this is not a pass count.
  - Targeted 12-suite Windows/Tk gate: `75` tests run (`75 PASS / 0 SKIP / 0 FAIL / 0 ERROR`): `test_mod_03_ui_dialogs_common_extract` (`5/5`), `test_mod_02_ui_widgets_extract` (`5/5`), `test_mod_01_ui_foundation_extract` (`6/6`), `test_s8a_dialog_grab_safety` (`10/10`), `test_v15_s05_speaker_console_about` (`7/7`), `test_v15_s11b_scanner_save_preview` (`6/6`), `test_p3_s16_misora_workspace` (`4/4`), `test_v15_s06_tools_word_wrap` (`8/8`), `test_p3_s05_treeview_csif` (`4/4`), `test_phase4_import_export_preview` (`5/5`), `test_stab_w1_03_speaker_paste_undo` (`6/6`), and `test_v15_s11e_polish_splash_menu_tooltips` (`9/9`); `post_pyc_count == pre_pyc_count` (`129`).
- `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed via `tools/generate_symbol_index.py` in the N-4 follow-up commit (`tools/generate_symbol_index.py` already recursively discovers `ui/**/*.py`).

## MOD-02 verification status
- Scope is limited to `__init__.py`, `ui/widgets.py`, `misora.py`, `tests/test_s8b4_ui_polishing.py` (Rule 23 source loading only), `tests/test_mod_02_ui_widgets_extract.py`, `PROJECT_STATE.md`, and `CHANGELOG.md`.
- Windows 11 / Python 3.12.10 verification completed (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`utf-8-sig`) clean across `__init__.py`, `ui/widgets.py`, `misora.py`, `tests/test_s8b4_ui_polishing.py`, and `tests/test_mod_02_ui_widgets_extract.py`; pure `CRLF` (`bare_cr=0`, `bare_lf=0`) verified on `ui/widgets.py`, `tests/test_mod_02_ui_widgets_extract.py`, `PROJECT_STATE.md`, and `CHANGELOG.md`.
  - Discovered test cases: `658` (`653 + 5` in `tests/test_mod_02_ui_widgets_extract.py`); this is not a pass count.
  - Targeted 11-suite Windows/Tk gate + standalone color-picker memory guard: `77` tests run (`77 PASS / 0 SKIP / 0 FAIL / 0 ERROR`): `test_mod_02_ui_widgets_extract` (`5/5`), `test_mod_01_ui_foundation_extract` (`6/6`), `test_t08a_tooltip_clamping` (`10/10`), `test_t02_next_tooltip` (`8/8`), `test_s8b4_ui_polishing` (`8/8`), `test_p3_s23_dead_code_cleanup` (`4/4`), `test_s8a_dialog_grab_safety` (`10/10`), `test_v15_s11_xuat_archiving_progress` (`7/7`), `test_phase4_import_export_preview` (`5/5`), `test_p3_s13_ribbon_shortcuts` (`4/4`), `test_v15_s11e_polish_splash_menu_tooltips` (`9/9`), and `test_s8b2_memory_guards.TestS8b2MemoryGuards.test_08_color_picker_resets_parent_and_buffers` (`1/1`).
  - `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed via `tools/generate_symbol_index.py` in the N-4 follow-up commit.

## MOD-01 verification status
- Scope is limited to the new `ui/` foundation modules (`ui/__init__.py`, `ui/geometry.py`, `ui/theme_utils.py`), their `misora.py` re-exports, `tools/generate_symbol_index.py`, `tests/test_mod_01_ui_foundation_extract.py`, and allowlisted project documentation.
- Windows 11 / Python 3.12.10 verification completed (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`utf-8-sig`) clean across all 7 touched/entry Python files; pure `CRLF` (`bare_cr=0`, `bare_lf=0`) verified on `misora.py`, `ui/*.py`, and `tests/test_mod_01_ui_foundation_extract.py`.
  - Discovered test cases: `653` (`647 + 6` in `tests/test_mod_01_ui_foundation_extract.py`); this is not a pass count.
  - Targeted 11-suite Windows/Tk gate: `83` tests run (`83 PASS / 0 SKIP / 0 FAIL / 0 ERROR`): `test_mod_01_ui_foundation_extract` (`6/6`), `test_t08a_tooltip_clamping` (`10/10`), `test_stab_w2_02_t08a_geometry_win64` (`8/8`), `test_v15_s04_layout_drawer_controls` (`8/8`), `test_s8b4_ui_polishing` (`8/8`), `test_s9c_workspace_safety` (`4/4`), `test_phase3_performance_config` (`6/6`), `test_p3_s02_hygiene` (`5/5`), `test_v15_s01_stability_remediation` (`11/11`), `test_v15_s08_release_gate_stress` (`8/8`), `test_v15_s11e_polish_splash_menu_tooltips` (`9/9`).
  - `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed via `tools/generate_symbol_index.py` in the N-4 follow-up commit.
