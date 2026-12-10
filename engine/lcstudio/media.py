"""FFmpeg/ffprobe helpers: probe, full decode, faststart check, JPEG check. Subprocesses get argument lists (no shell)."""
from __future__ import annotations

import hashlib
import json
import struct
import subprocess
from pathlib import Path

from .paths import tool


def sha256(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def run(args: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


def probe(path: Path) -> dict:
    r = run([tool("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-count_frames", "-of", "json", str(path)])
    if r.returncode != 0:
        raise ValueError(f"ffprobe failed on {path.name}: {r.stderr.strip()[:300]}")
    return json.loads(r.stdout)


def video_summary(path: Path) -> dict:
    j = probe(path)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    if not v:
        raise ValueError(f"{path.name} has no video stream")
    num, den = (int(x) for x in v["r_frame_rate"].split("/"))
    return {
        "codec": v["codec_name"], "profile": v.get("profile"), "width": v["width"], "height": v["height"],
        "pix_fmt": v["pix_fmt"], "fps": num / den, "frames": int(v.get("nb_read_frames") or v.get("nb_frames") or 0),
        "duration": float(j["format"]["duration"]), "video_duration": float(v.get("duration") or j["format"]["duration"]), "audio": (a["codec_name"] if a else None),
        "audio_rate": (int(a["sample_rate"]) if a else None), "bytes": int(j["format"]["size"]),
        "color_space": v.get("color_space"), "color_range": v.get("color_range"),
    }


def decodes(path: Path) -> tuple[bool, str]:
    r = run([tool("ffmpeg"), "-v", "error", "-xerror", "-i", str(path), "-f", "null", "-"], timeout=900)
    return r.returncode == 0 and not r.stderr.strip(), r.stderr.strip()[:500]


def mp4_faststart(path: Path) -> bool:
    """True if the 'moov' atom comes before 'mdat' (progressive playback / upload friendly)."""
    order = []
    with open(path, "rb") as fh:
        while True:
            hdr = fh.read(8)
            if len(hdr) < 8:
                break
            size, kind = struct.unpack(">I4s", hdr)
            if size == 1:
                size = struct.unpack(">Q", fh.read(8))[0]
                fh.seek(size - 16, 1)
            elif size == 0:
                order.append(kind.decode("latin1"))
                break
            else:
                fh.seek(size - 8, 1)
            order.append(kind.decode("latin1"))
    return "moov" in order and "mdat" in order and order.index("moov") < order.index("mdat")


def jpeg_size(path: Path) -> tuple[int, int]:
    """Width/height from the JPEG SOF marker (no PIL needed)."""
    with open(path, "rb") as fh:
        if fh.read(2) != b"\xff\xd8":
            raise ValueError(f"{path.name} is not a JPEG")
        while True:
            m = fh.read(2)
            if len(m) < 2 or m[0] != 0xFF:
                raise ValueError(f"{path.name}: no frame header")
            if m[1] in (0xC0, 0xC1, 0xC2):
                fh.read(3)
                h, w = struct.unpack(">HH", fh.read(4))
                return w, h
            seg = struct.unpack(">H", fh.read(2))[0]
            fh.seek(seg - 2, 1)


def faststart_copy(src: Path, dst: Path) -> None:
    r = run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(src), "-map", "0", "-c", "copy", "-movflags", "+faststart", str(dst)])
    if r.returncode != 0:
        raise RuntimeError(r.stderr[:400])
