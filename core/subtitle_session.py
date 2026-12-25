"""Transient movie editing state. Neither the Unity environment nor Tk lives here."""
from __future__ import annotations

import copy

from .subtitle_doc import SubtitleDocument, capture_subtitle_snapshot
from .undo_journal import SubtitleEditDelta, SubtitleRowsDelta


class SubtitleSession:
    def __init__(self, doc: SubtitleDocument):
        self.doc = doc
        self.original = self.saved = capture_subtitle_snapshot(doc)
        self.index = 0
        self.locked: set[int] = set()
        self.timing_unlocked = False
        self.filter = "All"
        self.query = ""

    def mark_saved(self):
        self.saved = capture_subtitle_snapshot(self.doc)

    def changed(self, row):
        old = self.original.by_uid.get(row.uid)
        return not old or (old.start_time, old.end_time, old.text) != (row.start_time, row.end_time, row.text)

    def stage(self):
        draft = copy.copy(self.doc)
        draft.replace_rows(self.doc.rows)
        return draft

    def stage_cue(self):
        # Only the selected cue can be mutated in this draft.
        draft = copy.copy(self.doc)
        draft.rows = self.doc.rows.copy()
        draft.rows[self.index] = draft.rows[self.index].clone()
        return draft

    def stage_import(self, cues, full):
        same_size = len(cues) == len(self.doc.rows)
        if full:
            if not self.timing_unlocked or self.locked:
                raise ValueError("Unlock timing and all cues before replacing the track.")
            if not same_size and any(row.extra_fields for row in self.doc.rows):
                raise ValueError("Changing cue count would discard bundle-specific row fields.")
        elif not same_size:
            raise ValueError("Text by order needs the same number of cues.")
        draft = self.stage()
        if not same_size:
            draft.replace_rows([])
        for i, (start, end, text) in enumerate(cues):
            if not same_size:
                draft.insert_row(i, start, end, text)
            elif draft.rows[i].uid not in self.locked:
                draft.set_row_text(i, text)
                if full:
                    draft.set_row_timing(i, start, end)
        return draft

    def commit(self, journal, path, draft, index, label, source=None):
        """Publish only validated drafts. Keep journal snapshots detached from later typing."""
        old, new = self.doc.rows, draft.rows
        if old == new:
            return False
        if source:
            a, b = old[index], new[index]
            delta = SubtitleEditDelta(index, a.text, b.text, a.start_time, b.start_time,
                                      a.end_time, b.end_time, file_path=str(path),
                                      row_uid=a.uid, source=source)
        else:
            delta = SubtitleRowsDelta(
                str(path), old, new, self.index, index, self.locked.copy(),
                self.locked.intersection(r.uid for r in new),
                {r.uid for r in old if self.changed(r)}, {r.uid for r in new if self.changed(r)},
                label=label,
            )
        if source:
            self.doc.rows = new
        else:
            self.doc.replace_rows(new)
        try:
            journal.record(delta, label=label)
        except Exception:
            self.doc.rows = old
            raise
        self.index = index
        self.locked.intersection_update(r.uid for r in new)
        return True

    def replay(self, delta, reverse):
        if isinstance(delta, SubtitleRowsDelta):
            before, after = (delta.new_rows, delta.old_rows) if reverse else (delta.old_rows, delta.new_rows)
            if self.doc.rows != before:
                return False
            self.doc.replace_rows(after)
            self.index = delta.old_selected_idx if reverse else delta.new_selected_idx
            # Locks toggled after the edit follow surviving UIDs across undo and redo.
            previous = delta.old_locked_uids if reverse else delta.new_locked_uids
            self.locked.update(previous.difference(r.uid for r in before))
            self.locked.intersection_update(r.uid for r in after)
        else:
            i = delta.row_index
            if not 0 <= i < len(self.doc.rows) or self.doc.rows[i].uid != delta.row_uid:
                return False
            draft = self.stage()
            draft.set_row_text(i, delta.old_text if reverse else delta.new_text)
            draft.restore_row_timing(i, delta.old_start_time if reverse else delta.new_start_time,
                                     delta.old_end_time if reverse else delta.new_end_time)
            self.doc.replace_rows(draft.rows)
            self.index = i
        self.filter, self.query = "All", ""
        return True
