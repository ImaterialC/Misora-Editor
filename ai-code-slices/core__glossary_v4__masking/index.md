# `core/glossary_v4/masking.py` — 723L | 28.6 KB | `python_ast` (valid) | Base: `62dec78` | sha256-lf:6010456d3dcb
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `GlossaryPlaceholderEngine` [1-2]

## Context
- **Imports:** `__future__`, `collections`, `dataclasses`, `re`, `typing`, `.catalog`, `.validation`
- **Classes (4):**
  - `LedgerItem` L70-80 [1]
  - `SubstituteOutput` L83-89 [1]
  - `IntegrityReport` L92-98 [1]
  - `GlossaryPlaceholderEngine` L180-723 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-295.py.txt`](01_L1-295.py.txt) | 1-295 | 11.5 | module: `_find_all_intervals`..`_check_katakana_boundary` (15) |
| 2 | [`02_L296-723.py.txt`](02_L296-723.py.txt) | 296-723 | 17.1 | GlossaryPlaceholderEngine: `substitute`..`verify_and_restore` (2) |

## Symbols

### `module`
- `_find_all_intervals` 101-112 [1]
- `_overlaps_any` 115-119 [1]
- `_build_shadow_view` 122-141 [1]
- `_shadow_exclude_intervals` 144-159 [1]
- `_compile_avoid_re` 162-167 [1]
- `_avoid_pattern_for_entry` 170-177 [1]

### `class LedgerItem` (70-80) [1]

### `class SubstituteOutput` (83-89) [1]

### `class IntegrityReport` (92-98) [1]

### `class GlossaryPlaceholderEngine` (180-723) [1-2]
- `__init__` 183-223 [1]
- `resolve_canonical` 225-228 [1]
- `derive_tag` 230-241 [1]
- `token_id_for` 243-252 [1]
- `_effective_boundary` 254-259 [1]
- `_allow_honorific_slot` 261-264 [1]
- `_context_allows` 266-268 [1]
- `_is_stuttered` 270-282 [1]
- `_check_katakana_boundary` 284-294 [1]
- `substitute` 296-502 [2]
- `verify_and_restore` 504-723 [2]
  - `_replace` 620-626 [2]
  - `_add_audit_id` 661-664 [2]
