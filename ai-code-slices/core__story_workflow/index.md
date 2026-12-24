# `core/story_workflow.py` — 1264L | 54.0 KB | `python_ast` (valid) | Base: `62dec78` | sha256-lf:8c516342fbc6
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `Library` [2-3]

## Context
- **Imports:** `__future__`, `argparse`, `collections`, `dataclasses`, `contextlib`, `secrets`, `time`, `json`, `os`, `pathlib`, `re`, `stat`, `subprocess`, `sys`, `typing`, `zipfile`, `sqlite3`, `tempfile`, `.`, `.glossary_v4`, `.story_packet`, `.story_family`, `.bundle_io`, `.lipsync_others`, `.story_files`; 2 deferred
- **Classes (3):**
  - `WorkflowPaths` L75-85 [1]
  - `InstalledBundle` L307-315 [1]
  - `Library` L620-1130 [2-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-387.py.txt`](01_L1-387.py.txt) | 1-387 | 13.4 | module: `validate_output_subdir`..`_raise_scan_error` (13) |
| 2 | [`02_L388-816.py.txt`](02_L388-816.py.txt) | 388-816 | 18.2 | module: `_scan_redirected_resources`..`current` (24) |
| 3 | [`03_L817-1264.py.txt`](03_L817-1264.py.txt) | 817-1264 | 22.4 | Library: `dispatch`..`main` (12) |

## Symbols

### `module`
- `validate_output_subdir` 88-102 [1]
- `normalize_workflow_config` 105-117 [1]
- `load_misora_config` 120-132 [1]
- `save_workflow_config` 135-167 [1]
- `_is_translation_root` 170-174 [1]
- `_is_cdn_root` 177-181 [1]
- `_safe_child_dirs` 184-190 [1]
- `discover_workflow_paths` 193-246 [1]
- `resolve_workflow_paths` 249-304 [1]
- `_latest_manifest` 317-335 [1]
- `_read` 338-344 [1]
- `_classify_resource_path` 347-381 [1]
- `_raise_scan_error` 384-385 [1]
- `_scan_redirected_resources` 388-467 [2]
- `_paths_overlap_resolved` 469-472 [2]
- `_git` 475-496 [2]
- `_infer_web_repo` 499-504 [2]
- `_validate_web_repo` 507-545 [2]
- `_sync_web_repo` 548-550 [2]
- `_resolve_config_path` 552-558 [2]
- `manifest_rows` 576-591 [2]
- `lock` 594-604 [2]
- `checked` 607-608 [2]
- `read_record` 611-617 [2]
- `sum_counts` 1133-1137 [3]
- `choose` 1140-1148 [3]
- `main` 1151-1257 [3]
  - `valid_cdn` 1190-1191 [3]

### `class WorkflowPaths` (75-85) [1]

### `class InstalledBundle` (307-315) [1]

### `class Library` (620-1130) [2-3]
- `__init__` 621-640 [2]
- `source` 642-647 [2]
- `read_run` 649-650 [2]
- `scan` 652-730 [2]
- `snapshot` 732-734 [2]
- `status` 736-752 [2]
- `show` 754-764 [2]
- `exchange` 766-767 [2]
- `result` 769-773 [2]
- `receipt` 775-776 [2]
- `create` 778-804 [2]
- `persist` 806-809 [2]
- `current` 811-815 [2]
- `dispatch` 817-851 [3]
- `replay` 853-874 [3]
- `prepare` 876-909 [3]
- `review` 911-914 [3]
- `apply` 916-966 [3]
  - `report_movie` 946-949 [3]
  - `occupied` 954-956 [3]
- `web` 968-980 [3]
- `send` 982-1046 [3]
- `collect` 1048-1102 [3]
- `remove` 1104-1130 [3]
