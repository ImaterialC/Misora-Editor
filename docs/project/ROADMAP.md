# Roadmap, Authorization & Watch List

**Snapshot:** `main@39cb2bbe1275cc198f7200b423af23127ced5e2c` · internal `1.4.15.38` · 2026-12-08.
**Rule:** planning order is not authorization. Backlog presence, consensus, or a past roadmap never grants permission to implement.

## Current gate
- Feature Freeze and explicit Project Lead authorization rules remain active.
- `DEF-10` UI modular decomposition (`MOD-01..13`, PR #5..#17), stabilization bugfixes (`BUGFIX-W1A..W3B`, PR #19..#27), `TD-04` headless CI (PR #26), and Package A UI/UX slices are COMPLETE on `main`.
- Package A: `PA-01` merged in PR #30 at `7381d12d`; `PA-02a` merged in PR #32 at `6cb8cd38`; `PA-02b` merged in PR #33 at `39cb2bbe`. Issue #31 is closed as completed, including the P0 `_widget_owners` stale-widget/data-safety fix. See [MILESTONES.md](MILESTONES.md).
- Active defects remain limited to [BUGS.md](BUGS.md): T-08b (ACTIVE; M-1/M-2 sign-off pending) and T-16 (ACTIVE — REPRO NEEDED).
- Requested capabilities remain in [FEATURES.md](FEATURES.md). T-08 is the proposal linked to T-08b; T-17..T-22 and other proposals remain backlog only.
- Pending manual revalidation remains in [MANUAL_QA.md](MANUAL_QA.md).
- **Next planned candidate:** `PA-03` charter & pre-audit only. This is planning, not implementation authorization; Feature Freeze remains active for `PA-03..PA-06`, each requiring a separate charter and explicit Project Lead GO.
- Wave 3 dead-code work (MAP-050..056, STAB-EXTRA-03) remains verification-only under DEC-20. No deletion without a separate Project Lead charter.

## Watch items
- `F-GPT-07`: JP-key drift / stable-key association risk; verify against current source before any related design or change.
- `T-12`: XUAT disk sync historical measurement was ~2.899 s for 1,814 files / 243k lines; async disk IO remains deferred. Never promise zero latency without measurement.
- `MAP-046`: sub-720px work-area behavior remains a recorded watch item; consult the research ledger only when that display scope is relevant.
- Old test teardown observations such as `Tcl_AsyncDelete` are historical / needs-reproduction, not deterministic current failures; see [TEST_DEBT.md](TEST_DEBT.md).

## Authorization contract
A code task needs a fresh baseline, explicit scope, evidence/reproduction, affected symbols/tests, acceptance criteria, rollback, independent review where required, and explicit Project Lead approval. A completed milestone is historical status, not standing permission for another extraction.
