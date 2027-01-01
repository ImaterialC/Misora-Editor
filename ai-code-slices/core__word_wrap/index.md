# `core/word_wrap.py` — 764L | 27.1 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:d2977c0b625b
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `re`, `unicodedata`, `dataclasses`, `typing`, `.ngui_tags`
- **Classes (3):**
  - `WrapResult` L33-43 [1]
  - `UnwrapResult` L46-54 [1]
  - `_Token` L57-61 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-389.py.txt`](01_L1-389.py.txt) | 1-389 | 13.0 | module: `_is_extending_codepoint`..`_parse_open_tag_meta` (13) |
| 2 | [`02_L390-764.py.txt`](02_L390-764.py.txt) | 390-764 | 14.1 | module: `_parse_close_tag_kind`..`wrap_text` (12) |

## Symbols

### `module`
- `_is_extending_codepoint` 64-72 [1]
- `iter_graphemes` 75-112 [1]
- `_is_cjk_char` 115-126 [1]
- `_classify_ngui_token` 129-139 [1]
- `_tokenize_line` 142-165 [1]
- `_prev_visible_idx` 168-175 [1]
- `_next_visible_idx` 178-186 [1]
- `_has_only_leading_spaces_or_tags` 189-194 [1]
- `_is_tag_boundary_safe` 197-205 [1]
- `_collect_break_candidates` 208-257 [1]
- `_wrap_single_line` 260-335 [1]
- `_join_paragraph_lines` 338-360 [1]
- `_parse_open_tag_meta` 363-387 [1]
- `_parse_close_tag_kind` 390-405 [2]
- `_advance_tag_stack` 408-427 [2]
- `split_wrapped_lines_into_boxes` 430-455 [2]
- `_trailing_tag_token` 458-465 [2]
- `_leading_tag_token` 468-471 [2]
- `strip_carryover_tag_seam` 474-507 [2]
- `missing_space_edges` 514-536 [2]
- `needs_inter_segment_space` 539-541 [2]
- `repair_adv_separator` 544-576 [2]
  - `edge` 547-557 [2]
  - `without` 564-566 [2]
- `_join_unwrap_lines` 579-615 [2]
- `unwrap_text` 618-670 [2]
- `wrap_text` 673-764 [2]

### `class WrapResult` (33-43) [1]

### `class UnwrapResult` (46-54) [1]

### `class _Token` (57-61) [1]
