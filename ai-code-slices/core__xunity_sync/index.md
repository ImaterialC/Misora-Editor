# `core/xunity_sync.py` — 832L | 32.6 KB | `python_ast` (valid) | Base: `e3ea7ed` | sha256-lf:ac42cd67b088
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `XUnitySyncManager` [1-2]

## Context
- **Imports:** `__future__`, `hashlib`, `logging`, `os`, `re`, `shutil`, `time`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.story_files`, `.text_encoding`; 5 deferred
- **Classes (7):**
  - `SyncMatch` L29-37 [1]
  - `BatchSyncTarget` L40-49 [1]
  - `BatchConflictItem` L52-59 [1]
  - `BatchMatchRecord` L62-69 [1]
  - `FileSnapshot` L72-83 [1]
  - `BatchSyncResult` L86-103 [1]
  - `XUnitySyncManager` L239-832 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-376.py.txt`](01_L1-376.py.txt) | 1-376 | 13.1 | module: `_default_backup_path`..`preview_matches` (14) |
| 2 | [`02_L377-832.py.txt`](02_L377-832.py.txt) | 377-832 | 19.5 | XUnitySyncManager: `find_and_update`..`batch_sync` (2) |

## Symbols

### `module`
- `_default_backup_path` 106-121 [1]
- `_iter_safe_txt_files` 124-166 [1]
- `_normcase_path` 169-173 [1]
- `_select_write_newline` 176-186 [1]
- `split_xuat_line` 189-214 [1]
- `escape_xuat_value` 217-236 [1]
  - `_repl` 226-234 [1]

### `class SyncMatch` (29-37) [1]

### `class BatchSyncTarget` (40-49) [1]

### `class BatchConflictItem` (52-59) [1]

### `class BatchMatchRecord` (62-69) [1]

### `class FileSnapshot` (72-83) [1]

### `class BatchSyncResult` (86-103) [1]

### `class XUnitySyncManager` (239-832) [1-2]
- `__init__` 245-249 [1]
- `register_jp_key` 251-254 [1]
- `register_jp_keys` 256-259 [1]
- `get_jp_key` 261-265 [1]
- `has_jp_key` 267-269 [1]
- `clear_jp_keys` 271-273 [1]
- `unregister_jp_keys` 275-282 [1]
- `preview_matches` 284-375 [1]
- `find_and_update` 377-501 [2]
- `batch_sync` 503-832 [2]
  - `_scan_file` 572-643 [2]
