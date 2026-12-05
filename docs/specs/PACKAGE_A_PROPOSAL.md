# Package A — UI/UX Redesign & Translation Workflow Proposal (`PA-01`..`PA-06`)

**Status:** `TENTATIVE PROPOSAL` (Visual Alignment Complete — NOT blanket implementation authorization)  
**Baseline:** `main@d458177120af58a29e058d697a882cab9c7e50b9` · internal code `1.4.15.38` · `2026-12-06`  
**Release Authority:** Latest public release remains `1.4.15`; `v1.5.0` remains `CANCELLED / NOT RELEASED`.  
**Linked Ledger Items:** `T-08`, `T-08b` (snapped half-screen M-1/M-2), `T-11` (Original Data / Raw Text), `T-17` (Broad Replace All pre-scan warning), `T-18` (Current File Replace scope), `T-19` (Select All Box 0 inclusion).

---

## 1. Governance & Visual Alignment Protocol

Every slice in Package A (`PA-01` through `PA-06`) obeys these mandatory rules:

1. **Staged Execution (One Cohesive Slice per PR):** Package A is implemented incrementally across six isolated PRs, never bundled into a single large PR. Each slice requires explicit Project Lead sign-off before coding starts.
2. **Explicit Restatement per Proposal:** Whenever a slice is proposed or revised, all UI elements, states, and edge-case behaviors must be restated explicitly rather than relying on implicit assumptions.
3. **Scoped Visual Mockups Before Coding:** Every UI/UX proposal or revision requires focused visual mockup(s) scoped strictly to the component(s) changing (not necessarily the entire window). When a slice spans multiple areas (e.g., side drawer + modal dialog), generate separate focused mockups for each component.
4. **3-Way Post-Coding Verification:** After implementing a slice on Windows 11 / Python 3.12, compare **Written Proposal <-> Project Lead Mental Model <-> Actual Tkinter Screenshot** before advancing to the next slice.
5. **Unified Icon Asset Pack (`assets/icons/`):** Replace mixed legacy icon artwork with a consistent flat vector line-art PNG icon set (transparent background, crisp at 100% and 125% DPI) distinguishing Text actions (dark neutral icons) from Box actions (deep-purple icons).
6. **Core Invariants Preserved:** Maintain `DEC-08`, `DEC-17`, `DEC-18`, `DEC-19`, `DEC-20`, `DEC-21`, `DEC-23`, `AUDIT-002`, `AUDIT-003`, `AUDIT-004`, `AUDIT-007`, BOM-safe compile, `0` new `.pyc` files, cross-platform GitHub Actions CI (`TD-04`), and N-4 symbol index parity.

---

## 2. Slice Roadmap Overview (Tentative)

| Slice | Scope Summary | Priority / Risk |
|---|---|---|
| **`PA-01`** | 6-item Menu Bar + 4-row Adaptive Ribbon + Always-On `Select Box` Ruler Corner + Narrow Snap Icon Rails (`T-08` / `T-08b`) | **First** — unblocks active P2 defect `T-08b` (M-1/M-2) |
| **`PA-02`** | Unified 4-Tab Bottom Dock (`Raw Commands` / `Raw Text` / `Quick Edit` / `Debug Console` + `Pop-out`) + Windowless Launcher (`pyw`) + Adaptive `[ Dual ]` CAT Split View + Centralized `Options & Settings` Dialog (`Appearance / Customize` moved out of Right Drawer) | Medium — layout & dialog reorganization |
| **`PA-03`** | Right Drawer Translation-Only Focus + Always-Visible `AI Prompt` Tab (`[★ 0] [1..5]`, `Quick Launch` Web + `Local AI`) | Low risk, high daily translator value |
| **`PA-04`** | Experimental `Insert Box` (Clone Box `X -> X+1`, non-audio) & Removal of `New Box` | **Experimental** — isolated PR for clean revert/removal if in-game freeze persists |
| **`PA-05`** | `XUAT Cache` 3-Category / 3-Color Provenance + `BackUp Translation` + Offline Translator Plugin Architecture (`Sugoi`, `ATLAS` 32-bit Bridge, Custom Offline) | Modular backend + MTL drawer upgrade |
| **`PA-06`** | 4-Scope `Find & Replace` Bar + `Confirm Broad Replace All` Pre-Scan Dialog + `Select All` Box 0 Inclusion (`T-17` / `T-18` / `T-19`) | Independent safety & search UX slice |

---

## 3. Detailed Slice Specifications (Tentative)

### `PA-01` — Menu Bar (6 Items), 4-Row Adaptive Ribbon & `T-08b` Narrow Snap Layout

- **Main Menu Bar (6 items, replacing 11):** `File | Edit | View | Tools | Options | Help`
  - `Find & Replace` (`Ctrl+F` / `Ctrl+H`) moves under `Edit`.
  - Panel visibility toggles and view modes consolidate under `View`.
  - `Kyouka Connection` (formerly `Datamine`) moves under `Tools` alongside XUAT/batch utilities.
  - `Appearance / Customize`, `Paths & Folders` (formerly `Folders & Files`), `MTL & Offline Plugins`, `AI Quick Launch`, and `Debug & Console` consolidate under `Options`.
- **Center Column Calibration (`54d x 3`):** All four ribbon rows are calibrated to the `54d` dialogue width with zero horizontal overflow at `768px` / `960px` @ `125%` DPI:
  - **Row 1 (Mode, Fixed Nav, Metrics):** Far-left frameless lock indicator (`🔓`/`🔒`) + segmented toggle `[ Dialogue | All Script ]` + `[ ◫ Dual ]` toggle (wired in `PA-02`) + center fixed-position `[ < Prev ]  Box X / N  [ Next > ]` (never shifts horizontally) + right-aligned pill `27/54d · 2/3L`. Removes the clipped ribbon `Select Box` checkbox, redundant view label, and ribbon `MTL`/`AI` buttons.
  - **Row 2 (Dialogue Context — Exact Left-to-Right Order):**
    1. `Actor:` dropdown (`[ ??? ▾ ]`, renamed from `Speaker` to eliminate ambiguity with voice icon).
    2. `[ 📌 ]` Pin button immediately to the right of the `Actor` dropdown (BEFORE the voice cue badge).
    3. Voice Cue badge with speaker volume icon (`🔊`, replacing melody note): `[ 🔊 vo_adv_... (N segs) ]`, auto-ellipsized with full value in tooltip.
  - **Row 3 (Edit Toolbar — 11 Buttons in 3 Divider-Separated Clusters, Adaptive Option A):**
    - **Text Cluster (4, white surface, dark-gray icons):** `Select All`, `Copy`, `Cut`, `Paste`.
    - **Box Cluster (5, soft-lavender surface, deep-purple icons):** `Select Boxes`, `Cut Box`, `Copy Box`, `Insert Box` (experimental in `PA-04`), `Replace Box`.
    - **History Cluster (2, white surface):** `Undo`, `Redo`.
    - **Adaptive Option A:** Displays **icon + compact label** when window width is wide; automatically collapses to **compact icon-only (`~26x26px`) + full tooltip** on narrow/snapped widths so all 11 actions remain visible without clipping.
  - **Row 4 (Insert Attribute & NGUI Formatting):**
    - Far left: `[ 👤 Player ]` (person icon + label `Player`, NO `{0}` text on the button; tooltip documents `{0}`/`{playername}` insertion), separated by vertical divider `|`.
    - NGUI group: active color swatch + `[ Color ] [ Grad ] [ ⌫ Clear ] | [ Ruby ] [ B ] [ I ] [ U ] [ S ] [ Sub ] [ Sup ] [ Size ]`.
- **Always-On `Select Box` Checkbox Placement:**
  - Placed inside the empty gutter corner at the **far left of the horizontal `54d` ruler**, directly above line numbers `1`, `2` and immediately adjacent to the dialogue text (zero ribbon space consumed; mirrors card checkboxes in `All Script`). Optional subtle purple border highlight on active editor when checked.
- **Narrow / Snapped Half-Screen Responsive Guard (`T-08b` M-1/M-2):**
  - Left navigation panel (`Files`, `Search`) and Right drawer (`MTL`, `AI Prompt`, `Glossary`) auto-collapse into sleek `~32px` vertical icon rails (`>` / `<`) below the width threshold, opening/closing without ribbon buttons.
  - Compact status footer (`XUAT: 212k · Ready` | `[✓] Sync XUAT on Save` | `Revert Box` | `Save / Patch`) prevents text truncation.

---

### `PA-02` — Unified Bottom Dock, Windowless Launcher, `Dual View` CAT Mode & `Options & Settings`

- **Unified Bottom Dock (4 Tabs):** `Raw Commands` | `Raw Text` *(Read-Only)* | `Quick Edit` | `Debug Console`
  - `Quick Edit` is adaptive: active/visible in `All Script` mode; hidden or disabled in `Dialogue` mode to eliminate duplication with the primary dialogue editor directly above it.
  - Right-side tab bar controls: `[ ↗ Pop-out ]` (detaches `Debug Console` into a standalone `Toplevel` window, re-docking cleanly on close) and `[ v ]` collapse chevron.
- **`Debug Console` & Windowless Windows Launch:**
  - In-app filter bar (`[ All | INFO | WARN | ERROR ]`, `Filter logs...`, `[ Pause ]`, `[ Clear ]`, `[ Copy ]`, `[ Open Log ]`).
  - Update `misora.bat` to launch via `pyw -3.12` / `pythonw` so no black Windows terminal window appears at runtime (Python cannot safely close an attached console without terminating the app). All logs and `stderr` route into `Debug Console` and the session log file.
- **`Raw Text` (Original Data / Master Undo + Display Plugin Hook — `T-11`):**
  - **Layer 1 (Immutable Snapshot / Master Undo):** Captures original Actor + Dialogue on load (paired with `BackUp Translation` when available) so `[ ↺ Restore ]` always reverts cleanly to unaltered source data.
  - **Layer 2 (Render-Only Display Plugin Hook):** Exposes `transform_raw_text(text, context)` with selector `[ Original | MeCab | ... ]` for furigana/tokenization rendering without ever mutating the Master Undo snapshot; falls back gracefully to plain original text if MeCab is absent.
- **Adaptive `[ ◫ Dual ]` CAT Split View (`Dialogue` & `All Script`):**
  - On wide screens with `Dual` ON, splits the center workspace side-by-side into **Left (`Original / Raw Text`, pale lavender read-only, `[ MeCab ▾ ]`, `[ ↺ Restore ]`) | Right (`Translation Editor 54d`, pure white editable + ruler + `Select Box` gutter checkbox)**.
  - In `All Script` + `Dual`, displays a sticky paired column header (`Original / Raw Text` | `Translation Editor 54d x 3`) over horizontal paired CAT cards (`[ ] 🔓 BOX #00X — Actor 🔊 vo_...` with Left JP / Right EN and `[ ↺ Restore ]` or `Locked` indicator).
  - While `Dual` is ON, the bottom dock hides the `Raw Text` tab to prevent duplication; when `Dual` is OFF or window width narrows (`T-08b`), `Raw Text` seamlessly returns to the bottom dock tab.
- **Centralized Modal `Misora — Options & Settings` Window (`Options` menu):**
  - 5 sidebar categories:
    1. **`Appearance / Customize`** *(moved OUT of Right Drawer)* — Theme presets, 4 color swatches (`Panel BG`, `Editor BG`, `Accent`, `Text`), `Dialogue Font` (`Global (Nunito Bold)`, `JP`, custom local folder + `[ Fonts Folder... ]`), `Dialogue` / `Raw` / `UI` font sizes, and `Live Preview` (JP + EN).
    2. **`Paths & Folders`** — Project/Game Root, Translation Root, Backup folders.
    3. **`MTL & Offline Plugins`** — Detailed in `PA-05`.
    4. **`AI Quick Launch`** — Editable URLs for Web AIs and `Local AI` (`localhost`).
    5. **`Debug & Console`** — Log settings and Pop-out Debug Window launcher.

---

### `PA-03` — Right Drawer Translation-Only Focus & `AI Prompt` Tab

- **Right Drawer Tabs (Translation Assistant ONLY):** `[ MTL ] [ AI Prompt ] [ NGUI Glossary ] [ > ]` (`Customize` removed).
- **`AI Prompt` Panel Layout (Top to Bottom):**
  1. **Uniform Preset Row:** Six equal-width compact buttons using consistent icon+number styling: **`[ ★ 0 ]`** (Default), **`[ 1 ]`**, **`[ 2 ]`**, **`[ 3 ]`**, **`[ 4 ]`**, **`[ 5 ]`**, plus a subtle **`[ ↺ ]` Reset Default** icon button (`1–5` auto-persist to prefs; `★ 0` restores built-in default on reset).
  2. **Always-Visible Prompt Header Textbox:** Displays the full editable header including separator template (`=========================`). Leaving the box empty behaves identically to plain Copy All Script (zero hidden toggle state).
  3. **Primary Copy Action:** Full-width deep-purple button **`Copy All Script + Prompt to Clipboard`**.
  4. **Quick Launch Row:** Small header `Quick Launch` with `[ ⚙ ]` URL config icon and 5 uniform icon buttons: **`ChatGPT`**, **`Gemini`**, **`Claude`**, **`Qwen`**, and **`Local AI`** (`localhost`), opening configured URLs in the default browser.
  5. **Compact Usage Tip Box:** Small-font guidance explaining the first-message `★ 0` (Default) -> follow-up Preset `1` (empty/simple) workflow.

---

### `PA-04` — Experimental `Insert Box` (Clone `X -> X+1`) & Removal of `New Box`

- **Remove `New Box`:** Confirmed to cause in-game freeze due to empty command/bytecode records.
- **Experimental `Insert Box` (Isolated PR):**
  - Purpose: split overflowing translations (`> 54d x 3`) into a continuation dummy message box.
  - **Restriction:** Cannot insert above Box 1 (cannot displace original Box 1 downward).
  - **Behavior:** Clones Box `X` to `X+1` preserving `Actor` and valid minimal non-audio structure (`print` with empty dialogue + `touch` + dummy segment metadata) while **stripping audio and lip-sync commands** (`vo`, `lip`, `voice_wait`, etc.) to avoid Unity ADV voice-wait soft-locks.
  - **Abort Criterion:** Explicitly tagged experimental. If live game testing still freezes, remove all box-insertion UI/AST paths cleanly under the confirmed game-engine constraint.

---

### `PA-05` — `XUAT Cache` 3-Category Provenance, `BackUp Translation` & Offline Translator Plugins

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
  - **Dynamic Tooltips (Dual Hover Target):** Hovering **either** the `[ 📄↗ Open File ]` button **or** the filename/category pill displays full path, source category, and exact line number (e.g., `story_0000011.txt (line 42) — Active Game Translation`).
- **`Options -> MTL & Offline Plugins`:**
  - **`XUAT Cache Source`:**
    - `Active Folder: ...\BepInEx\Translation\en\Text` + `[ Browse... ]` + `[ Reload Index ]`.
    - `[✓] Include XUAT Cleanup Archive (read-only fallback)` + `Archive: ...\xuat_removed_archive`.
    - `[✓] Include BackUp Translation (inject backup, read-only)` + `Backup: ...\backup_translation` + `[ Browse... ]`. *(Master backup written in XUAT `JP=EN` format during story Save/Inject.)*
  - **`Offline Translator Plugins` (`core/mtl_plugins/` standardized `translate(text, src, dst, config)` interface):**
    - **`Sugoi Translator (Local HTTP)`:** Localhost loopback HTTP adapter (default port `14366` on `127.0.0.1`, compliant with `AUDIT-002`) + `[ Test ]`.
    - **`ATLAS V14 (32-bit Bridge)`:** Out-of-process 32-bit CLI/HTTP helper (`bridge\atlas32_helper.exe`) isolating 32-bit DLLs (`AtleCont.dll`) from 64-bit Python 3.12 Misora + `[ Browse ]` + `[ Test ]`.
    - **`Custom Offline Plugin (CLI / HTTP)`:** Extensible adapter for SakuraLLM, NLLB, LEC, or custom local scripts + `[ Configure... ]`.
  - **`Online / API Engines`:** Compact toggles (`Google`, `DeepL API`, `OpenAI / Local LLM`) + `[ Configure API... ]` preserving `AUDIT-002` fail-closed non-loopback HTTP API key protection.

---

### `PA-06` — 4-Scope `Find & Replace`, Pre-Scan Warning & Box 0 Inclusion (`T-17` / `T-18` / `T-19`)

- **Enhanced `Find & Replace` Bar:**
  - 4 explicit scope pills: **`Current File`** *(default, instant in-memory)*, **`Opened Files`**, **`Selected Folder`**, **`Whole Game ⚠`**.
  - Rows: `Find` + `[ Find ]` / `[ Find Prev ]`; `Replace` + `[ Replace ]` / `[ Replace All ]`.
  - Options strip: `[✓] Match Case`, `[ ] Regex`, `[ ] Ignore Whitespace`, **`[✓] Include Box 0`** *(default ON)*, plus live match/locked-skip summary pill.
- **Pre-Scan Warning Dialog (`Misora — Confirm Broad Replace All` — `T-17`):**
  - Triggered **before scanning** broad scopes (`Whole Game` or large `Selected Folder`) to prevent unexpected UI freezes or accidental disk writes.
  - Displays amber warning banner, `Operation Summary` (`Find -> Replace` + all active flags), 4 radio scope options with file-count estimates and `[ Browse... ]` for immediate narrowing, safety indicators (`Auto-create safety backups`, `Automatically skip Translation-Locked boxes`), and footer actions `[ Cancel ]`, **`[ Scan & Preview First ]`**, and **`[ Proceed with Replace All ]`**.
- **`Select All` Box 0 Default (`T-19`):** `Select All` includes Box 0 metadata by default, coordinated with `Select Boxes` selection semantics.
