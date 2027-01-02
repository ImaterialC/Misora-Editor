# `core/search_engine.py` — 1722L | 66.3 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:386c4a62e940
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ProjectSearchEngine` [2-4]

## Context
- **Imports:** `__future__`, `os`, `re`, `threading`, `unicodedata`, `collections`, `concurrent`, `dataclasses`, `pathlib`, `typing`, `.bundle_io`, `.lipsync_others`, `.monobehaviour_io`, `.subtitle_codec`, `.subtitle_doc`, `.subtitle_io`, `.text_encoding`, `.story_ast`, `sre_parse`
- **Classes (5):**
  - `SearchOptions` L585-592 [2]
  - `SearchResult` L595-608 [2]
  - `_CachedSearchEntry` L611-621 [2]
  - `_FileSearchOutcome` L624-631 [2]
  - `ProjectSearchEngine` L639-1722 [2-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-487.py.txt`](01_L1-487.py.txt) | 1-487 | 16.3 | module: `_merge_ranges`..`_check_raw_folded_alternations` (14) |
| 2 | [`02_L488-935.py.txt`](02_L488-935.py.txt) | 488-935 | 17.8 | module: `validate_safe_regex_pattern`..`_compile_matcher` (13) |
| 3 | [`03_L936-1320.py.txt`](03_L936-1320.py.txt) | 936-1320 | 15.9 | ProjectSearchEngine: `_build_raw_to_clean_map`..`_load_disk_bundle_cached` (11) |
| 4 | [`04_L1321-1722.py.txt`](04_L1321-1722.py.txt) | 1321-1722 | 16.3 | ProjectSearchEngine: `_load_disk_text_cached`..`search_directory` (6) |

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
- `validate_safe_regex_pattern` 488-582 [2]
  - `_check_seq` 511-577 [2]
- `_search_worker_count` 634-636 [2]

### `class SearchOptions` (585-592) [2]

### `class SearchResult` (595-608) [2]

### `class _CachedSearchEntry` (611-621) [2]

### `class _FileSearchOutcome` (624-631) [2]

### `class ProjectSearchEngine` (639-1722) [2-4]
- `__init__` 644-648 [2]
- `_ensure_cache_state` 650-665 [2]
- `_norm_cache_path` 667-673 [2]
- `_cache_get` 675-689 [2]
- `_cache_put` 691-708 [2]
- `invalidate_path` 710-723 [2]
- `clear_cache` 725-730 [2]
- `cache_size` 732-736 [2]
- `_norm_search_with_spans` 738-801 [2]
- `_build_highlighted_snippet` 807-860 [2]
- `_compile_matcher` 862-934 [2]
  - `regex_matcher` 875-882 [2]
  - `whitespace_matcher` 891-906 [2]
  - `case_insensitive_matcher` 915-919 [2]
  - `exact_matcher` 923-932 [2]
- `_build_raw_to_clean_map` 936-964 [3]
- `_search_subtitle_document` 966-997 [3]
- `_search_lipsync_document` 999-1041 [3]
- `_build_story_cache_entry` 1043-1063 [3]
- `_build_subtitle_cache_entry` 1065-1071 [3]
- `_build_lipsync_cache_entry` 1073-1083 [3]
- `_search_cached_story_entry` 1085-1161 [3]
- `_search_cached_subtitle_entry` 1163-1192 [3]
- `_search_cached_lipsync_entry` 1194-1233 [3]
- `_search_text_lines` 1235-1262 [3]
- `_load_disk_bundle_cached` 1264-1319 [3]
- `_load_disk_text_cached` 1321-1352 [4]
- `_make_cancel_checker` 1354-1365 [4]
- `_search_file_with_matcher` 1367-1438 [4]
- `search_file` 1440-1466 [4]
- `search_files` 1468-1648 [4]
  - `_worker_is_cancelled` 1558-1559 [4]
  - `_scan_worker` 1561-1592 [4]
    - `_rec_err` 1567-1568 [4]
    - `_rec_skip` 1570-1571 [4]
- `search_directory` 1650-1722 [4]
  - `_on_walk_error` 1681-1683 [4]
