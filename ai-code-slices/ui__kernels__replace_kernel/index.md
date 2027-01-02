# `ui/kernels/replace_kernel.py` — 1148L | 53.8 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:a3c857b83b55
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `os`, `pathlib`, `types`, `typing`, `core`, `ui`
- **Classes (4):**
  - `_DiskConflict(ValueError)` L483-484 [1]
  - `_OpenSnapshot(NamedTuple)` L487-499 [1]
  - `_ReplacePlan(NamedTuple)` L502-517 [1]
  - `_ReplaceResult(NamedTuple)` L520-527 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-584.py.txt`](01_L1-584.py.txt) | 1-584 | 25.1 | module: `_replace_box_preserving_segments`..`_enumerate_candidates` (6) |
| 2 | [`02_L585-1148.py.txt`](02_L585-1148.py.txt) | 585-1148 | 28.7 | module: `_dirty`..`_summarize_replace_all` (10) |

## Symbols

### `module`
- `_replace_box_preserving_segments` 17-90 [1]
- `on_replace_next` 93-238 [1]
- `on_replace_all` 241-321 [1]
- `_replace_current` 324-480 [1]
- `_canon_digest_key` 530-536 [1]
- `_enumerate_candidates` 539-582 [1]
  - `add` 557-562 [1]
  - `inaccessible` 564-565 [1]
- `_dirty` 585-587 [2]
- `_segments` 590-592 [2]
- `_snapshot` 595-616 [2]
- `_story_counts` 619-653 [2]
- `_scan_replace_all` 656-725 [2]
- `_preview_summary` 728-733 [2]
- `_confirm_replace_all` 736-776 [2]
- `_write_replace_all` 779-992 [2]
- `_refresh_replaced_files` 995-1119 [2]
- `_summarize_replace_all` 1122-1148 [2]

### `class _DiskConflict` (483-484) [1]

### `class _OpenSnapshot` (487-499) [1]

### `class _ReplacePlan` (502-517) [1]

### `class _ReplaceResult` (520-527) [1]
