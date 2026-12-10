"""Written outputs: 07:00 daily brief, Monday week plan note, Friday 17:00 report. Markdown, UK English, no internal tactics."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from . import ideas, metrics
from .db import Scoped
from .export import latest_folders
from .paths import Paths


def _d(d: dt.date, fmt: str) -> str:
    """strftime with a day number without leading zero, portable to Windows."""
    return d.strftime(fmt.replace("{day}", str(d.day)))


def daily_brief(p: Paths, s: Scoped, day: dt.date) -> Path:
    dig_f = p.research / day.isoformat() / "digest.json"
    dig = json.loads(dig_f.read_text("utf-8")) if dig_f.exists() else None
    top = ideas.shortlist(s)[:5]
    today = [c for c in ideas.calendar(s) if c["day"] == day.isoformat()]
    review = sorted((d for d in p.review.glob("*/v[0-9]*") if d.is_dir()), key=lambda d: d.stat().st_mtime, reverse=True)[:5]
    L = ["# Daily brief — " + _d(day, "%A {day} %B %Y"), ""]
    L += ["## Today's post"] + ([f"- {c['title']} ({c['format']}) — status: {c['status']}" for c in today] or ["- Nothing planned for today."]) + [""]
    L += ["## Waiting for your review"] + ([f"- {d.parent.name} {d.name} → `{d.relative_to(p.root)}`" for d in review] or ["- Nothing waiting."]) + [""]
    L += ["## Research this morning"]
    if not dig:
        L += ["- No research ran today (scheduler paused, offline, or not installed). Run `lcs scout`."]
    else:
        L += [f"- {dig['items_fetched']} items read, {len(dig['signals'])} relevant (UK {dig['by_region']['uk']}, global {dig['by_region']['global']})."]
        L += [f"- [{x['region'].upper()}] {x['title']} — {', '.join(x['themes'])} ({x['source']})" for x in dig["signals"][:8]]
        if dig["errors"]:
            L += [f"- Could not read: {', '.join(e['source'] for e in dig['errors'])}"]
    L += ["", "## Top shortlisted ideas"] + [f"- {i['score']} · {i['title']} ({i['format']})" for i in top] + [""]
    L += ["_Sources are summarised, not trusted. Nothing is posted automatically._", ""]
    out = p.reports / "daily" / f"{day.isoformat()} brief.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), "utf-8")
    return out


def week_note(p: Paths, s: Scoped, day: dt.date) -> Path:
    plan = ideas.plan_week(s, day)
    monday, week = ideas.week_of(day)
    L = [f"# Week plan — {week} (from Monday " + _d(monday, "{day} %B") + ")", "", "| Day | Post | Format | Why |", "|---|---|---|---|"]
    L += [f"| {_d(dt.date.fromisoformat(c['day']), '%a {day} %b')} | {c.get('title') or c['idea_id']} | {c['format']} | {c['why']} |" for c in plan]
    L += ["", "Every item goes through confidentiality and independent review before it reaches For Review. Nothing posts automatically.", ""]
    out = p.reports / "weekly" / f"{week} plan.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), "utf-8")
    return out


def friday_report(p: Paths, s: Scoped, day: dt.date) -> Path:
    monday, week = ideas.week_of(day)
    sc = metrics.scorecard(s, monday)
    approved = [f for f in latest_folders(p, 50) if monday.isoformat() <= f.parent.name <= day.isoformat()]
    L = [f"# Friday report — {week}", "", "## Approved and saved for upload this week"]
    L += [f"- {f.parent.name} / {f.name}" for f in approved] or ["- None."]
    L += ["", "## Scorecard (from imported CSVs)"]
    if not sc["posts"]:
        L += ["- No metrics imported for this week. Fill in `Studio/Data/templates/metrics-template.csv` and run `lcs metrics-import <file>`."]
    else:
        L += ["| Post | Platform | Views | Saves | Shares | Enquiries | Score |", "|---|---|---|---|---|---|---|"]
        L += [f"| {r['post_id']} | {r['platform']} | {r['views'] or 0} | {r['saves'] or 0} | {r['shares'] or 0} | {r['enquiries'] if r['enquiries'] is not None else '–'} | {r['score']} |" for r in sc["posts"]]
        L += ["", f"Average score: {sc['average_score']}"]
    L += ["", "## Lessons"] + [f"- {x}" for x in sc["lessons"]] + [""]
    out = p.reports / "weekly" / f"{week} report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), "utf-8")
    return out
