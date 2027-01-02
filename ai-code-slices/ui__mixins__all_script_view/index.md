# `ui/mixins/all_script_view.py` — 1972L | 92.1 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:b0abdc91eb33
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AllScriptViewMixin` [2-4]

## Context
- **Imports:** `__future__`, `math`, `tkinter`, `typing`, `core`, `ui`; 3 deferred
- **Classes (4):**
  - `_CardBoolState` L181-193 [1]
  - `_AllScriptPoolCard(tk.Frame)` L196-414 [1]
  - `_AllScriptBox0Card(tk.Frame)` L417-602 [2]
  - `AllScriptViewMixin` L605-1972 [2-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-416.py.txt`](01_L1-416.py.txt) | 1-416 | 18.1 | module: `_compute_as_selectable_order`..`_cleanup_card` (12) |
| 2 | [`02_L417-919.py.txt`](02_L417-919.py.txt) | 417-919 | 22.7 | module: `__init__`..`_recompute_as_pool_for_height` (19) |
| 3 | [`03_L920-1425.py.txt`](03_L920-1425.py.txt) | 920-1425 | 25.6 | AllScriptViewMixin: `_on_as_viewport_resized`..`_update_as_scrollbar_thumb` (15) |
| 4 | [`04_L1426-1972.py.txt`](04_L1426-1972.py.txt) | 1426-1972 | 25.7 | AllScriptViewMixin: `_layout_as_visible_cards`..`_highlight_continuous_matches` (25) |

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

### `class _AllScriptBox0Card` (417-602) [2]
- `__init__` 420-581 [2]
- `_on_card_destroy` 583-586 [2]
- `_cleanup_card` 588-602 [2]

### `class AllScriptViewMixin` (605-1972) [2-4]
- `_sync_continuous_gutter_scroll` 608-614 [2]
- `_on_continuous_vscroll` 616-623 [2]
- `_on_toggle_continuous_view` 625-696 [2]
  - `_ensure_return_focus` 680-689 [2]
- `_toggle_continuous_shortcut` 698-700 [2]
- `_on_cont_mousewheel` 702-708 [2]
- `_resize_cont_canvas` 710-717 [2]
- `_on_toggle_select_box_mode` 719-737 [2]
- `_update_select_all_boxes_ui` 739-745 [2]
- `_on_select_all_boxes` 747-770 [2]
- `_on_deselect_all_boxes` 772-786 [2]
- `_update_dialogue_select_box_ui` 788-818 [2]
- `_on_dialogue_box_sel_toggle` 820-841 [2]
- `_get_as_viewport_size` 843-862 [2]
- `_compute_as_card_metrics` 864-880 [2]
- `_ensure_as_pool_capacity` 882-912 [2]
- `_recompute_as_pool_for_height` 914-918 [2]
- `_on_as_viewport_resized` 920-947 [3]
- `_recompute_as_box0_height` 949-1018 [3]
- `_rebuild_as_slots` 1020-1042 [3]
- `_ensure_as_box0_card` 1044-1050 [3]
- `_bind_as_box0_card` 1052-1152 [3]
- `_apply_as_card_visual_state` 1154-1238 [3]
- `_patch_as_card_header` 1240-1280 [3]
- `_populate_as_card_body` 1282-1342 [3]
- `_bind_as_pool_card` 1344-1367 [3]
- `_patch_as_visible_card_body` 1369-1375 [3]
- `_patch_as_visible_card_header` 1377-1382 [3]
- `_refresh_as_visible_selection_slots` 1384-1390 [3]
- `_sync_as_active_highlight` 1392-1409 [3]
- `_set_as_active_card` 1411-1413 [3]
- `_update_as_scrollbar_thumb` 1415-1424 [3]
- `_layout_as_visible_cards` 1426-1552 [4]
- `_on_as_scrollbar` 1554-1572 [4]
- `_on_as_mousewheel` 1574-1588 [4]
- `_on_as_card_shift_mousewheel` 1590-1596 [4]
- `_on_as_card_key_scroll` 1598-1628 [4]
- `_on_as_card_sel_click` 1630-1656 [4]
- `_on_as_card_lock_click` 1658-1664 [4]
- `_on_as_box0_sel_click` 1666-1687 [4]
- `_on_as_box0_click` 1689-1715 [4]
- `_on_as_box0_double_click` 1717-1723 [4]
- `_on_as_card_click` 1725-1746 [4]
- `_on_as_card_double_click` 1748-1756 [4]
- `_render_continuous_view` 1758-1846 [4]
- `_clear_other_card_selections` 1848-1860 [4]
- `_focus_continuous_box` 1862-1925 [4]
- `_find_continuous_box_at_index` 1927-1931 [4]
- `_nearest_continuous_box_to_index` 1933-1935 [4]
- `_on_continuous_cursor_moved` 1937-1938 [4]
- `_on_continuous_key_guard` 1940-1941 [4]
- `_on_continuous_copy` 1943-1944 [4]
- `_on_continuous_paste_guard` 1946-1947 [4]
- `_on_continuous_cut_guard` 1949-1950 [4]
- `_on_continuous_key_release` 1952-1953 [4]
- `_sync_continuous_box_from_widget` 1955-1956 [4]
- `_highlight_continuous_matches` 1958-1972 [4]
