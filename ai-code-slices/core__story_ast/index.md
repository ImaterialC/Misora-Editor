# `core/story_ast.py` — 1221L | 51.1 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:f8e2409fa3f6
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `StoryDocument` [2-3]

## Context
- **Imports:** `__future__`, `base64`, `binascii`, `copy`, `itertools`, `re`, `struct`, `unicodedata`, `collections`, `dataclasses`, `typing`
- **Classes (5):**
  - `Record` L230-254 [1]
  - `Seg` L257-261 [1]
  - `BoxSnapshot` L264-294 [1]
  - `Box` L297-334 [1]
  - `StoryDocument` L340-1221 [2-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-339.py.txt`](01_L1-339.py.txt) | 1-339 | 12.1 | module: `_invert3`..`__deepcopy__` (17) |
| 2 | [`02_L340-763.py.txt`](02_L340-763.py.txt) | 340-763 | 17.8 | StoryDocument: `__init__`..`inject_box` (12) |
| 3 | [`03_L764-1221.py.txt`](03_L764-1221.py.txt) | 764-1221 | 21.2 | StoryDocument: `_records_from_snapshot`..`to_v2_text` (10) |

## Symbols

### `module`
- `_invert3` 87-92 [1]
- `decode_arg` 95-103 [1]
- `encode_arg` 106-108 [1]
- `game_to_xuat` 114-120 [1]
- `xuat_to_game` 123-128 [1]
- `norm_search` 131-141 [1]
- `escape_arg` 144-183 [1]
- `unescape_arg` 186-224 [1]

### `class Record` (230-254) [1]
- `render_v2` 238-254 [1]

### `class Seg` (257-261) [1]

### `class BoxSnapshot` (264-294) [1]
- `from_box` 277-289 [1]
- prop `clean_text` 291-294 [1]

### `class Box` (297-334) [1]
- prop `text` 306-310 [1]
- prop `clean_text` 312-315 [1]
- prop `raw` 317-320 [1]
- prop `uid` 322-325 [1]
- `snapshot` 327-328 [1]
- `__deepcopy__` 330-334 [1]

### `class StoryDocument` (340-1221) [2-3]
- `__init__` 346-352 [2]
- `_rebuild_boxes` 354-418 [2]
- `actors` 420-426 [2]
- `has_metadata` 428-433 [2]
- `get_metadata` 435-449 [2]
- `set_metadata` 451-489 [2]
- `_get_box_owned_record_indices` 491-508 [2]
- `_get_box_record_span` 510-532 [2]
- `_collapse_duplicate_breakers` 534-551 [2]
- `prune_removed_records` 553-555 [2]
- `set_box_kind` 557-651 [2]
- `inject_box` 653-759 [2]
- `_records_from_snapshot` 764-802 [3]
- `insert_box` 804-884 [3]
- `replace_box` 886-960 [3]
- `delete_boxes` 962-1004 [3]
- `move_box` 1006-1072 [3]
- `clone_boxes` 1074-1092 [3]
- `from_binary` 1097-1130 [3]
- `to_binary` 1132-1160 [3]
- `from_v2_text` 1165-1213 [3]
- `to_v2_text` 1215-1221 [3]
