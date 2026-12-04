# Misora — Project State

**Snapshot:** `v1.4.15.30` (`refactor/mod-11-ui-mixins-shell-integration`, based on `main@11260c5b0c39f01f3c83643830b41f9600b57c08`) · 2026-12-04 `MOD-11` ShellIntegrationMixin extraction.
**Version authority:** root `__init__.py`. Latest public release: `1.4.15`; internal stabilization: `1.4.15.30`.
**Release:** `v1.5.0` campaign `CANCELLED`; `NOT RELEASED`; promotion `NOT AUTHORIZED`.

## Current engineering state
- Stabilization Wave 0 and Wave 1: complete.
- Stabilization Wave 2 (`STAB-W2-01..04b`):
  - `T-03` (`MAP-040/041`) and `T-08a` (`MAP-042/044`): `QA-VERIFIED / CLOSED` on Windows 11 (`v1.4.15.17` @ `84da761c`, 2 monitors, 100% & 125% DPI; archived in [ISSUE_HISTORY.md](docs/archive/ISSUE_HISTORY.md)).
  - `T-15` (`STAB-W2-04` `v1.4.15.18` + `STAB-W2-04b` `v1.4.15.19`): `QA-VERIFIED / CLOSED` on Windows 11 (`M-1`, `M-2`, `M-3`, `M-5` `PASS` on `v1.4.15.18` @ `b9d716c1`; `M-4a/M-4b` `PASS` on `v1.4.15.19` @ `568bdb6f`; archived in [ISSUE_HISTORY.md](docs/archive/ISSUE_HISTORY.md)).
  - `T-08b` (`MAP-043`): remains `ACTIVE` (`M-3..M-5 PASS`; `M-1/M-2 NOT PASS`, tied to post-freeze `T-08` ribbon redesign). `MAP-045` resolved; `MAP-046` dispositioned.
- `T-16` remains `NOT-FOUND` (`NEEDS-REPRO` awaiting screenshot/log); prioritized UX/terminology proposals `T-17..T-22` remain logged in [ISSUES.md](docs/project/ISSUES.md).
- **`DEF-10` modular decomposition:** active under `DEC-23` using behavior-preserving Strangler Fig PRs. `MOD-01`..`MOD-11` (`v1.4.15.20`..`.30`) extract UI foundations, widgets, common dialogs, MTL dialogs, XUAT dialogs, application chrome, panel/ribbon presentation, the Side Drawer, Speaker Jump / Speaker Autocomplete, All Script / Continuous View presentation, and OS/shell integration into `ui/` with legacy `misora.py` facade exports; `T-08` ribbon redesign remains separate.
- Feature Freeze remains active; Wave 3 (`MAP-050..056`, `STAB-EXTRA-03`) remains verification-only under `DEC-20`.

## Verification snapshot (STAB-W2-04b)
- Discovered: `647` test cases (`+2` in `tests/test_stab_w2_04_t15_cross_file_clipboard_meta.py`, `9/9 OK`); this is not a pass count.
- `STAB-W2-04b` targeted 8-suite gate: `72` tests run (`51 PASS / 21 SKIP / 0 FAIL / 0 ERROR`; `9/9 OK` in `test_stab_w2_04_t15_cross_file_clipboard_meta`; `63` run `OK (skipped=21)` in sub-batch 2; skips solely missing proprietary `storydata_1001005.unity3d`).
- Monolithic `unittest discover -s tests -v`: `TCL_ASYNC_DELETE=0`, `0` single-line `FAIL`/`ERROR` matches before Windows GDI bitmap allocation ceiling (`Fail to allocate bitmap`, exit `2147483651`) in trailing `test_v15_s11e_polish_splash_menu_tooltips`; standalone `test_v15_s11e`: `9/9 PASS` (`OK` in `27.694s`).
- Re-run on the target Windows/Python 3.12 environment before treating this snapshot as current.

## Context loading
Read [AGENTS.md](AGENTS.md) and [Context Router](docs/ai/CONTEXT_ROUTER.md). Load only the one topic ledger selected by the router; do not bulk-load project history.

## MOD-11 verification status
- Scope is exactly seven files: `__init__.py`, `ui/mixins/__init__.py`, new `ui/mixins/shell_integration.py`, `misora.py`, new `tests/test_mod_11_ui_mixins_shell_integration_extract.py`, `PROJECT_STATE.md`, and `CHANGELOG.md`. Existing tests and all forbidden paths remain untouched.
- Extracted exactly 27 OS/shell integration methods into `ShellIntegrationMixin` (`ui/mixins/shell_integration.py`); `MisoraApp` inherits `(ChromeMixin, PanelsMixin, SideDrawerMixin, SpeakerAutocompleteMixin, AllScriptViewMixin, ShellIntegrationMixin, tk.Tk)`. Force-open, `_process_opened_folder`, debug-log-clear, `on_about`/`on_support_me`, clipboard, document, and teardown methods remain in `misora.py`; `_sync_external_editor_menu` lives in `ChromeMixin` (extracted in `MOD-06` as a menu `postcommand`) and was not called by `on_clear_external_editor` in baseline.
- Gatekeeper 1-line seam fix in `ui/mixins/shell_integration.py`: updated `_handle_dropped_paths` (`regular_files` comprehension) to use `_legacy_workspace_ext` alongside `misora_files`. All 5 dialog-local Tk variables retain `master=dlg`. Added five headless MOD-11 regression tests (`5/5 PASS`; no `tk.Tk()` created).
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`): `175/175 PASS` across 26 suites (`56/56` + `33/33` + `47/47` + `39/39`; `0 SKIP / 0 FAIL / 0 ERROR`), `703` discovered tests, BOM-safe `compile()` + AST/`symtable` pass, `0` new `.pyc` (`145 == 145`). N-4 `docs/architecture/MISORA_SYMBOL_INDEX.md` regeneration & `--check` will run immediately after Commit 1 (clean indexed Python tree). Full suite breakdown remains in `CHANGELOG.md`.
- Latest public release remains `1.4.15`; internal stabilization is `1.4.15.30`. `v1.5.0` remains `CANCELLED / NOT RELEASED`; MOD-11 is not a public release.

## MOD-10 verification status
- Scope is exactly seven files: `__init__.py`, `ui/mixins/__init__.py`, new `ui/mixins/all_script_view.py`, `misora.py`, new `tests/test_mod_10_ui_mixins_all_script_view_extract.py`, `PROJECT_STATE.md`, and `CHANGELOG.md`. Existing tests and all forbidden paths remain untouched.
- Extracted exactly 55 All Script / Continuous View / multi-box selection presentation methods into `AllScriptViewMixin`; moved `_AllScriptPoolCard` and `_AllScriptBox0Card` as widget classes and retained their `misora.py` exports by object identity. `_highlight_dialogue_matches`, gutter/pixel-ruler methods, transactional edit paths, `_get_box_uid`, `_TK_VAR_ATTRS`, and teardown remain in `misora.py`.
- Routed the specified legacy card classes, contrast helper, NGUI tag pattern, and box UID helper through call-time `ui.legacy_seam` lookups. Added five headless MOD-10 regression tests (`5/5 PASS`; no `tk.Tk()` created).
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`): `169/169 PASS` across 25 suites (`51/51` + `37/37` + `35/35` + `46/46`; `0 SKIP / 0 FAIL / 0 ERROR`), `698` discovered tests, BOM-safe `compile()` + AST/`symtable` pass, `0` new `.pyc` (`145 == 145`); N-4 symbol index regenerated and `--check`ed via `tools/generate_symbol_index.py` (`CHECK PASS`). Full suite breakdown remains in `CHANGELOG.md`.
- Latest public release remains `1.4.15`; internal stabilization is `1.4.15.29`. `v1.5.0` remains CANCELLED / NOT RELEASED; MOD-10 is not a public release.

## MOD-09 verification status
- Scope is exactly seven files: __init__.py, ui/mixins/__init__.py, new ui/mixins/speaker_autocomplete.py, misora.py, new tests/test_mod_09_ui_mixins_speaker_autocomplete_extract.py, PROJECT_STATE.md, and CHANGELOG.md. Existing tests and every forbidden path remain untouched.
- Extracted exactly 21 Speaker Jump and Speaker Autocomplete Popup methods into SpeakerAutocompleteMixin; MisoraApp inherits (ChromeMixin, PanelsMixin, SideDrawerMixin, SpeakerAutocompleteMixin, tk.Tk). _get_monitor_work_area, speaker-assignment/attribute helpers, transactional speaker editing, pin/root methods, _TK_VAR_ATTRS, and teardown remain in misora.py.
- Preserved call-time best_contrast_fg legacy resolution, popup/listbox bindings, _speaker_focus_out_after_id, deferred after_idle(self._restore_speaker_entry_focus), and _destroyed guards. The mixin creates no Tk variables.
- Added five headless MOD-09 regression tests; no tk.Tk() instance is created.
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`): `179/179 PASS` across 24 suites (`46/46` + `44/44` + `56/56` + `33/33`; `0 SKIP / 0 FAIL / 0 ERROR`), `693` discovered tests, BOM-safe `compile()` + AST/`symtable` pass, `0` new `.pyc` (`145 == 145`); N-4 symbol index regenerated and `--check`ed via `tools/generate_symbol_index.py` in the follow-up commit. Full suite breakdown remains in `CHANGELOG.md`.
- Latest public release remains 1.4.15; internal stabilization is 1.4.15.28. v1.5.0 remains CANCELLED / NOT RELEASED; MOD-09 is not a public release.

## MOD-08 verification status
- Scope is the seven allowlisted files: `__init__.py`, `ui/mixins/__init__.py`, `ui/mixins/side_drawer.py`, `misora.py`, `tests/test_mod_08_ui_mixins_side_drawer_extract.py`, `PROJECT_STATE.md`, and `CHANGELOG.md`; no other paths are in scope.
- Extracted 22 Side Drawer methods and `NGUI_GLOSSARY_ITEMS` into `SideDrawerMixin`; `MisoraApp` inherits `(ChromeMixin, PanelsMixin, SideDrawerMixin, tk.Tk)` and re-exports the glossary object by identity. Theme/font kernel methods, `_insert_text_wrapper`, MTL drawer construction/handlers, `_TK_VAR_ATTRS`, and teardown remain in `misora.py`.
- Gatekeeper Stage-2b fix in `tests/test_mod_08_ui_mixins_side_drawer_extract.py`: updated `test_04_tk_vars_master_and_teardown_parity` to accept `_theme_hex_vars` cleanup either directly or via `_teardown_app_resources`'s dynamic container loop.
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`): `149/149 PASS` across 22 suites + 2 UI integration methods (`41/41` + `44/44` + `27/27` + `35/35` + `2/2`; `0 SKIP / 0 FAIL / 0 ERROR`), `688` discovered tests, BOM-safe `compile()` + AST/`symtable` pass, `0` new `.pyc` (`145 == 145`); N-4 symbol index regenerated and `--check`ed in the follow-up commit. Full suite breakdown remains in `CHANGELOG.md`.
- Latest public release remains `1.4.15`; internal stabilization is `1.4.15.27`. `v1.5.0` remains `CANCELLED / NOT RELEASED`; MOD-08 is not a public release.

## MOD-07 verification status
- Scope is exactly the nine allowlisted files: `__init__.py`, `ui/mixins/__init__.py`, new `ui/mixins/panels.py`, `misora.py`, new `tests/test_mod_07_ui_mixins_panels_extract.py`, the authorized MOD-06 MRO assertion update, the authorized S11e icon-source scan update, `PROJECT_STATE.md`, and `CHANGELOG.md`. All other paths remain untouched.
- Extracted exactly 13 panel/ribbon/dock presentation methods into `PanelsMixin`; `MisoraApp` now inherits `(ChromeMixin, PanelsMixin, tk.Tk)`. `apply_ngui_wrapper`, shortcut helpers, preview restore helpers, size dropdown handling, dock tab switching, teardown state, and kernel/editor methods remain in `misora.py`.
- Legacy values and callables are resolved dynamically inside the three consuming method bodies through `ui.legacy_seam`; compatibility facade exports in `misora.py` remain intact.
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`): `187/187 PASS` across 27 suites (`36/36` + `44/44` + `23/23` + `42/42` + `42/42`; `0 SKIP / 0 FAIL / 0 ERROR`), `683` discovered tests, BOM-safe `compile()` + AST/`symtable` clean, `0` new `.pyc` (`139 == 139`); N-4 symbol index regenerated and `--check`ed in the follow-up commit. Full suite breakdown remains in `CHANGELOG.md`.

## MOD-06 verification status
- Scope is exactly the eight allowlisted files: `__init__.py`, `ui/legacy_seam.py`, `ui/mixins/__init__.py`, `ui/mixins/chrome.py`, `misora.py`, `tests/test_mod_06_ui_mixins_chrome_extract.py`, `PROJECT_STATE.md`, and `CHANGELOG.md`. Existing tests, `ui/geometry.py`, `ui/theme_utils.py`, `ui/widgets.py`, `ui/dialogs/**`, `core/**`, `assets/**`, `tools/**`, `AGENTS.md`, and `docs/architecture/MISORA_SYMBOL_INDEX.md` are not changed.
- Extracted `ChromeMixin` and `_ReplaceRowProxy` into `ui/mixins/chrome.py`; added non-caching legacy symbol lookup in `ui/legacy_seam.py`; retained `misora.py` compatibility exports and `MisoraApp(ChromeMixin, tk.Tk)`.
- Gatekeeper Stage-2 fixes: moved `_legacy_best_contrast_fg` from `ChromeMixin._display_toast`'s parameter list into its method body (`ui/mixins/chrome.py`), and updated `test_04_tk_vars_master_and_teardown_parity` to inspect `ast.Constant` timer-ID string tuples in `_teardown_app_resources` (`tests/test_mod_06_ui_mixins_chrome_extract.py`).
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`): `169/169 PASS` across 22 suites (`31/31` + `43/43` + `42/42` + `53/53`), `678` discovered tests, BOM-safe `compile()` clean, `0` new `.pyc` (`139 == 139`); N-4 symbol index regenerated and `--check`ed in the follow-up commit. Full suite breakdown remains in `CHANGELOG.md`.

## MOD-05 verification status
- Scope: `__init__.py`, `ui/dialogs/xuat.py`, `ui/dialogs/__init__.py`, `misora.py`, `tests/test_mod_05_ui_dialogs_xuat_extract.py`, `PROJECT_STATE.md`, and `CHANGELOG.md`; snapshot dataclasses moved with their sole consuming cleanup dialog. Unrelated tests and modules remain untouched.
- Gatekeeper Stage-2 fixes in `ui/dialogs/xuat.py`: restored `def _on_execute_cleanup`, added `Box`/`XuatLookupResult` type annotation imports, and fixed `wrap_text` import path (`core.word_wrap`).
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`): `104/104 PASS` across 15 suites (`26/26` + `32/32` + `46/46`), `673` discovered tests, BOM-safe `compile()` clean, `0` new `.pyc` (`131 == 131`); N-4 symbol index regenerated and `--check`ed in the follow-up commit. Full suite breakdown remains in `CHANGELOG.md`.

## MOD-04 verification status
- Scope is limited to the MOD-04 MTL dialog extraction and its two narrow legacy test-source loader adjustments; unrelated tests and production modules were left untouched.
- Windows 11 / Python 3.12.10 targeted gate: 90/90 PASS across 14 suites; 668 discovered tests; BOM-safe compilation passed; N-4 symbol index was regenerated in the follow-up commit. Full historical details remain in `CHANGELOG.md`.

## MOD-01..03 verification history (compact)
- MOD-01 through MOD-03 completed their recorded Windows 11 / Python 3.12.10 targeted compile and test gates; per-release scope, results, and N-4 histories remain in `CHANGELOG.md`.
