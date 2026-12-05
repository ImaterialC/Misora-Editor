# Active Bug Ledger

**Snapshot:** `main@eb9cd92e383bda521cfb3c04cdb10493898cea21` · internal `1.4.15.38` · 2026-12-05.
**Scope:** defects/regressions only. Feature requests are in [FEATURES.md](FEATURES.md); manual-only validation is in [MANUAL_QA.md](MANUAL_QA.md).

## Active defects and reports

| ID | Priority | Evidence | State | Defect / next evidence |
|---|---|---|---|---|
| **T-08b** | P2 | `CONFIRMED` + `PARTIAL-QA` (recorded during STAB-W2-03) | **ACTIVE** | Snapped half-screen layout can overflow at approximately 960px / 768px with 125% DPI. On the recorded Windows 11, two-monitor run, M-3/M-4/M-5 passed; M-1/M-2 did not pass because the top header/ribbon still overflowed. The proposed T-08 ribbon redesign is the documented dependency. Close only after the approved fix is implemented and M-1..M-2 pass on the target environment. See [FEATURES.md](FEATURES.md#active-proposals). |
| **T-16** | P2 | `REPORTED` + `NEEDS-REPRO`; source audit was `NOT-FOUND` | **ACTIVE — REPRO NEEDED** | Intermittent low-character-count XUAT information popup reportedly appears during Save. Read-only audits of the recorded `v1.4.15.11` and `v1.4.15.17` baselines found no such popup in the inspected Save/sync paths. No fix was made because the report was not located in source. Request a screenshot, exact popup text, and matching `misora_debug.log` excerpt before changing code. |

## Closure policy

- A bug with no current reproduction remains `NEEDS-REPRO`; do not convert it to a confirmed defect by repeating the report.
- When a defect is fixed and its acceptance checks pass, remove it from this active ledger and add a concise closure record to [ISSUE_HISTORY.md](../archive/ISSUE_HISTORY.md).
- Historical fixes are not current work. Reopen only for a demonstrated regression or materially new evidence, with a new baseline and test.
- Never merge a feature proposal into this file merely because it is described as a workaround for a bug.
