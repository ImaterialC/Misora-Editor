# `tests/test_story_cli_resilience_and_ui.py` — 1617L | 81.3 KB | `python_ast` (valid) | Base: `82d936f` | sha256-lf:1264bacb7ddc
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `StoryWorkerAndDashboardTests` [2-3], `StoryRev4HardeningAndQCTests` [3-4]

## Context
- **Imports:** `__future__`, `hashlib`, `io`, `json`, `os`, `sqlite3`, `subprocess`, `sys`, `tempfile`, `time`, `unittest`, `contextlib`, `pathlib`, `core`; 17 deferred
- **Classes (6):**
  - `_FakeTTY(io.StringIO)` L164-174 [1]
  - `StoryProgressTests(unittest.TestCase)` L177-205 [1]
  - `StoryResilienceTests(unittest.TestCase)` L208-345 [1]
  - `GlossaryV4ExpansionAdaptationTests(unittest.TestCase)` L348-390 [1]
  - `StoryWorkerAndDashboardTests(unittest.TestCase)` L393-1085 [2-3]
  - `StoryRev4HardeningAndQCTests(unittest.TestCase)` L1088-1613 [3-4]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-392.py.txt`](01_L1-392.py.txt) | 1-392 | 17.1 | module: `_make_doc`..`test_snapshot_bundle_export_and_verify` (17) |
| 2 | [`02_L393-832.py.txt`](02_L393-832.py.txt) | 393-832 | 22.5 | StoryWorkerAndDashboardTests: `test_session_delta_context_and_compact_wire`..`test_auto_insert_box_config_cli_flags_and_gui_sync` (8) |
| 3 | [`03_L833-1277.py.txt`](03_L833-1277.py.txt) | 833-1277 | 22.7 | StoryWorkerAndDashboardTests: `test_story_parallel_map_and_workers_config`..`test_worker_tail_absorption_and_third_person_spk_pin` (9) |
| 4 | [`04_L1278-1617.py.txt`](04_L1278-1617.py.txt) | 1278-1617 | 18.9 | StoryRev4HardeningAndQCTests: `test_dashboard_preserves_ui_state_and_unpublished_label`..`test_web_prompt_and_dashboard_agent_groups` (10) |

## Symbols

### `module`
- `_make_doc` 43-50 [1]
- `_fake_loaded` 53-64 [1]
- `_write_expanded_v4_glossary` 67-161 [1]

### `class _FakeTTY` (164-174) [1]
- `__init__` 165-167 [1]
- prop `encoding` 169-171 [1]
- `isatty` 173-174 [1]

### `class StoryProgressTests` (177-205) [1]
- `test_progress_bar_tty_ascii_fallback_and_non_tty_silence` 178-197 [1]
- `test_spinner_clears_line_on_interrupt` 199-205 [1]

### `class StoryResilienceTests` (208-345) [1]
- `test_offline_drive_short_circuits_without_lstat` 209-219 [1]
- `test_stalling_disk_times_out_cleanly` 221-233 [1]
  - `slow_lstat` 222-224 [1]
- `test_master_db_health_and_truth_version` 235-249 [1]
- `test_win32_lock_fails_immediately_with_pid` 251-274 [1]
- `test_lipsync_preflight_rejects_garbage_and_zero_byte` 276-288 [1]
- `test_audit_parallel_timeout_does_not_deadlock` 290-329 [1]
  - `slow_first` 312-315 [1]
- `test_kyouka_streaming_popen_timeout_and_stdout_cap` 331-345 [1]

### `class GlossaryV4ExpansionAdaptationTests` (348-390) [1]
- `test_real_world_given_name_homonym_npc_and_zero_notes_leak` 349-377 [1]
- `test_snapshot_bundle_export_and_verify` 379-390 [1]

### `class StoryWorkerAndDashboardTests` (393-1085) [2-3]
- `test_session_delta_context_and_compact_wire` 394-451 [2]
- `test_main_menu_and_multi_dashboard` 453-474 [2]
- `test_nested_hybrid_segments_worker_and_collected_convergence` 476-536 [2]
- `test_github_mcp_prompt_and_direct_api_board` 538-588 [2]
  - `fake_request` 556-580 [2]
- `test_open_dashboard_windows_fallback_and_warning` 590-619 [2]
- `test_loopback_dashboard_server_security_and_live_health` 621-669 [2]
- `test_main_menu_d_shortcut_shown_when_active_runs_exist` 671-704 [2]
- `test_auto_insert_box_config_cli_flags_and_gui_sync` 706-831 [2]
- `test_story_parallel_map_and_workers_config` 833-893 [3]
  - `_work` 851-853 [3]
  - `_slow_even` 863-866 [3]
- `test_character_persona_profile_and_per_episode_refresh` 895-990 [3]
- `test_pipelined_sync_cdn_chunks_and_background_parse` 992-1062 [3]
  - `fake_sync` 1029-1046 [3]
- `test_story_bundle_thread_safety_no_stdout_redirect_off_main_thread` 1064-1085 [3]
  - cls `_FakeUnity` 1069-1073 [3]
    - `load` 1070-1073 [3]
  - `_run` 1075-1080 [3]

### `class StoryRev4HardeningAndQCTests` (1088-1613) [3-4]
- `test_managed_git_board_empty_and_populated_push` 1089-1131 [3]
- `test_github_api_inline_trees_zero_blobs_for_utf8` 1133-1161 [3]
  - `fake_request` 1139-1152 [3]
- `test_whole_episode_partition_invariant` 1163-1171 [3]
- `test_story_qc_zero_false_positive_and_hard_rejects` 1173-1233 [3]
  - `_make_addr` 1176-1181 [3]
- `test_worker_tail_absorption_and_third_person_spk_pin` 1235-1276 [3]
- `test_dashboard_preserves_ui_state_and_unpublished_label` 1278-1293 [4]
- `test_worker_fix_events_wire_echo_and_corrupt_seen` 1295-1309 [4]
- `test_pre_cancel_and_output_folder_guards` 1311-1322 [4]
- `test_dry_run_distinguishes_equal_and_conflicting_returns` 1324-1340 [4]
- `test_worker_box_boundary_and_box_atomic_self_heal` 1342-1443 [4]
- `test_worker_inline_self_heal_handles_seven_bracket_errors` 1445-1476 [4]
- `test_worker_agent_groups_and_hygiene` 1478-1505 [4]
- `test_partition_web_max_slots_and_agent_tail_merge` 1507-1525 [4]
- `test_story_qc_choice_and_speaker_shift_zero_fp` 1527-1580 [4]
- `test_web_prompt_and_dashboard_agent_groups` 1582-1613 [4]
