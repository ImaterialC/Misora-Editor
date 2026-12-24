# Roadmap, Authorization & Watch List

**Snapshot:** `main@95d81e07892aa2f33c64138f2b0add8d39ce8201` · internal `1.4.15.38` · 2026-12-25.
**Rule:** planning order is not authorization. Backlog presence, consensus, or a past roadmap never grants permission to implement.

## Current gate

- Feature Freeze and explicit Project Lead authorization rules remain active.
- Completed on `main` are DEF-10, stabilization, TD-04, Package A through PA-05b, Issue #46 / DEC-26, MTL-RUNTIME-01 (#52), MTL-UX-01 / DEC-28 (#54), and the story workflow through PR #72. See [MILESTONES.md](MILESTONES.md) for the individual merges.
- LIPSYNC-01/02 and SUB-01/02 delivered core and desktop support. GLOSS-V4-01, GLOSS-V4-ADV and GLOSS-V4-DESKTOP (#68–#70) moved the shared core, ADV CLI and Desktop to native v4. DEC-27 and DEC-29 are superseded; v3 and `core/story_batch/` are retired. CLI Track 2 (#71) extended the CLI to LipSync and Movie. #72 restored the persistent Mimi-style launcher, self-auditing worker and Lore-first voices.
- Active defects remain T-08b (ACTIVE, M-1/M-2 sign-off pending) and T-16 (ACTIVE — REPRO NEEDED). See [BUGS.md](BUGS.md).
- [MANUAL_QA.md](MANUAL_QA.md) tracks native Windows 125% OS DPI checks for Issue #46, PA-05a and Desktop Glossary v4, PA-05a NTFS symlinks, PA-04 live game-client verification and SUB-02 live subtitle playback. PA-04 remains EXPERIMENTAL.
- [FEATURES.md](FEATURES.md) retains proposals. PA-05b2 (Custom Offline CLI / arbitrary executable runner), PA-05c (Tier-2 backup persistence and restore for T-11/T-13), PA-06 (four-scope Find & Replace / T-17..T-19) and Q-18 (Game-style Dialogue Preview Ruby) remain parked and unauthorized. Each requires a separate charter and explicit Project Lead GO. PA-05c also requires live PA-04 verification. Issue #40 remains the PA-05 follow-on pointer.
- PERF-01 / T-12 (asynchronous XUAT disk scan/write) remains deferred. Wave 3 dead-code work remains verification-only under DEC-20.

## Watch items

- F-GPT-07: verify JP-key drift and stable-key association against current source before changes.
- T-12: the historical synchronous measurement was about 2.899 s for 1,814 files / 243k lines. Measure before making latency claims.
- MAP-046: sub-720px work-area behavior remains a recorded watch item.
- Historical Tcl_AsyncDelete teardown observations remain needs-reproduction; see [TEST_DEBT.md](TEST_DEBT.md).
- Post-squash N-4 parity at the pinned baseline needs separately authorized index regeneration. The 43-suite PR-head result and exact-main failure are recorded in [MILESTONES.md](MILESTONES.md).

## Authorization contract

A code task needs a fresh baseline, explicit scope, evidence, affected symbols and tests, acceptance criteria, rollback, independent review where required, and explicit Project Lead approval. A completed milestone does not authorize another extraction.
