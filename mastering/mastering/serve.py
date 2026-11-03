"""The review page (DESIGN, "Reviewing"): a small server on the Mac, the
page in Safari, which plays ProRes.

    master review [--card full|test] [--port 8064] [--lan]

prints the page's address. The page asks this server for the clips, in
the order to look at them (`triage`), and for each clip its entry, its
cuts and the masters' schedules; it plays the comparison copies, the
review copies and the originals from here. Its buttons ask the server to
change treatments.yaml or cuts.yaml, which it does (treatments.change,
cuts.change: only those lines), and to make that clip's masters again,
one at a time, in the background.

The address carries a key, so another computer on the same network (an
Airbnb's Wi-Fi) can't change the files: the page keeps it in a cookie.
`--lan` listens on the network, for the phone; without it, only this
computer can open the page.

A browser that can't play ProRes (a phone, perhaps) is sent a copy it
can, H.264 or VP9, made when first asked for and kept in build/review/.
"""

import csv
import json
import mimetypes
import os
import queue
import re
import secrets
import socket
import subprocess
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import cuts, ratings, seed, source, timing, treatments
from .build import COMPARED, RATES, Outputs, compared, conformed, long_holes
from .interpolate import device

PAGE = Path(__file__).with_name("page.html")
ORDER_JS = Path(__file__).with_name("order.js")     # the flip simulator's order, as the cart makes it
KINDS = ("clean", "review", "compare")
CLIP_NAME = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}\.[A-Za-z0-9]+$")
PROXIES = {     # for a browser without ProRes: what it's sent instead
    "mp4": ["-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"],
    "webm": ["-c:v", "libvpx-vp9", "-crf", "16", "-b:v", "0", "-deadline", "realtime", "-cpu-used", "8",
             "-pix_fmt", "yuv420p", "-c:a", "libopus", "-b:a", "160k"],
}


class Review:
    """What the page reads and changes: the files, and the build queue."""

    def __init__(self, project, repo, card, working, device_name):
        self.project, self.repo, self.card = project, repo, card
        self.working, self.device_name, self.on = working, device_name, None
        self.treatments = project / "treatments.yaml"
        self.timing = project / "timing.yaml"
        self.cuts = project / "cuts.yaml"
        self.ratings = project / "ratings.yaml"
        self.sources = repo / "media" / card / "vines"
        self.outputs = Outputs(project / "build", card)
        self.proxies = self.outputs.review / "browser"      # copies for a browser without ProRes
        study = project / "studies" / "clips"
        self.measures = {r["clip"]: r for r in csv.DictReader(open(study / "clips-video.csv"))}
        self.what = {r["clip"]: r["what"] for r in csv.DictReader(open(study / "descriptions.csv"))}
        self.writing = threading.Lock()     # one change to the files at a time
        self.jobs = queue.Queue()
        self.running, self.waiting, self.done = None, [], []
        self.proxy_locks = {}
        self.cache = {}
        threading.Thread(target=self.work, daemon=True).start()

    def read(self, what, path):
        """A file read by `what` (treatments.load, ...), read again only when
        it changes: the page asks often, and the files are long."""
        try:
            stamp = os.stat(path).st_mtime_ns
        except FileNotFoundError:
            stamp = None
        key = (what.__module__, what.__name__, str(path))
        if key not in self.cache or self.cache[key][0] != stamp:
            self.cache[key] = (stamp, what(str(path)))
        return self.cache[key][1]

    # What's on the card, and in what order to look.

    def clips(self):
        entries = self.read(treatments.load, self.treatments)
        times = self.read(timing.load, self.timing)
        noted = self.read(cuts.notes, self.cuts)
        checked = self.read(cuts.checked, self.cuts)
        rated = self.read(ratings.load, self.ratings)
        out = []
        for clip, entry in entries.items():
            if not (self.sources / f"{clip}.mp4").exists():
                continue
            found = noted.get(clip, [])
            flags = self.flags(clip, times.get(clip))
            borderline = sum("borderline" in note for _, note in found)
            out.append({
                "clip": clip, "what": self.what.get(clip, ""), "flags": flags,
                "pal": entry.get("pal"), "ntsc": entry.get("ntsc"),
                "accepted": sorted(treatments.accepted(entry)),
                "cuts": len(found), "borderline": borderline, "checked": clip in checked,
                # Each region's own pass (11-01): where the clip sits in it.
                "groups": {r: triage(entry, flags, len(found), borderline, r) for r in RATES},
                "rating": rated["ratings"].get(clip),       # None: not rated yet (counts as ratings.DEFAULT)
                # The masters as made, for the flip simulator: what Alex will see.
                "masters": {r: self.url(r, "clean", clip) for r in RATES},
            })
        out.sort(key=lambda c: c["clip"])        # the page orders them, by the region it's looking at
        return {"card": self.card, "groups": GROUPS, "clips": out,
                "weights": rated["weights"], "default_rating": ratings.DEFAULT}

    def flags(self, clip, clip_timing):
        """Why a clip may be hard: the clip study's measures, as `seed` reads
        them, and its timing."""
        out = []
        m = self.measures.get(clip)
        if m:
            if float(m["flash_swings_1s"]) >= seed.FLASH:
                out.append("flashes")
            if float(m["cuts_max_1s"]) >= seed.CUTS:
                out.append("cuts fast")
            if float(m["disagree"]) >= seed.FOLLOW:
                out.append("hard to follow")
            if "stop motion" in self.what.get(clip, ""):
                out.append("stop motion")
        if clip_timing:
            rates = sorted({run["fps"] for run in clip_timing}, reverse=True)
            if len(clip_timing) > 1:
                out.append("runs at " + " and ".join(map(str, rates)))
            elif rates[0] != 30:
                out.append(f"{rates[0]} fps")
        return out

    # One clip: everything the page shows of it.

    def clip(self, clip):
        entries = self.read(treatments.load, self.treatments)
        if clip not in entries:
            raise LookupError(clip)
        entry = entries[clip]
        src = self.sources / f"{clip}.mp4"
        probed = self.read(source.probe, src).times
        clip_timing = self.read(timing.load, self.timing).get(clip)
        times, _ = conformed(probed, clip_timing, clip)
        crossing = entry.get("cuts", "nearest")
        found = self.read(cuts.load, self.cuts).get(clip, [])
        holes = long_holes(probed, clip_timing, clip)
        breaks = sorted(set(found) | set(holes))
        regions = {}
        for region, rate in RATES.items():
            if region not in entry:
                continue
            head, rows = read_schedule(self.outputs.schedule(region, clip))
            # The other tiles' rows, as the build makes them: each method over
            # the whole clip, from the timing and the cuts as they are now.
            tiles = {"entry": rows}
            for method, their in compared(times, entry[region], rate, clip, breaks, crossing):
                tiles[method] = [[r.a, r.b, float(r.fraction), r.method] for r in their]
            regions[region] = {
                "rate": rate, "rule": entry[region], "tiles": tiles,
                # The masters on disk may be from before the entry or the cuts
                # changed (the schedule's head says what they were made by):
                # the page says so.
                "current": bool(rows) and head.get("rule") == json.dumps(entry[region]) and
                           head.get("cuts") == (f"after frames {found}, crossed by {crossing}" if found else "none") and
                           head.get("holes") == (f"{timing.HOLE} or more frames missing after frames {holes}, "
                                                 f"crossed by {crossing}" if holes else "none"),
                "videos": {kind: self.url(region, kind, clip) for kind in KINDS},
            }
        return {
            "clip": clip, "what": self.what.get(clip, ""), "entry": entry,
            "accepted": sorted(treatments.accepted(entry)), "note": entry.get("note", ""),
            "rating": self.read(ratings.load, self.ratings)["ratings"].get(clip),
            "entry_text": treatments.entry_text(self.treatments, clip),
            "crossing": crossing,
            "cuts_checked": clip in self.read(cuts.checked, self.cuts),
            "reviewed": reviewed(entry),
            "cuts": [{"after": i, "note": note} for i, note in self.read(cuts.notes, self.cuts).get(clip, [])],
            "timing": clip_timing,
            "holes": holes, "hole": timing.HOLE,      # the long holes: breaks, like cuts
            "flags": self.flags(clip, clip_timing),
            # The original plays by its own timestamps.
            "source": {"url": f"/source/{clip}.mp4?v={int(src.stat().st_mtime)}",
                       "times": [float(t) for t in probed]},
            "regions": regions,
            "compared": ["entry"] + COMPARED,
        }

    def path(self, region, kind, clip):
        """A video the page plays: the master (clean), its review copy or its comparison copy."""
        return {"clean": self.outputs.master, "review": self.outputs.review_copy,
                "compare": self.outputs.compare}[kind](region, clip)

    def url(self, region, kind, clip):
        path = self.path(region, kind, clip)
        if not path.exists():
            return None
        return f"/masters/{region}-{kind}/{clip}.mov?v={int(path.stat().st_mtime)}"

    # The page's changes.

    def use(self, clip, region, method, shot=None):
        """A method for the region: the whole clip, or one shot (its first and
        last source frames), the rest of the rule as it was."""
        if region not in RATES or method not in COMPARED:
            raise ValueError(f"{region} {method}")
        with self.writing:
            rule = method
            if shot:
                entry = treatments.load(self.treatments)[clip]
                frames = len(self.read(source.probe, self.sources / f"{clip}.mp4").times)
                rule = treatments.with_shot(entry[region], frames, int(shot[0]), int(shot[1]), method,
                                            f"{clip}: {region}")
            treatments.change(self.treatments, clip, **{region: rule})
        what = f"frames {shot[0]}-{shot[1]}: {method}" if shot else method
        self.queue(clip, [region], f"{region}: {what}")

    def accept(self, clip, region, accepted):
        """One region's entry looks right (or not, after all): its own pass."""
        if region not in RATES:
            raise ValueError(region)
        with self.writing:
            entry = treatments.load(self.treatments)[clip]
            regions = treatments.accepted(entry)
            regions = regions | {region} if accepted else regions - {region}
            treatments.change(self.treatments, clip, by=treatments.by_value(entry, regions))

    def rate(self, clip, rating):
        """How much the clip is like Alex, 1 to 5; None: not rated."""
        with self.writing:
            ratings.rate(self.ratings, clip, None if rating is None else int(rating))

    def weights(self, weights):
        with self.writing:
            ratings.set_weights(self.ratings, [int(w) for w in weights])

    def crossing(self, clip, how):
        if how not in treatments.CROSSINGS:
            raise ValueError(how)
        with self.writing:
            treatments.change(self.treatments, clip, cuts=None if how == "nearest" else how)
        self.queue(clip, list(RATES), f"cuts crossed by {how}")

    def edit(self, clip, text):
        """The entry, edited as text on the page; made again (the build skips
        a region whose fingerprint didn't change)."""
        frames = len(self.read(source.probe, self.sources / f"{clip}.mp4").times)
        with self.writing:
            treatments.replace(self.treatments, clip, text, frames)
        self.queue(clip, list(RATES), "the entry edited")

    def note(self, clip, text):
        with self.writing:
            treatments.change(self.treatments, clip, note=text.strip() or None)

    def cut(self, clip, verdict, after, rebuild=True):
        with self.writing:
            cuts.change(self.cuts, clip, **{verdict: [after]})
            if verdict != "confirm":
                self.expire(clip)
        # A cut taken out or added changes the masters; in the cuts pass they're
        # made once at the end instead (`master build`).
        if verdict != "confirm" and rebuild:
            self.queue(clip, list(RATES), f"cut after {after}: {verdict}")

    def expire(self, clip):
        """A cut changed under a treatment Nelson reviewed (accepted, or cut
        into segments, drawn against the old cuts): back to a guess, one
        method a region (the one that covered the most frames), and a note
        saying why (Nelson, 10-29: "to keep us honest")."""
        entry = treatments.load(self.treatments)[clip]
        if not reviewed(entry):
            return
        frames = len(self.read(source.probe, self.sources / f"{clip}.mp4").times)
        values = {"by": "guess"}
        for region in RATES:
            if isinstance(entry.get(region), list):
                spans = treatments.segments(entry[region], frames, clip)
                values[region] = max(spans, key=lambda s: s[1] - s[0])[2]
        why = f"cuts changed {time.strftime('%m-%d')}; the treatment expired"
        values["note"] = f"{entry['note']}; {why}" if entry.get("note") else why
        treatments.change(self.treatments, clip, **values)

    def check_cuts(self, clip, checked):
        with self.writing:
            cuts.change(self.cuts, clip, checked=checked)

    def rebuild(self, clip):
        self.queue(clip, list(RATES), "made again")

    # The build queue: one clip at a time, the network on the GPU.

    def queue(self, clip, regions, why):
        job = {"clip": clip, "regions": regions, "why": why, "asked": time.time()}
        if any(w["clip"] == clip and set(regions) <= set(w["regions"]) for w in self.waiting):
            return      # already waiting: it reads the files when it starts, so it'll make the latest
        self.waiting.append(job)
        self.jobs.put(job)

    def work(self):
        from .cli import make
        while True:
            job = self.jobs.get()
            self.waiting.remove(job)
            self.running = job
            try:
                entries = treatments.load(self.treatments)
                entry = entries[job["clip"]]
                # Any rule but pass has a comparison copy, and RIFE is one of its tiles.
                if any(entry.get(r, "pass") != "pass" for r in job["regions"]) and self.on is None:
                    self.on = device(self.device_name)
                make(job["clip"], entry, job["regions"], timing.load(self.timing),
                     cuts.load(self.cuts), self.card, self.working, self.on or "cpu")
                job["ok"], job["message"] = True, "made"
            except SystemExit as e:
                job["ok"], job["message"] = False, str(e)
            except Exception as e:      # the page says so; the server keeps going
                traceback.print_exc()
                job["ok"], job["message"] = False, f"{type(e).__name__}: {e}"
            job["finished"] = time.time()
            self.running = None
            self.done = (self.done + [job])[-20:]

    def status(self):
        return {"running": self.running, "waiting": list(self.waiting), "done": self.done}

    # Videos, and copies for a browser without ProRes.

    def video(self, path, proxy):
        if not proxy:
            return path
        out = self.proxies / path.parent.name / f"{path.stem}.{proxy}"
        lock = self.proxy_locks.setdefault(str(out), threading.Lock())
        with lock:
            if not out.exists() or out.stat().st_mtime < path.stat().st_mtime:
                out.parent.mkdir(parents=True, exist_ok=True)
                tmp = out.with_suffix(f".tmp.{proxy}")
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), *PROXIES[proxy], str(tmp)],
                               check=True)
                os.replace(tmp, out)
        return out


GROUPS = ["borderline cuts", "unsure", "cuts", "the rest", "accepted"]


def reviewed(entry):
    """Nelson has looked at it: accepted, or segments (only he draws those)."""
    return bool(treatments.accepted(entry)) or any(isinstance(entry.get(r), list) for r in RATES)


def triage(entry, flags, n_cuts, borderline, region):
    """The unsure first (DESIGN, "The workflow", 3): a cut that may not be one,
    then what the measures flag, then the clips with cuts; the steady and
    smooth last, and what Nelson has accepted (in this region) after
    everything."""
    if region in treatments.accepted(entry):
        return "accepted"
    if borderline:
        return "borderline cuts"
    if flags:
        return "unsure"
    if n_cuts:
        return "cuts"
    return "the rest"


def read_schedule(path):
    """A schedule's head ({"rule": ..., ...}) and its rows [[a, b, fraction,
    method]], or ({}, []) if there's none yet."""
    head, rows = {}, []
    try:
        with open(path) as f:
            for line in f:
                if line.startswith("# "):
                    key, _, value = line[2:].partition(": ")
                    head[key] = value.strip()
                elif not line.startswith("out,"):
                    out, _, method, a, b, fraction = line.strip().split(",")
                    rows.append([int(a), int(b), float(fraction), method])
    except FileNotFoundError:
        pass
    return head, rows


def handler(review, key):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            if not self.path.startswith(("/api/status", "/masters/", "/source/")):
                super().log_message(fmt, *args)

        def allowed(self):
            cookie = self.headers.get("Cookie", "")
            return f"key={key}" in [c.strip() for c in cookie.split(";")]

        def do_HEAD(self):
            self.do_GET(head=True)

        def do_GET(self, head=False):
            url = urlparse(self.path)
            q = parse_qs(url.query)
            if url.path == "/" and q.get("k") == [key]:
                # The key, from the printed address, into a cookie; then the
                # address without it.
                self.send_response(303)
                self.send_header("Set-Cookie", f"key={key}; Path=/; Max-Age=31536000; SameSite=Lax; HttpOnly")
                self.send_header("Location", "/")
                self.end_headers()
                return
            if not self.allowed():
                return self.send_text(403, "Open the address `master review` printed (it has the key).\n")
            try:
                if url.path == "/":
                    return self.send_bytes(200, PAGE.read_bytes(), "text/html; charset=utf-8", head)
                if url.path == "/order.js":
                    return self.send_bytes(200, ORDER_JS.read_bytes(), "text/javascript; charset=utf-8", head)
                if url.path == "/api/clips":
                    return self.send_json(review.clips())
                if url.path == "/api/clip":
                    return self.send_json(review.clip(self.clip_name(q.get("c", [""])[0])))
                if url.path == "/api/status":
                    return self.send_json(review.status())
                m = re.match(r"^/masters/(pal|ntsc)-(clean|review|compare)/([^/]+)\.mov$", url.path)
                if m:
                    path = review.path(m[1], m[2], self.clip_name(m[3]))
                    return self.send_file(path, q.get("as", [None])[0], head)
                m = re.match(r"^/source/([^/]+)\.mp4$", url.path)
                if m:
                    path = review.sources / f"{self.clip_name(m[1])}.mp4"
                    return self.send_file(path, q.get("as", [None])[0], head)
                self.send_text(404, "not here\n")
            except LookupError as e:
                self.send_text(404, f"no {e}\n")

        def do_POST(self):
            if not self.allowed():
                return self.send_text(403, "no key\n")
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                path = urlparse(self.path).path
                if path == "/api/weights":          # the card's, not a clip's
                    review.weights(body["weights"])
                    return self.send_json(review.read(ratings.load, review.ratings))
                clip = self.clip_name(body.get("clip", ""))
                if path == "/api/use":
                    review.use(clip, body["region"], body["method"], body.get("shot"))
                elif path == "/api/accept":
                    review.accept(clip, body["region"], bool(body["accepted"]))
                elif path == "/api/rate":
                    review.rate(clip, body.get("rating"))
                elif path == "/api/crossing":
                    review.crossing(clip, body["cuts"])
                elif path == "/api/entry":
                    review.edit(clip, str(body["text"]))
                elif path == "/api/note":
                    review.note(clip, str(body["note"]))
                elif path == "/api/cut":
                    if body["verdict"] not in ("remove", "confirm", "add"):
                        raise ValueError(body["verdict"])
                    review.cut(clip, body["verdict"], int(body["after"]), bool(body.get("rebuild", True)))
                elif path == "/api/cuts-checked":
                    review.check_cuts(clip, bool(body["checked"]))
                elif path == "/api/rebuild":
                    review.rebuild(clip)
                else:
                    return self.send_text(404, "not here\n")
                self.send_json(review.clip(clip))
            except (SystemExit, ValueError, KeyError, LookupError) as e:
                self.send_json({"error": str(e)}, 400)

        def clip_name(self, name):
            if not CLIP_NAME.match(name):
                raise LookupError(name)
            return name

        def send_text(self, code, text):
            self.send_bytes(code, text.encode(), "text/plain; charset=utf-8")

        def send_json(self, doc, code=200):
            self.send_bytes(code, json.dumps(doc).encode(), "application/json")

        def send_bytes(self, code, data, kind, head=False):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if not head:
                self.wfile.write(data)

        def send_file(self, path, proxy, head):
            """A video, in byte ranges as Safari asks for them."""
            if proxy not in (None, *PROXIES):
                raise LookupError(proxy)
            if not path.exists():
                raise LookupError(path.name)
            try:
                path = review.video(path, proxy)
            except subprocess.CalledProcessError:
                return self.send_text(500, f"couldn't make a {proxy} copy of {path.name}\n")
            size = path.stat().st_size
            start, end = 0, size - 1
            ranged = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", ""))
            if ranged and (ranged[1] or ranged[2]):
                if ranged[1]:
                    start = int(ranged[1])
                    end = min(int(ranged[2]), size - 1) if ranged[2] else size - 1
                else:
                    start = max(0, size - int(ranged[2]))
                if start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            else:
                self.send_response(200)
            kind = {".mov": "video/quicktime", ".mp4": "video/mp4", ".webm": "video/webm"}.get(
                path.suffix, mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            self.send_header("Content-Type", kind)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            if head:
                return
            with open(path, "rb") as f:
                f.seek(start)
                left = end - start + 1
                try:
                    while left:
                        chunk = f.read(min(left, 1 << 16))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    pass        # Safari asks for a range, then hangs up when it has enough

    return Handler


def serve(project, repo, card, port, lan, working, device_name):
    review = Review(project, repo, card, working, device_name)
    key_file = project / "build" / "review-key"
    key_file.parent.mkdir(parents=True, exist_ok=True)
    if not key_file.exists():
        key_file.write_text(secrets.token_hex(3) + "\n")    # short, to type on a phone; kept, so its cookie lasts
    key = key_file.read_text().strip()
    host = "0.0.0.0" if lan else "127.0.0.1"
    server = ThreadingHTTPServer((host, port), handler(review, key))
    print(f"[review] {len(review.clips()['clips'])} clips on the {card} card")
    print(f"[review] open in Safari: http://localhost:{port}/?k={key}")
    if lan:
        print(f"[review] on the phone:   http://{address()}:{port}/?k={key}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


def address():
    """This computer's address on the network (no packet is sent)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 1))
            return s.getsockname()[0]
        except OSError:
            return "this-computer"
