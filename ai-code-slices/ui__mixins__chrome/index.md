# `ui/mixins/chrome.py` — 808L | 40.5 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:1674ce28ab32
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ChromeMixin` [1-2]

## Context
- **Imports:** `__future__`, `pathlib`, `tkinter`, `typing`, `ui`
- **Classes (2):**
  - `_ReplaceRowProxy` L15-41 [1]
  - `ChromeMixin` L44-808 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-448.py.txt`](01_L1-448.py.txt) | 1-448 | 21.1 | module: `__init__`..`_build_menu` (13) |
| 2 | [`02_L449-808.py.txt`](02_L449-808.py.txt) | 449-808 | 19.3 | ChromeMixin: `_build_search_bar`..`_sync_external_editor_menu` (10) |

## Symbols

### `class _ReplaceRowProxy` (15-41) [1]
- `__init__` 18-19 [1]
- `pack_forget` 21-23 [1]
- `grid_remove` 25-27 [1]
- `pack` 29-31 [1]
- `grid` 33-35 [1]
- `winfo_viewable` 37-38 [1]
- `winfo_manager` 40-41 [1]

### `class ChromeMixin` (44-808) [1-2]
- `set_status` 45-74 [1]
- `_reset_status` 76-87 [1]
- `show_toast` 89-126 [1]
- `_display_toast` 128-184 [1]
- `_dismiss_toast` 186-207 [1]
- `_build_menu` 209-448 [1]
  - `_menu` 222-232 [1]
- `_build_search_bar` 449-623 [2]
- `_show_replace_row` 625-634 [2]
- `_hide_replace_row` 636-645 [2]
- `_sync_debug_menu_states` 647-654 [2]
- `_build_status_bar` 656-707 [2]
- `_sync_recent_files_menu` 709-729 [2]
- `_clear_recent_files` 731-734 [2]
- `_hide_search_bar` 736-776 [2]
- `_sync_edit_menu_states` 778-798 [2]
- `_sync_external_editor_menu` 800-808 [2]
