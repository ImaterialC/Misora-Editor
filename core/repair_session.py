"""Shared 4-tier integrity triage, targeted refresh, CSP-safe HTML reports, and repair session."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from html import escape
import json
import os
from pathlib import Path
import secrets
import webbrowser

from . import bundle_integrity, global_reference, regional_merge
from . import repair_duplicates as duplicates, repair_state as state, repair_story, story_config
from .repair_plan import RULES, Decision, assess, assess_from_views
from .story_family import FAMILIES
from .story_files import ensure_safe_directory, write_bytes_atomic
from .story_workflow import Library

# Canonical 4-Tier / 9-Bucket Triage Constants (sum of primary buckets == total physical files)
BUCKET_DUPLICATE_PAIR = "DUPLICATE_PAIR"
BUCKET_NEEDS_REVIEW = "NEEDS_REVIEW"
BUCKET_MISNAMED = "MISNAMED"
BUCKET_CONTAINER_REPAIR = "CONTAINER_REPAIR"
BUCKET_VERIFIED_NO_TEXT = "VERIFIED_NO_TEXT"
BUCKET_JP_ONLY_GLOBAL = "JP_ONLY_GLOBAL"
BUCKET_AUTO_WRAP = "AUTO_WRAP"
BUCKET_UNTRANSLATED_JP = "UNTRANSLATED_JP"
BUCKET_HEALTHY = "HEALTHY"

ACTIONABLE_BUCKETS = (
    BUCKET_NEEDS_REVIEW,
    BUCKET_DUPLICATE_PAIR,
    BUCKET_MISNAMED,
    BUCKET_CONTAINER_REPAIR,
    BUCKET_AUTO_WRAP,
    BUCKET_JP_ONLY_GLOBAL,
    BUCKET_UNTRANSLATED_JP,
    BUCKET_VERIFIED_NO_TEXT,
)
ALL_BUCKETS = (*ACTIONABLE_BUCKETS, BUCKET_HEALTHY)

BUCKET_LABELS = {
    BUCKET_AUTO_WRAP: "Revert Auto-Wrap & Spacing",
    BUCKET_MISNAMED: "Auto-Rename Misnamed",
    BUCKET_CONTAINER_REPAIR: "Container Repair (vs CDN)",
    BUCKET_VERIFIED_NO_TEXT: "Remove Verified No-Text",
    BUCKET_JP_ONLY_GLOBAL: "Replace JP-Only Global",
    BUCKET_UNTRANSLATED_JP: "Queue Untranslated JP",
    BUCKET_DUPLICATE_PAIR: "Duplicate Episodes",
    BUCKET_NEEDS_REVIEW: "Needs Manual Review",
    BUCKET_HEALTHY: "Healthy",
}

REVIEW_CORRUPT = "Corrupt / Parse Error"
REVIEW_CONTENT_HAZARD = "Content / Markup Hazard"
REVIEW_MISSING_CDN = "Missing CDN Original"
REVIEW_MISSING_CONTENT = "Missing / Blank Text"
REVIEW_MAPPING_CONFLICT = "Genuine Mapping Conflict"

# Repair Action Identifiers (100% English)
REPAIR = "Auto Repair Global"
REPLACE = "Replace JP-Only Global"
EMPTY = "Remove Verified No-Text"
QUEUE = "Queue Untranslated JP"
SEND = "Dispatch Pending Repair Job"
COLLECT = "Collect & Apply"
RECOVER = "Recover Interrupted Installation"
REQUEUE = "Re-queue QC Blocked"
STOP = "Stop Running Job (keep valid results)"
UNDO = "Undo Repair"
SYNC = "Sync Missing CDN"
EXPORT = "Export Mapping Review JSON"
IMPORT = "Preview Mapping Review JSON"
REBUILD = "Rebuild from CDN (Apply Mapping)"
INDEPENDENT = "Queue Independent JP Only"
CHECK = "Re-check No-Text Proof"

ACTIONS = (
    REPAIR, REPLACE, EMPTY, QUEUE, SEND, COLLECT, RECOVER, REQUEUE, STOP, UNDO, SYNC,
    EXPORT, IMPORT, REBUILD, INDEPENDENT, CHECK,
)
LABELS = {
    "Repair": REPAIR,
    "Replace": REPLACE,
    "Empty": EMPTY,
    "Translate": QUEUE,
    "Independent": INDEPENDENT,
}
IMPACT = {
    REPAIR: "Fill missing lines from JP CDN. Installs immediately if complete, or stages a repair draft if JP remains.",
    REPLACE: "Zero English text found; JP CDN has text. Back up and detach Global now, then optionally queue JP CDN.",
    EMPTY: "Proven zero displayable text on Global, Installed, and JP CDN. Back up, remove, and persist proof.",
    QUEUE: "Stage verified untranslated JP segments into one combined Auto Story repair job.",
    SEND: "Dispatch one combined repair job for the selected pending episodes.",
    COLLECT: "Collect worker replies, run full-box QC, save valid segments, and install completed episodes.",
    RECOVER: "Verify installed file hashes after interruption; finish recording or return draft to Ready.",
    REQUEUE: "Return QC Blocked episodes to Pending so rejected segments can be re-dispatched.",
    STOP: "Return Running episodes to Pending (keeps accepted results; does not cancel external services).",
    UNDO: "Cancel queued work, restore verified .bak backups if available, and revoke no-text proofs.",
    SYNC: "Fetch missing CDN originals via Kyouka for the selected episodes.",
    EXPORT: "Export mapping review template JSON for genuine conflicts.",
    IMPORT: "Validate exported review JSON and preview mapping impact without touching installed files.",
    REBUILD: "Apply approved review mapping from CDN and install if complete.",
    INDEPENDENT: "Queue only unambiguously voiced JP lines; other mapping conflicts stay for review.",
    CHECK: "Re-verify no-text proof hashes against config and CDN.",
}
_METADATA_ONLY_ACTIONS = frozenset({EXPORT, IMPORT, STOP, CHECK, SEND, REQUEUE})


def _norm_path(path: Path | str) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def counts(items):
    boxes, rows, segments = set(), set(), 0
    for key, parts in items.items():
        for part in parts.values():
            segments += 1
            if key.startswith("adv/"):
                boxes.add((key, part["box"]))
            else:
                rows.add((key, part["record"]))
    return f"{len(items)} episode(s) · {len(boxes)} boxes · {len(rows)} rows · {segments} segments"


def _json_script_payload(obj) -> str:
    data = json.dumps(obj, ensure_ascii=True, allow_nan=False, default=str)
    return data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")


def _pre(value) -> str:
    return "<pre>" + escape(json.dumps(value, ensure_ascii=False, indent=1, default=str)) + "</pre>"


@dataclass(frozen=True)
class TriageEntry:
    path: str
    key: str
    row: object
    decision: Decision
    bucket: str
    review_cause: str = ""
    secondary_flags: tuple[str, ...] = ()
    provenance: str = ""

    @property
    def is_actionable(self) -> bool:
        return self.bucket != BUCKET_HEALTHY


def classify_triage_entry(row, decision: Decision) -> TriageEntry:
    """Assign exactly ONE primary bucket using strict top-down precedence + secondary_flags."""
    item = row.item
    provenance = decision.provenance_kind or getattr(row, "provenance", "")
    flags: list[str] = []
    if getattr(row, "audio_unverified", ()):
        flags.append("AUDIO_UNVERIFIED")
    if getattr(row, "can_revert_wrap", False):
        flags.append(BUCKET_AUTO_WRAP)
    if decision.action in ("Translate", "Repair") and decision.parts:
        flags.append(BUCKET_UNTRANSLATED_JP)
    elif decision.action == "Repair":
        flags.append("GLOBAL_REPAIR")

    bucket = BUCKET_HEALTHY
    cause = ""

    if item.duplicate:
        bucket = BUCKET_DUPLICATE_PAIR
    elif row.status in ("CORRUPT", "UNVERIFIED") or row.reason.startswith("PARSE_ERROR"):
        bucket, cause = BUCKET_NEEDS_REVIEW, REVIEW_CORRUPT
    elif row.status == "CONTENT_WARNING":
        bucket, cause = BUCKET_NEEDS_REVIEW, REVIEW_CONTENT_HAZARD
    elif row.cdn_missing and decision.action != "Healthy":
        bucket, cause = BUCKET_NEEDS_REVIEW, REVIEW_MISSING_CDN
    elif row.status == "MISSING_CONTENT":
        bucket, cause = BUCKET_NEEDS_REVIEW, REVIEW_MISSING_CONTENT
    elif item.misnamed and not row.protected:
        bucket = BUCKET_MISNAMED
    elif row.can_repair:
        bucket = BUCKET_CONTAINER_REPAIR
    elif decision.action == "Empty":
        bucket = BUCKET_VERIFIED_NO_TEXT
    elif decision.action == "Replace":
        bucket = BUCKET_JP_ONLY_GLOBAL
    elif getattr(row, "can_revert_wrap", False):
        bucket = BUCKET_AUTO_WRAP
    elif decision.action in ("Translate", "Repair") and (decision.parts or decision.action == "Repair"):
        bucket = BUCKET_UNTRANSLATED_JP
    elif decision.action in ("Review", "Independent") or (row.status == "REVIEW" and decision.action != "Healthy"):
        bucket, cause = BUCKET_NEEDS_REVIEW, REVIEW_MAPPING_CONFLICT
    else:
        bucket = BUCKET_HEALTHY

    secondary = tuple(f for f in flags if f != bucket)
    return TriageEntry(
        path=str(item.path),
        key=decision.key,
        row=row,
        decision=decision,
        bucket=bucket,
        review_cause=cause,
        secondary_flags=secondary,
        provenance=provenance,
    )


def _compact_metrics_table(evidence: dict) -> str:
    cols = [evidence.get(k, {}) for k in ("G", "L", "J")]
    rows = []
    for label, field_name in (
        ("Boxes / Units", "logical"),
        ("PRINT / Fields", "PRINT"),
        ("Voice Cues", "VO"),
        ("Languages", "languages"),
    ):
        cells = []
        for col in cols:
            if field_name not in col:
                cells.append("<td>—</td>")
            elif field_name == "languages":
                lang = col[field_name]
                text = ", ".join(f"{k}:{v}" for k, v in sorted(lang.items())) if lang else "empty"
                cells.append(f"<td>{escape(text)}</td>")
            else:
                cells.append(f"<td>{escape(str(col[field_name]))}</td>")
        rows.append(f"<tr><th>{label}</th>{''.join(cells)}</tr>")
    return (
        "<table class='metrics'><thead><tr><th>Metric</th><th>Global</th><th>Installed</th><th>JP CDN</th></tr></thead>"
        "<tbody>" + "".join(rows) + "</tbody></table>"
    )


_REPORT_CSS = """
*{box-sizing:border-box}
body{font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:#142336;background:#f3f6fb;margin:0;padding:24px}
.wrap{max-width:1180px;margin:0 auto}
header.top{background:#fff;border:1px solid #d9e2ef;border-radius:12px;padding:18px 20px;margin-bottom:16px}
h1{margin:0 0 6px;font-size:22px;letter-spacing:-.02em}
.meta{color:#50657d;font-size:13px;margin:0 0 12px}
.kpis{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}
.pill{border:1px solid #cbd7e6;background:#f7fafe;color:#142336;border-radius:999px;padding:6px 12px;font-size:13px;font-weight:600;cursor:pointer}
.pill.active{background:#12549a;border-color:#12549a;color:#fff}
.pill.ok{border-color:#86efac;background:#f0fdf4;color:#14532d}
.pill.ok.active{background:#15803d;border-color:#15803d;color:#fff}
.pill.warn{border-color:#fcd34d;background:#fffbeb;color:#92400e}
.pill.warn.active{background:#b45309;border-color:#b45309;color:#fff}
.pill.info{cursor:default;background:#f8fafc;color:#475569;font-weight:500}
.toolbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:12px 0}
input[type=search],select{padding:7px 10px;border:1px solid #cbd7e6;border-radius:8px;font:inherit;background:#fff}
input[type=search]{min-width:260px;flex:1}
a{color:#12549a;text-decoration:none}
a:hover{text-decoration:underline}
.card{background:#fff;border:1px solid #d9e2ef;border-radius:10px;padding:14px 16px;margin:10px 0}
.card-head{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;margin-bottom:6px}
.badge{display:inline-block;padding:2px 8px;border-radius:6px;font-size:12px;font-weight:700;background:#e2ecf8;color:#124074}
.badge.rev{background:#fee2e2;color:#991b1b}
.badge.dup{background:#fef3c7;color:#92400e}
.badge.fix{background:#dcfce7;color:#166534}
.badge.tl{background:#e0e7ff;color:#3730a3}
.path{font-family:ui-monospace,Consolas,monospace;font-size:12.5px;color:#475569;word-break:break-all}
.verdict{margin:6px 0;font-weight:500}
.pair-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:10px;margin-top:8px}
.pair-box{border:1px solid #e2e8f0;border-radius:8px;padding:10px;background:#fafcff}
table.metrics,table.healthy{width:100%;border-collapse:collapse;margin-top:8px;font-size:13px}
table.metrics th,table.metrics td,table.healthy th,table.healthy td{padding:5px 8px;border:1px solid #e2e8f0;text-align:left;vertical-align:top}
table.metrics th,table.healthy th{background:#f8fafc;font-weight:600}
.pager{display:flex;gap:8px;align-items:center;margin:10px 0}
.pager button{padding:5px 10px;border:1px solid #cbd7e6;border-radius:6px;background:#fff;cursor:pointer}
.pager button:disabled{opacity:.45;cursor:default}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12.5px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:10px}
.empty{padding:24px;text-align:center;color:#50657d;background:#fff;border:1px dashed #cbd7e6;border-radius:10px}
"""

_REPORT_JS = """
const healthyData = JSON.parse(document.getElementById('healthy-data').textContent || '[]');
const pills = [...document.querySelectorAll('.pill[data-filter]')];
const cards = [...document.querySelectorAll('.card[data-bucket]')];
const searchEl = document.getElementById('q');
const familyEl = document.getElementById('family');
const actionPane = document.getElementById('actionable-pane');
const healthyPane = document.getElementById('healthy-pane');
const healthyBody = document.getElementById('healthy-body');
const healthyMeta = document.getElementById('healthy-meta');
const prevBtn = document.getElementById('h-prev');
const nextBtn = document.getElementById('h-next');
const PAGE = 100;
let activeFilter = 'ACTIONABLE';
let healthyPage = 0;

function renderHealthy() {
  const q = (searchEl.value || '').trim().toLowerCase();
  const fam = familyEl.value || '';
  const matched = healthyData.filter(row => {
    if (fam && row[1] !== fam) return false;
    if (q && !row.join(' ').toLowerCase().includes(q)) return false;
    return true;
  });
  const totalPages = Math.max(1, Math.ceil(matched.length / PAGE));
  if (healthyPage >= totalPages) healthyPage = totalPages - 1;
  if (healthyPage < 0) healthyPage = 0;
  const start = healthyPage * PAGE;
  const slice = matched.slice(start, start + PAGE);
  healthyBody.replaceChildren();
  for (const r of slice) {
    const tr = document.createElement('tr');
    for (const val of [r[0], r[1] + '/' + r[2], r[3] || '—', r[4]]) {
      const td = document.createElement('td');
      td.textContent = val;
      tr.appendChild(td);
    }
    healthyBody.appendChild(tr);
  }
  healthyMeta.textContent = matched.length + ' healthy file(s) · Page ' + (healthyPage + 1) + ' / ' + totalPages;
  prevBtn.disabled = healthyPage <= 0;
  nextBtn.disabled = healthyPage + 1 >= totalPages;
}

function apply() {
  const q = (searchEl.value || '').trim().toLowerCase();
  const fam = familyEl.value || '';
  const showHealthy = activeFilter === 'HEALTHY';
  actionPane.hidden = showHealthy;
  healthyPane.hidden = !showHealthy;
  if (showHealthy) {
    renderHealthy();
    return;
  }
  for (const c of cards) {
    const matchBucket = activeFilter === 'ACTIONABLE' || c.dataset.bucket === activeFilter;
    const matchFam = !fam || c.dataset.family === fam;
    const matchQ = !q || c.textContent.toLowerCase().includes(q);
    c.hidden = !(matchBucket && matchFam && matchQ);
  }
}

for (const p of pills) {
  p.addEventListener('click', () => {
    activeFilter = p.dataset.filter;
    for (const other of pills) other.classList.toggle('active', other === p);
    healthyPage = 0;
    apply();
  });
}
searchEl.addEventListener('input', () => { healthyPage = 0; apply(); });
familyEl.addEventListener('change', () => { healthyPage = 0; apply(); });
prevBtn.addEventListener('click', () => { healthyPage--; renderHealthy(); });
nextBtn.addEventListener('click', () => { healthyPage++; renderHealthy(); });
function jump() {
  const id = location.hash.slice(1);
  if (!id) return;
  const el = document.getElementById(id);
  if (el) {
    activeFilter = 'ACTIONABLE';
    for (const p of pills) p.classList.toggle('active', p.dataset.filter === 'ACTIONABLE');
    apply();
    el.scrollIntoView();
  }
}
window.addEventListener('hashchange', jump);
apply();
jump();
"""


class Session:
    def __init__(self, audit, rows, selection, *, auto=False, views=None):
        self.name = datetime.now().strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4)
        self.folder = audit.state / "IntegrityReports" / self.name
        self.report = self.folder / "integrity_report.html"
        self.log = self.folder / "integrity_log.html"
        self.selection = dict(selection, sync_cdn=False)
        self.root = audit.resources
        self.state_dir = audit.state
        self.events = []
        self.initial = {}
        self.previews = {}
        self.revision = 0
        self.message = ""
        self.rows: list = []
        self.entries: list[TriageEntry] = []
        self.decisions: list[Decision] = []
        self.by_path: dict[str, TriageEntry] = {}
        self.by_key: dict[str, Decision] = {}
        self.duplicate_groups: tuple[duplicates.DuplicateGroup, ...] = ()
        self.duplicate_receipts: list[tuple[Path, dict]] = []
        self.bucket_counts: dict[str, int] = {}
        self.review_groups: dict[str, list[TriageEntry]] = {}
        self.audio_unverified_count: int = 0
        self.history: dict[str, dict] = {}
        self.journal_warnings: list[str] = []
        self.complete = True
        self.summary = ""
        self.refresh(audit, rows, views=views)
        if auto and not audit.cancelled:
            self.message += self.open(self.report)

    def open(self, path):
        try:
            if webbrowser.open(path.resolve().as_uri()):
                return ""
        except (OSError, webbrowser.Error):
            pass
        return f"\nFailed to open browser.\n{self.report}\n{self.log}"

    def _assess_row(self, audit, row, views_map):
        pair = views_map.get(_norm_path(row.item.path)) if views_map else None
        local_v, jp_v = pair if pair else (None, None)
        d = assess_from_views(audit, row, view=local_v, jp=jp_v)
        preview = self.previews.get(d.key)
        if preview and d.action in {"Review", "Independent"}:
            revised = assess_from_views(audit, row, view=local_v, jp=jp_v, review=preview.review)
            if revised.action in ("Translate", "Repair") and revised.binding == preview.binding:
                d = revised
                d.reason = "Manual mapping preview · " + d.reason
                d.evidence["preview"] = preview.evidence["preview"]
        d.local = d.jp = None
        return d

    def _rebuild_indices(self, audit):
        self.rows = [e.row for e in self.entries]
        self.decisions = [e.decision for e in self.entries]
        self.by_path = {_norm_path(e.path): e for e in self.entries}
        # Only non-duplicate keys go into by_key so duplicate pairs never silently overwrite each other.
        self.by_key = {e.key: e.decision for e in self.entries if not e.row.item.duplicate}
        self.duplicate_groups = duplicates.group_duplicates(self.rows)
        counts_map = Counter(e.bucket for e in self.entries)
        self.bucket_counts = {b: counts_map.get(b, 0) for b in ALL_BUCKETS}
        rev_groups: dict[str, list[TriageEntry]] = defaultdict(list)
        for e in self.entries:
            if e.bucket == BUCKET_NEEDS_REVIEW:
                rev_groups[e.review_cause or REVIEW_MAPPING_CONFLICT].append(e)
        self.review_groups = dict(rev_groups)
        self.audio_unverified_count = sum(1 for e in self.entries if getattr(e.row, "audio_unverified", ()))
        self._reload_journals(audit)

    def _reload_journals(self, audit):
        self.history = {}
        self.journal_warnings = []
        families, ids = self.selection.get("families"), self.selection.get("ids")
        scope = self.selection.get("scope")
        for r in state.records(audit.state, audit.resources, strict=False, warnings=self.journal_warnings):
            if (
                (not families or FAMILIES[r["family"]] in families)
                and (ids is None or r["sid"] in ids)
                and (not scope or Path(r["path"]).is_relative_to(scope))
            ):
                self.history[r["key"]] = r
        self.duplicate_receipts = duplicates.list_duplicate_receipts(
            audit.state, audit.resources, strict=False, warnings=self.journal_warnings
        )

    def refresh(self, audit, rows, *, views=None):
        views_map = {_norm_path(k): v for k, v in views.items()} if views else None
        self.entries = []

        def inspect(row):
            d = self._assess_row(audit, row, views_map)
            return classify_triage_entry(row, d)

        for entry in audit.parallel(
            rows,
            inspect,
            summary=lambda e: e.row,
            timeout_factory=lambda row, err: classify_triage_entry(row, Decision(row, reason=str(err))),
        ):
            self.entries.append(entry)
            self.initial.setdefault(
                entry.path, (entry.row.status, entry.decision.reason, entry.decision.evidence)
            )
        self.complete = not audit.cancelled
        self._rebuild_indices(audit)
        self.revision += 1
        self.events.append((state.now(), "Scan", len(self.entries), self.complete))
        self.render()

    def refresh_metadata(self, audit):
        """0-scan refresh for metadata-only actions (EXPORT, IMPORT, STOP, CHECK, SEND, REQUEUE)."""
        self._reload_journals(audit)
        # Re-classify entries whose preview state may have changed without re-opening bundles.
        updated: list[TriageEntry] = []
        for e in self.entries:
            preview = self.previews.get(e.key)
            if preview and not e.row.item.duplicate and e.decision.action in {"Review", "Independent"}:
                d = assess_from_views(audit, e.row, review=preview.review)
                if d.action in ("Translate", "Repair") and d.binding == preview.binding:
                    d.reason = "Manual mapping preview · " + d.reason
                    d.evidence["preview"] = preview.evidence["preview"]
                    d.local = d.jp = None
                    updated.append(classify_triage_entry(e.row, d))
                    continue
            updated.append(e)
        self.entries = updated
        self._rebuild_indices(audit)
        self.revision += 1
        self.render()

    def refresh_sids(self, audit, family_sids: set[tuple[str, str]]):
        """Targeted <1s refresh re-inspecting ONLY affected (family, sid) groups."""
        if not family_sids:
            self.refresh_metadata(audit)
            return list(self.rows)
        affected_keys = {f"{fam}/{sid}" for fam, sid in family_sids}
        kept = [e for e in self.entries if e.key not in affected_keys]
        by_fam: dict[str, set[str]] = defaultdict(set)
        for fam, sid in family_sids:
            by_fam[fam].add(sid)

        new_entries: list[TriageEntry] = []
        scope = self.selection.get("scope")
        for fam_name, sids in by_fam.items():
            triples = bundle_integrity.check_integrity_with_views(
                audit, families=(FAMILIES[fam_name],), ids=sids, scope=scope
            )
            views_map = {_norm_path(row.item.path): (lv, jv) for row, lv, jv in triples}
            for row, _lv, _jv in triples:
                d = self._assess_row(audit, row, views_map)
                entry = classify_triage_entry(row, d)
                new_entries.append(entry)
                self.initial.setdefault(
                    entry.path, (row.status, d.reason, d.evidence)
                )
        self.entries = sorted((*kept, *new_entries), key=lambda e: str(e.row.item.relative).casefold())
        self.complete = not audit.cancelled
        self._rebuild_indices(audit)
        self.revision += 1
        self.events.append((state.now(), "Targeted Refresh", sorted(affected_keys), self.complete))
        self.render()
        return list(self.rows)

    def _review(self, audit, key):
        d = self.by_key.get(key)
        digest = d.row.sha[:12] if d and d.row.sha else "unknown"
        return story_config.checked(audit.state / "repair_reviews" / (key.replace("/", "-") + "-" + digest + ".json"))

    def _review_exists(self, key) -> bool:
        d = self.by_key.get(key)
        if not d or not d.row.sha:
            return False
        path = self.state_dir / "repair_reviews" / (key.replace("/", "-") + "-" + d.row.sha[:12] + ".json")
        return path.is_file()

    def groups(self):
        groups = {action: [] for action in ACTIONS}
        if not self.complete:
            return groups
        for k, d in self.by_key.items():
            if self.history.get(k, {}).get("phase") not in (None, "Undone", "Installed"):
                continue
            if "preview" in d.evidence:
                groups[REBUILD].append(k)
                if self._review_exists(k):
                    groups[IMPORT].append(k)
                continue
            if d.action in LABELS:
                groups[LABELS[d.action]].append(k)
            if d.action in {"Review", "Independent"}:
                if d.review:
                    groups[EXPORT].append(k)
                    if self._review_exists(k):
                        groups[IMPORT].append(k)
                if d.row.item.global_sha and not d.row.cdn_sha:
                    groups[SYNC].append(k)
        for k, r in self.history.items():
            phase = r["phase"]
            if phase != "Undone":
                groups[UNDO].append(k)
            for action in {
                "Pending": (SEND,),
                "Running": (COLLECT, STOP),
                "Ready": (COLLECT,),
                "Installing": (RECOVER,),
                "QC Blocked": (REQUEUE,),
                "Review": (REQUEUE,),
                "Pending CDN Translation": (QUEUE,),
                "Verified No Text": (CHECK,),
            }.get(phase, ()):
                groups[action].append(k)
        return groups

    def parts(self, key):
        r = self.history.get(key)
        if r and r["phase"] not in {"Undone", "Installed"}:
            return repair_story.pending(r)
        return self.by_key[key].parts if key in self.by_key else {}

    def describe(self, action, keys):
        total = counts({k: self.parts(k) for k in keys})
        return f"{total}\n{IMPACT.get(action, action)}"

    def target_paths_for_keys(self, keys) -> tuple[Path, ...]:
        """Return all filesystem paths affected by keys (including detached repair records)."""
        paths: list[Path] = []
        seen: set[str] = set()
        for key in keys:
            candidates = []
            if key in self.by_key:
                candidates.append(self.by_key[key].row.item.path)
            rec = self.history.get(key)
            if rec and rec.get("path"):
                candidates.append(Path(rec["path"]))
            for p in candidates:
                norm = _norm_path(p)
                if norm not in seen:
                    seen.add(norm)
                    paths.append(p)
        return tuple(paths)

    def bucket_entries(self, bucket: str) -> list[TriageEntry]:
        return [e for e in self.entries if e.bucket == bucket]

    def actionable_count(self) -> int:
        return sum(self.bucket_counts.get(b, 0) for b in ACTIONABLE_BUCKETS)

    def render(self):
        total_files = len(self.entries)
        healthy_n = self.bucket_counts.get(BUCKET_HEALTHY, 0)
        actionable_n = self.actionable_count()
        dup_pairs_n = len(self.duplicate_groups)
        groups = self.groups()
        pending_n = len(groups[SEND])

        summary_bits = [f"Scanned {total_files:,}", f"Healthy {healthy_n:,}", f"Actionable {actionable_n:,}"]
        if dup_pairs_n:
            summary_bits.append(f"Duplicate pairs {dup_pairs_n:,}")
        if pending_n:
            summary_bits.append(f"Pending dispatch {pending_n:,}")
        if self.audio_unverified_count:
            summary_bits.append(f"Audio info {self.audio_unverified_count:,}")
        self.summary = " · ".join(summary_bits)

        nonce = secrets.token_urlsafe(18)
        csp = (
            f"default-src 'none'; base-uri 'none'; form-action 'none'; "
            f"style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'"
        )

        # Build filter pills
        pill_html = [
            f'<button type="button" class="pill active" data-filter="ACTIONABLE">Actionable ({actionable_n:,})</button>'
        ]
        for b in ACTIONABLE_BUCKETS:
            cnt = self.bucket_counts.get(b, 0)
            if not cnt:
                continue
            label = f"{BUCKET_LABELS[b]} ({dup_pairs_n:,} pairs)" if b == BUCKET_DUPLICATE_PAIR else f"{BUCKET_LABELS[b]} ({cnt:,})"
            cls = "pill warn" if b in (BUCKET_NEEDS_REVIEW, BUCKET_DUPLICATE_PAIR) else "pill"
            pill_html.append(f'<button type="button" class="{cls}" data-filter="{escape(b)}">{escape(label)}</button>')
        pill_html.append(
            f'<button type="button" class="pill ok" data-filter="HEALTHY">Healthy ({healthy_n:,})</button>'
        )
        if self.audio_unverified_count:
            pill_html.append(
                f'<span class="pill info">Audio banks absent locally: {self.audio_unverified_count:,} (info only)</span>'
            )

        # Render Actionable Cards (NO raw <pre> JSON dumps; paired cards for duplicates)
        cards_html: list[str] = []
        log_entries_html: list[str] = []
        healthy_rows: list[list[str]] = []
        healthy_log_rows: list[str] = []
        anchors: dict[str, str] = {}

        # 1. Duplicate Pairs rendered as side-by-side cards
        for idx, grp in enumerate(self.duplicate_groups):
            aid = f"dup-{idx}"
            anchors[grp.key] = aid
            box_html = []
            for r in grp.rows:
                rec_tag = " · Recommended keep" if (grp.recommended_keep and _norm_path(r.item.path) == _norm_path(grp.recommended_keep)) else ""
                untr = sum(1 for f in getattr(r, "findings", ()) if getattr(f, "status", "") == "UNTRANSLATED_JP")
                box_html.append(
                    "<div class='pair-box'>"
                    f"<div class='path'>{escape(str(r.item.relative))}</div>"
                    f"<div><strong>{escape(r.provenance or 'Unknown')}</strong>{escape(rec_tag)}</div>"
                    f"<div class='meta'>Size {r.size:,} B · SHA {escape(r.sha[:12] if r.sha else '—')} · Untranslated JP {untr}</div>"
                    "</div>"
                )
            cards_html.append(
                f'<article class="card" id="{aid}" data-bucket="{BUCKET_DUPLICATE_PAIR}" data-family="{escape(grp.family)}">'
                f'<div class="card-head"><div><span class="badge dup">Duplicate Pair · {escape(grp.pattern)}</span> '
                f'<strong>{escape(grp.key)}</strong></div>'
                f'<a href="integrity_log.html#{aid}">Technical Log →</a></div>'
                '<div class="verdict">PrincessRedirector loads only one file per ID — archive redundant copies to .bak to avoid shadowing.</div>'
                f'<div class="pair-grid">{"".join(box_html)}</div></article>'
            )
            log_entries_html.append(
                f'<details id="{aid}" open><summary>Duplicate Pair · {escape(grp.key)} ({escape(grp.pattern)})</summary>'
                f'<a href="integrity_report.html#{aid}">← Summary</a>'
                + _pre([{"path": str(r.item.path), "sha": r.sha, "size": r.size, "provenance": r.provenance, "status": r.status} for r in grp.rows])
                + "</details>"
            )

        # 2. All non-duplicate entries ordered by bucket priority
        bucket_rank = {b: i for i, b in enumerate(ALL_BUCKETS)}
        non_dup = [e for e in self.entries if e.bucket != BUCKET_DUPLICATE_PAIR]
        non_dup.sort(key=lambda e: (bucket_rank.get(e.bucket, 99), e.review_cause, e.key, e.path))

        for idx, e in enumerate(non_dup):
            row, d = e.row, e.decision
            item = row.item
            aid = f"f-{idx}"
            anchors.setdefault(e.key, aid)
            if e.bucket == BUCKET_HEALTHY:
                healthy_rows.append([str(item.relative), item.family.name, item.sid, e.provenance, row.status])
                healthy_log_rows.append(
                    f"<tr><td>{escape(str(item.relative))}</td><td>{escape(e.provenance)}</td>"
                    f"<td>{escape(row.status)}</td><td><code>{escape(row.sha[:12])}</code></td>"
                    f"<td><code>{escape((row.cdn_sha or '—')[:12])}</code></td></tr>"
                )
                continue

            badge_cls = (
                "rev" if e.bucket == BUCKET_NEEDS_REVIEW else
                "tl" if e.bucket in (BUCKET_JP_ONLY_GLOBAL, BUCKET_UNTRANSLATED_JP) else "fix"
            )
            badge_text = f"{BUCKET_LABELS[e.bucket]}" + (f" · {e.review_cause}" if e.review_cause else "")
            sec = f" · Also: {', '.join(e.secondary_flags)}" if e.secondary_flags else ""
            verdict = d.reason or row.reason or BUCKET_LABELS[e.bucket]
            if len(verdict) > 320:
                verdict = verdict[:317] + "..."
            cards_html.append(
                f'<article class="card" id="{aid}" data-bucket="{escape(e.bucket)}" data-family="{escape(item.family.name)}">'
                f'<div class="card-head"><div><span class="badge {badge_cls}">{escape(badge_text)}</span> '
                f'<strong>{escape(e.key)}</strong> <span class="meta">{escape(e.provenance)}{escape(sec)}</span></div>'
                f'<a href="integrity_log.html#{aid}">Technical Log →</a></div>'
                f'<div class="path">{escape(str(item.relative))}</div>'
                f'<div class="verdict">{escape(verdict)}</div>'
                f'{_compact_metrics_table(d.evidence)}</article>'
            )
            tech = dict(
                path=e.path,
                bucket=e.bucket,
                review_cause=e.review_cause,
                provenance=e.provenance,
                status=row.status,
                action=d.action,
                TruthVersion=getattr(item.source, "version", None),
                manifest=getattr(item.source, "signature", None),
                sha_installed=row.sha,
                sha_global=item.global_sha or None,
                sha_jp=row.cdn_sha,
                cdn_warning=row.cdn_warning,
                audio_unverified=row.audio_unverified,
                secondary_flags=e.secondary_flags,
                base=d.base,
                outside=d.outside,
                remaining_parts=len(self.parts(e.key)),
                phase=self.history.get(e.key, {}).get("phase"),
                evidence=d.evidence,
                reason=d.reason,
            )
            log_entries_html.append(
                f'<details id="{aid}"><summary>{escape(badge_text)} · {escape(e.key)} · {escape(row.status)}</summary>'
                f'<a href="integrity_report.html#{aid}">← Summary</a>'
                + _pre(tech)
                + "</details>"
            )

        actionable_body = (
            "".join(cards_html)
            if cards_html
            else '<div class="empty">All installed bundles are healthy. No repairs needed.</div>'
        )

        # History & Active Repair Jobs section
        history_cards = []
        for k, r in sorted(self.history.items()):
            rem = len(repair_story.pending(r))
            history_cards.append(
                f"<tr><td>{escape(k)}</td><td><strong>{escape(r['phase'])}</strong></td>"
                f"<td>{escape(r.get('action', ''))}</td><td>{rem}</td>"
                f"<td>{escape(r.get('updated', r.get('created', '')))}</td></tr>"
            )
        history_html = (
            "<section class='card'><h2>Repair Jobs & History</h2>"
            "<table class='healthy'><thead><tr><th>Episode</th><th>Phase</th><th>Action</th><th>Pending Segments</th><th>Updated</th></tr></thead>"
            "<tbody>" + "".join(history_cards) + "</tbody></table></section>"
            if history_cards else ""
        )

        fam_options = "".join(f'<option value="{escape(f)}">{escape(f.upper())}</option>' for f in sorted(FAMILIES))
        report_html = (
            "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<meta http-equiv='Content-Security-Policy' content=\"{csp}\">"
            f"<title>Misora Installation Integrity</title><style nonce='{nonce}'>{_REPORT_CSS}</style></head><body>"
            "<div class='wrap'><header class='top'>"
            "<h1>Misora Installation Integrity</h1>"
            f"<p class='meta'>{escape(self.name)} · {RULES} · rev #{self.revision} · {escape(state.now())} · "
            f"{'Complete scan' if self.complete else 'Interrupted scan'} · "
            f"<a href='integrity_log.html'>Open Technical Log →</a></p>"
            f"<div class='path'>{escape(str(self.root))}</div>"
            f"<div class='kpis'>{''.join(pill_html)}</div>"
            "<div class='toolbar'>"
            "<input id='q' type='search' placeholder='Filter by episode ID, path, provenance, or reason…'>"
            f"<select id='family'><option value=''>All families</option>{fam_options}</select>"
            "</div></header>"
            f"<main id='actionable-pane'>{actionable_body}{history_html}</main>"
            "<section id='healthy-pane' hidden>"
            "<div class='pager'><button type='button' id='h-prev'>‹ Prev</button>"
            "<span id='healthy-meta' class='meta'></span>"
            "<button type='button' id='h-next'>Next ›</button></div>"
            "<table class='healthy'><thead><tr><th>Relative Path</th><th>Episode</th><th>Provenance</th><th>Status</th></tr></thead>"
            "<tbody id='healthy-body'></tbody></table></section>"
            f"<script id='healthy-data' type='application/json' nonce='{nonce}'>{_json_script_payload(healthy_rows)}</script>"
            f"<script nonce='{nonce}'>{_REPORT_JS}</script></div></body></html>"
        )

        timeline_html = "".join(
            f"<div class='card'><div class='meta'>{escape(str(ev[0]))} · <strong>{escape(str(ev[1]))}</strong></div>"
            f"{_pre(ev[2:])}</div>"
            for ev in self.events
        )
        healthy_log_section = (
            "<details><summary>Healthy File Digests (" + f"{len(healthy_log_rows):,}" + ")</summary>"
            "<table class='healthy'><thead><tr><th>Path</th><th>Provenance</th><th>Status</th><th>Installed SHA</th><th>JP SHA</th></tr></thead>"
            "<tbody>" + "".join(healthy_log_rows) + "</tbody></table></details>"
            if healthy_log_rows else ""
        )
        log_html = (
            "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<meta http-equiv='Content-Security-Policy' content=\"{csp}\">"
            f"<title>Misora Technical Integrity Log</title><style nonce='{nonce}'>{_REPORT_CSS}</style></head><body>"
            "<div class='wrap'><header class='top'>"
            "<h1>Misora Technical Integrity Log</h1>"
            f"<p class='meta'>{escape(self.name)} · {RULES} · rev #{self.revision} · {escape(state.now())} · "
            "<a href='integrity_report.html'>← Back to Integrity Report</a></p>"
            f"<div class='path'>{escape(str(self.root))}</div>"
            f"<p>{escape(self.summary)}</p></header>"
            f"<h2>Action Timeline</h2>{timeline_html}"
            f"<h2>Non-Healthy Technical Evidence ({len(log_entries_html):,})</h2>{''.join(log_entries_html)}"
            f"{history_html}{healthy_log_section}</div></body></html>"
        )

        write_bytes_atomic(story_config.checked(self.log), log_html.encode("utf-8"))
        write_bytes_atomic(story_config.checked(self.report), report_html.encode("utf-8"))

    def _one(self, audit, action, key, cache):
        r = self.history.get(key)
        if action == UNDO:
            state.undo(audit, r)
        elif action == RECOVER:
            state.recover_install(audit, r)
        elif action == REQUEUE:
            state.requeue_qc_blocked(audit, r)
        elif action == CHECK:
            state.verify(audit, r)
            if state._proofs(audit.config_path).get(r["proof_id"]) != r["proof"]:
                raise ValueError("Proof missing from config")
        elif action == STOP:
            r["phase"] = "Pending"
            state.save(audit, r)
        elif action == COLLECT:
            repair_story.collect(audit, r, cache)
        elif action == QUEUE and r and r["phase"] == "Pending CDN Translation":
            _, _, r["draft"] = state.stage(audit, r)
            r["phase"] = "Pending"
            state.save(audit, r)
        else:
            d = self.by_key[key]
            if action == EXPORT:
                path = self._review(audit, key)
                write_bytes_atomic(path, d.review, overwrite=True)
                return str(path)
            if action == IMPORT:
                d = assess(audit, d.row, regional_merge.load_review(self._review(audit, key)))
                if d.action not in ("Translate", "Repair"):
                    raise ValueError(d.reason)
                d.evidence["preview"] = dict(
                    installed={s.key: regional_merge._value(s) for s in d.local.slots},
                    result=d.expected, base=d.base, unmapped=[])
                d.local = d.jp = None
                self.previews[key] = d
                return "Mapping preview updated. Review before applying."
            if action == REBUILD and self.previews[key].binding != d.binding:
                raise ValueError("Mapping changed. Review again.")
            r = state.prepare(audit, d)
            self.previews.pop(key, None)
        return r["phase"] + (f" · {len(r['accepted'])}/{len(r['parts'])}" if r.get("parts") else "")

    def _apply(self, audit, action, keys, via, publish):
        current = {r["key"]: r for r in state.records(audit.state, audit.resources, strict=False)}
        cache, libraries, ready = {}, {}, []
        for key in keys:
            if audit.cancelled:
                raise ValueError("Cancelled")
            try:
                if current.get(key) != self.history.get(key):
                    raise ValueError("Repair state changed. Refresh first.")
                if action not in {CHECK, EXPORT, IMPORT, STOP, REQUEUE}:
                    family, sid = key.split("/")
                    if family not in libraries:
                        if not audit.paths.work_dir or not audit.paths.cdn_root:
                            raise ValueError("Configure work_dir and cdn_root")
                        lib = Library(audit.paths, False, FAMILIES[family], interactive=True)
                        lib.scan(inspect_ids=set())
                        libraries[family] = lib
                    lib = libraries[family]
                    if lib.corrupt_runs or sid in lib.busy:
                        raise ValueError("Active or unreadable Auto Story job")
                if action == SEND:
                    ready.append(current[key])
                    continue
                result = self._one(audit, action, key, cache)
                self.events.append((state.now(), action, key, result))
            except Exception as exc:
                if action == SEND:
                    raise
                self.events.append((state.now(), action, key, "Failed", str(exc)))
        if ready:
            dest = repair_story.send(audit, ready, via, publish=publish)
            self.events.append((state.now(), action, via, dest))

    def run(self, audit, action, keys, via="agent", publish=False):
        if action == SEND and via not in {"agent", "zip", "hybrid", "web"}:
            raise ValueError(f"Invalid dispatch transport: {via!r}. Choose agent, zip, hybrid, or web.")
        allowed = self.groups().get(action, ())
        if (not keys or len(set(keys)) != len(keys) or set(keys) - set(allowed)
                or audit.read_only or _norm_path(audit.resources) != _norm_path(self.root)):
            raise ValueError("Invalid or stale selection")
        start = len(self.events)
        self.events.append((state.now(), action, list(keys), self.describe(action, keys)))
        try:
            if action == SYNC:
                audit.candidates(ids={k.split("/")[1] for k in keys}, sync_cdn=True,
                                 families=tuple({FAMILIES[k.split("/")[0]] for k in keys}))
            else:
                with story_config.lock(ensure_safe_directory(audit.state)):
                    self._apply(audit, action, keys, via, publish)
        except Exception as exc:
            self.events.append((state.now(), action, "Failed", str(exc)))
        results = self.events[start + 1:]
        errors = [e for e in results if "Failed" in e]
        self.message = f"{action} · {len(errors)} failed\n" + "\n".join(
            " · ".join(map(str, e[2:])) for e in (errors or results)[:5])
        try:
            if action in _METADATA_ONLY_ACTIONS:
                self.refresh_metadata(audit)
                return tuple(self.rows)
            affected = {tuple(k.split("/", 1)) for k in keys if "/" in k}
            return tuple(self.refresh_sids(audit, affected))
        except Exception as exc:
            self.complete = False
            self.events.append((state.now(), "Refresh failed", str(exc)))
            self.render()
            raise


def _prompt_transport(*, cfg_path: Path | None = None) -> tuple[str, bool] | None:
    """Validate dispatch transport upfront and show current ADV Wrap/PA-04 status clearly."""
    if cfg_path is not None:
        try:
            wf = story_config.load_misora_config(cfg_path).get("story_workflow", {})
            w_st = "ON" if wf.get("word_wrap") else "OFF"
            b_st = "ON" if wf.get("auto_insert_box") else "OFF"
            print(f"  Current ADV settings: Auto Word Wrap={w_st} · PA-04 Auto Insert Box={b_st} (Repair preserves layout; change in Option 5)")
        except Exception:
            pass
    while True:
        raw = input("Dispatch mode [agent / zip / hybrid / web] (default: agent, 0 to cancel) > ").strip().lower()
        if raw == "0":
            return None
        via = raw or "agent"
        if via not in {"agent", "zip", "hybrid", "web"}:
            print("Invalid transport. Enter agent, zip, hybrid, or web.")
            continue
        if via == "web":
            if input("Confirm publishing repair job to GitHub Web board [y/N] > ").strip().lower() != "y":
                return None
            return via, True
        return via, False


def _pick_keys(label: str, available: list[str]) -> list[str]:
    sample = ", ".join(available[:10]) + (f" … (+{len(available) - 10} more)" if len(available) > 10 else "")
    print(f"\n{label} ({len(available)} episode(s)): {sample}")
    mode = input("Select [A] All (default) | [S] Specific IDs | [0] Cancel > ").strip().lower()
    if mode == "0":
        return []
    if mode in ("", "a", "all", "*"):
        return list(available)
    if mode in ("s", "select"):
        print("Available:", ", ".join(available))
        raw = input("Enter comma-separated family/ID (or bare ID) > ").strip()
        picked = []
        by_sid = {k.split("/", 1)[1]: k for k in available if "/" in k}
        for token in (t.strip() for t in raw.split(",") if t.strip()):
            if token in available:
                picked.append(token)
            elif token in by_sid:
                picked.append(by_sid[token])
            else:
                print(f"Unknown or ineligible ID: {token}")
                return []
        return list(dict.fromkeys(picked))
    return []


def manage_active_jobs_cli(audit, choose, *, return_mutated: bool = False, launch: bool = True):
    """Zero-scan (<50 ms) Repair Job & Duplicate Undo manager."""
    mutated_sids: set[tuple[str, str]] = set()
    while True:
        warnings: list[str] = []
        recs = {r["key"]: r for r in state.records(audit.state, audit.resources, strict=False, warnings=warnings)}
        dup_receipts = [
            (p, d) for p, d in duplicates.list_duplicate_receipts(
                audit.state, audit.resources, strict=False, warnings=warnings
            )
            if d.get("phase") == "Archived"
        ]
        if warnings:
            for w in warnings[:5]:
                print("Warning:", w)
        by_phase: dict[str, list[str]] = defaultdict(list)
        undoable: list[str] = []
        for k, r in sorted(recs.items()):
            ph = r.get("phase", "")
            by_phase[ph].append(k)
            if ph != "Undone":
                undoable.append(k)

        summary = state.summarize_jobs(audit.state, audit.resources)
        print("\n" + "=" * 66)
        print("  ACTIVE REPAIR JOBS (Instant · No Bundle Scan)")
        print("=" * 66)
        print("  Status:", summary.one_line() or "No active repair jobs.")
        if dup_receipts:
            print(f"  Duplicate archive receipts (undoable): {len(dup_receipts)}")
        print("-" * 66)

        options = {}
        if summary.active_total:
            options[("Open Dashboard (HTML)", "Render and open unified HTML dashboard with batch cards and prompts.")] = (
                "__dashboard__", None
            )
        if by_phase["Pending"]:
            options[(f"Dispatch Pending Repair Job ({len(by_phase['Pending'])})", IMPACT[SEND])] = (SEND, by_phase["Pending"])
        if by_phase["Pending CDN Translation"]:
            options[(f"Queue Detached JP CDN ({len(by_phase['Pending CDN Translation'])})", IMPACT[QUEUE])] = (
                QUEUE, by_phase["Pending CDN Translation"]
            )
        collectable = by_phase["Running"] + by_phase["Ready"]
        if collectable:
            options[(f"Collect & Apply ({len(collectable)})", IMPACT[COLLECT])] = (COLLECT, collectable)
        qc_blocked = by_phase["QC Blocked"] + by_phase["Review"]
        if qc_blocked:
            options[(f"Re-queue QC Blocked ({len(qc_blocked)})", IMPACT[REQUEUE])] = (REQUEUE, qc_blocked)
        if by_phase["Installing"]:
            options[(f"Recover Interrupted Installation ({len(by_phase['Installing'])})", IMPACT[RECOVER])] = (
                RECOVER, by_phase["Installing"]
            )
        if by_phase["Running"]:
            options[(f"Stop Running Job ({len(by_phase['Running'])})", IMPACT[STOP])] = (STOP, by_phase["Running"])
        if by_phase["Verified No Text"]:
            options[(f"Re-check No-Text Proofs ({len(by_phase['Verified No Text'])})", IMPACT[CHECK])] = (
                CHECK, by_phase["Verified No Text"]
            )
        if undoable:
            options[(f"Undo Repair ({len(undoable)})", IMPACT[UNDO])] = (UNDO, undoable)
        if dup_receipts:
            options[(f"Undo Duplicate Archive ({len(dup_receipts)})", "Restore archived duplicate bundles from .bak.")] = (
                "__undo_dup__", dup_receipts
            )
        if not options:
            print("  No active repair jobs or undoable receipts.")
            return mutated_sids if return_mutated else 0

        picked = choose("Manage Repair Jobs", options)
        if not picked:
            return mutated_sids if return_mutated else 0
        action, payload = picked
        if action == "__dashboard__":
            dash = repair_story.open_repair_dashboard(audit.paths, enabled=launch)
            if dash is None:
                print("No active repair jobs to display in dashboard.")
            continue
        if action == "__undo_dup__":
            for idx, (_rpath, data) in enumerate(payload, 1):
                print(f"  {idx}. {data['family']}/{data['sid']} · archived {len(data['archived'])} copy(ies) · {data['created']}")
            ans = input("Restore [A] All | number | [0] Cancel > ").strip().lower()
            if ans == "0" or not ans:
                print("Cancelled.")
                continue
            targets = payload if ans in ("a", "all", "*") else (
                [payload[int(ans) - 1]] if ans.isdigit() and 1 <= int(ans) <= len(payload) else []
            )
            if not targets:
                print("Cancelled.")
                continue
            if input(f"Restore {len(targets)} duplicate archive receipt(s) from .bak [y/N] > ").strip().lower() != "y":
                print("Cancelled.")
                continue
            for rpath, data in targets:
                try:
                    restored = duplicates.undo_duplicate_resolution(audit, rpath)
                    mutated_sids.add((data["family"], data["sid"]))
                    print(f"Restored {data['family']}/{data['sid']}: {', '.join(str(p) for p in restored)}")
                except Exception as exc:
                    print(f"Undo failed for {data['family']}/{data['sid']}: {exc}")
            continue

        keys = _pick_keys(action, payload)
        if not keys:
            print("Cancelled.")
            continue
        via, publish = "agent", False
        if action == SEND:
            chosen = _prompt_transport(cfg_path=audit.config_path)
            if chosen is None:
                print("Cancelled.")
                continue
            via, publish = chosen
        if input(f"Confirm {action} for {len(keys)} episode(s) [y/N] > ").strip().lower() != "y":
            print("Cancelled.")
            continue
        cache = {}
        try:
            with story_config.lock(ensure_safe_directory(audit.state)):
                if action == SEND:
                    dest = repair_story.send(audit, [recs[k] for k in keys], via, publish=publish)
                    print("Dispatched:", dest)
                    repair_story.open_repair_dashboard(audit.paths, enabled=launch)
                else:
                    for key in keys:
                        r = recs[key]
                        try:
                            if action == QUEUE:
                                _, _, r["draft"] = state.stage(audit, r)
                                r["phase"] = "Pending"
                                state.save(audit, r)
                                print(f"Queued {key} (Pending)")
                            elif action == COLLECT:
                                repair_story.collect(audit, r, cache)
                                if r["phase"] == "Installed":
                                    mutated_sids.add((r["family"], r["sid"]))
                                print(f"Collected {key} -> {r['phase']}")
                            elif action == REQUEUE:
                                state.requeue_qc_blocked(audit, r)
                                print(f"Re-queued {key} -> Pending")
                            elif action == RECOVER:
                                state.recover_install(audit, r)
                                if r["phase"] == "Installed":
                                    mutated_sids.add((r["family"], r["sid"]))
                                print(f"Recovered {key} -> {r['phase']}")
                            elif action == STOP:
                                r["phase"] = "Pending"
                                state.save(audit, r)
                                print(f"Stopped {key} -> Pending")
                            elif action == CHECK:
                                state.verify(audit, r)
                                if state._proofs(audit.config_path).get(r["proof_id"]) != r["proof"]:
                                    raise ValueError("Proof missing from config")
                                print(f"Verified proof OK: {key}")
                            elif action == UNDO:
                                state.undo(audit, r)
                                mutated_sids.add((r["family"], r["sid"]))
                                print(f"Undone: {key}")
                        except Exception as exc:
                            print(f"{action} failed for {key}: {exc}")
        except Exception as exc:
            print(f"{action} failed:", exc)
