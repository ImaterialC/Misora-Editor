# `ui/dialogs/xuat_import_dialog.py` — 1299L | 57.6 KB | `python_ast` (valid) | Base: `daec0cf` | sha256-lf:607a16b7f64f
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ImportFromXUATDialog` [1-3]

## Context
- **Imports:** `__future__`, `copy`, `os`, `tkinter`, `pathlib`, `typing`, `assets`, `core`, `ui`, `.xuat_cleanup_dialog`, `.xuat_snapshots`
- **Classes:** `ImportFromXUATDialog(tk.Toplevel)` L40-1299 [1-3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-409.py.txt`](01_L1-409.py.txt) | 1-409 | 17.8 | ImportFromXUATDialog: `__init__`..`_on_group_select_all` (17) |
| 2 | [`02_L410-863.py.txt`](02_L410-863.py.txt) | 410-863 | 20.4 | ImportFromXUATDialog: `_update_group_header_state`..`_bind_paired_box_events` (4) |
| 3 | [`03_L864-1299.py.txt`](03_L864-1299.py.txt) | 864-1299 | 19.4 | ImportFromXUATDialog: `_step_candidate`..`_on_close` (9) |

## Symbols

### `class ImportFromXUATDialog` (40-1299) [1-3]
- `__init__` 48-95 [1]
- `_build_ui` 97-217 [1]
- `_refresh_archive_optout_warning` 219-227 [1]
- `_on_rows_configure` 229-231 [1]
- `_on_canvas_configure` 233-235 [1]
- `_on_outer_mousewheel` 237-240 [1]
- `_on_reload_index` 242-271 [1]
  - `_on_done` 253-266 [1]
- `_get_immutable_jp_key` 273-283 [1]
- `_norm_file_str` 285-292 [1]
- `_get_current_doc_revision` 294-299 [1]
- `_capture_doc_identity` 301-312 [1]
- `_validate_document_identity` 314-331 [1]
- `_bind_mousewheel_recursive` 333-343 [1]
- `_build_section_header` 345-353 [1]
- `_get_group_rows` 355-362 [1]
- `_make_tristate_group_header` 364-389 [1]
- `_on_group_select_all` 391-408 [1]
- `_update_group_header_state` 410-461 [2]
- `_create_paired_box_row` 463-680 [2]
  - `_on_skip_changed` 647-649 [2]
- `_populate_rows` 682-816 [2]
- `_bind_paired_box_events` 818-862 [2]
  - `_on_press` 820-827 [2]
  - `_on_drag` 829-834 [2]
  - `_on_focus_out` 836-838 [2]
  - `_on_wheel` 840-847 [2]
  - `_on_shift_wheel` 849-856 [2]
- `_step_candidate` 864-866 [3]
- `_step_section_candidate` 868-884 [3]
- `_select_candidate` 886-887 [3]
- `_select_section_candidate` 889-917 [3]
- `_apply_conflict_scope` 919-939 [3]
- `_set_filter` 941-969 [3]
- `_format_box_list` 971-975 [3]
- `_on_apply_import` 977-1270 [3]
- `_on_close` 1272-1299 [3]
