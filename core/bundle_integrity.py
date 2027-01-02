"""Installed bundle diagnostics and explicitly requested, evidence-bound recovery."""
from __future__ import annotations

import re
import secrets
import tempfile
from collections import defaultdict
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from . import global_reference, regional_integrity, story_parallel as _parallel
from . import bundle_io, continuation_box, lipsync_others, story_config as config
from . import story_packet, story_qc, story_worker as worker, subtitle_io, word_wrap
from .installed_bundles import (
    Audit,
    Candidate,
    InvalidContainer,
    _adv,
    describe,
    inspect_file,
    opened,
    read,
    structural_warnings,
)
_ORIG_INSPECT_FILE = inspect_file
_LEAD_BRK_RE = re.compile(r"^(?:\r?\n|\\n)+")
_TRAIL_BRK_RE = re.compile(r"(?:\r?\n|\\n)+$")
from .story_ast import game_to_xuat, xuat_to_game
from .story_family import ADV, MOVIE, installed_identity
from .story_files import ensure_safe_directory, publish_file_atomic, write_bytes_atomic
from .translation_inspector import Inspection, Ledger, classify, japanese

CLEAN_STATUSES = frozenset({"OK", "GLOBAL_OK"})
INFORMATIONAL = CLEAN_STATUSES | {"REGIONAL_DIFFERENCE"}
NO_AUTO_REPAIR = "No safe CDN container repairs. Protected files are excluded."


@dataclass(frozen=True)
class Backup:
    path: Path
    sha: str
    mtime_ns: int
    size: int
    remaining: int | None = None


@dataclass(frozen=True)
class Health:
    item: Candidate
    status: str
    sha: str
    size: int
    reason: str
    cdn_sha: str | None
    cdn_warning: str
    backups: tuple[Backup, ...] = ()
    wrapped_slots: int = 0
    overflow_boxes: int = 0
    continuation_boxes: int = 0
    illegal_break_slots: int = 0
    stripped_break_slots: int = 0
    empty_continuations: int = 0
    glued_multiseg_boxes: int = 0
    protected: bool = False
    comparison: regional_integrity.Comparison | None = None
    findings: tuple = ()
    provenance: str = ""
    revertable_wrap_slots: int | None = None

    @property
    def audio_unverified(self):
        return self.comparison.audio_unverified if self.comparison else ()

    @property
    def can_repair(self):
        return bool(self.status == "REPAIRABLE" and self.sha and self.cdn_sha
                    and not self.protected and not self.item.duplicate and not self.item.misnamed)

    @property
    def cdn_missing(self):
        return self.cdn_sha is None

    @property
    def has_health_issues(self) -> bool:
        return any((
            self.wrapped_slots,
            self.overflow_boxes,
            self.continuation_boxes,
            self.illegal_break_slots,
            self.stripped_break_slots,
            self.empty_continuations,
            self.glued_multiseg_boxes,
        ))

    @property
    def can_revert_wrap(self) -> bool:
        if not (
            self.item.family is ADV
            and not self.protected
            and not self.item.duplicate
            and not self.item.misnamed
            and self.status not in ("CORRUPT", "REPAIRABLE", "DUPLICATE_CONFLICT", "MISNAMED")
        ):
            return False
        if self.revertable_wrap_slots is not None:
            return (
                self.revertable_wrap_slots > 0
                or self.continuation_boxes > 0
                or self.illegal_break_slots > 0
                or self.glued_multiseg_boxes > 0
            )
        return (
            self.wrapped_slots > 0
            or self.continuation_boxes > 0
            or self.overflow_boxes > 0
            or self.illegal_break_slots > 0
            or self.glued_multiseg_boxes > 0
        )


def _norm_break_count(text: str) -> int:
    if not text:
        return 0
    return len(story_packet.BREAK.findall(text))


def _split_edge_breaks(text: str) -> tuple[str, str, str]:
    """Split leading and trailing native breaks so body unwrapping never strips segment-edge \\n."""
    if not text:
        return "", "", ""
    lead_m = _LEAD_BRK_RE.match(text)
    lead = lead_m.group(0) if lead_m else ""
    rest = text[len(lead):]
    trail_m = _TRAIL_BRK_RE.search(rest)
    trail = trail_m.group(0) if trail_m else ""
    body = rest[:len(rest) - len(trail)] if trail else rest
    return lead, body, trail


def _plan_slot_unwrap(
    cur_text: str,
    orig_text: str | None,
    *,
    brk: str = "\n",
    is_continuation: bool = False,
    flatten_all: bool = False,
    fix_illegal_breaks: bool = True,
) -> tuple[str | None, bool, bool, bool]:
    """Shared deterministic unwrap planner for BOTH health detection and revert_autowrap().

    Returns (replacement_text_or_None, did_unwrap, did_fix_illegal, skipped_multibreak).
    Preserves leading/trailing native breaks (e.g. multi-segment ADV slots starting with '\\n')
    when the inner original body has 0 internal breaks.
    """
    has_illegal = bool(story_qc._ILLEGAL_BREAK_HACK_RE.search(cur_text)) and (
        orig_text is None or not story_qc._ILLEGAL_BREAK_HACK_RE.search(orig_text)
    )
    cur_breaks = _norm_break_count(cur_text)

    if is_continuation:
        if cur_breaks > 0 or (has_illegal and fix_illegal_breaks):
            res = word_wrap.unwrap_text(
                cur_text,
                break_char=brk,
                preserve_blank_paragraphs=not flatten_all,
                clean_illegal_breaks=bool(has_illegal and fix_illegal_breaks),
            )
            if res.changed:
                return res.unwrapped_text, cur_breaks > 0, bool(has_illegal and fix_illegal_breaks), False
        return None, False, False, False

    if orig_text is not None:
        _orig_lead, orig_body, _orig_trail = _split_edge_breaks(orig_text)
        cur_lead, cur_body, cur_trail = _split_edge_breaks(cur_text)
        orig_body_breaks = _norm_break_count(orig_body)
        cur_body_breaks = _norm_break_count(cur_body)

        if orig_body_breaks == 0 and (cur_body_breaks > 0 or (has_illegal and fix_illegal_breaks)):
            res = word_wrap.unwrap_text(
                cur_body,
                break_char=brk,
                preserve_blank_paragraphs=False,
                clean_illegal_breaks=bool(has_illegal and fix_illegal_breaks),
            )
            candidate = cur_lead + res.unwrapped_text + cur_trail
            if candidate != cur_text:
                return candidate, cur_body_breaks > 0, bool(has_illegal and fix_illegal_breaks), False
            return None, False, False, False

        if orig_body_breaks > 0 and cur_body_breaks > orig_body_breaks:
            if flatten_all:
                res = word_wrap.unwrap_text(
                    cur_body,
                    break_char=brk,
                    preserve_blank_paragraphs=False,
                    clean_illegal_breaks=bool(has_illegal and fix_illegal_breaks),
                )
                candidate = cur_lead + res.unwrapped_text + cur_trail
                if candidate != cur_text:
                    return candidate, True, bool(has_illegal and fix_illegal_breaks), False
                return None, False, False, False
            if has_illegal and fix_illegal_breaks:
                cleaned = _clean_illegal_breaks_only(cur_text)
                if cleaned != cur_text:
                    return cleaned, False, True, True
            return None, False, False, True

        if has_illegal and fix_illegal_breaks:
            cleaned = _clean_illegal_breaks_only(cur_text)
            if cleaned != cur_text:
                return cleaned, False, True, False
        return None, False, False, False

    if not flatten_all:
        if has_illegal and fix_illegal_breaks:
            cleaned = _clean_illegal_breaks_only(cur_text)
            if cleaned != cur_text:
                return cleaned, False, True, bool(cur_breaks)
        return None, False, False, bool(cur_breaks)

    if cur_breaks > 0 or (has_illegal and fix_illegal_breaks):
        res = word_wrap.unwrap_text(
            cur_text,
            break_char=brk,
            preserve_blank_paragraphs=False,
            clean_illegal_breaks=bool(has_illegal and fix_illegal_breaks),
        )
        if res.changed:
            return res.unwrapped_text, cur_breaks > 0, bool(has_illegal and fix_illegal_breaks), False
    return None, False, False, False


def _clean_illegal_breaks_only(text: str) -> str:
    """Remove illegal `<br>`/`/n` hacks while preserving native breaks."""
    if not text or not story_qc._ILLEGAL_BREAK_HACK_RE.search(text):
        return text
    parts = story_packet.BREAK.split(text)
    changed = False
    for idx in range(0, len(parts), 2):
        seg = parts[idx]
        if story_qc._ILLEGAL_BREAK_HACK_RE.search(seg):
            pieces = [p for p in story_qc._ILLEGAL_BREAK_HACK_RE.split(seg) if p]
            parts[idx] = word_wrap._join_unwrap_lines(pieces) if pieces else ""
            changed = True
    return "".join(parts) if changed else text


def _dialogue_boxes(slots):
    boxes = defaultdict(list)
    for slot in slots:
        if slot.box is not None and slot.role in ("dialogue", "narration"):
            boxes[slot.box].append(slot)
    for segs in boxes.values():
        yield sorted(segs, key=lambda s: (s.segment, s.index))


def _glued_pairs(segs, originals, text, brk="\n"):
    """Yield one proposed edit per boundary, using live text for shared slots."""
    for left, right in zip(segs, segs[1:]):
        source = None
        if originals is not None:
            a, b = originals.get(left.key), originals.get(right.key)
            if not a or not b or (a.role, b.role) != (left.role, right.role):
                continue  # No offline fallback for an unaligned source.
            source = a.text, b.text
        pair = text(left), text(right)
        fixed = word_wrap.repair_adv_separator(*pair, break_char=brk, original=source)
        if fixed != pair:
            yield left, right, fixed


def _adv_health_metrics(view, original) -> tuple[int, int, int, int, int, int, int, int]:
    orig_by_key = {s.key: s for s in original.slots} if original is not None else {}
    dialogue_slots = [s for s in view.slots if s.role in ("dialogue", "narration")]

    continuation_boxes = sum(1 for s in dialogue_slots if s.continuation)
    empty_continuations = sum(1 for s in dialogue_slots if s.continuation and s.blank)

    illegal_break_slots = 0
    for s in dialogue_slots:
        if story_qc._ILLEGAL_BREAK_HACK_RE.search(s.text):
            orig_slot = orig_by_key.get(s.key)
            if orig_slot is None or not story_qc._ILLEGAL_BREAK_HACK_RE.search(orig_slot.text):
                illegal_break_slots += 1

    overflow_boxes = glued_multiseg_boxes = 0
    for segs in _dialogue_boxes(dialogue_slots):
        if any(_glued_pairs(segs, orig_by_key if original is not None else None, lambda s: s.text)):
            glued_multiseg_boxes += 1
        combined = "".join(s.text for s in segs)
        if combined and (_norm_break_count(combined) + 1) > 3:
            overflow_boxes += 1

    wrapped_slots = 0
    stripped_break_slots = 0
    revertable_wrap_slots = 0
    if original is not None:
        cont_box_nums = {s.box for s in dialogue_slots if s.continuation and s.box is not None}
        split_boxes = {b - 1 for b in cont_box_nums if b > 1}
        for s in dialogue_slots:
            if s.continuation:
                continue
            orig_slot = orig_by_key.get(s.key)
            if orig_slot is None:
                continue
            cur_breaks = _norm_break_count(s.text)
            orig_breaks = _norm_break_count(orig_slot.text)
            is_split_slot = s.box is not None and s.box in split_boxes
            if cur_breaks > orig_breaks:
                wrapped_slots += 1
                new_text, did_unwrap, _did_ill, _skip = _plan_slot_unwrap(
                    s.text, orig_slot.text, brk="\n", is_continuation=False,
                    flatten_all=False, fix_illegal_breaks=True,
                )
                if new_text is not None and did_unwrap:
                    revertable_wrap_slots += 1
            elif orig_breaks >= 1 and cur_breaks < orig_breaks and not is_split_slot:
                stripped_break_slots += 1

    return (
        wrapped_slots,
        overflow_boxes,
        continuation_boxes,
        illegal_break_slots,
        stripped_break_slots,
        empty_continuations,
        glued_multiseg_boxes,
        revertable_wrap_slots,
    )


def _health_issue_reason(
    wrapped_slots: int,
    overflow_boxes: int,
    continuation_boxes: int,
    illegal_break_slots: int,
    stripped_break_slots: int,
    empty_continuations: int,
    glued_multiseg_boxes: int,
) -> str:
    parts: list[str] = []
    if wrapped_slots:
        parts.append(f"Auto-wrapped ({wrapped_slots} slot{'s' if wrapped_slots != 1 else ''})")
    if continuation_boxes:
        parts.append(f"PA-04 splits ({continuation_boxes})")
    if overflow_boxes:
        parts.append(f">3L boxes ({overflow_boxes})")
    if illegal_break_slots:
        parts.append(f"Illegal breaks ({illegal_break_slots})")
    if stripped_break_slots:
        parts.append(f"Stripped breaks ({stripped_break_slots})")
    if empty_continuations:
        parts.append(f"Empty PA-04 ({empty_continuations})")
    if glued_multiseg_boxes:
        parts.append(f"Glued multi-seg ({glued_multiseg_boxes})")
    return " | ".join(parts)


def _backup_index(audit):
    """Only actual bundles qualify. A receipt or JSON worker reply is never a bundle."""
    if audit.read_only:
        return {}
    roots = [audit.backups, config._REPO_ROOT / "backups"]
    if audit.paths.work_dir:
        roots.append(audit.paths.work_dir / "jobs")
    result = defaultdict(list)
    seen = 0
    for root in set(roots):
        try:
            if not config.checked(root).is_dir():
                continue
            audit.progress(f"Indexing backup bundles in {root}...")
            for path, _, stat in config.iter_resource_bundles(root, audit.cancel_event):
                seen += 1
                if seen % 250 == 0:
                    audit.progress(f"Indexing backup bundles... ({seen:,} files)")
                stem = path.stem.split(".bak_", 1)[0]
                identity = installed_identity(stem + ".unity3d")
                if identity and stat.st_size:
                    result[identity[1]].append((stat.st_mtime_ns, path, stat.st_size))
        except (OSError, ValueError, config.StoryError) as exc:
            audit.progress(f"Backup search incomplete for {root}: {exc}")
    return result


def _verified(audit, item, index, original, current, inspection=None):
    for mtime, path, size in sorted(index.get(item.sid, ()), reverse=True):
        if audit.cancelled:
            break
        try:
            view = inspect_file(item, path, audit.registry)
            if view.sha == current or view.hazards or (original and view.differences(original)):
                continue
            remaining = None
            if inspection:
                candidate = classify(item, view, original)
                if candidate.status == "NEEDS_INTEGRITY_CHECK" or not candidate.affected < inspection.affected:
                    continue
                remaining = len(candidate.findings)
            yield Backup(path, view.sha, mtime, size, remaining)
        except Exception:
            # A single malformed historical file cannot invalidate another candidate.
            continue


def verified_backups(audit, result):
    if isinstance(result, Health):
        return result.backups
    original = audit.pristine(result.item)
    return tuple(_verified(audit, result.item, _backup_index(audit), original, result.sha, result))


def inspection_backups(audit, results):
    """Index backup roots once per desktop scan, never for a clean-only result."""
    eligible = [r for r in results if r.confirmed and r.cdn_sha and not r.protected]
    if not eligible or audit.read_only or audit.cancelled:
        return
    audit.progress("Verifying backup candidates…")
    index = _backup_index(audit)
    for row in eligible:
        if audit.cancelled:
            break
        if row.item.sid in index:
            try:
                original = audit.pristine(row.item)
            except Exception as exc:
                audit.progress(f"Backup comparison unavailable for {row.item.relative}: {exc}")
                continue
            if original.sha != row.cdn_sha:
                audit.progress(f"Backup comparison unavailable for {row.item.relative}: CDN changed. Scan again.")
                continue
            yield row.item.path, tuple(_verified(audit, row.item, index, original, row.sha, row))


def _inspect_one(audit: Audit, item: Candidate, index, *, preloaded=None):
    original = view = None
    sha = warning = reason = ""
    size = 0
    invalid_container = False
    if preloaded is not None:
        sha, size, view, invalid_container, reason, original, warning = preloaded
    else:
        try:
            original = audit.pristine(item)
        except Exception as exc:
            warning = str(exc)
        try:
            raw, sha = read(item.path)
            size = len(raw)
            view = inspect_file(item, item.path, audit.registry, expected=sha)
        except Exception as exc:
            invalid_container = isinstance(exc, InvalidContainer)
            reason = f"PARSE_ERROR: {exc}"
    drift = view.differences(original) if view and original else ()
    if view and view.hazards:
        reason = ", ".join(view.hazards)
    if drift:
        reason += (" · " if reason else "") + "CDN mismatch: " + ", ".join(drift)
    wrapped_slots = overflow_boxes = continuation_boxes = 0
    illegal_break_slots = stripped_break_slots = empty_continuations = glued_multiseg_boxes = 0
    revertable_wrap_slots = 0
    provenance = global_reference.classify_provenance(item, view, original) if view else ""
    exact_global = provenance == global_reference.PROVENANCE_OFFICIAL_GLOBAL
    protected = global_reference.protect(
        item,
        sha,
        original.sha if original else None,
        view=view,
        jp=original,
    )
    comparison = inspection = None
    if view:
        inspection = classify(item, view, original)
        comparison = regional_integrity.compare(audit, item, view, original, inspection)
        local_bad = structural_warnings(view, original)
        orig_bad = structural_warnings(original) if original else ()
        protected |= bool(not original or local_bad or orig_bad or set(drift) - {"others"})
    elif not original or not invalid_container:
        protected = True
    if item.duplicate:
        status = "DUPLICATE_CONFLICT"
    elif not view:
        status = "CORRUPT" if invalid_container else "UNVERIFIED"
    elif view.hazards:
        status = "CONTENT_WARNING" if protected else "CORRUPT"
    elif item.misnamed:
        status = "MISNAMED"
    elif drift and not protected:
        status = "REPAIRABLE"
    elif (original and not structural_warnings(original) and not structural_warnings(view, original)
          and any(f.status == "MISSING_EMPTY" for f in inspection.findings)):
        status = "MISSING_CONTENT"
        reason = "Empty local field aligned to non-empty JP text." + (f" {reason}" if reason else "")
    elif exact_global:
        # Resolve untouched OFFICIAL_GLOBAL before ADV health metrics so Global linebreaks never become HEALTH_ISSUE.
        if comparison and comparison.review:
            status = "REVIEW"
        elif comparison and comparison.regional_difference:
            status = "REGIONAL_DIFFERENCE"
        else:
            status = "GLOBAL_OK"
    elif protected and (comparison.review or (drift and sha != item.global_sha)):
        status = "REVIEW"
    else:
        status = "OK"
    if (
        item.family is ADV
        and view
        and not exact_global
        and not view.hazards
        and not (set(drift) - {"others"})
    ):
        metrics = _adv_health_metrics(view, original)
        (
            wrapped_slots,
            overflow_boxes,
            continuation_boxes,
            illegal_break_slots,
            stripped_break_slots,
            empty_continuations,
            glued_multiseg_boxes,
            revertable_wrap_slots,
        ) = metrics
        if status == "OK" and not protected and any(metrics[:7]):
            status = "HEALTH_ISSUE"
            reason = _health_issue_reason(*metrics[:7])
    if comparison:
        if protected:
            reason = reason.replace("CDN mismatch:", "JP differences:")
        if status == "OK" and comparison.review:
            status = "REVIEW"
        reason = " · ".join(filter(None, (comparison.summary, reason, *comparison.details)))
    backups = () if status in INFORMATIONAL or protected else tuple(
        _verified(audit, item, index, original, sha))
    row = Health(
        item,
        status,
        sha,
        size,
        reason,
        original.sha if original else None,
        warning,
        backups,
        wrapped_slots=wrapped_slots,
        overflow_boxes=overflow_boxes,
        continuation_boxes=continuation_boxes,
        illegal_break_slots=illegal_break_slots,
        stripped_break_slots=stripped_break_slots,
        empty_continuations=empty_continuations,
        glued_multiseg_boxes=glued_multiseg_boxes,
        protected=protected,
        comparison=comparison,
        findings=inspection.findings if inspection else (),
        provenance=provenance,
        revertable_wrap_slots=revertable_wrap_slots,
    )
    return row, view, original


def check_integrity_with_views(audit: Audit, **selection):
    """Single-pass 24-core integrity scan yielding (Health, local_view, jp_view)."""
    items = audit.candidates(**selection)
    index = _backup_index(audit)
    if not items:
        return []

    can_proc = (
        audit.workers > 1
        and len(items) >= _parallel.DEFAULT_PROCESS_THRESHOLD
        and inspect_file is _ORIG_INSPECT_FILE
        and type(audit).pristine is Audit.pristine
        and "pristine" not in audit.__dict__
    )
    preloaded_map: dict[int, tuple] | None = None
    if can_proc:
        reg_str = str(audit.registry) if audit.registry else None
        tasks = [
            (
                item.family.name,
                item.sid,
                str(item.path),
                reg_str,
                str(item.source.path) if item.source else None,
                item.source.version if item.source else None,
                item.source.md5 if item.source else None,
                item.source.stat if item.source else None,
                bool(item.source.listed) if item.source else False,
            )
            for item in items
        ]
        total = len(items)
        parsed = _parallel.parallel_process_map(
            tasks,
            _parallel.parse_integrity_bundle_worker,
            max_workers=audit.workers,
            per_item_timeout=audit.item_timeout,
            timeout_factory=lambda _t, err: ("", 0, None, False, str(err), None, ""),
            on_progress=lambda done, _t, task: audit.progress(f"{done}/{total} {Path(task[2]).name} PARSED"),
            cancel_event=audit.cancel_event,
        )
        preloaded_map = {idx: parsed[idx] for idx in range(len(items))}

    indexed_items = list(enumerate(items))

    def inspect(pair):
        idx, item = pair
        return _inspect_one(audit, item, index, preloaded=preloaded_map[idx] if preloaded_map is not None else None)

    def on_timeout(pair, exc):
        _idx, item = pair
        return (
            Health(item, "UNVERIFIED", "", 0, str(exc), None, "", (), protected=True),
            None,
            None,
        )

    return list(
        audit.parallel(
            indexed_items,
            inspect,
            summary=lambda triple: triple[0],
            timeout_factory=on_timeout,
        )
    )


def check_integrity(audit: Audit, **selection):
    return [row for row, _view, _original in check_integrity_with_views(audit, **selection)]


def _guard(audit, result, original=None):
    item = result.item
    if audit.read_only:
        raise ValueError("Recovery requires an installed bundle")
    if audit.cancelled or not result.sha:
        raise ValueError("Cancelled or no stable installed fingerprint")
    current = audit.candidates(ids={item.sid}, families=(item.family,))
    if len(current) != 1 or current[0].path != item.path or item.duplicate:
        raise ValueError("Installed path changed or duplicate ID. Scan again.")
    if current[0].source != item.source:
        raise ValueError("CDN TruthVersion or source changed. Scan again.")
    fresh = current[0]
    if getattr(result, "protected", False):
        raise ValueError("Protected Global or unresolved variant. Use reviewed merge instead.")
    installed = None
    if original is None and (fresh.global_sha or isinstance(result, Inspection)):
        original = audit.pristine(fresh)
    if isinstance(result, Inspection):
        installed = inspect_file(fresh, fresh.path, audit.registry, expected=result.sha)
        if classify(fresh, installed, original).protected:
            raise ValueError("Unsafe or changed translation. Check integrity first.")
    elif fresh.global_sha and result.sha != fresh.global_sha:
        try:
            installed = inspect_file(fresh, fresh.path, audit.registry, expected=result.sha)
        except Exception:
            installed = None
    if global_reference.protect(
        fresh,
        result.sha,
        original.sha if original and fresh.source and fresh.source.md5 else None,
        view=installed,
        jp=original,
    ):
        raise ValueError("Protected Global or unresolved variant. Use reviewed merge instead.")
    if original:
        if result.cdn_sha and original.sha != result.cdn_sha:
            raise ValueError("CDN TruthVersion or source changed. Scan again.")
        read(item.source.path, original.sha)
    if audit.cancelled:
        raise ValueError("Cancelled")
    if config.checked(item.path).stat().st_nlink != 1:
        raise ValueError("Installed path has a hard-link alias")
    return read(item.path, result.sha)[0]


def _tag():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + secrets.token_hex(5)


def _owned_receipt(audit, result, backup):
    """Retire only an exact, run-bound claim. Never grant undo rights over new bytes."""
    from . import story_apply
    from .story_dispatch import RUN, read_record

    item = result.item
    output = audit.resources / config.DEFAULT_OUTPUT_SUBDIR
    if not audit.paths.work_dir or item.path != output / item.family.filename(item.sid):
        return None
    matches = []
    for run_path in audit.state.glob("*.json"):
        run = run_path.stem
        if not RUN.fullmatch(run):
            continue
        journal = config.checked(audit.state / run / f"{item.sid}.json")
        if not journal.exists():
            continue
        record = read_record(audit.paths.work_dir, run, audit.resources)
        binding = (record.get("bindings") or {}).get(item.sid)
        if record.get("version") != 4 or not binding or not binding.get("sha"):
            continue
        receipt = worker.read(journal)
        if (receipt.get("state") != "installed" or receipt.get("sha") != result.sha
                or receipt.get("run") != run or receipt.get("sid") != item.sid):
            continue
        story_apply.owned_output(item.sid, output, receipt, expected_run=run,
                                 expected_source_sha=binding["sha"])
        matches.append((journal, receipt))
    if len(matches) > 1:
        raise ValueError("Multiple receipts claim this file")
    if matches:
        write_bytes_atomic(backup.with_suffix(".receipt.json"), worker.encode(matches[0][1]),
                           overwrite=False)
        return matches[0]


def _retire(claim, backup):
    if claim:
        journal, receipt = claim
        try:
            if worker.read(config.checked(journal)) != receipt:
                raise ValueError("receipt changed")
            write_bytes_atomic(journal, worker.encode(receipt | {"state": "undone"}))
        except (ValueError, OSError, config.StoryError) as exc:
            raise ValueError(f"Bundle already preserved at {backup}. Receipt needs review: {exc}") from exc


def _backup(audit, result, data):
    path = result.item.path
    backup = audit.backups / f"{path.stem}.bak_{_tag()}{path.suffix}"
    write_bytes_atomic(backup, data, overwrite=False)
    read(backup, result.sha)
    return backup


def auto_rename(audit, result):
    item = result.item
    if not isinstance(result, Health) or result.status != "MISNAMED" or not item.misnamed:
        raise ValueError("Select a verified misnamed bundle")
    with config.lock(ensure_safe_directory(audit.state)):
        data = _guard(audit, result)
        view = inspect_file(item, item.path, audit.registry, expected=result.sha)
        if view.hazards:
            raise ValueError("Unsafe installed content")
        _backup(audit, result, data)
        Ledger(audit).invalidate(item.relative, item.relative.with_name(item.canonical.name))
        _guard(audit, result)
        publish_file_atomic(item.path, item.canonical)
    return item.canonical


def quarantine(audit, result, *, original=None):
    """Keep an intact, verified copy even when the backup volume differs."""
    if result.status in ("OK", "CLEAN", "CLEAN_CACHED", "NEEDS_INTEGRITY_CHECK"):
        raise ValueError("Select a damaged or incomplete bundle in the appropriate tool")
    if isinstance(result, Inspection) and not result.confirmed:
        raise ValueError("Unverified blanks alone do not establish that a bundle is incomplete")
    with config.lock(ensure_safe_directory(audit.state)):
        data = _guard(audit, result, original)
        path = result.item.path
        group = "incomplete_quarantine" if isinstance(result, Inspection) else "corrupt_quarantine"
        tag = _tag()
        dest = ensure_safe_directory(audit.backups / group / tag) / path.name
        if path.stat().st_dev == dest.parent.stat().st_dev:
            parked = dest
        else:
            write_bytes_atomic(dest, data, overwrite=False)
            read(dest, result.sha)
            parked = ensure_safe_directory(audit.resources / "_backup" / group / tag) / path.name
        claim = _owned_receipt(audit, result, dest)
        Ledger(audit).invalidate(result.item.relative)
        _guard(audit, result, original)
        publish_file_atomic(path, parked)
        read(parked, result.sha)
        _retire(claim, dest)
        return dest


def _literals(audit, wanted):
    from . import tier2_backup as tier, xuat_index as xuat

    active = config.checked(audit.resources.parent / "Text")
    backup = audit.backups
    if backup.name.casefold() != xuat.BACKUP.casefold():
        backup /= xuat.BACKUP
    backup = config.checked(backup)
    sources = xuat.CacheSources(active.is_dir(), backup if backup.is_dir() else None)
    game = xuat.build_xuat_index([active] if sources.active else [], cancel_event=audit.cancel_event)
    cache = xuat.CacheSnapshot.build(sources, game, cancel_event=audit.cancel_event)
    if not cache.complete or audit.cancelled:
        raise ValueError("Incomplete XUAT index")
    values = defaultdict(set)
    verified = {}
    for index in cache.enabled.values():
        for entry in index.entries:
            key = xuat.unescape_xuat_key(entry.raw_key)
            if key not in wanted or key.startswith(("r:", "sr:")):
                continue
            path = entry.file_path
            if path.name.startswith("xuat-") and index is cache.backup:
                if path not in verified:
                    header = tier.parse_json(tier.read_checked(path).partition(b"\n")[0][2:])
                    current = SimpleNamespace(relative=header["source"],
                                              root_sha256=tier.digest(str(active).encode()))
                    verified[path] = set(tier.read_xuat_backup(path, backup, current).rows)
                if (entry.raw_key, entry.raw_value) not in verified[path]:
                    raise ValueError("Tier-2 export changed while reading")
            values[key].add(entry.value)
    return {key: next(iter(rows)) for key, rows in values.items() if len(rows) == 1}


def _translations(audit, original, keys):
    slots = [s for s in original.slots if s.key in keys and japanese(s.text)]
    values = _literals(audit, {game_to_xuat(s.text) for s in slots})
    edits = {}
    for slot in slots:
        src = game_to_xuat(slot.text)
        value = values.get(src)
        if not value or worker.check_line(src, value) or worker.LEAK.search(value):
            continue
        parts = story_packet.BREAK.split(slot.text)
        replacements = [xuat_to_game(line) for line in value.split("\n")]
        if len(replacements) != len(parts[::2]):
            raise ValueError("Translation line count differs from the original slot")
        parts[::2] = replacements
        edits[slot.key] = "".join(parts)
    if not edits:
        raise ValueError("No unambiguous verified literal JP=EN matches")
    return edits


def _save(loaded, doc, family, scratch, sha):
    if family is ADV:
        bundle_io.save_bundle_story(loaded.env, loaded.text_asset_obj, doc, scratch,
                                    expected_source_sha256=sha)
    else:
        save = subtitle_io.save_bundle_subtitle if family is MOVIE else lipsync_others.save_bundle_lipsync
        save(loaded.env, loaded.mb_obj, doc, scratch, expected_source_sha256=sha)


def preview_fill(audit, result):
    """Bind confirmation to both the pristine source and the exact proposed edits."""
    original = audit.pristine(result.item)
    _guard(audit, result, original)
    edits = _translations(audit, original, result.affected)
    return original.sha, tuple(sorted(edits.items()))


def _rebuild(audit, result, original, scratch, fill, preview=None):
    item = result.item
    family = item.family
    with ExitStack() as stack:
        base = stack.enter_context(opened(scratch, family, item.sid))
        if base.fingerprint.sha256 != original.sha:
            raise ValueError("Staged source changed")
        doc = base.doc
        view = original
        if result.status != "CORRUPT":
            installed = stack.enter_context(opened(item.path, family, item.sid))
            view = describe(installed, family, item.sid, audit.registry)
            if (view.sha != result.sha or view.hazards
                    or set(view.differences(original)) - {"others"}):
                raise ValueError("Cannot transfer across changed or ambiguous structures")
            if family is ADV:
                # This is the exact aligned script including registered PA-04 records.
                # Only the container and target reader come from pristine CDN.
                doc = installed.doc
        edits = {}
        if fill:
            keys = result.affected if isinstance(result, Inspection) else {s.key for s in original.slots}
            edits = _translations(audit, original, keys)
            if preview is not None and preview != (original.sha, tuple(sorted(edits.items()))):
                raise ValueError("Auto-Fill matches changed. Preview again.")
        expected = {}
        for slot in view.slots:
            text = edits.get(slot.key, slot.text)
            expected[slot.key] = text
            if family is ADV:
                doc.records[slot.index].args[slot.arg] = text
            elif family is MOVIE:
                doc.set_row_text(slot.index, text)
            else:
                row = doc.all_records[slot.index]
                if row.is_translatable and not lipsync_others.is_placeholder_lines(text):
                    row.lines = text
                elif text or row.is_translatable:
                    raise ValueError(f"Unsafe LipSync placeholder change at row {slot.index}")
        _save(base, doc, family, scratch, original.sha)
        continuation_doc = None
        registry = scratch.parent / "registry.json"
        if family is ADV and any(s.continuation for s in view.slots):
            continuation_doc = doc
            continuation_box.save_artificial_box_registry_entry(
                registry, read(scratch)[1], doc, source_path=str(item.path))
    staged = inspect_file(item, scratch, registry)
    if {s.key: s.text for s in staged.slots} != expected:
        raise ValueError("Staged translation round-trip mismatch")
    return staged, continuation_doc


def recover(audit, result, *, backup=None, fill=False, preview=None):
    """Publish one verified replacement. Returns a rollback path and remaining findings."""
    item = result.item
    if (item.duplicate or item.misnamed or result.status in INFORMATIONAL
            or result.status in ("NEEDS_INTEGRITY_CHECK", "CLEAN", "CLEAN_CACHED")):
        raise ValueError("Resolve naming/identity issues first, then select an affected file")
    if backup and fill:
        raise ValueError("Choose one recovery method")
    if not backup and not fill and not getattr(result, "can_repair", False):
        raise ValueError("Repair requires a readable and structurally aligned translation")
    with config.lock(ensure_safe_directory(audit.state)):
        raw = _guard(audit, result)
        original = audit.pristine(item) if item.source and item.source.stat else None
        if not original and (not backup or isinstance(result, Inspection) or result.cdn_sha):
            raise ValueError("Verified pristine source required")
        with tempfile.TemporaryDirectory(prefix=".misora-", dir=item.path.parent) as directory:
            scratch = Path(directory) / item.canonical.name
            continuation_doc = None
            if backup:
                if backup not in verified_backups(audit, result):
                    raise ValueError("Select a verified backup for this bundle")
                write_bytes_atomic(scratch, read(backup.path, backup.sha)[0], overwrite=False)
                staged = inspect_file(item, scratch, audit.registry, expected=backup.sha)
            else:
                write_bytes_atomic(scratch, read(item.source.path, original.sha)[0], overwrite=False)
                staged, continuation_doc = _rebuild(audit, result, original, scratch, fill, preview)
            if staged.hazards or (original and staged.differences(original)):
                raise ValueError("Replacement failed final integrity checks")
            inspected = classify(item, staged, original)
            if isinstance(result, Inspection) and not inspected.affected < result.affected:
                raise ValueError("No strict improvement in missing/untranslated slots")
            rollback = _backup(audit, result, raw)
            claim = _owned_receipt(audit, result, rollback)
            read(scratch, staged.sha)
            Ledger(audit).invalidate(item.relative)
            _guard(audit, result, original)
            if continuation_doc is not None:
                continuation_box.save_artificial_box_registry_entry(
                    config.checked(audit.registry), staged.sha, continuation_doc, source_path=str(item.path))
            publish_file_atomic(scratch, item.path, overwrite=True, forbidden_samefile_path=rollback)
            _retire(claim, rollback)
            return rollback, inspected


def revert_autowrap(
    audit,
    result,
    *,
    merge_continuations: bool = True,
    flatten_all: bool = False,
    fix_illegal_breaks: bool = True,
) -> tuple[Path, dict[str, Any]]:
    """Deterministically revert Auto Word Wrap and verified PA-04 continuation splits on an installed ADV bundle."""
    item = result.item
    if audit.read_only:
        raise ValueError("Revert Auto-Wrap requires an installed bundle")
    if item.family is not ADV:
        raise ValueError("Revert Auto-Wrap only applies to ADV story bundles")
    if (
        item.duplicate
        or item.misnamed
        or result.status in ("CORRUPT", "REPAIRABLE", "DUPLICATE_CONFLICT", "MISNAMED")
    ):
        raise ValueError("Resolve structural, naming, or identity issues before reverting Auto-Wrap")

    with config.lock(ensure_safe_directory(audit.state)):
        raw = _guard(audit, result)
        original = None
        if result.cdn_sha:
            original = audit.pristine(item)
            if original.sha != result.cdn_sha:
                raise ValueError("CDN TruthVersion or source changed. Scan again.")
        elif item.source and item.source.stat:
            # A present but unreadable or unverified CDN file is not offline.
            raise ValueError("CDN source was not verified. Resolve the source and scan again.")

        with tempfile.TemporaryDirectory(prefix=".misora-", dir=item.path.parent) as directory:
            scratch = Path(directory) / item.canonical.name
            write_bytes_atomic(scratch, raw, overwrite=False)

            merged_continuations = 0
            unwrapped_slots = 0
            fixed_illegal_breaks = 0
            skipped_multibreak = 0
            continuation_doc = None
            scratch_reg = scratch.parent / "registry.json"

            with opened(scratch, ADV, item.sid) as loaded:
                if loaded.fingerprint.sha256 != result.sha:
                    raise ValueError("Staged bundle changed during load")
                doc = loaded.doc
                continuation_box.restore_artificial_box_tags(
                    config.checked(audit.registry),
                    result.sha,
                    doc,
                    is_bundle=True,
                )

                # Step 1 (C4b): merge verified PA-04 continuation boxes first.
                if merge_continuations:
                    merged_continuations, _ = continuation_box.merge_artificial_continuation_boxes(doc)

                # Step 2 (C4b): rebuild ordinal slot view so surviving slots align with CDN keys.
                _, slots = _adv(doc)
                orig_by_key = {s.key: s for s in original.slots} if original is not None else {}
                brk = doc.break_char or "\n"

                for s in slots:
                    if s.role not in ("dialogue", "narration"):
                        continue
                    cur_text = doc.records[s.index].args[s.arg]
                    orig_slot = orig_by_key.get(s.key) if not s.continuation else None
                    new_text, did_unwrap, did_illegal, did_skip = _plan_slot_unwrap(
                        cur_text,
                        orig_slot.text if orig_slot is not None else None,
                        brk=brk,
                        is_continuation=bool(s.continuation),
                        flatten_all=flatten_all,
                        fix_illegal_breaks=fix_illegal_breaks,
                    )
                    if new_text is not None and new_text != cur_text:
                        doc.records[s.index].args[s.arg] = new_text
                        if did_unwrap:
                            unwrapped_slots += 1
                        if did_illegal:
                            fixed_illegal_breaks += 1
                    if did_skip:
                        skipped_multibreak += 1

                def live_text(slot):
                    return doc.records[slot.index].args[slot.arg]

                fixed_glued_boundaries = fixed_boxes = 0
                sources = orig_by_key if original is not None else None
                for segs in _dialogue_boxes(slots):
                    before = fixed_glued_boundaries
                    for left, right, fixed in _glued_pairs(segs, sources, live_text, brk):
                        doc.records[left.index].args[left.arg] = fixed[0]
                        doc.records[right.index].args[right.arg] = fixed[1]
                        fixed_glued_boundaries += 1
                    if fixed_glued_boundaries != before:
                        fixed_boxes += 1

                if not any((merged_continuations, unwrapped_slots, fixed_illegal_breaks, fixed_glued_boundaries)):
                    raise ValueError("No eligible wrap, continuation or spacing changes. Nothing written.")

                bundle_io.save_bundle_story(
                    loaded.env,
                    loaded.text_asset_obj,
                    doc,
                    scratch,
                    expected_source_sha256=result.sha,
                )

                # C3: sync surviving PA-04 boxes into temp registry keyed by staged SHA.
                if any(continuation_box.is_continuation_record(r) for r in doc.records):
                    continuation_doc = doc
                    staged_sha_pre = read(scratch)[1]
                    continuation_box.save_artificial_box_registry_entry(
                        scratch_reg,
                        staged_sha_pre,
                        doc,
                        source_path=str(item.path),
                        is_bundle=True,
                    )

            staged = inspect_file(
                item,
                scratch,
                scratch_reg if continuation_doc is not None else None,
            )
            if staged.hazards or (original and staged.differences(original)):
                raise ValueError("Reverted bundle failed final integrity checks")

            # Transaction commit: keep prior result.sha in audit.registry so .bak rollback remains PA-04-valid.
            rollback = _backup(audit, result, raw)
            claim = _owned_receipt(audit, result, rollback)
            read(scratch, staged.sha)
            Ledger(audit).invalidate(item.relative)
            _guard(audit, result, original)
            if continuation_doc is not None:
                continuation_box.save_artificial_box_registry_entry(
                    config.checked(audit.registry),
                    staged.sha,
                    continuation_doc,
                    source_path=str(item.path),
                    is_bundle=True,
                )
            publish_file_atomic(scratch, item.path, overwrite=True, forbidden_samefile_path=rollback)
            _retire(claim, rollback)
            return rollback, {
                "unwrapped_slots": unwrapped_slots,
                "merged_continuations": merged_continuations,
                "fixed_illegal_breaks": fixed_illegal_breaks,
                "fixed_glued_boundaries": fixed_glued_boundaries,
                "fixed_glued_boxes": fixed_boxes,
                "skipped_multibreak": skipped_multibreak,
                "sha": staged.sha,
            }
