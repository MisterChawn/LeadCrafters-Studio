"""Metrics: CSV import (exported by hand from each platform; no live account access) and the weekly scorecard."""
from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

from .db import Scoped

COLUMNS = ["post_id", "posted_on", "platform", "views", "reach", "likes", "comments", "shares", "saves", "follows", "link_clicks", "enquiries", "idea_id"]
INTS = ["views", "reach", "likes", "comments", "shares", "saves", "follows", "link_clicks", "enquiries"]
PLATFORMS = {"instagram", "facebook", "tiktok", "youtube", "linkedin"}


def template(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(COLUMNS)
        w.writerow(["post-2026-12-11-01", "2026-12-11", "instagram", 1840, 1500, 96, 7, 9, 31, 4, 12, "", "seed-01"])
    return path


def import_csv(s: Scoped, path: Path, *, now: dt.datetime | None = None) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    ok, errors = 0, []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rd = csv.DictReader(fh)
        missing = [c for c in COLUMNS[:3] if c not in (rd.fieldnames or [])]
        if missing:
            raise ValueError(f"CSV is missing required columns: {', '.join(missing)} (see Studio/Data/templates/metrics-template.csv)")
        rows = []
        for n, r in enumerate(rd, start=2):
            try:
                pid = (r.get("post_id") or "").strip()
                if not pid:
                    raise ValueError("post_id is empty")
                day = dt.date.fromisoformat((r.get("posted_on") or "").strip())
                plat = (r.get("platform") or "").strip().lower()
                if plat not in PLATFORMS:
                    raise ValueError(f"platform {plat!r} not one of {sorted(PLATFORMS)}")
                vals = {}
                for k in INTS:
                    v = (r.get(k) or "").strip().replace(",", "")
                    if v == "":
                        vals[k] = None
                    elif not v.isdigit():
                        raise ValueError(f"{k} must be a whole number ≥ 0, got {v!r}")
                    else:
                        vals[k] = int(v)
                rows.append((pid, day.isoformat(), plat, vals, (r.get("idea_id") or "").strip() or None))
            except ValueError as e:
                errors.append(f"line {n}: {e}")
    if errors:
        return {"imported": 0, "errors": errors}       # all-or-nothing: a half-imported file is worse than none
    s.conn.execute("BEGIN")
    for pid, day, plat, vals, idea in rows:
        s.conn.execute(
            "INSERT INTO metrics(brand_id, workspace_id, post_id, posted_on, platform, " + ", ".join(INTS) + ", idea_id, imported_at, source_file) "
            "VALUES (?,?,?,?,?," + ",".join("?" * len(INTS)) + ",?,?,?) ON CONFLICT(brand_id, workspace_id, post_id, platform) DO UPDATE SET "
            + ", ".join(f"{k}=excluded.{k}" for k in INTS) + ", posted_on=excluded.posted_on, idea_id=excluded.idea_id, imported_at=excluded.imported_at, source_file=excluded.source_file",
            (*s.scope, pid, day, plat, *[vals[k] for k in INTS], idea, now.isoformat(timespec="seconds"), path.name))
        ok += 1
    s.conn.execute("COMMIT")
    return {"imported": ok, "errors": []}


def post_score(r: dict) -> int:
    """0–100 engagement score. Weights favour saves/shares/enquiries over views (a published, plain formula)."""
    views = max(r.get("views") or 0, 1)
    rate = ((r.get("saves") or 0) * 3 + (r.get("shares") or 0) * 3 + (r.get("comments") or 0) * 2 + (r.get("likes") or 0)) / views
    enq = min((r.get("enquiries") or 0) * 10, 30)
    return int(min(100, round(rate * 700 + enq)))


def scorecard(s: Scoped, week_start: dt.date) -> dict:
    end = week_start + dt.timedelta(days=7)
    rows = [dict(r) for r in s.q("SELECT * FROM metrics WHERE {scope} AND posted_on >= ? AND posted_on < ? ORDER BY posted_on", (week_start.isoformat(), end.isoformat()))]
    for r in rows:
        r["score"] = post_score(r)
    tot = lambda k: sum(r.get(k) or 0 for r in rows)
    lessons = []
    if len(rows) < 3:
        lessons.append("Fewer than 3 posts with metrics: treat any pattern as an early signal, not a conclusion.")
    elif rows:
        best = max(rows, key=lambda r: r["score"])
        lessons.append(f"Strongest post: {best['post_id']} ({best['platform']}, score {best['score']}).")
    return {"week_start": week_start.isoformat(), "posts": rows, "totals": {k: tot(k) for k in INTS},
            "average_score": round(sum(r["score"] for r in rows) / len(rows), 1) if rows else None, "lessons": lessons}
