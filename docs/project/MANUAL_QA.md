# Manual QA & Revalidation Queue

**Snapshot:** `main@5681607755a8aae16c0183ee0971f3056148f833` · internal `1.4.15.38` · 2026-12-16 — records carried forward from the current issue ledger plus post-`PA-04` live game client debt and the `PA-05a` native Windows 125% DPI / NTFS symlink verification caveats. (`PA-05b` local Windows 11 live `ATLAS V14.0L10` 7/7 + 125% DPI Light/Dark Tk QA is archived at `ImaterialC/Misora-Reference@d44e110c`; two pre-existing unrelated live-Tk test notes are recorded in [TEST_DEBT.md](TEST_DEBT.md).) Several earlier checks originate in S11 / Wave 2 sessions; revalidate against the build under test before treating them as current defects.

## Targeted manual checks awaiting confirmation

| Ref | Check | Required evidence |
|---|---|---|
| **PA-04 (`EXPERIMENTAL`) — Live Game Client** | Live *Princess Connect! Re:Dive* client verification on a real patched `.unity3d` bundle containing continuation boxes inserted via `Edit -> Insert Continuation Box (Experimental)...` (PR #39 / Issue #38 closure `#issuecomment-7575659695`; deferred due to game server maintenance). Verify all 5 scenarios: (1) standard spoken `print#6`, (2) narration `tag#35`, (3) voiced multi-segment source box (audio/lip-sync stripped), (4) pre-choice / scene-staging transition, and (5) last box before `end#125` — confirming clean dialogue advance, backlog/log, auto-play, and zero client freeze. Keep `PA-04` tagged `EXPERIMENTAL` until signed off. | Build commit (`a689827e` or newer), non-sensitive `.unity3d` story bundle ID, game client version, per-scenario pass/fail notes (advance, backlog, auto-play, audio/lip-sync, freeze check), screenshots/logs on any issue, and Project Lead sign-off (or clean rollback decision). See [MILESTONES.md](MILESTONES.md). |
| **PA-05a — Native Windows 125% DPI & NTFS Symlink** | `PA-05a` (PR #42 · `1906937d`, Issue #40 `#issuecomment-7709850692`) passed Light/Dark live-Tk QA archived at `ImaterialC/Misora-Reference@151831b1`, but captures ran on a 96 native DPI desktop with Tk scaled to ~120 DPI (~125%) and `test_ntfs_symlink` skipped honestly due to Windows unprivileged symlink restriction (`winerror=1314`). Verify `XUAT Cache` pill/tooltips, read-only viewer, paginated `Review` modal, and `Options -> MTL & XUAT Settings` on a native Windows 125% display-scaling monitor, and optionally run `tests.test_pa05a_live_tk::TestCacheTk::test_ntfs_symlink` with Windows Developer Mode or elevated privilege. | Build commit (`1906937d` / `cef77f22` or newer), Windows 11 native 125% DPI display geometry (`GetDpiForWindow == 120`), Light/Dark screenshots of `XUAT Cache` card / tooltips / `Review` / read-only viewer / `Options -> MTL & XUAT Settings`, and `test_pa05a_live_tk` output (including `test_ntfs_symlink` pass/skip result). See [MILESTONES.md](MILESTONES.md) and [TEST_DEBT.md](TEST_DEBT.md). |
| **T-08b / M-1..M-2** | PA-01 (PR #30) and PA-02b (PR #33) shipped responsive narrow/snap-half fixes for the 960px / 768px cases at 125% DPI, with a 620x560 minimum window. M-1/M-2 remain pending; keep T-08b ACTIVE until formal Project Lead sign-off, then archive to `ISSUE_HISTORY.md`. | Current build/version, Windows 11 display and monitor geometry, 100% / 125% DPI, exact snap steps, 620x560 minimum-size check, screenshots, expected/actual, and formal M-1/M-2 sign-off. See [BUGS.md](BUGS.md) and [T-08](FEATURES.md#active-proposals). |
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
