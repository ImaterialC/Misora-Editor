# `ui/mixins/shell_integration.py` — 1080L | 50.5 KB | `python_ast` (valid) | Base: `c11bbf1` | sha256-lf:6f6012307dbc
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ShellIntegrationMixin` [1-2]

## Context
- **Imports:** `__future__`, `ctypes`, `os`, `subprocess`, `sys`, `pathlib`, `tkinter`, `typing`, `winreg`, `core`, `ui`
- **Classes:** `ShellIntegrationMixin` L28-1080 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-539.py.txt`](01_L1-539.py.txt) | 1-539 | 25.2 | ShellIntegrationMixin: `_init_drag_and_drop`..`_launch_editor_on_file` (11) |
| 2 | [`02_L540-1080.py.txt`](02_L540-1080.py.txt) | 540-1080 | 25.3 | ShellIntegrationMixin: `_choose_app_and_open`..`on_register_unity3d_association` (16) |

## Symbols

### `class ShellIntegrationMixin` (28-1080) [1-2]
- `_init_drag_and_drop` 35-145 [1]
  - `_make_wndproc` 106-134 [1]
    - `_wndproc` 107-132 [1]
- `_cleanup_drag_and_drop` 147-168 [1]
- `_check_batch_safety` 170-209 [1]
- `_on_dnd_settings_dialog` 211-301 [1]
  - `_safe_close` 272-274 [1]
  - `_save` 276-296 [1]
- `_handle_dropped_paths` 303-397 [1]
- `_on_open_debug_log_file` 403-414 [1]
- `_on_results_right_click` 420-436 [1]
- `_on_opened_files_right_click` 438-445 [1]
- `_show_file_context_menu` 447-500 [1]
- `_open_containing_folder` 502-510 [1]
- `_launch_editor_on_file` 512-538 [1]
- `_choose_app_and_open` 540-544 [2]
- `_copy_to_clipboard` 546-570 [2]
- `on_set_external_editor` 572-581 [2]
- `on_clear_external_editor` 583-586 [2]
- `on_launch_datamine` 592-662 [2]
  - `_cancel` 625-628 [2]
  - `_ok` 630-636 [2]
- `on_select_datamine_exe` 664-678 [2]
- `on_open_datamine_folder` 680-684 [2]
- `on_open_backups_folder` 686-688 [2]
- `on_open_project_folder` 690-701 [2]
- `on_open_bepinex_folder` 703-705 [2]
- `on_open_program_folder` 707-709 [2]
- `on_open_xuat_text_folder` 711-740 [2]
- `on_open_redirected_resources_folder` 742-763 [2]
- `on_open_selected_search_folder` 765-770 [2]
- `on_open_paths_dialog` 772-979 [2]
  - `make_row` 799-812 [2]
  - `_browse_bak` 815-820 [2]
  - `_open_bak_folder` 822-826 [2]
  - `_browse_project` 846-851 [2]
  - `_open_project_folder_ui` 853-858 [2]
  - `_browse_datamine` 874-881 [2]
  - `_browse_npp` 888-895 [2]
  - `_browse_editor` 902-909 [2]
  - `_safe_close` 933-936 [2]
  - `_save_and_close` 938-973 [2]
- `on_register_unity3d_association` 985-1080 [2]
