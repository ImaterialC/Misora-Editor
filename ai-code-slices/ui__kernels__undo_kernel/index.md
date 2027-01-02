# `ui/kernels/undo_kernel.py` — 1531L | 69.2 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:b915e90cbe57
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `inspect`, `os`, `typing`, `ui`; 1 deferred
- **Classes (2):**
  - `_IncompleteCompensationError(RuntimeError)` L13-18 [1]
  - `_BulkReplayRolledBackError(RuntimeError)` L21-22 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-545.py.txt`](01_L1-545.py.txt) | 1-545 | 22.9 | module: `__init__`..`_run_history_step` (12) |
| 2 | [`02_L546-1047.py.txt`](02_L546-1047.py.txt) | 546-1047 | 23.7 | module: `on_undo`..`_apply_box_snapshot_replace_delta` (12) |
| 3 | [`03_L1048-1531.py.txt`](03_L1048-1531.py.txt) | 1048-1531 | 22.6 | module: `_apply_box_structural_delta`..`_apply_bulk_file_delta` (4) |

## Symbols

### `module`
- `_canon_path_key` 25-30 [1]
- `_record_saved_checkpoint` 33-58 [1]
- `_evaluate_checkpoints_for_op` 61-163 [1]
- `_confirm_closed_files_for_op` 166-204 [1]
- `_restore_failed_undo_op` 207-223 [1]
- `_should_sync_clean_view_after_history` 226-236 [1]
- `_after_undo_redo_jump` 239-274 [1]
- `_flush_before_history_op` 277-304 [1]
- `_collect_op_paths` 307-331 [1]
- `_quarantine_incomplete_op` 334-381 [1]
- `_run_history_step` 384-543 [1]
- `on_undo` 546-548 [2]
- `on_redo` 551-553 [2]
- `_ensure_delta_target_active` 556-575 [2]
- `_apply_delta` 578-621 [2]
- `_apply_native_adv_delta` 624-668 [2]
- `_apply_subtitle_delta` 671-679 [2]
- `_apply_box_edit_delta` 682-738 [2]
- `_apply_metadata_delta` 741-757 [2]
- `_capture_doc_replay_state` 760-827 [2]
- `_restore_doc_replay_state` 830-914 [2]
- `_apply_document_records_delta` 917-992 [2]
- `_apply_box_snapshot_replace_delta` 995-1045 [2]
- `_apply_box_structural_delta` 1048-1144 [3]
- `_apply_plain_text_delta` 1147-1161 [3]
- `_call_restore_bundle_checked` 1164-1211 [3]
- `_apply_bulk_file_delta` 1214-1531 [3]
  - `_refuse` 1216-1222 [3]

### `class _IncompleteCompensationError` (13-18) [1]
- `__init__` 16-18 [1]

### `class _BulkReplayRolledBackError` (21-22) [1]
