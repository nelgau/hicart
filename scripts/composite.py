# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""One line of composite video, measured: the color bars' brightness, color
strength and hue, against the standards, from a scope's capture. No TV, no
capture adapter in between (NOTES, "PAL's color, measured").

    uv run scripts/composite.py FILE.csv ntsc|pal [FILE.csv ntsc|pal ...]

The capture: the color bars (software/bars, `make run-bars`) in the
console, the scope on the composite video with its video trigger, one
whole line across the screen (5 us a division on the SDS1104X-E), normal
acquisition (averaging cancels the color: the subcarrier isn't locked to
the lines), a single capture saved as CSV with its parameters. Ideally
terminated in 75 ohms, as a TV loads it.

What it reports, the way the standards define the signal: brightness
against the sync's depth, color against the burst's amplitude. So the
probe's and the scope's scale cancel, and so does the load, as long as it
doesn't distort. For each bar: what was measured, what the standard says
for the bar's RGB, and their ratio; and the hue's error, in degrees.
"""
import sys

import numpy as np

FSC = {"ntsc": 3.579545e6, "pal": 4.43361875e6}
# The VI's output clock: a dot of the active picture is 4 of its clocks,
# and the bars are 80 dots each (640 dots, H_VIDEO 108..748 NTSC,
# 128..768 PAL).
VI_CLOCK = {"ntsc": 48.681818e6, "pal": 49.656530e6}
# software/bars/src/main.c's full bars.
BARS = [(191, 191, 191), (191, 191, 0), (0, 191, 191), (0, 191, 0),
        (191, 0, 191), (191, 0, 0), (0, 0, 191), (0, 0, 0)]
NAMES = ["white", "yellow", "cyan", "green", "magenta", "red", "blue", "black"]
# The standards, in units of the sync's depth and the burst's amplitude.
# PAL: white 0.7 V over a 0.3 V sync; burst 0.3 V p-p, so 0.15 V peak.
# NTSC: white 100 IRE over a 40 IRE sync; burst 40 IRE p-p, 20 peak. (No
# setup: the console's black sits on the blanking level, as measured.)
WHITE_OVER_SYNC = {"pal": 0.7 / 0.3, "ntsc": 100 / 40}
CHROMA_OVER_BURST = {"pal": 0.7 / 0.15, "ntsc": 100 / 20}


def load(path):
    with open(path) as f:
        head = [next(f) for _ in range(12)]
    dt = float([h for h in head if h.startswith("Sample Interval")][0].split(":")[1].split(",")[0])
    v = np.loadtxt(path, delimiter=",", skiprows=12, usecols=1)
    return v, dt


def fit_sine(t, v, f):
    """v = c + a cos(wt) + b sin(wt), least squares: the level, the
    amplitude and phase at f, and what's left over."""
    w = 2 * np.pi * f
    A = np.column_stack([np.ones_like(t), np.cos(w * t), np.sin(w * t)])
    (c, a, b), *_ = np.linalg.lstsq(A, v, rcond=None)
    resid = v - A @ np.array([c, a, b])
    return c, np.hypot(a, b), np.arctan2(-b, a), np.std(resid)


def best_freq(t, v, f0):
    """The frequency that fits best near f0: a check on the subcarrier."""
    fs = np.linspace(f0 * 0.98, f0 * 1.02, 401)
    return fs[int(np.argmin([fit_sine(t, v, f)[3] for f in fs]))]


def measure(path, std):
    v, dt = load(path)
    t = np.arange(len(v)) * dt
    # The levels from a copy smoothed over 1 us, which takes the color out
    # (on the darker bars the color swings below the sync's level): the
    # sync's tip and the blanking, and the sync's edges between them.
    k = int(1e-6 / dt)
    smooth = np.convolve(np.pad(v, (k, k), mode="edge"), np.ones(k) / k, mode="same")[k:-k]
    tip = np.percentile(smooth, 0.5)
    vals, counts = np.unique(np.round(smooth[smooth > tip + 0.1], 2), return_counts=True)
    blank = vals[np.argmax(counts)]
    mid = (tip + blank) / 2
    below = smooth < mid
    falls = np.where(below[1:] & ~below[:-1])[0] + 1
    rises = np.where(~below[1:] & below[:-1])[0] + 1

    def raw_edge(i, down):
        # The smoothing moves an edge by half its window: the raw signal's
        # own crossing, nearby, is the edge.
        j0 = max(i - k, 0)
        seg = v[j0:i + k]
        return j0 + int(np.argmax(seg < mid if down else seg > mid))

    falls = [raw_edge(i, True) for i in falls]
    rises = [raw_edge(i, False) for i in rises]
    f0 = falls[0]
    r0 = [r for r in rises if r > f0][0]
    nxt = [f for f in falls if (f - f0) * dt > 50e-6]
    tip = np.median(v[f0 + int(1e-6 / dt):f0 + int(3.5e-6 / dt)])

    def win(a_us, b_us):
        i0, i1 = f0 + int(a_us * 1e-6 / dt), f0 + int(b_us * 1e-6 / dt)
        return t[i0:i1] - t[f0], v[i0:i1]

    # The burst's middle, away from its ramps; the blanking just after it.
    tb, vb = win(*((5.6, 7.8) if std == "ntsc" else (5.9, 7.8)))
    burst_f = best_freq(tb, vb, FSC[std])
    _, burst_amp, burst_ph, _ = fit_sine(tb, vb, FSC[std])
    blank = np.median(win(8.4, 9.2)[1])
    # The picture starts where the white bar rises through half its height.
    ta, va = win(8.0, 14.0)
    white = np.median(win(11.0, 14.0)[1])
    start = ta[np.argmax(va > (blank + white) / 2)]
    dot = 4 / VI_CLOCK[std]
    bars = []
    for i in range(8):
        c = start + (i + 0.5) * 80 * dot      # the bar's middle, its 4 us
        tt, vv = win((c - 2e-6) * 1e6, (c + 2e-6) * 1e6)
        dc, amp, ph, _ = fit_sine(tt, vv, FSC[std])
        bars.append((dc - blank, amp, np.degrees(ph - burst_ph)))
    return dict(file=path.split("/")[-1], std=std, depth=blank - tip,
                sync_w=(r0 - f0) * dt, line=(nxt[0] - f0) * dt if nxt else float("nan"),
                burst_amp=burst_amp, burst_f=burst_f, bars=bars)


def standard(rgb):
    """The bar's luma, chroma amplitude and hue angle (U, V), 0..1 of white."""
    r, g, b = (x / 255 for x in rgb)
    y = 0.299 * r + 0.587 * g + 0.114 * b
    u, vv = 0.493 * (b - y), 0.877 * (r - y)
    return y, np.hypot(u, vv), np.degrees(np.arctan2(vv, u))


def wrap(a):
    return (a + 180) % 360 - 180


def hue_errors(m):
    """Each colored bar's hue error. The bars' phases are against the burst,
    which sits at a fixed angle from the U axis: NTSC 180; PAL 180 -+ 45,
    with V's sign switching every line. The line's own offset is found as
    the median over the bars (for PAL, with whichever V sign fits), and
    what's left per bar is its error."""
    colored = [(b, standard(rgb)) for b, rgb in zip(m["bars"], BARS) if standard(rgb)[1] > 0.05]
    best = None
    for vsign in ([1] if m["std"] == "ntsc" else [1, -1]):
        diffs = [wrap(b[2] - vsign * s[2]) for b, s in colored]
        off = float(np.median(diffs))
        errs = [wrap(d - off) for d in diffs]
        spread = max(abs(e) for e in errs)
        if best is None or spread < best[0]:
            best = (spread, off, errs)
    return best[1], best[2]


def report(m):
    std = m["std"]
    print(f"== {m['file']} ({std.upper()})")
    print(f"   sync {m['depth'] * 1000:.0f} mV deep, {m['sync_w'] * 1e6:.2f} us wide; line {m['line'] * 1e6:.2f} us")
    print(f"   burst {2 * m['burst_amp'] * 1000:.0f} mV p-p, {2 * m['burst_amp'] / m['depth']:.2f} x the sync's depth"
          f" (standard 1.00); subcarrier {m['burst_f'] / 1e6:.4f} MHz")
    off, errs = hue_errors(m)
    errs = iter(errs)
    print("   bar       brightness (meas/std = ratio)   color (meas/std = ratio)   hue error")
    lum, col = [], []
    for (name, rgb, (luma, amp, _)) in zip(NAMES, BARS, m["bars"]):
        y, c, _ = standard(rgb)
        lm, le = luma / m["depth"], y * WHITE_OVER_SYNC[std]
        cm, ce = amp / m["burst_amp"], c * CHROMA_OVER_BURST[std]
        line = f"   {name:8s}  {lm:5.2f} / {le:5.2f}"
        line += f" = {lm / le:4.2f}   " if le > 0 else "          "
        if c > 0.05:
            line += f"      {cm:5.2f} / {ce:5.2f} = {cm / ce:4.2f}     {next(errs):+5.1f} deg"
            col.append(cm / ce)
        if le > 0:
            lum.append(lm / le)
        print(line)
    print(f"   median: brightness {np.median(lum):.2f} of the standard, color {np.median(col):.2f}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) < 2 or len(args) % 2:
        sys.exit(__doc__)
    for path, std in zip(args[::2], args[1::2]):
        report(measure(path, std))
