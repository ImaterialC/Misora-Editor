# Manual QA & Revalidation Queue

**Snapshot:** `main@eb9cd92e383bda521cfb3c04cdb10493898cea21` · internal `1.4.15.38` · 2026-12-05 — records carried forward from the current issue ledger. Several checks originate in earlier S11 / Wave 2 sessions; revalidate against the build under test before treating them as current defects.

## Targeted manual checks awaiting confirmation

| Ref | Check | Required evidence |
|---|---|---|
| **T-08b / M-1..M-2** | Windows 11 snap-half layout at 100% and 125% DPI. M-1/M-2 did not pass on the recorded v1.4.15.17 run; M-3..M-5 passed. | Current build/version, display and monitor geometry, exact snap steps, screenshots, expected/actual. See [BUGS.md](BUGS.md) and [T-08](FEATURES.md#active-proposals). |
| **T-16** | Reproduce the reported intermittent XUAT low-character-count popup during Save. | Screenshot, verbatim popup text, exact path/fixture, current version, matching debug-log excerpt. See [BUGS.md](BUGS.md). |
| Legacy Ribbon Cut | Verify whether Ribbon Cut reverts after navigation (report originated on v1.4.0). | Current build, view, selection, steps, expected/actual and operator confirmation. |
| Legacy Paste Box | Verify Paste Box in Dialogue and All Script views, including Insert/Replace semantics (report originated on v1.4.0). | Current build, view, clipboard payload type, steps, expected/actual. |
| S11c Undo after XUAT import | Verify Ctrl+Z after Import from XUAT following a Quick Edit change. | Current build, before/after state and undo stack behavior. |
| S11d Q-08 | Verify Synopsis Undo/Redo after Import from XUAT. | Current build, Box 0 metadata values before/after undo and redo. |
| S11d Q-11 | Verify the DeepL Globe check on the DeepL card and while Box 0 is active. | Current build, engine configuration, Box 0 state, UI result and logs. |
| Import from XUAT smoke test | Exercise import using `BepInEx\Translation\en\Text` or the Project Lead-approved real layout. | Non-sensitive fixture/path description, current build, import counts, warnings and resulting state. |
| Q-04.1.2 / Q-04.1.3 | Obtain Project Lead reproduction/confirmation for the legacy reports. | Original report and explicit reproduced / not reproduced decision. |

## Sign-off contract

Every manual result must record:
- exact application version and commit;
- OS version, DPI scale, monitor count/resolution and relevant window state;
- fixture/path context (redact private user paths where necessary);
- numbered reproduction steps and expected versus actual result;
- screenshot/log evidence when relevant;
- operator identity/confirmation and date.

A unit test does not close a manual QA item. When verified, update this file and the corresponding bug/feature record; move resolved defects to [ISSUE_HISTORY.md](../archive/ISSUE_HISTORY.md). Keep only pending checks here.
