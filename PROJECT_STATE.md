# Misora — Current Project State

**Snapshot:** 2026-12-05 · BUGFIX-W2A (`CON-07`, `CON-09`, `CON-11`, `CON-12`) · PR #23 (`fix/bugfix-w2a-search-engine-mixin`, based on `main` @ `7f17da83c9ac93c6bff0ba592ad7d7ab612aaca4`) · internal code `1.4.15.35`.
**Version authority:** root `__init__.py`. Latest public release remains `1.4.15`; internal `1.4.15.35` is not a public release. `v1.5.0` remains CANCELLED / NOT RELEASED / promotion not authorized.

## Current architecture
- The 13-slice `DEF-10` UI decomposition is COMPLETE: MOD-01 through MOD-13 are merged into `main` (PRs #5–#17).
- UI foundations, widgets, dialogs, and eight `MisoraApp` mixins live under `ui/`. `MisoraApp` remains the single Tk root and application host; editing/model/persistence kernels remain in `misora.py`.
- Module responsibilities and compatibility boundaries: [Architecture Map](docs/architecture/ARCHITECTURE.md).

## BUGFIX-W2A verification snapshot
- **Windows 11 / Python 3.12.10 (`py -3.12 -B -W error::SyntaxWarning`):**
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) & `ast.parse()` **PASS** across `core/search_engine.py`, `ui/mixins/search_replace.py`, `tests/test_bugfix_w2a_search_engine_mixin.py`, and `__init__.py`.
  - Gatekeeper Stage-2b test-only fix: `tests/test_bugfix_w2a_search_engine_mixin.py` line 147 (`test_04`) updated to `newline=""` so `\r\n` bytes write verbatim on Windows.
  - Discovery `countTestCases()`: **`740`** (`725 + 15`; discovery count is not a full-suite pass claim). Targeted 12-suite sequential gate: **`92/92 PASS`** (`0 SKIP / 0 FAIL / 0 ERROR`) — Sub-batch 1 (**`38/38`**), Sub-batch 2 (**`30/30`**), Sub-batch 3 (**`24/24`**, confirming `test_guard_2_open_doc_key_normalizer` PASS on Windows).
  - Bytecode audit: `pre_pyc_count == post_pyc_count == 151` (`0` new `.pyc`). N-4 `docs/architecture/MISORA_SYMBOL_INDEX.md` regeneration pending Commit 1.
- Changed-file allowlist (pre-N-4): `__init__.py`, `CHANGELOG.md`, `PROJECT_STATE.md`, `core/search_engine.py`, `ui/mixins/search_replace.py`, and `tests/test_bugfix_w2a_search_engine_mixin.py`.

## Active work state
- Feature Freeze remains active. A backlog item is not implementation authorization.
- Active defects: [BUGS.md](docs/project/BUGS.md). Feature proposals and deferred requests: [FEATURES.md](docs/project/FEATURES.md).
- Pending manual revalidation: [MANUAL_QA.md](docs/project/MANUAL_QA.md). Test/environment caveats: [TEST_DEBT.md](docs/project/TEST_DEBT.md).
- The completed DEF-10 extraction does not authorize dead-code deletion, MRO changes, UI redesign, or unrelated feature work.

## How to start an AI task
Read `AGENTS.md` → this file → [Context Router](docs/ai/CONTEXT_ROUTER.md) → one relevant topic document → exact source and focused tests. Do not bulk-read the changelog or archives.
