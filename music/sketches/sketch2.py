"""Home Invaders, title music, sketch 2: 'bossa invaders'.

The Space Invaders march (four notes stepping down, E D C B) as the hook of
a wandering bossa: Am9 D9 Gmaj7 Cmaj7 Fmaj7 Bm7b5 E7b9 Am9, a bass on root
and fifth with the anticipation, a nylon guitar (Karplus-Strong) in a
two-bar syncopation, a vibraphone melody, a clave on the rim. 88 bpm, 8
bars, a seamless loop (its reverb wraps round). Written as notes, rendered
by a small synth here; the cart would play it as tracker music."""

import numpy as np
import wave
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1] / "build"
BUILD.mkdir(exist_ok=True)

SR = 44100
BPM = 88
BEAT = 60 / BPM
BARS = 8
LOOP = BARS * 4 * BEAT


def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


N = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def m(name):
    """'G#4' -> MIDI."""
    n, rest = name[0], name[1:]
    acc = 0
    while rest and rest[0] in "#b":
        acc += 1 if rest[0] == "#" else -1
        rest = rest[1:]
    return 12 * (int(rest) + 1) + N[n] + acc


def t(bar, beat):
    """Bar 1..8, beat 1..4.99 -> seconds."""
    return ((bar - 1) * 4 + (beat - 1)) * BEAT


out = np.zeros(int(SR * (LOOP * 2 + 4)))


def add(sig, at, gain=1.0, pan=0.0):
    i = int(at * SR)
    for k in (0, 1):                         # the same events in the second loop, so the reverb wraps
        j = i + k * int(LOOP * SR)
        out[j:j + len(sig)] += sig * gain


def env(n, attack, decay):
    x = np.arange(n) / SR
    e = np.minimum(1, x / attack) * np.exp(-x / decay)
    return e


def ep(freq, dur):
    """An electric piano, FM: a soft tine over a warm body."""
    n = int(SR * (dur + 1.2))
    x = np.arange(n) / SR
    idx = 1.4 * np.exp(-x / 0.4)
    body = np.sin(2 * np.pi * freq * x + idx * np.sin(2 * np.pi * freq * x))
    tine = 0.18 * np.sin(2 * np.pi * freq * 14 * x) * np.exp(-x / 0.05)
    e = env(n, 0.004, 1.1)
    release = np.clip((dur + 0.15 - x) / 0.15, 0, 1) if dur < 3 else 1
    return (body + tine) * e * release


def vibes(freq, dur):
    n = int(SR * (dur + 1.5))
    x = np.arange(n) / SR
    trem = 1 + 0.25 * np.sin(2 * np.pi * 5.2 * x)
    s = np.sin(2 * np.pi * freq * x) + 0.12 * np.sin(2 * np.pi * freq * 4 * x) * np.exp(-x / 0.08)
    return s * env(n, 0.003, 1.6) * trem


def bass(freq, dur):
    n = int(SR * (dur + 0.1))
    x = np.arange(n) / SR
    s = np.sin(2 * np.pi * freq * x) + 0.35 * np.sin(2 * np.pi * 2 * freq * x) + 0.1 * np.sin(2 * np.pi * 3 * freq * x)
    e = np.minimum(1, x / 0.01) * np.exp(-x / 0.9) * np.clip((dur - x) / 0.06 + 1, 0, 1)
    return s * e


rng = np.random.default_rng(64)


def kick():
    n = int(SR * 0.35)
    x = np.arange(n) / SR
    f = 50 + 70 * np.exp(-x / 0.04)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-x / 0.12)


def brush(length=0.18):
    n = int(SR * length)
    s = rng.standard_normal(n)
    s = np.convolve(s, np.ones(6) / 6, mode="same")        # soft, not bright
    x = np.arange(n) / SR
    return s * np.minimum(1, x / 0.01) * np.exp(-x / 0.06)


def shaker():
    n = int(SR * 0.05)
    s = rng.standard_normal(n)
    s = s - np.convolve(s, np.ones(8) / 8, mode="same")     # the highs only
    x = np.arange(n) / SR
    return s * np.exp(-x / 0.012)




def nylon(freq, dur):
    """A nylon string, plucked: Karplus-Strong, a soft thumb."""
    n = int(SR * (dur + 0.8))
    p = max(2, int(SR / freq))
    buf = rng.uniform(-1, 1, p)
    buf = np.convolve(buf, np.ones(3) / 3, mode="same")       # the flesh of the thumb, not a pick
    y = np.empty(n)
    for i in range(n):
        y[i] = buf[i % p]
        buf[i % p] = 0.996 * 0.5 * (buf[i % p] + buf[(i + 1) % p])
    x = np.arange(n) / SR
    damp = np.clip((dur + 0.08 - x) / 0.08, 0, 1)
    return y * damp


def rim():
    n = int(SR * 0.05)
    x = np.arange(n) / SR
    return (np.sin(2 * np.pi * 1700 * x) + 0.6 * rng.standard_normal(n) * np.exp(-x / 0.004)) * np.exp(-x / 0.012)


PROG = ["Am9", "D9", "Gmaj7", "Cmaj7", "Fmaj7", "Bm7b5", "E7b9", "Am9"]
CH = {
    "Am9":   ("A2", "E3", ["C4", "E4", "G4", "B4"]),
    "D9":    ("D3", "A2", ["C4", "E4", "F#4", "A4"]),
    "Gmaj7": ("G2", "D3", ["B3", "D4", "F#4", "A4"]),
    "Cmaj7": ("C3", "G2", ["B3", "E4", "G4", "C5"]),
    "Fmaj7": ("F2", "C3", ["A3", "C4", "E4", "G4"]),
    "Bm7b5": ("B2", "F3", ["A3", "D4", "F4", "B4"]),
    "E7b9":  ("E2", "B2", ["G#3", "D4", "F4", "B4"]),
}

# The bass, bossa: the root, the fifth, then ahead into the next chord's root
for bar, ch in enumerate(PROG, start=1):
    root, fifth, _ = CH[ch]
    nxt = CH[PROG[bar % len(PROG)]][0]
    add(bass(hz(m(root)), 1.4 * BEAT), t(bar, 1), 0.6)
    add(bass(hz(m(fifth)), 0.9 * BEAT), t(bar, 3), 0.5)
    add(bass(hz(m(nxt)), 0.45 * BEAT), t(bar, 4.5), 0.42)

# The guitar, the bossa's syncopation over two bars: 1 . . 2& . . 4 | . 2 . . 3& . .
PATTERN = {1: (1, 2.5, 4), 0: (2, 3.5)}
for bar, ch in enumerate(PROG, start=1):
    _, _, notes = CH[ch]
    for beat in PATTERN[bar % 2]:
        for k, note in enumerate(notes):
            add(nylon(hz(m(note)), 0.8 * BEAT), t(bar, beat) + 0.012 * k, 0.10)

# The melody, on vibes: the march as its hook (E D C B, four steps down) in bars 1 and 5
MEL = [
    (1, 1, "E5", 1), (1, 2, "D5", 1), (1, 3, "C5", 1), (1, 4, "B4", 1),
    (2, 1, "A4", 1.5), (2, 2.5, "F#5", 0.5), (2, 3, "E5", 2),
    (3, 1.5, "D5", 0.5), (3, 2, "B4", 1), (3, 3, "D5", 1), (3, 4, "F#5", 1),
    (4, 1, "E5", 2.5), (4, 3.5, "G5", 0.5), (4, 4, "E5", 1),
    (5, 1, "C5", 1), (5, 2, "B4", 1), (5, 3, "A4", 1), (5, 4, "G4", 1),
    (6, 1, "F4", 1.5), (6, 2.5, "A4", 0.5), (6, 3, "D5", 1.5), (6, 4.5, "C5", 0.5),
    (7, 1, "B4", 1), (7, 2, "G#4", 1), (7, 3, "F5", 1.5), (7, 4.5, "E5", 0.5),
    (8, 1, "C5", 1.5), (8, 2.5, "B4", 0.5), (8, 3, "A4", 2),
]
for bar, beat, note, beats in MEL:
    add(vibes(hz(m(note)), beats * BEAT), t(bar, beat), 0.15)

# The percussion: a soft surdo-like kick on 1 and 3, the clave on the rim (3-2), a shaker in eighths
CLAVE = {1: (1, 2.5, 4), 0: (2, 3)}
for bar in range(1, BARS + 1):
    add(kick(), t(bar, 1), 0.38)
    add(kick(), t(bar, 3), 0.25)
    for beat in CLAVE[bar % 2]:
        add(rim(), t(bar, beat), 0.08)
    for e8 in range(8):
        add(shaker(), t(bar, 1 + e8 / 2) + (0.025 if e8 % 2 else 0), 0.032 if e8 % 2 else 0.045)

# A small warm room: noise decaying, low-passed, convolved
ir_n = int(SR * 1.3)
ir = rng.standard_normal(ir_n) * np.exp(-np.arange(ir_n) / SR / 0.32)
ir = np.convolve(ir, np.ones(20) / 20, mode="same")
ir /= np.sqrt(np.sum(ir ** 2))
L = len(out)
F = np.fft.rfft(out, 2 ** int(np.ceil(np.log2(L + ir_n))))
G = np.fft.rfft(ir, 2 ** int(np.ceil(np.log2(L + ir_n))))
wet = np.fft.irfft(F * G)[:L]
mix = out + 0.22 * wet

# One loop, from the second pass (its reverb has wrapped round), then three times over to listen
a, b = int(LOOP * SR), int(2 * LOOP * SR)
loop = mix[a:b]
loop = loop / np.max(np.abs(loop)) * 0.8
listen = np.tile(loop, 3)
pcm = (np.clip(listen, -1, 1) * 32767).astype(np.int16)
stereo = np.repeat(pcm[:, None], 2, axis=1)
with wave.open(str(BUILD / "sketch2-bossa-invaders.wav"), "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(stereo.tobytes())
print(f"one loop {LOOP:.1f} s; written three times over")
