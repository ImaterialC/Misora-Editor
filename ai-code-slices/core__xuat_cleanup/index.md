# `core/xuat_cleanup.py` — 1193L | 47.5 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:7122dfba8de1
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `os`, `re`, `threading`, `time`, `uuid`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.story_ast`, `.text_encoding`, `.xuat_index`, `.xunity_sync`; 1 deferred
- **Classes (8):**
  - `StaleSourceError(RuntimeError)` L55-70 [1]
  - `ArchiveTargetError(ValueError)` L73-74 [1]
  - `AppliedXuatRecord` L77-84 [1]
  - `CleanupCandidate` L87-100 [1]
  - `CleanupAnalysis` L103-112 [1]
  - `ArchiveTargetValidation` L115-121 [1]
  - `EmptyFileInfo` L124-128 [1]
  - `CleanupReport` L131-144 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-393.py.txt`](01_L1-393.py.txt) | 1-393 | 13.0 | module: `__init__`..`apply_duplicate_scope` (16) |
| 2 | [`02_L394-799.py.txt`](02_L394-799.py.txt) | 394-799 | 16.2 | module: `_build_protected_actor_sets`..`_write_combined_archive` (5) |
| 3 | [`03_L800-1193.py.txt`](03_L800-1193.py.txt) | 800-1193 | 18.3 | module: `_write_per_source_archive`..`delete_empty_xuat_files` (3) |

## Symbols

### `module`
- `_norm_path_key` 147-152 [1]
- `_default_backup_path` 155-168 [1]
- `default_archive_dir` 171-173 [1]
- `_eol_label` 176-181 [1]
- `_bom_prefix_for_encoding` 184-194 [1]
- `capture_source_fingerprints` 197-211 [1]
- `verify_source_fingerprints` 214-241 [1]
- `_normalize_ext` 244-250 [1]
- `_resolve_per_file_archive_targets` 253-278 [1]
- `_is_path_inside` 281-287 [1]
- `validate_archive_target` 290-359 [1]
- `is_xuat_file_meaningfully_empty` 362-379 [1]
- `_non_space_len` 382-383 [1]
- `apply_duplicate_scope` 386-391 [1]
- `_build_protected_actor_sets` 394-440 [2]
- `classify_cleanup_candidates` 443-701 [2]
  - `_is_protected_actor_entry` 470-475 [2]
  - `_tick` 517-527 [2]
- `_atomic_write_verified_bytes` 704-737 [2]
- `_build_archive_header` 740-756 [2]
- `_write_combined_archive` 759-797 [2]
  - `_verify` 789-794 [2]
- `_write_per_source_archive` 800-878 [3]
  - `_verify` 854-875 [3]
- `execute_cleanup` 881-1157 [3]
  - `_verify_source_tmp` 1049-1080 [3]
- `delete_empty_xuat_files` 1160-1193 [3]

### `class StaleSourceError` (55-70) [1]
- `__init__` 58-70 [1]

### `class ArchiveTargetError` (73-74) [1]

### `class AppliedXuatRecord` (77-84) [1]

### `class CleanupCandidate` (87-100) [1]

### `class CleanupAnalysis` (103-112) [1]
- `selected_candidates` 111-112 [1]

### `class ArchiveTargetValidation` (115-121) [1]

### `class EmptyFileInfo` (124-128) [1]

### `class CleanupReport` (131-144) [1]
