#!/usr/bin/env bash
# One clip to 25 fps four ways, each made into a 50 fps file (each 25 fps
# frame shown twice, as a 50 Hz TV shows it), at 360x360, with a label:
#   today   the source shown on a 50 Hz TV as is: each vblank shows the
#           frame due then (30 fps: frames held 2, 2, 1 vblanks)
#   drop    25 fps by keeping the nearest frame (from 30: one in six dropped)
#   blend   25 fps by blending the two nearest frames (ffmpeg framerate)
#   motion  25 fps by motion-compensated interpolation (ffmpeg minterpolate)
set -euo pipefail
clip=$1; src=/mnt/user-data/uploads/alex-vines/source/output/video/high/$clip.mp4
out=${2:-out}; mkdir -p "$out"
font=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf
label() { echo "drawtext=fontfile=$font:text='$1':x=10:y=10:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=6"; }
common="scale=360:360:flags=lanczos"
enc="-c:v libx264 -preset slow -crf 16 -pix_fmt yuv420p -an"
ffmpeg -v error -y -i "$src" -vf "fps=50,$common,$(label 'today (as is on 50 Hz)')" $enc "$out/$clip.today.mp4"
ffmpeg -v error -y -i "$src" -vf "fps=25,fps=50,$common,$(label 'drop to 25')" $enc "$out/$clip.drop.mp4"
ffmpeg -v error -y -i "$src" -vf "framerate=fps=25,fps=50,$common,$(label 'blend to 25')" $enc "$out/$clip.blend.mp4"
ffmpeg -v error -y -i "$src" -vf "minterpolate=fps=25:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1,fps=50,$common,$(label 'motion to 25')" $enc "$out/$clip.motion.mp4"
# The four in a 2x2 grid, with the clip's own sound.
ffmpeg -v error -y -i "$out/$clip.today.mp4" -i "$out/$clip.drop.mp4" -i "$out/$clip.blend.mp4" -i "$out/$clip.motion.mp4" -i "$src" \
  -filter_complex "[0:v][1:v][2:v][3:v]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0:shortest=1[v]" \
  -map "[v]" -map 4:a? -c:v libx264 -preset slow -crf 16 -pix_fmt yuv420p -c:a aac -b:a 160k -shortest "$out/$clip.grid.mp4"
echo "$clip done"
