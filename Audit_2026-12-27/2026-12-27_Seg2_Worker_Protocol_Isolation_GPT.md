# Segment 2 — Story Worker Protocol & Isolation Audit

**Target:** `ImaterialC/Misora-Editor` `v1.5.9` — `main@24380f09d8db820cfea581655af3e73e7e49800a`  
**Scope:** `core/story_worker.py` only (653 lines)  
**Auditor:** Independent adversarial review  
**Date:** 2026-12-27  
**Evidence labels:** `PROVEN-IN-SANDBOX` = reproduced with executable sandbox experiments; `SOURCE-OBSERVED` = directly established from the target source, with synthetic confirmation where noted.

## Executive result

The file is standalone pure stdlib: its imports are all in Python's standard library, and an isolated `python -B worker.py batch` subprocess completed while an import hook rejected every `core` / `core.*` import. The exercised batch/step protocol, atomic checkpoint write, slot isolation, replay receipt, sparse context ordering, and cross-window collapse paths worked on valid synthetic jobs.

**No P0 or P1 issue was reproduced.** The audit found **six P2 findings** and **two operational false-positive/blocker candidates**. The highest-risk issue is that a matching-job checkpoint is trusted without re-running translation validation; malformed saved strings can be emitted as a complete result with `Ready for collection`. Direct `@v4` parsing also corrupts literal `@@` content and breaks JSON/block parity.

The ZIP contains the `core/glossary_v4` Python implementation, but the separately mentioned real canonical glossary data and CDN sample bundles were not present among the accessible uploads. Protocol and worker experiments therefore used synthetic packets under Python 3.13.5; corpus prevalence of bracketed prose and reserved protocol words could not be established.

## Findings summary

| ID | Lens | Severity | Evidence | Finding |
|---|---|---:|---|---|
| S2-01 | Bug / data corruption | P2 | `PROVEN-IN-SANDBOX` | Direct block unescaping rewrites every `@@`, including mid-line text, so `@v4` block replies diverge from JSON and `@batch`. |
| S2-02 | Bug / checkpoint integrity | P2 | `PROVEN-IN-SANDBOX` | Saved checkpoint strings are trusted by type only and can be emitted as completed results without `_preview` validation. |
| S2-03 | Operational / hygiene blocker | P2 | `PROVEN-IN-SANDBOX` | `AGENTS.md` integrity is only checked against a writable manifest; `PROMPT.txt` is not hashed. |
| S2-04 | Operational / false-positive blocker | P2 | `PROVEN-IN-SANDBOX` | `WIRE_ECHO` rejects ordinary English containing reserved tokens/schema words outside protocol syntax. |
| S2-05 | Bug / false-negative validation | P2 | `PROVEN-IN-SANDBOX` | Punctuation-only translations pass for source lines with at most two Japanese characters; invisible format characters also pass final audit. |
| S2-06 | Parser contract inconsistency | P2 | `PROVEN-IN-SANDBOX` | Batch `@hold` parsing accepts invalid long reasons that direct `@v4` parsing rejects. |
| S2-07 | Conditional operational blocker | — | `SOURCE-OBSERVED` + synthetic reproduction | Every complete `[...]` span is treated as an immutable token, even when it is natural-language prose. Actual corpus incidence is unverified. |
| S2-08 | Overengineering | — | Source review | No separate bloat finding. The broad `TOKEN` and `WIRE_ECHO` patterns are reported as functional false-positive risks above, not as style-only complaints. |

---

## Detailed findings

### S2-01 — Direct `@v4` parser performs global `@@` replacement

**Severity:** P2 — Bug / data corruption  
**Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/story_worker.py:89-93`, especially line 92; caller at lines 102-115.

`_parse_slots()` uses `body.replace("@@", "@")` when `unescape_body=True`. That replaces every doubled `@` in a body, not just the leading escape pair described by `BATCH_RULE` (line 376). The batch parser removes only one leading `@` via `body.removeprefix("@")`.

**Reproduction:**

```text
@v4
@1
Contact foo@@bar.example
@end
```

The direct block parser returns `Contact foo@bar.example`; the equivalent JSON reply preserves `foo@@bar.example`. The batch parser also preserves the mid-line `@@`. A 1,000-case randomized `@` corpus produced **494 direct-vs-batch mismatches**. For a leading run of four `@` characters, the batch parser returns three while the direct parser returns two.

**Impact:** Data is modified before host validation. Email-like identifiers, literal doubled `@`, and strings containing repeated `@` can be irreversibly changed; direct `.txt` and JSON replies are not equivalent.

**Minimal fix:** Use the same leading-only unescape rule in both parsers (remove exactly one leading `@` after `_parse_slots()` has established that a leading `@` is escaped). Do not replace `@@` globally.

### S2-02 — Checkpoint values can bypass translation validation

**Severity:** P2 — Bug / data integrity  
**Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/story_worker.py:441-453`, `555-592` (particularly 567-592).

`_checkpoint_parts()` checks that saved values are strings, but does not require them to be nonblank or re-run `_preview()` against the corresponding packet line. When the checkpoint `job` digest matches, `run_worker()` trusts `state["t"]`; once `len(saved) == len(lines)`, it writes those values to `<sid>.json` and proceeds to `Ready for collection` without validating them.

**Reproduction:** A one-line checkpoint with the current job digest and `last: {"batch":"seed"}` was seeded twice:

- `t: {"1":""}` — worker wrote an empty translation and reported `Ready for collection`.
- `t: {"1":"これは日本語のままです。"}` — worker wrote the unchanged Japanese source and reported `Ready for collection`.

The result checkpoint files are accepted as ordinary allowed entries, but their contents are not covered by the job-file hashes. This does not prove a final installation bypass if a later host `audit()` is always run; it does prove the standalone worker can mark defective cached output complete.

**Impact:** A damaged or locally modified resume file can silently turn an incomplete job into a completed, invalid result. It also makes the CLI status misleading and can waste a later collection/audit cycle.

**Minimal fix:** Treat `results/.ckpt_*.json` as untrusted input. Before counting each saved key as done or writing a recovered result, re-run `_preview(packet, packet["lines"][key], saved_value)`; fail closed or move invalid cached values to `isolated`. Validate cached hold reasons with `_check_hold()` as well.

### S2-03 — Job hygiene has no immutable trust anchor for the manifest; `PROMPT.txt` is omitted

**Severity:** P2 — Operational / hygiene blocker  
**Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/story_worker.py:388-438`, especially 394, 418-427; `run_worker()` calls it at line 556.

The normal tamper check works: editing `AGENTS.md` while leaving the original assignment hash unchanged causes `changed job file: AGENTS.md`. However, `check_job_hygiene()` compares files to hashes stored inside `ASSIGNMENT.json`, and `run_worker()` calls it without the optional trusted `expected` digest. Replacing `AGENTS.md` and updating the assignment's `hashes["AGENTS.md"]` is accepted. Separately, `PROMPT.txt` is allowed at line 394 but is not included in the hashed `paths` set at lines 418-421; changing it is accepted without changing the manifest.

**Impact:** The check detects accidental edits relative to an unchanged manifest, but does not by itself establish adversarial integrity when the agent can rewrite both the instructions and the manifest. The prompt file is not covered even by that relative check.

**Minimal fix:** Anchor the assignment digest outside the writable job directory and pass that trusted digest to `check_job_hygiene(expected=...)` for worker execution and host collection. Include `PROMPT.txt` in the job hash set when it is intended to be immutable. Keep this finding bounded: a separate host-side call that supplies and verifies a trusted `expected` digest would mitigate the manifest-rewrite case.

### S2-04 — `WIRE_ECHO` rejects ordinary prose that mentions reserved words

**Severity:** P2 — Operational / false-positive blocker  
**Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/story_worker.py:222-225`, `239-245`.

`WIRE_ECHO` matches `@batch`, `@end`, or `@hold` anywhere in the candidate and matches quoted schema names such as `"speakers"` without requiring JSON/property context. `_validate_value()` rejects the match unless the exact matched substring already appears in the source.

**Reproduction:** For an ordinary Japanese source line, these valid English candidates are rejected as `wire echo leak`:

- `Hello @batch tomorrow.`
- `Hello @end marker.`
- `"speakers" are important.`

Ordinary email addresses, `@helper`, quotes, and `[color=red]...[/color]` markup passed the preview and full `audit()`/`audit_partial()` tests. Thus the problem is limited to the reserved spellings and quoted schema-key vocabulary, not all punctuation or `@` mentions.

**Impact:** A legitimate line that uses one of these words is quarantined as a defective protocol echo. The quoted word `speakers` is especially broad because it is normal dialogue vocabulary as well as a wire field name.

**Minimal fix:** Match protocol structure, not isolated vocabulary: require `@batch`/`@end`/`@hold` to appear in marker position and require schema words to appear in a JSON/object-key context. Retain the existing protections against actual serialized packet echoes.

### S2-05 — Two validator gaps permit defective or invisible output

**Severity:** P2 — Bug / false-negative validation  
**Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/story_worker.py:179-196` (especially 184-196); `239-252`.

Two independent edge cases pass `_preview()` and the host `audit()`:

1. **Short Japanese source:** the `empty translation` check runs only when the source contains more than two Japanese characters (line 195). For source `はい。` (two Japanese characters), candidates `...`, `!`, and `—` are accepted as the translation. The same punctuation-only candidates are rejected for longer Japanese source lines. This permits a clearly defective punctuation-only answer for a normal affirmative line.
2. **Invisible format characters:** `Hello\ufeffworld.` (embedded U+FEFF BOM) and `Hello\u200bworld.` (U+200B zero-width space) pass `_preview()` and `audit()`. The destination-control regex at line 186 does not cover these format characters.

**Impact:** Short lines can be marked translated without English content; invisible characters can be stored in otherwise valid dialogue and are difficult to spot in review.

**Minimal fix:** Do not use Japanese character count alone as the empty-translation exception. Use a narrow explicit exception for known vocalization/ellipsis cases or require meaningful translated content for ordinary dialogue. Reject or normalize U+FEFF and U+200B at the output boundary unless a documented use case requires them.

### S2-06 — `@hold` validation differs between batch and direct parsers

**Severity:** P2 — Parser contract inconsistency  
**Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/story_worker.py:67-73`, `97-100`, `102-115`, `525-535`.

`parse_direct_block_reply()` calls `_check_hold()` for every hold reason (lines 112-114). `parse_block_reply()` returns its `holds` dictionary directly at line 73 without applying the same check. A 241-character reason and a reason containing U+0001 are accepted by `parse_block_reply()` but rejected by the direct parser.

The normal worker path later calls `_check_hold()` in `_translate()` at lines 534-535, so the tested `step` command still rejects an invalid hold. The defect is the public parser/decode contract and parity: callers of `decode_reply()` can receive a hold reason that the direct parser would reject.

**Minimal fix:** Apply `_check_hold()` in the batch parser before returning, and keep JSON/block decoding on the same validation contract where holds are part of the accepted reply schema.

### S2-07 — All square-bracket spans are frozen as tokens, including possible prose

**Severity:** Conditional operational blocker (prevalence unverified)  
**Evidence:** `SOURCE-OBSERVED` with synthetic reproduction  
**Location:** `core/story_worker.py:16`, `179-183`, `270-296`.

`TOKEN` treats every complete `[...]` span as an immutable token, not just recognized engine tags such as `[color=...]` or `[rub:...]`. Consequently, `check_line("[こんにちは]", "[Hello]")` returns `tags/variables`; a bracketed natural-language stage direction cannot be translated. Known markup such as `[color=red]赤[/color]` → `[color=red]Red[/color]` works.

**Impact:** If bracketed dialogue or stage directions occur in story packets, those lines become impossible to translate without preserving their Japanese text. The provided ZIP did not include the separately referenced canonical/CDN samples, so actual prevalence cannot be established here.

**Minimal fix:** Tokenize recognized control tags and variables specifically. If arbitrary square brackets are intentionally reserved by the source format, document that invariant and add a packet-level test proving bracket contents are never natural-language text.

---

## Mandatory experiment coverage

| Area | Result |
|---|---|
| `parse_block_reply` and `parse_direct_block_reply` | LF, CRLF, leading BOM, leading blank rows, duplicate IDs, empty/whitespace slots, missing `@end`, trailing content, embedded multiline bodies, bare CR and NUL exercised. Strict structural rejection worked. Leading and mid-line `@@` fuzz exposed S2-01. |
| `decode_reply` / `decode_episode_reply` | JSON/block parity tested; BOM JSON accepted; duplicate JSON keys, non-object JSON, NaN, lone surrogate, invalid UTF-8 and the 8 MiB boundary exercised. Direct block vs JSON parity failed for `@@` content. |
| `@hold` | Blank/whitespace, overlength, non-printable and multiline reasons tested. Worker `_translate()` validates; batch parser's missing parser-level validation is S2-06. |
| `_validate_value`, `WIRE_ECHO`, equals protection, ruby, `check_line`, `auto_fix`, `_preview` | Emails, ordinary `@` mentions, quotes, color tags, masks, ruby, malformed brackets, reserved wire words, `=` outside recognized markup, and control/format characters exercised. False positives and false negatives are S2-04, S2-05 and S2-07. |
| `audit` / `audit_partial` | Valid email/mention/quote/color-tag content passed; three identical translations across distinct sources were rejected/quarantined. Punctuation-only short-line and invisible-format examples were accepted. |
| `run_worker()` and `python -B worker.py batch` | Valid job startup; strict standard-library-only import isolation; no `core.*` imports. |
| `step _out.txt`, `step _out.json`, `step -` | All three modes processed valid replies; file inputs were removed after successful processing. Mixed valid/defective/held windows isolated per slot. |
| Checkpoints / replay | Sparse `t` + `hints` checkpoint, `prev` ordering, hint placement, checkpoint-to-result crash recovery, matching receipt replay into the next episode, and cross-window duplicate-collapse detection passed. Forged checkpoint values exposed S2-02. |
| `AGENTS.md` / job hygiene | Ordinary `AGENTS.md` tampering was rejected. Rewriting its manifest hash was accepted; prompt tampering was accepted without any manifest change (S2-03). |

## Overall recommendation

Fix S2-01 and S2-02 before relying on direct `.txt` ingestion or resumable jobs as integrity boundaries. Fix S2-03 before treating the copied worker's job directory as adversarially tamper-evident. S2-04 through S2-06 are focused parser/validator consistency fixes. Resolve S2-07 by either narrowing token recognition or proving the source-format invariant with the missing canonical/CDN samples.

No changes were made to `Misora-Editor`; this delivery is an audit report only.