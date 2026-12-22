# `core/story_batch/models.py` — 1288L | 50.3 KB | `python_ast` (valid) | Base: `b6ebbb6` | sha256-lf:ea543e994e76
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `dataclasses`, `hashlib`, `json`, `os`, `pathlib`, `re`, `secrets`, `stat`, `time`, `typing`, `core`
- **Classes (16):**
  - `StoryBatchError(Exception)` L59-62 [1]
  - `StoryBatchValidationError(StoryBatchError)` L65-68 [1]
  - `StoryBatchIOError(StoryBatchError)` L71-74 [1]
  - `ExtractedBox` L651-682 [2]
  - `StoryExtract` L685-718 [2]
  - `WorkpackMetadataTarget` L721-765 [2]
  - `WorkpackBoxTarget` L768-843 [2]
  - (+9 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-436.py.txt`](01_L1-436.py.txt) | 1-436 | 16.7 | module: `require_int`..`read_bounded_bytes` (20) |
| 2 | [`02_L437-845.py.txt`](02_L437-845.py.txt) | 437-845 | 15.9 | module: `read_strict_json_file`..`from_dict` (15) |
| 3 | [`03_L846-1288.py.txt`](03_L846-1288.py.txt) | 846-1288 | 17.7 | module: `to_dict`..`to_dict` (13) |

## Symbols

### `module`
- `require_int` 80-85 [1]
- `require_str` 88-93 [1]
- `require_bool` 96-99 [1]
- `require_sha256` 102-106 [1]
- `require_signed_int_str` 109-116 [1]
- `require_dict_keys` 119-136 [1]
- `validate_soft_flag_code` 139-143 [1]
- `is_reparse_or_symlink` 149-153 [1]
- `_strip_win_extended_prefix` 156-163 [1]
- `norm_real_identity` 166-169 [1]
- `_is_windows_reserved_name` 172-174 [1]
- `validate_safe_basename` 177-185 [1]
- `validate_safe_relative_path` 188-204 [1]
- `assert_no_reparse_in_path` 207-237 [1]
- `normalize_cli_absolute_path` 240-320 [1]
- `resolve_contained_path` 323-340 [1]
- `_paths_overlap` 343-355 [1]
- `assert_non_overlapping_paths` 358-368 [1]
- `make_bundle_slug` 371-381 [1]
- `read_bounded_bytes` 387-434 [1]
- `read_strict_json_file` 437-447 [2]
- `ensure_safe_directory` 450-457 [2]
- `publish_file_atomic` 460-551 [2]
- `write_bytes_atomic` 554-573 [2]
- `write_text_atomic` 576-579 [2]
- `write_json_atomic` 582-585 [2]
- `canonical_json_bytes` 591-598 [2]
- `compute_binding_sha256` 601-609 [2]
- `compute_review_sha256` 612-645 [2]

### `class StoryBatchError` (59-62) [1]

### `class StoryBatchValidationError` (65-68) [1]

### `class StoryBatchIOError` (71-74) [1]

### `class ExtractedBox` (651-682) [2]
- `to_dict` 668-682 [2]

### `class StoryExtract` (685-718) [2]
- `to_dict` 703-718 [2]

### `class WorkpackMetadataTarget` (721-765) [2]
- `to_dict` 732-740 [2]
- `from_dict` 742-765 [2]

### `class WorkpackBoxTarget` (768-843) [2]
- `to_dict` 784-797 [2]
- `from_dict` 799-843 [2]

### `class WorkpackPartManifest` (846-914) [3]
- `to_dict` 861-873 [3]
- `from_dict` 875-914 [3]

### `class StoryWorkpackManifest` (917-1023) [3]
- `to_dict` 938-956 [3]
- `from_dict` 958-1023 [3]

### `class BatchBundleEntry` (1026-1080) [3]
- `to_dict` 1040-1051 [3]
- `from_dict` 1053-1080 [3]

### `class BatchWorkpackManifest` (1083-1152) [3]
- `to_dict` 1096-1106 [3]
- `from_dict` 1108-1152 [3]

### `class SoftFlagFinding` (1155-1172) [3]
- `to_dict` 1165-1172 [3]

### `class BundleVerifyReport` (1175-1214) [3]
- `to_dict` 1196-1214 [3]

### `class BatchVerifyReport` (1217-1232) [3]
- `to_dict` 1226-1232 [3]

### `class BundleRebuildReport` (1235-1270) [3]
- `to_dict` 1254-1270 [3]

### `class BatchRebuildReport` (1273-1288) [3]
- `to_dict` 1282-1288 [3]
