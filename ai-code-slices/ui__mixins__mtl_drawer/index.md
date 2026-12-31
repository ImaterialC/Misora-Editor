# `ui/mixins/mtl_drawer.py` — 1659L | 76.7 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:7d0caff653e0
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MtlDrawerMixin` [1-4]

## Context
- **Imports:** `__future__`, `hashlib`, `queue`, `threading`, `webbrowser`, `pathlib`, `tkinter`, `typing`, `core`, `ui`; 5 deferred
- **Classes:** `MtlDrawerMixin` L169-1659 [1-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-456.py.txt`](01_L1-456.py.txt) | 1-456 | 18.7 | module: `_safe_inst_get`..`_build_mtl_all_script_pane` (13) |
| 2 | [`02_L457-871.py.txt`](02_L457-871.py.txt) | 457-871 | 19.6 | MtlDrawerMixin: `_apply_mtl_all_script_theme_tags`..`_refresh_mtl_drawer_box` (8) |
| 3 | [`03_L872-1269.py.txt`](03_L872-1269.py.txt) | 872-1269 | 20.6 | MtlDrawerMixin: `_mtl_drawer_cache_put`..`_poll_mtl_drawer_queue` (5) |
| 4 | [`04_L1270-1659.py.txt`](04_L1270-1659.py.txt) | 1270-1659 | 17.8 | MtlDrawerMixin: `_is_mtl_empty_or_punct`..`_on_mtl_all_script_refresh_selected` (10) |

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

### `class MtlDrawerMixin` (169-1659) [1-4]
- `on_open_translator_assistant` 192-194 [1]
- `_build_mtl_tab` 196-298 [1]
- `_build_mtl_all_script_pane` 300-455 [1]
  - `_local_all_undo` 434-439 [1]
  - `_local_all_redo` 441-446 [1]
- `_apply_mtl_all_script_theme_tags` 457-494 [2]
- `_set_mtl_drawer_mode` 496-546 [2]
- `_set_mtl_drawer_engine_enabled` 548-555 [2]
- `_on_mtl_drawer_engine_toggled` 557-564 [2]
- `_rebuild_mtl_drawer_cards` 566-770 [2]
  - `_local_undo` 719-724 [2]
  - `_local_redo` 726-731 [2]
- `_on_mtl_globe_open` 772-793 [2]
- `_get_mtl_drawer_active_box` 795-802 [2]
- `_refresh_mtl_drawer_box` 804-870 [2]
- `_mtl_drawer_cache_put` 872-877 [3]
- `_on_mtl_drawer_refresh_all` 879-923 [3]
- `_on_mtl_drawer_refresh_engine` 925-931 [3]
- `_dispatch_mtl_drawer_engine` 933-1034 [3]
- `_poll_mtl_drawer_queue` 1036-1268 [3]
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
