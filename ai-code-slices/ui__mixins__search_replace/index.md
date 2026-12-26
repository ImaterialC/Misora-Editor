# `ui/mixins/search_replace.py` — 938L | 42.8 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:fdb0f02eb83b
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SearchReplaceMixin` [1-2]

## Context
- **Imports:** `__future__`, `os`, `queue`, `re`, `threading`, `pathlib`, `tkinter`, `typing`, `core`, `ui`; 3 deferred
- **Classes:** `SearchReplaceMixin` L58-938 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-426.py.txt`](01_L1-426.py.txt) | 1-426 | 19.2 | module: `_normalized_path_key`..`on_cancel_search` (14) |
| 2 | [`02_L427-938.py.txt`](02_L427-938.py.txt) | 427-938 | 23.6 | SearchReplaceMixin: `_run_background_search`..`_apply_compiled_replacement` (8) |

## Symbols

### `module`
- `_normalized_path_key` 27-33 [1]
- `_fallback_put_queue_cancellable` 36-55 [1]

### `class SearchReplaceMixin` (58-938) [1-2]
- `_resolve_project_search_roots` 61-96 [1]
- `_get_project_display_path` 98-113 [1]
- `_on_folder_path_var_trace` 115-137 [1]
- `_sync_scope_widgets` 139-171 [1]
- `on_browse_scope_path` 173-179 [1]
- `on_browse_project_folder` 181-192 [1]
- `on_show_find` 194-203 [1]
- `on_show_find_in_files` 205-207 [1]
- `on_show_replace` 209-217 [1]
- `on_start_search` 219-399 [1]
- `_reset_search_results_state` 401-411 [1]
- `on_cancel_search` 413-425 [1]
- `_run_background_search` 427-540 [2]
  - `_is_cancelled` 444-445 [2]
  - `_is_cancelled` 447-453 [2]
  - `on_prog` 455-467 [2]
  - `on_err` 469-470 [2]
  - `on_skip_ls` 472-474 [2]
- `_process_search_queue` 542-662 [2]
- `_render_search_results` 664-725 [2]
- `_on_results_click` 727-744 [2]
- `_on_results_step` 746-757 [2]
- `_select_result_index` 759-865 [2]
- `on_clear_search` 867-879 [2]
- `_apply_compiled_replacement` 881-938 [2]
