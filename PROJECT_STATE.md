# Misora — Current Project State

**Snapshot:** 2026-12-05 · BUGFIX-W1B (`CON-01`, `CON-02`, `CON-03`, `CON-10`) · branch `fix/bugfix-w1b-replace-undo-save-kernel` based on `b362d6722971d23cf4060ab5a13f6e107cb7fd91` · internal code `1.4.15.34`.
**Version authority:** root `__init__.py`. Latest public release remains `1.4.15`; internal `1.4.15.34` is not a public release. `v1.5.0` remains CANCELLED / NOT RELEASED / promotion not authorized.

## Current architecture
- The 13-slice `DEF-10` UI decomposition is COMPLETE: MOD-01 through MOD-13 are merged into `main` (PRs #5–#17).
- UI foundations, widgets, dialogs, and eight `MisoraApp` mixins live under `ui/`. `MisoraApp` remains the single Tk root and application host; editing/model/persistence kernels remain in `misora.py`.
- Module responsibilities and compatibility boundaries: [Architecture Map](docs/architecture/ARCHITECTURE.md).

## BUGFIX-W1B verification snapshot
- Environment: Linux sandbox, Python 3.13.5; all test commands used `-B -W error::SyntaxWarning`. New regressions are headless and use `MisoraApp.__new__`; no Tk root or Toplevel is constructed by the new suite.
- Failing-first checks against the unpatched snapshot reproduced: Replace segment helper rejected `count=1` (`TypeError`); project Replace All used manual roots and lacked excluded-XUAT filtering; Save looked up the open-document cache using the raw current path; a mid-batch Undo failure left an earlier successful delta applied.
- BOM-safe in-memory compile (`encoding="utf-8-sig"`): **3/3 PASS** for `__init__.py`, `misora.py`, and `tests/test_bugfix_w1b_replace_undo_save_kernel.py`.
- `tests.test_bugfix_w1b_replace_undo_save_kernel`: **7/7 PASS**.
- `tests.test_bugfix_w1a_core_data_safety`: **5/5 PASS**.
- All 13 `tests.test_mod_*` suites: **66/66 PASS**.
- Existing contract batch (the nine mandated suites plus `tests.test_s2_dirty_contract`) under Xvfb: **83/83 PASS, 3 SKIP** after excluding the single Windows-specific `test_guard_2_open_doc_key_normalizer`; the unfiltered 84-case run had that one expected POSIX `os.path.normcase()` mismatch (Linux is case-sensitive). No existing test files were changed.
- This is a focused regression gate, not a claim that the complete repository test suite was run.
- Exact changed-file allowlist: `__init__.py`, `misora.py`, `tests/test_bugfix_w1b_replace_undo_save_kernel.py`, `PROJECT_STATE.md`, and `CHANGELOG.md` only. GitHub blobs are required to be pure LF.
- **Windows 11 / Python 3.12.10 full targeted Tk/GUI gate: NOT RUN / PENDING.** **N-4 `docs/architecture/MISORA_SYMBOL_INDEX.md` regeneration and `--check`: NOT RUN / PENDING.** Both remain Gatekeeper/local verification tasks; this PR does not claim either result.

## Active work state
- Feature Freeze remains active. A backlog entry is not implementation approval.
- Active defects: [BUGS.md](docs/project/BUGS.md). Feature proposals and deferred requests: [FEATURES.md](docs/project/FEATURES.md).
- Pending manual revalidation: [MANUAL_QA.md](docs/project/MANUAL_QA.md). Test/environment caveats: [TEST_DEBT.md](docs/project/TEST_DEBT.md).
- The completed DEF-10 extraction does not authorize dead-code deletion, MRO changes, UI redesign, or unrelated feature work.

## How to start an AI task
Read `AGENTS.md` → this file → [Context Router](docs/ai/CONTEXT_ROUTER.md) → one relevant topic document → exact source and focused tests. Do not bulk-read the changelog or archives.
