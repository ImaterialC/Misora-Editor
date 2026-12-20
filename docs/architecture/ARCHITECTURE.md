# Misora — Architecture & Module Ownership Map

**Baseline:** `main@5681607755a8aae16c0183ee0971f3056148f833` · internal `1.4.15.38`.
**Purpose:** answer "where does this behavior belong?" This is a routing map, not a replacement for reading source. Verify current definitions and callers before editing.

## Runtime composition

- Entry point: `misora.py`. It owns the application host and constructs `MisoraApp`.
- Exactly one `tk.Tk()` root exists: `MisoraApp`. Dialogs are parented `Toplevel` windows. The GUI remains a single Misora process; the narrowly scoped non-Tk 32-bit `ATLAS V14` worker subprocess is governed by [DEC-25](../project/DECISIONS.md#dec-25) (Win32 Job Object lifecycle containment only — **not a security sandbox**).
- Current class declaration in `misora.py` (verbatim MRO order):
  ```python
  class MisoraApp(ChromeMixin, PanelsMixin, BottomDockMixin, SideDrawerMixin, SpeakerAutocompleteMixin, AllScriptViewMixin, ShellIntegrationMixin, MtlDrawerMixin, SearchReplaceMixin, tk.Tk):
      ...
  ```
- Keep this order stable unless a scoped architecture change explicitly updates the MRO and its regression tests. Mixin order affects method resolution.

## Package ownership

| Area | Canonical path | Owns / use for |
|---|---|---|
| Application host | `misora.py` | `MisoraApp`, root lifecycle, app wiring, command routing, remaining document/edit kernels, undo orchestration, save/inject flows, host-owned compatibility symbols, async XUAT snapshot publishing (`_publish_xuat`, `_supersede_xuat_build`, `_xuat_state`, `_xuat_revision`), F8 queue provenance / monotonic sequence gating (`_mtl_min_request_seq`), app-owned `_mtl_plugin_runtime` (`OfflinePluginRuntime`) and `_mtl_provider_rev`, per-request cancellation (`_cancel_mtl_box_requests()`), load-only `_migrate_legacy_localhost_url()` in `_load_user_prefs()`, candidate-aware transactional `_save_user_prefs(..., mtl_config_override=...)`, and deterministic `runtime.shutdown()` in `_teardown_app_resources()` |
| Core engine | `core/` | Story AST and record identity, binary bundle IO, search engine, CSIF codec, workspace persistence, undo journal, XUAT synchronization/index/cleanup, MTL engine & offline plugins, encoding, security, logging, word wrap |
| Canonical Glossary v3 engine (`DEC-27`) | `core/glossary_plugin/` | Pure-Python, standard-library-only glossary configuration, bounded read-only catalogue loading/validation, deterministic masking and verification, sparse CSIF session models, source/XU003 scanning, immutable generation and in-memory session store. Also provides `resolve_story_speaker_evidence()`, `collect_active_cast_briefing()`, and 3-tier dynamic micro-prompt building (`GLOSS-02`). No Tk, host, network, or catalogue-write ownership. |
| Story glossary bridge (`GLOSS-02`) | `core/story_glossary.py` | Zero-Tk, zero-`misora` bridge shared by `misora.py` and `core/story_batch/` CLI. Owns `DurableTargetDescriptor`, `StoryExportPlan`, `build_live_target_snapshots()`, `prepare_story_glossary_export()`, and `stage_glossary_candidates()` (`dec17_flat_first` multi-segment policy preserving `wait`/`chara`/metadata and `XU003` gating). No session store, clipboard, filesystem I/O, or Undo state. |
| Headless story batch CLI (`STORY-BATCH-01`) | `core/story_batch/` (`models.py`, `extract.py`, `workpack.py`, `verify.py`, `rebuild.py`, `cli.py`, `__main__.py`, `__init__.py`) | Zero-Tk, lazy-UnityPy CLI & Python API (`extract`, `export`, `verify`, `rebuild`) over unmodified `core/bundle_io.py` and PR 1's `core/story_glossary.py`. Owns strict `TextAsset` inspection, durable manifests/snapshots (zero `Record.uid`), sparse `--locked-boxes`, Part 1 Box 0 metadata, `review_sha256`-bound soft-flag gating, scratch-copy `DEF-01` reopen verification, and atomic publish (`DEC-29`). |
| Glossary host and presentation (`DEC-27`) | `misora.py`; `ui/ai_prompt_panel.py`; `ui/dialogs/glossary_preview.py`; `ui/dialogs/options_modal.py` | `MisoraApp` owns default-OFF config persistence, copy/paste/save routing, document-lifetime binding, XU003 save guards, atomic staged apply/undo, and teardown. The AI Prompt panel exposes the opt-in actions; the glossary preview dialog owns review/route presentation; Options owns the read-only catalogue path and enable control. |
| XUAT cache provenance | `core/xuat_index.py` | Read-only 3-category XUAT discovery (`Active Game`, managed `BackUp Translation` `JP=EN` text exports only, `XUAT Cleanup Archive` `.xuat.old` header/block parser), `CacheSources` / `CacheSnapshot` / `CacheState` / `ScanHealth`, `lookup_provenance()`, `match_box()`, `ConflictChoices`, stat+SHA reuse, and canonical open-handle containment (`_canonical`, `_verify_open` with Windows `GetFinalPathNameByHandleW` / `FILE_BASIC_INFO.ChangeTime`, `read_indexed_source`) while keeping `resolve_xuat_text_roots()` active-game fence intact |
| MTL engine | `core/mtl_engine.py` | 7-engine `MTL_ENGINES`, `MTLConfig` (`to_dict(secure=True)` Windows DPAPI vs non-Windows session-only bearer token policy, fail-closed `from_dict()`), `MTLEngine` fail-closed `translate()` / `test_connection()` dispatch (zero implicit Google fallback, XUAT completeness & conflict checks, single-pass `TagMasker` + `_MARKER_COLLISION_RE` ATLAS guard, `_call_with_supported_kwargs()` test-double seam, `scrub_secrets` diagnostics), `translate_async()` with `cancel_event` / `plugin_runtime` / `on_cancel`, and `AUDIT-002` LLM endpoint guard |
| Offline MTL plugins (`PA-05b` / `DEC-25`) | `core/mtl_plugins/` | Static built-in offline translator registry (`__init__.py`), loopback-only HTTP transport (`http_transport.py`), `Local / Sugoi` & `Custom Offline HTTP` adapters (`sugoi_plugin.py`, `custom_http_plugin.py`), and persistent supervised 32-bit `ATLAS V14` bridge (`atlas_supervisor.py`, `atlas_worker.py`, `atlas_plugin.py`); see module breakdown below |
| Render-only MeCab tokenizer (`DEC-26`) | `core/mecab/` | `config.py` owns config, trust identity and immutable result models; `formatter.py` owns protected-span splitting, reading extraction and render formatting; `supervisor.py` owns path/PE validation, `-D` probing, and supervised `mecab.exe` worker lifecycle; `python_backend.py` owns optional lock-serialized fugashi/MeCab fallback; `runtime.py` owns consent, backend selection, caching, async work and shutdown. Tokenization is presentation-only and does not mutate document or persistence state. |
| Tier-1 Raw Text snapshot | `core/raw_text_snapshot.py` | Immutable per-open-document Actor/segmented Dialogue snapshot and fail-closed structural remapping (excluding ephemeral `_pa04_continuation` synthetic boxes); in-memory only, never serialized |
| Early boot guard | `core/boot_guard.py` | Pure-stdlib null-stream protection and pre-Tk crash logging for windowless Python launches |
| AI Prompt presets & Quick Launch | `core/ai_prompt_presets.py` | Pure-Python 6-slot preset store (`★ 0` / `1..5`), CRLF-normalized legacy migration, empty-header CSIF composition, and fail-closed Quick Launch URL validation |
| Continuation box (`EXPERIMENTAL`) | `core/continuation_box.py` | Pure-Python PA-04 source-anchored continuation insertion (`insert_continuation_box`), 6-command ADV control-flow hazard scanner (`scan_continuation_hazards`), and ephemeral `_pa04_continuation` predicate (`is_continuation_record`); stdlib + `core.story_ast` only |
| UI foundations | `ui/geometry.py`, `ui/theme_utils.py` | Display/DPI geometry, monitor work areas, theme palettes and WCAG contrast helpers |
| UI widgets | `ui/widgets.py` | ToolTip, color picker, progress-task objects/manager, tooltip factory |
| Common dialogs | `ui/dialogs/common.py` | Shared modal-grab helper, project diff, support, script-paste preview, auto-word-wrap dialogs |
| Continuation warning modal (`EXPERIMENTAL`) | `ui/dialogs/continuation_warning.py` | Synchronous PA-04 hazard confirmation dialog (`ContinuationWarningDialog`, `ask_continuation_box_confirmation`) with WCAG >= 4.5 Light/Dark palettes, safe `Cancel` default, and in-memory session-only skip (never bypasses detected hazards) |
| MTL dialogs | `ui/dialogs/mtl.py` | 125% DPI-safe scrollable `MTLSettingsDialog` (pinned `Apply` / `Save & Close` / Save-gated `Test Connection` footer, `_diff_affected_engines()`, candidate-aware transactional `_commit_save()`, `_cancel_in_flight_test()`, unresolved DPAPI preservation & Apply state refresh, auto-clearing S1 consent on URL/path edits, explicit non-sandbox disclosure, `previous_grab` restore, scoped `<MouseWheel>`), `AIPromptSettingsDialog`, and `TranslatorAssistantDialog` / `BatchTranslateDialog` (`_prepare_sources()` / `_DialogSource` XUAT discovery, fail-closed preview/apply checks, Fetch All cancellation recovery & trusted offline engines, `plugin_runtime` / `cancel_event` / `_mtl_provider_rev` gating, widened comboboxes) |
| XUAT dialogs | `ui/dialogs/xuat.py` | Import-from-XUAT (active-game index reload with `on_superseded` recovery) and XUAT cleanup dialogs plus their isolated cleanup preview scan snapshots (never replacing the host 3-category translation cache) |
| XUAT cache UI & review | `ui/xuat_cache.py` | UI-thread `XUAT Cache` card header (3-category/3-color WCAG AA provenance pill, `[ Open File ]` digest-verified read-only viewer, `[ Config ]`, `[ Refresh ]`, `DEC-03` dual 350 ms tooltips), bounded paginated `Review` modal (`review_matches()`, read-only diagnostic mode on incomplete scans, batch-wide reuse vs per-box overrides), generation-bound `refresh()`, external-result provenance tracking/invalidation (`external_gated`, `external_miss_decision`, `cached_external`, `all_result_valid`, `external_card_valid`, `invalidate_external`), and `PA-05b` selective `invalidate_engines()` preserving untouched engines & manual/user-edited scratchpads via `provider_text` tracking |
| PA-01 layout helpers | `ui/pa01_layout.py` | Pure responsive ribbon/header/footer and snap-panel layout helpers, including `right_rail` wide/narrow visibility symmetry (`sync_right_rail_visibility`) and narrow-only left-dock auto-collapse (`is_pa01_narrow_mode`, `collapse_left_panel_if_narrow`) |
| Ruby layout | `ui/ruby_layout.py` | Pure-Python above-kanji ruby layout, wrapping, hit testing and clean surface/inline selection extraction; no Tk imports |
| Ruby view | `ui/ruby_view.py` | Thin Canvas-based ruby presentation widget; owns drawing and view interaction only |
| Bottom Dock | `ui/mixins/bottom_dock.py` | Four-tab Raw Commands / Raw Text / Quick Edit / Log dock, restore action and dock lifecycle |
| Dual View | `ui/dual_view.py` | Adaptive Dialogue and virtualized All Script source/translation split presentation with per-document resolved snapshot caching (`L-03` lag fix, cleared on `destroy()`); reuses the bounded card pool |
| AI Prompt panel | `ui/ai_prompt_panel.py` | Standalone docked `AIPromptPanel` for the Right Drawer (preset switching, local shortcut isolation, debounced autosave, validated Quick Launch buttons with additive PA-03 icons, and zero-disk-write teardown) |
| Debug Console / Log | `ui/dialogs/debug_console.py` | Single poller and detachable Log views |
| Options & Settings | `ui/dialogs/options_modal.py` | Single five-category settings modal (`Appearance & Customize`, `Paths & Folders`, `MTL & XUAT Settings` — hosting `PA-05a` read-only `XUAT Cache Source` toggles with `_track_trace`/`_track_tooltip` cleanup, `[ Config ]` direct entry on `category="mtl"`, `PA-05b` 125% DPI-safe scrollable canvas `_mtl_scroll_canvas` with scoped `<MouseWheel>`, and explicit drawer-card visibility vs S1 trust separation — `AI Quick Launch`, `Log`); Right-Drawer Customize and PA-02b's temporary `"customize"` redirect shim are completely retired in `PA-03` (Right Drawer is translation-only: `MTL \| AI Prompt \| NGUI Glossary`, default `"mtl"`) |
| UI compatibility seam | `ui/legacy_seam.py` | Call-time lookup of host symbols/callables so extracted modules can preserve old `misora.*` monkey-patch behavior without a module-scope import cycle |
| Assets | `assets/` | Icons (including additive `assets/icons/pa03/{light,dark}/`), splash, preview frames, visual assets |
| Tests | `tests/` | Unit, serialization, lifecycle, UI integration, stabilization and MOD extraction regression suites |
| Dev tools | `tools/` | Read-only tooling; `generate_symbol_index.py` builds/checks the AST navigation index; `generate_pa03_icons.py` generates additive PA-03 brand icons |

### Offline MTL plugins (`core/mtl_plugins/` — `PA-05b` / `DEC-25`)

| Module | Responsibility |
|---|---|
| `core/mtl_plugins/__init__.py` | Static `OFFLINE_ENGINES` registry (`"Local / Sugoi"`, `"Custom Offline HTTP"`, `"ATLAS V14 (32-bit Bridge)"`), lazy fail-closed `get_offline_plugin()`, app-owned `OfflinePluginRuntime` (authoritative live S1 consent & canonical identity verification, `sync_from_config()`, `require_consent()`, `shutdown()`), `canonical_atlas_identity()`, and `scrub_secrets()` |
| `core/mtl_plugins/http_transport.py` | Dedicated `DEC-25` S8 loopback-only HTTP transport separate from `AUDIT-002`: `validate_offline_loopback_url()` (pre-`urlsplit` checks allowing `127.0.0.0/8` and `[::1]` only; rejects whitespace/control chars, `\`, `#`, userinfo `@`, `%` zone IDs, port `0`, DNS including `localhost`/`*.localhost`, `0.0.0.0`) and `post_offline_raw()` (`ProxyHandler({})`, `_RejectRedirectHandler` closing `fp`, shared SSL context, wall-clock deadline with `_set_response_socket_timeout` + `read1`, pre-`open()` `consent_checker`, `RequestCancelledError`, 256 KiB req / 1 MiB resp caps) |
| `core/mtl_plugins/sugoi_plugin.py` | `Local / Sugoi` & LibreTranslate loopback adapter preserving plain-text Sugoi + JSON (`translation`/`result`/`translatedText`) wire formats, raw URL validation without `.strip()`, and rejection of 2xx JSON `error` payloads |
| `core/mtl_plugins/custom_http_plugin.py` | `Custom Offline HTTP` loopback adapter implementing frozen `POST` UTF-8 JSON `{"text","source","target"}` → `{"translation":"..."}`, optional `Authorization: Bearer <token>`, fail-closed refusal of unresolved `dpapi:` ciphertext before I/O, and scrubbed diagnostics on 2xx `error` payloads |
| `core/mtl_plugins/atlas_supervisor.py` | Persistent single-flight `AtlasSupervisor`, `_WorkerHandle`, `RequestCancelledError`, `_AtlasApplicationError`, `DEC-25` S2 path checks (`validate_no_reparse_points()`, `inspect_pe32_x86()` CUI + x86, `validate_atlas_paths()`), native Win32 `_spawn_win32_atlas_worker()` (`CreateProcessW` + `STARTUPINFOEXW` `HANDLE_LIST`/`JOB_LIST` + `IsProcessInJob` before `ResumeThread`, leak-free handle/FD/stream unwind, `SystemRoot`-only env), deadlock-free 128 KiB stdout reader, 16 KiB bounded scrubbed stderr drain, Condition-backed Tier-1 queued vs Tier-2 generation cancel, fail-closed pipe/IO/decode eviction vs warm `_AtlasApplicationError` retention, and generation-guarded 300s idle timer |
| `core/mtl_plugins/atlas_worker.py` | MIT stdlib-only 32-bit Python worker (`-I -B -u`) enforcing `SetErrorMode`, pre-DLL stdout isolation (`FD 1 -> FD 2` + `STD_OUTPUT_HANDLE -> STD_ERROR_HANDLE`), `_AtlasEngineSession` (`AtleCont.dll` `LOAD_WITH_ALTERED_SEARCH_PATH` cdecl lifecycle: `AtlInitEngineData` with dual 30,000-byte buffers, `CreateEngine`, `TranslatePair`, `FreeAtlasData`, `DestroyEngine`, `FreeLibrary`), and bounded versioned NDJSON (`hello`/`translate`/`shutdown`, 64 KiB req / 128 KiB resp) |
| `core/mtl_plugins/atlas_plugin.py` | `ATLAS V14 (32-bit Bridge)` adapter enforcing strict `ja -> en` gating, live S1 consent rechecks, exact leading/trailing whitespace & line-by-line newline preservation, single-pass `TagMasker` `__M_<n>__` integrity (skipping non-translatable spans), CP932 compatibility mapping (`U+301C`/`U+2014`/`U+2212`), and pre-`ctypes` strict CP932 & NUL rejection |

## Extracted UI modules — MOD-01 through MOD-13

| MOD | Module(s) | Responsibility |
|---|---|---|
| 01 | `ui/geometry.py`, `ui/theme_utils.py` | Pure display geometry/DPI and theme/WCAG helpers |
| 02 | `ui/widgets.py` | ToolTip, NGUI color picker, progress task manager |
| 03 | `ui/dialogs/common.py` | Shared dialog helpers and common dialogs |
| 04 | `ui/dialogs/mtl.py` | MTL and AI dialogs (`PA-05a` `_prepare_sources` / `_DialogSource` XUAT discovery, conflict review, Fetch All cancellation recovery, F8 pre-toggle invalidation; `PA-05b` 125% DPI-safe scrollable `MTLSettingsDialog`, transactional `_commit_save`, Save-gated `Test Connection`, DPAPI refresh, and `plugin_runtime` / `cancel_event` / `_mtl_provider_rev` wiring) |
| 05 | `ui/dialogs/xuat.py` | XUAT import and cleanup dialogs |
| 06 | `ui/mixins/chrome.py` | `ChromeMixin` and `_ReplaceRowProxy` |
| 07 | `ui/mixins/panels.py` | Main panels, ribbon and panel-presentation helpers |
| 08 | `ui/mixins/side_drawer.py` | Side Drawer, visibility/pin/tab handlers, NGUI glossary data |
| 09 | `ui/mixins/speaker_autocomplete.py` | Speaker jump, popup autocomplete and focus restoration |
| 10 | `ui/mixins/all_script_view.py` | All Script / continuous presentation and pooled card widgets |
| 11 | `ui/mixins/shell_integration.py` | OS/shell integration and dropped/opened path handling |
| 12 | `ui/mixins/mtl_drawer.py` | Docked MTL Drawer presentation, cache, scratchpad, UI-thread queue polling, `PA-05a` `XUAT Cache` card header delegation to `ui/xuat_cache.py`, cache-gated external-result provenance checks, and `PA-05b` 7-engine `_MTL_DRAWER_ENGINE_ORDER`, `provider_text` tracking, per-engine cancellation & `_mtl_provider_rev` / `_mtl_drawer_min_seq` staleness recovery (`"Translating..."` -> `"Cancelled"` / `"Refresh required"`) while preserving the 26-callable / 1-`StringVar` / `_MTL_GLOBE_URLS` structural gates |
| 13 | `ui/mixins/search_replace.py` | Find/Replace UI, scope resolution, search worker/queue, results/navigation and compiled replacement transform |

The MOD sequence is complete and merged; PA-01, PA-02a, PA-02b, PA-03, PA-04 (`EXPERIMENTAL`), PA-05a, and PA-05b are also merged. The PA-02 Right-Drawer Customize surface and its temporary `"customize"` redirect shim are completely retired; the Right Drawer is now translation-only (`MTL | AI Prompt | NGUI Glossary`, default `"mtl"`). PR and version references are in [MILESTONES.md](../project/MILESTONES.md). Detailed historical extraction notes are in the corresponding PRs / `CHANGELOG.md`; do not load all of them for ordinary coding.

## Compatibility and dependency rules

1. `misora.py` directly imports/re-exports extracted names. Preserve object identity and import compatibility unless a new scope deliberately retires it.
2. Extracted `ui/` and `core/mtl_plugins/` modules must not import `misora` at module scope. Where legacy tests or callers patch `misora.<name>`, resolve the host name at call time through `ui.legacy_seam.resolve_legacy_symbol()` or `resolve_legacy_callable()`.
3. `ui/legacy_seam.py` intentionally does not cache host lookups. Do not replace it with a top-level import or stale cached alias.
4. `ui/geometry.py` imports `sys` and `ctypes` as modules and resolves platform/Win32 attributes dynamically. This preserves legacy patch interception.
5. A UI mixin may own presentation/event wiring, but it does not thereby own the underlying AST mutation, undo transaction, persistence, or disk-write kernel. Read the method's callers and side effects before moving code.
6. Keep Tk calls on the UI thread. Workers consume immutable snapshots and return results through queues; queue polling and widget updates remain on Tk's thread.
7. Update this file when module ownership or MRO changes. Regenerate `MISORA_SYMBOL_INDEX.md` only when indexed Python source changes; never edit the generated file manually.

## Fast source-navigation hints

- Start with `MisoraApp` and imports at the top of `misora.py` to understand host composition.
- Search the generated [symbol index](MISORA_SYMBOL_INDEX.md) for exact names, then open the defining source file.
- Follow `core/` for data/model/IO semantics; follow `ui/` for presentation, dialogs and event handlers.
- Read the smallest matching MOD test (for extraction seams) and the behavior test that covers the feature. A MOD test proves extraction/compatibility constraints, not the entire feature contract.
