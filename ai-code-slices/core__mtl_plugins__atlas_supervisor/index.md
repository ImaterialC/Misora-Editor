# `core/mtl_plugins/atlas_supervisor.py` — 931L | 34.7 KB | `python_ast` (valid) | Base: `54e2ac4` | sha256-lf:4033deb8e04e
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `collections`, `ctypes`, `json`, `os`, `queue`, `struct`, `subprocess`, `sys`, `threading`, `time`, `pathlib`, `typing`, `core`, `msvcrt`
- **Classes (11):**
  - `RequestCancelledError(ValueError)` L45-46 [1]
  - `_AtlasApplicationError(ValueError)` L49-50 [1]
  - `_SECURITY_ATTRIBUTES(ctypes.Structure)` L169-174 [1]
  - `_STARTUPINFOW(ctypes.Structure)` L176-196 [1]
  - `_STARTUPINFOEXW(ctypes.Structure)` L198-202 [1]
  - `_PROCESS_INFORMATION(ctypes.Structure)` L204-210 [1]
  - `_JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure)` L212-223 [1]
  - (+4 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-415.py.txt`](01_L1-415.py.txt) | 1-415 | 15.0 | module: `_is_reparse_point`..`terminate` (10) |
| 2 | [`02_L416-931.py.txt`](02_L416-931.py.txt) | 416-931 | 19.7 | module: `_spawn_win32_atlas_worker`..`translate_span` (12) |

## Symbols

### `module`
- `_is_reparse_point` 53-61 [1]
- `validate_no_reparse_points` 64-73 [1]
- `inspect_pe32_x86` 76-125 [1]
- `validate_atlas_paths` 128-151 [1]
- `_load_kernel32` 245-320 [1]
- `_spawn_win32_atlas_worker` 416-649 [2]
  - `_safe_close_handle` 452-457 [2]
  - `_kill` 597-609 [2]

### `class RequestCancelledError` (45-46) [1]

### `class _AtlasApplicationError` (49-50) [1]

### `class _SECURITY_ATTRIBUTES` (169-174) [1]

### `class _STARTUPINFOW` (176-196) [1]

### `class _STARTUPINFOEXW` (198-202) [1]

### `class _PROCESS_INFORMATION` (204-210) [1]

### `class _JOBOBJECT_BASIC_LIMIT_INFORMATION` (212-223) [1]

### `class _IO_COUNTERS` (225-233) [1]

### `class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION` (235-243) [1]

### `class _WorkerHandle` (325-413) [1]
- `__init__` 328-362 [1]
- `_read_stdout_loop` 364-376 [1]
- `_read_stderr_loop` 378-394 [1]
- `get_stderr_tail` 396-398 [1]
- `terminate` 400-413 [1]

### `class AtlasSupervisor` (652-931) [2]
- `__init__` 655-673 [2]
- `_cancel_idle_timer_locked` 675-683 [2]
- `_arm_idle_timer_locked` 685-694 [2]
- `_on_idle_timeout` 696-705 [2]
- `_terminate_worker_locked` 707-712 [2]
- `stop_worker` 714-720 [2]
- `shutdown` 722-729 [2]
- `_acquire_slot` 731-754 [2]
- `_release_slot` 756-760 [2]
- `_send_and_wait` 762-810 [2]
- `translate_span` 812-931 [2]
