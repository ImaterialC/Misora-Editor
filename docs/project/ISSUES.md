# Current Issue Ledger

**Snapshot:** `v1.4.15.19` (`STAB-W2-04b`, base `main@b9d716c126a0bd17916ef6a7582c0237d0f55768`) · 2026-12-03 `T-15` `M-4` `on_box_copy()` Box 0 micro-hotfix.
**Owner:** Canonical record for active bugs, prioritized proposals, and pending manual QA. Closed bugs (`T-01..T-04`, `T-08a`), research findings, test debt, deferrals, and milestones live in separate ledgers.

## Evidence and lifecycle
- **Evidence:** `REPORTED`, `SOURCE-OBSERVED`, `CONFIRMED`, `NEEDS-REPRO`, `PROPOSAL`, `DEFERRED`.
- **Lifecycle:** `ACTIVE`, `SUPERSEDED`, `DEFERRED`, `RETRACTED`, `HISTORICAL-REFERENCE`.
- These are separate axes. Repetition is not confirmation.

## Active defects & urgent reports (ordered by priority)

| ID | Priority | Legacy / Note ref | Evidence | Lifecycle | Description / closure criteria |
|---|---|---|---|---|---|
| **T-15** | **P1** | `ITEM-02` (reported on `v1.4.15.11`) | `CONFIRMED` -> `CODE-FIXED / MANUAL-PENDING` (`STAB-W2-04b`) | `ACTIVE` | **External Copy/Paste & file switch corrupts metadata / copies boxes from previous file into active file.** `STAB-W2-04` (`v1.4.15.18` @ `b9d716c1`) fixed hidden Box 0 focus/widget leak, `_selected_boxes` leak, `{-1}` Box 0-only copy, and `safe_clipboard_set` `bool` failure reporting; Windows Manual QA passed `M-1`, `M-2`, `M-3`, `M-5` but failed `M-4` (`on_box_copy()` while active on Box 0 with `_selected_boxes == set()` fell back to `[current_box_idx]`, copying Box 0 + Box 1, and `is_box0_active` forced `include_meta=True` on explicit dialogue selections without `-1`). Hotfixed in `STAB-W2-04b` (`v1.4.15.19`); awaiting Windows Manual QA `M-4` re-check. |
| **T-16** | **P2** | `ITEM-05` (reported on `v1.4.15.11`) | `REPORTED` + `NEEDS-REPRO` (`NOT-FOUND` in `v1.4.15.11` & `v1.4.15.17`) | `ACTIVE` | **Spurious XUAT low-character-count info popup on Save (intermittent).** Exhaustive read-only audit on `v1.4.15.17` (`c15b2b65`) & `v1.4.15.11` (`fd1d34d`) found zero low-char popups on `on_save()`, `_save_document_entry()`, `_sync_modified_boxes_to_xuat()`, or `core/xunity_sync.py` (only `XUAT Translation Conflict` askyesno on C1 conflict; `MIN_UNIQUE_RIGHT_SIDE_CHARS = 6` in `core/xuat_cleanup.py` only populates the `XuatCleanupDialog` Treeview `Classification Reason` cell). Zero code changes made; awaiting Project Lead screenshot, verbatim popup text, or log excerpt. |
| **T-08b** | **P2** | split from `T-08` (`MAP-043`) | `CONFIRMED` + `PARTIAL-QA` (`STAB-W2-03`) | `ACTIVE` | **Snapped half-screen layout (`~960px` / `768px` @ 125% DPI).** `STAB-W2-03` (`v1.4.15.17`) lowered `minsize(720, 620)` and prioritized `action_bar` packing (`7/7` TDD, `88/88` targeted). **Windows Manual QA (`v1.4.15.17` @ `84da761c`, Windows 11, 2 monitors, 100% & 125% DPI, Project Lead):** `M-3=PASS`, `M-4=PASS`, `M-5=PASS` (status bar truncation, Dialogue/All Script switching, unsnap restore verified); `M-1=NOT PASS` and `M-2=NOT PASS` (top header/ribbon layout still overflows and requires post-freeze `T-08` ribbon redesign). Remains `ACTIVE` until `T-08` ships and `M-1..M-2` pass. |

## Active UX & feature proposals (ordered by priority)

| ID | Priority | Legacy / Note ref | Evidence | Lifecycle | Summary / gate |
|---|---|---|---|---|---|
| **T-08** | **P2** | `u-11` | `PROPOSAL` | `ACTIVE` | **Ribbon redesign (unblocks `T-08b` `M-1..M-2`):** stabilize Prev/Next positions; evaluate four rows (Info / View Nav / MTL-AI-Edit / NGUI), including select/lock/count/title/subtitle/char-line/selection controls. View-type label default OFF; Title/Subtitle visibility coupled (hiding Title hides Subtitle; Title-only allowed). Consider removing ribbon Select Box toggle since card checkboxes remain available. Measure impact at 768p / 125% DPI. Requires approved mockup and usability sign-off. |
| **T-17** | **P2** | `ITEM-03` | `PROPOSAL` | `ACTIVE` | **Pre-scan warning & 4-scope selector before Replace All (anti-freeze guard):** currently warning appears only *after* scanning all target files, causing a long freeze if a user unknowingly scans Whole Game / BepInEx. Show a pre-scan warning + scope selector dialog *before* scanning whenever scope is broad (Whole Game / Selected Folder / Opened Files). |
| **T-18** | **P2** | `ITEM-04` | `PROPOSAL` | `ACTIVE` | **Add 4th Replace scope — Current File (active file only):** expose 4 explicit Replace scopes: (1) Current File, (2) Project / Opened Files, (3) Selected Folder, (4) Whole Game / Translation Root. Pairs with `T-17` and `T-22`. |
| **T-19** | **P2** | `ITEM-01` | `PROPOSAL` | `ACTIVE` | **Select All includes Box 0 (metadata) by default:** from a UX standpoint, Select All should include Box 0 without excluding metadata by default. Coordinate with `T-09` tri-state Select All controls. |
| **T-05** | **P3** | `u-01` | `PROPOSAL` | `ACTIVE` | **Path/naming redesign:** rename Project Folder to Game Folder; expose separate Game Folder, RedirectedResources folder, and XUnity.AutoTranslator Text Folder paths; avoid hardcoded framework assumptions (BepInEx/Daring Tact are frameworks; XUnity.AutoTranslator is a plugin). Validate auto-detection and multi-language/multi-framework behavior first. Pairs with `T-22`. |
| **T-22** | **P3** | `ITEM-08` (align with `T-05`) | `PROPOSAL` | `ACTIVE` | **Terminology standardization (`Project` vs `Game`):** reserve `"Project"` strictly for opened files, dirty state, and active `.misora` translation work; use `"Game"` / `"Game Folder"` (final wording to be confirmed in design) for the full Priconne Re:TL / BepInEx translation directory. |
| **T-21** | **P3** | `ITEM-06` | `PROPOSAL` | `ACTIVE` | **Rename `"Apply"` to `"Inject"` for end-to-end `.unity3d` save/patch (`Ctrl+Shift+S`):** clarify binary injection vs ordinary in-editor text apply across menus, buttons, and tooltips. |
| **T-20** | **P3** | `ITEM-07` | `PROPOSAL` | `ACTIVE` | **Batch `"Inject All"` across Project (all opened files):** allow injecting all dirty opened files in one flow. Must show a pre-execution warning dialog listing (a) dirty files to be injected and (b) clean files that will be skipped. |
| **T-06** | **P3** | `u-03a` | `PROPOSAL` | `ACTIVE` | **Separate default Save directories:** remember separate directories for `.misora` project save vs Save/Inject `.unity3d` (`Ctrl+Shift+S`). Confirm UX and persistence semantics. |
| **T-06b** | **P3** | split from `T-06` (`MAP-046`) | `REPORTED` + `NEEDS-REPRO` / `PROPOSAL` | `ACTIVE` | **Close behavior & unified `.misora` Save Project prompt:** verify whether closing (×) closes individual files without offering `.misora` Save Project; propose prompting to save `.misora` project state when closing the last file or window. Requires design sign-off on UX flow and dirty-state semantics. |
| **T-09** | **P3** | `u-12` | `PROPOSAL` | `ACTIVE` | **Explicit Insert Box / Replace Box / tri-state Select All Box controls:** check overlap with shipped S11e controls and `T-19` before suggesting duplicates. |
| **T-10** | **P3** | `u-06` | `PROPOSAL` | `ACTIVE` | **Selected-box card-level visual highlight in All Script:** display alongside active-box highlight (built on `T-03` single-active contract); measure virtualized card-pool impact. |
| **T-07** | **P4** | `u-07` | `PROPOSAL` | `ACTIVE` | **Extend lazy 350 ms tooltips** to selected informative labels/panels: voice cue filename, segment count, Opened Files drawer, Box count, Customize/NGUI Glossary, Search Results, Import from XUAT. Avoid noisy blanket coverage. |

## Deferred proposals (T-11..T-14)

| ID | Priority | Legacy ref | Evidence | Lifecycle | Summary / constraint |
|---|---|---|---|---|---|
| **T-11** | Deferred | `u-03b` | `PROPOSAL` + `DEFERRED` | `DEFERRED` | Read-only Original Data panel beside Raw Commands, preserving original speaker/actor/text as durable reference across save/reopen. Not yet an approved "Master Undo" design. Requires identity, provenance, snapshot persistence, and restore semantics. |
| **T-12** | Deferred | `U-04` / S11b2 | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | XUnity.AutoTranslator sync disk scan/write was recorded at ~2.899 s on 1,814 files / 243k lines and accepted via S11b2 Option A waiver. Async worker IO is deferred; do not promise 0 ms without measurement. Any worker must obey Tk/main-thread and immutable-snapshot rules. |
| **T-13** | Deferred | `u-10` | `PROPOSAL` + `DEFERRED` | `DEFERRED` | Human-readable XUAT-format backup/revert with provenance, source attribution, encoding/fingerprint, path mapping, preview, and selective re-import. Do not confuse datamine and plugin-generated backups. **Track B dependency:** Strictly after `T-11`. |
| **T-14** | Deferred | `u-09` / `u-13` | `PROPOSAL` + `DEFERRED` | `DEFERRED` | GitHub Actions release `.zip` + `.exe` pipeline. Deferred because current `v1.5.0` campaign is cancelled. Reconsider only with a new release charter covering build, signing, licensing, AV, reproducibility, and rollback. |

## Manual revalidation

### D.1 Legacy release-blocker observations — current status must be rechecked
- **Legacy Ribbon Cut report:** legacy user verification on Windows v1.4.0 reported Ribbon Cut reverted after navigation. Current status: `NEEDS-REPRO`; explicit manual Windows test required.
- **Legacy Paste Box report:** legacy user verification on Windows v1.4.0 reported Paste Box did nothing in Dialogue and All Script. Current status: `NEEDS-REPRO`; test both views and Insert/Replace semantics.
- **Q-04.1.2 / Q-04.1.3:** `NEEDS-REPRO`; Project Lead reproduction confirmation needed if still applicable.

### D.2 MANUAL-PENDING
- `T-15` (`STAB-W2-04` `v1.4.15.18` @ `b9d716c1` Windows Manual QA: `M-1`, `M-2`, `M-3`, `M-5` `PASS`; `M-4` `NOT PASS` -> hotfixed in `STAB-W2-04b` `v1.4.15.19`, `M-4` re-check `MANUAL-PENDING`): navigate to Box 0 (`is_box0_active == True`) with empty selection (`_selected_boxes == set()`, e.g. after `Select None` in Dialogue view) and trigger `on_box_copy()` -> verify clipboard receives Box 0 metadata ONLY (never Box 1) and never retains stale File A; also verify explicit dialogue selection without `-1` while standing on Box 0 copies only selected boxes without Box 0 bleed.
- `T-16` (P2): `NOT-FOUND` on source audit (`v1.4.15.11` & `v1.4.15.17`); awaiting Project Lead screenshot / verbatim popup text / `misora_debug.log` if observed again.
- `T-08b` (`M-1..M-2` Win+Left/Right snap-half at 100% & 125% DPI): blocked on post-freeze `T-08` ribbon redesign (`M-3..M-5` already `PASS` on `v1.4.15.17` @ `84da761c`).
- S11c: Ctrl+Z Undo after Import from XUAT following a Quick Edit change.
- S11d Q-08: post-import Synopsis Undo/Redo.
- S11d Q-11: DeepL Globe check on the DeepL card and while Box 0 is active.
- Import from XUAT smoke test on `BepInEx\Translation\en\Text` or the approved equivalent real local layout.
- Ribbon Cut after navigation and Paste Box in both Dialogue and All Script views.
- Q-04.1.2 / Q-04.1.3 Project Lead reproduction confirmation.

Manual results must record exact version, OS/DPI, steps, expected vs actual, fixture/path context, and operator confirmation. Unit tests alone do not close manual QA.

## Triage contract
No issue in this ledger authorizes implementation. A new task requires exact baseline, scope, evidence/repro, affected symbols/tests, acceptance criteria, rollback, and explicit Project Lead approval. Track B is unscheduled; "deferred" does not mean automatically queued.

## Related ledgers
- [Test debt](TEST_DEBT.md)
- [Deferrals](DEFERRALS.md)
- [Roadmap and watch list](ROADMAP.md)
- [Research/audit findings](../research/POST_T04_AUDIT.md)
- [Closed issue history](../archive/ISSUE_HISTORY.md)
- [Binding decisions](DECISIONS.md)
