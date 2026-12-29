# `core/glossary_v4/masking.py` — 735L | 29.5 KB | `python_ast` (valid) | Base: `6a8a7a1` | sha256-lf:3c07fd347203
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `GlossaryPlaceholderEngine` [1-2]

## Context
- **Imports:** `__future__`, `collections`, `dataclasses`, `re`, `typing`, `.catalog`, `.validation`
- **Classes (4):**
  - `LedgerItem` L74-84 [1]
  - `SubstituteOutput` L87-93 [1]
  - `IntegrityReport` L96-102 [1]
  - `GlossaryPlaceholderEngine` L184-735 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-300.py.txt`](01_L1-300.py.txt) | 1-300 | 11.8 | module: `_find_all_intervals`..`_check_katakana_boundary` (15) |
| 2 | [`02_L301-735.py.txt`](02_L301-735.py.txt) | 301-735 | 17.7 | GlossaryPlaceholderEngine: `substitute`..`verify_and_restore` (2) |

## Symbols

### `module`
- `_find_all_intervals` 105-116 [1]
- `_overlaps_any` 119-123 [1]
- `_build_shadow_view` 126-145 [1]
- `_shadow_exclude_intervals` 148-163 [1]
- `_compile_avoid_re` 166-171 [1]
- `_avoid_pattern_for_entry` 174-181 [1]

### `class LedgerItem` (74-84) [1]

### `class SubstituteOutput` (87-93) [1]

### `class IntegrityReport` (96-102) [1]

### `class GlossaryPlaceholderEngine` (184-735) [1-2]
- `__init__` 187-228 [1]
- `resolve_canonical` 230-233 [1]
- `derive_tag` 235-246 [1]
- `token_id_for` 248-257 [1]
- `_effective_boundary` 259-264 [1]
- `_allow_honorific_slot` 266-269 [1]
- `_context_allows` 271-273 [1]
- `_is_stuttered` 275-287 [1]
- `_check_katakana_boundary` 289-299 [1]
- `substitute` 301-514 [2]
- `verify_and_restore` 516-735 [2]
  - `_replace` 632-638 [2]
  - `_add_audit_id` 673-676 [2]
