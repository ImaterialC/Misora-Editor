# `core/story_dispatch.py` — 1511L | 69.7 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:d6ecf24c8b57
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `os`, `re`, `secrets`, `shutil`, `stat`, `tempfile`, `zipfile`, `zlib`, `collections`, `contextlib`, `itertools`, `pathlib`, `typing`, `.`, `.story_family`, `.story_files`, `.story_packet`, `.story_config`

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-445.py.txt`](01_L1-445.py.txt) | 1-445 | 20.6 | module: `_web_prompt`..`_read_isolation_ledger` (15) |
| 2 | [`02_L446-890.py.txt`](02_L446-890.py.txt) | 446-890 | 19.5 | module: `_save_isolation_ledger`..`_retry_seed` (19) |
| 3 | [`03_L891-1511.py.txt`](03_L891-1511.py.txt) | 891-1511 | 29.6 | module: `send`..`collect` (6) |

## Symbols

### `module`
- `_web_prompt` 63-79 [1]
- `_batch_prompts` 82-116 [1]
- `render_agents_md` 122-167 [1]
- `_check_batch_size` 170-172 [1]
- `_group_key` 175-178 [1]
- `partition_episodes` 181-198 [1]
- `estimate_episode_tokens` 201-210 [1]
- `partition_episodes_by_tokens` 213-262 [1]
  - `flush` 226-230 [1]
- `assert_whole_episode_partition` 265-305 [1]
- `partition_nested_hybrid` 308-381 [1]
- `_dispatch_options` 384-388 [1]
- `_validate_dispatch` 391-405 [1]
- `_transport` 408-410 [1]
- `read_record` 413-419 [1]
- `_read_isolation_ledger` 422-443 [1]
- `_save_isolation_ledger` 446-447 [2]
- `record_isolation` 450-463 [2]
- `resolve_isolation` 466-475 [2]
- `open_isolations` 478-480 [2]
- `_job_files` 483-518 [2]
- `_write_job` 521-524 [2]
- `_write_zip` 527-532 [2]
- `_prune_backups` 535-546 [2]
- `_publish_dispatch` 549-572 [2]
- `_reply_name` 575-578 [2]
- `_same_reply` 581-584 [2]
- `_read_zip` 587-623 [2]
- `_archive_return` 626-630 [2]
- `_collect_stage0_candidates` 633-668 [2]
- `_reserves_episode` 671-679 [2]
- `_reserved_elsewhere` 682-684 [2]
- `recover_isolations_stage0` 687-817 [2]
  - `report_movie` 750-753 [2]
  - `occupied` 758-760 [2]
- `retry_isolated` 820-866 [2]
- `_retry_seed` 869-888 [2]
- `send` 891-1187 [3]
  - `_prepare_one` 903-928 [3]
  - `_write_agent_batch` 1053-1068 [3]
  - `_write_segment_zip` 1070-1078 [3]
- `sync_collected_episodes` 1190-1228 [3]
- `_import_reply` 1231-1290 [3]
- `_classify_dry_run_error` 1293-1302 [3]
- `_collect_dry_run` 1305-1433 [3]
- `collect` 1436-1511 [3]

## Warnings
- Part 3 keeps a complete structural span at 621 lines (21 above the 600-line target; within the 10% semantic allowance). Byte and token limits remain enforced.
