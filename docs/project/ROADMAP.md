# Roadmap, Authorization & Watch List

**Snapshot:** `main@eb9cd92e383bda521cfb3c04cdb10493898cea21` · internal `1.4.15.38` · 2026-12-05.
**Rule:** planning order is not authorization. Backlog presence, consensus, or a past roadmap never grants permission to implement.

## Current gate
- Feature Freeze and explicit Project Lead authorization rules remain active.
- `DEF-10` UI modular decomposition (`MOD-01..13`, PR #5..#17), the post-modularization stabilization bugfix campaign (`BUGFIX-W1A..W3B`, PR #19..#23, #27), and `TD-04` headless CI (PR #26) are COMPLETE on `main`. Completion does not authorize dead-code removal, redesign, or unrelated feature scope.
- Active defects are limited to the records in [BUGS.md](BUGS.md): T-08b (confirmed, partial QA) and T-16 (reported, needs reproduction).
- Requested capabilities remain in [FEATURES.md](FEATURES.md). T-08 is the proposed ribbon redesign linked to T-08b; T-17..T-22 and other proposals are backlog only.
- Manual checks carried forward for revalidation are listed in [MANUAL_QA.md](MANUAL_QA.md).
- Wave 3 dead-code work (MAP-050..056, STAB-EXTRA-03) remains verification-only under DEC-20. No deletion without a separate Project Lead charter.

## Watch items
- `F-GPT-07`: JP-key drift / stable-key association risk; verify against current source before any related design or change.
- `T-12`: XUAT disk sync historical measurement was ~2.899 s for 1,814 files / 243k lines; async disk IO remains deferred. Never promise zero latency without measurement.
- `MAP-046`: sub-720px work-area behavior remains a recorded watch item; consult the research ledger only when that display scope is relevant.
- Old test teardown observations such as `Tcl_AsyncDelete` are historical / needs-reproduction, not deterministic current failures; see [TEST_DEBT.md](TEST_DEBT.md).

## Authorization contract
A code task needs a fresh baseline, explicit scope, evidence/reproduction, affected symbols/tests, acceptance criteria, rollback, independent review where required, and explicit Project Lead approval. A completed milestone is historical status, not standing permission for another extraction.
