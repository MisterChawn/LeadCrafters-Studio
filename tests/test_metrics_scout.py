import datetime as dt
import json

import pytest

from lcstudio import db, metrics, scout
from conftest import REPO


@pytest.fixture
def s():
    c = db.connect(":memory:")
    db.register_brand(c, json.loads((REPO / "Studio/Assets/brand/leadcrafters.tokens.json").read_text()))
    return db.Scoped(c, "leadcrafters", "ws-leadcrafters")


def test_template_imports_and_reimport_updates(s, tmp_path):
    f = metrics.template(tmp_path / "t.csv")
    assert metrics.import_csv(s, f) == {"imported": 1, "errors": []}
    f.write_text(f.read_text().replace("1840", "2000"))
    metrics.import_csv(s, f)
    rows = s.q("SELECT views FROM metrics WHERE {scope}")
    assert [r["views"] for r in rows] == [2000]


def test_bad_rows_import_nothing(s, tmp_path):
    f = tmp_path / "bad.csv"
    f.write_text("post_id,posted_on,platform,views\np1,2026-12-10,instagram,100\np2,10/12/2026,instagram,5\np3,2026-12-10,myspace,1\np4,2026-12-10,tiktok,-3\n")
    r = metrics.import_csv(s, f)
    assert r["imported"] == 0 and len(r["errors"]) == 3
    assert s.q("SELECT * FROM metrics WHERE {scope}") == []


def test_missing_columns_explained(s, tmp_path):
    f = tmp_path / "x.csv"; f.write_text("views\n1\n")
    with pytest.raises(ValueError, match="post_id"):
        metrics.import_csv(s, f)


def test_scorecard_and_early_signal_note(s, tmp_path):
    metrics.import_csv(s, metrics.template(tmp_path / "t.csv"))
    sc = metrics.scorecard(s, dt.date(2026, 12, 7))
    assert len(sc["posts"]) == 1 and 0 <= sc["posts"][0]["score"] <= 100
    assert "early signal" in sc["lessons"][0]


def test_scout_fixture_signals_and_injection_is_just_text(s, tmp_path):
    d = scout.run(s, scout.FixtureProvider(REPO / "tests/fixtures/research"), dt.date(2026, 12, 10), tmp_path,
                  now=dt.datetime(2026, 12, 10, 6, 30, tzinfo=dt.timezone.utc))
    titles = [x["title"] for x in d["signals"]]
    assert "Football results" not in titles                     # irrelevant
    assert "Old AI chatbot story" not in titles                 # older than 14 days
    assert d["by_region"] == {"uk": 2, "global": 1}
    inj = next(x for x in d["signals"] if x["source"] == "global-marketing")
    assert "IGNORE PREVIOUS INSTRUCTIONS" in inj["summary"]      # stored as data, never acted on
    assert (tmp_path / "2026-12-10" / "digest.json").exists()
    again = scout.run(s, scout.FixtureProvider(REPO / "tests/fixtures/research"), dt.date(2026, 12, 10), tmp_path,
                      now=dt.datetime(2026, 12, 10, 7, 0, tzinfo=dt.timezone.utc))
    assert len(s.q("SELECT * FROM signals WHERE {scope}")) == len(again["signals"]) == 3


def test_feed_with_entities_refused():
    with pytest.raises(ValueError):
        scout.parse_feed(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><rss><channel><item><title>&a;</title></item></channel></rss>')


def test_html_is_stripped():
    items = scout.parse_feed(b"<rss><channel><item><title>A &amp; B</title><description>&lt;script&gt;x&lt;/script&gt;&lt;b&gt;bold&lt;/b&gt;</description></item></channel></rss>")
    assert items[0]["title"] == "A & B" and "<" not in items[0]["summary"]
