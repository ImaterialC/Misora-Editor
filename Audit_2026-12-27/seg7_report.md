# Segment 7 — Core AST / Bundle / Media / Undo Audit

**Target:** `ImaterialC/Misora-Editor` v1.5.9, user-pinned `main@24380f09d8db820cfea581655af3e73e7e49800a`  
**Audit date:** 2026-12-28 (Asia/Jakarta)  
**Scope:** `core/story_ast.py`; bundle import/export and MonoBehaviour IO; LipSyncOthers; subtitle model/codecs/session/scripts; continuation boxes; word wrap/NGUI tags; script codec; undo journal; raw-text snapshots; inject workflow; workspace; text encoding.

## Executive result

**Result: PARTIAL — seven P2 defects confirmed or source-observed; real Unity bundle round-trip remains unverified.** No P0/P1 was established. The audit did not modify application source.

| Lens | Result | Count / qualification |
|---|---|---|
| BUG / DATA CORRUPTION / CRASH | **P2** | 7 findings; no P0/P1 confirmed |
| OPERATIONAL / UX BLOCKER (`BLOCK`) | None confirmed in product behavior | Test-environment blockers listed separately below |
| OVERENGINEERING / BLOAT (`OVERENG`) | None justified | No actionable bloat finding supported by evidence |

The findings are narrowly scoped and have concrete reproductions or direct source evidence. `P2` reflects bounded but real data/markup loss, backup-loss, or validation defects; none was shown to cause a broad unbounded failure.

## Findings

### S7-01 — P2 — CSIF metadata is silently dropped when the target ADV has no metadata records

**Evidence:** `SOURCE-OBSERVED` + `PROVEN-IN-SANDBOX`  
**Location:** `core/script_codec.py:512-518`; contrast `core/story_ast.py:438-476`.

`apply_to_document()` applies parsed metadata only when `doc.has_metadata()` is already true (`script_codec.py:513`). However, `StoryDocument.set_metadata()` explicitly creates the corresponding title/summary/subtitle `Record`s when missing (`story_ast.py:450-473`). The guard therefore makes the creation path unreachable for an otherwise capable `StoryDocument`.

**Trigger:** Import a CSIF script with a non-empty metadata block using `apply_metadata=True` into an ADV `StoryDocument` that has no cmd 0/1/32 metadata records.

**Sandbox reproduction:** Starting with `StoryDocument([Record(6, 'print', ['Alice', 'Hello'])])`, applying a parsed result with title `T`, subtitle `S`, summary `M` leaves `get_metadata()` as `{'title': '', 'subtitle': '', 'summary': ''}` while the dialogue block is applied. Metadata is silently omitted.

**Impact:** A user can complete a script import believing header metadata was imported, while all three fields are dropped. This is loss of requested import content, not loss of pre-existing bundle bytes.

**Minimal fix:** Gate on `apply_metadata and not result.metadata.is_empty()` and call `set_metadata()` for an ADV document that supports it. If some document families intentionally disallow metadata insertion, gate on an explicit capability rather than the existence of pre-existing metadata records. Add an import regression test for a metadata-free ADV target.

### S7-02 — P2 — Subtitle prompt codec strips cue text's trailing line breaks

**Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/subtitle_codec.py:287-293`, `320-331`.

The serializer appends `row.text` verbatim to a numbered cue header (`:292`) and joins cues with blank-line separators. The parser's `_flush()` removes *all* empty trailing body lines (`:324-325`) before joining the remaining lines (`:326`). The representation therefore cannot distinguish cue-owned trailing newlines from the inter-cue separator.

**Trigger:** A cue whose text ends in one or more newline characters; for example `"x\n"`.

**Sandbox reproduction:** `serialize_subtitle_prompt_script()` emits `'#1 [00:00.00 -> 00:01.00]\nx\n'`; parsing with `expected_count=1` returns `"x"`, not `"x\n"` (`equal=False`).

**Impact:** Round-tripping prompt/AI-edit scripts silently strips trailing line breaks from subtitle text. This is a text-content change even when cue timings and index remain stable.

**Minimal fix:** Use an unambiguous escaped or length-framed cue-text representation (or an explicit end-of-text sentinel) that separates cue payload from cue delimiters. Add round-trip cases for one and multiple trailing blank lines, including adjacent cues.

### S7-03 — P2 — Bundle replacement skips the external-deletion fingerprint guard

**Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/bundle_io.py:106-131`, especially `:115-121`.

The optimistic-concurrency check runs only when `source_fingerprint` is truthy **and** `out_path.is_file()` is true. If the original target is deleted after the save operation has prepared its temporary output but before `os.replace()`, the condition is false and the helper recreates the deleted path with the stale in-memory/repacked bytes.

**Trigger:** Load/edit a bundle; externally delete its source path after the save begins but before the final replace.

**Sandbox reproduction:** Create a target with a captured `(mtime_ns, size)` fingerprint, delete it, create the staged temporary file, then call `replace_file_with_retry(tmp, target, fingerprint)`. The call succeeds and recreates the target with the staged bytes instead of raising `BundleIOError`.

**Impact:** An external deletion is silently undone. More generally, a missing source is treated as permission to create a new file, bypassing the intended stale-source safety guard.

**Minimal fix:** When a source fingerprint was supplied, require the target to still exist as a regular file on every retry; raise `BundleIOError` if it is missing. Then compare the fingerprint. Handle the deletion-between-existence-check-and-stat race as a missing-source conflict, not as permission to replace.

### S7-04 — P2 — `[color=...]` markup is not atomic in the word-wrap tokenizer

**Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/ngui_tags.py:44-56`; `core/word_wrap.py:116-139`.

`NGUI_TOKEN_RE` does not include `[color=...]` or `[/color]`. `_tokenize_line()` therefore processes their characters as ordinary graphemes and allows line-break selection inside the tag. The repository separately treats `[color=...]` spans as protected markup in `tests/test_glossary_v4_core.py:133-169`, so this is not an invented syntax.

**Trigger:** Run `wrap_text()` on a color-wrapped CJK or Latin string with a safe width smaller than the tag token; for example `"[color=red]日本語日本語[/color]"`, width 4.

**Sandbox reproduction:** The wrapper splits the opener as `[col` / `or=r` / `ed]` and the closer as `[/co` / `lor]`; `still_overflows_width` is false despite the invalid markup.

**Impact:** Auto Word Wrap can rewrite ADV text with malformed color tags. The wrapper's successful-width result hides the structural damage because tag syntax is counted as visible text.

**Minimal fix:** Add opening `[color=...]` and closing `[/color]` forms to the shared atomic-token grammar and tag-stack handling. Preserve the entire token as zero-width (or apply its intended display measurement). Add tests for named, hex, and Japanese color payloads under narrow widths, and assert the wrapped output retains a balanced tag sequence.

### S7-05 — P2 — Regional-indicator flag emoji are split into separate graphemes

**Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/word_wrap.py:49-85`.

`iter_graphemes()` joins combining marks, variation selectors, emoji modifiers, and ZWJ sequences, but does not pair regional-indicator code points (U+1F1E6–U+1F1FF). A flag such as `🇯🇵` is one extended grapheme cluster, but is returned as two tokens.

**Trigger:** Wrap a regional-indicator flag with a width that cannot fit both code points on one line; `wrap_text("🇯🇵", measure_fn=len, safe_width=1)`.

**Sandbox reproduction:** `iter_graphemes("🇯🇵")` returns `['🇯', '🇵']`; wrapping inserts a newline between the two regional indicators.

**Impact:** A single flag can be split into two unrelated letter-like glyphs in automatically wrapped script text. This violates the function's grapheme-aware contract and can persist in edited text.

**Minimal fix:** Pair regional-indicator code points according to UAX #29 (odd/even RI run pairing), or replace the hand-rolled cluster routine with a tested extended-grapheme implementation. Add single-flag and multi-flag sequence tests.

### S7-06 — P2 — Subtitle JSON accepts boolean `schema_version` as integer version 1

**Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/subtitle_codec.py:230-234`; comparison point `core/workspace.py:128-134`.

The parser checks `schema_ver != SUBTITLE_SCHEMA_VERSION`. In Python, `True == 1`, so `schema_version: true` passes the version gate even though it is not an integer schema identifier. The workspace parser already uses strict `type(schema_ver) is int` validation for its schema version.

**Trigger:** Parse a mapping with `{"schema_version": true, "source_type": "Elements.SubtitleData", "records": [{"startTime": 0, "endTime": 0, "text": ""}]}`.

**Sandbox reproduction:** `parse_subtitle_json()` accepts the payload and returns a subtitle record instead of raising `ValueError`.

**Impact:** Invalid schema input is silently interpreted as the v1 format. The present reproduction does not itself corrupt valid data, but it defeats strict fail-closed format validation and can misclassify malformed/corrupt interchange files.

**Minimal fix:** Require `type(schema_ver) is int` before comparing it to `SUBTITLE_SCHEMA_VERSION`; add explicit `True`, `False`, float, and string rejection tests.

### S7-07 — P2 — Bundle backup filenames collide for saves within one second

**Evidence:** `SOURCE-OBSERVED`  
**Location:** `core/bundle_io.py:524-530`; parallel writer `core/monobehaviour_io.py:424-430`.

Both writers format backup names with `%Y%m%d_%H%M%S` and copy to that deterministic path (`bundle_io.py:528-530`; `monobehaviour_io.py:427-428`). There is no exclusive-create check or collision suffix. Two saves of the same bundle to the same backup directory in one second target the same filename; `shutil.copy2()` overwrites the earlier backup.

**Trigger:** Save the same bundle twice within one second with the same backup directory configured.

**Impact:** The second save destroys the prior backup snapshot, reducing recoverability during rapid successive edits/saves. The behavior is visible directly from the path construction; a UnityPy-backed end-to-end save was not possible in this environment.

**Minimal fix:** Include sub-second uniqueness or a monotonic collision suffix, and create backup paths without overwriting an existing file (exclusive creation / retry with a new suffix). Apply the same policy in both writers.

## Passing evidence / coverage

The following core behavior was exercised without Tk or UnityPy:

- **CSIF:** `tests/test_script_codec.py` passed. This includes leading-whitespace body handling, escaped `\@@`, blank/empty segments, metadata placement rules, sparse addressing, and serialize/parse behavior.
- **ADV AST / v2:** focused `test_p3_s03_binary_v2` probes 1–4, `tests/test_stab_w1_04_v2_empty_and_inject_contract.py`, and `TestStabW105AstVoiceSpan` passed. Coverage included binary validation, command serialization, whitespace categories, empty-segment sentinels, `\n` break characters, breaker/voice ownership, move/replace/set-kind operations, and binary/v2 round-trip cases.
- **Continuation boxes:** `TestPA04ContinuationBoxCore` passed (7 tests, 10 subtests), including hazard scanning, staging/source anchoring, voice ownership, tombstones, and byte-exact insert/undo/redo behavior.
- **LipSyncOthers document model:** placeholder/newline and document-model tests passed; mixed Japanese/non-Japanese/dummy classifications, raw newline style, no-op raw preservation, and patch-only TypeTree output were exercised with synthetic TypeTrees.
- **Subtitle model/codecs:** `tests/test_sub01_subtitle_model_and_codecs.py` passed. Float32 canonicalization/bit preservation, zero/negative-duration diagnostics, SRT, Kyouka JSON, and prompt-script behavior were covered; the trailing-newline defect above was an additional adversarial case.
- **Undo journal / raw text snapshots:** journal unit tests and PA-02a/PA-02b headless snapshot contracts passed in the selected batch.
- **Inject destination guards:** POSIX absolute/relative/traversal/NUL cases passed. The Windows-specific branch was exercised with a controlled `os.name == "nt"` branch patch; reserved device names, trailing dot/space, and NTFS ADS inputs were rejected.
- **Encoding/workspace helpers:** selected headless cases passed; workspace's strict boolean schema handling provides the contrast used in S7-06.

Selected focused pytest batch: **123 passed, 123 subtests passed, 6 errors**. All six errors were setup-time `_tkinter.TclError: couldn't connect to display ":0"` in the GUI-backed `TestS7AppUndoAndSpeaker` class; they did not reach application assertions. The separate seven-test continuation-core run passed.

## Mandatory experiment status — real `.unity3d` bundles

The four supplied samples were present and inspected at the UnityFS signature/header level:

| Sample | File | Bytes | UnityFS prefix |
|---|---|---:|---|
| ADV `storydata` | `storydata_5012006.unity3d` | 13,748 | `UnityFS` |
| LipSyncOthers `love` | `lipsyncothers_lipsync_love_1810.unity3d` | 3,899 | `UnityFS` |
| LipSyncOthers `gacha` | `lipsyncothers_lipsync_gacha_1810.unity3d` | 2,349 | `UnityFS` |
| SubtitleData `movie` | `storydata_movie_501200601.unity3d` | 2,403 | `UnityFS` |

**Not executed:** binary → AST/doc → binary byte-for-byte round-trip for all four real bundles, real ADV `to_v2_text()` → `from_v2_text()` → `to_binary()` parity, and TypeTree bundle save/repack verification. `requirements.txt` declares `UnityPy>=1.20.0`, but `UnityPy` is absent in the audit runtime. Installing it was attempted and blocked by unavailable network/DNS. Header recognition is not evidence of successful parsing or byte parity; no claim of real-bundle losslessness is made.

The following were also not fully exercised end-to-end: GUI-only tests requiring a display and UnityPy-backed import/export save flows. Pure-Python/synthetic TypeTree coverage is reported above and must not be mistaken for real CDN-bundle execution.

## BLOCK — Operational / UX

No independent product-level `BLOCK` finding was confirmed in the scoped core modules. The missing UnityPy dependency and unavailable display are **audit-environment blockers**, not findings against the shipped application. They materially limit the confidence of the bundle IO conclusions and should be cleared by rerunning the four bundle experiments plus GUI tests in the project's supported Windows/Python environment.

## OVERENG — Overengineering / Bloat

No actionable `OVERENG` finding is reported. The scoped serializers, document adapters, journals, and validation helpers showed coherent boundaries in the exercised paths; speculative simplification would not be an evidence-based audit result.

## Recommended remediation order

1. Fix S7-03 before relying on external-modification protection for bundle saves.
2. Fix S7-01 and S7-02 to prevent silent omission/truncation of user-authored content.
3. Fix S7-04 and S7-05 before treating auto-wrap output as markup/grapheme safe.
4. Fix S7-07 so backup history is not overwritten during rapid saves.
5. Fix S7-06 for strict interchange schema validation.
6. Re-run the four real `.unity3d` bundle round-trips and GUI regression suites in an environment with the declared UnityPy dependency and a working display.

---

**Audit integrity:** Findings distinguish direct sandbox reproductions (`PROVEN-IN-SANDBOX`) from deterministic code-path observations not exercised through a full Unity bundle save (`SOURCE-OBSERVED`). No application code or bundle bytes were modified as part of this audit.
