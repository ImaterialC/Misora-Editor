# Misora — AI Context Router

Purpose: select the smallest authoritative context. Default read cost = `AGENTS.md` + `PROJECT_STATE.md` + this router + **one** topic document. Do not load every ledger.

## Context tiers
| Tier | Load rule | Sources |
|---|---|---|
| 0 | Always | `AGENTS.md`, `PROJECT_STATE.md` |
| 1 | Select only the relevant topic (normally one file) | Technical spec, issues, decisions, test debt, deferrals, roadmap, milestones, research, symbol index |
| 2 | After narrowing the question | Exact source slices + smallest relevant tests |
| 3 | Opt-in only | `CHANGELOG.md`, `docs/archive/**`, historical audit/migration evidence |

`OPEN_ISSUES.md` is an index, not a ledger. Follow its links; do not load sibling ledgers automatically.

## Task routing
| Task | Load | Then inspect |
|---|---|---|
| Understand program contracts / modify architecture | `docs/specs/TECHNICAL_SPEC.md` (only relevant section) | Actual source + relevant tests |
| Current defect, proposal, manual QA | `docs/project/ISSUES.md` | Target symbols + narrow tests; verify status against current source |
| Binding choice / conflicting instructions | `docs/project/DECISIONS.md` | Decision prerequisites + affected source/tests |
| Test failures, fixture debt, suite health | `docs/project/TEST_DEBT.md` + `PROJECT_STATE.md` | Exact test, fixture, environment, actual run output |
| Intentionally deferred contract or architecture | `docs/project/DEFERRALS.md` | Source + decision; obtain new charter before implementation |
| Work ordering / authorization / watch list | `docs/project/ROADMAP.md` | Active issue and decision; roadmap presence is not authorization |
| Completed wave / version chronology | `docs/project/MILESTONES.md` | `CHANGELOG.md` only for exact slice detail |
| Root-cause audit / MAP / research provenance | `docs/research/POST_T04_AUDIT.md` | Referenced source/tests; treat recorded evidence as dated |
| Find a symbol | `docs/architecture/MISORA_SYMBOL_INDEX.md` | Open exact source; index does not prove call reachability |
| ENV-01 migration provenance | `docs/ai/ENV01_MIGRATION_MAP.md` | Historical root snapshots / archive only |
| Closed bug or retracted historical claim | `docs/archive/ISSUE_HISTORY.md` | Related archival record only |
| Original plans, old release gates, chronology | `docs/archive/HISTORY_INDEX.md` | One referenced archive only |

## Evidence rules
- Evidence: `REPORTED`, `SOURCE-OBSERVED`, `CONFIRMED`, `NEEDS-REPRO`, `PROPOSAL`, `DEFERRED`.
- Lifecycle: `ACTIVE`, `SUPERSEDED`, `DEFERRED`, `RETRACTED`, `HISTORICAL-REFERENCE`.
- Distinguish current source observation, recorded historical evidence, and fresh reproduction.
- For any technical conclusion, state baseline, exact symbol/test evidence, what was not checked, actual test output, and next safe action.
- Never infer test success from discovery counts or prior ledger text.
- No document in Tier 1/3 authorizes implementation; require explicit Project Lead scope/charter.
