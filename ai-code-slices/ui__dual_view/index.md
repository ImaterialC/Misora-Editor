# `ui/dual_view.py` — 1537L | 66.2 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:99383281fccd
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `DualViewController` [1-3]

## Context
- **Imports:** `__future__`, `tkinter`, `typing`, `weakref`, `core`, `ui`; 5 deferred
- **Classes:** `DualViewController` L44-1537 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-480.py.txt`](01_L1-480.py.txt) | 1-480 | 19.2 | module: `format_dual_actor_label`..`_on_mode_changed` (12) |
| 2 | [`02_L481-1003.py.txt`](02_L481-1003.py.txt) | 481-1003 | 23.4 | DualViewController: `_set_active`..`restore_current` (12) |
| 3 | [`03_L1004-1537.py.txt`](03_L1004-1537.py.txt) | 1004-1537 | 23.6 | DualViewController: `_resolve_source_palette`..`destroy` (9) |

## Symbols

### `module`
- `format_dual_actor_label` 26-41 [1]

### `class DualViewController` (44-1537) [1-3]
- `__init__` 50-269 [1]
  - `_copy_dual_ruby` 224-227 [1]
- `toggle` 271-290 [1]
- `_sync_bottom_dock_controls` 292-301 [1]
- `_sync_all_script_after_dual_toggle` 303-324 [1]
- `_sync_source_ruler_alignment` 326-371 [1]
- `_sync_box_heights` 373-400 [1]
- `_sync_geometry_parity` 402-411 [1]
- `on_width_changed` 413-445 [1]
- `on_mode_changed` 447-452 [1]
- `_on_transform_changed` 454-476 [1]
- `_on_mode_changed` 478-479 [1]
- `_set_active` 481-546 [2]
- `_update_button_state` 548-564 [2]
- `_hide_raw_tab` 566-580 [2]
- `_restore_raw_tab_visibility` 582-603 [2]
- `_snapshot_for_index` 605-660 [2]
- `_format_original` 662-681 [2]
- `_original_box0_metadata` 683-709 [2]
- `_set_readonly_entry_text` 711-723 [2]
- `_set_source_body_mode` 725-763 [2]
- `_apply_source_ruby_theme` 765-788 [2]
- `refresh_source` 790-991 [2]
  - `_on_dual_source_done` 925-981 [2]
- `restore_current` 993-1002 [2]
- `_resolve_source_palette` 1004-1016 [3]
- `apply_theme` 1018-1090 [3]
- `_apply_pool_card_dual_layout` 1092-1153 [3]
- `_pool_slot_key` 1155-1158 [3]
- `populate_pool_card_source` 1160-1341 [3]
  - `_on_pool_card_done` 1284-1333 [3]
- `_apply_box0_card_dual_layout` 1343-1377 [3]
- `populate_box0_card_source` 1379-1431 [3]
- `_sync_pool_cards` 1433-1468 [3]
- `destroy` 1470-1537 [3]
