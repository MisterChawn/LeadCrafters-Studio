"""Contracts and brand isolation (mock second brand)."""
import datetime as dt
import json

import pytest

from lcstudio import contracts, db, ideas, metrics, scout
from conftest import REPO

LC = json.loads((REPO / "Studio/Assets/brand/leadcrafters.tokens.json").read_text())
ACME = json.loads((REPO / "tests/fixtures/mock-brand.tokens.json").read_text())


def base(name, brand=LC, **kw):
    return {"schema": f"{name}/v1", "brandId": brand["brandId"], "workspaceId": brand["workspaceId"], **kw}


GOOD = [
    LC, ACME,
    base("ContentBrief", id="b1", title="Who replies while you work?", format="reel", label="Concept demo", claims=[{"text": "x", "status": "concept"}]),
    base("EvidenceRecord", id="e1", claim="c", fetchedAt="2026-12-10T06:30:00Z", confidential=False),
    base("Asset", id="a1", kind="font", path="Studio/Assets/fonts/Inter-Variable.ttf", licence="OFL-1.1"),
    base("RenderJob", jobId="j1", project="p", composition="C", frames=780, status="done", width=1080, height=1920, fps=30),
    base("ExportManifest", jobId="j1", title="T", version="v01", files={"01 - Reel.mp4": {"sha256": "x", "bytes": 1}}, qa_pass=True),
]


@pytest.mark.parametrize("obj", GOOD, ids=lambda o: o["schema"])
def test_valid_contracts(obj):
    contracts.validate(obj)


@pytest.mark.parametrize("mutate,match", [
    (lambda o: o.pop("brandId"), "brandId"),
    (lambda o: o.update(workspaceId="leadcrafters"), "workspaceId"),
    (lambda o: o.update(schema="ContentBrief/v2"), "unknown contract"),
    (lambda o: o.update(label="Real results"), "label"),
])
def test_invalid_contracts(mutate, match):
    o = dict(GOOD[2]); mutate(o)
    with pytest.raises(contracts.ContractError, match=match):
        contracts.validate(o)


def test_render_job_must_be_vertical_1080x1920_30fps():
    with pytest.raises(contracts.ContractError):
        contracts.validate(base("RenderJob", jobId="j", project="p", composition="C", frames=1, status="done", width=1920, height=1080))


def test_cannot_mix_brands_in_one_job():
    with pytest.raises(contracts.ContractError):
        contracts.assert_same_scope(base("ContentBrief", id="1", title="abc", format="reel", label="none"),
                                    base("Asset", brand=ACME, id="a", kind="font", path="p", licence="OFL"))


@pytest.fixture
def two_brands(tmp_path):
    c = db.connect(tmp_path / "s.sqlite3")
    db.register_brand(c, LC); db.register_brand(c, ACME)
    return c, db.Scoped(c, "leadcrafters", "ws-leadcrafters"), db.Scoped(c, "acme-demo", "ws-acme-demo")


def test_second_brand_cannot_see_leadcrafters(two_brands, tmp_path):
    c, lc, acme = two_brands
    D = dt.date(2026, 12, 10)
    ideas.seed(lc, D)
    ideas.plan_week(lc, D)
    scout.run(lc, scout.FixtureProvider(REPO / "tests/fixtures/research"), D, tmp_path / "r", now=dt.datetime(2026, 12, 10, 6, 30, tzinfo=dt.timezone.utc))
    csv = tmp_path / "m.csv"; metrics.template(csv); metrics.import_csv(lc, csv)
    assert acme.ideas() == [] and ideas.calendar(acme) == []
    assert acme.q("SELECT * FROM signals WHERE {scope}") == [] and acme.q("SELECT * FROM metrics WHERE {scope}") == []
    assert metrics.scorecard(acme, dt.date(2026, 12, 7))["posts"] == []
    # same idea title in the other brand is not a "duplicate" of LeadCrafters' idea
    r = ideas.add_idea(acme, {"title": "Who replies while you work?", "fit": 20, "show": 10}, today=D, source="seed")
    assert r["status"] != "duplicate"
    assert {i["brand_id"] for i in lc.ideas()} == {"leadcrafters"}


def test_wrong_workspace_is_refused(two_brands):
    c, *_ = two_brands
    with pytest.raises(PermissionError):
        db.Scoped(c, "leadcrafters", "ws-acme-demo")
    with pytest.raises(KeyError):
        db.Scoped(c, "nobody", "ws-x")


def test_unscoped_query_is_refused(two_brands):
    _, lc, _ = two_brands
    with pytest.raises(ValueError):
        lc.q("SELECT * FROM ideas")


def test_migrations_are_idempotent(tmp_path):
    c = db.connect(tmp_path / "x.sqlite3")
    assert db.migrate(c) == []
    assert [r[0] for r in c.execute("SELECT version FROM schema_migrations")] == [1]
