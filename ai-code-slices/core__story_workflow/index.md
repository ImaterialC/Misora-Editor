# `core/story_workflow.py` — 2143L | 86.4 KB | `python_ast` (valid) | Base: `b6ebbb6` | sha256-lf:2fce4099e441
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `argparse`, `collections`, `dataclasses`, `io`, `json`, `os`, `pathlib`, `re`, `stat`, `subprocess`, `sys`, `typing`, `zipfile`, `zlib`, `.story_batch`; 10 deferred
- **Classes (9):**
  - `WorkflowPaths` L70-78 [1]
  - `InstalledBundle` L296-304 [1]
  - `ReviewFlag` L307-312 [1]
  - `EpisodeReviewRequired` L315-323 [1]
  - `EpisodeOutcome` L326-336 [1]
  - `BatchOutcome` L339-353 [1]
  - `Story` L356-363 [1]
  - (+2 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-404.py.txt`](01_L1-404.py.txt) | 1-404 | 13.2 | module: `validate_output_subdir`..`_files` (13) |
| 2 | [`02_L405-829.py.txt`](02_L405-829.py.txt) | 405-829 | 16.5 | module: `_classify_resource_path`..`_zip_instructions` (15) |
| 3 | [`03_L830-1265.py.txt`](03_L830-1265.py.txt) | 830-1265 | 18.3 | module: `_build_prompt_zip`..`_validate_work_roots` (12) |
| 4 | [`04_L1266-1694.py.txt`](04_L1266-1694.py.txt) | 1266-1694 | 18.0 | module: `_install_episode`..`_format_config_report` (5) |
| 5 | [`05_L1695-2143.py.txt`](05_L1695-2143.py.txt) | 1695-2143 | 20.4 | module: `_print_inventory`..`main` (6) |

## Symbols

### `module`
- `validate_output_subdir` 81-95 [1]
- `normalize_workflow_config` 98-109 [1]
- `load_misora_config` 112-124 [1]
- `save_workflow_config` 127-156 [1]
- `_is_translation_root` 159-163 [1]
- `_is_cdn_root` 166-170 [1]
- `_safe_child_dirs` 173-179 [1]
- `discover_workflow_paths` 182-235 [1]
- `resolve_workflow_paths` 238-293 [1]
- `_latest_manifest` 376-389 [1]
- `_read` 392-398 [1]
- `_files` 401-402 [1]
- `_classify_resource_path` 405-439 [2]
- `_scan_redirected_resources` 442-527 [2]
- `_manifest` 530-557 [2]
- `_progress` 560-565 [2]
- `scan` 568-636 [2]
- `_target_rel_path` 639-640 [2]
- `_resolve_target_path` 643-646 [2]
- `_eligible_reason` 649-671 [2]
- `_episode_header` 674-691 [2]
- `_paths_overlap_resolved` 704-707 [2]
- `_inspect_pack` 710-736 [2]
- `_format_local_instructions` 739-752 [2]
- `_prepare_pack` 755-778 [2]
- `_resolve_zip_out` 781-804 [2]
- `_zip_instructions` 807-827 [2]
- `_build_prompt_zip` 830-861 [3]
- `_read_response_zip` 864-940 [3]
- `_git` 943-964 [3]
- `_infer_web_repo` 967-972 [3]
- `_validate_web_repo` 975-1013 [3]
- `_sync_web_repo` 1016-1018 [3]
- `_publish_web_prompts` 1021-1117 [3]
- `_read_web_responses` 1120-1151 [3]
- `_import_responses` 1154-1173 [3]
- `_all_dialogue_masked_unchanged` 1176-1231 [3]
- `_validate_episode_ids` 1234-1246 [3]
- `_validate_work_roots` 1249-1263 [3]
- `_install_episode` 1266-1370 [4]
- `send_stories` 1373-1520 [4]
- `install_stories` 1523-1649 [4]
- `_emit_batch_outcome` 1655-1671 [4]
- `_format_config_report` 1674-1692 [4]
- `_print_inventory` 1695-1773 [5]
- `_resolve_config_path` 1776-1782 [5]
- `_load_effective_paths` 1785-1808 [5]
- `_prompt_ids` 1811-1815 [5]
- `_run_launcher` 1818-1924 [5]
- `main` 1927-2139 [5]

### `class WorkflowPaths` (70-78) [1]

### `class InstalledBundle` (296-304) [1]

### `class ReviewFlag` (307-312) [1]

### `class EpisodeReviewRequired` (315-323) [1]

### `class EpisodeOutcome` (326-336) [1]

### `class BatchOutcome` (339-353) [1]
- prop `has_failure` 349-353 [1]

### `class Story` (356-363) [1]

### `class Inventory` (366-373) [1]

### `class _PartInfo` (694-701) [2]
