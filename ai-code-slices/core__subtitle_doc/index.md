# `core/subtitle_doc.py` — 709L | 26.4 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:f35d4e09ee22
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SubtitleDocument` [1-2]

## Context
- **Imports:** `__future__`, `copy`, `hashlib`, `itertools`, `json`, `math`, `re`, `struct`, `collections`, `dataclasses`, `pathlib`, `typing`
- **Classes (6):**
  - `SubtitleBundleMeta` L129-138 [1]
  - `SubtitleRow` L141-177 [1]
  - `SubtitleRowSnapshot` L180-188 [1]
  - `SubtitleLoadSnapshot` L191-197 [1]
  - `RowDiagnostics` L200-210 [1]
  - `SubtitleDocument` L239-673 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-359.py.txt`](01_L1-359.py.txt) | 1-359 | 12.4 | module: `canonical_f32`..`to_typetree` (15) |
| 2 | [`02_L360-709.py.txt`](02_L360-709.py.txt) | 360-709 | 14.0 | SubtitleDocument: `mark_saved_baseline`..`apply_translation_slots` (16) |

## Symbols

### `module`
- `canonical_f32` 68-87 [1]
- `f32_bytes` 90-92 [1]
- `contains_japanese` 95-97 [1]
- `parse_movie_id` 100-108 [1]
- `_validate_text_str` 111-119 [1]
- `_next_uid` 122-123 [1]
- `capture_subtitle_snapshot` 213-233 [1]

### `class SubtitleBundleMeta` (129-138) [1]

### `class SubtitleRow` (141-177) [1]
- prop `duration` 151-153 [1]
- prop `is_non_jp` 155-157 [1]
- prop `char_count` 159-161 [1]
- prop `cps` 163-168 [1]
- `clone` 170-177 [1]

### `class SubtitleRowSnapshot` (180-188) [1]

### `class SubtitleLoadSnapshot` (191-197) [1]

### `class RowDiagnostics` (200-210) [1]

### `class SubtitleDocument` (239-673) [1-2]
- `__init__` 249-263 [1]
- `from_typetree` 265-338 [1]
- `to_typetree` 340-358 [1]
- `mark_saved_baseline` 360-370 [2]
- `_check_index` 375-378 [2]
- `set_row_text` 380-383 [2]
- `set_row_timing` 385-393 [2]
- `restore_row_timing` 395-398 [2]
- `insert_row` 400-421 [2]
- `delete_row` 423-426 [2]
- `sort_by_start_time` 428-430 [2]
- `shift_timings` 432-474 [2]
- `replace_rows` 476-500 [2]
- `_repeat_key_for_row` 505-512 [2]
- `repeat_sibling_indices` 514-525 [2]
- `analyze_row_diagnostics` 527-597 [2]
- `canonical_checkpoint_digest` 599-606 [2]
- `to_translation_slots` 611-629 [2]
- `apply_translation_slots` 631-673 [2]
