"""Automated QA for a rendered reel. Everything here is measured on the decoded output file.

What it checks: container/stream spec, exact frame count and duration, full decode, blank (black) frames,
unintended freezes (against declared holds), bright pixels outside the safe area while UI is on screen,
representative frames before/during/after each transition, a contact sheet, and the audio event alignment.
What it cannot check (left for human review, and said so in the report): real-time playback smoothness,
reading the words on screen (no OCR installed), and listening.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np

from . import media
from .paths import tool

W, H = 1080, 1920


def _frames_at(video: Path, frames: list[int], fps: int = 30) -> dict[int, np.ndarray]:
    out = {}
    for f in frames:
        r = subprocess.run([tool("ffmpeg"), "-v", "error", "-i", str(video), "-vf", f"select=eq(n\\,{f})", "-vframes", "1",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
        if r.returncode == 0 and len(r.stdout) == W * H * 3:
            out[f] = np.frombuffer(r.stdout, dtype=np.uint8).reshape(H, W, 3)
    return out


def save_strip(video: Path, frames: list[int], out_jpg: Path, scale_w: int = 270) -> None:
    sel = "+".join(f"eq(n\\,{f})" for f in frames)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(video), "-vf",
                    f"select='{sel}',scale={scale_w}:-1,drawtext=text='%{{n}}':x=8:y=8:fontcolor=white:fontsize=18:box=1:boxcolor=black@0.6,tile={len(frames)}x1",
                    "-vsync", "vfr", "-frames:v", "1", str(out_jpg)], capture_output=True)


def contact_sheet(video: Path, out_jpg: Path, every_s: float = 1.0, cols: int = 7) -> None:
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(video), "-vf",
                    f"fps=1/{every_s},scale=240:-1,drawtext=text='%{{pts\\:hms}}':x=6:y=6:fontcolor=white:fontsize=16:box=1:boxcolor=black@0.6,tile={cols}x4",
                    "-frames:v", "1", str(out_jpg)], capture_output=True)


def detect(video: Path, filt: str) -> list[dict]:
    r = subprocess.run([tool("ffmpeg"), "-v", "info", "-i", str(video), "-vf", filt, "-an", "-f", "null", "-"], capture_output=True, text=True)
    events = []
    for line in r.stderr.splitlines():
        if "black_start" in line:
            m = dict(re.findall(r"(black_\w+):([\d.]+)", line)); events.append({k: float(v) for k, v in m.items()})
        elif "freeze_start" in line:
            events.append({"freeze_start": float(line.split("freeze_start:")[1].split()[0])})
        elif "freeze_end" in line and events:
            events[-1]["freeze_end"] = float(line.split("freeze_end:")[1].split()[0])
    return events


def safe_area_violations(video: Path, frames: list[int], safe: dict, luma_min: int = 200, min_pixels: int = 40) -> list[dict]:
    """Bright (text-like) pixels outside the design safe area. Gold (luma ~172) is below the threshold on purpose:
    the gold line is allowed to travel through margins; words are not."""
    bad = []
    for f, img in _frames_at(video, frames).items():
        luma = (0.299 * img[..., 0] + 0.587 * img[..., 1] + 0.114 * img[..., 2])
        mask = luma >= luma_min
        inside = np.zeros_like(mask)
        inside[safe["top"]: H - safe["bottom"], safe["left"]: W - safe["right"]] = True
        n = int(np.sum(mask & ~inside))
        if n >= min_pixels:
            ys, xs = np.nonzero(mask & ~inside)
            bad.append({"frame": f, "pixels": n, "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]})
    return bad


def run_qa(video: Path, out_dir: Path, *, expect_frames: int, fps: int = 30, holds: list[tuple[float, float]] = (),
           transitions: dict[str, int] | None = None, safe: dict | None = None, ui_frames: list[int] | None = None,
           audio_event_frame: int | None = None, muted_copy: Path | None = None, click_wav: Path | None = None,
           extra_checks: dict | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    rep: dict = {"file": str(video), "checks": {}, "human_review": [
        "Real-time playback smoothness (watch it at full speed on a phone; stills cannot prove smooth motion)",
        "On-screen words read correctly (no OCR available in this environment)",
        "Listen to the click on phone speakers and headphones",
    ]}
    c = rep["checks"]
    v = media.video_summary(video)
    rep["summary"] = v
    c["spec"] = {"pass": v["codec"] == "h264" and (v["width"], v["height"]) == (W, H) and v["pix_fmt"] == "yuv420p" and abs(v["fps"] - fps) < 1e-6,
                 "detail": f"{v['codec']} {v['width']}x{v['height']} {v['pix_fmt']} {v['fps']} fps"}
    checked = bool(expect_frames)   # `lcs inspect` without --frames: nothing to compare against, so check consistency only
    if not checked:
        expect_frames = v["frames"]
    c["frame_count"] = {"pass": v["frames"] == expect_frames, "detail": f"{v['frames']} (expected {expect_frames})" if checked else f"{v['frames']} (no expected count given)"}
    c["duration"] = {"pass": abs(v["video_duration"] - expect_frames / fps) < 0.001 and abs(v["duration"] - expect_frames / fps) < 0.02,
                     "detail": f"picture {v['video_duration']:.3f} s, container {v['duration']:.3f} s"}
    c["faststart"] = {"pass": media.mp4_faststart(video)}
    ok, err = media.decodes(video)
    c["decode"] = {"pass": ok, "detail": err or "full decode, no errors"}
    blacks = detect(video, "blackdetect=d=0.1:pix_th=0.04")
    c["blank_frames"] = {"pass": not blacks, "detail": blacks}
    freezes = detect(video, "freezedetect=n=0.0008:d=1.2")
    unintended = [fz for fz in freezes if not any(a - 0.2 <= fz["freeze_start"] and fz.get("freeze_end", v["video_duration"]) <= b + 0.2 for a, b in holds)]   # a hold that runs to the last frame has no end mark
    c["freezes"] = {"pass": not unintended, "detail": {"all": freezes, "declared_holds": holds, "unintended": unintended}}
    if safe and ui_frames:
        viol = safe_area_violations(video, ui_frames, safe)
        c["safe_area"] = {"pass": not viol, "detail": viol, "note": "design margins, not platform guarantees"}
    if audio_event_frame is not None:
        from .audio_check import check_click_alignment, check_click_in_mix
        a = check_click_in_mix(video, click_wav, audio_event_frame, fps) if click_wav else check_click_alignment(video, audio_event_frame, fps)
        c["audio_alignment"] = {"pass": a["status"] == "PASS", "detail": a}
    if muted_copy:
        mv = media.video_summary(muted_copy)
        c["muted_copy"] = {"pass": mv["audio"] is None and mv["frames"] == expect_frames, "detail": f"audio={mv['audio']} frames={mv['frames']}"}
    for name, chk in (extra_checks or {}).items():   # e.g. the page's own reading-time and text safe-area checks (Lemo films)
        c[name] = chk
    contact_sheet(video, out_dir / "contact-sheet.jpg")
    rep["artifacts"] = {"contact_sheet": str(out_dir / "contact-sheet.jpg"), "transition_strips": {}}
    for name, f in (transitions or {}).items():
        p = out_dir / f"transition-{name}.jpg"
        save_strip(video, [max(0, f - 12), max(0, f - 4), f, min(expect_frames - 1, f + 4), min(expect_frames - 1, f + 12)], p)
        rep["artifacts"]["transition_strips"][name] = str(p)
    rep["pass"] = all(x["pass"] for x in c.values())
    (out_dir / "qa-report.json").write_text(json.dumps(rep, indent=2, default=float), encoding="utf-8")
    return rep
