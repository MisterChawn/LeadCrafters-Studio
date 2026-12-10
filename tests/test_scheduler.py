"""Studio clock on a fake clock: due times in Europe/London, DST, idempotency, catch-up, retries, lock, pause, installers."""
import datetime as dt
import json
import os
import time

import pytest

from lcstudio import db, scheduler
from conftest import UTC, london


@pytest.fixture
def conn():
    return db.connect(":memory:")


def recorder():
    calls = []
    mk = lambda name: (lambda now: calls.append((name, now)) or f"{name} ok")
    return calls, {n: mk(n) for n in ("research", "brief", "week", "report")}


def names(calls):
    return [c[0] for c in calls]


def test_nothing_before_0630(conn, tmp_path):
    calls, run = recorder()
    assert scheduler.tick(conn, run, now=london(2026, 12, 10, 6, 29), data_dir=tmp_path) == []


def test_research_then_brief_once_each(conn, tmp_path):
    calls, run = recorder()
    scheduler.tick(conn, run, now=london(2026, 12, 10, 6, 30), data_dir=tmp_path)
    scheduler.tick(conn, run, now=london(2026, 12, 10, 6, 40), data_dir=tmp_path)
    scheduler.tick(conn, run, now=london(2026, 12, 10, 7, 0), data_dir=tmp_path)
    scheduler.tick(conn, run, now=london(2026, 12, 10, 7, 10), data_dir=tmp_path)
    assert names(calls) == ["research", "brief"]          # Thursday: no week plan, no report


def test_monday_week_plan_and_friday_report(conn, tmp_path):
    calls, run = recorder()
    for day in range(14, 21):                              # Mon 14 – Sun 20 Dec 2026, ticking every 10 minutes
        for minute in range(6 * 60, 18 * 60, 10):
            scheduler.tick(conn, run, now=london(2026, 12, day, minute // 60, minute % 60), data_dir=tmp_path)
    got = names(calls)
    assert got.count("research") == 7 and got.count("brief") == 7
    assert got.count("week") == 1 and got.count("report") == 1
    week_call = next(c for c in calls if c[0] == "week")[1].astimezone(scheduler.LONDON)
    report_call = next(c for c in calls if c[0] == "report")[1].astimezone(scheduler.LONDON)
    assert (week_call.weekday(), week_call.hour, week_call.minute) == (0, 7, 30)
    assert (report_call.weekday(), report_call.hour) == (4, 17)


def test_research_follows_london_through_dst(conn, tmp_path):
    calls, run = recorder()
    # Sun 29 Mar 2026: clocks go forward. 06:30 BST = 05:30 UTC
    assert scheduler.tick(conn, run, now=dt.datetime(2026, 3, 29, 5, 29, tzinfo=UTC), data_dir=tmp_path) == []
    scheduler.tick(conn, run, now=dt.datetime(2026, 3, 29, 5, 30, tzinfo=UTC), data_dir=tmp_path)
    assert names(calls) == ["research"]
    # Sun 25 Oct 2026: clocks go back. 06:30 GMT = 06:30 UTC
    assert scheduler.tick(conn, run, now=dt.datetime(2026, 10, 25, 6, 29, tzinfo=UTC), data_dir=tmp_path) == []
    scheduler.tick(conn, run, now=dt.datetime(2026, 10, 25, 6, 30, tzinfo=UTC), data_dir=tmp_path)
    assert names(calls) == ["research", "research"]


def test_catch_up_same_day_in_order_once(conn, tmp_path):
    calls, run = recorder()
    scheduler.tick(conn, run, now=london(2026, 12, 14, 11, 7), data_dir=tmp_path)    # laptop woke at 11:07 on a Monday
    assert names(calls) == ["research", "brief", "week"]
    scheduler.tick(conn, run, now=london(2026, 12, 14, 11, 17), data_dir=tmp_path)
    assert len(calls) == 3


def test_missed_days_are_not_backfilled(conn, tmp_path):
    calls, run = recorder()
    scheduler.tick(conn, run, now=london(2026, 12, 10, 7, 5), data_dir=tmp_path)
    scheduler.tick(conn, run, now=london(2026, 12, 13, 9, 0), data_dir=tmp_path)    # off for two days
    assert names(calls) == ["research", "brief", "research", "brief"]


def test_failures_retry_at_most_three_times(conn, tmp_path):
    attempts = []
    def boom(now):
        attempts.append(now); raise RuntimeError("feeds down")
    run = {"research": boom, "brief": lambda n: "ok", "week": lambda n: "ok", "report": lambda n: "ok"}
    for m in range(30, 90, 10):
        scheduler.tick(conn, run, now=london(2026, 12, 10, 6, m % 60) if m < 60 else london(2026, 12, 10, 7, m - 60), data_dir=tmp_path)
    assert len(attempts) == 3
    row = conn.execute("SELECT status, detail FROM job_runs WHERE idem_key='research:2026-12-10'").fetchone()
    assert row["status"] == "failed" and json.loads(row["detail"])["attempts"] == 3


def test_lock_blocks_overlap_and_stale_lock_is_replaced(conn, tmp_path):
    calls, run = recorder()
    lock = tmp_path / "runtime" / "scheduler.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text("999")
    with pytest.raises(scheduler.Locked):
        scheduler.tick(conn, run, now=london(2026, 12, 10, 7, 5), data_dir=tmp_path)
    assert calls == []
    old = time.time() - 3 * 3600
    os.utime(lock, (old, old))
    scheduler.tick(conn, run, now=london(2026, 12, 10, 7, 5), data_dir=tmp_path)
    assert names(calls) == ["research", "brief"] and not lock.exists()


def test_pause_and_resume(conn, tmp_path):
    calls, run = recorder()
    scheduler.set_paused(tmp_path, True)
    assert scheduler.tick(conn, run, now=london(2026, 12, 10, 7, 5), data_dir=tmp_path) == [{"job": "*", "status": "paused"}]
    scheduler.set_paused(tmp_path, False)
    scheduler.tick(conn, run, now=london(2026, 12, 10, 7, 5), data_dir=tmp_path)
    assert names(calls) == ["research", "brief"]


def test_naive_clock_refused(conn, tmp_path):
    with pytest.raises(ValueError):
        scheduler.tick(conn, recorder()[1], now=dt.datetime(2026, 12, 10, 7), data_dir=tmp_path)


def test_next_runs(conn):
    nxt = scheduler.next_runs(london(2026, 12, 10, 8, 0))          # Thursday morning
    assert nxt["research"].startswith("2026-12-11T06:30") and nxt["week"].startswith("2026-12-14T07:30") and nxt["report"].startswith("2026-12-11T17:00")


@pytest.mark.parametrize("system", ["Linux", "Darwin", "Windows"])
def test_install_is_dry_run_by_default(monkeypatch, tmp_path, system):
    monkeypatch.setattr(scheduler.platform, "system", lambda: system)
    monkeypatch.setattr(scheduler.Path, "home", classmethod(lambda cls: tmp_path / "home"))
    ran = []
    monkeypatch.setattr(scheduler.subprocess, "run", lambda *a, **k: ran.append(a))
    plan = scheduler.install(tmp_path / "Leadcrafters Studio", apply=False)
    assert plan["applied"] is False and plan["commands"] and ran == []
    assert not (tmp_path / "home").exists()
    blob = json.dumps(plan)
    assert "schedule" in blob and "tick" in blob


def test_install_apply_writes_and_uninstall_removes(monkeypatch, tmp_path):
    monkeypatch.setattr(scheduler.platform, "system", lambda: "Linux")
    monkeypatch.setattr(scheduler.Path, "home", classmethod(lambda cls: tmp_path / "home"))
    ran = []
    monkeypatch.setattr(scheduler.subprocess, "run", lambda c, **k: ran.append(c))
    root = tmp_path / "Leadcrafters Studio"
    plan = scheduler.install(root, apply=True)
    assert all(os.path.exists(f) for f in plan["files"]) and ["systemctl", "--user", "enable", "--now", "lcstudio.timer"] in ran
    assert (root / "Studio/Data/runtime/installed.json").exists()
    scheduler.uninstall(root, apply=True)
    assert not any(os.path.exists(f) for f in plan["files"]) and not (root / "Studio/Data/runtime/installed.json").exists()
