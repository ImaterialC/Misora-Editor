# `ui/mixins/search_replace.py` — 958L | 44.0 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:fda00e8f4189
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SearchReplaceMixin` [1-2]

## Context
- **Imports:** `__future__`, `os`, `queue`, `re`, `threading`, `pathlib`, `tkinter`, `typing`, `core`, `ui`; 4 deferred
- **Classes:** `SearchReplaceMixin` L60-958 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-432.py.txt`](01_L1-432.py.txt) | 1-432 | 19.7 | module: `_normalized_path_key`..`on_cancel_search` (14) |
| 2 | [`02_L433-958.py.txt`](02_L433-958.py.txt) | 433-958 | 24.4 | SearchReplaceMixin: `_run_background_search`..`_apply_compiled_replacement` (8) |

## Symbols

### `module`
- `_normalized_path_key` 29-35 [1]
- `_fallback_put_queue_cancellable` 38-57 [1]

### `class SearchReplaceMixin` (60-958) [1-2]
- `_resolve_project_search_roots` 63-99 [1]
- `_get_project_display_path` 101-110 [1]
- `_on_folder_path_var_trace` 112-134 [1]
- `_sync_scope_widgets` 136-171 [1]
- `on_browse_scope_path` 173-184 [1]
- `on_browse_project_folder` 186-197 [1]
- `on_show_find` 199-209 [1]
- `on_show_find_in_files` 211-213 [1]
- `on_show_replace` 215-224 [1]
- `on_start_search` 226-405 [1]
- `_reset_search_results_state` 407-417 [1]
- `on_cancel_search` 419-431 [1]
- `_run_background_search` 433-546 [2]
  - `_is_cancelled` 450-451 [2]
  - `_is_cancelled` 453-459 [2]
  - `on_prog` 461-473 [2]
  - `on_err` 475-476 [2]
  - `on_skip_ls` 478-480 [2]
- `_process_search_queue` 548-668 [2]
- `_render_search_results` 670-734 [2]
- `_on_results_click` 736-753 [2]
- `_on_results_step` 755-766 [2]
- `_select_result_index` 768-885 [2]
- `on_clear_search` 887-899 [2]
- `_apply_compiled_replacement` 901-958 [2]
