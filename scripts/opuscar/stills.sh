#!/bin/bash
# stills.sh <project dir> <out dir> <times...>  → out/sheet.jpg (8 per row, 270x480 each, sorted by time)
P=$1; O=$2; shift 2; rm -rf $O; mkdir -p $O; cd $(cd "$(dirname "$0")/../.." && pwd)/vendor/lemo-opuscar
timeout 900 node core/render/still.mjs $P "$@" --size 1080x1920 --out $O 2>&1 | grep -iE "pageerror|error" | head -5
cd $O; FILES=$(ls t_*.jpg | sort -t_ -k2 -g); N=$(echo $FILES | wc -w); [ $N -eq 0 ] && exit 1
$(cd "$(dirname "$0")/../.." && pwd)/.venv/bin/python - $N $FILES <<'PY'
import sys; from PIL import Image, ImageDraw
n=int(sys.argv[1]); fs=sys.argv[2:]; cols=8; rows=(n+cols-1)//cols
sh=Image.new('RGB',(cols*270,rows*480),'black'); d=ImageDraw.Draw(sh)
for i,f in enumerate(fs):
    im=Image.open(f).resize((270,480)); x,y=(i%cols)*270,(i//cols)*480; sh.paste(im,(x,y)); d.rectangle([x,y,x+70,y+22],fill='black'); d.text((x+4,y+4),f[2:-4],fill='yellow')
sh.save('sheet.jpg',quality=88)
PY
echo done $N
