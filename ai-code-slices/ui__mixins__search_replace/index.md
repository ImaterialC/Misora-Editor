# `ui/mixins/search_replace.py` — 952L | 43.7 KB | `python_ast` (valid) | Base: `4f6d128` | sha256-lf:4945b4de60f0
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SearchReplaceMixin` [1-2]

## Context
- **Imports:** `__future__`, `os`, `queue`, `re`, `threading`, `pathlib`, `tkinter`, `typing`, `core`, `ui`; 3 deferred
- **Classes:** `SearchReplaceMixin` L60-952 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-430.py.txt`](01_L1-430.py.txt) | 1-430 | 19.5 | module: `_normalized_path_key`..`on_cancel_search` (14) |
| 2 | [`02_L431-952.py.txt`](02_L431-952.py.txt) | 431-952 | 24.2 | SearchReplaceMixin: `_run_background_search`..`_apply_compiled_replacement` (8) |

## Symbols

### `module`
- `_normalized_path_key` 29-35 [1]
- `_fallback_put_queue_cancellable` 38-57 [1]

### `class SearchReplaceMixin` (60-952) [1-2]
- `_resolve_project_search_roots` 63-99 [1]
- `_get_project_display_path` 101-110 [1]
- `_on_folder_path_var_trace` 112-134 [1]
- `_sync_scope_widgets` 136-171 [1]
- `on_browse_scope_path` 173-184 [1]
- `on_browse_project_folder` 186-197 [1]
- `on_show_find` 199-209 [1]
- `on_show_find_in_files` 211-213 [1]
- `on_show_replace` 215-224 [1]
- `on_start_search` 226-403 [1]
- `_reset_search_results_state` 405-415 [1]
- `on_cancel_search` 417-429 [1]
- `_run_background_search` 431-544 [2]
  - `_is_cancelled` 448-449 [2]
  - `_is_cancelled` 451-457 [2]
  - `on_prog` 459-471 [2]
  - `on_err` 473-474 [2]
  - `on_skip_ls` 476-478 [2]
- `_process_search_queue` 546-666 [2]
- `_render_search_results` 668-732 [2]
- `_on_results_click` 734-751 [2]
- `_on_results_step` 753-764 [2]
- `_select_result_index` 766-879 [2]
- `on_clear_search` 881-893 [2]
- `_apply_compiled_replacement` 895-952 [2]
