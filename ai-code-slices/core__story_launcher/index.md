# `core/story_launcher.py` — 2972L | 142.4 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:e330cb5bfcfd
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `os`, `re`, `sqlite3`, `subprocess`, `sys`, `threading`, `time`, `zipfile`, `zlib`, `collections`, `concurrent`, `datetime`, `pathlib`, `.`, `.bundle_io`, `.story_family`, `.story_files`, `.story_config`, `.story_dispatch`; 20 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-506.py.txt`](01_L1-506.py.txt) | 1-506 | 23.6 | module: `_option`..`_scan_libraries` (14) |
| 2 | [`02_L507-1016.py.txt`](02_L507-1016.py.txt) | 507-1016 | 23.6 | module: `_counts`..`_format_truth_versions` (16) |
| 3 | [`03_L1017-1503.py.txt`](03_L1017-1503.py.txt) | 1017-1503 | 23.2 | module: `_active_run_summary_line`..`_resolve` (8) |
| 4 | [`04_L1504-2025.py.txt`](04_L1504-2025.py.txt) | 1504-2025 | 25.2 | module: `_scope`..`_installed_action` (10) |
| 5 | [`05_L2026-2521.py.txt`](05_L2026-2521.py.txt) | 2026-2521 | 23.7 | module: `_make_audit_progress`..`_integrity_hub_cli` (8) |
| 6 | [`06_L2522-2972.py.txt`](06_L2522-2972.py.txt) | 2522-2972 | 23.2 | module: `installed_tools`..`handoff` (4) |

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
- `_format_truth_versions` 992-1014 [2]
- `_active_run_summary_line` 1017-1046 [3]
- `_inbox_zip_count` 1049-1058 [3]
- `_show_runs` 1061-1257 [3]
  - `_path_row` 1072-1078 [3]
- `_collect_all` 1260-1289 [3]
- `watch_active_runs` 1292-1341 [3]
- `_resume` 1344-1427 [3]
- `_menu` 1430-1472 [3]
- `_resolve` 1482-1501 [3]
- `_scope` 1504-1508 [4]
- `_backup_corrupt_config` 1511-1520 [4]
- `_collect_active_views` 1523-1530 [4]
- `_open_unified_dashboard` 1533-1545 [4]
- `_pause_after_action` 1548-1554 [4]
- `_launcher` 1557-1736 [4]
  - `_live_views` 1565-1579 [4]
- `_report_installed` 1739-1789 [4]
- `_pick_installed` 1792-1844 [4]
- `_retranslate` 1847-1878 [4]
- `_installed_action` 1881-2023 [4]
  - `select` 1888-1893 [4]
- `_make_audit_progress` 2026-2039 [5]
  - `callback` 2032-2037 [5]
- `_confirm_batch` 2042-2051 [5]
- `_run_batch_revert` 2054-2087 [5]
- `_run_batch_rename` 2090-2105 [5]
- `_run_batch_repair` 2108-2123 [5]
- `_resolve_duplicates_cli` 2126-2232 [5]
- `_review_unresolved_cli` 2235-2302 [5]
- `_integrity_hub_cli` 2305-2519 [5]
- `installed_tools` 2522-2703 [6]
  - `_scan_integrity` 2583-2592 [6]
- `episodes` 2706-2785 [6]
  - `_dir_files` 2712-2717 [6]
- `_build_dashboard_view` 2788-2922 [6]
  - `_slug_from_url` 2803-2810 [6]
- `handoff` 2925-2972 [6]
