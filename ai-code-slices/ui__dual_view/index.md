# `ui/dual_view.py` — 1440L | 61.6 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:5fa173ed6d50
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `DualViewController` [1-3]

## Context
- **Imports:** `__future__`, `tkinter`, `typing`, `weakref`, `core`, `ui`
- **Classes:** `DualViewController` L44-1440 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-449.py.txt`](01_L1-449.py.txt) | 1-449 | 17.8 | module: `format_dual_actor_label`..`_on_mode_changed` (12) |
| 2 | [`02_L450-944.py.txt`](02_L450-944.py.txt) | 450-944 | 22.0 | DualViewController: `_set_active`..`refresh_source` (11) |
| 3 | [`03_L945-1440.py.txt`](03_L945-1440.py.txt) | 945-1440 | 21.7 | DualViewController: `restore_current`..`destroy` (10) |

## Symbols

### `module`
- `format_dual_actor_label` 26-41 [1]

### `class DualViewController` (44-1440) [1-3]
- `__init__` 50-239 [1]
  - `_copy_dual_ruby` 197-200 [1]
- `toggle` 241-260 [1]
- `_sync_bottom_dock_controls` 262-271 [1]
- `_sync_all_script_after_dual_toggle` 273-294 [1]
- `_sync_source_ruler_alignment` 296-338 [1]
- `_sync_box_heights` 340-369 [1]
- `_sync_geometry_parity` 371-380 [1]
- `on_width_changed` 382-414 [1]
- `on_mode_changed` 416-421 [1]
- `_on_transform_changed` 423-445 [1]
- `_on_mode_changed` 447-448 [1]
- `_set_active` 450-515 [2]
- `_update_button_state` 517-531 [2]
- `_hide_raw_tab` 533-547 [2]
- `_restore_raw_tab_visibility` 549-570 [2]
- `_snapshot_for_index` 572-627 [2]
- `_format_original` 629-648 [2]
- `_original_box0_metadata` 650-676 [2]
- `_set_readonly_entry_text` 678-690 [2]
- `_set_source_body_mode` 692-730 [2]
- `_apply_source_ruby_theme` 732-754 [2]
- `refresh_source` 756-943 [2]
  - `_on_dual_source_done` 877-933 [2]
- `restore_current` 945-954 [3]
- `_resolve_source_palette` 956-968 [3]
- `apply_theme` 970-1024 [3]
- `_apply_pool_card_dual_layout` 1026-1087 [3]
- `_pool_slot_key` 1089-1092 [3]
- `populate_pool_card_source` 1094-1249 [3]
  - `_on_pool_card_done` 1192-1241 [3]
- `_apply_box0_card_dual_layout` 1251-1285 [3]
- `populate_box0_card_source` 1287-1338 [3]
- `_sync_pool_cards` 1340-1375 [3]
- `destroy` 1377-1440 [3]
