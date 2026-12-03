# Roadmap, Authorization & Watch List

**Snapshot:** `v1.4.15.19` (`main@568bdb6fd2febfa0c31ee0355f96098ec4c92179` code) · 2026-12-03 `T-15` QA closeout & `DEF-10` next-track selection.
**Rule:** planning order is not authorization. Issue presence, consensus, or a past roadmap never grants implementation permission.

## Current gate
- Feature Freeze remains active.
- Wave 2 Windows QA: `T-03`, `T-08a`, and `T-15` are `QA-VERIFIED / CLOSED`; `T-08b` (`M-1..M-2 NOT PASS`) remains `ACTIVE` pending post-freeze `T-08` ribbon redesign.
- `T-16` (P2 intermittent XUAT popup on Save) was audited `NOT-FOUND` across `v1.4.15.11` & `v1.4.15.17` and remains `NEEDS-REPRO` awaiting screenshot/log — see [ISSUES.md](ISSUES.md).
- **Next planned architecture track (`DEF-10`):** Project Lead selected **modular decomposition of `misora.py`** (`DEF-10`, see [DEFERRALS.md](DEFERRALS.md)) ahead of `T-08` ribbon redesign (which has pending Project Lead revisions to icon artwork and button functions). Implementation remains unauthorized until an independently reviewed `/plan` + architecture charter and explicit Project Lead `Proceed`.
- Active UX & feature backlog (`T-08`, `T-17..T-22`, `T-05`, `T-06`, `T-06b`, `T-09`, `T-10`, `T-07`) remains triaged in [ISSUES.md](ISSUES.md) and gated on `DEF-10` / Feature Freeze lift + design sign-off.
- Wave 3 dead-code work (`MAP-050..056`, `STAB-EXTRA-03`) remains verification-only under `DEC-20`; no deletion without a separate charter.

## Watch items
- `F-GPT-07`: JP-key drift / stable-key association risk; unverified at recorded `3edf43e`. Require source trace before `T-11` design.
- `T-12`: recorded XUAT sync duration ~2.899 s over 1,814 files / 243k lines; async disk IO remains deferred. Never promise zero-latency without measurement.
- `MAP-046`: sub-720px work-area watch; see [audit findings](../research/POST_T04_AUDIT.md).

## Authorization contract
Each implementation task needs a fresh baseline, scope, evidence/repro, affected symbols/tests, acceptance criteria, rollback, independent review, and explicit Project Lead approval.
