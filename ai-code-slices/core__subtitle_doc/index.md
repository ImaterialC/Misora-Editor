# `core/subtitle_doc.py` — 702L | 26.0 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:e0968c07adf0
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SubtitleDocument` [1-2]

## Context
- **Imports:** `__future__`, `copy`, `hashlib`, `itertools`, `json`, `math`, `re`, `struct`, `collections`, `dataclasses`, `pathlib`, `typing`
- **Classes (6):**
  - `SubtitleBundleMeta` L127-136 [1]
  - `SubtitleRow` L139-175 [1]
  - `SubtitleRowSnapshot` L178-186 [1]
  - `SubtitleLoadSnapshot` L189-195 [1]
  - `RowDiagnostics` L198-208 [1]
  - `SubtitleDocument` L235-666 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-355.py.txt`](01_L1-355.py.txt) | 1-355 | 12.2 | module: `canonical_f32`..`to_typetree` (15) |
| 2 | [`02_L356-702.py.txt`](02_L356-702.py.txt) | 356-702 | 13.8 | SubtitleDocument: `mark_saved_baseline`..`apply_translation_slots` (16) |

## Symbols

### `module`
- `canonical_f32` 68-85 [1]
- `f32_bytes` 88-90 [1]
- `contains_japanese` 93-95 [1]
- `parse_movie_id` 98-106 [1]
- `_validate_text_str` 109-117 [1]
- `_next_uid` 120-121 [1]
- `capture_subtitle_snapshot` 211-229 [1]

### `class SubtitleBundleMeta` (127-136) [1]

### `class SubtitleRow` (139-175) [1]
- prop `duration` 149-151 [1]
- prop `is_non_jp` 153-155 [1]
- prop `char_count` 157-159 [1]
- prop `cps` 161-166 [1]
- `clone` 168-175 [1]

### `class SubtitleRowSnapshot` (178-186) [1]

### `class SubtitleLoadSnapshot` (189-195) [1]

### `class RowDiagnostics` (198-208) [1]

### `class SubtitleDocument` (235-666) [1-2]
- `__init__` 245-259 [1]
- `from_typetree` 261-334 [1]
- `to_typetree` 336-354 [1]
- `mark_saved_baseline` 356-366 [2]
- `_check_index` 371-374 [2]
- `set_row_text` 376-379 [2]
- `set_row_timing` 381-389 [2]
- `restore_row_timing` 391-395 [2]
- `insert_row` 397-418 [2]
- `delete_row` 420-423 [2]
- `sort_by_start_time` 425-427 [2]
- `shift_timings` 429-471 [2]
- `replace_rows` 473-493 [2]
- `_repeat_key_for_row` 498-505 [2]
- `repeat_sibling_indices` 507-518 [2]
- `analyze_row_diagnostics` 520-590 [2]
- `canonical_checkpoint_digest` 592-599 [2]
- `to_translation_slots` 604-622 [2]
- `apply_translation_slots` 624-666 [2]
