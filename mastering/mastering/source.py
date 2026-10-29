"""A source: its frames' own times, its size and colour, and its frames."""

import json
import subprocess
from fractions import Fraction
from typing import NamedTuple

import numpy as np


class Source(NamedTuple):
    times: list         # each frame's time, exact, in seconds from the first
    width: int
    height: int
    colour: dict        # ffprobe's color_range, color_space, color_primaries, color_transfer


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True).stdout


def probe(path):
    out = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                          "-show_entries", "stream=width,height,time_base,color_range,color_space,"
                          "color_primaries,color_transfer:frame=best_effort_timestamp",
                          "-of", "json", path]))
    stream = out["streams"][0]
    time_base = Fraction(stream["time_base"])
    stamps = [int(f["best_effort_timestamp"]) for f in out["frames"]]
    times = [(s - stamps[0]) * time_base for s in stamps]
    if any(b <= a for a, b in zip(times, times[1:])):
        raise SystemExit(f"{path}: its frames' times don't increase")
    colour = {k: stream.get(k, "unknown")
              for k in ("color_range", "color_space", "color_primaries", "color_transfer")}
    return Source(times, stream["width"], stream["height"], colour)


def frames(path, width, height, count):
    """Every frame, in presentation order, Y'CbCr 4:4:4 as decoded, scaled by
    area to width x height if that isn't the source's size: (count, 3,
    height, width) uint8."""
    raw = run(["ffmpeg", "-v", "error", "-i", path, "-an", "-fps_mode", "passthrough",
               "-vf", f"scale={width}:{height}:flags=area", "-pix_fmt", "yuv444p", "-f", "rawvideo", "-"])
    out = np.frombuffer(raw, np.uint8).reshape(-1, 3, height, width)
    if len(out) != count:
        raise SystemExit(f"{path}: decoded {len(out)} frames; its times say {count}")
    return out
