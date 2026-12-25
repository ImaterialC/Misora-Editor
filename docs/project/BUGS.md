# Active Bug Ledger

**Snapshot:** `v1.5.0` Release Cut (based on `main@df257c4b5a0428217350f0a51ac72e7dee449239`) · public release `1.5.0` · 2026-12-25.
**Scope:** defects/regressions only. Feature requests are in [FEATURES.md](FEATURES.md); manual-only validation is in [MANUAL_QA.md](MANUAL_QA.md).

## Active defects and reports

| ID | Priority | Evidence | State | Defect / next evidence |
|---|---|---|---|---|
| **T-08b** | P2 | `CONFIRMED` + `PARTIAL-QA` (recorded during STAB-W2-03) | **ACTIVE** | PA-01 (PR #30) and PA-02b (PR #33) shipped responsive narrow/snap-half fixes for the 960px / 768px cases at 125% DPI, with a 620x560 minimum window. Keep ACTIVE: M-1/M-2 still await formal Project Lead sign-off; do not archive to `ISSUE_HISTORY.md` until that sign-off is recorded. See [MANUAL_QA.md](MANUAL_QA.md). |
| **T-16** | P2 | `REPORTED` + `NEEDS-REPRO`; source audit was `NOT-FOUND` | **ACTIVE — REPRO NEEDED** | Intermittent low-character-count XUAT information popup reportedly appears during Save. Read-only audits of the recorded `v1.4.15.11` and `v1.4.15.17` baselines found no such popup in the inspected Save/sync paths. No fix was made because the report was not located in source. Request a screenshot, exact popup text, and matching `misora_debug.log` excerpt before changing code. |

## Closure policy

- A bug with no current reproduction remains `NEEDS-REPRO`; do not convert it to a confirmed defect by repeating the report.
- When a defect is fixed and its acceptance checks pass, remove it from this active ledger and add a concise closure record to [ISSUE_HISTORY.md](../archive/ISSUE_HISTORY.md).
- Historical fixes are not current work. Reopen only for a demonstrated regression or materially new evidence, with a new baseline and test.
- Never merge a feature proposal into this file merely because it is described as a workaround for a bug.
