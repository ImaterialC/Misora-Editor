# `ui/kernels/replace_kernel.py` — 1097L | 51.1 KB | `python_ast` (valid) | Base: `6a8a7a1` | sha256-lf:ae5a5e41adae
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `os`, `pathlib`, `types`, `typing`, `core`, `ui`
- **Classes (4):**
  - `_DiskConflict(ValueError)` L481-482 [1]
  - `_OpenSnapshot(NamedTuple)` L485-497 [1]
  - `_ReplacePlan(NamedTuple)` L500-515 [1]
  - `_ReplaceResult(NamedTuple)` L518-524 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-526.py.txt`](01_L1-526.py.txt) | 1-526 | 22.9 | module: `_replace_box_preserving_segments`..`_replace_current` (4) |
| 2 | [`02_L527-1097.py.txt`](02_L527-1097.py.txt) | 527-1097 | 28.3 | module: `_enumerate_candidates`..`_summarize_replace_all` (11) |

## Symbols

### `module`
- `_replace_box_preserving_segments` 17-90 [1]
- `on_replace_next` 93-236 [1]
- `on_replace_all` 239-319 [1]
- `_replace_current` 322-478 [1]
- `_enumerate_candidates` 527-570 [2]
  - `add` 545-550 [2]
  - `inaccessible` 552-553 [2]
- `_dirty` 573-575 [2]
- `_segments` 578-580 [2]
- `_snapshot` 583-604 [2]
- `_story_counts` 607-641 [2]
- `_scan_replace_all` 644-713 [2]
- `_preview_summary` 716-721 [2]
- `_confirm_replace_all` 724-764 [2]
- `_write_replace_all` 767-942 [2]
- `_refresh_replaced_files` 945-1068 [2]
- `_summarize_replace_all` 1071-1097 [2]

### `class _DiskConflict` (481-482) [1]

### `class _OpenSnapshot` (485-497) [1]

### `class _ReplacePlan` (500-515) [1]

### `class _ReplaceResult` (518-524) [1]
