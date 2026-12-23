# `ui/mixins/mtl_drawer.py` — 1659L | 76.0 KB | `python_ast` (valid) | Base: `eeebbbf` | sha256-lf:d431173a4971
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MtlDrawerMixin` [1-4]

## Context
- **Imports:** `__future__`, `hashlib`, `queue`, `threading`, `webbrowser`, `pathlib`, `tkinter`, `typing`, `core`, `ui`; 3 deferred
- **Classes:** `MtlDrawerMixin` L172-1659 [1-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-453.py.txt`](01_L1-453.py.txt) | 1-453 | 18.2 | module: `_safe_inst_get`..`_build_mtl_all_script_pane` (13) |
| 2 | [`02_L454-861.py.txt`](02_L454-861.py.txt) | 454-861 | 19.0 | MtlDrawerMixin: `_apply_mtl_all_script_theme_tags`..`_refresh_mtl_drawer_box` (8) |
| 3 | [`03_L862-1269.py.txt`](03_L862-1269.py.txt) | 862-1269 | 21.0 | MtlDrawerMixin: `_mtl_drawer_cache_put`..`_poll_mtl_drawer_queue` (5) |
| 4 | [`04_L1270-1659.py.txt`](04_L1270-1659.py.txt) | 1270-1659 | 17.7 | MtlDrawerMixin: `_is_mtl_empty_or_punct`..`_on_mtl_all_script_refresh_selected` (10) |

## Symbols

### `module`
- `_safe_inst_get` 24-30 [1]
- `_fallback_get_box_uid` 33-42 [1]
- `_fallback_hash_mtl_source` 45-47 [1]
- `_destroy_mtl_drawer_child` 50-57 [1]
- `_engine_display_label` 65-66 [1]
- `_open_engine_config` 69-80 [1]
- `_set_card_status` 83-99 [1]
- `_resize_drawer_err_bars` 102-106 [1]
- `_format_card_error` 109-132 [1]
- `_check_offline_engine_readiness` 135-169 [1]

### `class MtlDrawerMixin` (172-1659) [1-4]
- `on_open_translator_assistant` 194-196 [1]
- `_build_mtl_tab` 198-299 [1]
- `_build_mtl_all_script_pane` 301-452 [1]
  - `_local_all_undo` 431-436 [1]
  - `_local_all_redo` 438-443 [1]
- `_apply_mtl_all_script_theme_tags` 454-476 [2]
- `_set_mtl_drawer_mode` 478-525 [2]
- `_set_mtl_drawer_engine_enabled` 527-534 [2]
- `_on_mtl_drawer_engine_toggled` 536-541 [2]
- `_rebuild_mtl_drawer_cards` 543-736 [2]
  - `_local_undo` 694-699 [2]
  - `_local_redo` 701-706 [2]
- `_on_mtl_globe_open` 738-759 [2]
- `_get_mtl_drawer_active_box` 761-768 [2]
- `_refresh_mtl_drawer_box` 770-860 [2]
- `_mtl_drawer_cache_put` 862-867 [3]
- `_on_mtl_drawer_refresh_all` 869-912 [3]
- `_on_mtl_drawer_refresh_engine` 914-919 [3]
- `_dispatch_mtl_drawer_engine` 921-1036 [3]
- `_poll_mtl_drawer_queue` 1038-1268 [3]
- `_is_mtl_empty_or_punct` 1270-1278 [4]
- `_mtl_all_ctx_key` 1280-1282 [4]
- `_find_box_index_by_uid` 1284-1292 [4]
- `_flush_mtl_all_scratchpad` 1294-1340 [4]
- `_load_mtl_all_scratchpad` 1342-1388 [4]
- `_on_mtl_all_engine_changed` 1390-1393 [4]
- `_on_mtl_all_list_click` 1395-1415 [4]
- `_refresh_mtl_all_script_view` 1417-1518 [4]
- `_dispatch_mtl_all_box` 1520-1635 [4]
- `_on_mtl_all_script_refresh_selected` 1637-1659 [4]
