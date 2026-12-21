# `core/story_workflow.py` — 1549L | 63.6 KB | `python_ast` (valid) | Base: `a71f197` | sha256-lf:0e51406983d5
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `argparse`, `codecs`, `collections`, `dataclasses`, `io`, `os`, `pathlib`, `re`, `stat`, `subprocess`, `sys`, `typing`, `zipfile`, `zlib`, `.story_batch`; 10 deferred
- **Classes (8):**
  - `WorkflowPaths` L58-65 [1]
  - `ReviewFlag` L115-120 [1]
  - `EpisodeReviewRequired` L123-131 [1]
  - `EpisodeOutcome` L134-144 [1]
  - `BatchOutcome` L147-161 [1]
  - `Story` L164-170 [1]
  - `Inventory` L173-177 [1]
  - `_PartInfo` L352-359 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-525.py.txt`](01_L1-525.py.txt) | 1-525 | 19.0 | module: `normalize_workflow_config`..`_build_prompt_zip` (23) |
| 2 | [`02_L526-1054.py.txt`](02_L526-1054.py.txt) | 526-1054 | 21.6 | module: `_read_response_zip`..`_install_episode` (13) |
| 3 | [`03_L1055-1549.py.txt`](03_L1055-1549.py.txt) | 1055-1549 | 23.0 | module: `send_stories`..`main` (5) |

## Symbols

### `module`
- `normalize_workflow_config` 68-79 [1]
- `resolve_workflow_paths` 82-112 [1]
- `_latest_manifest` 180-188 [1]
- `_read` 191-197 [1]
- `_global_ids` 200-212 [1]
- `_completed` 215-223 [1]
- `_files` 226-227 [1]
- `_manifest` 230-251 [1]
- `_progress` 254-259 [1]
- `scan` 262-302 [1]
- `_eligible_reason` 305-320 [1]
- `_eligible` 323-329 [1]
- `_episode_header` 332-349 [1]
- `_paths_overlap_resolved` 362-365 [1]
- `_inspect_pack` 368-390 [1]
- `_format_local_instructions` 393-404 [1]
- `_instructions` 407-408 [1]
- `_prepare_pack` 411-431 [1]
- `_send` 434-440 [1]
- `_resolve_zip_out` 443-466 [1]
- `_zip_instructions` 469-489 [1]
- `_build_prompt_zip` 492-523 [1]
- `_read_response_zip` 526-602 [2]
- `_git` 605-626 [2]
- `_infer_web_repo` 629-634 [2]
- `_validate_web_repo` 637-675 [2]
- `_sync_web_repo` 678-680 [2]
- `_publish_web_prompts` 683-779 [2]
- `_read_web_responses` 782-813 [2]
- `_import_responses` 816-835 [2]
- `_record_install` 838-861 [2]
- `_all_dialogue_masked_unchanged` 864-919 [2]
- `_validate_episode_ids` 922-934 [2]
- `_validate_work_roots` 937-950 [2]
- `_install_episode` 953-1052 [2]
- `send_stories` 1055-1193 [3]
- `install_stories` 1196-1303 [3]
- `_install` 1306-1328 [3]
- `_run_episodes` 1331-1450 [3]
- `main` 1453-1545 [3]

### `class WorkflowPaths` (58-65) [1]

### `class ReviewFlag` (115-120) [1]

### `class EpisodeReviewRequired` (123-131) [1]

### `class EpisodeOutcome` (134-144) [1]

### `class BatchOutcome` (147-161) [1]
- prop `has_failure` 157-161 [1]

### `class Story` (164-170) [1]

### `class Inventory` (173-177) [1]

### `class _PartInfo` (352-359) [1]
