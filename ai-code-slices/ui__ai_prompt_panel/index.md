# `ui/ai_prompt_panel.py` — 915L | 34.7 KB | `python_ast` (valid) | Base: `6e79650` | sha256-lf:0059a2f7d385
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AIPromptPanel` [1-2]

## Context
- **Imports:** `__future__`, `tkinter`, `typing`, `webbrowser`, `assets`, `core`, `ui`
- **Classes:** `AIPromptPanel` L60-915 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-459.py.txt`](01_L1-459.py.txt) | 1-459 | 16.4 | module: `_shift_hex_color`..`_on_focus_out` (14) |
| 2 | [`02_L460-915.py.txt`](02_L460-915.py.txt) | 460-915 | 18.3 | AIPromptPanel: `_load_active_slot_into_widget`..`destroy` (16) |

## Symbols

### `module`
- `_shift_hex_color` 51-57 [1]

### `class AIPromptPanel` (60-915) [1-2]
- `__init__` 63-252 [1]
- `_track_tooltip` 257-265 [1]
- `_is_app_tearing_down` 267-285 [1]
- `_get_store` 287-295 [1]
- `_get_quick_launch_urls` 297-305 [1]
- `_cancel_autosave_job` 307-317 [1]
- `_schedule_autosave` 319-330 [1]
- `_on_autosave_timer` 332-336 [1]
- `_on_tip_wrap_configure` 338-351 [1]
- `_is_alt_event` 356-359 [1]
- `_bind_local_shortcuts` 361-432 [1]
  - `_on_ctrl_z` 366-377 [1]
  - `_on_ctrl_redo` 379-386 [1]
  - `_on_ctrl_a` 388-398 [1]
  - `_on_ctrl_shift_t` 400-404 [1]
  - `_on_ctrl_t` 406-411 [1]
  - `_block_story_shortcut` 413-416 [1]
- `_on_text_modified` 434-445 [1]
- `_on_focus_out` 447-458 [1]
- `_load_active_slot_into_widget` 463-485 [2]
- `_sync_preset_button_styles` 487-495 [2]
- `sync_edits_to_memory` 497-513 [2]
- `flush_edits` 515-523 [2]
- `get_current_prompt_text` 525-534 [2]
- `select_preset` 536-549 [2]
- `on_reset_default` 551-566 [2]
- `_on_copy_clicked` 568-574 [2]
- `_open_quick_launch_options` 576-581 [2]
- `refresh_quick_launch_tooltips` 583-594 [2]
- `launch_target` 596-636 [2]
- `_load_pa03_icon` 638-657 [2]
- `_refresh_quick_launch_icons` 659-675 [2]
- `apply_theme` 680-846 [2]
- `is_descendant_widget` 848-861 [2]
- `destroy` 863-915 [2]
