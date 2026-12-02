# Current Issue Ledger

**Snapshot:** `main@84da761cd5133a89e82fb72224a1e01f6ea15b60` · `v1.4.15.17` · extracted from the pre-split ledger.
**Owner:** This file is the canonical record for current reports, proposals, and manual QA. Research findings, test debt, deferrals, milestones, and closed bugs have separate ledgers.

## Evidence and lifecycle
Evidence: `REPORTED`, `SOURCE-OBSERVED`, `CONFIRMED`, `NEEDS-REPRO`, `PROPOSAL`, `DEFERRED`.
Lifecycle: `ACTIVE`, `SUPERSEDED`, `DEFERRED`, `RETRACTED`, `HISTORICAL-REFERENCE`.
These are separate axes. Repetition is not confirmation.

## Active confirmed issue
| ID | Legacy ref | Evidence | Lifecycle | Description / closure criteria |
|---|---|---|---|---|
| **T-03** | `u-05` | `CONFIRMED` + `ROOT-CAUSE: SOURCE-OBSERVED -> CODE-FIXED / MANUAL-PENDING (STAB-W2-01)` | `ACTIVE` | **Report:** Pin in All Script turns speaker jumps into multi-select, leaving orphaned purple highlight cards. **Windows 8 reproductions (4 screenshots) on `v1.4.15` @ `3edf43e`, Windows 11 `10.0.26100.6725`, `1920x1080` 100% DPI, Project Lead.** RAW observations (Dialogue → All Script then back): (i) Initial Dialogue → All Script switch renders 1 active card cleanly. (ii) Switching Dialogue and back clears accumulated highlights. **Repro 1:** `#004` active/white, `#003`/`#005`/`#007` orphaned purple. **Repro 5:** `#003` active/white, `#002`/`#004`/`#005`/`#006` orphaned purple. **Repro 6/7:** Clicking `#003` then `#006` turns ONLY the immediately-previous active `#003` white while earlier orphans `#002`/`#004`/`#005` remain purple. **Repro 8:** Shortcuts navigate `#006..#010` purple with Pin OFF & Select Box OFF while `[ ]` checkbox stays empty. **Root cause (`SOURCE-OBSERVED`, `MAP-040` / `MAP-041`):** `_selected_boxes` hypothesis **DISPROVEN** (Select Box ops do not drive card `highlight_bg`). Primary cause (`MAP-040`): `on_next_box`, `on_prev_box`, `_navigate_pinned_speaker`, and `_jump_to_speaker` mutated `current_box_idx` / `is_box0_active` *before* calling `_focus_continuous_box()`, so `_set_as_active_card(old_idx, new_idx)` received `old_idx == new_idx` and skipped un-highlighting the previous card. Secondary cause (`MAP-041`): `_layout_as_visible_cards(force_rebind=False)` did not re-sync visual active state on reused pool cards. **Code-fixed in `STAB-W2-01` (`v1.4.15.15`, `2026-12-02`):** added `_as_highlighted_idx` tracker, data-driven `_sync_as_active_highlight(force_box0=False)` single-sweep enforcer, `_layout_as_visible_cards` Box 0 transition check & `else:` pool-card visual re-sync, `on_toggle_lock_current_box` sync, and 6 lifecycle resets; verified by `tests/test_stab_w2_01_t03_all_script_highlight.py` (`7/7 PASS`, targeted `51/51 OK`). Remains `ACTIVE` (`MANUAL-PENDING`) pending Windows manual QA `M-1..M-6` sign-off. |

## Active proposals (T-05..T-10)
| ID | Legacy ref | Evidence | Lifecycle | Summary / gate |
|---|---|---|---|---|
| **T-05** | `u-01` | `PROPOSAL` | `ACTIVE` | Path/naming redesign: rename Project Folder to Game Folder; expose separate Game Folder, RedirectedResources folder, and XUnity.AutoTranslator Text Folder paths; avoid hardcoded framework assumptions. BepInEx/Daring Tact are possible frameworks; XUnity.AutoTranslator is a plugin, not a framework. Validate auto-detection and multi-language/multi-framework behavior first. |
| **T-06** | `u-03a` | `PROPOSAL` | `ACTIVE` | Remember separate default Save directories for `.misora` project save vs Save/Patch Bundle (`Ctrl+Shift+S`). Confirm UX and persistence semantics. |
| **T-06b** | (split from T-06) | `REPORTED` + `NEEDS-REPRO` / `PROPOSAL` | `ACTIVE` | **Close behavior:** Current close (×) closes individual file without offering `.misora` Save Project — `REPORTED + NEEDS-REPRO` (verify whether this is current behavior). **Unified `.misora` Save Project prompt on close:** `PROPOSAL` — if closing the last file or the window, prompt to save the `.misora` project state. Requires design sign-off on UX flow and dirty-state semantics. |
| **T-07** | `u-07` | `PROPOSAL` | `ACTIVE` | Extend lazy 350 ms tooltips to selected informative labels/panels: voice cue filename, segment count, Opened Files drawer, Box count, Customize/NGUI Glossary, Search Results, Import from XUAT. Avoid noisy blanket coverage. |
| **T-08** | `u-11` | `PROPOSAL` | `ACTIVE` | Ribbon redesign: stabilize Prev/Next positions; evaluate four rows (Info / View Nav / MTL-AI-Edit / NGUI), including select/lock/count/title/subtitle/char-line/selection controls. View-type label default OFF; Title/Subtitle visibility is coupled (turning Title off also hides Subtitle, Title-only remains allowed). Consider removing ribbon Select Box toggle because card checkboxes remain available and can be hidden in View. Measure impact at 768p / 125% DPI. Requires approved mockup and usability sign-off. |
| **T-08a** | (split from T-08/`BUG-39`/`FEAT-04` / `BUG-UI-TOOLTIP-CLIP-01`) | `CONFIRMED` + `ROOT-CAUSE: SOURCE-OBSERVED` | `ACTIVE` | **ToolTip screen-edge clamping: `QA-VERIFIED` (`10/10` TDD `PASS` in `504` suite + Windows Manual QA `M-1..M-6` `PASS`, commit `215bfe8`; symbol index regenerated at `8488fe1`).** Root cause: `ToolTip.show_tip()` (`misora.py`) called `wm_geometry(f"+{x}+{y}")` before packing/measuring tooltip dimensions and without clamping to monitor work-area bounds (`lbl_char_overflow` 702×34px clipped off right edge when maximized at 100%/125% DPI). Fixed (`92	3	misora.py`, `24,001` lines): added `_get_work_area()` (Win32 `MonitorFromPoint`/`GetMonitorInfoW` via `WinDLL("user32", use_last_error=True)` with explicit `ctypes` prototypes + Tk primary-screen fallback, zero DPI mutation) and updated `ToolTip.show_tip()` (`withdraw()` → pack → `update_idletasks()` → 4-edge clamp & bottom flip → `wm_geometry` → `deiconify()`). Protected by `tests/test_t08a_tooltip_clamping.py` (`7` Probes + `3` Guards, `10/10 OK`; full suite `504 = 461 PASS + 35 SKIP + 6 FAIL + 2 ERROR`, `0` new regressions). **Windows Manual QA (`M-1..M-6`):** `PASS` at `100%` & `125%` DPI and dual-monitor setup (`M-5` verified on 2 monitors, Project Lead; screenshots archived in `D:\Reference\Misora-Reference`). **Main-window geometry sub-item (`MAP-042`, `MAP-044`):** `CODE-FIXED / MANUAL-PENDING (STAB-W2-02, 2026-12-02)` — signed `+-N` parsing, monitor center work-area clamping, post-`deiconify()` `_clamp_window_to_work_area()`, `_save_user_prefs()` minimized/degenerate guard, and Win64 `HMONITOR` delegation via `_get_work_area()`; verified by `test_stab_w2_02_t08a_geometry_win64` (`8/8 PASS`). Remains `ACTIVE` (`MANUAL-PENDING`) until Windows dual-monitor/DPI manual QA `M-1..M-6` sign-off. |
| **T-08b** | (split from T-08/snapped layout) | `CONFIRMED` + `ROOT-CAUSE: SOURCE-OBSERVED -> CODE-FIXED / MANUAL-PENDING (STAB-W2-03)` | `ACTIVE` | **Snapped half-screen layout (`~960px` / `768px` @ 125% DPI, `MAP-043`).** Confirmed on `v1.4.15` @ `3edf43e`, Windows 11 `10.0.26100.6725`, `1920x1080`, Project Lead. **Root cause (`SOURCE-OBSERVED`):** `MisoraApp.minsize(980, 620)` forced `946x720` / `768x720` back to `980px`, and `_build_status_bar()` packed `lbl_status` (unbounded `reqwidth` on 200-char messages) and `cb_sync_xuat` ahead of `btn_revert`/`btn_save`, pushing right controls off-screen. **Code-fixed in `STAB-W2-03` (`v1.4.15.17`, `2026-12-02`):** lowered `minsize(720, 620)` (honoring `h_paned` `602px` floor), packed `btn_save -> btn_revert -> cb_sync_xuat` (`side="right"`) before `lbl_status` (`side="left", fill="x", expand=True`, `width=1, anchor="w"`), preserved `gd_header` Row 1 (`test_v15_s04` invariant) and `T-08` Feature Freeze; verified by `tests/test_stab_w2_03_t08b1_narrow_reachability.py` (`7/7 PASS`, targeted `88/88 OK`). Remains `ACTIVE` (`MANUAL-PENDING`) until Windows snap-half QA `M-1..M-5` sign-off. |
| **T-09** | `u-12` | `PROPOSAL` | `ACTIVE` | Explicit Insert Box / Replace Box / tri-state Select All Box controls. Check overlap with shipped S11e controls before suggesting duplicates. |
| **T-10** | `u-06` | `PROPOSAL` | `ACTIVE` | Selected-box card-level visual highlight in All Script, alongside active-box highlight; measure virtualized card-pool impact. |

## Deferred proposals (T-11..T-14)
| ID | Legacy ref | Evidence | Lifecycle | Summary / constraint |
|---|---|---|---|---|
| **T-11** | `u-03b` | `PROPOSAL` + `DEFERRED` | `DEFERRED` | Read-only Original Data panel beside Raw Commands, preserving original speaker/actor/text as durable reference across save/reopen. Not yet an approved "Master Undo" design. Requires identity, provenance, snapshot persistence, and restore semantics. |
| **T-12** | `U-04` / S11b2 | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | XUnity.AutoTranslator sync disk scan/write was recorded at ~2.899 s on 1,814 files / 243k lines and accepted via S11b2 Option A waiver. Async worker IO is deferred; do not promise 0 ms without measurement. Any worker must obey Tk/main-thread and immutable-snapshot rules. |
| **T-13** | `u-10` | `PROPOSAL` + `DEFERRED` | `DEFERRED` | Human-readable XUAT-format backup/revert with provenance, source attribution, encoding/fingerprint, path mapping, preview, and selective re-import. Do not confuse datamine and plugin-generated backups. **Track B dependency:** Strictly after `T-11`, which provides the persistent snapshot model, capture-time provenance, and durable non-uid key required for reliable backup/restore identity. |
| **T-14** | `u-09` / `u-13` | `PROPOSAL` + `DEFERRED` | `DEFERRED` | GitHub Actions release `.zip` + `.exe` pipeline. Deferred because current v1.5.0 campaign is cancelled. Reconsider only with a new release charter covering build, signing, licensing, AV, reproducibility, and rollback. |

## Manual revalidation
### D.1 Legacy release-blocker observations — current status must be rechecked

- **Legacy Ribbon Cut report:** legacy user verification on Windows v1.4.0 reported Ribbon Cut reverted after navigation. Current v1.4.15 status: `NEEDS-REPRO`; explicit manual Windows test required.
- **Legacy Paste Box report:** legacy user verification on Windows v1.4.0 reported Paste Box did nothing in Dialogue and All Script. Current v1.4.15 status: `NEEDS-REPRO`; test both views and Insert/Replace semantics.
- **Q-04.1.2 / Q-04.1.3:** `NEEDS-REPRO`; Project Lead reproduction confirmation needed if still applicable.

### D.2 MANUAL-PENDING

- S11c: Ctrl+Z Undo after Import from XUAT following a Quick Edit change.
- S11d Q-08: post-import Synopsis Undo/Redo.
- S11d Q-11: DeepL Globe check on the DeepL card and while Box 0 is active.
- Import from XUAT smoke test on `BepInEx\Translation\en\Text` or the approved equivalent real local layout.
- Ribbon Cut after navigation and Paste Box in both Dialogue and All Script views.
- Q-04.1.2 / Q-04.1.3 Project Lead reproduction confirmation.
- `STAB-W2-01` (`T-03` `M-1..M-6`), `STAB-W2-02` (`T-08a` `M-1..M-6`), and `STAB-W2-03` (`T-08b` `M-1..M-5` Win+Left/Right snap-half at 100% & 125% DPI).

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
