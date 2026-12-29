# A Logic 2 CSV export of ring_probe.py on the bench (channels D0-D5 on the
# probes C4-D5): the ring's speed from D5, and the low bits of each window.
# python3 analyze_capture.py capture.csv
import sys
import numpy as np
import pandas as pd

path = sys.argv[1]
df = pd.read_csv(path)
df.columns = ["t", "D0", "D1", "D2", "D3", "D4", "D5", "D6", "D7"]
t = df["t"].to_numpy()

# The analyzer's time step: the smallest gap between rows.
dt = np.diff(t)
step = dt[dt > 0].min()
print(f"rows {len(df)}, span {t[-1]:.3f} s, smallest step {step*1e9:.1f} ns (about {1/step/1e6:.0f} MS/s)")

def edges(col, rising=True):
    v = df[col].to_numpy()
    d = np.diff(v)
    idx = np.where(d == (1 if rising else -1))[0] + 1
    return t[idx]

# --- D5: the ring divided by 2^16 ---
r = edges("D5", True)
per = np.diff(r)
f = 65536 / per
print(f"\nD5 rising edges: {len(r)}")
print(f"ring frequency: mean {f.mean()/1e6:.4f} MHz, std {f.std()/1e6:.4f} MHz, "
      f"min {f.min()/1e6:.4f}, max {f.max()/1e6:.4f}")
print(f"D5 period: mean {per.mean()*1e6:.4f} us, std {per.std()*1e9:.1f} ns, "
      f"min {per.min()*1e6:.4f} us, max {per.max()*1e6:.4f} us")
# slow drift: mean frequency in 10 s blocks
blocks = np.floor((r[1:] - r[1]) / 10).astype(int)
for b in range(blocks.max() + 1):
    sel = blocks == b
    if sel.sum():
        print(f"  {b*10:4d}-{b*10+10:4d} s: {f[sel].mean()/1e6:.4f} MHz (std {f[sel].std()/1e3:.1f} kHz, n={sel.sum()})")
np.save("d5_periods.npy", per)
np.save("d5_rising.npy", r)

# --- D0: the strobe; D1..D4 the low 4 bits of the window's difference ---
s = np.concatenate([edges("D0", True), edges("D0", False)])
s.sort()
print(f"\nstrobe toggles: {len(s)}; window mean {np.diff(s).mean():.6f} s, std {np.diff(s).std()*1e6:.2f} us")
# Read the bits 2 us after each toggle (they change on the same clock edge).
vals = []
cols = df[["D1", "D2", "D3", "D4"]].to_numpy()
for ts in s:
    i = np.searchsorted(t, ts + 2e-6, side="right") - 1
    b = cols[i]
    vals.append(int(b[0]) | int(b[1]) << 1 | int(b[2]) << 2 | int(b[3]) << 3)
vals = np.array(vals)
np.save("window_bits.npy", vals)
print(f"windows read: {len(vals)}")
for k in range(4):
    bit = (vals >> k) & 1
    flips = (np.diff(bit) != 0).mean()
    print(f"  bit {k}: ones {bit.mean():.3f}, changes from one window to the next {flips:.3f}")
hist = np.bincount(vals, minlength=16)
print("  values 0..15:", " ".join(str(h) for h in hist))
p = hist / hist.sum()
H = -(p[p > 0] * np.log2(p[p > 0])).sum()
Hmin = -np.log2(p.max())
exp = len(vals) / 16
chi2 = ((hist - exp) ** 2 / exp).sum()
print(f"  Shannon entropy {H:.3f} bits of 4, min-entropy {Hmin:.3f}; chi-square {chi2:.1f} (15 dof: 25 is the 5% line)")
# serial correlation of the 4-bit values
x = vals - vals.mean()
r1 = (x[:-1] * x[1:]).sum() / (x * x).sum()
print(f"  lag-1 correlation of the values: {r1:+.3f}")
