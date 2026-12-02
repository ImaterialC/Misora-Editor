# Roadmap, Authorization & Watch List

**Snapshot:** `main@84da761cd5133a89e82fb72224a1e01f6ea15b60` · `v1.4.15.17`.
**Rule:** planning order is not authorization. Issue presence, consensus, or a past roadmap never grants implementation permission.

## Current gate
- Feature Freeze remains active.
- Current project-state gate: Windows manual QA for `T-03`, `T-08a`, and `T-08b` (see [ISSUES.md](ISSUES.md)).
- `T-08` ribbon redesign remains a proposal; requires approved mockup/usability sign-off.
- DEF-10 remains deferred; see [DEFERRALS.md](DEFERRALS.md).
- Wave 3 dead-code work remains verification-only under `DEC-20`; no deletion without a separate charter.

## Watch items
- `F-GPT-07`: JP-key drift / stable-key association risk; unverified at recorded `3edf43e`. Require source trace before T-11 design.
- `T-12`: recorded XUAT sync duration ~2.899 s over 1,814 files / 243k lines; async disk IO remains deferred. Never promise zero-latency without measurement.
- `MAP-046`: sub-720px work-area watch; see [audit findings](../research/POST_T04_AUDIT.md).

## Authorization contract
Each implementation task needs a fresh baseline, scope, evidence/repro, affected symbols/tests, acceptance criteria, rollback, independent review, and explicit Project Lead approval. The only scope authorized by the present docs PR is Markdown reorganization.
