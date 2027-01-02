"""Local repair journal. Mutations share the Story workflow lock."""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import tempfile

from . import bundle_integrity as integrity, global_reference, regional_merge
from . import story_config as config, story_packet, story_worker as worker
from .installed_bundles import Candidate, inspect_file, read
from .repair_plan import RULES, Decision, _select_parts, assess
from .story_family import FAMILIES
from .story_files import ensure_safe_directory, write_bytes_atomic
from .translation_inspector import Ledger, _content_signature

ACTIVE_PHASES = frozenset({
    "Pending",
    "Pending CDN Translation",
    "Running",
    "QC Blocked",
    "Ready",
    "Installing",
})


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _norm_root(path: Path | str) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def folder(state, resources):
    return config.checked(state / "global_repair" / worker.digest(str(resources).casefold().encode()))


def journal_filename(family_name: str, sid: str) -> str:
    return f"{family_name}_{sid}.json"


def _journal_path(state, resources, r) -> Path:
    return folder(state, resources) / journal_filename(r["family"], r["sid"])


def _legacy_journal_path(state, resources, r) -> Path:
    return folder(state, resources) / (r["sid"] + ".json")


def records(state, resources, *, strict=True, warnings=None):
    """Yield verified repair journals for resources.

    Supports both `{family}_{sid}.json` and legacy `{sid}.json`, normalizing Windows
    root casing to match `folder()`. When `strict=False`, corrupt journals are
    reported in `warnings` instead of crashing startup.
    """
    root = folder(state, resources)
    if not root.exists():
        return
    want_root = _norm_root(resources)
    seen_keys: dict[str, tuple[bool, dict]] = {}
    for path in sorted(root.glob("*.json")):
        try:
            r = worker.read(config.checked(path))
            if r.pop("checksum", None) != worker.digest(worker.encode(r)):
                raise ValueError(f"Repair journal damaged: {path.name}")
            family = FAMILIES[r["family"]]
            expected_new = journal_filename(family.name, r["sid"])
            expected_old = r["sid"] + ".json"
            if (
                not re.fullmatch(family.pattern, r["sid"])
                or path.name not in (expected_new, expected_old)
                or _norm_root(r["root"]) != want_root
                or r["key"] != family.name + "/" + r["sid"]
            ):
                raise ValueError(f"Invalid repair journal: {path.name}")
            is_new = path.name == expected_new
            prev = seen_keys.get(r["key"])
            if prev is None or (is_new and not prev[0]):
                seen_keys[r["key"]] = (is_new, r)
        except Exception as exc:
            if strict:
                raise
            if warnings is not None:
                warnings.append(f"Skipping unreadable repair journal {path.name}: {exc}")
    for key in sorted(seen_keys):
        yield seen_keys[key][1]


@dataclass(frozen=True)
class RepairJobSummary:
    pending: int = 0
    pending_cdn: int = 0
    running: int = 0
    qc_blocked: int = 0
    ready: int = 0
    installing: int = 0
    installed: int = 0
    verified_no_text: int = 0
    warnings: tuple[str, ...] = ()

    @property
    def active_total(self) -> int:
        return (
            self.pending + self.pending_cdn + self.running
            + self.qc_blocked + self.ready + self.installing
        )

    @property
    def has_any(self) -> bool:
        return bool(self.active_total or self.installed or self.verified_no_text)

    def one_line(self) -> str:
        bits = []
        if self.pending:
            bits.append(f"{self.pending} Pending")
        if self.pending_cdn:
            bits.append(f"{self.pending_cdn} Detached")
        if self.running:
            bits.append(f"{self.running} Running")
        if self.ready:
            bits.append(f"{self.ready} Ready")
        if self.qc_blocked:
            bits.append(f"{self.qc_blocked} QC Blocked")
        if self.installing:
            bits.append(f"{self.installing} Installing")
        if not bits and (self.installed or self.verified_no_text):
            if self.installed:
                bits.append(f"{self.installed} Installed (undoable)")
            if self.verified_no_text:
                bits.append(f"{self.verified_no_text} Verified No-Text")
        return " · ".join(bits)


def summarize_jobs(state, resources) -> RepairJobSummary:
    """Fast (<50 ms) zero-bundle-scan summary of local repair journals."""
    warnings: list[str] = []
    counts = Counter()
    for r in records(state, resources, strict=False, warnings=warnings):
        counts[r.get("phase", "")] += 1
    return RepairJobSummary(
        pending=counts["Pending"],
        pending_cdn=counts["Pending CDN Translation"],
        running=counts["Running"],
        qc_blocked=counts["QC Blocked"] + counts["Review"],
        ready=counts["Ready"],
        installing=counts["Installing"],
        installed=counts["Installed"],
        verified_no_text=counts["Verified No Text"],
        warnings=tuple(warnings),
    )


_COMPAT_RULES = frozenset({"global-repair-3.1", RULES})


def save(audit, r):
    path = _journal_path(audit.state, audit.resources, r)
    r["rules"] = RULES
    r["updated"] = now()
    raw = worker.encode(dict(r, checksum=worker.digest(worker.encode(r))))
    if len(raw) > worker.LIMIT:
        raise ValueError("Repair state too large")
    write_bytes_atomic(config.checked(path), raw)
    legacy = _legacy_journal_path(audit.state, audit.resources, r)
    if legacy != path and legacy.exists():
        try:
            legacy.unlink()
        except OSError:
            pass


def _proofs(path):
    return config.load_misora_config(config.checked(path)).get("story_workflow", {}).get("verified_no_text", {})


def _remember(audit, r, enabled):
    proofs = _proofs(audit.config_path)
    k = r["proof_id"]
    if enabled:
        proofs[k] = r["proof"]
    elif proofs.pop(k, None) is None:
        return
    config.save_workflow_config(audit.config_path, {"verified_no_text": proofs})


def exclusions(lib, family, version, hashes, installed):
    """Fail-soft exclusion lookup for Library.scan() — never crashes startup on bad journals."""
    flags = {}
    warnings: list[str] = []
    for r in records(lib.state, lib.resources, strict=False, warnings=warnings):
        sid = r["sid"]
        if family.name != r["family"] or r["phase"] in {"Installed", "Undone", "Cancelled"}:
            continue
        if r["phase"] == "Verified No Text":
            if (sid in installed or r["rules"] not in _COMPAT_RULES or str(version) != str(r["truth"])
                    or hashes.get(sid) != r["md5"] or config.checked(Path(r["path"])).exists()
                    or (global_reference.load_catalog().get(family.filename(sid)) or "") != (r["G"] or "")
                    or _proofs(Path(r["config"])).get(r["proof_id"]) != r["proof"]):
                continue
            source = config.checked(Path(r["source"]))
            if source.exists() and read(source)[1] != r["J"]:
                continue
        flags[sid] = r["phase"]
    for msg in warnings:
        if hasattr(lib, "_warn"):
            lib._warn("repair", "journal", msg, lib.state)
    return flags


def _target(audit, r):
    path = config.checked(audit.resources / Path(r["relative"]))
    family = FAMILIES[r["family"]]
    if (not path.resolve().is_relative_to(audit.resources.resolve())
            or _norm_root(path) != _norm_root(r["path"])
            or path.name.casefold() != family.filename(r["sid"]) or audit.read_only):
        raise ValueError("Invalid repair destination")
    return path


def _backup(audit, r):
    path = config.checked(Path(r["backup"]))
    if path.parent != audit.backups:
        raise ValueError("Unexpected backup location")
    return read(path, r["L"])[0]


def _inputs(audit, r):
    path = _target(audit, r)
    family = FAMILIES[r["family"]]
    sid = r["sid"]
    active = audit.candidates(ids={sid}, families=(family,))
    src = audit.source(family, sid)
    expected_g = global_reference.load_catalog().get(family.filename(sid)) or ""
    if (audit.cancelled or not src or src.signature != r["manifest"] or r["rules"] not in _COMPAT_RULES
            or expected_g != (r["G"] or "")
            or _content_signature(audit.registry) != r["registry"]):
        raise ValueError("Inputs changed. Recheck integrity.")
    return path, active, src


def verify(audit, r):
    path, active, src = _inputs(audit, r)
    family = FAMILIES[r["family"]]
    sid = r["sid"]
    if r["removed"]:
        if r["action"] not in ("Replace", "Empty") or r["G"] != r["L"] or r["base"] != "J":
            raise ValueError("Invalid removal identity")
        if active or path.exists():
            raise ValueError("Another installation is active")
        _backup(audit, r)
        item = Candidate(path, Path(r["relative"]), family, sid, False, src, global_sha=r["G"])
        jp = audit.pristine(item)
        if jp.sha != r["J"]:
            raise ValueError("CDN changed")
        if r["action"] == "Replace":
            from . import voice_evidence
            from .story_family import ADV
            local = inspect_file(item, Path(r["backup"]), expected=r["L"])
            extra = tuple(v for v in jp.voices if v not in local.voices)
            if extra and family is ADV and voice_evidence.check(audit, item, extra, full=True):
                raise ValueError("Missing audio evidence")
            selected = Decision(None, jp=jp, expected={s.key: regional_merge._value(s) for s in jp.slots})
            _select_parts(selected)
            if not selected.parts or selected.parts != r["parts"] or selected.expected != r["expected"]:
                raise ValueError("CDN selection changed")
        return item, jp
    if len(active) != 1 or _norm_root(active[0].path) != _norm_root(path) or path.stat().st_nlink != 1:
        raise ValueError("Installed variant changed")
    row = integrity.Health(active[0], "", r["L"], 0, "", r["J"], "")
    review = None if r["action"] == "Independent" else (r["review"].encode() or None)
    d = assess(audit, row, review)
    if (d.action != r["action"] or d.base != r["base"] or d.binding != r["binding"]
            or d.parts != r["parts"] or d.expected != r["expected"]):
        raise ValueError(d.reason or "Mapping changed")
    return row.item, d.local if r["base"] == "L" else d.jp


def stage(audit, r, *, final=False):
    item, base = verify(audit, r)
    source = item.path if r["base"] == "L" else item.source.path
    values = r["expected"].copy()
    if final and r["accepted"].keys() != r["parts"].keys():
        raise ValueError("Incomplete episode")
    modified_keys: set[str] = set()
    for address, text in r["accepted"].items():
        entry = r["parts"][address]
        parts = story_packet.BREAK.split(values[entry["key"]])
        multi_segment_slot = len(parts) > 1
        error = worker.check_line(entry["text"], text)
        if error or (multi_segment_slot and story_packet.BREAK.search(text)):
            raise ValueError(f"{address}: {error or 'Unexpected break inside split slot'}")
        if parts[entry["offset"]] != entry["text"]:
            raise ValueError("Draft address changed")
        parts[entry["offset"]] = text
        values[entry["key"]] = "".join(parts)
        modified_keys.add(entry["key"])
    with tempfile.TemporaryDirectory(dir=ensure_safe_directory(audit.state)) as tmp:
        data, report = regional_merge.stage_values(
            audit, item, source, base, values, tmp, modified_keys=modified_keys
        )
    return item, data, report["sha"]


def requeue_qc_blocked(audit, r):
    """Move a QC Blocked repair record back to Pending so failed/rejected parts can be re-dispatched."""
    if r.get("phase") not in ("QC Blocked", "Review"):
        raise ValueError("Record is not QC Blocked")
    r["phase"] = "Pending"
    save(audit, r)
    return r


def prepare(audit, decision):
    row = decision.row
    item = row.item
    if decision.action not in {"Replace", "Empty", "Repair", "Translate", "Independent"}:
        raise ValueError("Review required")
    r = dict(key=decision.key, root=str(audit.resources), path=str(item.path), relative=str(item.relative),
             family=item.family.name, sid=item.sid, config=str(audit.config_path), rules=RULES,
             registry=decision.registry, manifest=item.source.signature,
             md5=item.source.md5, truth=item.source.version, source=str(item.source.path),
             G=item.global_sha or "", L=row.sha, J=row.cdn_sha, created=now(), phase="Pending",
             action=decision.action, base=decision.base, binding=decision.binding,
             expected=decision.expected, parts=decision.parts, review=decision.review.decode(),
             accepted={}, removed=False, evidence=decision.evidence, reason=decision.reason,
             provenance=decision.provenance, outside=decision.outside)
    verify(audit, r)
    if decision.action in {"Replace", "Empty"}:
        data = read(item.path, row.sha)[0]
        r["backup"] = str(integrity._backup(audit, row, data))
        r["phase"] = "Removing"
        save(audit, r)
        Ledger(audit).invalidate(item.relative)
        verify(audit, r)
        item.path.unlink()
        r["removed"] = True
        try:
            verify(audit, r)
            r["phase"] = "Pending CDN Translation"
            if decision.action == "Empty":
                r["phase"] = "Verified No Text"
                r["proof_id"] = worker.digest(worker.encode([r["root"], r["key"]]))
                r["proof"] = {k: r[k] for k in ("root", "family", "sid", "G", "L", "J", "truth",
                                                "manifest", "md5", "rules", "created", "backup", "reason")}
                r["proof"]["evidence"] = str(_journal_path(audit.state, audit.resources, r))
                _remember(audit, r, True)
            save(audit, r)
        except Exception:
            write_bytes_atomic(item.path, data, overwrite=False)
            if "proof_id" in r:
                _remember(audit, r, False)
            r["phase"] = "Undone"
            save(audit, r)
            raise
    else:
        _, _, r["draft"] = stage(audit, r)
        if not r["parts"]:
            r["phase"] = "Ready"
        save(audit, r)
        if not r["parts"]:
            install(audit, r)
    return r


def _receipt_target(audit, r, item, after):
    dest = global_reference.receipt_path(audit, item, after)
    previous = global_reference.receipt(audit, item, after)
    if dest.exists() or config.checked(dest.with_suffix(".undone.json")).exists():
        if not previous or previous["before"] != r["L"]:
            raise ValueError("Conflicting merge receipt")
        _backup(audit, dict(r, backup=previous["backup"]))
        return None
    return dest


def _finish_install(audit, r, item):
    after = r["after"]
    dest = _receipt_target(audit, r, item, after)
    read(item.path, after)
    if dest is not None:
        receipt = dict(path=r["path"], after=after, before=r["L"], backup=r["backup"],
                       ledger={"inputs": {"hashes": {"Installed": r["L"]}}})
        write_bytes_atomic(dest, worker.encode(receipt), overwrite=False)
    r["phase"] = "Installed"
    save(audit, r)


def install(audit, r):
    item, data, after = stage(audit, r, final=True)
    if not r["removed"]:
        row = integrity.Health(item, "", r["L"], 0, "", r["J"], "")
        r["backup"] = str(integrity._backup(audit, row, read(item.path, row.sha)[0]))
    verify(audit, r)
    _receipt_target(audit, r, item, after)
    Ledger(audit).invalidate(item.relative)
    r.update(phase="Installing", after=after)
    save(audit, r)
    if r["removed"]:
        write_bytes_atomic(item.path, data, overwrite=False)
    else:
        write_bytes_atomic(item.path, data, must_exist=True, expected_dest_sha256=r["L"])
    _finish_install(audit, r, item)


def recover_install(audit, r):
    """Resolve an interrupted replacement without writing the bundle again."""
    if r["phase"] != "Installing" or r["accepted"].keys() != r["parts"].keys():
        raise ValueError("Invalid interrupted installation")
    path, active, src = _inputs(audit, r)
    _backup(audit, r)
    read(src.path, r["J"])
    if not active and r["removed"] and not path.exists():
        verify(audit, r)
    else:
        if len(active) != 1 or _norm_root(active[0].path) != _norm_root(path) or path.stat().st_nlink != 1:
            raise ValueError("Installed variant changed")
        sha = read(path)[1]
        if sha == r["after"]:
            _finish_install(audit, r, active[0])
            return
        if sha != r["L"]:
            raise ValueError("Local file changed during repair. Review required.")
        if r["removed"]:
            raise ValueError("Global restored outside repair. Review required.")
        verify(audit, r)
    r.pop("after", None)
    r["phase"] = "Ready"
    save(audit, r)


def undo(audit, r):
    path = _target(audit, r)
    active = audit.candidates(ids={r["sid"]}, families=(FAMILIES[r["family"]],))
    if any(_norm_root(c.path) != _norm_root(path) for c in active) or audit.cancelled:
        raise ValueError("Variant conflict")
    if r.get("backup"):
        data = _backup(audit, r)
        Ledger(audit).invalidate(Path(r["relative"]))
        if path.exists():
            sha = read(path)[1]
            if sha != r["L"]:
                if sha != r.get("after"):
                    raise ValueError("Local file changed after repair")
                write_bytes_atomic(path, data, expected_dest_sha256=sha, must_exist=True)
        elif r["removed"] or r["phase"] == "Removing":
            write_bytes_atomic(path, data, overwrite=False)
        else:
            raise ValueError("Destination missing")
        read(path, r["L"])
    if "proof_id" in r:
        _remember(audit, r, False)
    r["phase"] = "Undone"
    save(audit, r)
