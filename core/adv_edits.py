"""Pure, conservative planning for existing native story setters."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass

from .adv_commands import (BRANCH_COMMANDS, CHANGE_WINDOW, TEXT_SIZE, WINDOW_NAMES,
                           BoxAdvState, _parse, resolve_document_adv_state)
from .continuation_box import build_artificial_box_descriptors
from .story_ast import StoryDocument

SIZES = (23, 28, 30, 32, 38, 40, 45, 50, 60)
# Populate only from reviewed client captures. Never read this from preferences.
QUALIFIED_TRANSITIONS = frozenset()


@dataclass(frozen=True)
class AdvEditTarget:
    active: int
    active_uid: int
    source_uid: int
    row: int
    command: int
    args: tuple
    value: int
    boundary: tuple | None
    consumers: tuple
    context: tuple

    @property
    def first(self):
        return self.consumers[0][0]

    @property
    def last(self):
        return self.consumers[-1][0]

    @property
    def count(self):
        return len(self.consumers)

    @property
    def shared(self):
        return len(self.consumers) > 1

    def transition(self, value):
        return self.command, self.value, value, self.shared, self.boundary is None, self.context


@dataclass(frozen=True)
class AdvEditAvailability:
    code: str
    reason: str
    target: AdvEditTarget | None = None
    choices: tuple = ()


@dataclass(frozen=True)
class AdvEditProposal:
    target: AdvEditTarget
    token: tuple
    value: int
    argument: str
    projected: BoxAdvState


def _valid(command, name, args):
    names = ("cmd_36", "situation", "text_size") if command == TEXT_SIZE else ("cmd_85", "change_window")
    return name.lower() in names and _parse(command, args) is not None


def snapshot(doc):
    return tuple((r.uid, r.cmd_id, r.cmd_name, r.category, tuple(r.args))
                 for r in doc.records if r.uid not in doc.removed_records)


def saved_sources(doc):
    sources = {}
    seen = set()
    for row, r in enumerate(doc.records):
        if r.uid in doc.removed_records:
            continue
        if r.uid in seen:
            sources.pop(r.uid, None)
        elif r.cmd_id in (TEXT_SIZE, CHANGE_WINDOW):
            sources[r.uid] = (row, r.cmd_id, tuple(r.args))
        seen.add(r.uid)
    return tuple(sources.items())


def command_only(before, after):
    if not before or len(before) != len(after):
        return False
    changed = False
    for old, new in zip(before, after):
        if old[1:] == new[1:]:
            continue
        _, command, name, _, args = old
        if (old[1:4] != new[1:4] or type(command) is not int
                or command not in (TEXT_SIZE, CHANGE_WINDOW)
                or not all(_valid(command, name, a) for a in (args, new[-1]))):
            return False
        changed = True
    return changed


def _shape(doc):
    return tuple((b.uid, b.kind, b.speaker, b.voice_cue,
                  b.voice_record.uid if b.voice_record else None,
                  tuple((s.record.uid, s.text) for s in b.segs)) for b in doc.boxes)


def _ownership(doc, bundle):
    active = [r for r in doc.records if r.uid not in doc.removed_records]
    tags = {r.uid for r in active if getattr(r, "_pa04_continuation", False)}
    links = [(r.uid, r._pa04_owner_uid) for r in active if hasattr(r, "_pa04_owner_uid")]
    descriptors, breakers = build_artificial_box_descriptors(doc, is_bundle=bundle)
    positions = {r.uid: i for i, r in enumerate(active)}
    if (len(tags) != len(descriptors) or len(links) != len(breakers)
            or any(type(owner) is not int or owner not in tags
                   or abs(positions[uid] - positions[owner]) != 1 for uid, owner in links)
            or any(active[d["record_idx"]] is not doc.records[d["record_idx"]]
                   for d in descriptors + breakers)):
        raise ValueError("Unsafe continuation descriptors")
    for d in descriptors:
        i = d["record_idx"]
        rec = active[i]
        if (not i or getattr(active[i-1], "_pa04_owner_uid", None) != rec.uid
                or doc.boxes[d["box_idx"]].voice_cue
                or rec.cmd_id != (6 if d["kind"] == "print" else 35)
                or getattr(rec, "_pa04_continuation", None) is not True):
            raise ValueError("Cannot restore continuation")
    if bundle and any(r.cmd_name == "print" and (len(r.args) < 2 or not r.args[0]) for r in active):
        raise ValueError("Serialization changes PRINT role")
    return tags, links, descriptors, breakers


def _simulate(doc, target, argument, bundle):
    original = _ownership(doc, bundle)
    trial = StoryDocument()
    trial.records = deepcopy(doc.records)
    trial.removed_records = set(doc.removed_records)
    trial.records[target.row].args[0] = argument
    trial._rebuild_boxes()
    if _shape(doc) != _shape(trial) or original != _ownership(trial, bundle):
        raise ValueError("Projection changed")
    projection = resolve_document_adv_state(trial)
    for index, _, uids in target.consumers:
        if original[0].intersection(uids):
            raise ValueError("Unproven continuation parent")
        for segment in projection[index].segments:
            setting = segment.get(target.command)
            if setting.source_uid != target.source_uid or setting.args != (argument,):
                raise ValueError("Unexpected source")
    return projection[target.active]


def assess_existing_adv_edit(doc, index, command, *, locked=(), clean=True,
                             trusted=True, bundle=True, policy=None):
    blocked = AdvEditAvailability
    if (not clean or type(index) is not int or type(command) is not int
            or command not in (TEXT_SIZE, CHANGE_WINDOW) or not isinstance(doc, StoryDocument)
            or not 0 <= index < len(doc.boxes)):
        return blocked("mode", "Requires story Dialogue page view")
    if not trusted:
        return blocked("trust", "Reopen the story to verify continuation ownership")
    try:
        states = resolve_document_adv_state(doc)
        setters = {s.get(command) for s in states[index].segments}
        if len(setters) != 1 or None in setters:
            return blocked("source", "Missing or mixed script source")
        source = setters.pop()
        records = doc.records
        live = [(i, r) for i, r in enumerate(records) if r.uid not in doc.removed_records]
        if (len({r.uid for r in records}) != len(records)
                or any(type(r.uid) is not int or type(r.cmd_id) is not int
                       or not isinstance(r.args, list) or any(type(a) is not str for a in r.args)
                       for r in records)):
            return blocked("identity", "Ambiguous record identity")
        row = source.row
        if not _valid(command, records[row].cmd_name, source.args):
            return blocked("invalid", "Invalid command or argument")
        boundary = None
        prints = []
        context = []
        for pos, r in live:
            if r.cmd_id in BRANCH_COMMANDS:
                return blocked("branch", "Branch path unknown")
            if pos <= row:
                continue
            if r.cmd_id == command:
                if not _valid(command, r.cmd_name, tuple(r.args)):
                    return blocked("boundary", "Invalid next setter")
                boundary = pos, r.uid, tuple(r.args)
                break
            context.append(r.cmd_id)
            if r.cmd_id in (6, 35) or r.cmd_name in ("print", "tag"):
                if r.cmd_id != 6 or r.cmd_name != "print" or len(r.args) < 2:
                    return blocked("role", "Unverified dialogue command")
                prints.append(r)
        consumers = []
        owners = []
        protected = []
        for i in range(source.first_box, source.last_box + 1):
            box = doc.boxes[i]
            if not box.segs or any(s.unresolved or s.branch or s.get(command) != source
                                   for s in states[i].segments):
                return blocked("mixed", f"Partial or mixed coverage at box #{i+1}")
            consumers.append((i, box.uid, tuple(s.uid for s in states[i].segments)))
            owners.extend(s.record for s in box.segs)
            if i in locked:
                protected.append(i)
        if protected:
            return blocked("lock", f"Box #{protected[0]+1} locked ({len(protected)} locked)")
        if any(len({s.uid for s in state.segments}) != len(state.segments) for state in states.values()):
            return blocked("identity", "Duplicate segment identity")
        if not prints or len(prints) != len(owners) or any(a is not b for a, b in zip(prints, owners)):
            return blocked("coverage", "Incomplete PRINT coverage")
        if any(getattr(r, "_pa04_continuation", False) for r in prints):
            return blocked("continuation", "Continuation group cannot be verified")
        fields = tuple(tuple((x.cmd_id, x.args) for x in s.settings if x.cmd_id != command)
                       for i, _, _ in consumers for s in states[i].segments)
        target = AdvEditTarget(index, doc.boxes[index].uid, source.source_uid, row,
                               command, source.args, source.value, boundary, tuple(consumers),
                               (bundle, tuple(context), fields, boundary and boundary[-1]))
        permitted = QUALIFIED_TRANSITIONS if policy is None else policy
        choices = tuple(v for v in (SIZES if command == TEXT_SIZE else WINDOW_NAMES)
                        if v != source.value and target.transition(v) in permitted)
        _ownership(doc, bundle)
        if not choices:
            return blocked("unverified", "No replacement verified in game", target)
        _simulate(doc, target, source.args[0], bundle)
        return AdvEditAvailability("ok", "", target, choices)
    except (IndexError, KeyError, AttributeError, TypeError, ValueError):
        return blocked("unsafe", "Continuation group or record ownership cannot be verified")


def replay_matches(doc, delta, reverse):
    """Validate the stored one-token change and current structural ownership."""
    lifetime, target, argument = delta.native_adv
    if getattr(doc, "_adv_lifetime", None) is not lifetime or lifetime is None:
        return False
    if (delta.old_removed_records != delta.new_removed_records
            or len(delta.old_records) != len(delta.new_records)
            or type(argument) is not str or not argument.isascii() or not argument.isdecimal()
            or len(argument) > 2 or str(int(argument)) != argument
            or int(argument) not in (SIZES if target.command == TEXT_SIZE else WINDOW_NAMES)
            or int(argument) == target.value):
        return False
    for i, (old, new) in enumerate(zip(delta.old_records, delta.new_records)):
        if i != target.row:
            if vars(old) != vars(new):
                return False
        elif (vars(new) != dict(vars(old), args=[argument]) or old.uid != target.source_uid
              or old.cmd_id != target.command or tuple(old.args) != target.args):
            return False
    expected = delta.new_records if reverse else delta.old_records
    active = [r for r in expected if r.uid not in delta.old_removed_records]
    if [(r.uid, r.cmd_id, r.cmd_name) for r in active] != [
            (r.uid, r.cmd_id, r.cmd_name) for r in doc.records if r.uid not in doc.removed_records]:
        return False
    return all(i < len(doc.boxes) and doc.boxes[i].uid == uid
               and tuple(s.record.uid for s in doc.boxes[i].segs) == segs
               for i, uid, segs in target.consumers)


def plan_existing_adv_edit(doc, index, command, value, *, token=(), **facts):
    available = assess_existing_adv_edit(doc, index, command, **facts)
    if available.reason:
        return available
    if type(value) is not int or value not in available.choices:
        return AdvEditAvailability("value", "Choose a different verified value")
    try:
        projected = _simulate(doc, available.target, str(value), facts.get("bundle", True))
    except (IndexError, KeyError, AttributeError, TypeError, ValueError):
        return AdvEditAvailability("unsafe", "Cannot preserve dialogue and continuation ownership")
    return AdvEditProposal(available.target, token, value, str(value), projected)
