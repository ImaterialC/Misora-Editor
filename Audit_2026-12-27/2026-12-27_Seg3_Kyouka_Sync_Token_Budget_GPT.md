# Segment 3 Blind Adversarial Audit — Kyouka Sync & Token Budget

- **Target:** `ImaterialC/Misora-Editor`
- **Version / pin:** `v1.5.9`, `main@24380f09d8db820cfea581655af3e73e7e49800a`
- **Scope:** `core/story_kyouka.py` (entire file); `core/story_workflow.py` configuration/path/token-budget code through line 1288, plus the explicitly requested `Library.sync_cdn()` and `Library.scan()` implementations (lines 1316–1505).
- **Audit posture:** read-only source audit and isolated sandbox experiments. No application source was changed.
- **Evidence labels:** `PROVEN-IN-SANDBOX` means the trigger was executed against the pinned source; `SOURCE-OBSERVED` means the defect follows directly from the inspected implementation but was not exercised end-to-end.

## Executive summary

| Lens | Result | Finding |
|---|---:|---|
| BUG / DATA CORRUPTION / CRASH | 2 | `P2` malformed family cache can crash scan/sync; `P2` empty `manifests/` directory suppresses first-discovery baseline persistence |
| OPERATIONAL / UX BLOCKER | 0 | No additional blocker proven in the requested scope |
| OVERENGINEERING / BLOAT | 0 | No material bloat finding substantiated |

The strict JSON parser, bundle-list chunking, traversal checks, CLI exit handling, and normal manifest-free TruthVersion baseline path behaved as intended in the executed probes and existing targeted contract tests. The real CDN packet/token calibration experiment could not be performed because the stated CDN sample bundles and separate Canonical Glossary v4 directory were not present in the mounted workspace.

---

## Findings

### S3-01 — Malformed family cache escapes `Library.scan()` exception boundary

- **Severity:** `P2` — crash on corrupted local state
- **Evidence:** `PROVEN-IN-SANDBOX`
- **Locations:**
  - `core/story_workflow.py:983–985` — family rows are fetched and a non-dict raises `TypeError`.
  - `core/story_workflow.py:1422–1425` — `scan()` catches `ValueError`, `KeyError`, `StoryError`, and `OSError`, but not `TypeError`.
  - Also affects sync/path discovery: `core/story_workflow.py:1342–1349` calls the loader during `sync_cdn()`; `core/story_workflow.py:219–227`'s `_is_cdn_root()` exception boundary likewise omits `TypeError`.

**Concrete trigger**

A syntactically valid cache with the correct CDN root and schema header but a wrong-type family member:

```json
{
  "schema_version": 1,
  "cdn_root": "<current CDN root>",
  "truth_version": "100",
  "manifests": ["storydata2_assetmanifest"],
  "entries": {"adv": []}
}
```

`_load_kyouka_inventory()` reaches `rows = data["entries"].get(family.name)` and raises `TypeError("Invalid Kyouka inventory family")`. Calling `Library.scan()` with this file reproduced the uncaught `TypeError` and terminated the scan instead of discarding the bad cache and falling back to the on-disk manifest.

**Impact**

A damaged or manually edited `.local/kyouka_inventory.json` can make scanning fail even when the normal disk manifest is available. The same malformed cache can abort `sync_cdn()` and auto-discovery.

**Minimal fix**

Treat wrong-type family rows as invalid cache data using `ValueError` consistently, or add `TypeError` to the narrowly scoped cache-load recovery boundaries in `scan()`, `_is_cdn_root()`, and the `sync_cdn()` cache-loading path. Prefer a single cache-validation exception type so callers do not need broad `except Exception` handling. Add tests for `entries.adv` as `[]`, `null`, and a scalar.

### S3-02 — Existing but empty `manifests/` directory prevents discovery-baseline preservation

- **Severity:** `P2` — loss of first-discovery/change baseline
- **Evidence:** `PROVEN-IN-SANDBOX`
- **Locations:**
  - `core/story_workflow.py:1403–1412` — baseline snapshots are saved only when `not (cdn / "manifests").is_dir()`.
  - `core/story_workflow.py:392–410` — `_latest_manifest()` requires a valid numeric-version manifest file; mere directory existence is not sufficient.

**Concrete trigger**

1. Start with a manifest-free CDN root that contains an empty `manifests/` directory.
2. Run `Library.sync_cdn()` against Kyouka TruthVersion `100`.
3. Advance to TruthVersion `101` and run sync again.

The sandbox fixture reproduced the condition. Both syncs returned success, but none of `.local/inventory.json`, `.local/inventory-lipsync.json`, or `.local/inventory-movie.json` was created. The existing manifest-free contract test covers the case where `manifests/` does not exist and verifies baseline creation; the empty-directory variant exposes the gap.

**Impact**

The comment at lines 1403–1404 says the snapshot preserves the first discovery baseline when there is no previous on-disk manifest. The implementation instead uses directory existence as a proxy for a usable manifest. An empty or non-versioned `manifests/` directory skips snapshot creation. On later TruthVersion advances, the cache is replaced with the newer inventory and the original baseline is no longer available. `scan()` can then only compare against the current cache, losing the intended first-discovery `new`/`changed` comparison.

**Minimal fix**

Determine whether a *usable* on-disk manifest exists for each relevant family/version (e.g. use `_latest_manifest()` or a shared manifest-discovery helper), rather than testing only `manifests.is_dir()`. Preserve the baseline whenever no valid prior manifest is available. Add a regression test with an existing-but-empty `manifests/` directory and consecutive TruthVersion advances.

---

## Experiment record

### 1. `core/story_kyouka.py` — mocked subprocess and input-hardening probes

| Required probe | Result |
|---|---|
| Truncated JSON | Rejected as `ValueError` |
| Duplicate object keys | Rejected as `ValueError` |
| `NaN` / `Infinity` | Rejected by strict re-serialization (`allow_nan=False`) |
| Escaped lone surrogate | Rejected during UTF-8 encoding |
| Oversized stdout (`MAX_KYOUKA_STDOUT_BYTES + 1`) | Rejected before JSON parsing |
| Bundle list of 9,501 names | Split into chunks of 9,500 and 1 |
| `../`, nested traversal, drive-qualified and UNC bundle paths | Rejected by safe-relative-path validation |
| Reordered `sync_bundles` results | Accepted; matched by name rather than positional order |
| Missing result row in partial report | Returned incomplete/error report; no false complete success |
| Duplicate result row | Rejected as unexpected/repeated |
| Exit code `1`, status `partial` / `error` | Accepted as a partial CLI report and subjected to row/completeness validation |
| Exit code `1`, status `ok` | Rejected |
| Exit code `2` | Converted to Kyouka upgrade-gate `ValueError` |
| Exit code `130` | Raised `KeyboardInterrupt` |
| Timeout | Converted to `ValueError("Kyouka timed out ...")` |
| `--update-master-db` | Existing targeted contract test passed, including update status and timeout/config persistence behavior |
| `.venv` interpreter layout | On POSIX, both layouts present selected `.venv/Scripts/python.exe`; POSIX-only `bin/python` is covered by the existing interpreter contract test |

The Windows-vs-POSIX probe was a layout simulation on the POSIX sandbox, not execution on a native Windows host. No native Windows claim is made.

### 2. `kyouka_inventory.json` lifecycle

- Existing targeted `test_sync_check_only_grouped_download_inventory_precedence_and_baselines` passed. It exercises manifest-free discovery, Kyouka inventory creation, family scans, TruthVersion `100 → 101 → 102`, preservation of first-discovery snapshots, and precedence when lower (`99`) and higher (`103`) disk manifests are added.
- Corrupted JSON syntax / duplicate-key / oversize behavior is covered by the shared strict decoder. Wrong-type `entries.<family>` was additionally exercised and exposed S3-01.
- CDN-root mismatch returns `(None, {}, {})` before interpreting the rest of the old cache. This is intentional stale-cache invalidation: cached paths/hashes are not reused across roots. A mismatched-root cache therefore behaves as a cache miss, not as a trusted inventory.
- The existing-but-empty `manifests/` directory case was separately executed and exposed S3-02.

### 3. Token estimator and partitioner

- Existing `test_phase4_token_config_direct_reply_and_oversized_contract` passed.
- Synthetic packet probes confirmed the estimator returns an integer and applies its minimum floor (`500`); longer mixed-language packets increase the estimate.
- `batch_tokens=4000` and `500000` are accepted; `3999`, `500001`, `True`, and `4000.0` are rejected by strict integer/range validation.
- A single episode above the effective cap is emitted alone and marked oversized. Multi-arc queues preserve sorted coverage and arc grouping behavior in the tested inputs.
- `_dispatch_options` / `_validate_dispatch` reject simultaneous `--batch-size` and `--batch-tokens`, reject either batch option for `--via agent`, and validate the separate `--batch-size` range.
- Direct fuzzing of `token_map` showed that booleans, floats, and negative values are not validated by `partition_episodes_by_tokens()` itself. The production caller currently populates this map exclusively from `estimate_episode_tokens()`, which returns an integer, so this is recorded as an input-contract hardening opportunity rather than a production finding. If this helper is intended to accept arbitrary callers, validate every map value as a positive exact `int` before packing.

**Unavailable real-data validation:** The mounted workspace contained only `Misora-Editor-main.zip`. It did not contain the separately named Canonical Glossary v4 directory or CDN sample bundles (`storydata`, `love`, `gacha`, `movie`). Therefore no real packets were extracted and no claim is made that the heuristic is calibrated to actual tokenizer counts. The repository's own glossary files are not substituted for the explicitly requested external Glossary v4 input.

---

## Existing targeted tests

Executed against the uploaded source tree, whose two audited files were verified byte-for-byte by Git blob SHA against the requested commit:

- `StoryKyoukaContractTests.test_kyouka_reports_strict_json_and_upgrade_gate`
- `StoryKyoukaContractTests.test_kyouka_root_guard_interpreter_path_and_bundle_traversal`
- `StoryKyoukaContractTests.test_kyouka_update_db_timeout_and_config_persistence`
- `StoryKyoukaContractTests.test_sync_check_only_grouped_download_inventory_precedence_and_baselines`
- `StoryPacketAndWorkerV4Tests.test_phase4_token_config_direct_reply_and_oversized_contract`

**Result:** 5 tests passed.

## Disposition

1. Fix S3-01 before relying on cache recovery under corrupted local state.
2. Fix S3-02 to preserve discovery baselines whenever no valid disk manifest exists, not merely when the directory is absent.
3. Run the requested real-bundle packet extraction/token calibration once the missing Glossary v4 and four CDN sample bundles are supplied.
4. No source modifications were made as part of this audit.
