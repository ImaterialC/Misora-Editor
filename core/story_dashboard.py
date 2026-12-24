"""Offline Story dashboard. No GUI toolkit, remote scripts or live server."""
import json
import os
import subprocess
import webbrowser


def copy_to_clipboard(text):
    if os.name != "nt" or not text:
        return False
    try:
        system = os.path.join(os.environ["SystemRoot"], "System32")
        subprocess.run([os.path.join(system, "clip.exe")], input=text.encode("utf-16-le"),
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
    data = json.dumps(snapshot, ensure_ascii=True, allow_nan=False).replace("<", r"\u003c")
    return _PAGE.replace("@SNAPSHOT@", data)


_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Misora Story | Translation</title>
<style>
*{box-sizing:border-box}body{background:#f2f5fb;color:#172644;margin:0;font:16px/1.5 system-ui,sans-serif}
main{width:min(1050px,94%);margin:5vh auto}header,section{border:1px solid #dce3f1;border-radius:18px;
padding:clamp(16px,3vw,32px);margin-bottom:20px;background:white;box-shadow:0 6px 22px #23345f08}
header{color:#f8faff;background:linear-gradient(110deg,#172644,#354885)}
small,th{letter-spacing:.09em;font-weight:650;text-transform:uppercase;font-size:12px}
h1{font-size:clamp(22px,4vw,34px);margin:.4em 0}h2{font-size:20px;margin:0 0 14px}
span{display:inline-block;padding:4px 11px;border-radius:16px;font-size:14px;background:#ffffff21;margin:3px 5px 3px 0}
button{border:0;background:#e9edf8;color:#253361;border-radius:9px;padding:12px 17px;font:inherit;
font-weight:600;cursor:pointer;margin:0 8px 10px 0}button:first-child{color:white;background:#414dca}
button:hover{filter:brightness(1.12)}summary{cursor:pointer}pre,code,td{overflow-wrap:anywhere}
pre{white-space:pre-wrap;font:14px/1.6 monospace;padding:14px;background:#f5f7fc}
textarea{display:block;width:100%;height:150px}section{overflow-x:auto}table{border-collapse:collapse;width:100%}
td,th{padding:12px 10px;text-align:left;border-bottom:1px solid #e4e9f4}th{color:#516385}
td span{background:#eff2fa;color:#445778}.Held{color:#a33d11;background:#fff0df}
.Installed,.Ready{background:#dff7ed;color:#0b6651}footer{color:#47597b;padding:0 8px}
</style></head><body><main>
<header><small>MISORA &nbsp; / &nbsp; STORY TRANSLATION</small><h1 id="name"></h1><div id="badges"></div></header>
<section><div id="actions"></div><div role="status" id="feedback"></div><code id="path"></code>
<details><summary>View prompt</summary><pre id="prompt"></pre></details></section>
<section><h2 id="count"></h2><table><thead><tr><th>Episode</th><th>Title</th><th>Lines</th>
<th>Voices</th><th>Status</th><th>Flags</th></tr></thead><tbody id="rows"></tbody></table></section>
<footer id="hint"></footer></main>
<script id="snapshot" type="application/json">@SNAPSHOT@</script>
<script>
const byId=id=>document.getElementById(id), data=JSON.parse(byId("snapshot").textContent);
function add(parent,tag,text){const node=document.createElement(tag);node.textContent=text;
parent.appendChild(node);return node}
function copyButton(label,text){
  const button=add(byId("actions"),"button",label);
  button.onclick=async()=>{
    const feedback=byId("feedback");feedback.replaceChildren();
    try{await navigator.clipboard.writeText(text);feedback.textContent="Copied";}
    catch{feedback.textContent="Press Ctrl+C to copy the selected text.";
      const box=add(feedback,"textarea",text);box.readOnly=true;box.select()}
  };
}
byId("name").textContent=data.family+" / "+data.run;
for(const badge of [data.mode, data.mode==="Web"?"Host audit":"Built-in self-audit","Glossary v4",data.db])
  add(byId("badges"),"span",badge);
if(data.prompt)copyButton(data.mode==="Agent"?"Copy Agent Prompt":"Copy Prompt",data.prompt);
copyButton(data.mode==="ZIP"?"Copy ZIP Path":"Copy Job Path",data.path);
byId("path").textContent=data.path;byId("prompt").textContent=data.prompt;
byId("count").textContent=data.episodes.filter(e=>e.status==="Installed").length+" / "+data.episodes.length+" installed";
for(const e of data.episodes){
  const row=add(byId("rows"),"tr","");
  for(const field of [e.id,e.title,e.lines,e.voices])add(row,"td",field);
  const cell=add(row,"td","");add(cell,"span",e.status).className=e.status;
  if(e.reason)add(cell,"div",e.reason);
  add(row,"td",e.flags);
}
byId("hint").textContent=data.complete?"Complete. Option 3 in story.bat can undo this installation.":
  "When the worker finishes, choose Option 2 (Collect & Apply to Game) in story.bat. Resume to refresh this snapshot.";
</script></body></html>"""
