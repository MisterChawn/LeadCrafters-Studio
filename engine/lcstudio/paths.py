"""Where everything lives. The studio root is the folder that holds pyproject.toml and engine/lcstudio
(Desktop/Leadcrafters Studio on Sam's computer). Paths may contain spaces; nothing here shells out."""
from __future__ import annotations

import os
import shutil
from pathlib import Path


def find_root(start: Path | None = None) -> Path:
    env = os.environ.get("LCS_ROOT")
    if env:
        return Path(env).resolve()
    p = (start or Path(__file__)).resolve()
    for cand in [p, *p.parents]:
        if (cand / "pyproject.toml").exists() and (cand / "engine" / "lcstudio").is_dir():
            return cand
    raise RuntimeError("Could not find the Leadcrafters Studio folder (no pyproject.toml + engine/lcstudio above this file). Set LCS_ROOT.")


class Paths:
    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else find_root()
        r = self.root
        self.latest = r / "Latest Content"
        self.review = r / "For Review"
        self.studio = r / "Studio"
        self.assets = self.studio / "Assets"
        self.projects = self.studio / "Projects"
        self.research = self.studio / "Research"
        self.reports = self.studio / "Reports"
        self.data = self.studio / "Data"
        self.db = self.data / "studio.sqlite3"
        self.staging = self.data / "staging"          # same volume as Latest Content: rename is atomic
        self.vendor = r / "vendor"
        self.tools = r / "tools"

    def ensure(self) -> "Paths":
        for d in (self.latest, self.review, self.assets, self.projects, self.research, self.reports, self.data, self.staging):
            d.mkdir(parents=True, exist_ok=True)
        return self


def tool(name: str, root: Path | None = None) -> str:
    """Project-local FFmpeg first (tools/ffmpeg), then PATH."""
    try:
        base = Path(root) if root else find_root()
        exe = base / "tools" / "ffmpeg" / (name + (".exe" if os.name == "nt" else ""))
        if exe.exists():
            return str(exe)
    except RuntimeError:
        pass
    found = shutil.which(name)
    if not found:
        raise FileNotFoundError(f"{name} not found: run `lcs setup` (it fetches a project-local FFmpeg) or install FFmpeg")
    return found
