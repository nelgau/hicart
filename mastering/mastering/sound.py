"""The master's sound: the source's, made exactly as long as the master's
picture, levelled and faded (DESIGN, "What we do to Alex's Vines": the
seam, the level, the fades). The stages are cards/scripts/vine-sound.py's,
moved here unchanged; the card's conversion to .wav64 stays with the card.

The sound between the stages is a list of frames, each CHANNELS 16-bit
samples, at RATE.
"""

import json
import math
import os
import struct
import subprocess
import tempfile
import wave

RATE = 48000            # the master's sound
CHANNELS = 2

FADE_MS = 5             # the fades' length (Nelson, by ear: 5 or 10; shorter is worse)

TARGET_LUFS = -21       # the level every clip is moved toward: the median of Alex's 266
MAX_BOOST_DB = 12       # no clip raised more than this (Nelson: "we need the 12 dB cap")
PEAK_CEILING_DBFS = -1  # no clip's true peak raised above this

SETTINGS = {"rate": RATE, "channels": CHANNELS, "fade_ms": FADE_MS, "target_lufs": TARGET_LUFS,
            "max_boost_db": MAX_BOOST_DB, "peak_ceiling_dbfs": PEAK_CEILING_DBFS}


def master(source, frames, rate, skip=0):
    """The source's sound for a master of `frames` frames at `rate`, from
    `skip` seconds in (a trimmed clip's first frame's time: 0 for all but
    those), and a line about it: the seam, where the sound begins and ends,
    how its end meets its start, its level."""
    sound = decode(source)
    sound = sound[math.floor(skip * RATE + 0.5):] if skip else sound
    decoded = len(sound)
    sound = the_seam(sound, frames, rate)
    begins, ends = where_the_sound_is(sound)
    if begins is None:
        raise SystemExit(f"{source}: no sound at all")
    jump, p99, end_db, start_db = how_it_joins(sound, begins, ends)
    lufs, peak = loudness(sound)
    sound, gain, held = the_level(sound, lufs, peak)
    sound = the_fades(sound, begins, ends)

    seam_ms = (len(sound) - decoded) * 1000 / RATE
    line = (f"the seam {'padded' if seam_ms >= 0 else 'cut'} {abs(seam_ms):.1f} ms; "
            f"the sound from {begins * 1000 / RATE:.1f} to {(ends + 1) * 1000 / RATE:.1f} ms; "
            f"its end {end_db:+.1f} dB into its start {start_db:+.1f} dB, a jump of {jump:.0f} "
            f"(p99 step {p99:.0f}); {lufs:.1f} LUFS, peak {peak:+.1f} dBFS, gain {gain:+.1f} dB"
            f"{', ' + held if held else ''}")
    return sound, line


def has_sound(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                          "-of", "json", path], capture_output=True, text=True, check=True).stdout
    return len(json.loads(out).get("streams", [])) > 0


def audio_stream(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                          "-of", "json", path], capture_output=True, text=True, check=True).stdout
    streams = json.loads(out).get("streams", [])
    if len(streams) != 1:
        raise SystemExit(f"{path}: {len(streams)} audio streams, expected 1")
    return streams[0]["index"]


def decode(path):
    """The source's sound, resampled to RATE, CHANNELS."""
    with tempfile.TemporaryDirectory() as tmp:
        raw = os.path.join(tmp, "decoded.raw")
        subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-y", "-v", "error",
                        "-i", path, "-vn", "-map", f"0:{audio_stream(path)}",
                        "-af", f"aresample={RATE}",
                        "-c:a", "pcm_s16le", "-ar", str(RATE), "-ac", str(CHANNELS), "-f", "s16le", raw], check=True)
        data = open(raw, "rb").read()
    values = struct.unpack(f"<{len(data) // 2}h", data)
    return [values[i:i + CHANNELS] for i in range(0, len(values), CHANNELS)]


def the_seam(sound, frames, fps):
    """Cut, or padded with silence at the end, to exactly the picture's
    length: frames / fps, rounded to the nearest sample."""
    length = math.floor(frames / fps * RATE + 0.5)
    silence = (0,) * CHANNELS
    return sound[:length] + [silence] * (length - len(sound))


def loudness(sound):
    """The sound's integrated loudness (LUFS) and its true peak (dBFS,
    between samples too), by ffmpeg's EBU R128 meter."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "sound.wav")
        write_wav(sound, path)
        err = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                             capture_output=True, text=True, check=True).stderr
    summary = err[err.rindex("Summary:"):]
    lufs = float(summary.split("I:")[1].split("LUFS")[0])
    peak = float(summary.split("Peak:")[1].split("dBFS")[0])
    return lufs, peak


def the_level(sound, lufs, peak):
    """One gain for the whole clip, toward TARGET_LUFS, held by the caps.
    Returns the sound, the gain (dB) and what held it, if anything."""
    gain, held = TARGET_LUFS - lufs, None
    if gain > MAX_BOOST_DB:
        gain, held = MAX_BOOST_DB, f"held at +{MAX_BOOST_DB} dB"
    if gain > PEAK_CEILING_DBFS - peak:
        gain, held = PEAK_CEILING_DBFS - peak, f"held by its peak at {peak:+.1f} dBFS"
    factor = 10 ** (gain / 20)
    return [tuple(int(v * factor) for v in frame) for frame in sound], gain, held


def where_the_sound_is(sound):
    """The first and last frames that aren't silence: the sound begins
    after the encoder's zeros, and ends before any padding the seam added.
    (None, None) for a clip that's silent throughout."""
    heard = [i for i, frame in enumerate(sound) if any(frame)]
    return (heard[0], heard[-1]) if heard else (None, None)


def the_fades(sound, begins, ends):
    """FADE_MS in from where the sound begins, and out to where it ends: a
    straight line of gain, from 0 to 1 and back."""
    n = FADE_MS * RATE // 1000
    faded = list(sound)
    for i in range(min(n, ends - begins + 1)):
        gain = i / n
        faded[begins + i] = tuple(int(v * gain) for v in faded[begins + i])
        faded[ends - i] = tuple(int(v * gain) for v in faded[ends - i])
    return faded


def how_it_joins(sound, begins, ends):
    """How the sound's end meets its start, the silence between left out,
    in the mono mix: the jump from its last sample to its first, against
    its 99th-percentile step between samples; and the level (dBFS) of its
    last and first 10 ms."""
    mono = [sum(frame) / len(frame) for frame in sound[begins:ends + 1]]
    steps = sorted(abs(b - a) for a, b in zip(mono, mono[1:]))
    p99 = steps[len(steps) * 99 // 100] if steps else 0
    jump = abs(mono[-1] - mono[0])
    ten_ms = RATE // 100

    def level(part):
        rms = math.sqrt(sum(v * v for v in part) / len(part))
        return 20 * math.log10(max(rms, 1) / 32768)
    end_db, start_db = level(mono[-ten_ms:]), level(mono[:ten_ms])
    return jump, p99, end_db, start_db


def write_wav(sound, path):
    """The sound as a 16-bit WAV at RATE."""
    with wave.open(path, "wb") as w:
        w.setnchannels(CHANNELS)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(struct.pack(f"<{len(sound) * CHANNELS}h", *[v for frame in sound for v in frame]))
