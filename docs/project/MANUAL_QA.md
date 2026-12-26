# Manual QA & Revalidation Queue

**Snapshot:** `v1.5.0` Release Cut (based on `main@df257c4b5a0428217350f0a51ac72e7dee449239`) · public release `1.5.0` · 2026-12-25. Earlier local QA does not close the native Windows 125% OS DPI or live game-client gates below. Historical live-Tk observations remain in [TEST_DEBT.md](TEST_DEBT.md). Revalidate older reports against the build under test.

## Targeted manual checks awaiting confirmation

| Ref | Check | Required evidence |
|---|---|---|
| **v1.5.3 Step 1 — ADV inspector & calibrated Dialogue ruler** | On native Windows 125% (120 DPI) scaling in Light and Dark themes, verify the `ADV locked ▾` inspector bar (Size/Window `Default (~23)` / `· Script` / `· Inherited` / `Invalid` / `Mixed` / `Unknown` labels, muted defaults vs accent anomalies), Details open/close via double-click, Enter/Space and menu with focus restore, the calibrated ruler ticks/bands/extension at fitted steps, amber/red overflow bands and line-4+ marker, `Size ▾` menu (`Inspect native size…` + `Inline size (Legacy)` cascade), and Dual View / narrow-panel / Box 0 / Preview / continuous-view inspector hiding. | Build SHA, `GetDpiForWindow == 120`, display geometry, Light/Dark screenshots of inspector, Details, ruler and Size menu, expected vs actual clipping/contrast, and operator sign-off. Automated live-Tk probes do not verify native 125% OS scaling. |
| **Track 5 — DWM dark title bar, `TScrollbar` & 4-state All Script cards** | Visually check Windows 10/11 DWM dark title bars on root and dialogs across Light/Dark theme toggles, flat `clam` `ttk.Scrollbar` rendering, and the 4-state All Script card palette (`Normal`, `Active`, `Selected`, `Active + Selected`) at native 125% OS scaling. | Record build SHA, Windows build, display geometry, `GetDpiForWindow == 120`, Light/Dark screenshots and operator sign-off. |
| **Track 4 — native 125% DPI and Explorer drag-and-drop** | Check wizard steps, Paths & Folders scrolling and bundle preview in Light and Dark at native 125% scaling. Drop a disposable `.unity3d` from Explorer into and outside the editor workspace, checking Replace/Open/Cancel, locked boxes and Undo. | Record build SHA, display geometry, `GetDpiForWindow == 120`, screenshots and clipping results, Explorer drop outcomes and operator sign-off. Automated hit tests do not verify native Explorer delivery. |
| **Desktop Glossary v4 — Native Windows 125% OS DPI** | GLOSS-V4-DESKTOP (PR #70) superseded v3. Check read-only directory selection/status, default-off and legacy-preference disarming, sparse response review and armed XU003 write guards on Light and Dark at native 125% OS scaling. Earlier GLOSS-01 Tk-scaled observations do not verify v4. | Record exact build, Windows/display geometry and `GetDpiForWindow == 120`, screenshots of Options and AI Prompt/response review, expected/actual clipping and layout, disposable save/guard outcomes and operator sign-off. Actual UnityPy serialization/reload requires a valid disposable bundle. |
| **Issue #46 — Native Windows 125% (120 DPI) OS Display Scaling** | Issue #46 (`MeCab Render-Only Furigana & Dual-Backend Tokenizer` + `DEC-26`, PR #47 · `041bf23f`, Issue #46 closed `#issuecomment-7783328979`) passed local Windows 11 live QA archived at `ImaterialC/Misora-Reference@ea09d458`, but captures ran at native 96 DPI (100% OS display scaling) with Tk scaling `~1.25`. Visually verify Light and Dark theme rendering, alignment, wrapping, scrolling, and clipping on a monitor configured to **native 125% (120 DPI) Windows OS display scaling** across all four surfaces: (1) `Dialogue + Dual` (Above-Kanji Ruby), (2) Bottom Dock `Raw Text` (Above-Kanji Ruby), (3) `All Script + Dual` (Inline Parentheses), and (4) `Options -> MTL & XUAT Settings -> MeCab Furigana`. | Build commit (`95d81e07` or newer), Windows 11 native 125% DPI display geometry (`GetDpiForWindow == 120`), Light/Dark screenshots of `Dialogue + Dual` (Ruby), Bottom Dock `Raw Text` (Ruby), `All Script + Dual` (Inline), and `Options -> MTL & XUAT Settings -> MeCab Furigana`, expected vs actual visual/clipping notes, and operator sign-off. See [MILESTONES.md](MILESTONES.md) and [TEST_DEBT.md](TEST_DEBT.md). |
| **PA-05a — Native Windows 125% DPI & NTFS Symlink** | `PA-05a` (PR #42 · `1906937d`, Issue #40 `#issuecomment-7709850692`) passed Light/Dark live-Tk QA archived at `ImaterialC/Misora-Reference@151831b1`, but captures ran on a 96 native DPI desktop with Tk scaled to ~120 DPI (~125%) and `test_ntfs_symlink` skipped honestly due to Windows unprivileged symlink restriction (`winerror=1314`). Verify `XUAT Cache` pill/tooltips, read-only viewer, paginated `Review` modal, and `Options -> MTL & XUAT Settings` on a native Windows 125% display-scaling monitor, and optionally run `tests.test_pa05a_live_tk::TestCacheTk::test_ntfs_symlink` with Windows Developer Mode or elevated privilege. | Build commit (`95d81e07` or newer), Windows 11 native 125% DPI display geometry (`GetDpiForWindow == 120`), Light/Dark screenshots of `XUAT Cache` card / tooltips / `Review` / read-only viewer / `Options -> MTL & XUAT Settings`, and `test_pa05a_live_tk` output (including `test_ntfs_symlink` pass/skip result). See [MILESTONES.md](MILESTONES.md) and [TEST_DEBT.md](TEST_DEBT.md). |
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

### PA-04 — Live Game Client: SIGNED OFF (2026-12-25)

Project Lead sign-off was reported for the live *Princess Connect! Re:Dive* client on 2026-12-25. PA-04 is graduated from `EXPERIMENTAL`; insertion is modal-free and hazard-adjacent insertion reports a non-blocking toast. Engineering behavior and regression coverage are in [TECHNICAL_SPEC.md](../specs/TECHNICAL_SPEC.md) and [MILESTONES.md](MILESTONES.md).

Every manual result must record:
- exact application version and commit;
- OS version, DPI scale, monitor count/resolution and relevant window state;
- fixture/path context (redact private user paths where necessary);
- numbered reproduction steps and expected versus actual result;
- screenshot/log evidence when relevant;
- operator identity/confirmation and date.

A unit test does not close a manual QA item. When verified, update this file and the corresponding bug/feature record; move resolved defects to [ISSUE_HISTORY.md](../archive/ISSUE_HISTORY.md). Keep only pending checks here.

## SUB-02 live client verification

| Ref | Check | Required evidence |
|---|---|---|
| SUB-02 | Load repacked movie subtitle bundles in the live game client with PrincessRedirector 2.0.0. Check cue text, timing and playback across repeats and overlapping cues. | Build and bundle identity, redirect configuration, observed playback and result. Pending live client sign-off. |
