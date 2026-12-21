# `tests/test_v15_s11b_scanner_save_preview.py` — 622L | 30.1 KB | `python_ast` (valid) | Base: `c33e5b4` | sha256-lf:80d8b1c05f1f
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestV15S11bScannerSavePreview` [1-2]

## Context
- **Imports:** `__future__`, `shutil`, `subprocess`, `sys`, `tempfile`, `tkinter`, `unittest`, `pathlib`, `misora`, `core`
- **Classes (2):**
  - `S11bTestBase(unittest.TestCase)` L54-99 [1]
  - `TestV15S11bScannerSavePreview(S11bTestBase)` L102-618 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-295.py.txt`](01_L1-295.py.txt) | 1-295 | 13.7 | module: `setUp`..`test_probe_1_xuat_strict_en_text_roots_exclusions_and_canonical_metrics` (4) |
| 2 | [`02_L296-622.py.txt`](02_L296-622.py.txt) | 296-622 | 16.5 | TestV15S11bScannerSavePreview: `test_probe_2_ctrl_s_saves_project_and_bundle_patch_has_dedicated_shortcut`..`test_guard_3_project_diff_dialog_theme_fallback_no_keyerror` (5) |

## Symbols

### `class S11bTestBase` (54-99) [1]
- `setUp` 55-73 [1]
- `tearDown` 75-92 [1]
- `_open_story` 94-99 [1]

### `class TestV15S11bScannerSavePreview` (102-618) [1-2]
- `test_probe_1_xuat_strict_en_text_roots_exclusions_and_canonical_metrics` 108-291 [1]
- `test_probe_2_ctrl_s_saves_project_and_bundle_patch_has_dedicated_shortcut` 296-496 [2]
  - `_capture_ctx_labels` 374-392 [2]
    - cls `SpyMenu` 378-385 [2]
      - `add_command` 379-382 [2]
      - `tk_popup` 384-385 [2]
- `test_probe_3_dialogue_preview_has_zero_red_blocks_while_editor_keeps_markers` 501-535 [2]
- `test_guard_1_core_xuat_index_free_of_tkinter_and_misora_imports` 540-552 [2]
- `test_guard_2_dialogue_preview_readonly_non_save_and_box0_exemption_intact` 554-577 [2]
- `test_guard_3_project_diff_dialog_theme_fallback_no_keyerror` 579-618 [2]
