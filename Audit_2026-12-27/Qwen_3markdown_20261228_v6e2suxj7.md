# Segment 3 — Blind Adversarial Audit: `ImaterialC/Misora-Editor` @ `v1.5.9`
**Pinned:** `main@24380f09` · `ai-slices@3af4fae6afbffd86d6be7cc1605fe9594890e502`
**Auditor:** independent senior code auditor (Segment 3, blind)
**Scope read (only):** `core/story_kyouka.py` (379 lines) + `core/story_workflow.py` slices `01_L1-421`, `02_L422-867`, `03_L868-1288` (reassembled = 1288 lines).

## 0. Method & artifact-integrity note (read first)
- **Byte-exact retrieval, SHA-verified.** The plain-text web rendering of these files is *lossy*: it initially appeared to show `validate_output_subdir` doing `.replace("", "/")` and `_GITHUB_SSH_REMOTE` lacking its capture group. I did **not** trust that. I retrieved the exact pinned blobs and verified each against the GitHub-API git-blob SHA-1 (`sha1("blob "+len+"\0"+content)`):
  - `story_kyouka.py` → `825496f0…` ✔ (15530 B) · slice01 → `41a2f438…` ✔ (16029 B) · slice02 → `1b19f7cb…` ✔ (19168 B) · slice03 → `da80f068…` ✔ (18055 B).
  - **Ground truth:** `core/story_workflow.py:120` is `normalized = str(raw).strip().replace("\\", "/").rstrip("/")` (correct) and `:50` SSH regex is `r"^(?:ssh://)?git@github\.com[:/]([A-Za-z0-9._-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?$"` (has group + `[:/]`, correct). **Neither is a bug.** Any auditor reporting those from the text rendering would be a false positive.
- **Sandbox:** Python 3.10.9 (project targets 3.12). Out-of-scope deps (`story_family`, `story_files`, `story_worker`, `story_packet`, `glossary_v4`, …) were replaced with contract-faithful stubs; `hashlib.file_digest` shimmed (3.11+ API). Findings whose trigger depends on a stubbed contract are flagged **(stub-caveat)**. 3.11+-only behaviors (int-string digit limit) are flagged **(3.12-only)**.
- **Scope limit:** the `Library` class body (`Library.scan()`, `Library.sync_cdn()`) lives **after line 1288** and is **not** in the provided slices. I audited the cache helpers and selector routing they invoke, and the recovery *contract* (`ValueError` = recoverable), but cannot cite `Library.*` bodies. Those two functions are marked **OUT-OF-SLICE** below.
- Labels: **PROVEN-IN-SANDBOX** = executed repro against the pinned bytes; **SOURCE-OBSERVED** = read from pinned source, not executed.

---

## LENS 1 — BUG / DATA CORRUPTION / CRASH

### [P1] `update_master_db` raises uncaught `KeyError` when `truth_version` key is absent — PROVEN-IN-SANDBOX
- **Where:** `core/story_kyouka.py:377` (`truth = data["truth_version"]`), reached via `update_master_db` (`:367`) → `_invoke(..., command=None)` (`:203`).
- **Why:** `_invoke` with `command=None` never requires `truth_version`. The author clearly intends to tolerate a missing truth (`_truth(truth) if truth is not None else None`, `:378`), but reads the key with `[]` instead of `.get()`. An `offline_fallback`/`up_to_date` report that omits the key crashes with `KeyError` (not the module's `ValueError` contract), aborting the DB-update flow.
- **Repro (executed):** fake Kyouka root + patched `subprocess.run` returning
  `{"application_version":"1.0.148","schema_version":1,"status":"offline_fallback","updated":false,"db_path":"/x/db","warnings":[]}` → `update_master_db(root)` ⇒ **`KeyError: 'truth_version'`**. (With `"truth_version":null` present it works; with `"100"` it works.)
- **Minimal fix:** `truth = data.get("truth_version")`.

### [P1] Corrupt inventory cache (non-dict family rows) crashes auto-discovery via uncaught `TypeError` — PROVEN-IN-SANDBOX
- **Where:** `core/story_workflow.py:985` (`raise TypeError("Invalid Kyouka inventory family")` in `_load_kyouka_inventory`, `:970`) vs `_is_cdn_root` `:226` (`except (OSError, StoryError, ValueError, KeyError)` — **no `TypeError`**). Propagates through `discover_workflow_paths` (`:246`, `cdn_candidate` `:269-271`) and `resolve_workflow_paths` (`:310`).
- **Why:** every other cache-validation failure raises `ValueError` (recoverable); this one path raises `TypeError`, which the discovery guard does not catch. A stale/hand-edited/partially-written `kyouka_inventory.json` whose `entries["adv"]` is a list (or any non-dict) bricks discovery.
- **Repro (executed):** `work/.local/kyouka_inventory.json = {"schema_version":1,"cdn_root":str(cand.resolve()),"truth_version":"1","manifests":["storydata2_assetmanifest"],"entries":{"adv":[]}}`; `cand` exists but has no `manifests/` or `a/adv/assetbundle/`; `raw_config={"last_opened_dir":str(cand)}`.
  `discover_workflow_paths(repo, raw_config, work_dir=work)` ⇒ **`TypeError`**; and end-to-end `resolve_workflow_paths(saved={}, env={}, repo_root=repo, raw_config=raw_config)` ⇒ **`TypeError`**.
  Contrast (executed): an invalid *row* (`ValueError`) and an empty-dict family both recover cleanly (`no-exception`).
- **Minimal fix:** change `:985` to `raise ValueError(...)` (preferred — keeps the recovery contract), or add `TypeError` to the `:226` tuple.

### [P2] `_read_zip` lets `zipfile.BadZipFile` escape its `ValueError` normalization — PROVEN-IN-SANDBOX
- **Where:** `core/story_workflow.py:1191` (`zipfile.ZipFile(checked(path))`) and `:1214` (`except (EOFError, zlib.error)` only).
- **Why:** a non-zip file raises `BadZipFile` at open; a stored member with a bad CRC raises `BadZipFile` on `archive.read`. `BadZipFile` is **not** a `ValueError`, so callers that normalize on `ValueError`/`BundleIOError` see an unexpected exception type from a corrupt return ZIP.
- **Repro (executed):** valid `results/1000001.json` ZIP, flip one payload byte (ZIP_STORED) ⇒ `_read_zip` ⇒ **`BadZipFile`**; `b"this is not a zip"` ⇒ **`BadZipFile`** at open. (Symlink member, traversal member, conflicting `.txt`/`.json`, oversize all correctly raise `ValueError`.)
- **Minimal fix:** `except (EOFError, zlib.error, zipfile.BadZipFile)` around both the open and the read.

### [P2] `_sync_ids` case-handling differs between `str` and list/tuple input → uppercase MOVIE ranges rejected — PROVEN-IN-SANDBOX
- **Where:** `core/story_workflow.py:1051` (`tokens = re.split(..., ids.strip().lower()) if isinstance(ids,str) else ids`) + the range-width gate (`len(first) != 9/7`, ~`:1058-1062`).
- **Why:** `str` selectors are lowercased; iterable selectors are **not**. `removeprefix("movie_")` then fails on `MOVIE_…`, the width gate skips both families, and the token raises “No matching Kyouka bundle”.
- **Repro (executed):** families `(ADV,MOVIE)`, entries with `movie_100100001…movie_100100099`.
  `_sync_ids("MOVIE_100100001-MOVIE_100100099", …)` ⇒ works; `_sync_ids(["MOVIE_100100001-MOVIE_100100099"], …)` ⇒ **`ValueError`**.
- **Minimal fix:** normalize iterable tokens too, e.g. `tokens = [t.strip().lower() for t in ids]` in the `else` branch.

### [P2] `_publish_dispatch` deletes the previous dispatch tree when the staged tree is absent — PROVEN-IN-SANDBOX
- **Where:** `core/story_workflow.py:1160-1165` (`dest.rename(backup)` unconditionally if `dest.exists()`; replacement only `if staged.exists()`).
- **Why:** if a destination exists but its staged replacement does not, the live job dir is moved to a `previous-…` backup and **never restored on the success path** — the dispatch dir vanishes (recoverable only by manually finding the backup).
- **Repro (executed):** `dest/important.txt="DATA"`, `staged` missing; `with _publish_dispatch(jobs,[(staged,dest)]): pass` ⇒ `dest.exists()==False`, backup `previous-staged_missing-<hex>` left in `jobs/`. (Exception-path rollback correctly restores originals — verified.)
- **Minimal fix:** only move `dest→backup` when `staged.exists()`; or restore `backup→dest` when no replacement occurred.

### [P2] `save_workflow_config` crashes (`UnicodeEncodeError`) on an existing config containing an escaped lone surrogate — PROVEN-IN-SANDBOX
- **Where:** `core/story_workflow.py:206` (`(json.dumps(data, indent=2, ensure_ascii=False)+"\n").encode("utf-8")`).
- **Why:** `load_misora_config` is tolerant and `json.loads` accepts `"\ud800"`; re-serializing with `ensure_ascii=False` then `.encode("utf-8")` raises. A config touched by another tool/hand-edit can brick every subsequent `save`.
- **Repro (executed):** config `{"story_workflow":{},"other":"\ud800"}` (written `ensure_ascii=True`); `save_workflow_config(path,{"work_dir":"/tmp/x"})` ⇒ **`UnicodeEncodeError`**.
- **Minimal fix:** `ensure_ascii=True` (or sanitize lone surrogates before dump).

### [P2] `resolve_workflow_paths` never `expanduser()`s path values — PROVEN-IN-SANDBOX
- **Where:** `core/story_workflow.py:375` (`resolved[key] = Path(text).absolute() if text else None`).
- **Why:** a saved/env `kyouka_root="~/kyouka"` becomes `<cwd>/~/kyouka` (literal `~` dir), later failing as “Invalid Kyouka installation”. `resolve_kyouka_python` *does* expanduser for the interpreter, so behavior is inconsistent.
- **Repro (executed):** `resolve_workflow_paths(saved={"kyouka_root":"~/kyouka"}, env={}, allow_auto=False)` ⇒ `kyouka_root == "/home/workspace/~/kyouka"`.
- **Minimal fix:** `Path(text).expanduser().absolute()`.

### [P2] `sync_story_bundles` reports `status="ok"` despite failed integrity checks — PROVEN-IN-SANDBOX
- **Where:** `core/story_kyouka.py:317-365` (status derived only from `errors`/`remaining`/`complete`; `:362`).
- **Why:** a chunk with `status="ok"`, `complete=True`, all results present, but `integrity_checks.passed=False` yields `KyoukaSyncReport.status=="ok"` with `integrity_passed=False` items. A caller keying off `report.status` alone can treat corrupt downloads as good (data-corruption vector if `Library.sync_cdn` trusts `status`).
- **Repro (executed):** patched `_download_chunk` returning two rows `passed=False`, `status ok`, `complete True` ⇒ `report.status=="ok"`, `integrity==[False,False]`.
- **Minimal fix:** degrade to `"partial"` when any `integrity_passed is False` (or explicitly document that callers must inspect per-item integrity).

### [P2] `_source_path` → `UnboundLocalError` when `source_names(sid)` is empty — PROVEN-IN-SANDBOX (stub-caveat)
- **Where:** `core/story_workflow.py:1021-1031` (`return path` after a `for name in names` that may not execute; no cached path).
- **Repro (executed):** family with `source_names=lambda sid:[]`, `paths={}` ⇒ **`UnboundLocalError`**. Real `story_family.source_names` likely always returns ≥1 name (out-of-slice), so this is latent.
- **Minimal fix:** `path = None` before the loop / raise a clear `ValueError` when `names` is empty.

### [P2] `_read_isolation_ledger` → `AttributeError` on a non-dict ledger — PROVEN-IN-SANDBOX (stub-caveat)
- **Where:** `core/story_workflow.py:914-915` (`ledger = worker.read(path) …; for key,case in ledger.items()`).
- **Repro (executed):** `isolation.json = [1,2,3]` with a `worker.read` that returns parsed JSON ⇒ **`AttributeError`**. Depends on whether real `worker.read` enforces dict (out-of-slice).
- **Minimal fix:** `if not isinstance(ledger, dict): raise ValueError(...)`.

### [P2] `manifest_rows` silently accepts an all-lipsync-shaped manifest with zero keyed rows — PROVEN-IN-SANDBOX (stub-caveat)
- **Where:** `core/story_workflow.py:881` (`if not rows and not saw_lipsync: raise`).
- **Why:** when `saw_lipsync` is True but `family.key` matched nothing, the function returns `{}` instead of raising “empty story manifest”, hiding an empty inventory.
- **Repro (executed):** LIPSYNC with a stricter `key` than the `saw_lipsync` regex; line `a/lipsyncothers_lipsync_y_1.unity3d,<md5>` ⇒ returns `{}` (no error). Real LIPSYNC.key may coincide with the regex (out-of-slice).
- **Minimal fix:** require `rows` non-empty regardless of `saw_lipsync`.

### [P2] `_latest_manifest` silently falls back to an older TruthVersion when the newest manifest is corrupt — PROVEN-IN-SANDBOX
- **Where:** `core/story_workflow.py:392-409` (`print("Invalid manifest:", exc); continue`).
- **Why:** newest-version corruption is reported only via `print`; the caller receives an older manifest path and may key translations to stale hashes.
- **Repro (executed):** `manifests/2/<manifest>` invalid md5, `manifests/1/<manifest>` valid ⇒ returns version **1**, prints `Invalid manifest: invalid manifest entry 1000001`.
- **Minimal fix:** emit a structured warning (logging/return) or fail closed when the newest is invalid.

### [P2] `select_targets` silently accepts unknown exact-pattern IDs (no membership check / no warning) — PROVEN-IN-SANDBOX
- **Where:** `core/story_workflow.py:846` (LIPSYNC `selected.add(part)`) and `:857` (`elif re.fullmatch(family.pattern, part): matches={part}`).
- **Why:** exact ADV/LIPSYNC IDs bypass the manifest, unlike prefix/range selectors which print “not listed”. Downstream flows then hit “missing bundle” instead of an early, clear signal.
- **Repro (executed):** `select_targets("9999999", {"1000001":…}, ADV)` ⇒ `["9999999"]`, **no stdout**; `select_targets("9999", …)` ⇒ `[]` + “9999 not listed”.
- **Minimal fix:** intersect exact matches with `manifest` (or warn when absent).

### [P2] `_scan_redirected_resources` aborts the whole scan on any `os.walk` error — PROVEN-IN-SANDBOX
- **Where:** `core/story_workflow.py:459` (`_raise_scan_error` re-raises) wired at `:484` (`onerror=_raise_scan_error`).
- **Why:** one unreadable subdirectory (EACCES) under `RedirectedResources/` aborts the entire library scan instead of skipping/warning.
- **Repro (executed):** patched `os.walk` invoking `onerror(PermissionError(13,…))` ⇒ scan raises **`PermissionError`**.
- **Minimal fix:** accumulate walk errors and continue (skip unreadable dirs with a warning).

### [P2/minor] `_bundle_chunks` accepts NUL inside bundle names — PROVEN-IN-SANDBOX
- **Where:** `core/story_kyouka.py:296` (rejects whitespace edges / `splitlines`, but not `\x00`).
- **Repro (executed):** `list(_bundle_chunks(["a\x00b"]))` ⇒ `[['a\x00b']]`. Written into `targets.txt`; Kyouka simply won’t match (no injection), but it bypasses the “literal name” intent.
- **Minimal fix:** add `"\x00" in name` to the rejection predicate.

---

## LENS 2 — OPERATIONAL / UX BLOCKER

### [BLOCK] Corrupt `kyouka_inventory.json` (non-dict family) bricks every auto-discovery command — PROVEN-IN-SANDBOX
- Same root cause as **P1 #2** (`core/story_workflow.py:985` vs `:226`). Operationally: the user cannot run *any* Story command that resolves paths until they manually delete `story_work/.local/kyouka_inventory.json`; the error is a raw `TypeError`, not an actionable message. **Fix:** `ValueError` at `:985` (then existing recovery handles it).

### [BLOCK] A hand-edited typed setting in `misora_config.json` crashes path resolution on every command — PROVEN-IN-SANDBOX
- **Where:** `core/story_workflow.py:135-146` (`normalize_workflow_config` hard-validates token budgets / timeout) called by `resolve_workflow_paths` (`:310`).
- **Why:** `load_misora_config` advertises tolerance, but a stringified budget (e.g. `"hybrid_batch_tokens":"45000"`) or bad timeout makes `normalize` raise `ValueError`, so resolution fails globally with no fallback-to-default.
- **Repro (executed):** `resolve_workflow_paths(saved={"hybrid_batch_tokens":"45000"}, env={}, allow_auto=False)` ⇒ **`ValueError`**; env `MISORA_STORY_OUTPUT_SUBDIR="."` ⇒ **`ValueError`**.
- **Minimal fix:** on invalid typed settings, warn and drop to the field default instead of raising during resolution.

### [BLOCK] `save_workflow_config` does not re-validate already-saved `output_subdir`/`web_repo` — PROVEN-IN-SANDBOX
- **Where:** `core/story_workflow.py:135` (`normalize_workflow_config` keeps path strings verbatim) vs validation only at `:369` (`resolve`) / `:189-194` (save *updates*).
- **Why:** a bad `output_subdir` already in the file survives `save` (no updates) and only explodes later at resolve time — confusing “it saved fine but now nothing runs”.
- **Repro (executed):** config `{"story_workflow":{"output_subdir":"../evil"},"keep":1}`; `save_workflow_config(path,{})` ⇒ succeeds, returns `output_subdir=="../evil"`, preserves `keep`; later `resolve_workflow_paths` raises.
- **Minimal fix:** validate `output_subdir`/`web_repo` inside `normalize_workflow_config` (or recover at resolve).

### [BLOCK/minor] `_git_process` “git not found” message hardcodes `--via web` — SOURCE-OBSERVED
- **Where:** `core/story_workflow.py:564`. Misleading for non-web git uses. **Fix:** generic “git CLI not found on PATH”.

### [BLOCK/minor] Worker instructions are Windows-only (`py -3.12 -B worker.py`) — SOURCE-OBSERVED
- **Where:** `core/story_workflow.py` `AGENT` constant (~`:656-672`), emitted for agent/zip/hybrid on all platforms. On macOS/Linux agents without the `py` launcher the documented loop fails. Project is Windows-centric, so low priority. **Fix:** platform-neutral `python3.12 -B worker.py` fallback note.

### OUT-OF-SLICE (cannot cite bodies)
- `Library.scan()` corrupt-cache recovery and `Library.sync_cdn()` error/partial paths are **after line 1288** and not in the provided slices. Verified the *contract* they rely on: `_read_kyouka_inventory` (`:961`) and `_load_kyouka_inventory` (`:970`) raise `ValueError` for recoverable corruption **except** the `TypeError` hole above; `sync_story_bundles` partial/error aggregation (`story_kyouka.py:317-365`) behaves correctly (partial→`partial`, no-paths→`error`, `complete=False`). Recommend Segment-4 cover the `Library` bodies.

---

## LENS 3 — OVERENGINEERING / BLOAT

### [OVERENG] `_sync_web_repo` fetches twice — SOURCE-OBSERVED
- `core/story_workflow.py:633-635`: `fetch origin main` then `pull --ff-only origin main` (pull re-fetches). Redundant network round-trip. **Fix:** `pull --ff-only` alone, or `fetch` + `merge --ff-only FETCH_HEAD`.

### [OVERENG] `_decode_strict_json` re-serializes the whole report just to validate — SOURCE-OBSERVED
- `core/story_kyouka.py:140-156`: full `json.dumps(..., ensure_ascii=False).encode()` on up to 32 MiB to catch NaN/surrogates doubles memory/CPU. **Fix:** `parse_constant=` rejector + targeted surrogate scan instead of a full re-dump. (Behavior is correct — see verified-robust list.)

### [OVERENG] Dead MOVIE branch in `_classify_story_entry` for this path — SOURCE-OBSERVED
- `core/story_kyouka.py:160-167` iterates `(ADV, MOVIE, LIPSYNC)`, but `list_story_bundles` only ever requests `_MANIFESTS=(ADV,LIPSYNC)` (`:259`), so MOVIE never matches here. Minor dead code.

### [OVERENG] Legacy boolean positional shim in `_dispatch_options` — SOURCE-OBSERVED
- `core/story_workflow.py:812-816`: retains an old 3-positional-arg boolean form. Small and documented; remove once callers migrate.

### [OVERENG] Unbounded `previous-…` dispatch backups — SOURCE-OBSERVED (backup creation PROVEN)
- `core/story_workflow.py:1160-1162`: every resend leaves a `previous-<name>-<hex>` tree under `jobs/` with no pruning → disk bloat. **Fix:** cap/prune retention.

### [OVERENG] `_read` calls `path.resolve()` on every text read — SOURCE-OBSERVED
- `core/story_workflow.py:413-414`: filesystem I/O + symlink follow purely to re-check the `.unity3d` suffix (already checked on the raw path); `resolve()` can also raise on symlink loops. **Fix:** drop the `resolve()` suffix check.

---

## Verified-robust (no finding — executed against pinned bytes)
- **Strict JSON** (`story_kyouka.py:140`): duplicate keys, `NaN`/`Infinity`, escaped lone surrogate, `1e999`, non-dict, invalid UTF-8, >32 MiB, deep nesting → all normalized to `ValueError`. ✔
- **Version gate** (`:221`): `1.0.147`/`1.0`/missing → upgrade `ValueError`; `1.0.148`/`1.0.149`/`1.1.0`/`2.0.0` accepted; schema/command mismatch rejected. ✔ (Note: `update_master_db` intentionally has **no** min-version gate — `1.0.99` accepted; confirm this is intended.)
- **`_bundle_chunks`** (`:292`): 20 000 names → 3 chunks, max 9500 items / ≤2 MiB, order preserved, byte accounting exact; whitespace/newline/empty/oversize names rejected. ✔
- **`bundle_metadata`** (`:248`): size 0 / bool / md5 `""` / missing keys rejected; uppercase md5 lower-cased; `(None,None)` allowed. ✔
- **`_validate_bundle_relpath`** (`:170`): `..`, absolute, symlink-escape rejected; `None`→`None`; valid nested preserved. ✔
- **`resolve_kyouka_python`** (`:114`): nonexistent bare name → `ValueError`; configured file → abs path; venv→`sys.executable` fallback. ✔
- **`list_story_bundles`** (`:259`): duplicate identity / unexpected manifest / incomplete / version-mismatch rejected; valid parse OK. ✔
- **`sync_story_bundles`** (`:317`): partial→`partial`, no-paths→`error`, settings-convert-enabled / output-mismatch → `ValueError`. ✔
- **Token helpers** (`workflow:108,769,784`): `validate_batch_tokens` bounds/type; `partition_episodes` fuzz (300 cases) never exceeds `batch_size`, preserves multiset; `partition_episodes_by_tokens` fuzz (300 cases) cost/oversized-flag/preservation all correct; `estimate_episode_tokens` integer math matches `ceil(quarters/4*2.2)` + context//3, floor 500. ✔
- **`_validate_dispatch`/`_dispatch_options`** (`:812-831`): legacy bool shim, agent+tokens, size+tokens, publish mutual-exclusion/hybrid-only all enforced. ✔
- **`_read_zip`** (`:1188`): symlink/traversal/conflicting/oversize members → `ValueError`; valid parse OK. ✔
- **`lock`** (`:887`): non-reentrant second acquire → `BlockingIOError`. ✔
- **`_local_status`** (`:1034`): missing/outdated(size)/outdated(md5)/up_to_date/md5-None all correct. ✔
- **Inventory round-trip** (`:999`/`:970`): save→load preserves version/hashes/paths; cross-root cache correctly ignored. ✔ (But single-family save clobbers the other family’s cache — `_save_kyouka_inventory:1000` rebuilds `entries` for all families from a single-family report; ADV-only save ⇒ LIPSYNC load `(None,{}, {})`. PROVEN. Cache-thrash, not corruption; confirm `Library.scan` always lists both manifests.)
- **`_git_process`** credential redaction (`:567`) redacts `user:pass@`; **`_WEB_REPO_SLUG`** (`:47`) accepts `"../.."` (PROVEN) — slug is only used in prompt text within these slices, so low risk here, but tighten if it ever feeds a path/ref.

## Priority summary
| Sev | Count | Headline |
|-----|-------|----------|
| P1 | 2 | `update_master_db` `KeyError` (`kyouka:377`); corrupt-cache `TypeError` bricks discovery (`workflow:985`/`226`) |
| P2 | 11 | `BadZipFile` escape; `_sync_ids` case; `_publish_dispatch` data-loss; surrogate save crash; `~` expansion; integrity-`ok`; latent `UnboundLocalError`/`AttributeError`/empty-manifest; stale-manifest fallback; silent exact-ID; scan abort; NUL name |
| BLOCK | 3 (+2 minor) | discovery brick; typed-config brick; save/resolve validation gap |
| OVERENG | 6 | double fetch; full re-dump; dead MOVIE branch; legacy shim; unbounded backups; per-read `resolve()` |

**Top 3 to fix before Feature Freeze:** (1) `workflow:985` `TypeError`→`ValueError` (unblocks all discovery + removes the P1/BLOCK), (2) `kyouka:377` `data.get("truth_version")`, (3) `workflow:1214/1191` catch `zipfile.BadZipFile`.