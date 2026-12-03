# Milestone Index

**Current code baseline:** `main@568bdb6fd2febfa0c31ee0355f96098ec4c92179` · `v1.4.15.19`.
**Purpose:** status index only; detailed implementation and verification prose remains in [CHANGELOG.md](../../CHANGELOG.md).

| Milestone | Status | Scope / outcome |
|---|---|---|
| STAB-W0-01..03 | COMPLETE | Test hygiene, Tk teardown/resource lifecycle, timer/worker lifecycle. |
| STAB-W1-01..11 | COMPLETE | Replace/undo safety, AST identity, bundle fingerprints, XUAT encoding/sync, persistence and lifecycle hardening. |
| STAB-W2-01..03 | CODE FIXES COMPLETE | `T-03` All Script active highlight; `T-08a` geometry/Win64 work-area; `T-08b` narrow/snap-half reachability; `MAP-045` resolved; `MAP-046` dispositioned. |
| STAB-W2-04 / 04b | COMPLETE (`T-15` CLOSED) | `T-15` cross-file Box 0 metadata overwrite, `_selected_boxes` leak, `safe_clipboard_set` `bool` failure reporting, and `on_box_copy()` Box 0 scoping (`v1.4.15.18`–`1.4.15.19`, `9/9` TDD + Windows QA `M-1..M-5 PASS`); `T-16` audited `NOT-FOUND`. |
| STAB-W2 Windows QA | `T-03`, `T-08a`, `T-15` CLOSED | `T-03`, `T-08a` (`v1.4.15.17`), and `T-15` (`v1.4.15.18`–`1.4.15.19`) closed; `T-08b` `M-3..M-5 PASS`, `M-1..M-2 NOT PASS` (tied to post-freeze `T-08` ribbon redesign). |

## Version map
- Public release: `1.4.15`.
- Internal stabilization: `1.4.15.1` through `1.4.15.19`; not SemVer and not public releases.
- `v1.5.0`: cancelled / not released / promotion unauthorized.
- Docs-only commits do not increment the internal code version (`DEC-16`).

## History
- Per-slice details: [CHANGELOG.md](../../CHANGELOG.md), load only the relevant version section.
- Legacy S01-S24 / B1-B20 / BUG/FEAT/HYG chronology: [HISTORY_INDEX.md](../archive/HISTORY_INDEX.md), then one specific archived section.
- Closed current-cycle issues (`T-01`, `T-02`, `T-03`, `T-04`, `T-08a`, `T-15`): [ISSUE_HISTORY.md](../archive/ISSUE_HISTORY.md).
