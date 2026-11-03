"""Frames made between two by a network.

A network works in R'G'B' from 0 to 1; the frames here are Y'CbCr as
decoded, video range. So each frame goes in through the source's own
matrix (BT.709, or BT.601 for smpte170m and bt470bg) and comes back out
through it.
"""

import hashlib
import os
import time
import urllib.request

import numpy as np

from .methods import METHODS

MATRICES = {"bt709": (0.2126, 0.0722), "smpte170m": (0.299, 0.114), "bt470bg": (0.299, 0.114)}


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


def weights(network, models_dir):
    """The network's weights, downloaded once into models_dir, their hash
    checked."""
    path = os.path.join(models_dir, os.path.basename(network.URL))
    if not os.path.exists(path) or sha256(path) != network.SHA256:
        os.makedirs(models_dir, exist_ok=True)
        print(f"[master] downloading {network.URL}", flush=True)
        try:
            urllib.request.urlretrieve(network.URL, path + ".partial")
        except Exception as e:
            raise SystemExit(f"couldn't download {network.URL} ({e}): put it at {path} by hand")
        os.replace(path + ".partial", path)
        if sha256(path) != network.SHA256:
            raise SystemExit(f"{path}: not the expected file (its sha256 differs)")
    return path


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def device(asked):
    """Where a network runs: as asked, or the GPU if there is one."""
    import torch
    if asked != "auto":
        return asked
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class Timed:
    """A network's frames, counted and timed, for the line per master."""

    def __init__(self, fn):
        self.fn, self.count, self.seconds = fn, 0, 0.0

    def __call__(self, *args):
        start = time.perf_counter()
        out = self.fn(*args)
        self.seconds += time.perf_counter() - start
        self.count += 1
        return out


def networks(rows, frames, colour, on, models_dir):
    """The networks these rows need, ready on device `on`: name -> a function
    of (a, b, fraction) giving the frame between, Y'CbCr."""
    needed = {METHODS[r.method].make for r in rows if r.made} - {"mix"}
    out = {}
    if "rife-4.25" in needed:
        from . import rife_4_25
        _, _, height, width = frames.shape
        net = rife_4_25.Interpolator(weights(rife_4_25, models_dir), on, width, height)
        kr_kb = MATRICES.get(colour["color_space"], MATRICES["bt709"])

        def rife(a, b, f):
            rgb = net.between(a, to_rgb(frames[a], kr_kb), b, to_rgb(frames[b], kr_kb), f)
            return from_rgb(rgb, kr_kb)
        out["rife-4.25"] = Timed(rife)
    for name in sorted(needed & {"ema-vfi-small"}):
        from . import ema_vfi
        _, _, height, width = frames.shape
        # Its own name: rife() above reads `net` when it runs, so this mustn't rebind it.
        ema_net = ema_vfi.Interpolator(name, placed(ema_vfi, name, models_dir), on, width, height)
        kr_kb = MATRICES.get(colour["color_space"], MATRICES["bt709"])

        def ema(a, b, f, ema_net=ema_net):
            return from_rgb(ema_net.between(a, to_rgb(frames[a], kr_kb), b, to_rgb(frames[b], kr_kb), f), kr_kb)
        out[name] = Timed(ema)
    return out


def placed(network, name, models_dir):
    """Weights in a Google Drive folder (EMA-VFI's), fetched once into
    models_dir/ema-vfi/ with gdown, their hash checked. If the fetch fails
    (Google Drive can refuse a script), they can still be put there by hand."""
    file = network.FILES[name]
    path = os.path.join(models_dir, "ema-vfi", file)
    by_hand = (f"Download {file} from {network.URL} (EMA-VFI's README, \"model checkpoints\") "
               f"and put it at {path}.")
    if not os.path.exists(path):
        import gdown
        os.makedirs(os.path.dirname(path), exist_ok=True)
        print(f"[master] downloading {file} from Google Drive", flush=True)
        try:
            got = gdown.download(id=network.DRIVE_IDS[file], output=path + ".partial", quiet=False)
        except Exception as e:
            got = None
            print(f"[master] {e}", flush=True)
        if not got or not os.path.exists(path + ".partial"):
            if os.path.exists(path + ".partial"):
                os.remove(path + ".partial")
            raise SystemExit(f"{name}: couldn't download its weights. {by_hand}")
        os.replace(path + ".partial", path)
    if sha256(path) != network.SHA256[file]:
        raise SystemExit(f"{path}: not the expected file (its sha256 differs). {by_hand}")
    return path
