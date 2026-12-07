#!/usr/bin/env python3
"""
The easter egg's media (DESIGN, "The easter egg"), from its sources into a
card's egg/ folder. Its sources live outside the repo, in media/full/egg/
(DESIGN, "The feed: a list on the card": the dev and full cards hold the
egg; the test card never does).

    cards/scripts/egg-media.py <sources: media/full/egg> <out: the card's egg/>

The stages, in order:

  the frames   egg.gif's frames, each scaled to a third (ffmpeg, Lanczos),
               to frame-NN.sprite, RGBA16 (mksprite). The screen draws them
               at the GIF's own pace: FRAMES frames, FRAME_MS each, checked
               here.
  the song     egg.mp3, decoded (ffmpeg, 48 kHz, stereo) and converted to
               song.wav64: 32 kHz, stereo, VADPCM, looping (audioconv64)

Run by cards/scripts/encode-media.sh, with N64_INST pointing at the tools it built
from the libdragon submodule. Plain Python and the tools; no packages.
"""

import glob
import json
import os
import subprocess
import sys
import tempfile

FRAMES = 50             # egg.gif's frames: the screen draws this many (src/screens/egg.c)
FRAME_MS = 100          # each, for this long
WIDTH, HEIGHT = 92, 68  # a third of the GIF's 277x206, so four copies orbit on 320x240

RATE = 48000            # the song between the stages
CART_RATE = 32000       # the song on the card


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def tool(name):
    return os.path.join(os.environ["N64_INST"], "bin", name)


def the_frames(gif, out):
    """egg.gif's frames, scaled, each a sprite. The GIF must be what the
    screen expects: FRAMES frames at FRAME_MS each."""
    probe = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                            "-show_entries", "stream=nb_read_frames,avg_frame_rate", "-of", "json", gif]))
    stream = probe["streams"][0]
    frames = int(stream["nb_read_frames"])
    num, _, den = stream["avg_frame_rate"].partition("/")
    ms = 1000 * float(den or 1) / float(num)
    assert frames == FRAMES and abs(ms - FRAME_MS) < 0.5, \
        f"{gif}: {frames} frames at {ms:.1f} ms, the screen expects {FRAMES} at {FRAME_MS}"
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-v", "error", "-i", gif,
                        "-vf", f"scale={WIDTH}:{HEIGHT}:flags=lanczos", "-fps_mode", "passthrough",
                        os.path.join(tmp, "frame-%02d.png")], check=True)
        pngs = sorted(glob.glob(os.path.join(tmp, "frame-*.png")))
        assert len(pngs) == FRAMES, f"{gif}: ffmpeg wrote {len(pngs)} frames, not {FRAMES}"
        for i, png in enumerate(pngs):
            numbered = os.path.join(tmp, f"frame-{i:02d}.png")
            os.rename(png, numbered)
            subprocess.run([tool("mksprite"), "--format", "RGBA16", "--output", out, numbered],
                           check=True, capture_output=True)


def the_song(mp3, out):
    """egg.mp3 to song.wav64: 32 kHz, stereo, VADPCM, looping."""
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "song.wav")
        subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-v", "error", "-i", mp3, "-vn",
                        "-c:a", "pcm_s16le", "-ar", str(RATE), "-ac", "2", "-f", "wav", wav], check=True)
        subprocess.run([tool("audioconv64"), "-o", out, "--wav-resample", str(CART_RATE),
                        "--wav-loop", "true", wav], check=True, capture_output=True)


def main():
    sources, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    the_frames(os.path.join(sources, "egg.gif"), out)
    the_song(os.path.join(sources, "egg.mp3"), out)
    print(f"[egg] {FRAMES} frames of {WIDTH}x{HEIGHT} and the song, into {out}")


if __name__ == "__main__":
    main()
