# `core/mecab/supervisor.py` — 1043L | 40.0 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:88cc07978052
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `collections`, `dataclasses`, `os`, `queue`, `sys`, `threading`, `time`, `pathlib`, `typing`, `core`
- **Classes (4):**
  - `RequestCancelledError(ValueError)` L61-62 [1]
  - `MecabProbeMetadata` L65-71 [1]
  - `_WorkerHandle` L335-492 [1]
  - `MecabSupervisor` L599-1043 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-494.py.txt`](01_L1-494.py.txt) | 1-494 | 18.6 | module: `normalize_mecab_charset`..`terminate` (15) |
| 2 | [`02_L495-1043.py.txt`](02_L495-1043.py.txt) | 495-1043 | 21.5 | module: `_spawn_win32_process`..`tokenize_line` (18) |

## Symbols

### `module`
- `normalize_mecab_charset` 74-83 [1]
- `_split_raw_path_parts` 86-100 [1]
- `_validate_win32_local_drive_path` 103-113 [1]
- `validate_raw_user_path_no_reparse` 116-145 [1]
- `validate_resolved_path_with_dotdot_no_reparse` 148-198 [1]
- `inspect_pe_binary` 201-206 [1]
- `validate_mecab_paths` 209-257 [1]
- `parse_probe_output` 260-332 [1]
- `_spawn_win32_process` 495-551 [2]
  - `attach` 510-545 [2]
    - `_wait_exit` 511-532 [2]
- `_spawn_win32_mecab_worker` 554-575 [2]
- `_spawn_win32_mecab_probe` 578-596 [2]

### `class RequestCancelledError` (61-62) [1]

### `class MecabProbeMetadata` (65-71) [1]

### `class _WorkerHandle` (335-492) [1]
- `__init__` 342-385 [1]
- `_read_stdout_loop` 387-425 [1]
- `_read_stderr_loop` 427-448 [1]
- `get_stderr_tail` 450-453 [1]
- `close_stdin` 455-462 [1]
- `wait_exit` 464-474 [1]
- `terminate` 476-492 [1]

### `class MecabSupervisor` (599-1043) [2]
- `__init__` 602-620 [2]
- `_cancel_idle_timer_locked` 622-630 [2]
- `_arm_idle_timer_locked` 632-641 [2]
- `_on_idle_timeout` 643-652 [2]
- `_detach_active_locked` 654-661 [2]
- `stop_worker` 663-671 [2]
- `shutdown` 673-682 [2]
- `_acquire_slot` 684-707 [2]
- `_release_slot` 709-713 [2]
- `_run_probe_locked_slot` 715-797 [2]
- `probe_dictionary_metadata` 799-821 [2]
- `_ensure_worker_in_slot` 823-887 [2]
- `ensure_worker_ready` 889-915 [2]
- `_evict_worker` 917-922 [2]
- `tokenize_line` 924-1043 [2]
