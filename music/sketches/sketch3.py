"""Home Invaders, title music, sketch 3: 'the waiting room'.

Slower, sparser, a brighter key: the music trying to make you comfortable.
Fmaj7 Em7 Dm9 Cmaj9 Fmaj7 Em7 Dm9 G13, a bass on root and fifth that
doesn't push, a soft electric piano, the tune on a breathy flute, and the
Space Invaders march (four steps down) as a little vibes answer in bars 4
and 8, one of them humming along. Percussion barely there. 80 bpm, 8 bars,
a seamless loop (its reverb wraps round). Written as notes, rendered by a
small synth here; the cart would play it as tracker music."""

import numpy as np
import wave
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1] / "build"
BUILD.mkdir(exist_ok=True)

SR = 44100
BPM = 80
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



def flute(freq, dur):
    """A soft flute: a sine with a breath, and a slow vibrato that comes in late."""
    n = int(SR * (dur + 0.25))
    x = np.arange(n) / SR
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5.0 * x) * np.clip((x - 0.25) / 0.3, 0, 1)
    ph = 2 * np.pi * freq * np.cumsum(vib) / SR
    s = np.sin(ph) + 0.18 * np.sin(2 * ph) + 0.05 * np.sin(3 * ph)
    breath = np.convolve(rng.standard_normal(n), np.ones(30) / 30, mode="same") * 0.6
    e = np.minimum(1, x / 0.06) * np.clip((dur - x) / 0.12 + 1, 0, 1)
    return (s + breath * np.exp(-x / 0.08) + 0.15 * breath) * e


PROG = ["Fmaj7", "Em7", "Dm9", "Cmaj9", "Fmaj7", "Em7", "Dm9", "G13"]
CH = {
    "Fmaj7": ("F2", "C3", ["A3", "C4", "E4", "G4"]),
    "Em7":   ("E2", "B2", ["G3", "B3", "D4", "E4"]),
    "Dm9":   ("D2", "A2", ["F3", "A3", "C4", "E4"]),
    "Cmaj9": ("C2", "G2", ["E3", "G3", "B3", "D4"]),
    "G13":   ("G2", "D3", ["F3", "B3", "E4", "A4"]),
}

# The bass: the bossa's root and fifth, unhurried, no pushing ahead
for bar, ch in enumerate(PROG, start=1):
    root, fifth, _ = CH[ch]
    add(bass(hz(m(root)), 1.8 * BEAT), t(bar, 1), 0.55)
    add(bass(hz(m(fifth)), 1.4 * BEAT), t(bar, 3), 0.42)

# The electric piano, sparse: one soft chord a bar, and a gentle push on the and-of-2
for bar, ch in enumerate(PROG, start=1):
    _, _, notes = CH[ch]
    for beat, dur, g in ((1, 1.4 * BEAT, 0.09), (2.5, 2.2 * BEAT, 0.07)):
        for k, note in enumerate(notes):
            add(ep(hz(m(note)), dur), t(bar, beat) + 0.01 * k, g)

# The tune, on flute: long, easy notes, trying to make you comfortable
MEL = [
    (1, 1, "E5", 1.5), (1, 2.5, "C5", 0.5), (1, 3, "A4", 2),
    (2, 1, "B4", 1), (2, 2, "D5", 1), (2, 3, "G5", 2),
    (3, 1, "F5", 1.5), (3, 2.5, "E5", 0.5), (3, 3, "C5", 1.5),
    (5, 1, "A5", 1.5), (5, 2.5, "G5", 0.5), (5, 3, "E5", 2),
    (6, 1, "D5", 1), (6, 2, "E5", 1), (6, 3, "B4", 2),
    (7, 1, "C5", 1), (7, 2, "D5", 1), (7, 3, "F5", 1.5),
]
for bar, beat, note, beats in MEL:
    add(flute(hz(m(note)), beats * BEAT), t(bar, beat), 0.09)

# And one of them, humming along on the vibes: the march, four steps down, in the gaps
for bar, notes in ((4, ("G5", "F5", "E5", "D5")), (8, ("A5", "G5", "F5", "E5"))):
    for k, note in enumerate(notes):
        add(vibes(hz(m(note)), 0.9 * BEAT), t(bar, 1 + k), 0.11)

# Percussion, barely there: a soft kick on 1, the rim on the clave's 3 side only, a quiet shaker
for bar in range(1, BARS + 1):
    add(kick(), t(bar, 1), 0.28)
    if bar % 2:
        for beat in (1, 2.5, 4):
            add(rim(), t(bar, beat), 0.05)
    for e8 in range(8):
        add(shaker(), t(bar, 1 + e8 / 2) + (0.025 if e8 % 2 else 0), 0.022 if e8 % 2 else 0.032)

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
with wave.open(str(BUILD / "sketch3-waiting-room.wav"), "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(stereo.tobytes())
print(f"one loop {LOOP:.1f} s; written three times over")
