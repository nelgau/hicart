"""Home Invaders, title music, sketch 4: 'the toy box'.

The waiting room's pocket, played on toys: the tune on a marimba, little
bright short notes; a music box sparkling high above it; the electric
piano held soft underneath; a bass on root and fifth that sneaks up a
half step into each bar. G major, Gmaj7 Em9 Cmaj7 D9 Bm7 Em7 Am9 D13.
The Space Invaders march (four steps down) on the marimba in bars 4 and
8, with a woodblock tapping along. 84 bpm, 8 bars, a seamless loop (its
reverb wraps round). Written as notes, rendered by a small synth here;
the cart would play it as tracker music."""

import numpy as np
import wave
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1] / "build"
BUILD.mkdir(exist_ok=True)

SR = 44100
BPM = 84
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
    buf = np.convolve(buf, np.ones(9) / 9, mode="same")       # the flesh of the thumb, softer still
    y = np.empty(n)
    for i in range(n):
        y[i] = buf[i % p]
        buf[i % p] = 0.996 * 0.5 * (buf[i % p] + buf[(i + 1) % p])
    x = np.arange(n) / SR
    damp = np.clip((dur + 0.08 - x) / 0.08, 0, 1)
    y = np.convolve(y, np.ones(6) / 6, mode="same")           # the edge taken off: warm, not sharp
    return y * damp * np.minimum(1, x / 0.006)                 # and a slower touch on the string


def rim():
    n = int(SR * 0.05)
    x = np.arange(n) / SR
    return (np.sin(2 * np.pi * 1700 * x) + 0.6 * rng.standard_normal(n) * np.exp(-x / 0.004)) * np.exp(-x / 0.012)




def marimba(freq, dur):
    """A marimba: a wooden bar, struck. The fundamental, the bar's tuned fourth partial, a soft mallet."""
    n = int(SR * (dur + 0.9))
    x = np.arange(n) / SR
    s = (np.sin(2 * np.pi * freq * x) * np.exp(-x / 0.42)
         + 0.22 * np.sin(2 * np.pi * freq * 4 * x) * np.exp(-x / 0.07)
         + 0.05 * np.sin(2 * np.pi * freq * 9.9 * x) * np.exp(-x / 0.015))
    mallet = np.convolve(rng.standard_normal(n), np.ones(12) / 12, mode="same") * np.exp(-x / 0.003)
    return (s + 0.4 * mallet) * np.minimum(1, x / 0.0015)


def musicbox(freq):
    """A music box's comb: a steel tine plucked, ringing; a little inharmonic glint."""
    n = int(SR * 2.2)
    x = np.arange(n) / SR
    s = (np.sin(2 * np.pi * freq * x) * np.exp(-x / 0.9)
         + 0.25 * np.sin(2 * np.pi * freq * 2 * x) * np.exp(-x / 0.25)
         + 0.06 * np.sin(2 * np.pi * freq * 5.4 * x) * np.exp(-x / 0.04))
    return s * np.minimum(1, x / 0.001)


def woodblock():
    n = int(SR * 0.08)
    x = np.arange(n) / SR
    return (np.sin(2 * np.pi * 950 * x) + 0.5 * np.sin(2 * np.pi * 1480 * x)) * np.exp(-x / 0.02)


PROG = ["Gmaj7", "Em9", "Cmaj7", "D9", "Bm7", "Em7", "Am9", "D13"]
CH = {
    "Gmaj7": ("G2", "D3", ["B3", "D4", "F#4"]),
    "Em9":   ("E2", "B2", ["G3", "B3", "D4", "F#4"]),
    "Cmaj7": ("C2", "G2", ["E3", "G3", "B3", "D4"]),
    "D9":    ("D2", "A2", ["F#3", "C4", "E4"]),
    "Bm7":   ("B1", "F#2", ["A3", "D4", "F#4"]),
    "Em7":   ("E2", "B2", ["G3", "B3", "D4"]),
    "Am9":   ("A1", "E2", ["G3", "C4", "E4"]),
    "D13":   ("D2", "A2", ["F#3", "C4", "E4", "B4"]),
}

# The bass: root and fifth, and a little half-step sneak up into the next bar
for bar, ch in enumerate(PROG, start=1):
    root, fifth, _ = CH[ch]
    nxt = CH[PROG[bar % BARS]][0]
    add(bass(hz(m(root)), 0.9 * BEAT), t(bar, 1), 0.55)
    add(bass(hz(m(fifth)), 0.9 * BEAT), t(bar, 3), 0.42)
    add(bass(hz(m(nxt) - 1), 0.4 * BEAT), t(bar, 4.5), 0.3)

# The electric piano, held soft underneath: one chord a bar
for bar, ch in enumerate(PROG, start=1):
    for k, note in enumerate(CH[ch][2]):
        add(ep(hz(m(note)), 3.4 * BEAT), t(bar, 1) + 0.012 * k, 0.06)

# The tune, on marimba: little bright short notes
MEL = [
    (1, 1, "D5", .5), (1, 1.5, "E5", .5), (1, 2, "G5", 1), (1, 3, "F#5", .5), (1, 3.5, "E5", .5), (1, 4, "D5", 1),
    (2, 1, "B4", .5), (2, 1.5, "D5", .5), (2, 2, "F#5", 1.5), (2, 3.5, "E5", .5), (2, 4, "D5", .5), (2, 4.5, "B4", .5),
    (3, 1, "C5", .5), (3, 1.5, "E5", .5), (3, 2, "G5", .5), (3, 2.5, "B5", 1.5), (3, 4, "A5", .5), (3, 4.5, "G5", .5),
    (5, 1, "F#5", .5), (5, 1.5, "D5", .5), (5, 2, "A4", .5), (5, 2.5, "D5", .5), (5, 3, "F#5", 1), (5, 4, "E5", 1),
    (6, 1, "G5", .5), (6, 1.5, "F#5", .5), (6, 2, "E5", .5), (6, 2.5, "B4", .5), (6, 3, "D5", 1.5),
    (7, 1, "C5", .5), (7, 1.5, "E5", .5), (7, 2, "G5", .5), (7, 2.5, "B5", .5), (7, 3, "A5", .5), (7, 3.5, "G5", .5), (7, 4, "E5", 1),
]
for bar, beat, note, beats in MEL:
    add(marimba(hz(m(note)), beats * BEAT), t(bar, beat), 0.13)

# The march, on marimba, four steps down, and a woodblock tapping along
for bar, notes in ((4, ("A5", "G5", "F#5", "E5")), (8, ("B5", "A5", "G5", "F#5"))):
    for k, note in enumerate(notes):
        add(marimba(hz(m(note)), 0.5 * BEAT), t(bar, 1 + k), 0.14)
    for beat in (1.5, 2.5, 3.5, 4.5):
        add(woodblock(), t(bar, beat), 0.05)

# The music box, sparkling high above
BOX = {1: ("B6", "F#6"), 2: ("G6", "D6"), 3: ("E6", "G6"), 5: ("D6", "A6"), 6: ("B6", "G6"), 7: ("C7", "G6")}
for bar, (a, b) in BOX.items():
    add(musicbox(hz(m(a))), t(bar, 2.5), 0.045)
    add(musicbox(hz(m(b))), t(bar, 4), 0.04)

# Percussion, soft: a kick on 1 and 3, a quiet shaker, the woodblock now and then
for bar in range(1, BARS + 1):
    add(kick(), t(bar, 1), 0.24)
    add(kick(), t(bar, 3), 0.16)
    for e8 in range(8):
        add(shaker(), t(bar, 1 + e8 / 2) + (0.025 if e8 % 2 else 0), 0.02 if e8 % 2 else 0.03)
    if bar in (2, 6):
        add(woodblock(), t(bar, 4.5), 0.035)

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
with wave.open(str(BUILD / "sketch4-toy-box.wav"), "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(stereo.tobytes())
print(f"one loop {LOOP:.1f} s; written three times over")
