"""Repeatable integration check: `lcs doctor`.

Every component is exercised for real (nothing is assumed from a successful install) and reports
PASS, BLOCKED (a prerequisite is missing, so the test could not run) or FAILED (it ran and was wrong).
Evidence (renders, frames, measurements) goes to Studio/Reports/integration/latest/, with a one-line
summary appended to Studio/Reports/integration/history.jsonl.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

import numpy as np

from . import media
from .paths import Paths, tool

PASS, BLOCKED, FAILED = "PASS", "BLOCKED", "FAILED"
LOCK = "vendor.lock.json"


class Blocked(Exception):
    pass


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _git_head(repo: Path) -> str | None:
    r = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def _pinned(p: Paths, name: str) -> dict:
    lock = json.loads((p.root / LOCK).read_text("utf-8"))
    entry = lock["repos"][name]
    repo = p.vendor / name
    if not repo.is_dir():
        raise Blocked(f"vendor/{name} is missing; run scripts/setup.sh")
    head = _git_head(repo)
    if head != entry["commit"]:
        raise Blocked(f"vendor/{name} is at {head}, expected pinned {entry['commit']}; run scripts/setup.sh")
    return {"repo": entry["url"], "commit": head, "licence": entry["licence"]}


def _env(p: Paths) -> dict:
    env = dict(os.environ)
    env["PATH"] = str(p.tools / "ffmpeg") + os.pathsep + env.get("PATH", "")
    return env


def _render(p: Paths, mode: str, comp: str, out: Path, *extra: str) -> None:
    if not (p.root / "node_modules/@remotion/renderer").is_dir():
        raise Blocked("node_modules missing; run npm ci")
    r = subprocess.run(["node", "scripts/render.mjs", mode, comp, str(out), *extra], cwd=p.root, env=_env(p),
                       capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        if "browser" in r.stderr.lower() and "not found" in r.stderr.lower():
            raise Blocked("no headless Chromium found for Remotion")
        raise RuntimeError(f"render {comp} failed: {r.stderr[-800:]}")


def _frames(video: Path, frames: list[int]) -> dict[int, np.ndarray]:
    from .qa import _frames_at
    return _frames_at(video, frames)


def _gold_pixels(img: np.ndarray) -> int:
    r, g, b = (img[..., i].astype(int) for i in range(3))
    return int(((r > 180) & (g > 120) & (g < 200) & (b < 110)).sum())


# ---------------------------------------------------------------- checks

def check_ffmpeg(p: Paths, ev: Path) -> dict:
    ff = tool("ffmpeg", p.root)
    if not ff or not Path(ff).exists() and not shutil.which(ff):
        raise Blocked("ffmpeg not found; run scripts/setup.sh")
    ver = subprocess.run([ff, "-hide_banner", "-version"], capture_output=True, text=True).stdout.splitlines()[0]
    filters = subprocess.run([ff, "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    encoders = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    need = {"libx264": "libx264" in encoders, "aac": " aac " in encoders,
            **{f: f" {f} " in filters for f in ["blackdetect", "freezedetect", "ebur128", "loudnorm", "tile", "drawtext"]}}
    out = ev / "ffmpeg-testsrc.mp4"
    subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=1", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], check=True)
    s = media.video_summary(out)
    ok_dec, err = media.decodes(out)
    ok = all(need.values()) and s["frames"] == 30 and ok_dec
    return {"status": PASS if ok else FAILED, "version": ver, "binary": ff, "features": need, "probe": s, "decodes": ok_dec, "decode_errors": err}


def check_remotion_ffmpeg(p: Paths, ev: Path) -> dict:
    out = ev / "remotion-smoke.mp4"
    _render(p, "video", "IntegrationRemotionSmoke", out)
    s = media.video_summary(out)
    ok_dec, err = media.decodes(out)
    fr = _frames(out, [0, 22, 44])
    distinct = len(fr) == 3 and float(np.abs(fr[0].astype(int) - fr[44].astype(int)).mean()) > 0.5
    expect = {"width": 1080, "height": 1920, "frames": 45, "video_duration": 1.5, "codec": "h264", "pix_fmt": "yuv420p"}
    got = {k: s.get(k) for k in expect}
    ok = got["width"] == 1080 and got["height"] == 1920 and got["frames"] == 45 and abs((got["video_duration"] or 0) - 1.5) < 0.001 \
        and got["codec"] == "h264" and got["pix_fmt"] == "yuv420p" and ok_dec and distinct
    pkg = json.loads((p.root / "node_modules/remotion/package.json").read_text("utf-8"))
    return {"status": PASS if ok else FAILED, "remotion": pkg["version"], "expected": expect, "probed": got,
            "decodes": ok_dec, "decode_errors": err, "frames_change_over_time": distinct, "container_duration": s["duration"], "audio_stream": s["audio"],
            "note": "Remotion muxes a silent AAC track that pads the container past the picture; pilot renders are picture-only (--muted) and audio is muxed by FFmpeg", "evidence": [out.name]}


def check_shotcraft(p: Paths, ev: Path) -> dict:
    pin = _pinned(p, "video-shotcraft")
    sk = p.vendor / "video-shotcraft"
    skill = (sk / "SKILL.md").read_text("utf-8")
    if not skill.startswith("---") or "name: video-shotcraft" not in skill:
        return {"status": FAILED, **pin, "reason": "SKILL.md frontmatter not recognised"}
    cards = sorted((sk / "references/shots").rglob("*.md"))
    card = sk / "references/shots/transition/line-carry-transition.md"
    if not card.exists():
        return {"status": FAILED, **pin, "reason": "line-carry-transition card missing"}
    shot_ref = {"card": str(card.relative_to(sk)), "card_sha256_16": _sha(card), "cards_in_library": len(cards),
                "rules_applied": ["tip pinned while camera pans (drawn = LEAD + cam)", "frame closes before content appears",
                                  "used at most once per film", "peak speed <= 100 px/frame"]}
    out = ev / "shotcraft-line-carry.mp4"
    _render(p, "video", "IntegrationShotcraft", out)
    s = media.video_summary(out)
    test_frames = [20, 40, 55, 70, 90, 110]
    fr = _frames(out, test_frames)
    from .qa import save_strip
    save_strip(out, test_frames, ev / "shotcraft-frames.jpg")
    gold = {f: _gold_pixels(im) for f, im in fr.items()}
    # inspection: the carried line is visible while the camera travels, and the content ("Framed.") is present at the end
    end_bright = int((fr[110].mean(axis=2) > 200).sum()) if 110 in fr else 0
    pan_shift = float(np.abs(fr[40].astype(int) - fr[55].astype(int)).mean()) if 40 in fr and 55 in fr else 0.0
    ok = s["frames"] == 120 and all(gold.get(f, 0) > 200 for f in (40, 55)) and end_bright > 2000 and pan_shift > 1.0
    return {"status": PASS if ok else FAILED, **pin, "skill_loaded": "SKILL.md (video-shotcraft)", "shot_reference": shot_ref,
            "probe": {k: s[k] for k in ("width", "height", "frames", "video_duration")}, "gold_line_pixels": gold,
            "camera_moves_between_f40_f55_mean_abs": round(pan_shift, 2), "content_bright_pixels_f110": end_bright,
            "evidence": [out.name, "shotcraft-frames.jpg"]}


def check_opuscar(p: Paths, ev: Path) -> dict:
    pin = _pinned(p, "lemo-opuscar")
    lib = p.vendor / "lemo-opuscar"
    if not (lib / "node_modules").is_dir():
        raise Blocked("Lemo Opuscar core dependencies missing; run scripts/setup.sh")
    page = p.projects / "_integration/opuscar-study"   # Lemo renders a page folder (index.html inside)
    study = ev / "opuscar-study.mp4"
    r = subprocess.run(["node", "core/render/video.mjs", str(page), "--fps", "30", "--size", "1080x1920", "--out", str(study)],
                       cwd=lib, env=_env(p), capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        return {"status": FAILED, **pin, "reason": r.stderr[-600:]}
    s1 = media.video_summary(study)
    # stage the fresh study where the seam composition reads it, then render the seam test
    stage = p.root / "remotion/public/integration"
    stage.mkdir(parents=True, exist_ok=True)
    shutil.copy2(study, stage / "opuscar-study.mp4")
    seam = ev / "opuscar-seam.mp4"
    _render(p, "video", "IntegrationOpuscarSeam", seam)
    fr = _frames(seam, [28, 29, 30, 31])
    d = lambda a, b: float(np.abs(fr[a].astype(int) - fr[b].astype(int)).mean())
    diffs = {"28->29 (inside Opuscar)": round(d(28, 29), 3), "29->30 (SEAM: Opuscar -> Remotion)": round(d(29, 30), 3),
             "30->31 (inside Remotion)": round(d(30, 31), 3)}
    seam_d = diffs["29->30 (SEAM: Opuscar -> Remotion)"]
    p99 = float(np.percentile(np.abs(fr[29].astype(int) - fr[30].astype(int)), 99.9))
    from .qa import save_strip
    save_strip(seam, [27, 28, 29, 30, 31, 32], ev / "opuscar-seam-frames.jpg")
    tol = {"mean_abs_max": 1.5, "p99_9_abs_max": 24}
    ok = s1["frames"] == 30 and seam_d <= tol["mean_abs_max"] and p99 <= tol["p99_9_abs_max"]
    return {"status": PASS if ok else FAILED, **pin, "workflow": "page with window.DUR/render(t)/READY -> core/render/video.mjs",
            "study_probe": {k: s1[k] for k in ("width", "height", "frames", "video_duration")}, "seam_pixel_diff": diffs,
            "seam_p99_9_abs": round(p99, 1), "tolerance": tol, "evidence": [study.name, seam.name, "opuscar-seam-frames.jpg"]}


def _earshot_bin(p: Paths) -> str:
    cand = Path(sys.executable).parent / "earshot"
    if cand.exists():
        return str(cand)
    w = shutil.which("earshot")
    if not w:
        raise Blocked("earshot CLI not installed; run uv sync")
    return w


def check_earshot(p: Paths, ev: Path) -> dict:
    pin = _pinned(p, "earshot")
    es = _earshot_bin(p)
    wav = ev / "ui-click.wav"
    mk = subprocess.run([es, "make", "soft confirmation click for a UI button", "--sound", "pro_click/soft", "--seed", "7",
                         "--mono", "-o", str(wav)], capture_output=True, text=True, timeout=300)
    if mk.returncode != 0 or not wav.exists():
        # older CLIs write next to the cwd; retry there
        mk = subprocess.run([es, "make", "soft confirmation click for a UI button", "--sound", "pro_click/soft", "--seed", "7", "--mono"],
                            cwd=ev, capture_output=True, text=True, timeout=300)
        made = sorted(ev.glob("*.wav"), key=lambda q: q.stat().st_mtime)
        if mk.returncode != 0 or not made:
            return {"status": FAILED, **pin, "reason": (mk.stderr or mk.stdout)[-600:]}
        made[-1].rename(wav)
    ms = subprocess.run([es, "measure", str(wav), "--json"], capture_output=True, text=True, timeout=120)
    try:
        m = json.loads(ms.stdout)
    except json.JSONDecodeError:
        return {"status": FAILED, **pin, "reason": "earshot measure gave no JSON: " + (ms.stderr or ms.stdout)[-300:]}
    (ev / "ui-click.measure.json").write_text(json.dumps(m, indent=1), "utf-8")
    ok = 0 < m["duration"] <= 0.25 and m["peak_dbfs"] < 0 and m.get("clipped_samples", 0) == 0 and m["attack_ms"] <= 5
    return {"status": PASS if ok else FAILED, **pin, "made": mk.stdout.strip().splitlines()[:1],
            "measured": {k: m.get(k) for k in ("duration", "peak_dbfs", "true_peak_dbtp", "attack_ms", "decay_ms", "brightness_hz", "clipped_samples")},
            "non_musical": "pro_click/soft is a transient UI click (no pitch/melody), 1 event", "evidence": [wav.name, "ui-click.measure.json"]}


def check_librosa(p: Paths, ev: Path) -> dict:
    pin = _pinned(p, "librosa")
    import librosa
    import soundfile as sf
    from .audio_check import SR, active_intervals, onset_time
    click = ev / "ui-click.wav"
    if not click.exists():
        click = p.projects / "from-enquiry-to-booked/audio/booking-click.wav"
    if not click.exists():
        raise Blocked("no click to test with (Earshot check produces one)")
    y, sr = librosa.load(str(click), sr=SR, mono=True)
    lead_s, total_s = 0.750, 1.500
    clip = np.zeros(int(total_s * SR), dtype=np.float32)
    i0 = int(lead_s * SR)
    clip[i0:i0 + len(y)] = y[: len(clip) - i0]
    test = ev / "librosa-test-clip.wav"
    sf.write(test, clip, SR, subtype="PCM_24")
    y2, _ = librosa.load(str(test), sr=SR, mono=True)
    iv = active_intervals(y2)
    on = onset_time(y2)
    click_on = onset_time(y) or 0.0
    expected = lead_s + click_on
    tol_s = 0.005
    # same test through AAC, as a published reel would be
    aac = ev / "librosa-test-clip.m4a"
    subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(test), "-c:a", "aac", "-b:a", "192k", str(aac)], check=True)
    from .audio_check import decode_audio
    on_aac = onset_time(decode_audio(aac))
    tol_aac = 2 / 30
    ok = (len(iv) == 1 and on is not None and abs(on - expected) <= tol_s and iv[0][0] <= expected + 0.01
          and on_aac is not None and abs(on_aac - expected) <= tol_aac)
    res = {"status": PASS if ok else FAILED, **pin, "librosa_version": librosa.__version__, "leading_silence_s": lead_s,
           "expected_onset_s": round(expected, 5), "active_intervals_s": [[round(a, 4), round(b, 4)] for a, b in iv],
           "onset_wav_s": round(on or -1, 5), "error_wav_ms": round(((on or 0) - expected) * 1000, 2), "tolerance_wav_ms": tol_s * 1000,
           "onset_aac_s": round(on_aac or -1, 5), "error_aac_ms": round(((on_aac or 0) - expected) * 1000, 2),
           "tolerance_aac_ms": round(tol_aac * 1000, 1), "method": "RMS energy (hop 64) within -30 dB of peak; sample onset at -30 dB",
           "evidence": [test.name, aac.name]}
    return res


def check_claude_agent(p: Paths, ev: Path) -> dict:
    cl = shutil.which("claude")
    if not cl:
        raise Blocked("claude CLI not on PATH")
    ver = subprocess.run([cl, "--version"], capture_output=True, text=True).stdout.strip()
    help_ = subprocess.run([cl, "--help"], capture_output=True, text=True).stdout
    agents = sorted(q.stem for q in (p.root / ".claude/agents").glob("*.md"))
    settings = json.loads((p.root / ".claude/settings.json").read_text("utf-8")) if (p.root / ".claude/settings.json").exists() else {}
    ok = "--agent" in help_ and "head-of-content" in agents and settings.get("agent") == "head-of-content"
    return {"status": PASS if ok else FAILED, "claude_version": ver, "supports_--agent_flag": "--agent" in help_,
            "settings_agent": settings.get("agent"), "agents_defined": agents}


CHECKS = [("ffmpeg", check_ffmpeg), ("remotion+ffmpeg", check_remotion_ffmpeg), ("shotcraft", check_shotcraft),
          ("opuscar", check_opuscar), ("earshot", check_earshot), ("librosa", check_librosa), ("claude-agents", check_claude_agent)]


def run(p: Paths | None = None, only: list[str] | None = None, log=print) -> dict:
    p = (p or Paths()).ensure()
    base = p.reports / "integration"
    ev = base / "latest"
    if ev.exists() and not only:
        shutil.rmtree(ev)
    ev.mkdir(parents=True, exist_ok=True)
    results: dict[str, dict] = {}
    prev = {}
    if only and (ev / "integration-report.json").exists():
        prev = json.loads((ev / "integration-report.json").read_text("utf-8")).get("components", {})
    for name, fn in CHECKS:
        if only and name not in only:
            if name in prev:
                results[name] = prev[name]
            continue
        t0 = dt.datetime.now()
        try:
            res = fn(p, ev)
        except Blocked as e:
            res = {"status": BLOCKED, "reason": str(e)}
        except Exception as e:  # noqa: BLE001 — a broken check must report, not crash the run
            res = {"status": FAILED, "reason": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-1200:]}
        res["seconds"] = round((dt.datetime.now() - t0).total_seconds(), 1)
        results[name] = res
        log(f"  {res['status']:<8} {name:<16} ({res['seconds']} s){'  — ' + res['reason'][:160] if 'reason' in res else ''}")
    report = {"ran_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "host": os.uname().sysname + " " + os.uname().machine,
              "python": sys.version.split()[0], "components": results,
              "overall": PASS if all(r["status"] == PASS for r in results.values()) else
              (FAILED if any(r["status"] == FAILED for r in results.values()) else BLOCKED)}
    (ev / "integration-report.json").write_text(json.dumps(report, indent=1), "utf-8")
    with (base / "history.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ran_at": report["ran_at"], "overall": report["overall"],
                             "components": {k: v["status"] for k, v in results.items()}}) + "\n")
    return report
