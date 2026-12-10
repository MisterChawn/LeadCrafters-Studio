#!/bin/sh
# One command: Booked While You Work (LeadCrafters concept demo), 1080×1920, 30 fps, 26 s.
# Steps: score → events → camera speed → foley → mix → picture → master (−14 LUFS) → reading-time check.
# Needs the Lemo Opuscar library (LIB) with node_modules, ffmpeg on PATH, and the studio's Python venv.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
LIB=${LIB:-$ROOT/vendor/lemo-opuscar}; export LIB
PY=${PY:-$ROOT/.venv/bin/python}
N=${N:-12}                     # motion-blur sub-frames per output frame (software WebGL: 12 keeps each frame under the 30 s screenshot timeout)
mkdir -p "$HERE/out"
cd "$LIB"
"$PY" -I "$HERE/audio/compose.py"
node core/render/events.mjs "$HERE" --size 1080x1920 --out "$HERE/out/events.json"
node "$HERE/tools/camspeed.mjs" "$HERE/out/camspeed.json"
"$PY" -I "$HERE/audio/foley.py" "$HERE/out/events.json" "$HERE/out/camspeed.json" "$HERE/music/harmony.json" "$HERE/out/sfx.wav"
"$PY" -I "$HERE/audio/mix.py" "$HERE/music/score.wav" "$HERE/out/sfx.wav" "$HERE/audio/booking-click.wav" "$HERE/out/mix.wav"
node core/render/video.mjs "$HERE" --fps 30 --workers 3 --size 1080x1920 --q n=$N --out "$HERE/out/video.mp4"
sh core/render/mux.sh "$HERE/out/video.mp4" "$HERE/out/mix.wav" "$HERE/out/booked-while-you-work.mp4" 30 0
node core/render/readcheck.mjs "$HERE" --size 1080x1920 --q n=1 --step 0.1 > "$HERE/out/readcheck.txt" && echo "readcheck ok" || { tail -20 "$HERE/out/readcheck.txt"; exit 1; }
echo "done: $HERE/out/booked-while-you-work.mp4"
