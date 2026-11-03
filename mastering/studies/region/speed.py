# How evenly each version moves, as a 50 Hz TV shows it: for every new
# picture, the optical flow from the picture before it, divided by the
# vblanks between them: the speed the eye sees. Smooth motion: an even line.
import sys, csv
import cv2, numpy as np
def frames(path):
    cap = cv2.VideoCapture(path)
    while True:
        ok, f = cap.read()
        if not ok:
            return
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        yield cv2.resize(g[60:, :], (180, 150), interpolation=cv2.INTER_AREA)   # below the label
def speeds(path):
    out, prev, gap = [], None, 0
    for i, g in enumerate(frames(path)):
        gap += 1
        if prev is not None:
            if np.abs(g.astype(np.int16) - prev.astype(np.int16)).mean() < 0.3:
                continue                    # the same picture held: no new step
            flow = cv2.calcOpticalFlowFarneback(prev, g, None, 0.5, 3, 15, 3, 5, 1.2, 0)
            mag = float(np.median(np.linalg.norm(flow, axis=2)))
            out.append((i / 50.0, mag / gap))
        prev, gap = g, 0
    return out
clip = sys.argv[1]
w = csv.writer(open(f"look/{clip}.speed.csv", "w"))
w.writerow(["method", "t", "px_per_vblank"])
for m in ("today", "drop", "blend", "motion"):
    s = speeds(f"out/{clip}.{m}.mp4")
    v = np.array([x[1] for x in s])
    mid = v[(v > np.percentile(v, 10)) & (v < np.percentile(v, 95))]
    jumps = np.abs(np.diff(v)) / np.maximum(v[1:], 1e-3)
    print(f"{clip} {m:6s}: {len(s)} steps, speed median {np.median(v):.2f} px/vblank, "
          f"step-to-step change median {np.median(jumps)*100:.0f}%")
    for t, x in s:
        w.writerow([m, round(t, 3), round(x, 3)])
