# `core/story_ast.py` — 1144L | 47.3 KB | `python_ast` (valid) | Base: `62dec78` | sha256-lf:e1058c7b83cb
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `StoryDocument` [1-2]

## Context
- **Imports:** `__future__`, `base64`, `binascii`, `copy`, `itertools`, `re`, `struct`, `unicodedata`, `collections`, `dataclasses`, `typing`
- **Classes (5):**
  - `Record` L225-249 [1]
  - `Seg` L252-256 [1]
  - `BoxSnapshot` L259-289 [1]
  - `Box` L292-328 [1]
  - `StoryDocument` L334-1144 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-538.py.txt`](01_L1-538.py.txt) | 1-538 | 20.2 | module: `_invert3`..`prune_removed_records` (27) |
| 2 | [`02_L539-1144.py.txt`](02_L539-1144.py.txt) | 539-1144 | 27.0 | StoryDocument: `set_box_kind`..`to_v2_text` (12) |

## Symbols

### `module`
- `_invert3` 85-90 [1]
- `decode_arg` 93-100 [1]
- `encode_arg` 103-105 [1]
- `game_to_xuat` 111-117 [1]
- `xuat_to_game` 120-127 [1]
- `norm_search` 130-140 [1]
- `escape_arg` 143-182 [1]
- `unescape_arg` 185-219 [1]

### `class Record` (225-249) [1]
- `render_v2` 233-249 [1]

### `class Seg` (252-256) [1]

### `class BoxSnapshot` (259-289) [1]
- `from_box` 272-284 [1]
- prop `clean_text` 286-289 [1]

### `class Box` (292-328) [1]
- prop `text` 300-304 [1]
- prop `clean_text` 306-309 [1]
- prop `raw` 311-314 [1]
- prop `uid` 316-319 [1]
- `snapshot` 321-322 [1]
- `__deepcopy__` 324-328 [1]

### `class StoryDocument` (334-1144) [1-2]
- `__init__` 340-346 [1]
- `_rebuild_boxes` 348-400 [1]
- `actors` 402-408 [1]
- `has_metadata` 410-415 [1]
- `get_metadata` 417-431 [1]
- `set_metadata` 433-471 [1]
- `_get_box_owned_record_indices` 473-491 [1]
- `_get_box_record_span` 493-515 [1]
- `_collapse_duplicate_breakers` 517-533 [1]
- `prune_removed_records` 535-537 [1]
- `set_box_kind` 539-633 [2]
- `inject_box` 635-724 [2]
- `_records_from_snapshot` 729-760 [2]
- `insert_box` 762-814 [2]
- `replace_box` 816-890 [2]
- `delete_boxes` 892-934 [2]
- `move_box` 936-997 [2]
- `clone_boxes` 999-1017 [2]
- `from_binary` 1022-1055 [2]
- `to_binary` 1057-1085 [2]
- `from_v2_text` 1090-1136 [2]
- `to_v2_text` 1138-1144 [2]

## Warnings
- Part 2 keeps a complete structural span at 606 lines (6 above the 600-line target; within the 10% semantic allowance). Byte and token limits remain enforced.
