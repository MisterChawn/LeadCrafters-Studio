"""Librosa checks for sparse, non-musical effects (the pilot's single booking-save click).

Measured need only (no duplicate of Earshot's own measurement): after the master is encoded and decoded,
where does the click's energy actually start, and does that sit on the booking-save frame?
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import numpy as np

from .paths import tool

SR = 48000
HOP = 64            # 1.33 ms resolution at 48 kHz
FRAME_LEN = 256


def decode_audio(path: Path, sr: int = SR, *, with_peak: bool = False):
    """Decode any media file's first audio stream with FFmpeg and load it with librosa as mono float32.

    Channels are kept in the decode and averaged by librosa: FFmpeg's own `-ac 1` downmix scales each channel by
    about 0.707 and can push a correlated stereo mix 3 dB above full scale, which would read as false clipping.
    With with_peak=True also returns the sample peak across the original channels at the file's own rate."""
    import librosa
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "a.wav"
        r = subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-i", str(path), "-vn", "-c:a", "pcm_f32le", str(wav)], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"could not decode audio from {path.name}: {r.stderr[:300]}")
        if with_peak:
            raw, _ = librosa.load(str(wav), sr=None, mono=False)
            peak = float(np.max(np.abs(raw))) if raw.size else 0.0
        y, _ = librosa.load(str(wav), sr=sr, mono=True)
    return (y, peak) if with_peak else y


def active_intervals(y: np.ndarray, sr: int = SR, rel_db: float = -30.0, min_gap_s: float = 0.05) -> list[tuple[float, float]]:
    """Active intervals from RMS energy: frames within rel_db of the loudest frame, merged across short gaps."""
    import librosa
    rms = librosa.feature.rms(y=y, frame_length=FRAME_LEN, hop_length=HOP, center=True)[0]
    if rms.max() <= 0:
        return []
    db = librosa.amplitude_to_db(rms, ref=rms.max())
    on = db > rel_db
    times = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=HOP)
    out: list[list[float]] = []
    for t, a in zip(times, on):
        if a:
            if out and t - out[-1][1] <= min_gap_s:
                out[-1][1] = t
            else:
                out.append([t, t])
    return [(a, b) for a, b in out]


def onset_time(y: np.ndarray, sr: int = SR, threshold_db: float = -30.0) -> float | None:
    """Sample-accurate start: first sample whose |amplitude| exceeds threshold_db relative to the peak."""
    peak = float(np.max(np.abs(y))) if len(y) else 0.0
    if peak <= 0:
        return None
    idx = np.flatnonzero(np.abs(y) >= peak * 10 ** (threshold_db / 20))
    return float(idx[0] / sr) if len(idx) else None


def check_click_alignment(media_path: Path, event_frame: int, fps: int = 30, tolerance_frames: float = 2.0) -> dict:
    y, peak = decode_audio(media_path, with_peak=True)
    iv = active_intervals(y)
    on = onset_time(y)
    expected = event_frame / fps
    peak_dbfs = 20 * np.log10(max(peak, 1e-12))
    clipped = int(peak >= 0.999)
    res = {
        "file": str(media_path), "expected_s": round(expected, 4), "measured_onset_s": None if on is None else round(on, 4),
        "intervals_s": [[round(a, 4), round(b, 4)] for a, b in iv], "interval_count": len(iv),
        "tolerance_frames": tolerance_frames, "peak_dbfs": round(peak_dbfs, 2), "clipped_samples": clipped,
    }
    if on is None:
        res.update(status="FAILED", reason="no audio energy found")
        return res
    err_frames = (on - expected) * fps
    res["error_ms"] = round((on - expected) * 1000, 2)
    res["error_frames"] = round(err_frames, 3)
    ok = abs(err_frames) <= tolerance_frames and len(iv) == 1 and clipped == 0
    res["status"] = "PASS" if ok else "FAILED"
    if not ok:
        res["reason"] = ("early" if err_frames < 0 else "late") if abs(err_frames) > tolerance_frames else ("more than one sound" if len(iv) != 1 else "clipping")
    return res


def check_click_in_mix(media_path: Path, click_wav: Path, event_frame: int, fps: int = 30, tolerance_frames: float = 2.0,
                       window_s: float = 0.5) -> dict:
    """Where is the Earshot click inside a full mix (score + foley + click)? The plain onset test above needs the click to be the
    only sound; in a mix it is not. So: decode the encoded master with FFmpeg, load both with Librosa, high-pass both above 2 kHz
    (where the click lives and the score's low end does not), and cross-correlate the click's own waveform against the master
    within ±window_s of the expected time. The lag of the best match is where the click actually sits after AAC encoding."""
    import librosa
    from scipy.signal import butter, correlate, sosfilt
    y, peak = decode_audio(media_path, with_peak=True)
    c, _ = librosa.load(str(click_wav), sr=SR, mono=True)
    sos = butter(4, 2000, "high", fs=SR, output="sos")
    yh, ch = sosfilt(sos, y), sosfilt(sos, c)
    expected = event_frame / fps
    a = max(0, int((expected - window_s) * SR)); b = min(len(yh), int((expected + window_s) * SR) + len(ch))
    seg = yh[a:b]
    xc = correlate(seg, ch, mode="valid")
    # normalise by the energy under the template at each lag, so a loud passage can't win by being loud
    e = np.sqrt(np.convolve(seg ** 2, np.ones(len(ch)), mode="valid")) * np.sqrt(np.sum(ch ** 2)) + 1e-12
    ncc = xc / e
    k = int(np.argmax(ncc))
    on_click = onset_time(c) or 0.0          # the click file's own lead-in before its first audible sample
    measured = (a + k) / SR + on_click
    err = measured - (expected + on_click)
    peak_dbfs = 20 * np.log10(max(peak, 1e-12))
    clipped = int(peak >= 0.999)
    res = {"file": str(media_path), "method": "librosa decode + 2 kHz high-pass + normalised cross-correlation with the Earshot click",
           "expected_s": round(expected, 4), "measured_s": round((a + k) / SR, 4), "match_score": round(float(ncc[k]), 3),
           "error_ms": round(err * 1000, 2), "error_frames": round(err * fps, 3), "tolerance_frames": tolerance_frames,
           "peak_dbfs": round(peak_dbfs, 2), "clipped_samples": clipped}
    ok = abs(err * fps) <= tolerance_frames and ncc[k] >= 0.3 and clipped == 0
    res["status"] = "PASS" if ok else "FAILED"
    if not ok:
        res["reason"] = "click not found clearly (match score < 0.3)" if ncc[k] < 0.3 else ("clipping" if clipped else ("early" if err < 0 else "late"))
    return res
