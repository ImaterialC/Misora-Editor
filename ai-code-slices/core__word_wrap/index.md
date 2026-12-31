# `core/word_wrap.py` — 686L | 23.8 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:07dc366a1680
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
| 1 | [`01_L1-331.py.txt`](01_L1-331.py.txt) | 1-331 | 10.7 | module: `_is_extending_codepoint`..`_wrap_single_line` (11) |
| 2 | [`02_L332-686.py.txt`](02_L332-686.py.txt) | 332-686 | 13.0 | module: `_join_paragraph_lines`..`wrap_text` (11) |

## Symbols

### `module`
- `_is_extending_codepoint` 64-72 [1]
- `iter_graphemes` 75-106 [1]
- `_is_cjk_char` 109-120 [1]
- `_classify_ngui_token` 123-133 [1]
- `_tokenize_line` 136-159 [1]
- `_prev_visible_idx` 162-169 [1]
- `_next_visible_idx` 172-180 [1]
- `_has_only_leading_spaces_or_tags` 183-188 [1]
- `_is_tag_boundary_safe` 191-199 [1]
- `_collect_break_candidates` 202-251 [1]
- `_wrap_single_line` 254-329 [1]
- `_join_paragraph_lines` 332-354 [2]
- `_parse_open_tag_meta` 357-381 [2]
- `_parse_close_tag_kind` 384-399 [2]
- `_advance_tag_stack` 402-421 [2]
- `split_wrapped_lines_into_boxes` 424-449 [2]
- `_trailing_tag_token` 452-459 [2]
- `_leading_tag_token` 462-465 [2]
- `strip_carryover_tag_seam` 468-501 [2]
- `_join_unwrap_lines` 504-540 [2]
- `unwrap_text` 543-595 [2]
- `wrap_text` 598-686 [2]

### `class WrapResult` (33-43) [1]

### `class UnwrapResult` (46-54) [1]

### `class _Token` (57-61) [1]
