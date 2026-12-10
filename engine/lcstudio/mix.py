"""Deterministic audio bed for silent-first reels: sparse effects placed on exact samples, then muxed with FFmpeg.

Why not let the renderer mux audio: measured on the pilot, the renderer's AAC stream started ~43 ms late
(encoder priming not compensated). Placing effects here and letting FFmpeg's AAC encoder write the edit list
measured within a sample or two of the intended frame (see Studio/Reports/integration).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from .audio_check import onset_time
from .paths import tool

SR = 48000


def build_bed(duration_s: float, events: list[dict], out_wav: Path, sr: int = SR) -> dict:
    """events: [{file, frame, fps, gain_db, align: 'onset'|'start'}]. Returns placement details."""
    n = int(round(duration_s * sr))
    bed = np.zeros((n, 2), dtype=np.float32)
    placed = []
    for ev in events:
        y, fsr = sf.read(ev["file"], dtype="float32", always_2d=True)
        if fsr != sr:
            import soxr
            y = soxr.resample(y, fsr, sr)
        if y.shape[1] == 1:
            y = np.repeat(y, 2, axis=1)
        lead = onset_time(y[:, 0], sr) if ev.get("align", "onset") == "onset" else 0.0
        t = ev["frame"] / ev.get("fps", 30) - (lead or 0.0)
        i0 = int(round(t * sr))
        g = 10 ** (ev.get("gain_db", 0.0) / 20)
        seg = y[: max(0, min(len(y), n - i0))] * g
        bed[i0 : i0 + len(seg)] += seg
        placed.append({"file": str(ev["file"]), "frame": ev["frame"], "start_sample": i0, "onset_lead_s": round(lead or 0.0, 5), "gain_db": ev.get("gain_db", 0.0)})
    peak = float(np.max(np.abs(bed))) if n else 0.0
    if peak >= 1.0:
        raise ValueError("audio bed would clip; lower the effect gain")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out_wav, bed, sr, subtype="PCM_24")
    return {"wav": str(out_wav), "samples": n, "events": placed, "peak_dbfs": round(20 * np.log10(max(peak, 1e-12)), 2)}


def mux(video: Path, wav: Path | None, out: Path) -> None:
    """Copy the H.264 picture; encode the bed to AAC; fast start. wav=None gives a muted copy (no audio stream)."""
    args = [tool("ffmpeg"), "-v", "error", "-y", "-i", str(video)]
    if wav:
        args += ["-i", str(wav), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-shortest"]
    else:
        args += ["-map", "0:v:0", "-c:v", "copy", "-an"]
    args += ["-movflags", "+faststart", str(out)]
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[:500])
