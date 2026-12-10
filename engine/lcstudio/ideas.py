"""Ideas: seeding, scoring (out of 100; 75+ shortlists), 45-day dedupe and the five-post week plan.

Score = audience fit (25) + freshness (15) + evidence readiness (15) + showability (15) + novelty (15) + brand safety (15).
"""
from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from .db import Scoped

LONDON = ZoneInfo("Europe/London")
SHORTLIST_AT = 75
DEDUPE_DAYS = 45
SEEDS = Path(__file__).with_name("seeds.json")
STOP = set("a an the and or of to for your you our we it is are be on in at with what why how who this that by from not do does can".split())
# topics that must never be the subject of public content (they reveal private method)
UNSAFE = re.compile(r"(?i)\b(bid|bids|bidding|cpl|cpa|cost per lead|exclusion|lookalike|audience size|targeting|lead routing|threshold|supplier cost|account structure|system prompt|ai prompt)s?\b")


def london_today(now: dt.datetime | None = None) -> dt.date:
    now = now or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    return now.astimezone(LONDON).date()


def tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", title.lower().replace("'", ""))
    return {w[:-1] if w.endswith("s") and len(w) > 3 else w for w in words if w not in STOP}


def norm_key(title: str) -> str:
    return " ".join(sorted(tokens(title)))


def similarity(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def score(idea: dict, recent_titles: list[str], *, signal_age_days: int | None = None) -> tuple[int, dict]:
    fit = max(0, min(25, int(idea.get("fit", 15))))
    fresh = 15 if signal_age_days is not None and signal_age_days <= 2 else 10 if signal_age_days is not None and signal_age_days <= 7 else 4   # evergreen seeds: 4
    ev = 15 if not idea.get("needs_evidence") else (10 if idea.get("evidence_ids") else 0)
    show = max(0, min(15, int(idea.get("show", 8))))
    sim = max((similarity(idea["title"], t) for t in recent_titles), default=0.0)
    novelty = round(15 * (1 - sim))
    safe = 0 if UNSAFE.search(idea["title"] + " " + idea.get("angle", "")) else 15
    detail = {"audience_fit": fit, "freshness": fresh, "evidence": ev, "showability": show, "novelty": novelty, "brand_safety": safe}
    total = sum(detail.values())
    if safe == 0:
        total = min(total, 40)          # unsafe topics can never shortlist
    return total, detail


def _recent(s: Scoped, today: dt.date, exclude_id: str | None = None) -> list[dict]:
    since = (today - dt.timedelta(days=DEDUPE_DAYS)).isoformat()
    rows = s.q("SELECT id, title, status, created_on FROM ideas WHERE {scope} AND created_on >= ? AND status NOT IN ('rejected','duplicate')", (since,))
    return [dict(r) for r in rows if r["id"] != exclude_id]


def add_idea(s: Scoped, idea: dict, *, today: dt.date, source: str, signal_age_days: int | None = None) -> dict:
    """Insert one idea, applying the 45-day dedupe and scoring. Returns the stored row."""
    recent = _recent(s, today)
    dup = next((r for r in recent if similarity(r["title"], idea["title"]) >= 0.6), None)
    iid = idea.get("id") or f"idea-{today:%Y%m%d}-{abs(hash(norm_key(idea['title']))) % 10**6:06d}"
    if s.q("SELECT 1 FROM ideas WHERE {scope} AND id = ?", (iid,)):
        return dict(s.q("SELECT * FROM ideas WHERE {scope} AND id = ?", (iid,))[0])
    sc, detail = score(idea, [r["title"] for r in recent], signal_age_days=signal_age_days)
    status = "duplicate" if dup else ("shortlisted" if sc >= SHORTLIST_AT else "new")
    if dup:
        detail["duplicate_of"] = dup["id"]
    s.conn.execute(
        "INSERT INTO ideas(id, brand_id, workspace_id, title, norm_key, angle, pillar, format, source, signal_ids, needs_evidence, score, score_detail, status, created_on) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (iid, *s.scope, idea["title"], norm_key(idea["title"]), idea.get("angle"), idea.get("pillar"), idea.get("format", "reel"), source,
         json.dumps(idea.get("signal_ids", [])), int(bool(idea.get("needs_evidence"))), sc, json.dumps(detail), status, today.isoformat()))
    return dict(s.q("SELECT * FROM ideas WHERE {scope} AND id = ?", (iid,))[0])


def seed(s: Scoped, today: dt.date) -> int:
    seeds = json.loads(SEEDS.read_text("utf-8"))
    n = 0
    for x in seeds:
        iid = f"seed-{x['seed']:02d}"
        if not s.q("SELECT 1 FROM ideas WHERE {scope} AND id = ?", (iid,)):
            add_idea(s, {**x, "id": iid}, today=today, source="seed")
            n += 1
    return n


def shortlist(s: Scoped) -> list[dict]:
    return s.ideas("shortlisted")


def week_of(day: dt.date) -> tuple[dt.date, str]:
    monday = day - dt.timedelta(days=day.weekday())
    y, w, _ = monday.isocalendar()
    return monday, f"{y}-W{w:02d}"


def plan_week(s: Scoped, day: dt.date, *, replan: bool = False, max_reels: int = 3) -> list[dict]:
    """Five posts, Monday–Friday of the week containing `day`. Idempotent unless replan=True."""
    monday, week = week_of(day)
    existing = s.q("SELECT * FROM calendar WHERE {scope} AND week = ? ORDER BY day, slot", (week,))
    if existing and not replan:
        return [dict(r) for r in existing]
    s.conn.execute("BEGIN")
    try:
        if existing:
            for r in existing:
                s.conn.execute("UPDATE ideas SET status='shortlisted' WHERE id=? AND brand_id=? AND workspace_id=? AND status='planned'", (r["idea_id"], *s.scope))
            s.conn.execute("DELETE FROM calendar WHERE brand_id=? AND workspace_id=? AND week=?", (*s.scope, week))
        pool = [i for i in s.ideas("shortlisted") if not i["needs_evidence"]] + [i for i in s.ideas("shortlisted") if i["needs_evidence"]]
        chosen, reels, pillars = [], 0, set()
        for pass_ in (0, 1):                       # first pass: one per pillar, then fill
            for i in pool:
                if len(chosen) == 5: break
                if i in chosen or (i["format"] == "reel" and reels >= max_reels): continue
                if pass_ == 0 and i["pillar"] in pillars: continue
                chosen.append(i); pillars.add(i["pillar"]); reels += i["format"] == "reel"
        out = []
        for n, i in enumerate(chosen):
            d = (monday + dt.timedelta(days=n)).isoformat()
            why = f"score {i['score']}" + ("; needs evidence check before production" if i["needs_evidence"] else "")
            s.conn.execute("INSERT INTO calendar(brand_id, workspace_id, day, slot, idea_id, format, why, week) VALUES (?,?,?,?,?,?,?,?)",
                           (*s.scope, d, 1, i["id"], i["format"], why, week))
            s.conn.execute("UPDATE ideas SET status='planned' WHERE id=? AND brand_id=? AND workspace_id=?", (i["id"], *s.scope))
            out.append({"day": d, "slot": 1, "idea_id": i["id"], "title": i["title"], "format": i["format"], "why": why, "week": week})
        s.conn.execute("COMMIT")
    except Exception:
        s.conn.execute("ROLLBACK")
        raise
    return out


def calendar(s: Scoped, week: str | None = None) -> list[dict]:
    sql = "SELECT c.*, i.title, i.score, i.status FROM calendar c JOIN ideas i ON i.id = c.idea_id WHERE c.{scope}"
    rows = s.conn.execute(sql.replace("c.{scope}", "c.brand_id = ? AND c.workspace_id = ?") + (" AND c.week = ?" if week else "") + " ORDER BY c.day, c.slot",
                          (*s.scope, *( [week] if week else []))).fetchall()
    return [dict(r) for r in rows]
