# `core/story_worker.py` — 1343L | 56.0 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:fa8d3b4ff001
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `hashlib`, `json`, `os`, `re`, `stat`, `sys`, `tempfile`, `collections`, `itertools`, `pathlib`

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-455.py.txt`](01_L1-455.py.txt) | 1-455 | 17.0 | module: `encode`..`_preview` (27) |
| 2 | [`02_L456-883.py.txt`](02_L456-883.py.txt) | 456-883 | 18.6 | module: `_collapse`..`_print_window` (21) |
| 3 | [`03_L884-1343.py.txt`](03_L884-1343.py.txt) | 884-1343 | 20.4 | module: `_window`..`main` (12) |

## Symbols

### `module`
- `encode` 36-37 [1]
- `digest` 40-41 [1]
- `unique` 44-48 [1]
- `decode` 51-62 [1]
- `_read_bytes` 65-69 [1]
- `read` 72-73 [1]
- `_block_rows` 76-82 [1]
- `parse_block_reply` 85-91 [1]
- `_parse_slots` 94-119 [1]
- `_check_hold` 122-124 [1]
- `parse_direct_block_reply` 127-138 [1]
- `decode_episode_reply` 141-146 [1]
- `decode_reply` 149-154 [1]
- `read_reply` 157-158 [1]
- `fsync_directory_best_effort` 162-173 [1]
- `save` 176-191 [1]
- `auto_fix` 194-208 [1]
- `_auto_fix_brackets` 211-227 [1]
- `check_line` 235-280 [1]
- `check_ruby` 287-297 [1]
- `protect_equals` 317-320 [1]
- `expose_equals` 323-324 [1]
- `_validate_value` 330-349 [1]
- `_auto_fix_avoid` 352-393 [1]
- `_avoid` 396-408 [1]
- `_prepare_value` 411-423 [1]
- `_preview` 426-453 [1]
  - `restore` 442-443 [1]
- `_collapse` 456-471 [2]
- `_audit_line_detailed` 474-489 [2]
- `_audit_line` 492-494 [2]
- `audit_partial` 497-520 [2]
- `_persona_drift_warnings` 527-541 [2]
- `audit_with_meta` 544-569 [2]
- `audit` 572-574 [2]
- `_ordinary` 599-603 [2]
- `read_collected_episode_ids` 606-628 [2]
- `_resolve_segment_ids` 631-641 [2]
- `_validate_partition_map` 644-656 [2]
- `check_job_hygiene` 659-719 [2]
- `_checkpoint_parts` 722-738 [2]
- `checkpoint_details` 741-747 [2]
- `checkpoint_progress` 750-754 [2]
- `checkpoint_status` 757-759 [2]
- `_emit` 762-763 [2]
- `_seen_file` 766-767 [2]
- `_load_seen` 770-787 [2]
- `_save_seen` 790-794 [2]
- `_print_window` 797-881 [2]
- `_window` 884-914 [3]
- `_kana_fold` 922-923 [3]
- `_third_person_profile` 926-938 [3]
- `_address_terms` 941-954 [3]
- `_soft_checks` 957-991 [3]
- `_translate` 994-1024 [3]
  - `isolate` 1010-1012 [3]
- `_resume_checkpoint` 1027-1052 [3]
- `_speaker_label` 1055-1061 [3]
- `_build_retry_ctx` 1064-1100 [3]
- `_box_mask_drop_warnings` 1103-1129 [3]
- `run_worker` 1132-1293 [3]
- `main` 1296-1335 [3]
