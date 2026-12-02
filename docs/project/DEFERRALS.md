## F. DEF-01..DEF-10 — deferred core limitations / blocked definitions

| ID | Evidence | Lifecycle | Recorded definition / constraint |
|---|---|---|---|
| **DEF-01** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | `core/story_ast.py:to_binary()` preserves empty binary-argument arity with a sentinel containing exactly one ASCII space (`" "`). Accepted under S11c Option A. Do not change, strip, or replace without a new decision and live-client evidence. |
| **DEF-02** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | Numeric command IDs 35/32 have synthetic binary/v2 test coverage, but real production bundle verification remains blocked by unavailable `storydata_1001005.unity3d`. Require the real fixture or written Project Lead waiver. |
| **DEF-03** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | Multi-TextAsset target selector remains deferred; recorded `load_bundle_story` behavior selects a single primary story TextAsset. Requires fixture-backed specification. |
| **DEF-04** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | Box 0 Summary overflow was unmeasured/deferred in the recorded ledger. Do not assume ordinary dialogue overflow rules apply without a specific decision/test. |
| **DEF-05** | `SOURCE-OBSERVED` + `NEEDS-REPRO` | `DEFERRED` | Definition unavailable because `Phase_2.5_Canonical_Ledger_LOCKED.md` was missing from recorded disk/Git object store. Do not invent meaning; search authoritative source/history. |
| **DEF-06** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | `_is_speaker_pinned` was recorded as preserved/untouched. Keep behavior until named scope authorizes change; confirm current implementation before acting. |
| **DEF-07** | `SOURCE-OBSERVED` + `NEEDS-REPRO` | `DEFERRED` | Definition unavailable in the recorded missing Phase 2.5 canonical ledger. Do not guess. |
| **DEF-08** | `SOURCE-OBSERVED` + `NEEDS-REPRO` | `DEFERRED` | Definition unavailable in the recorded missing Phase 2.5 canonical ledger. Do not guess. |
| **DEF-09** | `SOURCE-OBSERVED` + `NEEDS-REPRO` | `DEFERRED` | Definition unavailable in the recorded missing Phase 2.5 canonical ledger. Do not guess. |
| **DEF-10** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | Modular decomposition of the ~1.03 MB / ~17k-line `misora.py` was deferred. Cancellation of v1.5.0 removes any implied "after release" date. Future refactor is unscheduled and requires a separate architecture charter. |

## Current DEF-10 status
`DEF-10` remains `DEFERRED / unscheduled`. The monolith split requires a separate architecture charter and implementation approval. The documentation reorganization does not authorize source extraction. The prior recorded size (~1.03 MB / ~17k lines) is historical and must not be reused as the current baseline; inspect `misora.py` at the target commit when sizing a future charter.
