# `ui/dialogs/options_modal.py` — 1306L | 54.0 KB | `python_ast` (valid) | Base: `f76bd66` | sha256-lf:7b92e00e0020
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `OptionsSettingsModal` [1-3]

## Context
- **Imports:** `__future__`, `copy`, `os`, `sys`, `pathlib`, `tkinter`, `typing`, `assets`, `core`, `ui`
- **Classes:** `OptionsSettingsModal` L59-1306 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-479.py.txt`](01_L1-479.py.txt) | 1-479 | 19.9 | module: `_default_prefs`..`_build_appearance` (12) |
| 2 | [`02_L480-891.py.txt`](02_L480-891.py.txt) | 480-891 | 16.8 | OptionsSettingsModal: `_display_font_name`..`_on_browse_external_editor` (22) |
| 3 | [`03_L892-1306.py.txt`](03_L892-1306.py.txt) | 892-1306 | 17.3 | OptionsSettingsModal: `_on_clear_external_editor`..`close` (12) |

## Symbols

### `module`
- `_default_prefs` 48-56 [1]

### `class OptionsSettingsModal` (59-1306) [1-3]
- `__init__` 62-141 [1]
- `_role` 143-146 [1]
- `_refresh_modal_theme` 148-202 [1]
  - `_walk` 172-199 [1]
- `_load_pa03_icon` 204-223 [1]
- `_refresh_quick_launch_icons` 225-248 [1]
- `_track_tooltip` 250-254 [1]
- `_track_trace` 256-261 [1]
- `_clear_page` 263-309 [1]
- `show_category` 311-333 [1]
- `_section_title` 335-354 [1]
- `_build_appearance` 356-478 [1]
- `_display_font_name` 480-485 [2]
- `_normalized_font_name` 487-493 [2]
- `_active_preset` 495-503 [2]
- `_apply_preset_to_vars` 505-514 [2]
- `_normalize_color` 516-531 [2]
- `_active_preset_for_values` 533-538 [2]
- `_choose_color` 540-549 [2]
- `_sync_swatch` 551-559 [2]
- `_on_live_preview_toggled` 561-566 [2]
- `_on_appearance_changed` 568-575 [2]
- `_resolve_preview_font_tuple` 577-605 [2]
- `_update_preview_sample` 607-613 [2]
- `_collect_appearance` 615-637 [2]
- `_apply_appearance` 639-657 [2]
- `_restore_original_appearance` 659-667 [2]
- `reset_defaults` 669-680 [2]
- `apply_and_save` 682-688 [2]
- `open_fonts_folder` 690-703 [2]
- `_button_grid` 705-746 [2]
- `_build_paths` 748-852 [2]
- `_sync_external_editor_row` 854-877 [2]
- `_on_browse_external_editor` 879-890 [2]
- `_on_clear_external_editor` 892-897 [3]
- `_path_row` 899-914 [3]
- `_build_mtl_xuat` 916-982 [3]
  - `changed` 940-943 [3]
- `_build_ai_quick_launch` 984-1080 [3]
- `_set_ql_feedback` 1082-1091 [3]
- `_validate_quick_launch_row` 1093-1111 [3]
- `_validate_all_quick_launch_rows` 1113-1143 [3]
- `_reset_quick_launch_defaults` 1145-1154 [3]
- `_save_quick_launch_urls` 1156-1180 [3]
- `_build_debug` 1182-1245 [3]
- `_popout_debug_console` 1247-1254 [3]
- `close` 1256-1306 [3]
