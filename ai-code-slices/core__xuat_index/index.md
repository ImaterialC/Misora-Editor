# `core/xuat_index.py` — 956L | 35.7 KB | `python_ast` (valid) | Base: `54e2ac4` | sha256-lf:677c8d56a94a
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `os`, `queue`, `re`, `stat`, `threading`, `time`, `enum`, `unicodedata`, `dataclasses`, `pathlib`, `typing`, `.ngui_tags`, `.story_ast`, `.text_encoding`, `.xunity_sync`; 2 deferred
- **Classes (10):**
  - `XuatEntry` L219-233 [1]
  - `XuatLookupResult` L236-241 [1]
  - `CacheState(str, Enum)` L257-262 [1]
  - `ScanHealth(str, Enum)` L265-270 [1]
  - `XuatIndex` L273-430 [1]
  - `_UnsafePath(ValueError)` L460-461 [1]
  - `CacheSources` L698-702 [2]
  - (+3 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-468.py.txt`](01_L1-468.py.txt) | 1-468 | 15.8 | module: `_to_long_path`..`_identity` (31) |
| 2 | [`02_L469-956.py.txt`](02_L469-956.py.txt) | 469-956 | 19.9 | module: `_canonical`..`analyze_story_matches` (30) |

## Symbols

### `module`
- `_to_long_path` 53-65 [1]
- `_strip_long_path_prefix` 68-77 [1]
- `_is_excluded_xuat_file` 80-86 [1]
- `unescape_xuat_value` 89-100 [1]
  - `_repl` 94-98 [1]
- `unescape_xuat_key` 103-113 [1]
- `normalize_xuat_key` 116-139 [1]
- `_is_canonical_en_text_dir` 142-145 [1]
- `_is_inside_canonical_en_text` 148-157 [1]
- `resolve_xuat_text_roots` 160-216 [1]
  - `_add` 165-172 [1]
- `compute_file_sha256` 244-254 [1]
- `_parse_rows` 442-457 [1]
- `_identity` 464-466 [1]
- `_canonical` 469-488 [2]
- `_verify_open` 491-514 [2]
- `_read_source` 517-526 [2]
- `read_indexed_source` 529-534 [2]
- `_files` 537-592 [2]
  - `walk` 541-575 [2]
- `_format_decode_error` 595-612 [2]
- `_scan` 615-673 [2]
- `build_xuat_index` 676-695 [2]
- `match_box` 851-855 [2]
- `build_xuat_index_async` 878-897 [2]
  - `worker` 888-893 [2]
- `analyze_story_matches` 900-956 [2]

### `class XuatEntry` (219-233) [1]
- prop `provenance` 231-233 [1]

### `class XuatLookupResult` (236-241) [1]

### `class CacheState` (257-262) [1]

### `class ScanHealth` (265-270) [1]

### `class XuatIndex` (273-430) [1]
- `__init__` 276-295 [1]
- prop `complete` 297-299 [1]
- prop `entries_read` 301-304 [1]
- prop `unique_keys` 306-309 [1]
- prop `duplicate_keys` 311-314 [1]
- prop `duplicate_entries` 316-319 [1]
- `add_entry` 321-333 [1]
- `lookup_all_by_norm_key` 335-342 [1]
- `lookup_by_value` 344-348 [1]
- `_dedup_candidates` 350-359 [1]
- `lookup_candidates` 361-387 [1]
- `lookup_provenance` 389-401 [1]
- `lookup_translation` 403-408 [1]
- `__bool__` 411-412 [1]
- `__len__` 414-415 [1]
- `__contains__` 417-420 [1]
- `__getitem__` 422-426 [1]
- `get` 428-430 [1]

### `class _UnsafePath` (460-461) [1]

### `class CacheSources` (698-702) [2]

### `class CacheSnapshot` (705-826) [2]
- prop `enabled` 712-716 [2]
- prop `complete` 718-720 [2]
- prop `problem` 722-725 [2]
- prop `state` 727-731 [2]
- `summary` 733-740 [2]
- `total_failure_count` 742-750 [2]
- `failure_details` 752-765 [2]
- `_display_failure_path` 767-779 [2]
- `first_failure_summary` 781-795 [2]
- `diagnostic_lines` 797-807 [2]
- `__bool__` 809-810 [2]
- `lookup_provenance` 812-813 [2]
- `build` 815-826 [2]

### `class CacheMatch` (829-848) [2]
- prop `conflict` 838-840 [2]
- prop `preferred` 842-844 [2]
- prop `group` 846-848 [2]

### `class ConflictChoices` (858-875) [2]
- `__init__` 860-862 [2]
- `choose` 864-870 [2]
- `selected` 872-875 [2]
