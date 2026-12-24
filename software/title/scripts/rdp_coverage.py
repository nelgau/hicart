"""Which triangles draw a pixel, by the RDP's rules: for finding cracks.

    scripts/rdp_coverage.py LOG X Y COUNT

LOG is a console log with triangles in it, as rdpq's debugger writes them
with every triangle shown (title.c's RDP_LOG_FRAME, or render_t3d.c's
RDP_LOG_MESH); the first COUNT triangles are looked at. It lists those whose
edges come near pixel (X, Y), and whether each draws it.

The rules are angrylion-rdp-plus's (its edge walker and coverage), written
again here for one pixel: each edge's X walked down a quarter scanline at a
time from where the RDP starts it, kept to 1/8 pixel with a sticky bit for
anything finer; without antialiasing, a pixel is drawn only if its first
sample is covered (its top-left corner, on the first quarter scanline).
A pixel no triangle draws is a crack (NOTES, "the fireflies").
"""
import re, sys

def SIGN(x, bits):
    x &= (1 << bits) - 1
    return x - (1 << bits) if x & (1 << (bits - 1)) else x

def parse(path):
    lines = open(path).read().splitlines()
    tris = []
    for i, l in enumerate(lines):
        if re.search(r'TRI_\w+', l) and re.match(r'\[0x', l):
            words = []
            for k in range(4):
                h = lines[i + k].split()[1]
                words += [int(h[:8], 16), int(h[8:], 16)]
            tris.append((i, words))
    return tris

def edges(words):
    e = words
    flip = (e[0] & 0x800000) != 0
    yl = SIGN(e[0], 14); ym = SIGN(e[1] >> 16, 14); yh = SIGN(e[1], 14)
    xl = SIGN(e[2], 28); xh = SIGN(e[4], 28); xm = SIGN(e[6], 28)
    dxldy = SIGN(e[3], 30); dxhdy = SIGN(e[5], 30); dxmdy = SIGN(e[7], 30)
    return flip, yl, ym, yh, xl, xh, xm, dxldy, dxhdy, dxmdy

def xsc(x):
    sticky = 1 if ((x >> 1) & 0x1fff) > 0 else 0
    return (((x >> 13) & 0x3ffe) | sticky) & 0x1fff     # (no clipping: inside the screen)

def walk(words, target_k):
    """The edges' quantized x (1/8 px, sticky bit 0) at subscanline target_k."""
    flip, yl, ym, yh, xl, xh, xm, dxldy, dxhdy, dxmdy = edges(words)
    xleft_inc = (dxmdy >> 2) & ~1
    xright_inc = (dxhdy >> 2) & ~1
    xright = xh & ~1
    xleft = xm & ~1
    k = yh & ~3
    ylfar = yl | 3
    while k <= ylfar:
        if k == ym:
            xleft = xl & ~1
            xleft_inc = (dxldy >> 2) & ~1
        if k == target_k:
            invaly = k < yh or k >= yl
            return flip, invaly, xsc(xright), xsc(xleft), xright, xleft
        xleft += xleft_inc
        xright += xright_inc
        k += 1
    return None

def covers(words, px, py, sub=0, quarter=0):
    r = walk(words, py * 4 + sub)
    if r is None:
        return False, None
    flip, invaly, major, minor, xr, xlft = r
    if invaly:
        return False, r
    # the sample: quarter q of the pixel, x in 1/8 units = px*8 + 2q
    def right_of_left_edge(e):      # leftcvghex: the edge on the sample's left
        if (e >> 3) < px: return True
        if (e >> 3) > px: return False
        covered = ((e & 7) + 1) >> 1
        return (0xf >> covered) & (8 >> quarter) != 0
    def left_of_right_edge(e):      # rightcvghex: the edge on the sample's right
        if (e >> 3) > px: return True
        if (e >> 3) < px: return False
        covered = ((e & 7) + 1) >> 1
        return (0xf0 >> covered) & 0xf & (8 >> quarter) != 0
    if flip:    # left major: major (H) is the left edge, minor the right
        return right_of_left_edge(major) and left_of_right_edge(minor), r
    else:       # right major: H on the right
        return right_of_left_edge(minor) and left_of_right_edge(major), r

if __name__ == '__main__':
    path, px, py, count = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
    tris = parse(path)[:count]
    for n, (line, words) in enumerate(tris):
        c, r = covers(words, px, py)
        if r is not None and not r[1]:
            flip, invaly, major, minor, xr, xlft = r
            near = min(abs((major >> 3) - px), abs((minor >> 3) - px)) <= 1
            if near or c:
                print(f"tri {n:3d} {'L' if flip else 'R'} covers={c}  major {major>>3}+{major&7}/8 (raw {xr/65536:.6f})  minor {minor>>3}+{minor&7}/8 (raw {xlft/65536:.6f})")
