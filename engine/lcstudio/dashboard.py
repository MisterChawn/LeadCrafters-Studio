"""Local dashboard: http://127.0.0.1:8765 — Today · Ideas · Calendar · Review · Results, plus "Ask the Head of Content".

Security: binds to 127.0.0.1 only; rejects requests whose Host is not localhost (DNS-rebinding guard); every POST must
carry the per-run token embedded in the page; media is served only from For Review/ and Latest Content/.
"""
from __future__ import annotations

import datetime as dt
import json
import mimetypes
import secrets
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from . import export, ideas, metrics, scheduler
from .studio import Studio

TOKEN = secrets.token_urlsafe(24)
_lock = threading.Lock()


def review_items(st: Studio) -> list[dict]:
    ledger_f = st.p.data / "approvals.json"
    ledger = json.loads(ledger_f.read_text("utf-8"))["approvals"] if ledger_f.exists() else {}
    approved_src = {v.get("source"): v for v in ledger.values() if v.get("state") == "done"}
    manifests = {}
    for m in st.p.projects.glob("*/releases/*/manifest.json"):
        try:
            j = json.loads(m.read_text("utf-8"))
            manifests[j.get("review_folder")] = j
        except (OSError, ValueError):
            pass
    out = []
    for title_dir in sorted((d for d in st.p.review.iterdir() if d.is_dir()), key=lambda d: d.name) if st.p.review.exists() else []:
        for v in sorted((d for d in title_dir.iterdir() if d.is_dir()), key=lambda d: d.name, reverse=True):
            rel = str(v.relative_to(st.p.root))
            man = manifests.get(rel, {})
            files = sorted(f.name for f in v.iterdir() if f.is_file())
            out.append({"title": title_dir.name, "version": v.name, "folder": rel, "files": files,
                        "qa_pass": man.get("qa_pass"), "status": "approved" if rel in approved_src else man.get("status", "awaiting owner"),
                        "approved_path": approved_src.get(rel, {}).get("path"),
                        "caption": (v / "02 - Caption.txt").read_text("utf-8") if (v / "02 - Caption.txt").exists() else "",
                        "how": (v / "How to review.txt").read_text("utf-8") if (v / "How to review.txt").exists() else ""})
    return out


def api(st: Studio, path: str, q: dict) -> object:
    now = dt.datetime.now(dt.timezone.utc)
    today = st.today(now)
    if path == "/api/today":
        latest = export.latest_folders(st.p, 10)
        brief_f = st.p.reports / "daily" / f"{today.isoformat()} brief.md"
        return {"date": today.isoformat(), "weekday": today.strftime("%A"),
                "today": [c for c in ideas.calendar(st.s) if c["day"] == today.isoformat()],
                "review": [r for r in review_items(st) if r["status"] != "approved"][:6],
                "latest": [{"date": f.parent.name, "name": f.name, "path": str(f.relative_to(st.p.root))} for f in latest],
                "brief": brief_f.read_text("utf-8") if brief_f.exists() else None,
                "schedule": scheduler.status(st.conn, st.p.root, now)}
    if path == "/api/ideas":
        return st.s.ideas(q.get("status", [None])[0])
    if path == "/api/calendar":
        return ideas.calendar(st.s)
    if path == "/api/review":
        return review_items(st)
    if path == "/api/results":
        monday, _ = ideas.week_of(today)
        return {"this_week": metrics.scorecard(st.s, monday), "last_week": metrics.scorecard(st.s, monday - dt.timedelta(days=7))}
    if path == "/api/questions":
        return st.questions()
    raise KeyError(path)


def post(st: Studio, path: str, body: dict) -> object:
    if path == "/api/approve":
        folder = (st.p.root / body["folder"]).resolve()
        if not folder.is_relative_to(st.p.review.resolve()):
            raise PermissionError("can only approve folders inside For Review")
        with _lock:
            r = export.approve_and_save(st.p, folder, body.get("title") or folder.parent.name)
        return r
    if path == "/api/open":
        from .cli import open_folder
        target = export.latest_folders(st.p, 1)[0] if body.get("which") == "latest" and export.latest_folders(st.p, 1) else \
            (st.p.root / body.get("path", "")).resolve()
        if not Path(target).resolve().is_relative_to(st.p.root.resolve()):
            raise PermissionError("outside the studio folder")
        open_folder(Path(target))
        return {"opened": str(target)}
    if path == "/api/ask":
        return st.ask(str(body.get("question", "")))
    if path == "/api/revise":
        proj = st.p.projects / Path(str(body["project"])).name
        f = proj / "revisions.json"
        revs = json.loads(f.read_text("utf-8")) if f.exists() else []
        revs.append({"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "by": "Sam", "note": str(body["note"])[:2000], "status": "open"})
        proj.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(revs, indent=2, ensure_ascii=False), "utf-8")
        return {"saved": len(revs)}
    raise KeyError(path)


def make_handler(st: Studio, port: int):
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    media_roots = [st.p.review.resolve(), st.p.latest.resolve()]

    class H(BaseHTTPRequestHandler):
        server_version = "LeadCraftersStudio"

        def log_message(self, *a):  # quiet
            pass

        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, code: int, obj):
            self._send(code, json.dumps(obj, ensure_ascii=False, default=str).encode(), "application/json; charset=utf-8")

        def _host_ok(self) -> bool:
            if self.headers.get("Host") not in allowed_hosts:
                self._json(403, {"error": "bad host"})
                return False
            return True

        def do_GET(self):
            if not self._host_ok():
                return
            u = urlparse(self.path)
            try:
                if u.path == "/":
                    return self._send(200, PAGE.replace("__TOKEN__", TOKEN).encode(), "text/html; charset=utf-8",
                                      {"Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; media-src 'self'; img-src 'self' data:"})
                if u.path == "/font.ttf":
                    f = st.p.assets / "fonts/Inter-Variable.ttf"
                    return self._send(200, f.read_bytes(), "font/ttf")
                if u.path == "/media":
                    return self._media(parse_qs(u.query).get("path", [""])[0])
                with _lock:
                    return self._json(200, api(st, u.path, parse_qs(u.query)))
            except KeyError:
                return self._json(404, {"error": "not found"})
            except Exception as e:  # noqa: BLE001
                return self._json(500, {"error": f"{type(e).__name__}: {e}"})

        def _media(self, rel: str):
            f = (st.p.root / rel).resolve()
            if not any(f.is_relative_to(r) for r in media_roots) or not f.is_file():
                return self._json(404, {"error": "not found"})
            size = f.stat().st_size
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            rng = self.headers.get("Range")
            if rng and rng.startswith("bytes="):
                a, _, b = rng[6:].partition("-")
                start = int(a) if a else 0
                end = min(int(b) if b else size - 1, size - 1)
                with open(f, "rb") as fh:
                    fh.seek(start)
                    data = fh.read(end - start + 1)
                return self._send(206, data, ctype, {"Content-Range": f"bytes {start}-{end}/{size}", "Accept-Ranges": "bytes"})
            return self._send(200, f.read_bytes(), ctype, {"Accept-Ranges": "bytes"})

        def do_POST(self):
            if not self._host_ok():
                return
            if not secrets.compare_digest(self.headers.get("X-LCS-Token", ""), TOKEN):
                return self._json(403, {"error": "missing or wrong token"})
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if n > 64_000:
                    return self._json(413, {"error": "too large"})
                body = json.loads(self.rfile.read(n) or b"{}")
                return self._json(200, post(st, urlparse(self.path).path, body))
            except KeyError:
                return self._json(404, {"error": "not found"})
            except (export.ExportError, ValueError, PermissionError) as e:
                return self._json(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                return self._json(500, {"error": f"{type(e).__name__}: {e}"})

    return H


def make_server(port: int = 8765, st: Studio | None = None) -> ThreadingHTTPServer:
    st = st or Studio()
    return ThreadingHTTPServer(("127.0.0.1", port), make_handler(st, port))


def serve(port: int = 8765, open_browser: bool = True) -> None:
    srv = make_server(port)
    url = f"http://127.0.0.1:{port}/"
    print(f"LeadCrafters Studio dashboard: {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


PAGE = r"""<!doctype html><html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LeadCrafters Studio</title>
<style>
@font-face{font-family:Inter;src:url(/font.ttf) format("truetype");font-weight:100 900}
:root{--bg:#0B0B0B;--s1:#141414;--s2:#1C1C1C;--line:#2A2A2A;--t1:#F5F5F5;--t2:#B8B8B8;--t3:#7A7A7A;--gold:#E8A33D;--ok:#7BC47F;--bad:#E26D5A}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--t1);font:15px/1.5 Inter,system-ui,sans-serif;font-feature-settings:"tnum"}
header{display:flex;align-items:center;gap:28px;padding:18px 32px;border-bottom:1px solid var(--line);position:sticky;top:0;background:rgba(11,11,11,.92);backdrop-filter:blur(8px);z-index:2}
.mark{display:flex;align-items:center;gap:10px;font-weight:700;letter-spacing:-.01em}.mark i{width:6px;height:22px;background:var(--gold);transform:skewX(-20deg);display:block}
nav{display:flex;gap:4px}nav button{background:none;border:0;color:var(--t2);font:inherit;padding:8px 14px;border-radius:999px;cursor:pointer}
nav button.on{background:var(--s2);color:var(--t1)}nav button:hover{color:var(--t1)}
main{max-width:1180px;margin:0 auto;padding:32px}h1{font-size:30px;letter-spacing:-.02em;margin:0 0 4px}h2{font-size:17px;margin:0 0 14px;color:var(--t2);font-weight:600}
.sub{color:var(--t3);margin-bottom:28px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:18px}
.card{background:var(--s1);border:1px solid var(--line);border-radius:18px;padding:22px}.row{display:flex;justify-content:space-between;gap:12px;padding:10px 0;border-top:1px solid var(--line)}.row:first-of-type{border-top:0}
.pill{display:inline-block;font-size:12px;padding:3px 10px;border-radius:999px;background:var(--s2);color:var(--t2)}.pill.gold{background:rgba(232,163,61,.15);color:var(--gold)}.pill.ok{color:var(--ok)}.pill.bad{color:var(--bad)}
.btn{background:var(--t1);color:#0B0B0B;border:0;border-radius:12px;padding:11px 18px;font:600 14px Inter,sans-serif;cursor:pointer}.btn.ghost{background:var(--s2);color:var(--t1)}.btn.gold{background:var(--gold)}
.btn:disabled{opacity:.5;cursor:default}textarea,input{width:100%;background:var(--s2);border:1px solid var(--line);color:var(--t1);border-radius:12px;padding:12px;font:inherit}
.ask{display:flex;gap:10px;margin-bottom:26px}.ask input{flex:1}.muted{color:var(--t3)}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:9px 8px;border-top:1px solid var(--line)}th{color:var(--t3);font-weight:500;font-size:13px}
video{width:100%;max-width:300px;border-radius:14px;background:#000;aspect-ratio:9/16}.rev{display:grid;grid-template-columns:300px 1fr;gap:26px}pre{white-space:pre-wrap;font:13px/1.55 Inter,sans-serif;color:var(--t2);margin:0}
.toast{position:fixed;bottom:24px;left:50%;transform:translateX(-50%);background:var(--s2);border:1px solid var(--line);padding:12px 18px;border-radius:12px;display:none}
@media(max-width:760px){.rev{grid-template-columns:1fr}header{flex-wrap:wrap}}
</style></head><body>
<header><div class="mark"><i></i>LeadCrafters Studio</div><nav id="nav"></nav></header>
<main id="main"></main><div class="toast" id="toast"></div>
<script>
const TOKEN="__TOKEN__";const TABS=["Today","Ideas","Calendar","Review","Results"];let tab=location.hash.slice(1)||"Today";
const $=s=>document.querySelector(s);const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const md=s=>esc(s).split("\n").map(l=>l.startsWith("# ")?`<h3 style="margin:0 0 6px">${l.slice(2)}</h3>`:l.startsWith("## ")?`<div style="color:var(--gold);margin:14px 0 4px;font-weight:600">${l.slice(3)}</div>`:l.startsWith("- ")?`<div>· ${l.slice(2)}</div>`:l.startsWith("_")?`<div class="muted" style="margin-top:10px">${l.replace(/_/g,"")}</div>`:l).join("");
const get=p=>fetch(p).then(r=>r.json());const post=(p,b)=>fetch(p,{method:"POST",headers:{"Content-Type":"application/json","X-LCS-Token":TOKEN},body:JSON.stringify(b)}).then(async r=>{const j=await r.json();if(!r.ok)throw new Error(j.error);return j});
function toast(m){const t=$("#toast");t.textContent=m;t.style.display="block";clearTimeout(t._h);t._h=setTimeout(()=>t.style.display="none",4200)}
function nav(){$("#nav").innerHTML=TABS.map(t=>`<button class="${t==tab?"on":""}" onclick="go('${t}')">${t}</button>`).join("")}
function go(t){tab=t;location.hash=t;nav();render()}
const askBox=`<div class="ask"><input id="q" placeholder="Ask the Head of Content… e.g. “What should we post this week?”" onkeydown="if(event.key==='Enter')ask()"><button class="btn gold" onclick="ask()">Ask</button></div><div id="answer"></div>`;
async function ask(){const q=$("#q").value.trim();if(!q)return;$("#answer").innerHTML=`<div class="card muted">Thinking…</div>`;
 try{const r=await post("/api/ask",{question:q});$("#answer").innerHTML=`<div class="card" style="margin-bottom:22px">${r.answer?`<pre>${esc(r.answer)}</pre>`:`<b>Saved for the Head of Content.</b><p class="muted">${esc(r.how)}</p>`}</div>`}catch(e){$("#answer").innerHTML=`<div class="card">${esc(e.message)}</div>`}}
async function openLatest(){try{const r=await post("/api/open",{which:"latest"});toast("Opened "+r.opened)}catch(e){toast(e.message)}}
async function approve(btn){const folder=btn.dataset.folder,title=btn.dataset.title;if(!confirm(`Approve “${title}” and save it to Latest Content for upload?\n\nNothing is posted — it is only saved in the folder.`))return;btn.disabled=true;
 try{const r=await post("/api/approve",{folder,title});toast((r.created?"Saved: ":"Already saved: ")+r.path);render()}catch(e){toast("Not saved: "+e.message);btn.disabled=false}}
async function revise(project,id){const note=$("#"+id).value.trim();if(!note)return;try{await post("/api/revise",{project,note});toast("Change request saved");$("#"+id).value=""}catch(e){toast(e.message)}}
const slug=t=>t.toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"");
async function render(){const m=$("#main");m.innerHTML=`<p class="muted">Loading…</p>`;
 if(tab=="Today"){const d=await get("/api/today");
  m.innerHTML=`<h1>${esc(d.weekday)}</h1><div class="sub">${esc(d.date)} · Europe/London · ${d.schedule.paused?'<span class="pill bad">clock paused</span>':d.schedule.installed?'<span class="pill ok">clock on</span>':'<span class="pill">clock not installed</span>'}</div>${askBox}
  <div class="grid"><div class="card"><h2>Today's post</h2>${d.today.length?d.today.map(c=>`<div class="row"><span>${esc(c.title)}</span><span class="pill">${esc(c.format)}</span></div>`).join(""):'<p class="muted">Nothing planned today.</p>'}</div>
  <div class="card"><h2>Waiting for your review</h2>${d.review.length?d.review.map(r=>`<div class="row"><span>${esc(r.title)} <span class="muted">${esc(r.version)}</span></span><a href="#Review" onclick="go('Review')" class="pill gold">Review</a></div>`).join(""):'<p class="muted">All clear.</p>'}</div>
  <div class="card"><h2>Latest Content</h2>${d.latest.length?d.latest.slice(0,4).map(f=>`<div class="row"><span>${esc(f.name)}</span><span class="muted">${esc(f.date)}</span></div>`).join(""):'<p class="muted">Nothing approved yet.</p>'}<p><button class="btn" onclick="openLatest()" ${d.latest.length?"":"disabled"}>Open latest folder</button></p></div>
  <div class="card"><h2>Next on the clock</h2>${Object.entries(d.schedule.next).map(([k,v])=>`<div class="row"><span>${esc(k)}</span><span class="muted">${esc(v.replace("T"," ").slice(0,16))}</span></div>`).join("")}</div></div>
  ${d.brief?`<div class="card" style="margin-top:18px"><h2>This morning's brief</h2><div style="color:var(--t2)">${md(d.brief)}</div></div>`:""}`}
 if(tab=="Ideas"){const rows=await get("/api/ideas");m.innerHTML=`<h1>Ideas</h1><div class="sub">Scored out of 100 · 75+ shortlists · repeats within 45 days are marked duplicate</div><div class="card"><table><tr><th>Score</th><th>Idea</th><th>Pillar</th><th>Format</th><th>Status</th></tr>${rows.map(i=>`<tr><td><b>${i.score??""}</b></td><td>${esc(i.title)}${i.needs_evidence?' <span class="pill">needs evidence</span>':""}</td><td class="muted">${esc(i.pillar)}</td><td>${esc(i.format)}</td><td><span class="pill ${i.status=="shortlisted"?"gold":""}">${esc(i.status)}</span></td></tr>`).join("")}</table></div>`}
 if(tab=="Calendar"){const rows=await get("/api/calendar");m.innerHTML=`<h1>Calendar</h1><div class="sub">Five posts a week, planned Monday 07:30. Nothing is posted automatically.</div><div class="card">${rows.length?`<table><tr><th>Day</th><th>Post</th><th>Format</th><th>Why</th></tr>${rows.map(c=>`<tr><td>${esc(new Date(c.day+"T12:00").toLocaleDateString("en-GB",{weekday:"short",day:"numeric",month:"short"}))}</td><td>${esc(c.title)}</td><td>${esc(c.format)}</td><td class="muted">${esc(c.why)}</td></tr>`).join("")}</table>`:'<p class="muted">No plan yet. Run <code>lcs week</code>.</p>'}</div>`}
 if(tab=="Review"){const rows=await get("/api/review");m.innerHTML=`<h1>Review</h1><div class="sub">Watch, read, then approve. Approving saves the three upload files into Latest Content — it never posts.</div>`+(rows.length?rows.map((r,n)=>{const reel=r.files.find(f=>f.startsWith("01 - "));const cover=r.files.find(f=>f.startsWith("03 - "));const media=f=>"/media?path="+encodeURIComponent(r.folder+"/"+f);
  return `<div class="card" style="margin-bottom:18px"><div class="rev"><div>${reel?`<video controls preload="metadata" poster="${cover?media(cover):""}" src="${media(reel)}"></video>`:""}</div>
  <div><h1 style="font-size:24px">${esc(r.title)} <span class="muted">${esc(r.version)}</span></h1><p>${r.status=="approved"?`<span class="pill ok">approved → ${esc(r.approved_path)}</span>`:`<span class="pill gold">${esc(r.status)}</span>`} ${r.qa_pass===true?'<span class="pill ok">QA pass</span>':r.qa_pass===false?'<span class="pill bad">QA fail</span>':""}</p>
  <h2>Caption</h2><pre>${esc(r.caption)}</pre><h2 style="margin-top:16px">Files</h2><p class="muted">${r.files.map(esc).join(" · ")}</p>
  <p style="display:flex;gap:10px;flex-wrap:wrap"><button class="btn gold" ${r.status=="approved"?"disabled":""} data-folder="${esc(r.folder)}" data-title="${esc(r.title)}" onclick="approve(this)">Approve &amp; save for upload</button></p>
  <textarea id="rv${n}" rows="2" placeholder="Want changes? Describe them in plain English…"></textarea><p><button class="btn ghost" onclick="revise('${slug(r.title)}','rv${n}')">Send change request</button></p></div></div></div>`}).join(""):'<div class="card muted">Nothing in For Review.</div>')}
 if(tab=="Results"){const d=await get("/api/results");const t=w=>w.posts.length?`<table><tr><th>Post</th><th>Platform</th><th>Views</th><th>Saves</th><th>Shares</th><th>Enquiries</th><th>Score</th></tr>${w.posts.map(p=>`<tr><td>${esc(p.post_id)}</td><td>${esc(p.platform)}</td><td>${p.views??0}</td><td>${p.saves??0}</td><td>${p.shares??0}</td><td>${p.enquiries??"–"}</td><td><b>${p.score}</b></td></tr>`).join("")}</table>`:'<p class="muted">No metrics imported. Fill in Studio/Data/templates/metrics-template.csv, then <code>lcs metrics-import file.csv</code>.</p>';
  m.innerHTML=`<h1>Results</h1><div class="sub">From CSVs you import. No live account access.</div><div class="card" style="margin-bottom:18px"><h2>This week (from ${esc(d.this_week.week_start)})</h2>${t(d.this_week)}${d.this_week.lessons.map(l=>`<p class="muted">${esc(l)}</p>`).join("")}</div><div class="card"><h2>Last week</h2>${t(d.last_week)}</div>`}
}
window.addEventListener("hashchange",()=>{const t=location.hash.slice(1);if(t&&t!=tab){tab=t;nav();render()}});
nav();render();
</script></body></html>"""
