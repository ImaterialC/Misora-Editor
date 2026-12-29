# `tests/test_pa01_layout_helpers.py` — 806L | 36.2 KB | `python_ast` (valid) | Base: `e3ea7ed` | sha256-lf:69d2bd481d1a
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestPA01LayoutHelpers` [1-2]

## Context
- **Imports:** `__future__`, `unittest`, `types`, `ui`; 19 deferred
- **Classes (6):**
  - `FakeWidget` L38-74 [1]
  - `FakeCanvas(FakeWidget)` L77-83 [1]
  - `FakeMenu` L86-96 [1]
  - `FakeTooltip` L99-106 [1]
  - `TestPA01LayoutHelpers(unittest.TestCase)` L109-622 [1-2]
  - `TestV153DialogueResize(unittest.TestCase)` L625-802 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-403.py.txt`](01_L1-403.py.txt) | 1-403 | 17.2 | module: `__init__`..`test_right_rail_stays_visible_when_drawer_closed_across_wide_and_narrow` (25) |
| 2 | [`02_L404-806.py.txt`](02_L404-806.py.txt) | 404-806 | 19.0 | TestPA01LayoutHelpers: `test_collapse_left_panel_if_narrow_only_collapses_below_threshold`..`test_adv_inspector_describe_and_help_text` (16) |

## Symbols

### `class FakeWidget` (38-74) [1]
- `__init__` 39-46 [1]
- `winfo_exists` 48-49 [1]
- `winfo_manager` 51-52 [1]
- `winfo_class` 54-55 [1]
- `cget` 57-58 [1]
- `configure` 60-62 [1]
- `pack` 66-68 [1]
- `pack_forget` 70-71 [1]
- `grid_columnconfigure` 73-74 [1]

### `class FakeCanvas` (77-83) [1]
- `__init__` 78-80 [1]
- `itemconfigure` 82-83 [1]

### `class FakeMenu` (86-96) [1]
- `__init__` 87-89 [1]
- `entrycget` 91-92 [1]
- `entryconfigure` 94-96 [1]

### `class FakeTooltip` (99-106) [1]
- `__init__` 100-102 [1]
- `set_text` 104-106 [1]

### `class TestPA01LayoutHelpers` (109-622) [1-2]
- `test_delete_artificial_action_state_and_sync_box_actions` 110-138 [1]
- `test_empirical_tier_matrix_palette_and_tolerance_wrap` 140-157 [1]
- `test_box_action_state_covers_document_and_selection_reasons` 159-185 [1]
- `test_box_action_sync_updates_live_controls_independently_and_idempotently` 187-233 [1]
- `test_select_box_gutter_and_fallback_placements_are_deterministic` 235-274 [1]
- `test_adaptive_controls_compact_then_restore_with_pixel_safe_image_widths` 276-321 [1]
- `test_header_grid_uses_balanced_tracks_wide_and_relaxed_tracks_narrow` 323-335 [1]
- `test_snap_mode_collapses_and_restores_only_previously_visible_panels` 337-363 [1]
- `test_right_rail_stays_visible_when_drawer_closed_across_wide_and_narrow` 365-402 [1]
- `test_collapse_left_panel_if_narrow_only_collapses_below_threshold` 404-438 [2]
- `test_text_select_all_targets_active_editor_and_preserves_widget_api` 440-465 [2]
  - cls `TextWidget` 441-458 [2]
    - `__init__` 442-443 [2]
    - `winfo_exists` 445-446 [2]
    - `focus_set` 448-449 [2]
    - `tag_add` 451-452 [2]
    - `mark_set` 454-455 [2]
    - `see` 457-458 [2]
- `test_voice_cue_is_ellipsized_but_tooltip_keeps_full_source` 467-483 [2]
  - cls `Tooltip` 468-469 [2]
- `test_segmented_view_mode_uses_readable_selected_and_unselected_colors` 485-504 [2]
- `test_nav_counter_format_and_three_mode_select_toggle_helpers` 506-580 [2]
- `test_box0_summary_57d_5l_measurement_and_tooltip_helper` 582-599 [2]
- `test_box_cluster_palette_is_theme_aware_and_wcag_accessible` 601-609 [2]
- `test_unrealized_sentinel_width_does_not_trigger_compact_or_narrow_mode` 611-622 [2]

### `class TestV153DialogueResize` (625-802) [2]
- `_widths` 628-632 [2]
- `test_measure_resize_widths_and_invalid_measure` 634-655 [2]
- `test_profile_validation` 657-673 [2]
- `test_horizontal_boundaries_exact_and_pm1` 675-691 [2]
- `test_vertical_boundaries_and_selected_step` 693-711 [2]
- `test_confidence_gates` 713-745 [2]
- `test_unavailable_inputs_and_legacy_adapter` 747-770 [2]
- `test_adv_inspector_describe_and_help_text` 772-802 [2]
