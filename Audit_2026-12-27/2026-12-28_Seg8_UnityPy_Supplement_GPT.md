# Segment 8 — Blind Adversarial Backend Audit Supplement

**Audit date:** 2026-12-28  
**Target:** ImaterialC/Misora-Editor `v1.5.9`, pinned revision `24380f09d8db820cfea581655af3e73e7e49800a`  
**Execution source:** uploaded `Misora-Editor-main.zip`  
**Status:** **PARTIAL — UnityPy runtime prerequisite blocked by sandbox network/DNS failure**  
**Independence note:** This supplement was prepared from the uploaded source and pinned GitHub revision; the existing primary Segment 8 report was not used as an audit premise.

## 1. Executive summary

The pinned source was checked against GitHub at the exact requested revision. All 22 scoped files have local Git blob hashes identical to the corresponding files fetched from that revision. The uploaded archive also contains the Canonical Glossary v4 directory and four real `.unity3d` samples.

Three defects were reproduced or directly exercised in the sandbox:

| Finding | Lens 1 classification | Evidence | Location | Summary |
|---|---|---|---|---|
| `S8-XUAT-001` | **P1** | `PROVEN-IN-SANDBOX` | `core/xuat_cleanup.py:704-738, 945-967, 1065-1097` | Replacing a source file's parent directory with a symlink after cleanup fingerprint capture redirects the cleanup replacement outside the configured XUAT root when the external file has the same bytes. |
| `S8-MTL-001` | **P1** | `PROVEN-IN-SANDBOX` | `core/mtl_engine.py:399-403`; `core/ngui_tags.py:158-167` | Generic MTL tag restoration silently accepts missing, duplicated, or reordered mask markers; the resulting output can lose or duplicate formatting tags. |
| `S8-ATLAS-001` | **P2** | `PROVEN-IN-SANDBOX` | `core/mtl_plugins/atlas_supervisor.py:400-413, 722-729, 920-931` | Concurrent ATLAS worker termination can execute the worker kill callback more than once because `_closed` is not protected by a lock. Win32 handle consequences are source-observed only. |

No independent Lens 2 `BLOCK` finding was proven. No Lens 3 `OVERENG` finding met the evidence threshold; none is reported. The cleanup rollback test confirmed **per-file recovery, not whole-batch atomicity**, but that behavior alone was not classified as a defect.

**UnityPy hard gate not met:** installation of UnityPy failed because the sandbox could not resolve the package index. `UnityPy` could not be imported, so `UnityPy.load()` was not run on any sample. The four supplied real bundles are inventoried by filename, byte size, SHA-256 and file header only. Their Unity object counts/types, TextAsset names, path IDs, extracted story/subtitle/LipSync payloads, decompression errors, and the actual Misora bundle parser/search path remain unverified. The source-level and mocked fallback tests below must not be mistaken for real bundle execution.

The real Canonical Glossary v4 directory did load and validate through the production catalog/desktop modules. Its XU003 guard and CSIF nonce/session/document checks were exercised using actual data.

## 2. Scope and pinned revision verification

### 2.1 Revision verification

The reference commit exists at:

`https://github.com/ImaterialC/Misora-Editor/commit/24380f09d8db820cfea581655af3e73e7e49800a`

The uploaded ZIP was extracted to `/mnt/data/seg8audit/Misora-Editor-main`. Each local scoped file was hashed using Git's blob SHA-1 construction (`SHA1("blob " + byte_length + NUL + content)`) and compared with the blob SHA returned by GitHub at the exact pinned commit. **22/22 matched.** No application source or dependency declaration was changed.

| Scoped file | Verified Git blob SHA |
|---|---|
| `core/xuat_index.py` | `835cd59069c278b652878b6f9672a1ecdd9fe5e7` |
| `core/xunity_sync.py` | `ac191d20fe811558930fd8430efa9ef974eab096` |
| `core/xuat_cleanup.py` | `1e57862d093df22d2e7feb570c8869d40678440b` |
| `core/search_engine.py` | `4b7ffa0434bd7e05cc10a58a81c0683c18c753ed` |
| `core/mtl_engine.py` | `73d147ee58439aaee66d4d2f57866b41969ae89f` |
| `core/security.py` | `726bda4bc845a462bf607b56c94822ba40991b45` |
| `core/ai_prompt_presets.py` | `e7c0e683e933ad60166cbfc9e877fceb0b027a32` |
| `core/mtl_plugins/__init__.py` | `9af66a0ae9190aedad1c363d5dbab1892357aa20` |
| `core/mtl_plugins/atlas_plugin.py` | `b52e9d552aae49e664c92b15385b32b4f2997676` |
| `core/mtl_plugins/atlas_supervisor.py` | `a58480ed90a06f32f9f3971fa9c129f15e934177` |
| `core/mtl_plugins/atlas_worker.py` | `d3c3908a7b92ec880029f6a20e73212ad11041ae` |
| `core/mtl_plugins/custom_http_plugin.py` | `629f1af53cc99062813d395d69b1f41d17926746` |
| `core/mtl_plugins/http_transport.py` | `e0d83b79043a72d0d420d4a1fcd67e15ca23d20f` |
| `core/mtl_plugins/sugoi_plugin.py` | `b87a3459658c6bf17fe34e89db3f5138dd2713db` |
| `core/mecab/__init__.py` | `54973b90f010ba893a32fbd73681fcce9a18ac37` |
| `core/mecab/config.py` | `00b87df78d1f1d3d27da1acf6658dca9cff83fb9` |
| `core/mecab/formatter.py` | `8792efd5f80f1eb221fbe58ce6c3c83bb76d0147` |
| `core/mecab/python_backend.py` | `9a31d4515c0052447902762aab952c14a9e2e02c` |
| `core/mecab/runtime.py` | `f63b1e26b3956a700f3da741767ac8889e2b963f` |
| `core/mecab/supervisor.py` | `1d269f5b5bd102b4f891bf8ab85ded204a0b5200` |
| `core/glossary_v4/desktop.py` | `cfd2dcedf1f6510c07ad037a7a3afd1d6cc991d2` |
| `core/glossary_v4/desktop_story.py` | `9e3cf5f9e270e2caa8a209550c5c359227866aac` |

External call sites were inspected only where needed to establish effects or guard ownership: `core/bundle_io.py`, `core/ngui_tags.py`, `misora.py`, and relevant tests. The pre-existing primary report was checked for existence in `ImaterialC/A`; it was not overwritten.

### 2.2 Audit scope

Deep source review and focused checks covered the requested XUAT index/sync/cleanup modules; search engine; MTL, security and prompt presets; all named MTL plugin modules; all named MeCab modules; and both Desktop Glossary v4 modules. Real-bundle runtime validation is the exception described above.

## 3. Environment and dependency verification

| Item | Observed value |
|---|---|
| OS | `Linux-6.18.64-x86_64-with-glibc2.41` |
| Python | `3.13.5` (`/opt/pyvenv/bin/python`) |
| pip | `25.1.1` |
| pytest | `9.0.2` |
| Xvfb | `/usr/bin/Xvfb`; `/usr/bin/xvfb-run` available |
| UnityPy | **Not installed**; `find_spec` returned `None`; import raised `ModuleNotFoundError` |
| Brotli | `1.2.0` |
| LZ4 | `4.4.5` |
| Pillow | `12.3.0` |
| Requests | `2.32.5` |

The required installation command was attempted:

```text
python -m pip install UnityPy --disable-pip-version-check
```

Pip retried the package-index request five times and failed with `Temporary failure in name resolution`; it ended with `Could not find a version that satisfies the requirement UnityPy`. The direct package-host download also failed because DNS/network access was unavailable. Alternate visible Python executables were the same Python 3.13.5 environment; no UnityPy installation or cached wheel/source was found under the checked local package/cache locations. No repository requirements or application installation were modified.

The reproducible smoke script `experiments/unitypy_smoke.py` records `ModuleNotFoundError` and explicitly sets `unitypy_load_executed: false`. This is a failed prerequisite, not a successful smoke test. Therefore there is no UnityPy version to report.

## 4. Detailed findings

### S8-XUAT-001 — Cleanup can follow a substituted parent directory outside the XUAT root

- **Classification:** Lens 1 — BUG / DATA CORRUPTION; **P1**.
- **Evidence:** `PROVEN-IN-SANDBOX`.
- **Exact locations:** `core/xuat_cleanup.py:704-738` (`_atomic_write_verified_bytes`); `:945-967` (preparation and source fingerprint checks); `:1065-1097` (last source read/hash verification and replacement).
- **Reproduction:** Run `experiments/seg8_cleanup_toc.py`. It creates a normal indexed XUAT path, captures the source fingerprint and cleanup candidate, then renames the original parent directory and replaces the original parent path with a symlink to an external directory holding a file with byte-identical content. It invokes the real `execute_cleanup()` path with unarchived deletion explicitly enabled for the test.
- **Actual behavior:** `execute_cleanup()` reported the in-root candidate as modified and returned no operation error. The external symlink target was changed from `target=inside\nkeep=stay\n` to `keep=stay\n`; the original file retained under the renamed original parent remained unchanged. The configured root path was a symlink at completion.
- **Expected behavior:** A destructive cleanup operation must abort if any parent directory or target object has been replaced, becomes a symlink/reparse point, or resolves outside the roots validated during indexing/preflight.
- **Root cause:** Content fingerprints verify the bytes at the pathname, not the identity of the directory chain. The final `read_bytes()` checks at `:1068-1077` and `:1082-1094` follow the substituted parent path. `_atomic_write_verified_bytes()` then creates its temporary file under `target_path.parent` and calls `os.replace()` at `:712-725`, also resolving the parent path after the substitution. Matching bytes in the external file satisfy the hash checks, so content equality does not close this path-identity race.
- **Impact:** A concurrent local actor able to replace a parent directory can redirect an otherwise authorized XUAT cleanup edit to a file outside the configured XUAT root. This is a destructive path-boundary failure, not merely a stale-index read issue.
- **Minimal fix:** Pin and validate directory identity across preflight and commit, and perform the temporary write and replacement relative to a verified directory handle (with no-follow/reparse protections). Rechecking path strings immediately before `os.replace()` alone still leaves a smaller race between the check and replacement. Retain the opened file/parent identity or equivalent OS file IDs and reject any changed ancestor.

### S8-MTL-001 — Generic MTL tag restoration is fail-open on missing or repeated markers

- **Classification:** Lens 1 — BUG / DATA CORRUPTION; **P1**.
- **Evidence:** `PROVEN-IN-SANDBOX`.
- **Exact locations:** `core/mtl_engine.py:399-403`; restoration implementation `core/ngui_tags.py:158-167`.
- **Reproduction:** Run `experiments/seg8_search_glossary.py` or reproduce with `MTLConfig(protect_tags=True, use_xuat_cache=False)` and a stubbed provider result. Input `[b]Hello[/b]` is masked before the provider call. Have the provider return `Hello` with both `__M_0__` and `__M_1__` omitted; repeat with one marker duplicated or the pair reordered.
- **Actual behavior:** The real `MTLEngine.translate()` orchestration returns `Hello` if the provider omits markers. Duplicating the opening marker produces duplicate `[b]` markup; reordering markers reverses the resulting tag sequence. The `TagMasker.unmask()` implementation only substitutes tokens that are present; it does not compare the received marker multiset/order with the original `tag_map`.
- **Expected behavior:** With `protect_tags=True`, a provider response that has lost, duplicated, or reordered protected markers should be rejected or quarantined before being returned as a translation. It should not silently return structurally altered text.
- **Root cause:** `MTLEngine.translate()` invokes `TagMasker.unmask()` and immediately returns the result. `unmask()` has no expected-marker validation, count validation, or order check. The generic provider path therefore relies on a model/provider to preserve opaque markers perfectly. The offline custom plugin's separate `expected_markers` protocol does not validate the generic paths.
- **Impact:** Translated game dialogue can lose or duplicate formatting tags and associated tag boundaries. Depending on markup semantics this can change rendering or corrupt downstream story text.
- **Minimal fix:** Carry the expected token sequence into the generic post-provider validation stage. Require each token exactly once and in its original order (or define a strict valid reordering model if the markup explicitly permits it), then restore; on mismatch raise a typed translation error and do not return the modified text.
- **Negative check:** Existing literal marker-like source text such as `__M_0__` and whitespace variants of that marker did not collide with newly assigned IDs in the mask phase; those collision checks passed. The defect is the unvalidated provider response, not mask-ID allocation.

### S8-ATLAS-001 — Concurrent ATLAS termination invokes the kill callback twice

- **Classification:** Lens 1 — BUG / CRASH / RESOURCE LIFECYCLE; **P2**.
- **Evidence:** `PROVEN-IN-SANDBOX` for the duplicate callback; Win32 handle effect is `SOURCE-OBSERVED` only.
- **Exact locations:** `core/mtl_plugins/atlas_supervisor.py:400-413` (`_WorkerHandle.terminate()`); `:722-729` (`shutdown()`); `:920-931` (active translation finalizer). The Win32 callback's unsynchronized process/job handle references are at `:594-610`.
- **Reproduction:** Run `experiments/seg8_atlas_terminate_race.py`. A deterministic trace barrier synchronizes two threads after both have evaluated the `_closed` guard at line 401 but before line 403 marks the handle closed.
- **Actual behavior:** Both calls proceed and invoke `_kill_fn`; the measured callback count is `2`, both threads finish, and `_closed` ends as `True`. In the supervisor, shutdown and the active translation finalizer can both retain the same worker handle and call `terminate()`.
- **Expected behavior:** Termination must be idempotent under concurrent calls: exactly one caller owns the process/job teardown and stream closure.
- **Root cause:** `_closed` is a plain boolean check/set without a lock. The Win32 kill closure snapshots and clears `proc_ref` / `job_ref` without synchronization before calling `TerminateProcess` and `CloseHandle`. A concurrent interleaving can make both callers enter cleanup.
- **Impact:** Duplicate process termination and duplicate handle-close attempts are possible during shutdown/cancellation races. The sandbox proved duplicate callback dispatch; it did not execute `CloseHandle` on Windows. A duplicate close against a recycled numeric handle can be hazardous, so Windows runtime severity is not overstated here.
- **Minimal fix:** Add a per-handle close lock and atomically claim `_closed` before running `_kill_fn`, then detach/snapshot process and job handles under the same ownership lock. The MeCab `_WorkerHandle.terminate()` already demonstrates the corresponding `_close_lock` pattern (`core/mecab/supervisor.py:719-728`).

## 5. Mandatory Experiment Group 1 — XUAT stack

### 5.1 Encoding, EOL, corruption and health semantics

`experiments/seg8_probe.py` exercised a real `build_xuat_index()` call against temporary test files:

| Case | Actual result |
|---|---|
| Mixed `CRLF` + `LF` | Both dictionary values parsed (`one`, `two`). |
| UTF-8 BOM | Parsed value `value`. |
| UTF-16LE BOM | Parsed value `value16`. |
| Corrupt bytes in 1 of 4 files | `ScanHealth.PARTIAL`; `complete=True`; three good siblings remained indexed, with four valid dictionary entries. The corrupt file was in `decode_skipped_files`, not `blocking_skipped_files`. |
| Traversal error in one child directory | Controlled `os.scandir` `PermissionError` injection produced `ScanHealth.ERROR`; `complete=False`; the good sibling file remained indexed and its value `v` remained available; the blocked directory was in `blocking_skipped_files`. See `experiments/seg8_xuat_health_error.py`. |
| Disguised cleanup archive | A text file containing the cleanup archive header was excluded and did not contribute a dictionary entry. |
| Symlink at scan time | Symlink was not indexed and was recorded as excluded. |
| Parent symlink after indexing, indexed read | `read_indexed_source()` rejected the substitution with `_UnsafePath: Links and junctions are excluded`. |
| Parent symlink after indexing, cleanup operation | Cleanup bypassed that indexed-read guard and followed the substituted parent chain; see `S8-XUAT-001`. |
| Paths outside configured roots | The index reader rejects roots/path mismatch (`core/xuat_index.py:504-547`). The destructive cleanup race is the demonstrated exception in the cleanup path. |
| Backslash parity | Existing MAP-063 parity assertions passed. Real newline and odd/even backslash cases follow the explicit representation contract; literal `\n` input is represented with doubled backslashes to avoid creating a false newline. |

`ScanHealth.PARTIAL` and `ScanHealth.ERROR` have materially different semantics. A decode failure is classified non-blocking and does not make the index incomplete; a traversal/I/O failure is blocking and sets `complete=False`. Valid siblings can remain accessible in either case, but the `ERROR` result correctly signals that the scan is incomplete. Relevant implementation: `core/xuat_index.py:265-282, 310-312, 582-588, 654-717, 720-740`.

### 5.2 Cleanup rollback granularity

The controlled failure in `experiments/seg8_cleanup_toc.py` let the first file replacement complete, then made the second replacement take effect and raise. The cleanup handler restored the failing second file from its original bytes, left the third (not-yet-processed) file untouched, and did **not** roll back the first successfully completed file. The report lists the first file in `modified_files`, the second in `rolled_back_files`, and the third in `untouched_files`.

This establishes **per-file transaction/rollback, not whole-batch atomicity**. It is consistent with the loop and rollback handling at `core/xuat_cleanup.py:1021-1142`; no standalone defect is assigned for this behavior. The injected exception is retained in the report's error list even though the failing file was restored.

### 5.3 Reproducibility

- `experiments/seg8_probe.py` / `.json`
- `experiments/seg8_cleanup_toc.py` / `.json`
- `experiments/seg8_xuat_health_error.py` / `.json`

All generated XUAT fixtures were temporary and outside the repository.

## 6. Mandatory Experiment Group 2 — Security, MTL plugins and MeCab

### 6.1 URL and redirect validation

Exercised validators and redirect handler without contacting external services:

- Offline HTTP endpoints reject non-loopback hosts, legacy/noncanonical IPv4 literals (`127.1`, integer-form IPv4, octal-looking IPv4), URL userinfo, leading/trailing whitespace, control characters, backslashes, malformed/out-of-range ports, IPv6 zone IDs, and unbracketed IPv6. Numeric `127.0.0.1`, `[::1]`, and IPv4-mapped loopback `[::ffff:127.0.0.1]` are accepted. See `core/mtl_plugins/http_transport.py:93-172`.
- LLM endpoint validation rejects plaintext HTTP with a non-loopback API-key destination, noncanonical/non-loopback numeric hosts and malformed/out-of-range ports; it accepts HTTPS and numeric loopback IPv4/IPv6. The LLM validator is less strict than the offline transport validator: `urlparse` accepts surrounding whitespace/control characters in some test strings and HTTPS userinfo is not explicitly rejected. The tests did not establish an exploitable credential leak through the actual network stack, so these differences are recorded as hardening observations, not findings. See `core/mtl_engine.py:154-185`.
- HTTPS-to-HTTP redirect downgrade was rejected.
- Cross-origin redirects stripped `Authorization` and `Cookie`; cross-port redirects stripped them too. Same-origin redirects preserved them. See `core/mtl_engine.py:51-91`.

### 6.2 Secret persistence and serialization

On Linux, `protect_secret()` returns plaintext when DPAPI is unavailable; `unprotect_secret()` leaves `dpapi:` data untouched. `MTLConfig.to_dict(secure=True)` persisted DeepL and LLM API keys as plaintext, while dropping a non-DPAPI custom offline bearer token rather than persisting it. Deserialization restored the DeepL/LLM plaintext keys and returned the custom token empty. This is consistent with the explicit non-Windows behavior documented in `core/security.py:33-44, 80-91` and `core/mtl_engine.py:225-237, 280-289`.

Therefore **`secure=True` does not mean encrypted persistence on non-Windows** for DeepL/LLM keys. The custom offline HTTP token is handled more conservatively and is not persisted without DPAPI. Windows `CryptProtectData` / `CryptUnprotectData` runtime behavior was not tested because this audit ran on Linux. The existing DPAPI test that expects encrypted data failed on Linux for that platform reason; it is not classified as an application defect.

### 6.3 Prompt and tag masking

- Pre-existing content resembling `__M_0__` and whitespace-altered marker spellings did not collide with allocated IDs in the tested mask cases.
- Missing, duplicated and reordered returned markers are accepted by the generic restoration path, producing the P1 data-integrity finding `S8-MTL-001`.
- Prompt presets and the provider dispatch paths were source-reviewed; no separate prompt-template defect was established in the executed tests.

### 6.4 Supervisor / process lifecycle

- The ATLAS handle termination race is `S8-ATLAS-001`.
- ATLAS supervisor logic uses generation checks around worker startup, request dispatch, cancellation, and shutdown (`core/mtl_plugins/atlas_supervisor.py:812-931`). MeCab uses a close lock in its worker handle (`core/mecab/supervisor.py:719-728`).
- The ATLAS Win32 spawn path creates/assigns process and job handles and uses a kill-on-close job lifecycle in source; the code also contains explicit generation fences. Windows process-launch cancellation, blocked-pipe shutdown, Job Object child termination, handle reuse and orphan-process behavior were **not** runtime-tested on this Linux host.
- No MeCab supervisor lifecycle defect was confirmed in the executed Linux tests. Four tests in the headless batch were skipped; Windows-only behavior remains source-observed rather than proven.

## 7. Mandatory Experiment Group 3 — Search and Desktop Glossary

### 7.1 Search normalization

The actual `ProjectSearchEngine._norm_search_with_spans()` and matcher implementation were called directly. Tested inputs included:

- decomposed `e + COMBINING ACUTE` and composed `é`;
- full-width Latin `ＡＢＣ`;
- ligature `ﬃ` expansion;
- decomposed voiced kana `か + COMBINING DAKUTEN` and composed `ガ`;
- repeated spaces and non-breaking space;
- `Straße` case-fold expansion;
- repeated dash normalization.

Normalization produced the expected normalized strings and retained source spans for expanded/combined characters. Composed queries matched decomposed source text with original-span highlights; full-width and case-insensitive queries matched; regex `^H.*O$` matched `HELLO`; malformed regex `[` was rejected with a `ValueError`.

A controlled duplicate-occurrence check constructed two distinct identical dialogue source boxes and searched the actual `search_file()` method. It returned two results, each tied to its own box index; this is one result per occurrence, not a duplicated result for one source location. No false-positive/false-negative regression was confirmed in these cases.

### 7.2 Story → Subtitle → LipSync fallback

**Important boundary:** the `ProjectSearchEngine.search_file()` method itself ran, but Unity bundle loader functions were replaced with controlled test doubles for the fallback matrix. No real `.unity3d` bundle was loaded and no real asset data was passed through the pipeline.

| Controlled loader outcome | Actual dispatch and result |
|---|---|
| Story document found | Story only; story result returned. Story is preferred. |
| Story returns an empty document/result | Story only; empty results returned; subtitle and LipSync were not tried. |
| Story raises `NoTextAssetBundleError`; subtitle document found | Story → subtitle; subtitle result returned. |
| Subtitle fallback returns empty rows | Story → subtitle; empty result returned; LipSync not tried. |
| Story absent; subtitle raises `MonoBehaviourNotFoundError`; LipSync found | Story → subtitle → LipSync; LipSync result returned. |
| Story loader raises generic `ValueError` | Error callback receives `Bundle load error: story failure`; later stages not tried. |
| Subtitle loader raises generic `ValueError` | Error callback receives `Bundle load error: subtitle failure`; LipSync not tried. |
| LipSync raises `UnsupportedLipSyncBundleError` | Search silently skips that LipSync bundle through the skip callback. |

The fallback order is deterministic and type/exception driven. It does **not** mean “fall through when no query matches”; it falls through only for the specific “asset type absent” exceptions in `core/search_engine.py:933-960`. Generic parsing errors stop the chain and become load-error callbacks (`:1043-1045`). Empty parsed documents/results do not trigger another stage. No product defect is assigned because the actual supplied bundles could not be inspected to establish whether a real bundle contains coexisting story/subtitle/LipSync assets where empty-result fallback is expected.

Source inspection of `core/bundle_io.py:241-314` shows the Story loader reads a fingerprinted file, calls `get_unitypy().load(raw_bundle_bytes)`, enumerates `TextAsset` objects, prefers names beginning `storydata`, then names containing `story`, then other candidates; multiple selected-tier assets are treated as ambiguous. Unity object enumeration and selected asset/path IDs were not observed at runtime.

### 7.3 Real Canonical Glossary v4 directory

The supplied `/mnt/data/seg8audit/glossary/` directory loaded successfully with the production `core.glossary_v4` catalog loader and desktop config validator. The snapshot digest was:

`fb576e748c908886b454631bc9d5d211daeac92b2b50da2e1043d7ef1a5463f9`

Observed real manifest/catalog contents:

| Domain | Items |
|---|---:|
| Characters | 194 |
| Nicknames | 100 |
| Guilds | 26 |
| Locations | 4 |
| Terms | 56 |
| Variants | 62 |
| Unit references | 135 |
| Honorific suffix slots | 10 |

The production config validator accepted the real absolute directory, rejected a manifest JSON file supplied as though it were the folder, and rejected a relative path. A symlinked glossary directory was rejected with `Choose a local v4 folder without links or junctions.`

### 7.4 XU003, nonce-bound CSIF and stale sessions

Using the real glossary snapshot and actual story AST/desktop code:

- Source containing `[[G_F_1001]]` was rejected during export with XU003; ordinary dialogue text was allowed.
- A matching `GLOSS-SESSION` nonce and sparse target block was accepted.
- Wrong nonce was rejected as missing/stale session.
- Duplicate sparse target index was rejected.
- Missing/unexported target and changed document snapshot were rejected.
- `store.clear_all()` removed the generation and incremented configuration epoch; `consume_targets()` removed the consumed generation.
- `verify_and_restore_response()` accepts a still-held `Generation` if called directly after the generation has been consumed from the store. The actual desktop host guards the helper by requiring the current generation object identity, active armed state, configuration epoch, current document identity, document lifetime and edit mode before calling it (`misora.py:16589-16616`). The host consumes target UIDs only after Undo and document commit (`misora.py:16794-16795`). No end-to-end UI bypass was demonstrated.
- There is no independent wall-clock TTL in the `Generation` object. Expiry is lifecycle invalidation through document/session/configuration state and target consumption, rather than elapsed-time expiry.
- `core/glossary_v4/desktop_story.py:71-99, 102-150` verifies unique record UIDs, segment ownership and unchanged unrelated AST data. `core/glossary_v4/desktop.py:257-310, 349-407` prepares and verifies nonce-bound exports/restoration.

**Real bundle compatibility remains unverified:** the real glossary folder is compatible with the production catalog and desktop flow; the four CDN Unity bundles were not UnityPy-loaded, so no claim is made that their assets or IDs match the v4 story/LipSync loaders.

## 8. UnityPy bundle inventory — runtime gate blocked

The four actual samples were found alongside the uploaded ZIP. They were not replaced with synthetic bundles. The only runtime-observed inventory fields are file bytes, SHA-256 and the initial UnityFS signature bytes.

| Exact filename | Bytes | SHA-256 | UnityPy load / objects |
|---|---:|---|---|
| `storydata_5012006.unity3d` | 13,748 | `27eafd085ac460a6fbc40e43890699c82b1f38456a1e50028c63a39c8f544a82` | **Not run — UnityPy unavailable** |
| `storydata_movie_501200601.unity3d` | 2,403 | `846fd17127e2e558926f2f59831812e9a956eb59e43c4781ff239f93bd17916b` | **Not run — UnityPy unavailable** |
| `lipsyncothers_lipsync_gacha_1810.unity3d` | 2,349 | `a76516344c7676010c40867573d2a7463d1574b2bfe03f3de0114fa9f655fbeb` | **Not run — UnityPy unavailable** |
| `lipsyncothers_lipsync_love_1810.unity3d` | 3,899 | `0a81bcd868f60984217622cf5b0aea6b32f868902baae9989acab08b2abae2d6` | **Not run — UnityPy unavailable** |

For every bundle, these requested values are **unavailable**: bundle load result, UnityPy version, Unity object count, object types, asset names, object/path identifiers, extracted text/story/subtitle/LipSync data, and decompression/parsing/extraction errors. The initial bytes begin with `UnityFS`, but that alone does not prove the bundle can be decompressed or parsed. There is no actual Misora parser/search execution against these files in this audit. The mandatory real-bundle deliverable remains outstanding until UnityPy can be installed in a network-enabled or pre-provisioned sandbox and all four samples can be loaded and enumerated.

## 9. Existing tests and execution statistics

All test commands below used the uploaded repository source and `xvfb-run` where Tk was required. The initial no-display run produced GUI connection errors against `:0`; it was not used as defect evidence.

| Command group | Result |
|---|---:|
| `tests/test_p3_s10_xuat_integrity.py`, `test_stab_w1_06_xuat_mixed_eol_safety.py`, `test_stab_w1_07_xuat_norm_escape_index.py`, `test_v15_s07_xuat_cleanup_archive.py`, `test_v15_s11b2_xuat_batch_sync.py`, `test_v15_s11b_scanner_save_preview.py` | 37 passed, 1 failed |
| `tests/test_p3_s12_lifecycle_security.py`, `test_phase5_mtl_security_preview.py`, `test_mecab_ruby_headless_contract.py` | 52 passed, 1 failed, 4 skipped, 19 subtests |
| `tests/test_s9a_search_unicode.py`, `test_sub01_subtitle_io_and_search.py`, `test_p3_s08_search_roots_focus.py`, `test_glossary_v4_core.py`, `test_glossary_desktop.py`, `test_glossary_desktop_preferences.py` | 44 passed, 1 skipped, 23 subtests |
| `tests/test_p3_s11_mtl_threading.py`, `tests/test_bugfix_w2b_mtl_concurrency_drawer.py` | 22 passed |
| `tests/test_p3_s22_import_xuat.py` | 4 passed |
| `tests/test_stab_w1_09_jpkey_provenance_xuat_clear.py -k 'not test_06_unregister_hygiene_all_paths'` | 6 passed, 1 deselected |
| **Completed total** | **165 passed, 2 failed, 5 skipped, 42 successful subtests, 1 deselected** |

The two failures were environmental or outside this scoped backend audit:

1. `test_v15_s11b_scanner_save_preview.py::...test_probe_3_dialogue_preview_has_zero_red_blocks_while_editor_keeps_markers` — GUI Dialogue Preview red-block assertion. This is not a scoped backend module defect and was not used as a finding.
2. `test_phase5_mtl_security_preview.py::TestPhase5MTLSecurityPreview::test_02_security_dpapi_and_redaction` — the test expects a protected value to differ from plaintext; on Linux, `protect_secret()` intentionally returns plaintext when DPAPI is unavailable. This is a platform-specific expectation.

The Windows case-variant test `test_06_unregister_hygiene_all_paths` was not counted as pass/fail. It uppercases a real Linux path to emulate Windows case-insensitive resolution; the path does not exist on the case-sensitive Linux filesystem, `open_file()` opens a modal `showerror`, and the headless test blocks. A `faulthandler_timeout=8` stack trace located the wait in `tkinter.messagebox.showerror` called from `misora.py:5483` after the test's uppercase-path `open_file()` at `tests/test_stab_w1_09_jpkey_provenance_xuat_clear.py:473`. The remaining six tests in that file passed when the platform-specific case was deselected.

Reproduction commands:

```bash
timeout 75s xvfb-run -a python -m pytest -q \
  tests/test_p3_s10_xuat_integrity.py \
  tests/test_stab_w1_06_xuat_mixed_eol_safety.py \
  tests/test_stab_w1_07_xuat_norm_escape_index.py \
  tests/test_v15_s07_xuat_cleanup_archive.py \
  tests/test_v15_s11b2_xuat_batch_sync.py \
  tests/test_v15_s11b_scanner_save_preview.py

timeout 75s xvfb-run -a python -m pytest -q \
  tests/test_p3_s12_lifecycle_security.py \
  tests/test_phase5_mtl_security_preview.py \
  tests/test_mecab_ruby_headless_contract.py

timeout 120s xvfb-run -a python -m pytest -q \
  tests/test_s9a_search_unicode.py \
  tests/test_sub01_subtitle_io_and_search.py \
  tests/test_p3_s08_search_roots_focus.py \
  tests/test_glossary_v4_core.py \
  tests/test_glossary_desktop.py \
  tests/test_glossary_desktop_preferences.py

timeout 120s xvfb-run -a python -m pytest -q \
  tests/test_p3_s11_mtl_threading.py \
  tests/test_bugfix_w2b_mtl_concurrency_drawer.py

timeout 55s xvfb-run -a python -m pytest -vv -s tests/test_p3_s22_import_xuat.py

timeout 50s xvfb-run -a python -m pytest -q \
  tests/test_stab_w1_09_jpkey_provenance_xuat_clear.py \
  -k 'not test_06_unregister_hygiene_all_paths'
```

## 10. Source-only observations and remaining limits

- Windows DPAPI, Win32 process creation, job assignment, process-tree termination and actual Windows handle reuse were not executed. Source checks are not Windows runtime proof.
- MeCab and ATLAS cancellation/shutdown behavior was reviewed and the non-Windows tests run, but Windows-specific worker processes were unavailable. ATLAS duplicate callback dispatch is the only reproduced race; effects on Windows handles require a Windows experiment.
- The generic MTL URL validator is less strict than the offline loopback validator for whitespace/control/userinfo. A runtime data-exfiltration path was not established; no separate URL finding is raised.
- Search bundle loader behavior and fallback exceptions were controlled by test doubles because UnityPy could not be installed. No real asset identifier or object count is asserted.
- Empty story/subtitle results do not trigger later fallback; generic exceptions stop the chain. This is documented behavior of the current dispatch and was not promoted to a defect without real sample evidence that another asset type should be searched in the same bundle.
- `verify_and_restore_response()` accepts a caller-supplied old `Generation` on its own; the production desktop host checks the current store generation identity, arm state, epoch and current document. No host-level stale-session bypass was demonstrated.
- No Lens 2 `BLOCK` or Lens 3 `OVERENG` issue met the proof threshold. UnityPy installation failure and Windows API unavailability are audit-environment limitations, not application findings.

## 11. Prioritized remediation recommendations

1. **P1 — Fix cleanup parent-directory TOCTOU before further destructive cleanup use.** Bind the verified parent identity through the replacement operation and reject reparse/symlink substitution at commit. Add a regression test that swaps an in-root parent for a symlink to a byte-identical outside file after indexing/preflight.
2. **P1 — Fail closed on generic provider tag-marker damage.** Validate exact marker presence/count/order before `TagMasker.unmask()` and add tests for missing, duplicated, reordered, whitespace-variant and marker-collision responses across provider routes.
3. **P2 — Make ATLAS worker teardown thread-safe.** Use a close lock/atomic ownership transition analogous to the MeCab worker. Add an interleaving test for concurrent `shutdown()` and active request finalization, followed by Windows validation of one-time handle and Job Object teardown.
4. **Audit follow-up prerequisite — Re-run the four real CDN bundles with UnityPy.** Provision a supported UnityPy build without changing repository dependencies, verify `UnityPy.__version__`, execute `UnityPy.load()` on every supplied sample, enumerate all objects and relevant asset/path IDs, extract actual story/subtitle/LipSync data, then run the unmodified Misora parser and search pipeline against them. Resolve the fallback matrix using the actual observed contents.
5. **Platform verification — Run DPAPI and ATLAS/MeCab Win32 lifecycle experiments on Windows.** Keep secure-storage expectations platform-aware and document plainly that non-Windows `secure=True` does not encrypt the DeepL/LLM keys.

## 12. Reproduction artifacts

All scripts, captured outputs and inventories are outside the repository under `/mnt/data/seg8audit/experiments/`:

- `seg8_probe.py`, `seg8_probe.json`
- `seg8_cleanup_toc.py`, `seg8_cleanup_toc.json`
- `seg8_xuat_health_error.py`, `seg8_xuat_health_error.json`
- `seg8_search_glossary.py`, `seg8_search_glossary.json`
- `seg8_glossary_deep.py`, `seg8_glossary_deep.json`
- `seg8_atlas_terminate_race.py`, `seg8_atlas_terminate_race.json`
- `seg8_search_duplicates.py`, `seg8_search_duplicates.json`
- `unitypy_smoke.py`, `unitypy_smoke.json`, `unitypy_install.txt`
- `environment_and_hashes.json`, `dependency_inventory.json`
- test logs: `test_xuat.log`, `test_security_mecab.log`, `test_search_glossary.log`, `test_mtl_threading.log`, `test_s22_import_xuat.log`, `test_jpkey_provenance.log`, `test_p3_s22_verbose.log`, `test_stab_w1_09_verbose.log`, `test_06_hang_stack.log`, `test_stab_w1_09_excluding_case_variant.log`

**Final audit status:** Three findings are evidence-backed. XUAT cleanup, MTL marker integrity and ATLAS termination race can be remediated from this report. The required UnityPy runtime supplement is explicitly incomplete: no bundle was loaded or extracted, and the real-bundle search/fallback claims remain outstanding until the hard prerequisite is available.
