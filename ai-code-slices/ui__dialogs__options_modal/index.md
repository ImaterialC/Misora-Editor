# `ui/dialogs/options_modal.py` — 1918L | 79.2 KB | `python_ast` (valid) | Base: `1f616d2` | sha256-lf:18bbff20190e
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `OptionsSettingsModal` [1-4]

## Context
- **Imports:** `__future__`, `copy`, `os`, `queue`, `sys`, `threading`, `pathlib`, `tkinter`, `typing`, `assets`, `core`, `ui`
- **Classes:** `OptionsSettingsModal` L97-1918 [1-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-540.py.txt`](01_L1-540.py.txt) | 1-540 | 22.0 | module: `_run_mecab_test_worker`..`_build_appearance` (14) |
| 2 | [`02_L541-1003.py.txt`](02_L541-1003.py.txt) | 541-1003 | 18.8 | OptionsSettingsModal: `_display_font_name`..`_bind_scoped_mousewheel` (25) |
| 3 | [`03_L1004-1467.py.txt`](03_L1004-1467.py.txt) | 1004-1467 | 20.7 | OptionsSettingsModal: `_build_mtl_xuat`..`_on_browse_mecab_exe` (11) |
| 4 | [`04_L1468-1918.py.txt`](04_L1468-1918.py.txt) | 1468-1918 | 17.7 | OptionsSettingsModal: `_on_browse_mecab_dic`..`close` (13) |

## Symbols

### `module`
- `_run_mecab_test_worker` 65-78 [1]
- `_committed_mecab_config` 81-83 [1]
- `_default_prefs` 86-94 [1]

### `class OptionsSettingsModal` (97-1918) [1-4]
- `__init__` 100-193 [1]
- `_role` 195-198 [1]
- `_refresh_modal_theme` 200-254 [1]
  - `_walk` 224-251 [1]
- `_load_pa03_icon` 256-275 [1]
- `_refresh_quick_launch_icons` 277-300 [1]
- `_track_tooltip` 302-306 [1]
- `_track_trace` 308-313 [1]
- `_clear_page` 315-370 [1]
- `show_category` 372-394 [1]
- `_section_title` 396-415 [1]
- `_build_appearance` 417-539 [1]
- `_display_font_name` 541-546 [2]
- `_normalized_font_name` 548-554 [2]
- `_active_preset` 556-564 [2]
- `_apply_preset_to_vars` 566-575 [2]
- `_normalize_color` 577-592 [2]
- `_active_preset_for_values` 594-599 [2]
- `_choose_color` 601-610 [2]
- `_sync_swatch` 612-620 [2]
- `_on_live_preview_toggled` 622-627 [2]
- `_on_appearance_changed` 629-636 [2]
- `_resolve_preview_font_tuple` 638-666 [2]
- `_update_preview_sample` 668-674 [2]
- `_collect_appearance` 676-698 [2]
- `_apply_appearance` 700-718 [2]
- `_restore_original_appearance` 720-728 [2]
- `reset_defaults` 730-741 [2]
- `apply_and_save` 743-749 [2]
- `open_fonts_folder` 751-764 [2]
- `_button_grid` 766-807 [2]
- `_build_paths` 809-913 [2]
- `_sync_external_editor_row` 915-938 [2]
- `_on_browse_external_editor` 940-951 [2]
- `_on_clear_external_editor` 953-958 [2]
- `_path_row` 960-975 [2]
- `_bind_scoped_mousewheel` 977-1002 [2]
  - `_on_wheel` 979-987 [2]
  - `_ignore_wheel` 989-990 [2]
  - `_walk` 992-999 [2]
- `_build_mtl_xuat` 1004-1099 [3]
  - `changed` 1042-1045 [3]
- `_build_mecab_section` 1101-1293 [3]
- `_set_mecab_spawn_hold` 1295-1314 [3]
- `_refresh_mecab_surfaces_after_hold_release` 1316-1333 [3]
- `_set_mecab_status` 1335-1345 [3]
- `_build_mecab_candidate_config` 1347-1368 [3]
- `_mecab_draft_matches_committed` 1370-1375 [3]
- `_sync_mecab_controls_state` 1377-1406 [3]
- `_on_mecab_path_draft_edited` 1408-1438 [3]
- `_on_mecab_option_draft_changed` 1440-1449 [3]
- `_on_browse_mecab_exe` 1451-1466 [3]
- `_on_browse_mecab_dic` 1468-1482 [4]
- `_cancel_mecab_test` 1484-1500 [4]
- `_save_mecab_settings` 1502-1532 [4]
- `_test_mecab_settings` 1534-1587 [4]
  - `_poll_result` 1565-1581 [4]
- `_build_ai_quick_launch` 1589-1685 [4]
- `_set_ql_feedback` 1687-1696 [4]
- `_validate_quick_launch_row` 1698-1716 [4]
- `_validate_all_quick_launch_rows` 1718-1748 [4]
- `_reset_quick_launch_defaults` 1750-1759 [4]
- `_save_quick_launch_urls` 1761-1785 [4]
- `_build_debug` 1787-1850 [4]
- `_popout_debug_console` 1852-1859 [4]
- `close` 1861-1918 [4]
