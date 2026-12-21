# `core/xunity_sync.py` — 754L | 29.5 KB | `python_ast` (valid) | Base: `c33e5b4` | sha256-lf:01cd5deeb13f
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `XUnitySyncManager` [1-2]

## Context
- **Imports:** `__future__`, `logging`, `os`, `re`, `shutil`, `time`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.text_encoding`; 5 deferred
- **Classes (7):**
  - `SyncMatch` L26-34 [1]
  - `BatchSyncTarget` L37-46 [1]
  - `BatchConflictItem` L49-56 [1]
  - `BatchMatchRecord` L59-66 [1]
  - `FileSnapshot` L69-79 [1]
  - `BatchSyncResult` L82-98 [1]
  - `XUnitySyncManager` L189-754 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-324.py.txt`](01_L1-324.py.txt) | 1-324 | 11.2 | module: `_default_backup_path`..`preview_matches` (13) |
| 2 | [`02_L325-754.py.txt`](02_L325-754.py.txt) | 325-754 | 18.2 | XUnitySyncManager: `find_and_update`..`batch_sync` (2) |

## Symbols

### `module`
- `_default_backup_path` 101-116 [1]
- `_normcase_path` 119-123 [1]
- `_select_write_newline` 126-136 [1]
- `split_xuat_line` 139-164 [1]
- `escape_xuat_value` 167-186 [1]
  - `_repl` 176-184 [1]

### `class SyncMatch` (26-34) [1]

### `class BatchSyncTarget` (37-46) [1]

### `class BatchConflictItem` (49-56) [1]

### `class BatchMatchRecord` (59-66) [1]

### `class FileSnapshot` (69-79) [1]

### `class BatchSyncResult` (82-98) [1]

### `class XUnitySyncManager` (189-754) [1-2]
- `__init__` 195-199 [1]
- `register_jp_key` 201-204 [1]
- `register_jp_keys` 206-209 [1]
- `get_jp_key` 211-215 [1]
- `has_jp_key` 217-219 [1]
- `clear_jp_keys` 221-223 [1]
- `unregister_jp_keys` 225-232 [1]
- `preview_matches` 234-323 [1]
- `find_and_update` 325-431 [2]
- `batch_sync` 433-754 [2]
  - `_scan_file` 502-567 [2]
