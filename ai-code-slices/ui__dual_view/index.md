# `ui/dual_view.py` — 1527L | 65.5 KB | `python_ast` (valid) | Base: `6a8a7a1` | sha256-lf:91f35bae2b74
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `DualViewController` [1-3]

## Context
- **Imports:** `__future__`, `tkinter`, `typing`, `weakref`, `core`, `ui`; 1 deferred
- **Classes:** `DualViewController` L44-1527 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-477.py.txt`](01_L1-477.py.txt) | 1-477 | 19.0 | module: `format_dual_actor_label`..`_on_mode_changed` (12) |
| 2 | [`02_L478-999.py.txt`](02_L478-999.py.txt) | 478-999 | 23.3 | DualViewController: `_set_active`..`restore_current` (12) |
| 3 | [`03_L1000-1527.py.txt`](03_L1000-1527.py.txt) | 1000-1527 | 23.3 | DualViewController: `_resolve_source_palette`..`destroy` (9) |

## Symbols

### `module`
- `format_dual_actor_label` 26-41 [1]

### `class DualViewController` (44-1527) [1-3]
- `__init__` 50-266 [1]
  - `_copy_dual_ruby` 224-227 [1]
- `toggle` 268-287 [1]
- `_sync_bottom_dock_controls` 289-298 [1]
- `_sync_all_script_after_dual_toggle` 300-321 [1]
- `_sync_source_ruler_alignment` 323-368 [1]
- `_sync_box_heights` 370-397 [1]
- `_sync_geometry_parity` 399-408 [1]
- `on_width_changed` 410-442 [1]
- `on_mode_changed` 444-449 [1]
- `_on_transform_changed` 451-473 [1]
- `_on_mode_changed` 475-476 [1]
- `_set_active` 478-543 [2]
- `_update_button_state` 545-561 [2]
- `_hide_raw_tab` 563-577 [2]
- `_restore_raw_tab_visibility` 579-600 [2]
- `_snapshot_for_index` 602-657 [2]
- `_format_original` 659-678 [2]
- `_original_box0_metadata` 680-706 [2]
- `_set_readonly_entry_text` 708-720 [2]
- `_set_source_body_mode` 722-760 [2]
- `_apply_source_ruby_theme` 762-784 [2]
- `refresh_source` 786-987 [2]
  - `_on_dual_source_done` 921-977 [2]
- `restore_current` 989-998 [2]
- `_resolve_source_palette` 1000-1012 [3]
- `apply_theme` 1014-1083 [3]
- `_apply_pool_card_dual_layout` 1085-1146 [3]
- `_pool_slot_key` 1148-1151 [3]
- `populate_pool_card_source` 1153-1332 [3]
  - `_on_pool_card_done` 1275-1324 [3]
- `_apply_box0_card_dual_layout` 1334-1368 [3]
- `populate_box0_card_source` 1370-1421 [3]
- `_sync_pool_cards` 1423-1458 [3]
- `destroy` 1460-1527 [3]
