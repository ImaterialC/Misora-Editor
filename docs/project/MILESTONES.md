# Completed Milestones

**Current baseline:** `main@586e77ab4c27823f79f2208566128ad644483f4d` · internal code `1.4.15.32` · 2026-12-04.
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

## Earlier stabilization waves

| Wave | Status | Outcome |
|---|---|---|
| STAB-W0 | COMPLETE | Test hygiene, Tk teardown/resource lifecycle and timer/worker lifecycle fixes |
| STAB-W1 | COMPLETE | Replace/undo safety, AST identity, bundle fingerprints, XUAT encoding/sync, persistence and lifecycle hardening |
| STAB-W2 | PARTIAL | T-03, T-08a and T-15 closed after verification; T-08b remains active with M-1/M-2 not passed. T-16 remains report-only / needs reproduction. |

## Version map

- Latest public release: **1.4.15**.
- Internal stabilization: **1.4.15.1 through 1.4.15.19** for STAB-W0..W2, followed by **1.4.15.20 through 1.4.15.32** for MOD-01..MOD-13. These are project-internal increments, not public releases or SemVer patch releases.
- `v1.5.0`: CANCELLED / NOT RELEASED / promotion not authorized.
- Docs-only commits do not increment the internal code version (DEC-16).

Historical issue and release detail is in [CHANGELOG.md](../../CHANGELOG.md) and [HISTORY_INDEX.md](../archive/HISTORY_INDEX.md). Load only the one relevant section.
