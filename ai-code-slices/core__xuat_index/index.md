# `core/xuat_index.py` — 1227L | 46.0 KB | `python_ast` (valid) | Base: `4f6d128` | sha256-lf:74e589eb3927
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `os`, `queue`, `re`, `stat`, `threading`, `time`, `concurrent`, `enum`, `unicodedata`, `dataclasses`, `pathlib`, `typing`, `.ngui_tags`, `.story_ast`, `.text_encoding`, `.xunity_sync`; 2 deferred
- **Classes (11):**
  - `XuatEntry` L220-234 [1]
  - `XuatLookupResult` L237-242 [1]
  - `CacheState(str, Enum)` L258-263 [1]
  - `ScanHealth(str, Enum)` L266-272 [1]
  - `XuatIndex` L285-444 [1]
  - `_UnsafePath(ValueError)` L474-475 [2]
  - `_FileScanOutcome` L664-674 [2]
  - (+4 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-446.py.txt`](01_L1-446.py.txt) | 1-446 | 15.0 | module: `_to_long_path`..`get` (30) |
| 2 | [`02_L447-888.py.txt`](02_L447-888.py.txt) | 447-888 | 18.1 | module: `_parse_rows`..`_scan` (12) |
| 3 | [`03_L889-1227.py.txt`](03_L889-1227.py.txt) | 889-1227 | 12.8 | module: `build_xuat_index`..`analyze_story_matches` (28) |

## Symbols

### `module`
- `_to_long_path` 54-66 [1]
- `_strip_long_path_prefix` 69-78 [1]
- `_is_excluded_xuat_file` 81-87 [1]
- `unescape_xuat_value` 90-101 [1]
  - `_repl` 95-99 [1]
- `unescape_xuat_key` 104-114 [1]
- `normalize_xuat_key` 117-140 [1]
- `_is_canonical_en_text_dir` 143-146 [1]
- `_is_inside_canonical_en_text` 149-158 [1]
- `resolve_xuat_text_roots` 161-217 [1]
  - `_add` 166-173 [1]
- `compute_file_sha256` 245-255 [1]
- `_record_skip` 275-282 [1]
- `_parse_rows` 456-471 [2]
- `_identity` 478-480 [2]
- `_canonical` 483-502 [2]
- `_verify_open` 505-528 [2]
- `_read_source` 531-540 [2]
- `read_indexed_source` 543-548 [2]
- `_files` 551-607 [2]
  - `walk` 555-589 [2]
- `_format_decode_error` 610-652 [2]
- `_xuat_worker_count` 659-661 [2]
- `_scan_single_file` 677-739 [2]
- `_merge_scan_outcome` 742-764 [2]
- `_scan` 767-886 [2]
- `build_xuat_index` 889-909 [3]
- `match_box` 1122-1126 [3]
- `build_xuat_index_async` 1149-1168 [3]
  - `worker` 1159-1164 [3]
- `analyze_story_matches` 1171-1227 [3]

### `class XuatEntry` (220-234) [1]
- prop `provenance` 232-234 [1]

### `class XuatLookupResult` (237-242) [1]

### `class CacheState` (258-263) [1]

### `class ScanHealth` (266-272) [1]

### `class XuatIndex` (285-444) [1]
- `__init__` 288-309 [1]
- prop `complete` 311-313 [1]
- prop `entries_read` 315-318 [1]
- prop `unique_keys` 320-323 [1]
- prop `duplicate_keys` 325-328 [1]
- prop `duplicate_entries` 330-333 [1]
- `add_entry` 335-347 [1]
- `lookup_all_by_norm_key` 349-356 [1]
- `lookup_by_value` 358-362 [1]
- `_dedup_candidates` 364-373 [1]
- `lookup_candidates` 375-401 [1]
- `lookup_provenance` 403-415 [1]
- `lookup_translation` 417-422 [1]
- `__bool__` 425-426 [1]
- `__len__` 428-429 [1]
- `__contains__` 431-434 [1]
- `__getitem__` 436-440 [1]
- `get` 442-444 [1]

### `class _UnsafePath` (474-475) [2]

### `class _FileScanOutcome` (664-674) [2]

### `class CacheSources` (912-916) [3]

### `class CacheSnapshot` (919-1097) [3]
- prop `enabled` 926-930 [3]
- prop `complete` 932-934 [3]
- prop `problem` 936-939 [3]
- prop `state` 941-945 [3]
- `summary` 947-964 [3]
- `total_failure_count` 966-974 [3]
- `failure_details` 976-989 [3]
- `decode_warning_count` 991-993 [3]
- `decode_warning_details` 995-1003 [3]
- `_display_failure_path` 1005-1017 [3]
- `_format_first_item_summary` 1019-1036 [3]
- `first_failure_summary` 1038-1045 [3]
- `first_warning_summary` 1047-1054 [3]
- `diagnostic_lines` 1056-1066 [3]
- `warning_diagnostic_lines` 1068-1078 [3]
- `__bool__` 1080-1081 [3]
- `lookup_provenance` 1083-1084 [3]
- `build` 1086-1097 [3]

### `class CacheMatch` (1100-1119) [3]
- prop `conflict` 1109-1111 [3]
- prop `preferred` 1113-1115 [3]
- prop `group` 1117-1119 [3]

### `class ConflictChoices` (1129-1146) [3]
- `__init__` 1131-1133 [3]
- `choose` 1135-1141 [3]
- `selected` 1143-1146 [3]
