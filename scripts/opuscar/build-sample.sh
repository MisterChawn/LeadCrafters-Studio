#!/bin/bash
# build-sample.sh <sample dir> <release name> <evsync keys json>
set -e
R=$(cd "$(dirname "$0")/../.." && pwd); P=$R/Studio/Projects/$1; L=$R/vendor/lemo-opuscar; cd $L
node core/render/events.mjs $P --size 1080x1920 --out $P/out/events.json 2>&1 | tail -1
$R/.venv/bin/python -I $P/audio/mix.py $P/out/events.json $P/out/mix.wav
LIB=$L node $P/tools/safecheck.mjs 0.05 2>/dev/null | python3 -c "import json,sys; d=json.load(sys.stdin); print('safecheck:', d['violations'] or 'PASS')"
node core/render/readcheck.mjs $P --size 1080x1920 --step 0.05 2>&1 | grep -E "^(OK|BAD)" > $P/out/readcheck.txt || true; echo "readcheck: $(grep -c ^BAD $P/out/readcheck.txt) BAD"
rm -f $P/out/video.mp4; node core/render/video.mjs $P --fps 30 --workers 2 --size 1080x1920 --out $P/out/video.mp4 2>&1 | tail -1
cd $R; mkdir -p $P/releases/$2
.venv/bin/python -c "
from lcstudio.master import master; from pathlib import Path
P=Path('$P'); r=master(P/'out/video.mp4', P/'out/mix.wav', P/'releases/$2/master.mp4', log=P/'releases/$2/master.json'); print('master', r.get('audio'), r['loudness_ok'])
master(P/'out/video.mp4', None, P/'releases/$2/master-muted.mp4')"
cp $P/out/readcheck.txt $P/releases/$2/
.venv/bin/lcs inspect $P/releases/$2/master.mp4 2>&1 | grep -E "PASS|FAIL"
.venv/bin/python -I $R/scripts/opuscar/evsync.py $P/releases/$2/master.mp4 $P/out/events.json $P/audio/sfx "$3" 2>/dev/null | tail -1
