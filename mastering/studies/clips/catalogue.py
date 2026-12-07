#!/usr/bin/env python3
"""
The clip catalogue: one page, every Vine a row: its frames, what's in it,
its numbers, its flags, and a first guess at how to make it 25 fps.

    studies/clips/catalogue.py <clips-video.csv> <descriptions.csv> <strips> <tracks> <out.html>

The guess is a rule written down to be checked by eye, clip by clip, not a
decision (NOTES, 2026-10-24, "The clips, from the picture's side"):

  drop          the clip flashes (six or more brightness swings in a second),
                cuts fast (four or more new shots in a second), its motion
                can't be followed (forward and backward flow disagree on more
                than FOLLOW of the frame): an interpolator would invent. Or
                it's stop motion, seen by eye (its description says so):
                interpolating would smooth away a look made on purpose
  still         hardly anything moves: any method looks the same; drop
  interpolate   the rest: motion smooth enough to follow, where dropping a
                frame shows as a hitch. A clip with uneven frame spacing needs
                it done by each frame's own time; a clip whose frames come in
                pairs or threes (a lower rate inside 30 fps) from its real
                frames only
"""

import base64, csv, html, os, sys
import numpy as np

FLASH = 6
CUTS = 4
FOLLOW = 0.15
STILL = 0.25


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def flags(r, track):
    out = []
    if f(r["flash_swings_1s"]) >= FLASH:
        out.append(("flashing", f'{r["flash_swings_1s"]} brightness swings in a second'))
    if f(r["cuts_max_1s"]) >= CUTS:
        out.append(("fast cuts", f'{r["cuts_max_1s"]} new shots in a second'))
    if f(r["disagree"]) >= FOLLOW:
        out.append(("hard to follow", f'{float(r["disagree"]) * 100:.0f}% of the frame'))
    if f(r["uneven"]) > 0.05:
        out.append(("uneven rate", f'frame gaps vary {float(r["uneven"]) * 100:.0f}%'))
    pairs, share = doubled(track)
    if pairs:
        out.append(("doubled frames", f'{share * 100:.0f}% of frames repeat: really about '
                                      f'{float(r["fps"]) * (1 - share):.0f} fps'))
    if f(r["luma"]) < 45:
        out.append(("dark", f'mean luma {r["luma"]}'))
    if f(r["blown"]) > 0.15:
        out.append(("blown", f'{float(r["blown"]) * 100:.0f}% white'))
    # (Not flagged: borders. The edge measure finds dark scenes, a dark
    # floor or sky, not letterboxing; by eye, none of the 266 has borders.)
    mostly_dark = f(r["black_start"]) + f(r["black_end"]) > f(r["frames"]) / 2
    if (f(r["black_start"]) > 3 or f(r["black_end"]) > 3) and not mostly_dark:
        out.append(("black ends", f'{r["black_start"]} frames at the start, {r["black_end"]} at the end'))
    if f(r["loop_jump"]) is not None and f(r["loop_jump"]) < 1.5:
        out.append(("loops", "the last frame runs into the first"))
    if f(r["m1v_largest_kb"]) and f(r["m1v_largest_kb"]) > 12:
        out.append(("big pictures", f'largest {r["m1v_largest_kb"]} KB encoded'))
    return out


def doubled(track):
    """Whether the clip's frames come in pairs or threes: a picture held,
    then a jump, over and over; its real rate is lower than its file's.
    (Not stop motion: Vine's stop motion records a short burst per tap,
    which shows as uneven spacing and cuts, not as repeats.)"""
    d = track["diff"]
    hold = d < 0.6
    jumps = sum(1 for i in range(1, len(d)) if hold[i - 1] and not hold[i] and d[i] > 8)
    return hold.mean() > 0.2 and jumps >= 10, hold.mean()


def guess(r, what=""):
    if f(r["flash_swings_1s"]) >= FLASH or f(r["cuts_max_1s"]) >= CUTS or f(r["disagree"]) >= FOLLOW:
        return "drop"
    if "stop motion" in what:
        return "drop"
    if max(f(r["cam_p90"]), f(r["local_p90"])) < STILL:
        return "still"
    return "interpolate"


def main():
    rows_path, desc_path, strips, tracks, out = sys.argv[1:6]
    rows = list(csv.DictReader(open(rows_path)))
    what = {d["clip"]: d["what"] for d in csv.DictReader(open(desc_path))}
    counts = {"drop": 0, "still": 0, "interpolate": 0}
    flag_counts = {}
    items = []
    for k, r in enumerate(rows):
        fl = flags(r, np.load(os.path.join(tracks, r["clip"] + ".npz")))
        g = guess(r, what.get(r["clip"], ""))
        counts[g] += 1
        for name, _ in fl:
            flag_counts[name] = flag_counts.get(name, 0) + 1
        img = base64.b64encode(open(os.path.join(strips, r["clip"] + ".jpg"), "rb").read()).decode()
        chips = "".join(f'<span class="chip" title="{html.escape(t)}">{html.escape(n)}</span>' for n, t in fl)
        date, _, vid = r["clip"].partition(".")
        rate = f'{float(r["fps"]):.2f} fps' + (" uneven" if f(r["uneven"]) > 0.05 else "")
        nums = (f'<b>{rate}</b> · {r["seconds"]} s · {r["width"]}² · cuts {r["cuts"]} (≤{r["cuts_max_1s"]}/s) · '
                f'swings ≤{r["flash_swings_1s"]}/s · camera {r["cam_px"]} px · within {r["local_px"]} px · '
                f'unfollowable {float(r["disagree"]) * 100:.0f}% · luma {r["luma"]} · SI {r["si_med"]} · '
                f'TI {r["ti_med"]} · loop jump {r["loop_jump"]}× · encoded {r["m1v_kb"] or "–"} KB, '
                f'largest {r["m1v_largest_kb"] or "–"} KB')
        tags = " ".join(n.replace(" ", "-") for n, _ in fl)
        items.append(f'''<article class="clip" data-guess="{g}" data-flags="{tags}">
<div class="head"><span class="n">{k + 1}</span><span class="date">{date}</span><code>{vid}</code>
<span class="guess {g}">{g}</span>{chips}</div>
<p class="what">{html.escape(what.get(r["clip"], ""))}</p>
<img src="data:image/jpeg;base64,{img}" alt="six frames of {html.escape(r["clip"])}">
<p class="nums">{nums}</p></article>''')

    filters = [("all", "All", len(rows)), ("g:drop", "Guess: drop", counts["drop"]),
               ("g:interpolate", "Guess: interpolate", counts["interpolate"]), ("g:still", "Guess: still", counts["still"])]
    filters += [(f"f:{n.replace(' ', '-')}", n.capitalize(), c) for n, c in sorted(flag_counts.items(), key=lambda x: -x[1])]
    buttons = "".join(f'<button data-filter="{k}">{html.escape(label)} <span>{c}</span></button>' for k, label, c in filters)
    page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Alex's Vines, by picture</title>
<style>
:root {{ --bg:#faf9f6; --fg:#1d1c1a; --muted:#6b6862; --line:#e4e1da; --chip:#efece5;
  --drop:#a8431c; --interp:#1f6f8b; --still:#6b6862; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#171614; --fg:#ecebe7; --muted:#a19e97;
  --line:#2e2c29; --chip:#26241f; --drop:#e38a5f; --interp:#6fb6cf; --still:#a19e97; }} }}
body {{ margin:0; background:var(--bg); color:var(--fg); font:15px/1.5 -apple-system, system-ui, sans-serif; }}
main {{ max-width:900px; margin:0 auto; padding:24px 16px 64px; }}
h1 {{ font-size:22px; font-weight:600; margin:0 0 4px; }}
.lede {{ color:var(--muted); margin:0 0 16px; }}
.filters {{ display:flex; flex-wrap:wrap; gap:6px; position:sticky; top:0; background:var(--bg);
  padding:8px 0; border-bottom:1px solid var(--line); z-index:1; }}
button {{ font:inherit; font-size:13px; border:1px solid var(--line); background:var(--chip); color:var(--fg);
  border-radius:999px; padding:3px 10px; cursor:pointer; }}
button span {{ color:var(--muted); }}
button.on {{ border-color:var(--fg); }}
.clip {{ border-bottom:1px solid var(--line); padding:14px 0; }}
.head {{ display:flex; flex-wrap:wrap; align-items:center; gap:6px; }}
.n {{ font-weight:600; min-width:2.2em; }}
.date {{ color:var(--muted); }}
code {{ font-size:12px; color:var(--muted); }}
.guess {{ font-size:12px; font-weight:600; border-radius:4px; padding:1px 6px; color:var(--bg); }}
.guess.drop {{ background:var(--drop); }} .guess.interpolate {{ background:var(--interp); }}
.guess.still {{ background:var(--still); }}
.chip {{ font-size:12px; background:var(--chip); border-radius:4px; padding:1px 6px; }}
.what {{ margin:4px 0 6px; }}
img {{ width:100%; height:auto; display:block; border-radius:4px; }}
.nums {{ font-size:12px; color:var(--muted); margin:6px 0 0; }}
</style></head><body><main>
<h1>Alex's Vines, by picture</h1>
<p class="lede">All {len(rows)}, measured at 224×224, the size the cart shows them. The guess
(drop {counts["drop"]}, interpolate {counts["interpolate"]}, still {counts["still"]}) is a rule to check by eye,
not a decision: drop where a clip flashes, cuts fast, can't be followed or is stop motion; interpolate where its motion is
smooth (by each frame's own time where the rate is uneven, from its real frames where they're doubled); still
where nothing much moves.
<b>A first pass, not the answer:</b> the measures and the rule are provisional, and some guesses are already
known wrong (clips marked still that move in part of the frame; staccato motion marked interpolate). See
NOTES, 2026-10-24, "the clips, from the picture's side". Hover a flag for its number.</p>
<div class="filters">{buttons}</div>
{"".join(items)}
</main><script>
const bs=[...document.querySelectorAll("button")], cs=[...document.querySelectorAll(".clip")];
function show(k){{ bs.forEach(b=>b.classList.toggle("on",b.dataset.filter===k));
  cs.forEach(c=>{{ let on=k==="all"||(k.startsWith("g:")&&c.dataset.guess===k.slice(2))||
    (k.startsWith("f:")&&c.dataset.flags.split(" ").includes(k.slice(2))); c.style.display=on?"":"none"; }}); }}
bs.forEach(b=>b.onclick=()=>show(b.dataset.filter)); show("all");
</script></body></html>'''
    open(out, "w").write(page)
    print(counts, flag_counts)


if __name__ == "__main__":
    main()
