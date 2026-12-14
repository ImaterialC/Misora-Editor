# `ui/mixins/chrome.py` — 802L | 39.8 KB | `python_ast` (valid) | Base: `6e79650` | sha256-lf:ee15e61e0509
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ChromeMixin` [1-2]

## Context
- **Imports:** `__future__`, `pathlib`, `tkinter`, `typing`, `ui`
- **Classes (2):**
  - `_ReplaceRowProxy` L14-40 [1]
  - `ChromeMixin` L43-802 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-429.py.txt`](01_L1-429.py.txt) | 1-429 | 20.1 | module: `__init__`..`_build_menu` (13) |
| 2 | [`02_L430-802.py.txt`](02_L430-802.py.txt) | 430-802 | 19.6 | ChromeMixin: `_build_search_bar`..`_sync_external_editor_menu` (10) |

## Symbols

### `class _ReplaceRowProxy` (14-40) [1]
- `__init__` 17-18 [1]
- `pack_forget` 20-22 [1]
- `grid_remove` 24-26 [1]
- `pack` 28-30 [1]
- `grid` 32-34 [1]
- `winfo_viewable` 36-37 [1]
- `winfo_manager` 39-40 [1]

### `class ChromeMixin` (43-802) [1-2]
- `set_status` 44-73 [1]
- `_reset_status` 75-86 [1]
- `show_toast` 88-125 [1]
- `_display_toast` 127-183 [1]
- `_dismiss_toast` 185-206 [1]
- `_build_menu` 208-429 [1]
  - `_menu` 221-231 [1]
- `_build_search_bar` 430-604 [2]
- `_show_replace_row` 606-615 [2]
- `_hide_replace_row` 617-626 [2]
- `_sync_debug_menu_states` 628-635 [2]
- `_build_status_bar` 637-688 [2]
- `_sync_recent_files_menu` 690-710 [2]
- `_clear_recent_files` 712-715 [2]
- `_hide_search_bar` 717-754 [2]
- `_sync_edit_menu_states` 756-792 [2]
- `_sync_external_editor_menu` 794-802 [2]
