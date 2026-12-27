# Completed Milestones

**Current baseline:** `v1.5.5` Step 3 (`feat/v155-cat-adv-local-override`) · public release `1.5.0` · 2026-12-27.
**Purpose:** compact record of completed engineering outcomes. Open bugs, feature proposals and pending QA live in separate files.

## DEF-10 — UI modular decomposition

**COMPLETE.** MOD-01 through MOD-13 are merged into `main`. The sequence extracted UI foundations, widgets, dialogs and eight application mixins while preserving the `MisoraApp` host and compatibility seams.

| Milestone | Internal version | Merged PR | Extracted area |
|---|---:|---:|---|
| MOD-01 | 1.4.15.20 | [#5](https://github.com/ImaterialC/Misora-Editor/pull/5) | `ui/geometry.py`, `ui/theme_utils.py` — geometry/DPI and theme/WCAG helpers |
| MOD-02 | 1.4.15.21 | [#6](https://github.com/ImaterialC/Misora-Editor/pull/6) | `ui/widgets.py` — ToolTip, color picker and progress manager |
| MOD-03 | 1.4.15.22 | [#7](https://github.com/ImaterialC/Misora-Editor/pull/7) | `ui/dialogs/common.py` — common dialogs and modal helper |
| MOD-04 | 1.4.15.23 | [#8](https://github.com/ImaterialC/Misora-Editor/pull/8) | `ui/dialogs/mtl.py` — MTL and AI dialogs |
| MOD-05 | 1.4.15.24 | [#9](https://github.com/ImaterialC/Misora-Editor/pull/9) | `ui/dialogs/xuat.py` — XUAT import and cleanup dialogs |
| MOD-06 | 1.4.15.25 | [#10](https://github.com/ImaterialC/Misora-Editor/pull/10) | `ui/mixins/chrome.py` — ChromeMixin and replace-row proxy |
| MOD-07 | 1.4.15.26 | [#11](https://github.com/ImaterialC/Misora-Editor/pull/11) | `ui/mixins/panels.py` — main panels and ribbon presentation |
| MOD-08 | 1.4.15.27 | [#12](https://github.com/ImaterialC/Misora-Editor/pull/12) | `ui/mixins/side_drawer.py` — Side Drawer and NGUI glossary |
| MOD-09 | 1.4.15.28 | [#13](https://github.com/ImaterialC/Misora-Editor/pull/13) | `ui/mixins/speaker_autocomplete.py` — speaker jump/autocomplete |
| MOD-10 | 1.4.15.29 | [#14](https://github.com/ImaterialC/Misora-Editor/pull/14) | `ui/mixins/all_script_view.py` — All Script presentation and pooled cards |
| MOD-11 | 1.4.15.30 | [#15](https://github.com/ImaterialC/Misora-Editor/pull/15) | `ui/mixins/shell_integration.py` — OS/shell integration |
| MOD-12 | 1.4.15.31 | [#16](https://github.com/ImaterialC/Misora-Editor/pull/16) | `ui/mixins/mtl_drawer.py` — docked MTL Drawer presentation/queue polling |
| MOD-13 | 1.4.15.32 | [#17](https://github.com/ImaterialC/Misora-Editor/pull/17) | `ui/mixins/search_replace.py` — Search/Find-Replace presentation, worker and navigation |

### MOD-13 verification snapshot

Windows 11 / Python 3.12.10 targeted verification recorded: **196/196 PASS** across 30 suites, 0 skip / 0 fail / 0 error. Test discovery reported 713 cases. This is a targeted gate, not a claim that a single full-suite run passed all 713 tests. See [PR #17](https://github.com/ImaterialC/Misora-Editor/pull/17) and the current [Project State](../../PROJECT_STATE.md).

## Package A UI/UX slices (PA-01..PA-05b) & Issue #46 (DEC-26)

All seven sequential Package A UI/UX slices (`PA-01`, `PA-02a`, `PA-02b`, `PA-03`, `PA-04`, `PA-05a`, and `PA-05b`) plus **Issue #46** (`MeCab Render-Only Furigana & Dual-Backend Tokenizer` + `DEC-26`) are merged into `main`. Track 2 graduates PA-04 after the 2026-12-25 live-client sign-off and delivers WISH-08, WISH-01, and WISH-07. Completion through Issue #46 does not authorize `PA-05b2`, `PA-05c`, `PA-06`, or `Q-18`; Feature Freeze remains active. See [FEATURES.md](FEATURES.md) for later slice authorizations.

| Slice | Merged PR / commit | Completed scope |
|---|---|---|
| PA-01 | [PR #30](https://github.com/ImaterialC/Misora-Editor/pull/30) · `7381d12df0daa25cc6d9737675600c3921a655bb` | Six-item menu, four-row editor, adaptive ribbon and snap rails, Select Box fallback, and responsive layout helpers in `ui/pa01_layout.py`. |
| PA-02a | [PR #32](https://github.com/ImaterialC/Misora-Editor/pull/32) · `6cb8cd38f1afafae237a0e64bdd58af804d01349` | Tier-1 in-memory Raw Text snapshot (`core/raw_text_snapshot.py`), render-only MeCab transform hook, `core/boot_guard.py` / windowless `pyw -3.12` launch and `misora_console.bat`, four-tab Bottom Dock (`ui/mixins/bottom_dock.py`) and Debug Console (`ui/dialogs/debug_console.py`), undoable restore. |
| PA-02b | [PR #33](https://github.com/ImaterialC/Misora-Editor/pull/33) · `39cb2bbe1275cc198f7200b423af23127ced5e2c` | Adaptive Dual View (`ui/dual_view.py`), centralized Options & Settings (`ui/dialogs/options_modal.py`), Right-Drawer Customize retirement with a thin legacy redirect shim through PA-03, ToolTip teardown, and the P0 `_widget_owners` stale-flush/data-safety fix. Issue #31 closed as completed (closure comment #7514478350). |
| PA-03 | [PR #36](https://github.com/ImaterialC/Misora-Editor/pull/36) · `f20d33c990336e48aa94e98847d5c0705aa8f997` | Translation-focused Right Drawer (`MTL \| AI Prompt \| NGUI Glossary`, default `"mtl"`), pure-Python 6-slot AI Prompt preset store & fail-closed Quick Launch URL validator (`core/ai_prompt_presets.py`), docked `AIPromptPanel` (`ui/ai_prompt_panel.py`) with local shortcut isolation and 10 additive brand icons under `assets/icons/pa03/{light,dark}/`, 5th `OptionsSettingsModal` category (`AI Quick Launch`), and complete retirement of PA-02b's temporary `"customize"` redirect shim. Issue #35 closed as completed (closure comment #7539533133). |
| PA-04 | [PR #39](https://github.com/ImaterialC/Misora-Editor/pull/39) · `a689827e1d9c7740590b6d412b057cebff86ac95`; Track 2 merge `5d6df2ad` | [PROJECT-LEAD-GO · Issue #38 comment 7556953059](https://github.com/ImaterialC/Misora-Editor/issues/38#issuecomment-7556953059) · T-09, WISH-08, WISH-01, WISH-07. Source-anchored insertion/deletion, non-blocking hazard toast, atomic Undo/Redo, and SHA-256 save/reopen registry; empirical five-tier rulers and Smart Auto Word Wrap. Graduated after 2026-12-25 live *Princess Connect! Re:Dive* sign-off in [MANUAL_QA.md](MANUAL_QA.md). |
| PA-05a | [PR #42](https://github.com/ImaterialC/Misora-Editor/pull/42) · `1906937d9fbb27721909978ad33e648f8e9b59ce` (N-4 sync `cef77f22`) | [PROJECT-LEAD-GO · Issue #40 comment 7582739626](https://github.com/ImaterialC/Misora-Editor/issues/40#issuecomment-7582739626) · completion record [#7709850692](https://github.com/ImaterialC/Misora-Editor/issues/40#issuecomment-7709850692). Read-only 3-category `XUAT Cache` provenance (`Active Game`, managed `BackUp Translation` `JP=EN` text exports only, and `XUAT Cleanup Archive` `.xuat.old` block/header parser) in `core/xuat_index.py` & `core/mtl_engine.py` (preserving `resolve_xuat_text_roots()` and `DEC-19` `_clearable_xuat_sets()`), UI presentation and bounded fail-closed conflict `Review` in `ui/xuat_cache.py` (3-color WCAG AA pill, digest-verified read-only viewer, `DEC-03` dual 350 ms tooltips, `OptionsSettingsModal` `category="mtl"` `XUAT Cache Source` toggles), fail-closed review & external-result provenance binding across MTL Drawer / All Script / F8 / legacy MTL dialogs (`ui/mixins/mtl_drawer.py`, `ui/dialogs/mtl.py`, `ui/dialogs/options_modal.py`, `ui/dialogs/xuat.py`, `misora.py`), specification-only [Tier-2 backup contract](../specs/TIER2_BACKUP_CONTRACT.md) (with `misora.pristine` manifest lifecycle, `asset.path_id`, `raw_break` mapping, 3 test-verified golden SHA-256 vectors, crash table, and `BoxSnapshotReplaceDelta` via `_apply_delta`), and hardening rounds `PA-05a-R1..R3` (5-state `CacheState`, per-category `ScanHealth`, open-handle `GetFinalPathNameByHandleW`/`ChangeTime` containment, Fetch All cancellation recovery, and F8 pre-toggle `_mtl_min_request_seq` floor). Issue #40 remains open for parked/unauthorized `PA-05b` and `PA-05c`; native Windows 125% DPI / NTFS symlink caveats tracked in [MANUAL_QA.md](MANUAL_QA.md). |
| PA-05b | [PR #44](https://github.com/ImaterialC/Misora-Editor/pull/44) · `80082ecdba5e6a6179df75de83e139fe6e451ae5` (N-4 sync `56816077`) | [PROJECT-LEAD-GO · Issue #40 comments #7710610334 / #7712053472 / #7718916477 / #7725923694](https://github.com/ImaterialC/Misora-Editor/issues/40#issuecomment-7710610334) · completion record [#7754956444](https://github.com/ImaterialC/Misora-Editor/issues/40#issuecomment-7754956444). Static built-in offline translator plugin registry (`core/mtl_plugins/`: `__init__.py`, `http_transport.py`, `sugoi_plugin.py`, `custom_http_plugin.py`, `atlas_supervisor.py`, `atlas_worker.py`, `atlas_plugin.py`) with app-owned `OfflinePluginRuntime` live S1 consent & canonical identity binding, fail-closed `MTLConfig.from_dict()` / `MTLEngine` routing (zero silent Google fallback), load-only `localhost -> 127.0.0.1` migration, dedicated `DEC-25` S8 loopback-only HTTP transport (`ProxyHandler({})`, zero redirects, wall-clock deadline, 1 MiB cap) for `Local / Sugoi` & frozen `Custom Offline HTTP` JSON adapter (session-only non-Windows tokens, fail-closed DPAPI), persistent supervised MIT stdlib-only 32-bit Python `ATLAS V14` bridge (`-I -B -u`, `SystemRoot`-only env, PE32 x86 CUI + reparse checks, native Win32 `CreateProcessW` + `STARTUPINFOEXW` `HANDLE_LIST`/`JOB_LIST` + `IsProcessInJob`, FD 1→FD 2 isolation, 128 KiB framed NDJSON, bounded scrubbed stderr, Tier-1/Tier-2 cancel, guarded 300s idle timer, `\n`/`__M_<n>__`/CP932 Wave Dash compat & strict unmappable rejection, zero proprietary DLLs committed), 125% DPI-safe scrollable `OptionsSettingsModal` (`category="mtl"`, 5 categories preserved) & transactional `MTLSettingsDialog` with selective `xuat_cache.invalidate_engines()`, [DEC-25](DECISIONS.md#dec-25) (+ explicit non-sandbox disclosure), and `PA-05b-R1` cross-audit hardening. Hosted CI Run [#49686154609](https://github.com/ImaterialC/Misora-Editor/actions/runs/49686154609) (35 suites) & local Windows 11 QA (`326 PASS / 1 platform-only SKIP`, live `ATLAS V14.0L10` 7/7 PASS, Light/Dark 125% Tk screenshots & walkthrough) archived at `ImaterialC/Misora-Reference@d44e110c`; Issue #40 remains open for parked/unauthorized `PA-05b2` and `PA-05c`. |
| Issue #46 (MeCab / `DEC-26`) | [PR #47](https://github.com/ImaterialC/Misora-Editor/pull/47) · `041bf23f7dfcfa8a2cfc3bc74b1a4d11934929d1` (N-4 sync `9a1b1e66`) | [PROJECT-LEAD-GO · Issue #46 comment #7762801798](https://github.com/ImaterialC/Misora-Editor/issues/46#issuecomment-7762801798) · Issue #46 closed at [#7783328979](https://github.com/ImaterialC/Misora-Editor/issues/46#issuecomment-7783328979). Clean-room MIT render-only Japanese furigana & dual-backend tokenizer (`core/mecab/`: `__init__.py`, `config.py`, `formatter.py`, `supervisor.py`, `python_backend.py`, `runtime.py`) plus true above-kanji ruby renderer (`ui/ruby_layout.py`, `ui/ruby_view.py`) wired into `Dialogue + Dual` (`ui/dual_view.py`), Bottom Dock `Raw Text` (`ui/mixins/bottom_dock.py`), Inline Parentheses in `All Script + Dual` (preserving `all_script_view.py` 55 callables), `core/raw_text_snapshot.py`, and scrollable `Options -> MTL & XUAT Settings -> MeCab Furigana` (`ui/dialogs/options_modal.py`, 5 categories preserved) under [DEC-26](DECISIONS.md#dec-26) (S1 canonical non-resolving `exe\|dic` live consent, S2 pre-normalization non-reparse + x86/x64 PE CUI / adjacent DLL checks + `-D` dictionary/charset probe accepting exit `0`/`1`, S3 native Win32 Job Object persistent worker with queued-only Tier-1 cancel & guarded `120 s` idle timer, explicit non-sandbox disclosure, zero binaries/dictionaries committed), including `Issue46-R1` & `Issue46-R2` cross-audit hardening. Hosted CI Run [#49879383086](https://github.com/ImaterialC/Misora-Editor/actions/runs/49879383086) (36 suites / 370 tests: Windows `369 PASS / 1 SKIP`, Ubuntu `364 PASS / 6 SKIP`) & live Windows 11 QA (`ImaterialC/Misora-Reference@ea09d458`: real `mecab.exe` explicit & blank `dic_dir` `0.3–0.4 ms` warm, real `fugashi` inflected/OOV checks, `9/9` teardown weakref `PASS`, `0` orphan processes, 8 Light/Dark `PrintWindow` PNGs at native 96 DPI with Tk scaling `~1.25`; native 125% Windows OS DPI visual QA tracked in [MANUAL_QA.md](MANUAL_QA.md)). |

### PA-04 toolbar discoverability follow-up (`8498131`)

Implemented on `fix/toolbar-insert-box-pa04-tooltips` under the approved plan at `ImaterialC/A@e45c84bf`. Row 3 `Insert` routes to continuation insertion; `Edit -> Paste Dialogue Box(es)...` retains clipboard routing and state; `sync_box_actions()` controls both independently; disabled Insert text meets the WCAG AA contrast target; the touched toolbar tips use the DEC-03 standard. Legacy button stubs and the 16-callable / 16-variable `ChromeMixin` contract remain intact. T-09 is reconciled; T-19 remains a separate proposal. Windows Python 3.12 verification: 130 focused tests (11 fixture-dependent skips) and the CI Step D suite (437 tests, 2 skips) passed; generated symbol index `--check` passed. The 2026-12-25 live-client sign-off and PA-04 graduation are recorded above and in [MANUAL_QA.md](MANUAL_QA.md).

### Package A & Issue #46 hosted CI verification
GitHub Actions run [#49879383086](https://github.com/ImaterialC/Misora-Editor/actions/runs/49879383086) (PR #47 exact audited HEAD `393ef04c`): `ci-headless.yml` ran **36 headless suites / 370 tests** (`windows-latest`: **369 PASS / 1 platform-only SKIP**, including real Windows Job Object grandchild kill & `wait_exit` tests `PASS`; `ubuntu-latest`: **364 PASS / 6 platform-only SKIP**). Both `ubuntu-latest` and `windows-latest` (Python 3.12) passed Steps A–E; N-4 symbol-index parity was `CHECK PASS`; pre-/post-run hygiene found `0 .pyc` files (Publish AI Code Slices PR mirror run `#49879383966` also passed). After PR #47 squash-merge `041bf23f`, post-merge N-4 sync `9a1b1e66` updated `docs/architecture/MISORA_SYMBOL_INDEX.md` (`ai-slices` mirror published at `068ce9c5`).

## Post-modularization stabilization bugfixes (`BUGFIX-W1A..W3B`, `1.4.15.33..1.4.15.38`)

| Wave | Internal version | Merged PR | Scope & verification |
|---|---:|---:|---|
| `BUGFIX-W1A` | 1.4.15.33 | [#19](https://github.com/ImaterialC/Misora-Editor/pull/19) | `CON-05` (CP932/UTF-16 XUAT cleanup), `CON-06` (Undo save/redo boundary); `CON-04` withdrawn by design per `STAB-W1-03` (`130/130 PASS`, 19 Windows suites) |
| `BUGFIX-W1B` | 1.4.15.34 | [#20](https://github.com/ImaterialC/Misora-Editor/pull/20) | `CON-01..03`, `CON-10` (Replace All/Next, atomic Undo/Redo rollback, canonical save & UID tracking; `177/177 PASS`, 29 Windows suites) |
| `BUGFIX-W2A` | 1.4.15.35 | [#23](https://github.com/ImaterialC/Misora-Editor/pull/23) | `CON-07`, `CON-09`, `CON-11`, `CON-12` (Search snapshots, queue poll/cancel durability, result jump guards, scope/matcher parity; `92/92 PASS`, 12 Windows suites) |
| `BUGFIX-W2B` | 1.4.15.36 | [#22](https://github.com/ImaterialC/Misora-Editor/pull/22) | `CON-08`, `CON-13` (All Script MTL scratchpad preservation, non-XUAT cache bypass, LLM null content, batch cancel & worker error handling; `76/76 PASS`, 11 Windows suites) |
| `BUGFIX-W3A` | 1.4.15.37 | [#21](https://github.com/ImaterialC/Misora-Editor/pull/21) | `CON-14`, `CON-16`, `CON-17`, `CON-19` (ShellIntegration paths/clipboard/dirty/platform/DnD guards, Customize custom font, Hide-Find/Autocomplete focus, indented CSIF headers; `142/142 PASS`, 20 Windows suites) |
| `BUGFIX-W3B` | 1.4.15.38 | [#27](https://github.com/ImaterialC/Misora-Editor/pull/27) | Closed Draft PR #24; `AUDIT-002` (fail-closed non-loopback HTTP LLM API key guard), `AUDIT-003/004` (XUAT cleanup SHA-256 bound read & ownership-aware rollback), `AUDIT-007` (batched `refresh_ui=False` startup restore); `AUDIT-001` retained per `DEC-18`; `AUDIT-005/006/008` deferred (`244/244 PASS`, 34 Windows suites; `773` discovered) |

## CI / tooling (`TD-04`)

- **PR [#26](https://github.com/ImaterialC/Misora-Editor/pull/26)** (merged `b5425ed2`, docs/CI-only): added `.github/workflows/ci-headless.yml` (cross-platform `ubuntu-latest` + `windows-latest`, Python `3.12`, stdlib-only) and LF-canonical `tools/generate_symbol_index.py` N-4 parity; extended in PR [#27](https://github.com/ImaterialC/Misora-Editor/pull/27) to 27 headless suites (`186/186 PASS` per OS).

### 1.4.15.38 verification snapshot

- **Windows 11 / Python 3.12.10 targeted gate (`34` suites):** **`244/244 PASS`** (`0 SKIP / 0 FAIL / 0 ERROR`).
- **Hosted GitHub Actions CI (`27` headless suites, `ubuntu-latest` + `windows-latest`, Python `3.12`):** **`186/186 PASS`** per OS.
- **Discovery & symbol index:** `773` discovered cases (not a full-suite pass claim); `N-4 CHECK PASS`.

## Earlier stabilization waves

| Wave | Status | Outcome |
|---|---|---|
| STAB-W0 | COMPLETE | Test hygiene, Tk teardown/resource lifecycle and timer/worker lifecycle fixes |
| STAB-W1 | COMPLETE | Replace/undo safety, AST identity, bundle fingerprints, XUAT encoding/sync, persistence and lifecycle hardening |
| STAB-W2 | PARTIAL | T-03, T-08a and T-15 closed after verification; T-08b remains active with M-1/M-2 not passed. T-16 remains report-only / needs reproduction. |

## Version map

- Latest public release: **`1.5.0`** (`DEC-30`, superseding historical `DEC-01A` hold; prior public release `1.4.15`).
- Internal stabilization (historical): **1.4.15.1 through 1.4.15.19** for STAB-W0..W2, **1.4.15.20 through 1.4.15.32** for MOD-01..MOD-13, and **1.4.15.33 through 1.4.15.38** for BUGFIX-W1A..W3B. These are project-internal increments, not public releases or SemVer patch releases.
- Next queued roadmap target: **`v1.5.4+`** (Misora Auto Story CLI). Docs-only and N-4 commits never increment `__version__` (`DEC-31`).

Historical issue and release detail is in [CHANGELOG.md](../../CHANGELOG.md) and [HISTORY_INDEX.md](../archive/HISTORY_INDEX.md). Load only the one relevant section.

## Post-PR #47 milestones

All entries below are merged on `main`. Historical v3 and batch entries have been superseded as described by DEC-27 and DEC-29. Public release `1.5.0` is authorized by `DEC-30` (pending final Release Cut verification gate below).

| Slice | Merge | Completed scope |
|---|---|---|
| MTL-RUNTIME-01 | [PR #52](https://github.com/ImaterialC/Misora-Editor/pull/52) | XUAT diagnostics, per-engine refresh isolation, offline readiness and Search highlight lifecycle. |
| MTL-UX-01 / DEC-28 | [PR #54](https://github.com/ImaterialC/Misora-Editor/pull/54) | Regular-file decode skips become partial scans; Sugoi/YOJET wire compatibility, safe ATLAS auto-detect and unified MTL settings. |
| GLOSS-01 / DEC-27 | [PR #50](https://github.com/ImaterialC/Misora-Editor/pull/50) | Optional v3 Desktop glossary integration. Superseded by native v4 Desktop in PR #70. |
| GLOSS-02 | [PR #56](https://github.com/ImaterialC/Misora-Editor/pull/56) | Dynamic glossary-driven prompts and zero-Tk story bridge. Historical v3 path retired in PR #70. |
| STORY-BATCH-01 / DEC-29 | [PR #57](https://github.com/ImaterialC/Misora-Editor/pull/57) | Headless extract/export/verify/rebuild CLI and API. Package retired by PR #69. |
| Story workflow inventory | [PR #58](https://github.com/ImaterialC/Misora-Editor/pull/58) | Read-only inventory CLI and Windows launcher. |
| Story workflow local | [PR #59](https://github.com/ImaterialC/Misora-Editor/pull/59) | Local send/install with episode context and pre-unmasking unchanged-dialogue gate. |
| Story workflow transports | [PR #60](https://github.com/ImaterialC/Misora-Editor/pull/60) | ZIP and Git-backed Web routes with bounded input and safe publication. |
| Story workflow desktop | [PR #61](https://github.com/ImaterialC/Misora-Editor/pull/61) | Tools dialog and structured API. Desktop dialog retired by PR #64. |
| Story workflow discovery | [PR #62](https://github.com/ImaterialC/Misora-Editor/pull/62) | Recursive RedirectedResources scanning, Auto/Misora targeting and zero-friction CLI. |
| CDN research | [PR #63](https://github.com/ImaterialC/Misora-Editor/pull/63) | Published LipSyncOthers and movie subtitle research ledger. |
| Story CLI v2 | [PR #64](https://github.com/ImaterialC/Misora-Editor/pull/64) | Unmasked worker protocol and CLI-only workflow; retired desktop dialog. |
| LIPSYNC-01 | `f77c983c` | LipSyncOthersData core I/O and shared MonoBehaviour TypeTree handling. |
| SUB-01 | [PR #65](https://github.com/ImaterialC/Misora-Editor/pull/65) | SubtitleData model and TypeTree I/O, codecs, undo and search. |
| LIPSYNC-02 | [PR #66](https://github.com/ImaterialC/Misora-Editor/pull/66) | Desktop LipSync editing, save/undo and search fallback. |
| SUB-02 | [PR #67](https://github.com/ImaterialC/Misora-Editor/pull/67) | Dedicated subtitle workspace, multi-format interchange and guarded drag-and-drop import. |
| GLOSS-V4-01 | [PR #68](https://github.com/ImaterialC/Misora-Editor/pull/68) | Shared pure-stdlib native v4 catalogue, read-only units, masking and offline replay. |
| GLOSS-V4-ADV | [PR #69](https://github.com/ImaterialC/Misora-Editor/pull/69) | ADV CLI cutover to v4; retired `core/story_batch/` and superseded DEC-29. |
| GLOSS-V4-DESKTOP | [PR #70](https://github.com/ImaterialC/Misora-Editor/pull/70) | Desktop v4 read-only directory and in-memory sessions; retired v3 and superseded DEC-27. |
| CLI Track 2 | [PR #71](https://github.com/ImaterialC/Misora-Editor/pull/71) | Extended v4 CLI to LipSync and Movie with exact timing and separator preservation and receipt-only undo. |
| Mimi-style Story CLI | [PR #72](https://github.com/ImaterialC/Misora-Editor/pull/72) | Persistent launcher, native path pickers, Collect & Apply / Undo Last Apply, offline dashboard, standalone self-auditing worker and Lore-first voice resolution. |
| v1.5.0 Track 1 | `66a91bfd` · [Full 43 CI check](https://github.com/ImaterialC/A/blob/main/Misora/Reports/2026-12-25_V150_Track1_Full43_CI_Check.md) | `BUG-NEW-01..04`: active-font `54d` calibration, per-file cross-box Undo/Redo (`MAX_HISTORY = 200`), EOF sentinel clamping, and eager Win32 `CF_UNICODETEXT` clipboard (`core/win_clipboard.py`). |
| v1.5.0 Track 2 | `5d6df2ad` · [Verification report](https://github.com/ImaterialC/A/blob/main/Misora/Reports/2026-12-25_V150_Track2_Verification_Report.md) | `WISH-08` (`PA-04` graduation & artificial-box delete), `WISH-01` (five-tier ruler `core/ruler_tiers.py`, `DEC-08`), and `WISH-07` (Smart Auto Word Wrap). |
| v1.5.0 Track 3 | `417c40f0` · [Verification report](https://github.com/ImaterialC/A/blob/main/Misora/Reports/2026-12-25_V150_Track3_Verification_Report.md) | `WISH-02` & `WISH-03`: safe Inject confirmation, single/all-dirty scope planning, and validated `RedirectedResources` destination inject (`T-06`, `T-20`, `T-21`). |
| v1.5.0 Track 4 | `40033c80` · [Verification report](https://github.com/ImaterialC/A/blob/main/Misora/Reports/2026-12-25_V150_Track4_Verification_Retry_Report.md) | `WISH-04..06`: setup wizard, CDN path settings, reviewed bundle import and Opened Files keyboard navigation. Native DPI and Explorer drag-and-drop sign-off remain pending. |
| v1.5.0 Track 5 | `df257c4b` · [Verification report](https://github.com/ImaterialC/A/blob/main/Misora/Reports/2026-12-25_V150_Track5_Verification_Report.md) | `WISH-09` (`T-10` Excel-like All Script range selection & 4-state card palette), `WISH-10` (Windows DWM dark title bar `core/win_chrome.py` & flat `clam` `ttk.Scrollbar`), and `WISH-11` (right-aligned window title version). |
| `v1.5.0` Release Cut | Staged (`DEC-30`) | Promoted `__init__.__version__` to `1.5.0`, converted 5 version-pin tests to dynamic parity, superseded `DEC-01A` with `DEC-30`, and reconciled active release docs. Final verification/merge/tag pending Chores/Test Agent. |
| `v1.5.1` Wave A | `add947e1` | Post-release audit hardening baseline; compact patch increment under `DEC-31`. |
| `v1.5.2` Audit Hardening Wave B | Verification report | Closed AUD-03/04/07/13/14/21/23 with regression coverage for selection, focus, contrast, regex safety, grabs, hit-testing and teardown. |
| `v1.5.3` Step 1 — CAT ADV inspector + calibrated Dialogue ruler | `feat/v153-cat-adv-ruler` · verification report | Read-only ADV command projection (`core/adv_commands.py`, 129 official labels), locked `AdvInspector` Size/Window fields + Details, calibrated `s23-normal` ruler/estimate (`core/ruler_tiers.py`, `ui/dialogue_ruler.py`) under narrow `DEC-08` amendment. Legacy wrap/tier/Preview/All Script/Box 0/inline-size contracts preserved. Steps 2/3, tags and release builds out of scope. |
| `v1.5.4` Step 2 — gated native ADV command editing | `3f556802` · [PR #75](https://github.com/ImaterialC/Misora-Editor/pull/75) | `core/adv_edits.py` pure planner + `DocumentRecordsDelta.native_adv` atomic undo; default-off `adv_command_editing` pref; free-form Size entry (4–100) + Window picker (1–3), shared-range consent, command-only XUAT suppression on save, journal-before-checkpoint rollback. Owner decision (2026-12-27) removed the `QUALIFIED_TRANSITIONS` client-evidence gate; live game OUT OF SCOPE. |
| `v1.5.5` Step 3 — local 1-box ADV overrides | `feat/v155-cat-adv-local-override` | Detached splice proof (`assess_local_adv_override` / `plan_local_adv_override` / `assess_adv_scopes`), `DocumentRecordsDelta.native_adv_override` atomic Undo/Redo, generalized `command_only`, `_adv_saved_effective` checkpoint comparisons, and `This box only` (default) vs `Shared` scope radios in `ui/adv_inspector.py`. Live game OUT OF SCOPE. |

### `v1.5.0` verification snapshot

- **Track 5 baseline (`main@df257c4b`):** Step A passed (232 tracked Python files), Step D passed (43 suites: 461 PASS / 2 SKIP / 0 FAIL / 0 ERROR), Live Windows Tk passed (6 suites: 36/36 PASS), and N-4 `CHECK PASS` at indexed revision `bfa156ff`.
- **`v1.5.0` Release Cut gate:** Step A passed (234 tracked Python files), Rule 22, 4-module runtime parity and Step B passed. Step D passed (43 suites, 461 PASS / 2 SKIP / 0 FAIL / 0 ERROR). Live Windows Tk passed (9 suites, 62 PASS / 0 SKIP / 0 FAIL / 0 ERROR). PRE/POST bytecode count remained 106. N-4 regeneration and parity follow the source commit.
- **Historical note (PR #72 / `95d81e07`):** PR #72 audited head `8a9026c0` passed [headless run #51517941817](https://github.com/ImaterialC/Misora-Editor/actions/runs/51517941817) (43 suites; local 433 PASS / 2 SKIP). Post-squash `main@95d81e07` failed N-4 ([run #51518151549](https://github.com/ImaterialC/Misora-Editor/actions/runs/51518151549)) due to the pre-squash indexed revision; resolved by subsequent non-squash Track 1–5 N-4 regenerations through `df257c4b`.
