# Misora — Technical Specification & Invariants

**Applies to:** `main@cef77f22837a9980364f2dc624ebdd00f72ebe13` · internal code baseline `1.4.15.38`.
**Purpose:** current runtime/data contracts only. No issue backlog, milestone log, or research transcript.
**Authority:** verify implementation in working-tree source and tests before modifying; binding exceptions/waivers live in [DECISIONS.md](../project/DECISIONS.md). Module ownership lives in [ARCHITECTURE.md](../architecture/ARCHITECTURE.md).

## Runtime and UI process
- Python 3.12; Windows desktop application; Tkinter.
- Exactly one `tk.Tk()` root (`MisoraApp`). Dialogs and splash use `Toplevel(parent=...)`; no secondary root. The GUI remains a single Misora process; the narrowly scoped non-Tk offline MTL worker subprocess is governed by DEC-25 and is created suspended, atomically assigned to its Job Object with `PROC_THREAD_ATTRIBUTE_JOB_LIST`, verified as a member, then resumed. Job Object supervision provides process lifecycle containment only; it is **not a security sandbox**.
- Current `MisoraApp` MRO composes nine UI mixins before `tk.Tk`, in the live order recorded verbatim in the Architecture Map; preserve that order.
- Tk variables specify `master=`; check widget existence before operations. Runtime DPI awareness is not changed dynamically.
- Canonical splash/icon modules: `assets/splash.py`, `assets/icon.py`.

### Windowless launch and early boot (DEC-05)
- The default Windows GUI launcher is `misora.bat` and prefers windowless `pyw -3.12` (with versioned `pyw` / `pythonw` fallbacks); the diagnostic `misora_console.bat` remains console-attached and passes `--console`.
- Before importing Tk or application modules, `misora.py` loads `core/boot_guard.py` directly. The pure-stdlib guard replaces a missing stdout with `os.devnull`, a missing stderr with an append-only `misora_boot_crash.log` stream, and installs an early exception hook to preserve pre-Tk startup failures. Keep Python 3.12 as the preferred runtime.

## Raw Text Tier 1 snapshot and restore
- Each opened document may retain an immutable `RawTextLoadSnapshot` in memory (`core/raw_text_snapshot.py`) containing original Actor and segmented Dialogue values. It is ephemeral open-document state: **never serialize it to disk**.
- Structural remapping is conservative and fail-closed: preserve direct index mapping only for unchanged ordered structure (with no synthetic continuation boxes present); otherwise resolve unique structural matches and mark unmatched, ambiguous, or colliding mappings non-restorable. Ephemeral `PA-04` synthetic continuation boxes (`_pa04_continuation`) are excluded from candidate pools so they always fail closed regardless of deletions or conversions elsewhere. Never guess by ordinal when structure has changed.
- `transform_raw_text()` is a render-only transform hook (including the optional MeCab adapter); it must not mutate the captured snapshot, StoryDocument, or serialized text.
- Restore is disabled for Box 0. For a uniquely resolved Dialogue Box, restore uses the canonical `_apply_delta` path with one undoable `BoxSnapshotReplaceDelta`; a modified/dirty box requires explicit confirmation before replacement.

## Widget ownership and adaptive UI
- `MisoraApp._widget_owners` structurally stamps the `dialogue`, `box0`, `quick_edit`, and `speaker` widgets with their owning document/box/file identity. Commit/flush paths require the current widget owner to match the active target; stale widget contents must not flush into another file or box during `refresh_ui=False` multi-open, startup `_deferred_restore`, or project/workspace restore.
- Adaptive Dual View (`ui/dual_view.py`) reuses the bounded 1,000-card `_AllScriptPoolCard` / `_AllScriptBox0Card` pool instead of creating a parallel All Script card tree, and caches per-document resolved snapshot maps (cleared on `destroy()`) to avoid repeated O(cards × N²) resolution lag. Box 0 Dual wraps source text with `wrap="word"`; Box 0 Preview remains forced OFF/disabled under DEF-04.
- Pixel-ruler alignment is coalesced through `_schedule_pixel_ruler_redraw()`. Dual automatically collapses and disables its toggle below 760px; it can be re-enabled when the window is wide enough.
- Side-rail symmetry (`ui/pa01_layout.py`, `ui/mixins/panels.py`, `ui/mixins/side_drawer.py`): `right_rail` remains visible whenever `_side_drawer_visible` is `False` across wide/maximized and narrow widths (`sync_right_rail_visibility`), mirroring `left_rail`. Auto-collapsing the left dock when opening the Right Drawer or Options is restricted to narrow mode (`< PA01_NARROW_WIDTH`, `collapse_left_panel_if_narrow`).
- One `OptionsSettingsModal` owns the five categories `Appearance & Customize`, `Paths & Folders`, `MTL & XUAT Settings` (hosting `PA-05a` read-only `XUAT Cache Source` toggles with `_track_trace`/`_track_tooltip` cleanup and direct `[ Config ]` entry on `category="mtl"`), `AI Quick Launch`, and `Log`. The Right-Drawer Customize tab and PA-02b's temporary `"customize"` redirect shim are completely retired in PA-03; the Right Drawer is translation-only (`MTL | AI Prompt | NGUI Glossary`, default `"mtl"`).
- `ToolTip.on_destroy()` cancels its timer, unbinds registered widget callbacks, clears the widget's `_tooltip` backlink, and drops its widget reference to break the widget/tooltip cycle.

## AI Prompt presets and Quick Launch (PA-03)
- 6-slot preset store (`core/ai_prompt_presets.py`, pure Python / stdlib-only): slot `"0"` (`★ 0`) holds the built-in whole-story CSIF template containing the `=========================` separator and slots `"1".."5"` are user-editable slots (64 KB cap per slot). Presets and Quick Launch URLs persist in dedicated `misora_config.json` keys `"ai_prompt_presets"` and `"ai_quick_launch_urls"`, strictly separated from `MTLConfig.llm_system_prompt`. Lossless CRLF-normalized legacy migration runs when `"ai_prompt_presets"` is absent; `reset_default_preset()` restores `"0"` only. `compose_ai_prompt_payload()` preserves empty-header copy parity by returning the serialized CSIF body verbatim when the active header is empty/whitespace-only.
- Fail-closed `validate_quick_launch_url()` validates raw string input before `urllib.parse.urlsplit()`, blocking Python 3.12 silent whitespace stripping, control/whitespace/quote/backtick/angle-bracket/backslash characters, userinfo, malformed/zero/out-of-range ports, IPv6 zone IDs, unspecified IPs, non-canonical IPv4/DNS host forms, non-HTTP schemes, and non-loopback `http://` hosts (loopback `localhost`/`*.localhost`/`127.0.0.0/8`/`::1` only, per `AUDIT-002`). Launch re-validates at call time and invokes `webbrowser.open(url, new=2)` resolved via `ui/legacy_seam.py`.
- Docked `AIPromptPanel` (`ui/ai_prompt_panel.py`, zero module-scope `import misora`) isolates `txt_ai_prompt` shortcuts locally: no `MisoraShortcuts` bindtag, Alt/AltGr and Shift bitmask checks, `TclError`-safe local undo/redo/select-all, blocked root story shortcuts, and a `MisoraApp._get_active_text_widget() -> None` guard for `AIPromptPanel` descendants. Edits autosave via `<<Modified>>` 400 ms debounce and focus-out flush; `destroy()` performs zero disk writes (in-memory sync only), while `_on_app_exit()` flushes edits before saving preferences.
- Additive `DEC-04` brand icons live under `assets/icons/pa03/{light,dark}/` without modifying legacy PNGs. Legacy `AIPromptSettingsDialog` (`ui/dialogs/mtl.py`) remains intact for API LLM prompt editing and compatibility (Option 2a).

## Experimental Continuation Box (PA-04)
- Pure-Python engine (`core/continuation_box.py`, stdlib + `core.story_ast` only): `insert_continuation_box()` enforces fail-closed guards (rejecting invalid/empty documents, Box 0, out-of-range indices, and `target_idx <= 0`), anchors strictly at `_get_box_record_span(source_box)[1] + 1` (immediately after Box X's last segment and before intervening staging, voice, or control-flow commands — never delegating to `StoryDocument.insert_box`), strips audio/lip-sync cues (`cmd_id` 12/9), emits one clean blank segment (`print#6` or `tag#35` per `DEF-02`, slicing extra args strictly by source record command kind), serializes blank text as `DEF-01` `" "` in binary and `\e` in v2, and applies localized `touch#10` boundary separation without mutating unrelated `touch#10` UIDs (appending a trailing `touch#10` only before an unseparated `end#125` or merge-risk text command). `scan_continuation_hazards()` scans active adjacent records (skipping `removed_records` tombstones) for 6 ADV control-flow hazards (`choice#91`, `choice_jump#92`, `flag_jump#122`, `movie#14`, `window_visible#80`, `end#125`).
- Synchronous confirmation modal (`ui/dialogs/continuation_warning.py`, zero module-scope `import misora`): `grab_set()` + `wait_window()`, WCAG >= 4.5 Light/Dark palette, safe default `Cancel`, `<Escape>` / `WM_DELETE_WINDOW` cancel, and session-only skip (`_pa04_skip_warning_session`, never persisted to `misora_config.json` and never bypassing detected hazards).
- Host & menu wiring (`misora.py:on_insert_continuation_box`, menu-only `Edit -> Insert Continuation Box (Experimental)...`, preserving `ChromeMixin` 16 callables / 16 `tk.*Var`s and legacy `on_box_new()` / `btn_box_new`): guards against active undo batches, flushes Quick Edit / All Script cards / active widget before prompting, aborts fail-closed on mid-modal document/selection drift, records one atomic `DocumentRecordsDelta` (preserving `removed_records`, locks, `_selected_boxes`, and `_modified_box_uids`), and registers zero JP keys (`MAP-025`/`DEC-19`). `PA-04` remains tagged **`EXPERIMENTAL`** pending live *Princess Connect! Re:Dive* client verification in [MANUAL_QA.md](../project/MANUAL_QA.md).

## Story model and identity
- `StoryDocument.records` is authoritative; `Box` is a projection; `Seg.record` references its source `Record`.
- Runtime UIDs are not serialized. Rebuild projections after structural edits/undo/redo.
- `StoryDocument._collapse_duplicate_breakers()` skips `removed_records` tombstones without mutating `last_was_empty_tap` so live breakers adjacent to tombstones are preserved.
- `Box.clean_text`, `.text`, and `.raw` are read-only projections. `BoxSnapshot` preserves `seg_texts`; retain explicit snapshot/deep-copy protections.
- New/Cut/Paste/Move/Clone use document APIs and preserve unknown commands and record identity.
- Preserve Box 0 invariants.

## Serialization and text formats
- Preserve command IDs/categories, unknown commands/arguments, argument arity, whitespace-only arguments and Unicode separators.
- Narration uses `tag`; normalize `{playername}` to `{0}` only where required.
- DEF-01's binary empty-argument sentinel is exactly one ASCII space (`" "`); do not trim or replace without a new decision and live-client evidence.
- NGUI tags have one source: `core/ngui_tags.py`. Gradient syntax uses `[RRGGBB-RRGGBB]`; rendered-length metrics exclude markup.
- CSIF: `@@Speaker`, `@@_`, `@@!meta`; sparse `@@#N|Speaker` addresses are 1-based. Reject mixed/duplicate/missing/out-of-range addresses; strip outer Markdown fences only.
- Copy Box emits CSIF. Paste Box inserts after active box; Paste Script replaces forward. Plain Ctrl+V with CSIF headers requires an explicit interpretation prompt; headers must never leak into dialogue or binary args.
- XUAT: one `key=value` per line. Decode strictly; preserve BOM, line endings, key whitespace and unchanged lines; escape newlines; Japanese keys remain identity-bound and immutable.
- XUAT cleanup (`core/xuat_cleanup.py`): preparation read and pre-commit/in-flight replacement bind directly to the preview SHA-256 fingerprint, and failure rollback is ownership-aware (preserving independent concurrent external edits with an explicit rollback-conflict error).

## XUAT cache provenance (PA-05a)
- Read-only 3-category discovery (`core/xuat_index.py`, `core/mtl_engine.py`): search every enabled category (**Active Game**, managed **`BackUp Translation`** `JP=EN` text exports only, and **`XUAT Cleanup Archive`** `.xuat.old` via dedicated block/header parser reporting physical archive line and header source label) and every normalization tier (exact, normalized, tag-stripped) while preserving independent physical source rows. Precedence (`Active Game -> BackUp Translation -> XUAT Cleanup Archive`) applies only when distinct translation values == 1; conflicting values fail closed before scalar selection or external provider dispatch. `resolve_xuat_text_roots()` and `DEC-19` `_clearable_xuat_sets()` remain unchanged, and auxiliary backup/archive directories never enter Active Game scanning.
- Async freshness, category health, and read-boundary containment (`PA-05a-R1`): unified async generation-bound stat+SHA discovery across F8, MTL Drawer, `TranslatorAssistantDialog`, and `BatchTranslateDialog` with explicit 5-state `CacheState` (`UNINITIALIZED`, `LOADING`, `READY_EMPTY`, `READY_WITH_DATA`, `FAILED`), per-category `ScanHealth` (`OK`, `MISSING`, `EXCLUDED`, `ERROR`, `CANCELLED`), and exactly-once terminal callbacks (`on_terminal`/`on_superseded`). Incomplete enabled sources fail closed across `MTLEngine.translate()`, manual Apply, auto-selection, and external dispatch (`Review` opens read-only for inspection). Canonical path and open-handle verification (`_canonical`, `os.fstat`, `os.path.samestat`, Windows `GetFinalPathNameByHandleW` + `FILE_BASIC_INFO.ChangeTime`, `recent_bytes`) rejects symlinks, NTFS junctions, hard links, and mid-read substitutions; `[ Open File ]` opens a digest-verified read-only viewer (`ui/xuat_cache.py`, WCAG AA 3-color pill + `No match` `#627188` on `#F1F5F9`, Light/Dark theme parity, `DEC-03` dual 350 ms tooltips).
- External-result provenance binding, cancellation recovery, and F8 monotonic gating (`PA-05a-R2..R3`): cache-gated external translations across MTL Drawer (`_mtl_drawer_cache_provenance`, `card["provenance"]`), All Script (`_mtl_all_provenance`), and F8 (`_poll_mtl_queue`) bind to `(xuat_revision, verified_miss_match)` and are invalidated on `_publish_xuat` changes/unusable states or `use_xuat_cache` `False -> True` transitions (`MTLSettingsDialog._on_save()` increments `_mtl_request_seq` and advances `_mtl_min_request_seq` alongside `invalidate_external()`, keeping pre-toggle F8 replies rejected even if toggled back `False`). `TranslatorAssistantDialog` Fetch All tracks `_comp_seq` and posts explicit `fetch_all_cancelled` queue messages to clear `Fetching...` rows with `Use` disabled.
- Registered JP-key-first lookup and Tier-2 boundary: prefer immutable registered JP keys (`_original_jp_by_uid` / `sync_manager`); falling back to current text surfaces a drift cue (`*`) and never establishes a registered key or recovery authority (group conflict reuse is limited to the same registered key and identical candidates in one batch, with per-box overrides taking priority). The specification-only [Tier-2 backup contract](TIER2_BACKUP_CONTRACT.md) governs future durable persistence and Restore (`PA-05c`, currently parked/unauthorized).

## Editing, undo, and dirty state
- Widget edits enter through the central commit path; virtual `<<Cut>>`/`<<Paste>>` explicitly commit.
- Flush pending edits before undo/redo/save/close/navigation/rebuild.
- Pair undo batches in `finally`; mutate model first, refresh once; dirty state is revision-based.
- Preserve transaction rollback, multi-segment identity, lock/JP-key provenance and per-document undo ownership. `DocumentRecordsDelta` (`core/undo_journal.py`) supports optional backward-compatible `old_modified_uids` / `new_modified_uids` fields so record-snapshot Undo/Redo can restore `_modified_box_uids` without breaking existing producers.

## Bundle and workspace persistence
- Bundle save uses a same-directory temporary file; reopen and verify target TextAsset, object count, non-target bytes and source fingerprint before `os.replace`. Guard re-entry.
- External modification and stale-disk-divergence guards follow DEC-18 / DEC-21 precedence.
- Persist per-document view/selection/lock/JP state. Closing prunes undo; undo must not reopen a closed file.
- Dirty close/exit prompts Save/Discard/Cancel; failed save aborts close. Reload/Revert reads disk.

## Workers and Tk thread boundary
- Workers never call Tk or mutate documents/undo.
- Capture immutable UI-thread snapshots; marshal result/error/progress to the UI thread via queues/callbacks.
- Reset pending/worker state in `finally`; cancellation/close must be bounded and idempotent.
- Logger file writes use a background queue.

## Security and configuration
- TLS certificate/hostname verification remains enabled; no SSL bypass.
- API keys must not be stored in plain config or logs; redact secrets; use the approved OS credential protection path.
- LLM endpoints (`core/mtl_engine.py`): fail-closed refusal to send a non-empty Bearer API key over plaintext `http://` to non-loopback hosts (`https://`, loopback `localhost`/`*.localhost`/`127.0.0.0/8`/`::1`, and keyless HTTP remain supported; secrets never appear in error messages).
- Preserve a parse-failed config before applying defaults.

## UI behavior
- Shortcuts are whitelist-only; preserve Text/Entry Ctrl+C/V/X/A, Shift, Caps Lock, AltGr, IME and modal-grab behavior. Advertised accelerators must work.
- Icon-only controls need tooltips, text fallback and adequate theme contrast.
- Overflow measurement/display thresholds are decision-controlled; do not conflate the native layout boundary with the UI indicator. Consult DEC-08 and current source before changing either.
