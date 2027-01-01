# `ui/ai_prompt_panel.py` — 1103L | 42.3 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:1a71854608e3
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `AIPromptPanel` [1-2]

## Context
- **Imports:** `__future__`, `sys`, `tkinter`, `typing`, `webbrowser`, `assets`, `core`, `ui`; 2 deferred
- **Classes:** `AIPromptPanel` L61-1103 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-547.py.txt`](01_L1-547.py.txt) | 1-547 | 20.1 | module: `_shift_hex_color`..`_on_focus_out` (14) |
| 2 | [`02_L548-1103.py.txt`](02_L548-1103.py.txt) | 548-1103 | 22.2 | AIPromptPanel: `_load_active_slot_into_widget`..`destroy` (21) |

## Symbols

### `module`
- `_shift_hex_color` 52-58 [1]

### `class AIPromptPanel` (61-1103) [1-2]
- `__init__` 64-338 [1]
- `_track_tooltip` 343-351 [1]
- `_is_app_tearing_down` 353-371 [1]
- `_get_store` 373-381 [1]
- `_get_quick_launch_urls` 383-391 [1]
- `_cancel_autosave_job` 393-403 [1]
- `_schedule_autosave` 405-416 [1]
- `_on_autosave_timer` 418-422 [1]
- `_on_tip_wrap_configure` 424-437 [1]
- `_is_alt_event` 442-444 [1]
- `_bind_local_shortcuts` 446-517 [1]
  - `_on_ctrl_z` 451-462 [1]
  - `_on_ctrl_redo` 464-471 [1]
  - `_on_ctrl_a` 473-483 [1]
  - `_on_ctrl_shift_t` 485-489 [1]
  - `_on_ctrl_t` 491-496 [1]
  - `_block_story_shortcut` 498-501 [1]
- `_on_text_modified` 519-530 [1]
- `_on_focus_out` 532-543 [1]
- `_load_active_slot_into_widget` 548-570 [2]
- `_sync_preset_button_styles` 572-580 [2]
- `sync_edits_to_memory` 582-598 [2]
- `flush_edits` 600-608 [2]
- `get_current_prompt_text` 610-619 [2]
- `select_preset` 621-634 [2]
- `on_reset_default` 636-651 [2]
- `_on_copy_clicked` 653-659 [2]
- `_on_copy_ordinary_clicked` 661-669 [2]
- `_on_paste_glossary_clicked` 671-676 [2]
- `_on_paste_ordinary_clicked` 678-685 [2]
- `_on_glossary_toggle_clicked` 687-698 [2]
- `refresh_glossary_status` 700-734 [2]
- `_open_quick_launch_options` 736-741 [2]
- `refresh_quick_launch_tooltips` 743-754 [2]
- `launch_target` 756-796 [2]
- `_load_pa03_icon` 798-817 [2]
- `_refresh_quick_launch_icons` 819-835 [2]
- `apply_theme` 840-1025 [2]
- `is_descendant_widget` 1027-1040 [2]
- `destroy` 1042-1103 [2]
