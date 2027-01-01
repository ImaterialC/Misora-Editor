# `ui/mixins/shell_integration.py` — 1139L | 53.7 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:f75abfc7a674
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `ShellIntegrationMixin` [1-2]

## Context
- **Imports:** `__future__`, `ctypes`, `os`, `shutil`, `subprocess`, `sys`, `pathlib`, `tkinter`, `typing`, `winreg`, `core`, `ui`; 2 deferred
- **Classes:** `ShellIntegrationMixin` L30-1139 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-565.py.txt`](01_L1-565.py.txt) | 1-565 | 26.6 | ShellIntegrationMixin: `_init_drag_and_drop`..`_open_containing_folder` (10) |
| 2 | [`02_L566-1139.py.txt`](02_L566-1139.py.txt) | 566-1139 | 27.1 | ShellIntegrationMixin: `_launch_editor_on_file`..`on_register_unity3d_association` (17) |

## Symbols

### `class ShellIntegrationMixin` (30-1139) [1-2]
- `_init_drag_and_drop` 37-164 [1]
  - `_make_wndproc` 118-153 [1]
    - `_wndproc` 119-151 [1]
- `_cleanup_drag_and_drop` 166-187 [1]
- `_check_batch_safety` 189-228 [1]
- `_on_dnd_settings_dialog` 230-320 [1]
  - `_safe_close` 291-293 [1]
  - `_save` 295-315 [1]
- `_handle_dropped_paths` 322-444 [1]
- `_on_open_debug_log_file` 450-461 [1]
- `_on_results_right_click` 467-483 [1]
- `_on_opened_files_right_click` 485-492 [1]
- `_show_file_context_menu` 494-554 [1]
- `_open_containing_folder` 556-564 [1]
- `_launch_editor_on_file` 566-592 [2]
- `_choose_app_and_open` 594-598 [2]
- `_copy_to_clipboard` 600-624 [2]
- `on_set_external_editor` 626-635 [2]
- `on_clear_external_editor` 637-640 [2]
- `on_launch_datamine` 646-719 [2]
  - `_cancel` 679-682 [2]
  - `_ok` 684-690 [2]
- `on_select_datamine_exe` 721-735 [2]
- `on_open_datamine_folder` 737-741 [2]
- `on_open_backups_folder` 743-745 [2]
- `on_open_project_folder` 747-758 [2]
- `on_open_bepinex_folder` 760-762 [2]
- `on_open_program_folder` 764-766 [2]
- `on_open_xuat_text_folder` 768-797 [2]
- `on_open_redirected_resources_folder` 799-814 [2]
- `on_open_selected_search_folder` 816-821 [2]
- `on_open_paths_dialog` 823-1038 [2]
  - `make_row` 852-865 [2]
  - `_browse_bak` 868-873 [2]
  - `_open_bak_folder` 875-879 [2]
  - `_browse_project` 899-904 [2]
  - `_open_project_folder_ui` 906-911 [2]
  - `_browse_datamine` 927-934 [2]
  - `_browse_npp` 941-948 [2]
  - `_browse_editor` 955-962 [2]
  - `_safe_close` 986-991 [2]
  - `_save_and_close` 993-1032 [2]
- `on_register_unity3d_association` 1044-1139 [2]
