"""Detached planning and replay checks for native story setters."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass

from .adv_commands import (BRANCH_COMMANDS, CHANGE_WINDOW, TEXT_SIZE, TRACKED, WINDOW_NAMES,
                           BoxAdvState, _parse, resolve_document_adv_state)
from .continuation_box import build_artificial_box_descriptors
from .story_ast import Record, StoryDocument

SIZES = (18, 20, 23, 28, 30, 32, 38, 40, 45, 50, 60)  # Picker presets
SIZE_RANGE = range(4, 101)


def _values(command):
    if command == TEXT_SIZE:
        return SIZE_RANGE
    return WINDOW_NAMES if command == CHANGE_WINDOW else ()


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


@dataclass(frozen=True)
class LocalAdvTarget:
    active: int
    active_uid: int
    segments: tuple
    command: int
    value: int
    source_uid: int | None
    restore_argument: str
    gaps: tuple
    omission: str
    bundle: bool

    @property
    def shared(self):
        return False

    @property
    def insert_before_idx(self):
        return self.gaps[0][0]

    @property
    def restore_before_idx(self):
        return self.gaps[1][0] if len(self.gaps) == 2 else None


@dataclass(frozen=True)
class AdvEditAvailability:
    code: str
    reason: str
    target: AdvEditTarget | LocalAdvTarget | None = None
    choices: tuple = ()
    local: AdvEditAvailability | None = None
    shared: AdvEditAvailability | None = None
    reach: tuple = ()


@dataclass(frozen=True)
class AdvEditProposal:
    target: AdvEditTarget | LocalAdvTarget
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
    """Classify serialized differences, independent of editor record identities."""
    def remainder(rows):
        return [row[1:] for row in rows
                if not (type(row[1]) is int and row[1] in (TEXT_SIZE, CHANGE_WINDOW)
                        and isinstance(row[2], str) and _valid(row[1], row[2], row[4]))]

    return (bool(before) and [r[1:] for r in before] != [r[1:] for r in after]
            and remainder(before) == remainder(after))


def effective_value(state, command):
    if (command not in (TEXT_SIZE, CHANGE_WINDOW) or not state.segments
            or any(s.unresolved or s.branch for s in state.segments)):
        return None
    source = state.segments[0].get(command)
    if any(s.get(command) != source for s in state.segments):
        return None
    return source.value if source else (23 if command == TEXT_SIZE else 1)


def saved_box_effective_values(doc):
    return tuple((state.segments[0].uid, effective_value(state, TEXT_SIZE),
                  effective_value(state, CHANGE_WINDOW))
                 for state in resolve_document_adv_state(doc).values() if state.segments)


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
                   or abs(positions[uid] - positions[owner]) != 1 for uid, owner in links)):
        raise ValueError("Unsafe continuation descriptors")

    def active_record(item):
        idx = item["record_idx"]
        if type(idx) is not int or not 0 <= idx < len(doc.records):
            raise ValueError("Unsafe continuation descriptors")
        rec = doc.records[idx]
        pos = positions.get(rec.uid)
        if pos is None or active[pos] is not rec:
            raise ValueError("Unsafe continuation descriptors")
        return pos, rec

    for breaker in breakers:
        active_record(breaker)
    for d in descriptors:
        pos, rec = active_record(d)
        if (not pos or getattr(active[pos - 1], "_pa04_owner_uid", None) != rec.uid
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
                             trusted=True, bundle=True):
    blocked = AdvEditAvailability
    if (not clean or type(index) is not int or type(command) is not int
            or command not in (TEXT_SIZE, CHANGE_WINDOW) or not isinstance(doc, StoryDocument)
            or not 0 <= index < len(doc.boxes)):
        return blocked("mode", "Requires story Dialogue page view")
    if any(r.ambiguous_v2 for r in doc.records if r.uid not in doc.removed_records):
        return blocked("dialect", "Specify numeric IDs for ambiguous v2 commands first")
    if not trusted:
        return blocked("trust", "Reopen the story to verify continuation ownership")
    try:
        if _continuation_near(doc, index):
            return blocked("continuation", "Cannot edit a continuation or its preceding box")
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
        target = AdvEditTarget(index, doc.boxes[index].uid, source.source_uid, row,
                               command, source.args, source.value, boundary, tuple(consumers))
        choices = tuple(v for v in _values(command) if v != source.value)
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
            or len(argument) > 3 or str(int(argument)) != argument
            or int(argument) not in _values(target.command)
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
        return AdvEditAvailability("value", "Choose a different allowed value")
    try:
        projected = _simulate(doc, available.target, str(value), facts.get("bundle", True))
    except (IndexError, KeyError, AttributeError, TypeError, ValueError):
        return AdvEditAvailability("unsafe", "Cannot preserve dialogue and continuation ownership")
    return AdvEditProposal(available.target, token, value, str(value), projected)


_UNSAFE = (IndexError, KeyError, AttributeError, TypeError, ValueError, OverflowError)


def _continuation_near(doc, index):
    return any(getattr(s.record, "_pa04_continuation", False)
               for box in doc.boxes[index:index + 2] for s in box.segs)


def _validate_records(doc):
    seen = set()
    for r in doc.records:
        if (type(r.uid) is not int or r.uid in seen or type(r.cmd_id) is not int
                or type(r.cmd_name) is not str or type(r.category) is not str
                or not isinstance(r.args, list) or any(type(a) is not str for a in r.args)):
            raise ValueError("Ambiguous record identity")
        seen.add(r.uid)
    if any(type(uid) is not int or uid not in seen for uid in doc.removed_records):
        raise ValueError("Invalid removed record")


def _local_gaps(doc, index, command):
    """Return original physical gaps with active neighbors, or a specific refusal."""
    live = [(i, r) for i, r in enumerate(doc.records) if r.uid not in doc.removed_records]
    positions = {r.uid: i for i, r in live}
    owned = set()
    for box in doc.boxes:
        if not box.segs:
            raise ValueError("Empty box")
        for seg in box.segs:
            uid = seg.record.uid
            if uid in owned or doc.records[positions[uid]] is not seg.record:
                raise ValueError("Invalid segment")
            owned.add(uid)
        voice = box.voice_record
        if voice is not None and doc.records[positions[voice.uid]] is not voice:
            raise ValueError("Invalid voice")

    span = doc._get_box_record_span
    start, end, _ = span(doc.boxes[index])
    lower = span(doc.boxes[index - 1])[1] + 1 if index else 0
    last = index + 1 == len(doc.boxes)
    upper = len(doc.records) if last else span(doc.boxes[index + 1])[0]
    if not lower <= start <= end < upper:
        raise ValueError("Overlapping box spans")
    if any(r.cmd_id in BRANCH_COMMANDS for pos, r in live if pos < upper):
        return AdvEditAvailability("branch", "Branch path unknown")

    def visible(r):
        return r.cmd_id == 41 and len(r.args) == 1 and r.args[0].lower() == "true"

    def gap(pos):
        prev = next((r for i, r in reversed(live) if i < pos), None)
        following = next((r for i, r in live if i >= pos), None)
        if prev and following and (getattr(prev, "_pa04_owner_uid", None) == following.uid
                                   or getattr(following, "_pa04_owner_uid", None) == prev.uid):
            raise ValueError("Split continuation")
        return pos, prev.uid if prev else None, following.uid if following else None

    lead = start
    for pos, r in reversed(live):
        if pos >= start:
            continue
        if pos < lower or r.cmd_id == 10:
            break
        if visible(r):
            lead = pos
            break
    gaps = (gap(lead),)
    if last:
        return gaps, "eof"
    following = [(pos, r) for pos, r in live if end < pos < upper]
    for _, r in following:
        if r.cmd_id == command:
            if not _valid(command, r.cmd_name, tuple(r.args)):
                return AdvEditAvailability("boundary", "Invalid next setter")
            return gaps, "reset"
    after = next((pos + 1 for pos, r in following if r.cmd_id == 10), end + 1)
    restore = next((pos for pos, r in following if pos >= after and visible(r)), upper)
    return gaps + (gap(restore),), ""


def _override_specs(doc, target, argument, *, preview):
    used = {r.uid for r in doc.records}
    result = []
    temporary = min(used | {0}) - 1
    for (pos, prev, following), arg in zip(target.gaps, (argument, target.restore_argument)):
        command = target.command
        name = f"cmd_{command}"
        if preview:
            uid = temporary
            temporary -= 1
        else:
            uid = Record(command, name, [arg]).uid
            while uid in used:
                uid = Record(command, name, [arg]).uid
        used.add(uid)
        result.append((pos, uid, command, name, "Other", arg, prev, following))
    return tuple(result)


def _splice(records, specs):
    result = list(records)
    for pos, uid, command, name, category, arg, _, _ in reversed(specs):
        result.insert(pos, Record(command, name, [arg], category, uid=uid))
    return result


def _detached(records, removed):
    trial = StoryDocument()
    trial.records = deepcopy(records)
    trial.removed_records = set(removed)
    trial._rebuild_boxes()
    return trial


def _semantic(setting, command, edited):
    if command == edited:
        if setting is None:
            return 23 if command == TEXT_SIZE else 1
        if setting.value is not None:
            return setting.value
    return None if setting is None else (setting.source_uid, setting.args, setting.value)


def _prove_override(doc, trial, target, specs):
    if _shape(doc) != _shape(trial):
        raise ValueError("Dialogue or voice changed")
    tags, links, boxes, breakers = _ownership(doc, target.bundle)

    def shifted(items):
        return [dict(d, record_idx=d["record_idx"] + sum(s[0] <= d["record_idx"] for s in specs))
                for d in items]

    if _ownership(trial, target.bundle) != (tags, links, shifted(boxes), shifted(breakers)):
        raise ValueError("Continuation ownership changed")
    before = resolve_document_adv_state(doc)
    after = resolve_document_adv_state(trial)
    for i, state in before.items():
        for old, new in zip(state.segments, after[i].segments, strict=True):
            if (old.uid, old.branch, old.unresolved) != (new.uid, new.branch, new.unresolved):
                raise ValueError("Segment changed")
            for cmd in TRACKED:
                current = new.get(cmd)
                if i == target.active and cmd == target.command:
                    if (current is None or current.source_uid != specs[0][1]
                            or current.args != (specs[0][5],)):
                        raise ValueError("Setter shadowed")
                elif _semantic(old.get(cmd), cmd, target.command) != _semantic(current, cmd, target.command):
                    raise ValueError("Unexpected command change")
    return after[target.active]


def _simulate_local_override(doc, target, argument, *, preview=True):
    specs = _override_specs(doc, target, argument, preview=preview)
    trial = _detached(_splice(doc.records, specs), doc.removed_records)
    return specs, trial, _prove_override(doc, trial, target, specs)


def _local_candidate(doc, index, command, *, locked=(), clean=True, trusted=True, bundle=True):
    blocked = AdvEditAvailability
    if (not clean or not isinstance(doc, StoryDocument) or type(index) is not int
            or not 0 <= index < len(doc.boxes) or type(command) is not int
            or command not in (TEXT_SIZE, CHANGE_WINDOW)):
        return blocked("mode", "Requires story Dialogue page view")
    if any(r.ambiguous_v2 for r in doc.records if r.uid not in doc.removed_records):
        return blocked("dialect", "Specify numeric IDs for ambiguous v2 commands first")
    if not trusted:
        return blocked("trust", "Reopen the story to verify continuation ownership")
    if _continuation_near(doc, index):
        return blocked("continuation", "Cannot edit a continuation or its preceding box")
    if index in locked:
        return blocked("lock", f"Box #{index + 1} locked")
    _validate_records(doc)
    box = doc.boxes[index]
    if not box.segs or any(s.record.cmd_id != 6 or s.record.cmd_name != "print"
                           or len(s.record.args) < 2 for s in box.segs):
        return blocked("role", "Requires a verified dialogue PRINT")
    state = resolve_document_adv_state(doc)[index]
    if any(s.branch for s in state.segments):
        return blocked("branch", "Branch path unknown")
    if any(s.unresolved for s in state.segments):
        return blocked("identity", "Ambiguous segment identity")
    sources = {s.get(command) for s in state.segments}
    if len(sources) != 1:
        return blocked("mixed", "Mixed script sources")
    source = sources.pop()
    if source:
        record = doc.records[source.row]
        if (record.uid != source.source_uid or record.cmd_id != command or tuple(record.args) != source.args
                or source.value is None or not _valid(command, record.cmd_name, source.args)):
            return blocked("invalid", "Invalid command or argument")
        if source.first_box == source.last_box:
            return blocked("dedicated", "Edit the existing single-box setter")
        value, restore = source.value, source.args[0]
    else:
        value = 23 if command == TEXT_SIZE else 1
        restore = str(value)
    result = _local_gaps(doc, index, command)
    if isinstance(result, AdvEditAvailability):
        return result
    gaps, omission = result
    target = LocalAdvTarget(index, box.uid, tuple(s.uid for s in state.segments), command,
                            value, source.source_uid if source else None, restore, gaps, omission, bundle)
    return blocked("ok", "", target, tuple(v for v in _values(command) if v != value))


def assess_local_adv_override(doc, index, command, *, locked=(), clean=True, trusted=True, bundle=True):
    try:
        info = _local_candidate(doc, index, command, locked=locked, clean=clean,
                                trusted=trusted, bundle=bundle)
        if info.choices:
            _simulate_local_override(doc, info.target, str(info.choices[0]))
        return info
    except _UNSAFE:
        return AdvEditAvailability("unsafe", "Cannot isolate this box safely")


def plan_local_adv_override(doc, index, command, value, *, token=(), **facts):
    try:
        info = _local_candidate(doc, index, command, **facts)
        if info.reason:
            return info
        if type(value) is not int or value not in info.choices:
            return AdvEditAvailability("value", "Choose a different allowed value")
        _, _, projected = _simulate_local_override(doc, info.target, str(value))
        return AdvEditProposal(info.target, token, value, str(value), projected)
    except _UNSAFE:
        return AdvEditAvailability("unsafe", "Cannot isolate this box safely")


def assess_adv_scopes(doc, index, command, **facts):
    """Derive reach even if a sibling lock or a later branch blocks replacement."""
    local = assess_local_adv_override(doc, index, command, **facts)
    if local.code == "dedicated":
        return assess_existing_adv_edit(doc, index, command, **facts)
    if local.code in ("mode", "trust", "continuation", "lock", "identity", "role", "mixed", "invalid"):
        return local
    try:
        state = resolve_document_adv_state(doc)[index]
        sources = {s.get(command) for s in state.segments}
        source = sources.pop() if len(sources) == 1 else None
        if not source or source.first_box == source.last_box:
            return local
        shared = assess_existing_adv_edit(doc, index, command, **facts)
        preferred = local if local.choices else shared
        reason = "" if preferred.choices else f"This box only · {local.reason}\nShared · {shared.reason}"
        return AdvEditAvailability(preferred.code, reason, preferred.target, preferred.choices,
                                   local, shared, (source.first_box, source.last_box))
    except _UNSAFE:
        return AdvEditAvailability("unsafe", "Cannot verify command scope")


def prepare_local_override(doc, proposal):
    """Allocate permanent IDs only after the host has revalidated the preview."""
    specs, trial, _ = _simulate_local_override(doc, proposal.target, proposal.argument, preview=False)
    live = [r.uid for r in trial.records if r.uid not in trial.removed_records]
    positions = {uid: i for i, uid in enumerate(live)}
    for _pos, uid, *_fields, prev_uid, next_uid in specs:
        pos = positions.get(uid)
        if (pos is None or (live[pos - 1] if pos else None) != prev_uid
                or (live[pos + 1] if pos + 1 < len(live) else None) != next_uid):
            raise ValueError("Stale local override gap")
    return specs, trial.records


def valid_native_payload(delta):
    """Keep native operations unambiguous, including the Step 2 triple."""
    if (delta.native_adv is None) == (delta.native_adv_override is None):
        return False
    local = delta.native_adv_override is not None
    payload = delta.native_adv_override if local else delta.native_adv
    if not isinstance(payload, tuple) or len(payload) != 3 or payload[0] is None:
        return False
    _, target, data = payload
    if (not isinstance(target, (AdvEditTarget, LocalAdvTarget))
            or type(target.command) is not int or type(target.value) is not int
            or type(target.active) is not int or target.active < 0 or type(target.active_uid) is not int):
        return False
    if local:
        if (not isinstance(target, LocalAdvTarget) or not isinstance(data, tuple)
                or not isinstance(target.gaps, tuple) or len(data) != len(target.gaps)
                or not isinstance(target.segments, tuple) or not target.segments
                or target.segments[0] != target.active_uid or type(target.bundle) is not bool
                or any(type(uid) is not int for uid in target.segments)
                or target.omission not in ("", "eof", "reset")
                or len(data) != (1 if target.omission else 2)
                or type(target.restore_argument) is not str
                or _parse(target.command, (target.restore_argument,)) != target.value):
            return False
        for i, spec in enumerate(data):
            if not isinstance(spec, tuple) or len(spec) != 8:
                return False
            pos, uid, cmd, name, category, arg, prev, following = spec
            if (type(pos) is not int or not 0 <= pos <= len(delta.old_records)
                    or (i and pos <= data[i-1][0]) or type(uid) is not int or type(cmd) is not int
                    or any(x is not None and type(x) is not int for x in (prev, following))
                    or (pos, prev, following) != target.gaps[i] or type(arg) is not str
                    or (cmd, name, category) != (target.command, f"cmd_{target.command}", "Other")
                    or (i and arg != target.restore_argument)):
                return False
        ids = {spec[1] for spec in data}
        if (len(ids) != len(data) or any(r.uid in ids for r in delta.old_records)
                or delta.old_removed_records != delta.new_removed_records
                or ids.intersection(delta.old_removed_records)
                or [vars(r) for r in _splice(delta.old_records, data)] != [vars(r) for r in delta.new_records]):
            return False
        argument = data[0][5]
    elif isinstance(target, AdvEditTarget):
        argument = data
    else:
        return False
    return (type(argument) is str and 1 <= len(argument) <= 3 and argument.isascii()
            and argument.isdecimal() and str(int(argument)) == argument
            and int(argument) in _values(target.command) and int(argument) != target.value)


def _same_structure(live, expected, protected, removed):
    """Permit intervening dialogue text only outside the target."""
    if len(live) != len(expected):
        return False
    for now, old in zip(live, expected):
        if vars(now) == vars(old):
            continue
        slot = {(6, "print"): 1, (35, "tag"): 0}.get((old.cmd_id, old.cmd_name))
        if (slot is None or old.uid in protected or old.uid in removed
                or min(len(now.args), len(old.args)) <= slot):
            return False
        args = old.args.copy()
        args[slot] = now.args[slot]
        if vars(now) != dict(vars(old), args=args):
            return False
    return True


def replay_local_override_matches(doc, delta, reverse):
    """Prove both recorded and live splices without replacing unrelated live data."""
    try:
        if not valid_native_payload(delta) or delta.native_adv_override is None:
            return False
        lifetime, target, specs = delta.native_adv_override
        if (getattr(doc, "_adv_lifetime", None) is not lifetime
                or doc.removed_records != delta.old_removed_records
                or delta.old_removed_records != delta.new_removed_records):
            return False
        _validate_records(doc)
        expected = delta.new_records if reverse else delta.old_records
        if not _same_structure(doc.records, expected, target.segments, doc.removed_records):
            return False
        residual = local_override_records(doc, specs, reverse=True) if reverse else doc.records
        if not _same_structure(residual, delta.old_records, target.segments, doc.removed_records):
            return False
        before = _detached(residual, doc.removed_records)
        info = _local_candidate(before, target.active, target.command, bundle=target.bundle)
        if info.target != target:
            return False
        after = _detached(_splice(residual, specs), doc.removed_records)
        _validate_records(after)
        _prove_override(before, after, target, specs)
        return _shape(doc) == _shape(after if reverse else before)
    except _UNSAFE:
        return False


def local_override_records(doc, specs, reverse=False):
    """Return the proposed list, retaining every surviving live Record object."""
    if not reverse:
        return _splice(doc.records, specs)
    records = list(doc.records)
    for offset in reversed(range(len(specs))):
        pos, uid = specs[offset][:2]
        if records.pop(pos + offset).uid != uid:
            raise ValueError("Inserted record moved")
    return records


def local_result_matches(doc, delta, reverse, original_shape):
    expected = delta.old_records if reverse else delta.new_records
    target = delta.native_adv_override[1]
    return (doc.removed_records == delta.old_removed_records and _shape(doc) == original_shape
            and _same_structure(doc.records, expected, target.segments, doc.removed_records))
