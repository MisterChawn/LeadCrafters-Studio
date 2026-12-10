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
# Lemo Opuscar core deps, installed into its own folder by its own script (local venv + node_modules only)
if [ ! -d vendor/lemo-opuscar/node_modules ]; then (cd vendor/lemo-opuscar && LEMO_OPUSCAR_HOME="$ROOT/vendor/lemo-opuscar" bash setup.sh deps); fi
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
  echo "$sum  $tmp/ff.tar.xz" | sha256sum -c - || { echo "FFmpeg hash mismatch — not installing"; exit 1; }
  tar -xJf "$tmp/ff.tar.xz" -C "$tmp"; mkdir -p tools/ffmpeg
  cp "$tmp"/ffmpeg-*/bin/ffmpeg "$tmp"/ffmpeg-*/bin/ffprobe tools/ffmpeg/; rm -rf "$tmp"
fi
npm ci --no-audit --no-fund
uv sync --extra dev
echo; echo "Setup done. Next: .venv/bin/lcs doctor"
