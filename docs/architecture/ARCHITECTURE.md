# Misora — Architecture & Module Ownership Map

**Baseline:** `main@a689827e1d9c7740590b6d412b057cebff86ac95` · internal `1.4.15.38`.
**Purpose:** answer "where does this behavior belong?" This is a routing map, not a replacement for reading source. Verify current definitions and callers before editing.

## Runtime composition

- Entry point: `misora.py`. It owns the application host and constructs `MisoraApp`.
- Exactly one `tk.Tk()` root exists: `MisoraApp`. Dialogs are parented `Toplevel` windows.
- Current class declaration in `misora.py` (verbatim MRO order):
  ```python
  class MisoraApp(ChromeMixin, PanelsMixin, BottomDockMixin, SideDrawerMixin, SpeakerAutocompleteMixin, AllScriptViewMixin, ShellIntegrationMixin, MtlDrawerMixin, SearchReplaceMixin, tk.Tk):
      ...
  ```
- Keep this order stable unless a scoped architecture change explicitly updates the MRO and its regression tests. Mixin order affects method resolution.

## Package ownership

| Area | Canonical path | Owns / use for |
|---|---|---|
| Application host | `misora.py` | `MisoraApp`, root lifecycle, app wiring, command routing, remaining document/edit kernels, undo orchestration, save/inject flows, host-owned compatibility symbols |
| Core engine | `core/` | Story AST and record identity, binary bundle IO, search engine, CSIF codec, workspace persistence, undo journal, XUAT synchronization/index/cleanup, MTL engine, encoding, security, logging, word wrap |
| Tier-1 Raw Text snapshot | `core/raw_text_snapshot.py` | Immutable per-open-document Actor/segmented Dialogue snapshot and fail-closed structural remapping (excluding ephemeral `_pa04_continuation` synthetic boxes); in-memory only, never serialized |
| Early boot guard | `core/boot_guard.py` | Pure-stdlib null-stream protection and pre-Tk crash logging for windowless Python launches |
| AI Prompt presets & Quick Launch | `core/ai_prompt_presets.py` | Pure-Python 6-slot preset store (`★ 0` / `1..5`), CRLF-normalized legacy migration, empty-header CSIF composition, and fail-closed Quick Launch URL validation |
| Continuation box (`EXPERIMENTAL`) | `core/continuation_box.py` | Pure-Python PA-04 source-anchored continuation insertion (`insert_continuation_box`), 6-command ADV control-flow hazard scanner (`scan_continuation_hazards`), and ephemeral `_pa04_continuation` predicate (`is_continuation_record`); stdlib + `core.story_ast` only |
| UI foundations | `ui/geometry.py`, `ui/theme_utils.py` | Display/DPI geometry, monitor work areas, theme palettes and WCAG contrast helpers |
| UI widgets | `ui/widgets.py` | ToolTip, color picker, progress-task objects/manager, tooltip factory |
| Common dialogs | `ui/dialogs/common.py` | Shared modal-grab helper, project diff, support, script-paste preview, auto-word-wrap dialogs |
| Continuation warning modal (`EXPERIMENTAL`) | `ui/dialogs/continuation_warning.py` | Synchronous PA-04 hazard confirmation dialog (`ContinuationWarningDialog`, `ask_continuation_box_confirmation`) with WCAG >= 4.5 Light/Dark palettes, safe `Cancel` default, and in-memory session-only skip (never bypasses detected hazards) |
| MTL dialogs | `ui/dialogs/mtl.py` | MTL settings, AI prompt settings, translator assistant, batch translation dialogs |
| XUAT dialogs | `ui/dialogs/xuat.py` | Import-from-XUAT and XUAT cleanup dialogs plus their scan snapshots |
| PA-01 layout helpers | `ui/pa01_layout.py` | Pure responsive ribbon/header/footer and snap-panel layout helpers, including `right_rail` wide/narrow visibility symmetry (`sync_right_rail_visibility`) and narrow-only left-dock auto-collapse (`is_pa01_narrow_mode`, `collapse_left_panel_if_narrow`) |
| Bottom Dock | `ui/mixins/bottom_dock.py` | Four-tab Raw Commands / Raw Text / Quick Edit / Log dock, restore action and dock lifecycle |
| Dual View | `ui/dual_view.py` | Adaptive Dialogue and virtualized All Script source/translation split presentation with per-document resolved snapshot caching (`L-03` lag fix, cleared on `destroy()`); reuses the bounded card pool |
| AI Prompt panel | `ui/ai_prompt_panel.py` | Standalone docked `AIPromptPanel` for the Right Drawer (preset switching, local shortcut isolation, debounced autosave, validated Quick Launch buttons with additive PA-03 icons, and zero-disk-write teardown) |
| Debug Console / Log | `ui/dialogs/debug_console.py` | Single poller and detachable Log views |
| Options & Settings | `ui/dialogs/options_modal.py` | Single five-category settings modal (`Appearance & Customize`, `Paths & Folders`, `MTL & XUAT Settings`, `AI Quick Launch`, `Log`); Right-Drawer Customize and PA-02b's temporary `"customize"` redirect shim are completely retired in `PA-03` (Right Drawer is now translation-only: `MTL \| AI Prompt \| NGUI Glossary`, default `"mtl"`) |
| UI compatibility seam | `ui/legacy_seam.py` | Call-time lookup of host symbols/callables so extracted modules can preserve old `misora.*` monkey-patch behavior without a module-scope import cycle |
| Assets | `assets/` | Icons (including additive `assets/icons/pa03/{light,dark}/`), splash, preview frames, visual assets |
| Tests | `tests/` | Unit, serialization, lifecycle, UI integration, stabilization and MOD extraction regression suites |
| Dev tools | `tools/` | Read-only tooling; `generate_symbol_index.py` builds/checks the AST navigation index; `generate_pa03_icons.py` generates additive PA-03 brand icons |

## Extracted UI modules — MOD-01 through MOD-13

| MOD | Module(s) | Responsibility |
|---|---|---|
| 01 | `ui/geometry.py`, `ui/theme_utils.py` | Pure display geometry/DPI and theme/WCAG helpers |
| 02 | `ui/widgets.py` | ToolTip, NGUI color picker, progress task manager |
| 03 | `ui/dialogs/common.py` | Shared dialog helpers and common dialogs |
| 04 | `ui/dialogs/mtl.py` | MTL and AI dialogs |
| 05 | `ui/dialogs/xuat.py` | XUAT import and cleanup dialogs |
| 06 | `ui/mixins/chrome.py` | `ChromeMixin` and `_ReplaceRowProxy` |
| 07 | `ui/mixins/panels.py` | Main panels, ribbon and panel-presentation helpers |
| 08 | `ui/mixins/side_drawer.py` | Side Drawer, visibility/pin/tab handlers, NGUI glossary data |
| 09 | `ui/mixins/speaker_autocomplete.py` | Speaker jump, popup autocomplete and focus restoration |
| 10 | `ui/mixins/all_script_view.py` | All Script / continuous presentation and pooled card widgets |
| 11 | `ui/mixins/shell_integration.py` | OS/shell integration and dropped/opened path handling |
| 12 | `ui/mixins/mtl_drawer.py` | Docked MTL Drawer presentation, cache, scratchpad and UI-thread queue polling |
| 13 | `ui/mixins/search_replace.py` | Find/Replace UI, scope resolution, search worker/queue, results/navigation and compiled replacement transform |

The MOD sequence is complete and merged; PA-01, PA-02a, PA-02b, PA-03 and PA-04 (`EXPERIMENTAL`) are also merged. The PA-02 Right-Drawer Customize surface and its temporary `"customize"` redirect shim are completely retired; the Right Drawer is now translation-only (`MTL | AI Prompt | NGUI Glossary`, default `"mtl"`). PR and version references are in [MILESTONES.md](../project/MILESTONES.md). Detailed historical extraction notes are in the corresponding PRs / `CHANGELOG.md`; do not load all of them for ordinary coding.

## Compatibility and dependency rules

1. `misora.py` directly imports/re-exports extracted names. Preserve object identity and import compatibility unless a new scope deliberately retires it.
2. Extracted `ui/` modules must not import `misora` at module scope. Where legacy tests or callers patch `misora.<name>`, resolve the host name at call time through `ui.legacy_seam.resolve_legacy_symbol()` or `resolve_legacy_callable()`.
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
