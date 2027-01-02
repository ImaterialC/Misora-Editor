"""Translation completeness of installed stories. No document or Unity object escapes a scan."""
from __future__ import annotations

import re
from contextlib import nullcontext
from dataclasses import dataclass, replace
from datetime import datetime, timezone

from pathlib import Path

from . import global_reference, story_parallel as _parallel
from .regional_integrity import Comparison, align, compare
from . import story_config as config, story_worker as worker
from .glossary_v4.masking import PROTECTED_SPAN_RE
from .installed_bundles import Audit, Candidate, Slot, inspect_file, read, stamp, structural_warnings
from .story_files import ensure_safe_directory, write_bytes_atomic

_ORIG_INSPECT_FILE = inspect_file


# Restrict the exception to faces with symbolic eyes. A parenthesized utterance
# or a standalone kana interjection is still Japanese.
_FACE = re.compile(r"[（(][;；´｀\s]*[・^＾≧＞ಥTﾟ゜°ಠ눈￣ω；;｀´><≖]"
                   r"[ω▽∀Дロ口дへヮワェエノツ益ー〇○oＯ皿ん﹏_]+"
                   r"[・^＾≦＜ಥTﾟ゜°ಠ눈￣ω；;｀´><≖][;；\s]*[）)]")


def japanese(text):
    plain = PROTECTED_SPAN_RE.sub("", text)
    return bool(worker.JP.search(_FACE.sub("", plain)))


@dataclass(frozen=True)
class Finding:
    status: str
    slot: Slot
    original: str = ""


@dataclass(frozen=True)
class Inspection:
    item: Candidate
    status: str
    sha: str = ""
    findings: tuple[Finding, ...] = ()
    legit_empty_count: int = 0
    jp_labels: int = 0
    reason: str = ""
    cdn_sha: str | None = None
    protected: bool = False
    comparison: Comparison | None = None

    @property
    def affected(self):
        return {f.slot.key for f in self.findings}

    @property
    def confirmed(self):
        return any(f.status in ("MISSING_EMPTY", "UNTRANSLATED_JP") for f in self.findings)


def classify(item, view, original=None, proven=(), reason=""):
    """Always inspect local fields, using only aligned slots for JP evidence."""
    source = align(item.family, view, original) if original else {}
    drift = view.differences(original) if original else ()
    reasons = [reason, item.catalog_error, *view.hazards, *view.warnings]
    if drift:
        reasons.append("JP differences: " + ", ".join(drift))
    if item.duplicate:
        reasons.append("DUPLICATE_CONFLICT")
    if item.misnamed:
        reasons.append("MISNAMED")
    protected = (
        global_reference.protect(item, view.sha, original.sha if original else None, view=view, jp=original)
        or bool(view.hazards or structural_warnings(view, original) or set(drift) - {"others"})
    )
    if protected:
        reasons.append("Protected · compare before editing")
    findings = []
    legit = labels = 0
    for slot in view.slots:
        if slot.role == "label":
            labels += japanese(slot.text)
        elif slot.placeholder is not None and slot.placeholder.strip():
            continue
        elif slot.blank:
            jp = source.get(slot.key)
            if slot.continuation:
                continue
            if slot.key in proven or (jp and jp.blank and not (jp.placeholder or "").strip()):
                legit += 1
            elif jp and not jp.blank:
                findings.append(Finding("MISSING_EMPTY", slot, jp.text))
            else:
                findings.append(Finding("UNVERIFIED_EMPTY_NO_CDN", slot))
        elif japanese(slot.text):
            jp = source.get(slot.key)
            findings.append(Finding("UNTRANSLATED_JP", slot, jp.text if jp else ""))
    kinds = {f.status for f in findings}
    status = "MIXED_INCOMPLETE" if len(kinds) > 1 else next(iter(kinds), "CLEAN")
    if status == "CLEAN" and (view.hazards or structural_warnings(view, original) or item.duplicate or item.misnamed or drift):
        status = "REVIEW"
    return Inspection(item, status, view.sha, tuple(findings), legit, labels,
                      " · ".join(filter(None, reasons)), original.sha if original else None, protected)


def _empty():
    return dict(schema_version=1, pristine_empty_slots={}, verified_bundles={})


def _hash(value):
    return isinstance(value, str) and bool(re.fullmatch("[a-f0-9]{64}", value))


def _validate(data):
    checksum = data.pop("checksum", None)
    if (checksum != worker.digest(worker.encode(data)) or data.keys() != _empty().keys()
            or type(data["schema_version"]) is not int or data["schema_version"] != 1):
        raise ValueError("invalid ledger checksum or version")
    for table in ("pristine_empty_slots", "verified_bundles"):
        rows = data[table]
        if not isinstance(rows, dict):
            raise ValueError("invalid ledger table")
        for row in rows.values():
            if not isinstance(row, dict) or not _hash(row.get("binding")):
                raise ValueError("invalid ledger binding")
            if table == "pristine_empty_slots":
                if (set(row) != {"binding", "cdn_sha256", "empty_slots"}
                        or not _hash(row["cdn_sha256"]) or not isinstance(row["empty_slots"], list)
                        or not all(isinstance(k, str) for k in row["empty_slots"])):
                    raise ValueError("invalid empty-slot proof")
            elif (set(row) != {"binding", "sha256", "cdn_sha256", "size", "mtime_ns", "status",
                               "verified_at", "legit_empty_count", "jp_labels"}
                  or not _hash(row["sha256"]) or row["status"] != "CLEAN"
                  or (row["cdn_sha256"] is not None and not _hash(row["cdn_sha256"]))
                  or not isinstance(row["verified_at"], str)
                  or any(type(row[k]) is not int or row[k] < 0
                         for k in ("size", "mtime_ns", "legit_empty_count", "jp_labels"))):
                raise ValueError("invalid clean fingerprint")
    return data


class Ledger:
    def __init__(self, audit):
        self.audit = audit
        self.path = audit.state / ("translation_inspection_ledger.json" if audit.paths.work_dir
                                   else "misora_inspection_ledger.json")

    def load(self):
        try:
            if config.checked(self.path).exists():
                with self.path.open("rb") as stream:
                    return _validate(worker.decode(stream.read(worker.LIMIT + 1)))
        except (ValueError, RecursionError, TypeError, KeyError) as exc:
            self.audit.progress(f"Invalid inspection ledger, rebuilding: {exc}")
        return _empty()

    def save(self, data):
        while True:
            raw = worker.encode(dict(data, checksum=worker.digest(worker.encode(data))))
            if len(raw) <= worker.LIMIT:
                write_bytes_atomic(self.path, raw)
                return
            # Prefer losing a cache hit to accepting partial evidence.
            table = max((data["verified_bundles"], data["pristine_empty_slots"]), key=len)
            for key in list(table)[:max(1, len(table) // 8)]:
                del table[key]

    def invalidate(self, *relative_paths):
        """Called under the recovery lock, before publishing changed bytes."""
        if config.checked(self.path).exists():
            data = self.load()
            removed = [data["verified_bundles"].pop(p.as_posix(), None) for p in relative_paths]
            if any(removed):
                self.save(data)

    def clear(self, *, include_pristine=True):
        if self.audit.read_only:
            raise ValueError("Select an installed folder to manage the cache")
        with config.lock(ensure_safe_directory(self.audit.state)):
            data = _empty() if include_pristine else self.load()
            data["verified_bundles"].clear()
            self.save(data)


def _content_signature(path):
    if not stamp(path):
        return None
    return read(path)[1]


def _inspect(audit, item, data, registry, deep, include_original=False, *, preloaded=None):
    rel = item.relative.as_posix()
    src = item.source
    signature = src.signature if src else None
    before = stamp(item.path)
    if preloaded is not None:
        sha, _size, pre_view, _is_corrupt, parse_err, pre_orig, pre_orig_err = preloaded
        if parse_err:
            raise ValueError(parse_err)
    else:
        pre_view = pre_orig = None
        pre_orig_err = ""
        _, sha = read(item.path)
    if before != stamp(item.path) or (src and stamp(src.path) != src.stat):
        raise ValueError("file changed before cache lookup")
    # Never reuse a JP-only clean result for a potentially regional, conflicting or renamed file.
    may_be_regional = global_reference.protect(item, sha) or item.misnamed
    deep = deep or may_be_regional
    binding = worker.digest(worker.encode(["regional-v2", item.global_sha, str(item.path),
                                           before, sha, signature, registry]))
    cached = data["verified_bundles"].get(rel)
    if not deep and cached and cached["binding"] == binding and cached["sha256"] == sha:
        return Inspection(item, "CLEAN_CACHED", sha, legit_empty_count=cached["legit_empty_count"],
                          jp_labels=cached["jp_labels"], cdn_sha=cached["cdn_sha256"]), cached, None

    view = pre_view if pre_view is not None else inspect_file(item, item.path, audit.registry, expected=sha)
    blanks = {s.key for s in view.slots if s.blank and s.role != "label" and not s.continuation}
    proof_binding = worker.digest(worker.encode([item.sid, signature, view.asset, view.path_id,
                                                 view.layout, view.others]))
    proof = data["pristine_empty_slots"].get(item.sid)
    if deep or not proof or proof["binding"] != proof_binding:
        proof = None
    proven = set(proof["empty_slots"]) if proof else set()
    original = None
    reason = ""
    if may_be_regional or blanks - proven or any(
            s.role != "label" and japanese(s.text) for s in view.slots):
        if preloaded is not None:
            original = pre_orig
            reason = pre_orig_err
        else:
            try:
                original = audit.pristine(item)
            except Exception as exc:  # UnityPy can surface backend-specific decode errors.
                reason = str(exc)
        if original and not view.differences(original):
            proof = dict(binding=proof_binding, cdn_sha256=original.sha,
                         empty_slots=[s.key for s in original.slots if s.blank and s.role != "label"])
    # Re-evaluate regional protection with loaded views so Auto/Misora JP-layout overlaps are unlocked.
    regional = (
        global_reference.protect(item, sha, original.sha if original else None, view=view, jp=original)
        or item.misnamed
    )
    result = classify(item, view, original, proven if not original else (), reason)
    if regional:
        comparison = compare(audit, item, view, original, result)
        status = "REVIEW" if result.status == "CLEAN" and comparison.review else result.status
        result = replace(result, status=status, comparison=comparison,
                         reason=" · ".join(filter(None, (comparison.summary, result.reason,
                                                         *comparison.details, *comparison.audio_unverified))))
    if proof and not original and not reason:
        result = replace(result, cdn_sha=proof["cdn_sha256"])
    clean = None
    if stamp(item.path) != before or (src and stamp(src.path) != src.stat):
        raise ValueError("file changed while inspecting")
    if not original and result.confirmed:
        result = replace(result, protected=True, reason=result.reason + " · Unverified JP source")
    if result.status == "CLEAN" and not regional:
        clean = dict(binding=binding, sha256=sha, size=before[0], mtime_ns=before[1],
                     status="CLEAN", verified_at=datetime.now(timezone.utc).isoformat(),
                     cdn_sha256=proof["cdn_sha256"] if proof else None,
                     legit_empty_count=result.legit_empty_count, jp_labels=result.jp_labels)
    return result, clean, proof


def inspect_translations(audit: Audit, *, deep=False, clear_cache=False, include_original=False,
                         **selection):
    items = audit.candidates(**selection)
    ledger = Ledger(audit)
    results = []
    # A clear, deep rescan and an incremental scan must never publish stale
    # snapshots over one another. Sync has already released this lock.
    lock = nullcontext() if audit.read_only else config.lock(ensure_safe_directory(audit.state))
    with lock:
        data = _empty() if clear_cache or audit.read_only else ledger.load()
        registry = None if audit.read_only else _content_signature(audit.registry)

        can_proc = (
            audit.workers > 1
            and len(items) >= _parallel.DEFAULT_PROCESS_THRESHOLD
            and inspect_file is _ORIG_INSPECT_FILE
            and type(audit).pristine is Audit.pristine
            and "pristine" not in audit.__dict__
        )
        preloaded_map: dict[int, tuple] = {}
        if can_proc:
            # Only pre-parse items that are not obviously cache-eligible when deep=False.
            to_parse_indices = []
            for idx, item in enumerate(items):
                rel = item.relative.as_posix()
                cached = data["verified_bundles"].get(rel)
                if deep or clear_cache or audit.read_only or not cached or item.misnamed:
                    to_parse_indices.append(idx)
            if len(to_parse_indices) >= _parallel.DEFAULT_PROCESS_THRESHOLD:
                reg_str = str(audit.registry) if audit.registry else None
                tasks = [
                    (
                        items[idx].family.name,
                        items[idx].sid,
                        str(items[idx].path),
                        reg_str,
                        str(items[idx].source.path) if items[idx].source else None,
                        items[idx].source.version if items[idx].source else None,
                        items[idx].source.md5 if items[idx].source else None,
                        items[idx].source.stat if items[idx].source else None,
                        bool(items[idx].source.listed) if items[idx].source else False,
                    )
                    for idx in to_parse_indices
                ]
                total = len(tasks)
                parsed = _parallel.parallel_process_map(
                    tasks,
                    _parallel.parse_integrity_bundle_worker,
                    max_workers=audit.workers,
                    per_item_timeout=audit.item_timeout,
                    timeout_factory=lambda _t, err: ("", 0, None, False, str(err), None, ""),
                    on_progress=lambda done, _t, task: audit.progress(f"{done}/{total} {Path(task[2]).name} PARSED"),
                    cancel_event=audit.cancel_event,
                )
                for idx, val in zip(to_parse_indices, parsed):
                    preloaded_map[idx] = val

        indexed_items = list(enumerate(items))

        def inspect(pair):
            idx, item = pair
            try:
                return _inspect(audit, item, data, registry, deep, include_original,
                                preloaded=preloaded_map.get(idx))
            except Exception as exc:
                return Inspection(item, "NEEDS_INTEGRITY_CHECK", reason=f"PARSE_ERROR: {exc}"), None, None

        def on_timeout(pair, exc):
            _idx, item = pair
            return Inspection(item, "NEEDS_INTEGRITY_CHECK", reason=str(exc)), None, None

        for result, clean, proof in audit.parallel(
            indexed_items, inspect, summary=lambda row: row[0], timeout_factory=on_timeout
        ):
            results.append(result)
            if audit.read_only:
                continue
            item = result.item
            rel = item.relative.as_posix()
            if clean:
                data["verified_bundles"][rel] = clean
            else:
                data["verified_bundles"].pop(rel, None)
            if proof:
                data["pristine_empty_slots"][item.sid] = proof
            elif deep:
                data["pristine_empty_slots"].pop(item.sid, None)
        if not audit.read_only and not audit.cancelled and registry == _content_signature(audit.registry):
            ledger.save(data)
    return results
