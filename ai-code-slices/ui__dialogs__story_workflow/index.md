# `ui/dialogs/story_workflow.py` — 1474L | 53.7 KB | `python_ast` (valid) | Base: `a71f197` | sha256-lf:ec7062346a63
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `StoryWorkflowDialog` [1-3]

## Context
- **Imports:** `__future__`, `collections`, `os`, `pathlib`, `queue`, `threading`, `tkinter`, `typing`, `assets`, `core`, `ui`
- **Classes (2):**
  - `_StoryReviewConfirmDialog(tk.Toplevel)` L164-369 [1]
  - `StoryWorkflowDialog(tk.Toplevel)` L372-1474 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-493.py.txt`](01_L1-493.py.txt) | 1-493 | 17.3 | module: `_compute_palette`..`_update_env_note` (14) |
| 2 | [`02_L494-987.py.txt`](02_L494-987.py.txt) | 494-987 | 17.7 | StoryWorkflowDialog: `_on_save_paths`..`_set_busy` (8) |
| 3 | [`03_L988-1474.py.txt`](03_L988-1474.py.txt) | 988-1474 | 18.7 | StoryWorkflowDialog: `_row_display_detail`..`close` (22) |

## Symbols

### `module`
- `_compute_palette` 74-151 [1]
- `_center_on_parent` 154-161 [1]

### `class _StoryReviewConfirmDialog` (164-369) [1]
- `__init__` 167-196 [1]
- `_build_ui` 198-334 [1]
- `_sync_approve_state` 336-340 [1]
- `_finish` 342-359 [1]
- `_on_approve` 361-363 [1]
- `_on_cancel` 365-366 [1]
- `force_close` 368-369 [1]

### `class StoryWorkflowDialog` (372-1474) [1-3]
- `__init__` 375-461 [1]
- `_read_saved_config` 466-467 [1]
- `_current_form_config` 469-471 [1]
- `_current_paths` 473-475 [1]
- `_update_env_note` 477-492 [1]
- `_on_save_paths` 494-512 [2]
- `_on_clear_saved_paths` 514-525 [2]
- `_browse_path` 527-547 [2]
- `_build_ui` 552-932 [2]
- `_toggle_paths_panel` 934-949 [2]
- `_set_output` 951-960 [2]
- `_on_copy_output` 962-973 [2]
- `_set_busy` 975-986 [2]
- `_row_display_detail` 991-999 [3]
- `_row_tag` 1001-1016 [3]
- `_update_summary_label` 1018-1039 [3]
- `_apply_filters` 1041-1082 [3]
- `_patch_row_in_tree` 1084-1102 [3]
- `_selected_ids` 1104-1107 [3]
- `_spawn_worker` 1112-1130 [3]
  - `_runner` 1120-1125 [3]
- `_ensure_poll` 1132-1139 [3]
- `_poll_queue` 1141-1173 [3]
- `_on_refresh` 1178-1180 [3]
- `_start_scan` 1182-1201 [3]
- `_selected_send_route` 1203-1208 [3]
- `_selected_install_route` 1210-1215 [3]
- `_on_send` 1217-1251 [3]
- `_on_install` 1253-1284 [3]
- `_handle_error` 1286-1290 [3]
- `_handle_scan_ok` 1292-1301 [3]
- `_handle_send_ok` 1303-1327 [3]
- `_handle_install_ok` 1329-1364 [3]
- `_open_next_review` 1366-1406 [3]
  - `_on_decision` 1378-1404 [3]
- `_on_escape` 1408-1410 [3]
- `close` 1415-1474 [3]
