# `ui/mixins/search_replace.py` — 931L | 42.6 KB | `python_ast` (valid) | Base: `bd9856d` | sha256-lf:1ef419277f1b
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SearchReplaceMixin` [1-2]

## Context
- **Imports:** `__future__`, `os`, `queue`, `re`, `threading`, `pathlib`, `tkinter`, `typing`, `core`, `ui`; 3 deferred
- **Classes:** `SearchReplaceMixin` L53-931 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-420.py.txt`](01_L1-420.py.txt) | 1-420 | 19.1 | module: `_normalized_path_key`..`on_cancel_search` (14) |
| 2 | [`02_L421-931.py.txt`](02_L421-931.py.txt) | 421-931 | 23.5 | SearchReplaceMixin: `_run_background_search`..`_apply_compiled_replacement` (8) |

## Symbols

### `module`
- `_normalized_path_key` 22-28 [1]
- `_fallback_put_queue_cancellable` 31-50 [1]

### `class SearchReplaceMixin` (53-931) [1-2]
- `_resolve_project_search_roots` 56-91 [1]
- `_get_project_display_path` 93-108 [1]
- `_on_folder_path_var_trace` 110-132 [1]
- `_sync_scope_widgets` 134-166 [1]
- `on_browse_scope_path` 168-174 [1]
- `on_browse_project_folder` 176-187 [1]
- `on_show_find` 189-198 [1]
- `on_show_find_in_files` 200-202 [1]
- `on_show_replace` 204-212 [1]
- `on_start_search` 214-393 [1]
- `_reset_search_results_state` 395-405 [1]
- `on_cancel_search` 407-419 [1]
- `_run_background_search` 421-534 [2]
  - `_is_cancelled` 438-439 [2]
  - `_is_cancelled` 441-447 [2]
  - `on_prog` 449-461 [2]
  - `on_err` 463-464 [2]
  - `on_skip_ls` 466-468 [2]
- `_process_search_queue` 536-656 [2]
- `_render_search_results` 658-719 [2]
- `_on_results_click` 721-738 [2]
- `_on_results_step` 740-751 [2]
- `_select_result_index` 753-859 [2]
- `on_clear_search` 861-873 [2]
- `_apply_compiled_replacement` 875-931 [2]
