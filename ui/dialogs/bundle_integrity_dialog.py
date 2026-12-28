"""Installed bundle structure, identity and recovery actions."""
from ui.dialogs.bundle_audit_common import BundleAuditDialog


class BundleIntegrityDialog(BundleAuditDialog):
    title = "Bundle Integrity Checker"
    inspector = False
    cross_label = "Inspect Translations…"
    open_label = "Open in Editor"
    actions = ("rename", "repair")
    columns = (("Bundle", 230), ("Status", 230), ("CDN", 115), ("Bytes", 106), ("Backups", 90))
    errors = {"CORRUPT", "DUPLICATE_CONFLICT"}

    def allowed(self, row):
        allowed = set()
        if row.status != "CORRUPT" and not row.reason.startswith("PARSE_ERROR"):
            allowed.add("open")
        if row.status == "MISNAMED":
            allowed.add("rename")
        if row.status == "REPAIRABLE" and row.cdn_sha:
            allowed.add("repair")
        if row.status in {"CORRUPT", "REPAIRABLE"}:
            allowed.add("quarantine")
        return allowed

    def counts(self, rows):
        bad = sum(r.status != "OK" for r in rows)
        offline = sum(r.cdn_missing for r in rows)
        return f"{len(rows):,} scanned   ·   {bad:,} problems   ·   {offline:,} without CDN"

    def values(self, row):
        return (str(row.item.relative), row.status, "Unavailable" if row.cdn_missing else "Checked",
                f"{row.size:,}" if row.sha else "Unknown", len(row.backups))

    def details(self, row):
        if row.cdn_missing:
            yield f"Local checks only. CDN comparison unavailable. {row.cdn_warning}"
        if row.item.misnamed:
            yield f"Expected filename   {row.item.canonical.name}"
        if row.item.duplicate:
            yield "Multiple files share this ID. Resolve the conflict manually before recovery."
        elif row.status == "CORRUPT":
            yield "Cannot safely rebuild this script. Restore a verified backup or re-translate."
        elif row.status == "REPAIRABLE":
            yield "Repair replaces mismatched container data and keeps the aligned script."
        elif row.status == "MISNAMED":
            yield "Rename to the canonical filename, then scan again to check for other problems."
