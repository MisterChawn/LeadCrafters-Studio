"""The Lemo remake of the pilot: copy and timing stay in step between the page, the fixtures and the mix; the click check works in a mix."""
import json
import re
from pathlib import Path

import numpy as np
import soundfile as sf

from engine.lcstudio.audio_check import check_click_in_mix

ROOT = Path(__file__).resolve().parents[1]
PROJ = ROOT / "Studio/Projects/enquiry-desk"


def _copy_from_page() -> dict:
    s = (PROJ / "src/film.js").read_text("utf-8")
    a = s.index("export const COPY = ") + len("export const COPY = ")
    b = s.index("};", a) + 1
    txt = re.sub(r"(\w+):", r'"\1":', s[a:b]).replace("'", '"')
    return json.loads(re.sub(r",\s*}", "}", txt))


def test_page_copy_matches_story_fixture():
    story = json.loads((PROJ / "fixtures/story.json").read_text("utf-8"))
    page = _copy_from_page()
    for k, v in page.items():
        assert story[k] == v, k


def test_click_time_agrees_everywhere():
    film = (PROJ / "src/film.js").read_text("utf-8")
    assert "click: 16.0," in film
    assert "CLICK_T = 16.0" in (PROJ / "audio/mix.py").read_text("utf-8")
    assert "CLICK_FRAME = 480" in (ROOT / "engine/lcstudio/lemo_pilot.py").read_text("utf-8")


def test_honesty_label_is_on_the_page():
    html = (PROJ / "index.html").read_text("utf-8")
    assert "CONCEPT DEMO" in html and "SAMPLE BUSINESS" in html


def _bed(tmp: Path, click_at: float | None, sr: int = 48000) -> Path:
    rng = np.random.default_rng(1)
    t = np.arange(int(4 * sr)) / sr
    y = 0.2 * np.sin(2 * np.pi * 110 * t) + 0.02 * rng.standard_normal(len(t))      # a loud low bed plus noise
    click, _ = sf.read(PROJ / "audio/booking-click.wav")
    if click_at is not None:
        s = int(click_at * sr); y[s:s + len(click)] += 0.5 * click
    f = tmp / "mix.wav"; sf.write(f, y, sr); return f


def test_click_found_in_mix(tmp_path):
    r = check_click_in_mix(_bed(tmp_path, 2.0), PROJ / "audio/booking-click.wav", 60, 30)
    assert r["status"] == "PASS" and abs(r["error_ms"]) < 2


def test_late_click_fails(tmp_path):
    r = check_click_in_mix(_bed(tmp_path, 2.1), PROJ / "audio/booking-click.wav", 60, 30)
    assert r["status"] == "FAILED" and r["reason"] == "late"


def test_missing_click_fails(tmp_path):
    r = check_click_in_mix(_bed(tmp_path, None), PROJ / "audio/booking-click.wav", 60, 30)
    assert r["status"] == "FAILED"


def test_loud_stereo_is_not_false_clipping(tmp_path):
    # A correlated stereo mix peaking at about -1.4 dBFS: a naive FFmpeg `-ac 1` downmix reads it as +1.6 dBFS and "clipped".
    y = sf.read(_bed(tmp_path, 2.0))[0]
    y = y / np.max(np.abs(y)) * 10 ** (-1.4 / 20)
    f = tmp_path / "stereo.wav"; sf.write(f, np.stack([y, y], axis=1), 48000, subtype="FLOAT")
    r = check_click_in_mix(f, PROJ / "audio/booking-click.wav", 60, 30)
    assert r["status"] == "PASS" and r["clipped_samples"] == 0 and r["peak_dbfs"] < -1.0


def test_real_clipping_still_fails(tmp_path):
    y = sf.read(_bed(tmp_path, 2.0))[0]
    y = np.clip(y * 6, -1, 1)
    f = tmp_path / "clipped.wav"; sf.write(f, np.stack([y, y], axis=1), 48000, subtype="FLOAT")
    r = check_click_in_mix(f, PROJ / "audio/booking-click.wav", 60, 30)
    assert r["status"] == "FAILED" and r["reason"] == "clipping"
