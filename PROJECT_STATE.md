# Misora — Current Project State

**Snapshot:** 2026-12-10 · `main` @ `a689827e1d9c7740590b6d412b057cebff86ac95` · internal code `1.4.15.38`.
**Version authority:** root `__init__.py`. Latest public release remains `1.4.15`; internal `1.4.15.38` is not a public release. `v1.5.0` remains `CANCELLED / NOT RELEASED / promotion not authorized` (DEC-01A).

## Current architecture
- The 13-slice `DEF-10` UI decomposition (MOD-01..MOD-13) is complete. Package A UI/UX slices are merged through `PA-04`: `PA-01` (PR #30), `PA-02a` (PR #32), `PA-02b` (PR #33, Issue #31 closed), `PA-03` (PR #36, Issue #35 closed), and `PA-04` (PR #39 @ `a689827e`, Issue #38 closed, tagged `EXPERIMENTAL` pending live *Princess Connect! Re:Dive* client verification).
- PA-01 delivered the six-item menu, four-row editor and adaptive snap rails; PA-02a added Raw Text Tier 1, the pre-Tk boot guard and four-tab Bottom Dock; PA-02b added adaptive Dual View, centralized Options & Settings, ToolTip teardown and the P0 `_widget_owners` guard; PA-03 focused the Right Drawer on translation (`MTL | AI Prompt | NGUI Glossary`, default `"mtl"`), added 6-slot AI Prompt presets (`★ 0` / `1..5`), fail-closed Quick Launch with 10 additive brand icons under `assets/icons/pa03/{light,dark}/`, 5-category `OptionsSettingsModal`, and retired PA-02b's temporary `"customize"` shim; PA-04 added menu-only `Edit -> Insert Continuation Box (Experimental)...` (`core/continuation_box.py`, `ui/dialogs/continuation_warning.py`, atomic `DocumentRecordsDelta` Undo/Redo, ADV hazard scanning, fail-closed snapshot & `DEC-19` provenance), a companion `right_rail` wide-visibility symmetry fix, and root-cause tempering fixes across AST, undo, snapshot, and Dual View.
- `MisoraApp` remains the single `tk.Tk()` root. Its nine-mixin composition includes `BottomDockMixin`; model, AST, undo and persistence kernels remain in their established owners.
- Current additions: `core/raw_text_snapshot.py`, `core/boot_guard.py`, `core/ai_prompt_presets.py`, `core/continuation_box.py`, `ui/pa01_layout.py`, `ui/dual_view.py`, `ui/ai_prompt_panel.py`, `ui/mixins/bottom_dock.py`, `ui/dialogs/debug_console.py`, `ui/dialogs/options_modal.py`, and `ui/dialogs/continuation_warning.py`. See [Architecture Map](docs/architecture/ARCHITECTURE.md) and [Technical Spec](docs/specs/TECHNICAL_SPEC.md).

## Latest hosted verification snapshot
- **GitHub Actions run #48475012933** for PR #39: `ci-headless.yml`, Python 3.12, exactly **33 headless suites / 256 tests**.
- **Ubuntu and Windows:** `256/256 PASS` on each runner; BOM-safe compile and repository hygiene passed; N-4 symbol-index parity `CHECK PASS`; pre-/post-run bytecode checks found **0 .pyc** files.
- Hosted headless CI is not a Windows Tk/DPI GUI suite and does not include proprietary `storydata_1001005.unity3d` fixture-dependent tests. Issue #38 closure (`#7575659695`) records PA-04 and `right_rail` Windows 11 live-Tk/DPI QA separately; live *Princess Connect! Re:Dive* client verification on a patched `.unity3d` bundle is deferred to [MANUAL_QA.md](docs/project/MANUAL_QA.md).

## Active work state
- **Feature Freeze remains active** for `PA-05..PA-06`. **Issue #40** (`PA-05` charter & pre-audit: 3-category `XUAT Cache` provenance, Tier-2 `BackUp Translation` data contract, and offline translator plugins) is in Stage 1 pre-audit only; implementation requires an approved contract and explicit Project Lead GO.
- `PA-04` remains explicitly tagged **`EXPERIMENTAL`** pending live *Princess Connect! Re:Dive* client verification in [MANUAL_QA.md](docs/project/MANUAL_QA.md).
- T-08b remains **ACTIVE** pending formal M-1/M-2 sign-off despite the shipped PA-01/PA-02b responsive fixes; T-16 remains **ACTIVE — REPRO NEEDED**. See [BUGS.md](docs/project/BUGS.md) and [MANUAL_QA.md](docs/project/MANUAL_QA.md).
- Active defects: [BUGS.md](docs/project/BUGS.md). Feature proposals and deferred requests: [FEATURES.md](docs/project/FEATURES.md).
- Pending manual revalidation: [MANUAL_QA.md](docs/project/MANUAL_QA.md). Test/environment caveats: [TEST_DEBT.md](docs/project/TEST_DEBT.md).
- Completed engineering history: [MILESTONES.md](docs/project/MILESTONES.md). Documentation-only commits do not increment the internal code version (DEC-16).

## How to start an AI task
Read `AGENTS.md` → this file → [Context Router](docs/ai/CONTEXT_ROUTER.md) → one relevant topic document → exact source and focused tests. Do not bulk-read the changelog or archives.
