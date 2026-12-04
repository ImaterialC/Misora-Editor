# Misora — Current Project State

**Snapshot:** 2026-12-04 · `main@586e77ab4c27823f79f2208566128ad644483f4d` · internal code `1.4.15.32`.
**Version authority:** root `__init__.py`. Latest public release: `1.4.15`. Internal `1.4.15.32` is not a public release. `v1.5.0` is CANCELLED / NOT RELEASED / promotion not authorized.

## Current architecture
- The 13-slice `DEF-10` UI decomposition is COMPLETE: MOD-01 through MOD-13 are merged into `main` (PRs #5–#17).
- UI foundations, widgets, dialogs, and eight `MisoraApp` mixins now live under `ui/`. `MisoraApp` remains the single Tk root and application host; its remaining editing/model/persistence kernels and lifecycle stay in `misora.py`.
- Current module responsibilities and compatibility boundaries: [Architecture Map](docs/architecture/ARCHITECTURE.md).

## Verification snapshot
- MOD-13 Windows 11 / Python 3.12.10 targeted gate: **196/196 PASS**, 30 suites, 0 skip / 0 fail / 0 error.
- Test discovery reported **713 cases**; this is not a claim that all 713 passed in one full-suite run.
- Run the target Windows gate again before relying on it for a later code baseline. See [Milestones](docs/project/MILESTONES.md) and [Test Debt](docs/project/TEST_DEBT.md).

## Active work state
- Feature Freeze remains active. A backlog entry is not implementation approval.
- Active defects: [BUGS.md](docs/project/BUGS.md) — T-08b is confirmed but only partially QA-passed; T-16 remains reported / needs reproduction.
- Feature proposals and deferred requests: [FEATURES.md](docs/project/FEATURES.md).
- Pending manual revalidation: [MANUAL_QA.md](docs/project/MANUAL_QA.md).
- Test/environment caveats: [TEST_DEBT.md](docs/project/TEST_DEBT.md).
- The completed DEF-10 extraction does not authorize further dead-code deletion, UI redesign, or unrelated feature work.

## How to start an AI task
Read `AGENTS.md` → this file → [Context Router](docs/ai/CONTEXT_ROUTER.md) → one relevant topic document → exact source and focused tests. Do not bulk-read the changelog or archives.
