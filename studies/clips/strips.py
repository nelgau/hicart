#!/usr/bin/env python3
"""
Six frames of every clip, evenly through it, in a strip: for looking at
the clips and for the catalogue.

    studies/clips/strips.py <sources> <out> [height]
"""
import json, os, subprocess, sys

sources, out = sys.argv[1:3]
h = int(sys.argv[3]) if len(sys.argv) > 3 else 96
os.makedirs(out, exist_ok=True)
for f in sorted(os.listdir(sources)):
    if not f.endswith(".mp4"):
        continue
    p = os.path.join(sources, f)
    n = int(json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
        "-show_entries", "stream=nb_read_packets", "-of", "json", p], capture_output=True, text=True).stdout)
        ["streams"][0]["nb_read_packets"])
    picks = [round((k + 0.5) * n / 6) for k in range(6)]
    sel = "+".join(f"eq(n\\,{i})" for i in picks)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", p, "-vf", f"select='{sel}',scale={h}:{h}:flags=area,tile=6x1",
                    "-frames:v", "1", "-fps_mode", "passthrough", "-q:v", "4", os.path.join(out, f[:-4] + ".jpg")], check=True)
