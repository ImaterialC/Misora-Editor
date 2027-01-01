# `core/story_dashboard.py` — 817L | 36.4 KB | `python_ast` (valid) | Base: `6027fbd` | sha256-lf:04518ba549e3
> Cite original lines (`orig_line = slice_start + local_line - 1`).

## Context
- **Imports:** `__future__`, `json`, `re`, `os`, `secrets`, `subprocess`, `threading`, `time`, `webbrowser`, `datetime`, `http`, `pathlib`, `typing`, `urllib`
- **Classes (3):**
  - `_LoopbackHTTPServer(ThreadingHTTPServer)` L117-130 [1]
  - `_DashboardRequestHandler(BaseHTTPRequestHandler)` L133-234 [1]
  - `StoryDashboardServer` L237-305 [1]

## Slices

| # | Slice | Orig Lines | KB | Span |
|---:|---|---:|---:|---|
| 1 | [`01_L1-472.py.txt`](01_L1-472.py.txt) | 1-472 | 19.4 | module: `copy_to_clipboard`..`stop` (28) |
| 2 | [`02_L473-817.py.txt`](02_L473-817.py.txt) | 473-817 | 17.1 | module |

## Symbols

### `module`
- `copy_to_clipboard` 22-31 [1]
- `open_dashboard` 34-77 [1]
- `_json_script_payload` 80-82 [1]
- `render_unified` 85-104 [1]
- `render` 107-109 [1]
- `render_multi` 112-114 [1]

### `class _LoopbackHTTPServer` (117-130) [1]
- `__init__` 121-126 [1]
- prop `bound_port` 128-130 [1]

### `class _DashboardRequestHandler` (133-234) [1]
- `log_message` 136-137 [1]
- `_send_bytes` 139-151 [1]
- `_send_json` 153-155 [1]
- `_validate_peer_and_host` 157-167 [1]
- `_reject_method` 169-174 [1]
- `do_POST` 176-177 [1]
- `do_PUT` 179-180 [1]
- `do_DELETE` 182-183 [1]
- `do_PATCH` 185-186 [1]
- `do_OPTIONS` 188-189 [1]
- `do_HEAD` 191-192 [1]
- `do_GET` 194-234 [1]

### `class StoryDashboardServer` (237-305) [1]
- `__init__` 240-248 [1]
- prop `host` 250-252 [1]
- prop `port` 254-256 [1]
- prop `url` 258-260 [1]
- prop `token` 262-264 [1]
- prop `is_running` 266-269 [1]
- `start` 271-290 [1]
- `stop` 292-305 [1]

## Warnings
- Part 1 uses a forced fallback cut; treat it as a source fragment, not a standalone compilation unit.
- Part 2 uses a forced fallback cut; treat it as a source fragment, not a standalone compilation unit.
