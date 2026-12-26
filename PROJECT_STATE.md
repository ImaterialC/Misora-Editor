# Misora — Current Project State

**Snapshot:** 2026-12-26 · `v1.5.2` Audit Hardening Wave B (baseline `main@add947e1`; delivered merge recorded in Milestones).
**Version authority:** root `__init__.py` (`1.5.2`). Latest public release remains **`1.5.0`** (`DEC-30`); code merges advance compact `+1` (`DEC-31`). Next planned target: **`v1.5.3+`** (Misora Auto Story CLI).

## Current architecture

- The 13-slice `DEF-10` UI decomposition and Package A through `PA-05b` are complete. `MisoraApp` remains the single `tk.Tk()` root with nine mixins. Model, AST, undo and persistence kernels remain in their established owners. See [Architecture Map](docs/architecture/ARCHITECTURE.md) and [Technical Spec](docs/specs/TECHNICAL_SPEC.md).
- Track 1 (`66a91bfd`) delivers active-font `54d` calibration, per-file cross-box Undo/Redo (`MAX_HISTORY = 200`), EOF sentinel clamping on selection/copy/cut, and eager Win32 `CF_UNICODETEXT` cross-instance clipboard (`core/win_clipboard.py`).
- Track 2 (`5d6df2ad`) completes `WISH-08`, `WISH-01`, and `WISH-07`: PA-04 graduated after 2026-12-25 live *Princess Connect! Re:Dive* sign-off; artificial-box delete, SHA-256 persistence, five-tier ruler (`core/ruler_tiers.py`), and Smart Auto Word Wrap are covered in [Technical Spec](docs/specs/TECHNICAL_SPEC.md). PA-05a provides read-only XUAT cache provenance and bounded conflict review; PA-05b provides static offline translator plugins, loopback HTTP and the supervised 32-bit ATLAS bridge. Issue #46 / `DEC-26` added render-only dual-backend MeCab furigana. Native Win32 worker containment governs lifecycle, without providing a security sandbox.
- `MTL-RUNTIME-01` (PR #52) hardened XUAT diagnostics, per-engine refresh isolation, offline readiness and Search highlights. `MTL-UX-01` (PR #54 / `DEC-28`) permits non-blocking regular-file decode skips while preserving fail-closed path checks, adds Sugoi/YOJET compatibility and safe ATLAS auto-detection, and unifies MTL settings and drawer status.
- `LIPSYNC-01` (merge `f77c983c`) added LipSyncOthersData core I/O and shared MonoBehaviour TypeTree handling. `LIPSYNC-02` (PR #66) integrated desktop editing, undo, save and search fallback. `SUB-01` (PR #65) added SubtitleData model, TypeTree I/O, codecs, undo and search. `SUB-02` (PR #67) added the dedicated subtitle workspace, script interchange and guarded drag-and-drop import.
- Historical `GLOSS-01/02` (PRs #50/#56) and `STORY-BATCH-01` (PR #57) introduced v3 glossary assistance and headless batching. `GLOSS-V4-01` (PR #68) introduced the shared pure-stdlib native v4 core, read-only catalogue and unit DB access, masking and offline replay. `GLOSS-V4-ADV` (PR #69) moved the ADV CLI to v4 and retired `core/story_batch/`, superseding `DEC-29`. `GLOSS-V4-DESKTOP` (PR #70) moved Desktop to v4, retired v3 and superseded `DEC-27`. Desktop remains default-off with read-only directory selection, in-memory document-bound sparse sessions and armed XU003 write guards.
- Story workflow evolved through read-only inventory and local/ZIP/Web routes (PRs #58–#60), desktop integration (PR #61), recursive discovery and Auto/Misora targeting (PR #62), and the research ledger (PR #63). PR #64 retired the desktop dialog in favor of the unmasked Story CLI v2 worker protocol. CLI Track 2 (PR #71) extended native v4 workflows to LipSyncOthers and movie subtitles, preserving source addressing, separators and exact float32 timings.
- PR #72 restored the persistent Mimi-style Story CLI launcher, portable path discovery and native pickers, one-click Collect & Apply and Undo Last Apply, and the offline dashboard. Agent/ZIP jobs carry the standalone self-auditing worker. Lore-first packets resolve unambiguous active speakers and keep ambiguous or composite labels unvoiced unless explicitly attributed with a bound digest. The CLI retains receipt ownership checks and offline replay.
- Track 3 (`417c40f0`) adds a reviewed Inject flow for one document or all dirty open documents, validated `RedirectedResources` destination resolution, destination backups and SHA-256-bound registry updates. `Ctrl+Shift+S` opens Inject; `Ctrl+Alt+S` saves in-place.
- Track 4 (`40033c80`) adds first-run setup, CDN configuration in Paths & Folders, reviewed workspace bundle import and Opened Files keyboard navigation. Native 125% DPI and Explorer drag-and-drop sign-off remain pending. See [Milestones](docs/project/MILESTONES.md) and [Manual QA](docs/project/MANUAL_QA.md).
- Track 5 (`df257c4b`) adds Excel-like All Script range selection (`Shift+Up/Down`, `Shift+Click`, `<Escape>`) with 4-state WCAG card palettes (`WISH-09` / `T-10`), Windows DWM dark title bars (`core/win_chrome.py`) and flat `clam` `ttk.Scrollbar` theming across UI surfaces (`WISH-10`), and right-aligned window title versions (`WISH-11`).

## Latest verification snapshot

- **Track 5 baseline (`main@df257c4b`):** Step A passed (232 tracked Python files), Step D passed (43 suites: 461 PASS / 2 SKIP / 0 FAIL / 0 ERROR), Live Windows Tk passed (6 suites: 36/36 PASS), and N-4 `CHECK PASS` at indexed revision `bfa156ff`.
- **`v1.5.0` Release Cut gate:** Step A passed (234 tracked Python files); Rule 22, 4-module runtime version parity and Step B passed. Step D passed (43 suites, 461 PASS / 2 SKIP / 0 FAIL / 0 ERROR). Live Windows Tk passed (9 suites, 62 PASS / 0 SKIP / 0 FAIL / 0 ERROR). PRE/POST bytecode count remained 106. N-4 regeneration and parity follow the source commit.
- Hosted headless checks exclude live Tk/DPI, licensed ATLAS, local MeCab dictionaries and proprietary bundle fixtures. Native Windows 125% visual checks and live game-client gates remain in [MANUAL_QA.md](docs/project/MANUAL_QA.md).

## Active work state

- Feature Freeze remains active for `PA-05b2`, `PA-05c`, `PA-06`, `Q-18`, and deferred `T-14` automated ZIP/EXE packaging. Each needs a separate charter and explicit Project Lead GO. `PERF-01` / `T-12` remains deferred.
- `PA-04` is graduated. `PA-05c` remains parked/frozen and still requires separate Project Lead authorization. `SUB-02` live subtitle playback verification is pending. `Track 4`, Issue #46, `PA-05a`, and Desktop Glossary v4 native Windows 125% OS DPI checks remain open.
- `T-08b` remains ACTIVE pending formal M-1/M-2 sign-off. `T-16` remains ACTIVE — REPRO NEEDED. See [BUGS.md](docs/project/BUGS.md) and [MANUAL_QA.md](docs/project/MANUAL_QA.md).
- Next queued roadmap target: **`v1.5.3+`** (Misora Auto Story CLI enhancements; roadmap presence is not implementation authorization). Proposals live in [FEATURES.md](docs/project/FEATURES.md), test caveats in [TEST_DEBT.md](docs/project/TEST_DEBT.md), and completed engineering in [MILESTONES.md](docs/project/MILESTONES.md). Docs-only and N-4 commits do not increment `__version__` (`DEC-31`).

## How to start an AI task

Read `AGENTS.md` → this file → [Context Router](docs/ai/CONTEXT_ROUTER.md) → one relevant topic document → exact source and focused tests. Do not bulk-read changelogs or archives.
