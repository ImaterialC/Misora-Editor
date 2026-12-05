# Misora — Current Project State

**Snapshot:** 2026-12-05 · BUGFIX-W2B (`CON-08`, `CON-13`) · PR #22 (`fix/bugfix-w2b-mtl-concurrency-drawer`, based on `main` @ `0be257d6044645c155376663de2ddb4e6e606ed7`) · internal code `1.4.15.36`.
**Version authority:** root `__init__.py`. Latest public release remains `1.4.15`; internal `1.4.15.36` is not a public release. `v1.5.0` remains CANCELLED / NOT RELEASED / promotion not authorized.

## Current architecture
- The 13-slice `DEF-10` UI decomposition is COMPLETE: MOD-01 through MOD-13 are merged into `main` (PRs #5–#17).
- UI foundations, widgets, dialogs, and eight `MisoraApp` mixins live under `ui/`. `MisoraApp` remains the single Tk root and application host; editing/model/persistence kernels remain in `misora.py`.
- Module responsibilities and compatibility boundaries: [Architecture Map](docs/architecture/ARCHITECTURE.md).

## BUGFIX-W2B verification snapshot
- **Windows 11 / Python 3.12.10 (`py -3.12 -B -W error::SyntaxWarning`):**
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) & `ast.parse()` **PASS** across `core/mtl_engine.py`, `ui/mixins/mtl_drawer.py`, `misora.py`, `tests/test_bugfix_w2b_mtl_concurrency_drawer.py`, and `__init__.py`.
  - Discovery `countTestCases()`: **`752`** (`740 + 12`; discovery count is not a full-suite pass claim). Targeted 11-suite sequential gate: **`76/76 PASS`** (`0 SKIP / 0 FAIL / 0 ERROR`) — Sub-batch 1 (**`49/49 PASS`** across 6 suites including `test_bugfix_w2b_mtl_concurrency_drawer` `12/12`), Sub-batch 2 (**`27/27 PASS`** across 5 suites, confirming `test_02_security_dpapi_and_redaction` PASS on Windows).
  - Bytecode audit: `pre_pyc_count == post_pyc_count == 151` (`0` new `.pyc`). N-4 `docs/architecture/MISORA_SYMBOL_INDEX.md` regeneration pending Commit 1.
- Changed-file allowlist (pre-N-4): `__init__.py`, `CHANGELOG.md`, `PROJECT_STATE.md`, `core/mtl_engine.py`, `misora.py`, `tests/test_bugfix_w2b_mtl_concurrency_drawer.py`, and `ui/mixins/mtl_drawer.py`.

## Active work state
- Feature Freeze remains active. A backlog item is not implementation authorization.
- Active defects: [BUGS.md](docs/project/BUGS.md). Feature proposals and deferred requests: [FEATURES.md](docs/project/FEATURES.md).
- Pending manual revalidation: [MANUAL_QA.md](docs/project/MANUAL_QA.md). Test/environment caveats: [TEST_DEBT.md](docs/project/TEST_DEBT.md).
- The completed DEF-10 extraction does not authorize dead-code deletion, MRO changes, UI redesign, or unrelated feature work.

## How to start an AI task
Read `AGENTS.md` → this file → [Context Router](docs/ai/CONTEXT_ROUTER.md) → one relevant topic document → exact source and focused tests. Do not bulk-read the changelog or archives.
