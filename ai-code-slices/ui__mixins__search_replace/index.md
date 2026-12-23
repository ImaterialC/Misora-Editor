# `ui/mixins/search_replace.py` — 919L | 42.0 KB | `python_ast` (valid) | Base: `eeebbbf` | sha256-lf:c06cb1f95357
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SearchReplaceMixin` [1-2]

## Context
- **Imports:** `__future__`, `os`, `queue`, `re`, `threading`, `pathlib`, `tkinter`, `typing`, `core`, `ui`; 2 deferred
- **Classes:** `SearchReplaceMixin` L53-919 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-415.py.txt`](01_L1-415.py.txt) | 1-415 | 18.7 | module: `_normalized_path_key`..`on_cancel_search` (14) |
| 2 | [`02_L416-919.py.txt`](02_L416-919.py.txt) | 416-919 | 23.2 | SearchReplaceMixin: `_run_background_search`..`_apply_compiled_replacement` (8) |

## Symbols

### `module`
- `_normalized_path_key` 22-28 [1]
- `_fallback_put_queue_cancellable` 31-50 [1]

### `class SearchReplaceMixin` (53-919) [1-2]
- `_resolve_project_search_roots` 56-91 [1]
- `_get_project_display_path` 93-108 [1]
- `_on_folder_path_var_trace` 110-132 [1]
- `_sync_scope_widgets` 134-166 [1]
- `on_browse_scope_path` 168-174 [1]
- `on_browse_project_folder` 176-187 [1]
- `on_show_find` 189-198 [1]
- `on_show_find_in_files` 200-202 [1]
- `on_show_replace` 204-212 [1]
- `on_start_search` 214-388 [1]
- `_reset_search_results_state` 390-400 [1]
- `on_cancel_search` 402-414 [1]
- `_run_background_search` 416-529 [2]
  - `_is_cancelled` 433-434 [2]
  - `_is_cancelled` 436-442 [2]
  - `on_prog` 444-456 [2]
  - `on_err` 458-459 [2]
  - `on_skip_ls` 461-463 [2]
- `_process_search_queue` 531-651 [2]
- `_render_search_results` 653-714 [2]
- `_on_results_click` 716-733 [2]
- `_on_results_step` 735-746 [2]
- `_select_result_index` 748-847 [2]
- `on_clear_search` 849-861 [2]
- `_apply_compiled_replacement` 863-919 [2]
