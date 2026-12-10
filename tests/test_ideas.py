import datetime as dt
import json

import pytest

from lcstudio import db, ideas
from conftest import REPO


@pytest.fixture
def s():
    c = db.connect(":memory:")
    db.register_brand(c, json.loads((REPO / "Studio/Assets/brand/leadcrafters.tokens.json").read_text()))
    return db.Scoped(c, "leadcrafters", "ws-leadcrafters")


D = dt.date(2026, 12, 10)


def test_thirty_seeds_once(s):
    assert ideas.seed(s, D) == 30 and ideas.seed(s, D) == 0
    assert len(s.ideas()) == 30


def test_scores_out_of_100_and_shortlist_threshold(s):
    ideas.seed(s, D)
    rows = s.ideas()
    assert all(0 <= r["score"] <= 100 for r in rows)
    assert all((r["status"] == "shortlisted") == (r["score"] >= 75) for r in rows if r["status"] != "duplicate")
    assert 0 < len(ideas.shortlist(s)) < 30


def test_dedupe_within_45_days_then_allowed(s):
    a = ideas.add_idea(s, {"title": "Missed call to booked job", "fit": 24, "show": 14}, today=D, source="sam")
    b = ideas.add_idea(s, {"title": "Missed calls to booked jobs!", "fit": 24, "show": 14}, today=D + dt.timedelta(days=44), source="sam")
    c = ideas.add_idea(s, {"title": "Booked job from a missed call", "fit": 24, "show": 14}, today=D + dt.timedelta(days=46), source="sam")
    assert a["status"] != "duplicate" and b["status"] == "duplicate" and json.loads(b["score_detail"])["duplicate_of"] == a["id"]
    assert c["status"] != "duplicate"


def test_unsafe_topics_never_shortlist(s):
    r = ideas.add_idea(s, {"title": "Our exact bid strategy and lookalike targeting", "fit": 25, "show": 15}, today=D, source="sam")
    assert r["score"] <= 40 and r["status"] == "new"


def test_needs_evidence_scores_lower(s):
    a = ideas.add_idea(s, {"title": "Quiet winter diary tips", "fit": 22, "show": 12}, today=D, source="sam")
    b = ideas.add_idea(s, {"title": "Survey says homeowners book faster", "fit": 22, "show": 12, "needs_evidence": True}, today=D, source="sam")
    assert a["score"] - b["score"] == 15


def test_week_plan_five_weekdays_idempotent(s):
    ideas.seed(s, D)
    plan = ideas.plan_week(s, dt.date(2026, 12, 16))
    assert [p["day"] for p in plan] == ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"]
    assert sum(p["format"] == "reel" for p in plan) <= 3 and len({p["idea_id"] for p in plan}) == 5
    again = ideas.plan_week(s, dt.date(2026, 12, 14))
    assert [a["idea_id"] for a in again] == [p["idea_id"] for p in plan]
    nxt = ideas.plan_week(s, dt.date(2026, 12, 21))
    assert not {p["idea_id"] for p in plan} & {p["idea_id"] for p in nxt}   # planned ideas are not reused


def test_replan_releases_ideas(s):
    ideas.seed(s, D)
    first = ideas.plan_week(s, dt.date(2026, 12, 14))
    second = ideas.plan_week(s, dt.date(2026, 12, 14), replan=True)
    assert len(second) == 5 and len(ideas.calendar(s, "2026-W51")) == 5
