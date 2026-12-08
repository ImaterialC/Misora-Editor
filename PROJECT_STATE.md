# Misora — Current Project State

**Snapshot:** 2026-12-08 · `main` @ `39cb2bbe1275cc198f7200b423af23127ced5e2c` · internal code `1.4.15.38`.
**Version authority:** root `__init__.py`. Latest public release remains `1.4.15`; internal `1.4.15.38` is not a public release. `v1.5.0` remains `CANCELLED / NOT RELEASED / promotion not authorized` (DEC-01A).

## Current architecture
- The 13-slice `DEF-10` UI decomposition (MOD-01..MOD-13) is complete. Package A UI/UX slices are also merged: `PA-01` (PR #30), `PA-02a` (PR #32), and `PA-02b` (PR #33). PA-02's Issue #31 is closed as completed; PA-02b includes the P0 `_widget_owners` data-safety guard.
- PA-01 delivered the six-item menu, four-row editor and adaptive snap rails; PA-02a added Raw Text Tier 1, the pre-Tk boot guard and four-tab Bottom Dock; PA-02b added adaptive Dual View, centralized Options & Settings and ToolTip teardown. The Right-Drawer Customize tab is retired; a thin legacy `"customize"` redirect shim remains through PA-03.
- `MisoraApp` remains the single `tk.Tk()` root. Its nine-mixin composition includes `BottomDockMixin`; model, AST, undo and persistence kernels remain in their established owners.
- Current additions: `core/raw_text_snapshot.py`, `core/boot_guard.py`, `ui/pa01_layout.py`, `ui/dual_view.py`, `ui/mixins/bottom_dock.py`, `ui/dialogs/debug_console.py`, and `ui/dialogs/options_modal.py`. See [Architecture Map](docs/architecture/ARCHITECTURE.md) and [Technical Spec](docs/specs/TECHNICAL_SPEC.md).

## Latest hosted verification snapshot
- **GitHub Actions run #48041403912** for PR #33: `ci-headless.yml`, Python 3.12, exactly **31 headless suites / 236 tests**.
- **Ubuntu and Windows:** `236/236 PASS` on each runner; BOM-safe compile and repository hygiene passed; N-4 symbol-index parity `CHECK PASS`; pre-/post-run bytecode checks found **0 .pyc** files.
- Hosted headless CI is not a Windows Tk/DPI GUI suite and does not include proprietary `storydata_1001005.unity3d` fixture-dependent tests. Issue #31's closure records PA-02a/b Windows 11 live-Tk/DPI QA sign-off separately.

## Active work state
- **Feature Freeze remains active** for `PA-03..PA-06`. The next planned candidate is `PA-03` charter & pre-audit only; it is not authorized for implementation. Each future slice requires a separate charter and explicit Project Lead GO.
- T-08b remains **ACTIVE** pending formal M-1/M-2 sign-off despite the shipped PA-01/PA-02b responsive fixes; T-16 remains **ACTIVE — REPRO NEEDED**. See [BUGS.md](docs/project/BUGS.md) and [MANUAL_QA.md](docs/project/MANUAL_QA.md).
- Active defects: [BUGS.md](docs/project/BUGS.md). Feature proposals and deferred requests: [FEATURES.md](docs/project/FEATURES.md).
- Pending manual revalidation: [MANUAL_QA.md](docs/project/MANUAL_QA.md). Test/environment caveats: [TEST_DEBT.md](docs/project/TEST_DEBT.md).
- Completed engineering history: [MILESTONES.md](docs/project/MILESTONES.md). Documentation-only commits do not increment the internal code version (DEC-16).

## How to start an AI task
Read `AGENTS.md` → this file → [Context Router](docs/ai/CONTEXT_ROUTER.md) → one relevant topic document → exact source and focused tests. Do not bulk-read the changelog or archives.
