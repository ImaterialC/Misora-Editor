# `core/mtl_plugins/atlas_supervisor.py` — 888L | 35.2 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:f0579c198a78
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `collections`, `json`, `os`, `queue`, `subprocess`, `sys`, `threading`, `time`, `pathlib`, `typing`, `core`; 1 deferred
- **Classes (4):**
  - `RequestCancelledError(ValueError)` L48-49 [1]
  - `_AtlasApplicationError(ValueError)` L52-53 [1]
  - `_WorkerHandle` L102-206 [1]
  - `AtlasSupervisor` L240-519 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-521.py.txt`](01_L1-521.py.txt) | 1-521 | 20.3 | module: `validate_no_reparse_points`..`translate_span` (20) |
| 2 | [`02_L522-888.py.txt`](02_L522-888.py.txt) | 522-888 | 14.9 | module: `_strip_outer_quotes`..`detect_atlas_candidates` (8) |

## Symbols

### `module`
- `validate_no_reparse_points` 56-65 [1]
- `inspect_pe32_x86` 68-73 [1]
- `validate_atlas_paths` 76-99 [1]
- `_spawn_win32_atlas_worker` 209-237 [1]
  - `attach` 223-232 [1]
- `_strip_outer_quotes` 522-526 [2]
- `_is_safe_local_abs_path` 529-542 [2]
- `_precheck_inline_path` 545-562 [2]
- `_is_dir_reparse_safe` 565-578 [2]
- `normalize_atlas_python_path` 581-596 [2]
- `validate_atlas_draft_inline` 599-635 [2]
- `_norm_dedup_key` 638-639 [2]
- `detect_atlas_candidates` 642-888 [2]
  - `_expand_str` 653-656 [2]
  - `_read_reg_python_keys` 658-689 [2]
  - `_read_reg_atlas_path` 788-800 [2]
  - `_read_reg_uninstall_atlas` 802-833 [2]

### `class RequestCancelledError` (48-49) [1]

### `class _AtlasApplicationError` (52-53) [1]

### `class _WorkerHandle` (102-206) [1]
- `__init__` 105-140 [1]
- `_read_stdout_loop` 142-159 [1]
- `_read_stderr_loop` 161-182 [1]
- `get_stderr_tail` 184-186 [1]
- `terminate` 188-206 [1]

### `class AtlasSupervisor` (240-519) [1]
- `__init__` 243-261 [1]
- `_cancel_idle_timer_locked` 263-271 [1]
- `_arm_idle_timer_locked` 273-282 [1]
- `_on_idle_timeout` 284-293 [1]
- `_terminate_worker_locked` 295-300 [1]
- `stop_worker` 302-308 [1]
- `shutdown` 310-317 [1]
- `_acquire_slot` 319-342 [1]
- `_release_slot` 344-348 [1]
- `_send_and_wait` 350-398 [1]
- `translate_span` 400-519 [1]
