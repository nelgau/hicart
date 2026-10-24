#!/usr/bin/env python3
"""
A Vine's sound, made from Alex's .mp4 for the card (DESIGN, "What we do to
Alex's Vines"). Every change to his sound happens here, one named stage at
a time; libdragon's audioconv64 only converts the result to the console's
format.

    scripts/vine-sound.py <source.mp4> <picture.m1v> <out_dir>

writes <out_dir>/<source's name>.wav64 and prints one line about the clip.
The picture is the one already encoded from the same source: the sound is
made to its length, and takes a seek point at each of its I-frames.

The stages, in order:

  decode     the source's sound, resampled to 48 kHz, stereo (ffmpeg)
  the seam   cut, or padded with silence, to the picture's exact length
             (DESIGN, "The seam")
  the fades  FADE_MS in where the sound begins, and out where it ends, so a
             loop doesn't click (NOTES, 2026-10-23, "The loop's click");
             not for a clip on LOOPS_AS_MADE
  convert    to .wav64: 32 kHz mono, VADPCM, a seek point at each of the
             picture's I-frames (audioconv64)

The line printed per clip says where its sound begins and ends, and how
its end meets its start: a clip whose join looks seamless says LISTEN, for
Nelson to hear whether it was made to loop. One that was goes on
LOOPS_AS_MADE.

Run by scripts/encode-media.sh, with N64_INST pointing at the tools it
built from the libdragon submodule. Plain Python and the tools; no
packages.
"""

import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import wave

RATE = 48000            # the sound between the stages: what ffmpeg decodes to
CHANNELS = 2
CART_RATE = 32000       # the sound on the card (audioconv64 resamples to it)

FADE_MS = 5             # the fades' length

# Clips whose end runs into their start as made: they loop as they are,
# and get no fades. By name (the source's, without .mp4). None so far.
LOOPS_AS_MADE = set()

# MPEG-1's frame rates, by the code in its sequence header.
MPEG1_RATES = {1: 24000 / 1001, 2: 24, 3: 25, 4: 30000 / 1001, 5: 30, 6: 50, 7: 60000 / 1001, 8: 60}


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


# --- What the picture says ----------------------------------------------------

def picture_frames(m1v):
    """How many frames the encoded picture has (ffprobe counts them)."""
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
               "-show_entries", "stream=nb_read_frames", "-of", "default=noprint_wrappers=1:nokey=1", m1v])
    return int(out.split()[0])


def picture_rate(m1v):
    """The frame rate the picture plays at: its MPEG-1 sequence header's."""
    data = open(m1v, "rb").read(4096)
    at = data.find(b"\x00\x00\x01\xb3")
    assert at >= 0, f"{m1v}: no MPEG-1 sequence header"
    return MPEG1_RATES[data[at + 7] & 0x0F]


def picture_i_frames(m1v):
    """The picture's I-frames, by index: where it can be seeked to."""
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_frames",
               "-show_entries", "frame=key_frame,pict_type,pkt_pos,pkt_size", "-of", "json", m1v])
    frames = json.loads(out).get("frames", [])
    return [i for i, f in enumerate(frames)
            if f.get("pict_type") == "I" and 0 <= int(f.get("pkt_pos", -1)) <= 0xFFFFFFFF]


def source_rate(mp4):
    """The source's average frame rate, as videoconv64's analysis reads it.
    The seek points' times are taken at this rate (as videoconv64 took
    them), not the picture's own."""
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0",
               "-show_entries", "stream=avg_frame_rate", "-of", "json", mp4])
    num, _, den = json.loads(out)["streams"][0]["avg_frame_rate"].partition("/")
    return float(num) / float(den) if den and float(den) != 0 else float(num)


def source_audio_stream(mp4):
    """The index of the source's audio stream."""
    out = run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "json", mp4])
    streams = json.loads(out).get("streams", [])
    assert len(streams) == 1, f"{mp4}: {len(streams)} audio streams, expected 1"
    return streams[0]["index"]


# --- The stages -----------------------------------------------------------------

def decode(mp4):
    """The source's sound, resampled to RATE, stereo: interleaved 16-bit
    samples, as a list of frames of CHANNELS values."""
    with tempfile.TemporaryDirectory() as tmp:
        raw = os.path.join(tmp, "decoded.raw")
        subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-y", "-v", "error",
                        "-i", mp4, "-vn", "-map", f"0:{source_audio_stream(mp4)}",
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
    last and first 10 ms. A small jump with the levels close looks like a
    seamless loop."""
    mono = [sum(frame) / len(frame) for frame in sound[begins:ends + 1]]
    steps = sorted(abs(b - a) for a, b in zip(mono, mono[1:]))
    p99 = steps[len(steps) * 99 // 100] if steps else 0
    jump = abs(mono[-1] - mono[0])
    ten_ms = RATE // 100

    def level(part):
        rms = math.sqrt(sum(v * v for v in part) / len(part))
        return 20 * math.log10(max(rms, 1) / 32768)
    end_db, start_db = level(mono[-ten_ms:]), level(mono[:ten_ms])
    seamless = jump <= p99 and abs(end_db - start_db) < 3
    return jump, p99, end_db, start_db, seamless


def convert(sound, i_frames, seek_fps, name, out_dir):
    """To <out_dir>/<name>.wav64, by audioconv64: resampled to CART_RATE,
    mono, VADPCM, with a seek point at the time of each I-frame."""
    audioconv64 = os.path.join(os.environ["N64_INST"], "bin", "audioconv64")
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, name + ".wav")
        with wave.open(wav, "wb") as w:
            w.setnchannels(CHANNELS)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(struct.pack(f"<{len(sound) * CHANNELS}h", *[v for frame in sound for v in frame]))
        seekfile = os.path.join(tmp, name + ".seek.txt")
        with open(seekfile, "w") as f:
            for frame in i_frames:
                f.write(timecode(frame / seek_fps) + "\n")
        subprocess.run([audioconv64, "-o", out_dir, "--wav-resample", str(CART_RATE), "--wav-mono",
                        "--wav-seek", seekfile, wav], check=True, capture_output=True)


def timecode(seconds):
    """MM:SS.mmm (H:MM:SS.mmm from an hour), to the millisecond, as
    audioconv64's --wav-seek reads it."""
    ms = int(max(seconds, 0) * 1000 + 0.5)
    h, rest = divmod(ms // 1000, 3600)
    m, s = divmod(rest, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}.{ms % 1000:03d}"
    return f"{m:02d}:{s:02d}.{ms % 1000:03d}"


# --- One clip -----------------------------------------------------------------------

def main():
    mp4, m1v, out_dir = sys.argv[1:4]
    name = os.path.splitext(os.path.basename(mp4))[0]
    frames, fps = picture_frames(m1v), picture_rate(m1v)

    sound = decode(mp4)
    decoded = len(sound)
    sound = the_seam(sound, frames, fps)
    begins, ends = where_the_sound_is(sound)
    assert begins is not None, f"{name}: no sound at all"
    joins = how_it_joins(sound, begins, ends)
    fades = name not in LOOPS_AS_MADE
    if fades:
        sound = the_fades(sound, begins, ends)
    convert(sound, picture_i_frames(m1v), source_rate(mp4), name, out_dir)

    seam_ms = (len(sound) - decoded) * 1000 / RATE
    jump, p99, end_db, start_db, seamless = joins
    print(f"[sound] {name}: {len(sound) / RATE:.3f} s, the seam {'padded' if seam_ms >= 0 else 'cut'} "
          f"{abs(seam_ms):.1f} ms; the sound from {begins * 1000 / RATE:.1f} to {(ends + 1) * 1000 / RATE:.1f} ms; "
          f"its end {end_db:+.1f} dB into its start {start_db:+.1f} dB, a jump of {jump:.0f} (p99 step {p99:.0f})"
          f"{'' if fades else '; no fades (LOOPS_AS_MADE)'}"
          f"{'; LISTEN: its end may run into its start' if seamless else ''}")


if __name__ == "__main__":
    main()
