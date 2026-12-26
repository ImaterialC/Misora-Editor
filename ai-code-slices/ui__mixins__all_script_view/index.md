# `ui/mixins/all_script_view.py` — 1917L | 89.4 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:eed93e8b6808
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AllScriptViewMixin` [2-4]

## Context
- **Imports:** `__future__`, `math`, `tkinter`, `typing`, `core`, `ui`; 1 deferred
- **Classes (4):**
  - `_CardBoolState` L181-193 [1]
  - `_AllScriptPoolCard(tk.Frame)` L196-414 [1]
  - `_AllScriptBox0Card(tk.Frame)` L417-597 [2]
  - `AllScriptViewMixin` L600-1917 [2-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-416.py.txt`](01_L1-416.py.txt) | 1-416 | 18.1 | module: `_compute_as_selectable_order`..`_cleanup_card` (12) |
| 2 | [`02_L417-926.py.txt`](02_L417-926.py.txt) | 417-926 | 23.0 | module: `__init__`..`_on_as_viewport_resized` (20) |
| 3 | [`03_L927-1394.py.txt`](03_L927-1394.py.txt) | 927-1394 | 23.7 | AllScriptViewMixin: `_recompute_as_box0_height`..`_update_as_scrollbar_thumb` (14) |
| 4 | [`04_L1395-1917.py.txt`](04_L1395-1917.py.txt) | 1395-1917 | 24.6 | AllScriptViewMixin: `_layout_as_visible_cards`..`_highlight_continuous_matches` (24) |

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

### `class AllScriptViewMixin` (600-1917) [2-4]
- `_sync_continuous_gutter_scroll` 603-609 [2]
- `_on_continuous_vscroll` 611-618 [2]
- `_on_toggle_continuous_view` 620-675 [2]
- `_toggle_continuous_shortcut` 677-679 [2]
- `_on_cont_mousewheel` 681-687 [2]
- `_resize_cont_canvas` 689-696 [2]
- `_on_toggle_select_box_mode` 698-716 [2]
- `_update_select_all_boxes_ui` 718-724 [2]
- `_on_select_all_boxes` 726-748 [2]
- `_on_deselect_all_boxes` 750-764 [2]
- `_update_dialogue_select_box_ui` 766-796 [2]
- `_on_dialogue_box_sel_toggle` 798-819 [2]
- `_get_as_viewport_size` 821-840 [2]
- `_compute_as_card_metrics` 842-858 [2]
- `_ensure_as_pool_capacity` 860-890 [2]
- `_recompute_as_pool_for_height` 892-896 [2]
- `_on_as_viewport_resized` 898-925 [2]
- `_recompute_as_box0_height` 927-996 [3]
- `_rebuild_as_slots` 998-1020 [3]
- `_ensure_as_box0_card` 1022-1028 [3]
- `_bind_as_box0_card` 1030-1126 [3]
- `_apply_as_card_visual_state` 1128-1212 [3]
- `_patch_as_card_header` 1214-1254 [3]
- `_populate_as_card_body` 1256-1311 [3]
- `_bind_as_pool_card` 1313-1336 [3]
- `_patch_as_visible_card_body` 1338-1344 [3]
- `_patch_as_visible_card_header` 1346-1351 [3]
- `_refresh_as_visible_selection_slots` 1353-1359 [3]
- `_sync_as_active_highlight` 1361-1378 [3]
- `_set_as_active_card` 1380-1382 [3]
- `_update_as_scrollbar_thumb` 1384-1393 [3]
- `_layout_as_visible_cards` 1395-1522 [4]
- `_on_as_scrollbar` 1524-1542 [4]
- `_on_as_mousewheel` 1544-1558 [4]
- `_on_as_card_shift_mousewheel` 1560-1566 [4]
- `_on_as_card_key_scroll` 1568-1598 [4]
- `_on_as_card_sel_click` 1600-1626 [4]
- `_on_as_card_lock_click` 1628-1634 [4]
- `_on_as_box0_sel_click` 1636-1657 [4]
- `_on_as_box0_click` 1659-1677 [4]
- `_on_as_box0_double_click` 1679-1685 [4]
- `_on_as_card_click` 1687-1707 [4]
- `_on_as_card_double_click` 1709-1717 [4]
- `_render_continuous_view` 1719-1806 [4]
- `_focus_continuous_box` 1808-1870 [4]
- `_find_continuous_box_at_index` 1872-1876 [4]
- `_nearest_continuous_box_to_index` 1878-1880 [4]
- `_on_continuous_cursor_moved` 1882-1883 [4]
- `_on_continuous_key_guard` 1885-1886 [4]
- `_on_continuous_copy` 1888-1889 [4]
- `_on_continuous_paste_guard` 1891-1892 [4]
- `_on_continuous_cut_guard` 1894-1895 [4]
- `_on_continuous_key_release` 1897-1898 [4]
- `_sync_continuous_box_from_widget` 1900-1901 [4]
- `_highlight_continuous_matches` 1903-1917 [4]
