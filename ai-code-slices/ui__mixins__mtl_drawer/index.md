# `ui/mixins/mtl_drawer.py` — 1292L | 59.2 KB | `python_ast` (valid) | Base: `f76bd66` | sha256-lf:6825f378f4f6
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MtlDrawerMixin` [1-3]

## Context
- **Imports:** `__future__`, `hashlib`, `queue`, `webbrowser`, `pathlib`, `tkinter`, `typing`, `core`, `ui`
- **Classes:** `MtlDrawerMixin` L50-1292 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-396.py.txt`](01_L1-396.py.txt) | 1-396 | 17.8 | module: `_fallback_get_box_uid`..`_set_mtl_drawer_engine_enabled` (9) |
| 2 | [`02_L397-798.py.txt`](02_L397-798.py.txt) | 397-798 | 16.9 | MtlDrawerMixin: `_on_mtl_drawer_engine_toggled`..`_dispatch_mtl_drawer_engine` (9) |
| 3 | [`03_L799-1292.py.txt`](03_L799-1292.py.txt) | 799-1292 | 24.4 | MtlDrawerMixin: `_poll_mtl_drawer_queue`..`_on_mtl_all_script_refresh_selected` (11) |

## Symbols

### `module`
- `_fallback_get_box_uid` 23-32 [1]
- `_fallback_hash_mtl_source` 35-37 [1]
- `_destroy_mtl_drawer_child` 40-47 [1]

### `class MtlDrawerMixin` (50-1292) [1-3]
- `on_open_translator_assistant` 70-72 [1]
- `_build_mtl_tab` 74-165 [1]
- `_build_mtl_all_script_pane` 167-318 [1]
  - `_local_all_undo` 297-302 [1]
  - `_local_all_redo` 304-309 [1]
- `_apply_mtl_all_script_theme_tags` 320-342 [1]
- `_set_mtl_drawer_mode` 344-386 [1]
- `_set_mtl_drawer_engine_enabled` 388-395 [1]
- `_on_mtl_drawer_engine_toggled` 397-402 [2]
- `_rebuild_mtl_drawer_cards` 404-557 [2]
  - `_local_undo` 522-527 [2]
  - `_local_redo` 529-534 [2]
- `_on_mtl_globe_open` 559-580 [2]
- `_get_mtl_drawer_active_box` 582-589 [2]
- `_refresh_mtl_drawer_box` 591-664 [2]
- `_mtl_drawer_cache_put` 666-671 [2]
- `_on_mtl_drawer_refresh_all` 673-716 [2]
- `_on_mtl_drawer_refresh_engine` 718-720 [2]
- `_dispatch_mtl_drawer_engine` 722-797 [2]
- `_poll_mtl_drawer_queue` 799-948 [3]
- `_is_mtl_empty_or_punct` 950-958 [3]
- `_mtl_all_ctx_key` 960-962 [3]
- `_find_box_index_by_uid` 964-972 [3]
- `_flush_mtl_all_scratchpad` 974-1009 [3]
- `_load_mtl_all_scratchpad` 1011-1055 [3]
- `_on_mtl_all_engine_changed` 1057-1060 [3]
- `_on_mtl_all_list_click` 1062-1082 [3]
- `_refresh_mtl_all_script_view` 1084-1185 [3]
- `_dispatch_mtl_all_box` 1187-1257 [3]
- `_on_mtl_all_script_refresh_selected` 1259-1292 [3]
  - `dispatch` 1274-1276 [3]
  - `ready` 1282-1290 [3]
