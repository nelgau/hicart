#!/usr/bin/env python3
"""The front door's placeholder sounds (DESIGN, "The front door", step 3).

    scripts/placeholder-sounds.py         writes assets/sounds/*.wav

Three sounds, made from sine waves, ours and obviously temporary:

    blip.wav         a short pip, for the logo
    chime.wav        two bell-like notes with a tail, for START
    title-loop.wav   a soft four-second chord, for the title, seamless when
                     it loops

The effects are 16 kHz (they're kept in memory, decoded); the music is
32 kHz (it streams from the ROM). The build converts them to .wav64
(Makefile.libdragon). Plain Python, no packages.
"""

import math
import os
import struct
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "sounds")

EFFECTS_HZ = 16000
MUSIC_HZ = 32000


def write(name, rate, samples):
    """Write samples (floats in -1..1) as a 16-bit mono WAV."""
    path = os.path.join(OUT, name)
    frames = b"".join(struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767)) for s in samples)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)
    print(f"{path}: {len(samples) / rate:.2f} s at {rate} Hz")


def envelope(t, attack, decay):
    """A quick linear rise over attack seconds, then an exponential fall
    with time constant decay."""
    if t < attack:
        return t / attack
    return math.exp(-(t - attack) / decay)


def end_softly(rate, samples, seconds=0.05):
    """Fade the last few milliseconds to silence, so an effect never ends on
    a click."""
    n = int(rate * seconds)
    for i in range(n):
        samples[len(samples) - n + i] *= 1.0 - (i + 1) / n
    return rate, samples


def blip():
    """A short pip: A5, with a little of its octave, 0.12 s."""
    rate, length = EFFECTS_HZ, 0.12
    out = []
    for i in range(int(rate * length)):
        t = i / rate
        tone = math.sin(2 * math.pi * 880 * t) + 0.3 * math.sin(2 * math.pi * 1760 * t)
        out.append(0.4 * envelope(t, 0.004, 0.03) * tone)
    return end_softly(rate, out)


def bell(t, f):
    """A bell-like note at frequency f: a few slightly inharmonic partials,
    the higher ones dying faster."""
    if t < 0:
        return 0.0
    partials = ((1.0, 1.0, 0.45), (2.01, 0.5, 0.25), (3.02, 0.25, 0.12))
    s = 0.0
    for ratio, level, decay in partials:
        s += level * envelope(t, 0.003, decay) * math.sin(2 * math.pi * f * ratio * t)
    return s


def chime():
    """Two notes, G5 then C6 a beat after, ringing out over 1.6 s."""
    rate, length = EFFECTS_HZ, 1.6
    out = []
    for i in range(int(rate * length)):
        t = i / rate
        out.append(0.3 * (bell(t, 783.99) + bell(t - 0.09, 1046.50)))
    return end_softly(rate, out)


def title_loop():
    """A soft C major chord with a slow swell, four seconds. Every frequency
    makes a whole number of cycles in four seconds, and the swell one, so
    the end meets the start exactly when it loops."""
    rate, length = MUSIC_HZ, 4.0
    notes = (130.75, 261.5, 329.5, 392.0, 523.0)   # C3, C4, E4, G4, C5, on the 0.25 Hz grid
    levels = (0.5, 0.7, 0.5, 0.5, 0.25)
    out = []
    for i in range(int(rate * length)):
        t = i / rate
        swell = 0.8 + 0.2 * math.sin(2 * math.pi * t / length)
        s = sum(level * math.sin(2 * math.pi * f * t) for f, level in zip(notes, levels))
        out.append(0.12 * swell * s)
    return rate, out


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, make in (("blip.wav", blip), ("chime.wav", chime), ("title-loop.wav", title_loop)):
        rate, samples = make()
        write(name, rate, samples)


if __name__ == "__main__":
    main()
