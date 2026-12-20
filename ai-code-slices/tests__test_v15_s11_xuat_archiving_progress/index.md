# `tests/test_v15_s11_xuat_archiving_progress.py` — 680L | 33.0 KB | `python_ast` (valid) | Base: `c8ca691` | sha256-lf:817bf4c79635
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestV15S11XuatArchivingProgress` [1-2]

## Context
- **Imports:** `__future__`, `shutil`, `subprocess`, `sys`, `tempfile`, `threading`, `time`, `tkinter`, `unittest`, `pathlib`, `misora`, `core`; 1 deferred
- **Classes (2):**
  - `S11TestBase(unittest.TestCase)` L64-123 [1]
  - `TestV15S11XuatArchivingProgress(S11TestBase)` L126-676 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-359.py.txt`](01_L1-359.py.txt) | 1-359 | 16.4 | module: `_collect_descendants`..`test_probe_3_global_speaker_dictionary_completely_excluded_from_archiving` (9) |
| 2 | [`02_L360-680.py.txt`](02_L360-680.py.txt) | 360-680 | 16.6 | TestV15S11XuatArchivingProgress: `test_probe_4_import_1line_metadata_unique_actors_no_box0_and_pixel_54d_width`..`test_guard_2_core_xuat_modules_remain_free_of_tkinter_and_misora_imports` (4) |

## Symbols

### `module`
- `_collect_descendants` 56-61 [1]

### `class S11TestBase` (64-123) [1]
- `setUp` 65-84 [1]
- `tearDown` 86-99 [1]
- `_make_xuat_tree` 101-105 [1]
- `_open_story` 107-111 [1]
- `_wait_until` 113-123 [1]

### `class TestV15S11XuatArchivingProgress` (126-676) [1-2]
- `test_probe_1_async_archiving_worker_batched_treeview_and_stale_rejection` 129-220 [1]
  - `spy_classify` 154-156 [1]
  - `slow_classify` 199-203 [1]
- `test_probe_2_pre_import_archive_checkbox_default_on_and_unchecked_import_only` 222-286 [1]
- `test_probe_3_global_speaker_dictionary_completely_excluded_from_archiving` 288-358 [1]
- `test_probe_4_import_1line_metadata_unique_actors_no_box0_and_pixel_54d_width` 360-561 [2]
- `test_probe_5_unified_progress_controller_concurrent_isolation_and_reload_xuat_async` 563-632 [2]
  - `flood_worker` 587-590 [2]
  - `on_idx_prog` 610-613 [2]
  - `spy_build` 623-625 [2]
- `test_guard_1_s07_sha256_stale_guard_and_mandatory_archive_first_intact` 638-662 [2]
- `test_guard_2_core_xuat_modules_remain_free_of_tkinter_and_misora_imports` 664-676 [2]
