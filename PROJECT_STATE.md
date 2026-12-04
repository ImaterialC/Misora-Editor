# Misora — Current Project State

**Snapshot:** 2026-12-05 · `BUGFIX-W1A` (`CON-06` + `CON-05`; `CON-04` retracted per `STAB-W1-03`) on `main@0fcfbc3a87673a7fbdfe8d933c0240fcd7801992` · internal code `1.4.15.33` (PR #19).
**Version authority:** root `__init__.py`. Latest public release: `1.4.15`. Internal `1.4.15.33` is not a public release. `v1.5.0` is CANCELLED / NOT RELEASED / promotion not authorized.

## Current architecture
- The 13-slice `DEF-10` UI decomposition is COMPLETE: MOD-01 through MOD-13 are merged into `main` (PRs #5–#17).
- UI foundations, widgets, dialogs, and eight `MisoraApp` mixins now live under `ui/`. `MisoraApp` remains the single Tk root and application host; its remaining editing/model/persistence kernels and lifecycle stay in `misora.py`.
- Current module responsibilities and compatibility boundaries: [Architecture Map](docs/architecture/ARCHITECTURE.md).

## Verification snapshot
- **BUGFIX-W1A Windows 11 / Python 3.12.10 targeted gate (`py -3.12 -B -W error::SyntaxWarning`):** **130/130 PASS** across 19 suites in 4 isolated sub-batches (`34/34`, `40/40`, `37/37`, `19/19`), `0` skip / `0` fail / `0` error; BOM-safe `compile()` **5/5 PASS**; `0` new `.pyc` (`151 == 151`).
- Scope covers save-boundary/redo-safe Undo (`CON-06`), CP932 empty/ASCII cleanup & archive verification (`CON-05`), and UTF-16-BE/LE archive EOL handling; `CON-04` was retracted (`core/story_ast.py` unchanged from `main@0fcfbc3a`) because `print -> print` same-speaker merges are intentional behavior protected via `DocumentRecordsDelta` under `STAB-W1-03`.
- Test discovery reported **718 cases** (`713 + 5` in `tests/test_bugfix_w1a_core_data_safety.py`); discovery is not a full-suite pass claim. N-4 `docs/architecture/MISORA_SYMBOL_INDEX.md` regeneration & `--check` will run immediately after Commit 1.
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
