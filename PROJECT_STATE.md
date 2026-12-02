# Misora — Project State

**Snapshot:** `main@84da761cd5133a89e82fb72224a1e01f6ea15b60` · `v1.4.15.17` · 2026-12-03 documentation baseline.
**Version authority:** root `__init__.py`. Latest public release: `1.4.15`; internal stabilization: `1.4.15.17`.
**Release:** `v1.5.0` campaign `CANCELLED`; `NOT RELEASED`; promotion `NOT AUTHORIZED`.

## Current engineering state
- Stabilization Wave 0 and Wave 1: complete.
- Stabilization Wave 2 code fixes: complete (`STAB-W2-01..03`, `T-03`, `T-08a`, `T-08b-1`, `MAP-045/046`).
- Windows manual QA remains pending: `T-03 M-1..M-6`; `T-08a M-1..M-6`; `T-08b M-1..M-5`.
- Feature Freeze remains active. T-08 ribbon redesign is a proposal requiring mockup/usability sign-off.
- DEF-10 decomposition remains deferred/unscheduled. This documentation reorganization does not authorize source extraction.

## Verification snapshot (STAB-W2-03)
- Discovered: `638` test cases; this is not a pass count.
- Targeted 12-suite gate: `88 PASS / 0 SKIP / 0 FAIL / 0 ERROR`.
- Monolithic discovery: `592 PASS / 35 SKIP / 3 FAIL / 2 ERROR`; fixture debt: missing proprietary `storydata_1001005.unity3d`; trailing UI suite hit Windows GDI bitmap allocation ceiling. Standalone `test_v15_s11e`: `9/9 PASS`.
- Re-run on the target Windows/Python 3.12 environment before treating this snapshot as current.

## Context loading
Read [AGENTS.md](AGENTS.md) and [Context Router](docs/ai/CONTEXT_ROUTER.md). Load only the one topic ledger selected by the router; do not bulk-load project history.
