# `ui/dialogs/options_modal.py` — 1364L | 56.5 KB | `python_ast` (valid) | Base: `0e7d520` | sha256-lf:087ffe5c6cb4
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `OptionsSettingsModal` [1-3]

## Context
- **Imports:** `__future__`, `copy`, `os`, `sys`, `pathlib`, `tkinter`, `typing`, `assets`, `core`, `ui`
- **Classes:** `OptionsSettingsModal` L59-1364 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-481.py.txt`](01_L1-481.py.txt) | 1-481 | 19.9 | module: `_default_prefs`..`_build_appearance` (12) |
| 2 | [`02_L482-917.py.txt`](02_L482-917.py.txt) | 482-917 | 17.8 | OptionsSettingsModal: `_display_font_name`..`_path_row` (24) |
| 3 | [`03_L918-1364.py.txt`](03_L918-1364.py.txt) | 918-1364 | 18.8 | OptionsSettingsModal: `_bind_scoped_mousewheel`..`close` (11) |

## Symbols

### `module`
- `_default_prefs` 48-56 [1]

### `class OptionsSettingsModal` (59-1364) [1-3]
- `__init__` 62-142 [1]
- `_role` 144-147 [1]
- `_refresh_modal_theme` 149-203 [1]
  - `_walk` 173-200 [1]
- `_load_pa03_icon` 205-224 [1]
- `_refresh_quick_launch_icons` 226-249 [1]
- `_track_tooltip` 251-255 [1]
- `_track_trace` 257-262 [1]
- `_clear_page` 264-311 [1]
- `show_category` 313-335 [1]
- `_section_title` 337-356 [1]
- `_build_appearance` 358-480 [1]
- `_display_font_name` 482-487 [2]
- `_normalized_font_name` 489-495 [2]
- `_active_preset` 497-505 [2]
- `_apply_preset_to_vars` 507-516 [2]
- `_normalize_color` 518-533 [2]
- `_active_preset_for_values` 535-540 [2]
- `_choose_color` 542-551 [2]
- `_sync_swatch` 553-561 [2]
- `_on_live_preview_toggled` 563-568 [2]
- `_on_appearance_changed` 570-577 [2]
- `_resolve_preview_font_tuple` 579-607 [2]
- `_update_preview_sample` 609-615 [2]
- `_collect_appearance` 617-639 [2]
- `_apply_appearance` 641-659 [2]
- `_restore_original_appearance` 661-669 [2]
- `reset_defaults` 671-682 [2]
- `apply_and_save` 684-690 [2]
- `open_fonts_folder` 692-705 [2]
- `_button_grid` 707-748 [2]
- `_build_paths` 750-854 [2]
- `_sync_external_editor_row` 856-879 [2]
- `_on_browse_external_editor` 881-892 [2]
- `_on_clear_external_editor` 894-899 [2]
- `_path_row` 901-916 [2]
- `_bind_scoped_mousewheel` 918-943 [3]
  - `_on_wheel` 920-928 [3]
  - `_ignore_wheel` 930-931 [3]
  - `_walk` 933-940 [3]
- `_build_mtl_xuat` 945-1039 [3]
  - `changed` 983-986 [3]
- `_build_ai_quick_launch` 1041-1137 [3]
- `_set_ql_feedback` 1139-1148 [3]
- `_validate_quick_launch_row` 1150-1168 [3]
- `_validate_all_quick_launch_rows` 1170-1200 [3]
- `_reset_quick_launch_defaults` 1202-1211 [3]
- `_save_quick_launch_urls` 1213-1237 [3]
- `_build_debug` 1239-1302 [3]
- `_popout_debug_console` 1304-1311 [3]
- `close` 1313-1364 [3]
