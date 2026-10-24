# For each source clip: its average frame rate, how unevenly its frames are
# spaced (variable rate), and how much the picture changes frame to frame
# (motion and flicker), from a small grey copy.
import csv, json, os, subprocess, sys
import numpy as np
SRC = "/mnt/user-data/uploads/alex-vines/source/output/video/high"
out = csv.writer(open(sys.argv[1], "w"))
out.writerow(["clip", "fps", "frames", "dur_jitter", "motion_mean", "motion_p90", "motion_cv"])
for name in sorted(os.listdir(SRC)):
    if not name.endswith(".mp4"):
        continue
    p = os.path.join(SRC, name)
    pk = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "packet=pts_time", "-of", "json", p], capture_output=True, text=True).stdout)
    t = sorted(float(x["pts_time"]) for x in pk["packets"] if "pts_time" in x)
    d = np.diff(t)
    fps = (len(t) - 1) / (t[-1] - t[0]) if len(t) > 1 else 0
    jitter = float(np.std(d) / np.mean(d)) if len(d) else 0
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-vf", "scale=96:96,format=gray",
        "-fps_mode", "passthrough", "-f", "rawvideo", "-"], capture_output=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, 96 * 96).astype(np.float32)
    m = np.abs(np.diff(f, axis=0)).mean(axis=1)
    out.writerow([name[:-4], round(fps, 3), len(t), round(jitter, 3), round(float(m.mean()), 2),
                  round(float(np.percentile(m, 90)), 2), round(float(m.std() / max(m.mean(), 1e-6)), 2)])
