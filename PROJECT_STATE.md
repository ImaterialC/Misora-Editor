# Misora — Current Project State

**Snapshot:** 2026-12-05 · `main` @ `eb9cd92e383bda521cfb3c04cdb10493898cea21` · internal code `1.4.15.38` (`DEF-10` MOD-01..13, `BUGFIX-W1A..W3B`, `TD-04` headless CI) · `DOCS-04` project ledger synchronization ready on `docs/docs-04-ledger-sync`.
**Version authority:** root `__init__.py`. Latest public release remains `1.4.15`; internal `1.4.15.38` is not a public release. `v1.5.0` remains CANCELLED / NOT RELEASED / promotion not authorized.

## Current architecture
- The 13-slice `DEF-10` UI decomposition is COMPLETE: MOD-01 through MOD-13 are merged into `main` (PRs #5–#17).
- UI foundations, widgets, dialogs, and eight `MisoraApp` mixins live under `ui/`. `MisoraApp` remains the single Tk root and application host; editing/model/persistence kernels remain in `misora.py`.
- Module responsibilities and compatibility boundaries: [Architecture Map](docs/architecture/ARCHITECTURE.md).

## Latest verification snapshot (`1.4.15.38`)
- **Windows 11 / Python 3.12.10 (`py -3.12 -B -W error::SyntaxWarning`):**
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) & `ast.parse()` **PASS** across `BUGFIX-W3B` files (`__init__.py`, `core/mtl_engine.py`, `core/xuat_cleanup.py`, `misora.py`, `tests/test_bugfix_w3b_audit_hardening.py`).
  - Discovery `countTestCases()`: **`773`** (discovery count is not a full-suite pass claim). Targeted 34-suite gate: **`244/244 PASS`** (`0 SKIP / 0 FAIL / 0 ERROR`) — **`186/186 PASS`** across all 27 CI headless suites, **`32/32 PASS`** across 4 GUI security/XUAT/MTL suites, and **`26/26 PASS`** across `test_phase3_performance_config`, `test_v15_s11e_polish_splash_menu_tooltips`, and `test_t01_empty_state_overlay`.
  - Bytecode & symbol index (`DOCS-04` docs-only): `pre_pyc_count == post_pyc_count == 151` (`0` new `.pyc`); N-4 `tools/generate_symbol_index.py --check` **`CHECK PASS`** (LF-canonical cross-platform parity verified).
- **Hosted GitHub Actions CI (27 headless suites, Python 3.12):** **`186/186 PASS`** on both `ubuntu-latest` and `windows-latest`.
- Completed history and stabilization chronology: [MILESTONES.md](docs/project/MILESTONES.md).

## Active work state
- Feature Freeze remains active. A backlog item is not implementation authorization.
- Active defects: [BUGS.md](docs/project/BUGS.md). Feature proposals and deferred requests: [FEATURES.md](docs/project/FEATURES.md).
- Pending manual revalidation: [MANUAL_QA.md](docs/project/MANUAL_QA.md). Test/environment caveats: [TEST_DEBT.md](docs/project/TEST_DEBT.md).
- The completed DEF-10 extraction does not authorize dead-code deletion, MRO changes, UI redesign, or unrelated feature work.

## How to start an AI task
Read `AGENTS.md` → this file → [Context Router](docs/ai/CONTEXT_ROUTER.md) → one relevant topic document → exact source and focused tests. Do not bulk-read the changelog or archives.
