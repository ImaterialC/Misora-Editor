# Segment 2 — Blind Adversarial Audit: `core/story_worker.py`
**Target:** `ImaterialC/Misora-Editor` @ `v1.5.9` (`main@24380f09`, `ai-slices@3af4fae6afbffd86d6be7cc1605fe9594890e502`)
**Inputs read (GitHub only, no Drive):** the two pinned raw slices `01_L1-351.py.txt` (blob `2ec82400…`, 13141 B) and `02_L352-653.py.txt` (blob `1e5f4778…`, 13311 B), fetched both as raw text and as base64 via the GitHub contents/blobs API at the pinned commit.

## Method & integrity disclosure (read first)
- The sandbox has **no egress** (raw fetches reset), so slices were retrieved via the extractor and reconstructed in-sandbox from the **base64 blob** (transport-safe). Slice 01 was fully base64-decoded and its content cross-checked line-by-line against the raw text; structure maps to exactly L1–351 / L352–653.
- **PROVEN-IN-SANDBOX — transport corruption caught:** the plain-text extractor silently rewrites the source literal `\\n` to `n` and collapses double blank lines. The base64 decode proves the real source is `or "\\n" in dst` (`story_worker.py:184`) and `re.search(r"[\r\n]|\\n", value)` (`story_worker.py:245`). **This dispels the tempting false positive that `check_line`/`_validate_value` reject every line containing the letter “n” — they do not.** Any audit built on the plain-text rendering alone would fabricate a P0 here.
- **Quota caveat (honesty):** reconstruction/verification consumed the tool budget; the behavioral fuzz harness (parse/validate/run_worker probes) was **not executed to completion** before quota exhaustion. Therefore every behavioral finding below is **SOURCE-OBSERVED** with a concrete trigger/repro, not PROVEN-IN-SANDBOX. Only the two integrity items above are sandbox-proven. Slice-02 line numbers are from the reconstructed pinned source.

---

## Lens 1 — BUG / DATA CORRUPTION / CRASH

### F1 · P2 · `@@` unescape is asymmetric between batch and direct transports
`story_worker.py:92` — `value = body.replace("@@", "@") if unescape_body else body.removeprefix("@")`
**SOURCE-OBSERVED.** Batch mode strips only one leading `@`; direct mode collapses **every** `@@` anywhere.
**Trigger:** body line `Mail me at a@@b today` → `parse_block_reply` yields `t` value `Mail me at a@@b today`; `parse_direct_block_reply` yields `lines` value `Mail me at a@b today`. Same logical reply, two different installed strings → silent data corruption that depends only on transport.
**Minimal fix:** use one rule in both paths, e.g. `value = body[1:] if body.startswith("@@") else body` after the L90 guard, or apply the identical leading-only unescape in both modes.

### F2 · P1 · `audit` rejects every direct reply that contains a hold the parser itself emits
`story_worker.py:353` (`set(answer) != {"version","lines"}`) vs `story_worker.py:110-114` (`reply["hold"] = holds`).
**SOURCE-OBSERVED.** `parse_direct_block_reply` adds a `"hold"` key whenever any `@hold` slot exists; the strict host validator `audit` demands the key set be exactly `{"version","lines"}`.
**Trigger:** direct episode reply containing `@hold 5` + reason → parser returns `{"version":4,"lines":{…},"hold":{"5":…}}` → `audit(...)` raises `expected complete v4 reply with exact line IDs` at L356. Any held direct episode is un-auditable.
**Minimal fix:** in `audit`, accept optional hold: `set(answer) - {"hold"} == {"version","lines"}` (and validate holds separately), or strip `hold` before the strict path.

### F3 · P2 · Replay idempotency is “last episode wins”, contradicting its own comment
`story_worker.py:574-575` (`if done and state["last"].get("batch") != "seed": last = state["last"]`) and `:600-604`.
**SOURCE-OBSERVED.** The loop overwrites `last` for every episode in `job["ids"]` order, so only the **final** episode’s receipt survives. The comment at L573 claims later pre-seeded episodes “must not hide the actual last step on replay”, but the code does the opposite for earlier episodes.
**Trigger:** episodes A (complete, receipt RA) then B (in progress, receipt RB). Re-submitting A’s batch payload RA: `last==RB != RA`, and `current` points at B, so `receipt["batch"] != current[-1]` → `stale or conflicting batch` (L604) instead of the intended `{"replay":true}`. Crash/replay of a non-final episode is rejected.
**Minimal fix:** match the receipt against the specific episode’s checkpoint (keyed by sid/batch) rather than a single global `last`.

### F4 · P2 · `WIRE_ECHO` false-positives on ordinary quoted dialogue
`story_worker.py:222-225` (regex) applied at `:243-244`.
**SOURCE-OBSERVED.** Alternatives match the bare quoted words `"speakers"`, `"unconfirmed"`, etc., and `@hold\b`/`@end\b` anywhere in the value.
**Trigger:** value `The "speakers" were blown out.` or `Don't @end me yet.` with a source lacking those substrings → `wire echo leak`. Legitimate English is isolated.
**Minimal fix:** anchor the JSON-key alternatives to a structural context (e.g. require the surrounding `{`/`[` wire framing) instead of matching the quoted token in free prose.

### F5 · P2 · Sparse-checkpoint validation is inconsistent between the two entry points
`story_worker.py:456-462` (`checkpoint_details` silently returns empty on job mismatch) vs `:465-469` (`checkpoint_progress` raises `oversized checkpoint`).
**SOURCE-OBSERVED.** `_checkpoint_parts` (L447-452) enforces `done ⊆ lines` and disjointness, but a checkpoint whose `done` exceeds `total` is a hard error via `checkpoint_progress` while a wrong-`job` checkpoint is silently discarded via `checkpoint_details`. A corrupted-but-same-job oversized state aborts the whole run; a stale state is ignored. The asymmetry makes failure modes unpredictable for the host.
**Minimal fix:** route both through one policy (either quarantine-and-reset or raise) so oversized/stale states are handled uniformly.

---

## Lens 2 — OPERATIONAL / UX BLOCKER

### B1 · BLOCK · Standalone worker hard-crashes on Python < 3.12 (`Path.is_junction`)
`story_worker.py:49` — `if path.is_symlink() or path.is_junction() or not path.is_file() ...`
**SOURCE-OBSERVED.** `Path.is_junction()` exists only on 3.12+. On 3.9–3.11 every `read()`/`read_reply()` raises `AttributeError`, which `main` catches and converts to `exit 5` — i.e. the “single standalone file” deployment cannot read any packet/reply on common runtimes.
**Trigger:** run `worker.py batch` under Python 3.11 → `AttributeError: 'PosixPath' object has no attribute 'is_junction'` → exit 5 before any work.
**Minimal fix:** `getattr(path, "is_junction", lambda: False)()` or gate on `hasattr(Path, "is_junction")`; document 3.12 as the floor otherwise.

### B2 · BLOCK · `JUNK` substring scan rejects realistic narrative English
`story_worker.py:15` (`\b(?:TODO|TBD|FIXME|dummy|placeholder|untranslated|lorem ipsum)\b`) applied at `:189-190`.
**SOURCE-OBSERVED.** These are matched anywhere in the value, and any translated line (`src != dst`) containing them is rejected as `dummy/note`.
**Trigger:** src `ダミーの人形を置いた` → dst `She set down the dummy mannequin.` → `dummy/note`. Likewise “Check the TODO list.”, “a placeholder in the story”, etc. Whole-line anchors exist only for `N/A|xxx|test translation`, not for the word list.
**Minimal fix:** restrict the word-list branch to whole-line/standalone-note context (as already done for `N/A`), or require a note marker (`TL note`, `[[G_`) rather than bare narrative words.

### B3 · BLOCK · `_collapse` isolates legitimate repeated translations
`story_worker.py:299-310` (threshold `len(set(group.values())) >= 3`) enforced at `:549-551` and `:367-369`.
**SOURCE-OBSERVED.** Three distinct JP sources (≥6 chars, non-label) that correctly share one English rendering are all deleted/isolated.
**Trigger:** `分かりました。` / `了解しました。` / `承知しました。` each translated `I understand.` → all three flagged `duplicate translation across distinct sources` and removed; in `audit` the entire reply raises. Common acknowledgements/short phrases are routinely identical across distinct cues.
**Minimal fix:** raise the distinct-source threshold and/or exempt a curated set of high-frequency short renderings; treat collapse as a warning flag, not a hard delete, in the worker path.

### B4 · BLOCK · Held direct episodes cannot pass host validation
Cross-ref **F2** (`story_worker.py:353` vs `:114`). Operationally, the moment a translator holds any line in a direct episode, the reply is rejected wholesale — a UX dead-end for the clarification workflow the `@hold` mechanism exists to support.

---

## Lens 3 — OVERENGINEERING / BLOAT

### O1 · OVERENG · Private-use `U+E000` equals-shuttle is an intricate workaround layer
`story_worker.py:218-236` (`_EQUALS`, `ATTR_TAG`, `protect_equals`, `expose_equals`), consumed at `:245`, `:289`, `:312-318`.
**SOURCE-OBSERVED.** A reserved PUA codepoint is injected into recognized tags, shuttled through an external `Assignment.finish`, then restored — with a reserved-character guard and a second `protect_equals` on the restored text. This is a Rube-Goldberg bridge for an external “no `=`” constraint.
**Minimal fix:** if the Assignment boundary is under project control, pass tags via a structured field/encoding instead of a sentinel codepoint; otherwise isolate the shuttle in one adapter rather than threading protect/expose through `_preview`, `_validate_value`, and `_audit_line`.

### O2 · OVERENG · `WIRE_ECHO` enumerates protocol tokens instead of validating structure
`story_worker.py:222-225`.
**SOURCE-OBSERVED.** A hand-maintained alternation of specific JSON key names (`arc_overview`, `term_rules`, `unconfirmed`, `suffixes`, `speakers`, …) plus `@batch|@end|@hold`. Brittle (misses new keys) and the direct cause of **F4** false positives.
**Minimal fix:** detect echoed *frames* structurally (a value that parses as a wire object/array) rather than blacklisting individual key spellings in prose.

### O3 · OVERENG · `decode` re-serializes every payload just to reject NaN/surrogates
`story_worker.py:41` — `encode(obj)  # Reject non-finite numbers and lone UTF-16 surrogates.`
**SOURCE-OBSERVED.** Full re-`json.dumps` on every read doubles serialization cost to catch two rare cases.
**Minimal fix:** `json.loads(..., parse_constant=_reject)` for non-finite numbers and a targeted surrogate check, avoiding the second full encode.

### O4 · OVERENG (minor) · Directory-fsync ceremony for tiny checkpoint writes
`story_worker.py:139-150` (`fsync_directory_best_effort`) invoked from `save` (`:167`).
**SOURCE-OBSERVED.** `os.replace` is already atomic; the extra POSIX `O_DIRECTORY` fsync with best-effort swallow adds platform-specific code for marginal durability benefit on small job files. Defensible, but trimmable if crash-window requirements don’t demand it.

---

## Sandbox-proven items (for the record)
- **PROVEN-IN-SANDBOX · `story_worker.py:184` & `:245`:** base64 decode confirms the literals are `"\\n" in dst` and `r"[\r\n]|\\n"`. No “rejects all ‘n’” defect exists; the plain-text rendering that suggests otherwise is an extractor artifact (`\\n`→`n`, blank-line collapse).
- **PROVEN-IN-SANDBOX · reconstruction integrity:** slice 01 decoded from blob `2ec82400…` matches the raw text for every function (encode…audit_partial) and maps to L1–351; slice 02 blob `1e5f4778…` retrieved and parsed (L352–653). Behavioral probes were queued but not run before quota exhaustion — hence the SOURCE-OBSERVED labeling above.

**Net:** 5 bug/corruption findings (F1–F5), 4 operational blockers (B1–B4, B4≡F2), 4 overengineering notes (O1–O4). Highest-impact fixes: unify `@@` unescaping (F1), allow `hold` in `audit` (F2/B4), guard `is_junction` for <3.12 (B1), and de-substring `JUNK`/`_collapse` (B2/B3).