"""Installed bundle structure, identity and recovery actions."""
from core import bundle_integrity as integrity, regional_merge
from core.story_family import ADV
from ui.dialogs.bundle_audit_common import BundleAuditDialog


class BundleIntegrityDialog(BundleAuditDialog):
    title = "Bundle Integrity Checker"
    inspector = False
    multi_select = True
    cross_label = "Inspect Translations…"
    open_label = "Open in Editor"
    actions = ("rename", "repair", "revert_wrap", "revert_wrap_all")
    columns = (("Bundle", 230), ("Status", 230), ("CDN", 115), ("Bytes", 106), ("Backups", 90))
    errors = {"CORRUPT", "DUPLICATE_CONFLICT"}

    def allowed(self, row):
        allowed = set()
        if row.status != "CORRUPT" and not row.reason.startswith("PARSE_ERROR"):
            allowed.add("open")
        if row.protected:
            return allowed
        if row.status == "MISNAMED":
            allowed.add("rename")
        if row.can_repair:
            allowed.add("repair")
        if (
            row.item.family is ADV
            and not row.item.duplicate
            and not row.item.misnamed
            and row.status not in ("CORRUPT", "REPAIRABLE", "DUPLICATE_CONFLICT", "MISNAMED")
        ):
            allowed.add("revert_wrap")
        if row.status in {"CORRUPT", "REPAIRABLE", "HEALTH_ISSUE"}:
            allowed.add("quarantine")
        return allowed

    def counts(self, rows):
        session = getattr(self, "repair_session", None)
        health_issues = sum(r.status == "HEALTH_ISSUE" for r in rows)
        glued_boxes = sum(getattr(r, "glued_multiseg_boxes", 0) for r in rows)
        audio = sum(bool(r.audio_unverified) for r in rows)
        if session is not None:
            healthy = session.bucket_counts.get("HEALTHY", 0)
            actionable = session.actionable_count()
            dups = len(session.duplicate_groups)
            bits = [f"Healthy: {healthy:,}", f"Actionable: {actionable:,}"]
            if health_issues:
                bits.append(f"HEALTH_ISSUE: {health_issues:,}")
            if glued_boxes:
                bits.append(f"boxes missing spaces: {glued_boxes:,}")
            if dups:
                bits.append(f"Duplicate pairs: {dups:,}")
            if audio:
                bits.append(f"Audio info: {audio:,}")
            return " · ".join(bits)
        bad = sum(r.status not in integrity.INFORMATIONAL for r in rows)
        bits = [f"{len(rows):,} files", f"{bad:,} actionable"]
        if health_issues:
            bits.append(f"HEALTH_ISSUE: {health_issues:,}")
        if glued_boxes:
            bits.append(f"boxes missing spaces: {glued_boxes:,}")
        if audio:
            bits.append(f"Audio info: {audio:,}")
        return " · ".join(bits)

    def values(self, row):
        origin = row.provenance or (row.comparison.origin if row.comparison else "")
        status = f"{row.status} · {origin}" if origin else row.status
        return (str(row.item.relative), status, "Unavailable" if row.cdn_missing else "Checked",
                f"{row.size:,}" if row.sha else "Unknown", len(row.backups))

    def details(self, row):
        if row.status == "GLOBAL_OK":
            yield "Matches the verified Global original. No repair needed."
        elif row.status == "REGIONAL_DIFFERENCE":
            yield "Verified Global original. Compare with JP to review regional differences."
        elif row.status == "MISSING_CONTENT":
            yield "An aligned field is empty. Compare with JP before restoring text."
        if row.audio_unverified:
            yield "AUDIO_UNVERIFIED · Separate from bundle integrity"
            yield from row.audio_unverified
        if row.cdn_missing:
            yield f"Local checks only. CDN comparison unavailable. {row.cdn_warning}"
        if row.item.misnamed:
            yield f"Expected filename   {row.item.canonical.name}"
        if row.wrapped_slots:
            yield f"Wrapped slots   {row.wrapped_slots}"
        if getattr(row, "glued_multiseg_boxes", 0):
            yield f"Multi-segment boxes missing spaces   {row.glued_multiseg_boxes}"
        if row.overflow_boxes:
            yield f">3L boxes   {row.overflow_boxes}"
        if row.continuation_boxes:
            yield f"PA-04 splits   {row.continuation_boxes}"
        if row.illegal_break_slots:
            yield f"Illegal breaks   {row.illegal_break_slots}"
        if row.stripped_break_slots:
            yield f"Stripped breaks   {row.stripped_break_slots}"
        if row.empty_continuations:
            yield f"Empty PA-04   {row.empty_continuations}"
        for finding in row.findings:
            slot = finding.slot
            yield (f"{finding.status} · {slot.key} · box {slot.box} · segment {slot.segment + 1} "
                   f"· {', '.join(slot.cues)} · {slot.text!r} · JP {finding.original!r}")
        if row.protected:
            if row.item.global_sha and row.cdn_sha and not regional_merge.PREVIEW_ENABLED:
                yield "Preview Merge with JP is opt-in (MISORA_MERGE_PREVIEW=1)."
            yield "Protected. Auto Repair cannot overwrite this file."
            return
        if row.item.duplicate:
            yield "Multiple files share this ID. Resolve the conflict manually before recovery."
        elif row.status == "CORRUPT":
            yield "Cannot safely rebuild this script. Restore a verified backup or re-translate."
        elif row.status == "REPAIRABLE":
            yield "Repair replaces mismatched container data and keeps the aligned script."
        elif row.status == "MISNAMED":
            yield "Rename to the canonical filename, then scan again to check for other problems."
        elif row.status == "HEALTH_ISSUE":
            yield "Formatting/wrap anomalies detected. Use Revert Auto-Wrap to unwrap soft breaks and merge verified PA-04 boxes."
