"""Unified offline + read-only loopback Story dashboard (Mimi-parity Nested Hybrid UI).

Pure Python standard library only (Rule 22: no tkinter, no UnityPy, no remote scripts).
"""
from __future__ import annotations

import json
import re
import os
import secrets
import subprocess
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit


def copy_to_clipboard(text):
    if os.name != "nt" or not text:
        return False
    try:
        system = os.path.join(os.environ["SystemRoot"], "System32")
        subprocess.run([os.path.join(system, "clip.exe")], input=text.encode("utf-16"),
                       capture_output=True, timeout=5, check=True)
        return True
    except (OSError, KeyError, UnicodeError, subprocess.SubprocessError):
        return False


def open_dashboard(path, enabled=True, *, url: str | None = None, active_run: str | None = None) -> bool:
    """Reliably open the unified dashboard in the browser; never fail silently."""
    if not enabled:
        return False
    if url:
        sep = "&" if "?" in url else "?"
        qs = f"ts={int(time.time())}"
        if active_run:
            qs = f"run={active_run}&{qs}"
        target = f"{url}{sep}{qs}"
    else:
        target = str(path)
    last_error = ""
    if url:
        try:
            if webbrowser.open(target):
                return True
            last_error = "webbrowser.open returned False"
        except (OSError, ValueError, webbrowser.Error) as exc:
            last_error = str(exc)
        if os.name == "nt":
            try:
                os.startfile(target)
                return True
            except OSError as exc:
                last_error = str(exc)
    else:
        p = path if isinstance(path, Path) else Path(path)
        if os.name == "nt":
            try:
                os.startfile(str(p))
                return True
            except OSError as exc:
                last_error = str(exc)
        try:
            if webbrowser.open(p.resolve().as_uri()):
                return True
            if not last_error:
                last_error = "webbrowser.open returned False"
        except (OSError, ValueError, webbrowser.Error) as exc:
            last_error = str(exc)
    print(f"Warning: Could not open dashboard in browser ({last_error or 'unknown error'}). "
          f"Open manually: {target}")
    return False


def _json_script_payload(obj: Any) -> str:
    data = json.dumps(obj, ensure_ascii=True, allow_nan=False)
    return data.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")


def render_unified(views, *, active_run: str | None = None, live_config: dict[str, Any] | None = None) -> str:
    """Render ONE unified Mimi-style HTML dashboard for single or multi-family runs."""
    runs = list(views or ())
    nonce = secrets.token_urlsafe(18)
    live = live_config if isinstance(live_config, dict) and live_config.get("live") else {"live": False}
    connect = " connect-src 'self';" if live.get("live") else ""
    csp = (
        f"default-src 'none'; base-uri 'none'; form-action 'none';{connect} "
        f"style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'"
    )
    payload = {
        "runs": runs,
        "active_run": active_run or (runs[0]["run"] if runs else None),
        "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    values = {"CSP": csp, "NONCE": nonce, "SNAPSHOT": _json_script_payload(payload),
              "LIVE_CONFIG": _json_script_payload(live)}
    return re.sub(
        r"@(CSP|NONCE|SNAPSHOT|LIVE_CONFIG)@", lambda match: values[match[1]], _UNIFIED_PAGE
    )


def render(snapshot) -> str:
    """Single-run wrapper delegating to the unified Mimi-style dashboard template."""
    return render_unified([snapshot], active_run=snapshot.get("run"))


def render_multi(views, *, active_run: str | None = None) -> str:
    """Multi-family wrapper delegating to the unified Mimi-style dashboard template."""
    return render_unified(views, active_run=active_run)


class _LoopbackHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, addr, handler_cls, *, get_views: Callable[[], list[dict[str, Any]]], token: str):
        self.get_views = get_views
        self.token = token
        self.inspect_lock = threading.Lock()
        self.last_payload: dict[str, Any] | None = None
        super().__init__(addr, handler_cls)

    @property
    def bound_port(self) -> int:
        return int(self.server_address[1])


class _DashboardRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return  # Keep interactive CLI stdout clean.

    def _send_bytes(self, status: int, body: bytes, content_type: str,
                    *, extra_headers: dict[str, str] | None = None, send_body: bool = True) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        if send_body and body:
            self.wfile.write(body)

    def _send_json(self, status: int, obj: Any) -> None:
        body = json.dumps(obj, ensure_ascii=True, allow_nan=False).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8")

    def _validate_peer_and_host(self) -> bool:
        peer_ip = self.client_address[0] if self.client_address else ""
        if peer_ip != "127.0.0.1":
            self._send_json(403, {"error": "forbidden_peer"})
            return False
        host = (self.headers.get("Host") or "").strip().lower()
        expected = f"127.0.0.1:{self.server.bound_port}"
        if host not in (expected, f"localhost:{self.server.bound_port}"):
            self._send_json(403, {"error": "forbidden_host"})
            return False
        return True

    def _reject_method(self, *, send_body: bool = True) -> None:
        if not self._validate_peer_and_host():
            return
        body = json.dumps({"error": "method_not_allowed"}).encode("utf-8")
        self._send_bytes(405, body, "application/json; charset=utf-8",
                         extra_headers={"Allow": "GET"}, send_body=send_body)

    def do_POST(self) -> None:
        self._reject_method()

    def do_PUT(self) -> None:
        self._reject_method()

    def do_DELETE(self) -> None:
        self._reject_method()

    def do_PATCH(self) -> None:
        self._reject_method()

    def do_OPTIONS(self) -> None:
        self._reject_method()

    def do_HEAD(self) -> None:
        self._reject_method(send_body=False)

    def do_GET(self) -> None:
        if not self._validate_peer_and_host():
            return
        path = urlsplit(self.path).path
        if path in ("/", "/index.html", "/latest_dashboard.html"):
            live_cfg = {"live": True, "apiUrl": "/api/health", "token": self.server.token}
            with self.server.inspect_lock:
                views = self.server.get_views()
                html = render_unified(views, live_config=live_cfg).encode("utf-8")
            self._send_bytes(200, html, "text/html; charset=utf-8")
            return
        if path == "/api/health":
            sfs = self.headers.get_all("Sec-Fetch-Site")
            if sfs and (len(sfs) != 1 or sfs[0] != "same-origin"):
                self._send_json(403, {"error": "forbidden_fetch_site"})
                return
            tokens = self.headers.get_all("X-Misora-Token") or []
            if len(tokens) != 1 or not secrets.compare_digest(tokens[0], self.server.token):
                self._send_json(401, {"error": "unauthorized"})
                return
            acquired = self.server.inspect_lock.acquire(timeout=2.0)
            if not acquired:
                if self.server.last_payload is not None:
                    self._send_json(200, {**self.server.last_payload, "cached": True})
                    return
                self._send_json(503, {"error": "busy"})
                return
            try:
                t0 = time.monotonic()
                views = self.server.get_views()
                payload = {
                    "runs": views,
                    "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "elapsed_ms": int((time.monotonic() - t0) * 1000),
                }
                self.server.last_payload = payload
            finally:
                self.server.inspect_lock.release()
            self._send_json(200, payload)
            return
        self._send_json(404, {"error": "not_found"})


class StoryDashboardServer:
    """Stdlib-only read-only loopback server powering live Misora Story dashboard health checks."""

    def __init__(self, get_views: Callable[[], list[dict[str, Any]]], *, port: int = 0) -> None:
        if not (0 <= int(port) <= 65535):
            raise ValueError(f"Port must be in 0..65535, got {port!r}")
        self._get_views = get_views
        self._requested_port = int(port)
        self._token = secrets.token_urlsafe(32)
        self._httpd: _LoopbackHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @property
    def host(self) -> str:
        return "127.0.0.1"

    @property
    def port(self) -> int:
        return self._httpd.bound_port if self._httpd is not None else self._requested_port

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    @property
    def token(self) -> str:
        return self._token

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._httpd is not None and self._thread is not None and self._thread.is_alive()

    def start(self) -> str:
        with self._lock:
            if self._httpd is not None:
                return self.url
            httpd = _LoopbackHTTPServer(
                ("127.0.0.1", self._requested_port),
                _DashboardRequestHandler,
                get_views=self._get_views,
                token=self._token,
            )
            thread = threading.Thread(
                target=httpd.serve_forever,
                kwargs={"poll_interval": 0.25},
                name="misora-story-dashboard",
                daemon=True,
            )
            self._httpd = httpd
            self._thread = thread
            thread.start()
            return self.url

    def stop(self) -> None:
        with self._lock:
            httpd = self._httpd
            thread = self._thread
            self._httpd = None
            self._thread = None
        if httpd is not None:
            try:
                httpd.shutdown()
                httpd.server_close()
            except OSError:
                pass
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)


_UNIFIED_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="@CSP@">
<title>Misora Story | Unified Translation Dashboard</title>
<style nonce="@NONCE@">
.controls.flush{margin:0}
#autoWrap{cursor:pointer}
#chkAuto{width:auto}
*{box-sizing:border-box}
body{background:#f2f5fb;color:#172644;margin:0;font:15px/1.5 system-ui,sans-serif}
main{width:min(1240px,95%);margin:3vh auto}
header,section,aside{border:1px solid #dce3f1;border-radius:18px;padding:clamp(16px,2.5vw,26px);
margin-bottom:16px;background:white;box-shadow:0 6px 22px #23345f08}
header{color:#f8faff;background:linear-gradient(110deg,#172644,#354885)}
small,th{letter-spacing:.07em;font-weight:650;text-transform:uppercase;font-size:12px}
h1{font-size:clamp(21px,3.6vw,30px);margin:.25em 0}
h2,h3,h4{margin:0}h2{font-size:19px}h3{font-size:16px}h4{font-size:15px}
progress{width:100%;height:12px;display:block;margin:12px 0 4px;accent-color:#63d8bc}
#metrics{display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(100px,1fr));margin-top:16px}
#metrics strong{display:block;font-size:22px}
#batches{display:grid;gap:14px;grid-template-columns:1fr}
.seg-grid{display:grid;gap:10px;margin-top:10px;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr))}
article,.seg-card{border:1px solid #dce3f1;border-radius:12px;padding:15px;min-width:0;background:#fff}
.seg-card{background:#f8faff;border-color:#d5dff4;padding:12px}
.pill,span.badge{display:inline-block;padding:3px 10px;border-radius:16px;font-size:12.5px;font-weight:600;
background:#ffffff24;margin:3px 5px 3px 0;white-space:nowrap}
.Installed{background:#dff7ed;color:#0b5946}.Ready{background:#dcecff;color:#174d92}
.Translating{background:#e7e9ff;color:#2e3a99}
.Pending{background:#edf0fa;color:#404f72}.Isolated,aside{background:#ffe5ed;color:#8a1237}
.Held{background:#ffedce;color:#823d08}aside{border-color:#e6b6c7}
.tier{background:#e9e4ff;color:#432c96}
button,input{border:1px solid #dce3f1;border-radius:9px;padding:8px 12px;font:inherit;color:#253361}
button{font-weight:600;cursor:pointer;background:#f1f4fc;font-size:13.5px}
button.primary,button[aria-pressed=true]{color:white;background:#414dca;border-color:#414dca}
button.github-btn{color:#15386c;background:#e5f0ff;border-color:#adc8f5}
button:disabled{opacity:.55;cursor:not-allowed}
button.sent[aria-pressed=true]{color:#0b5946;background:#dff7ed;border-color:#69b69f}
button.sent{border-radius:18px;font-size:12.5px;padding:4px 10px}
button.tab{background:#ffffff1f;color:#eef3ff;border-color:#ffffff33}
button.tab[aria-pressed=true]{background:#ffffff;color:#172644;border-color:#ffffff}
button:hover:not(:disabled){border-color:#273273}
button:focus-visible,summary:focus-visible,input:focus-visible{outline:3px solid #07806d}
.controls,.heading,.tabs,.live-bar{display:flex;align-items:center;flex-wrap:wrap;gap:7px;margin:10px 0}
.heading{justify-content:space-between;margin-top:0}.tabs{margin:12px 0 4px}
.live-bar{font-size:13px;color:#dce6ff;justify-content:space-between}
input{width:min(100%,340px)}summary{cursor:pointer;color:#3541ac;font-weight:600}
h1,pre,code,td,article,.seg-card{overflow-wrap:anywhere}
pre{white-space:pre-wrap;font:13px/1.55 monospace;padding:12px;background:#f5f7fc;border-radius:8px}
textarea{display:block;width:100%;height:120px}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
td,th{padding:10px 8px;text-align:left;border-bottom:1px solid #e4e9f4;font-size:14px}
td:first-child{white-space:nowrap;font-weight:600}tbody tr:hover{background:#f7f9ff}
th,footer,output,code,.meta{color:#465879;font-size:13.5px}output{display:block}details{margin-top:8px}
.hidden{display:none!important}
</style></head><body><main>
<header>
  <div class="live-bar">
    <small>Misora &nbsp;/&nbsp; Unified Story Translation Dashboard</small>
    <div class="controls flush">
      <span id="liveStatus">Offline snapshot</span>
      <button id="btnCheck" type="button" class="hidden">Check Batch Health</button>
      <label id="autoWrap" class="hidden"><input id="chkAuto" type="checkbox"> Auto-refresh (15s)</label>
    </div>
  </div>
  <div id="tabs" class="tabs" role="tablist" aria-label="Active runs"></div>
  <h1 id="name"></h1>
  <div id="badges"></div>
  <div id="metrics"></div>
  <progress id="progress" aria-labelledby="count"></progress>
  <div id="count"></div>
</header>
<aside id="staleBanner" hidden></aside>
<aside id="retry" hidden>Isolated episodes need review. Run <code>story.bat retry-isolated</code> or choose Option 6 in story.bat to retry them.</aside>
<section id="handoff" hidden><div id="actions"></div></section>
<section id="dispatch" hidden>
  <div class="heading">
    <h2 id="batchCount"></h2>
    <div class="controls flush">
      <input id="batchSearch" type="search" aria-label="Search batches or segments" placeholder="Filter b01, w03, episode ID...">
      <div id="batchFilters" class="controls flush" role="group" aria-label="Filter batches"></div>
      <button id="btnToggleAll" type="button" class="hidden">Expand All Segments</button>
    </div>
  </div>
  <div id="batches"></div>
  <div id="batchPager" class="controls"></div>
</section>
<section>
  <div class="heading">
    <h2>Episodes</h2>
    <input id="search" type="search" aria-label="Search episodes" placeholder="Search ID, title, batch, segment, status or reason">
  </div>
  <div id="filters" class="controls" role="group" aria-label="Filter by status"></div>
  <output id="matches"></output>
  <div class="scroll"><table><thead><tr id="columns"></tr></thead><tbody id="rows"></tbody></table></div>
  <div id="epPager" class="controls"></div>
</section>
<footer id="hint"></footer>
</main>
<script id="snapshot" type="application/json">@SNAPSHOT@</script>
<script id="livecfg" type="application/json">@LIVE_CONFIG@</script>
<script nonce="@NONCE@">
const byId=id=>document.getElementById(id);
let state=JSON.parse(byId("snapshot").textContent);
const liveCfg=JSON.parse(byId("livecfg").textContent);
const statuses=["Installed","Ready","Translating","Pending","Isolated","Held"];
const urlRun=new URLSearchParams(location.search).get("run");
let selectedRun=urlRun||state.active_run||(state.runs&&state.runs[0]?state.runs[0].run:null);
let autoTimer=null;
let staleNotice="";
const runUiState=new Map();

function getUiState(runId,batchCount){
  if(!runUiState.has(runId)){
    runUiState.set(runId,{
      batchFilter:"All",batchPage:0,batchSearch:"",
      selectedStatus:"All",epPage:0,epSearch:"",
      allExpanded:batchCount<=6,expandedBatches:new Set(),collapsedBatches:new Set()
    });
  }
  return runUiState.get(runId);
}

function add(parent,tag,text="",cls=""){
  const node=document.createElement(tag);
  if(text!==undefined&&text!==null&&text!=="")node.textContent=String(text);
  if(cls)node.className=cls;
  parent.appendChild(node);
  return node;
}

function getSentSet(runId){
  const key=runId?"misora_sent_"+runId:null;
  let set=new Set();
  try{const raw=key?JSON.parse(localStorage.getItem(key)):null;if(Array.isArray(raw))set=new Set(raw);}catch{}
  return {set,save(){try{if(key)localStorage.setItem(key,JSON.stringify([...set]));}catch{}}};
}

function dispatchToggle(parent,sentStore,id){
  const toggle=add(parent,"button","","sent");
  function refresh(){
    const on=sentStore.set.has(id);
    toggle.textContent=on?"✓ Dispatched":"Mark dispatched";
    toggle.setAttribute("aria-pressed",String(on));
    toggle.setAttribute("aria-label","Dispatched "+id);
  }
  function mark(val){if(val)sentStore.set.add(id);else sentStore.set.delete(id);sentStore.save();refresh();}
  toggle.onclick=()=>mark(!sentStore.set.has(id));
  refresh();
  return ()=>mark(true);
}

function addActionBar(parent,prompts,paths,mark,extraDisabled=[]){
  const controls=add(parent,"div","","controls");
  const secondary=add(parent,"div","","controls");
  const feedback=add(parent,"output");
  function copyBtn(group,label,text,cls=""){
    if(!text)return;
    const b=add(group,"button",label,cls);
    b.onclick=async()=>{
      feedback.replaceChildren();
      try{await navigator.clipboard.writeText(text);if(group===controls && mark)mark();feedback.textContent="Copied: "+label;}
      catch{feedback.textContent="Press Ctrl+C to copy:";const t=add(feedback,"textarea",text);t.readOnly=true;t.select();}
    };
  }
  const avail=prompts.filter(p=>p[1]);
  for(const [label,text,cls] of avail)copyBtn(controls,label,text,cls||"primary");
  for(const label of extraDisabled){const b=add(controls,"button",label,"github-btn");b.disabled=true;}
  for(const [label,text] of paths)copyBtn(secondary,label,text,"");
  if(avail.length){
    const det=add(parent,"details");
    add(det,"summary","View prompts ("+avail.length+")");
    for(const [label,text] of avail){add(det,"h4",label.replace("Copy ",""));add(det,"pre",text);}
  }
}

function renderActiveRun(){
  const runs=state.runs||[];
  const banner=byId("staleBanner");
  if(banner){banner.hidden=!staleNotice;banner.textContent=staleNotice;}
  const tabs=byId("tabs");
  tabs.replaceChildren();
  if(!runs.length){
    byId("name").textContent="No Active Story Runs";
    byId("badges").replaceChildren();
    byId("metrics").replaceChildren();
    byId("progress").max=1;byId("progress").value=0;
    byId("count").textContent="Start a run via story.bat Option 1.";
    byId("retry").hidden=true;byId("handoff").hidden=true;byId("dispatch").hidden=true;
    byId("columns").replaceChildren();byId("rows").replaceChildren();byId("filters").replaceChildren();
    byId("matches").textContent="0 episodes";byId("epPager").replaceChildren();
    byId("hint").textContent="Use Option 1 in story.bat to queue episodes.";
    return;
  }
  if(!runs.some(r=>r.run===selectedRun))selectedRun=runs[0].run;
  if(runs.length>1){
    for(const r of runs){
      const eps=r.episodes||[];
      const inst=eps.filter(e=>e.status==="Installed").length;
      const t=add(tabs,"button",r.family+" · "+r.run+" ("+inst+"/"+eps.length+")","tab");
      t.setAttribute("role","tab");
      t.setAttribute("aria-pressed",String(r.run===selectedRun));
      t.onclick=()=>{selectedRun=r.run;renderActiveRun();};
    }
  }
  const data=runs.find(r=>r.run===selectedRun)||runs[0];
  const episodes=data.episodes||[], batches=data.batches||[];
  const sentStore=getSentSet(data.run);

  const counts=Object.fromEntries(statuses.map(s=>[s,0])), perBatch=new Map();
  let flags=0;
  for(const e of episodes){
    if(statuses.includes(e.status)){
      counts[e.status]++;
      if(!perBatch.has(e.batch))perBatch.set(e.batch,{});
      const g=perBatch.get(e.batch);
      g[e.status]=(g[e.status]||0)+1;
    }
    flags+=Number(e.flags)||0;
  }
  byId("name").textContent=data.family+" / "+data.run;
  const badgesEl=byId("badges");badgesEl.replaceChildren();
  const ghBadge=data.web_publish_state==="published"?"GitHub Live"
    :(data.web_publish_state==="partial"?"GitHub Partial"
    :(data.mode==="Hybrid"?"Local Only":""));
  for(const b of [data.mode,ghBadge,data.mode==="Web"?"GitHub MCP":"Built-in self-audit","Glossary v4",data.db,data.wrap,data.auto_insert_box]){
    if(b)add(badgesEl,"span",b,"pill");
  }
  const metricsEl=byId("metrics");metricsEl.replaceChildren();
  for(const [label,val] of Object.entries({Total:episodes.length,...counts,"Review Flags":flags})){
    const m=add(metricsEl,"div",label);add(m,"strong",val);
  }
  byId("progress").max=episodes.length||1;byId("progress").value=counts.Installed;
  byId("count").textContent=counts.Installed+" / "+episodes.length+" installed";
  byId("retry").hidden=!(counts.Isolated||data.open_isolations>0);

  const ui=getUiState(data.run,batches.length);
  const batchesHost=byId("batches");batchesHost.replaceChildren();
  const batchFilters=byId("batchFilters");batchFilters.replaceChildren();
  const batchPager=byId("batchPager");batchPager.replaceChildren();
  const toggleAllBtn=byId("btnToggleAll");

  if(batches.length){
    byId("dispatch").hidden=false;byId("handoff").hidden=true;
    const totalSegs=batches.reduce((acc,b)=>acc+(Array.isArray(b.segments)?b.segments.length:0),0);
    byId("batchCount").textContent=totalSegs
      ?("Agent Batches ("+batches.length+") · Nested Web/ZIP Segments ("+totalSegs+")")
      :("Batches ("+batches.length+")");

    const BATCH_PAGE_SIZE=25;
    byId("batchSearch").value=ui.batchSearch;
    toggleAllBtn.classList.toggle("hidden",totalSegs===0);
    toggleAllBtn.textContent=ui.allExpanded?"Collapse All Segments":"Expand All Segments";

    const batchItems=batches.map(b=>{
      const totals=(b.counts&&b.counts.Installed!=null)?b.counts:(perBatch.get(b.id)||{});
      const done=Number(b.count)>0&&Number(totals.Installed)===Number(b.count);
      const actionNeeded=Number(totals.Ready||0)>0||Number(totals.Isolated||0)>0||Number(totals.Held||0)>0;
      const translating=Number(totals.Translating||0)>0;
      const segText=Array.isArray(b.segments)?b.segments.map(s=>s.id+" "+(s.first_id||"")+" "+(s.last_id||"")).join(" "):"";
      const searchText=(b.id+" "+(b.first_id||"")+" "+(b.last_id||"")+" "+segText).toLowerCase();
      return {b,totals,done,actionNeeded,translating,searchText};
    });

    const unpubLabel=data.web_configured
      ?"GitHub MCP (Not published yet — Option 9 -> Publish)"
      :"GitHub MCP (Set web_repo in Settings)";

    function drawBatches(){
      const q=(ui.batchSearch||"").trim().toLowerCase();
      const filtered=batchItems.filter(it=>{
        if(ui.batchFilter==="Remaining"&&it.done)return false;
        if(ui.batchFilter==="Translating"&&!it.translating)return false;
        if(ui.batchFilter==="Action Needed"&&!it.actionNeeded)return false;
        if(ui.batchFilter==="Done"&&!it.done)return false;
        return !q||it.searchText.includes(q);
      });
      const totalPages=Math.max(1,Math.ceil(filtered.length/BATCH_PAGE_SIZE));
      if(ui.batchPage>=totalPages)ui.batchPage=totalPages-1;
      const slice=filtered.slice(ui.batchPage*BATCH_PAGE_SIZE,(ui.batchPage+1)*BATCH_PAGE_SIZE);
      batchesHost.replaceChildren();
      const segDetailsNodes=[];
      for(const {b,totals,done} of slice){
        const card=add(batchesHost,"article");
        const head=add(card,"div","","heading");
        const segs=Array.isArray(b.segments)?b.segments:[];
        const title=segs.length
          ?(b.id+" (Agent Batch · "+b.count+" ep · "+segs.length+" nested segment"+(segs.length===1?"":"s")+")")
          :(b.id+" · "+b.count+(b.count===1?" episode":" episodes"));
        add(head,"h3",title);
        const mark=dispatchToggle(head,sentStore,b.id);
        if(b.first_id)add(card,"div",b.first_id+(b.last_id&&b.last_id!==b.first_id?" – "+b.last_id:""),"meta");
        const pills=add(card,"div");
        if(segs.length)add(pills,"span","Agent Batch","badge tier");
        if(b.est_tokens)add(pills,"span","~"+Math.ceil(b.est_tokens/1000)+"k tok","badge Pending");
        if(b.oversized)add(pills,"span","Oversized","badge Held");
        for(const s of statuses)if(totals[s])add(pills,"span",s+" "+totals[s],"badge "+s);

        if(segs.length){
          if(!done){
            addActionBar(card,
              [["Copy Full Batch Agent Prompt ("+b.id+")",b.agent_prompt||b.prompt,"primary"]],
              [["Copy Batch Folder",b.folder]],mark);
            if(b.folder)add(card,"div",'codex --cd "'+b.folder+'"',"meta");
          }
          const ags=Array.isArray(b.agent_groups)?b.agent_groups:[];
          if(ags.length&&!done){
            const agDet=add(card,"details");
            agDet.open=true;
            add(agDet,"summary","Agent Parallel Groups ("+ags.length+" · recommended for local subagents)");
            const agGrid=add(agDet,"div","","seg-grid");
            for(const grp of ags){
              const gc=add(agGrid,"div","","seg-card");
              const gh=add(gc,"div","","heading");
              const slotTxt=grp.slots?(" · "+grp.slots+" slots"):"";
              add(gh,"h4",grp.id+" ("+grp.count+" ep"+slotTxt+")");
              const gMark=dispatchToggle(gh,sentStore,b.id+"_"+grp.id);
              if(grp.first_id)add(gc,"div",grp.first_id+(grp.last_id&&grp.last_id!==grp.first_id?" – "+grp.last_id:""),"meta");
              const gp=add(gc,"div");
              if(grp.est_tokens)add(gp,"span","~"+Math.ceil(grp.est_tokens/1000)+"k tok","badge Pending");
              const gcounts=grp.counts||{};
              for(const s of statuses)if(gcounts[s])add(gp,"span",s+" "+gcounts[s],"badge "+s);
              addActionBar(gc,[["Copy Agent Group Prompt ("+grp.id+")",grp.agent_prompt,"primary"]],[],gMark);
            }
          }
          const det=add(card,"details");
          det.open=ui.expandedBatches.has(b.id)||(ui.allExpanded&&!done&&!ui.collapsedBatches.has(b.id));
          let lastOpen=det.open;
          det.ontoggle=()=>{
            if(!det.isConnected||det.open===lastOpen)return;
            lastOpen=det.open;
            (det.open?ui.expandedBatches:ui.collapsedBatches).add(b.id);
            (det.open?ui.collapsedBatches:ui.expandedBatches).delete(b.id);
          };
          segDetailsNodes.push({det,bid:b.id});
          add(det,"summary","Nested Web AI / ZIP / GitHub MCP Segments ("+segs.length+")");
          const sGrid=add(det,"div","","seg-grid");
          for(const seg of segs){
            const sc=add(sGrid,"div","","seg-card");
            const sh=add(sc,"div","","heading");
            add(sh,"h4",seg.id+" (Segment "+seg.segment_index+"/"+seg.segment_total+" · "+seg.count+" ep)");
            const sMark=dispatchToggle(sh,sentStore,seg.id);
            if(seg.first_id)add(sc,"div",seg.first_id+(seg.last_id&&seg.last_id!==seg.first_id?" – "+seg.last_id:""),"meta");
            const sp=add(sc,"div");
            if(seg.est_tokens)add(sp,"span","~"+Math.ceil(seg.est_tokens/1000)+"k tok","badge Pending");
            if(seg.oversized)add(sp,"span","Oversized","badge Held");
            if(seg.web_shard)add(sp,"span","GitHub "+seg.web_shard,"badge Ready");
            const scounts=seg.counts||{};
            for(const s of statuses)if(scounts[s])add(sp,"span",s+" "+scounts[s],"badge "+s);
            const disabledWeb=seg.web_prompt?[]:[unpubLabel];
            addActionBar(sc,[
              ["Copy Local Agent Prompt ("+seg.id+")",seg.agent_prompt,"primary"],
              ["Copy Web AI ZIP Prompt",seg.zip_prompt,""],
              ["Copy Web AI GitHub MCP Prompt",seg.web_prompt,"github-btn"]
            ],[["Copy ZIP Path",seg.zip],["Copy Web URL",seg.web_url]],sMark,disabledWeb);
            if(seg.zip)add(sc,"div","ZIP: "+seg.zip,"meta");
          }
        }else{
          const disabledWeb=(data.mode==="Hybrid"&&!b.web_prompt)?[unpubLabel]:[];
          addActionBar(card,[
            ["Copy Agent Prompt",b.agent_prompt||b.prompt,"primary"],
            ["Copy ZIP Prompt",b.zip_prompt,""],
            ["Copy Web Prompt",b.web_prompt,"github-btn"]
          ],[["Copy Folder",b.folder],["Copy ZIP Path",b.zip],["Copy Web URL",b.web_url||b.web]],mark,disabledWeb);
        }
      }
      toggleAllBtn.onclick=()=>{
        ui.allExpanded=!ui.allExpanded;
        ui.expandedBatches.clear();ui.collapsedBatches.clear();
        for(const {det,bid} of segDetailsNodes){
          det.open=ui.allExpanded;
          if(ui.allExpanded)ui.expandedBatches.add(bid);
        }
        toggleAllBtn.textContent=ui.allExpanded?"Collapse All Segments":"Expand All Segments";
      };
      batchPager.replaceChildren();
      if(totalPages>1){
        const prev=add(batchPager,"button","Prev Batches");prev.disabled=ui.batchPage===0;
        prev.onclick=()=>{ui.batchPage--;drawBatches();};
        add(batchPager,"span","Page "+(ui.batchPage+1)+" / "+totalPages+" ("+filtered.length+" batches)","meta");
        const next=add(batchPager,"button","Next Batches");next.disabled=ui.batchPage>=totalPages-1;
        next.onclick=()=>{ui.batchPage++;drawBatches();};
      }
    }

    for(const label of ["All","Remaining","Translating","Action Needed","Done"]){
      const btn=add(batchFilters,"button",label);
      btn.setAttribute("aria-pressed",String(label===ui.batchFilter));
      btn.onclick=()=>{
        ui.batchFilter=label;ui.batchPage=0;
        for(const o of batchFilters.children)o.setAttribute("aria-pressed",String(o===btn));
        drawBatches();
      };
    }
    byId("batchSearch").oninput=e=>{ui.batchSearch=e.target.value||"";ui.batchPage=0;drawBatches();};
    drawBatches();
  }else{
    byId("dispatch").hidden=true;byId("handoff").hidden=false;
    const parent=byId("actions");parent.replaceChildren();
    const zip=data.mode==="ZIP", web=data.mode==="Web";
    const label=zip?"Copy ZIP Path":web?"Copy Web URL":"Copy Folder";
    const prompt=zip?"Copy ZIP Prompt":web?"Copy GitHub MCP Prompt":"Copy Agent Prompt";
    addActionBar(parent,[[prompt,data.prompt,web?"github-btn":"primary"]],[[label,data.path]],
      data.prompt?dispatchToggle(parent,sentStore,"b01"):null);
    if(data.path)add(parent,"code",data.path);
  }

  const showBatch=episodes.some(e=>e.batch);
  const showSeg=episodes.some(e=>e.segment);
  const cols=byId("columns");cols.replaceChildren();
  for(const label of ["Episode",...(showBatch?["Batch"]:[]),...(showSeg?["Seg"]:[]),"Title","Lines","Voices","Status","Flags"])
    add(cols,"th",label).scope="col";

  const epItems=episodes.map(e=>({
    e,status:e.status,
    text:[e.id,e.title,e.batch,e.segment,e.status,e.reason].join(" ").toLowerCase()
  }));
  const EP_PAGE_SIZE=50;
  byId("search").value=ui.epSearch;

  function drawEpisodes(){
    const q=(ui.epSearch||"").trim().toLowerCase();
    const filtered=epItems.filter(it=>(ui.selectedStatus==="All"||it.status===ui.selectedStatus)&&(!q||it.text.includes(q)));
    const totalPages=Math.max(1,Math.ceil(filtered.length/EP_PAGE_SIZE));
    if(ui.epPage>=totalPages)ui.epPage=totalPages-1;
    const slice=filtered.slice(ui.epPage*EP_PAGE_SIZE,(ui.epPage+1)*EP_PAGE_SIZE);
    const tbody=byId("rows");tbody.replaceChildren();
    for(const {e} of slice){
      const tr=add(tbody,"tr");
      for(const val of [e.id,...(showBatch?[e.batch||""]:[]),...(showSeg?[e.segment||""]:[]),e.title,e.lines,e.voices])
        add(tr,"td",val);
      const td=add(tr,"td");
      add(td,"span",e.status,"badge "+e.status);
      if(e.reason)add(td,"div",e.reason,"meta");
      add(tr,"td",e.flags||0);
    }
    byId("matches").textContent=filtered.length+" of "+epItems.length+" episodes";
    const pager=byId("epPager");pager.replaceChildren();
    if(totalPages>1){
      const prev=add(pager,"button","Prev 50");prev.disabled=ui.epPage===0;
      prev.onclick=()=>{ui.epPage--;drawEpisodes();};
      add(pager,"span","Page "+(ui.epPage+1)+" / "+totalPages,"meta");
      const next=add(pager,"button","Next 50");next.disabled=ui.epPage>=totalPages-1;
      next.onclick=()=>{ui.epPage++;drawEpisodes();};
    }
  }

  const epFilters=byId("filters");epFilters.replaceChildren();
  for(const s of ["All",...statuses]){
    const btn=add(epFilters,"button",s+" ("+(s==="All"?episodes.length:counts[s])+")");
    btn.setAttribute("aria-pressed",String(s===ui.selectedStatus));
    btn.onclick=()=>{
      ui.selectedStatus=s;ui.epPage=0;
      for(const o of epFilters.children)o.setAttribute("aria-pressed",String(o===btn));
      drawEpisodes();
    };
  }
  byId("search").oninput=e=>{ui.epSearch=e.target.value||"";ui.epPage=0;drawEpisodes();};
  drawEpisodes();
  byId("hint").textContent=data.complete
    ?"Complete. Option 3 in story.bat can undo this installation."
    :"Choose Option 2 in story.bat to collect and apply ready episodes, or press D in Main Menu to reopen this dashboard.";
}

async function checkHealth(){
  if(!liveCfg.live)return;
  const btn=byId("btnCheck");btn.disabled=true;btn.textContent="Checking...";
  try{
    const res=await fetch(liveCfg.apiUrl,{
      method:"GET",
      headers:{"X-Misora-Token":liveCfg.token,"Accept":"application/json"},
      credentials:"same-origin",redirect:"error",cache:"no-store"
    });
    if(!res.ok)throw new Error("HTTP "+res.status);
    const fresh=await res.json();
    const prevRun=selectedRun;
    const nextRuns=fresh.runs||[];
    if(prevRun && !nextRuns.some(r=>r.run===prevRun)){
      staleNotice=nextRuns.length
        ? "Run "+prevRun+" was reset or removed. Switched to active run "+nextRuns[0].run+"."
        : "Run "+prevRun+" was reset or removed. No active runs remain — start a new run in story.bat.";
    }else if(prevRun || staleNotice.startsWith("Live session ended")){
      staleNotice="";
    }
    state.runs=nextRuns;state.checked_at=fresh.checked_at||"";
    byId("liveStatus").textContent="Live · checked "+state.checked_at+(fresh.elapsed_ms!=null?" ("+fresh.elapsed_ms+"ms)":"");
    renderActiveRun();
  }catch(err){
    staleNotice="Live session ended — prompts in this tab may belong to an old run. Press D in story.bat to open the latest dashboard.";
    const banner=byId("staleBanner");
    if(banner){banner.hidden=false;banner.textContent=staleNotice;}
    byId("liveStatus").textContent="Live server disconnected ("+err.message+") — showing last snapshot";
  }finally{
    btn.disabled=false;btn.textContent="Check Batch Health";
  }
}

if(liveCfg.live){
  byId("liveStatus").textContent="Live · checked "+(state.checked_at||"now");
  byId("btnCheck").classList.remove("hidden");
  byId("autoWrap").classList.remove("hidden");
  byId("btnCheck").onclick=checkHealth;
  byId("chkAuto").onchange=e=>{
    if(autoTimer){clearInterval(autoTimer);autoTimer=null;}
    if(e.target.checked)autoTimer=setInterval(checkHealth,15000);
  };
}else{
  byId("liveStatus").textContent="Offline snapshot · "+(state.checked_at||"")+" (press F5 or D in story.bat after Reset)";
}
renderActiveRun();
</script></body></html>"""
