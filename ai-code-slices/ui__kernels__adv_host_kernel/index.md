# `ui/kernels/adv_host_kernel.py` — 1628L | 69.0 KB | `python_ast` (valid) | Base: `e3ea7ed` | sha256-lf:af4debf81844
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `typing`, `ui`; 6 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-565.py.txt`](01_L1-565.py.txt) | 1-565 | 24.5 | module: `_commit_adv_change`..`_refresh_quick_edit_pane` (16) |
| 2 | [`02_L566-1095.py.txt`](02_L566-1095.py.txt) | 566-1095 | 22.2 | module: `_on_quick_edit_focus_out`..`_apply_native_adv` (19) |
| 3 | [`03_L1096-1628.py.txt`](03_L1096-1628.py.txt) | 1096-1628 | 22.3 | module: `_current_adv_state`..`on_insert_playername` (14) |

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
- `on_insert_font_size` 285-321 [1]
- `on_clear_search_highlights` 324-357 [1]
- `_highlight_dialogue_matches` 360-395 [1]
- `_rebuild_quick_edit_widgets` 398-474 [1]
- `_refresh_quick_edit_pane` 477-563 [1]
- `_on_quick_edit_focus_out` 566-581 [2]
  - `_deferred` 568-577 [2]
- `_on_quick_edit_changed` 584-684 [2]
- `_flush_quick_edit_session` 687-753 [2]
- `_refresh_continuous_box_header` 756-769 [2]
- `_on_dialogue_key_up` 772-780 [2]
- `_on_dialogue_key_down` 783-791 [2]
- `_update_box0_char_counter` 794-802 [2]
- `_navigate_pinned_speaker` 805-841 [2]
- `on_prev_box` 844-878 [2]
- `on_next_box` 881-912 [2]
- `record_saved_baseline` 915-935 [2]
- `_adv_settings` 938-941 [2]
- `_adv_facts` 944-958 [2]
- `_adv_availability` 961-967 [2]
- `_adv_flush` 970-1000 [2]
- `_adv_propose` 1003-1022 [2]
- `_adv_forecast` 1025-1033 [2]
- `_refresh_native_adv` 1036-1049 [2]
- `_apply_native_adv` 1052-1093 [2]
- `_current_adv_state` 1096-1109 [3]
- `_clear_dialogue_estimate` 1112-1125 [3]
- `_measure_dialogue_metrics` 1128-1131 [3]
- `_measure_clean_dialogue` 1134-1157 [3]
- `_measure_dialogue_lines` 1160-1254 [3]
- `_update_char_overflow_indicator` 1257-1347 [3]
- `_raise_dialogue_tags` 1350-1355 [3]
- `_apply_overflow_highlights` 1358-1389 [3]
- `_apply_gutter_overflow_tag` 1392-1415 [3]
- `_draw_single_pixel_ruler` 1418-1544 [3]
  - `_try_label` 1482-1497 [3]
- `_schedule_pixel_ruler_redraw` 1547-1578 [3]
  - `_run` 1564-1573 [3]
- `_redraw_pixel_rulers` 1581-1619 [3]
- `on_revert_box` 1622-1624 [3]
- `on_insert_playername` 1627-1628 [3]
