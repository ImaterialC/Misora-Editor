# `ui/kernels/mtl_host_kernel.py` — 1233L | 54.3 KB | `python_ast` (valid) | Base: `e3ea7ed` | sha256-lf:bebb516397e6
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `typing`, `ui`; 15 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-439.py.txt`](01_L1-439.py.txt) | 1-439 | 19.0 | module: `_put_queue_cancellable`..`_on_mtl_drawer_apply_engine` (13) |
| 2 | [`02_L440-864.py.txt`](02_L440-864.py.txt) | 440-864 | 18.3 | module: `_cancel_mtl_all_batch`..`_on_mtl_all_script_translate_all` (3) |
| 3 | [`03_L865-1233.py.txt`](03_L865-1233.py.txt) | 865-1233 | 16.9 | module: `_on_mtl_all_script_apply_all`..`on_batch_translate` (4) |

## Symbols

### `module`
- `_put_queue_cancellable` 10-29 [1]
- `_hash_mtl_source` 32-34 [1]
- `compute_stable_lock_key` 37-39 [1]
- `get_document_stable_locks` 42-56 [1]
- `restore_stable_locks` 59-82 [1]
- `_cancel_mtl_box_requests` 85-105 [1]
- `_remap_locks_and_jp_keys` 108-275 [1]
  - `_box_shell` 198-200 [1]
- `is_box_locked` 278-284 [1]
- `_on_toggle_card_lock` 287-296 [1]
- `on_toggle_lock_current_box` 299-344 [1]
- `_resync_box_indices_from_uids` 347-359 [1]
- `on_open_mtl_settings` 362-364 [1]
- `_on_mtl_drawer_apply_engine` 367-437 [1]
- `_cancel_mtl_all_batch` 440-493 [2]
- `_on_mtl_all_script_apply_selected` 496-571 [2]
- `_on_mtl_all_script_translate_all` 574-862 [2]
  - `ready` 603-613 [2]
  - `_run_one` 719-763 [2]
  - cls `_DaemonMTLPool` 767-829 [2]
    - `__init__` 770-783 [2]
    - `_worker_loop` 785-804 [2]
    - `submit` 806-815 [2]
    - `shutdown` 817-829 [2]
  - `_dispatch_loop` 834-856 [2]
- `_on_mtl_all_script_apply_all` 865-949 [3]
- `on_translate_current_box` 952-1062 [3]
  - `on_success` 1004-1005 [3]
  - `on_error` 1007-1008 [3]
  - `on_cancel` 1010-1011 [3]
  - `dispatch` 1013-1029 [3]
  - `resolved` 1037-1060 [3]
- `_poll_mtl_queue` 1065-1225 [3]
- `on_batch_translate` 1228-1233 [3]
