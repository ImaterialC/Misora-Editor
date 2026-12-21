# `core/mecab/supervisor.py` — 1506L | 56.2 KB | `python_ast` (valid) | Base: `a71f197` | sha256-lf:940f904ee63b
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `collections`, `ctypes`, `dataclasses`, `os`, `queue`, `struct`, `subprocess`, `sys`, `threading`, `time`, `pathlib`, `typing`, `core`, `msvcrt`
- **Classes (11):**
  - `RequestCancelledError(ValueError)` L63-64 [1]
  - `MecabProbeMetadata` L67-73 [1]
  - `_SECURITY_ATTRIBUTES(ctypes.Structure)` L416-421 [1]
  - `_STARTUPINFOW(ctypes.Structure)` L423-443 [1]
  - `_STARTUPINFOEXW(ctypes.Structure)` L445-449 [1]
  - `_PROCESS_INFORMATION(ctypes.Structure)` L451-457 [1]
  - `_JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure)` L459-470 [1]
  - (+4 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-577.py.txt`](01_L1-577.py.txt) | 1-577 | 21.8 | module: `normalize_mecab_charset`..`_load_kernel32` (10) |
| 2 | [`02_L578-1040.py.txt`](02_L578-1040.py.txt) | 578-1040 | 15.8 | module: `__init__`..`_spawn_win32_mecab_worker` (9) |
| 3 | [`03_L1041-1506.py.txt`](03_L1041-1506.py.txt) | 1041-1506 | 18.6 | module: `_spawn_win32_mecab_probe`..`tokenize_line` (16) |

## Symbols

### `module`
- `normalize_mecab_charset` 76-85 [1]
- `_is_reparse_point` 88-96 [1]
- `_split_raw_path_parts` 99-113 [1]
- `_validate_win32_local_drive_path` 116-126 [1]
- `validate_raw_user_path_no_reparse` 129-158 [1]
- `validate_resolved_path_with_dotdot_no_reparse` 161-211 [1]
- `inspect_pe_binary` 214-269 [1]
- `validate_mecab_paths` 272-320 [1]
- `parse_probe_output` 323-395 [1]
- `_load_kernel32` 492-573 [1]
- `_spawn_win32_process` 738-1014 [2]
  - `_safe_close_handle` 775-780 [2]
  - `_wait_exit` 924-955 [2]
  - `_kill` 957-971 [2]
- `_spawn_win32_mecab_worker` 1017-1038 [2]
- `_spawn_win32_mecab_probe` 1041-1059 [3]

### `class RequestCancelledError` (63-64) [1]

### `class MecabProbeMetadata` (67-73) [1]

### `class _SECURITY_ATTRIBUTES` (416-421) [1]

### `class _STARTUPINFOW` (423-443) [1]

### `class _STARTUPINFOEXW` (445-449) [1]

### `class _PROCESS_INFORMATION` (451-457) [1]

### `class _JOBOBJECT_BASIC_LIMIT_INFORMATION` (459-470) [1]

### `class _IO_COUNTERS` (472-480) [1]

### `class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION` (482-490) [1]

### `class _WorkerHandle` (578-735) [2]
- `__init__` 585-628 [2]
- `_read_stdout_loop` 630-668 [2]
- `_read_stderr_loop` 670-691 [2]
- `get_stderr_tail` 693-696 [2]
- `close_stdin` 698-705 [2]
- `wait_exit` 707-717 [2]
- `terminate` 719-735 [2]

### `class MecabSupervisor` (1062-1506) [3]
- `__init__` 1065-1083 [3]
- `_cancel_idle_timer_locked` 1085-1093 [3]
- `_arm_idle_timer_locked` 1095-1104 [3]
- `_on_idle_timeout` 1106-1115 [3]
- `_detach_active_locked` 1117-1124 [3]
- `stop_worker` 1126-1134 [3]
- `shutdown` 1136-1145 [3]
- `_acquire_slot` 1147-1170 [3]
- `_release_slot` 1172-1176 [3]
- `_run_probe_locked_slot` 1178-1260 [3]
- `probe_dictionary_metadata` 1262-1284 [3]
- `_ensure_worker_in_slot` 1286-1350 [3]
- `ensure_worker_ready` 1352-1378 [3]
- `_evict_worker` 1380-1385 [3]
- `tokenize_line` 1387-1506 [3]
