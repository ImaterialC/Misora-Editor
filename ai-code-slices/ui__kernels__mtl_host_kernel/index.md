# `ui/kernels/mtl_host_kernel.py` — 1257L | 55.8 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:79b59b193af5
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `typing`, `ui`; 15 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-439.py.txt`](01_L1-439.py.txt) | 1-439 | 19.2 | module: `_put_queue_cancellable`..`_on_mtl_drawer_apply_engine` (13) |
| 2 | [`02_L440-878.py.txt`](02_L440-878.py.txt) | 440-878 | 19.1 | module: `_cancel_mtl_all_batch`..`_on_mtl_all_script_translate_all` (3) |
| 3 | [`03_L879-1257.py.txt`](03_L879-1257.py.txt) | 879-1257 | 17.5 | module: `_on_mtl_all_script_apply_all`..`on_batch_translate` (4) |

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
- `_on_mtl_all_script_translate_all` 574-876 [2]
  - `ready` 603-613 [2]
  - `_run_one` 719-763 [2]
  - cls `_DaemonMTLPool` 767-833 [2]
    - `__init__` 770-787 [2]
    - `_worker_loop` 789-808 [2]
    - `submit` 810-819 [2]
    - `shutdown` 821-833 [2]
  - `_dispatch_loop` 836-858 [2]
- `_on_mtl_all_script_apply_all` 879-963 [3]
- `on_translate_current_box` 966-1086 [3]
  - `register` 1007-1015 [3]
  - `on_success` 1019-1020 [3]
  - `on_error` 1022-1023 [3]
  - `on_cancel` 1025-1026 [3]
  - `dispatch` 1028-1053 [3]
  - `resolved` 1061-1084 [3]
- `_poll_mtl_queue` 1089-1249 [3]
- `on_batch_translate` 1252-1257 [3]
