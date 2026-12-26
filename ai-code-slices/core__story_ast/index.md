# `core/story_ast.py` — 1193L | 49.4 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:2c568282fd5e
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `StoryDocument` [2-3]

## Context
- **Imports:** `__future__`, `base64`, `binascii`, `copy`, `itertools`, `re`, `struct`, `unicodedata`, `collections`, `dataclasses`, `typing`
- **Classes (5):**
  - `Record` L226-250 [1]
  - `Seg` L253-257 [1]
  - `BoxSnapshot` L260-290 [1]
  - `Box` L293-329 [1]
  - `StoryDocument` L335-1193 [2-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-334.py.txt`](01_L1-334.py.txt) | 1-334 | 11.9 | module: `_invert3`..`__deepcopy__` (17) |
| 2 | [`02_L335-750.py.txt`](02_L335-750.py.txt) | 335-750 | 17.3 | StoryDocument: `__init__`..`inject_box` (12) |
| 3 | [`03_L751-1193.py.txt`](03_L751-1193.py.txt) | 751-1193 | 20.3 | StoryDocument: `_records_from_snapshot`..`to_v2_text` (10) |

## Symbols

### `module`
- `_invert3` 87-92 [1]
- `decode_arg` 95-103 [1]
- `encode_arg` 106-108 [1]
- `game_to_xuat` 114-120 [1]
- `xuat_to_game` 123-128 [1]
- `norm_search` 131-141 [1]
- `escape_arg` 144-183 [1]
- `unescape_arg` 186-220 [1]

### `class Record` (226-250) [1]
- `render_v2` 234-250 [1]

### `class Seg` (253-257) [1]

### `class BoxSnapshot` (260-290) [1]
- `from_box` 273-285 [1]
- prop `clean_text` 287-290 [1]

### `class Box` (293-329) [1]
- prop `text` 301-305 [1]
- prop `clean_text` 307-310 [1]
- prop `raw` 312-315 [1]
- prop `uid` 317-320 [1]
- `snapshot` 322-323 [1]
- `__deepcopy__` 325-329 [1]

### `class StoryDocument` (335-1193) [2-3]
- `__init__` 341-347 [2]
- `_rebuild_boxes` 349-405 [2]
- `actors` 407-413 [2]
- `has_metadata` 415-420 [2]
- `get_metadata` 422-436 [2]
- `set_metadata` 438-476 [2]
- `_get_box_owned_record_indices` 478-496 [2]
- `_get_box_record_span` 498-520 [2]
- `_collapse_duplicate_breakers` 522-538 [2]
- `prune_removed_records` 540-542 [2]
- `set_box_kind` 544-638 [2]
- `inject_box` 640-746 [2]
- `_records_from_snapshot` 751-782 [3]
- `insert_box` 784-863 [3]
- `replace_box` 865-939 [3]
- `delete_boxes` 941-983 [3]
- `move_box` 985-1046 [3]
- `clone_boxes` 1048-1066 [3]
- `from_binary` 1071-1104 [3]
- `to_binary` 1106-1134 [3]
- `from_v2_text` 1139-1185 [3]
- `to_v2_text` 1187-1193 [3]
