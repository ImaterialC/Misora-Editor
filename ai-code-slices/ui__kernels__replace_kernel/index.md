# `ui/kernels/replace_kernel.py` — 1099L | 51.2 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:1262e5c6a718
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `os`, `pathlib`, `types`, `typing`, `core`, `ui`
- **Classes (4):**
  - `_DiskConflict(ValueError)` L483-484 [1]
  - `_OpenSnapshot(NamedTuple)` L487-499 [1]
  - `_ReplacePlan(NamedTuple)` L502-517 [1]
  - `_ReplaceResult(NamedTuple)` L520-526 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-528.py.txt`](01_L1-528.py.txt) | 1-528 | 23.0 | module: `_replace_box_preserving_segments`..`_replace_current` (4) |
| 2 | [`02_L529-1099.py.txt`](02_L529-1099.py.txt) | 529-1099 | 28.3 | module: `_enumerate_candidates`..`_summarize_replace_all` (11) |

## Symbols

### `module`
- `_replace_box_preserving_segments` 17-90 [1]
- `on_replace_next` 93-238 [1]
- `on_replace_all` 241-321 [1]
- `_replace_current` 324-480 [1]
- `_enumerate_candidates` 529-572 [2]
  - `add` 547-552 [2]
  - `inaccessible` 554-555 [2]
- `_dirty` 575-577 [2]
- `_segments` 580-582 [2]
- `_snapshot` 585-606 [2]
- `_story_counts` 609-643 [2]
- `_scan_replace_all` 646-715 [2]
- `_preview_summary` 718-723 [2]
- `_confirm_replace_all` 726-766 [2]
- `_write_replace_all` 769-944 [2]
- `_refresh_replaced_files` 947-1070 [2]
- `_summarize_replace_all` 1073-1099 [2]

### `class _DiskConflict` (483-484) [1]

### `class _OpenSnapshot` (487-499) [1]

### `class _ReplacePlan` (502-517) [1]

### `class _ReplaceResult` (520-526) [1]
