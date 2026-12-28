# Feature & UX Backlog

**Snapshot:** `v1.6.2` Final Consolidated Gate (`release/v162-integrity-and-inspection`) · public release `1.5.0` · 2026-12-29.
**Scope:** proposed capabilities and UX changes. These records are not blanket implementation authorization. Per-slice authorization is recorded in the owning issue/decision; all other proposals remain frozen.

## Package A follow-ons (parked)

`PA-05b2` (optional Custom Offline CLI / arbitrary executable runner), `PA-05c` (Tier-2 `BackUp Translation` sidecar persistence & `Restore Original Source` implementing the [Tier-2 backup contract](../specs/TIER2_BACKUP_CONTRACT.md) for `T-11`/`T-13`), `PA-06` (4-scope Find & Replace / `T-17..T-19`), and `Q-18` (Game-style Dialogue Preview Ruby) were historically parked/unauthorized under open [Issue #40](https://github.com/ImaterialC/Misora-Editor/issues/40) and are now implemented in **`v1.6.1`** (`release/v161-marathon`, Batches 3–5; see [DEC-32](DECISIONS.md#dec-32) and [MILESTONES.md](MILESTONES.md)). `T-14` automated ZIP/EXE packaging remains deferred.

Historical governance pointers (not active/deferred proposals):
- **Issue #46 — MeCab Render-Only Furigana & Dual-Backend Tokenizer** was authorized by `PROJECT-LEAD-GO` in [DEC-26](DECISIONS.md#dec-26) ([Issue #46 comment `#issuecomment-7762801798`](https://github.com/ImaterialC/Misora-Editor/issues/46#issuecomment-7762801798)) and is shipped in [MILESTONES.md](MILESTONES.md) (PR #47 · `041bf23f` · Issue #46 closed [#7783328979](https://github.com/ImaterialC/Misora-Editor/issues/46#issuecomment-7783328979); native Windows 125% OS DPI visual QA tracked in [MANUAL_QA.md](MANUAL_QA.md)).
- `PA-05b` (offline translator plugins `core/mtl_plugins/`, Sugoi loopback refactor, ATLAS V14 32-bit supervised subprocess bridge, Custom Offline HTTP adapter) was authorized by `PROJECT-LEAD-GO` under [Issue #40](https://github.com/ImaterialC/Misora-Editor/issues/40) ([#7710610334](https://github.com/ImaterialC/Misora-Editor/issues/40#issuecomment-7710610334), [#7712053472](https://github.com/ImaterialC/Misora-Editor/issues/40#issuecomment-7712053472), [#7718916477](https://github.com/ImaterialC/Misora-Editor/issues/40#issuecomment-7718916477), [#7725923694](https://github.com/ImaterialC/Misora-Editor/issues/40#issuecomment-7725923694); see [DEC-25](DECISIONS.md#dec-25)) and is shipped in [MILESTONES.md](MILESTONES.md) (PR #44 · `80082ecd` · Issue #40 [#7754956444](https://github.com/ImaterialC/Misora-Editor/issues/40#issuecomment-7754956444)).
- **PA-05a** was authorized by `PROJECT-LEAD-GO` · [Issue #40 comment 7582739626](https://github.com/ImaterialC/Misora-Editor/issues/40#issuecomment-7582739626) and is shipped in [MILESTONES.md](MILESTONES.md) (PR #42 · Issue #40 `#issuecomment-7709850692`) alongside the specification-only [Tier-2 backup contract](../specs/TIER2_BACKUP_CONTRACT.md).
- **T-09** was reconciled in the PA-04 toolbar follow-up recorded in [MILESTONES.md](MILESTONES.md): Row 3 `Insert` routes to continuation insertion, Edit retains clipboard Paste discoverability, Replace remains direct, and the shipped tri-state selector remains distinct. T-19's separate Box 0 selection proposal remains open.
- **T-10** (All Script selected-box card highlighting) was reconciled in `v1.5.0` Track 5 (`main@df257c4b`, `WISH-09`), delivering Excel-like range selection and 4 distinct WCAG-verified card states in [MILESTONES.md](MILESTONES.md).

## Glossary governance history

GLOSS-01/02 delivered the historical v3 Desktop and prompt bridge in PRs #50/#56. Native Glossary v4 superseded them through GLOSS-V4-01, GLOSS-V4-ADV and GLOSS-V4-DESKTOP (PRs #68–#70). DEC-27 and DEC-29 are superseded, and the legacy v3 modules and `core/story_batch/` are retired. Desktop defaults off, selects a read-only v4 directory and keeps document-bound sessions in memory. See [MILESTONES.md](MILESTONES.md) for the completed sequence and [MANUAL_QA.md](MANUAL_QA.md) for native 125% OS DPI verification. PA-04 graduated after 2026-12-25 live client sign-off; its continuation action is surfaced in Row 3 `Insert`.

## Active proposals

| ID | Priority | Evidence | Proposal / gate |
|---|---|---|---|
| **T-08** | P2 | `PROPOSAL` | Ribbon redesign to address the T-08b narrow/snap layout issue. Stabilize Prev/Next positions; evaluate Info, View/Nav, MTL-AI-Edit and NGUI rows. View-type label default OFF; Title/Subtitle visibility coupled (hiding Title hides Subtitle; Title-only allowed); consider removing the ribbon Select Box toggle because card checkboxes remain available. Pending Project Lead revisions to icon artwork and button functions, plus approved mockup and usability sign-off at 768p / 125% DPI. |
| **T-17** | P2 | `PROPOSAL` | Add a pre-scan warning and scope selector before broad Replace All scans (Whole Game / Selected Folder / Opened Files) to prevent unexpected long scans/freezes. |
| **T-18** | P2 | `PROPOSAL` | Add explicit Current File scope to Replace; coordinate its behavior with Project/Opened Files, Selected Folder and Whole Game/Translation Root scopes. |
| **T-19** | P2 | `PROPOSAL` | Make Select All include Box 0 metadata by default; coordinate with T-09 selection semantics. |
| **T-05** | P3 | `PROPOSAL` | Validate path auto-detection across additional languages and framework layouts beyond the supported `RedirectedResources` candidates. |
| **T-22** | P3 | `PROPOSAL` | Standardize terminology: reserve Project for opened files / dirty state / active `.misora` work; use Game / Game Folder for the full game translation directory. Final wording requires design confirmation. |
| **T-06b** | P3 | `REPORTED` + `NEEDS-REPRO` / `PROPOSAL` | Verify close-button behavior and decide whether closing the final file/window should offer a Save Project prompt. Reproduce current behavior and approve dirty-state UX before implementation. |
| **T-07** | P4 | `PROPOSAL` | Extend lazy 350 ms tooltips selectively to useful labels/panels. Avoid blanket coverage and timer/lifecycle risk. |

## Deferred proposals

| ID | Evidence / state | Proposal / constraint |
|---|---|---|
| **T-11** | `PROPOSAL` · `DEFERRED` | Read-only Original Data panel. Requires identity, provenance, snapshot persistence and restore semantics; not an approved Master Undo design. Governed by the parked/unauthorized `PA-05c` gate above and specification-only [TIER2_BACKUP_CONTRACT.md](../specs/TIER2_BACKUP_CONTRACT.md). |
| **T-12** | `SOURCE-OBSERVED` · `DEFERRED` | Async XUAT disk scan/write. Historical measurement: about 2.899 s over 1,814 files / 243k lines, accepted under a recorded waiver. Any worker must use immutable snapshots and obey the Tk main-thread boundary. Do not promise zero-latency without measurement. |
| **T-13** | `PROPOSAL` · `DEFERRED` | Human-readable XUAT backup/revert with provenance, encoding/fingerprint, path mapping, preview and selective re-import. Depends on T-11 and the parked/unauthorized `PA-05c` gate above ([TIER2_BACKUP_CONTRACT.md](../specs/TIER2_BACKUP_CONTRACT.md)). |
| **T-14** | `PROPOSAL` · `DEFERRED` | GitHub Actions release ZIP/EXE pipeline. The `v1.5.0` desktop release cut does not authorize automated ZIP/EXE packaging; reconsider only with a new release/build/signing/licensing/AV/reproducibility/rollback charter. |

## Triage rules

- A feature proposal is not a promise, scheduled sprint, or authorization to code.
- Preserve IDs when splitting or rewording an item; create a new ID only through an explicit triage decision.
- Before implementation, check current source for partial/shipped overlap, relevant decisions, active bugs, manual QA and acceptance tests.
- When shipped, record the result in [MILESTONES.md](MILESTONES.md) and remove it from this active/deferred proposal list. Do not keep completed features here as active work.
