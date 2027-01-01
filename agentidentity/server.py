"""Local demo page on 127.0.0.1:8783. Standard library only; made-up data sets only.

GET  /                    the page
GET  /api/sets            the data sets, their agents and grants
GET  /api/replay?set=dev  replay the set's sequences through a fresh gate; every decision
POST /api/try             {"set", "agent_id", "grant_id", "principal": {"type","id"}, "tool", "args", "at"?}
                          the page signs the call with that agent's first active key (demo only) and decides it
GET  /api/log?set=dev     the demo log for that set, and whether its chain holds
"""
import html
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import log as dlog
from .files import load_world
from .gate import Agent, Gate, utc_now
from .replay import load_sequences, replay

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETS = ("dev", "heldout", "fresh")
STATE = os.path.join(ROOT, ".agentidentity")
GATES = {}

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Agent permissions</title><style>
:root{--bg:#fafaf9;--fg:#1c1917;--muted:#57534e;--ok:#15803d;--no:#b91c1c;--line:#e7e5e4;--card:#fff}
@media (prefers-color-scheme:dark){:root{--bg:#1c1917;--fg:#f5f5f4;--muted:#a8a29e;--ok:#4ade80;--no:#f87171;--line:#44403c;--card:#292524}}
body{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;margin:0;padding:16px;max-width:1100px;margin:auto}
h1{font-size:22px;margin:8px 0}p.sub{color:var(--muted);margin:0 0 16px}
section{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px 16px;margin:12px 0}
table{border-collapse:collapse;width:100%;font-size:14px}td,th{border-bottom:1px solid var(--line);padding:6px;text-align:left;vertical-align:top}
.allow{color:var(--ok);font-weight:600}.deny{color:var(--no);font-weight:600}
input,select,textarea,button{font:inherit;padding:4px 6px;margin:2px 0;max-width:100%}label{display:block;margin-top:6px}
.wrap{overflow-x:auto}</style></head><body>
<h1>Agent permissions</h1><p class="sub">Every agent call is checked against its own grants before it runs. Made-up data.</p>
<section><label>Data set <select id="set">SETOPTS</select></label>
<button id="go">Replay every call</button> <span id="sum"></span>
<div class="wrap"><table id="out"><thead><tr><th>Call</th><th>Agent</th><th>For</th><th>Tool</th><th>Decision</th><th>Why</th></tr></thead><tbody></tbody></table></div></section>
<section><b>Try a call</b>
<label>Agent <select id="agent"></select></label><label>Grant <select id="grant"></select></label>
<label>Acting for (type and id) <select id="ptype"><option>user</option><option>service</option></select> <input id="pid" value=""></label>
<label>Tool <input id="tool" value="read_file"></label><label>Arguments <input id="args" size="50" value='{"path": ""}'></label>
<button id="try">Check this call</button><div id="tryout"></div></section>
<script>
const $=s=>document.querySelector(s);let sets={};
function esc(s){return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function why(d){return d.decision==='allow'?'':d.reasons.map(r=>esc(r.message)).join('<br>')}
function row(d){return `<tr><td>${esc(d.ref||d.call_id)}</td><td>${esc(d.agent_id)}</td><td>${esc(d.principal)}</td><td>${esc(d.tool)}</td><td class="${d.decision}">${d.decision==='allow'?'Allowed':'Refused'}</td><td>${why(d)}</td></tr>`}
async function load(){sets=await (await fetch('/api/sets')).json();fill()}
function fill(){const s=sets[$('#set').value];$('#agent').innerHTML=s.agents.map(a=>`<option>${esc(a)}</option>`).join('');
 $('#grant').innerHTML=s.grants.map(g=>`<option>${esc(g)}</option>`).join('')}
$('#set').onchange=fill;
$('#go').onclick=async()=>{const r=await (await fetch('/api/replay?set='+$('#set').value)).json();
 $('#out tbody').innerHTML=r.decisions.map(row).join('');
 $('#sum').textContent=`${r.decisions.length} calls: ${r.allowed} allowed and run, ${r.refused} refused. Log chain holds: ${r.chain_ok?'yes':'no'}.`};
$('#try').onclick=async()=>{let args;try{args=JSON.parse($('#args').value)}catch(e){$('#tryout').textContent='Arguments must be JSON.';return}
 const body={set:$('#set').value,agent_id:$('#agent').value,grant_id:$('#grant').value,principal:{type:$('#ptype').value,id:$('#pid').value},tool:$('#tool').value,args};
 const r=await (await fetch('/api/try',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)})).json();
 $('#tryout').innerHTML=r.error?esc(r.error):`<table><tbody>${row(r)}</tbody></table>`};
load();
</script></body></html>"""


def _world(name):
    if name not in SETS:
        raise ValueError("unknown set")
    return load_world(os.path.join(ROOT, "data", name))


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("content-type", ctype + "; charset=utf-8")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path == "/":
                opts = "".join(f"<option>{html.escape(s)}</option>" for s in SETS)
                return self._send(200, PAGE.replace("SETOPTS", opts), "text/html")
            if u.path == "/api/sets":
                out = {}
                for s in SETS:
                    w = _world(s)
                    out[s] = {"agents": sorted(w.registry.agents), "grants": sorted(w.grants)}
                return self._send(200, out)
            if u.path == "/api/replay":
                name = q.get("set", ["dev"])[0]
                os.makedirs(STATE, exist_ok=True)
                path = os.path.join(STATE, f"replay-{name}.jsonl")
                if os.path.exists(path):
                    os.replace(path, path + ".previous")  # kept, not deleted
                decisions, _, runs = replay(_world(name), load_sequences(os.path.join(ROOT, "data", name)), path)
                ok, _n = dlog.verify(path)
                return self._send(200, {"decisions": decisions, "allowed": runs, "refused": len(decisions) - runs,
                                        "chain_ok": ok})
            if u.path == "/api/log":
                name = q.get("set", ["dev"])[0]
                path = os.path.join(STATE, f"try-{name}.jsonl")
                if not os.path.exists(path):
                    return self._send(200, {"lines": [], "chain_ok": True})
                ok, info = dlog.verify(path)
                return self._send(200, {"lines": dlog.read(path), "chain_ok": ok, "info": info})
        except ValueError as ex:
            return self._send(400, {"error": str(ex)})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if urlparse(self.path).path != "/api/try":
            return self._send(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or b"{}")
            if not isinstance(body, dict):
                return self._send(400, {"error": "The request body must be a JSON object."})
            for field, typ, label in (
                ("set", str, "a string"),
                ("agent_id", str, "a string"),
                ("grant_id", str, "a string"),
                ("principal", dict, "an object"),
                ("tool", str, "a string"),
                ("args", dict, "an object"),
                ("at", str, "a string"),
            ):
                if field in body and not isinstance(body[field], typ):
                    return self._send(400, {"error": f"{field} must be {label}."})
            name = body.get("set", "dev")
            w = _world(name)
            aid = body.get("agent_id")
            kid = next((k.key_id for k in w.keys.values() if k.agent_id == aid and k.status == "active"), None)
            if kid is None:
                return self._send(200, {"error": f"No active key on file for {aid}."})
            if name not in GATES:
                os.makedirs(STATE, exist_ok=True)
                GATES[name] = Gate(w, os.path.join(STATE, f"try-{name}.jsonl"))
            env = Agent(w, aid, kid).envelope(body.get("grant_id"), body.get("principal"), body.get("tool"),
                                              body.get("args") if isinstance(body.get("args"), dict) else {})
            entry, _ = GATES[name].call(env, lambda t, a: None, run_id="demo", at=body.get("at") or utc_now())
            return self._send(200, entry)
        except (ValueError, KeyError, TypeError) as ex:
            return self._send(400, {"error": str(ex)})


def serve(port=8783):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Agent permissions demo on http://127.0.0.1:{port}")
    srv.serve_forever()
