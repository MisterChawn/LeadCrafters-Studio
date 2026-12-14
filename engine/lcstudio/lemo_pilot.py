"""The pilot, remade properly in Lemo Opuscar ("Tabletop App Flythrough"): Studio/Projects/enquiry-desk.

    lcs pilot --lemo                 → For Review/From Enquiry to Booked/vNN/   (reuses out/video.mp4 if it is newer than the page source)
    lcs pilot --lemo --rerender      → renders the picture again first (about 35 min on 4 CPU cores with software WebGL)
    lcs pilot --lemo --draft         → a quick draft of the whole reel with sound (about 6–8 min here) into For Review/<title>/vNN-draft/

Render settings: motion-adaptive sub-frames (6 to 16, following the camera's blur streak) and 20 rotated depth-of-field
taps per sub-frame. Same picture as the old fixed 12 × 64 (PSNR 45–51 dB on test frames), about 2.5× less work per frame.

Everything creative lives in the project folder (TREATMENT.md, src/film.js, src/shots.js, audio/*.py, build.sh). This module only
masters, packages and checks: master to −14 LUFS (engine/lcstudio/master.py, video stream copied), muted copy, alternate openings, cover, caption, QA (including the
page's own reading-time and text safe-area checks and the Librosa click check on the decoded master), review folder, manifest."""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
from pathlib import Path

from . import media
from .export import check_caption
from .master import master as master_av
from .paths import Paths, tool
from .qa import run_qa
from .pilot import TITLE, next_version

SLUG = "enquiry-desk"
FULL_Q = "n=16&nmin=6&taps=20"       # final quality (see the module docstring)
DRAFT_Q = "n=1&nmin=1&taps=8"        # drafts: one pass per frame, light depth of field
WORKERS = max(1, min(6, os.cpu_count() or 3))
FRAMES = 780
CLICK_FRAME = 480                      # 16.000 s: T.click in src/film.js and CLICK_T in audio/mix.py (checked below)
HOLDS = [(12.3, 15.0), (16.0, 17.9), (22.2, 26.0)]
TRANSITIONS = {"send": 120, "pop": 150, "whip-to-crm": 180, "leap-to-assistant": 290, "whip-to-diary": 450, "booking-click": 480,
               "bell": 548, "pull-back": 640, "title-land": 660}


def _env(p: Paths) -> dict:
    env = dict(os.environ)
    env["PATH"] = str(p.tools / "ffmpeg") + os.pathsep + env.get("PATH", "")
    env["LIB"] = str(p.vendor / "lemo-opuscar")
    return env


def _run(p: Paths, args: list[str], cwd: Path, log: Path | None = None, ok_codes=(0,)) -> subprocess.CompletedProcess:
    r = subprocess.run(args, cwd=str(cwd), env=_env(p), capture_output=True, text=True)
    if log:
        log.write_text(r.stdout + "\n" + r.stderr, encoding="utf-8")
    if r.returncode not in ok_codes:
        raise RuntimeError(f"{' '.join(map(str, args[:3]))} failed ({r.returncode}):\n{(r.stderr or r.stdout)[-1500:]}")
    return r


def _picture_is_current(proj: Path) -> bool:
    v = proj / "out/video.mp4"
    if not v.exists():
        return False
    src = [*proj.glob("src/*.js"), proj / "index.html"]
    return v.stat().st_mtime > max(f.stat().st_mtime for f in src)


def _audio(p: Paths, proj: Path, lib: Path, out: Path, work: Path, log) -> None:
    py = str(p.root / ".venv/bin/python")
    log("· Lemo Opuscar: score, events, camera speed, foley, mix")
    _run(p, [py, "-I", str(proj / "audio/compose.py")], lib)
    _run(p, ["node", "core/render/events.mjs", str(proj), "--size", "1080x1920", "--out", str(out / "events.json")], lib)
    _run(p, ["node", str(proj / "tools/camspeed.mjs"), str(out / "camspeed.json")], lib)
    _run(p, [py, "-I", str(proj / "audio/foley.py"), str(out / "events.json"), str(out / "camspeed.json"), str(proj / "music/harmony.json"), str(out / "sfx.wav")], lib)
    _run(p, [py, "-I", str(proj / "audio/mix.py"), str(proj / "music/score.wav"), str(out / "sfx.wav"), str(proj / "audio/booking-click.wav"), str(out / "mix.wav")], lib, log=work / "mix.log")


def build(p: Paths | None = None, *, rerender: bool = False, log=print) -> dict:
    p = (p or Paths()).ensure()
    proj = p.projects / SLUG
    lib = p.vendor / "lemo-opuscar"
    film = (proj / "src/film.js").read_text("utf-8")
    assert "click: 16.0," in film and "CLICK_T = 16.0" in (proj / "audio/mix.py").read_text("utf-8"), "the booking click drifted between page and mix"
    story = json.loads((proj / "fixtures/story.json").read_text("utf-8"))
    caps = json.loads((proj / "fixtures/caption.json").read_text("utf-8"))
    out = proj / "out"; out.mkdir(exist_ok=True)
    py = str(p.root / ".venv/bin/python")
    rev_dir = p.review / TITLE
    ver = next_version(rev_dir)
    work = proj / "releases" / ver
    work.mkdir(parents=True, exist_ok=True)
    t0 = dt.datetime.now(dt.timezone.utc)

    _audio(p, proj, lib, out, work, log)

    if rerender or not _picture_is_current(proj):
        log(f"· Lemo Opuscar: rendering the picture (780 frames, motion-adaptive 6–16 sub-frames, {WORKERS} workers)")
        _run(p, ["node", "core/render/video.mjs", str(proj), "--fps", "30", "--workers", str(WORKERS), "--size", "1080x1920", "--q", FULL_Q, "--out", str(out / "video.mp4")], lib, log=work / "render.log")

    log("· Lemo Opuscar: reading-time and text safe-area checks from the page")
    rc = _run(p, ["node", "core/render/readcheck.mjs", str(proj), "--size", "1080x1920", "--q", "n=1", "--step", "0.05"], lib, ok_codes=(0, 1))
    (work / "readcheck.txt").write_text(rc.stdout, encoding="utf-8")
    sc = _run(p, ["node", str(proj / "tools/safecheck.mjs"), "0.05"], lib, ok_codes=(0, 1))
    (work / "safecheck.json").write_text(sc.stdout, encoding="utf-8")
    sj = json.loads(sc.stdout)
    extra = {"reading_time": {"pass": rc.returncode == 0, "detail": [l for l in rc.stdout.splitlines() if l[:3] in ("OK ", "BAD", "-- ")]},
             "text_safe_area": {"pass": sc.returncode == 0, "detail": sj, "note": "every word meant to be read, from the page's own text boxes, inside left 96 / right 160 / top 220 / bottom 360"}}

    log("· Master (−14 LUFS, true peak ≤ −1 dBTP, video stream copied), muted copy")
    master = work / "master.mp4"; mres = master_av(out / "video.mp4", out / "mix.wav", master, log=work / "master.json")
    if not mres["loudness_ok"]:
        raise RuntimeError(f"master missed the loudness target: {mres['audio']}")
    muted = work / "master-muted.mp4"; master_av(out / "video.mp4", None, muted)

    log("· Alternate openings B and C (first 4 s, same page, ?hook=)")
    alts = {}
    for h in ("B", "C"):
        a_raw = out / f"alt-{h}.mp4"
        if rerender or not a_raw.exists() or a_raw.stat().st_mtime < (proj / "src/film.js").stat().st_mtime:
            _run(p, ["node", "core/render/video.mjs", str(proj), "--fps", "30", "--workers", str(WORKERS), "--size", "1080x1920", "--q", f"{FULL_Q}&hook={h}&dur=4", "--out", str(a_raw)], lib)
        alts[h] = work / f"alt-opening-{h}.mp4"; master_av(a_raw, None, alts[h])

    log("· Cover (from the film: the hook on the desk)")
    cover = work / "cover.jpg"
    subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-ss", "2.6", "-i", str(master), "-frames:v", "1", "-q:v", "2", str(cover)], check=True)

    caption = work / "caption.txt"
    caption.write_bytes(caps["confirmed" if story["capabilityConfirmed"] else "unconfirmed"].encode("utf-8"))
    check_caption(caption)

    log("· QA on the decoded master")
    qa = run_qa(master, work / "qa", expect_frames=FRAMES, holds=HOLDS, transitions=TRANSITIONS, audio_event_frame=CLICK_FRAME,
                click_wav=proj / "audio/booking-click.wav", muted_copy=muted, extra_checks=extra)

    dest = rev_dir / ver
    dest.mkdir(parents=True, exist_ok=True)
    files = {"01 - Reel.mp4": master, "02 - Caption.txt": caption, "03 - Cover.jpg": cover,
             "04 - Alternate opening B.mp4": alts["B"], "05 - Alternate opening C.mp4": alts["C"],
             "06 - Reel (muted review copy).mp4": muted}
    for name, src in files.items():
        shutil.copyfile(src, dest / name)
    hk = story["hooks"]
    (dest / "How to review.txt").write_text(
        f"{TITLE} · {ver} (remade in Lemo Opuscar: one unbroken camera move over a desk of printed app cards)\n\n"
        "1. Play “01 - Reel.mp4” on your phone, muted first, then with sound (marimba score; the booking click lands at 0:16).\n"
        f"2. Compare the openings: A (in the reel) “{' '.join(hk['A'])}”, B “{' '.join(hk['B'])}”, C “{' '.join(hk['C'])}”.\n"
        "3. Read “02 - Caption.txt” and check “03 - Cover.jpg”.\n"
        "4. Happy with it? Run:  lcs approve \"" + TITLE + "\" " + ver + "   (or press “Approve & save for upload” in the review screen).\n"
        "   Want changes? Tell the Head of Content in plain English, e.g. “slower at the diary” or “use opening C”.\n\n"
        f"It is labelled “{story['demoLabelConfirmed'] if story['capabilityConfirmed'] else story['demoLabelUnconfirmed']}” until you confirm the booking assistant is a live service.\n",
        encoding="utf-8")
    manifest = {
        "schema": "ExportManifest/v1", "brandId": "leadcrafters", "workspaceId": "ws-leadcrafters", "jobId": "pilot-001",
        "title": TITLE, "version": ver, "built_at": t0.isoformat(), "status": "awaiting owner" if qa["pass"] else "QA",
        "review_folder": str(dest.relative_to(p.root)), "work_folder": str(work.relative_to(p.root)),
        "files": {n: {"sha256": media.sha256(dest / n), "bytes": (dest / n).stat().st_size} for n in files},
        "qa_pass": qa["pass"], "qa_report": str((work / "qa/qa-report.json").relative_to(p.root)),
        "scene_timecodes_s": {"hook (tent)": [0, 3.3], "form · send": [3.3, 5.0], "pop · hops to CRM": [5.0, 6.5], "CRM lead · stamp": [6.5, 9.5],
                              "assistant offer · envelope · reply": [9.5, 15.0], "reverse pop into the diary · click": [15.0, 17.9],
                              "bell · owner's phone": [17.9, 20.5], "curtain call · title": [20.5, 26.0]},
        "capability_confirmed": story["capabilityConfirmed"],
        "made_by": {
            "Lemo Opuscar, style 'Tabletop App Flythrough' (workflow: TREATMENT.md → style frames → score/foley/mix → render → readcheck)":
                ["the whole picture: three.js desk, printed cards, voxel cast, one camera take, motion blur, depth of field",
                 "native moves: sticker pop, hops, messenger, reverse pop, curtain call", "motion-adaptive accumulation blur, rotated DOF taps", "readcheck.mjs reading-time check"],
            "Earshot (CLI make + measure)": ["booking-click.wav = pro_click/soft seed 7, placed on sample 768000 (16.000 s)"],
            "Librosa (engine/lcstudio/audio_check.py)": ["click located in the decoded master by cross-correlation"],
            "Synthesised score and foley (audio/compose.py, audio/foley.py, Lemo core/audio/sfx.py)": ["sampled instruments were not downloadable here"],
            "FFmpeg 8.1.4": ["encode (once), master to −14 LUFS in engine/lcstudio/master.py, fast start, QA filters, contact sheets"],
            "Claude (this session, as director and engineer)": ["treatment, code, framing, review of frames"],
        },
    }
    (work / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False, default=float), encoding="utf-8")
    log(f"✓ {ver} ready for review: {dest}  (QA {'PASS' if qa['pass'] else 'FAILED: see ' + str(work / 'qa/qa-report.json')})")
    return {"version": ver, "review": str(dest), "work": str(work), "qa": qa, "manifest": manifest}


def draft(p: Paths | None = None, *, log=print) -> dict:
    """A quick look at the whole reel with sound: one pass per frame and light depth of field (no motion blur), mastered
    like the real thing. Goes to For Review/<title>/vNN-draft/ with the checks; never approvable (no vNN folder)."""
    p = (p or Paths()).ensure()
    proj = p.projects / SLUG
    lib = p.vendor / "lemo-opuscar"
    out = proj / "out"; out.mkdir(exist_ok=True)
    ver = next_version(p.review / TITLE) + "-draft"
    work = proj / "releases" / ver; work.mkdir(parents=True, exist_ok=True)
    t0 = dt.datetime.now(dt.timezone.utc)
    _audio(p, proj, lib, out, work, log)
    log(f"· Draft render (one pass per frame, {WORKERS} workers)")
    _run(p, ["node", "core/render/video.mjs", str(proj), "--fps", "30", "--workers", str(WORKERS), "--size", "1080x1920", "--q", DRAFT_Q,
             "--out", str(out / "draft.mp4")], lib, log=work / "render.log")
    log("· Checks: reading time and text safe area")
    rc = _run(p, ["node", "core/render/readcheck.mjs", str(proj), "--size", "1080x1920", "--q", "n=1", "--step", "0.05"], lib, ok_codes=(0, 1))
    sc = _run(p, ["node", str(proj / "tools/safecheck.mjs"), "0.05"], lib, ok_codes=(0, 1))
    dest = p.review / TITLE / ver; dest.mkdir(parents=True, exist_ok=True)
    m = master_av(out / "draft.mp4", out / "mix.wav", dest / "01 - Draft reel.mp4", log=work / "master.json")
    ok = rc.returncode == 0 and sc.returncode == 0
    (dest / "How to review.txt").write_text(
        f"{TITLE} · {ver}: a DRAFT for checking story, timing and sound. Not for approval or upload.\n"
        "Rendered with one pass per frame (no motion blur, light depth of field), so movement looks crisper and edges a little rougher\n"
        "than the final. Send notes in plain English; the final render follows once you are happy.\n\n"
        f"Checks: reading time {'PASS' if rc.returncode == 0 else 'FAIL'}, text safe area {'PASS' if sc.returncode == 0 else 'FAIL'}; "
        f"loudness {m['audio']['I']} LUFS, true peak {m['audio']['TP']} dBTP.\n", encoding="utf-8")
    (work / "readcheck.txt").write_text(rc.stdout, encoding="utf-8"); (work / "safecheck.json").write_text(sc.stdout, encoding="utf-8")
    took = (dt.datetime.now(dt.timezone.utc) - t0).total_seconds()
    log(f"✓ draft {ver} in {took / 60:.1f} min: {dest}  (checks {'PASS' if ok else 'FAILED'})")
    return {"version": ver, "review": str(dest), "checks_pass": ok, "minutes": round(took / 60, 1), "audio": m["audio"]}
