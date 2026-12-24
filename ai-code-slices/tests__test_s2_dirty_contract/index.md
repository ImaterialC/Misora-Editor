# `tests/test_s2_dirty_contract.py` — 801L | 34.4 KB | `python_ast` (valid) | Base: `62dec78` | sha256-lf:1e64f7c631fa
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `TestS2DirtyContract` [1-2]

## Context
- **Imports:** `hashlib`, `importlib`, `shutil`, `sys`, `tempfile`, `threading`, `time`, `unittest`, `pathlib`, `core`
- **Classes:** `TestS2DirtyContract(unittest.TestCase)` L42-797 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-402.py.txt`](01_L1-402.py.txt) | 1-402 | 17.5 | module: `_has_bundle`..`test_07_on_save_xuat_failure_keeps_true_retains_modified_boxes` (13) |
| 2 | [`02_L403-801.py.txt`](02_L403-801.py.txt) | 403-801 | 16.8 | TestS2DirtyContract: `test_08_cache_hit_title_dock_parity`..`test_12_plain_text_cache_content_and_fingerprint_sync` (5) |

## Symbols

### `module`
- `_has_bundle` 38-39 [1]

### `class TestS2DirtyContract` (42-797) [1-2]
- `setUp` 45-65 [1]
- `tearDown` 67-78 [1]
- `_make_txt` 80-83 [1]
- `_open_txt` 85-88 [1]
- `_make_story_doc` 90-95 [1]
- `test_01_cross_file_false_clean_clobber` 100-150 [1]
- `test_02_true_noop_keyrelease_prevention` 155-229 [1]
  - `spy_refresh` 178-180 [1]
  - `spy_dirty_state` 182-184 [1]
- `test_03_on_save_returns_true_and_scopes_clean` 234-268 [1]
- `test_04_on_save_returns_false_on_primary_write_failure` 273-291 [1]
- `test_05_on_save_returns_false_on_bundle_save_failure` 296-316 [1]
- `test_06_on_save_returns_false_on_presave_failure_and_no_doc` 321-345 [1]
- `test_07_on_save_xuat_failure_keeps_true_retains_modified_boxes` 350-398 [1]
- `test_08_cache_hit_title_dock_parity` 403-440 [2]
- `test_09_representative_mutation_paths_mark_per_doc_dirty` 445-557 [2]
  - `_reset` 452-457 [2]
  - `_assert_dirty` 459-464 [2]
  - `fake_translate_async` 520-522 [2]
- `test_10_per_document_undo_to_saved_state_checkpoint_isolation` 562-637 [2]
  - `spy_refresh` 604-606 [2]
- `test_11_guard_single_document_lifecycle_and_reload_isolation` 642-711 [2]
- `test_12_plain_text_cache_content_and_fingerprint_sync` 716-797 [2]
