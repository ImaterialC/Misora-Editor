# `core/glossary_plugin/engine.py` — 735L | 31.2 KB | `python_ast` (valid) | Base: `a71f197` | sha256-lf:ee9dbcb5153e
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `GlossaryEngine` [1-2]

## Context
- **Imports:** `__future__`, `collections`, `re`, `typing`, `.guardrails`, `.models`, `.spans`
- **Classes:** `GlossaryEngine` L74-730 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-470.py.txt`](01_L1-470.py.txt) | 1-470 | 19.3 | GlossaryEngine: `__init__`..`substitute` (11) |
| 2 | [`02_L471-735.py.txt`](02_L471-735.py.txt) | 471-735 | 11.9 | GlossaryEngine: `verify_and_restore`..`compute_source_signature` (2) |

## Symbols

### `module`
- `compute_source_signature` 733-735 [2]

### `class GlossaryEngine` (74-730) [1-2]
- `__init__` 77-106 [1]
- `resolve_canonical` 108-111 [1]
- `derive_tag` 113-124 [1]
- `token_id_for` 126-132 [1]
- `_effective_boundary` 134-140 [1]
- `_allow_honorific_slot` 142-146 [1]
- `_context_allows` 148-150 [1]
- `_is_stuttered` 152-164 [1]
- `_check_katakana_boundary` 166-175 [1]
- `_is_gated_occurrence_authorized` 177-194 [1]
- `substitute` 196-469 [1]
  - `_charge_work` 240-246 [1]
- `verify_and_restore` 471-730 [2]
  - `_replace_token` 630-636 [2]
