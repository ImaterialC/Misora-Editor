# `core/story_web.py` — 1469L | 65.7 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:cba58260a251
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `ctypes`, `json`, `os`, `re`, `secrets`, `shutil`, `subprocess`, `tempfile`, `time`, `base64`, `concurrent`, `pathlib`, `urllib`, `.`, `.story_config`, `.story_dispatch`, `.story_files`
- **Classes (3):**
  - `_GitHubAPIError(ValueError)` L48-52 [1]
  - `_NoRedirect(HTTPRedirectHandler)` L55-57 [1]
  - `GitHubBoard` L411-725 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-410.py.txt`](01_L1-410.py.txt) | 1-410 | 16.3 | module: `__init__`..`_publish_managed_git` (17) |
| 2 | [`02_L411-930.py.txt`](02_L411-930.py.txt) | 411-930 | 24.1 | module: `__init__`..`_select_transport` (28) |
| 3 | [`03_L931-1469.py.txt`](03_L931-1469.py.txt) | 931-1469 | 25.3 | module: `_plan_web_shards`..`prune_remote_misora_runs` (9) |

## Symbols

### `module`
- `_redact_auth` 60-61 [1]
- `has_git_cli` 64-66 [1]
- `_windows_github_credential` 69-98 [1]
  - cls `_Credential` 73-81 [1]
- `_auth_helper_output` 101-111 [1]
- `_env_github_token` 114-119 [1]
- `resolve_github_token` 122-145 [1]
- `probe_github_auth` 148-160 [1]
- `detect_git_remote_slug` 163-182 [1]
- `_git_extra_auth_args` 185-191 [1]
- `preflight_git_board` 194-225 [1]
- `_managed_cache_dir` 228-232 [1]
- `_managed_remote_url` 235-236 [1]
- `_ensure_managed_bare_repo` 239-254 [1]
- `_git_push_with_progress` 257-315 [1]
- `_publish_managed_git` 318-408 [1]
  - `staged` 359-363 [1]
- `_git_process` 728-750 [2]
- `_git_bytes` 753-754 [2]
- `_git` 757-758 [2]
- `_infer_web_repo` 761-766 [2]
- `_validate_web_repo` 769-808 [2]
- `_sync_web_repo` 811-816 [2]
- `_publish_web` 819-845 [2]
  - `staged` 825-827 [2]
- `_fetch_web_refs` 848-873 [2]
- `_web_entries` 876-892 [2]
- `_web_blob` 895-908 [2]
- `_web_preference` 911-916 [2]
- `_select_transport` 919-928 [2]
- `_plan_web_shards` 931-950 [3]
- `_publish_packets` 953-1088 [3]
- `publish_web` 1091-1114 [3]
- `_collect_git_results` 1117-1156 [3]
- `_web_results` 1159-1291 [3]
  - `_fetch_one` 1238-1251 [3]
- `_git_run_trees` 1294-1302 [3]
- `list_remote_misora_runs` 1305-1308 [3]
- `inspect_remote_misora_runs` 1311-1345 [3]
- `prune_remote_misora_runs` 1348-1469 [3]

### `class _GitHubAPIError` (48-52) [1]
- `__init__` 49-52 [1]

### `class _NoRedirect` (55-57) [1]
- `redirect_request` 56-57 [1]

### `class GitHubBoard` (411-725) [2]
- `__init__` 414-420 [2]
- `request` 422-484 [2]
- `verify_access` 486-497 [2]
- `head_sha` 499-503 [2]
- `commit_tree_sha` 505-509 [2]
- `_create_tree_chunks` 511-551 [2]
  - `_flush` 518-530 [2]
- `publish_files` 553-578 [2]
- `_tree_rows` 580-582 [2]
- `_resolve_subtree` 584-592 [2]
- `_walk_subtree_blobs` 594-615 [2]
- `misora_run_trees` 617-630 [2]
- `list_misora_runs` 632-633 [2]
- `delete_misora_runs` 635-678 [2]
- `list_tree_blobs` 680-701 [2]
- `read_blob` 703-710 [2]
- `worker_branch_refs` 712-725 [2]

## Warnings
- Potential secret-like literals detected (1 pattern matches). Output duplicates source content; review before sharing or committing.
