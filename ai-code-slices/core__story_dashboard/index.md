# `core/story_dashboard.py` — 809L | 36.1 KB | `python_ast` (valid) | Base: `630444b` | sha256-lf:7685b4d1b139
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `json`, `os`, `secrets`, `subprocess`, `threading`, `time`, `webbrowser`, `datetime`, `http`, `pathlib`, `typing`, `urllib`
- **Classes (3):**
  - `_LoopbackHTTPServer(ThreadingHTTPServer)` L118-131 [1]
  - `_DashboardRequestHandler(BaseHTTPRequestHandler)` L134-235 [1]
  - `StoryDashboardServer` L238-306 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-467.py.txt`](01_L1-467.py.txt) | 1-467 | 19.3 | module: `copy_to_clipboard`..`stop` (28) |
| 2 | [`02_L468-809.py.txt`](02_L468-809.py.txt) | 468-809 | 16.9 | module |

## Symbols

### `module`
- `copy_to_clipboard` 21-30 [1]
- `open_dashboard` 33-76 [1]
- `_json_script_payload` 79-81 [1]
- `render_unified` 84-105 [1]
- `render` 108-110 [1]
- `render_multi` 113-115 [1]

### `class _LoopbackHTTPServer` (118-131) [1]
- `__init__` 122-127 [1]
- prop `bound_port` 129-131 [1]

### `class _DashboardRequestHandler` (134-235) [1]
- `log_message` 137-138 [1]
- `_send_bytes` 140-152 [1]
- `_send_json` 154-156 [1]
- `_validate_peer_and_host` 158-168 [1]
- `_reject_method` 170-175 [1]
- `do_POST` 177-178 [1]
- `do_PUT` 180-181 [1]
- `do_DELETE` 183-184 [1]
- `do_PATCH` 186-187 [1]
- `do_OPTIONS` 189-190 [1]
- `do_HEAD` 192-193 [1]
- `do_GET` 195-235 [1]

### `class StoryDashboardServer` (238-306) [1]
- `__init__` 241-249 [1]
- prop `host` 251-253 [1]
- prop `port` 255-257 [1]
- prop `url` 259-261 [1]
- prop `token` 263-265 [1]
- prop `is_running` 267-270 [1]
- `start` 272-291 [1]
- `stop` 293-306 [1]

## Warnings
- Part 1 uses a forced fallback cut; treat it as a source fragment, not a standalone compilation unit.
- Part 2 uses a forced fallback cut; treat it as a source fragment, not a standalone compilation unit.
