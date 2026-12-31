# `ui/kernels/lifecycle_prefs_kernel.py` — 1881L | 81.7 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:4e191ff1c590
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `typing`, `ui`; 4 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-482.py.txt`](01_L1-482.py.txt) | 1-482 | 17.1 | module: `init_mecab_runtime`..`_release_tk_resources` (15) |
| 2 | [`02_L483-925.py.txt`](02_L483-925.py.txt) | 483-925 | 21.6 | module: `_on_root_destroy`..`_on_mecab_config_committed` (8) |
| 3 | [`03_L926-1382.py.txt`](03_L926-1382.py.txt) | 926-1382 | 22.2 | module: `_save_user_prefs`..`_build_window_title` (12) |
| 4 | [`04_L1383-1881.py.txt`](04_L1383-1881.py.txt) | 1383-1881 | 20.8 | module: `_refresh_opened_files_list`..`_close_all_documents_without_prompt` (12) |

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
- `_load_user_prefs` 623-824 [2]
  - `_load_path` 698-700 [2]
- `_migrate_legacy_localhost_url` 827-848 [2]
- `_schedule_mecab_poll` 851-864 [2]
- `_poll_mecab_queue` 867-899 [2]
- `_on_mecab_config_committed` 902-923 [2]
- `_save_user_prefs` 926-1095 [3]
- `get_cdn_folder` 1098-1112 [3]
- `set_cdn_folder` 1115-1124 [3]
- `_maybe_open_first_run_wizard` 1127-1146 [3]
- `on_open_setup_wizard` 1149-1180 [3]
- `_apply_setup_wizard_result` 1183-1239 [3]
- `_detect_environment` 1242-1270 [3]
- `_on_debug_settings_changed` 1273-1284 [3]
- `_on_clear_debug_log_file` 1287-1290 [3]
- `_get_monitor_work_area` 1293-1303 [3]
- `_clear_card_registry` 1306-1350 [3]
- `_build_window_title` 1353-1380 [3]
- `_refresh_opened_files_list` 1383-1424 [4]
- `_on_opened_files_click` 1427-1446 [4]
- `_on_opened_files_step` 1449-1487 [4]
- `_on_opened_files_activate` 1490-1544 [4]
  - `_focusable` 1492-1498 [4]
- `_prune_document_caches` 1547-1637 [4]
  - `_matches_ctx` 1591-1598 [4]
- `_reset_editor_to_empty_state` 1640-1687 [4]
- `_confirm_document_close` 1690-1697 [4]
- `close_file` 1700-1780 [4]
- `close_others` 1783-1791 [4]
- `close_all_unmodified` 1794-1805 [4]
- `close_all_files` 1808-1820 [4]
- `_close_all_documents_without_prompt` 1823-1881 [4]
