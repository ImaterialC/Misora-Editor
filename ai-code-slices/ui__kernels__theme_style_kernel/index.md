# `ui/kernels/theme_style_kernel.py` — 1796L | 71.8 KB | `python_ast` (valid) | Base: `6a8a7a1` | sha256-lf:0ff7aecae9c5
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `typing`, `ui`; 15 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-555.py.txt`](01_L1-555.py.txt) | 1-555 | 23.3 | module: `_apply_windows_title_bar_theme`..`_apply_theme_and_fonts_live` (16) |
| 2 | [`02_L556-1088.py.txt`](02_L556-1088.py.txt) | 556-1088 | 19.6 | module: `_apply_theme_preset`..`_apply_styles` (4) |
| 3 | [`03_L1089-1436.py.txt`](03_L1089-1436.py.txt) | 1089-1436 | 15.0 | module: `_is_widget_packed`..`_render_dialogue_preview_frame` (8) |
| 4 | [`04_L1437-1796.py.txt`](04_L1437-1796.py.txt) | 1437-1796 | 13.9 | module: `_get_or_create_compiled_style_tag`..`_get_54d_reference_safe_w` (13) |

## Symbols

### `module`
- `_apply_windows_title_bar_theme` 10-16 [1]
- `_on_toplevel_map_win_chrome` 19-30 [1]
- `get_icon` 33-35 [1]
- `_detect_active_preset_name` 38-43 [1]
- `_is_dark_color` 46-48 [1]
- `_is_light_theme` 51-53 [1]
- `_shift_hex` 56-63 [1]
- `_tag_role` 66-69 [1]
- `get_dialogue_font_family` 72-74 [1]
- `set_dialogue_font_family` 77-79 [1]
- `get_dialogue_font_size` 82-84 [1]
- `set_dialogue_font_size` 87-89 [1]
- `_get_available_font_families` 92-96 [1]
- `_resolve_active_dialogue_font_parts` 99-103 [1]
- `_get_dialogue_font_tuple` 106-117 [1]
- `_apply_theme_and_fonts_live` 120-553 [1]
  - `walk` 152-300 [1]
  - `_walk_toplevels` 306-315 [1]
- `_apply_theme_preset` 556-569 [2]
- `_sweep_cstyle_tags` 572-578 [2]
- `_configure_editor_rich_tags` 581-649 [2]
- `_apply_styles` 652-1086 [2]
  - `_configure_toggle_style` 707-753 [2]
- `_is_widget_packed` 1089-1093 [3]
- `_on_toggle_edit_ribbon` 1096-1098 [3]
- `_on_toggle_line_numbers` 1101-1154 [3]
- `_on_toggle_column_ruler` 1157-1192 [3]
- `_update_gutter_clean` 1195-1208 [3]
- `_highlight_secret_whitespace` 1211-1216 [3]
- `_hide_dialogue_preview_and_restore_editor` 1219-1228 [3]
- `_render_dialogue_preview_frame` 1231-1434 [3]
  - `_sync_preview_scrollregion` 1362-1379 [3]
- `_get_or_create_compiled_style_tag` 1437-1473 [4]
- `_insert_compiled_ngui_text` 1476-1609 [4]
  - `emit_styled_run` 1496-1527 [4]
- `_highlight_ngui_tags` 1612-1651 [4]
- `_sync_gd_scroll_bounds` 1654-1665 [4]
- `_on_gd_scrollbar` 1668-1673 [4]
- `_on_gd_mousewheel` 1676-1696 [4]
- `_auto_resize_dialogue_box` 1699-1716 [4]
- `_highlight_active_card_header` 1719-1739 [4]
- `_highlight_ngui_tags_for_widget` 1742-1757 [4]
- `_get_dialogue_measure_font` 1760-1780 [4]
- `_get_ruler_measure_font` 1783-1785 [4]
- `_get_tier_reference_widths` 1788-1791 [4]
- `_get_54d_reference_safe_w` 1794-1796 [4]
