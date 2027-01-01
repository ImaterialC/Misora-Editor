"""Installed translation coverage with original and current text for each finding."""
from collections import Counter

from ui.dialogs.bundle_audit_common import BundleAuditDialog, CLEAN


def _location(slot, family):
    if family == "movie":
        return f"Cue {slot.index + 1}"
    if family == "lipsync":
        return f"LipSync record {slot.index + 1}"
    box = f"Box {slot.box} · " if slot.box is not None else ""
    return f"{box}record {slot.index + 1} · argument {slot.arg + 1}"


class TranslationInspectorDialog(BundleAuditDialog):
    title = "Installed Translation Completeness Inspector"
    inspector = True
    cross_label = "Check Integrity…"
    open_label = "Open & Jump to First Issue"
    actions = ("fill",)
    columns = (("Bundle", 210), ("Status", 265), ("JP Left", 80), ("Missing Empty", 132),
               ("Legit JP Empty", 132), ("Unverified", 108))
    errors = {"NEEDS_INTEGRITY_CHECK", "MIXED_INCOMPLETE", "MISSING_EMPTY"}

    def allowed(self, row):
        if row.status == "NEEDS_INTEGRITY_CHECK":
            return set()
        allowed = {"open"}
        if row.protected:
            return allowed
        if row.confirmed:
            allowed.add("quarantine")
            if row.cdn_sha:
                allowed.add("fill")
        return allowed

    def counts(self, rows):
        cached = sum(r.status == "CLEAN_CACHED" for r in rows)
        problems = sum(r.status not in CLEAN for r in rows)
        check = any(r.status == "NEEDS_INTEGRITY_CHECK" for r in rows)
        self.buttons["cross"].configure(style="Pink.TButton" if check else "Small.TButton")
        return f"{len(rows)-cached:,} checked   ·   {cached:,} cached skips   ·   {problems:,} problems"

    def values(self, row):
        counts = Counter(f.status for f in row.findings)
        totals = (counts["UNTRANSLATED_JP"], counts["MISSING_EMPTY"], row.legit_empty_count,
                  counts["UNVERIFIED_EMPTY_NO_CDN"])
        if row.status == "NEEDS_INTEGRITY_CHECK":
            totals = ("—",) * 4
        return (str(row.item.relative), row.status, *totals)

    def details(self, row):
        if row.status == "NEEDS_INTEGRITY_CHECK":
            yield "Run Check Integrity before editing or recovering this bundle."
            return
        if row.status == "CLEAN_CACHED":
            yield "Previously verified. Use Force full re-scan to inspect the contents again."
        yield f"Proven empty slots   {row.legit_empty_count}   ·   Japanese labels excluded   {row.jp_labels}"
        if row.confirmed and not row.cdn_sha:
            yield "Auto-fill and backup comparison require a verified CDN original."
        if any(f.status == "UNVERIFIED_EMPTY_NO_CDN" for f in row.findings):
            yield "Unverified blanks alone cannot trigger recovery. Compare with a CDN original first."
        for finding in row.findings:
            slot = finding.slot
            location = _location(slot, row.item.family.name)
            yield f"\n{location} · {slot.role} · segment {slot.segment + 1} · {finding.status}"
            if slot.cues:
                yield "Voice   " + ", ".join(slot.cues)
            original = finding.original or ("[empty]" if row.cdn_sha else "[unavailable]")
            yield f"Original   {original}"
            yield f"Current   {slot.text if not slot.blank else '[empty]'}"
