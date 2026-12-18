# `tests/test_v15_s04_layout_drawer_controls.py` — 534L | 27.8 KB | `python_ast` (valid) | Base: `54e2ac4` | sha256-lf:74b2d6016928
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestV15S04LayoutDrawerControls` [1-2]

## Context
- **Imports:** `__future__`, `json`, `shutil`, `sys`, `tempfile`, `tkinter`, `unittest`, `pathlib`, `PIL`, `misora`, `core`
- **Classes:** `TestV15S04LayoutDrawerControls(unittest.TestCase)` L49-530 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-215.py.txt`](01_L1-215.py.txt) | 1-215 | 11.2 | module: `_collect_descendants`..`test_probe_1_pa01_four_row_layout_and_interim_controls` (5) |
| 2 | [`02_L216-534.py.txt`](02_L216-534.py.txt) | 216-534 | 16.5 | TestV15S04LayoutDrawerControls: `test_probe_2_drawer_repeated_toggle_preserves_state_and_skips_expensive_rebuilds`..`test_guard_2_shortcut_router_and_native_edit_keys_preserved` (7) |

## Symbols

### `module`
- `_collect_descendants` 41-46 [1]

### `class TestV15S04LayoutDrawerControls` (49-530) [1-2]
- `setUp` 52-72 [1]
- `tearDown` 74-83 [1]
- `_create_sample_doc` 85-93 [1]
- `test_probe_1_pa01_four_row_layout_and_interim_controls` 98-214 [1]
- `test_probe_2_drawer_repeated_toggle_preserves_state_and_skips_expensive_rebuilds` 216-323 [2]
  - `spy_update_views` 251-253 [2]
  - `spy_render_cont` 255-257 [2]
  - `spy_update_raw` 259-261 [2]
- `test_probe_3_search_tab_double_click_opens_find_bar` 325-339 [2]
- `test_probe_4_mtl_enabled_engines_moved_to_translator_menu` 341-375 [2]
- `test_probe_5_mtl_arrows_point_left_and_refresh_icon_loaded` 377-413 [2]
- `test_probe_6_checkbox_radio_contrast_both_themes` 415-482 [2]
- `test_guard_1_mtl_all_script_drawer_still_exact_2_text_widgets` 487-511 [2]
- `test_guard_2_shortcut_router_and_native_edit_keys_preserved` 513-530 [2]
