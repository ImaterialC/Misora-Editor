# `core/glossary_v4/masking.py` — 856L | 35.3 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:b21e8cfde7ca
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `GlossaryPlaceholderEngine` [1-2]

## Context
- **Imports:** `__future__`, `collections`, `dataclasses`, `re`, `typing`, `.catalog`, `.validation`
- **Classes (4):**
  - `LedgerItem` L100-110 [1]
  - `SubstituteOutput` L113-119 [1]
  - `IntegrityReport` L122-130 [1]
  - `GlossaryPlaceholderEngine` L212-856 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-330.py.txt`](01_L1-330.py.txt) | 1-330 | 13.3 | module: `_find_all_intervals`..`_check_katakana_boundary` (15) |
| 2 | [`02_L331-856.py.txt`](02_L331-856.py.txt) | 331-856 | 22.0 | GlossaryPlaceholderEngine: `substitute`..`_auto_fix_avoid_restored` (4) |

## Symbols

### `module`
- `_find_all_intervals` 133-144 [1]
- `_overlaps_any` 147-151 [1]
- `_build_shadow_view` 154-173 [1]
- `_shadow_exclude_intervals` 176-191 [1]
- `_compile_avoid_re` 194-199 [1]
- `_avoid_pattern_for_entry` 202-209 [1]

### `class LedgerItem` (100-110) [1]

### `class SubstituteOutput` (113-119) [1]

### `class IntegrityReport` (122-130) [1]

### `class GlossaryPlaceholderEngine` (212-856) [1-2]
- `__init__` 215-258 [1]
- `resolve_canonical` 260-263 [1]
- `derive_tag` 265-276 [1]
- `token_id_for` 278-287 [1]
- `_effective_boundary` 289-294 [1]
- `_allow_honorific_slot` 296-299 [1]
- `_context_allows` 301-303 [1]
- `_is_stuttered` 305-317 [1]
- `_check_katakana_boundary` 319-329 [1]
- `substitute` 331-549 [2]
- `verify_and_restore` 551-795 [2]
  - `_replace` 669-675 [2]
  - `_add_audit_id` 704-707 [2]
- `_has_avoid_error` 797-806 [2]
- `_auto_fix_avoid_restored` 808-856 [2]
