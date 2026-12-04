# Misora — Current Project State

**Snapshot:** 2026-12-05 · BUGFIX-W1B (`CON-01`, `CON-02`, `CON-03`, `CON-10`) · branch `fix/bugfix-w1b-replace-undo-save-kernel` based on `b362d6722971d23cf4060ab5a13f6e107cb7fd91` · internal code `1.4.15.34`.
**Version authority:** root `__init__.py`. Latest public release remains `1.4.15`; internal `1.4.15.34` is not a public release. `v1.5.0` remains CANCELLED / NOT RELEASED / promotion not authorized.

## Current architecture
- The 13-slice `DEF-10` UI decomposition is COMPLETE: MOD-01 through MOD-13 are merged into `main` (PRs #5–#17).
- UI foundations, widgets, dialogs, and eight `MisoraApp` mixins live under `ui/`. `MisoraApp` remains the single Tk root and application host; editing/model/persistence kernels remain in `misora.py`.
- Module responsibilities and compatibility boundaries: [Architecture Map](docs/architecture/ARCHITECTURE.md).

## BUGFIX-W1B verification snapshot
- **Windows 11 / Python 3.12.10 (`py -3.12 -B -W error::SyntaxWarning`):**
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) & `ast.parse()`: **3/3 PASS** (`__init__.py`, `misora.py`, `tests/test_bugfix_w1b_replace_undo_save_kernel.py`).
  - Gatekeeper Stage-2b test-only fix: updated `tests/test_bugfix_w1b_replace_undo_save_kernel.py` (lines 241, 307, 332) to use `app.undo_journal._get_state(str(app.current_file_path))` for Windows `os.path.normcase` path normalization.
  - Discovery `countTestCases()`: **`725`**. Targeted 29-suite sequential gate: **`177/177 PASS`** (`0 SKIP / 0 FAIL / 0 ERROR`) — Sub-batch 1 (**`78/78`**), Sub-batch 2 (**`42/42`**, confirming `test_guard_2_open_doc_key_normalizer` PASS on Windows), Sub-batch 3 (**`36/36`**), Sub-batch 4 (**`21/21`**).
  - Bytecode audit: `pre_pyc_count == post_pyc_count == 151` (`0` new `.pyc`). N-4 `docs/architecture/MISORA_SYMBOL_INDEX.md` regenerated & verified (`--check`: `CHECK PASS`).
- **Prior PR sandbox (Linux / Python 3.13.5):** failing-first probes reproduced all four W1B defects; headless W1B (`7/7`), W1A (`5/5`), `test_mod_*` (`66/66`), and Xvfb contract batch (`83/83 PASS, 3 SKIP` excluding Windows-only `test_guard_2_open_doc_key_normalizer`) passed. Focused regression gate only, not full-suite run.
- Changed-file allowlist: `__init__.py`, `misora.py`, `tests/test_bugfix_w1b_replace_undo_save_kernel.py`, `PROJECT_STATE.md`, `CHANGELOG.md`, and `docs/architecture/MISORA_SYMBOL_INDEX.md` (N-4).

## Active work state
- Feature Freeze remains active. A backlog entry is not implementation approval.
- Active defects: [BUGS.md](docs/project/BUGS.md). Feature proposals and deferred requests: [FEATURES.md](docs/project/FEATURES.md).
- Pending manual revalidation: [MANUAL_QA.md](docs/project/MANUAL_QA.md). Test/environment caveats: [TEST_DEBT.md](docs/project/TEST_DEBT.md).
- The completed DEF-10 extraction does not authorize dead-code deletion, MRO changes, UI redesign, or unrelated feature work.

## How to start an AI task
Read `AGENTS.md` → this file → [Context Router](docs/ai/CONTEXT_ROUTER.md) → one relevant topic document → exact source and focused tests. Do not bulk-read the changelog or archives.
