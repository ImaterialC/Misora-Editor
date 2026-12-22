# `ui/mixins/search_replace.py` — 886L | 40.3 KB | `python_ast` (valid) | Base: `b6ebbb6` | sha256-lf:d462c2e13eaa
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SearchReplaceMixin` [1-2]

## Context
- **Imports:** `__future__`, `os`, `queue`, `re`, `threading`, `pathlib`, `tkinter`, `typing`, `core`, `ui`; 1 deferred
- **Classes:** `SearchReplaceMixin` L53-886 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-402.py.txt`](01_L1-402.py.txt) | 1-402 | 17.8 | module: `_normalized_path_key`..`on_cancel_search` (14) |
| 2 | [`02_L403-886.py.txt`](02_L403-886.py.txt) | 403-886 | 22.5 | SearchReplaceMixin: `_run_background_search`..`_apply_compiled_replacement` (8) |

## Symbols

### `module`
- `_normalized_path_key` 22-28 [1]
- `_fallback_put_queue_cancellable` 31-50 [1]

### `class SearchReplaceMixin` (53-886) [1-2]
- `_resolve_project_search_roots` 56-91 [1]
- `_get_project_display_path` 93-108 [1]
- `_on_folder_path_var_trace` 110-132 [1]
- `_sync_scope_widgets` 134-166 [1]
- `on_browse_scope_path` 168-174 [1]
- `on_browse_project_folder` 176-187 [1]
- `on_show_find` 189-198 [1]
- `on_show_find_in_files` 200-202 [1]
- `on_show_replace` 204-212 [1]
- `on_start_search` 214-375 [1]
- `_reset_search_results_state` 377-387 [1]
- `on_cancel_search` 389-401 [1]
- `_run_background_search` 403-496 [2]
  - `_is_cancelled` 419-420 [2]
  - `_is_cancelled` 422-428 [2]
  - `on_prog` 430-442 [2]
  - `on_err` 444-445 [2]
- `_process_search_queue` 498-618 [2]
- `_render_search_results` 620-681 [2]
- `_on_results_click` 683-700 [2]
- `_on_results_step` 702-713 [2]
- `_select_result_index` 715-814 [2]
- `on_clear_search` 816-828 [2]
- `_apply_compiled_replacement` 830-886 [2]
