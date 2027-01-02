# `ui/mixins/mtl_drawer.py` — 1705L | 79.3 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:7c8ef59c18d6
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MtlDrawerMixin` [1-4]

## Context
- **Imports:** `__future__`, `hashlib`, `queue`, `threading`, `webbrowser`, `pathlib`, `tkinter`, `typing`, `core`, `ui`; 5 deferred
- **Classes:** `MtlDrawerMixin` L169-1705 [1-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-457.py.txt`](01_L1-457.py.txt) | 1-457 | 18.8 | module: `_safe_inst_get`..`_build_mtl_all_script_pane` (13) |
| 2 | [`02_L458-877.py.txt`](02_L458-877.py.txt) | 458-877 | 19.9 | MtlDrawerMixin: `_apply_mtl_all_script_theme_tags`..`_refresh_mtl_drawer_box` (8) |
| 3 | [`03_L878-1293.py.txt`](03_L878-1293.py.txt) | 878-1293 | 21.6 | MtlDrawerMixin: `_mtl_drawer_cache_put`..`_poll_mtl_drawer_queue` (5) |
| 4 | [`04_L1294-1705.py.txt`](04_L1294-1705.py.txt) | 1294-1705 | 19.0 | MtlDrawerMixin: `_is_mtl_empty_or_punct`..`_on_mtl_all_script_refresh_selected` (10) |

## Symbols

### `module`
- `_safe_inst_get` 24-30 [1]
- `_fallback_get_box_uid` 33-42 [1]
- `_fallback_hash_mtl_source` 45-47 [1]
- `_destroy_mtl_drawer_child` 50-57 [1]
- `_engine_display_label` 60-61 [1]
- `_open_engine_config` 64-75 [1]
- `_set_card_status` 78-94 [1]
- `_resize_drawer_err_bars` 97-101 [1]
- `_format_card_error` 104-127 [1]
- `_check_offline_engine_readiness` 130-166 [1]

### `class MtlDrawerMixin` (169-1705) [1-4]
- `on_open_translator_assistant` 192-194 [1]
- `_build_mtl_tab` 196-298 [1]
- `_build_mtl_all_script_pane` 300-456 [1]
  - `_local_all_undo` 435-440 [1]
  - `_local_all_redo` 442-447 [1]
- `_apply_mtl_all_script_theme_tags` 458-495 [2]
- `_set_mtl_drawer_mode` 497-549 [2]
- `_set_mtl_drawer_engine_enabled` 551-558 [2]
- `_on_mtl_drawer_engine_toggled` 560-567 [2]
- `_rebuild_mtl_drawer_cards` 569-774 [2]
  - `_local_undo` 723-728 [2]
  - `_local_redo` 730-735 [2]
- `_on_mtl_globe_open` 776-797 [2]
- `_get_mtl_drawer_active_box` 799-806 [2]
- `_refresh_mtl_drawer_box` 808-876 [2]
- `_mtl_drawer_cache_put` 878-883 [3]
- `_on_mtl_drawer_refresh_all` 885-929 [3]
- `_on_mtl_drawer_refresh_engine` 931-937 [3]
- `_dispatch_mtl_drawer_engine` 939-1050 [3]
- `_poll_mtl_drawer_queue` 1052-1292 [3]
- `_is_mtl_empty_or_punct` 1294-1302 [4]
- `_mtl_all_ctx_key` 1304-1306 [4]
- `_find_box_index_by_uid` 1308-1316 [4]
- `_flush_mtl_all_scratchpad` 1318-1365 [4]
- `_load_mtl_all_scratchpad` 1367-1422 [4]
- `_on_mtl_all_engine_changed` 1424-1427 [4]
- `_on_mtl_all_list_click` 1429-1449 [4]
- `_refresh_mtl_all_script_view` 1451-1552 [4]
- `_dispatch_mtl_all_box` 1554-1681 [4]
- `_on_mtl_all_script_refresh_selected` 1683-1705 [4]
