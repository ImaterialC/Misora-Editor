# `tests/test_glossary_v3_headless_contract.py` — 1711L | 116.5 KB | `python_ast` (valid) | Base: `bd9856d` | sha256-lf:54390ce8e879
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `ast`, `copy`, `hashlib`, `json`, `os`, `re`, `subprocess`, `sys`, `tempfile`, `unittest`, `pathlib`, `types`, `misora`, `core`, `ui`
- **Classes (18):**
  - `_DummyVar` L620-628 [4]
  - `_DummyWidget` L631-645 [4]
  - `Test01ConfigurationTotalityAndDormantBehavior(unittest.TestCase)` L757-809 [5]
  - `Test02IndependentPackageImport(unittest.TestCase)` L812-857 [5]
  - `Test03BoundedExternalInputAndStrictJson(unittest.TestCase)` L860-941 [5]
  - `Test04SemanticReferencesAndReplacementGraphs(unittest.TestCase)` L944-986 [5]
  - `Test05FixedDeclarationsAndExternalRegexRejection(unittest.TestCase)` L989-1006 [5]
  - (+11 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-96.py.txt`](01_L1-96.py.txt) | 1-96 | 16.7 | module |
| 2 | [`02_L97-142.py.txt`](02_L97-142.py.txt) | 97-142 | 16.0 | module |
| 3 | [`03_L143-212.py.txt`](03_L143-212.py.txt) | 143-212 | 16.1 | module: `_read_repo_text` |
| 4 | [`04_L213-731.py.txt`](04_L213-731.py.txt) | 213-731 | 20.1 | module: `_clone_fixture`..`_make_headless_host` (12) |
| 5 | [`05_L732-1212.py.txt`](05_L732-1212.py.txt) | 732-1212 | 22.2 | module: `_mark_dirty`..`test_explicit_sparse_round_trip_and_micro_prompt_budget` (18) |
| 6 | [`06_L1213-1711.py.txt`](06_L1213-1711.py.txt) | 1213-1711 | 25.3 | module: `test_clipboard_false_none_and_post_clipboard_drift_preserve_prior_session`..`test_config_cancel_save_fail_lifecycle_and_governance_locks` (7) |

## Symbols

### `module`
- `_read_repo_text` 209-210 [3]
- `_clone_fixture` 213-235 [4]
- `_ledger_dicts` 238-252 [4]
- `evaluate_pinned_conformance` 255-617 [4]
- `_make_headless_host` 648-729 [4]
- `_mark_dirty` 732-737 [5]
- `_sample_story_doc` 740-748 [5]
- `_write_synthetic_glossary` 751-754 [5]

### `class _DummyVar` (620-628) [4]
- `__init__` 621-622 [4]
- `get` 624-625 [4]
- `set` 627-628 [4]

### `class _DummyWidget` (631-645) [4]
- `__init__` 632-633 [4]
- `winfo_exists` 635-636 [4]
- `get` 638-639 [4]
- `config` 641-642 [4]
- `cget` 644-645 [4]

### `class Test01ConfigurationTotalityAndDormantBehavior` (757-809) [5]
- `test_from_dict_totality_and_type_strictness` 758-781 [5]
- `test_dormant_host_performs_zero_glossary_io_and_allows_ordinary_save` 783-809 [5]

### `class Test02IndependentPackageImport` (812-857) [5]
- `test_isolated_subprocess_import_has_no_misora_tk_or_core_dependency` 813-836 [5]
- `test_no_module_scope_misora_imports_in_plugin_or_ui` 838-857 [5]

### `class Test03BoundedExternalInputAndStrictJson` (860-941) [5]
- `test_strict_json_rejects_bom_dup_keys_nonfinite_depth_nodes_and_size` 861-884 [5]
- `test_path_validation_rejects_unc_device_ads_relative_traversal_dir_and_reparse` 886-918 [5]
  - `_fake_lstat` 910-914 [5]
- `test_mid_read_modification_and_sha256_cache_reuse` 920-941 [5]

### `class Test04SemanticReferencesAndReplacementGraphs` (944-986) [5]
- `test_replacement_graphs_deprecations_and_display_conflicts` 945-986 [5]

### `class Test05FixedDeclarationsAndExternalRegexRejection` (989-1006) [5]
- `test_fixed_declarations_and_literal_avoid_no_external_regex_compile` 990-1006 [5]

### `class Test06PinnedConformanceVectors` (1009-1029) [5]
- `test_manifest_counts_and_all_134_profile_expectations` 1010-1029 [5]

### `class Test07IdentityEvidenceAndCollabAbstention` (1032-1118) [5]
- `test_maho_rin_abstention_and_roster_insufficiency` 1033-1072 [5]
- `test_runtime_equal_priority_tie_abstains_without_shorter_fallback` 1074-1112 [5]
- `test_work_budget_rejection_without_partial_truncation` 1114-1118 [5]

### `class Test08ProtectedSpansAndBracketDrift` (1121-1155) [5]
- `test_ruby_malformed_fail_closed_and_recognized_vs_literal_brackets` 1122-1155 [5]

### `class Test09ExplicitSparseCsifRoundTrips` (1158-1210) [5]
- `test_explicit_sparse_round_trip_and_micro_prompt_budget` 1159-1210 [5]

### `class Test10ClipboardPublicationFailures` (1213-1245) [6]
- `test_clipboard_false_none_and_post_clipboard_drift_preserve_prior_session` 1214-1245 [6]

### `class Test11ImmutableSessionDriftNonceAndTokenFree` (1248-1290) [6]
- `test_nonce_drift_budget_and_token_free_route_choice` 1249-1290 [6]

### `class Test12PartialPasteReplayNoOpAndStaleRejection` (1293-1385) [6]
- `test_partial_paste_mixed_noop_replay_undo_and_review_drift` 1294-1385 [6]
  - `_lock_during_review` 1372-1374 [6]

### `class Test13AtomicRollbackUndoRedoAndModifiedUidProvenance` (1388-1449) [6]
- `test_failure_injection_rollback_active_batch_and_soft_flag_review` 1389-1449 [6]
  - `_boom` 1413-1415 [6]

### `class Test14OrdinaryMetadataAndScriptIngress` (1452-1501) [6]
- `test_ordinary_ingress_guards_cover_metadata_and_editor_box_card_paths` 1453-1501 [6]

### `class Test15ActiveInactiveSaveAndSecondaryXuat` (1504-1632) [6]
- `test_all_seven_armed_persistence_guards_and_secondary_xuat_abort` 1505-1632 [6]
  - `_inject_then_conflict` 1550-1552 [6]

### `class Test16ConfigCancellationTeardownAndGovernanceLocks` (1635-1707) [6]
- `test_config_cancel_save_fail_lifecycle_and_governance_locks` 1636-1707 [6]

## Warnings
- Part 1 uses a forced fallback cut; treat it as a source fragment, not a standalone compilation unit.
- Part 2 uses a forced fallback cut; treat it as a source fragment, not a standalone compilation unit.
- Part 3 uses a forced fallback cut; treat it as a source fragment, not a standalone compilation unit.
