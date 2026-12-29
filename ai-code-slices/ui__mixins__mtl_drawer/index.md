# `ui/mixins/mtl_drawer.py` — 1634L | 75.6 KB | `python_ast` (valid) | Base: `e3ea7ed` | sha256-lf:fc734979ef55
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MtlDrawerMixin` [1-3]

## Context
- **Imports:** `__future__`, `hashlib`, `queue`, `threading`, `webbrowser`, `pathlib`, `tkinter`, `typing`, `core`, `ui`; 3 deferred
- **Classes:** `MtlDrawerMixin` L169-1634 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-528.py.txt`](01_L1-528.py.txt) | 1-528 | 23.6 | module: `_safe_inst_get`..`_set_mtl_drawer_mode` (15) |
| 2 | [`02_L529-1010.py.txt`](02_L529-1010.py.txt) | 529-1010 | 20.7 | MtlDrawerMixin: `_set_mtl_drawer_engine_enabled`..`_dispatch_mtl_drawer_engine` (10) |
| 3 | [`03_L1011-1634.py.txt`](03_L1011-1634.py.txt) | 1011-1634 | 31.3 | MtlDrawerMixin: `_poll_mtl_drawer_queue`..`_on_mtl_all_script_refresh_selected` (11) |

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

### `class MtlDrawerMixin` (169-1634) [1-3]
- `on_open_translator_assistant` 192-194 [1]
- `_build_mtl_tab` 196-298 [1]
- `_build_mtl_all_script_pane` 300-451 [1]
  - `_local_all_undo` 430-435 [1]
  - `_local_all_redo` 437-442 [1]
- `_apply_mtl_all_script_theme_tags` 453-475 [1]
- `_set_mtl_drawer_mode` 477-527 [1]
- `_set_mtl_drawer_engine_enabled` 529-536 [2]
- `_on_mtl_drawer_engine_toggled` 538-545 [2]
- `_rebuild_mtl_drawer_cards` 547-745 [2]
  - `_local_undo` 694-699 [2]
  - `_local_redo` 701-706 [2]
- `_on_mtl_globe_open` 747-768 [2]
- `_get_mtl_drawer_active_box` 770-777 [2]
- `_refresh_mtl_drawer_box` 779-845 [2]
- `_mtl_drawer_cache_put` 847-852 [2]
- `_on_mtl_drawer_refresh_all` 854-898 [2]
- `_on_mtl_drawer_refresh_engine` 900-906 [2]
- `_dispatch_mtl_drawer_engine` 908-1009 [2]
- `_poll_mtl_drawer_queue` 1011-1243 [3]
- `_is_mtl_empty_or_punct` 1245-1253 [3]
- `_mtl_all_ctx_key` 1255-1257 [3]
- `_find_box_index_by_uid` 1259-1267 [3]
- `_flush_mtl_all_scratchpad` 1269-1315 [3]
- `_load_mtl_all_scratchpad` 1317-1363 [3]
- `_on_mtl_all_engine_changed` 1365-1368 [3]
- `_on_mtl_all_list_click` 1370-1390 [3]
- `_refresh_mtl_all_script_view` 1392-1493 [3]
- `_dispatch_mtl_all_box` 1495-1610 [3]
- `_on_mtl_all_script_refresh_selected` 1612-1634 [3]

## Warnings
- Part 3 keeps a complete structural span at 624 lines (24 above the 600-line target; within the 10% semantic allowance). Byte and token limits remain enforced.
