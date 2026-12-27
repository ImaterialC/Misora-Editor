# Segment 5 — Dashboard, Launcher & CLI UX Audit

**Repository:** `ImaterialC/Misora-Editor`  
**Target:** `v1.5.9` — `main@24380f09d8db820cfea581655af3e73e7e49800a`  
**Audit date:** 2026-12-28  
**Scope:** `core/story_dashboard.py` (entire file); `core/story_workflow.py` lines 640–765 and 2550–3076; `story.bat`.  
**Method:** blind, adversarial, read-only review of the supplied repository archive. No repository source files were changed.

## Executive result

No P0/P1 crash, data-corruption, or XSS issue was demonstrated in the scoped code. Dashboard content is rendered as text, its embedded snapshot is escaped before insertion into the JSON script element, and the inline style/script use the same generated CSP nonce. The large dashboard and prompt/filter paths passed the browser checks described below.

The audit did identify **five operational/UX blockers and one P2 dashboard state bug**. The most important are (1) generated worker instructions that conflict over checkpoint ownership, and (2) CLI options that are silently accepted for actions which do not use them. No `OVERENG` finding was substantiated in this scope.

| ID | Lens / severity | Finding | Evidence |
|---|---|---|---|
| S5-01 | `BLOCK` | `AGENTS.md` checkpoint instruction conflicts with required worker/ZIP protocol | `PROVEN-IN-SANDBOX` — `core/story_workflow.py:659–672, 718–731` |
| S5-02 | `BLOCK` | Action-irrelevant CLI flags are silently ignored | `PROVEN-IN-SANDBOX` — `core/story_workflow.py:2933–2946, 3014–3067` |
| S5-03 | `BLOCK` | Settings word-wrap toggle cannot override an explicit CLI setting | `PROVEN-IN-SANDBOX` — `core/story_workflow.py:2636–2657, 2841–2848` |
| S5-04 | `BLOCK` | Invalid top-level launcher command produces no feedback | `PROVEN-IN-SANDBOX` — `core/story_workflow.py:2881–2893, 2895–2917` |
| S5-05 | `P2` | Dashboard marks a batch dispatched before clipboard success | `PROVEN-IN-SANDBOX` — `core/story_dashboard.py:126–142` |
| S5-06 | `BLOCK` (conditional) | Web prompt assumes an ambient `push_files` tool without defining or checking it | `SOURCE-OBSERVED` — `core/story_workflow.py:688–693` |

## Findings

### S5-01 — Generated instructions contradict checkpoint lifecycle

**Classification:** `BLOCK` · **Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/story_workflow.py:659–672` and `core/story_workflow.py:718–731`; supporting implementation: `core/story_worker.py:611`.

`AGENT` explicitly directs the worker to execute `py -3.12 -B worker.py step _out.txt` (line 668). The generated `AGENTS.md` then says: “In worker mode edit only `_out.txt`. Leave packets, worker and checkpoints untouched.” (lines 726–727). That wording does not distinguish manual edits from checkpoint updates performed by the mandated worker command. ZIP-mode `PROMPT.txt` adds a second conflict: `_batch_prompts` requires `results/.ckpt_<id>.json` for isolated worker episodes after `rem=0` (lines 705–709), while generated `AGENTS.md` tells the worker to leave checkpoints untouched.

**Concrete trigger / experiment:** generated an actual one-episode worker job using the repository worker protocol, wrote a valid `_out.txt`, and ran `python worker.py step _out.txt`. The command succeeded and generated/updated `results/.ckpt_1000001.json` with the translated slot and step receipt. Thus the prescribed workflow necessarily changes checkpoint state; this is not merely a hypothetical interpretation.

**Impact:** a worker following the broad “leave checkpoints untouched” instruction literally can avoid the required `step` operation, omit required ZIP output, or report a protocol violation after the worker itself performs the expected checkpoint write.

**Minimal fix:** replace the sentence with a precise ownership rule, e.g. **“Do not manually edit or delete packets, worker files, or checkpoints. `worker.py` owns checkpoint creation and updates; run the prescribed worker commands and include checkpoint files only where this prompt explicitly requires them.”** Keep Web-mode's direct-results instruction separate from local worker mode.

### S5-02 — CLI accepts flags that have no effect for the selected action

**Classification:** `BLOCK` · **Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/story_workflow.py:2933–2946`, `core/story_workflow.py:3014–3067`.

The parser exposes broad options such as `--via` and `--zip` for every action (lines 2933 and 2943). Validation is action-specific for the batch/Web-publish flags (lines 2952–2966), but there is no equivalent allowlist for other options. The action handlers then consume these flags only on selected paths: `--via` is used for `retry-isolated` and `new`/`resume` (lines 3032–3056), while `--zip` is used in `collect`/`apply` (lines 3059–3066). Other actions accept the same flags and ignore them.

**Concrete triggers / experiment:** the instrumented `main(argv)` matrix accepted `status --via web` and `apply --via web` without using a Web dispatch path; `status` proceeds to scan/show (lines 3014–3019), and `apply` proceeds to `lib.apply` or its ZIP-batch branch without consulting `args.via` (lines 3063–3066). Likewise, a ZIP argument supplied to an action that does not consume `args.zip` is silently unused. The calls completed through the harness with the same underlying handler path as when those irrelevant flags were omitted.

**Impact:** an operator can believe an action is being routed through a selected worker or is using a supplied ZIP when the selected action is doing neither. This is especially confusing for destructive or state-changing actions because the command exits through the normal success path.

**Minimal fix:** define an action-to-option allowlist and reject unsupported combinations before configuration or filesystem work. At minimum, reject `--via` where the action does not dispatch to a worker, and reject `--zip` outside `collect`/`apply`. Apply the same policy to `--run`, `--ids`, `--arc`, and other currently broad options where they are not meaningful.

### S5-03 — Settings word-wrap toggle is ineffective under a CLI override

**Classification:** `BLOCK` · **Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/story_workflow.py:2636–2657` and `core/story_workflow.py:2841–2848` (especially line 2846).

The Settings menu always offers a word-wrap action based on the resolved `wrap` value (lines 2636–2640), and selecting it writes the inverse value into saved configuration (lines 2656–2657). However, `_resolve` gives `args.word_wrap` precedence over the saved value whenever the CLI option is present (line 2846).

**Concrete trigger / experiment:** launched with `args.word_wrap == "off"`, entered Settings, selected “Turn word wrap on”, and observed the persisted config become `word_wrap=True`. A subsequent `_resolve` still returned `wrap=False` because the CLI override remained authoritative. The UI therefore continues to offer “Turn word wrap on” and the setting cannot take effect in that session.

**Impact:** Settings presents an apparently successful change that is ineffective, with no notice explaining that the CLI override wins.

**Minimal fix:** when `sources` identifies a CLI override for word wrap, either disable/hide the toggle and show which argument must be changed, or explicitly clear the override through a documented action. Do not silently persist a value the active process cannot use.

### S5-04 — Unknown top-level launcher input silently loops

**Classification:** `BLOCK` · **Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/story_workflow.py:2881–2893` and `core/story_workflow.py:2895–2917`.

At the `Story >` prompt, only `1`, `2`, `3`, and `6` enter the immediate menu branch (lines 2881–2885). The subsequent handler recognizes `0`, `s`, `4`, and `5` (lines 2895–2915). Any other non-empty input falls through both sets of branches without an error or usage message; the loop redraws the screen.

**Concrete trigger / experiment:** entered `???` at `Story >`, followed by `0` to exit. The launcher redrew the menu after `???` without displaying an invalid-command message.

**Impact:** a typo appears to be ignored. This is particularly poor for a menu-driven workflow where the prompt does not show a concise command syntax at the input point.

**Minimal fix:** add a final `else` branch that prints “Invalid command; use 1/2/3/4/5/6/S/0” (or the exact currently supported set) before returning to the prompt. Keep blank input as a harmless no-op only if intentional.

### S5-05 — Clipboard failure still marks the batch “Dispatched”

**Classification:** `P2` · **Evidence:** `PROVEN-IN-SANDBOX`  
**Location:** `core/story_dashboard.py:126–142`; state mutation: lines 117–124.

For primary prompt buttons, `actions()` invokes `mark()` before attempting `navigator.clipboard.writeText(text)` (lines 133–136). If clipboard access rejects, the catch branch only displays a selected textarea fallback (lines 137–142). The dispatched marker has already been persisted/in-memory updated.

**Concrete trigger / experiment:** made `navigator.clipboard.writeText` reject. The dashboard selected the fallback textarea and displayed “Press Ctrl+C to copy the selected text.”, but the batch state had already changed to “✓ Dispatched”. No successful copy or manual Ctrl+C had occurred.

**Impact:** the dashboard can report a batch as dispatched even though the prompt was not copied. The user may move to another batch and overlook the untransferred prompt.

**Minimal fix:** call `mark()` only after `writeText` resolves. In the fallback path, do not mark automatically; either require an explicit “I copied it” action or label the state “Prompt prepared” rather than “Dispatched”.

### S5-06 — Web prompt depends on an unspecified `push_files` capability

**Classification:** `BLOCK` (conditional portability issue) · **Evidence:** `SOURCE-OBSERVED`  
**Location:** `core/story_workflow.py:688–693`.

The generated Web prompt tells the worker to create/reuse a branch, avoid `main`, and “Commit only … in ONE `push_files` call” (lines 689–693). It does not define the `push_files` interface, explain how to discover it, or provide an alternate GitHub UI / Git path when the selected Web worker runtime does not expose a tool with that exact name.

**Concrete trigger:** any Codex/Claude/Gemini Web session that receives this prompt but has no callable `push_files` tool has no executable instruction for the required single push. The repo's own prompt generation does not establish that all named worker environments provide this tool; provider availability was not independently assumed or simulated.

**Impact:** the same generated prompt is not portable across the named worker environments unless the operator separately knows and provisions the expected tool. A worker may stop, improvise multiple commits/pushes, or claim completion without having pushed the requested files.

**Minimal fix:** make the Web prompt capability-aware. State the exact required tool and schema only when that integration is selected; otherwise provide a validated fallback (for example, a clearly specified GitHub UI workflow) or refuse to generate a Web handoff until the capability is confirmed. Retain the strict branch and path allowlist.

## Dashboard / prompt verification

### Browser-rendered scenarios

`story_dashboard.render()` was exercised using the repository implementation and generated HTML for:

- 150 Hybrid batches and 1,000 episodes;
- single-batch Agent, ZIP, and Web snapshots;
- a minimal legacy snapshot without batch data;
- hostile title, reason, path, and prompt values including `</script>`, nested script/image markup with event handlers, quotes, backslashes, and unusual Unicode;
- real prompt strings generated by the workflow prompt helpers for Agent, ZIP, and Web.

**Results:** all rendered inline executable scripts passed `node --check`; the CSP nonce on the inline style and executable script matched the nonce in the CSP rule, and no nonce placeholder remained. No `securitypolicyviolation` or JavaScript runtime error was observed in the browser harness. Hostile values appeared as text; no attacker-supplied image node or script execution was observed. This is supported by `render()` escaping `<`/`>` in the serialized snapshot (`story_dashboard.py:33–36`) and the DOM helper assigning `textContent` (`story_dashboard.py:97–101`).

On the large fixture, all 150 batch cards and 1,000 episode rows rendered. The “Action needed” and “Done” batch filters returned the expected 100/50 fixture counts. Episode status filters and search narrowed the fixture correctly, including a zero-result search and a one-result match. Agent, ZIP, and Web copy buttons each exposed the matching generated prompt text; the single-mode fallback labels matched Agent/ZIP/Web respectively. Hostile text embedded inside prompt `<pre>` elements was checked through `textContent`, including the full payload.

### Browser-environment limitation

The browser sandbox blocked navigation to both `file://` and localhost with `ERR_BLOCKED_BY_ADMINISTRATOR`, so native Chromium `file://` origin behavior could not be exercised directly. Under the allowed `set_content` opaque-origin harness, `localStorage` access raised `SecurityError`; the dashboard caught the read/write failures and continued without a JavaScript error. This verifies the exception fallback, **not** persistent `localStorage` behavior for a real local file opened in a desktop browser.

Clipboard denial was forced by making `navigator.clipboard.writeText` reject. The selected-textarea fallback worked, and this experiment exposed S5-05. Batch-filter and episode-search/filter behavior passed.

## CLI / interactive verification

The `main(argv)` harness exercised the requested action families (`sync`, `new`, `resume`, `apply`, `collect`, `publish-web`, `retry-isolated`, `undo`, `cancel`, `clear`, `status`, `config`) against flag combinations and explicit edge cases for `--via`, `--batch-size`, `--batch-tokens`, `--web-publish`, `--no-web-publish`, `--auto-download`, and `--type all`. The action/flag matrix included 115 invocations/combination cases plus targeted invalid-input and interactive cases.

**Validation that passed:**

- batch size outside `1..500` and token budgets outside `4000..500000` were rejected;
- simultaneous batch-size and batch-token overrides were rejected;
- Web-publish flags were constrained to dispatch actions, and mutually incompatible publish settings were rejected;
- `publish-web` without `--run` was rejected;
- `--type all`, sync-only options, and `--auto-download` action restrictions were checked at the parser/validation boundary;
- blank worker selection cancels; invalid worker/token answers raise a visible validation error; blank start query exits without creating a run;
- stale/unavailable Master DB produced the actionable message directing the user to Settings / Paths;
- an empty but configured CDN directory reached the launcher/menu and did not trap the user in configuration;
- a dirty Web exchange checkout was rejected with a message identifying uncommitted changes;
- Ctrl+C/EOF propagated from `_launcher` as expected and the module entrypoint converts either to exit code 1 (lines 3070–3074).

**Issues exposed:** S5-02, S5-03, and S5-04 above. No interactive dead-end or uncaught crash was observed in the exercised invalid/blank/stale/dirty states. The `--auto-download` path passed its argument gate but its deeper dynamic path was not treated as a complete success because the isolated fake Library did not implement all runtime state attributes; no conclusion about the actual download lifecycle is claimed from that stubbed case.

## `story.bat`

Static inspection only: the wrapper sets UTF-8 console/environment settings, changes to its own directory, invokes `py -3.12 -B -m core.story_workflow %*`, preserves the exit code across `popd`, and pauses only for a no-argument interactive launch that exits non-zero. No source-level defect was identified. It could not be executed as a Windows batch file in the Linux sandbox.

## Environment and confidence limits

- Python syntax compilation of the scoped Python modules succeeded under the available Python `3.13.5` runtime. The exact target interpreter (`py -3.12`) was not installed in the sandbox, so Python 3.12 execution compatibility was not directly exercised.
- The browser tests used a real headless Chromium engine, but with `set_content` because sandbox policy blocked `file://` navigation.
- `story.bat` received static review only; Windows batch execution was unavailable.
- CLI side effects were isolated with a deterministic harness around the real `main(argv)` and prompt/launcher functions. This is suitable for argument routing and UI control-flow checks, not a substitute for an end-to-end Windows installation or live Kyouka/CDN/Web integration.

## Final assessment

**Do not treat the Segment 5 surface as clean for release sign-off until S5-01 through S5-04 are corrected.** S5-05 should also be fixed because it can create a false operational record of dispatch. S5-06 should be resolved by making the Web worker's required integration explicit and verifiable. The dashboard's XSS defense, CSP nonce wiring, large-list rendering, filters, and Agent/ZIP/Web prompt mapping otherwise passed the focused checks. No `OVERENG` finding was supported by the reviewed scope.
