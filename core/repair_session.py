"""Shared integrity recap and explicit, episode-level actions for desktop and CLI."""
from collections import Counter
from datetime import datetime
from html import escape
import json
from pathlib import Path
import secrets
import webbrowser

from . import bundle_integrity, regional_merge, repair_state as state, repair_story, story_config
from .repair_plan import RULES, Decision, assess
from .story_family import FAMILIES
from .story_files import ensure_safe_directory, write_bytes_atomic
from .story_workflow import Library

REPAIR = "Auto Repair Global"
REPLACE = "Buang Global & gunakan CDN"
EMPTY = "Hapus & ingat · Verified No Text"
QUEUE = "Siapkan Auto Story"
SEND = "Pending Auto Story · Dispatch"
COLLECT = "Collect & Apply"
RECOVER = "Pulihkan instalasi"
STOP = "Stop job · simpan hasil valid"
UNDO = "Undo"
SYNC = "Sync CDN"
EXPORT = "Compare & Resolve · Export"
IMPORT = "Compare & Resolve · Pratinjau"
REBUILD = "Rebuild from CDN · Terapkan pemetaan"
INDEPENDENT = "Translate Japanese Only"
CHECK = "Periksa ulang bukti"
ACTIONS = (REPAIR, REPLACE, EMPTY, QUEUE, SEND, COLLECT, RECOVER, STOP, UNDO, SYNC,
           EXPORT, IMPORT, REBUILD, INDEPENDENT, CHECK)
LABELS = {"Repair": REPAIR, "Replace": REPLACE, "Empty": EMPTY, "Translate": QUEUE,
          "Independent": INDEPENDENT}
IMPACT = {
    REPAIR: "Isi kekurangan dari JP. Pasang jika lengkap, simpan draf jika masih ada JP.",
    REPLACE: "Tidak ditemukan teks Inggris yang dapat ditampilkan di game. Cadangkan dan lepaskan Global sekarang. Gunakan seluruh CDN JP. Pengiriman terpisah.",
    EMPTY: "Tidak ditemukan teks Inggris yang bermanfaat untuk game. CDN JP juga kosong. Cadangkan, hapus dari instalasi dan catat bukti dalam konfigurasi Misora.",
    QUEUE: "Tambahkan ke antrean lokal tanpa mengirim.",
    SEND: "Satu tugas untuk seluruh pilihan. Kirim hanya segmen JP yang belum selesai.",
    COLLECT: "Periksa publikasi Web yang terputus, simpan bagian valid dan pasang episode lengkap.",
    RECOVER: "Cocokkan hash file. Selesaikan pencatatan hasil atau kembalikan draf ke Ready untuk Collect & Apply.",
    STOP: "Abaikan balasan berikutnya. Tidak membatalkan pekerjaan di layanan eksternal.",
    UNDO: "Batalkan antrean, pulihkan cadangan bila ada dan cabut bukti tanpa teks.",
    IMPORT: "Validasi JSON dan tampilkan dampak pemetaan di rekap. Instalasi tetap utuh.",
    INDEPENDENT: "Antrekan hanya JP independen di instalasi. Konflik lain tetap belum selesai.",
    REBUILD: "Setujui pemetaan di rekap. Pertahankan terjemahan yang terpetakan, pasang jika lengkap.",
}


def counts(items):
    boxes, rows, segments = set(), set(), 0
    for key, parts in items.items():
        for part in parts.values():
            segments += 1
            if key.startswith("adv/"):
                boxes.add((key, part["box"]))
            else:
                rows.add((key, part["record"]))
    return f"{len(items)} episode · {len(boxes)} box · {len(rows)} baris · {segments} segmen"


def _pre(value):
    return "<pre>" + escape(json.dumps(value, ensure_ascii=False, indent=1, default=str)) + "</pre>"


def _table(evidence):
    data = [evidence.get(k, {}) for k in "GLJ"]
    fields = ("asset", "logical", "physical", "PRINT", "VO", "fields", "inactive", "languages", "samples", "sha")
    body = "".join("<tr><th>" + name + "</th>" + "".join(
        "<td>" + _pre(v[name] if name in v else "belum terverifikasi") + "</td>" for v in data)
        + "</tr>" for name in fields)
    return ("<table><tr><th>Bukti</th><th>Global</th><th>Instalasi</th><th>CDN JP</th></tr>"
            + body + "</table>")


_STYLE = """<meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1">
<style>body{font:16px/1.5 system-ui;color:#162b42;background:#f1f5fa;margin:3% auto;padding:0 4%;max-width:1160px}
h1{letter-spacing:-.04em}a{color:#12549a}details,header{padding:1em;background:white;margin:8px 0;border-radius:10px}
summary{cursor:pointer;font-weight:600}table{table-layout:fixed;border-collapse:collapse;width:100%}
td,th{padding:.4em;border:1px solid #ccc;vertical-align:top}pre,body{overflow-wrap:anywhere;white-space:normal}
pre{white-space:pre-wrap;font-size:14px}input,select{padding:.6em;margin:4px}small{color:#476280}</style>"""
_SCRIPT = """<script>
const filters=[...document.querySelectorAll('input,select')], cards=[...document.querySelectorAll('details')];
function apply(){for(const c of cards)c.hidden=filters.some(f=>f.value&&
 (f.id==='q'?!c.textContent.toLowerCase().includes(f.value.toLowerCase()):c.dataset[f.id]!==f.value))}
for(const f of filters)f.oninput=apply;
function jump(){const e=document.getElementById(location.hash.slice(1));if(e){e.open=true;e.scrollIntoView()}}
onhashchange=jump;jump()</script>"""


class Session:
    def __init__(self, audit, rows, selection, *, auto=True):
        self.name = datetime.now().strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4)
        self.folder = audit.state / "IntegrityReports" / self.name
        self.report = self.folder / "integrity_report.html"
        self.log = self.folder / "integrity_log.html"
        self.selection = dict(selection, sync_cdn=False)
        self.root = audit.resources
        self.events = []
        self.initial = {}
        self.previews = {}
        self.revision = 0
        self.message = ""
        self.refresh(audit, rows)
        if auto and not audit.cancelled:
            self.message += self.open(self.report)

    def open(self, path):
        try:
            if webbrowser.open(path.resolve().as_uri()):
                return ""
        except (OSError, webbrowser.Error):
            pass
        return f"\nBrowser gagal dibuka.\n{self.report}\n{self.log}"

    def refresh(self, audit, rows):
        self.decisions = []
        self.history = {}

        def inspect(row):
            d = assess(audit, row)
            preview = self.previews.get(d.key)
            if preview and d.action in {"Review", "Independent"}:
                revised = assess(audit, row, preview.review)
                if revised.action in ("Translate", "Repair") and revised.binding == preview.binding:
                    d = revised
                    d.reason = "Pratinjau pemetaan manual · " + d.reason
                    d.evidence["preview"] = preview.evidence["preview"]
            d.local = d.jp = None
            return d

        for d in audit.parallel(rows, inspect, summary=lambda d: d.row,
                                timeout_factory=lambda row, err: Decision(row, reason=str(err))):
            row = d.row
            self.decisions.append(d)
            self.initial.setdefault(str(row.item.path), (row.status, d.reason, d.evidence))
        self.complete = not audit.cancelled
        families, ids = self.selection.get("families"), self.selection.get("ids")
        for r in state.records(audit.state, audit.resources):
            if ((not families or FAMILIES[r["family"]] in families)
                    and (ids is None or r["sid"] in ids)
                    and (not self.selection.get("scope") or
                         Path(r["path"]).is_relative_to(self.selection["scope"]))):
                self.history[r["key"]] = r
        self.by_key = {d.key: d for d in self.decisions}
        self.revision += 1
        self.events.append((state.now(), "Scan", len(self.decisions), self.complete))
        self.render()

    def groups(self):
        groups = {action: [] for action in ACTIONS}
        if not self.complete:
            return groups
        for k, d in self.by_key.items():
            if self.history.get(k, {}).get("phase") not in (None, "Undone", "Installed"):
                continue
            if "preview" in d.evidence:
                groups[REBUILD].append(k)
                groups[IMPORT].append(k)
                continue
            if d.action in LABELS:
                groups[LABELS[d.action]].append(k)
            if d.action in {"Review", "Independent"}:
                if d.review:
                    groups[EXPORT].append(k)
                    groups[IMPORT].append(k)
                if d.row.item.global_sha and not d.row.cdn_sha:
                    groups[SYNC].append(k)
        for k, r in self.history.items():
            phase = r["phase"]
            if phase != "Undone":
                groups[UNDO].append(k)
            for action in {"Pending": (SEND,), "Running": (COLLECT, STOP), "Ready": (COLLECT,),
                           "Installing": (RECOVER,),
                           "Pending CDN Translation": (QUEUE,), "Verified No Text": (CHECK,)}.get(phase, ()):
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

    def render(self):
        categories = Counter(d.action for d in self.decisions)
        active = {k for k, r in self.history.items() if r["phase"] not in {"Undone", "Installed"}}
        total = counts({k: self.parts(k) for k in self.by_key.keys() | active})
        groups = self.groups()
        offered = {}
        for action, keys in groups.items():
            for key in keys:
                offered.setdefault(key, {})[action] = IMPACT.get(action, action)
        pending = counts({k: self.parts(k) for k in groups[SEND]})
        jobs = int(bool(groups[SEND]))
        overview = (f"{len(self.decisions)} file · {total} · {dict(categories)}"
                    f" | Siap dikirim bersama · {pending} · {jobs} tugas Agent")
        self.summary = overview
        header = (f"<p>{escape(self.name)} · {RULES} · #{self.revision} · {state.now()} · "
                  f"{'Scan lengkap' if self.complete else 'Scan terputus'}</p>"
                  f"<header>{escape(overview)}<p>{escape(str(self.root))}</p>"
                  "Konfirmasi tindakan di Misora. Satu tugas Agent untuk semua episode yang dipilih. "
                  "Muat ulang halaman setelah tindakan.</header>")
        filters = '<input id=q placeholder="ID, path, teks…">'
        for k, values in (("family", FAMILIES), ("status", {d.row.status for d in self.decisions}),
                          ("action", categories)):
            filters += f'<select id={k}><option value="">{k}</option>' + "".join(
                f"<option>{escape(v)}</option>" for v in sorted(values)) + "</select>"
        cards, logs, anchors = [], [], {}
        for i, d in enumerate(sorted(self.decisions, key=lambda x: (x.action, x.key))):
            row, item = d.row, d.row.item
            name = str(item.path)
            anchors[d.key] = f"f{i}"
            first = (f'<details id="f{i}" data-family="{escape(item.family.name)}" '
                     f'data-action="{escape(d.action)}" data-status="{escape(row.status)}"><summary>'
                     f'{escape(LABELS.get(d.action, d.action))} · {escape(d.key)} · {escape(row.status)}'
                     f'</summary>{escape(name)}<p>{escape(d.reason)}</p>')
            info = dict(TruthVersion=getattr(item.source, "version", None),
                        manifest=getattr(item.source, "signature", None), variants=item.siblings,
                        cdn=row.cdn_warning, status=row.reason, audio=row.audio_unverified,
                        mapping=d.provenance, outside=d.outside, base=d.base,
                        actions=offered.get(d.key, {}), preview=d.evidence.get("preview"),
                        remaining=self.parts(d.key), phase=self.history.get(d.key, {}).get("phase"))
            cards.append(first + f'<a href="integrity_log.html#f{i}">Bukti teknis</a>'
                         + _table(d.evidence) + _pre(info) + "</details>")
            logs.append(first + f'<a href="integrity_report.html#f{i}">Rekap</a>'
                        + _pre(dict(initial=self.initial[name], current=d.evidence, **info)) + "</details>")
        history = "<h2>Riwayat, draf & antrean</h2>"
        for i, (k, r) in enumerate(sorted(self.history.items())):
            anchors.setdefault(k, f"h{i}")
            data = {field: v for field, v in r.items() if field not in ("review", "expected", "parts")}
            history += (f'<details id="h{i}" data-family="{escape(r["family"])}"><summary>{escape(k)} · '
                        f'{escape(r["phase"])}</summary>'
                        + _pre(dict(data, remaining=repair_story.pending(r), actions=offered.get(k, {})))
                        + "</details>")
        timeline = []
        for event in self.events:
            keys = event[2] if isinstance(event[2], list) else [event[2]]
            links = " ".join(f'<a href="integrity_report.html#{anchors[k]}">{escape(k)}</a>'
                             for k in keys if k in anchors)
            timeline.append(_pre(event) + links)
        for path, title, body in (
                (self.log, "Open Technical Log", '<a href="integrity_report.html">Rekap</a>'
                 + "".join(timeline) + "".join(logs)),
                (self.report, "Integritas instalasi", '<a href="integrity_log.html">Open Technical Log</a>'
                 + filters + "".join(cards))):
            html = "<!doctype html>" + _STYLE + f"<title>{title}</title><h1>{title}</h1>" + header
            write_bytes_atomic(story_config.checked(path), (html + body + history + _SCRIPT).encode())

    def _review(self, audit, key):
        digest = self.by_key[key].row.sha[:12]
        return story_config.checked(audit.state / "repair_reviews" / (key.replace("/", "-") + "-" + digest + ".json"))

    def _one(self, audit, action, key, cache):
        r = self.history.get(key)
        if action == UNDO:
            state.undo(audit, r)
        elif action == RECOVER:
            state.recover_install(audit, r)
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
                write_bytes_atomic(path, d.review, overwrite=False)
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
                return "Muat ulang rekap dan tinjau hasil sebelum menerapkan."
            if action == REBUILD and self.previews[key].binding != d.binding:
                raise ValueError("Pemetaan berubah. Tinjau ulang.")
            r = state.prepare(audit, d)
            self.previews.pop(key, None)
        return r["phase"] + (f" · {len(r['accepted'])}/{len(r['parts'])}" if r["parts"] else "")

    def _apply(self, audit, action, keys, via, publish):
        current = {r["key"]: r for r in state.records(audit.state, audit.resources)}
        cache, libraries, ready = {}, {}, []
        for key in keys:
            if audit.cancelled:
                raise ValueError("Cancelled")
            try:
                if current.get(key) != self.history.get(key):
                    raise ValueError("Repair state changed. Scan again.")
                if action not in {CHECK, EXPORT, IMPORT, STOP}:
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
        allowed = self.groups().get(action, ())
        if (not keys or len(set(keys)) != len(keys) or set(keys) - set(allowed)
                or audit.read_only or audit.resources != self.root):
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
        results = self.events[start+1:]
        errors = [e for e in results if "Failed" in e]
        self.message = f"{action} · {len(errors)} gagal\n" + "\n".join(
            " · ".join(map(str, e[2:])) for e in (errors or results)[:5])
        try:
            rows = tuple(bundle_integrity.check_integrity(audit, **self.selection))
            self.refresh(audit, rows)
        except Exception as exc:
            self.complete = False
            self.events.append((state.now(), "Rescan failed", str(exc)))
            self.render()
            raise
        return rows

    def cli(self, audit, choose):
        while True:
            groups = self.groups()
            print(self.summary)
            choices = {(f"{k} ({len(v)})", IMPACT.get(k, k)): k for k, v in groups.items() if v}
            choices[("Open Technical Log", str(self.log))] = "log"
            choices[("Buka rekap", str(self.report))] = "report"
            action = choose("Global Auto Repair · Nanti untuk kembali", choices)
            if not action:
                return
            if action in ("log", "report"):
                print(self.open(getattr(self, action)))
                continue
            available = groups[action]
            print(", ".join(available))
            answer = input("Episode (family/ID,...) atau * untuk semua, kosong untuk batal > ").strip()
            keys = available if answer == "*" else [k.strip() for k in answer.split(",") if k.strip()]
            if not keys or set(keys) - set(available):
                continue
            via = "agent"
            if action == SEND:
                via = input("agent / zip / hybrid / web [agent] > ").strip().lower() or "agent"
            print(self.describe(action, keys))
            if input(f"{action} [y/N] > ").strip().lower() != "y":
                continue
            if via == "web" and input("Publikasikan ke Web [y/N] > ").strip().lower() != "y":
                continue
            self.run(audit, action, keys, via, via == "web")
            print(self.message, self.report, self.log, sep="\n")

