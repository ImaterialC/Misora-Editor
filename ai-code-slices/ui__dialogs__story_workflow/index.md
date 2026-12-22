# `ui/dialogs/story_workflow.py` — 1509L | 54.8 KB | `python_ast` (valid) | Base: `c4bf794` | sha256-lf:018b0729f9ac
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `StoryWorkflowDialog` [1-3]

## Context
- **Imports:** `__future__`, `collections`, `os`, `pathlib`, `queue`, `threading`, `tkinter`, `typing`, `assets`, `core`, `ui`
- **Classes (2):**
  - `_StoryReviewConfirmDialog(tk.Toplevel)` L166-371 [1]
  - `StoryWorkflowDialog(tk.Toplevel)` L374-1509 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-514.py.txt`](01_L1-514.py.txt) | 1-514 | 18.0 | module: `_compute_palette`..`_update_env_note` (15) |
| 2 | [`02_L515-1012.py.txt`](02_L515-1012.py.txt) | 515-1012 | 17.8 | StoryWorkflowDialog: `_on_save_paths`..`_set_busy` (8) |
| 3 | [`03_L1013-1509.py.txt`](03_L1013-1509.py.txt) | 1013-1509 | 19.0 | StoryWorkflowDialog: `_row_display_detail`..`close` (22) |

## Symbols

### `module`
- `_compute_palette` 76-153 [1]
- `_center_on_parent` 156-163 [1]

### `class _StoryReviewConfirmDialog` (166-371) [1]
- `__init__` 169-198 [1]
- `_build_ui` 200-336 [1]
- `_sync_approve_state` 338-342 [1]
- `_finish` 344-361 [1]
- `_on_approve` 363-365 [1]
- `_on_cancel` 367-368 [1]
- `force_close` 370-371 [1]

### `class StoryWorkflowDialog` (374-1509) [1-3]
- `__init__` 377-463 [1]
- `_read_saved_config` 468-469 [1]
- `_current_form_config` 471-473 [1]
- `_read_raw_config` 475-479 [1]
- `_current_paths` 481-488 [1]
- `_update_env_note` 490-513 [1]
- `_on_save_paths` 515-533 [2]
- `_on_clear_saved_paths` 535-546 [2]
- `_browse_path` 548-568 [2]
- `_build_ui` 573-953 [2]
- `_toggle_paths_panel` 955-970 [2]
- `_set_output` 972-981 [2]
- `_on_copy_output` 983-994 [2]
- `_set_busy` 996-1011 [2]
- `_row_display_detail` 1016-1024 [3]
- `_row_tag` 1026-1041 [3]
- `_update_summary_label` 1043-1067 [3]
- `_apply_filters` 1069-1110 [3]
- `_patch_row_in_tree` 1112-1130 [3]
- `_selected_ids` 1132-1135 [3]
- `_spawn_worker` 1140-1158 [3]
  - `_runner` 1148-1153 [3]
- `_ensure_poll` 1160-1167 [3]
- `_poll_queue` 1169-1201 [3]
- `_on_refresh` 1206-1208 [3]
- `_start_scan` 1210-1236 [3]
- `_selected_send_route` 1238-1243 [3]
- `_selected_install_route` 1245-1250 [3]
- `_on_send` 1252-1286 [3]
- `_on_install` 1288-1319 [3]
- `_handle_error` 1321-1325 [3]
- `_handle_scan_ok` 1327-1336 [3]
- `_handle_send_ok` 1338-1362 [3]
- `_handle_install_ok` 1364-1399 [3]
- `_open_next_review` 1401-1441 [3]
  - `_on_decision` 1413-1439 [3]
- `_on_escape` 1443-1445 [3]
- `close` 1450-1509 [3]
