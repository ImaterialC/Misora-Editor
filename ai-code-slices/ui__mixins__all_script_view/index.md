# `ui/mixins/all_script_view.py` — 1919L | 89.5 KB | `python_ast` (valid) | Base: `e3ea7ed` | sha256-lf:1a06e0e846ae
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AllScriptViewMixin` [2-4]

## Context
- **Imports:** `__future__`, `math`, `tkinter`, `typing`, `core`, `ui`; 1 deferred
- **Classes (4):**
  - `_CardBoolState` L181-193 [1]
  - `_AllScriptPoolCard(tk.Frame)` L196-414 [1]
  - `_AllScriptBox0Card(tk.Frame)` L417-597 [2]
  - `AllScriptViewMixin` L600-1919 [2-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-416.py.txt`](01_L1-416.py.txt) | 1-416 | 18.1 | module: `_compute_as_selectable_order`..`_cleanup_card` (12) |
| 2 | [`02_L417-927.py.txt`](02_L417-927.py.txt) | 417-927 | 23.0 | module: `__init__`..`_on_as_viewport_resized` (20) |
| 3 | [`03_L928-1396.py.txt`](03_L928-1396.py.txt) | 928-1396 | 23.8 | AllScriptViewMixin: `_recompute_as_box0_height`..`_update_as_scrollbar_thumb` (14) |
| 4 | [`04_L1397-1919.py.txt`](04_L1397-1919.py.txt) | 1397-1919 | 24.6 | AllScriptViewMixin: `_layout_as_visible_cards`..`_highlight_continuous_matches` (24) |

## Symbols

### `module`
- `_compute_as_selectable_order` 27-37 [1]
- `_compute_as_shift_selection` 40-65 [1]
- `_format_box0_meta_header` 68-74 [1]
- `_sync_box0_meta_widget_height` 77-108 [1]
- `_set_box0_meta_header_widget` 111-166 [1]
- `_fallback_get_box_uid` 169-178 [1]

### `class _CardBoolState` (181-193) [1]
- `__init__` 186-187 [1]
- `get` 189-190 [1]
- `set` 192-193 [1]

### `class _AllScriptPoolCard` (196-414) [1]
- `__init__` 199-392 [1]
- `_on_card_destroy` 394-397 [1]
- `_cleanup_card` 399-414 [1]

### `class _AllScriptBox0Card` (417-597) [2]
- `__init__` 420-576 [2]
- `_on_card_destroy` 578-581 [2]
- `_cleanup_card` 583-597 [2]

### `class AllScriptViewMixin` (600-1919) [2-4]
- `_sync_continuous_gutter_scroll` 603-609 [2]
- `_on_continuous_vscroll` 611-618 [2]
- `_on_toggle_continuous_view` 620-675 [2]
- `_toggle_continuous_shortcut` 677-679 [2]
- `_on_cont_mousewheel` 681-687 [2]
- `_resize_cont_canvas` 689-696 [2]
- `_on_toggle_select_box_mode` 698-716 [2]
- `_update_select_all_boxes_ui` 718-724 [2]
- `_on_select_all_boxes` 726-749 [2]
- `_on_deselect_all_boxes` 751-765 [2]
- `_update_dialogue_select_box_ui` 767-797 [2]
- `_on_dialogue_box_sel_toggle` 799-820 [2]
- `_get_as_viewport_size` 822-841 [2]
- `_compute_as_card_metrics` 843-859 [2]
- `_ensure_as_pool_capacity` 861-891 [2]
- `_recompute_as_pool_for_height` 893-897 [2]
- `_on_as_viewport_resized` 899-926 [2]
- `_recompute_as_box0_height` 928-997 [3]
- `_rebuild_as_slots` 999-1021 [3]
- `_ensure_as_box0_card` 1023-1029 [3]
- `_bind_as_box0_card` 1031-1128 [3]
- `_apply_as_card_visual_state` 1130-1214 [3]
- `_patch_as_card_header` 1216-1256 [3]
- `_populate_as_card_body` 1258-1313 [3]
- `_bind_as_pool_card` 1315-1338 [3]
- `_patch_as_visible_card_body` 1340-1346 [3]
- `_patch_as_visible_card_header` 1348-1353 [3]
- `_refresh_as_visible_selection_slots` 1355-1361 [3]
- `_sync_as_active_highlight` 1363-1380 [3]
- `_set_as_active_card` 1382-1384 [3]
- `_update_as_scrollbar_thumb` 1386-1395 [3]
- `_layout_as_visible_cards` 1397-1524 [4]
- `_on_as_scrollbar` 1526-1544 [4]
- `_on_as_mousewheel` 1546-1560 [4]
- `_on_as_card_shift_mousewheel` 1562-1568 [4]
- `_on_as_card_key_scroll` 1570-1600 [4]
- `_on_as_card_sel_click` 1602-1628 [4]
- `_on_as_card_lock_click` 1630-1636 [4]
- `_on_as_box0_sel_click` 1638-1659 [4]
- `_on_as_box0_click` 1661-1679 [4]
- `_on_as_box0_double_click` 1681-1687 [4]
- `_on_as_card_click` 1689-1709 [4]
- `_on_as_card_double_click` 1711-1719 [4]
- `_render_continuous_view` 1721-1808 [4]
- `_focus_continuous_box` 1810-1872 [4]
- `_find_continuous_box_at_index` 1874-1878 [4]
- `_nearest_continuous_box_to_index` 1880-1882 [4]
- `_on_continuous_cursor_moved` 1884-1885 [4]
- `_on_continuous_key_guard` 1887-1888 [4]
- `_on_continuous_copy` 1890-1891 [4]
- `_on_continuous_paste_guard` 1893-1894 [4]
- `_on_continuous_cut_guard` 1896-1897 [4]
- `_on_continuous_key_release` 1899-1900 [4]
- `_sync_continuous_box_from_widget` 1902-1903 [4]
- `_highlight_continuous_matches` 1905-1919 [4]
