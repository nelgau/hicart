I'll unpack the archive, read `compose.py` and its notes, render the example, then work up a few layouts as sheets.

I'd choose **Flag**: the title top-left, left-justified on two lines, with PRESS START staying at bottom centre. Four layouts are attached as sheets; the zip has the script for each, a drift check sheet for each, and `NOTES.md` with the full reasoning.

One thing decided most of this: five of the seven scenes can barely be reframed. Their sets stop just past what their own cameras see, so moving the subject more than a few pixels draws the scene's background colour at the edge. Only jacket moves freely, and mask has about 28 pixels of pan. So any layout outside the top band means building more set.

| Layout | Where the title sits | Scenes that fit their sets as built |
|---|---|---|
| Flag | Top-left, two lines, size 24 | 6 of 7 (not type) |
| Crown | Top centre, two lines, size 26 | 6 of 7 (not type) |
| Marquee | One line across the top, size 17 | 7 of 7 |
| Brackets | FERKOVIAN top-left, BRAINWORMS bottom-right | 2 of 7 |

- **Flag:** the title keeps nearly full size but leaves the top-right corner to the scene. The subject's top reaches past the end of the second line (the boot, the hood's peak, the mask's brow), which looks deliberate. It is weaker on chair, horse and house, where the subject can't move right, so the reach is thinner.
- **Crown:** this is what the scenes were built for, and the symmetrical subjects (umbrella, hooded head, mask) line up with it. It caps every subject, with the overlap always under the middle of BRAINWORMS. On type it lies gold-on-gold over the brass.
- **Marquee:** type stands clear with no reframing, and four subjects come 11–14% closer. The capitals are 13 pixels tall against 18–19, so it reads as a caption more than a logo. I expect the small lettering to smear over composite, but haven't seen it on a TV.
- **Brackets:** the most composed where it works; chair, jacket and mask are the best frames of the lot. BRAINWORMS lands on the brightest, busiest part of every scene. Type sits on the same diagonal as the two words, so they read as one run of lettering.

Why Flag: it is the only one that gives the title its size and the scene its own corner at once, and it asks nothing of six sets. Type needs its table about a tenth bigger to stand clear of a two-line title and PRESS START; that is equally true under Crown. If the table can't grow, Marquee is the fallback.

PRESS START is at bottom centre in all four because that is the darkest spot in every scene. Its white letters can't be read tucked under a top-left title on the gallery wall.

`edges.py` in the zip is my addition: it reports where any framing runs off a scene's set, and each script's `--check` uses it.
