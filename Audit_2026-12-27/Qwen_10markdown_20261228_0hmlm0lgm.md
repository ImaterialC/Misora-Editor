Direct network access from the sandbox is blocked; I'll fetch the pinned raw files via the web extractor and then load them into the sandbox verbatim.
```markdown
# Segment 5 — Blind Adversarial Audit: `ImaterialC/Misora-Editor` @ v1.5.9
**Scope:** `main@24380f09` / `ai-slices@3af4fae6afbffd86d6be7cc1605fe9594890e502`
**Files audited (pinned raw only):** `core/story_dashboard.py`, `story.bat`,
`ai-code-slices/core__story_workflow/02_L422-867.py.txt`, `…/07_L2633-3076.py.txt`

## 0. Method & integrity of evidence
- The sandbox has **no outbound network** and **no JS engine** (node/deno/bun/quickjs/js2py all absent). Raw files were retrieved via the GitHub contents API (base64) and **reconstructed byte-exact**, then verified against the Git blob SHA-1 (`sha1("blob "+len+"\0"+data)`):
  | file | bytes | lines | blob sha1 (verified ✓) |
  |---|---|---|---|
  | `core/story_dashboard.py` | 12185 | 249 | `ca739f084be64f1db823fb9e8e871e5caac82766` |
  | `story.bat` | 214 | 10 | `c396427abd06435505bd529b44bed2653fc88c20` |
  | slice 02 = `core/story_workflow.py` L422–867 | 19168 | 446 | `1b19f7cbbd143e6dc42db3a6fe6743f2b13d0342` |
  | slice 07 = `core/story_workflow.py` L2633–3076 | 21811 | 444 | `55013ad53a8c15fc250e01a00dd21aa5d67cbf89` |
- Slice line *i* maps to `core/story_workflow.py` line **421+i** (slice 02) / **2632+i** (slice 07). All workflow citations below use the real file line numbers.
- **PROVEN-IN-SANDBOX** = the artifact's own Python was executed (render, prompt builders, CLI functions via stubbed harness) or a byte fact was checked. **SOURCE-OBSERVED** = static trace / call-site fact, or JS/browser behavior that cannot be executed here (JS logic was additionally checked with a faithful Python port, noted per finding).
- External symbols not in the slices (`Library`, `worker`, `validate_batch_tokens`, `choose`, record schemas, etc.) were stubbed to their documented contracts; findings that depend on out-of-slice behavior are flagged **[reachability caveat]**.

**Verified-PASS (no finding):** JSON `<`/`>` escaping + `ensure_ascii` blocks all `</script>`/quote/U+2028 breakouts (round-trip equal, 0 raw `<`/`>` in data block); nonce substitution order is injection-safe (`@NONCE@`/`@SNAPSHOT@` payloads survive as data); CSP nonce consistent ×4; **no** `innerHTML`/`eval`/`document.write`/external URLs; `localStorage` get/set both wrapped in `try/catch` (graceful session-only degradation); episode status+search filter logic correct; batch-filter truth table correct; 150-batch/1000-ep render = **6.4 ms / 846 KiB**; `_validate_dispatch` matrix correct; oversized-arc partitioning correct; `story.bat` captures `%errorlevel%` immediately and propagates via `exit /b`.

---

## Lens 1 — BUG / DATA CORRUPTION / CRASH (P0/P1/P2)

### F1 · P2 · PROVEN-IN-SANDBOX — `_undo_latest` hard-indexes `record["bindings"]`; one bad record kills Undo for ALL runs
`core/story_workflow.py:2745` (slice 07 L113).
```python
for sid in record["bindings"]:
```
**Repro (executed):** `lib.runs = {"R1": {}}` → `env["_undo_latest"](lib)` raises `KeyError: 'bindings'`. In the launcher this is swallowed by `_ERRORS` (L2888) and printed as `Story: 'bindings'`, aborting Option 3 before any run is undone.
**Trigger:** any run record lacking `bindings` (e.g. a queued run created but never dispatched, or a pre-v4 record). **[reachability caveat: record schema is outside the slices; the unguarded index is a source fact.]** Escalates to **P1** if such records are reachable, because it blocks reverting installed game files.
**Minimal fix:** `for sid in record.get("bindings", {}):` (and similarly guard `_show_runs` `record["active"]`/`record["run"]` at L2778–2779).

### F2 · P2 · PROVEN-IN-SANDBOX — one foreign/corrupt receipt ID aborts Undo globally
`core/story_workflow.py:2746–2747` (slice 07 L114–115).
```python
if not re.fullmatch(lib.family.pattern, sid):
    raise ValueError("invalid receipt ID")
```
**Repro (executed):** ADV family, `lib.runs={"R1":{"bindings":{"movie_123456789":{}}}}` → `ValueError: invalid receipt ID`; no run is undone.
**Trigger:** a single mis-family/corrupt binding anywhere in `lib.runs` poisons the whole "Undo Last Apply" path.
**Minimal fix:** `continue` (optionally `print("skip invalid receipt", sid)`) instead of `raise`, so healthy runs remain undoable.

### F3 · P2 · PROVEN-IN-SANDBOX (logic port) + SOURCE-OBSERVED (DOM) — batch "Done" state is type/shape-fragile
`core/story_dashboard.py:189` & `:198`.
```js
const totals=b.counts||perBatch.get(b.id)||{}, ...
return {card,done:totals.Installed===b.count};
```
**Repro (faithful JS-semantics port executed):**
- `b={}` → `undefined===undefined` → **done=true** (a malformed/count-less card is wrongly classed "Done" and hidden by "Action needed").
- `b={id:"b",count:2,counts:{}}` with `perBatch[b]={Installed:2}` → `{}` is **truthy in JS**, so the `perBatch` fallback is blocked → `undefined===2` → **done=false** even though every episode is Installed.
- `counts:{Installed:"2"}` vs `count:2` → strict `===` type mismatch → **never Done**.
**Trigger:** any snapshot where `counts` is empty/partial/stringly-typed or `count` is absent. **[reachability caveat: backend normally emits integer counts; latent until a malformed/minimal snapshot.]**
**Minimal fix:** `done: Number(b.count)>0 && Number(totals.Installed)===Number(b.count)` and fall back to `perBatch` when `counts` lacks `Installed` (`b.counts && b.counts.Installed!=null ? b.counts : perBatch.get(b.id)||{}`).

### F4 · P2 · PROVEN-IN-SANDBOX — clipboard failure still marks batch "Dispatched" (persisted false state)
`core/story_dashboard.py:134–141`.
```js
if(group===controls && mark)mark();      // runs BEFORE the await
feedback.replaceChildren();
try{await navigator.clipboard.writeText(text); ...}
catch{ ...fallback textarea... }
```
**Repro (executed control-flow port):** with `writeText` rejecting, event order is `mark()` → fallback; `sent` already contains `b01` and `localStorage.setItem` (L120) persists it. The toggle reads "✓ Dispatched" although nothing was copied.
**Trigger:** clipboard permission denied / non-secure context / headless browser — common on `file://`.
**Minimal fix:** call `mark()` only in the success branch (and, if desired, after the fallback selection is confirmed), not before the `await`.

### F5 · P2 · PROVEN-IN-SANDBOX (logic) + SOURCE-OBSERVED (browser) — `sentKey` collides across run-less snapshots
`core/story_dashboard.py:103`.
```js
const sentKey="misora_sent_"+data.run;
```
**Repro (port):** `data.run` undefined → key `"misora_sent_undefined"`. Two different jobs rendered without `run` share one localStorage key → "Dispatched" marks bleed between jobs.
**Trigger:** minimal/legacy snapshots lacking `run` (the page otherwise renders fine). **[reachability caveat.]**
**Minimal fix:** `const sentKey = data.run ? "misora_sent_"+data.run : null;` and skip persistence/toggle when null.

### F6 · P2 · PROVEN-IN-SANDBOX (encoding fact) + SOURCE-OBSERVED (clip.exe) — clipboard bytes are UTF-16-LE **without BOM**
`core/story_dashboard.py:14`.
```python
subprocess.run([... "clip.exe"], input=text.encode("utf-16-le"), ...)
```
**Repro (executed, `os.name` simulated `nt`, `subprocess.run` captured):** first bytes `e5 65 2c 67 …` (日…), **no `FF FE` BOM**.
**Risk:** `clip.exe` decides Unicode via BOM/`IsTextUnicode` heuristics; BOM-less UTF-16 of CJK-heavy text can be mis-decoded as ANSI → mojibake pasted into the agent prompt. (clip.exe outcome not executable here.)
**Minimal fix:** `text.encode("utf-16")` (emits BOM) — the canonical safe recipe.

### F7 · P2 · PROVEN-IN-SANDBOX — `render` crashes on NaN/Inf (fail-closed, but unhandled)
`core/story_dashboard.py:34`.
```python
data = json.dumps(snapshot, ensure_ascii=True, allow_nan=False)
```
**Repro (executed):** `render({"x": float("nan")})` → `ValueError: Out of range float values are not JSON compliant`.
**Trigger:** any snapshot carrying a non-finite float (e.g. a computed `est_tokens`). **[reachability caveat: snapshot builder is outside the slices; this is fail-closed by design, but the exception is not caught at the call site shown.]**
**Minimal fix:** sanitize floats upstream (or `try/except ValueError` around `render` with a logged fallback) so one bad metric cannot blank the dashboard.

---

## Lens 2 — OPERATIONAL / UX BLOCKER (BLOCK)

### B1 · BLOCK · PROVEN-IN-SANDBOX — prompt/AGENTS.md contradictions across Agent/Hybrid/ZIP/Web
All confirmed by executing `_batch_prompts` + `render_agents_md` for every `via`:
1. **Web AGENTS.md vs Web PROMPT (strongest).** `render_agents_md(..., via="web")` (`core/story_workflow.py:718–731`) emits the full local-worker loop — "Run py -3.12 -B worker.py batch once" (L659), "In worker mode edit only _out.txt" (L726) — with **no** Web note (`web_note` is added only for `via=="hybrid"`, L720) and **no** "With Python…/otherwise direct" line (L730). Meanwhile `_web_prompt` (L688–693) orders "Write one UTF-8 results/<id>.txt per episode" + "Commit only … in ONE push_files call". A Web agent reading repo `AGENTS.md` is told to do the opposite of `PROMPT.txt`. **[reachability caveat: whether AGENTS.md(via=web) is shipped to the exchange repo is outside the slices; the function output contradiction is proven.]**
   **Fix:** `if via in ("hybrid","web"):` add `web_note`; for `via=="web"` suppress the local `AGENT` loop (or append the direct-results protocol).
2. **"No scripts/automation" vs mandatory worker.** PROMPT "No … code, scripts, helpers, automation …" (L657) and AGENTS.md "No scripts, helpers…" (L725) coexist with AGENT "Run py -3.12 -B worker.py…" (L659) in **every** mode. A literal agent may refuse to run the provided worker.
   **Fix:** reword to "No *new* scripts/helpers; running the provided `worker.py` is required."
3. **"Work silently" vs "Report final counts".** AGENTS.md L724 vs AGENT L670 ("Report final counts and unresolved IDs/reasons").
   **Fix:** scope silence to in-job chatter; explicitly permit the final report.
4. **ZIP "only results/<id>.json or .txt" vs ".ckpt".** `_batch_prompts` zip text L708 ("containing only results/<id>.json or results/<id>.txt") contradicts L709 ("include results/.ckpt_<id>.json instead").
   **Fix:** "containing only the `results/` files described below".
5. **240-char hold cap asymmetry.** DIRECT L682 states "(240 printable characters maximum)"; AGENT (L659–671) omits it. If the worker enforces 240 for both, Agent holds can be rejected without forewarning.
   **Fix:** state the cap in AGENT too.

### B2 · BLOCK · PROVEN-IN-SANDBOX — raw `int()` errors + lost edits in interactive dispatch/settings
`core/story_workflow.py:2703, 2706` (`_choose_dispatch`) and `:2653` (`_settings`).
**Repro (executed):** `_choose_dispatch` inputs `"#abc"`, `"#"`, `"abc"` → `ValueError: invalid literal for int() with base 10: …` surfaced verbatim as `Story: …`. `_settings` tokens `["50000","abc",""]` → raises on key 2 and **`save_workflow_config` is never called** — the valid `50000` edit is discarded. In `_start`, the same abort happens *after* `lib.inspect(ids)`, losing the selection.
**Fix:** wrap `int()` in `try/except ValueError` with a friendly "enter a number 4000–500000 or #N" message; in `_settings`, validate/save per key (or collect errors) so earlier valid edits persist.

### B3 · BLOCK · PROVEN-IN-SANDBOX — `_menu` silently ignores unknown post-handoff input
`core/story_workflow.py:2817–2826`.
**Repro (executed):** action `"zzz"` → only `handoff` ran, then return (no message); action `"w"` when `can_publish` is False → same silent no-op.
**Fix:** add a final `else: print("Unknown option.")` (and reject `w` explicitly when publishing is unavailable).

### B4 · BLOCK · PROVEN-IN-SANDBOX — `resume --batch-size` without `--via` gives a misleading "--via agent" error
`core/story_workflow.py:2955` (gate) fires before the resume shortcut at `3051–3055`.
**Repro (executed):** `main(["resume","--run","R","--batch-size","20"])` on a ZIP run → `ValueError: --batch-size and --batch-tokens cannot be used with --via agent` (user never passed `--via`).
**Fix:** when `action=="resume"` and `--via` is absent, infer `via` from the run record before validating, or reword the error to "pass --via zip/hybrid/web to override batching on resume".

### B5 · BLOCK · PROVEN-IN-SANDBOX — CLI `undo` without `--run` errors instead of undoing latest
`core/story_workflow.py:3047–3048`.
**Repro (executed):** `main(["undo"])` → `ValueError: select an existing --run`. Launcher Option 3 (`_undo_latest`) undoes the latest, but the CLI path requires `--run`; the dashboard hint ("Option 3 in story.bat can undo") only works interactively.
**Fix:** route bare `undo` to `_undo_latest(lib)` (mirroring Option 3), or document `--run` as mandatory in the error.

### B6 · BLOCK · PROVEN-IN-SANDBOX — `story.bat --version` is an argparse error, not a version print
`core/story_workflow.py:2925` (`--version` takes a value) + gate `2959–2960`.
**Repro (executed):** `main(["--version"])` → argparse `error: argument --version: expected one argument` (SystemExit 2). With a value but no `sync`, it raises "--check-only, --version … require sync".
**Fix:** add a separate `--app-version`/`-V` store_true, or special-case bare `--version` to print the CLI version.

### B7 · BLOCK · SOURCE-OBSERVED — `new --run` is silently ignored
`core/story_workflow.py:3044` (`run = lib.create(ids, …)` overwrites `args.run`; the family/record block at `3019` is skipped for `new`).
**Trigger:** `story.bat new --run 20261228-… --ids …` — the supplied run ID has no effect.
**Fix:** reject `--run` with `new` (`raise ValueError("--run is not valid with new")`) or honor it.

### B8 · BLOCK · SOURCE-OBSERVED — `--no-open` not forwarded on the launcher sync-retry path
`core/story_workflow.py:2874` vs `:2900`.
```python
lib = Library(paths, wrap, family, launch=not args.no_open)   # main path (2874)
...
lib = lib or Library(paths, wrap, family)                     # error-retry "S" path (2900) — no launch=
```
**Trigger:** after any launcher error, choosing `S` (Sync) constructs `Library` without `launch=not args.no_open`; if `Library` defaults to launching, the browser/clipboard opens despite `--no-open`. (Call-site asymmetry is a source fact; `Library` default is outside the slices.)
**Fix:** `Library(paths, wrap, family, launch=not args.no_open)` at L2900.

### B9 · BLOCK · PROVEN-IN-SANDBOX — Hybrid silently skips Web publish when `web_repo_dir` unset
`core/story_workflow.py:2707`.
**Repro (executed):** `_choose_dispatch` with `via="hybrid"`, `paths.web_repo_dir=None` → returns `{"via":"hybrid"}` with **no** Web question and no notice; user expecting Web publication gets none.
**Fix:** when hybrid and `web_repo_dir` is unset, print "Web checkout not configured — batches will not be published (set it in 5. Settings)."

### B10 · BLOCK · PROVEN-IN-SANDBOX — inconsistent confirmation vocabulary ("y" only vs y/yes)
`core/story_workflow.py:2684` (`_collect_now`) and `:2734` (`_start` >12) accept only `"y"`; the hybrid Web prompt (`2709–2711`) accepts `y/yes/n/no`.
**Repro (executed):** `_collect_now` confirm `"yes"` → returns without collecting; `"y"` → collects. `_start` >12 `"yes"` → no send; `"y"` → send.
**Fix:** normalize all confirms to `in ("y","yes")`.

### B11 · BLOCK · SOURCE-OBSERVED — `story.bat` minor operational nits
`story.bat:3,5,8` (verified LF-only bytes, 10 lines).
- **L3** `chcp 65001` changes the *console* code page persistently; `setlocal` does not restore it after exit (caller console stays 65001).
- **L8** pause fires only when `%~1` is empty **and** result≠0; a failing invocation **with arguments** (e.g. a shortcut passing args) closes the window instantly, hiding the error.
- **L5** `pushd "%~dp0" || exit /b 1` exits silently with no diagnostic on failure.
- File is **LF-only** (no CRLF); fine for this label-free script, but CRLF is the safe convention for `.bat`.
**Fix (optional):** echo a message before `exit /b 1`; consider `if not "%result%"=="0" pause` guarded by an explicit `--no-pause` for scripted use; save/restore the prior code page.

---

## Lens 3 — OVERENGINEERING / BLOAT (OVERENG)

### O1 · OVERENG · PROVEN-IN-SANDBOX (call form) + SOURCE-OBSERVED — dead legacy positional-bool shim
`core/story_workflow.py:804–808` (`_dispatch_options`).
```python
# Only the old three-positional-argument form used a boolean in slot three.
if len(args) == 1 and type(args[0]) is bool and not kwargs:
    kwargs["web_publish"], args = args[0], ()
```
The only in-slice caller, `main`, always passes `**dispatch` kwargs (L2955); the positional-bool branch is unreachable back-compat for an internal CLI.
**Fix:** delete the shim; call `_validate_dispatch(via, batch_size, **kwargs)` directly.

### O2 · OVERENG · SOURCE-OBSERVED — `_launcher` two-phase command dispatch is needlessly convoluted
`core/story_workflow.py:2851–2918`: a `for…else` + `guided` flag + `break`/`continue` + **two** `try/except _ERRORS` blocks with overlapping command sets (`1/2/3/6` handled in phase 1; `0/s/4/5` in phase 2). The silent fall-throughs (B3) and the `--no-open` asymmetry (B8) are symptoms of this split.
**Fix:** one loop — resolve → build lib → single `input` → one dispatch table `{1,2,3,6,0,s,4,5}` → one uniform error handler.

### O3 · OVERENG · SOURCE-OBSERVED — four overlapping policy texts restate rules inconsistently
`PROMPT` (L649), `AGENT` (L659), `DIRECT` (L673), `render_agents_md` (L718) each re-declare prohibitions ("no scripts/notes/previews/pauses", "silently", "edit only _out.txt") with mode-specific deltas added ad hoc — the direct cause of B1.
**Fix:** single source-of-truth policy block + small per-mode appendices, instead of four near-duplicate texts.

### O4 · OVERENG · SOURCE-OBSERVED (minor) — obscure magic-number token estimate
`core/story_workflow.py:774`: `max(500, 300 + (quarters*11 + 19)//20 + len(worker.encode(context))//3)` encodes "ceil(quarters/4 × 2.2)" via integer tricks. Comment helps, but the constants are opaque.
**Fix:** name the constants (e.g. `SRC_TOKEN_MULTIPLIER_NUM/DEN`) or use `math.ceil(quarters/4*2.2)`; keep integer math only if profiling justifies it.

---

## Severity summary
- **P0/P1:** none proven. F1/F2 are **P2 (conditional P1)** — they can block all Undo, but only if a `bindings`-less / foreign-ID record is reachable (schema outside slices).
- **P2:** F1–F7 (crash/corruption-adjacent, mostly conditional or degraded-state).
- **BLOCK:** B1 (agent-facing prompt contradictions — highest operational impact), B2–B11.
- **OVERENG:** O1–O4.
- **Hardening passes:** XSS/CSP/nonce/JSON escaping, DOM-sink absence, localStorage graceful degradation, filter logic, large-snapshot performance, dispatch validation, partitioning, and `story.bat` errorlevel propagation all verified clean.
```