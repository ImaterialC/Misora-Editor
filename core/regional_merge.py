"""Review Global and local fields before transferring onto a pinned JP scaffold."""
from __future__ import annotations

import json
import os
import tempfile
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from . import bundle_integrity as integrity, global_reference, lipsync_others
from . import regional_integrity as regional, story_config as config, story_worker as worker
from . import voice_evidence
from .installed_bundles import hazards, inspect_file, opened, read, structural_warnings
from .story_family import ADV, MOVIE
from .story_files import ensure_safe_directory, write_bytes_atomic
from .translation_inspector import Ledger, _content_signature, classify, japanese

# Scan ships independently. Stage 3 review is opt-in until alignment sign-off.
# The preview switch never authorizes replacement of an installed bundle.
PREVIEW_ENABLED = os.getenv("MISORA_MERGE_PREVIEW") == "1"
INSTALL_ENABLED = False
RULES = "regional-merge-1"


@dataclass(frozen=True)
class Preview:
    ledger: bytes
    review: bytes
    blocked: tuple[str, ...]
    remaining: tuple[str, ...]
    audio: tuple[str, ...]

    def display(self):
        data = worker.decode(self.ledger)
        lines = [data["summary"], *data["details"], *self.blocked, *self.audio,
                 f"Needs translation: {len(self.remaining)}",
                 "Export review.json to supply missing translations or unvoiced mappings."]
        for source, note in data["declared"].items():
            lines.append(f"User-declared · {source}: {note}")
        for row in data["rows"]:
            lines.append(f"\n{row['key']}  {row['cues']}  {row['context']}")
            for entry in row["sources"]:
                lines.append(f"  {entry['from']} {entry['key']} → {entry['text']!r}")
            lines.extend((f"  JP → {row['jp']!r}", f"  {row['chosen']} → {row['output']!r}"))
        for src, fields in data["sequences"].items():
            lines.append(f"\n{src} · original order")
            lines.extend(f"{s['key']} {s['cues']} {s['context']} {s['text']!r}" for s in fields)
        return "\n".join(lines)


def _current(audit, row):
    item = row.item
    candidates = audit.candidates(ids={item.sid}, families=(item.family,))
    if (audit.read_only or audit.cancelled or item not in candidates or item.misnamed
            or item.catalog_error or not row.sha or not row.cdn_sha or not item.source
            or not item.source.listed or not item.source.md5 or not item.source.version):
        raise ValueError("Need a current installed path and verified JP manifest. Scan again.")
    view = inspect_file(item, item.path, audit.registry, expected=row.sha)
    jp = audit.pristine(item)
    if jp.sha != row.cdn_sha:
        raise ValueError("JP source changed. Scan again.")
    return view, jp


def can_compare(row):
    return bool(row.sha and row.cdn_sha and not row.item.misnamed
                and not row.item.catalog_error and not row.reason.startswith("PARSE_ERROR"))


def compare_with_jp(audit, row):
    """Read-only field comparison. No proposed replacements or draft construction."""
    view, jp = _current(audit, row)
    mapping = regional.align(row.item.family, view, jp)
    matched = {slot.key for slot in mapping.values()}
    lines = [str(row.item.relative), row.reason, *row.audio_unverified,
             "Unmatched fields require review. Counts alone cannot prove omissions."]
    if row.item.global_sha and not PREVIEW_ENABLED:
        lines.append("Merge preview is opt-in (MISORA_MERGE_PREVIEW=1). Installation is disabled.")

    def describe(slot):
        return f"{slot.key} {slot.context} {', '.join(slot.cues)} {slot.text!r}"

    for slot in view.slots:
        target = mapping.get(slot.key)
        lines.append(f"\nLocal  {describe(slot)}")
        lines.append(f"JP     {describe(target)}" if target else "JP     No proven match")
    for slot in jp.slots:
        if slot.key not in matched:
            lines.append(f"\nUnmatched JP  {describe(slot)}")
    return "\n".join(lines)


def _value(slot):
    return slot.text if slot.placeholder is None else slot.placeholder


def _variables(text):
    return [m[0] for m in worker.TOKEN.finditer(text) if m[0].startswith(("{", "%", "[[G_"))]


def _field(slot):
    return dict(key=slot.key, text=_value(slot), role=slot.role, box=slot.box,
                segment=slot.segment, cues=slot.cues, context=slot.context,
                metadata=slot.metadata, control=slot.control, placeholder=slot.placeholder)


def _review(raw, binding):
    if raw is None:
        return dict(binding=binding, mappings={}, translations={}, choices={}, attribution={})
    doc = worker.decode(raw)
    if (set(doc) != {"binding", "mappings", "translations", "choices", "attribution"} or doc["binding"] != binding
            or any(not isinstance(doc[k], dict) or not all(isinstance(v, str) for v in doc[k].values())
                   for k in ("mappings", "translations", "choices", "attribution"))):
        raise ValueError("Invalid or outdated review.json")
    return doc


def _map(family, label, source, jp, review, used_review, issues):
    mapping = regional.align(family, source, jp)
    targets = {s.key: s for s in jp.slots}
    used = {s.key for s in mapping.values()}
    for s in source.slots:
        if s.key in mapping:
            continue
        field = f"{label}/{s.key}"
        choice = used_review[field] = review.get(field, "")
        if not choice:
            issues.append(f"{field}: no safe destination. Keep original.")
            continue
        t = targets.get(choice)
        if (family is not ADV or not t or choice in used or s.continuation or t.continuation
                or (s.role, s.context, s.cues) != (t.role, t.context, t.cues)
                or s.cues or s.role not in ("dialogue", "label", "narration")):
            raise ValueError(f"{field}: incompatible or ambiguous mapping")
        used.add(choice)
        mapping[s.key] = t
    if family is ADV:
        if source.voices and jp.voices and set(source.voices).isdisjoint(jp.voices):
            issues.append(f"{label}: no common cue IDs. Manual comparison required.")
        indices = [mapping[s.key].index for s in source.slots if s.key in mapping]
        if indices != sorted(indices):
            issues.append(f"{label}: reordered commands")
        records = defaultdict(set)
        for s in source.slots:
            if s.key in mapping:
                records[s.index].add(mapping[s.key].index)
        if any(len(v) != 1 for v in records.values()):
            issues.append(f"{label}: speaker and dialogue separated")
    return mapping


def _select(target, entries, review, used, issues, repair=False):
    key, jp = target.key, _value(target)
    base = next((s for name, s in entries if name == "Global"), None)
    edits = {}
    deletion = False
    for name, s in entries:
        if s.metadata != target.metadata:
            issues.append(f"{name}/{s.key}: timing or typed metadata differs")
        if s.placeholder != target.placeholder and not (
                base and s.placeholder is not None and not s.placeholder.strip()
                and base.placeholder is None and target.placeholder is None):
            issues.append(f"{name}/{s.key}: placeholder conflict")
        text = _value(s)
        if name == "Global" or (base and _value(base) == text):
            continue
        if base and not text.strip() and _value(base).strip():
            deletion = True
            continue
        if base and japanese(text) and not japanese(_value(base)):
            issues.append(f"{name}/{s.key}: possible JP regression. Review Global first.")
        if text != jp or base:
            edits.setdefault(text, name)
    text, name = next(iter(edits.items()), (_value(base), "Global") if base else (jp, "JP"))
    if len(edits) > 1 or deletion:
        # Only actual source values may resolve a conflict. A blank requires explicit recovery.
        allowed = {source: value for value, source in edits.items()}
        if deletion and not edits:
            allowed["Global"] = _value(base)
        choice = used["choices"][key] = review["choices"].get(key, "")
        if choice not in allowed:
            issues.append(f"{key}: conflicting edits or deletion. Choose {list(allowed)} or keep installed.")
        else:
            name, text = choice, allowed[choice]
    if (repair and base and not deletion and not edits and not text.strip()
            and target.placeholder is None and japanese(jp)):
        name, text = "JP", jp
    if (not text.strip()) != (not jp.strip()) or _variables(text) != _variables(jp):
        issues.append(f"{key}: incompatible blank or variable placeholders")
    # Exact JP copies in partial files are missing work even when identical to Global.
    if not edits and not deletion and text == jp and japanese(text) and target.placeholder is None:
        replacement = used["translations"][key] = review["translations"].get(key, "")
        if replacement:
            if (not replacement.strip() or japanese(replacement) or any(hazards(replacement))
                    or "\0" in replacement or worker.JUNK.search(replacement)
                    or worker.TOKEN.findall(replacement) != worker.TOKEN.findall(jp)):
                raise ValueError(f"Unsafe translation for {key}")
            text, name = replacement, "Reviewed"
    return dict(**_field(target), jp=jp, output=text, chosen=name,
                sources=[{"from": n, **_field(s)} for n, s in entries])


def preview_merge(audit, row, review=None, *, verified=None):
    item = row.item
    if verified is None:
        view, jp = _current(audit, row)
        siblings, base = regional.variants(item, view, audit.registry, audit)
    else:
        view, jp, base = verified
        siblings = ()
    if not base:
        raise ValueError("A verified Global source is required")
    sources = {"Installed": view, **{f"Variant{i}": v for i, (_, v) in enumerate(siblings, 1)},
               "Global": base}
    from .story_launcher import _app_version

    inputs = dict(rules=RULES, version=_app_version(), path=str(item.path), target=str(item.path),
                  siblings=[str(p) for p, _ in siblings], jp=str(item.source.path),
                  jp_sha=jp.sha, truth=item.source.version, manifest=item.source.signature,
                  catalog=global_reference.CATALOG_SHA, reference=str(global_reference.reference_path(item)),
                  hashes={k: v.sha for k, v in sources.items()},
                  registry=_content_signature(audit.registry), backups=str(audit.backups))
    inputs["banks"] = {}
    cues = jp.voices if verified is None else tuple(v for v in jp.voices if v not in view.voices)
    audio = (voice_evidence.check(audit, item, cues, full=True, evidence=inputs["banks"])
             if item.family is ADV and cues else ())
    inputs["audio"] = audio
    binding = worker.digest(worker.encode(inputs))
    decisions = _review(review, binding)
    attribution = {name: decisions["attribution"].get(name, "") for name in sources if name != "Global"}
    if (decisions["attribution"].keys() - attribution.keys()
            or any(len(note) > 256 or (note and not note.isprintable()) for note in attribution.values())):
        raise ValueError("Use short, single-line attribution for local sources only")
    used = dict(binding=binding, mappings={}, translations={}, choices={}, attribution=attribution)
    issues = list(jp.warnings)
    donors = defaultdict(list)
    mappings = {}
    if len(set(jp.voices)) != len(jp.voices):
        issues.append("Repeated JP cue IDs. Verify each occurrence before transfer.")
    for label, src in sources.items():
        if len(set(src.voices)) != len(src.voices):
            issues.append(f"{label}: repeated cue IDs")
        if src.hazards or src.warnings or any(s.continuation for s in src.slots):
            issues.append(f"{label}: unsafe content, commands or PA-04 continuations")
        if src.inactive != jp.inactive:
            issues.append(f"{label}: disabled rows would change")
        if label != "Global" and not any(not src.differences(ref) for ref in (base, jp)):
            issues.append(f"{label}: unverified non-text changes")
        mapping = _map(item.family, label, src, jp, decisions["mappings"], used["mappings"], issues)
        mappings[label] = mapping
        for s in src.slots:
            if s.key in mapping:
                donors[mapping[s.key].key].append((label, s))
    for label, src in sources.items():
        if label == "Global":
            continue
        for key, original in regional.align(item.family, src, base).items():
            if mappings[label].get(key) != mappings["Global"].get(original.key):
                issues.append(f"{label}/{key}: inconsistent destination for Global/{original.key}")
    rows = [_select(t, donors[t.key], decisions, used, issues, verified is not None)
            for t in jp.slots]
    if any(value and key not in used[k] for k in ("mappings", "translations", "choices")
           for key, value in decisions[k].items()):
        raise ValueError("Review attempts to change protected or unknown fields")
    remaining = tuple(r["key"] for r in rows if r["placeholder"] is None and japanese(r["output"]))
    comparison = regional.compare(audit, item, view, jp, classify(item, view, jp))
    declared = {k: v for k, v in attribution.items() if v}
    ledger = dict(inputs=inputs, declared=declared, summary=comparison.summary, details=comparison.details,
                  rows=rows, sequences={k: [_field(s) for s in v.slots] for k, v in sources.items()},
                  blocked=issues, remaining=remaining)
    if audit.cancelled:
        raise ValueError("Cancelled")
    return Preview(worker.encode(ledger), worker.encode(used), tuple(issues), remaining, audio)


def _stage(audit, row, preview, directory):
    item = row.item
    if preview.blocked:
        raise ValueError("Resolve preservation conflicts first")
    jp = audit.pristine(item)
    if jp.sha != row.cdn_sha:
        raise ValueError("JP source changed")
    expected = {r["key"]: r["output"] for r in worker.decode(preview.ledger)["rows"]}
    return stage_values(audit, item, item.source.path, jp, expected, directory)


def stage_values(audit, item, source, jp, expected, directory, *, modified_keys=None):
    scratch = Path(directory) / item.canonical.name
    write_bytes_atomic(scratch, read(source, jp.sha)[0], overwrite=False)
    adjusted = dict(expected)
    with opened(scratch, item.family, item.sid) as loaded:
        if loaded.fingerprint.sha256 != jp.sha:
            raise ValueError("Staged source changed")
        doc = loaded.doc
        slot_by_uid_arg = {}
        source_by_slot = {}
        mod_set = set(modified_keys) if modified_keys is not None else None
        for slot in jp.slots:
            text = adjusted[slot.key]
            original_text = _value(slot)
            if item.family is ADV and slot.role in ("dialogue", "narration"):
                rec = doc.records[slot.index]
                slot_by_uid_arg[rec.uid, slot.arg] = slot.key
            if text == original_text:
                continue
            if item.family is ADV:
                rec = doc.records[slot.index]
                rec.args[slot.arg] = text
                if slot.role in ("dialogue", "narration") and (mod_set is None or slot.key in mod_set):
                    source_by_slot[rec.uid, slot.arg] = original_text
            elif item.family is MOVIE:
                doc.set_row_text(slot.index, text)
            else:
                line = doc.all_records[slot.index]
                if not line.is_translatable or lipsync_others.is_placeholder_lines(text):
                    raise ValueError(f"Protected LipSync row {slot.key}")
                line.lines = text
        if item.family is ADV and source_by_slot:
            from .story_qc import glued_adv_boundaries
            for _, left, i, right, j, _ in glued_adv_boundaries(doc, source_by_slot):
                if (left.uid, i) in source_by_slot:
                    left.args[i] += " "
                    key = slot_by_uid_arg.get((left.uid, i))
                    if key is not None:
                        adjusted[key] = left.args[i]
                else:
                    right.args[j] = " " + right.args[j]
                    key = slot_by_uid_arg.get((right.uid, j))
                    if key is not None:
                        adjusted[key] = right.args[j]
        integrity._save(loaded, doc, item.family, scratch, jp.sha)
    staged = inspect_file(item, scratch)
    if (staged.differences(jp) or staged.voices != jp.voices or staged.inactive != jp.inactive
            or staged.hazards or structural_warnings(staged, jp) or {s.key: _value(s) for s in staged.slots} != adjusted
            or len(adjusted) != len(staged.slots)):
        raise ValueError("Draft failed JP structure or text preservation check")
    result = classify(item, staged, jp)
    comparison = regional.compare(audit, item, staged, jp, result)
    report = dict(summary=comparison.summary, details=comparison.details,
                  audio_unverified=comparison.audio_unverified,
                  findings=[asdict(f) for f in result.findings], sha=staged.sha)
    return read(scratch, staged.sha)[0], report


def _recheck(audit, row, preview):
    if preview_merge(audit, row, preview.review) != preview:
        raise ValueError("Inputs or review changed. Preview again.")


def _pretty(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2).encode()


def export_merge(audit, row, preview):
    _recheck(audit, row, preview)
    directory = ensure_safe_directory(audit.backups / "regional_merge" / integrity._tag())
    data = worker.decode(preview.ledger)
    write_bytes_atomic(directory / "comparison.json", _pretty(data), overwrite=False)
    write_bytes_atomic(directory / "review.json", _pretty(worker.decode(preview.review)), overwrite=False)
    missing = [dict(r, needs_mapping=bool(preview.blocked and not r["sources"]))
               for r in data["rows"] if r["key"] in preview.remaining]
    write_bytes_atomic(directory / "missing.json", _pretty(missing), overwrite=False)
    if not preview.blocked:
        with tempfile.TemporaryDirectory(dir=directory) as work:
            raw, report = _stage(audit, row, preview, work)
            _recheck(audit, row, preview)
            write_bytes_atomic(directory / "validation.json", _pretty(report), overwrite=False)
            write_bytes_atomic(directory / row.item.canonical.name, raw, overwrite=False)
    return directory


def load_review(path):
    return worker.encode(worker.read(config.checked(Path(path))))


def _single(audit, row):
    item = row.item
    if not INSTALL_ENABLED:
        raise ValueError("Installation disabled pending preservation, rollback and playback sign-off")
    if (audit.cancelled or audit.read_only or item.duplicate or item.misnamed
            or item not in audit.candidates(ids={item.sid}, families=(item.family,))
            or config.checked(item.path).stat().st_nlink != 1
            or any(item.path.is_relative_to(audit.resources / folder)
                   for folder in (config.DEFAULT_OUTPUT_SUBDIR, audit.paths.output_subdir))):
        raise ValueError("Need one unchanged, unmanaged installed file")
    return read(item.path, row.sha)[0]


def _replace(audit, row, data, previous, receipt, record):
    path = row.item.path
    sha = worker.digest(data)
    Ledger(audit).invalidate(row.item.relative)
    _single(audit, row)
    if audit.cancelled:
        raise ValueError("Cancelled")
    try:
        write_bytes_atomic(path, data, expected_dest_sha256=row.sha, must_exist=True)
        inspect_file(row.item, path, audit.registry, expected=sha)
        write_bytes_atomic(receipt, worker.encode(record), overwrite=False)
    except Exception as exc:
        try:
            if read(path)[1] == sha:
                write_bytes_atomic(path, previous, expected_dest_sha256=sha, must_exist=True)
            read(path, row.sha)
        except Exception as failure:
            raise ValueError(f"Cannot verify rollback. Preserve {record['backup']}. {failure}") from exc
        raise


def apply_merge(audit, row, preview, *, accept_untranslated=False):
    if preview.blocked or preview.audio or (preview.remaining and not accept_untranslated):
        raise ValueError("Unresolved preservation, audio or translation review")
    if not INSTALL_ENABLED:
        raise ValueError("Installation is disabled")
    with config.lock(ensure_safe_directory(audit.state)):
        previous = _single(audit, row)
        _recheck(audit, row, preview)
        current, jp = _current(audit, row)
        intended = {r["key"]: r["output"] for r in worker.decode(preview.ledger)["rows"]}
        if not current.differences(jp) and {s.key: _value(s) for s in current.slots} == intended:
            raise ValueError("Already installed")
        with tempfile.TemporaryDirectory(dir=ensure_safe_directory(audit.backups)) as work:
            data, report = _stage(audit, row, preview, work)
        if report["sha"] == row.sha:
            raise ValueError("Already installed")
        backup = integrity._backup(audit, row, previous)
        directory = ensure_safe_directory(audit.state / "regional_merge")
        receipt = global_reference.receipt_path(audit, row.item, report["sha"])
        if receipt.exists():
            raise ValueError("Output already has a receipt. Review ownership.")
        record = dict(path=str(row.item.path), before=row.sha, after=report["sha"],
                      backup=str(backup), accepted=accept_untranslated,
                      decisions=worker.decode(preview.review), ledger=worker.decode(preview.ledger))
        worker.decode(worker.encode(record))
        write_bytes_atomic(directory / (backup.name + ".prepared.json"), worker.encode(record),
                           overwrite=False)
        _recheck(audit, row, preview)
        read(backup, row.sha)
        _replace(audit, row, data, previous, receipt, record)
        return receipt


def undo_merge(audit, row):
    if not INSTALL_ENABLED:
        raise ValueError("Installation is disabled")
    with config.lock(ensure_safe_directory(audit.state)):
        previous = _single(audit, row)
        receipt = global_reference.receipt_path(audit, row.item, row.sha)
        record = worker.read(receipt)
        backup = config.checked(Path(record["backup"]))
        if (record["path"] != str(row.item.path) or record["after"] != row.sha
                or backup.parent != audit.backups or not backup.name.startswith(row.item.path.stem + ".bak_")
                or record["before"] != record["ledger"]["inputs"]["hashes"]["Installed"]):
            raise ValueError("Receipt does not own the current installation")
        data = read(backup, record["before"])[0]
        inspect_file(row.item, backup, audit.registry, expected=record["before"])
        undone = receipt.with_suffix(".undone.json")
        if undone.exists():
            raise ValueError("Already undone")
        _replace(audit, row, data, previous, undone, record)
        return backup
