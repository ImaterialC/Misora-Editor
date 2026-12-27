# Misora-Editor v1.5.9 — Segment 4 Blind Adversarial Backend Audit

- **Repository under audit:** `ImaterialC/Misora-Editor`
- **Pinned revision:** `v1.5.9`, `main@24380f09d8db820cfea581655af3e73e7e49800a`
- **Deep scope:** `core/story_workflow.py` lines 1100–2632 and only the functions listed in the Segment 4 request
- **Audit date:** 2026-12-28 (Asia/Jakarta)
- **Report path requested:** `Misora/Reviews/v159_audit/2026-12-27_Seg4_Dispatch_Hybrid_WebBranches_Collect_GPT.md`

## Executive summary

| ID | Audit lens | Severity | Finding | Evidence |
|---|---|---:|---|---|
| S4-01 | Bug / publication consistency | P2 | A successful Web push can become an orphaned remote dispatch when the subsequent local run-record write fails. | PROVEN-IN-SANDBOX |
| S4-02 | Bug / retry semantics | P2 | `retry-isolated --via web` omits the previously validated partial-translation seed that Agent, Hybrid and ZIP retries carry. | PROVEN-IN-SANDBOX |
| S4-03 | Operational / UX blocker | BLOCK | An unsafe Web duplicate can veto an independently validated Hybrid ZIP reply for the same episode. | PROVEN-IN-SANDBOX |
| S4-04 | Overengineering / bloat | OVERENG | Every resend can retain complete prior `exchange` and `zips` trees indefinitely; `clear` does not prune these hidden snapshots. | PROVEN-IN-SANDBOX |

No P0 or P1 issue was demonstrated. The three functional findings are recoverability, retry-context and cross-lane priority defects; S4-04 is an intentional-retention design trade-off with unbounded storage cost, not data corruption.

## Source and fixture verification

The attached repository ZIP's `core/story_workflow.py` Git blob SHA is `3f90f9b5cfad076bbb37d4efe0452debc230faa4`. Fetching the same file from GitHub at the exact pinned commit returned the identical blob SHA. The inspected source therefore matches the requested revision.

The supplied Canonical Glossary v4 directory loaded through the repository's own loader:

- Digest: `fb576e748c908886b454631bc9d5d211daeac92b2b50da2e1043d7ef1a5463f9`
- Domain counts: characters 194; nicknames 100; guilds 26; locations 4; terms 56; variants 62.

The workspace also contained four sample Unity bundles: `lipsyncothers_lipsync_gacha_1810.unity3d`, `lipsyncothers_lipsync_love_1810.unity3d`, `storydata_5012006.unity3d`, and `storydata_movie_501200601.unity3d`. **UnityPy was not installed in this sandbox, and package installation was not possible because outbound package-network access was unavailable.** I therefore did not parse or patch those actual bundle files. The dispatch and lifecycle probes used the repository's controlled headless document provider and installer doubles; the Git operations, bare repositories, worker refs, filesystem writes/renames, ZIP parsing, and failure injections were real. This report does not claim UnityPy-backed bundle-load or final Unity-asset validation.

## Findings

### S4-01 — P2: remote Web publication can succeed while the persisted run has no reference to it

**Label:** PROVEN-IN-SANDBOX  
**Locations:**

- `core/story_workflow.py:1121–1149` — `_publish_web()` builds and pushes the remote commit.
- `core/story_workflow.py:1152–1173` — `_publish_dispatch()` rolls back local directory swaps when its body raises.
- `core/story_workflow.py:2284–2295` — `send()` publishes first, then persists the returned record.
- `core/story_workflow.py:2339–2360` — deferred Hybrid `publish_web()` has the same push-before-persist ordering.
- `core/story_workflow.py:2511–2524` — `collect()` only calls Web retrieval when the persisted record has the Web exchange metadata.

**Concrete reproduction**

1. Create a disposable local bare Git remote and a clean local checkout, then issue a one-episode `new --via web --batch-size 1` dispatch.
2. Instrument `Library.persist()` to raise `OSError("simulated local state disk-full")` on the third persist call: after creation and initial dispatch persistence, at the final sent-record persistence performed inside `send()`.
3. Inspect the bare remote, local checkout, run record and local exchange directory.

Observed run: `20261227-25eae07b7e`. `_publish_web()` pushed `Misora/20261227-25eae07b7e/...` to remote `main`, and the local Web checkout fast-forwarded. The final `persist(updated)` then raised. `_publish_dispatch()` rolled back its staged local tree. The durable run record remained at the pre-Web sent state, without `exchange` or `web_slug`, and `work/exchange/<run>` did not exist. The remote `main` still contained the published packet, assignment and prompt.

The run is now split across two authorities: the remote has a live dispatch, but the durable local run record has no prefix with which ordinary `collect()` can discover it. This is not the same as a failed push; the external side effect succeeded and the local metadata commit failed afterward.

**Minimal fix**

Use a durable two-phase publication state. Persist a pending intent containing the generated prefix, slug, expected paths and commit identity before pushing; after the push, persist the confirmed state. On restart or collect, reconcile the pending intent against the remote and either finalize it or expose a retryable error. Do not only move the current final write earlier: that would create the inverse failure mode (a local record claiming an unpublished dispatch).

### S4-02 — P2: Web isolated retries silently drop preserved partial translations

**Label:** PROVEN-IN-SANDBOX  
**Locations:**

- `core/story_workflow.py:2148–2167` — `_retry_seed()` revalidates preserved lines and produces seed/hints.
- `core/story_workflow.py:2199–2200` — `send()` calls `_retry_seed()` only when `via != "web"`.
- `core/story_workflow.py:2321–2323` — `_publish_packets()` calls `_job_files()` for Web with empty seed and retained collections.

**Concrete reproduction**

An invalid reply was quarantined with two valid lines preserved. `retry-isolated --ids 1000001` was then exercised separately in all four modes, and the resulting retry artifacts were inspected:

| Retry transport | Preserved checkpoint/seed included in new dispatch? |
|---|---:|
| Agent | Yes |
| Hybrid | Yes |
| ZIP | Yes |
| Web | **No** |

The retry run is still created and the Web prompt/packet is published. However, the saved translations are not sent to the Web worker: the `send()` seed-generation condition excludes Web, and `_publish_packets()` passes `{}` to `_job_files()`. The isolation ledger on disk still retains the old partial work, so this probe did not show loss of the ledger itself. It did show that the Web retry is a fresh translation from the original packet while the other three modes resume with the validated partial work.

**Minimal fix**

Choose an explicit contract. If Web retries should resume, serialize only the validated `_retry_seed()` output into a dedicated Web seed artifact, bind it into the assignment/hash and make the Web prompt consume it. If partial checkpoint contents must not be sent to Web, reject the combination or issue a clear confirmation/warning that Web retry restarts the episode without its preserved lines. The current silent mode-dependent behavior is misleading.

### S4-03 — BLOCK: an unsafe Web duplicate can suppress a valid local Hybrid ZIP fallback

**Label:** PROVEN-IN-SANDBOX  
**Locations:**

- `core/story_workflow.py:2490–2510` — ZIP results are imported before Web results; successful archives are added to `accepted`.
- `core/story_workflow.py:2408–2411` — `_web_results()` turns an unsafe/oversized Web object into an episode-level `blocked` entry.
- `core/story_workflow.py:1984–1988` — `_apply_prepared()` checks `blocked` before validating/installing the existing local reply.
- `core/story_workflow.py:2511–2524` — `collect()` imports Web after ZIP and passes the Web block map into apply.

**Concrete reproduction**

1. Dispatch a one-episode Hybrid run with Web publication enabled against a disposable bare remote.
2. Put a complete, valid reply ZIP for the episode in `work/inbox/` using the exact `results/<file>.json` member name.
3. Push the matching Web worker branch with that same result path represented as a Git symlink (`120000`).
4. Run `collect --run <run>`.

Observed run: `20261227-7b3c750a1f`. ZIP import validated the reply and stored it under `jobs/<run>/returns/<agent-assignment-hash>/<file>.json`. Web inspection correctly rejected the symlink with `unsafe or oversized web result`, but also populated `blocked[sid]`. Apply then checked `blocked` before it checked the valid local return, marked the episode Held, and installed nothing. The ZIP was nevertheless marked accepted and moved into `inbox/archive/`; the valid return remained in the local returns vault but was not consumed.

The symlink rejection is correct. The defect is the scope of the veto: an untrusted Web object can block an independent trusted ZIP reply that has already passed decode and review. This makes the Hybrid fallback unavailable precisely when an unsafe remote duplicate is present.

**Minimal fix**

Do not let a Web-only hazard veto an already present, independently validated local candidate. In `_apply_prepared()`, apply the Web block only when there is no trusted local reply (or when the local reply itself fails review). Keep rejecting the unsafe Web object and retain the Held error if no other valid candidate exists.

### S4-04 — OVERENG: resend snapshots accumulate without a retention or purge policy

**Label:** PROVEN-IN-SANDBOX  
**Locations:**

- `core/story_workflow.py:1152–1173` — `_publish_dispatch()` moves replaced `exchange` and `zips` directories into `jobs/<run>/previous-*` backups.
- `core/story_workflow.py:2555–2559` — `remove()` clears current return/checkpoint paths, but does not enumerate or prune these backup directories.

**Concrete reproduction**

A two-episode Hybrid run was resent once after one episode had a Ready result. `_publish_dispatch()` created both `previous-exchange-<token>` and `previous-zips-<token>` under `jobs/<run>`. The `clear --run <run> --yes` operation removed current return/checkpoint files, but both backup directories and all 13 files within them remained.

The docstring explicitly says prior worker evidence is retained, so this is a conscious retention choice rather than an accidental rename. However, each further resend can add another complete prior exchange/ZIP snapshot. There is no retention ceiling or scoped purge path in the audited lifecycle, and `clear` does not mean that this dispatch evidence is cleared. Storage therefore grows with resend count and completed/cancelled runs can retain worker outputs indefinitely.

**Minimal fix**

Add an explicit retention policy: for example keep only the newest one or two snapshots, or make historical evidence opt-in and expose a purge action. `clear` should either prune these backups or explicitly report that archival evidence will remain.

## Verified behaviors and negative findings

| Probe | Outcome |
|---|---|
| Four dispatch modes | Agent, Hybrid with Web publication disabled, ZIP and Web all produced the expected dispatch layouts. Web publication used a real bare remote; Agent/ZIP/local Hybrid did not mutate remote `main`. |
| Parallel Web worker branches | Pushed `misora/<run>/b01` and `b02` independently with `.txt`/`.json` replies and no merge to `main`. Collection fetched both and installed the replies. |
| Dirty/unrelated checkout | Collection succeeded with the Web checkout switched to an unrelated branch and containing an untracked dirty file. Local branch and dirty file remained unchanged. |
| Zero worker refs | Fetch succeeded with only `origin/main` present and zero worker branches. |
| Legacy `main` fallback | Existing headless contract test supplied results under the legacy published prefix on `main`; collection imported a valid response and isolated an invalid one. |
| Ancestor/diverged histories | When `main` was an ancestor of the worker branch, the descendant branch was preferred. Diverged histories with conflicting results were held. |
| Unsafe/oversized Web objects | Git symlink mode `120000` and a result larger than `worker.LIMIT` were rejected without dereferencing/installing them. |
| ZIP member validation | Conflicting `.txt` and `.json` aliases were rejected; direct `.txt` `@hold` preserved valid slots; a finished `.ckpt_` ZIP member recovered saved lines and isolated reasons. |
| Failed Web push | A local bare remote pre-receive hook rejected the push. Remote `main` remained unchanged; checkout `HEAD`, worktree status and the real `.git/index` were unchanged. Removing the hook allowed a clean retry and local fast-forward. |
| Hybrid resend | Four episodes concurrently reached Installed / Isolated / Ready / Pending. Resend preserved the Ready reply outside replaced batch directories, left Installed and Isolated outcomes intact, and rebatched only the Pending episode. `prepare()` and subsequent `apply()` found/installed the Ready reply. |
| Deferred Hybrid Web publish | Auto-Web fallback on a dirty checkout kept Agent+ZIP usable. After one batch was completed/installed and the checkout was cleaned, deferred `publish-web` published only the pending batch. Its worker result was collected while remote `main` remained unmerged. |
| Agent/Web duplicate | Different valid Agent and Web replies for the same Hybrid episode did not overwrite the existing Agent reply; the Agent result won and installed. |
| Retry modes | All four isolated-retry modes executed. Agent/Hybrid/ZIP included the partial seed; Web did not (S4-02). |
| Lifecycle cleanup | The 37-test contract suite passed its Hybrid cancel/clear and receipt undo checks. The additional resend probe exposed the retained `previous-*` snapshots described in S4-04. |

## Test record and limitations

- **Command:** `python -m unittest tests.test_story_workflow_headless_contract -v`
- **Result:** **37 tests passed**.
- Additional probes used disposable filesystem workspaces, real Git bare remotes and worker clones, actual branch pushes/fetches, a real rejecting `pre-receive` hook, ZIP archives, Git symlink objects, oversized blobs, dirty working trees, resend snapshots, and injected post-push persistence failure.
- The custom workflow harness replaced only Unity bundle opening/document construction and the final asset installer; local filesystem and Git operations were not simulated.
- UnityPy-backed parsing of the four supplied `.unity3d` samples was not possible in this runtime because UnityPy was unavailable and could not be installed. No claim of real bundle decoding or Unity asset installation is made.
- No changes were made to the audited Misora-Editor repository. The only repository mutation requested is this report in `ImaterialC/A`.

## Audit conclusion

Segment 4 is **not fully clear**. S4-01 needs a recoverable publication transaction; S4-02 needs an explicit Web retry-seed contract; S4-03 blocks valid local fallback on an unsafe remote duplicate. S4-04 is a non-blocking but unbounded retention cost and should have a clear retention/purge policy. The adjacent Git safety checks, dirty-checkout collection, branch ancestry conflict handling, ZIP validation and private-index failed-push recovery behaved as intended in the tested scenarios.
