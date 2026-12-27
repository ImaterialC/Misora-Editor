# Segment 8 — Blind Adversarial Audit: `ImaterialC/Misora-Editor` @ v1.5.9
**Pinned:** `main@24380f09` · `ai-slices@3af4fae6afbffd86d6be7cc1605fe9594890e502`
**Auditor lens:** independent, adversarial, sandbox-probed.

## Method & provenance
- Read ONLY the 24 pinned raw slices/files at commit `3af4fae…` via GitHub raw + GitHub contents API (base64, byte-exact). **No Google Drive.** Escape-critical slices were sha1-verified against the git blob (`xuat_index/01` = `817f9add…`, `xunity_sync/01` prefix, `mtl_engine/01` prefix, `search_engine/01` = `16223af7…`).
- Sandbox = CPython 3.10 (target is 3.12; the only platform-sensitive constant checked, `stat.FILE_ATTRIBUTE_REPARSE_POINT`, exists on both — see “verified-correct” note).
- Line numbers for sha-verified slices are **exact**. For non-decoded slices/full files, the citation gives the function plus the pinned slice range; the numeric line is a best-effort locate within that range and is marked `≈`.
- Labels: `PROVEN-IN-SANDBOX` = executed here; `SOURCE-OBSERVED` = read from pinned source.

---

## LENS 1 — BUG / DATA CORRUPTION / CRASH (P0/P1/P2)

### [P1-1] XUAT escape/unescape are NOT inverses — literal `\n` in a value is silently turned into a real newline on sync→reload  `PROVEN-IN-SANDBOX`
- **Where:** `core/xunity_sync.py:25` (`_ESCAPE_NL_PARITY_RE = re.compile(r"(\\*)(\r\n|\r|\n|\\n)")`) and `core/xunity_sync.py:216-235` (`escape_xuat_value`); counterpart `core/xuat_index.py:47` (`_PARITY_NL_RE = re.compile(r"(\\+)n")`) and `core/xuat_index.py:89-100` (`unescape_xuat_value`). Consumed on read at `core/xuat_index.py:455-479` (`_parse_rows` yields `unescape_xuat_value(value)`).
- **Root cause:** `unescape_xuat_value` only converts an **odd** backslash-run before `n` to LF and **leaves even runs untouched** — it never performs the `\\ → \` reduction. `escape_xuat_value` (L227-230) returns a literal `\n` token **unchanged** for even parity instead of doubling the backslash. The pair therefore cannot represent a literal backslash-followed-by-`n`.
- **Repro (executed with the exact decoded functions):**
  - `escape("C:\\path\\new")` → `"C:\\path\\new"` (unchanged) → `unescape(...)` → `"C:\\path" + "\n" + "ew"`  → **CORRUPT**
  - `escape("a\\nb")` → unchanged → `unescape` → `"a\nb"` (real LF)  → **CORRUPT**
  - `escape("\n")` (literal backslash-n) → unchanged → `unescape` → real LF  → **CORRUPT**
- **Impact:** any translation containing a literal `\n` sequence (Windows paths, `\note`, escaped text) is corrupted the first time it is written by `find_and_update`/`batch_sync` and re-read by the indexer. Silent data loss.
- **Minimal fix:** make the pair a true inverse — escape must emit `\\` for every literal backslash and `\n` for newlines; unescape must be a left-to-right backslash unescaper (`\\→\`, `\n→LF`). If the on-disk parity format must be preserved, at minimum double a backslash that precedes `n`/`=` in `escape_xuat_value` **and** halve even backslash-runs in `unescape_xuat_value`.

### [P2-1] Value-internal CRLF / CR are normalized to LF by the escaper  `PROVEN-IN-SANDBOX`
- **Where:** `core/xunity_sync.py:25` + `:231-233` (the `\r\n|\r|\n` alternation collapses every EOL to `\n`).
- **Repro (executed):** `escape("a\r\nb")` → `"a\\nb"` → `unescape` → `"a\nb"`; `escape("a\rb")` → `"a\nb"`. Round-trip ≠ identity.
- **Impact:** value-internal line breaks lose CR/CRLF. Likely tolerable for display, but contradicts the module’s “strictly preserves line endings” claim for value content.
- **Minimal fix:** if fidelity is required, escape CRLF/CR distinctly (e.g. `\r\n` / `\r`) and unescape them back; otherwise document that value-internal EOLs are canonicalized to LF.

### [P2-2] ReDoS guard admits polynomial-backtracking regexes; search can hang on one long line  `PROVEN-IN-SANDBOX` (timing) + `SOURCE-OBSERVED` (guard gap)
- **Where:** `core/search_engine.py:≈473` (`validate_safe_regex_pattern`, slice `01_L1-577`); matcher built in `_compile_matcher` (slice `02_L578-1162`, ≈L725) and run per-line in `search_file`.
- **Root cause:** the validator rejects nested variable quantifiers, quantified backrefs and *overlapping* alternations, but a **disjoint** alternation under an unbounded quantifier followed by a required suffix passes.
- **Repro (executed):** pattern `(a|b)*abb` is accepted by the guard’s rules (disjoint `a|b`, no nested var quant, no backref). `finditer` on `"a"*n`: n=500→5.5 ms, 1000→21.8 ms, 2000→85.6 ms, 4000→339.6 ms ⇒ **O(n²)**. On a 1 MiB line this is effectively a hang; cancellation is only checked *between* lines/boxes, so it cannot interrupt the single `finditer`.
- **Minimal fix:** cap per-line input length fed to user regexes and/or run matching with a cooperative wall-clock budget (or a linear-time engine). Reject unbounded quantifier + mandatory trailing literal when catastrophic-polynomial behavior is possible.

### [P2-3] ATLAS worker `terminate()`/`_kill()` lack the close/proc locks that MeCab has → double `TerminateProcess`/`CloseHandle` race  `SOURCE-OBSERVED`
- **Where:** `core/mtl_plugins/atlas_supervisor.py` `_WorkerHandle.terminate` (slice `01_L1-415`, ≈L395) and `_kill` inside `_spawn_win32_atlas_worker` (slice `02_L416-933`, ≈L600). Contrast the hardened `core/mecab/supervisor.py` `_WorkerHandle.terminate` (slice `02_L578-1040`, ≈L680, uses `_close_lock`) and `_kill` (≈L900, uses `proc_lock`).
- **Root cause:** ATLAS `terminate` does a non-atomic `if self._closed: return; self._closed=True` and `_kill` reads/clears `proc_ref[0]`/`job_ref[0]` with **no lock**. Idle-timer (`_on_idle_timeout`), `shutdown()`, `stop_worker()` and the `translate_span` finally-block can all call `terminate()` on the same handle concurrently.
- **Repro/trigger:** idle timer fires while `translate_span` is evicting the same generation → two `terminate()` pass the `_closed` check → two `_kill()` → `CloseHandle(h_proc)` twice. On Win32 a recycled handle value can be closed a second time (handle-corruption/crash).
- **Minimal fix:** port MeCab’s `_close_lock` (around the `_closed` check/set) and `proc_lock` (around `proc_ref`/`job_ref` swap) into ATLAS.

### [P2-4] ATLAS closes stdout/stderr cross-thread while reader threads are blocked in `readline`  `SOURCE-OBSERVED`
- **Where:** `core/mtl_plugins/atlas_supervisor.py` `_WorkerHandle.terminate` + `_read_stdout_loop`/`_read_stderr_loop` (slice `01_L1-415`, ≈L340-415). MeCab fixed exactly this: each reader owns/closes its own stream in `finally` (slice `02_L578-1040`, ≈L620-680, docstring explicitly calls out “no BufferedReader cross-thread close race”).
- **Trigger:** `terminate()` closes `stdout_file`/`stderr_file` while the daemon reader is inside `readline`/`read` on the same pipe → cross-thread close of a blocked FileIO (undefined/error window on Win32).
- **Minimal fix:** adopt the MeCab pattern — reader thread closes its own stream in `finally`; `terminate()` only kills the process and closes stdin.

### [P2-5] ATLAS request write is an untimed blocking `stdin.write` on a default-size pipe → stall if the child stops draining  `SOURCE-OBSERVED`
- **Where:** `core/mtl_plugins/atlas_supervisor.py` `_send_and_wait` (`worker.stdin_file.write(encoded)`, slice `02_L416-933`, ≈L760) and `_spawn_win32_atlas_worker` `CreatePipe(..., 0)` (default buffer, ≈L450). MeCab uses `PIPE_BUFFER_SIZE = 65536`.
- **Trigger:** a request up to `MAX_REQUEST_BYTES = 65536` is written in one blocking call; if the worker hangs without reading, the write blocks past the deadline (the deadline is only enforced in the read loop) and Tier-1 cancel cannot interrupt it.
- **Minimal fix:** use a 64 KiB pipe buffer (as MeCab does) and a chunked/overlapped or deadline-bounded write.

### [P2-6] Snapshot-based writes leave a freshness-check→`os.replace` TOCTOU window  `SOURCE-OBSERVED`
- **Where:** `core/xunity_sync.py` `batch_sync` Stage 4 (freshness) vs Stage 5 (write from `snap.decoded_text`), slice `02_L376-830`; `core/xuat_cleanup.py` `execute_cleanup` Step 5 + `_atomic_write_verified_bytes` (slice `02_L394-799` / `03_L800-1193`).
- **Root cause:** the live SHA/stat is re-checked, then the file is rewritten from the *scan-time snapshot*; an independent edit between the check and `os.replace` is silently overwritten. `verify_fn` narrows but does not close the gap (no lock, no compare-and-swap).
- **Minimal fix:** hold a per-file advisory lock across check+write, or re-read and 3-way merge immediately before replace.

### [P2-7] Per-source archive normalizes mixed EOLs despite “byte-for-byte newline preservation”  `SOURCE-OBSERVED`
- **Where:** `core/xuat_cleanup.py` `_write_per_source_archive` (slice `02_L394-799`, ≈L394): `block_text = src_nl.join([hdr] + raw_lines) + src_nl`, where `raw_lines` are line bodies **without** their original per-line EOL.
- **Impact:** a source with mixed CRLF/LF/CR is archived with a single dominant EOL; restoring from the archive would not reproduce original bytes.
- **Minimal fix:** archive the original `(line, eol)` pairs verbatim instead of re-joining with `src_nl`.

### [P2-8] Non-Windows config persists DeepL/LLM keys in plaintext while custom HTTP token is dropped  `SOURCE-OBSERVED`
- **Where:** `core/mtl_engine.py` `MTLConfig.to_dict(secure=True)` (slice `01_L1-307`, ≈L200) + `core/security.py` `protect_secret` (returns plaintext off-Windows).
- **Root cause:** `custom_offline_http_token` is fail-closed to `""` off-Windows, but `deepl_api_key`/`llm_api_key` go through `protect_secret`, which returns plaintext off-Windows → inconsistent credential-at-rest protection (Rule 17).
- **Minimal fix:** apply the same fail-closed policy to all three secrets off-Windows (or refuse to persist any secret without DPAPI).

---

## LENS 2 — OPERATIONAL / UX BLOCKER (BLOCK)

### [BLOCK-1] Search cancellation cannot interrupt a single slow/long regex match  `SOURCE-OBSERVED` (+ P2-2 timing)
- **Where:** `core/search_engine.py` `search_file` / `_search_subtitle_document` / `_search_lipsync_document` (slice `02_L578-1162`): `should_cancel()` is polled per box/line/file, never inside `matcher(text)`.
- **Trigger:** one long line + a polynomial pattern (P2-2) ⇒ uninterruptible UI stall; “Cancel” appears dead.
- **Minimal fix:** bound per-line length and add a cooperative time budget inside the match loop.

### [BLOCK-2] `*.localhost` is trusted as loopback, so plaintext `http://evil.localhost` is accepted for credential-bearing LLM / Quick Launch  `SOURCE-OBSERVED`
- **Where:** `core/mtl_engine.py:154` `_validate_llm_endpoint_url` (`normalized_host.endswith(".localhost")`); `core/ai_prompt_presets.py` `validate_quick_launch_url` (`labels[-1] == "localhost"`).
- **Trigger:** a host/DNS/proxy that resolves `attacker.localhost` to a non-loopback IP defeats the “http only on loopback” rule and can receive the API key in cleartext. (The offline `http_transport.py` is stricter — IP-literal only — highlighting the inconsistency.)
- **Minimal fix:** trust only exact `localhost` and numeric loopback literals; drop the `*.localhost` suffix allowance (or resolve and verify the address is loopback).

### [BLOCK-3] Glossary sparse-header guard rejects an empty speaker, blocking restore of empty-speaker boxes  `SOURCE-OBSERVED` (conditional on serializer output)
- **Where:** `core/glossary_v4/desktop.py` `_sparse_blocks` header check `re.fullmatch(r"@@#[1-9][0-9]{0,8}\|.+", line)`; export builds headers via `serialize(...)` in `prepare_story_glossary_export`.
- **Trigger:** if a `print` box with an empty speaker serializes to `@@#N|` (nothing after `|`), `.+` fails ⇒ “Keep each exported @@#N|speaker header exactly as supplied” on restore, so the response can never be applied for that box.
- **Minimal fix:** allow an empty speaker (`.*`) if the exporter can emit it, or guarantee the exporter never emits a bare `@@#N|`. (Confirm against `script_codec.serialize`; flagged as needing confirmation.)

---

## LENS 3 — OVERENGINEERING / BLOAT (OVERENG)

### [OVERENG-1] ~400-line hand-rolled regex AST walker + a second hand-rolled regex scanner for ReDoS  `SOURCE-OBSERVED`
- **Where:** `core/search_engine.py` slice `01_L1-577`: `_merge_ranges`, `_expand_ignorecase_ranges`, `_category_sig`, `_item_sig`, `_is_nullable_seq`, `_seq_first_sig`, `_check_branch_list_overlap`, `_quantifier_is_repeated`, `_check_raw_folded_alternations` (a full manual tokenizer duplicating `re._parser`), and `validate_safe_regex_pattern`.
- **Why it’s bloat:** it reimplements regex parsing twice, is fragile (e.g. the manual `[^]]` char-class handling mis-tracks `cc_just_opened`), and *still* misses polynomial cases (P2-2). High maintenance cost for incomplete coverage.
- **Minimal fix:** replace with a small, robust policy: input-size cap + a wall-clock-bounded match (subprocess/thread) or a maintained linear-time matcher; keep only a trivial length/depth sanity check.

### [OVERENG-2] Near-duplicate Win32 spawn / Job-object / PE-validation boilerplate in two supervisors  `SOURCE-OBSERVED`
- **Where:** `core/mtl_plugins/atlas_supervisor.py` slices `01`/`02` vs `core/mecab/supervisor.py` slices `01`/`02`: identical `_SECURITY_ATTRIBUTES`, `_STARTUPINFOW/EXW`, `_JOBOBJECT_*`, `_load_kernel32`, suspended `CreateProcessW` + `HANDLE_LIST` + `JOB_LIST` + `IsProcessInJob` sequences, and near-identical PE inspectors.
- **Why it’s bloat:** two copies drift — MeCab got the close/proc-lock and 64 KiB-pipe fixes (P2-3/4/5) while ATLAS did not. Duplication is the direct cause of the ATLAS-only races.
- **Minimal fix:** factor the shared Win32 containment/spawn/PE code into one module parameterized by architecture/pipe-size; have both supervisors call it.

### [OVERENG-3] Glossary prompt builder uses a dict-with-tuple-keys as an ordered-set idiom  `SOURCE-OBSERVED` (minor)
- **Where:** `core/glossary_v4/desktop.py` `_prompt`: `hints[key, value] = None` then `for key, value in hints:`.
- **Why it’s bloat:** correct but obscure; a `dict.fromkeys((k,v) …)` or an explicit list+seen-set is clearer and less error-prone.
- **Minimal fix:** use an explicit ordered de-dup structure.

---

## Verified-correct (probed, NOT findings — for balance)
- **PARTIAL vs ERROR classification** (`core/xuat_index.py` slice `02_L530-1058`, `_scan`/`_files`): undecodable file → non-blocking `PARTIAL` (`decode_skipped_files`); read/traversal/`_UnsafePath`-as-error → blocking `ERROR`/`EXCLUDED`. Logic is consistent with the stated contract. `SOURCE-OBSERVED`.
- **Reparse containment** (`core/xuat_index.py:482-529` `_canonical`/`_verify_open`; `core/mecab/supervisor.py` slice `01` path validators; `core/glossary_v4/desktop.py` `load_directory`): rejects `..`, symlinks, junctions, device/UNC, hard links; re-verifies opened handle via `fstat`/`samestat`. Robust. `SOURCE-OBSERVED`.
- **`stat.FILE_ATTRIBUTE_REPARSE_POINT` cross-platform worry is a NON-issue:** `hasattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT")` is `True` on this POSIX CPython 3.10, so the unguarded reference in `_canonical` does not raise. `PROVEN-IN-SANDBOX`.
- **Redirect hardening** (`core/mtl_engine.py:48,51,62,94`): blocks https→http downgrade, validates scheme/host, and strips `authorization`/`proxy-authorization`/`cookie` on cross-origin redirects from both `headers` and `unredirected_hdrs`. Correct. `SOURCE-OBSERVED`.
- **Offline loopback transport** (`core/mtl_plugins/http_transport.py`): IP-literal-only loopback, rejects userinfo/zone-IDs/backslash/control chars, port 0, all redirects, proxies; re-validates `resp.geturl()`; bounded deadlines/byte caps. Strong. `SOURCE-OBSERVED`.
- **`_select_write_newline`** (`core/xunity_sync.py:175`): returns `None` for genuinely mixed EOLs (preserves them); the CR+CRLF special-case only fires for the split-CRLF artifact. Probed behavior matches intent. `PROVEN-IN-SANDBOX`.

## Priority summary
| ID | Lens | Severity | Label |
|----|------|----------|-------|
| P1-1 | BUG | **P1** data corruption | PROVEN |
| P2-1 | BUG | P2 fidelity | PROVEN |
| P2-2 | BUG | P2 ReDoS/perf | PROVEN+SOURCE |
| P2-3 | BUG | P2 handle race | SOURCE |
| P2-4 | BUG | P2 close race | SOURCE |
| P2-5 | BUG | P2 write stall | SOURCE |
| P2-6 | BUG | P2 TOCTOU | SOURCE |
| P2-7 | BUG | P2 archive fidelity | SOURCE |
| P2-8 | BUG | P2 secrets-at-rest | SOURCE |
| BLOCK-1 | UX | BLOCK | SOURCE+PROVEN |
| BLOCK-2 | UX | BLOCK (cred leak) | SOURCE |
| BLOCK-3 | UX | BLOCK (conditional) | SOURCE |
| OVERENG-1/2/3 | BLOAT | OVERENG | SOURCE |

**Top action:** fix P1-1 (escape/unescape inverse) first — it is the only silently-corrupting, sandbox-proven data-loss path. Then port the MeCab supervisor hardening into ATLAS (P2-3/4/5) and add a match-time budget to search (P2-2 / BLOCK-1).