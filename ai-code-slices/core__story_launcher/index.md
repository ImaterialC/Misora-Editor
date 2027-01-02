# `core/story_launcher.py` — 3130L | 150.0 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:54cde3711583
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `os`, `re`, `sqlite3`, `subprocess`, `sys`, `threading`, `time`, `zipfile`, `zlib`, `collections`, `concurrent`, `datetime`, `pathlib`, `.`, `.bundle_io`, `.story_family`, `.story_files`, `.story_config`, `.story_dispatch`; 25 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-429.py.txt`](01_L1-429.py.txt) | 1-429 | 20.5 | module: `_option`..`_probe_workspace` (13) |
| 2 | [`02_L430-892.py.txt`](02_L430-892.py.txt) | 430-892 | 20.8 | module: `_scan_libraries`..`_show_reset_menu` (12) |
| 3 | [`03_L893-1300.py.txt`](03_L893-1300.py.txt) | 893-1300 | 19.2 | module: `_show_reset_preview`..`_collect_all` (9) |
| 4 | [`04_L1301-1800.py.txt`](04_L1301-1800.py.txt) | 1301-1800 | 23.9 | module: `watch_active_runs`..`_report_installed` (11) |
| 5 | [`05_L1801-2273.py.txt`](05_L1801-2273.py.txt) | 1801-2273 | 22.4 | module: `_pick_installed`..`_resolve_duplicates_cli` (9) |
| 6 | [`06_L2274-2679.py.txt`](06_L2274-2679.py.txt) | 2274-2679 | 19.9 | module: `_search_browse_cli`..`_integrity_hub_cli` (3) |
| 7 | [`07_L2680-3130.py.txt`](07_L2680-3130.py.txt) | 2680-3130 | 23.2 | module: `installed_tools`..`handoff` (4) |

## Symbols

### `module`
- `_option` 38-41 [1]
- `choose` 44-56 [1]
- `_pick_path` 59-86 [1]
- `_configure` 89-109 [1]
- `_settings` 112-251 [1]
- `_collect_now` 254-284 [1]
- `_choose_dispatch` 287-316 [1]
- `_targets` 324-331 [1]
- `_episodes` 334-335 [1]
- `_active` 338-339 [1]
- `_app_version` 342-351 [1]
- `_inspect_glossary_health` 354-377 [1]
- `_probe_workspace` 380-427 [1]
- `_scan_libraries` 430-504 [2]
  - `_scan_one` 469-486 [2]
- `_counts` 507-509 [2]
- `_target_menu` 512-526 [2]
- `_select_runs` 529-556 [2]
- `_preflight_github_if_needed` 559-581 [2]
- `_confirm_preflight` 584-668 [2]
- `_start` 671-763 [2]
- `_check_db` 766-770 [2]
- `_undo_latest` 773-799 [2]
- `_browse` 802-847 [2]
- `_run_choices` 850-855 [2]
- `_show_reset_menu` 874-890 [2]
- `_show_reset_preview` 893-927 [3]
- `reset_action` 930-955 [3]
- `_reset_menu` 958-981 [3]
- `hold_options` 984-997 [3]
- `_format_truth_versions` 1000-1022 [3]
- `_active_run_summary_line` 1025-1054 [3]
- `_inbox_zip_count` 1057-1066 [3]
- `_show_runs` 1069-1266 [3]
  - `_path_row` 1080-1086 [3]
- `_collect_all` 1269-1298 [3]
- `watch_active_runs` 1301-1350 [4]
- `_resume` 1353-1436 [4]
- `_menu` 1439-1481 [4]
- `_resolve` 1491-1510 [4]
- `_scope` 1513-1517 [4]
- `_backup_corrupt_config` 1520-1529 [4]
- `_collect_active_views` 1532-1539 [4]
- `_open_unified_dashboard` 1542-1554 [4]
- `_pause_after_action` 1557-1563 [4]
- `_launcher` 1566-1745 [4]
  - `_live_views` 1574-1588 [4]
- `_report_installed` 1748-1798 [4]
- `_pick_installed` 1801-1853 [5]
- `_retranslate` 1856-1887 [5]
- `_installed_action` 1890-2045 [5]
  - `select` 1897-1902 [5]
- `_make_audit_progress` 2048-2061 [5]
  - `callback` 2054-2059 [5]
- `_confirm_batch` 2064-2073 [5]
- `_run_batch_revert` 2076-2111 [5]
- `_run_batch_rename` 2114-2129 [5]
- `_run_batch_repair` 2132-2147 [5]
- `_resolve_duplicates_cli` 2150-2271 [5]
- `_search_browse_cli` 2274-2329 [6]
- `_review_unresolved_cli` 2332-2442 [6]
- `_integrity_hub_cli` 2445-2677 [6]
- `installed_tools` 2680-2861 [7]
  - `_scan_integrity` 2741-2750 [7]
- `episodes` 2864-2943 [7]
  - `_dir_files` 2870-2875 [7]
- `_build_dashboard_view` 2946-3080 [7]
  - `_slug_from_url` 2961-2968 [7]
- `handoff` 3083-3130 [7]
