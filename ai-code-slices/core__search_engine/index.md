# `core/search_engine.py` — 1717L | 65.7 KB | `python_ast` (valid) | Base: `4f6d128` | sha256-lf:5446f3bf87d2
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ProjectSearchEngine` [2-4]

## Context
- **Imports:** `__future__`, `os`, `re`, `threading`, `unicodedata`, `collections`, `concurrent`, `dataclasses`, `pathlib`, `typing`, `.bundle_io`, `.lipsync_others`, `.monobehaviour_io`, `.subtitle_codec`, `.subtitle_doc`, `.subtitle_io`, `.text_encoding`, `.story_ast`, `sre_parse`
- **Classes (5):**
  - `SearchOptions` L586-593 [2]
  - `SearchResult` L596-609 [2]
  - `_CachedSearchEntry` L612-622 [2]
  - `_FileSearchOutcome` L625-632 [2]
  - `ProjectSearchEngine` L640-1717 [2-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-487.py.txt`](01_L1-487.py.txt) | 1-487 | 16.3 | module: `_merge_ranges`..`_check_raw_folded_alternations` (14) |
| 2 | [`02_L488-930.py.txt`](02_L488-930.py.txt) | 488-930 | 17.3 | module: `validate_safe_regex_pattern`..`_compile_matcher` (13) |
| 3 | [`03_L931-1315.py.txt`](03_L931-1315.py.txt) | 931-1315 | 15.9 | ProjectSearchEngine: `_build_raw_to_clean_map`..`_load_disk_bundle_cached` (11) |
| 4 | [`04_L1316-1717.py.txt`](04_L1316-1717.py.txt) | 1316-1717 | 16.3 | ProjectSearchEngine: `_load_disk_text_cached`..`search_directory` (6) |

## Symbols

### `module`
- `_merge_ranges` 71-82 [1]
- `_expand_ignorecase_ranges` 85-97 [1]
- `_ranges_overlap` 100-111 [1]
- `_sig_overlaps` 114-117 [1]
- `_category_sig` 120-138 [1]
- `_item_sig` 141-187 [1]
- `_is_zero_width_op` 190-191 [1]
- `_is_nullable_seq` 194-216 [1]
- `_seq_first_sig` 219-236 [1]
- `_leading_literal_prefix` 239-250 [1]
- `_is_pure_literal_seq` 253-262 [1]
- `_check_branch_list_overlap` 265-289 [1]
- `_quantifier_is_repeated` 292-316 [1]
- `_check_raw_folded_alternations` 319-485 [1]
  - `_effective_in_repeat` 455-467 [1]
- `validate_safe_regex_pattern` 488-583 [2]
  - `_check_seq` 511-580 [2]
- `_search_worker_count` 635-637 [2]

### `class SearchOptions` (586-593) [2]

### `class SearchResult` (596-609) [2]

### `class _CachedSearchEntry` (612-622) [2]

### `class _FileSearchOutcome` (625-632) [2]

### `class ProjectSearchEngine` (640-1717) [2-4]
- `__init__` 645-649 [2]
- `_ensure_cache_state` 651-666 [2]
- `_norm_cache_path` 668-674 [2]
- `_cache_get` 676-690 [2]
- `_cache_put` 692-709 [2]
- `invalidate_path` 711-724 [2]
- `clear_cache` 726-731 [2]
- `cache_size` 733-737 [2]
- `_norm_search_with_spans` 739-796 [2]
- `_build_highlighted_snippet` 802-855 [2]
- `_compile_matcher` 857-929 [2]
  - `regex_matcher` 870-877 [2]
  - `whitespace_matcher` 886-901 [2]
  - `case_insensitive_matcher` 910-914 [2]
  - `exact_matcher` 918-927 [2]
- `_build_raw_to_clean_map` 931-959 [3]
- `_search_subtitle_document` 961-992 [3]
- `_search_lipsync_document` 994-1036 [3]
- `_build_story_cache_entry` 1038-1058 [3]
- `_build_subtitle_cache_entry` 1060-1066 [3]
- `_build_lipsync_cache_entry` 1068-1078 [3]
- `_search_cached_story_entry` 1080-1156 [3]
- `_search_cached_subtitle_entry` 1158-1187 [3]
- `_search_cached_lipsync_entry` 1189-1228 [3]
- `_search_text_lines` 1230-1257 [3]
- `_load_disk_bundle_cached` 1259-1314 [3]
- `_load_disk_text_cached` 1316-1347 [4]
- `_make_cancel_checker` 1349-1360 [4]
- `_search_file_with_matcher` 1362-1433 [4]
- `search_file` 1435-1461 [4]
- `search_files` 1463-1643 [4]
  - `_worker_is_cancelled` 1553-1554 [4]
  - `_scan_worker` 1556-1587 [4]
    - `_rec_err` 1562-1563 [4]
    - `_rec_skip` 1565-1566 [4]
- `search_directory` 1645-1717 [4]
  - `_on_walk_error` 1676-1678 [4]
