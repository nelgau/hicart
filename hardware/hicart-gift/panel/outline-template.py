# The board's outline at 1:1 on US Letter, with mm rulers inside each edge,
# to print (at 100%), cut out and fit in the shell.
# Usage: kicad-cli pcb export svg --layers Edge.Cuts --exclude-drawing-sheet \
#            --page-size-mode 2 -o edge.svg ../hicart-gift.kicad_pcb
#        python3 outline-template.py edge.svg template.svg
#        rsvg-convert -f pdf -o template.pdf template.svg
import sys

X0, Y0, X1, Y1 = 100, 74, 200, 130   # the board's corners in KiCad, mm (y to the sides' end)
SCREWS = ((102.6, 126.6), (197.4, 126.6))

src = open(sys.argv[1]).read()
inner = src[src.index("<g"):src.rindex("</svg>")]
W, H = 215.9, 279.4
ox, oy = 58, 50
P = lambda x, y: (ox + x - X0, oy + y - Y0)
o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}">',
     f'<rect width="{W}" height="{H}" fill="white"/>',
     f'<g transform="translate({ox},{oy})">{inner}</g>']
font = 'font-family="Helvetica,Arial,sans-serif"'
def line(x1, y1, x2, y2, w=0.12, c="#c00"):
    o.append(f'<line x1="{x1:.3f}" y1="{y1:.3f}" x2="{x2:.3f}" y2="{y2:.3f}" stroke="{c}" stroke-width="{w}"/>')
def text(x, y, s, size=1.8, anchor="middle"):
    o.append(f'<text x="{x:.3f}" y="{y:.3f}" font-size="{size}" {font} text-anchor="{anchor}" fill="#c00">{s}</text>')
tick = lambda d: 1.0 if d % 5 else (2.0 if d % 10 else 3.0)
for d in range(0, Y1 - Y0 + 1):            # sides: mm down from the top edge
    x, y = P(X0, Y0 + d); line(x, y, x + tick(d), y)
    if d % 5 == 0 and d: text(x + 3.6, y + 0.6, d, anchor="start")
    x, y = P(X1, Y0 + d); line(x - tick(d), y, x, y)
    if d % 5 == 0 and d: text(x - 3.6, y + 0.6, d, anchor="end")
for d in range(0, X1 - X0 + 1):            # top: mm right from the left edge
    x, y = P(X0 + d, Y0); line(x, y, x, y + tick(d))
    if d % 10 == 0 and 0 < d < X1 - X0: text(x, y + 5.2, d)
for hx, hy in SCREWS:
    x, y = P(hx, hy)
    o.append(f'<circle cx="{x}" cy="{y}" r="1.25" fill="none" stroke="#000" stroke-width="0.15"/>')
    line(x - 2, y, x + 2, y, 0.08); line(x, y - 2, x, y + 2, 0.08)
text(W / 2, 25, "hicart-gift rev A, outline template, 1:1", 4)
text(W / 2, 31, "Print at 100% / Actual size. Check the 50 mm bar below with a ruler first.", 2.6)
text(W / 2, 35, "Side numbers: mm down from the top edge. Top numbers: mm right from the left edge.", 2.6)
bx, by = W / 2 - 25, 128
o.append(f'<rect x="{bx}" y="{by}" width="50" height="3" fill="none" stroke="#000" stroke-width="0.2"/>')
for i in range(0, 51, 5):
    line(bx + i, by, bx + i, by + (3 if i % 10 == 0 else 1.5), 0.15, "#000")
text(W / 2, by + 7, "50 mm", 2.6)
o.append("</svg>")
open(sys.argv[2], "w").write("\n".join(o))
