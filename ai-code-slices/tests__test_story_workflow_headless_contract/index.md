# `tests/test_story_workflow_headless_contract.py` — 2359L | 131.1 KB | `python_ast` (valid) | Base: `6a8a7a1` | sha256-lf:5c87cb2f457c
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `StoryWorkflowLifecycleAndRoutesTests` [2-3]

## Context
- **Imports:** `__future__`, `hashlib`, `json`, `os`, `sqlite3`, `struct`, `subprocess`, `sys`, `tempfile`, `unittest`, `zipfile`, `contextlib`, `dataclasses`, `io`, `pathlib`, `types`, `core`; 2 deferred
- **Classes (10):**
  - `StoryFilesAndBundleSafetyTests(unittest.TestCase)` L138-203 [1]
  - `StoryPacketAndWorkerV4Tests(unittest.TestCase)` L206-444 [1]
  - `StoryWorkflowLifecycleAndRoutesTests(unittest.TestCase)` L447-1026 [2-3]
  - `StoryHoldRecoveryTests(unittest.TestCase)` L1049-1246 [3]
  - `StoryKyoukaContractTests(unittest.TestCase)` L1249-1603 [4]
  - `StoryReceiptDurabilityTests(unittest.TestCase)` L1606-1786 [5]
  - `StoryResetTests(unittest.TestCase)` L1789-1991 [5]
  - (+3 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-446.py.txt`](01_L1-446.py.txt) | 1-446 | 21.8 | module: `_sha256`..`test_fresh_worker_import_has_no_tk_or_unitypy` (17) |
| 2 | [`02_L447-889.py.txt`](02_L447-889.py.txt) | 447-889 | 25.8 | StoryWorkflowLifecycleAndRoutesTests: `_setup_workspace`..`test_web_partial_collect_installs_and_quarantines_wire_echo` (8) |
| 3 | [`03_L890-1248.py.txt`](03_L890-1248.py.txt) | 890-1248 | 20.4 | StoryWorkflowLifecycleAndRoutesTests: `test_hybrid_midrun_collect_preserves_in_progress_batch_and_completes`..`test_redownload_does_not_clobber_a_file_changed_during_download` (16) |
| 4 | [`04_L1249-1605.py.txt`](04_L1249-1605.py.txt) | 1249-1605 | 19.9 | StoryKyoukaContractTests: `_workspace`..`test_new_auto_download_requires_selector_then_uses_manifest_free_inventory` (11) |
| 5 | [`05_L1606-1993.py.txt`](05_L1606-1993.py.txt) | 1606-1993 | 21.0 | module: `_journal`..`test_symlink_or_windows_junction_and_stale_preview_rejected` (20) |
| 6 | [`06_L1994-2359.py.txt`](06_L1994-2359.py.txt) | 1994-2359 | 22.2 | module: `test_numeric_and_blank_meta_nameplates_warning_and_literal_wrap_roundtrip`..`test_retry_parser_launcher_option_and_wrap_override_font_order` (11) |

## Symbols

### `module`
- `_sha256` 43-44 [1]
- `_write_minimal_v4_glossary` 47-92 [1]
- `_make_doc` 95-99 [1]
- `_fake_loaded` 102-112 [1]
- `_run_ids` 115-116 [1]
- `_git` 119-135 [1]
- `_unity_bytes` 1029-1030 [3]
- `_unity_load` 1033-1046 [3]
  - `save` 1042-1043 [3]

### `class StoryFilesAndBundleSafetyTests` (138-203) [1]
- `test_relative_path_rejects_traversal_and_reserved_names` 139-143 [1]
- `test_reparse_guard_rejects_symlink_or_reparse_attribute` 145-154 [1]
- `test_atomic_publish_protects_existing_destination` 156-167 [1]
- `test_open_bundle_story_rejects_ambiguous_or_unreadable_text_assets` 169-203 [1]
  - cls `_Type` 170-172 [1]
    - `__init__` 171-172 [1]
  - cls `_Obj` 174-184 [1]
    - `__init__` 175-179 [1]
    - `read` 181-184 [1]
  - cls `_Env` 186-188 [1]
    - `__init__` 187-188 [1]

### `class StoryPacketAndWorkerV4Tests` (206-444) [1]
- `test_choices_cmd11_and_location_cmd100_extraction_and_legacy_cmd91_ignored` 207-233 [1]
- `test_dashboard_escapes_snapshot_and_rule22_imports` 235-254 [1]
- `test_dashboard_renders_complete_batched_queue_and_controls` 256-281 [1]
- `test_partition_and_dispatch_option_guards` 283-305 [1]
- `test_phase4_token_config_direct_reply_and_oversized_contract` 307-398 [1]
- `test_worker_json_bounds_duplicates_and_v4_mask_ruby_variable_checks` 400-436 [1]
- `test_fresh_worker_import_has_no_tk_or_unitypy` 438-444 [1]

### `class StoryWorkflowLifecycleAndRoutesTests` (447-1026) [2-3]
- `_setup_workspace` 448-480 [2]
- `_fake_opened_ctx` 482-490 [2]
  - `_cm` 483-489 [2]
- `_valid_reply` 492-499 [2]
- `_setup_typed_workspace` 501-538 [2]
- `test_lipsync_movie_cli_lifecycles_infer_family_and_preserve_data` 540-634 [2]
  - `_typed_open` 547-560 [2]
  - `_install` 562-578 [2]
- `test_apply_reconciles_pending_receipts_before_and_after_publish` 636-682 [2]
  - `fake_rebuild` 675-677 [2]
- `test_agent_zip_web_routes_offline_apply_drift_and_receipt_undo` 684-822 [2]
  - `_fake_install` 695-704 [2]
- `test_web_partial_collect_installs_and_quarantines_wire_echo` 824-888 [2]
  - `install` 846-854 [2]
  - `local_github_git` 859-862 [2]
- `test_hybrid_midrun_collect_preserves_in_progress_batch_and_completes` 890-976 [3]
  - `install` 912-921 [3]
  - `local_github_git` 926-929 [3]
- `test_cancel_and_clear_remove_returns_from_all_hybrid_batches` 978-1006 [3]
- `test_zip_batch_size_creates_separate_archives` 1008-1026 [3]

### `class StoryHoldRecoveryTests` (1049-1246) [3]
- `setUp` 1050-1063 [3]
- `_populate` 1065-1072 [3]
- `_cli` 1074-1077 [3]
- `test_exact_multi_asset_roundtrip_and_ambiguous_rejection` 1079-1096 [3]
- `test_verify_holds_rejects_suspects_and_invalidates_on_manifest_change` 1098-1126 [3]
- `_download` 1128-1142 [3]
  - `invoke` 1136-1141 [3]
- `test_redownload_replaces_only_held_file_and_retries_current_dispatch` 1144-1159 [3]
- `test_interactive_local_verification_preserves_packets_and_releases_repaired_hold` 1161-1188 [3]
- `test_redownload_requires_positive_integrity_matching_report_and_bytes` 1190-1210 [3]
- `test_unsafe_target_and_unheld_id_never_replaced` 1212-1226 [3]
- `test_redownload_does_not_clobber_a_file_changed_during_download` 1228-1246 [3]
  - `changed` 1238-1241 [3]

### `class StoryKyoukaContractTests` (1249-1603) [4]
- `_workspace` 1261-1272 [4]
- `_catalogue` 1274-1289 [4]
- `_runner` 1291-1336 [4]
  - `run` 1292-1335 [4]
- `_file_snapshot` 1338-1343 [4]
- `test_kyouka_reports_strict_json_and_upgrade_gate` 1345-1383 [4]
- `test_kyouka_inventory_requires_object_and_recovers_missing_truth_version` 1385-1403 [4]
- `test_kyouka_root_guard_interpreter_path_and_bundle_traversal` 1405-1434 [4]
- `test_kyouka_update_db_timeout_and_config_persistence` 1436-1476 [4]
- `test_sync_check_only_grouped_download_inventory_precedence_and_baselines` 1478-1561 [4]
- `test_local_bundle_missing_and_outdated_detection` 1563-1572 [4]
- `test_new_auto_download_requires_selector_then_uses_manifest_free_inventory` 1574-1603 [4]

### `class StoryReceiptDurabilityTests` (1606-1786) [5]
- `_journal` 1607-1613 [5]
- `_receipt` 1615-1621 [5]
- `test_pending_crash_reconciliation_on_apply_and_direct_undo_all_families` 1623-1657 [5]
- `test_interrupted_undo_and_cleared_blocked_receipts_recover_safely` 1659-1686 [5]
- `test_receipt_provenance_hash_leaf_reparse_and_legacy_compatibility` 1688-1724 [5]
  - `reject_destination` 1718-1721 [5]
- `test_publish_collision_blocks_equal_byte_adoption` 1726-1750 [5]
  - `fake_rebuild` 1736-1737 [5]
- `test_fsync_happens_before_publish_and_after_directory_entry_changes` 1752-1786 [5]

### `class StoryResetTests` (1789-1991) [5]
- `setUp` 1792-1808 [5]
- `tearDown` 1810-1813 [5]
- `_run` 1815-1821 [5]
- `_install` 1823-1830 [5]
- `_cli` 1832-1836 [5]
- `test_active_selection_retains_partial_receipts_and_closed_runs` 1838-1860 [5]
- `test_work_dry_run_consent_and_managed_cache_cleanup` 1862-1886 [5]
- `test_large_active_menu_expands_before_consent_and_respects_lock` 1888-1903 [5]
- `test_installed_uses_undo_for_each_family_and_removes_only_remaining_bundles` 1905-1921 [5]
- `test_edited_install_never_falls_through_to_unreceipted_cleanup` 1923-1934 [5]
- `test_reset_all_requires_exact_confirmation_and_uninstalls_first` 1936-1951 [5]
- `test_forbidden_roots_selectors_and_forged_global_receipt` 1953-1968 [5]
- `test_symlink_or_windows_junction_and_stale_preview_rejected` 1970-1991 [5]

### `class StoryPacketHardeningTests` (1994-2037) [6]
- `test_numeric_and_blank_meta_nameplates_warning_and_literal_wrap_roundtrip` 1995-2037 [6]

### `class StoryPhase2WorkerProtocolTests` (2040-2239) [6]
- `_job` 2041-2063 [6]
- `test_block_reply_escaping_malformed_and_json_compatibility` 2065-2082 [6]
- `test_same_reply_normalizes_wire_format_and_preserves_version_type` 2084-2092 [6]
- `test_mixed_slot_isolation_holds_replay_and_healthy_episode_progress` 2094-2135 [6]
- `test_sparse_retry_context_hints_and_step_json_stdin_compatibility` 2137-2167 [6]
- `test_durable_isolation_ledger_open_stale_and_resolved` 2169-2190 [6]
- `test_wire_echo_guard_collapse_and_partial_host_audit` 2191-2224 [6]
- `test_job_agents_hygiene_tampering_and_rule22_fresh_process` 2226-2239 [6]

### `class StoryPhase2WorkflowTests` (2242-2356) [6]
- `test_mixed_install_quarantine_retry_and_resolution` 2243-2328 [6]
  - `fake_install` 2257-2266 [6]
- `test_retry_parser_launcher_option_and_wrap_override_font_order` 2330-2356 [6]
