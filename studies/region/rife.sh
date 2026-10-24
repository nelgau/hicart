#!/usr/bin/env bash
# One constant-rate clip to 25 fps with RIFE (v4.6, on the CPU through the
# software Vulkan driver), made into a 50 fps file like the others, and a
# side-by-side of ffmpeg's motion interpolation and RIFE's.
set -euo pipefail
clip=$1
R=/tmp/claude-0/-home-claude/6c60360c-2ea2-57b7-a392-2aef6eaeebf5/scratchpad/rife-dl/rife-ncnn-vulkan-20221029-ubuntu
here=/tmp/claude-0/-home-claude/6c60360c-2ea2-57b7-a392-2aef6eaeebf5/scratchpad/region
W=$here/rife/$clip
src=/mnt/user-data/uploads/alex-vines/source/output/video/high/$clip.mp4
font=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf
if [ ! -d "$W/out" ] || [ -z "$(ls -A "$W/out" 2>/dev/null)" ]; then
    rm -rf "$W"; mkdir -p "$W/in" "$W/out"
    ffmpeg -v error -i "$src" -vf scale=360:360:flags=lanczos -fps_mode passthrough "$W/in/%08d.png"
    N=$(ls "$W/in" | wc -l); n=$(( (N*25 + 15)/30 ))
    (cd "$R" && ./rife-ncnn-vulkan -i "$W/in" -o "$W/out" -n $n -m rife-v4.6 -j 2:4:2 >/dev/null 2>&1)
    got=$(ls "$W/out" | wc -l)
    [ "$got" -eq "$n" ] || { echo "$clip: RIFE wrote $got of $n frames" >&2; exit 1; }
fi
ffmpeg -v error -y -framerate 25 -i "$W/out/%08d.png" \
  -vf "fps=50,drawtext=fontfile=$font:text='RIFE to 25':x=10:y=10:fontsize=22:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=6" \
  -c:v libx264 -preset slow -crf 16 -pix_fmt yuv420p -an "$here/out/$clip.rife.mp4"
ffmpeg -v error -y -i "$here/out/$clip.motion.mp4" -i "$here/out/$clip.rife.mp4" -i "$src" \
  -filter_complex "[0:v][1:v]hstack=inputs=2:shortest=1[v]" -map "[v]" -map 2:a? \
  -c:v libx264 -preset slow -crf 16 -pix_fmt yuv420p -c:a aac -b:a 160k -shortest "$here/out/$clip.motion-vs-rife.mp4"
echo "$clip rife done"
