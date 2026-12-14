"""Master a finished picture with its mix: −14 LUFS integrated, true peak at or below −1 dBTP, video stream copied untouched.

Replaces Lemo's mux.sh for LeadCrafters (same loudness targets), for two reasons:
- quality: mux.sh re-encodes the picture a second time at CRF 19 (about 3.6 Mbit/s for the pilot). Here the render's own
  encode is copied, so there is one generation of compression only (about twice the bitrate; fine text stays sharp);
- portability: pure Python + FFmpeg, so it runs the same on Linux, macOS and Windows (mux.sh needs a POSIX shell).

Audio chain: two-pass loudnorm (linear mode, using pass-1 measurements) → 4× oversampled limiter → AAC 256k.
AAC adds inter-sample peaks, so the encoded file's true peak is measured and, if it is above −1 dBTP, the audio
is encoded again with the limiter lowered (up to three tries)."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .paths import tool

TARGET_I, TARGET_TP, LRA = -14.0, -1.5, 11.0


def _ff(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run([tool("ffmpeg"), "-hide_banner", "-nostdin", *args], capture_output=True, text=True)


def measure(media: Path) -> dict:
    """Integrated loudness, LRA and true peak of a file's audio (EBU R128, FFmpeg ebur128 with true peak)."""
    r = _ff(["-i", str(media), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"])
    tail = r.stderr[r.stderr.rfind("Summary:"):]
    g = lambda k: float(re.search(k + r":\s+(-?[\d.]+|-inf)", tail).group(1).replace("-inf", "-120"))
    return {"I": g("I"), "LRA": g("LRA"), "TP": g("Peak")}


def pix_fmt(media: Path) -> str:
    r = subprocess.run([tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=pix_fmt", "-of", "csv=p=0", str(media)],
                       capture_output=True, text=True)
    return r.stdout.strip().strip(",")


def standard_picture(picture: Path, work: Path) -> tuple[Path, str]:
    """Platforms expect limited-range yuv420p. A render that came out otherwise (e.g. full-range yuvj420p from JPEG frames) is
    converted once at near-lossless quality (CRF 12, slow), range-mapped full → limited so blacks and whites stay where they were;
    a standard file is returned untouched (stream copy stays the rule)."""
    fmt = pix_fmt(picture)
    if fmt == "yuv420p":
        return picture, "stream copied (one encode generation)"
    conv = work.with_name(work.stem + ".std.mp4")
    r = _ff(["-y", "-i", str(picture), "-map", "0:v:0", "-vf", "scale=in_range=full:out_range=tv,format=yuv420p",
             "-c:v", "libx264", "-preset", "slow", "-crf", "12", "-colorspace", "bt470bg", "-color_range", "tv", "-an", str(conv)])
    if r.returncode:
        raise RuntimeError(r.stderr[-400:])
    return conv, f"converted from {fmt} to limited-range yuv420p (CRF 12, slow)"


def master(picture: Path, mix: Path | None, out: Path, *, log: Path | None = None) -> dict:
    """picture: the rendered H.264 file. mix: a WAV (None → a silent-free muted copy). Writes out with fast start."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part.mp4")
    notes = []
    picture, video_note = standard_picture(picture, out)
    if mix is None:
        r = _ff(["-y", "-i", str(picture), "-map", "0:v:0", "-c:v", "copy", "-an", "-movflags", "+faststart", str(tmp)])
        if r.returncode:
            raise RuntimeError(r.stderr[-400:])
        tmp.replace(out)
        return {"file": str(out), "audio": None}

    p1 = _ff(["-i", str(mix), "-af", f"loudnorm=I={TARGET_I}:TP={TARGET_TP}:LRA={LRA}:print_format=json", "-f", "null", "-"])
    m = json.loads(p1.stderr[p1.stderr.rfind("{"):p1.stderr.rfind("}") + 1])
    limit = -1.6
    for attempt in range(3):
        af = (f"loudnorm=I={TARGET_I}:TP={TARGET_TP}:LRA={LRA}:linear=true:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
              f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']},"
              f"aresample=192000,alimiter=limit={10 ** (limit / 20):.4f}:level=false:attack=2:release=50,aresample=48000")
        r = _ff(["-y", "-i", str(picture), "-i", str(mix), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                 "-af", af, "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-shortest", "-movflags", "+faststart", str(tmp)])
        if r.returncode:
            raise RuntimeError(r.stderr[-400:])
        got = measure(tmp)
        notes.append({"limiter_dbfs": limit, **got})
        if got["TP"] <= -1.0:
            break
        limit -= 0.8
    tmp.replace(out)
    res = {"file": str(out), "audio": got, "attempts": notes, "target": {"I": TARGET_I, "TP_max": -1.0},
           "loudness_ok": abs(got["I"] - TARGET_I) <= 1.0 and got["TP"] <= -1.0, "video": video_note}
    if log:
        log.write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res
