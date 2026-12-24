# `ui/mixins/all_script_view.py` — 1755L | 80.3 KB | `python_ast` (valid) | Base: `8a9026c` | sha256-lf:6b8add817210
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AllScriptViewMixin` [2-4]

## Context
- **Imports:** `__future__`, `math`, `tkinter`, `typing`, `core`, `ui`; 1 deferred
- **Classes (4):**
  - `_CardBoolState` L134-146 [1]
  - `_AllScriptPoolCard(tk.Frame)` L149-349 [1]
  - `_AllScriptBox0Card(tk.Frame)` L352-522 [2]
  - `AllScriptViewMixin` L525-1755 [2-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-351.py.txt`](01_L1-351.py.txt) | 1-351 | 14.7 | module: `_format_box0_meta_header`..`_cleanup_card` (10) |
| 2 | [`02_L352-814.py.txt`](02_L352-814.py.txt) | 352-814 | 20.1 | module: `__init__`..`_recompute_as_pool_for_height` (19) |
| 3 | [`03_L815-1268.py.txt`](03_L815-1268.py.txt) | 815-1268 | 22.8 | AllScriptViewMixin: `_on_as_viewport_resized`..`_update_as_scrollbar_thumb` (15) |
| 4 | [`04_L1269-1755.py.txt`](04_L1269-1755.py.txt) | 1269-1755 | 22.6 | AllScriptViewMixin: `_layout_as_visible_cards`..`_highlight_continuous_matches` (24) |

## Symbols

### `module`
- `_format_box0_meta_header` 21-27 [1]
- `_sync_box0_meta_widget_height` 30-61 [1]
- `_set_box0_meta_header_widget` 64-119 [1]
- `_fallback_get_box_uid` 122-131 [1]

### `class _CardBoolState` (134-146) [1]
- `__init__` 139-140 [1]
- `get` 142-143 [1]
- `set` 145-146 [1]

### `class _AllScriptPoolCard` (149-349) [1]
- `__init__` 152-327 [1]
- `_on_card_destroy` 329-332 [1]
- `_cleanup_card` 334-349 [1]

### `class _AllScriptBox0Card` (352-522) [2]
- `__init__` 355-501 [2]
- `_on_card_destroy` 503-506 [2]
- `_cleanup_card` 508-522 [2]

### `class AllScriptViewMixin` (525-1755) [2-4]
- `_sync_continuous_gutter_scroll` 528-534 [2]
- `_on_continuous_vscroll` 536-543 [2]
- `_on_toggle_continuous_view` 545-600 [2]
- `_toggle_continuous_shortcut` 602-604 [2]
- `_on_cont_mousewheel` 606-612 [2]
- `_resize_cont_canvas` 614-621 [2]
- `_on_toggle_select_box_mode` 623-638 [2]
- `_update_select_all_boxes_ui` 640-646 [2]
- `_on_select_all_boxes` 648-668 [2]
- `_on_deselect_all_boxes` 670-681 [2]
- `_update_dialogue_select_box_ui` 683-713 [2]
- `_on_dialogue_box_sel_toggle` 715-736 [2]
- `_get_as_viewport_size` 738-757 [2]
- `_compute_as_card_metrics` 759-775 [2]
- `_ensure_as_pool_capacity` 777-807 [2]
- `_recompute_as_pool_for_height` 809-813 [2]
- `_on_as_viewport_resized` 815-842 [3]
- `_recompute_as_box0_height` 844-913 [3]
- `_rebuild_as_slots` 915-937 [3]
- `_ensure_as_box0_card` 939-945 [3]
- `_bind_as_box0_card` 947-1025 [3]
- `_apply_as_card_visual_state` 1027-1092 [3]
- `_patch_as_card_header` 1094-1133 [3]
- `_populate_as_card_body` 1135-1185 [3]
- `_bind_as_pool_card` 1187-1210 [3]
- `_patch_as_visible_card_body` 1212-1218 [3]
- `_patch_as_visible_card_header` 1220-1225 [3]
- `_refresh_as_visible_selection_slots` 1227-1233 [3]
- `_sync_as_active_highlight` 1235-1252 [3]
- `_set_as_active_card` 1254-1256 [3]
- `_update_as_scrollbar_thumb` 1258-1267 [3]
- `_layout_as_visible_cards` 1269-1396 [4]
- `_on_as_scrollbar` 1398-1416 [4]
- `_on_as_mousewheel` 1418-1432 [4]
- `_on_as_card_shift_mousewheel` 1434-1440 [4]
- `_on_as_card_key_scroll` 1442-1464 [4]
- `_on_as_card_sel_click` 1466-1486 [4]
- `_on_as_card_lock_click` 1488-1494 [4]
- `_on_as_box0_sel_click` 1496-1511 [4]
- `_on_as_box0_click` 1513-1524 [4]
- `_on_as_box0_double_click` 1526-1532 [4]
- `_on_as_card_click` 1534-1547 [4]
- `_on_as_card_double_click` 1549-1557 [4]
- `_render_continuous_view` 1559-1644 [4]
- `_focus_continuous_box` 1646-1708 [4]
- `_find_continuous_box_at_index` 1710-1714 [4]
- `_nearest_continuous_box_to_index` 1716-1718 [4]
- `_on_continuous_cursor_moved` 1720-1721 [4]
- `_on_continuous_key_guard` 1723-1724 [4]
- `_on_continuous_copy` 1726-1727 [4]
- `_on_continuous_paste_guard` 1729-1730 [4]
- `_on_continuous_cut_guard` 1732-1733 [4]
- `_on_continuous_key_release` 1735-1736 [4]
- `_sync_continuous_box_from_widget` 1738-1739 [4]
- `_highlight_continuous_matches` 1741-1755 [4]
