# Feature & UX Backlog

**Snapshot:** `main@a689827e1d9c7740590b6d412b057cebff86ac95` · internal `1.4.15.38` · 2026-12-10.
**Scope:** proposed capabilities and UX changes. These records are not blanket implementation authorization. Per-slice authorization is recorded in the owning issue/decision; all other proposals remain frozen.

## Package A follow-ons (parked)
`PA-05..PA-06` remain frozen and unauthorized. `PA-05` charter & pre-audit (Issue #40: 3-category `XUAT Cache` provenance, Tier-2 `BackUp Translation` data contract covering `T-11`/`T-13`, and offline translator plugins) is the next planning candidate only; implementation requires a separate charter and explicit Project Lead GO.

Historical governance pointer (not an active/deferred proposal): **PA-04** (`EXPERIMENTAL`) was authorized by `PROJECT-LEAD-GO` · `Issue #38 comment 7556953059` (cross-linked to **T-09**) and is shipped in [MILESTONES.md](MILESTONES.md) with live game client verification tracked in [MANUAL_QA.md](MANUAL_QA.md).

## Active proposals

| ID | Priority | Evidence | Proposal / gate |
|---|---|---|---|
| **T-08** | P2 | `PROPOSAL` | Ribbon redesign to address the T-08b narrow/snap layout issue. Stabilize Prev/Next positions; evaluate Info, View/Nav, MTL-AI-Edit and NGUI rows. View-type label default OFF; Title/Subtitle visibility coupled (hiding Title hides Subtitle; Title-only allowed); consider removing the ribbon Select Box toggle because card checkboxes remain available. Pending Project Lead revisions to icon artwork and button functions, plus approved mockup and usability sign-off at 768p / 125% DPI. |
| **T-17** | P2 | `PROPOSAL` | Add a pre-scan warning and scope selector before broad Replace All scans (Whole Game / Selected Folder / Opened Files) to prevent unexpected long scans/freezes. |
| **T-18** | P2 | `PROPOSAL` | Add explicit Current File scope to Replace; coordinate its behavior with Project/Opened Files, Selected Folder and Whole Game/Translation Root scopes. |
| **T-19** | P2 | `PROPOSAL` | Make Select All include Box 0 metadata by default; coordinate with T-09 selection semantics. |
| **T-05** | P3 | `PROPOSAL` | Redesign path terminology and expose separate Game Folder, RedirectedResources and XUnity.AutoTranslator Text Folder paths; validate auto-detection across languages/frameworks before deciding UI. |
| **T-22** | P3 | `PROPOSAL` | Standardize terminology: reserve Project for opened files / dirty state / active `.misora` work; use Game / Game Folder for the full game translation directory. Final wording requires design confirmation. |
| **T-21** | P3 | `PROPOSAL` | Rename end-to-end bundle Save/Patch action from Apply to Inject, while keeping ordinary in-editor Apply language distinct. |
| **T-20** | P3 | `PROPOSAL` | Add batch Inject All for opened files. Before execution, list dirty files to inject and clean files to skip. |
| **T-06** | P3 | `PROPOSAL` | Remember separate default directories for saving `.misora` workspace state and saving/injecting source files. Confirm persistence semantics. |
| **T-06b** | P3 | `REPORTED` + `NEEDS-REPRO` / `PROPOSAL` | Verify close-button behavior and decide whether closing the final file/window should offer a Save Project prompt. Reproduce current behavior and approve dirty-state UX before implementation. |
| **T-09** | P3 | `PROPOSAL` | Review explicit Insert Box / Replace Box / tri-state Select All Box controls. First reconcile overlap with shipped controls and T-19. Cross-link: **PA-04** (`EXPERIMENTAL`, merged in PR #39 / [MILESTONES.md](MILESTONES.md), live-client gate in [MANUAL_QA.md](MANUAL_QA.md)) delivered menu-only continuation box insertion without altering ribbon controls or legacy `on_box_new()`. |
| **T-10** | P3 | `PROPOSAL` | Add selected-box card-level visual highlighting in All Script alongside the active-box highlight; measure the virtualized card-pool impact. |
| **T-07** | P4 | `PROPOSAL` | Extend lazy 350 ms tooltips selectively to useful labels/panels. Avoid blanket coverage and timer/lifecycle risk. |

## Deferred proposals

| ID | Evidence / state | Proposal / constraint |
|---|---|---|
| **T-11** | `PROPOSAL` · `DEFERRED` | Read-only Original Data panel. Requires identity, provenance, snapshot persistence and restore semantics; not an approved Master Undo design. Under Stage 1 Tier-2 pre-audit in Issue #40 (`PA-05`, unauthorized). |
| **T-12** | `SOURCE-OBSERVED` · `DEFERRED` | Async XUAT disk scan/write. Historical measurement: about 2.899 s over 1,814 files / 243k lines, accepted under a recorded waiver. Any worker must use immutable snapshots and obey the Tk main-thread boundary. Do not promise zero-latency without measurement. |
| **T-13** | `PROPOSAL` · `DEFERRED` | Human-readable XUAT backup/revert with provenance, encoding/fingerprint, path mapping, preview and selective re-import. Depends on T-11; under Stage 1 Tier-2 pre-audit in Issue #40 (`PA-05`, unauthorized). |
| **T-14** | `PROPOSAL` · `DEFERRED` | GitHub Actions release ZIP/EXE pipeline. The cancelled v1.5.0 campaign does not authorize this; reconsider only with a new release/build/signing/licensing/AV/reproducibility/rollback charter. |

## Triage rules

- A feature proposal is not a promise, scheduled sprint, or authorization to code.
- Preserve IDs when splitting or rewording an item; create a new ID only through an explicit triage decision.
- Before implementation, check current source for partial/shipped overlap, relevant decisions, active bugs, manual QA and acceptance tests.
- When shipped, record the result in [MILESTONES.md](MILESTONES.md) and remove it from this active/deferred proposal list. Do not keep completed features here as active work.
