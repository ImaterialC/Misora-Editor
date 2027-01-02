# `tests/test_stab_w1_11_bundle_external_fingerprint.py` — 1014L | 48.0 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:05f69200928b
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestStabW111BundleExternalFingerprint` [1-2]

## Context
- **Imports:** `hashlib`, `os`, `shutil`, `tempfile`, `unittest`, `pathlib`, `types`, `misora`, `core`; 2 deferred
- **Classes (5):**
  - `_DummyVar` L39-47 [1]
  - `_DummyLabel` L50-62 [1]
  - `_DummyText` L65-76 [1]
  - `_DummyLogger` L79-95 [1]
  - `TestStabW111BundleExternalFingerprint(unittest.TestCase)` L142-1010 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-508.py.txt`](01_L1-508.py.txt) | 1-508 | 21.9 | module: `__init__`..`test_03_layer1_preflight_fast_path_mtime_nonconflict_and_cache_hit` (29) |
| 2 | [`02_L509-1014.py.txt`](02_L509-1014.py.txt) | 509-1014 | 26.2 | TestStabW111BundleExternalFingerprint: `test_04_ui_conflict_resolution_matrix_active_and_inactive`..`test_09_w4_bulk_bundle_replay_refusal_and_diverged_reload_parity` (6) |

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

### `class TestStabW111BundleExternalFingerprint` (142-1010) [1-2]
- `setUp` 145-147 [1]
- `tearDown` 149-150 [1]
- `test_both_writers_recheck_content_on_sharing_retry` 152-196 [1]
  - `external_write` 181-183 [1]
- `test_staged_target_cannot_fall_back_to_matching_name` 198-211 [1]
  - `reopen` 203-206 [1]
- `test_partial_or_failed_copy_never_publishes_backup` 213-226 [1]
- `test_backup_collision_preserves_both_complete_copies` 228-241 [1]
- `test_late_creation_vetoes_replace` 243-251 [1]
- `_make_app` 253-327 [1]
- `test_01_fingerprint_compute_and_zero_toctou_load` 329-382 [1]
- `test_02_layer2_save_bundle_story_expected_sha256` 384-440 [1]
- `test_03_layer1_preflight_fast_path_mtime_nonconflict_and_cache_hit` 442-507 [1]
  - `_track_fp` 471-473 [1]
  - `_track_save` 475-477 [1]
- `test_04_ui_conflict_resolution_matrix_active_and_inactive` 509-639 [2]
  - `_fake_write` 596-598 [2]
- `test_05_layer2_toctou_catch_single_retry_no_dup_bak_no_showerror` 641-708 [2]
  - `_race_then_succeed` 692-697 [2]
- `test_06_dec21_precedence_over_dec18_and_non_sticky_bypass` 710-771 [2]
  - `_write_ok` 761-763 [2]
- `test_07_all_six_refresh_paths_update_fingerprint` 773-869 [2]
  - `_write_v2` 793-795 [2]
  - `_write_v3` 806-808 [2]
  - `_write_v5` 841-843 [2]
- `test_08_multi_doc_exit_reentrancy_and_close_file_conflict_safety` 871-955 [2]
  - `_save_a` 910-912 [2]
  - `_prompt_with_reentrancy` 918-924 [2]
- `test_09_w4_bulk_bundle_replay_refusal_and_diverged_reload_parity` 957-1010 [2]
