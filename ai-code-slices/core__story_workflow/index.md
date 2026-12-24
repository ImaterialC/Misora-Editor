# `core/story_workflow.py` — 1734L | 76.9 KB | `python_ast` (valid) | Base: `ef3f434` | sha256-lf:cb730b3acb69
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `Library` [2-3]

## Context
- **Imports:** `__future__`, `argparse`, `json`, `os`, `re`, `secrets`, `sqlite3`, `stat`, `subprocess`, `sys`, `tempfile`, `time`, `zipfile`, `collections`, `contextlib`, `dataclasses`, `pathlib`, `typing`, `.`, `.bundle_io`, `.glossary_v4`, `.lipsync_others`, `.story_family`, `.story_files`, `.story_packet`; 2 deferred
- **Classes (3):**
  - `WorkflowPaths` L77-87 [1]
  - `InstalledBundle` L307-315 [1]
  - `Library` L669-1345 [2-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-468.py.txt`](01_L1-468.py.txt) | 1-468 | 16.8 | module: `validate_output_subdir`..`_scan_redirected_resources` (15) |
| 2 | [`02_L469-935.py.txt`](02_L469-935.py.txt) | 469-935 | 21.1 | module: `_paths_overlap_resolved`..`dispatch` (28) |
| 3 | [`03_L936-1347.py.txt`](03_L936-1347.py.txt) | 936-1347 | 21.9 | Library: `replay`..`remove` (10) |
| 4 | [`04_L1348-1734.py.txt`](04_L1348-1734.py.txt) | 1348-1734 | 17.2 | module: `sum_counts`..`main` (14) |

## Symbols

### `module`
- `validate_output_subdir` 90-104 [1]
- `normalize_workflow_config` 107-119 [1]
- `load_misora_config` 122-135 [1]
- `save_workflow_config` 138-170 [1]
- `_is_translation_root` 173-177 [1]
- `_is_cdn_root` 180-184 [1]
- `_safe_child_dirs` 187-193 [1]
- `_regular_db` 196-200 [1]
- `discover_workflow_paths` 203-241 [1]
- `resolve_workflow_paths` 244-304 [1]
- `_latest_manifest` 317-335 [1]
- `_read` 338-344 [1]
- `_classify_resource_path` 347-381 [1]
- `_raise_scan_error` 384-385 [1]
- `_scan_redirected_resources` 388-467 [1]
- `_paths_overlap_resolved` 469-472 [2]
- `_git` 475-497 [2]
- `_infer_web_repo` 500-505 [2]
- `_validate_web_repo` 508-546 [2]
- `_sync_web_repo` 549-551 [2]
- `_resolve_config_path` 553-559 [2]
- `select_targets` 590-622 [2]
- `manifest_rows` 625-640 [2]
- `lock` 643-653 [2]
- `checked` 656-657 [2]
- `read_record` 660-666 [2]
- `sum_counts` 1348-1352 [4]
- `choose` 1355-1363 [4]
- `_pick_path` 1366-1389 [4]
- `_configure` 1392-1411 [4]
- `_settings` 1414-1428 [4]
- `_collect_now` 1431-1458 [4]
- `_start` 1461-1484 [4]
- `_undo_latest` 1487-1504 [4]
- `_browse` 1507-1514 [4]
- `_show_runs` 1517-1533 [4]
- `_menu` 1536-1565 [4]
- `_resolve` 1571-1578 [4]
- `_launcher` 1581-1639 [4]
- `main` 1642-1725 [4]

### `class WorkflowPaths` (77-87) [1]

### `class InstalledBundle` (307-315) [1]

### `class Library` (669-1345) [2-3]
- `__init__` 670-690 [2]
- `source` 692-697 [2]
- `read_run` 699-700 [2]
- `scan` 702-770 [2]
- `inspect` 772-784 [2]
- `snapshot` 786-788 [2]
- `status` 790-806 [2]
- `show` 808-818 [2]
- `exchange` 820-821 [2]
- `result` 823-827 [2]
- `receipt` 829-830 [2]
- `eligible` 832-845 [2]
- `dispatch_db` 847-853 [2]
- `create` 855-872 [2]
- `persist` 874-877 [2]
- `current` 879-883 [2]
- `dispatch` 885-934 [2]
- `replay` 936-968 [3]
- `prepare` 970-996 [3]
- `review` 998-1001 [3]
- `episodes` 1003-1042 [3]
- `handoff` 1044-1068 [3]
- `apply` 1070-1153 [3]
  - `report_movie` 1121-1125 [3]
  - `occupied` 1130-1132 [3]
- `web` 1155-1167 [3]
- `send` 1169-1256 [3]
- `collect` 1258-1315 [3]
- `remove` 1317-1345 [3]
