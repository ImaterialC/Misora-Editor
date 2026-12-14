# `ui/dialogs/mtl.py` — 1658L | 72.0 KB | `python_ast` (valid) | Base: `6e79650` | sha256-lf:a4ff76736f91
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `hashlib`, `os`, `queue`, `re`, `sys`, `threading`, `tkinter`, `dataclasses`, `pathlib`, `typing`, `assets`, `core`, `ui`, `misora`
- **Classes (5):**
  - `MTLSettingsDialog(tk.Toplevel)` L131-415 [1]
  - `AIPromptSettingsDialog(tk.Toplevel)` L420-549 [1]
  - `_DialogSource` L554-574 [1]
  - `TranslatorAssistantDialog(tk.Toplevel)` L636-1139 [2]
  - `BatchTranslateDialog(tk.Toplevel)` L1144-1658 [3]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-576.py.txt`](01_L1-576.py.txt) | 1-576 | 24.6 | module: `_resolve_legacy_callable`..`cue` (29) |
| 2 | [`02_L577-1143.py.txt`](02_L577-1143.py.txt) | 577-1143 | 23.9 | module: `_prepare_sources`..`_on_copy` (17) |
| 3 | [`03_L1144-1658.py.txt`](03_L1144-1658.py.txt) | 1144-1658 | 23.4 | BatchTranslateDialog: `__init__`..`_poll_worker_queue` (9) |

## Symbols

### `module`
- `_resolve_legacy_callable` 36-40 [1]
- `_fallback_get_box_uid` 43-52 [1]
- `_fallback_hash_mtl_source` 55-57 [1]
- `_fallback_put_queue_cancellable` 60-79 [1]
- `_resolve_translate_async` 82-83 [1]
- `_resolve_get_box_uid` 86-87 [1]
- `_resolve_hash_mtl_source` 90-91 [1]
- `_resolve_put_queue_cancellable` 94-95 [1]
- `_fallback_norm_meta_path_key` 98-105 [1]
- `_resolve_mtl_engine` 108-109 [1]
- `_resolve_norm_meta_path_key` 112-126 [1]
- `_prepare_sources` 577-633 [2]
  - `complete` 597-631 [2]

### `class MTLSettingsDialog` (131-415) [1]
- `__init__` 133-290 [1]
  - `_toggle_key` 202-203 [1]
- `_cleanup_and_close` 292-305 [1]
- `_on_cancel` 307-308 [1]
- `_open_ai_prompt` 310-311 [1]
- `_get_draft_config` 313-332 [1]
- `_on_test_connection` 334-354 [1]
  - `worker` 344-350 [1]
- `_schedule_poll` 356-364 [1]
- `_poll_worker_queue` 366-384 [1]
- `_on_close` 386-387 [1]
- `_on_save` 389-415 [1]

### `class AIPromptSettingsDialog` (420-549) [1]
- `__init__` 422-520 [1]
- `_on_cancel` 522-524 [1]
- `_reset_default` 526-528 [1]
- `_copy_prompt_now` 530-532 [1]
- `_apply_settings_to_app` 534-538 [1]
- `_save_and_close` 540-549 [1]

### `class _DialogSource` (554-574) [1]
- `current` 564-570 [1]
- prop `cue` 572-574 [1]

### `class TranslatorAssistantDialog` (636-1139) [2]
- `__init__` 641-774 [2]
- `_toggle_pin_top` 776-781 [2]
- `_schedule_poll` 783-791 [2]
- `_poll_worker_queue` 793-857 [2]
- `_on_close` 859-869 [2]
- `_request_current` 871-882 [2]
- `_on_engine_change` 884-887 [2]
- `refresh_box` 889-925 [2]
- `_on_prev` 927-929 [2]
- `_on_next` 931-933 [2]
- `_on_translate` 935-983 [2]
  - `proceed` 956-981 [2]
    - `on_success` 963-964 [2]
    - `on_error` 966-967 [2]
- `_on_fetch_all` 985-1072 [2]
  - `proceed` 997-1070 [2]
    - `worker` 1052-1067 [2]
- `_use_comp_text` 1074-1079 [2]
- `_on_apply` 1081-1128 [2]
- `_on_apply_and_next` 1130-1132 [2]
- `_on_copy` 1134-1139 [2]

### `class BatchTranslateDialog` (1144-1658) [3]
- `__init__` 1146-1223 [3]
- `_end_undo_batch` 1225-1232 [3]
- `_is_target_doc_active` 1234-1249 [3]
- `_schedule_poll` 1251-1259 [3]
- `_on_close` 1261-1282 [3]
- `destroy` 1284-1303 [3]
- `_start_batch` 1305-1342 [3]
- `_begin_batch` 1344-1453 [3]
  - `worker` 1418-1450 [3]
- `_poll_worker_queue` 1455-1658 [3]
