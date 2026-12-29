"""Offline Story dashboard. No GUI toolkit, remote scripts or live server."""
import json
import os
import secrets
import subprocess
import webbrowser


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


def open_dashboard(path, enabled=True):
    if not enabled:
        return False
    try:
        if os.name == "nt":
            os.startfile(str(path))
            return True
        return webbrowser.open(path.as_uri())
    except (OSError, ValueError, webbrowser.Error):
        return False


def render(snapshot):
    data = json.dumps(snapshot, ensure_ascii=True, allow_nan=False)
    page = _PAGE.replace("@NONCE@", secrets.token_urlsafe(18))
    return page.replace("@SNAPSHOT@", data.replace("<", r"\u003c").replace(">", r"\u003e"))


def render_multi(views):
    """Render one unified offline HTML overview for multi-family dispatches without spawning N tabs."""
    data = json.dumps({"runs": list(views)}, ensure_ascii=True, allow_nan=False)
    page = _MULTI_PAGE.replace("@NONCE@", secrets.token_urlsafe(18))
    return page.replace("@SNAPSHOT@", data.replace("<", r"\u003c").replace(">", r"\u003e"))


_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'nonce-@NONCE@'; script-src 'nonce-@NONCE@'">
<title>Misora Story | Translation</title>
<style nonce="@NONCE@">
*{box-sizing:border-box}
body{background:#f2f5fb;color:#172644;margin:0;font:15px/1.5 system-ui,sans-serif}
main{width:min(1180px,94%);margin:4vh auto}
header,section,aside{border:1px solid #dce3f1;border-radius:18px;padding:clamp(16px,3vw,28px);
margin-bottom:18px;background:white;box-shadow:0 6px 22px #23345f08}
header{color:#f8faff;background:linear-gradient(110deg,#172644,#354885)}
small,th{letter-spacing:.08em;font-weight:650;text-transform:uppercase;font-size:12px}
h1{font-size:clamp(21px,4vw,32px);margin:.3em 0}
h2,h3{margin:0;font-size:20px}h3{font-size:17px}
progress{width:100%;height:12px;display:block;margin:12px 0 4px;accent-color:#63d8bc}
#metrics,#batches{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(100%,305px),1fr))}
#metrics{grid-template-columns:repeat(auto-fit,minmax(102px,1fr));margin-top:20px}
#metrics strong{display:block;font-size:24px}
article{border:1px solid #dce3f1;border-radius:12px;padding:16px;min-width:0}
span{display:inline-block;padding:3px 10px;border-radius:16px;font-size:13px;font-weight:600;
background:#ffffff21;margin:3px 5px 3px 0;white-space:nowrap}
.Installed{background:#dff7ed;color:#0b5946}.Ready{background:#dcecff;color:#174d92}
.Translating{background:#e7e9ff;color:#2e3a99}
.Pending{background:#edf0fa;color:#404f72}.Isolated,aside{background:#ffe5ed;color:#8a1237}
.Held{background:#ffedce;color:#823d08}aside{border-color:#e6b6c7}
button,input{border:1px solid #dce3f1;border-radius:9px;padding:9px 12px;font:inherit;color:#253361}
button{font-weight:600;cursor:pointer;background:#f1f4fc;font-size:14px}
button.primary,button[aria-pressed=true]{color:white;background:#414dca;border-color:#414dca}
button.sent[aria-pressed=true]{color:#0b5946;background:#dff7ed;border-color:#69b69f}
button.sent{border-radius:18px;font-size:13px;padding:5px 10px}
button:hover{border-color:#273273}button:focus-visible,summary:focus-visible,input:focus-visible{outline:3px solid #07806d}
.controls,.heading{display:flex;align-items:center;flex-wrap:wrap;gap:7px;margin:12px 0}
.heading{justify-content:space-between;margin-top:0}input{width:min(100%,335px)}
summary{cursor:pointer;color:#3541ac;font-weight:600}
h1,pre,code,td,article{overflow-wrap:anywhere}pre{white-space:pre-wrap;font:14px/1.6 monospace;
padding:14px;background:#f5f7fc}textarea{display:block;width:100%;height:130px}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
td,th{padding:12px 10px;text-align:left;border-bottom:1px solid #e4e9f4}
td:first-child{white-space:nowrap;font-weight:600}tbody tr:hover{background:#f7f9ff}
th,footer,output,code{color:#465879}output{display:block;font-size:14px}details{margin-top:10px}
</style></head><body><main>
<header><small>Misora &nbsp; / &nbsp; Story Translation</small><h1 id="name"></h1><div id="badges"></div>
<div id="metrics"></div><progress id="progress" aria-labelledby="count"></progress><div id="count"></div></header>
<aside id="retry" hidden>Isolated episodes need review. Run <code>story.bat retry-isolated</code>
or choose Option 6 in story.bat to retry them.</aside>
<section id="handoff"><div id="actions"></div></section>
<section id="dispatch" hidden><div class="heading"><h2 id="batchCount"></h2>
<div id="batchFilters" class="controls" role="group" aria-label="Filter batches"></div></div>
<div id="batches"></div></section>
<section><div class="heading"><h2>Episodes</h2>
<input id="search" type="search" aria-label="Search episodes" placeholder="Search ID, title, batch, status or reason"></div>
<div id="filters" class="controls" role="group" aria-label="Filter by status"></div>
<output id="matches"></output><div class="scroll"><table><thead><tr id="columns"></tr></thead>
<tbody id="rows"></tbody></table></div></section><footer id="hint"></footer></main>
<script id="snapshot" type="application/json">@SNAPSHOT@</script>
<script nonce="@NONCE@">
const byId=id=>document.getElementById(id), data=JSON.parse(byId("snapshot").textContent);
const episodes=data.episodes||[], batches=data.batches||[];
const statuses=["Installed","Ready","Translating","Pending","Isolated","Held"];
function add(parent,tag,text=""){
  const node=document.createElement(tag);
  node.textContent=text;
  parent.appendChild(node);
  return node;
}
const sentKey=data.run ? "misora_sent_"+data.run : null;
let sent=new Set();
try{
  const stored=sentKey ? JSON.parse(localStorage.getItem(sentKey)) : null;
  if(Array.isArray(stored))sent=new Set(stored);
}catch{}
function dispatchToggle(parent,id){
  const toggle=add(parent,"button");
  toggle.className="sent";
  function refresh(){
    toggle.textContent=sent.has(id)?"✓ Dispatched":"Mark dispatched";
    toggle.setAttribute("aria-pressed",String(sent.has(id)));
    toggle.setAttribute("aria-label","Dispatched "+id);
  }
  function mark(value){
    if(value)sent.add(id);else sent.delete(id);
    refresh();
    try{if(sentKey)localStorage.setItem(sentKey,JSON.stringify([...sent]));}catch{}
  }
  toggle.onclick=()=>mark(!sent.has(id));
  refresh();
  return ()=>mark(true);
}
function actions(parent,prompts,paths,mark){
  const controls=add(parent,"div"), secondary=add(parent,"div"), feedback=add(parent,"output");
  controls.className=secondary.className="controls";
  function copyButton(group,label,text){
    if(!text)return;
    const button=add(group,"button",label);
    if(group===controls)button.className="primary";
    button.onclick=async()=>{
      feedback.replaceChildren();
      try{
        await navigator.clipboard.writeText(text);
        if(group===controls && mark)mark();
        feedback.textContent="Copied";
      }
      catch{
        feedback.textContent="Press Ctrl+C to copy the selected text.";
        const box=add(feedback,"textarea",text);
        box.readOnly=true;
        box.select();
      }
    };
  }
  const available=prompts.filter(([,text])=>text);
  for(const [label,text] of available)copyButton(controls,label,text);
  for(const [label,text] of paths)copyButton(secondary,label,text);
  if(available.length){
    const details=add(parent,"details");
    add(details,"summary","View prompts");
    for(const [label,text] of available){
      add(details,"h3",label.replace("Copy ",""));
      add(details,"pre",text);
    }
  }
}
const counts=Object.fromEntries(statuses.map(s=>[s,0])), perBatch=new Map();
let flags=0;
for(const e of episodes){
  if(statuses.includes(e.status)){
    counts[e.status]++;
    if(!perBatch.has(e.batch))perBatch.set(e.batch,{});
    const group=perBatch.get(e.batch);
    group[e.status]=(group[e.status]||0)+1;
  }
  flags+=Number(e.flags)||0;
}
byId("name").textContent=data.family+" / "+data.run;
for(const badge of [data.mode,data.mode==="Web"?"Host audit":"Built-in self-audit","Glossary v4",data.db,data.wrap])
  if(badge)add(byId("badges"),"span",badge);
for(const [label,value] of Object.entries({Total:episodes.length,...counts,"Review Flags":flags})){
  const metric=add(byId("metrics"),"div",label);
  add(metric,"strong",value);
}
byId("progress").max=episodes.length||1;
byId("progress").value=counts.Installed;
byId("count").textContent=counts.Installed+" / "+episodes.length+" installed";
byId("retry").hidden=!(counts.Isolated||data.open_isolations>0);
if(batches.length){
  byId("dispatch").hidden=false;
  byId("handoff").hidden=true;
  byId("batchCount").textContent="Batches ("+batches.length+")";
  const cards=batches.map(b=>{
    const card=add(byId("batches"),"article"), heading=add(card,"div");
    heading.className="heading";
    add(heading,"h3",b.id+" · "+b.count+(b.count===1?" episode":" episodes"));
    const mark=dispatchToggle(heading,b.id);
    if(b.first_id)add(card,"div",b.first_id+(b.last_id && b.last_id!==b.first_id?" – "+b.last_id:""));
    const totals=(b.counts && b.counts.Installed != null) ? b.counts : (perBatch.get(b.id)||{});
    const pills=add(card,"div");
    if(b.est_tokens)add(pills,"span","~"+Math.ceil(b.est_tokens/1000)+"k tok").className="Pending";
    if(b.oversized)add(pills,"span","Oversized").className="Held";
    for(const s of statuses)add(pills,"span",s+" "+(totals[s]||0)).className=s;
    actions(card,[
      ["Copy Agent Prompt",b.agent_prompt||b.prompt],
      ["Copy ZIP Prompt",b.zip_prompt],
      ["Copy Web Prompt",b.web_prompt]
    ],[["Copy Folder",b.folder],["Copy ZIP Path",b.zip],["Copy Web URL",b.web_url||b.web]],mark);
    return {card,done:Number(b.count)>0 && Number(totals.Installed)===Number(b.count)};
  });
  const filters=byId("batchFilters");
  for(const label of ["All batches","Action needed","Done"]){
    const button=add(filters,"button",label);
    button.setAttribute("aria-pressed",String(label==="All batches"));
    button.onclick=()=>{
      for(const other of filters.children)other.setAttribute("aria-pressed",String(other===button));
      for(const {card,done} of cards)card.hidden=label!=="All batches" && (label==="Done")!==done;
    };
  }
}else{
  const parent=byId("actions"), zip=data.mode==="ZIP", web=data.mode==="Web";
  const label=zip?"Copy ZIP Path":web?"Copy Web URL":"Copy Folder";
  const prompt=zip?"Copy ZIP Prompt":web?"Copy Web Prompt":"Copy Agent Prompt";
  actions(parent,[[prompt,data.prompt]],[[label,data.path]],data.prompt?dispatchToggle(parent,"b01"):null);
  if(data.path)add(parent,"code",data.path);
}
const showBatch=episodes.some(e=>e.batch);
for(const label of ["Episode",...(showBatch?["Batch"]:[]),"Title","Lines","Voices","Status","Flags"])
  add(byId("columns"),"th",label).scope="col";
const rows=episodes.map(e=>{
  const row=add(byId("rows"),"tr");
  for(const field of [e.id,...(showBatch?[e.batch]:[]),e.title,e.lines,e.voices])add(row,"td",field);
  const cell=add(row,"td");
  add(cell,"span",e.status).className=e.status;
  if(e.reason)add(cell,"div",e.reason);
  add(row,"td",e.flags||0);
  return {row,status:e.status,text:[e.id,e.title,e.batch,e.status,e.reason].join(" ").toLowerCase()};
});
let selected="All";
function filter(){
  const query=byId("search").value.trim().toLowerCase();
  let visible=0;
  for(const item of rows){
    item.row.hidden=(selected!=="All"&&item.status!==selected)||!item.text.includes(query);
    if(!item.row.hidden)visible++;
  }
  for(const button of byId("filters").children)
    button.setAttribute("aria-pressed",String(button.dataset.status===selected));
  byId("matches").textContent=visible+" of "+rows.length+" episodes";
}
for(const s of ["All",...statuses]){
  const button=add(byId("filters"),"button",s+" ("+(s==="All"?episodes.length:counts[s])+")");
  button.dataset.status=s;
  button.onclick=()=>{selected=s;filter()};
}
byId("search").oninput=filter;
filter();
byId("hint").textContent=data.complete?"Complete. Option 3 in story.bat can undo this installation.":
  "Choose Option 2 in story.bat to collect and apply ready episodes (or run story.bat watch for live updates).";
</script></body></html>"""


_MULTI_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'nonce-@NONCE@'; script-src 'nonce-@NONCE@'">
<title>Misora Story | Dispatched Runs</title>
<style nonce="@NONCE@">
*{box-sizing:border-box}
body{background:#f2f5fb;color:#172644;margin:0;font:15px/1.5 system-ui,sans-serif}
main{width:min(1180px,94%);margin:4vh auto}
header,article{border:1px solid #dce3f1;border-radius:16px;padding:22px;margin-bottom:16px;background:white;box-shadow:0 6px 22px #23345f08}
header{color:#f8faff;background:linear-gradient(110deg,#172644,#354885)}
h1{margin:.2em 0;font-size:clamp(21px,4vw,30px)}h2{margin:0 0 8px;font-size:19px}
.grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr))}
.pills{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}
.pill{padding:3px 10px;border-radius:16px;font-size:13px;font-weight:600;background:#edf0fa;color:#404f72}
.controls{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
button{border:1px solid #dce3f1;border-radius:9px;padding:8px 12px;font:inherit;font-size:14px;font-weight:600;cursor:pointer;background:#f1f4fc;color:#253361}
button.primary{color:white;background:#414dca;border-color:#414dca}
output{display:block;font-size:13px;color:#0b5946;margin-top:6px}
code,pre{overflow-wrap:anywhere;font-family:monospace;font-size:13px}
pre{white-space:pre-wrap;background:#f5f7fc;padding:10px;border-radius:8px}
</style></head><body><main>
<header><small>MISORA / STORY TRANSLATION</small><h1>Multi-Type Dispatch Summary</h1>
<div id="subtitle"></div></header>
<div id="runs" class="grid"></div>
</main>
<script id="snapshot" type="application/json">@SNAPSHOT@</script>
<script nonce="@NONCE@">
const data=JSON.parse(document.getElementById("snapshot").textContent), runs=data.runs||[];
document.getElementById("subtitle").textContent=runs.length+" active runs ready. Copy each prompt below or open its full dashboard.";
const container=document.getElementById("runs");
for(const r of runs){
  const card=document.createElement("article");
  const h=document.createElement("h2"); h.textContent=r.family+" · "+r.run; card.appendChild(h);
  const pills=document.createElement("div"); pills.className="pills";
  for(const text of [r.mode, (r.episodes||[]).length+" episodes", r.batches && r.batches.length ? r.batches.length+" batches" : "Single batch"]){
    const s=document.createElement("span"); s.className="pill"; s.textContent=text; pills.appendChild(s);
  }
  card.appendChild(pills);
  if(r.path){const c=document.createElement("code"); c.textContent=r.path; card.appendChild(c);}
  const controls=document.createElement("div"); controls.className="controls";
  const fb=document.createElement("output");
  function addBtn(label,text,primary=false){
    if(!text)return;
    const b=document.createElement("button"); b.textContent=label; if(primary)b.className="primary";
    b.onclick=async()=>{try{await navigator.clipboard.writeText(text); fb.textContent="Copied "+label;}catch{fb.textContent="Copy manually from details below.";}};
    controls.appendChild(b);
  }
  if(r.prompt) addBtn("Copy Prompt", r.prompt, true);
  if(r.batches && r.batches.length){
    r.batches.forEach(b=>addBtn("Copy "+b.id+" Prompt", b.agent_prompt||b.zip_prompt||b.web_prompt, b.id==="b01"));
  }
  if(r.path) addBtn("Copy Path", r.path);
  if(r.dashboard_path) addBtn("Copy Full Dashboard Path", r.dashboard_path);
  card.appendChild(controls); card.appendChild(fb);
  if(r.prompt){
    const d=document.createElement("details"), s=document.createElement("summary"), p=document.createElement("pre");
    s.textContent="View prompt"; p.textContent=r.prompt; d.appendChild(s); d.appendChild(p); card.appendChild(d);
  }
  container.appendChild(card);
}
</script></body></html>"""
