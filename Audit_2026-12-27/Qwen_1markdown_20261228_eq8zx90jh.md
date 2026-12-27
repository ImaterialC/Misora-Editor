The sandbox has no direct network egress, so I'll pull the pinned raw files via the web extractor, then reconstruct them byte-exact in the sandbox.
The extractor's markdown rendering strips backslashes from raw source — a critical issue for auditing escape handling. To get the exact byte sequence, I'll fetch it via the GitHub contents API (base64-encoded).
The extractor truncated the combined response. I'll fetch each file individually via the GitHub API (base64 guarantees exact bytes, verified against git blob SHAs).
```markdown
# Blind Adversarial Audit — Segment 1
## ImaterialC/Misora-Editor @ v1.5.9 (main@24380f09, ai-slices@3af4fae6afbffd86d6be7cc1605fe9594890e502)

**Method / fidelity.** All 12 pinned files were retrieved at the exact commit (GitHub Contents API + codeload tarball), each verified against its Git blob SHA-1 before use; `masking.py` was reassembled from `01_L1-300.py.txt` + `02_L301-728.py.txt` (728 lines, `ast.parse` OK). Probes ran in a pure-stdlib POSIX sandbox. Unpinned dependencies (`story_ast`, `story_worker`, `bundle_io`, `lipsync_others`, `subtitle_*`) were stubbed; the `glossary_v4` subsystem (catalog/validation/units/unit_name_composer/worker/masking) is self-contained and was exercised for real. **Out of pinned scope:** `story_worker.protect_equals/expose_equals` and `story_ast.BREAK_RE` — findings touching these are labelled accordingly. No Google Drive used. Line numbers refer to the pinned bytes.

---

## LENS 1 — BUG / DATA CORRUPTION / CRASH

### [P1] BUG-01 — `undo()` crash window between `unlink` and journal write permanently traps the receipt
- **cite:** `core/story_apply.py:244-246` (unlink → `save(... "undone")`), `core/story_apply.py:201-203` (`_inspect` installed branch), `core/story_apply.py:214-223` (`reconcile` only transitions `pending`).
- **evidence:** PROVEN-IN-SANDBOX
- **trigger/repro:**
  ```python
  # journal == installed receipt; dest already removed (crash after line 244, before line 246)
  save(j, {"sha":sha,"file":LEAF,"state":"installed","sid":SID,"source_sha":src_sha})  # dest absent
  inspect_receipt(SID,out,j)        # -> "conflict_blocked" ("ownership uncertain, missing or edited")
  undo(SID,out,j)                   # -> raises ValueError; journal stays "installed" forever
  reconcile_pending_receipt(...)    # -> "conflict_blocked" (no transition)
  ```
  Sandbox output: `E inspect: conflict_blocked / E undo TRAPPED -> ownership uncertain, missing or edited | journal still: installed`.
- **why:** `install()` survives the symmetric publish-before-journal window via `pending → recoverable_promote/clear`, but `undo()` has **no intermediate state** between `installed` and `undone`. A crash (or `KeyboardInterrupt`/power loss) after `dest.unlink()` leaves `installed` + missing file, which `_inspect` classifies as `conflict_blocked`; neither `reconcile` nor `undo` can ever finalize it. The output file is gone but the ledger claims ownership — repeated apply/undo is blocked.
- **minimal fix:** mirror the `pending` design: write+fsync a transitional `state:"removing"` before `dest.unlink()`, and teach `_inspect`/`reconcile` to resolve `removing`+absent→`undone`, `removing`+present→`installed` (rollback). (Reordering `save(undone)` before `unlink` is NOT safe — it orphanizes the file on the opposite crash.)

### [P2] BUG-02 — `units.resolve()` leaks raw `sqlite3.OperationalError` when `unit_data` / `unit_profile` is absent
- **cite:** `core/glossary_v4/units.py:132-135` (unguarded `unit_data LEFT JOIN unit_profile`); contrast guarded comment tables at `units.py:140-146`.
- **evidence:** PROVEN-IN-SANDBOX
- **trigger/repro:**
  ```python
  # DB with unit_data only (no unit_profile):
  resolve(db, snap)  # -> sqlite3.OperationalError: no such table: unit_profile  (UNCAUGHT)
  # DB with unit_profile only (no unit_data):
  resolve(db, snap)  # -> sqlite3.OperationalError: no such table: unit_data     (UNCAUGHT)
  ```
  Sandbox: `missing unit_profile -> UNCAUGHT OperationalError: no such table: unit_profile`; `missing unit_data -> UNCAUGHT OperationalError : no such table: unit_data`.
- **why:** `resolve()` promises clean failure ("An unavailable configured DB is never implicit opt-out") and *does* guard `unit_comments`/`room_unit_comments` via `sqlite_master`, but the primary card/profile query assumes both tables exist. A partial/malformed DB dump crashes with a raw driver exception instead of `ValueError`, bypassing the caller's `except ValueError` handling. (Duplicate card/profile, missing reviewed unit, `no_db`, `db=None` all fail cleanly — verified.)
- **minimal fix:** existence-check `unit_data`/`unit_profile` in `sqlite_master` before line 132 (as done for the comment tables) and raise `ValueError("Missing required DB table: ...")`; or wrap the query in `try/except sqlite3.Error → ValueError`.

### [P2] BUG-03 — Nested NGUI ruby+color spans are mis-protected; character text inside the ruby span gets masked
- **cite:** `core/glossary_v4/masking.py:52` (`\[rub:[^\]\r\n]*\]` stops at first `]`), `masking.py:62-65` (`PROTECTED_SPAN_RE`), `masking.py:321-323,352-354` (interval protection).
- **evidence:** PROVEN-IN-SANDBOX
- **trigger/repro:**
  ```python
  PROTECTED_SPAN_RE.finditer("[rub:[color=FF0000]リリ[/color]]")
  # spans == ['[rub:[color=FF0000]', '[/color]']   <- ruby span truncated at inner ']'
  engine.substitute("[rub:[color=FF0000]リリ[/color]]").masked_jp
  # == '[rub:[color=FF0000][[G_F_1001]][/color]]'  <- リリ masked INSIDE ruby; trailing ']' orphaned
  ```
- **why:** every bracket-span alternative (`[rub:…]`, `[color…]`, `[size…]`) uses `[^\]\r\n]*` and terminates at the first `]`. Any nested bracket span leaves the inner text unprotected, so `substitute()` masks a surface that is semantically inside a protected span, corrupting the ruby/color structure on restore.
- **minimal fix:** in `build()`/`substitute()`, detect nested protected brackets and raise `ValueError("unrepresentable source")` (same posture as the existing `r:`/`[[g_` guard at `story_packet.py:230`), rather than silently mis-masking. (A balanced-span scanner is the heavier alternative.)

### [P2] BUG-04 — Legacy `/1` adapter replay accepts NGUI `[color]` corruption that `/2` blocks
- **cite:** `core/glossary_v4/worker.py:13-15` (`ADAPTER_V1→_PROTECTED_SPAN_RE_V1`), `worker.py:220-222` (`finish()` span-equality uses adapter regex), `worker.py:77-95` (`from_state` accepts `/1`); `masking.py:49-65` (V1 lacks `[color]`/`[/color]`).
- **evidence:** PROVEN-IN-SANDBOX
- **trigger/repro:**
  ```python
  src = "[color\ue000FF0000]リリ[/color]"
  # /1: finish("1", src, "[color\ue00000FF00][[G_F_1001]][/color]") -> {'value': '[color\ue00000FF00]Lily[/color]'}  (ACCEPTED)
  # /2: same call                                                  -> {'hold': 'protected spans changed'}
  # bool(V1.search("[color=FF0000]")) == False ; bool(V2.search(...)) == True
  ```
- **why:** `from_state` still pins and replays `/1` receipts, whose `finish()` integrity gate compares spans with `_PROTECTED_SPAN_RE_V1` — which does not recognize NGUI `[color=…]`/`[/color]`. A translator that mutates the color tag passes `/1` undetected (silent escaping corruption). `/2` correctly holds. This is reachable offline-replay surface, relevant to Proceed authorization.
- **minimal fix:** in `finish()` (worker.py:220) compare source-vs-restored spans with the maximal `PROTECTED_SPAN_RE` regardless of adapter (strengthens the guard without changing masking semantics or `dump_state()` replay-exactness). Alternatively refuse `/1` at the gatekeeper.

### [P2] BUG-05 — Full-width-signed numeric META title bypasses the numeric guard
- **cite:** `core/story_packet.py:78` and `:83` (`re.fullmatch(r"[+-]?\d+", args[0].strip())`).
- **evidence:** PROVEN-IN-SANDBOX
- **trigger/repro:**
  ```python
  fields(doc([rec(cmd_id=0, args=["＋１２３"])]))  # -> yields role="title"  (NOT skipped)
  fields(doc([rec(cmd_id=0, args=["１２３"])]))    # -> skipped (\d matches full-width digits)
  ```
- **why:** `\d` matches full-width digits, but `[+-]` is ASCII-only, so a full-width sign (`＋`/`－`) defeats `fullmatch`. Purely-numeric titles like `＋１２３` are sent for translation while `１２３` is guarded — inconsistent handling of the same numeric class.
- **minimal fix:** NFKC-normalize the stripped arg before the numeric `fullmatch` (or widen the sign class to `[+\-＋－−]`), so full-width-signed numerics are guarded identically.

### [P2] BUG-06 — `units.resolve()` silently follows a symlinked DB path
- **cite:** `core/glossary_v4/units.py:115` (`Path(db).resolve().as_uri()`).
- **evidence:** PROVEN-IN-SANDBOX
- **trigger/repro:** `os.symlink(good_db, link); resolve(link, snap)` → succeeds, reads target (`owner=1001`).
- **why:** `Path.resolve()` dereferences symlinks, contradicting the strict no-reparse posture enforced everywhere in `story_files.py`. Read-only mode limits impact, but a symlinked DB redirect is accepted without the reparse check applied to bundles/outputs.
- **minimal fix:** reject symlink/reparse components on `db` (reuse `assert_no_reparse_in_path`) before opening, or open with `O_NOFOLLOW` semantics consistent with `story_bundle.py:37-39`.

---

## LENS 2 — OPERATIONAL / UX BLOCKER

### [BLOCK] BLK-01 — `blocked` receipts are terminal: a cleared collision still traps `reconcile`/`undo`
- **cite:** `core/story_apply.py:191-192` (`blocked → conflict_blocked`), `:214-223` (reconcile transitions only `pending`), `:239-240` (`undo` raises on `conflict_blocked`).
- **evidence:** PROVEN-IN-SANDBOX
- **trigger/repro:**
  ```python
  save(j, {"sha":sha,"file":LEAF,"state":"blocked","sid":SID,"source_sha":src_sha})  # dest removed afterwards
  inspect_receipt(...)               # -> "conflict_blocked"
  reconcile_pending_receipt(...)     # -> "conflict_blocked"  (never clears)
  undo(...)                          # -> raises ValueError
  ```
  Sandbox: `F inspect: conflict_blocked / reconcile: conflict_blocked / F undo TRAPPED`.
- **why:** once a publish collision writes `blocked` (`story_apply.py:138-141`), no API path ever clears it — even after the colliding destination is deleted. Only a fresh `install()` (which overwrites the journal) recovers; any workflow driving `reconcile`/`undo` is stuck and must hand-edit the journal.
- **minimal fix:** in `_inspect`, when `state=="blocked"` and `dest` is absent, return `recoverable_clear` so `reconcile` can finalize `undone`; keep `conflict_blocked` only while a foreign file actually occupies `dest`.

### [BLOCK] BLK-02 — `cmd 100` locations / `cmd 11` choices with non-canonical arity are silently dropped
- **cite:** `core/story_packet.py:85-88` (`cmd 11` requires `len(args)==2` + numeric `args[1]`; `cmd 100` requires `len(args)==1`).
- **evidence:** PROVEN-IN-SANDBOX (drop demonstrated on synthetic records); real-layout prevalence SOURCE-OBSERVED (`story_ast`/real ADV layouts unpinned).
- **trigger/repro:**
  ```python
  fields(doc([rec(100, ["School",""])]))   # len==2 -> NOT yielded (location untranslated)
  fields(doc([rec(11,  ["Go left","x"])])) # args[1] non-numeric -> NOT yielded
  fields(doc([rec(11,  ["Go left"])]))     # len==1 -> NOT yielded
  ```
- **why:** the strict equality/numeric predicates mean any location/choice record carrying a trailing empty arg, an extra arg, or a non-numeric flag is excluded from `addresses` with no flag or review reason — a silent coverage gap rather than a surfaced review item.
- **minimal fix:** yield `location` from `args[0]` whenever it is non-blank/non-numeric regardless of extra args; for `cmd 11`, treat `args[1]` as a choice flag when present-and-numeric but still yield the choice text otherwise (or emit a `review_reason` instead of dropping).

### [BLOCK] BLK-03 — `BREAK.split` vs `PROTECTED_SPAN_RE` CRLF coalescing can raise spurious "break inside protected content"
- **cite:** `core/story_packet.py:27` (`BREAK = (\\n|BREAK_RE)`), `:220-224` (whole-raw vs per-part span multiset guard); `core/glossary_v4/masking.py:59` (`\r\n` matched as one span).
- **evidence:** SOURCE-OBSERVED (span coalescing PROVEN; trigger depends on unpinned `story_ast.BREAK_RE`).
- **trigger/repro (mechanism proven):**
  ```python
  [m[0] for m in PROTECTED_SPAN_RE.finditer("a\r\nb")]            # == ['\r\n']  (one span)
  [m[0] for p in ["a\r","\n","b"] for m in PROTECTED_SPAN_RE.finditer(p)]  # == ['\r','\n']
  # If BREAK_RE splits the LF of a CRLF, parts separate CR/LF -> multisets differ -> ValueError("break inside protected content")
  ```
- **why:** the guard compares `finditer(raw)` against `finditer` over split parts; `PROTECTED_SPAN_RE` coalesces CRLF into a single span while a `BREAK_RE` that matches bare LF splits it, so a valid CRLF-bearing line can be falsely rejected as a break inside protected content.
- **minimal fix:** canonicalize CRLF→LF (or compare span multisets under a CRLF-normalizing view) on both sides of the equality at `story_packet.py:222-223` so coalescing cannot create a false mismatch.

### [BLOCK] BLK-04 — `protect_equals`/`expose_equals` round-trip cannot be validated within the pinned scope
- **cite:** call sites `core/story_packet.py:177` (`expose_equals`), `:250` (`protect_equals`); `core/glossary_v4/worker.py:207,218` (`finish` rejects `=`/`\r`/`\n` in value and restored output).
- **evidence:** SOURCE-OBSERVED (`core/story_worker.py` is NOT pinned; stubbed as `=`↔`\ue000`).
- **observation:** the call-site contract is internally consistent — source is `protect_equals`-escaped before `add`, `finish()` forbids raw `=`/CR/LF so the worker boundary must carry `\ue000`, and `narrative_packet` re-exposes with `expose_equals`. The `/2` color protection (`masking.py:63`) explicitly accepts `\ue000` as the escaped `=`. **The actual round-trip implementation is out of scope and unverified here**; it must be audited in `story_worker.py` in a later segment. No claim of correctness is made beyond call-site consistency.

---

## LENS 3 — OVERENGINEERING / BLOAT

### [OVERENG] OVR-01 — Dual protected-span regexes + adapter pinning maintain a fragile legacy integrity path
- **cite:** `core/glossary_v4/masking.py:49-65` (`_PROTECTED_SPAN_RE_V1` + appended color alt), `core/glossary_v4/worker.py:13-15` (`_ADAPTER_SPAN_RE`).
- **evidence:** SOURCE-OBSERVED (mechanism PROVEN in BUG-04).
- **why:** V1 exists solely to replay `/1` receipts, and its weaker span set is the direct cause of BUG-04. Two regexes that must stay in sync (the color alt is string-appended to `V1.pattern`) are a maintenance trap.
- **minimal fix:** decouple the `finish()` integrity check from the masking adapter (always use the maximal span set for the source/restored comparison), allowing V1 to be retired without weakening the guard.

### [OVERENG] OVR-02 — `publish_file_atomic(overwrite=True)` retry/fingerprint machinery is heavy for a local single-writer tool
- **cite:** `core/story_files.py:261-312` (pre-replace `expected_stat`, 5-attempt backoff loop), `:307` (`except (PermissionError, OSError)`).
- **evidence:** SOURCE-OBSERVED.
- **why:** the `(dev,ino,mtime_ns,size)` fingerprint treats a benign mtime touch (e.g., AV scanner) as a concurrent modification (`StoryIOError`), and the bounded exponential-backoff retry adds complexity for a workflow that already holds a workflow lock. `PermissionError` is a subclass of `OSError`, so listing both is redundant.
- **minimal fix:** drop `st_mtime_ns` from the concurrency fingerprint (keep `dev/ino/size`), collapse to `except OSError`, and reduce/remove the retry loop given the external lock.

### [OVERENG] OVR-03 — `_read_bundle_bytes_with_fingerprint` overclaims "zero-TOCTOU"
- **cite:** `core/story_bundle.py:34` (docstring), `:37-39` (`O_NOFOLLOW` final-component only), `:58-61` (fstat consistency).
- **evidence:** SOURCE-OBSERVED.
- **why:** `O_NOFOLLOW` guards only the final component; intermediate path components can still be swapped after `assert_no_reparse_in_path`. The fstat size/mtime check protects *content* integrity, not the path walk, so "zero-TOCTOU" is inaccurate.
- **minimal fix:** correct the docstring to "single-FD content-stable read; final-component nofollow" (no behavior change needed).

### [OVERENG] OVR-04 — Duplicated segment-hygiene logic with an inconsistent reserved-name gap (Windows)
- **cite:** `core/story_files.py:59-75` (`validate_safe_relative_path` checks reserved names at `:73`) vs `:175-183` (`normalize_cli_absolute_path` clean-segs loop omits reserved-name check); `:44-48` (`st_file_attributes` reparse detection).
- **evidence:** SOURCE-OBSERVED (sandbox is POSIX; Windows branches `:136-162` not executed).
- **why:** two functions re-implement segment hygiene; `normalize_cli_absolute_path`/`ensure_safe_directory` never call `is_windows_reserved_name`, so a Windows output dir such as `C:\out\NUL` is not rejected (the published leaf is always `storydata_*.unity3d`, so exploitability is low). Reparse detection also relies on `st_file_attributes` (Python ≥3.8); older interpreters miss junctions.
- **minimal fix:** share one segment validator (including reserved names) between both functions; document the Python ≥3.8 requirement for junction detection.

---

## Verified-correct (probed, no finding)
- **Replay isolation `/1` vs `/2`:** `from_state` rejects wrong digest, wrong glossary digest, tampered substitution ledger (`Assignment does not replay exactly`), and sealed-extension; `/1` replays with `_PROTECTED_SPAN_RE_V1` and seals. (`worker.py:77-95`)
- **JSON guards:** duplicate keys (incl. nested), floats, `NaN`, `Infinity`, exponent floats rejected; deep nesting rejected via caught `RecursionError` (~5e3 depth); malformed state → `Malformed assignment state`. (`catalog.py:33-38`, `worker.py:80-93`)
- **Stutter / honorific slots:** `リ、リリ` stutter-skip+unmasked; `リリさん`→`:san`; `リリさーん`/`リリちゃーん` elongated→un-slotted; `リリさんぽ` blocked by `suffix_lexeme_excludes`; `リリさんは`→`:san`+`は`; `き、騎士` kanji stutter. (`masking.py:66-67,275-299,427-440`)
- **`_nameplates` / `resolve_adv_speaker` / `attribution`:** crossover bare-name ambiguity flagged; `？`/`ナレーション`/empty → no inference; `＆`→`&` normalization; unit validation rejects `0,-1,"5",1.0,True`; missing evidence rejected; unknown speaker → review. (`story_packet.py:91-150`)
- **`story_files` guards (POSIX):** traversal/backslash/colon/reserved/trailing-space-dot rejected; symlink and symlink-prefix rejected; `publish_file_atomic(overwrite=False)` create-if-absent + `FileExistsError` cause; `overwrite=True` refuses symlink dest; `write_bytes_atomic` OK. (`story_files.py:59-108,218-334`)
- **Crash windows (recoverable):** `pending`+absent→`cleared_unpublished`; `pending`+match→`promoted`; `installed`+match→`undo` OK; legacy 3-key receipt undo OK; wrong-`sid` bound receipt→`conflict_blocked`. (`story_apply.py:177-246`)
- **`units.resolve` happy/edge:** `no_db=True`→`None`; `db=None`→`ValueError`; duplicate card/profile→`ValueError`; missing reviewed unit→`ValueError`; `?`-in-path handled via `as_uri`. (`units.py:108-149`)
- **`inject()` literal-`\n` vs LF (SOURCE-OBSERVED, consistent):** ADV dialogue/narration converts wrap-introduced real LF to `doc.break_char` (`story_apply.py:58`) while preserving literal `\n`; movie/lipsync `patch_rows` inserts verbatim and retains original separators (`:67-93`); `worker.finish` already forbids real CR/LF in values (`worker.py:207,218`). No corruption demonstrated.

## Priority summary
| ID | Lens | Severity | Evidence |
|----|------|----------|----------|
| BUG-01 undo unlink/journal trap | 1 | P1 | PROVEN |
| BUG-02 units missing-table crash | 1 | P2 | PROVEN |
| BUG-03 nested ruby+color mis-mask | 1 | P2 | PROVEN |
| BUG-04 /1 color-corruption accepted | 1 | P2 | PROVEN |
| BUG-05 full-width numeric guard bypass | 1 | P2 | PROVEN |
| BUG-06 units symlink DB followed | 1 | P2 | PROVEN |
| BLK-01 blocked receipt terminal | 2 | BLOCK | PROVEN |
| BLK-02 cmd 11/100 arity silent drop | 2 | BLOCK | PROVEN (synthetic) |
| BLK-03 CRLF span-guard false positive | 2 | BLOCK | SOURCE-OBSERVED |
| BLK-04 protect/expose round-trip | 2 | BLOCK | SOURCE-OBSERVED (out of scope) |
| OVR-01..04 | 3 | OVERENG | SOURCE-OBSERVED |
```