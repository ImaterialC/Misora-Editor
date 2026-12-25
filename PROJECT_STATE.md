# Misora — Current Project State

**Snapshot:** 2026-12-25 · `main@95d81e07892aa2f33c64138f2b0add8d39ce8201` (post-PR #72) · internal code `1.4.15.38`.
**Version authority:** root `__init__.py`. Latest public release remains `1.4.15`. `v1.5.0` remains `CANCELLED / NOT RELEASED / promotion not authorized` (DEC-01A).

## Current architecture

- The 13-slice `DEF-10` UI decomposition and Package A through `PA-05b` are complete. `MisoraApp` remains the single `tk.Tk()` root with nine mixins. Model, AST, undo and persistence kernels remain in their established owners. See [Architecture Map](docs/architecture/ARCHITECTURE.md) and [Technical Spec](docs/specs/TECHNICAL_SPEC.md).
- Track 2 completes `WISH-08`, `WISH-01`, and `WISH-07`: PA-04 graduated after 2026-12-25 live *Princess Connect! Re:Dive* sign-off; artificial-box delete, SHA-256 persistence, five-tier ruler, and Smart Auto Word Wrap are covered in [Technical Spec](docs/specs/TECHNICAL_SPEC.md). PA-05a provides read-only XUAT cache provenance and bounded conflict review; PA-05b provides static offline translator plugins, loopback HTTP and the supervised 32-bit ATLAS bridge. Issue #46 / `DEC-26` added render-only dual-backend MeCab furigana. Native Win32 worker containment governs lifecycle, without providing a security sandbox.
- `MTL-RUNTIME-01` (PR #52) hardened XUAT diagnostics, per-engine refresh isolation, offline readiness and Search highlights. `MTL-UX-01` (PR #54 / `DEC-28`) permits non-blocking regular-file decode skips while preserving fail-closed path checks, adds Sugoi/YOJET compatibility and safe ATLAS auto-detection, and unifies MTL settings and drawer status.
- `LIPSYNC-01` (merge `f77c983c`) added LipSyncOthersData core I/O and shared MonoBehaviour TypeTree handling. `LIPSYNC-02` (PR #66) integrated desktop editing, undo, save and search fallback. `SUB-01` (PR #65) added SubtitleData model, TypeTree I/O, codecs, undo and search. `SUB-02` (PR #67) added the dedicated subtitle workspace, script interchange and guarded drag-and-drop import.
- Historical `GLOSS-01/02` (PRs #50/#56) and `STORY-BATCH-01` (PR #57) introduced v3 glossary assistance and headless batching. `GLOSS-V4-01` (PR #68) introduced the shared pure-stdlib native v4 core, read-only catalogue and unit DB access, masking and offline replay. `GLOSS-V4-ADV` (PR #69) moved the ADV CLI to v4 and retired `core/story_batch/`, superseding `DEC-29`. `GLOSS-V4-DESKTOP` (PR #70) moved Desktop to v4, retired v3 and superseded `DEC-27`. Desktop remains default-off with read-only directory selection, in-memory document-bound sparse sessions and armed XU003 write guards.
- Story workflow evolved through read-only inventory and local/ZIP/Web routes (PRs #58–#60), desktop integration (PR #61), recursive discovery and Auto/Misora targeting (PR #62), and the research ledger (PR #63). PR #64 retired the desktop dialog in favor of the unmasked Story CLI v2 worker protocol. CLI Track 2 (PR #71) extended native v4 workflows to LipSyncOthers and movie subtitles, preserving source addressing, separators and exact float32 timings.
- PR #72 restored the persistent Mimi-style Story CLI launcher, portable path discovery and native pickers, one-click Collect & Apply and Undo Last Apply, and the offline dashboard. Agent/ZIP jobs carry the standalone self-auditing worker. Lore-first packets resolve unambiguous active speakers and keep ambiguous or composite labels unvoiced unless explicitly attributed with a bound digest. The CLI retains receipt ownership checks and offline replay.

## Latest verification snapshot

- **PR #72 audited head** `8a9026c0`: [hosted headless run #51517941817](https://github.com/ImaterialC/Misora-Editor/actions/runs/51517941817) succeeded on Ubuntu and Windows Python 3.12 with 43 suites; [mirror run #51517942346](https://github.com/ImaterialC/Misora-Editor/actions/runs/51517942346) succeeded. The recorded local run was 433 PASS / 2 SKIP. This evidence applies to the audited PR head.
- **Post-merge main** `95d81e07`: [hosted run #51518151549](https://github.com/ImaterialC/Misora-Editor/actions/runs/51518151549) failed N-4 on both platforms before Step D. The indexed source revision still names pre-squash `4f647fe5`. The [mirror run #51518152176](https://github.com/ImaterialC/Misora-Editor/actions/runs/51518152176) succeeded. The index revision needs a separately authorized regeneration. DOCS-12 local Windows / Python 3.12 verification ran all 43 suites with 433 PASS / 2 SKIP / 0 FAIL / 0 ERROR; N-4 still fails on the revision mismatch and no new bytecode was found.
- Hosted headless checks exclude live Tk/DPI, licensed ATLAS, local MeCab dictionaries and proprietary bundle fixtures. PR #72 recorded disposable real-CDN pilots and offline DB-removal apply. Native Windows 125% visual checks and live game-client gates remain in [MANUAL_QA.md](docs/project/MANUAL_QA.md).

## Active work state

- Feature Freeze remains active for `PA-05b2`, `PA-05c`, `PA-06` and `Q-18`. Each needs a separate charter and explicit Project Lead GO. `PA-05c` also depends on live `PA-04` client verification. `PERF-01` / `T-12` remains deferred.
- `PA-04` is graduated. `PA-05c` remains parked/frozen and still requires separate Project Lead authorization. `SUB-02` live subtitle playback verification is pending. Issue #46, `PA-05a` and Desktop Glossary v4 native Windows 125% OS DPI checks remain open.
- `T-08b` remains ACTIVE pending formal M-1/M-2 sign-off. `T-16` remains ACTIVE — REPRO NEEDED. See [BUGS.md](docs/project/BUGS.md) and [MANUAL_QA.md](docs/project/MANUAL_QA.md).
- Proposals live in [FEATURES.md](docs/project/FEATURES.md), test caveats in [TEST_DEBT.md](docs/project/TEST_DEBT.md), and completed engineering in [MILESTONES.md](docs/project/MILESTONES.md). Docs-only commits do not increment the internal code version (DEC-16).

## How to start an AI task

Read `AGENTS.md` → this file → [Context Router](docs/ai/CONTEXT_ROUTER.md) → one relevant topic document → exact source and focused tests. Do not bulk-read changelogs or archives.
