# `ui/dual_view.py` — 1533L | 66.2 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:9f3bba6d809f
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `DualViewController` [1-3]

## Context
- **Imports:** `__future__`, `tkinter`, `typing`, `weakref`, `core`, `ui`; 5 deferred
- **Classes:** `DualViewController` L44-1533 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-480.py.txt`](01_L1-480.py.txt) | 1-480 | 19.2 | module: `format_dual_actor_label`..`_on_mode_changed` (12) |
| 2 | [`02_L481-1011.py.txt`](02_L481-1011.py.txt) | 481-1011 | 23.8 | DualViewController: `_set_active`..`_resolve_source_palette` (13) |
| 3 | [`03_L1012-1533.py.txt`](03_L1012-1533.py.txt) | 1012-1533 | 23.2 | DualViewController: `apply_theme`..`destroy` (8) |

## Symbols

### `module`
- `format_dual_actor_label` 26-41 [1]

### `class DualViewController` (44-1533) [1-3]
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
- `_set_active` 481-547 [2]
- `_update_button_state` 549-565 [2]
- `_hide_raw_tab` 567-581 [2]
- `_restore_raw_tab_visibility` 583-604 [2]
- `_snapshot_for_index` 606-654 [2]
  - `fingerprint` 626-632 [2]
- `_format_original` 656-675 [2]
- `_original_box0_metadata` 677-703 [2]
- `_set_readonly_entry_text` 705-717 [2]
- `_set_source_body_mode` 719-757 [2]
- `_apply_source_ruby_theme` 759-782 [2]
- `refresh_source` 784-985 [2]
  - `_on_dual_source_done` 919-975 [2]
- `restore_current` 987-996 [2]
- `_resolve_source_palette` 998-1010 [2]
- `apply_theme` 1012-1084 [3]
- `_apply_pool_card_dual_layout` 1086-1147 [3]
- `_pool_slot_key` 1149-1152 [3]
- `populate_pool_card_source` 1154-1336 [3]
  - `_on_pool_card_done` 1279-1328 [3]
- `_apply_box0_card_dual_layout` 1338-1372 [3]
- `populate_box0_card_source` 1374-1426 [3]
- `_sync_pool_cards` 1428-1463 [3]
- `destroy` 1465-1533 [3]
