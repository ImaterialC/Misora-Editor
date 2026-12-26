# `core/xunity_sync.py` — 830L | 32.5 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:9c2d3f224115
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `XUnitySyncManager` [1-2]

## Context
- **Imports:** `__future__`, `hashlib`, `logging`, `os`, `re`, `shutil`, `time`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.story_files`, `.text_encoding`; 5 deferred
- **Classes (7):**
  - `SyncMatch` L29-37 [1]
  - `BatchSyncTarget` L40-49 [1]
  - `BatchConflictItem` L52-59 [1]
  - `BatchMatchRecord` L62-69 [1]
  - `FileSnapshot` L72-83 [1]
  - `BatchSyncResult` L86-102 [1]
  - `XUnitySyncManager` L238-830 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-375.py.txt`](01_L1-375.py.txt) | 1-375 | 13.1 | module: `_default_backup_path`..`preview_matches` (14) |
| 2 | [`02_L376-830.py.txt`](02_L376-830.py.txt) | 376-830 | 19.4 | XUnitySyncManager: `find_and_update`..`batch_sync` (2) |

## Symbols

### `module`
- `_default_backup_path` 105-120 [1]
- `_iter_safe_txt_files` 123-165 [1]
- `_normcase_path` 168-172 [1]
- `_select_write_newline` 175-185 [1]
- `split_xuat_line` 188-213 [1]
- `escape_xuat_value` 216-235 [1]
  - `_repl` 225-233 [1]

### `class SyncMatch` (29-37) [1]

### `class BatchSyncTarget` (40-49) [1]

### `class BatchConflictItem` (52-59) [1]

### `class BatchMatchRecord` (62-69) [1]

### `class FileSnapshot` (72-83) [1]

### `class BatchSyncResult` (86-102) [1]

### `class XUnitySyncManager` (238-830) [1-2]
- `__init__` 244-248 [1]
- `register_jp_key` 250-253 [1]
- `register_jp_keys` 255-258 [1]
- `get_jp_key` 260-264 [1]
- `has_jp_key` 266-268 [1]
- `clear_jp_keys` 270-272 [1]
- `unregister_jp_keys` 274-281 [1]
- `preview_matches` 283-374 [1]
- `find_and_update` 376-500 [2]
- `batch_sync` 502-830 [2]
  - `_scan_file` 571-642 [2]
