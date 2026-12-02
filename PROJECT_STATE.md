# Misora — Project State (Layer 0 Dashboard)

**Last reconciled:** 2026-12-02 `STAB-W2-03` (`T-08b-1` / `MAP-043`, `MAP-045`, `MAP-046`) on `v1.4.15.17` (base HEAD `d2e8c9375c383fce777a739fb28ae67c1ffdcf5e; post-STAB-W2-03`)<br>
**Repository:** `ImaterialC/Misora-Editor` · **Branch:** `main`<br>
**Historical ENV-01 baseline:** `648cb52b0fccda5e46e26eecf90e3f1dbd719a75` (ENV-01 on S11e)<br>
**Current version:** `1.4.15.17` (internal stabilization; latest released `1.4.15`; root `__init__.py` is authoritative)

## 1. Release and roadmap authority

- **v1.5.0 release campaign: CANCELLED.** Release status: **NOT RELEASED**. Version promotion: **NOT AUTHORIZED**.
- Old S12 release audit: **PAUSED / SUPERSEDED**. Do not execute its historical plan as-is.
- Future S15 work proposal: **CANCELLED**. The completed historical milestone `S15 Select Box Both Views + Reserved Lock Slot, Collapsible Left Drawer, Empty State & Batched Multi-Open` (2026-11-25) remains **HISTORICAL-REFERENCE**.
- **DOCS-01** (`9fa26637`) reconciled T-02 QA, Option A roadmap, and `AGENTS.md` §7 (`50 -> 54`).
- **DOCS-02** (`8affb7c5`) is `HISTORICAL-REFERENCE` (docs-only reconciliation on `v1.4.15`, superseded as current state by `STAB-W0-01`).

## 2. Verification baseline (STAB-W2-03 on `v1.4.15.17` — Final Slice of Wave 2)

`638` discovered test methods (`countTestCases() == 638`, `+7` in `test_stab_w2_03_t08b1_narrow_reachability`, `1` shared mapped `MisoraApp` root): targeted 12-suite gate `88 PASS + 0 SKIP + 0 FAIL + 0 ERROR`; monolithic `unittest discover -s tests -v` cleared `592 PASS + 35 SKIP + 3 FAIL + 2 ERROR` (`TCL_ASYNC_DELETE=0`; hit Windows GDI `Fail to allocate bitmap` in trailing `test_v15_s11e_polish_splash_menu_tooltips`; standalone `test_v15_s11e` passed `9/9 OK` in `45.092s`). Wave 2 code-fixes are COMPLETE (`T-03`, `T-08a`, `T-08b-1` `CODE-FIXED / MANUAL-PENDING`; `MAP-045` audited/fixed; `MAP-046` disposition recorded).

| Result | Count |
|---|---:|
| Total discovered (`countTestCases()`) | `638` |
| Targeted 12-suite gate | `88 PASS + 0 SKIP + 0 FAIL + 0 ERROR` |
| Monolithic `discover -v` | `592 PASS + 35 SKIP + 3 FAIL + 2 ERROR` (`TCL_ASYNC_DELETE=0`; trailing `test_v15_s11e` `9/9 OK` standalone) |

**`638` is the total discovered count, not `638` passing tests.** Remaining debt: missing proprietary `storydata_1001005.unity3d` (`3 FAIL + 2 ERROR` in `test_s8b2_memory_guards` + `35 SKIP`).

### T-01, T-02, T-04 (`HISTORICAL-REFERENCE` — closed)

- **T-01 (`BUG-UI-EMPTY-STATE-01`):** `HISTORICAL-REFERENCE` (closed; TDD `11/11 PASS`, Windows QA `M-1..M-12 PASS` @ `33b6f7dc`, Project Lead).
- **T-02 (`u-08`):** `HISTORICAL-REFERENCE` (closed; TDD `8/8 PASS`, Windows QA `M-1..M-4 PASS` @ `3edf43e`, Project Lead). Separate scope from T-08a.
- **T-04 (`u-02`):** `HISTORICAL-REFERENCE` (closed; TDD `12/12 PASS` in `tests/test_t04_overflow_line4_numerator.py`, Windows QA `M-1..M-9 PASS` @ `02de57f`, Project Lead).

### Active confirmed items (`T-08a`, `T-08b`, `T-03`)

- **T-08a (`BUG-UI-TOOLTIP-CLIP-01`):** `ACTIVE`. ToolTip clamping is `QA-VERIFIED` (`10/10` TDD + Windows QA `M-1..M-6 PASS` @ `215bfe8`/`8488fe1`); main-window startup geometry, post-`deiconify()` clamping & Win64 `HMONITOR` (`MAP-042`, `MAP-044`) are `CODE-FIXED / MANUAL-PENDING` (`STAB-W2-02` `8/8 PASS`, targeted `73/73 OK`; awaits Windows QA `M-1..M-6`).
- **T-08b:** `ACTIVE` (`CONFIRMED` @ `3edf43e` + `ROOT-CAUSE: SOURCE-OBSERVED -> CODE-FIXED / MANUAL-PENDING (STAB-W2-03)` via `minsize(720, 620)` & critical-first `action_bar` pack order + truncating `lbl_status(width=1, anchor="w")`, `MAP-043`; automated `7/7 PASS`, targeted `88/88 OK`; awaits Windows snap-half QA `M-1..M-5`).
- **T-03 (`u-05`):** `ACTIVE` (`CONFIRMED` Windows 8 reproductions / 4 screenshots + `ROOT-CAUSE: SOURCE-OBSERVED -> CODE-FIXED / MANUAL-PENDING (STAB-W2-01)` in `_sync_as_active_highlight()` / `_layout_as_visible_cards()`; automated `7/7 PASS`, targeted `51/51 OK`; `_selected_boxes` hypothesis disproven; awaits Windows manual QA `M-1..M-6`).

Three non-fixture test-hygiene failures resolved in `STAB-W0-01` (`v1.4.15.1`): `test_phase3_performance_config.py::test_05`, `test_s9c_workspace_safety.py::test_04`, and `test_v15_s01_stability_remediation.py::test_probe_8_rebrand_and_derived_version`.

Fixture-related debt: `tests/test_s8b2_memory_guards.py::test_01..test_05` depend on missing `storydata_1001005.unity3d` (3 FAIL + 2 ERROR); 35 fixture-dependent skips are also recorded. Do not invent fixture outcomes or weaken tests.

## 3. Post-T-04 audit & issue posture

- **Consolidated Audit Map:** `ImaterialC/Misora-Reference/audit_post_t04/MASTER_AUDIT_MAP.md` (in Repo B `ImaterialC/Misora-Reference`, commit `63035967`, 25 immutable audit artifacts + 15-AI synthesis) logs **58 canonical entries** (`MAP-001..009` Wave 0 [9], `MAP-010..039`, `MAP-060..061`, `MAP-063..065` Wave 1 [35], `MAP-040..046` Wave 2 [7], `MAP-050..056` Wave 3 [7]) plus **1 separate `CONTRACT-QUESTION` note `CQ-01`** (retired `MAP-062` slot), all mirrored in `docs/project/OPEN_ISSUES.md`.
- T-05..T-10 remain configuration/UX/UI proposals requiring triage or design sign-off; T-11..T-14 remain deferred/unscheduled.
- `Tcl_AsyncDelete` (`MAP-001` watch umbrella) distinguishes `MisoraApp`/Tk object-retention candidates (`MAP-007..009`) from independent dialog/worker teardown (`MAP-004`).
- `DEF-01` single-space sentinel (`" "`), `T-12` S11b2 Option A sync waiver (~2.899 s), `F-GPT-03` exit/close safety compliance, and Feature Freeze remain intact.

## 4. Layer 0 structure

Keep Layer 0 lean: this file plus `AGENTS.md` only. Route deeper questions through `docs/ai/CONTEXT_ROUTER.md`. Detailed issue evidence, decisions, migration proof, symbol navigation, and history belong in on-demand documents. Before replacement, copy old root docs as raw bytes and verify SHA-256 plus byte equality; never add a header/TOC or normalize archives.

Hard size caps: `AGENTS.md` <= 6 KiB (6144 bytes); `PROJECT_STATE.md` <= 15 KiB (15360 bytes). Preferred targets: AGENTS 3–5 KiB; Project State 8–10 KiB. Byte counts, not token estimates, are the acceptance measure.

## 5. Next planned work

**Wave 1 COMPLETE (`STAB-W1-01`..`STAB-W1-11`). Wave 2 code-fixes COMPLETE (`STAB-W2-01`..`STAB-W2-03`: `T-03`, `T-08a`, `T-08b-1` `CODE-FIXED / MANUAL-PENDING`, `MAP-045` resolved, `MAP-046` dispositioned). Next planned work: Wave 2 Windows Manual QA sign-off (`T-03`, `T-08a`, `T-08b`) & optional `Wave 3 / STAB-W3-01` verification-only (`MAP-050..056`, `DEC-20`) — NOT AUTHORIZED until explicit Project Lead charter & `Proceed`.** Any future execution requires an exact baseline, scope, evidence/repro, affected symbols/tests, acceptance criteria, rollback, and explicit Project Lead approval.
