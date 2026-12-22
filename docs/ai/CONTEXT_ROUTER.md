# Misora — AI Context Router

Choose the smallest authoritative context for the task. Normal startup cost is `AGENTS.md` + `PROJECT_STATE.md` + this router + **one** topic document. Then inspect only the relevant source and tests.

## Context tiers
| Tier | Load rule | Sources |
|---|---|---|
| 0 | Always | `AGENTS.md`, `PROJECT_STATE.md` |
| 1 | Select one topic | Architecture, technical spec, bugs, features, manual QA, decisions, test debt, deferrals, roadmap, milestones |
| 2 | After narrowing | Exact source slices + smallest relevant tests |
| 3 | Opt-in only | `CHANGELOG.md`, `docs/archive/**`, [ENV01_MIGRATION_MAP.md](ENV01_MIGRATION_MAP.md), large research/audit provenance |
| Generated navigation | Only when locating symbols | `docs/architecture/MISORA_SYMBOL_INDEX.md` |

## Task routing
| Task | Load first | Then inspect |
|---|---|---|
| Understand package boundaries / find owner for a change | [ARCHITECTURE.md](../architecture/ARCHITECTURE.md) | Exact module, imports, MRO, callers, focused tests |
| Change runtime behavior / data contract | [TECHNICAL_SPEC.md](../specs/TECHNICAL_SPEC.md) | Relevant invariant + source + focused tests |
| Investigate or fix a defect | [BUGS.md](../project/BUGS.md) | Reproduction path, target symbols, regression tests |
| Plan or implement a requested capability / UX change | [FEATURES.md](../project/FEATURES.md) | Design prerequisites, decisions, affected source; obtain authorization |
| Complete manual validation | [MANUAL_QA.md](../project/MANUAL_QA.md) | Exact build, OS/DPI, steps, expected/actual, fixture and operator |
| Resolve conflicting instructions / waivers | [DECISIONS.md](../project/DECISIONS.md) | Decision prerequisites + affected source/tests |
| Test failure, fixture availability, suite health | [TEST_DEBT.md](../project/TEST_DEBT.md) | Exact failing test, fixture, environment, actual run output |
| Intentionally deferred contract | [DEFERRALS.md](../project/DEFERRALS.md) | Related decision; a deferral is not authorization |
| Work ordering / authorization / watch list | [ROADMAP.md](../project/ROADMAP.md) | Active bug/feature + decision; roadmap is not authorization |
| Completed change / internal version chronology | [MILESTONES.md](../project/MILESTONES.md) | One relevant PR or changelog slice only |
| Root-cause audit / MAP / CQ provenance | [POST_T04_AUDIT.md](../research/POST_T04_AUDIT.md) | Referenced source/tests; treat evidence as dated |
| CDN LipSyncOthers & movie subtitle research ledger | [CDN_LIPSYNC_AND_MOVIE_SUBTITLE_LEDGER.md](../research/CDN_LIPSYNC_AND_MOVIE_SUBTITLE_LEDGER.md) | Treat as dated empirical evidence; verify live client/TypeTree contracts before coding |
| Find an exact symbol | [MISORA_SYMBOL_INDEX.md](../architecture/MISORA_SYMBOL_INDEX.md) | Open exact source; index does not prove reachability |
| Closed bug / historical retraction | [ISSUE_HISTORY.md](../archive/ISSUE_HISTORY.md) | One relevant archival record only |
| Original plans / pre-ENV01 chronology | [HISTORY_INDEX.md](../archive/HISTORY_INDEX.md) | One referenced archive only |
| ENV-01 migration provenance (Tier 3 / opt-in only) | [ENV01_MIGRATION_MAP.md](ENV01_MIGRATION_MAP.md) | Historical migration map only; load only when an ENV-01 migration question requires it |

`ISSUES.md` and `OPEN_ISSUES.md` are navigation indexes. Do not load them in addition to the selected topic ledger unless you need their links.

## Evidence and lifecycle
- Evidence answers **how we know**: `REPORTED`, `SOURCE-OBSERVED`, `CONFIRMED`, `NEEDS-REPRO`, `PROPOSAL`, `DEFERRED`.
- Lifecycle answers **where it stands**: `ACTIVE`, `RESOLVED`, `SUPERSEDED`, `DEFERRED`, `RETRACTED`, `HISTORICAL-REFERENCE`.
- Distinguish a current source observation, a dated historical result, and a fresh reproduction.
- Never infer test success from discovery counts or prior ledger prose.
- For a technical conclusion, state the baseline, exact symbol/test evidence, what was not checked, actual test output, and next safe action.
- No Tier 1/3 document authorizes implementation. Require the current user's explicit scope and any applicable Project Lead charter/decision.
