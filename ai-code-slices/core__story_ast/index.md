# `core/story_ast.py` — 1272L | 53.8 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:10e8fc770cf8
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `StoryDocument` [2-3]

## Context
- **Imports:** `__future__`, `base64`, `binascii`, `copy`, `itertools`, `re`, `struct`, `unicodedata`, `collections`, `dataclasses`, `typing`
- **Classes (5):**
  - `Record` L238-269 [1]
  - `Seg` L272-276 [1]
  - `BoxSnapshot` L279-313 [1]
  - `Box` L316-354 [1]
  - `StoryDocument` L360-1272 [2-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-359.py.txt`](01_L1-359.py.txt) | 1-359 | 13.0 | module: `_allocate_record_uid`..`__deepcopy__` (18) |
| 2 | [`02_L360-794.py.txt`](02_L360-794.py.txt) | 360-794 | 18.4 | StoryDocument: `__init__`..`inject_box` (12) |
| 3 | [`03_L795-1272.py.txt`](03_L795-1272.py.txt) | 795-1272 | 22.4 | StoryDocument: `_records_from_snapshot`..`to_v2_text` (10) |

## Symbols

### `module`
- `_allocate_record_uid` 84-85 [1]
- `_invert3` 91-96 [1]
- `decode_arg` 99-107 [1]
- `encode_arg` 110-112 [1]
- `game_to_xuat` 118-124 [1]
- `xuat_to_game` 127-132 [1]
- `norm_search` 135-145 [1]
- `escape_arg` 148-187 [1]
- `unescape_arg` 190-228 [1]

### `class Record` (238-269) [1]
- `render_v2` 248-269 [1]

### `class Seg` (272-276) [1]

### `class BoxSnapshot` (279-313) [1]
- `from_box` 294-308 [1]
- prop `clean_text` 310-313 [1]

### `class Box` (316-354) [1]
- prop `text` 326-330 [1]
- prop `clean_text` 332-335 [1]
- prop `raw` 337-340 [1]
- prop `uid` 342-345 [1]
- `snapshot` 347-348 [1]
- `__deepcopy__` 350-354 [1]

### `class StoryDocument` (360-1272) [2-3]
- `__init__` 366-372 [2]
- `_rebuild_boxes` 374-446 [2]
- `actors` 448-454 [2]
- `has_metadata` 456-461 [2]
- `get_metadata` 463-477 [2]
- `set_metadata` 479-517 [2]
- `_get_box_owned_record_indices` 519-536 [2]
- `_get_box_record_span` 538-563 [2]
- `_collapse_duplicate_breakers` 565-582 [2]
- `prune_removed_records` 584-586 [2]
- `set_box_kind` 588-682 [2]
- `inject_box` 684-790 [2]
- `_records_from_snapshot` 795-840 [3]
- `insert_box` 842-923 [3]
- `replace_box` 925-1003 [3]
- `delete_boxes` 1005-1047 [3]
- `move_box` 1049-1115 [3]
- `clone_boxes` 1117-1135 [3]
- `from_binary` 1140-1173 [3]
- `to_binary` 1175-1207 [3]
- `from_v2_text` 1212-1264 [3]
- `to_v2_text` 1266-1272 [3]
