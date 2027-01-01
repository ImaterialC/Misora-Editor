#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.undo_journal - Bounded coalescing undo/redo journal for Misora.
Tracks box edits, structural operations (insert/delete), plain-text edits, and bulk operations.
Thread-safe, exception-safe batches, per-file stack isolation, and source-aware coalescing.
"""
from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Set, Tuple

from .story_ast import BoxSnapshot
from .adv_edits import valid_native_payload

MAX_HISTORY = 200
COALESCE_WINDOW_SECS = 2.0


def _norm_path(p: Optional[Any]) -> str:
    """Normalize file path for dictionary keying (case-insensitive on Windows)."""
    if p is None:
        return ""
    if isinstance(p, Path):
        p = str(p)
    s = str(p).strip()
    if not s:
        return ""
    return os.path.normcase(os.path.normpath(s))


@dataclass
class BoxEditDelta:
    """Single dialogue box text/speaker change with stable box identity and source tracking."""
    box_index: int
    old_speaker: str
    new_speaker: str
    old_text: str
    new_text: str
    file_path: str = ""
    box_uid: Optional[int] = None
    source: str = "keyboard"  # "keyboard", "ribbon", "paste", "mtl"
    old_seg_texts: Optional[List[str]] = None
    new_seg_texts: Optional[List[str]] = None


@dataclass
class BoxStructuralDelta:
    """Structural dialogue box mutation (insert, delete, clone) using BoxSnapshot."""
    op_type: str  # "insert", "delete"
    box_index: int
    snapshots: List[BoxSnapshot]
    file_path: str = ""
    source: str = "user"
    indices: Optional[List[int]] = None
    jp_keys: Optional[List[Optional[str]]] = None


@dataclass
class BoxSnapshotReplaceDelta:
    """Lossless in-place BoxSnapshot replacement (Paste Box Replace mode)."""
    box_index: int
    old_snapshot: BoxSnapshot
    new_snapshot: BoxSnapshot
    file_path: str = ""
    box_uid: Optional[int] = None
    source: str = "box_replace"


@dataclass
class PlainTextDelta:
    """Plain-text (.txt) file edit — full snapshot before/after."""
    file_path: str
    old_content: str
    new_content: str


@dataclass
class BulkFileDelta:
    """Replace-All across multiple files: list of text 3-tuples or bundle 4-tuples, plus optional verified digests."""
    description: str
    per_file: List[Tuple[Any, ...]] = field(default_factory=list)
    file_digests: Dict[str, Dict[str, Any]] = field(default_factory=dict)


@dataclass
class MetadataDelta:
    """Story Title, Subtitle, and Summary metadata change (Box 0)."""
    file_path: str
    old_title: str
    new_title: str
    old_subtitle: str
    new_subtitle: str
    old_summary: str
    new_summary: str


@dataclass
class DocumentRecordsDelta:
    """Whole-document Record list replacement (Raw Commands v2 edit) with lock/JP snapshots."""
    file_path: str
    old_records: List[Any]
    new_records: List[Any]
    old_removed_records: Set[int] = field(default_factory=set)
    new_removed_records: Set[int] = field(default_factory=set)
    old_box_idx: int = 0
    new_box_idx: int = 0
    old_is_box0: bool = False
    new_is_box0: bool = False
    old_locked_uids: Set[int] = field(default_factory=set)
    new_locked_uids: Set[int] = field(default_factory=set)
    old_jp_by_uid: Dict[int, str] = field(default_factory=dict)
    new_jp_by_uid: Dict[int, str] = field(default_factory=dict)
    old_modified_uids: Optional[Set[int]] = None
    new_modified_uids: Optional[Set[int]] = None
    native_adv: Optional[tuple] = None
    native_adv_override: Optional[tuple] = None

    @property
    def is_native_adv(self) -> bool:
        return self.native_adv is not None or self.native_adv_override is not None


@dataclass
class SubtitleEditDelta:
    """Single movie subtitle cue text/timing change with stable row identity and source tracking."""
    row_index: int
    old_text: str
    new_text: str
    old_start_time: float
    new_start_time: float
    old_end_time: float
    new_end_time: float
    file_path: str = ""
    row_uid: Optional[int] = None
    source: str = "keyboard"  # "keyboard", "timing", "paste", "mtl"


@dataclass
class SubtitleRowsDelta:
    """Whole-document movie subtitle row list replacement (structural/import/batch/shift edits)."""
    file_path: str
    old_rows: List[Any]
    new_rows: List[Any]
    old_selected_idx: int = 0
    new_selected_idx: int = 0
    old_locked_uids: Set[int] = field(default_factory=set)
    new_locked_uids: Set[int] = field(default_factory=set)
    old_modified_uids: Set[int] = field(default_factory=set)
    new_modified_uids: Set[int] = field(default_factory=set)
    label: str = "Edit Subtitle Rows"


@dataclass
class UndoOperation:
    """One undoable unit that may contain multiple deltas."""
    label: str                    # shown in Edit > Undo <label>
    timestamp: float              # time.monotonic() at creation
    deltas: List[Any] = field(default_factory=list)
    coalesced: bool = False


@dataclass
class _FileJournalState:
    """Internal per-file undo/redo stacks and revision tracking (Rule 13)."""
    undo_stack: List[UndoOperation] = field(default_factory=list)
    redo_stack: List[UndoOperation] = field(default_factory=list)
    revision: int = 0
    saved_revision: Optional[int] = 0
    quarantined_ops: List[UndoOperation] = field(default_factory=list)


class MasterUndoJournal:
    """
    Thread-safe bounded coalescing undo/redo journal with per-file stack isolation (Rule 13, 16).
    - Max MAX_HISTORY operations per file; oldest dropped on overflow.
    - Consecutive BoxEditDelta ops for the same box and same source within COALESCE_WINDOW_SECS are merged.
    - begin_batch()/end_batch() and contextmanager batch() group multiple deltas into one UndoOperation.
    - Independent revision and saved_revision per file path for accurate dirty state.
    - Full backward-compatibility: parameterless methods operate on the active/default file.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._file_states: Dict[str, _FileJournalState] = {}
        self._active_file: str = ""
        self._last_active_file: str = ""
        self._batch: Optional[UndoOperation] = None
        self._batch_depth: int = 0
        self._batch_file: str = ""
        self._batch_checkpoints: List[int] = []

    def _get_key(self, file_path: Optional[Any] = None) -> str:
        """Resolve normalized key for file_path or active/fallback file."""
        if file_path is not None:
            return _norm_path(file_path)
        if self._active_file:
            return self._active_file
        if self._last_active_file:
            return self._last_active_file
        return ""

    def _get_state(self, file_path: Optional[Any] = None) -> _FileJournalState:
        """Get or create the _FileJournalState for file_path (must be called with _lock held)."""
        key = self._get_key(file_path)
        if key not in self._file_states:
            self._file_states[key] = _FileJournalState()
        return self._file_states[key]

    def set_active_file(self, file_path: Optional[Any]) -> None:
        """Set the current active file path for subsequent default operations."""
        with self._lock:
            self._active_file = _norm_path(file_path)
            if self._active_file:
                self._last_active_file = self._active_file

    # ------------------------------------------------------------------
    # Batch API
    # ------------------------------------------------------------------
    def begin_batch(self, label: str, file_path: Optional[Any] = None) -> None:
        with self._lock:
            norm_fp = _norm_path(file_path) if file_path is not None else ""
            if self._batch_depth == 0:
                self._batch = UndoOperation(label=label, timestamp=time.monotonic())
                self._batch_file = norm_fp if file_path is not None else self._active_file
                self._batch_checkpoints = [0]
            else:
                if norm_fp and self._batch_file and norm_fp != self._batch_file:
                    raise ValueError(
                        f"Cannot nest batch for '{norm_fp}' inside active batch for '{self._batch_file}'."
                    )
                if not self._batch_file and norm_fp:
                    self._batch_file = norm_fp
                self._batch_checkpoints.append(len(self._batch.deltas) if self._batch is not None else 0)
            self._batch_depth += 1

    def discard_batch(self) -> None:
        """Discard deltas recorded at the current batch nesting level (AUD-06)."""
        with self._lock:
            if self._batch_depth <= 0:
                return
            self._batch_depth -= 1
            cp = self._batch_checkpoints.pop() if self._batch_checkpoints else 0
            if self._batch is not None:
                del self._batch.deltas[cp:]
            if self._batch_depth == 0:
                self._batch = None
                self._batch_file = ""
                self._batch_checkpoints.clear()

    def end_batch(self) -> None:
        with self._lock:
            if self._batch_depth <= 0:
                return
            self._batch_depth -= 1
            if self._batch_checkpoints:
                self._batch_checkpoints.pop()
            if self._batch_depth == 0 and self._batch is not None:
                if self._batch.deltas:
                    target_file = self._batch_file
                    if not target_file:
                        for d in self._batch.deltas:
                            fp = getattr(d, "file_path", "")
                            if fp:
                                target_file = _norm_path(fp)
                                break
                    if not target_file:
                        target_file = self._get_key(None)
                    self._push_to_state(self._get_state(target_file), self._batch, target_file)
                self._batch = None
                self._batch_file = ""
                self._batch_checkpoints.clear()

    @contextmanager
    def batch(self, label: str, file_path: Optional[Any] = None) -> Generator[MasterUndoJournal, None, None]:
        """Exception-safe batch context manager: discards partial deltas on exception, commits on clean exit."""
        self.begin_batch(label, file_path=file_path)
        try:
            yield self
        except BaseException:
            self.discard_batch()
            raise
        else:
            self.end_batch()

    # ------------------------------------------------------------------
    # Recording
    # ------------------------------------------------------------------
    def record(self, delta: Any, label: str = "") -> None:
        """Record one delta. If inside a batch, appends to batch; otherwise creates/coalesces."""
        with self._lock:
            if self._batch is not None:
                delta_fp = _norm_path(getattr(delta, "file_path", ""))
                if not isinstance(delta, BulkFileDelta):
                    if delta_fp and self._batch_file and delta_fp != self._batch_file:
                        raise ValueError(
                            f"Cannot mix file '{delta_fp}' inside single-file undo batch for '{self._batch_file}'."
                        )
                    if not self._batch_file and delta_fp:
                        self._batch_file = delta_fp
                self._batch.deltas.append(delta)
                if label and not self._batch.label:
                    self._batch.label = label
                return

            delta_fp = getattr(delta, "file_path", "")
            key = _norm_path(delta_fp) if delta_fp else self._get_key(None)
            state = self._get_state(key)
            now = time.monotonic()

            # Coalescing: merge consecutive BoxEditDelta for same box, same source within window
            if (
                isinstance(delta, BoxEditDelta)
                and state.undo_stack
                and state.revision != state.saved_revision
                and not state.redo_stack
                and len(state.undo_stack[-1].deltas) == 1
                and isinstance(state.undo_stack[-1].deltas[0], BoxEditDelta)
            ):
                prev_delta = state.undo_stack[-1].deltas[0]
                if prev_delta.box_uid is not None and delta.box_uid is not None:
                    same_box = (prev_delta.box_uid == delta.box_uid)
                else:
                    same_box = (prev_delta.box_index == delta.box_index)
                same_source = (prev_delta.source == delta.source)
                same_file = (prev_delta.file_path == delta.file_path)

                if same_box and same_source and same_file and (now - state.undo_stack[-1].timestamp) <= COALESCE_WINDOW_SECS:
                    prev_delta.new_text = delta.new_text
                    prev_delta.new_speaker = delta.new_speaker
                    prev_delta.new_seg_texts = delta.new_seg_texts
                    state.undo_stack[-1].timestamp = now
                    state.undo_stack[-1].coalesced = True
                    return

            if (
                isinstance(delta, SubtitleEditDelta)
                and state.undo_stack
                and state.revision != state.saved_revision
                and not state.redo_stack
                and len(state.undo_stack[-1].deltas) == 1
                and isinstance(state.undo_stack[-1].deltas[0], SubtitleEditDelta)
            ):
                prev_sub = state.undo_stack[-1].deltas[0]
                if prev_sub.row_uid is not None and delta.row_uid is not None:
                    same_row = (prev_sub.row_uid == delta.row_uid)
                else:
                    same_row = (prev_sub.row_index == delta.row_index)
                same_source = (prev_sub.source == delta.source)
                same_file = (prev_sub.file_path == delta.file_path)

                if same_row and same_source and same_file and (now - state.undo_stack[-1].timestamp) <= COALESCE_WINDOW_SECS:
                    prev_sub.new_text = delta.new_text
                    prev_sub.new_start_time = delta.new_start_time
                    prev_sub.new_end_time = delta.new_end_time
                    state.undo_stack[-1].timestamp = now
                    state.undo_stack[-1].coalesced = True
                    return

            op = UndoOperation(
                label=label or _auto_label(delta),
                timestamp=now,
                deltas=[delta],
            )
            self._push_to_state(state, op, key)

    def record_native_adv(self, delta: DocumentRecordsDelta, label: str) -> None:
        """Publish one standalone operation or restore even a trimmed history."""
        with self._lock:
            if self._batch_depth or not valid_native_payload(delta):
                raise ValueError("Expected a standalone native command")
            key = self._get_key(delta.file_path)
            state = self._get_state(key)
            previous = (state.undo_stack[:], state.redo_stack[:], state.revision, self._last_active_file)
            try:
                self._push_to_state(state, UndoOperation(label, time.monotonic(), [delta]), key)
            except Exception:
                state.undo_stack, state.redo_stack, state.revision, self._last_active_file = previous
                raise

    def _push_to_state(self, state: _FileJournalState, op: UndoOperation, key: str) -> None:
        """Push op to state's undo stack, clear redo stack, enforce MAX_HISTORY, advance revision."""
        state.redo_stack.clear()
        state.undo_stack.append(op)
        state.revision += 1
        if key:
            self._last_active_file = key
        if len(state.undo_stack) > MAX_HISTORY:
            state.undo_stack = state.undo_stack[-MAX_HISTORY:]

    # ------------------------------------------------------------------
    # Undo / Redo
    # ------------------------------------------------------------------
    def can_undo(self, file_path: Optional[Any] = None) -> bool:
        with self._lock:
            state = self._get_state(file_path)
            return bool(state.undo_stack)

    def can_redo(self, file_path: Optional[Any] = None) -> bool:
        with self._lock:
            state = self._get_state(file_path)
            return bool(state.redo_stack)

    def undo_label(self, file_path: Optional[Any] = None) -> str:
        with self._lock:
            state = self._get_state(file_path)
            return state.undo_stack[-1].label if state.undo_stack else ""

    def redo_label(self, file_path: Optional[Any] = None) -> str:
        with self._lock:
            state = self._get_state(file_path)
            return state.redo_stack[-1].label if state.redo_stack else ""

    def pop_undo(self, file_path: Optional[Any] = None) -> Optional[UndoOperation]:
        with self._lock:
            state = self._get_state(file_path)
            if not state.undo_stack:
                return None
            op = state.undo_stack.pop()
            state.redo_stack.append(op)
            state.revision -= 1
            return op

    def pop_redo(self, file_path: Optional[Any] = None) -> Optional[UndoOperation]:
        with self._lock:
            state = self._get_state(file_path)
            if not state.redo_stack:
                return None
            op = state.redo_stack.pop()
            state.undo_stack.append(op)
            state.revision += 1
            return op

    def mark_saved(self, file_path: Optional[Any] = None) -> None:
        """Mark the current revision as clean/saved for file_path (AGENTS.md Rule 13)."""
        with self._lock:
            state = self._get_state(file_path)
            state.saved_revision = state.revision

    def invalidate_saved_revision(self, file_path: Optional[Any] = None) -> None:
        """Invalidate saved_revision after incomplete compensation or uncertain state (S04-B21)."""
        with self._lock:
            state = self._get_state(file_path)
            state.saved_revision = None

    def quarantine_op(self, file_path: Optional[Any], op: UndoOperation) -> None:
        """Quarantine a half-applied operation whose compensation failed so it cannot be blindly replayed."""
        with self._lock:
            state = self._get_state(file_path)
            state.undo_stack = [o for o in state.undo_stack if o is not op]
            state.redo_stack = [o for o in state.redo_stack if o is not op]
            if not any(o is op for o in state.quarantined_ops):
                state.quarantined_ops.append(op)
            state.saved_revision = None

    def has_quarantined_ops(self, file_path: Optional[Any] = None) -> bool:
        """Return True if file_path has unresolved quarantined history operations."""
        with self._lock:
            state = self._get_state(file_path)
            return bool(state.quarantined_ops)

    def is_clean(self, file_path: Optional[Any] = None) -> bool:
        """Check if current revision matches the last saved revision for file_path."""
        with self._lock:
            state = self._get_state(file_path)
            return state.saved_revision is not None and state.revision == state.saved_revision

    @staticmethod
    def _op_references_key(op: UndoOperation, key: str) -> bool:
        for delta in getattr(op, "deltas", ()) or ():
            fp = getattr(delta, "file_path", None)
            if fp and _norm_path(fp) == key:
                return True
            if isinstance(delta, BulkFileDelta):
                for item in getattr(delta, "per_file", ()) or ():
                    if item and _norm_path(item[0]) == key:
                        return True
        return False

    def prune_file(self, file_path: str) -> None:
        """Prune undo/redo deltas associated with a closed or reloaded file path (AGENTS.md Rule 16, S04-B12).

        Also removes whole mixed-file operations (e.g. BulkFileDelta) from other file stacks that
        reference the pruned path so pruning can never leave a partially replayable operation.
        """
        with self._lock:
            key = _norm_path(file_path)
            if key in self._file_states:
                del self._file_states[key]
            if key:
                for other_key, other_state in self._file_states.items():
                    was_clean = (
                        other_state.saved_revision is not None
                        and other_state.revision == other_state.saved_revision
                    )
                    new_undo = [op for op in other_state.undo_stack if not self._op_references_key(op, key)]
                    new_redo = [op for op in other_state.redo_stack if not self._op_references_key(op, key)]
                    new_quar = [op for op in other_state.quarantined_ops if not self._op_references_key(op, key)]
                    removed_undo = len(new_undo) != len(other_state.undo_stack)
                    other_state.undo_stack = new_undo
                    other_state.redo_stack = new_redo
                    other_state.quarantined_ops = new_quar
                    if removed_undo and not was_clean:
                        other_state.saved_revision = None
            if self._active_file == key:
                self._active_file = ""
            if self._last_active_file == key:
                self._last_active_file = ""

    def clear(self, file_path: Optional[Any] = None) -> None:
        with self._lock:
            if file_path is not None:
                key = _norm_path(file_path)
                if key in self._file_states:
                    del self._file_states[key]
            else:
                self._file_states.clear()
                self._active_file = ""
                self._last_active_file = ""
                self._batch = None
                self._batch_depth = 0
                self._batch_file = ""
                self._batch_checkpoints.clear()

    @property
    def undo_depth(self) -> int:
        return self.get_undo_depth()

    @property
    def redo_depth(self) -> int:
        return self.get_redo_depth()

    def get_undo_depth(self, file_path: Optional[Any] = None) -> int:
        with self._lock:
            state = self._get_state(file_path)
            return len(state.undo_stack)

    def get_redo_depth(self, file_path: Optional[Any] = None) -> int:
        with self._lock:
            state = self._get_state(file_path)
            return len(state.redo_stack)

    @property
    def _revision(self) -> int:
        with self._lock:
            return self._get_state(None).revision

    @property
    def _saved_revision(self) -> int:
        with self._lock:
            return self._get_state(None).saved_revision


def _auto_label(delta: Any) -> str:
    if isinstance(delta, BoxEditDelta):
        return f"Edit box #{delta.box_index + 1}"
    if isinstance(delta, BoxStructuralDelta):
        count = len(delta.snapshots)
        if delta.op_type == "insert":
            return f"Insert {count} box(es)"
        elif delta.op_type == "delete":
            return f"Delete {count} box(es)"
        return f"{delta.op_type.capitalize()} box"
    if isinstance(delta, BoxSnapshotReplaceDelta):
        return f"Replace box #{delta.box_index + 1}"
    if isinstance(delta, PlainTextDelta):
        import os
        return f"Edit {os.path.basename(delta.file_path)}"
    if isinstance(delta, BulkFileDelta):
        return delta.description
    if isinstance(delta, MetadataDelta):
        return "Edit Story Metadata"
    if isinstance(delta, DocumentRecordsDelta):
        return "Edit Raw Commands"
    if isinstance(delta, SubtitleEditDelta):
        return f"Edit cue #{delta.row_index + 1}"
    if isinstance(delta, SubtitleRowsDelta):
        return delta.label or "Edit Subtitle Rows"
    return "Edit"
