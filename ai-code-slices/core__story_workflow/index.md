# `core/story_workflow.py` — 1198L | 50.3 KB | `python_ast` (valid) | Base: `16066fa` | sha256-lf:27682ff9b165
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `Library` [2-3]

## Context
- **Imports:** `__future__`, `argparse`, `collections`, `dataclasses`, `contextlib`, `secrets`, `time`, `json`, `os`, `pathlib`, `re`, `stat`, `subprocess`, `sys`, `typing`, `zipfile`, `sqlite3`, `tempfile`, `.`, `.glossary_v4`, `.story_packet`, `.story_files`; 2 deferred
- **Classes (3):**
  - `WorkflowPaths` L73-83 [1]
  - `InstalledBundle` L305-313 [1]
  - `Library` L605-1079 [2-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-385.py.txt`](01_L1-385.py.txt) | 1-385 | 13.3 | module: `validate_output_subdir`..`_raise_scan_error` (13) |
| 2 | [`02_L386-779.py.txt`](02_L386-779.py.txt) | 386-779 | 16.3 | module: `_scan_redirected_resources`..`current` (23) |
| 3 | [`03_L780-1198.py.txt`](03_L780-1198.py.txt) | 780-1198 | 20.6 | Library: `dispatch`..`main` (12) |

## Symbols

### `module`
- `validate_output_subdir` 86-100 [1]
- `normalize_workflow_config` 103-115 [1]
- `load_misora_config` 118-130 [1]
- `save_workflow_config` 133-165 [1]
- `_is_translation_root` 168-172 [1]
- `_is_cdn_root` 175-179 [1]
- `_safe_child_dirs` 182-188 [1]
- `discover_workflow_paths` 191-244 [1]
- `resolve_workflow_paths` 247-302 [1]
- `_latest_manifest` 315-333 [1]
- `_read` 336-342 [1]
- `_classify_resource_path` 345-379 [1]
- `_raise_scan_error` 382-383 [1]
- `_scan_redirected_resources` 386-465 [2]
- `_paths_overlap_resolved` 467-470 [2]
- `_git` 473-494 [2]
- `_infer_web_repo` 497-502 [2]
- `_validate_web_repo` 505-543 [2]
- `_sync_web_repo` 546-548 [2]
- `_resolve_config_path` 550-556 [2]
- `manifest_rows` 574-585 [2]
- `lock` 588-598 [2]
- `checked` 601-602 [2]
- `sum_counts` 1082-1086 [3]
- `choose` 1089-1097 [3]
- `main` 1100-1191 [3]

### `class WorkflowPaths` (73-83) [1]

### `class InstalledBundle` (305-313) [1]

### `class Library` (605-1079) [2-3]
- `__init__` 606-621 [2]
- `source` 623-624 [2]
- `read_run` 626-632 [2]
- `scan` 634-699 [2]
- `snapshot` 701-703 [2]
- `status` 705-719 [2]
- `show` 721-730 [2]
- `exchange` 732-733 [2]
- `result` 735-739 [2]
- `receipt` 741-742 [2]
- `create` 744-767 [2]
- `persist` 769-772 [2]
- `current` 774-778 [2]
- `dispatch` 780-812 [3]
- `replay` 814-835 [3]
- `prepare` 837-870 [3]
- `review` 872-875 [3]
- `apply` 877-918 [3]
  - `occupied` 907-909 [3]
- `web` 920-932 [3]
- `send` 934-995 [3]
- `collect` 997-1051 [3]
- `remove` 1053-1079 [3]
