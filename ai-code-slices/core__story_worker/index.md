# `core/story_worker.py` — 1321L | 54.3 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:db6b30b5d616
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `hashlib`, `json`, `os`, `re`, `stat`, `sys`, `tempfile`, `collections`, `itertools`, `pathlib`

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-448.py.txt`](01_L1-448.py.txt) | 1-448 | 16.6 | module: `encode`..`_preview` (27) |
| 2 | [`02_L449-880.py.txt`](02_L449-880.py.txt) | 449-880 | 18.5 | module: `_collapse`..`_print_window` (21) |
| 3 | [`03_L881-1321.py.txt`](03_L881-1321.py.txt) | 881-1321 | 19.2 | module: `_window`..`main` (12) |

## Symbols

### `module`
- `encode` 34-35 [1]
- `digest` 38-39 [1]
- `unique` 42-46 [1]
- `decode` 49-60 [1]
- `_read_bytes` 63-67 [1]
- `read` 70-71 [1]
- `_block_rows` 74-80 [1]
- `parse_block_reply` 83-89 [1]
- `_parse_slots` 92-117 [1]
- `_check_hold` 120-122 [1]
- `parse_direct_block_reply` 125-136 [1]
- `decode_episode_reply` 139-144 [1]
- `decode_reply` 147-152 [1]
- `read_reply` 155-156 [1]
- `fsync_directory_best_effort` 160-171 [1]
- `save` 174-189 [1]
- `auto_fix` 192-206 [1]
- `_auto_fix_brackets` 209-225 [1]
- `check_line` 233-275 [1]
- `check_ruby` 282-292 [1]
- `protect_equals` 311-314 [1]
- `expose_equals` 317-318 [1]
- `_validate_value` 324-342 [1]
- `_auto_fix_avoid` 345-386 [1]
- `_avoid` 389-401 [1]
- `_prepare_value` 404-416 [1]
- `_preview` 419-446 [1]
  - `restore` 435-436 [1]
- `_collapse` 449-466 [2]
- `_audit_line_detailed` 469-484 [2]
- `_audit_line` 487-489 [2]
- `audit_partial` 492-515 [2]
- `_persona_drift_warnings` 522-536 [2]
- `audit_with_meta` 539-564 [2]
- `audit` 567-569 [2]
- `_ordinary` 594-598 [2]
- `read_collected_episode_ids` 601-623 [2]
- `_resolve_segment_ids` 626-636 [2]
- `_validate_partition_map` 639-651 [2]
- `check_job_hygiene` 654-714 [2]
- `_checkpoint_parts` 717-733 [2]
- `checkpoint_details` 736-742 [2]
- `checkpoint_progress` 745-749 [2]
- `checkpoint_status` 752-754 [2]
- `_emit` 757-758 [2]
- `_seen_file` 761-762 [2]
- `_load_seen` 765-786 [2]
- `_save_seen` 789-793 [2]
- `_print_window` 796-878 [2]
- `_window` 881-904 [3]
- `_kana_fold` 912-913 [3]
- `_third_person_profile` 916-928 [3]
- `_address_terms` 931-944 [3]
- `_soft_checks` 947-981 [3]
- `_translate` 984-1011 [3]
  - `isolate` 997-999 [3]
- `_resume_checkpoint` 1014-1039 [3]
- `_speaker_label` 1042-1048 [3]
- `_build_retry_ctx` 1051-1087 [3]
- `_box_mask_drop_warnings` 1090-1116 [3]
- `run_worker` 1119-1271 [3]
- `main` 1274-1313 [3]
