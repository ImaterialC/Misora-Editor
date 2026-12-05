# Misora — Technical Specification & Invariants

**Applies to:** `main@eb9cd92e383bda521cfb3c04cdb10493898cea21` · internal code baseline `1.4.15.38`.
**Purpose:** current runtime/data contracts only. No issue backlog, milestone log, or research transcript.
**Authority:** verify implementation in working-tree source and tests before modifying; binding exceptions/waivers live in [DECISIONS.md](../project/DECISIONS.md). Module ownership lives in [ARCHITECTURE.md](../architecture/ARCHITECTURE.md).

## Runtime and UI process
- Python 3.12; Windows desktop application; Tkinter.
- Exactly one `tk.Tk()` root (`MisoraApp`). Dialogs and splash use `Toplevel(parent=...)`; no secondary root or process.
- Current `MisoraApp` MRO composes the eight UI mixins before `tk.Tk`; preserve order. See the Architecture Map for the exact order and package ownership.
- Tk variables specify `master=`; check widget existence before operations. Runtime DPI awareness is not changed dynamically.
- Canonical splash/icon modules: `assets/splash.py`, `assets/icon.py`.

## Story model and identity
- `StoryDocument.records` is authoritative; `Box` is a projection; `Seg.record` references its source `Record`.
- Runtime UIDs are not serialized. Rebuild projections after structural edits/undo/redo.
- `Box.clean_text`, `.text`, and `.raw` are read-only projections. `BoxSnapshot` preserves `seg_texts`; retain explicit snapshot/deep-copy protections.
- New/Cut/Paste/Move/Clone use document APIs and preserve unknown commands and record identity.
- Preserve Box 0 invariants.

## Serialization and text formats
- Preserve command IDs/categories, unknown commands/arguments, argument arity, whitespace-only arguments and Unicode separators.
- Narration uses `tag`; normalize `{playername}` to `{0}` only where required.
- DEF-01's binary empty-argument sentinel is exactly one ASCII space (`" "`); do not trim or replace without a new decision and live-client evidence.
- NGUI tags have one source: `core/ngui_tags.py`. Gradient syntax uses `[RRGGBB-RRGGBB]`; rendered-length metrics exclude markup.
- CSIF: `@@Speaker`, `@@_`, `@@!meta`; sparse `@@#N|Speaker` addresses are 1-based. Reject mixed/duplicate/missing/out-of-range addresses; strip outer Markdown fences only.
- Copy Box emits CSIF. Paste Box inserts after active box; Paste Script replaces forward. Plain Ctrl+V with CSIF headers requires an explicit interpretation prompt; headers must never leak into dialogue or binary args.
- XUAT: one `key=value` per line. Decode strictly; preserve BOM, line endings, key whitespace and unchanged lines; escape newlines; Japanese keys remain identity-bound and immutable.
- XUAT cleanup (`core/xuat_cleanup.py`): preparation read and pre-commit/in-flight replacement bind directly to the preview SHA-256 fingerprint, and failure rollback is ownership-aware (preserving independent concurrent external edits with an explicit rollback-conflict error).

## Editing, undo, and dirty state
- Widget edits enter through the central commit path; virtual `<<Cut>>`/`<<Paste>>` explicitly commit.
- Flush pending edits before undo/redo/save/close/navigation/rebuild.
- Pair undo batches in `finally`; mutate model first, refresh once; dirty state is revision-based.
- Preserve transaction rollback, multi-segment identity, lock/JP-key provenance and per-document undo ownership.

## Bundle and workspace persistence
- Bundle save uses a same-directory temporary file; reopen and verify target TextAsset, object count, non-target bytes and source fingerprint before `os.replace`. Guard re-entry.
- External modification and stale-disk-divergence guards follow DEC-18 / DEC-21 precedence.
- Persist per-document view/selection/lock/JP state. Closing prunes undo; undo must not reopen a closed file.
- Dirty close/exit prompts Save/Discard/Cancel; failed save aborts close. Reload/Revert reads disk.

## Workers and Tk thread boundary
- Workers never call Tk or mutate documents/undo.
- Capture immutable UI-thread snapshots; marshal result/error/progress to the UI thread via queues/callbacks.
- Reset pending/worker state in `finally`; cancellation/close must be bounded and idempotent.
- Logger file writes use a background queue.

## Security and configuration
- TLS certificate/hostname verification remains enabled; no SSL bypass.
- API keys must not be stored in plain config or logs; redact secrets; use the approved OS credential protection path.
- LLM endpoints (`core/mtl_engine.py`): fail-closed refusal to send a non-empty Bearer API key over plaintext `http://` to non-loopback hosts (`https://`, loopback `localhost`/`*.localhost`/`127.0.0.0/8`/`::1`, and keyless HTTP remain supported; secrets never appear in error messages).
- Preserve a parse-failed config before applying defaults.

## UI behavior
- Shortcuts are whitelist-only; preserve Text/Entry Ctrl+C/V/X/A, Shift, Caps Lock, AltGr, IME and modal-grab behavior. Advertised accelerators must work.
- Icon-only controls need tooltips, text fallback and adequate theme contrast.
- Overflow measurement/display thresholds are decision-controlled; do not conflate the native layout boundary with the UI indicator. Consult DEC-08 and current source before changing either.
