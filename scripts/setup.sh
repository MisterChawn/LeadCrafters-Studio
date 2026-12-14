#!/usr/bin/env bash
# One-time local setup. No global installs, no sudo, no remote "curl | sh".
#   bash scripts/setup.sh          (re-runnable; only fetches what is missing)
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
need() { command -v "$1" >/dev/null || { echo "Missing $1 — install it first ($2)"; exit 1; }; }
need git "https://git-scm.com"; need node "Node 20+ from nodejs.org"; need uv "https://docs.astral.sh/uv/ (or pipx install uv)"
py() { python3 - "$@"; }
mkdir -p vendor
for name in lemo-opuscar video-shotcraft librosa earshot; do
  url=$(py "$name" <<'P'
import json,sys; print(json.load(open("vendor.lock.json"))["repos"][sys.argv[1]]["url"])
P
); commit=$(py "$name" <<'P'
import json,sys; print(json.load(open("vendor.lock.json"))["repos"][sys.argv[1]]["commit"])
P
)
  if [ ! -d "vendor/$name/.git" ]; then git clone --quiet "$url" "vendor/$name"; fi
  git -C "vendor/$name" fetch --quiet origin "$commit" 2>/dev/null || git -C "vendor/$name" fetch --quiet --tags origin
  git -C "vendor/$name" -c advice.detachedHead=false checkout --quiet "$commit"
  echo "vendor/$name @ $commit"
done
# Lemo Opuscar's node packages (three, playwright), installed into its own folder from its own lockfile
if [ ! -d vendor/lemo-opuscar/node_modules ]; then (cd vendor/lemo-opuscar && npm ci --no-audit --no-fund); fi
# FFmpeg (Linux static build, hash-checked). On macOS/Windows a system ffmpeg is used if tools/ffmpeg is empty.
if [ "$(uname -s)" = "Linux" ] && [ ! -x tools/ffmpeg/ffmpeg ]; then
  url=$(py <<'P'
import json; print(json.load(open("vendor.lock.json"))["ffmpeg"]["linux64"]["url"])
P
); sum=$(py <<'P'
import json; print(json.load(open("vendor.lock.json"))["ffmpeg"]["linux64"]["sha256"])
P
)
  tmp=$(mktemp -d); curl -fsSL "$url" -o "$tmp/ff.tar.xz"
  if echo "$sum  $tmp/ff.tar.xz" | sha256sum -c --quiet - 2>/dev/null; then
    tar -xJf "$tmp/ff.tar.xz" -C "$tmp"; mkdir -p tools/ffmpeg
    cp "$tmp"/ffmpeg-*/bin/ffmpeg "$tmp"/ffmpeg-*/bin/ffprobe tools/ffmpeg/
  elif command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null; then
    # the "latest" build moved on, so its hash no longer matches the pin: never install an unverified binary;
    # use the system FFmpeg instead (6.1 or newer with libx264 is enough: tested) and say so
    echo "FFmpeg: pinned build has changed upstream (hash mismatch), not installing it; using system $(ffmpeg -version | head -1 | cut -d' ' -f1-3)"
  else
    echo "FFmpeg: pinned build has changed upstream (hash mismatch) and there is no system FFmpeg. Install FFmpeg 6.1+ and re-run."; rm -rf "$tmp"; exit 1
  fi
  rm -rf "$tmp"
fi
npm ci --no-audit --no-fund
uv sync --extra dev
echo; echo "Setup done. Next: .venv/bin/lcs doctor"
