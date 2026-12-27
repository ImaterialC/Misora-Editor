# Segment 10 — Blind Adversarial Audit Report

**Repository:** `ImaterialC/Misora-Editor`  
**Audited baseline:** `v1.5.9` — `main@24380f09d8db820cfea581655af3e73e7e49800a`  
**Scope:** Desktop UI mixins/dialogs/layout/helpers plus repository CI, test registration, launchers, boot/logging/font/Win32 support, and governance docs.  
**Audit date:** 2026-12-28 (Asia/Jakarta)  
**Auditor:** Independent static and sandbox review

## Executive summary

| Lens | Result | Count |
|---|---|---:|
| BUG / DATA CORRUPTION / CRASH | Three P2 findings; no P0/P1 | 3 P2 |
| OPERATIONAL / UX BLOCKER | No confirmed blocker in reviewed scope | 0 BLOCK |
| OVERENGINEERING / BLOAT | No actionable finding; apparent legacy seams and governance controls are intentional/documented | 0 OVERENG |

The three actionable findings are:

1. `core/logger.py` reports a successful log-file clear even when its flush barrier times out; a pre-clear queued entry can be written after truncation.
2. Several ordinary text foreground/background pairs in the default light theme are below WCAG AA's 4.5:1 threshold (ratios 4.00:1 and 4.21:1).
3. Three additional pure-headless test modules (39 tests in this sandbox run, 4 optional skips) are absent from the explicit 43-suite hosted headless CI list.

No source files in the supplied archive were modified during this audit.

---

## Finding S10-01 — P2: log clear can return success before the writer drains

**Classification:** `BUG / UX DATA INTEGRITY — P2`  
**Evidence:** `PROVEN-IN-SANDBOX` + `SOURCE-OBSERVED`

### Location

- `core/logger.py:109-121` — `flush()` waits only up to its timeout, then returns normally without reporting whether the queue drained.
- `core/logger.py:274-278` — the worker appends queued entries to the log file.
- `core/logger.py:333-339` — `clear_log_file()` calls `flush()` and truncates the file regardless of whether the queue remains non-empty.
- `misora.py:3639-3642` — the UI uses the returned boolean to announce a successful clear.
- `tests/test_p3_s12_lifecycle_security.py:104-145` — existing test covers a short writer delay (80 ms), not a delay beyond the one-second flush timeout.

### Trigger and impact

When a file write is blocked for longer than `flush(timeout=1.0)`, `flush()` reaches its deadline and exits normally. `clear_log_file()` then truncates the existing log and returns `True`. Once the writer resumes, an entry queued before the clear is appended to the newly emptied file. The UI has already reported success, but the file is not actually clear and contains a stale pre-clear record.

This affects diagnostic-log clearing only; no story/source document content is modified.

### Sandbox reproduction

A temporary log file was seeded, a queue entry was enqueued, and the writer was held behind a controlled event for longer than one second. The observed result was:

```text
clear_returned: True
elapsed_s: 1.001
immediate_contents_repr: ''
final_contents: '[...] [INFO] [File I/O] QUEUED-BEFORE-CLEAR'
stale_pre_clear_entry_reappeared: True
```

The reproduction is deterministic under the controlled writer barrier. The existing 80 ms test passes because it never exercises the timeout branch.

### Minimal fix

Make `flush()` return a completion boolean (or an equivalent explicit timeout status). `clear_log_file()` must abort and return `False` when the queue has not drained; the UI must not show success in that case. A stronger alternative is a serialized clear/barrier command handled by the same writer thread, so all earlier writes are ordered before the truncation. Add a regression test with a pre-enqueued record and a writer blocked beyond the flush deadline.

---

## Finding S10-02 — P2: ordinary accent text fails WCAG AA contrast in the light theme

**Classification:** `BUG / ACCESSIBILITY — P2`  
**Evidence:** contrast ratios `PROVEN-IN-SANDBOX`; rendered color assignments and surfaces `SOURCE-OBSERVED`

### Location and concrete combinations

- `assets/icon.py:18-29` — default `Misora Purple & White` theme tokens; notably `bg_panel=#ffffff`, `bg_editor=#faf8fe`, and `accent_blue=#536dfe`.
- `ui/mixins/chrome.py:513-516` — the visible `Replace:` label uses `accent_blue` as text foreground on `bg_panel`.
- `ui/mixins/side_drawer.py:243-248,262-266` — the glossary text widget uses `bg_editor`; its `gl_syntax` tag uses `accent_blue` as foreground.
- `ui/mixins/side_drawer.py:398-409` — non-selected glossary syntax lines are inserted with `gl_syntax` and without the selected-row tag.
- `ui/mixins/panels.py:144-150,172-176` and `ui/mixins/search_replace.py:696-700` — search-result box badges use `accent_blue` on the `bg_editor` text surface.

### Reproduction / impact

The audited theme's `accent_blue` (`#536dfe`) produces:

| Foreground | Background | Contrast | AA normal-text target |
|---|---|---:|---:|
| `#536dfe` | `#faf8fe` (`bg_editor`) | **4.00:1** | 4.5:1 |
| `#536dfe` | `#ffffff` (`bg_panel`) | **4.21:1** | 4.5:1 |

Concrete user-visible triggers include opening the Search UI and revealing its Replace row (the `Replace:` label), viewing non-selected glossary syntax examples, and viewing search results containing the box-badge text. These are ordinary-sized text roles, not decorative borders or icons.

The glossary's selected-row tag is handled separately during live theme refresh (`misora.py:2870-2876` sets a selected foreground); the finding does **not** rely on claiming the selected syntax row has the low-contrast pair. The non-selected glossary syntax and the other direct text roles are sufficient examples.

Other theme pairs and generated palettes were checked. Some dynamic palettes (including Search hit and PA-01 box-cluster palettes) and the continuation-warning dialog's computed foreground/background combinations meet the 4.5:1 threshold. This finding is limited to the direct accent-text assignments identified above; it is not a claim that every theme role or dialog is inaccessible.

### Minimal fix

For text-bearing roles, derive a contrast-safe foreground against the exact surface (for example, with the existing WCAG helpers in `ui/theme_utils.py`) while retaining the accent token for decorative accents, borders, or controls. Apply the same resolution during initial construction and live theme refresh. Add preset-theme assertions for the concrete rendered foreground/background pairs, rather than testing token colors in isolation.

---

## Finding S10-03 — P2: three pure-headless test modules are not in the hosted headless gate

**Classification:** `TEST COVERAGE / CI GOVERNANCE — P2`  
**Evidence:** suite-list comparison `SOURCE-OBSERVED`; test execution `PROVEN-IN-SANDBOX`

### Location

- `.github/workflows/ci-headless.yml:115-165` — Step D explicitly runs 43 unique unittest modules.
- `tests/test_sub02_subtitle_workspace_ui.py:1-11` — pure subtitle workspace/session and host-routing tests using a fake host; no live Tk root is required.
- `tests/test_lipsync_others_io.py:1-4` — explicitly documents headless tests with zero Tk and no committed machine paths.
- `tests/test_lipsync_editor_integration.py:1-4` — explicitly documents headless integration contracts for the desktop editor adapter.
- `docs/project/TEST_DEBT.md:49-51` — documents that the hosted gate is intentionally limited to pure-headless tests and excludes live Tk/DPI, licensed ATLAS, local MeCab/dictionaries, live game-client checks, and proprietary bundle fixtures.

### Trigger and impact

A regression in subtitle workspace routing or the LipSyncOthers IO/editor-adapter contracts can pass the hosted 43-suite gate because these test modules are not listed in Step D. The audit found 129 `tests/test_*.py` modules total and 86 not listed in Step D; the 86 are **not** all defects. Many are deliberately excluded due to real Tk/display, local fixtures, licensed/native dependencies, or manual-QA requirements. The actionable subset is the three headless modules above.

### Sandbox execution

Executed the three candidate modules together under Python 3.13.5:

```text
39 tests in 1.810s — OK (skipped=4)
SUMMARY tests=39 failures=0 errors=0 skipped=4
```

The four skips are optional/environment-dependent checks. The test run is useful evidence that these modules run headlessly in this sandbox, but it is not an exact reproduction of hosted Python 3.12 on Windows and Ubuntu.

### Minimal fix

Consider adding these three module names to Step D, preserving their optional skip behavior where external assets or environment variables are absent. Before merge, run the candidate suites under the workflow's Python 3.12 matrix on both Ubuntu and Windows and confirm they remain display-independent. Keep the other intentionally environment-bound suites in manual QA or separate native/display jobs; do not bulk-register all 86 currently unlisted tests.

---

## Required experiment results

### 1. AST and UI lifecycle hygiene

The AST/static pass covered all `ui/**/*.py` files in the archive:

```text
ui_files=34
parsed=34
parse_errors=0
runtime_import_misora=[]
tk_var_constructors=138
missing_explicit_master=[]
after_calls=35
after_cancel_calls=36
async_constructs=0
```

- No runtime module-scope `import misora` was found. The `TYPE_CHECKING`-guarded import in `ui/dialogs/mtl.py:41-42` is not a runtime import and was not counted as a violation.
- All 138 Tk variable constructors had an explicit master, either positionally or by keyword.
- No unpaired modal `grab_set()` / `safe_grab_release()` path was confirmed in the reviewed dialogs and modal owners.
- Timer teardown was reviewed at the owner/callback level rather than inferred from the aggregate `after()`/`after_cancel()` counts. Representative cleanup includes `ui/ai_prompt_panel.py:1040-1045`, `ui/ruby_view.py:482-491`, `ui/subtitle_editor.py:229-232`, `ui/mixins/mtl_drawer.py:1038-1044,1267-1268`, `ui/mixins/search_replace.py:636-660`, and `ui/xuat_cache.py:658-676`. Root shutdown also sweeps scheduled Tk jobs in `misora.py:1540-1572`.
- No actionable dead or duplicated UI helper was established. `ui/legacy_seam.py` is an intentional compatibility bridge; the setup-wizard core/UI split is a normal logic/presentation separation.

### 2. Contrast and layout math

- WCAG relative-luminance and contrast calculations were exercised across the built-in themes. The actionable low-contrast text pairs are isolated in Finding S10-02.
- The generated Search hit palette (`ui/theme_utils.py:78-87`), All Script header palette (`ui/mixins/all_script_view.py:1056-1063`), PA-01 box-cluster palette (`ui/pa01_layout.py:755-781`), and continuation-warning dialog palette (`ui/dialogs/continuation_warning.py:24-96`) were checked on their actual foreground/background role pairs; no below-4.5 combination was found in those calculations.
- `ui/pa01_layout.py:1101-1147` was exercised with empty/`None` input, long text, multiline text, and zero reference width. It returned bounded results without exceptions; zero reference width is clamped to a small positive width.
- `ui/ruby_layout.py:60-189` was exercised with empty, multiline, Japanese, ASCII, long-token, narrow/normal-width, and non-finite numeric inputs. No exception or actionable geometry failure was reproduced. Out-of-bounds hit-test behavior matched the helper's nearest-token behavior.

### 3. Repo, CI, launchers, and governance

- Step D contains 43 unique module references; all 43 corresponding test files exist.
- The repository has 129 `tests/test_*.py` files. Only the three modules in Finding S10-03 were identified as additional pure-headless candidates; numerous other omitted suites are intentionally environment-bound per `TEST_DEBT.md` and `MANUAL_QA.md`.
- The 85 source fingerprints listed in `docs/architecture/MISORA_SYMBOL_INDEX.md` matched the 85 indexed source files in the ZIP. No missing, unexpected, or mismatched fingerprint was found. The official `tools/generate_symbol_index.py --check` command could not complete because the supplied ZIP has no `.git` directory and the script requires `git status` to validate source cleanliness (`tools/generate_symbol_index.py:158-160`). This is an archive limitation, not evidence of an out-of-date index.
- `AGENTS.md` and `PROJECT_STATE.md` are below their configured size limits. `PROJECT_STATE.md` records an earlier verification snapshot; it should not be interpreted as a fresh v1.5.9 full-suite, Windows-DPI, or native-integration sign-off.
- Static review of `misora.bat`, `misora_console.bat`, and `story.bat` found versioned Python launch paths with Python 3.12 preferred, consistent with `docs/decisions/DEC-05` and `docs/specs/TECHNICAL_SPEC.md`. No reliance on an unqualified machine-default Python command was established in the normal launcher path.
- `core/boot_guard.py` is installed early from `misora.py` and handles null stdout/stderr cases relevant to `pythonw`. `core/font_manager.py` bounds-checks font data and has idempotent cleanup. `core/win_chrome.py` has build-aware DWM fallbacks and window-state guards. `core/win_clipboard.py` follows eager allocation/population before clipboard replacement and handles retries/ownership. No source-observed defect was established in these support modules; native Windows behavior was not executable in this Linux/headless sandbox.

---

## Limitations and confidence

1. The supplied ZIP contains no `.git` metadata. The requested baseline is taken from the supplied task context and archive contents; branch cleanliness and the symbol-index script's Git cleanliness gate could not be independently evaluated.
2. The sandbox is Linux/headless, Python 3.13.5, and has no working Tk display. Live Tk rendering, DPI behavior, Windows `.bat` execution, DWM, clipboard, native ATLAS, MeCab, and game-client integrations were not runtime-tested.
3. The hosted workflow targets Python 3.12 on Windows and Ubuntu. The additional headless test evidence was gathered under Python 3.13.5 and should be confirmed on the workflow matrix before CI registration.
4. Finding labels distinguish reproducible sandbox behavior from source observations. The log race and low-contrast ratios were reproduced/calculated in this sandbox; UI color application and CI omissions are tied to exact source locations.

## Final disposition

**Recommend targeted fixes for S10-01 and S10-02, and a small CI expansion for S10-03.** No P0/P1, BLOCK, or OVERENG finding is supported by the evidence gathered in this segment. No implementation changes were made as part of this audit.
