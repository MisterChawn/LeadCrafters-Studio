"""Approve & save for upload: London dates, numbering, idempotency, interruption, refusal."""
import datetime as dt
import json
import threading

import pytest

from lcstudio import export
from conftest import UTC, london


def files_in(p):
    return sorted(x.name for x in p.iterdir())


def test_saves_exactly_three_files_under_london_date(paths, make_review):
    r = export.approve_and_save(paths, make_review(), "Test Post", now=london(2026, 12, 10, 9))
    assert r["created"] and r["date"] == "2026-12-10"
    final = paths.latest / "2026-12-10" / "01 - Test Post"
    assert r["path"] == str(final)
    assert files_in(final) == ["01 - Reel.mp4", "02 - Caption.txt", "03 - Cover.jpg"]


def test_midnight_rollover_uses_london_not_utc(paths, make_review):
    # 23:59:59 GMT on 31 Dec → still 31 Dec
    a = export.approve_and_save(paths, make_review("Late", color="black"), "Late", now=london(2026, 12, 31, 23, 59, 59))
    # one second later → 1 Jan, numbering restarts at 01
    b = export.approve_and_save(paths, make_review("Early", color="white"), "Early", now=london(2027, 1, 1, 0, 0, 0))
    assert a["date"] == "2026-12-31" and b["date"] == "2027-01-01"
    assert b["path"].endswith("2027-01-01/01 - Early")


def test_bst_evening_in_utc_is_next_london_day(paths, make_review):
    # 23:30 UTC on 30 June is 00:30 BST on 1 July
    r = export.approve_and_save(paths, make_review(), "Summer", now=dt.datetime(2026, 6, 30, 23, 30, tzinfo=UTC))
    assert r["date"] == "2026-07-01"


def test_naive_time_is_refused(paths, make_review):
    with pytest.raises(ValueError):
        export.approve_and_save(paths, make_review(), "X", now=dt.datetime(2026, 1, 1, 12))


def test_same_day_posts_are_numbered(paths, make_review):
    a = export.approve_and_save(paths, make_review("One", color="black"), "One", now=london(2026, 12, 10, 9))
    b = export.approve_and_save(paths, make_review("Two", color="white"), "Two", now=london(2026, 12, 10, 15))
    assert a["path"].endswith("01 - One") and b["path"].endswith("02 - Two")


def test_duplicate_approval_returns_same_folder(paths, make_review):
    d = make_review()
    a = export.approve_and_save(paths, d, "Test Post", now=london(2026, 12, 10, 9))
    b = export.approve_and_save(paths, d, "Test Post", now=london(2026, 12, 11, 9))   # even on a later day
    assert b == {**a, "created": False}
    assert len(list(paths.latest.rglob("01 - Reel.mp4"))) == 1


def test_new_edit_gets_new_folder(paths, make_review):
    d = make_review()
    a = export.approve_and_save(paths, d, "Test Post", now=london(2026, 12, 10, 9))
    (d / "02 - Caption.txt").write_text("An edited caption.\n", "utf-8")
    b = export.approve_and_save(paths, d, "Test Post", now=london(2026, 12, 10, 10))
    assert b["created"] and b["path"] != a["path"] and b["path"].endswith("02 - Test Post")


def test_interrupted_write_leaves_nothing_visible_then_recovers(paths, make_review):
    d = make_review()
    with pytest.raises(export.ExportError):
        export.approve_and_save(paths, d, "Test Post", now=london(2026, 12, 10, 9), _fail_after_stage=True)
    day = paths.latest / "2026-12-10"
    assert not day.exists() or not any(day.iterdir())
    assert any(paths.staging.iterdir())                      # the half-done copy sits in staging only
    r = export.approve_and_save(paths, d, "Test Post", now=london(2026, 12, 10, 9, 5))
    assert r["created"] and r["path"].endswith("01 - Test Post")
    assert not any(paths.staging.iterdir())
    ledger = json.loads((paths.data / "approvals.json").read_text("utf-8"))
    assert [v["state"] for v in ledger["approvals"].values()] == ["done"]


@pytest.mark.parametrize("bad", ["Internal: check with Sam first\nGreat post", "Nice post\n<!-- draft -->", "Great work\nprompt: write a reel", "﻿BOM caption", "   \n"])
def test_captions_with_internal_notes_are_refused(paths, make_review, bad):
    with pytest.raises(export.ExportError):
        export.approve_and_save(paths, make_review(caption=bad), "Bad", now=london(2026, 12, 10, 9))
    assert not paths.latest.exists() or not any(paths.latest.rglob("*.mp4"))


def test_wrong_cover_size_is_refused(paths, make_review, media_dir):
    import subprocess
    from lcstudio.paths import tool
    d = make_review()
    subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=1080x1080", "-frames:v", "1", str(d / "03 - Cover.jpg")], check=True)
    with pytest.raises(export.ExportError, match="cover"):
        export.approve_and_save(paths, d, "Square", now=london(2026, 12, 10, 9))


def test_concurrent_duplicate_approvals_make_one_folder(paths, make_review):
    d = make_review()
    out = []
    ts = [threading.Thread(target=lambda: out.append(export.approve_and_save(paths, d, "Test Post", now=london(2026, 12, 10, 9)))) for _ in range(4)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert len({r["path"] for r in out}) == 1 and sum(r["created"] for r in out) == 1


def test_latest_folders_newest_first(paths, make_review):
    export.approve_and_save(paths, make_review("A", color="black"), "A", now=london(2026, 12, 9, 9))
    export.approve_and_save(paths, make_review("B", color="white"), "B", now=london(2026, 12, 10, 9))
    export.approve_and_save(paths, make_review("C", color="gray"), "C", now=london(2026, 12, 10, 10))
    assert [f"{p.parent.name}/{p.name}" for p in export.latest_folders(paths)] == ["2026-12-10/02 - C", "2026-12-10/01 - B", "2026-12-09/01 - A"]


def test_title_with_unsafe_characters_is_cleaned(paths, make_review):
    r = export.approve_and_save(paths, make_review(), 'Who: "replies"? / now.', now=london(2026, 12, 10, 9))
    assert r["path"].endswith("01 - Who replies  now")


def test_ad_account_internals_in_caption_are_refused(paths, make_review):
    with pytest.raises(export.ExportError):
        export.approve_and_save(paths, make_review(caption="We got a £4 CPL with lookalike audiences"), "Leak", now=london(2026, 12, 10, 9))
