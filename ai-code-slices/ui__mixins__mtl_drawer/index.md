# `ui/mixins/mtl_drawer.py` — 1393L | 64.4 KB | `python_ast` (valid) | Base: `4213799` | sha256-lf:1d81614ace7e
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MtlDrawerMixin` [1-3]

## Context
- **Imports:** `__future__`, `hashlib`, `queue`, `threading`, `webbrowser`, `pathlib`, `tkinter`, `typing`, `core`, `ui`
- **Classes:** `MtlDrawerMixin` L60-1393 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-415.py.txt`](01_L1-415.py.txt) | 1-415 | 18.6 | module: `_safe_inst_get`..`_on_mtl_drawer_engine_toggled` (11) |
| 2 | [`02_L416-840.py.txt`](02_L416-840.py.txt) | 416-840 | 17.9 | MtlDrawerMixin: `_rebuild_mtl_drawer_cards`..`_dispatch_mtl_drawer_engine` (8) |
| 3 | [`03_L841-1393.py.txt`](03_L841-1393.py.txt) | 841-1393 | 27.9 | MtlDrawerMixin: `_poll_mtl_drawer_queue`..`_on_mtl_all_script_refresh_selected` (11) |

## Symbols

### `module`
- `_safe_inst_get` 24-30 [1]
- `_fallback_get_box_uid` 33-42 [1]
- `_fallback_hash_mtl_source` 45-47 [1]
- `_destroy_mtl_drawer_child` 50-57 [1]

### `class MtlDrawerMixin` (60-1393) [1-3]
- `on_open_translator_assistant` 82-84 [1]
- `_build_mtl_tab` 86-177 [1]
- `_build_mtl_all_script_pane` 179-330 [1]
  - `_local_all_undo` 309-314 [1]
  - `_local_all_redo` 316-321 [1]
- `_apply_mtl_all_script_theme_tags` 332-354 [1]
- `_set_mtl_drawer_mode` 356-398 [1]
- `_set_mtl_drawer_engine_enabled` 400-407 [1]
- `_on_mtl_drawer_engine_toggled` 409-414 [1]
- `_rebuild_mtl_drawer_cards` 416-570 [2]
  - `_local_undo` 534-539 [2]
  - `_local_redo` 541-546 [2]
- `_on_mtl_globe_open` 572-593 [2]
- `_get_mtl_drawer_active_box` 595-602 [2]
- `_refresh_mtl_drawer_box` 604-688 [2]
- `_mtl_drawer_cache_put` 690-695 [2]
- `_on_mtl_drawer_refresh_all` 697-740 [2]
- `_on_mtl_drawer_refresh_engine` 742-744 [2]
- `_dispatch_mtl_drawer_engine` 746-839 [2]
- `_poll_mtl_drawer_queue` 841-1032 [3]
- `_is_mtl_empty_or_punct` 1034-1042 [3]
- `_mtl_all_ctx_key` 1044-1046 [3]
- `_find_box_index_by_uid` 1048-1056 [3]
- `_flush_mtl_all_scratchpad` 1058-1093 [3]
- `_load_mtl_all_scratchpad` 1095-1139 [3]
- `_on_mtl_all_engine_changed` 1141-1144 [3]
- `_on_mtl_all_list_click` 1146-1166 [3]
- `_refresh_mtl_all_script_view` 1168-1269 [3]
- `_dispatch_mtl_all_box` 1271-1358 [3]
- `_on_mtl_all_script_refresh_selected` 1360-1393 [3]
  - `dispatch` 1375-1377 [3]
  - `ready` 1383-1391 [3]
