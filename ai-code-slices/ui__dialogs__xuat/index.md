# `ui/dialogs/xuat.py` — 2561L | 108.5 KB | `python_ast` (valid) | Base: `11d765b` | sha256-lf:a1d1825c4b0f
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ImportFromXUATDialog` [1-3], `XuatCleanupSettingsDialog` [3-4], `XuatCleanupDialog` [4-5]

## Context
- **Imports:** `__future__`, `copy`, `hashlib`, `os`, `queue`, `sys`, `threading`, `tkinter`, `dataclasses`, `datetime`, `pathlib`, `typing`, `assets`, `core`, `ui`
- **Classes (5):**
  - `_XuatBoxSnapshot` L101-106 [1]
  - `_XuatDocSnapshot` L109-138 [1]
  - `ImportFromXUATDialog(tk.Toplevel)` L141-1534 [1-3]
  - `XuatCleanupSettingsDialog(tk.Toplevel)` L1540-1694 [3-4]
  - `XuatCleanupDialog(tk.Toplevel)` L1697-2561 [4-5]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-521.py.txt`](01_L1-521.py.txt) | 1-521 | 20.9 | module: `_resolve_legacy_symbol`..`_make_tristate_group_header` (22) |
| 2 | [`02_L522-1052.py.txt`](02_L522-1052.py.txt) | 522-1052 | 22.6 | ImportFromXUATDialog: `_on_group_select_all`..`_populate_rows` (4) |
| 3 | [`03_L1053-1542.py.txt`](03_L1053-1542.py.txt) | 1053-1542 | 21.6 | ImportFromXUATDialog: `_bind_paired_box_events`..`_on_close` (10) |
| 4 | [`04_L1543-2038.py.txt`](04_L1543-2038.py.txt) | 1543-2038 | 20.9 | XuatCleanupSettingsDialog: `__init__`..`_set_controls_busy` (10) |
| 5 | [`05_L2039-2561.py.txt`](05_L2039-2561.py.txt) | 2039-2561 | 22.6 | XuatCleanupDialog: `_start_async_scan`..`_on_close` (18) |

## Symbols

### `module`
- `_resolve_legacy_symbol` 53-57 [1]
- `_resolve_legacy_callable` 60-63 [1]
- `_fallback_get_box_uid` 66-75 [1]
- `_fallback_make_collision_resistant_backup_path` 78-98 [1]

### `class _XuatBoxSnapshot` (101-106) [1]

### `class _XuatDocSnapshot` (109-138) [1]
- `__init__` 112-135 [1]
- `get_metadata` 137-138 [1]

### `class ImportFromXUATDialog` (141-1534) [1-3]
- `__init__` 149-196 [1]
- `_build_ui` 198-337 [1]
- `_refresh_archive_optout_warning` 339-347 [1]
- `_on_rows_configure` 349-351 [1]
- `_on_canvas_configure` 353-355 [1]
- `_on_outer_mousewheel` 357-360 [1]
- `_on_reload_index` 362-391 [1]
  - `_on_done` 373-386 [1]
- `_get_immutable_jp_key` 393-403 [1]
- `_norm_file_str` 405-412 [1]
- `_get_current_doc_revision` 414-419 [1]
- `_capture_doc_identity` 421-432 [1]
- `_validate_document_identity` 434-451 [1]
- `_bind_mousewheel_recursive` 453-463 [1]
- `_build_section_header` 465-477 [1]
- `_get_group_rows` 479-486 [1]
- `_make_tristate_group_header` 488-520 [1]
- `_on_group_select_all` 522-539 [2]
- `_update_group_header_state` 541-592 [2]
- `_create_paired_box_row` 594-858 [2]
  - `_on_skip_changed` 825-827 [2]
- `_populate_rows` 860-1051 [2]
- `_bind_paired_box_events` 1053-1097 [3]
  - `_on_press` 1055-1062 [3]
  - `_on_drag` 1064-1069 [3]
  - `_on_focus_out` 1071-1073 [3]
  - `_on_wheel` 1075-1082 [3]
  - `_on_shift_wheel` 1084-1091 [3]
- `_step_candidate` 1099-1101 [3]
- `_step_section_candidate` 1103-1119 [3]
- `_select_candidate` 1121-1122 [3]
- `_select_section_candidate` 1124-1152 [3]
- `_apply_conflict_scope` 1154-1174 [3]
- `_set_filter` 1176-1204 [3]
- `_format_box_list` 1206-1210 [3]
- `_on_apply_import` 1212-1505 [3]
- `_on_close` 1507-1534 [3]

### `class XuatCleanupSettingsDialog` (1540-1694) [3-4]
- `__init__` 1543-1573 [4]
- `_build_ui` 1575-1643 [4]
- `_browse_dir` 1645-1652 [4]
- `_reset_default_dir` 1654-1656 [4]
- `_refresh_warning` 1658-1669 [4]
- `_on_save` 1671-1684 [4]
- `_on_close` 1686-1694 [4]

### `class XuatCleanupDialog` (1697-2561) [4-5]
- `__init__` 1702-1778 [4]
- `_build_ui` 1780-2026 [4]
- `_set_controls_busy` 2028-2037 [4]
- `_start_async_scan` 2039-2154 [5]
  - `_mgr_post_prog` 2081-2084 [5]
  - `_on_prog` 2086-2093 [5]
  - `_worker` 2095-2146 [5]
- `_format_scan_progress` 2156-2171 [5]
- `_poll_scan_queue` 2173-2213 [5]
- `_apply_analysis_to_ui` 2215-2244 [5]
- `_populate_candidates` 2246-2264 [5]
- `_insert_treeview_batch` 2266-2297 [5]
- `_toggle_tree_item` 2299-2307 [5]
- `_on_tree_click` 2309-2317 [5]
- `_on_tree_space` 2319-2324 [5]
- `_bulk_select` 2326-2336 [5]
- `_refresh_safety_banner` 2338-2350 [5]
- `_refresh_archive_warning` 2352-2371 [5]
- `_browse_archive_dir` 2373-2380 [5]
- `_on_toggle_applied` 2382-2392 [5]
- `_on_duplicate_scope_changed` 2394-2402 [5]
- `_on_execute_cleanup` 2404-2508 [5]
- `_cancel_async_work` 2510-2538 [5]
- `_on_close` 2540-2561 [5]
