# `core/xunity_sync.py` — 897L | 35.7 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:427d655fae8d
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `XUnitySyncManager` [1-2]

## Context
- **Imports:** `__future__`, `hashlib`, `logging`, `os`, `re`, `shutil`, `stat`, `tempfile`, `contextlib`, `time`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.story_files`, `.text_encoding`; 5 deferred
- **Classes (7):**
  - `SyncMatch` L32-40 [1]
  - `BatchSyncTarget` L43-52 [1]
  - `BatchConflictItem` L55-62 [1]
  - `BatchMatchRecord` L65-72 [1]
  - `FileSnapshot` L75-87 [1]
  - `BatchSyncResult` L90-109 [1]
  - `XUnitySyncManager` L288-897 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-432.py.txt`](01_L1-432.py.txt) | 1-432 | 15.5 | module: `_default_backup_path`..`preview_matches` (19) |
| 2 | [`02_L433-897.py.txt`](02_L433-897.py.txt) | 433-897 | 20.3 | XUnitySyncManager: `find_and_update`..`batch_sync` (2) |

## Symbols

### `module`
- `_default_backup_path` 112-127 [1]
- `_iter_safe_txt_files` 130-172 [1]
- `_normcase_path` 175-179 [1]
- `_select_write_newline` 182-192 [1]
- `split_xuat_line` 195-220 [1]
- `escape_xuat_value` 223-243 [1]
  - `_repl` 233-241 [1]
- `_image` 246-256 [1]
- `_discard_stage` 259-266 [1]
- `_stage` 269-278 [1]
- `_publish` 281-285 [1]

### `class SyncMatch` (32-40) [1]

### `class BatchSyncTarget` (43-52) [1]

### `class BatchConflictItem` (55-62) [1]

### `class BatchMatchRecord` (65-72) [1]

### `class FileSnapshot` (75-87) [1]

### `class BatchSyncResult` (90-109) [1]

### `class XUnitySyncManager` (288-897) [1-2]
- `__init__` 294-299 [1]
- `acknowledge_recovery` 301-305 [1]
- `register_jp_key` 307-310 [1]
- `register_jp_keys` 312-315 [1]
- `get_jp_key` 317-321 [1]
- `has_jp_key` 323-325 [1]
- `clear_jp_keys` 327-329 [1]
- `unregister_jp_keys` 331-338 [1]
- `preview_matches` 340-431 [1]
- `find_and_update` 433-557 [2]
- `batch_sync` 559-897 [2]
  - `_scan_file` 635-707 [2]
