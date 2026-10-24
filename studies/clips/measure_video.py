#!/usr/bin/env python3
"""
Every source Vine, measured from the picture's side (NOTES, 2026-10-24,
"The clips, from the picture's side"). One row per clip, to stdout as CSV;
a per-frame track per clip into <tracks>/<clip>.npz for the catalogue.

    studies/clips/measure_video.py <sources> <tracks> <encodes> > clips-video.csv

Each clip is decoded at 224x224, the size the cart shows it (our MPEG-1
encodes are 224x224), and measured frame by frame:

  timing    the gaps between frames: steady or uneven; repeated pictures
            (a frame the same as the one before: stop motion's holds)
  cuts      a frame whose layout has little in common with the one
            before: at 28x28, normalised, the two hardly correlate, and the
            frame changed a lot. Moving the camera keeps the coarse layout;
            a new shot doesn't. The most cuts in any one second too
  flashes   the whole frame's brightness swinging: changes of the mean
            luma of FLASH_STEP or more, from cuts or not; the most in any
            one second. Three flashes a second (six such swings) is where
            the usual guidance for people sensitive to flashing starts.
            A screening, not that guidance's test
  motion    optical flow between frames (Farneback, at 112x112): the
            camera's (the median vector) and the things in the frame
            (what's left); and how much of the frame flows back to where it
            came from (forward and backward flow agreeing): where they
            don't, an interpolator has to invent the in-between
  light     mean luma; the share of pixels crushed to black or blown to
            white; saturation
  detail    SI and TI (ITU-T P.910): the spread of the edges in a frame,
            and of the change between frames; the encoding difficulty
  loop      how far the last frame is from the first, against how far a
            frame usually is from the next; black frames at either end
  borders   rows or columns at the edges that stay dark through the clip

And from our own encode of the clip (<encodes>/<clip>.m1v), its size and
its largest picture.
"""

import csv, json, os, subprocess, sys
import numpy as np
import cv2

SIZE = 224
FLOW = 112
FLASH_STEP = 25.0       # of 255: a jump of the mean luma counted toward a flash
CUT_CORR = 0.5          # coarse-layout correlation below which a frame is a new shot
CUT_DIFF = 10.0         # and the mean |difference| above which
HOLD_DIFF = 0.6         # mean |difference| below which a frame repeats the last
DARK, BRIGHT = 16, 239  # crushed and blown


def probe(path):
    out = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,codec_name,pix_fmt,bit_rate,color_range,color_space,color_primaries,"
         "color_transfer:packet=pts_time", "-of", "json", path],
        capture_output=True, text=True, check=True).stdout)
    s = out["streams"][0]
    t = np.array(sorted(float(p["pts_time"]) for p in out["packets"] if "pts_time" in p))
    return s, t


def frames(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={SIZE}:{SIZE}:flags=area",
                          "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, SIZE, SIZE, 3)


def encode_stats(m1v):
    if not os.path.exists(m1v):
        return None, None
    data = open(m1v, "rb").read()
    starts = []
    i = data.find(b"\x00\x00\x01\x00")
    while i >= 0:
        starts.append(i)
        i = data.find(b"\x00\x00\x01\x00", i + 4)
    starts.append(len(data))
    sizes = np.diff(starts)
    return len(data) / 1024, (sizes.max() / 1024 if len(sizes) else None)


def measure(path, m1v):
    s, t = probe(path)
    rgb = frames(path)
    n = len(rgb)
    gaps = np.diff(t)
    fps = (len(t) - 1) / (t[-1] - t[0]) if len(t) > 1 else 0.0
    luma = (rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114).astype(np.float32)
    hsv = np.stack([cv2.cvtColor(f, cv2.COLOR_RGB2HSV) for f in rgb])
    sat = hsv[..., 1].reshape(n, -1).mean(axis=1) / 255.0
    coarse = []
    for f in luma:
        c = cv2.resize(f, (28, 28), interpolation=cv2.INTER_AREA)
        coarse.append((c - c.mean()) / max(c.std(), 1.0))

    ymean = luma.reshape(n, -1).mean(axis=1)
    diff = np.abs(np.diff(luma, axis=0)).reshape(n - 1, -1).mean(axis=1)
    corr = np.array([float((coarse[i] * coarse[i + 1]).mean()) for i in range(n - 1)])
    cut = (corr < CUT_CORR) & (diff > CUT_DIFF)
    hold = diff < HOLD_DIFF

    # Flashes: big swings of the whole frame's brightness, the most in any
    # one second of the clip's own time.
    dy = np.diff(ymean)
    swing = np.abs(dy) >= FLASH_STEP
    ft = t[1:n] if len(t) >= n else np.arange(1, n) / max(fps, 1)
    def most_in_1s(events):
        most = 0
        for i in range(len(ft)):
            if events[i]:
                most = max(most, int(events[(ft >= ft[i]) & (ft < ft[i] + 1.0)].sum()))
        return most
    swings_max_1s = most_in_1s(swing)
    cuts_max_1s = most_in_1s(cut)

    # SI and TI (P.910), on the luma at 224x224.
    si = np.array([np.std(np.hypot(cv2.Sobel(f, cv2.CV_32F, 1, 0), cv2.Sobel(f, cv2.CV_32F, 0, 1))) for f in luma])
    ti = np.array([np.std(luma[i + 1] - luma[i]) for i in range(n - 1)])

    # Motion, between frames that are neither cuts nor holds.
    small = [cv2.resize(f, (FLOW, FLOW), interpolation=cv2.INTER_AREA).astype(np.uint8) for f in luma]
    cam, local, disagree = [], [], []
    for i in range(n - 1):
        if cut[i] or hold[i]:
            continue
        a, b = small[i], small[i + 1]
        fw = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 13, 3, 5, 1.1, 0)
        bw = cv2.calcOpticalFlowFarneback(b, a, None, 0.5, 3, 13, 3, 5, 1.1, 0)
        med = np.median(fw.reshape(-1, 2), axis=0)
        cam.append(float(np.hypot(*med)) * SIZE / FLOW)
        local.append(float(np.linalg.norm(fw - med, axis=2).mean()) * SIZE / FLOW)
        # Where does each pixel's forward flow land, and does the backward
        # flow there bring it back?
        gy, gx = np.mgrid[0:FLOW, 0:FLOW].astype(np.float32)
        mx, my = gx + fw[..., 0], gy + fw[..., 1]
        back = cv2.remap(bw, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        err = np.linalg.norm(fw + back, axis=2)
        disagree.append(float((err > 1.0).mean()))
    cam, local, disagree = np.array(cam or [0.0]), np.array(local or [0.0]), np.array(disagree or [0.0])

    # The video's own loop, and black at its ends.
    loop_jump = float(np.abs(luma[-1] - luma[0]).mean() / max(np.median(diff[~hold]) if (~hold).any() else 1.0, 0.5))
    black = ymean < 18
    black_start = int(np.argmax(~black)) if (~black).any() else n
    black_end = int(np.argmax(~black[::-1])) if (~black).any() else n

    # Borders: edge rows and columns dark in nearly every frame.
    col = (luma.mean(axis=1) < 20).mean(axis=0)     # per column, the share of frames dark
    row = (luma.mean(axis=2) < 20).mean(axis=0)
    def edge(v):
        k = 0
        while k < len(v) // 4 and v[k] > 0.95:
            k += 1
        return k
    border = max(edge(col), edge(col[::-1]), edge(row), edge(row[::-1]))

    kb, largest = encode_stats(m1v)
    track = dict(t=t[:n], ymean=ymean, sat=sat, diff=diff, corr=corr, si=si, ti=ti)
    row = dict(
        width=s["width"], height=s["height"], bitrate_kbps=round(int(s.get("bit_rate", 0)) / 1000),
        color=f'{s.get("color_range", "?")}/{s.get("color_space", "?")}',
        frames=n, seconds=round(float(t[-1] - t[0] + (np.median(gaps) if len(gaps) else 0)), 2),
        fps=round(fps, 3), uneven=round(float(np.std(gaps) / np.mean(gaps)), 3) if len(gaps) else 0,
        holds=int(hold.sum()), cuts=int(cut.sum()), cuts_max_1s=cuts_max_1s,
        flash_swings_1s=swings_max_1s,
        cam_px=round(float(np.median(cam)), 2), cam_p90=round(float(np.percentile(cam, 90)), 2),
        local_px=round(float(np.median(local)), 2), local_p90=round(float(np.percentile(local, 90)), 2),
        disagree=round(float(np.median(disagree)), 3), disagree_p90=round(float(np.percentile(disagree, 90)), 3),
        luma=round(float(ymean.mean()), 1),
        crushed=round(float((luma < DARK).mean()), 3), blown=round(float((luma > BRIGHT).mean()), 3),
        sat=round(float(sat.mean()), 3),
        si=round(float(si.max()), 1), si_med=round(float(np.median(si)), 1),
        ti=round(float(ti.max()), 1), ti_med=round(float(np.median(ti)), 1),
        loop_jump=round(loop_jump, 2), black_start=black_start, black_end=black_end, border_px=border,
        m1v_kb=round(kb, 1) if kb else "", m1v_largest_kb=round(largest, 2) if largest else "",
    )
    return row, track


def main():
    sources, tracks, encodes = sys.argv[1:4]
    os.makedirs(tracks, exist_ok=True)
    names = sorted(f[:-4] for f in os.listdir(sources) if f.endswith(".mp4"))
    w = None
    for k, name in enumerate(names):
        row, track = measure(os.path.join(sources, name + ".mp4"), os.path.join(encodes, name + ".m1v"))
        np.savez_compressed(os.path.join(tracks, name + ".npz"), **track)
        row = {"clip": name, **row}
        if w is None:
            w = csv.DictWriter(sys.stdout, fieldnames=list(row))
            w.writeheader()
        w.writerow(row)
        sys.stdout.flush()
        print(f"[{k + 1}/{len(names)}] {name}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
