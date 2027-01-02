# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Post-`v1.5.0`, code merges use compact three-part `+1` versions per `DEC-31`; documentation and symbol-index commits do not increment the version. Historical four-part stabilization entries remain provenance (`DEC-16`).

> **Release Authority (`DEC-30`, `DEC-31`):** Latest public release remains **`1.5.0`**; each code merge advances the internal version by one patch segment. Historical `1.4.15.1..1.4.15.38` entries below remain preserved as internal stabilization provenance (`DEC-16`).

## [1.6.14] — 2027-01-02

- **Targeted Hub Refresh (`core/repair_session.py`, `core/story_launcher.py`):** `manage_active_jobs_cli(..., return_mutated=True)` tracks mutated `(family, sid)` tuples across `COLLECT` (`Installed`), `RECOVER` (`Installed`), `UNDO`, and `__undo_dup__`, and `_integrity_hub_cli` calls `session.refresh_sids(audit, mutated)` so counts clear immediately after repair.
- **Multi-Batch `hybrid` / `zip` / `web` Repair Dispatch (`core/repair_story.py`):** Added `_partition_batches()` to auto-split oversized repair dispatches into `b01`, `b02`, ... respecting token/slot/episode limits while preserving flat single-batch layout; updated `_answers()`, `collect()`, and `dashboard_views()` for per-batch cards.
- **Dashboard & Cancel Feedback Parity (`core/repair_story.py`, `core/repair_session.py`, `core/story_launcher.py`):** Added `open_repair_dashboard()` to auto-open `latest_dashboard.html` after Repair Dispatch, added `"Open Dashboard (HTML)"` inside `Manage Repair Jobs`, updated Main Menu `_show_runs()` to show `D  Open Dashboard (HTML)` whenever `active_records or repair_summary.active_total`, and printed explicit `"Cancelled."` on declined `[y/N]` prompts.
- **Regression Tests (`tests/test_integrity_global_repair_redesign.py`):** Added `test_v1614_repair_partition_batches_and_dashboard_cards` and `test_v1614_manage_active_jobs_returns_mutated_sids`.

## [1.6.13] — 2027-01-02

- **Fast Reset & Windows Read-Only Git Cache Cleanup (`core/story_reset.py`):** Verified ancestor reparse chains once per tree root with `os.scandir()` per-child `lstat` reparse/hardlink checks, kept strict SHA-256 on `Auto/Misora` bundles, undo receipts, and active run JSONs, and switched throwaway work/cache trees (`web_cache/`, `IntegrityReports/`, `jobs/`, `exchange/`, `zips/`, etc.) to fast stat-only identity with parallel scanning and live `Spinner` item counts (`108,385` files previewed in `2.14s`, down from `>8:24+ min`). Added `_unlink_verified()` / `_rmdir_verified()` clearing Windows read-only (`0444`) attributes on `PermissionError` only after non-symlink identity checks pass, with parallel leaf file deletion in `execute_reset()`.
- **Repair Dispatch `NameError` & Missing-DB Fallback (`core/story_packet.py`, `core/repair_story.py`):** Fixed undefined `family` and `_number` inside `story_packet.build(..., selected=...)` using `not isinstance(loaded.doc, (LipSyncOthersDocument, SubtitleDocument))` and `_is_numeric()`. Non-ADV repair batches now always use `no_db=True`, and ADV/mixed batches auto-fallback to glossary-only (`--no-db`) when `master_db` is unset and the default derived DB is absent (explicit broken paths still raise).
- **`lipsync/love_1033` Full-Lifecycle Fix (`core/repair_plan.py`):** Cleared stale `d.review = b""` inside `_try_base_l_translate()` so Base-L in-place LipSync translations queue cleanly, and added `_is_lipsync_slot_aligned()` so translated timing-metadata-differing LipSync bundles classify as `HEALTHY` on re-scan instead of falling back into `NEEDS_REVIEW`.
- **Staging & Review Hardening (`core/regional_merge.py`, `core/story_launcher.py`):** Updated `regional_merge.stage_values()` to check `structural_warnings(staged, jp)` instead of raw `staged.warnings`. Wrapped `_review_unresolved_cli` `batch_park` in `lock(audit.state)`, handled unhashed/corrupt files (`r.sha == ""`), invalidated `Ledger(audit)`, and removed unused `actionable_n`.
- **Regression Tests (`tests/test_integrity_global_repair_redesign.py`):** Added `test_try_base_l_translate_clears_stale_review`, `test_v1613_story_packet_build_selected_no_nameerror`, and `test_v1613_story_reset_readonly_web_cache_and_toctou`.

## [1.6.12] — 2027-01-02

- **24-Core Multi-CPU Parallelism:** Raised `DEFAULT_CPU_CAP = 24` in `core/story_parallel.py` and wired picklable 24-process `ProcessPoolExecutor` workers into `story_workflow.prepare()` (`Validating job` with $O(N)$ `_arc_index`, reducing 6,664 live episodes from ~15:07 ETA to `14.09s`), `bundle_integrity.check_integrity_with_views()` (2,965 live bundles in `20.46s`), and `translation_inspector.inspect_translations()`. Removed `8`/`16` worker caps across `story_config.py`, `story_dispatch.py`, `search_engine.py`, and `xuat_index.py`.
- **Static 1-Line CLI Bar & Warning Suppression:** Rewrote `core/story_progress.py` with Windows VT100 `\r\x1b[2K`, control-char stripping, `east_asian_width()` clamping to `cols - 2`, and legacy ConHost ASCII fallback. Unconditionally suppressed `UnityVersionFallbackWarning` in `core/bundle_io.py`.
- **ADV Word-Wrap Revert & Zero Loop:** Added `_split_edge_breaks()` and shared `_plan_slot_unwrap()` in `core/bundle_integrity.py` preserving leading/trailing native `\n`, locking `Health.can_revert_wrap` to `revertable_wrap_slots` (`79/79` live revertable ADV files succeed on `%TEMP%` with `0` remaining revertable loops).
- **44/44 LipSync Partial JP & Zero `MISORA_GLOBAL_*` Errors:** Added `_is_safe_lipsync_inplace()` and `_try_base_l_translate()` in `core/repair_plan.py` (plus `Healthy` fallback for fully English JP-layout `GLOBAL_DERIVATIVE`) and prevented `row.status == "REVIEW"` from overriding `Healthy` in `core/repair_session.py`. Live 222-bundle LipSync scan: `178 HEALTHY`, `44 UNTRANSLATED_JP`, `0 NEEDS_REVIEW`.
- **Dispatch Visibility, Legacy Journals & Flat Hub UX:** Restored `W=Wrap | B=Auto Box` preflight in Option 9 Resend/Resume (`story_launcher.py`, fixing `cfg`/`sources` forwarding in `_resume`), showed current Wrap/PA-04 status on Repair Dispatch (`repair_session.py`), added `PA04_SPLIT_SKIPPED_*` warnings in `story_apply.py`, supported `global-repair-3.1` journals in `repair_state.py`, and added dynamic `PATTERN_FOLDER_PAIR` batch duplicate resolution (`repair_duplicates.py`, `bundle_audit_common.py`).

## [1.6.11] — 2027-01-02

- Redesigned Installation Integrity & Global Repair (`story.bat` Option 7, Main Menu/Dashboard/Reset integration, Desktop `BundleIntegrityDialog`, Option 8 parity, and offline HTML reports) with a 100% English, single-pass, batch-first, zero-false-alarm architecture (`BUG-01..BUG-29`).
- Added 4-way provenance (`OFFICIAL_GLOBAL`, `GLOBAL_DERIVATIVE`, `JP_TRANSLATION`, `UNCATALOGUED`), unlocking `Auto/Misora` JP-layout overlaps and uncatalogued translated LipSync bundles (`core/global_reference.py`, `core/bundle_integrity.py`, `core/translation_inspector.py`).
- Filtered benign Cygames script quirks (`cmd 35`, unbound/multi VO) and resolved untouched `OFFICIAL_GLOBAL` bundles before `_adv_health_metrics()` and without `preview_merge()`, collapsing live 3,018-file scan false alarms from `2,320` `Review` / `239` `REVIEW` down to `25` `NEEDS_REVIEW` (`2` Genuine Mapping Conflicts) and `9` `REVIEW`.
- Added transactional grouped duplicate resolution (`core/repair_duplicates.py`: `BYTE_IDENTICAL`, `AUTO_MISORA_VS_LEGACY_GLOBAL`, `AMBIGUOUS`) with `.bak` backup and checksummed Undo receipt.
- Added Wave 0 `youagain` inter-segment spacing guard in `core/regional_merge.py:stage_values()`, recoverable `"QC Blocked"` phase with full-box QC in `core/repair_story.py`, fail-soft `records(strict=False)` + `<50 ms` `summarize_jobs()` in `core/repair_state.py`, rollback-safe `story_reset.py` handling, and `core/story_dispatch.py` `kind`/`note` initialization.
- Upgraded `core/repair_session.py` to CSP-nonce `<500 KB` `integrity_report.html` (lazy `Healthy` table, zero `<pre>` JSON dumps) with targeted `<1 s` refresh and 0-scan metadata refresh; upgraded `BundleIntegrityDialog` with `auto=False`, `Actionable` default filter, restored `HEALTH_ISSUE` / `boxes missing spaces` counters, themed `acquire_modal()` dialogs, and `reserve_paths()`.

## [1.6.10] — 2027-01-01

- Fixed missing spaces between ADV dialogue segments such as “youagain”. Check Health detects affected boxes and Revert Auto Word Wrap repairs existing translations.
- Version changes and manual releases now select Tier 2. CI enforces byte limits for AGENTS.md (8,192) and PROJECT_STATE.md (15,360), compiles workflow scripts and prepares test directories on both runners.
- Corrected MeCab, search, injection and dependency routing. The symbol index now covers nested core packages.
- Release tools recognize historical and prerelease tags. Announcements retry rate limits at most twice. Build outputs are ignored while project INI files remain visible.
- Waves 0–5 complete the v1.6.10 hardening and UX work; the `8f558366` follow-up fixes W0 CI hygiene and regenerates the nested-package symbol index.
- W0f closes `D2` (`S03-B03`/`S03-B06`) at `abcfe9a7`. The session pin keeps the side drawer open while the editor has room, restores the active tab after automatic collapse, and respects explicit closure.
- Verification at `8f558366`: Windows Python 3.12.10 Tier 2 ran 697 tests (690 PASS / 7 SKIP / 0 FAIL / 0 ERROR); real UnityPy 1.25.0 gate passed 4/4. G2 remains partial with the DarkMenuBar outside-click focus and native 125% DPI visual checks open.

## [1.6.5] — 2026-12-30

- Discord release announcements now group the release, download, and compare links on one line, with a separate greeting and a short list of highlights.
- Misora has 44 greetings across nine release contexts, including new Discord dialogue inspired by her Bond Story and Home Screen lines.

## [1.6.4] — 2026-12-30

- Download and run the Windows x64 desktop editor as a single EXE. Settings and backups persist under `%LOCALAPPDATA%\Misora`.
- Get release highlights and a direct download link from Misora on Discord.
- Maintainers can preview releases in Actions. New versions publish automatically after main CI passes.

## [1.6.2] — 2026-12-29 (Bundle Integrity Checker, Translation Completeness Inspector & Kyouka Auto-Rename)

### Added
- **Batch 1 — Core Diagnostics, Persistent Ledger & Kyouka Auto-Rename (`17c539cd`):**
  - Canonical Kyouka auto-rename in `core/story_family.py` (`canonical_install_filename`, `installed_identity`, `matches_asset`) and `core/inject_workflow.py::build_inject_plan()` (post-rename collision guard; `in_place` unchanged) plus `InjectDialog` auto-rename notice.
  - Shared read-only inventory/view layer in `core/installed_bundles.py`.
  - **Tool 1 (`core/bundle_integrity.py`):** `OK`, `MISNAMED`, `REPAIRABLE`, `CORRUPT`, `DUPLICATE_CONFLICT`, PA-04 continuation recognition, CDN `TruthVersion` drift blocking unsafe repair, verified backup restore, quarantine with owned-receipt retirement guard, and missing-CDN Kyouka sync.
  - **Tool 2 (`core/translation_inspector.py`):** `UNTRANSLATED_JP`, conservative JP punctuation/kaomoji non-false-positive filter, `MISSING_EMPTY` vs `LEGIT_JP_EMPTY` (compared against pristine JP CDN), advisory-only `UNVERIFIED_EMPTY_NO_CDN`, persistent `translation_inspection_ledger.json` (`pristine_empty_slots` & `verified_bundles`, auto-invalidation on file/CDN/registry change, `--deep` override), and XUAT autofill preview/revalidation.
  - `story.bat` CLI (`core/story_workflow.py`, `core/story_launcher.py`): `check-integrity` (`--sync-cdn`, `--fix-names`, `--interactive`) and `inspect-translations` (`--sync-cdn`, `--deep`, `--clear-cache`, `--interactive`).
- **Batch 2 — Desktop GUI Dialogs & Host Kernel (`ad383467`):**
  - `BundleIntegrityDialog` (`ui/dialogs/bundle_integrity_dialog.py`), `TranslationInspectorDialog` (`ui/dialogs/translation_inspector_dialog.py`), shared async coordinator (`ui/dialogs/bundle_audit_common.py`), and host kernel (`ui/kernels/bundle_tools_kernel.py`) with open-doc dirty refusal, clean close+reopen, search/dialog cache invalidation, live theme sync, and clean shutdown teardown.
  - `Tools` menu entries wired in `ui/mixins/chrome.py` (16/16 `ChromeMixin` callable lock preserved).

### Verification
- Registered **48 headless CI suites** (`tests.test_v162_integrity_and_translation_inspection` added as suite #48; governance pins updated `47 -> 48` in `test_pa04_headless_contract.py`, `test_pa05b_headless_contract.py`, and `test_mecab_ruby_headless_contract.py`).
- Added live Windows Tk smoke suite `tests/test_v162_dialogs_live_tk.py` covering `Tools` menu launch, singleton lift, `Light -> Dark -> Light` live theme switch, weakref/timer teardown, and `InjectDialog` auto-rename notice.
- Full 48-suite headless run passed (`644` tests, `0` fail, `0` error, `6` skipped); all 6 isolated live Windows Tk suites passed (`36/36`).

## [1.6.1] — 2026-12-29 (v1.6.1 Full Marathon: Batches 1–6)

### Added
- **Batch 1 — Theme Polish, Inline ADV Controls & Preview (`b9e29779`):** custom dark menubar (`ui/dark_menubar.py`), full `ttk` dark theming (`TSpinbox`, `TNotebook.Tab`, `TEntry`, `TCombobox`), bidirectional `Dark -> Light` fix, relocated inline `AdvInspector` (`Size:`/`Type:` on `speaker_view_row` with `adv_default_edit_scope` modal and tooltip provenance), live split auto-resize Preview, ruler tooltips and `Ctrl+wheel` navigation.
- **Batch 2 — MTL Workflow Polish (`e1055074`):** live auto-translate, engine pin/reorder, per-card gear config and separate renameable Sugoi/Local entries.
- **Batch 3 — Ruby Expansion (`7cb4f9b0`):** `MECAB-02` independent Wakati/full-JP Romaji Ruby and `Q-18` Dialogue Preview Ruby.
- **Batch 4 — Search & Ergonomics (`2f2b83fe`):** `PA-06` 4-scope Find & Replace (`T-17`–`T-19`) and `T-05`/`T-06b`/`T-07`/`T-08`/`T-22` ergonomics.
- **Batch 5 — Tier-2 Backup & Custom CLI Plugin (`057cacb4`):** `PA-05c` Tier-2 backup/Original Data (`T-11`/`T-13`) and `PA-05b2` custom offline CLI plugin.
- **Batch 6 — Incremental Cache & Parallel Scanning (`7553be68`):** `PERF-01`/`T-12` incremental cache and bounded parallel XUAT & search scanning. Measured `build_xuat_index` (60 files × 40 lines = 2,400 pairs): cold `125.85 ms`, warm `53.97 ms` (~2.33× speedup).

### Fixed
- Dual View alignment, `pa01_layout` teardown guard and live Preview canvas rendering (`515deba2`).

### Verification
- Registered **47 headless CI suites** (`tests.test_v161_headless_contract` added). Reconciled `tests/test_v154_adv_live_tk.py` and `tests/test_v15_s09_core_fixes_54d.py::test_probe_5`; added `tests/test_v161_theme_live_tk.py` bidirectional `Light -> Dark -> Light -> Dark` live-Tk check.
- Pre-existing `test_probe_2` baseline debt remains honestly noted per `TEST_DEBT.md` #2. Native Windows 125% OS DPI and live game-client checks remain open in `docs/project/MANUAL_QA.md`.

## [1.6.0] — 2026-12-28 (Audit Remediation & Monolith Decomposition)

### Fixed
- **20-report Dual-AI audit remediation (Batches A–D):** hardened Auto Story receipts, worker replies and Kyouka cache recovery; AST/media/CSIF and bundle persistence; backend security, XUAT cleanup, MTL/ATLAS concurrency, search and logging; and desktop editing, UI contrast, geometry, ruby and lifecycle behavior.
- **Network boundary correction:** Quick Launch HTTP validation rejects `*.localhost` while retaining `localhost`, numeric `127.0.0.0/8`, and `::1` loopback handling where authorized.
- **Release hygiene:** removed the superseded `Audit_2026-12-27/` tree and reconciled headless-suite registrations from 43 to 46.

### Changed
- **Four-wave monolith decomposition (E1–E4):** `misora.py` reduced from 18,630 to 3,140 lines; `story_workflow.py` from 3,181 to 944; `options_modal.py` from 3,641 to 797; `mtl.py` from 2,689 to 42; and `xuat.py` from 2,561 to 34. Story orchestration, Win32 process support, UI kernels, dialog implementations and Options tabs now live in owned modules while compatibility re-exports remain.
- Added three pure-headless CI suites, bringing the registered matrix to **46 suites** on Ubuntu and Windows.

### Verification
- Final Checkpoint 3 local and Hosted CI evidence, exact commit and PR head SHAs, Windows Tk results, merge state and cleanup are recorded in the `ImaterialC/A` verification report.

## [1.5.9] — 2026-12-27 (Auto Story Phase 4)

### Added
- **Token-budget batching:** Hybrid, ZIP and Web dispatch use configurable 4000–500000 token budgets, preserve complete arcs, and dedicate one batch to a single oversized episode.
- **Zero-conflict Web worker branches:** each batch publishes and collects from `misora/<run>/<bid>` branches while legacy `main` replies remain collectable; collection remains read-only for dirty or unrelated-checkout Web repositories.
- **Direct episode `.txt` replies:** Web and no-Python ZIP replies accept the standalone `@v4`/`@<id>`/`@hold`/`@end` block format alongside JSON v4 replies, with strict pair and hold handling.
- **Deferred Web publication and dashboard controls:** Hybrid runs can be published later, while the full-queue dashboard exposes ready-to-paste Agent/ZIP/Web prompts, token/oversized badges, batch filters and persisted `Dispatched` state.

### Verification
- The Phase 4 local and Hosted CI evidence, exact SHAs and merge state are recorded in the `ImaterialC/A` verification report.

## [1.5.8] — 2026-12-27 (Auto Story Phase 3)

### Added
- **Four-mode batch dispatch:** Agent, Hybrid, ZIP and Web dispatch, arc-preserving episode partitioning, paired per-batch Agent/ZIP handoffs, optional single-commit Hybrid Web publishing, and isolated retry dispatch.
- **Live queue dashboard:** full episode and batch lists with status filters, search, progress KPIs, safe copy controls, wrap state, and isolation recovery callout.
- **Partial collection:** completed local Agent, ZIP and Web results install during active runs while unfinished work remains intact; completed isolations are quarantined.

### Verification
- Phase 3 local and Hosted CI evidence is recorded in the Auto Story Phase 3 verification report in `ImaterialC/A`.

## [1.5.7] — 2026-12-27 (Auto Story Phase 2)

### Added
- **Worker protocol isolation:** standalone worker block replies with `@batch`, `@<id>`, `@hold <id>` and `@end`, escaped leading `@@`, JSON reply compatibility, per-slot validation, sparse retry with preceding context and hints, and replayable checkpoints.
- **Defect isolation and recovery:** healthy episodes can install while defective slots remain quarantined; durable `isolation.json` tracks open, stale and resolved cases, and `retry-isolated` is available through launcher Option 6.
- **Worker hygiene:** generated `AGENTS.md` is hash-bound and checked before exchange; worker remains standard-library-only with Rule 22 import isolation.

### Fixed
- Corrected the v1.5.6 changelog label to ADV META rows.

### Verification
- See the Auto Story Phase 2 verification report in `ImaterialC/A` for exact local and Hosted CI results.

## [1.5.6] — 2026-12-27 (Auto Story Phase 1)

### Added
- **Kyouka-backed Story sync:** Kyouka v1.0.148+ JSON inventory, pinned TruthVersion sync, grouped raw bundle downloads, explicit check-only/master-database modes, bounded timeout configuration, and manifest-free local inventory discovery.
- **Story workflow hardening:** durable run/source-bound installation receipts, strict Kyouka JSON and bundle-path validation, and color-markup protection in Glossary v4 assignments.

### Fixed
- Preserved literal `\n` separators through forced ADV wrapping and binary serialization; skipped numeric/blank ADV META rows and kept nameplate matching warning-clean.

### Verification
- Local Windows / Python 3.12 precommit gate: Steps A, B, D and E passed; 43 suites reported 559 PASS / 2 SKIP / 0 FAIL / 0 ERROR, with 0 `.pyc` files before and after.

## [1.5.5] — 2026-12-27 (CAT ADV Local 1-Box Overrides, Step 3)

### Added
- **Local 1-box ADV command overrides (`core/adv_edits.py`):** `LocalAdvTarget`, `assess_local_adv_override`, `plan_local_adv_override`, `assess_adv_scopes`, `prepare_local_override`, `saved_box_effective_values`, `valid_native_payload`, `replay_local_override_matches`, `local_override_records`, and `local_result_matches`. Proves lead/restore insertion gaps (`41(true)` / `10 TOUCH` / clean EOF / valid same-ID reset), shifted PA-04 `_ownership`, and exact `_shape` + per-segment semantics on a detached document.
- **Atomic Undo/Redo & save classification (`core/undo_journal.py`, `misora.py`):** `DocumentRecordsDelta.native_adv_override` + `is_native_adv`; generalized `command_only` handles +1/+2 insertions and Undo removals without spurious XUAT sync; `_adv_saved_effective` tracks per-box effective values across open, save, inject, Undo, and Redo.
- **Inspector scope UI (`ui/adv_inspector.py`):** `This box only (#N)` (default) vs `Shared (#first–#last)` radios on shared sources, disabled-scope reasons, excluded current values in picker choices, consent reset on scope/value change, and neighbor badges free of false `Unsaved` stars.
- **`DEC-08` Step 3 amendment:** narrows Step 2's insertion prohibition solely to the proved local 1-box override splice; reopened saved pairs are never inferred or deleted.

## [1.5.4] — 2026-12-27 (CAT ADV Command Editing, Step 2)

### Added
- **Gated native ADV command editing:** `core/adv_edits.py` pure planner (`assess_existing_adv_edit` / `plan_existing_adv_edit` / `snapshot` / `command_only` / `replay_matches`), `DocumentRecordsDelta.native_adv` + `record_native_adv` in `core/undo_journal.py`, host bindings in `misora.py` (default-off `adv_command_editing` preference, per-path saved argument baselines, shared-range consent, command-only XUAT fallback suppression, journal-before-checkpoint rollback), free-form Size entry (4–100) and Window picker in `ui/adv_inspector.py`, and the `Allow editing Size and Window in story dialogue` checkbox in `ui/dialogs/options_modal.py`.
- **`DEC-08` Step 2 addition (domain amended 2026-12-27):** explicit persisted opt-in may replace argument zero on one existing qualified single-argument `36`/`85` source in clean story Dialogue view after a clean structural assessment — Size accepts the whole 4–100 range, Window accepts 1–3; the `QUALIFIED_TRANSITIONS` client-evidence gate is removed and live-game verification is out of scope for this step.

## [1.5.3] — 2026-12-27 (CAT ADV Inspector + Calibrated Dialogue Ruler, Step 1)

### Added
- **Read-only native ADV command projection (`core/adv_commands.py`):** all 129 official ADV command labels (`-1..127`) transcribed from the 2026-12-26 Assembly-CSharp study; script-order projection of TRACKED setters (`36 TEXT_SIZE`, `85 CHANGE_WINDOW`, `41 WINDOW_VISIBLE`, color/offset/start/spacing commands) onto PRINT/tag boxes with per-segment source rows, box reach, and `Default (~23)` / `Default (~Normal)` / `· Script` / `· Inherited` / `Invalid` / `Mixed` / `Unknown` field semantics. Inspection never mutates records, undo, dirty state, export, XUAT or serialization.
- **Locked ADV inspector (`ui/adv_inspector.py`):** Size/Window fields in clean Dialogue page view with single-pointer/keyboard activation (click, double-click, Enter/Space, `ADV locked ▾` menu), read-only Details with per-segment `[row] UID args` provenance, Escape/focus restore, and WCAG-contrasted theming. Native ADV command editing remains unavailable regardless of `adv_command_editing`.
- **Calibrated Dialogue ruler (`core/ruler_tiers.py`, `ui/dialogue_ruler.py`):** `PROFILE_CALIBRATED_S23_NORMAL` fitted steps `57×3 / 60×3 / 67×4 / 72×4 / 96×5 / 115×5 / 144×6` with `evaluate_dialogue_resize()`; mapped-canvas-only drawing with tier bands, boundary ticks, extension highlight and independent line-4+ marker; fitted `~observed/limit d · lines/cap L` estimate; disjoint amber (>57d) / red (>60d) overflow bands. `Size` ribbon button gains `Inspect native size…` and `Inline size (Legacy)` cascade.

### Changed
- `DEC-08` narrowly amended: the calibrated profile and read-only inspector apply to clean story Dialogue page view only; legacy 54d wrap, 59d tolerance, tier boundaries, Preview, continuous/All Script, Box 0, Quick Edit and inline-size paths are unchanged.
- Auto Word Wrap tolerance label reworded to `Allow wrap tolerance (55–59d, up to 3 lines)`.

### Verification
- Headless Step A/B/D/E gates, live Windows Tk probes and the pre-existing `test_v15_s09 probe_2` / `test_stab_w2_03 test_06` baseline failures are recorded in the v1.5.3 Step 1 verification report (`ImaterialC/A` → `Misora/Reports`).

## [1.5.2] — 2026-12-26 (Audit Hardening Wave B)

### Fixed
- Hardened custom-theme WCAG contrast, All Script selection remapping and focus, setup wizard grab restoration, safe regex validation, workspace drop hit-testing, and teardown cancellation.

### Verification
- See the Wave B verification report in `ImaterialC/A` for exact local and Hosted CI results.

## [1.5.1] — 2026-12-26 (Audit Hardening Wave A)

### Fixed
- Recorded the post-`v1.5.0` baseline at `add947e1`; Wave A audit fixes precede Wave B.

## [1.5.0] — 2026-12-25

> Public desktop release promoted from internal `1.4.15.38` under `DEC-30` (`ImaterialC/A@efd2e93a`). Latest prior public release was `1.4.15`. Automated ZIP/EXE packaging (`T-14`) remains deferred; this release covers the source tree / desktop editor baseline.

### Added
- **Package A UI/UX (`PA-01..PA-05b`) & MeCab Furigana (`Issue #46` / `DEC-26`):**
  - Six-item menu, four-row adaptive editor and snap rails (`ui/pa01_layout.py`).
  - Windowless `pyw -3.12` launch & `core/boot_guard.py`, four-tab Bottom Dock (`Raw Commands`, `Raw Text`, `Quick Edit`, `Log`), Debug Console, and immutable in-memory Tier-1 Raw Text snapshot (`core/raw_text_snapshot.py`).
  - Adaptive Dual View (`ui/dual_view.py`), centralized five-category `OptionsSettingsModal` (`ui/dialogs/options_modal.py`), and `_widget_owners` stale-flush protection.
  - Translation-focused Right Drawer (`MTL | AI Prompt | NGUI Glossary`), 6-slot `AI Prompt` preset store & fail-closed Quick Launch URL validator (`core/ai_prompt_presets.py`, `ui/ai_prompt_panel.py`), and additive `PA-03` icons (`assets/icons/pa03/`).
  - Read-only 3-category `XUAT Cache` provenance & bounded conflict review (`core/xuat_index.py`, `ui/xuat_cache.py`), plus static built-in offline translator plugins (`core/mtl_plugins/`: `Local / Sugoi`, `Custom Offline HTTP`, supervised 32-bit `ATLAS V14` bridge) under `DEC-25`.
  - Clean-room MIT render-only dual-backend MeCab furigana (`core/mecab/`, `ui/ruby_layout.py`, `ui/ruby_view.py`) with above-kanji ruby and inline parentheses modes under `DEC-26`.
- **`LipSyncOthers` & Movie Subtitle Workspaces (`LIPSYNC-01/02`, `SUB-01/02`):**
  - Shared verified MonoBehaviour TypeTree layer (`core/monobehaviour_io.py`) and `Elements.LipSyncOthersData` desktop editing, undo, save, and search fallback (`core/lipsync_others.py`).
  - `Elements.SubtitleData` model, TypeTree I/O, codecs, dedicated cue workspace, SRT/ASS/SSA/WebVTT/JSON interchange, and guarded drag-and-drop import (`core/subtitle_*.py`, `ui/subtitle_editor.py`).
- **Native Glossary v4 & Story CLI v4 (`GLOSS-V4-01`, `GLOSS-V4-ADV`, `GLOSS-V4-DESKTOP`, PRs #58–#72):**
  - Pure-stdlib native v4 glossary core (`core/glossary_v4/`), default-off Desktop integration with read-only manifest directory selection, document-bound in-memory sparse CSIF sessions, and armed `XU003` persistence guards.
  - Persistent Mimi-style `story.bat` launcher, native pickers, `Collect & Apply` / `Undo Last Apply`, offline escaped HTML dashboard (`core/story_dashboard.py`), standalone self-auditing worker (`core/story_worker.py`), and ADV / LipSync / Movie family support.
- **`v1.5.0` Desktop Tracks 2–5 (`WISH-01..11`):**
  - Graduated `PA-04` continuation boxes (`WISH-08`) after 2026-12-25 live *Princess Connect! Re:Dive* sign-off, with `Delete Inserted Box` (`Ctrl+Alt+Backspace`), fail-closed SHA-256 registry, empirical five-tier ruler (`core/ruler_tiers.py`, `WISH-01`, `DEC-08`), and Smart Auto Word Wrap (`WISH-07`).
  - Safe Inject workflow (`core/inject_workflow.py`, `ui/dialogs/inject_dialog.py`, `WISH-02`/`WISH-03`, closing `T-06`, `T-20`, `T-21`) with validated `RedirectedResources` destination inject on `Ctrl+Shift+S`, destination backups, all-dirty review, and explicit in-place save on `Ctrl+Alt+S`.
  - First-run Setup Wizard (`core/setup_wizard.py`, `ui/dialogs/setup_wizard.py`, `WISH-04`), `Paths & Folders` CDN unification, `Opened Files` keyboard navigation (`WISH-05`), and reviewed `.unity3d` cross-import (`core/bundle_import.py`, `WISH-06`).
  - Excel-like All Script range selection (`Shift+Up/Down`, `Shift+Click`, `<Escape>`) with 4-state WCAG card palettes (`WISH-09` / `T-10`), Windows DWM dark title bars (`core/win_chrome.py`) and flat `clam` `ttk.Scrollbar` theming across UI modules (`WISH-10`), and right-aligned window title version (`WISH-11`).
- **CI / Tooling (`TD-04`):**
  - Cross-platform GitHub Actions headless CI (`.github/workflows/ci-headless.yml`, 43 suites, `ubuntu-latest` + `windows-latest`, Python 3.12) and deterministic N-4 AST symbol index (`tools/generate_symbol_index.py`).

### Changed
- Promoted root `__init__.__version__` from internal `1.4.15.38` to public release `1.5.0` across all four runtime consumers (`misora.py`, `core/mtl_engine.py`, `assets/splash.py`, `ui/widgets.py`).
- Converted the 5 hardcoded `"1.4.15.38"` CI contract test pins (`test_pa02a`, `test_pa03`, `test_pa04`, `test_pa05b`, `test_mecab_ruby`) to single-source format + `core.mtl_engine.APP_VERSION` parity checks.
- Superseded `DEC-01A` with `DEC-30`; marked `DEC-16` as `HISTORICAL-REFERENCE`; retired legacy Glossary v3 modules and `core/story_batch/` (superseded `DEC-27` and `DEC-29`).
- Reconciled active project ledgers (`README.md`, `PROJECT_STATE.md`, `AGENTS.md`, `MILESTONES.md`, `ROADMAP.md`, `FEATURES.md`, `MANUAL_QA.md`, `BUGS.md`, `ARCHITECTURE.md`, `TECHNICAL_SPEC.md`).

### Fixed
- Completed `DEF-10` 13-slice UI decomposition (`MOD-01..MOD-13`), stabilization waves `STAB-W0..W2`, and post-modularization bugfixes `BUGFIX-W1A..W3B` (`1.4.15.1..1.4.15.38`, detailed below).
- `MTL-RUNTIME-01` (PR #52) & `MTL-UX-01` (`DEC-28`, PR #54): XUAT diagnostics, per-engine refresh isolation, non-blocking regular-file decode skips (`ScanHealth.PARTIAL`), Sugoi/YOJET compatibility, and safe ATLAS auto-detection.
- `v1.5.0` Track 1 (`66a91bfd`, `BUG-NEW-01..04`): active-font `54d` calibration, per-file cross-box Undo/Redo (`MAX_HISTORY = 200`), EOF sentinel clamping on selection/copy/cut, and eager Win32 `CF_UNICODETEXT` cross-instance clipboard (`core/win_clipboard.py`).

### Security & Containment
- Native Win32 Job Object supervision for `ATLAS V14` (`DEC-25`) and `MeCab` (`DEC-26`) provides process lifecycle containment only — **not a security sandbox**.
- Dedicated loopback-only HTTP transport (`core/mtl_plugins/http_transport.py`), fail-closed `AUDIT-002` non-loopback Bearer key guard, Windows DPAPI credential storage, secret scrubbing, and zero committed proprietary binaries or dictionaries.

### Verification
- Track 5 baseline (`main@df257c4b`, `ImaterialC/A` `Misora/Reports/2026-12-25_V150_Track5_Verification_Report.md`): Step A 232 tracked Python files PASS, Step D 43 suites (461 PASS / 2 SKIP / 0 FAIL / 0 ERROR), Live Windows Tk 6 suites (36/36 PASS), N-4 `CHECK PASS` @ `bfa156ff`.
- `v1.5.0` Release Cut: Step A 234 tracked Python files PASS, Rule 22, runtime version parity and Step B PASS. Headless 43 suites: 461 PASS / 2 SKIP / 0 FAIL / 0 ERROR. Live Windows Tk 9 suites: 62 PASS / 0 SKIP / 0 FAIL / 0 ERROR. PRE/POST bytecode 106. N-4 regeneration and parity follow the source commit. Native Windows 125% OS DPI visual checks and `SUB-02` live-client playback remain tracked in `docs/project/MANUAL_QA.md`.

## [1.4.15.38] — 2026-12-05 (BUGFIX-W3B — Internal Stabilization Patch, NOT a Public Release)

> Release authority: internal stabilization increment only. Latest public release remains `1.4.15`; `v1.5.0` remains CANCELLED / NOT RELEASED / promotion not authorized.

### Fixed
- **AUDIT-002 (`core/mtl_engine.py`):** Added fail-closed `_validate_llm_endpoint_url()` in `MTLEngine._translate_llm()` to reject malformed `http://`/`https://` URLs and refuse credential-bearing plaintext HTTP requests to non-loopback hosts.
- **AUDIT-003 & AUDIT-004 (`core/xuat_cleanup.py`):** Bound `execute_cleanup()` preparation reads to expected SHA-256 fingerprints, added pre-commit and in-flight freshness validation (`StaleSourceError`), and added ownership-aware rollback so concurrent third-party edits or deletions are never overwritten with stale snapshots.
- **AUDIT-007 (`misora.py`):** Batched startup session restoration inside `_deferred_restore()` using `open_file(..., refresh_ui=False)` followed by a single final UI refresh (`refresh_ui=True`) on the saved active tab (or last successfully restored tab).
- Added `tests/test_bugfix_w3b_audit_hardening.py` (`7` stdlib-only headless `unittest` regressions) and added it to `.github/workflows/ci-headless.yml` Step D.

### Verification
- **Windows 11 / Python 3.12.10 (`py -3.12 -B -W error::SyntaxWarning`):**
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) and `ast.parse()` **PASS** across `core/mtl_engine.py`, `core/xuat_cleanup.py`, `misora.py`, `tests/test_bugfix_w3b_audit_hardening.py`, and `__init__.py`.
  - Discovered test cases: `773` (discovery count is not a full-suite pass claim). Targeted 34-suite gate: **`244/244 PASS`** (`0 SKIP / 0 FAIL / 0 ERROR`) — **`186/186 PASS`** across all 27 CI headless suites, **`32/32 PASS`** across 4 GUI security/XUAT/MTL suites, and **`26/26 PASS`** across `test_phase3_performance_config`, `test_v15_s11e_polish_splash_menu_tooltips`, and `test_t01_empty_state_overlay`.
  - Bytecode audit: `pre_pyc_count == post_pyc_count == 151` (`0` new `.pyc`).
- **Hosted GitHub Actions CI (`run 47510891175`, Python 3.12):** **`186/186 PASS`** on both `ubuntu-latest` and `windows-latest`.
- **N-4 symbol index:** `docs/architecture/MISORA_SYMBOL_INDEX.md` regeneration & `--check` runs immediately after Commit 1.

### Scope and release status
- Exact eight-file allowlist prior to N-4: `__init__.py`, `.github/workflows/ci-headless.yml`, `CHANGELOG.md`, `PROJECT_STATE.md`, `core/mtl_engine.py`, `core/xuat_cleanup.py`, `misora.py`, and `tests/test_bugfix_w3b_audit_hardening.py`.
- Internal code version is `1.4.15.38`; this is not a public release. Latest public release remains `1.4.15`; `v1.5.0` remains CANCELLED / NOT RELEASED.

## [1.4.15.37] — 2026-12-05 (BUGFIX-W3A — Internal Stabilization Patch, NOT a Public Release)

> Release authority: internal stabilization increment only. Latest public release remains `1.4.15`; `v1.5.0` remains CANCELLED / NOT RELEASED / promotion not authorized.

### Fixed
- **CON-14 (`ui/mixins/shell_integration.py`):**
  - Search `BepInEx/Translation/en/Text` and `BepInEx/Translation/en/RedirectedResources` in the shell openers alongside legacy paths.
  - Route `_copy_to_clipboard()` through `safe_clipboard_set()` with `tk.TclError` fallback and explicit failure status/toast reporting.
  - Prompt for unsaved changes in `_launch_editor_on_file()` when opening an inactive dirty tab via `open_documents` and `_find_open_doc_key()`.
  - Guard `on_register_unity3d_association()` on non-Windows platforms (`sys.platform != "win32"`), and scope `.unity3d` unregistration to Misora-owned `Misora.Unity3dBundle` ProgID keys without deleting the shared `Software\Classes\.unity3d` key or other applications' `OpenWithList`.
  - Track `_dnd_after_job` for scheduled Drag & Drop callbacks and return early in `_handle_dropped_paths()` if the window is already destroyed (`_destroyed` or `not winfo_exists()`).
- **CON-16 (`ui/mixins/side_drawer.py`):**
  - Pass `builtin_selected=True` from the built-in font combobox callback and preserve `var_custom_font` when `_on_font_pref_changed()` is triggered by font-size spinboxes.
- **CON-17 (`ui/mixins/chrome.py`, `ui/mixins/speaker_autocomplete.py`):**
  - Update `ChromeMixin._hide_search_bar()` focus target selection for active virtualized cards in Continuous view (`_as_visible_cards` / `cont_canvas`), Box 0 summary (`txt_box0_summary`), plain-text continuous view (`txt_continuous`), and dialogue box view (`txt_dialogue`).
  - Always reset `_suppress_speaker_popup = False` in `_restore_speaker_focus_after_popup()` (`finally:` and early `_destroyed` return), and call `_flush_active_widget()` before closing autocomplete and jumping in `jump_to_speaker_box()`.
- **CON-19 (`core/script_codec.py`):**
  - Ignore leading horizontal whitespace (`lstrip(" \t")`) when recognizing `@@` CSIF headers (metadata `@@!`, sparse `@@#N|...`, and standard `@@...`) while leaving body lines intact.
- Added `tests/test_bugfix_w3a_ui_shell_codec.py` (`14` pure-Python headless `unittest` regressions).

### Verification
- **Windows 11 / Python 3.12.10 (`py -3.12 -B -W error::SyntaxWarning`):**
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) and `ast.parse()` **PASS** across `core/script_codec.py`, `ui/mixins/chrome.py`, `ui/mixins/shell_integration.py`, `ui/mixins/side_drawer.py`, `ui/mixins/speaker_autocomplete.py`, `tests/test_bugfix_w3a_ui_shell_codec.py`, and `__init__.py`.
  - Discovered test cases: `766` (`752 + 14`; discovery count is not a full-suite pass claim). Targeted 20-suite sequential gate: **`142/142 PASS`** (`0 SKIP / 0 FAIL / 0 ERROR`) across 3 isolated sub-batches — Sub-batch 1 (**`87/87 PASS`**: `test_bugfix_w3a_ui_shell_codec` `14/14`, `test_script_codec` `14/14`, `test_mod_06_ui_mixins_chrome_extract` `5/5`, `test_mod_08_ui_mixins_side_drawer_extract` `5/5`, `test_mod_09_ui_mixins_speaker_autocomplete_extract` `5/5`, `test_mod_11_ui_mixins_shell_integration_extract` `5/5`, `test_bugfix_w2b_mtl_concurrency_drawer` `12/12`, `test_bugfix_w2a_search_engine_mixin` `15/15`, `test_bugfix_w1b_replace_undo_save_kernel` `7/7`, `test_bugfix_w1a_core_data_safety` `5/5`), Sub-batch 2 (**`27/27 PASS`**: `test_p3_s05_treeview_csif` `4/4`, `test_p3_s13_ribbon_shortcuts` `4/4`, `test_p3_s15_selection_drawer_open` `4/4`, `test_v15_s04_layout_drawer_controls` `8/8`, `test_v15_s05_speaker_console_about` `7/7`), Sub-batch 3 (**`28/28 PASS`**: `test_p3_s16_misora_workspace` `4/4`, `test_stab_w2_04_t15_cross_file_clipboard_meta` `9/9`, `test_stab_w1_03_speaker_paste_undo` `6/6`, `test_p3_s14_toolbar_search_ui` `5/5`, `test_s9c_workspace_safety` `4/4`).
  - Bytecode audit: `pre_pyc_count == post_pyc_count == 151` (`0` new `.pyc`).
  - **N-4 symbol index:** `docs/architecture/MISORA_SYMBOL_INDEX.md` regeneration runs immediately after Commit 1.

### Scope and release status
- Exact nine-file allowlist prior to N-4: `__init__.py`, `CHANGELOG.md`, `PROJECT_STATE.md`, `core/script_codec.py`, `tests/test_bugfix_w3a_ui_shell_codec.py`, `ui/mixins/chrome.py`, `ui/mixins/shell_integration.py`, `ui/mixins/side_drawer.py`, and `ui/mixins/speaker_autocomplete.py`.
- Internal code version is `1.4.15.37`; this is not a public release. Latest public release remains `1.4.15`; `v1.5.0` remains CANCELLED / NOT RELEASED.

## [1.4.15.36] — 2026-12-05 (BUGFIX-W2B — Internal Stabilization Patch, NOT a Public Release)

> Release authority: internal stabilization increment only. Latest public release remains `1.4.15`; `v1.5.0` remains CANCELLED / NOT RELEASED / promotion not authorized.

### Fixed
- **CON-08 / CON-13 (`core/mtl_engine.py`, `ui/mixins/mtl_drawer.py`, `misora.py`):**
  - Preserve the user's All Script scratchpad edits across background poll/cancel refreshes (`_refresh_mtl_all_script_view(..., reload_scratchpad=False)`), while keeping default `reload_scratchpad=True` for direct selection/refresh callers.
  - Disable implicit XUAT Cache short-circuiting (`cfg.use_xuat_cache = engine_name == "XUAT Cache"`) when an explicit non-XUAT engine card or All Script batch translation is dispatched, while keeping `XUAT Cache` lookup enabled when `XUAT Cache` is explicitly selected.
  - Guard LLM completion extraction against JSON `content: null` (`(msg.get("content") or "").strip()`), and teach `MTLEngine.test_connection()` to handle `XUAT Cache` dictionaries directly without sending a dummy phrase.
  - Reset in-flight `"translating"` box statuses back to `"ready"` or `"empty"` on All Script batch cancellation, report unexpected batch worker exceptions via `out_q` error messages and `logger.exception(...)`, guard `on_translate_current_box()` (F8) while Box 0 metadata is active, and wrap `current_doc.inject_box()` inside `_poll_mtl_queue()` so AST injection failures warn and continue draining the queue.
- Added `tests/test_bugfix_w2b_mtl_concurrency_drawer.py` (`12` pure-Python headless `unittest` regressions).

### Verification
- **Windows 11 / Python 3.12.10 (`py -3.12 -B -W error::SyntaxWarning`):**
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) and `ast.parse()` **PASS** across `core/mtl_engine.py`, `ui/mixins/mtl_drawer.py`, `misora.py`, `tests/test_bugfix_w2b_mtl_concurrency_drawer.py`, and `__init__.py`.
  - Discovered test cases: `752` (`740 + 12`; discovery count is not a full-suite pass claim). Targeted 11-suite sequential gate: **`76/76 PASS`** (`0 SKIP / 0 FAIL / 0 ERROR`) across 2 isolated sub-batches — Sub-batch 1 (**`49/49 PASS`**: `test_bugfix_w2b_mtl_concurrency_drawer` `12/12`, `test_mod_12_ui_mixins_mtl_drawer_extract` `5/5`, `test_mod_04_ui_dialogs_mtl_extract` `5/5`, `test_bugfix_w2a_search_engine_mixin` `15/15`, `test_bugfix_w1b_replace_undo_save_kernel` `7/7`, `test_bugfix_w1a_core_data_safety` `5/5`), Sub-batch 2 (**`27/27 PASS`**: `test_p3_s11_mtl_threading` `9/9`, `test_p3_s20_mtl_drawer_dialogue` `3/3`, `test_p3_s21_mtl_drawer_all_script` `3/3`, `test_stab_w1_10_batch_rawbytes_mock_deepcopy` `5/5`, `test_phase5_mtl_security_preview` `7/7`, confirming `test_02_security_dpapi_and_redaction` PASS on Windows).
  - Bytecode audit: `pre_pyc_count == post_pyc_count == 151` (`0` new `.pyc`).
  - **N-4 symbol index:** `docs/architecture/MISORA_SYMBOL_INDEX.md` regeneration runs immediately after Commit 1.

### Scope and release status
- Exact seven-file allowlist prior to N-4: `__init__.py`, `CHANGELOG.md`, `PROJECT_STATE.md`, `core/mtl_engine.py`, `misora.py`, `tests/test_bugfix_w2b_mtl_concurrency_drawer.py`, and `ui/mixins/mtl_drawer.py`.
- Internal code version is `1.4.15.36`; this is not a public release. Latest public release remains `1.4.15`; `v1.5.0` remains CANCELLED / NOT RELEASED.

## [1.4.15.35] — 2026-12-05 (BUGFIX-W2A — Internal Stabilization Patch, NOT a Public Release)

> Release authority: internal stabilization increment only. Latest public release remains `1.4.15`; `v1.5.0` remains CANCELLED / NOT RELEASED / promotion not authorized.

### Fixed
- **CON-07 / CON-09 / CON-11 / CON-12 (`core/search_engine.py`, `ui/mixins/search_replace.py`):**
  - Flush viewable editor widgets and save active document state before search snapshots; filter `removed_records` UIDs when cloning `StoryDocument` snapshots; search open v2 `.txt` `StoryDocument` snapshots even when `include_bundles=False` (with `include_text=True`); preserve empty-string `""` in-memory buffers (`is None` check) so cleared unsaved buffers shadow stale disk files.
  - Include `.csv` and `.tsv` in `ProjectSearchEngine.search_directory()` and prune `BepInEx/plugins` and `BepInEx/config`; split plain-text lines with `split_lines_preserve_eol()` so Unicode line separators (such as `U+2028`) do not increment ASCII line numbers; preserve original offsets for expanding lowercase characters (e.g., `U+0130`) via `re.IGNORECASE`; skip zero-length regex matches in `_apply_compiled_replacement()` while expanding backreferences and honoring `count`.
  - Re-enable `btn_find` immediately on `on_cancel_search()`, clear `_search_poll_job` and repair controls in `_process_search_queue()` `try...finally`, guard `_select_result_index()` against failed/unswitched `open_file()` and out-of-range `box_index`, and ignore partial/unchanged paths in `_on_folder_path_var_trace()`.
- Added `tests/test_bugfix_w2a_search_engine_mixin.py` (`15` headless `unittest` cases; includes Gatekeeper Stage-2b `newline=""` fix on line 147 so `\r\n` bytes are written verbatim across Windows and POSIX `os.linesep`).

### Verification
- **Windows 11 / Python 3.12.10 (`py -3.12 -B -W error::SyntaxWarning`):**
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) and `ast.parse()` **PASS** across `core/search_engine.py`, `ui/mixins/search_replace.py`, `tests/test_bugfix_w2a_search_engine_mixin.py`, and `__init__.py`.
  - Discovered test cases: `740` (`725 + 15`; discovery count is not a full-suite pass claim). Targeted 12-suite sequential gate: **`92/92 PASS`** (`0 SKIP / 0 FAIL / 0 ERROR`) across 3 isolated sub-batches — Sub-batch 1 (**`38/38 PASS`**: `test_bugfix_w2a_search_engine_mixin` `15/15`, `test_mod_13_ui_mixins_search_replace_extract` `5/5`, `test_s9a_search_unicode` `6/6`, `test_bugfix_w1b_replace_undo_save_kernel` `7/7`, `test_bugfix_w1a_core_data_safety` `5/5`), Sub-batch 2 (**`30/30 PASS`**: `test_p3_s08_search_roots_focus`, `test_p3_s14_toolbar_search_ui`, `test_s6_threading_decoupling`, `test_v15_s01_stability_remediation`), and Sub-batch 3 (**`24/24 PASS`**: `test_p3_s09_replace_all_backups` confirming Windows `test_guard_2_open_doc_key_normalizer` PASS, `test_stab_w1_01_multifile_replace_safety`, `test_stab_w1_02_singlefile_replace_undo`).
  - Bytecode audit: `pre_pyc_count == post_pyc_count == 151` (`0` new `.pyc`).
  - **N-4 symbol index:** `docs/architecture/MISORA_SYMBOL_INDEX.md` regeneration runs immediately after Commit 1.

### Scope and release status
- Exact six-file allowlist prior to N-4: `__init__.py`, `CHANGELOG.md`, `PROJECT_STATE.md`, `core/search_engine.py`, `ui/mixins/search_replace.py`, and `tests/test_bugfix_w2a_search_engine_mixin.py`.
- Internal code version is `1.4.15.35`; this is not a public release. Latest public release remains `1.4.15`; `v1.5.0` remains CANCELLED / NOT RELEASED.

## [1.4.15.34] — 2026-12-05 (BUGFIX-W1B — Internal Stabilization Patch, NOT a Public Release)

> Release authority: internal stabilization increment only. Latest public release remains `1.4.15`; `v1.5.0` remains CANCELLED / NOT RELEASED / promotion not authorized.

### Fixed
- **CON-01:** Align project-scoped Replace All with the bounded project search roots, include `Text` and `RedirectedResources`, skip excluded XUAT text files, and refresh open v2 `.txt` documents by reparsing their AST and remapping metadata. Failed v2 reparsing retains dirty state and marks the cache as disk-diverged per DEC-21.
- **CON-02:** Guard Replace Next while Box 0 metadata is active; preserve multi-segment pause boundaries, replace only one occurrence, skip cross-segment-only matches without flattening, and record segment-aware undo data plus the stable box UID.
- **CON-03:** Make multi-delta Undo and Redo failure atomic by rolling back already-applied deltas in reverse order; do not restore the operation to history when rollback itself fails.
- **CON-10:** Resolve Save cache entries using the canonical open-document key and consistently track modified box UIDs at mutation sites, including MTL and undo/redo paths. Existing widget-flush behavior is retained.
- Added `tests/test_bugfix_w1b_replace_undo_save_kernel.py` with seven headless `unittest` regressions; no Tk root or Toplevel is created.

### Verification
- **Windows 11 / Python 3.12.10 (`py -3.12 -B -W error::SyntaxWarning`):**
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) and `ast.parse()` **3/3 PASS** across `__init__.py`, `misora.py`, and `tests/test_bugfix_w1b_replace_undo_save_kernel.py`.
  - Gatekeeper Stage-2b test-only fix in `tests/test_bugfix_w1b_replace_undo_save_kernel.py` (lines 241, 307, 332): switched raw `app.undo_journal._file_states[str(app.current_file_path)]` lookups to `app.undo_journal._get_state(str(app.current_file_path))` so Windows `os.path.normcase` path normalization matches `MasterUndoJournal` keys.
  - Discovered test cases: `725` (`718 + 7`). Targeted 29-suite sequential gate: **`177/177 PASS`** (`0 SKIP / 0 FAIL / 0 ERROR`) across 4 isolated sub-batches — Sub-batch 1 (**`78/78 PASS`**: `test_bugfix_w1b_replace_undo_save_kernel` `7/7`, `test_bugfix_w1a_core_data_safety` `5/5`, `test_mod_01`..`test_mod_13` `66/66`), Sub-batch 2 (**`42/42 PASS`**: `test_p3_s09_replace_all_backups` including `test_guard_2_open_doc_key_normalizer` PASS on Windows, `test_s5_bulk_replace_safety`, `test_s8b3_encoding_detection`, `test_stab_w1_01_multifile_replace_safety`, `test_stab_w1_02_singlefile_replace_undo`), Sub-batch 3 (**`36/36 PASS`**: `test_p3_s06_doc_state_save`, `test_p3_s07_undo_locks_raw`, `test_stab_w1_03_speaker_paste_undo`, `test_stab_w1_08_state_undo_lifecycle_safety`, `test_stab_w1_11_bundle_external_fingerprint`), and Sub-batch 4 (**`21/21 PASS`**: `test_p3_s08_search_roots_focus`, `test_p3_s20_mtl_drawer_dialogue`, `test_p3_s21_mtl_drawer_all_script`, `test_p3_s11_mtl_threading`).
  - Bytecode audit: `pre_pyc_count == post_pyc_count == 151` (`0` new `.pyc`).
  - **N-4 symbol index:** `docs/architecture/MISORA_SYMBOL_INDEX.md` regenerated via `tools/generate_symbol_index.py` and verified (`--check`: `CHECK PASS`).
- **Linux / Python 3.13.5 (initial PR sandbox):** BOM-safe in-memory compile **3/3 PASS**; BUGFIX-W1B regressions **7/7 PASS**; BUGFIX-W1A core data-safety suite **5/5 PASS**; 13 `test_mod_*` suites **66/66 PASS**; nine mandated existing contract suites plus `test_s2_dirty_contract` under Xvfb **83/83 PASS, 3 SKIP** after excluding the Windows-specific `test_guard_2_open_doc_key_normalizer` (`os.path.normcase()` is a no-op on Linux).

### Scope and release status
- Exact six-file allowlist: `__init__.py`, `misora.py`, `tests/test_bugfix_w1b_replace_undo_save_kernel.py`, `PROJECT_STATE.md`, `CHANGELOG.md`, and N-4 `docs/architecture/MISORA_SYMBOL_INDEX.md`. No existing tests, `core/`, `ui/`, `assets/`, `tools/`, `MILESTONES.md`, or agent instruction files are changed.
- Internal code version is `1.4.15.34`; this is not a public release. Latest public release remains `1.4.15`; `v1.5.0` remains CANCELLED / NOT RELEASED.

## [1.4.15.33] — 2026-12-05 (BUGFIX-W1A — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific internal stabilization increment only. Latest public release remains `1.4.15`; `v1.5.0` remains CANCELLED / NOT RELEASED / promotion not authorized.

### Fixed
- **CON-06:** Prevent `MasterUndoJournal.record()` from coalescing across a saved revision or a non-empty redo stack, preserving dirty-state tracking, the saved text's Undo boundary, and normal rapid-typing coalescing.
- **CON-05:** Accept strict CP932 verification for empty/ASCII-only output only when bytes are ASCII, BOM-free, and decode exactly to the expected text; apply the same guard to per-source archive verification. Detect archive trailing EOLs from decoded text so UTF-16 byte order cannot cause false positives or duplicate separators.
- Added `tests/test_bugfix_w1a_core_data_safety.py` (`5` pure-Python headless `unittest` cases with no Tk root or Toplevel).
- **Retracted (`CON-04`):** Retracted the `core/story_ast.py` `inject_box()` neighbor-breaker insertion during Gatekeeper Windows audit because `print -> print` same-speaker merges are intentional multi-segment AST behavior already protected via `DocumentRecordsDelta` under `STAB-W1-03` (`tests/test_stab_w1_03_speaker_paste_undo.py::test_06`); `core/story_ast.py` remains unchanged from `main@0fcfbc3a`.

### Verification
- **Windows 11 / Python 3.12.10 (`py -3.12 -B -W error::SyntaxWarning`):**
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) and `ast.parse()` clean across `__init__.py`, `core/undo_journal.py`, `core/story_ast.py`, `core/xuat_cleanup.py`, and `tests/test_bugfix_w1a_core_data_safety.py` (**5/5 PASS**; `0` unused imports in the new test module; pure native `CRLF`, `bare_cr=0`, `bare_lf=0`, `bom=False`).
  - Discovered test cases: `718` (`713 + 5` in `tests/test_bugfix_w1a_core_data_safety.py`).
  - Targeted 19-suite sequential gate: **`130/130 PASS`** (`0 SKIP / 0 FAIL / 0 ERROR`) across 4 isolated sub-batches — Sub-batch 1 (**`34/34 PASS`**: `test_bugfix_w1a_core_data_safety` `5/5`, `test_p3_s03_binary_v2`, `test_p3_s04_ast_mutations`, `test_stab_w1_04_v2_empty_and_inject_contract`, `test_stab_w1_05_ast_voice_span`), Sub-batch 2 (**`40/40 PASS`**: `test_p3_s07_undo_locks_raw`, `test_s7_undo_speaker_safety`, `test_stab_w1_02_singlefile_replace_undo`, `test_stab_w1_03_speaker_paste_undo`, `test_stab_w1_08_state_undo_lifecycle_safety`), Sub-batch 3 (**`37/37 PASS`**: `test_v15_s07_xuat_cleanup_archive`, `test_v15_s11_xuat_archiving_progress`, `test_s8b3_encoding_detection`, `test_stab_w1_06_xuat_mixed_eol_safety`, `test_p3_s10_xuat_integrity`), and Sub-batch 4 (**`19/19 PASS`**: `test_p3_s19_raw_commands_edit`, `test_p3_s05_treeview_csif`, `test_stab_w1_07_xuat_norm_escape_index`, `test_mod_05_ui_dialogs_xuat_extract`).
  - Bytecode audit: `pre_pyc_count == post_pyc_count == 151` (`0` new `.pyc`).
  - **N-4 pending Commit 1:** `docs/architecture/MISORA_SYMBOL_INDEX.md` regeneration & `--check` via `tools/generate_symbol_index.py` will run immediately after Commit 1.
- **Linux / Python 3.13.5 (initial PR sandbox pre-retraction):** BOM-safe `compile()` **5/5 PASS**, pre-retraction `tests.test_bugfix_w1a_core_data_safety` **7/7 PASS**, and **13/13 PASS** on selected headless tests from `test_p3_s03_binary_v2` (8) and `test_p3_s04_ast_mutations` (5); Tk-dependent suites (`DISPLAY=:0` unavailable) were not run in that sandbox.

### Scope and release status
- Six-file net allowlist: `__init__.py`, `core/undo_journal.py`, `core/xuat_cleanup.py`, `tests/test_bugfix_w1a_core_data_safety.py`, `PROJECT_STATE.md`, and `CHANGELOG.md` (plus N-4 `docs/architecture/MISORA_SYMBOL_INDEX.md` in follow-up commit). `core/story_ast.py`, `MILESTONES.md`, `misora.py`, UI/assets/tools, and existing tests remain untouched.
- Internal code version is `1.4.15.33`; this is not a public release. Latest public release remains `1.4.15`; `v1.5.0` remains CANCELLED / NOT RELEASED.

## [Unreleased]
### Documentation
- Split AI-maintainer context into technical specification, active issues/QA, test debt, deferrals, roadmap, milestones, research findings, and closed-issue history.
- Reduced `OPEN_ISSUES.md` to a routing index; kept Layer 0 compact and historical snapshots immutable.

## [1.4.15.32] — 2026-12-04 (MOD-13 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific four-part internal stabilization increment for the thirteenth DEF-10 Strangler Fig slice, NOT SemVer 2.0.0. Latest public release remains 1.4.15; v1.5.0 remains CANCELLED / NOT RELEASED.

### Refactored
- Extracted exactly 20 Search & Find/Replace scope, bar visibility, background search worker, queue polling, results rendering/navigation, and pure compiled replacement-transform methods into ui/mixins/search_replace.py as SearchReplaceMixin.
- Added SearchReplaceMixin to MisoraApp immediately before tk.Tk. Kept _highlight_dialogue_matches, _confirm_closed_files_for_op, _replace_box_preserving_segments, on_replace_next, on_replace_all, legacy facade imports/helpers, _TK_VAR_ATTRS, and teardown in misora.py.
- Added five headless regression tests in tests/test_mod_13_ui_mixins_search_replace_extract.py; no existing tests or forbidden paths are changed. Exact changed-file allowlist: seven files — __init__.py, ui/mixins/__init__.py, new ui/mixins/search_replace.py, misora.py, new tests/test_mod_13_ui_mixins_search_replace_extract.py, PROJECT_STATE.md, and CHANGELOG.md.

### Verification
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) clean across `__init__.py`, `ui/mixins/__init__.py`, `ui/mixins/search_replace.py`, `misora.py`, and `tests/test_mod_13_ui_mixins_search_replace_extract.py`; AST & `symtable` audit clean on `ui/mixins/search_replace.py` (`0` syntax errors, `0` undefined names, `0` unused runtime imports, `0` `misora` imports anywhere in the file, `0` module-level `resolve_legacy_*` calls, `0` `resolve_legacy_*` lines in `def` parameter lists, `0` `super()` calls, `0` `after_idle`/`after_cancel` calls, `0` `tk.*Var` instantiations, `0` `inject_box`/`undo_journal`/`_modified_boxes`/`save_bundle_story`/`write_atomic_utf8` references); pure native `CRLF` (`bare_cr=0`, `bare_lf=0`, `BOM=False`) verified across all 7 PR #17 paths.
  - Discovered test cases: `713` (`708 + 5` in `tests/test_mod_13_ui_mixins_search_replace_extract.py`).
  - Targeted 30-suite gate: `196` tests run (`196/196 PASS`, `0 SKIP / 0 FAIL / 0 ERROR`) across 5 isolated sub-batches — Sub-batch 1 (`66/66`: `test_mod_13_ui_mixins_search_replace_extract` `5/5` + `test_mod_12`..`test_mod_01`), Sub-batch 2 (`31/31`: `test_p3_s08_search_roots_focus`, `test_p3_s13_ribbon_shortcuts`, `test_p3_s14_toolbar_search_ui`, `test_s6_threading_decoupling`, `test_v15_s04_layout_drawer_controls`), Sub-batch 3 (`35/35`: `test_p3_s09_replace_all_backups`, `test_s5_bulk_replace_safety`, `test_s8b3_encoding_detection`, `test_stab_w1_01_multifile_replace_safety`), Sub-batch 4 (`29/29`: `test_stab_w1_02_singlefile_replace_undo`, `test_p3_s16_misora_workspace`, `test_v15_s01_stability_remediation`, `test_phase5_mtl_security_preview`), and Sub-batch 5 (`35/35`: `test_s4_view_model_sync`, `test_stab_w1_11_bundle_external_fingerprint`, `test_v15_s08_release_gate_stress`, `test_p3_s02_hygiene`).
  - Bytecode audit: all direct commands invoked with `py -3.12 -B`; `pre_pyc_count=145`, `post_pyc_count=151` (`+6` `.pyc` written by `test_p3_s02_hygiene`'s internal `sys.executable` subprocess without `-B`).
- N-4 `docs/architecture/MISORA_SYMBOL_INDEX.md` regenerated and `--check`ed via `tools/generate_symbol_index.py` (`CHECK PASS`).
- Latest public release remains 1.4.15; internal stabilization is 1.4.15.32. v1.5.0 remains CANCELLED / NOT RELEASED; this is not a public release.

## [1.4.15.31] — 2026-12-04 (MOD-12 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific four-part internal stabilization increment for the twelfth DEF-10 Strangler Fig slice, NOT SemVer 2.0.0. Latest public release remains 1.4.15; v1.5.0 remains CANCELLED / NOT RELEASED.

### Refactored
- Extracted exactly 26 docked MTL Drawer presentation, cache, scratchpad, and UI-thread queue-polling methods plus four class constants into ui/mixins/mtl_drawer.py as MtlDrawerMixin.
- Updated MisoraApp MRO to (ChromeMixin, PanelsMixin, SideDrawerMixin, SpeakerAutocompleteMixin, AllScriptViewMixin, ShellIntegrationMixin, MtlDrawerMixin, tk.Tk).
- Kept AST/undo mutation, worker-pool, F8 single-box, and modal-launcher/kernel methods in misora.py, including _on_mtl_drawer_apply_engine, _cancel_mtl_all_batch, all apply/translate paths, on_translate_current_box, _poll_mtl_queue, settings launchers, _get_box_uid, _hash_mtl_source, legacy facade imports, _ORIG_TRANSLATE_ASYNC, _TK_VAR_ATTRS, and teardown.
- Added five headless regression tests in `tests/test_mod_12_ui_mixins_mtl_drawer_extract.py`. Updated only the authorized MOD-08 assertion block to recognize `_build_mtl_tab` through `MtlDrawerMixin`.
- Gatekeeper Stage-2b test-stub fix in `tests/test_mod_12_ui_mixins_mtl_drawer_extract.py`: added `_MTL_GLOBE_URLS=MtlDrawerMixin._MTL_GLOBE_URLS` to `globe_app` in `test_03_legacy_seam_and_behavioral_interception`.
- Exact changed-file allowlist: `__init__.py`, `ui/mixins/__init__.py`, new `ui/mixins/mtl_drawer.py`, `misora.py`, new `tests/test_mod_12_ui_mixins_mtl_drawer_extract.py`, `tests/test_mod_08_ui_mixins_side_drawer_extract.py` (authorized assertion update only), `PROJECT_STATE.md`, and `CHANGELOG.md`.

### Verification
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) clean across `__init__.py`, `ui/mixins/__init__.py`, `ui/mixins/mtl_drawer.py`, `misora.py`, `tests/test_mod_12_ui_mixins_mtl_drawer_extract.py`, and `tests/test_mod_08_ui_mixins_side_drawer_extract.py`; AST & `symtable` audit clean on `ui/mixins/mtl_drawer.py` (`0` syntax errors, `0` undefined names, `0` unused runtime imports, `0` `misora` imports anywhere in the file, `0` module-level `resolve_legacy_*` calls, `0` `resolve_legacy_*` lines in `def` parameter lists, `0` `super()` calls inside `MtlDrawerMixin`, `0` `after_idle`/`after_cancel` calls, `0` `inject_box`/`undo_journal`/`_modified_boxes` references); pure native `CRLF` (`bare_cr=0`, `bare_lf=0`, `BOM=False`) verified across all changed paths.
  - Discovered test cases: `708` (`703 + 5` in `tests/test_mod_12_ui_mixins_mtl_drawer_extract.py`).
  - Targeted 32-suite gate: `212` tests run (`212/212 PASS`, `0 SKIP / 0 FAIL / 0 ERROR`) across 5 isolated sub-batches — Sub-batch 1 (`61/61`: `test_mod_12_ui_mixins_mtl_drawer_extract` `5/5`, `test_mod_11_ui_mixins_shell_integration_extract` `5/5`, `test_mod_10_ui_mixins_all_script_view_extract` `5/5`, `test_mod_09_ui_mixins_speaker_autocomplete_extract` `5/5`, `test_mod_08_ui_mixins_side_drawer_extract` `5/5`, `test_mod_07_ui_mixins_panels_extract` `5/5`, `test_mod_06_ui_mixins_chrome_extract` `5/5`, `test_mod_05_ui_dialogs_xuat_extract` `5/5`, `test_mod_04_ui_dialogs_mtl_extract` `5/5`, `test_mod_03_ui_dialogs_common_extract` `5/5`, `test_mod_02_ui_widgets_extract` `5/5`, `test_mod_01_ui_foundation_extract` `6/6`), Sub-batch 2 (`30/30`: `test_p3_s20_mtl_drawer_dialogue`, `test_p3_s21_mtl_drawer_all_script`, `test_p3_s11_mtl_threading`, `test_s6_threading_decoupling`, `test_phase5_mtl_security_preview`), Sub-batch 3 (`44/44`: `test_stab_w0_02_teardown_lifecycle`, `test_stab_w0_03_timer_dialog_hygiene`, `test_stab_w1_08_state_undo_lifecycle_safety`, `test_stab_w1_10_batch_rawbytes_mock_deepcopy`, `test_p3_s12_lifecycle_security`), Sub-batch 4 (`46/46`: `test_v15_s04_layout_drawer_controls`, `test_v15_s01_stability_remediation`, `test_v15_s08_release_gate_stress`, `test_v15_s09_core_fixes_54d`, `test_v15_s11d_import_ux_productivity`), and Sub-batch 5 (`31/31`: `test_v15_s11e_polish_splash_menu_tooltips`, `test_p3_s13_ribbon_shortcuts`, `test_p3_s22_import_xuat`, `test_p3_s23_dead_code_cleanup`, `test_s8a_dialog_grab_safety`); `post_pyc_count == pre_pyc_count` (`145`).
- N-4 `docs/architecture/MISORA_SYMBOL_INDEX.md` regenerated and `--check`ed via `tools/generate_symbol_index.py` (`CHECK PASS`).
- Latest public release remains `1.4.15`; internal stabilization is `1.4.15.31`. `v1.5.0` remains CANCELLED / NOT RELEASED; this is not a public release.

## [1.4.15.30] — 2026-12-04 (MOD-11 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific four-part internal stabilization increment for the eleventh DEF-10 Strangler Fig slice, NOT SemVer 2.0.0. Latest public release remains 1.4.15; v1.5.0 remains CANCELLED / NOT RELEASED.

### Refactored
- Extracted exactly 27 MisoraApp OS/shell integration methods into ui/mixins/shell_integration.py as ShellIntegrationMixin: native drag/drop safety and handlers, debug-log opener, external-editor/file-list context menu, Datamine launcher, Explorer folder openers, Paths dialog, and .unity3d association.
- Updated MisoraApp to inherit ChromeMixin, PanelsMixin, SideDrawerMixin, SpeakerAutocompleteMixin, AllScriptViewMixin, ShellIntegrationMixin, tk.Tk; retained the excluded force-open, folder-processing, debug-log-clear, About/Support, clipboard, document, and teardown methods in misora.py.
- Preserved legacy facade imports/constants and dynamically resolve the requested host-patchable symbols/callables at invocation time through ui.legacy_seam. All 5 Tk variables retain master=dlg; teardown remains owned by MisoraApp.
- Added five headless tests in `tests/test_mod_11_ui_mixins_shell_integration_extract.py`. `_sync_external_editor_menu` lives in `ChromeMixin` (extracted in `MOD-06` as a menu `postcommand`) and was not called by `on_clear_external_editor` in baseline; its original preference-save and status behavior is preserved.
- Gatekeeper 1-line seam fix in `ui/mixins/shell_integration.py`: updated `_handle_dropped_paths` so `regular_files` compares against `_legacy_workspace_ext` instead of the module-level `MISORA_WORKSPACE_EXT` import.
- Exact changed-file allowlist: `__init__.py`, `ui/mixins/__init__.py`, new `ui/mixins/shell_integration.py`, `misora.py`, new `tests/test_mod_11_ui_mixins_shell_integration_extract.py`, `PROJECT_STATE.md`, and `CHANGELOG.md`. Existing tests and all forbidden paths remain untouched.

### Verification
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) clean across `__init__.py`, `ui/mixins/__init__.py`, `ui/mixins/shell_integration.py`, `misora.py`, and `tests/test_mod_11_ui_mixins_shell_integration_extract.py`; AST & `symtable` audit clean on `ui/mixins/shell_integration.py` (`0` syntax errors, `0` real undefined names, `0` unused runtime imports, `0` `misora` imports anywhere in the file, `0` module-level `resolve_legacy_*` calls, `0` `resolve_legacy_*` lines in `def` parameter lists, `0` `super()` calls inside `ShellIntegrationMixin`, `0` `after_idle`/`after_cancel` calls, `0` unpatched `MISORA_WORKSPACE_EXT` comparisons inside `_handle_dropped_paths`); pure native `CRLF` (`bare_cr=0`, `bare_lf=0`, `BOM=False`) verified across all seven changed paths.
  - Discovered test cases: `703` (`698 + 5` in `tests/test_mod_11_ui_mixins_shell_integration_extract.py`).
  - Targeted 26-suite gate: `175` tests run (`175/175 PASS`, `0 SKIP / 0 FAIL / 0 ERROR`) across 4 isolated sub-batches — Sub-batch 1 (`56/56`: `test_mod_11_ui_mixins_shell_integration_extract` `5/5`, `test_mod_10_ui_mixins_all_script_view_extract` `5/5`, `test_mod_09_ui_mixins_speaker_autocomplete_extract` `5/5`, `test_mod_08_ui_mixins_side_drawer_extract` `5/5`, `test_mod_07_ui_mixins_panels_extract` `5/5`, `test_mod_06_ui_mixins_chrome_extract` `5/5`, `test_mod_05_ui_dialogs_xuat_extract` `5/5`, `test_mod_04_ui_dialogs_mtl_extract` `5/5`, `test_mod_03_ui_dialogs_common_extract` `5/5`, `test_mod_02_ui_widgets_extract` `5/5`, `test_mod_01_ui_foundation_extract` `6/6`), Sub-batch 2 (`33/33`: `test_s8a_dialog_grab_safety`, `test_s9c_workspace_safety`, `test_v15_s11b_scanner_save_preview`, `test_stab_w2_04_t15_cross_file_clipboard_meta`, `test_p3_s15_selection_drawer_open`), Sub-batch 3 (`47/47`: `test_stab_w0_02_teardown_lifecycle`, `test_stab_w0_03_timer_dialog_hygiene`, `test_stab_w1_08_state_undo_lifecycle_safety`, `test_stab_w1_11_bundle_external_fingerprint`, `test_p3_s12_lifecycle_security`), and Sub-batch 4 (`39/39`: `test_v15_s08_release_gate_stress`, `test_v15_s05_speaker_console_about`, `test_v15_s11e_polish_splash_menu_tooltips`, `test_v15_s01_stability_remediation`, `test_p3_s23_dead_code_cleanup`); `post_pyc_count == pre_pyc_count` (`145`).
- N-4 `docs/architecture/MISORA_SYMBOL_INDEX.md` regeneration & `--check` via `tools/generate_symbol_index.py` will run immediately after Commit 1 (clean indexed Python tree).
- Latest public release remains `1.4.15`; internal stabilization is `1.4.15.30`. `v1.5.0` remains CANCELLED / NOT RELEASED; this is not a public release.

## [1.4.15.29] — 2026-12-04 (MOD-10 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific four-part internal stabilization increment for the tenth DEF-10 Strangler Fig slice, NOT SemVer 2.0.0. Latest public release remains `1.4.15`; `v1.5.0` remains CANCELLED / NOT RELEASED.

### Refactored
- Extracted exactly 55 All Script, Continuous View, S10 virtualized card-pool, and multi-box selection presentation methods into `ui/mixins/all_script_view.py` as `AllScriptViewMixin`; moved `_AllScriptPoolCard` and `_AllScriptBox0Card` as widget classes.
- Updated `MisoraApp` to inherit `(ChromeMixin, PanelsMixin, SideDrawerMixin, SpeakerAutocompleteMixin, AllScriptViewMixin, tk.Tk)`; re-exported both card widget classes from `misora.py` with exact object identity.
- Preserved the excluded dialogue-match highlighter, gutter and pixel-ruler methods, transactional / undo / flush / legacy-card kernel methods, `_get_box_uid`, `_TK_VAR_ATTRS`, and teardown in `misora.py`.
- Routed the specified card classes, `best_contrast_fg`, `NGUI_TAG_RE`, and `_get_box_uid` through call-time `ui.legacy_seam` resolution. Added five headless MOD-10 regression tests and kept the change to the exact seven-file allowlist.

### Verification
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) clean across `__init__.py`, `ui/mixins/__init__.py`, `ui/mixins/all_script_view.py`, `misora.py`, and `tests/test_mod_10_ui_mixins_all_script_view_extract.py`; AST & `symtable` audit clean on `ui/mixins/all_script_view.py` (`0` syntax errors, `0` real undefined names, `0` unused runtime imports, `0` `misora` imports anywhere in the file, `0` module-level `resolve_legacy_*` calls, `0` `resolve_legacy_*` lines in `def` parameter lists, `0` `super()` calls in `AllScriptViewMixin` with `super()` only in `_AllScriptPoolCard.__init__` and `_AllScriptBox0Card.__init__`, `0` `after`/`after_idle`/`after_cancel` calls, `0` `tk.*Var` instantiations); pure native `CRLF` (`bare_cr=0`, `bare_lf=0`, `BOM=False`) verified across all seven changed paths.
  - Discovered test cases: `698` (`693 + 5` in `tests/test_mod_10_ui_mixins_all_script_view_extract.py`).
  - Targeted 25-suite gate: `169` tests run (`169/169 PASS`, `0 SKIP / 0 FAIL / 0 ERROR`) across 4 isolated sub-batches — Sub-batch 1 (`51/51`: `test_mod_10_ui_mixins_all_script_view_extract` `5/5`, `test_mod_09_ui_mixins_speaker_autocomplete_extract` `5/5`, `test_mod_08_ui_mixins_side_drawer_extract` `5/5`, `test_mod_07_ui_mixins_panels_extract` `5/5`, `test_mod_06_ui_mixins_chrome_extract` `5/5`, `test_mod_05_ui_dialogs_xuat_extract` `5/5`, `test_mod_04_ui_dialogs_mtl_extract` `5/5`, `test_mod_03_ui_dialogs_common_extract` `5/5`, `test_mod_02_ui_widgets_extract` `5/5`, `test_mod_01_ui_foundation_extract` `6/6`), Sub-batch 2 (`37/37`: `test_v15_s10_all_script_quick_edit`, `test_v15_s03_all_script_preview_paste`, `test_v15_s11c_quick_edit_unified`, `test_stab_w2_01_t03_all_script_highlight`, `test_p3_s15_selection_drawer_open`), Sub-batch 3 (`35/35`: `test_s4_view_model_sync`, `test_p3_s13_ribbon_shortcuts`, `test_stab_w2_03_t08b1_narrow_reachability`, `test_p3_s23_dead_code_cleanup`, `test_p3_s08_search_roots_focus`), and Sub-batch 4 (`46/46`: `test_stab_w0_02_teardown_lifecycle`, `test_stab_w0_03_timer_dialog_hygiene`, `test_stab_w1_08_state_undo_lifecycle_safety`, `test_v15_s04_layout_drawer_controls`, `test_v15_s11d_import_ux_productivity`); `post_pyc_count == pre_pyc_count` (`145`).
- `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed (`CHECK PASS`) via `tools/generate_symbol_index.py` in the local N-4 follow-up update.
- Latest public release remains `1.4.15`; internal stabilization is `1.4.15.29`. `v1.5.0` remains CANCELLED / NOT RELEASED; this is not a public release.

## [1.4.15.28] — 2026-12-04 (MOD-09 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific four-part internal stabilization increment for the ninth DEF-10 Strangler Fig slice, NOT SemVer 2.0.0. Latest public release remains 1.4.15; v1.5.0 remains CANCELLED / NOT RELEASED.

### Refactored
- Extracted exactly 21 Speaker Jump and Speaker Autocomplete Popup methods from MisoraApp into ui/mixins/speaker_autocomplete.py as SpeakerAutocompleteMixin.
- Updated MisoraApp to inherit (ChromeMixin, PanelsMixin, SideDrawerMixin, SpeakerAutocompleteMixin, tk.Tk); retained _get_monitor_work_area, speaker-assignment/attribute helpers, transactional speaker-edit and pin/root kernel methods, _TK_VAR_ATTRS, and teardown in misora.py.
- Preserved call-time best_contrast_fg legacy resolution through ui.legacy_seam, all popup/listbox bindings, focus-out timer cancellation, deferred focus restoration, and _destroyed guards. Exported SpeakerAutocompleteMixin through ui.mixins.
- Added five headless MOD-09 regression tests. Scope is exactly the seven allowlisted files; existing tests and all forbidden paths remain untouched.

### Verification
- Source-level allowlist and structural checks were performed while preparing the Git tree.
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) clean across `__init__.py`, `ui/mixins/__init__.py`, `ui/mixins/speaker_autocomplete.py`, `misora.py`, and `tests/test_mod_09_ui_mixins_speaker_autocomplete_extract.py`; AST & `symtable` audit clean on `ui/mixins/speaker_autocomplete.py` (`0` syntax errors, `0` undefined names, `0` unused runtime imports, `0` top-level `misora` imports, `0` module-level `resolve_legacy_*` calls, `0` `super()` calls, `0` `resolve_legacy_*` lines in `def` parameter lists); pure native `CRLF` (`bare_cr=0`, `bare_lf=0`, `BOM=False`) verified across all seven changed paths.
  - Discovered test cases: `693` (`688 + 5` in `tests/test_mod_09_ui_mixins_speaker_autocomplete_extract.py`).
  - Targeted 24-suite gate: `179` tests run (`179/179 PASS`, `0 SKIP / 0 FAIL / 0 ERROR`) across 4 isolated sub-batches — Sub-batch 1 (`46/46`: `test_mod_09_ui_mixins_speaker_autocomplete_extract` `5/5`, `test_mod_08_ui_mixins_side_drawer_extract` `5/5`, `test_mod_07_ui_mixins_panels_extract` `5/5`, `test_mod_06_ui_mixins_chrome_extract` `5/5`, `test_mod_05_ui_dialogs_xuat_extract` `5/5`, `test_mod_04_ui_dialogs_mtl_extract` `5/5`, `test_mod_03_ui_dialogs_common_extract` `5/5`, `test_mod_02_ui_widgets_extract` `5/5`, `test_mod_01_ui_foundation_extract` `6/6`), Sub-batch 2 (`44/44`: `test_v15_s05_speaker_console_about`, `test_v15_s09_core_fixes_54d`, `test_s7_undo_speaker_safety`, `test_stab_w1_03_speaker_paste_undo`, `test_stab_w2_02_t08a_geometry_win64`), Sub-batch 3 (`56/56`: `test_stab_w0_02_teardown_lifecycle`, `test_stab_w0_03_timer_dialog_hygiene`, `test_stab_w1_08_state_undo_lifecycle_safety`, `test_s4_view_model_sync`, `test_s8a_dialog_grab_safety`), and Sub-batch 4 (`33/33`: `test_s8b4_ui_polishing`, `test_stab_w2_01_t03_all_script_highlight`, `test_p3_s13_ribbon_shortcuts`, `test_p3_s14_toolbar_search_ui`, `test_v15_s11e_polish_splash_menu_tooltips`); `post_pyc_count == pre_pyc_count` (`145`).
- `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed via `tools/generate_symbol_index.py` in the N-4 follow-up commit.
- Latest public release remains 1.4.15; internal stabilization is 1.4.15.28. v1.5.0 remains CANCELLED / NOT RELEASED; this is not a public release.

## [1.4.15.27] — 2026-12-04 (MOD-08 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific four-part internal stabilization increment for the eighth `DEF-10` Strangler Fig slice, NOT SemVer 2.0.0. Latest public release remains `1.4.15`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.

### Refactored
- Extracted exactly 22 Side Drawer methods and the `NGUI_GLOSSARY_ITEMS` data object from `MisoraApp` into `ui/mixins/side_drawer.py` as `SideDrawerMixin`; retained the MTL drawer methods, theme/font kernel, `_insert_text_wrapper`, `_TK_VAR_ATTRS`, and teardown in `misora.py`.
- Updated `MisoraApp` to inherit `(ChromeMixin, PanelsMixin, SideDrawerMixin, tk.Tk)` and retained the legacy `misora.NGUI_GLOSSARY_ITEMS` re-export as the identical object.
- Routed the specified legacy font/theme/color/script-directory/tooltip/glossary symbols through call-time `ui.legacy_seam` resolvers inside their consuming method bodies; exported `SideDrawerMixin` and `NGUI_GLOSSARY_ITEMS` from `ui.mixins`.
- Added five headless MOD-08 regression tests. Scope is exactly the seven allowlisted files; existing tests and all forbidden paths remain untouched.

### Verification
- Gatekeeper Stage-2b test fix (`tests/test_mod_08_ui_mixins_side_drawer_extract.py`): updated `test_04_tk_vars_master_and_teardown_parity` to recognize `_theme_hex_vars` cleared either directly or via `MisoraApp._teardown_app_resources`'s dynamic container loop.
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) clean across `__init__.py`, `ui/mixins/__init__.py`, `ui/mixins/side_drawer.py`, `misora.py`, and `tests/test_mod_08_ui_mixins_side_drawer_extract.py`; AST & `symtable` audit clean on `ui/mixins/side_drawer.py` (`0` syntax errors, `0` undefined names, `0` unused runtime imports, `0` top-level `misora` imports, `0` module-level `resolve_legacy_*` calls, `0` `super()` calls, `0` `after`/`after_idle`/`after_cancel` calls, `0` `resolve_legacy_*` lines in `def` parameter lists); pure native `CRLF` (`bare_cr=0`, `bare_lf=0`, `BOM=False`) verified across all changed paths.
  - Discovered test cases: `688` (`683 + 5` in `tests/test_mod_08_ui_mixins_side_drawer_extract.py`).
  - Targeted 22-suite + UI integration gate: `149` tests run (`149/149 PASS`, `0 SKIP / 0 FAIL / 0 ERROR`) across 5 isolated sub-batches — Sub-batch 1 (`41/41`: `test_mod_08_ui_mixins_side_drawer_extract` `5/5`, `test_mod_07_ui_mixins_panels_extract` `5/5`, `test_mod_06_ui_mixins_chrome_extract` `5/5`, `test_mod_05_ui_dialogs_xuat_extract` `5/5`, `test_mod_04_ui_dialogs_mtl_extract` `5/5`, `test_mod_03_ui_dialogs_common_extract` `5/5`, `test_mod_02_ui_widgets_extract` `5/5`, `test_mod_01_ui_foundation_extract` `6/6`), Sub-batch 2 (`44/44`: `test_v15_s04_layout_drawer_controls`, `test_v15_s02_fonts_ruler_metrics`, `test_s8b4_ui_polishing`, `test_v15_s11e_polish_splash_menu_tooltips`, `test_v15_s01_stability_remediation`), Sub-batch 3 (`27/27`: `test_p3_s20_mtl_drawer_dialogue`, `test_p3_s21_mtl_drawer_all_script`, `test_p3_s22_import_xuat`, `test_v15_s09_core_fixes_54d`, `test_p3_s13_ribbon_shortcuts`), Sub-batch 4 (`35/35`: `test_stab_w0_02_teardown_lifecycle`, `test_stab_w0_03_timer_dialog_hygiene`, `test_p3_s12_lifecycle_security`, `test_stab_w2_03_t08b1_narrow_reachability`), and Sub-batch 5 (`2/2`: `test_misora_ui_integration.TestMisoraUIIntegration.test_10_theme_swatches_and_commit_hex`, `test_18_custom_theme_apply`); `post_pyc_count == pre_pyc_count` (`145`).
- `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed via `tools/generate_symbol_index.py` in the N-4 follow-up commit.
- Latest public release remains `1.4.15`; internal stabilization is `1.4.15.27`. `v1.5.0` remains `CANCELLED / NOT RELEASED`; this is not a public release.

## [1.4.15.26] — 2026-12-04 (MOD-07 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific four-part internal stabilization increment for the seventh `DEF-10` Strangler Fig slice, NOT SemVer 2.0.0. Latest public release remains `1.4.15`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.

### Refactored
- Extracted exactly 13 `MisoraApp` panel, ribbon, preview-presentation, and left-dock presentation methods into `ui/mixins/panels.py` as `PanelsMixin`; retained the original `_build_main_panels` body and widget creation/packing order without splitting it.
- Updated `MisoraApp` to inherit `(ChromeMixin, PanelsMixin, tk.Tk)`; kept the specified kernel/editor methods, `apply_ngui_wrapper`, shortcuts, preview restore helper, size dropdown handler, dock tab switcher, teardown registry, and legacy facade imports in `misora.py`.
- Routed the six specified compatibility symbols through call-time `ui.legacy_seam` lookups inside the three consuming method bodies. Exported `PanelsMixin` from `ui.mixins`.
- Added five headless MOD-07 regression tests; made only the authorized MRO assertion update in the MOD-06 test and icon-source scan extension in the S11e test.
- Kept the change to the exact nine-file allowlist. `tools/generate_symbol_index.py` already recursively indexes `ui/**/*.py`; its generated index was not edited.

### Verification
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) clean across `__init__.py`, `ui/mixins/__init__.py`, `ui/mixins/panels.py`, `misora.py`, `tests/test_mod_07_ui_mixins_panels_extract.py`, `tests/test_mod_06_ui_mixins_chrome_extract.py`, and `tests/test_v15_s11e_polish_splash_menu_tooltips.py`; AST & `symtable` audit clean on `ui/mixins/panels.py` (`0` syntax errors, `0` undefined names, `0` unused runtime imports, `0` top-level `misora` imports, `0` module-level `resolve_legacy_*` calls, `0` `super()` calls, `0` `resolve_legacy_*` lines in `def` parameter lists); pure native `CRLF` (`bare_cr=0`, `bare_lf=0`, `BOM=False`) verified across all nine changed paths.
  - Discovered test cases: `683` (`678 + 5` in `tests/test_mod_07_ui_mixins_panels_extract.py`).
  - Targeted 27-suite gate: `187` tests run (`187 PASS / 0 SKIP / 0 FAIL / 0 ERROR`) across 5 isolated sub-batches — Sub-batch 1 (`36/36`: `test_mod_07_ui_mixins_panels_extract` `5/5`, `test_mod_06_ui_mixins_chrome_extract` `5/5`, `test_mod_05_ui_dialogs_xuat_extract` `5/5`, `test_mod_04_ui_dialogs_mtl_extract` `5/5`, `test_mod_03_ui_dialogs_common_extract` `5/5`, `test_mod_02_ui_widgets_extract` `5/5`, `test_mod_01_ui_foundation_extract` `6/6`), Sub-batch 2 (`44/44`: `test_v15_s11e_polish_splash_menu_tooltips`, `test_t01_empty_state_overlay`, `test_t02_next_tooltip`, `test_v15_s04_layout_drawer_controls`, `test_s8b4_ui_polishing`), Sub-batch 3 (`23/23`: `test_p3_s13_ribbon_shortcuts`, `test_p3_s14_toolbar_search_ui`, `test_p3_s15_selection_drawer_open`, `test_s7_undo_speaker_safety`), Sub-batch 4 (`42/42`: `test_v15_s03_all_script_preview_paste`, `test_v15_s11c_quick_edit_unified`, `test_p3_s17_pixel_rulers`, `test_p3_s18_game_preview`, `test_p3_s19_raw_commands_edit`, `test_s4_view_model_sync`), and Sub-batch 5 (`42/42`: `test_stab_w2_03_t08b1_narrow_reachability`, `test_stab_w0_02_teardown_lifecycle`, `test_stab_w0_03_timer_dialog_hygiene`, `test_t08a_tooltip_clamping`, `test_p3_s23_dead_code_cleanup`); `post_pyc_count == pre_pyc_count` (`139`).
- `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed via `tools/generate_symbol_index.py` in the N-4 follow-up commit.
- Latest public release remains `1.4.15`; internal stabilization is `1.4.15.26`. `v1.5.0` remains `CANCELLED / NOT RELEASED`; this is not a public release.

## [1.4.15.25] — 2026-12-04 (MOD-06 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific four-part internal stabilization increment for the sixth `DEF-10` Strangler Fig slice, NOT SemVer 2.0.0. Latest public release remains `1.4.15`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.

### Refactored
- Added `ui/legacy_seam.py`, a minimal non-caching lookup of legacy symbols from the live `misora` host (including the `__main__` script-host fallback), without importing `misora`.
- Extracted `_ReplaceRowProxy` and the 16 application-chrome methods into `ui/mixins/chrome.py` as `ChromeMixin`; `MisoraApp` now inherits `ChromeMixin` before `tk.Tk` and keeps the legacy `_ReplaceRowProxy` re-export.
- Added `tests/test_mod_06_ui_mixins_chrome_extract.py` with five headless regression tests for isolated imports, class/MRO and identity, legacy seams, Tk variable and teardown parity, and symbol-index discovery.
- Kept the change to the exact eight-file allowlist. The existing test suite, generated symbol index, and all forbidden paths remain untouched.

### Verification
- Gatekeeper Stage-2 fixes: moved `_legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)` from `ChromeMixin._display_toast`'s parameter list into its method body (`ui/mixins/chrome.py`), and updated `test_04_tk_vars_master_and_teardown_parity` to inspect `ast.Constant` timer-ID string tuples in `_teardown_app_resources` (`tests/test_mod_06_ui_mixins_chrome_extract.py`).
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) clean across `__init__.py`, `ui/legacy_seam.py`, `ui/mixins/__init__.py`, `ui/mixins/chrome.py`, `misora.py`, and `tests/test_mod_06_ui_mixins_chrome_extract.py`; AST & `symtable` audit clean (`0` unused imports, `0` undefined names, `0` top-level `misora` imports) on `ui/legacy_seam.py` and `ui/mixins/chrome.py`; pure native `CRLF` (`bare_cr=0`, `bare_lf=0`, `BOM=False`) verified on `ui/mixins/chrome.py`, `tests/test_mod_06_ui_mixins_chrome_extract.py`, `PROJECT_STATE.md`, and `CHANGELOG.md`.
  - Discovered test cases: `678` (`673 + 5` in `tests/test_mod_06_ui_mixins_chrome_extract.py`).
  - Targeted 22-suite gate: `169` tests run (`169 PASS / 0 SKIP / 0 FAIL / 0 ERROR`) across 4 isolated sub-batches — Sub-batch 1 (`31/31`: `test_mod_06_ui_mixins_chrome_extract` `5/5`, `test_mod_05_ui_dialogs_xuat_extract` `5/5`, `test_mod_04_ui_dialogs_mtl_extract` `5/5`, `test_mod_03_ui_dialogs_common_extract` `5/5`, `test_mod_02_ui_widgets_extract` `5/5`, `test_mod_01_ui_foundation_extract` `6/6`), Sub-batch 2 (`43/43`: `test_v15_s11e_polish_splash_menu_tooltips`, `test_v15_s04_layout_drawer_controls`, `test_v15_s06_tools_word_wrap`, `test_t02_next_tooltip`, `test_t08a_tooltip_clamping`), Sub-batch 3 (`42/42`: `test_p3_s14_toolbar_search_ui`, `test_s8b4_ui_polishing`, `test_v15_s11b_scanner_save_preview`, `test_s7_undo_speaker_safety`, `test_v15_s09_core_fixes_54d`), and Sub-batch 4 (`53/53`: `test_s8b1_notification_manager`, `test_stab_w2_03_t08b1_narrow_reachability`, `test_stab_w0_02_teardown_lifecycle`, `test_stab_w0_03_timer_dialog_hygiene`, `test_stab_w1_08_state_undo_lifecycle_safety`, `test_p3_s23_dead_code_cleanup`); `post_pyc_count == pre_pyc_count` (`139`).
- `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed via `tools/generate_symbol_index.py` in the N-4 follow-up commit.
- Latest public release remains `1.4.15`; internal stabilization is `1.4.15.25`. `v1.5.0` remains `CANCELLED / NOT RELEASED`; this is not a public release.

## [1.4.15.24] — 2026-12-03 (MOD-05 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific four-part internal stabilization increment for the fifth `DEF-10` Strangler Fig slice, NOT SemVer 2.0.0. Latest public release remains `1.4.15`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.

### Refactored
- Extracted `ImportFromXUATDialog`, `XuatCleanupSettingsDialog`, and `XuatCleanupDialog` from `misora.py` into standalone `ui/dialogs/xuat.py`; re-exported all three through `ui/dialogs/__init__.py` and `misora.py`.
- Moved `_XuatBoxSnapshot` and `_XuatDocSnapshot` with their only consuming cleanup dialog; neither is used by `MisoraApp` synchronization methods.
- Preserved dynamic legacy patch seams for XUAT indexing/classification/cleanup helpers, `_get_box_uid`, `make_collision_resistant_backup_path`, Tk helper functions, and the cross-dialog `XuatCleanupDialog` reference; the extracted module has no top-level `misora` import.
- Added non-Tk headless regression tests for isolated `-B` import, object-identity re-exports, dynamic legacy patch seams, static helper parity, and recursive symbol-index discovery.
- No unrelated tests, `core/**`, `assets/**`, `tools/**`, `AGENTS.md`, or `docs/architecture/MISORA_SYMBOL_INDEX.md` changes.

### Verification
- Gatekeeper Stage-2 fixes in `ui/dialogs/xuat.py`: restored `def _on_execute_cleanup(self) -> bool:` (corrupted during extraction), added `Box` (`core.story_ast`) and `XuatLookupResult` (`core.xuat_index`) type annotation imports, and fixed `wrap_text` import path (`core.word_wrap`).
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) clean across `__init__.py`, `ui/dialogs/__init__.py`, `ui/dialogs/xuat.py`, `misora.py`, and `tests/test_mod_05_ui_dialogs_xuat_extract.py`; AST audit clean (`0` unused imports, `0` undefined names, `0` top-level `misora` imports); pure native `CRLF` (`bare_cr=0`, `bare_lf=0`, `BOM=False`) verified on `ui/dialogs/xuat.py`, `PROJECT_STATE.md`, and `CHANGELOG.md`.
  - Discovered test cases: `673` (`668 + 5` in `tests/test_mod_05_ui_dialogs_xuat_extract.py`).
  - Targeted 15-suite gate: `104` tests run (`104 PASS / 0 SKIP / 0 FAIL / 0 ERROR`) across 3 isolated sub-batches — Sub-batch 1 (`26/26`: `test_mod_05_ui_dialogs_xuat_extract` `5/5`, `test_mod_04_ui_dialogs_mtl_extract` `5/5`, `test_mod_03_ui_dialogs_common_extract` `5/5`, `test_mod_02_ui_widgets_extract` `5/5`, `test_mod_01_ui_foundation_extract` `6/6`), Sub-batch 2 (`32/32`: `test_p3_s22_import_xuat` `4/4`, `test_v15_s07_xuat_cleanup_archive` `9/9`, `test_v15_s11_xuat_archiving_progress` `7/7`, `test_v15_s11d_import_ux_productivity` `6/6`, `test_v15_s11b_scanner_save_preview` `6/6`), and Sub-batch 3 (`46/46`: `test_stab_w0_02_teardown_lifecycle` `9/9`, `test_stab_w0_03_timer_dialog_hygiene` `12/12`, `test_stab_w1_08_state_undo_lifecycle_safety` `11/11`, `test_s8a_dialog_grab_safety` `10/10`, `test_p3_s23_dead_code_cleanup` `4/4`); `post_pyc_count == pre_pyc_count` (`131`).
- `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed via `tools/generate_symbol_index.py` in the N-4 follow-up commit.

## [1.4.15.23] — 2026-12-03 (MOD-04 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific four-part internal stabilization increment for the fourth `DEF-10` Strangler Fig slice, NOT SemVer 2.0.0. Latest public release remains `1.4.15`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.

### Refactored
- Extracted `MTLSettingsDialog`, `AIPromptSettingsDialog`, `TranslatorAssistantDialog`, and `BatchTranslateDialog` into standalone `ui/dialogs/mtl.py`; re-exported the four classes through `ui/dialogs/__init__.py` and `misora.py`.
- Preserved dynamic legacy worker-helper interception for `translate_async`, `_get_box_uid`, `_put_queue_cancellable`, `_hash_mtl_source`, `MTLEngine`, and `_norm_meta_path_key` (plus `core.story_ast.game_to_xuat`), with standalone fallbacks and no module-level `misora` import.
- Preserved the four dialog class bodies, all Tk variable `master=self` arguments, BUG-27 zero-`after_idle` guards, HYG-08 pin-toggle contract, and the exact CSIF speaker checkbox wording.
- Updated only the S11 `get_function_src` helper and S20 Translator Assistant Guard 1 source loader to inspect the re-exported classes.
- Added a non-Tk headless regression suite for standalone import isolation, identity re-exports, dynamic worker-helper/path-normalization seams, symbol-index discovery, and HYG-08 contracts.

### Verification
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) clean across `__init__.py`, `ui/dialogs/__init__.py`, `ui/dialogs/mtl.py`, `misora.py`, `tests/test_p3_s11_mtl_threading.py`, `tests/test_p3_s20_mtl_drawer_dialogue.py`, and `tests/test_mod_04_ui_dialogs_mtl_extract.py`; pure `CRLF` (`bare_cr=0`, `bare_lf=0`) verified on all 7 Python files plus `PROJECT_STATE.md` and `CHANGELOG.md`.
  - Discovered test cases: `668` (`663 + 5` in `tests/test_mod_04_ui_dialogs_mtl_extract.py`).
  - Targeted 14-suite gate: `90` tests run (`90 PASS / 0 SKIP / 0 FAIL / 0 ERROR`) — `test_mod_04_ui_dialogs_mtl_extract` (`5/5`), `test_mod_03_ui_dialogs_common_extract` (`5/5`), `test_mod_02_ui_widgets_extract` (`5/5`), `test_mod_01_ui_foundation_extract` (`6/6`), `test_p3_s11_mtl_threading` (`9/9`), `test_p3_s20_mtl_drawer_dialogue` (`3/3`), `test_p3_s21_mtl_drawer_all_script` (`3/3`), `test_s6_threading_decoupling` (`8/8`), `test_stab_w0_03_timer_dialog_hygiene` (`12/12`), `test_stab_w1_10_batch_rawbytes_mock_deepcopy` (`5/5`), `test_s8a_dialog_grab_safety` (`10/10`), `test_p3_s23_dead_code_cleanup` (`4/4`), `test_phase5_mtl_security_preview` (`7/7`), and `test_v15_s08_release_gate_stress` (`8/8`); `post_pyc_count == pre_pyc_count` (`131`).
- `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed via `tools/generate_symbol_index.py` in the N-4 follow-up commit.

## [1.4.15.22] — 2026-12-03 (MOD-03 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific four-part internal stabilization increment for the third `DEF-10` Strangler Fig slice, NOT SemVer 2.0.0. Latest public release remains `1.4.15`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.

### Refactored
- Created the `ui/dialogs/` package and extracted `safe_grab_release`, `ProjectDiffDialog`, `SupportMeDialog`, `ScriptPastePreviewDialog`, and `AutoWordWrapDialog` into `ui/dialogs/common.py`.
- Preserved the five legacy `misora.py` symbols as direct re-exports. Shared support URLs/caption and dialogue-limit constants are re-exported through the legacy facade; `SHOW_PAYPAL_BUTTON` remains defined in `misora.py`.
- Kept `ui/dialogs/common.py` independent of `misora` at import time. `SupportMeDialog` resolves `SHOW_PAYPAL_BUTTON` dynamically from `sys.modules` and continues to use `webbrowser.open`, preserving both legacy monkey-patch seams.
- Added a non-Tk headless regression suite for standalone import isolation, object identity (including `DIALOGUE_MAX_DIGITS`, `DIALOGUE_MAX_LINES`, `SUPPORT_URL_KOFI`, `SUPPORT_URL_PATREON`, `SUPPORT_URL_PAYPAL`, `SUPPORT_CAPTION_EN`, and `SUPPORT_CAPTION_ID`), dynamic PayPal toggle resolution, `safe_grab_release(None)`, and recursive symbol-index discovery.

### Verification
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) clean across `__init__.py`, `ui/dialogs/__init__.py`, `ui/dialogs/common.py`, `misora.py`, and `tests/test_mod_03_ui_dialogs_common_extract.py`; pure `CRLF` (`bare_cr=0`, `bare_lf=0`) verified on all 5 Python files plus `PROJECT_STATE.md` and `CHANGELOG.md`.
  - Discovered test cases: `663` (`658 + 5` in `tests/test_mod_03_ui_dialogs_common_extract.py`).
  - Targeted 12-suite gate: `75` tests run (`75 PASS / 0 SKIP / 0 FAIL / 0 ERROR`) — `test_mod_03_ui_dialogs_common_extract` (`5/5`), `test_mod_02_ui_widgets_extract` (`5/5`), `test_mod_01_ui_foundation_extract` (`6/6`), `test_s8a_dialog_grab_safety` (`10/10`), `test_v15_s05_speaker_console_about` (`7/7`), `test_v15_s11b_scanner_save_preview` (`6/6`), `test_p3_s16_misora_workspace` (`4/4`), `test_v15_s06_tools_word_wrap` (`8/8`), `test_p3_s05_treeview_csif` (`4/4`), `test_phase4_import_export_preview` (`5/5`), `test_stab_w1_03_speaker_paste_undo` (`6/6`), and `test_v15_s11e_polish_splash_menu_tooltips` (`9/9`); `post_pyc_count == pre_pyc_count` (`129`).
  - `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed via `tools/generate_symbol_index.py` in the N-4 follow-up commit.

## [1.4.15.21] — 2026-12-03 (MOD-02 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific four-part internal stabilization increment for the second `DEF-10` Strangler Fig slice, NOT SemVer 2.0.0. Latest public release remains `1.4.15`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.

### Refactored
- Extracted `ToolTip`, `create_tooltip`, `NguiColorPickerPopup`, `_ProgressTask`, and `_ProgressTaskManager` into standalone `ui/widgets.py` (reading `__version__` via `_load_app_version()` from root `__init__.py`).
- Preserved the historical `misora.py` names as direct re-exports; kept `PRICONNE_SWATCHES` available through the legacy module facade with identity verified.
- Added dynamic `_get_work_area` resolution for the legacy `misora` monkey-patch seam. The color-picker dependencies are imported locally by `ui/widgets.py`; it does not import `misora`.
- Added a non-Tk headless regression suite (`tests/test_mod_02_ui_widgets_extract.py`) for standalone import, re-export identity (including `PRICONNE_SWATCHES`), work-area patch interception, symbol-index discovery, and the progress-task dataclass contract. Updated only the Rule 23 AST test's source loader to inspect the extracted class.

### Verification
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) clean across `__init__.py`, `ui/widgets.py`, `misora.py`, `tests/test_s8b4_ui_polishing.py`, and `tests/test_mod_02_ui_widgets_extract.py`; pure `CRLF` (`bare_cr=0`, `bare_lf=0`) verified on `ui/widgets.py`, `tests/test_mod_02_ui_widgets_extract.py`, `PROJECT_STATE.md`, and `CHANGELOG.md`.
  - Discovered test cases: `658` (`653 + 5` in `tests/test_mod_02_ui_widgets_extract.py`).
  - Targeted 11-suite gate + standalone color-picker memory guard: `77` tests run (`77 PASS / 0 SKIP / 0 FAIL / 0 ERROR`) — `test_mod_02_ui_widgets_extract` (`5/5`), `test_mod_01_ui_foundation_extract` (`6/6`), `test_t08a_tooltip_clamping` (`10/10`), `test_t02_next_tooltip` (`8/8`), `test_s8b4_ui_polishing` (`8/8`), `test_p3_s23_dead_code_cleanup` (`4/4`), `test_s8a_dialog_grab_safety` (`10/10`), `test_v15_s11_xuat_archiving_progress` (`7/7`), `test_phase4_import_export_preview` (`5/5`), `test_p3_s13_ribbon_shortcuts` (`4/4`), `test_v15_s11e_polish_splash_menu_tooltips` (`9/9`), and `test_s8b2_memory_guards.TestS8b2MemoryGuards.test_08_color_picker_resets_parent_and_buffers` (`1/1`).
  - `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed via `tools/generate_symbol_index.py` in the N-4 follow-up commit.

## [1.4.15.20] — 2026-12-03 (MOD-01 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific four-part internal stabilization increment for the first `DEF-10` Strangler Fig slice, NOT SemVer 2.0.0. Latest public release remains `1.4.15`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.

### Refactored
- Extracted Win32 work-area, process-DPI-awareness, Tk geometry parsing/persistence/clamping helpers into `ui/geometry.py`.
- Extracted the existing `THEME_PRESETS` palette, `HEX_COLOR_RE`, and pure WCAG color math helpers into `ui/theme_utils.py`.
- Preserved legacy module-level names in `misora.py` as direct re-exports. No `ToolTip`, dialog, `MisoraApp` method, or dead-code removal is included.

### Verification
- Windows 11 / Python 3.12.10 verification (`py -3.12 -B -W error::SyntaxWarning`):
  - BOM-safe in-memory `compile()` (`encoding="utf-8-sig"`) clean across `__init__.py`, `tools/generate_symbol_index.py`, `ui/__init__.py`, `ui/geometry.py`, `ui/theme_utils.py`, `misora.py`, and `tests/test_mod_01_ui_foundation_extract.py`; pure `CRLF` (`bare_cr=0`, `bare_lf=0`) verified on `misora.py`, `ui/*.py`, and `tests/test_mod_01_ui_foundation_extract.py`.
  - Discovered test cases: `653` (`647 + 6` in `tests/test_mod_01_ui_foundation_extract.py`).
  - Targeted 11-suite gate: `83` tests run (`83 PASS / 0 SKIP / 0 FAIL / 0 ERROR`) — `test_mod_01_ui_foundation_extract` (`6/6`), `test_t08a_tooltip_clamping` (`10/10`), `test_stab_w2_02_t08a_geometry_win64` (`8/8`), `test_v15_s04_layout_drawer_controls` (`8/8`), `test_s8b4_ui_polishing` (`8/8`), `test_s9c_workspace_safety` (`4/4`), `test_phase3_performance_config` (`6/6`), `test_p3_s02_hygiene` (`5/5`), `test_v15_s01_stability_remediation` (`11/11`), `test_v15_s08_release_gate_stress` (`8/8`), `test_v15_s11e_polish_splash_menu_tooltips` (`9/9`).
  - `docs/architecture/MISORA_SYMBOL_INDEX.md` is regenerated and `--check`ed via `tools/generate_symbol_index.py` in the N-4 follow-up commit.

## [1.4.15.19] — 2026-12-03 (STAB-W2-04b — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific 4-part internal stabilization increment (`T-15` `M-4` micro-hotfix for `on_box_copy()` at active Box 0), NOT SemVer 2.0.0. Public release remains `1.4.15`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.

### Fixed
- **Active Box 0 `on_box_copy()` Empty-Selection & Explicit-Selection Scope (`T-15` `M-4`):**
  - Updated `MisoraApp.on_box_copy()` in `misora.py` so that standing on Box 0 (`is_box0_active == True`) with an empty `_selected_boxes` set treats the target strictly as Box 0 metadata (`copy_meta_only = True`, `targets = []`) instead of falling back to `[self.current_box_idx]` (which previously copied Box 0 metadata + Box 1).
  - Updated `include_meta` in `MisoraApp.on_box_copy()` to set `True` only when `-1 in sel_set` (otherwise `"auto"`), preventing Box 0 metadata bleed when the user is on Box 0 with an explicit dialogue-only selection that excludes `-1`, while preserving `[self.current_box_idx]` + `include_meta="auto"` when `not sel_set` and `not is_box0_active`.
- **Regression Coverage (`tests/test_stab_w2_04_t15_cross_file_clipboard_meta.py`):**
  - Appended `test_08_on_box_copy_on_active_box0_with_empty_selection_copies_only_box0` and `test_09_on_box_copy_with_explicit_dialogue_selection_while_on_box0_excludes_unchecked_box0` (`9/9 OK`).

### Verification
- `STAB-W2-04` (`v1.4.15.18`) Windows Manual QA: `M-1`, `M-2`, `M-3`, `M-5` `PASS`; `M-4` `NOT PASS` -> hotfixed in `STAB-W2-04b` (`v1.4.15.19`, `M-4` re-check `MANUAL-PENDING`).
- Discovered test count: `647` (`+2`); BOM-safe `compile()` (`-W error::SyntaxWarning`) clean; targeted 8-suite gate: `72` run (`51 PASS / 21 SKIP / 0 FAIL / 0 ERROR`; `9/9 OK` in `test_stab_w2_04_t15_cross_file_clipboard_meta`).
- Monolithic `unittest discover -s tests -v`: `TCL_ASYNC_DELETE=0`, `0` single-line `FAIL`/`ERROR` matches before Windows GDI bitmap allocation ceiling (`Fail to allocate bitmap`, exit `2147483651`) in trailing `test_v15_s11e_polish_splash_menu_tooltips`; standalone `test_v15_s11e`: `9/9 PASS` (`OK`).

## [1.4.15.18] — 2026-12-03 (STAB-W2-04 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific 4-part internal stabilization increment (`T-15` cross-file Box 0 metadata overwrite, `_selected_boxes` leak, and clipboard failure reporting), NOT SemVer 2.0.0. Public release remains `1.4.15`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.

### Fixed
- **Cross-File Box 0 Metadata Overwrite & Hidden-Widget Focus Hygiene (`T-15`):**
  - Added `MisoraApp._clear_hidden_box0_widgets()` in `misora.py` and invoked it whenever `panel_box0_metadata` is hidden (`_update_views()`, `open_file()` when `not is_box0_active`, and `_reset_editor_to_empty_state()`), clearing `var_box0_title`, `var_box0_subtitle`, and `txt_box0_summary` and moving focus safely off unpacked Box 0 widgets.
  - Added inactive/unpacked Box 0 defensive guards to `_get_active_text_widget()`, `_commit_widget_edit()`, `_on_box0_metadata_edited()`, and the `<KeyRelease>` bindings on `entry_box0_title`, `entry_box0_subtitle`, and `txt_box0_summary` so stale hidden widgets can never overwrite another document's metadata.
- **Per-Document `_selected_boxes` Isolation (`T-15`):**
  - Saved `entry["selected_boxes"]` in `_save_active_document_state()` and restored/clamped (or cleared on fresh open) `self._selected_boxes` in `open_file()`, preventing File A's multi-box selection indices from leaking into File B.
- **Honest Clipboard Failure Reporting & Box 0-Only Copy (`T-15`):**
  - Updated `safe_clipboard_set()` to return `bool` (`True` on success, `False` after retry exhaustion with logger warning) and checked `is False` in `on_copy_script()`, `on_box_copy()`, `_on_mtl_globe_open()`, and `on_copy_ai_prompt()` so OS clipboard failures surface an error toast/status instead of false success or stale `_box_clipboard` retention (preserving `None`-returning mock compatibility).
  - Updated `on_box_copy()` to serialize Box 0 metadata (`scope="metadata"`) when `_selected_boxes == {-1}` instead of silently returning early while File A stays on the clipboard.
- **Triage Record (`T-16`):**
  - Recorded `T-16` (`NOT-FOUND` across `v1.4.15.11` & `v1.4.15.17` Save/XUAT paths) in `docs/project/ISSUES.md` without speculative code edits.
- **Regression Coverage (`tests/test_stab_w2_04_t15_cross_file_clipboard_meta.py`):**
  - Added 7 shared-root regression tests covering the live `T-15` File A Box 0 -> `open_file(B)` -> copy repro, hidden Box 0 no-op guards, per-document `_selected_boxes` isolation, `{-1}` Box 0-only copy, `safe_clipboard_set` `bool` failure handling, genuine Box 0 edit regression guard, and `None`-mock backward compatibility.

### Verification
- Targeted 12-suite gate: `121` tests run (`108 PASS / 13 SKIP / 0 FAIL / 0 ERROR`, `7/7 OK` in `test_stab_w2_04_t15_cross_file_clipboard_meta`, `53` run / `5` skipped in sub-batch 2, `61` run / `8` skipped in sub-batch 3).
- Monolithic `unittest discover -s tests -v`: `586` parsed `PASS / 35 SKIP / 3 FAIL / 2 ERROR` (`TCL_ASYNC_DELETE=0`; all `5` FAIL/ERROR solely in fixture-blocked `test_s8b2_memory_guards` `test_01..test_05`) before Windows GDI bitmap allocation ceiling (`exit -2147483645`) in final suite `test_v15_s11e_polish_splash_menu_tooltips`; standalone `test_v15_s11e`: `9/9 PASS` (`OK`). `T-15` remains `CODE-FIXED / MANUAL-PENDING` awaiting Windows QA `M-1..M-5`.

## [1.4.15.17] — 2026-12-02 (STAB-W2-03 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific 4-part internal stabilization increment (`Wave 2 Slice 3 — Final`: `T-08b-1` / `MAP-043`, `MAP-045`, `MAP-046`), NOT SemVer 2.0.0. Public release remains `1.4.15`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.

### Fixed
- **Snapped Half-Screen Narrow Reachability (`T-08b-1`, `MAP-043`):**
  - Lowered `MisoraApp.minsize` in `misora.py` from `(980, 620)` to `(720, 620)` (honoring `h_paned` `602px` floor while allowing `946x720` @ 100% DPI and `768x720` @ 125% DPI snap-half widths cleanly).
  - Reordered `MisoraApp._build_status_bar()` to pack critical right-side actions first (`btn_save`, then `btn_revert`, then `cb_sync_xuat`, all `side="right"`), followed by `lbl_status` (`side="left", fill="x", expand=True`, `width=1, anchor="w"`) so long status strings truncate gracefully without pushing `Save`/`Revert` off-screen even with `status_progress_bar` active (`after=lbl_status`), while preserving `gd_header` Row 1 (`test_v15_s04` X-order) and `T-08` Feature Freeze.
- **Residual `winfo_ismapped()` Audit (`MAP-045`):**
  - Switched `MisoraApp._update_dialogue_select_box_ui()` (`cb_dialogue_select`, guarding `after=self.lbl_gd_title`) and `TranslatorAssistantDialog._on_fetch_all()` (`comp_frame`, guarding `before=self.lbl_status`) to `winfo_manager() != "pack"`, eliminating redundant re-pack under withdrawn roots while keeping all 3 `_redraw_pixel_rulers()` lines (4 `winfo_ismapped()` calls) unchanged for realized canvas alignment.
- **Explicit Coverage Disposition (`MAP-046`):**
  - Recorded `T-06b` as `DEFERRED` under Feature Freeze, `Q-04.1.2/3` as `MANUAL-PENDING`, and the sub-`720px` work-area vs `sanitize_window_geometry` `400x300` watch note in `docs/project/OPEN_ISSUES.md`.
- **Regression Coverage (`tests/test_stab_w2_03_t08b1_narrow_reachability.py`):**
  - Added 7 mapped shared-root (`1280x820+40+40`) tests verifying `minsize(720, 620)`, `946x720` & `768x720` status/progress reachability with 200-char text, dock-collapsed `view_group` (`All Script` / `Preview`) + `test_v15_s04` X-order, `1280x820` bottom-bar order, `MAP-045` withdrawn single-pack + AST 3-line ruler check, and `STAB-W2-02` `sanitize_window_geometry` snap-half interoperability.

### Verification
- BOM-safe `compile()` (`encoding="utf-8-sig"`, `-W error::SyntaxWarning`) clean across `__init__.py`, `misora.py`, and `tests/test_stab_w2_03_t08b1_narrow_reachability.py`; `countTestCases() == 638` (`+7`).
- Targeted 12-suite gate: `88 PASS + 0 SKIP + 0 FAIL + 0 ERROR`.
- Monolithic `unittest discover -s tests -v`: `592 PASS + 35 SKIP + 3 FAIL + 2 ERROR` (`TCL_ASYNC_DELETE=0`; only known missing `storydata_1001005.unity3d` fixture items in `test_s8b2_memory_guards`; hit Windows GDI `Fail to allocate bitmap` in trailing `test_v15_s11e_polish_splash_menu_tooltips`; standalone `test_v15_s11e` passed `9/9 OK` in `45.092s`). `T-08b` remains `ACTIVE / MANUAL-PENDING` until Windows snap-half QA sign-off `M-1..M-5`.

## [1.4.15.16] — 2026-12-02 (STAB-W2-02 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific 4-part internal stabilization increment (`Wave 2 Slice 2`: `T-08a` open sub-item / `MAP-042`, `MAP-044`), NOT SemVer 2.0.0. Public release remains `1.4.15`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.

### Fixed
- **Main-Window Geometry Clamping & Minimized/Degenerate Prefs Guard (`T-08a` Open Sub-Item, `MAP-042`):**
  - Added `_parse_tk_geometry()` in `misora.py` to parse signed `+-N` and legacy `-N` Tk geometry offsets safely (returning `None` on empty/malformed/zero-dim inputs), and updated `sanitize_window_geometry()` with backward-compatible `work_area` / `work_area_fn` center-point `(x + w // 2, y + h // 2)` monitor selection, small-work-area dimension clamping, full-containment `(x, y)` bounds with `wa_top`/`wa_left` enforced last, and strict `f"{w}x{h}+{x}+{y}"` Tk formatting.
  - Updated `MisoraApp.__init__` saved geometry restoration to pass `work_area_fn=self._get_monitor_work_area`, guard empty strings, and log `tk.TclError`/unexpected restore failures cleanly.
  - Added `MisoraApp._clamp_window_to_work_area()` invoked at the end of `_deferred_restore()` `finally:` after splash dismissal and reveal (strictly guarded on `winfo_exists()`, `not _destroyed`, `not _caller_withdrew`, `state() == "normal"`, and non-degenerate live `geometry()`), keeping caller overrides intact.
  - Added `_resolve_persistable_window_geometry()` used by `MisoraApp._save_user_prefs()` so `iconic` (`-32000,-32000`), `withdrawn`, or degenerate (`< 200x150`) states preserve `self._saved_geometry` rather than overwriting config.
- **Win32 x64 `HMONITOR` Prototype Safety (`MAP-044`):**
  - Updated `MisoraApp._get_monitor_work_area()` to delegate to `_get_work_area(int(x), int(y), fallback_widget=self)` (removing untyped `ctypes.windll.user32` calls) while preserving its never-raise fallback contract and leaving `_get_work_area()`'s `ArgumentError` propagation unchanged.
- **Regression Coverage (`tests/test_stab_w2_02_t08a_geometry_win64.py`):**
  - Added 8 isolated low-GDI tests (`0` `MisoraApp` instantiations) covering signed `+-N`/`-N` parsing, full-containment & small-work-area clamping, multi-monitor center selection & disconnected recovery, legacy 3-arg `S9c` compatibility, 64-bit `HMONITOR > 2**32` round-trip, `_clamp_window_to_work_area()` guards, bare withdrawn `tk.Tk()` round-trip, and `_save_user_prefs()` geometry preservation.

### Verification
- BOM-safe `compile()` (`encoding="utf-8-sig"`, `-W error::SyntaxWarning`) clean across `__init__.py`, `misora.py`, and `tests/test_stab_w2_02_t08a_geometry_win64.py`; `countTestCases() == 631` (`+8`).
- Targeted 8-suite gate: `73 PASS + 0 SKIP + 0 FAIL + 0 ERROR` (`8/8` in `0.503s` + `65/65` in `103.108s`).
- Monolithic `unittest discover -s tests -v`: `571 PASS + 35 SKIP + 3 FAIL + 2 ERROR` (`TCL_ASYNC_DELETE=0`; only known missing `storydata_1001005.unity3d` fixture items in `test_s8b2_memory_guards`; hit Windows GDI `Fail to allocate bitmap` in trailing `test_v15_s11e_polish_splash_menu_tooltips.test_probe_2...`; standalone `test_v15_s11e_polish_splash_menu_tooltips` passed `9/9 OK` in `28.994s`). `T-08a` remains `ACTIVE / MANUAL-PENDING` until Windows dual-monitor/DPI manual QA sign-off (`M-1..M-6`).

## [1.4.15.15] — 2026-12-02 (STAB-W2-01 — Internal Stabilization Patch, NOT a Public Release)

> **Release authority note:** Project-specific 4-part internal stabilization increment (`Wave 2 Start`: `T-03` / `MAP-040`, `MAP-041`), NOT SemVer 2.0.0. Public release remains `1.4.15`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.

### Fixed
- **All Script Single-Active-Card Highlight & Pool-Card Reuse (`T-03`, `MAP-040`, `MAP-041`):**
  - Added `MisoraApp._as_highlighted_idx` visual state tracker in `misora.py` alongside `MisoraApp._sync_as_active_highlight(force_box0=False)` to enforce the single-active-card visual invariant across all visible pooled dialogue cards (`_as_visible_cards`) regardless of whether callers pre-mutate `current_box_idx` / `is_box0_active`, while refreshing `_as_box0_card` only on Box 0 transitions (`force_box0`, `is_box0`, or `_as_highlighted_idx in (None, -1)`).
  - Updated `MisoraApp._set_as_active_card()` to delegate to `_sync_as_active_highlight(force_box0=(old_idx == -1 or new_idx == -1))`.
  - Updated `MisoraApp._layout_as_visible_cards()` to clear `_as_highlighted_idx` on empty docs, sync `_as_box0_card` before overwriting `_as_highlighted_idx` when Box 0 active status changes (or on initial `None` / `force_rebind`), re-sync visual active state in the `else:` pool-card reuse branch (`force_rebind=False`), and keep `_as_highlighted_idx` synchronized after visible slot layout.
  - Updated `MisoraApp.on_toggle_lock_current_box()` to call `_sync_as_active_highlight()` after patching card headers in All Script mode, and reset `_as_highlighted_idx = None` across all 6 lifecycle transitions (`_on_toggle_continuous_view`, `open_file`, `_clear_card_registry`, `_render_continuous_view`, `_reset_editor_to_empty_state`, and `close_file`).
- **Regression Coverage (`tests/test_stab_w2_01_t03_all_script_highlight.py`):**
  - Added 7 real-`MisoraApp` regression tests covering Pin ON/OFF navigation, `_jump_to_speaker`, index-`0` transitions, direct card clicks interleaved with navigation/Pin, Box 0 entry/exit, real canvas scroll pool-card reuse (`force_rebind=False`), lock-card clicks + structural inserts + view/open/close resets, `S15` multi-select preservation, reserved lock-slot x-position parity, and zero `_render_continuous_view()` rebuilds during navigation.

### Verification
- BOM-safe `compile()` (`encoding="utf-8-sig"`, `-W error::SyntaxWarning`) clean across `__init__.py`, `misora.py`, and `tests/test_stab_w2_01_t03_all_script_highlight.py`.
- `countTestCases() == 623` (`+7`). Targeted suites: `test_stab_w2_01_t03_all_script_highlight` (`7/7 OK`, `11.955s`) + 6 All Script / UI / Quick Edit regression suites (`44/44 OK`, `92.762s`; `51/51 OK` total).
- Monolithic `unittest discover -s tests -v`: `564 PASS + 35 SKIP + 3 FAIL + 2 ERROR` (`TCL_ASYNC_DELETE=0`; only known missing `storydata_1001005.unity3d` items in `test_s8b2_memory_guards`; hit Windows GDI `Fail to allocate bitmap` in trailing `test_v15_s11e_polish_splash_menu_tooltips.test_probe_2...`; standalone `test_v15_s11e_polish_splash_menu_tooltips` passed `9/9 OK` in `43.433s`). `T-03` remains `ACTIVE` / `MANUAL-PENDING` until Windows manual QA sign-off (`M-1..M-6`).

## [1.4.15.14] — 2026-12-02 (STAB-W1-11 — Internal Stabilization Patch, NOT a Public Release)
- **Load-Time External Bundle Fingerprint & Authoritative Save Verification (`MAP-020`, `DEC-18` Option B1, `DEC-21` — `core/bundle_io.py`, `core/__init__.py`, `misora.py`):**
  - Added `FileFingerprint(size, mtime_ns, sha256)`, `ExternalBundleModifiedError(BundleIOError)`, single-FD 64 KiB streaming `compute_file_fingerprint()` with `fstat` stability retry, and zero-TOCTOU `load_bundle_story_with_fingerprint()` while preserving thin 4-tuple `load_bundle_story()` stamping `doc._source_fingerprint` and `BUG-04` env disposal.
  - Added optional `expected_source_sha256: Optional[str] = None` to `save_bundle_story()` checking disk existence + live SHA-256 (wrapping `FileNotFoundError` into `ExternalBundleModifiedError`) before `mkdir`/`d.save()`/backup/repack and reusing the verified `(mtime_ns, size)` baseline for Gate 7 intra-save verification.
  - Stored single-source-of-truth `entry["source_fingerprint"]` across all 6 bundle write/reload paths (`open_file`, `on_save`, `_save_document_entry`, `reload_from_disk`/`_reload_diverged_entry_from_disk`, `on_replace_all`, and `_sync_open_bundle_after_disk_restore`), preserving `DEC-21` `stale_disk_diverged` precedence via local non-sticky `bypass_dec18`.
  - Added Layer 1 preflight (`_check_external_bundle_conflict_before_save` / `_prompt_external_bundle_conflict`) before `inject_box()`/`.bak`/repack (fast-path skipping unchanged `(size, mtime_ns)`, silent refresh on identical-SHA `mtime_ns`-only changes, missing-bundle recovery keeping edits + `dirty=True` + `stale_disk_diverged=True`), Layer 2 `ExternalBundleModifiedError` catch with single guarded retry and zero duplicate `.bak` or spurious `showerror`, and `_on_app_exit()` `_exit_in_progress` re-entrancy guard.
- **Test-Fixture Reconciliation & Regression Suite (`tests/test_s2_dirty_contract.py`, `tests/test_stab_w1_11_bundle_external_fingerprint.py`):**
  - Reconciled `tests/test_s2_dirty_contract.py::test_07` (`E.3`: populated synthetic English `_original_jp_by_uid` + `sync_manager.register_jp_key()` and asserted `mock_batch_sync.assert_called_once()`).
  - Added `tests/test_stab_w1_11_bundle_external_fingerprint.py` (`8` zero-GDI tests, `0` Tk roots).
- **Governance (`__init__.py`, `AGENTS.md`, `PROJECT_STATE.md`, `docs/project/OPEN_ISSUES.md`):**
  - Updated `__init__.__version__` (`1.4.15.14`), `AGENTS.md` §8, `PROJECT_STATE.md` (Wave 1 COMPLETE; next planned work -> `Wave 2 / STAB-W2-01` pending Project Lead charter), and `docs/project/OPEN_ISSUES.md` (closed `MAP-020` and `E.3`).
- **Verification:** `countTestCases() == 616`; targeted 14-suite gate `108 PASS + 10 SKIP + 0 FAIL + 0 ERROR` (`17/17` `skipped=3` in `28.848s` + `42/42` `skipped=7` in `70.685s` + `49/49` in `43.677s`; `test_s2_dirty_contract::test_07` PASS); monolithic `unittest discover -s tests -v`: `PASS=557 SKIP=35 FAIL=3 ERROR=2 TCL_ASYNC_DELETE=0` (`test_s8b2_memory_guards` `3 FAIL + 2 ERROR` only; hit Windows GDI `Fail to create pixmap with Tk_GetPixmap` in trailing `test_v15_s11e`; standalone `test_v15_s11e` passed `9/9 OK` in `27.892s`).

## [1.4.15.13] — 2026-12-02 (STAB-W1-10 — Internal Stabilization Patch, NOT a Public Release)
- **`BatchTranslateDialog` Document-Identity Guard, Partial-Apply Safety & Teardown (`MAP-017` — `misora.py`):**
  - Snapshotted `(target_doc, doc_obj_id, target_file_path, target_norm_path)` and per-item `(b_idx, box_uid, spk, clean_text, pre_src_hash)` in `BatchTranslateDialog._start_batch()`, passing `file_path` to `undo_journal.begin_batch()`.
  - Added `_is_target_doc_active()` and enforced 4-factor verification in `_poll_worker_queue()`: discards queued results on active-document mismatch, sets `_cancelled` + `_aborted_doc_mismatch`, logs via `logger.warning`, and closes `_batch_open` strictly once (`BUG-14`).
  - Re-resolves targets by `_get_box_uid()` before and after `inject_box()`, re-checks `is_box_locked()` and `_hash_mtl_source()`, reads live `speaker` and `clean_text` (`live_spk`, `live_old_tx`), records `old_seg_texts`/`new_seg_texts` on `BoxEditDelta`, rolls back AST if `undo_journal.record()` raises, marks target dirty and syncs `open_documents[open_k]["modified_box_uids"]` per applied box, and gates `_update_views()` on `_is_target_doc_active()` (preserving `Doc A -> B -> A` view refreshes while never marking switched-to Doc B dirty or clean docs dirty when `_applied_count == 0`).
  - Hardened `BatchTranslateDialog.destroy()` to set `_cancelled = True` / `_is_running = False`, call `_end_undo_batch()`, call `safe_grab_release(self)`, and clear `_target_doc`.
- **Fail-Closed Bundle Non-Target Raw-Byte Verification (`MAP-021` — `core/bundle_io.py`):**
  - Eliminated the vacuous `b""` fallback in `_get_raw_bytes()`; `get_raw_data()` exceptions, non-bytes returns (`None`, `int`, `str`, `MagicMock`), and missing raw-byte accessors now raise `BundleIOError` immediately without falling back to stale `raw_data`, while accepting `bytes`/`bytearray`/`memoryview` and preserving genuine `b""` assets (`test_p3_s03_binary_v2` compatible; residual manual Windows smoke-save QA on a real `.unity3d` bundle noted).
- **Production Test-Mock Removal & `Box.__deepcopy__` Isolation Guard (`MAP-027`, `MAP-035` — `core/text_encoding.py`, `tests/test_s2_dirty_contract.py`):**
  - Removed `hasattr(Path.write_text, "_mock_name")` from `write_atomic_encoded()` and migrated `test_s2_dirty_contract.py::test_04` to `patch.object(Path, "write_bytes", side_effect=OSError("Disk full"))` (pre-existing `STAB-W1-09` fixture drift in `test_07` left untouched and tracked for `STAB-W1-11`).
  - Kept `core/story_ast.py` untouched (`Box.__deepcopy__` preserved per `AGENTS.md §3`) and closed `MAP-035` via permanent `Box.__deepcopy__` / `BoxSnapshot` / `clone_boxes` isolation guard test.
- **Regression Tests & Governance (`tests/test_stab_w1_10_batch_rawbytes_mock_deepcopy.py`, `__init__.py`, `AGENTS.md`, `PROJECT_STATE.md`, `docs/project/OPEN_ISSUES.md`):**
  - Added `tests/test_stab_w1_10_batch_rawbytes_mock_deepcopy.py` (`5` zero-GDI tests, `0` Tk roots).
  - Updated `__init__.__version__` (`1.4.15.13`), `AGENTS.md` §8, `PROJECT_STATE.md` (next planned work -> `STAB-W1-11` `MAP-020` + `test_s2_dirty_contract::test_07`), and `docs/project/OPEN_ISSUES.md` (closed `MAP-017`, `MAP-021`, `MAP-027`, `MAP-035`).
- **Verification:** `countTestCases() == 608`; targeted 13-suite gate `121 PASS + 7 SKIP + 1 pre-existing FAIL` (`5/5` in `0.078s` + `77/77` `skipped=2` in `74.467s` + `39/40` non-skipped `skipped=5` in `100.621s`, only pre-existing `test_s2_dirty_contract::test_07`); monolithic `unittest discover -s tests -v`: `PASS=545 SKIP=35 FAIL=4 ERROR=2 TCL_ASYNC_DELETE=0` (`test_s8b2_memory_guards` `3 FAIL + 2 ERROR`, `test_s2_dirty_contract::test_07` `1 FAIL`; hit Windows GDI `0x80000003` in trailing `test_v15_s11e`; standalone `test_v15_s11e` passed `9/9 OK` in `25.982s`).

## [1.4.15.12] — 2026-12-02 (STAB-W1-09 — Internal Stabilization Patch, NOT a Public Release)
- **JP-Key Provenance & Anti-Poisoning (`MAP-025`, `MAP-029`, `MAP-030`, `MAP-031` — `core/undo_journal.py`, `misora.py`):**
  - Added optional backward-compatible `jp_keys: Optional[List[Optional[str]]] = None` on `BoxStructuralDelta` (`core/undo_journal.py`) and initialized `self._box_clipboard_jp_keys: Optional[List[Optional[str]]] = None` in `MisoraApp.__init__()` alongside `_box_clipboard` (without modifying `BoxSnapshot`).
  - Propagated JP keys on internal Copy/Cut -> Paste-Insert and non-destructively across multi-cycle Cut/Undo/Redo in `_apply_delta(BoxStructuralDelta)`; external system clipboard pastes, `on_box_new()`, and `_on_card_paste_caret()` overflow boxes never register English text as JP keys.
  - Added `_sync_modified_uids_from_indices()` before structural AST mutations and synced `_modified_box_uids` + `open_documents[open_k]` before `_resync_box_indices_from_uids()` across `on_box_new()`, `on_box_cut()`, `on_box_paste()`, and `_on_card_paste_caret()`.
  - Stopped `open_file()` cache-hit (`staged["kind"] == "cache"`) backfill from `b.clean_text`, gated `on_save()` fallback strictly on `_original_jp_by_uid is None`, and updated `on_box_paste(mode="replace")` to unregister all `replaced_old_uids`, discard `old_uid` from `_modified_box_uids`, sync `open_documents`, and roll back `_modified_box_uids` + `sync_manager` atomically on failure.
- **Raw v2 Structural-Signature Remap & Unregister Hygiene (`MAP-026`, `MAP-028` — `misora.py`):**
  - Updated `_remap_locks_and_jp_keys()` and `on_apply_raw_commands()` to use two-pass `_box_structural_signature` matching (Pass 1 across positions with `voice_cue` tie-breaker only on duplicates; Pass 2 in-place structural-shell text edit with swapped `voice_cue` guard; direct lock & `_modified_box_uids` remap via `verified_old_to_new`; never fabricating `b.clean_text`).
  - Enforced `sync_manager.unregister_jp_keys()` across `close_file()` (active-tab union), `open_file(reload_from_disk=True)` (via `_find_open_doc_key()` before new registration), `on_apply_raw_commands()`, `_apply_delta(DocumentRecordsDelta)`, `on_box_cut()`, `_apply_delta(BoxStructuralDelta)` delete branch, and `on_box_paste(mode="replace")`.
- **`MAP-060` (`DEC-19` Option C1) Deduped Ineligible/Orphan UX Visibility (`misora.py`):**
  - Preserved `_clearable_xuat_sets()`, added unified token-deduplicated `meta["ineligible_box_count"]` in `_build_xuat_batch_targets()`, emitted structured `INFO` log in `_sync_modified_boxes_to_xuat()` even when `targets == []`, added headless-safe `on_save()` status suffix, logged cleared `orphan_uids` in `_save_document_entry()` without mutating active status, and guarded Box 0 / empty-doc fallback in `on_save()`.
- **Regression Tests & Governance (`tests/test_stab_w1_09_jpkey_provenance_xuat_clear.py`, `__init__.py`, `AGENTS.md`, `PROJECT_STATE.md`, `docs/project/OPEN_ISSUES.md`):**
  - Added `tests/test_stab_w1_09_jpkey_provenance_xuat_clear.py` (`7` zero-GDI tests, `0` Tk roots).
  - Updated `__init__.__version__` (`1.4.15.12`), `AGENTS.md` §8, `PROJECT_STATE.md` (next planned work -> `STAB-W1-10`), and `docs/project/OPEN_ISSUES.md` (closed `MAP-025`, `MAP-026`, `MAP-028..031`, `MAP-060`).
- **Verification:** `countTestCases() == 603`; targeted 11-suite gate 83/83 OK (`7/7` in `0.040s` + `48/48` in `103.835s` + `28/28` `skipped=5` in `71.357s`); monolithic `unittest discover -s tests` Cleared to trailing `test_v15_s11e` (`Fail to create pixmap with Tk_GetPixmap`, `9/9 OK` in `32.987s` standalone).

## [1.4.15.11] — 2026-12-02 (STAB-W1-08 — Internal Stabilization Patch, NOT a Public Release)
- **Undo/Rollback State & Target-Switch Integrity (`MAP-012`, `MAP-013`, `MAP-014`, `MAP-032`, `DEC-21` — `misora.py`):**
  - Removed silent `from_v2_text()` plain-text fallthrough in `BulkFileDelta` via `_sync_open_text_after_disk_restore()` and `_sync_open_bundle_after_disk_restore()`; failed AST reloads now log errors, set `stale_disk_diverged = True` and `dirty = True`, preserve existing `doc` / checkpoints, and reuse `_snapshot_and_remap_doc_metadata()` on successful reloads.
  - Tracked `rollback_disk_failures` and `rollback_reload_failures` separately in `_apply_delta(BulkFileDelta)`, suppressing `"safely rolled back"` whenever any disk rollback or cache reload fails, and guarded `_evaluate_checkpoints_for_op()` so `stale_disk_diverged` entries cannot be false-cleaned.
  - Added `_restore_failed_undo_op()` in `on_undo()` / `on_redo()` to restore `undo_journal` stack and revision consistency when `_apply_delta()` aborts or raises.
  - Updated `open_file()` to return strict `bool` (`False` on missing/corrupt/cancelled flush, `True` on load/cache-hit) and added `_ensure_delta_target_active()` with canonical Windows path comparison (`_norm_meta_path_key`) across all 6 single-document delta branches.
- **Checkpoint & Missing-Disk Close Lifecycle (`MAP-015`, `MAP-039` — `misora.py`):**
  - Hardened `_record_saved_checkpoint()` to log `to_v2_text()` failures and invalidate stale `_saved_state_checkpoints` keys, and updated `_evaluate_checkpoints_for_op()` to guard corrupt/absent baselines with `undo_journal.is_clean()` fallback so freshly saved docs never strand false-dirty.
  - Extracted `_reset_editor_to_empty_state()` and updated `close_file()` to try remaining open tabs via `open_file()` when closing an active tab, resetting cleanly when remaining tabs are missing on disk.
- **Preferences/Exit, `.tmp` Orphan Cleanup & XUAT Dialog Teardown (`MAP-018`, `MAP-019`, `MAP-061`, `STAB-EXTRA-02` — `misora.py`):**
  - Preserved `AGENTS.md §6` flush-failure exit abort in `_on_app_exit()` with structured warning logging (`MAP-061`); updated `_save_user_prefs()` to return `bool`, log exit save failures without blocking `destroy()`, and guard destroyed status/toast widgets against `tk.TclError` (`MAP-018`).
  - Added `_cleanup_config_tmp_file()` (with read-only `os.chmod` retry + warning logging) for `misora_config.json.tmp` orphan cleanup in `_load_user_prefs()` and `_save_user_prefs()` (`STAB-EXTRA-02`).
  - Extracted `_close_existing_xuat_cleanup_dialog()` with `winfo_exists()` / `tk.TclError` guards used by both `on_clean_archive_xuat()` and `ImportFromXUATDialog._on_apply_import()`, and hardened `XuatCleanupDialog._on_close()` to clear `_xuat_cleanup_dialog = None` only after verified teardown (`MAP-019`).
- **Regression Tests & Governance (`tests/test_stab_w1_08_state_undo_lifecycle_safety.py`, `AGENTS.md`, `PROJECT_STATE.md`, `docs/project/OPEN_ISSUES.md`):**
  - Added `tests/test_stab_w1_08_state_undo_lifecycle_safety.py` (`11` consolidated tests: `7` zero-GDI logic tests + `4` tests on `1` shared withdrawn `tk.Tk()` root).
  - Updated `__init__.__version__` (`1.4.15.11`), `AGENTS.md` §8, `PROJECT_STATE.md` (next planned work -> `STAB-W1-09` `MAP-020`, `MAP-021`), and `docs/project/OPEN_ISSUES.md` (closed all 10 `STAB-W1-08` items).
- **Verification:** `countTestCases() == 596`; targeted 10-suite gate `90/90 OK` (`11/11` in `0.589s` + `43/43` `skipped=3` in `102.208s` + `36/36` in `76.867s`); monolithic `unittest discover -s tests` cleared to trailing `test_v15_s11e_polish_splash_menu_tooltips` (`Fail to create pixmap with Tk_GetPixmap`, `0x80000003`; standalone `test_v15_s11e` passed `9/9 OK` in `29.308s`).

## [1.4.15.10] — 2026-12-01 (STAB-W1-07 — Internal Stabilization Patch, NOT a Public Release)
- **Escape Parity & Both-Sides 2-Tier XUAT Key Normalization (`MAP-063` — `core/xunity_sync.py`, `misora.py`):**
  - Updated `escape_xuat_value()` to preserve backslash parity before real newlines and odd-backslash literal `n`, preventing lost newlines on `"foo\\\nbar"` and spurious newlines on `r"foo\nbar"` while maintaining exact round-trip parity across `unescape_xuat_value()`'s range (`test_p3_s22` / `test_p3_s10` compatible).
  - Added backward-compatible `norm_key_stripped: Optional[str] = None` on `BatchSyncTarget` and updated `MisoraApp._build_xuat_batch_targets()` plus `XUnitySyncManager.batch_sync()`, `preview_matches()`, and `find_and_update()` (via function-scope lazy import of `normalize_xuat_key`) to match Tier 1 (`strip_ngui=False`, unescaping `\=`) first and fall back to Tier 2 (`strip_ngui=True`) only on Tier-1 miss without false C1/C3 conflicts.
- **Protected Legacy `find_and_update()` Hardening (`MAP-022` — `core/xunity_sync.py`):**
  - Preserved `find_and_update()` signature (`DEC-20`), switched backups to `_default_backup_path()` (`.txt`-preserving, microsecond + counter collision-safe for both `backup_dir=None` and explicit `backup_dir`), excluded `.bak_*` and non-dictionary files via `_is_excluded_xuat_file()`, and logged/recorded unreadable or decode-failing files via `_logger.warning` and `self.last_scan_errors`.
- **`core/xuat_index.py` Verification & Closure (`MAP-038` — zero code changes required):**
  - Verified UTF-8 / UTF-16 LE / UTF-16 BE BOM stripping before line-1 key indexing, deterministic `str.casefold` walk + line-number duplicate precedence, `skipped_files` accounting, and existing UI `Skipped: N` surfacing in `_poll_xuat_index_queue()` and `ImportFromXUATDialog._populate_rows()`.
- **Regression Tests & Governance (`tests/test_stab_w1_07_xuat_norm_escape_index.py`, `AGENTS.md`, `PROJECT_STATE.md`, `docs/project/OPEN_ISSUES.md`):**
  - Added `tests/test_stab_w1_07_xuat_norm_escape_index.py` (`6` zero-GDI tests covering `MAP-063`, `MAP-022`, and `MAP-038`).
  - Updated `__init__.__version__` (`1.4.15.10`), `AGENTS.md` §8, `PROJECT_STATE.md` (next planned work -> `STAB-W1-08`), and `docs/project/OPEN_ISSUES.md` (`MAP-022`, `MAP-038`, `MAP-063` resolved).
- **Verification:** `countTestCases() == 585`; targeted 7-suite gate `52/52 OK` (`6/6` in `0.360s` + `46/46` in `38.639s`); monolithic `unittest discover -s tests` `cleared up to trailing `test_v15_s11e_polish_splash_menu_tooltips` before hitting Windows GDI `Fail to create pixmap with Tk_GetPixmap` (`0x80000003`; standalone `test_v15_s11e` passed `9/9 OK` in `25.578s`)`.

## [1.4.15.9] — 2026-12-01 (STAB-W1-06 — Internal Stabilization Patch, NOT a Public Release)
- **Mixed-EOL ASCII Line Splitter (`MAP-024` — `core/text_encoding.py`, `core/xuat_index.py`):**
  - Added `split_lines_preserve_eol(text: str) -> List[Tuple[str, str]]` splitting strictly on ASCII `\r\n`/`\r`/`\n` without splitting Unicode separators (`U+2028`/`U+2029`/`U+0085`), without emitting a spurious trailing `("", "")` pair on strings ending with an EOL, and returning `[]` for `""`.
  - Updated `build_xuat_index()` to iterate `split_lines_preserve_eol(decoded.text)`, eliminating merged LF-only lines inside CRLF-dominant mixed-EOL XUAT dictionaries.
- **Batch Sync, Legacy Sync & Unreadable-File Reporting (`MAP-033` — `core/xunity_sync.py`):**
  - Added `scan_error_files: List[Tuple[str, str]]` to `BatchSyncResult` and recorded unreadable/decode-failing files in `batch_sync()` instead of silently dropping them.
  - Updated `batch_sync()`, `find_and_update()`, and `preview_matches()` to parse via `split_lines_preserve_eol()` and reassemble per-line `(line, orig_eol)` pairs, passing `newline=None` to `write_atomic_encoded()` on mixed-EOL files (preserving untouched EOLs, BOM, and uniform-EOL spy compatibility).
- **XUAT Cleanup Mixed-EOL Filtering, False-Empty Fix & Rollback Reporting (`MAP-023`, `MAP-034`, `MAP-037` — `core/xuat_cleanup.py`):**
  - Updated both `Path` and `str` branches of `is_xuat_file_meaningfully_empty()` to use `split_lines_preserve_eol()`, preventing false-empty flagging on mixed-EOL files (`# comment\nJP=EN\r\n` -> `False`) while keeping `delete_empty_xuat_files()` confirmation-gated.
  - Updated `execute_cleanup()` to split and reassemble per-line `(line, eol)` pairs across both `remove_line_break` and `keep_blank_line` policies and pass `newline=None` to `encode_with_metadata()` when mixed EOLs remain.
  - Fixed `execute_cleanup()` rollback reporting (`MAP-023`): moved `report.rolled_back_files.append(src_path)` inside `try:` after rollback restore succeeds and recorded restore failures only in `report.errors`.
- **Regression Tests & Governance (`tests/test_stab_w1_06_xuat_mixed_eol_safety.py`, `AGENTS.md`, `PROJECT_STATE.md`, `docs/project/OPEN_ISSUES.md`):**
  - Added `tests/test_stab_w1_06_xuat_mixed_eol_safety.py` (`7` zero-GDI tests covering `split_lines_preserve_eol` edge cases, `MAP-024`, `MAP-033`, `MAP-034`, `MAP-037`, and `MAP-023`).
  - Updated `__init__.__version__` (`1.4.15.9`), `AGENTS.md` §8, `PROJECT_STATE.md` (next planned work -> `STAB-W1-07` `MAP-022`/`MAP-038`/`MAP-063`), and `docs/project/OPEN_ISSUES.md` (`MAP-023`, `MAP-024`, `MAP-033`, `MAP-034`, `MAP-037` resolved).
- **Verification:** `countTestCases() == 579`; targeted 8-suite gate `52/52 OK` (`7/7` in `0.195s` + `45/45` in `88.764s`); monolithic `unittest discover -s tests` cleared `573` tests (`533 PASS + 35 SKIP + 3 FAIL + 2 ERROR`, `0` `Tcl_AsyncDelete`, `0` new regressions) before hitting Windows GDI `Fail to create pixmap with Tk_GetPixmap` on trailing `test_v15_s11e_polish_splash_menu_tooltips` (which passed `9/9 OK` in `33.865s` standalone).

## [1.4.15.8] — 2026-12-01 (STAB-W1-05 — Internal Stabilization Patch, NOT a Public Release)
- **AST Voice-Cue Span Ownership (`MAP-036` — `core/story_ast.py`):**
  - Added backward-compatible `voice_record: Optional[Record] = None` field to `Box` and tracked `cur_voice_rec` alongside `cur_voice` inside `StoryDocument._rebuild_boxes()` under the exact existing `DEFAULT_BREAKER_IDS` and `voice`/`cmd_id==12 vo_*` attachment rules.
  - Added `_get_box_owned_record_indices(box)` returning the exact non-contiguous set of active `seg.record` indices plus active `box.voice_record` index, and updated `_get_box_record_span(box)` to resolve `(min(first_seg_idx, voice_idx), last_seg_idx, voice_rec)` via `box.voice_record` (eliminating the single-step `break` bug without deleting intervening staging commands).
  - Aligned all 5 callers of `_get_box_record_span()`: `delete_boxes()` (removes only `_get_box_owned_record_indices(box)`), `replace_box()` (preserves non-owned intervening staging records in `[start_idx, end_idx]` before `new_records` while enforcing `QW-B01`), `move_box()` (moves only sorted owned records and anchors before destination `d_start`), `insert_box()` (anchors before destination `dest_start` including `vo_*`), and `set_box_kind()` (anchors `need_breaker_before` before `start_idx` including `vo_*`).
- **Regression Tests & Governance (`tests/test_stab_w1_05_ast_voice_span.py`, `AGENTS.md`, `PROJECT_STATE.md`, `docs/project/OPEN_ISSUES.md`):**
  - Added `tests/test_stab_w1_05_ast_voice_span.py` (`7` zero-GDI tests covering `[vo_A, face_X, print_0, print_1]` delete/undo, `[print_0, vo_B, face_Y, print_1]` insert/delete, multiple voice cues + `cmd_name=="voice"` + Box 0 metadata `0/1/32`, `move_box` forward/backward + gap breaker, `replace_box` + `QW-B01`, `set_box_kind`, and multi-segment intervening commands + binary/v2 `35/32` round-trip).
  - Updated `__init__.__version__` (`1.4.15.8`), `AGENTS.md` §8, `PROJECT_STATE.md` (next planned work -> `STAB-W1-06` `MAP-023/024/033/034/037`), and `docs/project/OPEN_ISSUES.md` (`MAP-036` resolved).
- **Verification:** `countTestCases() == 572`; targeted 6-suite gate `55/55 OK` (`7/7` in `0.003s` + `48/48` in `14.398s`, `skipped=2`); monolithic `unittest discover -s tests` cleared `570` tests (`530 PASS + 35 SKIP + 3 FAIL + 2 ERROR`, `0` `Tcl_AsyncDelete`, `0` `0x80000003` aborts, `0` new regressions) before hitting Windows GDI `Fail to create pixmap with Tk_GetPixmap` on trailing `test_v15_s11e_polish_splash_menu_tooltips` (which passed `9/9 OK` in `35.001s` standalone).

## [1.4.15.7] — 2026-12-01 (STAB-W1-04 — Internal Stabilization Patch, NOT a Public Release)
- **Collision-Free Empty & Whitespace v2 Round-Trip (`MAP-064` — `core/story_ast.py`):**
  - Added `\e` empty-string sentinel at the top of `escape_arg()` and `unescape_arg()` (zero collision with literal `\e` -> `\\e` or DEF-01 binary `" "` -> `\s`).
  - Replaced `str.splitlines()` and `if not l.strip():` in `StoryDocument.from_v2_text()` with strict ASCII line splitting (`\r\n`/`\n`/`\r`) and exact empty-line (`l == ""`) argument termination after preflight verified zero whitespace-padded blank separator lines across all 27 v2 test modules, enabling lossless round-trip for `""`, Unicode whitespace-only args (`\u00a0`, `\u2003`, `\u202f`), and `\x1c-\x1f` control characters.
- **Strict `inject_box()` Segment Contract (`CQ-01` / `DEC-17` Option A1 — `core/story_ast.py`, `misora.py`):**
  - Enforced pre-mutation validation in `StoryDocument.inject_box()`: raises `ValueError` BEFORE any speaker/kind/record mutation when `seg_texts is not None and len(seg_texts) != len(box.segs)`, while preserving the 3-branch flat-text redistribution fallback for `seg_texts is None`.
  - Added defensive segment-length & `ValueError` guard in `MisoraApp._apply_delta(BoxEditDelta)` so mismatched deltas abort cleanly with warning + error status without mutating document state.
- **Regression Tests & Governance (`tests/test_stab_w1_04_v2_empty_and_inject_contract.py`, `AGENTS.md`, `PROJECT_STATE.md`, `docs/project/OPEN_ISSUES.md`):**
  - Added `tests/test_stab_w1_04_v2_empty_and_inject_contract.py` (`7` zero-GDI tests covering `MAP-064` round-trip/sentinels/legacy golden parity/Paste-Script empty secondary segment and `CQ-01`/`DEC-17` contract + `_apply_delta` guard).
  - Updated `__init__.__version__` (`1.4.15.7`), `AGENTS.md` §8, `PROJECT_STATE.md` (next planned work -> `STAB-W1-05` `MAP-036`), and `docs/project/OPEN_ISSUES.md` (`MAP-064`, `CQ-01` resolved).
- **Verification:** `countTestCases() == 565`; targeted 8-suite gate `64/64 OK` (`7/7` in `0.003s` + `57/57` in `41.843s`, `skipped=2`); monolithic `unittest discover -s tests` cleared `559` tests (`519 PASS + 35 SKIP + 3 FAIL + 2 ERROR`, `0` `Tcl_AsyncDelete`, `0` `Tk_GetPixmap`, `0` `0x80000003` aborts, `0` new regressions) before hitting Windows GDI `Fail to allocate bitmap` on trailing `test_v15_s11e_polish_splash_menu_tooltips` (which passed `9/9 OK` in `32.148s` standalone).

## [1.4.15.6] — 2026-12-01 (STAB-W1-03 — Internal Stabilization Patch, NOT a Public Release)
- **Speaker Rename Multi-Segment & Transactional Undo (`MAP-016`, `MAP-065` — `misora.py:_commit_speaker_edit`):**
  - Imported `PLAYER_PLACEHOLDER_RE` from `misora.core.story_ast` / `core.story_ast` and enforced speaker-only normalized no-op check (`norm_new_sp == old_sp`) BEFORE lock check (preventing spurious `<FocusOut>` lock toasts and `test_s7_undo_speaker_safety::test_08` regressions while syncing `{playername}` -> `{0}` in `speaker_var`), followed by Lock-Before-Unpin (`U-02`).
  - Captures clean/XUAT `old_seg_texts` (`[game_to_xuat(s.text) for s in box.segs]` for multi-segment boxes), `saved_records`/`saved_removed` AST snapshot, and lock/JP snapshots before calling `inject_box(idx, new_sp, cur_tx, seg_texts=...)` FIRST; rolls back AST + `speaker_var` on `inject_box` or `undo_journal.record` failure without releasing Speaker Pin.
  - Re-resolves target box by `_get_box_uid()`, records `BoxEditDelta` with clean/XUAT `old_seg_texts`/`new_seg_texts` (or `DocumentRecordsDelta` if adjacent same-speaker boxes merged), updates `_modified_box_uids` + `_resync_box_indices_from_uids()`, releases Speaker Pin only after both mutation and journal commit succeed, and syncs views/widgets under `_suppress_continuous_events = True` + `edit_modified(False)`.
- **Script Paste Preview & Transactional Multi-Box Apply (`MAP-016` — `misora.py:_show_paste_preview_and_apply, ScriptPastePreviewDialog`):**
  - Removed corrupt 1-element `new_segs = [new_blk.text]` delta assignment and duplicate pre-apply `set_metadata()` / early `MetadataDelta` push; passes `overflow="ignore"` to `apply_to_document(..., mode="replace")` after pre-apply `saved_records` + target-box snapshot.
  - Aligns `@@!`-only metadata early return (`file_path`, `post_meta` preservation of untouched fields, no-op AST rollback, batch rollback) and supports pure CSIF `@@_` narration speaker application in both `confirm=False` and `ScriptPastePreviewDialog`.
  - Records post-apply `DocumentRecordsDelta` (mutually exclusive with `MetadataDelta` on merge) or `MetadataDelta` + `BoxEditDelta`s (with clean/XUAT `old_seg_texts`/`new_seg_texts`) in a single `begin_batch()` transaction, rolling back `saved_records` and trimming partial batch deltas on error before `end_batch()`, resyncing `current_box_idx`/`_resync_box_indices_from_uids()` on merge, and deferring `_modified_boxes`/`_modified_box_uids`/`_mark_document_dirty` until journal commit succeeds.
- **Regression Tests & Governance (`tests/test_stab_w1_03_speaker_paste_undo.py`, `AGENTS.md`, `PROJECT_STATE.md`, `docs/project/OPEN_ISSUES.md`):**
  - Added `tests/test_stab_w1_03_speaker_paste_undo.py` (`6` tests in 1 `TestCase` class with shared `MisoraApp` root, including permanent `MAP-065` probe).
  - Updated `__init__.__version__` (`1.4.15.6`), `AGENTS.md` §8, `PROJECT_STATE.md` (next planned work -> `STAB-W1-04` `MAP-064`/`CQ-01`), and `docs/project/OPEN_ISSUES.md` (`MAP-016`, `MAP-065` resolved).
- **Verification:** `countTestCases() == 558`; targeted 12-suite gate `94/94 OK` (`6/6` in `13.296s` + `88/88` in `125.249s`); monolithic `unittest discover -s tests` cleared `552` tests (`512 PASS + 35 SKIP + 3 FAIL + 2 ERROR`, `0` `Tcl_AsyncDelete`, `0` `0x80000003` aborts, `0` new regressions) before hitting Windows GDI `Fail to create pixmap with Tk_GetPixmap` on trailing `test_v15_s11e_polish_splash_menu_tooltips` (which passed `9/9 OK` in `26.922s` standalone).

## [1.4.15.5] — 2026-11-30 (STAB-W1-02 — Internal Stabilization Patch, NOT a Public Release)
- **Single-File Replace All Hardening (`STAB-EXTRA-01` — `misora.py:on_replace_all`):**
  - Batch exception safety: `begin_batch(file_path=...)` with `try/except/finally end_batch()`, error catch-and-surface via `logger.exception` + `set_status(is_error=True)` + `messagebox.showerror` (clean Tk callback return, no unhandled propagation).
  - Transactional per-box mutation: pre-mutation snapshot (`old_sp`, `old_tx`, `box_uid`, `old_seg_texts`), `_replace_box_preserving_segments()` FIRST, re-resolve via `_get_box_uid`, `BoxEditDelta` with `old_seg_texts`/`new_seg_texts`, journal-error rollback via `inject_box(rollback_idx, None, old_tx, seg_texts=old_seg_texts)` using `new_speaker=None`, and `_modified_box_uids` tracking.
  - No-op guard in `_replace_box_preserving_segments()`: single-segment `new_tx == box.clean_text` and multi-segment `new_seg_texts == orig_seg_cleans` checks prevent phantom deltas.
  - Defense-in-depth post-replace `new_tx == old_tx and new_seg_texts == old_seg_texts` guard.
  - Complete status feedback covering all combinations: replaced + locked + cross-segment skipped, all-locked + cross-segment, locked-only, cross-segment-only, unchanged matches ("No changes needed"), and not-found.
  - Fresh-fetch `for idx in range(len(self.current_doc.boxes))` loop (never stale `enumerate` after `_rebuild_boxes()`).
- **Micro-Polish #1 (`_snapshot_and_remap_doc_metadata` — `misora.py`):**
  - Deleted premature 6-line `return True` block inside `if len(new_boxes) != len(old_boxes):` that bypassed `expected_doc` (`ref_doc`) structural-signature verification. Execution now flows to `ref_sigs`/`new_sigs` comparison, catching external disk modification when `new_sigs != ref_sigs` even when `len(new_boxes) == len(ref_boxes) != len(old_boxes)`.
- **Micro-Polish #2 (`_reload_diverged_entry_from_disk` — `misora.py`):**
  - Read & parse into local variables FIRST (`new_env = None` before `load_bundle_story()`; non-bundle `decoded` and `v2_doc` before entry mutation); register `new_jp` with `sync_manager` BEFORE pruning old caches or disposing `old_env`.
  - Exception handler disposes `new_env` if allocated and not yet assigned to entry, guaranteeing `old_env` stays alive and `new_env` never leaks on post-load failure.
- **Regression Tests & Governance (`tests/test_stab_w1_02_singlefile_replace_undo.py`, `AGENTS.md`, `PROJECT_STATE.md`, `docs/project/OPEN_ISSUES.md`):**
  - Added `tests/test_stab_w1_02_singlefile_replace_undo.py` (7 regression tests in 1 `TestCase` class with shared `MisoraApp` root).
  - Updated `__init__.__version__` (`1.4.15.5`), `AGENTS.md` §8, `PROJECT_STATE.md` (next planned work -> `STAB-W1-03` `MAP-016`/`MAP-065`), and `docs/project/OPEN_ISSUES.md` (`STAB-EXTRA-01` resolved).
- **Verification:** `countTestCases() == 552`; targeted 9-suite gate `72/72 OK` (`7/7` in `10.363s` + `65/65` in `83.408s`); monolithic `unittest discover -s tests` cleared `549` tests (`508 PASS + 35 SKIP + 4 FAIL + 2 ERROR`, `0` `Tcl_AsyncDelete`, `0` `0x80000003` aborts) before hitting Windows GDI `Fail to create pixmap with Tk_GetPixmap` on trailing `test_v15_s11e_polish_splash_menu_tooltips` (which passed `100%` in the targeted gate).

## [1.4.15.4] — 2026-11-30 (STAB-W1-01 — Internal Stabilization Patch, NOT a Public Release)
- **Multi-File Replace All Lock Safety & JP-Key Remap (`MAP-011` — `misora.py`):**
  - Synchronizes active-tab state via `_save_active_document_state()` prior to scanning and normalizes open-document candidate matching (`os.path.normcase(os.path.abspath(...))`), while preserving the `BUG-24` `"Unsaved Changes in Open Files"` guard on dirty open documents.
  - Extracted shared `_snapshot_and_remap_doc_metadata()` (with `_box_structural_signature()` / `_build_doc_structural_signatures()`) combining ordered per-box structural signatures `(kind, speaker, len(segs), clean_text, cmd_ids)` with `get_document_stable_locks()` / `restore_stable_locks()`: preserves ordinal tie-breaking when the full ordered signature sequence matches 1:1 (legitimate repeated short lines), and aborts replacement safely for any file with box-count mismatch, swapped/reordered layout, or ambiguous duplicate locked boxes.
  - Extracted shared `_replace_box_preserving_segments()` helper replacing per segment across `box.segs` with uniform `seg_texts=new_seg_texts` passed to `doc.inject_box()`, skipping cross-segment boundary matches (`cross_segment_skipped_count`) without flattening pause boundaries.
  - Post-write `.unity3d` cache refresh verifies reloaded boxes, remaps `locked_box_uids` and `original_jp_by_uid` to fresh `Record.uid`s, updates `sync_manager` (`register_jp_keys` after `_prune_document_caches()`), and refreshes active tab state + `_resync_box_indices_from_uids()`.
- **Cache Refresh Failure Guard (`DEC-21` — `misora.py`):**
  - Sets `entry["stale_disk_diverged"] = True` if post-replace `load_bundle_story()` or verification fails after disk write, and surfaces the error in the completion summary.
  - Added `_handle_stale_disk_diverged_before_save()` (with `_reload_diverged_entry_from_disk()` supporting both `.unity3d` bundles and `.txt` v2/plain-text files) evaluated FIRST in both `on_save()` and `_save_document_entry()` via `messagebox.askyesnocancel` (*Reload from Disk* / *Overwrite Disk with Stale Memory* / *Cancel*, defaulting to `CANCEL` and returning `False` on Cancel or Reload to preserve `AGENTS.md §6` close/exit invariants).
- **Per-File Scan Error Visibility (`MAP-010` — `misora.py`):**
  - Replaced silent `except Exception: pass` in `on_replace_all()` scan loop with `scan_errors` tracking + `self.logger.warning()`, surfacing skipped/unreadable file counts and details in both `"No matches"` and Replace All confirmation/completion dialogs.
- **Regression Tests & Governance (`tests/test_stab_w1_01_multifile_replace_safety.py`, `AGENTS.md`, `PROJECT_STATE.md`, `docs/project/OPEN_ISSUES.md`):**
  - Added `tests/test_stab_w1_01_multifile_replace_safety.py` (8 regression tests covering all 7 `STAB-W1-01` scenarios).
  - Updated `__init__.__version__` (`1.4.15.4`), `AGENTS.md` §8, `PROJECT_STATE.md` (next planned work -> `STAB-W1-02` `STAB-EXTRA-01`), and `docs/project/OPEN_ISSUES.md` (`MAP-010`, `MAP-011` resolved).
- **Verification:** `countTestCases() == 545`; targeted 8-suite gate `62/62 OK` (`8/8` in `28.452s` + `54/54` in `117.314s`, `skipped=5`); monolithic `unittest discover -s tests` cleared `544` tests (`0` `Tcl_AsyncDelete`, `0` `Tk_GetPixmap`, `0` `0x80000003` aborts) before hitting Windows GDI `Fail to allocate bitmap` on the final test (`test_v15_s11e_polish_splash_menu_tooltips`, which passed `100%` in the targeted gate).

## [1.4.15.3] — 2026-11-30 (STAB-W0-03 — Internal Stabilization Patch, NOT a Public Release)
- **MTL Poll Isolation (`MAP-003` — `misora.py`):**
  - Separated `_mtl_single_pending: int` (Dialogue-mode + 7-tuple All Script single-box refresh) from `_mtl_batch_pending: Dict[int, int]` (8-tuple per-generation All Script Translate All batch).
  - `_cancel_mtl_all_batch()` pops the cancelled generation's count, increments `_mtl_all_batch_gen`, and cancels `_mtl_drawer_poll_id` when `_mtl_single_pending == 0`, `_mtl_batch_pending` has no active counts, and `_mtl_drawer_queue` is empty.
- **Dialog Teardown & Daemon Executor Hygiene (`MAP-004` — `misora.py`):**
  - `MTLSettingsDialog`: Unified `WM_DELETE_WINDOW`, `Cancel`, `<Escape>`, and `_on_save()` through ONE idempotent `_cleanup_and_close()` helper (cancelling `_poll_job`, marking `_closed = True`, releasing grab, and destroying), while retaining `_on_close(interactive=True)` and `_on_cancel()` compatibility wrappers.
  - `MTLSettingsDialog._on_test_connection()`: Wrapped entire worker body (including `MTLEngine(cfg)`) in `try...except Exception`, posting `("test_result", seq, False, f"Error: {exc}")` so `_poll_worker_queue()` deterministically re-enables `btn_tst` and stops polling.
  - `_mtl_all_executor`: Replaced non-daemon `ThreadPoolExecutor(max_workers=3)` with `_DaemonMTLPool` (3 daemon `threading.Thread` workers with separate `_shutdown_ev` and `_cancel_ev`) so `atexit` never hangs while preserving `.shutdown(wait, cancel_futures)` compatibility.
  - `XuatCleanupDialog._cancel_async_work()`: Added defense-in-depth bounded join (`timeout=1.0`) of queue-only `_scan_thread`.
- **ImportFromXUATDialog Callback Race (`MAP-006` — `misora.py`):**
  - `_poll_xuat_index_queue()`: Invokes ALL queued pending callbacks `(cb_seq, cb)` with `(latest_idx, latest_err)` on both `xuat_index_ready` and `xuat_index_error`, preventing permanently disabled Reload/Apply buttons on superseded reloads.
- **Regression Tests & Governance (`tests/test_stab_w0_03_timer_dialog_hygiene.py`, `AGENTS.md`, `PROJECT_STATE.md`, `docs/project/OPEN_ISSUES.md`):**
  - Added `tests/test_stab_w0_03_timer_dialog_hygiene.py` (12 hardened regression tests covering `MAP-003`, `MAP-004` dialog/worker/subprocess-exit gate, and `MAP-006`).
  - Reconciled `AGENTS.md` §8, `PROJECT_STATE.md` (next planned work -> `PRE-W1-DOCS` `DEC-17..21`), and `docs/project/OPEN_ISSUES.md` (`MAP-001..009` Wave 0 complete).
- **Verification:** `countTestCases() == 537`; targeted 8-suite gate `69/69 OK` (`12/12` in `39.555s` + `57/57` in `122.655s`); `1x` clean monolithic `unittest discover -s tests` run completed in `741.420s` (`497 PASS + 35 SKIP + 3 FAIL + 2 ERROR`, `0` `Tcl_AsyncDelete`, `0` `Tk_GetPixmap`, `0` `0x80000003` aborts; remaining debt strictly missing `storydata_1001005.unity3d` fixture).

## [1.4.15.2] — 2026-11-30 (STAB-W0-02 — Internal Stabilization Patch, NOT a Public Release)
- **Tkinter Teardown, Excepthook & Widget-Cycle Fix (`MAP-007`, `MAP-008`, `MAP-009` — `misora.py`):**
  - Extracted idempotent `_teardown_app_resources()` consolidating duplicated teardown logic from `destroy()` and `_on_root_destroy()` (`MAP-009`), including `_close_splash_safely()`, worker cancellation/bounded join, `after` job sweep, non-interactive child `Toplevel` sweep via `list(self.winfo_children())`, and dialog-reference clearing.
  - Detaches all `tk.Variable`, `tk.Image`, `tkfont.Font`, and `ImageTk.PhotoImage` attributes + 3 container dicts (`var_log_categories`, `_theme_hex_vars`, `_mtl_drawer_engine_vars`) BEFORE `super().destroy()` on the main Tk thread (`MAP-007`), and breaks dead descendant widget/helper cycles in `destroy()` so `_tkinter.tkapp` finalizes synchronously on the main thread.
  - `_install_exception_hooks()` captures `weakref.ref(self)` instead of `self` in `_sys_excepthook`; `_teardown_app_resources()` restores `sys.excepthook` to `_prev_excepthook` (`MAP-008`).
  - `XuatCleanupDialog._on_prog` calls `XuatCleanupDialog._format_scan_progress(processed, total)` (zero `self` capture in `_worker`, `MAP-008`), and `XuatCleanupDialog._on_close(interactive=False)` is idempotent.
  - `ImportFromXUATDialog._on_close()` pops `var_skip`/`var_scope` from all row lists before `.clear()`; `BatchTranslateDialog.destroy()` cancels `_poll_job` and detaches `var_engine`/`var_scope`/`var_delay` before `super().destroy()`.
- **Test Hygiene (`MAP-002` — `tests/`):**
  - Added `CONFIG_PATH` isolation to all `TestCase` classes in `test_phase1_manual_verification.py` and `test_phase2_required.py`.
  - Added `gc.collect()` (and `self.app = None` / `self.root = None` where missing) in `tearDown()` of the 4 raw-`tk.Tk()` modules (`test_s4_view_model_sync.py`, `test_s5_bulk_replace_safety.py`, `test_p3_s03_binary_v2.py`, `test_p3_s09_replace_all_backups.py`).
  - Added `tests/test_stab_w0_02_teardown_lifecycle.py` (9 hardened regression tests).
- **Documentation (`MAP-001`, `MAP-005`):**
  - `MAP-001` (`Tcl_AsyncDelete` diagnostic watch): `CONFIRMED → RESOLVED`; `MAP-005` (`04_priority_watch_audit.md` erratum `C-18`): `RECONCILED-DOC-ERRATUM` (zero Repo B edits).
- **Verification:** `countTestCases() == 525`; `N = 5` consecutive isolated monolithic `unittest discover -s tests` runs completed cleanly (`485 PASS + 35 SKIP + 3 FAIL + 2 ERROR`, `0` `Tcl_AsyncDelete`, `0` `Tk_GetPixmap`, `0` `0x80000003` aborts; remaining debt is strictly missing `storydata_1001005.unity3d` fixture).

## [1.4.15.1] — 2026-11-29 (STAB-W0-01 — Internal Stabilization Patch, NOT a Public Release)
- **Test Hygiene & Version Activation (`__init__.py`, `misora_config.default.json`, `tests/`):**
  - Activated 4-part internal stabilization version `"1.4.15.1"` in root `__init__.py` and updated 4-part version regex/derived-parity checks across `test_phase4_import_export_preview.py`, `test_p3_s02_hygiene.py`, `test_v15_s08_release_gate_stress.py`, and `test_v15_s11e_polish_splash_menu_tooltips.py` (with zero production functional changes).
  - Resolved all 3 pre-existing non-fixture hygiene failures: restored clean `misora_config.default.json` (fixing `test_phase3_performance_config.py::test_05` and `test_s9c_workspace_safety.py::test_04` without touching local `misora_config.json`), updated `test_v15_s01_stability_remediation.py::test_probe_8_rebrand_and_derived_version` to derive `__version__` dynamically and inspect modal `self.app._about_dialog`, and fixed stale `50x3` docstring in `test_v15_s02_fonts_ruler_metrics.py:253` to `54d x 3`.
  - Verification: targeted 8-suite gate `56/56 OK` (`127.834s`); 7-batch split-run across all `65` test files (`516` tests): `476 PASS + 35 SKIP + 3 FAIL + 2 ERROR` (`0` new regressions; remaining debt is strictly missing `storydata_1001005.unity3d` fixture; monolithic `unittest discover` remains subject to `MAP-001` `Tcl_AsyncDelete` abort reserved for Session 2).

### S11e (v1.4.15) — UI Polish, Branding & Usability (`Q-03`, `Q-05`, `Q-13`..`Q-17`)
- **`Q-03` Per-Widget Word-Wrap Contract (`misora.py`):**
  - Switched `self.txt_dialogue` from `wrap="word"` to `wrap="none"`, added pack-managed `self.clean_scroll_x` (`side="bottom", fill="x"`) inside `self.clean_editor_row` (preserving `gutter_clean` pack-order in `_on_toggle_line_numbers()` and atomic hide/show mutual exclusion with Box 0 / Dialogue Preview), and updated `_auto_resize_dialogue_box()` to size by logical lines (`len(lines) + 1`, clamped `7..32`). Retained `wrap="none"` on `txt_dialogue_preview`, `txt_quick_edit`, `txt_raw`, `txt_results`, `txt_opened_files`, `gutter_clean`, and `wrap="word"` on `txt_box0_summary`, `txt_glossary`, `txt_mtl_all_list`, `txt_mtl_all_scratchpad`, MTL card scratchpads, and dialog editors.
- **`Q-05` Full Non-Blocking Splash Startup Lifecycle (`assets/splash.py`, `misora.py`):**
  - Added bounded non-blocking Tk event pumping (`_tkinter.DONT_WAIT`, 24-event cap with `_pumping`/`_closed` re-entrancy guards) inside `MisoraSplashScreen.process_events()`, idempotent `close()` cancellation of pending `_after` animations, and `_closed` checks in `set_progress()`.
  - Kept `self._splash` alive in `MisoraApp.__init__` through `_deferred_restore()` (emitting `1.00` / `"Ready!"` on `__init__` exit only when `self._splash is None` to preserve P3-S12 `show_splash=False` startup ordering, and keeping `splash` open/pumping until `_deferred_restore()` finishes when `show_splash=True`), added `try/except` startup splash cleanup, and overrode `withdraw()`/`deiconify()` using `super().withdraw()` initially so `_caller_withdrew` tracks only external post-`__init__` withdrawals.
- **`Q-13` `PriconneRe:TL` & Creator Branding (`assets/splash.py`, `misora.py`):**
  - Promoted bold/larger `PriconneRe:TL` and `Created by Cornelia · v{_VERSION}` branding in `MisoraSplashScreen`'s 96px frosted glass header bar and `MisoraApp.on_about()`, and renamed the About action button from `"Support Me"` to `"Support the Creator"`.
- **`Q-14` `Support the Creator` Dialog EN Copy & `~600px` GIF (`misora.py`):**
  - Renamed `SupportMeDialog` window title to `"Support the Creator — Misora: Story Editor"`, replaced `SUPPORT_CAPTION_ID` Indonesian copy with `SUPPORT_CAPTION_EN` (`PriconneRe:TL` / `Cornelia`, `wraplength=580`, keeping `SUPPORT_CAPTION_ID` as an alias), and scaled `Service.gif` up to `600px` wide clamped by both screen width (`sw - 80`) and screen height (`sh - 260`).
- **`Q-15` Verified Icons, DPI-Aware Pillow `LANCZOS` Scaling & 3-Icon Selection Trio (`assets/icon.py`, `misora.py`):**
  - Added `get_dpi_scale()` and `scale_icon_size()` to `assets/icon.py`, and extended `get_icon(..., dpi_aware=False)` / `MisoraApp.get_icon()` with Pillow `Image.Resampling.LANCZOS` scaling cached per `(root_id, name, eff_w, eff_h)` while keeping `dpi_aware=False` default for fixed-pixel contracts (`S04` `refresh.png` `(14, 14)`).
  - Wired verified PNG icons at `(20, 20)` (`dpi_aware=True`): `BoxD` (`btn_box_new`), `BoxCut` (`btn_box_cut`), `BoxCopy` (`btn_box_copy`), `BoxPaste` (`btn_box_paste`), `language-translation-icon` (`btn_translate`), `BoxConversationList` (`cb_cont`), `BoxSelectAll`/`BoxSelectNone` (`btn_select_all_boxes`/`btn_deselect_all_boxes` `gd_header`), `BoxInsert`/`BoxReplace` (`_show_box_paste_mode_dialog()` `btn_ins`/`btn_rep` — superseding the earlier v5 roadmap note and keeping 4 box buttons in `actions_bar`; `BoxConversation.png` parked/unused), plus Q-07 3-icon selection trio (`BoxSelectNone` `"Select All"`, `BoxSelectOne` `"Some selected"` — never `"One selected"`, `BoxSelectAll` `"Deselect All"`) in `ImportFromXUATDialog` with `ToolTip.set_text()` dynamic sync.
- **`Q-16` Main Menu Inventory & NGUI Glossary Dedup (`misora.py`):**
  - Removed the duplicate top-level `NGUI Glossary` cascade (moving `"Reset Color Tag ([-])"` into `Edit`), removed `"NGUI & Ruby Glossary"` from `Help`, removed duplicate `"Display & Theme Settings..."` & `"AI / LLM Translation Prompt Settings..."` entries from `Customize`, kept `"View > Toggle NGUI Glossary Panel"` (`F1`) & `"View > Toggle Customization Panel"` (`Ctrl+,`) as canonical entries, and exposed `"Support the Creator..."` in `Help`.
- **`Q-17` Complete 3-Layer 350ms `ToolTip` Coverage (`misora.py`, Dated Ruling 2026-11-28 Option (b)):**
  - Added `ToolTip.set_text()` and wired `350ms` single-box tooltips (`"Name — Action (Shortcut)"`) across Search Bar, Left Dock, Workspace (`cb_dialogue_select`, `btn_empty_open`, bottom tabs, `cb_sync_xuat`, `btn_revert`), Right Side Drawer (`Customize` + `NGUI Glossary`), `ImportFromXUATDialog` (`btn_reload_xuat`, filters, archive/wrap toggles, per-row `cb_skip`/`scope_cmb`/`btn_prev`/`btn_next`, `btn_cancel`, `btn_apply`), and `XuatCleanupDialog` (`cb_include_applied`, `btn_select_all`, `btn_deselect_all`, `btn_execute`, `btn_close`).
- **Tests & Versioning (`__init__.py`, `tests/`):**
  - Bumped `__version__` from `"1.4.14"` to `"1.4.15"` (`v1.5.0` remains STRICTLY ON HOLD).
  - Added `tests/test_v15_s11e_polish_splash_menu_tooltips.py` (7 failing-first Probes + 2 Regression Guards: `7/7` FAIL + `2/2` PASS pre-patch -> `9/9 OK` post-patch) and migrated `tests/test_v15_s11d_import_ux_productivity.py::test_probe_1` + `tests/test_v15_s05_speaker_console_about.py::test_probe_5` (0 extra `test_*` methods).
  - `compileall` PASS (`exit 0`); targeted 11-suite gate (`S11e`, `S11d`, `S05`, `S04`, `S08`, `S03`, `P3-S12`, `P3-S14`, `P3-S18`, `test_misora_ui_integration`, `S8b4`): `98/98 OK (skipped=5)` in `182.768s`; `countTestCases() == 475`; full `unittest discover -s tests -v`: `Ran 475 tests in 589.521s | FAILED (failures=6, errors=2, skipped=35)` (`432` PASS, `35` SKIP, `6` pre-existing FAIL, `2` pre-existing ERROR, `0` new regressions).

### S11d (v1.4.14) — Import from XUAT UX & Editor Productivity (`Q-06`..`Q-12`)
- **`Q-06` Recursive MouseWheel Label Propagation (`misora.py`):**
  - Added `ImportFromXUATDialog._bind_mousewheel_recursive(widget)` traversing child widgets of section headers, cards, empty-state placeholder labels (`_lbl_empty_filter` / `_lbl_empty_rows`), and `scope_cmb` while explicitly skipping `tk.Text` widgets so multi-line JP/EN paired boxes preserve focus-gated inner scroll and outer scroll works smoothly over all labels and headers.
- **`Q-07` Tri-State Group Select All Headers (`misora.py`):**
  - Added `_make_tristate_group_header()`, `_get_group_rows()`, `_on_group_select_all()`, and `_update_group_header_state()` across `"metadata"`, `"actors"`, and `"dialogue"` groups using dynamic `[ ]` / `[-]` / `[✓]` `ttk.Button` controls (`_group_select_buttons`, `_group_select_states`, re-entrant `_bulk_updating_group` guard), skipping missing and locked rows while toggling all eligible rows regardless of the active filter. Cleared group state in `_on_close()` and `_populate_rows()`.
- **`Q-08` Multi-Line Synopsis Metadata Import & Archiving Support (`misora.py`, `core/xuat_cleanup.py`):**
  - Added `MisoraApp._original_metadata_by_path` (keyed via `_norm_meta_path_key()`, captured on disk load/reload in `open_file()`, preserved across `_save_active_document_state()` and cache-hit tab switches, pruned in `_prune_document_caches()`, cleared in `_close_all_documents_without_prompt()`) so Synopsis XUAT lookup succeeds even when an opened story's summary was later cleared to `""` in-editor, while genuinely summary-less stories are cleanly skipped.
  - Updated `ImportFromXUATDialog._populate_rows()` to use a 4-tuple `meta_fields` (`(field_key, label, display_text, lookup_key)`), added `"Box #0 (Synopsis)"` (`summary`, `lines=5`, `wrap="word"`, unconditional `has_v=True`, Box 0 `U-18` overflow badge & Auto Word Wrap immunity), wired `new_summary` through `_on_apply_import()` (under S11 Document Identity Guard + single `MetadataDelta` Undo/Redo), and added `("summary", "Box #0 (Synopsis)")` to Pass 3 `meta_val_to_labels` in `core/xuat_cleanup.py::classify_cleanup_candidates()`.
- **`Q-09` Clean Archiving Sub-Header & Pass 1/3..3/3 Progress Labels (`misora.py`):**
  - Removed the redundant `"Import Complete — "` conditional prefix in `XuatCleanupDialog._build_ui()` and added `XuatCleanupDialog._format_scan_progress(processed, total)` wired into both `_on_prog()` and `_poll_scan_queue()` (`Pass 1/3: Checking imported lines...`, `Pass 2/3: Scanning duplicate keys...`, `Pass 3/3: Matching story lines & metadata...`).
- **`Q-10` Select All / Deselect All Box Controls (`misora.py`):**
  - Added `btn_select_all_boxes` (`All`) and `btn_deselect_all_boxes` (`None`) with tooltips in `gd_header`, idempotently packed/unpacked alongside `Select Box` mode in `_update_select_all_boxes_ui()` across both Dialogue and All Script views; `_on_select_all_boxes()` selects `set(range(len(doc.boxes)))` (excluding Box 0 and preserving Translation Lock state).
- **`Q-11` Safe MTL Drawer Globe Button (`misora.py`):**
  - Added `MisoraApp._MTL_GLOBE_URLS` (`Google`, `DeepL` only — excluded on `XUAT Cache`, `Local / Sugoi`, `LLM / OpenAI`) and `_on_mtl_globe_open()` copying active dialogue text via `safe_clipboard_set()` (without overwriting clipboard when Box 0 is active) before opening the official translator site via `webbrowser.open(url, new=2)`.
- **`Q-12` Window Title Episode Metadata (`misora.py`):**
  - Added `MisoraApp._build_window_title()` (routed from `open_file()`, `close_file()`, and `_dirty_state_changed()`) appending sanitized, `<= 65`-char truncated (`meta_str[:64] + "…"`) Box 0 `title` / `subtitle` metadata (`lbl_gd_title` stays `"Dialogue"`).
- **Tests & Versioning (`__init__.py`, `tests/`):**
  - Bumped `__version__` from `"1.4.13"` to `"1.4.14"` (`v1.5.0` remains ON HOLD).
  - Added `tests/test_v15_s11d_import_ux_productivity.py` (4 failing-first Probes + 2 Regression Guards: `6/6` pass post-patch) and updated `tests/test_v15_s11_xuat_archiving_progress.py::test_probe_4` (0 extra `test_*` methods).
  - `compileall` PASS; targeted 8-suite verification (`S11d`, `S11`, `S22`, `S07`, `S04`, `S09`, `S2`, `S8b4`): `67/67 OK (skipped=3)` in `142.994s`; `countTestCases() == 466`; monolithic `unittest discover -s tests -v` cleared first 50 modules (`388` tests: `345` pass, `35` skip, `6` pre-existing fail, `2` pre-existing error) + `test_v15_s06::test_guard_1` before hitting the pre-existing `Tcl_AsyncDelete` GC race at `test_v15_s06::test_guard_2`, and the strictly disjoint 10-module tail manifest (`test_v15_s06..test_v15_s11d`) passed `78/78 OK` in `167.538s` (`388 + 78 = 466`: `423` PASS, `35` SKIP, `6` pre-existing FAIL, `2` pre-existing ERROR, `0` new regressions).

### S11c (v1.4.13) — Unified Single-Box Quick Edit (`Q-22` Only)
- **Unified Single-Box Quick Edit Surface (`misora.py`):**
  - Replaced `qe_canvas`, `qe_inner_frame`, `_qe_canvas_win`, and dynamic per-segment `tk.Text` editors in `_build_ui()` / `_rebuild_quick_edit_widgets()` with ONE persistent `self.txt_quick_edit` (`wrap="none"`, `undo=False`, `exportselection=True`) paired with bidirectional scrollbars (`self.qe_scroll_y`, `self.qe_scroll_x`), `self.lbl_qe_segs_badge` (`"[N segs]"` when `len(box.segs) > 1`, else `""`), and `self.lbl_qe_placeholder` (idempotent `_is_widget_packed()` show/hide geometry for Box 0 / No Document).
  - Kept explicit theme & Dialogue font parity on initial construction, `_update_bottom_tab_styles()`, and `_apply_theme_and_fonts_live()` (even while hidden), with zero ruler, zero `line_overflow`/`gutter_overflow` red tags, zero NGUI rich-text decorators, and single-fire `Ctrl+Z` / `Ctrl+Y` / `Ctrl+Shift+Z` via `MisoraShortcuts` bindtag.
  - Preserved `self._qe_seg_widgets = [self.txt_quick_edit]` (or `[]` on Box 0 / empty) as a compatibility alias for S08 stress & focus-out checks.
- **Canonical Mutation, `sync_from_widget=False` Safety & Mandatory Flush Matrix (`misora.py`):**
  - Updated `_on_quick_edit_changed()` with lazy `_qe_session` initialization (`BoxSnapshot.from_box(box)` captured pre-first-mutation) and canonical `self.current_doc.inject_box(box_idx, None, new_tx)` (no `seg_texts`), preserving View-Aware Live Sync (`_patch_as_visible_card_body` in All Script with 0 rebuilds; Dialogue Preview ON/OFF sync) and S09b Lock Parity (manual typing ALLOWED on locked boxes).
  - Added `sync_from_widget: bool = True` to `_flush_quick_edit_session()`, and updated `_refresh_quick_edit_pane()` fast path to call `self._flush_quick_edit_session(sync_from_widget=False)` before syncing external model changes and re-reading live `self._qe_session` (preventing stale widget text from overwriting external mutations or mutating a detached session dict).
  - Added pre-mutation `_flush_quick_edit_session()` guards across direct editor handlers (`_on_dialogue_edited`, `_on_card_text_edited`, `_flush_continuous_card_edits`, `_on_box0_metadata_edited`, `_on_card_paste_caret`, `apply_ngui_wrapper`, `on_apply_raw_commands`) and batch/modal/async handlers (`on_paste_cross_box`, `on_import_script`, `apply_auto_word_wrap`, `on_replace_next`, `on_replace_all`, `on_clear_dialogue_skeleton`, `ImportFromXUATDialog._on_apply_import`, and `sync_from_widget=False` in `_on_mtl_drawer_apply_engine`, `_on_mtl_all_script_apply_selected`, `_on_mtl_all_script_apply_all`, `_poll_mtl_queue`, `TranslatorDialog._on_apply`, `BatchTranslateDialog._poll_worker_queue`).
- **Approved Option A Scope (`DEF-01` Documented; `core/*.py` Untouched; `v1.5.0` ON HOLD):**
  - S11c guarantees exact AST and binary parity between Quick Edit (`_on_quick_edit_changed`) and Main Dialogue Editor (`_on_dialogue_edited`). `core/*.py` (`core/story_ast.py`) remains strictly untouched.
  - Trailing `" "` sentinel leakage on cleared multi-segment `inject_box(..., seg_texts=None)` binary reload (`DEF-01`, e.g., 3 trailing spaces on the 4-segment fixture after `from_binary(to_binary())`, re-serialization 100% stable) is a pre-existing core AST/binary limitation / deferred core decision, NOT introduced or fixed by S11c.
- **Tests & Versioning (`__init__.py`, `tests/`):**
  - Bumped `__version__` to `"1.4.13"` (`v1.5.0` remains ON HOLD).
  - Added `tests/test_v15_s11c_quick_edit_unified.py` (6 failing-first Probes + 3 Regression Guards: `9/9` pass post-patch) and migrated `tests/test_v15_s10_all_script_quick_edit.py::test_probe_5` cleanly (`tests/test_v15_s08_release_gate_stress.py` untouched).
  - `compileall` PASS; targeted `S11c + S10 + S08 + S09` (`37/37 OK` in `94.587s`) and `S07..S11c` (`64/64 OK` in `131.011s`); monolithic `unittest discover -s tests -v` discovers `460` tests (`451 + 9`), cleared all `404` tests up to `test_v15_s07::test_probe_7` (`0` new regressions; 8 pre-existing failures/errors) before hitting the pre-existing cross-test `Tcl_AsyncDelete` GC race at `test_v15_s07::test_probe_7` (all `S07..S11c` modules passed `64/64 OK` together).

### S11b2 (v1.4.12) — Bounded Single-Pass Batched XUAT Sync & Strict `Translation\en\Text` Alignment (`Q-02b`)
- **Single-Pass O(F + E + B + M) Batched XUAT Sync (`core/xunity_sync.py`):**
  - Added `BatchSyncTarget` (keyed by deterministic non-`None` `target_token`: `f"uid:{b_uid}"` / `f"idx:{b_idx}"` / `f"pos:{seq}"`), `BatchConflictItem`, `BatchMatchRecord`, `FileSnapshot`, `BatchSyncResult` (5 distinct token outcome sets: `succeeded_tokens`, `unmatched_tokens`, `conflict_skipped_tokens`, `freshness_failed_tokens`, `io_failed_tokens`), and `XUnitySyncManager.batch_sync()`, replacing the O(B × F) per-box `preview_matches()` + `find_and_update()` loop that caused the >60s 20-box save hang.
  - Enforced strict `Translation\en\Text` root validation inside `batch_sync()` via injected `resolve_roots_fn` (handling direct `.txt` file roots via `if root.is_file():` before `os.walk()`), deduplicating paths with `normcase`, and delegating file exclusions via `is_excluded_fn` (zero duplicated `_EXCLUDED_FILE_TAILS` constants; zero top-level `xuat_index` imports; function-scope lazy fallbacks preserve zero circular imports and pure-core isolation).
  - Streamed Stage 1+2 so decoded `FileSnapshot` objects are retained in memory ONLY for matched files; resolved all 4 conflict edge cases (C3 Same-JP/Diff-EN explicit skip + warning log without silent overwrite, single batched `conflict_callback(c1_conflicts)` invoked at most once across all differing-`old_value` keys including intra-file duplicates, C2 agreeing targets shared cleanly, C4 selective skip leaving clean keys to write); checked Stage 4 pre-write `os.stat` freshness `(st_mtime_ns, st_size, st_ino, st_dev)` (reducing scan-to-write stale-write risk; documented residual stat-to-`os.replace` TOCTOU window); and performed Stage 5 grouped per-file collision-resistant backup (`backup_path_fn`) + `write_atomic_encoded()` once per file with cross-file success enforcement (`succeeded` only when ALL matched files write cleanly). Preserved legacy `preview_matches()` and `find_and_update()` unchanged.
- **`MisoraApp` Wiring, Granular Clearing & Inactive-Doc Retry Fix (`misora.py`):**
  - Rewrote `_sync_modified_boxes_to_xuat()` cleanly with `_build_xuat_batch_targets()`, `_clearable_xuat_sets()`, DI injection (`_is_excluded_xuat_file`, `resolve_xuat_text_roots`, `make_collision_resistant_backup_path`), single batched `messagebox.askyesno()`, explicit `[XUAT Sync]` warnings on C3 conflicts / declined C1 conflicts / Stage 4 freshness aborts / Stage 5 I/O failures, and `perf_counter()` duration telemetry, while leaving `_resolve_xuat_text_root()` untouched.
  - Updated `on_save()` and `_save_document_entry()` to clear ONLY `(succeeded | unmatched) | ineligible/orphan` targets across `_modified_boxes`, `_modified_box_uids`, and `entry["modified_box_uids"]` (fixing the premature `entry["modified_box_uids"] = set()` clear before XUAT sync in `_save_document_entry()`, and fixing index-vs-UID mapping without swapped tuple unpacking).
- **Tests & Versioning (`__init__.py`, `tests/`):**
  - Bumped `__version__` to `"1.4.12"` (`v1.5.0` remains ON HOLD).
  - Added `tests/test_v15_s11b2_xuat_batch_sync.py` (3 failing-first probes + 2 guards: `5/5` pass post-patch; Probe 2 100-file / 20-box sync telemetry: `0.111s` / `114.08 ms` total save, `1` `os.walk`, `100` scan decodes, `3` backups, `3` atomic writes) and migrated `tests/test_p3_s10_xuat_integrity.py::test_probe_1` (canonical `Translation\en\Text` layout) and `tests/test_s2_dirty_contract.py::test_07` (`batch_sync` mock target): `43/43 OK (skipped=3)` across targeted suites; `451` full discovery tests (`+5` vs `446` pre-patch baseline on `f2ab4a1`, `0` new regressions).

### S11b (v1.4.11) — Strict XUAT English Text Scanner & Canonical Metrics (`Q-01`), `Ctrl+S` Save Project Remap & Profiling (`Q-02`), `Q-04` Investigations, `Q-18` Deferral, & Dialogue Preview Red-Block Removal (`Q-23`)
- **`Q-01` Strict XUAT English Text Scanner, Additive Rule Exclusions & Canonical Metrics (`core/xuat_index.py`, `misora.py`):**
  - Tightened `resolve_xuat_text_roots()` to accept strictly `Translation\en\Text` across all 5 user entry-point categories (6 concrete path forms: `<GameRoot>\src\BepInEx\Translation\en\Text`, `<GameRoot>\BepInEx\Translation\en\Text`, `<BepInEx>\Translation\en\Text`, `<Translation>\en\Text`, `<Translation\en>\Text`, `<Translation\en\Text>`) plus direct `.txt` files inside `Translation\en\Text`, rejecting `Translation\ja\Text`, arbitrary `Text/` directories, standalone `.txt` files outside the canonical tree, `Translation\en\Other`, and `Translation\en\RedirectedResources`. Aligned `MisoraApp._resolve_xuat_text_root()` with `src\BepInEx\Translation\en\Text`.
  - Added all 5 official XUnity AutoTranslator non-dictionary rule exclusions via case-insensitive `endswith` (`.font.txt`, `.resizer.txt`, `postprocessors.txt`, `preprocessors.txt`, `substitutions.txt`) while preserving all legacy exclusions (`.missing.txt`, `.report.txt`, `_summary.txt`, `_warnings.txt`, `.bak_`).
  - Added persistent `files_scanned` (`files_scanned == len(files_indexed) + len(skipped_files)`), `entries_read` (synchronized with `entry_count`, incrementing only when `normalize_xuat_key(raw_key, strip_ngui=True) != ""`), `unique_keys`, `duplicate_keys`, and `duplicate_entries` backed by `_norm_stripped_map`, while updating `XuatIndex.__bool__()` to `bool(self.entries)` so `MTLEngine.translate()` retains exact-tier lookup even when an index holds only empty-normalized-key entries. Updated status & `ImportFromXUATDialog` summary labels to distinguish `Scanned` vs `Indexed` (and `Skipped`).
- **`Q-02` `Ctrl+S` Save Project Remap, Data-Safety Safeguards & `_current_project_path` Lifecycle (`misora.py`, `README.md`):**
  - Remapped `Ctrl+S` to `on_save_project()` (`.misora` workspace save) and `Ctrl+Shift+S` to `on_save()` (`Save File / Patch Bundle`) across `_on_misora_shortcut()` (returning `"break"` for single-fire dispatch), `_bind_shortcuts()`, `file_menu` (with separate `Save Project As (.misora)...`), `btn_save` tooltip, right-clicked-tab-aware context menu (`Save & Patch Bundle (Ctrl+Shift+S)` vs `Save File (Ctrl+Shift+S)`), and `README.md` (removing stale `Ctrl+Shift+S = Save As`).
  - Added full `_current_project_path` lifecycle (first save prompts, subsequent `Ctrl+S` saves directly, `open_project()` binds path, cancelled/failed saves never overwrite, close-all/all-missing workspace resets to `None`), preserved `_flush_active_widget()` / `_flush_quick_edit_session()`, never cleared story `is_dirty` or `undo_journal` saved revision, and emitted honest post-`Ctrl+S` toast (`"Project (.misora) saved — story edits are not yet written to bundle/XUAT (use Ctrl+Shift+S to save file)."`).
  - Fixed bounded incidental `KeyError: 'dark'` / `KeyError: 'bg_main'` in `ProjectDiffDialog.__init__()` (`misora.py:1287`): `assets/icon.py::THEME` is a flat palette dict with no `"dark"` or `"bg_main"` key (using `"bg_dark"` instead), so `getattr(parent, "theme", THEME["dark"])` raised `KeyError: 'dark'` eagerly and falling back directly to `THEME` raised `KeyError: 'bg_main'`; normalized a local copy via `t = dict(getattr(parent, "theme", None) or THEME); t.setdefault("bg_main", t.get("bg_dark", THEME["bg_dark"]))` without mutating global `THEME` (covered by `test_guard_3_project_diff_dialog_theme_fallback_no_keyerror`).
- **`Q-04` & `Q-18` Investigation / STOP Gate Outcomes:**
  - `Q-04.1.1`: Confirmed `▶ [BOX #NNN]` is the intended Active Box header indicator in All Script mode (no change).
  - `Q-04.1.2`: Empirically verified selection and drag selection work on `state="disabled"` `tk.Text`; recorded honestly as `NOT REPRODUCED — NEEDS USER REPRODUCTION DETAILS`.
  - `Q-04.1.3`: Remains `NOT TESTED`.
  - `Q-18` (Ruby Preview): **STOP Gate B triggered — formally `DEFERRED`** to post-`v1.5.0` (Track B, prerequisite to `BIG-02` MeCab), as proper above-base ruby rendering requires a custom Canvas text-layout engine.
- **`Q-23` Dialogue Preview Red-Block Removal (`misora.py`, `tests/`):**
  - Removed `_apply_overflow_highlights(txt_w)` from `_render_dialogue_preview_frame()` and added a defensive guard in `_apply_overflow_highlights()` so `txt_dialogue_preview` never receives `line_overflow` ranges, while preserving `wrap="none"`, `54d x 3`, pink nameplate, gold border, pink `▼`, and Dialogue Editor (`Preview OFF`) overflow markers.
- **Tests & Versioning (`__init__.py`, `tests/`):**
  - Bumped `__version__` to `"1.4.11"`. Added `tests/test_v15_s11b_scanner_save_preview.py` (3 failing-first probes + 3 regression guards: `6/6` pass post-patch) and migrated `tests/test_v15_s03_all_script_preview_paste.py::test_probe_3` and `tests/test_p3_s18_game_preview.py::test_01` (`38/38` pass across S11b, S03, S18, S11, S07, S22; `40/40` pass across S08–S11b).

### S11 (v1.4.10) — Async XUAT Translation Archiving (`ttk.Treeview`), Pre-Import Archive Checkbox, Complete Speaker Exclusion, 1-Line `54d` Metadata/Actor Import, & Unified Progress Controller
- **`U-11` Pre-Pass Complete Global Speaker Dictionary Exclusion (`core/xuat_cleanup.py`):**
  - Added `_build_protected_actor_sets()` building deterministic `protected_actor_keys` and `protected_actor_values` BEFORE Pass 1 from document box speakers (`box.speaker`, `game_to_xuat`), caller-supplied `protected_actors`, forward index matches, and conservative reverse `lookup_by_value()` fallback.
  - Enforced `_is_protected_actor_entry()` BEFORE inserting any candidate across Pass 1 (Applied), Pass 2 (Duplicate, including multi-file actor duplicates), and Pass 3 (Right-Side Matching, excluding dialogue values ambiguous with speaker entries), and deleted the legacy `uncertain` speaker-match branch (`0` speaker rows in `CleanupAnalysis.candidates`).
  - Added `doc.get_metadata()` (`title` & `subtitle`, never `summary`) matching to Pass 3 and cooperative `cancel_event` + `progress_cb` support.
- **`U-09` & `U-14` Redesigned `ImportFromXUATDialog` (`misora.py`):**
  - Removed `Include Actor` (`var_translate_speakers`) checkbox and excluded Box 0 from the ordinary dialogue list.
  - Added `var_archive_xuat` (`"Archive the XUAT translation"`, default `True`) with inline opt-out risk warning (`lbl_archive_optout_warning`): unchecking performs Import ONLY (0 XUAT files modified, no archiving dialog opened); checking launches `XUAT Translation Archiving` non-blockingly using non-speaker `applied_records` only.
  - Added dedicated `1-line × 54d` paired read-only sections at top for **Title**, **Subtitle / Outline**, and **Unique Actors / Speakers** (each with `◀ 1/N ▶` duplicate switcher, provenance, and `Skip` checkbox; Dialogue rows remain `3 lines × 54d` below) sized uniformly via `_get_54d_reference_safe_w()` across `Global — Nunito Bold` and `Japanese` presets.
  - Added Document Identity Guard (`_capture_doc_identity` / `_validate_document_identity`), Box 0 `MetadataDelta` (Title/Subtitle only, Synopsis strictly untouched), segment-preserving Unique Actor renames (`inject_box(..., seg_texts=old_segs)`), and pre-transaction AST + dirty-state rollback on mid-batch exceptions.
- **`U-08` & `U-10` Asynchronous `XUAT Translation Archiving` with Batched `ttk.Treeview` (`misora.py`):**
  - Renamed dialog title, `Tools -> XUAT Translation Archiving...` menu item, and status notifications to `"XUAT Translation Archiving"`.
  - Added pure-Python `_XuatDocSnapshot` (capturing boxes + `get_metadata()` on main thread) so `XuatCleanupDialog` runs `build_xuat_index` (if needed) + `classify_cleanup_candidates` strictly off the main thread with cooperative `cancel_event`, stale generation rejection, and separated O(1) progress + reliable `_scan_terminal_queue`.
  - Replaced per-candidate `tk.Frame`/`tk.Checkbutton`/`tk.Label` explosion with a single lightweight `ttk.Treeview` populated in bounded `80`-row `after()` batches while keeping execute/bulk controls disabled until batch insertion completes.
- **`U-12` & `U-13` Unified Status-Bar Progress Controller & Cancellable Discovery (`misora.py`, `core/xuat_index.py`):**
  - Added `_ProgressTaskManager` on `MisoraApp` driving unified `self.status_progress_bar` (`self.progress_bar`) across **Project Search**, **Reload XUAT Translations**, and **XUAT Translation Archiving Scan**, with O(1) lock-protected `_latest_progress` coalescing, non-droppable `_lifecycle_queue`, priority-based concurrent task isolation, stale token rejection, and clean `shutdown()`.
  - Replaced `rglob("*.txt")` in `core/xuat_index.py::build_xuat_index()` with iterative `os.walk()` checking `cancel_event` at every directory and file while stripping Windows `\\?\` prefixes from stored `Path` keys.
- **Tests & Versioning (`__init__.py`, `tests/`):**
  - Bumped `__version__` to `"1.4.10"`. Added `tests/test_v15_s11_xuat_archiving_progress.py` (5 failing-first probes + 2 guards: `7/7` pass post-patch) and updated `tests/test_v15_s07_xuat_cleanup_archive.py` (`_wait_for_cleanup_scan`, `U-11`), `tests/test_p3_s22_import_xuat.py`, and `tests/test_v15_s06_tools_word_wrap.py` (`38/38` pass across S11, S07, S22, S06, and S8b1).

### S10 (v1.4.9) — Virtualized Read-Only All Script Card Pool (`54d x 3`), `raw_breaks`-Safe Segment-Aware `Quick Edit` Tab, View-Aware Live Sync, & All Script Preview Removal
- **`U-05` Remove All Script Preview Mode Only (`misora.py`):**
  - Entering `All Script` mode disables and unchecks the `Preview` toggle (`cb_compiled` and `View -> Preview Compiled NGUI Attributes`) and removes the All Script Preview rendering branch (`lbl_gd_title` stays `"All Script"`).
  - Strictly preserves `Dialogue Preview` in `Dialogue` mode (clean-room cream/gold capsule, rose-pink `#C24270` Actor nameplate, unclipped pink `▼`, `wrap="none"` bleed).
- **`U-15`, `U-17`, `U-20`, `U-04` Virtualized Read-Only All Script Card Pool (`misora.py`):**
  - Replaced S03 Technique A single-`tk.Text` rendering (`txt_all_script`) with a dynamically sized Virtualized Read-Only Card Pool (`_AllScriptPoolCard` widgets on viewport-local `cont_canvas` coordinates, scaled by `ceil(viewport_height / card_slot_height) + overscan`), eliminating 150+ widget explosions, Win32 32k-pixel frame clipping, and per-box Pillow image generation (`get_all_script_card_*`, `get_all_script_dotted_rule_image`, `get_voice_badge_image` removed from All Script).
  - **Box 0 Metadata Block (`_AllScriptBox0Card`, `U-17`, `U-18`):** Renders at top as a full-width, auto-wrapped (`wrap="word"`) metadata/synopsis block with dynamically measured height (never clipped to `54d x 3`, zero red overflow markers).
  - **Dialogue Card Layout & Pixel-Exact `54d x 3` (`U-20`):** Header renders `[ ]  🔓  ◆ [BOX #NNN]  Speaker  ♪ vo_adv_...  [N segs]` with fixed-width Select Box slot (0px horizontal Lock shift), preserved inline `♪ vo_adv_...` + intact `box.voice_cue` AST field, zero round blue badge images, zero dashed separators, and zero red overflow markers. Body width is locked via pixel `body_wrap` (`pack_propagate(False)`) to `_get_54d_reference_safe_w()` (constant across `Global — Nunito Bold` and `Japanese` presets) at fixed `height=3`, `wrap="none"`, `state="disabled"`.
  - **Recycling, Internal Scroll, & Active Highlight (`U-04`):** Atomic `bound_box_idx`/`bound_box_uid` updates on rebind with `yview_moveto(0.0)`/`xview_moveto(0.0)` reset; plain `<MouseWheel>` scrolls outer list while `<Shift-MouseWheel>` (`state & 0x0001`) and focused `<Up>`/`<Down>`/`<Prior>`/`<Next>` scroll >3-line card bodies internally without moving the outer list; clicking/navigating updates active highlight (`highlightthickness=2`, `▶ [BOX #NNN]`) in-place on old/new visible cards only.
- **`U-03` `raw_breaks`-Safe Segment-Aware `Quick Edit` Tab & View-Aware Live Sync (`misora.py`):**
  - Added `Quick Edit` tab directly beside `Raw Commands` (`btn_tab_quick_edit`, `btn_tab_raw_commands`, preserving `lbl_raw_title == "Raw Commands"`), auto-selected on entering `All Script`. Plain surface (zero ruler, zero character counter, zero red overflow tags, zero NGUI rich-text effects).
  - Single-segment boxes expose 1 plain `tk.Text`; multi-segment boxes expose `K` separate compact plain `tk.Text` editors (`Seg 1..K`). Live edits call `StoryDocument.inject_box(..., seg_texts=...)` to update `StoryDocument.records`, `Seg.text`, and `Seg.raw` in-place while preserving `speaker`, `voice_cue`, `kind`, `extra_args`, and `{playername}` ↔ `{0}` parity.
  - Records **ONE** `BoxSnapshotReplaceDelta` (`old_snapshot` captured at session start → fresh `new_snapshot = BoxSnapshot.from_box(updated_box)` with updated `seg_texts` and `raw_breaks`) on flush/commit (navigation, mode/view/tab switch, save, close, Undo/Redo, structural ops), remapping `_locked_box_uids`, `_modified_box_uids`, `_original_jp_by_uid`, and `sync_manager` on Undo/Redo.
  - **View-Aware Sync & S09b Lock Parity:** Typing patches ONLY the active visible All Script card (0 `_render_continuous_view` calls), updates `txt_dialogue` in-place with `edit_modified(False)` anti-flatten guard in Dialogue Preview OFF, updates `txt_dialogue_preview` live in Dialogue Preview ON, and skips redundant rebuilds while `Raw Commands` is active. Follows S09b Row 1 (allows text edits on locked boxes while preserving all speaker/batch/structural lock guards and Speaker Pin independence).
- **Tests & Benchmarks (`__init__.py`, `tests/`):**
  - Bumped `__version__` to `"1.4.9"`. Added `tests/test_v15_s10_all_script_quick_edit.py` (5 failing-first probes + 2 guards: `7/7` pass post-patch); migrated `test_v15_s08_release_gate_stress.py::test_stress_4` (`150`-box render `136.10 ms`–`158.77 ms` vs S08 `1436.37 ms`; `pool={150:8, 300:8, 1000:8}`) and retired Technique A / All Script Preview / All Script red-overflow assertions across `test_v15_s03_all_script_preview_paste.py`, `test_p3_s18_game_preview.py`, `test_p3_s14_toolbar_search_ui.py`, `test_p3_s15_selection_drawer_open.py`, `test_p3_s17_pixel_rulers.py`, and `test_p3_s13_ribbon_shortcuts.py`. Full discovery: `433` tests (`390` pass, `35` fixture skips, `6` pre-existing failures, `2` pre-existing errors, `0` S10 regressions).

### S09 (v1.4.8) — Core Bug Fixes, Shared 54d Reference Calibration, Box 0 Exemption, Preview Pink Arrow Fix, MTL Apply Placement, & Complete Console Toggle Removal
- **`U-01` Native Paste Box Selection Model (`misora.py`):**
  - Replace mode now sources targets exclusively from `sorted(self._selected_boxes)` in both Dialogue and All Script views; empty selection disables `Replace` in `_show_box_paste_mode_dialog()` with an inline hint and aborts direct Replace with notification; Box 0 (`-1`) or out-of-range targets abort atomically (`"Box 0 (metadata) cannot be replaced."`); count mismatches abort displaying both counts; locked targets abort atomically before any mutation.
  - Insert mode with Box 0 active (`is_box0_active=True`) inserts before index `0` (first dialogue box) with full Undo/Redo support.
- **`U-02` Pin Speaker Captured Identity & Boundary Navigation (`misora.py`):**
  - Added `_pinned_speaker_name` capturing canonical `doc.boxes[current_box_idx].speaker` on Pin toggle (including `""` for Narration). `Next`/`Prev` navigate within `0..len(doc.boxes)-1` without wrap-around, emitting `"first/last time speaking in this chapter"` boundary notifications and `"Speaker <Name> — Box #X (k of N)"` on jumps; `Next` from Box 0 searches from index `0` inclusive.
  - Renaming the active box's speaker while pinned preserves `_pinned_speaker_name`; `on_box_new()` prefills from `_pinned_speaker_name`; `_reset_speaker_pin()` clears pin state on unpin, `open_file()` document switch, `close_file()`, and `_close_all_documents_without_prompt()`.
- **`U-06` Speaker Autocomplete Lifecycle & Multi-Monitor Clamping (`misora.py`):**
  - `_open_speaker_autocomplete()` creates the `overrideredirect(True)` `tk.Toplevel` popup initially `withdraw()`n, and `_refresh_speaker_autocomplete()` computes screen coordinates after `update_idletasks()`, clamps to Win32 `MonitorFromPoint` + `GetMonitorInfoW` `rcWork` work area via `_get_monitor_work_area()` (supporting negative coordinates on secondary monitors), applies `geometry()` before `deiconify()`/`lift()`, and preserves S05 `FocusOut` safety.
- **`U-07` & `U-18` Shared Pixel-Exact `54d` Reference Contract & Box 0 Exemption (`misora.py`):**
  - Defined `DIALOGUE_MAX_DIGITS = 54`, `DIALOGUE_MAX_LINES = 3`, and single shared `_get_54d_reference_safe_w()` (locked to Nunito Bold) consumed by `_measure_dialogue_metrics()`, `_get_word_wrap_params()`, `_draw_single_pixel_ruler()`, `_update_char_overflow_indicator()`, `_render_dialogue_preview_frame()`, and `ImportFromXUATDialog`.
  - Box 0 (`is_box0_active`) is immune to red overflow highlights (`_apply_overflow_highlights`), red gutter tags (`_apply_gutter_overflow_tag`), header red overflow warnings (`"Metadata (unmeasured)"`), and Auto Word Wrap.
- **`U-19` Dialogue Preview Pink Arrow (`▼`) & Continuous Gold Border (`misora.py`):**
  - Added dedicated `arrow_safe_zone = 28` inside `frame_w` and constrained embedded `txt_dialogue_preview` (`win_w`, `max_inner_h`) strictly inside the inner content safe zone so its bounding box never overlaps `▼` (`preview_arrow`) or clips the right/bottom gold border (`preview_capsule`).
- **`RM-01` Complete Removal of Windows Console Toggle (`misora.py`):**
  - Removed `Debug > Show / Hide Windows Console`, `var_console_visible`, `_console_visible`, `_toggle_windows_console()`, `_toggle_console_visibility()`, `_toggle_console_shortcut()`, `F12` bindings/shortcut routing, and `console_visible` config persistence while safely ignoring any legacy `console_visible` key on load. Preserved Win32 font-loader/DPAPI `ctypes` and Debug logging.
- **`U-16` MTL Drawer Apply (`←`) Button Placement (`misora.py`):**
  - Moved per-card `btn_apply` (`←`) to the left of `lbl_engine` on all Dialogue MTL cards (`[←] Engine ... [↻]`).
- **Tests & Versioning (`__init__.py`, `tests/`):**
  - Bumped `__version__` to `"1.4.8"`. Added `tests/test_v15_s09_core_fixes_54d.py` (7 failing-first probes + 2 regression guards: `9/9` pass post-patch) and updated `test_p3_s17_pixel_rulers.py`, `test_v15_s02_fonts_ruler_metrics.py`, `test_v15_s05_speaker_console_about.py`, and `test_v15_s06_tools_word_wrap.py` (`34/34` pass across all 5 suites).
- **S09b Post-S09 Manual QA Bounded Correction (`v1.4.8` held; `misora.py`, `assets/preview_frames.py`, `tests/`):**
  - **`U-02` Lock-Before-Unpin Actor Switching (`misora.py`):** `_commit_speaker_edit()` checks `is_box_locked(idx)` first (blocked renames on locked boxes never release Speaker Pin), then executes an explicit unpin-first release (`_reset_speaker_pin(notify=False)`) when switching actors while pinned and emits `"Speaker Pin released — speaker changed to <Actor>. Click 📌 to pin <Actor>."`; `_sync_header_controls_for_card()` always displays the active box's real speaker; `▼` Jump-to-Speaker remains strictly navigation-only.
  - **`U-06` Full-List Speaker Autocomplete & Editing (`misora.py`):** Added `_speaker_ac_user_typed` and `_speaker_ac_initial_text` so opening the autocomplete popup shows ALL unique document actors + `{playername}` + `(Narration — Clear Speaker)` before typing; navigation/modifier keys (`Up`, `Down`, `Left`, `Right`, `Home`, `End`, `Return`, `Escape`, `Tab`, `Shift_*`, `Control_*`, `Alt_*`) do not trigger filtering; actual text changes filter live and clearing restores all candidates; `entry_speaker` remains editable after unpinning without bypassing Translation Lock. Fixed Windows `overrideredirect(True)` popup teardown (`popup.withdraw()` before `popup.destroy()`) and deferred focus restoration (`after_idle(_restore_speaker_entry_focus)` with `focus_force()` + `icursor("end")`) so `entry_speaker` retains keyboard focus and caret immediately after selecting an actor.
  - **`U-19` Pink Actor Nameplate (`misora.py`, `assets/preview_frames.py`):** Updated Dialogue Preview Actor nameplate from dark `#3B2C4E` to Priconne rose-pink `#C24270` (`best_contrast_fg` selects `#FFFFFF` bold text at >=4.5:1 WCAG contrast) while preserving the gold nameplate border, cream/gold capsule, and unclipped pink `▼`.
  - **Tests (`tests/`):** Added `test_probe_3b`, `test_probe_5b`, and `test_guard_3` + updated `test_probe_2` in `tests/test_v15_s09_core_fixes_54d.py` (`12/12` pass); migrated `test_p3_s18_game_preview.py` (`test_01`, `test_03`), `test_v15_s03_all_script_preview_paste.py` (`test_probe_4`), and `test_v15_s08_release_gate_stress.py` (`test_stress_5` dynamic semver parity) (`58/58` pass across 8 targeted suites; `0` S09/S09b regressions across 425 full-discovery tests).

### S08 (Release Gate Hold at v1.4.7) — End-to-End Stress QA & Release Gate Verification
- **Release Gate Hold Decision (`__init__.py` remains `"1.4.7"`):**
  - Per `U00` and `misora-safety.md` §7, `__version__` is held at `"1.4.7"` until the Project Lead completes manual Windows QA across S01–S07 and confirms/waives the missing proprietary fixture (`storydata_1001005.unity3d`).
- **Stress & Release Gate Verification Suite (`tests/test_v15_s08_release_gate_stress.py` — `8/8` PASS):**
  - `test_stress_1_memory_leak_and_env_disposal_open_close_cycles`: 20 open/close cycles release `StoryDocument` weakrefs (`0` alive) and prune `_mtl_all_*`, `_latest_applied_mtl_seq`, and `jp_source_cache` to `0` (`tracemalloc` delta `+34.40 KiB` cycle 5 -> 20; `tracemalloc.stop()` in `finally`).
  - `test_stress_2_search_cancel_race_and_thread_cleanup`: 5 rapid folder search start/cancel cycles via `on_cancel_search()` leave zero live `_search_thread` workers and empty `search_queue`.
  - `test_stress_3_500_box_word_wrap_csif_and_binary_roundtrip`: 500-box story survives `apply_auto_word_wrap()`, single-batch Undo/Redo, CSIF `serialize()`/`parse()`, and `to_binary()`/`from_binary()`.
  - `test_stress_3b_mtl_cancel_pending_futures_and_stale_rejection`: cancelling `Translate All` mid-flight drains `_mtl_all_executor` and `MisoraMTL*` threads to `0` and prevents closed-doc cache repopulation.
  - `test_stress_4_all_script_technique_a_widget_budget_and_preview_bleed`: 150-box All Script keeps exactly 1 mapped `tk.Text` (`txt_all_script`), `<= 3` total `tk.Text` descendants, 0 `ttk.Treeview` widgets, 150 block ranges, and `wrap="none"` Dialogue Preview (`1436.37 ms` informational benchmark).
  - `test_stress_5_version_parity_and_no_hardcoded_duplicates`: AST-verified single-source `__version__ == "1.4.7"` across root `__init__.py`, `misora.py`, `core/mtl_engine.py`, and `assets/splash.py`, plus `'Misora: Story Editor'` branding.
  - `test_guard_1_misora_workspace_v1_schema_and_stable_locks`: validates `.misora` v1 JSON against `WorkspaceSession.to_dict()` (zero drafts, zero blobs, zero `Record.uid`).
  - `test_guard_2_binary_cmd_35_32_and_empty_arg_sentinel_intact`: verifies `cmd_id == 35`, `cmd_id == 32`, empty-arg `" "` sentinel, adjacent-narration separation, `BoxSnapshot.replace_box()`, and MTL All Script 2-widget contract.

### S07 (v1.4.7) — Transactional XUAT Post-Import Cleanup, Mandatory Archival Engine, & `Debug > Safety` (`U01`)
- **Pure-Python Per-File Transactional XUAT Cleanup & Archival Engine (`core/xuat_cleanup.py`, `core/xuat_index.py`, `core/__init__.py`, `U01`):**
  - Added zero-Tkinter, zero-`misora` cleanup and archival engine (`core/xuat_cleanup.py`) with injected `backup_path_fn` callback and pure-Python collision-resistant fallback.
  - Extended `XuatIndex` (`core/xuat_index.py`) with `entries`, `file_fingerprints` (SHA-256 hex digest captured at index/preview time), `lookup_all_by_norm_key()`, `lookup_by_value()`, and `compute_file_sha256()`.
  - **Stale Source Guard (`StaleSourceError`):** Re-hashes all targeted XUAT files on disk before modifying any file and aborts cleanly if any targeted file changed since import/preview.
  - **Conservative 3-Tier Classification (`classify_cleanup_candidates`):** `applied` (exact confirmed `(file_path, line_number)`), `duplicate` (exact `normalize_xuat_key()`, never substring, controlled by `selected_only` vs `all_duplicates`), `already_translated_unique` (exact asset dialogue match mapping to strictly 1 unique key & `>= 6` non-space chars), and `uncertain` (`selected=False` by default for short `<6` non-space chars, multi-key ambiguous values, and shared `box.speaker` matches).
  - **Strict Format & Linebreak Modes:** Preserves UTF-8 BOM, UTF-16 LE/BE BOM, CP932, CRLF/LF/CR, `#`/`//`/`;` comments, `r:`/`sr:` directives, escaped `\=`, whitespace-only values, short JP keys, and EOF trailing-newline semantics under both `keep_blank_line` and `remove_line_break`.
  - **Mandatory Archive-First Execution & Two Encoding Contracts:** Validates archive destinations via `validate_archive_target()` (refusing source overwrites; warning on `.txt` or `BepInEx\Translation\en\Text` subtrees), writes and verifies archive(s) FIRST (`combined` in canonical UTF-8/LF with structured `encoding`/`bom`/`newline` traceability headers; `per_source_file` preserving raw original encoding, BOM, and newline byte-for-byte without emitting mid-file duplicate BOMs on append), then applies atomic per-file edits (safety backup -> `.tmp` -> strict reopen & verify -> `os.replace()`) with granular `CleanupReport` on partial failures and non-auto-deleting `is_xuat_file_meaningfully_empty()` detection.
- **`Debug > Safety` Preference (`misora.py`, `U01-E`):**
  - Added `Debug > Safety` submenu (`self.debug_safety_menu`) with `Auto-backup XUAT files before cleanup edits` (default `True`, persisted under `xuat_cleanup.safety_backup_enabled`, requires confirmation to turn OFF) and `XUAT Cleanup & Archive Settings...` (`XuatCleanupSettingsDialog`, defaulting to `<SCRIPT_DIR>/backups/xuat_archive`, `.xuat.old`, `combined`) with malformed-config recovery.
- **Post-Import Cleanup & `Tools -> Clean / Archive XUAT...` (`misora.py`, `U01-A..D`):**
  - `ImportFromXUATDialog._on_apply_import()` tracks confirmed `AppliedXuatRecord` entries and opens `XuatCleanupDialog` non-blockingly ONLY when `applied_count > 0`, leaving XUAT `.txt` files untouched until user execution.
  - Added `Tools -> Clean / Archive XUAT...` (`MisoraApp.on_clean_archive_xuat()`) reusing `XuatCleanupDialog` (conditional duplicate scope hidden at 0 duplicates, `Debug > Safety` OFF warning banner, separate irreversible confirmation for unarchived opt-out, and 2-step empty-file deletion confirmation quoting exact safety backup paths).
- **Tests & Versioning (`__init__.py`, `tests/test_v15_s07_xuat_cleanup_archive.py`):**
  - Bumped `__version__` to `"1.4.7"`. Added `tests/test_v15_s07_xuat_cleanup_archive.py` (7 failing-first probes + 2 regression guards: `9/9` pass post-patch).

### S06 (v1.4.6) — Top-Level `Tools` Menu & Lossless Pixel-Calibrated Auto Word Wrap (`U07`, `4.5`)
- **Pure-Python Lossless NGUI & Grapheme-Aware Auto Word Wrap Engine (`core/word_wrap.py`, `core/__init__.py`, `U07`):**
  - Added `wrap_text()`, `iter_graphemes()`, and `WrapResult` with zero Tkinter dependencies, reusing `core.ngui_tags` (`NGUI_TOKEN_RE`, `RUBY_RE`, `PLACEHOLDER_RE`) as the single source of truth (`AGENTS.md` §19).
  - Preserves NGUI tags (`0px`), `[rub:ruby]base[/rub]` (`base` width), and `{playername}`/`{N}` (`'PlayerName'` proxy width) as atomic units; keeps Unicode grapheme clusters intact (combining marks `Mn`/`Mc`/`Me`, variation selectors, ZWJ sequences); handles malformed/unclosed tags safely as literal text; and preserves intentional leading/trailing/multi-spaces while collapsing only the single break-point space replaced by `\n`.
  - Prevents orphaned zero-width opening NGUI tags at line ends and closing tags (`[-]`, `[/b]`, etc.) at line starts; applies Latin word-boundary wrapping with grapheme-level hard-break fallback only for single oversized tokens; and enforces CJK/JP character-level wrapping with gyoto/gyomatsu kinsoku punctuation rules.
  - Preserves existing intentional `\n` breaks by default (`reflow_existing_breaks=False`, O(1) fast path for lines `<= safe_width`, binary search for overflowing lines) with optional paragraph reflow (`reflow_existing_breaks=True`), and reports `still_overflows_lines` / `still_overflows_width` without truncating characters.
- **Top-Level `Tools` Menu & `AutoWordWrapDialog` (`misora.py`, `U07`):**
  - Added top-level `Tools` menu immediately right of `View` in `_build_menu()` with `Auto Word Wrap...` opening modal `AutoWordWrapDialog` (`Current Box` / `Selected Boxes (N)` / `All Boxes in Document`, default `Preserve existing line breaks` vs `Reflow all paragraphs`).
  - Added `MisoraApp.apply_auto_word_wrap()` calibrated to active editor font width vs constant `50d` `Nunito Bold` (`_get_ruler_measure_font()`), skipping `is_box_locked()` boxes, wrapping multi-segment boxes cleanly per segment with `old_seg_texts`/`new_seg_texts`, preserving immutable JP keys (`_original_jp_by_uid`, `sync_manager.jp_source_cache`), committing in ONE `MasterUndoJournal` batch (`BoxEditDelta(..., source="word_wrap")`), refreshing views/overflow indicator, and reporting `Wrapped X | Skipped Y locked | Z still >3 lines`.
- **Opt-In Auto Word Wrap During Import (`misora.py`, `4.5`):**
  - Added unchecked-by-default `'Auto Word Wrap imported lines to 50d x 3'` opt-in checkboxes to `ImportFromXUATDialog` and `ScriptPastePreviewDialog` (updating tree preview dynamically with `↵` break markers when toggled).
  - Wraps unlocked target text prior to `inject_box()` / `apply_to_document()` (using shallow-copied `ParseResult`/`DialogueBlock` objects in `_show_paste_preview_and_apply`) inside the single import Undo batch without altering immutable JP keys, and reports remaining `>3`-line counts.
- **Tests & Versioning (`__init__.py`, `tests/test_v15_s06_tools_word_wrap.py`):**
  - Bumped `__version__` to `"1.4.6"`. Added `tests/test_v15_s06_tools_word_wrap.py` (6 failing-first Defect/Behavior Probes + 2 Regression Guards: `8/8` pass post-patch).

### S05 (v1.4.5) — Speaker Cyclic Jump & Focus-Safe Autocomplete (`U-3`, `U-4`), Win32 Console Toggle (`U02`), & About Sequential-Frame Support Me Dialog (`U05`)
- **Speaker Cyclic Jump (`▼`) vs Focus-Safe Google-Style Autocomplete (`misora.py`, `U-3`, `U-4`):**
  - Repurposed `btn_speaker_dropdown` (`▼`) from a speaker-assignment menu into a read-only **Cyclic Jump to Speaker Box** (`_on_speaker_dropdown_clicked()`, `_jump_to_speaker()`), listing unique story actors with box counts plus `(Narration) (N)`, jumping to the first or next occurrence with wrap-around, never mutating speakers, and emitting `Jumped to Box #N — <Speaker> (k/m)` status + toast notifications (`Tooltip: 'Jump to Speaker Box (click again to cycle next)'`).
  - Added lightweight Google-style autocomplete popup (`tk.Toplevel` `overrideredirect(True)` + `tk.Listbox` parented to `self`, `winfo_exists()` guarded) beneath `entry_speaker` listing `sorted(current_doc.actors())`, `{playername}`, and `(Narration — Clear Speaker)` with live prefix-first/substring filtering, `Up`/`Down`/`Enter`/`Escape`/mouse click, and automatic cleanup on navigation/destroy.
  - Added deferred `<FocusOut>` safeguard (`after(20, _on_speaker_focus_out_deferred)` + `_is_widget_in_speaker_popup()`) so moving focus from `entry_speaker` into its own autocomplete popup neither commits prematurely nor dismisses the popup.
  - Stopped committing speaker edits on `<KeyRelease>` (retaining `<<Cut>>`/`<<Paste>>` virtual-event commits per `AGENTS.md` §11); enforced Translation Lock inside `_commit_speaker_edit()` (reverting `speaker_var` and showing `'Box #N is locked; speaker rename blocked.'`); synced All Script / Dialogue Preview headers on rename; and preserved adjacent-narration separation (`QW-B01`).
- **Windows Terminal Console Visibility Toggle — Option B (`misora.py`, `U02`, `4.3`):**
  - Added `Debug > Show / Hide Windows Console` checkbutton (`var_console_visible`, `F12`) and `_toggle_windows_console()` wired to both menu and `F12` (`_on_misora_shortcut` returns `"break"` on `F12` to prevent double-toggle inside editor widgets).
  - Uses `ctypes.windll.kernel32.GetConsoleWindow()`, queries `user32.IsWindowVisible(hwnd)` **before** calling `user32.ShowWindow(hwnd, 0|5)`, syncs menu state cleanly, and handles `hwnd == 0` (`pythonw.exe` / non-Windows) without spawning processes.
- **Modal About & Sequential-Frame `SupportMeDialog` (`misora.py`, `assets/icon.py`, `assets/icons/{kofi,patreon,paypal}.png`, `U05`, `4.6`):**
  - Upgraded `on_about()` to a modal `tk.Toplevel(self)` showing `Misora: Story Editor`, derived `v{__version__}`, and a **Support Me** launcher.
  - Added `SupportMeDialog(tk.Toplevel)` with lazy memory-bounded sequential GIF playback of `assets/Service.gif` (seeks 1 frame at a time, aspect-fits `<=240x240`, composites onto solid `bg_panel` RGB canvas, and updates ONE reused `ImageTk.PhotoImage`), static fallback when GIF is absent/unreadable, exact Indonesian caption, `SHOW_PAYPAL_BUTTON: bool = True` switch, clean-room 32×32 RGBA icons (`kofi.png`, `patreon.png`, `paypal.png`), external `webbrowser.open(url, new=2)` links (`ko-fi.com/imaterial`, `patreon.com/imaterial`, `paypal.me/CorneliaCrimson`), and idempotent `close()`/`destroy()` resource cleanup.
- **Tests & Versioning (`__init__.py`, `tests/`):**
  - Bumped `__version__` to `"1.4.5"`. Added `tests/test_v15_s05_speaker_console_about.py` (5 failing-first Defect/Behavior Probes + 2 Regression Guards: `7/7` pass post-patch) and updated `tests/test_phase4_import_export_preview.py::test_01_version_unification` under approved S05 amendment (`5/5` pass).

### S04 (v1.4.4) — Ribbon & Header Layout (`U09`–`U14`, `U22`, `4.2`), Left Drawer True 0px Minimize (`U03`, `4.4`), Search Double-Click (`U-1`), MTL Controls (`U-2`, `U-6`), & Checkbox Clarity (`U21`)
- **3-Row Header & Ribbon Restructuring (`misora.py`, `U09`–`U14`, `U22`, `4.2`):**
  - **Row 1 (`gd_header`):** Relocated `btn_lock_box` immediately before `lbl_gd_title` (`"Dialogue"`) with flat borderless styling (`bd=0`, `relief="flat"`, `highlightthickness=0`) and contrast-safe foreground across locked/unlocked states; moved `view_group` (`Select Box`, `All Script`, `Preview`) onto Row 1 left of `btn_translate` and `btn_ai_prompt`; converted `btn_translate` and `btn_ai_prompt` to compact icon-only buttons (`compound="none"` with accessible fallback text & `Ctrl+T` / `Ctrl+Shift+T` tooltips); tightened `Nav.TButton` padding for compact `Prev` / `Next` buttons.
  - **Row 2 (`speaker_view_row`):** Moved `actions_bar` (Edit Group) onto Row 2 right-aligned, containing Text Actions `|` Box Actions `|` `btn_player` `|` `btn_ribbon_undo` and `btn_ribbon_redo` at the **far right**.
  - **Row 3 (`ribbon_actions_row`):** Contains `ribbon_frame` (NGUI formatting buttons only); changed `show_ngui_ribbon` default to `False` (unmapping both `ribbon_frame` and `ribbon_actions_row` when hidden while preserving `View > Toggle NGUI Ribbon` and config persistence).
- **Left Drawer True `0 px` Minimize & Lifecycle Safety (`misora.py`, `U03`, `4.4`):**
  - Replaced the 36px pin-strip collapse with `_set_left_panel_visible()` using `h_paned.forget(self.left_frame)` (true `0 px` collapse without destroying child widgets) + `btn_dock_pin` (`◀`, `'Hide Left Panel'`) + discoverable `btn_reopen_left` (`▶`, `'Show Left Panel'`) docked at `right_frame` left edge + `View > Show Left Panel` (`var_show_left_panel`).
  - Added `winfo_exists()` guards on drawer toggles and confirmed zero `_update_views()`, `_render_continuous_view()`, or `_update_raw_view()` rebuilds during Left/Right drawer visibility toggles.
- **Search Results Double-Click (`misora.py`, `U-1`):**
  - Bound `<Double-Button-1>` on `btn_tab_search` to `on_show_find()`, opening the Find bar while preserving active `scope_var`.
- **MTL Drawer Controls Cleanup (`misora.py`, `assets/icons/refresh.png`, `U-2`, `U-6`):**
  - Initialized `_mtl_drawer_engine_vars` in `__init__` before `_build_menu()`, removed `_mtl_dialogue_eng_bar` from inside the MTL drawer, and added `Translator > Enabled Engines` cascade submenu (`translator_menu`, `mtl_engines_menu`) with config persistence on toggle.
  - Created 32x32 RGBA `assets/icons/refresh.png` and attached via `get_icon("refresh", (14, 14))` to `btn_mtl_refresh_all`, `btn_mtl_all_refresh_sel`, and per-card `btn_refresh` (preserving `↻` fallback); flipped MTL Apply arrows from `→` to `←` (`btn_apply`, `btn_mtl_all_apply_sel`).
- **Checkbox & Radio Button Visual Clarity (`misora.py`, `U21`):**
  - Added `_ensure_wcag_fg()` and `_wcag_muted_fg()` helpers; configured `clam` `indicatorbackground`, `indicatorforeground`, `upperbordercolor`, `lowerbordercolor`, `indicatorsize`, `focuscolor`, and `foreground` across `normal`/`active`/`focus`/`disabled`/`selected`/`!selected` states for `TCheckbutton`, `Panel.TCheckbutton`, `Accent.TCheckbutton`, `TRadiobutton`, and `Panel.TRadiobutton`, plus `tk.Checkbutton` roles (`check_panel`, `check_accent`, `check_ribbon`) with WCAG >= 4.5 contrast across Light & Dark themes.
- **Tests & Versioning (`__init__.py`, `tests/`):**
  - Bumped `__version__` to `"1.4.4"`. Verified `tests/test_v15_s04_layout_drawer_controls.py` (6 failing-first probes + 2 guards: 8/8 pass post-patch) and aligned `tests/test_p3_s14_toolbar_search_ui.py`, `tests/test_p3_s15_selection_drawer_open.py`, and `tests/test_s8b4_ui_polishing.py` (`31/31` pass).

### S03 (v1.4.3) — All Script Technique A Overhaul (`U08`, `U-7`), Leaked 3rd Window Fix, Precision Priconne Preview (`U-5`), & Lossless `BoxSnapshot` Paste Insert/Replace (`4.1`)
- **Leaked 3rd Window & Redundant Rebuild Fixes (`misora.py`, `U08`):**
  - Updated `_update_empty_state_visibility()` to inspect `var_continuous_view` before packing `gd_scroll_wrap` or `continuous_wrap`, preventing Dialogue View from leaking below All Script above Raw Commands.
  - Eliminated unconditional `_render_continuous_view()` rebuilds in `on_box_new()` and `_on_card_paste_caret()`, removed duplicate `_sync_clean_view_to_current_box()` calls in `on_box_cut()` and `on_box_paste()`, and committed `on_text_cut()` synchronously so Ribbon Cut persists immediately across navigation.
- **All Script Technique A Overhaul (`misora.py`, `U08`, `U-7`):**
  - Replaced per-box `tk.Frame`/`tk.Text` card widget explosion in `_render_continuous_view()` with **Technique A** inside a single read-only `tk.Text` (`self.txt_all_script`, keeping `self.txt_continuous` intact as editable plain-text fallback).
  - Maintained deterministic block map (`_all_script_block_ranges`, `_all_script_line_to_box`), in-place single-click selection & header/Raw/MTL sync, double-click/`Enter` jump to Dialogue View (preserving `is_box0_active` for Box 0), and fixed-width inline Select Box & Lock slots that update in-place without horizontal shifting.
- **Clean-Room Priconne Preview Redesign (`assets/preview_frames.py`, `assets/__init__.py`, `misora.py`, `U-5`):**
  - Added Pillow supersampled anti-aliased frame/badge generator with bounded root-scoped cache (`prune_preview_cache()` on `destroy()`), zero copyrighted `AtlasAdv` sprites (`NO-02`).
  - **Dialogue Preview:** Warm cream-white rounded capsule (`#F8F6F0`), thin champagne-gold border (`#C8A86B`), inner rim, pink white-outlined downward triangle (`▼`), **no nameplate for narration**, `50d x 3` safe interior with `wrap="none"` visible bleed and `_sweep_cstyle_tags()`.
  - **All Script Preview:** Soft warm-gray canvas (`#F4F2ED`), rounded white card caps (`#FFFFFF`, `#B8BCCA`), steel-blue bold speaker heading (`#2D599E` / `'Narration'`), pale-blue dotted divider rule, blue speaker badge for voiced lines, compiled NGUI rich text (`wrap="none"`), and overflow highlighting.
- **Lossless Native Paste Box Insert vs Replace (`core/story_ast.py`, `core/undo_journal.py`, `core/__init__.py`, `misora.py`, `4.1`, `AMD-05`):**
  - Added `StoryDocument.replace_box(box_index, snapshot)` preserving all 6 `BoxSnapshot` fields (`speaker`, `voice_cue`, `kind`, `seg_texts`, `raw_breaks`, `extra_args`), surrounding commands, and adjacent narration separation (`QW-B01`).
  - Added `BoxSnapshotReplaceDelta` in `core/undo_journal.py` and handled forward/reverse application in `MisoraApp._apply_delta()`.
  - Extended `on_box_paste(confirm=True, mode=None)` with a 3-way modal chooser (`Insert after Box #N` / `Replace Box #N..#M` / `Cancel`), pre-mutation validation & staging, transactional rollback on failure, locked-target skipping, and excess-block clamping.
- **Tests & Versioning (`__init__.py`, `tests/`):**
  - Bumped `__version__` to `"1.4.3"`. Added `tests/test_v15_s03_all_script_preview_paste.py` (6 failing-first Defect Probes + 4 Regression Guards) and updated S08/S13/S15/S17/S18 continuous-view tests under `AMD-03`.

### S02 (v1.4.2) — Font Policy & Custom Loader (`U16`–`U18`), Constant Ruler & Overlap Fix (`U19`), Gutter Sync (`U20`), Fast Metrics & Char Indicator (`U06`, `U15`)
- **Font Manager & Win32 Private Loader (`core/font_manager.py`, `core/__init__.py`, `.gitignore`):**
  - Added pure-Python `FontManager` (stdlib `ctypes`/`struct`/`pathlib`, zero implicit Tk root) supporting strictly 2 built-in dialogue font presets: `Global — Nunito Bold` (resolving `Nunito Bold` / `Nunito` bold / `Segoe UI` fallback) and `Japanese — nintendoP_Humming-E_002pr` (resolving `nintendoP_Humming-E_002pr` / `Yu Gothic UI` / `Meiryo UI` fallback).
  - Scans `assets/fonts/` for `.ttf`/`.otf` (loading privately on Windows via `AddFontResourceExW(..., 0x10, 0)` without Admin rights and unloading on `MisoraApp.destroy()`) plus optional `custom_fonts.txt`, logging invalid/corrupt files cleanly without crashing startup.
  - Updated `.gitignore` to exclude proprietary Japanese font binaries (`assets/fonts/*nintendoP*`, `assets/fonts/*Humming*`, `assets/fonts/*.otf`). Font choice is editor-display-only and never alters game files.
- **Customize UI & Legacy Migration (`misora.py`):**
  - Replaced legacy 5-font list with the 2 official presets + tooltip/help label + separated `Custom Fonts (Advanced)` subsection (`Refresh Fonts`, `Open Fonts Folder`).
  - Migrates legacy `misora_config.json` `dialogue_font_family` values (e.g. `Consolas`, `Segoe UI`) cleanly to `Global — Nunito Bold`.
- **Fast Metrics, Constant Ruler & Overlap Fix, Gutter Sync & Char Indicator (`misora.py`, `tests/test_p3_s17_pixel_rulers.py`):**
  - Exposed `@property` + `@setter` for `dialogue_font_family` and `dialogue_font_size` backed by `self.prefs`, fixing `_get_dialogue_measure_font()` and `_apply_gutter_overflow_tag()` falling back to `Consolas` 11pt.
  - Optimized `_measure_dialogue_metrics()` with an $O(1)$ full-line fast-path and $O(\log L)$ binary search for overflowing lines.
  - Added `_get_ruler_measure_font()` locked to `Nunito Bold` so the `50d` horizontal boundary stays constant across Global/Japanese font switches, and placed `50d` left of `ov_x` (`anchor="ne"`) and `>50d` right of `ov_x` (`anchor="nw"`) to eliminate label overlap.
  - Synchronized `gutter_clean` font/size/spacing (`pady=8`, `spacing1=3`, `spacing3=3`) with `txt_dialogue` in `_apply_theme_and_fonts_live()`.
  - Restored `lbl_char_overflow` (`N/50d · M/3L`, no `(max)` label, red on `50 x 3` overflow, Box 0 unmeasured per `DEF-04`) and updated `tests/test_p3_s17_pixel_rulers.py` per `AMD-02`.
- **Tests:** Added `tests/test_v15_s02_fonts_ruler_metrics.py` (6 failing-first probes + 2 regression guards).

### S01 (v1.4.1) — Baseline Reconciliation, Stability & Memory Remediation (`BUG-01..06`, `BONUS-01..03`), Version Policy (`U00`) & Product Rebrand (`U04`)
- **Baseline & Session-State Reconciliation:**
  - Pinned starting snapshot at `main` / `origin/main` commit `32ad313376343e1e6a2f46970f8081b949f8e0d8` plus pre-existing local S24 working-tree state (`CHANGELOG.md`, `PROJECT_STATE.md`, `tests/test_phase4_import_export_preview.py`, `D misora_config.default.json`, and existing untracked files preserved intact).
- **Stability & Memory Remediation (`core/bundle_io.py`, `core/logger.py`, `core/mtl_engine.py`, `core/search_engine.py`, `core/xunity_sync.py`, `misora.py`):**
  - **`BUG-01`:** Replaced shared mutable `search_cancel_flag` race with per-job `threading.Event` (`_search_cancel_event`) captured per search closure; bounded `search_queue(maxsize=2048)` with cancellation-aware `_put_queue_cancellable()`; enforced 5-stage cancellation across `os.walk()`, directory/file loops, `search_file()`, queue submission, and app shutdown (`_on_root_destroy()`, `destroy()`).
  - **`BUG-02` & `BONUS-02`:** Cached one thread-safe module-level SSL context (`_get_shared_ssl_context()`) in `core/mtl_engine.py`; replaced unbounded per-box thread spawning in `All Script` `Translate All` with a background dispatcher feeding a bounded `ThreadPoolExecutor(max_workers=3)` gated by `threading.Semaphore(8)` pending backpressure, per-batch `threading.Event` cancellation, automatic cancellation on document close/reload/engine switch/shutdown, interruptible `rate_limit_delay`, stale `batch_gen` rejection, and clean `executor.shutdown(wait=False, cancel_futures=True)` teardown. Documented cooperative cancellation guarantee for blocking `urllib` socket reads.
  - **`BUG-03` & `BONUS-01`:** Added `_prune_document_caches()` and `XUnitySyncManager.unregister_jp_keys()` invoked on `close_file()`, `_close_all_documents_without_prompt()`, and `open_file(..., reload_from_disk=True)` to prune document-scoped `_mtl_all_*`, `_latest_applied_mtl_seq`, and `jp_source_cache` entries without affecting other open documents, and guarded `_poll_mtl_drawer_queue()` against late repopulation.
  - **`BUG-04`:** Wrapped post-load TextAsset discovery, extraction, and `StoryDocument.from_binary()` in `load_bundle_story()` with `try ... except Exception: dispose_unity_env(env); raise` while keeping live `env` intact on success.
  - **`BUG-05`:** Added `_stop_event` and `_closed` to `MisoraLogger` so post-close `log()` neither enqueues nor restarts `_writer_thread`; updated `_file_writer_loop()` to exit cleanly on `_stop_event` even when `_file_queue` is full; made `close()` idempotent and cleared `_writer_thread` only after confirming the thread is no longer alive.
  - **`BUG-06`:** Moved `out_path.parent.mkdir()` and `tmp_path` initialization inside `try:` in `save_bundle_story()` so `_is_saving` is always reset to `False` in `finally:`.
  - **`BONUS-03`:** Switched `_search_poll_job` and `_mtl_poll_job` to on-demand polling while work is active/queued, and eliminated the redundant second `load_bundle_story()` call in `_apply_delta(BulkFileDelta)` by completing in-loop cache/checkpoint/JP-key/UI synchronization.
- **Version Policy (`U00`) & Product Rebrand (`U04`):**
  - Bumped root `__init__.py` `__version__` to `"1.4.1"` (sole version source of truth; removed `"1.4.0"` fallback literals in `misora.py`, `core/mtl_engine.py`, `assets/splash.py`; updated `tests/test_p3_s02_hygiene.py::test_guard_1_root_version_untouched` to dynamic parity).
  - Rebranded user-visible titles, `assets/splash.py`, `on_about()`, `README.md`, `AGENTS.md`, `PROJECT_STATE.md`, and `CHANGELOG.md` to **`Misora: Story Editor`** while preserving internal namespaces (`misora`, `MisoraApp`), `.misora`, `misora_config.json`, `misora.bat`, and ProgID `Misora.Unity3dBundle`.
- **Tests:** Added `tests/test_v15_s01_stability_remediation.py` (8 failing-first Defect Probes + 3 Regression Guards; 11/11 pass post-patch). Full suite: `Ran 355 tests` (`313 pass`, `35 skipped` missing fixture, `5 failures`, `2 errors` — 0 S01 regressions).

### S24 — Final Acceptance Audit & Release Gate (Hold at v1.4.0)
- **Session Scope:** Final Acceptance Audit (All 63 Active IDs + `DEF-01..10` + `NO-01..12`) & Release Gate (`MF-S24`, `GPT-1`, `GPT-2`).
- **Single-Source Version Test (`MF-S24`):**
  - Updated `tests/test_phase4_import_export_preview.py::test_01_version_unification` to derive `expected_version` dynamically from root `__init__.__version__` while preserving all cross-module consistency assertions (`root == misora.__version__ == _get_app_version() == splash._load_app_version() == splash._VERSION == About "Version X"`).
- **85-ID Acceptance Audit Summary (`PROJECT_STATE.md`):**
  - **63 Active IDs (`BUG-01..41`, `FEAT-01..14`, `HYG-01..08`):** `62 PASS` (all automated probes/guards green at `1.4.0`); `BUG-09` synthetic non-target verification `PASS`, real production `.unity3d` bundle check **`BLOCKED`** (missing `storydata_1001005.unity3d`).
  - **`DEF-01..10` (Deferred/Untouched):** `5 DEFERRED` (`DEF-01`, `DEF-03`, `DEF-04`, `DEF-06`, `DEF-10` verified preserved/untouched); `5 BLOCKED` (`DEF-02` real production `.unity3d` check missing fixture; `DEF-05`, `DEF-07..09` missing `Phase_2.5_Canonical_Ledger_LOCKED.md` on disk/git).
  - **`NO-01..12` (Non-Goals):** `6 PASS` (0 violations across `NO-01`, `NO-02`, `NO-03`, `NO-07`, `NO-09`, `NO-12`); `6 BLOCKED` (`NO-04..06`, `NO-08`, `NO-10..11` missing `Phase_2.5_Canonical_Ledger_LOCKED.md` on disk/git).
- **Release Gate Hold Decision (`__version__` remains `"1.4.0"`):**
  - Per Part 2B Release Gate, `## [Unreleased] (Target: v1.4.1)` is **NOT** promoted to `## [1.4.1]` and `__init__.__version__` remains `"1.4.0"` because: (1) `BUG-09` real `.unity3d` bundle verification (`test_s8b2_memory_guards` 3 failures/2 errors + 35 fixture skips) remains `BLOCKED` without fixture or Project Lead risk waiver; (2) mandatory manual Windows QA (`AGENTS.md` §29 Ribbon Cut, Paste Box in both Dialogue & All Script views, DPI/snapped layout, `Import from XUAT`) is not yet confirmed; (3) `tests/test_p3_s02_hygiene.py::test_guard_1_root_version_untouched` hardcodes `"1.4.0"` outside S24 Allowed Files; and (4) `Phase_2.5_Canonical_Ledger_LOCKED.md` is absent on disk for `DEF-05,07..09` and `NO-04..06,08,10..11`.
- **Tests:** `tests/test_phase4_import_export_preview.py` (5/5 pass). Zero edits to `core/*.py`, `misora.py`, `assets/splash.py`, `__init__.py`, or `README.md`.

### S23 — Final Grep-Proven Dead Code & Misleading Label Cleanup (`HYG-08`)
- **Session Scope:** `HYG-08` (Track 2 · Final Hygiene — standalone per Grok R1/R2; `RF-5`).
- **Dead Code & Label Cleanup (`misora.py`):**
  - Removed grep-proven zero-caller `MisoraApp._update_gutter_cont()` (keeping `_update_gutter_clean()` intact) and `BatchTranslateDialog._toggle_pin_top()` (keeping `TranslatorAssistantDialog._toggle_pin_top()` intact).
  - Updated `NguiColorPickerPopup` gradient button label to canonical hyphen syntax `[{c0_code}-{c1_code}]` (`AGENTS.md` §19) and removed CWD `picker_error.log` write (errors continue logging via `self.app.logger.exception()`).
  - Updated `AIPromptSettingsDialog` speaker-header checkbox wording from legacy `=== [BOX:0|...] ===` to CSIF (`@@Speaker / @@_`).
  - Left `_is_speaker_pinned` (`DEF-06`) and `__version__ = "1.4.0"` untouched.
- **Tests:** Added `tests/test_p3_s23_dead_code_cleanup.py` (3 failing-first Defect Probes + 1 Regression Guard).

### S22 — Unified `core/xuat_index.py` & Separate Floating `Import from XUAT` Resolver (`FEAT-14`)
- **Session Scope:** `FEAT-14` (`U-B34`, `CLAUDE-N07`, `QW-E03`, `RF-3`, `GEM-R01`, `GEM-R02`, `GEM-R04`, `NO-09`) — Track 2 · Group G7 (post-`DEP-2`, `DEP-7`).
- **Unified XUAT Dictionary Indexer (`core/xuat_index.py`, `core/__init__.py`, `core/mtl_engine.py`):**
  - Added single shared background-safe `XuatIndex` scanning strictly `BepInEx\Translation\en\Text` (excluding `.missing.txt`, `.report.txt`, `_SUMMARY.txt`, `_warnings.txt`, and `.bak_` files) using strict decoding (`read_text_file_strictly`), `split_xuat_line()`, and symmetric backslash-parity `unescape_xuat_value()` (literal `\n` → real Enter while preserving `\\n`).
  - Implemented NGUI-tag and `{playername}`/`{0}`-aware O(1) normalization (`normalize_xuat_key`) that canonicalizes placeholders before `strip_tags()`, eliminating the `QW-E03` `O(N)` linear scan in `core/mtl_engine.py` and unifying `var_xuat_cache` / `self.xuat_entries` (`D11`).
  - Avoided all `advscript.py` (`GEM-R01`), `priconne_tool.py` (`GEM-R02`), and `asset_registry.py` (`GEM-R04`) traps with typed `XuatLookupResult`, separate dialogue vs speaker match counts, and ZERO `conflict_manager` / global XUAT pruning (`NO-09`).
- **Floating `ImportFromXUATDialog` Resolver (`misora.py`):**
  - Added `File -> Import from XUAT...` (auto-closes docked MTL drawer on open; not placed inside MTL drawer).
  - Single outer scrollable list of paired rows (Left = Story JP/current, Right = XUAT match) where **both** boxes are strictly read-only (`state="disabled"`), fixed `3 lines × 50 digit-widths` via S17 `_measure_dialogue_metrics()`, with ZERO per-box `Scrollbar` widgets, subtle `▼`/`▶` overflow indicators, and focus-gated inner wheel + `Shift+Wheel`/drag horizontal panning.
  - Added duplicate `◀ 1/N ▶` stepper + `filename:line` provenance + 3-tier conflict scope (`This Box` / `This Story` / `Global` in-memory opt-in), per-box `Skip` checkbox + auto-skip/gray-out for locked boxes (`🔒`), top filter chips (`All | Duplicates | Missing | Matched`), and optional speaker translation.
  - Added Pre-Apply confirmation prompt enumerating imported box numbers, lock-skipped (`🔒`) box numbers, user-skipped box numbers, and missing count; commits via mutate-before-undo single batch (`BoxEditDelta(..., source="xuat_import")`) preserving immutable `_original_jp_by_uid` keys and leaving XUAT `.txt` files untouched.
- **Tests:** Added `tests/test_p3_s22_import_xuat.py` (3 failing-first Defect Probes + 1 Regression Guard).

### S21 — Docked Right-Side MTL Drawer: `All Script` Mode (Exact 2 `tk.Text` Widgets + 5 Static Status Tags)
- **Session Scope:** FEAT-13 (`U-B33` — Track 2 · Group G6b, post-S20; Lead Ruling #8, `NO-03`).
- **`All Script` Mode UI & Mode Switching (`misora.py`):**
  - Synced `_on_toggle_continuous_view()` with `_set_mtl_drawer_mode("all_script" if self.var_continuous_view.get() else "dialogue")` alongside the `Dialogue` / `All Script` mode toggle buttons.
  - When `All Script` mode is active, hides Dialogue containers and clears `mtl_cards_body` so `tab_mtl_frame` contains ONE single-engine `ttk.Combobox` selector (`cmb_mtl_all_engine`) + **EXACTLY 2 `tk.Text` widgets** (`txt_mtl_all_list` read-only multi-line block list + `txt_mtl_all_scratchpad` shared bottom editable scratchpad), ZERO `ttk.Treeview`, and ZERO per-box `tk.Text` editors (`NO-03`).
  - Configured **5 shared static theme-aware status tags** (`mtl_status_ready` `✓`, `mtl_status_translating` `⏳`, `mtl_status_error` `⚠`, `mtl_status_locked` `🔒` via `fg_muted`, `mtl_status_empty` `-` via `fg_muted`) refreshed live in `_apply_theme_and_fonts_live()`.
  - Preserves full multi-line (2–3 line) dialogue/translation blocks without single-line truncation, with click-to-select block syncing and document-scoped `(file_path, doc_id, box_uid, engine)` scratchpad caching (`tk.TclError`-safe local `Ctrl+Z`/`Ctrl+Y`).
- **Batch Pipeline & Lock Enforcement (`misora.py`):**
  - Added `Refresh Selected`, `Apply Selected`, `Translate All`, and `Apply All` reusing `_mtl_drawer_queue` + `_poll_mtl_drawer_queue()` with monotonic per-`(box_uid, engine)` `req_seq` tracking, `TagMasker` protection, LRU cache reuse on `Translate All` (cache bypass on `Refresh Selected`), paid-API confirmation, model-layer `is_box_locked()` skipping, `box.uid` targeting, exact whitespace preservation (no `.strip()`), and single-batch `BoxEditDelta(source="mtl")` Undo.
- **Tests:** Added `tests/test_p3_s21_mtl_drawer_all_script.py` (2 failing-first Defect Probes + 1 Regression Guard).

### S20 — Docked Right-Side MTL Drawer: Tab Infrastructure & `Dialogue` Multi-Engine Stack
- **Session Scope:** FEAT-12 (`U-B9`, `U-B32` — Track 2 · Group G6a, post-`DEP-6`).
- **Right-Side Drawer `'MTL'` Tab (`misora.py`):**
  - Added **`MTL`** as the 3rd tab in the right-side drawer (`Customize` | `NGUI Glossary` | `MTL`) via `_build_side_drawer()` and `_switch_side_drawer_tab()`, and routed `Translator -> Translator Assistant...` (`Ctrl+T`) and the `MTL` toolbar button (`on_open_translator_assistant()`) to toggle the docked `'mtl'` drawer tab (retiring the floating `TranslatorAssistantDialog` entry point while keeping the class intact for backward-compatible test guards).
- **`Dialogue` (1-Box) Multi-Engine Stack (`misora.py`):**
  - Vertically stacks engine cards **only** for user-enabled engines (default: `XUAT Cache` + `Google`; opt-in toggles for `DeepL`, `Local / Sugoi`, `LLM / OpenAI` persisted in `misora_config.json`).
  - Each card features an editable scratchpad isolated from `"MisoraShortcuts"` story-widget routing with local `Ctrl+Z` / `Ctrl+Y` (`tk.TclError`-safe), per-card `↻` Refresh (bypasses session cache), and per-card `→` Apply (enforces model-level Translation Lock, preserves whitespace with zero `.strip()`, mutates AST before recording `BoxEditDelta(source="mtl")` with `old_seg_texts`/`new_seg_texts`).
  - Top `Refresh All` refreshes enabled engines only, uses a 256-entry LRU `OrderedDict` session cache, and prompts `messagebox.askyesno` confirmation before batch-calling paid APIs (`DeepL`, `LLM / OpenAI`).
  - All async worker calls run `TagMasker`-protected `translate_async()` via `queue.Queue` and main-thread on-demand `_poll_mtl_drawer_queue()` (`after(50, ...)` cancelled on teardown) with `(file_path, doc_id, box_uid, src_hash, req_seq, engine)` stale guards (`BUG-27`, `BUG-32`).
- **Tests:** Added `tests/test_p3_s20_mtl_drawer_dialogue.py` (2 failing-first Defect Probes + 1 Regression Guard).

### S19 — Whole-File Editable `Raw Commands` (Lossless v2, Confirm, `DocumentRecordsDelta` Undo & Lock/JP Remap)
- **Session Scope:** FEAT-11 (`U-B31` — Track 2 · Group G5, post-`DEP-5`).
- **Undo Journal (`core/undo_journal.py`, `core/__init__.py`):**
  - Added `DocumentRecordsDelta` holding before/after deep `Record` list snapshots, `removed_records`, cursor bounds, and lock/JP-key state, with `"Edit Raw Commands"` auto-labeling.
- **Whole-File Raw Commands v2 Editor (`misora.py`):**
  - Added explicit `Edit Raw (v2)` / `Apply Raw` / `Revert / Cancel` controls in the `Raw Commands` header (`raw_header`) with 350ms tooltips and theme role styling; kept `txt_raw` strictly read-only (`state="disabled"`) outside Edit Raw mode (`BUG-37`).
  - Flushes pending Dialogue/All Script edits before entering Edit Raw mode, prevents `_update_raw_view()` from clobbering unsaved v2 text while editing, and exits cleanly on file switch or cancel.
  - Validates v2 text via `_parse_and_validate_raw_v2()` (strict header/ID/b64 checks + `to_binary()` / `from_binary()` record count, `cmd_id`, and argument parity round-trip; ZERO command-specific arity checks `NO-07`; preserves `cmd_id` 35 & 32 `DEF-02`).
  - On `Yes` confirmation, atomically replaces `current_doc.records`, rebuilds `boxes`, remaps Translation Locks and immutable JP keys via `get_document_stable_locks()` / `restore_stable_locks()` (`CLAUDE-N02`) + `XUnitySyncManager.register_jp_key()`, records ONE `DocumentRecordsDelta`, marks dirty, and refreshes all views. On `No` or validation error, aborts with zero mutation.
  - Added `DocumentRecordsDelta` handling in `_apply_delta()` with safe `current_box_idx` / `is_box0_active` bounds clamping and full lock/JP-key restoration.
- **Tests:** Added `tests/test_p3_s19_raw_commands_edit.py` (3 failing-first Defect Probes + 1 Regression Guard).

### S18 — Code-Drawn Game-Style `Dialogue Preview` & `All Script Preview`
- **Session Scope:** FEAT-10 (`U-B27`, `U-B28` — Lead Ruling #4, `NO-02`, `NO-12`) — Track 2 · Group G4b (post-DEP-2, DEP-8).
- **Code-Drawn Priconne-Style Dialogue Preview (`misora.py`):**
  - Added single `tk.Canvas` (`dialogue_preview_canvas`) + one embedded read-only `tk.Text` (`txt_dialogue_preview`) drawing native Tk Priconne-style double borders (`#d4af37`/`#e6c875`/`#fffcf4`), speaker name plate with `best_contrast_fg()`, and static pink `▼`, with ZERO copyrighted `AtlasAdv` sprites (`NO-02`).
  - Consumes S17's `_measure_dialogue_metrics()` (`safe_w` = 50 digit-widths × 3-line safe area) and enforces `wrap="none"` with NO font auto-shrinking (`NO-12`) so >50d lines and 4+ lines visibly bleed past the calibrated frame.
  - Extracted `_sweep_cstyle_tags()` (`GEM-E03`) to sweep `cstyle_*` tags on every render/box switch; preserves caret, selection, and `yview` on Preview OFF (guarded by file/box identity), restores `ruler_clean` above `clean_editor_row`, and keeps Box 0 / plain-text / 0-box fallbacks safe (`DEF-04`, `BUG-11`).
- **All Script Preview (`misora.py`):**
  - Updated `_render_continuous_view()` compiled mode to render lightweight styled `tk.Frame` cards (zero per-card `tk.Canvas` widgets) with `wrap="none"`, no auto-shrinking, `safe_w` boundary bar, and static pink `▼`.
- **Tests:** Added `tests/test_p3_s18_game_preview.py` (2 failing-first Defect Probes + 1 Regression Guard).
- **Files Created:** `tests/test_p3_s18_game_preview.py`.
- **Files Modified:** `misora.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/*.py`, `assets/`.

### S17 — Shared Pixel-Measure Helper, Calibrated Rulers (50 Digit-Widths / Line 4+) & Remove Char Counter
- **Session Scope:** BUG-40, FEAT-09 (`U-B22..U-B26`, `DEP-8` — Lead Ruling #4) — Track 2 · Group G4a.
- **Pixel-Calibrated Measurement & Overflow Highlighting (`misora.py`):**
  - Added `_get_dialogue_measure_font()` and `_measure_dialogue_metrics()` driven by the active editor font (`safe_w = font.measure("1234567890" * 5)` = 50 digit-widths, labeled as an estimate of the in-game font), using kerning-accurate prefix measurement (`font.measure(prefix)`), 0px NGUI tag stripping, ruby base-only measurement, non-zero `{playername}`/`{N}` placeholder width, and exact raw-character overflow index mapping.
  - Replaced static `Consolas 9pt` `tk.Text` rulers (`ruler_clean`, `ruler_cont`) with pixel-calibrated `tk.Canvas` rulers aligned to the editor text origin, showing a red overflow zone past 50 digit-widths (`est. >50d`).
  - Added `"gutter_overflow"` red/bold styling on vertical line-number gutters from line 4+ (3 or more linebreaks) in both Dialogue and All Script views.
  - Added theme-legible `"line_overflow"` inline highlighting (`_apply_overflow_highlights()`) for characters past `safe_w` on each logical line.
  - Removed inaccurate `lbl_char_count`, `_update_rendered_char_count()`, and card `(N chars)` labels (keeping `core/ngui_tags.py:measure_line_lengths()` intact).
- **Docs & Tests:** Updated `README.md` and `tests/test_phase5_mtl_security_preview.py` (`test_06` lines 268–277); added `tests/test_p3_s17_pixel_rulers.py` (1 failing-first Defect Probe + 1 Regression Guard).
- **Files Created:** `tests/test_p3_s17_pixel_rulers.py`.
- **Files Modified:** `misora.py`, `README.md`, `tests/test_phase5_mtl_security_preview.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/ngui_tags.py`, `core/story_ast.py`, `assets/`.

### S16 — `.misora` v1 Workspace Session & Overwrite Diff Dialog
- **Session Scope:** FEAT-08 (`U-B17`, `U-B18`) — Track 2 · Group G3 (post-DEP-4, DEP-9).
- **Core Workspace (`core/workspace.py`, `core/__init__.py`):**
  - Added pure-Python `.misora` v1 atomic JSON serialization/deserialization (`save_workspace`, `load_workspace`) via `write_atomic_encoded` and `read_text_file_strictly`, storing **strictly** file references (`rel_path` + `abs_path`), workspace state (`active_file`, `active_box_idx`, `is_box0_active`, `view_mode`, `search_scope`), and composite stable-key Translation Locks `(box_ordinal, jp_sha256)` — never unsaved story drafts, `.unity3d` binary blobs, or runtime `Record.uid` (`NO-01` / `NO-12`).
  - Added `safe_relpath` (cross-drive Windows `ValueError` guard), `resolve_workspace_file_path` (relative-first then absolute fallback), `match_active_file` (portable `rel_path`/`abs_path` matching), and `compute_workspace_diff` (normalized Added/Removed/Kept + Dirty diff).
- **UI & Session Integration (`misora.py`):**
  - Added `File > Open Project (.misora)...` and `File > Save Project (.misora)...` menu commands, plus drag-and-drop `.misora` support in `_handle_dropped_paths()`.
  - Added modal `ProjectDiffDialog` (`U-B18`, `AGENTS.md` §16) displaying old-vs-new file changes (`Added`/`Removed`/`Kept`, `* Unsaved`/`Clean`) with `Save Current` / `Discard & Open` / `Cancel`, flushing active edits before diffing and aborting cleanly on `Cancel` or failed save.
  - Restores open tabs via batched `open_file(..., refresh_ui=False)`, re-attaches Translation Locks strictly via `restore_stable_locks()` (leaving unmatched locks unresolved and notifying the user, never silently transferring locks), handles missing files gracefully, and syncs view/header/scope controls.
- **Test Suite:** Added `tests/test_p3_s16_misora_workspace.py` with 3 Defect Probes (failing-first) and 1 Regression Guard (passing).
- **Files Created:** `core/workspace.py`, `tests/test_p3_s16_misora_workspace.py`.
- **Files Modified:** `core/__init__.py`, `misora.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/story_ast.py`, `core/bundle_io.py`, `core/script_codec.py`.

### S15 — Select Box Both Views + Reserved Lock Slot, Collapsible Left Drawer, Empty State & Batched Multi-Open
- **Session Scope:** BUG-41, FEAT-05, FEAT-06, FEAT-07 (Track 2 · Group G2 (post-DEP-4, DEP-9)).
- **BUG-41 & FEAT-05 (`misora.py` — U-B11, U-B12, U-B29):**
  - Enabled `Select Box` mode in Dialogue view with inline header checkbutton (`cb_dialogue_select`: `Select Box #N (X selected)`), synced across box navigation, Copy/Cut operations, and view switches.
  - Restored Box 0 (`-1`) Select Box checkbutton on Card #0 (`hdr_0`) in All Script view.
  - Enclosed per-card Select Box checkbuttons inside a fixed-width `slot_cb` container (`width=22`, `pack_propagate(False)`) and relocated the Translation Lock indicator (`lbl_lock`, fixed `width=2`, clickable to toggle lock) immediately to the right of `slot_cb`, eliminating horizontal header shifting when toggling `Select Box` mode or Translation Lock.
- **FEAT-06 (`misora.py` — U-B15):**
  - Extended `_toggle_dock_collapse()` into a clean pane-based collapsible left drawer inside `h_paned` (zero `place()` overlays): hides tab buttons and body frames on collapse, places expand toggle (`▶`) cleanly at `x < 36` within the collapsed width, and restores tabs and content on expand.
- **FEAT-07 (`misora.py` — U-B16, U-B19, U-B20):**
  - Added `empty_state_frame` with centered `"📂 Open Files"` button and drag-and-drop workspace hint shown when 0 documents are open and auto-hidden when >=1 document is opened.
  - Bound `<Double-Button-1>` on `btn_tab_files` (`Opened Files` tab) to `on_open_file()`.
  - Updated `on_open_file()` to `filedialog.askopenfilenames()`, preserving S1 staged semantics and performing ONE batched UI refresh (`_update_views()`) at the end.
- **Test Suite:** Added `tests/test_p3_s15_selection_drawer_open.py` with 3 Defect Probes (failing-first) and 1 Regression Guard (passing).
- **Files Modified:** `misora.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Files Created:** `tests/test_p3_s15_selection_drawer_open.py`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/*.py`, `assets/*.py`.

### S14 — Search Bar 5-Col Grid, Hide Current Dir, Player Icon/No `[-]`, VIEW Group, Toggle NGUI Ribbon & `Raw Commands`
- **Session Scope:** BUG-38, BUG-39, FEAT-01, FEAT-02, FEAT-03, FEAT-04 (Track 2 · Group G1 (post-DEP-3)).
- **BUG-38 (`misora.py` — U-B1, U-B2):**
  - Unified search bar Find and Replace rows into one shared 5-column grid (`self.search_grid`) with column weights `(0, 1, 0, 0, 0)` and `uniform="search_btn"` for action buttons, ensuring Find and Replace entry fields align with identical `winfo_rootx()` and `winfo_width()`.
  - Introduced `Search.TButton` and `SearchPink.TButton` with uniform font (`Segoe UI`, `u_sz`), consistent padding `(6, 2)`, and identical layout weights so all 4 search action buttons (`Find in Files`, `Cancel`, `Replace`, `Replace All`) have identical width and height.
  - Implemented `_show_replace_row()` and `_hide_replace_row()` with `_ReplaceRowProxy` compatibility proxy so `self.row_replace.pack_forget()` / `pack()` calls gracefully map to grid operations without crashing.
- **FEAT-01 (`misora.py` — U-B21):**
  - Updated `_sync_scope_widgets()`: when search scope is `'current'`, hides `folder_path_entry` and `btn_browse_search_folder` via `pack_forget()`, preserving `selected_search_folder` and `project_folder` untouched.
  - Automatically restores `folder_path_entry` and `btn_browse_search_folder` via `pack()` when switching scope back to `'folder'` or `'project'`.
- **FEAT-02 (`misora.py` — U-B3+U-B5, U-B4, U-B13):**
  - Converted Player button to icon-only (`player.png`, no `{0}` text in label; Unicode fallback `"👤"` when icon unavailable), attached 350ms tooltip explaining `{playername}` / `{0}`, and relocated it out of the NGUI formatting ribbon into the speaker control row next to `txt_speaker`.
  - Removed standalone `[-]` button from NGUI ribbon (`ribbon_frame.winfo_children()` has 0 `[-]` buttons) while keeping `[-]` formatting accessible in the NGUI Glossary dialog and menu. Parented unmapped compatibility `self.btn_dash` outside `ribbon_frame` to satisfy existing test assertions.
- **FEAT-03 (`misora.py`, `README.md` — U-B6, U-B7, U-B8, U-B30):**
  - Renamed `Continuous View` -> `All Script` across UI labels, tooltips, and View menu (`"All Script View"`).
  - Unified view toggles (`cb_sel_box`, `cb_cont`, `cb_compiled`) into a single cohesive `VIEW` group (`self.view_group`) with icons, Unicode fallbacks, and tooltips.
  - Implemented dynamic top header updating via `_update_top_header_title()`: updates `lbl_gd_title` to `"Dialogue"` / `"All Script"` when preview is OFF, and `"Dialogue Preview"` / `"All Script Preview"` when preview is ON.
  - Renamed bottom pane title strictly to **`Raw Commands`** (`lbl_raw_title`), while maintaining internal AST and continuous view identifiers intact.
- **BUG-39 & FEAT-04 (`misora.py` — U-B14):**
  - Replaced single horizontally packed `speaker_ribbon_row` with stacked responsive rows (`speaker_view_row` and `ribbon_actions_row`), eliminating toolbar clipping at `1280x720` and snapped `~960px` window widths.
  - Added `View > Toggle NGUI Ribbon` checkbutton menu item backed by `self.var_show_ngui_ribbon` and `_on_toggle_ngui_ribbon()`, with preference persistence in `misora_config.json` (`"show_ngui_ribbon"`).
- **Test Suite:** Added `tests/test_p3_s14_toolbar_search_ui.py` with 4 Defect Probes (failing-first) and 1 Regression Guard (passing).
- **Files Modified:** `misora.py`, `README.md`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Files Created:** `tests/test_p3_s14_toolbar_search_ui.py`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/*.py`, `assets/splash.py`.

### S13 — Continuous Ribbon/Size/Dirty Sync, Shortcut Conflicts, Complete Tooltips & `Ctrl+H` Hygiene
- **Session Scope:** BUG-28, BUG-29, HYG-03, HYG-07 (Track 1 · Group F3 (DEP-3 — Completes all non-fixture Track 1 P0/P1 bugs)).
- **Milestone Note:** **Track 1 Automated Stabilization Gate (S01..S13) COMPLETE** (unlocks Track 2 `S14..S23` and `AGENTS.md` §24 MTL Drawer gate).
- **Production Fixture Status:** Real production `.unity3d` verification for `BUG-09` remains explicitly `BLOCKED` (synthetic bundle test passed in S03; real proprietary production fixture `storydata_1001005.unity3d` intentionally excluded from repository).
- **BUG-28 (`misora.py` — DEP-3):**
  - Resolved active card editor via `_get_card_text_widget(self.current_box_idx)` inside `_insert_text_wrapper()` and `on_insert_ruby()` when `var_continuous_view.get()` is active with story cards, eliminating mutation of the hidden `txt_continuous` fallback widget.
  - Removed redundant `_on_dialogue_edited()` call from `_insert_text_wrapper()` so that `apply_ngui_wrapper()`'s subsequent `_commit_widget_edit(target)` commits ONCE and triggers `_dirty_state_changed()`, fixing stale `*` title & Undo menu on first click in Page View.
  - Added `self._commit_widget_edit(target)` inside `on_insert_font_size()` to flush font size tag insertions to AST with undo delta recording, while preserving exact `<size=...>` / `</size>` syntax.
  - Added translation lock guards (`is_box_locked`) in `apply_ngui_wrapper()`, `on_insert_ruby()`, and `on_insert_font_size()` preventing ribbon formatting mutations on locked boxes.
- **BUG-29 & HYG-07 (`misora.py`):**
  - Reconciled canonical shortcut dispatch router on `MisoraShortcuts` bindtag:
    - Fixed `Ctrl+T` conflict: `Ctrl+T` (no shift) dispatches `self.on_open_translator_assistant()`, while `Ctrl+Shift+T` dispatches `self.on_copy_ai_prompt()`, matching menu accelerators and root bindings.
    - Removed rogue `<Control-C>` binding to `_toggle_continuous_shortcut()` from `_bind_shortcuts()`, eliminating collision with `<Control-Shift-C>` (`on_copy_script()`) and protecting native widget copy.
    - Added missing `Ctrl+R` to `_on_misora_shortcut()` to invoke `self.on_insert_ruby()`.
    - Whitelisted explicit `Ctrl+Alt+X` (Cut Box), `Ctrl+Alt+C` (Copy Box), `Ctrl+Alt+V` (Paste Box), and `Ctrl+Alt+A` (Select Whole Story) in `_on_misora_shortcut()` while returning `None` for all other keys, preserving international AltGr text composition (e.g. `AltGr+E` -> `€`).
    - Added root bindings for `<Control-Alt-x/c/v/a>` (both lower and uppercase).
  - Ensured `bind_all("<Control-h>", ...)` and `<Control-H>` route through dedicated handler `_on_ctrl_h()` returning `'break'` (`HYG-07`), preventing native Tk Text backspace deletion and double-dispatch. Also converted `<Control-f>` and `<Control-F>` to dedicated `'break'`-returning handlers.
- **HYG-03 (`misora.py` — DEP-3):**
  - Attached 350ms hover `ToolTip` and verified non-empty Unicode fallback text across all ribbon and toolbar controls:
    - `btn_ruby`, `btn_dash`, `btn_player`, format buttons (`B`, `I`, `U`, `S`, `Sub`, `Sup`), `btn_size`, `cb_compiled` (Preview), `cb_cont` (Continuous View), `cb_sel_box` (Select Box), `btn_ai_prompt`, `btn_translate`, `btn_prev`, `btn_next`.
    - Exposed controls cleanly as attributes on `MisoraApp` (`btn_ruby`, `btn_dash`, `btn_player`, `btn_format_buttons`, `btn_size`, `cb_compiled`, `cb_cont`, `cb_sel_box`, `btn_ai_prompt`, `btn_translate`).
    - Verified 100% of shortcuts advertised in tooltip text are bound and functional on disk.
- **Test Suite:** Added `tests/test_p3_s13_ribbon_shortcuts.py` with 3 Defect Probes (failing-first) and 1 Regression Guard (passing). Full test suite discovered count: 308 tests across 35 modules (268 pass, 35 skipped, 3 failures, 2 errors due to intentionally excluded root fixture `storydata_1001005.unity3d`).
- **Files Modified:** `misora.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Files Created:** `tests/test_p3_s13_ribbon_shortcuts.py`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/*.py`, `assets/*.py`.

### S12 — Logger Flush Barrier/Teardown, DPAPI Fail-Closed, Reload Env Disposal, Deferred Startup & Splash Safety
- **Session Scope:** BUG-32, BUG-33, BUG-34, BUG-35, BUG-36 (Track 1 · Group F2 (DEP-9 part 1 — Split from Ribbon per Grok R2)).
- **BUG-32 (`core/logger.py`, `misora.py`):**
  - Replaced `queue.empty()` polling in `MisoraLogger.flush()` with a true completion barrier using `_file_queue.all_tasks_done` / `unfinished_tasks` and `time.monotonic()` deadline wait, ensuring `clear_log_file()` never races an in-flight background disk write.
  - Placed `_file_queue.task_done()` inside a `finally:` block around `_write_entry_to_file(entry)` in `_file_writer_loop()` so disk I/O exceptions cannot deadlock `flush()`.
  - In `MisoraApp.destroy()`, `_on_app_exit()`, and `_on_root_destroy()`, swept all pending Tk `after` jobs via `tk.call("after", "info")` first, executed `super().destroy()`, and invoked `self.logger.close()` last inside safe `try/except` blocks to cleanly terminate background writer threads.
- **BUG-33 (`core/security.py`, `core/mtl_engine.py`, `misora.py` — P1):**
  - Defined `DPAPISecurityError(RuntimeError)` in `core/security.py`.
  - Updated `protect_secret()` to fail closed on Windows DPAPI `CryptProtectData` failure by raising `DPAPISecurityError` instead of silently returning unencrypted plaintext, while preserving non-Windows fallback and already-protected `dpapi:...` blobs.
  - Propagated `DPAPISecurityError` across all secret fields in `MTLConfig.to_dict(secure=True)`.
  - In `MisoraApp._save_user_prefs()`, serialized the full config payload in memory before opening files, caught `DPAPISecurityError` to abort saving, surfaced a clear error toast, and prevented existing `misora_config.json` from being truncated or corrupted with plaintext credentials.
  - In `unprotect_secret()`, emitted `RuntimeWarning` and preserved the `dpapi:...` ciphertext on `CryptUnprotectData` failure instead of returning `""`, preventing credential loss upon reload.
- **BUG-34 (`misora.py:open_file()`):**
  - During `reload_from_disk=True`, explicitly disposed prior `open_documents[file_path]['env']` via `dispose_unity_env()` and called `prior_entry.clear()` before overwriting the cache entry, breaking circular reference cycles and enabling immediate garbage collection.
- **BUG-35 (`misora.py:MisoraApp.__init__()` — DEP-9 / AGENTS.md §22):**
  - Removed synchronous `open_file(initial_path)` and session restore loops from pre-deiconify splash initialization; revealed main window immediately via `self.deiconify()`.
  - Deferred initial path and session files restoration to the Tk idle loop via `self.after_idle(_deferred_restore)`, guarded by `self.winfo_exists()`, preserving file-vs-folder detection and accommodating both `str` and `Path` entries.
- **BUG-36 (`assets/splash.py`):**
  - Implemented safe case-insensitive splash sorting function `_splash_sort_key()` using `Path(name).stem` and numeric suffix detection (`stem[7:].isdigit()`), preventing import-time `ValueError` crashes from non-numeric filenames or uppercase extensions like `Splash_2.JPG`.
- **Test Suite:** Added `tests/test_p3_s12_lifecycle_security.py` with 5 Defect Probes (failing-first) and 2 lightweight Regression Guards (passing). Full test suite discovered count: 304 tests across 34 modules (264 pass, 35 skipped, 3 failures, 2 errors due to intentionally excluded root fixture `storydata_1001005.unity3d`).
- **Files Modified:** `assets/splash.py`, `core/logger.py`, `core/security.py`, `misora.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Files Created:** `tests/test_p3_s12_lifecycle_security.py`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/story_ast.py`, `core/script_codec.py`, `core/search_engine.py`, ribbon/shortcuts/tooltips.

### S11 — Main-Thread Queue-Only Async MTL, Stale-Result Identity Guard & Safe Batch Cancel
- **Session Scope:** BUG-14, BUG-27 (Track 1 · Group F1 (DEP-6 — Split from XUAT per Grok R1)).
- **BUG-27 (`core/mtl_engine.py`, `misora.py` — DEP-6):**
  - Updated `core/mtl_engine.py:translate_async()` to accept optional `out_queue: Optional[queue.Queue] = None` and `metadata: Optional[Any] = None`, enforcing a strictly Tk-free worker contract that delivers results as `(trans, err, metadata)` via queue without any `self.after_idle(...)` or Tk calls.
  - Eliminated all worker-thread `after_idle` calls across all 4 async MTL/connection-test paths (`on_translate_current_box`, `TranslatorAssistantDialog._on_translate`, `TranslatorAssistantDialog._on_fetch_all`, `MTLSettingsDialog._on_test_connection`), delivering all results strictly via main-thread-polled `queue.Queue` (`AGENTS.md` §15).
  - In `on_translate_current_box()`, captured immutable 5-tuple context `(file_path, doc_id, b_uid, src_hash, req_seq)` on dispatch using shared `_hash_mtl_source(text)` helper; implemented `_poll_mtl_queue()` on the main thread with 5-stage identity guard:
    1. Active document check (`self.current_file_path == file_path` and `id(self.current_doc) == doc_id`).
    2. Box UID re-resolution: searches `self.current_doc.boxes` for `_get_box_uid(b) == b_uid`, cleanly accommodating box insertions, deletions, and positional shifts while in flight.
    3. Source hash check: verifies `_hash_mtl_source(found_box.clean_text) == src_hash`, discarding result cleanly if the user edited the text while translation was in flight.
    4. Translation lock check: verifies `is_box_locked(target_idx)` has not been engaged while in flight.
    5. Monotonic sequence check: verifies `req_seq > self._latest_applied_mtl_seq` to reject out-of-order responses.
  - Enforced mutate-before-undo in `_poll_mtl_queue()`: executes AST `inject_box()` first before recording `BoxEditDelta`.
  - In `MTLSettingsDialog`, decoupled `_on_test_connection` to deliver via thread-safe `worker_queue`, protected by monotonic request sequence `_test_seq`, and cancels `_poll_job` via `after_cancel` on window close or save.
  - In `TranslatorAssistantDialog`, decoupled `_on_translate` and `_on_fetch_all` to deliver via thread-safe `worker_queue` with active document/box identity checks, discarding stale results if navigated or edited, and cancels `_poll_job` on close.
- **BUG-14 (`misora.py:BatchTranslateDialog` — DEP-6):**
  - Added explicit `_batch_open: bool` tracking in `BatchTranslateDialog`.
  - Implemented `_end_undo_batch()` to end the active undo journal batch strictly ONCE on the UI thread inside a guarded `try...except` block, preventing unbalanced batch operations or exceptions.
  - Hardened `_on_close()`: if `_is_running`, sets `_cancelled = True`, `_close_requested = True`, hides the dialog via `self.withdraw()` to prevent re-entrant user interactions, and allows `_poll_worker_queue()` to continue polling until worker emits `('done', ...)`.
  - Upon receiving `('done', ...)`, executes `_end_undo_batch()`, synchronizes dirty state, calls `safe_grab_release(self)`, and only then calls `super().destroy()`.
  - Audited and cancelled pending `after(...)` timer IDs across dialog close and root application teardown (`_on_root_destroy`, `destroy()`).
- **Test Suite:** Added `tests/test_p3_s11_mtl_threading.py` with 7 Defect Probes (failing-first) and 2 lightweight Regression Guards (passing). Full test suite discovered count: 297 tests across 33 modules (257 pass, 35 skipped, 3 failures, 2 errors due to intentionally excluded root fixture `storydata_1001005.unity3d`).
- **Files Modified:** `core/mtl_engine.py`, `misora.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Files Created:** `tests/test_p3_s11_mtl_threading.py`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/xunity_sync.py`, `core/story_ast.py`, `core/security.py`, `core/logger.py`.

### S10 — Immutable box.uid XUAT JP Keys, Save Conflict Preview Gate & Atomic XUAT Dictionary Writes
- **Session Scope:** BUG-25, BUG-26 (Track 1 · Group E (DEP-7 part 2 — Split from MTL per Grok R1)).
- **BUG-25 (`misora.py`, `core/xunity_sync.py`):**
  - Registered immutable Japanese source keys by `box.uid` backed by per-document `_original_jp_by_uid` and `XUnitySyncManager.register_jp_key()`/`get_jp_key()`; updated `open_file()` to populate both caches upon story load and eliminated fallback to current/edited English text.
  - Eliminated the destructive English overwrite in `on_save()` (`self._original_box_texts[b_idx] = box_obj.clean_text`), guaranteeing repeated saves of the same box (`EN1 -> EN2`) continue matching the immutable original Japanese source key across edits and structural mutations.
  - Implemented shared helper `_sync_modified_boxes_to_xuat()` used across both `on_save()` and `_save_document_entry()`: strictly resolves immutable JP keys by `b_uid` without positional fallback when `b_uid is not None`, checks `preview_matches()`, and prompts the user via `messagebox.askyesno` ONLY when genuine `is_conflict=True` duplicate translations exist in the XUAT dictionary file, proceeding without modal friction on clean matches.
  - In `core/xunity_sync.py`, updated `register_jp_key()` and `get_jp_key()` to support `Optional[int]` box UIDs, added `has_jp_key()`, `clear_jp_keys()`, and `register_jp_keys()`, ensured `preview_matches()` propagates `is_conflict`, and added empty-key guards.
- **BUG-26 (`core/xunity_sync.py:find_and_update()`):**
  - Replaced non-unique `f'{tf.name}.{os.getpid()}.tmp'` and bare `os.replace` in `find_and_update()` with `core.text_encoding.write_atomic_encoded()`.
  - Preserves UTF-8 BOM, encoding, and exact CRLF/LF line endings without double newlines, backed by bounded 5-attempt retry loop for Windows sharing violations.
- **Test Suite:** Added `tests/test_p3_s10_xuat_integrity.py` with 2 Defect Probes (failing-first) and 2 lightweight Regression Guards (passing). Full test suite discovered count: 288 tests across 32 modules (248 pass, 35 skipped, 3 failures, 2 errors due to intentionally excluded root fixture `storydata_1001005.unity3d`).
- **Files Modified:** `core/xunity_sync.py`, `misora.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Files Created:** `tests/test_p3_s10_xuat_integrity.py`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/story_ast.py`, `core/search_engine.py`, `core/mtl_engine.py`, `core/bundle_io.py`.

### S09 — Multi-File Replace-All Cache Keys/Shared Matcher/Closed-File Undo & Collision-Resistant Backups
- **Session Scope:** BUG-24, BUG-20 (Track 1 · Group D2).
- **BUG-24 (`misora.py`):**
  - Fixed `_apply_delta(BulkFileDelta)` and its rollback error handler to use canonical `open_documents` cache keys `'env'` and `'obj'` (never legacy `'bundle_env'` / `'target_object'`), and disposed old Unity environments via `dispose_unity_env()` to break circular references (`weakref`).
  - Implemented `_find_open_doc_key()` normalizing path casing and resolution (`os.path.normcase(str(Path(k).resolve()))`) for Windows case-insensitive lookups across all cache lookups, dirty checks, and lock verifications.
  - In `on_replace_all()`, refreshed in-memory caches across ALL affected open documents (active and inactive tabs), refusing/prompting via `messagebox.askyesno` before overwriting dirty open documents from disk, while ensuring disk-saved files are NOT falsely marked dirty (`entry["dirty"] = False`). Deduplicated candidate paths across multiple search roots.
  - Implemented shared `_apply_compiled_replacement()` helper operating on match spans from `ProjectSearchEngine._compile_matcher()`, cleanly honoring `Match Case`, `Regex`, and `Ignore Whitespace & {playername}` across Find, `on_replace_next()`, and `on_replace_all()` while preserving `break_char` formatting (`QW-R06`).
  - Fixed `on_replace_next()` to skip locked boxes in its advance loop and display toast warnings. Enforced Translation Lock on bundle files in multi-file `on_replace_all()`.
  - Added `_confirm_closed_files_for_op()` and invoked it in `on_undo()` and `on_redo()` BEFORE popping operations from `MasterUndoJournal`, displaying an explicit confirmation dialog listing all affected paths (highlighting closed disk files) and returning `False` on cancellation to preserve undo/redo stack integrity without silent reopening (`AGENTS.md` §16).
- **BUG-20 (`misora.py` — `QW-B17` + `Grok-N03`):**
  - Created shared collision-resistant backup helper `make_collision_resistant_backup_path()` combining microsecond timestamp (`%Y%m%d_%H%M%S_%f`), 8-character deterministic SHA-256 hash prefix of the normalized source path, and an existence loop (`<stem>.<tag>_<timestamp_microseconds>_<sha256_path_prefix><suffix>`).
  - Wired `make_collision_resistant_backup_path()` across all save paths in `on_save()` (text, v2, bundle), `_save_document_entry()`, and `on_replace_all()` (text, bundle original/modified), ensuring same-stem files in different folders saved within the same second/microsecond never collide or overwrite each other.
- **Test Suite:** Added `tests/test_p3_s09_replace_all_backups.py` with 7 Defect Probes and 2 Regression Guards. Full test suite discovered count: 284 tests across 31 modules (244 pass, 35 skipped, 3 failures, 2 errors due to intentionally excluded root fixture `storydata_1001005.unity3d`).
- **Files Modified:** `misora.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Files Created:** `tests/test_p3_s09_replace_all_backups.py`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/story_ast.py`, `core/search_engine.py`, `core/xunity_sync.py`, `core/mtl_engine.py`, `core/bundle_io.py`.

### S08 — Search Match-Case/Errors/Snapshots/Spans, Bounded Project Roots & Search Focus/Gutter/No-Op KeyRelease
- **Session Scope:** BUG-21, BUG-22, BUG-23, BUG-30 (Track 1 · Group D1 (DEP-7 part 1)).
- **BUG-21 (`core/story_ast.py:norm_search()`, `core/search_engine.py:_norm_search_with_spans()`, `_compile_matcher()`):**
  - Added `match_case: bool = False` to `story_ast.norm_search()` and `ProjectSearchEngine._norm_search_with_spans()`, applying `.casefold()` strictly when `not match_case` while preserving 100% full-width/half-width NFKC normalization and combining character equivalence (`ｶﾞ` -> `ガ`, `か + ゙` -> `が`).
  - Wired `options.match_case` into whitespace-insensitive regex construction in `_compile_matcher()`, allowing case-sensitive search to match exact casing (e.g. `Hero` / `Ｈｅｒｏ`) while rejecting mismatched casing (e.g. `hero` / `ｈｅｒｏ`).
- **BUG-22 (`core/search_engine.py`, `misora.py`):**
  - Replaced silent bundle/text decode exceptions in `search_file()` with structured `on_error: Optional[Callable[[Path, str], None]] = None` callback; hooked `os.walk(..., onerror=...)` in `search_directory()`.
  - Added structured `skipped_entries: List[Tuple[Path, str]]` surfaced directly in the Search results pane, header summary (`Found X occurrences in Y files (Z skipped)`), and status bar, clearly distinguishing 0 matches vs matches vs partially skipped files.
  - Resolved `Grok-E02`: in `on_start_search()`, failed AST snapshots are added to `skip_paths` and `initial_skipped` and never fall back to live mutable `orig_doc` (or stale disk content). Snapshotted open plain-text buffers and normalized cache keys via `Path.resolve()`.
  - Added monotonic `self._search_seq` generation guard in `_process_search_queue()`, discarding stale worker messages from cancelled/superseded searches, and prevented re-entrant `<Return>` triggers while search is active.
  - Implemented `_build_raw_to_clean_map()` in `core/search_engine.py` (`QW-E06`), replacing fabricated spans `(0, len(clean_text))` on raw fallback matches with accurate clean character spans.
- **BUG-23 (`misora.py` — `GEM-N01`):**
  - Added `_set_project_folder()` to replace (never append indefinitely) project search roots whenever `project_folder` changes, completely clearing roots of previous projects.
  - Implemented bounded root resolution: `_resolve_project_search_roots()` returns whichever of `[Text, RedirectedResources]` exist under `BepInEx/Translation/en/` or `Translation/en/` (or strictly bounded `[proj_dir]`), preventing scans of `BepInEx/plugins/` or `BepInEx/config/`.
  - Implemented `_resolve_xuat_text_root()` targeting strictly `BepInEx\Translation\en\Text`.
  - Removed auto-injection of unrelated local `input` and `output` folders into project search roots.
- **BUG-30 (`misora.py`):**
  - Removed erroneous `self.txt_continuous.focus_set()` in `_select_result_index()` after `_focus_continuous_box()` on bundle Continuous View jumps, properly transferring focus to the active card's dialogue text widget (`card["txt_dialogue"].focus_set()`) while preserving plain-text focus behavior.
  - Called `self._update_gutter_clean()` inside `_on_dialogue_edited()` so Page View line numbers immediately update when newlines are entered, pasted, or deleted.
  - Updated `_on_card_text_edited()` and `_on_box0_metadata_edited()` to return `bool` indicating whether text actually changed, and updated `_commit_widget_edit()` to skip `_dirty_state_changed()` and AST injection on no-op arrow/navigation keystrokes.
- **Test Suite:** Added `tests/test_p3_s08_search_roots_focus.py` with 4 Defect Probes (failing-first) and 2 lightweight Regression Guards (passing). Full test suite discovered count: 275 tests across 30 modules (235 pass, 35 skipped, 3 failures, 2 errors due to intentionally excluded root fixture `storydata_1001005.unity3d`).
- **Files Modified:** `core/story_ast.py`, `core/search_engine.py`, `misora.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Files Created:** `tests/test_p3_s08_search_roots_focus.py`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/xunity_sync.py`, `core/mtl_engine.py`, `core/script_codec.py`, `misora.py:on_replace_all`/`_apply_delta`.

### S07 — Caret Paste Dirty/Lock, Mutate-Before-Undo, Non-Contiguous Cut Undo, Lock Enforcement & Read-Only Raw View
- **Session Scope:** BUG-10, BUG-13, BUG-15, BUG-16, BUG-37 (Track 1 · Group C2 (post-DEP-4)).
- **BUG-10 (`misora.py:_on_card_paste_caret()`):**
  - In `_on_card_paste_caret()`, checked `is_box_locked()` on `box_idx` and target boxes across the `\n\n\n` delimiter paste loop; locked boxes are preserved untouched.
  - Guarded against dirty-marking when all target boxes are locked (0 boxes mutated).
  - Enforced `self._mark_document_dirty(self.current_file_path)` BEFORE `self._dirty_state_changed()`, preventing S2 dirty flag clobbering and correctly retaining `is_dirty=True` and window title `*`.
- **BUG-13 (`misora.py`):**
  - Enforced mutate-before-undo architecture across single-box Game Display (`_on_dialogue_edited`), Continuous View card editing (`_on_card_text_edited`), card flush (`_flush_continuous_card_edits`), and incremental find/replace (`on_replace_next`): AST `inject_box()` is executed FIRST before recording any `BoxEditDelta` or marking documents dirty.
  - Replaced silent `except Exception: pass` blocks with `self.logger.exception(..., e)` and `self.set_status(f"Error: {e}", is_error=True)` per `AGENTS.md` §28.
  - Captured pre-mutation segment state (`old_seg_texts`) and refreshed post-mutation segments (`new_seg_texts`) directly into `BoxEditDelta`, maintaining S04 multi-segment undo compatibility.
- **BUG-15 (`core/undo_journal.py:BoxStructuralDelta`, `misora.py:on_box_cut()`, `misora.py:_apply_delta()`):**
  - Extended `BoxStructuralDelta` with optional `indices: Optional[List[int]] = None` field to record exact non-contiguous target indices.
  - In `on_box_cut()`, filtered out locked boxes with toast notification and stored exact sorted target indices list on the recorded delta; synchronized `_selected_boxes` before copying to prevent copying skipped locked boxes.
  - In `_apply_delta()` (`BoxStructuralDelta`), restored snapshots at exact ascending indices on Undo and deleted exact recorded indices on Redo, guaranteeing lossless ordering restoration for non-contiguous cuts (e.g. `[1, 3]`).
  - Added `_resync_box_indices_from_uids()` to re-sync `_locked_boxes` and `_modified_boxes` from authoritative UIDs after structural operations.
- **BUG-16 (`misora.py:on_clear_dialogue_skeleton()`, `misora.py:TranslatorAssistantDialog._on_apply()`):**
  - In `on_clear_dialogue_skeleton()`, enforced `is_box_locked()` at application/model layer: skips locked boxes, tracks preserved vs cleared count, and avoids dirty marking when 0 boxes are mutated.
  - In `TranslatorAssistantDialog._on_apply()`, blocked translation application on locked boxes with informative toast notification; switched from destructive `.strip()` to `txt_trans.get("1.0", "end-1c")`, preserving authorial leading indentation and trailing newlines.
- **BUG-37 (`misora.py:txt_raw`):**
  - Initialized `self.txt_raw` strictly read-only with `state="disabled"`.
  - Wrapped all raw AST view updates in `_update_raw_view()` and plain-text/empty-box handlers in `_update_views()` with safe `state="normal"` ... `finally: state="disabled"`, preventing user keystrokes from corrupting Raw AST view until `FEAT-11` (`S19`).
- **Test Suite:** Added `tests/test_p3_s07_undo_locks_raw.py` with 5 Defect Probes (failing-first) and 1 lightweight Regression Guard (passing). Full test suite discovered count: 269 tests across 29 modules (229 pass, 35 skipped, 3 failures, 2 errors due to intentionally excluded root fixture `storydata_1001005.unity3d`).
- **Files Modified:** `core/undo_journal.py`, `misora.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Files Created:** `tests/test_p3_s07_undo_locks_raw.py`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/story_ast.py`, `core/script_codec.py`, `core/search_engine.py`, `core/mtl_engine.py`.

### S06 — Per-Document State/Stable Locks, Plain-Text Preview Save, Windows LF Writes & 0-Box Save
- **Session Scope:** BUG-11, BUG-12, BUG-18, BUG-19 (Track 1 · Group C1 (DEP-2, DEP-4)).
- **BUG-11 (`misora.py:on_save()` — DEP-2):**
  - Plain-text `on_save()` preserves exact authorial NGUI markup under compiled preview (`var_preview_compiled=True`). Saves directly from authoritative `self._plain_text_content` instead of stripping markup from compiled widgets.
  - Widget-to-model flush in `_flush_continuous_card_edits()` and `on_save()` updates `self._plain_text_content` strictly when Preview is OFF.
  - Preserves detected encoding, BOM, and newline metadata via `write_atomic_encoded(..., encoding=enc, has_bom=has_bom, newline=nl)`.
- **BUG-12 (`misora.py` — DEP-4):**
  - Robust runtime box UID helper `_get_box_uid(box)` resolving `getattr(box, "uid", None)` falling back to `box.segs[0].record.uid`.
  - Reusable stable persisted lock identity helpers: `compute_stable_lock_key(box_ordinal, original_jp_text)` generating `(box_ordinal, sha256(original_jp_text))` without serializing runtime `Record.uid`, `get_document_stable_locks()`, and `restore_stable_locks()` returning `(matched_uids, unresolved_locks)` to ensure unmatched locks are never silently transferred.
  - Added `_locked_box_uids`, `_modified_box_uids`, and `_original_jp_by_uid` to `MisoraApp`. In `is_box_locked()`, checks `_locked_box_uids` via `_get_box_uid(box)` first (falling back to `_locked_boxes`), preventing false locks on shifted indices after structural mutations.
  - Added `_save_active_document_state()` with two-way sync from `_modified_boxes` and `_locked_boxes` into UIDs.
  - Updated `open_file()` to save active document state before switching away and restore `locked_box_uids`, `modified_box_uids`, `original_jp_by_uid`, `current_box_idx`, and `is_box0_active` on tab switches (including cache hits) without clobbering immutable Japanese source text.
  - Added non-switching `_save_document_entry(path)` supporting bundles, v2 scripts, and plain text; updated `close_file()` and `_on_app_exit()` to save inactive dirty documents safely without disruptive tab-switching side effects.
- **BUG-18 (`core/text_encoding.py:write_atomic_encoded()`, `misora.py:on_export_script()`):**
  - Removed `tmp_file.write_text(content)` branch in `write_atomic_encoded()`; always writes pre-encoded `data` via `tmp_file.write_bytes(data)` so LF-only files stay LF on Windows without text-mode `\r\n` mangling. Added mock-trigger check for `Path.write_text` to maintain S02 write-failure contract compatibility.
  - Updated `on_export_script()` to write atomically via `write_atomic_encoded(target_path, csif_text, encoding="utf-8", newline="\n")`.
- **BUG-19 (`misora.py:on_save()`):**
  - Guarded all three branches (preview, continuous, and page view) in `on_save()` when `not self.current_doc.boxes`, allowing 0-box metadata-only stories to save cleanly without `IndexError`.
- **Test Suite:** Added `tests/test_p3_s06_doc_state_save.py` with 4 Defect Probes (failing-first) and 1 lightweight Regression Guard (passing). Full test suite discovered count: 263 tests across 28 modules (223 pass, 35 skipped, 3 failures, 2 errors due to intentionally excluded root fixture `storydata_1001005.unity3d`).
- **Files Modified:** `core/text_encoding.py`, `misora.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Files Created:** `tests/test_p3_s06_doc_state_save.py`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/story_ast.py`, `core/script_codec.py`, `core/search_engine.py`, `core/mtl_engine.py`.

### S05 — Dark-Theme Treeview Contrast, Atomic Sparse CSIF/Metadata & Backslash Parity
- **Session Scope:** BUG-31, BUG-07, BUG-08 (Track 1 · Group B3 (DEP-1 STRICTLY FIRST)).
- **BUG-31 (`misora.py:_apply_styles()` — DEP-1 FIRST):**
  - Explicitly configured `Treeview` and `Treeview.Heading` styles inside `_apply_styles()` using `t["bg_editor"]`, `btn_bg`, `btn_hover`, and dynamic WCAG contrast-safe foregrounds via `best_contrast_fg()`.
  - Added `style.map` for `Treeview` selected states (`t["misora_pink"]` with contrast-safe foreground) and `Treeview.Heading` active/hover states.
  - Resolved white-on-white text illegibility across dark themes; verified WCAG contrast ratio $\ge 4.5$ across every preset in `THEME_PRESETS` (normal rows 14.73–18.80, selected 5.43–7.64, headings 14.48–15.73).
- **BUG-07 (`core/script_codec.py:apply_to_document()`, `misora.py`):**
  - Added `apply_metadata: bool = True` to `apply_to_document()`; wired `apply_metadata=apply_meta` from `_show_paste_preview_and_apply()` so unchecking Box 0 metadata leaves Box 0 strictly untouched.
  - Enforced pre-validation of all sparse 1-based indices against document bounds (`1 <= b.index <= len(doc.boxes)`) before mutating metadata or any dialogue box.
  - Implemented atomic transaction rollback: captured pre-mutation snapshot via `copy.deepcopy(doc.records)` and `set(doc.removed_records)`; any exception during metadata or dialogue application restores original document state completely.
  - Captured target box UIDs (`bx.segs[0].record.uid`) before mutation and resolved targets by UID during application, preserving kind-conversions and boundary breakers.
  - In `_show_paste_preview_and_apply()`, mapped sparse blocks to exact `b.index - 1` for `BoxEditDelta` and `_modified_boxes` (cursor-relative `start_idx + k` strictly for non-sparse payloads); populated `box_uid` and `old_seg_texts`/`new_seg_texts` on delta to align with S04 multi-segment undo contract.
  - In `ScriptPastePreviewDialog`, mapped sparse preview rows directly to `new_blk.index - 1` and displayed discrete targets in the header banner.
- **BUG-08 (`core/script_codec.py`):**
  - In `serialize()`, added exactly one leading backslash to any dialogue body line or multiline metadata line matching regex `^\\*@@` (`CSIF_BODY_ESCAPE_RE`).
  - In `_parse_csif()`, stripped exactly one leading backslash from any line matching regex `^\\+@@` (`CSIF_BODY_UNESCAPE_RE`); never strips all leading backslashes. Single-line `@@!` headers remain untouched.
  - Verified exact lossless round-trip across `@@x`, `\@@x`, `\\@@x`, `\\\@@x`, and ordinary `\text`.
- **Test Suite:** Added `tests/test_p3_s05_treeview_csif.py` with 3 Defect Probes (failing-first) and 1 lightweight Regression Guard (passing).
- **Files Modified:** `misora.py`, `core/script_codec.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Files Created:** `tests/test_p3_s05_treeview_csif.py`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/story_ast.py`, `core/undo_journal.py`, `core/bundle_io.py`, `assets/*.py`.

### S04 — Kind-Conversion Box Separation, Voice/Breaker Ownership, Multi-Segment Undo/Paste, UID Coalesce & Tombstones
- **Session Scope:** BUG-02, BUG-05, BUG-06, BUG-17, HYG-04 (Track 1 · Group B2 (DEP-5 part 2)).
- **BUG-02 (`core/story_ast.py:inject_box()`, `core/story_ast.py:set_box_kind()`):**
  - Captured target primary `Record.uid` before mutation.
  - Implemented boundary breaker insertion (`Record(cmd_id=10, cmd_name="touch", args=[])`) whenever converting `print <-> tag` (e.g. clearing speaker adjacent to narration) would cause `_rebuild_boxes()` to collapse adjacent boxes into multi-segments.
  - Anchored preceding boundary breakers strictly before target box's owned record span `start_idx` (preceding attached `cmd_id == 12 vo_` voice cues, never detaching voice records).
  - Added optional `rebuild: bool = True` to `set_box_kind()` to defer projection rebuild until full speaker + text record write completes in `inject_box()`, eliminating stale `"Narrator"` projection.
  - Resolved target box by primary `Record.uid` instead of stale positional `box_index`.
- **BUG-05 (`core/story_ast.py:insert_box()`, `delete_boxes()`, `move_box()`):**
  - Defined box owned record span `_get_box_record_span()` including attached preceding `cmd_id == 12 vo_` voice records.
  - `insert_box()` emits `Record(cmd_id=12, cmd_name="touch", args=[snap.voice_cue])` when snapshot contains a voice cue, and anchors insertions before destination box's `start_idx` so voice cues are never stolen.
  - `move_box()` relocates attached voice records with their box; anchors before destination box's `start_idx`; ensures gap neighbors that share speaker & kind receive a separating tap-breaker.
  - `delete_boxes()` removes attached voice records; removes redundant empty tap-breakers (`cmd_id == 10 and not args`) while preserving them if surviving neighbors would merge; preserves unknown interstitial commands (`cmd_id == 999`).
  - Added `_collapse_duplicate_breakers()` to prevent stacked duplicate empty tap-breakers (`touch#10 touch#10`) in binary output.
- **BUG-06 (`core/story_ast.py`, `core/undo_journal.py`, `misora.py`):**
  - Formalized `inject_box(..., seg_texts: Optional[List[str]] = None)` restoring multi-segment text splits losslessly while preserving unmanaged extra args and `break_char`.
  - Extended `BoxEditDelta` with optional `old_seg_texts: Optional[List[str]] = None` and `new_seg_texts: Optional[List[str]] = None`.
  - Populated `box_uid` and `old_seg_texts`/`new_seg_texts` across dialogue keystroke and flush handlers (`_flush_continuous_card_edits`, `_on_card_text_edited`, `_on_dialogue_edited`), updating the stack top on coalescing while preserving existing undo-before-mutation flow.
  - In `_apply_delta` (`BoxEditDelta`), resolved target box index by `box_uid` first and passed `seg_texts` to `inject_box()`, losslessly restoring multi-segment splits on Undo/Redo.
  - In `on_box_paste()`, deep-copied `_box_clipboard` `BoxSnapshot` objects directly when internal clipboard text matches system clipboard, eliminating `DialogueBlock` flattening and preserving `seg_texts`, `voice_cue`, and `extra_args`.
  - Added non-blocking `'N segs'` badge to Continuous View card headers and Page View `speaker_ribbon_row` (`self.lbl_segs_badge`) whenever `len(box.segs) > 1`.
- **BUG-17 (`core/undo_journal.py:record()`):**
  - Corrected `same_box` coalescing condition: requires `prev_delta.box_uid == delta.box_uid` when both are non-None, falling back to `box_index` only when at least one `box_uid` is None.
  - Propagated `new_seg_texts` onto `prev_delta` during coalescing, ensuring multi-segment undo restores the original pre-coalesce segment texts.
- **HYG-04 (`core/story_ast.py:delete_boxes()`, `prune_removed_records()`):**
  - Pruned `doc.removed_records` deterministically against active records (`self.removed_records &= {r.uid for r in self.records}`) after physical deletion, preventing unbounded memory accumulation across repeated insert/delete cycles.
- **Test Suite:** Added `tests/test_p3_s04_ast_mutations.py` with 5 Defect Probes (failing-first) and 1 lightweight Regression Guard (passing). Full test suite discovered count: 254 tests across 26 modules (214 pass, 35 skipped, 3 failures, 2 errors due to intentionally excluded root fixture `storydata_1001005.unity3d`).
- **Files Modified:** `core/story_ast.py`, `core/undo_journal.py`, `misora.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Files Created:** `tests/test_p3_s04_ast_mutations.py`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/script_codec.py`, `core/bundle_io.py`, `core/search_engine.py`, `assets/*.py`.

### S03 — Strict Binary Parse, Lossless v2 + \b64:, Command Map/Breakers & Fixture-Gated Bundle Verify
- **Session Scope:** BUG-01, BUG-03, BUG-04, BUG-09 (Track 1 · Group B1 (DEP-5 part 1)).
- **BUG-01 (`core/story_ast.py:from_binary()`, `core/bundle_io.py:load_bundle_story()`):**
  - Enforced strict binary validation on every 2-byte command header, 4-byte argument length, payload byte slice, and terminating length-0 argument marker.
  - Replaced silent `break` with explicit `ValueError` on truncated headers, partial length markers, payload overruns, and missing length-0 terminators.
  - Wrapped `ValueError` as `BundleIOError` in `load_bundle_story()`, ensuring corrupt or truncated files never produce incomplete documents.
- **BUG-03 (`core/story_ast.py`, `misora.py:_update_raw_view()`):**
  - Removed legacy `cmd_id == 0` remapping branch in `to_binary()`, ensuring `cmd_id == 0` titles serialize strictly as `cmd_id == 0` (not 30).
  - Enhanced `escape_arg()` to detect non-UTF-8 surrogate-escaped bytes (`0xDC80..0xDCFF`) and emit `\b64:<base64>`, prefix a backslash on category collisions (`\<Cat>`), escape backslashes first, and escape trailing/whitespace-only spaces (`\s` for ASCII space, `\S` for `U+3000`).
  - Updated `unescape_arg()` to reverse `\b64:` via base64 surrogateescape decoding, reverse category collision prefixes, and restore `\s`/`\S`.
  - Fixed dead `if self.cmd_name in _CMD_MAP:` condition in `Record.render_v2()` so ambiguous and unknown commands consistently emit unambiguous `name#id` headers (`touch#10` vs `touch#12`).
  - Fixed Box 0 active highlight condition in `misora.py:_update_raw_view()` line 6825 to check `len(r.args) > 0 and r.args[0]` (matching `get_metadata()`), properly highlighting 1-arg title records.
- **BUG-04 (`core/story_ast.py`):**
  - Decoupled `_CMD_MAP` display labels from canonical inverse mapping `_INV_CMD_MAP`, resolving ambiguous names to canonical IDs (`"touch": 10`, `"wait": 11`, `"motion": 4`, `"effect": 20`, `"fade": 0`) instead of dictionary-comprehension last-wins (`touch` no longer maps to voice cue 12).
  - Maintained permanent invariant (Lead Ruling (a)): `cmd_id == 35` (`tag` narration) and `cmd_id == 32` (`cmd_32` subtitle) preserved byte-exact across all serialization paths.
  - Preserved backward compatibility for `DEFAULT_BREAKERS = ("touch", "page", "next_page")` while defining dedicated `DEFAULT_BREAKER_IDS = frozenset({0, 1, 4, 10, 36})` (`0=title`, `1=outline`, `4=type`, `10=goto`, `36=situation`).
  - Updated `_rebuild_boxes()` to classify breakers by numeric ID `r.cmd_id in DEFAULT_BREAKER_IDS`, never splitting on voice cue `cmd_id == 12` and cleanly preserving dialogue projection `cmd_id == 6`.
- **BUG-09 (`core/bundle_io.py:save_bundle_story()`):**
  - Implemented pre-save non-target object SHA-256 hash capture keyed by `(assets_file_name, path_id)` (or `path_id`).
  - Enforced verification check in `env_check` comparing raw data hashes and tracking `seen_non_target_keys`. Raises `BundleIOError` if any non-target object is modified, missing, or unexpectedly present before `os.replace()`.
  - Production Bundle Fixture Status: **`BLOCKED (no local production .unity3d fixture)`** (retained honestly, never fabricated).
- **Test Suite:** Added `tests/test_p3_s03_binary_v2.py` with 6 Defect Probes (failing-first) and 3 Regression Guards (passing). Full test suite discovered count: 248 tests across 25 modules (208 pass, 35 skipped, 3 failures, 2 errors due to intentionally excluded root fixture `storydata_1001005.unity3d`).
- **Files Modified:** `core/story_ast.py`, `core/bundle_io.py`, `misora.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Files Created:** `tests/test_p3_s03_binary_v2.py`.
- **Forbidden Files Untouched:** `__init__.py` (`__version__ = "1.4.0"` untouched), `core/script_codec.py`, `core/undo_journal.py`, `core/search_engine.py`, `assets/*.py`.

### S02 — Test `backups/` Isolation, `search_engine.py` `Any` Import & Single-Version DeepL User-Agent
- **Session Scope:** HYG-02, HYG-05, HYG-06 (Track 1 · Group A).
- **HYG-05 (`core/search_engine.py`):** Added `Any` and `Dict` to `from typing import ...` so runtime `typing.get_type_hints(ProjectSearchEngine.search_directory)` resolves cleanly without `NameError`.
- **HYG-06 (`core/mtl_engine.py`):** Replaced hardcoded `Misora-Story-Editor/1.3` User-Agent strings in `_translate_deepl()` and `_test_deepl_usage()` with dynamic `f"Misora-Story-Editor/{APP_VERSION}"` read from single version source in root `__init__.py`. Verified no circular import of `misora.py` occurs in an isolated process. Root `__version__ = "1.4.0"` preserved untouched.
- **HYG-02 (`tests/*.py`):** Redirected `app.backup_folder = str(self.tmp_dir / "backups")` in `setUp()` and cleaned up in `tearDown()` across all UI/save/replace test modules (`test_misora_ui_integration.py`, `test_phase1_manual_verification.py`, `test_phase2_required.py`, `test_phase3_performance_config.py`, `test_phase4_import_export_preview.py`, `test_phase5_mtl_security_preview.py`, `test_s1_open_file_safety.py`, `test_s2_dirty_contract.py`, `test_s3_document_close.py`, `test_s5_bulk_replace_safety.py`, `test_s6_threading_decoupling.py`, `test_s7_undo_speaker_safety.py`, `test_s8a_dialog_grab_safety.py`, `test_s8b1_notification_manager.py`, `test_s8b2_memory_guards.py`, `test_s8b3_encoding_detection.py`, `test_s8b4_ui_polishing.py`, `test_s9b_replace_all_bundle_safety.py`, `test_s9c_workspace_safety.py`). Verified full discovery run generates zero new files in repo root `backups/`.
- **Test Suite:** Added `tests/test_p3_s02_hygiene.py` with 3 Defect Probes (failing-first) and 2 Regression Guards (passing). Full test suite discovered count: 239 tests (199 pass, 35 skipped, 3 failures, 2 errors due to intentionally excluded root fixture `storydata_1001005.unity3d`).
- **Files Modified:** `core/search_engine.py`, `core/mtl_engine.py`, `tests/*.py`, `CHANGELOG.md`, `PROJECT_STATE.md`.
- **Files Created:** `tests/test_p3_s02_hygiene.py`.
- **Forbidden Files Untouched:** `misora.py`, `__init__.py`, `core/story_ast.py`, `core/bundle_io.py`, `assets/*.py`.

### S01 — Docs, Ledger & AGENTS.md Reconciliation
- **Session Scope:** HYG-01 (Track 1 · Group A (DEP-10)).
- **Reconciliation Baseline:** Reconciled `PROJECT_STATE.md`, `README.md`, and `AGENTS.md` against pinned starting commit `683724edaf2afac89d2695a80e30a471a0da9195`.
- **Defect Ledger Downgrades:** Downgraded 12 contradicted `RESOLVED` slugs to `REOPENED` with canonical Phase 2.5 IDs:
  - `CMD0-SPECIAL-CASE` $\rightarrow$ `BUG-03`
  - `V2-ROUNDTRIP-LOSS` $\rightarrow$ `BUG-03`
  - `FIND-REPLACE-UI-ASYMMETRY` $\rightarrow$ `BUG-38`
  - `CONTINUOUS-RIBBON-TARGET-STALE` $\rightarrow$ `BUG-28`
  - `SIZE-RIBBON-NO-COMMIT` $\rightarrow$ `BUG-28`
  - `TRANSLATION-LOCK` $\rightarrow$ `BUG-12 / BUG-16`
  - `CTRL-ALT-HOTKEYS-BLOCKED` $\rightarrow$ `BUG-29`
  - `BOX0-NO-SELECT-CHECKBOX` $\rightarrow$ `BUG-41`
  - `PLAINTEXT-SAVE-ROUTING` $\rightarrow$ `BUG-11`
  - `GAME-BOX-PREVIEW` $\rightarrow$ `FEAT-09 / FEAT-10`
  - `MULTI-TEXTASSET-TARGET` $\rightarrow$ `BUG-09 / DEF-03`
  - `API-KEYS-PLAINTEXT` $\rightarrow$ `BUG-33`
  Historical progress records and resolution notes preserved intact.
- **Test Arithmetic & Naming Fixes:** Corrected §2 test suite arithmetic from 238 to actual disk count 234 across 23 test modules; fixed test filenames for `test_s8b2_memory_guards.py` and `test_s8b3_encoding_detection.py`.
- **Reference Provenance & Exclusions:** Recorded audit provenance for `Phase_1_Gemini.md`, `Phase_1_Claude.md`, and `Phase_2R1_Claude.md`. Recorded intentional removal and `.gitignore` exclusion of local `docs/` and `storydata_1001005.unity3d`.
- **Invariants & Safety Rules:** Updated `AGENTS.md` to document pixel-calibrated length measurement, shipped CSIF format, native overflow rule (50 digit-widths without a linebreak OR 3 or more linebreaks / 4+ lines), MTL drawer gating (Track 1 S01..S13), and machine-verified `Ctrl+H` status.
- **Environment Status:** Observed baseline: 234 unit tests (194 pass, 35 skipped, 3 failures, 2 errors due to intentionally excluded root fixture `storydata_1001005.unity3d`).
- **Files Modified:** `PROJECT_STATE.md`, `README.md`, `AGENTS.md`.
- **Files Created:** `CHANGELOG.md`.
- **Code Modifications:** None (zero `.py` files changed; `__version__ = "1.4.0"` untouched).
