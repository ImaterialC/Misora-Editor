# `ui/kernels/adv_host_kernel.py` — 1844L | 76.4 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:f450a6a66f19
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `typing`, `ui`; 7 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-498.py.txt`](01_L1-498.py.txt) | 1-498 | 21.1 | module: `_commit_adv_change`..`_rebuild_quick_edit_widgets` (15) |
| 2 | [`02_L499-952.py.txt`](02_L499-952.py.txt) | 499-952 | 18.3 | module: `_refresh_quick_edit_pane`..`on_next_box` (11) |
| 3 | [`03_L953-1401.py.txt`](03_L953-1401.py.txt) | 953-1401 | 20.6 | module: `record_saved_baseline`..`_raise_dialogue_tags` (16) |
| 4 | [`04_L1402-1844.py.txt`](04_L1402-1844.py.txt) | 1402-1844 | 16.4 | module: `_apply_overflow_highlights`..`on_insert_playername` (11) |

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
- `on_clear_search_highlights` 324-366 [1]
- `_highlight_dialogue_matches` 369-417 [1]
- `_rebuild_quick_edit_widgets` 420-496 [1]
- `_refresh_quick_edit_pane` 499-585 [2]
- `_on_quick_edit_focus_out` 588-603 [2]
  - `_deferred` 590-599 [2]
- `_on_quick_edit_changed` 606-706 [2]
- `_flush_quick_edit_session` 709-775 [2]
- `_refresh_continuous_box_header` 778-791 [2]
- `_on_dialogue_key_up` 794-805 [2]
- `_on_dialogue_key_down` 808-819 [2]
- `_update_box0_char_counter` 822-830 [2]
- `_navigate_pinned_speaker` 833-869 [2]
- `on_prev_box` 872-911 [2]
- `on_next_box` 914-950 [2]
- `record_saved_baseline` 953-973 [3]
- `_adv_settings` 976-979 [3]
- `_adv_facts` 982-996 [3]
- `_adv_availability` 999-1005 [3]
- `_adv_flush` 1008-1038 [3]
- `_adv_propose` 1041-1060 [3]
- `_adv_forecast` 1063-1071 [3]
- `_refresh_native_adv` 1074-1087 [3]
- `_apply_native_adv` 1090-1131 [3]
- `_current_adv_state` 1134-1147 [3]
- `_clear_dialogue_estimate` 1150-1163 [3]
- `_measure_dialogue_metrics` 1166-1169 [3]
- `_measure_clean_dialogue` 1172-1201 [3]
- `_measure_dialogue_lines` 1204-1298 [3]
- `_update_char_overflow_indicator` 1301-1391 [3]
- `_raise_dialogue_tags` 1394-1399 [3]
- `_apply_overflow_highlights` 1402-1433 [4]
- `_apply_gutter_overflow_tag` 1436-1459 [4]
- `_cancel_ruler_retry` 1466-1473 [4]
- `_schedule_ruler_retry` 1476-1506 [4]
  - `_retry` 1491-1501 [4]
- `_ensure_ruler_map_hook` 1509-1524 [4]
  - `_on_map` 1517-1519 [4]
- `ensure_clean_editor_and_ruler_packed` 1527-1589 [4]
- `_draw_single_pixel_ruler` 1592-1757 [4]
  - `_try_label` 1691-1706 [4]
- `_schedule_pixel_ruler_redraw` 1760-1793 [4]
  - `_run` 1779-1788 [4]
- `_redraw_pixel_rulers` 1796-1835 [4]
- `on_revert_box` 1838-1840 [4]
- `on_insert_playername` 1843-1844 [4]
