# `ui/mixins/shell_integration.py` — 1129L | 53.2 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:3f60ce615721
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ShellIntegrationMixin` [1-2]

## Context
- **Imports:** `__future__`, `ctypes`, `os`, `subprocess`, `sys`, `pathlib`, `tkinter`, `typing`, `winreg`, `core`, `ui`; 1 deferred
- **Classes:** `ShellIntegrationMixin` L29-1129 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-566.py.txt`](01_L1-566.py.txt) | 1-566 | 26.6 | ShellIntegrationMixin: `_init_drag_and_drop`..`_open_containing_folder` (10) |
| 2 | [`02_L567-1129.py.txt`](02_L567-1129.py.txt) | 567-1129 | 26.6 | ShellIntegrationMixin: `_launch_editor_on_file`..`on_register_unity3d_association` (17) |

## Symbols

### `class ShellIntegrationMixin` (29-1129) [1-2]
- `_init_drag_and_drop` 36-163 [1]
  - `_make_wndproc` 117-152 [1]
    - `_wndproc` 118-150 [1]
- `_cleanup_drag_and_drop` 165-186 [1]
- `_check_batch_safety` 188-227 [1]
- `_on_dnd_settings_dialog` 229-319 [1]
  - `_safe_close` 290-292 [1]
  - `_save` 294-314 [1]
- `_handle_dropped_paths` 321-443 [1]
- `_on_open_debug_log_file` 449-460 [1]
- `_on_results_right_click` 466-482 [1]
- `_on_opened_files_right_click` 484-491 [1]
- `_show_file_context_menu` 493-555 [1]
- `_open_containing_folder` 557-565 [1]
- `_launch_editor_on_file` 567-593 [2]
- `_choose_app_and_open` 595-599 [2]
- `_copy_to_clipboard` 601-625 [2]
- `on_set_external_editor` 627-636 [2]
- `on_clear_external_editor` 638-641 [2]
- `on_launch_datamine` 647-717 [2]
  - `_cancel` 680-683 [2]
  - `_ok` 685-691 [2]
- `on_select_datamine_exe` 719-733 [2]
- `on_open_datamine_folder` 735-739 [2]
- `on_open_backups_folder` 741-743 [2]
- `on_open_project_folder` 745-756 [2]
- `on_open_bepinex_folder` 758-760 [2]
- `on_open_program_folder` 762-764 [2]
- `on_open_xuat_text_folder` 766-795 [2]
- `on_open_redirected_resources_folder` 797-812 [2]
- `on_open_selected_search_folder` 814-819 [2]
- `on_open_paths_dialog` 821-1028 [2]
  - `make_row` 848-861 [2]
  - `_browse_bak` 864-869 [2]
  - `_open_bak_folder` 871-875 [2]
  - `_browse_project` 895-900 [2]
  - `_open_project_folder_ui` 902-907 [2]
  - `_browse_datamine` 923-930 [2]
  - `_browse_npp` 937-944 [2]
  - `_browse_editor` 951-958 [2]
  - `_safe_close` 982-985 [2]
  - `_save_and_close` 987-1022 [2]
- `on_register_unity3d_association` 1034-1129 [2]
