# Deferred Technical Contracts & Blocked Definitions

A deferral records a constraint or intentionally unscheduled design. It is not an implementation queue or authorization. Feature proposals are indexed separately in [FEATURES.md](FEATURES.md).

| ID | Evidence | Lifecycle | Recorded definition / constraint |
|---|---|---|---|
| **DEF-01** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | `core/story_ast.py:to_binary()` preserves empty binary-argument arity with a sentinel containing exactly one ASCII space (`" "`). Accepted under S11c Option A. Do not change without a new decision and live-client evidence. |
| **DEF-02** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | Numeric command IDs 35/32 have synthetic binary/v2 test coverage; real production bundle verification remains blocked by unavailable `storydata_1001005.unity3d`. Require the real fixture or written Project Lead waiver. |
| **DEF-03** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | Multi-TextAsset target selector remains deferred; the recorded `load_bundle_story` behavior selects a single primary story TextAsset. Requires fixture-backed specification. |
| **DEF-04** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | Box 0 Summary overflow was unmeasured/deferred in the recorded ledger. Do not assume ordinary dialogue overflow rules apply without a specific decision/test. |
| **DEF-05** | `SOURCE-OBSERVED` + `NEEDS-REPRO` | `DEFERRED` | Definition unavailable because `Phase_2.5_Canonical_Ledger_LOCKED.md` was missing from recorded disk/Git object store. Do not invent meaning; search authoritative source/history. |
| **DEF-06** | `SOURCE-OBSERVED` + `DEFERRED` | `DEFERRED` | `_is_speaker_pinned` was recorded as preserved/untouched. Keep behavior until a named scope authorizes change; confirm current implementation before acting. |
| **DEF-07** | `SOURCE-OBSERVED` + `NEEDS-REPRO` | `DEFERRED` | Definition unavailable in the recorded missing Phase 2.5 canonical ledger. Do not guess. |
| **DEF-08** | `SOURCE-OBSERVED` + `NEEDS-REPRO` | `DEFERRED` | Definition unavailable in the recorded missing Phase 2.5 canonical ledger. Do not guess. |
| **DEF-09** | `SOURCE-OBSERVED` + `NEEDS-REPRO` | `DEFERRED` | Definition unavailable in the recorded missing Phase 2.5 canonical ledger. Do not guess. |
| **DEF-10** | `SOURCE-OBSERVED` | `HISTORICAL-REFERENCE / COMPLETED` | The original misora.py UI decomposition was completed by MOD-01..MOD-13 (internal 1.4.15.20..1.4.15.32; merged PR #5..#17). The old "unscheduled / needs a future charter" state is superseded by DEC-23 and the merged implementation. See [Architecture](../architecture/ARCHITECTURE.md) and [Milestones](MILESTONES.md). This completion does not authorize unrelated cleanup, dead-code deletion or redesign. |

## DEF-10 status

**Completed.** Do not use the old deferral wording as a current blocker. The implemented boundary and compatibility rules remain binding under DEC-09 / DEC-23; any further architectural movement requires a fresh, scoped task. Other DEF-01..DEF-09 entries remain deferred or evidence-limited as stated above.
