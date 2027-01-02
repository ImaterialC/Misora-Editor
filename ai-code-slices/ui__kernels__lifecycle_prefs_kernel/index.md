# `ui/kernels/lifecycle_prefs_kernel.py` — 1886L | 81.8 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:96ae9955e4bc
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `typing`, `ui`; 5 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-479.py.txt`](01_L1-479.py.txt) | 1-479 | 16.8 | module: `init_mecab_runtime`..`_release_tk_resources` (15) |
| 2 | [`02_L480-930.py.txt`](02_L480-930.py.txt) | 480-930 | 22.0 | module: `_on_root_destroy`..`_on_mecab_config_committed` (8) |
| 3 | [`03_L931-1387.py.txt`](03_L931-1387.py.txt) | 931-1387 | 22.2 | module: `_save_user_prefs`..`_build_window_title` (12) |
| 4 | [`04_L1388-1886.py.txt`](04_L1388-1886.py.txt) | 1388-1886 | 20.8 | module: `_refresh_opened_files_list`..`_close_all_documents_without_prompt` (12) |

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
- `_on_app_exit` 134-212 [1]
- `_teardown_app_resources` 215-224 [1]
- `_close_dialogs_and_hooks` 227-273 [1]
- `_stop_background_work` 276-329 [1]
- `_cancel_pending_jobs` 332-411 [1]
- `_release_tk_resources` 414-477 [1]
- `_on_root_destroy` 480-482 [2]
- `destroy` 485-587 [2]
- `_cleanup_config_tmp_file` 590-617 [2]
- `_load_user_prefs` 620-829 [2]
  - `_load_path` 698-700 [2]
- `_migrate_legacy_localhost_url` 832-853 [2]
- `_schedule_mecab_poll` 856-869 [2]
- `_poll_mecab_queue` 872-904 [2]
- `_on_mecab_config_committed` 907-928 [2]
- `_save_user_prefs` 931-1100 [3]
- `get_cdn_folder` 1103-1117 [3]
- `set_cdn_folder` 1120-1129 [3]
- `_maybe_open_first_run_wizard` 1132-1151 [3]
- `on_open_setup_wizard` 1154-1185 [3]
- `_apply_setup_wizard_result` 1188-1244 [3]
- `_detect_environment` 1247-1275 [3]
- `_on_debug_settings_changed` 1278-1289 [3]
- `_on_clear_debug_log_file` 1292-1295 [3]
- `_get_monitor_work_area` 1298-1308 [3]
- `_clear_card_registry` 1311-1355 [3]
- `_build_window_title` 1358-1385 [3]
- `_refresh_opened_files_list` 1388-1429 [4]
- `_on_opened_files_click` 1432-1451 [4]
- `_on_opened_files_step` 1454-1492 [4]
- `_on_opened_files_activate` 1495-1549 [4]
  - `_focusable` 1497-1503 [4]
- `_prune_document_caches` 1552-1642 [4]
  - `_matches_ctx` 1596-1603 [4]
- `_reset_editor_to_empty_state` 1645-1692 [4]
- `_confirm_document_close` 1695-1702 [4]
- `close_file` 1705-1785 [4]
- `close_others` 1788-1796 [4]
- `close_all_unmodified` 1799-1810 [4]
- `close_all_files` 1813-1825 [4]
- `_close_all_documents_without_prompt` 1828-1886 [4]
