# `ui/dialogs/mtl_settings_dialog.py` — 1179L | 53.2 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:3517d7720e76
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `MTLSettingsDialog` [1-3]

## Context
- **Imports:** `__future__`, `queue`, `sys`, `threading`, `tkinter`, `typing`, `assets`, `core`, `ui`, `.mtl_assistant_dialog`, `misora`
- **Classes (2):**
  - `MTLSettingsDialog(tk.Toplevel)` L49-1001 [1-3]
  - `AIPromptSettingsDialog(tk.Toplevel)` L1006-1179 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-497.py.txt`](01_L1-497.py.txt) | 1-497 | 25.0 | module: `run_atlas_detect_worker`..`__init__` (2) |
| 2 | [`02_L498-842.py.txt`](02_L498-842.py.txt) | 498-842 | 15.3 | MTLSettingsDialog: `_bind_scoped_mousewheel`..`_sync_test_button_state` (16) |
| 3 | [`03_L843-1179.py.txt`](03_L843-1179.py.txt) | 843-1179 | 12.9 | MTLSettingsDialog: `_on_test_connection`..`_save_and_close` (14) |

## Symbols

### `module`
- `run_atlas_detect_worker` 40-46 [1]

### `class MTLSettingsDialog` (49-1001) [1-3]
- `__init__` 51-496 [1]
  - `_split_dpapi` 87-91 [1]
  - `_toggle_key` 199-200 [1]
  - `_toggle_custom_tok` 264-265 [1]
  - `_clear_dpapi_custom` 270-275 [1]
  - `_track` 439-441 [1]
  - `_on_local_url_edit` 443-451 [1]
  - `_on_custom_url_edit` 453-461 [1]
  - `_on_atlas_path_edit` 463-472 [1]
  - `_on_custom_tok_edit` 474-479 [1]
- `_bind_scoped_mousewheel` 498-523 [2]
  - `_on_wheel` 500-508 [2]
  - `_ignore_wheel` 510-511 [2]
  - `_walk` 513-520 [2]
- `_browse_atlas_python` 525-533 [2]
- `_browse_atlas_dir` 535-542 [2]
- `_schedule_atlas_validation` 544-558 [2]
- `_normalize_and_validate_atlas` 560-588 [2]
- `_on_atlas_auto_detect` 590-610 [2]
- `_schedule_atlas_detect_poll` 612-621 [2]
- `_poll_atlas_detect` 623-675 [2]
- `_cancel_in_flight_test` 677-694 [2]
- `_cleanup_and_close` 696-735 [2]
- `_on_cancel` 737-738 [2]
- `_open_ai_prompt` 740-742 [2]
- `_get_draft_config` 744-787 [2]
- `_has_unsaved_edits` 789-793 [2]
- `_test_gate_reason` 795-823 [2]
- `_sync_test_button_state` 825-841 [2]
- `_on_test_connection` 843-885 [3]
  - `worker` 868-882 [3]
- `_schedule_poll` 887-895 [3]
- `_poll_worker_queue` 897-916 [3]
- `_on_close` 918-919 [3]
- `_commit_save` 921-995 [3]
  - `_sync_dpapi_state` 951-955 [3]
- `_on_apply` 997-998 [3]
- `_on_save` 1000-1001 [3]

### `class AIPromptSettingsDialog` (1006-1179) [3]
- `__init__` 1008-1129 [3]
- `_restore_prev_grab` 1131-1140 [3]
- `_on_cancel` 1142-1144 [3]
- `_reset_default` 1146-1148 [3]
- `_copy_prompt_now` 1150-1154 [3]
- `_apply_settings_to_app` 1156-1160 [3]
- `_save_and_close` 1162-1179 [3]
