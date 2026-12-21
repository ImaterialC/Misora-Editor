# `tests/test_story_workflow_headless_contract.py` — 865L | 38.8 KB | `python_ast` (valid) | Base: `a71f197` | sha256-lf:243b38e1ff34
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `StoryWorkflowContract` [1-2]

## Context
- **Imports:** `__future__`, `argparse`, `codecs`, `hashlib`, `io`, `json`, `os`, `pathlib`, `stat`, `struct`, `subprocess`, `sys`, `tempfile`, `types`, `unittest`, `zipfile`, `core`
- **Classes:** `StoryWorkflowContract(unittest.TestCase)` L175-861 [1-2]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-497.py.txt`](01_L1-497.py.txt) | 1-497 | 21.1 | module: `_sha256_text`..`test_install_unchanged_gates_metadata_only_and_soft_flags` (11) |
| 2 | [`02_L498-865.py.txt`](02_L498-865.py.txt) | 498-865 | 17.7 | StoryWorkflowContract: `test_record_install_preserves_bom_crlf_lf_creates_section_and_deduplicates`..`test_cli_route_flag_mutual_exclusion` (9) |

## Symbols

### `module`
- `_sha256_text` 56-57 [1]
- `_write_workpack` 60-172 [1]

### `class StoryWorkflowContract` (175-861) [1-2]
- `setUp` 176-211 [1]
- `tearDown` 213-214 [1]
- `test_precedence_outside_manifest_leading_zeros_and_movies` 216-237 [1]
- `test_newest_numeric_manifest` 239-244 [1]
- `test_workpack_queued_ready_broken_and_no_override` 246-276 [1]
- `test_episode_header_sanitizes_box0_context` 278-296 [1]
- `test_send_exports_episode_intact_reuses_pack_and_rejects_broken_pack` 298-341 [1]
  - `fake_export` 304-313 [1]
- `test_overlapping_work_dir_rejected` 343-357 [1]
- `test_install_unchanged_gates_metadata_only_and_soft_flags` 359-496 [1]
  - `make_args` 379-384 [1]
- `test_record_install_preserves_bom_crlf_lf_creates_section_and_deduplicates` 498-522 [2]
- `test_global_and_manual_skip_rechecks_in_run_episodes` 524-543 [2]
- `test_cli_exit_codes_and_flag_precedence` 545-564 [2]
- `test_fresh_process_does_not_import_ui_or_unitypy` 566-575 [2]
- `test_committed_source_has_no_personal_paths` 577-587 [2]
- `test_prompt_zip_is_leak_free_and_zip_out_validated` 589-615 [2]
- `test_read_response_zip_rejects_unsafe_duplicate_extra_encrypted_and_oversized` 617-719 [2]
  - `make_zip` 620-624 [2]
- `test_web_bare_git_repo_lifecycle_and_guardrails` 721-840 [2]
  - `git` 722-747 [2]
- `test_cli_route_flag_mutual_exclusion` 842-861 [2]
