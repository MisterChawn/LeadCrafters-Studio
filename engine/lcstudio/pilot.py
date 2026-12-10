"""Build the pilot reel end to end, offline, from editable source. No AI keys, no client data.

    lcs pilot            → For Review/From Enquiry to Booked/vNN/ + Studio/Projects/from-enquiry-to-booked/releases/vNN/
"""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
from pathlib import Path

from . import media
from .export import check_caption
from .mix import build_bed, mux
from .paths import Paths, tool
from .qa import run_qa

TITLE = "From Enquiry to Booked"
SLUG = "from-enquiry-to-booked"
FRAMES = 780
SAVE_FRAME = 524          # must equal SAVE_FRAME in remotion/src/pilot/FromEnquiryToBooked.tsx (checked below)
HOLDS = [(11.4, 13.5), (14.2, 16.3), (23.0, 26.0)]   # declared reading holds (slow push keeps them alive)
TRANSITIONS = {"cut1": 90, "dot-out": 130, "pan": 157, "frame-close": 206, "portal": 300, "chat-to-diary": 486,
               "save": 524, "confirm": 548, "match-cut": 606, "end-dim": 690}
UI_FRAMES = [20, 80, 100, 130, 160, 210, 260, 300, 360, 450, 500, 530, 570, 620, 660, 720, 775]


def _env(p: Paths) -> dict:
    env = dict(os.environ)
    env["PATH"] = str(p.tools / "ffmpeg") + os.pathsep + env.get("PATH", "")
    return env


def _node(p: Paths, args: list[str], cwd: Path | None = None, log: Path | None = None) -> None:
    r = subprocess.run(["node", *args], cwd=str(cwd or p.root), env=_env(p), capture_output=True, text=True)
    if log:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(f"node {' '.join(args[:3])} failed:\n{r.stderr[-1500:]}")


def render_opuscar(p: Paths, page: Path, out: Path, seconds_fps=(30,)) -> None:
    lib = p.vendor / "lemo-opuscar"
    _node(p, ["core/render/video.mjs", str(page), "--fps", "30", "--workers", "3", "--size", "1080x1920", "--out", str(out)], cwd=lib)


def next_version(review_title_dir: Path) -> str:
    n = max([int(d.name[1:]) for d in review_title_dir.glob("v[0-9][0-9]") if d.is_dir()] or [0]) + 1
    return f"v{n:02d}"


def build(p: Paths | None = None, *, rerender_opuscar: bool = False, log=print) -> dict:
    p = (p or Paths()).ensure()
    proj = p.projects / SLUG
    tsx = (p.root / "remotion/src/pilot/FromEnquiryToBooked.tsx").read_text("utf-8")
    assert f"save: {SAVE_FRAME}," in tsx, "SAVE_FRAME drifted between the composition and the pipeline"
    story = json.loads((proj / "fixtures/story.json").read_text("utf-8"))
    caps = json.loads((proj / "fixtures/caption.json").read_text("utf-8"))
    rev_dir = p.review / TITLE
    ver = next_version(rev_dir)
    work = proj / "releases" / ver
    work.mkdir(parents=True, exist_ok=True)
    t0 = dt.datetime.now(dt.timezone.utc)

    page = proj / "opuscar/driveway-sweep"
    shot = page / "out/driveway-sweep.mp4"
    if rerender_opuscar or not shot.exists():
        log("· Lemo Opuscar: rendering the driveway sweep (9 s, 270 frames)")
        render_opuscar(p, page, shot)
        subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-ss", "6.0", "-i", str(shot), "-frames:v", "1", "-q:v", "2", str(page / "out/cover-bg.jpg")], check=True)

    log("· Remotion: rendering the picture (780 frames)")
    raw = work / "picture-raw.mp4"
    _node(p, ["scripts/render.mjs", "video", "FromEnquiryToBooked", str(raw), "--props", json.dumps({"hook": "A", "withAudio": False}), "--muted"], log=work / "render.log")
    picture = work / "picture.mp4"
    media.faststart_copy(raw, picture); raw.unlink()

    log("· Earshot click → audio bed at the booking-save frame; FFmpeg mux")
    bed = build_bed(FRAMES / 30, [{"file": str(proj / "audio/booking-click.wav"), "frame": SAVE_FRAME, "fps": 30, "gain_db": -6.0}], work / "bed.wav")
    master = work / "master.mp4"
    mux(picture, work / "bed.wav", master)
    muted = work / "master-muted.mp4"
    mux(picture, None, muted)

    log("· Alternate openings B and C, cover")
    alts = {}
    for h in ("B", "C"):
        a_raw = work / f"alt-{h}-raw.mp4"
        _node(p, ["scripts/render.mjs", "video", "AltOpening", str(a_raw), "--props", json.dumps({"hook": h, "withAudio": False}), "--muted"])
        alts[h] = work / f"alt-opening-{h}.mp4"; media.faststart_copy(a_raw, alts[h]); a_raw.unlink()
    cover_png = work / "cover.png"
    _node(p, ["scripts/render.mjs", "still", "Cover", str(cover_png), "--props", json.dumps({"line": "Who replies|while you work?"})])
    cover = work / "cover.jpg"
    subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(cover_png), "-q:v", "2", "-pix_fmt", "yuvj420p", str(cover)], check=True)
    cover_png.unlink()

    caption = work / "caption.txt"
    caption.write_bytes(caps["confirmed" if story["capabilityConfirmed"] else "unconfirmed"].encode("utf-8"))
    check_caption(caption)

    log("· QA on the decoded master")
    qa = run_qa(master, work / "qa", expect_frames=FRAMES, holds=HOLDS, transitions=TRANSITIONS,
                safe={"left": 96, "right": 160, "top": 220, "bottom": 360}, ui_frames=UI_FRAMES,
                audio_event_frame=SAVE_FRAME, muted_copy=muted)

    out = rev_dir / ver
    out.mkdir(parents=True, exist_ok=True)
    files = {"01 - Reel.mp4": master, "02 - Caption.txt": caption, "03 - Cover.jpg": cover,
             "04 - Alternate opening B.mp4": alts["B"], "05 - Alternate opening C.mp4": alts["C"],
             "06 - Reel (muted review copy).mp4": muted}
    for name, src in files.items():
        shutil.copyfile(src, out / name)
    hooks = story["hooks"]
    (out / "How to review.txt").write_text(
        f"{TITLE} · {ver}\n\n"
        "1. Play “01 - Reel.mp4” on your phone, muted first, then with sound (one quiet click when the booking saves, at 0:17).\n"
        "2. Compare the openings: A (in the reel) "
        f"“{hooks['A'].replace('|', ' ')}”, B “{hooks['B'].replace('|', ' ')}”, C “{hooks['C'].replace('|', ' ')}”.\n"
        "3. Read “02 - Caption.txt” and check “03 - Cover.jpg”.\n"
        "4. Happy with it? Run:  lcs approve \"" + TITLE + "\" " + ver + "   (or press “Approve & save for upload” in the review screen).\n"
        "   Want changes? Tell the Head of Content in plain English, e.g. “make the opening shorter” or “use opening B”.\n\n"
        f"It is labelled “{story['demoLabelConfirmed'] if story['capabilityConfirmed'] else story['demoLabelUnconfirmed']}” until you confirm the booking assistant is a live service.\n",
        encoding="utf-8")

    manifest = {
        "schema": "ExportManifest/v1", "brandId": "leadcrafters", "workspaceId": "ws-leadcrafters", "jobId": story["jobId"],
        "title": TITLE, "version": ver, "built_at": t0.isoformat(), "status": "awaiting owner" if qa["pass"] else "QA",
        "review_folder": str(out.relative_to(p.root)), "work_folder": str(work.relative_to(p.root)),
        "files": {n: {"sha256": media.sha256(out / n), "bytes": (out / n).stat().st_size} for n in files},
        "qa_pass": qa["pass"], "qa_report": str((work / "qa/qa-report.json").relative_to(p.root)),
        "scene_timecodes_s": {"hook": [0, 3], "customer enquiry": [3, 6], "CRM card (line-carry)": [4.3, 9], "chat (portal-wipe)": [9, 13],
                              "consent": [13, 16], "recheck · save · Booked · customer confirmed": [16, 20], "match back · owner notified": [20, 23], "tagline · wordmark": [23, 26]},
        "audio_events": bed["events"], "capability_confirmed": story["capabilityConfirmed"],
        "made_by": {
            "Lemo Opuscar (workflow: render(t) page captured by core/render/video.mjs; style base dark-keynote)": ["driveway sweep shot, 270 frames", "opuscar-study fixture"],
            "Video Shotcraft (shot cards read, demo TSX parameters adapted)": ["line-carry-transition: send button → CRM card", "shot-transitions C portal-wipe: CRM card → chat", "SpeedBlur + easing curves from _fixtures/Polish.tsx"],
            "Earshot (CLI make + measure)": ["booking-click.wav = pro_click/soft seed 7"],
            "Librosa (engine/lcstudio/audio_check.py)": ["click onset measured on the decoded master"],
            "Remotion 4.0.484 (deterministic code)": ["all UI scenes, type, layout, timing, cover, alternate openings"],
            "FFmpeg 8.1.4 (deterministic code)": ["mux, AAC, fast start, QA filters, contact sheets"],
            "Claude (this session, as engineer/director)": ["wrote the code, chose shots, reviewed frames"],
        },
    }
    (work / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False, default=float), encoding="utf-8")
    log(f"✓ {ver} ready for review: {out}")
    return {"version": ver, "review": str(out), "work": str(work), "qa": qa, "manifest": manifest}
