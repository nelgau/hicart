# Reads analyze_capture.py's d5_periods.npy (run it first, in the same folder).
import numpy as np
per = np.load("d5_periods.npy")          # each: 65536 ring cycles
n = len(per)
print(f"{n} periods of 65536 cycles")
x = per - per.mean()
for lag in (1, 2, 3, 5, 10, 100):
    r = (x[:-lag] * x[lag:]).sum() / (x * x).sum()
    print(f"  autocorrelation at lag {lag:3d}: {r:+.3f}")
# How the wander of a sum of k periods grows with k: sqrt(k) if each period's
# wander is independent (white), faster if it's slow drift or flicker.
print("\n  k periods   std of their total   / sqrt(k)   (white noise keeps the last column flat)")
base = None
for k in (1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048):
    m = n // k
    tot = per[: m * k].reshape(m, k).sum(axis=1)
    sd = tot.std()
    print(f"  {k:6d}      {sd*1e9:10.1f} ns      {sd/np.sqrt(k)*1e9:8.1f} ns")
# Tones: the spectrum of the period sequence (sampled at ~3.5 kHz)
fs = 1 / per.mean()
seg = 2 ** 16
spec = np.zeros(seg // 2 + 1)
cnt = 0
for i in range(0, n - seg, seg // 2):
    s = x[i:i + seg] * np.hanning(seg)
    spec += np.abs(np.fft.rfft(s)) ** 2
    cnt += 1
spec /= cnt
freqs = np.fft.rfftfreq(seg, 1 / fs)
med = np.median(spec[10:])
top = np.argsort(spec[10:])[::-1][:8] + 10
print(f"\n  spectrum of the periods (to {fs/2:.0f} Hz); the strongest lines, against the median:")
for i in sorted(top):
    print(f"    {freqs[i]:8.2f} Hz   {10*np.log10(spec[i]/med):5.1f} dB")
