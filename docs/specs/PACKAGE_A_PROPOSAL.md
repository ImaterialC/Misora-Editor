# Package A — UI/UX Redesign & Translation Workflow Proposal (`PA-01`..`PA-06`)

**Status:** `Concept Mockups Drafted — Tentative Proposal (No Code or Windows Verification Performed)`  
**Authority Notice:** Non-normative planning proposal. Does **NOT** grant blanket implementation authorization, waive Feature Freeze, or supersede `docs/specs/TECHNICAL_SPEC.md` (which remains the sole normative behavior-contract authority until individual slices are authorized, implemented, and verified).  
**Baseline:** `main@d458177120af58a29e058d697a882cab9c7e50b9` (PR #28 `DOCS-04` merge commit) · internal code `1.4.15.38` · `2026-12-06`.  
**Ledger Freshness Caveat:** Reference ledgers (`PROJECT_STATE.md`, `docs/project/*.md`, `docs/specs/TECHNICAL_SPEC.md`, `docs/architecture/ARCHITECTURE.md`) record their last automated verification snapshot at `eb9cd92e` (the parent of PR #28's docs-only merge `d4581771`). That metadata is retained accurately and is not claimed as fresh post-PR #29 runtime evidence.  
**Release Authority:** Latest public release remains `1.4.15`; internal code remains `1.4.15.38`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.  
**Cross-Links:**
- **Active / Open Ledger Items:** `T-08`, `T-08b` (snapped half-screen `M-1`/`M-2`), `T-05` / `T-22` (`Project` vs `Game Folder` separation), `T-07` (350 ms lazy tooltips), `T-09` (Insert Box — must be reconciled by `PA-04`), `T-10` (All Script selection highlight), `T-12` (async XUAT disk IO), `T-17` (Broad Replace All pre-scan warning), `T-18` (Current File Replace scope), `T-19` (Select All Box 0 inclusion), `T-21` (`Save / Patch` vs `Inject` terminology), `ROADMAP.md` watch item `F-GPT-07` (JP-key drift trace), and open **Issue #25** (`[Product Direction]`).
- **Deferred Items Reopened for Proposal/Specification ONLY (NOT Approved / NOT Authorized):**
  - `T-11` (`PA-02` Raw Text / Original Data & Master Undo)
  - `T-13` (`PA-05` `BackUp Translation` / Inject Master Backup)
  - Neither `T-11` nor `T-13` is approved or authorized for implementation; both require fresh acceptance criteria, a gated Tier 2 data contract (§4.5), and explicit Project Lead authorization.
- **Unregistered Capabilities Requiring `FEATURES.md` Triage (`DEC-24`) Prior to Per-Slice Authorization:**
  - `PA-03` (`AI Prompt` presets `★ 0` / `1..5` + `Quick Launch` Web & `Local AI`)
  - `PA-02` (`[ ◫ Dual ]` CAT Split View, `Debug Console` bottom dock + `Pop-out`, windowless `pyw` launcher)
  - `PA-05` (Offline translator plugin architecture: `Sugoi`, `ATLAS` 32-bit bridge, custom offline adapters)
  - Additive flat vector icon pack (`assets/icons/`)

---

## 1. Governance & Visual Alignment Protocol

Every slice in Package A (`PA-01` through `PA-06`) obeys these mandatory rules:

1. **Staged Execution (One Cohesive Slice per PR):** Package A is implemented incrementally across six isolated PRs, never bundled into one large PR. Each slice requires explicit Project Lead sign-off before coding begins.
2. **Explicit Restatement per Proposal:** Whenever a slice is proposed or revised, all UI elements, states, fallback placements, and edge-case behaviors must be restated explicitly rather than relying on implicit assumptions.
3. **Scoped Visual Mockups Before Coding:** Every UI/UX proposal or revision requires focused visual mockup(s) scoped strictly to the component(s) changing. When a slice spans multiple areas (e.g., side drawer + modal dialog), generate separate focused mockups for each component. Concept mockups guide visual intent only and do not prove Windows Tk/DPI usability.
4. **3-Way Post-Coding Verification:** After implementing a slice on Windows 11 / Python 3.12, compare **Written Proposal <-> Project Lead Mental Model <-> Actual Tkinter Screenshot** before advancing to the next slice.
5. **Additive Unified Icon Asset Pack (`DEC-04` Compliant):** Introduce a consistent flat vector line-art PNG icon set under `assets/icons/` (transparent background, crisp at 100% and 125% DPI, distinguishing Text actions in dark neutral tones from Box actions in deep purple) as an **additive** asset pack. Per **`DEC-04`**, **do NOT overwrite existing source PNGs**, preserve verified Insert/Replace mappings and the approved selection trio, keep DPI scaling inside `assets/icon.py`, and preserve tri-state `"Some selected"` wording.
6. **Mandatory Engineering & Decision Contracts:** See §2 below.

---

## 2. Mandatory Engineering & Decision Contracts (Binding Across All Slices)

No Package A slice may weaken or bypass the following active repository invariants without an explicit Project Lead `DEC-*` / `TECHNICAL_SPEC.md` amendment:

- **`DEC-03` (350 ms Single-Box Lazy Tooltips):** All tooltips — including `PA-05` dual-hover dynamic tooltips — must be independent single-box 350 ms tooltips with no multi-stage timers (`T-07` governs coverage extension).
- **`DEC-04` (Icons & Tri-State Selection):** Additive icon assets only (no overwriting legacy source PNGs); preserve Insert/Replace icon mappings, selection trio, and `"Some selected"` partial-selection state.
- **`DEC-05` (Launcher `py -3.12` Baseline):** Any `PA-02` switch of `misora.bat` to `pyw -3.12` / `pythonw` requires an explicit `DEC-05` amendment, explicit handling of `sys.stdout is None` / `sys.stderr is None` under `pythonw`, early-boot pre-Tk crash logging, and a retained console-attached debug fallback so startup errors never fail silently.
- **`DEC-07` / `DEF-01` (Single ASCII Space Sentinel `" "`):** Binary empty-argument serialization MUST remain the exact single ASCII space sentinel (`" "`), never a true empty string `""`. Applies strictly to `PA-04` continuation boxes and is enforced via binary round-trip assertions in `tests/test_p3_s04_ast_mutations.py`.
- **`DEC-08` (Core/UI Invariants & `54d` Advisory Boundary):**
  - The `54d` ruler is **strictly an advisory UI display/layout marker**. It MUST NOT alter native `50`-digit-width / `3+`-line calculation, segment distribution, native overflow validation, wrapping rules, auto-splitting, or serialization unless source verification and a new Project Lead decision explicitly authorize it.
  - When the `54d` UI ruler and native text checks disagree, display the discrepancy as UI guidance only; **existing native rules remain authoritative for native correctness**.
  - Preserve `Preview` (`cb_compiled`, `_on_toggle_preview_compiled`, `_sync_preview_toggle_availability`), Box 0 separation, translation locks, virtualized `All Script` (`_AllScriptPoolCard` / `_AllScriptBox0Card`), and bounded MTL widget counts.
- **`DEF-06` (`_is_speaker_pinned`):** Relabeling `Speaker` -> `Actor` and placing `[ 📌 ]` immediately right of `Actor` preserves `_is_speaker_pinned` behavior (`_on_toggle_pin_speaker`, `_navigate_pinned_speaker`, `_reset_speaker_pin`) untouched. `PA-04` retires only the `"New Box prefills pinned speaker"` tooltip/branch if `New Box` is removed.
- **AST Authority, Ephemeral UIDs & Compatibility Facade (`DEC-09`, `DEC-17`, `DEC-23`):**
  - `StoryDocument.records` is authoritative; `Box` objects are projections.
  - Runtime record UIDs are **ephemeral, NOT serialized, and NOT suitable as durable backup identity**.
  - Preserve Box 0 separation, `DEC-17` segment-cardinality validation, voice-cue ownership, unknown/interstitial commands, and breaker ownership. All structural edits must route through the document mutation API with one atomic structural undo/rollback transaction and stable record-identity UI-state remapping.
  - Preserve the `misora.py` compatibility/mock facade via `ui/legacy_seam.py`: extracted modules must **not** import `misora` at module scope, and existing `mock.patch.object(misora, ...)` tests must remain valid.
- **Security, Atomic Save & Startup Integrity (`AUDIT-002`, `AUDIT-003`, `AUDIT-004`, `AUDIT-007`, `DEC-18`, `DEC-19`, `DEC-21`):**
  - `AUDIT-002`: retain fail-closed refusal of non-loopback plaintext HTTP requests carrying API keys.
  - `AUDIT-003` / `AUDIT-004` / `DEC-18` / `DEC-21`: retain SHA-256 freshness validation, ownership-aware rollback (never overwrite an independent external edit with stale rollback data), and the 7 atomic-write gates + `.bak` preflight order. Secondary backup writes (`PA-05`) must be atomic and must never corrupt or revert a verified primary `.unity3d` save.
  - `AUDIT-007`: preserve batched startup restoration (`refresh_ui=False` per file + one final UI refresh).
  - `DEC-19`: preserve `_clearable_xuat_sets()` semantics unchanged.
- **`TECHNICAL_SPEC.md` Process Model Exception (`PA-05`):** `TECHNICAL_SPEC.md` currently mandates *"no secondary root or process."* The `PA-05` `bridge\atlas32_helper.exe` adapter is explicitly declared a **scoped non-Tk worker subprocess exception** (required to isolate 32-bit `AtleCont.dll` from 64-bit Python 3.12) that requires a `DEC-*` and `TECHNICAL_SPEC.md` amendment when `PA-05` is authorized, while keeping the single `tk.Tk()` root invariant strict.
- **Structural Regression Gates (`DEC-20` & Existing Test Contracts):** Slices that modify callable counts, icon strings, or `after(100)` sites must obtain explicit per-slice authorization to update existing structural gates (`test_mod_07`: 13 `PanelsMixin` callables + unmapped `btn_dash`; `test_bugfix_w2a::test_14`: 20 `SearchReplaceMixin` callables + exact `after(100)` sites; `test_v15_s11e`: legacy icon assertions; `DEC-20` dead-code gate) rather than making ad-hoc test edits. Also preserve BOM-safe compile, `0` new `.pyc` files, cross-platform GitHub Actions CI (`TD-04`), and N-4 symbol index parity.

---

## 3. Slice Roadmap Overview (Tentative)

| Slice | Scope Summary | Priority / Risk |
|---|---|---|
| **`PA-01`** | 6-item Menu Bar + 4-row Adaptive Ribbon + Always-On `Select Box` Ruler Corner (with fallback) + Narrow Snap Icon Rails (`T-08` / `T-08b`) | **First** — unblocks active P2 defect `T-08b` (`M-1`/`M-2`) |
| **`PA-02`** | Unified 4-Tab Bottom Dock (`Raw Commands` / `Raw Text` Tier 1 Session Snapshot / `Quick Edit` / `Debug Console` + `Pop-out`) + Windowless `pyw` Launcher (pending `DEC-05` amendment) + Adaptive `[ ◫ Dual ]` CAT Split View (virtualized) + Centralized `Options & Settings` Dialog | Medium — layout, virtualization & launcher risk |
| **`PA-03`** | Right Drawer Translation-Only Focus + Always-Visible `AI Prompt` Tab (`[ ★ 0 ] [ 1..5 ]`, `Quick Launch` Web + `Local AI`) | Low risk, high daily translator value |
| **`PA-04`** | Experimental `Insert Box` (Clone Box `X -> X+1`, non-audio, `DEC-07` sentinel `" "`) & Reconciliation/Removal of `New Box` (linked to `T-09`) | **Experimental** — isolated PR; accept/abort gated on live game test |
| **`PA-05`** | `XUAT Cache` 3-Category / 3-Color Provenance + `BackUp Translation` (gated Tier 2 `T-11`/`T-13` data contract) + Offline Translator Plugin Architecture (`Sugoi`, `ATLAS` 32-bit Bridge, Custom Offline) | High data-contract & subprocess rigor |
| **`PA-06`** | Symmetric 4-Scope `Find & Replace` Bar + 4-Stage `Confirm Broad Replace All` Pre-Scan Pipeline + `Select All` Box 0 Inclusion (`T-17` / `T-18` / `T-19`) | High regression-contract discipline (`W1B`/`W2A`) |

---

## 4. Detailed Slice Specifications (Tentative)

### 4.1 `PA-01` — Menu Bar (6 Items), 4-Row Adaptive Ribbon & `T-08b` Narrow Snap Layout

- **Main Menu Bar (6 items, replacing 11):** `File | Edit | View | Tools | Options | Help`
  - `Find & Replace` (`Ctrl+F` / `Ctrl+H`) moves under `Edit`.
  - Panel visibility toggles, `Preview Compiled` (`cb_compiled`, preserving `DEC-08` & its `All Script`-disabled guard), and view modes consolidate under `View`.
  - `Kyouka Connection` (formerly `Datamine`) moves under `Tools` alongside XUAT/batch utilities.
  - `Options` menu entries (`Appearance / Customize`, `Paths & Folders`, `MTL & XUAT Settings`, `Debug`) **wire directly to existing working dialogs/handlers** during `PA-01` until `PA-02` unifies them into the modal `Options & Settings` window (**zero dead commands**).
- **Strict Interim Omission Policy (Zero Disabled Placeholders in `PA-01`):**
  - **OMIT** both `[ ◫ Dual ]` (owned by `PA-02`) and `Insert Box` (owned by `PA-04`) from **all** `PA-01` UI surfaces (ribbon, menus, context menus, shortcuts — no disabled placeholders and no no-op commands).
  - Reserve the Row 1 `[ ◫ Dual ]` slot **in the layout geometry specification only** (not rendered in `PA-01`) so `PA-02`'s insertion never shifts the centered `[ < Prev ] Box X / N [ Next > ]` navigation.
  - **Box Cluster Interim State (Before `PA-04` Reconciles `T-09`):** Retain existing working `New Box` and `Paste Box` (`on_box_paste`, `Ctrl+Alt+V`) in the `PA-01` Box cluster so no working box action is stranded between `PA-01` and `PA-04`. Re-verify `768px` / `960px` @ `125%` DPI horizontal fit for **both** the `PA-01` interim Edit bar (10 buttons `4 | 4 | 2` or existing `New Box` + `Paste Box` parity) and the final `PA-04` 11-button target.
- **Center Column Calibration (Advisory `54d` UI Width — `DEC-08`):**
  - **Row 1 (Mode, Fixed Nav, Metrics):** Far-left frameless lock indicator (`🔓`/`🔒`) + segmented toggle `[ Dialogue | All Script ]` *(plus optional compact `Preview` toggle if kept on Row 1 instead of `View`-only — finalize at `PA-01` sign-off, preserving `cb_compiled` / `_on_toggle_preview_compiled` / `_sync_preview_toggle_availability`)* + centered fixed-position `[ < Prev ]  Box X / N  [ Next > ]` + right-aligned advisory metric pill `27/54d · 2/3L`. Removes the clipped ribbon `Select Box` checkbox, redundant view label, and ribbon `MTL`/`AI` buttons.
  - **Row 2 (Dialogue Context — Exact Left-to-Right Order, `DEF-06` Preserved):**
    1. `Actor:` dropdown (`[ ??? ▾ ]`, relabeled from `Speaker`).
    2. `[ 📌 ]` Pin button immediately to the right of `Actor` (BEFORE the voice cue badge), preserving `_is_speaker_pinned` (`_on_toggle_pin_speaker`, `_navigate_pinned_speaker`, `_reset_speaker_pin`) untouched.
    3. Voice Cue badge with speaker volume icon (`🔊`, replacing melody note): `[ 🔊 vo_adv_... (N segs) ]`, auto-ellipsized with full text in tooltip.
  - **Row 3 (Edit Toolbar — 3 Divider-Separated Clusters, Adaptive Option A):**
    - **Text Cluster (4, white surface, dark-gray icons):** `Select All` (disambiguated: in-widget editor text selection `Ctrl+A`, distinct from `on_select_whole_story` `Ctrl+Alt+A` and Box Cluster `Select All Boxes`), `Copy`, `Cut`, `Paste`.
    - **Box Cluster (soft-lavender surface, deep-purple icons):** Interim `PA-01` keeps existing working `Select Boxes` (`T-19` / whole-story box selection), `Cut Box`, `Copy Box`, `Paste Box` (`on_box_paste`, `Ctrl+Alt+V`), and `New Box` / `Replace Box` per current working handlers; `PA-04` reconciles `T-09` for `Insert Box` / `New Box`.
    - **History Cluster (2, white surface):** `Undo`, `Redo`.
    - **Adaptive Option A:** Displays **icon + compact label** on wide windows; collapses automatically to **compact icon-only (`~26x26px`) + full 350 ms tooltip (`DEC-03`)** on narrow/snapped widths with zero clipping.
  - **Row 4 (Insert Attribute & NGUI Formatting):**
    - Far left: `[ 👤 Player ]` (person icon + label `Player`, NO `{0}` text on the button; tooltip documents `{0}`/`{playername}` insertion), separated by vertical divider `|`.
    - NGUI group: active color swatch + `[ Color ] [ Grad ] [ ⌫ Clear ] | [ Ruby ] [ B ] [ I ] [ U ] [ S ] [ Sub ] [ Sup ] [ Size ]`.
- **Always-On `Select Box` Checkbox Placement & Fallbacks (`DEC-04`):**
  - Default location: empty gutter corner at the **far left of `ruler_clean`** directly above line numbers `1`, `2` (zero ribbon space consumed; preserves tri-state `"Some selected"` semantics and mirrors `All Script` card checkboxes; optional subtle purple editor border when checked).
  - **Explicit Fallback Placement:** Because `ruler_clean` (`show_column_ruler`) and `gutter_clean` (`show_line_numbers`) are toggleable and `panel_box0_metadata` (Box 0) has no `ruler_clean`, when the ruler/gutter is hidden or Box 0 is active, render the `Select Box` checkbox in a deterministic compact fallback header strip directly above the active editor / Box 0 metadata panel so selection is never inaccessible.
- **Narrow / Snapped Half-Screen Responsive Guard (`T-08b` `M-1`/`M-2`):**
  - Left navigation panel (`Files`, `Search`) and Right drawer (`MTL`, `AI Prompt`, `Glossary`) auto-collapse into sleek `~32px` vertical icon rails (`>` / `<`) below the width threshold, opening/closing without ribbon buttons.
  - Compact status footer (`XUAT: 212k · Ready` | `[✓] Sync XUAT on Save` | `Revert Box` | `Save / Patch` — terminology reconciled with `T-21` at implementation time) prevents text truncation.

---

### 4.2 `PA-02` — Unified Bottom Dock, Windowless Launcher, `Dual View` CAT Mode & `Options & Settings`

- **Unified Bottom Dock (4 Tabs):** `Raw Commands` | `Raw Text` *(Read-Only — Tier 1 Session Snapshot)* | `Quick Edit` | `Debug Console`
  - `Quick Edit` is adaptive: active/visible in `All Script` mode; hidden or disabled in `Dialogue` mode to eliminate duplication with the primary editor directly above it.
  - Right-side tab bar controls: `[ ↗ Pop-out ]` (detaches `Debug Console` into a standalone `Toplevel` window, re-docking cleanly on close) and `[ v ]` collapse chevron.
- **`Debug Console` & Windowless Windows Launch (`DEC-05` Amendment Required):**
  - In-app filter bar (`[ All | INFO | WARN | ERROR ]`, `Filter logs...`, `[ Pause ]`, `[ Clear ]`, `[ Copy ]`, `[ Open Log ]`).
  - Switching `misora.bat` from `py -3.12` to `pyw -3.12` / `pythonw` **requires an explicit `DEC-05` amendment** approved by the Project Lead, plus: (1) safe `None`-stream redirection for `sys.stdout`/`sys.stderr` under `pythonw`, (2) pre-Tk early-boot crash logging to disk so import/boot failures are never swallowed silently, and (3) a retained console-attached debug launcher fallback (`misora_console.bat` or `--console` flag).
- **`Raw Text` — Strict Two-Tier Separation (`T-11` Reopened for Proposal Only; Unauthorized):**
  - **Tier 1 (In-Scope for `PA-02` — Current-Session Load Snapshot Only):** Read-only snapshot of Actor + Dialogue captured when the current file is opened in memory. Clicking `[ ↺ Restore ]` executes an explicit **Restore Load Snapshot** action (distinct from ordinary step-by-step *Undo Edit* and recorded as an undoable edit). Tier 1 is explicitly **NOT** cross-session original-Japanese recovery across `.unity3d` saves/reopens.
  - **Render-Only Display Plugin Hook:** Exposes `transform_raw_text(text, context)` with selector `[ Original | MeCab | ... ]` for furigana/tokenization rendering without ever mutating snapshot data; gracefully falls back to plain text when MeCab is absent.
  - **Tier 2 (Out-of-Scope for `PA-02` — Durable Original-JP Master Undo):** Gated on a separate pre-implementation data contract (§4.5) reconciling `T-11`, `T-13`, and `F-GPT-07` before full Master Undo is designed or authorized.
- **Adaptive `[ ◫ Dual ]` CAT Split View (`Dialogue` & `All Script`):**
  - Adds `[ ◫ Dual ]` into the reserved Row 1 slot without shifting `[ < Prev ] Box X / N [ Next > ]`.
  - In **`Dialogue` + `Dual`:** Splits center workspace side-by-side into Left (`Original / Raw Text`, pale lavender read-only, `[ MeCab ▾ ]`, `[ ↺ Restore ]`) | Right (`Translation Editor 54d`, pure white editable + ruler + `Select Box` gutter checkbox).
  - In **`All Script` + `Dual` (`DEC-08` Virtualization Mandatory):** Displays a sticky paired header (`Original / Raw Text` | `Translation Editor`) over paired CAT cards **strictly by extending the existing recycled `_AllScriptPoolCard` / `_AllScriptBox0Card` virtualization pool** (never allocating two permanent Tk widgets per dialogue box). Requires a large-document scrolling/performance regression test covering Box 0, locks, and selection highlight (`T-10`).
  - While `Dual` is ON, the bottom dock hides the `Raw Text` tab to avoid duplication; when `Dual` is OFF or window width narrows (`T-08b`), `Raw Text` returns to the bottom dock tab.
- **Centralized Modal `Misora — Options & Settings` Window (`Options` menu):**
  - 5 sidebar categories:
    1. **`Appearance / Customize`** *(moved OUT of Right Drawer)* — Theme presets, 4 color swatches (`Panel BG`, `Editor BG`, `Accent`, `Text`), `Dialogue Font` (`Global (Nunito Bold)`, `JP`, custom local folder + `[ Fonts Folder... ]`), `Dialogue` / `Raw` / `UI` font sizes, and `Live Preview` (JP + EN).
    2. **`Paths & Folders`** — Preserves distinct, non-collapsed roles per `T-05` / `T-22`: `Project` (`.misora` workspace / opened files) vs `Game Folder` / `Translation Root` vs Backup folders.
    3. **`MTL & Offline Plugins`** — Detailed in §4.5 (`PA-05`).
    4. **`AI Quick Launch`** — Editable URLs for Web AIs and `Local AI` (`localhost`).
    5. **`Debug & Console`** — Log settings and Pop-out Debug Window launcher.

---

### 4.3 `PA-03` — Right Drawer Translation-Only Focus & `AI Prompt` Tab

*(Unregistered capability requiring `FEATURES.md` triage per `DEC-24` before implementation authorization.)*

- **Right Drawer Tabs (Translation Assistant ONLY):** `[ MTL ] [ AI Prompt ] [ NGUI Glossary ] [ > ]` (`Customize` removed).
- **`AI Prompt` Panel Layout (Top to Bottom):**
  1. **Uniform Preset Row:** Six equal-width compact buttons using consistent icon+number styling: **`[ ★ 0 ]`** (Default), **`[ 1 ]`**, **`[ 2 ]`**, **`[ 3 ]`**, **`[ 4 ]`**, **`[ 5 ]`**, plus a subtle **`[ ↺ ]` Reset Default** icon button (`1–5` auto-persist to prefs; `★ 0` restores built-in default on reset).
  2. **Always-Visible Prompt Header Textbox:** Displays the full editable header including separator template (`=========================`). Leaving the box empty behaves identically to plain Copy All Script (zero hidden toggle state).
  3. **Primary Copy Action:** Full-width deep-purple button **`Copy All Script + Prompt to Clipboard`**.
  4. **Quick Launch Row:** Small header `Quick Launch` with `[ ⚙ ]` URL config icon and 5 uniform icon buttons: **`ChatGPT`**, **`Gemini`**, **`Claude`**, **`Qwen`**, and **`Local AI`** (`localhost`), opening validated URLs in the default browser.
  5. **Compact Usage Tip Box:** Small-font guidance explaining the first-message `★ 0` (Default) -> follow-up Preset `1` (empty/simple) workflow.

---

### 4.4 `PA-04` — Experimental `Insert Box` (Clone `X -> X+1`) & `T-09` Reconciliation

- **Backlog Reconciliation (`T-09`):** `PA-04` is explicitly linked to existing **`T-09`** in `docs/project/FEATURES.md` and does **NOT** silently replace or supersede `T-09`; reconciliation and explicit Project Lead disposition are required prior to coding.
- **Observed Freeze Report (Not Yet Pinned Engine Proof):** The reported in-game freeze caused by `New Box` (attributed to empty command/bytecode records) is recorded as an **observed report** pending reproducible pinned game/build evidence. Removal of `New Box` is scoped to `PA-04` only and retires only the `"New Box prefills pinned speaker"` branch while keeping `DEF-06` `_is_speaker_pinned` intact.
- **Experimental `Insert Box` Contract (Isolated PR):**
  - **Purpose:** Allow translators to split dialogue overflowing native or UI guidance into a continuation dummy message box (without changing `DEC-08` native width/line rules).
  - **Hard Structural Safeguards:**
    1. **Reject `index <= 0` explicitly:** Never allow insertion before Box 1 (guarding `StoryDocument.insert_box()`'s existing beginning-insertion path).
    2. **Box 0 Invariance:** Guarantee Box 0 metadata remains untouched and ahead of all dialogue records.
    3. **Non-Audio Clone + `DEC-07` Sentinel:** Clones Box `X` to `X+1` via the `StoryDocument` mutation API preserving `Actor`, minimal valid structure (`print` + `touch` + dummy segment metadata), unknown/interstitial commands, and breaker ownership while stripping audio/lip-sync commands (`vo`, `lip`, `voice_wait`, etc.) AND serializing empty dialogue using the exact **`DEC-07` / `DEF-01` single ASCII space sentinel (`" "`)**, never `""`.
    4. **Atomic Structural Undo & Identity Remapping:** Captures insertion in one atomic structural undo/rollback transaction and remaps selection, locks, and dependent UI state via stable record identity (not raw indices).
    5. **Verification Gate:** Must pass `tests/test_p3_s04_ast_mutations.py` (including sentinel-exact binary round-trip) AND live *Princess Connect! Re:Dive* verification on a real `.unity3d` bundle before acceptance.
  - **XUAT & Tier 2 Identity Coupling Lock:**
    - A continuation box with sentinel/empty JP has no immutable Japanese key and is **excluded** from `JP=EN` XUAT sync and `BackUp Translation` (explicitly documenting expected `DEC-19` `ineligible_box_count` status reporting so users are not misled).
    - Because cloning `X -> X+1` shifts all subsequent `box_ordinal` indices, `PA-04` must explicitly coordinate with (or be gated against) the Tier 2 durable identity contract (§4.5) so backup bindings are never silently shifted onto the wrong dialogue box.
  - **Abort Criterion:** Explicitly tagged experimental. If live target-game testing still freezes, cleanly abort/remove box-insertion UI and AST paths under the confirmed engine constraint.

---

### 4.5 `PA-05` — `XUAT Cache` 3-Category Provenance, `BackUp Translation` & Offline Translator Plugins

- **Right Drawer `MTL` Tab — `XUAT Cache` Card:**
  - **3-Category, 3-Color Provenance Pill** (replaces `Ready` / `en\Text`):
    | Source Category | Pill Text | Pill Colors (BG / FG) | Meaning |
    |---|---|---|---|
    | Active Game (`BepInEx\Translation\en\Text`) | Matched filename (e.g. `story_0000011.txt`) | Soft Green (`#DCFCE7` / `#166534`) | Live game translation file |
    | `BackUp Translation` (Misora inject backup) | `Misora Backup` *(category, not filename)* | Soft Blue (`#DBEAFE` / `#1E40AF`) | Misora system backup (not in game) |
    | `XUAT Cleanup Archive` (chunk or per-file) | `XUAT Archive` *(category, not filename)* | Warm Amber (`#FEF3C7` / `#92400E`) | Archived/cleaned entry (removed from game) |
    | Unmatched | `No match` | Neutral Gray (`#F1F5F9` / `#64748B`) | No match in active sources |
  - **3 Header Action Buttons (Left to Right):**
    1. **`[ 📄↗ Open File ]`** — opens the matched source `.txt` file directly (disabled on `No match`; optional right-click reveals folder in Explorer).
    2. **`[ ⚙ Config ]`** — jumps directly to `Options -> MTL & Offline Plugins -> XUAT Cache Source`.
    3. **`[ ↻ Refresh ]`** — reloads index and re-runs lookup.
  - **Dual-Hover Dynamic Tooltips (`DEC-03` Compliant):** Two independent single-box 350 ms tooltips — one on `[ 📄↗ Open File ]`, one on the provenance pill — each displaying full path, source category, and exact line number (e.g., `story_0000011.txt (line 42) — Active Game Translation`).
- **Candidate Discovery, Precedence, Conflict Policy & Isolation (Unambiguous Separation):**
  1. **Candidate Discovery (All Enabled Sources):** Inspect/index all enabled source categories (`Active Game`, `BackUp Translation`, `XUAT Cleanup Archive`) for same-key candidates so that both intra-category and cross-category value conflicts are reliably detected (never short-circuit candidate discovery before checking for conflicting values).
  2. **Presentation & Non-Conflicting Fallback Order:** Use `1. Active Game -> 2. BackUp Translation -> 3. XUAT Cleanup Archive` as the ordering for presenting candidates and as the fallback selection order **only when there is no value conflict** (e.g., only one distinct translation value exists across discovered candidates, or only one category matches).
  3. **Non-Silent Conflict Surfacing:** If differing translation values exist for the same key within one category OR across any categories, surface **all** differing candidates with explicit provenance (`category`, `file:line`) and require explicit user resolution — never silently discard a lower-priority candidate or auto-select by rank.
  4. **No Silent Overwrite:** Category precedence must never silently overwrite an existing candidate or resolve an actual value conflict.
  5. **Read-Only Isolation & Anti-Reingestion:** Backup and archive sources are strictly read-only during cache lookup and MUST live in excluded paths/extensions so active `XuatIndex` scanning never re-ingests cleanup archives or backups into game `Translation\en\Text`. Define file-mtime/SHA freshness invalidation when indexed files change on disk.
- **Gated Tier 2 Data Contract Prerequisite (`T-11` & `T-13` — Proposal-Only / Unauthorized):**
  - Before coding `BackUp Translation` (`T-13`) or durable cross-session Master Undo (`T-11`), a separate approved data-contract specification MUST resolve:
    1. **Storage & Schema Consistency:** Plain `JP=EN` XUAT-style backup files cannot encode positional/hash metadata (`(asset_id, box_ordinal, seg_idx, source_sha256)`). Explicitly decide between a structured sidecar/index store outside patched `.unity3d` vs pure `JP=EN` dictionary backup (and how original JP is recovered once `.unity3d` already holds translated text).
    2. **Fail-Closed Association & Drift (`F-GPT-07`):** Treat any hash/ordinal tuple as an integrity/freshness check only — never permission to guess a match. Define behavior for duplicate JP text, inserted/reordered boxes (`PA-04`), missing backups, and external bundle edits (`AUDIT-003/004`); **fail closed and surface a conflict on any ambiguity**.
    3. **Save Isolation (`DEC-18`, `DEC-19`, `DEC-21`, `T-12`):** Secondary `BackUp Translation` writes during Save/Inject must be atomic, must never corrupt or revert a verified primary `.unity3d` save, must leave `DEC-19` `_clearable_xuat_sets()` unchanged, and must respect `T-12` (no unmeasured zero-latency claims).
    4. **Restore vs Undo Distinction:** Clearly distinguish *Restore Original Source* from ordinary *Undo Edit*.
- **`Offline Translator Plugins` (`core/mtl_plugins/` standardized `translate(text, src, dst, config)` interface):**
  - **`Sugoi Translator (Local HTTP)`:** Localhost loopback HTTP adapter (default `127.0.0.1:14366`, compliant with `AUDIT-002`) + `[ Test ]`.
  - **`ATLAS V14 (32-bit Bridge)`:** Out-of-process 32-bit worker (`bridge\atlas32_helper.exe`) isolating 32-bit `AtleCont.dll` from 64-bit Python 3.12 Misora + `[ Browse ]` + `[ Test ]`. Requires a scoped `TECHNICAL_SPEC.md` / `DEC-*` subprocess exception amendment when authorized and MUST enforce a strict subprocess contract:
    - `subprocess` invoked with `shell=False` and validated executable path.
    - Explicit structured stdin/stdout or loopback JSON protocol.
    - Configurable per-request timeout and user cancellation.
    - Clean process-tree termination on cancel, timeout, or app exit (no orphan 32-bit helpers).
    - Strict schema/encoding output validation, graceful error handling, and secret-safe logging.
  - **`Custom Offline Plugin (CLI / HTTP)`:** Extensible adapter for SakuraLLM, NLLB, LEC, or custom local scripts under the same `shell=False` / loopback safety rules + `[ Configure... ]`.
  - **`Online / API Engines`:** Compact toggles (`Google`, `DeepL API`, `OpenAI / Local LLM`) + `[ Configure API... ]` preserving `AUDIT-002`.

---

### 4.6 `PA-06` — Symmetric 4-Scope `Find & Replace`, 4-Stage Pre-Scan & Box 0 Protection (`T-17` / `T-18` / `T-19`)

- **Symmetric 4-Scope Target Contract (Same Target Sets for BOTH Find and Replace; Find Is Strictly Read-Only):**
  Explicitly resolves the existing `current` scope asymmetry between `SearchReplaceMixin.on_start_search()` and `on_replace_all()`. Across all four scopes, **Find is strictly read-only**; document mutation and undo transactions apply **only to Replace**:
  1. **`Current File` *(default)*:** Active document in memory (including live dirty/unsaved buffer). **Find** is read-only; **Replace** performs instant in-memory mutation via the document API + undo.
  2. **`Opened Files`:** All currently open documents in memory (using live dirty/unsaved buffers, **not** stale disk copies). **Find** is read-only; **Replace** mutates in-memory documents via the document API + undo (does **not** write directly to disk).
  3. **`Selected Folder`:** Recursive/filtered candidate scan of the user-chosen folder (excluding backup/non-target directories). **Find** is read-only; **Replace** follows the 4-stage pre-scan and bulk disk-write conflict policy below.
  4. **`Whole Game ⚠`:** Candidate scan across the configured Game Story/Translation Root, strictly preserving `BepInEx/plugins/` and `BepInEx/config/` exclusions. **Find** is read-only; **Replace** follows the 4-stage pre-scan and bulk disk-write conflict policy below.
- **4-Stage `T-17` Pre-Scan Pipeline (Ordered, Non-Blocking):**
  1. **Stage 1 — Lightweight Candidate Enumeration:** Fast path listing to produce file-count estimates without reading full file contents.
  2. **Stage 2 — `Confirm Broad Replace All` Warning Dialog:** Shown before scanning `Whole Game` or large `Selected Folder`, displaying amber warning banner, `Operation Summary` (`Find -> Replace` + active flags), 4 radio scope options + `[ Browse... ]` for immediate narrowing, and safety indicators.
  3. **Stage 3 — Cancellable Content Scan / Preview (`[ Scan & Preview First ]`):** Background worker scanning immutable snapshots (`test_bugfix_w2a`) with safe cancellation and result preview.
  4. **Stage 4 — Explicit Confirmation Before Disk Writes (`[ Proceed with Replace All ]`):** No disk mutations occur until explicitly confirmed.
- **Bulk Disk-Write Conflict Policy (`DEC-18`, `DEC-21`, `AUDIT-003/004`):**
  - For disk-backed multi-file Replace (`Selected Folder` / `Whole Game`), use a **fail-closed bulk policy**: if a target file is externally modified or `stale_disk_diverged`, **skip that file and record it in a post-run provenance report** (no per-file modal storm, never silent overwrite).
  - Safety backups (`[✓] Auto-create safety backups before writing disk files`) execute inside the existing 7 atomic-write gates + `.bak` preflight order, and `[✓] Automatically skip Translation-Locked boxes` remains enforced.
- **Box 0 & Existing Regression Parity (`BUGFIX-W1B`, `BUGFIX-W2A`, `T-19`):**
  - **`[✓] Include Box 0` (Find / Selection Scope ONLY by Default):** Preserves `tests/test_bugfix_w1b_replace_undo_save_kernel.py::test_03_replace_next_guards_box0_active` — ordinary `Replace Next` / `Replace All` MUST continue refusing to mutate Box 0 metadata. Any future opt-in Box 0 Replace mutation would require a separate `MetadataDelta` undo design and explicit `W1B` contract amendment.
  - **`T-19` `Select All` Box 0 Inclusion:** Including Box 0 in `Select All` / `Select Boxes` selection/navigation NEVER grants implicit permission to mutate Box 0 metadata during Replace.
  - Preserve all `test_bugfix_w1b` (multi-segment boundary, reparse-failure dirty state, lock skip, backup/divergence guards) and `test_bugfix_w2a` (immutable background snapshots, empty unsaved buffers, safe cancellation, guarded navigation) contracts.

---

## 5. Recommended Delegation Split (When Individual Slices Are Authorized)

| Slice | Focused Headless PRs (ChatGPT) | Local Windows 11 / 125% DPI Verification (Antigravity) |
|---|---|---|
| **`PA-01`** | Menu consolidation (`ChromeMixin`), handler wiring, headless shortcut/state tests | 4-row adaptive ribbon geometry, additive `assets/icons/` 100%/125% DPI, ruler-corner `Select Box` + fallback, `T-08b` `M-1`/`M-2` QA |
| **`PA-02`** | Tier 1 snapshot model, `transform_raw_text` hook + fallback tests, bottom-dock state logic | `pyw` boot/crash tests (`DEC-05`), `Dual View` Tk PanedWindow + `_AllScriptPoolCard` scroll perf, `Options & Settings` modal DPI |
| **`PA-03`** | Preset `★ 0` / `1..5` persistence, empty-header parity, Quick Launch URL validation | Right Drawer layout, icon alignment, Windows default-browser launch |
| **`PA-04`** | `StoryDocument` non-audio clone helper (`DEC-07` sentinel `" "`), `index <= 0` guard, structural undo + `test_p3_s04_ast_mutations` | Live *Princess Connect! Re:Dive* client test with real `.unity3d` bundle (sole accept/abort gate) |
| **`PA-05`** | `core/mtl_plugins/` interface, 3-category XUAT fallback/conflict engine, `AUDIT-002` guard, subprocess unit tests | Real `Sugoi` (`127.0.0.1:14366`) & 32-bit `ATLAS` (`AtleCont.dll`) lifecycle/termination + live XUAT folder smoke test |
| **`PA-06`** | Symmetric 4-scope Find/Replace engine, 4-stage `T-17` pipeline, fail-closed bulk conflict tests, `W1B`/`W2A` parity | `Confirm Broad Replace All` modal UX & live cancellation responsiveness on large real game folders |
