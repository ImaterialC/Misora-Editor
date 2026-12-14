# Roadmap, Authorization & Watch List

**Snapshot:** `main@cef77f22837a9980364f2dc624ebdd00f72ebe13` · internal `1.4.15.38` · 2026-12-15.
**Rule:** planning order is not authorization. Backlog presence, consensus, or a past roadmap never grants permission to implement.

## Current gate
- Feature Freeze and explicit Project Lead authorization rules remain active.
- `DEF-10` UI modular decomposition (`MOD-01..13`, PR #5..#17), stabilization bugfixes (`BUGFIX-W1A..W3B`, PR #19..#23, #27), `TD-04` headless CI (PR #26), and Package A UI/UX slices through `PA-05a` are COMPLETE on `main`.
- Package A: `PA-01` merged in PR #30 at `7381d12d`; `PA-02a` merged in PR #32 at `6cb8cd38`; `PA-02b` merged in PR #33 at `39cb2bbe` (Issue #31 closed, including the P0 `_widget_owners` stale-widget/data-safety fix); `PA-03` merged in PR #36 at `f20d33c9` (Issue #35 closed); `PA-04` (`EXPERIMENTAL`) + companion `right_rail` wide-visibility symmetry fix merged in PR #39 at `a689827e` (Issue #38 closed `#7575659695`; live *Princess Connect! Re:Dive* client verification deferred to [MANUAL_QA.md](MANUAL_QA.md)); `PA-05a` (read-only 3-category `XUAT Cache` provenance, fail-closed conflict review & external-result provenance binding, specification-only [TIER2_BACKUP_CONTRACT.md](../specs/TIER2_BACKUP_CONTRACT.md), and `PA-05a-R1..R3` hardening) merged in PR #42 at `1906937d` (post-merge N-4 sync `cef77f22`; Issue #40 updated `#7709850692` and kept open for parked `PA-05b`/`PA-05c`). See [MILESTONES.md](MILESTONES.md).
- Active defects remain limited to [BUGS.md](BUGS.md): T-08b (ACTIVE; M-1/M-2 sign-off pending) and T-16 (ACTIVE — REPRO NEEDED).
- Requested capabilities remain in [FEATURES.md](FEATURES.md). T-08 is the proposal linked to T-08b; T-17..T-22 and other proposals remain backlog only.
- Pending manual revalidation remains in [MANUAL_QA.md](MANUAL_QA.md), including the open `PA-04` (`EXPERIMENTAL`) live game client verification gate and `PA-05a` native Windows 125% DPI / NTFS symlink verification caveats.
- **Next planned candidates (parked / unauthorized):** under open Issue #40, **`PA-05b`** (offline translator plugins `core/mtl_plugins/` — Sugoi loopback refactor, ATLAS V14 32-bit supervised subprocess bridge with Win32 Job Object `KILL_ON_JOB_CLOSE`, Custom Offline adapter; requires `DEC-24` triage + scoped `DEC-25` subprocess amendment + explicit Project Lead GO) and **`PA-05c`** (Tier-2 `BackUp Translation` sidecar persistence & `Restore Original Source` implementing [TIER2_BACKUP_CONTRACT.md](../specs/TIER2_BACKUP_CONTRACT.md) for `T-11`/`T-13`; requires separate Project Lead GO and live *Princess Connect! Re:Dive* client verification of `PA-04`), followed by **`PA-06`** (4-scope Find & Replace / `T-17..T-19`). Planning is not implementation authorization; Feature Freeze remains active for `PA-05b`, `PA-05c`, and `PA-06`, each requiring a separate charter and explicit Project Lead GO.
- Wave 3 dead-code work (MAP-050..056, STAB-EXTRA-03) remains verification-only under DEC-20. No deletion without a separate Project Lead charter.

## Watch items
- `F-GPT-07`: JP-key drift / stable-key association risk; verify against current source before any related design or change.
- `T-12`: XUAT disk sync historical measurement was ~2.899 s for 1,814 files / 243k lines; async disk IO remains deferred. Never promise zero latency without measurement.
- `MAP-046`: sub-720px work-area behavior remains a recorded watch item; consult the research ledger only when that display scope is relevant.
- Old test teardown observations such as `Tcl_AsyncDelete` are historical / needs-reproduction, not deterministic current failures; see [TEST_DEBT.md](TEST_DEBT.md).

## Authorization contract
A code task needs a fresh baseline, explicit scope, evidence/reproduction, affected symbols/tests, acceptance criteria, rollback, independent review where required, and explicit Project Lead approval. A completed milestone is historical status, not standing permission for another extraction.
