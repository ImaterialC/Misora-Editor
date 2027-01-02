# `core/story_dispatch.py` — 1518L | 70.1 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:a6f2bb181207
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `os`, `re`, `secrets`, `shutil`, `stat`, `tempfile`, `zipfile`, `zlib`, `collections`, `contextlib`, `itertools`, `pathlib`, `typing`, `.`, `.story_family`, `.story_files`, `.story_packet`, `.story_config`

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-451.py.txt`](01_L1-451.py.txt) | 1-451 | 21.0 | module: `_web_prompt`..`_read_isolation_ledger` (15) |
| 2 | [`02_L452-896.py.txt`](02_L452-896.py.txt) | 452-896 | 19.5 | module: `_save_isolation_ledger`..`_retry_seed` (19) |
| 3 | [`03_L897-1518.py.txt`](03_L897-1518.py.txt) | 897-1518 | 29.6 | module: `send`..`collect` (6) |

## Symbols

### `module`
- `_web_prompt` 63-79 [1]
- `_batch_prompts` 82-118 [1]
- `render_agents_md` 126-173 [1]
- `_check_batch_size` 176-178 [1]
- `_group_key` 181-184 [1]
- `partition_episodes` 187-204 [1]
- `estimate_episode_tokens` 207-216 [1]
- `partition_episodes_by_tokens` 219-268 [1]
  - `flush` 232-236 [1]
- `assert_whole_episode_partition` 271-311 [1]
- `partition_nested_hybrid` 314-387 [1]
- `_dispatch_options` 390-394 [1]
- `_validate_dispatch` 397-411 [1]
- `_transport` 414-416 [1]
- `read_record` 419-425 [1]
- `_read_isolation_ledger` 428-449 [1]
- `_save_isolation_ledger` 452-453 [2]
- `record_isolation` 456-469 [2]
- `resolve_isolation` 472-481 [2]
- `open_isolations` 484-486 [2]
- `_job_files` 489-524 [2]
- `_write_job` 527-530 [2]
- `_write_zip` 533-538 [2]
- `_prune_backups` 541-552 [2]
- `_publish_dispatch` 555-578 [2]
- `_reply_name` 581-584 [2]
- `_same_reply` 587-590 [2]
- `_read_zip` 593-629 [2]
- `_archive_return` 632-636 [2]
- `_collect_stage0_candidates` 639-674 [2]
- `_reserves_episode` 677-685 [2]
- `_reserved_elsewhere` 688-690 [2]
- `recover_isolations_stage0` 693-823 [2]
  - `report_movie` 756-759 [2]
  - `occupied` 764-766 [2]
- `retry_isolated` 826-872 [2]
- `_retry_seed` 875-894 [2]
- `send` 897-1193 [3]
  - `_prepare_one` 909-934 [3]
  - `_write_agent_batch` 1059-1074 [3]
  - `_write_segment_zip` 1076-1084 [3]
- `sync_collected_episodes` 1196-1234 [3]
- `_import_reply` 1237-1296 [3]
- `_classify_dry_run_error` 1299-1308 [3]
- `_collect_dry_run` 1311-1440 [3]
- `collect` 1443-1518 [3]

## Warnings
- Part 3 keeps a complete structural span at 622 lines (22 above the 600-line target; within the 10% semantic allowance). Byte and token limits remain enforced.
