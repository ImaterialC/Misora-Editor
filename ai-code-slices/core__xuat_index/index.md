# `core/xuat_index.py` — 1058L | 40.0 KB | `python_ast` (valid) | Base: `c11bbf1` | sha256-lf:7f77dc763fa3
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `os`, `queue`, `re`, `stat`, `threading`, `time`, `enum`, `unicodedata`, `dataclasses`, `pathlib`, `typing`, `.ngui_tags`, `.story_ast`, `.text_encoding`, `.xunity_sync`; 2 deferred
- **Classes (10):**
  - `XuatEntry` L219-233 [1]
  - `XuatLookupResult` L236-241 [1]
  - `CacheState(str, Enum)` L257-262 [1]
  - `ScanHealth(str, Enum)` L265-271 [1]
  - `XuatIndex` L284-443 [1]
  - `_UnsafePath(ValueError)` L473-474 [1]
  - `CacheSources` L743-747 [2]
  - (+3 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-529.py.txt`](01_L1-529.py.txt) | 1-529 | 19.0 | module: `_to_long_path`..`_verify_open` (34) |
| 2 | [`02_L530-1058.py.txt`](02_L530-1058.py.txt) | 530-1058 | 20.9 | module: `_read_source`..`analyze_story_matches` (33) |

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
- `_record_skip` 274-281 [1]
- `_parse_rows` 455-470 [1]
- `_identity` 477-479 [1]
- `_canonical` 482-501 [1]
- `_verify_open` 504-527 [1]
- `_read_source` 530-539 [2]
- `read_indexed_source` 542-547 [2]
- `_files` 550-606 [2]
  - `walk` 554-588 [2]
- `_format_decode_error` 609-651 [2]
- `_scan` 654-717 [2]
- `build_xuat_index` 720-740 [2]
- `match_box` 953-957 [2]
- `build_xuat_index_async` 980-999 [2]
  - `worker` 990-995 [2]
- `analyze_story_matches` 1002-1058 [2]

### `class XuatEntry` (219-233) [1]
- prop `provenance` 231-233 [1]

### `class XuatLookupResult` (236-241) [1]

### `class CacheState` (257-262) [1]

### `class ScanHealth` (265-271) [1]

### `class XuatIndex` (284-443) [1]
- `__init__` 287-308 [1]
- prop `complete` 310-312 [1]
- prop `entries_read` 314-317 [1]
- prop `unique_keys` 319-322 [1]
- prop `duplicate_keys` 324-327 [1]
- prop `duplicate_entries` 329-332 [1]
- `add_entry` 334-346 [1]
- `lookup_all_by_norm_key` 348-355 [1]
- `lookup_by_value` 357-361 [1]
- `_dedup_candidates` 363-372 [1]
- `lookup_candidates` 374-400 [1]
- `lookup_provenance` 402-414 [1]
- `lookup_translation` 416-421 [1]
- `__bool__` 424-425 [1]
- `__len__` 427-428 [1]
- `__contains__` 430-433 [1]
- `__getitem__` 435-439 [1]
- `get` 441-443 [1]

### `class _UnsafePath` (473-474) [1]

### `class CacheSources` (743-747) [2]

### `class CacheSnapshot` (750-928) [2]
- prop `enabled` 757-761 [2]
- prop `complete` 763-765 [2]
- prop `problem` 767-770 [2]
- prop `state` 772-776 [2]
- `summary` 778-795 [2]
- `total_failure_count` 797-805 [2]
- `failure_details` 807-820 [2]
- `decode_warning_count` 822-824 [2]
- `decode_warning_details` 826-834 [2]
- `_display_failure_path` 836-848 [2]
- `_format_first_item_summary` 850-867 [2]
- `first_failure_summary` 869-876 [2]
- `first_warning_summary` 878-885 [2]
- `diagnostic_lines` 887-897 [2]
- `warning_diagnostic_lines` 899-909 [2]
- `__bool__` 911-912 [2]
- `lookup_provenance` 914-915 [2]
- `build` 917-928 [2]

### `class CacheMatch` (931-950) [2]
- prop `conflict` 940-942 [2]
- prop `preferred` 944-946 [2]
- prop `group` 948-950 [2]

### `class ConflictChoices` (960-977) [2]
- `__init__` 962-964 [2]
- `choose` 966-972 [2]
- `selected` 974-977 [2]
