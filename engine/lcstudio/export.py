"""Approve & save for upload.

One action: Sam approves a reviewed version; the three final files are verified, staged on the same volume,
fsynced, verified again and moved into place with one atomic rename:

    Latest Content/<YYYY-MM-DD Europe/London>/<NN> - <Title>/01 - Reel.mp4 · 02 - Caption.txt · 03 - Cover.jpg

Guarantees (tested in tests/test_export.py):
- the date is the real Europe/London calendar date at approval time (midnight and BST/GMT safe);
- every approved post gets its own numbered folder, earlier days are never touched;
- approving the same content again returns the same path (the approval key is a hash of the three files);
- a new edit (any byte different) gets a fresh numbered folder;
- an interrupted write leaves nothing in Latest Content (only a staging dir, cleaned on the next run);
- only the three final files are ever written; captions with internal notes are refused.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from . import media
from .paths import Paths

LONDON = ZoneInfo("Europe/London")
FINAL_NAMES = ("01 - Reel.mp4", "02 - Caption.txt", "03 - Cover.jpg")
INTERNAL_MARKERS = re.compile(
    r"(?im)^\s*(internal|note to|qa[:\s]|todo|fixme|draft only|do not post|\[internal)"       # note lines
    r"|<!--|\bprompt\s*:|\b(job[- ]?id|jobId|workspace[- ]?id|confidential)\b"                   # markup, prompts, ids
    r"|\b(cpl|cpa|cost per lead|lookalike|audience exclusions?|bid caps?|lead routing)\b")          # ad-account internals
SAFE_TITLE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class ExportError(Exception):
    pass


@dataclass
class Package:
    reel: Path
    caption: Path
    cover: Path

    @classmethod
    def from_dir(cls, d: Path) -> "Package":
        p = cls(d / FINAL_NAMES[0], d / FINAL_NAMES[1], d / FINAL_NAMES[2])
        missing = [x.name for x in (p.reel, p.caption, p.cover) if not x.exists()]
        if missing:
            raise ExportError(f"review folder {d} is missing: {', '.join(missing)}")
        return p

    def files(self) -> list[Path]:
        return [self.reel, self.caption, self.cover]


def london_date(now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None:
        raise ValueError("approval time must be timezone-aware")
    return now.astimezone(LONDON).strftime("%Y-%m-%d")


def check_caption(path: Path) -> str:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ExportError(f"caption is not valid UTF-8: {e}") from e
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ExportError("caption has a byte-order mark; save as plain UTF-8")
    if not text.strip():
        raise ExportError("caption is empty")
    m = INTERNAL_MARKERS.search(text)
    if m:
        raise ExportError(f"caption contains internal material ({m.group(0).strip()!r}); remove it before release")
    return text


def verify_package(p: Package, *, expect_frames: int | None = None, probe_video: bool = True) -> dict:
    """Integrity checks for an upload package. Raises ExportError with the first failure."""
    report: dict = {}
    check_caption(p.caption)
    w, h = media.jpeg_size(p.cover)
    if (w, h) != (1080, 1920):
        raise ExportError(f"cover is {w}×{h}, expected 1080×1920")
    report["cover"] = [w, h]
    if probe_video:
        v = media.video_summary(p.reel)
        problems = []
        if v["codec"] != "h264": problems.append(f"codec {v['codec']} (want h264)")
        if (v["width"], v["height"]) != (1080, 1920): problems.append(f"size {v['width']}×{v['height']}")
        if v["pix_fmt"] != "yuv420p": problems.append(f"pix_fmt {v['pix_fmt']}")
        if abs(v["fps"] - 30) > 1e-6: problems.append(f"fps {v['fps']}")
        if expect_frames is not None and v["frames"] != expect_frames: problems.append(f"{v['frames']} frames (want {expect_frames})")
        if not media.mp4_faststart(p.reel): problems.append("not fast-start (moov after mdat)")
        ok, err = media.decodes(p.reel)
        if not ok: problems.append(f"decode error: {err}")
        if problems:
            raise ExportError("reel failed checks: " + "; ".join(problems))
        report["reel"] = v
    return report


def approval_key(p: Package) -> tuple[str, dict]:
    hashes = {f.name: media.sha256(f) for f in p.files()}
    key = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    return key, hashes


@contextlib.contextmanager
def _lock(lockfile: Path, timeout: float = 30.0):
    lockfile.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    while True:
        try:
            fd = os.open(lockfile, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()}".encode())
            os.close(fd)
            break
        except FileExistsError:
            # a lock older than 10 minutes is from a crashed process
            with contextlib.suppress(FileNotFoundError):
                if time.time() - lockfile.stat().st_mtime > 600:
                    lockfile.unlink()
                    continue
            if time.monotonic() - t0 > timeout:
                raise ExportError("another approval is in progress; try again in a moment")
            time.sleep(0.05)
    try:
        yield
    finally:
        with contextlib.suppress(FileNotFoundError):
            lockfile.unlink()


def _write_json_atomic(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + f".{uuid.uuid4().hex}.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.flush(); os.fsync(fh.fileno())
    os.replace(tmp, path)


def _fsync_dir(d: Path) -> None:
    if os.name == "nt":
        return
    with contextlib.suppress(OSError):
        fd = os.open(d, os.O_RDONLY)
        try: os.fsync(fd)
        finally: os.close(fd)


def _next_number(day_dir: Path) -> int:
    nums = [int(m.group(1)) for c in day_dir.iterdir() if c.is_dir() and (m := re.match(r"^(\d{2,3}) - ", c.name))] if day_dir.exists() else []
    return max(nums, default=0) + 1


def clean_staging(paths: Paths) -> list[str]:
    """Remove leftovers of interrupted approvals (never visible in Latest Content)."""
    removed = []
    if paths.staging.exists():
        for d in paths.staging.iterdir():
            shutil.rmtree(d, ignore_errors=True); removed.append(d.name)
    return removed


def approve_and_save(paths: Paths, review_dir: Path, title: str, *, now: dt.datetime | None = None,
                     approved_by: str = "Sam", expect_frames: int | None = None, probe_video: bool = True,
                     _fail_after_stage: bool = False) -> dict:
    """The single 'Approve & save for upload' action. Returns {path, created, date, key}."""
    paths.ensure()
    title = SAFE_TITLE.sub("", title).strip().rstrip(".")
    if not title:
        raise ExportError("title is empty after removing characters not allowed in folder names")
    pkg = Package.from_dir(review_dir)
    verify_package(pkg, expect_frames=expect_frames, probe_video=probe_video)
    key, hashes = approval_key(pkg)
    ledger_path = paths.data / "approvals.json"
    with _lock(paths.data / "approvals.lock"):
        clean_staging(paths)
        ledger = json.loads(ledger_path.read_text("utf-8")) if ledger_path.exists() else {"approvals": {}}
        entry = ledger["approvals"].get(key)
        if entry:
            final = paths.root / entry["path"]
            if final.is_dir() and all((final / n).exists() and media.sha256(final / n) == hashes[n] for n in FINAL_NAMES):
                if entry.get("state") != "done":
                    entry["state"] = "done"; _write_json_atomic(ledger_path, ledger)
                return {"path": str(final), "created": False, "date": entry["date"], "key": key}
            # recorded but not (fully) there: an interrupted run, or Sam deleted it. Redo into a fresh folder.
        date = london_date(now)
        day_dir = paths.latest / date
        day_dir.mkdir(parents=True, exist_ok=True)
        n = _next_number(day_dir)
        final = day_dir / f"{n:02d} - {title}"
        stage = paths.staging / f"{uuid.uuid4().hex}"
        stage.mkdir(parents=True)
        for src, name in zip(pkg.files(), FINAL_NAMES):
            dst = stage / name
            with open(src, "rb") as a, open(dst, "wb") as b:
                shutil.copyfileobj(a, b, 1 << 20); b.flush(); os.fsync(b.fileno())
        for name in FINAL_NAMES:
            if media.sha256(stage / name) != hashes[name]:
                shutil.rmtree(stage, ignore_errors=True)
                raise ExportError(f"copy of {name} did not verify; nothing was published")
        if sorted(p.name for p in stage.iterdir()) != sorted(FINAL_NAMES):
            raise ExportError("staging holds unexpected files")
        ledger["approvals"][key] = {"path": str(final.relative_to(paths.root)), "date": date, "title": title, "state": "pending",
                                    "hashes": hashes, "approved_by": approved_by, "approved_at": (now or dt.datetime.now(dt.timezone.utc)).isoformat(),
                                    "source": str(review_dir.relative_to(paths.root)) if review_dir.is_relative_to(paths.root) else str(review_dir)}
        _write_json_atomic(ledger_path, ledger)
        if _fail_after_stage:      # test hook: simulate a crash between staging and the rename
            raise ExportError("simulated interruption")
        os.rename(stage, final)    # atomic on one volume: the folder appears complete or not at all
        _fsync_dir(day_dir)
        ledger["approvals"][key]["state"] = "done"
        _write_json_atomic(ledger_path, ledger)
    return {"path": str(final), "created": True, "date": date, "key": key}


def latest_folders(paths: Paths, limit: int = 20) -> list[Path]:
    """Approved posts, newest first (by date folder, then number)."""
    out = []
    if paths.latest.exists():
        for day in sorted((d for d in paths.latest.iterdir() if d.is_dir() and re.match(r"^\d{4}-\d{2}-\d{2}$", d.name)), reverse=True):
            posts = sorted((p for p in day.iterdir() if p.is_dir() and re.match(r"^\d{2,3} - ", p.name)), key=lambda p: int(p.name.split(" - ")[0]), reverse=True)
            out.extend(posts)
    return out[:limit]
