Sandbox egress is blocked; I'll pull the pinned slices through the extractor tool and then load them into the sandbox verbatim.
I've retrieved all four pinned slices. Now I'll reconstruct them in the sandbox with exact line numbering, verify the line ranges match the slice labels, then build probes.
```markdown
# Segment 4 — Blind Adversarial Audit: `ImaterialC/Misora-Editor` @ v1.5.9
**Scope:** `core/story_workflow.py` L1100–2632 (`main@24380f09`, `ai-slices@3af4fae6afbffd86d6be7cc1605fe9594890e502`)
**Provenance:** Read ONLY the four pinned raw slices (`03_L868-1288` … `06_L2169-2632`). Reconstructed byte-exact via `git show FETCH_HEAD:<slice>` at the pinned `ai-slices` SHA (line counts verified: 421/463/417/464 → contiguous L868–2632). All `file:line` citations below are original-module lines.
**Sandbox:** Python 3.10 + **git 2.20.1**. The git-index/ref/tree helpers (`_publish_web`, `_fetch_web_refs`, `_web_entries`, `_web_blob`, `_web_preference`) were executed verbatim against real repos. `Library` methods were analyzed from the pinned source (full `Library` harness not exercised) → labeled `SOURCE-OBSERVED`.
**Note on git age:** sandbox git 2.20 lacks `fetch --atomic` (2.26+) and `--no-write-fetch-head` (2.29+); `_fetch_web_refs` refspec/prune/filter semantics were proven with the supported flag subset (see B3).

---

## LENS 1 — BUG / DATA CORRUPTION / CRASH

### F1 · P1 · SOURCE-OBSERVED — `remove("cancel")` on a **batched** run deletes all collected replies
`core/story_workflow.py:2543-2559`
```python
2543  if action == "cancel":
2544      record["active"] = False
2545      self.persist(record)
2546      if not record.get("batches"):
2547          return 0            # unbatched cancel KEEPS replies
2548  failed = 0                  # batched cancel FALLS THROUGH …
2555      elif ids[sid] and "file" in ids[sid]:
2556          reply = self.result(run, sid)
2557          self._returned(run, sid).unlink(missing_ok=True)
2558          reply.unlink(missing_ok=True)
2559          checked(reply.with_name(".ckpt_" + reply.name)).unlink(missing_ok=True)
```
**Trigger/repro:** Batched ZIP/Hybrid/Web run with N received answers (in `exchange/<run>/<bid>/results/` and/or `jobs/<run>/returns/<dispatch>/`). Run `remove(run,"cancel",yes=True)`. The early-return at 2546 fires only for *unbatched* runs; batched runs fall into the unlink loop and destroy every collected reply + checkpoint + independent return. The run is now `active=False`, so `prepare()` raises “cancelled queue” (L1754-1755) and the answers cannot be re-collected into this run; inbox ZIPs were already archived by `collect()` (L2526-2528). Net effect: irreversible loss of completed translations. Cancelling an *unbatched* run preserves the same answers — the asymmetry has no documented rationale.
**Minimal fix:** make cancel non-destructive for both layouts — `if action == "cancel": record["active"]=False; self.persist(record); return 0` (drop the `not batches` condition), and gate reply deletion behind an explicit purge action.

### F2 · P2 · SOURCE-OBSERVED — `_web_results` compares replies by **raw bytes**, causing false conflicts on diverged refs
`core/story_workflow.py:2403-2406`
```python
2403  if old is not None and new is not None and old != new:
2404      if preferred is None:
2405          preferred = _web_preference(repo, refs[main], refs[branch])
2406      source = branch if preferred == refs[branch] else main
```
**Trigger/repro:** main and the worker branch diverge (e.g. a legacy result landed on main after the branch forked). The same sid has a semantically identical reply on both, but formatted differently (compact vs pretty JSON, or `.txt` vs `.json`). `old != new` is a **byte** comparison, so it enters `_web_preference`; diverged refs raise “conflicting web results across main and worker branch” (L1279) → the sid is blocked even though the two replies decode identically. `_web_blob` already uses `_same_reply` for intra-ref `.txt`/`.json` reconciliation (L1268); the cross-ref path does not.
**Minimal fix:** `if old is not None and new is not None and not _same_reply(old, new):` at L2403.

### F3 · P2 · SOURCE-OBSERVED — an unsafe/conflicting **legacy (main)** entry blocks a valid worker-branch reply
`core/story_workflow.py:2400-2411`
```python
2400  old = _web_blob(repo, legacy.get(name, ()))   # evaluated FIRST
2401  new = _web_blob(repo, remote.get(name, ()))
...
2408  except (OSError, ValueError) as exc:
2410      if blocked is not None: blocked[names[name]] = str(exc)
```
**Trigger/repro:** main carries a corrupt result for sid X (symlink mode `120000`, zero-byte, oversized, or a conflicting `.txt`/`.json` pair) while the worker branch holds a perfectly valid blob. `_web_blob(legacy)` raises at L2400 before `new` is ever read → sid X is added to `blocked` and held; the good branch reply is never considered. (Proven sandbox behavior of `_web_blob`: symlink/zero → “unsafe or oversized web result”, conflicting pair → “conflicting .txt and .json replies”.)
**Minimal fix:** evaluate each side independently and prefer the valid one, e.g. compute `new` first and only fall back to `old` when `new is None`, catching per-side errors instead of aborting the whole name.

### F4 · P2 · SOURCE-OBSERVED — `_apply_prepared` honors web `blocked` **before** checking a valid local reply
`core/story_workflow.py:1984-1988`
```python
1984  path = self._reply(run, sid)
1985  if blocked and sid in blocked:
1986      errors[sid] = {"reason": blocked[sid], "mtime": ...}
1987      counts["held"] += 1
1988      continue
```
**Trigger/repro:** Hybrid run where sid X already has a valid local answer (ZIP return saved to `jobs/<run>/returns/<dispatch>/`, or the worker’s own final) **and** an unsafe web entry that set `blocked[X]` via F3. The blocked branch fires before the local reply is read/reviewed (L2020-2035), so a verified, installable answer is refused and the episode is held. Compounds F3.
**Minimal fix:** only honor `blocked` when no valid local reply exists — move the blocked check after the `path.exists()`/review path, or guard it with `and not path.exists()`.

### F5 · P2 · SOURCE-OBSERVED — `_publish_packets` pushes to the remote **before** the run record is persisted
`core/story_workflow.py:2284-2294`
```python
2284  with _publish_dispatch(self.jobs / run, destinations):
2288      updated = self._publish_packets(updated, packets)   # git push happens here
2294      self.persist(updated)                               # commit point AFTER push
```
**Trigger/repro:** Web/Hybrid publish succeeds (remote `main` advanced, workers can start), then `self.persist(updated)` raises (disk full / `.local` write error). `_publish_dispatch` rolls back the local dispatch trees, but the remote dispatch is already live and the local record never received `exchange`/`web_prefix`. `collect()` only fetches web results when `record.get("exchange")` is set (L2512) → worker results pushed to `misora/<run>/<bid>` are stranded; the remote dispatch is orphaned.
**Minimal fix:** persist the `exchange`/web metadata **before** pushing (or record intent first and reconcile on restart), so a live remote dispatch is always discoverable locally.

### F6 · P2 · SOURCE-OBSERVED — Hybrid **resend** pops `exchange`, stranding legacy results under the old prefix
`core/story_workflow.py:2224-2226` (with `2389`)
```python
2224  for key in ("agent_hash","zip_hash","batches","exchange","web_slug","web_prefix",
2225              "web_branch","web_url","est_tokens","oversized","destination"):
2226      updated.pop(key, None)
```
**Trigger/repro:** A published Hybrid run (`exchange=baseA`) is explicitly re-sent. The new dispatch uses a fresh random prefix `baseB`; `_web_results` scans only `record["exchange"]` (=baseB) on main (L2389). Worker results pushed to the **branch** `misora/<run>/<bid>` survive (branch name is prefix-independent), but any *legacy* result a worker committed to **main under baseA** is no longer scanned → stranded. Narrow (requires legacy main push + resend) but silent.
**Minimal fix:** retain prior `exchange` prefixes in a list and scan all of them in `_web_results`, or forbid resend while a web dispatch is outstanding.

### F7 · P2 · SOURCE-OBSERVED — `retry_isolated(..., via="web")` silently discards preserved-line seeds
`core/story_workflow.py:2199` and `2322`
```python
2199  if sid in record.get("retry_of", {}) and via != "web":
2200      seeds[binding["file"]] = self._retry_seed(run, sid, glossary)
...
2322  files, _ = _job_files(run, self.family, "web", bid, batch, {}, [])   # seeds always {}
```
**Trigger/repro:** Retry an isolated episode via Web. The isolation ledger’s `preserved_lines` are never seeded into the dispatch (web path skips `_retry_seed`, and `_publish_packets` passes `seeds={}`), so the web worker re-translates every line from scratch and may re-isolate the same slots. Preserved progress is retained only for the *next* quarantine, not given to the worker. Wasted effort + avoidable re-isolation.
**Minimal fix:** either carry a seed checkpoint into the web dispatch (and teach the web worker to consume it) or surface an explicit warning that web retries do not reuse preserved lines.

### F8 · P2 (low) · SOURCE-OBSERVED — tokenless stale inbox ZIPs are re-imported across runs
`core/story_workflow.py:2488`
```python
2488  if automatic and any(token != run for token in RUN.findall(path.name)): continue
```
**Trigger/repro:** The run-token guard only skips ZIPs whose *name* carries a different run token. A tokenless rejected ZIP (e.g. `b01.zip`) from run A stays in `inbox/` (rejected → not archived, L2509-2510/2526-2528) and is re-imported into retry run B for the same sid on every `collect()`, re-triggering the same hold/isolation. Not corruption — `review()` re-validates against B’s packet — but persistent failure noise and inbox clutter; a stale *good* answer can also be silently re-consumed.
**Minimal fix:** archive or quarantine rejected ZIPs too (or tag returns with the dispatch hash), so a defective return is processed once.

---

## LENS 2 — OPERATIONAL / UX BLOCKER

### B1 · BLOCK · SOURCE-OBSERVED — glossary edit mid-run locks out send/collect/apply
`core/story_workflow.py:1760-1761`
```python
1760  if record["phase"] not in ("sent","completed") or record["glossary"] != glossary.digest:
1761      raise ValueError(f"{run}: unsent job or glossary changed")
```
**Trigger/repro:** Dispatch a run, then add/modify any glossary term. `prepare()` (used by `send`, `collect`, `apply`, `publish_web`, `retry_isolated`) now raises for the outstanding run, so already-translated results cannot be collected/installed until the glossary is reverted byte-for-byte. Correctness guard (replays depend on glossary addresses) with no migration path.
**Minimal fix:** snapshot the dispatch-time glossary per run and use it for replay/collection, or allow collection/install of already-reviewed answers while warning on glossary drift.

### B2 · BLOCK · SOURCE-OBSERVED — one changed source aborts the **entire** (re)send
`core/story_workflow.py:2190-2192`
```python
2190  if (self.manifest.get(sid) != record["manifest"][sid]
2191          or worker.digest(self.source(sid).read_bytes()) != binding["sha"]):
2192      raise ValueError(f"{run}/{sid}: source changed")
```
**Trigger/repro:** After a CDN update changes one episode’s bundle, re-sending a multi-episode run raises on the first changed sid and dispatches **nothing**, blocking all healthy episodes. Fail-closed (no corruption) but an all-or-nothing operational wall.
**Minimal fix:** convert the changed sid into a per-episode hold binding (as `dispatch()` does for extraction errors) and continue dispatching the rest.

### B3 · BLOCK (portability) · PROVEN-IN-SANDBOX — `_fetch_web_refs` requires git ≥ 2.26 / ≥ 2.29
`core/story_workflow.py:1227-1229`
```python
1227  _git(repo, "fetch", "--atomic", "--no-write-fetch-head", "--no-recurse-submodules",
1228       "--no-tags", "--no-prune-tags", "--prune", "--refmap=", "origin", ...)
```
**Proven:** on sandbox git 2.20.1, `git fetch --atomic` → `error: unknown option 'atomic'`; `--no-write-fetch-head` → `error: unknown option 'no-write-fetch-head'`. On any machine with git < 2.26, **all** web collection/publish-ref fetching fails outright. (The remaining semantics — empty-wildcard success, prune scoping, ref filtering — were proven with the supported subset; see confirmations.)
**Minimal fix:** document/enforce a minimum git version at startup, or feature-detect and fall back (drop `--atomic`/`--no-write-fetch-head` on old git).

### B4 · UX · SOURCE-OBSERVED — `web()` error “unexpected local commits” conflates behind/ahead/diverged
`core/story_workflow.py:2105-2106`
```python
2105  if _git(repo, "rev-parse", "HEAD") != _git(repo, "rev-parse", "origin/main"):
2106      raise ValueError("unexpected local commits")
```
**Trigger/repro:** After the F-confirmed “checkout changed during push → ff skipped” path (L1146-1147), local `main` is *behind* `origin/main` with **no** local commits. If `_sync_web_repo` (out of slice) does not fast-forward, this check raises “unexpected local commits” — a misleading message for a merely-behind checkout. (Caveat: depends on out-of-slice `_sync_web_repo`.)
**Minimal fix:** distinguish ahead/behind/diverged (e.g. `rev-list --left-right --count`) and emit an accurate message / auto-ff when behind.

### B5 · UX (minor) · SOURCE-OBSERVED — batched **web** dispatch advertises a nonexistent ZIP directory
`core/story_workflow.py:2233`
```python
2233  updated.update(batches={}, destination=str(exchange if via == "hybrid" else zip_dir))
```
**Trigger/repro:** `send(..., via="web")` with multiple batches sets `destination=zips/<run>` even though no ZIPs are produced for web; the dashboard `path` field (handoff L1885) points at a directory that does not exist. Cosmetic but confusing.
**Minimal fix:** for `via=="web"` set `destination` to the web tree URL (as `_publish_packets` does at L2311) rather than `zip_dir`.

---

## LENS 3 — OVERENGINEERING / BLOAT

### O1 · OVERENG · SOURCE-OBSERVED — `_publish_dispatch` backups accumulate without bound
`core/story_workflow.py:1160-1162`
```python
1160  if dest.exists():
1161      backup = checked(jobs / f"previous-{staged.name}-{secrets.token_hex(6)}")
1162      dest.rename(backup)
```
**Trigger:** every explicit resend copies the whole previous `exchange/` (and `zips/`) tree into `jobs/<run>/previous-*`; nothing ever prunes them. Repeated resends of a large run multiply disk usage with full worker-evidence copies.
**Minimal fix:** cap retention (keep last K backups) or prune `previous-*` on successful completion.

### O2 · OVERENG (minor) · SOURCE-OBSERVED — `handoff` synthesizes a fake `b01` batch for legacy display
`core/story_workflow.py:1856-1869`
**Trigger:** for unbatched zip/web runs with `outstanding`, `handoff` fabricates a `b01` meta (`dict(record, ids=ids)`) and mutates row `batch` fields purely for dashboard rendering, duplicating batch logic that the real dispatch path already owns. Adds a parallel “virtual batch” code path to maintain.
**Minimal fix:** render the single-card view directly from `outstanding` without constructing a synthetic batch/rewriting rows.

---

## Sandbox confirmations — probed flows found SOUND (no defect)
Executed verbatim from the pinned slices against real git repos (git 2.20.1):

- **`_publish_web` private-index failed-push retry** — `core/story_workflow.py:1121-1149` · PROVEN-IN-SANDBOX. Non-ff push rejected → `HEAD` unchanged, `status --porcelain` empty, **public index has no staged entries**; retry after fetch+ff succeeds. Design intent holds.
- **`_publish_web` checkout-changed-during-push** — L1140-1149 · PROVEN-IN-SANDBOX. Remote advances, local ff skipped with warning, `main` left behind (graceful, non-fatal).
- **`_publish_web` fail-closed staging** — L1132-1133 · PROVEN-IN-SANDBOX. Extra staged file → `ValueError("unexpected staged paths")`, checkout stays clean.
- **`_fetch_web_refs` semantics** — L1221-1238 · PROVEN-IN-SANDBOX (supported-flag subset). Empty worker wildcard still fetches successfully (main included); `--prune` removes a deleted worker branch; prune is scoped to this run (other runs’ tracking refs untouched); `for-each-ref` + `b[0-9]{2,}` filter drops non-batch refs.
- **`_web_entries`** — L1241-1257 · PROVEN-IN-SANDBOX. Indexes only exact allowed `(dir,name)` paths (unbound packets ignored); zero-byte and symlink entries flagged unsafe (`size=None`); `.txt`/`.json` grouped under one name.
- **`_web_blob`** — L1260-1271 · PROVEN-IN-SANDBOX. Valid single/matching pair → data; conflicting `.txt`/`.json` → “conflicting .txt and .json replies”; zero-byte/symlink → “unsafe or oversized web result”.
- **`_web_preference`** — L1274-1279 · PROVEN-IN-SANDBOX. branch-ahead→branch, main-ahead→main, diverged→`ValueError`.
- **`exchange`/`result`/`_returned`/`_reply`** — L1577-1607 · SOURCE-OBSERVED. Batch-ID regex, 24-hex/sid name validation, 64-hex dispatch validation, and the hybrid `returns/<dispatch>/` indirection are consistent; the resend “ready answers lose `batch` → land in unbatched `results/`” relocation is self-consistent (no orphaning of good answers). No traversal or KeyError found.
- **`_publish_dispatch` rollback** — L1152-1173 · SOURCE-OBSERVED. Reversed rollback restores backups and returns staged trees on any `BaseException`; logic sound (non-atomic across destinations only matters on process kill, inherent to rename-based swaps).

## Severity roll-up
| ID | Lens | Severity | Label | Anchor |
|----|------|----------|-------|--------|
| F1 | BUG/DATA | **P1** | SOURCE-OBSERVED | 2543-2559 |
| F2 | BUG | P2 | SOURCE-OBSERVED | 2403-2406 |
| F3 | BUG | P2 | SOURCE-OBSERVED | 2400-2411 |
| F4 | BUG | P2 | SOURCE-OBSERVED | 1984-1988 |
| F5 | BUG | P2 | SOURCE-OBSERVED | 2284-2294 |
| F6 | BUG | P2 | SOURCE-OBSERVED | 2224-2226 |
| F7 | BUG/UX | P2 | SOURCE-OBSERVED | 2199,2322 |
| F8 | BUG | P2(low) | SOURCE-OBSERVED | 2488 |
| B1 | BLOCK | BLOCK | SOURCE-OBSERVED | 1760-1761 |
| B2 | BLOCK | BLOCK | SOURCE-OBSERVED | 2190-2192 |
| B3 | BLOCK | BLOCK(portability) | PROVEN-IN-SANDBOX | 1227-1229 |
| B4 | UX | UX | SOURCE-OBSERVED | 2105-2106 |
| B5 | UX | UX(minor) | SOURCE-OBSERVED | 2233 |
| O1 | OVERENG | OVERENG | SOURCE-OBSERVED | 1160-1162 |
| O2 | OVERENG | OVERENG(minor) | SOURCE-OBSERVED | 1856-1869 |

**Top priority:** F1 (destructive batched-cancel) is the only P1 and should gate Feature Freeze. F2–F4 are a compound web-collection robustness cluster (byte-compare + legacy-first + blocked-before-local) that can hold valid translations; fix together. B1/B2 are the main operational walls. No P0 (no RCE / mass-corruption / unsafe deserialization) was found in L1100–2632; ZIP member handling (`_read_zip`, L1188-1218) and web tree handling (`_web_entries`/`_web_blob`) are defensively sound (symlink/encryption/size/entry-count/path-binding checks all fail closed).
```