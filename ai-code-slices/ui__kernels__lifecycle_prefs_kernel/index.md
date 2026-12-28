# `ui/kernels/lifecycle_prefs_kernel.py` — 1863L | 80.4 KB | `python_ast` (valid) | Base: `4f6d128` | sha256-lf:5b8807398fb5
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `typing`, `ui`; 3 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-482.py.txt`](01_L1-482.py.txt) | 1-482 | 17.1 | module: `init_mecab_runtime`..`_release_tk_resources` (15) |
| 2 | [`02_L483-923.py.txt`](02_L483-923.py.txt) | 483-923 | 21.4 | module: `_on_root_destroy`..`_on_mecab_config_committed` (8) |
| 3 | [`03_L924-1408.py.txt`](03_L924-1408.py.txt) | 924-1408 | 23.0 | module: `_save_user_prefs`..`_refresh_opened_files_list` (13) |
| 4 | [`04_L1409-1863.py.txt`](04_L1409-1863.py.txt) | 1409-1863 | 18.8 | module: `_on_opened_files_click`..`_close_all_documents_without_prompt` (11) |

## Symbols

### `module`
- `init_mecab_runtime` 10-12 [1]
- `restore_window_state` 15-37 [1]
- `_close_splash_safely` 40-47 [1]
- `withdraw` 50-54 [1]
- `deiconify` 57-60 [1]
- `_clamp_window_to_work_area` 63-91 [1]
- `_install_exception_hooks` 94-109 [1]
  - `_sys_excepthook` 98-106 [1]
- `report_callback_exception` 112-119 [1]
- `_confirm_workspace_close` 122-131 [1]
- `_on_app_exit` 134-215 [1]
- `_teardown_app_resources` 218-227 [1]
- `_close_dialogs_and_hooks` 230-276 [1]
- `_stop_background_work` 279-332 [1]
- `_cancel_pending_jobs` 335-414 [1]
- `_release_tk_resources` 417-480 [1]
- `_on_root_destroy` 483-485 [2]
- `destroy` 488-590 [2]
- `_cleanup_config_tmp_file` 593-620 [2]
- `_load_user_prefs` 623-822 [2]
  - `_load_path` 698-700 [2]
- `_migrate_legacy_localhost_url` 825-846 [2]
- `_schedule_mecab_poll` 849-862 [2]
- `_poll_mecab_queue` 865-897 [2]
- `_on_mecab_config_committed` 900-921 [2]
- `_save_user_prefs` 924-1077 [3]
- `get_cdn_folder` 1080-1094 [3]
- `set_cdn_folder` 1097-1106 [3]
- `_maybe_open_first_run_wizard` 1109-1128 [3]
- `on_open_setup_wizard` 1131-1162 [3]
- `_apply_setup_wizard_result` 1165-1221 [3]
- `_detect_environment` 1224-1252 [3]
- `_on_debug_settings_changed` 1255-1266 [3]
- `_on_clear_debug_log_file` 1269-1272 [3]
- `_get_monitor_work_area` 1275-1285 [3]
- `_clear_card_registry` 1288-1332 [3]
- `_build_window_title` 1335-1362 [3]
- `_refresh_opened_files_list` 1365-1406 [3]
- `_on_opened_files_click` 1409-1428 [4]
- `_on_opened_files_step` 1431-1469 [4]
- `_on_opened_files_activate` 1472-1526 [4]
  - `_focusable` 1474-1480 [4]
- `_prune_document_caches` 1529-1619 [4]
  - `_matches_ctx` 1573-1580 [4]
- `_reset_editor_to_empty_state` 1622-1669 [4]
- `_confirm_document_close` 1672-1679 [4]
- `close_file` 1682-1762 [4]
- `close_others` 1765-1773 [4]
- `close_all_unmodified` 1776-1787 [4]
- `close_all_files` 1790-1802 [4]
- `_close_all_documents_without_prompt` 1805-1863 [4]
