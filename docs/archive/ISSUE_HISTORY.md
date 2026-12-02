# Closed Issue & Legacy Bug History

**Provenance:** issue rows extracted from the pre-split `OPEN_ISSUES.md` at `main@84da761cd5133a89e82fb72224a1e01f6ea15b60`.
**Lifecycle:** archival / non-operative. No item here is an active task. Preserve older canonical defect IDs and retractions in the verbatim archive referenced by [HISTORY_INDEX.md](HISTORY_INDEX.md).

## Closed issues (T-01, T-02, T-04)
| ID | Legacy ref | Evidence | Lifecycle | Historical closure record |
|---|---|---|---|---|
| **T-01** | `BUG-UI-EMPTY-STATE-01` | `CONFIRMED` | `HISTORICAL-REFERENCE` | **Closed (automated TDD `11/11 PASS` + Windows Manual QA `M-1..M-12 PASS` on `v1.4.15`).** Root cause: `_update_empty_state_visibility()` (`misora.py:9763-9786`) used `winfo_ismapped()` across 8 checks, returning `0` while root `Tk()` was withdrawn (startup / splash / `_deferred_restore()`), leaving `gd_scroll_wrap` and `empty_state_frame` dual-packed. Fixed via 8 `winfo_manager() == "pack"` / `!= "pack"` checks (`8	8	misora.py`, `23912` lines preserved), protected by `tests/test_t01_empty_state_overlay.py`. **Manual QA (`T-01_Walkthrough.md` M-1..M-11 PASS, noting Plan-vs-Walkthrough M-11/M-12 remap; M-12 operator sign-off):** OS Windows 11 (`Microsoft Windows [Version 10.0.26100.6725]`), Display/DPI `1920x1080`, `125% DPI`, Build/HEAD `v1.4.15` @ `33b6f7dc10dcb86b853aa71ab833864eeb843dfa`, Operator Project Lead. |
| **T-02** | `u-08` | `CONFIRMED` | `HISTORICAL-REFERENCE` | **Closed (automated TDD `8/8 PASS` + Windows Manual QA `M-1..M-4 PASS` on `v1.4.15`).** Overflow indicator tooltip (`lbl_char_overflow`, adjacent to `btn_next`; `btn_next` tooltip was already correct) displayed stale `"50 x 3"` / `"50 digit-widths"` instead of `"54d x 3"` / `"54 digit-widths"` after S09 calibration changed `DIALOGUE_MAX_DIGITS` from `50` to `54`. Fixed (`5	5	misora.py`, `23912` lines preserved): `misora.py:5577` converted to dynamic f-string (`DIALOGUE_MAX_DIGITS`/`DIALOGUE_MAX_LINES`), `misora.py:5578` updated to describe dual-font measurement (`active editor font` line widths against `fixed reference boundary`), and 3 stale docstrings (`_get_ruler_measure_font`, `_update_char_overflow_indicator`, `_draw_single_pixel_ruler`) updated from `50d`/`50` to `54d`/`54`. Protected by `tests/test_t02_next_tooltip.py` (`4` Probes + `4` Guards). **Windows Manual QA (`M-1..M-4 PASS`):** `v1.4.15` @ `3edf43e11b3479ac6ab1b20adb03a6e6ad8abfcd`, Windows 11 `10.0.26100.6725`, `1920x1080` 100% & 125% DPI, Project Lead. M-1/M-2 (tooltip text `"Native 54d x 3 dialogue rule..."`) confirmed at both DPI scales; M-3 (Next/Prev tooltips unaffected) confirmed; M-4 (label dynamic update) confirmed `54/54d · 1/3L` with red indicator on overflow. **T-02 addressed the stale tooltip/docstring only; it is not the same scope as T-08a (window position/DPI layout).** `tools/generate_symbol_index.py --check` → `CHECK PASS` at `3edf43e`. |
| **T-04** | `u-02` | `CONFIRMED` | `HISTORICAL-REFERENCE` | **Closed (automated TDD `12/12 PASS` + Windows Manual QA `M-1..M-9 PASS` on `v1.4.15` @ `02de57f148747d9dbf71574e0748fa66c80a8925`, Project Lead).** Root cause: (1) `_apply_overflow_highlights()` (`misora.py:13639-13668`) tagged only horizontal `overflow_raw_start` tails and omitted full-line highlights for lines `>= 4`; (2) `_update_char_overflow_indicator()` (`misora.py:13613-13637`) rounded sub-digit width overflow (`pixel_width > safe_w` with `round(max_px / digit_w) <= 54`) to `54/54d` without a `>` prefix. Fixed (`7	4	misora.py`, `24,004` lines): added `if ln >= 4:` full-line `line_overflow` branch in `_apply_overflow_highlights()` + `d_prefix = ">"` when `has_width_overflow and d_equiv <= DIALOGUE_MAX_DIGITS` in `_update_char_overflow_indicator()`. Protected by `tests/test_t04_overflow_line4_numerator.py` (`4` Probes + `8` Guards, `12/12 OK`); targeted suites `31/31 OK`; combined split coverage across `516` methods: `473 PASS + 35 SKIP + 6 FAIL + 2 ERROR` (monolithic `discover` hit pre-existing `Tcl_AsyncDelete` teardown abort; `0` new regressions). `tools/generate_symbol_index.py --check` drift is transient N-4 (regeneration deferred to Project Lead post-commit). |

## Superseded planning order
The following consensus order was recorded in the old issue ledger and is now superseded by the completed Wave 2 code work. It is retained for provenance only:

**Option A** (audit-validated consensus across Gemini, GPT-6, Qwen):

1. **T-08a** — Window position / screen-edge clamp / DPI (source verify + fix)
2. **T-04** — Overflow line-count boundary (verify + fix if needed)
3. **T-03** — All Script highlight orphan cleanup (source verify + fix)
4. **T-08b** — Snapped half-screen layout (source verify + fix)
5. **T-06b** — Close behavior verification + `.misora` Save Project prompt (verify + design)

This is a **planning order only**. Each task requires a separate execution charter with exact baseline, scope, acceptance criteria, independent review, and explicit Project Lead `Proceed`.

## Historical/retracted claim policy
Preserve the full canonical defect ledger, B1–B20, BUG-01..BUG-41, FEAT-01..FEAT-14, HYG-01..HYG-08, NO-01..NO-12, and retracted claims in the verbatim archive + `HISTORY_INDEX.md`. The compact active ledger must not repeat every resolved issue as current work. Keep retractions as `RETRACTED` / `HISTORICAL-REFERENCE`; never reopen without new evidence.
