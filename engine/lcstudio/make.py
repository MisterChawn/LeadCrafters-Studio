"""The dashboard's "Make" tab: pick a Lemo Opuscar style, an Earshot sound kit, write the hook/script/shots, attach content,
see a rough storyboard, and save a build request for the department.

Requests are saved under Private/requests/<slug>/ (git-ignored: they can hold client names and client files). Nothing is
rendered, posted or sent from here; the department builds from the saved request when Sam asks it to.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import subprocess
from pathlib import Path

from .paths import Paths

# Earshot sounds (catalogue names) grouped into kits Sam can audition. All are made offline by Earshot, no network.
KITS = [
    {"id": "clean-app", "name": "Clean app", "says": "Soft taps, switches and a gentle confirm. Suits app demos and screen recordings.",
     "sounds": ["tap/tone", "toggle/up", "click/trackpad", "notify/lift", "success/fifth", "whoosh/stick"]},
    {"id": "desk-paper", "name": "Desk & paper", "says": "Pages, pens and wooden ticks. Warm and tactile, suits explainers and quotes.",
     "sounds": ["page/turn", "tick/wood", "pen/ballpoint", "stapler/desk", "knock/hollow", "paper/rip"]},
    {"id": "typing", "name": "Typing & messages", "says": "Keys, clicks and message chimes. Suits enquiry and chat scenes.",
     "sounds": ["keyboard/laptop", "keyboard/mechanical", "click/mouse", "notify/pair", "notify/single"]},
    {"id": "punchy", "name": "Punchy", "says": "Bigger whooshes and landings for fast cuts and reveals. Use sparingly.",
     "sounds": ["whoosh/heavy", "whip/swish", "land/concrete", "camera/shutter", "success/rise"]},
    {"id": "soft-glass", "name": "Soft & bright", "says": "Glass taps, soft pops and a small flourish. Light and friendly.",
     "sounds": ["glass/tap", "pop/mouth", "bubblewrap/pop", "tick/glass", "success/triad"]},
    {"id": "silent", "name": "Silent (captions only)", "says": "No effects. For feeds that autoplay muted; the captions carry it.", "sounds": []},
]
ALLOWED_SOUNDS = {s for k in KITS for s in k["sounds"]}

FORMATS = {"reel": "Reel 9:16 (1080×1920)", "square": "Square 1:1 (1080×1080)", "landscape": "Landscape 16:9 (1920×1080)"}
LABELS = ("Concept demo", "Workflow demo")
UPLOAD_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".mp4", ".mov", ".m4v", ".webm", ".wav", ".mp3", ".m4a", ".pdf", ".svg", ".txt"}
UPLOAD_MAX = 1024 ** 3  # 1 GB a file

HYPE = ["game-changer", "game changer", "unlock", "skyrocket", "revolutionary", "insane", "mind-blowing", "10x", "crush it", "guaranteed"]
INTERNAL = ["targeting", "audience", "bid", "exclusion", "cpl", "cost per lead", "lead routing", "ad account", "ad set", "budget",
            "threshold", "supplier cost", "prompt"]
PHONE = re.compile(r"(?:\+44\s?7\d{3}|\b07\d{3})\s?\d{3}\s?\d{3}\b|(?:\+44\s?|\b0)(?:\d\s?){9,10}\b")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")


def lemo_root(p: Paths) -> Path:
    return p.root / "vendor" / "lemo-opuscar"


def styles(p: Paths) -> list[dict]:
    out = []
    try:
        films = json.loads((lemo_root(p) / "styleboard" / "films_repo.json").read_text("utf-8"))["films"]
    except (OSError, ValueError, KeyError):
        films = {}
    for f in sorted((lemo_root(p) / "styles").glob("*/style.json")):
        try:
            s = json.loads(f.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        d = f.parent
        if d.name.startswith("_"):
            continue
        out.append({"slug": d.name, "num": s.get("num", ""), "name": s.get("en", d.name), "category": s.get("category_en", "Other"),
                    "line": s.get("line", ""), "film": s.get("film", ""), "uses": s.get("uses", []), "dur": s.get("dur"),
                    "poster": (d / "poster.jpg").exists(), "film": d.name in films,
                    "stills": sorted(x.name for x in (d / "demo" / "stills").glob("*.jpg"))})
    return sorted(out, key=lambda s: s["num"])


def read_need(text: str) -> float:
    """Seconds a line needs on screen (same rule as the read check: chars/15 + 1.5 s, at least 1.5 s)."""
    return max(1.5, len(text.strip()) / 15 + 1.5) if text.strip() else 0.0


def check(req: dict) -> dict:
    """Blockers stop a save (private details on screen, missing essentials); warnings are shown but allowed."""
    blockers, warnings = [], []
    shots = req.get("shots") or []
    on_screen = [("Hook", req.get("hook", ""))] + [(f"Script line {i + 1}", l) for i, l in enumerate(req.get("script") or [])] \
        + [(f"Shot {i + 1} text", s.get("text", "")) for i, s in enumerate(shots)]
    for where, t in on_screen:
        if PHONE.search(t or ""):
            blockers.append(f"{where} has a phone number. Real numbers never go on screen.")
        if EMAIL.search(t or ""):
            blockers.append(f"{where} has an email address. Real addresses never go on screen.")
        low = (t or "").lower()
        for w in HYPE:
            if w in low:
                warnings.append(f"{where} uses “{w}”. House style avoids hype words.")
        for w in INTERNAL:
            if re.search(rf"\b{re.escape(w)}\b", low):
                warnings.append(f"{where} mentions “{w}”. Keep internal tactics and numbers out of public videos.")
    if not req.get("style"):
        blockers.append("Pick a style first.")
    if not (req.get("title") or "").strip():
        blockers.append("Give it a title.")
    if not (req.get("hook") or "").strip():
        blockers.append("Write the hook (the first line people see).")
    if len((req.get("hook") or "").split()) > 9:
        warnings.append("The hook is over 9 words. Short hooks stop the scroll better.")
    if req.get("label") == "Workflow demo" and not req.get("live_confirmed"):
        blockers.append("“Workflow demo” needs you to confirm the feature is live for a real client. Otherwise use “Concept demo”.")
    need = read_need(req.get("hook", "")) + sum(read_need(l) for l in req.get("script") or []) \
        + sum(max(read_need(s.get("text", "")), float(s.get("secs") or 0)) for s in shots) + 3.0  # + end card
    target = float(req.get("length") or 30)
    if need > target + 0.5:
        warnings.append(f"The words need about {need:.0f} s to read comfortably but the length is {target:.0f} s. "
                        "Cut some words or make it longer.")
    return {"blockers": blockers, "warnings": warnings, "est_secs": round(need, 1)}


def slugify(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:60] or "request"


def save_request(p: Paths, req: dict) -> dict:
    res = check(req)
    if res["blockers"]:
        raise ValueError(" ".join(res["blockers"]))
    if req.get("format") not in FORMATS:
        raise ValueError("Unknown format.")
    if req.get("label") not in LABELS:
        raise ValueError("Unknown label.")
    known = {s["slug"] for s in styles(p)}
    if req["style"] not in known:
        raise ValueError("Unknown style.")
    kit = next((k for k in KITS if k["id"] == req.get("kit")), KITS[0])
    base = slugify(req["title"])
    root = p.root / "Private" / "requests"
    d = root / base
    n = 2
    while (d / "request.json").exists():
        d = root / f"{base}-{n}"
        n += 1
    (d / "inbox").mkdir(parents=True, exist_ok=True)
    clean = {
        "schema": "MakeRequest/v1",
        "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "title": req["title"].strip(), "for": (req.get("for") or "LeadCrafters").strip(),
        "style": req["style"], "format": req["format"], "length_secs": float(req.get("length") or 30),
        "sound_kit": kit["id"], "sounds": kit["sounds"], "music": bool(req.get("music")),
        "label": req["label"], "live_confirmed": bool(req.get("live_confirmed")),
        "hook": req["hook"].strip(), "script": [l.strip() for l in req.get("script") or [] if l.strip()],
        "shots": [{"what": (s.get("what") or "").strip(), "text": (s.get("text") or "").strip(), "use": (s.get("use") or "").strip(),
                   "secs": float(s.get("secs") or 0)} for s in req.get("shots") or [] if (s.get("what") or s.get("text"))],
        "end_card": (req.get("end_card") or "").strip(), "notes": (req.get("notes") or "").strip(),
        "checks": res,
        "rules": "Build in the chosen Opuscar style (no plain fades substituted); Earshot effects placed on exact samples; "
                 "honesty label on screen; mock screens say 'Sample business'; one round of changes from Sam's notes; "
                 "nothing posted or sent; only Sam approves.",
    }
    f = d / "request.json"
    f.write_text(json.dumps(clean, indent=2, ensure_ascii=False), "utf-8")
    rel = f.relative_to(p.root).as_posix()
    return {"saved": rel, "slug": d.name, "inbox": (d / "inbox").relative_to(p.root).as_posix(),
            "next": f'Open Claude in the studio folder (run `claude`) and say: "Build the request in {rel}"', **res}


def demo_film(p: Paths, slug: str) -> Path:
    """The style's finished demo film (with its music), downloaded once from Opuscar's public films site and checked
    against the size and SHA-256 pinned in the library (styleboard/films_repo.json). Free; no account; cached locally."""
    import urllib.request
    lst = json.loads((lemo_root(p) / "styleboard" / "films_repo.json").read_text("utf-8"))
    meta = lst["films"].get(slug)
    if not re.fullmatch(r"[a-z0-9-]{1,64}", slug or "") or not meta:
        raise ValueError("no demo film for that style")
    cache = p.data / "runtime" / "films"
    cache.mkdir(parents=True, exist_ok=True)
    f = cache / f"{slug}.mp4"
    if f.exists() and f.stat().st_size == meta["bytes"]:
        return f
    url = lst["base"].rstrip("/") + f"/{slug}.mp4"
    if not url.startswith("https://"):
        raise ValueError("films list has a non-https address")
    tmp = f.with_suffix(".part")
    h = hashlib.sha256()
    try:
        with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as out:
            while chunk := r.read(1 << 20):
                h.update(chunk)
                out.write(chunk)
                if out.tell() > meta["bytes"]:
                    raise RuntimeError("demo film is larger than expected")
    except OSError as e:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Couldn't download the demo film ({e}). Check the internet connection.") from e
    if h.hexdigest() != meta["sha256"]:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("The downloaded demo film didn't match its checksum, so it wasn't kept.")
    tmp.replace(f)
    return f


def safe_upload_name(name: str) -> str:
    name = Path(name.replace("\\", "/")).name
    stem, ext = Path(name).stem, Path(name).suffix.lower()
    if ext not in UPLOAD_EXT:
        raise ValueError(f"{ext or 'that file type'} isn't accepted. Use images, videos, audio, PDF or text.")
    stem = re.sub(r"[^A-Za-z0-9 ._-]+", "", stem).strip(" .")[:80] or "file"
    return stem + ext


def request_dir(p: Paths, slug: str) -> Path:
    if not re.fullmatch(r"[a-z0-9-]{1,64}", slug or ""):
        raise ValueError("bad request id")
    d = p.root / "Private" / "requests" / slug
    if not (d / "request.json").exists():
        raise ValueError("no such request")
    return d


def sound_file(p: Paths, name: str) -> Path:
    """Make (once) and cache an Earshot preview of one catalogue sound."""
    if name not in ALLOWED_SOUNDS:
        raise ValueError("unknown sound")
    from .integrations import _earshot_bin
    cache = p.data / "runtime" / "sounds"
    cache.mkdir(parents=True, exist_ok=True)
    f = cache / (name.replace("/", "__") + ".wav")
    if not f.exists():
        r = subprocess.run([_earshot_bin(p), "make", name.replace("/", " "), "--sound", name, "--seed", "7", "--mono", "-o", str(f)],
                           capture_output=True, text=True, timeout=180)
        if r.returncode != 0 or not f.exists():
            raise RuntimeError("Earshot could not make that sound: " + (r.stderr or r.stdout)[-300:])
    return f
