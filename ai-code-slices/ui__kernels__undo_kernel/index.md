# `ui/kernels/undo_kernel.py` — 1105L | 51.0 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:dcb5fb0f4219
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `typing`, `ui`; 1 deferred

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-536.py.txt`](01_L1-536.py.txt) | 1-536 | 23.1 | module: `_record_saved_checkpoint`..`_apply_delta` (10) |
| 2 | [`02_L537-1105.py.txt`](02_L537-1105.py.txt) | 537-1105 | 28.0 | module: `_apply_native_adv_delta`..`_apply_bulk_file_delta` (9) |

## Symbols

### `module`
- `_record_saved_checkpoint` 11-32 [1]
- `_evaluate_checkpoints_for_op` 35-129 [1]
- `_confirm_closed_files_for_op` 132-170 [1]
- `_restore_failed_undo_op` 173-189 [1]
- `_should_sync_clean_view_after_history` 192-202 [1]
- `_after_undo_redo_jump` 205-240 [1]
- `on_undo` 243-353 [1]
- `on_redo` 356-466 [1]
- `_ensure_delta_target_active` 469-488 [1]
- `_apply_delta` 491-534 [1]
- `_apply_native_adv_delta` 537-581 [2]
- `_apply_subtitle_delta` 584-592 [2]
- `_apply_box_edit_delta` 595-651 [2]
- `_apply_metadata_delta` 654-670 [2]
- `_apply_document_records_delta` 673-755 [2]
- `_apply_box_snapshot_replace_delta` 758-803 [2]
- `_apply_box_structural_delta` 806-941 [2]
- `_apply_plain_text_delta` 944-958 [2]
- `_apply_bulk_file_delta` 961-1105 [2]
