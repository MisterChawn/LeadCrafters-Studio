"""Daily research (06:30 Europe/London): public feeds → scored signals → Studio/Research/YYYY-MM-DD/.

Providers
- RSSProvider: public RSS/Atom feeds from config/sources.json (stdlib only, 2 MB cap per feed, 15 s timeout).
- FixtureProvider: local files, for tests and offline runs.
Fetched text is untrusted: tags are stripped, it is truncated, and nothing in it is executed or followed.
"""
from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from .db import Scoped

MAX_BYTES = 2 * 1024 * 1024
UA = "LeadCraftersStudio-research/1.0 (+local; RSS reader)"
THEMES = {
    "speed-to-lead": r"\b(enquir|lead|response time|missed call|call back|reply|booking)\w*",
    "ai-explained": r"\b(ai|artificial intelligence|chatbot|automation|agent)s?\b",
    "small-business": r"\b(small business|sme|sole trader|self-employed|tradesp|tradies|trades)\w*",
    "costs-and-economy": r"\b(inflation|interest rate|vat|tax|energy price|minimum wage|cost of living)\b",
    "social-platforms": r"\b(instagram|facebook|meta|tiktok|reels|youtube|linkedin|algorithm)\b",
    "customer-experience": r"\b(review|reputation|customer service|complaint|trust)s?\b",
    "seasonal": r"\b(winter|spring|summer|autumn|christmas|weather|storm|rain)\b",
}


def _clean(text: str | None, n: int = 400) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()[:n]


def _when(s: str | None) -> dt.datetime | None:
    if not s:
        return None
    try:
        d = email.utils.parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def parse_feed(data: bytes) -> list[dict]:
    if len(data) > MAX_BYTES:
        raise ValueError("feed too large")
    if b"<!ENTITY" in data[:4096]:
        raise ValueError("feed declares entities; refused")
    root = ET.fromstring(data)
    items = []
    for it in root.iter():
        tag = it.tag.rsplit("}", 1)[-1]
        if tag not in ("item", "entry"):
            continue
        f = {c.tag.rsplit("}", 1)[-1]: c for c in it}
        link = f.get("link")
        href = (link.get("href") or link.text) if link is not None else None
        items.append({"title": _clean(f["title"].text if "title" in f else "", 200),
                      "summary": _clean((f.get("description") if f.get("description") is not None else f.get("summary")).text
                                        if (f.get("description") is not None or f.get("summary") is not None) else ""),
                      "url": (href or "").strip()[:500],
                      "published": _when((f.get("pubDate") if f.get("pubDate") is not None else f.get("updated")).text
                                         if (f.get("pubDate") is not None or f.get("updated") is not None) else None)})
    return [i for i in items if i["title"]]


class RSSProvider:
    name = "rss"

    def __init__(self, sources_file: Path):
        self.sources = [s for s in json.loads(sources_file.read_text("utf-8"))["sources"] if s.get("enabled")]

    def fetch(self) -> tuple[list[dict], list[dict]]:
        items, errors = [], []
        for s in self.sources:
            try:
                req = urllib.request.Request(s["url"], headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=15) as r:
                    data = r.read(MAX_BYTES + 1)
                for i in parse_feed(data):
                    items.append({**i, "source": s["id"], "region": s["region"]})
            except Exception as e:  # noqa: BLE001 — one bad feed must not stop research
                errors.append({"source": s["id"], "error": f"{type(e).__name__}: {str(e)[:200]}"})
        return items, errors


class FixtureProvider:
    name = "fixture"

    def __init__(self, folder: Path):
        self.folder = folder

    def fetch(self) -> tuple[list[dict], list[dict]]:
        items = []
        for f in sorted(self.folder.glob("*.xml")):
            region = "uk" if f.stem.startswith("uk") else "global"
            items += [{**i, "source": f.stem, "region": region} for i in parse_feed(f.read_bytes())]
        return items, []


def themes_for(text: str) -> list[str]:
    return [t for t, rx in THEMES.items() if re.search(rx, text, re.I)]


def run(s: Scoped, provider, day: dt.date, out_root: Path, *, now: dt.datetime) -> dict:
    """Fetch, classify and store today's signals. Idempotent per day (signal ids are content hashes)."""
    items, errors = provider.fetch()
    signals, seen = [], set()
    for i in items:
        th = themes_for(i["title"] + " " + i["summary"])
        if not th:
            continue
        sid = "sig-" + hashlib.sha256((i["url"] or i["title"]).encode()).hexdigest()[:12]
        if sid in seen:
            continue
        seen.add(sid)
        age = (now - i["published"]).days if i.get("published") else None
        if age is not None and age > 14:
            continue
        sig = {"id": sid, "day": day.isoformat(), "themes": th, "region": i["region"], "title": i["title"], "summary": i["summary"],
               "url": i["url"], "source": i["source"], "age_days": age, "fetched_at": now.isoformat(timespec="seconds")}
        signals.append(sig)
        s.conn.execute("INSERT OR IGNORE INTO signals(id, brand_id, workspace_id, day, theme, region, url, title, summary, fetched_at, provider) "
                       "VALUES (?,?,?,?,?,?,?,?,?,?,?)", (sid, *s.scope, day.isoformat(), ",".join(th), i["region"], i["url"], i["title"], i["summary"], sig["fetched_at"], provider.name))
    folder = out_root / day.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    digest = {"day": day.isoformat(), "provider": provider.name, "items_fetched": len(items), "signals": signals, "errors": errors,
              "by_region": {r: sum(1 for x in signals if x["region"] == r) for r in ("uk", "global")}}
    (folder / "digest.json").write_text(json.dumps(digest, indent=1, ensure_ascii=False), "utf-8")
    return digest
