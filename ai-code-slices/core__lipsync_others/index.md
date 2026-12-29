# `core/lipsync_others.py` — 715L | 25.6 KB | `python_ast` (valid) | Base: `e3ea7ed` | sha256-lf:f33456d4091c
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `copy`, `itertools`, `json`, `re`, `collections`, `dataclasses`, `pathlib`, `typing`, `.bundle_io`, `.monobehaviour_io`, `.story_ast`; 1 deferred
- **Classes (10):**
  - `UnsupportedLipSyncBundleError(BundleIOError)` L78-79 [1]
  - `DummyLipSyncBundleError(UnsupportedLipSyncBundleError)` L82-83 [1]
  - `EmptyLipSyncBundleError(UnsupportedLipSyncBundleError)` L86-87 [1]
  - `LipSyncFaceCue` L163-166 [1]
  - `LipSyncBundleMeta` L169-187 [1]
  - `LipSyncInspection` L190-196 [1]
  - `LipSyncRecord` L199-223 [1]
  - (+3 more)

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-312.py.txt`](01_L1-312.py.txt) | 1-312 | 9.9 | module: `parse_lipsync_identity`..`_parse_faces` (24) |
| 2 | [`02_L313-715.py.txt`](02_L313-715.py.txt) | 313-715 | 15.7 | module: `__init__`..`save_bundle_lipsync` (20) |

## Symbols

### `module`
- `parse_lipsync_identity` 93-103 [1]
- `is_placeholder_lines` 106-109 [1]
- `contains_japanese` 112-113 [1]
- `detect_newline_style` 116-128 [1]
- `lipsync_raw_to_display` 131-134 [1]
- `display_to_lipsync_raw` 137-149 [1]
- `_is_disabled` 152-157 [1]
- `_parse_faces` 300-310 [1]
- `load_bundle_lipsync_with_fingerprint` 561-597 [2]
- `load_bundle_lipsync` 600-609 [2]
- `inspect_lipsync_bundle` 612-649 [2]
- `save_bundle_lipsync` 652-682 [2]

### `class UnsupportedLipSyncBundleError` (78-79) [1]

### `class DummyLipSyncBundleError` (82-83) [1]

### `class EmptyLipSyncBundleError` (86-87) [1]

### `class LipSyncFaceCue` (163-166) [1]

### `class LipSyncBundleMeta` (169-187) [1]
- prop `is_translatable_category` 185-187 [1]

### `class LipSyncInspection` (190-196) [1]

### `class LipSyncRecord` (199-223) [1]
- prop `args` 216-219 [1]
- prop `is_modified` 221-223 [1]

### `class LipSyncSeg` (226-240) [1]
- `__init__` 231-232 [1]
- prop `text` 234-236 [1]
- prop `raw` 238-240 [1]

### `class LipSyncBox` (243-297) [1]
- `__init__` 250-252 [1]
- prop `uid` 254-256 [1]
- prop `record_index` 258-260 [1]
- prop `voice_cue` 262-264 [1]
- prop `text` 266-268 [1]
- prop `raw` 270-272 [1]
- prop `clean_text` 274-276 [1]
- prop `face_summary` 278-284 [1]
- `snapshot` 286-294 [1]
- `__deepcopy__` 296-297 [1]

### `class LipSyncOthersDocument` (313-555) [2]
- `__init__` 326-339 [2]
- `from_typetree` 342-424 [2]
- prop `records` 427-430 [2]
- prop `removed_records` 432-434 [2]
- `has_metadata` 436-437 [2]
- `get_metadata` 439-440 [2]
- `actors` 442-443 [2]
- prop `is_modified` 445-447 [2]
- `inject_box` 450-477 [2]
- `replace_box` 479-486 [2]
- `snapshot_state` 488-489 [2]
- `restore_state` 491-498 [2]
- `to_typetree` 501-510 [2]
- `mark_saved_baseline` 512-516 [2]
- `to_checkpoint_text` 518-524 [2]
- `render_raw_view_lines` 526-555 [2]
