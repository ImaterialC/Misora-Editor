# `ui/mixins/chrome.py` — 807L | 40.1 KB | `python_ast` (valid) | Base: `62dec78` | sha256-lf:fd6614f4b4e5
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ChromeMixin` [1-2]

## Context
- **Imports:** `__future__`, `pathlib`, `tkinter`, `typing`, `ui`
- **Classes (2):**
  - `_ReplaceRowProxy` L14-40 [1]
  - `ChromeMixin` L43-807 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-430.py.txt`](01_L1-430.py.txt) | 1-430 | 20.2 | module: `__init__`..`_build_menu` (13) |
| 2 | [`02_L431-807.py.txt`](02_L431-807.py.txt) | 431-807 | 19.9 | ChromeMixin: `_build_search_bar`..`_sync_external_editor_menu` (10) |

## Symbols

### `class _ReplaceRowProxy` (14-40) [1]
- `__init__` 17-18 [1]
- `pack_forget` 20-22 [1]
- `grid_remove` 24-26 [1]
- `pack` 28-30 [1]
- `grid` 32-34 [1]
- `winfo_viewable` 36-37 [1]
- `winfo_manager` 39-40 [1]

### `class ChromeMixin` (43-807) [1-2]
- `set_status` 44-73 [1]
- `_reset_status` 75-86 [1]
- `show_toast` 88-125 [1]
- `_display_toast` 127-183 [1]
- `_dismiss_toast` 185-206 [1]
- `_build_menu` 208-430 [1]
  - `_menu` 221-231 [1]
- `_build_search_bar` 431-605 [2]
- `_show_replace_row` 607-616 [2]
- `_hide_replace_row` 618-627 [2]
- `_sync_debug_menu_states` 629-636 [2]
- `_build_status_bar` 638-689 [2]
- `_sync_recent_files_menu` 691-711 [2]
- `_clear_recent_files` 713-716 [2]
- `_hide_search_bar` 718-758 [2]
- `_sync_edit_menu_states` 760-797 [2]
- `_sync_external_editor_menu` 799-807 [2]
