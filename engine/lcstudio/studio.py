"""One place that opens the studio (folders, database, the LeadCrafters scope) for the CLI, dashboard and scheduler."""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path

from . import brief, db, ideas, scout
from .paths import Paths

BRAND_FILE = "Studio/Assets/brand/leadcrafters.tokens.json"


def load_env(root: Path) -> dict:
    """Read .env (KEY=VALUE lines) without overriding real environment variables. Never logged."""
    f = root / ".env"
    if f.exists():
        for line in f.read_text("utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return {k: v for k, v in os.environ.items() if k.startswith("LCS_")}


class Studio:
    def __init__(self, root: Path | None = None, *, brand_file: str = BRAND_FILE):
        self.p = Paths(root).ensure()
        load_env(self.p.root)
        self.conn = db.connect(self.p.db)
        self.profile = json.loads((self.p.root / brand_file).read_text("utf-8"))
        db.register_brand(self.conn, self.profile)
        self.s = db.Scoped(self.conn, self.profile["brandId"], self.profile["workspaceId"])

    def today(self, now: dt.datetime | None = None) -> dt.date:
        return ideas.london_today(now)

    # ---- scheduled jobs (each takes the tz-aware 'now' so tests can use a fake clock)
    def job_research(self, now: dt.datetime) -> str:
        day = self.today(now)
        if not self.s.ideas():
            ideas.seed(self.s, day)
        provider = scout.RSSProvider(self.p.root / "config/sources.json")
        d = scout.run(self.s, provider, day, self.p.research, now=now)
        if d["items_fetched"] == 0 and d["errors"]:
            raise RuntimeError(f"no feed could be read ({len(d['errors'])} errors); see {self.p.research / day.isoformat() / 'digest.json'}")
        return f"{len(d['signals'])} signals from {d['items_fetched']} items"

    def job_brief(self, now: dt.datetime) -> str:
        return str(brief.daily_brief(self.p, self.s, self.today(now)).relative_to(self.p.root))

    def job_week(self, now: dt.datetime) -> str:
        return str(brief.week_note(self.p, self.s, self.today(now)).relative_to(self.p.root))

    def job_report(self, now: dt.datetime) -> str:
        return str(brief.friday_report(self.p, self.s, self.today(now)).relative_to(self.p.root))

    def runners(self) -> dict:
        return {"research": self.job_research, "brief": self.job_brief, "week": self.job_week, "report": self.job_report}

    # ---- Ask the Head of Content
    def ask(self, question: str, *, now: dt.datetime | None = None) -> dict:
        """Mode 'queue' (default): saves the question for the next Claude Code session and returns the command to run.
        Mode 'claude-cli' (opt-in via LCS_ASK_MODE): runs the local Claude Code CLI with the head-of-content agent,
        capped by LCS_ASK_DAILY_LIMIT (default 10) because each answer uses Sam's Claude plan."""
        question = question.strip()
        if not question or len(question) > 2000:
            raise ValueError("question must be 1–2000 characters")
        now = now or dt.datetime.now(dt.timezone.utc)
        qid = f"q-{now:%Y%m%d%H%M%S}-{uuid.uuid4().hex[:6]}"
        mode = os.environ.get("LCS_ASK_MODE", "queue")
        self.conn.execute("INSERT INTO questions(id, brand_id, workspace_id, asked_at, question, mode) VALUES (?,?,?,?,?,?)",
                          (qid, *self.s.scope, now.isoformat(timespec="seconds"), question, mode))
        if mode == "claude-cli" and shutil.which("claude"):
            limit = int(os.environ.get("LCS_ASK_DAILY_LIMIT", "10"))
            used = self.conn.execute("SELECT COUNT(*) FROM questions WHERE mode='claude-cli' AND answer IS NOT NULL AND substr(asked_at,1,10)=?",
                                     (now.date().isoformat(),)).fetchone()[0]
            if used >= limit:
                ans = f"Daily limit of {limit} answers reached (LCS_ASK_DAILY_LIMIT). The question is saved."
            else:
                r = subprocess.run(["claude", "-p", "--agent", "head-of-content", question], cwd=self.p.root, capture_output=True, text=True, timeout=600)
                ans = (r.stdout.strip() or r.stderr.strip() or "No answer returned.")[:8000]
        else:
            ans = None
        if ans:
            self.conn.execute("UPDATE questions SET answer=?, answered_at=? WHERE id=?", (ans, dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), qid))
        return {"id": qid, "mode": mode, "answer": ans,
                "how": None if ans else f'In this folder run:  claude --agent head-of-content   (then paste your question), or set LCS_ASK_MODE=claude-cli in .env'}

    def questions(self, limit: int = 20) -> list[dict]:
        return [dict(r) for r in self.s.q("SELECT * FROM questions WHERE {scope} ORDER BY asked_at DESC LIMIT ?", (limit,))]
