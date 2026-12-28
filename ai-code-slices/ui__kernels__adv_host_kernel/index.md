# `ui/kernels/adv_host_kernel.py` — 1617L | 68.6 KB | `python_ast` (valid) | Base: `4f6d128` | sha256-lf:ec21462e742d
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `typing`, `ui`; 3 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-559.py.txt`](01_L1-559.py.txt) | 1-559 | 24.3 | module: `_commit_adv_change`..`_refresh_quick_edit_pane` (16) |
| 2 | [`02_L560-1084.py.txt`](02_L560-1084.py.txt) | 560-1084 | 22.0 | module: `_on_quick_edit_focus_out`..`_apply_native_adv` (19) |
| 3 | [`03_L1085-1617.py.txt`](03_L1085-1617.py.txt) | 1085-1617 | 22.3 | module: `_current_adv_state`..`on_insert_playername` (14) |

## Symbols

### `module`
- `_commit_adv_change` 10-61 [1]
- `_assign_speaker_to_current_box` 64-68 [1]
- `_append_speaker_attribute` 71-76 [1]
- `_prompt_append_speaker_attribute` 79-115 [1]
  - `_safe_close` 101-103 [1]
  - `_commit` 105-109 [1]
- `_on_card_focus_in` 118-129 [1]
- `_sync_header_controls_for_card` 132-188 [1]
- `_copy_single_card_dialogue` 191-197 [1]
- `_card_shortcut_wrap` 200-210 [1]
- `_reset_speaker_pin` 213-230 [1]
- `_on_toggle_pin_speaker` 233-261 [1]
- `_on_size_dropdown_clicked` 264-282 [1]
- `on_insert_font_size` 285-315 [1]
- `on_clear_search_highlights` 318-351 [1]
- `_highlight_dialogue_matches` 354-389 [1]
- `_rebuild_quick_edit_widgets` 392-468 [1]
- `_refresh_quick_edit_pane` 471-557 [1]
- `_on_quick_edit_focus_out` 560-575 [2]
  - `_deferred` 562-571 [2]
- `_on_quick_edit_changed` 578-676 [2]
- `_flush_quick_edit_session` 679-745 [2]
- `_refresh_continuous_box_header` 748-761 [2]
- `_on_dialogue_key_up` 764-772 [2]
- `_on_dialogue_key_down` 775-783 [2]
- `_update_box0_char_counter` 786-794 [2]
- `_navigate_pinned_speaker` 797-833 [2]
- `on_prev_box` 836-870 [2]
- `on_next_box` 873-904 [2]
- `record_saved_baseline` 907-927 [2]
- `_adv_settings` 930-933 [2]
- `_adv_facts` 936-950 [2]
- `_adv_availability` 953-959 [2]
- `_adv_flush` 962-992 [2]
- `_adv_propose` 995-1014 [2]
- `_adv_forecast` 1017-1025 [2]
- `_refresh_native_adv` 1028-1038 [2]
- `_apply_native_adv` 1041-1082 [2]
- `_current_adv_state` 1085-1098 [3]
- `_clear_dialogue_estimate` 1101-1114 [3]
- `_measure_dialogue_metrics` 1117-1120 [3]
- `_measure_clean_dialogue` 1123-1146 [3]
- `_measure_dialogue_lines` 1149-1243 [3]
- `_update_char_overflow_indicator` 1246-1336 [3]
- `_raise_dialogue_tags` 1339-1344 [3]
- `_apply_overflow_highlights` 1347-1378 [3]
- `_apply_gutter_overflow_tag` 1381-1404 [3]
- `_draw_single_pixel_ruler` 1407-1533 [3]
  - `_try_label` 1471-1486 [3]
- `_schedule_pixel_ruler_redraw` 1536-1567 [3]
  - `_run` 1553-1562 [3]
- `_redraw_pixel_rulers` 1570-1608 [3]
- `on_revert_box` 1611-1613 [3]
- `on_insert_playername` 1616-1617 [3]
