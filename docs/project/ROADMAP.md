# Roadmap, Authorization & Watch List

**Snapshot:** `v1.4.15.17` (`main@84da761cd5133a89e82fb72224a1e01f6ea15b60` code) · 2026-12-03 Wave 2 QA closeout & triage.
**Rule:** planning order is not authorization. Issue presence, consensus, or a past roadmap never grants implementation permission.

## Current gate
- Feature Freeze remains active.
- Wave 2 Windows QA: `T-03` and `T-08a` are `QA-VERIFIED / CLOSED`; `T-08b` (`M-1..M-2 NOT PASS`) remains `ACTIVE` pending post-freeze `T-08` ribbon redesign.
- Urgent newly reported defects requiring live reproduction on `v1.4.15.17` before any fix charter: **`T-15`** (P1 external copy/paste & file-switch metadata corruption) and **`T-16`** (P2 spurious XUAT popup on Save) — see [ISSUES.md](ISSUES.md).
- Active UX & feature backlog (`T-08`, `T-17..T-22`, `T-05`, `T-06`, `T-06b`, `T-09`, `T-10`, `T-07`) remains triaged in [ISSUES.md](ISSUES.md) and gated on Feature Freeze lift + design sign-off.
- `DEF-10` (modular split of `misora.py`) remains deferred; requires a separate architecture charter — see [DEFERRALS.md](DEFERRALS.md).
- Wave 3 dead-code work (`MAP-050..056`, `STAB-EXTRA-03`) remains verification-only under `DEC-20`; no deletion without a separate charter.

## Watch items
- `F-GPT-07`: JP-key drift / stable-key association risk; unverified at recorded `3edf43e`. Require source trace before `T-11` design.
- `T-12`: recorded XUAT sync duration ~2.899 s over 1,814 files / 243k lines; async disk IO remains deferred. Never promise zero-latency without measurement.
- `MAP-046`: sub-720px work-area watch; see [audit findings](../research/POST_T04_AUDIT.md).

## Authorization contract
Each implementation task needs a fresh baseline, scope, evidence/repro, affected symbols/tests, acceptance criteria, rollback, independent review, and explicit Project Lead approval.
