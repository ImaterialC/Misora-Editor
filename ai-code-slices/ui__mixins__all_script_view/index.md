# `ui/mixins/all_script_view.py` — 1973L | 92.0 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:2666f6489510
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AllScriptViewMixin` [2-4]

## Context
- **Imports:** `__future__`, `math`, `tkinter`, `typing`, `core`, `ui`; 3 deferred
- **Classes (4):**
  - `_CardBoolState` L181-193 [1]
  - `_AllScriptPoolCard(tk.Frame)` L196-414 [1]
  - `_AllScriptBox0Card(tk.Frame)` L417-601 [2]
  - `AllScriptViewMixin` L604-1973 [2-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-416.py.txt`](01_L1-416.py.txt) | 1-416 | 18.1 | module: `_compute_as_selectable_order`..`_cleanup_card` (12) |
| 2 | [`02_L417-915.py.txt`](02_L417-915.py.txt) | 417-915 | 22.4 | module: `__init__`..`_recompute_as_pool_for_height` (19) |
| 3 | [`03_L916-1421.py.txt`](03_L916-1421.py.txt) | 916-1421 | 25.6 | AllScriptViewMixin: `_on_as_viewport_resized`..`_update_as_scrollbar_thumb` (15) |
| 4 | [`04_L1422-1973.py.txt`](04_L1422-1973.py.txt) | 1422-1973 | 25.9 | AllScriptViewMixin: `_layout_as_visible_cards`..`_highlight_continuous_matches` (24) |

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

### `class _AllScriptBox0Card` (417-601) [2]
- `__init__` 420-580 [2]
- `_on_card_destroy` 582-585 [2]
- `_cleanup_card` 587-601 [2]

### `class AllScriptViewMixin` (604-1973) [2-4]
- `_sync_continuous_gutter_scroll` 607-613 [2]
- `_on_continuous_vscroll` 615-622 [2]
- `_on_toggle_continuous_view` 624-692 [2]
  - `_ensure_return_focus` 676-685 [2]
- `_toggle_continuous_shortcut` 694-696 [2]
- `_on_cont_mousewheel` 698-704 [2]
- `_resize_cont_canvas` 706-713 [2]
- `_on_toggle_select_box_mode` 715-733 [2]
- `_update_select_all_boxes_ui` 735-741 [2]
- `_on_select_all_boxes` 743-766 [2]
- `_on_deselect_all_boxes` 768-782 [2]
- `_update_dialogue_select_box_ui` 784-814 [2]
- `_on_dialogue_box_sel_toggle` 816-837 [2]
- `_get_as_viewport_size` 839-858 [2]
- `_compute_as_card_metrics` 860-876 [2]
- `_ensure_as_pool_capacity` 878-908 [2]
- `_recompute_as_pool_for_height` 910-914 [2]
- `_on_as_viewport_resized` 916-943 [3]
- `_recompute_as_box0_height` 945-1014 [3]
- `_rebuild_as_slots` 1016-1038 [3]
- `_ensure_as_box0_card` 1040-1046 [3]
- `_bind_as_box0_card` 1048-1148 [3]
- `_apply_as_card_visual_state` 1150-1234 [3]
- `_patch_as_card_header` 1236-1276 [3]
- `_populate_as_card_body` 1278-1338 [3]
- `_bind_as_pool_card` 1340-1363 [3]
- `_patch_as_visible_card_body` 1365-1371 [3]
- `_patch_as_visible_card_header` 1373-1378 [3]
- `_refresh_as_visible_selection_slots` 1380-1386 [3]
- `_sync_as_active_highlight` 1388-1405 [3]
- `_set_as_active_card` 1407-1409 [3]
- `_update_as_scrollbar_thumb` 1411-1420 [3]
- `_layout_as_visible_cards` 1422-1549 [4]
- `_on_as_scrollbar` 1551-1569 [4]
- `_on_as_mousewheel` 1571-1585 [4]
- `_on_as_card_shift_mousewheel` 1587-1593 [4]
- `_on_as_card_key_scroll` 1595-1625 [4]
- `_on_as_card_sel_click` 1627-1653 [4]
- `_on_as_card_lock_click` 1655-1661 [4]
- `_on_as_box0_sel_click` 1663-1684 [4]
- `_on_as_box0_click` 1686-1712 [4]
- `_on_as_box0_double_click` 1714-1720 [4]
- `_on_as_card_click` 1722-1761 [4]
- `_on_as_card_double_click` 1763-1771 [4]
- `_render_continuous_view` 1773-1861 [4]
- `_focus_continuous_box` 1863-1926 [4]
- `_find_continuous_box_at_index` 1928-1932 [4]
- `_nearest_continuous_box_to_index` 1934-1936 [4]
- `_on_continuous_cursor_moved` 1938-1939 [4]
- `_on_continuous_key_guard` 1941-1942 [4]
- `_on_continuous_copy` 1944-1945 [4]
- `_on_continuous_paste_guard` 1947-1948 [4]
- `_on_continuous_cut_guard` 1950-1951 [4]
- `_on_continuous_key_release` 1953-1954 [4]
- `_sync_continuous_box_from_widget` 1956-1957 [4]
- `_highlight_continuous_matches` 1959-1973 [4]
