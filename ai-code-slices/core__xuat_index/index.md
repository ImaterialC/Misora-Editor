# `core/xuat_index.py` — 1230L | 46.1 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:824870d9e1df
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `os`, `queue`, `re`, `stat`, `threading`, `time`, `concurrent`, `enum`, `unicodedata`, `dataclasses`, `pathlib`, `typing`, `.ngui_tags`, `.story_ast`, `.text_encoding`, `.xunity_sync`; 2 deferred
- **Classes (11):**
  - `XuatEntry` L223-237 [1]
  - `XuatLookupResult` L240-245 [1]
  - `CacheState(str, Enum)` L261-266 [1]
  - `ScanHealth(str, Enum)` L269-275 [1]
  - `XuatIndex` L288-447 [1]
  - `_UnsafePath(ValueError)` L477-478 [2]
  - `_FileScanOutcome` L667-677 [2]
  - (+4 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-449.py.txt`](01_L1-449.py.txt) | 1-449 | 15.2 | module: `_to_long_path`..`get` (30) |
| 2 | [`02_L450-891.py.txt`](02_L450-891.py.txt) | 450-891 | 18.1 | module: `_parse_rows`..`_scan` (12) |
| 3 | [`03_L892-1230.py.txt`](03_L892-1230.py.txt) | 892-1230 | 12.8 | module: `build_xuat_index`..`analyze_story_matches` (28) |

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
- `resolve_xuat_text_roots` 161-220 [1]
  - `_add` 166-176 [1]
- `compute_file_sha256` 248-258 [1]
- `_record_skip` 278-285 [1]
- `_parse_rows` 459-474 [2]
- `_identity` 481-483 [2]
- `_canonical` 486-505 [2]
- `_verify_open` 508-531 [2]
- `_read_source` 534-543 [2]
- `read_indexed_source` 546-551 [2]
- `_files` 554-610 [2]
  - `walk` 558-592 [2]
- `_format_decode_error` 613-655 [2]
- `_xuat_worker_count` 662-664 [2]
- `_scan_single_file` 680-742 [2]
- `_merge_scan_outcome` 745-767 [2]
- `_scan` 770-889 [2]
- `build_xuat_index` 892-912 [3]
- `match_box` 1125-1129 [3]
- `build_xuat_index_async` 1152-1171 [3]
  - `worker` 1162-1167 [3]
- `analyze_story_matches` 1174-1230 [3]

### `class XuatEntry` (223-237) [1]
- prop `provenance` 235-237 [1]

### `class XuatLookupResult` (240-245) [1]

### `class CacheState` (261-266) [1]

### `class ScanHealth` (269-275) [1]

### `class XuatIndex` (288-447) [1]
- `__init__` 291-312 [1]
- prop `complete` 314-316 [1]
- prop `entries_read` 318-321 [1]
- prop `unique_keys` 323-326 [1]
- prop `duplicate_keys` 328-331 [1]
- prop `duplicate_entries` 333-336 [1]
- `add_entry` 338-350 [1]
- `lookup_all_by_norm_key` 352-359 [1]
- `lookup_by_value` 361-365 [1]
- `_dedup_candidates` 367-376 [1]
- `lookup_candidates` 378-404 [1]
- `lookup_provenance` 406-418 [1]
- `lookup_translation` 420-425 [1]
- `__bool__` 428-429 [1]
- `__len__` 431-432 [1]
- `__contains__` 434-437 [1]
- `__getitem__` 439-443 [1]
- `get` 445-447 [1]

### `class _UnsafePath` (477-478) [2]

### `class _FileScanOutcome` (667-677) [2]

### `class CacheSources` (915-919) [3]

### `class CacheSnapshot` (922-1100) [3]
- prop `enabled` 929-933 [3]
- prop `complete` 935-937 [3]
- prop `problem` 939-942 [3]
- prop `state` 944-948 [3]
- `summary` 950-967 [3]
- `total_failure_count` 969-977 [3]
- `failure_details` 979-992 [3]
- `decode_warning_count` 994-996 [3]
- `decode_warning_details` 998-1006 [3]
- `_display_failure_path` 1008-1020 [3]
- `_format_first_item_summary` 1022-1039 [3]
- `first_failure_summary` 1041-1048 [3]
- `first_warning_summary` 1050-1057 [3]
- `diagnostic_lines` 1059-1069 [3]
- `warning_diagnostic_lines` 1071-1081 [3]
- `__bool__` 1083-1084 [3]
- `lookup_provenance` 1086-1087 [3]
- `build` 1089-1100 [3]

### `class CacheMatch` (1103-1122) [3]
- prop `conflict` 1112-1114 [3]
- prop `preferred` 1116-1118 [3]
- prop `group` 1120-1122 [3]

### `class ConflictChoices` (1132-1149) [3]
- `__init__` 1134-1136 [3]
- `choose` 1138-1144 [3]
- `selected` 1146-1149 [3]
