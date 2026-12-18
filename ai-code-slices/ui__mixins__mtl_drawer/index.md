# `ui/mixins/mtl_drawer.py` — 1567L | 72.2 KB | `python_ast` (valid) | Base: `7cdce41` | sha256-lf:8c211403bf9e
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MtlDrawerMixin` [1-3]

## Context
- **Imports:** `__future__`, `hashlib`, `queue`, `threading`, `webbrowser`, `pathlib`, `tkinter`, `typing`, `core`, `ui`; 1 deferred
- **Classes:** `MtlDrawerMixin` L129-1567 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-482.py.txt`](01_L1-482.py.txt) | 1-482 | 21.6 | module: `_safe_inst_get`..`_set_mtl_drawer_mode` (13) |
| 2 | [`02_L483-953.py.txt`](02_L483-953.py.txt) | 483-953 | 19.9 | MtlDrawerMixin: `_set_mtl_drawer_engine_enabled`..`_dispatch_mtl_drawer_engine` (10) |
| 3 | [`03_L954-1567.py.txt`](03_L954-1567.py.txt) | 954-1567 | 30.6 | MtlDrawerMixin: `_poll_mtl_drawer_queue`..`_on_mtl_all_script_refresh_selected` (11) |

## Symbols

### `module`
- `_safe_inst_get` 24-30 [1]
- `_fallback_get_box_uid` 33-42 [1]
- `_fallback_hash_mtl_source` 45-47 [1]
- `_destroy_mtl_drawer_child` 50-57 [1]
- `_engine_display_label` 65-66 [1]
- `_set_card_status` 69-77 [1]
- `_check_offline_engine_readiness` 80-114 [1]
- `_format_card_error` 117-126 [1]

### `class MtlDrawerMixin` (129-1567) [1-3]
- `on_open_translator_assistant` 151-153 [1]
- `_build_mtl_tab` 155-255 [1]
- `_build_mtl_all_script_pane` 257-408 [1]
  - `_local_all_undo` 387-392 [1]
  - `_local_all_redo` 394-399 [1]
- `_apply_mtl_all_script_theme_tags` 410-432 [1]
- `_set_mtl_drawer_mode` 434-481 [1]
- `_set_mtl_drawer_engine_enabled` 483-490 [2]
- `_on_mtl_drawer_engine_toggled` 492-497 [2]
- `_rebuild_mtl_drawer_cards` 499-661 [2]
  - `_local_undo` 625-630 [2]
  - `_local_redo` 632-637 [2]
- `_on_mtl_globe_open` 663-684 [2]
- `_get_mtl_drawer_active_box` 686-693 [2]
- `_refresh_mtl_drawer_box` 695-776 [2]
- `_mtl_drawer_cache_put` 778-783 [2]
- `_on_mtl_drawer_refresh_all` 785-828 [2]
- `_on_mtl_drawer_refresh_engine` 830-835 [2]
- `_dispatch_mtl_drawer_engine` 837-952 [2]
- `_poll_mtl_drawer_queue` 954-1176 [3]
- `_is_mtl_empty_or_punct` 1178-1186 [3]
- `_mtl_all_ctx_key` 1188-1190 [3]
- `_find_box_index_by_uid` 1192-1200 [3]
- `_flush_mtl_all_scratchpad` 1202-1248 [3]
- `_load_mtl_all_scratchpad` 1250-1296 [3]
- `_on_mtl_all_engine_changed` 1298-1301 [3]
- `_on_mtl_all_list_click` 1303-1323 [3]
- `_refresh_mtl_all_script_view` 1325-1426 [3]
- `_dispatch_mtl_all_box` 1428-1543 [3]
- `_on_mtl_all_script_refresh_selected` 1545-1567 [3]

## Warnings
- Part 3 keeps a complete structural span at 614 lines (14 above the 600-line target; within the 10% semantic allowance). Byte and token limits remain enforced.
