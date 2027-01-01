# `core/story_launcher.py` — 2435L | 115.2 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:98df1c22fb76
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `os`, `re`, `sqlite3`, `subprocess`, `sys`, `threading`, `time`, `zipfile`, `zlib`, `collections`, `concurrent`, `datetime`, `pathlib`, `.`, `.bundle_io`, `.story_family`, `.story_files`, `.story_config`, `.story_dispatch`; 13 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-506.py.txt`](01_L1-506.py.txt) | 1-506 | 23.6 | module: `_option`..`_scan_libraries` (14) |
| 2 | [`02_L507-991.py.txt`](02_L507-991.py.txt) | 507-991 | 22.4 | module: `_counts`..`hold_options` (15) |
| 3 | [`03_L992-1463.py.txt`](03_L992-1463.py.txt) | 992-1463 | 22.5 | module: `_format_truth_versions`..`_menu` (8) |
| 4 | [`04_L1464-1950.py.txt`](04_L1464-1950.py.txt) | 1464-1950 | 22.5 | module: `_resolve`..`_run_batch_revert` (13) |
| 5 | [`05_L1951-2435.py.txt`](05_L1951-2435.py.txt) | 1951-2435 | 24.2 | module: `_run_batch_rename`..`handoff` (6) |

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
- `_scan_libraries` 430-504 [1]
  - `_scan_one` 469-486 [1]
- `_counts` 507-509 [2]
- `_target_menu` 512-526 [2]
- `_select_runs` 529-556 [2]
- `_preflight_github_if_needed` 559-581 [2]
- `_confirm_preflight` 584-668 [2]
- `_start` 671-755 [2]
- `_check_db` 758-762 [2]
- `_undo_latest` 765-791 [2]
- `_browse` 794-839 [2]
- `_run_choices` 842-847 [2]
- `_show_reset_menu` 866-882 [2]
- `_show_reset_preview` 885-919 [2]
- `reset_action` 922-947 [2]
- `_reset_menu` 950-973 [2]
- `hold_options` 976-989 [2]
- `_format_truth_versions` 992-1014 [3]
- `_active_run_summary_line` 1017-1046 [3]
- `_inbox_zip_count` 1049-1058 [3]
- `_show_runs` 1061-1246 [3]
  - `_path_row` 1072-1078 [3]
- `_collect_all` 1249-1278 [3]
- `watch_active_runs` 1281-1330 [3]
- `_resume` 1333-1416 [3]
- `_menu` 1419-1461 [3]
- `_resolve` 1471-1490 [4]
- `_scope` 1493-1497 [4]
- `_backup_corrupt_config` 1500-1509 [4]
- `_collect_active_views` 1512-1515 [4]
- `_open_unified_dashboard` 1518-1530 [4]
- `_pause_after_action` 1533-1539 [4]
- `_launcher` 1542-1721 [4]
  - `_live_views` 1550-1564 [4]
- `_report_installed` 1724-1760 [4]
- `_retranslate` 1763-1794 [4]
- `_installed_action` 1797-1884 [4]
- `_make_audit_progress` 1887-1900 [4]
  - `callback` 1893-1898 [4]
- `_confirm_batch` 1903-1912 [4]
- `_run_batch_revert` 1915-1948 [4]
- `_run_batch_rename` 1951-1966 [5]
- `_run_batch_repair` 1969-1984 [5]
- `installed_tools` 1987-2166 [5]
  - `_rescan_integrity` 2024-2030 [5]
- `episodes` 2169-2248 [5]
  - `_dir_files` 2175-2180 [5]
- `_build_dashboard_view` 2251-2385 [5]
  - `_slug_from_url` 2266-2273 [5]
- `handoff` 2388-2435 [5]
