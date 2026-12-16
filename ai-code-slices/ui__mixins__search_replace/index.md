# `ui/mixins/search_replace.py` — 880L | 40.1 KB | `python_ast` (valid) | Base: `393ef04` | sha256-lf:5d0b1aba956c
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `SearchReplaceMixin` [1-2]

## Context
- **Imports:** `__future__`, `os`, `queue`, `re`, `threading`, `pathlib`, `tkinter`, `typing`, `core`, `ui`; 1 deferred
- **Classes:** `SearchReplaceMixin` L53-880 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-401.py.txt`](01_L1-401.py.txt) | 1-401 | 17.8 | module: `_normalized_path_key`..`on_cancel_search` (14) |
| 2 | [`02_L402-880.py.txt`](02_L402-880.py.txt) | 402-880 | 22.3 | SearchReplaceMixin: `_run_background_search`..`_apply_compiled_replacement` (8) |

## Symbols

### `module`
- `_normalized_path_key` 22-28 [1]
- `_fallback_put_queue_cancellable` 31-50 [1]

### `class SearchReplaceMixin` (53-880) [1-2]
- `_resolve_project_search_roots` 56-91 [1]
- `_get_project_display_path` 93-108 [1]
- `_on_folder_path_var_trace` 110-132 [1]
- `_sync_scope_widgets` 134-166 [1]
- `on_browse_scope_path` 168-174 [1]
- `on_browse_project_folder` 176-187 [1]
- `on_show_find` 189-198 [1]
- `on_show_find_in_files` 200-202 [1]
- `on_show_replace` 204-212 [1]
- `on_start_search` 214-374 [1]
- `_reset_search_results_state` 376-386 [1]
- `on_cancel_search` 388-400 [1]
- `_run_background_search` 402-495 [2]
  - `_is_cancelled` 418-419 [2]
  - `_is_cancelled` 421-427 [2]
  - `on_prog` 429-441 [2]
  - `on_err` 443-444 [2]
- `_process_search_queue` 497-617 [2]
- `_render_search_results` 619-680 [2]
- `_on_results_click` 682-699 [2]
- `_on_results_step` 701-712 [2]
- `_select_result_index` 714-812 [2]
- `on_clear_search` 814-822 [2]
- `_apply_compiled_replacement` 824-880 [2]
