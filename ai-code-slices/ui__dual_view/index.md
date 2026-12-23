# `ui/dual_view.py` — 1439L | 61.6 KB | `python_ast` (valid) | Base: `eeebbbf` | sha256-lf:b5b3ad658041
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `DualViewController` [1-3]

## Context
- **Imports:** `__future__`, `tkinter`, `typing`, `weakref`, `core`, `ui`
- **Classes:** `DualViewController` L43-1439 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-448.py.txt`](01_L1-448.py.txt) | 1-448 | 17.8 | module: `format_dual_actor_label`..`_on_mode_changed` (12) |
| 2 | [`02_L449-943.py.txt`](02_L449-943.py.txt) | 449-943 | 22.0 | DualViewController: `_set_active`..`refresh_source` (11) |
| 3 | [`03_L944-1439.py.txt`](03_L944-1439.py.txt) | 944-1439 | 21.7 | DualViewController: `restore_current`..`destroy` (10) |

## Symbols

### `module`
- `format_dual_actor_label` 25-40 [1]

### `class DualViewController` (43-1439) [1-3]
- `__init__` 49-238 [1]
  - `_copy_dual_ruby` 196-199 [1]
- `toggle` 240-259 [1]
- `_sync_bottom_dock_controls` 261-270 [1]
- `_sync_all_script_after_dual_toggle` 272-293 [1]
- `_sync_source_ruler_alignment` 295-337 [1]
- `_sync_box_heights` 339-368 [1]
- `_sync_geometry_parity` 370-379 [1]
- `on_width_changed` 381-413 [1]
- `on_mode_changed` 415-420 [1]
- `_on_transform_changed` 422-444 [1]
- `_on_mode_changed` 446-447 [1]
- `_set_active` 449-514 [2]
- `_update_button_state` 516-530 [2]
- `_hide_raw_tab` 532-546 [2]
- `_restore_raw_tab_visibility` 548-569 [2]
- `_snapshot_for_index` 571-626 [2]
- `_format_original` 628-647 [2]
- `_original_box0_metadata` 649-675 [2]
- `_set_readonly_entry_text` 677-689 [2]
- `_set_source_body_mode` 691-729 [2]
- `_apply_source_ruby_theme` 731-753 [2]
- `refresh_source` 755-942 [2]
  - `_on_dual_source_done` 876-932 [2]
- `restore_current` 944-953 [3]
- `_resolve_source_palette` 955-967 [3]
- `apply_theme` 969-1023 [3]
- `_apply_pool_card_dual_layout` 1025-1086 [3]
- `_pool_slot_key` 1088-1091 [3]
- `populate_pool_card_source` 1093-1248 [3]
  - `_on_pool_card_done` 1191-1240 [3]
- `_apply_box0_card_dual_layout` 1250-1284 [3]
- `populate_box0_card_source` 1286-1337 [3]
- `_sync_pool_cards` 1339-1374 [3]
- `destroy` 1376-1439 [3]
