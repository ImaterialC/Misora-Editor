"""Story projection, private staging and outgoing XU003 checks for Desktop."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Iterable, Sequence

from ..continuation_box import is_continuation_record
from ..story_ast import StoryDocument
from .masking import LEAK_RE

if TYPE_CHECKING:
    from .desktop import Candidate

MULTISEGMENT_POLICY_FLAT_FIRST = "dec17_flat_first"


def scan_xu003_text(text: str, *, location: str = "Text") -> tuple[str, ...]:
    """Report the first leak per field without echoing document contents."""
    match = LEAK_RE.search(text)
    if not match:
        return ()
    line = text.count("\n", 0, match.start()) + 1
    return (f"{location}, line {line}",)


def scan_story_doc_xu003(doc, *, serialized_v2_text: str | None = None) -> list[str]:
    findings = []
    removed = getattr(doc, "removed_records", ())
    records = doc.all_records if hasattr(doc, "all_records") else doc.records
    for i, record in enumerate(records, 1):
        if record.uid not in removed:
            for j, arg in enumerate(record.args, 1):
                findings.extend(scan_xu003_text(arg, location=f"Record {i}, argument {j}"))
    # Concatenation can expose a token split across segment boundaries.
    for i, box in enumerate(doc.boxes, 1):
        findings.extend(scan_xu003_text(box.speaker, location=f"Box {i} speaker"))
        findings.extend(scan_xu003_text(box.clean_text, location=f"Box {i}"))
    if serialized_v2_text is not None:
        findings.extend(scan_xu003_text(serialized_v2_text, location="Serialized v2"))
    return findings


def scan_xuat_batch_targets_xu003(items: Iterable[tuple[str, str, str]]) -> list[str]:
    findings = []
    for label, translation, encoded in items:
        findings.extend(scan_xu003_text(translation, location=label))
        findings.extend(scan_xu003_text(encoded, location=f"{label} (escaped)"))
    return findings


def format_xu003_summary(findings: Sequence[str]) -> str:
    more = f"\n… and {len(findings) - 8} more" if len(findings) > 8 else ""
    return "\n".join(findings[:8]) + more


@dataclass(frozen=True)
class LiveTargetSnapshot:
    uid: int
    address: int
    kind: str
    speaker: str
    voice_cue: str
    text: str
    segments: tuple[tuple[int, int, tuple[str, ...]], ...]
    locked: bool
    continuation: bool


def build_live_target_snapshots(
    doc: StoryDocument, *, locked_indices: set[int],
) -> dict[int, LiveTargetSnapshot]:
    if not isinstance(doc, StoryDocument):
        raise ValueError("Glossary export requires a story document. Use ordinary copy for other formats.")
    records = {r.uid: r for r in doc.records}
    if len(records) != len(doc.records):
        raise ValueError("Duplicate story record identity.")
    used = set()
    targets = {}
    for index, box in enumerate(doc.boxes):
        if not box.segs or box.kind not in ("print", "tag"):
            raise ValueError(f"Invalid story box #{index + 1}.")
        segments = []
        for seg in box.segs:
            record = seg.record
            prefix = [box.speaker] if box.kind == "print" else []
            if (records.get(record.uid) is not record or record.uid in doc.removed_records
                    or record.uid in used or record.cmd_name != box.kind
                    or record.args[:len(prefix) + 1] != prefix + [seg.raw] or seg.raw != seg.text):
                raise ValueError(f"Stale or unowned segment in box #{index + 1}.")
            used.add(record.uid)
            segments.append((record.uid, record.cmd_id, tuple(record.args)))
        targets[box.uid] = LiveTargetSnapshot(
            box.uid, index + 1, box.kind, box.speaker, box.voice_cue, box.clean_text,
            tuple(segments), index in locked_indices,
            any(is_continuation_record(s.record) for s in box.segs),
        )
    return targets


def stage_glossary_candidates(
    doc: StoryDocument, candidates: Sequence[Candidate], *, locked_indices: set[int],
    after_target_hook: Callable | None = None,
) -> tuple[StoryDocument, set[int]]:
    """Use the AST's DEC-17 distribution on private records. The host owns commit and undo."""
    before = build_live_target_snapshots(doc, locked_indices=locked_indices)
    staged = StoryDocument()
    staged.records = copy.deepcopy(doc.records)
    staged.removed_records = set(doc.removed_records)
    staged._rebuild_boxes()
    if build_live_target_snapshots(staged, locked_indices=locked_indices) != before:
        raise ValueError("Story projection changed before staging.")

    committed = set()
    expected = {}
    for i, candidate in enumerate(candidates):
        source = candidate.source
        if (before.get(source.uid) != source or source.locked or source.continuation
                or source.uid in committed or candidate.is_noop):
            raise ValueError(f"Stale or ineligible box #{source.address}.")
        staged.inject_box(source.address - 1, new_speaker=None, new_text=candidate.wrapped_text)
        box = staged.boxes[source.address - 1]
        if box.uid != source.uid or box.clean_text != candidate.wrapped_text:
            raise ValueError(f"Box #{source.address} did not round-trip through the story codec.")
        committed.add(source.uid)
        for seg in box.segs:
            expected[seg.record.uid] = seg.raw
        if after_target_hook:
            after_target_hook(i, candidate, staged)

    # Only text arguments of the committed segments may have changed.
    if staged.removed_records != doc.removed_records:
        raise ValueError("Staging changed record membership.")
    for original, actual in zip(doc.records, staged.records, strict=True):
        wanted = original
        if original.uid in expected:
            wanted = copy.copy(original)
            wanted.args = list(original.args)
            wanted.args[int(original.cmd_name == "print")] = expected[original.uid]
        if wanted != actual:
            raise ValueError("Staging changed an unrelated record or argument.")
    staged._rebuild_boxes()
    after = build_live_target_snapshots(staged, locked_indices=locked_indices)
    if list(after) != list(before) or any(after[c.source.uid].text != c.wrapped_text for c in candidates):
        raise ValueError("Story projection changed during staging.")
    leaks = scan_story_doc_xu003(staged)
    if leaks:
        raise ValueError("XU003 after staging:\n" + format_xu003_summary(leaks))
    return staged, committed
