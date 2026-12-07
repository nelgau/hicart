"""The master's picture: its frames rendered from the schedule, and encoded."""

import subprocess

import numpy as np

from .methods import METHODS

SIZE = 224                  # the size the cart shows: what's compared
PRORES = ["-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le"]   # ProRes 422 HQ


def render(frames, rows, made_by):
    """The frames the schedule asks for, Y'CbCr as decoded: a source frame as
    it is, two mixed (blend), or one made between two by a network
    (made_by: its name -> a function of (a, b, fraction))."""
    for row in rows:
        if not row.made:
            yield frames[row.a]
        elif METHODS[row.method].make == "mix":
            f = float(row.fraction)
            mix = frames[row.a].astype(np.float32) * (1 - f) + frames[row.b].astype(np.float32) * f
            yield np.rint(mix).astype(np.uint8)
        else:
            yield made_by[METHODS[row.method].make](row.a, row.b, row.fraction)


def colour_args(colour):
    args = []
    for option, key in (("-color_range", "color_range"), ("-colorspace", "color_space"),
                        ("-color_primaries", "color_primaries"), ("-color_trc", "color_transfer")):
        if colour[key] != "unknown":
            args += [option, colour[key]]
    return args


def encode(frames, width, height, pix_fmt, rate, colour, out, scale=True, sound=None):
    """Raw frames to ProRes at exactly `rate` frames a second, scaled to SIZE
    last, by area, if asked. sound: a file whose first audio stream goes
    beside the picture, as it is (16-bit PCM)."""
    video_in = ["-f", "rawvideo", "-pix_fmt", pix_fmt, "-s", f"{width}x{height}",
                "-framerate", str(rate)] + colour_args(colour) + ["-i", "-"]
    audio_in, audio_out = [], ["-an"]
    if sound:
        audio_in = ["-i", sound]
        audio_out = ["-map", "0:v", "-map", "1:a:0", "-c:a", "pcm_s16le"]
    vf = ["-vf", f"scale={SIZE}:{SIZE}:flags=area"] if scale else []
    cmd = (["ffmpeg", "-v", "error"] + video_in + audio_in + vf + PRORES + colour_args(colour) +
           audio_out + ["-y", out])
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for frame in frames:
        p.stdin.write(np.ascontiguousarray(frame).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise SystemExit(f"ffmpeg failed making {out}")
