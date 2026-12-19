#!/usr/bin/env python3
"""A fab's production files, checked against what we sent.

    check-production.py PRODUCTION.zip OURS_DIR

PRODUCTION.zip is the archive the fab gives us to confirm, unopened (JLC:
"Confirm production file", Download). OURS_DIR holds the Gerbers and drill
files we sent (production/rev-a/).

The fab changes a board before making it, and most of those changes seem
to follow rules of its process. RULES below holds our hypotheses about
those rules: what we inferred from the files the fab gave back, not the
fab's own specification (which we don't have). Each says what it rests
on: "documented" where the fab publishes it, otherwise the orders we've
seen it in. One order is thin evidence; a rule earns trust as more orders
agree with it, and a change that breaks one is a question for the fab.

Every change is reported under the rule that would explain it, or as
unexplained. Unexplained changes are the ones to look at (or ask about)
before confirming. The exit status is 1 when there are any.

Version 1 reads coordinates and sizes only: our upload, the outline, every
hole, every flashed pad and mask opening, the fab's markings, the vias it
plugs. Copper pours, tracks and silkscreen are compared by rendering, not
here (NOTES, 2026-12-19, for how). Plain Python, no packages: it runs the
same on the Mac and in Claude's workspace.
"""

import io
import math
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

# --- The fab -------------------------------------------------------------

# JLC's layer names in its production files (the ok/ folder), and ours.
# Ours are matched by KiCad's file endings.
LAYERS = {
    "tl": "F_Cu.gtl",        # top copper
    "bl": "B_Cu.gbl",        # bottom copper
    "l2": ".g1",             # inner 1
    "l3": ".g2",             # inner 2
    "ts": "F_Mask.gts",      # top mask
    "bs": "B_Mask.gbs",      # bottom mask
    "to": "F_Silkscreen.gto",
    "bo": "B_Silkscreen.gbo",
    "ko": "Edge_Cuts.gm1",   # the outline
}
DRILL = "drl"                # all holes, as flashes
PLUGGED = "sk"               # the vias they plug
MARKS = ("qrt", "qrb")       # their markings (order number, QR code)

FRAME = 5.0                  # mm: the panel's frame (manufacturing/kikit.json)

# Our hypotheses about JLC's process, each with what it rests on. Not their
# specification: inferred from their production files, compared with ours
# (NOTES, "JLC's production files, and the mask at 1:1"). When an order
# agrees, add it to the evidence; when one doesn't, the rule was wrong.
Y37 = "seen in one order (Y37, 2026-12)"
RULES = {
    "upload":   ("our upload is kept, byte for byte", Y37),
    "plating":  ("plated holes drilled larger, by the plating to come "
                 "(vias as drawn)", Y37 + "; the usual practice"),
    "npth":     ("non-plated holes drilled a little larger", Y37),
    "relief":   ("small holes on the routed outline, at inside corners: "
                 "reliefs for the router, we think", Y37),
    "etch":     ("copper drawn a little larger on their film, to etch back "
                 "to our size, we think", Y37 + "; the usual practice"),
    "thieving": ("copper added on the frame (balancing, their marks)",
                 "not seen yet"),
    "nfp":      ("pads on inner layers removed, as non-functional pads "
                 "(v1 doesn't check they were unconnected)", Y37),
    "mask1:1":  ("mask opening set equal to their copper (laser-imaged "
                 "mask, 1:1)", "documented: JLC's capabilities page, "
                 "soldermask expansion 1:1; " + Y37),
    "maskbig":  ("a mask opening drawn much larger than its pad, kept", Y37),
    "outline":  ("mask opened along the routed outline", Y37),
    "npthmask": ("mask around a non-plated hole: their drill + 0.2 mm", Y37),
    "region":   ("an opening we drew as a filled region, redrawn as a flash",
                 Y37),
    "frame":    ("their marking placed on the frame", Y37),
    "plug":     ("vias marked for plugging", Y37),
}

ETCH_MAX = 0.06              # mm: the most copper grows on their film
PLATING_MAX = 0.2            # mm: the most a plated hole grows
NPTH_MAX = 0.3               # mm: the most a non-plated hole grows
VIA_MAX = 0.35               # mm: holes this small are vias
RELIEF_DIST = 0.4            # mm: a relief hole's centre from the outline
MASK_SAME = 0.012            # mm: an opening this close to their copper is 1:1
NPTH_MASK = 0.2             # mm: mask around a non-plated hole, over the drill
MASK_BIG = 0.3               # mm: an opening this much over its pad is deliberate
OUTLINE_DIST = 0.7           # mm: a mask relief this close to the outline
POS = 0.01                   # mm: the same place


# --- Reading Gerber and Excellon -----------------------------------------

class Aperture:
    def __init__(self, shape, params, macro, k):
        self.shape, self.params, self.macro = shape, params, macro
        self.k = k                                   # this file's unit, in mm

    def size(self):
        """(width, height) in mm, or None if v1 can't tell."""
        p, k = self.params, self.k
        if self.shape in ("C",) and p:
            return (p[0] * k, p[0] * k)
        if self.shape in ("R", "O") and len(p) >= 2:
            return (p[0] * k, p[1] * k)
        if self.shape == "RoundRect" and len(p) >= 9:      # KiCad's macro
            r = p[0]
            xs, ys = p[1:9:2], p[2:9:2]
            return ((max(xs) - min(xs) + 2 * r) * k, (max(ys) - min(ys) + 2 * r) * k)
        if self.macro:                                      # an outline macro
            return (self.macro[0] * k, self.macro[1] * k)
        return None


def parse_macros(text):
    """{name: (width, height)} for macros made of outline primitives with
    numbers (JLC's), from the bounding box of their points."""
    out = {}
    for m in re.finditer(r"%AM(\w+)\*(.*?)%", text, re.S):
        body = m.group(2)
        if "$" in body:
            continue
        nums = []
        for prim in body.split("*"):
            prim = prim.strip().replace("\n", "").replace("\r", "")
            if prim.startswith("4,"):
                v = [float(x) for x in prim.split(",")[1:] if x]
                pts = v[3:3 + 2 * (int(v[1]) + 1)]
                nums += list(zip(pts[0::2], pts[1::2]))
        if nums:
            xs, ys = [p[0] for p in nums], [p[1] for p in nums]
            out[m.group(1)] = (max(xs) - min(xs), max(ys) - min(ys))
    return out


def parse_gerber(text):
    """What a Gerber file draws, in mm: dark flashes [(x, y, aperture)],
    line segments [((x0, y0), (x1, y1))] (arcs cut into short ones), and the
    bounding boxes of filled regions [(x0, y0, x1, y1)]. Clear flashes (%LPC%,
    clearances cut out of copper) are left out."""
    k = 1.0 if "%MOMM*%" in text else 25.4
    fs = re.search(r"%FSLAX(\d)(\d)Y\d\d\*%", text)
    scale = 10 ** int(fs.group(2))
    macros = parse_macros(text)
    aps = {}
    for m in re.finditer(r"%ADD(\d+)([A-Za-z_][\w.]*)(?:,([^*]*))?\*%", text):
        params = [float(v) for v in m.group(3).split("X")] if m.group(3) else []
        aps[m.group(1)] = Aperture(m.group(2), params, macros.get(m.group(2)), k)
    flashes, segs, regions = [], [], []
    x = y = 0.0
    cur, mode, op, dark, region = None, "G01", "D02", True, None
    for chunk in re.split(r"(%[^%]*%)", text):
        if chunk.startswith("%"):
            if "LPC" in chunk:
                dark = False
            elif "LPD" in chunk:
                dark = True
            continue
        for st in chunk.replace("\r", "").replace("\n", "").split("*"):
            if not st or st.startswith("G04"):
                continue
            if st == "G36":
                region = []
                continue
            if st == "G37":
                if region and dark:
                    regions.append(bbox(region))
                region = None
                continue
            m = re.match(r"^(?:G54)?D(\d+)$", st)
            if m and int(m.group(1)) >= 10:
                cur = aps.get(m.group(1))
                continue
            g = re.match(r"^G0?([123])", st)
            if g:
                mode = "G0" + g.group(1)
            c = dict(re.findall(r"([XYIJ])(-?\d+)", st))
            d = re.search(r"D0?([123])$", st)
            if d:
                op = "D0" + d.group(1)
            if not c and not d:
                continue
            nx = int(c["X"]) / scale * k if "X" in c else x
            ny = int(c["Y"]) / scale * k if "Y" in c else y
            if op == "D03":
                if dark:
                    flashes.append((nx, ny, cur))
            elif op == "D01":
                if mode == "G01":
                    pts = [(x, y), (nx, ny)]
                else:                                # an arc: cut it up
                    cx = x + int(c.get("I", 0)) / scale * k
                    cy = y + int(c.get("J", 0)) / scale * k
                    a0 = math.atan2(y - cy, x - cx)
                    a1 = math.atan2(ny - cy, nx - cx)
                    if mode == "G02" and a1 >= a0:
                        a1 -= 2 * math.pi
                    if mode == "G03" and a1 <= a0:
                        a1 += 2 * math.pi
                    r = math.hypot(x - cx, y - cy)
                    pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / 16),
                            cy + r * math.sin(a0 + (a1 - a0) * i / 16)) for i in range(17)]
                if region is not None:
                    region += pts
                elif dark:
                    segs += list(zip(pts, pts[1:]))
            elif op == "D02" and region is not None:
                region.append((nx, ny))
            x, y = nx, ny
    return flashes, segs, regions


def seg_dist(px, py, seg):
    (x0, y0), (x1, y1) = seg
    dx, dy = x1 - x0, y1 - y0
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x0 + t * dx), py - (y0 + t * dy))


def parse_excellon(text, plated):
    """Holes [(x, y, diameter, plated)], in mm."""
    k = 25.4 if re.search(r"^INCH", text, re.M) else 1.0
    tools, holes, cur = {}, [], None
    for m in re.finditer(r"^T(\d+)C([\d.]+)", text, re.M):
        tools[m.group(1)] = float(m.group(2)) * k
    for line in text.split("%", 1)[-1].splitlines():
        m = re.match(r"^T(\d+)$", line)
        if m:
            cur = tools.get(m.group(1))
            continue
        m = re.match(r"^X(-?[\d.]+)Y(-?[\d.]+)$", line)
        if m and cur:
            holes.append((float(m.group(1)) * k, float(m.group(2)) * k, cur, plated))
    return holes


EMPTY = "%FSLAX26Y26*%%MOIN*%"         # a Gerber that draws nothing


# --- Helpers ---------------------------------------------------------------

def bbox(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


class Grid:
    """Points by position, for quick nearest lookups."""
    def __init__(self, items, cell=1.0):
        self.cell, self.cells = cell, defaultdict(list)
        for it in items:
            self.cells[(int(it[0] // cell), int(it[1] // cell))].append(it)

    def near(self, x, y, r):
        n, out = int(r // self.cell) + 1, []
        cx, cy = int(x // self.cell), int(y // self.cell)
        for i in range(cx - n, cx + n + 1):
            for j in range(cy - n, cy + n + 1):
                out += [it for it in self.cells.get((i, j), ())
                        if math.hypot(it[0] - x, it[1] - y) <= r]
        return out

    def at(self, x, y):
        found = self.near(x, y, POS)
        return found[0] if found else None

    def dist(self, x, y, limit=5.0):
        found = self.near(x, y, limit)
        return min((math.hypot(it[0] - x, it[1] - y) for it in found), default=limit)


def mm(v):
    return f"{v:.3f}"


def same_way(s):
    """A size with its larger side first, so a pad turned 90 degrees
    compares equal to itself."""
    return None if s is None else (max(s), min(s))


def size_str(s):
    if s is None:
        return "?"
    return mm(s[0]) if abs(s[0] - s[1]) < 1e-6 else f"{mm(s[0])}x{mm(s[1])}"


# --- The check --------------------------------------------------------------

def main(zip_path, ours_dir):
    ours_dir = Path(ours_dir)
    z = zipfile.ZipFile(zip_path)
    names = z.namelist()
    known, unexplained = Counter(), []

    def flag(msg):
        unexplained.append(msg)

    # 1. Our upload, byte for byte (inside YG/, as a zip of its own).
    sent = {p.name: p.read_bytes() for p in ours_dir.iterdir()
            if p.is_file() and not p.name.endswith((".zip", ".csv"))}
    inner = [n for n in names if n.startswith("YG/") and n.endswith(".zip")]
    kept = {}
    for n in inner:
        with zipfile.ZipFile(io.BytesIO(z.read(n))) as iz:
            kept.update({Path(m).name: iz.read(m) for m in iz.namelist()})
    for name, data in sorted(sent.items()):
        if name not in kept:
            flag(f"our {name} isn't in their copy of the upload")
        elif kept[name] != data:
            flag(f"their copy of our {name} differs from ours")
        else:
            known["upload"] += 1

    def theirs(layer):
        n = f"ok/{layer}"
        if n not in names:
            flag(f"their {layer} layer isn't in the archive")
            return EMPTY
        return z.read(n).decode("latin-1")

    def ours(ending):
        found = [p for p in ours_dir.iterdir() if p.name.endswith(ending)]
        return found[0].read_text(errors="replace") if found else None

    # 2. The outline, and the offset between their coordinates and ours.
    _, o_out, _ = parse_gerber(ours(LAYERS["ko"]))
    _, t_out, _ = parse_gerber(theirs("ko"))
    if not o_out or not t_out:
        flag("no outline to line the layers up by; nothing else checked")
        return report(zip_path, ours_dir, known, unexplained, Counter(), Counter(), Counter(), Counter())
    ob = bbox([p for sg in o_out for p in sg])
    tb = bbox([p for sg in t_out for p in sg])
    dx, dy = tb[0] - ob[0], tb[1] - ob[1]
    ow, oh, tw, th = ob[2] - ob[0], ob[3] - ob[1], tb[2] - tb[0], tb[3] - tb[1]
    if abs(ow - tw) > 0.02 or abs(oh - th) > 0.02:
        flag(f"the outline is {mm(tw)} x {mm(th)} mm, ours {mm(ow)} x {mm(oh)}")
    edges = [((a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy)) for a, b in o_out]

    def to_outline(x, y):
        return min(seg_dist(x, y, sg) for sg in edges)

    # 3. Holes.
    holes = []
    for p in ours_dir.iterdir():
        if p.suffix == ".drl":
            holes += parse_excellon(p.read_text(), "NPTH" not in p.name)
    holes = [(x + dx, y + dy, d, pl) for x, y, d, pl in holes]
    t_drill, _, _ = parse_gerber(theirs(DRILL))
    t_holes = Grid([(x, y, a.size()[0] if a and a.size() else None)
                    for x, y, a in t_drill])
    used, sizes = set(), Counter()
    for x, y, d, plated in holes:
        h = t_holes.at(x, y)
        if not h:
            flag(f"our {'plated' if plated else 'non-plated'} hole {mm(d)} at "
                 f"({mm(x)}, {mm(y)}) is missing")
            continue
        used.add((h[0], h[1]))
        grow = (h[2] or d) - d
        rule = ("plating" if plated and (d <= VIA_MAX and abs(grow) < 1e-3
                                         or 0 <= grow <= PLATING_MAX)
                else "npth" if not plated and 0 <= grow <= NPTH_MAX else None)
        sizes[("plated" if plated else "non-plated", mm(d), mm(h[2] or d), rule)] += 1
        if rule:
            known[rule] += 1
        else:
            flag(f"our {mm(d)} hole at ({mm(x)}, {mm(y)}) is drilled {mm(h[2] or d)}")
    for x, y, d in [h for cell in t_holes.cells.values() for h in cell]:
        if (x, y) in used:
            continue
        if to_outline(x, y) <= RELIEF_DIST:
            known["relief"] += 1
        else:
            flag(f"an added {mm(d or 0)} hole at ({mm(x)}, {mm(y)}), "
                 f"{mm(to_outline(x, y))} mm from the outline")
    npth = Grid([h for h in holes if not h[3]])

    # 4. Copper pads, and 5. mask openings, by position.
    def flashes(text, shift):
        f, _, _ = parse_gerber(text)
        return [(x + shift[0], y + shift[1], a) for x, y, a in f]

    etch = Counter()
    for layer in ("tl", "bl", "l2", "l3"):
        o = ours(LAYERS[layer])
        if o is None:
            continue
        t = theirs(layer)
        tg = Grid(flashes(t, (0, 0)))
        inner = layer in ("l2", "l3")
        matched = set()
        for x, y, a in flashes(o, (dx, dy)):
            hit = tg.at(x, y)
            if hit:
                matched.add((hit[0], hit[1]))
            if not hit:
                if inner:
                    known["nfp"] += 1
                else:
                    flag(f"{layer}: our pad {size_str(a.size() if a else None)} at "
                         f"({mm(x)}, {mm(y)}) is gone")
                continue
            so = same_way(a.size() if a else None)
            st = same_way(hit[2].size() if hit[2] else None)
            if so is None or st is None:
                continue
            g = (st[0] - so[0], st[1] - so[1])
            if all(-1e-3 <= v <= ETCH_MAX for v in g):
                known["etch"] += 1
                etch[mm(max(g))] += 1
            else:
                flag(f"{layer}: our pad {size_str(so)} at ({mm(x)}, {mm(y)}) "
                     f"is {size_str(st)} in theirs")
        for x, y, a in [h for cell in tg.cells.values() for h in cell]:
            if (x, y) in matched:
                continue
            on_frame = (x <= tb[0] + FRAME or x >= tb[2] - FRAME
                        or y <= tb[1] + FRAME or y >= tb[3] - FRAME)
            if on_frame:
                known["thieving"] += 1
            else:
                flag(f"{layer}: an added pad {size_str(same_way(a.size() if a else None))} "
                     f"at ({mm(x)}, {mm(y)})")

    mask_map, npth_map = Counter(), Counter()
    for m_layer, c_layer in (("ts", "tl"), ("bs", "bl")):
        o_mask = flashes(ours(LAYERS[m_layer]), (dx, dy))
        _, _, o_regions = parse_gerber(ours(LAYERS[m_layer]))
        o_regions = [(r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy) for r in o_regions]
        t_mask = Grid(flashes(theirs(m_layer), (0, 0)))
        o_cu = Grid(flashes(ours(LAYERS[c_layer]), (dx, dy)))
        t_cu = Grid(flashes(theirs(c_layer), (0, 0)))
        used = set()
        for x, y, a in o_mask:
            hit = t_mask.at(x, y)
            so = same_way(a.size() if a else None)
            if not hit:
                flag(f"{m_layer}: our opening {size_str(so)} at ({mm(x)}, {mm(y)}) is gone")
                continue
            used.add((hit[0], hit[1]))
            st = same_way(hit[2].size() if hit[2] else None)
            if so is None or st is None:
                continue
            if all(abs(u - v) < 1e-3 for u, v in zip(so, st)):
                continue
            pad, cu = o_cu.at(x, y), t_cu.at(x, y)
            ps = same_way(pad[2].size() if pad and pad[2] else None)
            cs = same_way(cu[2].size() if cu and cu[2] else None)
            hole = t_holes.at(x, y)
            if npth.at(x, y) and hole and hole[2] and abs(st[0] - hole[2] - NPTH_MASK) <= 0.005:
                known["npthmask"] += 1
                npth_map[(size_str(so), size_str(st))] += 1
            elif cs and all(abs(u - v) <= MASK_SAME for u, v in zip(st, cs)):
                known["mask1:1"] += 1
                mask_map[(size_str(so), size_str(st))] += 1
            elif ps and min(so) - max(ps) >= MASK_BIG and st == so:
                known["maskbig"] += 1
            else:
                flag(f"{m_layer}: our opening {size_str(so)} at ({mm(x)}, {mm(y)}) "
                     f"is {size_str(st)} in theirs (their copper "
                     f"{size_str(cs)})")
        for x, y, a in [h for cell in t_mask.cells.values() for h in cell]:
            if (x, y) in used:
                continue
            w = same_way(a.size() if a else None)
            inside = w and [r for r in o_regions
                            if r[0] - 0.1 <= x - w[0] / 2 and x + w[0] / 2 <= r[2] + 0.1
                            or r[0] - 0.1 <= x - w[1] / 2 and x + w[1] / 2 <= r[2] + 0.1]
            inside = inside and [r for r in inside
                                 if r[1] - 0.1 <= y <= r[3] + 0.1]
            if to_outline(x, y) <= OUTLINE_DIST:
                known["outline"] += 1
            elif npth.near(x, y, 0.05):
                known["npthmask"] += 1
            elif inside:
                known["region"] += 1
            else:
                flag(f"{m_layer}: an added opening {size_str(a.size() if a else None)} "
                     f"at ({mm(x)}, {mm(y)})")

    # 6. Their markings, on the frame.
    for layer in MARKS:
        t = theirs(layer)
        if not t:
            continue
        f, sg, rg = parse_gerber(t)
        pts = [p for s_ in sg for p in s_] + [(x, y) for x, y, _ in f]
        pts += [p for r in rg for p in ((r[0], r[1]), (r[2], r[3]))]
        if not pts:
            continue
        x0, y0, x1, y1 = bbox(pts)
        on_frame = (y0 >= tb[3] - FRAME or y1 <= tb[1] + FRAME
                    or x0 >= tb[2] - FRAME or x1 <= tb[0] + FRAME)
        if on_frame:
            known["frame"] += 1
        else:
            flag(f"{layer}: their marking ({mm(x0)}, {mm(y0)})-({mm(x1)}, {mm(y1)}) "
                 f"isn't on the frame")

    # 7. The vias they plug.
    t = theirs(PLUGGED)
    if t:
        vias = Grid([h for h in holes if h[3] and h[2] <= VIA_MAX])
        for x, y, _ in flashes(t, (0, 0)):
            if vias.at(x, y):
                known["plug"] += 1
            else:
                flag(f"{PLUGGED}: a plug at ({mm(x)}, {mm(y)}), not on a via of ours")

    return report(zip_path, ours_dir, known, unexplained, sizes, etch, npth_map, mask_map)


def report(zip_path, ours_dir, known, unexplained, sizes, etch, npth_map, mask_map):
    print(f"Production files: {Path(zip_path).name}")
    print(f"Against: {ours_dir}\n")
    print("Explained by our hypotheses about the fab's process "
          "(inferred, not its specification):")
    for rule, (text, evidence) in RULES.items():
        if known[rule]:
            print(f"  {known[rule]:5d}  {text}")
            print(f"         [{evidence}]")
    print("\n  Holes (ours -> theirs):")
    for (kind, a, b, rule), n in sorted(sizes.items()):
        print(f"  {n:5d}  {kind} {a} -> {b}")
    if etch:
        print("\n  Copper growth on their film (mm): "
              + ", ".join(f"{g} x{n}" for g, n in sorted(etch.items())))
    if npth_map:
        print("\n  Mask around non-plated holes (ours -> theirs):")
        for (a, b), n in sorted(npth_map.items()):
            print(f"  {n:5d}  {a} -> {b}")
    if mask_map:
        print("\n  Mask openings set 1:1 with their copper (ours -> theirs):")
        for (a, b), n in sorted(mask_map.items()):
            print(f"  {n:5d}  {a} -> {b}")
    print(f"\nUnexplained: {len(unexplained) or 'none'}")
    for u in unexplained:
        print(f"  {u}")
    print("\nNot checked (v1): copper pours and tracks, silkscreen.")
    return 1 if unexplained else 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__.strip().splitlines()[2].strip())
    sys.exit(main(sys.argv[1], sys.argv[2]))
