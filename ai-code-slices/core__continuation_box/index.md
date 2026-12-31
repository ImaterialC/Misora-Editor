# `core/continuation_box.py` — 722L | 28.9 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:ecdee3774b86
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `time`, `pathlib`, `typing`, `core`; 1 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-370.py.txt`](01_L1-370.py.txt) | 1-370 | 15.6 | module: `is_continuation_record`..`delete_artificial_box` (5) |
| 2 | [`02_L371-722.py.txt`](02_L371-722.py.txt) | 371-722 | 13.2 | module: `_canonical_arg_text`..`merge_artificial_continuation_boxes` (8) |

## Symbols

### `module`
- `is_continuation_record` 42-44 [1]
- `is_artificial_box` 47-56 [1]
- `scan_continuation_hazards` 59-96 [1]
- `insert_continuation_box` 99-251 [1]
- `delete_artificial_box` 254-368 [1]
  - `_surviving_would_merge` 293-320 [1]
  - `_is_empty_tap` 334-335 [1]
- `_canonical_arg_text` 371-375 [2]
- `_sha256_text` 378-379 [2]
- `build_artificial_box_descriptors` 382-437 [2]
- `_load_registry_payload` 440-454 [2]
- `save_artificial_box_registry_entry` 457-495 [2]
- `restore_artificial_box_tags` 498-599 [2]
- `_normalize_merge_breaks` 602-608 [2]
- `merge_artificial_continuation_boxes` 611-706 [2]
