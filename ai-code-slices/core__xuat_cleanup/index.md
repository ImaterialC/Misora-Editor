# `core/xuat_cleanup.py` — 1283L | 51.4 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:d919820e4ef1
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `os`, `re`, `stat`, `threading`, `time`, `uuid`, `dataclasses`, `datetime`, `pathlib`, `typing`, `.story_ast`, `.story_files`, `.text_encoding`, `.xuat_index`, `.xunity_sync`
- **Classes (9):**
  - `StaleSourceError(RuntimeError)` L57-72 [1]
  - `ArchiveTargetError(ValueError)` L75-76 [1]
  - `AppliedXuatRecord` L79-86 [1]
  - `CleanupCandidate` L89-102 [1]
  - `CleanupAnalysis` L105-114 [1]
  - `ArchiveTargetValidation` L117-123 [1]
  - `EmptyFileInfo` L126-130 [1]
  - (+2 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-433.py.txt`](01_L1-433.py.txt) | 1-433 | 15.0 | module: `__init__`..`validate_archive_target` (17) |
| 2 | [`02_L434-849.py.txt`](02_L434-849.py.txt) | 434-849 | 17.0 | module: `is_xuat_file_meaningfully_empty`..`_atomic_write_verified_bytes` (6) |
| 3 | [`03_L850-1283.py.txt`](03_L850-1283.py.txt) | 850-1283 | 19.4 | module: `_build_archive_header`..`delete_empty_xuat_files` (5) |

## Symbols

### `module`
- `_norm_path_key` 149-154 [1]
- `_default_backup_path` 157-170 [1]
- `default_archive_dir` 173-175 [1]
- `_eol_label` 178-183 [1]
- `_bom_prefix_for_encoding` 186-196 [1]
- `capture_source_fingerprints` 199-213 [1]
- `_validated_roots` 216-222 [1]
- `verify_source_fingerprints` 284-313 [1]
- `_normalize_ext` 316-322 [1]
- `_resolve_per_file_archive_targets` 325-350 [1]
- `_is_path_inside` 353-359 [1]
- `validate_archive_target` 362-431 [1]
- `is_xuat_file_meaningfully_empty` 434-451 [2]
- `_non_space_len` 454-455 [2]
- `apply_duplicate_scope` 458-463 [2]
- `_build_protected_actor_sets` 466-512 [2]
- `classify_cleanup_candidates` 515-773 [2]
  - `_is_protected_actor_entry` 542-547 [2]
  - `_tick` 589-599 [2]
- `_atomic_write_verified_bytes` 776-847 [2]
- `_build_archive_header` 850-866 [3]
- `_write_combined_archive` 869-907 [3]
  - `_verify` 899-904 [3]
- `_write_per_source_archive` 910-991 [3]
  - `_verify` 967-988 [3]
- `execute_cleanup` 994-1249 [3]
  - `_verify_source_tmp` 1161-1178 [3]
- `delete_empty_xuat_files` 1252-1283 [3]

### `class StaleSourceError` (57-72) [1]
- `__init__` 60-72 [1]

### `class ArchiveTargetError` (75-76) [1]

### `class AppliedXuatRecord` (79-86) [1]

### `class CleanupCandidate` (89-102) [1]

### `class CleanupAnalysis` (105-114) [1]
- `selected_candidates` 113-114 [1]

### `class ArchiveTargetValidation` (117-123) [1]

### `class EmptyFileInfo` (126-130) [1]

### `class CleanupReport` (133-146) [1]

### `class _SourceCheck` (225-281) [1]
- `check_path` 237-258 [1]
- `read` 260-273 [1]
- `__call__` 275-281 [1]
