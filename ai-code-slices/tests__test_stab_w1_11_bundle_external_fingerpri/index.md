# `tests/test_stab_w1_11_bundle_external_fingerprint.py` — 856L | 40.0 KB | `python_ast` (valid) | Base: `6305ac0` | sha256-lf:22ef2c506b2a
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestStabW111BundleExternalFingerprint` [1-2]

## Context
- **Imports:** `hashlib`, `os`, `shutil`, `tempfile`, `unittest`, `pathlib`, `types`, `misora`, `core`
- **Classes (5):**
  - `_DummyVar` L39-47 [1]
  - `_DummyLabel` L50-62 [1]
  - `_DummyText` L65-76 [1]
  - `_DummyLogger` L79-95 [1]
  - `TestStabW111BundleExternalFingerprint(unittest.TestCase)` L142-852 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-405.py.txt`](01_L1-405.py.txt) | 1-405 | 16.8 | module: `__init__`..`test_03_layer1_preflight_fast_path_mtime_nonconflict_and_cache_hit` (24) |
| 2 | [`02_L406-856.py.txt`](02_L406-856.py.txt) | 406-856 | 23.2 | TestStabW111BundleExternalFingerprint: `test_04_ui_conflict_resolution_matrix_active_and_inactive`..`test_08_multi_doc_exit_reentrancy_and_close_file_conflict_safety` (5) |

## Symbols

### `module`
- `_make_doc` 98-99 [1]
- `_make_fake_unity_bundle_factory` 102-139 [1]
  - cls `_FakeTextData` 106-113 [1]
    - `__init__` 107-109 [1]
    - `save` 111-113 [1]
  - cls `_FakeEnvFile` 126-128 [1]
    - `save` 127-128 [1]
  - cls `_FakeEnv` 130-137 [1]
    - `__init__` 131-137 [1]

### `class _DummyVar` (39-47) [1]
- `__init__` 40-41 [1]
- `get` 43-44 [1]
- `set` 46-47 [1]

### `class _DummyLabel` (50-62) [1]
- `__init__` 51-52 [1]
- `winfo_exists` 54-55 [1]
- `cget` 57-58 [1]
- `config` 60-62 [1]

### `class _DummyText` (65-76) [1]
- `__init__` 66-67 [1]
- `winfo_exists` 69-70 [1]
- `get` 72-73 [1]
- `index` 75-76 [1]

### `class _DummyLogger` (79-95) [1]
- `__init__` 80-83 [1]
- `info` 85-86 [1]
- `warning` 88-89 [1]
- `error` 91-92 [1]
- `exception` 94-95 [1]

### `class TestStabW111BundleExternalFingerprint` (142-852) [1-2]
- `setUp` 145-147 [1]
- `tearDown` 149-150 [1]
- `_make_app` 152-224 [1]
- `test_01_fingerprint_compute_and_zero_toctou_load` 226-279 [1]
- `test_02_layer2_save_bundle_story_expected_sha256` 281-337 [1]
- `test_03_layer1_preflight_fast_path_mtime_nonconflict_and_cache_hit` 339-404 [1]
  - `_track_fp` 368-370 [1]
  - `_track_save` 372-374 [1]
- `test_04_ui_conflict_resolution_matrix_active_and_inactive` 406-536 [2]
  - `_fake_write` 493-495 [2]
- `test_05_layer2_toctou_catch_single_retry_no_dup_bak_no_showerror` 538-605 [2]
  - `_race_then_succeed` 589-594 [2]
- `test_06_dec21_precedence_over_dec18_and_non_sticky_bypass` 607-668 [2]
  - `_write_ok` 658-660 [2]
- `test_07_all_six_refresh_paths_update_fingerprint` 670-766 [2]
  - `_write_v2` 690-692 [2]
  - `_write_v3` 703-705 [2]
  - `_write_v5` 738-740 [2]
- `test_08_multi_doc_exit_reentrancy_and_close_file_conflict_safety` 768-852 [2]
  - `_save_a` 807-809 [2]
  - `_prompt_with_reentrancy` 815-821 [2]
