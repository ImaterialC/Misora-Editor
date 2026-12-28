# `tests/test_story_workflow_headless_contract.py` — 1907L | 106.7 KB | `python_ast` (valid) | Base: `4f6d128` | sha256-lf:b15a5641755f
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `StoryWorkflowLifecycleAndRoutesTests` [2-3], `StoryKyoukaContractTests` [3-4]

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `os`, `sqlite3`, `struct`, `subprocess`, `sys`, `tempfile`, `unittest`, `zipfile`, `contextlib`, `io`, `pathlib`, `types`, `core`; 1 deferred
- **Classes (8):**
  - `StoryFilesAndBundleSafetyTests(unittest.TestCase)` L135-200 [1]
  - `StoryPacketAndWorkerV4Tests(unittest.TestCase)` L203-439 [1]
  - `StoryWorkflowLifecycleAndRoutesTests(unittest.TestCase)` L442-1015 [2-3]
  - `StoryKyoukaContractTests(unittest.TestCase)` L1018-1372 [3-4]
  - `StoryReceiptDurabilityTests(unittest.TestCase)` L1375-1555 [4]
  - `StoryPacketHardeningTests(unittest.TestCase)` L1558-1601 [5]
  - `StoryPhase2WorkerProtocolTests(unittest.TestCase)` L1604-1788 [5]
  - `StoryPhase2WorkflowTests(unittest.TestCase)` L1791-1904 [5]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-441.py.txt`](01_L1-441.py.txt) | 1-441 | 21.6 | module: `_sha256`..`test_fresh_worker_import_has_no_tk_or_unitypy` (17) |
| 2 | [`02_L442-812.py.txt`](02_L442-812.py.txt) | 442-812 | 21.3 | StoryWorkflowLifecycleAndRoutesTests: `_setup_workspace`..`test_agent_zip_web_routes_offline_apply_drift_and_receipt_undo` (7) |
| 3 | [`03_L813-1153.py.txt`](03_L813-1153.py.txt) | 813-1153 | 20.1 | StoryWorkflowLifecycleAndRoutesTests: `test_web_partial_collect_installs_and_quarantines_wire_echo`..`test_kyouka_reports_strict_json_and_upgrade_gate` (9) |
| 4 | [`04_L1154-1557.py.txt`](04_L1154-1557.py.txt) | 1154-1557 | 22.5 | StoryKyoukaContractTests: `test_kyouka_inventory_requires_object_and_recovers_missing_truth_version`..`test_fsync_happens_before_publish_and_after_directory_entry_changes` (13) |
| 5 | [`05_L1558-1907.py.txt`](05_L1558-1907.py.txt) | 1558-1907 | 21.2 | module: `test_numeric_and_blank_meta_nameplates_warning_and_literal_wrap_roundtrip`..`test_retry_parser_launcher_option_and_wrap_override_font_order` (11) |

## Symbols

### `module`
- `_sha256` 40-41 [1]
- `_write_minimal_v4_glossary` 44-89 [1]
- `_make_doc` 92-96 [1]
- `_fake_loaded` 99-109 [1]
- `_run_ids` 112-113 [1]
- `_git` 116-132 [1]

### `class StoryFilesAndBundleSafetyTests` (135-200) [1]
- `test_relative_path_rejects_traversal_and_reserved_names` 136-140 [1]
- `test_reparse_guard_rejects_symlink_or_reparse_attribute` 142-151 [1]
- `test_atomic_publish_protects_existing_destination` 153-164 [1]
- `test_open_bundle_story_rejects_ambiguous_or_unreadable_text_assets` 166-200 [1]
  - cls `_Type` 167-169 [1]
    - `__init__` 168-169 [1]
  - cls `_Obj` 171-181 [1]
    - `__init__` 172-176 [1]
    - `read` 178-181 [1]
  - cls `_Env` 183-185 [1]
    - `__init__` 184-185 [1]

### `class StoryPacketAndWorkerV4Tests` (203-439) [1]
- `test_choices_cmd11_and_location_cmd100_extraction_and_legacy_cmd91_ignored` 204-228 [1]
- `test_dashboard_escapes_snapshot_and_rule22_imports` 230-249 [1]
- `test_dashboard_renders_complete_batched_queue_and_controls` 251-276 [1]
- `test_partition_and_dispatch_option_guards` 278-300 [1]
- `test_phase4_token_config_direct_reply_and_oversized_contract` 302-393 [1]
- `test_worker_json_bounds_duplicates_and_v4_mask_ruby_variable_checks` 395-431 [1]
- `test_fresh_worker_import_has_no_tk_or_unitypy` 433-439 [1]

### `class StoryWorkflowLifecycleAndRoutesTests` (442-1015) [2-3]
- `_setup_workspace` 443-475 [2]
- `_fake_opened_ctx` 477-484 [2]
  - `_cm` 478-483 [2]
- `_valid_reply` 486-493 [2]
- `_setup_typed_workspace` 495-532 [2]
- `test_lipsync_movie_cli_lifecycles_infer_family_and_preserve_data` 534-628 [2]
  - `_typed_open` 541-554 [2]
  - `_install` 556-572 [2]
- `test_apply_reconciles_pending_receipts_before_and_after_publish` 630-676 [2]
  - `fake_rebuild` 669-671 [2]
- `test_agent_zip_web_routes_offline_apply_drift_and_receipt_undo` 678-811 [2]
  - `_fake_install` 689-698 [2]
- `test_web_partial_collect_installs_and_quarantines_wire_echo` 813-877 [3]
  - `install` 835-843 [3]
  - `local_github_git` 848-851 [3]
- `test_hybrid_midrun_collect_preserves_in_progress_batch_and_completes` 879-965 [3]
  - `install` 901-910 [3]
  - `local_github_git` 915-918 [3]
- `test_cancel_and_clear_remove_returns_from_all_hybrid_batches` 967-995 [3]
- `test_zip_batch_size_creates_separate_archives` 997-1015 [3]

### `class StoryKyoukaContractTests` (1018-1372) [3-4]
- `_workspace` 1030-1041 [3]
- `_catalogue` 1043-1058 [3]
- `_runner` 1060-1105 [3]
  - `run` 1061-1104 [3]
- `_file_snapshot` 1107-1112 [3]
- `test_kyouka_reports_strict_json_and_upgrade_gate` 1114-1152 [3]
- `test_kyouka_inventory_requires_object_and_recovers_missing_truth_version` 1154-1172 [4]
- `test_kyouka_root_guard_interpreter_path_and_bundle_traversal` 1174-1203 [4]
- `test_kyouka_update_db_timeout_and_config_persistence` 1205-1245 [4]
- `test_sync_check_only_grouped_download_inventory_precedence_and_baselines` 1247-1330 [4]
- `test_local_bundle_missing_and_outdated_detection` 1332-1341 [4]
- `test_new_auto_download_requires_selector_then_uses_manifest_free_inventory` 1343-1372 [4]

### `class StoryReceiptDurabilityTests` (1375-1555) [4]
- `_journal` 1376-1382 [4]
- `_receipt` 1384-1390 [4]
- `test_pending_crash_reconciliation_on_apply_and_direct_undo_all_families` 1392-1426 [4]
- `test_interrupted_undo_and_cleared_blocked_receipts_recover_safely` 1428-1455 [4]
- `test_receipt_provenance_hash_leaf_reparse_and_legacy_compatibility` 1457-1493 [4]
  - `reject_destination` 1487-1490 [4]
- `test_publish_collision_blocks_equal_byte_adoption` 1495-1519 [4]
  - `fake_rebuild` 1505-1506 [4]
- `test_fsync_happens_before_publish_and_after_directory_entry_changes` 1521-1555 [4]

### `class StoryPacketHardeningTests` (1558-1601) [5]
- `test_numeric_and_blank_meta_nameplates_warning_and_literal_wrap_roundtrip` 1559-1601 [5]

### `class StoryPhase2WorkerProtocolTests` (1604-1788) [5]
- `_job` 1605-1627 [5]
- `test_block_reply_escaping_malformed_and_json_compatibility` 1629-1646 [5]
- `test_same_reply_normalizes_wire_format_and_preserves_version_type` 1648-1656 [5]
- `test_mixed_slot_isolation_holds_replay_and_healthy_episode_progress` 1658-1689 [5]
- `test_sparse_retry_context_hints_and_step_json_stdin_compatibility` 1691-1721 [5]
- `test_durable_isolation_ledger_open_stale_and_resolved` 1723-1744 [5]
- `test_wire_echo_guard_collapse_and_partial_host_audit` 1745-1773 [5]
- `test_job_agents_hygiene_tampering_and_rule22_fresh_process` 1775-1788 [5]

### `class StoryPhase2WorkflowTests` (1791-1904) [5]
- `test_mixed_install_quarantine_retry_and_resolution` 1792-1876 [5]
  - `fake_install` 1806-1815 [5]
- `test_retry_parser_launcher_option_and_wrap_override_font_order` 1878-1904 [5]
