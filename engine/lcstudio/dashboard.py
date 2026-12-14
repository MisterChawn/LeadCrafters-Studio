"""Local dashboard: http://127.0.0.1:8765 — Today · Make · Ideas · Calendar · Review · Results, plus "Ask the Head of Content".

Security: binds to 127.0.0.1 only; rejects requests whose Host is not localhost (DNS-rebinding guard); every POST must
carry the per-run token embedded in the page; media is served only from For Review/ and Latest Content/.
"""
from __future__ import annotations

import datetime as dt
import json
import mimetypes
import re
import secrets
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from . import export, ideas, make, metrics, scheduler
from .studio import Studio

TOKEN = secrets.token_urlsafe(24)
STYLE_PICS = re.compile(r"/styles/([a-z0-9-]+)/(poster\.jpg|demo/stills/[A-Za-z0-9_.-]+\.jpg)")  # only style pictures are served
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
    if path == "/api/styles":
        return make.styles(st.p)
    if path == "/api/kits":
        return {"kits": make.KITS, "formats": make.FORMATS, "labels": list(make.LABELS)}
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
    if path == "/api/make/check":
        return make.check(body)
    if path == "/api/make":
        return make.save_request(st.p, body)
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
    lemo = make.lemo_root(st.p).resolve()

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
                if u.path == "/api/sound":
                    f = make.sound_file(st.p, parse_qs(u.query).get("name", [""])[0])
                    return self._send(200, f.read_bytes(), "audio/wav")
                if u.path == "/api/demo-film":
                    return self._file(make.demo_film(st.p, parse_qs(u.query).get("slug", [""])[0]))
                if STYLE_PICS.fullmatch(u.path):
                    return self._lemo(u.path)
                with _lock:
                    return self._json(200, api(st, u.path, parse_qs(u.query)))
            except KeyError:
                return self._json(404, {"error": "not found"})
            except (ValueError, RuntimeError) as e:
                return self._json(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                return self._json(500, {"error": f"{type(e).__name__}: {e}"})

        def _lemo(self, path: str):
            """Serve the Opuscar library read-only so style posters and live demos open in the Make tab."""
            f = (lemo / path.lstrip("/")).resolve()
            if not f.is_relative_to(lemo) or not f.is_file():
                return self._json(404, {"error": "not found"})
            return self._send(200, f.read_bytes(), "image/jpeg", {"Cache-Control": "max-age=3600"})

        def _upload(self, q: dict):
            d = make.request_dir(st.p, q.get("req", [""])[0])
            name = make.safe_upload_name(q.get("name", [""])[0])
            n = int(self.headers.get("Content-Length", "0"))
            if n <= 0 or n > make.UPLOAD_MAX:
                raise ValueError("file is empty or over 1 GB")
            out = d / "inbox" / name
            i = 2
            while out.exists():
                out = out.with_name(f"{Path(name).stem} ({i}){Path(name).suffix}")
                i += 1
            left = n
            with open(out, "wb") as fh:
                while left:
                    chunk = self.rfile.read(min(left, 1 << 20))
                    if not chunk:
                        break
                    fh.write(chunk)
                    left -= len(chunk)
            if left:
                out.unlink(missing_ok=True)
                raise ValueError("upload was cut off")
            return self._json(200, {"saved": out.relative_to(st.p.root).as_posix(), "bytes": n})

        def _media(self, rel: str):
            f = (st.p.root / rel).resolve()
            if not any(f.is_relative_to(r) for r in media_roots) or not f.is_file():
                return self._json(404, {"error": "not found"})
            return self._file(f)

        def _file(self, f: Path):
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
                u = urlparse(self.path)
                if u.path == "/api/upload":
                    return self._upload(parse_qs(u.query))
                n = int(self.headers.get("Content-Length", "0"))
                if n > 64_000:
                    return self._json(413, {"error": "too large"})
                body = json.loads(self.rfile.read(n) or b"{}")
                return self._json(200, post(st, urlparse(self.path).path, body))
            except KeyError:
                return self._json(404, {"error": "not found"})
            except (export.ExportError, ValueError, PermissionError, RuntimeError) as e:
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
.steps{display:flex;gap:8px;margin:0 0 24px;flex-wrap:wrap}.steps button{background:var(--s1);border:1px solid var(--line);color:var(--t2);font:inherit;padding:9px 16px;border-radius:999px;cursor:pointer}
.steps button.on{border-color:var(--gold);color:var(--t1)}.steps b{color:var(--gold);margin-right:6px}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:16px}.chip{background:var(--s2);border:1px solid var(--line);color:var(--t2);font:13px Inter,sans-serif;padding:6px 12px;border-radius:999px;cursor:pointer}.chip.on{background:var(--gold);color:#0B0B0B;border-color:var(--gold)}
.sg{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px}.sc{background:var(--s1);border:1px solid var(--line);border-radius:16px;overflow:hidden;cursor:pointer;transition:border-color .2s,transform .2s}
.sc:hover{border-color:#555;transform:translateY(-2px)}.sc.on{border-color:var(--gold);box-shadow:0 0 0 2px var(--gold)}.sc img{width:100%;aspect-ratio:16/9;object-fit:cover;display:block;background:#000}
.sc div{padding:12px 14px}.sc b{display:block}.sc small{color:var(--t3);display:block;margin-top:2px}.sc p{margin:6px 0 0;color:var(--t2);font-size:13px;line-height:1.4}
.modal{position:fixed;inset:0;background:rgba(0,0,0,.8);display:none;align-items:center;justify-content:center;z-index:9;padding:24px}.modal.on{display:flex}
.mbox{background:var(--s1);border:1px solid var(--line);border-radius:20px;max-width:1000px;width:100%;max-height:92vh;overflow:auto;padding:22px}
.stage{position:relative;width:100%;aspect-ratio:16/9;background:#000;border-radius:12px;overflow:hidden}.stage img,.stage .fw{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.stage iframe{position:absolute;left:0;top:0;width:1920px;height:1080px;border:0;transform-origin:0 0}
label.f{display:block;margin:14px 0 6px;color:var(--t2);font-size:13px}.two{display:grid;grid-template-columns:1fr 1fr;gap:14px}.three{display:grid;grid-template-columns:2fr 1fr 1fr;gap:14px}
select{width:100%;background:var(--s2);border:1px solid var(--line);color:var(--t1);border-radius:12px;padding:12px;font:inherit}
.shot{display:grid;grid-template-columns:28px 1.4fr 1.2fr 1fr 70px 34px;gap:8px;align-items:start;margin-bottom:8px}.shot span{color:var(--gold);padding-top:12px;font-weight:700}
.shot button{background:var(--s2);border:1px solid var(--line);color:var(--t2);border-radius:10px;height:44px;cursor:pointer}
.chk div{padding:6px 0}.chk .b{color:var(--bad)}.chk .w{color:var(--gold)}.chk .ok{color:var(--ok)}
.kit{background:var(--s1);border:1px solid var(--line);border-radius:16px;padding:16px;cursor:pointer}.kit.on{border-color:var(--gold);box-shadow:0 0 0 2px var(--gold)}
.snd{display:inline-block;margin:8px 6px 0 0;background:var(--s2);border:1px solid var(--line);color:var(--t1);font:13px Inter,sans-serif;padding:6px 10px;border-radius:999px;cursor:pointer}.snd:hover{border-color:var(--gold)}
.board{display:flex;gap:14px;overflow-x:auto;padding-bottom:12px}.frame{flex:0 0 auto;width:200px}.fr{position:relative;border-radius:12px;overflow:hidden;background:#000 center/cover no-repeat;border:1px solid var(--line)}
.fr .sh{position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.15),rgba(0,0,0,.65))}.fr .tx{position:absolute;left:10%;right:14%;top:38%;font-weight:800;font-size:17px;line-height:1.15;letter-spacing:-.01em;text-wrap:balance}
.fr .lb{position:absolute;left:8px;top:8px;font-size:9px;background:rgba(0,0,0,.6);padding:2px 6px;border-radius:6px;color:#ddd}.fr .no{position:absolute;right:8px;bottom:8px;font-size:11px;color:var(--gold);font-weight:700}
.frame p{margin:6px 0 0;font-size:12px;color:var(--t2);line-height:1.35}.tl{display:flex;height:10px;border-radius:6px;overflow:hidden;margin:14px 0 4px;background:var(--s2)}.tl i{display:block;border-right:2px solid var(--bg)}

</style></head><body>
<header><div class="mark"><i></i>LeadCrafters Studio</div><nav id="nav"></nav></header>
<main id="main"></main><div class="toast" id="toast"></div>
<script>
const TOKEN="__TOKEN__";const TABS=["Today","Make","Ideas","Calendar","Review","Results"];let tab=location.hash.slice(1)||"Today";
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
 if(tab=="Make"){return makeTab(m)}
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
/* ---------- Make: style → details → sound → storyboard ---------- */
let STY=null,KITS=null,mstep=1,cat="All",q="";
const M=Object.assign({style:"",title:"",for:"LeadCrafters",format:"reel",length:30,kit:"clean-app",music:false,label:"Concept demo",live_confirmed:false,hook:"",script:"",shots:[{what:"",text:"",use:"",secs:3}],end_card:"",notes:""},JSON.parse(localStorage.getItem("lcs-make")||"{}"));let FILES=[];
const keep=()=>localStorage.setItem("lcs-make",JSON.stringify(M));
const body=()=>({...M,script:M.script.split("\n").map(s=>s.trim()).filter(Boolean)});
const sty=()=>STY.find(s=>s.slug==M.style);const poster=s=>`/styles/${s}/poster.jpg`;
async function makeTab(m){if(!STY){[STY,KITS]=await Promise.all([get("/api/styles"),get("/api/kits")])}
 const st=sty();m.innerHTML=`<h1>Make a video</h1><div class="sub">Pick a look, write what you want, hear the sounds and see a rough storyboard before anything is built. Nothing is posted.</div>
 <div class="steps">${["Style","Details","Sound","Storyboard & send"].map((t,i)=>`<button class="${mstep==i+1?"on":""}" onclick="mgo(${i+1})"><b>${i+1}</b>${t}${i==0&&st?` · ${esc(st.name)}`:""}</button>`).join("")}</div><div id="mk"></div>
 <div class="modal" id="md" onclick="if(event.target==this)closeMd()"><div class="mbox" id="mb"></div></div>`;mdraw()}
function mgo(n){mstep=n;makeTab($("#main"))}
function mdraw(){const k=$("#mk");if(mstep==1)return drawStyles(k);if(mstep==2)return drawDetails(k);if(mstep==3)return drawSound(k);drawBoard(k)}
function drawStyles(k){const cats=["All",...new Set(STY.map(s=>s.category))];const list=STY.filter(s=>(cat=="All"||s.category==cat)&&(!q||(s.name+" "+s.line+" "+s.uses.join(" ")).toLowerCase().includes(q.toLowerCase())));
 k.innerHTML=`<div class="ask"><input id="sq" placeholder="Search ${STY.length} styles… e.g. “app”, “paper”, “3D”, “news”" value="${esc(q)}" oninput="q=this.value;drawStylesGrid()"></div>
 <div class="chips">${cats.map(c=>`<button class="chip ${c==cat?"on":""}" onclick="cat='${esc(c)}';mdraw()">${esc(c)}</button>`).join("")}</div><div class="sg" id="sg"></div>`;drawStylesGrid()}
function drawStylesGrid(){const list=STY.filter(s=>(cat=="All"||s.category==cat)&&(!q||(s.name+" "+s.line+" "+s.uses.join(" ")).toLowerCase().includes(q.toLowerCase())));
 $("#sg").innerHTML=list.map(s=>`<div class="sc ${s.slug==M.style?"on":""}" onclick="openStyle('${s.slug}')">${s.poster?`<img loading="lazy" src="${poster(s.slug)}" alt="">`:`<div style="aspect-ratio:16/9;background:#222"></div>`}
 <div><b>${esc(s.num)} · ${esc(s.name)}</b><small>${esc(s.category)}</small><p>${esc(s.line)}</p></div></div>`).join("")||'<p class="muted">No style matches.</p>'}
function openStyle(slug){const s=STY.find(x=>x.slug==slug);$("#mb").innerHTML=`<div style="display:flex;justify-content:space-between;align-items:start;gap:16px"><div><h1 style="font-size:24px">${esc(s.num)} · ${esc(s.name)}</h1><div class="muted">${esc(s.category)} · example film “${esc(s.film)}”</div></div><button class="btn ghost" onclick="closeMd()">Close</button></div>
 <div class="stage" id="stg" style="margin:16px 0"><img src="${poster(s.slug)}" alt=""></div>
 <p>${esc(s.line)}</p><p class="muted">Good for: ${s.uses.map(esc).join(" · ")}</p>
 ${s.stills.length?`<div style="display:flex;gap:8px;margin-bottom:12px">${s.stills.map(x=>`<img src="/styles/${s.slug}/demo/stills/${x}" style="width:160px;aspect-ratio:16/9;object-fit:cover;border-radius:8px;cursor:pointer" onclick="$('#stg').innerHTML='<img src=&quot;'+this.src+'&quot;>'">`).join("")}</div>`:""}
 <p style="display:flex;gap:10px;flex-wrap:wrap">${s.film?`<button class="btn ghost" id="pv" onclick="playFilm('${s.slug}')">▶ Watch the demo film (with sound)</button>`:""}<button class="btn gold" onclick="useStyle('${s.slug}')">Use this style</button></p>
 <p class="muted" style="font-size:13px">The demo film is the style's own example, made by the Opuscar team: it shows the look and sound, not your content. The first play downloads it once (about 4–12 MB) from Opuscar's free public site, checks it, and keeps it on this computer. Your video is built in your format with your words.</p>`;$("#md").classList.add("on")}
function closeMd(){$("#md").classList.remove("on");$("#mb").innerHTML=""}
function useStyle(slug){M.style=slug;keep();closeMd();mgo(2)}
function playFilm(slug){const b=$("#pv");b.disabled=true;b.textContent="Downloading…";$("#stg").innerHTML=`<video class="fw" controls autoplay playsinline src="/api/demo-film?slug=${slug}"></video>`;
 const v=$("#stg video");v.oncanplay=()=>{b.textContent="Playing"};v.onerror=async()=>{let m="Couldn't load the demo film.";try{const r=await fetch("/api/demo-film?slug="+slug);m=(await r.json()).error||m}catch(e){}b.textContent="Not available";toast(m)}}
function fld(id,lab,ph,v,rows){return `<label class="f">${lab}</label>`+(rows?`<textarea rows="${rows}" placeholder="${esc(ph)}" oninput="M.${id}=this.value;keep();chk()">${esc(v)}</textarea>`:`<input placeholder="${esc(ph)}" value="${esc(v)}" oninput="M.${id}=this.value;keep();chk()">`)}
function drawDetails(k){if(!M.style){k.innerHTML='<div class="card">Pick a style first. <button class="btn gold" onclick="mgo(1)">Choose a style</button></div>';return}
 k.innerHTML=`<div class="rev" style="grid-template-columns:1fr 320px"><div class="card">
 <div class="two"><div>${fld("title","Title","e.g. Who replies while you work",M.title)}</div><div>${fld("for","Who is it for (brand)","LeadCrafters or the client's name",M.for)}</div></div>
 <div class="three"><div><label class="f">Format</label><select onchange="M.format=this.value;keep()">${Object.entries(KITS.formats).map(([k2,v])=>`<option value="${k2}" ${M.format==k2?"selected":""}>${esc(v)}</option>`).join("")}</select></div>
 <div><label class="f">Length</label><select onchange="M.length=+this.value;keep();chk()">${[15,20,30,45,60].map(n=>`<option ${M.length==n?"selected":""}>${n}</option>`).join("")}</select></div>
 <div><label class="f">Label on screen</label><select onchange="M.label=this.value;keep();drawDetails($('#mk'))">${KITS.labels.map(l=>`<option ${M.label==l?"selected":""}>${l}</option>`).join("")}</select></div></div>
 ${M.label=="Workflow demo"?`<label class="f"><input type="checkbox" style="width:auto" ${M.live_confirmed?"checked":""} onchange="M.live_confirmed=this.checked;keep();chk()"> I confirm this feature is live for a real client</label>`:""}
 ${fld("hook","Hook: the first line people see (aim for under 9 words)","e.g. Who replies while you work?",M.hook)}
 ${fld("script","Script: one on-screen line per row, in order","Enquiries land at 9pm.\nThe assistant replies in seconds.\nYou wake up to a booking.",M.script,5)}
 <label class="f">Shots: what we see, the words on it, what footage or screenshot to use, seconds</label><div id="shots"></div>
 <button class="btn ghost" onclick="M.shots.push({what:'',text:'',use:'',secs:3});keep();drawShots()">+ Add shot</button>
 ${fld("end_card","End card","e.g. Logo + website address",M.end_card)}
 <label class="f">Content to use (screen recordings, screenshots, logo, photos). Saved privately, never on GitHub.</label><input type="file" multiple onchange="FILES=[...this.files];$('#fl').innerHTML=FILES.map(f=>esc(f.name)+' · '+(f.size/1048576).toFixed(1)+' MB').join('<br>')"><div id="fl" class="muted" style="margin-top:6px;font-size:13px">${FILES.map(f=>esc(f.name)).join("<br>")}</div>
 ${fld("notes","Anything else (mood, things to avoid, examples you like)","",M.notes,3)}
 <p style="margin-top:18px"><button class="btn gold" onclick="mgo(3)">Next: sound →</button></p></div>
 <div><div class="card" style="position:sticky;top:90px"><h2>Checks</h2><div id="ck" class="chk muted">…</div></div></div></div>`;drawShots();chk()}
function drawShots(){$("#shots").innerHTML=M.shots.map((s,i)=>`<div class="shot"><span>${i+1}</span>
 <textarea rows="2" placeholder="What we see" oninput="M.shots[${i}].what=this.value;keep()">${esc(s.what)}</textarea>
 <textarea rows="2" placeholder="Words on screen" oninput="M.shots[${i}].text=this.value;keep();chk()">${esc(s.text)}</textarea>
 <input placeholder="Use: e.g. walk-round video" value="${esc(s.use)}" oninput="M.shots[${i}].use=this.value;keep()">
 <input type="number" min="1" max="20" step="0.5" value="${s.secs}" oninput="M.shots[${i}].secs=+this.value;keep();chk()" title="seconds">
 <button title="remove" onclick="M.shots.splice(${i},1);keep();drawShots();chk()">✕</button></div>`).join("")}
let ckT;function chk(){clearTimeout(ckT);ckT=setTimeout(async()=>{const el=$("#ck");if(!el)return;try{const r=await post("/api/make/check",body());
 el.innerHTML=`<div>Reading time about <b>${r.est_secs} s</b> of ${M.length} s</div>`+r.blockers.map(b=>`<div class="b">✕ ${esc(b)}</div>`).join("")+r.warnings.map(w=>`<div class="w">! ${esc(w)}</div>`).join("")+(r.blockers.length+r.warnings.length?"":`<div class="ok">✓ All clear</div>`)}catch(e){el.textContent=e.message}},350)}
const sndCache={};function playSnd(btn,name){btn.textContent="making…";const a=sndCache[name]||(sndCache[name]=new Audio("/api/sound?name="+encodeURIComponent(name)));
 a.currentTime=0;a.play().then(()=>btn.textContent="▶ "+name).catch(()=>{btn.textContent="✕ "+name;toast("Earshot couldn't make that sound here. Run lcs doctor.")})}
function drawSound(k){k.innerHTML=`<div class="sub">Tap a sound to hear it. Earshot makes each one on your computer the first time (a few seconds), then it's instant.</div>
 <div class="grid">${KITS.kits.map(t=>`<div class="kit ${M.kit==t.id?"on":""}" onclick="M.kit='${t.id}';keep();document.querySelectorAll('.kit').forEach(e=>e.classList.remove('on'));this.classList.add('on')">
 <b>${esc(t.name)}</b><p class="muted" style="margin:6px 0 0">${esc(t.says)}</p>${t.sounds.map(n=>`<button class="snd" onclick="event.stopPropagation();playSnd(this,'${n}')">▶ ${n}</button>`).join("")}</div>`).join("")}</div>
 <label class="f" style="margin-top:20px"><input type="checkbox" style="width:auto" ${M.music?"checked":""} onchange="M.music=this.checked;keep()"> Add a music bed under the effects (made offline; if the music tool isn't set up on this PC, the department will say so instead of swapping in something else)</label>
 <p style="margin-top:18px"><button class="btn gold" onclick="mgo(4)">Next: storyboard →</button></p>`}
function drawBoard(k){const s=sty();if(!s){k.innerHTML='<div class="card">Pick a style first.</div>';return}const b=body();const ar=M.format=="reel"?"9/16":M.format=="square"?"1/1":"16/9";const w=M.format=="landscape"?320:M.format=="square"?220:200;
 const frames=[{t:b.hook,d:"Hook",s:Math.max(1.5,b.hook.length/15+1.5)},...b.script.map((l,i)=>({t:l,d:"Line "+(i+1),s:Math.max(1.5,l.length/15+1.5)})),...M.shots.filter(x=>x.what||x.text).map((x,i)=>({t:x.text,d:`Shot ${i+1}: ${x.what}${x.use?" · uses "+x.use:""}`,s:Math.max(+x.secs||0,x.text?x.text.length/15+1.5:0)})),{t:M.end_card||"End card",d:"End card",s:3}];
 const tot=frames.reduce((a,f)=>a+f.s,0);const kit=KITS.kits.find(x=>x.id==M.kit);
 k.innerHTML=`<div class="card" style="margin-bottom:18px"><h2>Rough storyboard</h2><p class="muted" style="margin-top:-6px">The style's look behind your words, in your format. It's a sketch for deciding, not the finished film.</p>
 <div class="board">${frames.map((f,i)=>`<div class="frame" style="width:${w}px"><div class="fr" style="aspect-ratio:${ar};background-image:url('${poster(s.slug)}')"><div class="sh"></div><div class="lb">${esc(M.label)}</div><div class="tx">${esc(f.t)}</div><div class="no">${i+1} · ${f.s.toFixed(1)} s</div></div><p>${esc(f.d)}</p></div>`).join("")}</div>
 <div class="tl">${frames.map((f,i)=>`<i style="flex:${f.s};background:${i%2?"#8a6224":"var(--gold)"}"></i>`).join("")}</div><div class="muted" style="font-size:13px">About ${tot.toFixed(0)} s of reading time against ${M.length} s</div></div>
 <div class="grid"><div class="card"><h2>Summary</h2><div class="row"><span>Style</span><span>${esc(s.num)} · ${esc(s.name)}</span></div><div class="row"><span>Format</span><span>${esc(KITS.formats[M.format])} · ${M.length} s</span></div>
 <div class="row"><span>Sound</span><span>${esc(kit.name)}${M.music?" + music":""}</span></div><div class="row"><span>Label</span><span>${esc(M.label)}</span></div><div class="row"><span>Files</span><span>${FILES.length}</span></div><div class="row"><span>For</span><span>${esc(M.for)}</span></div></div>
 <div class="card"><h2>Send to the department</h2><div id="ck" class="chk muted">…</div><p><button class="btn gold" id="sendBtn" onclick="sendReq()">Save request</button></p><div id="sent"></div>
 <p class="muted" style="font-size:13px">Saved privately in <code>Private/requests/</code>. Nothing is built, posted or sent until you ask Claude to build it.</p></div></div>`;chk()}
async function sendReq(){const btn=$("#sendBtn");btn.disabled=true;try{const r=await post("/api/make",body());let n=0;
 for(const f of FILES){btn.textContent=`Uploading ${++n}/${FILES.length}: ${f.name}`;const x=await fetch(`/api/upload?req=${r.slug}&name=${encodeURIComponent(f.name)}`,{method:"POST",headers:{"X-LCS-Token":TOKEN},body:f});if(!x.ok)throw new Error((await x.json()).error+" ("+f.name+")")}
 btn.textContent="Saved";$("#sent").innerHTML=`<div class="card" style="background:var(--s2)"><b>Saved:</b> ${esc(r.saved)}<p>${esc(r.next)}</p><button class="btn ghost" onclick="navigator.clipboard.writeText('Build the request in ${esc(r.saved)}');toast('Copied')">Copy the words to say</button></div>`;
 localStorage.removeItem("lcs-make")}catch(e){toast("Not saved: "+e.message);btn.disabled=false;btn.textContent="Save request"}}
window.addEventListener("hashchange",()=>{const t=location.hash.slice(1);if(t&&t!=tab){tab=t;nav();render()}});
nav();render();
</script></body></html>"""
