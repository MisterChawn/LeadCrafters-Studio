"""Dashboard API (localhost guard, token, approve) and an end-to-end run on a fresh studio."""
import datetime as dt
import json
import socket
import threading
import urllib.error
import urllib.request

import pytest

from lcstudio import cli, dashboard, export, scheduler, scout
from lcstudio.studio import Studio
from conftest import REPO, london


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def server(root, make_review):
    st = Studio(root)
    port = free_port()
    srv = dashboard.make_server(port, st)
    t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
    yield st, f"http://127.0.0.1:{port}"
    srv.shutdown()


def req(url, data=None, token=None, host=None):
    r = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None, method="POST" if data is not None else "GET")
    if token: r.add_header("X-LCS-Token", token)
    if host: r.add_header("Host", host)
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_pages_and_api(server):
    st, url = server
    code, html = req(url + "/")
    assert code == 200 and b"Ask the Head of Content" in html and dashboard.TOKEN.encode() in html
    for p in ("today", "ideas", "calendar", "review", "results", "questions"):
        assert req(f"{url}/api/{p}")[0] == 200


def test_post_needs_token_and_host_is_checked(server):
    st, url = server
    assert req(url + "/api/ask", {"question": "hi"})[0] == 403
    assert req(url + "/api/today", host="attacker.example")[0] == 403


def test_approve_from_dashboard_and_media_sandbox(server, make_review):
    st, url = server
    d = make_review("Dash Post")
    code, body = req(url + "/api/approve", {"folder": str(d.relative_to(st.p.root)), "title": "Dash Post"}, token=dashboard.TOKEN)
    assert code == 200 and json.loads(body)["created"]
    code, body = req(url + "/api/approve", {"folder": str(d.relative_to(st.p.root)), "title": "Dash Post"}, token=dashboard.TOKEN)
    assert json.loads(body)["created"] is False
    rv = json.loads(req(url + "/api/review")[1])
    assert rv[0]["status"] == "approved"
    assert req(url + "/api/approve", {"folder": "Studio/Data", "title": "x"}, token=dashboard.TOKEN)[0] == 400
    assert req(url + "/media?path=" + urllib.request.quote(str((d / "01 - Reel.mp4").relative_to(st.p.root))))[0] == 200
    assert req(url + "/media?path=Studio/Assets/brand/leadcrafters.tokens.json")[0] == 404
    assert req(url + "/media?path=../../etc/passwd")[0] == 404


def test_ask_is_queued_by_default(server, monkeypatch):
    st, url = server
    monkeypatch.delenv("LCS_ASK_MODE", raising=False)
    code, body = req(url + "/api/ask", {"question": "What should we post this week?"}, token=dashboard.TOKEN)
    j = json.loads(body)
    assert code == 200 and j["answer"] is None and "head-of-content" in j["how"]
    assert json.loads(req(url + "/api/questions")[1])[0]["question"] == "What should we post this week?"


def test_end_to_end_fresh_studio(root, make_review, monkeypatch, capsys):
    """setup → scheduled day (fake clock, fixture research) → plan → create → review package → approve → Latest Content."""
    monkeypatch.setenv("LCS_ROOT", str(root))
    assert cli.main(["setup"]) == 0
    st = Studio(root)
    monkeypatch.setattr(scout, "RSSProvider", lambda _f: scout.FixtureProvider(REPO / "tests/fixtures/research"))
    res = scheduler.tick(st.conn, st.runners(), now=london(2026, 12, 14, 8, 0), data_dir=st.p.data)   # Monday 08:00, woke late
    assert [r["job"] for r in res] == ["research", "brief", "week"] and all(r["status"] == "done" for r in res)
    assert (st.p.reports / "daily/2026-12-14 brief.md").exists() and (st.p.reports / "weekly/2026-W51 plan.md").exists()
    assert len(scheduler.tick(st.conn, st.runners(), now=london(2026, 12, 14, 8, 10), data_dir=st.p.data)) == 0
    first = st.conn.execute("SELECT idea_id FROM calendar ORDER BY day LIMIT 1").fetchone()[0]
    assert cli.main(["create", first]) == 0
    d = make_review("Who replies while you work", "v01")
    assert cli.main(["approve", "Who replies while you work"]) == 0
    out = capsys.readouterr().out
    assert "Saved for upload" in out
    posts = export.latest_folders(st.p)
    assert len(posts) == 1 and sorted(x.name for x in posts[0].iterdir()) == ["01 - Reel.mp4", "02 - Caption.txt", "03 - Cover.jpg"]
    assert cli.main(["approve", "Who replies while you work"]) == 0 and "Already saved" in capsys.readouterr().out
    res = scheduler.tick(st.conn, st.runners(), now=london(2026, 12, 18, 17, 5), data_dir=st.p.data)
    assert [r["job"] for r in res] == ["research", "brief", "report"]
    report = (st.p.reports / "weekly/2026-W51 report.md").read_text()
    assert "Who replies while you work" in report or "No metrics" in report
