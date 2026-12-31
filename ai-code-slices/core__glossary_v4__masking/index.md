# `core/glossary_v4/masking.py` — 848L | 34.7 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:193b0897aa57
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `GlossaryPlaceholderEngine` [1-2]

## Context
- **Imports:** `__future__`, `collections`, `dataclasses`, `re`, `typing`, `.catalog`, `.validation`
- **Classes (4):**
  - `LedgerItem` L94-104 [1]
  - `SubstituteOutput` L107-113 [1]
  - `IntegrityReport` L116-124 [1]
  - `GlossaryPlaceholderEngine` L206-848 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-322.py.txt`](01_L1-322.py.txt) | 1-322 | 12.8 | module: `_find_all_intervals`..`_check_katakana_boundary` (15) |
| 2 | [`02_L323-848.py.txt`](02_L323-848.py.txt) | 323-848 | 22.0 | GlossaryPlaceholderEngine: `substitute`..`_auto_fix_avoid_restored` (4) |

## Symbols

### `module`
- `_find_all_intervals` 127-138 [1]
- `_overlaps_any` 141-145 [1]
- `_build_shadow_view` 148-167 [1]
- `_shadow_exclude_intervals` 170-185 [1]
- `_compile_avoid_re` 188-193 [1]
- `_avoid_pattern_for_entry` 196-203 [1]

### `class LedgerItem` (94-104) [1]

### `class SubstituteOutput` (107-113) [1]

### `class IntegrityReport` (116-124) [1]

### `class GlossaryPlaceholderEngine` (206-848) [1-2]
- `__init__` 209-250 [1]
- `resolve_canonical` 252-255 [1]
- `derive_tag` 257-268 [1]
- `token_id_for` 270-279 [1]
- `_effective_boundary` 281-286 [1]
- `_allow_honorific_slot` 288-291 [1]
- `_context_allows` 293-295 [1]
- `_is_stuttered` 297-309 [1]
- `_check_katakana_boundary` 311-321 [1]
- `substitute` 323-541 [2]
- `verify_and_restore` 543-787 [2]
  - `_replace` 661-667 [2]
  - `_add_audit_id` 696-699 [2]
- `_has_avoid_error` 789-798 [2]
- `_auto_fix_avoid_restored` 800-848 [2]
