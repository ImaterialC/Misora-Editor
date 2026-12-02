# Misora — Project State

**Snapshot:** `main@84da761cd5133a89e82fb72224a1e01f6ea15b60` (`v1.4.15.17` code) · 2026-12-03 Wave 2 QA closeout & issue triage.
**Version authority:** root `__init__.py`. Latest public release: `1.4.15`; internal stabilization: `1.4.15.17`.
**Release:** `v1.5.0` campaign `CANCELLED`; `NOT RELEASED`; promotion `NOT AUTHORIZED`.

## Current engineering state
- Stabilization Wave 0 and Wave 1: complete.
- Stabilization Wave 2 (`STAB-W2-01..03`):
  - `T-03` (`MAP-040/041`) and `T-08a` (`MAP-042/044`): `QA-VERIFIED / CLOSED` on Windows 11 (`v1.4.15.17` @ `84da761c`, 2 monitors, 100% & 125% DPI; archived in [ISSUE_HISTORY.md](docs/archive/ISSUE_HISTORY.md)).
  - `T-08b` (`MAP-043`): remains `ACTIVE` (`M-3..M-5 PASS`; `M-1/M-2 NOT PASS`, tied to post-freeze `T-08` ribbon redesign). `MAP-045` resolved; `MAP-046` dispositioned.
- New reports & UX proposals logged in [ISSUES.md](docs/project/ISSUES.md) (`T-15..T-22`): urgent repro `T-15` (P1 external copy/paste & file-switch metadata corruption) and `T-16` (P2 spurious XUAT popup on Save), plus prioritized UX/terminology proposals `T-17..T-22`.
- Feature Freeze remains active. `T-08` ribbon redesign requires mockup/usability sign-off.
- `DEF-10` decomposition remains deferred/unscheduled; Wave 3 (`MAP-050..056`, `STAB-EXTRA-03`) remains verification-only under `DEC-20`.

## Verification snapshot (STAB-W2-03)
- Discovered: `638` test cases; this is not a pass count.
- Targeted 12-suite gate: `88 PASS / 0 SKIP / 0 FAIL / 0 ERROR`.
- Monolithic discovery: `592 PASS / 35 SKIP / 3 FAIL / 2 ERROR`; fixture debt: missing proprietary `storydata_1001005.unity3d`; trailing UI suite hit Windows GDI bitmap allocation ceiling. Standalone `test_v15_s11e`: `9/9 PASS`.
- Re-run on the target Windows/Python 3.12 environment before treating this snapshot as current.

## Context loading
Read [AGENTS.md](AGENTS.md) and [Context Router](docs/ai/CONTEXT_ROUTER.md). Load only the one topic ledger selected by the router; do not bulk-load project history.
