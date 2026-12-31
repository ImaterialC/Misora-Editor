# `tests/test_story_cli_resilience_and_ui.py` — 1521L | 75.7 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:d7982de42ae7
> Cite original lines (`orig_line = slice_start + local_line - 1`). Cross-slice: `StoryWorkerAndDashboardTests` [1-2]

## Context
- **Imports:** `__future__`, `hashlib`, `io`, `json`, `os`, `sqlite3`, `subprocess`, `sys`, `tempfile`, `time`, `unittest`, `contextlib`, `pathlib`, `core`; 15 deferred
- **Classes (6):**
  - `_FakeTTY(io.StringIO)` L164-174 [1]
  - `StoryProgressTests(unittest.TestCase)` L177-205 [1]
  - `StoryResilienceTests(unittest.TestCase)` L208-332 [1]
  - `GlossaryV4ExpansionAdaptationTests(unittest.TestCase)` L335-377 [1]
  - `StoryWorkerAndDashboardTests(unittest.TestCase)` L380-1072 [1-2]
  - `StoryRev4HardeningAndQCTests(unittest.TestCase)` L1075-1517 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-524.py.txt`](01_L1-524.py.txt) | 1-524 | 24.3 | module: `_make_doc`..`test_nested_hybrid_segments_worker_and_collected_convergence` (20) |
| 2 | [`02_L525-1074.py.txt`](02_L525-1074.py.txt) | 525-1074 | 27.4 | StoryWorkerAndDashboardTests: `test_github_mcp_prompt_and_direct_api_board`..`test_story_bundle_thread_safety_no_stdout_redirect_off_main_thread` (9) |
| 3 | [`03_L1075-1521.py.txt`](03_L1075-1521.py.txt) | 1075-1521 | 24.0 | StoryRev4HardeningAndQCTests: `test_managed_git_board_empty_and_populated_push`..`test_web_prompt_and_dashboard_agent_groups` (12) |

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

### `class StoryResilienceTests` (208-332) [1]
- `test_offline_drive_short_circuits_without_lstat` 209-219 [1]
- `test_stalling_disk_times_out_cleanly` 221-233 [1]
  - `slow_lstat` 222-224 [1]
- `test_master_db_health_and_truth_version` 235-249 [1]
- `test_win32_lock_fails_immediately_with_pid` 251-274 [1]
- `test_lipsync_preflight_rejects_garbage_and_zero_byte` 276-288 [1]
- `test_audit_parallel_timeout_does_not_deadlock` 290-316 [1]
  - `slow_first` 304-307 [1]
- `test_kyouka_streaming_popen_timeout_and_stdout_cap` 318-332 [1]

### `class GlossaryV4ExpansionAdaptationTests` (335-377) [1]
- `test_real_world_given_name_homonym_npc_and_zero_notes_leak` 336-364 [1]
- `test_snapshot_bundle_export_and_verify` 366-377 [1]

### `class StoryWorkerAndDashboardTests` (380-1072) [1-2]
- `test_session_delta_context_and_compact_wire` 381-438 [1]
- `test_main_menu_and_multi_dashboard` 440-461 [1]
- `test_nested_hybrid_segments_worker_and_collected_convergence` 463-523 [1]
- `test_github_mcp_prompt_and_direct_api_board` 525-575 [2]
  - `fake_request` 543-567 [2]
- `test_open_dashboard_windows_fallback_and_warning` 577-606 [2]
- `test_loopback_dashboard_server_security_and_live_health` 608-656 [2]
- `test_main_menu_d_shortcut_shown_when_active_runs_exist` 658-691 [2]
- `test_auto_insert_box_config_cli_flags_and_gui_sync` 693-818 [2]
- `test_story_parallel_map_and_workers_config` 820-880 [2]
  - `_work` 838-840 [2]
  - `_slow_even` 850-853 [2]
- `test_character_persona_profile_and_per_episode_refresh` 882-977 [2]
- `test_pipelined_sync_cdn_chunks_and_background_parse` 979-1049 [2]
  - `fake_sync` 1016-1033 [2]
- `test_story_bundle_thread_safety_no_stdout_redirect_off_main_thread` 1051-1072 [2]
  - cls `_FakeUnity` 1056-1060 [2]
    - `load` 1057-1060 [2]
  - `_run` 1062-1067 [2]

### `class StoryRev4HardeningAndQCTests` (1075-1517) [3]
- `test_managed_git_board_empty_and_populated_push` 1076-1118 [3]
- `test_github_api_inline_trees_zero_blobs_for_utf8` 1120-1148 [3]
  - `fake_request` 1126-1139 [3]
- `test_whole_episode_partition_invariant` 1150-1158 [3]
- `test_story_qc_zero_false_positive_and_hard_rejects` 1160-1204 [3]
  - `_make_addr` 1163-1168 [3]
- `test_worker_tail_absorption_and_third_person_spk_pin` 1206-1247 [3]
- `test_dashboard_preserves_ui_state_and_unpublished_label` 1249-1258 [3]
- `test_worker_box_boundary_and_box_atomic_self_heal` 1260-1347 [3]
- `test_worker_inline_self_heal_handles_seven_bracket_errors` 1349-1380 [3]
- `test_worker_agent_groups_and_hygiene` 1382-1409 [3]
- `test_partition_web_max_slots_and_agent_tail_merge` 1411-1429 [3]
- `test_story_qc_choice_and_speaker_shift_zero_fp` 1431-1484 [3]
- `test_web_prompt_and_dashboard_agent_groups` 1486-1517 [3]
