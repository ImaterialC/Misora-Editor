# `ui/dialogs/xuat_cleanup_dialog.py` — 1068L | 44.9 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:b913aa42dcec
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `XuatCleanupDialog` [1-2]

## Context
- **Imports:** `__future__`, `queue`, `threading`, `tkinter`, `pathlib`, `typing`, `assets`, `core`, `ui`, `.xuat_snapshots`
- **Classes (2):**
  - `XuatCleanupSettingsDialog(tk.Toplevel)` L47-201 [1]
  - `XuatCleanupDialog(tk.Toplevel)` L204-1068 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-534.py.txt`](01_L1-534.py.txt) | 1-534 | 21.7 | module: `__init__`..`_build_ui` (9) |
| 2 | [`02_L535-1068.py.txt`](02_L535-1068.py.txt) | 535-1068 | 23.1 | XuatCleanupDialog: `_set_controls_busy`..`_on_close` (19) |

## Symbols

### `class XuatCleanupSettingsDialog` (47-201) [1]
- `__init__` 50-80 [1]
- `_build_ui` 82-150 [1]
- `_browse_dir` 152-159 [1]
- `_reset_default_dir` 161-163 [1]
- `_refresh_warning` 165-176 [1]
- `_on_save` 178-191 [1]
- `_on_close` 193-201 [1]

### `class XuatCleanupDialog` (204-1068) [1-2]
- `__init__` 209-285 [1]
- `_build_ui` 287-533 [1]
- `_set_controls_busy` 535-544 [2]
- `_start_async_scan` 546-661 [2]
  - `_mgr_post_prog` 588-591 [2]
  - `_on_prog` 593-600 [2]
  - `_worker` 602-653 [2]
- `_format_scan_progress` 663-678 [2]
- `_poll_scan_queue` 680-720 [2]
- `_apply_analysis_to_ui` 722-751 [2]
- `_populate_candidates` 753-771 [2]
- `_insert_treeview_batch` 773-804 [2]
- `_toggle_tree_item` 806-814 [2]
- `_on_tree_click` 816-824 [2]
- `_on_tree_space` 826-831 [2]
- `_bulk_select` 833-843 [2]
- `_refresh_safety_banner` 845-857 [2]
- `_refresh_archive_warning` 859-878 [2]
- `_browse_archive_dir` 880-887 [2]
- `_on_toggle_applied` 889-899 [2]
- `_on_duplicate_scope_changed` 901-909 [2]
- `_on_execute_cleanup` 911-1015 [2]
- `_cancel_async_work` 1017-1045 [2]
- `_on_close` 1047-1068 [2]
