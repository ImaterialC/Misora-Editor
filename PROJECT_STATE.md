# Misora — Project State

**Snapshot:** v1.4.15.32 (refactor/mod-13-ui-mixins-search-replace, based on main@6361dd42e4b7bb0b8a00b2d08f83decbd769c0a8) · 2026-12-04 MOD-13 SearchReplaceMixin extraction.
**Version authority:** root __init__.py. Latest public release: 1.4.15; internal stabilization candidate: 1.4.15.32.
**Release:** v1.5.0 campaign CANCELLED; NOT RELEASED; promotion NOT AUTHORIZED.

## Current engineering state
- Stabilization Wave 0 and Wave 1: complete.
- Stabilization Wave 2: T-03, T-08a, and T-15 remain QA-verified; T-08b remains active pending the separate ribbon redesign. T-16 remains NOT-FOUND / NEEDS-REPRO; T-17..T-22 remain logged.
- DEF-10 modular decomposition remains active under DEC-23 using behavior-preserving Strangler Fig PRs. MOD-01..MOD-13 (v1.4.15.20..v1.4.15.32) separate UI foundations, widgets, dialogs, panels, drawers, autocomplete, All Script presentation, shell integration, MTL Drawer, and Search/Find-Replace from the monolith. Feature Freeze remains active; no new features or UI redesigns are in scope.

## Verification snapshot
- Discovered: `713` test cases (`708 + 5` in `tests/test_mod_13_ui_mixins_search_replace_extract.py`); this is not a pass count.
- The historical broad test run was limited by the Windows GDI bitmap allocation ceiling; rerun the target Windows 11 / Python 3.12 gate before treating the snapshot as verified.
- Read AGENTS.md and the Context Router; load only the relevant topic ledger.

## MOD-13 verification status
- Extracted exactly 20 Search & Find/Replace scope, UI visibility, background search, queue polling, results rendering/navigation, and compiled replacement-transform methods into SearchReplaceMixin. MisoraApp keeps the dialogue highlighter, closed-file confirmation, all AST/Undo/Disk-mutating Replace kernels, compatibility facade imports/helpers, Tk variable registry, and teardown.
- Scope is exactly seven files: __init__.py, ui/mixins/__init__.py, new ui/mixins/search_replace.py, misora.py, new tests/test_mod_13_ui_mixins_search_replace_extract.py, PROJECT_STATE.md, and CHANGELOG.md. No existing tests or forbidden paths are changed.
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`): `196/196 PASS` across 30 suites (`66/66` + `31/31` + `35/35` + `29/29` + `35/35`; `0 SKIP / 0 FAIL / 0 ERROR`), `713` discovered tests, BOM-safe `compile()` + AST/`symtable` pass, `pre_pyc_count=145`, `post_pyc_count=151` (`+6` `.pyc` written by `test_p3_s02_hygiene` internal `sys.executable` subprocess without `-B`). N-4 `docs/architecture/MISORA_SYMBOL_INDEX.md` regenerated and `--check`ed via `tools/generate_symbol_index.py` (`CHECK PASS`).
- Latest public release remains 1.4.15; internal stabilization is 1.4.15.32. v1.5.0 remains CANCELLED / NOT RELEASED; MOD-13 is not a public release.

## MOD-12 verification status
- Exact scope: eight files — __init__.py, ui/mixins/__init__.py, new ui/mixins/mtl_drawer.py, misora.py, new tests/test_mod_12_ui_mixins_mtl_drawer_extract.py, the authorized MOD-08 assertion update, PROJECT_STATE.md, and CHANGELOG.md.
- Extracted 26 docked MTL Drawer presentation/cache/scratchpad/UI-thread queue-polling methods plus four class constants into MtlDrawerMixin. MisoraApp places the mixin immediately before tk.Tk.
- AST/undo mutation, worker-pool, F8 single-box, modal-launcher/kernel methods remain in misora.py. Legacy facade imports, _ORIG_TRANSLATE_ASYNC, _get_box_uid, _hash_mtl_source, _TK_VAR_ATTRS, and teardown remain host-owned.
- Gatekeeper Stage-2b test-stub fix in `tests/test_mod_12_ui_mixins_mtl_drawer_extract.py`: supplied `_MTL_GLOBE_URLS=MtlDrawerMixin._MTL_GLOBE_URLS` on `globe_app` in `test_03`.
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`): `212/212 PASS` across 32 suites (`61/61` + `30/30` + `44/44` + `46/46` + `31/31`; `0 SKIP / 0 FAIL / 0 ERROR`), `708` discovered tests, BOM-safe `compile()` + AST/`symtable` pass, `0` new `.pyc` (`145 == 145`). N-4 `docs/architecture/MISORA_SYMBOL_INDEX.md` regenerated and `--check`ed via `tools/generate_symbol_index.py` (`CHECK PASS`).
- Hash fallback parity follows the pinned baseline and existing MTL dialog helper: surrounding whitespace is stripped before SHA-256.

## MOD-11 verification status
- ShellIntegrationMixin extraction completed at v1.4.15.30; seven-file scope and excluded document/teardown methods remain recorded in CHANGELOG.md.
- Recorded Windows 11 / Python 3.12.10 targeted gate: 175/175 PASS across 26 suites; baseline discovery reported 703 tests. MOD-11 is internal only; public 1.4.15 unchanged.

## MOD-10 verification status
- AllScriptViewMixin extraction completed at v1.4.15.29; 55 methods and two card widgets moved, while transactional editing, _get_box_uid, and teardown stayed in misora.py.
- Recorded Windows 11 / Python 3.12.10 targeted gate: 169/169 PASS; N-4 regeneration and --check were recorded as CHECK PASS.

## MOD-09 verification status
- SpeakerAutocompleteMixin extraction completed at v1.4.15.28; 21 methods moved, with speaker assignment and teardown retained in misora.py.
- Recorded Windows 11 / Python 3.12.10 targeted gate: 179/179 PASS; N-4 regeneration and --check were recorded in the follow-up.

## MOD-01..08 verification history (compact)
- MOD-01 (v1.4.15.20): UI foundation extraction; recorded compile/test gate remains in CHANGELOG.md.
- MOD-02 (v1.4.15.21): widget extraction; recorded compile/test gate remains in CHANGELOG.md.
- MOD-03 (v1.4.15.22): common-dialog extraction; recorded compile/test gate remains in CHANGELOG.md.
- MOD-04 (v1.4.15.23): MTL dialog extraction; recorded targeted gate 90/90 PASS.
- MOD-05 (v1.4.15.24): XUAT dialog extraction; recorded targeted gate 104/104 PASS.
- MOD-06 (v1.4.15.25): ChromeMixin extraction; recorded targeted gate 169/169 PASS.
- MOD-07 (v1.4.15.26): PanelsMixin extraction; recorded targeted gate 187/187 PASS.
- MOD-08 (v1.4.15.27): SideDrawerMixin extraction; recorded targeted gate 149/149 PASS.
