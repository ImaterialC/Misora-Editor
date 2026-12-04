# Misora — Current Project State

**Snapshot:** 2026-12-05 · `BUGFIX-W1A` based on `main@0fcfbc3a87673a7fbdfe8d933c0240fcd7801992` · internal code `1.4.15.33` (PR pending).
**Version authority:** root `__init__.py`. Latest public release: `1.4.15`. Internal `1.4.15.33` is not a public release. `v1.5.0` is CANCELLED / NOT RELEASED / promotion not authorized.

## Current architecture
- The 13-slice `DEF-10` UI decomposition is COMPLETE: MOD-01 through MOD-13 are merged into `main` (PRs #5–#17).
- UI foundations, widgets, dialogs, and eight `MisoraApp` mixins now live under `ui/`. `MisoraApp` remains the single Tk root and application host; its remaining editing/model/persistence kernels and lifecycle stay in `misora.py`.
- Current module responsibilities and compatibility boundaries: [Architecture Map](docs/architecture/ARCHITECTURE.md).

## Verification snapshot
- BUGFIX-W1A Linux / Python 3.13.5: BOM-safe compile **5/5 PASS**; new headless core regressions **7/7 PASS**; selected pure-core legacy checks **13/13 PASS** (8 from `test_p3_s03_binary_v2`, 5 from `test_p3_s04_ast_mutations`).
- The new suite covers save-boundary/redo-safe Undo, normal typing coalescing, AST speaker-change box separation and multi-segment preservation, CP932 empty/ASCII cleanup and archive verification, and UTF-16-BE/LE archive EOL handling.
- Tk-dependent remainder of `test_p3_s03_binary_v2` / `test_p3_s04_ast_mutations`, plus `test_v15_s07_xuat_cleanup_archive` and `test_s8b3_encoding_detection`, were **NOT RUN**: the sandbox has no working X server (`DISPLAY=:0`, unavailable).
- Windows 11 / Python 3.12.10 verification and N-4 `docs/architecture/MISORA_SYMBOL_INDEX.md` regeneration are **NOT RUN / PENDING**. The Linux results do not replace the Windows gate.
- Historical MOD-13 Windows verification remains recorded in [Milestones](docs/project/MILESTONES.md) and [Test Debt](docs/project/TEST_DEBT.md); it is not verification of this patch.

## Active work state
- Feature Freeze remains active. A backlog entry is not implementation approval.
- Active defects: [BUGS.md](docs/project/BUGS.md) — T-08b is confirmed but only partially QA-passed; T-16 remains reported / needs reproduction.
- Feature proposals and deferred requests: [FEATURES.md](docs/project/FEATURES.md).
- Pending manual revalidation: [MANUAL_QA.md](docs/project/MANUAL_QA.md).
- Test/environment caveats: [TEST_DEBT.md](docs/project/TEST_DEBT.md).
- The completed DEF-10 extraction does not authorize further dead-code deletion, UI redesign, or unrelated feature work.

## How to start an AI task
Read `AGENTS.md` → this file → [Context Router](docs/ai/CONTEXT_ROUTER.md) → one relevant topic document → exact source and focused tests. Do not bulk-read the changelog or archives.
