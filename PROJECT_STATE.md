# Misora — Project State

**Snapshot:** v1.4.15.31 (refactor/mod-12-ui-mixins-mtl-drawer, based on main@26f9edcd309384e3247882938b7319d4bc5478fa) · 2026-12-04 MOD-12 MtlDrawerMixin extraction.
**Version authority:** root __init__.py. Latest public release: 1.4.15; internal stabilization candidate: 1.4.15.31.
**Release:** v1.5.0 campaign CANCELLED; NOT RELEASED; promotion NOT AUTHORIZED.

## Current engineering state
- Stabilization Wave 0 and Wave 1: complete.
- Stabilization Wave 2: T-03, T-08a, and T-15 remain QA-verified; T-08b remains active pending the separate ribbon redesign. T-16 remains NOT-FOUND / NEEDS-REPRO; T-17..T-22 remain logged.
- DEF-10 modular decomposition remains active under DEC-23 using behavior-preserving Strangler Fig PRs. MOD-01..MOD-12 (v1.4.15.20..v1.4.15.31) separate UI foundations, widgets, dialogs, panels, drawers, autocomplete, All Script presentation, and shell integration from the monolith. Feature Freeze remains active; no new features or UI redesigns are in scope.

## Verification snapshot
- Discovered: `708` test cases (`703 + 5` in `tests/test_mod_12_ui_mixins_mtl_drawer_extract.py`); this is not a pass count.
- The historical broad test run was limited by the Windows GDI bitmap allocation ceiling; rerun the target Windows 11 / Python 3.12 gate before treating the snapshot as verified.
- Read AGENTS.md and the Context Router; load only the relevant topic ledger.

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
