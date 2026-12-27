# Blind Adversarial Audit — Segment 1: Story Extraction, Glossary v4, and Apply

**Audit date:** 2026-12-28 (Asia/Jakarta)  
**Target:** ImaterialC/Misora-Editor v1.5.9  
**Pinned source:** main@24380f09d8db820cfea581655af3e73e7e49800a  
**Scope:** only the 11 requested files listed below.  
**Evidence standard:** findings are marked PROVEN-IN-SANDBOX only where a concrete sandbox probe reproduced the trigger. No source-only speculation is promoted to a finding.

## Executive summary

Three actionable P2 findings were reproduced: an undo crash window that leaves an unrecoverable installed receipt; a receipt provenance check that treats explicitly requested but absent run/source bindings as optional; and a Glossary v4 root-path guard that misses symlinked ancestor directories.

| Lens | Classification | Count | Findings |
|---|---:|---:|---|
| Bug / crash / data safety | P2 | 3 | F-01, F-02, F-03 |
| Operational / UX blocker | BLOCK | 1 | F-01 |
| Overengineering / bloat | OVERENG | 0 | No evidence-backed candidate |

No P0/P1 issue was demonstrated. F-02 is a P2 ownership/provenance integrity defect; the BLOCK classification is reserved for F-01's receipt-recovery trap.

## Source pin and audit boundary

The local ZIP source was compared with the GitHub blobs fetched at the exact requested commit. All 11 scoped file blob hashes matched:

| Scoped file | Git blob SHA |
|---|---|
| core/story_family.py | 47ce13399559ced8680a85671181755ba2111b8d |
| core/story_packet.py | 83183927d719d15b283dd594a191f3ed8bc04274 |
| core/story_apply.py | 3b6b868fd3c6272ac1255eed715aa5f2248b2168 |
| core/story_bundle.py | 593e8f9c79ce19519ba14580987908d5bc93152f |
| core/story_files.py | d33894dcb7091c507a0451b430029a280353612e |
| core/glossary_v4/catalog.py | c422eed03503965e55e179a5e7f8c80c39c20c1e |
| core/glossary_v4/validation.py | 6d22b580e412ca3fbb347bc4cf2f98669404622d |
| core/glossary_v4/units.py | 0a0cba76c75fb1e51c8752fdf903d8f189424880 |
| core/glossary_v4/unit_name_composer.py | 75fa0c5b73c2c7dac6d9b4b636339dbea4262c39 |
| core/glossary_v4/masking.py | 0412bf5e56a669dcce449aef73d2528c5e8603d3 |
| core/glossary_v4/worker.py | 539e0c24d0c319fdc9e123c4fb0dfc891f69819a |

Deep review was limited to those files. Other files were not audited for findings.

## Sandbox execution and limitations

### UnityPy availability and real sample bundles

UnityPy was not installed in the sandbox. Import failed with ModuleNotFoundError. An installation attempt using pip also failed before package retrieval because the package index host could not be resolved (DNS/network unavailable). Calls to the project's bundle-open boundary on all four attached samples stopped with the expected UnityPy-required error.

The four attached files were confirmed to have UnityFS containers and their compressed data blocks were decompressed with the already available pure-Python LZ4 library. The decompressed block sizes were:

| Attached sample | Decompressed UnityFS block |
|---|---:|
| storydata_5012006.unity3d (ADV) | 45,376 bytes |
| lipsyncothers_lipsync_love_1810.unity3d | 8,696 bytes |
| lipsyncothers_lipsync_gacha_1810.unity3d | 6,012 bytes |
| storydata_movie_501200601.unity3d | 5,568 bytes |

This is container/block-level verification only. The SerializedFiles, TypeTrees, Unity objects, and target assets inside those blocks were **not** parsed. Consequently, full story_packet.build() on the four real Unity bundles, real bundle save/reopen, and byte-level verification of rebuilt Unity objects were not completed. No result below is represented as UnityPy-backed extraction.

### Real Glossary v4 and derived database

The attached Glossary v4 loaded successfully through core.glossary_v4.load():

- Snapshot digest: fb576e748c908886b454631bc9d5d211daeac92b2b50da2e1043d7ef1a5463f9
- 194 characters, 100 nicknames, 26 guilds, 4 locations, 56 terms, 62 variants.

The attached master_cdb_derived.db resolved successfully through units.resolve(): 467 unit rows and 472 comment sources; unresolved sources, unresolved dialogue, unresolved targets, unknown suffixes, and missing guidance were all zero. The other supplied .cdb file was not a SQLite database and was rejected by the resolver; it was not silently treated as a valid Master DB.

### Tests and model-level probes

Scoped test run:

- Command covered tests/test_story_family.py, tests/test_glossary_v4_core.py, tests/test_story_workflow_headless_contract.py, tests/test_lipsync_others_io.py, and tests/test_sub01_subtitle_model_and_codecs.py.
- Result: **90 passed, 3 skipped, 84 subtests passed**.
- The three skips were CDN integration tests requiring MISORA_CDN_ROOT; no CDN root was configured.

Because UnityPy could not be installed, document-model probes used synthetic StoryDocument, LipSyncOthersDocument, and SubtitleDocument TypeTrees. They exercised the real packet/assignment/document code with the real loaded Glossary and derived DB, but did not extract rows from the attached bundles. The probes covered ADV META role projection and numeric/blank filtering, choices and location slots, LipSync placeholder/non-Japanese/disabled row filters, movie row projection, and preservation of markup-like spans including [color=...], NGUI color, ruby, URL-style tags, placeholders, %s, %3D, and literal backslash-n breaks. These are mocked model tests, not evidence that those features occur in each real CDN sample.

Assignment.finish() and Assignment.from_state() were exercised for adapter IDs misora-v4-01/b3b12ded/1 and /2; both adapters replayed their own serialized state exactly. The v1/v2 [color=...] protection difference was observed as adapter-specific behavior, not treated as a defect.

Simulated install/reopen/undo tests invoked the production story_apply.install() and story_apply.undo() orchestration for ADV, LipSync, and Movie document models. The UnityPy-dependent bundle-open/rebuild boundary was replaced with a test shim. ADV serialization used StoryDocument.to_binary()/from_binary() and a forced logical wrap to exercise conversion of a real newline to the document's literal backslash-n break marker. LipSync row metadata and untouched placeholder rows were checked in the model. Movie start/end timestamps retained identical float32 representations after model serialization/reopen. These checks establish model and receipt orchestration behavior only; they are not real rebuilt Unity bundle round-trips or validation of non-target SerializedFile object bytes.

Receipt probes covered pending-before-publish and pending-after-publish reconciliation, equal-byte FileExistsError collision handling to blocked, legacy three-key and enriched five-/six-key receipt shapes, wrong run/source expectations, reparse guards, and the two Assignment adapter replay versions. The two receipt defects below were separately reproduced with temporary filesystem targets and crash/mismatch injections.

## Findings

### F-01 — Interrupted undo can strand a receipt in installed state after deleting its output

**Severity:** P2 / BLOCK  
**Evidence:** PROVEN-IN-SANDBOX  
**Location:** core/story_apply.py:234-246 (destructive unlink at :244 and receipt update at :246); recovery classification at :201-203.

**Trigger:** a process terminates after undo() has unlinked the destination but before the receipt is durably changed to state="undone".

**Reproduction:** created a temporary output and valid installed receipt, then patched the receipt save function to raise immediately after the destination unlink. After the injected crash, the output was absent but the persisted receipt still said installed. A subsequent inspect_receipt() classified it as conflict_blocked ("ownership uncertain, missing or edited"). A subsequent undo() could not finish because the destination no longer existed for the installed-output ownership check. The code has reconciliation for pending publish states, but not for this interrupted undo state.

**Impact:** the undo action has removed the output, but its receipt is left in a state that blocks automatic recovery and can require manual receipt cleanup/intervention. This is a concrete operational trap.

**Minimal fix:** persist an undo_pending state before unlinking. On inspection/recovery: if the destination is absent, durably mark the receipt undone; if it exists and still matches the receipt's output hash, complete the unlink and mark undone; if it exists but differs, leave it blocked. Never infer ownership from a mismatching file.

### F-02 — Expected run/source provenance is not required when the receipt omits those fields

**Severity:** P2  
**Evidence:** PROVEN-IN-SANDBOX  
**Location:** core/story_apply.py:152-168 (receipt shape and optional comparisons); expected-value propagation at :208-210 and :234-243.

**Trigger:** a caller supplies expected_run and/or expected_source_sha, but the candidate receipt is a valid legacy or partially enriched shape that omits the corresponding field.

**Reproduction:**
1. A valid legacy three-key receipt (sha, file, state) with an installed output was inspected using deliberately mismatched expected_run and expected_source_sha. Inspection still returned installed, and undo() deleted the output.
2. A valid five-key receipt with matching source binding but no run field was inspected using a deliberately mismatched expected_run. It also returned installed, and undo() deleted the output.
3. Where run/source fields were present but wrong, the checks blocked as expected. The defect is that absence is treated as permission to skip a check the caller explicitly requested.

**Why:** _receipt_destination() accepts the three-key, five-key, and six-key shapes. It compares source only inside the branch where sid is already present, and run only inside the branch where run is already present. It does not require the corresponding field when the caller passes a non-None expected value. The same destination ownership path is used by undo(), so the omission can reach a destructive operation.

**Impact:** a caller that intends to scope receipt inspection or undo to a particular run/source can have that constraint bypassed by an older receipt with matching output hash and filename but no run/source provenance fields. Content hash checks still apply; the missing guarantee is the explicit provenance binding.

**Minimal fix:** when expected_source_sha is supplied, require sid and source_sha to be present, valid, and equal to the expectation. When expected_run is supplied, require run to be present, valid, and equal. Keep legacy receipt compatibility only when the caller has not requested the missing provenance dimension.

### F-03 — Glossary root validation misses symlink/reparse ancestors

**Severity:** P2  
**Evidence:** PROVEN-IN-SANDBOX  
**Location:** core/glossary_v4/catalog.py:92-104.

**Trigger:** the supplied Glossary directory is reached through a symlinked parent directory, while the Glossary directory itself and its JSON leaves are ordinary directories/files. Example: linked/glossary, where linked is a directory symlink to real/.

**Reproduction:** copied the actual attached Glossary v4 to a real directory and created a parent-directory symlink pointing to that directory. The final alias/glossary path reported is_symlink() == false, and load(alias/glossary) succeeded with the same snapshot digest as the canonical path. A symlink at the root leaf is rejected, but a symlink in an ancestor component is followed.

**Why:** read_json() checks the final JSON path for symlink status, and _load() checks the root path itself for symlink/junction status. Neither check walks the root's ancestor components. Standard path file checks and open() follow a symlinked parent. The scoped core/story_files.py module already has a component-by-component lstat guard that demonstrates the stricter pattern elsewhere in the requested scope.

**Impact:** the selected apparent Glossary path can resolve through a reparse ancestor to a different physical directory, bypassing the loader's explicit root-level symlink/junction rejection. This is a path trust-boundary inconsistency; no broader privilege-escalation claim is made.

**Minimal fix:** inspect the absolute, non-resolved root path component-by-component with lstat and reject symlink/junction/reparse components in ancestors as well as at the root. Do not resolve the path before this check, because doing so erases the evidence of the reparse components. Retain the existing regular-file checks for JSON leaves.

## Scoped observations not promoted to findings

- LipSync voice_id remains present in the document record model but is not carried into the packet's speaker-resolution evidence. I did not promote this to a defect: UnityPy-level extraction of the supplied real love/gacha records was unavailable, and the available evidence did not establish that voice_id universally maps to a Glossary unit/character ID. Automatic attribution without that contract would risk false speaker assignments.
- The synthetic packet probes exercised META filtering, command/role projection, dummy-row filters, and markup masking; they do not establish the actual extracted contents or row-level outcomes of the four attached CDN bundles.
- No OVERENG item met the threshold of demonstrating dead/redundant validation or duplicated logic that materially increases the failure surface without adding safety.

## Completion status against requested experiments

| Requested experiment | Status |
|---|---|
| Load attached Glossary v4 | Completed with real attached directory |
| Resolve supplied unit database | Completed with real derived SQLite DB |
| Full story_packet.build() on all four real Unity bundles | **Not completed** — UnityPy install blocked; native bundle open failed |
| Inspect real sample slots/speakers/markup/META/dummy rows | **Not completed** — SerializedFiles/TypeTrees not parsed |
| Assignment.finish() and /1 vs /2 replay | Completed with synthetic document models and real Glossary |
| Simulated install/reopen/undo | Completed at model/receipt orchestration level with UnityPy I/O boundary shimmed; not real Unity bundle save/reopen |
| AUD-05 receipt crash/collision/legacy/enriched/provenance/reparse probes | Completed; F-01 and F-02 reproduced |
| Real non-target Unity SerializedObject byte integrity | **Not completed** — no UnityPy object parser/writer available |

## Conclusion

Three reproducible P2 defects were found within the requested files. F-01 is also an operational BLOCK because it can leave a receipt unrecoverable after a crash during undo. The Glossary and derived DB were exercised using the real attached data; the four UnityFS containers were block-decompressed, but UnityPy could not be installed and actual SerializedFile object extraction/build/save/reopen was not performed. All mocked/model-level results are explicitly bounded above. No OVERENG finding is reported.
