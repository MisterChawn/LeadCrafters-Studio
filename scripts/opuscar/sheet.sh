#!/bin/bash
# sheet.sh <dir> : tiles t_*.jpg in time order, 8 per row, with the time burned in
cd $1; L=list.txt; : > $L; for f in $(ls t_*.jpg | sort -t_ -k2 -g); do echo "file '$PWD/$f'" >> $L; done; N=$(wc -l < $L); R=$(( (N+7)/8 ))
i=0; for f in $(ls t_*.jpg | sort -t_ -k2 -g); do $(cd "$(dirname "$0")/../.." && pwd)/tools/ffmpeg/ffmpeg -loglevel error -y -i $f -vf "scale=270:480,drawbox=0:0:80:26:black@1:t=fill,drawtext=text='${f:2:-4}':x=4:y=4:fontsize=20:fontcolor=yellow" s_$(printf %03d $i).png; i=$((i+1)); done
$(cd "$(dirname "$0")/../.." && pwd)/tools/ffmpeg/ffmpeg -loglevel error -y -i s_%03d.png -vf "tile=8x$R:color=black" -frames:v 1 sheet.jpg; rm -f s_*.png; echo sheet $N
