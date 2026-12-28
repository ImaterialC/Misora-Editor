I have the pinned slice map. Now let me test whether the sandbox can fetch the pinned raw files directly (for exact line-number fidelity), and start pulling the unsplit UI files.
Network access confirmed in the sandbox. Downloading all pinned files (canonical sources at the pinned `ai-slices` SHA, plus slice indices) for line-exact analysis.
The sandbox network is flaky (connection resets + a per-call time limit). Let me check what persisted and retry with small parallel batches.
The sandbox filesystem was reset — I'll make each probe self-contained (fetch + analyze in one call) using the jsDelivr mirror of the same pinned commit.
```markdown
# Misora-Editor — Segment 10 Blind Adversarial Audit Report

**Target:** `ImaterialC/Misora-Editor` @ `v1.5.9`
**Pins:** `main@24380f09d8db820cfea581655af3e73e7e49800a` · `ai-slices@3af4fae6afbffd86d6be7cc1605fe9594890e502`
**Method:** Pinned Riri `00_MAP.md` → per-folder `index.md` → canonical raw files fetched at the pinned SHA (GitHub raw + jsDelivr `@SHA` mirror, byte-identical). AST scans and pure-Python probes executed in a Python 3 sandbox. No Google Drive used.
**Verification legend:**
- `PROVEN-IN-SANDBOX` = reproduced/derived by executed code or byte/tree cross-check in this audit.
- `SOURCE-OBSERVED` = exact pinned source inspected; mechanism reasoned, not runtime-executed (live Tk / Win32 unavailable in sandbox).

**Scope caveat (honesty):** Live Tk, Win32 DWM/clipboard, and real console I/O could not be executed here. Full bodies of the large sliced modules (`options_modal`, `mtl`, `xuat_cache`, `dual_view`, `subtitle_editor`, `mtl_drawer`, `all_script_view`) were AST-scanned + index-mapped, not line-by-line read; `misora.py` host callers were not inspected. Findings below are scoped to what was actually verified.

---

## 0. Executive summary

| ID | Lens | Sev | Label | One-liner |
|---|---|---|---|---|
| B-01 | BUG | P2 | PROVEN | `geometry.py` misparses Tk `-N` right/bottom offsets → restored window jumps to top-left |
| B-02 | BUG | P2 | SOURCE | `logger.py` writer thread mutates `_history` without the lock (race) |
| B-03 | BUG | P2 | SOURCE | `common.py` two dialogs call `grab_set()` unguarded → `TclError` crash path |
| B-04 | BUG | P2 | PROVEN | `ruby_layout.hit_test_token` exact-boundary row tie snaps to wrong row |
| B-05 | BUG | P3 | PROVEN | `ruby_layout._clamp_range` wholly-out-of-range selection returns first/last token, not `""` |
| B-06 | BUG | P3 | SOURCE | `debug_console` ERROR filter drops CRITICAL entries that the view colors as ERROR |
| B-07 | BUG | P2 | SOURCE | Symbol-index strict UTF-8 vs CI `utf-8-sig` BOM policy contradiction; core subpackages unindexed |
| B-08 | BUG | P2 | SOURCE | `win_clipboard_get` returns `""` for CF_TEXT-only clipboard → possible empty paste |
| B-09 | BUG | P3 | SOURCE | `boot_guard` no `faulthandler`; unwritable crash-log dir silently loses the log |
| BL-01 | BLOCK | P1 | SOURCE | `logger.log` prints to console **while holding the global lock** → full-app freeze under QuickEdit/blocked pipe |
| BL-02 | BLOCK | P2 | SOURCE | `win_clipboard` retry budget ≈ 3.2 s on the UI thread |
| BL-03 | BLOCK | P2 | PROVEN | Hosted CI runs only **43 of 129** test files; grab/timer/teardown/geometry safety suites excluded |
| BL-04 | BLOCK | P2 | SOURCE | Console launcher sets no UTF-8 mode; logger swallows `UnicodeEncodeError` → silent log loss on redirect |
| BL-05 | BLOCK | P3 | PROVEN | CI never installs `requirements.txt` → UnityPy/Pillow integration untested |
| OE-01 | OVERENG | — | SOURCE | Three parallel AI-navigation index systems with overlapping freshness gates |
| OE-02 | OVERENG | — | PROVEN | `AGENTS.md` CI byte cap has only **38 bytes** of headroom |
| OE-03 | OVERENG | — | SOURCE | Governance ledger sprawl + byte-size gates disproportionate to codebase |
| OE-04 | OVERENG | — | SOURCE | CI `fetch-depth: 0` + mutable action major tags |
| OE-05 | OVERENG | — | SOURCE | Inconsistent light/dark luminance pivot (0.5 vs 0.179) across theme consumers |
| OE-06 | OVERENG | — | PROVEN | `ruby_view` context menu calls `grab_release()` with no matching `grab_set()` |
| OE-07 | OVERENG | — | SOURCE | `PROJECT_STATE.md` stale verification snapshot + feature-branch snapshot on a `main` pin |

**Overall:** No P0 data-corruption or crash-on-launch defect was proven in the audited surface. The WCAG math, the `import misora` quarantine, and the grab/timer teardown discipline are genuinely solid (see §4). The highest-value real defect is the geometry offset misparse (B-01); the highest operational risk is the logger lock-held console print (BL-01); the largest systemic gap is the curated CI allowlist (BL-03).

---

## 1. BUG / DATA CORRUPTION / CRASH

### B-01 — Tk negative geometry offsets misinterpreted as absolute coordinates  `P2`  `PROVEN-IN-SANDBOX`
**File:** `ui/geometry.py:95-112` (`_parse_tk_geometry`), `:148-200` (`sanitize_window_geometry`), `:138` (persist guard).
**Evidence (sandbox):**
```
_parse_tk_geometry("800x600-10-20") -> (800, 600, -10, -20)
sanitize_window_geometry("800x600-10-20", 1920, 1080) -> "800x600+0+0"
_resolve_persistable_window_geometry(normal, "1200x800-40-30") -> "1200x800-40-30"  (persisted verbatim)
```
In Tk, `WxH-10-20` means the window's **right/bottom edges** are 10/20 px from the screen's right/bottom (≈ `+1110+460` on 1920×1080). The regex at `:100` captures `-10`/`-20` and `:109` assigns them as absolute `x=-10, y=-20`. `sanitize_window_geometry` then clamps to `wa_left/wa_top` → `+0+0`. The persist guard at `:138` only rejects `gx <= -30000`, so `-40` survives persistence and the position jumps to the top-left corner on every restore. Multi-monitor negative-origin clamping and iconic/degenerate fallbacks were verified correct, so the defect is isolated to the `-N` offset semantics.
**Minimal fix:** In `_parse_tk_geometry`, detect the legacy `-N` branch (groups 4/6) and convert to absolute using the target work area: `x = wa_right - w - off_x`, `y = wa_bottom - h - off_y`; or normalize to `+X+Y` at capture time before persistence. Add a regression test feeding `"800x600-10-20"` through sanitize.

### B-02 — Logger writer thread mutates shared history without the lock  `P2`  `SOURCE-OBSERVED`
**File:** `core/logger.py:289` (writer-thread `_history.append`) vs `:247-249` (`log()` append+trim under `self._lock`), `:282` (`log_to_file=False` unlocked).
**Evidence:** `_write_entry_to_file` runs on `MisoraLogWriter` (`:89-107`). On a file-write failure it appends a degradation warning directly to `self._history` (`:289`) and flips `self.log_to_file` (`:282`) **without** acquiring `self._lock`, while `log()` performs a read-modify-write trim (`:248-249`) under the lock. Concurrent append vs trim can drop the warning or momentarily exceed `_max_history`. `list.append` is GIL-atomic so this is not memory corruption, but it violates the class's own locking discipline and can lose the one diagnostic that explains why file logging stopped.
**Minimal fix:** Route the degradation warning through `self.log("Warning", ALWAYS_ON_CATEGORY, ...)` (which locks), or take `self._lock` around the history append and the `log_to_file` write.

### B-03 — Unguarded `grab_set()` in two common dialogs  `P2`  `SOURCE-OBSERVED`
**File:** `ui/dialogs/common.py:576` (`ScriptPastePreviewDialog.__init__`), `:878` (`AutoWordWrapDialog.__init__`).
**Evidence:** Both call `self.grab_set()` bare. Every peer dialog wraps it (`:171`, `:292`, `:406`; `continuation_warning.py:327`; `mtl.py:367/1333/2171`). Tk raises `TclError: grab failed: window not viewable` when the parent is iconic/minimized or another modal still holds the grab at construction time. In the paste-preview path this propagates out of `__init__` and aborts the paste operation with an unhandled exception. `safe_grab_release` (`:45-52`) exists precisely because this codebase treats grab as fallible; the two bare calls are inconsistent outliers.
**Minimal fix:** Wrap both in `try: self.grab_set() except tk.TclError: pass` (matching the established pattern), optionally retrying after `wait_visibility`.

### B-04 — Ruby hit-test exact-boundary row tie selects the wrong row  `P2`  `PROVEN-IN-SANDBOX`
**File:** `ui/ruby_layout.py:159-186` (`hit_test_token`), decisive lines `if (item.y - half_gap) <= y <= (item.y + item.cell_h + half_gap)` and `if x > row_items[-1].x + row_items[-1].cell_w`.
**Evidence (sandbox, no-ruby metrics row_h=20, line_gap=4, half_gap=2):**
```
rows: idx0 line0 y=6 cell_w=20 ; idx2 line1 y=30 cell_w=20
boundary y = 6+20+2 = 28  (== 30-2, both rows' expanded bands touch)
hit_test(x=100, y=28)      -> 2   (lower row)
hit_test(x=100, y=27.99)   -> 0   (upper row)
hit_test(x=100, y=28.01)   -> 2
```
At the exact inter-row midpoint both rows enter `row_items`; the `x > row_items[-1]…` shortcut assumes a single row and returns the **last** item (lower row). With integer mouse pixels this boundary is hit exactly. The mis-snap is worse when the upper row is longer than the lower: a click inside the upper row's horizontal span but on the boundary pixel snaps to the lower row's short tail. Wrapping itself was verified correct (oversized single token stays on one line, no infinite wrap; trailing newline counted as an extra row by design).
**Minimal fix:** When `row_items` spans multiple `line_idx`, partition by row and prefer the row whose *unexpanded* cell contains `y`, else the nearest row by vertical center, before applying the horizontal nearest-token logic.

### B-05 — Out-of-range ruby selection clamps to a real token instead of empty  `P3`  `PROVEN-IN-SANDBOX`
**File:** `ui/ruby_layout.py:188-201` (`_clamp_range`), `:203-210` (`extract_selected_surface`).
**Evidence (sandbox):** `extract_selected_surface(layout, -3, -1) -> 'AB'` (first token); `(99, 120) -> 'EF'` (last token). A wholly-negative or wholly-past-end range is clamped into `[0, n-1]` and returns content rather than `""`. If any caller passes an uninitialized `-1` sentinel selection, copy silently yields the first token. Severity is caller-dependent (ruby_view guards were not fully read).
**Minimal fix:** Return `None` from `_clamp_range` when `max(start,end) < 0` or `min(start,end) > n-1`, so extractors yield `""`.

### B-06 — Debug Console ERROR filter excludes CRITICAL entries it renders as ERROR  `P3`  `SOURCE-OBSERVED`
**File:** `ui/dialogs/debug_console.py:22-26` (`filter_log_entries`); corroborating `_render` tag map.
**Evidence:** The filter special-cases `WARN`→`{WARN,WARNING}` (`:22-24`) but for any other level uses strict equality `entry_level != level_key` (`:25-26`). `_render` maps `level in {"ERROR","CRITICAL"}` to the red `ERROR` tag. Selecting the ERROR level therefore hides CRITICAL rows that are visually styled as errors — an inconsistency in the diagnostics surface.
**Minimal fix:** Add an `ERROR` branch mirroring WARN: `if level_key == "ERROR" and entry_level not in {"ERROR","CRITICAL"}: continue`.

### B-07 — Symbol-index BOM policy contradicts the CI compile gate; core subpackages unindexed  `P2`  `SOURCE-OBSERVED`
**File:** `tools/generate_symbol_index.py:121` (`raw.decode("utf-8", errors="strict")`), `:26` (`:(glob)core/*.py`), `:76` (`folder.glob("*.py")`); `.github/workflows/ci-headless.yml:66` (`utf-8-sig`).
**Evidence:** CI Step A compiles every tracked `.py` with `utf-8-sig` (BOM-tolerant). The index generator decodes strict `utf-8`, so a BOM'd indexed file decodes to a leading `\ufeff` and `ast.parse` (`:123`) raises `SyntaxError` → `--check` fails on push to main even though the compile gate passed. The two gates disagree on BOM legality. Separately, `:(glob)core/*.py` and `folder.glob("*.py")` match only direct children, so `core/mecab/*` (6 files) and `core/glossary_v4/*` (8 files) are never indexed — a navigation blind spot for exactly the MeCab/glossary subsystems. Also `:63` `line.rstrip().endswith(".py")` misses git-porcelain quoted paths (non-ASCII names end in `.py"`), letting dirty files escape the clean check.
**Minimal fix:** Decode with `utf-8-sig` to match CI; use `:(glob)core/**/*.py` + `rglob("*.py")` for core; strip surrounding quotes before the `.py` suffix test.

### B-08 — Clipboard read returns empty for ANSI-only (CF_TEXT) clipboards  `P2`  `SOURCE-OBSERVED`
**File:** `core/win_clipboard.py:150-151` (`IsClipboardFormatAvailable(CF_UNICODETEXT)` → `return ""`).
**Evidence:** When another app places only `CF_TEXT` (legacy ANSI editors), the helper opens the clipboard cleanly, finds no `CF_UNICODETEXT`, and returns `""`. Per the docstring (`:140-141`) `""` means "no text" while `None` means "open failed → fall back". A caller that falls back to Tk only on `None` will treat `""` as a genuinely empty clipboard and paste nothing, even though Tk could synthesize Unicode from `CF_TEXT`. Host caller behavior in `misora.py` was not inspected, so impact is conditional.
**Minimal fix:** Return `None` (not `""`) when the clipboard opened but no Unicode format is present, so callers fall back to Tk's CF_TEXT conversion; or attempt `CF_TEXT`→UTF-16 synthesis here.

### B-09 — Boot guard lacks native-crash capture and can silently lose the crash log  `P3`  `SOURCE-OBSERVED`
**File:** `core/boot_guard.py:22-24` (`_open_crash_stream`), `:63-66` (`os.write(2,…)` fallback), `:128-129` (crash path beside app).
**Evidence:** The guard correctly handles pythonw `None` streams and installs `sys.excepthook` (`:141`), but (a) no `faulthandler.enable()` is installed, so a native access violation in Tk/ctypes leaves no record; (b) the crash log is written next to the app (`:129`); if that directory is read-only (e.g. Program Files), `_open` fails and the fallback `os.write(2,…)` (`:64`) also fails under windowless pythonw (invalid fd 2) and is swallowed (`:65-66`) — the crash disappears entirely. Thread exceptions are covered indirectly because the default `threading.excepthook` writes to the guarded `sys.stderr`.
**Minimal fix:** Enable `faulthandler` into the crash stream; fall back to a per-user writable dir (`%LOCALAPPDATA%`) when the app dir is unwritable.

---

## 2. OPERATIONAL / UX BLOCKER

### BL-01 — Console print executed while holding the logger's global lock  `P1`  `SOURCE-OBSERVED`
**File:** `core/logger.py:238` (`with self._lock:`), `:253` (`print(entry.format_line(), file=sys.stdout, flush=True)`), contract at `:53` ("Never raises exceptions or blocks the UI thread").
**Evidence:** `log()` acquires `self._lock` at `:238` and performs a blocking, flushed console `print` at `:253` **inside** that lock. On Windows, a console in QuickEdit selection mode (a user click in the `misora_console.bat` window) blocks `WriteFile` to the console until the selection is dismissed; a redirected-but-unread pipe blocks likewise. While that print blocks, every other thread calling `logger.log()` blocks on `_lock`, and the UI thread calling `get_history()`/`configure()`/`log()` (all lock-taking) blocks too → the entire app freezes. This directly contradicts the class contract and turns the diagnostics launcher into a freeze vector. (Mechanism is standard Win32 console behavior; not runtime-executed here.)
**Minimal fix:** Build the `LogEntry` and snapshot history under the lock, then release the lock **before** the console `print`; or move console emission to the existing background writer path. At minimum, guard the print with a non-blocking/timeout writer.

### BL-02 — Clipboard retry budget can stall the UI thread ~3.2 s  `P2`  `SOURCE-OBSERVED`
**File:** `core/win_clipboard.py:87-88` (defaults `retries=35, delay=0.02`), `:115-126` (set loop), `:147-172` (get loop).
**Evidence:** Sleep per failed attempt is `min(0.1, delay*(attempt+1))`. Over 34 sleeps: `0.02+0.04+0.06+0.08 + 30×0.1 = 3.2 s`. These helpers are called synchronously (eager clipboard path); when another process holds the clipboard (RDP sync, clipboard managers), a copy/paste can freeze the UI for up to ~3.2 s. Bounded, but long for an interactive operation.
**Minimal fix:** Cap total wall-time (e.g. ≤ 500 ms) rather than attempt count, or run the retry loop off the UI thread and marshal the result back.

### BL-03 — Hosted CI executes a curated 43-module allowlist; 86 of 129 test files never run  `P2`  `PROVEN-IN-SANDBOX`
**File:** `.github/workflows/ci-headless.yml:122-165` (explicit `unittest` list).
**Evidence (sandbox cross-check of the pinned git tree vs the workflow):** 129 `tests/test_*.py` files exist; 43 are listed; **86 are not run by any hosted workflow** (the only other workflows are `backup-to-gdrive.yml` and `riri-ai-slices.yml`). Excluded suites include the exact safety properties this audit targets:
```
tests/test_s8a_dialog_grab_safety.py
tests/test_stab_w0_03_timer_dialog_hygiene.py
tests/test_stab_w0_02_teardown_lifecycle.py
tests/test_s9c_workspace_safety.py
tests/test_stab_w2_02_t08a_geometry_win64.py
tests/test_misora_core.py
tests/test_misora_ui_integration.py
tests/test_s1_open_file_safety.py … test_s7_undo_speaker_safety.py
tests/test_p3_s02_hygiene.py … test_p3_s23_dead_code_cleanup.py
tests/test_stab_w1_01/02/03/08/09 …
```
Some exclusions are intentional live-Tk suites, but many excluded files are described as headless regressions. With no `unittest discover` and no meta-test enforcing inclusion, a newly added or existing headless safety suite can silently fall out of the gate. `PROJECT_STATE.md:30` confirms the gate is "43 suites".
**Minimal fix:** Switch to discovery with an explicit, reviewed exclusion manifest (live-Tk/licensed-fixture markers), or add a hygiene test asserting every `tests/test_*.py` is either CI-listed or explicitly excluded with a reason.

### BL-04 — Console launcher sets no UTF-8 mode; logger silently drops non-encodable lines on redirect  `P2`  `SOURCE-OBSERVED`
**File:** `misora_console.bat:9,15,21` (interpreter invocations), `core/logger.py:252-255` (`try: print(...) except Exception: pass`).
**Evidence:** The launcher never sets `PYTHONUTF8=1`/`PYTHONIOENCODING` nor `chcp 65001`. On a live console Python 3.12 uses UTF-8 via `WindowsConsoleIO`, but when output is **redirected** (`misora_console.bat > out.txt`) `sys.stdout` uses the locale ANSI code page; Japanese log text then raises `UnicodeEncodeError`, which `logger.log` swallows (`:254-255`) — diagnostic lines vanish precisely when the user is capturing diagnostics to a file.
**Minimal fix:** Add `set "PYTHONUTF8=1"` (and/or `set "PYTHONIOENCODING=utf-8"`) before the interpreter calls in `misora_console.bat`.

### BL-05 — CI never installs declared dependencies  `P3`  `PROVEN-IN-SANDBOX`
**File:** `.github/workflows/ci-headless.yml:27-165` (no `pip install` step); `requirements.txt:1-2` (`UnityPy>=1.20.0`, `Pillow>=10.0.0`).
**Evidence (sandbox):** The workflow has checkout → setup-python → compile → hygiene → symbol-check → unittest → post-run; there is no dependency-install step. The 43 curated suites must therefore be stdlib-only, and real UnityPy bundle I/O / Pillow image paths are never exercised in hosted CI. This is the structural reason the allowlist exists (BL-03) and a genuine integration blind spot.
**Minimal fix:** Add `pip install -r requirements.txt` and broaden the suite (with skips for licensed/live fixtures), or document the stdlib-only gate boundary explicitly in the workflow.

---

## 3. OVERENGINEERING / BLOAT

### OE-01 — Three parallel AI-navigation index systems  `SOURCE-OBSERVED`
**Files:** `tools/generate_symbol_index.py` (246 L, AST symbol index + git-clean/revision gates), `ai-code-slices/00_MAP.md` + per-folder `index.md` + `.txt` slices (Riri), `.github/scripts/build_gemini_index.py` (189 L, "repository map and text code bundle for AI debugging", present in tree).
**Evidence:** Three overlapping machine-readable navigation artifacts, each with its own freshness/parity machinery (CI Step C `--check`, Riri SHA-256 LF prefixes + self-check diff, gemini bundle). `AGENTS.md:17` even instructs agents to "Never bulk-load … the generated symbol index," undermining the value of the strict CI parity gate that protects it.
**Minimal fix:** Designate one canonical navigation index; demote the others to on-demand generation without CI parity gates.

### OE-02 — AGENTS.md byte-size CI gate has 38 bytes of headroom  `PROVEN-IN-SANDBOX`
**Files:** `.github/workflows/ci-headless.yml:78` (`limits = {"PROJECT_STATE.md": 15_360, "AGENTS.md": 6_144}`); `AGENTS.md` = 6106 bytes; `PROJECT_STATE.md` = 10142 bytes.
**Evidence (sandbox byte count):** `AGENTS.md` is 6106 B against a 6144 B cap — **38 B** of slack. Any substantive edit (one sentence) breaks CI on push to main. A hard byte cap on prose is a brittle proxy for "keep it compact."
**Minimal fix:** Replace the byte assertion with a soft warning, or raise the cap to a realistic budget; enforce compactness via review, not a cliff-edge gate.

### OE-03 — Governance ledger sprawl  `SOURCE-OBSERVED`
**Files:** `AGENTS.md:27-33` (BUGS/FEATURES/MANUAL_QA/MILESTONES/ISSUE_HISTORY/DECISIONS/TEST_DEBT/research + ISSUES/OPEN_ISSUES indexes), `:56-61` (canonical-home rules), `PROJECT_STATE.md:41-43` (Context Router hop chain).
**Evidence:** ~9 ledgers plus a router plus two byte-capped state files plus three index systems (OE-01) for a single-editor app. The contract is internally coherent but the maintenance surface is large; `PROJECT_STATE.md` itself mixes a feature-branch snapshot with release policy and an older verification baseline (OE-07).
**Minimal fix:** Consolidate active ledgers (e.g. one ISSUES index + one DECISIONS log); keep the router but drop redundant byte gates.

### OE-04 — CI full-history fetch + mutable action tags  `SOURCE-OBSERVED`
**File:** `.github/workflows/ci-headless.yml:29-36` (`actions/checkout@v4` with `fetch-depth: 0`, `actions/setup-python@v5`).
**Evidence:** `git ls-files`, in-memory compile, and unittest need no history; `fetch-depth: 0` slows every run. Actions are pinned to mutable major tags rather than commit SHAs (supply-chain hardening gap; `permissions: contents: read` is correctly set).
**Minimal fix:** `fetch-depth: 1`; pin actions to full SHAs with a Dependabot bump policy.

### OE-05 — Inconsistent light/dark luminance pivot across theme consumers  `SOURCE-OBSERVED`
**Files:** `ui/dialogs/continuation_warning.py:31` (`is_light = wcag_relative_luminance(bg_main) >= 0.5`), `ui/theme_utils.py:80` (`get_search_hit_palette` uses `>= 0.179`), `ui/theme_utils.py:189+` (`get_all_script_card_palette` uses `>= 0.179`).
**Evidence:** The continuation dialog classifies a theme as light at luminance ≥ 0.5 while the search-hit and card palettes use the standard 0.179 pivot. A custom mid-luminance theme (≈ 0.2–0.4) gets a *dark* hazard palette in this dialog but *light* search-hit/cards elsewhere — visually inconsistent classification logic duplicated per consumer.
**Minimal fix:** Centralize one `is_light_theme(theme)` helper in `theme_utils` with a single documented pivot; call it everywhere.

### OE-06 — Ruby context menu releases a grab it never sets  `PROVEN-IN-SANDBOX`
**File:** `ui/ruby_view.py:477` (`self._context_menu.grab_release()`).
**Evidence (AST scan):** `ruby_view.py` contains exactly one grab statement — `grab_release` at `:477` — and **no** `grab_set` anywhere in the file. The release is either dead defensive code or a leftover from a removed modal-menu implementation. (Tk `grab release` on a non-grab window is a no-op, so this is not an active modal-breaking bug, but it is misleading.) Resize-debounce teardown is correctly balanced (`after` `:348` ↔ `after_cancel` `:343`, `:488`).
**Minimal fix:** Remove the orphan `grab_release`, or restore the intended `grab_set`/`grab_release` pair if the menu is meant to be modal.

### OE-07 — PROJECT_STATE snapshot/evidence freshness drift  `SOURCE-OBSERVED`
**File:** `PROJECT_STATE.md:3` (snapshot dated 2026-12-27 on branch `feat/v159-autostory-token-web-branches`), `:30` (verification pinned to Track 5 baseline `main@df257c4b`, "43 suites: 461 PASS"), `:4` (public release "remains 1.5.0" while `__version__` is 1.5.9).
**Evidence:** The state file audited at `main@24380f09` carries a feature-branch snapshot header and a verification snapshot from an older baseline; the version/release split is intentional policy (DEC-30/31) but the mixed branch/baseline references make "current state" ambiguous for an agent pinning to main.
**Minimal fix:** Pin the snapshot header and the verification block to the same commit as the file's location; regenerate the verification counts at each release cut.

---

## 4. Verified-safe / positive checks (adversarial passes that found nothing)

- **WCAG math is correct** `PROVEN-IN-SANDBOX` — `ui/theme_utils.py:92-113`. Known-answer: white/black = 21.0; `#767676`/white = 4.5422; `#777777`/white = 4.4781; `lum(#808080)` = 0.215861; uses the current 0.04045 sRGB threshold. All four presets meet ≥ 4.5 for `fg_text`/`fg_muted` on every background (minimum observed 4.68, Clean Daylight `fg_muted`/`bg_dark`). Search-hit palettes: light 12.03, dark 8.75. A user-supplied low-contrast `search_hit_fg` is auto-corrected (`#ffff00` bg + white fg → `#1a1a1a`). `blend_hex_color` clamps α correctly.
- **`import misora` quarantine holds** `PROVEN-IN-SANDBOX` — AST scan of all 9 unsplit UI files plus `options_modal.py` and `mtl.py` found **zero** module-scope `import misora` / `from misora`. `mtl.py`'s `misora` reference is deferred (index "1 deferred"), consistent with `AGENTS.md:45`. `legacy_seam.py:17-46` resolves host symbols via `sys.modules` with a `_MISSING` sentinel and never imports the monolith.
- **Grab/timer teardown discipline is strong in the scanned dialogs** `PROVEN-IN-SANDBOX` (scan) — `continuation_warning.py` grab `:327` ↔ release `:363` + `wait_window`; `debug_console.py` single poller `:84` ↔ `shutdown` cancel `:257`; `mtl.py` has 10 `after_cancel` sites covering its 5 `after` sites plus save/restore-grab (`:1032`, `:1443`); `options_modal.py` cancels at `:1590/:2286/:3081` with release at `:3634`; `ruby_view.py` debounce balanced. `safe_grab_release` (`common.py:45-52`) guards `winfo_exists()` before release.
- **Win32 chrome is correctly implemented** `SOURCE-OBSERVED` — `core/win_chrome.py`: `DWMWA_USE_IMMERSIVE_DARK_MODE` 20→19 fallback (`:120-137`), strict `hr == 0` S_OK check (`:135`), `HRESULT` restype `c_long` (`:70`), own-process HWND validation (`:76-82`), `GA_ROOT` resolution for Tk inner frames, `SWP_FRAMECHANGED|NOACTIVATE` refresh (`:140`), non-Windows no-op. Minor note: the `_misora_dwm_dark_state` dedup cache (`:178`) can suppress re-apply after an external OS theme change.
- **Clipboard ownership/alloc ordering is correct** `SOURCE-OBSERVED` — `core/win_clipboard.py:96-106` allocates+fills global memory **before** `OpenClipboard`/`EmptyClipboard` (AUD-18b), and frees only when `SetClipboardData` did not transfer ownership (`:119-130`). Prototypes use `use_last_error=True` and correct restypes. (Residual issues are B-08/BL-02, not memory safety.)
- **Launchers are byte-clean** `PROVEN-IN-SANDBOX` — both `.bat` files have **no BOM** (first bytes `@echo off`), paths quoted (`"%~dp0misora.py"`, `cd /d "%~dp0"`), and use the delayed-expansion-safe `if errorlevel` idiom inside `for` blocks; `%ERRORLEVEL%` in `misora_console.bat:30` expands after the child exits (correct). `.gitattributes` (`*.bat text eol=crlf`) guarantees CRLF on checkout/ZIP export, so the LF blob is not a cmd hazard. The em-dash in `misora_console.bat:4` title renders as OEM mojibake (cosmetic only).
- **Boot guard stream handling is sound** `SOURCE-OBSERVED` — `core/boot_guard.py:95-108` replaces pythonw `None` stdout with devnull and `None` stderr with a lazy append-only UTF-8 crash stream (`errors="backslashreplace"`, line-buffered); `install_boot_guard` chains the previous `sys.excepthook` (`:131-141`). (Gaps are B-09.)
- **Geometry multi-monitor & state fallbacks are correct** `PROVEN-IN-SANDBOX` — negative-origin work areas clamp correctly (`800x600+-3000+100` → `+-1920+100` on a `(-1920,0,0,1080)` monitor); iconic/degenerate states preserve `_saved_geometry`; a raising `work_area_fn` degrades to screen bounds. The only defect is the `-N` offset semantics (B-01).

---

## 5. Coverage limits / explicitly not verified

- No live Tk, Win32 DWM, clipboard, or real console I/O was executed; BL-01/BL-02/B-03/B-08/B-09 are mechanism-level `SOURCE-OBSERVED`, not runtime reproductions.
- Full bodies of `options_modal.py`, `mtl.py`, `xuat_cache.py`, `dual_view.py`, `subtitle_editor.py`, `mtl_drawer.py`, `all_script_view.py` were AST-scanned and index-mapped but not line-by-line audited; residual poll-after-destroy and grab-restore-against-destroyed-window risks in those files are **not** cleared.
- `glossary_preview.py` shows **0** `winfo_exists()` guards (vs 35/37 in `options_modal`/`mtl`) with `grab_set` at `:49/:412`; guard context was not read — recommend a targeted follow-up.
- `misora.py` host callers (boot-guard ordering, `sanitize_window_geometry` restore path, `win32_clipboard_get` fallback logic) were not inspected; B-01/B-08 impact is conditional on those callers.
- `core/mecab/runtime.py` / `supervisor.py` module-scope import safety was not directly executed; `ui/ruby_layout.py:13` imports `core.mecab.config`, which triggers `core/mecab/__init__.py:22-24` (imports `python_backend`, `runtime`, `supervisor`). The headless MeCab contract suite is CI-listed and reported green on Ubuntu, so the chain is currently import-safe, but the "pure headless" claim of `ruby_layout` is coupled to that package init.

**End of Segment 10 report.**
```