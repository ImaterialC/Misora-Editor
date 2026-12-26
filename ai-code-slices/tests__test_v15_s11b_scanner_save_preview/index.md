# `tests/test_v15_s11b_scanner_save_preview.py` — 650L | 31.5 KB | `python_ast` (valid) | Base: `13038ba` | sha256-lf:8aa20efe3dda
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestV15S11bScannerSavePreview` [1-2]

## Context
- **Imports:** `__future__`, `shutil`, `subprocess`, `sys`, `tempfile`, `tkinter`, `unittest`, `pathlib`, `misora`, `core`
- **Classes (2):**
  - `S11bTestBase(unittest.TestCase)` L54-99 [1]
  - `TestV15S11bScannerSavePreview(S11bTestBase)` L102-646 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-295.py.txt`](01_L1-295.py.txt) | 1-295 | 13.7 | module: `setUp`..`test_probe_1_xuat_strict_en_text_roots_exclusions_and_canonical_metrics` (4) |
| 2 | [`02_L296-650.py.txt`](02_L296-650.py.txt) | 296-650 | 17.8 | TestV15S11bScannerSavePreview: `test_probe_2_ctrl_s_saves_project_and_bundle_patch_has_dedicated_shortcut`..`test_guard_3_project_diff_dialog_theme_fallback_no_keyerror` (5) |

## Symbols

### `class S11bTestBase` (54-99) [1]
- `setUp` 55-73 [1]
- `tearDown` 75-92 [1]
- `_open_story` 94-99 [1]

### `class TestV15S11bScannerSavePreview` (102-646) [1-2]
- `test_probe_1_xuat_strict_en_text_roots_exclusions_and_canonical_metrics` 108-291 [1]
- `test_probe_2_ctrl_s_saves_project_and_bundle_patch_has_dedicated_shortcut` 296-523 [2]
  - `_capture_ctx_labels` 399-417 [2]
    - cls `SpyMenu` 403-410 [2]
      - `add_command` 404-407 [2]
      - `tk_popup` 409-410 [2]
- `test_probe_3_dialogue_preview_has_zero_red_blocks_while_editor_keeps_markers` 528-562 [2]
- `test_guard_1_core_xuat_index_free_of_tkinter_and_misora_imports` 567-580 [2]
- `test_guard_2_dialogue_preview_readonly_non_save_and_box0_exemption_intact` 582-605 [2]
- `test_guard_3_project_diff_dialog_theme_fallback_no_keyerror` 607-646 [2]
