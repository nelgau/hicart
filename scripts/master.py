#!/usr/bin/env python3
"""
Mastering (DESIGN, "Mastering: the story"): each of Alex's Vines made into
a master per region, the picture only, by the decisions in treatments.yaml.
The cart's encode is a later step; this one decides how each clip gets from
its own times to 25 or 30 frames a second.

    uv run scripts/master.py build [--card full|test] [--region pal|ntsc] [clip ...]

builds every clip in the treatment file (or the ones named) whose master is
missing or out of date, and prints a line for each. For a clip and a region:

  masters/<card>/<region>-clean/<clip>.mov     the master: 224x224, ProRes
                                               422 HQ, exactly 25 or 30 fps
  masters/<card>/<region>-review/<clip>.mov    its review copy: the master's
                                               frames, a strip of labels under
                                               them
  masters/<card>/<region>-review/<clip>.csv    its schedule: one row per frame
                                               of the master, and at its head
                                               the fingerprint

The stages, in order:

  times      every frame of the source with its own time, an exact fraction
             of a second from the first (ffprobe). No frame rate is assumed:
             119 of the 266 have uneven spacing
  decode     the frames, at the source's size (the working resolution),
             Y'CbCr as they are, the chroma brought up to full size (ffmpeg)
  schedule   for each tick of the region's clock, k / 25 or k / 30: the rule
             for that moment (its segment's method) says which source frames
             make it, and how
  render     the frames the schedule asks for
  encode     scaled to 224 last, ProRes (ffmpeg)
  review     the master's frames again, with a strip under each: the output
             frame, the source frames it came from, the fraction between;
             and the source's sound, cut or padded to the master's length
  record     the schedule, with the fingerprint at its head, written last:
             a master is done when its schedule is there

The fingerprint is a hash of what decides the master: the source's bytes,
the clip's entry for the region, the methods' versions, and the settings.
A master whose fingerprint matches is left alone. The platform and the
tools' versions are written down beside it, but not hashed: the same build
on another machine isn't a different decision.

Methods so far: pass, drop, blend, and rife-4.25 (RIFE 4.25, a network:
scripts/rife_4_25.py; its weights downloaded once into build/models).

    --working source|<side>   the size the frames are made at, scaled to 224
                              last (default: the source's own)
    --device auto|cpu|mps|cuda   where a network runs (default: a GPU if
                              there is one); recorded, not part of the
                              fingerprint

Needs ffmpeg and ffprobe. Its Python packages (numpy, PyYAML, PyTorch) are
in pyproject.toml, pinned by uv.lock, so run it as

    uv run scripts/master.py build ...

and uv makes and keeps the environment (.venv) to match.
"""

import argparse
import bisect
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
import tempfile
from fractions import Fraction

import numpy as np
import yaml

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TREATMENTS = os.path.join(REPO, "treatments.yaml")

MASTER_SIZE = 224                   # the size the cart shows: what's compared
RATES = {"pal": 25, "ntsc": 30}     # exact: 25/1 and 30/1, never 30000/1001
REGIONS = list(RATES)

# Bumped by hand when the pipeline's output changes for the same decisions
# (a stage changed, not a method): every master's fingerprint changes.
PIPELINE = 2    # 2: the review copy has the clip's sound

# How a master is encoded: part of the fingerprint.
PRORES = ["-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le"]


# --- The methods ---------------------------------------------------------------
#
# A pair method: given the frame at or before the tick (a), the next (b, or
# None past the last), and the fraction of the way from a to b where the tick
# falls, it says which frames make the output and how far between them:
# (a, b, fraction), where a == b and fraction 0 means a source frame shown as
# it is. Rendering then mixes or interpolates; drop and pass only ever pick.
#
# Each method's name is its version: a change to what one does is a new name,
# so a decision keeps meaning what it meant (DESIGN, "Methods are named with
# their version"). The number beside it is for the fingerprint, bumped only
# to fix a mistake in it.

def drop(a, b, f):
    """The nearest source frame; halfway goes to the earlier."""
    if b is None or f <= Fraction(1, 2):
        return a, a, Fraction(0)
    return b, b, Fraction(0)


def blend(a, b, f):
    """The two frames around the tick, mixed by where it falls between them."""
    if b is None or f == 0:
        return a, a, Fraction(0)
    return a, b, f


def passthrough(a, b, f):
    """The source's frames as they are: only for a source already at the
    region's rate, every tick on a frame (checked in schedule())."""
    if f != 0:
        raise ValueError("pass: a tick falls between two frames; the source isn't at this rate")
    return a, a, Fraction(0)


# name: (version, which frames, how a frame between two is made)
METHODS = {
    "drop": (1, drop, None),
    "blend": (1, blend, "mix"),
    "pass": (1, passthrough, None),
    "rife-4.25": (1, blend, "rife-4.25"),
}


# --- The treatment file -------------------------------------------------------

ENTRY_KEYS = {"pal", "ntsc", "by", "note"}
SEGMENT_KEYS = {"frames", "method"}


def load_treatments(path):
    with open(path) as f:
        doc = yaml.safe_load(f) or {}
    if not isinstance(doc, dict):
        raise SystemExit(f"{path}: expected a clip name for each entry")
    for clip, entry in doc.items():
        if not isinstance(clip, str):
            raise SystemExit(f"{path}: {clip!r} isn't a string: quote the clip's name")
        if not isinstance(entry, dict):
            raise SystemExit(f"{path}: {clip}: expected pal, ntsc, by")
        unknown = set(entry) - ENTRY_KEYS
        if unknown:
            raise SystemExit(f"{path}: {clip}: unknown keys {sorted(unknown)}")
    return doc


def segments(clip, region, rule, n):
    """The clip's rule for a region, as segments covering its n source
    frames in order: [(first, last, method, params)]. A rule is a method's
    name; a mapping with its method and parameters; or a list of those, each
    with the source frames it covers ("0-71", "94-": to the end)."""
    where = f"{clip}: {region}"
    if rule is None:
        raise SystemExit(f"{where}: no rule")
    if isinstance(rule, str):
        rule = [{"method": rule, "frames": "0-"}]
    elif isinstance(rule, dict):
        rule = [{"frames": "0-", **rule}]
    out = []
    expect = 0
    for seg in rule:
        if not isinstance(seg, dict) or "method" not in seg or "frames" not in seg:
            raise SystemExit(f"{where}: each segment needs frames and a method")
        name = seg["method"]
        if name not in METHODS:
            raise SystemExit(f"{where}: unknown method {name!r} (known: {', '.join(METHODS)})")
        first, _, last = str(seg["frames"]).partition("-")
        first = int(first)
        last = int(last) if last else n - 1
        if first != expect or last < first or last >= n:
            raise SystemExit(f"{where}: segments must cover frames 0 to {n - 1} in order, "
                             f"each once (got {seg['frames']})")
        params = {k: v for k, v in seg.items() if k not in SEGMENT_KEYS}
        out.append((first, last, name, params))
        expect = last + 1
    if expect != n:
        raise SystemExit(f"{where}: segments end at frame {expect - 1}, the clip has {n}")
    return out


# --- The source ---------------------------------------------------------------

def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, **kw)


def probe(src):
    """The source's frames' times, exact, from the first; its size; its colour."""
    out = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                          "-show_entries", "stream=width,height,time_base,color_range,color_space,"
                          "color_primaries,color_transfer:frame=best_effort_timestamp",
                          "-of", "json", src]).stdout)
    s = out["streams"][0]
    tb = Fraction(s["time_base"])
    ts = [int(fr["best_effort_timestamp"]) for fr in out["frames"]]
    times = [(t - ts[0]) * tb for t in ts]
    if any(b <= a for a, b in zip(times, times[1:])):
        raise SystemExit(f"{src}: frame times don't increase")
    colour = {k: s.get(k, "unknown") for k in ("color_range", "color_space", "color_primaries", "color_transfer")}
    return times, s["width"], s["height"], colour


def decode(src, w, h, n):
    """Every frame, in presentation order, Y'CbCr 4:4:4, at w x h (scaled by
    area if that isn't the source's size): (n, 3, h, w) uint8."""
    raw = run(["ffmpeg", "-v", "error", "-i", src, "-an", "-fps_mode", "passthrough",
               "-vf", f"scale={w}:{h}:flags=area", "-pix_fmt", "yuv444p", "-f", "rawvideo", "-"]).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, 3, h, w)
    if len(frames) != n:
        raise SystemExit(f"{src}: decoded {len(frames)} frames, its times say {n}")
    return frames


def length(times):
    """How long the clip lasts: its last frame shown as long as the one
    before it. (DESIGN, "Open": provisional.)"""
    return times[-1] + (times[-1] - times[-2])


# --- The schedule -------------------------------------------------------------

def schedule(times, segs, rate, where):
    """A row per tick of the region's clock: (tick, method, a, b, fraction)."""
    ticks = math.floor(length(times) * rate + Fraction(1, 2))
    rows = []
    for k in range(ticks):
        t = Fraction(k, rate)
        a = bisect.bisect_right(times, t) - 1
        b = a + 1 if a + 1 < len(times) else None
        f = (t - times[a]) / (times[b] - times[a]) if b is not None else Fraction(0)
        # The earlier frame's segment decides (DESIGN, "Segments").
        name = next(s[2] for s in segs if s[0] <= a <= s[1])
        try:
            ra, rb, rf = METHODS[name][1](a, b, f)
        except ValueError as e:
            raise SystemExit(f"{where}: tick {k}: {e}")
        rows.append((k, name, ra, rb, rf))
    if any(name == "pass" for _, name, *_ in rows) and ticks != len(times):
        raise SystemExit(f"{where}: pass: the source has {len(times)} frames, the region's clock "
                         f"{ticks}: it isn't at this rate")
    return rows


def render(frames, rows, made_by):
    """The frames the schedule asks for: a source frame as it is, two mixed
    (blend), or one made between two by an interpolator (made_by: its
    name -> a function (a, b, fraction) -> frame), in Y'CbCr as decoded."""
    for _, name, a, b, f in rows:
        if a == b:
            yield frames[a]
        elif METHODS[name][2] == "mix":
            mix = frames[a].astype(np.float32) * float(1 - f) + frames[b].astype(np.float32) * float(f)
            yield np.rint(mix).astype(np.uint8)
        else:
            yield made_by[METHODS[name][2]](a, b, f)


# --- Interpolators --------------------------------------------------------------
#
# A network works in R'G'B' from 0 to 1; the frames here are Y'CbCr as
# decoded, video range. So each frame in goes through the source's own
# matrix (BT.709, or BT.601 for smpte170m and bt470bg), and the frame out
# comes back through it.

MATRICES = {"bt709": (0.2126, 0.0722), "smpte170m": (0.299, 0.114), "bt470bg": (0.299, 0.114)}


def matrix(colour):
    return MATRICES.get(colour["color_space"], MATRICES["bt709"])


def to_rgb(frame, kr_kb):
    kr, kb = kr_kb
    kg = 1 - kr - kb
    y = (frame[0].astype(np.float32) - 16) / 219
    pb = (frame[1].astype(np.float32) - 128) / 224
    pr = (frame[2].astype(np.float32) - 128) / 224
    r = y + 2 * (1 - kr) * pr
    b = y + 2 * (1 - kb) * pb
    g = (y - kr * r - kb * b) / kg
    return np.stack([r, g, b])


def from_rgb(rgb, kr_kb):
    kr, kb = kr_kb
    kg = 1 - kr - kb
    r, g, b = rgb
    y = kr * r + kg * g + kb * b
    pb = (b - y) / (2 * (1 - kb))
    pr = (r - y) / (2 * (1 - kr))
    out = np.stack([16 + 219 * y, 128 + 224 * pb, 128 + 224 * pr])
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


MODELS = os.path.join(REPO, "build", "models")


def weights(module):
    """The network's weights, downloaded once into build/models (ignored),
    their hash checked."""
    import urllib.request
    path = os.path.join(MODELS, os.path.basename(module.URL))
    if not os.path.exists(path) or sha256_file(path) != module.SHA256:
        os.makedirs(MODELS, exist_ok=True)
        print(f"[master] downloading {module.URL}", flush=True)
        try:
            urllib.request.urlretrieve(module.URL, path + ".partial")
        except Exception as e:
            raise SystemExit(f"couldn't download {module.URL} ({e}): put it at {path} by hand")
        os.replace(path + ".partial", path)
        if sha256_file(path) != module.SHA256:
            raise SystemExit(f"{path}: not the expected file (sha256 differs)")
    return path


def pick_device(asked):
    import torch
    if asked != "auto":
        return asked
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class Timed:
    """An interpolator's calls, counted and timed, for the line per master."""

    def __init__(self, fn):
        self.fn, self.count, self.seconds = fn, 0, 0.0

    def __call__(self, *args):
        import time
        start = time.perf_counter()
        out = self.fn(*args)
        self.seconds += time.perf_counter() - start
        self.count += 1
        return out


def interpolators(rows, frames, colour, device):
    """The interpolators this master's rows need, by name."""
    needed = {METHODS[name][2] for _, name, a, b, _ in rows if a != b} - {None, "mix"}
    out = {}
    if "rife-4.25" in needed:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import rife_4_25
        _, _, h, w = frames.shape
        net = rife_4_25.Interpolator(weights(rife_4_25), device, w, h)
        kr_kb = matrix(colour)

        def rife(a, b, f):
            rgb = net.between(a, to_rgb(frames[a], kr_kb), b, to_rgb(frames[b], kr_kb), f)
            return from_rgb(rgb, kr_kb)
        out["rife-4.25"] = Timed(rife)
    return out


# --- Encoding -----------------------------------------------------------------

def colour_args(colour):
    args = []
    for opt, key in (("-color_range", "color_range"), ("-colorspace", "color_space"),
                     ("-color_primaries", "color_primaries"), ("-color_trc", "color_transfer")):
        if colour[key] != "unknown":
            args += [opt, colour[key]]
    return args


REVIEW_SOUND_RATE = 48000


def has_sound(src):
    out = run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
               "-of", "csv=p=0", src]).stdout.strip()
    return bool(out)


def encode(frames, w, h, pix_fmt, rate, colour, out, scale=True, sound=None):
    """Raw frames to ProRes at exactly `rate` frames a second; scaled to the
    master's size last, by area, if asked. `sound`: (source, samples): the
    source's sound beside it, cut or padded with silence to exactly that
    many samples at REVIEW_SOUND_RATE, as the seam does for the card
    (DESIGN, "The seam"); uncompressed, so nothing moves it."""
    vf = ["-vf", f"scale={MASTER_SIZE}:{MASTER_SIZE}:flags=area"] if scale else []
    audio_in, audio_out = [], ["-an"]
    if sound:
        src, samples = sound
        audio_in = ["-i", src]
        audio_out = ["-map", "0:v", "-map", "1:a:0",
                     "-af", f"aresample={REVIEW_SOUND_RATE},apad=whole_len={samples},atrim=end_sample={samples}",
                     "-c:a", "pcm_s16le"]
    cmd = (["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", pix_fmt, "-s", f"{w}x{h}",
            "-framerate", str(rate)] + colour_args(colour) + ["-i", "-"] + audio_in + vf + PRORES +
           colour_args(colour) + audio_out + ["-y", out])
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    count = 0
    for fr in frames:
        p.stdin.write(np.ascontiguousarray(fr).tobytes())
        count += 1
    p.stdin.close()
    if p.wait() != 0:
        raise SystemExit(f"ffmpeg failed making {out}")
    return count


# --- The review copy ----------------------------------------------------------
#
# A strip under the picture, its layout fixed: only the digits change, like
# timecode on a monitor (Nelson: not "boiling" in the corner). The glyphs
# are drawn here, 5x7, so the copy is the same on any machine.

GLYPHS = {
    "0": [" ### ", "#   #", "#  ##", "# # #", "##  #", "#   #", " ### "],
    "1": ["  #  ", " ##  ", "  #  ", "  #  ", "  #  ", "  #  ", " ### "],
    "2": [" ### ", "#   #", "    #", "   # ", "  #  ", " #   ", "#####"],
    "3": ["#####", "   # ", "  #  ", "   # ", "    #", "#   #", " ### "],
    "4": ["   # ", "  ## ", " # # ", "#  # ", "#####", "   # ", "   # "],
    "5": ["#####", "#    ", "#### ", "    #", "    #", "#   #", " ### "],
    "6": ["  ## ", " #   ", "#    ", "#### ", "#   #", "#   #", " ### "],
    "7": ["#####", "    #", "   # ", "  #  ", " #   ", " #   ", " #   "],
    "8": [" ### ", "#   #", "#   #", " ### ", "#   #", "#   #", " ### "],
    "9": [" ### ", "#   #", "#   #", " ####", "    #", "   # ", " ##  "],
    ".": ["     ", "     ", "     ", "     ", "     ", " ##  ", " ##  "],
    "-": ["     ", "     ", "     ", "#####", "     ", "     ", "     "],
    ">": ["     ", " #   ", " ##  ", " ### ", " ##  ", " #   ", "     "],
    " ": ["     "] * 7,
}
STRIP = 12                  # the strip's height under the picture
PITCH = 6                   # a glyph and a column of space
TEXT_X, TEXT_Y = 14, 3      # where the text starts; the mark sits before it
BLACK, TEXT, MARK = 16, 200, 235    # luma, video range (16 to 235)


def label(k, a, b, f):
    """`061  072 > 073  .40` for a frame made between two; `062  073 > ---
    ---` for a source frame as it is."""
    if a == b:
        return f"{k:03d}  {a:03d} > ---  ---"
    return f"{k:03d}  {a:03d} > {b:03d}  .{min(99, round(f * 100)):02d}"


def strip(k, a, b, f):
    """The strip for one frame: (3, STRIP, MASTER_SIZE) uint16, Y'CbCr at
    16 bits (the master's 10, shifted up), the chroma neutral."""
    s = np.zeros((3, STRIP, MASTER_SIZE), np.uint16)
    s[0] = BLACK << 8
    s[1:] = 128 << 8
    y = s[0]
    for i, ch in enumerate(label(k, a, b, f)):
        for r, line in enumerate(GLYPHS[ch]):
            for c, px in enumerate(line):
                if px == "#":
                    y[TEXT_Y + r, TEXT_X + i * PITCH + c] = TEXT << 8
    # The mark: filled for a frame made between two, an outline for a real one.
    y[TEXT_Y:TEXT_Y + 7, 3:10] = MARK << 8
    if a == b:
        y[TEXT_Y + 1:TEXT_Y + 6, 4:9] = BLACK << 8
    return s


def review(master, rows, rate, colour, out, src):
    """The master's own frames, read back, each with its strip under it; and
    the source's sound, fitted to the master's length (Nelson: so the
    picture can be judged against it: a clip's jerks may be on the beat)."""
    raw = run(["ffmpeg", "-v", "error", "-i", master, "-f", "rawvideo", "-pix_fmt", "yuv444p16le", "-"]).stdout
    frames = np.frombuffer(raw, "<u2").reshape(-1, 3, MASTER_SIZE, MASTER_SIZE)
    if len(frames) != len(rows):
        raise SystemExit(f"{master}: {len(frames)} frames read back, the schedule has {len(rows)}")
    tall = (np.concatenate([fr, strip(k, a, b, f)], axis=1)
            for fr, (k, _, a, b, f) in zip(frames, rows))
    samples = len(rows) * REVIEW_SOUND_RATE // rate
    sound = (src, samples) if has_sound(src) else None
    encode(tall, MASTER_SIZE, MASTER_SIZE + STRIP, "yuv444p16le", rate, colour, out, scale=False, sound=sound)


# --- Building -----------------------------------------------------------------

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fingerprint(source_hash, region, rule, segs, working):
    what = {
        "pipeline": PIPELINE,
        "source": source_hash,
        "region": region,
        "rate": RATES[region],
        "rule": rule,
        "methods": {name: METHODS[name][0] for _, _, name, _ in segs},
        "master": {"size": MASTER_SIZE, "codec": PRORES, "working": working, "scale": "area"},
    }
    return hashlib.sha256(json.dumps(what, sort_keys=True).encode()).hexdigest()


def recorded_fingerprint(csv_path):
    try:
        with open(csv_path) as f:
            for line in f:
                if line.startswith("# fingerprint: "):
                    return line.split(": ", 1)[1].strip()
                if not line.startswith("#"):
                    break
    except FileNotFoundError:
        pass
    return None


def tool_version(tool):
    return run([tool, "-version"]).stdout.decode().splitlines()[0]


def build(clip, region, entry, sources, out_dir, force, working, device):
    src = os.path.join(sources, clip + ".mp4")
    clean_dir = os.path.join(out_dir, f"{region}-clean")
    review_dir = os.path.join(out_dir, f"{region}-review")
    master = os.path.join(clean_dir, clip + ".mov")
    copy = os.path.join(review_dir, clip + ".mov")
    csv = os.path.join(review_dir, clip + ".csv")
    if not os.path.exists(src):
        raise SystemExit(f"{clip}: no source at {src}")

    times, w, h, colour = probe(src)
    rule = entry.get(region)
    segs = segments(clip, region, rule, len(times))
    source_hash = sha256_file(src)
    fp = fingerprint(source_hash, region, rule, segs, working)
    if (not force and recorded_fingerprint(csv) == fp
            and os.path.exists(master) and os.path.exists(copy)):
        print(f"[master] {region} {clip}: up to date")
        return

    rate = RATES[region]
    rows = schedule(times, segs, rate, f"{clip}: {region}")
    ww, wh = (w, h) if working == "source" else (int(working), int(working))
    frames = decode(src, ww, wh, len(times))
    made_by = interpolators(rows, frames, colour, device)
    os.makedirs(clean_dir, exist_ok=True)
    os.makedirs(review_dir, exist_ok=True)
    # Made under temporary names and moved into place, the schedule last: an
    # interrupted build never looks done.
    with tempfile.TemporaryDirectory(dir=out_dir) as tmp:
        t_master = os.path.join(tmp, "master.mov")
        t_copy = os.path.join(tmp, "review.mov")
        t_csv = os.path.join(tmp, "schedule.csv")
        encode(render(frames, rows, made_by), ww, wh, "yuv444p", rate, colour, t_master)
        review(t_master, rows, rate, colour, t_copy, src)
        with open(t_csv, "w") as f:
            f.write(f"# fingerprint: {fp}\n")
            f.write(f"# clip: {clip}\n# region: {region}, {rate} fps\n")
            f.write(f"# rule: {json.dumps(rule)}\n")
            f.write(f"# source: {source_hash}, {len(times)} frames, {w}x{h}, {float(length(times)):.4f} s\n")
            f.write(f"# working size: {ww}x{wh}\n")
            f.write(f"# review copy's sound: the source's, cut or padded to "
                    f"{len(rows) * REVIEW_SOUND_RATE // rate} samples at {REVIEW_SOUND_RATE} Hz\n"
                    if has_sound(src) else "# review copy's sound: none (the source has none)\n")
            f.write(f"# made with: {tool_version('ffmpeg')}; numpy {np.__version__}; "
                    f"Python {platform.python_version()}; {platform.platform()}\n")
            f.write("out,time,method,a,b,fraction\n")
            for k, name, a, b, fr in rows:
                f.write(f"{k},{float(Fraction(k, rate)):.6f},{name},{a},{b},{float(fr):.6f}\n")
        os.replace(t_master, master)
        os.replace(t_copy, copy)
        os.replace(t_csv, csv)

    made = sum(1 for _, _, a, b, _ in rows if a != b)
    shown = len({a for _, _, a, b, _ in rows if a == b})
    methods = ", ".join(dict.fromkeys(name for _, name, *_ in rows))
    print(f"[master] {region} {clip}: {methods}; {len(times)} frames in, {len(rows)} out "
          f"({len(rows) / rate:.3f} s), {made} made, {shown} source frames shown")
    for name, t in made_by.items():
        if t.count:
            print(f"[master]   {name}: {t.count} frames at {ww}x{wh} on {device} in {t.seconds:.1f} s, "
                  f"{t.seconds / t.count * 1000:.0f} ms a frame")


def main():
    ap = argparse.ArgumentParser(description="Make masters from Alex's Vines (DESIGN, \"Mastering\").")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="make the masters that are missing or out of date")
    b.add_argument("clips", nargs="*", help="only these clips (default: every clip in the treatment file)")
    b.add_argument("--card", default="full", choices=["full", "test"],
                   help="sources from media/<card>/vines, masters into masters/<card>")
    b.add_argument("--region", choices=REGIONS, help="only this region (default: both)")
    b.add_argument("--treatments", default=TREATMENTS)
    b.add_argument("--force", action="store_true", help="make them even if up to date")
    b.add_argument("--working", default="source",
                   help="the size the frames are made at: source (default), or a side in pixels, e.g. 224")
    b.add_argument("--device", default="auto", choices=["auto", "cpu", "mps", "cuda"],
                   help="where a network runs (default: the GPU if there is one)")
    args = ap.parse_args()

    treatments = load_treatments(args.treatments)
    sources = os.path.join(REPO, "media", args.card, "vines")
    out_dir = os.path.join(REPO, "masters", args.card)
    clips = args.clips or list(treatments)
    if args.working != "source" and not args.working.isdigit():
        raise SystemExit(f"--working: source, or a side in pixels (got {args.working})")
    needs_net = any(isinstance(e.get(r), (str, dict, list)) and "rife" in json.dumps(e.get(r))
                    for c, e in treatments.items() if c in clips for r in REGIONS)
    device = pick_device(args.device) if needs_net else "none"
    for clip in clips:
        if clip not in treatments:
            raise SystemExit(f"{clip}: not in {args.treatments}")
        for region in ([args.region] if args.region else REGIONS):
            if region in treatments[clip]:
                build(clip, region, treatments[clip], sources, out_dir, args.force, args.working, device)


if __name__ == "__main__":
    main()
