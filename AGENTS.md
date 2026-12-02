# Agent Operating Contract

## Context budget
1. Read `PROJECT_STATE.md` and `docs/ai/CONTEXT_ROUTER.md`.
2. Load only the single topic document selected by the router. Load a second only when a concrete dependency requires it.
3. Never bulk-load `CHANGELOG.md`, audit ledgers, symbol indexes, or archives.

## Authority
- Working-tree source + relevant tests establish implementation behavior. Technical specs describe contracts; `DECISIONS.md` records binding choices.
- The symbol index is navigation only. Archives are provenance, never current authority.
- Evidence and lifecycle are separate. Repetition is not confirmation.
- A backlog/deferred item is not implementation authorization. Follow the active user-approved scope/charter.

## Scope and safety
- Edit only paths explicitly authorized for the current task.
- Protect user data, untracked/ignored files, fixtures, and backups. Never `reset --hard`, `clean`, blanket-checkout, or discard unrelated work.
- Never rewrite verbatim archives or historical source snapshots. Add a separately authored note instead.
- Do not invent missing fixtures, definitions, QA results, or test outcomes.

## Technical changes
- Before changing code, load the relevant section of [Technical Specification](docs/specs/TECHNICAL_SPEC.md), then verify the actual source and narrow tests.
- Preserve the one-`Tk()` / `Toplevel(parent=...)` lifecycle, model/undo/persistence contracts, worker/UI-thread boundary, serialization, and security invariants.
- Do not claim tests passed unless executed. Record exact commands, counts, blockers, and environment.

## Documentation
- Give each fact/record one canonical home; elsewhere link by ID/path instead of duplicating prose.
- Keep `PROJECT_STATE.md` and this file small. Topic detail belongs in routed ledgers.
- Keep closed bugs, research/audit findings, test debt, deferrals, milestones, decisions, and technical specifications separate.

## Delivery
Report branch/PR, changed paths, checks actually run, limitations, and rollback. No version increment for docs-only changes.
