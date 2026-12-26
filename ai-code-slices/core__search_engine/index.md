# `core/search_engine.py` — 1162L | 44.9 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:7fde8b08855b
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `os`, `re`, `unicodedata`, `dataclasses`, `pathlib`, `typing`, `.bundle_io`, `.lipsync_others`, `.monobehaviour_io`, `.subtitle_codec`, `.subtitle_doc`, `.subtitle_io`, `.text_encoding`, `.story_ast`, `sre_parse`
- **Classes (3):**
  - `SearchOptions` L568-575 [1]
  - `SearchResult` L578-591 [2]
  - `ProjectSearchEngine` L594-1162 [2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-577.py.txt`](01_L1-577.py.txt) | 1-577 | 20.5 | module: `_merge_ranges`..`validate_safe_regex_pattern` (15) |
| 2 | [`02_L578-1162.py.txt`](02_L578-1162.py.txt) | 578-1162 | 24.4 | ProjectSearchEngine: `_norm_search_with_spans`..`search_directory` (8) |

## Symbols

### `module`
- `_merge_ranges` 58-69 [1]
- `_expand_ignorecase_ranges` 72-84 [1]
- `_ranges_overlap` 87-98 [1]
- `_sig_overlaps` 101-104 [1]
- `_category_sig` 107-125 [1]
- `_item_sig` 128-174 [1]
- `_is_zero_width_op` 177-178 [1]
- `_is_nullable_seq` 181-203 [1]
- `_seq_first_sig` 206-223 [1]
- `_leading_literal_prefix` 226-237 [1]
- `_is_pure_literal_seq` 240-249 [1]
- `_check_branch_list_overlap` 252-276 [1]
- `_quantifier_is_repeated` 279-303 [1]
- `_check_raw_folded_alternations` 306-467 [1]
  - `_effective_in_repeat` 437-449 [1]
- `validate_safe_regex_pattern` 470-565 [1]
  - `_check_seq` 493-562 [1]

### `class SearchOptions` (568-575) [1]

### `class SearchResult` (578-591) [2]

### `class ProjectSearchEngine` (594-1162) [2]
- `_norm_search_with_spans` 599-649 [2]
- `_build_highlighted_snippet` 655-708 [2]
- `_compile_matcher` 710-780 [2]
  - `regex_matcher` 723-728 [2]
  - `whitespace_matcher` 737-752 [2]
  - `case_insensitive_matcher` 761-765 [2]
  - `exact_matcher` 769-778 [2]
- `_build_raw_to_clean_map` 782-810 [2]
- `_search_subtitle_document` 812-843 [2]
- `_search_lipsync_document` 845-887 [2]
- `search_file` 889-1079 [2]
- `search_directory` 1081-1162 [2]
  - `_on_walk_error` 1108-1110 [2]
