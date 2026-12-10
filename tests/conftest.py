import datetime as dt
import shutil
import subprocess
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from lcstudio.paths import Paths, tool

REPO = Path(__file__).resolve().parents[1]
LONDON = ZoneInfo("Europe/London")
UTC = dt.timezone.utc


@pytest.fixture
def root(tmp_path) -> Path:
    """An empty studio with a space in its path, like Desktop/Leadcrafters Studio."""
    r = tmp_path / "Leadcrafters Studio"
    (r / "Studio/Assets/brand").mkdir(parents=True)
    shutil.copy(REPO / "Studio/Assets/brand/leadcrafters.tokens.json", r / "Studio/Assets/brand/")
    (r / "config").mkdir()
    shutil.copy(REPO / "config/sources.json", r / "config/")
    return r


@pytest.fixture
def paths(root) -> Paths:
    return Paths(root).ensure()


_cache: dict[str, Path] = {}


def _media(tmp_root: Path, key: str, color: str) -> tuple[Path, Path]:
    """Tiny but fully valid 1080×1920 H.264 reel (10 frames, faststart) and 1080×1920 JPEG cover. Cached per colour."""
    if key not in _cache:
        d = tmp_root / f"_media_{key}"
        d.mkdir(parents=True, exist_ok=True)
        ff = tool("ffmpeg", REPO)
        subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s=1080x1920:r=30:d=0.3333", "-frames:v", "10",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(d / "r.mp4")], check=True)
        subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s=1080x1920", "-frames:v", "1", str(d / "c.jpg")], check=True)
        _cache[key] = d
    return _cache[key] / "r.mp4", _cache[key] / "c.jpg"


@pytest.fixture(scope="session")
def media_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("media")


@pytest.fixture
def make_review(paths, media_dir):
    def make(title="Test Post", version="v01", caption="A clean caption.\n\n#smallbusiness\n", color="black", extra=True) -> Path:
        reel, cover = _media(media_dir, color, color)
        d = paths.review / title / version
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy(reel, d / "01 - Reel.mp4")
        (d / "02 - Caption.txt").write_bytes(caption.encode("utf-8"))
        shutil.copy(cover, d / "03 - Cover.jpg")
        if extra:
            (d / "How to review.txt").write_text("review notes — never exported", "utf-8")
        return d
    return make


def london(y, m, d, hh=12, mm=0, ss=0) -> dt.datetime:
    return dt.datetime(y, m, d, hh, mm, ss, tzinfo=LONDON)
